"""BDH — experimentos paralelos EM SOMBRA (Eduardo, 02/12: "A, B e C em sombra").

Nada aqui altera o V3, o V7.1, as seleções, os relatórios ou o layout. Cada execução T-60 grava, ANTES do jogo, um arquivo
BDH_<data>_<MODO>_SOMBRA_<stamp>.csv com o que cada experimento teria dito; a auditoria da manhã (ops/shadow_audit.py)
confere com o resultado real e acumula. Parâmetros congelados em ops/shadow_experiments.json (ajustados só em 2024-26).

  A  Alerta de retorno de jogador-chave: companheiros nos 5 jogos a partir do retorno de quem tinha ≥ 25 min/jogo
     (≥ 8 das últimas 15 aparições) e ficou ≥ 5 jogos fora. Média em sombra = V7.1 + deslocamento fixo por métrica.
  B  Redistribuição por desfalque declarado (pontos): método de redistribuição do próprio motor com o status do boletim
     (fora = 0); correção linear congelada sobre a média do V7.1.
  C  Regra de seleção sem Under 'forte' e sem gatilho de defesa por função: filtro sobre as seleções entregues.
  D  Leitura coletiva do jogo (Eduardo, 02/12 19h13Z): o potencial do time no confronto (ops/potential.py, já gravado em cada
     execução) contra o lado da seleção — Over com o time 'reduzido' na métrica coletiva ligada, ou Under com 'elevado' = conflito.
     Pares fixos: pts↔posses e cestas de 3↔tentativas de 3 (as duas validadas: principal); rebotes↔rebotes disponíveis e
     assistências↔assistências do time (contextuais: secundário). Nada é filtrado; só registra conflito/apoio/neutro.

As probabilidades em sombra usam a MESMA distribuição congelada do V7.1 (empírica em pontos, binomial negativa nas demais),
apenas avaliada na média alternativa. Uso (na raiz do checkout do motor):
  python ops_src/ops/shadow_experiments.py --players P --teams T --rec-dir <registro> --out <pasta> --mode T60 --selections <SELECOES.csv> --classes <CLASSES.csv>
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / "shadow_experiments.json").read_text())
M = ["pts", "reb", "ast", "fg3m"]


# ---------------------------------------------------------------- A: retornos (só histórico anterior ao dia + boletim)
def key_returns(p, t, team_ids, date, status, cfg=None):
    """Jogadores-chave cujo retorno coloca o jogo de hoje na janela de 0–4 jogos após o retorno.
    j = 0: volta hoje (ausente ≥ N jogos e não declarado fora); j = 1..4: voltou há j jogos do time.
    Mesma definição do estudo (research/analysis/a3b_returns_240.py), com o boletim no lugar de 'quem jogou' em j = 0."""
    cfg = cfg or CFG["A"]
    k = cfg["chave"]
    date = pd.Timestamp(date).normalize()
    p = p[(pd.to_datetime(p.game_date) < date) & (p.minutes_numeric > 0)]
    t = t[pd.to_datetime(t.game_date) < date]
    st = status or {}
    rows = []
    for tid in team_ids:
        tg = t[t.team_id == tid].sort_values("game_date")
        if tg.empty:
            continue
        season = tg.season_label.iloc[-1]
        games = tg[tg.season_label == season].game_id.tolist()
        pos = {g: i for i, g in enumerate(games)}
        v = p[(p.team_id == tid) & (p.season_label == season) & p.game_id.isin(pos)]
        n_today = len(games)
        for pid, h in v.groupby("player_id"):
            h = h.assign(k=h.game_id.map(pos)).sort_values("k")
            ks, mins = h.k.tolist(), h.minutes_numeric.tolist()

            def is_key(upto):  # aparições anteriores ao índice 'upto' da lista
                prev = mins[max(0, upto - k["janela_aparicoes"]):upto]
                return len(prev) >= k["min_aparicoes"] and float(np.mean(prev)) >= k["min_media_minutos"], (float(np.mean(prev)) if prev else np.nan)

            s = st.get((int(pid), int(tid)), "nao_listado")
            # j = 0: volta hoje?
            gap0 = n_today - ks[-1] - 1
            ok, mpg = is_key(len(ks))
            if gap0 >= k["min_jogos_ausente"] and ok:
                rows.append(dict(team_id=int(tid), returning_id=int(pid), j=0, missed=int(gap0), mpg_before=round(mpg, 1), status=s,
                                 aplica=s not in cfg["status_sem_ajuste"]))
                continue
            # j = 1..4: retorno recente
            for i in range(1, len(ks)):
                j = n_today - ks[i]
                if not (1 <= j < k["jogos_apos_retorno"]):
                    continue
                gap = ks[i] - ks[i - 1] - 1
                ok, mpg = is_key(i)
                if gap >= k["min_jogos_ausente"] and ok:
                    rows.append(dict(team_id=int(tid), returning_id=int(pid), j=int(j), missed=int(gap), mpg_before=round(mpg, 1), status=s,
                                     aplica=s not in cfg["status_sem_ajuste"]))
    return pd.DataFrame(rows, columns=["team_id", "returning_id", "j", "missed", "mpg_before", "status", "aplica"])


def a_mean(v71, metric, flagged, cfg=None):
    cfg = cfg or CFG["A"]
    return np.clip(v71 + (cfg["deslocamento_media"][metric] if flagged else 0.0), 0, None)


# ---------------------------------------------------------------- B: redistribuição declarada (pontos)
def b_mean(v71, v3_min, redis_min, rel, metric="pts", cfg=None):
    """Fórmula idêntica à do experimento do relatório: v71 + ((Z − mu)/sd)·b, recortado em 0.
    Z = [redis_min × v71 / max(v3_min, 1), rel × v71]. Atenção: com Z = 0 a correção não é zero (o ajuste é centrado)."""
    c = (cfg or CFG["B"]["metricas"])[metric]
    v71, v3_min = np.asarray(v71, float), np.asarray(v3_min, float)
    Z = np.column_stack([np.nan_to_num(np.asarray(redis_min, float)) * v71 / np.clip(v3_min, 1, None), np.nan_to_num(np.asarray(rel, float)) * v71])
    return np.clip(v71 + ((Z - np.array(c["mu"])) / np.array(c["sd"])) @ np.array(c["b"]), 0, None)


# ---------------------------------------------------------------- C: filtro da regra de seleção
def c_exclusion(klass, side, why):
    motivos = []
    if str(side) == "Under" and str(klass) == "Convergência forte":
        motivos.append("Under forte")
    if "vs função" in str(why or ""):
        motivos.append("defesa por função")
    return "; ".join(motivos)


def d_relation(side, klass):
    """conflito / apoio / neutro entre o lado da seleção e a classe do potencial coletivo do time."""
    if klass not in ("elevado", "reduzido") or side not in ("Over", "Under"):
        return "neutro"
    return "apoio" if (side == "Over") == (klass == "elevado") else "conflito"


def d_lookup(pot):
    """{(team_id, métrica do jogador): (métrica coletiva, classe, camada)} a partir do arquivo POTENCIAL da execução."""
    if pot is None or not len(pot):
        return {}
    pairs = CFG["D"]["pares"]
    p = pot[pot.team_id.notna()].copy()
    p["team_id"] = pd.to_numeric(p.team_id).astype("int64")
    idx = {(int(r.team_id), r.metric): (r.klass, r.tier) for r in p.itertuples()}
    out = {}
    for tid in set(p.team_id):
        for m, tm in pairs.items():
            if (tid, tm) in idx:
                out[(tid, m)] = (tm,) + idx[(tid, tm)]
    return out


def side_chance(p_over, side):
    return float(p_over) if side == "Over" else float(1.0 - p_over)


# ---------------------------------------------------------------- motor congelado (somente leitura)
def engine_state(players, teams, rec, root):
    """Refaz, com o código congelado, a média e a distribuição do V7.1 dos jogadores-alvo (mesmo caminho de ops/v71_probs.py)
    e a redistribuição com o status declarado. Confere a média com o registro; quem não bate fica sem sombra."""
    sys.path.insert(0, str(HERE))
    import v71_probs as VP
    av, bdh_io, cd, ft, md, pv = VP.load_engine(root)
    meta = json.loads((rec / "manifest.json").read_text())
    date = pd.Timestamp(meta["target_date"]).normalize()
    p = bdh_io.standardize(bdh_io.read_any(players), "players")
    t = bdh_io.standardize(bdh_io.read_any(teams), "teams")
    p, t = p[p.game_date < date].copy(), t[t.game_date < date].copy()
    fx = bdh_io.validate_fixtures(pd.read_csv(rec / "fixtures.csv", dtype={"game_id": str}))
    P, T = pv.build_target(p, t, fx, date)
    F0, R = ft.build(P, T)
    R["is_target"] = R.game_id.isin(set(fx.game_id))
    sp = rec / "status_pre_jogo.csv"
    status = av.load_status(str(sp), fx) if sp.exists() and sp.stat().st_size > 0 else None
    st = {} if status is None else {(int(a), int(b)): c for a, b, c in zip(status.player_id, status.team_id, status.status)}
    pair = list(zip(R.player_id, R.team_id))
    override = pd.Series([0.0 if (R.is_target.iat[i] and st.get(k) == "out") else np.nan for i, k in enumerate(pair)], index=R.index)
    red = ft.redistribution(R, None, p_override=override)
    red = pd.concat([R[pv.KEY], red[["redis_min", "rel_tsa", "rel_ast", "rel_reb"]]], axis=1)[R.is_target.to_numpy()]
    F = pv.with_redis(F0, R, override)
    E = F[(F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna()].reset_index(drop=True)
    tgt = E.synthetic.to_numpy()
    seasons = sorted(E.season_label.unique())
    hist = ~tgt
    calib_tgt = (E.season_label == seasons[-2]).to_numpy() & hist
    calib_fit = E.season_label.isin(seasons[:-2]).to_numpy()
    reg = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str}).set_index(pv.KEY)
    keys = E.loc[tgt, pv.KEY].reset_index(drop=True)
    mn = pd.Series(E.v3_min.to_numpy(), index=E.index)
    means, dists = {}, {}
    for s in md.M:
        X = md.stat_matrix(E, s, mn, ["decomp"]).to_numpy(float)
        y = E[s].to_numpy(float)
        mean = np.clip(md.pred_lin(md.fit_lin(X[hist], y[hist]), X), 0, None)[tgt]
        oos = np.clip(md.pred_lin(md.fit_lin(X[calib_fit], y[calib_fit]), X), 0, None)
        dists[s] = (md.CountNB() if cd.MEDIAN_METHOD[s] == "nb" else md.Uncertainty()).fit(oos[calib_tgt], y[calib_tgt])
        rec_mean = np.array([float(reg.loc[tuple(k), "dec_mean_" + s]) if tuple(k) in reg.index else np.nan for k in keys.itertuples(index=False)])
        means[s] = np.where(np.isclose(rec_mean, mean, atol=1e-6), mean, np.nan)
    base = keys.copy()
    base["v3_min"] = E.v3_min[tgt].to_numpy()
    for s in md.M:
        base["v71_" + s] = means[s]
    base = base.merge(red, on=pv.KEY, how="left")
    return dict(date=date, p=p, t=t, fx=fx, st=st, base=base, dists=dists, meta=meta)


def prob_over(dist, mean, line):
    mean = np.atleast_1d(np.asarray(mean, float))
    return dist.prob_over(mean, np.full(len(mean), float(line)))


def build_rows(S, sel=None, cls=None, mode="T60", now=None, pot=None):
    """Junta A, B e C numa linha por jogador × métrica (todos os elegíveis) + campos da seleção quando houver."""
    now = pd.Timestamp(now or pd.Timestamp.now(tz="UTC"))
    base, fx = S["base"], S["fx"]
    fx = fx.assign(start=pd.to_datetime(fx.start_utc, utc=True))
    base = base.merge(fx[["game_id", "start"]], on="game_id", how="left")
    base = base[base.start > now]                                     # só jogos ainda não iniciados (registro pré-jogo)
    ret = key_returns(S["p"], S["t"], sorted(set(base.team_id)), S["date"], S["st"])
    rows = []
    sel_idx = {}
    if sel is not None and len(sel):
        s1 = sel[sel.best.astype(str).str.lower().eq("true")] if "best" in sel else sel
        sel_idx = {(int(r.player_id), r.metric): r for r in s1.itertuples()}
    dl = d_lookup(pot)
    why = {} if cls is None or not len(cls) else {(int(r.player_id), r.metric): r.why for r in cls.itertuples()}
    for r in base.itertuples():
        tr = ret[(ret.team_id == r.team_id) & (ret.returning_id != r.player_id)]
        ta = tr[tr.aplica]
        flag = len(ta) > 0
        for m in M:
            v = getattr(r, "v71_" + m)
            if not np.isfinite(v):
                continue
            rel = getattr(r, {"ast": "rel_ast", "reb": "rel_reb"}.get(m, "rel_tsa"))
            row = dict(mode=mode, target_date=str(S["date"].date()), generated_at_utc=now.isoformat(), projection_run_id=S["meta"].get("run_id"),
                       versao=CFG["versao"], game_id=r.game_id, start_utc=r.start.isoformat(), team_id=int(r.team_id), player_id=int(r.player_id),
                       metric=m, v3_min=round(float(r.v3_min), 3), v71_mean=round(float(v), 4),
                       A_flag=flag, A_retornos=";".join(f"{x.returning_id}:j{x.j}:{x.status}" for x in tr.itertuples()),
                       A_mean=round(float(a_mean(v, m, flag)), 4),
                       B_redis_min=round(float(np.nan_to_num(r.redis_min)), 4), B_rel=round(float(np.nan_to_num(rel)), 4),
                       B_mean=round(float(b_mean([v], [r.v3_min], [r.redis_min], [rel], m)[0]), 4) if m in CFG["B"]["metricas"] else np.nan)
            dk = dl.get((int(r.team_id), m))
            if dk:
                row.update(D_metrica=dk[0], D_classe=dk[1], D_camada=dk[2], D_principal=m in CFG["D"]["principal"])
            sr = sel_idx.get((int(r.player_id), m))
            if sr is not None:
                d = S["dists"][m]
                side, line = sr.side, float(sr.line)
                row.update(selecionado=True, klass=getattr(sr, "klass", ""), side=side, line=line, chance_prod=float(sr.chance),
                           chance_v71=round(side_chance(prob_over(d, v, line)[0], side), 4),
                           chance_A=round(side_chance(prob_over(d, row["A_mean"], line)[0], side), 4))
                if np.isfinite(row["B_mean"]):
                    row["chance_B"] = round(side_chance(prob_over(d, row["B_mean"], line)[0], side), 4)
                lo = CFG["selecao"]["chance_min"]
                row["A_mantem"] = row["chance_A"] >= lo
                row["B_mantem"] = (row["chance_B"] >= lo) if "chance_B" in row else np.nan
                row["C_exclui"] = c_exclusion(getattr(sr, "klass", ""), side, why.get((int(r.player_id), m)))
                row["C_mantem"] = row["C_exclui"] == ""
                row["D_relacao"] = d_relation(side, row.get("D_classe"))
            else:
                row["selecionado"] = False
            rows.append(row)
    return pd.DataFrame(rows), ret


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--rec-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--mode", default="T60"); ap.add_argument("--selections"); ap.add_argument("--classes")
    ap.add_argument("--potential", help="BDH_<d>_<MODO>_POTENCIAL_*.csv desta execução (experimento D)")
    ap.add_argument("--engine-root", default=".")
    ap.add_argument("--now", help="reprocessamento de rodada antiga: instante de referência (UTC) no lugar de agora")
    z = ap.parse_args()
    rec = Path(z.rec_dir)
    S = engine_state(z.players, z.teams, rec, Path(z.engine_root).resolve())
    sel = pd.read_csv(z.selections, dtype={"game_id": str}) if z.selections and Path(z.selections).exists() and Path(z.selections).stat().st_size > 0 else None
    cls = pd.read_csv(z.classes, dtype={"game_id": str}) if z.classes and Path(z.classes).exists() and Path(z.classes).stat().st_size > 0 else None
    pot = pd.read_csv(z.potential, dtype={"game_id": str}) if z.potential and Path(z.potential).exists() and Path(z.potential).stat().st_size > 0 else None
    now = pd.Timestamp(z.now, tz="UTC") if z.now else pd.Timestamp.now(tz="UTC")
    rows, ret = build_rows(S, sel, cls, z.mode, now, pot)
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    f = out / f"BDH_{S['date'].date()}_{z.mode}_SOMBRA_{now.strftime('%Y%m%dT%H%M%SZ')}.csv"
    rows.to_csv(f, index=False)
    nsel = int(rows.get("selecionado", pd.Series(dtype=bool)).fillna(False).astype(bool).sum())
    print(json.dumps(dict(arquivo=f.name, linhas=len(rows), selecoes=nsel, retornos=len(ret), A_flag=int(rows.A_flag.sum()) if len(rows) else 0,
                          C_exclui=int((rows.get("C_exclui", pd.Series(dtype=str)).fillna("") != "").sum())), ensure_ascii=False))


if __name__ == "__main__":
    main()
