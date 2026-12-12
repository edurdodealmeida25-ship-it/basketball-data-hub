"""Onda 1 do site FDH (ops/site_campos.py; Eduardo 12/12): edição, disp/revisao, cobertura, escada da casa, roteiro."""
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import site_campos as SCP  # noqa: E402
import site_contrato as SC  # noqa: E402

T0 = int(datetime(2026, 12, 13, 0, 0, tzinfo=timezone.utc).timestamp())   # 21h00 de Brasília em 12/12


def _it(bk, player, metric, side, line, odds, ok=True, ts="2026-12-12T22:50:00Z"):
    return dict(bookmaker=bk, player_name=player, metric=metric, line=f"{side} {line}", odds=odds, is_available=ok, source_ts=ts)


RAW = dict(fetched_at_utc="2026-12-12T23:00:00+00:00", calls=[dict(path="events", http=200), dict(path="events/E1/odds/snapshot", http=200),
                                                               dict(path="events/E3/odds/snapshot", http=500)],
           events=[dict(event_id="E1", start_time=T0, bookmakers=dict(betano="x", bet365="y")),
                   dict(event_id="E2", start_time=T0 + 3 * 3600, bookmakers=dict(betano="x")),
                   dict(event_id="E3", start_time=T0 + 4 * 3600, bookmakers=dict(betano="x"))],
           snapshots={"E1": dict(items=[
               _it("betano", "Cam Spencer", "player points", "over", 16.5, 1.88), _it("betano", "Cam Spencer", "player points", "under", 16.5, 1.82),
               _it("betano", "Cam Spencer", "player points", "over", 14.5, 1.55), _it("bet365", "Cam Spencer", "player points", "over", 14.5, 1.60),
               _it("bet365", "Cam Spencer", "player points", "under", 14.5, 9.0),          # bet365 nunca vale no Under
               _it("betano", "Cam Spencer", "player rebounds", "over", 3.5, 1.7, ok=False),
               _it("betano", "Zach Edey", "player points", "over", 10.5, 1.9, ts="2026-12-12T20:00:00Z")])})


def _D():
    pk = lambda n, m, s, L, mn=30, t="MEM": dict(n=n, t=t, m=m, side=s, line=L, prob=60, mn=mn)   # noqa: E731
    return {"meta": {"date": "12/12/2026", "data_jogo": "2026-12-12"}, "file": "x",
            "games": [{"id": "mil-mem", "away": "MIL", "home": "MEM", "tip": "21h00",
                       "head": {"godds": "Odds do jogo (consenso das casas, SportsGameOdds, 20h23): Vencedor: MIL 3,10 · MEM 1,38 · "
                                         "Handicap: MEM -10,5 · Total de pontos: 226,5 — só informação",
                                "ctx": ["No saldo por 100 posses da temporada, MEM leva vantagem de 13,4 pontos — diferença grande.",
                                        "Ritmo esperado de 97,8 posses por equipe (faixa 80% 91,9–103,4), abaixo da média da liga (99,4)."]},
                       "picks": [pk("Cam Spencer", "pts", "Over", 14.5), pk("Cam Spencer", "pts", "Under", 14.5), pk("Cam Spencer", "pts", "Over", 12.5),
                                 pk("Cam Spencer", "reb", "Over", 3.5), pk("Cam Spencer", "ast", "Over", 4.5), pk("Zach Edey", "pts", "Over", 10.5, 26),
                                 pk("Ja Morant", "pts", "Over", 20.5, 33)]},
                      {"id": "den-uta", "away": "DEN", "home": "UTA", "tip": "00h00", "head": {}, "picks": [pk("Fulano", "pts", "Over", 9.5, 20, "UTA")]},
                      {"id": "atl-por", "away": "ATL", "home": "POR", "tip": "01h00", "head": {}, "picks": [pk("Beltrano", "pts", "Over", 9.5, 20, "POR")]}],
            "search": [dict(n="Cam Spencer", t="MEM", g="MIL @ MEM", mn=30, s="available", s0="available"),
                       dict(n="Zach Edey", t="MEM", g="MIL @ MEM", mn=26, s="questionable", s0="available"),
                       dict(n="Ja Morant", t="MEM", g="MIL @ MEM", mn=33, s="available", s0="available"),
                       dict(n="Jaren Jackson Jr.", t="MEM", g="MIL @ MEM", mn=31, s="out", s0="available")]}


def _esc(status="Expected"):
    ps = [dict(playerName="Cam Spencer", position="G", rosterStatus="Active", lineupStatus=status),
          dict(playerName="Zach Edey", position="C", rosterStatus="Active", lineupStatus=status),
          dict(playerName="Ja Morant", position="", rosterStatus="Active", lineupStatus=status)]
    return dict(ok=True, coletado_utc="2026-12-12T22:30:00+00:00", dados=dict(games=[dict(homeTeam=dict(teamAbbreviation="MEM", players=ps))]))


def _dia(tmp_path, raw=RAW, esc=None):
    d = tmp_path / "2026-12-12"
    d.mkdir()
    st = "20261212T223000Z"
    if raw is not None:
        (d / f"BDH_2026-12-12_T60_ODDSBR_RAW_{st}.json.gz").write_bytes(gzip.compress(json.dumps(raw).encode()))
    (d / f"BDH_2026-12-12_T60_ESCALACAO_20261212T223100Z.json").write_text(json.dumps(esc or _esc()))
    pd.DataFrame([dict(boletim_et="2026-12-12 17:30", gerado_utc="2026-12-12T22:31:00+00:00")]).to_csv(
        d / "BDH_2026-12-12_T60_DISPONIBILIDADE_20261212T223100Z.csv", index=False)
    return d, f"BDH_2026-12-12_T60_ENXUTO_{st}.html"


def test_edicao_nomes_estaveis():
    for mode, ed in (("PRELIMINAR", "manha"), ("T60", "t60"), ("T30", "t30"), ("T15", "t15"), ("POSESC", "posesc"),
                     ("PREVIA", "previa_d1"), ("RADAR", "radar_d2")):
        D = {"meta": {}}
        SC.normalizar(D, None, f"BDH_2026-12-12_{mode}_ENXUTO_20261212T223000Z.html")
        assert D["meta"]["edicao"] == ed and D["meta"]["experimental"] == (ed == "t15")


def test_cobertura_e_escada(tmp_path):
    d, nome = _dia(tmp_path)
    D = _D()
    SCP.aplicar(D, nome, day_dir=d)
    P = D["games"][0]["picks"]
    assert [p["cobertura"] for p in P] == ["ok", "sem_correspondencia", "sem_correspondencia", "suspenso", "jogador_sem_linha",
                                           "expirada", "jogador_sem_linha"]
    assert D["games"][1]["picks"][0]["cobertura"] == "coleta_pendente"     # evento existe, jogo não consultado
    assert D["games"][2]["picks"][0]["cobertura"] == "falha_fornecedor"    # snapshot do jogo deu erro
    esc = {r["linha"]: r for r in P[0]["escada_casa"]}
    assert esc[14.5]["over"] == 1.60 and esc[14.5]["casa_over"] == "bet365" and esc[14.5]["under"] is None
    assert esc[16.5]["under"] == 1.82 and P[0]["linha_principal"] == 16.5 and P[0]["coleta_utc"] == RAW["fetched_at_utc"]


def test_sem_coleta_e_falha_de_eventos(tmp_path):
    d, nome = _dia(tmp_path, raw=None)
    D = _D()
    SCP.aplicar(D, nome, day_dir=d)
    assert {p["cobertura"] for g in D["games"] for p in g["picks"]} == {"coleta_pendente"}
    raw = dict(RAW, calls=[dict(path="events", http=503)], events=[], snapshots={})
    D2 = _D()
    d2 = tmp_path / "b"
    d2.mkdir()
    (d2 / "BDH_2026-12-12_T60_ODDSBR_RAW_20261212T223000Z.json.gz").write_bytes(gzip.compress(json.dumps(raw).encode()))
    SCP.aplicar(D2, nome, day_dir=d2)
    assert {p["cobertura"] for g in D2["games"] for p in g["picks"]} == {"falha_fornecedor"}
    raw = dict(RAW, events=[], snapshots={}, calls=[dict(path="events", http=200)])
    (d2 / "BDH_2026-12-12_T60_ODDSBR_RAW_20261212T223000Z.json.gz").write_bytes(gzip.compress(json.dumps(raw).encode()))
    D3 = _D()
    SCP.aplicar(D3, nome, day_dir=d2)
    assert {p["cobertura"] for g in D3["games"] for p in g["picks"]} == {"nao_aberto"}


def test_disp_e_revisao(tmp_path):
    d, nome = _dia(tmp_path)
    D = _D()
    SCP.aplicar(D, nome, day_dir=d)
    sp = D["games"][0]["picks"][0]
    assert sp["disp"]["titular_previsto"] is True and sp["disp"]["titular_confirmado"] is None
    assert sp["disp"]["boletim_et"] == "2026-12-12 17:30" and sp["disp"]["restricao_min"] is None and sp["disp"]["chance_jogar"] is None
    # colega importante (31 min) fora, novo desde a manhã → revisão
    assert "Jaren Jackson Jr.: out (novo desde a manhã)" in sp["revisao"]["motivo"] and sp["revisao"]["desde"] == "2026-12-12T22:30:00+00:00"
    edey = D["games"][0]["picks"][5]
    assert edey["revisao"]["motivo"].startswith("jogador em dúvida")
    morant = D["games"][0]["picks"][6]
    assert morant["disp"]["titular_previsto"] is False and "fora do quinteto esperado" in morant["revisao"]["motivo"]
    assert {x["n"]: "disp" in x for x in D["search"]} == {"Cam Spencer": True, "Zach Edey": True, "Ja Morant": True, "Jaren Jackson Jr.": True}
    D2 = _D()
    D2["search"][3]["s0"] = "out"                                     # já estava fora de manhã: o motor sabia
    D2["search"][1]["s0"] = "questionable"
    d2 = tmp_path / "c"
    d2.mkdir()
    (d2 / "BDH_2026-12-12_T60_ESCALACAO_20261212T223100Z.json").write_text(json.dumps(_esc("Confirmed")))
    SCP.aplicar(D2, nome, day_dir=d2)
    sp2 = D2["games"][0]["picks"][0]
    assert sp2["revisao"] is None and sp2["disp"]["titular_confirmado"] is True and sp2["disp"]["boletim_et"] is None


def test_roteiro(tmp_path):
    D = _D()
    t = pd.DataFrame([dict(team_id=1610612763, game_date="2026-12-11"), dict(team_id=1610612749, game_date="2026-12-09")])
    SCP.aplicar(D, "BDH_2026-12-12_T60_ENXUTO_20261212T223000Z.html", teams=t)
    r = D["games"][0]["head"]["roteiro"]
    assert (r["spread"], r["favorito"], r["total"], r["coleta_odds"]) == (10.5, "MEM", 226.5, "20h23")
    assert (r["saldo100"], r["lider_saldo"], r["ritmo"], r["ritmo_faixa80"]) == (13.4, "MEM", 97.8, [91.9, 103.4])
    assert r["risco_blowout"] == "alto" and r["b2b"] == {"MIL": False, "MEM": True} and r["descanso_dias"] == {"MIL": 2, "MEM": 0}
    P = D["games"][0]["picks"]
    assert P[0]["depende_jogo_disputado"] is True and P[1]["depende_jogo_disputado"] is False   # Under não depende
    assert P[5]["depende_jogo_disputado"] is False                                               # 26 min: não é titular cheio
    assert D["games"][1]["head"]["roteiro"]["risco_blowout"] is None
