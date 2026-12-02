"""Testes da auditoria aprofundada (ops/audit_deep.py)."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit_deep as A   # noqa: E402


def test_poisson_binomial_matches_binomial():
    from math import comb
    p, n, k = 0.6, 10, 4
    exact = sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))
    assert abs(A.poisson_binomial_cdf([p] * n, k) - exact) < 1e-12


def _row(**kw):
    base = dict(metric="pts", side="Over", line=17.5, real=16.0, resultado="não bateu", v3_min=35.0, v71_mean=21.8)
    base.update(kw)
    return NS(**base)


def test_minutes_is_main_cause_when_only_minutes_fell():
    r = _row()
    box = NS(minutes_numeric=25.0, pts=16.0, tsa=12.0, fga=10, fta=4.5, fg3a=3, fg3m=1, reb_pct=0.1, ast_pct=0.1, pf=2)
    ref = dict(tsa_pm=12.0 / 25.0, ts=16.0 / 24.0, fg3a_pm=0.1, fg3_pct=0.3, reb_pct=0.1, ast_pct=0.1)
    comp = A.components(r, box, ref, None, {}, None, None)
    main, sec, flags = A.attribute(r, comp, box, {}, None, None)
    assert main == "minutos" and abs(comp["minutos"] - 25 / 35) < 1e-9 and sec is None


def test_under_miss_with_volume_up_and_variance_when_nothing_moved():
    r = _row(side="Under", line=20.5, real=24.0, v3_min=33.0)
    box = NS(minutes_numeric=33.0, pts=24.0, tsa=20.0, fga=18, fta=4.5, fg3a=8, fg3m=3, reb_pct=0.1, ast_pct=0.1, pf=1)
    ref = dict(tsa_pm=14.0 / 33.0, ts=24.0 / 40.0, fg3a_pm=0.2, fg3_pct=0.35, reb_pct=0.1, ast_pct=0.1)
    main, _, _ = A.attribute(r, A.components(r, box, ref, None, {}, None, None), box, {}, None, None)
    assert main == "volume"
    box2 = NS(minutes_numeric=33.0, pts=21.0, tsa=14.0, fga=12, fta=4.5, fg3a=6, fg3m=2, reb_pct=0.1, ast_pct=0.1, pf=1)
    ref2 = dict(tsa_pm=14.0 / 33.0, ts=21.0 / 28.0, fg3a_pm=0.2, fg3_pct=0.35, reb_pct=0.1, ast_pct=0.1)
    r2 = _row(side="Under", line=20.5, real=21.0, v3_min=33.0)
    main2, _, flags2 = A.attribute(r2, A.components(r2, box2, ref2, None, {}, None, None), box2, {}, None, None)
    assert main2 == "variancia" and "perdeu por pouco" in flags2


def test_hypotheses_are_one_row_each_and_never_touch_engine():
    g = pd.DataFrame(dict(side=["Over", "Over", "Under"], metric=["reb", "pts", "pts"], chance=[0.6, 0.65, 0.62],
                          resultado=["não bateu", "bateu", "bateu"], klass=["Convergência forte", "Convergência moderada", "Convergência moderada"]))
    causes = [dict(resultado="não bateu", main="volume", game="A@B")]
    h = A.hypotheses("2026-11-30", g, causes, None, pd.DataFrame(columns=["kind", "v3_min"]), [])
    assert sorted(h.hyp) == [x[0] for x in A.HYP] and h.target_date.eq("2026-11-30").all()
    assert bool(h.set_index("hyp").loc["H7", "present"]) and bool(h.set_index("hyp").loc["H3", "present"])
    assert A.FROZEN_SHA.startswith("c75efdd")
