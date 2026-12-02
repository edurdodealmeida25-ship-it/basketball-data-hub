"""Itens 1 e 2 — desempenho histórico da cadeia (classe → regra de seleção) e separação motor × seleção."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
OUT = Path("research/out"); LINES = np.arange(0, 61) + 0.5
C = pd.read_parquet(OUT / "chain.parquet")
C["hit"] = np.where(C.side == "Over", C.actual > C.line, np.where(C.side == "Under", C.actual < C.line, np.nan))
C["err71"] = C.v71_mean - C.actual
C["errv3"] = C.v3 - C.actual
S = C[C.selected].copy()
S["principal"] = S.klass == "Convergência forte"
res = {}
def summ(d, by):
    out = []
    for k, v in d.groupby(by):
        n = len(v); h = int(v.hit.sum()); lo, hi = wilson(h, n)
        e = fast_boot_mean((v.hit - v.chance).to_numpy(float), v.game_date.to_numpy(), reps=400)
        out.append(dict(zip(by if isinstance(by, list) else [by], k if isinstance(k, tuple) else (k,)), n=n, acertos=h, taxa=h / n, ic_lo=lo, ic_hi=hi,
                        esperado=v.chance.mean(), dif=e[0], dif_lo=e[1], dif_hi=e[2], brier=float(((v.chance - v.hit) ** 2).mean())))
    return pd.DataFrame(out)
SP = S[S.split.isin(["DESENV", "VALID", "TESTE", "PROSP"])]
res["sel_split"] = summ(SP, ["split"])
res["sel_side"] = summ(SP, ["split", "side"])
res["sel_class"] = summ(SP, ["split", "principal"])
res["sel_metric"] = summ(SP, ["split", "metric", "side"])
SP2 = SP.assign(band=pd.cut(SP.chance, [.55, .58, .61, .64, .672], labels=["55–58%", "58–61%", "61–64%", "64–67%"]))
res["sel_band"] = summ(SP2, ["split", "band"])
SP3 = SP.assign(origem=SP.form_kind.str.replace(r"combinada.*", "combinada", regex=True))
res["sel_origin"] = summ(SP3, ["split", "side", "origem"])
SP4 = SP.assign(def_grupo=SP.oc_kind.fillna("sem"))
res["sel_def"] = summ(SP4, ["split", "def_grupo"])
# --- separação motor × seleção ---------------------------------------------------------------
# (a) viés da média do V7.1 por classe/direção (todas as leituras, não só selecionadas)
rows = []
for (sp, kl, dr), v in C[C.split.isin(["DESENV", "VALID", "TESTE"])].groupby(["split", "klass", "direction"]):
    if len(v) < 30: continue
    b = fast_boot_mean((v.err71 / v.v71_mean.clip(lower=.5)).to_numpy(float), v.game_date.to_numpy(), reps=300)
    rows.append(dict(split=sp, klass=kl, direction=dr, n=len(v), vies_rel=b[0], lo=b[1], hi=b[2], vies_abs=v.err71.mean(), mae=v.err71.abs().mean()))
res["bias_class"] = pd.DataFrame(rows)
# (b) mesma regra de linha (55–67%) aplicada SEM a classe: todas as leituras com direção dada pelo lado → mostra se a classe agrega
P = {m: np.load(OUT / f"probs_{m}.npy") for m in ["pts", "reb", "ast", "fg3m"]}
def rule_line(po, side):
    ch = po if side == "Over" else 1 - po
    ok = (ch >= .55) & (ch <= .85) & (np.ceil(100 / np.maximum(ch, 1e-9)) / 100 >= 1.5)
    if not ok.any(): return np.nan, np.nan
    i = np.where(ok)[0]; k = i[np.argmax(ch[i])]; return LINES[k], ch[k]
alt = []
for r in C[C.split.isin(["DESENV", "VALID", "TESTE"]) & (C.s_min >= 20)].itertuples():
    po = P[r.metric][r.idx]
    for side in ("Over", "Under"):
        L, ch = rule_line(po, side)
        if np.isfinite(L):
            alt.append((r.split, r.metric, side, r.klass, r.direction, L, ch, (r.actual > L) if side == "Over" else (r.actual < L), r.game_date,
                        (side == "Over" and r.direction == "alta") or (side == "Under" and r.direction == "baixa")))
A = pd.DataFrame(alt, columns=["split", "metric", "side", "klass", "direction", "line", "chance", "hit", "game_date", "aligned"])
A["grupo"] = np.where(A.klass.isin(["Convergência forte", "Convergência moderada"]) & A.aligned, "selecionável (convergência na direção)",
             np.where(A.aligned, "mesma direção, sem convergência", np.where(A.direction.isin(["alta", "baixa"]), "contra a direção da leitura", "estabilidade/sem direção")))
res["rule_nofilter"] = summ(A, ["split", "side", "grupo"])
A.to_parquet(OUT / "a12_rule_all.parquet", index=False)
# (c) alternativa de linha: mediana do V7.1 (linha = mediana ± 0,5 no lado da direção) — independe da faixa 55–67%
for k, v in res.items():
    v.to_csv(OUT / f"a12_{k}.csv", index=False)
S.to_parquet(OUT / "a12_selected.parquet", index=False)
pd.set_option("display.width", 250)
for k in ["sel_split", "sel_side", "sel_class", "sel_band", "sel_metric", "sel_origin", "sel_def", "rule_nofilter"]:
    print("==", k); print(res[k].round(3).to_string())
print(res["bias_class"].round(3).to_string())
