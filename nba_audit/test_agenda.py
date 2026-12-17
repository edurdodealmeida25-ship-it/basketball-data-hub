import unittest
from agenda import pd, conferir_janelas

class Agenda(unittest.TestCase):
    def test_janelas(self):
        t=pd.Timestamp('2026-12-19T01:00Z')
        s=pd.DataFrame(dict(game_id=['a','a'],mode=['T60','T30'],due_utc=[t-pd.Timedelta(minutes=i) for i in (60,30)]))
        r=s.assign(start_utc=t,generated_at_utc=s.due_utc,escopo='universo_m3')
        def teste(rel,agora=t+pd.Timedelta(hours=1)):
            return conferir_janelas(pd.concat([s,s]),rel,t-pd.Timedelta(hours=2),agora)
        self.assertEqual(teste([r,r]),(1,2,[],0))
        self.assertEqual(teste([]),(1,2,[('a',t,'T30'),('a',t,'T60')],1))
        self.assertEqual(teste([r.iloc[:1]]),(1,2,[('a',t,'T30')],0))
        self.assertEqual(teste([r.assign(generated_at_utc=t)]),teste([]))
        self.assertEqual(teste([r.assign(game_id='b')]),teste([]))
        self.assertEqual(teste([],t),(0,0,[],0))

    def test_previa(self):
        from agenda import comparar_previa
        t=pd.Timestamp('2026-12-19T01:00Z')
        p=pd.DataFrame(dict(game_id=['a','b'],start_utc=t))
        s=pd.DataFrame(dict(game_id=['a'],mode=['T60'],due_utc=t-pd.Timedelta(hours=1)))
        def medir(x,agora=t+pd.Timedelta(hours=1)):
            return comparar_previa(p,x,t-pd.Timedelta(days=1),agora)
        self.assertEqual(medir(s,t),(0,[],[]))
        self.assertEqual(medir(s),(4,[('a','T30'),('b','T60'),('b','T30')],[]))
        self.assertEqual(medir(s.assign(due_utc=t)),(2,[('b','T60'),('b','T30')],['a']))
        self.assertEqual(len(medir(s.iloc[:0])[1]),4)
