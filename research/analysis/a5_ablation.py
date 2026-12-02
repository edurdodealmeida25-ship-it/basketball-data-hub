"""Item 5 — contribuição incremental dos indicadores (ablação), em dados não usados no ajuste.
Alvo: produção real. Referência: V7.1 média (congelado). Cada grupo entra como correção linear (ridge) do resíduo do V7.1,
ajustada em DESENV (2024-25) → avaliada na VALID; reajustada em DESENV+VALID → avaliada no TESTE.
Critério fixado antes: grupo 'útil' se reduz o erro com IC 95% < 0 na VALID **e** mantém o sinal no TESTE e ≥ 0,5% do erro.
População: leituras da cadeia (≥ 15 min/jogo, métricas analisadas pelo relatório)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
import injury_ids as I
sys.path.insert(0, "/tmp/claude-0/engine")
from challengers import model as md
OUT = Path("research/out")
B = pd.read_parquet(OUT / "base_full.parquet")
C = pd.read_parquet(OUT / "chain.parquet")
W = pd.read_parquet(OUT / "windows.parquet")[["game_id", "player_id", "S_minutes_numeric", "L5_minutes_numeric", "P10_minutes_numeric"]]
key = ["game_id", "player_id"]
# rotação pré-jogo: minutos/jogo de companheiros (≥ 15 min) listados OUT no boletim das ~17h ET
inj, _ = I.load()
p = pd.read_parquet("research/data/players.parquet"); p["player_id"] = pd.to_numeric(p.player_id).astype("int64"); p["team_id"] = pd.to_numeric(p.team_id).astype("int64")
p["game_date"] = pd.to_datetime(p.game_date).astype("datetime64[ns]")
p = p.sort_values("game_date")
cm = p.groupby(["player_id", "team_id", "season_label"]).minutes_numeric.cumsum(); cn = p.groupby(["player_id", "team_id", "season_label"]).cumcount() + 1
p["mpg_thru"] = cm / cn
out_ = inj[inj.status == "out"].assign(date=lambda x: x.date.astype("datetime64[ns]")).sort_values("date")
mm = pd.merge_asof(out_, p[["game_date", "player_id", "team_id", "mpg_thru"]].sort_values("game_date"), left_on="date", right_on="game_date",
                   by=["player_id", "team_id"], direction="backward", allow_exact_matches=False)
mm = mm[mm.mpg_thru >= 15]
rep_out = mm.groupby(["date", "team_id"]).mpg_thru.sum().rename("rep_out_min").reset_index()
X = C.merge(B[key + ["season_label", "r_tsa", "r_fga", "r_fg3a", "r_reb", "r_ast", "rP10_tsa", "rP10_fg3a", "rP10_reb", "rP10_ast",
                     "min_L5", "min_seas", "pace_fac", "opp_pace", "lg_pace", "pace_sh", "dfac_pts", "dfac_reb", "dfac_ast", "dfac_fg3m", "dfac_fg3a",
                     "func40_pts", "func40_reb", "func40_ast", "func40_fg3m", "sim_pts", "sim_reb", "sim_ast", "sim_fg3m",
                     "h2h_pts", "h2h_reb", "h2h_ast", "h2h_fg3m", "redis_min_or", "rel_tsa_or", "rel_ast_or", "rel_reb_or", "usg_e10"]], on=key, how="left")
X = X.merge(rep_out, left_on=["game_date", "team_id"], right_on=["date", "team_id"], how="left").drop(columns=["date"])
X["rep_out_min"] = X.rep_out_min.fillna(0)
X = X[X.split.isin(["DESENV", "VALID", "TESTE"]) & X.v71_mean.notna()].reset_index(drop=True)
def feats(d, m):
    v = d.v71_mean
    rate = {"pts": "tsa", "fg3m": "fg3a"}.get(m, m)
    G = {
        "Produção histórica (temporada, L5, 10 anteriores)": pd.DataFrame({"s": d.s_avg - v, "l5": d.l5_avg - v, "p10": d.prev10.fillna(d.s_avg) - v}),
        "Minutos e volume (tendência)": pd.DataFrame({"dmin": (d.l5_min - d.s_min) * v / d.s_min.clip(lower=1), "v3min": d.v3_min - d.s_min,
                                                      "dvol": (d["r_" + rate] - d["rP10_" + rate]).fillna(0) * d.v3_min}),
        "Concessão coletiva": pd.DataFrame({"dfac": (d["dfac_" + m] - 1) * v}),
        "Concessão por posição/função usada no relatório": pd.DataFrame({"oc": (d.oc_ratio.fillna(1) - 1) * v, "oc_pos": ((d.oc_ratio.fillna(1) - 1) * v).where(d.oc_kind == "posição", 0)}),
        "Concessão por função (motor, encolhida)": pd.DataFrame({"func": d["func40_" + m].fillna(0) * v}),
        "Potencial coletivo (ritmo esperado)": pd.DataFrame({"pace": (d.pace_fac - 1) * v, "fg3a_env": (d.dfac_fg3a - 1) * v if m in ("pts", "fg3m") else 0 * v}),
        "Histórico comparável (adversários parecidos, confronto direto)": pd.DataFrame({"sim": d["sim_" + m].fillna(0), "h2h": d["h2h_" + m].fillna(0)}),
        "Rotação pré-jogo (desfalques no boletim)": pd.DataFrame({"rep": d.rep_out_min / 240 * v}),
        "Classificação contextual (pontuações si/sa)": pd.DataFrame({"si": d.si * v / 10, "sa": d.sa * v / 10}),
        "Rotação real (teto: usa quem de fato jogou)": pd.DataFrame({"or_min": d.redis_min_or.fillna(0) * v / d.v3_min.clip(lower=1),
                                                                     "or_rel": d[{"ast": "rel_ast_or", "reb": "rel_reb_or"}.get(m, "rel_tsa_or")].fillna(0) * v}),
    }
    return {k: g.astype(float).fillna(0) for k, g in G.items()}
rows = []; corr_out = []
for m in md.M:
    d = X[X.metric == m].reset_index(drop=True)
    y = d.actual.to_numpy(float); base = d.v71_mean.to_numpy(float); r = y - base
    G = feats(d, m)
    allg = [k for k in G if not k.startswith("Rotação real")]
    configs = {k: [k] for k in G}
    configs["Todos (sem teto)"] = allg
    for k in allg:
        configs["Todos menos: " + k] = [x for x in allg if x != k]
    for target, fit in (("VALID", d.split == "DESENV"), ("TESTE", d.split.isin(["DESENV", "VALID"]))):
        tm = (d.split == target).to_numpy(); fit = fit.to_numpy()
        e0 = np.abs(base[tm] - y[tm]); s0 = (base[tm] - y[tm]) ** 2; dts = d.game_date.to_numpy()[tm]
        preds = {}
        for name, gs in configs.items():
            Z = pd.concat([G[g] for g in gs], axis=1).to_numpy(float)
            mdl = md.fit_lin(Z[fit], r[fit], alpha=10.0)
            pr = np.clip(base + md.pred_lin(mdl, Z) - mdl["b0"] + 0.0, 0, None)  # só a correção dos indicadores (sem re-centrar o viés)
            preds[name] = pr
            e1 = np.abs(pr[tm] - y[tm]); s1 = (pr[tm] - y[tm]) ** 2
            dm = fast_boot_mean(e1 - e0, dts); dr = fast_boot_mean(s1 - s0, dts)
            rows.append(dict(metric=m, split=target, config=name, mae_base=e0.mean(), d_mae=dm[0], lo=dm[1], hi=dm[2], pct=100 * dm[0] / e0.mean(),
                             d_mse=dr[0], mse_lo=dr[1], mse_hi=dr[2], n=int(tm.sum())))
    # redundância: correlação entre os sinais dos grupos (1ª coluna de cada um), na DESENV+VALID
    Z = pd.DataFrame({k: g.iloc[:, 0] for k, g in G.items()})[d.split.isin(["DESENV", "VALID"]).to_numpy()]
    cc = Z.corr().stack().reset_index(); cc.columns = ["a", "b", "r"]; cc["metric"] = m; corr_out.append(cc)
R = pd.DataFrame(rows); R.to_csv(OUT / "a5_ablation.csv", index=False)
pd.concat(corr_out).to_csv(OUT / "a5_corr.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 60)
print(R[~R.config.str.startswith("Todos menos")].pivot_table(index=["metric", "config"], columns="split", values="pct").round(2))
print(R[~R.config.str.startswith("Todos menos")][["metric", "split", "config", "d_mae", "lo", "hi", "pct", "n"]].round(4).to_string())
# ---------------- rotação pré-jogo com status DECLARADO (boletim só existe a partir de 2025-26) ----------------
RD = pd.read_parquet(OUT / "redis_declared.parquet")
X2 = X.merge(RD.drop(columns=["season_label", "played"]), on=["game_id", "team_id", "player_id"], how="left", suffixes=("", "_rd"))
rows2 = []
for m in md.M:
    d = X2[(X2.metric == m) & X2.split.isin(["VALID", "TESTE"])].reset_index(drop=True)
    y = d.actual.to_numpy(float); base = d.v71_mean.to_numpy(float); r = y - base; v = d.v71_mean
    rel = {"ast": "rel_ast", "reb": "rel_reb"}.get(m, "rel_tsa")
    G = {"Rotação pré-jogo (boletim, método do motor)": pd.DataFrame({"min": d.redis_min_decl.fillna(0) * v / d.v3_min.clip(lower=1), "rel": d[rel + "_decl"].fillna(0) * v}),
         "Rotação real (teto)": pd.DataFrame({"min": d.redis_min_or_rd.fillna(0) * v / d.v3_min.clip(lower=1) if "redis_min_or_rd" in d else d.redis_min_or.fillna(0) * v / d.v3_min.clip(lower=1),
                                              "rel": d[rel + "_or_rd" if rel + "_or_rd" in d else rel + "_or"].fillna(0) * v})}
    for target, fit, tm in (("VALID 2ª metade (fev–abr/2026)", (d.split == "VALID") & (d.game_date < "2026-02-01"), (d.split == "VALID") & (d.game_date >= "2026-02-01")),
                            ("TESTE", d.split == "VALID", d.split == "TESTE")):
        fit, tm = fit.to_numpy(), tm.to_numpy()
        e0 = np.abs(base[tm] - y[tm]); dts = d.game_date.to_numpy()[tm]
        for name, Z in G.items():
            Z = Z.astype(float).fillna(0).to_numpy()
            mdl = md.fit_lin(Z[fit], r[fit], alpha=10.0)
            pr = np.clip(base + md.pred_lin(mdl, Z) - mdl["b0"], 0, None)
            e1 = np.abs(pr[tm] - y[tm]); dm = fast_boot_mean(e1 - e0, dts)
            sub = np.abs(Z[tm, 0]) > 0.01
            dsub = fast_boot_mean((e1 - e0)[sub], dts[sub]) if sub.sum() > 30 else (np.nan,) * 4
            rows2.append(dict(metric=m, split=target, config=name, d_mae=dm[0], lo=dm[1], hi=dm[2], pct=100 * dm[0] / e0.mean(), n=int(tm.sum()),
                              n_afetados=int(sub.sum()), d_mae_afetados=dsub[0], lo_af=dsub[1], hi_af=dsub[2]))
R2 = pd.DataFrame(rows2); R2.to_csv(OUT / "a5_rotation_declared.csv", index=False)
print(R2.round(4).to_string())
