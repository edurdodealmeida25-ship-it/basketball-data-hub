import datetime as dt
import tempfile
import unittest
from pathlib import Path

import nba_aviso_site as A

U = dt.timezone.utc


class TAvisoSite(unittest.TestCase):
    def test_ultima_edicao(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'reports' / '2026-12-18'
            p.mkdir(parents=True)
            for n in ('BDH_2026-12-18_PRELIMINAR_INTEL_20261218T102359Z.json.gz',
                      'BDH_2026-12-18_T60_INTEL_20261218T222433Z.json.gz',
                      'BDH_2026-12-18_T60_INTEL_PACOTE_ESPORTE_20261218T232433Z.json',   # pacote não conta
                      'BDH_2026-12-18_T60_ESCALACAO_20261218T232433Z.json'):
                (p / n).write_text('x')
            agora = dt.datetime(2026, 12, 19, 1, 0, tzinfo=U)   # madrugada: rodada de 18/12
            self.assertEqual(A.ultima_edicao(d, agora), dt.datetime(2026, 12, 18, 22, 24, 33, tzinfo=U))
            self.assertIsNone(A.ultima_edicao(d, dt.datetime(2026, 12, 25, 12, 0, tzinfo=U)))

    def test_decidir(self):
        ed = dt.datetime(2026, 12, 18, 22, 24, 33, tzinfo=U)
        velho = {'status': 'completed', 'created_at': '2026-12-18T22:03:00Z'}
        novo = {'status': 'completed', 'created_at': '2026-12-18T22:30:00Z'}
        self.assertTrue(A.decidir(ed, [velho]))
        self.assertFalse(A.decidir(ed, [novo, velho]))
        self.assertFalse(A.decidir(ed, [{'status': 'in_progress', 'created_at': '2026-12-18T22:00:00Z'}, velho]))
        self.assertTrue(A.decidir(ed, []))
        self.assertFalse(A.decidir(None, [velho]))


if __name__ == '__main__':
    unittest.main()
