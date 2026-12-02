"""Baixa o play-by-play da ESPN (temporada regular) e guarda só o necessário para a concessão por zona:
arremessos (com coordenada), rebotes e o elenco de cada jogo (id ESPN → nome/time). Uso no GitHub Actions
(o contêiner de desenvolvimento não alcança a ESPN). Saída: research/data/pbp/<temporada>_{shots,rebounds,players,games}.csv.gz"""
import csv, gzip, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

SEASONS = {"2023-24": ("2023-10-24", "2024-04-14"), "2024-25": ("2024-10-22", "2025-04-13"),
           "2025-26": ("2025-10-21", "2026-04-12"), "2026-27": ("2026-10-20", "2026-12-01")}
OUT = Path("research/data/pbp"); OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0"}


def get(url, tries=4):
    for i in range(tries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        except Exception as e:
            err = e; time.sleep(1.5 * (i + 1))
    raise err


def day_events(d):
    s = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d:%Y%m%d}&limit=50")
    out = []
    for e in s.get("events", []):
        if (e.get("season") or {}).get("type") != 2 or not e.get("status", {}).get("type", {}).get("completed"):
            continue
        comp = e["competitions"][0]
        teams = {c["homeAway"]: c["team"] for c in comp["competitors"]}
        out.append(dict(game_id=e["id"], date=str(d), home=teams["home"]["abbreviation"], away=teams["away"]["abbreviation"],
                        home_id=teams["home"]["id"], away_id=teams["away"]["id"]))
    return out


def game(g):
    s = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={g['game_id']}")
    shots, rebs, pls = [], [], []
    for p in s.get("plays", []):
        t = (p.get("type") or {}).get("text") or ""
        part = [x.get("athlete", {}).get("id") for x in p.get("participants", []) or []]
        base = dict(game_id=g["game_id"], seq=p.get("sequenceNumber"), period=(p.get("period") or {}).get("number"),
                    clock=(p.get("clock") or {}).get("displayValue"), team_id=(p.get("team") or {}).get("id"), type=t)
        if p.get("shootingPlay"):
            c = p.get("coordinate") or {}
            shots.append(dict(base, athlete=part[0] if part else None, made=int(bool(p.get("scoringPlay"))), value=p.get("scoreValue"),
                              x=c.get("x"), y=c.get("y"), text=p.get("text")))
        elif "rebound" in t.lower():
            rebs.append(dict(base, athlete=part[0] if part else None, text=p.get("text")))
    for tm in (s.get("boxscore") or {}).get("players", []) or []:
        tid = tm.get("team", {}).get("id")
        for st in tm.get("statistics", []) or []:
            for a in st.get("athletes", []) or []:
                at = a.get("athlete") or {}
                pls.append(dict(game_id=g["game_id"], team_id=tid, athlete=at.get("id"), name=at.get("displayName"),
                                pos=(at.get("position") or {}).get("abbreviation"), starter=a.get("starter"), dnp=a.get("didNotPlay")))
    return shots, rebs, pls


def write(path, rows):
    if not rows:
        return
    with gzip.open(path, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)


def main(seasons):
    for sn in seasons:
        a, b = (date.fromisoformat(x) for x in SEASONS[sn])
        days = [a + timedelta(i) for i in range((b - a).days + 1)]
        with ThreadPoolExecutor(8) as ex:
            games = [g for evs in ex.map(_safe_day, days) for g in evs]
        res, fails = [], []
        with ThreadPoolExecutor(8) as ex:
            for g, r in zip(games, ex.map(_safe, games)):
                (fails.append(g["game_id"]) if r is None else res.append(r))
        write(OUT / f"{sn}_games.csv.gz", games)
        write(OUT / f"{sn}_shots.csv.gz", [x for r in res for x in r[0]])
        write(OUT / f"{sn}_rebounds.csv.gz", [x for r in res for x in r[1]])
        write(OUT / f"{sn}_players.csv.gz", [x for r in res for x in r[2]])
        print(sn, "jogos", len(games), "ok", len(res), "falhas", len(fails), fails[:10], flush=True)


def _safe_day(d):
    try:
        return day_events(d)
    except Exception as e:
        print("falha dia", d, repr(e)[:120], flush=True)
        return []


def _safe(g):
    try:
        return game(g)
    except Exception as e:
        print("falha", g["game_id"], repr(e)[:120], flush=True)
        return None


if __name__ == "__main__":
    main(sys.argv[1:] or list(SEASONS))
