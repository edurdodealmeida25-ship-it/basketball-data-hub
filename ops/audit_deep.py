"""BDH — auditoria aprofundada da rodada anterior (pedido do Eduardo, 01/12/2026, itens 1–10).

Só leitura e apresentação: nada daqui volta para o motor. V3 e V7.1 seguem congelados (mesmo SHA, mesmos parâmetros, mesmas
classes); a auditoria explica os erros e registra hipóteses para acompanhar ao longo das rodadas, sem mudar regra com base
em uma rodada só.

O que a página mostra:
  1. Over × Under separados.                                  2. Esperado × realizado por direção, métrica, classe e jogo.
  3. Projeção × realizado (minutos, pontos, rebotes, assist., tentativas, eficiência).
  4. Causa de cada erro (minutos, volume, aproveitamento, contexto do jogo/adversário, variância), com a regra explícita.
  5. Jogo aprofundado (padrão: o que teve mais erros; 30/11 = WAS × CHA).
  6. Tendência de alta × defesa permissiva (todas as leituras do jogo, não só as seleções).
  7. Por que a probabilidade média da convergência moderada ficou acima da forte.
  8. Ausentes com aviso prévio × aviso tardio × sem aviso.     9. Cobertura dos jogos, inclusive os sem seleção.
 10. Motor congelado (SHA conferido) + registro das hipóteses (records/ops/auditoria_hipoteses.csv, uma linha por hipótese e rodada).
"""
import html
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

SP = ZoneInfo("America/Sao_Paulo")
FROZEN_SHA = "c75efdd48414a22fd63c6e7685ee2c2e0086739a"
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3", pra="P+R+A")
CONV = ("Convergência forte", "Convergência moderada")
TOL = math.log(1.10)        # componente só "explica" se desviou ≥ 10% da referência
e = lambda x: html.escape(str(x))


def n1(x, d=1):
    return "—" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{float(x):.{d}f}".replace(".", ",")


def pc(x, d=0):
    return "—" if x is None or not np.isfinite(x) else f"{100 * x:.{d}f}%".replace(".", ",")


def pp(x):
    return "—" if x is None or not np.isfinite(x) else f"{'+' if x >= 0 else '−'}{abs(100 * x):.0f} p.p."


def sg(x, d=0):
    return "—" if x is None or not np.isfinite(x) else f"{'+' if x >= 0 else '−'}{abs(x):.{d}f}".replace(".", ",")


def stamp_of(gen):
    return pd.Timestamp(gen).tz_convert("UTC").strftime("%Y%m%dT%H%M%SZ") if pd.Timestamp(gen).tzinfo else pd.Timestamp(gen).strftime("%Y%m%dT%H%M%SZ")


def poisson_binomial_cdf(ps, k):
    """P(X ≤ k) para soma de Bernoullis independentes com probabilidades ps."""
    dist = np.zeros(len(ps) + 1)
    dist[0] = 1.0
    for p in ps:
        dist[1:] = dist[1:] * (1 - p) + dist[:-1] * p
        dist[0] *= (1 - p)
    return float(dist[: k + 1].sum())


# ------------------------------------------------------------------ base
def load_box(players, teams):
    p, t = pd.read_parquet(players), pd.read_parquet(teams)
    for d in (p, t):
        d.columns = d.columns.str.lower()
        d["game_date"] = pd.to_datetime(d.game_date).dt.tz_localize(None).dt.normalize()
        for c in ("team_id", "opp_team_id") + (("player_id",) if "player_id" in d.columns else ()):
            d[c] = pd.to_numeric(d[c]).astype("int64")
        d["game_id"] = d.game_id.astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(10)
    p["tsa"] = p.fga + 0.44 * p.fta
    o = t[["game_id", "team_id", "fga", "fgm", "reb", "poss", "pts"]].rename(columns=lambda c: c if c in ("game_id",) else "opp_" + c)
    t = t.merge(o.rename(columns={"opp_team_id": "opp_team_id"}), left_on=["game_id", "opp_team_id"], right_on=["game_id", "opp_team_id"], how="left")
    t["reb_chances"] = (t.fga - t.fgm) + (t.opp_fga - t.opp_fgm)
    return p, t


def player_ref(p, day, pid, n=10):
    """Referência pré-jogo do jogador: últimas n atuações (minutos > 0) antes da rodada. Não é projeção do motor."""
    h = p[(p.player_id == pid) & (p.game_date < pd.Timestamp(day)) & (p.minutes_numeric > 0)].sort_values("game_date").tail(n)
    if h.empty:
        return None
    mins = h.minutes_numeric.sum()
    return dict(n=len(h), min=h.minutes_numeric.mean(), pts=h.pts.mean(), reb=h.reb.mean(), ast=h.ast.mean(), fg3m=h.fg3m.mean(),
                fga=h.fga.mean(), fg3a=h.fg3a.mean(), fta=h.fta.mean(), tsa=h.tsa.mean(),
                fg_pct=h.fgm.sum() / h.fga.sum() if h.fga.sum() else np.nan,
                fg3_pct=h.fg3m.sum() / h.fg3a.sum() if h.fg3a.sum() else np.nan,
                ts=h.pts.sum() / (2 * h.tsa.sum()) if h.tsa.sum() else np.nan,
                tsa_pm=h.tsa.sum() / mins, fg3a_pm=h.fg3a.sum() / mins,
                reb_pct=h.reb_pct.mean() if "reb_pct" in h else np.nan, ast_pct=h.ast_pct.mean() if "ast_pct" in h else np.nan,
                usg=h.usg_pct.mean() if "usg_pct" in h else np.nan)


def team_ref(t, day, tid, n=10):
    h = t[(t.team_id == tid) & (t.game_date < pd.Timestamp(day))].sort_values("game_date").tail(n)
    if h.empty:
        return None
    return dict(n=len(h), pace=h.pace.mean(), poss=h.poss.mean(), fgm=h.fgm.mean(), reb_chances=h.reb_chances.mean(), pts=h.pts.mean(),
                opp_pts=h.opp_pts.mean())


def game_rows(t, day, home, away):
    d = t[(t.game_date == pd.Timestamp(day)) & (t.team_id.isin([home, away]))]
    return {int(r.team_id): r for r in d.itertuples()}


# ------------------------------------------------------------------ registros da rodada
def manifests(rep_dir):
    out = {}
    for f in Path(rep_dir).glob("BDH_*_MANIFEST_*.json"):
        try:
            m = json.loads(f.read_text())
        except Exception:
            continue
        out[f.stem.rsplit("_", 1)[-1]] = m
    return out


def classes_for(rep_dir, mode, stamp):
    f = Path(rep_dir) / f"BDH_{Path(rep_dir).name}_{mode}_CLASSES_{stamp}.csv"
    return pd.read_csv(f, dtype={"game_id": str}) if f.exists() else pd.DataFrame()


def rec_dir_for(records, rep_dir, mode, gen):
    """Pasta do registro prospectivo usado pela edição (o manifesto da mesma execução guarda o caminho)."""
    st = stamp_of(gen)
    cand = sorted(Path(rep_dir).glob(f"BDH_*_{mode}_MANIFEST_*.json"))
    best = None
    for f in cand:
        s = f.stem.rsplit("_", 1)[-1]
        if s <= st:
            best = f
    if best is None:
        return None
    rd = json.loads(best.read_text()).get("rec_dir", "")
    p = Path(records) / Path(rd).relative_to("records") if rd.startswith("records/") else Path(rd)
    return p if p.exists() else None


def enrich(g, records, day):
    """Junta a cada seleção: leitura descritiva da mesma edição (CLASSES) e a projeção do registro usado (minutos V3 etc.)."""
    rep = Path(records) / "reports" / day
    rows = []
    for r in g.itertuples():
        st = stamp_of(r.generated_at_utc)
        c = classes_for(rep, r.mode, st)
        x = dict(ind=np.nan, dfn=np.nan, mod=None, env=np.nan, direction=None, why="", score=np.nan, v71_mean=np.nan, v3=np.nan, engine_sha=None)
        if len(c):
            m = c[(c.player_id == r.player_id) & (c.metric == r.metric)]
            if len(m):
                m = m.iloc[0]
                for k in ("ind", "dfn", "mod", "env", "direction", "why", "score", "v71_mean", "v3", "engine_sha"):
                    if k in m.index:
                        x[k] = m[k]
        rd = rec_dir_for(records, rep, r.mode, r.generated_at_utc)
        x["rec_dir"] = str(rd) if rd else None
        if rd is not None and (rd / "shadow_projections.csv").exists():
            sp = pd.read_csv(rd / "shadow_projections.csv", dtype={"game_id": str})
            sp = sp[sp.player_id == r.player_id]
            if len(sp):
                s = sp.iloc[0]
                x.update(v3_min=float(s.v3_min), cond_min=float(s.cond_min) if pd.notna(s.cond_min) else np.nan, rec_status=s.status,
                         **{f"v3_{m}": float(s[f"v3_{m}"]) for m in ("pts", "reb", "ast", "fg3m")},
                         **{f"v71_{m}": float(s[f"dec_mean_{m}"]) for m in ("pts", "reb", "ast", "fg3m")})
        rows.append(x)
    ex = pd.DataFrame(rows)
    keep = [c for c in ex.columns if c not in g.columns or c in ("v71_mean", "v3")]
    g2 = g.drop(columns=[c for c in ("v71_mean", "v3") if c in g.columns]).reset_index(drop=True)
    return pd.concat([g2, ex[keep]], axis=1)


# ------------------------------------------------------------------ causa do erro (item 4)
CAUSE_RULE = ("Regra: cada componente é comparado com a referência pré-jogo (minutos = projeção do V3; volume, aproveitamento e contexto = "
              "média das últimas 10 atuações do jogador e do time). Um componente só explica o resultado se desviou pelo menos 10% "
              "no sentido contrário à seleção; o fator associado principal é o maior desvio (associação, não causa comprovada). Pontos: volume = arremessos (FGA + 0,44·FTA) por minuto, "
              "aproveitamento = pontos por arremesso, contexto = ritmo do jogo. Cestas de 3: volume = tentativas de 3 por minuto, "
              "aproveitamento = % de 3, contexto = ritmo. Rebotes: volume = participação nos rebotes enquanto em quadra (REB%), "
              "contexto = arremessos errados no jogo pelos dois times (chances de rebote; ‘rebotes disponíveis’ é outra coisa: os rebotes registrados a partir dos erros). Assistências: volume = participação nas cestas "
              "dos companheiros (AST%), contexto = cestas de quadra do time. Nenhum componente ≥ 10% = variância normal.")
CAUSE_LBL = dict(minutos="Minutos", volume="Volume", aproveitamento="Aproveitamento", contexto="Contexto do jogo / adversário",
                 variancia="Variância normal", nao_jogou="Não jogou")


def components(r, box, ref, tref, gm, tid, oid):
    """Razões real ÷ referência por componente (1,0 = como esperado)."""
    m = r.metric
    mins = float(box.minutes_numeric)
    comp = {}
    if np.isfinite(getattr(r, "v3_min", np.nan)) and r.v3_min > 0:
        comp["minutos"] = mins / r.v3_min
    if ref and mins > 0:
        if m == "pts":
            comp["volume"] = (box.tsa / mins) / ref["tsa_pm"] if ref["tsa_pm"] else np.nan
            comp["aproveitamento"] = (box.pts / (2 * box.tsa)) / ref["ts"] if box.tsa and ref["ts"] else (0.0 if box.tsa else np.nan)
        elif m == "fg3m":
            comp["volume"] = (box.fg3a / mins) / ref["fg3a_pm"] if ref["fg3a_pm"] else np.nan
            comp["aproveitamento"] = (box.fg3m / box.fg3a) / ref["fg3_pct"] if box.fg3a and ref["fg3_pct"] else np.nan
        elif m == "reb":
            comp["volume"] = box.reb_pct / ref["reb_pct"] if ref["reb_pct"] else np.nan
        elif m == "ast":
            comp["volume"] = box.ast_pct / ref["ast_pct"] if ref["ast_pct"] else np.nan
    if tref and tid in gm:
        T = gm[tid]
        if m in ("pts", "fg3m"):
            comp["contexto"] = T.pace / tref["pace"] if tref["pace"] else np.nan
        elif m == "reb":
            comp["contexto"] = T.reb_chances / tref["reb_chances"] if tref["reb_chances"] else np.nan
        elif m == "ast":
            comp["contexto"] = T.fgm / tref["fgm"] if tref["fgm"] else np.nan
    return {k: v for k, v in comp.items() if v is not None and np.isfinite(v)}


def attribute(r, comp, box, gm, tid, oid):
    """Causa principal (e secundária) do resultado; texto curto e verificável."""
    if r.resultado == "não jogou":
        return "nao_jogou", None, "Não entrou em quadra: a seleção fica fora da conta."
    s = 1 if r.side == "Over" else -1
    harm = {k: -s * math.log(max(v, 1e-3)) for k, v in comp.items()}
    bad = sorted([(h, k) for k, h in harm.items() if h >= TOL], reverse=True)
    main = bad[0][1] if bad else "variancia"
    sec = bad[1][1] if len(bad) > 1 else None
    margin = (r.real - r.line) * s
    flags = []
    if tid in gm and oid in gm:
        diff = abs(gm[tid].pts - gm[oid].pts)
        if diff >= 20:
            flags.append(f"placar elástico ({int(gm[tid].pts)}–{int(gm[oid].pts)})")
    if getattr(box, "pf", 0) >= 5:
        flags.append(f"{int(box.pf)} faltas")
    if r.resultado == "não bateu" and abs(margin) <= (2 if r.metric == "pts" else 1):
        flags.append("perdeu por pouco")
    return main, sec, flags


MARGIN_NARROW = dict(pts=2.5, reb=1.0, ast=1.0, fg3m=1.0, pra=2.5)   # folga a favor do lado abaixo disto = margem estreita


def margin(proj, line, side, metric):
    """Folga da projeção a favor do lado da seleção (positiva = a favor), arredondada como é exibida, e o rótulo pelo limiar."""
    if not np.isfinite(proj):
        return np.nan, ""
    s = 1 if side == "Over" else -1
    gap = round((proj - line) * s, 1)
    thr = MARGIN_NARROW.get(metric, 1.0)
    lab = "contra o lado" if gap < 0 else ("margem estreita" if gap < thr else "margem confortável")
    return gap, lab


def margin_txt(proj, line, side, metric):
    """'0,8 abaixo da linha 6,5' para Under com projeção 5,7; o sentido acompanha o lado, e o rótulo segue o limiar."""
    gap, lab = margin(proj, line, side, metric)
    if not np.isfinite(gap):
        return ""
    where = "acima" if proj > line else "abaixo" if proj < line else "em cima"
    thr = n1(MARGIN_NARROW.get(metric, 1.0))
    return f"Projeção V7.1 {n1(proj)}, {n1(abs(proj - line))} {where} da linha {n1(line)} ({lab}; estreita = folga a favor abaixo de {thr})"


def explain(r, comp, main, sec, flags, ref):
    pieces = []
    lab = dict(minutos="minutos", volume="volume", aproveitamento="aproveitamento", contexto="contexto")
    for k in ("minutos", "volume", "aproveitamento", "contexto"):
        if k in comp:
            pieces.append(f"{lab[k]} {sg(100 * (comp[k] - 1))}%")
    txt = " · ".join(pieces)
    if r.resultado == "não jogou":
        return "Não entrou em quadra."
    proj = getattr(r, "v71_mean", np.nan)
    head = (margin_txt(proj, r.line, r.side, r.metric) + f"; real {n1(r.real)}. ") if np.isfinite(proj) else ""
    return head + (txt + "." if txt else "") + (f" Atenção: {', '.join(flags)}." if flags else "")


# ------------------------------------------------------------------ análises
def calib(df, col, label_map=None):
    out = []
    j = df[df.resultado != "não jogou"]
    for k, x in j.groupby(col, dropna=False):
        h = int((x.resultado == "bateu").sum())
        out.append(dict(key=(label_map or {}).get(k, k), n=len(x), hits=h, real=h / len(x), exp=x.chance.mean(), exp_hits=x.chance.sum(),
                        p_le=poisson_binomial_cdf(list(x.chance), h)))
    return out


def calib_table(rows, lab):
    if not rows:
        return ""
    tr = "".join(f"<tr><td>{e(r['key'])}</td><td class='n'>{r['hits']} de {r['n']}</td><td class='n'>{pc(r['real'])}</td><td class='n'>{pc(r['exp'])}</td>"
                 f"<td class='n'>{n1(r['exp_hits'])}</td><td class='n {'bad' if r['real'] - r['exp'] < -0.1 else 'ok' if r['real'] - r['exp'] > 0.1 else ''}'>{pp(r['real'] - r['exp'])}</td>"
                 f"<td class='n'>{pc(r['p_le'])}</td></tr>" for r in rows)
    return (f"<div class='tw'><table><thead><tr><th>{e(lab)}</th><th class='n'>Bateram</th><th class='n'>Real</th><th class='n'>Esperado</th>"
            f"<th class='n'>Acertos esperados</th><th class='n'>Diferença</th><th class='n' title='probabilidade de acertar tão pouco ou menos, se o modelo estivesse certo e as seleções fossem independentes'>P(≤ real)</th>"
            f"</tr></thead><tbody>{tr}</tbody></table></div>")


def final_classes(records, day):
    """Leituras (CLASSES) da edição que valeu para cada jogo: última antes do início, validação (T30/T60) prevalece."""
    rep = Path(records) / "reports" / day
    files = sorted(rep.glob(f"BDH_{day}_*_CLASSES_*.csv"))
    if not files:
        return pd.DataFrame()
    c = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in files], ignore_index=True)
    c["gen"] = pd.to_datetime(c.generated_at_utc, utc=True)
    fx = {}
    for f in sorted((Path(records) / "prospective" / day).glob("*/fixtures.csv")):
        for r in pd.read_csv(f).itertuples():
            fx[str(r.game_id)] = pd.Timestamp(r.start_utc)
    c["start"] = pd.to_datetime(c.game_id.map(fx), utc=True)
    if "start_utc" in c.columns:   # arquivos antigos não têm a coluna: usa o calendário gravado
        c["start"] = pd.to_datetime(c.start_utc, utc=True).fillna(c.start)
    c = c[c.gen < c.start]
    if c.empty:
        return c
    c["prio"] = c["mode"].isin(["T30", "T60"]).astype(int)
    last = c.sort_values(["prio", "gen"]).groupby("game_id").tail(1)[["game_id", "prio", "gen"]]
    return c.merge(last, on=["game_id", "prio", "gen"]).drop_duplicates(["game_id", "player_id", "metric"]).reset_index(drop=True)


def trend_vs_defense(records, day, act):
    """Item 6: em TODAS as leituras de direção alta da última edição antes de cada jogo, o realizado ficou abaixo da média do V7.1
    mais vezes quando a defesa era permissiva (dfn = +1) do que quando não era?"""
    c = final_classes(records, day)
    if c.empty:
        return None
    a = act[act.minutes_numeric > 0].set_index("player_id")
    c = c[c.player_id.isin(a.index) & (c.direction == "alta") & (c.v71_mean > 0)]
    if c.empty:
        return None
    c["real"] = [float(a.loc[p, m]) for p, m in zip(c.player_id, c.metric)]
    c["res"] = c.real / c.v71_mean - 1
    c["below"] = c.real < c.v71_mean
    out = []
    groups = [("combo", "Tendência individual de alta + defesa permissiva", (c.ind == 1) & (c.dfn == 1)),
              ("conv", "  └ só as convergências (as que viram cartão)", (c.ind == 1) & (c.dfn == 1) & c.klass.isin(CONV)),
              ("trend", "Tendência individual de alta, defesa neutra", (c.ind == 1) & (c.dfn == 0)),
              ("def", "Defesa permissiva, sem tendência individual", (c.ind == 0) & (c.dfn == 1))]
    for k, lab, msk in groups:
        x = c[msk]
        if len(x):
            out.append(dict(key=lab, g=k, n=len(x), res=x.res.mean(), med=x.res.median(), below=x.below.mean()))
    return dict(rows=out, n=len(c),
                by_metric={m: (len(x), x.res.mean()) for m, x in c[c.dfn == 1].groupby("metric")})


def interp_tvd(R):
    t, d, cb = R.get("trend"), R.get("def"), R.get("combo")
    if not (t and d and cb):
        return ""
    if t["med"] < -0.05 and cb["med"] < -0.05 and d["med"] >= -0.05:
        msg = ("Nesta rodada o excesso veio da <b>tendência individual de alta</b>: ela ficou abaixo da projeção com ou sem defesa permissiva, "
               "enquanto a defesa permissiva sozinha ficou em linha com o V7.1. Ou seja, não há sinal de que a defesa esteja sendo superestimada; "
               "o que pesou foi a sequência quente do jogador não se repetir (regressão à média).")
    elif cb["med"] < t["med"] - 0.05 and d["med"] < -0.05:
        msg = "Nesta rodada a defesa permissiva rendeu abaixo do projetado também sozinha: sinal de que o efeito da defesa pode estar superestimado."
    else:
        msg = "Nesta rodada não há separação clara entre o efeito da tendência e o da defesa."
    return f"<p>{msg} Uma rodada não decide: H2 e H8 seguem em acompanhamento.</p>"


def absences(records, day, ledger, names):
    """Item 8: quem foi projetado e não jogou, separado por aviso prévio (no boletim antes do registro usado), aviso tardio
    (entrou no boletim depois do último registro antes do jogo) e sem aviso (nunca listado como fora)."""
    f = Path(records) / "ledger" / f"{day}.csv"
    if not f.exists():
        return None
    L = pd.read_csv(f, dtype={"game_id": str})
    d = L[~L.played.astype(bool)].copy()
    inj = []
    for x in sorted((Path(records) / "injury_reports" / day).glob("*.csv")):
        try:
            inj.append(pd.read_csv(x))
        except Exception:
            pass
    inj = pd.concat(inj, ignore_index=True) if inj else pd.DataFrame(columns=["player_id", "status", "fetched_at_utc", "report_time_et", "reason"])
    inj = inj[pd.to_numeric(inj.player_id, errors="coerce").notna()].copy()
    inj["player_id"] = inj.player_id.astype(float).astype("int64")
    rows = []
    for r in d.itertuples():
        hist = inj[inj.player_id == r.player_id].sort_values("report_time_et")
        out = hist[hist.status.astype(str).str.lower().isin(["out", "doubtful"])]
        first = out.report_time_et.iloc[0] if len(out) else None
        reason = out.reason.iloc[-1] if len(out) else (hist.reason.iloc[-1] if len(hist) else "")
        if str(r.status) == "out":
            kind = "aviso prévio"
        elif len(out):
            kind = "aviso tardio"
        else:
            kind = "sem aviso"
        nm = names.get(int(r.player_id)) or (hist.player.iloc[-1] if len(hist) and "player" in hist else f"ID {r.player_id}")
        rows.append(dict(kind=kind, pid=int(r.player_id), name=nm, team_id=int(r.team_id), game_id=r.game_id, v3_min=float(r.v3_min),
                         first=first, reason=str(reason or ""), last_status=str(hist.status.iloc[-1]) if len(hist) else "não listado"))
    return pd.DataFrame(rows)


A1_START = "2026-12-03"   # igual a book_audit.A1_START (conferido em teste): a partir daí, leitura sem preço real não é seleção


def no_selection_reason(has_sel, has_edition, ncls, nconv, nfin, day):
    """Seção 9: por que um jogo ficou sem seleção. `nfin` = leituras com linha na edição final (T-60/T-30). Com a regra A1,
    essas leituras existem, mas não viram seleção sem preço real na última coleta."""
    if has_sel:
        return ""
    if not has_edition:
        return "nenhuma edição gravada antes do início"
    if ncls == 0:
        return "a edição final não registrou leituras para este jogo"
    if nconv == 0:
        return f"nenhuma das {ncls} leituras chegou a convergência (forte ou moderada) na edição final"
    if nfin and str(day) >= A1_START:
        return (f"{nfin} leitura(s) na edição final, nenhuma com preço real na última coleta de odds (regra A1); "
                "ficaram registradas como leitura sem preço")
    return (f"{nconv} convergência(s) na edição final, mas nenhuma linha com probabilidade experimental entre 55% e 67% "
            "(faixa que respeita a odd teórica ≥ 1,50), ou abaixo de 20 min recentes")


def coverage(records, day, g, gm_by_game, names_abbr):
    """Item 9: todos os jogos do calendário, com ou sem seleção, e por que um jogo ficou sem seleção."""
    rep = Path(records) / "reports" / day
    fx = {}
    for f in sorted((Path(records) / "prospective" / day).glob("*/fixtures.csv")):
        for r in pd.read_csv(f).itertuples():
            fx[str(r.game_id)] = r
    sels = []
    for f in sorted(rep.glob(f"BDH_{day}_*_SELECOES_*.csv")):
        s = pd.read_csv(f, dtype={"game_id": str})
        sels.append(s)
    S = pd.concat(sels, ignore_index=True) if sels else pd.DataFrame()
    if len(S):
        S["gen"] = pd.to_datetime(S.generated_at_utc, utc=True)
        S["start"] = pd.to_datetime(S.start_utc, utc=True)
        S = S[S.gen < S.start]
    C = final_classes(records, day)
    mans = manifests(rep)
    out = []
    for gid, r in sorted(fx.items(), key=lambda kv: (str(kv[1].start_utc), kv[0])):
        start = pd.Timestamp(r.start_utc)
        lab = f"{names_abbr.get(int(r.away_team_id), r.away_team_id)}@{names_abbr.get(int(r.home_team_id), r.home_team_id)}"
        eds = []
        for st, m in sorted(mans.items()):
            for x in m.get("reports", []):
                if str(x.get("game_id")) == gid and pd.Timestamp(x["generated_at_utc"]) < start:
                    eds.append((m.get("mode"), st))
        modes = pd.Series([a for a, _ in eds]).value_counts().to_dict() if eds else {}
        val = [st for md, st in eds if md in ("T30", "T60")]
        final_mode, final_st = (("validação", max(val)) if val else (("preliminar", max(st for _, st in eds)) if eds else (None, None)))
        cl = C[(C.game_id == gid)] if len(C) else C
        ncls = len(cl)
        nconv = int(cl.klass.isin(CONV).sum()) if ncls else 0
        nconv_dir = int((cl.klass.isin(CONV) & cl.direction.isin(["alta", "baixa"])).sum()) if ncls else 0
        gg = g[g.game_id == gid] if len(g) else g
        prel = S[(S.game_id == gid) & (S["mode"] == "PRELIMINAR") & S.best.astype(bool)] if len(S) else S
        prel_max = int(prel.groupby("generated_at_utc").size().max()) if len(prel) else 0
        fin = S[(S.game_id == gid) & S["mode"].isin(["T30", "T60"]) & S.best.astype(bool)] if len(S) else S
        nfin = int((fin.generated_at_utc == fin.generated_at_utc.max()).sum()) if len(fin) else 0
        why = no_selection_reason(bool(len(gg)), bool(eds), ncls, nconv, nfin, day)
        gmr = gm_by_game.get(gid)
        score = f"{gmr[0]}" if gmr else "—"
        fg = pd.Timestamp(cl.generated_at_utc.iloc[0]) if ncls else None
        out.append(dict(final_gen=fg, final_mode_name=str(cl["mode"].iloc[0]) if ncls else "", gid=gid, game=lab, start=start, modes=modes, final=final_mode, final_st=final_st, ncls=ncls, nconv=nconv,
                        nconv_dir=nconv_dir, nsel=len(gg), hits=int((gg.resultado == "bateu").sum()) if len(gg) else 0,
                        nplayed=int((gg.resultado != "não jogou").sum()) if len(gg) else 0, why=why, prel_max=prel_max, score=score,
                        nfin=nfin if str(day) >= A1_START else 0))
    return out, S


def prelim_shadow(S, gid, act, modes=("PRELIMINAR",)):
    """Cartões que a preliminar mostrou para um jogo que terminou sem seleção: só informação (não entram na conta).
    Com modes=("T30", "T60") devolve as leituras da edição final (caso da regra A1: leitura sem preço)."""
    p = S[(S.game_id == gid) & S["mode"].isin(list(modes)) & S.best.astype(bool)]
    if p.empty:
        return []
    last = p[p.generated_at_utc == p.generated_at_utc.max()]
    a = act[act.minutes_numeric > 0].set_index("player_id")
    rows = []
    for r in last.itertuples():
        if r.player_id in a.index:
            v = float(a.loc[r.player_id, r.metric])
            hit = v > r.line if r.side == "Over" else v < r.line
            rows.append((r, v, "bateria" if hit else "não bateria"))
        else:
            rows.append((r, None, "não jogou"))
    return rows


# ------------------------------------------------------------------ hipóteses (registrar e acompanhar; nunca mudam regra sozinhas)
HYP = [
    ("H1", "Over rende abaixo do esperado e Under não", "acerto − esperado do Over < do Under"),
    ("H2", "Tendência de alta + defesa permissiva superestima o realizado", "mediana do resíduo (real ÷ média V7.1 − 1) das leituras com tendência individual de alta e defesa permissiva < 0"),
    ("H3", "Convergência moderada sai com probabilidade média maior que a forte", "probabilidade média moderada > forte"),
    ("H4", "Os erros vêm principalmente de minutos", "minutos é a causa principal mais frequente entre os erros"),
    ("H5", "Ausências sem aviso de jogadores com papel relevante", "≥ 1 jogador projetado para ≥ 15 min ausente sem aviso"),
    ("H6", "Um único jogo concentra os erros da rodada", "o jogo com mais erros responde por ≥ 40% dos erros"),
    ("H7", "Over de rebotes abaixo do esperado", "acerto − esperado em Over de rebotes < 0"),
    ("H8", "Tendência individual de alta regride, com ou sem defesa permissiva", "mediana do resíduo < 0 tanto com quanto sem defesa permissiva"),
]
REVIEW_RULE = ("Nenhuma hipótese muda parâmetro ou elimina classe sozinha. Revisão só com Eduardo, quando o padrão aparecer em pelo menos "
               "70% de 10 ou mais rodadas e o acumulado tiver pelo menos 150 seleções (ou 1.000 leituras, para H2).")


def hypotheses(day, g, causes, tvd, abs_df, cov):
    j = g[g.resultado != "não jogou"]
    rows = []

    def gap(x):
        return ((x.resultado == "bateu").mean() - x.chance.mean()) if len(x) else np.nan
    o, u = j[j.side == "Over"], j[j.side == "Under"]
    rows.append(("H1", len(o), gap(o), len(u), gap(u), bool(len(o) and len(u) and gap(o) < gap(u))))
    R = {r["g"]: r for r in (tvd or {}).get("rows", [])}
    cb, tr = R.get("combo"), R.get("trend")
    rows.append(("H2", cb["n"] if cb else 0, cb["med"] if cb else np.nan, tr["n"] if tr else 0, tr["med"] if tr else np.nan,
                 bool(cb and cb["med"] < 0)))
    rows_h8 = ("H8", cb["n"] if cb else 0, cb["med"] if cb else np.nan, tr["n"] if tr else 0, tr["med"] if tr else np.nan,
               bool(cb and tr and cb["med"] < 0 and tr["med"] < 0))
    fm, fs = j[j.klass == "Convergência moderada"], j[j.klass == "Convergência forte"]
    rows.append(("H3", len(fm), fm.chance.mean() if len(fm) else np.nan, len(fs), fs.chance.mean() if len(fs) else np.nan,
                 bool(len(fm) and len(fs) and fm.chance.mean() > fs.chance.mean())))
    miss = [c for c in causes if c["resultado"] == "não bateu"]
    cnt = pd.Series([c["main"] for c in miss]).value_counts() if miss else pd.Series(dtype=int)
    share_min = float(cnt.get("minutos", 0) / len(miss)) if miss else np.nan
    rows.append(("H4", len(miss), share_min, len(miss), float(cnt.iloc[0] / len(miss)) if len(cnt) else np.nan,
                 bool(len(cnt) and cnt.index[0] == "minutos")))
    sa = abs_df[(abs_df.kind == "sem aviso") & (abs_df.v3_min >= 15)] if abs_df is not None and len(abs_df) else pd.DataFrame()
    rows.append(("H5", len(sa), float(sa.v3_min.sum()) if len(sa) else 0.0, len(abs_df) if abs_df is not None else 0, np.nan, bool(len(sa))))
    mg = pd.Series([c["game"] for c in miss]).value_counts() if miss else pd.Series(dtype=int)
    rows.append(("H6", len(miss), float(mg.iloc[0] / len(miss)) if len(mg) else np.nan, int(mg.iloc[0]) if len(mg) else 0, np.nan,
                 bool(len(mg) and mg.iloc[0] / len(miss) >= 0.4)))
    ro = j[(j.side == "Over") & (j.metric == "reb")]
    rows.append(("H7", len(ro), gap(ro), 0, np.nan, bool(len(ro) and gap(ro) < 0)))
    rows.append(rows_h8)
    return pd.DataFrame([dict(target_date=day, hyp=h, a_n=an, a_val=av, b_n=bn, b_val=bv, present=pr) for h, an, av, bn, bv, pr in rows])


def hyp_html(cur, hist):
    lab = {h: (t, c) for h, t, c in HYP}
    H = pd.concat([hist, cur], ignore_index=True).drop_duplicates(["target_date", "hyp"], keep="first") if hist is not None and len(hist) else cur
    fmt = dict(H1=lambda r: f"Over {pp(r.a_val)} (n={r.a_n}) × Under {pp(r.b_val)} (n={r.b_n})",
               H2=lambda r: f"mediana {sg(100 * r.a_val)}% (n={r.a_n}); tendência sem defesa permissiva {sg(100 * r.b_val)}% (n={r.b_n})",
               H3=lambda r: f"secundário {pc(r.a_val)} (n={r.a_n}) × principal {pc(r.b_val)} (n={r.b_n})",
               H4=lambda r: f"minutos em {pc(r.a_val)} dos {r.a_n} erros",
               H5=lambda r: f"{r.a_n} jogador(es), {n1(r.a_val, 0)} min projetados",
               H6=lambda r: f"{pc(r.a_val)} dos {r.a_n} erros em um jogo",
               H7=lambda r: f"{pp(r.a_val)} (n={r.a_n})",
               H8=lambda r: f"com defesa permissiva {sg(100 * r.a_val)}% (n={r.a_n}); sem {sg(100 * r.b_val)}% (n={r.b_n})")
    trs = []
    for h, t, c in HYP:
        x = H[H.hyp == h]
        now = cur[cur.hyp == h].iloc[0]
        rounds, pres = x.target_date.nunique(), int(x.present.astype(bool).sum())
        trs.append(f"<tr><td><b>{h}</b> {e(t)}<div class='mu'>Padrão presente se: {e(c)}</div></td>"
                   f"<td>{'🟠 sim' if bool(now.present) else '⚪ não'}<div class='mu'>{e(fmt[h](now))}</div></td>"
                   f"<td class='n'>{pres} de {rounds}</td></tr>")
    return ("<div class='tw'><table><thead><tr><th>Hipótese</th><th>Nesta rodada</th><th class='n'>Rodadas com o padrão</th></tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table></div><p class='mu'>{e(REVIEW_RULE)} Registro: records/ops/auditoria_hipoteses.csv.</p>")


# ------------------------------------------------------------------ página
CSS_EXTRA = (".bad{color:var(--bad);font-weight:600}.ok{color:var(--ok);font-weight:600}h3{font-size:14.5px;margin:16px 0 6px}"
             "details{background:var(--card);border:1px solid var(--ln);border-radius:8px;padding:8px 10px;margin:8px 0}summary{cursor:pointer;font-weight:600}"
             ".tag{display:inline-block;border-radius:10px;padding:1px 8px;font-size:12px;background:var(--blue);margin-right:4px}"
             ".card{background:var(--card);border:1px solid var(--ln);border-radius:8px;padding:10px 12px;margin:10px 0}"
             ".toc{font-size:13px;columns:2;margin:6px 0 0;padding-left:18px}@media(max-width:560px){.toc{columns:1}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}")


def section_cards_overunder(j):
    out = []
    for side, lab in (("Over", "Over (mais de)"), ("Under", "Under (menos de)")):
        x = j[j.side == side]
        if len(x):
            h = int((x.resultado == "bateu").sum())
            out.append(f"<div class='kpi'><b>{h} de {len(x)}</b>{lab}<div class='mu'>real {pc(h / len(x))} · esperado {pc(x.chance.mean())}</div></div>")
    return "<div class='kpis'>" + "".join(out) + "</div>"


def build(g, day, records, players, teams, names, abbr, hist_hyp, audit, generated, deep_game=None):
    """Monta a página e devolve (html, linhas de hipótese desta rodada)."""
    P, T = load_box(players, teams)
    d0 = pd.Timestamp(day)
    act = P[P.game_date == d0].copy()
    act["pra"] = act.pts + act.reb + act.ast
    g = enrich(g, records, day)
    rep = Path(records) / "reports" / day
    # jogos: espn -> times, placar
    fx = {}
    for f in sorted((Path(records) / "prospective" / day).glob("*/fixtures.csv")):
        for r in pd.read_csv(f).itertuples():
            fx[str(r.game_id)] = (int(r.home_team_id), int(r.away_team_id))
    gm_by = {}
    for gid, (h, a) in fx.items():
        gm = game_rows(T, day, h, a)
        if h in gm and a in gm:
            gm_by[gid] = (f"{abbr.get(a, a)} {int(gm[a].pts)} × {int(gm[h].pts)} {abbr.get(h, h)}", gm, h, a)
    team_of = {}
    for r in g.itertuples():
        x = act[act.player_id == r.player_id]
        team_of[r.Index] = int(x.team_id.iloc[0]) if len(x) else None

    # ---- causas por seleção (itens 3 e 4)
    causes = []
    for r in g.itertuples():
        x = act[act.player_id == r.player_id]
        box = x.iloc[0] if len(x) else None
        gid = str(r.game_id)
        gm = gm_by.get(gid, (None, {}, None, None))[1]
        tid = int(box.team_id) if box is not None else None
        oid = int(box.opp_team_id) if box is not None else None
        ref = player_ref(P, day, int(r.player_id))
        tref = team_ref(T, day, tid) if tid else None
        comp = components(r, box, ref, tref, gm, tid, oid) if box is not None and r.resultado != "não jogou" else {}
        at = attribute(r, comp, box, gm, tid, oid) if box is not None else ("nao_jogou", None, [])
        main, sec, flags = at if isinstance(at[2], list) else (at[0], at[1], [])
        causes.append(dict(idx=r.Index, game=r.game, gid=gid, player=r.player, team=r.team, metric=r.metric, side=r.side, line=r.line,
                           chance=r.chance, klass=r.klass, resultado=r.resultado, real=r.real, main=main, sec=sec, flags=flags, comp=comp,
                           box=box, ref=ref, tref=tref, gm=gm, tid=tid, oid=oid,
                           text=explain(r, comp, main, sec, flags, ref) if box is not None else "Não entrou em quadra."))
    j = g[g.resultado != "não jogou"]
    hits = int((j.resultado == "bateu").sum())
    exp_h = float(j.chance.sum())
    p_le = poisson_binomial_cdf(list(j.chance), hits) if len(j) else np.nan
    p_ge = 1 - poisson_binomial_cdf(list(j.chance), hits - 1) if len(j) and hits > 0 else (1.0 if len(j) else np.nan)
    miss = [c for c in causes if c["resultado"] == "não bateu"]
    mc = pd.Series([c["main"] for c in miss]).value_counts() if miss else pd.Series(dtype=int)

    # ---- análises
    tvd = trend_vs_defense(records, day, act)
    ab = absences(records, day, None, names)
    cov, S = coverage(records, day, g, {k: v for k, v in gm_by.items()}, abbr)
    cur_hyp = hypotheses(day, g, causes, tvd, ab, cov)

    # ---- resumo em frases (o que explica os erros)
    summ = []
    if len(j):
        summ.append(f"{hits} de {len(j)} seleções bateram ({pc(hits / len(j))}); o modelo esperava {pc(j.chance.mean())}, ou seja, "
                    f"{n1(exp_h)} acertos. Se as probabilidades estivessem certas e as seleções fossem independentes entre si, acertar {hits} ou menos aconteceria em {pc(p_le)} das rodadas "
                    "(seleções do mesmo jogo ou do mesmo contexto tendem a errar juntas; com essa dependência, rodadas extremas são mais frequentes do que esse número indica) "
                    + "— " + verdict(hits, exp_h, p_le, p_ge) + ".")
        o, u = j[j.side == "Over"], j[j.side == "Under"]
        if len(o) and len(u):
            summ.append(f"Over: {int((o.resultado == 'bateu').sum())} de {len(o)} (esperado {pc(o.chance.mean())}). "
                        f"Under: {int((u.resultado == 'bateu').sum())} de {len(u)} (esperado {pc(u.chance.mean())}).")
    if len(mc):
        summ.append("Fator associado principal dos " + str(len(miss)) + " erros: " + ", ".join(f"{CAUSE_LBL[k].lower()} {v}" for k, v in mc.items()) + ".")
    worst = pd.Series([c["game"] for c in miss]).value_counts()
    if len(worst):
        summ.append(f"Jogo com mais erros: {worst.index[0]} ({worst.iloc[0]} de {len(miss)}).")

    # ---- HTML
    from routine import CSS
    toc = ["Over × Under", "Esperado × realizado", "Projeção × realizado", "Por que cada seleção errou", "Jogo aprofundado",
           "Tendência de alta × defesa permissiva", "Probabilidade média: destaque principal × secundário", "Ausências", "Cobertura dos jogos", "Hipóteses em acompanhamento", "Motor congelado"]
    H = [f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>BDH Auditoria {d0:%d/%m}</title><style>{CSS}{CSS_EXTRA}</style></head><body><div class='wrap'>"
         f"<h1>Auditoria da rodada de {d0:%d/%m/%Y}</h1><div class='mu'>gerada às {generated.tz_convert(SP):%d/%m %Hh%M} (Brasília) · "
         "seleções gravadas antes do início × resultado real · só leitura: nada volta para o motor</div>"]
    if len(j):
        H.append(f"<div class='kpis'><div class='kpi'><b>{hits} de {len(j)}</b>bateram</div><div class='kpi'><b>{pc(hits / len(j))}</b>acerto real</div>"
                 f"<div class='kpi'><b>{pc(j.chance.mean())}</b>esperado pelo modelo</div></div>")
    H.append("<div class='band'><b>Resumo.</b> " + " ".join(e(s) for s in summ) + "</div>")
    H.append("<ol class='toc'>" + "".join(f"<li><a href='#s{i}'>{e(t)}</a></li>" for i, t in enumerate(toc, 1)) + "</ol>")

    # 1 Over × Under
    H.append("<h2 id='s1'>1. Over × Under</h2>" + section_cards_overunder(j))
    H.append(calib_table(calib(g, "side"), "Direção"))
    # 2 esperado × realizado
    H.append("<h2 id='s2'>2. Esperado × realizado</h2><p class='mu'>‘Esperado’ é a média da probabilidade experimental do V7.1 na linha selecionada. "
             "‘P(≤ real)’ é a chance de acertar tão pouco ou menos se as probabilidades estivessem certas <b>e as seleções fossem independentes</b>; seleções do mesmo jogo "
             "compartilham ritmo, placar e rotação, então esse valor subestima a chance de rodadas extremas. Abaixo de 5% merece acompanhamento, não conclusão. "
             "Com poucas seleções por grupo, nenhuma linha isolada é conclusiva.</p>")
    for col, lab, mp in (("metric", "Métrica", ML), ("klass", "Classificação", None), ("game", "Confronto", None)):
        H.append(f"<h3>Por {lab.lower()}</h3>" + calib_table(calib(g, col, mp), lab))
    g2 = g.copy()
    g2["dir_met"] = g2.side + " · " + g2.metric.map(ML)
    H.append("<h3>Por direção × métrica</h3>" + calib_table(calib(g2, "dir_met"), "Direção · métrica"))

    # 3 projeção × realizado
    trs = []
    for c in causes:
        b, rf = c["box"], c["ref"]
        r = g.loc[c["idx"]]
        if b is None:
            trs.append(f"<tr><td>{e(c['player'])} <span class='mu'>{e(c['team'])}</span></td><td colspan='9' class='mu'>não jogou</td></tr>")
            continue
        def cell(proj, real, d=1):
            return f"<td class='n'>{n1(proj, d)} → <b>{n1(real, d)}</b></td>"
        tsr = b.pts / (2 * b.tsa) if b.tsa else np.nan
        trs.append(f"<tr><td>{e(c['player'])} <span class='mu'>{e(c['team'])} · {e(c['side'])} {n1(c['line'])} {e(ML.get(c['metric']))}</span></td>"
                   + cell(r.get("v3_min", np.nan), b.minutes_numeric) + cell(r.get("v71_pts", np.nan), b.pts) + cell(r.get("v71_reb", np.nan), b.reb)
                   + cell(r.get("v71_ast", np.nan), b.ast) + cell(r.get("v71_fg3m", np.nan), b.fg3m)
                   + f"<td class='n'>{n1(rf['fga'] if rf else np.nan)} → <b>{int(b.fga)}</b></td><td class='n'>{n1(rf['fg3a'] if rf else np.nan)} → <b>{int(b.fg3a)}</b></td>"
                   + f"<td class='n'>{n1(rf['fta'] if rf else np.nan)} → <b>{int(b.fta)}</b></td>"
                   + f"<td class='n'>{pc(rf['fg_pct'] if rf else np.nan)} → <b>{pc(b.fgm / b.fga if b.fga else np.nan)}</b><div class='mu'>TS {pc(rf['ts'] if rf else np.nan)} → {pc(tsr)}</div></td></tr>")
    H.append("<h2 id='s3'>3. Projeção × realizado</h2><p class='mu'>Minutos: projeção do V3 no registro usado pela edição. Pontos, rebotes, assistências e "
             "cestas de 3: média do V7.1 (a mesma que gerou a probabilidade). Tentativas (FGA, 3PA, FTA) e eficiência (FG%, TS%): o motor não projeta; "
             "a referência é a média das últimas 10 atuações antes do jogo. Formato: referência → <b>real</b>.</p>"
             "<div class='tw'><table><thead><tr><th>Jogador · seleção</th><th class='n'>Min</th><th class='n'>Pts</th><th class='n'>Reb</th><th class='n'>Ast</th>"
             "<th class='n'>3PM</th><th class='n'>FGA</th><th class='n'>3PA</th><th class='n'>FTA</th><th class='n'>FG% · TS%</th></tr></thead><tbody>"
             + "".join(trs) + "</tbody></table></div>")

    # 4 causas
    H.append(f"<h2 id='s4'>4. Fatores associados a cada erro (e o que pesou nas que bateram)</h2><p class='mu'>São fatores associados ao resultado, medidos depois do jogo; não são causas comprovadas.</p><div class='kpis'>"
             + "".join(f"<div class='kpi'><b>{v}</b>{e(CAUSE_LBL[k])}</div>" for k, v in mc.items()) + "</div>")
    lis = []
    for c in sorted(causes, key=lambda c: (c["resultado"] != "não bateu", c["game"], c["player"])):
        ic = {"bateu": "✅", "não bateu": "❌"}.get(c["resultado"], "➖")
        tag = f"<span class='tag'>{e(CAUSE_LBL[c['main']])}</span>" + (f"<span class='tag'>+ {e(CAUSE_LBL[c['sec']])}</span>" if c["sec"] else "")
        if c["resultado"] == "bateu":
            tag = "<span class='tag'>acertou</span>" + (f"<span class='tag'>apesar de: {e(CAUSE_LBL[c['main']].lower())}</span>" if c["main"] != "variancia" else "")
        lis.append(f"<li>{ic} <b>{e(c['player'])}</b> ({e(c['team'])}, {e(c['game'])}) · {e(c['side'])} {n1(c['line'])} {e(ML.get(c['metric']))} "
                   f"· <span class='mu'>{e(c['klass'])}, {pc(c['chance'])}</span><br>{tag} {e(c['text'])}</li>")
    H.append(f"<ul>{''.join(lis)}</ul><details><summary>Como o fator associado é definido</summary><p class='mu'>{e(CAUSE_RULE)}</p></details>")

    # 5 jogo aprofundado
    worst_gid = None
    if deep_game:
        worst_gid = next((c["gid"] for c in causes if c["game"].replace("@", "-") == deep_game.replace("@", "-") or c["gid"] == deep_game), None)
    if worst_gid is None and len(worst):
        worst_gid = next(c["gid"] for c in causes if c["game"] == worst.index[0])
    H.append("<h2 id='s5'>5. Jogo aprofundado</h2>" + deep_html(worst_gid, causes, g, gm_by, P, T, day, ab, abbr, names, records) if worst_gid else "<h2 id='s5'>5. Jogo aprofundado</h2><p class='mu'>Sem erros nesta rodada.</p>")

    # 6 tendência × defesa
    H.append("<h2 id='s6'>6. Tendência de alta × defesa permissiva</h2>")
    if tvd:
        trs = "".join(f"<tr><td>{e(r['key'])}</td><td class='n'>{r['n']}</td><td class='n'>{sg(100 * r['res'])}%</td><td class='n'>{sg(100 * r['med'])}%</td>"
                      f"<td class='n'>{pc(r['below'])}</td></tr>" for r in tvd["rows"])
        sel_p = j[(j.side == "Over") & (j.dfn == 1)] if "dfn" in j else j.iloc[0:0]
        sel_o = j[(j.side == "Over") & (j.dfn != 1)] if "dfn" in j else j.iloc[0:0]
        R = {r["g"]: r for r in tvd["rows"]}
        def rs(k):
            return f"mediana {sg(100 * R[k]['med'])}%, {pc(R[k]['below'])} abaixo da média ({R[k]['n']} leituras)" if k in R else "sem leituras"
        H.append("<p class='mu'>Todas as leituras com direção de alta na edição que valeu para cada jogo (não só as selecionadas), de quem jogou. "
                 "Resíduo = real ÷ média do V7.1 − 1 (negativo = ficou abaixo do que o modelo projetou). A mediana pesa menos os casos de base pequena.</p>"
                 f"<div class='tw'><table><thead><tr><th>Leituras de alta</th><th class='n'>n</th><th class='n'>Resíduo médio</th><th class='n'>Mediana</th>"
                 f"<th class='n'>Abaixo da média V7.1</th></tr></thead><tbody>{trs}</tbody></table></div>"
                 f"<p><b>Separando os efeitos:</b> com tendência individual <b>e</b> defesa permissiva, {rs('combo')}; nas convergências que viraram cartão, {rs('conv')}. "
                 f"Tendência individual sem defesa permissiva: {rs('trend')}. Defesa permissiva sem tendência: {rs('def')}. "
                 + (f"Entre as seleções Over: com defesa permissiva {int((sel_p.resultado == 'bateu').sum())} de {len(sel_p)} "
                    f"(esperado {pc(sel_p.chance.mean() if len(sel_p) else np.nan)})" if len(sel_p) else "")
                 + (f"; sem, {int((sel_o.resultado == 'bateu').sum())} de {len(sel_o)} (esperado {pc(sel_o.chance.mean())})." if len(sel_o)
                    else ("; todas as seleções Over tinham defesa permissiva (a convergência de alta exige o sinal do adversário)." if len(sel_p) else ""))
                 + "</p>"
                 + interp_tvd(R) +
                 "<p class='mu'>A classificação usa a defesa só como sinal descritivo; a probabilidade vem do V7.1 congelado, que não aplica "
                 "multiplicador de defesa. Se o padrão se confirmar ao longo das rodadas, o ajuste seria na regra de exibição (quando a defesa conta como "
                 "convergência), não no motor. </p>")
    else:
        H.append("<p class='mu'>Sem leituras de classe gravadas para a rodada.</p>")

    # 7 moderada × forte
    H.append("<h2 id='s7'>7. Probabilidade média: destaque principal × secundário</h2>" + conv_html(j))

    # 8 ausências
    H.append("<h2 id='s8'>8. Ausências: com aviso prévio, aviso tardio e sem aviso</h2>" + abs_html(ab, abbr, g, audit))

    # 9 cobertura
    H.append("<h2 id='s9'>9. Cobertura dos jogos</h2>" + cov_html(cov, S, act, g))

    # 10 hipóteses + motor
    H.append("<h2 id='s10'>10. Hipóteses em acompanhamento</h2>" + hyp_html(cur_hyp, hist_hyp))
    shas = sorted(set(str(x) for x in g.get("engine_sha", pd.Series(dtype=str)).dropna()))
    ok = shas == [FROZEN_SHA] or not shas
    H.append("<h2 id='s11'>11. Motor congelado</h2>"
             f"<p>{'✅' if ok else '⚠️'} Seleções geradas pelo motor no SHA <code>{e(', '.join(s[:7] for s in shas) or FROZEN_SHA[:7])}</code> "
             f"(congelado: <code>{FROZEN_SHA[:7]}</code>). Esta auditoria não altera parâmetros do V3 nem do V7.1, não elimina classes nem muda o corte de "
             "odd teórica: ela só lê o que foi gravado antes do jogo e o resultado oficial.</p>" + engine_line(audit))
    H.append("<p class='mu'>Vale a linha principal de cada cartão na última edição gravada antes do início (T-60, T-30 e T-15 prevalecem sobre a edição da manhã). "
             "‘Não jogou’ fica fora da conta. Resultados e tentativas: base oficial de estatísticas (mesma do motor).</p></div></body></html>")
    return "".join(H), cur_hyp


def verdict(hits, exp_h, p_le, p_ge):
    """Texto do resumo escolhido pela diferença real entre acertos e esperado (antes era fixo em 'resultado ruim')."""
    if np.isfinite(p_le) and p_le < 0.05:
        return "abaixo do que o acaso explica bem; vale acompanhar"
    if np.isfinite(p_ge) and p_ge < 0.05:
        return "acima do que o acaso explica bem; não muda nada sozinho"
    if hits <= exp_h - 1:
        return "abaixo do esperado, mas dentro do que uma rodada pode produzir"
    if hits >= exp_h + 1:
        return "acima do esperado, dentro do que uma rodada pode produzir"
    return "dentro do esperado"


def engine_line(audit):
    if not audit or audit.get("status") != "ok":
        return ""
    lv = audit.get("livro", {})
    return (f"<p class='mu'>Livro de confirmação do V7.1: {lv.get('n', 0)} de {lv.get('minimo_para_decidir', 3000)} projeções necessárias "
            f"({lv.get('rodadas', 0)} rodada(s)). " "O livro começou na rodada de 29/11 e as seleções passaram a ser registradas a partir de 30/11; por isso o livro tem uma rodada a mais que o acumulado das seleções. "
            "A decisão sobre as candidatas só acontece quando o livro completar, sem espiar antes.</p>")


def conv_html(j):
    x = j[j.klass.isin(CONV)]
    if x.empty:
        return "<p class='mu'>Sem convergências selecionadas.</p>"
    rows = []
    for (k, m), y in x.groupby(["klass", "metric"]):
        h = int((y.resultado == "bateu").sum())
        rows.append(f"<tr><td>{e(k)}</td><td>{e(ML.get(m, m))}</td><td class='n'>{len(y)}</td><td class='n'>{pc(y.chance.mean())}</td><td class='n'>{h} de {len(y)}</td></tr>")
    f, md = x[x.klass == "Convergência forte"], x[x.klass == "Convergência moderada"]
    disc_f = f.metric.isin(["reb", "ast", "fg3m"]).mean() if len(f) else np.nan
    disc_m = md.metric.isin(["reb", "ast", "fg3m"]).mean() if len(md) else np.nan
    pts_f, pts_m = f[f.metric == "pts"].chance.mean(), md[md.metric == "pts"].chance.mean()
    oth_f, oth_m = f[f.metric != "pts"].chance.mean(), md[md.metric != "pts"].chance.mean()
    pf, pm = f.chance.mean() if len(f) else np.nan, md.chance.mean() if len(md) else np.nan
    if not (np.isfinite(pf) and np.isfinite(pm)):
        cmp = (f"<p><b>Nesta rodada:</b> só houve destaque {'principal' if len(f) else 'secundário'} entre as seleções "
               f"(probabilidade média {pc(pf if len(f) else pm)}); não há comparação a fazer.</p>")
    elif round(100 * pm) > round(100 * pf):
        cmp = f"<p><b>Nesta rodada:</b> o secundário saiu com probabilidade média maior que o principal ({pc(pm)} × {pc(pf)}; n = {len(md)} × {len(f)}).</p>"
    elif round(100 * pf) > round(100 * pm):
        cmp = f"<p><b>Nesta rodada:</b> o principal saiu com probabilidade média maior que o secundário ({pc(pf)} × {pc(pm)}; n = {len(f)} × {len(md)}).</p>"
    else:
        cmp = f"<p><b>Nesta rodada:</b> principal e secundário saíram com a mesma probabilidade média ({pc(pf)}; n = {len(f)} × {len(md)}).</p>"
    return (cmp + "<p><b>O que acontece:</b> a classe (destaque principal/secundário) e a probabilidade vêm de lugares diferentes. A classe mede quantos sinais descritivos "
            "concordam (tendência individual e adversário); a probabilidade vem só da distribuição do V7.1 congelado na linha escolhida. "
            "A linha escolhida é a de maior probabilidade dentro da faixa 55%–67% (o teto de 67% é o corte de odd teórica ≥ 1,50). "
            "Por isso a probabilidade não cresce com a força do sinal: ela fica limitada pelo teto e depende de quão perto do teto cai a meia-linha disponível.</p>"
            + (f"<p><b>Composição:</b> {pc(disc_f)} dos destaques principais eram rebotes, assistências ou cestas de 3 (contra {pc(disc_m)} dos secundários). "
               "Nessas métricas de contagem baixa, cada meia-linha muda muito a probabilidade, e a linha que cabe abaixo de 67% costuma ficar perto de 57%–61%; "
               f"em pontos a escada é fina e a linha fica colada no teto (principal {pc(pts_f)}, secundário {pc(pts_m)} em pontos; "
               f"principal {pc(oth_f)}, secundário {pc(oth_m)} nas demais). Qualquer diferença de médias, para um lado ou para o outro, é em grande parte composição de métricas, não sinal de qual classe é mais segura.</p>"
               if len(f) and len(md) else
               "<p><b>Composição:</b> com uma classe só na rodada não há composição a comparar. Em rebotes, assistências e cestas de 3 cada meia-linha muda "
               "muito a probabilidade, e a linha que cabe abaixo de 67% costuma ficar perto de 57%–61%; em pontos a escada é fina e a linha fica colada no teto.</p>") +
            "<div class='tw'><table><thead><tr><th>Classe</th><th>Métrica</th><th class='n'>n</th><th class='n'>Prob. média</th><th class='n'>Bateram</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div><p class='mu'>Hipótese H3 em acompanhamento. Nada muda no motor nem nas classes.</p>")


def abs_html(ab, abbr, g, audit):
    if ab is None or ab.empty:
        return "<p class='mu'>Sem registro de quem foi projetado e não jogou.</p>"
    sel_teams = set(g.team.astype(str))
    out = ["<div class='kpis'>"]
    for k, lab in (("aviso prévio", "com aviso prévio"), ("aviso tardio", "aviso tardio"), ("sem aviso", "sem aviso")):
        x = ab[ab.kind == k]
        out.append(f"<div class='kpi'><b>{len(x)}</b>{lab}<div class='mu'>{n1(x.v3_min.sum(), 0)} min projetados</div></div>")
    out.append("</div><p class='mu'><b>Aviso prévio</b>: marcado como fora no boletim oficial já no registro usado; o motor tira os minutos dele "
               "(projeção não vale) e o cenário condicionado redistribui. <b>Aviso tardio</b>: entrou como fora/provável desfalque no boletim só depois do "
               "último registro antes do jogo. <b>Sem aviso</b>: nunca listado como fora — decisão técnica ou ausência não informada; o V3 manteve os "
               "minutos dele e dos colegas como se fosse jogar.</p>")
    for k in ("sem aviso", "aviso tardio", "aviso prévio"):
        x = ab[ab.kind == k].sort_values("v3_min", ascending=False)
        if x.empty:
            continue
        lis = "".join(f"<li><b>{e(r.name)}</b> ({e(abbr.get(r.team_id, r.team_id))}) · {n1(r.v3_min, 0)} min projetados"
                      + (f" · {e(r.reason)}" if r.reason and r.reason != "nan" else "")
                      + (f" · <span class='bad'>time com seleção</span>" if abbr.get(r.team_id) in sel_teams and r.v3_min >= 15 and k != "aviso prévio" else "")
                      + "</li>" for r in x.itertuples())
        out.append(f"<details {'open' if k == 'sem aviso' else ''}><summary>{e(k.capitalize())} ({len(x)})</summary><ul>{lis}</ul></details>")
    return "".join(out)


def cov_html(cov, S, act, g):
    trs = []
    for c in cov:
        md = ", ".join(f"{k} {v}×" for k, v in c["modes"].items()) or "—"
        res = f"{c['hits']} de {c['nplayed']}" if c["nsel"] else "—"
        fin = (f"<div>valeu: {e(c['final_mode_name'])} {pd.Timestamp(c['final_gen']).tz_convert(SP):%Hh%M}</div>" if c.get("final_gen") is not None else "")
        trs.append(f"<tr><td><b>{e(c['game'])}</b><div class='mu'>{e(c['score'])}</div></td><td class='mu'>{e(md)}{fin}</td><td class='n'>{c['ncls']}</td>"
                   f"<td class='n'>{c['nconv']}</td><td class='n'>{c['nsel']}</td><td class='n'>{res}</td></tr>")
    out = [f"<p>{len(cov)} jogos no calendário; {sum(1 for c in cov if c['nsel'])} com seleção e {sum(1 for c in cov if not c['nsel'])} sem.</p>"
           "<div class='tw'><table><thead><tr><th>Jogo</th><th>Edições antes do início</th><th class='n'>Leituras</th><th class='n'>Convergências</th>"
           f"<th class='n'>Seleções</th><th class='n'>Bateram</th></tr></thead><tbody>{''.join(trs)}</tbody></table></div>"
           "<p class='mu'>Leituras e convergências da edição que valeu (a última antes do início; a validação T-60/T-30 prevalece sobre preliminares, "
           "mesmo as regeradas depois dela). Horários de Brasília.</p>"]
    for c in cov:
        if c["nsel"]:
            continue
        txt = f"<p><b>{e(c['game'])}</b>: sem seleção porque {e(c['why'])}."
        final = bool(c.get("nfin"))   # regra A1: a edição final tinha leitura, mas sem preço real
        sh = prelim_shadow(S, c["gid"], act, ("T30", "T60") if final else ("PRELIMINAR",)) if len(S) else []
        if sh:
            n_ok = sum(1 for _, _, r in sh if r == "bateria")
            n_pl = sum(1 for _, _, r in sh if r != "não jogou")
            intro = (" Leituras da edição final, só como informação (não contam): " if final else
                     f" A última preliminar mostrava {len(sh)} cartão(ões), retirados na validação; só como informação (não contam): ")
            txt += (f"{intro}{n_ok} de {n_pl} bateriam.</p><ul>"
                    + "".join(f"<li>{e(r.player)} · {e(r.side)} {n1(r.line)} {e(ML.get(r.metric))} ({pc(r.chance)}): real {n1(v) if v is not None else '—'} → {e(res)}</li>"
                              for r, v, res in sh) + "</ul>")
        else:
            txt += "</p>"
        out.append(txt)
    return "".join(out)


def deep_html(gid, causes, g, gm_by, P, T, day, ab, abbr, names, records):
    cs = [c for c in causes if c["gid"] == gid]
    if not cs:
        return ""
    gi = gm_by.get(gid)
    out = []
    if gi:
        score, gm, h, a = gi
        th, ta = team_ref(T, day, h), team_ref(T, day, a)
        exp_pace = np.nanmean([th["pace"] if th else np.nan, ta["pace"] if ta else np.nan])
        pace = float(np.mean([gm[h].pace, gm[a].pace]))
        out.append(f"<div class='card'><b>{e(score)}</b> · ritmo {n1(pace)} posses/48 (média recente dos dois times {n1(exp_pace)}; {sg(100 * (pace / exp_pace - 1))}%) · "
                   + " · ".join(f"{e(abbr.get(t, t))}: {int(gm[t].fgm)}/{int(gm[t].fga)} arremessos, {int(gm[t].fg3m)}/{int(gm[t].fg3a)} de 3, "
                                f"{int(gm[t].reb)} rebotes ({int(gm[t].oreb)} ofensivos), {int(gm[t].ast)} assist." for t in (a, h)) + "</div>")
        if ab is not None and len(ab):
            x = ab[(ab.game_id == gid)].sort_values("v3_min", ascending=False)
            if len(x):
                out.append("<p><b>Ausências neste jogo:</b> " + "; ".join(f"{e(r.name)} ({e(abbr.get(r.team_id, r.team_id))}, {n1(r.v3_min, 0)} min proj., {e(r.kind)})" for r in x.itertuples()) + ".</p>")
    out.append(rotation_html(gid, cs, g, P, day, abbr, names))
    for c in sorted(cs, key=lambda c: (c["resultado"] != "não bateu", c["player"])):
        b, rf = c["box"], c["ref"]
        r = g.loc[c["idx"]]
        ic = {"bateu": "✅", "não bateu": "❌"}.get(c["resultado"], "➖")
        if b is None:
            out.append(f"<div class='card'>{ic} <b>{e(c['player'])}</b>: não jogou.</div>")
            continue
        team_box = P[(P.game_date == pd.Timestamp(day)) & (P.team_id == c["tid"]) & (P.minutes_numeric > 0)].sort_values(c["metric"] if c["metric"] in P else "pts", ascending=False)
        top = ", ".join(f"{e(names.get(int(x.player_id), 'ID ' + str(x.player_id)))} {int(x[c['metric']])}" for _, x in team_box.head(4).iterrows()) if c["metric"] in team_box else ""
        why = str(r.get("why", "") or "")
        sec_tag = f"<span class='tag'>+ {e(CAUSE_LBL[c['sec']])}</span>" if c["sec"] else ""
        out.append(
            f"<div class='card'>{ic} <b>{e(c['player'])}</b> ({e(c['team'])}) · {e(c['side'])} {n1(c['line'])} {e(ML.get(c['metric']))} · {e(c['klass'])}, prob. {pc(c['chance'])}"
            f"<div class='mu'>Leitura gravada antes do jogo: {e(why) if why and why != 'nan' else '—'}</div>"
            "<div class='tw'><table><tbody>"
            f"<tr><td>Minutos</td><td class='n'>{n1(r.get('v3_min', np.nan))} proj. (V3) → <b>{n1(b.minutes_numeric)}</b></td><td class='mu'>{int(b.pf)} faltas · saldo {sg(b.plus_minus)}</td></tr>"
            f"<tr><td>Pontos</td><td class='n'>{n1(r.get('v71_pts', np.nan))} → <b>{int(b.pts)}</b></td><td class='mu'>{int(b.fgm)}/{int(b.fga)} FG ({pc(b.fgm / b.fga if b.fga else np.nan)}; L10 {pc(rf['fg_pct'] if rf else np.nan)}), "
            f"{int(b.fg3m)}/{int(b.fg3a)} de 3, {int(b.ftm)}/{int(b.fta)} LL · L10: {n1(rf['fga'] if rf else np.nan)} FGA, {n1(rf['fta'] if rf else np.nan)} FTA</td></tr>"
            f"<tr><td>Rebotes</td><td class='n'>{n1(r.get('v71_reb', np.nan))} → <b>{int(b.reb)}</b></td><td class='mu'>{int(b.oreb)} of. + {int(b.dreb)} def. · REB% {pc(b.reb_pct)} (L10 {pc(rf['reb_pct'] if rf else np.nan)})"
            + (f" · arremessos errados no jogo (chances de rebote) {int(c['gm'][c['tid']].reb_chances)} (média do time {n1(c['tref']['reb_chances'])})" if c['tid'] in c['gm'] and c['tref'] else "") + "</td></tr>"
            f"<tr><td>Assistências</td><td class='n'>{n1(r.get('v71_ast', np.nan))} → <b>{int(b.ast)}</b></td><td class='mu'>AST% {pc(b.ast_pct)} (L10 {pc(rf['ast_pct'] if rf else np.nan)}) · "
            + (f"cestas do time {int(c['gm'][c['tid']].fgm)} (média {n1(c['tref']['fgm'])})" if c['tid'] in c['gm'] and c['tref'] else "") + f" · {int(b.tov)} erros</td></tr>"
            f"<tr><td>Uso</td><td class='n'>{pc(b.usg_pct)}</td><td class='mu'>L10 {pc(rf['usg'] if rf else np.nan)}</td></tr>"
            "</tbody></table></div>"
            f"<p><span class='tag'>{e(CAUSE_LBL[c['main']])}</span>{sec_tag} "
            f"{e(narrative(c, r))}</p>"
            + (f"<div class='mu'>Quem mais produziu em {e(ML.get(c['metric']))} no time: {top}.</div>" if top else "") + "</div>")
    return "".join(out)


def rotation_html(gid, cs, g, P, day, abbr, names):
    """Rotação do jogo aprofundado: minutos projetados pelo V3 (registro usado pela edição) × minutos reais, nos dois times."""
    rd = next((g.loc[c["idx"]].get("rec_dir") for c in cs if g.loc[c["idx"]].get("rec_dir")), None)
    if not rd or not (Path(rd) / "shadow_projections.csv").exists():
        return ""
    sp = pd.read_csv(Path(rd) / "shadow_projections.csv", dtype={"game_id": str})
    sp = sp[sp.game_id == gid][["player_id", "team_id", "v3_min", "status"]]
    act = P[P.game_date == pd.Timestamp(day)][["player_id", "team_id", "minutes_numeric"]]
    act = act[act.team_id.isin(sp.team_id.unique())]
    j = sp.merge(act, on=["player_id", "team_id"], how="outer")
    j["v3_min"] = j.v3_min.fillna(0)
    j["real"] = j.minutes_numeric.fillna(0)
    j = j[(j.v3_min >= 8) | (j.real >= 8)]
    if j.empty:
        return ""
    sel = {int(g.loc[c["idx"]].player_id) for c in cs}
    j["d"] = j.real - j.v3_min
    big = j[j.d.abs() >= 8].sort_values("d")
    surpr = "; ".join(f"{names.get(int(r.player_id), 'ID ' + str(r.player_id))} ({abbr.get(int(r.team_id), '')}) {n1(r.v3_min)} → {n1(r.real)} min"
                      for r in big.itertuples())
    rows = []
    for tid, x in j.groupby("team_id"):
        x = x.assign(d=x.real - x.v3_min).sort_values("real", ascending=False)
        for r in x.itertuples():
            st = {"out": "fora (aviso)", "unverified": "", "available": "", "questionable": "dúvida", "doubtful": "provável desfalque",
                  "probable": "provável"}.get(str(r.status), "" if pd.isna(r.status) else str(r.status))
            if r.real == 0 and str(r.status) != "out":
                st = "não jogou (sem aviso)"
            star = " ⭐" if int(r.player_id) in sel else ""
            cls = "bad" if r.d <= -5 else "ok" if r.d >= 5 else ""
            rows.append(f"<tr><td>{e(abbr.get(int(tid), tid))}</td><td>{e(names.get(int(r.player_id), 'ID ' + str(r.player_id)))}{star}</td>"
                        f"<td class='n'>{n1(r.v3_min)}</td><td class='n'>{n1(r.real)}</td><td class='n {cls}'>{sg(r.d, 1)}</td><td class='mu'>{e(st)}</td></tr>")
    return ((f"<p><b>Surpresas de rotação (±8 min ou mais):</b> {e(surpr)}.</p>" if surpr else "")
            + "<details open><summary>Rotação: minutos projetados (V3) × reais</summary><div class='tw'><table><thead><tr><th>Time</th><th>Jogador</th>"
            "<th class='n'>Proj.</th><th class='n'>Real</th><th class='n'>Dif.</th><th>Boletim</th></tr></thead><tbody>" + "".join(rows) +
            "</tbody></table></div><p class='mu'>⭐ = teve seleção. Jogadores com 8+ minutos projetados ou reais. Quem estava fora com aviso aparece com "
            "projeção zerada pelo motor quando o registro já tinha o boletim.</p></details>")


def hints(c):
    """Observações automáticas e verificáveis a partir do box score (sem opinião)."""
    b, rf, out = c["box"], c["ref"], []
    if b is None or not rf:
        return out
    if c["metric"] == "ast" and c["side"] == "Over" and np.isfinite(rf.get("usg", np.nan)) and b.usg_pct >= rf["usg"] and b.fga >= rf["fga"] * 1.3:
        out.append(f"virou finalizador: {int(b.fga)} arremessos (L10 {n1(rf['fga'])}) e uso {pc(b.usg_pct)} (L10 {pc(rf['usg'])}); as jogadas terminaram nas mãos dele, não em passe")
    if c["metric"] == "pts" and c["side"] == "Over" and np.isfinite(rf.get("usg", np.nan)) and b.usg_pct <= rf["usg"] * 0.8:
        out.append(f"uso caiu para {pc(b.usg_pct)} (L10 {pc(rf['usg'])}): o volume ofensivo foi para outros")
    if c["metric"] == "reb" and c["side"] == "Over" and c["tid"] in c["gm"] and c["tref"]:
        T = c["gm"][c["tid"]]
        if T.reb_chances < 0.92 * c["tref"]["reb_chances"]:
            out.append(f"jogo com menos arremessos errados ({int(T.reb_chances)} chances de rebote × média {n1(c['tref']['reb_chances'])}): os dois times erraram menos")
    return out


def narrative(c, r):
    """Frase de conclusão para o jogo aprofundado: diz o que faltou, em ordem de tamanho."""
    if c["resultado"] == "não jogou":
        return "Não jogou."
    s = 1 if c["side"] == "Over" else -1
    names = dict(minutos="minutos", volume="volume", aproveitamento="aproveitamento", contexto="contexto do jogo")
    parts = sorted(((-s * math.log(max(v, 1e-3)), k, v) for k, v in c["comp"].items()), reverse=True)
    bad = [f"{names[k]} {sg(100 * (v - 1))}%" for h, k, v in parts if h >= TOL]
    good = [f"{names[k]} {sg(100 * (v - 1))}%" for h, k, v in parts if h <= -TOL]
    proj = r.get("v71_mean", np.nan)
    gap, lab = margin(proj, c["line"], c["side"], c["metric"])
    t = []
    if np.isfinite(gap):
        t.append(f"A projeção do V7.1 estava {n1(abs(proj - c['line']))} {'acima' if (proj - c['line']) > 0 else 'abaixo'} da linha ({n1(proj)} × {n1(c['line'])}), {lab} "
                 f"(estreita = folga a favor abaixo de {n1(MARGIN_NARROW.get(c['metric'], 1.0))}).")
    if c["resultado"] == "não bateu":
        t.append(("Contra a seleção: " + ", ".join(bad) + ".") if bad else "Nenhum componente desviou 10% ou mais contra a seleção: variância normal.")
        if good:
            t.append("A favor: " + ", ".join(good) + ".")
    else:
        t.append("Bateu" + ((" apesar de " + ", ".join(bad)) if bad else "") + (("; ajudaram " + ", ".join(good)) if good else "") + ".")
    h = hints(c)
    if h:
        t.append("Observado: " + "; ".join(h) + ".")
    if c["flags"]:
        t.append("Atenção: " + ", ".join(c["flags"]) + ".")
    return " ".join(t)
