"""Offline integration of visitor flow with the real Python engine."""
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parents[1]
PATH='/api/public/v1/simulations'

class Preview(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        self.base=f'http://127.0.0.1:{port}'
        env={**os.environ,'PORT':str(port),'ANTH_STAGE_STATE':self.tmp.name,'ANTH_STAGE_TOKEN':'fixture-only-private-token','ANTH_PUBLIC_RUNS':'true'}
        self.proc=subprocess.Popen([sys.executable,str(ROOT/'engine/garden_stage.py')],env=env)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.stop)
        for _ in range(75):
            try:
                if self.call('/health')[0]==200:break
            except (OSError,URLError):pass
            time.sleep(.08)
        else:self.fail('service did not start')

    def stop(self):
        self.proc.terminate()
        self.proc.wait(timeout=10)

    def call(self,path,data=None,headers=None):
        h=dict(headers or {})
        if data is not None:h['Content-Type']='application/json'
        r=Request(self.base+path,headers=h,data=None if data is None else json.dumps(data).encode())
        try:r=urlopen(r,timeout=5)
        except HTTPError as exc:r=exc
        with r:
            body=r.read()
            return r.status,json.loads(body) if r.headers.get_content_type()=='application/json' else body.decode()

    def await_run(self,job):
        uri=PATH+'/'+job['id']; key={'X-Anth-Run-Key':job['key']}
        for _ in range(150):
            code,status=self.call(uri,headers=key)
            self.assertEqual(code,200)
            if status['state']=='completed':
                self.assertEqual(status['progress']['completed_days'],status['progress']['total_days'])
                code,result=self.call(uri+'/result',headers=key)
                self.assertEqual(code,200)
                return result
            self.assertNotIn(status['state'],('failed','cancelled'))
            time.sleep(.1)
        self.fail('real engine timed out')

    def test_real_run_key_and_unchanged_archive(self):
        self.assertIn('live-setup',self.call('/')[1])
        self.assertIn('Run simulation',self.call('/live.html')[1])
        self.assertNotIn('fixture-only-private-token',self.call('/live.js')[1])
        self.assertEqual(self.call('/api/v1/jobs',{'days':2})[0],401)
        code,cap=self.call(PATH)
        self.assertTrue(cap['enabled']);self.assertEqual(code,200)
        code,job=self.call(PATH,{'days':2,'population':10,'seed':71,'automation':0.5,'regime':'hybrid','overrides':{'config.resource_start':42}})
        self.assertEqual(code,202);self.assertTrue(re.fullmatch('[0-9a-f]{64}',job['key']))
        uri=PATH+'/'+job['id']
        for path in (uri,uri+'/result','/api/v1/jobs/'+job['id']):
            self.assertIn(self.call(path)[0],(401,404))
            self.assertIn(self.call(path,headers={'X-Anth-Run-Key':'f'*64})[0],(401,404))
        with sqlite3.connect(Path(self.tmp.name)/'jobs.sqlite3') as db:
            self.assertNotEqual(db.execute('SELECT key_hash FROM public_runs').fetchone()[0],job['key'])
        r=self.await_run(job)
        self.assertEqual(r['category'],'newly_executed_simulation')
        self.assertEqual(r['config']['seed'],71)
        self.assertEqual(r['config']['overrides']['config.resource_start'],42)
        self.assertEqual(len(r['daily']),2)
        self.assertIsNotNone(r['metrics']['essential_fill_rate'])
        trace=r['replay']
        self.assertEqual((trace['format'],trace['population'],len(trace['days'])),('engine-ticks-v1',10,2))
        for day in trace['days']:
            self.assertEqual(len(day['samples']),6)
            self.assertTrue(all(len(sample[1])==30 for sample in day['samples']))
            for _,moves in day['samples']:
                self.assertTrue(all(0<=v<trace['grid'] for i,v in enumerate(moves) if i%3!=2))
        orders=sum(d['new_essential_orders'] for d in trace['days'])
        filled=sum(d['fulfilled_essential_orders'] for d in trace['days'])
        self.assertAlmostEqual(min(1,filled/max(1,orders)),r['metrics']['essential_fill_rate'])
        self.assertEqual(sum(d['work_hours'] for d in trace['days']),sum(d['employment_hours'] for d in r['daily']))
        self.assertEqual(self.call('/data/runs.json')[0],200)
        self.assertEqual(self.call('/api/v1/validate',{'days':2},headers={'Authorization':'Bearer fixture-only-private-token'})[0],200)

    def test_rejects_out_of_range_and_cross_site(self):
        for data in ({'population':61},{'days':366},{'name':'not allowed'},{'unexpected':9},
                     {'days':2,'shock':{'kind':'primary_material','start_day':1,'duration_days':2,'severity':.5}}):
            self.assertEqual(self.call(PATH,data)[0],400)
        self.assertEqual(self.call(PATH,{'days':2},headers={'Sec-Fetch-Site':'cross-site'})[0],403)

    def test_persistent_quota(self):
        dbpath=Path(self.tmp.name)/'jobs.sqlite3'
        with sqlite3.connect(dbpath) as db:
            for i in range(12):
                db.execute('INSERT INTO public_runs VALUES (?,?,?)',(f'{i:024x}','0'*64,time.time()))
        code,body=self.call(PATH,{'days':1})
        self.assertEqual(code,429)
        self.assertEqual(body['error']['code'],'daily_limit')
        self.assertGreater(body['error']['retry_after_seconds'],0)

if __name__=='__main__':unittest.main(verbosity=2)
