"""BDH — página da rodada no formato padrão (abas por jogo, cartões por jogador, linha de evidências, risco, notícias).

Mostra as projeções JÁ REGISTRADAS do motor congelado (V3 + mediana V7.1) e a inteligência descritiva de ops/matchup.py.
Nada aqui usa linhas ou odds de casas, nem altera projeções, registros ou o pré-registro.
Destaques = convergências (volume do próprio jogador + adversário na mesma direção, sem risco contrário), nunca apostas.

Uso: python ops/matchup_report.py --players P --teams T --rec-dir <registro prospectivo> --out <pasta> [--rosters espn.csv]
"""
import argparse
import ast
import html
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import matchup as M  # noqa: E402

SP = ZoneInfo("America/Sao_Paulo")
ABBR = dict(zip(range(1610612737, 1610612767),
                "ATL BOS CLE NOP CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHX POR SAC SAS OKC TOR UTA MEM WAS DET CHA".split()))
COLOR = dict(ATL="#E03A3E", BOS="#007A33", BKN="#000000", CHA="#1D1160", CHI="#CE1141", CLE="#860038", DAL="#00538C", DEN="#0E2240", DET="#C8102E",
             GSW="#1D428A", HOU="#CE1141", IND="#002D62", LAC="#C8102E", LAL="#552583", MEM="#5D76A9", MIA="#98002E", MIL="#00471B", MIN="#0C2340",
             NOP="#0C2340", NYK="#006BB6", OKC="#007AC1", ORL="#0077C0", PHI="#006BB6", PHX="#1D1160", POR="#E03A3E", SAC="#5A2D81", SAS="#000000",
             TOR="#CE1141", UTA="#002B5C", WAS="#002B5C")
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
STATUS_PT = dict(out="fora", doubtful="duvidoso", questionable="questionável", probable="provável", available="disponível")


def e(x):
    return html.escape("" if x is None else str(x))


def n1(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    return "—" if not np.isfinite(x) else f"{x:.{d}f}".replace(".", ",")


def badge(ab):
    return f"<span class='b' style='background:{COLOR.get(ab, '#444')}'>{e(ab)}</span>"


def arrows(rank):
    """Defesa contra o grupo do jogador: ▲▲ cede muito (1º–5º que mais cede) … ▼▼ segura muito (26º–30º)."""
    if rank is None:
        return "?"
    return "▲▲" if rank <= 5 else "▲" if rank <= 10 else "●" if rank <= 20 else "▼" if rank <= 25 else "▼▼"


CSS = """
:root{--bg:#f6f7f9;--card:#fff;--tx:#1b1f24;--mu:#5d6673;--ln:#e2e5ea;--ac:#1f5fbf;--ok:#1a7f37;--bad:#c62828;--warn:#9a6700;--wbg:#fff4d6;--blue:#e8f0fc}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#111418;--card:#1a1e24;--tx:#e8eaed;--mu:#9aa3ae;--ln:#2c323a;--ac:#6ea8ff;--ok:#4cc26b;--bad:#ff6b6b;--warn:#e3b341;--wbg:#3a2f12;--blue:#18263b}}
:root[data-theme="dark"]{--bg:#111418;--card:#1a1e24;--tx:#e8eaed;--mu:#9aa3ae;--ln:#2c323a;--ac:#6ea8ff;--ok:#4cc26b;--bad:#ff6b6b;--warn:#e3b341;--wbg:#3a2f12;--blue:#18263b}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;overflow-x:clip}
.wrap{max-width:860px;margin:0 auto;padding:12px max(16px,env(safe-area-inset-right,0px)) 40px max(16px,env(safe-area-inset-left,0px))}
h1{font-size:20px;margin:6px 0 2px}h2{font-size:16px;margin:18px 0 8px}h3{font-size:14px;margin:14px 0 6px}
.mu{color:var(--mu);font-size:12.5px}
details{background:var(--card);border:1px solid var(--ln);border-radius:8px;padding:8px 10px;margin:8px 0}summary{cursor:pointer;font-weight:600}
.tabs{position:sticky;top:0;z-index:5;background:var(--bg);display:flex;gap:6px;overflow-x:auto;padding:8px 0;border-bottom:1px solid var(--ln);-webkit-overflow-scrolling:touch}
.tabs button{flex:0 0 auto;border:1px solid var(--ln);background:var(--card);color:var(--tx);border-radius:16px;padding:5px 11px;font-size:12.5px;cursor:pointer;white-space:nowrap}
.tabs button.on{background:var(--ac);color:#fff;border-color:var(--ac)}
.tab{display:none}.tab.on{display:block}
.band{background:var(--blue);border-radius:8px;padding:8px 10px;margin:10px 0;font-size:13px}
.card{background:var(--card);border:1px solid var(--ln);border-radius:10px;padding:10px 12px;margin:8px 0}
.row{display:flex;justify-content:space-between;gap:10px;align-items:flex-start}
.nm{font-weight:700}.big{font-size:22px;font-weight:700;color:var(--ac);white-space:nowrap}
.grey{color:var(--mu);font-size:12.5px;margin-top:4px}
.warn{background:var(--wbg);color:var(--warn);border-radius:6px;padding:4px 8px;font-size:12.5px;margin-top:6px}
.gh{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:16px 0 4px;font-weight:700}
.b{display:inline-block;min-width:38px;text-align:center;border-radius:5px;padding:2px 5px;font-size:11.5px;font-weight:800;color:#fff}
.tag{display:inline-block;font-size:11px;border:1px solid var(--ln);border-radius:10px;padding:0 6px;margin-left:4px;color:var(--mu);white-space:nowrap}
.g{color:var(--ok);font-weight:700}.r{color:var(--bad);font-weight:700}
.kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.kpi{background:var(--card);border:1px solid var(--ln);border-radius:8px;padding:8px;text-align:center}.kpi b{display:block;font-size:18px}
.tw{overflow-x:auto;border:1px solid var(--ln);border-radius:8px;background:var(--card)}
table{border-collapse:collapse;width:100%;font-size:12.5px}th,td{padding:6px 8px;border-bottom:1px solid var(--ln);text-align:left;vertical-align:top}
td.n,th.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
ul{padding-left:18px;margin:6px 0}li{margin:3px 0}
footer{margin-top:28px;font-size:11.5px;color:var(--mu);word-break:break-word}
"""


def load_names():
    import requests
    try:
        r = requests.get("https://raw.githubusercontent.com/swar/nba_api/master/src/nba_api/stats/library/data.py", timeout=30)
        r.raise_for_status()
        for node in ast.parse(r.text).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "players" for t in node.targets):
                return {int(x[0]): f"{x[2]} {x[1]}" for x in ast.literal_eval(node.value)}
    except Exception as ex:  # noqa: BLE001
        print("::warning::registro de nomes indisponível:", repr(ex))
    return {}


# ------------------------------------------------------------------ contexto por jogo
def team_context(mx, tid, date):
    cur = mx.g[(mx.g.season_label == mx.season) & (mx.g.team_id == tid)]
    if cur.empty:
        return dict(net=np.nan, b2b=False)
    net = 100 * cur.pts.sum() / cur.tposs.sum() - 100 * cur.al_pts.sum() / cur.al_tposs.sum()
    return dict(net=net, b2b=(pd.Timestamp(date) - cur.game_date.max()).days == 1)


def opp_cell(mx, oid, pos, role, m):
    """(razão, ranking 1=mais cede, atuações, rótulo do grupo) do adversário contra a posição (preferida) ou função do jogador."""
    if pos and len(mx.conc_pos):
        v = mx.conc_pos[(mx.conc_pos.defense == oid) & (mx.conc_pos.grp == pos)]
        if len(v) and v.iloc[0].n_pg >= 20:
            r = v.iloc[0]
            return float(r[f"ratio_{m}"]), int(r[f"rank_{m}"]), int(r.n_pg), f"vs {pos}"
    if role and len(mx.conc_role):
        v = mx.conc_role[(mx.conc_role.defense == oid) & (mx.conc_role.grp == role)]
        if len(v) and v.iloc[0].n_pg >= 12:
            r = v.iloc[0]
            return float(r[f"ratio_{m}"]), int(r[f"rank_{m}"]), int(r.n_pg), "vs função"
    return None


def evaluate(mx, r, pr, m, oid, ctx_t, ctx_o, status):
    """Dimensões independentes (spec §17): disponibilidade, volume, eficiência, adversário, histórico comparável, contexto.
    Minutos/tentativas/produção contam como UMA dimensão (volume). Retorna leitura + evidências + riscos."""
    f = M._driver(r["fs"], r["f5"], m)
    base = r["fs"][m]
    vol = 0
    MIN_ABS = dict(pts=2.0, reb=1.0, ast=1.0, fg3m=0.5)
    if f and f["delta"] is not None and base > 0:
        rel = f["delta"] / base
        big = abs(rel) >= 0.15 and abs(f["delta"]) >= MIN_ABS[m]
        if f["driver"] in ("min", "vol") and big and rel > 0:
            vol = 1
        elif f["driver"] in ("min", "vol") and big and rel < 0:
            vol = -1
    eff_driven = bool(f and f["driver"] == "efic")
    oc = opp_cell(mx, oid, r["pos"], r["role"], m)
    adv = 0
    if oc:
        if oc[1] <= 8 and oc[0] >= 1.06:
            adv = 1
        elif oc[1] >= 23 and oc[0] <= 0.94:
            adv = -1
    risks = []
    if status in ("doubtful", "questionable"):
        risks.append(f"Status {STATUS_PT[status]} no boletim oficial: pode não jogar.")
    if eff_driven and f["delta"] > 0:
        risks.append("Alta recente puxada por aproveitamento, não por volume: tende a regredir.")
    gap = (ctx_t["net"] - ctx_o["net"])
    if np.isfinite(gap) and abs(gap) >= 8 and r["fs"]["mins"] >= 28:
        risks.append(f"Diferença de saldo de {n1(abs(gap))}/100 entre os times: risco de placar elástico e menos minutos no fim.")
    if ctx_t["b2b"]:
        risks.append("Segunda noite seguida (back-to-back).")
    v3 = float(getattr(pr, "v3_" + m))
    if vol > 0 and adv > 0 and not eff_driven and status not in ("doubtful", "questionable"):
        verdict = "alta"
    elif vol < 0 and adv < 0:
        verdict = "baixa"
    elif vol != 0 and adv != 0 and vol != adv:
        verdict = "conflito"
    else:
        verdict = None
    return dict(m=m, verdict=verdict, vol=vol, adv=adv, form=f, oc=oc, risks=risks, v3=v3,
                med=float(getattr(pr, "dec_med_" + m)), p10=float(getattr(pr, "p10_" + m)), p90=float(getattr(pr, "p90_" + m)),
                mean=float(getattr(pr, "dec_mean_" + m)))


# ------------------------------------------------------------------ linha a buscar (SAÍDA do modelo; nenhuma linha/odd de casa entra no motor)
def _nb_cdf(mu, r, kmax):
    from math import lgamma, log, exp
    k = np.arange(kmax + 1)
    if r is None:   # Poisson
        lp = k * np.log(mu) - mu - np.array([lgamma(x + 1) for x in k])
    else:
        lp = np.array([lgamma(x + r) - lgamma(r) - lgamma(x + 1) for x in k]) + r * log(r / (r + mu)) + k * log(mu / (r + mu))
    return np.cumsum(np.exp(lp))


def model_cdf(mean, p10, p90):
    """Distribuição de contagem (binomial negativa) com a média do V7.1 e dispersão ajustada para reproduzir o intervalo 10–90% registrado.
    Só transforma a saída já registrada em chances; não altera nada do motor."""
    if not (np.isfinite(mean) and mean > 0):
        return None
    kmax = int(max(p90 * 3, mean * 4, 10)) + 5
    best, cdf_best = None, None
    for r in [None] + list(np.logspace(-0.3, 3, 50)):
        c = _nb_cdf(mean, r, kmax)
        mid = lambda k: (c[int(k) - 1] if k >= 1 else 0) / 2 + c[min(int(k), kmax)] / 2
        err = abs(mid(p10) - 0.10) + abs(mid(p90) - 0.90)
        if best is None or err < best:
            best, cdf_best = err, c
    return cdf_best


MIN_ODD = 1.40   # pedido do Eduardo (30/11): linhas cuja odd mínima fica abaixo de 1.40 são descartadas


def search_line(ev, l10, lo=0.55, hi=0.85):
    """Escada de linhas a buscar no lado da leitura (alta → Over, baixa → Under): até 3 linhas x,5 com chance do modelo entre 55% e 85%,
    cada uma com a odd mínima = 1 ÷ chance (só odds mínimas ≥ 1.40). Serve para comparar com a linha que a casa oferecer; nada disso entra no motor."""
    c = model_cdf(ev["mean"], ev["p10"], ev["p90"])
    if c is None or ev["verdict"] not in ("alta", "baixa"):
        return None
    side = "Over" if ev["verdict"] == "alta" else "Under"
    rungs = []
    for k in range(len(c) - 1):
        L = k + 0.5
        ch = 1 - c[k] if side == "Over" else c[k]
        if lo <= ch <= hi and np.ceil(100 / ch) / 100 >= MIN_ODD:
            hits = sum(1 for v in l10 if (v > L if side == "Over" else v < L))
            rungs.append(dict(line=L, chance=float(ch), odd=float(np.ceil(100 / ch) / 100), hits=hits, n=len(l10)))
    if not rungs:
        return None
    if len(rungs) > 3:
        idx = np.unique(np.round(np.linspace(0, len(rungs) - 1, 3)).astype(int))
        rungs = [rungs[i] for i in idx]
    rungs.sort(key=lambda x: -x["chance"])
    return dict(side=side, rungs=rungs)


def evidence_line(mx, r, ev, opp_ab, sim, sens):
    m = ev["m"]
    cur = mx.q[(mx.q.player_id == r["pid"]) & (mx.q.season_label == mx.season)].sort_values("game_date")
    l10 = ",".join(str(int(x)) for x in cur[m].tail(10)[::-1])
    f = ev["form"]
    mins = f"min {n1(r['fs']['mins'])} → {n1(r['f5']['mins'])} " + ("↑" if r["f5"]["mins"] - r["fs"]["mins"] >= 2 else "↓" if r["f5"]["mins"] - r["fs"]["mins"] <= -2 else "estável")
    parts = [f"L10 ({l10})", f"L5 {n1(r['f5'][m])} · temp. {n1(r['fs'][m])}", mins]
    if f and f["driver"]:
        parts.append({"min": "variação por minutos", "vol": "variação por volume", "efic": "variação por aproveitamento"}[f["driver"]])
    if ev["oc"]:
        ratio, rk, npg, lab = ev["oc"]
        parts.append(f"{opp_ab} {arrows(rk)} ({rk}º que mais cede {lab}, {round(100 * ratio)}%)")
    if sim and sim["n"] >= 4 and np.isfinite(sim["ratio"]):
        parts.append(f"defesas parecidas {round(100 * sim['ratio'])}% ({sim['n']} j)")
    if sens.get("label") in ("varia mais que o típico", "mantém o nível contra defesas fortes"):
        parts.append("varia com a defesa" if sens["label"].startswith("varia") else "sobrepõe a defesa")
    parts.append(f"proj. V3 {n1(ev['v3'])} · V7.1 med. {n1(ev['med'], 0)} [{n1(ev['p10'], 0)}–{n1(ev['p90'], 0)}]")
    return " · ".join(parts)


def reading(ev, name_m):
    f = ev["form"]
    if ev["verdict"] == "alta":
        return f"{name_m.capitalize()}: tendência de alta — mais {'minutos' if f['driver'] == 'min' else 'volume'} e adversário que cede"
    if ev["verdict"] == "baixa":
        return f"{name_m.capitalize()}: tendência de baixa — menos {'minutos' if f['driver'] == 'min' else 'volume'} e adversário que segura"
    if ev["verdict"] == "conflito":
        return f"{name_m.capitalize()}: sinais em conflito — {'volume sobe' if ev['vol'] > 0 else 'volume cai'}, mas o adversário {'segura' if ev['adv'] < 0 else 'cede'}"
    return f"{name_m.capitalize()}: sem conclusão robusta"


def card(r, ev, opp_ab, line, star=False, sl=None):
    tags = f"<span class='tag'>{e(r['team'])}</span><span class='tag'>{e(r['role'])}{' · ' + e(r['pos']) if r['pos'] else ''}</span>"
    big = f"<span class='big'>{n1(ev['v3'])}</span><br><span class='mu'>V3</span><br><span class='mu' style='white-space:nowrap'>V7.1 {n1(ev['med'], 0)}</span>"
    cls = "g" if ev["verdict"] == "alta" else "r" if ev["verdict"] == "baixa" else ""
    w = "".join(f"<div class='warn'>⚠️ {e(x)}</div>" for x in ev["risks"][:2])
    buy = ""
    if sl:
        buy = (f"<br><b>🔎 Buscar {sl['side']} {ML[ev['m']]}:</b> "
               + " · ".join(f"<b>{n1(x['line'])}</b> a partir de <b>{x['odd']:.2f}</b> <span class='mu'>({round(100 * x['chance'])}%, L10 {x['hits']}/{x['n']})</span>" for x in sl["rungs"]))
    return (f"<div class='card'><div class='row'><div><span class='nm'>{'⭐ ' if star else ''}{e(r['name'])}</span> {tags}<br><span class='{cls}'>{e(reading(ev, ML[ev['m']]))}</span>{buy}</div>"
            f"<div style='text-align:right;flex:0 0 auto'>{big}</div></div><div class='grey'>{e(line)}</div>{w}</div>")


def news(mx, status, tid_home, tid_away, scen, names):
    """Desfalques do boletim oficial válido, com o efeito estimado pelos cenários condicionais do motor (quando existem)."""
    out = []
    if status is None or status.empty:
        return ["Boletim oficial indisponível nesta execução: disponibilidade não verificada."]
    cur = mx.q[mx.q.season_label == mx.season]
    mpg = cur.groupby("player_id").mins.mean()
    for tid in (tid_away, tid_home):
        s = status[(status.team_id == tid) & status.status.str.lower().isin(["out", "doubtful", "questionable"])].copy()
        if s.empty:
            out.append(f"{ABBR[tid]}: nenhum desfalque relevante no boletim.")
            continue
        s["player_id"] = pd.to_numeric(s.player_id, errors="coerce")
        s["mpg"] = s.player_id.map(mpg).fillna(0)
        s = s.sort_values("mpg", ascending=False)
        rel = s[s.mpg >= 12]
        minor = s[s.mpg < 12]
        txt = []
        for x in rel.itertuples():
            nm = (names.get(int(x.player_id)) if pd.notna(x.player_id) else None) or str(x.player)
            eff = ""
            if scen is not None and len(scen) and str(x.status).lower() != "out" and pd.notna(x.player_id):
                g = scen[scen.jogador_em_duvida == int(x.player_id)]
                j, f_ = g[g.hipotese == "joga"].set_index("player_id"), g[g.hipotese == "fora"].set_index("player_id")
                idx = j.index.intersection(f_.index)
                dm = (f_.loc[idx, "cond_min"] - j.loc[idx, "cond_min"]).sort_values(ascending=False)
                dm = dm[dm >= 1.0].head(3)
                if len(dm):
                    eff = " → se sair, mais minutos para " + ", ".join(f"{names.get(int(i), i)} (+{n1(v)})" for i, v in dm.items())
            txt.append(f"{nm} {STATUS_PT.get(str(x.status).lower(), x.status)} ({n1(x.mpg)} min/jogo){eff}")
        if len(minor):
            txt.append(f"+{len(minor)} de rotação curta fora/em dúvida")
        out.append(f"{ABBR[tid]}: " + "; ".join(txt) + ".")
    return out


# ------------------------------------------------------------------ combinados
def _leg_txt(x):
    return f"{x['player']} ({x['team']}) {x['side']} {n1(x['line'])} {ML[x['metric']]}"


def build_combos(legs):
    """Múltiplas de jogos DIFERENTES: chance = produto (jogos tratados como independentes), odd mínima = 1 ÷ produto.
    Mesmo jogo: só jogadores diferentes e uma perna por jogador; resultados correlacionados e o registro não guarda
    simulações conjuntas do V7.1, então a chance conjunta fica 'não estimada' (sem odd mínima)."""
    best = [x for x in legs if x["best"]]
    # melhor perna por jogo (maior chance), um jogador por perna
    per_game = {}
    for x in sorted(best, key=lambda x: -x["chance"]):
        per_game.setdefault(x["game_id"], x)
    pool = sorted(per_game.values(), key=lambda x: -x["chance"])
    combos = []
    for size, nome in ((2, "Dupla"), (3, "Tripla")):
        if len(pool) >= size:
            L = pool[:size]
            ch = float(np.prod([x["chance"] for x in L]))
            combos.append(dict(kind="multi", name=f"{nome} de jogos diferentes", legs=L, chance=ch, odd_min=float(np.ceil(100 / ch) / 100), joint="produto (jogos independentes)"))
    if len(pool) >= 4:
        L = pool[2:4]
        ch = float(np.prod([x["chance"] for x in L]))
        combos.append(dict(kind="multi", name="Dupla alternativa", legs=L, chance=ch, odd_min=float(np.ceil(100 / ch) / 100), joint="produto (jogos independentes)"))
    for gid in sorted({x["game_id"] for x in best}):
        gl, seen = [], set()
        for x in sorted([y for y in best if y["game_id"] == gid], key=lambda y: -y["chance"]):
            if x["player_id"] not in seen:
                gl.append(x); seen.add(x["player_id"])
        if len(gl) >= 2:
            combos.append(dict(kind="same_game", name=f"Mesmo jogo · {gl[0]['game']} {gl[0]['tip']}", legs=gl[:2], chance=None, odd_min=None,
                               joint="não estimada (mesmo jogo: pernas correlacionadas; o registro não tem simulações conjuntas do V7.1)",
                               naive=float(np.prod([y["chance"] for y in gl[:2]]))))
    for i, c in enumerate(combos, 1):
        c["id"] = f"C{i}"
    out = ["<section class='tab' id='combinados'><div class='band'><b>Combinados para acompanhar</b>: montados só com as pernas 🔎 Buscar dos destaques (odd mínima ≥ 1.40), "
           "um jogador por perna. Múltipla de jogos diferentes: chance = produto das chances, odd mínima = 1 ÷ produto; só vale se a casa pagar isso ou mais. "
           "Cada erro de estimativa se multiplica na combinada: trate como acompanhamento, não como certeza. Todos ficam registrados antes do jogo para auditoria.</div>"]
    if not combos:
        out.append("<p>Pernas insuficientes hoje para montar combinados.</p>")
    for c in combos:
        right = (f"<span class='big'>{c['odd_min']:.2f}</span><br><span class='mu'>odd mínima</span><br><span class='mu'>chance {round(100 * c['chance'])}%</span>"
                 if c["chance"] is not None else "<span class='mu'>chance conjunta<br>não estimada</span>")
        warn = ("" if c["kind"] == "multi" else
                f"<div class='warn'>⚠️ Mesmo jogo: as pernas se influenciam (ritmo, placar, minutos). O produto simples ({round(100 * c['naive'])}%) é só referência, não a chance real.</div>")
        risk = "".join(f"<div class='warn'>⚠️ {e(x['player'])}: {e(x['risks'].split(' | ')[0])}</div>" for x in c["legs"] if x["risks"])
        out.append(f"<div class='card'><div class='row'><div><span class='nm'>{e(c['id'])} · {e(c['name'])}</span><ul>"
                   + "".join(f"<li>{e(_leg_txt(x))} — {x['game']} {x['tip']} · {round(100 * x['chance'])}% · mín. {x['odd_min']:.2f} · L10 {x['l10_hits']}/{x['l10_n']}</li>" for x in c["legs"])
                   + f"</ul></div><div style='text-align:right;flex:0 0 auto'>{right}</div></div>{warn}{risk}</div>")
    out.append("</section>")
    return combos, "".join(out)


def write_records(out, meta, mode, now, legs, combos):
    """Registro prospectivo das seleções e combinados (só acrescenta; separado das projeções do pré-registro V7.1).
    Auditoria posterior: comparar cada perna com o resultado real do jogo."""
    stamp = f"{now:%Y%m%dT%H%M%SZ}"
    base = dict(record_type="PROSPECTIVE_SELECTION", mode=mode, target_date=meta["target_date"], generated_at_utc=now.isoformat(),
                engine_sha=meta.get("git_sha"), projection_run_id=meta.get("run_id"), source="ops/matchup_report.py (saída do modelo; sem linhas/odds de casas)")
    if legs:
        pd.DataFrame([{**base, **x} for x in legs]).to_csv(out / f"BDH_{meta['target_date']}_{mode}_SELECOES_{stamp}.csv", index=False)
    if combos:
        rows = []
        for c in combos:
            rows.append({**base, "record_type": "PROSPECTIVE_COMBO", "combo_id": c["id"], "kind": c["kind"], "name": c["name"],
                         "chance": None if c["chance"] is None else round(c["chance"], 4), "odd_min": c["odd_min"], "joint": c["joint"],
                         "first_start_utc": min(x["start_utc"] for x in c["legs"]),
                         "legs": json.dumps([{k: x[k] for k in ("game_id", "player_id", "player", "metric", "side", "line", "chance", "odd_min")} for x in c["legs"]], ensure_ascii=False)})
        pd.DataFrame(rows).to_csv(out / f"BDH_{meta['target_date']}_{mode}_COMBINADOS_{stamp}.csv", index=False)


# ------------------------------------------------------------------ página
def build_page(mx, fx, proj, meta, now, status=None, scen=None, mode="PRELIMINAR"):
    fx = fx.sort_values("start_utc")
    tabs, sections, summary_cards, n_alta, n_baixa, fails = [], [], [], 0, 0, []
    legs = []   # seleções (pernas) para combinados e para o registro prospectivo
    for g in fx.itertuples():
        home, away = int(g.home_team_id), int(g.away_team_id)
        A, H = ABBR[away], ABBR[home]
        tip = f"{g.start_utc.tz_convert(SP):%H}h{g.start_utc.tz_convert(SP):%M}"
        tid_ = f"{A.lower()}-{H.lower()}"
        try:
            pb = M.pace_block(mx.g, mx.season, home, away)
            ctx = {home: team_context(mx, home, meta["target_date"]), away: team_context(mx, away, meta["target_date"])}
            pr = proj[proj.game_id == g.game_id].copy()
            pr["v3_min"] = pr.v3_min.astype(float)
            pr = pr.sort_values("v3_min", ascending=False)
            gh = (f"<div class='gh'>{badge(A)}@{badge(H)} {tip} <span class='mu'>ritmo {n1(pb['exp'])} ({M.pace_word(pb['exp'], pb['lg'])}) · "
                  f"saldo/100 {A} {ctx[away]['net']:+.1f}, {H} {ctx[home]['net']:+.1f}</span></div>")
            hi, almost, allp = [], [], []
            for p_ in pr.itertuples():
                st = str(p_.status).lower() if pd.notna(p_.status) else "unverified"
                if st == "out":
                    continue
                tid, oid = int(p_.team_id), (home if int(p_.team_id) == away else away)
                r = mx.player(int(p_.player_id), tid, oid)
                if not r or r["fs"]["mins"] < 15:
                    continue
                r["pid"], r["team"] = int(p_.player_id), ABBR[tid]
                evs = {m: evaluate(mx, r, p_, m, oid, ctx[tid], ctx[oid], st) for m in M.METRICS}
                fs = r["fs"]
                focus = ["pts"] + (["reb"] if fs["reb"] >= 5 else []) + (["ast"] if fs["ast"] >= 4 else []) + (["fg3m"] if fs["fg3a"] >= 4 else [])
                for m, ev in ((k, evs[k]) for k in focus):
                    line = evidence_line(mx, r, ev, ABBR[oid], r["metrics"][m]["sim"], r["metrics"][m]["sens"])
                    if ev["verdict"] in ("alta", "baixa") and r["fs"]["mins"] >= 20:
                        l10 = mx.q[(mx.q.player_id == r["pid"]) & (mx.q.season_label == mx.season)].sort_values("game_date")[m].tail(10).tolist()
                        ev["sl"] = search_line(ev, l10)
                        hi.append((r, ev, ABBR[oid], line))
                    elif ev["verdict"] == "conflito" and r["fs"]["mins"] >= 24:
                        almost.append(f"{r['name']} — {reading(ev, ML[m])}.")
                main = "pts"
                allp.append(card(r, evs[main], ABBR[oid], evidence_line(mx, r, evs[main], ABBR[oid], r["metrics"][main]["sim"], r["metrics"][main]["sens"])))
            hi.sort(key=lambda x: -x[0]["fs"]["mins"])
            for r, ev, o, ln in hi:
                if ev.get("sl"):
                    for k, x in enumerate(ev["sl"]["rungs"]):
                        legs.append(dict(game_id=g.game_id, game=f"{A}@{H}", tip=tip, start_utc=g.start_utc.isoformat(), player_id=r["pid"], player=r["name"],
                                         team=r["team"], metric=ev["m"], side=ev["sl"]["side"], line=x["line"], chance=round(x["chance"], 4), odd_min=x["odd"],
                                         l10_hits=x["hits"], l10_n=x["n"], verdict=ev["verdict"], v3=round(ev["v3"], 2), v71_med=ev["med"], best=(k == 0),
                                         risks=" | ".join(ev["risks"])))
            n_alta += sum(1 for x in hi if x[1]["verdict"] == "alta")
            n_baixa += sum(1 for x in hi if x[1]["verdict"] == "baixa")
            body = [gh, "<h3>📰 Notícias que mudam o jogo</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in news(mx, status, home, away, scen, mx.names)) + "</ul>",
                    "<h3>Destaques (convergências)</h3>"]
            if hi:
                body += [card(r, ev, o, ln, star=(i == 0), sl=ev.get("sl")) for i, (r, ev, o, ln) in enumerate(hi[:6])]
                summary_cards.append((A, H, tip, [card(r, ev, o, ln, star=(i == 0), sl=ev.get("sl")) for i, (r, ev, o, ln) in enumerate(hi[:2])]))
            else:
                body.append("<p>Nenhuma convergência robusta neste jogo: projeções perto das médias.</p>")
            body.append("<details><summary>Quase entraram (e por quê)</summary><ul>" + ("".join(f"<li>{e(x)}</li>" for x in almost[:8]) or "<li>Nenhum conflito relevante entre titulares.</li>")
                        + "".join(f"<li>{e(r['name'])} {e(ML[ev['m']])}: {e(ev['risks'][0])}</li>" for r, ev, o, ln in hi[6:9] if ev["risks"]) + "</ul></details>")
            body.append(f"<details><summary>Todos os jogadores · pontos ({len(allp)})</summary>{''.join(allp)}</details>")
            sections.append(f"<section class='tab' id='{tid_}'>{''.join(body)}</section>")
            tabs.append(f"<button data-t='{tid_}'>{A} @ {H} {tip}</button>")
        except Exception as ex:  # noqa: BLE001 — falha visível, nunca silenciosa
            fails.append(g.game_id)
            print("::error::", g.game_id, repr(ex))
            sections.append(f"<section class='tab' id='{tid_}'><p class='r'>Falha ao montar este jogo: {e(repr(ex))}</p></section>")
            tabs.append(f"<button data-t='{tid_}'>{A} @ {H} {tip}</button>")
    lab = dict(PRELIMINAR="Preliminar", T60="T-60", T15="Revisão T-15").get(mode, mode)
    n_out = int((status.status.str.lower() == "out").sum()) if status is not None and len(status) else 0
    resumo = [f"<section class='tab' id='resumo'><div class='kpis'><div class='kpi'><b>{len(fx)}</b>jogos</div><div class='kpi'><b class='g'>{n_alta}</b>em alta</div><div class='kpi'><b class='r'>{n_baixa}</b>em baixa</div></div>",
              "<div class='band'><b>Destaques = convergências</b>: o volume do próprio jogador (minutos ou tentativas no L5) e a defesa adversária contra a posição dele apontam na mesma direção, sem risco contrário. "
              "Número grande = projeção V3 registrada antes do jogo; abaixo, a mediana do V7.1 (candidato em teste). <b>🔎 Buscar</b>: linhas e odd mínima de cada uma (1 ÷ chance) calculadas só pelo nosso modelo, pela distribuição do V7.1; nenhuma linha ou odd de casa entra no motor. Aposte só se a casa pagar a odd mínima ou mais. A calibração dessas chances ainda está em auditoria prospectiva.</div>"]
    for A, H, tip, cs in summary_cards:
        resumo.append(f"<div class='gh'>{badge(A)}@{badge(H)} {tip}</div>" + "".join(cs))
    if not summary_cards:
        resumo.append("<p>Nenhuma convergência robusta na rodada.</p>")
    resumo.append("</section>")
    first = fx.iloc[0] if len(fx) else None
    head = (f"<title>BDH {meta['target_date']} {lab}</title><meta name='claude:viewport-fit-sides' content='cover'><style>{CSS}</style><div class='wrap'>"
            f"<h1>NBA – {lab} – {pd.Timestamp(meta['target_date']):%d/%m/%Y}</h1>"
            f"<div class='mu'>{len(fx)} jogos · gerada às {now.tz_convert(SP):%Hh%M} (Brasília) · base até {e(mx.hist_max)} · {n_out} fora no boletim"
            + (f" · 1º jogo {ABBR[int(first.away_team_id)]} @ {ABBR[int(first.home_team_id)]} {first.start_utc.tz_convert(SP):%Hh%M}" if first is not None else "") + "</div>"
            "<details><summary>Como ler</summary><ul>"
            "<li><b>Leitura</b>: alta/baixa só quando volume do jogador e defesa adversária concordam (dimensões independentes; minutos, tentativas e produção contam uma vez só).</li>"
            "<li><b>Linha cinza</b>: L10 jogo a jogo (mais recente primeiro) · L5 e temporada · minutos temporada → L5 · o que puxou a variação · defesa adversária contra a posição G/F/C (▲▲ 1º–5º que mais cede, ▲ 6º–10º, ● 11º–20º, ▼ 21º–25º, ▼▼ 26º–30º) · defesas parecidas · projeção V3 e V7.1 (mediana e intervalo 10–90%).</li>"
            "<li><b>⚠️</b>: risco que pode derrubar a leitura (status, aproveitamento, placar elástico, back-to-back).</li>"
            "<li>Confiabilidade testada: defesa no geral é estável; por posição, moderada; por função, fraca; 'defesas parecidas' e 'varia com a defesa' são retrato, não previram o jogo seguinte. Nada disso altera as projeções.</li></ul></details>"
            "<nav class='tabs' id='tabs'><button data-t='resumo'>Resumo</button>" + "".join(tabs) + "</nav>")
    foot = (f"<footer><b>Limitações:</b> posições G/F/C listadas pela ESPN e casadas por nome único ({mx.pos_cov.get('matched', 0)} de {mx.pos_cov.get('roster', 0)}); funções são proxies estatísticos; "
            "sem escalações confirmadas; ausência no boletim não confirma disponibilidade.<br><b>Fontes:</b> basketball-data.billmill.org (estatísticas), ESPN (calendário, rosters), official.nba.com (boletim), "
            f"nba_api (nomes). Motor V3 + V7.1 congelado <code>{e(str(meta.get('git_sha'))[:7])}</code> · registro {e(meta.get('run_id'))}.</footer></div>")
    js = ("<script>(function(){var b=[].slice.call(document.querySelectorAll('#tabs button')),s=[].slice.call(document.querySelectorAll('.tab'));"
          "function show(id){if(!document.getElementById(id))id='resumo';s.forEach(function(x){x.classList.toggle('on',x.id===id)});b.forEach(function(x){x.classList.toggle('on',x.dataset.t===id)})}"
          "b.forEach(function(x){x.onclick=function(){show(x.dataset.t);history.replaceState(null,'','#'+x.dataset.t)}});show(location.hash.slice(1)||'resumo');})();</script>")
    combos, comb_html = build_combos(legs)
    head = head.replace("<button data-t='resumo'>Resumo</button>", "<button data-t='resumo'>Resumo</button><button data-t='combinados'>Combinados</button>")
    return head + "".join(resumo) + comb_html + "".join(sections) + foot + js, fails, legs, combos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--rec-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--rosters", help="CSV team,name,pos (ESPN); sem ele, busca na ESPN")
    ap.add_argument("--all-games", action="store_true", help="inclui jogos já iniciados (só para revisão)")
    ap.add_argument("--window-min", type=int, default=0, help="só jogos que começam nos próximos N minutos (0 = todos)")
    ap.add_argument("--mode", default="PRELIMINAR")
    z = ap.parse_args()
    rec = Path(z.rec_dir)
    meta = json.loads((rec / "manifest.json").read_text())
    proj = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str})
    scen = pd.read_csv(rec / "shadow_scenarios.csv", dtype={"game_id": str}) if (rec / "shadow_scenarios.csv").exists() else None
    status = pd.read_csv(rec / "status_pre_jogo.csv") if (rec / "status_pre_jogo.csv").exists() else None
    fx = pd.read_csv(rec / "fixtures.csv", dtype={"game_id": str})
    fx["start_utc"] = pd.to_datetime(fx.start_utc, utc=True)
    now = pd.Timestamp.now(tz="UTC")
    if not z.all_games:
        fx = fx[fx.start_utc > now]
    if z.window_min:
        fx = fx[fx.start_utc <= now + pd.Timedelta(minutes=z.window_min)]
    if fx.empty:
        print(json.dumps(dict(games=0, note="nenhum jogo na janela")))
        return
    names = load_names()
    if z.rosters:
        ros, errs = pd.read_csv(z.rosters), []
    else:
        ros, errs = M.fetch_espn_rosters()
    if errs:
        print("::warning::ESPN rosters:", errs[:3])
    mx = M.Matchup(pd.read_parquet(z.players), pd.read_parquet(z.teams), meta["target_date"], names, ros)
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    path = out / f"BDH_{meta['target_date']}_{z.mode}_CONFRONTO_{now:%Y%m%dT%H%M%SZ}.html"
    page, fails, legs, combos = build_page(mx, fx, proj, meta, now, status, scen, z.mode)
    path.write_text(page, encoding="utf-8")
    write_records(out, meta, z.mode, now, legs, combos)
    print(json.dumps(dict(file=str(path), games=len(fx), failures=fails, positions=mx.pos_cov)))
    if fails:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
