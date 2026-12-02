"""Pesquisa BDH — janelas não sobrepostas por jogador (só jogos anteriores) + produção futura observada.
Para cada atuação i (jogador × time × temporada, só quem entrou em quadra):
  SEAS = jogos 0..i-1 · L5 = i-5..i-1 · P10 = i-15..i-6 (10 antes do L5) · F1 = jogo i · F5 = i..i+4 (desfecho)
Também: participação no time (FGA, 3PA, FTA, AST, REB), USG% médio, ausências de companheiros de ≥ 20 min."""
from pathlib import Path
import numpy as np, pandas as pd
DATA, OUT = Path("research/data"), Path("research/out")
C = ["minutes_numeric", "pts", "reb", "ast", "fg3m", "fg3a", "fga", "fgm", "fta", "ftm", "tov", "oreb", "dreb",
     "t_fga", "t_fg3a", "t_fta", "t_ast", "t_reb", "t_fgm", "t_tov", "usg_w"]

def main():
    p = pd.read_parquet(DATA / "players.parquet"); t = pd.read_parquet(DATA / "teams.parquet")
    for d in (p, t):
        d["game_date"] = pd.to_datetime(d.game_date)
    tt = t[["game_id", "team_id", "fga", "fg3a", "fta", "ast", "reb", "fgm", "tov"]].rename(columns=lambda c: c if c in ("game_id", "team_id") else "t_" + c)
    q = p[p.minutes_numeric > 0].merge(tt, on=["game_id", "team_id"], how="left")
    q["usg_w"] = q.usg_pct.fillna(0) * q.minutes_numeric if "usg_pct" in q else 0.0
    q = q.sort_values(["player_id", "season_label", "team_id", "game_date", "game_id"]).reset_index(drop=True)
    g = q.groupby(["player_id", "season_label", "team_id"], sort=False)
    q["i"] = g.cumcount()
    out = q[["game_id", "game_date", "season_label", "player_id", "team_id", "opp_team_id", "i"]].copy()
    cs = g[C].cumsum()
    def win(a, b):   # soma das atuações [i-a, i-b) ; a > b >= 0
        hi = g[C].shift(b).pipe(lambda x: x) if False else None
        s_hi = cs.groupby([q.player_id, q.season_label, q.team_id]).shift(b) if b > 0 else cs
        s_lo = cs.groupby([q.player_id, q.season_label, q.team_id]).shift(a)
        return s_hi.sub(s_lo.fillna(0)) if True else None
    # prior cumulative (excluding current): shift 1
    seas = cs.groupby([q.player_id, q.season_label, q.team_id]).shift(1)
    L5 = seas - cs.groupby([q.player_id, q.season_label, q.team_id]).shift(6).fillna(0)
    P10 = cs.groupby([q.player_id, q.season_label, q.team_id]).shift(6) - cs.groupby([q.player_id, q.season_label, q.team_id]).shift(16).fillna(0)
    F5 = cs.groupby([q.player_id, q.season_label, q.team_id]).shift(-4) - seas.fillna(0)
    for name, W, n in (("S", seas, q.i), ("L5", L5, np.minimum(q.i, 5)), ("P10", P10, np.clip(q.i - 5, 0, 10)), ("F5", F5, 5)):
        for c in C:
            out[f"{name}_{c}"] = W[c] / n if name != "F5" else W[c] / 5
    out["F5_ok"] = g.game_id.shift(-4).notna()
    for c in ["minutes_numeric", "pts", "reb", "ast", "fg3m", "fg3a", "fga", "fta", "usg_pct", "plus_minus"]:
        if c in q: out["F1_" + c] = q[c]
    # companheiros de rotação (≥ 20 min/jogo na temporada até a véspera) ausentes neste jogo, no L5 e no P10
    tg = t[["game_id", "team_id", "game_date", "season_label"]].sort_values(["team_id", "game_date"]).reset_index(drop=True)
    tg["k"] = tg.groupby(["team_id", "season_label"]).cumcount()
    q2 = q.merge(tg[["game_id", "team_id", "k"]], on=["game_id", "team_id"])
    mpg_prior = (q2.groupby(["player_id", "season_label", "team_id"]).minutes_numeric.cumsum() - q2.minutes_numeric) / q2.i.replace(0, np.nan)
    q2["mpg_prior"] = mpg_prior
    rows = []
    for (tid, s), v in q2.groupby(["team_id", "season_label"]):
        ks = tg[(tg.team_id == tid) & (tg.season_label == s)].set_index("k").game_id
        played = {k: set(x.player_id) for k, x in v.groupby("k")}
        mpg_at = {k: dict(zip(x.player_id, x.mpg_prior)) for k, x in v.groupby("k")}
        last_mpg = {}
        core_hist = {}
        for k in sorted(ks.index):
            core = {pid for pid, m in last_mpg.items() if m >= 20}
            miss_now = core - played.get(k, set())
            rows.append(dict(game_id=ks[k], team_id=tid, k=k, core_n=len(core), core_out_now=len(miss_now),
                             core_out_min=sum(last_mpg[p_] for p_ in miss_now), out_ids=",".join(map(str, sorted(miss_now)))))
            for pid, m in mpg_at.get(k, {}).items():
                pass
            for pid in played.get(k, set()):
                # média de minutos até ESTE jogo inclusive (para o próximo jogo)
                x = v[(v.k == k) & (v.player_id == pid)]
                pm = x.mpg_prior.iloc[0]; mi = x.minutes_numeric.iloc[0]; i = x.i.iloc[0]
                last_mpg[pid] = ((0 if pd.isna(pm) else pm * i) + mi) / (i + 1)
    A = pd.DataFrame(rows)
    A.to_parquet(OUT / "team_absences.parquet", index=False)
    out.to_parquet(OUT / "windows.parquet", index=False)
    print(len(out), len(A))

if __name__ == "__main__":
    main()
