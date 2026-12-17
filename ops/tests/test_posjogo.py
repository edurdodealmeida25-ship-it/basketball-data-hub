"""Onda 3 do site FDH: edição pós-jogo (ops/posjogo.py; Eduardo 12/12 19:32Z) e promovidos a titular (ops/site_promovidos.py)."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import posjogo as PJ  # noqa: E402
import site_contrato as SC  # noqa: E402
import site_promovidos as SP  # noqa: E402

MEM, MIL = 1610612763, 1610612749
DAY = "2026-12-12"


def _row(pid, nome, d, mins, pts=10, fga=10, fta=2, fg3a=4, fg3m=1, reb=5, ast=3, pf=2, team=MEM, gid="g"):
    return dict(game_id=gid, game_date=d, team_id=team, player_id=pid, player_name=nome, minutes_numeric=mins, pts=pts, fga=fga, fgm=fga // 2,
                fta=fta, ftm=fta, fg3a=fg3a, fg3m=fg3m, reb=reb, ast=ast, pf=pf, season_label="2026-27")


JOG = {1: "A", 2: "B", 3: "C", 4: "D", 5: "E", 6: "F", 7: "G", 8: "H", 9: "I"}


def _base():
    """10 jogos de temporada iguais: 30 min, 20 pts (16 FGA, 4 FTA), 8 reb, 5 ast, 2 de 6 em 3."""
    rows = [_row(pid, n, f"2026-11-{10 + i:02d}", 30, pts=20, fga=16, fta=4, fg3a=6, fg3m=2, reb=8, ast=5, gid=f"g{i}")
            for i in range(10) for pid, n in JOG.items()]
    return rows


def _day(rows, blow=False):
    D = [_row(1, "A", DAY, 12, pts=8, fga=6, fta=1),                       # lesao: saiu cedo
         _row(2, "B", DAY, 20, pts=10, pf=6),                               # faltas
         _row(3, "C", DAY, 30, pts=10, fga=7, fta=1),                       # volume
         _row(4, "D", DAY, 30, pts=12, fga=16, fta=4),                      # eficiencia
         _row(5, "E", DAY, 22, pts=14, fga=12, fta=3),                      # minutos a menos; H (30 min, disponível) não jogou
         _row(6, "F", DAY, 30, pts=19, fga=16, fta=4),                      # variacao_natural
         _row(7, "G", DAY, 31, pts=25, fga=16, fta=4),                      # ganhou
         _row(9, "I", DAY, 30)]                                             # H não jogou → anulada
    return pd.DataFrame(rows + D)


def _teams(margem):
    rows = []
    for i in range(10):
        rows += [dict(game_id=f"g{i}", game_date=f"2026-11-{10 + i:02d}", team_id=MEM, pts=110, season_label="2026-27"),
                 dict(game_id=f"g{i}", game_date=f"2026-11-{10 + i:02d}", team_id=MIL, pts=105, season_label="2026-27")]
    rows += [dict(game_id="g", game_date=DAY, team_id=MEM, pts=100 + margem, season_label="2026-27"),
             dict(game_id="g", game_date=DAY, team_id=MIL, pts=100, season_label="2026-27")]
    return pd.DataFrame(rows)


def _pk(n, line=19.5, side="Over", m="pts", mn=30):
    return dict(n=n, t="MEM", m=m, side=side, line=line, odd="1,80", v3=20.0, mn=mn, dec_banca="aprovada")


def _D():
    search = [dict(n=n, t="MEM", g="MIL @ MEM", mn=30, s="available", m={k: {"v3": v} for k, v in dict(pts=20, reb=8, ast=5, fg3m=2).items()})
              for n in JOG.values()]
    picks = [_pk(n) for n in "ABCDEFGH"]
    return {"meta": {"kind": "T-60", "gen": "20h00", "edicao": "t60", "camada": "decisao"}, "file": "x",
            "games": [{"id": "mil-mem", "away": "MIL", "home": "MEM", "picks": picks, "started": True}], "search": search}


def _page(path, D):
    path.write_text("<html><script>const D = " + json.dumps(D) + ";</script></html>", encoding="utf-8")


def test_origem_erro_regra_fixa(tmp_path):
    D = _D()
    linhas = PJ.construir(D, _day(_base()), _teams(5), DAY)
    po = {pk["n"]: pk["posjogo"] for pk in D["games"][0]["picks"]}
    assert {k: v["origem_erro"] for k, v in po.items()} == dict(A="lesao", B="faltas", C="volume", D="eficiencia", E="desfalque_inesperado", F="variacao_natural",
                                                                G=None, H=None)
    assert po["G"]["resultado"] == "ganhou" and po["H"]["resultado"] == "anulada" and po["H"]["realizado"] is None
    assert po["A"]["previsto"] == dict(min=30, fga=16.0, pts=20.0, reb=8.0, ast=5.0, fg3m=2.0)
    assert po["B"]["realizado"]["pf"] == 6 and po["A"]["valor"] == 8.0
    assert D["games"][0]["placar"] == dict(away=100, home=105, margem=5)
    assert len(linhas) == 8 and {x["dec_banca"] for x in linhas} == {"aprovada"}


def test_blowout_desfalque_e_under():
    D = _D()
    p = _day(_base())
    PJ.construir(D, p, _teams(25), DAY)
    po = {pk["n"]: pk["posjogo"] for pk in D["games"][0]["picks"]}
    assert po["E"]["origem_erro"] == "blowout" and po["A"]["origem_erro"] == "blowout"    # margem 25: saiu cedo pelo placar
    D = _D()
    p = pd.concat([p, pd.DataFrame([_row(8, "H", DAY, 30)])])                               # com todos os colegas em quadra: erro de minutos
    PJ.construir(D, p, _teams(5), DAY)
    assert D["games"][0]["picks"][4]["posjogo"]["origem_erro"] == "minutos"
    D = _D()
    D["search"][7]["s"] = "out"                                                               # H já estava fora antes: não é inesperado
    PJ.construir(D, _day(_base()), _teams(5), DAY)
    assert D["games"][0]["picks"][4]["posjogo"]["origem_erro"] == "minutos"
    D = _D()
    D["games"][0]["picks"] = [_pk("G", line=21.5, side="Under")]                            # Under perdido: 25 pts com o mesmo volume
    PJ.construir(D, _day(_base()), _teams(5), DAY)
    assert D["games"][0]["picks"][0]["posjogo"]["origem_erro"] == "eficiencia"


def test_funcao_pelo_quinteto():
    pk = _pk("E")
    o, _ = PJ.origem(pk, dict(min=30), dict(min=22, pf=1, pts=14), None, 5, [], True, False)
    assert o == "funcao"
    o, _ = PJ.origem(pk, dict(min=30), dict(min=29, pf=1, pts=14), None, 5, [], False, True)
    assert o == "funcao"


def test_pagina_posjogo(tmp_path):
    _page(tmp_path / f"BDH_{DAY}_T60_ENXUTO_20261212T230000Z.html", _D())
    _page(tmp_path / f"BDH_{DAY}_POSESC_ENXUTO_20261213T000000Z.html", dict(_D(), file="posesc"))
    _page(tmp_path / f"BDH_{DAY}_PREVIA_ENXUTO_20261213T020000Z.html", dict(_D(), file="previa"))
    assert PJ.pagina_base(tmp_path, DAY).name == f"BDH_{DAY}_T60_ENXUTO_20261212T230000Z.html"
    led = tmp_path / "led.csv"
    now = datetime(2026, 12, 13, 10, 40, tzinfo=timezone.utc)
    out, linhas = PJ.gerar(tmp_path, DAY, _day(_base()), _teams(5), ledger=led, now=now)
    assert out.name == f"BDH_{DAY}_POSJOGO_ENXUTO_20261213T104000Z.html"
    D, _, _ = SC.read_D(out.read_text(encoding="utf-8"))
    assert D["meta"]["edicao"] == "posjogo" and D["meta"]["camada"] == "auditoria" and D["meta"]["posjogo"]["base"].endswith("T230000Z.html")
    assert D["meta"]["posjogo"]["resultados"] == {"perdeu": 6, "ganhou": 1, "anulada": 1}
    PJ.gerar(tmp_path, DAY, _day(_base()), _teams(5), ledger=led, now=now)
    assert len(pd.read_csv(led)) == 8                                                        # uma vez por rodada
    # a pós-jogo nunca é a edição anterior nem a base de outra edição
    import site_onda2 as O2
    assert O2.edicao_anterior(tmp_path, DAY, "20261213T235900Z")["file"] == "posesc"
    assert PJ.pagina_base(tmp_path, DAY).name.startswith(f"BDH_{DAY}_T60_") and SC.CAMADA_MODO["POSJOGO"] == "auditoria"


def test_promovidos(tmp_path):
    sh = pd.DataFrame([dict(game_id="g", team_id=MEM, player_id=5, st=1.0, st_rec=0.2, lineup_status="Confirmed", v3_min=24.0, e1_min=29.5,
                            base_pts=12.0, e1_pts=14.6, base_reb=4.0, e1_reb=4.9, base_ast=2.0, e1_ast=2.4, base_fg3m=1.0, e1_fg3m=1.2),
                       dict(game_id="g", team_id=MEM, player_id=6, st=1.0, st_rec=0.9, lineup_status="Confirmed", v3_min=32.0, e1_min=32.0,
                            base_pts=18.0, e1_pts=18.0, base_reb=4.0, e1_reb=4.0, base_ast=2.0, e1_ast=2.0, base_fg3m=1.0, e1_fg3m=1.0)])
    sh.to_csv(tmp_path / f"BDH_{DAY}_T30_SOMBRAE1_20261212T233000Z.csv", index=False)
    rows = _base()
    p = pd.DataFrame(rows)
    D = _D()
    D["games"][0]["started"] = False
    r = SP.aplicar(D, tmp_path, DAY, "20261212T232500Z", players=p, records=tmp_path)
    L = D["games"][0]["promovidos"]
    assert r["promovidos"] == 1 and len(L) == 1 and L[0]["jogador"] == "E" and L[0]["experimental"] is True
    assert L[0]["projecao"] == dict(pts=12.0, reb=4.0, ast=2.0, fg3m=1.0) and L[0]["projecao_e1"]["pts"] == 14.6
    assert L[0]["min_v3"] == 24.0 and L[0]["min_e1"] == 29.5 and L[0]["titular_recente"] == 20
    assert L[0]["jogos_titular"] is None and set(L[0]["volume"]) == {"fga", "ast", "reb"}            # sem cache de titulares
    assert D["meta"]["promovidos"]["experimental"] is True
    D2 = _D()
    D2["games"][0]["started"] = False
    SP.aplicar(D2, tmp_path, DAY, "20261212T220000Z", players=p, records=tmp_path)                # antes da sombra: null
    assert D2["games"][0]["promovidos"] is None


def test_promovidos_historico():
    rows = []
    for i in range(10):
        rows.append(_row(5, "E", f"2026-11-{10 + i:02d}", 32 if i < 3 else 20, fga=15 if i < 3 else 9, ast=4, reb=6, gid=f"g{i}"))
    p = pd.DataFrame(rows)
    S = pd.DataFrame([dict(game_date=f"2026-11-{10 + i:02d}", team_id=MEM, player_id=5, starter=i < 3) for i in range(10)])
    H = SP.historico(p, S, DAY)[5]
    assert H["jogos_titular"] == 3 and H["min_titular"] == 32.0 and H["min_reserva"] == 20.0
    assert H["volume"]["fga"] == dict(reserva=9.0, titular=15.0)


def test_ids_texto_e_titular_desconhecido(tmp_path):
    day = "2026-12-16"
    cache = tmp_path / "ops" / "e1_tit"
    cache.mkdir(parents=True)
    jogos = [dict(game_date=day, team_id=str(MEM), player_id=str(i),
                  minutes_numeric=18, fga=i, fgm=1, fta=2, ftm=2, reb=1)
             for i in (1, 2, 3)]
    pd.DataFrame([dict(date=day, game_id="g", team_id=MEM, athlete=str(i),
                       starter=i == 1, fga=i, fgm=1, fta=2, ftm=2, reb=1)
                  for i in (1, 2)]).to_csv(cache / (day+".csv"), index=False)
    assert PJ.titulares_reais(tmp_path, day, pd.DataFrame(jogos)) == {1: True, 2: False}
    assert PJ.titulares_reais(tmp_path, day, pd.DataFrame(jogos+jogos)) is None


def test_final_separada_da_temporada():
    import recuperar_auditorias as ra
    p = pd.DataFrame({"game_date": pd.to_datetime(["2026-12-12"])})
    q = ra.incluir_final(p).dropna(subset=["player_id"])
    assert len(p) == 1 and len(q) == q.player_id.nunique() == 22
    assert q.groupby("team_id").pts.sum().to_dict() == {1610612738: 94, 1610612759: 84}
