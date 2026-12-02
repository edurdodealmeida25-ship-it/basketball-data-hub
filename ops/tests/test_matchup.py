"""Testes do módulo de confronto: sem vazamento de dados futuros, decomposição fecha, razões coerentes."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import matchup as M  # noqa: E402


def synth(n_days=30, seed=0):
    rng = np.random.default_rng(seed)
    teams = [1610612737 + i for i in range(6)]
    P, T = [], []
    gid = 0
    for d in range(n_days):
        date = pd.Timestamp("2026-10-21") + pd.Timedelta(days=d)
        order = rng.permutation(teams)
        for a, b in zip(order[::2], order[1::2]):
            gid += 1
            for tid, oid, home in ((a, b, True), (b, a, False)):
                rows = []
                for k in range(8):
                    fga = int(rng.integers(2, 20)); fgm = int(rng.integers(0, fga + 1)); fg3a = int(rng.integers(0, fga + 1)); fg3m = int(min(fgm, rng.integers(0, fg3a + 1)))
                    fta = int(rng.integers(0, 8)); ftm = int(rng.integers(0, fta + 1))
                    r = dict(game_id=f"0022600{gid:03d}", player_id=tid * 100 + k, team_id=tid, opp_team_id=oid, game_date=date, home=home, season_label="2026-27",
                             minutes_numeric=float(rng.uniform(10, 38)), fgm=fgm, fga=fga, fg3m=fg3m, fg3a=fg3a, ftm=ftm, fta=fta, oreb=int(rng.integers(0, 4)),
                             dreb=int(rng.integers(0, 8)), ast=int(rng.integers(0, 9)), tov=int(rng.integers(0, 4)), stl=1, blk=int(rng.integers(0, 3)), pf=2)
                    r["reb"] = r["oreb"] + r["dreb"]; r["pts"] = 2 * fgm + fg3m + ftm
                    rows.append(r)
                P += rows
                t = {c: sum(x[c] for x in rows) for c in ["fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "reb", "ast", "tov", "stl", "blk", "pf", "pts"]}
                T.append(dict(game_id=f"0022600{gid:03d}", team_id=tid, opp_team_id=oid, game_date=date, home=home, season_label="2026-27", **t))
    return pd.DataFrame(P), pd.DataFrame(T)


def test_pregame_profile_uses_only_previous_games():
    p, t = synth()
    _, t2 = M.prep(p, t, "2026-12-31")
    g = M.team_games(t2)
    pre = M.pregame_profiles(g)
    row = pre.sort_values("game_date").iloc[-1]
    prior = g[(g.team_id == row.team_id) & (g.game_date < row.game_date)]
    assert np.isclose(row.d_rtg, 100 * prior.al_pts.sum() / prior.al_tposs.sum())
    # mudar o resultado do próprio jogo não muda o perfil daquele jogo
    t3 = t.copy(); t3.loc[(t3.game_id == row.game_id) & (t3.team_id == row.opp_team_id), "pts"] += 50
    pre3 = M.pregame_profiles(M.team_games(M.prep(p, t3, "2026-12-31")[1]))
    assert np.isclose(pre3.set_index(["game_id", "team_id"]).loc[(row.game_id, row.team_id), "d_rtg"], row.d_rtg)


def test_round_date_cuts_data():
    p, t = synth()
    p2, t2 = M.prep(p, t, "2026-11-01")
    assert p2.game_date.max() < pd.Timestamp("2026-11-01") and t2.game_date.max() < pd.Timestamp("2026-11-01")


def test_decomposition_sums_to_delta():
    base = dict(mins=30, tsa=15, pts=18, fg3a=6, fg3m=2, reb=5, ast=4)
    rec = dict(mins=34, tsa=19, pts=25, fg3a=8, fg3m=3, reb=6, ast=3)
    for m in M.METRICS:
        d = M.decompose(base, rec, m)
        assert np.isclose(sum(d["parts"]), d["delta"])


def test_concession_ratio_and_sensitivity_run():
    p, t = synth(40)
    mx = M.Matchup(p, t, "2026-12-31", names={}, rosters=None)
    assert len(mx.conc_all) == 6
    assert mx.conc_all.ratio_pts.between(0.5, 1.5).all()
    for m in M.METRICS:
        assert set(mx.league[m]) == {"forte", "fraca"}
    r = mx.player(1610612737 * 100, 1610612737, 1610612738)
    assert r is not None and set(r["metrics"]) == set(M.METRICS)
    import json
    G = M.game_data(mx, 1610612737, 1610612738, [(1610612737 * 100 + k, 1610612737, "available") for k in range(8)],
                    {tid: str(tid)[-3:] for tid in range(1610612737, 1610612767)})
    json.dumps(G)  # serializável
    assert G["conc"]["737"][0]["label"] == "Geral" and len(G["players"]) <= 5


def test_positions_require_unique_name_match():
    q = pd.DataFrame(dict(player_id=[1, 2, 3], team_id=[1610612737] * 3, season_label=["2026-27"] * 3))
    names = {1: "John Smith", 2: "John Smith", 3: "Luka Dončić"}
    ros = pd.DataFrame(dict(team=["ATL", "ATL"], name=["John Smith", "Luka Doncic"], pos=["G", "G"]))
    pos, cov = M.map_positions(ros, names, q, "2026-27")
    assert pos.to_dict() == {3: "G"} and cov["ambiguous"] == 1


def test_combos_rules():
    import matchup_combos as R   # preservado fora do relatório operacional
    leg = lambda gid, pid, ch, m="pts": dict(game_id=gid, game=gid, tip="21h00", start_utc="2026-12-01T00:00:00+00:00", player_id=pid, player=str(pid), team="X",
                                           metric=m, side="Over", line=9.5, chance=ch, odd_min=float(np.ceil(100 / ch) / 100), l10_hits=7, l10_n=10,
                                           verdict="alta", v3=10.0, v71_med=10.0, best=True, risks="")
    legs = [leg("g1", 1, 0.70), leg("g1", 1, 0.65, "reb"), leg("g1", 2, 0.66), leg("g2", 3, 0.68), leg("g3", 4, 0.60)]
    combos, html = R.build_combos(legs)
    multi = [c for c in combos if c["kind"] == "multi"]
    assert all(len({x["game_id"] for x in c["legs"]}) == len(c["legs"]) for c in multi)   # jogos diferentes
    assert np.isclose(multi[0]["chance"], 0.70 * 0.68) and multi[0]["odd_min"] >= 1 / (0.70 * 0.68)
    same = [c for c in combos if c["kind"] == "same_game"]
    assert len(same) == 1 and same[0]["chance"] is None and len({x["player_id"] for x in same[0]["legs"]}) == 2   # nunca 2 mercados do mesmo jogador
    assert "não estimada" in html


def test_min_odd_filter_uses_frozen_distribution_only():
    import matchup_report as R
    lines = [k + 0.5 for k in range(40)]
    p_over = [max(0.0, 1 - (L / 40)) for L in lines]        # distribuição de teste
    dist = {("g", 1, "pts"): dict(method="empirica_por_faixa", lines=lines, p_over=p_over)}
    sl = R.ref_lines(dist, "g", 1, "pts", "alta", [20] * 10)
    assert sl and sl["method"] == "empirica_por_faixa"
    assert all(x["odd"] >= R.MIN_ODD == 1.50 and 0.55 <= x["chance"] <= 1 / 1.50 + 1e-9 for x in sl["rungs"])
    assert R.ref_lines(dist, "g", 2, "pts", "alta", [20] * 10) is None        # sem distribuição congelada: sem probabilidade
