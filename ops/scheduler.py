"""BDH — fila operacional por partida (relatório da manhã + validação T-30), baseada no calendário real.

Decide, a cada execução, quais relatórios precisam ser disparados AGORA e evita duplicidade consultando
os relatórios já publicados em bdh/prospective-records. Não gera relatório: só decide e registra o SLA.

Rotina pedida pelo Eduardo em 01/12/2026 (substitui T-60 + T-15):
  PRELIMINAR (manhã) — primeira verificação a partir das 09h00 de Brasília (ou antes, se houver jogo nas próximas 4 h);
                       traz a análise completa da rodada e o "como foi" da rodada anterior.
  T30 — uma validação por horário de jogo, disparada entre T-40 e T-22 (pronta cerca de 30 min antes do início);
        jogos no mesmo horário saem na mesma execução.
Jogo já iniciado nunca recebe relatório pré-jogo (registrado como MISSED no SLA).
"""
import argparse
import glob
import json
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

SP = ZoneInfo("America/Sao_Paulo")
WIN = dict(T30=(40, 22))
MORNING_HOUR_SP = 9


def fixtures_espn(day):
    import requests
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    r = requests.get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard", params={"dates": day.strftime("%Y%m%d"), "limit": 100}, timeout=45)
    r.raise_for_status()
    rows = []
    for g in r.json()["events"]:
        c = g["competitions"][0]
        if int(g.get("season", {}).get("type", 0)) != 2:
            continue
        rows.append(dict(game_id="espn:" + str(g["id"]), start_utc=c["date"], state=c["status"]["type"]["state"],
                         matchup="@".join([x["team"]["abbreviation"] for x in sorted(c["competitors"], key=lambda x: x["homeAway"] != "away")])))
    return pd.DataFrame(rows, columns=["game_id", "start_utc", "state", "matchup"])


def published(records, date, game_id, mode):
    gid = game_id.replace(":", "")
    return bool(glob.glob(f"{records}/reports/{date}/*_{gid}_{mode}_*.html"))


def plan(fx, records, date, now):
    fx = fx.copy()
    fx["start_utc"] = pd.to_datetime(fx.start_utc, utc=True)
    jobs, sla = [], []
    for mode, (lo, hi) in WIN.items():
        due = []
        for g in fx.itertuples():
            mins = (g.start_utc - now).total_seconds() / 60
            done = published(records, date, g.game_id, mode)
            target = g.start_utc - pd.Timedelta(minutes=30)
            if done:
                continue
            if g.state != "pre" or mins <= 0:
                sla.append(dict(game_id=g.game_id, matchup=g.matchup, mode=mode, due_utc=target.isoformat(), status="MISSED_GAME_STARTED"))
            elif hi <= mins <= lo:
                due.append(mins)
                sla.append(dict(game_id=g.game_id, matchup=g.matchup, mode=mode, due_utc=target.isoformat(), status="DISPATCHED", minutes_before_tip=round(mins, 1)))
            elif mins < hi:   # janela perdida (atraso do agendador): ainda pré-jogo → gera mesmo assim, marcado como atrasado
                due.append(mins)
                sla.append(dict(game_id=g.game_id, matchup=g.matchup, mode=mode, due_utc=target.isoformat(), status="DISPATCHED_LATE", minutes_before_tip=round(mins, 1)))
        if due:
            # uma execução cobre todos os jogos da janela (inclusive horários simultâneos)
            jobs.append(dict(mode=mode, window_min=int(max(due)) + 5))
    has_pre = bool(glob.glob(f"{records}/reports/{date}/*_PRELIMINAR_INDICE_*.html"))
    upcoming = fx[(fx.state == "pre") & (fx.start_utc > now)]
    first = upcoming.start_utc.min() if len(upcoming) else None
    sp_now = now.tz_convert(SP)
    if not has_pre and len(upcoming) and (sp_now.hour >= MORNING_HOUR_SP or (first is not None and (first - now).total_seconds() < 4 * 3600)):
        jobs.insert(0, dict(mode="PRELIMINAR", window_min=0))
    return jobs, sla


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True)
    ap.add_argument("--fixtures", help="CSV local (teste); padrão: ESPN")
    ap.add_argument("--now", help="ISO UTC (teste)")
    ap.add_argument("--jobs-out", required=True)
    z = ap.parse_args()
    now = pd.Timestamp(z.now) if z.now else pd.Timestamp.now(tz="UTC")
    day = now.tz_convert("America/New_York").date()   # rodada = data de Nova York (convenção da base)
    fx = pd.read_csv(z.fixtures) if z.fixtures else fixtures_espn(day)
    if "state" not in fx.columns:
        fx["state"] = "pre"
    if "matchup" not in fx.columns:
        fx["matchup"] = fx.game_id
    jobs, sla = plan(fx, z.records, str(day), now)
    json.dump(jobs, open(z.jobs_out, "w"))
    os.makedirs(f"{z.records}/ops/{day}", exist_ok=True)
    path = f"{z.records}/ops/{day}/sla_scheduler.csv"
    if os.path.exists(path):   # MISSED registrado uma única vez por jogo/modo
        old = pd.read_csv(path)
        seen = set(zip(old.game_id, old["mode"], old.status))
        sla = [s for s in sla if not (s["status"].startswith("MISSED") and (s["game_id"], s["mode"], s["status"]) in seen)]
    if sla:
        df = pd.DataFrame(sla).assign(checked_at_utc=now.isoformat())
        df.to_csv(path, mode="a", header=not os.path.exists(path), index=False)
    print(json.dumps(dict(now_utc=now.isoformat(), round=str(day), games=len(fx), jobs=jobs, sla=sla), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
