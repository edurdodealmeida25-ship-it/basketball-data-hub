import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import livro as L  # noqa: E402

T = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731


def test_grupo():
    assert L.group(1.0, 0.4) == "promovido" and L.group(0.0, 1.0) == "rebaixado"
    assert L.group(1.0, 0.6) == "titular_estavel" and L.group(0.0, 0.2) == "reserva_estavel"


def test_mercado_so_vale_depois_da_escalacao_e_das_projecoes():
    files = [(T("2026-12-07T00:20"), "t30"), (T("2026-12-07T00:46"), "t15")]
    has = {"t30": [1], "t15": [1]}
    q, ok, why = L.pick_market(files, lambda f: f, T("2026-12-07T00:41"), T("2026-12-07T00:44"), lambda f: has[f])
    assert ok and why == ""
    q, ok, why = L.pick_market(files[:1], lambda f: f, T("2026-12-07T00:41"), T("2026-12-07T00:44"), lambda f: has[f])
    assert not ok and "anterior" in why and len(q)            # o caso fica no livro, marcado como inválido
    q, ok, why = L.pick_market(files, lambda f: f, T("2026-12-07T00:41"), None, lambda f: [])
    assert not ok and not len(q) and "sem mercado" in why
    assert L.pick_market([], lambda f: f, T("2026-12-07T00:41"), None, lambda f: [])[2] == "sem coleta de odds"
