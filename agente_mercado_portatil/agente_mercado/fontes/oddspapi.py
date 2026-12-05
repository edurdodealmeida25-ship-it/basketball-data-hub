"""OddsPapi v4 (https://oddspapi.io). Chave: variável ODDSPAPI_KEY (parâmetro de URL apiKey; o cabeçalho é recusado).
Limites do plano grátis: 250 consultas/mês, até 3 casas por chamada de /odds, /fixtures sem torneio só em janela de 2 dias.
Custo por captura: 1 (fixtures) + 1 por jogo; o catálogo de mercados (1 consulta) fica em cache.
Testado em 04/12/2026: NBA (sportId 11, torneio 'nba') e NFL (sportId 14, torneio 'nfl'); Pinnacle = 'pinnacle',
Betfair Exchange = 'betfair-ex'. Spread: handicap do catálogo é do participante 1 (mandante). Período 'result' = com prorrogação.
"""
import datetime as dt
import json
import os
import time

from . import http

NOME = "oddspapi"
BASE = "https://api.oddspapi.io/v4"


def _get(caminho, params):
    k = http.chave("ODDSPAPI_KEY") or "dummy"
    return http.get(f"{BASE}/{caminho}", {**params, "apiKey": k})


def catalogo(sport_id, cache_dir, consumo):
    p = os.path.join(cache_dir, f"oddspapi_markets_{sport_id}.json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    d, _, st = _get("markets", {"sportId": sport_id})
    consumo["chamadas"] += 1
    consumo["status"].append(st)
    if st != 200 or not isinstance(d, list):
        raise SystemExit(f"OddsPapi /markets falhou ({st}): {d}")
    cat = catalogo_de_lista(d)
    os.makedirs(cache_dir, exist_ok=True)
    json.dump(cat, open(p, "w", encoding="utf-8"))
    return cat


def catalogo_de_lista(d):
    """Resposta crua de /markets -> {marketId: {tipo, periodo, handicap, prop, saidas}}"""
    return {str(x["marketId"]): {"tipo": x["marketType"], "periodo": x.get("period"), "handicap": x.get("handicap"),
                                 "prop": x.get("playerProp"), "saidas": {str(o["outcomeId"]): o["outcomeName"] for o in x["outcomes"]}}
            for x in d}


def converter(fixture_odds, fixture, cat, esporte, periodo="result", props_inv=None, capturado=None):
    props_inv = props_inv or {}
    man, vis = fixture.get("participant1Name"), fixture.get("participant2Name")
    out = []
    for casa, b in (fixture_odds.get("bookmakerOdds") or {}).items():
        if b.get("suspended") or b.get("bookmakerIsActive") is False:
            continue
        for mid, m in (b.get("markets") or {}).items():
            c = cat.get(str(mid))
            if not c or c["periodo"] != periodo or m.get("marketActive") is False:
                continue
            tp, h = c["tipo"], c["handicap"]
            if tp == "moneyline":
                merc = "moneyline"
            elif tp == "spreads":
                merc = "spread"
            elif tp == "totals":
                merc = "total"
            elif tp == "teamtotals-team1":
                merc = "team_total_home"
            elif tp == "teamtotals-team2":
                merc = "team_total_away"
            elif tp.startswith("playertotals-"):
                merc = f"prop:{props_inv.get(tp, tp[13:])}"
            else:
                continue
            for oid, o in (m.get("outcomes") or {}).items():
                nome = c["saidas"].get(str(oid), "")
                for pl in (o.get("players") or {}).values():
                    if pl.get("active") is False or not pl.get("price"):
                        continue
                    if merc in ("moneyline", "spread"):
                        sel = {"1": "home", "2": "away", "X": "draw"}.get(nome)
                        ln = None if merc == "moneyline" else (h if sel == "home" else -h)
                    else:
                        sel = {"over": "over", "under": "under"}.get(nome.lower())
                        ln = h
                    if not sel:
                        continue
                    out.append({"fonte": NOME, "casa": casa, "evento_id": fixture.get("fixtureId"), "esporte": esporte, "mandante": man,
                                "visitante": vis, "inicio_utc": fixture.get("startTime"), "mercado": merc,
                                "jogador": pl.get("playerName") if merc.startswith("prop:") else None, "selecao": sel,
                                "linha": ln, "odd": float(pl["price"]), "linha_principal_casa": pl.get("mainLine"),
                                "atualizado_casa_utc": pl.get("changedAt"), "capturado_em_utc": capturado})
    return out


def capturar(ec, opcoes):
    cfg = ec["oddspapi"]
    agora = opcoes["agora"]
    casas = (opcoes.get("casas") or ec.get("casas_ref", {}).get(NOME) or ["pinnacle", "betfair-ex"])[:3]
    consumo = {"fonte": NOME, "chamadas": 0, "status": []}
    cat = catalogo(cfg["sportId"], opcoes.get("cache_dir", "."), consumo)
    ate = opcoes.get("inicio_ate") or agora + dt.timedelta(hours=36)
    d, _, st = _get("fixtures", {"sportId": cfg["sportId"], "from": agora.strftime("%Y-%m-%d"),
                                 "to": min(ate, agora + dt.timedelta(days=2)).strftime("%Y-%m-%d")})
    consumo["chamadas"] += 1
    consumo["status"].append(st)
    if st != 200 or not isinstance(d, list):
        consumo["erro"] = d
        return [], consumo
    fx = [f for f in d if f.get("tournamentSlug") == cfg["tournament_slug"] and f.get("hasOdds")]
    from ..nucleo import t
    fx = [f for f in fx if t(f.get("startTime")) and agora <= t(f["startTime"]) <= ate]
    if opcoes.get("so_eventos"):
        fx = [f for f in fx if f["fixtureId"] in opcoes["so_eventos"] or opcoes["filtro_evento"](f)]
    props_inv = {v.get(NOME): k for k, v in (ec.get("props") or {}).items() if v.get(NOME)}
    cap = agora.strftime("%Y-%m-%dT%H:%M:%SZ")
    out = []
    for f in fx:
        time.sleep(1.1)       # rate limit de ~1 s por endpoint
        o, _, st = _get("odds", {"fixtureId": f["fixtureId"], "bookmakers": ",".join(casas)})
        consumo["chamadas"] += 1
        consumo["status"].append(st)
        if st == 200 and isinstance(o, dict):
            out += converter(o, f, cat, opcoes["esporte"], cfg.get("periodo", "result"), props_inv, cap)
    return out, consumo
