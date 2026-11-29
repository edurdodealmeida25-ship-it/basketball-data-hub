"""BDH V7.1 — coleta do boletim oficial de lesões da NBA, com carimbo de tempo.

Baixa o PDF oficial mais recente (official.nba.com / ak-static.cms.nba.com), guarda o arquivo
bruto com hash e horário de coleta, e extrai uma tabela (jogo, time, jogador, status, motivo).
Nomes são casados com IDs só por correspondência exata (registro nba_api); sem casamento → sem ID.
Nada é inferido: time sem boletim enviado aparece como NOT_YET_SUBMITTED.
Requer: pip install pdfplumber requests
"""
import argparse
import hashlib
import io
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

BASE = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_{d}_{t}.pdf"
STATUS = ("Out", "Questionable", "Doubtful", "Probable", "Available")
TEAMS = {"Atlanta Hawks": 1610612737, "Boston Celtics": 1610612738, "Cleveland Cavaliers": 1610612739, "New Orleans Pelicans": 1610612740,
         "Chicago Bulls": 1610612741, "Dallas Mavericks": 1610612742, "Denver Nuggets": 1610612743, "Golden State Warriors": 1610612744,
         "Houston Rockets": 1610612745, "LA Clippers": 1610612746, "Los Angeles Lakers": 1610612747, "Miami Heat": 1610612748,
         "Milwaukee Bucks": 1610612749, "Minnesota Timberwolves": 1610612750, "Brooklyn Nets": 1610612751, "New York Knicks": 1610612752,
         "Orlando Magic": 1610612753, "Indiana Pacers": 1610612754, "Philadelphia 76ers": 1610612755, "Phoenix Suns": 1610612756,
         "Portland Trail Blazers": 1610612757, "Sacramento Kings": 1610612758, "San Antonio Spurs": 1610612759, "Oklahoma City Thunder": 1610612760,
         "Toronto Raptors": 1610612761, "Utah Jazz": 1610612762, "Memphis Grizzlies": 1610612763, "Washington Wizards": 1610612764,
         "Detroit Pistons": 1610612765, "Charlotte Hornets": 1610612766}
ROW = re.compile(r"(?P<player>[^\d,|]+?,\s*[^\d,|]+?)\s+(?P<status>" + "|".join(STATUS) + r")\b\s*(?P<reason>.*)$")
TEAM_KEYS = sorted(((re.sub(r"\s+", "", k), k) for k in TEAMS), key=lambda x: -len(x[0]))
HEAD = re.compile(r"^(?:(?P<date>\d{2}/\d{2}/\d{4})\s+)?(?:(?P<time>\d{2}:\d{2})\s*\(ET\)\s+)?(?:(?P<matchup>[A-Z]{2,3}@[A-Z]{2,3})\s+)?(?P<rest>.*)$")


def norm(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)          # sem espaços: o PDF às vezes cola as palavras


def candidates(now_et, back_hours=30, step=15):
    t = now_et.replace(second=0, microsecond=0)
    t -= timedelta(minutes=t.minute % step)
    for _ in range(int(back_hours * 60 / step)):
        yield t
        t -= timedelta(minutes=step)


def fetch_latest(now_et):
    for t in candidates(now_et):
        url = BASE.format(d=t.strftime("%Y-%m-%d"), t=t.strftime("%I_%M%p"))
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        except requests.RequestException:
            continue
        if r.status_code == 200 and r.content[:4] == b"%PDF":
            return url, t, r.content
    raise SystemExit("Nenhum boletim encontrado na janela consultada")


def parse(pdf_bytes):
    import pdfplumber
    rows, cur = [], dict(game_date=None, game_time_et=None, matchup=None, team=None)
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        lines = [ln for page in pdf.pages for ln in (page.extract_text(x_tolerance=1) or "").splitlines()]
    for ln in lines:
        ln = ln.strip()
        if not ln or ln.startswith(("Injury Report:", "Page ", "Game Date")):
            continue
        m = HEAD.match(ln)
        if m.group("date"):
            cur["game_date"] = m.group("date")
        if m.group("time"):
            cur["game_time_et"] = m.group("time")
        if m.group("matchup"):
            cur["matchup"] = m.group("matchup")
        rest = m.group("rest").strip()
        for compact, team in TEAM_KEYS:
            m2 = re.match(r"\s*".join(map(re.escape, compact)), rest)      # aceita o nome com ou sem espaços
            if m2:
                cur["team"], rest = team, rest[m2.end():].strip()
                break
        if re.sub(r"\s+", "", rest) == "NOTYETSUBMITTED":
            rows.append(dict(cur, player=None, status="NOT_YET_SUBMITTED", reason=None))
            continue
        r = ROW.match(rest)
        if r:
            rows.append(dict(cur, player=r.group("player").strip(), status=r.group("status"), reason=r.group("reason").strip() or None))
        elif rows and rest and rows[-1]["player"]:          # continuação do motivo na linha seguinte
            rows[-1]["reason"] = ((rows[-1]["reason"] or "") + " " + rest).strip()
    return rows


def name_registry():
    try:
        import ast
        r = requests.get("https://raw.githubusercontent.com/swar/nba_api/master/src/nba_api/stats/library/data.py", timeout=30)
        r.raise_for_status()
        for node in ast.parse(r.text).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "players" for t in node.targets):
                reg = {}
                for x in ast.literal_eval(node.value):
                    reg.setdefault(norm(f"{x[2]} {x[1]}"), []).append(int(x[0]))
                return reg
    except Exception as e:
        print("Registro de nomes indisponível:", e)
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/injury_reports")
    z = ap.parse_args()
    now = datetime.now(timezone.utc)
    url, slot, content = fetch_latest(now.astimezone(ZoneInfo("America/New_York")))
    out = Path(z.out) / slot.strftime("%Y-%m-%d")
    out.mkdir(parents=True, exist_ok=True)
    stem = "injury_report_" + slot.strftime("%Y-%m-%d_%H%M") + "ET"
    (out / (stem + ".pdf")).write_bytes(content)
    rows = parse(content)
    reg = name_registry()
    import csv
    with open(out / (stem + ".csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["report_time_et", "fetched_at_utc", "game_date", "game_time_et", "matchup", "team", "team_id", "player", "player_id", "id_match", "status", "reason", "source"])
        for r in rows:
            pid, match = None, "sem_jogador"
            if r["player"]:
                last, first = [x.strip() for x in r["player"].split(",", 1)]
                ids = reg.get(norm(f"{first} {last}"), [])
                pid, match = (ids[0], "exato") if len(ids) == 1 else (None, "ambiguo" if ids else "nao_encontrado")
            w.writerow([slot.strftime("%Y-%m-%d %H:%M"), now.isoformat(), r["game_date"], r["game_time_et"], r["matchup"], r["team"], TEAMS.get(r["team"]), r["player"], pid, match, r["status"], r["reason"], url])
    by = {}
    for r in rows:
        by[r["status"]] = by.get(r["status"], 0) + 1
    meta = dict(source=url, report_time_et=slot.strftime("%Y-%m-%d %H:%M"), fetched_at_utc=now.isoformat(), sha256=hashlib.sha256(content).hexdigest(),
                bytes=len(content), rows=len(rows), by_status=by, teams=len({r["team"] for r in rows}), games=len({r["matchup"] for r in rows}),
                lineups="não coletadas: a base e esta rotina não têm fonte oficial de escalações validada")
    (out / (stem + ".json")).write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(json.dumps(meta, indent=1, ensure_ascii=False))
    ids = {}
    import csv as _c
    for row in _c.DictReader(open(out / (stem + ".csv"), encoding="utf-8")):
        ids[row["id_match"]] = ids.get(row["id_match"], 0) + 1
    print("casamento de IDs:", ids)
    for row in list(_c.DictReader(open(out / (stem + ".csv"), encoding="utf-8")))[:14]:
        print({k: row[k] for k in ("game_time_et", "matchup", "team", "player", "player_id", "id_match", "status", "reason")})


if __name__ == "__main__":
    main()
