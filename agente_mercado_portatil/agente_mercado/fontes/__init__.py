"""Fontes de odds plugáveis. Cada fonte é um módulo com:

    NOME = "minha_fonte"
    def capturar(esporte_cfg: dict, opcoes: dict) -> (list[cotacao normalizada], dict de consumo)

A cotação normalizada está descrita em agente_mercado/nucleo.py. Para usar a API que o seu projeto já tem, copie
fontes/modelo_fonte.py, preencha a conversão e registre o módulo em FONTES abaixo (ou use a fonte "arquivo", que lê
cotações já normalizadas de um JSON/JSONL).
"""
from . import arquivo, oddspapi, sportsgameodds, the_odds_api

FONTES = {m.NOME: m for m in (the_odds_api, oddspapi, sportsgameodds, arquivo)}


def obter(nome):
    if nome not in FONTES:
        raise SystemExit(f"fonte desconhecida: {nome}. Disponíveis: {', '.join(FONTES)}")
    return FONTES[nome]
