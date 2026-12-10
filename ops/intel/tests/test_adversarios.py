"""Forma recente × adversários enfrentados (10/12): sem vazamento temporal e leitura descritiva."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[1])]
import adversarios as AD  # noqa: E402


def _base(bump=None):
    rng = np.random.default_rng(1)
    dates = pd.date_range("2026-10-25", periods=40, freq="2D")
    rows = []
    for i, d in enumerate(dates):
        for pid in range(1, 13):
            team, opp = 100 + pid % 2, 200 + (i % 6)
            rows.append(dict(player_id=pid, game_id=f"g{i}_{team}", game_date=d, season_label="2026-27", team_id=team, opp_team_id=opp, mins=30.0,
                             pts=float(rng.poisson(15 + (5 if opp == 200 else 0))), reb=float(rng.poisson(6)), ast=float(rng.poisson(4)),
                             fg3m=float(rng.poisson(2)), fga=12.0, fg3a=5.0, fta=3.0, blk=0.5))
    p = pd.DataFrame(rows)
    if bump is not None:
        p.loc[p.game_date == dates[bump], "pts"] += 50
    return p, dates


POS = {pid: "GFC"[pid % 3] for pid in range(1, 13)}


def test_concessao_so_com_jogos_anteriores():
    p, dates = _base()
    p2, _ = _base(bump=18)
    A = AD.AsOf(AD.player_games_pre(p, "2026-12-30"), POS, "pos")
    B = AD.AsOf(AD.player_games_pre(p2, "2026-12-30"), POS, "pos")
    assert A.get("2026-27", 200, "G", dates[18], "pts") == B.get("2026-27", 200, "G", dates[18], "pts")   # o jogo do dia não entra
    assert A.get("2026-27", 200, "G", dates[19], "pts") != B.get("2026-27", 200, "G", dates[19], "pts")   # entra no dia seguinte


def test_esperado_e_funcao_pre_jogo():
    p, _ = _base()
    q = AD.player_games_pre(p, "2026-12-30")
    x = q[q.player_id == 1].reset_index(drop=True)
    assert x.exp_pts.iloc[:AD.MIN_PRIOR].isna().all()
    i = 10
    assert np.isclose(x.exp_pts[i], x.pts.iloc[:i].sum() / x.mins.iloc[:i].sum() * x.mins[i])


def test_permissiva_a_posicao_aparece_e_leitura_nao_altera_quadro():
    p, dates = _base()
    A = AD.AsOf(AD.player_games_pre(p, "2026-12-30"), POS, "pos")
    assert A.get("2026-27", 200, "G", dates[-1], "pts")[0] > 1.05 > 0.95 > A.get("2026-27", 201, "G", dates[-1], "pts")[0]
    fr = p[p.player_id == 3].copy()
    fr["oppr_pts"] = 1.0
    for c in ["t_reb", "o_reb", "t_fgm", "t_fga", "t_fg3a", "t_fta", "t_pts", "t_ast"]:
        fr[c] = 100.0
    fr["fgm"], fr["ftm"], fr["glen"] = 5.0, 2.0, 48.0
    before = fr.copy()
    r = AD.reading(fr, "pts", "G", None, 200, "2026-12-30", A, None)
    pd.testing.assert_frame_equal(fr, before)
    assert r["sintese"] in ("sem tendência recente", "estrutural — contexto sustenta", "estrutural — contexto atenua", "mesma evidência",
                            "contexto contradiz", "sem explicação no contexto", "insuficiente")
    assert "sem multiplicador" in r["txt"]
    assert AD.reading(fr, "pts", None, None, 200, "2026-12-30", A, None)["sintese"] == "insuficiente"
