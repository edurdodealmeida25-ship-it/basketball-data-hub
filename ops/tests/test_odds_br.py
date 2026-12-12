"""Preço da Betano/bet365 (odds-api.net) e regra A1 com linha exata (decisão do Eduardo, 12/12/2026). Sem rede."""
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import book_audit as BA  # noqa: E402
import odds_br as OB  # noqa: E402

START = "2026-12-13T00:00:00Z"
T0 = int(pd.Timestamp(START).timestamp())


def item(bk, player, metric, side, line, odds, nv=None):
    return dict(bookmaker=bk, player_name=player, metric=metric, line=f"{side} {line}", odds=odds, odds_no_vig=nv, is_available=True,
                source_ts="2026-12-12T22:50:00Z")


def snaps():
    it = [
        # Betano: linha principal 16.5 com os dois lados + escada de Over
        item("betano", "cam spencer", "player points", "over", 16.5, 1.88), item("betano", "cam spencer", "player points", "under", 16.5, 1.82),
        item("betano", "cam spencer", "player points", "over", 14.5, 1.55), item("betano", "cam spencer", "player points", "over", 19.5, 2.72),
        # bet365: só Over em degraus ("20+" = over 19.5), paga mais que a Betano em 19.5
        item("bet365", "cam spencer", "player points", "over", 19.5, 2.80), item("bet365", "cam spencer", "player points", "over", 14.5, 1.43),
        # bet365 nunca decide Under, mesmo se aparecer
        item("bet365", "cam spencer", "player points", "under", 16.5, 9.0),
        item("pinnacle", "cam spencer", "player points", "over", 16.5, 1.88, 1.95), item("pinnacle", "cam spencer", "player points", "under", 16.5, 1.88, 2.05),
        # bolas de 3 com nomes diferentes de métrica por casa
        item("betano", "nickeil alexander-walker", "player 3pt field goals", "over", 2.5, 1.57),
        item("betano", "nickeil alexander-walker", "player 3pt field goals", "under", 2.5, 2.27),
        item("bet365", "nickeil alexander-walker", "player threes", "over", 2.5, 1.65),
        item("betano", "kel'el ware", "player rebounds", "over", 8.5, 1.9), item("betano", "kel'el ware", "player rebounds", "under", 8.5, 1.9),
    ]
    return {"E1": dict(items=it)}


EVS = [dict(event_id="E1", start_time=T0, home_team="B", away_team="A", bookmakers=dict(betano="x", bet365="y")),
       dict(event_id="E2", start_time=T0 + 3 * 3600, home_team="D", away_team="C", bookmakers=dict(betano="x"))]


def sel(rows):
    return pd.DataFrame([dict(game_id="espn:1", game="A@B", tip="21h00", start_utc=START, player_id=pid, player=nm, team="A", metric=m, side=s,
                              line=L, chance=0.6, odd_min=om, best=True) for pid, nm, m, s, L, om in rows])


def test_exact_line_bet365_over_only_best_price():
    s = sel([(1, "Cam Spencer", "pts", "Over", 19.5, 2.5),       # bet365 2,80 > Betano 2,72 → casa bet365
             (1, "Cam Spencer", "pts", "Over", 14.5, 1.50),      # Betano 1,55 > bet365 1,43
             (1, "Cam Spencer", "pts", "Over", 13.5, 1.40),      # linha que nenhuma oferece → sem_linha
             (1, "Cam Spencer", "pts", "Under", 16.5, 1.85),     # Under só na Betano (1,82 < 1,85) → nao_vale; bet365 ignorada
             (1, "Cam Spencer", "pts", "Under", 18.5, 1.30),     # Under fora da linha principal → sem_linha
             (2, "Nickeil Alexander-Walker", "fg3m", "Over", 2.5, 1.60),
             (3, "Kel'el Ware", "reb", "Under", 8.5, 1.80),
             (4, "Fulano Ausente", "ast", "Over", 3.5, 1.6)])
    c = OB.compare(s, EVS, snaps(), "2026-12-12T23:00:00+00:00")
    r = {(x.player_id, x.side, x.line): x for x in c.itertuples()}
    a = r[(1, "Over", 19.5)]
    assert a.status == "vale" and a.casa == "bet365" and a.odd_casa == 2.80 and a.betano_odd == 2.72
    b = r[(1, "Over", 14.5)]
    assert b.status == "vale" and b.casa == "betano" and b.odd_casa == 1.55
    assert r[(1, "Over", 13.5)].status == "sem_linha"
    u = r[(1, "Under", 16.5)]
    assert u.status == "nao_vale" and u.casa == "betano" and np.isnan(u.bet365_odd) and u.pinnacle_odd_sem_margem == 2.05
    assert r[(1, "Under", 18.5)].status == "sem_linha" and "linha principal" in r[(1, "Under", 18.5)].nota
    t = r[(2, "Over", 2.5)]
    assert t.status == "vale" and t.casa == "bet365" and t.odd_casa == 1.65    # 'player threes' (bet365) × '3pt field goals' (Betano)
    assert r[(3, "Under", 8.5)].status == "vale"                                  # apóstrofo no nome
    assert r[(4, "Over", 3.5)].status == "sem_jogador"


def test_no_event_is_sem_coleta_and_page_renders():
    s = sel([(1, "Cam Spencer", "pts", "Over", 19.5, 2.5)])
    c = OB.compare(s, [], {}, "2026-12-12T23:00:00+00:00")
    assert c.status.iloc[0] == "sem_coleta"
    c2 = OB.compare(s, EVS, snaps(), "2026-12-12T23:00:00+00:00")
    h = OB.page(c2, "2026-12-12T23:00:00+00:00", "T60")
    assert "Seleções (preço real na casa)" in h and "Cam Spencer" in h and "bet365" in h


def _run_dir(tmp_path):
    out = tmp_path / "reports"
    out.mkdir()
    s = sel([(1, "Cam Spencer", "pts", "Over", 19.5, 2.5), (1, "Cam Spencer", "pts", "Under", 16.5, 1.85)])
    s.to_csv(out / "BDH_2026-12-12_T60_SELECOES_20261212T225000Z.csv", index=False)
    # SGO do mesmo carimbo: casa americana paga 1,90 no Under 16.5 (vale na SGO, não na Betano)
    pd.DataFrame([dict(record_type="POST_MODEL_ODDS_COMPARISON", game_id="espn:1", player_id=1, metric="pts", side="Under", bookmaker="fanduel",
                       book_line=16.5, book_odds=1.90, our_line=16.5, status="vale", consensus_line=16.5, consensus_odds=1.87,
                       fetched_at_utc="2026-12-12T22:51:00Z")]).to_csv(out / "BDH_2026-12-12_T60_ODDS_COMPARA_20261212T225000Z.csv", index=False)
    raw = tmp_path / "raw.json.gz"
    raw.write_bytes(gzip.compress(json.dumps(dict(fetched_at_utc="2026-12-12T22:52:00+00:00", events=EVS, snapshots=snaps())).encode()))
    return out, raw


def test_coletar_offline_writes_compare_with_sgo_side_by_side(tmp_path):
    out, raw = _run_dir(tmp_path)
    OB.main(["coletar", "--out", str(out), "--mode", "T60", "--ledger", str(tmp_path / "u.csv"), "--raw-json", str(raw)])
    c = pd.read_csv(out / "BDH_2026-12-12_T60_ODDSBR_COMPARA_20261212T225000Z.csv")
    u = c[c.side == "Under"].iloc[0]
    assert u.status == "nao_vale" and u.sgo_status == "vale" and u.sgo_odd == 1.90 and u.sgo_casa == "fanduel"
    assert (out / "BDH_2026-12-12_T60_ODDSBR_20261212T225000Z.html").exists()


def test_t15_uses_last_pre_lineup_selections(tmp_path):
    out, _ = _run_dir(tmp_path)
    s, prefix, stamp = OB.selections(out, "T15", None)
    assert len(s) == 2 and prefix == "BDH_2026-12-12_T15" and stamp.endswith("Z")


def test_missing_key_does_nothing(tmp_path, monkeypatch, capsys):
    out, _ = _run_dir(tmp_path)
    monkeypatch.delenv("ODDS_API_NET_KEY", raising=False)
    OB.main(["coletar", "--out", str(out), "--mode", "T60", "--ledger", str(tmp_path / "u.csv")])
    assert "ausente" in capsys.readouterr().out
    assert not list(out.glob("*ODDSBR_COMPARA*"))


def test_audit_a1_uses_betano_and_keeps_sgo_parallel(tmp_path):
    out, raw = _run_dir(tmp_path)
    OB.main(["coletar", "--out", str(out), "--mode", "T60", "--ledger", str(tmp_path / "u.csv"), "--raw-json", str(raw)])
    g = sel([(1, "Cam Spencer", "pts", "Over", 19.5, 2.5), (1, "Cam Spencer", "pts", "Under", 16.5, 1.85)])
    g["target_date"], g["real"], g["resultado"], g["klass"], g["mode"], g["generated_at_utc"] = "2026-12-12", 15.0, ["não bateu", "bateu"], "x", "T60", ""
    x = BA.annotate(g, out, market=pd.DataFrame(columns=["key", "metric", "line", "odd_over", "odd_under", "fetched", "start"]))
    o = x[x.side == "Over"].iloc[0]
    u = x[x.side == "Under"].iloc[0]
    assert o.fonte_preco == "betano_bet365" and o.status_preco == "vale" and o.casa == "bet365" and o.odd_casa == 2.80
    assert u.status_preco == "nao_vale" and u.status_preco_sgo == "vale" and abs(u.retorno_sgo - 0.90) < 1e-9 and np.isnan(u.retorno_casa)
    off = BA.official(x, "2026-12-12")
    assert len(off) == 1 and off.side.iloc[0] == "Over"
    assert BA.record_prices_br(tmp_path, "2026-12-12", x) and not BA.record_prices_br(tmp_path, "2026-12-12", x)
    h = BA.br_block_html(x, pd.read_csv(tmp_path / "ops" / "selecoes_preco_br.csv"))
    assert "Betano/bet365 × SportsGameOdds" in h and "cortou: 1" in h


def test_audit_before_br_start_unchanged(tmp_path):
    out, raw = _run_dir(tmp_path)
    OB.main(["coletar", "--out", str(out), "--mode", "T60", "--ledger", str(tmp_path / "u.csv"), "--raw-json", str(raw)])
    g = sel([(1, "Cam Spencer", "pts", "Under", 16.5, 1.85)])
    g["target_date"], g["real"], g["resultado"], g["klass"], g["mode"], g["generated_at_utc"] = "2026-12-11", 15.0, "bateu", "x", "T60", ""
    x = BA.annotate(g, out, market=pd.DataFrame(columns=["key", "metric", "line", "odd_over", "odd_under", "fetched", "start"]))
    assert "status_preco_sgo" not in x and x.status_preco.iloc[0] == "vale"


def test_game_without_br_collection_falls_back_to_sgo(tmp_path):
    out, _ = _run_dir(tmp_path)   # sem ODDSBR_COMPARA: a SportsGameOdds decide (reserva)
    g = sel([(1, "Cam Spencer", "pts", "Under", 16.5, 1.85)])
    g["target_date"], g["real"], g["resultado"], g["klass"], g["mode"], g["generated_at_utc"] = "2026-12-12", 15.0, "bateu", "x", "T60", ""
    x = BA.annotate(g, out, market=pd.DataFrame(columns=["key", "metric", "line", "odd_over", "odd_under", "fetched", "start"]))
    assert x.fonte_preco.iloc[0] == "sgo_reserva" and x.status_preco.iloc[0] == "vale"


# ------------------------------------------------------------------ odd mínima ajustada pelo mercado (registro paralelo, 12/12)
def test_adjusted_min_odd_betano_no_vig_and_floor():
    s = sel([(1, "Cam Spencer", "pts", "Under", 16.5, 1.85), (1, "Cam Spencer", "pts", "Over", 19.5, 2.5)])
    c = OB.compare(s, EVS, snaps(), "2026-12-12T23:00:00+00:00")
    u = c[c.side == "Under"].iloc[0]
    pm = (1 / 1.82) / (1 / 1.88 + 1 / 1.82)
    assert abs(u.chance_mercado - round(pm, 4)) < 1e-9 and u.fonte_chance_mercado == "betano"
    assert abs(u.chance_ajustada - round(0.5 * 0.6 + 0.5 * pm, 4)) < 1e-9
    assert u.odd_min_ajustada == round(1 / u.chance_ajustada, 2) and u.passaria_ajustada == bool(1.82 >= u.odd_min_ajustada)
    o = c[c.side == "Over"].iloc[0]   # degrau da escada: margem da linha principal da Betano (16.5: 1,88 / 1,82)
    assert o.fonte_chance_mercado == "betano_degrau_margem_principal"
    assert abs(o.chance_mercado - round((1 / 2.72) / (1 / 1.88 + 1 / 1.82), 4)) < 1e-9
    s2 = sel([(1, "Cam Spencer", "pts", "Under", 18.5, 1.3)])   # Under fora da linha principal: sem chance do mercado
    assert pd.isna(OB.compare(s2, EVS, snaps(), "2026-12-12T23:00:00+00:00").chance_mercado.iloc[0])
    assert OB.ajuste(0.95, 0.95) == (0.95, 1.30)   # piso


def test_adjusted_falls_back_to_sgo_consensus():
    cons = {(OB.name_key("Cam Spencer"), "pts"): (19.5, 2.6, 1.5)}
    s = sel([(1, "Cam Spencer", "pts", "Over", 19.5, 2.5)])
    c = OB.compare(s, EVS, snaps(), "2026-12-12T23:00:00+00:00", cons=cons)
    assert c.fonte_chance_mercado.iloc[0] == "sgo_consenso" and abs(c.chance_mercado.iloc[0] - round((1 / 2.6) / (1 / 2.6 + 1 / 1.5), 4)) < 1e-9


def test_anotar_page_fields(tmp_path):
    out, raw = _run_dir(tmp_path)
    (out / "BDH_2026-12-12_T60_ODDSBR_RAW_20261212T225000Z.json.gz").write_bytes(raw.read_bytes())
    D = dict(games=[dict(started=False, picks=[dict(n="Cam Spencer", m="pts", side="Under", line=16.5, prob=60, odd="1,67")]),
                    dict(started=True, picks=[dict(n="Cam Spencer", m="pts", side="Under", line=16.5, prob=60)])])
    assert OB.anotar(D, out, "2026-12-12", "T60", "20261212T225000Z") == 1
    p = D["games"][0]["picks"][0]
    assert p["casa"] == "Betano" and p["odd_casa"] == "1,82"
    assert p["chance_ajustada"] == 55 and p["odd_min_ajustada"] == "1,80" and p["passaria_ajustada"] is True and p["prob"] == 60
    assert "chance_ajustada" not in D["games"][1]["picks"][0]


def test_audit_adjusted_version(tmp_path):
    out, raw = _run_dir(tmp_path)
    OB.main(["coletar", "--out", str(out), "--mode", "T60", "--ledger", str(tmp_path / "u.csv"), "--raw-json", str(raw)])
    g = sel([(1, "Cam Spencer", "pts", "Under", 16.5, 1.80)])
    g["target_date"], g["real"], g["resultado"], g["klass"], g["mode"], g["generated_at_utc"] = "2026-12-12", 15.0, "bateu", "x", "T60", ""
    x = BA.annotate(g, out, market=pd.DataFrame(columns=["key", "metric", "line", "odd_over", "odd_under", "fetched", "start"]))
    assert x.status_preco.iloc[0] == "nao_vale" and pd.notna(x.chance_ajustada.iloc[0])   # oficial: odd mínima do motor (1,85) > Betano 1,82
    passa = str(x.passaria_ajustada.iloc[0]).lower() == "true"
    assert (abs(x.retorno_ajustada.iloc[0] - 0.82) < 1e-9) if passa else np.isnan(x.retorno_ajustada.iloc[0])
    assert BA.record_prices_br(tmp_path, "2026-12-12", x)
    h = BA.br_block_html(x, pd.read_csv(tmp_path / "ops" / "selecoes_preco_br.csv"))
    assert "odd mínima ajustada" in h and "Real − esperado" in h
