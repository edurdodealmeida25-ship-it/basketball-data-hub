"""Testes do potencial estatístico do confronto (ops/potential.py) e da auditoria na mesma estrutura (ops/audit_potential.py)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit_potential as AP   # noqa: E402
import potential as PT   # noqa: E402

TEAMS = [1610612737 + i for i in range(6)]


def _league(n_rounds=14, seed=0, start="2026-10-21"):
    """Liga sintética coerente (pontos = 2·FGM + FG3M + FTM; rebotes = oreb + dreb) com 6 times e 3 jogos por rodada."""
    rng = np.random.default_rng(seed)
    t_rows, p_rows = [], []
    d0 = pd.Timestamp(start)
    gid = 22600000
    for rd in range(n_rounds):
        order = list(rng.permutation(TEAMS))
        for k in range(3):
            h, a = order[2 * k], order[2 * k + 1]
            gid += 1
            for tid, oid, home in ((h, a, True), (a, h, False)):
                strong = 1 + 0.04 * TEAMS.index(tid)
                fg3a = int(rng.integers(30, 42) * strong)
                fg3m = int(fg3a * rng.uniform(0.3, 0.4))
                fg2a = int(rng.integers(48, 58))
                fg2m = int(fg2a * rng.uniform(0.48, 0.58))
                fta, ftm = 22, 17
                fga, fgm = fg2a + fg3a, fg2m + fg3m
                oreb, dreb = int(rng.integers(8, 14)), int(rng.integers(30, 37))
                tov = int(rng.integers(11, 17))
                row = dict(season="2027", game_id=f"00{gid}", team_id=tid, opp_team_id=oid, game_date=d0 + pd.Timedelta(days=2 * rd), home=home,
                           min=48.0, fgm=fgm, fga=fga, fg3m=fg3m, fg3a=fg3a, ftm=ftm, fta=fta, oreb=oreb, dreb=dreb, reb=oreb + dreb,
                           ast=int(fgm * 0.62), tov=tov, stl=8, blk=5, pf=20, pts=2 * fgm + fg3m + ftm, season_label="2026-27")
                row["poss"] = fga - oreb + tov + 0.44 * fta
                row["pace"] = row["poss"]
                t_rows.append(row)
                # 5 jogadores × 48 min; o 1º concentra arremessos, o 5º rebotes
                splits = [0.32, 0.22, 0.18, 0.16, 0.12]
                for j, sh in enumerate(splits):
                    p_rows.append(dict(season="2027", game_id=f"00{gid}", player_id=tid * 10 + j, team_id=tid, opp_team_id=oid, game_date=row["game_date"],
                                       min=48.0, minutes_numeric=48.0, fga=round(fga * sh), fgm=round(fgm * sh), fg3a=round(fg3a * sh), fg3m=round(fg3m * sh),
                                       fta=round(fta * sh), ftm=0, oreb=0, dreb=0, reb=round(row["reb"] * (0.4 if j == 4 else 0.15)),
                                       ast=round(row["ast"] * (0.4 if j == 0 else 0.15)), pts=0, pf=2, usg_pct=sh, ast_pct=0.2, reb_pct=0.1, season_label="2026-27"))
    t, p = pd.DataFrame(t_rows), pd.DataFrame(p_rows)
    p["pts"] = 2 * p.fgm + p.fg3m + p.ftm
    return p, t


def _env(p, t):
    p, t = PT.load(p, t)
    g = PT.team_games(t)
    return p, t, g


def test_expected_uses_only_games_before_the_round():
    p, t = _league()
    p, t, g = _env(p, t)
    day = str(g.game_date.max().date())
    h, a = TEAMS[0], TEAMS[1]
    pre = g[g.game_date < pd.Timestamp(day)]
    pot1 = PT.game_potential(pre, PT.League(pre), h, a, day)
    # somar jogos "do futuro" (inclusive o próprio dia) não pode mudar nada
    pot2 = PT.game_potential(g, PT.League(pre), h, a, day)
    a1 = pot1["table"].set_index(["metric", "side"]).expected
    a2 = pot2["table"].set_index(["metric", "side"]).expected
    assert np.allclose(a1.values, a2.values, equal_nan=True)


def test_internal_coherence_of_expected_values():
    p, t = _league()
    p, t, g = _env(p, t)
    day = str(g.game_date.max().date())
    pre = g[g.game_date < pd.Timestamp(day)]
    pot = PT.game_potential(pre, PT.League(pre), TEAMS[2], TEAMS[3], day)
    for tid in (TEAMS[2], TEAMS[3]):
        v = pot["val"][tid]
        assert abs(v["miss"] - (v["fga"] - v["fgm"])) < 1e-9
        assert abs(v["pts"] - (2 * v["fgm"] + v["fg3m"] + v["fta"] * v["ft_pct"])) < 1e-6
        assert abs(v["ast"] - v["fgm"] * v["ast_rate"]) < 1e-9
        assert v["reb_avail"] < v["miss"] * 1.2          # nem todo erro vira rebote; nunca muito acima dos erros
    tot = pot["total"]
    assert abs(tot["reb_avail"] - (pot["val"][TEAMS[2]]["reb_avail"] + pot["val"][TEAMS[3]]["reb_avail"])) < 1e-9
    assert set(pot["table"].klass) <= set(PT.CLASS_LBL)


def test_classification_rules():
    assert PT.classify(0.8, 0.6, True) == "elevado"
    assert PT.classify(-0.8, -0.1, True) == "reduzido"
    assert PT.classify(0.2, 0.1, True) == "moderado"
    assert PT.classify(0.7, -0.7, True) == "conflito"
    assert PT.classify(0.9, 0.9, False) == "insuficiente"


def test_shapley_sums_exactly_and_handles_zero():
    ref = dict(ambiente=90.0, minutos=33 / 48, participacao=1.5)
    act = dict(ambiente=81.0, minutos=29.8 / 48, participacao=0.0)
    c = AP.shapley(ref, act)
    assert abs(sum(c.values()) - (np.prod(list(act.values())) - np.prod(list(ref.values())))) < 1e-9
    # um único componente mudando leva toda a diferença
    c2 = AP.shapley(ref, dict(ref, minutos=0.5))
    assert abs(c2["ambiente"]) < 1e-12 and abs(c2["participacao"]) < 1e-12


def test_decompose_reb_and_ast_chains_reproduce_the_box_score():
    pref = dict(reb=dict(part=1.6, oreb=0.05, dreb=0.2), ast=dict(part=0.5), pts=dict(part=1.2, eff=1.1), fg3m=dict(part=1.0, eff=0.36),
                fga_pm=0.45, fgm_pm=0.2)
    box = NS(mins=30.0, reb=7, ast=2, fga=20, fgm=10, fta=0, pts=32, fg3a=12, fg3m=5)
    team = dict(glen=48.0, fga=84, fgm=40, fta=20, fg3a=40, fg_pct=40 / 84)
    env = dict(fga=88, fta=22, fg3a=38, fg_pct=0.47, reb_game=90.0)
    for m, real in (("reb", 7), ("ast", 2), ("pts", 32), ("fg3m", 5)):
        ref, act, c = AP.decompose(m, env, 33.0, pref, box, team, 81.0)
        assert abs(np.prod(list(act.values())) - real) < 1e-9, m
        assert abs(sum(c.values()) - (real - np.prod(list(ref.values())))) < 1e-9, m


def test_judge_separates_hit_quality_and_miss_context():
    r = NS(metric="pts", side="Under", line=11.5, real=9.0, resultado="bateu")
    j = AP.judge(r, dict(ambiente=-0.8, minutos=-2.2, participacao=-1.8, eficiencia=3.4), [], (5, 18))
    assert j["quality"] == "Acerto com cenário diferente contra"           # caso Alex Sarr (§16): eficiência contra o Under
    # 03/12: cenário diferente mas todo a favor do lado (caso Poeltl, 02/12) não é 'apesar de'
    jf = AP.judge(NS(metric="pts", side="Over", line=8.5, real=16.0, resultado="bateu"), dict(ambiente=1.5, minutos=3.0, participacao=2.0, eficiencia=1.0), [], (5, 15))
    assert jf["quality"] == "Acerto com cenário diferente a favor"
    r2 = NS(metric="reb", side="Over", line=10.5, real=10.0, resultado="não bateu")
    j2 = AP.judge(r2, dict(ambiente=-0.3, minutos=-0.2, participacao=-0.4), [], (6, 15))
    assert j2["cause"] == "Variabilidade compatível com a projeção"
    r3 = NS(metric="pts", side="Over", line=17.5, real=16.0, resultado="não bateu")
    j3 = AP.judge(r3, dict(ambiente=-0.7, minutos=-3.6, participacao=-4.3, eficiencia=3.3), [], (12, 30))
    assert j3["quality"] == "Erro associado à mudança de contexto" and "Minutos" in j3["cause"]   # caso Naz Reid
    r4 = NS(metric="ast", side="Over", line=3.5, real=2.0, resultado="não bateu")
    j4 = AP.judge(r4, dict(ambiente_fga=-0.2, ambiente_fg=0.4, minutos=0.7, participacao=-3.7), [], (2, 8))
    assert j4["quality"] == "Erro com cenário previsto confirmado" and "Participação contra" in j4["cause"] and "proxy" in j4["cause"]   # caso Coby White
    # refinamento 7: minutos e ambiente juntos contra (caso Diabaté) não deixam o cenário como confirmado
    r5 = NS(metric="reb", side="Over", line=10.5, real=7.0, resultado="não bateu")
    j5 = AP.judge(r5, dict(ambiente=-0.9, minutos=-1.0, participacao=-3.8), [], (7, 16))
    assert j5["quality"] == "Erro associado à mudança de contexto" and "Ambiente coletivo contra" in j5["cause"]


def test_order_range_brackets_shapley():
    ref = dict(ambiente=90.0, minutos=33 / 48, participacao=0.2)
    act = dict(ambiente=81.0, minutos=29.8 / 48, participacao=0.14)
    rg_, sh = AP.order_range(ref, act), AP.shapley(ref, act)
    for k in ref:
        assert rg_[k][0] - 1e-12 <= sh[k] <= rg_[k][1] + 1e-12


def test_dependence_bounds_and_counts():
    g = pd.DataFrame(dict(game=["A"] * 4 + ["B"] * 2, player=["x", "x", "y", "z", "w", "v"], chance=[0.6] * 6,
                          resultado=["não bateu", "não bateu", "não bateu", "bateu", "bateu", "bateu"]))
    d = AP.dependence(g)
    assert d["hits"] == 3 and d["n_games"] == 2 and d["multi_player"] == 1
    assert 0 <= d["p_ind"] <= 1 and 0 <= d["p_dep"] <= 1


def test_run_writes_registry_once_and_injects_section(tmp_path):
    p, t = _league()
    p, t, g = _env(p, t)
    day = g.game_date.max()
    games = g[(g.game_date == day) & (g.home == 1)]
    rec = tmp_path / "rec"
    rec.mkdir()
    start = (day + pd.Timedelta(hours=24)).tz_localize("UTC")
    pd.DataFrame(dict(game_id=[f"espn:{i}" for i in range(len(games))], home_team_id=games.team_id.values, away_team_id=games.opp_team_id.values,
                      start_utc=[start.isoformat()] * len(games), fixture_source="ESPN")).to_csv(rec / "fixtures.csv", index=False)
    rows = []
    for i, r in enumerate(games.itertuples()):
        for tid in (r.team_id, r.opp_team_id):
            for j in range(5):
                rows.append(dict(game_id=f"espn:{i}", team_id=tid, player_id=tid * 10 + j, v3_min=48.0, status="unverified", target_date=str(day.date())))
    pd.DataFrame(rows).to_csv(rec / "shadow_projections.csv", index=False)
    (rec / "manifest.json").write_text(json.dumps(dict(target_date=str(day.date()))))
    out = tmp_path / "out"
    raw_p, raw_t = _league()
    res = PT.run(raw_p, raw_t, rec, out, "PRELIMINAR", {}, pd.Timestamp("2026-12-01T12:00:00Z"))
    reg = pd.read_csv(res["registry"])
    assert set(reg.side) == {"home", "away", "total"} and (reg.data_max_date < reg.target_date).all()
    assert len(res["sections"]) == len(games)
    with pytest.raises(SystemExit):
        PT.run(raw_p, raw_t, rec, out, "PRELIMINAR", {}, pd.Timestamp("2026-12-01T12:00:00Z"))   # nunca sobrescreve
    tid_ = next(iter(res["sections"]))
    page = (f"<style></style><section class='tab' id='{tid_}'><div>cab</div><h3>Jogadores selecionados (0)</h3></section>")
    new = PT.inject(page, res["sections"])
    assert new.index("BDH:POTENCIAL") < new.index("Jogadores selecionados") and PT.inject(new, res["sections"]) == new
    # 240 minutos: 5 jogadores × 48 min fecham exatamente; nenhuma incoerência apontada
    assert "composição projetada incoerente" not in res["sections"][tid_]["html"]


def test_registered_expectation_only_before_tip(tmp_path):
    rep = tmp_path / "reports" / "2026-11-30"
    rep.mkdir(parents=True)
    row = dict(game_id="espn:1", side="total", team_id="", metric="poss", expected=100.0, klass="moderado")
    pd.DataFrame([row]).to_csv(rep / "BDH_2026-11-30_PRELIMINAR_POTENCIAL_20261130T120000Z.csv", index=False)
    pd.DataFrame([dict(row, expected=120.0)]).to_csv(rep / "BDH_2026-11-30_T30_POTENCIAL_20261201T010000Z.csv", index=False)
    name, x = AP.registered(tmp_path, "2026-11-30", "espn:1", pd.Timestamp("2026-12-01T00:30:00Z"))
    assert name.endswith("20261130T120000Z.csv") and float(x.expected.iloc[0]) == 100.0     # o T-30 gerado depois do início não vale
    assert AP.registered(tmp_path, "2026-11-30", "espn:1", pd.Timestamp("2026-11-30T11:00:00Z")) is None


def test_validation_scores_and_chronology():
    import potential_validation as V
    p, t = _league(n_rounds=30)
    _, t, g = _env(p, t)
    dates = sorted(g.game_date.unique())
    rows = V.collect(g, dates[20], dates[-1])
    assert rows and all(r["date"] > dates[19] for r in rows)
    P = V.predict(rows, V.NAMED["atual 50/30/20"])
    real = V.matrix(rows, "real")
    sc = V.scores(P, real, np.array([r["game_id"] for r in rows]), base=V.matrix(rows, "league"), B=50)
    for k, v in sc.items():
        assert v["mae_lo"] <= v["mae"] + 1e-9 and v["mae"] <= v["mae_hi"] + 1e-9 and v["rmse"] >= v["mae"] - 1e-9
    assert all(abs(sum(w.values()) - 1) < 1e-9 for w in V.grid())
