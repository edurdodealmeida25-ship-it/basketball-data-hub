"""Testes com dados reais capturados em 04/12/2026 (The Odds API e OddsPapi, NBA) e uma captura de fechamento simulada.
Rodar da pasta do pacote:  python -m unittest discover -s testes -v"""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)

from agente_mercado import banca as B          # noqa: E402
from agente_mercado import nucleo as N          # noqa: E402
from agente_mercado.fontes import oddspapi, the_odds_api   # noqa: E402

EX = os.path.join(RAIZ, "exemplos")
CFG = N.carregar_config(os.path.join(RAIZ, "config", "esportes.json"))
EC = N.cfg_esporte(CFG, "nba")
TOA = json.load(open(os.path.join(EX, "the_odds_api_nba_amostra_2026-12-04.json")))
OP = json.load(open(os.path.join(EX, "oddspapi_nba_amostra_2026-12-04.json")))


def cot_abertura():
    return the_odds_api.converter(TOA, "nba", capturado="2026-12-04T14:15:00Z")


def cot_fechamento():
    """Fechamento simulado 30 min antes de Hawks × 76ers: total sobe para 230.5 e Hawks viram favoritos."""
    ev = copy.deepcopy(TOA)
    for e in ev:
        for bk in e["bookmakers"]:
            for mk in bk["markets"]:
                for oc in mk["outcomes"]:
                    if e["home_team"] != "Atlanta Hawks":
                        continue
                    if mk["key"] == "totals":
                        oc["point"] = 230.5
                    if mk["key"] == "h2h":
                        oc["price"] = 1.80 if oc["name"] == "Atlanta Hawks" else 2.10
    return the_odds_api.converter(ev, "nba", capturado="2026-12-04T23:40:00Z")


APOSTAS = [
    {"id": "a1", "mandante": "Hawks", "visitante": "76ers", "inicio_utc": "2026-12-05T00:00:00Z", "mercado": "total", "selecao": "mais",
     "linha": 227.5, "odd": 1.95, "casa": "draftkings", "registrado_em_utc": "2026-12-04T14:20:00Z", "chance_modelo": 0.56},
    {"id": "a2", "mandante": "Atlanta Hawks", "visitante": "Philadelphia 76ers", "inicio_utc": "2026-12-05T00:10:00Z",
     "mercado": "moneyline", "selecao": "Atlanta Hawks", "odd": 2.02, "casa": "draftkings", "registrado_em_utc": "2026-12-04T14:20:00Z",
     "chance_modelo": 0.53},
    {"id": "a3", "mandante": "Atlanta Hawks", "visitante": "Philadelphia 76ers", "inicio_utc": "2026-12-05T00:10:00Z",
     "mercado": "spread", "selecao": "away", "linha": -1.5, "odd": 1.91, "casa": "draftkings", "registrado_em_utc": "2026-12-04T14:20:00Z",
     "chance_modelo": 0.50},
]


class TestFontes(unittest.TestCase):
    def test_the_odds_api_converte(self):
        cs = cot_abertura()
        self.assertTrue(any(c["casa"] == "pinnacle" and c["mercado"] == "total" and c["linha"] == 227.5 for c in cs))
        self.assertFalse(any(c["mercado"].endswith("_lay") for c in cs))
        sp = [c for c in cs if c["casa"] == "pinnacle" and c["mercado"] == "spread" and c["evento_id"] == TOA[0]["id"]]
        self.assertEqual({(c["selecao"], c["linha"]) for c in sp}, {("home", 1.5), ("away", -1.5)})

    def test_oddspapi_converte_igual(self):
        cat = oddspapi.catalogo_de_lista(OP["catalogo"])
        cs = oddspapi.converter(OP["odds"], OP["fixture"], cat, "nba", props_inv={"playertotals-points": "pontos"})
        sp = {(c["selecao"], c["linha"]) for c in cs if c["casa"] == "pinnacle" and c["mercado"] == "spread"}
        self.assertIn(("home", 1.5), sp)          # mesmo sinal da The Odds API: Hawks +1.5
        self.assertIn(("away", -1.5), sp)
        pr = [c for c in cs if c["mercado"] == "prop:pontos"]
        self.assertTrue(pr and all(c["jogador"] for c in pr))
        self.assertTrue(any(N.norm_nome(c["jogador"]) == "joel embiid" for c in pr))


class TestMercado(unittest.TestCase):
    def test_sem_margem(self):
        p = N.sem_margem({"over": 1.98, "under": 1.91})
        self.assertAlmostEqual(p["over"] + p["under"], 1.0)
        self.assertAlmostEqual(p["over"], (1 / 1.98) / (1 / 1.98 + 1 / 1.91))
        self.assertIsNone(N.sem_margem({"home": 1.01, "away": 1.01}))

    def test_leitura_usa_pinnacle_e_acha_evento_por_apelido(self):
        R = N.leitura(APOSTAS, cot_abertura(), EC)
        l = R["itens"][0]["mercado_leitura"]
        self.assertEqual(l["fonte_chance"], "pinnacle")
        self.assertAlmostEqual(l["chance_mercado"], round((1 / 1.98) / (1 / 1.98 + 1 / 1.91), 3))
        self.assertEqual(R["itens"][0]["evento"]["mandante"], "Atlanta Hawks")
        self.assertEqual(R["itens"][1]["mercado_leitura"]["selecao"], "home")

    def test_movimento_e_clv(self):
        cs = cot_abertura() + cot_fechamento()
        R = N.leitura(APOSTAS, cs, EC)
        l1 = R["itens"][0]["mercado_leitura"]
        self.assertEqual(l1["linha_principal_agora"], 230.5)
        self.assertEqual(l1["movimento"], "a favor")         # total subiu depois do nosso over 227.5
        self.assertEqual(R["itens"][1]["mercado_leitura"]["movimento"], "a favor")   # Hawks viraram favoritos
        C = N.clv(APOSTAS, cs, EC)
        a1, a2, a3 = C["apostas"]
        self.assertEqual(a1["situacao"], "linha mudou")
        self.assertEqual(a1["clv_pontos"], 3.0)
        self.assertEqual(a2["situacao"], "ok")
        self.assertGreater(a2["clv"], 0.05)
        self.assertEqual(a3["situacao"], "ok")
        self.assertIsNotNone(a3["clv"])

    def test_clv_aproximado_so_com_config(self):
        cs = cot_abertura() + cot_fechamento()
        ec = dict(EC, prob_por_ponto={"total": 0.025})
        a1 = N.clv(APOSTAS[:1], cs, ec)["apostas"][0]
        self.assertIn("clv_aprox", a1)

    def test_sem_captura_depois_da_entrada(self):
        ap = [dict(APOSTAS[1], registrado_em_utc="2026-12-04T23:50:00Z")]
        a = N.clv(ap, cot_abertura() + cot_fechamento(), EC)["apostas"][0]
        self.assertEqual(a["situacao"], "sem captura depois da entrada")

    def test_registro_encadeado(self):
        d = tempfile.mkdtemp()
        try:
            C = N.clv(APOSTAS, cot_abertura() + cot_fechamento(), EC)
            p = os.path.join(d, "reg.jsonl")
            self.assertEqual(N.registrar(p, C, "2026-12-04"), 3)
            self.assertEqual(N.registrar(p, C, "2026-12-04"), 0)
            xs = N.ler_json_ou_jsonl(p)
            self.assertEqual(xs[1]["integridade"]["hash_linha_anterior"], xs[0]["integridade"]["hash_registro"])
        finally:
            shutil.rmtree(d)

    def test_salvar_e_carregar_capturas(self):
        d = tempfile.mkdtemp()
        try:
            N.salvar_captura(cot_abertura(), d, "nba", N.t("2026-12-04T14:15:00Z"), meta={"fonte": "teste"})
            self.assertEqual(len(N.carregar_capturas(d, "nba")), len(cot_abertura()))
        finally:
            shutil.rmtree(d)


class TestBanca(unittest.TestCase):
    def test_selecao_limites_e_mesmo_jogo(self):
        L = N.leitura(APOSTAS + [{"id": "e1", "mandante": "Pistons", "visitante": "Celtics", "inicio_utc": "2026-12-06T00:40:00Z",
                                  "mercado": "total", "selecao": "under", "linha": 230.5, "chance_modelo": 0.58}], cot_abertura(), EC)
        R = B.selecionar(L, [{"id": "m1", "pernas": ["a1", "a2"], "odd_combinada": 3.9}], B.config(os.path.join(RAIZ, "config", "banca.json")))
        dec = {x["chave"]: x for x in R["apostas"]}
        self.assertEqual(dec["e1"]["decisao"], "condicional")          # sem odd = linha estimada
        self.assertLessEqual(sum(1 for x in R["apostas"] if x["jogo"] == dec["a1"]["jogo"] and x["decisao"] == "aprovada"), 2)
        self.assertEqual(R["multiplas"][0]["decisao"], "cortada")
        for x in R["apostas"]:
            if x["decisao"] == "aprovada":
                self.assertGreaterEqual(x["valor"], 0.02)

    def test_avaliar(self):
        L = N.leitura(APOSTAS, cot_abertura(), EC)
        R = B.selecionar(L)
        A = B.avaliar(R, {"a1": "ganhou", "a2": "perdeu", "a3": "devolvida"})
        self.assertEqual(A["sem_filtro_1u"]["n"], 3)
        self.assertAlmostEqual(A["sem_filtro_1u"]["lucro_u"], 0.95 - 1, places=2)


if __name__ == "__main__":
    unittest.main()
