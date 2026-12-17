import unittest
from revisar import pd,revisar
class Teste(unittest.TestCase):
    def setUp(self):
        key=dict(target_date='2026-12-13',game_id='espn:1',player_id=7,team_id=12,start_utc='2026-12-13T22:00Z')
        self.book=pd.DataFrame([dict(**key,played=True,real_min=30,real_pts=16,real_reb=8,real_ast=2,real_fg3m=3)])
        self.row=pd.DataFrame([dict(**key,metric='pts',real=16,real_min=30,resultado='jogou',retorno=1,acerto_nossa_linha=True,generated_at_utc='2026-12-13T21:55Z')])
    def test_correto(self):
        self.assertEqual(revisar(self.row,self.book).situacao_auditoria.iloc[0],'válida')
    def test_troca(self):
        for key,v in [('game_id','espn:2'),('player_id',8),('team_id',13),('target_date','2026-12-14'),('real',15),('generated_at_utc','2026-12-13T22:00Z')]:
            with self.subTest(key=key):
                x=revisar(self.row.assign(**{key:v}),self.book)
                self.assertEqual(x.resultado.iloc[0],'quarentena')
                self.assertTrue(x[['real','real_min','retorno','acerto_nossa_linha']].isna().all().all())
    def test_duas_partidas(self):
        other=self.book.assign(game_id='espn:2',real_pts=3)
        x=revisar(self.row,pd.concat([other,self.book]))
        self.assertEqual(x.real.iloc[0],16)
    def test_duplicacao(self):
        with self.assertRaises(ValueError):revisar(self.row,pd.concat([self.book]*2))
    def test_sem_participacao(self):
        d=self.book.assign(played=False,real_pts=None,real_min=None)
        self.assertEqual(revisar(self.row,d).resultado.iloc[0],'quarentena')
        self.assertEqual(revisar(self.row.assign(real=None,real_min=None),d).situacao_auditoria.iloc[0],'sem participação')

class Controle(unittest.TestCase):
    def test_substituicao_e_duplicacao(self):
        from controle import novas, Counter
        ref=Counter(['a']*14)
        self.assertEqual(novas(ref,ref),0)
        self.assertEqual(novas(Counter(['a']*13+['b']),ref),1)
        self.assertEqual(novas(Counter(['a']*15),ref),1)
