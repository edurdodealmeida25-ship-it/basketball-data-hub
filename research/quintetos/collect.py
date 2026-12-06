"""Fase 1 — coleta completa do play-by-play da ESPN (só pesquisa; roda no GitHub Actions).

Saídas (em --out):
  plays_<temp>.csv.gz   todos os eventos normalizados (nenhum tipo descartado)
  box_<temp>.csv.gz     box score ESPN por jogador (todas as estatísticas, chaves originais)
  games_<temp>.csv      jogos ESPN (status, placar, parciais, sha256 do bruto, horário da coleta)
  coleta_manifest.json  versão do coletor, fonte, contagens, dias/jogos com falha
Bruto (em --raw): raw_<temp>.jsonl.gz com o JSON do resumo de cada jogo (plays, boxscore, header) + metadados.
"""
import argparse, gzip, hashlib, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import pandas as pd

BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
UA = {"User-Agent": "Mozilla/5.0"}


def get_bytes(url, tries=6):
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(min(2.0 * (i + 1), 10))
    raise err


def day_events(d):
    """Retorna lista de jogos do dia. Levanta exceção em falha (nunca devolve [] por falha)."""
    s = json.loads(get_bytes(f"{BASE}/scoreboard?dates={d:%Y%m%d}&limit=100"))
    out = []
    for e in s.get("events", []):
        comp = e["competitions"][0]
        teams = {c["homeAway"]: c for c in comp["competitors"]}
        st = e.get("status", {}).get("type", {})
        out.append(dict(game_id=e["id"], date=str(d), season_type=(e.get("season") or {}).get("type"),
                        completed=bool(st.get("completed")), status=st.get("name"),
                        home=teams["home"]["team"]["abbreviation"], away=teams["away"]["team"]["abbreviation"],
                        home_id=teams["home"]["team"]["id"], away_id=teams["away"]["team"]["id"]))
    return out


def norm_play(gid, p):
    part = [((x or {}).get("athlete") or {}).get("id") for x in (p.get("participants") or [])]
    part += [None] * (3 - len(part))
    c = p.get("coordinate") or {}
    return dict(game_id=gid, play_id=p.get("id"), seq=p.get("sequenceNumber"), period=(p.get("period") or {}).get("number"),
                clock=(p.get("clock") or {}).get("displayValue"), clock_value=(p.get("clock") or {}).get("value"),
                type_id=(p.get("type") or {}).get("id"), type=(p.get("type") or {}).get("text"),
                team_id=(p.get("team") or {}).get("id"), p1=part[0], p2=part[1], p3=part[2], n_part=len([x for x in part if x]),
                scoring=int(bool(p.get("scoringPlay"))), shooting=int(bool(p.get("shootingPlay"))), value=p.get("scoreValue"),
                home_score=p.get("homeScore"), away_score=p.get("awayScore"), x=c.get("x"), y=c.get("y"),
                wallclock=p.get("wallclock"), text=p.get("text"))


def game(g):
    url = f"{BASE}/summary?event={g['game_id']}"
    raw = get_bytes(url)
    fetched = datetime.now(timezone.utc).isoformat(timespec="seconds")
    s = json.loads(raw)
    plays = [norm_play(g["game_id"], p) for p in s.get("plays", []) or []]
    box = []
    for tm in (s.get("boxscore") or {}).get("players", []) or []:
        tid = (tm.get("team") or {}).get("id")
        for st in tm.get("statistics", []) or []:
            keys = st.get("keys") or st.get("names") or st.get("labels") or []
            for a in st.get("athletes", []) or []:
                at = a.get("athlete") or {}
                stats = a.get("stats") or []
                box.append(dict(game_id=g["game_id"], team_id=tid, athlete=at.get("id"), name=at.get("displayName"),
                                pos=(at.get("position") or {}).get("abbreviation"), starter=bool(a.get("starter")),
                                dnp=bool(a.get("didNotPlay")), ejected=bool(a.get("ejected")), active=a.get("active"),
                                reason=a.get("reason"), keys=json.dumps(keys), stats=json.dumps(stats)))
    comp = ((s.get("header") or {}).get("competitions") or [{}])[0]
    hdr = {c.get("homeAway"): c for c in comp.get("competitors", []) or []}
    info = dict(g, source_url=url, fetched_at=fetched, sha256=hashlib.sha256(raw).hexdigest(), n_plays=len(plays),
                home_final=(hdr.get("home") or {}).get("score"), away_final=(hdr.get("away") or {}).get("score"),
                home_lines=json.dumps([x.get("displayValue") for x in (hdr.get("home") or {}).get("linescores", []) or []]),
                away_lines=json.dumps([x.get("displayValue") for x in (hdr.get("away") or {}).get("linescores", []) or []]))
    rawrec = dict(game_id=g["game_id"], source_url=url, fetched_at=fetched, sha256=info["sha256"],
                  summary={k: s.get(k) for k in ("header", "boxscore", "plays")})
    return info, plays, box, rawrec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", default=str(Path(__file__).with_name("params.json")))
    ap.add_argument("--out", required=True); ap.add_argument("--raw", required=True)
    ap.add_argument("--seasons", default="")
    z = ap.parse_args()
    P = json.loads(Path(z.params).read_text())
    out, rawd = Path(z.out), Path(z.raw); out.mkdir(parents=True, exist_ok=True); rawd.mkdir(parents=True, exist_ok=True)
    man = dict(versao=P["versao"], coletor_sha=os.environ.get("GITHUB_SHA", "local"), fonte=BASE,
               inicio=datetime.now(timezone.utc).isoformat(timespec="seconds"), temporadas={})
    seasons = [s for s in P["temporadas"] if not z.seasons or s in z.seasons.split(",")]
    for sn in seasons:
        a, b = (date.fromisoformat(x) for x in P["temporadas"][sn])
        days = [a + timedelta(i) for i in range((b - a).days + 1)]
        evs, dfail = [], []
        with ThreadPoolExecutor(6) as ex:
            for d, r in zip(days, ex.map(_safe(day_events), days)):
                (dfail.append(str(d)) if isinstance(r, Exception) else evs.extend(r))
        allg = pd.DataFrame(evs)
        todo = [g for g in evs if g["season_type"] == 2 and g["completed"]]
        infos, plays, box, gfail = [], [], [], []
        with gzip.open(rawd / f"raw_{sn}.jsonl.gz", "wt") as fr, ThreadPoolExecutor(6) as ex:
            for g, r in zip(todo, ex.map(_safe(game), todo)):
                if isinstance(r, Exception):
                    gfail.append(dict(game_id=g["game_id"], date=g["date"], erro=repr(r)[:200])); continue
                infos.append(r[0]); plays += r[1]; box += r[2]
                fr.write(json.dumps(r[3], separators=(",", ":")) + "\n")
        pd.DataFrame(plays).to_csv(out / f"plays_{sn}.csv.gz", index=False)
        pd.DataFrame(box).to_csv(out / f"box_{sn}.csv.gz", index=False)
        pd.DataFrame(infos).to_csv(out / f"games_{sn}.csv", index=False)
        if len(allg):
            allg.to_csv(out / f"scoreboard_{sn}.csv", index=False)
        man["temporadas"][sn] = dict(dias=len(days), dias_falha=dfail, eventos_scoreboard=len(evs),
                                     regulares_encerrados=len(todo), jogos_ok=len(infos), jogos_falha=gfail, eventos=len(plays))
        print(sn, json.dumps(man["temporadas"][sn])[:400], flush=True)
    man["fim"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (out / "coleta_manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=False))


def _safe(f):
    def w(x):
        try:
            return f(x)
        except Exception as e:  # noqa: BLE001
            print("falha", f.__name__, x if not isinstance(x, dict) else x.get("game_id"), repr(e)[:160], flush=True)
            return e
    return w


if __name__ == "__main__":
    sys.exit(main())
