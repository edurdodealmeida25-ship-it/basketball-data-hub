"""BDH — fila operacional por partida, baseada no calendário real.

Decide, a cada execução, quais relatórios precisam ser disparados AGORA e evita duplicidade consultando
os relatórios já publicados em bdh/prospective-records. Não gera relatório: só decide e registra o SLA.

Operação definida pelo Eduardo em 01/12/2026 (item 10):
  PRELIMINAR (manhã) — primeira verificação a partir das 07h30 de Brasília (pedido de Eduardo, 03/12): projeção do dia + auditoria da rodada anterior.
  T60 — relatório COMPLETO por horário de jogo, disparado entre T-100 e T-62 (pronto antes de T-60). Requisito principal.
  T30 — atualização complementar, disparada entre T-45 e T-28.
  T15 — conferência final, disparada entre T-24 e T-8.
  Jogos no mesmo horário saem na mesma execução. Janela perdida com o jogo ainda pré-jogo: gera mesmo assim (DISPATCHED_LATE).
Jogo já iniciado nunca recebe relatório pré-jogo (registrado como MISSED no SLA).
"""
import argparse
import glob
import json
import os
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

SP = ZoneInfo("America/Sao_Paulo")
WIN = dict(T60=(100, 62), T30=(45, 28), T15=(24, 8))
DUE = dict(T60=60, T30=30, T15=15)
MORNING_HOUR_SP = 7
MORNING_MIN_SP = 30   # 07h30 de Brasília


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


def plan(fx, records, date, now, inflight=frozenset()):
    """inflight: pares (game_id, modo) já disparados há poucos minutos e ainda sem relatório publicado (evita duplicar no laço)."""
    fx = fx.copy()
    fx["start_utc"] = pd.to_datetime(fx.start_utc, utc=True)
    jobs, sla = [], []
    for mode, (lo, hi) in WIN.items():
        due = []
        for g in fx.itertuples():
            mins = (g.start_utc - now).total_seconds() / 60
            done = published(records, date, g.game_id, mode)
            target = g.start_utc - pd.Timedelta(minutes=DUE[mode])
            if done or (g.game_id, mode) in inflight:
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
    if not has_pre and len(upcoming) and ((sp_now.hour, sp_now.minute) >= (MORNING_HOUR_SP, MORNING_MIN_SP) or (first is not None and (first - now).total_seconds() < 4 * 3600)):
        jobs.insert(0, dict(mode="PRELIMINAR", window_min=0))
    elif not has_pre and not len(upcoming) and (sp_now.hour, sp_now.minute) >= (MORNING_HOUR_SP, MORNING_MIN_SP) \
            and ("auditoria", "PRELIMINAR") not in inflight:
        # dia sem jogos (ou todos já iniciados): a manhã roda só a auditoria (Eduardo 09/12). Vale a UNIÃO das pendências de
        # seleções, sombras e teses, tirada dos artefatos (não do marcador); até MAX_TENTATIVAS execuções por dia.
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import pendentes as PE
        left = PE.pending_all(records, date)
        if left and PE.attempts(records, date) < PE.MAX_TENTATIVAS:
            jobs.insert(0, dict(mode="PRELIMINAR", window_min=0))
            sla.append(dict(game_id="auditoria", matchup="auditoria " + "; ".join(f"{k}: {' '.join(v)}" for k, v in left.items()),
                            mode="PRELIMINAR", due_utc=now.isoformat(), status="DISPATCHED"))
    return jobs, sla


PREVIA_SP = (23, 30)   # prévia D+1 da noite (Eduardo, 12/12): 23h30 de Brasília, com a consulta única de linhas do dia
PREVIA_ATE_SP = (2, 0)  # tolerância até 02h00 (a rodada de Nova York ainda é a mesma)
PREVIA_TENTATIVAS = 3


def previa_job(records, date, now, inflight=frozenset(), tentativas=0):
    """Dispara a prévia D+1 da noite uma vez: entre 23h30 e 02h00 de Brasília, se ainda não há PREVIA_ENXUTO de D+1 gerada desde as 23h00."""
    sp = now.tz_convert(SP)
    hm = (sp.hour, sp.minute)
    if not (hm >= PREVIA_SP or hm < PREVIA_ATE_SP):
        return None, None
    if ("previa", "PREVIA") in inflight or tentativas >= PREVIA_TENTATIVAS:
        return None, None
    base = (sp - pd.Timedelta(days=1)) if hm < PREVIA_ATE_SP else sp
    cut = base.replace(hour=23, minute=0, second=0, microsecond=0).tz_convert("UTC").strftime("%Y%m%dT%H%M%SZ")
    d1 = str((pd.Timestamp(date) + pd.Timedelta(days=1)).date())
    feitas = [f for f in glob.glob(f"{records}/reports/{d1}/BDH_{d1}_PREVIA_ENXUTO_*.html") if f.rsplit("_", 1)[-1][:16] >= cut]
    if feitas:
        return None, None
    return dict(mode="PREVIA", window_min=0), dict(game_id="previa", matchup=f"prévia {d1}", mode="PREVIA", due_utc=now.isoformat(), status="DISPATCHED")


HORA_MIN = 55   # boletim de hora em hora para o painel do site (Eduardo, 17/12): no máximo um disparo a cada 55 min


def hora_job(fx, records, date, now, sla_path):
    """Dispara o passo leve bdh-hora.yml (só o boletim oficial de lesões) uma vez por hora, depois da edição da manhã e
    enquanto houver jogo do dia ainda por começar. As edições completas (T-60/T-30/T-15) seguem no próprio ritmo."""
    if not glob.glob(f"{records}/reports/{date}/*_PRELIMINAR_INDICE_*.html"):
        return None
    st = pd.to_datetime(fx.start_utc, utc=True)
    if not ((fx.state == "pre") & (st > now)).any():
        return None
    if os.path.exists(sla_path):
        old = pd.read_csv(sla_path)
        if "checked_at_utc" in old.columns:
            old = old[(old["mode"] == "HORA") & old.status.astype(str).str.startswith("DISPATCHED")]
            age = (now - pd.to_datetime(old.checked_at_utc, utc=True, format="ISO8601")).dt.total_seconds() / 60
            if ((age >= 0) & (age < HORA_MIN)).any():
                return None
    return dict(game_id="hora", matchup=f"boletim de hora em hora {date}", mode="HORA", due_utc=now.isoformat(), status="DISPATCHED")


def dispatch_hora():
    """Fora do GitHub Actions (testes, uso local) não dispara nada."""
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("BDH_HORA_DISPATCH", "1") == "0":
        return False
    import subprocess
    r = subprocess.run(["gh", "workflow", "run", "bdh-hora.yml", "--ref", "bdh/game-reports"], check=False)
    return r.returncode == 0


INFLIGHT_MIN = 15   # uma geração leva ~3–5 min; dentro deste prazo o mesmo jogo/modo não é disparado de novo


def inflight_from(path, now):
    if not os.path.exists(path):
        return frozenset()
    d = pd.read_csv(path)
    if "checked_at_utc" not in d.columns:
        return frozenset()
    d = d[d.status.astype(str).str.startswith("DISPATCHED")]
    age = (now - pd.to_datetime(d.checked_at_utc, utc=True, format="ISO8601")).dt.total_seconds() / 60
    d = d[(age >= 0) & (age < INFLIGHT_MIN)]
    return frozenset(zip(d.game_id, d["mode"]))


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
    path = f"{z.records}/ops/{day}/sla_scheduler.csv"
    jobs, sla = plan(fx, z.records, str(day), now, inflight_from(path, now))
    tent = 0
    if os.path.exists(path):
        old = pd.read_csv(path)
        tent = int(((old.game_id == "previa") & (old["mode"] == "PREVIA")).sum())
    pj, ps = previa_job(z.records, str(day), now, inflight_from(path, now), tent)
    if pj:
        jobs.append(pj)
        sla.append(ps)
    hj = hora_job(fx, z.records, str(day), now, path)
    if hj and dispatch_hora():
        print(f"DISPARADO HORA {now.strftime('%H:%MZ')}")
        sla.append(hj)
    json.dump(jobs, open(z.jobs_out, "w"))
    os.makedirs(f"{z.records}/ops/{day}", exist_ok=True)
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
