"""Public preview jobs: bounded admission and per-run result keys."""
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import time

PREFIX='/api/public/v1/simulations'
DAY=86400
LIMIT=12
PENDING=2
RETENTION=2*DAY
MAX_POP=60
MAX_DAYS=365
METRICS=('essential_fill_rate','all_unmet_pc_day','bottom10_unmet_per_day',
         'employment_hours','all_wealth_gini_end','fund_coverage_ratio','money_conservation_max_abs_residual')

def enabled():
    return os.getenv('ANTH_PUBLIC_RUNS','true').lower()=='true'

def initialize(con):
    con.execute('CREATE TABLE IF NOT EXISTS public_runs (id TEXT PRIMARY KEY, key_hash TEXT NOT NULL, created REAL NOT NULL)')
    con.execute('CREATE INDEX IF NOT EXISTS public_runs_created ON public_runs(created)')

def prune(con,root,t):
    rows=con.execute("SELECT p.id FROM public_runs p JOIN jobs j ON j.id=p.id WHERE p.created<? AND j.state IN ('completed','failed','cancelled')",(t-RETENTION,)).fetchall()
    for row in rows:
        ident=row['id']
        if not re.fullmatch('[0-9a-f]{24}',ident):continue
        folder=root/ident
        if folder.is_dir():shutil.rmtree(folder)
        for tab in ('public_runs','jobs'):
            con.execute(f'DELETE FROM {tab} WHERE id=?',(ident,))
        con.execute('DELETE FROM audit WHERE job_id=?',(ident,))

def error(h,status,code,**details):
    return h.respond(status,{'error':{'code':code,**details}})

def submit(h,s):
    if not enabled():return error(h,503,'public_runs_paused')
    if h.headers.get('Sec-Fetch-Site','') not in ('','same-origin','none'):
        return error(h,403,'same_origin_only')
    if h.headers.get_content_type()!='application/json':
        return error(h,415,'json_required')
    try:
        n=int(h.headers.get('Content-Length','0'))
        if not 0<n<=4096:return error(h,400,'invalid_body_size')
        body=json.loads(h.rfile.read(n))
        if not isinstance(body,dict) or 'name' in body:return error(h,400,'invalid_configuration')
        conf=s.validate({**body,'name':'public-run'},max_days=MAX_DAYS)
        if conf['population']>MAX_POP:return error(h,400,'invalid_population')
        shock=conf.get('shock')
        if shock and shock['start_day']+shock['duration_days']>conf['days']:
            return error(h,400,'invalid_shock_timing')
    except (ValueError,TypeError,RecursionError,socket.timeout):
        return error(h,400,'invalid_configuration')
    ident,key,t=secrets.token_hex(12),secrets.token_hex(32),time.time()
    result=None
    with s.LOCK:
        with s.connect() as con:
            con.execute('BEGIN IMMEDIATE')
            prune(con,s.STATE,t)
            count,old=con.execute('SELECT COUNT(*),MIN(created) FROM public_runs WHERE created>?',(t-DAY,)).fetchone()
            pending=con.execute("SELECT COUNT(*) FROM public_runs p JOIN jobs j ON j.id=p.id WHERE j.state IN ('queued','running')").fetchone()[0]
            if count>=LIMIT:result=('daily_limit',max(1,int(old+DAY-t)+1))
            elif pending>=PENDING or len(s.QUEUE)>=s.MAX_WAITING:result=('queue_full',10)
            else:
                con.execute("INSERT INTO jobs(id,config,state,submitted_at) VALUES (?,?,'queued',?)",(ident,json.dumps(conf,sort_keys=True),s.now()))
                con.execute('INSERT INTO public_runs VALUES (?,?,?)',(ident,hashlib.sha256(key.encode()).hexdigest(),t))
        if not result:s.QUEUE.append(ident)
    if result:return error(h,429,result[0],retry_after_seconds=result[1])
    return h.respond(202,{'id':ident,'key':key,'state':'queued'})

def get(h,s,path):
    if path==PREFIX:
        return h.respond(200,{'enabled':enabled(),'engine':s.ENGINE_VERSION,'replay_format':'engine-ticks-v1',
            'parameters':{**s.PARAMS,'population':{**s.PARAMS['population'],'maximum':MAX_POP},'days':{**s.PARAMS['days'],'maximum':MAX_DAYS}},
            'limits':{'shared_runs_per_24h':LIMIT,'max_pending':PENDING,
                      'retention_hours':RETENTION//3600,'max_run_seconds':s.TIMEOUT}})
    match=re.fullmatch(PREFIX+r'/([0-9a-f]{24})(/result)?',path)
    key=h.headers.get('X-Anth-Run-Key','')
    if not match or not re.fullmatch('[0-9a-f]{64}',key):return error(h,404,'run_not_found')
    ident=match[1]
    with s.connect() as con:
        row=con.execute('SELECT p.key_hash,p.created,j.config,j.state,j.result FROM public_runs p JOIN jobs j USING(id) WHERE p.id=?',(ident,)).fetchone()
    if not row or row['created']<time.time()-RETENTION or not hmac.compare_digest(row['key_hash'],hashlib.sha256(key.encode()).hexdigest()):
        return error(h,404,'run_not_found')
    config=json.loads(row['config'])
    if match[2]:
        if row['state']!='completed':return error(h,409,'not_completed')
        result=json.loads(row['result'])
        return h.respond(200,{'id':ident,'engine':s.ENGINE_VERSION,'category':'newly_executed_simulation',
            'config':config,'metrics':{k:result['raw'][0].get(k) for k in METRICS},
            'human_outcomes':result.get('derived_human_outcomes',{}),'replay':result.get('replay'),
            'daily':[{'day':i,'employment_hours':r.get('employment_hours'),'automation_level':r.get('automation_level')} for i,r in enumerate(result['daily'],1)]})
    finished=row['state']=='completed'
    progress={'completed_days':config['days'] if finished else 0,'total_days':config['days']}
    if row['state']=='running':
        try:progress=json.loads((s.STATE/ident/'progress.json').read_text())
        except (ValueError,OSError):pass
    return h.respond(200,{'id':ident,'state':row['state'],'progress':progress})
