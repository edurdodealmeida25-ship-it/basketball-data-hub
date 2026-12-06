"""P2 — recalibração das pernas da múltipla, análise prospectiva pré-registrada (Eduardo, 06/12/2026).

Somente leitura. Não altera motores (V3/V7.1), sombras, seleções nem a regra da múltipla (ops/multipla.json v2026-12-03,
hash 50ef1e83db12). Protocolo: research/p2_calibracao/PREREGISTRO_P2.md. Parâmetros: p2_params.json (congelados).

Uso: python research/p2_calibracao/p2_avaliacao.py --records <checkout de bdh/prospective-records> --out <pasta>
     [--desde 2026-12-07] [--ate AAAA-MM-DD] [--exploratorio]   (--exploratorio libera rodadas antes de 07/12, só p/ teste)
"""
import argparse, glob, hashlib, json
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PRM = json.loads((HERE / "p2_params.json").read_text())
lg = lambda p: np.log(p / (1 - p))
sg = lambda x: 1 / (1 + np.exp(-x))


def nv(o, oo):
    return (1 / o) / (1 / o + 1 / oo)


def actuals(rec):
    """Resultado real por (data, jogador, métrica), juntando os registros que a auditoria já grava. Conflitos são contados."""
    R, rows = Path(rec), []
    def add(df, d, p, m, r):
        x = df[[d, p, m, r]].dropna(); x.columns = ["d", "pid", "m", "real"]; rows.append(x)
    for f, r in (("ops/clv_avaliacao.csv", "real"), ("ops/sombra_m_avaliacao.csv", "real"), ("ops/selecoes_preco.csv", "real")):
        if (R / f).exists():
            add(pd.read_csv(R / f, low_memory=False), "target_date", "player_id", "metric", r)
    if (R / "ops/sombra_avaliacao.csv").exists():
        s = pd.read_csv(R / "ops/sombra_avaliacao.csv", low_memory=False)
        add(s[s.minutes_numeric.fillna(0) > 0], "target_date", "player_id", "metric", "actual")
    for f in glob.glob(str(R / "ledger/*.csv")):
        l = pd.read_csv(f); l = l[l.played == True]  # noqa: E712
        for m in PRM["metricas"]:
            if "real_" + m in l:
                t = l[["target_date", "player_id", "real_" + m]].rename(columns={"target_date": "d", "player_id": "pid", "real_" + m: "real"}); t["m"] = m
                rows.append(t[["d", "pid", "m", "real"]].dropna())
    A = pd.concat(rows); A["pid"] = A.pid.astype(int); A["d"] = A.d.astype(str)
    conf = int((A.groupby(["d", "pid", "m"]).real.nunique() > 1).sum())
    return A.drop_duplicates(["d", "pid", "m"]), conf


def official(day_dir):
    """Mesma lógica de ops/multipla.official_file: o primeiro arquivo do dia com múltipla; sem nenhuma, o primeiro."""
    fs = sorted(Path(day_dir).glob("BDH_*_PRELIMINAR_MULTIPLA_*.csv"))
    for f in fs:
        x = pd.read_csv(f, dtype={"game_id": str})
        if (x.get("escopo") == "multipla").any():
            return f, x
    return (fs[0], pd.read_csv(fs[0], dtype={"game_id": str})) if fs else (None, None)


def legs_day(day_dir, d, A, log):
    """Pernas únicas do dia em três níveis. Regras congeladas de duplicidade e escolha entre casas (ver protocolo §5)."""
    f, X = official(day_dir)
    out = []
    if X is None:
        log.append(dict(d=d, problema="sem arquivo MULTIPLA")); return pd.DataFrame()
    if X.get("param_hash", pd.Series([PRM["regra_hash"]])).iloc[0] != PRM["regra_hash"]:
        log.append(dict(d=d, problema="hash da regra diferente; rodada excluída", arquivo=f.name)); return pd.DataFrame()
    X["start"] = pd.to_datetime(X.start_utc, utc=True); X["gen"] = pd.to_datetime(X.generated_at_utc, utc=True)
    X["col"] = pd.to_datetime(X.coleta_utc, utc=True, errors="coerce")
    late = (X.gen >= X.start) | (X.col >= X.start)
    if late.any():
        log.append(dict(d=d, problema="pernas gravadas/coletadas depois do início, excluídas", n=int(late.sum())))
    X = X[~late]
    X = X[(X.odd > 1) & X.odd_opp.notna() & (X.odd_opp > 1)]   # preço executável dos dois lados na mesma casa e linha
    X["pc_book"] = nv(X.odd, X.odd_opp)
    key = ["player_id", "metric", "side", "line"]
    for esc, nivel in (("candidata", "candidatas"), ("multipla", "selecionadas")):
        g = X[X.escopo == esc]
        if g.empty:
            continue
        u = g.groupby(key).agg(game_id=("game_id", "first"), chance=("chance", "first"), casa=("pc_book", "mean"), odd_max=("odd", "max"),
                               n_casas=("book", "nunique"), start=("start", "first")).reset_index()
        u["nivel"] = nivel; out.append(u)
    mk = sorted(Path(day_dir).glob("BDH_*_PRELIMINAR_MERCADO_MANHA_*.csv"))
    if mk:
        M = pd.read_csv(mk[0], dtype={"game_id": str})
        M = M[M.side.notna() & M.chance.notna() & (M.odd_over > 1) & (M.odd_under > 1) & ((M.line % 1) == 0.5)]
        M = M[M.metric.isin(PRM["metricas"])]
        po = nv(M.odd_over, M.odd_under)
        M = M.assign(casa=np.where(M.side == "Over", po, 1 - po), odd_max=np.where(M.side == "Over", M.odd_over, M.odd_under), n_casas=np.nan,
                     start=pd.to_datetime(M.start_utc, utc=True), nivel="universo")
        out.append(M[key + ["game_id", "chance", "casa", "odd_max", "n_casas", "start", "nivel"]].drop_duplicates(key))
    if not out:
        return pd.DataFrame()
    L = pd.concat(out, ignore_index=True)
    L = L.merge(A[A.d == d].drop(columns="d"), left_on=["player_id", "metric"], right_on=["pid", "m"], how="left")
    L["d"] = d
    nd = L.real.isna()
    if nd.any():
        log.append(dict(d=d, problema="sem resultado (não jogou/devolvida ou fora das fontes), excluídas", n=int(nd.sum())))
    L = L[~nd].copy()
    push = L.real == L.line
    L = L[~push]
    L["hit"] = np.where(L.side == "Over", L.real > L.line, L.real < L.line).astype(float)
    L["corr"] = sg(lg(L.casa) + PRM["k"] * (lg(L.chance.clip(1e-4, 1 - 1e-4)) - lg(L.casa)))
    L["ev"] = L.odd_max * L.chance - 1
    L["vant_pp"] = 100 * (L.chance - L.casa)
    return L


def boot(L, fn, by, B, seed):
    L = L.reset_index(drop=True); g = L.groupby(by).indices; keys = list(g); r = np.random.default_rng(seed); v = []
    for _ in range(B):
        ii = np.concatenate([g[keys[i]] for i in r.integers(0, len(keys), len(keys))]); v.append(fn(L.iloc[ii]))
    return np.percentile(v, [5, 95])


def verdict(ci):
    if ci[1] < 0: return "corrigida melhor que a casa (evidência de informação incremental)"
    if ci[0] > 0: return "corrigida pior que a casa"
    return "inconclusivo (IC contém zero; não é evidência de ausência de informação)"


def summarize(L, B, seed):
    res = []
    bri = lambda p, y: ((p - y) ** 2).mean()
    for nivel, g in L.groupby("nivel"):
        dB = lambda z: bri(z["corr"], z.hit) - bri(z.casa, z.hit)
        dBb = lambda z: bri(z.chance, z.hit) - bri(z.casa, z.hit)
        gap = lambda z: (z.hit - z.chance).mean()
        row = dict(nivel=nivel, n=len(g), rodadas=g.d.nunique(), jogos=g.game_id.nunique(), chance=g.chance.mean(), casa=g.casa.mean(),
                   corrigida=g["corr"].mean(), real=g.hit.mean(), brier_bdh=bri(g.chance, g.hit), brier_casa=bri(g.casa, g.hit), brier_corr=bri(g["corr"], g.hit),
                   d_brier_corr_casa=dB(g), d_brier_bdh_casa=dBb(g), real_menos_bdh=gap(g))
        if len(g) >= 10 and g.game_id.nunique() >= 5:
            for nm, fn in (("d_brier_corr_casa", dB), ("d_brier_bdh_casa", dBb), ("real_menos_bdh", gap)):
                row[nm + "_ic_jogo"] = boot(g, fn, ["d", "game_id"], B, seed).round(4).tolist()
                if g.d.nunique() >= 5:
                    row[nm + "_ic_rodada"] = boot(g, fn, ["d"], B, seed).round(4).tolist()
        res.append(row)
    return pd.DataFrame(res)


def secondary(L):
    c = L[L.nivel == "candidatas"]; rows = []
    for nm, s in (("EV>15%", c.ev > PRM["sec_ev"]), ("EV<=15%", c.ev <= PRM["sec_ev"]),
                  ("vantagem>10pp", c.vant_pp > PRM["sec_vant_pp"]), ("vantagem<=10pp", c.vant_pp <= PRM["sec_vant_pp"])):
        z = c[s]; rows.append(dict(recorte=nm, n=len(z), chance=z.chance.mean(), casa=z.casa.mean(), real=z.hit.mean(), real_menos_bdh=(z.hit - z.chance).mean()))
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--records", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--desde", default=PRM["primeira_rodada"]); ap.add_argument("--ate"); ap.add_argument("--exploratorio", action="store_true")
    a = ap.parse_args()
    if a.desde < PRM["primeira_rodada"] and not a.exploratorio:
        raise SystemExit("rodadas antes de " + PRM["primeira_rodada"] + " são exploratórias; use --exploratorio")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    A, conf = actuals(a.records)
    log, parts = [dict(problema="conflitos entre fontes de resultado", n=conf)], []
    for dd in sorted(glob.glob(str(Path(a.records) / "reports/20*"))):
        d = Path(dd).name
        if d < a.desde or (a.ate and d > a.ate):
            continue
        L = legs_day(dd, d, A, log)
        if len(L):
            parts.append(L)
    if not parts:
        raise SystemExit("nenhuma rodada elegível")
    L = pd.concat(parts, ignore_index=True)
    S = summarize(L, PRM["bootstrap"], PRM["seed"]); X = secondary(L)
    c = S[S.nivel == "candidatas"]
    reg = dict(rodadas=int(L.d.nunique()), pernas_unicas_candidatas=int(c.n.iloc[0]) if len(c) else 0,
               horizonte_minimo_atingido=bool(len(c) and L[L.nivel == "candidatas"].d.nunique() >= PRM["min_rodadas"] and c.n.iloc[0] >= PRM["min_pernas"]))
    if len(c) and "d_brier_corr_casa_ic_jogo" in c:
        reg["primaria_ic_jogo"] = c["d_brier_corr_casa_ic_jogo"].iloc[0]; reg["leitura"] = verdict(reg["primaria_ic_jogo"])
    reg["exploratorio"] = a.exploratorio or a.desde < PRM["primeira_rodada"]
    reg["params_sha"] = hashlib.sha256((HERE / "p2_params.json").read_bytes()).hexdigest()[:12]
    L.to_csv(out / "p2_pernas.csv", index=False); S.to_csv(out / "p2_resumo.csv", index=False); X.to_csv(out / "p2_secundarias.csv", index=False)
    pd.DataFrame(log).to_csv(out / "p2_problemas.csv", index=False)
    (out / "p2_leitura.json").write_text(json.dumps(reg, ensure_ascii=False, indent=1, default=float))
    print(json.dumps(reg, ensure_ascii=False, default=float)); print(S.round(4).to_string()); print(X.round(4).to_string())


if __name__ == "__main__":
    main()
