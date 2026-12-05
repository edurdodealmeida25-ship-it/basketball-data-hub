"""BDH — sombras M1 a M4, pré-registradas em 03/12/2026 (especificação do Eduardo após a validação contra a casa).

Rodam AO LADO da seleção oficial e não mudam nenhum cartão, nenhum limiar, o V3 nem o V7.1 (c75efdd). Cada execução T-60/T-30
com odds coletadas grava, ANTES do jogo, BDH_<data>_<MODO>_SOMBRA_M_<stamp>.csv com o que cada regra teria feito; a auditoria da
manhã confere com o resultado e acumula em ops/sombra_m_avaliacao.csv (uma vez por rodada). Limiares congelados em
ops/shadow_m.json (o hash do arquivo vai em cada linha). O nome M evita confusão com as sombras A a D (ops/shadow_experiments.py).

  M1  Trava de discordância em pontos: sem cartão quando |linha da casa − mediana do V7.1| ÷ max(mediana, 3) ≥ 10%.
  M2  Bloqueio por métrica e lado: sem cartão quando o lado do modelo contra a linha da casa é pontos (Over/Under),
      rebotes Over ou cestas de 3 Over.
  M3  Sem a porta da convergência: universo = melhor linha 55–67% de todo jogador com V3 ≥ 20 min (uma por jogador, métrica,
      lado); compara as convergências com o restante.
  M4  Assistências contra a casa: Over se a média do V7.1 está acima da linha da casa, Under se abaixo; 1 unidade na odd de
      consenso. Controle: a mesma regra com a média da temporada.

Lado do modelo (M2, M4): Over quando a média do V7.1 está acima da linha da casa; Under quando está abaixo.
Linhas e odds das casas nunca entram no motor: tudo aqui roda depois do modelo, só com o que já foi gravado.

Uso (pré-jogo, na raiz do checkout do motor):
  python ops_src/ops/shadow_m.py record --rec-dir <registro> --out <pasta do dia> --mode T60 --players P [--dist v71_dist.csv]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import book_audit as BA  # noqa: E402

CFG_PATH = HERE / "shadow_m.json"
CFG = json.loads(CFG_PATH.read_text())
M = ["pts", "reb", "ast", "fg3m"]
CONV = ("Convergência forte", "Convergência moderada")
LEDGER = ("ops", "sombra_m_avaliacao.csv")


def params_hash():
    return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()[:12]


def model_side(mean, line):
    if not (np.isfinite(mean) and np.isfinite(line)) or mean == line:
        return None
    return "Over" if mean > line else "Under"


def m1_distance(line, med):
    c = CFG["M1"]
    return (line - med) / max(med, c["piso_denominador"]) if np.isfinite(line) and np.isfinite(med) else np.nan


def m1_lock(metric, dist):
    return bool(metric in CFG["M1"]["metricas"] and np.isfinite(dist) and abs(dist) >= CFG["M1"]["limiar_abs"])


def m2_block(metric, side):
    return [metric, side] in CFG["M2"]["bloqueios"]


# ------------------------------------------------------------------ pré-jogo
def projections(rec_dir):
    sp = pd.read_csv(Path(rec_dir) / "shadow_projections.csv", dtype={"game_id": str})
    sp = sp[sp.valid_projection.astype(str).str.lower() == "true"].copy()
    sp["player_id"] = sp.player_id.astype("int64")
    return sp


def season_avg(players, date):
    """Média da temporada até a véspera (controle do M4); mesma base pública do motor."""
    p = pd.read_parquet(players)
    p.columns = p.columns.str.lower()
    p["game_date"] = pd.to_datetime(p.game_date).dt.tz_localize(None).dt.normalize()
    p = p[(p.game_date < pd.Timestamp(date).normalize()) & (p.minutes_numeric.fillna(0) > 0)]
    if p.empty:
        return {}
    season = p.sort_values("game_date").season_label.iloc[-1]
    p = p[p.season_label == season]
    g = p.groupby(pd.to_numeric(p.player_id).astype("int64"))[M].mean()
    return {int(k): v.to_dict() for k, v in g.iterrows()}


def market_rows(proj, names, market, savg=None):
    """Um registro por mercado da casa casado com uma projeção válida: lado do modelo, distância do M1, bloqueio do M2, lado do controle do M4."""
    base = proj.assign(player=proj.player_id.map(names))
    base = base[base.player.notna()]
    out = []
    for m in M:
        x = base[["game_id", "team_id", "player_id", "player", "start_utc", "v3_min", f"dec_mean_{m}", f"dec_med_{m}"]].rename(
            columns={f"dec_mean_{m}": "v71_mean", f"dec_med_{m}": "v71_med"})
        x = x.assign(metric=m)
        x = BA.match_market(x, market)
        out.append(x[x.linha_casa.notna()])
    if not out:
        return pd.DataFrame()
    X = pd.concat(out, ignore_index=True)
    if X.empty:
        return X
    X["side"] = [model_side(a, b) for a, b in zip(X.v71_mean, X.linha_casa)]
    X["m1_dist"] = [m1_distance(a, b) for a, b in zip(X.linha_casa, X.v71_med)]
    X["m1_trava"] = [m1_lock(m, d) for m, d in zip(X.metric, X.m1_dist)]
    X["m2_bloqueio"] = [bool(s) and m2_block(m, s) for m, s in zip(X.metric, X.side)]
    X["season_mean"] = [(savg or {}).get(int(p), {}).get(m, np.nan) for p, m in zip(X.player_id, X.metric)]
    X["side_controle"] = [model_side(a, b) for a, b in zip(X.season_mean, X.linha_casa)]
    po = np.array([BA.no_vig(a, b) for a, b in zip(X.odd_over, X.odd_under)], dtype=float)
    X["prob_casa_over"] = po
    return X


def card_rows(sel, X):
    """Cartões oficiais desta execução (linha principal) com a decisão que M1 e M2 teriam tomado."""
    if sel is None or sel.empty:
        return pd.DataFrame()
    s = sel[sel.best.astype(str).str.lower() == "true"] if "best" in sel.columns else sel
    rows = []
    for r in s.itertuples():
        mk = X[(X.player_id == int(r.player_id)) & (X.metric == r.metric)] if len(X) else X
        mk = mk.iloc[0] if len(mk) else None
        d = dict(game_id=str(r.game_id), start_utc=r.start_utc, player_id=int(r.player_id), player=r.player, metric=r.metric, side=r.side,
                 line=float(r.line), chance=float(r.chance), odd_min=float(r.odd_min), klass=getattr(r, "klass", None))
        if mk is not None:
            d.update(linha_casa=mk.linha_casa, odd_over=mk.odd_over, odd_under=mk.odd_under, coleta_casa_utc=mk.coleta_casa_utc,
                     v71_mean=mk.v71_mean, v71_med=mk.v71_med, v3_min=mk.v3_min, m1_dist=mk.m1_dist, m1_trava=mk.m1_trava,
                     side_modelo_casa=mk.side, m2_bloqueio=bool(mk.side) and m2_block(r.metric, mk.side))
        rows.append(d)
    return pd.DataFrame(rows)


def m3_rows(dist, proj, classes, names, X):
    """Universo do M3: melhor linha da faixa de cada jogador com V3 ≥ 20 min, por métrica e lado (distribuição congelada)."""
    if dist is None or not Path(dist).exists():
        return pd.DataFrame()
    c = CFG["M3"]
    lo, hi = c["faixa_prob"]
    D = pd.read_csv(dist, dtype={"game_id": str})
    D = D[D.matches_record.astype(str).str.lower() == "true"]
    if D.empty:
        return pd.DataFrame()
    lines = np.array(json.loads(D.lines.iloc[0]), dtype=float)
    pj = proj.set_index("player_id")
    conv = {}
    if classes is not None and len(classes):
        for r in classes.itertuples():
            if r.klass in CONV and str(r.direction) in ("alta", "baixa"):
                conv[(int(r.player_id), r.metric)] = ("Over" if r.direction == "alta" else "Under", r.klass)
    rows = []
    for r in D.itertuples():
        pid = int(r.player_id)
        if pid not in pj.index:
            continue
        v3m = float(pj.loc[pid, "v3_min"] if not isinstance(pj.loc[pid], pd.DataFrame) else pj.loc[pid].iloc[0]["v3_min"])
        if v3m < c["min_v3_min"]:
            continue
        po = np.array(json.loads(r.p_over), dtype=float)
        start = pj.loc[pid, "start_utc"] if not isinstance(pj.loc[pid], pd.DataFrame) else pj.loc[pid].iloc[0]["start_utc"]
        for side, pr in (("Over", po), ("Under", 1 - po)):
            ok = (pr >= lo) & (pr <= hi)
            if not ok.any():
                continue
            i = int(np.argmax(np.where(ok, pr, -1)))
            cv = conv.get((pid, r.metric))
            rows.append(dict(game_id=str(r.game_id), start_utc=start, player_id=pid, player=names.get(pid), metric=r.metric, side=side,
                             line=float(lines[i]), chance=float(pr[i]), v3_min=v3m, v71_mean=float(r.mean),
                             convergencia=bool(cv and cv[0] == side), klass=cv[1] if cv and cv[0] == side else None))
    U = pd.DataFrame(rows)
    if U.empty or X is None or X.empty:
        return U
    mk = X[["player_id", "metric", "linha_casa", "odd_over", "odd_under", "coleta_casa_utc"]].drop_duplicates(["player_id", "metric"])
    return U.merge(mk, on=["player_id", "metric"], how="left")


def record(rec_dir, out, mode, raw_files, names, sel=None, classes=None, dist=None, savg=None, now=None):
    """Monta e grava o arquivo da sombra M desta execução. Devolve (caminho ou None, contagens)."""
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    man = json.loads((Path(rec_dir) / "manifest.json").read_text())
    target = man["target_date"]
    market = BA.load_market(out, files=raw_files)
    proj = projections(rec_dir)
    X = market_rows(proj, names, market, savg)
    C = card_rows(sel, X)
    U = m3_rows(dist, proj, classes, names, X)
    parts = []
    for scope, df in (("mercado", X), ("cartao", C), ("universo_m3", U)):
        if df is not None and len(df):
            parts.append(df.assign(escopo=scope))
    if not parts:
        return None, dict(mercados=0, cartoes=0, universo=0)
    R = pd.concat(parts, ignore_index=True)
    R["start_utc"] = pd.to_datetime(R.start_utc, utc=True, format="mixed").map(lambda t: t.isoformat())
    R.insert(0, "record_type", "SHADOW_M_PREGAME")
    R.insert(1, "target_date", target)
    R.insert(2, "mode", mode)
    R.insert(3, "generated_at_utc", now.isoformat())
    R["param_version"] = CFG["versao"]
    R["param_hash"] = params_hash()
    R["engine_note"] = "pós-modelo; nada entra no motor"
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    f = Path(out) / f"BDH_{target}_{mode}_SOMBRA_M_{stamp}.csv"
    R.to_csv(f, index=False)
    return f, dict(mercados=len(X), cartoes=len(C), universo=len(U))


def unpriced_rows(out, raw_files, proj, names):
    """Pré-jogo: 'casa precifica, BDH não projeta' a partir do ODDS_RAW desta execução."""
    market = BA.load_market(out, files=raw_files)
    keys = {BA.name_key(names[p]) for p in proj.player_id if p in names}
    return BA.unprojected(market, keys)


# ------------------------------------------------------------------ conferência (manhã)
def final_rows(day_dir):
    """Para cada jogo, o último arquivo da sombra M gravado antes do início."""
    fs = sorted(Path(day_dir).glob("BDH_*_SOMBRA_M_*.csv"))
    if not fs:
        return pd.DataFrame()
    R = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in fs], ignore_index=True)
    R["gen"] = pd.to_datetime(R.generated_at_utc, utc=True, format="mixed")
    R["start"] = pd.to_datetime(R.start_utc, utc=True, format="mixed")
    R = R[R.gen < R.start]
    if R.empty:
        return R
    last = R.groupby("game_id").gen.max().rename("last")
    R = R.join(last, on="game_id")
    return R[R.gen == R["last"]].drop(columns="last").reset_index(drop=True)


def grade(R, act):
    """Resultado real por linha: no lado do modelo (mercado), no lado do cartão (cartão e universo), na linha da casa e na nossa."""
    if R is None or R.empty:
        return R
    a = act[act.minutes_numeric.fillna(0) > 0].copy()
    a["player_id"] = pd.to_numeric(a.player_id).astype("int64")
    a = a.drop_duplicates("player_id").set_index("player_id")
    R = R.copy()
    R["real"] = [float(a.loc[int(p), m]) if int(p) in a.index else np.nan for p, m in zip(R.player_id, R.metric)]
    R["real_min"] = [float(a.loc[int(p), "minutes_numeric"]) if int(p) in a.index else np.nan for p in R.player_id]
    R["resultado"] = np.where(R.real.notna(), "jogou", "não jogou")
    R = BA.book_fields(R.assign(side=R.side.where(R.side.notna(), "Over")).assign(_noside=R.side.isna()))
    R.loc[R._noside, ["acerto_linha_casa", "retorno"]] = [pd.NA, np.nan]
    # controle do M4: mesma conta com o lado da média da temporada
    if "side_controle" in R:
        c = BA.book_fields(R.assign(side=R.side_controle.where(R.side_controle.notna(), "Over")))
        bad = R.side_controle.isna()
        R["acerto_controle"] = c.acerto_linha_casa.mask(bad, pd.NA)
        R["retorno_controle"] = c.retorno.mask(bad, np.nan)
    # nossa linha (cartão e universo)
    ln = pd.to_numeric(R.get("line"), errors="coerce")
    R["acerto_nossa_linha"] = pd.array(np.where(ln.notna() & R.real.notna(), np.where(R.side == "Over", R.real > ln, R.real < ln), None), dtype="boolean")
    return R.drop(columns=["_noside"])


def record_eval(records, day, G):
    f = Path(records).joinpath(*LEDGER)
    if G is None or G.empty:
        return False
    old = pd.read_csv(f, usecols=["target_date"]) if f.exists() else pd.DataFrame()
    if len(old) and day in set(old.target_date.astype(str)):
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    G.drop(columns=[c for c in ("gen", "start") if c in G.columns]).to_csv(f, mode="a", header=not f.exists(), index=False)
    return True


def _row(lab, v, ok="acerto_linha_casa", ret="retorno", exp="prob_casa", n_boot=2000):
    v = v[v[ok].notna()].copy()
    if v.empty:
        return dict(grupo=lab, n=0)
    v["_ok"] = v[ok].astype(float)
    d = dict(grupo=lab, n=len(v), acerto=v._ok.mean(), esperado=v[exp].mean() if exp in v else np.nan,
             rodadas=v.target_date.nunique(), jogos=v.game_id.nunique())
    if exp in v:
        d["dif"] = d["acerto"] - d["esperado"]
        d["dif_ci"] = BA.boot_games(v, "_ok", exp, n_boot)
    if ret in v:
        d["ret"] = v[ret].mean()
        d["ret_ci"] = BA.boot_games(v, ret, None, n_boot)
    return d


def summary(G, n_boot=2000):
    """Medida de cada sombra no acumulado: acerto contra prob_casa e retorno por unidade (IC 90% por jogos)."""
    out = {}
    if G is None or G.empty:
        return out
    G = G.copy()
    for c in ("m1_trava", "m2_bloqueio", "convergencia"):
        if c in G:
            G[c] = G[c].astype(str).str.lower().eq("true")
    mk = G[(G.escopo == "mercado") & (G.resultado == "jogou")]
    cd = G[(G.escopo == "cartao") & (G.resultado == "jogou")]
    un = G[(G.escopo == "universo_m3") & (G.resultado == "jogou")]
    pts = mk[mk.metric == "pts"].copy()
    if len(pts):
        hi_, lo_ = pts[pts.m1_dist >= CFG["M1"]["limiar_abs"]], pts[pts.m1_dist <= -CFG["M1"]["limiar_abs"]]
        mid = pts[pts.m1_dist.abs() < CFG["M1"]["limiar_abs"]]
        rows = []
        for lab, v in (("Casa 10% ou mais acima da mediana", hi_), ("Casa 10% ou mais abaixo", lo_), ("Dentro de 10%", mid)):
            r = _row(lab, v, n_boot=n_boot)
            if len(v):
                r["min_vs_v3"] = (v.real_min - v.v3_min).mean()
                r["pts_vs_modelo"] = (v.real - v.v71_mean).mean()
            rows.append(r)
        if len(cd):
            c = cd[cd.metric == "pts"]
            rows.append(_row("Cartões de pontos travados", c[c.m1_trava], ok="acerto_nossa_linha", ret="__", exp="chance", n_boot=n_boot))
            rows.append(_row("Cartões de pontos mantidos", c[~c.m1_trava], ok="acerto_nossa_linha", ret="__", exp="chance", n_boot=n_boot))
        out["M1"] = rows
    if len(mk):
        rows = [_row("Mercados bloqueados (lado do modelo)", mk[mk.m2_bloqueio], n_boot=n_boot),
                _row("Mercados liberados", mk[~mk.m2_bloqueio & mk.side.notna()], n_boot=n_boot)]
        if len(cd):
            rows += [_row("Cartões que M2 bloquearia", cd[cd.m2_bloqueio.fillna(False)], ok="acerto_nossa_linha", ret="__", exp="chance", n_boot=n_boot),
                     _row("Cartões que M2 manteria", cd[~cd.m2_bloqueio.fillna(False)], ok="acerto_nossa_linha", ret="__", exp="chance", n_boot=n_boot)]
        out["M2"] = rows
    if len(un):
        out["M3"] = [_row("Universo inteiro (nossa linha)", un, ok="acerto_nossa_linha", ret="__", exp="chance", n_boot=n_boot),
                     _row("Convergências", un[un.convergencia], ok="acerto_nossa_linha", ret="__", exp="chance", n_boot=n_boot),
                     _row("Restante do universo", un[~un.convergencia], ok="acerto_nossa_linha", ret="__", exp="chance", n_boot=n_boot)]
    ast = mk[mk.metric == "ast"].copy()
    if len(ast):
        ctl = ast.assign(prob_casa=np.where(ast.side_controle == "Over", ast.prob_casa_over, 1 - ast.prob_casa_over))
        out["M4"] = [_row("Regra (média do V7.1)", ast[ast.side.notna()], n_boot=n_boot),
                     _row("Controle (média da temporada)", ctl[ctl.side_controle.notna()], ok="acerto_controle", ret="retorno_controle", n_boot=n_boot)]
    return out


def summary_html(S, G):
    from book_audit import pc, sg, n1
    import html as _h
    if not S:
        return ("<h2 id='sombra-m'>Sombras M1 a M4 (pré-registradas em 03/12)</h2><p class='mu'>Ainda sem rodada conferida. As regras rodam ao lado da "
                "seleção oficial desde a primeira rodada com odds coletadas depois do registro; nenhuma muda cartão.</p>")
    rounds = G.target_date.nunique() if G is not None and len(G) else 0
    H = [f"<h2 id='sombra-m'>Sombras M1 a M4 (pré-registradas em 03/12)</h2><p class='mu'>Acumulado de {rounds} rodada(s). Nada aqui muda a seleção oficial nem "
         "os limiares (ops/shadow_m.json, hash em cada registro). O intervalo de 90% só aparece com 10 ou mais jogos. "
         "Revisão só quando o padrão aparecer em pelo menos 70% de 10 ou mais rodadas com 150 ou mais casos.</p>"]
    names = {k: CFG[k]["nome"] for k in ("M1", "M2", "M3", "M4")}
    for k in ("M1", "M2", "M3", "M4"):
        rows = S.get(k)
        if not rows:
            continue
        trs = []
        for r in rows:
            if not r.get("n"):
                trs.append(f"<tr><td>{_h.escape(r['grupo'])}</td><td class='n'>0</td><td colspan='4' class='mu'>sem casos</td></tr>")
                continue
            dif = f"{sg(100 * r['dif'])}{BA.ci_txt(r.get('dif_ci'))}" if np.isfinite(r.get("dif", np.nan)) else "—"
            ret = f"{sg(100 * r['ret'])}%{BA.ci_txt(r.get('ret_ci'), suf='%')}" if np.isfinite(r.get("ret", np.nan)) else "—"
            extra = (f"<div class='mu'>minutos {sg(r['min_vs_v3'])} vs V3 · pontos {sg(r['pts_vs_modelo'])} vs modelo</div>" if "min_vs_v3" in r else "")
            trs.append(f"<tr><td>{_h.escape(r['grupo'])}{extra}</td><td class='n'>{r['n']}</td><td class='n'>{pc(r['acerto'], 1)}</td><td class='n'>{pc(r['esperado'], 1)}</td>"
                       f"<td class='n'>{dif}</td><td class='n'>{ret}</td></tr>")
        ref = ("acerto = lado do modelo na linha da casa; esperado = prob. da casa sem margem" if k in ("M1", "M2", "M4")
               else "esperado = prob. do modelo na nossa linha")
        H.append(f"<h3>{k}. {_h.escape(names[k])}</h3><div class='tw'><table><thead><tr><th>Grupo</th><th class='n'>n</th><th class='n'>Acerto</th>"
                 f"<th class='n'>Esperado</th><th class='n'>Diferença p.p. (IC 90%)</th><th class='n'>Retorno/unid. (IC 90%)</th></tr></thead><tbody>{''.join(trs)}</tbody></table></div>"
                 f"<p class='mu'>{_h.escape(ref)}. Nos cartões, o acerto é na nossa linha.</p>")
    H.append("<p class='mu'>M1 em rebotes segue em aberto (limiar só testado em pontos). M4 só vira candidata se o retorno seguir positivo e o controle "
             "não explicar tudo.</p>")
    return "".join(H)


def audit_block(records, day, act, no_ledger=False):
    """Confere a rodada (último registro antes de cada jogo), grava uma vez e devolve o bloco HTML do acumulado."""
    G = grade(final_rows(Path(records) / "reports" / day), act)
    if G is not None and len(G) and not no_ledger:
        record_eval(records, day, G)
    f = Path(records).joinpath(*LEDGER)
    hist = pd.read_csv(f, dtype={"game_id": str}) if f.exists() else pd.DataFrame()
    if no_ledger and G is not None and len(G):
        hist = pd.concat([hist[hist.target_date.astype(str) != day] if len(hist) else hist, G], ignore_index=True)
    return summary_html(summary(hist), hist)


# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("record")
    a.add_argument("--rec-dir", required=True); a.add_argument("--out", required=True); a.add_argument("--mode", required=True)
    a.add_argument("--players"); a.add_argument("--dist"); a.add_argument("--selections"); a.add_argument("--classes")
    a.add_argument("--raw", nargs="*", help="ODDS_RAW desta execução (padrão: o mais recente do modo)")
    a.add_argument("--no-names", action="store_true")
    z = ap.parse_args()
    out = Path(z.out)
    raw = [Path(x) for x in (z.raw or [])] or sorted(out.glob(f"BDH_*_{z.mode}_ODDS_RAW_*.json"))[-1:]
    if not raw:
        print(json.dumps(dict(sombra_m="sem ODDS_RAW nesta execução; nada gravado")))
        return
    names = {}
    if not z.no_names:
        import report_game as rg
        names = rg.load_registry()[0]
    full_registry = bool(names)
    if not names and z.classes and Path(z.classes).exists():   # parcial: só quem tem leitura; serve à sombra, não ao alerta
        c = pd.read_csv(z.classes)
        names = dict(zip(c.player_id.astype(int), c.player))
    man = json.loads((Path(z.rec_dir) / "manifest.json").read_text())
    savg = season_avg(z.players, man["target_date"]) if z.players else {}
    sel = pd.read_csv(z.selections, dtype={"game_id": str}) if z.selections and Path(z.selections).exists() else None
    cls = pd.read_csv(z.classes, dtype={"game_id": str}) if z.classes and Path(z.classes).exists() else None
    f, cnt = record(z.rec_dir, out, z.mode, raw, names, sel, cls, z.dist, savg)
    u = unpriced_rows(out, raw, projections(z.rec_dir), names) if full_registry else pd.DataFrame()   # sem o registro completo daria falso alerta
    uf = None
    if len(u):
        uf = out / f"BDH_{man['target_date']}_{z.mode}_CASA_SEM_PROJECAO_{Path(raw[-1]).stem.rsplit('_', 1)[-1]}.csv"
        u.to_csv(uf, index=False)
        print("::notice::casa precifica, BDH não projeta: " + "; ".join(u.name.head(15)))
    print(json.dumps(dict(sombra_m=str(f) if f else None, **cnt, casa_sem_projecao=len(u), arquivo_alerta=str(uf) if uf else None), ensure_ascii=False))


if __name__ == "__main__":
    main()
