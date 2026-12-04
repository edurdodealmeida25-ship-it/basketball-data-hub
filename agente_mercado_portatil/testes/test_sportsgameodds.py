"""Adaptador da SportsGameOdds (fonte do BDH) com uma amostra real da coleta das 07h33 de 04/12/2026 (1 jogo, mercados reduzidos).
Rodar da pasta do pacote:  python -m unittest discover -s testes -v"""
import json
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)

from agente_mercado import nucleo as N          # noqa: E402
from agente_mercado.fontes import obter, sportsgameodds as SG   # noqa: E402

ARQ = os.path.join(RAIZ, "exemplos", "sportsgameodds_nba_amostra_2026-12-04.json")
EC = N.cfg_esporte(N.carregar_config(os.path.join(RAIZ, "config", "esportes.json")), "nba")


class TestSportsGameOdds(unittest.TestCase):
    def setUp(self):
        ev, self.q = SG.ler_arquivo(ARQ)
        self.cs = SG.converter(ev, "nba", EC, self.q)

    def test_registrada_e_arquivo_sem_custo(self):
        self.assertIs(obter("sportsgameodds"), SG)
        cs, consumo = SG.capturar(EC, {"esporte": "nba", "arquivo": ARQ, "agora": N.agora()})
        self.assertEqual((consumo["chamadas"], consumo["objetos"]), (0, 0))
        self.assertEqual({c["capturado_em_utc"] for c in cs}, {"2026-12-04T10:33:18Z"})

    def test_mercados_e_linhas(self):
        ms = {c["mercado"] for c in self.cs}
        self.assertTrue({"moneyline", "spread", "total", "team_total_home", "team_total_away", "prop:assistencias"} <= ms)
        sp = [c for c in self.cs if c["mercado"] == "spread" and c["casa"] == "draftkings"]
        self.assertEqual({(c["selecao"], c["linha"]) for c in sp}, {("home", 1.5), ("away", -1.5)})   # linha do ponto de vista do lado
        self.assertEqual(self.cs[0]["mandante"], "Atlanta Hawks")

    def test_ignora_indisponivel(self):
        ast = [c for c in self.cs if c["mercado"] == "prop:assistencias" and c["jogador"] == "Jalen Johnson"]
        self.assertNotIn("betmgm", {c["casa"] for c in ast})      # available=false na amostra
        self.assertIn(("fanduel", 6.5), {(c["casa"], c["linha"]) for c in ast})

    def test_leitura_por_consenso(self):
        ap = {"id": "t", "mandante": "Hawks", "visitante": "76ers", "inicio_utc": "2026-12-05T00:00:00Z", "mercado": "total",
              "selecao": "over", "linha": 227.5, "odd": 1.95, "casa": "fanduel", "registrado_em_utc": "2026-12-04T10:33:18Z"}
        L = N.leitura([ap], self.cs, EC)["itens"][0]["mercado_leitura"]
        self.assertTrue(L["fonte_chance"].startswith("consenso de"))      # sem Pinnacle/Betfair no plano gratuito
        self.assertAlmostEqual(L["chance_mercado"], 0.5, delta=0.05)
        self.assertEqual(SG.americana_para_decimal("-110"), 1.9091)


if __name__ == "__main__":
    unittest.main()
