"""Testes da múltipla da manhã e da linha cedo × fechamento (ops/multipla.py; pedido do Eduardo, 03/12). Sem rede."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import multipla as MP  # noqa: E402

DAY = "2026-12-04"
NOW = pd.Timestamp("2026-12-04T10:35:00+00:00")
LINES = np.arange(0, 61) + 0.5


def _odd(pid, stat, side, bk):
    return f"{stat}-{pid}-game-ou-{side}"


def ev(eid, start, players, markets, fetched=None):
    """markets: [(pid, stat, consensus_line, cons_over, cons_under, {book: (line, over, under)})]"""
    odds = {}
    for pid, stat, L, co, cu, books, *op in markets:
        o_id, u_id = _odd(pid, stat, "over", None), _odd(pid, stat, "under", None)
        ob = {b: dict(odds=v[1], overUnder=str(v[0]), available=True) for b, v in books.items()}
        ub = {b: dict(odds=v[2], overUnder=str(v[0]), available=True) for b, v in books.items()}
        extra = op[0] if op else {}
        odds[o_id] = dict(oddID=o_id, opposingOddID=u_id, statID=stat, statEntityID=pid, periodID="game", betTypeID="ou", sideID="over",
                          bookOverUnder=str(L), bookOdds=co, byBookmaker=ob, openBookOverUnder=str(extra.get("open_line", L)), openBookOdds=extra.get("open_over", co))
        odds[u_id] = dict(oddID=u_id, opposingOddID=o_id, statID=stat, statEntityID=pid, periodID="game", betTypeID="ou", sideID="under",
                          bookOverUnder=str(L), bookOdds=cu, byBookmaker=ub, openBookOverUnder=str(extra.get("open_line", L)), openBookOdds=extra.get("open_under", cu))
    return dict(eventID=eid, status=dict(startsAt=start), players={p: dict(name=n) for p, n in players.items()}, odds=odds)


def raw(path, fetched, events):
    Path(path).write_text(json.dumps(dict(fetched_at_utc=fetched, data=events)))
    return Path(path)


def info():
    rows = [
        dict(game_id="g1", team_id=1, player_id=11, player="Ana Alves", team="AAA", game="AAA@BBB", start_utc="2026-12-05T00:00:00+00:00", status="unverified", v3_min=30),
        dict(game_id="g1", team_id=2, player_id=12, player="Beto Brás", team="BBB", game="AAA@BBB", start_utc="2026-12-05T00:00:00+00:00", status="questionable", v3_min=32),
        dict(game_id="g2", team_id=3, player_id=21, player="Caio Cruz", team="CCC", game="CCC@DDD", start_utc="2026-12-05T01:00:00+00:00", status="available", v3_min=28),
        dict(game_id="g3", team_id=5, player_id=31, player="Davi Dias", team="EEE", game="EEE@FFF", start_utc="2026-12-05T02:00:00+00:00", status="probable", v3_min=26),
        dict(game_id="g3", team_id=6, player_id=32, player="Eva Elo", team="FFF", game="EEE@FFF", start_utc="2026-12-05T02:00:00+00:00", status="unverified", v3_min=25),
    ]
    x = pd.DataFrame(rows)
    x["start"] = pd.to_datetime(x.start_utc, utc=True)
    x["tip"] = x.start.dt.tz_convert(MP.SP).dt.strftime("%Hh%M")
    return x


def dist_row(pid, metric, mean, p_at):
    """Grade com P(X > L) decrescente; p_at = {linha: prob_over} fixa os pontos que o teste usa."""
    p = np.clip(1 - (LINES / (2 * mean + 1)), 0, 1)
    for L, v in p_at.items():
        p[int(L - 0.5)] = v
    return dict(game_id="x", team_id=0, player_id=pid, metric=metric, mean=mean, median=mean, p_over=json.dumps(p.round(5).tolist()))


def dist():
    return pd.DataFrame([dist_row(11, "pts", 22.0, {20.5: 0.66}), dist_row(12, "pts", 25.0, {24.5: 0.70}),
                         dist_row(21, "reb", 8.0, {7.5: 0.62}), dist_row(31, "ast", 6.0, {5.5: 0.60}), dist_row(32, "fg3m", 2.0, {2.5: 0.30})])


def morning_events():
    return [
        ev("E1", "2026-12-05T00:00:00.000Z", {"ANA": "Ana Alves", "BETO": "Beto Bras"}, [
            ("ANA", "points", 20.5, "-110", "-110", {"fanduel": (20.5, "-110", "-110"), "draftkings": (20.5, "-125", "+105")}),   # 1.91 ≥ 1.52; 0.66 > 0.5 → passa
            ("BETO", "points", 24.5, "-110", "-110", {"fanduel": (24.5, "-110", "-110")}),          # em dúvida no boletim → fora
        ]),
        ev("E2", "2026-12-05T01:00:00.000Z", {"CAIO": "Caio Cruz"}, [
            ("CAIO", "rebounds", 7.5, "-105", "-115", {"fanduel": (7.5, "-105", "-115"), "draftkings": (7.5, "-140", "+110")}),   # FD 1.95 ≥ 1.62 passa; DK 1.71 ≥ 1.62 mas casa 0.58 <0.62 passa
        ]),
        ev("E3", "2026-12-05T02:00:00.000Z", {"DAVI": "Davi Dias", "EVA": "Eva Elo"}, [
            ("DAVI", "assists", 5.5, "+100", "-120", {"fanduel": (5.5, "+100", "-120")}),            # provável → entra com aviso
            ("EVA", "threePointersMade", 2.5, "+120", "-150", {"fanduel": (2.5, "+120", "-150")}),  # under 0.70 × odd 1.67 → passa (Under)
        ]),
    ]


def test_candidates_rules_and_build(tmp_path):
    r = raw(tmp_path / f"BDH_{DAY}_PRELIMINAR_ODDSMANHA_20261204T103500Z.json", "2026-12-04T10:35:00+00:00", morning_events())
    cons, offs = MP.parse_raw(r)
    assert set(offs.side) == {"Over", "Under"} and offs.odd_opp.notna().all()
    C = MP.candidates(offs, info(), dist(), NOW)
    assert "Beto Brás" not in set(C.player)                     # em dúvida no boletim: fora
    assert (C.chance >= 0.55).all() and (C.odd >= C.odd_min).all() and (C.vantagem_pp > 0).all()
    d = C[C.player == "Davi Dias"]
    assert len(d) == 0 or d.aviso.all()                          # provável: só com aviso
    eva = C[C.player == "Eva Elo"]
    assert set(eva.side) == {"Under"} and abs(eva.chance.iloc[0] - 0.70) < 1e-6
    M = MP.build(C)
    assert [m["id"] for m in M] == ["D", "T"]
    t = M[1]
    assert t["book"] == "fanduel" and len({l["game_id"] for l in t["legs"]}) == 3        # mesma casa, um jogo por perna
    assert abs(t["chance"] - np.prod([l["chance"] for l in t["legs"]])) < 1e-4
    assert abs(t["odd"] - round(np.prod([l["odd"] for l in t["legs"]]), 2)) < 1e-9
    assert t["margem"] > 0 and t["ev_casa"] < 0                  # a margem se acumula


def test_no_bet_when_book_price_below_model_minimum(tmp_path):
    evs = [ev("E1", "2026-12-05T00:00:00.000Z", {"ANA": "Ana Alves"}, [("ANA", "points", 20.5, "-200", "+160", {"fanduel": (20.5, "-200", "+160")})])]
    r = raw(tmp_path / "x.json", "2026-12-04T10:35:00+00:00", evs)
    _, offs = MP.parse_raw(r)
    C = MP.candidates(offs, info(), dist(), NOW)
    assert C[(C.player == "Ana Alves") & (C.side == "Over")].empty        # 1.50 < 1.52 (odd mínima de 66%)


def test_record_once_and_audit(tmp_path):
    out = tmp_path / "records" / "reports" / DAY
    out.mkdir(parents=True)
    r = raw(out / f"BDH_{DAY}_PRELIMINAR_ODDSMANHA_20261204T103500Z.json", "2026-12-04T10:35:00+00:00", morning_events())
    jf, j = MP.record(out, DAY, r, info(), dist(), NOW)
    assert j["multis"] and Path(jf).exists()
    jf2, _ = MP.record(out, DAY, r, info(), dist(), NOW + pd.Timedelta(hours=1))
    assert jf2 == jf                                                   # uma vez por dia
    assert MP.official_json(out) == jf
    # fechamento: linha de Ana subiu (a favor do Over cedo); Caio mesma linha, odd caiu
    close = [ev("E1", "2026-12-05T00:00:00.000Z", {"ANA": "Ana Alves"}, [("ANA", "points", 21.5, "-110", "-110", {"fanduel": (21.5, "-110", "-110")})]),
             ev("E2", "2026-12-05T01:00:00.000Z", {"CAIO": "Caio Cruz"}, [("CAIO", "rebounds", 7.5, "-130", "+110", {"fanduel": (7.5, "-130", "+110")})]),
             ev("E3", "2026-12-05T02:00:00.000Z", {"DAVI": "Davi Dias", "EVA": "Eva Elo"}, [
                 ("DAVI", "assists", 5.5, "+100", "-120", {"fanduel": (5.5, "+100", "-120")}),
                 ("EVA", "threePointersMade", 2.5, "+120", "-150", {"fanduel": (2.5, "+120", "-150")})])]
    raw(out / f"BDH_{DAY}_T60_ODDS_RAW_20261204T230000Z.json", "2026-12-04T23:00:00+00:00", close)
    act = pd.DataFrame(dict(player_id=[11, 21, 31, 32], minutes_numeric=[30, 28, 0, 25], pts=[25, 5, 0, 8], reb=[3, 9, 0, 2], ast=[2, 1, 0, 1], fg3m=[1, 0, 0, 1]))
    html = MP.audit_block(tmp_path / "records", DAY, act, n_boot=50)
    assert "Múltipla da manhã" in html and "Linha cedo" in html
    G = pd.read_csv(tmp_path / "records" / "ops" / "multipla_resultado.csv")
    t = G[G.multi_id == "T"].iloc[0]
    assert t.pernas_validas == t.pernas - (1 if "Davi Dias" in t.detalhe else 0)            # Davi não jogou: perna anulada
    H = pd.read_csv(tmp_path / "records" / "ops" / "clv_avaliacao.csv")
    a = H[(H.player == "Ana Alves") & (H.grupo == "Pernas da múltipla")].iloc[0]
    assert a.mov_linha == 1.0 and a.fonte_cedo == "manha"
    c = H[(H.player == "Caio Cruz") & (H.grupo == "Pernas da múltipla")].iloc[0]
    assert bool(c.mesma_linha) and c.clv_preco > 0                       # odd da manhã 1.95 > o que o fechamento justifica
    n = len(H)
    MP.audit_block(tmp_path / "records", DAY, act, n_boot=50)
    assert len(pd.read_csv(tmp_path / "records" / "ops" / "clv_avaliacao.csv")) == n          # grava uma vez por rodada


def test_early_falls_back_to_source_opening(tmp_path):
    d = tmp_path / "day"
    d.mkdir()
    close = [ev("E1", "2026-12-05T00:00:00.000Z", {"ANA": "Ana Alves"},
                [("ANA", "points", 21.5, "-110", "-110", {"fanduel": (21.5, "-110", "-110")}, dict(open_line=19.5, open_over="+100", open_under="-120"))])]
    raw(d / f"BDH_{DAY}_T60_ODDS_RAW_20261204T230000Z.json", "2026-12-04T23:00:00+00:00", close)
    E, fonte = MP.early(d)
    assert fonte.startswith("abertura") and E.line.iloc[0] == 19.5 and E.odd_over.iloc[0] == 2.0


def test_snapshot_budget_and_once(tmp_path, monkeypatch):
    rec = tmp_path / "rec"
    rec.mkdir()
    pd.DataFrame(dict(game_id=["g1", "g2"], start_utc=["2026-12-05T00:00:00+00:00", "2026-12-05T01:00:00+00:00"])).to_csv(rec / "fixtures.csv", index=False)
    out = tmp_path / "out"
    out.mkdir()
    led = tmp_path / "usage.csv"
    pd.DataFrame([dict(fetched_at_utc="2026-12-04T09:00:00+00:00", run_id=1, mode="T60", http=200, requests=1, objects=MP.OC.MONTH_CAP - 100, games_requested=1)]).to_csv(led, index=False)
    f, why = MP.snapshot(out, rec, led, DAY, NOW, key="k")
    assert f is None and "orçamento" in why                            # reserva mensal protege o T-60/T-30
    calls = []
    monkeypatch.setattr(MP.OC, "fetch_events", lambda *a: calls.append(a) or (200, {}, dict(success=True, data=morning_events()[:2])))
    led.unlink()
    f, why = MP.snapshot(out, rec, led, DAY, NOW, key="k")
    assert f is not None and why == "coletada" and len(calls) == 1
    f2, why2 = MP.snapshot(out, rec, led, DAY, NOW + pd.Timedelta(minutes=30), key="k")
    assert f2 == f and len(calls) == 1                                 # cobertura boa: não coleta de novo
    assert pd.read_csv(led).objects.sum() == 2
