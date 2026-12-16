import csv
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
import batch
import shared
import test_shared as lab


class Batch(unittest.TestCase):
    setUp = lab.SharedTest.setUp
    seed = lab.SharedTest.seed

    def inspect(self):
        def show(name):
            return self.client.git(self.repo, 'show', shared.REF+':lab/'+name)
        rows = list(csv.DictReader(show('usage.csv').splitlines()))
        journal = json.loads(show('requests.json'))
        shared.validate(rows, journal)
        return rows, journal

    def replay(self, window, pages, cap=50, run=2):
        def fixture(k, cursor):
            if k == 'events':
                return dict(items=[dict(id=str(i), name='test', start=1797422700)
                                   for i in range(len(pages))])
            i, n = map(int, k.split('/'))
            return dict(items=[[0]*12], complete=n+1 == pages[i], next_cursor=str(n+1))
        return batch.collect(self.client,run,window,lambda:lab.NOW,fixture,cap)

    def test_history_and_writes(self):
        self.seed(1)
        for i, pages in enumerate([[42],[33],[42],[1,1],[40,42]]):
            self.replay(str(i),pages,90 if i==4 else 50)
        rows, journal = self.inspect()
        self.assertEqual([int(r['credits']) for r in rows[1:]], [43,34,43,3,83])
        self.assertEqual(sum(x['used'] for x in journal.values()),206)
        commits = int(self.client.git(self.repo,'rev-list','--count',shared.REF))-1
        self.assertEqual(commits,10)
        print('206 simulated calls, 5 batches, 10 commits')

    def test_refund_and_duplicate(self):
        self.seed(550)
        self.replay('a',[33])
        self.assertRaises(RuntimeError,self.replay,'a',[1],16,3)
        self.replay('b',[15],16)
        self.assertRaises(RuntimeError,self.replay,'c',[],1)

    def test_timeout(self):
        self.seed(550)
        def fail(*args):
            raise TimeoutError
        self.assertRaises(TimeoutError,batch.collect,self.client,2,'a',lambda:lab.NOW,fail)
        self.assertRaises(RuntimeError,self.replay,'b',[],1)
        rows,journal = self.inspect()
        self.assertEqual(rows[-1]['credits'],'50')
        self.assertEqual(next(iter(journal.values()))['state'],'pending')

    def test_midnight(self):
        self.seed(1)
        times=iter([lab.NOW,'2026-12-17T00:00:00Z'])
        self.assertRaisesRegex(RuntimeError,'UTC',batch.collect,self.client,2,'a',
                               lambda:next(times),lambda *_:self.fail())
        self.assertEqual(self.inspect()[0][-1]['credits'],'50')

    def test_exhaustion(self):
        self.seed(10)
        self.assertRaisesRegex(RuntimeError,'Limite local',self.replay,'a',[5],3)
        self.assertEqual(self.inspect()[0][-1]['credits'],'3')

    def test_competing_batches(self):
        self.seed(550)
        barrier=Barrier(2,timeout=15)
        def worker(i):
            def wait(*args):
                barrier.wait()
                return dict(items=[])
            try:
                batch.collect(shared.Shared(self.repo),i,str(i),lambda:lab.NOW,wait)
                return 'ok'
            except RuntimeError as e:
                if 'Saldo insuficiente' not in str(e):
                    raise
                barrier.wait()
                return 'blocked'
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(worker,[2,3]),['ok','blocked'])
        self.assertEqual(len(self.inspect()[1]),1)
