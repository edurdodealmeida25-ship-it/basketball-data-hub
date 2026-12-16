import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
import gzip
import json
import pandas as pd
import bridge as b
from sim import ROOT, read, collect, stamp

sys.path.insert(0, str(ROOT.parents[1]/'ops'))
import odds_br
import scheduler

N = '2026-12-16T12:00:00.000000+00:00'
T = int(stamp(N).timestamp())


def race(args):
    path, n = args
    gate = b.Gate(b.Store(path),n,'coletar','T60')
    try:
        return gate.request(str(n),N,lambda: True)
    except RuntimeError as e:
        if str(e) != 'Sem saldo':
            raise
        return False


class Bridge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = b.Path(tmp.name)
        self.rows = read(ROOT/'conciliado.csv')
        self.store = b.sandbox(self.root/'git',self.rows)
        self.site = b.Gate(self.store,100,'mercados_site','T60')

    def test_last(self):
        s = b.sandbox(self.root/'race',[dict(self.rows[-1],credits=599)])
        with ProcessPoolExecutor(4) as p:
            self.assertEqual(sum(p.map(race,[(s.path,i) for i in range(4)])),1)
        self.assertEqual(len(s.read()[1]),2)

    def test_timeout(self):
        def fail():
            raise TimeoutError
        self.assertRaises(TimeoutError,self.site.request,'round1',N,fail)
        self.assertRaises(RuntimeError,self.site.request,'round1',N,fail)
        _,rows,journal=self.store.read()
        self.assertEqual(len(rows),96)
        self.assertEqual(next(iter(journal.values()))['state'],'pending')

    def test_motor(self):
        t = pd.Timestamp(N)
        for kind in ['coletar','abertura']:
            gate=b.Gate(self.store,101,kind,'T60' if kind=='coletar' else 'ABERTURA')
            def stub(path,params,key):
                return gate.request(path,N,lambda:(200 if path=='events' else 503,{}))
            with patch.object(odds_br,'get',stub), patch('socket.socket.connect',side_effect=AssertionError):
                odds_br.events('fake',t,t+pd.Timedelta(hours=1))
                odds_br.snapshot('fake','42')
        self.site.request('round2',N,lambda: {})
        head,rows,_=self.store.read()
        self.assertEqual(sum(int(r['http_fail']) for r in rows[-5:]),2)
        f=self.root/'csv'
        f.write_text(self.store.git('show',head+':'+b.CSV))
        self.assertEqual(odds_br.budget(f,t),(93,527))

    def test_scheduler_inbox(self):
        fx=pd.DataFrame([dict(game_id='espn:1',matchup='A@B',state='pre',start_utc=pd.Timestamp(N)+pd.Timedelta(minutes=75))])
        args=(scheduler,fx,self.root,'2026-12-16',pd.Timestamp(N),{'espn:1':'42'})
        self.assertEqual(b.due(*args,inflight={('espn:1','T60')}),[])
        ids=b.due(*args)
        self.assertEqual(ids,['42'])
        def fixture(k,cursor):
            if k=='events':
                return dict(items=[dict(id=i,start=T+4500,name='A@B') for i in ids])
            return dict(items=[['a']*9+[1.5,True,N]],complete=True)
        games=collect(self.site,'date-window',lambda:N,fixture,10)
        args=([],games,self.root/'esportes',{'42':T+4500})
        p=b.stage(*args)
        saved=p.read_bytes()
        self.assertEqual(json.loads(gzip.decompress(saved)),games)
        b.stage(*args)
        self.assertEqual(len(self.store.read()[2]),2)
        games[0]['rows'][0][9]='bad'
        self.assertRaises(ValueError,b.stage,*args)
        self.assertEqual(p.read_bytes(),saved)

    def test_caps(self):
        for amount,time,kind in [(400,N,'mercados_site'),(40000,'2026-12-01T00:00:00Z','abertura')]:
            store=b.sandbox(self.root/str(amount),[dict(self.rows[-1],credits=amount,fetched_at_utc=time,kind=kind)])
            gate=b.Gate(store,102,kind,'test')
            self.assertRaises(RuntimeError,gate.request,'a',N,lambda:True)
            if amount==400:
                self.assertTrue(b.Gate(store,103,'abertura','ABERTURA').request('e',N,lambda:True))

    def test_bad_clock_and_invalid_round(self):
        self.assertRaises(ValueError,self.site.request,'a','2026-12-10T00:00:00Z',lambda: True)
        self.assertRaises(ValueError,b.stage,[],[dict(id='99',start=T)],self.root,{})
        self.assertEqual(self.store.read()[2],{})

    def test_same_task_new_runner(self):
        self.site.request('window-1/events',N,lambda: {})
        retry=b.Gate(b.Store(self.store.path),104,'mercados_site','T60')
        self.assertRaises(RuntimeError,retry.request,'window-1/events',N,lambda: {})
        self.assertEqual(len(self.store.read()[1]),96)
