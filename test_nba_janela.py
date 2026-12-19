import datetime as dt
import tempfile
import unittest
from pathlib import Path

import nba_janela as J

U = dt.timezone.utc


def t(h, m=0, d=19):
    return dt.datetime(2026, 12, d, h, m, tzinfo=U)


class Janela(unittest.TestCase):
    def test_janela(self):
        ini = [t(0), t(0, 30), t(1)]
        self.assertIsNone(J.decidir(ini, [], t(22, 30, 18)))           # 90 min antes: cedo
        self.assertEqual(J.decidir(ini, [], t(22, 40, 18)), t(0))      # 80 min antes
        self.assertEqual(J.decidir(ini, [], t(22, 55, 18)), t(0))      # 65 min antes: último ponto
        self.assertEqual(J.decidir([t(0)], [], t(22, 56, 18)), None)    # 64 min antes: fora
        self.assertEqual(J.decidir(ini, [], t(23, 15, 18)), t(0, 30))  # o das 00h30 UTC
        self.assertIsNone(J.decidir([t(0), t(2)], [], t(23, 30, 18)))   # entre janelas

    def test_lote_ja_feito(self):
        ini = [t(0)]
        feito = [t(22, 41, 18).isoformat(), '1', 'NBA_FULL', 'full', '13', '12', '12', '0']
        self.assertIsNone(J.decidir(ini, [feito], t(22, 50, 18)))
        reservado = [t(22, 41, 18).isoformat(), '1', 'NBA_FULL', 'reserved', '55', '0', '0', '0']   # em curso
        self.assertIsNone(J.decidir(ini, [reservado], t(22, 50, 18)))
        vazio = [t(22, 41, 18).isoformat(), '1', 'NBA_FULL', 'full', '1', '0', '0', '0']   # lote sem eventos não cobre
        self.assertEqual(J.decidir(ini, [vazio], t(22, 50, 18)), t(0))
        antigo = [t(21, 19, 18).isoformat(), '1', 'NBA_FULL', 'full', '13', '12', '12', '0']   # antes da janela
        self.assertEqual(J.decidir(ini, [antigo], t(22, 50, 18)), t(0))
        orfa = [t(22, 15, 18).isoformat(), '1', 'NBA_FULL', 'reserved', '55', '0', '0', '0']   # 35 min: lote caiu
        self.assertEqual(J.decidir(ini, [orfa], t(22, 50, 18)), t(0))
        falhou = [t(22, 41, 18).isoformat(), '1', 'NBA_FULL', 'full', '13', '12', '12', '1']
        self.assertEqual(J.decidir(ini, [falhou], t(22, 50, 18)), t(0))
        margem = [t(22, 36, 18).isoformat(), '1', 'NBA_FULL', 'full', '13', '12', '12', '0']   # 5 min antes da janela conta
        self.assertIsNone(J.decidir(ini, [margem], t(22, 50, 18)))
        cedo = [t(22, 34, 18).isoformat(), '1', 'NBA_FULL', 'full', '13', '12', '12', '0']
        self.assertEqual(J.decidir(ini, [cedo], t(22, 50, 18)), t(0))
        outro = [t(22, 41, 18).isoformat(), '1', 'FUT_PRICE', 'full', '8', '7', '5', '0']
        self.assertEqual(J.decidir(ini, [outro], t(22, 50, 18)), t(0))

    def test_arquivos(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'prospective' / '2026-12-18'
            (p / '20261218T101956Z').mkdir(parents=True)
            (p / '20261218T222308Z').mkdir()
            (p / '20261218T101956Z' / 'fixtures.csv').write_text('game_id,start_utc\na,2026-12-19T03:00:00+00:00\n')
            (p / '20261218T222308Z' / 'fixtures.csv').write_text(
                'game_id,start_utc\na,2026-12-19T00:00:00+00:00\nb,2026-12-19T00:00:00+00:00\nc,2026-12-19T01:00:00+00:00\n')
            self.assertEqual(J.inicios(d, t(23, 0, 18)), [t(0), t(1)])   # a mais nova, sem repetir horário
            self.assertEqual(J.inicios(d, t(9, 0, 18)), [])               # rodada de 17/12 sem pasta
            (Path(d) / 'ops').mkdir()
            (Path(d) / 'ops' / 'oddsbr_usage.csv').write_text('at,run,mode,kind,credits,games,events,fail\nx,1,NBA_FULL,full,1,1,1,0\n')
            self.assertEqual(len(J.lotes(d)), 1)



class Agenda(unittest.TestCase):
    def test_capturas_reduzidas(self):
        # Eduardo, 19/12/2026: "Reduzir". Só 1 cron de manhã; sem captura a cada edição do motor.
        f = Path(__file__).resolve().parent / '.github' / 'workflows' / 'nba-full.yml'
        if not f.is_file():   # o job do nba-full.yml roda este teste num checkout parcial, sem .github/
            self.skipTest('sem .github/ neste checkout')
        y = f.read_text(encoding='utf-8')
        on = y.split('\njobs:', 1)[0]
        self.assertNotIn('workflow_run:', on)
        self.assertEqual(on.count('- cron:'), 1)
        self.assertIn("- cron: '20 14 * * *'", on)
        self.assertIn('workflow_dispatch:', on)   # o laço (nba_janela) dispara por aqui


if __name__ == '__main__':
    unittest.main()
