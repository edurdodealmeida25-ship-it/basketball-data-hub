"""BDH · cache incremental do play-by-play da ESPN para as zonas (INTEL-1.2). Só o necessário: arremessos com coordenada, elenco e jogos.

Uso no Actions (manhã): python ops/intel/pbp.py --cache records/intel/pbp --season 2026-27 --until <véspera>
- Arquivos por data (append-only, nunca reescreve): <cache>/<temporada>/{shots,players,games}_<AAAA-MM-DD>.csv.gz.
- Semente: base de pesquisa já coletada (research/data/pbp, até 01/12/2026), gravada uma vez como *_0semente.csv.gz.
- Busca só as datas ainda sem arquivo (no máximo `--max-days` por execução), jogo completo da temporada regular, 3 tentativas
  com pausa; jogo com falha não grava nada e volta na próxima manhã. Uma falha aqui não interrompe a rotina (a camada fica sem zonas).
Reaproveita a coleta de research/scripts/fetch_espn_pbp.py (mesmos campos).
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (BDH)"}
SEASON_START = {"2026-27": "2026-10-20", "2025-26": "2025-10-21"}


def get(url, tries=3):
    err = None
    for i in range(tries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        except Exception as e:   # noqa: BLE001
            err = e
            time.sleep(2 * (i + 1))
    raise err


def day_events(d):
    s = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d:%Y%m%d}&limit=50")
    out = []
    for e in s.get("events", []):
        if (e.get("season") or {}).get("type") != 2:
            continue
        comp = e["competitions"][0]
        teams = {c["homeAway"]: c["team"] for c in comp["competitors"]}
        out.append(dict(game_id=e["id"], date=str(d), home=teams["home"]["abbreviation"], away=teams["away"]["abbreviation"],
                        home_id=teams["home"]["id"], away_id=teams["away"]["id"], completed=bool(e.get("status", {}).get("type", {}).get("completed"))))
    return out


def game(g):
    s = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={g['game_id']}")
    shots, pls = [], []
    for p in s.get("plays", []):
        if not p.get("shootingPlay"):
            continue
        t = (p.get("type") or {}).get("text") or ""
        part = [x.get("athlete", {}).get("id") for x in p.get("participants", []) or []]
        c = p.get("coordinate") or {}
        shots.append(dict(game_id=g["game_id"], seq=p.get("sequenceNumber"), period=(p.get("period") or {}).get("number"),
                          clock=(p.get("clock") or {}).get("displayValue"), team_id=(p.get("team") or {}).get("id"), type=t,
                          athlete=part[0] if part else None, made=int(bool(p.get("scoringPlay"))), value=p.get("scoreValue"),
                          x=c.get("x"), y=c.get("y"), text=p.get("text")))
    for tm in (s.get("boxscore") or {}).get("players", []) or []:
        tid = tm.get("team", {}).get("id")
        for st in tm.get("statistics", []) or []:
            for a in st.get("athletes", []) or []:
                at = a.get("athlete") or {}
                pls.append(dict(game_id=g["game_id"], team_id=tid, athlete=at.get("id"), name=at.get("displayName"),
                                pos=(at.get("position") or {}).get("abbreviation"), starter=a.get("starter"), dnp=a.get("didNotPlay")))
    return shots, pls


def write(path, rows):
    if not rows or path.exists():
        return False
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    tmp.rename(path)          # atômico: nunca fica arquivo parcial com nome válido
    return True


def done_dates(d):
    out = set()
    for f in d.glob("games_*.csv.gz"):
        tag = f.name[len("games_"):-len(".csv.gz")]
        if tag == "0semente":
            with gzip.open(f, "rt") as fh:
                out |= {r["date"] for r in csv.DictReader(fh)}
        else:
            out.add(tag)
    return out


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--cache", required=True)
    a.add_argument("--season", default="2026-27")
    a.add_argument("--until", required=True, help="última data (véspera da rodada)")
    a.add_argument("--max-days", type=int, default=7)
    z = a.parse_args(argv)
    d = Path(z.cache) / z.season
    d.mkdir(parents=True, exist_ok=True)
    have = done_dates(d)
    start, end = date.fromisoformat(SEASON_START[z.season]), date.fromisoformat(z.until)
    todo = [start + timedelta(i) for i in range((end - start).days + 1)]
    todo = [x for x in todo if str(x) not in have][-z.max_days:] if have else []
    if not have:
        print("pbp: sem semente; nada buscado (a semente vem da base de pesquisa)")
    n_ok = n_fail = 0
    for day in todo:
        try:
            evs = day_events(day)
        except Exception as e:   # noqa: BLE001
            print("::warning::pbp: placar de", day, repr(e)[:120])
            continue
        if any(not g["completed"] for g in evs):
            print("pbp:", day, "tem jogo não concluído; fica para a próxima execução")
            continue
        S, PL, ok = [], [], True
        for g in evs:
            try:
                s, p = game(g)
                S += s
                PL += p
                time.sleep(0.5)
            except Exception as e:   # noqa: BLE001
                print("::warning::pbp: jogo", g["game_id"], repr(e)[:120])
                ok = False
        if not ok:
            n_fail += 1
            continue
        G = [{k: v for k, v in g.items() if k != "completed"} for g in evs] or [dict(game_id="", date=str(day), home="", away="", home_id="", away_id="")]
        write(d / f"shots_{day}.csv.gz", S)
        write(d / f"players_{day}.csv.gz", PL)
        write(d / f"games_{day}.csv.gz", G)   # dia sem jogo também fica marcado
        n_ok += 1
    print(json.dumps(dict(pbp_cache=str(d), datas_novas=n_ok, datas_com_falha=n_fail, pendentes=len(todo) - n_ok)))


if __name__ == "__main__":
    sys.exit(main())
