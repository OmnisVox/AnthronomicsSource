"""Candidate external EconoSim service. Local evaluation only; production needs a queue and hard isolation."""
import hashlib
import hmac
import json
import math
import os
import sqlite3
import sys
import tempfile
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent / 'EconSimV8_10_Package'
RUNNER = ROOT / 'econsim_v8_10_invest.py'
DATABASE = os.getenv('ANTH_DB', 'anthronomics_experiments.sqlite3')
MAX_BODY = 32768

def validated(payload):
    if not isinstance(payload, dict) or set(payload) != {'population', 'days', 'seed', 'automation', 'invest'}:
        raise ValueError('Exactly population, days, seed, automation, invest are required')
    pop, days, seed, auto, invest = (payload[k] for k in ('population','days','seed','automation','invest'))
    if type(pop) is not int or not 10 <= pop <= 100 or type(days) is not int or not 1 <= days <= 90:
        raise ValueError('Population 10..100; days 1..90')
    if type(seed) is not int or not 0 <= seed <= 2**31-1 or type(auto) not in (float,int) or not 0 <= auto <= 1 or type(invest) is not bool:
        raise ValueError('Invalid seed, automation, or investment choice')
    return payload

def run(payload):
    validated(payload)
    code = "import json,sys;sys.path.insert(0,sys.argv[1]);import econsim_v8_10_invest as e;m=e.manifest_for(pop=int(sys.argv[2]),days=int(sys.argv[3]),seeds=(int(sys.argv[4]),),automation=float(sys.argv[5]),invest=sys.argv[6]=='1');m['experiment']['burn_days']=0;m['experiment']['tail_days']=min(30,int(sys.argv[3]));raw,agg,money=e.run_manifest(m);print(json.dumps({'manifest':m,'raw':raw,'aggregate':agg,'daily':money},default=str))"
    # No shell and no user supplied code; isolate with a deployment sandbox before public access.
    with tempfile.TemporaryDirectory() as d:
        p=subprocess.run([sys.executable,'-I','-c',code,str(ROOT),str(payload['population']),str(payload['days']),str(payload['seed']),str(payload['automation']),str(int(payload['invest']))],cwd=d,capture_output=True,text=True,timeout=45,check=True)
    def clean(value):
        if isinstance(value,float) and not math.isfinite(value): return None
        if isinstance(value,dict): return {k:clean(v) for k,v in value.items()}
        if isinstance(value,list): return [clean(v) for v in value]
        return value
    return clean(json.loads(p.stdout))

def db():
    con=sqlite3.connect(DATABASE,timeout=10)
    con.execute('CREATE TABLE IF NOT EXISTS experiments (id TEXT PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP, config TEXT NOT NULL, result TEXT NOT NULL)')
    con.execute('CREATE TABLE IF NOT EXISTS audit (created_at TEXT DEFAULT CURRENT_TIMESTAMP, action TEXT NOT NULL, experiment_id TEXT)')
    return con

class Handler(BaseHTTPRequestHandler):
    def respond(self,status,data):
        body=json.dumps(data,allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.path=='/health':return self.respond(200,{'status':'ok','engine':'8.10'})
        if self.path.startswith('/api/v1/runs/'):
            ident=self.path.removeprefix('/api/v1/runs/')
            with db() as con: row=con.execute('SELECT result FROM experiments WHERE id=?',(ident,)).fetchone()
            return self.respond(200,json.loads(row[0])) if row else self.respond(404,{'error':'not found'})
        self.respond(404,{'error':'not found'})
    def do_POST(self):
        if self.path!='/api/v1/runs':return self.respond(404,{'error':'not found'})
        key=os.getenv('ANTH_RUN_TOKEN')
        if not key or not hmac.compare_digest(self.headers.get('Authorization',''), 'Bearer '+key):return self.respond(403,{'error':'execution disabled or unauthorized'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=MAX_BODY:raise ValueError('Invalid request size')
            payload=validated(json.loads(self.rfile.read(n))); result=run(payload)
            ident=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()+b'|8.10').hexdigest()[:20]
            with db() as con:
                con.execute('INSERT OR REPLACE INTO experiments(id,config,result) VALUES (?,?,?)',(ident,json.dumps(payload),json.dumps(result)))
                con.execute('INSERT INTO audit(action,experiment_id) VALUES (?,?)',('run',ident))
            self.respond(200,{'experiment_id':ident,**result})
        except (ValueError,json.JSONDecodeError) as exc:self.respond(400,{'error':str(exc)})
        except subprocess.TimeoutExpired:self.respond(504,{'error':'run timed out'})
        except Exception:
            self.respond(500,{'error':'run failed; inspect server logs'})

if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',int(os.getenv('PORT','8080'))),Handler).serve_forever()
