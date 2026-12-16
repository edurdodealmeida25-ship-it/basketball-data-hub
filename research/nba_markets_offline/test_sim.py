import unittest
import tempfile
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sim

NOW = '2026-12-16T12:00:00+00:00'
T = int(sim.stamp(NOW).timestamp())


class Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.csv = self.root/'ledger.csv'
        self.rows = sim.reconcile(sim.ROOT/'base.csv')
        sim.write(self.rows, self.csv)
        self.b = sim.Budget(self.root/'db', self.csv)

    def cost(self, n, when=NOW):
        self.csv.unlink()
        sim.write([dict(self.rows[0], credits=str(n), fetched_at_utc=when)], self.csv)

    def attempt(self, key):
        return self.b.request(key, NOW, lambda: True)

    def test_reconcile(self):
        self.assertEqual(sim.read(sim.ROOT/'conciliado.csv'), sim.reconcile(self.csv))
        self.assertEqual(sum(int(r['credits']) for r in self.rows), 522)
        self.assertEqual(sum(int(r['credits']) for r in self.rows if r['kind']=='mercados_site'),120)
        self.csv.unlink()
        sim.write(self.rows + sim.read(sim.ROOT/'ajustes.csv'), self.csv)
        self.assertRaises(ValueError, sim.reconcile, self.csv)

    def test_last(self):
        self.cost(599)
        def try_one(k):
            try:
                return self.attempt(str(k))
            except RuntimeError:
                return False
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(try_one, range(8))), 1)

    def test_month(self):
        self.cost(40000, '2026-12-01T00:00:00Z')
        self.assertRaises(RuntimeError, self.attempt, 'x')
        self.cost(40000, '2026-11-16T12:00:00Z')
        self.assertTrue(self.attempt('x'))

    def test_failure(self):
        self.cost(599)
        self.assertRaises(TimeoutError, self.b.request, 'x', NOW, lambda: (_ for _ in ()).throw(TimeoutError()))
        self.assertRaises(RuntimeError, self.attempt, 'y')

    def test_bad(self):
        self.attempt('a')
        self.assertRaises(sqlite3.IntegrityError, self.attempt, 'a')
        self.csv.write_text('invalid')
        self.assertRaises(ValueError, self.attempt, 'b')
        self.csv.unlink()
        self.assertRaises(FileNotFoundError, self.attempt, 'c')

    def replay(self, run, pages, cap=100, repeated=False):
        def fixture(k, cursor):
            if k == 'events':
                return dict(items=[dict(id=str(i), start=T+300, name='teste') for i in range(len(pages))])
            i, n = map(int, k.split('/'))
            return dict(items=[[0]*12], complete=n+1 == pages[i], next_cursor='same' if repeated else str(n+1))
        return sim.collect(self.b, run, lambda: NOW, fixture, cap)

    def test_replay(self):
        for i, pages in enumerate([[42], [33], [42], [1,1], [40,42]]):
            result = self.replay(str(i), pages)
            self.assertEqual([len(e['rows']) for e in result], pages)
            with sqlite3.connect(self.b.db) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM calls').fetchone()[0],
                                 [43,77,120,123,206][i])

    def test_partial(self):
        self.assertRaises(ValueError, self.replay, 'a', [5], 10, True)
        self.assertRaises(RuntimeError, self.replay, 'b', [5], 3)
        self.assertRaises(ValueError, self.replay, 'c', [86])

    def test_inbox(self):
        data = self.replay('a', [1,2])
        path = sim.package([], data, self.root/'esportes')
        saved = path.read_bytes()
        self.assertRaises(ValueError, sim.package, data, [dict(data[0],complete=False)], path.parent)
        self.assertEqual(saved, path.read_bytes())
        sim.package(data, data[:1], path.parent)
        self.assertEqual(saved, path.read_bytes())

    def test_window(self):
        self.assertEqual([e['start'] for e in sim.plan([dict(start=t) for t in [0,7201,7200,1]],0)], [1,7200])
