"""Onda 2 do site FDH (ops/site_onda2.py; Eduardo 12/12 19:32Z): mudanca, fatores_mercado, correlacoes, alerta_retorno."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import site_onda2 as O2  # noqa: E402

MEM = 1610612763


def _x(n, mn, pts, s="available", t="MEM"):
    return dict(n=n, t=t, g="MIL @ MEM", mn=mn, s=s, m={"pts": {"v3": pts}, "reb": {"v3": 5.0}, "ast": {"v3": 3.0}, "fg3m": {"v3": 1.0}})


def _pk(n, m, side, line, odd="1,80", v3=15.0, mn=30, t="MEM", fora=None):
    return dict(n=n, t=t, m=m, side=side, line=line, odd=odd, v3=v3, mn=mn, redist={"fora": [{"jogador": f} for f in (fora or [])]})


def _D(search, picks, kind="T-60 · análise completa", gen="20h00"):
    return {"meta": {"kind": kind, "gen": gen}, "games": [{"id": "mil-mem", "away": "MIL", "home": "MEM", "picks": picks}], "search": search}


def test_mudanca_motivos():
    prev = _D([_x("A", 30, 15.0), _x("B", 32, 20.0), _x("C", 20, 8.0), _x("E", 25, 10.0)],
              [_pk("C", "pts", "Over", 7.5), _pk("E", "pts", "Over", 9.5, odd="1,80")], kind="Manhã · prévia", gen="07h30")
    cur = _D([_x("A", 33, 17.0), _x("B", 0, 0.0, s="out"), _x("C", 20, 8.0), _x("E", 25, 10.0)],
             [_pk("C", "pts", "Over", 8.5), _pk("E", "pts", "Over", 9.5, odd="1,80")])
    O2.aplicar_mudanca(cur, prev, "T60")
    A, B, C, E = cur["search"]
    assert A["mudanca"]["motivo"] == "desfalque_companheiro" and "B: available → out" in A["mudanca"]["detalhe"]
    assert A["mudanca"]["de_min"] == 30 and A["mudanca"]["para_min"] == 33 and A["mudanca"]["mercados"] == {"pts": {"de": 15.0, "para": 17.0}}
    assert B["mudanca"]["motivo"] == "status" and A["mudanca"]["de_edicao"] == "Manhã · prévia · 07h30"
    assert "mudanca" not in C and "mudanca" not in E
    pc, pe = cur["games"][0]["picks"]
    assert pc["mudanca"]["motivo"] == "mercado" and (pc["mudanca"]["de_linha"], pc["mudanca"]["para_linha"]) == (7.5, 8.5)
    assert "mudanca" not in pe
    cur2 = _D([_x("A", 31, 15.5)], [])
    O2.aplicar_mudanca(cur2, _D([_x("A", 30, 15.0)], []), "POSESC")
    assert cur2["search"][0]["mudanca"]["motivo"] == "escalacao"
    cur3 = _D([_x("A", 31, 15.5)], [])
    O2.aplicar_mudanca(cur3, _D([_x("A", 30, 15.0)], []), "T30")
    assert cur3["search"][0]["mudanca"]["motivo"] == "base"


def test_edicao_anterior(tmp_path):
    def pg(nome, kind):
        (tmp_path / nome).write_text("<script>const D = " + json.dumps(_D([], [], kind=kind)) + ";</script>", encoding="utf-8")
    pg("BDH_2026-12-12_PRELIMINAR_ENXUTO_20261212T103000Z.html", "Manhã")
    pg("BDH_2026-12-12_PREVIA_ENXUTO_20261212T110000Z.html", "Prévia")
    pg("BDH_2026-12-12_T60_ENXUTO_20261212T220000Z.html", "T-60")
    assert O2.edicao_anterior(tmp_path, "2026-12-12", "20261212T220000Z")["meta"]["kind"] == "Manhã"
    assert O2.edicao_anterior(tmp_path, "2026-12-12", "20261212T090000Z") is None


def _base():
    """Time MEM, 10 jogos: B (colega, 30 min) faltou nos jogos 6–9 (4 dos últimos 5) e A fez mais pontos sem ele."""
    rows, trows = [], []
    for i in range(10):
        gid, d = f"g{i}", f"2026-11-{10 + i:02d}"
        b_joga = i not in (5, 6, 7, 8)
        rows.append(dict(game_id=gid, game_date=d, team_id=MEM, player_id=1, player_name="A", minutes_numeric=32, pts=24 if not b_joga else 15,
                         reb=6, oreb=1, dreb=5, ast=4, fgm=8, fga=16, fg3m=2, fg3a=5, ftm=4, fta=5, tov=2, season_label="2026-27"))
        if b_joga:
            rows.append(dict(game_id=gid, game_date=d, team_id=MEM, player_id=2, player_name="B", minutes_numeric=30, pts=20, reb=4, oreb=0,
                             dreb=4, ast=5, fgm=7, fga=15, fg3m=1, fg3a=4, ftm=5, fta=6, tov=3, season_label="2026-27"))
        trows.append(dict(game_id=gid, game_date=d, team_id=MEM, reb=44, fga=88, fgm=40, season_label="2026-27"))
    return pd.DataFrame(rows), pd.DataFrame(trows)


def test_fatores_e_retorno():
    p, t = _base()
    D = _D([_x("A", 32, 18.0), _x("B", 30, 20.0, s="available")], [_pk("A", "pts", "Over", 17.5, v3=18.0, mn=32),
                                                                     _pk("A", "reb", "Over", 5.5), _pk("A", "ast", "Over", 3.5)])
    O2.aplicar_fatores(D, p, t, "2026-12-12")
    F = D["games"][0]["picks"][0]["fatores_mercado"]
    assert F["minutos"] == dict(temporada=32.0, recente=32.0, projetado=32, tipo="observado")
    assert F["fga"]["temporada"] == 16.0 and F["ts"]["tipo"] == "derivado" and F["uso"]["tipo"] == "proxy" and F["n_jogos"] == 10
    R = D["games"][0]["picks"][1]["fatores_mercado"]
    assert R["parcela_time"]["temporada"] == round(100 * 6 / 44, 1) and R["oportunidades"]["temporada"] == 48.0
    assert D["games"][0]["picks"][2]["fatores_mercado"]["aproveitamento_colegas"]["tipo"] == "proxy"
    O2.aplicar_retorno(D, p, "2026-12-12")
    al = D["games"][0]["picks"][0]["alerta_retorno"]
    assert al == [dict(quem="B", jogos_sem=4, jogos_com=6, faltou_ultimos=4, prod_sem=24.0, prod_com=15.0, metrica="pts", experimental=True)]
    D["search"][1]["s"] = "out"                                  # B segue fora: não há retorno
    O2.aplicar_retorno(D, p, "2026-12-12")
    assert "alerta_retorno" not in D["games"][0]["picks"][0]


def test_correlacoes_so_marcam():
    a = _pk("A", "ast", "Over", 5.5, fora=["Z"])
    b = _pk("B", "pts", "Over", 20.5, fora=["Z"])
    c = _pk("C", "reb", "Over", 6.5)
    d = _pk("D", "reb", "Under", 8.5)
    e = _pk("E", "pts", "Over", 10.5, t="MIL")
    D = _D([], [a, b, c, d, e])
    D["games"][0]["combinadas"] = [dict(pernas=[dict(jogador="C", mk="reb", lado="Over", linha=6.5), dict(jogador="E", mk="pts", lado="Over", linha=10.5)],
                                        chance_conjunta=0.30, chance_independente=0.36, lift_encolhido=0.83, n_juntos=40)]
    D["multi"] = {"multis": [{"id": "D", "chance": 0.4, "legs": [dict(game="A@B"), dict(game="C@D")]}]}
    O2.aplicar_correlacoes(D)
    tipos = lambda p: [x["tipo"] for x in p["correlacoes"]]   # noqa: E731
    assert tipos(a) == ["mesmo_desfalque"] and tipos(c) == ["reb_mesma_rotacao", "frequencia_conjunta"]
    assert c["correlacoes"][1]["conjunta"] == 0.30 and tipos(e) == ["frequencia_conjunta"]
    m = D["multi"]["multis"][0]
    assert m["correlacao"] == "nenhuma relevante" and m["chance"] == 0.4 and m["chance_ajustada_correlacao"] is None
