import gzip
import json
from unittest.mock import patch
import unittest
import pandas as pd
import shared
import t60
import test_shared as lab
from test_bridge import scheduler


class Flow(unittest.TestCase):
    seed = lab.SharedTest.seed

    def setUp(self):
        lab.SharedTest.setUp(self)
        self.seed(10)
        self.now = pd.Timestamp(lab.NOW)
        self.games = [dict(id=str(i), name='test', start=int(self.now.timestamp())+60*m)
                      for i,m in enumerate([75,80,115],1)]
        self.fx = pd.DataFrame([dict(game_id='espn:'+e['id'], matchup='A@B', state='pre',
                                     start_utc=pd.Timestamp(e['start'],unit='s',tz='UTC'))
                                for e in self.games])
        self.mapping = {'espn:'+e['id']:e['id'] for e in self.games}
        self.calls = []
        self.inbox = self.work/'esportes'

    def fixture(self,path,cursor):
        self.calls.append(path)
        if path == 'events':
            return dict(items=self.games)
        return dict(items=[['test']*9+[1.9,True,lab.NOW]],complete=cursor=='next',next_cursor='next')

    def execute(self,run=10,inflight=frozenset()):
        return t60.execute(scheduler,self.fx,self.work,'2026-12-16',self.now,self.mapping,
                           shared.Shared(self.repo),run,lambda:lab.NOW,self.fixture,
                           self.inbox,inflight=inflight)

    def journal(self):
        return json.loads(self.client.git(self.repo,'show',shared.REF+':lab/requests.json'))

    def test_recover_after_inbox_failure(self):
        with patch('bridge.stage',side_effect=OSError):
            self.assertRaises(OSError,self.execute)
        self.assertFalse((self.inbox/'nba-markets.json.gz').exists())
        self.assertEqual(self.calls,['events','1/0','1/1','events','2/0','2/1'])
        journal = self.journal()
        self.assertEqual([v['used'] for v in journal.values()],[3,3])
        path = self.execute(11)
        self.assertEqual([e['id'] for e in json.loads(gzip.decompress(path.read_bytes()))],['1','2'])
        self.assertEqual(self.journal(),journal)
        self.assertEqual(len(self.calls),6)
        print('T60: 2 batches, 6 simulated calls, 0 extra calls on delivery retry')

    def test_inflight_and_overlap(self):
        self.assertIsNone(self.execute(inflight={('espn:1','T60'),('espn:2','T60')}))
        self.assertFalse(self.calls)
        self.execute(inflight={('espn:2','T60')})
        self.execute(11)
        self.assertEqual(len(self.calls),6)

    def test_invalid_mapping(self):
        self.mapping['espn:2']='1'
        self.assertRaises(ValueError,self.execute)
        self.assertEqual(self.journal(),{})

    def test_corruption(self):
        target = self.execute()
        saved = target.read_bytes()
        def corrupt(rows,journal):
            for v in journal.values():
                v['sha256']='bad'
        self.client.change(corrupt)
        self.assertRaisesRegex(ValueError,'alterado',self.execute,11)
        self.assertEqual(saved,target.read_bytes())
        self.assertEqual(len(self.calls),6)

    def test_late_delivery_only(self):
        starts = {e['id']:e['start'] for e in self.games}
        args = (self.client,'2026-12-16',['1','2'],starts,self.inbox,
                lambda:'2026-12-16T13:05:00Z')
        self.assertRaises(LookupError,t60.retry,*args)
        self.assertFalse(self.journal())
        with patch('bridge.stage',side_effect=OSError):
            self.assertRaises(OSError,self.execute)
        head = self.client.git(self.repo,'rev-parse',shared.REF)
        self.assertTrue(t60.retry(*args).is_file())
        self.assertEqual(self.client.git(self.repo,'rev-parse',shared.REF),head)
        self.assertEqual(len(self.calls),6)
