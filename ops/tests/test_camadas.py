"""Testes das camadas radar (D+2) e prévia (D+1) do site FDH (ops/camadas.py, pedido de 12/12). Base sintética, sem rede."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import camadas as CM  # noqa: E402
import leitura as LT  # noqa: E402

A, B = 1610612737, 1610612738           # ATL, BOS
STAR, MATE, OPP1, OUTP = 101, 102, 201, 202
NAMES = {STAR: "Estrela Um", MATE: "Colega Dois", OPP1: "Rival Um", OUTP: "Rival Fora"}
DATE = "2026-12-13"
NOW = datetime(2026, 12, 11, 10, 33, tzinfo=timezone.utc)


def _base(n=40):
    """ATL × BOS repetido. STAR faz 20 pontos e 28 nos últimos 10; OUTP (BOS) joga 30 min."""
    rows = []
    d0 = pd.Timestamp("2026-10-21")
    for k in range(n):
        g = f"0022600{k:03d}"
        date = d0 + pd.Timedelta(days=k)
        for pid, tid, oid in ((STAR, A, B), (MATE, A, B), (OPP1, B, A), (OUTP, B, A)):
            pts = (28 if k >= n - 10 else 20) if pid == STAR else (12 if pid == MATE else 15)
            rows.append(dict(game_id=g, player_id=pid, team_id=tid, opp_team_id=oid, game_date=date, season_label="2026-27",
                             mins=34.0 if pid == STAR else 30.0, minutes_numeric=34.0 if pid == STAR else 30.0,
                             fga=15, fg3a=5, fta=3, pts=pts, reb=5, ast=4, fg3m=2))
    return pd.DataFrame(rows)


def _rec(tmp, with_out=True, escala=3, v3_min=34.0):
    rec = tmp / "rec"
    rec.mkdir()
    pd.DataFrame([dict(game_id="espn:9", home_team_id=B, away_team_id=A, start_utc="2026-12-14T00:30:00+00:00", fixture_source="ESPN")]).to_csv(rec / "fixtures.csv", index=False)
    rows = []
    for pid, tid, oid, v3 in ((STAR, A, B, 29.0), (MATE, A, B, 12.0), (OPP1, B, A, 15.0)):
        r = dict(game_id="espn:9", player_id=pid, team_id=tid, opp_team_id=oid, status="unverified", v3_min=v3_min, record_type="prospective_shadow")
        for m, v in (("pts", v3), ("reb", 5.0), ("ast", 4.0), ("fg3m", 2.0)):
            r.update({f"v3_{m}": v, f"dec_med_{m}": v, f"p10_{m}": v - 6, f"p90_{m}": v + 6})
        rows.append(r)
    pd.DataFrame(rows).to_csv(rec / "shadow_projections.csv", index=False)
    st = [dict(player_id=OUTP, team_id=B, status="out", observed_at="2026-12-11T01:30:00+00:00", source="https://x", matchup="ATL@BOS",
               player="Fora, Rival", origem="último boletim (desfalque conhecido)", jogo_boletim="2026-12-11", reason="Injury/Illness - Knee")] if with_out else []
    pd.DataFrame(st, columns=["player_id", "team_id", "status", "observed_at", "source", "matchup", "player", "origem", "jogo_boletim", "reason"]).to_csv(rec / "status_pre_jogo.csv", index=False)
    lines = (np.arange(0, 61) + 0.5).tolist()
    dist = []
    for pid, v3 in ((STAR, 29.0), (MATE, 12.0), (OPP1, 15.0)):
        po = [float(1 / (1 + np.exp((L - v3) / escala))) for L in lines]
        dist.append(dict(game_id="espn:9", player_id=pid, metric="pts", method="empirica_por_faixa", lines=json.dumps(lines), p_over=json.dumps(po), matches_record=True))
    pd.DataFrame(dist).to_csv(tmp / "dist.csv", index=False)
    return rec


def _raw(tmp, over=(1.83, 1.80), linha="25.5"):
    def am(dec):
        return f"+{round((dec - 1) * 100)}" if dec >= 2 else f"-{round(100 / (dec - 1))}"
    ev = dict(eventID="e1", status=dict(startsAt="2026-12-14T00:30:00Z"), teams=dict(home=dict(names=dict(short="BOS")), away=dict(names=dict(short="ATL"))),
              players={"P1": dict(name="Estrela Um")},
              odds={"o1": dict(betTypeID="ou", periodID="game", statID="points", sideID="over", statEntityID="P1", opposingOddID="u1",
                               bookOverUnder=linha, bookOdds=am(over[1]), byBookmaker=dict(fanduel=dict(overUnder=linha, odds=am(over[0])), draftkings=dict(overUnder=linha, odds=am(over[1])))),
                    "u1": dict(betTypeID="ou", periodID="game", statID="points", sideID="under", statEntityID="P1", opposingOddID="o1",
                               bookOverUnder=linha, bookOdds=am(1.95), byBookmaker=dict(fanduel=dict(overUnder=linha, odds=am(1.95)), draftkings=dict(overUnder=linha, odds=am(1.98)))),
                    "points-home-game-sp-home": dict(bookSpread="-6.5")})
    f = tmp / "raw.json"
    f.write_text(json.dumps(dict(fetched_at_utc="2026-12-12T10:33:00+00:00", data=[ev])))
    return f


def test_linha_de_referencia():
    assert CM.ref_line([20] * 30 + [28] * 10, [28] * 10) == 25.5
    assert CM.ref_line([5.0], [5.9]) == 5.5


def test_radar_sem_odd_da_casa_e_sem_oficial(tmp_path):
    rec = _rec(tmp_path)
    page, regf, D = CM.gerar("radar", DATE, rec, tmp_path / "dist.csv", None, None, tmp_path / "out", records=tmp_path / "records",
                             now=NOW, names=NAMES, p=_base())
    assert page.name.startswith(f"BDH_{DATE}_RADAR_ENXUTO_") and page.exists()
    assert D["meta"]["camada"] == "radar" and D["meta"]["data_jogo"] == DATE
    assert "multi" not in D and not any(k in D for k in ("banca", "selecoes"))
    pk = next(pk for g in D["games"] for pk in g["picks"] if pk["n"] == "Estrela Um" and pk["m"] == "pts")
    assert pk["origem"] == "radar" and pk["odd_casa"] is None and pk["linha_fonte"] == "referencia_motor"
    assert pk["line"] == 25.5 and pk["side"] == "Over"
    assert pk["leitura"]["forca"] in ("moderada", "forte")
    assert pk["odd_min"] >= pk["odd_motor"] and pk["odd"] == CM.n1(pk["odd_motor"], 2)
    assert any("não é seleção oficial" in c for c in pk["chips"])
    # desfalque conhecido aparece no jogo e no registro, e a página passa pelo leitor do site (objeto D)
    assert "BOS" in D["games"][0]["head"]["absences"] and D["desfalques"][0]["jogador"] == "Rival Fora"
    D2, _, _ = LT.read_D(page.read_text(encoding="utf-8"))
    assert D2["meta"]["camada"] == "radar"
    R = json.loads(regf.read_text())
    assert R["camada"] == "radar" and R["itens"] and R["itens"][0]["odd_casa"] is None
    assert (tmp_path / "records" / "camadas" / DATE).exists()


def test_previa_com_linha_da_casa(tmp_path):
    rec = _rec(tmp_path, escala=6)   # chance ~64% em 25,5: odd mínima ~1,56, a casa paga 1,83
    page, regf, D = CM.gerar("previa", DATE, rec, tmp_path / "dist.csv", None, None, tmp_path / "out", raw=str(_raw(tmp_path)),
                             now=NOW, names=NAMES, p=_base())
    assert page.name.startswith(f"BDH_{DATE}_PREVIA_ENXUTO_")
    pk = next(pk for g in D["games"] for pk in g["picks"] if pk["n"] == "Estrela Um" and pk["m"] == "pts")
    assert pk["origem"] == "previa" and pk["linha_fonte"] == "casa" and pk["line"] == 25.5
    assert pk["odd_casa"] == 1.83 and pk["casa"] == "fanduel"
    assert pk["odd_min"] >= 1.50 and pk["odd_casa"] >= pk["odd_min"]
    assert "1,50" in D["meta"]["camadas"]["nota"]
    assert "Handicap" in D["games"][0]["head"]["godds"]


def _picks_previa(tmp_path, **kw):
    raw = kw.pop("raw", "padrao")
    rec = _rec(tmp_path, **kw)
    raw = str(_raw(tmp_path)) if raw == "padrao" else raw
    _, regf, D = CM.gerar("previa", DATE, rec, tmp_path / "dist.csv", None, None, tmp_path / "out", raw=raw, now=NOW, names=NAMES, p=_base())
    return [pk for g in D["games"] for pk in g["picks"] if pk["n"] == "Estrela Um" and pk["m"] == "pts"], json.loads(regf.read_text())


def test_previa_corta_odd_minima_abaixo_de_150(tmp_path):
    # escala 3: chance ~76% em 25,5, odd mínima ~1,32 (passava pelo piso antigo de 1,30; o radar segue com ele)
    assert _picks_previa(tmp_path, escala=3)[0] == []


def test_previa_corta_casa_abaixo_da_odd_minima(tmp_path):
    rec = _rec(tmp_path, escala=6)
    raw = _raw(tmp_path, over=(1.52, 1.50))   # a casa paga 1,52, abaixo da odd mínima ~1,56 do motor
    _, regf, D = CM.gerar("previa", DATE, rec, tmp_path / "dist.csv", None, None, tmp_path / "out", raw=str(raw), now=NOW, names=NAMES, p=_base())
    assert not [pk for g in D["games"] for pk in g["picks"] if pk["n"] == "Estrela Um" and pk["m"] == "pts"]


def test_previa_sem_linha_da_casa_nao_tem_candidata(tmp_path):
    # consulta sem a linha do jogador: na prévia não entra a linha de referência do motor
    picks, reg = _picks_previa(tmp_path, escala=6, raw=None)
    assert picks == [] and reg["itens"] == []


def test_previa_corta_menos_de_20_minutos(tmp_path):
    assert _picks_previa(tmp_path, escala=6, v3_min=18.0)[0] == []


def test_previa_corta_minutos_ausentes(tmp_path):
    assert _picks_previa(tmp_path, escala=6, v3_min=float("nan"))[0] == []


def test_previa_aceita_20_minutos(tmp_path):
    assert _picks_previa(tmp_path, escala=6, v3_min=20.0)[0]


def test_radar_segue_sem_odd_e_com_piso_antigo(tmp_path):
    rec = _rec(tmp_path, escala=3, v3_min=18.0)
    _, _, D = CM.gerar("radar", DATE, rec, tmp_path / "dist.csv", None, None, tmp_path / "out", now=NOW, names=NAMES, p=_base())
    pk = next(pk for g in D["games"] for pk in g["picks"] if pk["n"] == "Estrela Um" and pk["m"] == "pts")
    assert pk["odd_casa"] is None and pk["odd_min"] < 1.50


def test_boletim_da_data_e_desfalque_conhecido(tmp_path):
    d = tmp_path / "inj"
    d.mkdir()
    cols = ["report_time_et", "fetched_at_utc", "game_date", "game_time_et", "matchup", "team", "team_id", "player", "player_id", "id_match", "status", "reason", "reason_method", "source"]
    rows = [["2026-12-10 17:30", "", "12/10/2026", "07:00", "ATL@BOS", "BOS", B, "Fora, Rival", OUTP, "exact", "Out", "Knee", "", "u"],
            ["2026-12-10 17:30", "", "12/10/2026", "07:00", "ATL@BOS", "BOS", B, "Um, Rival", OPP1, "exact", "Questionable", "Ankle", "", "u"],
            ["2026-12-10 17:30", "", "12/10/2026", "07:00", "ATL@BOS", "ATL", A, "Um, Estrela", STAR, "exact", "Out", "Rest", "", "u"],
            ["2026-12-10 18:30", "", "12/13/2026", "07:30", "ATL@BOS", "ATL", A, "Um, Estrela", STAR, "exact", "Probable", "Rest", "", "u"]]
    rows.append(["2026-12-10 18:30", "", "12/13/2026", "07:30", "ATL@BOS", "BOS", B, None, None, "", "NOT_YET_SUBMITTED", "", "", "u"])
    pd.DataFrame(rows, columns=cols).to_csv(d / "injury_report_x.csv", index=False)
    fx = pd.DataFrame([dict(game_id="espn:9", home_team_id=B, away_team_id=A, start_utc="2026-12-14T00:30:00+00:00")])
    S, res = CM.boletim(d, DATE, fx, now=NOW)
    st = {int(r.player_id): (r.status, r.origem) for r in S.itertuples()}
    assert st[STAR] == ("probable", "boletim da data")                    # boletim da própria data vence o antigo
    assert st[OUTP] == ("out", "último boletim (desfalque conhecido)")    # sem boletim da data: só FORA conta
    assert OPP1 not in st                                                  # dúvida antiga não vira desfalque
    # BOS aparece no boletim da data só como "não enviado": continua valendo o último boletim (Rival Fora fora)
    assert res["times_com_boletim_da_data"] == [A]


def test_auditoria_manteve_e_acertou(tmp_path):
    rec = _rec(tmp_path)
    recs = tmp_path / "records"
    day_dir = recs / "reports" / DATE
    CM.gerar("radar", DATE, rec, tmp_path / "dist.csv", None, None, day_dir, now=NOW, names=NAMES, p=_base())
    (day_dir / f"BDH_{DATE}_T60_LEITURA_20261213T230000Z.json").write_text(json.dumps(dict(itens=[
        dict(jogador="Estrela Um", mk="pts", lado="Over", linha=26.5, forca="forte", origem="leitura")])))
    p = _base()
    res = p[p.game_id == p.game_id.iloc[-1]].copy()
    res["game_date"], res["game_id"] = pd.Timestamp(DATE), "0022699999"
    res.loc[res.player_id == STAR, "pts"] = 30
    (day_dir / f"BDH_{DATE}_T30_MERCADO_LEITURA_20261213T230005Z.json").write_text(json.dumps({"itens":[{"outro":1}]}))
    R = CM.auditar(recs, DATE, pd.concat([p, res]), tmp_path / "ledger.csv")
    r = R["radar"]
    assert r["acertos"] >= 1 and r["manteve_na_decisao"]["n"] >= 1
    L = pd.read_csv(tmp_path / "ledger.csv")
    x = L[(L.jogador == "Estrela Um") & (L.mk == "pts")].iloc[0]
    assert bool(x.na_decisao) and x.forca_d0 == "forte" and bool(x.bateu)
    CM.auditar(recs, DATE, pd.concat([p, res]), tmp_path / "ledger.csv")      # uma vez por rodada
    assert len(pd.read_csv(tmp_path / "ledger.csv")) == len(L)


def test_decisao_e_filtros_de_edicao(tmp_path):
    import ui.lean as LN
    d = LN.build_data(dict(games=[], meta=dict(date_br="12/12/2026", kind="T-60")), None, "x.html")
    assert d["meta"]["camada"] == "decisao" and d["meta"]["data_jogo"] == "2026-12-12"
    # radar e prévia da mesma pasta nunca viram a "edição anterior" de uma decisão
    (tmp_path / f"BDH_{DATE}_RADAR_ENXUTO_20261211T103300Z.html").write_text(
        LN.render(dict(games=[dict(id="atl-bos", picks=[dict(leitura={})], started=False)], search=[], meta={})))
    assert LT.prev_leituras(tmp_path, DATE, f"BDH_{DATE}_T60_ENXUTO_20261213T230000Z.html") == {}


def test_agendador_previa_da_noite(tmp_path):
    import scheduler as SC
    d1 = tmp_path / "reports" / "2026-12-13"
    d1.mkdir(parents=True)
    at = lambda s: pd.Timestamp(s)   # noqa: E731
    assert SC.previa_job(tmp_path, "2026-12-12", at("2026-12-12T22:00:00Z"))[0] is None          # 19h BRT: cedo
    j, s = SC.previa_job(tmp_path, "2026-12-12", at("2026-12-13T02:31:00Z"))                     # 23h31 BRT
    assert j == dict(mode="PREVIA", window_min=0) and s["game_id"] == "previa"
    assert SC.previa_job(tmp_path, "2026-12-12", at("2026-12-13T02:31:00Z"), frozenset({("previa", "PREVIA")}))[0] is None
    assert SC.previa_job(tmp_path, "2026-12-12", at("2026-12-13T02:31:00Z"), tentativas=3)[0] is None
    (d1 / "BDH_2026-12-13_PREVIA_ENXUTO_20261212T103300Z.html").write_text("x")              # a da manhã não conta
    assert SC.previa_job(tmp_path, "2026-12-12", at("2026-12-13T02:40:00Z"))[0] is not None
    (d1 / "BDH_2026-12-13_PREVIA_ENXUTO_20261213T023500Z.html").write_text("x")              # a da noite já saiu
    assert SC.previa_job(tmp_path, "2026-12-12", at("2026-12-13T02:40:00Z"))[0] is None
    assert SC.previa_job(tmp_path, "2026-12-12", at("2026-12-13T04:30:00Z"))[0] is None          # 01h30 BRT, já feita
    assert SC.previa_job(tmp_path, "2026-12-12", at("2026-12-13T05:10:00Z"))[0] is None          # 02h10 BRT: fora da janela


def test_boletim_usa_status_ja_gravados(tmp_path):
    """Time que não jogou ontem: o boletim baixado não o traz; vale o status gravado na rodada anterior (prévia de 13/12)."""
    d = tmp_path / "inj"
    d.mkdir()
    cols = ["report_time_et", "fetched_at_utc", "game_date", "game_time_et", "matchup", "team", "team_id", "player", "player_id", "id_match", "status", "reason", "reason_method", "source"]
    pd.DataFrame([["2026-12-12 17:30", "", "12/12/2026", "07:00", "X@Y", "ATL", A, "Um, Estrela", STAR, "exact", "Available", "", "", "u"],
                  ["2026-12-12 17:30", "", "12/13/2026", "07:30", "ATL@BOS", "BOS", B, None, None, "", "NOT_YET_SUBMITTED", "", "", "u"]],
                 columns=cols).to_csv(d / "injury_report_x.csv", index=False)
    g = tmp_path / "rec" / "prospective" / "2026-12-11" / "20261212T001644Z"
    g.mkdir(parents=True)
    pd.DataFrame([dict(player_id=OUTP, team_id=B, status="out", observed_at="2026-12-12T00:30:00+00:00", source="u", matchup="BOS@Z", player="Fora, Rival"),
                  dict(player_id=OPP1, team_id=B, status="questionable", observed_at="2026-12-12T00:30:00+00:00", source="u", matchup="BOS@Z", player="Um, Rival")]
                 ).to_csv(g / "status_pre_jogo.csv", index=False)
    fx = pd.DataFrame([dict(game_id="espn:9", home_team_id=B, away_team_id=A, start_utc="2026-12-14T00:30:00+00:00")])
    S, res = CM.boletim(d, DATE, fx, now=datetime(2026, 12, 12, 23, 0, tzinfo=timezone.utc), records=tmp_path / "rec")
    st = {int(r.player_id): (r.status, r.origem) for r in S.itertuples()}
    assert st == {OUTP: ("out", "último boletim (desfalque conhecido)")}
    assert res["status_gravados"] == 2
