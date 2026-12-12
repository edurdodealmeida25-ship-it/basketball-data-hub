"""Contrato da página ENXUTO com o site FDH (ops/site_contrato.py; auditoria do site, 12/12). Casos da edição de 12/12 07h34."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mercado_agente as MA  # noqa: E402
import site_contrato as SC  # noqa: E402
from ui import lean  # noqa: E402


def _pk(n, m, side, line, prob, origem="motor", ln=None, odd="1,58"):
    return dict(n=n, m=m, side=side, line=line, prob=prob, odd=odd, origem=origem, ln=ln or [])


def _leg(player, metric, side, line, odd_min, chance):
    return dict(player=player, metric=metric, side=side, line=line, odd_min=odd_min, chance=chance, odd=1.65)


def _b(n, m, s, l, dec, om, orig="selecao", u=None, mot=None, multi=None):
    return dict(n=n, m=m, s=s, l=l, dec=dec, u=u, om=om, orig=orig, mot=mot, multi=multi)


def _caso():
    D = {"meta": {"date": "12/12/2026", "kind": "Manhã · prévia"}, "file": "x",
         "games": [{"id": "mil-mem", "picks": [
             _pk("Cam Spencer", "pts", "Over", 12.5, 63, ln=[[12.5, 63.5, 1.58, True], [13.5, 57.3, 1.75, False]]),
             _pk("Zach Edey", "pts", "Under", 10.5, 69.5, origem="leitura", odd="1,94"),
             _pk("Taylor Hendricks", "fg3m", "Under", 1.5, 67.0, origem="leitura")]}],
         "search": [],
         "multi": {"multis": [
             {"id": "D", "nome": "Dupla", "odd": 2.73, "odd_min": 1.94, "ev_bdh": 0.41,
              "legs": [_leg("James Harden", "ast", "Under", 7.5, 1.38, 0.725), _leg("Jalen Suggs", "reb", "Over", 3.5, 1.41, 0.711)]},
             {"id": "X", "nome": "Dupla boa", "odd": 2.5, "odd_min": 2.0,
              "legs": [_leg("Cam Spencer", "pts", "Over", 12.5, 1.58, 0.635), _leg("Zach Edey", "pts", "Under", 10.5, 1.44, 0.695)]}]}}
    B = {"apostas": [
        _b("James Harden", "ast", "under", 7.5, "cortada", 1.62, "multipla", mot="mercado contra", multi="D"),
        _b("Jalen Suggs", "reb", "over", 3.5, "cortada", 1.62, "multipla", mot="mercado contra", multi="D"),
        _b("Zach Edey", "pts", "under", 10.5, "aprovada", 1.76, "multipla", u=2.0, multi="T"),
        _b("Cam Spencer", "pts", "over", 12.5, "condicional", 1.84, u=0.5),
        _b("Cam Spencer", "pts", "over", 13.5, "cortada", 1.93, mot="limite do jogo"),
        _b("Fulano", "reb", "over", 4.5, "condicional", 1.9, u=0.5)]}
    return D, B


def test_camada_pelo_modo_do_arquivo():
    assert SC.camada_do_arquivo("BDH_2026-12-12_PRELIMINAR_ENXUTO_20261212T103437Z.html") == "previa"
    for m in ("T60", "T30", "T15", "POSESC"):
        assert SC.camada_do_arquivo(f"BDH_2026-12-12_{m}_ENXUTO_20261212T223000Z.html") == "decisao"
    assert SC.camada_do_arquivo("BDH_2026-12-14_RADAR_ENXUTO_x.html") == "radar"
    assert SC.camada_do_arquivo("BDH_2026-12-13_PREVIA_ENXUTO_x.html") == "previa"
    assert lean.camada_do_arquivo("BDH_2026-12-12_PRELIMINAR_INTERFACE_20261212T103437Z.html") == "previa"
    D, B = _caso()
    SC.normalizar(D, B, "BDH_2026-12-12_PRELIMINAR_ENXUTO_20261212T103437Z.html")
    assert D["meta"]["camada"] == "previa" and D["meta"]["data_jogo"] == "2026-12-12"
    D2 = {"meta": {}, "games": []}
    SC.normalizar(D2, None, "sem_padrao.html")
    assert D2["meta"]["camada"] == "decisao"   # nunca sai sem camada


def test_prob_decimal_odd_justa_e_odd_min_unica():
    D, B = _caso()
    SC.normalizar(D, B, "BDH_2026-12-12_T60_ENXUTO_x.html")
    sp, edey, th = D["games"][0]["picks"]
    assert sp["prob"] == 63.5 and sp["odd_justa"] == 1.58           # 1 ÷ 0,635 = 1,575 → 1,58; sem falso "abaixo da mínima"
    assert (sp["odd_min"], sp["odd_min_fonte"]) == (1.84, "banca")   # uma única odd mínima: a da banca
    assert (th["odd_min"], th["odd_min_fonte"]) == (th["odd_justa"], "motor")
    assert edey["odd_justa"] == 1.44


def test_multipla_com_perna_cortada_e_retirada():
    D, B = _caso()
    r = SC.normalizar(D, B, "BDH_2026-12-12_PRELIMINAR_ENXUTO_x.html")
    U = D["multi"]
    assert [m["id"] for m in U["multis"]] == ["X"] and U["multis"][0]["status"] == "valida"
    d = U["multis_retiradas"][0]
    assert d["id"] == "D" and d["status"] == "retirada" and "James Harden" in d["motivo_status"] and "mercado contra" in d["motivo_status"]
    h = d["legs"][0]
    assert (h["odd_justa"], h["odd_min"], h["dec_banca"]) == (1.38, 1.62, "cortada")
    assert d["odd_justa"] == 1.94 and r["retiradas"] == ["D"]


def test_origem_da_decisao_e_aposta_correspondente():
    D, B = _caso()
    r = SC.normalizar(D, B, "BDH_2026-12-12_T60_ENXUTO_x.html")
    bb = {(b["n"], b["l"]): b for b in B["apostas"]}
    assert (bb[("Zach Edey", 10.5)]["origem_decisao"], bb[("Zach Edey", 10.5)]["pick"]) == ("multipla", "leitura")
    assert (bb[("Cam Spencer", 12.5)]["origem_decisao"], bb[("Cam Spencer", 12.5)]["pick"]) == ("motor", "linha")
    assert bb[("Cam Spencer", 13.5)]["pick"] == "vizinha"
    assert bb[("James Harden", 7.5)]["origem_decisao"] == "multipla" and bb[("James Harden", 7.5)]["pick"] is None
    edey = D["games"][0]["picks"][1]
    assert (edey["origem"], edey["origem_decisao"], edey["dec_banca"], edey["u_banca"]) == ("leitura", "multipla", "aprovada", 2.0)
    assert r["avisos"] == ["banca condicional sem aposta do motor: Fulano mais de 4,5 rebotes"]


def test_idempotente_e_pagina(tmp_path):
    D, B = _caso()
    html = ("<script type='application/json' id='bdh-banca'>" + json.dumps(B) + "</script><script>const D = "
            + json.dumps(D) + ";</script>")
    f = tmp_path / "BDH_2026-12-12_PRELIMINAR_ENXUTO_20261212T103437Z.html"
    f.write_text(html, encoding="utf-8")
    SC.aplicar_pagina(f)
    a = f.read_text(encoding="utf-8")
    SC.aplicar_pagina(f)
    b = f.read_text(encoding="utf-8")
    assert a == b
    D2, _, _ = SC.read_D(b)
    assert D2["meta"]["camada"] == "previa" and D2["multi"]["multis_retiradas"][0]["legs"][0]["odd_justa"] == 1.38
    assert SC.ler_banca(b)["apostas"][2]["origem_decisao"] == "multipla"


def test_sem_banca_nao_retira_multipla():
    D, _ = _caso()
    SC.normalizar(D, None, "BDH_2026-12-12_T15_ENXUTO_x.html")
    assert [m["status"] for m in D["multi"]["multis"]] == ["sem_banca", "sem_banca"] and D["multi"]["multis_retiradas"] == []


def test_perna_na_dupla_e_na_tripla_entra_nas_duas():
    """Bug de 12/12: Harden e Suggs estavam na dupla e na tripla, mas a banca só via a tripla com a perna do Edey."""
    ap = [dict(id="h", origem="multipla", multi_id="D", multi_ids=["D", "T"], odd=1.66),
          dict(id="s", origem="multipla", multi_id="D", multi_ids=["D", "T"], odd=1.64),
          dict(id="e", origem="multipla", multi_id="T", multi_ids=["T"], odd=1.94),
          dict(id="old", origem="multipla", multi_id="Q", odd=2.0)]   # registro antigo, sem multi_ids
    M = {m["id"]: m["pernas"] for m in MA.multiplas(ap)}
    assert M == {"D": ["h", "s"], "T": ["h", "s", "e"], "Q": ["old"]}


def _it(chave, jogador, linha, odd=None, chance=0.66, melhor=False, origem="selecao", selo="neutro", cm=0.55):
    a = dict(id=chave, jogo="NYK@MIA", mandante="MIA", visitante="NYK", inicio_utc="2026-12-13T03:30:00Z", jogador=jogador,
             jogador_bdh=jogador, mercado="prop:pontos", selecao="under", linha=linha, chance_modelo=chance, odd=odd,
             estimada=odd is None, melhor=melhor, origem=origem)
    return dict(chave=chave, aposta=a, evento={"evento_id": "E"}, mercado_leitura={"chance_mercado": cm, "selo": selo})


def test_uma_linha_por_tese_na_banca():
    from agente_mercado import banca as B
    C = dict(B.config(), BANCA_U=100.0)
    L = {"itens": [_it("m155", "Davion Mitchell", 15.5), _it("m165", "Davion Mitchell", 16.5, melhor=True),
                   _it("g85", "Rudy Gobert", 8.5, odd=1.95), _it("g95", "Rudy Gobert", 9.5, odd=2.1)]}
    for it in L["itens"][2:]:
        it["aposta"].update(jogador_bdh="Rudy Gobert", jogo="MIN@PHX")
        it["evento"] = {"evento_id": "F"}
    R = {x["chave"]: x for x in B.selecionar(L, [], C)["apostas"]}
    assert R["m165"]["decisao"] == "condicional" and R["m165"]["stake_u"] == 0.5        # empate: fica a melhor linha do motor
    assert (R["m155"]["decisao"], R["m155"]["motivo"], R["m155"]["stake_u"], R["m155"]["correlacionada_com"]) == \
        ("cortada", "exposição correlacionada", None, "m165")
    vivos = [k for k in ("g85", "g95") if R[k]["decisao"] == "aprovada"]
    assert len(vivos) == 1 and R[{"g85": "g95", "g95": "g85"}[vivos[0]]]["motivo"] == "exposição correlacionada"
    C2 = dict(C, UMA_LINHA_POR_TESE=False)
    R2 = {x["chave"]: x for x in B.selecionar(L, [], C2)["apostas"]}
    assert R2["m155"]["decisao"] == "condicional"


def test_perna_correlacionada_nao_retira_multipla():
    D, B = _caso()
    B["apostas"][0].update(dec="cortada", mot="exposição correlacionada")
    B["apostas"][1].update(dec="aprovada", mot=None)
    SC.normalizar(D, B, "BDH_2026-12-12_T60_ENXUTO_x.html")
    assert [m["id"] for m in D["multi"]["multis"]] == ["D", "X"]
