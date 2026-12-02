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
# ---------- (a) retornos ----------
ev = []
for (tid, s), tg in t.sort_values("game_date").groupby(["team_id", "season_label"]):
    games = tg.game_id.tolist(); v = p[(p.team_id == tid) & (p.season_label == s)]
    pl = {g: set(x.player_id) for g, x in v.groupby("game_id")}
    mins = v.groupby(["player_id", "game_id"]).minutes_numeric.sum()
    hist = {}
    for k, g in enumerate(games):
        for pid in pl.get(g, set()):
            h = hist.setdefault(pid, [])
            if h and k - h[-1][0] - 1 >= 5:   # voltou depois de ≥ 5 jogos do time sem entrar
                prev = [mm for _, mm in h[-15:]]
                if len(prev) >= 8 and np.mean(prev) >= 25:
                    ev.append(dict(team_id=tid, season=s, player_id=pid, k_return=k, missed=k - h[-1][0] - 1, mpg_before=np.mean(prev), ret_game=g,
                                   window=games[k:k + 5]))
            h.append((k, mins.get((pid, g), 0)))
E = pd.DataFrame(ev)
rows = []
for e in E.itertuples():
    tm = B[(B.team_id == e.team_id) & B.game_id.isin(e.window) & (B.player_id != e.player_id)]
    for j, g in enumerate(e.window):
        x = tm[tm.game_id == g]
        for m in ["pts", "reb", "ast", "fg3m"]:
            for r in x.itertuples():
                rows.append(dict(season=e.season, ev=f"{e.player_id}-{e.ret_game}", j=j, metric=m, res=getattr(r, m) - getattr(r, f"v71_mean_{m}"),
                                 rel=(getattr(r, m) - getattr(r, f"v71_mean_{m}")) / max(getattr(r, f"v71_mean_{m}"), .5),
                                 v71=getattr(r, f"v71_mean_{m}"), split=r.split, game_date=r.game_date, min_res=r.minutes_numeric - r.v3_min))
RR = pd.DataFrame(rows)
RR = RR[RR.v71.notna()]
out = []
for (sp, m), v in RR.groupby([np.where(RR.split == "DESENV", "DESENV", np.where(RR.split == "VALID", "VALID", "TESTE+PROSP")), "metric"]):
    a = fast_boot_mean(v.res.to_numpy(), v.ev.to_numpy()); b = fast_boot_mean(v.min_res.to_numpy(), v.ev.to_numpy())
    allv = B[B.split.isin([sp] if sp != "TESTE+PROSP" else ["TESTE", "PROSP"])]
    out.append(dict(split=sp, metric=m, eventos=v.ev.nunique(), n=len(v), residuo=a[0], lo=a[1], hi=a[2], residuo_min=b[0], min_lo=b[1], min_hi=b[2],
                    residuo_geral=float((allv[m] - allv[f"v71_mean_{m}"]).mean())))
pd.DataFrame(out).to_csv(OUT / "a3_returns.csv", index=False)
print(pd.DataFrame(out).round(3).to_string())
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
            cand.append((pid, ew, out_, act, len(h)))
        if not cand: continue
        C = pd.DataFrame(cand, columns=["pid", "ew", "out", "act", "n"])
        avail = C[~C.out]
        tot = avail.ew.sum(); team_min = 240.0
        sc = team_min / tot if tot > 0 else 1.0
        for r in avail.itertuples():
            rec.append(dict(season=s, team_id=tid, game_id=g, game_date=d, pid=r.pid, v3=r.ew, esc=r.ew * sc, fator=sc, act=r.act, played=r.act > 0,
                            n_out=int(C.out.sum()), out_min=float(C[C.out].ew.sum()), elig=r.n >= 10, split=split_of(s, d)))
M_ = pd.DataFrame(rec)
M_.to_parquet(OUT / "a3_240.parquet", index=False)
res = []
for (sp), v in M_.groupby("split"):
    for lab, msk in (("todos os candidatos não-OUT", np.ones(len(v), bool)), ("quem jogou", v.played.to_numpy()), ("elegíveis V3 que jogaram", (v.played & v.elig).to_numpy()),
                     ("jogos com desfalque OUT ≥ 20 min", (v.out_min >= 20).to_numpy() & v.played.to_numpy())):
        x = v[msk]
        a = fast_boot_mean((np.abs(x.esc - x.act) - np.abs(x.v3 - x.act)).to_numpy(), x.game_date.to_numpy())
        res.append(dict(split=sp, grupo=lab, n=len(x), mae_v3=float(np.abs(x.v3 - x.act).mean()), mae_240=float(np.abs(x.esc - x.act).mean()), d=a[0], lo=a[1], hi=a[2],
                        soma_v3_media=float(v.groupby("game_id").v3.sum().mean()), fator_medio=float(v.fator.mean())))
pd.DataFrame(res).to_csv(OUT / "a3_240.csv", index=False)
print(pd.DataFrame(res).round(3).to_string())
