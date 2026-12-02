"""Testes dos experimentos em sombra A, B e C (ops/shadow_experiments.py) e da conferência da manhã (ops/shadow_audit.py).
Pedido do Eduardo de 02/12 ("A, B e C em sombra"): nada aqui toca V3/V7.1, seleções ou relatórios."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ops"))
import shadow_audit as SA   # noqa: E402
import shadow_experiments as SE   # noqa: E402


def _season(n_games=30, star_games=None, star_min=34.0, tid=1, day0="2026-10-20"):
    """Time sintético: 30 jogos; o 'astro' (id 99) joga só nos índices de star_games; o companheiro (id 11) joga todos."""
    dates = pd.date_range(day0, periods=n_games, freq="2D")
    t = pd.DataFrame(dict(game_id=[f"g{i}" for i in range(n_games)], team_id=tid, game_date=dates, season_label="2026-27"))
    rows = []
    for i, g in enumerate(t.game_id):
        rows.append(dict(game_id=g, team_id=tid, player_id=11, game_date=dates[i], season_label="2026-27", minutes_numeric=30.0))
        if star_games is None or i in star_games:
            rows.append(dict(game_id=g, team_id=tid, player_id=99, game_date=dates[i], season_label="2026-27", minutes_numeric=star_min))
    return pd.DataFrame(rows), t, dates[-1] + pd.Timedelta(days=2)


def test_frozen_config_is_complete():
    c = SE.CFG
    assert set(c["A"]["deslocamento_media"]) == {"pts", "reb", "ast", "fg3m"}
    assert all(v < 0 for v in c["A"]["deslocamento_media"].values())
    b = c["B"]["metricas"]["pts"]
    assert len(b["mu"]) == len(b["sd"]) == len(b["b"]) == 2


def test_return_today_detected_and_out_not_adjusted():
    p, t, day = _season(star_games=set(range(0, 20)))        # astro fora nos últimos 10 jogos
    r = SE.key_returns(p, t, [1], day, {})
    assert len(r) == 1 and r.iloc[0].j == 0 and r.iloc[0].returning_id == 99 and r.iloc[0].missed == 10 and bool(r.iloc[0].aplica)
    r2 = SE.key_returns(p, t, [1], day, {(99, 1): "out"})
    assert len(r2) == 1 and not bool(r2.iloc[0].aplica)


def test_recent_return_window_and_limits():
    p, t, day = _season(star_games=set(range(0, 15)) | {27, 28, 29})   # voltou há 3 jogos (índice 27), ficou 12 fora
    r = SE.key_returns(p, t, [1], day, {})
    assert list(r.j) == [3]
    p, t, day = _season(star_games=set(range(0, 15)) | {24, 25, 26, 27, 28, 29})   # voltou há 6 jogos: fora da janela
    assert SE.key_returns(p, t, [1], day, {}).empty
    p, t, day = _season(star_games=set(range(0, 20)), star_min=18.0)     # < 25 min: não é jogador-chave
    assert SE.key_returns(p, t, [1], day, {}).empty
    p, t, day = _season(star_games=set(range(0, 26)))                    # só 4 jogos fora: não conta
    assert SE.key_returns(p, t, [1], day, {}).empty


def test_return_uses_only_history_before_day():
    p, t, day = _season(star_games=set(range(0, 20)))
    fut = p.iloc[:1].assign(game_id="gx", game_date=day, player_id=99, minutes_numeric=40.0)
    assert len(SE.key_returns(pd.concat([p, fut]), t, [1], day, {})) == 1


def test_a_mean_offsets():
    off = SE.CFG["A"]["deslocamento_media"]["pts"]
    assert SE.a_mean(10.0, "pts", True) == 10.0 + off
    assert SE.a_mean(10.0, "pts", False) == 10.0
    assert SE.a_mean(0.1, "pts", True) == 0.0


def test_b_mean_matches_frozen_formula():
    c = SE.CFG["B"]["metricas"]["pts"]
    v71, v3m = 20.0, 30.0
    # Z exatamente na média do ajuste → correção zero
    redis_min = c["mu"][0] * v3m / v71
    rel = c["mu"][1] / v71
    assert np.isclose(SE.b_mean([v71], [v3m], [redis_min], [rel])[0], v71)
    # mais volume redistribuído (rel) aumenta a média quando o coeficiente é positivo
    up = SE.b_mean([v71], [v3m], [redis_min], [rel + 0.05])[0]
    assert (up > v71) == (c["b"][1] > 0)
    assert SE.b_mean([0.0], [30.0], [0.0], [0.0])[0] >= 0


def test_c_exclusion_rules():
    assert SE.c_exclusion("Convergência forte", "Under", "adversário +0,9 (110%, 5º vs G)") == "Under forte"
    assert SE.c_exclusion("Convergência forte", "Over", "x") == ""
    assert SE.c_exclusion("Convergência moderada", "Over", "adversário +1,1 (120%, 3º vs função, 40 atuações)") == "defesa por função"
    assert SE.c_exclusion("Convergência forte", "Under", "vs função") == "Under forte; defesa por função"
    assert SE.c_exclusion("Convergência moderada", "Under", None) == ""


def test_side_chance():
    assert SE.side_chance(0.7, "Over") == 0.7 and np.isclose(SE.side_chance(0.7, "Under"), 0.3)


def _shadow_file(path, mode, gen, start, v71=10.0, A=9.5, sel=False):
    pd.DataFrame([dict(mode=mode, target_date="2026-12-01", generated_at_utc=gen, game_id="espn:1", start_utc=start, team_id=1, player_id=7,
                       metric="pts", v3_min=30.0, v71_mean=v71, A_flag=True, A_mean=A, B_mean=v71 - 1, selecionado=sel, side="Over", line=9.5,
                       chance_prod=0.6, chance_A=0.55, chance_B=0.5, C_mantem=True)]).to_csv(path, index=False)


def test_pick_pregame_prefers_t60_and_drops_after_tip(tmp_path):
    a = tmp_path / "a.csv"; b = tmp_path / "b.csv"; c = tmp_path / "c.csv"
    _shadow_file(a, "PRELIMINAR", "2026-12-01T12:00:00+00:00", "2026-12-02T00:00:00+00:00", v71=1.0)
    _shadow_file(b, "T60", "2026-12-01T23:00:00+00:00", "2026-12-02T00:00:00+00:00", v71=2.0)
    _shadow_file(c, "T30", "2026-12-02T00:10:00+00:00", "2026-12-02T00:00:00+00:00", v71=3.0)   # depois do início: descartado
    d = SA.pick_pregame([a, b, c])
    assert len(d) == 1 and d.iloc[0].v71_mean == 2.0 and d.iloc[0]["mode"] == "T60"


def test_audit_day_appends_once(tmp_path):
    rep = tmp_path / "records" / "reports" / "2026-12-01"; rep.mkdir(parents=True)
    _shadow_file(rep / "BDH_2026-12-01_T60_SOMBRA_x.csv", "T60", "2026-12-01T23:00:00+00:00", "2026-12-02T00:00:00+00:00", sel=True)
    pl = tmp_path / "p.csv"
    pd.DataFrame([dict(player_id=7, game_date="2026-12-01", minutes_numeric=30, pts=12, reb=3, ast=2, fg3m=1)]).to_csv(pl, index=False)
    d = SA.evaluate_day(tmp_path / "records", pl, "2026-12-01")
    assert len(d) == 1 and d.iloc[0].acerto == 1.0 and d.iloc[0].err_v71 == 2.0 and d.iloc[0].err_A == 2.5
    sys.argv = ["x", "--records", str(tmp_path / "records"), "--players", str(pl), "--day", "2026-12-01"]
    SA.main(); SA.main()
    L = pd.read_csv(tmp_path / "records" / "ops" / "sombra_avaliacao.csv")
    assert len(L) == 1
    R = pd.read_csv(tmp_path / "records" / "ops" / "sombra_resumo.csv")
    assert set(R.experimento) == {"A", "B", "C"}


def test_wilson_and_boot():
    lo, hi = SA.wilson(6, 10)
    assert 0.29 < lo < 0.32 and 0.83 < hi < 0.86
    m, lo, hi = SA.boot([1, 1, 1, 1], ["a", "a", "b", "b"])
    assert m == lo == hi == 1


def test_d_relation_and_lookup():
    assert SE.d_relation("Over", "reduzido") == "conflito" and SE.d_relation("Under", "elevado") == "conflito"
    assert SE.d_relation("Over", "elevado") == "apoio" and SE.d_relation("Under", "reduzido") == "apoio"
    assert SE.d_relation("Over", "moderado") == "neutro" and SE.d_relation("Over", None) == "neutro"
    pot = pd.DataFrame([dict(team_id=1, metric="poss", klass="reduzido", tier="preditivo"),
                        dict(team_id=1, metric="fg3a", klass="elevado", tier="preditivo"),
                        dict(team_id=np.nan, metric="poss", klass="reduzido", tier="preditivo")])
    d = SE.d_lookup(pot)
    assert d[(1, "pts")] == ("poss", "reduzido", "preditivo") and d[(1, "fg3m")] == ("fg3a", "elevado", "preditivo")
    assert (1, "reb") not in d and SE.d_lookup(None) == {}
