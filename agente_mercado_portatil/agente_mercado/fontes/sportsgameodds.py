"""SportsGameOdds v2 (https://sportsgameodds.com), a fonte de odds do BDH. Chave: variável SPORTSGAMEODDS_API_KEY (cabeçalho x-api-key).

Dois modos:
  - arquivo (padrão no BDH, 0 objetos): --arquivo <JSON gravado pelo BDH> (BDH_*_ODDSMANHA_*.json ou BDH_*_ODDS_RAW_*.json, com a
    resposta da API e fetched_at_utc). O BDH já faz essas coletas às 07h30, no T-60 e no T-30; o agente só converte, sem gastar nada.
  - ao vivo: sem --arquivo, faz UMA requisição GET /v2/events/?leagueID=NBA&oddsAvailable=true (janela opcional). Custo no plano
    gratuito (Amateur): 1 requisição e 1 objeto por jogo devolvido (2.500 objetos por mês, 10 requisições por minuto).

Casas: o plano gratuito traz só casas americanas (DraftKings, FanDuel, BetMGM, Caesars, ESPN BET, Bovada, Unibet, PointsBet,
William Hill). Não há Pinnacle nem Betfair Exchange, então a chance justa sai do consenso das casas sem margem (média), e isso
fica escrito em cada leitura ("consenso de N casas").

Mapeamento (oddID da SGO = {statID}-{entidade}-{período}-{tipo}-{lado}):
  points-home-game-ml-home / -away        -> moneyline home/away
  points-home-game-sp-home / away-...-away -> spread (linha do ponto de vista do lado, como a SGO já informa)
  points-all-game-ou-over / under          -> total
  points-home-game-ou-over / under         -> team_total_home (idem away)
  {stat}-{playerID}-game-ou-over / under   -> prop:<tipo> (tipo pelo config 'props'[tipo]['sportsgameodds'])
Linhas e odds por casa vêm de byBookmaker (odds americanas, convertidas para decimal). Cotação com available=false ou parada há mais de 24 h é ignorada.
"""
import datetime as dt
import json

from . import http

NOME = "sportsgameodds"
API = "https://api.sportsgameodds.com/v2/events/"
NBA_PADRAO = {"points": "pontos", "rebounds": "rebotes", "assists": "assistencias", "threePointersMade": "cestas_de_3",
              "points+rebounds+assists": "pts_reb_ast", "points+rebounds": "pts_reb", "points+assists": "pts_ast",
              "rebounds+assists": "reb_ast", "steals": "roubos", "blocks": "tocos"}


def americana_para_decimal(a):
    try:
        a = float(str(a).replace("+", ""))
    except (TypeError, ValueError):
        return None
    if a == 0:
        return None
    return round(1 + (a / 100 if a > 0 else 100 / -a), 4)


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _iso(s):
    if not s:
        return None
    s = str(s).replace("Z", "+00:00")
    try:
        x = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    x = x if x.tzinfo else x.replace(tzinfo=dt.timezone.utc)
    return x.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _velho(upd, capturado, horas=24):
    """Preço parado há mais de 24 h antes da coleta (a SGO às vezes devolve cotação antiga como disponível)."""
    a, b = dt.datetime.fromisoformat(upd.replace("Z", "+00:00")), dt.datetime.fromisoformat(capturado.replace("Z", "+00:00"))
    return (b - a).total_seconds() > horas * 3600


def _nome_time(t):
    n = (t or {}).get("names") or {}
    return n.get("long") or n.get("medium") or n.get("short") or (t or {}).get("teamID")


def _stats_props(ec):
    """statID da SGO -> tipo de prop do config (props[tipo]['sportsgameodds']); sem config, o padrão da NBA."""
    m = {}
    for tipo, d in (ec.get("props") or {}).items():
        s = (d or {}).get("sportsgameodds")
        if s:
            m[s] = tipo
    return m or dict(NBA_PADRAO)


def converter(eventos, esporte, ec=None, capturado=None, casas=None):
    """Lista de eventos da SGO -> cotações normalizadas (uma por casa × mercado × linha × seleção)."""
    stats = _stats_props(ec or {})
    casas = set(casas) if casas else None
    out = []
    for ev in eventos or []:
        st = (ev.get("status") or {})
        ini = _iso(st.get("startsAt"))
        teams = ev.get("teams") or {}
        man, vis = _nome_time(teams.get("home")), _nome_time(teams.get("away"))
        pl = ev.get("players") or {}
        base = {"fonte": NOME, "evento_id": ev.get("eventID"), "esporte": esporte, "mandante": man, "visitante": vis, "inicio_utc": ini}
        if capturado:
            base["capturado_em_utc"] = capturado
        for o in (ev.get("odds") or {}).values():
            if o.get("periodID") != "game" or o.get("cancelled"):
                continue
            ent, bt, lado, stat = o.get("statEntityID"), o.get("betTypeID"), o.get("sideID"), o.get("statID")
            jogador, mercado, sel, campo = None, None, None, None
            if ent in ("home", "away") and stat == "points" and bt == "ml" and lado == ent:
                mercado, sel = "moneyline", ent
            elif ent in ("home", "away") and stat == "points" and bt == "sp" and lado == ent:
                mercado, sel, campo = "spread", ent, "spread"
            elif ent == "all" and stat == "points" and bt == "ou" and lado in ("over", "under"):
                mercado, sel, campo = "total", lado, "overUnder"
            elif ent in ("home", "away") and stat == "points" and bt == "ou" and lado in ("over", "under"):
                mercado, sel, campo = f"team_total_{ent}", lado, "overUnder"
            elif ent in pl and bt == "ou" and lado in ("over", "under") and stat in stats:
                p = pl[ent]
                jogador = p.get("name") or f"{p.get('firstName', '')} {p.get('lastName', '')}".strip()
                mercado, sel, campo = f"prop:{stats[stat]}", lado, "overUnder"
            if not mercado:
                continue
            for casa, b in (o.get("byBookmaker") or {}).items():
                if casas and casa not in casas:
                    continue
                if b.get("available") is False:
                    continue
                upd = _iso(b.get("lastUpdatedAt"))
                if capturado and upd and _velho(upd, capturado):
                    continue
                odd = americana_para_decimal(b.get("odds"))
                ln = _num(b.get(campo)) if campo else None
                if odd is None or (campo and ln is None):
                    continue
                out.append({**base, "casa": casa, "mercado": mercado, "jogador": jogador, "selecao": sel, "linha": ln, "odd": odd,
                            "atualizado_casa_utc": _iso(b.get("lastUpdatedAt"))})
    return out


def ler_arquivo(caminho):
    """JSON gravado pelo BDH: {'fetched_at_utc': ..., 'data': [eventos]} (ou a resposta crua da API)."""
    with open(caminho, encoding="utf-8") as f:
        d = json.load(f)
    if isinstance(d, list):
        return d, None
    return d.get("data") or [], _iso(d.get("fetched_at_utc"))


def capturar(ec, opcoes):
    esporte = opcoes["esporte"]
    casas = opcoes.get("casas")
    if opcoes.get("arquivo"):
        eventos, quando = ler_arquivo(opcoes["arquivo"])
        quando = quando or opcoes["agora"].strftime("%Y-%m-%dT%H:%M:%SZ")
        cs = converter(eventos, esporte, ec, quando, casas)
        return cs, {"fonte": NOME, "modo": "arquivo", "chamadas": 0, "objetos": 0, "eventos": len(eventos), "capturado_em_utc": quando}
    k = http.chave("SPORTSGAMEODDS_API_KEY")
    if not k:
        raise SystemExit("SPORTSGAMEODDS_API_KEY ausente (ou use --arquivo com uma coleta já gravada)")
    sg = ec.get("sportsgameodds") or {}
    ag = opcoes["agora"]
    params = {"leagueID": sg.get("leagueID", "NBA"), "oddsAvailable": "true", "limit": str(sg.get("limite", 20)),
              "startsAfter": ag.strftime("%Y-%m-%dT%H:%M:%SZ")}
    if opcoes.get("inicio_ate"):
        params["startsBefore"] = opcoes["inicio_ate"].strftime("%Y-%m-%dT%H:%M:%SZ")
    d, _, status = http.get(API, params, {"x-api-key": k})
    eventos = d.get("data") or [] if isinstance(d, dict) else []
    quando = ag.strftime("%Y-%m-%dT%H:%M:%SZ")
    cs = converter(eventos, esporte, ec, quando, casas)
    return cs, {"fonte": NOME, "modo": "ao vivo", "http": status, "chamadas": 1, "objetos": max(1, len(eventos)) if status == 200 else 0,
                "eventos": len(eventos)}
