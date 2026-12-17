from risco import *
import unittest
class TesteRisco(unittest.TestCase):
    def test_faixa(self):
        self.assertAlmostEqual(risco(25),(61+20*BASE)/246)
        self.assertEqual(risco(15),BASE)
    def test_ciclo(self):
        t=pd.Timestamp('2026-12-18T01:00Z')
        r=dict(game_id='g',player_id=4,target_date='2026-12-17',team_id=1,mode='T30',escopo='universo_m3',start_utc=t,generated_at_utc=t-pd.Timedelta(minutes=30),v3_min=30)
        a=pd.DataFrame([r,r])
        self.assertTrue(prever(a,t).empty)
        p=prever(a,t-pd.Timedelta(minutes=15))
        self.assertEqual(len(p),1)
        b=a.iloc[:1].assign(played=True,real_min=24)
        x=pd.concat([p.assign(recebido=t),p.assign(recebido=t-pd.Timedelta(minutes=10))])
        self.assertEqual(avaliar(x,b)['erros_6min'],1)
        self.assertEqual(avaliar(x,b.assign(played=False))['avaliados'],0)
        self.assertEqual(avaliar(x,b.assign(game_id='h'))['pendentes'],1)
    def test_cobertura(self):
        t=pd.Timestamp('2026-12-19T01:00Z')
        m=pd.DataFrame(dict(target_date='2026-12-18',game_id=['a','a','b'],player_id=[1,2,1],
            mode='T30',escopo='universo_m3',start_utc=t,generated_at_utc=t-pd.Timedelta(minutes=30)))
        agora=t+pd.Timedelta(hours=1)
        c=m.assign(recebido=t-pd.Timedelta(minutes=5))
        self.assertEqual(cobertura([m],[],t),(0,0,0,0))
        self.assertEqual(cobertura([m,m],[c.iloc[:1]],agora),(2,3,2,1))
        self.assertEqual(cobertura([m],[c.assign(recebido=t)],agora),(2,3,3,2))
        self.assertEqual(cobertura([m],[c,c],agora),(2,3,0,0))

    def test_reserva(self):
        t=pd.Timestamp('2026-12-18T01:00Z')
        x=pd.DataFrame({'start_utc':[t+pd.Timedelta(minutes=i) for i in [-1,0,1,30,31]]})
        self.assertEqual(reserva(x,t).index.tolist(),[2,3])

    def test_prioridade_utc(self):
        p=dict(game_id='g',player_id=1,target_date='2026-12-17',team_id=1,
               start_utc='2026-12-18T01:00Z',recebido='2026-12-18T00:52Z',
               generated_at_utc='2026-12-18T00:30Z',v3_min=21,risco=risco(21))
        nova=dict(p,generated_at_utc='2026-12-17T21:40-03:00',v3_min=33,risco=risco(33))
        x=pd.DataFrame([p,nova,dict(nova,recebido='2026-12-18T00:45Z')])
        for lote in [x,x.iloc[::-1]]:
            a=consolidar(lote)
            self.assertEqual(a.v3_min.tolist(),[33])
            self.assertEqual(a.recebido.iloc[0],pd.Timestamp('2026-12-18T00:45Z'))
        with self.assertRaisesRegex(ValueError,'conflitantes'):
            consolidar(pd.DataFrame([p,dict(nova,generated_at_utc=p['generated_at_utc'])]))
        with self.assertRaisesRegex(ValueError,'Risco'):
            consolidar(x.assign(risco=0))
