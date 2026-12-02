"""Item 3 — inteligência de rotação: produção dos companheiros com e sem criadores, finalizadores e reboteiros principais.
Associação, não causalidade: efeitos dentro do mesmo jogador-temporada (efeito fixo), controlando outros desfalques do núcleo,
força defensiva do adversário (pré-jogo) e mando. Ausência = não entrou em quadra e voltou a jogar pelo mesmo time depois
(exclui trocas/dispensas). Estimado em DESENV+VALID; replicado separadamente em cada período."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
DATA, OUT = Path("research/data"), Path("research/out")
p = pd.read_parquet(DATA / "players.parquet"); t = pd.read_parquet(DATA / "teams.parquet")
for d in (p, t):
    d["game_date"] = pd.to_datetime(d.game_date)
    for c in ("player_id", "team_id", "opp_team_id"):
        if c in d: d[c] = pd.to_numeric(d[c]).astype("int64")
    d["game_id"] = d.game_id.astype(str).str.zfill(10)
p = p[p.minutes_numeric > 0]
tt = t[["game_id", "team_id", "fga", "fg3a", "fta", "ast", "reb", "pts", "game_date", "season_label", "opp_team_id", "home"]].rename(
    columns={c: "t_" + c for c in ("fga", "fg3a", "fta", "ast", "reb", "pts")})
# força defensiva pré-jogo do adversário: pontos cedidos por 100 posses na temporada até a véspera
t2 = t.sort_values(["team_id", "game_date"]).copy()
t2["poss_"] = t2.poss
opp = t2[["game_id", "team_id", "pts", "poss_"]].rename(columns={"team_id": "opp_team_id", "pts": "al_pts", "poss_": "al_poss"})
t2 = t2.merge(opp, on=["game_id", "opp_team_id"])
g = t2.groupby(["team_id", "season_label"])
t2["drtg_pre"] = 100 * (g.al_pts.cumsum() - t2.al_pts) / (g.al_poss.cumsum() - t2.al_poss)
drtg = t2[["game_id", "team_id", "drtg_pre"]].rename(columns={"team_id": "opp_team_id", "drtg_pre": "opp_drtg_pre"})
q = p.merge(tt.drop(columns=["game_date", "season_label", "opp_team_id", "home"]), on=["game_id", "team_id"])
rows = []
for (tid, s), tg in ([] if (OUT / "a3_rows.parquet").exists() else []) or tt.sort_values("game_date").groupby(["team_id", "season_label"]):
    v = q[(q.team_id == tid) & (q.season_label == s)]
    games = tg.game_id.tolist()
    pl = {gid: set(x.player_id) for gid, x in v.groupby("game_id")}
    stats = v.set_index(["game_id", "player_id"])
    last_app = v.groupby("player_id").game_date.max()
    cum = {}   # pid -> [n, mins, ast, fga, reb]; totais do time
    tcum = np.zeros(3)
    for k, gid in enumerate(games):
        date = tg.game_date.iloc[k]
        # núcleo antes do jogo
        cand = {pid: c for pid, c in cum.items() if c[0] >= 8 and c[1] / c[0] >= 25}
        key = {}
        if cand and tcum.min() > 0:
            for lab, j in (("criador", 2), ("finalizador", 3), ("reboteiro", 4)):
                pid = max(cand, key=lambda x: cand[x][j]); key[lab] = pid
        playing = pl.get(gid, set())
        out_core = {pid for pid, c in cum.items() if c[0] >= 8 and c[1] / c[0] >= 20 and pid not in playing and last_app[pid] > date}
        for pid in playing:
            r = stats.loc[(gid, pid)]
            rec = dict(game_id=gid, game_date=date, season=s, team_id=tid, player_id=pid, mins=r.minutes_numeric, fga=r.fga, fg3a=r.fg3a, fta=r.fta,
                       usg=r.usg_pct, ast_sh=r.ast / max(r.t_ast, 1), reb_sh=r.reb / max(r.t_reb, 1), fga_sh=r.fga / max(r.t_fga, 1),
                       pts=r.pts, reb=r.reb, ast=r.ast, fg3m=r.fg3m, n_core_out=len(out_core))
            for lab in ("criador", "finalizador", "reboteiro"):
                kp = key.get(lab)
                rec["is_" + lab] = int(kp == pid)
                rec["out_" + lab] = int(kp is not None and kp != pid and kp in out_core)
            rec["own_role"] = next((lab for lab in ("criador", "finalizador", "reboteiro") if key.get(lab) == pid), "outro")
            prior = cum.get(pid)
            rec["mpg_prior"] = prior[1] / prior[0] if prior else np.nan
            rows.append(rec)
        for pid in playing:
            r = stats.loc[(gid, pid)]
            c = cum.setdefault(pid, [0, 0.0, 0.0, 0.0, 0.0]); c[0] += 1; c[1] += r.minutes_numeric; c[2] += r.ast; c[3] += r.fga; c[4] += r.reb
        tcum += [v[v.game_id == gid].ast.sum(), v[v.game_id == gid].fga.sum(), v[v.game_id == gid].reb.sum()]
X = pd.DataFrame(rows) if rows else None
if X is not None:
  X = X.merge(tt[["game_id", "team_id", "opp_team_id", "home"]], on=["game_id", "team_id"]).merge(drtg, on=["game_id", "opp_team_id"], how="left")
  X["split"] = [split_of(s, d) for s, d in zip(X.season, X.game_date)]
  X.to_parquet(OUT / "a3_rows.parquet", index=False)
X = pd.read_parquet(OUT / "a3_rows.parquet")
X["home"] = X.home.map({True: 1.0, False: 0.0})
X = X[(X.mpg_prior >= 15) & (X.own_role == "outro") | (X.mpg_prior >= 15) & X.own_role.ne("outro")]
X["pmin_pts"] = X.pts / X.mins; X["pmin_reb"] = X.reb / X.mins; X["pmin_ast"] = X.ast / X.mins
Y = ["mins", "fga", "fg3a", "fta", "usg", "ast_sh", "reb_sh", "fga_sh", "pmin_pts", "pmin_reb", "pmin_ast", "pts", "reb", "ast"]
def fe_reg(d, y, regs):
    d = d.replace([np.inf, -np.inf], np.nan).dropna(subset=[y] + regs + ["opp_drtg_pre", "home"]).copy()
    grp = d.groupby(["player_id", "season"])
    cols = regs + ["n_core_other", "opp_drtg_pre", "home"]
    Z = d[cols + [y]].astype(float)
    Zd = Z - grp[cols + [y]].transform("mean").astype(float)
    A = Zd[cols].to_numpy(); b = Zd[y].to_numpy()
    beta = np.linalg.lstsq(A, b, rcond=None)[0]
    # IC por bootstrap de datas
    rng = np.random.default_rng(5); dd = d.reset_index(drop=True); Zd = Zd.reset_index(drop=True)
    gi = [v.index.to_numpy() for _, v in dd.groupby("game_date")]
    bs = []
    for _ in range(200):
        ii = np.concatenate([gi[k] for k in rng.integers(0, len(gi), len(gi))])
        bs.append(np.linalg.lstsq(Zd[cols].to_numpy()[ii], Zd[y].to_numpy()[ii], rcond=None)[0])
    bs = np.array(bs)
    return {c: (beta[j], np.quantile(bs[:, j], .025), np.quantile(bs[:, j], .975)) for j, c in enumerate(cols)}, len(d)
res = []
for absent in ("criador", "finalizador", "reboteiro"):
    for split_set, lab in ((["DESENV", "VALID"], "DESENV+VALID"), (["DESENV"], "DESENV"), (["VALID"], "VALID"), (["TESTE"], "TESTE")):
        d = X[X.split.isin(split_set) & (X["is_" + absent] == 0)].copy()
        d["n_core_other"] = d.n_core_out - d["out_" + absent]
        n_abs_games = d[d["out_" + absent] == 1].game_id.nunique()
        for y in Y:
            co, n = fe_reg(d, y, ["out_" + absent])
            b, lo, hi = co["out_" + absent]
            base = d[d["out_" + absent] == 0][y].mean()
            res.append(dict(ausente=absent, periodo=lab, var=y, efeito=b, lo=lo, hi=hi, base=base, n=n, jogos_ausencia=n_abs_games,
                            efeito_outros_desfalques=co["n_core_other"][0]))
R = pd.DataFrame(res); R.to_csv(OUT / "a3_withwithout.csv", index=False)
pd.set_option("display.width", 220)
print(R[R.periodo == "DESENV+VALID"].round(3).to_string())
print(R[R.var.isin(["mins", "fga", "usg", "ast_sh", "reb_sh", "pts"])].pivot_table(index=["ausente", "var"], columns="periodo", values="efeito").round(3))
