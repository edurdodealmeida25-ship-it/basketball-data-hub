"""BDH — auditoria na estrutura do potencial (pedido do Eduardo em 01/12, §11–§17, §21–§23).

Acrescenta à auditoria aprofundada (ops/audit_deep.py, que continua igual) os blocos:
  1. Resultado geral com dependência (independência × dependência total dentro do jogo) — §17.
  2. Potencial coletivo esperado × realizado, por equipe e total — §11.
  3. Produção × concessão: o cenário lido antes do jogo se confirmou? — §12.
  4. Distribuição das oportunidades: participação esperada × realizada, quem entrou sem projeção — §9, §10.
  5/6. Decomposição de cada seleção em ambiente, minutos, participação e eficiência (Shapley, em unidades da métrica),
     contexto, variabilidade e qualidade do acerto/erro — §13–§16.
  7. Hipóteses H9–H16 (prospectivas; definição e critério em docs/POTENCIAL.md) — §22.
  8. Operação por jogo (edições, último registro válido, boletim) — §23.

Regras: compara só com o que foi GRAVADO antes do jogo (*_POTENCIAL_*.csv com geração anterior ao início). Sem registro,
a comparação aparece como "referência histórica (reconstruída) × realizado", nunca como projeção registrada (§11).
Participação em rebotes/assistências é proxy calculada com a própria produção (§14): fica rotulada e não vira "causa".
"""
import itertools
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import potential as PT

SP = ZoneInfo("America/Sao_Paulo")
ABBR = PT.ABBR
e, fmt = PT.e, PT.fmt
STATUS = PT.STATUS_LBL
THR = dict(pts=2.0, reb=1.0, ast=1.0, fg3m=0.5)          # contribuição mínima (unidades da métrica) para citar um componente
MLBL = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
AUDIT_IND = ["poss", "pace", "fga", "fgm", "fg_pct", "fg2_pct", "fg3_pct", "fg3a", "miss", "reb_avail", "oreb", "dreb", "ast", "ast_rate",
             "pts", "fta", "tov"]
COMP_LBL = dict(ambiente="Ambiente coletivo", ambiente_fga="Arremessos dos companheiros (FGA)", ambiente_fg="Conversão dos companheiros (FG%)",
                minutos="Minutos", participacao="Participação", eficiencia="Eficiência")
# natureza da evidência de cada componente (§14/§15)
COMP_KIND = dict(ambiente="medido", ambiente_fga="medido", ambiente_fg="medido", minutos="medido",
                 participacao=dict(pts="medido: parcela dos arremessos", fg3m="medido: parcela das tentativas de 3",
                                   reb="proxy da produção (não é Rebound Chances)", ast="proxy da produção (não é Potential Assists)"),
                 eficiencia="medido")
# validação retrospectiva do esperado coletivo (docs/POTENCIAL.md): correlação esperado × realizado por equipe-jogo
BACKTEST = dict(poss=(0.46, 0.30), fga=(0.32, 0.25), fgm=(0.34, 0.31), miss=(0.24, 0.19), fg_pct=(0.28, 0.24), fg3_pct=(0.07, -0.04),
                fg3a=(0.58, 0.50), fg3m=(0.37, 0.25), reb_avail=(0.23, 0.12), oreb=(0.28, 0.15), ast=(0.42, 0.33), fta=(0.34, 0.29),
                tov=(0.35, 0.34), stl=(0.29, 0.19), blk=(0.28, 0.18), pf=(0.32, 0.29), pts=(0.38, 0.31))


# ------------------------------------------------------------------ esperado registrado ou reconstruído

def pname(names, pid):
    """Nome do jogador; quem ainda não está no registro de nomes aparece identificado, não como um número solto."""
    return names.get(int(pid)) or f"jogador sem nome no registro (id {int(pid)})"

def fixtures(records, day):
    fx = {}
    for f in sorted((Path(records) / "prospective" / day).glob("*/fixtures.csv")):
        for r in pd.read_csv(f).itertuples():
            fx[str(r.game_id)] = dict(home=int(r.home_team_id), away=int(r.away_team_id), start=pd.Timestamp(r.start_utc))
    return fx


def registered(records, day, gid, start):
    """Última linha de potencial gravada ANTES do início do jogo (qualquer edição). None se não houver."""
    rep = Path(records) / "reports" / day
    best = None
    for f in sorted(rep.glob(f"BDH_{day}_*_POTENCIAL_*.csv"), key=lambda q: q.stem.rsplit("_", 1)[-1]):
        st = pd.Timestamp(f.stem.rsplit("_", 1)[-1])
        if st.tzinfo is None:
            st = st.tz_localize("UTC")
        if st < start:
            x = pd.read_csv(f, dtype={"game_id": str})
            x = x[x.game_id == gid]
            if len(x):
                best = (f.name, x)
    return best


def expectations(records, day, gid, info, g, lg, lgt):
    reg = registered(records, day, gid, info["start"])
    if reg:
        name, x = reg
        exp = {}
        for r in x.itertuples():
            key = "total" if r.side == "total" else int(float(r.team_id))
            exp.setdefault(key, {})[r.metric] = float(r.expected)
            exp.setdefault(("klass", key), {})[r.metric] = r.klass
        return dict(origin="registrado", source=name, exp=exp, pot=None)
    pot = PT.game_potential(g, lg, info["home"], info["away"], day, lgt)
    exp = {info["home"]: pot["val"][info["home"]], info["away"]: pot["val"][info["away"]], "total": pot["total"]}
    for r in pot["table"].itertuples():
        key = "total" if r.side == "total" else int(r.team_id)
        exp.setdefault(("klass", key), {})[r.metric] = r.klass
    return dict(origin="reconstruído", source="reconstrução retrospectiva com dados até a véspera (não registrada antes do jogo)", exp=exp, pot=pot)


def realized(g, day, home, away):
    d = g[(g.game_date == pd.Timestamp(day)) & (g.team_id.isin([home, away]))]
    out = {}
    for r in d.itertuples():
        R = PT.realized_table(d[d.team_id == r.team_id])
        out[int(r.team_id)] = {k: float(v[0]) for k, v in R.items()}
        out[int(r.team_id)]["glen"] = float(r.glen)
        out[int(r.team_id)]["reb"] = float(r.reb)
    if len(out) == 2:
        a, b = out[home], out[away]
        tot = {k: a[k] + b[k] for k in a if k not in ("poss", "pace", "glen") and not PT.IND.get(k, ("", 0, False))[2] and k != "ortg"}
        tot["poss"], tot["pace"] = (a["poss"] + b["poss"]) / 2, (a["pace"] + b["pace"]) / 2
        fga = a["fga"] + b["fga"]
        tot["fg_pct"] = (a["fgm"] + b["fgm"]) / fga
        tot["fg3_pct"] = (a["fg3m"] + b["fg3m"]) / (a["fg3a"] + b["fg3a"])
        tot["ast_rate"] = tot["ast"] / (a["fgm"] + b["fgm"])
        tot["reb_total"] = a["reb"] + b["reb"]
        out["total"] = tot
    return out


# ------------------------------------------------------------------ decomposição (Shapley exato sobre o produto dos componentes)
def shapley(ref, act):
    """ref/act: dict componente -> valor. Retorna contribuição de cada componente para prod(act) − prod(ref), soma exata."""
    keys = list(ref)
    n = len(keys)
    contrib = dict.fromkeys(keys, 0.0)
    perms = list(itertools.permutations(keys))
    for perm in perms:
        cur = dict(ref)
        val = float(np.prod([cur[k] for k in keys]))
        for k in perm:
            cur[k] = act[k]
            nv = float(np.prod([cur[k2] for k2 in keys]))
            contrib[k] += (nv - val) / len(perms)
            val = nv
    return contrib


def player_ref(p, t, pid, day, n=10):
    """Referência do jogador nas últimas n atuações antes da rodada, em relação ao time nesses mesmos jogos."""
    h = p[(p.player_id == pid) & (p.game_date < pd.Timestamp(day)) & (p.mins > 0)].sort_values("game_date").tail(n)
    if h.empty:
        return None
    tm = t.set_index(["game_id", "team_id"]).loc[list(zip(h.game_id, h.team_id))]
    glen = tm["min"].astype(float).clip(lower=48).sum()
    on = h.mins.sum() / glen
    tsa_p, tsa_t = (h.fga + 0.44 * h.fta).sum(), (tm.fga + 0.44 * tm.fta).sum()
    # rebotes do jogo (dos dois times) nesses jogos
    opp = t.set_index(["game_id", "team_id"])
    reb_game = sum(float(opp.loc[(gid, tid)].reb) + float(t[(t.game_id == gid) & (t.team_id != tid)].reb.iloc[0]) for gid, tid in zip(h.game_id, h.team_id))
    return dict(n=len(h), min=h.mins.mean(),
                pts=dict(part=(tsa_p / tsa_t) / on if tsa_t and on else np.nan, eff=h.pts.sum() / tsa_p if tsa_p else np.nan),
                fg3m=dict(part=(h.fg3a.sum() / tm.fg3a.sum()) / on if tm.fg3a.sum() and on else np.nan,
                          eff=h.fg3m.sum() / h.fg3a.sum() if h.fg3a.sum() else np.nan),
                reb=dict(part=(h.reb.sum() / reb_game) / on if reb_game and on else np.nan,
                         oreb=h.oreb.sum() / max(1, h.mins.sum()), dreb=h.dreb.sum() / max(1, h.mins.sum())),
                ast=dict(part=(h.ast.sum() / (tm.fgm.sum() - h.fgm.sum())) / on if (tm.fgm.sum() - h.fgm.sum()) and on else np.nan),
                fga_pm=h.fga.sum() / h.mins.sum(), fgm_pm=h.fgm.sum() / h.mins.sum(),
                fga=h.fga.mean(), usg=h.usg_pct.mean() if "usg_pct" in h else np.nan, ast_pct=h.ast_pct.mean() if "ast_pct" in h else np.nan,
                reb_pct=h.reb_pct.mean() if "reb_pct" in h else np.nan, ts=h.pts.sum() / (2 * tsa_p) if tsa_p else np.nan,
                reb_game=reb_game / len(h), fga_team=tm.fga.mean(), ast_l10=h.ast.mean(), reb_l10=h.reb.mean(), pts_l10=h.pts.mean())


def decompose(metric, ref_env, M_ref, pref, box, team_real, game_real):
    """Componentes de referência e realizados. Produto = valor da métrica. Devolve (ref, act, contribuições)."""
    L_act = team_real["glen"]
    M_act = float(box.mins)
    on_ref, on_act = M_ref / 48.0, M_act / L_act
    if metric == "pts":
        env_r, env_a = ref_env["fga"] + 0.44 * ref_env["fta"], team_real["fga"] + 0.44 * team_real["fta"]
        tsa = box.fga + 0.44 * box.fta
        part_a = (tsa / env_a) / on_act if on_act else 0.0
        eff_a = box.pts / tsa if tsa else pref["pts"]["eff"]
        ref = dict(ambiente=env_r, minutos=on_ref, participacao=pref["pts"]["part"], eficiencia=pref["pts"]["eff"])
        act = dict(ambiente=env_a, minutos=on_act, participacao=part_a, eficiencia=eff_a)
    elif metric == "fg3m":
        env_r, env_a = ref_env["fg3a"], team_real["fg3a"]
        part_a = (box.fg3a / env_a) / on_act if on_act and env_a else 0.0
        eff_a = box.fg3m / box.fg3a if box.fg3a else pref["fg3m"]["eff"]
        ref = dict(ambiente=env_r, minutos=on_ref, participacao=pref["fg3m"]["part"], eficiencia=pref["fg3m"]["eff"])
        act = dict(ambiente=env_a, minutos=on_act, participacao=part_a, eficiencia=eff_a)
    elif metric == "reb":
        env_r, env_a = ref_env["reb_game"], game_real
        ref = dict(ambiente=env_r, minutos=on_ref, participacao=pref["reb"]["part"])
        act = dict(ambiente=env_a, minutos=on_act, participacao=(box.reb / env_a) / on_act if on_act and env_a else 0.0)
    elif metric == "ast":
        # refinamento 9: o denominador é a cesta dos COMPANHEIROS (o jogador não assiste a si mesmo)
        mf = M_ref * pref["fga_pm"]
        mm = M_ref * pref["fgm_pm"]
        tfga_r = ref_env["fga"] - mf
        tfg_r = (ref_env["fga"] * ref_env["fg_pct"] - mm) / tfga_r if tfga_r > 0 else np.nan
        tfga_a = team_real["fga"] - box.fga
        tfgm_a = team_real["fgm"] - box.fgm
        ref = dict(ambiente_fga=tfga_r, ambiente_fg=tfg_r, minutos=on_ref, participacao=pref["ast"]["part"])
        act = dict(ambiente_fga=tfga_a, ambiente_fg=tfgm_a / tfga_a if tfga_a else np.nan, minutos=on_act,
                   participacao=(box.ast / tfgm_a) / on_act if on_act and tfgm_a else 0.0)
    else:
        return None
    if any(not np.isfinite(v) for v in list(ref.values()) + list(act.values())):
        return None
    return ref, act, shapley(ref, act)


def interval_for(rec_dir, pid, metric):
    if rec_dir is None or not (Path(rec_dir) / "shadow_projections.csv").exists():
        return None
    sp = pd.read_csv(Path(rec_dir) / "shadow_projections.csv")
    sp = sp[sp.player_id == pid]
    if sp.empty or f"p10_{metric}" not in sp.columns:
        return None
    r = sp.iloc[0]
    return float(r[f"p10_{metric}"]), float(r[f"p90_{metric}"])


CTX = ("minutos", "ambiente", "ambiente_fga", "ambiente_fg")


def judge(r, contrib, flags, interval):
    """§15/§16 + refinamento 7: todos os fatores ordenados por contribuição, com a qualidade da evidência; o cenário só conta como
    confirmado quando minutos e ambiente juntos não desviaram contra a seleção (soma contra < metade do limiar)."""
    s = 1 if r.side == "Over" else -1
    thr = THR[r.metric]
    tot = sum(abs(v) for v in contrib.values()) or 1.0
    factors = []
    for k, v in sorted(contrib.items(), key=lambda kv: -abs(kv[1])):
        kind = COMP_KIND[k][r.metric] if isinstance(COMP_KIND[k], dict) else COMP_KIND[k]
        level = "Fator observado e documentado" if kind.startswith("medido") else "Fator associado (proxy)"
        size = "relevante" if abs(v) >= thr else ("secundário" if abs(v) >= 0.5 * thr else "desprezível")
        factors.append(dict(comp=k, v=v, against=v * s < 0, level=level, kind=kind, size=size, share=abs(v) / tot))
    within = interval is not None and interval[0] <= r.real <= interval[1]
    ctx_against = -sum(v * s for k, v in contrib.items() if k in CTX and v * s < 0)
    ctx_moved = sum(abs(v) for k, v in contrib.items() if k in CTX)
    bad = [f for f in factors if f["against"] and f["size"] != "desprezível"]
    if r.resultado == "bateu":
        clean = ctx_moved < 0.5 * thr and not [f for f in bad if f["size"] == "relevante"] and not flags
        if clean:
            q = "Acerto com cenário previsto confirmado"
        elif ctx_against < 0.5 * thr and not [f for f in bad if f["size"] == "relevante"] and not flags:
            q = "Acerto com cenário diferente a favor"      # o cenário mudou, mas a favor da seleção (ex.: Poeltl, 02/12)
        else:
            q = "Acerto com cenário diferente contra"       # bateu mesmo com fatores relevantes contra
    elif r.resultado == "não bateu":
        if ctx_against >= 0.5 * thr or flags:
            q = "Erro associado à mudança de contexto"
        elif bad or within:
            q = "Erro com cenário previsto confirmado"
        else:
            q = "Resultado inconclusivo"
    else:
        q = "Resultado inconclusivo"
    if r.resultado == "não bateu" and not bad:
        cause = "Variabilidade compatível com a projeção" if within else "Causa não identificada"
    else:
        cause = "; ".join(f"{COMP_LBL[f['comp']]} {'contra' if f['against'] else 'a favor'} {f['v']:+.1f} ({fmt(100 * f['share'], 0)}% · {f['size']} · {f['level'].lower()})".replace(".", ",", 1)
                          for f in factors if f["size"] != "desprezível") or "—"
    return dict(factors=factors, within=within, quality=q, cause=cause, ctx_against=ctx_against)


def order_range(ref, act):
    """Refinamento 5: quanto a contribuição de cada componente muda conforme a ordem de substituição (mínimo e máximo entre as ordens)."""
    keys = list(ref)
    lo, hi = {k: np.inf for k in keys}, {k: -np.inf for k in keys}
    for perm in itertools.permutations(keys):
        cur = dict(ref)
        val = float(np.prod([cur[k] for k in keys]))
        for k in perm:
            cur[k] = act[k]
            nv = float(np.prod([cur[k2] for k2 in keys]))
            lo[k], hi[k] = min(lo[k], nv - val), max(hi[k], nv - val)
            val = nv
    return {k: (lo[k], hi[k]) for k in keys}


# ------------------------------------------------------------------ dependência (§17)
def poisson_binomial(ps, k):
    dist = np.zeros(len(ps) + 1)
    dist[0] = 1.0
    for p in ps:
        dist[1:] = dist[1:] * (1 - p) + dist[:-1] * p
        dist[0] *= (1 - p)
    return float(dist[: k + 1].sum())


def dependence(g):
    j = g[g.resultado.isin(["bateu", "não bateu"])]
    if j.empty:
        return None
    hits = int((j.resultado == "bateu").sum())
    p_ind = poisson_binomial(list(j.chance), hits)
    # dependência total dentro do jogo: cada jogo vale uma unidade (proporção de acertos ~ chance média do jogo)
    games = j.groupby("game").agg(n=("chance", "size"), hits=("resultado", lambda s: int((s == "bateu").sum())), exp=("chance", "sum"))
    below = int((games.hits < games.exp).sum())
    # p sob dependência total: simula cada jogo como um único sorteio (todos acertam ou erram juntos) — limite conservador
    rng = np.random.default_rng(7)
    sims = rng.random((20000, len(games))) < (games.exp / games.n).values
    sim_hits = (sims * games.n.values).sum(axis=1)
    p_dep = float((sim_hits <= hits).mean())
    players = j.groupby("player").size()
    return dict(n=len(j), hits=hits, exp=float(j.chance.sum()), p_ind=p_ind, p_dep=p_dep, n_games=len(games), below=below,
                multi_player=int((players > 1).sum()), games=games)


# ------------------------------------------------------------------ montagem
def build_blocks(g, day, records, players, teams, names, now=None, case_game=None):
    """Devolve (html dos blocos, linhas por seleção, linhas de hipóteses H9–H16)."""
    p, t = PT.load(players, teams)
    G = PT.team_games(t)
    pre = G[G.game_date < pd.Timestamp(day)]
    lg, lgt = PT.League(pre), PT.league_team_table(pre, day)
    fx = fixtures(records, day)
    import audit_deep as AD
    rep = Path(records) / "reports" / day
    H, rows = [], []
    E, R = {}, {}
    for gid, info in fx.items():
        try:
            E[gid] = expectations(records, day, gid, info, pre, lg, lgt)
            R[gid] = realized(G, day, info["home"], info["away"])
        except Exception as ex:   # noqa: BLE001
            print(f"::warning::potencial {gid}: {ex!r}")
    act = p[p.game_date == pd.Timestamp(day)]

    # ---------- bloco 1: resultado geral + dependência
    dep = dependence(g) if g is not None and len(g) else None
    b1 = ["<h2 id='p1'>Bloco 1 · Resultado geral e dependência entre seleções</h2>"]
    if dep:
        b1.append(f"<p><b>{dep['hits']} acertos em {dep['n']}</b> (esperado {fmt(dep['exp'])}). Probabilidade de {dep['hits']} ou menos: "
                  f"cerca de <b>{fmt(100 * dep['p_ind'], 0)}%</b> num cenário em que as seleções fossem independentes, e cerca de <b>{fmt(100 * dep['p_dep'], 0)}%</b> num cenário "
                  f"extremo em que tudo dentro do mesmo jogo acerta ou erra junto. {dep['below']} de {dep['n_games']} jogos ficaram abaixo do "
                  f"esperado; {dep['multi_player']} jogador(es) com mais de uma seleção (pontos e rebotes do mesmo atleta dependem dos mesmos minutos).</p>"
                  "<p class='mu'>Os dois números são cenários ilustrativos, não limites matemáticos comprovados: a correlação real entre seleções do mesmo jogo "
                  "e do mesmo jogador não é conhecida. Com uma rodada, nenhum dos dois comprova falha estrutural: as hipóteses seguem em acompanhamento. "
                  "A análise agrupada por jogo e por rodada passa a valer quando houver ao menos 10 rodadas.</p>")
    else:
        b1.append("<p class='mu'>Sem seleções conferidas nesta rodada.</p>")

    # ---------- bloco 2: potencial esperado × realizado
    b2 = ["<h2 id='p2'>Bloco 2 · Potencial coletivo esperado × realizado</h2>"]
    for gid, info in sorted(fx.items(), key=lambda kv: kv[1]["start"]):
        if gid not in E or "total" not in R.get(gid, {}):
            continue
        h, a = info["home"], info["away"]
        ex, rl = E[gid], R[gid]
        lab = "Esperado pré-jogo" if ex["origin"] == "registrado" else "Referência histórica (reconstruída)"
        trs = []
        for k in AUDIT_IND:
            nm, d, pct = PT.IND[k]
            cells = []
            for key in (a, h, "total"):
                x = ex["exp"].get(key, {}).get(k, np.nan)
                y = rl[key].get(k, np.nan)
                diff = y - x if np.isfinite(x) and np.isfinite(y) else np.nan
                sd = lg.game_sd.get(k, np.nan) * (math.sqrt(2) if key == "total" and not pct and k not in ("poss", "pace") else 1)
                mark = "" if not np.isfinite(diff) or not np.isfinite(sd) else (" ▲" if diff > sd else (" ▼" if diff < -sd else ""))
                dtxt = "—" if not np.isfinite(diff) else (("+" if diff > 0 else "") + (fmt(100 * diff, 1) + " p.p." if pct else fmt(diff, d)))
                cells.append(f"<td>{fmt(x, d, pct)}</td><td>{fmt(y, d, pct)}</td><td>{dtxt}{mark}</td>")
            trs.append(f"<tr><td>{e(nm)}</td>{''.join(cells)}</tr>")
        b2.append(f"<h3>{e(ABBR[a])} @ {e(ABBR[h])} <span class='mu'>· {e(lab)}</span></h3>"
                  f"<div class='ptw'><table class='pt'><tr><th></th><th colspan='3'>{e(ABBR[a])}</th><th colspan='3'>{e(ABBR[h])}</th><th colspan='3'>Jogo</th></tr>"
                  "<tr><th>Indicador</th>" + "<th>esp.</th><th>real</th><th>dif.</th>" * 3 + "</tr>" + "".join(trs) + "</table></div>"
                  f"<p class='mu'>Fonte do esperado: {e(ex['source'])}. ▲/▼ = diferença maior que um desvio padrão jogo a jogo da liga. "
                  f"Rebotes registrados no jogo: {fmt(rl['total'].get('reb_total'), 0)} (arremessos errados: {fmt(rl['total'].get('miss'), 0)}; nem todo erro vira rebote).</p>")
    b2.append("<p class='mu'>Confiabilidade do esperado coletivo no retrospecto (correlação esperado × realizado por equipe-jogo, 2025-26 · 2026-27): "
              + "; ".join(f"{PT.IND[k][0]} {fmt(v[0], 2)} · {fmt(v[1], 2)}" for k, v in BACKTEST.items() if k in PT.IND)
              + ". 3P% praticamente não se antecipa (≈ 0): o volume de três se antecipa, o aproveitamento não.</p>")

    # ---------- bloco 3: produção × concessão
    b3 = ["<h2 id='p3'>Bloco 3 · Produção × concessão: o cenário lido antes do jogo aconteceu?</h2>"]
    b3_cmp, b3_in = [], []
    for gid, info in sorted(fx.items(), key=lambda kv: kv[1]["start"]):
        if gid not in E or "total" not in R.get(gid, {}):
            continue
        h, a = info["home"], info["away"]
        pot = E[gid]["pot"] or PT.game_potential(pre, lg, h, a, day, lgt)
        lis = []
        for tid, oid in ((a, h), (h, a)):
            own, al = pot["ex"][tid]["own"], pot["ex"][oid]["al"]
            for k, kk, lab in (("reb_avail", None, "rebotes disponíveis nos erros próprios"), ("ast", "pg_ast", "assistências"), ("fg3a", "pg_fg3a", "tentativas de 3"),
                               ("pts", "pg_pts", "pontos"), ("fga", "pg_fga", "arremessos")):
                x = E[gid]["exp"].get(tid, {}).get(k, np.nan)
                y = R[gid][tid].get(k, np.nan)
                sd = lg.game_sd.get(k, np.nan)
                if not (np.isfinite(x) and np.isfinite(y)):
                    continue
                verdict = "dentro de 1 desvio" if abs(y - x) <= sd else ("acima de 1 desvio" if y > x else "abaixo de 1 desvio")
                base = own.get(kk, np.nan) if kk else np.nan
                hab = f"{ABBR[tid]} produz {fmt(base)}, {ABBR[oid]} cede {fmt(al.get(kk, np.nan))} · " if kk else ""
                cmp_ = ""
                if np.isfinite(base):
                    closer = abs(y - x) < abs(y - base)
                    b3_cmp.append(closer)
                    cmp_ = f" · {'esperado do BDH mais perto do real' if closer else 'média do time mais perto do real'} (média do time {fmt(base)})"
                b3_in.append(abs(y - x) <= sd)
                lis.append(f"<li><b>{e(ABBR[tid])} · {e(lab)}</b>: {e(hab)}esperado {fmt(x)} · real {fmt(y)} → <b>{e(verdict)}</b>{e(cmp_)}</li>")
        b3.append(f"<h3>{e(ABBR[a])} @ {e(ABBR[h])}</h3><ul class='mu'>{''.join(lis)}</ul>")
    if b3_in:
        b3.insert(1, f"<p><b>Resumo:</b> {sum(b3_in)} de {len(b3_in)} indicadores ({fmt(100 * sum(b3_in) / len(b3_in), 0)}%) ficaram dentro de 1 desvio do esperado. "
                     "Isso não é acerto de leitura: dentro de 1 desvio cabe cerca de 68% dos jogos por construção. "
                     + (f"O teste útil é contra a média da temporada do time: o esperado do BDH ficou mais perto do real em {sum(b3_cmp)} de {len(b3_cmp)} "
                        f"({fmt(100 * sum(b3_cmp) / len(b3_cmp), 0)}%)." if b3_cmp else "") + "</p>")
    b3.append("<p class='mu'>‘Dentro de 1 desvio’ = realizado a menos de um desvio padrão jogo a jogo do esperado; não é acerto de leitura. "
              "A comparação com a média da temporada do time (até a véspera) mostra se o esperado do BDH acrescentou algo. "
              "‘Rebotes disponíveis’ = rebotes registrados a partir dos erros (não o total de arremessos errados).</p>")

    # ---------- blocos 4–6: distribuição, projeção individual e diagnóstico por seleção
    b4 = ["<h2 id='p4'>Bloco 4 · Distribuição das oportunidades</h2>"]
    b5 = ["<h2 id='p5'>Blocos 5 e 6 · Projeção individual × realizado e diagnóstico</h2>",
          "<p class='mu'>Cada resultado = ambiente × fração dos minutos em quadra × participação × eficiência. A diferença entre a referência e o real é "
          "dividida entre os componentes pelo método de Shapley (média de todas as ordens de substituição): as parcelas somam exatamente a diferença e "
          "as interações são repartidas, então a maior variação percentual não é necessariamente a maior contribuição. Referência = esperado coletivo "
          "(registrado ou reconstruído) × minutos do V3 × participação e eficiência das últimas 10 atuações.</p>"]
    sel_rows = []
    gsel = g if g is not None else pd.DataFrame()
    shadow_cache = {}
    for gid, info in sorted(fx.items(), key=lambda kv: kv[1]["start"]):
        if gid not in E or "total" not in R.get(gid, {}):
            continue
        h, a = info["home"], info["away"]
        gname = f"{ABBR[a]}@{ABBR[h]}"
        # projeção usada pela última edição antes do início (registro preservado)
        rd = None
        for f in sorted((Path(records) / "prospective" / day).glob("*/shadow_projections.csv")):
            st = pd.Timestamp(f.parent.name).tz_localize("UTC") if pd.Timestamp(f.parent.name).tzinfo is None else pd.Timestamp(f.parent.name)
            if st < info["start"]:
                rd = f.parent
        sp = pd.read_csv(rd / "shadow_projections.csv", dtype={"game_id": str}) if rd else pd.DataFrame()
        sp = sp[sp.game_id == gid] if len(sp) else sp
        shadow_cache[gid] = rd
        ab = act[act.team_id.isin([h, a])]
        lis = []
        for tid in (a, h):
            team_act = ab[ab.team_id == tid]
            sh = PT.player_shares(p, t[t.game_date < pd.Timestamp(day)], tid, day)
            tr = R[gid][tid]
            proj_ids = set(sp[sp.team_id == tid].player_id.astype(int)) if len(sp) else set()
            trs = []
            for r in team_act.sort_values("mins", ascending=False).itertuples():
                if r.mins <= 0:
                    continue
                s = sh[sh.player_id == r.player_id]
                s = s.iloc[0] if len(s) else None
                v3 = sp[sp.player_id == r.player_id].v3_min.iloc[0] if len(sp) and (sp.player_id == r.player_id).any() else np.nan
                real_sh = dict(fga=r.fga / tr["fga"], reb=r.reb / tr["reb"] if tr.get("reb") else np.nan, ast=r.ast / tr["fgm"], fg3a=r.fg3a / tr["fg3a"] if tr["fg3a"] else np.nan)
                cells = "".join(f"<td>{fmt(100 * s[f'sh_{k}'], 0) if s is not None else '—'}→{fmt(100 * real_sh[k], 0)}</td>" for k in ("fga", "fg3a", "reb", "ast"))
                tag = "" if int(r.player_id) in proj_ids else " <span class='pc pc-conflito'>sem projeção</span>"
                trs.append(f"<tr><td>{e(pname(names, r.player_id))}{tag}</td><td>{fmt(v3, 0)}→{fmt(r.mins, 0)}</td>{cells}</tr>")
                if int(r.player_id) not in proj_ids and r.mins >= 10:
                    lis.append(f"{pname(names, r.player_id)} ({ABBR[tid]}) jogou {fmt(r.mins, 1)} min sem minutos projetados.")
            played = set(team_act[team_act.mins > 0].player_id.astype(int))
            known = []
            for r in (sp[(sp.team_id == tid)].itertuples() if len(sp) else []):
                if int(r.player_id) not in played and r.v3_min >= 10:
                    if r.status == "out":
                        known.append(pname(names, r.player_id))
                    else:
                        lis.append(f"{pname(names, r.player_id)} ({ABBR[tid]}) tinha {fmt(r.v3_min, 0)} min projetados e não jogou sem aviso de ‘fora’ no registro (status: {STATUS.get(r.status, r.status)}).")
            if known:
                lis.append(f"Ausências conhecidas de {ABBR[tid]} (fora no boletim; projeção original preservada): {', '.join(known)}.")
            b4.append(f"<details><summary>{e(gname)} · {e(ABBR[tid])}: participação esperada (L10) → realizada</summary><div class='ptw'><table class='pt'>"
                      "<tr><th>Jogador</th><th>Min V3→real</th><th>% FGA</th><th>% 3PA</th><th>% REB</th><th>% AST/cestas</th></tr>" + "".join(trs) + "</table></div></details>")
        if lis:
            b4.append(f"<p class='mu'><b>{e(gname)} — rotação fora do previsto:</b> " + " ".join(e(x) for x in lis) + "</p>")
        # seleções deste jogo
        gs = gsel[gsel.game_id.astype(str) == gid] if len(gsel) else gsel
        ex = E[gid]["exp"]
        for r in gs.itertuples():
            if r.metric not in THR:
                continue
            box = act[act.player_id == r.player_id]
            if box.empty or float(box.mins.iloc[0]) <= 0:
                sel_rows.append(dict(game=gname, player=r.player, metric=r.metric, side=r.side, line=r.line, real=r.real, resultado=r.resultado, quality="Não jogou"))
                continue
            box = box.iloc[0]
            tid = int(box.team_id)
            pref = player_ref(p, t, int(r.player_id), day)
            vrow = sp[sp.player_id == r.player_id] if len(sp) else pd.DataFrame()
            if pref is None or vrow.empty:
                continue
            M_ref = float(vrow.v3_min.iloc[0])
            env = dict(ex.get(tid, {}))
            env["reb_game"] = ex.get("total", {}).get("reb_avail", np.nan)
            dec = decompose(r.metric, env, M_ref, pref, box, R[gid][tid], R[gid]["total"]["reb_total"])
            if dec is None:
                continue
            ref, actv, contrib = dec
            x_ref = float(np.prod(list(ref.values())))
            proj = float(vrow[f"dec_mean_{r.metric}"].iloc[0]) if f"dec_mean_{r.metric}" in vrow else np.nan
            flags = []
            oid = info["away"] if tid == info["home"] else info["home"]
            if R[gid][tid]["glen"] > 48:
                flags.append("prorrogação")
            margin = R[gid][tid]["pts"] - R[gid][oid]["pts"]
            if abs(margin) >= 20:
                flags.append(f"placar elástico ({int(R[gid][tid]['pts'])}–{int(R[gid][oid]['pts'])})")
            if box.pf >= 5:
                flags.append(f"{int(box.pf)} faltas")
            iv = interval_for(rd, int(r.player_id), r.metric)
            jd = judge(r, contrib, flags, iv)
            orng = order_range(ref, actv)
            sel_rows.append(dict(game=gname, player=r.player, player_id=int(r.player_id), team=ABBR[tid], metric=r.metric, side=r.side, line=r.line, real=r.real,
                                 resultado=r.resultado, chance=r.chance, proj=proj, x_ref=x_ref, min_ref=M_ref, min_act=float(box.mins),
                                 **{f"c_{k}": v for k, v in contrib.items()}, **{f"ref_{k}": v for k, v in ref.items()}, **{f"act_{k}": v for k, v in actv.items()},
                                 orng=orng, quality=jd["quality"], cause=jd["cause"], within=jd["within"], p10=iv[0] if iv else np.nan, p90=iv[1] if iv else np.nan,
                                 flags="; ".join(flags), env_origin=E[gid]["origin"],
                                 env_class=ex.get(("klass", "total"), {}).get("reb_avail" if r.metric == "reb" else ("ast" if r.metric == "ast" else ("fg3a" if r.metric == "fg3m" else "fga")), ""),
                                 pref=pref))
    for s in sel_rows:
        if s.get("quality") == "Não jogou":
            b5.append(f"<div class='card'><b>{e(s['player'])}</b> · {e(MLBL[s['metric']])} {e(s['side'])} {fmt(s['line'])}: não jogou.</div>")
            continue
        b5.append(selection_card(s))
    if len(sel_rows) == 0:
        b5.append("<p class='mu'>Sem seleções decomponíveis nesta rodada.</p>")

    # ---------- bloco 7: hipóteses H9–H16 (valores desta rodada; critério em docs/POTENCIAL.md)
    S = pd.DataFrame([s for s in sel_rows if s.get("quality") != "Não jogou"])
    hyp = hypotheses(day, S, fx, R, E, act, p, t, names)
    b7 = ["<h2 id='p7'>Bloco 7 · Hipóteses H9–H16 (prospectivas)</h2><p class='mu'>Definidas antes de qualquer resultado acumulado; nenhuma é validada "
          "com uma rodada. Critério de revisão: padrão em ≥ 70% de ≥ 10 rodadas e ≥ 150 seleções (detalhes em docs/POTENCIAL.md).</p><ul>"]
    for hrow in hyp:
        b7.append(f"<li><b>{e(hrow['hyp'])}</b> — {e(hrow['statement'])}<br><span class='mu'>Nesta rodada: {e(hrow['reading'])} (n = {hrow['n']}).</span></li>")
    b7.append("</ul>")

    # ---------- bloco 8: operação
    b8 = ["<h2 id='p8'>Bloco 8 · Operação por jogo</h2>" + ops_table(records, day, fx, shadow_cache)]
    head = (f"<section id='potencial'><style>{PT.CSS}</style><h1 style='margin-top:28px'>Auditoria na estrutura do potencial</h1>"
            "<p class='mu'>Potencial da partida → produção coletiva → distribuição das oportunidades → participação individual → eficiência → resultado. "
            "Inteligência contextual: não altera V3/V7.1 nem as regras das seleções.</p>"
            "<p class='mu'><a href='#p1'>1 Resultado</a> · <a href='#p2'>2 Coletivo</a> · <a href='#p3'>3 Produção × concessão</a> · <a href='#p4'>4 Distribuição</a> · "
            "<a href='#p5'>5–6 Diagnóstico</a> · <a href='#p7'>7 Hipóteses</a> · <a href='#p8'>8 Operação</a></p>")
    html_ = head + "".join(b1 + b2 + b3 + b4 + b5 + b7 + b8) + "</section>"
    return html_, S, pd.DataFrame(hyp)


def selection_card(s):
    m = s["metric"]
    comps = [k for k in ("ambiente", "ambiente_fga", "ambiente_fg", "minutos", "participacao", "eficiencia")
             if f"c_{k}" in s and isinstance(s[f"c_{k}"], (int, float)) and np.isfinite(s[f"c_{k}"])]
    def rng(k):
        o = s.get("orng", {}).get(k) if isinstance(s.get("orng"), dict) else None
        if not o:
            return ""
        return "ordem: " + (fmt(o[0], 1) if abs(o[1] - o[0]) >= 0.05 else "não muda") + ("" if abs(o[1] - o[0]) < 0.05 else f" a {fmt(o[1], 1)}")

    def show(k, v):
        if k == "minutos":
            return fmt(v * 48, 1) + " min"
        if k in ("eficiencia",) and m == "fg3m":
            return fmt(v, 1, True)
        if k == "ambiente_fg":
            return fmt(v, 1, True)
        if k == "participacao":
            return fmt(v, 2) + "×"
        if k == "eficiencia":
            return fmt(v, 2) + " pts/arremesso"
        return fmt(v, 1)
    trs = "".join(f"<tr><td>{e(COMP_LBL[k])}<br><span class='mu'>{e(COMP_KIND[k][m] if isinstance(COMP_KIND[k], dict) else COMP_KIND[k])}</span></td>"
                  f"<td>{show(k, s['ref_' + k])}</td><td>{show(k, s['act_' + k])}</td><td><b>{('+' if s['c_' + k] > 0 else '') + fmt(s['c_' + k], 1)}</b>"
                  f"<br><span class='mu'>{rng(k)}</span></td></tr>"
                  for k in comps)
    ok = s["resultado"] == "bateu"
    p = s["pref"]
    eng = s["real"] - s["proj"] if np.isfinite(s.get("proj", np.nan)) else np.nan
    chain = s["real"] - s["x_ref"]
    sep = (f"<p class='mu'><b>Erro do motor</b> (real − V7.1): {('+' if eng > 0 else '') + fmt(eng)} = <b>erro da cadeia contextual</b> (real − referência da cadeia) "
           f"{('+' if chain > 0 else '') + fmt(chain)} + diferença entre a cadeia e o motor {('+' if s['x_ref'] - s['proj'] > 0 else '') + fmt(s['x_ref'] - s['proj'])}. "
           "A decomposição abaixo explica só o erro da cadeia; o motor continua sendo a projeção registrada.</p>") if np.isfinite(eng) else ""
    extra = ""
    if m == "reb":
        extra = (f"OREB/min L10 {fmt(p['reb']['oreb'], 3)}, DREB/min {fmt(p['reb']['dreb'], 3)}; REB% L10 {fmt(100 * p['reb_pct'], 0)}%. "
                 f"Rebotes do jogo na referência L10: {fmt(p['reb_game'])}.")
    elif m == "ast":
        extra = f"AST% L10 {fmt(100 * p['ast_pct'], 0)}% (proxy de criação, inclui a conversão dos companheiros)."
    elif m == "pts":
        extra = f"FGA L10 {fmt(p['fga'])}; uso L10 {fmt(100 * p['usg'], 0)}%; TS% L10 {fmt(100 * p['ts'], 0)}%."
    gap = s["proj"] - s["x_ref"] if np.isfinite(s.get("proj", np.nan)) else np.nan
    return (f"<div class='card'><div class='row'><div><b>{e(s['player'])}</b> ({e(s['team'])}) · {e(MLBL[m])} {e(s['side'])} {fmt(s['line'])} · "
            f"<b style='color:var({'--ok' if ok else '--bad'})'>{e(s['resultado'])}</b> (real {fmt(s['real'], 0)})</div></div>"
            f"<p class='mu'>Projeção V7.1 {fmt(s['proj'])} · referência pela cadeia {fmt(s['x_ref'])}"
            + (f" (o motor projetava {fmt(abs(gap))} {'a mais' if gap > 0 else 'a menos'} que a cadeia: parte da projeção não vem destes componentes)" if np.isfinite(gap) and abs(gap) >= THR[m] else "")
            + f" · intervalo do registro p10–p90 {fmt(s['p10'], 0)}–{fmt(s['p90'], 0)} · esperado coletivo {e(s['env_origin'])}.</p>"
            + sep +
            f"<div class='ptw'><table class='pt'><tr><th>Componente</th><th>Ref.</th><th>Real</th><th>Shapley ({e(MLBL[m])})</th></tr>{trs}"
            f"<tr><td><b>Total</b></td><td>{fmt(s['x_ref'])}</td><td>{fmt(s['real'], 0)}</td><td><b>{('+' if s['real'] - s['x_ref'] > 0 else '') + fmt(s['real'] - s['x_ref'])}</b></td></tr></table></div>"
            "<p class='mu'>Shapley = média de todas as ordens de substituição; ‘ordem’ mostra a faixa que o mesmo componente receberia numa decomposição sequencial, conforme a ordem escolhida.</p>"
            f"<p><b>{e(s['quality'])}</b> · fatores: {e(s['cause'])}{(' · contexto: ' + e(s['flags'])) if s['flags'] else ''}"
            f"{' · resultado dentro do intervalo da projeção' if s['within'] else ''}.</p><p class='mu'>{e(extra)}</p></div>")


HYP_DEF = {
    "H9": "A continuidade das tendências individuais depende da estabilidade da função e da rotação.",
    "H10": "O potencial coletivo de oportunidades explica parte dos erros individuais de rebotes.",
    "H11": "A quantidade esperada de cestas convertidas e a distribuição da criação influenciam os erros de assistências.",
    "H12": "Mudanças na distribuição das responsabilidades ofensivas podem explicar divergências entre minutos e produção.",
    "H13": "Retornos de jogadores podem reduzir a sustentabilidade das tendências recentes dos companheiros.",
    "H14": "A análise isolada da concessão defensiva pode ser insuficiente quando o ambiente coletivo oferece poucas oportunidades.",
    "H15": "A interação entre aproveitamento, volume de arremessos e ritmo melhora a compreensão dos confrontos.",
    "H16": "Parte das convergências de alta pode representar sequências temporárias de produção, sem mudança estrutural.",
}


def hypotheses(day, S, fx, R, E, act, p, t, names_=None):
    names_ = names_ or {}
    out = []

    def row(h, reading, n, value=np.nan):
        out.append(dict(target_date=day, hyp=h, statement=HYP_DEF[h], reading=reading, n=int(n), value=value))

    def share_of(df, col):
        tot = df[[c for c in df.columns if c.startswith("c_")]].abs().sum().sum()
        return float(df[col].abs().sum() / tot) if tot else np.nan
    # H10: parcela do erro de rebotes atribuída ao ambiente
    rb = S[S.metric == "reb"] if len(S) else S
    if len(rb) and "c_ambiente" in rb:
        v = share_of(rb, "c_ambiente")
        row("H10", f"ambiente explica {fmt(100 * v, 0)}% do desvio absoluto (minutos {fmt(100 * share_of(rb, 'c_minutos'), 0)}%, participação {fmt(100 * share_of(rb, 'c_participacao'), 0)}%)", len(rb), v)
    else:
        row("H10", "sem seleções de rebotes", 0)
    a_ = S[S.metric == "ast"] if len(S) else S
    if len(a_) and "c_ambiente_fg" in a_:
        v = share_of(a_, "c_ambiente_fga") + share_of(a_, "c_ambiente_fg")
        row("H11", f"volume e conversão do time explicam {fmt(100 * v, 0)}% do desvio; participação (proxy) {fmt(100 * share_of(a_, 'c_participacao'), 0)}%", len(a_), v)
    else:
        row("H11", "sem seleções de assistências", 0)
    # H12: minutos e produção em sentidos opostos
    if len(S):
        mchg = S.min_act / S.min_ref - 1
        opp = S[(mchg.abs() >= 0.10) & (np.sign(mchg) != np.sign(S.real - S.x_ref))]
        row("H12", f"{len(opp)} seleção(ões) com minutos (±10% ou mais) e produção em sentidos opostos"
            + (": " + ", ".join(f"{x.player} {MLBL[x.metric]}" for x in opp.itertuples()) if len(opp) else ""), len(S), len(opp) / len(S))
    else:
        row("H12", "sem seleções", 0)
    # H13: retornos à rotação nos jogos da rodada (ficou fora de ≥3 dos últimos 5 e jogou ≥10 min)
    rets, ret_names = 0, []
    for gid, info in fx.items():
        for tid in (info["home"], info["away"]):
            sh = PT.player_shares(p, t[t.game_date < pd.Timestamp(day)], tid, day)
            played = act[(act.team_id == tid) & (act.mins >= 10)].player_id
            if len(sh):
                last_gid = t[(t.team_id == tid) & (t.game_date < pd.Timestamp(day))].sort_values("game_date").game_id.iloc[-1]
                prev_played = set(p[(p.game_id == last_gid) & (p.mins > 0)].player_id)
                x = sh[sh.player_id.isin(played) & (sh.missed_last5 >= 3) & ~sh.player_id.isin(prev_played)]
                rets += len(x)
                ret_names.extend(f"{names_.get(int(i), i)} ({ABBR[tid]})" for i in x.player_id)
    row("H13", f"{rets} retorno(s) à rotação com ≥ 10 min (fora do jogo anterior e de ≥ 3 dos últimos 5)" + (": " + ", ".join(ret_names) if ret_names else "")
        + "; efeito nos companheiros no bloco 4", rets, rets)
    # H14: seleções Over com ambiente reduzido (registrado/reconstruído) e resultado
    if len(S):
        red = S[(S.env_class == "reduzido") & (S.side == "Over")]
        row("H14", f"{len(red)} seleção(ões) de alta em ambiente reduzido; {int((red.resultado == 'bateu').sum())} acerto(s)", len(red),
            float((red.resultado == "bateu").mean()) if len(red) else np.nan)
    else:
        row("H14", "sem seleções", 0)
    # H15: desvio do ambiente coletivo (realizado − esperado) com o mesmo sinal do erro da seleção
    if len(S):
        envc = S[[c for c in S.columns if c.startswith("c_ambiente")]].sum(axis=1)
        same = int(((np.sign(envc) == np.sign(S.real - S.x_ref)) & (envc.abs() >= S.metric.map(THR))).sum())
        row("H15", f"em {same} de {len(S)} seleções o ambiente desviou no mesmo sentido do resultado", len(S), same / len(S))
    else:
        row("H15", "sem seleções", 0)
    # H9/H16: tendência de alta (L5 ≥ 15% acima da temporada) entre seleções Over e quanto da produção veio de eficiência
    if len(S):
        up = []
        for s in S.itertuples():
            h = p[(p.player_id == s.player_id) & (p.game_date < pd.Timestamp(day)) & (p.mins > 0)].sort_values("game_date")
            cur = h[h.season_label == h.season_label.max()] if len(h) else h
            if len(cur) >= 8 and s.side == "Over":
                l5, sea = cur[s.metric].tail(5).mean(), cur[s.metric].mean()
                if sea > 0 and l5 >= 1.15 * sea:
                    m5, ms = cur.mins.tail(5).mean(), cur.mins.mean()
                    up.append(dict(hit=s.resultado == "bateu", min_driven=m5 >= 1.10 * ms))
        U = pd.DataFrame(up)
        if len(U):
            row("H16", f"{len(U)} seleção(ões) de alta com L5 ≥ 15% acima da temporada; {int(U.hit.sum())} acerto(s)", len(U), float(U.hit.mean()))
            md = U[U.min_driven]
            row("H9", f"{len(md)} dessas com alta apoiada em mais minutos (função/rotação); {int(md.hit.sum()) if len(md) else 0} acerto(s)", len(md),
                float(md.hit.mean()) if len(md) else np.nan)
        else:
            row("H16", "nenhuma seleção de alta com tendência recente ≥ 15%", 0)
            row("H9", "sem tendências de alta para separar por minutos", 0)
    else:
        row("H16", "sem seleções", 0)
        row("H9", "sem seleções", 0)
    order = ["H9", "H10", "H11", "H12", "H13", "H14", "H15", "H16"]
    return sorted(out, key=lambda r: order.index(r["hyp"]))


def ops_table(records, day, fx, shadow_cache):
    """§23: por jogo, edições geradas, último registro válido antes do início e boletim usado. Independente da auditoria estatística."""
    rep = Path(records) / "reports" / day
    eds = []
    for f in rep.glob(f"BDH_{day}_*_MANIFEST_*.json"):
        parts = f.stem.split("_")
        try:
            m = json.loads(f.read_text())
        except Exception:
            continue
        eds.append(dict(mode=parts[2], stamp=pd.Timestamp(parts[-1]).tz_localize("UTC") if pd.Timestamp(parts[-1]).tzinfo is None else pd.Timestamp(parts[-1]), m=m))
    try:
        import audit_deep as AD
        FC = AD.final_classes(records, day)
    except Exception:   # noqa: BLE001
        FC = pd.DataFrame()
    trs = []
    for gid, info in sorted(fx.items(), key=lambda kv: kv[1]["start"]):
        tip = info["start"]
        # só edições que de fato trouxeram este jogo (o manifesto lista os jogos de cada edição)
        has = lambda x: not x["m"].get("reports") or any(str(r.get("game_id")) == str(gid) for r in x["m"].get("reports", []))   # noqa: E731
        before = [x for x in eds if x["stamp"] < tip and has(x)]
        val = [x for x in before if x["mode"] in ("T30", "T60", "T15")]
        t60 = [x for x in val if x["mode"] == "T60" and tip - pd.Timedelta(minutes=100) <= x["stamp"] <= tip - pd.Timedelta(minutes=50)]
        win = t60 or [x for x in val if tip - pd.Timedelta(minutes=40) <= x["stamp"] <= tip - pd.Timedelta(minutes=12)]
        rd = shadow_cache.get(gid)
        bol = "—"
        if rd is not None and (Path(rd) / "status_pre_jogo.csv").exists():
            st = pd.read_csv(Path(rd) / "status_pre_jogo.csv")
            if len(st):
                bol = pd.Timestamp(st.observed_at.max()).tz_convert(SP).strftime("%Hh%M")
        if t60:
            first = min(t60, key=lambda x: x["stamp"])
            status = f"T-60 no prazo: {first['stamp'].tz_convert(SP):%Hh%M} ({int((tip - first['stamp']).total_seconds() // 60)} min antes)"
        else:
            status = "só atualização T-30/T-15 no prazo (T-60 ausente)" if win else ("registro pré-jogo sem validação no prazo" if before else "sem registro pré-jogo")
        fc = FC[FC.game_id.astype(str) == str(gid)] if len(FC) else FC
        valeu = (f"{pd.Timestamp(fc.generated_at_utc.iloc[0]).tz_convert(SP):%Hh%M} ({e(fc['mode'].iloc[0])})" if len(fc) else "—")
        trs.append(f"<tr><td>{e(ABBR[info['away']])}@{e(ABBR[info['home']])}</td><td>{tip.tz_convert(SP):%Hh%M}</td><td>{(tip - pd.Timedelta(minutes=60)).tz_convert(SP):%Hh%M}</td>"
                   f"<td>{', '.join(sorted(set(x['mode'] for x in before))) or '—'}</td>"
                   f"<td>{valeu}</td>")
        trs[-1] += f"<td>{e(bol)}</td><td>{e(status)}</td></tr>"
    return ("<div class='ptw'><table class='pt'><tr><th>Jogo</th><th>Início</th><th>T-60 previsto</th><th>Edições antes do início</th><th>Edição que valeu</th>"
            "<th>Boletim (coleta)</th><th>Status</th></tr>" + "".join(trs) + "</table></div>"
            "<p class='mu'>Horários de Brasília. Registro pré-jogo ≠ entrega no prazo: o requisito é o T-60 completo, gerado entre 100 e 50 minutos "
            "antes do início; T-30 e T-15 são complementares. ‘Edição que valeu’ segue a mesma regra e o mesmo registro da seção 9: a última T-60/T-30 "
            "gravada antes do início (a T-15 é só conferência e não gera seleção). Todas as versões ficam preservadas em reports/&lt;data&gt;/. Avaliação operacional independente da estatística.</p>")


# ------------------------------------------------------------------ registro por rodada (uma vez)
SEL_COLS = ["target_date", "game", "player_id", "player", "team", "metric", "side", "line", "real", "resultado", "chance", "proj", "x_ref", "min_ref", "min_act",
            "c_ambiente", "c_ambiente_fga", "c_ambiente_fg", "c_minutos", "c_participacao", "c_eficiencia", "quality", "cause", "within", "env_origin", "env_class", "flags"]


def record(records, day, S, hyp):
    """Grava, uma única vez por rodada, a decomposição de cada seleção e as leituras H9–H16."""
    d = Path(records) / "ops"
    d.mkdir(parents=True, exist_ok=True)
    for name, df, cols in (("decomposicao_selecoes.csv", S, SEL_COLS), ("hipoteses_potencial.csv", hyp, ["target_date", "hyp", "reading", "n", "value"])):
        f = d / name
        old = pd.read_csv(f) if f.exists() else pd.DataFrame()
        if len(old) and day in set(old.target_date.astype(str)):
            continue
        if df is None or df.empty:
            continue
        x = df.copy()
        x["target_date"] = day
        x = x.reindex(columns=cols)
        x.to_csv(f, mode="a", header=not f.exists(), index=False)
