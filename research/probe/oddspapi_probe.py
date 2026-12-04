"""Sonda da OddsPapi (plano gratuito): a Pinnacle tem props da NBA e histórico? Pedido do Eduardo (04/12/2026, sombra M6).

Só leitura e só diagnóstico: não muda motor, seleções, sombras nem registros. Roda no GitHub Actions (o proxy da sessão bloqueia
oddspapi.io) com a chave no segredo ODDSPAPI_API_KEY. Teto de requisições por execução: MAX_REQ (o plano gratuito tem cota pequena;
o histórico, segundo a documentação, não consome cota, mas contamos tudo do mesmo jeito).

Saída: oddspapi_probe.json (resumo + amostras curtas) e um resumo no log.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone

BASE = os.environ.get("ODDSPAPI_BASE", "https://v5.oddspapi.io/en")
KEY = os.environ.get("ODDSPAPI_API_KEY", "")
MAX_REQ = int(os.environ.get("ODDSPAPI_MAX_REQ", "30"))
REFS = ["pinnacle", "fanduel", "draftkings"]
# rodadas de 30/11 a 04/12 (datas de Nova York): jogos que já acabaram, com coletas da SGO gravadas para comparar depois
T0 = int(datetime(2026, 11, 30, 15, tzinfo=timezone.utc).timestamp())
T1 = int(datetime(2026, 12, 5, 9, tzinfo=timezone.utc).timestamp())
LOG = []
N = [0]


def get(path, **params):
    if N[0] >= MAX_REQ:
        raise RuntimeError("teto de requisições desta sonda atingido")
    N[0] += 1
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"X-API-Key": KEY, "User-Agent": "bdh-probe/1.0", "Accept": "application/json"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = json.load(r)
                LOG.append(dict(path=path, params=params, http=r.status, rate_remaining=r.headers.get("X-RateLimit-Remaining")))
                return r.status, body
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", "replace")[:500]
            if e.code == 429 and i < 2:
                time.sleep(6)
                continue
            LOG.append(dict(path=path, params=params, http=e.code, erro=txt))
            return e.code, None
        except Exception as e:   # noqa: BLE001
            LOG.append(dict(path=path, params=params, http=None, erro=repr(e)[:300]))
            return None, None
        finally:
            time.sleep(1.2)
    return None, None


def main():
    out = dict(gerado_utc=datetime.now(timezone.utc).isoformat(), base=BASE, chave_presente=bool(KEY))
    if not KEY:
        out["conclusao"] = "sem chave: cadastre-se na OddsPapi e grave o segredo ODDSPAPI_API_KEY no repositório"
        return out
    st, bk = get("/bookmakers")
    slugs = sorted({b.get("slug") or b.get("bookmaker") for b in (bk or []) if isinstance(b, dict)} - {None})
    out["casas"] = dict(http=st, total=len(slugs), referencias={s: s in slugs for s in REFS}, amostra=(bk or [])[:2] if isinstance(bk, list) else bk)
    st, tours = get("/tournaments", sportId=11)
    nba = [t for t in (tours or []) if isinstance(t, dict) and str(t.get("tournamentName", "")).strip().upper() == "NBA"]
    out["torneio"] = dict(http=st, nba=nba[:3], amostra=[] if nba else [t for t in (tours or []) if "NBA" in json.dumps(t)][:5] or (tours or [])[:3])
    if not nba:
        out["conclusao"] = "não achei o torneio NBA (ver LOG)"
        return out
    tid = nba[0]["tournamentId"]
    st, fx = get("/fixtures", tournamentId=tid, startTimeFrom=T0, startTimeTo=T1)
    fx = [f for f in (fx or []) if isinstance(f, dict)]
    out["jogos"] = dict(http=st, n=len(fx), status=dict(Counter(str((f.get("status") or {}).get("statusName")) for f in fx)),
                        amostra=[dict(fixtureId=f.get("fixtureId"), inicio=f.get("startTime"), p=f.get("participants")) for f in fx[:3]])
    st, mk = get("/markets", sportId=11)
    props = {m["marketId"]: m for m in (mk or []) if isinstance(m, dict) and m.get("playerProp")}
    out["mercados"] = dict(http=st, total=len(mk or []), props=len(props),
                           tipos_props=dict(Counter(str(m.get("marketType")) for m in props.values()).most_common(25)))
    done = [f for f in fx if (f.get("status") or {}).get("statusId") == 2 or str((f.get("status") or {}).get("statusName", "")).lower() in ("finished", "ended", "settled")]
    alvo = (done or fx)[:4]
    hist = []
    players = set()
    for f in alvo:
        for bm in (["pinnacle", "fanduel"] if f is alvo[0] else ["pinnacle"]):
            st, h = get("/fixtures/odds/historical", fixtureId=f["fixtureId"], bookmaker=bm)
            q = (h or {}).get("odds", {}).get(bm, {}) if isinstance(h, dict) else {}
            mk_props, tl, ts = Counter(), defaultdict(int), []
            amostra = None
            for mkey, serie in (q or {}).items():
                for t, quote in (serie or {}).items():
                    if not isinstance(quote, dict):
                        continue
                    mid = quote.get("marketId")
                    if mid in props or quote.get("playerId"):
                        mt = props.get(mid, {}).get("marketType", f"id{mid}")
                        mk_props[mt] += 1
                        tl[(mid, quote.get("playerId"))] += 1
                        players.add(quote.get("playerId"))
                        ts.append(int(quote.get("changedAt") or 0))
                        amostra = amostra or dict(chave=mkey, mercado=props.get(mid), cotacao=quote)
            ini = f.get("startTime")
            hist.append(dict(fixtureId=f["fixtureId"], casa=bm, http=st, chaves_mercado=len(q or {}), cotacoes_props=sum(mk_props.values()),
                             mercados_jogador=len(tl), por_tipo=dict(mk_props.most_common(12)),
                             mudancas_medias_por_mercado=round(sum(tl.values()) / len(tl), 1) if tl else 0,
                             primeira_h_antes=round((ini - min(ts) / 1000) / 3600, 1) if ts and ini else None,
                             ultima_h_antes=round((ini - max(ts) / 1000) / 3600, 2) if ts and ini else None, amostra=amostra))
    out["historico"] = hist
    ids = [p for p in players if p][:20]
    if ids:
        st, pl = get("/players", playerIds=",".join(str(i) for i in ids))
        out["jogadores_amostra"] = dict(http=st, nomes=[p.get("playerName") for p in (pl or [])][:20])
    pin = [x for x in hist if x["casa"] == "pinnacle"]
    tem = sum(1 for x in pin if x["cotacoes_props"] > 0)
    out["conclusao"] = (f"Pinnacle com props da NBA no histórico em {tem} de {len(pin)} jogos conferidos"
                        if pin else "histórico não consultado (ver LOG)")
    return out


if __name__ == "__main__":
    try:
        res = main()
    except Exception as ex:   # noqa: BLE001
        res = dict(erro=repr(ex))
    res["requisicoes"] = N[0]
    res["log"] = LOG
    p = sys.argv[1] if len(sys.argv) > 1 else "oddspapi_probe.json"
    with open(p, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v for k, v in res.items() if k not in ("log", "historico")}, ensure_ascii=False, default=str)[:4000])
    for x in res.get("historico", []):
        print(json.dumps({k: v for k, v in x.items() if k != "amostra"}, ensure_ascii=False))
    for x in res["log"]:
        print("LOG", json.dumps(x, ensure_ascii=False)[:600])
