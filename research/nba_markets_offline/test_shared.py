import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
import bridge
import shared
import sim

NOW='2026-12-16T12:00:00.000000+00:00'


class SharedTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo=Path(tmp.name)/'server'
        self.repo.mkdir()
        (self.repo/'BDH_SANDBOX').touch()
        self.client=shared.Shared(self.repo)
        self.client.git(self.repo,'init','--bare')
        self.work=Path(tmp.name)/'worker'
        self.work.mkdir()
        self.client.git(self.work,'init','-q')
        self.lab=self.work/'lab'
        self.lab.mkdir()
        (self.lab/'README.md').write_text(shared.MARKER)
        (self.work/'preserve').write_text('keep')

    def seed(self,total):
        row=dict(sim.read(sim.ROOT/'base.csv')[0],credits=total,fetched_at_utc=NOW,kind='coletar')
        sim.write([row],self.lab/'usage.csv')
        (self.lab/'requests.json').write_text('{}')
        self.client.git(self.work,'add','.')
        self.client.git(self.work,'commit','-qm','initial')
        self.client.git(self.work,'push',str(self.repo),'HEAD:'+shared.REF)

    def test_race(self):
        self.seed(599)
        barrier=Barrier(2,timeout=10)
        called=[]
        def worker(i):
            client=shared.Shared(self.repo)
            first=True
            def change(fn):
                def apply(rows,journal):
                    nonlocal first
                    if first:
                        first=False
                        barrier.wait()
                    fn(rows,journal)
                client.change(apply)
            class Wrapped:
                pass
            store=Wrapped()
            store.change=change
            try:
                bridge.Gate(store,i,'coletar','TEST').request(str(i),NOW,lambda:called.append(i))
                return 'ok'
            except RuntimeError as e:
                return str(e)
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(worker,[2,3]),['ok','Sem saldo'])
        self.assertEqual(len(called),1)
        self.assertEqual(self.client.git(self.repo,'show',shared.REF+':preserve'),'keep')
        self.assertIn('response',self.client.git(self.repo,'show',shared.REF+':lab/requests.json'))

    def test_retry(self):
        self.seed(50)
        def broken():
            raise TimeoutError
        for err in (TimeoutError, RuntimeError):
            gate=bridge.Gate(shared.Shared(self.repo),10,'coletar','TEST')
            self.assertRaises(err,gate.request,'round1',NOW,broken)
        self.assertIn('pending',self.client.git(self.repo,'show',shared.REF+':lab/requests.json'))

    def test_integrity(self):
        self.assertRaises(ValueError,shared.validate,[{},{}],{})
        self.assertRaises(ValueError,shared.Shared,self.work)

    def test_window_to_inbox(self):
        import gzip
        import json
        import pandas as pd
        from test_bridge import scheduler
        self.seed(100)
        t=pd.Timestamp(NOW)
        start=int(t.timestamp())+4500
        fx=pd.DataFrame([dict(game_id='espn:1',matchup='A@B',state='pre',
                              start_utc=t+pd.Timedelta(minutes=75))])
        ids=bridge.due(scheduler,fx,self.work,'2026-12-16',t,{'espn:1':'42'})
        calls=[]
        def fixture(k,cursor):
            calls.append((k,cursor))
            if k=='events':
                return dict(items=[dict(id=i,start=start,name='A@B') for i in ids])
            return dict(items=[['book']*9+[1.75,True,NOW]],complete=cursor=='2',next_cursor='2')
        def collect(run):
            gate=bridge.Gate(shared.Shared(self.repo),run,'mercados_site','T60')
            return sim.collect(gate,'20261216-T60-42',lambda:NOW,fixture,5)
        result=collect(21)
        dest=self.work/'esportes'
        path=bridge.stage([],result,dest,{'42':start})
        self.assertEqual(len(json.loads(gzip.decompress(path.read_bytes()))[0]['rows']),2)
        self.assertRaisesRegex(RuntimeError,'já reservada',collect,22)
        bridge.stage([],result,dest,{'42':start})
        self.assertEqual(len(calls),3)
        journal=json.loads(self.client.git(self.repo,'show',shared.REF+':lab/requests.json'))
        self.assertEqual([x['state'] for x in journal.values()],['response']*3)
