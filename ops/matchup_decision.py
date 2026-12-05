"""BDH — vista de decisão do relatório do confronto (pedido do Eduardo, 30/11 20h26 Brasília).

A página abre, por jogo, com o essencial para decidir: contexto do jogo (campanha, posição na conferência, sequência,
odds do jogo, desfalques e 2–3 frases) e um cartão por jogador selecionado (linha, odd teórica e da casa, projeção,
sequência das últimas 10 atuações, como a defesa cede para a posição dele e o porquê em 2–3 frases). Toda a análise
A–I e a matemática ficam em "ver detalhes".

Odds de casas (SportsGameOdds) são só informação: nunca entram no motor nem mudam linha, classe ou probabilidade.
A página sai com marcadores <!--BDH:GODDS {...}--> / <!--BDH:BOOK {...}--> que este módulo preenche depois da busca
de odds (`python ops/matchup_decision.py --fill-odds --out <pasta do dia>`), usando o último *_ODDS_RAW_*.json do dia.
"""
import argparse
import html
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

SP = ZoneInfo("America/Sao_Paulo")
EAST = {"ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DET", "IND", "MIA", "MIL", "NYK", "ORL", "PHI", "TOR", "WAS"}
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
ALIAS = dict(GSW="GS", NOP="NO", NYK="NY", SAS="SA", UTA="UTAH", WAS="WSH", PHX="PHO")
BOOK = dict(fanduel="FanDuel", draftkings="DraftKings", betmgm="BetMGM", caesars="Caesars", espnbet="ESPN BET", bovada="Bovada",
            unibet="Unibet", pointsbet="PointsBet", williamhill="William Hill", stake="Stake")


def e(x):
    return html.escape(str(x))


def n1(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    if not np.isfinite(x):
        return "—"
    return f"{x:.{d}f}".replace(".", ",")


def sg(x, d=1):
    s = n1(x, d)
    return s if s == "—" or s.startswith("-") else "+" + s


def dec(o):
    return f"{o:.2f}".replace(".", ",")


CSS = """
.dg{border:1px solid var(--ln);border-radius:12px;padding:12px;margin:10px 0;background:var(--card)}
.dg .tw2{overflow-x:auto}.dg table{width:100%;border-collapse:collapse;font-size:14px}.dg td,.dg th{padding:4px 6px;border-bottom:1px solid var(--ln);text-align:left}
.vd i{font-style:normal;display:inline-block;width:20px;text-align:center;border-radius:4px;margin-right:2px;font-size:12px;font-weight:600}.vd .w{background:rgba(26,127,55,.18)}.vd .l{background:rgba(198,40,40,.16)}
.dg .ctx{margin:8px 0 0;padding-left:18px}.dg .ctx li{margin:3px 0}
.pick{border:1px solid var(--ln);border-left:4px solid var(--ok);border-radius:12px;padding:12px;margin:10px 0;background:var(--card)}
.pick.under{border-left-color:var(--bad)}
.pick .top{display:flex;justify-content:space-between;gap:10px;align-items:flex-start}
.pick .top>div:first-child{flex:1 1 180px}.pick .ln{font-size:20px;font-weight:700}.pick .od{font-size:14px;margin-top:2px}
.pick .pj{text-align:right;min-width:90px}.pick .pj b{font-size:26px;display:block;line-height:1.1}
.seq{display:flex;flex-wrap:wrap;gap:4px;margin:8px 0}.seq span{min-width:38px;text-align:center;border-radius:6px;padding:3px 4px;font-size:13px;line-height:1.2}
.seq .h{background:rgba(22,163,74,.16)}.seq .m{background:rgba(220,38,38,.14)}.seq small{display:block;font-size:10px;opacity:.75}.seq .lm{font-style:normal;font-weight:700;color:var(--bad)}
.pick .why{margin:6px 0 0;padding-left:18px}.pick .why li{margin:3px 0}
details.full>summary{font-weight:600;margin:14px 0 6px}
"""


# ------------------------------------------------------------------ jogo
def team_snapshot(col, tid, abbr):
    """Campanha, posição na conferência (por % de vitórias na temporada), últimos 5 e sequência atual."""
    cur = col.cur
    rec = {}
    for t, v in cur.groupby("team_id"):
        w = int((v.margin > 0).sum())
        rec[t] = (w, len(v) - w)
    w, l_ = rec.get(tid, (0, 0))
    ab = abbr[tid]
    conf = "Leste" if ab in EAST else "Oeste"
    same = [t for t in rec if (abbr.get(t) in EAST) == (ab in EAST)]
    pct = {t: rec[t][0] / max(1, sum(rec[t])) for t in same}
    pos = 1 + sum(1 for t in same if pct[t] > pct.get(tid, 0))
    v = cur[cur.team_id == tid].sort_values("game_date")
    res = ["V" if m > 0 else "D" for m in v.margin]
    last5 = " ".join(res[-5:])
    streak = ""
    if res:
        k = 1
        while k < len(res) and res[-k - 1] == res[-1]:
            k += 1
        streak = f"{k} {'vitória' if res[-1] == 'V' else 'derrota'}{'s' if k > 1 else ''} seguida{'s' if k > 1 else ''}"
    return dict(rec=f"{w}–{l_}", conf=conf, pos=pos, last5=last5, streak=streak)


def absences_line(mx, status, tid, ab, season, min_mpg=15):
    """Desfalques e dúvidas relevantes (≥ 15 min/jogo) em uma linha, com o que sai em produção por jogo."""
    if status is None or not len(status):
        return f"<b>{e(ab)}</b>: boletim indisponível nesta execução."
    s = status[status.team_id == tid]
    outs, dbt, lost = [], [], dict(pts=0.0, reb=0.0, ast=0.0)
    for x in s.itertuples():
        st = str(x.status).lower()
        if st not in ("out", "doubtful", "questionable"):
            continue
        v = mx.q[(mx.q.player_id == x.player_id) & (mx.q.season_label == season) & (mx.q.team_id == tid)]
        if v.empty or v.mins.mean() < min_mpg:
            continue
        txt = f"{mx.nm(int(x.player_id))} ({n1(v.mins.mean())} min, {n1(v.pts.mean())} pts)"
        if st == "out":
            outs.append(txt)
            for k in lost:
                lost[k] += float(v[k].mean())
        else:
            dbt.append(txt)
    parts = []
    if outs:
        parts.append("fora: " + ", ".join(outs) + f" — saem {n1(lost['pts'])} pts, {n1(lost['reb'])} reb e {n1(lost['ast'])} ast por jogo")
    if dbt:
        parts.append("em dúvida: " + ", ".join(dbt))
    return f"<b>{e(ab)}</b> " + e("; ".join(parts) if parts else "nenhum desfalque relevante no boletim") + "."


def odds_marker(gid, A, H, start_utc):
    meta = json.dumps(dict(gid=str(gid), A=A, H=H, start=pd.Timestamp(start_utc).isoformat()))
    return f"<!--BDH:GODDS {meta}--><span class='mu'>Odds do jogo: ainda não coletadas nesta edição (a coleta acontece no T-60 de cada horário, com atualização no T-30).</span><!--/BDH:GODDS-->"


def game_header(col, mx, status, home, away, A, H, tip, gid, start_utc, abbr, pace_est, lg_pace, ctx, envl, badge):
    sa, sh = team_snapshot(col, away, abbr), team_snapshot(col, home, abbr)
    chip = lambda r: "".join(f"<i class='{'w' if x == 'V' else 'l'}'>{x}</i>" for x in r.split())
    rows = "".join(f"<tr><td>{badge(ab)}<br><span class='mu'>{'fora' if t == away else 'casa'}</span></td><td><b>{s['rec']}</b><br><span class='mu'>{s['pos']}º {s['conf']}</span></td>"
                   f"<td><span class='vd'>{chip(s['last5'])}</span><br><span class='mu'>{e(s['streak'])}</span></td></tr>"
                   for t, ab, s in ((away, A, sa), (home, H, sh)))
    tab = f"<table><thead><tr><th>Time</th><th>Campanha</th><th>Últimos 5 (mais recente à direita)</th></tr></thead><tbody>{rows}</tbody></table>"
    ctx_l = []
    gap = ctx[home]["net"] - ctx[away]["net"]
    if np.isfinite(gap):
        fav = H if gap > 0 else A
        ctx_l.append(f"No saldo por 100 posses da temporada, {fav} leva vantagem de {n1(abs(gap))} pontos"
                     + (" — diferença grande, com risco de placar elástico e minutos menores no fim." if abs(gap) >= 8 else "."))
    if np.isfinite(pace_est):
        rel = "acima" if pace_est > lg_pace + 1 else "abaixo" if pace_est < lg_pace - 1 else "perto"
        ctx_l.append(f"Ritmo esperado de cerca de {n1(pace_est, 0)} posses, {rel} da média da liga ({n1(lg_pace, 0)}): "
                     + ("mais posses tendem a inflar números." if rel == "acima" else "menos posses tendem a segurar números." if rel == "abaixo" else "sem efeito claro."))
    b2b = [ab for t, ab in ((away, A), (home, H)) if ctx[t]["b2b"]]
    if b2b:
        ctx_l.append(f"{' e '.join(b2b)} joga{'m' if len(b2b) > 1 else ''} pela segunda noite seguida (back-to-back).")
    if envl.get("pos"):
        ctx_l.append("Ponto do confronto: " + envl["pos"][0] + ".")
    des = [absences_line(mx, status, away, A, mx.season), absences_line(mx, status, home, H, mx.season)]
    h2h = h2h_games(col, home, away, abbr)
    h2h_html = ("<p style='margin:8px 0 0'><b>🆚 Últimos confrontos diretos</b><br>" + ("<br>".join(e(x) for x in h2h) if h2h else "nenhum na base (desde 2025-26)") + "</p>")
    return (f"<div class='dg'><div class='tw2'>{tab}</div><p style='margin:8px 0 0'>💰 {odds_marker(gid, A, H, start_utc)}</p>"
            f"{h2h_html}<p style='margin:8px 0 0'><b>🩺 Desfalques</b><br>{'<br>'.join(des)}</p>"
            f"<ul class='ctx'>{''.join(f'<li>{e(x)}</li>' for x in ctx_l[:3])}</ul></div>")


def h2h_games(col, home, away, abbr, n=3):
    """Últimos n confrontos diretos (todas as temporadas da base, mais recentes primeiro), do ponto de vista do visitante de hoje."""
    g = col.g
    v = g[(g.team_id == away) & (g.opp_team_id == home)].sort_values("game_date").tail(n).iloc[::-1]
    out = []
    for x in v.itertuples():
        hm, aw = (abbr[away], abbr[home]) if bool(x.home) else (abbr[home], abbr[away])
        sa, sh = (x.pts, x.al_pts) if bool(x.home) else (x.al_pts, x.pts)
        win = abbr[away] if x.margin > 0 else abbr[home]
        cur = " · esta temporada" if x.season_label == col.mx.season else ""
        out.append(f"{pd.Timestamp(x.game_date):%d/%m/%y}: {aw} {int(sh)} × {int(sa)} {hm} em {hm} — venceu {win}{cur}")
    return out


# ------------------------------------------------------------------ jogador
def AB2ID(abbr, ab):
    return next(k for k, v in abbr.items() if v == ab)


def pos_label(lab):
    return {"vs G": "armadores/alas-armadores (G)", "vs F": "alas e alas-pivôs (F)", "vs C": "pivôs (C)", "vs função": "jogadores da mesma função"}.get(lab, lab)


def why_sentences(P, m, cl, line, side, oab, hits, n):
    S, L5 = P["W"][0][1], P["W"][1][1]
    out = []
    if L5 and S:
        o = P["origin"][m]
        drv = numeric_driver(S, L5, m, o["kind"])
        out.append(f"Nas últimas 5 atuações faz {n1(L5[m])} {ML[m]} por jogo, contra {n1(S[m])} na temporada"
                   + (f", em {n1(L5['mins'], 0)} min (temporada {n1(S['mins'], 0)})" if abs(L5["mins"] - S["mins"]) >= 2 else "")
                   + (f" — {drv}" if drv else "") + ".")
    oc = P["oc"][m]
    if oc:
        ratio, rk, npg, lab = oc
        if side == "Over":
            out.append(f"{oab} é o {rk}º time que mais cede {ML[m]} a {pos_label(lab)}: {round(100 * ratio)}% do esperado ({npg} atuações).")
        else:
            out.append(f"{oab} é o {31 - rk}º time que menos cede {ML[m]} a {pos_label(lab)}: {round(100 * ratio)}% do esperado ({npg} atuações).")
    v3 = float(getattr(P["pr"], "v3_" + m))
    vm = float(getattr(P["pr"], "dec_mean_" + m))
    rel = "abaixo" if line < vm else "acima"
    out.append(f"A linha {n1(line)} fica {rel} da média V7.1 ({n1(vm)}; V3 {n1(v3)}), e ele {'passou' if side == 'Over' else 'ficou abaixo'} dela em {hits} das últimas {n} atuações.")
    return out


def numeric_driver(S, L5, m, kind):
    """Item 2 do refinamento de 01/12: a origem da mudança em números (temporada → L5), nunca frase genérica."""
    if kind == "estável":
        return ""
    def pm(w, k):
        return w[k] / w["mins"] if w.get("mins") else float("nan")
    if m == "fg3m":
        bits = [f"3PA {n1(S['fg3a'])} → {n1(L5['fg3a'])}", f"3PA por minuto {n1(pm(S, 'fg3a'), 3)} → {n1(pm(L5, 'fg3a'), 3)}",
                f"3P% {n1(100 * S['p3'], 0)}% → {n1(100 * L5['p3'], 0)}%"]
    elif m == "pts":
        bits = [f"FGA {n1(S['fga'])} → {n1(L5['fga'])}", f"FTA {n1(S['fta'])} → {n1(L5['fta'])}", f"TS% {n1(100 * S['ts'], 0)}% → {n1(100 * L5['ts'], 0)}%"]
    elif m == "reb":
        bits = [f"rebotes por 36 min {n1(S['reb36'])} → {n1(L5['reb36'])}"] + ([f"% dos rebotes do time {n1(100 * S['reb_share'], 0)}% → {n1(100 * L5['reb_share'], 0)}%"] if "reb_share" in S and "reb_share" in L5 else [])
    else:
        bits = [f"assistências por 36 min {n1(S['ast36'])} → {n1(L5['ast36'])}"] + ([f"FG% dos companheiros {n1(100 * S['mates_fg'], 0)}% → {n1(100 * L5['mates_fg'], 0)}%"] if "mates_fg" in S and "mates_fg" in L5 else [])
    if abs(L5["mins"] - S["mins"]) >= 2:
        bits.insert(0, f"minutos {n1(S['mins'], 0)} → {n1(L5['mins'], 0)}")
    return f"origem: {kind}; " + ", ".join(bits)


def low_minutes_reason(x, mpg, margins):
    """Motivo visível no box score quando jogou bem menos que o normal (< 75% da média): faltas ou placar elástico.
    Lesão durante o jogo, restrição de minutos e decisão técnica não aparecem no box score → 'motivo não identificado'."""
    if not np.isfinite(mpg) or x.mins >= 0.75 * mpg:
        return None
    pf = int(getattr(x, "pf", 0) or 0)
    mg = (margins or {}).get((str(x.game_id), int(x.team_id)))
    if pf >= 6:
        return ("6F", "excluído com 6 faltas")
    if pf >= 5:
        return ("5F", "5 faltas")
    if mg is not None and abs(mg) >= 20:
        return ("PE", f"placar elástico ({'+' if mg > 0 else ''}{int(mg)})")
    return ("?", "motivo não identificado no box score (lesão, restrição ou decisão técnica)")


def _cells(rows, m, line, side, label, mpg, margins):
    cells, notes = [], []
    for x in rows.itertuples():
        v = float(getattr(x, m))
        hit = v > line if side == "Over" else v < line
        why = low_minutes_reason(x, mpg, margins)
        cells.append(f"<span class='{'h' if hit else 'm'}'><b>{int(v)}</b><small>{e(label(x))}</small><small>{int(round(x.mins))}′"
                     + (f" <i class='lm'>{why[0]}</i>" if why else "") + "</small></span>")
        if why:
            lab = label(x)
            notes.append(f"{int(round(x.mins))}′ em {pd.Timestamp(x.game_date):%d/%m/%y}" + ("" if "/" in lab else f" vs {lab}") + f": {why[1]}")
    note = ("<div class='mu' style='font-size:12px'>Jogou menos que o normal — " + e("; ".join(notes)) + ".</div>") if notes else ""
    return "<div class='seq'>" + "".join(cells) + "</div>" + note


def seq_html(mx, P, m, line, side, abbr, margins=None):
    import matchup_detail as D_
    app = D_.appearances(mx, P["pid"], mx.season, P["tid"]).tail(10)
    mpg = float(P["W"][0][1]["mins"]) if P.get("W") and P["W"][0][1] else np.nan
    return _cells(app, m, line, side, lambda x: abbr.get(int(x.opp_team_id), "?"), mpg, margins)


def h2h_player_html(mx, P, m, line, side, oab, oid, n=3, margins=None):
    """Últimas n atuações do jogador contra o adversário de hoje (todas as temporadas da base)."""
    v = mx.q[(mx.q.player_id == P["pid"]) & (mx.q.opp_team_id == oid) & (mx.q.mins > 0)].sort_values("game_date").tail(n)
    if v.empty:
        return f"<div class='mu' style='font-size:13px'>Contra {e(oab)}: nenhum jogo na base (desde 2025-26).</div>"
    mpg = float(P["W"][0][1]["mins"]) if P.get("W") and P["W"][0][1] else np.nan
    return (f"<div class='mu' style='font-size:13px'>Contra {e(oab)} — últimos {len(v)} jogos (* = esta temporada)</div>"
            + _cells(v, m, line, side, lambda x: pd.Timestamp(x.game_date).strftime("%m/%y") + ("*" if x.season_label == mx.season else ""), mpg, margins))


def book_marker(gid, P, m, side, line, start_utc):
    meta = json.dumps(dict(gid=str(gid), player=P["name"], metric=m, side=side, line=float(line), start=pd.Timestamp(start_utc).isoformat()))
    return f"<!--BDH:BOOK {meta}--><span class='mu'>casa: sem cotação coletada</span><!--/BDH:BOOK-->"


def pick_card(mx, P, m, cl, sl, oab, gid, start_utc, abbr, details_html, badge, margins=None):
    best = sl["rungs"][0]
    side, line = sl["side"], best["line"]
    pr = P["pr"]
    alts = [x for x in sl["rungs"][1:]]
    alt_txt = ("<div class='mu' style='font-size:13px'>Outras linhas: " + " · ".join(f"{n1(x['line'])} ({round(100 * x['chance'])}%, odd {dec(x['odd'])})" for x in alts) + "</div>") if alts else ""
    why = why_sentences(P, m, cl, line, side, oab, best["hits"], best["n"])
    risk = (f"<div class='warn' style='margin-top:6px'>⚠️ {e(cl['risks'][0][0])}: {e(cl['risks'][0][1])}</div>" if cl["risks"] else "")
    star = "⭐ " if cl["klass"] == "Convergência forte" else ""
    return (f"<div class='pick{' under' if side == 'Under' else ''}'><div class='top'><div>"
            f"<div><b>{star}{e(P['name'])}</b> {badge(P['team'])} <span class='mu'>vs {e(oab)}{' · ' + e(P['pos']) if P.get('pos') else ''}</span></div>"
            f"<div class='ln'>{'Mais de' if side == 'Over' else 'Menos de'} {n1(line)} {ML[m]}</div>"
            f"<div class='od'>Odd teórica <b>{dec(best['odd'])}</b> <span class='mu'>(probabilidade experimental {round(100 * best['chance'])}%)</span> · "
            f"{book_marker(gid, P, m, side, line, start_utc)}</div>{alt_txt}</div>"
            f"<div class='pj'><span class='mu'>Projeção V3</span><b>{n1(getattr(pr, 'v3_' + m))}</b><span class='mu'>mediana V7.1 {n1(getattr(pr, 'dec_med_' + m), 0)}</span><br><span class='mu'>em ~{n1(getattr(pr, 'v3_min', None), 0)} min</span></div></div>"
            f"<div class='mu' style='margin-top:6px;font-size:13px'>Últimas 10 atuações (mais antiga → mais recente; verde = bateu a linha; embaixo, adversário e minutos)</div>"
            f"{seq_html(mx, P, m, line, side, abbr, margins)}{h2h_player_html(mx, P, m, line, side, oab, AB2ID(abbr, oab), margins=margins)}"
            f"<ul class='why'>{''.join(f'<li>{e(x)}</li>' for x in why)}</ul>{risk}"
            f"<details><summary>Ver detalhes</summary>{details_html}</details></div>")


# ------------------------------------------------------------------ odds (preenchidas depois da busca)
def _amer(s):
    try:
        a = float(str(s).replace("+", ""))
    except (TypeError, ValueError):
        return None
    return None if a == 0 else round(1 + (a / 100 if a > 0 else 100 / -a), 2)


def _match_event(events, A, H, start):
    for ev in events:
        st = (ev.get("status") or {}).get("startsAt")
        if st and abs((pd.Timestamp(st) - pd.Timestamp(start)).total_seconds()) > 45 * 60:
            continue
        t = ev.get("teams") or {}
        hs, as_ = ((t.get("home") or {}).get("names") or {}).get("short"), ((t.get("away") or {}).get("names") or {}).get("short")
        if hs in (H, ALIAS.get(H)) and as_ in (A, ALIAS.get(A)):
            return ev
    return None


def game_odds_html(ev, A, H, fetched_at):
    o = ev.get("odds") or {}
    g = lambda k: o.get(k) or {}
    mla, mlh = _amer(g("points-away-game-ml-away").get("bookOdds")), _amer(g("points-home-game-ml-home").get("bookOdds"))
    sph = g("points-home-game-sp-home")
    tot = g("points-all-game-ou-over")
    when = pd.Timestamp(fetched_at).tz_convert(SP)
    parts = []
    if mla and mlh:
        parts.append(f"Vencedor: {A} {dec(mla)} · {H} {dec(mlh)}")
    if sph.get("bookSpread"):
        parts.append(f"Handicap: {H} {str(sph['bookSpread']).replace('.', ',')}")
    if tot.get("bookOverUnder"):
        parts.append(f"Total de pontos: {str(tot['bookOverUnder']).replace('.', ',')}")
    if not parts:
        return None
    return (f"<b>Odds do jogo</b> (consenso das casas, SportsGameOdds, {when:%Hh%M}): " + " · ".join(e(x) for x in parts)
            + " <span class='mu'>— só informação; não entra no modelo.</span>")


def book_html(events, meta, fetched_at):
    import odds_compare as OC
    ev, sgo_pid = OC.find_player(events, meta["start"], meta["player"])
    if ev is None:
        return None
    od = (ev.get("odds") or {}).get(f"{OC.STAT[meta['metric']]}-{sgo_pid}-game-ou-{meta['side'].lower()}")
    if not od:
        return None
    same, other = [], []
    for bk, b in (od.get("byBookmaker") or {}).items():
        if b.get("available") is False:
            continue
        try:
            L = float(b.get("overUnder"))
        except (TypeError, ValueError):
            continue
        d = _amer(b.get("odds"))
        if d is None:
            continue
        (same if abs(L - meta["line"]) < 1e-9 else other).append((d, BOOK.get(bk, bk), L))
    when = pd.Timestamp(fetched_at).tz_convert(SP)
    if same:
        d, bk, _ = max(same)
        return f"casa: <b>{dec(d)}</b> ({e(bk)}, mesma linha, {when:%Hh%M})"
    if other:
        L = od.get("bookOverUnder")
        d = _amer(od.get("bookOdds"))
        if L and d:
            return f"casa: linha {e(str(L).replace('.', ','))} a {dec(d)} (consenso, {when:%Hh%M})"
    return None


def fill_odds(page, raw):
    events = raw.get("data") or []
    fetched_at = raw.get("fetched_at_utc")

    def rep_g(mt):
        meta = json.loads(mt.group(1))
        ev = _match_event(events, meta["A"], meta["H"], meta["start"])
        h = game_odds_html(ev, meta["A"], meta["H"], fetched_at) if ev else None
        return f"<!--BDH:GODDS {mt.group(1)}-->{h if h else mt.group(2)}<!--/BDH:GODDS-->"

    def rep_b(mt):
        meta = json.loads(mt.group(1))
        h = book_html(events, meta, fetched_at)
        return f"<!--BDH:BOOK {mt.group(1)}-->{h if h else mt.group(2)}<!--/BDH:BOOK-->"

    page = re.sub(r"<!--BDH:GODDS (\{.*?\})-->(.*?)<!--/BDH:GODDS-->", rep_g, page, flags=re.S)
    return re.sub(r"<!--BDH:BOOK (\{.*?\})-->(.*?)<!--/BDH:BOOK-->", rep_b, page, flags=re.S)


def latest_raw(out, date):
    raws = sorted(Path(out).glob(f"BDH_{date}_*_ODDS_RAW_*.json"), key=lambda p: p.stem.rsplit("_", 1)[-1])
    for p in reversed(raws):
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if d.get("data"):
            return d
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fill-odds", action="store_true")
    ap.add_argument("--out", required=True, help="pasta dos relatórios do dia")
    ap.add_argument("--max-age-min", type=float, default=30, help="só mexe na página gerada nesta execução (nunca em relatório antigo)")
    z = ap.parse_args()
    out = Path(z.out)
    pages = sorted(out.glob("BDH_*_CONFRONTO_*.html"), key=lambda p: p.stem.rsplit("_", 1)[-1])
    if not pages:
        print(json.dumps(dict(odds_fill="sem página")))
        return
    page = pages[-1]
    stamp = pd.Timestamp(page.stem.rsplit("_", 1)[-1])
    stamp = stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp
    if pd.Timestamp.now(tz="UTC") - stamp > pd.Timedelta(minutes=z.max_age_min):
        print(json.dumps(dict(odds_fill="página mais recente não é desta execução; nada alterado", page=page.name)))
        return
    date = page.name.split("_")[1]
    raw = latest_raw(out, date)
    if raw is None:
        print(json.dumps(dict(odds_fill="sem odds coletadas hoje", page=page.name)))
        return
    page.write_text(fill_odds(page.read_text(encoding="utf-8"), raw), encoding="utf-8")
    print(json.dumps(dict(odds_fill="ok", page=page.name, fetched_at=raw.get("fetched_at_utc"))))


if __name__ == "__main__":
    main()


# ------------------------------------------------------------------ busca: todos os jogadores da rodada (pedido do Eduardo, 30/11 21h19)
SEARCH_CSS = """
#busca input{width:100%;font-size:16px;padding:10px 12px;border:1px solid var(--ln);border-radius:10px;background:var(--card);color:var(--tx)}
#busca .pl{border:1px solid var(--ln);border-radius:10px;background:var(--card);padding:10px;margin:8px 0}
#busca .pl h4{margin:0 0 4px;font-size:15px}#busca table{width:100%;border-collapse:collapse;font-size:13px;margin-top:6px}
#busca td,#busca th{padding:3px 4px;border-bottom:1px solid var(--ln);text-align:center}#busca td:first-child,#busca th:first-child{text-align:left}
#busca .lad{display:flex;flex-wrap:wrap;gap:4px;margin:4px 0 8px}#busca .lad span{border:1px solid var(--ln);border-radius:6px;padding:2px 5px;font-size:12px}
"""


def search_data(proj, dist, nm, abbr, fx, sp=SP):
    """Projeções de TODOS os jogadores-alvo da rodada + linhas com a probabilidade do método congelado (quando conferida)."""
    tips = {str(g.game_id): (f"{abbr[int(g.away_team_id)]} @ {abbr[int(g.home_team_id)]}", pd.Timestamp(g.start_utc).tz_convert(sp).strftime("%Hh%M"))
            for g in fx.itertuples()}
    out = []
    for r in proj.itertuples():
        gid = str(r.game_id)
        if gid not in tips:
            continue
        mets = {}
        for m in ("pts", "reb", "ast", "fg3m"):
            d = dist.get((gid, int(r.player_id), m))
            med = float(getattr(r, "dec_med_" + m))
            lad = []
            if d:
                for L, po in zip(d["lines"], d["p_over"]):
                    if abs(L - med) <= (4.5 if m == "pts" else 2.5):
                        lad.append([L, round(po, 3)])
            mets[m] = dict(v3=round(float(getattr(r, "v3_" + m)), 1), med=round(med, 1), p10=round(float(getattr(r, "p10_" + m))), p90=round(float(getattr(r, "p90_" + m))),
                           method=(d or {}).get("method"), lad=lad)
        st = str(r.status).lower() if isinstance(r.status, str) else "unverified"
        out.append(dict(n=nm(int(r.player_id)), t=abbr.get(int(r.team_id), "?"), o=abbr.get(int(r.opp_team_id), "?"), g=tips[gid][0], h=tips[gid][1],
                        st={"out": "fora", "doubtful": "duvidoso", "questionable": "questionável", "probable": "provável"}.get(st, ""),
                        mn=round(float(r.v3_min), 0), m=mets))
    out.sort(key=lambda x: x["n"])
    return out


def search_tab(data):
    js_data = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return ("<section class='tab' id='busca'>"
            "<p class='mu'>Todos os jogadores com projeção na rodada. Digite parte do nome (ou o time). As linhas mostram a probabilidade experimental "
            "do modelo (método congelado do V7.1) e a odd teórica (1 ÷ probabilidade) para Mais e Menos. Não é seleção: só jogadores com convergência viram cartão no Resumo.</p>"
            "<input id='q' type='search' placeholder='Buscar jogador ou time (ex.: Reid, CHA)' autocomplete='off'>"
            "<div id='res'><p class='mu'>Comece a digitar.</p></div>"
            f"<script>(function(){{var D={js_data};var L={{pts:'Pontos',reb:'Rebotes',ast:'Assistências',fg3m:'Cestas de 3'}};"
            "function f(x){return String(x).replace('.',',')}"
            "function odd(p){return p>0?f((Math.ceil(100/p)/100).toFixed(2)):'—'}"
            "function norm(s){return s.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase()}"
            "function card(p){var h='<div class=\"pl\"><h4>'+p.n+' <span class=\"mu\">'+p.t+' vs '+p.o+' · '+p.g+' '+p.h+(p.st?' · <b>'+p.st+'</b>':'')+' · ~'+p.mn+' min</span></h4>';"
            "h+='<table><tr><th></th><th>Projeção</th><th>Mediana</th><th>Intervalo provável<br><span class=\"mu\">8 em 10 jogos</span></th></tr>';"
            "for(var k in L){var m=p.m[k];h+='<tr><td>'+L[k]+'</td><td><b>'+f(m.v3)+'</b></td><td>'+f(m.med)+'</td><td>'+f(m.p10)+'–'+f(m.p90)+'</td></tr>'}h+='</table><p class=\"mu\" style=\"font-size:12px;margin:4px 0\">Intervalo provável: onde o modelo espera o número em 8 de cada 10 jogos (10% de chance abaixo, 10% acima). Considera minutos e papel do jogador no time; a defesa do adversário aparece à parte, no cartão.</p>';"
            "for(var k in L){var m=p.m[k];if(!m.lad.length)continue;h+='<div class=\"mu\" style=\"margin-top:6px\">'+L[k]+' — linhas ('+(m.method=='empirica_por_faixa'?'empírica':'binomial negativa')+')</div><div class=\"lad\">';"
            "m.lad.forEach(function(r){var po=r[1],pu=1-po;h+='<span><b>'+f(r[0])+'</b> Mais '+Math.round(100*po)+'% ('+odd(po)+') · Menos '+Math.round(100*pu)+'% ('+odd(pu)+')</span>'});h+='</div>'}"
            "return h+'</div>'}"
            "var q=document.getElementById('q'),res=document.getElementById('res');"
            "q.oninput=function(){var s=norm(q.value.trim());if(s.length<2){res.innerHTML='<p class=\"mu\">Digite pelo menos 2 letras.</p>';return}"
            "var r=D.filter(function(p){return norm(p.n).indexOf(s)>=0||norm(p.t)==s||norm(p.g).indexOf(s)>=0}).slice(0,25);"
            "res.innerHTML=r.length?r.map(card).join(''):'<p class=\"mu\">Nenhum jogador encontrado.</p>'}})();</script></section>")
