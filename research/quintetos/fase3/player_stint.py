"""Fase 3 — estatísticas por jogador e por stint (derivadas do pbp ESPN + mapa evento→stint da reconstrução).
Mesmas regras de atribuição das contagens individuais da reconstrução (reconstruct.game_rows), por stint.
FGA/3PA individuais já descontam os heaves da regra oficial (2025-26 em diante); pontos pelo valor do evento.
Uso: python player_stint.py --data ../data --rec ../out/rec --out data
"""
import argparse, sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reconstruct as rc  # noqa: E402

COLS = ["fga", "fg3a", "fta", "pts", "ast", "oreb", "dreb", "tov"]


def season(data, rec, out, sn):
    rd = lambda n: pd.read_csv(Path(data) / n, dtype=str, keep_default_na=False, na_values=[""])
    plays, box = rd(f"plays_{sn}.csv.gz"), rd(f"box_{sn}.csv.gz")
    plays["_ord"] = np.arange(len(plays))
    pm = pd.read_csv(Path(rec) / f"play_stint_{sn}.csv.gz", dtype={"game_id": str})
    plays = plays.iloc[pm.ord.to_numpy()].copy()
    plays["period_m"] = pm.period.to_numpy(); plays["stint"] = pm.stint.to_numpy()
    for c in ("scoring", "shooting"):
        plays[c] = pd.to_numeric(plays[c], errors="coerce").fillna(0).astype(int)
    box["athlete"] = box.athlete.map(rc.s); box["team_id"] = box.team_id.map(rc.s)
    roster = {(g, a): t for g, a, t in zip(box.game_id, box.athlete, box.team_id)}
    regra = sn >= "2025-26"
    acc = {}
    for r in plays.to_dict("records"):
        for c in ("p1", "p2"):
            r[c] = rc.s(r[c])
        r["period"] = int(r["period_m"])
        k = rc.classify(r)
        if k["sub"]:
            continue
        g = r["game_id"]; key = (g, r["period"], int(r["stint"]))

        def add(a, c, v=1):
            if a and (g, a) in roster and v:
                d = acc.setdefault(key + (a,), dict.fromkeys(COLS, 0)); d[c] += v
        if k["fg"]:
            r["_rem"] = rc.clock_rem(r.get("clock_value"), r.get("clock"))
            hv = int(regra and rc.heave_rule(r))
            th = rc.is_three(r)
            add(r["p1"], "fga", 1 - hv); add(r["p1"], "fg3a", int(th) - (hv if th else 0))
            if r["scoring"] == 1:
                v = pd.to_numeric(r.get("value"), errors="coerce")
                add(r["p1"], "pts", int(v) if v in (2, 3) else (3 if th else 2))
                if r["p2"] and "assist" in str(r["text"]).lower():
                    add(r["p2"], "ast")
        elif k["ft"]:
            add(r["p1"], "fta")
            if r["scoring"] == 1:
                add(r["p1"], "pts")
        elif k["reb"] and r["p1"]:
            add(r["p1"], "oreb" if "offensive" in str(r["type"]).lower() else "dreb")
        elif k["tov"]:
            add(r["p1"], "tov")
    rows = [dict(game_id=k[0], period=k[1], stint=k[2], athlete=k[3], **v) for k, v in acc.items()]
    df = pd.DataFrame(rows).sort_values(["game_id", "period", "stint", "athlete"])
    df.to_csv(Path(out) / f"player_stint_{sn}.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    print(sn, len(df), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--rec", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--seasons", default="2023-24,2024-25,2025-26,2026-27")
    z = ap.parse_args()
    Path(z.out).mkdir(parents=True, exist_ok=True)
    for sn in z.seasons.split(","):
        season(z.data, z.rec, z.out, sn)
