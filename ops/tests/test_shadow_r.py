"""Sombra R: regressão à média, fase recente e linha da casa (pré-registrada em 04/12/2026)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import matchup as MX  # noqa: E402
import shadow_r as SR  # noqa: E402

START = "2026-12-05T00:30:00Z"
DAY = "2026-12-04"


def raw(path, fetched, players, start=START):
    """ODDS_RAW mínimo: players = [(id, nome, métrica sgo, linha, odd over, odd under, linha de abertura)]."""
    odds, pl = {}, {}
    for pid, nm, stat, line, ov, un, op in players:
        pl[pid] = dict(playerID=pid, name=nm, teamID="AAA_NBA")
        for side, o, opp in (("over", ov, "under"), ("under", un, "over")):
            odds[f"{stat}-{pid}-game-ou-{side}"] = dict(oddID=f"{stat}-{pid}-game-ou-{side}", opposingOddID=f"{stat}-{pid}-game-ou-{opp}", statID=stat,
                                                        statEntityID=pid, periodID="game", betTypeID="ou", sideID=side, bookOverUnder=str(line), bookOdds=o,
                                                        openBookOverUnder=str(op), openBookOdds="-110")
    Path(path).write_text(json.dumps(dict(fetched_at_utc=fetched, data=[dict(eventID="E1", status=dict(startsAt=start), players=pl, odds=odds)])))


def win(n, mins, pts, reb, ast, fg3m, tsa, fg3a):
    return dict(n=n, mins=mins, pts=pts, reb=reb, ast=ast, fg3m=fg3m, tsa=tsa, fg3a=fg3a)


def base_hot_by_efficiency():
    s = win(20, 30.0, 12.0, 5.0, 3.0, 1.5, 12.0, 4.0)
    return dict(season=s, l20=s, l10=s, l5=win(5, 30.0, 16.0, 5.0, 3.0, 1.5, 12.0, 4.0))   # mesmos minutos e volume, mais pontos por arremesso


def test_rules_frozen_and_phase():
    c = SR.CFG
    assert c["fase"]["limiar"] == 0.15 and c["fonte"]["limiar_funcao"] == 0.20 and c["ic_min_jogos"] == 10
    assert c["fase"]["min_jogos_temporada"] == 10 and c["fase"]["min_minutos_temporada"] == 15.0
    b = base_hot_by_efficiency()
    rel, lab = SR.phase(b, "pts")
    assert abs(rel - 4 / 12) < 1e-9 and lab == SR.HOT
    assert SR.phase(b, "reb") == (0.0, SR.FLAT)
    few = dict(b, season=dict(b["season"], n=9))
    assert SR.phase(few, "pts")[1] is None                                    # menos de 10 jogos na temporada: sem fase
    low = dict(b, season=dict(b["season"], mins=14.0))
    assert SR.phase(low, "pts")[1] is None                                    # menos de 15 min na temporada: sem fase
    cold = dict(b, l5=dict(b["l5"], ast=0.4))
    assert SR.phase(cold, "ast")[1] == SR.COLD and abs(SR.phase(cold, "ast")[0] - (0.4 - 3.0) / 3.0) < 1e-9
    tiny = dict(b, season=dict(b["season"], fg3m=0.2), l5=dict(b["l5"], fg3m=0.26))
    assert SR.phase(tiny, "fg3m")[1] == SR.FLAT                               # piso de 0,5 no denominador: 0,06 ÷ 0,5 = 12%


def test_source_and_role():
    b = base_hot_by_efficiency()
    f, parts = SR.source(b, "pts", SR.HOT)
    assert f == "eficiência" and abs(sum(parts) - 4.0) < 1e-9 and abs(parts[0]) < 1e-9 and abs(parts[1]) < 1e-9
    assert SR.source(b, "pts", SR.FLAT)[0] is None                            # fonte só para quem está em alta ou em baixa
    assert SR.role_changed(b) is False
    m = dict(b, l5=win(5, 37.0, 15.0, 6.2, 3.7, 1.9, 14.8, 4.9))              # produção sobe junto com os minutos (+23%)
    assert SR.source(m, "pts", SR.HOT)[0] == "minutos" and SR.role_changed(m) is True
    assert SR.source(m, "reb", SR.HOT)[0] == "minutos"
    p = dict(b, l5=win(5, 30.0, 12.0, 7.0, 3.0, 1.5, 12.0, 4.0))              # mais rebotes nos mesmos minutos
    assert SR.source(p, "reb", SR.HOT)[0] == "participação"
    # a decomposição é a mesma da leitura descritiva do BDH
    for mm in SR.M:
        ours = SR.decompose(m["season"], m["l5"], mm)
        theirs = MX.decompose(m["season"], m["l5"], mm)["parts"]
        assert np.allclose(ours, theirs)


def test_baselines_windows():
    d = pd.date_range("2026-10-20", periods=26, freq="2D")
    g = pd.DataFrame(dict(player_id=7, season_label="2026-27", game_date=d, minutes_numeric=30.0, pts=np.arange(26.0), reb=5.0, ast=3.0, fg3m=1.0,
                          fga=10.0, fta=5.0, fg3a=4.0))
    g.loc[3, "minutes_numeric"] = 0.0                                                    # jogo sem minutos não entra
    old = g.iloc[:2].assign(season_label="2025-26", game_date=pd.to_datetime(["2026-03-01", "2026-03-03"]), pts=99.0)
    b = SR.baselines(pd.concat([old, g], ignore_index=True), str(d[25].date()))[7]      # véspera: o jogo do dia fica de fora
    played = [x for i, x in enumerate(np.arange(26.0)) if i not in (3, 25)]
    assert b["season"]["n"] == 24 and abs(b["season"]["pts"] - np.mean(played)) < 1e-9
    assert b["l20"]["n"] == 20 and abs(b["l20"]["pts"] - np.mean(played[-20:])) < 1e-9
    assert b["l10"]["n"] == 10 and b["l5"]["n"] == 5 and abs(b["l5"]["pts"] - np.mean(played[-5:])) < 1e-9
    assert abs(b["season"]["tsa"] - (10.0 + 0.44 * 5.0)) < 1e-9
    f = SR.ref_fields(b, "pts")
    assert abs(f["season_pm"] - b["season"]["pts"] / 30.0) < 1e-9 and f["n_l20"] == 20 and f["fase"] == SR.HOT


def _setup(tmp_path):
    rec = tmp_path / "prospective" / DAY / "20261204T230000Z"; rec.mkdir(parents=True)
    (rec / "manifest.json").write_text(json.dumps(dict(target_date=DAY)))
    pd.DataFrame(dict(game_id=["espn:1"] * 2, team_id=[100, 100], player_id=[1, 2], start_utc=[START] * 2, v3_min=[30.0, 24.0], valid_projection=[True, True],
                      **{f"dec_mean_{m}": [13.0, 4.0] for m in SR.M}, **{f"dec_med_{m}": [12.5, 4.0] for m in SR.M})).to_csv(rec / "shadow_projections.csv", index=False)
    out = tmp_path / "reports" / DAY; out.mkdir(parents=True)
    rf = out / f"BDH_{DAY}_T60_ODDS_RAW_20261204T230000Z.json"
    raw(rf, "2026-12-04T23:00:00Z", [("U1", "Um Jogador", "points", 14.5, "-110", "-110", 13.5), ("U1", "Um Jogador", "assists", 3.5, "-110", "-110", 3.5),
                                    ("D2", "Dois Jogador", "assists", 4.5, "+100", "-120", 5.5)])
    cls = pd.DataFrame(dict(player_id=[1, 2], metric=["pts", "ast"], klass=["Convergência moderada", "Sinal defensivo isolado"], direction=["alta", "baixa"]))
    flat = win(20, 24.0, 8.0, 4.0, 5.0, 1.0, 8.0, 3.0)
    base = {1: base_hot_by_efficiency(), 2: dict(season=flat, l20=flat, l10=flat, l5=dict(flat, n=5))}
    return rec, out, rf, cls, base


def test_record_grade_and_summary(tmp_path):
    rec, out, rf, cls, base = _setup(tmp_path)
    raw(out / f"BDH_{DAY}_PRELIMINAR_ODDSMANHA_20261204T103000Z.json", "2026-12-04T10:30:00Z",
        [("U1", "Um Jogador", "points", 13.5, "-105", "-115", 13.5)])
    f, cnt = SR.record(rec, out, "T60", [rf], {1: "Um Jogador", 2: "Dois Jogador"}, cls, base, now=pd.Timestamp("2026-12-04T23:01:00Z"))
    assert f is not None and cnt == dict(mercados=3, com_fase=3, com_leitura=2, com_abertura=3)
    rows = pd.read_csv(f)
    assert set(rows.param_hash) == {SR.params_hash()} and set(rows.record_type) == {"SHADOW_R_PREGAME"}
    pts = rows[rows.metric == "pts"].iloc[0]
    assert pts.fase == SR.HOT and pts.fonte == "eficiência" and not bool(pts.funcao_mudou)
    assert pts.season_mean == 12.0 and pts.l5_mean == 16.0 and pts.l20_mean == 12.0 and abs(pts.l5_pm - 16 / 30) < 1e-9
    assert pts.linha_casa == 14.5 and pts.linha_abertura == 13.5 and pts.mov_linha == 1.0          # a linha subiu desde a abertura
    assert pts.linha_manha == 13.5 and str(pts.coleta_manha_utc).startswith("2026-12-04T10:30")
    assert pts.sinal == "convergência" and pts.lado_leitura == "Over" and pts.lado_temporada == "Under"
    a2 = rows[(rows.metric == "ast") & (rows.player_id == 2)].iloc[0]
    assert a2.fase == SR.FLAT and pd.isna(a2.fonte) and a2.sinal == "só defesa" and a2.lado_leitura == "Under" and a2.mov_linha == -1.0
    assert a2.lado_temporada == "Over" and pd.isna(a2.linha_manha)                                 # temporada 5,0 acima da linha 4,5
    a1 = rows[(rows.metric == "ast") & (rows.player_id == 1)].iloc[0]
    assert pd.isna(a1.sinal) and pd.isna(a1.lado_leitura)                                          # sem leitura do BDH nesse mercado

    act = pd.DataFrame(dict(player_id=[1, 2], minutes_numeric=[31, 20], pts=[12, 2], reb=[3, 2], ast=[5, 4], fg3m=[1, 0]))
    html = SR.audit_block(tmp_path, DAY, act)
    G = pd.read_csv(tmp_path / "ops" / "sombra_r_avaliacao.csv")
    g = G[G.metric == "pts"].iloc[0]
    assert bool(g.acerto_under) and not bool(g.acerto_leitura) and bool(g.acerto_temporada)        # real 12 < 14,5
    assert abs(g.retorno_under - (100 / 110)) < 1e-3 and g.retorno_leitura == -1.0 and abs(g.prob_under - 0.5) < 1e-9   # odd gravada com 3 casas
    assert g.erro_season == 0.0 and g.erro_l5 == 4.0 and g.erro_v71 == 1.0
    g2 = G[(G.metric == "ast") & (G.player_id == 2)].iloc[0]
    assert bool(g2.acerto_leitura) and not bool(g2.acerto_temporada)                               # real 4 < 4,5: Under acerta, lado da temporada (Over) erra
    for t in ("R1. A convergência perde pela combinação?", "R2. O mercado supervaloriza a fase recente?", "R3. O movimento da linha explica o resultado?",
              "Capacidade preditiva", "Controle: Under nos mesmos mercados", "S1. Contrário da convergência de alta (Under)"):
        assert t in html
    SR.audit_block(tmp_path, DAY, act)
    assert len(pd.read_csv(tmp_path / "ops" / "sombra_r_avaliacao.csv")) == len(G)               # uma vez por rodada

    S = SR.summary(G)
    conv = S["R1"][0]
    assert conv["n"] == 1 and conv["acerto"] == 0.0 and not np.isfinite(conv["dif_ci"][0])         # 1 jogo: intervalo escondido
    hot = S["R2"][0]
    assert hot["grupo"] == "Em alta: Under" and hot["n"] == 1 and abs(hot["linha_vs_temp"] - (14.5 - 12.0) / 12.0) < 1e-9
    assert [r["n"] for r in S["R3"][:3]] == [1, 1, 1]                                              # subiu (pts), igual (ast do 1), caiu (ast do 2)
    s1 = S["S"][0]
    assert s1["n"] == 1 and s1["acerto"] == 1.0                                                    # contrário da convergência de alta = Under, que bateu
    assert S["P"][0]["n"] == 3 and "(" not in html.split("R1.")[1].split("</table>")[0].split("Convergência (lado da leitura)")[1].split("</tr>")[0]


def test_interval_only_with_enough_games(tmp_path):
    n = 12
    G = pd.DataFrame(dict(target_date=[f"2026-12-{5 + i % 3:02d}" for i in range(n)], game_id=[f"espn:{i}" for i in range(n)], resultado="jogou",
                          metric="pts", sinal="convergência", lado_leitura="Over", fase=SR.HOT, fonte="eficiência", funcao_mudou=False,
                          linha_casa=10.5, linha_abertura=10.5, mov_linha=0.0, season_mean=10.0, fase_rel=0.2,
                          acerto_under=[True] * 8 + [False] * 4, retorno_under=[0.9] * 8 + [-1.0] * 4, prob_under=0.5,
                          acerto_leitura=[False] * 8 + [True] * 4, retorno_leitura=[-1.0] * 8 + [0.9] * 4, prob_leitura=0.5,
                          acerto_temporada=[True] * 8 + [False] * 4, retorno_temporada=[0.9] * 8 + [-1.0] * 4, prob_temporada=0.5,
                          erro_season=1.0, erro_l20=1.0, erro_l10=1.0, erro_l5=2.0, erro_v71=1.5))
    S = SR.summary(G, n_boot=200)
    assert S["R1"][0]["jogos"] == 12 and np.isfinite(S["R1"][0]["dif_ci"][0]) and S["R1"][0]["rodadas"] == 3
    assert abs(S["R1"][0]["dif"] - (4 / 12 - 0.5)) < 1e-9 and abs(S["S"][0]["acerto"] - 8 / 12) < 1e-9
    assert not np.isfinite(SR.summary(G.iloc[:9], n_boot=200)["R1"][0]["dif_ci"][0])               # 9 jogos: sem intervalo
    assert S["P"][0]["erro_l5"] == 2.0 and "IC 90%" in SR.summary_html(S, G)
