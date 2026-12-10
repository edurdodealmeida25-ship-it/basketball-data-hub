"""Avaliação pré-registrada da forma recente contextualizada pelos adversários (PREREGISTRO.md, congelado antes da execução).

Uso (GitHub Actions; a base da billmill não é acessível do contêiner de desenvolvimento):
  python research/contexto_adversarios/avaliar.py --players ... --teams ... --pbp /tmp/pbp --records records --p2 /tmp/p2 --out research/contexto_adversarios/out

Só leitura: não grava em records, não altera o motor, a P2, seleções ou parâmetros.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ops")); sys.path.insert(0, str(ROOT / "ops" / "intel"))
import potential as PT  # noqa: E402
import history as H  # noqa: E402
import adversarios as AD  # noqa: E402

PAR = json.loads(Path(__file__).with_name("params.json").read_text(encoding="utf-8"))
METRICS = AD.METRICS
RNG = np.random.default_rng(PAR["seed"])


# ------------------------------------------------------------------ atributos pré-jogo de cada jogador-jogo (vetorizados)
def build(p, t, pbp, names):
    end = PAR["fim_dados"]
    g = PT.team_games(t)
    q = AD.player_games_pre(p, end)
    seasons = sorted(q.season_label.unique())
    pos, cov = AD.positions_from_pbp(pbp, p, end, seasons, names)
    q["pos"] = q.player_id.map(pos)
    POS = AD.AsOf(q, "pos", "posição")
    ROLE = AD.AsOf(q, "role_pre", "função")
    tabs = H.pregame_tables(g, end)
    for m in METRICS:
        q["cp_" + m] = [POS.get(s, o, ps, d, m)[0] if isinstance(ps, str) else np.nan
                        for s, o, ps, d in zip(q.season_label, q.opp_team_id, q.pos, q.game_date)]
        q["cr_" + m] = [ROLE.get(s, o, r, d, m)[0] if isinstance(r, str) else np.nan
                        for s, o, r, d in zip(q.season_label, q.opp_team_id, q.role_pre, q.game_date)]
        q["cc_" + m] = [H._relv(tabs.get(s, {}).get("conc_" + m), d, o) for s, o, d in zip(q.season_label, q.opp_team_id, q.game_date)]
    q = q.sort_values(["player_id", "season_label", "game_date", "game_id"]).reset_index(drop=True)
    gr = q.groupby(["player_id", "season_label"])
    sh = lambda s: s.shift(1)   # noqa: E731
    q["mpg_pre"] = gr.mins.transform(lambda s: sh(s.expanding().mean()))
    q["min_L5"] = gr.mins.transform(lambda s: sh(s.rolling(5).mean()))
    q["tsa"] = q.fga + 0.44 * q.fta
    for m in METRICS:
        q["base_" + m] = gr[m].transform(lambda s: sh(s.expanding().mean()))
        q["L5_" + m] = gr[m].transform(lambda s: sh(s.rolling(5).mean()))
        for k in ("cp", "cc"):
            c = f"{k}_{m}"
            q[f"{k}5_{m}"] = gr[c].transform(lambda s: sh(s.rolling(5, min_periods=AD.L5_MIN_COVER).mean()))
            q[f"{k}S_{m}"] = gr[c].transform(lambda s: sh(s.expanding(min_periods=8).mean()))
    for c, src in (("vol", "tsa"), ("v3a", "fg3a")):
        q[c + "_S"] = gr[src].transform(lambda s: sh(s.expanding().mean()))
        q[c + "_L5"] = gr[src].transform(lambda s: sh(s.rolling(5).mean()))
    return q, dict(posicoes=int(len(pos)), cobertura_vinculo=cov)


def classify(q, m):
    """Síntese da leitura integrada, mesma regra de adversarios.reading, vetorizada (só atributos pré-jogo)."""
    b, r = q["base_" + m], q["L5_" + m]
    obs = r / b - 1
    cal = q[f"cp5_{m}"] / q[f"cpS_{m}"] - 1
    nx = q[f"cp_{m}"] / q[f"cp5_{m}"] - 1
    # exposição/volume (proxy vetorizado: minutos e tentativas por jogo no L5 contra a temporada, mesmo sentido e ≥ metade da variação)
    vol = (q.vol_L5 / q.vol_S - 1) if m == "pts" else (q.v3a_L5 / q.v3a_S - 1) if m == "fg3m" else (q.min_L5 / q.mpg_pre - 1)
    exp_ = np.maximum(np.where(np.sign(vol) == np.sign(obs), vol.abs(), 0), np.where(np.sign(q.min_L5 / q.mpg_pre - 1) == np.sign(obs), (q.min_L5 / q.mpg_pre - 1).abs(), 0))
    struct = (obs.abs() >= AD.REL_CHG) & (exp_ >= 0.5 * obs.abs())
    calx = (obs.abs() >= AD.REL_CHG) & ~struct & (np.sign(cal) == np.sign(obs)) & (cal.abs() >= 0.5 * obs.abs())
    cond_fav = np.where(cal > 0, nx >= -AD.ENV_TOL, nx <= AD.ENV_TOL)   # próximo jogo mantém o ambiente do L5
    cls = np.select([obs.abs() < AD.REL_CHG, struct, calx & cond_fav, calx & ~cond_fav],
                    ["sem tendência", "estrutural", "mesma evidência", "contexto contradiz"], "sem explicação")
    return pd.Series(np.where(obs.notna() & cal.notna() & nx.notna(), cls, "insuficiente"), index=q.index), obs, cal


# ------------------------------------------------------------------ primária: precisão fora da amostra
def design(q, m, kind):
    b = q["base_" + m]
    F = q["L5_" + m] - b
    if kind == "M0":
        return np.zeros((len(q), 0))
    if kind == "M1":   # metodologia atual: forma e adversário (coletivo) separados, somados
        return np.c_[F, b * (q[f"cc_{m}"] / q[f"ccS_{m}"] - 1)]
    if kind == "M2":   # integrada: forma sem a parte associada ao calendário à posição + próximo adversário à posição
        cal = b * (q[f"cp5_{m}"] / q[f"cpS_{m}"] - 1)
        return np.c_[F - cal, b * (q[f"cp_{m}"] / q[f"cpS_{m}"] - 1)]
    if kind == "M1i":  # sensibilidade: integrada com a concessão coletiva
        cal = b * (q[f"cc5_{m}"] / q[f"ccS_{m}"] - 1)
        return np.c_[F - cal, b * (q[f"cc_{m}"] / q[f"ccS_{m}"] - 1)]
    if kind == "M2s":  # sensibilidade: posição, mas forma e adversário separados
        return np.c_[F, b * (q[f"cp_{m}"] / q[f"cpS_{m}"] - 1)]
    raise KeyError(kind)


def fit_predict(cal, tst, m, kind):
    Xc, Xt = design(cal, m, kind), design(tst, m, kind)
    if Xc.shape[1] == 0:
        return tst["base_" + m].to_numpy(), []
    yc = (cal[m] - cal["base_" + m]).to_numpy()
    beta = np.linalg.lstsq(Xc, yc, rcond=None)[0]
    return tst["base_" + m].to_numpy() + Xt @ beta, beta.round(4).tolist()


def eligible(q, m):
    cols = ["base_" + m, "L5_" + m, f"cp_{m}", f"cp5_{m}", f"cpS_{m}", f"cc_{m}", f"cc5_{m}", f"ccS_{m}"]
    return q[(q.prior_n >= PAR["min_prior"]) & (q.mpg_pre >= PAR["min_mpg"]) & q[cols].notna().all(axis=1) & (q["base_" + m] >= PAR["min_base"][m])]


def boot_rel(err_a, err_b, games, B):
    """Variação relativa do MAE (b ÷ a − 1), bootstrap agrupado por jogo."""
    u, inv = np.unique(games, return_inverse=True)
    sa, sb = np.bincount(inv, err_a), np.bincount(inv, err_b)
    out = []
    for _ in range(B):
        k = RNG.integers(0, len(u), len(u))
        out.append(sb[k].sum() / sa[k].sum() - 1)
    return np.quantile(out, [0.05, 0.95])


def primary(q, o):
    cal_ = q[(q.season_label == PAR["calibracao"]["temporada"])]
    tst_ = q[(q.season_label == PAR["teste"]["temporada"]) & (q.game_date <= PAR["teste"]["ate"])]
    o.append("## 1. Primária — precisão fora da amostra (MAE, mesmos casos para todos os modelos)")
    o.append(f"Calibração: {PAR['calibracao']['temporada']} (coeficientes). Teste: {PAR['teste']['temporada']} até {PAR['teste']['ate']} (nunca usado para ajustar).")
    o.append("| Mercado | n teste | MAE M0 base | M1 atual | M2 integrada | M1i coletiva integrada | M2s posição separada | ΔM2×M1 | coef. M1 | coef. M2 |")
    o.append("|---|---|---|---|---|---|---|---|---|---|")
    pooled_a, pooled_b, games = [], [], []
    res = {}
    for m in METRICS:
        c, t_ = eligible(cal_, m), eligible(tst_, m)
        pr, be = {}, {}
        for k in ("M0", "M1", "M2", "M1i", "M2s"):
            pr[k], be[k] = fit_predict(c, t_, m, k)
        y = t_[m].to_numpy()
        mae = {k: float(np.abs(y - v).mean()) for k, v in pr.items()}
        ea, eb = np.abs(y - pr["M1"]) / mae["M1"], np.abs(y - pr["M2"]) / mae["M1"]   # normalizado pelo MAE do M1 (pesos iguais por mercado)
        pooled_a.append(ea); pooled_b.append(eb); games.append(t_.game_id.to_numpy())
        d = mae["M2"] / mae["M1"] - 1
        res[m] = dict(n=len(t_), mae=mae, d=d)
        o.append(f"| {m} | {len(t_)} | {mae['M0']:.3f} | {mae['M1']:.3f} | {mae['M2']:.3f} | {mae['M1i']:.3f} | {mae['M2s']:.3f} | {d * 100:+.2f}% | {be['M1']} | {be['M2']} |")
    ea, eb, gm = np.concatenate(pooled_a), np.concatenate(pooled_b), np.concatenate(games)
    est = eb.sum() / ea.sum() - 1
    lo, hi = boot_rel(ea, eb, gm, PAR["bootstrap"])
    c = PAR["decisao_primaria"]
    if len(ea) < c["min_n"]:
        v = "INCONCLUSIVO (amostra abaixo do mínimo)"
    elif est <= -c["ganho_min"] and hi < 0:
        v = "CONFIRMADA: a leitura integrada antecipa melhor que a metodologia atual"
    elif lo > -c["ganho_min"]:
        v = "REFUTADA: ganho relevante descartado (IC90 não alcança o ganho mínimo)"
    else:
        v = "INCONCLUSIVO"
    o.append(f"\n**Agregado (pesos iguais por mercado): ΔMAE M2 × M1 = {est * 100:+.2f}% (IC90 por jogo {lo * 100:+.2f}% a {hi * 100:+.2f}%), n = {len(ea)}. Veredito: {v}.**\n")
    return res, v


# ------------------------------------------------------------------ S1: interpretação — o excesso recente persiste conforme a síntese?
def s1(q, o):
    tst = q[(q.season_label == PAR["teste"]["temporada"]) & (q.game_date <= PAR["teste"]["ate"])]
    val = q[(q.season_label == PAR["calibracao"]["temporada"])]
    o.append("## 2. S1 — persistência do excesso recente por síntese (interpretação)")
    o.append("Persistência = inclinação de (real − habitual) sobre (L5 − habitual), sem intercepto; 1 = o excesso continua inteiro, 0 = some. Mercados juntos, normalizados pelo habitual.")
    out = {}
    for lab, d in (("calibração 2025-26 (retrospectivo)", val), ("teste 2026-27 (fora da amostra)", tst)):
        rows = []
        for m in METRICS:
            e = eligible(d, m).copy()
            e["cls"], _, _ = classify(e, m)
            b = e["base_" + m]
            rows.append(pd.DataFrame(dict(cls=e.cls, x=(e["L5_" + m] - b) / b, y=(e[m] - b) / b, g=e.game_id, m=m)))
        R = pd.concat(rows)
        o.append(f"\n**{lab}**\n\n| Síntese | n | persistência | IC90 |\n|---|---|---|---|")
        for k in ["estrutural", "mesma evidência", "contexto contradiz", "sem explicação", "sem tendência"]:
            x = R[R.cls == k]
            if len(x) < 30:
                o.append(f"| {k} | {len(x)} | — | — |"); continue
            sl = (x.x * x.y).sum() / (x.x ** 2).sum()
            u, inv = np.unique(x.g, return_inverse=True)
            xy, xx = np.bincount(inv, x.x * x.y), np.bincount(inv, x.x ** 2)
            bs = [(xy[k_].sum() / xx[k_].sum()) for k_ in (RNG.integers(0, len(u), len(u)) for _ in range(PAR["bootstrap"]))]
            lo, hi = np.quantile(bs, [0.05, 0.95])
            out[(lab, k)] = (len(x), sl, lo, hi, x, )
            o.append(f"| {k} | {len(x)} | {sl:.2f} | {lo:.2f} a {hi:.2f} |")
    # critério S1 (teste): estrutural − mesma evidência
    a, b = out.get(("teste 2026-27 (fora da amostra)", "estrutural")), out.get(("teste 2026-27 (fora da amostra)", "mesma evidência"))
    if a and b:
        xa, xb = a[4], b[4]
        diffs = []
        for _ in range(PAR["bootstrap"]):
            def sl(x):
                u = x.g.unique(); k = RNG.choice(u, len(u)); xx = x.set_index("g").loc[k]
                return (xx.x * xx.y).sum() / (xx.x ** 2).sum()
            diffs.append(sl(xa) - sl(xb))
            if len(diffs) >= 400:
                break
        lo, hi = np.quantile(diffs, [0.05, 0.95])
        d = a[1] - b[1]
        c = PAR["decisao_s1"]
        v = ("APOIA a interpretação" if d >= c["dif_min"] and lo > 0 else "NÃO APOIA" if hi < c["dif_min"] else "INCONCLUSIVO")
        if min(a[0], b[0]) < c["min_n"]:
            v = "INCONCLUSIVO (amostra)"
        o.append(f"\nCritério S1 (teste): persistência estrutural − mesma evidência = {d:+.2f} (IC90 {lo:+.2f} a {hi:+.2f}). {v}.\n")


# ------------------------------------------------------------------ S2: linhas reais das casas (e convergência da P2, só leitura)
def s2(q, rec, p2dir, o, days):
    o.append("## 3. S2 — linhas reais das casas (manhã, sem margem) e convergência")
    if not rec or not p2dir or not Path(p2dir, "p2_convergencia.py").exists():
        o.append("Registros ou código da P2 indisponíveis: S2 não executado."); return
    spec = importlib.util.spec_from_file_location("p2c", Path(p2dir, "p2_convergencia.py"))
    P2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(P2)
    U, Hh = P2.load(rec, days)
    o.append(f"Integridade (leitura da P2, sem alteração): " + " | ".join(P2.INTEG))
    q = q.copy(); q["target_date"] = q.game_date.dt.strftime("%Y-%m-%d")
    rows = []
    for m in METRICS:
        e = q[(q.prior_n >= PAR["min_prior"])].copy()
        e["cls"], e["obs"], e["cal"] = classify(e, m)
        rows.append(e[["target_date", "player_id", "cls", "obs", "cal"]].assign(metric=m))
    K = pd.concat(rows)
    for lab, D in (("Linha da casa (manhã)", Hh), ("Universo de linhas do motor (M3) — convergência da P2", U)):
        if D is None or not len(D):
            o.append(f"{lab}: sem dados."); continue
        X = D.merge(K, on=["target_date", "player_id", "metric"], how="left")
        X["cls"] = X.cls.fillna("sem leitura")
        s = np.where(X.side == "Over", 1, -1)
        X["forma_lado"] = (np.sign(X.obs) == s) & (X.obs.abs() >= AD.REL_CHG)
        ref = "ph" if "ph" in X else "chance"
        o.append(f"\n**{lab}** — {len(X)} linhas, {X.target_date.nunique()} rodadas. Linhas em que a forma recente aponta o lado da linha, por síntese "
                 f"(acerto − probabilidade de referência '{ref}'):\n\n| Síntese | n | acerto | referência | diferença | com convergência (n / acerto) |\n|---|---|---|---|---|---|")
        Y = X[X.forma_lado]
        for k, v in Y.groupby("cls"):
            cv = v[v.conv] if "conv" in v else v.iloc[0:0]
            o.append(f"| {k} | {len(v)} | {v.y.mean():.1%} | {v[ref].mean():.1%} | {(v.y.mean() - v[ref].mean()) * 100:+.1f} p.p. | "
                     f"{len(cv)} / {cv.y.mean():.0%} |" if len(cv) else f"| {k} | {len(v)} | {v.y.mean():.1%} | {v[ref].mean():.1%} | {(v.y.mean() - v[ref].mean()) * 100:+.1f} p.p. | 0 |")
        if lab.startswith("Linha da casa"):
            me = Y[Y.cls == "mesma evidência"]
            c = PAR["decisao_s2"]
            if len(me) < c["min_n"]:
                o.append(f"\nCritério S2: {len(me)} linhas 'mesma evidência' (< {c['min_n']}): INCONCLUSIVO (amostra insuficiente). Segue prospectivo 10–19/12, leitura em 20/12.")
            else:
                ge = me.groupby("game_id").agg(y=("y", "sum"), p=(ref, "sum"), n=("y", "size"))
                bs = [((lambda k: (ge.y.to_numpy()[k].sum() - ge.p.to_numpy()[k].sum()) / ge.n.to_numpy()[k].sum())(RNG.integers(0, len(ge), len(ge))))
                      for _ in range(PAR["bootstrap"])]
                lo, hi = np.quantile(bs, [0.05, 0.95]); d = me.y.mean() - me[ref].mean()
                v = "APOIA (forma de calendário perde para a casa)" if d <= -c["efeito_pp"] / 100 and hi < 0 else "NÃO APOIA" if lo > -c["efeito_pp"] / 100 else "INCONCLUSIVO"
                o.append(f"\nCritério S2: 'mesma evidência' {d * 100:+.1f} p.p. contra a casa (IC90 {lo * 100:+.1f} a {hi * 100:+.1f}). {v}.")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--players", required=True); a.add_argument("--teams", required=True); a.add_argument("--pbp", required=True)
    a.add_argument("--records"); a.add_argument("--p2"); a.add_argument("--out", required=True)
    a.add_argument("--de", default=PAR["s2"]["de"]); a.add_argument("--ate", default=PAR["s2"]["ate"]); a.add_argument("--tag", default="retrospectivo")
    z = a.parse_args()
    import report_game as RGm
    names = RGm.load_registry()[0]
    p, t = PT.load(z.players, z.teams)
    q, info = build(p, t, z.pbp, names)
    o = [f"# Forma recente × adversários enfrentados — avaliação {z.tag}", "", f"Pré-registro: research/contexto_adversarios/PREREGISTRO.md. Posições: {info}.", ""]
    primary(q, o)
    s1(q, o)
    days = sorted(d.name for d in Path(z.records, "reports").glob("20*") if z.de <= d.name <= z.ate) if z.records else []
    s2(q, z.records, z.p2, o, days)
    Path(z.out).mkdir(parents=True, exist_ok=True)
    Path(z.out, f"RESULTADO_{z.tag}.md").write_text("\n".join(o), encoding="utf-8")
    print("\n".join(o))


if __name__ == "__main__":
    main()
