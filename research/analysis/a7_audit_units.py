"""Item 7 — protótipo de auditoria em unidades da métrica (Shapley sobre minutos × volume × eficiência), separando
erro do motor (real − média V7.1) e margem da cadeia (média V7.1 − linha escolhida). Só pesquisa: a auditoria de produção não muda."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
OUT = Path("research/out")
S = pd.read_csv("/tmp/claude-0/r/sel.csv")
B = pd.read_parquet(OUT / "base_full.parquet")
B = B[B.game_date.isin(pd.to_datetime(S.target_date.unique()))]
rows = []
def shap3(a, b):   # a = (x1,x2,x3) previsto, b = realizado; contribuições de Shapley em unidades do produto
    import itertools
    n = 3; out = np.zeros(3)
    for i in range(n):
        others = [j for j in range(n) if j != i]
        for k in range(n):
            for comb in itertools.combinations(others, k):
                w = np.math.factorial(k) * np.math.factorial(n - k - 1) / np.math.factorial(n) if hasattr(np, "math") else None
                import math; w = math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n)
                def val(sset):
                    return np.prod([b[j] if j in sset else a[j] for j in range(n)])
                out[i] += w * (val(set(comb) | {i}) - val(set(comb)))
    return out
for r in S.itertuples():
    x = B[(B.player_id == r.player_id) & (B.game_date == pd.Timestamp(r.target_date))]
    if x.empty:
        rows.append(dict(player=r.player, metric=r.metric, side=r.side, line=r.line, real=r.real, nota="sem linha no replay")); continue
    x = x.iloc[0]; m = r.metric
    mean = x[f"v71_mean_{m}"]; mp = x.v3_min; ma = x.minutes_numeric
    if m == "pts":
        vp, va = x.r_tsa, (x.fga + .44 * x.fta) / max(ma, 1e-9)
        ep, ea = mean / max(mp * vp, 1e-9), x.pts / max(x.fga + .44 * x.fta, 1e-9)
        labs = ["minutos", "volume (arremessos/min)", "eficiência (pts/arremesso)"]
    elif m == "fg3m":
        vp, va = x.r_fg3a, x.fg3a / max(ma, 1e-9)
        ep, ea = mean / max(mp * vp, 1e-9), x.fg3m / max(x.fg3a, 1e-9)
        labs = ["minutos", "volume (3PA/min)", "eficiência (3P%)"]
    else:
        vp, va = mean / max(mp, 1e-9), x[m] / max(ma, 1e-9); ep = ea = 1.0
        labs = ["minutos", f"taxa por minuto (proxy de participação: {'rebotes' if m == 'reb' else 'assistências'} disponíveis não medidos)", "—"]
    c = shap3((mp, vp, ep), (ma, va, ea))
    eng = x[m] - mean
    sign = 1 if r.side == "Over" else -1
    against = [(lab, v) for lab, v in zip(labs, c) if v * sign < 0]
    main = max(against, key=lambda t: abs(t[1]))[0] if against else "—"
    rows.append(dict(data=r.target_date, jogador=r.player, metrica=m, lado=r.side, linha=r.line, prob=r.chance, real=x[m], media_v71=round(mean, 2),
                     erro_motor=round(eng, 2), margem_cadeia=round(sign * (mean - r.line), 2), min_proj=round(mp, 1), min_real=round(ma, 1),
                     c_min=round(c[0], 2), c_vol=round(c[1], 2), c_eff=round(c[2], 2), fator_principal=main if r.resultado == "não bateu" else "—",
                     resultado=r.resultado, erro_motor_maior_que_margem=bool(abs(eng) > abs(mean - r.line) and np.sign(eng) != sign)))
A = pd.DataFrame(rows); A.to_csv(OUT / "a7_audit_units.csv", index=False)
pd.set_option("display.width", 250)
print(A.to_string())
miss = A[A.resultado == "não bateu"]
print(miss.fator_principal.value_counts())
print("erro médio do motor (real − média V7.1) Over/Under:", A.groupby("lado").erro_motor.mean().round(2).to_dict(), "| margem média:", A.groupby("lado").margem_cadeia.mean().round(2).to_dict())
