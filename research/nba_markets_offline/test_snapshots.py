import unittest
from copy import deepcopy
import snapshots


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.p = dict(event=dict(event_id=12,sport='basketball',league='NBA',start_time=123,
                                 away_team='Away',home_team='Home'),at='2026-01-01T00:00:00Z',
                      data=dict(event_id='12',complete=True,stale_bookmakers=['book'],
                                items=[dict(event_id=12,bookmaker='book',bet_type='total',
                                            odds='1.75',line=0)]))

    def test_fields(self):
        self.p['data']['items'].extend([dict(event_id=12,is_available=False,odds=3),
                                        dict(event_id=12,odds=None)])
        g, = snapshots.convert([self.p])
        self.assertEqual(g['rows'],[['book','total','','','','','','0','',1.75,True,self.p['at']]])
        self.assertEqual(g['name'],'Away @ Home')

    def test_incomplete(self):
        self.p['data'].update(complete=False,next_cursor='x')
        self.assertRaises(ValueError,snapshots.convert,[self.p])
        self.assertRaisesRegex(ValueError,'repetido',snapshots.convert,[self.p,self.p])

    def test_invalid(self):
        for val in [False,0,-1,'nan','inf']:
            self.p['data']['items'][0]['odds']=val
            self.assertRaises(ValueError,snapshots.convert,[self.p])

    def test_wrong_game(self):
        self.p['data']['items'][0]['event_id']=21
        self.assertRaises(ValueError,snapshots.convert,[self.p])

    def test_pages(self):
        first=deepcopy(self.p)
        first['data'].update(complete=False,next_cursor='x')
        self.p['at']='2026-01-01T00:01:00Z'
        g,=snapshots.convert([first,self.p])
        self.assertEqual([r[-1] for r in g['rows']],[first['at'],self.p['at']])
        self.assertRaises(ValueError,snapshots.convert,[self.p,first])
