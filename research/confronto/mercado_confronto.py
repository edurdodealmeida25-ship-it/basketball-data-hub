"""Validação de mercado do motor de confronto, DEPOIS da projeção esportiva (item 10).

Entradas (todas já gravadas pelo BDH antes dos jogos; nenhum crédito novo da odds-api.net):
- previsões do TESTE (backtest_confronto.py: previsoes_janela.csv.gz + escadas_janela.npz);
- ODDS_RAW da SportsGameOdds (consenso das casas americanas, 30/11 a 17/12);
- ODDSBR_RAW da odds-api.net (Betano, a casa do Eduardo, 12/12 a 17/12).

Ressalva central: as previsões são REPLAY do backtest (minutos e escalação não são os do pré-jogo daquele
dia). Servem para comparar variantes entre si contra o mesmo mercado, não para medir o painel em produção.

Saídas: comparação de calibração contra o mercado sem margem, retorno na regra do painel (Betano), estudo de
reação exagerada do mercado à forma recente e o relatório por jogo (item 12).
"""
import argparse
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ops"))
import book_audit as BA   # noqa: E402
import odds_br as OB      # noqa: E402
from odds_compare import name_key   # noqa: E402

TAGS = ["V0", "V1", "V3m", "V4", "V5"]
MKT = ["pts", "reb", "ast", "fg3m"]
ET = "America/New_York"
REGRA = dict(odd_min=1.50, folga=0.12)      # painel: odd ≥ 1,50, odd ≥ odd mínima do motor, chance > casa sem margem + 12 p.p.


def _utc(x):
    t = pd.Timestamp(x)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def load_sgo(mdir):
    parts = []
    for d in sorted(Path(mdir).iterdir()):
        if d.is_dir():
            m = BA.load_market(d)
            if len(m):
                parts.append(m)
    m = pd.concat(parts, ignore_index=True)
    m = m.sort_values("fetched").groupby(["event", "key", "metric"]).tail(1)
    m["game_date"] = m.start.dt.tz_convert(ET).dt.tz_localize(None).dt.normalize()
    m["min_antes"] = (m.start - m.fetched).dt.total_seconds() / 60
    return m.reset_index(drop=True)


def load_betano(mdir):
    rows = []
    for f in sorted(Path(mdir).glob("*/BDH_*_ODDSBR_RAW_*.json.gz")):
        try:
            d = json.loads(gzip.decompress(f.read_bytes()))
        except Exception:   # noqa: BLE001
            continue
        ft = _utc(d.get("fetched_at_utc"))
        mode = d.get("mode")
        starts = {str(e["event_id"]): pd.Timestamp(int(e["start_time"]), unit="s", tz="UTC") for e in d.get("events") or []}
        for (eid, book, key, metric), lines in OB.price_table(d.get("snapshots") or {}).items():
            st = starts.get(eid)
            if book != "betano" or st is None or ft >= st:
                continue
            ml = OB.main_line(lines)
            for (side, L), (odd, _, _) in lines.items():
                rows.append(dict(event=eid, start=st, fetched=ft, modo=mode, key=key, metric=metric, side=side, line=float(L), odd=float(odd),
                                 linha_principal=ml))
    b = pd.DataFrame(rows)
    last = b.groupby(["event", "key", "metric"]).fetched.transform("max")
    b = b[b.fetched == last].copy()                    # todas as linhas da ÚLTIMA coleta antes do jogo
    b["game_date"] = b.start.dt.tz_convert(ET).dt.tz_localize(None).dt.normalize()
    b["min_antes"] = (b.start - b.fetched).dt.total_seconds() / 60
    return b.reset_index(drop=True)


def ladder_prob(lad, tag, metric, rows, line):
    """P(over) na linha da escada (linhas x,5). NaN fora da escada."""
    A = lad[f"{metric}__{tag}"]
    i = np.round(np.asarray(line, float) - 0.5).astype(int)
    ok = np.isclose(np.asarray(line, float) % 1, 0.5) & (i >= 0) & (i < A.shape[1])
    out = np.full(len(rows), np.nan)
    out[ok] = A[np.asarray(rows)[ok], i[ok]].astype(float)
    return out


def boot_mean(x, dates, reps=2000, seed=5):
    df = pd.DataFrame(dict(x=x, d=dates)).dropna().groupby("d").x.agg(["sum", "size"])
    if df.empty:
        return np.nan, np.nan, np.nan, 0
    S, N = df["sum"].to_numpy(), df["size"].to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(S), size=(reps, len(S)))
    b = S[idx].sum(1) / N[idx].sum(1)
    return float(S.sum() / N.sum()), float(np.quantile(b, .05)), float(np.quantile(b, .95)), int(N.sum())


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def logreg(X, y, iters=50, l2=1e-3):
    w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (p - y) + l2 * w
        H = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.eye(len(w))
        w -= np.linalg.solve(H, g)
    return w


def informacao_alem_do_mercado(df, tag):
    """Deixa uma data de fora: logit(y) ~ logit(casa) + logit(modelo). Se o modelo não traz nada além do mercado,
    o Brier da combinação não melhora o do mercado sozinho."""
    d = df.dropna(subset=["p_mkt", f"p_{tag}"])
    out_c, out_m = np.full(len(d), np.nan), np.full(len(d), np.nan)
    y = d.y.to_numpy(float)
    Xc = np.column_stack([np.ones(len(d)), logit(d.p_mkt.to_numpy()), logit(d[f"p_{tag}"].to_numpy())])
    Xm = Xc[:, :2]
    dates = d.game_date.to_numpy()
    for dt in np.unique(dates):
        te = dates == dt
        wc, wm = logreg(Xc[~te], y[~te]), logreg(Xm[~te], y[~te])
        out_c[te] = 1 / (1 + np.exp(-Xc[te] @ wc)); out_m[te] = 1 / (1 + np.exp(-Xm[te] @ wm))
    w_all = logreg(Xc, y)
    return (out_c - y) ** 2 - (out_m - y) ** 2, dates, w_all


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True); ap.add_argument("--market", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--names", help="csv player_id,player (a base da billmill não traz nome; o BDH grava em *_PARTICIPACAO_*)")
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    P = pd.read_csv(Path(z.pred) / "previsoes_janela.csv.gz", dtype={"game_id": str}, parse_dates=["game_date"])
    lad = np.load(Path(z.pred) / "escadas_janela.npz")
    if "player_name" not in P and z.names:
        nm = pd.read_csv(z.names, header=None, names=["player_id", "player_name"]).drop_duplicates("player_id")
        P = P.merge(nm, on="player_id", how="left")
    if "player_name" not in P:
        raise SystemExit("previsões sem player_name: não há como casar com as casas")
    P["key"] = P.player_name.map(name_key)
    P["row"] = np.arange(len(P))
    res = {}

    # ---------- A) consenso das casas americanas (linha principal, sem margem)
    S = load_sgo(z.market)
    S = S[S.line.notna() & S.odd_over.notna() & S.odd_under.notna()]
    rows = []
    for m in MKT:
        j = S[S.metric == m].merge(P[["key", "game_date", "row", m, f"{m}_temporada", f"{m}_L10", f"{m}_V0", f"{m}_V1", f"{m}_V3m", f"{m}_V5",
                                     "player_name", "game_id", "prior_games"]], on=["key", "game_date"], how="inner")
        if j.empty:
            continue
        j["p_mkt"] = [BA.no_vig(a, b) for a, b in zip(j.odd_over, j.odd_under)]
        j["y"] = (j[m] > j.line).astype(float)
        j.loc[np.isclose(j[m], j.line), "y"] = np.nan
        for t in TAGS:
            j[f"p_{t}"] = ladder_prob(lad, t, m, j.row, j.line)
        j["metric"] = m
        j = j.rename(columns={m: "real", f"{m}_temporada": "temporada", f"{m}_L10": "L10", f"{m}_V0": "mu_V0", f"{m}_V1": "mu_V1",
                              f"{m}_V3m": "mu_V3m", f"{m}_V5": "mu_V5"})
        rows.append(j)
    C = pd.concat(rows, ignore_index=True).dropna(subset=["y"])
    C.to_csv(out / "mercado_consenso_casado.csv.gz", index=False)
    cal = []
    for m in MKT + ["todos"]:
        d = C if m == "todos" else C[C.metric == m]
        if d.empty:
            continue
        bm = (d.p_mkt - d.y) ** 2
        r = dict(mercado=m, n=len(d), dias=d.game_date.nunique(), brier_casa=float(bm.mean()), acerto_lado_casa_over=float(d.y.mean()))
        for t in TAGS:
            bt = (d[f"p_{t}"] - d.y) ** 2
            dl, lo, hi, _ = boot_mean((bt - bm).to_numpy(), d.game_date.to_numpy())
            r.update({f"brier_{t}": float(bt.mean()), f"d_{t}_vs_casa": dl, f"d_{t}_ic90": f"[{lo:+.4f}, {hi:+.4f}]"})
            dd, dates, w = informacao_alem_do_mercado(d, t)
            dl, lo, hi, _ = boot_mean(dd, dates)
            r.update({f"combo_{t}_menos_casa": dl, f"combo_{t}_ic90": f"[{lo:+.4f}, {hi:+.4f}]", f"peso_modelo_{t}": float(w[2])})
        cal.append(r)
    pd.DataFrame(cal).to_csv(out / "calibracao_vs_casa.csv", index=False)
    res["consenso"] = dict(linhas=len(C), dias=int(C.game_date.nunique()), de=str(C.game_date.min().date()), ate=str(C.game_date.max().date()))

    # ---------- B) reação exagerada à forma recente (consenso, linha principal)
    ov = []
    for m in MKT + ["todos"]:
        d = C if m == "todos" else C[C.metric == m]
        d = d[d.temporada.notna() & d.L10.notna() & (d.prior_games >= 10)].copy()
        sc = d.temporada.clip(lower=1.0)
        d["forma"] = (d.L10 - d.temporada) / sc                       # forma recente relativa ao padrão da temporada
        d["linha_rel"] = (d.line - d.temporada) / sc                  # quanto a linha se afasta do padrão
        d["res_linha"] = (d.real - d.line) / sc
        for tag in ("V0", "V1", "V3m"):
            d[f"res_{tag}"] = (d.real - d[f"mu_{tag}"]) / sc
        dates = d.game_date.to_numpy()
        rng = np.random.default_rng(3)
        ud = np.unique(dates)

        def slope(yv, xv):
            X = np.column_stack([np.ones(len(xv)), xv])
            return float(np.linalg.lstsq(X, yv, rcond=None)[0][1])
        r = dict(mercado=m, n=len(d))
        for name, col in (("linha_segue_forma", "linha_rel"), ("real_menos_linha", "res_linha"), ("real_menos_V0", "res_V0"),
                          ("real_menos_V1", "res_V1"), ("real_menos_V3m", "res_V3m")):
            b0 = slope(d[col].to_numpy(), d.forma.to_numpy())
            bs = []
            for _ in range(500):
                pick = rng.choice(ud, len(ud))
                dd = pd.concat([d[dates == x] for x in pick])
                bs.append(slope(dd[col].to_numpy(), dd.forma.to_numpy()))
            r[name] = b0; r[name + "_ic90"] = f"[{np.quantile(bs, .05):+.3f}, {np.quantile(bs, .95):+.3f}]"
        q = pd.qcut(d.forma, 3, labels=["forma fria", "neutra", "forma quente"])
        for lab, g in d.groupby(q, observed=True):
            r[f"over_{lab}"] = float(g.y.mean()); r[f"n_{lab}"] = len(g)
        ov.append(r)
    pd.DataFrame(ov).to_csv(out / "reacao_forma_recente.csv", index=False)

    # ---------- C) Betano: regra do painel e lado do modelo
    B = load_betano(z.market)
    B = B.merge(P[["key", "game_date", "row", "player_name", "game_id", "team_id", "opp_team_id", "prior_games"] + MKT], on=["key", "game_date"], how="inner")
    B["real"] = [r[r_m] for r_m, r in zip(B.metric, B[MKT].to_dict("records"))]
    for t in TAGS:
        po = np.full(len(B), np.nan)
        for m in MKT:
            k = (B.metric == m).to_numpy()
            po[k] = ladder_prob(lad, t, m, B.row[k], B.line[k])
        B[f"p_{t}"] = np.where(B.side == "over", po, 1 - po)
    # casa sem margem: só na linha em que a Betano oferece os dois lados
    both = B.pivot_table(index=["event", "key", "metric", "line"], columns="side", values="odd", aggfunc="last")
    both = both.dropna(subset=[c for c in ("over", "under") if c in both]).reset_index()
    both["nv_over"] = [BA.no_vig(a, b) for a, b in zip(both.over, both.under)]
    B = B.merge(both[["event", "key", "metric", "line", "nv_over"]], on=["event", "key", "metric", "line"], how="left")
    B["nv"] = np.where(B.side == "over", B.nv_over, 1 - B.nv_over)
    B["win"] = np.where(B.side == "over", B.real > B.line, B.real < B.line).astype(float)
    B.loc[np.isclose(B.real, B.line), "win"] = np.nan
    B["ret"] = np.where(B.win == 1, B.odd - 1, -1.0)
    B.loc[B.win.isna(), "ret"] = np.nan
    B.to_csv(out / "betano_casado.csv.gz", index=False)
    roi = []
    for t in TAGS:
        p = B[f"p_{t}"]
        regra = (B.odd >= REGRA["odd_min"]) & (B.odd >= 1 / p) & B.nv.notna() & (p > B.nv + REGRA["folga"])
        ev = p * B.odd - 1
        for nome, mask in (("regra do painel", regra), ("valor esperado > 5%, odd ≥ 1,50", (ev > .05) & (B.odd >= 1.5)),
                           ("lado do modelo na linha principal", B.nv.notna() & np.isclose(B.line, B.linha_principal.astype(float)) & (p > .5))):
            d = B[mask & B.ret.notna()].copy()
            d["ev"] = ev[mask & B.ret.notna()]
            d = d.sort_values("ev").groupby(["event", "key", "metric"]).tail(1)     # uma entrada por jogador e mercado
            mu, lo, hi, n = boot_mean(d.ret.to_numpy(), d.game_date.to_numpy())
            roi.append(dict(variante=t, criterio=nome, n=n, acerto=float(d.win.mean()) if n else np.nan, chance_media=float(d[f"p_{t}"].mean()) if n else np.nan,
                            odd_media=float(d.odd.mean()) if n else np.nan, retorno_por_unidade=mu, ic90=f"[{lo:+.3f}, {hi:+.3f}]" if n else ""))
    pd.DataFrame(roi).to_csv(out / "betano_retorno.csv", index=False)
    res["betano"] = dict(linhas=len(B), dias=int(B.game_date.nunique()), de=str(B.game_date.min().date()), ate=str(B.game_date.max().date()))
    (out / "mercado_meta.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print(json.dumps(res, ensure_ascii=False))
    print(pd.DataFrame(cal).to_string()); print(pd.DataFrame(ov).to_string()); print(pd.DataFrame(roi).to_string())


if __name__ == "__main__":
    main()
