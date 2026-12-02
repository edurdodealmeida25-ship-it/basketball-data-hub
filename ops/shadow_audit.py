"""BDH — conferência dos experimentos em sombra A, B e C (manhã seguinte). Não altera relatórios, seleções nem a auditoria.

Para a rodada D: para cada jogador × métrica, usa o último registro SOMBRA gravado ANTES do início do jogo (prioridade T60 > T30 >
PRELIMINAR), junta o resultado real e grava, só por acréscimo, em records/ops/sombra_avaliacao.csv. Depois reescreve o resumo
acumulado records/ops/sombra_resumo.csv (erro absoluto do V7.1 × experimento, Brier das seleções, taxa de acerto com e sem o filtro C),
com intervalo de 95% por reamostragem de jogos (dependência dentro do jogo).

Critério de leitura fixado antes (Eduardo, 02/12): nada é promovido por ganho retrospectivo; a sombra é a confirmação prospectiva
independente e só é discutida com ≥ 10 rodadas e IC que exclua zero.
Uso: python ops_src/ops/shadow_audit.py --records records --players data/processed/players_regular.parquet --day 2026-12-02
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

PRIO = {"T60": 0, "T30": 1, "PRELIMINAR": 2}
M = ["pts", "reb", "ast", "fg3m"]


def pick_pregame(files):
    """Último registro pré-jogo por jogador × métrica, preferindo T60."""
    fr = [pd.read_csv(f, dtype={"game_id": str}) for f in files]
    fr = [x for x in fr if len(x)]
    if not fr:
        return pd.DataFrame()
    d = pd.concat(fr, ignore_index=True)
    d = d[pd.to_datetime(d.generated_at_utc, utc=True) < pd.to_datetime(d.start_utc, utc=True)]
    d["prio"] = d["mode"].map(PRIO).fillna(9)
    d = d.sort_values(["prio", "generated_at_utc"], ascending=[True, False])
    return d.drop_duplicates(["game_id", "player_id", "metric"]).drop(columns="prio")


def actuals(players, day):
    p = pd.read_parquet(players) if str(players).endswith(".parquet") else pd.read_csv(players)
    p = p[pd.to_datetime(p.game_date).dt.normalize() == pd.Timestamp(day)]
    p = p.assign(player_id=pd.to_numeric(p.player_id).astype("int64"))
    keep = ["player_id", "minutes_numeric"] + [m for m in M if m in p]
    p = p[keep].groupby("player_id", as_index=False).sum()
    return p.melt(id_vars=["player_id", "minutes_numeric"], value_vars=M, var_name="metric", value_name="actual")


def hit(actual, side, line):
    return np.where(np.asarray(side) == "Over", np.asarray(actual, float) > np.asarray(line, float), np.asarray(actual, float) < np.asarray(line, float))


def evaluate_day(records, players, day):
    files = sorted((Path(records) / "reports" / day).glob(f"BDH_{day}_*_SOMBRA_*.csv"))
    d = pick_pregame(files)
    if d.empty:
        return d
    a = actuals(players, day)
    d = d.merge(a, on=["player_id", "metric"], how="inner")
    d = d[d.minutes_numeric > 0].copy()
    d["err_v71"] = (d.v71_mean - d.actual).abs()
    d["err_A"] = (d.A_mean - d.actual).abs()
    d["err_B"] = (d.B_mean - d.actual).abs()
    if "selecionado" in d:
        s = d.selecionado.fillna(False).astype(bool)
        d.loc[s, "acerto"] = hit(d.loc[s, "actual"], d.loc[s, "side"], d.loc[s, "line"]).astype(float)
    d["avaliado_em_utc"] = pd.Timestamp.now(tz="UTC").isoformat()
    return d


def boot(x, groups, n=2000, seed=7):
    x, groups = np.asarray(x, float), np.asarray(groups)
    if len(x) == 0:
        return (np.nan, np.nan, np.nan)
    u = np.unique(groups)
    idx = {g: np.where(groups == g)[0] for g in u}
    rng = np.random.default_rng(seed)
    bs = [x[np.concatenate([idx[g] for g in rng.choice(u, len(u))])].mean() for _ in range(n)]
    return float(x.mean()), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (c - h, c + h)


def summary(L):
    rows = []
    g = L.target_date.astype(str) + "|" + L.game_id.astype(str)
    rodadas = L.target_date.nunique()
    # A: só leituras marcadas (companheiros de quem volta)
    for m in M:
        x = L[(L.metric == m) & L.A_flag.astype(str).str.lower().eq("true")]
        dm = boot(x.err_A - x.err_v71, g[x.index])
        rows.append(dict(experimento="A", recorte=f"{m}: companheiros na janela de retorno", rodadas=rodadas, n=len(x), jogos=g[x.index].nunique(),
                         ref=x.err_v71.mean(), alt=x.err_A.mean(), dif=dm[0], lo=dm[1], hi=dm[2], medida="erro absoluto médio (alt − V7.1)"))
    # B: pontos, população do estudo (≥ 15 min projetados pelo V3)
    x = L[(L.metric == "pts") & (L.v3_min >= 15) & L.B_mean.notna()]
    dm = boot(x.err_B - x.err_v71, g[x.index])
    rows.append(dict(experimento="B", recorte="pts, V3 ≥ 15 min", rodadas=rodadas, n=len(x), jogos=g[x.index].nunique(), ref=x.err_v71.mean(), alt=x.err_B.mean(),
                     dif=dm[0], lo=dm[1], hi=dm[2], medida="erro absoluto médio (alt − V7.1)"))
    # Seleções
    S = L[L.selecionado.fillna(False).astype(str).str.lower().eq("true") & L.acerto.notna()] if "selecionado" in L else L.iloc[:0]
    if len(S):
        y = S.acerto.astype(float)
        for e in ("A", "B"):
            c = "chance_" + e
            if c in S:
                ok = S[c].notna()
                db = boot((S.loc[ok, c] - y[ok]) ** 2 - (S.loc[ok, "chance_prod"] - y[ok]) ** 2, g[S.index][ok])
                rows.append(dict(experimento=e, recorte="seleções: Brier", rodadas=rodadas, n=int(ok.sum()), jogos=g[S.index][ok].nunique(),
                                 ref=float(((S.loc[ok, "chance_prod"] - y[ok]) ** 2).mean()), alt=float(((S.loc[ok, c] - y[ok]) ** 2).mean()),
                                 dif=db[0], lo=db[1], hi=db[2], medida="Brier (alt − produção)"))
        keep = S.C_mantem.astype(str).str.lower().eq("true")
        for lab, mask in (("mantidas pela regra C", keep), ("excluídas pela regra C", ~keep)):
            k, n = int(S.acerto[mask].sum()), int(mask.sum())
            lo, hi = wilson(k, n)
            rows.append(dict(experimento="C", recorte=lab, rodadas=rodadas, n=n, jogos=g[S.index][mask].nunique(), ref=float(S.chance_prod[mask].mean()) if n else np.nan,
                             alt=k / n if n else np.nan, dif=(k / n - S.chance_prod[mask].mean()) if n else np.nan, lo=lo, hi=hi,
                             medida="taxa de acerto (alt) × chance média (ref); IC de Wilson da taxa"))
    # D: leitura coletiva — (1) todas as leituras: resíduo do V7.1 por classe do potencial do time; (2) seleções por relação
    if "D_classe" in L:
        for camada, ms in (("principal", ["pts", "fg3m"]), ("secundário", ["reb", "ast"])):
            for k in ("elevado", "reduzido"):
                x = L[L.metric.isin(ms) & L.D_classe.eq(k)]
                r = boot(x.actual - x.v71_mean, g[x.index])
                rows.append(dict(experimento="D", recorte=f"{camada}: time {k} (todas as leituras)", rodadas=rodadas, n=len(x), jogos=g[x.index].nunique(),
                                 ref=np.nan, alt=np.nan, dif=r[0], lo=r[1], hi=r[2], medida="resíduo médio real − V7.1 (sinal esperado: + elevado, − reduzido)"))
        if len(S) and "D_relacao" in S:
            for camada, ms in (("principal", ["pts", "fg3m"]), ("secundário", ["reb", "ast"])):
                for rel in ("conflito", "apoio", "neutro"):
                    mask = S.metric.isin(ms) & S.D_relacao.eq(rel)
                    k, n = int(S.acerto[mask].sum()), int(mask.sum())
                    lo, hi = wilson(k, n)
                    rows.append(dict(experimento="D", recorte=f"seleções {camada}: {rel}", rodadas=rodadas, n=n, jogos=g[S.index][mask].nunique(),
                                     ref=float(S.chance_prod[mask].mean()) if n else np.nan, alt=k / n if n else np.nan,
                                     dif=(k / n - S.chance_prod[mask].mean()) if n else np.nan, lo=lo, hi=hi,
                                     medida="taxa de acerto (alt) × chance média (ref); IC de Wilson da taxa"))
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True); ap.add_argument("--players", required=True); ap.add_argument("--day", required=True)
    z = ap.parse_args()
    ops = Path(z.records) / "ops"; ops.mkdir(parents=True, exist_ok=True)
    led = ops / "sombra_avaliacao.csv"
    L = pd.read_csv(led, dtype={"game_id": str, "target_date": str}) if led.exists() and led.stat().st_size else pd.DataFrame()
    if len(L) and (L.target_date == z.day).any():
        print(json.dumps(dict(dia=z.day, situacao="já avaliado; registro mantido")))
    else:
        d = evaluate_day(z.records, z.players, z.day)
        if d.empty:
            print(json.dumps(dict(dia=z.day, situacao="sem registros de sombra pré-jogo ou sem resultados")))
        else:
            d["target_date"] = z.day
            L = pd.concat([L, d], ignore_index=True)
            L.to_csv(led, index=False)
            print(json.dumps(dict(dia=z.day, leituras=len(d), selecoes=int(d.get("acerto", pd.Series(dtype=float)).notna().sum()))))
    if len(L):
        R = summary(L.reset_index(drop=True))
        R.to_csv(ops / "sombra_resumo.csv", index=False)
        print(R.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
