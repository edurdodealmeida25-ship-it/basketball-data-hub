"""Fase 3 — avaliação pré-registrada (PREREGISTRO_FASE3.md + alteração 1). Lê out/preds_*, out/q4_*, out/papeis_*.
Saída: out/resultado.json e tabelas CSV para o relatório."""
import json
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
Q = HERE.parent
OUT = HERE / "out"
P3 = json.loads((HERE / "params_fase3.json").read_text())
SEAS = ["2023-24", "2024-25", "2025-26", "2026-27"]
GRP = {"DESENV": ["2023-24", "2024-25"], "VALID": ["2025-26"], "EXPL": ["2026-27"]}
ST = ["fga", "fg3a", "fta", "pts", "ast", "reb", "oreb", "dreb"]
PRIM = {"Q1": "fga", "Q2": "ast", "Q3": "reb"}
Q0M = P3["metricas"]["Q0"]
B = P3["bootstrap"]
LAY = {"A": ("min", "R"), "B": ("e1_min", "R"), "C": ("v3_min", "P")}


def load(h):
    d = pd.concat([pd.read_csv(OUT / f"preds_{h}_{s}.csv.gz", dtype={"game_id": str, "athlete": str, "keys_fga": str,
                                                                        "keys_ast": str, "keys_reb": str, "avail_fga": str,
                                                                        "avail_ast": str, "avail_reb": str}) for s in SEAS])
    g = pd.concat([pd.read_csv(Q / "data" / f"games_{s}.csv", dtype={"game_id": str}) for s in SEAS])
    gs = pd.concat([pd.read_csv(Q / "out" / "rec" / f"game_summary_{s}.csv", dtype={"game_id": str}) for s in SEAS])
    d = d.merge(g[["game_id", "home_final", "away_final"]], on="game_id", how="left")
    d = d.merge(gs[["game_id", "n_periodos"]], on="game_id", how="left")
    d["margem"] = (d.home_final - d.away_final).abs()
    d["grp"] = d.season.map({s: k for k, v in GRP.items() for s in v})
    return d


def preds(d, lay, s, w=None):
    mcol, av = LAY[lay]
    M = d[mcol].to_numpy(float)
    r1 = d["r1rate_" + s].to_numpy(float)
    c0 = d["c0_" + s].to_numpy(float)
    c1 = d[f"c1{av}_{s}"].to_numpy(float); c1a = d[f"c1a{av}_{s}"].to_numpy(float)
    P = {"R1": r1 * M, "C0": c0 * M, "C1": c1 * M, "C1ad": c1a * M,
         "C1x": r1 * c1 / c0 * M, "C1adx": r1 * c1a / c0 * M,
         "R2": d[f"r2{av}_{s}"].to_numpy(float) * M, "R3": d[f"r3{av}_{s}"].to_numpy(float) * M,
         "R4": d["r4_" + s].to_numpy(float) * M}
    if "r0_" + s in d:
        P["R0"] = d["r0_" + s].to_numpy(float)
    if w is not None:
        P["C1x+R3"] = w * P["C1x"] + (1 - w) * P["R3"]
    return P


class Boot:
    def __init__(self, dates):
        self.u, self.inv = np.unique(np.asarray(dates), return_inverse=True)
        self.idx = np.random.default_rng(B["seed"]).integers(0, len(self.u), size=(B["reps"], len(self.u)))

    def sums(self, e):
        return np.bincount(self.inv, weights=e, minlength=len(self.u))

    def rep(self, ea, eb):
        A, Bb = self.sums(ea), self.sums(eb)
        pct = 100 * (A[self.idx].sum(1) - Bb[self.idx].sum(1)) / Bb[self.idx].sum(1)
        return 100 * (A.sum() - Bb.sum()) / Bb.sum(), pct


def summ(pt, pct, n, mae_a=None, mae_b=None):
    p = 2 * min((pct >= 0).mean(), (pct <= 0).mean())
    return dict(n=int(n), pct=float(pt), lo=float(np.quantile(pct, .025)), hi=float(np.quantile(pct, .975)), p=float(max(p, 1 / B["reps"])),
                mae=None if mae_a is None else float(mae_a), mae_ref=None if mae_b is None else float(mae_b))


def compare(d, lay, s, cand, ref, w=None):
    P = preds(d, lay, s, w)
    if cand not in P or ref not in P:
        return None
    y = d["y_" + s].to_numpy(float)
    ok = np.isfinite(P[cand]) & np.isfinite(P[ref]) & np.isfinite(y)
    if ok.sum() < 30:
        return None
    ea, eb = np.abs(P[cand][ok] - y[ok]), np.abs(P[ref][ok] - y[ok])
    bt = Boot(d.date.to_numpy()[ok])
    pt, pct = bt.rep(ea, eb)
    return summ(pt, pct, ok.sum(), ea.mean(), eb.mean())


def q0(d, lay, cand, ref, w=None):
    ok = np.ones(len(d), bool)
    PP = {}
    for s in Q0M:
        P = preds(d, lay, s, w); y = d["y_" + s].to_numpy(float)
        PP[s] = (P[cand], P[ref], y)
        ok &= np.isfinite(P[cand]) & np.isfinite(P[ref])
    bt = Boot(d.date.to_numpy()[ok])
    pts, reps = [], []
    for s in Q0M:
        a, b, y = PP[s]
        pt, pct = bt.rep(np.abs(a[ok] - y[ok]), np.abs(b[ok] - y[ok]))
        pts.append(pt); reps.append(pct)
    return summ(np.mean(pts), np.mean(reps, 0), ok.sum())


def holm(ps):
    o = np.argsort(ps); m = len(ps); adj = np.empty(m); run = 0
    for k, i in enumerate(o):
        run = max(run, (m - k) * ps[i]); adj[i] = min(run, 1.0)
    return adj


def fit_w(d):
    best = None
    for w in P3["combinacao_R3_C1"]["grade_w"]:
        m = np.mean([np.nanmean(np.abs(preds(d, "B", s, w)["C1x+R3"] - d["y_" + s])) for s in Q0M])
        if best is None or m < best[1]:
            best = (w, m)
    return best[0]


def verdict(r, crit=P3["criterio_ganho_pct"], padj=None):
    if r is None:
        return "sem dados"
    sig = (r["hi"] < 0) if padj is None else (r["hi"] < 0 and padj < 0.05)
    if r["pct"] <= crit and sig:
        return "passa"
    if r["lo"] > crit:
        return "rejeita"
    return "inconclusivo"


def q4():
    q = pd.concat([pd.read_csv(OUT / f"q4_{s}.csv.gz", dtype={"i": str, "j": str, "team": str}) for s in SEAS])
    ro = pd.concat([pd.read_csv(OUT / f"papeis_{s}.csv", dtype={"athlete": str, "team": str}) for s in SEAS])
    mn = P3["q4"]["min_min_por_celula_metade"] * 60
    w = q[(q.sec_with >= mn) & (q.sec_without >= mn)]
    pv = w.pivot_table(index=["season", "team", "i", "j"], columns="half", values=["d_fga", "d_usg", "d_ast", "d_reb"])
    pv = pv.dropna()
    pv.columns = [f"{a}_{b}" for a, b in pv.columns]
    pv = pv.reset_index()
    # papéis (≥ 500 min no time-temporada; descritivo)
    ro = ro[ro.sec >= P3["q4"]["min_min_papel"] * 60].copy()
    for c in ("ast", "usg", "reb"):
        ro["rk_" + c] = ro.groupby(["season", "team"])["share_" + c].rank(ascending=False, method="first")
    rk = ro.set_index(["season", "team", "athlete"])
    def prof(row, a, b, c):
        try:
            ri, rj = rk.loc[(row.season, row.team, row.i), "rk_" + c], rk.loc[(row.season, row.team, row.j), "rk_" + c]
        except KeyError:
            return False
        return (ri, rj) in [(a, b)] if a else (ri <= 2 and rj <= 2)
    pv["perf_a"] = [prof(r, 2, 1, "ast") for r in pv.itertuples()]
    pv["perf_b"] = [prof(r, 2, 1, "usg") for r in pv.itertuples()]
    pv["perf_c"] = [prof(r, None, None, "reb") for r in pv.itertuples()]
    res = []
    for g, ss in GRP.items():
        x = pv[pv.season.isin(ss)]
        for lab, sub, mets in (("geral", x, ["fga", "usg", "ast", "reb"]), ("perfil_a", x[x.perf_a], ["ast"]),
                               ("perfil_b", x[x.perf_b], ["usg", "fga"]), ("perfil_c", x[x.perf_c], ["reb"])):
            for m in mets:
                if len(sub) < 5:
                    res.append(dict(grupo=g, recorte=lab, medida=m, n=len(sub), r=None)); continue
                r = float(np.corrcoef(sub[f"d_{m}_0"], sub[f"d_{m}_1"])[0, 1])
                z = np.arctanh(np.clip(r, -0.999, 0.999)); se = 1 / np.sqrt(max(len(sub) - 3, 1))
                # Spearman-Brown: confiabilidade da temporada inteira
                res.append(dict(grupo=g, recorte=lab, medida=m, n=int(len(sub)), r=r, lo=float(np.tanh(z - 1.96 * se)),
                                hi=float(np.tanh(z + 1.96 * se)), r_sb=float(2 * r / (1 + r)) if r > -1 else None,
                                sd_delta=float(pd.concat([sub[f"d_{m}_0"], sub[f"d_{m}_1"]]).std())))
    return pd.DataFrame(res), pv


def main():
    d = load("base")
    dok = d[d.tg_ok == 1]
    w = fit_w(dok[dok.grp == "DESENV"])
    R = dict(w_combinacao=w, n={g: int((dok.grp == g).sum()) for g in GRP})
    rows = []
    comps = [("C1x", "R1"), ("C1x", "R2"), ("C1x", "R3"), ("C1x", "R4"), ("C1x", "R0"), ("C1", "R1"), ("C1", "R2"), ("C1", "R3"),
             ("C1", "R0"), ("C0", "R1"), ("C1", "C0"), ("C1ad", "R1"), ("C1adx", "R1"), ("C1adx", "C1x"), ("C1x+R3", "R3"),
             ("R2", "R1"), ("R3", "R1"), ("R4", "R1"), ("R0", "R1")]
    for lay in ("A", "B", "C"):
        for g in list(GRP) + SEAS[:2]:
            x = dok[dok.season.isin(GRP.get(g, [g]))]
            if lay == "C":
                x = x[x.prev_ok == 1]
            for s in ST:
                for c, r in comps:
                    if lay != "B" and c == "C1x+R3":
                        continue
                    o = compare(x, lay, s, c, r, w)
                    if o:
                        rows.append(dict(camada=lay, grupo=g, metrica=s, cand=c, ref=r, **o))
    T = pd.DataFrame(rows)
    T.to_csv(OUT / "comparacoes.csv", index=False, float_format="%.4f")
    # VALID por metade
    v = dok[dok.grp == "VALID"]; med = sorted(v.date)[len(v) // 2]
    hr = []
    for lab, x in (("1a_metade", v[v.date < med]), ("2a_metade", v[v.date >= med])):
        for s in ST:
            for c, r in (("C1x", "R1"), ("C1", "R1"), ("C1x", "R3"), ("R2", "R1"), ("R3", "R1")):
                o = compare(x, "B", s, c, r, w)
                if o:
                    hr.append(dict(metade=lab, metrica=s, cand=c, ref=r, **o))
    pd.DataFrame(hr).to_csv(OUT / "valid_metades.csv", index=False, float_format="%.4f")
    # hipóteses primárias (VALID, camada B), Holm nas 3
    H = {}
    for cand in ("C1x", "C1"):
        hh = {}
        for qid, s in PRIM.items():
            a = compare(v, "B", s, cand, "R1"); b = compare(v, "B", s, cand, "R2")
            hh[qid] = dict(metrica=s, vs_R1=a, vs_R2=b, p=max(a["p"], b["p"]))
        adj = holm([hh[k]["p"] for k in PRIM])
        for k, pa in zip(PRIM, adj):
            hh[k]["p_holm"] = float(pa)
            va, vb = verdict(hh[k]["vs_R1"], padj=pa), verdict(hh[k]["vs_R2"], padj=pa)
            hh[k]["veredito"] = "passa" if va == vb == "passa" else ("rejeita" if "rejeita" in (va, vb) else "inconclusivo")
            # sinal no DESENV
            dd = [compare(dok[dok.season == sn], "B", PRIM[k], cand, "R1") for sn in GRP["DESENV"]]
            hh[k]["desenv_por_temporada"] = [x["pct"] for x in dd]
        hh["Q0"] = q0(v, "B", cand, "R1"); hh["Q0"]["veredito"] = verdict(hh["Q0"])
        hh["Q0_desenv"] = q0(dok[dok.grp == "DESENV"], "B", cand, "R1")
        hh["Q0_expl"] = q0(dok[dok.grp == "EXPL"], "B", cand, "R1")
        hh["Q0_camadaA"] = q0(v, "A", cand, "R1"); hh["Q0_camadaC"] = q0(v[v.prev_ok == 1], "C", cand, "R1")
        hh["R3_vs"] = {s: compare(v, "B", s, cand, "R3") for s in ST}
        hh["combinacao_vs_R3"] = {s: compare(v, "B", s, "C1x+R3", "R3", w) for s in ST}
        H[cand] = hh
    R["hipoteses"] = H
    # contextos e perfis (família de 12, Holm), VALID camada B
    fam = []
    for cand in ("C1x", "C1"):
        ctx = []
        for s in ("fga", "ast", "reb"):
            for lab, mk in (("mudou_config", v["mudou_" + s] == 1), ("promovido", v.dst >= P3["mudou_abs_dst"]), ("rebaixado", v.dst <= -P3["mudou_abs_dst"])):
                ctx.append((lab, s, mk))
        ctx += [("perfil_a_2o_criador", "ast", v.rank_ast == 2), ("perfil_b_2o_uso", "fga", v.rank_usg == 2), ("perfil_c_pivos", "reb", v.rank_reb <= 2)]
        res = []
        for lab, s, mk in ctx:
            o = compare(v[mk.to_numpy()], "B", s, cand, "R1")
            dmk = {"mudou_config": dok["mudou_" + s] == 1, "promovido": dok.dst >= .6, "rebaixado": dok.dst <= -.6,
                   "perfil_a_2o_criador": dok.rank_ast == 2, "perfil_b_2o_uso": dok.rank_usg == 2, "perfil_c_pivos": dok.rank_reb <= 2}[lab]
            dd = [compare(dok[(dmk & (dok.season == sn)).to_numpy()], "B", s, cand, "R1") for sn in GRP["DESENV"]]
            ex = compare(dok[(dmk & (dok.grp == "EXPL")).to_numpy()], "B", s, cand, "R1")
            r3 = compare(v[mk.to_numpy()], "B", s, cand, "R3")
            r2 = compare(v[mk.to_numpy()], "B", s, cand, "R2")
            res.append(dict(cand=cand, contexto=lab, metrica=s, **o, desenv=[x["pct"] if x else None for x in dd],
                            expl=ex["pct"] if ex else None, vs_R3=r3["pct"] if r3 else None, vs_R3_hi=r3["hi"] if r3 else None,
                            vs_R2=r2["pct"] if r2 else None))
        adj = holm([r["p"] for r in res])
        for r, pa in zip(res, adj):
            r["p_holm"] = float(pa); r["veredito"] = verdict(r, padj=pa)
        fam += res
    pd.DataFrame(fam).to_csv(OUT / "contextos.csv", index=False, float_format="%.4f")
    # sensibilidade (VALID, camada B, C1x e C1 × R1)
    sens = []
    vall = d[d.grp == "VALID"]
    sets = {"base": v, "S1_sem_apertados": v[v.margem > 5], "S2_so_apertados": v[v.margem <= 5], "S3_sem_prorrogacao": v[v.n_periodos <= 4],
            "S4_com_excluidos": vall}
    for h in ("S5", "S6"):
        dh = load(h); sets[f"{h}_" + ("historico_periodos_validos" if h == "S5" else "historico_com_garbage")] = dh[(dh.grp == "VALID") & (dh.tg_ok == 1)]
    for lab, x in sets.items():
        for s in ("fga", "ast", "reb", "pts"):
            for cand in ("C1x", "C1"):
                o = compare(x, "B", s, cand, "R1")
                sens.append(dict(conjunto=lab, metrica=s, cand=cand, **o))
    pd.DataFrame(sens).to_csv(OUT / "sensibilidade.csv", index=False, float_format="%.4f")
    # ajuste 7: dependência e amostra
    inv = {}
    for s in ("fga", "ast", "reb"):
        a = v["avail_" + s].dropna().astype(str).str.zfill(2)
        a = a[a.str.len() == 2]
        x1, x2 = a.str[0].astype(int), a.str[1].astype(int)
        inv[s] = dict(celulas=a.value_counts(normalize=True).round(4).to_dict(), n=int(len(a)),
                      corr_ausencias=float(np.corrcoef(1 - x1, 1 - x2)[0, 1]) if (1 - x1).std() > 0 and (1 - x2).std() > 0 else None,
                      fallback=v["fb_" + s].value_counts(normalize=True).round(4).to_dict())
        both = v[a.reindex(v.index).eq("00").fillna(False).to_numpy()]
        inv[s]["dois_ausentes"] = dict(n=int(len(both)), conjunta_vs_R1=compare(both, "B", s, "C1x", "R1"),
                                       aditiva_vs_R1=compare(both, "B", s, "C1adx", "R1"), aditiva_vs_conjunta=compare(both, "B", s, "C1adx", "C1x"))
    R["ajuste7"] = inv
    # Q4
    q4t, pv = q4()
    q4t.to_csv(OUT / "q4_estabilidade.csv", index=False, float_format="%.4f")
    R["q4"] = q4t.to_dict("records")
    # exemplos reais (VALID): maiores mudanças previstas pelo C1x com companheiro-chave ausente, por estatística
    names = {}
    for sn in SEAS:
        b = pd.read_csv(Q / "data" / f"box_{sn}.csv.gz", dtype={"athlete": str}, usecols=["athlete", "name"])
        names.update(dict(zip(b.athlete, b.name)))
    exs = []
    for s in ("fga", "ast", "reb"):
        P = preds(v, "B", s, w)
        x = v.assign(R1=P["R1"], C1x=P["C1x"], R3=P["R3"], R2=P["R2"], dif=P["C1x"] - P["R1"])
        x = x[x["avail_" + s].astype(str).str.contains("0", na=False)]
        x = x.reindex(x.dif.abs().sort_values(ascending=False).index).head(6)
        for r in x.itertuples():
            ks = str(getattr(r, "keys_" + s)).split("|"); av = str(getattr(r, "avail_" + s)).zfill(len(ks))
            exs.append(dict(metrica=s, data=r.date, jogador=r.name, companheiros=", ".join(f"{names.get(k, k)} ({'jogou' if c == '1' else 'fora'})" for k, c in zip(ks, av)),
                            minutos_e1=round(r.e1_min, 1), R1=round(r.R1, 2), C1x=round(r.C1x, 2), R3=round(r.R3, 2), R2=round(r.R2, 2),
                            real=getattr(r, "y_" + s), min_real=round(r.min, 1)))
    pd.DataFrame(exs).to_csv(OUT / "exemplos.csv", index=False)
    # exclusões por temporada
    R["exclusoes"] = {}
    for sn in SEAS:
        e = json.loads((OUT / f"exclusoes_{sn}.json").read_text())
        R["exclusoes"][sn] = dict(jogos_placar=e["jogos_placar"], n_times_jogo_invalidos=len(e["times_jogo_invalidos"]),
                                  linhas_elegiveis=int((d.season == sn).sum()), linhas_avaliadas=int(((d.season == sn) & (d.tg_ok == 1)).sum()))
    (OUT / "resultado.json").write_text(json.dumps(R, indent=1, ensure_ascii=False, default=float))
    print(json.dumps({k: R["hipoteses"][k]["Q0"] for k in R["hipoteses"]}, indent=1))


if __name__ == "__main__":
    main()
