"""Bounded V8.10 staging API; deploy only with a private staging credential."""
from __future__ import annotations
import csv
import hashlib
import hmac
import io
import json
import os
import re
import resource
import secrets
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from job_worker import clean
import garden_public

BASE = Path(__file__).resolve().parent
STATIC = BASE.parent / 'dist'
STATE = Path(os.environ.get('ANTH_STAGE_STATE', str(BASE.parent / 'stage_state'))).resolve()
DB = STATE / 'jobs.sqlite3'
ENGINE_VERSION = '8.10-base-dividend-community-investment'
MAX_BODY = 16_384
MAX_WAITING = 8
TIMEOUT = 90
MAX_OUTPUT = 8 * 1024 * 1024
# Explicit model fields; no arbitrary manifest patching.
PARAMS = {
    'population': {'type':'integer','minimum':10,'maximum':100,'default':40},
    'days': {'type':'integer','minimum':1,'maximum':90,'default':60},
    'seed': {'type':'integer','minimum':0,'maximum':2147483647,'default':1},
    'automation': {'type':'number','minimum':0,'maximum':1,'default':0},
    'invest': {'type':'boolean','default':True},
    'regime': {'type':'enum','values':['community_dynamic','pure_market','market_safety_net','hybrid'],'default':'community_dynamic'},
}
OVERRIDES = {
    'regime.profit_fund_share': (0.0,1.0),
    'config.heterogeneity': (0.0,1.0),
    'config.primary_availability': (0.0,1.0),
    'config.resource_start': (1.0,600.0),
    'social.labor_supply_scale': (0.1,2.0),
    'invest.base_dividend_per_capita': (0.0,2.0),
    'invest.invest_rate': (0.0,1.0),
    'transition.start_day': (0,90),
    'transition.end_day': (0,90),
}
SHOCKS = ('primary_material','production_capacity','finance_market_haircut')
LOCK = threading.RLock()
QUEUE = deque()
ACTIVE = {}
RATE_WINDOW = 60
RATE_MAX = 30

def connect():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA journal_mode=WAL')
    return con

def initialize():
    STATE.mkdir(parents=True,exist_ok=True)
    with connect() as con:
        con.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, config TEXT NOT NULL, state TEXT NOT NULL, result TEXT, error TEXT, submitted_at TEXT NOT NULL, started_at TEXT, finished_at TEXT, runtime_seconds REAL, max_rss_kib INTEGER)')
        con.execute('CREATE TABLE IF NOT EXISTS audit (time TEXT DEFAULT CURRENT_TIMESTAMP, action TEXT NOT NULL, job_id TEXT, detail TEXT)')
        con.execute('CREATE TABLE IF NOT EXISTS rate_events (subject TEXT NOT NULL, occurred_at REAL NOT NULL)')
        con.execute('CREATE INDEX IF NOT EXISTS rate_events_subject_time ON rate_events(subject,occurred_at)')
        garden_public.initialize(con)
        # Running processes cannot survive service restart in a controlled state.
        con.execute("UPDATE jobs SET state='failed', error='service_restarted', finished_at=CURRENT_TIMESTAMP WHERE state='running'")
        garden_public.prune(con,STATE,time.time())
        for row in con.execute("SELECT id FROM jobs WHERE state='queued' ORDER BY submitted_at"):
            QUEUE.append(row['id'])

def validate(data, max_days=None):
    if not isinstance(data,dict) or set(data) - (set(PARAMS)|{'overrides','shock','name'}):
        raise ValueError('unknown_parameter')
    config={}
    for key,spec in PARAMS.items():
        value=data.get(key,spec['default'])
        maximum=max_days if max_days is not None and key=='days' else spec.get('maximum')
        if spec['type']=='integer': good=type(value) is int
        elif spec['type']=='boolean': good=type(value) is bool
        elif spec['type']=='enum': good=isinstance(value,str) and value in spec['values']
        else: good=type(value) in (int,float)
        if not good or (spec['type'] not in ('boolean','enum') and not spec['minimum']<=value<=maximum):
            raise ValueError('invalid_'+key)
        config[key]=value
    ov=data.get('overrides',{})
    if not isinstance(ov,dict) or set(ov)-set(OVERRIDES):raise ValueError('invalid_overrides')
    for key,val in ov.items():
        low,high=OVERRIDES[key]
        if max_days is not None and key.startswith('transition.'):high=config['days']
        if type(val) not in (int,float) or not low<=val<=high:raise ValueError('invalid_'+key)
    if 'transition.start_day' in ov and 'transition.end_day' in ov and ov['transition.start_day']>ov['transition.end_day']:
        raise ValueError('invalid_transition_order')
    config['overrides']=ov
    shock=data.get('shock')
    if shock is not None:
        if not isinstance(shock,dict) or set(shock)!={'kind','start_day','duration_days','severity'} or shock.get('kind') not in SHOCKS:
            raise ValueError('invalid_shock')
        if any(type(shock[k]) is not int for k in ('start_day','duration_days')) or not 0<=shock['start_day']<config['days'] or not 1<=shock['duration_days']<=config['days']:
            raise ValueError('invalid_shock_timing')
        if type(shock['severity']) not in (int,float) or not 0<=shock['severity']<=1:
            raise ValueError('invalid_shock_severity')
        config['shock']=shock
    name=data.get('name','staging-run')
    if not isinstance(name,str) or not 1<=len(name)<=60 or not re.fullmatch(r'[A-Za-z0-9 _.|\-]+',name):raise ValueError('invalid_name')
    config['name']=name
    return config

def audit(action,job_id=None,detail=None):
    with connect() as con:con.execute('INSERT INTO audit(action,job_id,detail) VALUES (?,?,?)',(action,job_id,detail))

def now():return datetime.now(timezone.utc).isoformat()

def limit_child():
    resource.setrlimit(resource.RLIMIT_AS,(1024*1024*1024,1024*1024*1024))
    resource.setrlimit(resource.RLIMIT_CPU,(70,70))
    resource.setrlimit(resource.RLIMIT_FSIZE,(MAX_OUTPUT,MAX_OUTPUT))
    resource.setrlimit(resource.RLIMIT_NOFILE,(32,32))
    os.setsid()

def dispatch():
    while True:
        with LOCK:
            job_id=QUEUE.popleft() if QUEUE else None
        if job_id is None:
            time.sleep(.1);continue
        with connect() as con:
            row=con.execute('SELECT config,state FROM jobs WHERE id=?',(job_id,)).fetchone()
            if not row or row['state']!='queued':continue
            capture=con.execute("SELECT 1 FROM public_runs WHERE id=?",(job_id,)).fetchone() is not None
            con.execute("UPDATE jobs SET state='running',started_at=? WHERE id=?",(now(),job_id))
        folder=STATE/job_id
        folder.mkdir(exist_ok=True)
        (folder/'config.json').write_text(row['config'])
        begin=time.monotonic()
        try:
            with (folder/'stderr.log').open('wb') as stderr:
                proc=subprocess.Popen([sys.executable,'-I',str(BASE/'job_worker.py'),str(folder/'config.json'),str(folder/'progress.json'),str(folder/'result.json'),*(['--record-replay'] if capture else [])],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=stderr,cwd=folder,preexec_fn=limit_child,env={'PATH':os.getenv('PATH','/usr/bin:/bin'),'PYTHONHASHSEED':'0'})
                with LOCK:ACTIVE[job_id]=proc
                max_rss=0
                while proc.poll() is None:
                    if time.monotonic()-begin>TIMEOUT:
                        os.killpg(proc.pid,signal.SIGKILL);proc.wait();raise TimeoutError('execution_timeout')
                    try:
                        status=(Path('/proc')/str(proc.pid)/'status').read_text()
                        match=re.search(r'^VmHWM:\s+(\d+) kB',status,re.M)
                        if match:max_rss=max(max_rss,int(match.group(1)))
                    except OSError:pass
                    time.sleep(.05)
            with connect() as con:
                current=con.execute('SELECT state FROM jobs WHERE id=?',(job_id,)).fetchone()['state']
                if current=='cancelled':continue
                if proc.returncode!=0:raise RuntimeError('engine_process_failed')
                output=(folder/'result.json').read_bytes()
                if len(output)>MAX_OUTPUT:raise RuntimeError('output_limit')
                data=json.loads(output)
                con.execute("UPDATE jobs SET state='completed',result=?,finished_at=?,runtime_seconds=?,max_rss_kib=? WHERE id=?",(json.dumps(data,allow_nan=False),now(),time.monotonic()-begin,max_rss,job_id))
            audit('completed',job_id)
        except Exception as exc:
            code=str(exc) if isinstance(exc,(TimeoutError,RuntimeError)) else 'internal_failure'
            with connect() as con:
                if con.execute('SELECT state FROM jobs WHERE id=?',(job_id,)).fetchone()['state']!='cancelled':
                    con.execute("UPDATE jobs SET state='failed',error=?,finished_at=?,runtime_seconds=? WHERE id=?",(code,now(),time.monotonic()-begin,job_id))
            audit('failed',job_id,code)
        finally:
            with LOCK:ACTIVE.pop(job_id,None)

class BoundedHTTPServer(ThreadingHTTPServer):
    request_queue_size=64
    slots=threading.BoundedSemaphore(24)

    def get_request(self):
        connection,address=super().get_request()
        connection.settimeout(12)
        return connection,address

    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:super().process_request(request,address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(STATIC),**kwargs)
    def log_message(self,format,*args):pass
    def respond(self,status,value,content_type='application/json'):
        body=json.dumps(clean(value),allow_nan=False).encode() if content_type=='application/json' else value
        self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def auth(self):
        token=os.getenv('ANTH_STAGE_TOKEN')
        return bool(token) and hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+token)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path==garden_public.PREFIX or path.startswith(garden_public.PREFIX+'/'):
            return garden_public.get(self,sys.modules[__name__],path)
        if path=='/health':
            try:
                with connect() as con:con.execute('SELECT 1 FROM jobs LIMIT 1').fetchone()
                return self.respond(200,{'status':'ok','storage':'ready'})
            except (sqlite3.Error,OSError):return self.respond(503,{'status':'unavailable','storage':'unavailable'})
        if path=='/api/v1/engine':return self.respond(200,{'engine':ENGINE_VERSION,'execution':'original V8.10 Python','mode':'staging'})
        if path=='/api/v1/parameters':return self.respond(200,{'parameters':PARAMS,'overrides':{k:{'minimum':v[0],'maximum':v[1]} for k,v in OVERRIDES.items()},'shock_kinds':SHOCKS,'limits':{'waiting_jobs':MAX_WAITING,'concurrency':1,'timeout_seconds':TIMEOUT}})
        if path.startswith('/api/v1/jobs/'):
            if not self.auth():return self.respond(401,{'error':{'code':'unauthorized'}})
            parts=path.split('/')
            if len(parts)<5 or not re.fullmatch('[0-9a-f]{24}',parts[4]):return self.respond(404,{'error':{'code':'not_found'}})
            ident=parts[4]
            with connect() as con:row=con.execute('SELECT * FROM jobs WHERE id=?',(ident,)).fetchone()
            if not row:return self.respond(404,{'error':{'code':'not_found'}})
            if len(parts)==5:
                progress={'completed_days':0,'total_days':json.loads(row['config'])['days'],'fraction':0}
                p=STATE/ident/'progress.json'
                if p.exists():
                    try:progress=json.loads(p.read_text())
                    except (ValueError,OSError):pass
                return self.respond(200,{'id':ident,'state':row['state'],'progress':progress,'error':{'code':row['error']} if row['error'] else None,'submitted_at':row['submitted_at'],'runtime_seconds':row['runtime_seconds'],'max_rss_kib':row['max_rss_kib']})
            if len(parts)!=6 or row['state']!='completed':return self.respond(409,{'error':{'code':'not_completed'}})
            data=json.loads(row['result'])
            if parts[5]=='result':return self.respond(200,{'id':ident,'engine':ENGINE_VERSION,'category':'newly_executed_simulation','result':data})
            if parts[5]=='export.json':return self.respond(200,{'id':ident,'engine':ENGINE_VERSION,'config':json.loads(row['config']),'result':data})
            if parts[5]=='export.csv':
                table=parse_qs(urlsplit(self.path).query).get('table',['raw'])[0]
                if table not in ('raw','daily'):return self.respond(400,{'error':{'code':'invalid_table'}})
                rows=data[table]
                if not rows:return self.respond(200,b'', 'text/csv; charset=utf-8')
                stream=io.StringIO();keys=list(dict.fromkeys(k for r in rows for k in r))
                writer=csv.DictWriter(stream,fieldnames=keys);writer.writeheader();writer.writerows(rows)
                return self.respond(200,stream.getvalue().encode(),'text/csv; charset=utf-8')
            return self.respond(404,{'error':{'code':'not_found'}})
        return super().do_GET()
    def do_POST(self):
        path=urlsplit(self.path).path
        if path==garden_public.PREFIX:return garden_public.submit(self,sys.modules[__name__])
        if not self.auth():return self.respond(401,{'error':{'code':'unauthorized'}})
        if path not in ('/api/v1/validate','/api/v1/jobs','/api/v1/replay'):return self.respond(404,{'error':{'code':'not_found'}})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=MAX_BODY:raise ValueError('invalid_body_size')
            payload=json.loads(self.rfile.read(n))
            if path=='/api/v1/replay':
                if not isinstance(payload,dict) or set(payload)!={'experiment_id'} or not isinstance(payload['experiment_id'],str):raise ValueError('invalid_replay_request')
                with connect() as con:source=con.execute('SELECT config,state FROM jobs WHERE id=?',(payload['experiment_id'],)).fetchone()
                if not source or source['state']!='completed':raise ValueError('replay_source_unavailable')
                config=json.loads(source['config'])
            else:config=validate(payload)
        except (ValueError,TypeError,json.JSONDecodeError) as exc:return self.respond(400,{'error':{'code':str(exc)}})
        if path=='/api/v1/validate':return self.respond(200,{'valid':True,'config':config,'engine':ENGINE_VERSION})
        with LOCK:
            if len(QUEUE)>=MAX_WAITING:return self.respond(429,{'error':{'code':'queue_full'}})
            # Global credential quota persists across restarts. Do not trust forwarded IP headers.
            subject=hashlib.sha256(os.environ['ANTH_STAGE_TOKEN'].encode()).hexdigest()
            t=time.time();ident=secrets.token_hex(12)
            with connect() as con:
                con.execute('BEGIN IMMEDIATE')
                con.execute('DELETE FROM rate_events WHERE occurred_at<?',(t-RATE_WINDOW,))
                count=con.execute('SELECT COUNT(*) FROM rate_events WHERE subject=?',(subject,)).fetchone()[0]
                if count>=RATE_MAX:return self.respond(429,{'error':{'code':'rate_limit','retry_after_seconds':RATE_WINDOW}})
                con.execute('INSERT INTO rate_events(subject,occurred_at) VALUES (?,?)',(subject,t))
                con.execute("INSERT INTO jobs(id,config,state,submitted_at) VALUES (?,?,?,?)",(ident,json.dumps(config,sort_keys=True),'queued',now()))
            QUEUE.append(ident)
        audit('submitted',ident)
        return self.respond(202,{'id':ident,'state':'queued','status_url':'/api/v1/jobs/'+ident})
    def do_DELETE(self):
        if not self.auth():return self.respond(401,{'error':{'code':'unauthorized'}})
        path=urlsplit(self.path).path;parts=path.split('/')
        if len(parts)!=5 or parts[1:4]!=['api','v1','jobs'] or not re.fullmatch('[0-9a-f]{24}',parts[4]):return self.respond(404,{'error':{'code':'not_found'}})
        ident=parts[4]
        with LOCK:
            with connect() as con:
                row=con.execute('SELECT state FROM jobs WHERE id=?',(ident,)).fetchone()
                if not row:return self.respond(404,{'error':{'code':'not_found'}})
                if row['state'] not in ('queued','running'):return self.respond(409,{'error':{'code':'not_cancellable'}})
                con.execute("UPDATE jobs SET state='cancelled',finished_at=? WHERE id=?",(now(),ident))
            proc=ACTIVE.get(ident)
            if proc:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
        audit('cancelled',ident)
        return self.respond(200,{'id':ident,'state':'cancelled'})

if __name__=='__main__':
    bind=os.getenv('ANTH_BIND_HOST','127.0.0.1')
    if bind not in ('127.0.0.1','::1') and not os.getenv('ANTH_STAGE_TOKEN'):
        raise SystemExit('ANTH_STAGE_TOKEN required for non-loopback binding')
    initialize()
    threading.Thread(target=dispatch,daemon=True).start()
    BoundedHTTPServer((bind,int(os.getenv('PORT','8788'))),Handler).serve_forever()
