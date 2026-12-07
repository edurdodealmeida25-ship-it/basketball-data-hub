"""BDH · Inteligência esportiva — regimes de produção, decomposição das oportunidades, redistribuição e combinados (INTEL-1.1, P1).

Tudo descritivo, só com a base diária (box por jogo, até a véspera). Nada aqui altera V3/V7.1, seleções, E1 ou as teses.

Regime: a janela que representa a função que o jogador exercerá hoje. A regra é FIXA e escolhida pelo mecanismo, não pela métrica
apostada: para cada indicador de função (titularidade, minutos, tentativas por minuto, criação por minuto, parcela de 3PA, ausência de
companheiro relevante) procura o ponto de mudança mais recente que separa a temporada atual em "antes" e "depois" com a maior
estatística t (segmentação binária do próprio indicador, nunca da frequência numa linha). Só vale se: depois ≥ 3 jogos, antes ≥ 5,
efeito acima do limiar e os últimos 3 jogos do lado novo. Mudança detectada não prova causalidade e não escolhe linha.

Decomposição (pontos, rebotes, assistências, 3PM): produção = exposição (min) × oportunidade/volume por minuto × conversão/participação;
diferença entre janelas repartida em log (contribuições aproximadas, somam a diferença total). Variância exibida à parte.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from history import COMBOS, ML, PAR, jf

R = PAR["regime"]
RD = PAR["redistribution"]

# produção = minutos × (volume/min) × (produção/volume)
CHAIN = dict(
    pts=("tsa", "tentativas (FGA + 0,44·FTA)", "pontos por tentativa"),
    fg3m=("fg3a", "3PA", "3P%"),
    reb=("reb_opp", "rebotes disponíveis em quadra (proxy)", "captura (proxy)"),
    ast=("ast_opp", "cestas dos companheiros em quadra (proxy)", "assistência por cesta dos companheiros (proxy)"),
)


def _cur(fr):
    if fr.empty or "season_label" not in fr:
        return fr
    return fr[fr.season_label == fr.season_label.iloc[-1]].reset_index(drop=True)


def _split(v, min_pre, min_post, max_post):
    """Ponto de mudança mais recente com maior |t| (Welch) entre antes e depois; devolve (índice, t) ou (None, 0)."""
    v = np.asarray(v, float)
    n = len(v)
    best, bt = None, 0.0
    for c in range(max(min_pre, n - max_post), n - min_post + 1):
        a, b = v[:c], v[c:]
        a, b = a[np.isfinite(a)], b[np.isfinite(b)]
        if len(a) < min_pre or len(b) < min_post:
            continue
        se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)) if len(a) > 1 and len(b) > 1 else np.nan
        t = (b.mean() - a.mean()) / se if se and np.isfinite(se) and se > 0 else (np.inf * np.sign(b.mean() - a.mean()) if b.mean() != a.mean() else 0)
        if abs(t) > abs(bt) + 1e-9:
            best, bt = c, t
    return best, float(bt) if np.isfinite(bt) else (99.0 if bt > 0 else -99.0)


def _series(fr):
    m = fr.mins.clip(lower=1)
    tf = (fr.t_fga * fr.mins / fr.glen).replace(0, np.nan)
    return {
        "titularidade": (fr.starter.astype(float), "share", "titular"),
        "minutos": (fr.mins.astype(float), "abs", "min"),
        "tentativas por minuto": (fr.tsa / m, "rel", "tent./min"),
        "parcela dos arremessos da equipe em quadra": (fr.fga / tf, "share", "dos FGA em quadra"),
        "criação (assistências por minuto)": (fr.ast / m, "rel", "ast/min"),
        "perfil de arremesso (3PA/FGA)": (fr.fg3a / fr.fga.replace(0, np.nan), "share", "3PA/FGA"),
    }


def _material(kind, a, b):
    if not (np.isfinite(a) and np.isfinite(b)):
        return False
    if kind == "abs":
        return abs(b - a) >= R["minutes_abs"] and abs(b - a) / max(a, 1) >= R["minutes_rel"]
    if kind == "rel":
        return abs(b - a) / max(abs(a), 1e-9) >= R["rate_rel"]
    return abs(b - a) >= (0.5 if kind == "share" and set(np.unique([a, b])) <= {0, 1} else R["share_pp"])


def detect(fr, mates=(), mate_games=None, names=None, today=None):
    """Mudanças estruturais vigentes na temporada atual. today = {starter: bool|None, mates_out: [nomes], mates_back: [nomes]}."""
    today = today or {}
    x = _cur(fr)
    out = []
    n = len(x)
    if n < R["min_pre"] + R["min_post"]:
        return dict(n=n, changes=[], note=f"temporada atual com {n} jogos: sem janela de regime (mínimo {R['min_pre'] + R['min_post']}).")
    k = R["last_consistent"]
    for lab, (s, kind, unit) in _series(x).items():
        v = s.to_numpy(float)
        if np.isfinite(v).sum() < R["min_pre"] + R["min_post"]:
            continue
        c, t = _split(v, R["min_pre"], R["min_post"], R["max_post"])
        if c is None:
            continue
        a, b = np.nanmean(v[:c]), np.nanmean(v[c:])
        if not _material(kind, a, b) or abs(t) < 2:
            continue
        mid = (a + b) / 2
        tail = v[-k:]
        if not np.all(np.isfinite(tail)) or not np.all((tail > mid) if b > a else (tail < mid)):
            continue
        cur = None
        if lab == "titularidade":
            st = today.get("starter")
            cur = ("vigente (escalação de hoje confirma)" if st is not None and bool(st) == (b > a) else
                   "encerrada hoje (escalação diferente)" if st is not None else "não confirmada (escalação não publicada)")
        out.append(dict(kind=lab, start=f"{x.game_date.iloc[c]:%d/%m/%y}", i=int(c), n_pre=int(c), n_post=int(n - c), pre=jf(a, 3), post=jf(b, 3), unit=unit,
                        t=jf(t, 1), direction="subiu" if b > a else "caiu", current=cur or "sem confirmação externa: vale até evidência contrária"))
    # ausência/retorno de companheiro relevante (≥ 20 min/j): jogos seguidos sem ele até a véspera
    for mid, mpg in mates:
        if mpg < R["mate_min_mpg"]:
            continue
        g = (mate_games or {}).get(mid, set())
        pres = x.game_id.isin(g).to_numpy()
        run = 0
        for p_ in pres[::-1]:
            if p_:
                break
            run += 1
        nm = (names or {}).get(mid, str(mid))
        if run >= R["mate_min_absent"] and run < n:
            back = nm in (today.get("mates_back") or [])
            out_today = nm in (today.get("mates_out") or [])
            out.append(dict(kind=f"sem {nm}", start=f"{x.game_date.iloc[n - run]:%d/%m/%y}", i=int(n - run), n_pre=int(n - run), n_post=int(run),
                            pre=None, post=None, unit="", t=None, direction="ausência",
                            current=("vigente (fora hoje pelo boletim)" if out_today else "encerra hoje se ele voltar (disponível no boletim)" if back else
                                     "não confirmada (boletim sem ele)")))
    out.sort(key=lambda z: -z["i"])
    return dict(n=n, changes=out, note="Ponto de mudança do indicador de função (não da métrica apostada); associação, não causalidade.")


def _chain_means(w, m):
    if m not in CHAIN or w.empty:
        return None
    vc = CHAIN[m][0]
    mins = w.mins.sum()
    vol = w[vc].sum()
    prod = w[m].sum()
    n = len(w)
    return dict(n=n, mean=jf(prod / n, 2), sd=jf(w[m].std(ddof=1), 2) if n > 1 else None, mins=jf(mins / n, 1),
                vol_pm=jf(vol / mins, 4) if mins else None, conv=jf(prod / vol, 4) if vol else None,
                team_poss=jf(w.g_poss.mean(), 1) if "g_poss" in w else None)


def decompose(pre, post, m):
    """Diferença de produção média entre janelas repartida em exposição, volume/oportunidade e conversão (log, aproximado)."""
    a, b = _chain_means(pre, m), _chain_means(post, m)
    if not a or not b or not a["mean"] or not b["mean"] or not a["vol_pm"] or not b["vol_pm"] or not a["conv"] or not b["conv"]:
        return dict(pre=a, post=b, parts=None)
    lt = np.log(b["mean"] / a["mean"])
    parts = dict(exposicao=np.log(b["mins"] / a["mins"]), volume=np.log(b["vol_pm"] / a["vol_pm"]), conversao=np.log(b["conv"] / a["conv"]))
    tot = sum(parts.values())
    main = max(parts, key=lambda k: abs(parts[k]))
    lab = dict(exposicao="exposição (minutos)", volume=f"oportunidade/volume ({CHAIN[m][1]})", conversao=f"conversão ({CHAIN[m][2]})")
    return dict(pre=a, post=b, d_total=jf(np.exp(lt) - 1, 3), parts={k: jf(np.exp(v) - 1, 3) for k, v in parts.items()}, resid=jf(lt - tot, 3),
                main=lab[main], sd_change=jf((b["sd"] or 0) - (a["sd"] or 0), 2) if a["sd"] is not None and b["sd"] is not None else None,
                txt=f"{ML[m]}: {np.exp(lt) - 1:+.0%} (exposição {np.exp(parts['exposicao']) - 1:+.0%}, volume {np.exp(parts['volume']) - 1:+.0%}, "
                    f"conversão {np.exp(parts['conversao']) - 1:+.0%}); principal: {lab[main]}.")


def regime_view(fr, reg, levels_by_metric):
    """Para o regime mais recente: antes × depois por métrica (decomposição + frequência nos níveis esportivos)."""
    x = _cur(fr)
    ch = [c for c in reg.get("changes", []) if c.get("i")]
    if not ch:
        return None
    c = ch[0]
    pre, post = x.iloc[:c["i"]], x.iloc[c["i"]:]
    rows = {}
    for m, lv in levels_by_metric.items():
        if m not in x:
            continue
        d = decompose(pre, post, m) if m in CHAIN else dict(pre=dict(n=len(pre), mean=jf(pre[m].mean(), 2)), post=dict(n=len(post), mean=jf(post[m].mean(), 2)), parts=None)
        fq = {}
        for L in lv:
            if L is None:
                continue
            fq[str(L)] = dict(pre=jf((pre[m] > L).mean(), 3) if len(pre) else None, post=jf((post[m] > L).mean(), 3) if len(post) else None)
        d["f_over"] = fq
        rows[m] = d
    return dict(kind=c["kind"], start=c["start"], n_pre=len(pre), n_post=len(post), current=c["current"], metrics=rows,
                min_post_med=jf(post.mins.median(), 1), min_pre_med=jf(pre.mins.median(), 1),
                note="Janela definida pelo indicador de função; frequências pós-mudança com amostra curta (≥ 3 jogos) são exploratórias.")


def opportunities(fr):
    """Decomposição das oportunidades por métrica (temporada, L10, L5): observado × derivado × proxy separados."""
    def w(z):
        if z.empty:
            return None
        mins = z.mins.sum()
        n = len(z)
        oc = (z.t_fga * z.mins / z.glen).sum()
        out = dict(n=n, min=jf(z.mins.mean(), 1), fga=jf(z.fga.mean(), 1), fg2a=jf((z.fga - z.fg3a).mean(), 1), fg3a=jf(z.fg3a.mean(), 1),
                   fta=jf(z.fta.mean(), 1), tsa_pm=jf(z.tsa.sum() / mins * 36, 1) if mins else None,
                   fga_share=jf(z.fga.sum() / oc, 3) if oc else None, ts=jf(z.pts.sum() / (2 * z.tsa.sum()), 3) if z.tsa.sum() else None,
                   p3=jf(z.fg3m.sum() / z.fg3a.sum(), 3) if z.fg3a.sum() else None, fg3a_share=jf(z.fg3a.sum() / max(z.fga.sum(), 1), 3),
                   ast=jf(z.ast.mean(), 2), ast_rate=jf(z.ast.sum() / max(z.ast_opp.sum(), 1e-9), 3),
                   reb=jf(z.reb.mean(), 2), reb_cap=jf(z.reb.sum() / max(z.reb_opp.sum(), 1e-9), 3))
        if "oreb" in z and "dreb" in z and z.oreb.notna().any():
            om = (z.get("t_fga", 0) - z.get("t_fgm", 0)) * z.mins / z.glen
            dm = (z.get("o_fga", np.nan) - z.get("o_fgm", np.nan)) * z.mins / z.glen if "o_fga" in z else None
            out.update(oreb=jf(z.oreb.mean(), 2), dreb=jf(z.dreb.mean(), 2), oreb_cap=jf(z.oreb.sum() / max(om.sum(), 1e-9), 3) if om is not None else None,
                       dreb_cap=jf(z.dreb.sum() / max(dm.sum(), 1e-9), 3) if dm is not None and np.isfinite(dm.sum()) else None)
        return out
    return dict(temporada=w(fr), L10=w(fr.tail(10)), L5=w(fr.tail(5)),
                labels=dict(observado="min, FGA, 2PA, 3PA, FTA, AST, REB, OREB/DREB, TS%, 3P%",
                            derivado="parcela dos FGA da equipe em quadra (FGA da equipe × min/duração), tentativas por 36",
                            proxy="captura de rebotes (rebotes do jogo × min/duração) e assistências por cesta dos companheiros em quadra",
                            indisponivel="assistências potenciais, passes, chances de rebote individuais, tipos de jogada (ver P2)"))


def combo_dependence(fr):
    """Dependência entre componentes dos combinados (correlação de Pearson na amostra do jogador). Não presume independência."""
    out = {}
    for c, parts in COMBOS.items():
        cors = {}
        for i, a in enumerate(parts):
            for b in parts[i + 1:]:
                if fr[a].std() > 0 and fr[b].std() > 0:
                    cors[f"{a}×{b}"] = jf(float(np.corrcoef(fr[a], fr[b])[0, 1]), 2)
        out[c] = dict(corr=cors, share={p: jf(fr[p].sum() / max(fr[c].sum(), 1e-9), 3) for p in parts})
    return out


def redistribution(p, tid, target, cur, absent_ids, names, universe):
    """Quem absorve minutos, arremessos, 3PA, FTA, criação e rebotes quando um companheiro relevante não joga (temporada atual).
    Com × sem, por jogador do universo; amostras pequenas marcadas. Descritivo: não é efeito causal nem projeção."""
    q = p[(p.team_id == tid) & (p.season_label == cur) & (p.game_date < pd.Timestamp(target))]
    played = q[q.mins > 0]
    out = []
    for aid in absent_ids:
        a = played[played.player_id == aid]
        if a.empty or a.mins.mean() < RD["absent_min_mpg"]:
            continue
        team_games = set(q.game_id)
        with_g = set(a.game_id)
        without_g = team_games - with_g
        if len(without_g) < RD["min_games_without"]:
            out.append(dict(pid=int(aid), n=names.get(int(aid), str(aid)), n_without=len(without_g), rows=[],
                            note=f"só {len(without_g)} jogos sem ele na temporada: redistribuição não mensurável"))
            continue
        rows = []
        for pid in universe:
            if pid == aid:
                continue
            z = q[q.player_id == pid]
            zw, zo = z[z.game_id.isin(with_g)], z[z.game_id.isin(without_g)]
            if len(zw) < RD["min_games_with"] or len(zo) < 1:
                continue

            def mm(d, c):
                return float(d[c].mean()) if len(d) else np.nan
            r = dict(pid=int(pid), n=names.get(int(pid), str(pid)), n_with=int(len(zw)), n_without=int(len(zo)))
            for c in ("mins", "fga", "fg3a", "fta", "ast", "reb", "pts"):
                r[f"d_{c}"] = jf(mm(zo, c) - mm(zw, c), 1)
            pm_w = zw.fga.sum() / max(zw.mins.sum(), 1) * 36
            pm_o = zo.fga.sum() / max(zo.mins.sum(), 1) * 36 if zo.mins.sum() else np.nan
            r["d_fga36"] = jf(pm_o - pm_w, 1)
            r["d_ast36"] = jf(zo.ast.sum() / max(zo.mins.sum(), 1) * 36 - zw.ast.sum() / max(zw.mins.sum(), 1) * 36, 1) if zo.mins.sum() else None
            rows.append(r)
        rows.sort(key=lambda r: -abs(r.get("d_fga") or 0))
        out.append(dict(pid=int(aid), n=names.get(int(aid), str(aid)), mpg=jf(a.mins.mean(), 1), n_without=len(without_g), rows=rows[:10],
                        note="Média sem × com o companheiro (mesma temporada). Amostra sem ele costuma ser curta; não é efeito causal."))
    return out
