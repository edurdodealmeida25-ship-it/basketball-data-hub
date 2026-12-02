"""Item 1 — destaques históricos por dimensão da inteligência contextual (taxa real × esperada pelo motor)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
OUT = Path("research/out")
S = pd.read_parquet(OUT / "a12_selected.parquet")
B = pd.read_parquet(OUT / "base_full.parquet", columns=["game_id", "player_id", "pace_fac", "sim_pts", "sim_reb", "sim_ast", "sim_fg3m", "h2h_pts", "h2h_reb", "h2h_ast", "h2h_fg3m"])
RD = pd.read_parquet(OUT / "redis_declared.parquet")[["game_id", "player_id", "redis_min_decl", "n_out_decl"]]
X = S.merge(B, on=["game_id", "player_id"], how="left").merge(RD, on=["game_id", "player_id"], how="left")
sg = np.where(X.side == "Over", 1, -1)
X["Força da convergência"] = pd.cut(X.score, [0.5, 0.75, 1.0, 1.5, 99], right=False, labels=["0,50–0,74", "0,75–0,99", "1,00–1,49", "≥ 1,50"]).astype(str)
X["Origem da tendência (L5 × temporada)"] = X.form_kind.str.replace(r"combinada.*", "combinada", regex=True)
X["Concessão defensiva (ranking do adversário)"] = np.where(X.oc_kind == "função", "por função (peso 0,5)",
    np.where((X.side == "Over") & (X.oc_rank <= 5) | (X.side == "Under") & (X.oc_rank >= 26), "extremo (top/bottom 5)", "moderado (6º–10º / 21º–25º)"))
X["Potencial coletivo (ritmo esperado)"] = np.where((X.pace_fac - 1) * sg > 0.01, "a favor do lado", np.where((X.pace_fac - 1) * sg < -0.01, "contra o lado", "neutro"))
sim = np.select([X.metric == k for k in ["pts", "reb", "ast", "fg3m"]], [X.sim_pts, X.sim_reb, X.sim_ast, X.sim_fg3m])
X["Histórico comparável (adversários parecidos)"] = np.where(np.isnan(sim) | (sim == 0), "sem amostra", np.where(sim * sg > 0, "concorda", "discorda"))
X["Minutos L5 × temporada"] = np.where((X.l5_min - X.s_min) * sg >= 2, "minutos a favor (≥ 2)", np.where((X.l5_min - X.s_min) * sg <= -2, "minutos contra", "estáveis"))
X["Disponibilidade (boletim histórico)"] = np.where(X.split.isin(["DESENV"]), "sem boletim arquivado", np.where(X.n_out_decl.fillna(0) > 0, "time com desfalque OUT declarado", "sem desfalque declarado"))
X["Classe"] = np.where(X.klass == "Convergência forte", "principal (forte)", "secundário (moderada)")
dims = ["Classe", "Força da convergência", "Origem da tendência (L5 × temporada)", "Minutos L5 × temporada", "Concessão defensiva (ranking do adversário)",
        "Potencial coletivo (ritmo esperado)", "Histórico comparável (adversários parecidos)", "Disponibilidade (boletim histórico)"]
rows = []
X["per"] = np.where(X.split == "DESENV", "DESENV", np.where(X.split == "VALID", "VALID", np.where(X.split == "TESTE", "TESTE", "PROSP")))
for dim in dims:
    for (per, side, lev), v in X[X.per != "PROSP"].groupby(["per", "side", dim]):
        n = len(v); h = int(v.hit.sum()); lo, hi = wilson(h, n)
        rows.append(dict(dim=dim, periodo=per, lado=side, nivel=lev, n=n, acertos=h, taxa=h / n, lo=lo, hi=hi, esperado=v.chance.mean(), dif=h / n - v.chance.mean()))
R = pd.DataFrame(rows); R.to_csv(OUT / "a1_groups.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400)
print(R[R.n >= 15].round(3).to_string())
