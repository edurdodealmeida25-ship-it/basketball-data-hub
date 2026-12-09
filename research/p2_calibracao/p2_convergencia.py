"""P2-C: o critério de convergência e o acerto das seleções do Motor BDH (pré-registro em PREREGISTRO_P2_CONVERGENCIA.md).

Só leitura da branch de registros. Não altera regra, seleção, cartão nem motor.
Uso:
  python research/p2_calibracao/p2_convergencia.py --records records                 # prospectivo (rodadas >= 10/12)
  python research/p2_calibracao/p2_convergencia.py --records records --exploratorio  # 03–09/12 (já vistos; nunca decidem)
"""
import argparse
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

P = json.loads((Path(__file__).with_name("p2_convergencia_params.json")).read_text())
CONV = ("Convergência forte", "Convergência moderada")
MOD = 0.5   # MODERATE de ops/matchup_detail.py


# ------------------------------------------------------------------ dados
def last_pre_tip(d, keys):
    d = d.copy()
    d["_g"] = pd.to_datetime(d.generated_at_utc, utc=True, format="ISO8601")
    d["_s"] = pd.to_datetime(d.start_utc, utc=True, format="ISO8601")
    d = d[d._g < d._s]
    return d.sort_values("_g").drop_duplicates(keys, keep="last").drop(columns=["_g", "_s"])


def load_classes(rec, days, modes):
    fs = [f for d in days for m in modes for f in glob.glob(f"{rec}/reports/{d}/BDH_{d}_{m}_CLASSES_*.csv")]
    if not fs:
        return pd.DataFrame()
    C = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in fs], ignore_index=True)
    return last_pre_tip(C, ["target_date", "player_id", "metric"])


def features(x):
    x = x.copy()
    s = np.where(x.side == "Over", 1, -1)
    x["I"] = (np.sign(x.si) * s >= 0) & (x.si.abs() >= MOD)          # sinal individual (forma recente) a favor do lado
    x["A"] = (np.sign(x.sa) * s >= 0) & (x.sa.abs() >= MOD)          # concessão do adversário a favor do lado
    dirn = np.where(x.direction == "alta", 1, np.where(x.direction == "baixa", -1, 0))
    x["Mo"] = (x["mod"] == "coerente") & (dirn == s)                  # projeção coerente com a direção do sinal
    x["k"] = x.I.astype(int) + x.A.astype(int) + x.Mo.astype(int)
    x["conv"] = x.klass.isin(CONV) & (dirn == s)                     # regra vigente, no lado da linha
    # variantes de retirada individual (descritivas; NÃO viram regra)
    comb = np.minimum(x.si.abs(), x.sa.abs()) * (np.sign(x.si) == np.sign(x.sa))
    x["sem_I"] = x.A
    x["sem_A"] = x.I
    x["sem_Mo"] = (comb >= MOD) & (np.sign(x.si) * s > 0)
    return x


INTEG = []   # contagens de integridade (cobertura e exclusões), impressas no relatório


def prospective_runs(rec, days):
    """Execuções prospectivas reais: pastas records/prospective/<d>/<stamp>/ com manifest. Reconstruções nunca gravam aqui."""
    out = set()
    for d in days:
        for m in glob.glob(f"{rec}/prospective/{d}/*/manifest.json"):
            j = json.loads(Path(m).read_text())
            if str(j.get("mode", "")).startswith("prospective") and j.get("target_date") == d:
                out.add((d, str(j.get("run_id"))))
    return out


def classes_prospective(rec, days, modes):
    fs = [f for d in days for m in modes for f in glob.glob(f"{rec}/reports/{d}/BDH_{d}_{m}_CLASSES_*.csv")]
    if not fs:
        return pd.DataFrame()
    C = pd.concat([pd.read_csv(f, dtype={"game_id": str, "target_date": str}).assign(_arq=Path(f).name) for f in fs], ignore_index=True)
    runs = prospective_runs(rec, days)
    ok = [(d, r) in runs for d, r in zip(C.target_date, C.projection_run_id.astype(str))]
    rec_kw = C._arq.str.contains("RECONSTRU", case=False) | C.get("source", pd.Series("", index=C.index)).astype(str).str.contains("reconstru", case=False)
    INTEG.append(f"Classificações lidas: {len(C)}; sem execução prospectiva correspondente (descartadas): {int((~pd.Series(ok)).sum())}; "
                 f"marcadas como reconstrução (descartadas): {int(rec_kw.sum())}.")
    C = C[pd.Series(ok, index=C.index) & ~rec_kw].copy()
    C["_g"] = pd.to_datetime(C.generated_at_utc, utc=True, format="ISO8601")
    C["_s"] = pd.to_datetime(C.start_utc, utc=True, format="ISO8601")
    return C[C._g < C._s]


def load(rec, days):
    M = pd.read_csv(f"{rec}/ops/sombra_m_avaliacao.csv", dtype={"game_id": str, "target_date": str})
    U0 = M[(M.escopo == "universo_m3") & M.target_date.isin(days)]
    U = U0[U0.acerto_nossa_linha.notna() & U0.real.notna()]
    INTEG.append(f"Universo M3 gravado: {len(U0)} linhas; sem resultado (não jogou/sem box): {len(U0) - len(U)}.")
    n0 = len(U); U = last_pre_tip(U, ["target_date", "game_id", "player_id", "metric", "side"])
    INTEG.append(f"Depois de ficar só com a última gravação anterior ao início (por evento, jogador, métrica e lado): {len(U)} (fora {n0 - len(U)}).")
    push = U.real == U.line
    INTEG.append(f"Devoluções (resultado igual à linha) excluídas: {int(push.sum())}.")
    U = U[~push].copy()
    U["y"] = U.acerto_nossa_linha.astype(str).eq("True").astype(float)
    C = classes_prospective(rec, days, ("T60", "T30"))
    cols = ["klass", "direction", "si", "sa", "mod", "score"]
    if len(C):
        # mesma rodada, evento, jogador, métrica e EDIÇÃO; classificação gravada até 5 min depois do registro M3 (mesma execução) e antes do início
        U["_gm"] = pd.to_datetime(U.generated_at_utc, utc=True, format="ISO8601")
        X = U.drop(columns=[c for c in cols if c in U.columns]).merge(
            C[["target_date", "game_id", "player_id", "metric", "mode", "_g"] + cols], on=["target_date", "game_id", "player_id", "metric", "mode"], how="inner")
        X = X[X._g <= X._gm + pd.Timedelta(minutes=5)].sort_values("_g").drop_duplicates(["target_date", "game_id", "player_id", "metric", "side"], keep="last")
        INTEG.append(f"Unidas à classificação da mesma edição: {len(X)} de {len(U)} ({100*len(X)/max(len(U),1):.0f}%); sem classificação correspondente: {len(U)-len(X)} (jogadores fora da classificação do confronto; não podem ter convergência e ficam fora do universo).")
        U = X
    else:
        U = U.iloc[0:0]
    U = features(U)
    S0 = pd.read_csv(f"{rec}/ops/selecoes_resultado.csv", dtype={"target_date": str, "game_id": str})
    S0 = S0[["target_date", "game_id", "player_id", "metric", "side", "line"]].drop_duplicates().assign(sel_linha=1)
    U = U.merge(S0, on=["target_date", "game_id", "player_id", "metric", "side", "line"], how="left")
    U["sel_linha"] = U.sel_linha.fillna(0)
    INTEG.append(f"Seleções oficiais na MESMA linha avaliada (evento, jogador, métrica, lado e linha): {int(U.sel_linha.sum())}.")
    # universo da manhã na linha da casa (preço, linha) + classificação da manhã
    fs = [f for d in days for f in glob.glob(f"{rec}/reports/{d}/BDH_{d}_PRELIMINAR_MERCADO_MANHA_*.csv")]
    H = pd.concat([pd.read_csv(f, dtype={"game_id": str, "target_date": str}) for f in fs]).drop_duplicates(
        ["target_date", "player_id", "metric"], keep="last") if fs else pd.DataFrame()
    if len(H):
        L = pd.concat([pd.read_csv(f, dtype={"game_id": str, "target_date": str}) for d in days
                       for f in glob.glob(f"{rec}/ledger/{d}.csv")], ignore_index=True)
        L = L[L.played == True].drop_duplicates(["target_date", "game_id", "player_id"], keep="last")
        R = L.melt(id_vars=["target_date", "game_id", "player_id"], value_vars=[f"real_{m}" for m in P["metricas"]],
                   var_name="metric", value_name="real")
        R["metric"] = R.metric.str[5:]
        H = H.merge(R, on=["target_date", "game_id", "player_id", "metric"])
        hp = H.real == H.line
        INTEG.append(f"Linha da casa da manhã: {len(H)} linhas com resultado; devoluções excluídas: {int(hp.sum())}.")
        H = H[~hp].copy()
        H["y"] = np.where(H.side == "Over", H.real > H.line, H.real < H.line).astype(float)
        io, iu = 1 / H.odd_over, 1 / H.odd_under
        H["ph"] = np.where(H.side == "Over", io, iu) / (io + iu)
        H["odd"] = np.where(H.side == "Over", H.odd_over, H.odd_under)
        CP = classes_prospective(rec, days, ("PRELIMINAR",))
        if len(CP):
            CP = CP.sort_values("_g").drop_duplicates(["target_date", "game_id", "player_id", "metric"], keep="last")
            H = H.merge(CP[["target_date", "game_id", "player_id", "metric", "v71_med"] + cols], on=["target_date", "game_id", "player_id", "metric"], how="left")
        nH = len(H)
        H = features(H.dropna(subset=["si", "sa"]))
        INTEG.append(f"Linha da casa unida à classificação da manhã (mesmo evento): {len(H)} de {nH}.")
        H["dist"] = (H.line - H.v71_med) / np.maximum(H.v71_med, 3)
        H = H.dropna(subset=["dist", "ph", "chance"])
        S = pd.read_csv(f"{rec}/ops/selecoes_resultado.csv", dtype={"target_date": str})
        S = S[["target_date", "player_id", "metric", "side", "line"]].drop_duplicates().assign(sel=1)
        H = H.merge(S, on=["target_date", "player_id", "metric", "side", "line"], how="left")   # seleção na mesma linha da casa
        H["sel"] = H.sel.fillna(0)
        sm = M.dropna(subset=["season_mean"]).drop_duplicates(["target_date", "player_id", "metric"])[
            ["target_date", "player_id", "metric", "season_mean"]]
        H = H.merge(sm, on=["target_date", "player_id", "metric"], how="left")
    return U, H


# ------------------------------------------------------------------ estatística
def band(c):
    return pd.cut(c, P["faixas_chance"], right=False).astype(str)


def mh_diff(d, flag):
    """Diferença de acerto (com − sem) estratificada por mercado × lado × faixa (pesos de Mantel-Haenszel)."""
    num = den = 0.0
    for _, g in d.groupby(["metric", "side", "_b"]):
        a, b = g[g[flag]], g[~g[flag]]
        if len(a) and len(b):
            w = len(a) * len(b) / len(g)
            num += w * (a.y.mean() - b.y.mean()); den += w
    return num / den if den else np.nan


def boot(d, f, cl, B=None, seed=None):
    rng = np.random.default_rng(seed or P["semente"])
    g = d.groupby(cl).indices; keys = list(g); v = []
    for _ in range(B or P["bootstrap"]):
        v.append(f(d.iloc[np.concatenate([g[k] for k in rng.choice(keys, len(keys))])]))
    return np.nanpercentile(v, [5, 95])


def logit_fit(X, y, it=12):
    b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ b)); W = p * (1 - p) + 1e-9
        b = b + np.linalg.solve(X.T @ (X * W[:, None]) + 1e-6 * np.eye(len(b)), X.T @ (y - p))
    return b


def design(d, extra):
    X = pd.get_dummies(d[["metric", "side", "_b"]], drop_first=True).astype(float)
    X.insert(0, "const", 1.0)
    for c in extra:
        X[c] = d[c].astype(float)
    return X


def coef(d, extra, name):
    X = design(d, extra)
    return logit_fit(X.to_numpy(), d.y.to_numpy())[list(X.columns).index(name)]


def pct(x):
    return "—" if x is None or not np.isfinite(x) else f"{100 * x:+.1f}"


# ------------------------------------------------------------------ relatório
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True); ap.add_argument("--ate"); ap.add_argument("--exploratorio", action="store_true")
    ap.add_argument("--out", default="research/p2_calibracao/out")
    z = ap.parse_args()
    all_days = sorted(p.name for p in Path(z.records, "reports").glob("20*"))
    lo, hi = (P["exploratorio"]["de"], P["exploratorio"]["ate"]) if z.exploratorio else (P["prospectivo"]["de"], z.ate or P["prospectivo"]["ate"])
    days = [d for d in all_days if lo <= d <= hi]
    U, H = load(z.records, days)
    o = [f"# P2-C convergência — {'EXPLORATÓRIO (não decide)' if z.exploratorio else 'PROSPECTIVO'} {lo} a {hi}", ""]
    if U.empty:
        o.append("Sem dados."); print("\n".join(o)); return
    o += ["## Integridade dos dados (cobertura e exclusões)"] + [f"- {t}" for t in INTEG] + [""]
    U["_b"] = band(U.chance); U["cl_jogo"] = U.game_id; U["cl_rodada"] = U.target_date; U["cl_jog"] = U.player_id.astype(str)
    nr, nc = U.target_date.nunique(), int(U.conv.sum())
    o.append(f"Universo das linhas do motor (faixa {P['faixas_chance'][0]}–{P['faixas_chance'][-1]}): {len(U)} linhas, {nr} rodadas, "
             f"{U.game_id.nunique()} jogos; com convergência {nc}.")
    # primária
    est = mh_diff(U, "conv"); ic = boot(U, lambda d: mh_diff(d, "conv"), "cl_jogo")
    icr = boot(U, lambda d: mh_diff(d, "conv"), "cl_rodada") if nr >= 5 else (np.nan, np.nan)
    icp = boot(U, lambda d: mh_diff(d, "conv"), "cl_jog")
    c = P["decisao"]
    if nc < c["min_conv"] or nr < c["min_rodadas"]:
        verdict = "INCONCLUSIVO (amostra abaixo do mínimo pré-registrado)"
    elif est <= -c["efeito_pp"] / 100 and ic[1] < 0:
        verdict = "CONFIRMADA: a convergência piora o acerto nas mesmas linhas"
    elif ic[0] > -c["refuta_pp"] / 100 or (ic[0] <= 0 <= ic[1] and abs(est) < c["refuta_pp"] / 100):
        verdict = "REFUTADA ou efeito pequeno demais"
    else:
        verdict = "INCONCLUSIVO"
    o += ["## Primária", f"Diferença estratificada (com − sem): {pct(est)} p.p.; IC90 por jogo {pct(ic[0])} a {pct(ic[1])}; "
          f"por rodada {pct(icr[0])} a {pct(icr[1])}; por jogador {pct(icp[0])} a {pct(icp[1])}.", f"**Leitura: {verdict}.**", ""]
    # S1 componentes e quantidade de indicadores
    o += ["## S1. Componentes e quantidade de indicadores a favor do lado", "| recorte | n | chance % | acerto % |", "|---|---|---|---|"]
    for f in ["I", "A", "Mo", "conv"]:
        for v in (True, False):
            g = U[U[f] == v]; o.append(f"| {f}={'sim' if v else 'não'} | {len(g)} | {100*g.chance.mean():.1f} | {100*g.y.mean():.1f} |")
    for k, g in U.groupby("k"):
        o.append(f"| {k} indicador(es) | {len(g)} | {100*g.chance.mean():.1f} | {100*g.y.mean():.1f} |")
    sl = lambda d: coef(d.assign(kk=d.k), ["chance", "kk"], "kk")
    ics = boot(U, sl, "cl_jogo", B=P["bootstrap_secundario"])
    o += [f"Inclinação (log-odds por indicador a mais, controlando mercado, lado, faixa e chance): {sl(U):+.3f}; IC90 {ics[0]:+.3f} a {ics[1]:+.3f}.", ""]
    # S2 retirada individual
    o += ["## S2. Retirada individual (diferença estratificada da variante × regra vigente)", "| variante | n marcado | dif. p.p. [IC90 jogo] |", "|---|---|---|"]
    for f in ["conv", "sem_I", "sem_A", "sem_Mo"]:
        e = mh_diff(U, f); i = boot(U, lambda d: mh_diff(d, f), "cl_jogo", B=P["bootstrap_secundario"])
        o.append(f"| {f} | {int(U[f].sum())} | {pct(e)} [{pct(i[0])} a {pct(i[1])}] |")
    o.append("")
    # S3 redundância
    sp = U[["si", "sa", "chance", "score"]].rank().corr().round(2)
    U["sI"] = U.si * np.where(U.side == "Over", 1, -1); U["sA"] = U.sa * np.where(U.side == "Over", 1, -1)
    o += ["## S3. Independência dos indicadores (Spearman)", "```\n" + sp.to_string() + "\n```", ""]
    for nm, ex in [("só I", ["chance", "sI"]), ("só A", ["chance", "sA"]), ("I e A juntos", ["chance", "sI", "sA"])]:
        o.append(f"- {nm}: " + ", ".join(f"{e} {coef(U, ex, e):+.3f}" for e in ex[1:]))
    o.append("")
    # S4 concentração
    o += ["## S4. Concentração (só com convergência)", "| recorte | n | acerto % |", "|---|---|---|"]
    cv = U[U.conv]
    for col in ["metric", "side", "_b"]:
        for k, g in cv.groupby(col):
            o.append(f"| {col}={k} | {len(g)} | {100*g.y.mean():.1f} |")
    rep = cv.groupby("player").size(); o.append(f"Jogadores com convergência: {cv.player.nunique()}; com 3 ou mais linhas: {int((rep >= 3).sum())}.")
    o.append("")
    # S5 selecionados × não selecionados e S6 referências, na linha da casa
    if len(H):
        H["_b"] = band(H.chance); H["cl_jogo"] = H.game_id; H["lph"] = np.log(H.ph / (1 - H.ph)); H["absd"] = H.dist.abs()
        H["ret"] = np.where(H.y == 1, H.odd - 1, -1.0)
        o += [f"## S5. Na linha da casa da manhã ({len(H)} linhas)", "Logística: acerto ~ mercado + lado + faixa + prob. da casa (logit) + distância da linha + flag."]
        for f in ["conv", "sel"]:
            if H[f].astype(bool).sum() >= 5:
                ex = ["lph", "absd", f]; e = coef(H, ex, f); i = boot(H, lambda d: coef(d, ex, f), "cl_jogo", B=P["bootstrap_secundario"])
                o.append(f"- {f}: n {int(H[f].sum())}, acerto {100*H[H[f].astype(bool)].y.mean():.1f}% × {100*H[~H[f].astype(bool)].y.mean():.1f}%; coef. {e:+.3f} [IC90 {i[0]:+.3f} a {i[1]:+.3f}]")
            else:
                o.append(f"- {f}: menos de 5 linhas; sem estimativa.")
        bm, bh = ((H.chance - H.y) ** 2).mean(), ((H.ph - H.y) ** 2).mean()
        ib = boot(H, lambda d: ((d.chance - d.y) ** 2).mean() - ((d.ph - d.y) ** 2).mean(), "cl_jogo", B=P["bootstrap_secundario"])
        o += ["", "## S6. Referências", f"- Brier motor {bm:.4f} × casa {bh:.4f}; Δ {bm-bh:+.4f} [IC90 {ib[0]:+.4f} a {ib[1]:+.4f}]."]
        for f in ["conv"]:
            g = H[H[f]]
            if len(g):
                o.append(f"- Com convergência na linha da casa: motor {100*g.chance.mean():.1f}%, casa {100*g.ph.mean():.1f}%, acerto {100*g.y.mean():.1f}%, retorno {g.ret.mean():+.3f}/un.")
        b = H.dropna(subset=["season_mean"])
        if len(b):
            ym = np.where(b.season_mean > b.line, b.real > b.line, b.real < b.line)
            o.append(f"- Média da temporada: lado da média acerta {100*ym.mean():.1f}% × lado do motor {100*b.y.mean():.1f}% (n {len(b)}).")
    Path(z.out).mkdir(parents=True, exist_ok=True)
    tag = "exploratorio" if z.exploratorio else f"prospectivo_ate_{hi}"
    (Path(z.out) / f"P2C_{tag}.md").write_text("\n".join(o))
    U.to_csv(Path(z.out) / f"P2C_{tag}_universo.csv", index=False)
    print("\n".join(o))


if __name__ == "__main__":
    main()
