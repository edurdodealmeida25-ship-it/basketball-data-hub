"""Item 3 (parte 2): (a) retorno de jogador central após ausência longa — viés do V7.1 nos companheiros;
(b) cenários de minutos coerentes com 240 por equipe (experimento independente; motores intactos);
(c) estudo de caso Zubac × retorno de Haliburton (IND)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
import injury_ids as I
DATA, OUT = Path("research/data"), Path("research/out")
p = pd.read_parquet(DATA / "players.parquet"); t = pd.read_parquet(DATA / "teams.parquet")
for d in (p, t):
    d["game_date"] = pd.to_datetime(d.game_date).astype("datetime64[ns]"); d["game_id"] = d.game_id.astype(str).str.zfill(10)
    for c in ("player_id", "team_id", "opp_team_id"):
        if c in d: d[c] = pd.to_numeric(d[c]).astype("int64")
B = pd.read_parquet(OUT / "base.parquet")
p = p[p.minutes_numeric > 0]
# ---------- (b) 240 minutos ----------
inj, _ = I.load(); outs = set(zip(inj[inj.status == "out"].date.dt.normalize(), inj[inj.status == "out"].team_id, inj[inj.status == "out"].player_id))
q = p.sort_values(["player_id", "team_id", "season_label", "game_date"]).copy()
q["ewm_min"] = q.groupby(["player_id", "team_id", "season_label"]).minutes_numeric.transform(lambda s: s.ewm(halflife=3, adjust=True).mean().shift())
q["n_prev"] = q.groupby(["player_id", "team_id", "season_label"]).cumcount()
last = q[["player_id", "team_id", "season_label", "game_date", "minutes_numeric"]]
rec = []
for (tid, s), tg in t[t.season_label.isin(["2025-26", "2026-27"])].sort_values("game_date").groupby(["team_id", "season_label"]):
    v = q[(q.team_id == tid) & (q.season_label == s)]
    games = tg[["game_id", "game_date", "min"]].reset_index(drop=True)
    for k in range(10, len(games)):
        g, d = games.game_id[k], games.game_date[k]
        recent = set(games.game_id[k - 10:k])
        seen = v[v.game_id.isin(recent)].player_id.unique()
        # projeção V3 de minutos (EWM meia-vida 3, só jogos anteriores) de cada candidato
        cand = []
        for pid in seen:
            h = v[(v.player_id == pid) & (v.game_date < d)]
            if h.empty: continue
            ew = h.minutes_numeric.ewm(halflife=3, adjust=True).mean().iloc[-1]
            out_ = (d.normalize(), tid, pid) in outs
            act = v[(v.player_id == pid) & (v.game_id == g)].minutes_numeric.sum()
            pres = v[(v.player_id == pid) & v.game_id.isin(recent)].game_id.nunique() / 10
            cand.append((pid, ew, out_, act, len(h), pres))
        if not cand: continue
        C = pd.DataFrame(cand, columns=["pid", "ew", "out", "act", "n", "pres"])
        avail = C[~C.out]
        tot = avail.ew.sum(); team_min = 240.0
        sc = team_min / tot if tot > 0 else 1.0
        rot = avail[avail.pres >= 0.6]; tot_rot = rot.ew.sum()
        for r in avail.itertuples():
            rec.append(dict(season=s, team_id=tid, game_id=g, game_date=d, pid=r.pid, v3=r.ew, esc=r.ew * sc, fator=sc, act=r.act, played=r.act > 0, pres=r.pres, rot=r.pres >= 0.6, tot_rot=tot_rot, team_act=float(games["min"][k]) if "min" in games else 240.0,
                            n_out=int(C.out.sum()), out_min=float(C[C.out].ew.sum()), elig=r.n >= 10, split=split_of(s, d)))
M_ = pd.DataFrame(rec)
M_.to_parquet(OUT / "a3_240.parquet", index=False)
