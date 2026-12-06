"""Testes de reprodutibilidade das funções do E1 corrigido."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib as L  # noqa: E402


def test_role_groups():
    g = L.role_group([1, 0, 1, 0, 1], [1.0, -0.8, 0.2, 0.0, 0.6])
    assert list(g) == ["promovido", "rebaixado", "titular_estavel", "reserva_estavel", "promovido"]


def test_boot_pct_is_deterministic_and_signed():
    a, b = np.array([1.0, 1, 1, 1] * 10), np.array([2.0, 2, 2, 2] * 10)
    d = np.repeat(np.arange(10), 4)
    r1, r2 = L.boot_pct(a, b, d), L.boot_pct(a, b, d)
    assert r1 == r2 and r1[0] == -50.0 and r1[2] < 0


def test_team_scale_sums_to_total():
    proj = np.array([30.0, 30, 30, 30, 30, 30, 30, 30, 30, 30])
    out = L.team_scale(proj, ["g"] * 10, total=240.0, lam=1.0)
    assert abs(out.sum() - 300 * 0.8) < 1e-9          # 240/300 = 0,8 dentro do limite [0,75; 1,33]
    assert np.allclose(L.team_scale(proj, ["g"] * 10, lam=0.0), proj)


def test_shrink_rate_uses_previous_season_then_league():
    r = L.shrink_rate([10, 0], [20, 0], [0.5, np.nan], prior_rate=0.4)
    assert abs(r[0] - (10 + 100 * 0.5) / 120) < 1e-12 and abs(r[1] - 0.4) < 1e-12


def test_prob_metrics():
    br, ll = L.prob_metrics([0.5, 0.5], [1, 0])
    assert abs(br - 0.25) < 1e-12 and abs(ll - np.log(2)) < 1e-6
