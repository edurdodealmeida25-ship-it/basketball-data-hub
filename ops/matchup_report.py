"""BDH — página da rodada no formato padrão (abas por jogo, cartões por jogador, linha de evidências, risco, notícias).

Mostra as projeções JÁ REGISTRADAS do motor congelado (V3 + mediana V7.1) e a inteligência descritiva de ops/matchup.py.
Nada aqui usa linhas ou odds de casas, nem altera projeções, registros ou o pré-registro.
Cada jogo segue a estrutura A–I da revisão de 30/11 (coletivo antes do individual). Classificação descritiva (direção × sustentação × risco);
probabilidades experimentais e odds teóricas de equilíbrio só como saída do modelo, nunca como instrução de aposta. Combinados ficam fora (ops/matchup_combos.py).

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
from matchup_detail import pc, sg  # noqa: E402
from labels import STRENGTH, disp  # noqa: E402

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
h4{font-size:13px;margin:12px 0 4px}
.chips{margin:4px 0 2px}.chip{display:inline-block;font-size:11px;background:var(--blue);border-radius:10px;padding:1px 7px;margin:0 4px 2px 0}
.warnc{color:var(--warn);font-size:12.5px}
.mt{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}.mt button{border:1px solid var(--ln);background:var(--card);color:var(--tx);border-radius:14px;padding:3px 10px;font-size:12px;cursor:pointer}
.mt button.on{background:var(--ac);color:#fff;border-color:var(--ac)}
th.s{cursor:pointer;user-select:none}th.s:hover{color:var(--ac)}
table.coll td{min-width:118px}
.story li{margin:5px 0}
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


# ------------------------------------------------------------------ linha a buscar (SAÍDA do modelo; nenhuma linha/odd de casa entra no motor)
MIN_ODD = 1.50   # pedido do Eduardo (30/11, 18h27): linhas cuja odd teórica de equilíbrio fica abaixo de 1.50 são descartadas (antes 1.40)


# ------------------------------------------------------------------ cartões e textos
RISK_ICON = {"Disponibilidade": "🩺", "Rotação": "🔄", "Desgaste": "🔋", "Placar desequilibrado": "📉", "Eficiência excepcional": "🎯",
             "Amostra pequena": "🔬", "Mudança de função": "🧩"}
KLASS_CSS = {"Convergência forte": "g", "Convergência moderada": "g", "Sinais em conflito": "warnc", "Cenário condicionado à disponibilidade": "warnc"}


def reading(cl, m):
    d = cl["direction"]
    base = {"alta": "direção de alta", "baixa": "direção de baixa", "estabilidade": "estabilidade", "conflito": "sinais em conflito"}[d]
    return f"{ML[m].capitalize()}: {base} · sustentação {cl['strength']}"


def ref_lines(dist, gid, pid, m, direction, a10):
    """§6: linhas de referência com a probabilidade do MÉTODO CONGELADO do V7.1 (empírica por faixa em pontos; binomial negativa
    em rebotes, assistências e cestas de 3), refeito por ops/v71_probs.py e conferido contra média e mediana registradas.
    Sem essa distribuição, não há probabilidade (nunca outro método no lugar)."""
    d = dist.get((str(gid), int(pid), m))
    if not d or direction not in ("alta", "baixa"):
        return None
    side = "Over" if direction == "alta" else "Under"
    rungs = []
    for L, po in zip(d["lines"], d["p_over"]):
        ch = po if side == "Over" else 1 - po
        if 0.55 <= ch <= 0.85 and np.ceil(100 / ch) / 100 >= MIN_ODD:
            hits = sum(1 for v in a10 if (v > L if side == "Over" else v < L))
            rungs.append(dict(line=L, chance=float(ch), odd=float(np.ceil(100 / ch) / 100), hits=hits, n=len(a10)))
    if not rungs:
        return None
    if len(rungs) > 3:
        idx = np.unique(np.round(np.linspace(0, len(rungs) - 1, 3)).astype(int))
        rungs = [rungs[i] for i in idx]
    rungs.sort(key=lambda x: -x["chance"])
    return dict(side=side, rungs=rungs, method=d["method"])


def evidence_line(P, m, cl, oab):
    W, oc, pr = P["W"], P["oc"][m], P["pr"]
    S, L5 = W[0][1], W[1][1]
    wl = P["wl"][m]
    parts = [f"últimas 10 atuações ({','.join(str(int(x)) for x in wl['a10'][::-1])})", f"jogou {wl['part'][0]} dos últimos {wl['part'][1]} jogos do time",
             f"últimas 5 atuações {n1(L5[m] if L5 else None)} · temp. {n1(S[m] if S else None)}",
             f"min {n1(S['mins'])} → {n1(L5['mins'])}" if S and L5 else "min —", f"origem: {P['origin'][m]['kind']}"]
    if oc:
        ratio, rk, npg, lab = oc
        parts.append(f"{oab} {arrows(rk)} ({rk}º que mais cede {lab}, {round(100 * ratio)}%, {npg} atuações)")
    parts.append(f"V3 {n1(getattr(pr, 'v3_' + m))} · V7.1 média {n1(getattr(pr, 'dec_mean_' + m))}, mediana {n1(getattr(pr, 'dec_med_' + m), 0)} "
                 f"[{n1(getattr(pr, 'p10_' + m), 0)}–{n1(getattr(pr, 'p90_' + m), 0)}]")
    return " · ".join(parts)


def ref_lines_html(sl, m):
    if not sl:
        return ""
    meth = {"empirica_por_faixa": "distribuição empírica por faixa", "binomial_negativa": "binomial negativa"}.get(sl.get("method"), sl.get("method"))
    return (f"<br><b>🔎 Linhas de referência do modelo · {sl['side']} {ML[m]}</b> <span class='mu'>({meth}, método congelado do V7.1)</span>: "
            + " · ".join(f"<b>{n1(x['line'])}</b> — prob. experimental {round(100 * x['chance'])}%, odd teórica de equilíbrio <b>{x['odd']:.2f}</b> "
                         f"<span class='mu'>(últimas {x['n']} atuações {x['hits']}/{x['n']})</span>" for x in sl["rungs"]))


def card(P, m, cl, oab, sl=None, star=False):
    r = P
    pos = f" · {e(r['pos'])} ({'de jogo; ESPN ' + e(r['pos_espn']) if r.get('pos_espn') and r['pos_espn'] != r['pos'] else 'ESPN'})" if r.get("pos") else ""
    tags = f"<span class='tag'>{e(r['team'])}</span>" + "".join(f"<span class='tag'>{e(f)}</span>" for f in (r["funcs"] or [r["role"]])) + (f"<span class='tag'>{pos[3:]}</span>" if pos else "")
    pr = r["pr"]
    big = (f"<span class='big'>{n1(getattr(pr, 'v3_' + m))}</span><br><span class='mu'>V3</span><br>"
           f"<span class='mu' style='white-space:nowrap'>V7.1 méd. {n1(getattr(pr, 'dec_mean_' + m))}</span><br>"
           f"<span class='mu' style='white-space:nowrap'>mediana {n1(getattr(pr, 'dec_med_' + m), 0)}</span>")
    cls = "g" if cl["direction"] == "alta" else "r" if cl["direction"] == "baixa" else ""
    chips = (f"<div class='chips'><span class='chip'>{e(cl['klass'])}</span><span class='chip'>Direção: {e(cl['direction'])}</span>"
             f"<span class='chip'>Sustentação: {e(cl['strength'])}</span></div>")
    why = "<div class='grey'>Por quê: " + e("; ".join(cl["why"])) + ".</div>" + dims_html(P, m, cl)
    w = "".join(f"<div class='warn'>{RISK_ICON.get(k, '⚠️')} <b>{e(k)}</b>: {e(t)}</div>" for k, t in cl["risks"])
    return (f"<div class='card'><div class='row'><div><span class='nm'>{'⭐ ' if star else ''}{e(r['name'])}</span> {tags}{chips}<span class='{cls}'>{e(reading(cl, m))}</span>"
            f"{ref_lines_html(sl, m)}</div><div style='text-align:right;flex:0 0 auto'>{big}</div></div><div class='grey'>{e(evidence_line(P, m, cl, oab))}</div>{why}{w}</div>")


def dims_html(P, m, cl):
    """§9: cada dimensão separada e quantificada. Classificação descritiva, não probabilidade."""
    d, o = cl["dims"], P["origin"][m]
    ii, oc = d["ii"], P["oc"][m]
    parts = o.get("parts")
    orig = (", ".join(f"{nm} {sg(x)}" for nm, x in zip(["minutos", "volume", "eficiência"], parts)) if parts else "—") + f" → {o['kind']}"
    rel10 = ii.get("rel10")
    rows = [
        ["Magnitude individual", f"{sg(100 * o['rel'], 0) if o.get('rel') is not None and np.isfinite(o['rel']) else '—'}% no L5 ({sg(o.get('delta'))}); últimas 10 "
                                 f"{sg(100 * rel10, 0) if rel10 is not None and np.isfinite(rel10) else '—'}%; pontuação {sg(d['si'], 2)} "
                                 f"(magnitude {n1(ii.get('mag'), 2)} × intensidade {n1(ii.get('absf'), 2)} × persistência {n1(ii.get('pers'), 1)} × parte não-eficiência {n1(1 - ii.get('eff_share', 0), 2)})"],
        ["Origem da mudança", orig],
        ["Intensidade da concessão", (f"{round(100 * oc[0])}% · {oc[1]}º {oc[3]} · {oc[2]} atuações; pontuação {sg(d['sa'], 2)}" if oc else "sem amostra")],
        ["Convergência coletiva", {1: "positiva", -1: "negativa", 0: "neutra"}.get(d["env"], "—") + " (mesma evidência da concessão: não soma)"],
        ["Coerência matemática (V7.1)", f"{d['coh']} — média V7.1 {sg(100 * d['model_rel'], 0) if d['model_rel'] is not None and np.isfinite(d['model_rel']) else '—'}% vs temporada (confirmação, não voto)"],
        ["Amostragem", f"{d['n_season']} atuações na temporada; jogou {d['part10'][0]} dos {d['part10'][1]} últimos jogos do time"],
        ["Disponibilidade", STATUS_PT.get(d["status"], "não listado no boletim") + (f"; cenário de companheiro {sg(d['cond_min'])} min" if d["cond_min"] else "")],
        ["Risco contextual", "; ".join(k for k, _ in cl["risks"]) or "nenhum identificado"],
        ["Força combinada", f"{n1(cl['score'], 2)} = menor entre individual e adversário (forte ≥ 1,00; moderada ≥ 0,50)"],
    ]
    return ("<details><summary>Sinais por dimensão</summary><div class='tw'><table>" + "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td></tr>" for a, b in rows)
            + "</table></div></details>")


def risks_for(P, m, ctx_t, ctx_o, status, cond, b2b, blow):
    """§14/§22: riscos contextuais separados da direção. Nenhum deles reduz projeção."""
    S, L5 = P["W"][0][1], P["W"][1][1]
    out = []
    if status in ("doubtful", "questionable"):
        out.append(("Disponibilidade", f"status {STATUS_PT[status]} no boletim oficial; a probabilidade do modelo é condicional à participação."))
    if cond:
        out.append(("Disponibilidade", cond))
    if S and L5 and S["mins"] > 0 and abs(L5["mins"] / S["mins"] - 1) >= 0.20:
        out.append(("Rotação", f"minutos L5 {n1(L5['mins'])} × temporada {n1(S['mins'])}: rotação mudou; pode não se manter."))
    if ctx_t["b2b"]:
        if b2b:
            out.append(("Desgaste", f"2ª noite seguida. Histórico dele em back-to-back ({b2b['n']} j): {n1(b2b['mins'][0])} min e {n1(b2b['pts'][0])} pts × "
                                    f"{n1(b2b['mins'][1])} min e {n1(b2b['pts'][1])} pts nos demais jogos."))
        else:
            out.append(("Desgaste", "2ª noite seguida; menos de 4 jogos dele em back-to-back na base: só o alerta geral."))
    gap = ctx_t["net"] - ctx_o["net"]
    if np.isfinite(gap) and abs(gap) >= 8 and S and S["mins"] >= 28:
        out.append(("Placar desequilibrado", f"diferença de saldo de {n1(abs(gap))}/100 entre os times; jogos com margem ≥ 15: {blow}. Não é previsão de placar elástico."))
    ef = P["eff"][m]
    if ef:
        out.append(("Eficiência excepcional", ef))
    if S and S["n"] < 15:
        out.append(("Amostra pequena", f"{S['n']} jogos na temporada."))
    if S and L5 and np.isfinite(S["usg"]) and np.isfinite(L5["usg"]) and abs(L5["usg"] - S["usg"]) >= 0.04:
        out.append(("Mudança de função", f"USG L5 {pc(L5['usg'])} × temporada {pc(S['usg'])}."))
    return out


# ------------------------------------------------------------------ registros
def write_records(out, meta, mode, now, legs, classes):
    """Registro prospectivo (só acrescenta; separado do pré-registro V7.1): seleções com linhas de referência e a classificação completa."""
    stamp = f"{now:%Y%m%dT%H%M%SZ}"
    base = dict(mode=mode, target_date=meta["target_date"], generated_at_utc=now.isoformat(), engine_sha=meta.get("git_sha"),
                projection_run_id=meta.get("run_id"), source="ops/matchup_report.py (saída do modelo; sem linhas/odds de casas)")
    if legs:
        pd.DataFrame([{**base, "record_type": "PROSPECTIVE_SELECTION", **x} for x in legs]).to_csv(out / f"BDH_{meta['target_date']}_{mode}_SELECOES_{stamp}.csv", index=False)
    if classes:
        pd.DataFrame([{**base, "record_type": "DESCRIPTIVE_CLASSIFICATION", **x} for x in classes]).to_csv(out / f"BDH_{meta['target_date']}_{mode}_CLASSES_{stamp}.csv", index=False)


def changes_since_preliminary(out, meta, mode, classes, status, fx_batch, fx_all, now):
    """§4 (revisão do T-60): compara SÓ jogos presentes nas duas versões, por game_id e player_id, separando
    disponibilidade, projeção e classificação. Jogos do preliminar fora deste lote não são tratados como retirados."""
    if mode == "PRELIMINAR" or out is None:
        return None
    import routine as RT   # base de comparação = relatório da manhã (primeiro preliminar a partir das 09h de Brasília)
    prev = RT.morning_first(Path(out).glob(f"BDH_{meta['target_date']}_PRELIMINAR_CLASSES_*.csv"))[:1]
    if not prev:
        return dict(head="Nenhuma análise preliminar com classificação gravada para hoje: sem comparação.", groups={})
    p = pd.read_csv(prev[-1], dtype={"game_id": str})
    cur = pd.DataFrame(classes)
    batch = set(fx_batch.game_id.astype(str))
    pre_games = set(p.game_id.astype(str))
    starts = dict(zip(fx_all.game_id.astype(str), fx_all.start_utc)) if fx_all is not None else {}
    G = dict(disp=[], proj=[], klass=[], scope=[], pend=[])
    for gid in sorted(pre_games - batch):
        lab = p[p.game_id == gid].game.iloc[0] if "game" in p.columns else gid
        st_ = starts.get(gid)
        if st_ is not None and st_ <= now:
            G["scope"].append(f"{lab}: já iniciada; fora do escopo deste relatório.")
        else:
            G["pend"].append(f"{lab}: fora deste lote; a análise T-60 dela ainda não chegou (não é ausência nem falha).")
    for gid in sorted(batch - pre_games):
        G["pend"].append(f"{gid}: não estava no preliminar gravado (sem base de comparação).")
    k = ["game_id", "player_id", "metric"]
    both = batch & pre_games
    pc_ = p[p.game_id.isin(both)]
    cc_ = cur[cur.game_id.isin(both)] if len(cur) else cur
    mg = cc_.merge(pc_[k + ["klass", "status", "player", "v3", "v71_mean"]], on=k, how="outer", suffixes=("", "_pre"), indicator="mg") if len(cc_) else pc_.assign(mg="right_only")
    seen_status = set()
    cur_st = {} if status is None else dict(zip(status.player_id.astype(int), status.status.astype(str)))
    lab_st = lambda v: STATUS_PT.get(str(v), "não listado no boletim")
    for x in mg.itertuples():
        name = x.player if isinstance(getattr(x, "player", None), str) else x.player_pre
        if x.mg == "both":
            if str(x.status) != str(x.status_pre) and x.player_id not in seen_status:
                seen_status.add(x.player_id)
                G["disp"].append(f"{name}: {lab_st(x.status_pre)} → {lab_st(x.status)}")
            if abs(float(x.v3) - float(x.v3_pre)) >= 0.5 or abs(float(x.v71_mean) - float(x.v71_mean_pre)) >= 0.5:
                G["proj"].append(f"{name} · {ML.get(x.metric, x.metric)}: V3 {n1(x.v3_pre)} → {n1(x.v3)}, média V7.1 {n1(x.v71_mean_pre)} → {n1(x.v71_mean)}")
            if x.klass != x.klass_pre:
                G["klass"].append(f"{name} · {ML.get(x.metric, x.metric)}: {x.klass_pre} → {x.klass}")
        elif x.mg == "right_only" and x.player_id not in seen_status:
            seen_status.add(x.player_id)
            now_st = cur_st.get(int(x.player_id))
            if now_st == "out":
                G["disp"].append(f"{name}: {lab_st(x.status_pre)} → fora (sem leitura nesta versão)")
            else:
                G["disp"].append(f"{name}: sem leitura nesta versão, sem mudança de status no boletim ({lab_st(now_st)}); "
                                 "a linha saiu pelo corte de minutos/amostra do cenário atual")
    stamp = prev[-1].stem.rsplit("_", 1)[-1]
    t0 = pd.Timestamp(stamp)
    t0 = t0.tz_localize("UTC") if t0.tzinfo is None else t0
    head = (f"Comparado com a análise da manhã gravada às {t0.tz_convert(SP):%Hh%M} (Brasília), só nos {len(both)} jogo(s) presentes nas duas versões "
            "(casamento por game_id e player_id).")
    return dict(head=head, groups=G)


def delivery_table(fx, fx_all, meta, now, mode, status, sla):
    """§12: controle por jogo. Publicação e notificação são registradas pela operação (commit na bdh/prospective-records / chat)."""
    import matchup_detail as D_
    pub = D_.report_time(status.source.iloc[0]) if status is not None and len(status) else None
    rows = []
    allf = (fx_all if fx_all is not None else fx).sort_values("start_utc")
    batch = set(fx.game_id.astype(str))
    for g in allf.itertuples():
        st_ = g.start_utc
        t60 = st_ - pd.Timedelta(minutes=30)
        lab_ = f"{ABBR[int(g.away_team_id)]} @ {ABBR[int(g.home_team_id)]}"
        if str(g.game_id) in batch:
            situ = ("gerado antes do início" if now < st_ else "gerado após o início — não é registro pré-jogo")
            if mode == "T60":
                situ += " · dentro da janela T-60" if st_ - pd.Timedelta(minutes=100) <= now <= st_ else " · fora da janela T-60"
            elif mode == "T30":
                situ += " · dentro da janela de entrega" if st_ - pd.Timedelta(minutes=40) <= now <= st_ else " · fora da janela de entrega"
        else:
            situ = "já iniciado (fora do escopo)" if st_ <= now else "fora deste lote: será gerado quando a janela chegar"
        sl = ""
        if sla is not None and len(sla):
            v = sla[(sla.game_id.astype(str) == str(g.game_id)) & (sla["mode"] == mode)]
            sl = f"{v.status.iloc[-1]} ({pd.Timestamp(v.checked_at_utc.iloc[-1]).tz_convert(SP):%Hh%M})" if len(v) else "sem linha no agendador"
        rows.append([e(lab_), f"{st_.tz_convert(SP):%Hh%M}", f"{t60.tz_convert(SP):%Hh%M}", f"{now.tz_convert(SP):%Hh%M}" if str(g.game_id) in batch else "—",
                     f"{pub.tz_convert(SP):%Hh%M}" if pub is not None else "indisponível", e(situ), e(sl or "registrado pelo agendador")])
    return ("<details><summary>Controle da entrega por jogo</summary>"
            + D_.table(["Jogo", "Início oficial", "Edição antes do jogo", "Geração", "Boletim usado", "Situação", "Agendador"], rows, num_from=99)
            + "<p class='mu'>Horários em Brasília. Publicação = commit na branch de registros; notificação = mensagem no chat (registradas pela operação). "
              "Jogos fora deste lote não são ausências nem falhas.</p></details>")


# ------------------------------------------------------------------ tabela de todos os jogadores, todas as métricas
ALLM = [("pts", "Pontos"), ("reb", "Rebotes"), ("ast", "Assistências"), ("fg3m", "Cestas de 3"), ("pra", "PRA"), ("mins", "Minutos"),
        ("stl", "Roubos"), ("blk", "Tocos"), ("tov", "Turnovers")]


def _td(v, d=1, txt=None):
    try:
        f = float(v)
        ok = np.isfinite(f)
    except (TypeError, ValueError):
        ok = False
    return f"<td class='n' data-v='{f if ok else ''}'>{txt if txt is not None else (n1(v, d) if ok else '—')}</td>"


def all_players_html(gid, players, classes_by):
    btns = "".join(f"<button data-m='{k}'{' class=on' if k == 'pts' else ''}>{lab}</button>" for k, lab in ALLM)
    out = [f"<div class='mt' data-g='{gid}'>{btns}</div>"]
    for k, lab in ALLM:
        modeled = k in ("pts", "reb", "ast", "fg3m")
        if modeled:
            head = ["Jogador", "Time", "V3", "V7.1 média", "V7.1 mediana", "10–90%", "Temp.", "L5", "L10", "Δ L5", "Adv. cede", "Δ volume", "Classe"]
        elif k == "pra":
            head = ["Jogador", "Time", "V3", "V7.1 média", "Temp.", "L5", "L10", "Δ L5"]
        elif k == "mins":
            head = ["Jogador", "Time", "V3 min", "Temp.", "L5", "L10", "Δ L5", "Status"]
        else:
            head = ["Jogador", "Time", "Temp.", "L5", "L10", "Δ L5", "Modelo"]
        rows = []
        for P in players:
            S, L5, L10 = P["W"][0][1], P["W"][1][1], P["W"][2][1]
            g = lambda s, kk: s.get(kk) if s else None
            dl = (g(L5, k) - g(S, k)) if S and L5 else None
            pr = P["pr"]
            cells = [f"<td>{e(P['name'])}</td>", f"<td>{e(P['team'])}</td>"]
            if modeled:
                oc = P["oc"][k]
                vol = {"pts": "fga", "fg3m": "fg3a"}.get(k, "mins")
                dv = (g(L5, vol) - g(S, vol)) if S and L5 else None
                cl = classes_by.get((P["pid"], k))
                cells += [_td(getattr(pr, "v3_" + k)), _td(getattr(pr, "dec_mean_" + k)), _td(getattr(pr, "dec_med_" + k), 0),
                          f"<td class='n'>{n1(getattr(pr, 'p10_' + k), 0)}–{n1(getattr(pr, 'p90_' + k), 0)}</td>",
                          _td(g(S, k)), _td(g(L5, k)), _td(g(L10, k)), _td(dl, 1, sg(dl) if dl is not None else None),
                          _td(oc[0] if oc else None, 2, f"{round(100 * oc[0])}% ({oc[1]}º)" if oc else "—"),
                          _td(dv, 1, (sg(dv) + (" FGA" if vol == "fga" else " 3PA" if vol == "fg3a" else " min")) if dv is not None else None),
                          f"<td>{e(cl['klass']) if cl else '—'}</td>"]
            elif k == "pra":
                cells += [_td(getattr(pr, "v3_pra")), _td(getattr(pr, "dec_mean_pra")), _td(g(S, k)), _td(g(L5, k)), _td(g(L10, k)), _td(dl, 1, sg(dl) if dl is not None else None)]
            elif k == "mins":
                cells += [_td(getattr(pr, "v3_min")), _td(g(S, k)), _td(g(L5, k)), _td(g(L10, k)), _td(dl, 1, sg(dl) if dl is not None else None),
                          f"<td>{e(P['status_pt'])}</td>"]
            else:
                cells += [_td(g(S, k)), _td(g(L5, k)), _td(g(L10, k)), _td(dl, 1, sg(dl) if dl is not None else None), "<td class='mu'>sem modelo (descritivo)</td>"]
            rows.append("<tr>" + "".join(cells) + "</tr>")
        th = "".join(f"<th class='{'n' if i >= 2 else ''} s'>{h}</th>" for i, h in enumerate(head))
        out.append(f"<div class='tw' data-g='{gid}' data-m='{k}'{'' if k == 'pts' else ' hidden'}><table class='sort'><thead><tr>{th}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>")
    out.append("<p class='mu'>Clique no título de uma coluna para ordenar. ‘Adv. cede’ = razão real ÷ esperado do adversário contra a posição G/F/C (ou função) do jogador e o ranking (1º = mais cede). "
               "Roubos, tocos e turnovers não têm projeção validada: só dados descritivos. PRA: o registro tem V3 e média V7.1, sem mediana/intervalo.</p>")
    return "".join(out)


# ------------------------------------------------------------------ história provável do jogo (§12)
def game_story(col, home, away, A, H, env_lists, avail_rel, ctx, blow, players, classes):
    import matchup_detail as D_
    lg_pace = np.mean([v["pace"] for v in col.season.values()])
    out = []
    t1, t2, est = D_.pace_story(col, home, away, A, H)
    out.append(("Qual equipe tende a controlar o ritmo?", t1))
    out.append(("Muitas ou poucas posses?", t2 + f" Leitura: {'acima' if est > lg_pace + 1 else 'abaixo' if est < lg_pace - 1 else 'perto'} da média."))
    pos_, res_ = env_lists["pos"] + env_lists["comp"], env_lists["res"]
    cut = lambda L: "; ".join(L[:4]) + (f" (+{len(L) - 4} na seção C)" if len(L) > 4 else "")
    out.append(("Quais características ofensivas encontram fragilidades?", cut(pos_) if pos_ else "Nenhuma métrica em convergência positiva ou compensação."))
    out.append(("Quais encontram resistência?", cut(res_) if res_ else "Nenhuma métrica em resistência defensiva (produz muito × cede pouco)."))
    if avail_rel:
        out.append(("Desfalques mudam o equilíbrio?", "; ".join(avail_rel)))
    else:
        out.append(("Desfalques mudam o equilíbrio?", "Nenhum jogador de ≥ 15 min/jogo fora ou em dúvida no boletim coletado."))
    gap = ctx[home]["net"] - ctx[away]["net"]
    out.append(("Risco de minutos reduzidos por placar?", f"Diferença de saldo {n1(abs(gap))}/100 a favor de {H if gap > 0 else A}. Jogos com margem ≥ 15 na temporada: "
                f"{A} {blow[away]}, {H} {blow[home]}. " + ("Diferença grande: os titulares do lado mais fraco e do mais forte podem perder minutos no fim, se o placar abrir. "
                                                           if abs(gap) >= 8 else "Diferença moderada: sem motivo para esperar placar elástico.") + " Não é previsão."))
    aff = {}
    for c in classes:
        if c["klass"] in ("Convergência forte", "Convergência moderada"):
            aff.setdefault(c["direction"], []).append(f"{c['player']} ({ML[c['metric']]})")
    out.append(("Que funções individuais podem ser mais afetadas?", " · ".join(f"{d}: {', '.join(v[:6])}" for d, v in aff.items()) or "Nenhuma convergência individual neste jogo."))
    alt = []
    if ctx[home]["b2b"] or ctx[away]["b2b"]:
        alt.append("back-to-back de " + ", ".join(ab for tid, ab in ((away, A), (home, H)) if ctx[tid]["b2b"]))
    alt += [x for x in avail_rel if "dúvida" in x]
    out.append(("Há cenários alternativos relevantes?", "; ".join(alt) if alt else "Nenhum cenário condicional registrado para este jogo."))
    return "<ol class='story'>" + "".join(f"<li><b>{e(q)}</b> {e(a)}</li>" for q, a in out) + "</ol>"


# ------------------------------------------------------------------ do coletivo ao individual (§11)
LINK = dict(pts=("pts", "pts"), reb=("reb", "reb"), oreb=("oreb", "reb"), dreb=("dreb", "reb"), ast=("ast", "ast"), fga=("fga", "pts"), fta=("fta", "pts"),
            fg3m=("fg3m", "fg3m"), fg3a=("fg3a", "fg3m"), tov=("tov", None), stl=("stl", None), blk=("blk", None), pf=(None, None))


def collective_to_players(env_items, players, classes_by, home, away):
    """Para cada convergência coletiva, quem no time faz aquela função (maiores volumes na temporada) e o que a leitura individual diz.
    Nunca força destaque: quando ninguém converge, explica por quê."""
    out = []
    for kk, att, c, txt in env_items:
        if kk not in ("pos", "neg") or LINK[c][0] is None:
            continue
        stat, metric = LINK[c]
        team = [P for P in players if P["tid"] == att and P["W"][0][1] and P["W"][0][1]["mins"] >= 12]
        team.sort(key=lambda P: -(P["W"][0][1].get(stat) or 0))
        rows = []
        for P in team[:3]:
            S, L5 = P["W"][0][1], P["W"][1][1]
            cl = classes_by.get((P["pid"], metric)) if metric else None
            verdict = (f"{cl['klass']} ({cl['direction']}; {'; '.join(cl['why'][:2])})" if cl else
                       "sem projeção para esta métrica" if metric is None else "métrica fora do foco dele (volume baixo) ou &lt; 15 min")
            rows.append(f"<li>{e(P['name'])}: {e(D_TLBL(c).lower())} {n1(S.get(stat))} na temporada, {n1(L5.get(stat) if L5 else None)} nas últimas 5 atuações → {verdict}</li>")
        conv = [P for P in team[:3] if metric and classes_by.get((P["pid"], metric), {}).get("klass") in ("Convergência forte", "Convergência moderada")]
        concl = ("" if conv else "<li class='mu'>Nenhum deles tem convergência individual: o ambiente coletivo sozinho não basta "
                                 "(é a mesma evidência da concessão), e falta mudança individual de minutos/volume na mesma direção.</li>")
        out.append(f"<li><b>{e(txt)}</b><ul>{''.join(rows) or '<li>Nenhum jogador com amostra.</li>'}{concl}</ul></li>")
    if not out:
        return "<h4>Do coletivo ao individual</h4><p class='mu'>Nenhuma convergência coletiva (positiva ou negativa) neste jogo.</p>"
    return "<h4>Do coletivo ao individual</h4><ul>" + "".join(out) + "</ul>"


def D_TLBL(c):
    import matchup_detail as D_
    return D_.TLBL[c]


# ------------------------------------------------------------------ página
def player_pack(mx, col, D_, p_, tid, oid, home_today, funcs, status_map, tt):
    pid = int(p_.player_id)
    cur = mx.q[(mx.q.player_id == pid) & (mx.q.season_label == mx.season) & (mx.q.team_id == tid)].sort_values("game_date")
    cur = cur.merge(tt, on=["game_id", "team_id"], how="left")
    if cur.empty:
        return None
    W = D_.player_windows(cur)
    r = mx.player(pid, tid, oid)
    pos = getattr(mx, "pos_today", mx.pos).get(pid)
    role = mx.roles.get(pid, "—")
    oc = {m: opp_cell(mx, oid, pos, role, m) for m in M.METRICS}
    l10_html, seq = D_.l10_table(mx, col, pid, tid)
    st = str(p_.status).lower() if pd.notna(p_.status) else "unverified"
    return dict(pid=pid, name=mx.nm(pid), team=ABBR[tid], tid=tid, pos=pos, pos_espn=getattr(mx, "pos_espn", {}).get(pid),
                pos_note=getattr(mx, "pos_today_note", {}).get(pid), role=role, funcs=funcs.get(pid, []), W=W, r=r, pr=p_, oc=oc, seq=seq,
                l10_html=l10_html, origin={m: D_.origin(W[0][1], W[1][1], m) for m in M.METRICS}, eff={m: D_.efficiency_flag(W, m) for m in M.METRICS},
                status=st, status_pt=status_map.get(st, "não listado no boletim"), n=len(cur),
                wl={m: D_.windows_line(mx, col, pid, tid, m, seq) for m in M.METRICS})


def build_page(mx, fx, proj, meta, now, status=None, scen=None, mode="PRELIMINAR", out_dir=None, dist=None, fx_all=None, sla=None):
    import matchup_detail as D_
    mx.abbr = ABBR
    dist = dist or {}
    fx = fx.sort_values("start_utc")
    col = D_.Collective(mx)
    funcs = D_.function_labels(mx.q, mx.season)
    mx.funcs = funcs
    conc_func = D_.function_concession(mx.q, mx.season, funcs)
    tt = D_.team_totals(mx)
    status_map = {"out": "fora", "doubtful": "em dúvida", "questionable": "em dúvida", "probable": "provável", "available": "disponível", "unverified": "não listado no boletim"}
    tabs, sections, fails, legs, classes = [], [], [], [], []
    round_cards = []   # (classe, minutos, html, jogo)
    round_picks = []   # (forte?, probabilidade, html, game_id) — vista de decisão
    round_games = []   # (início, game_id, cabeçalho html, confrontos diretos) na ordem de início
    import matchup_decision as DV
    margins = {(str(a), int(b)): float(c) for a, b, c in zip(col.g.game_id, col.g.team_id, col.g.margin)}
    lg_pace = float(np.mean([v["pace"] for v in col.season.values()])) if col.season else np.nan
    for g in fx.itertuples():
        home, away = int(g.home_team_id), int(g.away_team_id)
        A, H = ABBR[away], ABBR[home]
        tip = f"{g.start_utc.tz_convert(SP):%H}h{g.start_utc.tz_convert(SP):%M}"
        tid_ = f"{A.lower()}-{H.lower()}"
        try:
            ctx = {home: team_context(mx, home, meta["target_date"]), away: team_context(mx, away, meta["target_date"])}
            blow = {t: "{}/{}".format(*D_.blowout_freq(col, t)) for t in (home, away)}
            pr = proj[proj.game_id == g.game_id].copy()
            pr["v3_min"] = pr.v3_min.astype(float)
            pr = pr.sort_values("v3_min", ascending=False)
            # A
            secA = D_.general_info(col, home, away, A, H, meta["target_date"])
            # B
            b_html, avail_rel = [], []
            for tid, ab in ((away, A), (home, H)):
                today = [int(x) for x in pr[(pr.team_id == tid) & (pr.status.astype(str).str.lower() != "out")].player_id]
                today_out = {int(x) for x in pr[(pr.team_id == tid) & (pr.status.astype(str).str.lower() == "out")].player_id}
                h_, rel = D_.availability_section(mx, status, tid, ab, f"{A}@{H}", mx.roles, funcs, today)
                b_html.append(h_)
                for pid, st, mpg in rel:
                    imp = D_.absence_impact(mx, tid, pid, today, ab, today_out=today_out | ({pid} if st == "out" else set()))
                    sc = D_.scenario_lines(scen, pid, mx.names) if st != "out" else None
                    nm = mx.nm(pid)
                    avail_rel.append(f"{nm} ({ab}, {n1(mpg)} min/jogo) {status_map.get(st, st)}")
                    if imp or sc:
                        b_html.append(f"<details{' open' if st != 'out' else ''}><summary>Cenário: {e(nm)} ({e(status_map.get(st, st))})</summary>{imp or ''}"
                                      + (f"<p><b>Cenário do motor:</b> {e(sc)}</p>" if sc else "") + "</details>")
            # C
            secC, env = D_.collective_section(col, home, away, A, H)
            envl = dict(pos=[], neg=[], res=[], comp=[])
            env_items = []
            for c in D_.TM:
                for att, dfn, a, b in ((away, home, A, H), (home, away, H, A)):
                    txt, s, kk = D_.env_reading(col, att, dfn, c, a, b)
                    if txt:
                        envl[kk].append(f"{D_.TLBL[c]}: {txt}")
                        env_items.append((kk, att, c, txt))
            # E — jogadores
            players, game_classes, cards, picks = [], [], [], []
            for p_ in pr.itertuples():
                st = str(p_.status).lower() if pd.notna(p_.status) else "unverified"
                if st == "out":
                    continue
                tid = int(p_.team_id)
                oid = home if tid == away else away
                P = player_pack(mx, col, D_, p_, tid, oid, tid == home, funcs, status_map, tt)
                if not P:
                    continue
                players.append(P)
                S = P["W"][0][1]
                if S["mins"] < 15:
                    continue
                focus = ["pts"] + (["reb"] if S["reb"] >= 5 else []) + (["ast"] if S["ast"] >= 4 else []) + (["fg3m"] if S["fg3a"] >= 4 else [])
                b2b, _ = D_.b2b_profile(mx, col, P["pid"], tid) if ctx[tid]["b2b"] else (None, 0)
                cond_txt, cond_min = None, None
                if scen is not None and len(scen):
                    for x in scen[(scen.player_id == P["pid"]) & (scen.jogador_em_duvida != P["pid"])].groupby("jogador_em_duvida"):
                        jg, fo = x[1][x[1].hipotese == "joga"], x[1][x[1].hipotese == "fora"]
                        if len(jg) and len(fo):
                            dm = float(fo.cond_min.iloc[0] - jg.cond_min.iloc[0])
                            if abs(dm) >= 3:
                                cond_min = dm
                                cond_txt = f"se {mx.nm(int(x[0]))} (em dúvida) ficar fora, o cenário do motor dá {sg(dm)} min a ele."
                for m in focus:
                    oc = P["oc"][m]
                    form10 = D_.origin(P["W"][0][1], P["W"][2][1], m)
                    oc_kind = None if not oc else ("posição" if oc[3].startswith("vs ") and oc[3] != "vs função" else "função")
                    S_m = S[m]
                    model_rel = (float(getattr(p_, "dec_mean_" + m)) / S_m - 1) if S_m else np.nan
                    risks = risks_for(P, m, ctx[tid], ctx[oid], st, cond_txt, b2b, f"{ABBR[tid]} {blow[tid]}, {ABBR[oid]} {blow[oid]}")
                    cl = D_.classify(m, P["origin"][m], form10, oc, oc_kind, model_rel, env.get((tid, m), 0), st, cond_min, S["n"],
                                     (P["W"][1][1] or {}).get("n", 0), P["wl"][m]["part"], risks)
                    rec = dict(game_id=g.game_id, game=f"{A}@{H}", start_utc=g.start_utc.isoformat(), score=round(cl["score"], 3), si=round(cl["dims"]["si"], 3),
                               sa=round(cl["dims"]["sa"], 3), coherence=cl["dims"]["coh"], player_id=P["pid"], player=P["name"], team=P["team"], metric=m, klass=cl["klass"],
                               direction=cl["direction"], strength=cl["strength"], status=st, ind=cl["ind"], dfn=cl["dfn"], mod=cl["mod"], env=cl["env"],
                               v3=round(float(getattr(p_, "v3_" + m)), 2), v71_mean=round(float(getattr(p_, "dec_mean_" + m)), 2), v71_med=float(getattr(p_, "dec_med_" + m)),
                               why=" | ".join(cl["why"]), risks=" | ".join(f"{k}: {t}" for k, t in cl["risks"]))
                    classes.append(rec)
                    game_classes.append((P, m, cl, rec))
            game_classes_by = {(P["pid"], m): cl for P, m, cl, rec in game_classes}
            conv = [x for x in game_classes if x[2]["klass"] in ("Convergência forte", "Convergência moderada") and x[2]["direction"] in ("alta", "baixa")
                    and x[0]["W"][0][1]["mins"] >= 20]
            conv.sort(key=lambda x: (x[2]["klass"] != "Convergência forte", -x[0]["W"][0][1]["mins"]))
            for P, m, cl, rec in conv:
                sl = ref_lines(dist, g.game_id, P["pid"], m, cl["direction"], P["wl"][m]["a10"])
                oab_ = ABBR[home if P["tid"] == away else away]
                ch = card(P, m, cl, oab_, sl)
                cards.append(ch)
                if sl:
                    pk = DV.pick_card(mx, P, m, cl, sl, oab_, g.game_id, g.start_utc, ABBR, ch, badge, margins)
                    picks.append(pk)
                    round_picks.append((cl["klass"] == "Convergência forte", sl["rungs"][0]["chance"], pk, g.game_id))
                round_cards.append((cl["klass"], P["W"][0][1]["mins"], ch, f"{A}@{H} {tip}"))
                if sl:
                    for k, x in enumerate(sl["rungs"]):
                        legs.append(dict(game_id=g.game_id, game=f"{A}@{H}", tip=tip, start_utc=g.start_utc.isoformat(), player_id=P["pid"], player=P["name"],
                                         team=P["team"], metric=m, side=sl["side"], line=x["line"], chance=round(x["chance"], 4), odd_min=x["odd"],
                                         l10_hits=x["hits"], l10_n=x["n"], verdict=cl["direction"], klass=cl["klass"], strength=cl["strength"], prob_method=sl["method"],
                                         v3=rec["v3"], v71_mean=rec["v71_mean"], v71_med=rec["v71_med"], best=(k == 0), risks=rec["risks"]))
            others, conv_keys = {}, {(x[0]["pid"], x[1]) for x in conv}
            for P, m, cl, rec in game_classes:
                if (P["pid"], m) in conv_keys:
                    continue
                others.setdefault(cl["klass"], []).append(f"<li><b>{e(P['name'])}</b> ({e(P['team'])}) · {e(ML[m])}: {e(cl['direction'])} — {e('; '.join(cl['why']))}."
                                                         + ("".join(f" <span class='warnc'>{RISK_ICON.get(k, '⚠️')} {e(k)}</span>" for k, t in cl["risks"])) + "</li>")
            secE = ["<h3>E. Análise individual</h3>",
                    f"<p class='mu'>{len(game_classes)} leituras (jogador × métrica relevante, ≥ 15 min/jogo). Convergências exibidas: {len(conv)} de "
                    f"{sum(1 for x in game_classes if x[2]['klass'] in ('Convergência forte', 'Convergência moderada'))} identificadas "
                    "(as de quem joga &lt; 20 min ficam na lista abaixo).</p>"]
            secE += cards or ["<p>Nenhuma convergência forte ou moderada neste jogo. As demais leituras estão abaixo, com o motivo.</p>"]
            for k in D_.CLASSES:
                if k in others:
                    secE.append(f"<details><summary>{e(k)} ({len(others[k])})</summary><ul>{''.join(others[k])}</ul></details>")
            fichas = []
            for P in players:
                S = P["W"][0][1]
                if S["mins"] < 15:
                    continue
                ms = [m for m in M.METRICS if (P["pid"], m) in game_classes_by] or ["pts"]
                body = []
                for m in ms:
                    body.append(f"<h4>{e(ML[m].capitalize())}</h4>" + D_.numbers_table(P["W"], m)
                                + f"<p><b>Origem:</b> {e(P['origin'][m]['kind'])} — {e(P['origin'][m]['txt'])}</p>"
                                + (f"<p class='warnc'>🎯 {e(P['eff'][m])}</p>" if P["eff"][m] else "")
                                + (f"<p class='mu'>{e(D_.UNAVAILABLE[m])}</p>" if D_.UNAVAILABLE[m] else ""))
                fl = []
                oid = home if P["tid"] == away else away
                if len(conc_func):
                    for f in P["funcs"]:
                        v = conc_func[(conc_func.defense == oid) & (conc_func.grp == f)]
                        if len(v):
                            x = v.iloc[0]
                            fl.append(f"{f}: " + ", ".join(f"{ML[m]} {round(100 * x[f'ratio_{m}'])}% ({int(x[f'rank_{m}'])}º)" for m in ms) + f" · {int(x.n_pg)} atuações")
                chg_ = next((c for c in mx.pos_changes if c[0] == P["pid"]), None)
                pos_txt = ((f"Posição de jogo hoje: {P['pos']} (ESPN lista {P['pos_espn']}; {P['pos_note']})" if P.get("pos_note") else
                            f"Posição de jogo: {P['pos']} (ESPN lista {chg_[1]}; ajustada pelo perfil: {chg_[3]})" if chg_ else f"Posição listada (ESPN): {P['pos']}")
                           if P["pos"] else "Posição listada: não casada (sem nome único na ESPN)")
                body.append(f"<p class='mu'>{e(pos_txt)}. PG/SG/SF/PF/C oficiais não estão disponíveis em fonte acessível — não inventamos. "
                            f"Funções (proxy estatístico, várias por jogador): {e(', '.join(P['funcs']) or '—')}.</p>"
                            + ("<p><b>Como " + e(ABBR[oid]) + " cede para essas funções</b> (real ÷ esperado, 1º = mais cede; sinal fraco na validação):</p><ul>"
                               + "".join(f"<li>{e(x)}</li>" for x in fl) + "</ul>" if fl else ""))
                body.append("<h4>Últimos 10 jogos do time</h4>" + P["l10_html"])
                fichas.append(f"<details><summary>{e(P['name'])} ({e(P['team'])}) · {n1(S['mins'])} min · volume e eficiência</summary>{''.join(body)}</details>")
            secE.append("<h4>Fichas: minutos, volume, eficiência e L10</h4>" + "".join(fichas))
            # F — histórico comparável
            secF = ["<h3>F. Histórico comparável</h3><p class='mu'>Mesmo adversário, adversários semelhantes e frequências com numerador/denominador, por jogador.</p>"]
            for P in players:
                if P["W"][0][1]["mins"] < 15:
                    continue
                oid = home if P["tid"] == away else away
                h2h_html, h2h = D_.h2h_table(mx, P["pid"], oid, mx.season, P["tid"])
                ms = [m for m in M.METRICS if (P["pid"], m) in game_classes_by] or ["pts"]
                body = ["<h4>Contra " + e(ABBR[oid]) + "</h4>" + h2h_html, "<h4>Adversários semelhantes</h4>"]
                for m in ms:
                    sim = P["r"]["metrics"][m]["sim"] if P["r"] else None
                    body.append(D_.similar_table(mx, sim, m, ABBR[oid]))
                v3m = float(P["pr"].v3_min)
                for m in ms:
                    cl = game_classes_by.get((P["pid"], m))
                    sl = next((x for x in legs if x["player_id"] == P["pid"] and x["metric"] == m and x["best"] and x["game_id"] == g.game_id), None)
                    if sl:
                        line, side = sl["line"], sl["side"]
                    else:
                        line, side = np.floor(float(getattr(P["pr"], "v3_" + m))) + 0.5, ("Under" if cl and cl["direction"] == "baixa" else "Over")
                    sim = P["r"]["metrics"][m]["sim"] if P["r"] else None
                    body.append(D_.freq_block(mx, P["pid"], m, line, side, P["seq"], h2h, sim, v3m, mx.season, P["tid"]))
                secF.append(f"<details><summary>{e(P['name'])} ({e(P['team'])})</summary>{''.join(body)}</details>")
            # G — projeções
            secG = ["<h3>G. Projeções matemáticas (registradas antes do jogo)</h3>", all_players_html(tid_, players, game_classes_by)]
            divs = []
            for P in players:
                if P["W"][0][1]["mins"] < 15:
                    continue
                for m in M.METRICS:
                    if (P["pid"], m) not in game_classes_by:
                        continue
                    h_, mat = D_.model_divergence(P["pr"], m, P["W"])
                    if mat:
                        divs.append(f"<details><summary>{e(P['name'])} · {e(ML[m])}</summary>{h_}</details>")
            secG.append(f"<h4>Divergências materiais entre modelos e forma recente ({len(divs)})</h4>" + ("".join(divs) or "<p>Nenhuma.</p>")
                        + "<p class='mu'>V3 = média exponencial da temporada (estimativa de média). Média V7.1 = V3 recalculado por minutos × volume × eficiência com encolhimento. "
                          "Mediana V7.1 = valor do meio da distribuição (empírica por faixa em pontos; binomial negativa nas demais): é outro alvo e não se compara com a média como se fosse a mesma coisa.</p>")
            # H — síntese
            ben = [f"{P['name']} ({ML[m]}, {STRENGTH.get(cl['strength'], cl['strength'])})" for P, m, cl, rec in game_classes if cl["direction"] == "alta" and cl["strength"] in ("forte", "moderada")]
            pre = [f"{P['name']} ({ML[m]}, {STRENGTH.get(cl['strength'], cl['strength'])})" for P, m, cl, rec in game_classes if cl["direction"] == "baixa" and cl["strength"] in ("forte", "moderada")]
            cond = [f"{P['name']} ({ML[m]})" for P, m, cl, rec in game_classes if cl["klass"] == "Cenário condicionado à disponibilidade"]
            confl = [f"{P['name']} ({ML[m]})" for P, m, cl, rec in game_classes if cl["klass"] == "Sinais em conflito"]
            secH = ["<h3>H. Síntese contextual</h3><ul>",
                    f"<li><b>Potencialmente beneficiados:</b> {e(', '.join(ben) or 'nenhum destaque principal ou secundário')}.</li>",
                    f"<li><b>Potencialmente prejudicados:</b> {e(', '.join(pre) or 'nenhum destaque principal ou secundário')}.</li>",
                    f"<li><b>Convergências coletivas positivas:</b> {e('; '.join(envl['pos']) or 'nenhuma nos extremos da liga')}.</li>",
                    f"<li><b>Convergências coletivas negativas:</b> {e('; '.join(envl['neg']) or 'nenhuma')}.</li>",
                    f"<li><b>Resistência defensiva:</b> {e('; '.join(envl['res']) or 'nenhuma')}.</li>",
                    f"<li><b>Possível compensação ou conflito:</b> {e('; '.join(envl['comp']) or 'nenhum')}.</li>",
                    f"<li><b>Conflitos:</b> {e(', '.join(confl) or 'nenhum')}.</li>",
                    f"<li><b>Situações condicionais:</b> {e(', '.join(cond) or 'nenhuma')}.</li>",
                    "<li><b>Limitações:</b> sem escalações confirmadas, sem posição oficial PG–C, sem dados de tracking (oportunidades de rebote, assistências potenciais), "
                    "sem desfalques históricos por jogo; funções e ‘adversários semelhantes’ são sinais fracos na validação.</li></ul>"]
            # I — rastreabilidade
            pub = None
            if status is not None and len(status):
                pub = D_.report_time(status.source.iloc[0])
            secI = ("<h3>I. Rastreabilidade</h3><ul class='mu'>"
                    f"<li>Projeções: registro {e(meta.get('run_id'))} gerado às {pd.Timestamp(meta.get('generated_at_utc')).tz_convert(SP):%d/%m %Hh%M} (Brasília); motor congelado <code>{e(str(meta.get('git_sha'))[:12])}</code>.</li>"
                    f"<li>Base estatística até {e(mx.hist_max)} (só jogos anteriores a {e(meta['target_date'])}).</li>"
                    + (f"<li>Boletim oficial publicado às {pub.tz_convert(SP):%Hh%M} (Brasília), coletado às {pd.Timestamp(status.observed_at.iloc[0]).tz_convert(SP):%Hh%M}: "
                       f"<a href='{e(status.source.iloc[0])}'>PDF</a>.</li>" if pub is not None else "<li>Boletim oficial: indisponível nesta execução.</li>")
                    + f"<li>Hash do arquivo de projeções: <code>{e(meta.get('_proj_hash'))}</code> · status: <code>{e(meta.get('_status_hash'))}</code>.</li>"
                    f"<li>Página gerada às {now.tz_convert(SP):%d/%m %Hh%M} (Brasília) por ops/matchup_report.py.</li></ul>")
            _, _, pace_est = D_.pace_story(col, home, away, A, H)
            round_games.append((g.start_utc, g.game_id, f"{badge(A)} @ {badge(H)} <b>{tip}</b>", DV.h2h_games(col, home, away, ABBR), tid_))
            head_dv = DV.game_header(col, mx, status, home, away, A, H, tip, g.game_id, g.start_utc, ABBR, pace_est, lg_pace, ctx, envl, badge)
            body = [f"<div class='gh'>{badge(A)}@{badge(H)} {tip}</div>", head_dv,
                    f"<h3>Jogadores selecionados ({len(picks)})</h3>",
                    "".join(picks) or "<p>Nenhum jogador selecionado neste jogo: nenhuma convergência com linha de odd teórica ≥ 1,50. "
                                      "Melhor não forçar; a leitura completa está nos detalhes.</p>",
                    "<details class='full'><summary>Ver análise completa do jogo (A–I)</summary>",
                    "<h3>A. Informações gerais</h3>", secA,
                    "<h3>B. Disponibilidade</h3>", "".join(b_html),
                    "<p class='mu'>Não estar no boletim não confirma participação; ausência de desfalques relevantes não confirma elenco completo.</p>",
                    "<h3>C. Produção × concessão coletiva</h3>", secC,
                    "<h3>D. Características do confronto</h3>",
                    game_story(col, home, away, A, H, envl, avail_rel, ctx, blow, players, [x[3] for x in game_classes]),
                    collective_to_players(env_items, players, game_classes_by, home, away),
                    D_.relative_section(col, home, away, A, H),
                    "".join(secE), "".join(secF), "".join(secG), "".join(secH), secI, "</details>"]
            sections.append(f"<section class='tab' id='{tid_}'>{''.join(body)}</section>")
            tabs.append(f"<button data-t='{tid_}'>{A} @ {H} {tip}</button>")
        except Exception as ex:  # noqa: BLE001 — falha visível, nunca silenciosa
            import traceback
            traceback.print_exc()
            fails.append(g.game_id)
            print("::error::", g.game_id, repr(ex))
            sections.append(f"<section class='tab' id='{tid_}'><p class='r'>Falha ao montar este jogo: {e(repr(ex))}</p></section>")
            tabs.append(f"<button data-t='{tid_}'>{A} @ {H} {tip}</button>")
    lab = dict(PRELIMINAR="Preliminar", T30="Atualização T-30", T60="T-60 · análise completa", T15="Conferência final T-15").get(mode, mode)
    n_out = int((status.status.str.lower() == "out").sum()) if status is not None and len(status) else 0
    cnt = pd.Series([c["klass"] for c in classes]).value_counts().to_dict() if classes else {}
    forte = [x for x in round_cards if x[0] == "Convergência forte"]
    mod = [x for x in round_cards if x[0] == "Convergência moderada"]
    n_ident = cnt.get("Convergência forte", 0) + cnt.get("Convergência moderada", 0)
    round_picks.sort(key=lambda x: (not x[0], -x[1]))
    by_game = []
    for st_, gid_, hdr, h2h, tab_ in sorted(round_games, key=lambda x: x[0]):
        pk_ = [h for f_, c_, h, gg in round_picks if gg == gid_]
        h2h_txt = ("🆚 " + " · ".join(e(x.split(" — ")[0]) for x in h2h)) if h2h else "🆚 sem confronto direto na base"
        by_game.append(f"<div class='dg' style='margin-top:16px'><div style='font-size:16px'>{hdr} "
                       f"<a href='#{tab_}' onclick=\"document.querySelector('#tabs button[data-t={tab_}]').click();return false\" class='mu'>contexto do jogo ›</a></div>"
                       f"<div class='mu' style='margin-top:4px'>{h2h_txt}</div></div>"
                       + ("".join(pk_) or "<p class='mu'>Nenhum jogador selecionado neste jogo.</p>"))
    resumo = [f"<section class='tab' id='resumo'><div class='kpis'><div class='kpi'><b>{len(fx)}</b>jogos</div><div class='kpi'><b class='g'>{len(round_picks)}</b>jogadores selecionados</div></div>",
              "<p class='mu'>Cada cartão traz a linha, a odd teórica (1 ÷ probabilidade experimental do modelo) e, quando coletada, a odd da casa; a projeção; as últimas 10 atuações; "
              "como a defesa cede para a posição dele; e o porquê. ⭐ = sinais mais fortes. Toque no jogo (abas acima) para o contexto completo.</p>",
              "".join(by_game) or "<p>Nenhum jogo na rodada.</p>",
              "<details class='full'><summary>Ver detalhes da rodada (classes, alterações, entrega e método)</summary>",
              "<div class='band'><b>Como o resumo é montado.</b> Cada jogador (≥ 15 min/jogo) × métrica relevante recebe uma classe. "
              "Duas dimensões independentes recebem pontuação contínua: <b>individual</b> (magnitude da mudança ÷ 15% × intensidade absoluta × persistência nas últimas 10 atuações × parte que não é eficiência) "
              "e <b>adversário</b> (concessão contra a posição ÷ 8% × ranking × amostra; função vale metade). Força combinada = a menor das duas: <b>forte ≥ 1,00</b>, <b>moderada ≥ 0,50</b>. "
              "O ambiente coletivo e a média do V7.1 não somam pontos: o coletivo mede o mesmo que a concessão (correlação 0,85–0,92) e o V7.1 usa os mesmos minutos/volume/eficiência; "
              "o V7.1 entra só como coerência (incoerente impede ‘forte’). "
              "Cartões: todas as fortes primeiro, depois todas as moderadas, cada grupo por minutos na temporada; só jogadores de ≥ 20 min/jogo. "
              "Não há cota por jogo: jogo sem convergência fica sem cartão. Direção, sustentação e risco são dimensões separadas e descritivas, não probabilidades.</div>",
              "<div class='tw'><table><thead><tr><th>Classe</th><th class='n'>Leituras</th></tr></thead><tbody>"
              + "".join(f"<tr><td>{e(k)}</td><td class='n'>{cnt.get(k, 0)}</td></tr>" for k in D_.CLASSES) + "</tbody></table></div>"]
    chg = changes_since_preliminary(out_dir, meta, mode, classes, status, fx, fx_all, now)
    if chg:
        labs = dict(disp="Mudança real de disponibilidade", proj="Alteração de projeção", klass="Alteração de classificação",
                    scope="Partida fora do escopo atual", pend="Partida ainda não processada neste lote")
        resumo.append("<h3>Alterações desde a análise da manhã</h3><p class='mu'>" + e(chg["head"]) + "</p>"
                      + "".join(f"<details{' open' if k in ('disp', 'klass') else ''}><summary>{e(lab_)} ({len(chg['groups'].get(k, []))})</summary><ul>"
                                + ("".join(f"<li>{e(x)}</li>" for x in chg["groups"].get(k, [])) or "<li>Nenhuma.</li>") + "</ul></details>" for k, lab_ in labs.items()))
    resumo.append(delivery_table(fx, fx_all, meta, now, mode, status, sla))
    hid_f = cnt.get("Convergência forte", 0) - len(forte)
    hid_m = cnt.get("Convergência moderada", 0) - len(mod)
    resumo.append(f"<h3>Destaques prioritários · convergência forte ({len(forte)})</h3>"
                  + (f"<p class='mu'>+{hid_f} de jogador(es) com &lt; 20 min/jogo, listada(s) na aba do jogo.</p>" if hid_f > 0 else ""))
    resumo += [f"<div class='mu'>{e(gm)}</div>{h}" for _, _, h, gm in forte] or ["<p>Nenhuma convergência forte na rodada.</p>"]
    resumo.append(f"<details open><summary>Destaques secundários · convergência moderada ({len(mod)})</summary>"
                  + (f"<p class='mu'>+{hid_m} de jogador(es) com &lt; 20 min/jogo, listada(s) na aba do jogo.</p>" if hid_m > 0 else "")
                  + ("".join(f"<div class='mu'>{e(gm)}</div>{h}" for _, _, h, gm in mod) or "<p>Nenhuma.</p>") + "</details>")
    for k in ("Sinais em conflito", "Cenário condicionado à disponibilidade"):
        items = [c for c in classes if c["klass"] == k]
        resumo.append(f"<details><summary>{e(k)} ({len(items)})</summary><ul>" + "".join(
            f"<li>{e(c['player'])} ({e(c['team'])}, {e(c['game'])}) · {e(ML[c['metric']])}: {e(c['why'].replace(' | ', '; '))}</li>" for c in items) + "</ul></details>")
    resumo.append("<details><summary>Probabilidade experimental do modelo e odd teórica de equilíbrio: método e limites</summary><ul>"
                  "<li><b>Método (o congelado do V7.1, por métrica):</b> pontos usam a <b>distribuição empírica do resíduo por faixa de projeção</b>; rebotes, assistências e cestas de 3 usam "
                  "<b>binomial negativa</b> com dispersão por faixa. As duas são refeitas com o código e os dados da própria execução (ops/v71_probs.py) e conferidas contra a média e a "
                  "mediana registradas; se não baterem, o jogador fica sem probabilidade (nunca outro método no lugar). "
                  "A probabilidade experimental é a massa acima (Over) ou abaixo (Under) da linha. Odd teórica de equilíbrio = 1 ÷ probabilidade, arredondada para cima. "
                  "Só aparecem linhas com probabilidade entre 55% e 85% e odd teórica ≥ 1,50 (na prática, probabilidade até ~66%), e só em convergências.</li>"
                  "<li>A probabilidade ainda está em validação prospectiva; pode haver erro de calibração. A calibração medida para um método (empírico ou binomial negativa) não vale para o outro.</li>"
                  "<li>É condicional à participação do jogador (não inclui o risco de ele não jogar ou sair cedo).</li>"
                  "<li>Uma odd teórica não comprova vantagem real e não é recomendação de aposta.</li>"
                  "<li>O modelo não incorpora automaticamente os riscos contextuais listados nos cartões.</li>"
                  "<li>Nenhuma linha ou odd de casa entra no cálculo; a análise estatística é independente do mercado.</li></ul></details>")
    resumo.append("</details></section>")
    first = fx.iloc[0] if len(fx) else None
    head = (f"<title>BDH {meta['target_date']} {lab}</title><meta name='claude:viewport-fit-sides' content='cover'><style>{CSS}{DV.CSS}{DV.SEARCH_CSS}</style><div class='wrap'>"
            f"<h1>NBA – {lab} – {pd.Timestamp(meta['target_date']):%d/%m/%Y}</h1>"
            f"<div class='mu'>{len(fx)} jogos · gerada às {now.tz_convert(SP):%Hh%M} (Brasília) · base até {e(mx.hist_max)} · {n_out} fora no boletim"
            + (f" · 1º jogo {ABBR[int(first.away_team_id)]} @ {ABBR[int(first.home_team_id)]} {first.start_utc.tz_convert(SP):%Hh%M}" if first is not None else "") + "</div>"
            "<details><summary>Como ler</summary><ul>"
            "<li>Cada aba abre com o essencial: campanha, posição, sequência, odds do jogo, desfalques e contexto; depois os jogadores selecionados. "
            "A análise completa (A–I) e a matemática ficam em ‘Ver detalhes’.</li>"
            "<li>Na análise completa, cada jogo segue A → I: informações gerais, disponibilidade, produção × concessão coletiva, características do confronto, análise individual, "
            "histórico comparável, projeções, síntese e rastreabilidade.</li>"
            "<li><b>Cartão</b>: classe, direção e sustentação separadas; ‘Por quê’ mostra cada sinal; caixas coloridas são riscos contextuais (não reduzem a projeção).</li>"
            "<li><b>Linha cinza</b>: L10 do time jogo a jogo (– = não jogou) · L5 e temporada · minutos · origem da mudança · defesa adversária contra a posição G/F/C "
            "(▲▲ 1º–5º que mais cede … ▼▼ 26º–30º) · V3, média e mediana V7.1 com intervalo 10–90%.</li>"
            "<li>Confiabilidade testada: defesa no geral é estável; por posição, moderada; por função, fraca; ‘adversários semelhantes’ e ‘varia com a defesa’ não previram o jogo seguinte. "
            "Nada disso altera as projeções.</li></ul></details>"
            "<nav class='tabs' id='tabs'><button data-t='resumo'>Resumo</button><button data-t='busca'>🔎 Buscar jogador</button>" + "".join(tabs) + "<!--BDH:TABS_END--></nav>")
    foot = (f"<footer><b>Limitações:</b> posições G/F/C listadas pela ESPN e casadas por nome único ({mx.pos_cov.get('matched', 0)} de {mx.pos_cov.get('roster', 0)}), com {mx.pos_cov.get('adjusted', 0)} grandes ajustados para a posição de jogo (F ↔ C pelo perfil da temporada); PG/SG/SF/PF/C oficiais indisponíveis; "
            "funções são proxies estatísticos; sem escalações confirmadas; sem tracking; ausência no boletim não confirma disponibilidade.<br><b>Fontes:</b> basketball-data.billmill.org (estatísticas), "
            "ESPN (calendário, rosters), official.nba.com (boletim), nba_api (nomes). "
            f"Motor V3 + V7.1 congelado <code>{e(str(meta.get('git_sha'))[:7])}</code> · registro {e(meta.get('run_id'))}.</footer></div>")
    js = ("<script>(function(){var b=[].slice.call(document.querySelectorAll('#tabs button')),s=[].slice.call(document.querySelectorAll('.tab'));"
          "function show(id){if(!document.getElementById(id))id='resumo';s.forEach(function(x){x.classList.toggle('on',x.id===id)});b.forEach(function(x){x.classList.toggle('on',x.dataset.t===id)});window.scrollTo(0,0)}"
          "b.forEach(function(x){x.onclick=function(){show(x.dataset.t);history.replaceState(null,'','#'+x.dataset.t)}});show(location.hash.slice(1)||'resumo');"
          "[].forEach.call(document.querySelectorAll('.mt'),function(bar){var g=bar.dataset.g;[].forEach.call(bar.querySelectorAll('button'),function(btn){btn.onclick=function(){"
          "[].forEach.call(bar.querySelectorAll('button'),function(z){z.classList.toggle('on',z===btn)});"
          "[].forEach.call(document.querySelectorAll(\".tw[data-g='\"+g+\"']\"),function(t){t.hidden=t.dataset.m!==btn.dataset.m})}})});"
          "[].forEach.call(document.querySelectorAll('table.sort th'),function(th,i){th.onclick=function(){var t=th.closest('table'),tb=t.tBodies[0],k=[].indexOf.call(th.parentNode.children,th),"
          "d=th.dataset.d==='1'?-1:1;th.dataset.d=d===1?'1':'0';var r=[].slice.call(tb.rows);r.sort(function(a,b){var x=a.cells[k],y=b.cells[k],"
          "u=x.dataset.v,v=y.dataset.v;if(u!==undefined&&v!==undefined){u=u===''?-1e9:+u;v=v===''?-1e9:+v;return d*(v-u)}return d*x.textContent.localeCompare(y.textContent)});"
          "r.forEach(function(z){tb.appendChild(z)})}});})();</script>")
    busca = DV.search_tab(DV.search_data(proj, dist, mx.nm, ABBR, fx))
    page = head + "".join(resumo) + busca + "".join(sections) + "<!--BDH:SECTIONS_END-->" + foot + js
    raw = DV.latest_raw(out_dir, meta["target_date"]) if out_dir is not None else None
    if raw is not None:
        page = DV.fill_odds(page, raw)
    return page, fails, legs, classes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--rec-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--rosters", help="CSV team,name,pos (ESPN); sem ele, busca na ESPN")
    ap.add_argument("--all-games", action="store_true", help="inclui jogos já iniciados (só para revisão; nunca como registro pré-jogo)")
    ap.add_argument("--window-min", type=int, default=0, help="só jogos que começam nos próximos N minutos (0 = todos)")
    ap.add_argument("--mode", default="PRELIMINAR")
    ap.add_argument("--dist", help="CSV de ops/v71_probs.py (distribuições congeladas do V7.1); sem ele, sem probabilidade")
    ap.add_argument("--sla", help="records/ops/<data>/sla_scheduler.csv (opcional)")
    z = ap.parse_args()
    rec = Path(z.rec_dir)
    meta = json.loads((rec / "manifest.json").read_text())
    import matchup_detail as D_
    meta["_proj_hash"] = D_.file_hash(rec / "shadow_projections.csv")
    meta["_status_hash"] = D_.file_hash(rec / "status_pre_jogo.csv")
    proj = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str})
    scen = pd.read_csv(rec / "shadow_scenarios.csv", dtype={"game_id": str}) if (rec / "shadow_scenarios.csv").exists() else None
    status = pd.read_csv(rec / "status_pre_jogo.csv") if (rec / "status_pre_jogo.csv").exists() else None
    fx = pd.read_csv(rec / "fixtures.csv", dtype={"game_id": str})
    fx["start_utc"] = pd.to_datetime(fx.start_utc, utc=True)
    fx_all = fx.copy()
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
    praw, traw = pd.read_parquet(z.players), pd.read_parquet(z.teams)
    mx = M.Matchup(praw, traw, meta["target_date"], names, ros)
    mx.p_all = M.prep(praw, traw, meta["target_date"])[0][["player_id", "game_id", "mins"]]
    # posição de jogo HOJE: a concessão histórica usa a posição da temporada; o jogador de hoje usa a do jogo, com os desfalques do boletim
    outs = set(status[status.status.astype(str).str.lower() == "out"].player_id.astype(int)) if status is not None and len(status) else set()
    mx.pos_today, ch_today = M.play_positions(mx.q, mx.season, mx.pos_espn, out_today=outs)
    mx.pos_today_note = {c[0]: "pivô interior do time está fora hoje" for c in mx.pos_changes if c[0] not in {x[0] for x in ch_today}}
    mx.pos_cov["today_reverted"] = len(mx.pos_today_note)
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    path = out / f"BDH_{meta['target_date']}_{z.mode}_CONFRONTO_{now:%Y%m%dT%H%M%SZ}.html"
    sla = None
    if z.sla and Path(z.sla).exists():
        sla = pd.read_csv(z.sla)
    page, fails, legs, classes = build_page(mx, fx, proj, meta, now, status, scen, z.mode, out_dir=out, dist=D_.load_dist(z.dist), fx_all=fx_all, sla=sla)
    path.write_text(disp(page), encoding="utf-8")   # rótulos de exibição (labels.py)
    write_records(out, meta, z.mode, now, legs, classes)
    print(json.dumps(dict(file=str(path), games=len(fx), failures=fails, positions=mx.pos_cov, selections=len(legs), readings=len(classes))))
    if fails:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
