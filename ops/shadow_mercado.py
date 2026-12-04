"""BDH — sombra M6: método de mercado (Under com EV ≥ +7% a partir de queda de odd nas casas de referência). Pré-registrada em 04/12/2026.

Origem: guia de NBA Player Props de @nuncafoisorte_ (OddsNotifier), enviado pelo Eduardo em 04/12. O método não tem modelo de
jogador: segue o mercado. Quando a odd do Under cai numa casa de referência, procura outra casa que ainda pague mais (ou que tenha
uma linha melhor) e entra se o valor esperado contra a chance justa passar de +7%. Aqui roda só em sombra: nada entra no motor
(V3 e V7.1 congelados em c75efdd), nas seleções, nos cartões, na múltipla nem na banca do agente. Regras em ops/shadow_mercado.json
(hash em cada linha).

Regra (adaptada ao que a SportsGameOdds gratuita entrega):
  - só Under, em pontos, rebotes, assistências, cestas de 3 e pts+reb+ast;
  - coleta feita nas últimas 6 h antes do jogo (na prática, o T-60 e o T-30; a coleta das 07h30 só serve de "antes");
  - gatilho: numa casa de referência (FanDuel ou DraftKings; a Pinnacle não vem no plano gratuito), a odd do Under caiu 0,03 ou
    mais na mesma linha desde a coleta anterior, ou a linha caiu (o mercado andou para o Under);
  - ignora quando o mercado está acima da abertura (linha acima da de abertura, ou mesma linha com odd do Under acima da de abertura);
  - chance justa = consenso sem margem das referências que cotam a linha (sem nenhuma, o das outras casas que cotam os dois lados);
  - candidatas: outras casas disponíveis, odd ≥ 1,25, na mesma linha ou numa linha pelo menos 0,5 acima (melhor para o Under);
  - EV = odd × chance justa; entra com EV ≥ 1,07; stake = Kelly ¼ sobre 100 u, entre 1,25 u e 2 u (passo de 0,25 u);
  - uma entrada por jogo × jogador × estatística: a primeira coleta que passa na regra.

Custo: 0 requisições e 0 objetos a mais na SportsGameOdds. Só lê as coletas que o BDH já grava (ODDSMANHA, ODDS_RAW do T-60/T-30).

Pré-jogo:  python ops_src/ops/shadow_mercado.py record --day-dir records/reports/<d> --mode T60 --raw <coleta desta execução>
Manhã (dentro de routine.py como-foi): audit_block(records, dia, act) confere e grava ops/sombra_mercado_avaliacao.csv uma vez por rodada.
"""
import argparse
import datetime as dt
import hashlib
import html as _h
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from odds_compare import american_to_decimal, name_key  # noqa: E402

CFG_PATH = HERE / "shadow_mercado.json"
CFG = json.loads(CFG_PATH.read_text())
STAT = CFG["estatisticas"]
REFS = tuple(CFG["casas_referencia"])
LEDGER = ("ops", "sombra_mercado_avaliacao.csv")
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3", pra="pts + reb + ast")
BOOK = dict(fanduel="FanDuel", draftkings="DraftKings", betmgm="BetMGM", caesars="Caesars", espnbet="ESPN BET", bovada="Bovada",
            unibet="Unibet", pointsbet="PointsBet", williamhill="William Hill", pinnacle="Pinnacle")
QCOLS = ["fetched", "file", "event", "start", "name", "key", "metric", "book", "line", "under", "over", "open_line", "open_under", "cons_line"]


def params_hash():
    return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()[:12]


def _utc(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    t = pd.Timestamp(x)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else np.nan
    except (TypeError, ValueError):
        return np.nan


def _dec(a):
    v = american_to_decimal(a) if a not in (None, "") else None
    return float(v) if v is not None and np.isfinite(v) else np.nan


# ------------------------------------------------------------------ coletas já gravadas -> cotações por casa
def collection_files(day_dir):
    d = Path(day_dir)
    return sorted(list(d.glob("BDH_*_ODDSMANHA_*.json")) + list(d.glob("BDH_*_ODDS_RAW_*.json")))


def parse_collection(path):
    """Uma coleta da SGO -> cotações do Under por casa (com o Over da mesma casa na mesma linha, quando houver)."""
    try:
        d = json.loads(Path(path).read_text())
    except Exception:   # noqa: BLE001
        return pd.DataFrame(columns=QCOLS)
    ft = _utc(d.get("fetched_at_utc")) if isinstance(d, dict) else None
    if ft is None:
        return pd.DataFrame(columns=QCOLS)
    rows = []
    for ev in (d.get("data") or []):
        st = _utc((ev.get("status") or {}).get("startsAt"))
        if st is None:
            continue
        pl, O = ev.get("players") or {}, ev.get("odds") or {}
        for o in O.values():
            if (o.get("betTypeID") != "ou" or o.get("periodID") != "game" or o.get("sideID") != "under" or o.get("cancelled")
                    or o.get("statID") not in STAT or o.get("statEntityID") not in pl):
                continue
            p = pl[o["statEntityID"]]
            nm = p.get("name") or f"{p.get('firstName', '')} {p.get('lastName', '')}".strip()
            ov = O.get(o.get("opposingOddID")) or {}
            obb = ov.get("byBookmaker") or {}
            base = dict(fetched=ft, file=Path(path).name, event=ev.get("eventID"), start=st, name=nm, key=name_key(nm), metric=STAT[o["statID"]],
                        open_line=_num(o.get("openBookOverUnder")), open_under=_dec(o.get("openBookOdds")), cons_line=_num(o.get("bookOverUnder")))
            for book, b in (o.get("byBookmaker") or {}).items():
                if CFG["ignora_indisponivel"] and b.get("available") is False:
                    continue
                upd = _utc(b.get("lastUpdatedAt"))
                if upd is not None and (ft - upd).total_seconds() > 24 * 3600:
                    continue                                   # cotação parada há mais de 24 h
                ln, un = _num(b.get("overUnder")), _dec(b.get("odds"))
                if not (np.isfinite(ln) and np.isfinite(un)):
                    continue
                bo = obb.get(book) or {}
                over = _dec(bo.get("odds")) if bo.get("available") is not False and _num(bo.get("overUnder")) == ln else np.nan
                rows.append(dict(base, book=book, line=ln, under=un, over=over))
    return pd.DataFrame(rows, columns=QCOLS)


def load_quotes(day_dir, files=None):
    fs = files if files is not None else collection_files(day_dir)
    fr = [parse_collection(f) for f in fs]
    fr = [x for x in fr if len(x)]
    return pd.concat(fr, ignore_index=True) if fr else pd.DataFrame(columns=QCOLS)


# ------------------------------------------------------------------ chance justa, EV e stake
def no_vig_under(over, under):
    if not (np.isfinite(over) and np.isfinite(under)) or over <= 1 or under <= 1:
        return np.nan
    return (1 / under) / (1 / over + 1 / under)


def fair_under(g, line, exclude=None):
    """Consenso sem margem do Under na linha: referências primeiro; sem nenhuma, as outras casas com os dois lados."""
    x = g[(g.line == line) & g.over.notna()]
    r = x[x.book.isin(REFS)]
    src = "referências"
    if r.empty:
        r, src = x[x.book != exclude], "consenso das casas"
    ps = [no_vig_under(a, b) for a, b in zip(r.over, r.under)]
    ps = [p for p in ps if np.isfinite(p)]
    if not ps:
        return np.nan, "sem chance justa"
    return float(np.mean(ps)), f"{src} ({', '.join(BOOK.get(b, b) for b in sorted(set(r.book)))})"


def stake(p, odd):
    B = CFG["banca"]
    if not (np.isfinite(p) and np.isfinite(odd)) or odd <= 1:
        return 0.0
    f = (p * odd - 1) / (odd - 1)
    if f <= 0:
        return 0.0
    s = round(B["kelly_fracao"] * f * B["banca_u"] / B["passo_u"]) * B["passo_u"]
    return float(min(B["stake_max_u"], max(B["stake_min_simples_u"], s)))


def detect(Q, cur_file):
    """Alertas da coleta cur_file contra a coleta anterior de cada casa de referência. Uma linha por jogo × jogador × estatística."""
    cur = Q[Q.file == cur_file]
    if cur.empty:
        return pd.DataFrame()
    ft = cur.fetched.iloc[0]
    prev = Q[Q.fetched < ft]
    win = pd.Timedelta(hours=CFG["janela_horas_antes"])
    out = []
    for (ev, key, met), g in cur.groupby(["event", "key", "metric"]):
        st = g.start.iloc[0]
        if not (st - win <= ft < st):
            continue
        pg = prev[(prev.event == ev) & (prev.key == key) & (prev.metric == met)]
        best = None
        for r in g[g.book.isin(REFS)].itertuples():
            pr = pg[pg.book == r.book]
            if pr.empty:
                continue
            p0 = pr.sort_values("fetched").iloc[-1]
            if r.line == p0.line and p0.under - r.under >= CFG["queda_minima_odd"] - 1e-9:
                gat = "queda de odd"
            elif CFG["queda_de_linha_conta"] and r.line < p0.line:
                gat = "queda de linha"
            else:
                continue
            a = dict(event=ev, start=st, fetched=ft, player=g.name.iloc[0], key=key, metric=met, ref_casa=r.book, gatilho=gat,
                     ref_linha_antes=float(p0.line), ref_odd_antes=float(p0.under), ref_coleta_antes=p0.fetched.isoformat(),
                     ref_linha=float(r.line), ref_odd=float(r.under), abertura_linha=float(r.open_line), abertura_odd=float(r.open_under),
                     linha_consenso=float(r.cons_line), horas_antes=round((st - ft).total_seconds() / 3600, 2))
            motivo = ""
            if CFG["ignora_acima_da_abertura"] and np.isfinite(r.open_line):
                if r.line > r.open_line:
                    motivo = "acima da abertura (linha subiu)"
                elif r.line == r.open_line and np.isfinite(r.open_under) and r.under > r.open_under:
                    motivo = "acima da abertura (odd do Under)"
            cands = []
            for c in g[(g.book != r.book) & (g.under >= CFG["odd_minima"])].itertuples():
                if not (c.line == r.line or c.line >= r.line + CFG["diferenca_minima_linha"]):
                    continue
                p, src = fair_under(g, c.line, exclude=c.book)
                evv = c.under * p if np.isfinite(p) else np.nan
                cands.append((evv if np.isfinite(evv) else -1, c, p, src, evv))
            if cands:
                _, c, p, src, evv = max(cands, key=lambda z: (z[0], z[1].under))
                a.update(casa=c.book, linha=float(c.line), odd=float(c.under), tipo_linha="mesma linha" if c.line == r.line else "linha melhor",
                         p_justa=p, fonte_justa=src, ev=evv)
            else:
                a.update(casa=None, linha=np.nan, odd=np.nan, tipo_linha=None, p_justa=np.nan, fonte_justa="", ev=np.nan)
                motivo = motivo or "nenhuma outra casa paga a linha"
            if not motivo and not (np.isfinite(a["ev"]) and a["ev"] >= CFG["ev_minimo"] - 1e-9):
                motivo = "EV abaixo de +7%" if np.isfinite(a["ev"]) else "sem chance justa"
            a["entra"] = not motivo
            a["motivo"] = motivo or "entra"
            a["stake_u"] = stake(a["p_justa"], a["odd"]) if a["entra"] else 0.0
            rank = (a["entra"], a["ev"] if np.isfinite(a["ev"]) else -9)
            if best is None or rank > best[0]:
                best = (rank, a)
        if best:
            out.append(best[1])
    return pd.DataFrame(out)


def player_ids(names):
    inv = {}
    for pid, nm in (names or {}).items():
        inv.setdefault(name_key(nm), int(pid))
    return inv


def record(day_dir, cur, mode, target, names=None, now=None):
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    Q = load_quotes(day_dir)
    A = detect(Q, Path(cur).name)
    if A.empty:
        return None, 0, 0
    inv = player_ids(names)
    A["player_id"] = [inv.get(k) for k in A.key]
    A["start"] = A.start.map(lambda t: t.isoformat())
    A["fetched"] = A.fetched.map(lambda t: t.isoformat())
    A.insert(0, "record_type", "SHADOW_M6_MERCADO_PREGAME")
    A.insert(1, "target_date", target)
    A.insert(2, "mode", mode)
    A.insert(3, "generated_at_utc", now.isoformat())
    A["param_version"] = CFG["versao"]
    A["param_hash"] = params_hash()
    A["engine_note"] = "pós-modelo; nada entra no motor nem nas seleções"
    f = Path(day_dir) / f"BDH_{target}_{mode}_SOMBRAMERCADO_{now:%Y%m%dT%H%M%SZ}.csv"
    A.to_csv(f, index=False)
    return f, len(A), int(A.entra.sum())


# ------------------------------------------------------------------ conferência (manhã)
def first_alerts(day_dir):
    """Alertas gravados antes do jogo; por jogo × jogador × estatística vale a primeira entrada (ou, sem entrada, o primeiro alerta)."""
    fs = sorted(Path(day_dir).glob("BDH_*_SOMBRAMERCADO_*.csv"))
    if not fs:
        return pd.DataFrame()
    R = pd.concat([pd.read_csv(f, dtype={"event": str}) for f in fs], ignore_index=True)
    R["fetched_ts"] = pd.to_datetime(R.fetched, utc=True, format="mixed")
    R["_s"] = pd.to_datetime(R.start, utc=True, format="mixed")
    R = R[R.fetched_ts < R._s].copy()
    if R.empty:
        return R
    R["entra"] = R.entra.astype(str).str.lower() == "true"
    R = R.sort_values(["entra", "fetched_ts"], ascending=[False, True]).drop_duplicates(["event", "key", "metric"])
    return R.drop(columns=["_s"]).sort_values("fetched_ts").reset_index(drop=True)


def closing(R, Q):
    """Fechamento: última coleta antes do jogo com o mercado. CLV = odd da entrada × chance justa no fechamento − 1, na linha da entrada;
    CLV em pontos = linha da entrada − linha de consenso no fechamento (positivo é bom para o Under)."""
    R = R.copy()
    cols = dict(coleta_fech=[], linha_fech=[], p_fech=[], clv=[], clv_pontos=[], mesma_coleta=[])
    for r in R.itertuples():
        g = Q[(Q.event == r.event) & (Q.key == r.key) & (Q.metric == r.metric) & (Q.fetched < Q.start)]
        if g.empty:
            for k in cols:
                cols[k].append(np.nan if k != "mesma_coleta" else None)
            continue
        last = g.fetched.max()
        g = g[g.fetched == last]
        p, _ = fair_under(g, r.linha) if np.isfinite(r.linha) else (np.nan, "")
        lf = float(g.cons_line.iloc[0])
        cols["coleta_fech"].append(last.isoformat())
        cols["linha_fech"].append(lf)
        cols["p_fech"].append(p)
        cols["clv"].append(r.odd * p - 1 if np.isfinite(p) and np.isfinite(r.odd) else np.nan)
        cols["clv_pontos"].append(r.linha - lf if np.isfinite(r.linha) and np.isfinite(lf) else np.nan)
        cols["mesma_coleta"].append(bool(last <= r.fetched_ts))
    for k, v in cols.items():
        R[k] = v
    return R


def grade(R, act):
    if R is None or R.empty:
        return R
    a = act[act.minutes_numeric.fillna(0) > 0].copy()
    a["player_id"] = pd.to_numeric(a.player_id).astype("int64")
    a = a.drop_duplicates("player_id").set_index("player_id")
    by_name = {}
    for c in ("player_name", "name"):
        if c in act.columns:
            by_name = {name_key(n): int(p) for n, p in zip(act[c], act.player_id) if isinstance(n, str)}
            break
    R = R.copy()
    pid = [int(p) if pd.notna(p) else by_name.get(k) for p, k in zip(R.player_id, R.key)]
    R["player_id"] = pid
    R["real"] = [float(a.loc[p, m]) if p is not None and p in a.index and m in a.columns else np.nan for p, m in zip(pid, R.metric)]
    R["resultado"] = np.where(R.real.notna(), "jogou", "não jogou")
    ok = R.real.notna() & R.linha.notna()
    hit = R.real < R.linha
    push = ok & (R.real == R.linha)
    R["acerto"] = pd.array(np.where(ok & ~push, hit, None), dtype="boolean")
    R["ret_unid"] = np.where(ok & ~push, np.where(hit, R.odd - 1, -1.0), np.where(push, 0.0, np.nan))
    st = pd.to_numeric(R.stake_u, errors="coerce").fillna(0)
    R["stake_conferida"] = np.where(ok, st, 0.0)
    R["lucro_u"] = np.where(ok, st * np.nan_to_num(R.ret_unid), 0.0)
    R["game_id"] = R.event
    return R


def record_eval(records, day, G):
    f = Path(records).joinpath(*LEDGER)
    if G is None or G.empty:
        return False
    old = pd.read_csv(f, usecols=["target_date"]) if f.exists() else pd.DataFrame()
    if len(old) and day in set(old.target_date.astype(str)):
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    G.drop(columns=[c for c in ("fetched_ts",) if c in G], errors="ignore").to_csv(f, mode="a", header=not f.exists(), index=False)
    return True


def _grp(lab, v, n_boot=2000):
    import shadow_m as SM
    d = SM._row(lab, v, ok="acerto", ret="ret_unid", exp="p_justa", n_boot=n_boot)
    v = v[v.acerto.notna()] if len(v) else v
    if d.get("n"):
        stk = float(v.stake_conferida.sum())
        d["stake"], d["lucro"] = stk, float(v.lucro_u.sum())
        d["roi"] = d["lucro"] / stk if stk > 0 else np.nan
        c = v[v.mesma_coleta.astype(str).str.lower() == "false"] if "mesma_coleta" in v else v.iloc[:0]
        c = c[pd.to_numeric(c.clv, errors="coerce").notna()]
        d["clv_n"] = len(c)
        d["clv"] = float(pd.to_numeric(c.clv).mean()) if len(c) else np.nan
        d["clv_pos"] = float((pd.to_numeric(c.clv) > 0).mean()) if len(c) else np.nan
        cp = pd.to_numeric(v.clv_pontos, errors="coerce").dropna()
        d["clv_pontos"] = float(cp.mean()) if len(cp) else np.nan
    return d


def summary(G, n_boot=2000):
    if G is None or G.empty:
        return []
    g = G[G.resultado == "jogou"].copy()
    ent = g[g.entra.astype(str).str.lower() == "true"]
    fora = g[g.entra.astype(str).str.lower() != "true"]
    rows = [_grp("Entradas da regra (Under, EV ≥ +7%)", ent, n_boot),
            _grp("· na mesma linha", ent[ent.tipo_linha == "mesma linha"], n_boot),
            _grp("· em linha melhor (≥ 0,5)", ent[ent.tipo_linha == "linha melhor"], n_boot),
            _grp("· gatilho: queda de odd", ent[ent.gatilho == "queda de odd"], n_boot),
            _grp("· gatilho: queda de linha", ent[ent.gatilho == "queda de linha"], n_boot),
            _grp("Controle: alerta com EV entre 0 e +7%", fora[(fora.motivo == "EV abaixo de +7%") & (pd.to_numeric(fora.ev, errors="coerce") >= 1)], n_boot),
            _grp("Controle: alerta acima da abertura", fora[fora.motivo.astype(str).str.startswith("acima da abertura")], n_boot)]
    return rows


def _fmt(v, f):
    return f(v) if v is not None and np.isfinite(v) else "—"


def summary_html(rows, G, day=None):
    from book_audit import pc, sg, n1
    head = "<h2 id='sombra-mercado'>Sombra M6: método de mercado, Under com EV ≥ +7% (pré-registrada em 04/12)</h2>"
    if not rows:
        return head + ("<p class='mu'>Ainda sem rodada conferida. Nenhuma decisão muda por causa desta sombra. A regra só olha as coletas "
                       "das últimas 6 h antes do jogo (T-60 e T-30), comparadas com a coleta anterior.</p>")
    rounds = G.target_date.nunique()
    t1, t2 = [], []
    for r in rows:
        lab = _h.escape(r["grupo"])
        if not r.get("n"):
            t1.append(f"<tr><td>{lab}</td><td class='n'>0</td><td colspan='4' class='mu'>sem casos</td></tr>")
            continue
        dif = f"{sg(100 * r['dif'])} <span class='mu'>({sg(100 * r['dif_ci'][0])} a {sg(100 * r['dif_ci'][1])})</span>"
        ret = f"{sg(100 * r['ret'])}% <span class='mu'>({sg(100 * r['ret_ci'][0])}% a {sg(100 * r['ret_ci'][1])}%)</span>"
        t1.append(f"<tr><td>{lab}</td><td class='n'>{r['n']}</td><td class='n'>{pc(r['acerto'], 1)}</td><td class='n'>{pc(r['esperado'], 1)}</td>"
                  f"<td class='n'>{dif}</td><td class='n'>{ret}</td></tr>")
        t2.append(f"<tr><td>{lab}</td><td class='n'>{n1(r['stake'], 2)}</td><td class='n'>{sg(r['lucro'], 2)}</td><td class='n'>{_fmt(r['roi'], lambda x: sg(100 * x) + '%')}</td>"
                  f"<td class='n'>{_fmt(r['clv'], lambda x: sg(100 * x) + '%')} <span class='mu'>({r['clv_n']})</span></td>"
                  f"<td class='n'>{pc(r['clv_pos'], 0)}</td><td class='n'>{_fmt(r['clv_pontos'], lambda x: sg(x, 2))}</td></tr>")
    lst = ""
    if day is not None:
        d = G[(G.target_date.astype(str) == str(day)) & (G.entra.astype(str).str.lower() == "true")]
        if len(d):
            li = []
            for x in d.itertuples():
                res = "não jogou" if x.resultado == "não jogou" else (f"{n1(x.real, 0)} → " + ("empate" if pd.isna(x.acerto) else "bateu" if bool(x.acerto) else "não bateu"))
                li.append(f"<tr><td>{_h.escape(str(x.player))}</td><td>{ML.get(x.metric, x.metric)}</td><td class='n'>U {n1(x.linha)}</td>"
                          f"<td>{BOOK.get(x.casa, x.casa)}</td><td class='n'>{n1(x.odd, 2)}</td><td class='n'>{sg(100 * (x.ev - 1))}%</td>"
                          f"<td class='n'>{n1(x.stake_u, 2)} u</td><td>{_h.escape(res)}</td><td class='n'>{sg(x.lucro_u, 2)}</td>"
                          f"<td class='n'>{_fmt(x.clv, lambda v: sg(100 * v) + '%') if str(x.mesma_coleta).lower() == 'false' else '—'}</td></tr>")
            lst = ("<h3>Entradas da rodada</h3><div class='tw'><table><thead><tr><th>Jogador</th><th>Mercado</th><th class='n'>Linha</th><th>Casa</th>"
                   "<th class='n'>Odd</th><th class='n'>EV</th><th class='n'>Stake</th><th>Resultado</th><th class='n'>Lucro (u)</th><th class='n'>CLV</th>"
                   f"</tr></thead><tbody>{''.join(li)}</tbody></table></div>")
        else:
            lst = "<p class='mu'>Nenhuma entrada da regra nesta rodada.</p>"
    return (head + f"<p class='mu'>Acumulado de {rounds} rodada(s). Método de @nuncafoisorte_ (sem modelo de jogador: segue a queda de odd nas "
            "casas de referência e procura outra casa que ainda pague mais). Referências: FanDuel e DraftKings (a Pinnacle não vem no plano "
            "gratuito). Usa só as coletas que o BDH já faz, sem custo extra.</p>"
            "<div class='tw'><table><thead><tr><th>Grupo</th><th class='n'>n</th><th class='n'>Acerto</th><th class='n'>Esperado</th>"
            f"<th class='n'>Diferença p.p. (IC 90%)</th><th class='n'>Retorno/unid. (IC 90%)</th></tr></thead><tbody>{''.join(t1)}</tbody></table></div>"
            "<div class='tw'><table><thead><tr><th>Grupo</th><th class='n'>Stake (u)</th><th class='n'>Lucro (u)</th><th class='n'>ROI</th>"
            "<th class='n'>CLV médio (n)</th><th class='n'>CLV &gt; 0</th><th class='n'>CLV em pontos</th></tr></thead>"
            f"<tbody>{''.join(t2)}</tbody></table></div>{lst}"
            "<p class='mu'>Esperado = chance justa do Under na entrada (consenso sem margem). ROI = lucro ÷ stake da regra (Kelly ¼, 1,25 a 2 u). "
            "CLV = odd da entrada × chance justa no fechamento − 1, só quando o fechamento é uma coleta posterior à da entrada; CLV em pontos = "
            "linha da entrada − linha de consenso no fechamento. Revisão só com padrão em 70% de 10 ou mais rodadas e 150 ou mais casos.</p>")


def audit(records, day, act, no_ledger=False):
    dd = Path(records) / "reports" / day
    R = first_alerts(dd)
    G = None
    if R is not None and len(R):
        G = grade(closing(R, load_quotes(dd)), act)
        if not no_ledger:
            record_eval(records, day, G)
    f = Path(records).joinpath(*LEDGER)
    hist = pd.read_csv(f, dtype={"event": str, "game_id": str}) if f.exists() else pd.DataFrame()
    if no_ledger and G is not None and len(G):
        G = G.drop(columns=["fetched_ts"], errors="ignore")
        hist = pd.concat([hist[hist.target_date.astype(str) != day] if len(hist) else hist, G], ignore_index=True)
    return hist


def audit_block(records, day, act, no_ledger=False):
    hist = audit(records, day, act, no_ledger)
    return summary_html(summary(hist), hist, day)


# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("record")
    a.add_argument("--day-dir", required=True); a.add_argument("--mode", required=True); a.add_argument("--raw", required=True)
    a.add_argument("--target"); a.add_argument("--no-names", action="store_true")
    z = ap.parse_args()
    target = z.target or re.search(r"BDH_(\d{4}-\d{2}-\d{2})_", Path(z.raw).name).group(1)
    names = {}
    if not z.no_names:
        try:
            import report_game as rg
            names = rg.load_registry()[0]
        except Exception as ex:   # noqa: BLE001
            print(f"::warning::registro de nomes indisponível ({ex!r}); a conferência casa por nome")
    f, n, k = record(z.day_dir, z.raw, z.mode, target, names)
    print(json.dumps(dict(sombra_mercado=str(f) if f else None, alertas=n, entradas=k, custo_sgo="0 objetos"), ensure_ascii=False))


if __name__ == "__main__":
    main()
