"""Boletim oficial histórico (≈17h ET) → (data, time, player_id, status) por casamento exato de nome (registro nba_api)."""
import re, unicodedata
from pathlib import Path
import pandas as pd
from nba_api.stats.static import players as _pl
TEAMS = {"Atlanta Hawks": 1610612737, "Boston Celtics": 1610612738, "Cleveland Cavaliers": 1610612739, "New Orleans Pelicans": 1610612740,
 "Chicago Bulls": 1610612741, "Dallas Mavericks": 1610612742, "Denver Nuggets": 1610612743, "Golden State Warriors": 1610612744, "Houston Rockets": 1610612745,
 "LA Clippers": 1610612746, "Los Angeles Lakers": 1610612747, "Miami Heat": 1610612748, "Milwaukee Bucks": 1610612749, "Minnesota Timberwolves": 1610612750,
 "Brooklyn Nets": 1610612751, "New York Knicks": 1610612752, "Orlando Magic": 1610612753, "Indiana Pacers": 1610612754, "Philadelphia 76ers": 1610612755,
 "Phoenix Suns": 1610612756, "Portland Trail Blazers": 1610612757, "Sacramento Kings": 1610612758, "San Antonio Spurs": 1610612759,
 "Oklahoma City Thunder": 1610612760, "Toronto Raptors": 1610612761, "Utah Jazz": 1610612762, "Memphis Grizzlies": 1610612763,
 "Washington Wizards": 1610612764, "Detroit Pistons": 1610612765, "Charlotte Hornets": 1610612766}
def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", " ", re.sub(r"[.'’\-]", " ", s))
    return re.sub(r"[^a-z]", "", s)
def load(path="research/data/injury_history.csv"):
    inj = pd.read_csv(path); inj = inj[inj.player.notna() & inj.team.notna()].copy()
    by = {}
    for x in _pl.get_players():
        by.setdefault(norm(x["full_name"]), []).append(x["id"])
    def pid(nm):
        if "," in nm:
            a, b = nm.split(",", 1); nm = b.strip() + " " + a.strip()
        c = by.get(norm(nm), [])
        return c[0] if len(c) == 1 else None
    inj["player_id"] = inj.player.map(pid)
    inj["team_id"] = inj.team.map(TEAMS)
    inj["date"] = pd.to_datetime(inj.game_date, format="%m/%d/%Y", errors="coerce").fillna(pd.to_datetime(inj.report_day))
    inj["status"] = inj.status.str.lower()
    out = inj.dropna(subset=["player_id", "team_id"])[["date", "team_id", "player_id", "status", "reason", "report_time_et"]]
    out["player_id"] = out.player_id.astype("int64"); out["team_id"] = out.team_id.astype("int64")
    return out.drop_duplicates(["date", "team_id", "player_id"]), float(inj.player_id.notna().mean())
