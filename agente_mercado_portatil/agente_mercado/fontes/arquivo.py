"""Fonte 'arquivo': lê cotações JÁ NORMALIZADAS de um JSON/JSONL (opcoes['arquivo']). Use quando o seu projeto já busca as odds
por conta própria: converta para o formato normalizado (ver nucleo.py) e o agente faz o resto."""
from .. import nucleo

NOME = "arquivo"


def capturar(ec, opcoes):
    cs = nucleo.ler_json_ou_jsonl(opcoes.get("arquivo"))
    cap = opcoes["agora"].strftime("%Y-%m-%dT%H:%M:%SZ")
    for c in cs:
        c.setdefault("fonte", NOME)
        c.setdefault("esporte", opcoes["esporte"])
        if not c.get("capturado_em_utc"):
            c["capturado_em_utc"] = cap
    return cs, {"fonte": NOME, "chamadas": 0, "cotacoes": len(cs)}
