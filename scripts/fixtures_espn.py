"""BDH — calendário do dia (data de Nova York) pela ESPN, só jogos de temporada regular ainda não iniciados.
Mesma lógica do workflow bdh-prospective.yml, isolada em script. Nunca fabrica IDs de jogo."""
import argparse
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import requests

IDS = dict(ATL=1610612737, BOS=1610612738, BKN=1610612751, CHA=1610612766, CHI=1610612741, CLE=1610612739, DAL=1610612742, DEN=1610612743, DET=1610612765,
           GS=1610612744, GSW=1610612744, HOU=1610612745, IND=1610612754, LAC=1610612746, LAL=1610612747, MEM=1610612763, MIA=1610612748, MIL=1610612749,
           MIN=1610612750, NO=1610612740, NOP=1610612740, NY=1610612752, NYK=1610612752, OKC=1610612760, ORL=1610612753, PHI=1610612755, PHX=1610612756,
           POR=1610612757, SAC=1610612758, SA=1610612759, SAS=1610612759, TOR=1610612761, UTAH=1610612762, UTA=1610612762, WSH=1610612764, WAS=1610612764)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--meta")
    z = ap.parse_args()
    now = datetime.now(timezone.utc)
    # dia da rodada = data de Nova York (a mesma convenção de game_date na base). Com a data de
    # Brasília, jogos que começam depois da meia-noite de Brasília ficariam sem registro.
    day = now.astimezone(ZoneInfo("America/New_York")).date()
    r = requests.get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard", params={"dates": day.strftime("%Y%m%d"), "limit": 100}, timeout=45)
    r.raise_for_status()
    fx, skipped, started = [], 0, []
    for g in r.json()["events"]:
        c = g["competitions"][0]
        dt = pd.to_datetime(c["date"], utc=True)
        if int(g.get("season", {}).get("type", 0)) != 2 or dt.tz_convert("America/New_York").date() != day:
            continue
        if dt <= now or c["status"]["type"]["state"] != "pre":
            skipped += 1
            started.append("espn:" + str(g["id"]))
            continue
        pair = {x["homeAway"]: IDS[x["team"]["abbreviation"]] for x in c["competitors"]}
        fx.append(dict(game_id="espn:" + str(g["id"]), home_team_id=pair["home"], away_team_id=pair["away"], start_utc=dt.isoformat(), fixture_source="ESPN"))
    pd.DataFrame(fx, columns=["game_id", "home_team_id", "away_team_id", "start_utc", "fixture_source"]).to_csv(z.out, index=False)
    meta = dict(target_date=str(day), games=len(fx), already_started_skipped=skipped, ny_date=str(day), started_game_ids=started, first_tip_utc=min((f["start_utc"] for f in fx), default=None), generated_at_utc=now.isoformat())
    if z.meta:
        open(z.meta, "w").write(json.dumps(meta))
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
