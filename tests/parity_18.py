"""Compare staging API with the 18 archived V8.10 seed runs and direct Python execution."""
import json
import math
import os
import sys
import time
from pathlib import Path
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine'))
from job_worker import execute
archived=json.loads((ROOT/'dist/data/v810_runs.json').read_text())
url=os.getenv('ANTH_STAGE_URL','http://127.0.0.1:8788');token=os.environ['ANTH_STAGE_TOKEN']

def request(method,path,data=None):
    b=json.dumps(data).encode() if data is not None else None
    with urlopen(Request(url+path,data=b,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},method=method),timeout=15) as r:return json.load(r)

def close(a,b,path=''):
    if isinstance(a,dict) and isinstance(b,dict):
        for k in set(a)&set(b):close(a[k],b[k],path+'.'+k)
        return
    if isinstance(a,(float,int)) and isinstance(b,(float,int)):
        if not math.isclose(a,b,rel_tol=1e-11,abs_tol=1e-9):raise AssertionError((path,a,b))
    elif a!=b:raise AssertionError((path,a,b))

records=[]
for cell in archived:
    m=cell['manifest'];auto=m['transition']['automation_max'];invest=m['invest']['invest_enabled']
    for seed in m['experiment']['seeds']:
        config=dict(population=40,days=60,seed=seed,automation=auto,invest=invest,name=m['experiment']['name'])
        direct=execute(config)
        ident=request('POST','/api/v1/jobs',config)['id']
        started=time.monotonic()
        while True:
            status=request('GET','/api/v1/jobs/'+ident)
            if status['state'] in ('completed','failed','cancelled'):break
            if time.monotonic()-started>90:raise TimeoutError(ident)
            time.sleep(.1)
        if status['state']!='completed':raise AssertionError(status)
        api=request('GET','/api/v1/jobs/'+ident+'/result')['result']
        close(api['raw'][0],direct['raw'][0]);close(api['daily'],direct['daily'])
        source=next(x for x in cell['raw'] if x['seed']==seed)
        close(api['raw'][0],source)
        records.append({'experiment_id':ident,'seed':seed,'automation':auto,'invest':invest,'runtime_seconds':status['runtime_seconds'],'max_rss_kib':status['max_rss_kib'],'days':status['progress']['completed_days']})
Path(os.getenv('ANTH_PARITY_REPORT',str(ROOT/'docs/parity_18_data.json'))).write_text(json.dumps(records,indent=2))
print('18/18 API vs direct vs archived numeric run parity pass')
