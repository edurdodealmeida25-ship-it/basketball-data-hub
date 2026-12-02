"""Gera o relatório HTML de experimentos (pesquisa; nada aqui altera a operação)."""
import json, math
from pathlib import Path
import numpy as np, pandas as pd
O = Path("research/out")
def f1(x, d=1): return "—" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:.{d}f}".replace(".", ",")
def pc(x, d=1): return "—" if x is None or not np.isfinite(x) else f"{100*x:.{d}f}%".replace(".", ",")
def pp(x, d=1): return "—" if x is None or not np.isfinite(x) else f"{100*x:+.{d}f} pp".replace(".", ",")
def sg(x, d=2): return "—" if x is None or not np.isfinite(x) else f"{x:+.{d}f}".replace(".", ",")
PER = {"DESENV": "Desenvolvimento 2024-25", "VALID": "Validação 2025-26", "TESTE": "Teste 2026-27 (até 28/11)", "PROSP": "Replay 29/11–01/12"}
MET = {"pts": "Pontos", "reb": "Rebotes", "ast": "Assistências", "fg3m": "Cestas de 3"}
def table(head, rows, cls=""):
    h = "".join(f"<th>{x}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td data-l='{head[i]}'>{c}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<div class='scroll'><table class='{cls}'><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>"
def tone(d, lo=None, hi=None, good_neg=False):
    if d is None or not np.isfinite(d): return ""
    sig = lo is not None and hi is not None and (lo > 0 or hi < 0)
    good = d < 0 if good_neg else d > 0
    return ("pos" if good else "neg") + (" sig" if sig else "")
# ---------------- dados ----------------
sel = pd.read_csv(O / "a12_sel_split.csv")
side = pd.read_csv(O / "a12_sel_side.csv")
klass = pd.read_csv(O / "a12_sel_class.csv")
metric = pd.read_csv(O / "a12_sel_metric.csv")
band = pd.read_csv(O / "a12_sel_band.csv")
rule = pd.read_csv(O / "a12_rule_nofilter.csv")
g1 = pd.read_csv(O / "a1_groups.csv")
point = pd.read_csv(O / "a6_point.csv"); cover = pd.read_csv(O / "a6_cover.csv"); prob = pd.read_csv(O / "a6_prob.csv"); curve = pd.read_csv(O / "a6_curve.csv"); alt = pd.read_csv(O / "a6_alt.csv")
abl = pd.read_csv(O / "a5_ablation.csv"); rot = pd.read_csv(O / "a5_rotation_declared.csv"); corr = pd.read_csv(O / "a5_corr.csv")
pers = pd.read_csv(O / "a4_persistence.csv"); hot = pd.read_csv(O / "a4_hot.csv")
ww = pd.read_csv(O / "a3_withwithout.csv"); ret = pd.read_csv(O / "a3_returns.csv"); m240 = pd.read_csv(O / "a3_240_eval.csv")
aud = pd.read_csv(O / "a7_audit_units.csv"); anat = pd.read_csv(O / "a7b_miss_anatomy.csv")
# ---------------- gráfico principal: taxa real × esperada ----------------
hero = []
for sp in ["DESENV", "VALID", "TESTE", "PROSP"]:
    r = sel[sel.split == sp].iloc[0]
    hero.append(dict(lab=PER[sp], n=int(r.n), k=int(r.acertos), real=r.taxa, lo=r.ic_lo, hi=r.ic_hi, exp=r.esperado))
k, n = 11, 29
from scipy.stats import beta
hero.append(dict(lab="Auditoria real 30/11–01/12", n=n, k=k, real=k/n, lo=beta.ppf(.025, k, n-k+1), hi=beta.ppf(.975, k+1, n-k), exp=0.62))
# ---------------- seção 1 ----------------
rows1 = []
for sp in ["DESENV", "VALID", "TESTE", "PROSP"]:
    r = sel[sel.split == sp].iloc[0]
    o = side[(side.split == sp) & (side.side == "Over")].iloc[0]; u = side[(side.split == sp) & (side.side == "Under")].iloc[0]
    pr = klass[(klass.split == sp) & (klass.principal)]; se = klass[(klass.split == sp) & (~klass.principal)].iloc[0]
    prs = f"{int(pr.iloc[0].acertos)}/{int(pr.iloc[0].n)} ({pc(pr.iloc[0].taxa,0)})" if len(pr) else "—"
    rows1.append([PER[sp], f"<b>{int(r.acertos)}/{int(r.n)}</b>", f"<b>{pc(r.taxa)}</b> <span class='mu'>[{pc(r.ic_lo,0)}–{pc(r.ic_hi,0)}]</span>", pc(r.esperado),
                  f"<span class='{tone(r.dif, r.dif_lo, r.dif_hi)}'>{pp(r.dif)}</span>", f"{int(o.acertos)}/{int(o.n)} ({pc(o.taxa,0)})", f"{int(u.acertos)}/{int(u.n)} ({pc(u.taxa,0)})",
                  prs, f"{int(se.acertos)}/{int(se.n)} ({pc(se.taxa,0)})", f1(r.brier, 3)])
rows1.append(["Auditoria real (produção)", "<b>11/29</b>", "<b>37,9%</b>", "62%", "<span class='neg'>−24 pp</span>", "4/18 (22%)", "7/11 (64%)", "5/8", "6/21", "0,293"])
T1 = table(["Período", "Acertos", "Taxa real [IC 95%]", "Esperado (motor)", "Diferença", "Over", "Under", "Principais", "Secundários", "Brier"], rows1, "num")
rowsm = []
for m in ["pts", "reb", "ast", "fg3m"]:
    r = [MET[m]]
    for sp in ["DESENV", "VALID", "TESTE"]:
        for sd in ["Over", "Under"]:
            x = metric[(metric.split == sp) & (metric.metric == m) & (metric.side == sd)]
            r.append(f"<span class='{tone(x.iloc[0].dif, x.iloc[0].dif_lo, x.iloc[0].dif_hi)}'>{int(x.iloc[0].acertos)}/{int(x.iloc[0].n)} ({pp(x.iloc[0].dif,0)})</span>" if len(x) else "—")
    rowsm.append(r)
T1m = table(["Métrica", "Desenv. Over", "Desenv. Under", "Valid. Over", "Valid. Under", "Teste Over", "Teste Under"], rowsm, "num")
# grupos (item 1 e 2)
def grp_rows(dim):
    out = []
    v = g1[(g1.dim == dim)]
    for (lado, nivel), x in v.groupby(["lado", "nivel"]):
        r = [lado, nivel]
        for sp in ["DESENV", "VALID", "TESTE"]:
            y = x[x.periodo == sp]
            if len(y) and y.iloc[0].n >= 10:
                y = y.iloc[0]
                sig = (y.hi < y.esperado) or (y.lo > y.esperado)
                r.append(f"<span class='{('pos' if y.dif > 0 else 'neg') + (' sig' if sig else '')}'>{int(y.acertos)}/{int(y.n)} ({pp(y.dif,0)})</span>")
            else:
                r.append("<span class='mu'>n &lt; 10</span>")
        out.append(r)
    return table(["Lado", "Grupo", "Desenvolvimento", "Validação", "Teste"], out, "num")
DIMS = ["Classe", "Força da convergência", "Origem da tendência (L5 × temporada)", "Minutos L5 × temporada", "Concessão defensiva (ranking do adversário)",
        "Potencial coletivo (ritmo esperado)", "Histórico comparável (adversários parecidos)", "Disponibilidade (boletim histórico)"]
G1 = "".join(f"<details{' open' if i < 2 else ''}><summary>{d}</summary>{grp_rows(d)}</details>" for i, d in enumerate(DIMS))
# regra sem filtro
rr = []
for g in ["selecionável (convergência na direção)", "mesma direção, sem convergência", "estabilidade/sem direção", "contra a direção da leitura"]:
    r = [g]
    for sp in ["DESENV", "VALID", "TESTE"]:
        x = rule[(rule.split == sp) & (rule.grupo == g)]
        n_ = x.n.sum(); k_ = x.acertos.sum(); e_ = (x.esperado * x.n).sum() / n_
        r.append(f"{pc(k_/n_)} vs {pc(e_)} <span class='{('pos' if k_/n_ > e_ else 'neg')}'>({pp(k_/n_-e_)})</span> <span class='mu'>n={n_:,}</span>".replace(",", "."))
    rr.append(r)
T2rule = table(["Mesma regra de linha (55–67%) aplicada a…", "Desenvolvimento", "Validação", "Teste"], rr, "num")
# motor x baselines
pb = []
for m in ["pts", "reb", "ast", "fg3m"]:
    for sp in ["VALID", "TESTE"]:
        x = point[(point.metric == m) & (point.split == sp)].set_index("model")
        best = x.mae.idxmin()
        pb.append([MET[m], PER[sp].split(" ")[0]] + [("<b>" if k == best else "") + f1(x.loc[k, "mae"], 3) + ("</b>" if k == best else "") for k in ["V3", "V7.1 média", "V7.1 mediana", "Média da temporada", "Média L5", "Taxa/min temporada × min V3"]]
                  + [sg(x.loc["V7.1 média", "bias"], 2)])
T6p = table(["Métrica", "Período", "V3", "V7.1 média", "V7.1 mediana", "Média temporada", "Média L5", "Taxa/min × min V3", "Viés V7.1"], pb, "num")
cv = [[MET[r.metric], PER[r.split].split(" ")[0], f"<b>{pc(r.cover)}</b> [{pc(r.lo,0)}–{pc(r.hi,0)}]", pc(r.below), pc(r.above), f"{int(r.n):,}".replace(",", ".")] for r in cover.itertuples()]
T6c = table(["Métrica", "Período", "Cobertura 10–90 (nominal 80%)", "Abaixo do p10", "Acima do p90", "n"], cv, "num")
pbr = [[MET[r.metric], PER[r.split].split(" ")[0], f1(r.brier, 4), f1(r.brier_const, 4), pc(1 - r.brier / r.brier_const), f1(r.logloss, 3), pc(r.over_rate), pc(r.mean_p)] for r in prob.itertuples()]
T6b = table(["Métrica", "Período", "Brier V7.1", "Brier taxa constante", "Ganho", "Log loss", "Freq. Over real", "P média"], pbr, "num")
# curva (VALID+TESTE, 50–95%)
curve_data = curve[curve.split == "VALID"][["metric", "side", "p_mean", "freq", "lo", "hi", "n_rows"]].to_dict("records")
curve_test = curve[curve.split == "TESTE"][["metric", "side", "p_mean", "freq", "lo", "hi", "n_rows"]].to_dict("records")
# alt
ar = []
for m in ["pts", "reb", "ast", "fg3m"]:
    for sp in ["VALID", "TESTE"]:
        x = alt[(alt.metric == m) & (alt.split == sp)].set_index("method")
        base_ = x.loc["produção (V7.1)", "ll_todas"]
        ar.append([MET[m], PER[sp].split(" ")[0]] + [f"<span class='{tone(x.loc[k,'ll_todas']-base_, good_neg=True) if k!='produção (V7.1)' else ''}'>{f1(x.loc[k,'ll_todas'],4)}</span>" for k in ["produção (V7.1)", "binomial_negativa", "empirica", "normal", "poisson", "produção + isotônica"]])
T7a = table(["Métrica", "Período", "Produção (V7.1)", "Binomial negativa", "Empírica por faixa", "Normal", "Poisson", "Produção + isotônica"], ar, "num")
# ablação
CFGS = ["Produção histórica (temporada, L5, 10 anteriores)", "Minutos e volume (tendência)", "Concessão coletiva", "Concessão por posição/função usada no relatório",
        "Concessão por função (motor, encolhida)", "Potencial coletivo (ritmo esperado)", "Histórico comparável (adversários parecidos, confronto direto)",
        "Classificação contextual (pontuações si/sa)", "Todos (sem teto)", "Rotação real (teto: usa quem de fato jogou)"]
abr = []
verdict = {}
for c in CFGS:
    r = [c]
    vv = []
    for m in ["pts", "reb", "ast", "fg3m"]:
        cell = []
        for sp in ["VALID", "TESTE"]:
            x = abl[(abl.config == c) & (abl.metric == m) & (abl.split == sp)].iloc[0]
            cell.append(f"<span class='{tone(x.pct, x.lo, x.hi, good_neg=True)}'>{f1(x.pct,2)}%</span>")
            vv.append((m, sp, x.pct, x.lo, x.hi))
        r.append(" / ".join(cell))
    ok = [m for m in ["pts", "reb", "ast", "fg3m"] if any(t[0] == m and t[1] == "VALID" and t[4] < 0 and t[2] <= -0.5 for t in vv) and any(t[0] == m and t[1] == "TESTE" and t[2] < 0 for t in vv)]
    weak = [m for m in ["pts", "reb", "ast", "fg3m"] if any(t[0] == m and t[1] == "VALID" and t[4] < 0 for t in vv) and any(t[0] == m and t[1] == "TESTE" and t[2] < 0 for t in vv)]
    r.append("<b>teto (usa o futuro)</b>" if "teto" in c else ("útil em " + ", ".join(MET[m] for m in ok) if ok else ("ganho &lt; 0,5% em " + ", ".join(MET[m] for m in weak) if weak else "não agregou")))
    abr.append(r)
for m in ["pts", "reb", "ast", "fg3m"]:
    pass
r = ["Rotação pré-jogo (boletim ~17h ET, método do motor)"]
for m in ["pts", "reb", "ast", "fg3m"]:
    a_ = rot[(rot.metric == m) & (rot.config.str.startswith("Rotação pré"))]
    v_ = a_[a_.split.str.startswith("VALID")].iloc[0]; t_ = a_[a_.split == "TESTE"].iloc[0]
    r.append(f"<span class='{tone(v_.pct, v_.lo, v_.hi, True)}'>{f1(v_.pct,2)}%</span> / <span class='{tone(t_.pct, t_.lo, t_.hi, True)}'>{f1(t_.pct,2)}%</span>")
r.append("promissor em Pontos (validação), sem confirmação no teste")
abr.insert(8, r)
T5 = table(["Indicador (correção sobre o V7.1)", "Pontos val/teste", "Rebotes val/teste", "Assist. val/teste", "Cestas de 3 val/teste", "Leitura"], abr, "num")
# correlação
cc = corr[(corr.metric == "pts")].pivot(index="a", columns="b", values="r")
short = {"Produção histórica (temporada, L5, 10 anteriores)": "Produção", "Minutos e volume (tendência)": "Min/vol", "Concessão coletiva": "Conc. coletiva",
         "Concessão por posição/função usada no relatório": "Conc. posição", "Concessão por função (motor, encolhida)": "Conc. função", "Potencial coletivo (ritmo esperado)": "Ritmo",
         "Histórico comparável (adversários parecidos, confronto direto)": "Comparável", "Rotação pré-jogo (desfalques no boletim)": "Boletim (bruto)",
         "Classificação contextual (pontuações si/sa)": "Classif. si/sa", "Rotação real (teto: usa quem de fato jogou)": "Rotação real"}
keys = [k for k in short if k in cc.index and k != "Rotação pré-jogo (desfalques no boletim)"]
crow = [[short[a]] + [f"<span class='{'hot' if abs(cc.loc[a,b])>=.5 and a!=b else ''}'>{f1(cc.loc[a,b],2)}</span>" for b in keys] for a in keys]
T5c = table([""] + [short[k] for k in keys], crow, "num tiny")
# persistência
prow = []
for m in ["pts", "reb", "ast", "fg3m"]:
    for comp in ["minutos", "volume", "eficiencia"]:
        x = pers[(pers.metric == m) & (pers.comp == comp)]
        if not len(x): continue
        prow.append([MET[m], {"minutos": "Minutos", "volume": "Volume/taxa por minuto", "eficiencia": "Eficiência"}[comp]] +
                    [f"{f1(x[x.split==sp].iloc[0].coef,2)} <span class='mu'>[{f1(x[x.split==sp].iloc[0].lo,2)}–{f1(x[x.split==sp].iloc[0].hi,2)}]</span>" for sp in ["DESENV", "VALID", "TESTE"]])
T4 = table(["Métrica", "Componente da mudança", "Desenvolvimento", "Validação", "Teste"], prow, "num")
srow = []
for m in ["pts", "reb", "ast", "fg3m"]:
    for g in ["alta", "baixa"]:
        x = pers[(pers.metric == m) & (pers.comp == f"seq_{g}")]
        srow.append([MET[m], f"sequência de {g}"] + [f"{pc(x[x.split==sp].iloc[0].coef,0)} <span class='mu'>(n={int(x[x.split==sp].iloc[0].n):,})</span>".replace(",", ".") for sp in ["DESENV", "VALID", "TESTE"]])
T4s = table(["Métrica", "Situação (L5 ≥ 15% acima/abaixo da temporada)", "Desenvolvimento", "Validação", "Teste"], srow, "num")
hrow = []
for m in ["pts", "reb", "ast", "fg3m"]:
    for sp in ["DESENV", "VALID", "TESTE"]:
        x = hot[(hot.metric == m) & (hot.split == sp) & (hot.grupo == "alta recente")]
        if not len(x): continue
        x = x.iloc[0]
        hrow.append([MET[m], PER[sp].split(" ")[0], f"{int(x.n):,}".replace(",", "."), sg(x.L5_menos_S, 2), sg(x.v71_menos_S, 2), sg(x.real_menos_S, 2), sg(x.vies_L5, 2),
                     f"<span class='{tone(x.vies_v71, x.lo, x.hi, True) if x.vies_v71>0 else tone(-x.vies_v71, -x.hi, -x.lo, True)}'>{sg(x.vies_v71,2)}</span> <span class='mu'>[{sg(x.lo,2)}; {sg(x.hi,2)}]</span>"])
T4h = table(["Métrica", "Período", "n", "L5 − temporada", "V7.1 − temporada", "Real − temporada", "Erro se usar L5", "Erro do V7.1 [IC]"], hrow, "num")
# rotação
wrow = []
lab = {"mins": "Minutos", "fga": "FGA", "fg3a": "3PA", "fta": "FTA", "usg": "USG%", "ast_sh": "% das assist. do time", "reb_sh": "% dos rebotes do time", "pmin_pts": "Pontos/min", "pts": "Pontos", "reb": "Rebotes", "ast": "Assistências"}
for a_ in ["criador", "finalizador", "reboteiro"]:
    for v in ["mins", "fga", "fg3a", "fta", "usg", "ast_sh", "reb_sh", "pmin_pts", "pts", "reb", "ast"]:
        x = ww[(ww.ausente == a_) & (ww["var"] == v)]
        rr_ = [f"Sem o {a_} principal" if v == "mins" else "", lab[v]]
        for sp in ["DESENV+VALID", "TESTE"]:
            y = x[x.periodo == sp].iloc[0]
            scale = 100 if v in ("usg", "ast_sh", "reb_sh") else 1
            unit = " pp" if scale == 100 else ""
            rr_.append(f"{sg(y.efeito*scale, 2)}{unit} <span class='mu'>[{sg(y.lo*scale,2)}; {sg(y.hi*scale,2)}]</span>")
        rr_.append(f"{int(x[x.periodo=='DESENV+VALID'].iloc[0].jogos_ausencia)} / {int(x[x.periodo=='TESTE'].iloc[0].jogos_ausencia)}")
        wrow.append(rr_)
T3w = table(["Composição", "Indicador do companheiro (≥ 15 min)", "Efeito associado 2024-26 [IC]", "Teste 2026-27 [IC]", "Jogos de ausência"], wrow, "num")
retrow = []
for r in ret.itertuples():
    retrow.append([{"DESENV": "Desenvolvimento", "VALID": "Validação", "TESTE+PROSP": "2026-27"}[r.split], MET[r.metric], str(r.eventos), f"{int(r.n):,}".replace(",", "."),
                   f"<span class='{tone(r.residuo, r.lo, r.hi)}'>{sg(r.residuo)}</span> <span class='mu'>[{sg(r.lo)}; {sg(r.hi)}]</span>", sg(r.residuo_geral), f"{sg(r.residuo_min)} min"])
T3r = table(["Período", "Métrica", "Retornos", "Leituras", "Real − V7.1 nos 5 jogos após o retorno [IC]", "Real − V7.1 (todos os jogos)", "Minutos: real − V3"], retrow, "num")
mrow = [[r.periodo, r.grupo, f"{int(r.n):,}".replace(",", "."), f1(r.mae_v3, 2), f1(r.mae_cenario, 2), f"<span class='{tone(r.d, r.lo, r.hi, True)}'>{sg(r.d)}</span>"] for r in m240.itertuples()]
T3m = table(["Período", "Jogadores", "n", "Erro de minutos V3", "Erro com escala proporcional a 240", "Diferença"], mrow, "num")
# auditoria
au = aud.copy()
arow = [[r.data[8:10] + "/" + r.data[5:7], r.jogador, MET[r.metrica], f"{r.lado} {f1(r.linha)}", f1(r.real, 0), f1(r.media_v71, 1), f"<b>{sg(r.erro_motor,1)}</b>", sg(r.margem_cadeia, 1),
         f"{f1(r.min_proj,0)}→{f1(r.min_real,0)}", sg(r.c_min, 1), sg(r.c_vol, 1), sg(r.c_eff, 1) if r.metrica in ("pts", "fg3m") else "—",
         ("✓" if r.resultado == "bateu" else "✗ " + str(r.fator_principal).split(" (")[0])] for r in au.itertuples()]
T7 = table(["Dia", "Jogador", "Métrica", "Seleção", "Real", "Média V7.1", "Erro do motor", "Margem da cadeia", "Min proj→real", "Minutos", "Volume/taxa", "Eficiência", "Resultado / fator"], arow, "num tiny")
an = anat.set_index("split")
T7b = table(["Período", "Erros", "Minutos", "Volume/taxa", "Eficiência"], [[PER.get(s, s), int(an.loc[s, "n_erros"]), pc(an.loc[s, "minutos"], 0), pc(an.loc[s, "volume/taxa"], 0), pc(an.loc[s, "eficiência"], 0)] for s in ["DESENV", "VALID", "TESTE", "PROSP"]], "num")
data = dict(hero=hero, curve=curve_data, curve_test=curve_test)
tpl = Path("research/report/template.html").read_text()
for k, v in dict(T1=T1, T1m=T1m, G1=G1, T2rule=T2rule, T6p=T6p, T6c=T6c, T6b=T6b, T7a=T7a, T5=T5, T5c=T5c, T4=T4, T4s=T4s, T4h=T4h, T3w=T3w, T3r=T3r, T3m=T3m, T7=T7, T7b=T7b,
                 DATA=json.dumps(data, ensure_ascii=False)).items():
    tpl = tpl.replace("{{" + k + "}}", v)
out = Path("/mnt/project-files/bdh/experimentos/BDH_2026-12-02_RELATORIO_EXPERIMENTOS_PREDITIVOS.html")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(tpl)
Path("research/report/BDH_2026-12-02_RELATORIO_EXPERIMENTOS_PREDITIVOS.html").write_text(tpl)
print("ok", len(tpl))
