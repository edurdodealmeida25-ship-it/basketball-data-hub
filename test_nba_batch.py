import base64,csv,datetime as dt,subprocess,unittest
from unittest.mock import patch
import nba_full as m

class Batch(unittest.TestCase):
    def setUp(self):
        self.start=dt.datetime(2026,12,16,21,tzinfo=dt.timezone.utc)
        self.rows=['at,run,mode,kind,credits,games,events,fail']
        self.saved=[]
        def read(path):
            return dict(content=base64.b64encode(('\n'.join(self.rows)+'\n').encode()),sha=str(len(self.rows)))
        for ctx in (patch.multiple(m,create=True,start=self.start,run='123',limit=55,calls=3,
                                    games=[],events=[],failed=False,ADJUST='',read=read),
                    patch.object(m.time,'sleep'),patch.object(m,'get',side_effect=AssertionError)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def race(self,credits):
        def save(path,data,sha):
            if not self.saved:
                self.saved.append(None)
                self.rows.append(f'{self.start.isoformat()},999,T15,full,{credits},0,0,0')
                raise m.Conflict()
            self.assertEqual(sha,str(len(self.rows)))
            self.saved.append(list(csv.reader(data.decode().splitlines())))
        return patch.object(m,'put',side_effect=save)

    def test_reserve(self):
        with self.race(5):m.ledger()
        self.assertEqual([r[1] for r in self.saved[-1]],['run','999','123'])
    def test_recheck_budget(self):
        with self.race(480),self.assertRaises(SystemExit):m.ledger()
        self.assertEqual(self.saved,[None])
    def test_settle(self):
        self.rows.append(f'{self.start.isoformat()},123,NBA_FULL,reserved,55,0,0,0')
        with self.race(5):m.ledger(True)
        self.assertEqual(self.saved[-1][1][3:5],['full','3'])
        self.assertEqual(self.saved[-1][2][1],'999')
    def test_http(self):
        for code,count,exc in [(409,5,m.Conflict),(403,1,subprocess.CalledProcessError)]:
            response=subprocess.CompletedProcess([],1,stderr=f'gh: conflict (HTTP {code})'.encode())
            with patch.object(m.subprocess,'run',return_value=response) as mock,self.assertRaises(exc):
                m.retry_write(m.put,'test',b'test')
            self.assertEqual(mock.call_count,count)
