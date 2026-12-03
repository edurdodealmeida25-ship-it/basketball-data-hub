"""A1/A2, disponibilidade e sombras M1–M4 (especificação do Eduardo, 03/12/2026)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit_deep as AD  # noqa: E402
import book_audit as BA  # noqa: E402
import odds_compare as OC  # noqa: E402
import routine as R  # noqa: E402
import shadow_m as SM  # noqa: E402

START = "2026-12-04T00:30:00Z"


def raw(path, fetched, players):
    """ODDS_RAW mínimo: players = [(id, nome, métrica sgo, linha, odd over, odd under)]."""
    odds, pl = {}, {}
    for pid, nm, stat, line, ov, un in players:
        pl[pid] = dict(playerID=pid, name=nm, teamID="AAA_NBA")
        for side, o, opp in (("over", ov, "under"), ("under", un, "over")):
            odds[f"{stat}-{pid}-game-ou-{side}"] = dict(oddID=f"{stat}-{pid}-game-ou-{side}", opposingOddID=f"{stat}-{pid}-game-ou-{opp}", statID=stat,
                                                        statEntityID=pid, periodID="game", betTypeID="ou", sideID=side, bookOverUnder=str(line), bookOdds=o)
    odds["points-all-game-ou-over"] = dict(statID="points", statEntityID="all", periodID="game", betTypeID="ou", sideID="over", bookOverUnder="220.5", bookOdds="-110")
    Path(path).write_text(json.dumps(dict(fetched_at_utc=fetched, data=[dict(eventID="E1", status=dict(startsAt=START), players=pl, odds=odds)])))


def test_alias_and_market_last_pregame(tmp_path):
    assert OC.name_key("Herb Jones") == OC.name_key("Herbert Jones") and OC.name_key("Alexandre Sarr") == OC.name_key("Alex Sarr")
    raw(tmp_path / "BDH_x_T60_ODDS_RAW_1.json", "2026-12-03T23:30:00Z", [("HJ", "Herb Jones", "points", 7.5, "-110", "-110")])
    raw(tmp_path / "BDH_x_T30_ODDS_RAW_2.json", "2026-12-04T00:10:00Z", [("HJ", "Herb Jones", "points", 8.5, "-120", "+100")])
    raw(tmp_path / "BDH_x_T30_ODDS_RAW_3.json", "2026-12-04T00:40:00Z", [("HJ", "Herb Jones", "points", 12.5, "-110", "-110")])   # depois do início
    m = BA.load_market(tmp_path)
    assert len(m) == 1 and m.line.iloc[0] == 8.5 and m.key.iloc[0] == "herbert jones"
    x = BA.match_market(pd.DataFrame(dict(player=["Herbert Jones"], metric=["pts"], start_utc=[START])), m)
    assert x.linha_casa.iloc[0] == 8.5


def test_book_fields_no_vig_hit_and_return():
    d = pd.DataFrame(dict(side=["Over", "Under", "Over"], real=[10.0, 10.0, 8.0], linha_casa=[9.5, 9.5, 8.0], odd_over=[1.91, 1.91, 2.0],
                          odd_under=[1.91, 1.91, 2.0], resultado=["bateu"] * 3))
    x = BA.book_fields(d)
    assert abs(x.prob_casa.iloc[0] - 0.5) < 1e-9
    assert bool(x.acerto_linha_casa.iloc[0]) and not bool(x.acerto_linha_casa.iloc[1])
    assert abs(x.retorno.iloc[0] - 0.91) < 1e-9 and x.retorno.iloc[1] == -1.0
    assert pd.isna(x.acerto_linha_casa.iloc[2]) and x.retorno.iloc[2] == 0.0   # empate exato: devolve


def _compare(path, fetched, rows):
    base = dict(record_type="POST_MODEL_ODDS_COMPARISON", game_id="espn:1", game="A@B", tip="21h30", team="A", our_lines="", fetched_at_utc=fetched)
    pd.DataFrame([dict(base, **r) for r in rows]).to_csv(path, index=False)


def _sel(lines):
    return pd.DataFrame([dict(target_date="2026-12-03", mode="T60", generated_at_utc="2026-12-03T23:00:00Z", game_id="espn:1", game="A@B", tip="21h30",
                              start_utc=START, player_id=pid, player=nm, team="A", metric=m, side=s, line=L, chance=0.6, odd_min=1.67, klass="x", best=True)
                         for pid, nm, m, s, L in lines])


def test_price_status_requires_same_line(tmp_path):
    _compare(tmp_path / "BDH_x_T60_ODDS_COMPARA_20261203T230000Z.csv", "2026-12-03T23:00:00Z", [
        dict(player_id=1, player="Um", metric="pts", side="Over", status="vale", bookmaker="fanduel", book_line=9.5, book_odds=1.8, our_line=9.5, odd_min=1.67),
        dict(player_id=1, player="Um", metric="pts", side="Over", status="nao_vale", bookmaker="draftkings", book_line=9.5, book_odds=1.6, our_line=9.5, odd_min=1.67),
        dict(player_id=2, player="Dois", metric="reb", side="Under", status="vale", bookmaker="fanduel", book_line=7.5, book_odds=1.9, our_line=7.5, odd_min=1.6),
        dict(player_id=3, player="Tres", metric="ast", side="Over", status="fora_da_faixa", bookmaker="fanduel", book_line=6.5, book_odds=1.9)])
    # coleta depois do início não vale
    _compare(tmp_path / "BDH_x_T30_ODDS_COMPARA_20261204T004000Z.csv", "2026-12-04T00:40:00Z", [
        dict(player_id=3, player="Tres", metric="ast", side="Over", status="vale", bookmaker="fanduel", book_line=4.5, book_odds=2.5, our_line=4.5, odd_min=1.6)])
    x = BA.price_status(_sel([(1, "Um", "pts", "Over", 9.5), (2, "Dois", "reb", "Under", 6.5), (3, "Tres", "ast", "Over", 4.5), (4, "Quatro", "fg3m", "Over", 1.5)]), tmp_path)
    assert list(x.status_preco) == ["vale", "outra_linha", "fora_da_faixa", "sem_coleta"]
    assert x.casa.iloc[0] == "fanduel" and x.odd_casa.iloc[0] == 1.8 and x.odd_casa.iloc[0] >= x.odd_min.iloc[0]


def test_como_foi_a1_only_priced_selections_enter_ledger(tmp_path):
    day = "2026-12-03"
    d = tmp_path / "reports" / day; d.mkdir(parents=True)
    s = _sel([(1, "Um Jogador", "pts", "Over", 9.5), (2, "Dois Jogador", "reb", "Under", 6.5)])
    s.to_csv(d / f"BDH_{day}_T60_SELECOES_20261203T230000Z.csv", index=False)
    _compare(d / f"BDH_{day}_T60_ODDS_COMPARA_20261203T230000Z.csv", "2026-12-03T23:00:00Z", [
        dict(player_id=1, player="Um Jogador", metric="pts", side="Over", status="vale", bookmaker="fanduel", book_line=9.5, book_odds=1.8, our_line=9.5, odd_min=1.67),
        dict(player_id=2, player="Dois Jogador", metric="reb", side="Under", status="nao_vale", bookmaker="fanduel", book_line=6.5, book_odds=1.5, our_line=6.5, odd_min=1.67)])
    raw(d / f"BDH_{day}_T60_ODDS_RAW_20261203T230000Z.json", "2026-12-03T23:00:00Z",
        [("U1", "Um Jogador", "points", 10.5, "-110", "-110"), ("D2", "Dois Jogador", "rebounds", 6.5, "-110", "-110")])
    (tmp_path / "reports" / "2026-12-04").mkdir(parents=True)
    pq = tmp_path / "p.parquet"
    pd.DataFrame(dict(player_id=[1, 2], game_date=[day] * 2, minutes_numeric=[30, 30], pts=[12, 0], reb=[3, 5], ast=[1, 1], fg3m=[0, 0])).to_parquet(pq)
    z = type("Z", (), dict(records=str(tmp_path), players=str(pq), target="2026-12-04", day=None, max_age_min=30, no_names=True))
    R.cmd_como_foi(z)
    R.cmd_como_foi(z)   # segunda vez não grava de novo
    led = pd.read_csv(tmp_path / "ops" / "selecoes_resultado.csv")
    assert len(led) == 1 and led.player_id.iloc[0] == 1          # só a 'vale' vira seleção
    pr = pd.read_csv(tmp_path / "ops" / "selecoes_preco.csv")
    assert len(pr) == 2 and set(pr.status_preco) == {"vale", "nao_vale"} and set(pr.regra) == {"A1"}
    one = pr[pr.player_id == 1].iloc[0]
    assert one.linha_casa == 10.5 and abs(one.prob_casa - 0.5) < 1e-9 and bool(one.acerto_linha_casa) and abs(one.retorno - 0.909) < 1e-3
    page = sorted((tmp_path / "reports" / "2026-12-04").glob("BDH_2026-12-04_AUDITORIA_*.html"))[-1].read_text()
    assert "Preço real e resultado contra a casa" in page and "1 com preço real" in page and "1 de 1" in page


def test_minutes_by_band(tmp_path):
    led = tmp_path / "ledger"; led.mkdir()
    pd.DataFrame(dict(target_date=["2026-12-02"] * 3, v3_min=[30, 20, 10], real_min=[33, 15, 16], played=[True] * 3,
                      counts_for_confirmation=[True, True, False])).to_csv(led / "2026-12-02.csv", index=False)
    t, rounds, n = BA.minutes_by_band(led, "2026-12-02")
    acc = t[t.escopo == "acumulado"].set_index("faixa").mae
    assert n == 2 and acc["25 min ou mais"] == 3 and acc["15 a 25 min"] == 5 and np.isnan(acc["abaixo de 15 min"])


def test_unprojected_alert():
    m = pd.DataFrame(dict(key=["a b", "c d"], name=["A B", "C D"], team_sgo=["X_NBA"] * 2, start=[pd.Timestamp(START)] * 2, metric=["pts"] * 2, line=[9.5, 4.5]))
    u = BA.unprojected(m, {"a b"}, {"c d": 0.0})
    assert list(u.name) == ["C D"] and "pontos 4,5" in u.mercados.iloc[0]
    assert "não jogou" in BA.unprojected_html(u)


def test_shadow_m_rules_frozen():
    assert SM.CFG["M1"]["limiar_abs"] == 0.10 and SM.CFG["M3"]["faixa_prob"] == [0.55, 0.67] and SM.CFG["M3"]["min_v3_min"] == 20.0
    assert abs(SM.m1_distance(13.2, 12.0) - 0.1) < 1e-9 and SM.m1_lock("pts", 0.1) and not SM.m1_lock("reb", 0.5)
    assert abs(SM.m1_distance(2.3, 2.0) - 0.1) < 1e-9          # piso de 3 no denominador
    assert SM.m2_block("pts", "Under") and SM.m2_block("reb", "Over") and not SM.m2_block("reb", "Under") and not SM.m2_block("ast", "Over")
    assert SM.model_side(5.0, 4.5) == "Over" and SM.model_side(4.0, 4.5) == "Under" and SM.model_side(4.5, 4.5) is None


def test_shadow_m_record_grade_and_summary(tmp_path):
    day = "2026-12-03"
    rec = tmp_path / "prospective" / day / "20261203T230000Z"; rec.mkdir(parents=True)
    (rec / "manifest.json").write_text(json.dumps(dict(target_date=day)))
    pd.DataFrame(dict(game_id=["espn:1"] * 2, team_id=[100, 100], player_id=[1, 2], start_utc=[START] * 2, v3_min=[30.0, 24.0], valid_projection=[True, True],
                      **{f"dec_mean_{m}": [12.0, 4.0] for m in SM.M}, **{f"dec_med_{m}": [11.0, 4.0] for m in SM.M})).to_csv(rec / "shadow_projections.csv", index=False)
    out = tmp_path / "reports" / day; out.mkdir(parents=True)
    rf = out / f"BDH_{day}_T60_ODDS_RAW_20261203T230000Z.json"
    raw(rf, "2026-12-03T23:00:00Z", [("U1", "Um Jogador", "points", 13.5, "-110", "-110"), ("U1", "Um Jogador", "assists", 3.5, "-110", "-110"),
                                    ("D2", "Dois Jogador", "assists", 4.5, "+100", "-120")])
    sel = _sel([(1, "Um Jogador", "pts", "Over", 10.5)])
    f, cnt = SM.record(rec, out, "T60", [rf], {1: "Um Jogador", 2: "Dois Jogador"}, sel, None, None, {1: dict(ast=3.0), 2: dict(ast=5.0)},
                       now=pd.Timestamp("2026-12-03T23:01:00Z"))
    assert f is not None and cnt["mercados"] == 3 and cnt["cartoes"] == 1
    rows = pd.read_csv(f)
    assert set(rows.param_hash) == {SM.params_hash()}
    pts = rows[(rows.escopo == "mercado") & (rows.metric == "pts")].iloc[0]
    assert pts.side == "Under" and bool(pts.m1_trava) and bool(pts.m2_bloqueio)          # (13,5 − 11) ÷ 11 ≥ 10%
    card = rows[rows.escopo == "cartao"].iloc[0]
    assert bool(card.m1_trava) and bool(card.m2_bloqueio)
    act = pd.DataFrame(dict(player_id=[1, 2], minutes_numeric=[31, 20], pts=[15, 2], reb=[3, 2], ast=[5, 4], fg3m=[1, 0]))
    html = SM.audit_block(tmp_path, day, act)
    G = pd.read_csv(tmp_path / "ops" / "sombra_m_avaliacao.csv")
    ast = G[(G.escopo == "mercado") & (G.metric == "ast")].set_index("player_id")
    assert ast.loc[1, "side"] == "Over" and bool(ast.loc[1, "acerto_linha_casa"])          # 12 > 3,5 → Over; real 5
    assert ast.loc[2, "side"] == "Under" and bool(ast.loc[2, "acerto_linha_casa"])         # 4 < 4,5 → Under; real 4
    assert ast.loc[1, "side_controle"] == "Under" and not bool(ast.loc[1, "acerto_controle"])
    assert "M4. Assistências contra a casa" in html and "Controle (média da temporada)" in html
    SM.audit_block(tmp_path, day, act)
    assert len(pd.read_csv(tmp_path / "ops" / "sombra_m_avaliacao.csv")) == len(G)       # uma vez por rodada


def test_audit_texts_follow_data():
    assert AD.verdict(8, 8.1, 0.58, 0.6) == "dentro do esperado"
    assert AD.verdict(5, 8.1, 0.04, 0.99).startswith("abaixo do que o acaso")
    assert AD.verdict(6, 8.1, 0.2, 0.9).startswith("abaixo do esperado, mas dentro")
    t = AD.margin_txt(5.7, 6.5, "Under", "reb")
    assert "0,8 abaixo da linha 6,5" in t and "margem estreita" in t and "+0,8 sobre" not in t
    assert "margem confortável" in AD.margin_txt(9.96, 7.5, "Over", "pts")                 # caso Risacher: folga 2,5 não é estreita
    assert "contra o lado" in AD.margin_txt(7.0, 7.5, "Over", "pts")
