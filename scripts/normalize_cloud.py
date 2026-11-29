"""Collect regular-season data for BDH. Fail closed on inconsistent inputs."""
import hashlib
import io
import json
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import requests

ROOT = Path("data/processed")
CORE = ["pts","reb","ast","fgm","fga","fg3m","fg3a","ftm","fta","oreb","dreb","tov","stl","blk"]

def minutes(x):
    if pd.isna(x):
        return np.nan
    s = str(x)
    if ":" in s:
        a,b = s.split(":",1)
        return float(a)+float(b)/60
    return float(s)

def fetch(year, kind):
    url = f"https://basketball-data.billmill.org/nba/stats/{kind}/season={year}/data.parquet"
    r = requests.get(url, timeout=(15,90))
    r.raise_for_status()
    d = pd.read_parquet(io.BytesIO(r.content))
    d.columns = d.columns.str.lower()
    d["game_id"] = d.game_id.astype(str).str.replace(r"\.0$","",regex=True).str.zfill(10)
    d = d[d.game_id.str.startswith("002")].copy()
    d["game_date"] = pd.to_datetime(d.game_date, errors="raise")
    d["minutes_numeric"] = d["min"].map(minutes)
    d["season_label"] = f"{year-1}-{year%100:02d}"
    keys = ["game_id","team_id"] + (["player_id"] if kind.startswith("player") else [])
    for c in CORE:
        d[c] = pd.to_numeric(d[c], errors="raise")
    if d.empty or d.duplicated(keys).any() or d[keys+CORE+["game_date","minutes_numeric","opp_team_id"]].isna().any().any():
        raise ValueError(f"Missing or duplicate core data: {year} {kind}")
    if (~np.isfinite(d[CORE+["minutes_numeric"]]) | (d[CORE+["minutes_numeric"]]<0)).any().any():
        raise ValueError("Invalid numeric data")
    if ((d.fgm>d.fga)|(d.fg3m>d.fg3a)|(d.fg3m>d.fgm)|(d.fg3a>d.fga)|(d.ftm>d.fta)|(d.pts!=2*d.fgm+d.fg3m+d.ftm)).any():
        raise ValueError("Invalid scoring")
    return d,dict(year=year,kind=kind,url=url,rows=len(d),games=int(d.game_id.nunique()),last_date=str(d.game_date.max()),sha256=hashlib.sha256(r.content).hexdigest())

def check_pair(p,t):
    keys = ["game_id","team_id"]
    if (t.groupby("game_id").team_id.nunique()!=2).any():
        raise ValueError("Invalid team count")
    if p.duplicated(["game_id","player_id"]).any():
        raise ValueError("Duplicate player")
    j=t.merge(p.groupby(keys,as_index=False).pts.sum().rename(columns={"pts":"player_pts"}),on=keys,how="outer",indicator=True)
    if (j._merge!="both").any() or (j.pts!=j.player_pts).any():
        raise ValueError("Team/player scoring mismatch")
    opp=t[["game_id","team_id","opp_team_id"]].rename(columns={"team_id":"opp_team_id","opp_team_id":"reciprocal"})
    j=t.merge(opp,on=["game_id","opp_team_id"],how="left")
    if (j.team_id!=j.reciprocal).any():
        raise ValueError("Nonreciprocal opponent")
    j=p.merge(t[keys+["opp_team_id","game_date"]],on=keys,how="left",suffixes=("_p","_t"))
    if (j.opp_team_id_p!=j.opp_team_id_t).any() or (j.game_date_p!=j.game_date_t).any():
        raise ValueError("Player/team date or opponent mismatch")

def main():
    ps,ts,meta=[],[],[]
    for y in (2024,2025,2026,2027):
        p,pm=fetch(y,"player_game_logs")
        t,tm=fetch(y,"team_game_logs")
        check_pair(p,t)
        ps.append(p);ts.append(t);meta.extend([pm,tm])
    ROOT.mkdir(parents=True,exist_ok=True)
    for name,frames in (("players",ps),("teams",ts)):
        df=pd.concat(frames,ignore_index=True)
        df.to_parquet(ROOT/f"{name}_regular.parquet",index=False)
        df.to_csv(ROOT/f"{name}_regular.csv.gz",index=False)
    (ROOT/"normalization.json").write_text(json.dumps({"generated_at":datetime.now(timezone.utc).isoformat(),"status":"ok","sources":meta},indent=2))
    print(json.dumps(meta,indent=2))

if __name__=="__main__":
    main()
