"""The Odds API v4 (https://the-odds-api.com). Chave: variável THE_ODDS_API_KEY (ou ODDS_API_KEY).
Custo (créditos): 1 por mercado × região na chamada do esporte (com bookmakers=, até 10 casas contam como 1 região);
props de jogador são por evento (1 crédito por mercado × região, por jogo). Pinnacle e Betfair ficam na região eu.
Testado em 04/12/2026 com basketball_nba (h2h, spreads, totals; pinnacle, betfair_ex_eu, draftkings): 3 créditos.
"""
import datetime as dt

from . import http

NOME = "the_odds_api"
BASE = "https://api.the-odds-api.com/v4"
MERC = {"h2h": "moneyline", "spreads": "spread", "totals": "total"}


def _auth():
    k = http.chave("THE_ODDS_API_KEY", "ODDS_API_KEY")
    modo = (http.chave("THE_ODDS_API_AUTH") or ("query" if k else "header")).lower()
    return k or "dummy", modo


def _get(url, params):
    k, modo = _auth()
    for m in (modo, "header" if modo == "query" else "query"):        # 401: tenta o outro jeito uma vez
        p, h = dict(params), {}
        if m == "query":
            p["apiKey"] = k
        else:
            h["x-api-key"] = k
        d, hd, st = http.get(url, p, h)
        if st != 401:
            return d, hd, st
    return d, hd, st


def _mercado(key, props_inv):
    if key.endswith("_lay"):
        return None
    if key in MERC:
        return MERC[key]
    if key == "team_totals":
        return "team_total"
    if key in props_inv:
        return f"prop:{props_inv[key]}"
    if key.startswith("player_"):
        return f"prop:{key[7:]}"
    return None


def converter(eventos, esporte, props_inv=None, capturado=None):
    """Resposta da The Odds API (lista de eventos) -> cotações normalizadas."""
    props_inv = props_inv or {}
    out = []
    for ev in eventos if isinstance(eventos, list) else [eventos]:
        man, vis = ev.get("home_team"), ev.get("away_team")
        for bk in ev.get("bookmakers", []):
            for mk in bk.get("markets", []):
                m = _mercado(mk.get("key", ""), props_inv)
                if not m:
                    continue
                for oc in mk.get("outcomes", []):
                    nome, desc, ln = oc.get("name"), oc.get("description"), oc.get("point")
                    jog, mm = None, m
                    if m in ("moneyline", "spread"):
                        sel = "home" if nome == man else ("away" if nome == vis else ("draw" if str(nome).lower() == "draw" else None))
                    else:
                        sel = {"over": "over", "under": "under"}.get(str(nome).lower())
                        if m == "team_total":
                            mm = "team_total_home" if desc == man else ("team_total_away" if desc == vis else None)
                        elif m.startswith("prop:"):
                            jog = desc
                    if not sel or not mm or not oc.get("price"):
                        continue
                    out.append({"fonte": NOME, "casa": bk.get("key"), "evento_id": ev.get("id"), "esporte": esporte, "mandante": man,
                                "visitante": vis, "inicio_utc": ev.get("commence_time"), "mercado": mm, "jogador": jog, "selecao": sel,
                                "linha": ln, "odd": float(oc["price"]), "atualizado_casa_utc": mk.get("last_update") or bk.get("last_update"),
                                "capturado_em_utc": capturado})
    return out


def capturar(ec, opcoes):
    """opcoes: esporte, casas (lista), eventos_props (ids de evento para pedir props), props (chaves de mercado), inicio_ate (datetime)."""
    cfg = ec["the_odds_api"]
    casas = opcoes.get("casas") or ec.get("casas_ref", {}).get(NOME)
    agora = opcoes["agora"]
    params = {"markets": ",".join(opcoes.get("mercados") or cfg["mercados"]), "oddsFormat": "decimal", "dateFormat": "iso",
              "bookmakers": ",".join(casas) if casas else None, "regions": None if casas else "us,eu"}
    if opcoes.get("inicio_ate"):
        params["commenceTimeFrom"] = agora.strftime("%Y-%m-%dT%H:%M:%SZ")
        params["commenceTimeTo"] = opcoes["inicio_ate"].strftime("%Y-%m-%dT%H:%M:%SZ")
    d, hd, st = _get(f"{BASE}/sports/{cfg['sport']}/odds", params)
    consumo = {"fonte": NOME, "chamadas": 1, "status": [st], "creditos": _int(hd, "x-requests-last"),
               "restantes": _int(hd, "x-requests-remaining")}
    if st != 200:
        consumo["erro"] = d
        return [], consumo
    props_inv = {v.get(NOME): k for k, v in (ec.get("props") or {}).items() if v.get(NOME)}
    cap = agora.strftime("%Y-%m-%dT%H:%M:%SZ")
    out = converter(d, opcoes["esporte"], props_inv, cap)
    props = opcoes.get("props") or []
    ids = opcoes.get("eventos_props") or (opcoes["eventos_props_fn"](out) if opcoes.get("eventos_props_fn") else [])
    for eid in ids:
        if not props:
            break
        p2 = {"markets": ",".join(props), "oddsFormat": "decimal", "bookmakers": params["bookmakers"], "regions": params["regions"]}
        d2, hd2, st2 = _get(f"{BASE}/sports/{cfg['sport']}/events/{eid}/odds", p2)
        consumo["chamadas"] += 1
        consumo["status"].append(st2)
        consumo["creditos"] = (consumo["creditos"] or 0) + (_int(hd2, "x-requests-last") or 0)
        consumo["restantes"] = _int(hd2, "x-requests-remaining") or consumo["restantes"]
        if st2 == 200:
            out += converter(d2, opcoes["esporte"], props_inv, cap)
    return out, consumo


def _int(h, k):
    for kk, v in (h or {}).items():
        if kk.lower() == k:
            try:
                return int(float(v))
            except ValueError:
                return None
    return None
