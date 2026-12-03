"""BDH — evidência estruturada de cada destaque (pedido do Eduardo de 01/12, 17h13Z, itens 1–6, 9, 11 e 13).

Para cada seleção gravada no *_SELECOES_<stamp>.csv da execução (a linha `best`), monta um bloco de evidências que o
usuário pode conferir sozinho:
  1. potencial do confronto ligado à métrica (rebotes: erros e rebotes disponíveis; assistências: cestas e % assistido;
     pontos: ritmo, arremessos, lances livres e eficiência; três: tentativas esperadas, permitidas e participação),
     respeitando a classe de previsibilidade já validada (só posses, pace e 3PA são preditivos);
  2. sustentação da tendência em números (temporada, L10, L5) e de onde vem a mudança (minutos, volume ou eficiência);
  3. defesa adversária em camadas (coletiva, relativa à força dos ataques enfrentados, recente, estabilidade,
     qualidade dos adversários, amostra), contada como UMA família de evidência;
  4. evidências favoráveis e contrárias, riscos, informações indisponíveis, condições e conclusão;
  5. eixos separados (convergência, sustentação, coerência, dados, risco, incerteza), sem nota nova;
  6. adversários semelhantes com o critério explícito (descritivo);
  9. referências do modelo nomeadas (V3, média V7.1, mediana V7.1, intervalo 10–90%, distribuição, probabilidade);
 11. disponibilidade com horário e fonte do boletim e mudanças de rotação.

Regras: só jogos anteriores à data da rodada; nada volta para V3/V7.1 nem para a seleção; sem linhas de mercado; nada de
tracking inventado. O JSON é gravado uma vez por execução (BDH_<dia>_<modo>_EVIDENCIA_<stamp>.json) e a interface v2 lê
dele; os valores de V3/V7.1 vêm do arquivo de projeções registrado (fonte única), conferidos com o SELECOES.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import potential as PT  # noqa: E402
from labels import klass as klass_lbl  # noqa: E402

SP = ZoneInfo("America/Sao_Paulo")
ET = ZoneInfo("America/New_York")
ABBR = PT.ABBR
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
MODE_LBL = dict(PRELIMINAR="Manhã (prévia)", T60="T-60 · análise completa", T30="T-30 · atualização complementar", T15="T-15 · conferência final")
TRACKING = dict(
    reb="Chances de rebote (tracking: quantas bolas caíram perto dele) não estão em fonte acessível; a participação usa rebotes registrados.",
    ast="Assistências potenciais e passes (tracking) não estão em fonte acessível; a participação usa assistências registradas.",
    pts="Toques, tempo de posse e qualidade dos arremessos (tracking) não estão em fonte acessível.",
    fg3m="Qualidade das tentativas de 3 (livre/contestada, tracking) não está em fonte acessível.")


def f(x, d=1):
    if x is None or not np.isfinite(x):
        return "—"
    return f"{x:.{d}f}".replace(".", ",")


def pc(x, d=0):
    return "—" if x is None or not np.isfinite(x) else f"{100 * x:.{d}f}%".replace(".", ",")


def sg(x, d=1):
    return "—" if x is None or not np.isfinite(x) else ("+" if x > 0 else "−" if x < 0 else "") + f(abs(x), d)


def div(a, b):
    return float(a) / float(b) if b and np.isfinite(b) and np.isfinite(a) else np.nan


def jf(x):
    """Número pronto para JSON (NaN vira None)."""
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return x
    return round(v, 4) if np.isfinite(v) else None


# ------------------------------------------------------------------ dados do jogador
def player_frame(p, t, pid, tid, date):
    """Jogos do jogador na temporada atual (só antes da data), com os totais da equipe e do adversário naquele jogo."""
    cur = t[t.game_date < pd.Timestamp(date)].season_label.max()
    x = p[(p.player_id == pid) & (p.game_date < pd.Timestamp(date)) & (p.season_label == cur) & (p.mins > 0)].sort_values("game_date")
    tt = t[["game_id", "team_id", "fga", "fgm", "fg3a", "fg3m", "fta", "reb", "ast", "pts", "min"]].rename(
        columns=lambda c: c if c in ("game_id", "team_id") else "t_" + c)
    oo = t[["game_id", "team_id", "reb", "pts"]].rename(columns={"team_id": "opp_team_id", "reb": "o_reb", "pts": "o_pts"})
    x = x.merge(tt, on=["game_id", "team_id"], how="left").merge(oo, on=["game_id", "opp_team_id"], how="left")
    x["glen"] = pd.to_numeric(x.t_min, errors="coerce").clip(lower=48).fillna(48)
    x["margin"] = x.t_pts - x.o_pts
    return x.reset_index(drop=True)


def wstats(v):
    """Somas de uma janela (taxas por soma, não média de percentuais)."""
    if v is None or v.empty:
        return None
    s = v.sum(numeric_only=True)
    n, mins = len(v), s.mins
    game_reb = s.t_reb + s.o_reb
    mates_fgm = s.t_fgm - s.fgm
    tsa = s.fga + 0.44 * s.fta
    return dict(
        n=n, mins=mins / n, pts=s.pts / n, reb=s.reb / n, ast=s.ast / n, fg3m=s.fg3m / n, fga=s.fga / n, fg3a=s.fg3a / n, fta=s.fta / n,
        oreb=s.get("oreb", np.nan) / n, dreb=s.get("dreb", np.nan) / n, tov=s.get("tov", np.nan) / n, tsa=tsa / n,
        tsa_pm=div(tsa, mins), fg3a_pm=div(s.fg3a, mins), reb_pm=div(s.reb, mins), ast_pm=div(s.ast, mins), pts_pm=div(s.pts, mins),
        ts=div(s.pts, 2 * tsa), p3=div(s.fg3m, s.fg3a), fgp=div(s.fgm, s.fga), ftp=div(s.ftm, s.fta),
        sh_fga=div(s.fga, s.t_fga), sh_fg3a=div(s.fg3a, s.t_fg3a), sh_fta=div(s.fta, s.t_fta), sh_pts=div(s.pts, s.t_pts),
        sh_reb_team=div(s.reb, s.t_reb), game_reb=game_reb / n, sh_reb_game=div(s.reb, game_reb),
        # oportunidades por minuto em quadra: rebotes do jogo (dos dois lados) e cestas dos companheiros, por 48 min de jogo
        game_reb_pm=div(game_reb, s.glen), mates_fgm=mates_fgm / n, mates_fgm_pm=div(mates_fgm, s.glen),
        sh_mates_fgm=div(s.ast, mates_fgm), sh_ast_team=div(s.ast, s.t_ast),
        capture=div(s.reb, game_reb * mins / s.glen) if game_reb else np.nan,           # rebotes ÷ rebotes do jogo enquanto em quadra
        creation=div(s.ast, mates_fgm * mins / s.glen) if mates_fgm else np.nan,       # assistências ÷ cestas dos companheiros em quadra
    )


# linhas da tabela de sustentação (rótulo, chave, formato)
SUSTAIN_ROWS = dict(
    pts=[("Minutos", "mins", 1), ("Pontos", "pts", 1), ("Arremessos de quadra (FGA)", "fga", 1), ("Tentativas de 3", "fg3a", 1),
         ("Lances livres (FTA)", "fta", 1), ("Tentativas de pontuação por minuto (FGA + 0,44·FTA)", "tsa_pm", 3), ("TS% (aproveitamento)", "ts", "%"),
         ("% dos FGA da equipe", "sh_fga", "%"), ("% dos pontos da equipe", "sh_pts", "%")],
    reb=[("Minutos", "mins", 1), ("Rebotes", "reb", 1), ("Ofensivos / defensivos", ("oreb", "dreb"), 1), ("Rebotes por minuto", "reb_pm", 3),
         ("Rebotes registrados no jogo (dois times)", "game_reb", 1), ("% dos rebotes do jogo capturados em quadra", "capture", "%"),
         ("% dos rebotes da equipe", "sh_reb_team", "%")],
    ast=[("Minutos", "mins", 1), ("Assistências", "ast", 1), ("Assistências por minuto", "ast_pm", 3),
         ("Cestas dos companheiros por jogo", "mates_fgm", 1), ("% das cestas dos companheiros assistidas por ele em quadra", "creation", "%"),
         ("% das assistências da equipe", "sh_ast_team", "%"), ("Turnovers", "tov", 1)],
    fg3m=[("Minutos", "mins", 1), ("Tentativas de 3", "fg3a", 1), ("Tentativas de 3 por minuto", "fg3a_pm", 3), ("Aproveitamento de 3", "p3", "%"),
          ("% das tentativas de 3 da equipe", "sh_fg3a", "%"), ("Cestas de 3 (conversões)", "fg3m", 1)],
)
# cadeia multiplicativa: métrica = minutos × fator de volume/oportunidade × fator de eficiência/participação
CHAIN = dict(
    pts=[("minutos", "mins"), ("volume (tentativas por minuto)", "tsa_pm"), ("eficiência (pontos por tentativa)", "_ppt")],
    fg3m=[("minutos", "mins"), ("volume (3PA por minuto)", "fg3a_pm"), ("eficiência (3P%)", "p3")],
    reb=[("minutos", "mins"), ("oportunidades (rebotes do jogo por minuto)", "game_reb_pm"), ("participação (captura em quadra)", "capture")],
    ast=[("minutos", "mins"), ("oportunidades (cestas dos companheiros por minuto)", "mates_fgm_pm"), ("participação (criação em quadra)", "creation")],
)
KIND = {0: "minutos", 1: "volume", 2: "eficiência"}
KIND3 = dict(pts="eficiência", fg3m="eficiência", reb="participação", ast="participação")


def _factor(w, k):
    if k == "_ppt":
        return 2 * w["ts"] if w and np.isfinite(w["ts"]) else np.nan
    return w.get(k, np.nan) if w else np.nan


def _kind(i, m):
    return KIND3[m] if i == 2 else KIND[i]


def driver(base, recent, m):
    """Decomposição log da variação recente × temporada nos três fatores da cadeia (soma das partes = variação)."""
    if not base or not recent:
        return None
    b, r = base[m], recent[m]
    d = r - b
    rel = div(d, b)
    fac = [(lab, _factor(base, k), _factor(recent, k)) for lab, k in CHAIN[m]]
    if any(not (np.isfinite(x) and np.isfinite(y)) or x <= 0 or y <= 0 for _, x, y in fac) or b <= 0 or r <= 0:
        return dict(base=b, recent=r, delta=d, rel=rel, parts=None, kind="não decomponível", txt="Variação sem decomposição (valor zero em uma das janelas).")
    logs = np.array([np.log(y / x) for _, x, y in fac])
    tot = np.log(r / b)
    parts = d * logs / tot if abs(tot) > 1e-9 else np.zeros(3)
    if not np.isfinite(rel) or abs(rel) < 0.10:
        kind = "estável"
    else:
        share = np.abs(parts) / np.abs(parts).sum()
        k = int(np.argmax(share))
        same = parts * np.sign(d) > 0
        if share[k] >= 0.6 and same[k]:
            kind = _kind(k, m)
        else:
            ks = [_kind(i, m) for i in range(3) if same[i] and share[i] >= 0.3]
            kind = " + ".join(ks) if ks else "sem fator dominante"
    rows = [dict(lab=lab, base=jf(x), recent=jf(y), part=jf(pp)) for (lab, x, y), pp in zip(fac, parts)]
    return dict(base=jf(b), recent=jf(r), delta=jf(d), rel=jf(rel), parts=rows, kind=kind)


def sustain(fr, m):
    prior = fr.iloc[max(0, len(fr) - 15):max(0, len(fr) - 5)]       # 10 jogos ANTES do L5 (sem sobreposição)
    W = [("Temporada", wstats(fr)), ("L10", wstats(fr.tail(10))), ("L5", wstats(fr.tail(5))), ("10 antes do L5", wstats(prior))]
    rows = []
    for lab, k, fmt in SUSTAIN_ROWS[m]:
        cells = []
        for _, w in W:  # noqa: B007
            if not w:
                cells.append("—")
            elif isinstance(k, tuple):
                cells.append(" / ".join(f(w[x]) for x in k))
            elif fmt == "%":
                cells.append(pc(w[k], 1))
            else:
                cells.append(f(w[k], fmt))
        rows.append([lab] + cells)
    S, L10, L5, PR = (w for _, w in W)
    d5, d10 = driver(S, L5, m), driver(S, L10, m)
    dp = driver(PR, L5, m) if PR and PR["n"] >= 5 else None
    struct = structural(d5, dp)
    txt = driver_text(d5, m, "L5") if d5 else "Sem jogos suficientes."
    return dict(hdr=["Indicador"] + [f"{lab} ({w['n'] if w else 0} j)" for lab, w in W], rows=rows, l5=d5, l10=d10, prior=dp, txt=txt, structural=struct,
                W={lab: w for lab, w in W})


def driver_text(d, m, lab):
    if not d or d.get("parts") is None:
        return d["txt"] if d else ""
    if d["kind"] == "estável":
        return f"{lab} {f(d['recent'])} × temporada {f(d['base'])} ({sg(100 * d['rel'], 0)}%): sem mudança relevante (< 10%)."
    bits = ", ".join(f"{x['lab']} {sg(x['part'])}" for x in d["parts"])
    return (f"{lab} {f(d['recent'])} × temporada {f(d['base'])} ({sg(d['delta'])}, {sg(100 * d['rel'], 0)}%). "
            f"De onde vem: {bits}. Fator principal: {d['kind']}.")


def structural(d5, dp):
    """Leitura da mudança recente (item 4 de 01/12, 17h46Z): L5 e L10 se sobrepõem, então a comparação que conta é o L5 contra
    os 10 jogos ANTERIORES a ele. Nem assim isso comprova mudança de função: só diz se a diferença já existia antes do L5."""
    if not d5 or d5.get("parts") is None:
        return dict(label="indeterminada", txt="Sem decomposição possível.")
    if d5["kind"] == "estável":
        return dict(label="sem mudança recente", txt="L5 em linha com a temporada (< 10%); não há tendência a sustentar.")
    k = d5["kind"]
    if not dp or dp.get("parts") is None:
        return dict(label=f"mudança recente ({k}), sem janela anterior para comparar",
                    txt="Há menos de 5 jogos antes do L5 na temporada; não dá para separar mudança recente de oscilação.")
    same = dp.get("delta") is not None and np.sign(dp["delta"]) == np.sign(d5["delta"]) and abs(dp.get("rel") or 0) >= 0.10
    frag = " Puxada por aproveitamento/participação, que oscila mais de jogo para jogo." if k in ("eficiência", "participação") else ""
    if same:
        return dict(label=f"mudança recente ({k}) também presente contra os 10 jogos anteriores",
                    txt=f"L5 {f(d5['recent'])} × 10 jogos antes do L5 {f(dp['base'])} ({sg(100 * dp['rel'], 0)}%), sem sobreposição de janelas. "
                        "Indica que a diferença não vem de um único trecho, mas não comprova mudança de função." + frag)
    return dict(label=f"mudança recente ({k}) não confirmada contra os 10 jogos anteriores",
                txt=f"L5 {f(d5['recent'])} × 10 jogos antes do L5 {f(dp['base'])} ({sg(100 * (dp['rel'] or 0), 0)}%): a diferença para a temporada "
                    "pode ser oscilação de curto prazo." + frag)


def rotation_changes(p, fr, tid):
    """Alterações efetivas de rotação no período: companheiros relevantes (≥ 20 min/jogo na temporada) ausentes no L5 do jogador
    × presentes nos 10 jogos anteriores, e a variação da fatia de minutos e arremessos dele. Só box score; sem titularidade."""
    if len(fr) < 8:
        return []
    l5, pr = set(fr.tail(5).game_id), set(fr.iloc[max(0, len(fr) - 15):max(0, len(fr) - 5)].game_id)
    q = p[(p.team_id == tid) & (p.game_id.isin(l5 | pr)) & (p.mins > 0)]
    cur = p[(p.team_id == tid) & (p.season_label == fr.season_label.iloc[-1]) & (p.mins > 0)]
    avg = cur.groupby("player_id").mins.mean()
    out = []
    for pid_, mn in avg[avg >= 20].items():
        if pid_ == fr.player_id.iloc[0]:
            continue
        g5 = q[(q.player_id == pid_) & q.game_id.isin(l5)].game_id.nunique()
        gp = q[(q.player_id == pid_) & q.game_id.isin(pr)].game_id.nunique()
        if len(pr) and (5 - g5) >= 2 and gp >= 0.7 * len(pr):
            out.append(dict(pid=int(pid_), txt=f"ausente em {5 - g5} dos 5 jogos do L5 (jogou {gp} dos {len(pr)} anteriores; {f(mn, 0)} min/jogo)"))
        elif len(pr) and g5 >= 4 and gp <= 0.3 * len(pr):
            out.append(dict(pid=int(pid_), txt=f"voltou no L5 ({g5} de 5 jogos; tinha jogado {gp} dos {len(pr)} anteriores; {f(mn, 0)} min/jogo)"))
    return out


# ------------------------------------------------------------------ defesa em camadas
TEAM_KEY = dict(pts="pts", reb="reb", ast="ast", fg3m="fg3m")


def defense_table(g, date):
    """Por equipe-jogo da temporada atual: o que cedeu e o que o ataque adversário produzia ANTES daquele jogo (por 100 posses)."""
    pre = g[g.game_date < pd.Timestamp(date)].copy()
    cur = pre.season_label.max()
    pre = pre[pre.season_label.isin(sorted(pre.season_label.unique())[-2:])].sort_values(["team_id", "game_date", "game_id"])
    keys = ["pts", "reb", "ast", "fg3m", "fg3a"]
    grp = pre.groupby(["team_id", "season_label"])
    for k in keys + ["poss"]:
        pre[f"cum_{k}"] = grp[k].cumsum() - pre[k]
    pre["cum_n"] = grp.cumcount()
    att = pre[["game_id", "team_id", "cum_n", "cum_poss"] + [f"cum_{k}" for k in keys]].rename(columns={"team_id": "opp_team_id"})
    att = att.rename(columns={c: "att_" + c for c in att.columns if c.startswith("cum_")})
    x = pre.merge(att, on=["game_id", "opp_team_id"], how="left")
    for k in keys:
        x[f"att100_{k}"] = np.where(x.att_cum_n >= 5, 100 * x[f"att_cum_{k}"] / x.att_cum_poss.replace(0, np.nan), np.nan)
    return x, cur


def defense_layers(dt, cur, oid, m, lg):
    """Camadas da concessão do adversário na métrica m (equipe = o que todos os jogadores adversários fizeram contra ela)."""
    k = TEAM_KEY[m]
    al = "al_" + k
    c = dt[dt.season_label == cur]
    per = c.groupby("team_id").apply(lambda v: pd.Series(dict(
        n=len(v), pg=v[al].mean(), p100=100 * v[al].sum() / v.al_poss.sum(),
        rel=(v.loc[v[f"att100_{k}"].notna(), al].sum() / (v[f"att100_{k}"] * v.al_poss / 100).sum()) if v[f"att100_{k}"].notna().sum() >= 3 else np.nan,
        att=v[f"att100_{k}"].mean(),
        l10=100 * v.tail(10)[al].sum() / v.tail(10).al_poss.sum())), include_groups=False)
    if oid not in per.index:
        return None
    rk = {c_: per[c_].rank(ascending=False, method="min") for c_ in ("pg", "p100", "rel", "l10")}
    o = per.loc[oid]
    lg100 = float(per.p100.mean())
    prev = dt[dt.season_label != cur]
    pv = prev.groupby("team_id").apply(lambda v: 100 * v[al].sum() / v.al_poss.sum(), include_groups=False) if len(prev) else pd.Series(dtype=float)
    prk = pv.rank(ascending=False, method="min") if len(pv) else pd.Series(dtype=float)
    att_lg = float(per.att.mean())

    def r(c_):
        v = rk[c_].get(oid, np.nan)
        return int(v) if np.isfinite(v) else None

    def rk_txt(x):
        return "—" if x is None else (f"{x}º que mais cede" if x <= 15 else f"{31 - x}º que menos cede")
    layers = [
        dict(k="coletiva", lab="Concessão coletiva", val=f"{f(o.pg)} {ML[m]} por jogo · {f(o.p100)} por 100 posses", rank=rk_txt(r("p100")),
             note=f"liga {f(lg100)} por 100 posses ({sg(100 * (o.p100 / lg100 - 1), 0)}%); por jogo: {rk_txt(r('pg'))}", dir=jf(o.p100 / lg100 - 1)),
        dict(k="relativa", lab="Concessão relativa (ajustada aos ataques enfrentados)",
             val=(f"{pc(o.rel)} do que esses ataques costumavam produzir" if np.isfinite(o.rel) else "—"), rank=rk_txt(r("rel")),
             note="real ÷ produção pré-jogo de cada ataque enfrentado, por posse", dir=jf(o.rel - 1) if np.isfinite(o.rel) else None),
        dict(k="recente", lab="Comportamento recente (L10)", val=f"{f(o.l10)} por 100 posses", rank=rk_txt(r("l10")),
             note=f"{sg(100 * (o.l10 / o.p100 - 1), 0)}% sobre a própria temporada", dir=jf(o.l10 / lg100 - 1)),
        dict(k="estabilidade", lab="Estabilidade histórica (temporada anterior)",
             val=(f"{f(pv.get(oid, np.nan))} por 100 posses" if oid in pv.index else "sem dados"),
             rank=rk_txt(int(prk[oid])) if oid in prk.index else "—",
             note=("posição parecida nas duas temporadas" if oid in prk.index and r("p100") and abs(int(prk[oid]) - r("p100")) <= 7 else
                   "posição mudou entre as temporadas (elenco/sistema diferentes)" if oid in prk.index else ""), dir=None),
        dict(k="qualidade", lab="Qualidade dos ataques enfrentados",
             val=(f"{f(o.att)} por 100 posses em média (liga {f(att_lg)})" if np.isfinite(o.att) else "—"), rank="",
             note=("enfrentou ataques acima da média nessa métrica" if o.att > att_lg * 1.02 else
                   "enfrentou ataques abaixo da média nessa métrica" if o.att < att_lg * 0.98 else "calendário perto da média"), dir=None),
        dict(k="amostra", lab="Amostragem", val=f"{int(o.n)} jogos da equipe na temporada", rank="", note="ranking entre 30 equipes", dir=None),
    ]
    return dict(layers=layers, rel=jf(o.rel), p100_rel=jf(o.p100 / lg100 - 1), l10_rel=jf(o.l10 / lg100 - 1),
                family="Coletiva, relativa, recente e por posição medem a mesma defesa: entram como UMA evidência (família defesa), não como várias.")


# ------------------------------------------------------------------ adversários semelhantes
def similar(fr, dt, oid, m, cur, line, side, n_max=8):
    """Jogos do jogador contra defesas parecidas com a de hoje NESTA métrica (concessão por 100 posses antes do jogo, ±0,5 desvio entre equipes)."""
    k = TEAM_KEY[m]
    c = dt[dt.season_label == cur].copy()
    grp = c.groupby("team_id")
    c["d_cum"] = grp["al_" + k].cumsum() - c["al_" + k]
    c["d_poss"] = grp["al_poss"].cumsum() - c["al_poss"]
    c["d_n"] = grp.cumcount()
    c["d100"] = np.where(c.d_n >= 5, 100 * c.d_cum / c.d_poss.replace(0, np.nan), np.nan)
    today = c[c.team_id == oid]
    if today.empty:
        return None
    tv = 100 * today["al_" + k].sum() / today.al_poss.sum()
    sd = float(c.groupby("team_id").apply(lambda v: 100 * v["al_" + k].sum() / v.al_poss.sum(), include_groups=False).std())
    ref = c[["game_id", "team_id", "d100"]].rename(columns={"team_id": "opp_team_id"})
    x = fr.merge(ref, on=["game_id", "opp_team_id"], how="left")
    x = x[(x.d100 - tv).abs() <= 0.5 * sd].tail(n_max)
    rows = [dict(d=f"{r.game_date:%d/%m}", o=ABBR.get(int(r.opp_team_id), ""), v=jf(getattr(r, m)), min=jf(r.mins), d100=jf(r.d100),
                 ctx=({1: "casa", True: "casa", 0: "fora", False: "fora"}.get(getattr(r, "home", None), "mando ?")) + (f" · placar {int(r.margin):+d}" if np.isfinite(r.margin) else ""))
            for r in x.itertuples()]
    if not rows:
        return dict(criterion=crit_txt(m, tv, sd), rows=[], summary="Nenhum jogo da temporada contra defesa parecida nesta métrica.", n=0)
    vals = np.array([r["v"] for r in rows], float)
    hits = int((vals > line).sum() if side == "Over" else (vals < line).sum())
    small = len(rows) <= 4
    smry = (("Amostra insuficiente para confirmação estatística (" + str(len(rows)) + f" jogo{'s' if len(rows) > 1 else ''}); só contexto descritivo. ") if small else "") + (
            f"{len(rows)} jogo{'s' if len(rows) > 1 else ''} · média {f(vals.mean())} {ML[m]} em {f(np.mean([r['min'] for r in rows]), 0)} min "
            f"(temporada {f(fr[m].mean())}) · {hits} de {len(rows)} do lado da seleção (linha {f(line)}). Descritivo: o filtro por semelhança não mostrou ganho preditivo na validação.")
    return dict(criterion=crit_txt(m, tv, sd), rows=rows, summary=smry, n=len(rows), mean=jf(vals.mean()), hits=hits, insufficient=small)


def crit_txt(m, tv, sd):
    return (f"Adversários que, antes do jogo, cediam {ML[m]} por 100 posses a até ±{f(0.5 * sd, 2)} do adversário de hoje ({f(tv)}); "
            "temporada atual; ±0,5 desvio entre equipes.")


# ------------------------------------------------------------------ potencial ligado à métrica
def pot_link(pot, lg, tid, oid, m, Wl10, min_exp, line, side):
    """Liga o potencial do confronto à métrica do destaque e monta a referência da cadeia (contextual, não é projeção)."""
    v, vo = pot["val"][tid], pot["val"][oid]
    T = pot["table"]
    L = lg.mean
    ex_o = pot["ex"][oid].get("al") or {}
    ex_t = pot["ex"][tid].get("own") or {}

    def row(lab, k, val, league, unit="", pct=False, side_="team"):
        tr = PT.tier(k)
        rr = T[(T.metric == k) & (T.side == ("total" if side_ == "total" else ("home" if tid == pot["home"] else "away")))]
        lo, hi = (rr.lo.iloc[0], rr.hi.iloc[0]) if len(rr) else (np.nan, np.nan)
        rel = (val - league) if pct else div(val, league) - 1
        return dict(lab=lab, k=k, val=(pc(val, 1) if pct else f(val)), league=(pc(league, 1) if pct else f(league)),
                    rel=(sg(100 * rel, 1) + " p.p." if pct else sg(100 * rel, 0) + "%") if np.isfinite(rel) else "—",
                    tier=tr, rng=("" if not np.isfinite(lo) else (f"{pc(lo, 1)}–{pc(hi, 1)}" if pct else f"{f(lo)}–{f(hi)}")), unit=unit)
    rows = [row("Posses por equipe", "poss", pot["poss"], L["poss"])]
    ratio_min = div(min_exp, Wl10["mins"]) if Wl10 else np.nan
    chain, ch_txt, part_lab = np.nan, "", ""
    if m == "reb":
        tot = v["reb_avail"] + vo["reb_avail"]
        rows += [row("Arremessos errados esperados (dois times)", "miss", v["miss"] + vo["miss"], 2 * L["miss"], side_="total"),
                 row("Rebotes disponíveis esperados (dois times)", "reb_avail", tot, 2 * L["reb_avail"], side_="total")]
        sh = Wl10.get("sh_reb_game") if Wl10 else np.nan
        chain = tot * sh * ratio_min
        part_lab = f"captura {pc(sh, 1)} dos rebotes registrados nos jogos do L10"
        ch_txt = f"{f(tot)} rebotes disponíveis × {pc(sh, 1)} (participação L10) × {f(min_exp, 0)}/{f(Wl10['mins'], 0)} min"
    elif m == "ast":
        mates = v["fgm"]
        rows += [row(f"Cestas esperadas da equipe ({ABBR.get(tid)})", "fgm", v["fgm"], L["fgm"]),
                 row("% das cestas assistidas (equipe)", "ast_rate", v["ast_rate"], L["ast_rate"], pct=True),
                 row("Assistências esperadas da equipe", "ast", v["ast"], L["ast"])]
        sh = Wl10.get("sh_mates_fgm") if Wl10 else np.nan
        chain = mates * (1 - div(Wl10["fga"] * Wl10["fgp"], Wl10["mates_fgm"] + Wl10["fga"] * Wl10["fgp"])) * sh * ratio_min if Wl10 else np.nan
        part_lab = f"assistiu {pc(sh, 1)} das cestas dos companheiros no L10"
        ch_txt = f"{f(mates)} cestas da equipe (menos as dele) × {pc(sh, 1)} (participação L10) × {f(min_exp, 0)}/{f(Wl10['mins'], 0)} min"
    elif m == "pts":
        rows += [row("Pace (posses por 48 min)", "pace", pot["pace"], L["pace"]),
                 row(f"Arremessos de quadra esperados ({ABBR.get(tid)})", "fga", v["fga"], L["fga"]),
                 row(f"Lances livres esperados ({ABBR.get(tid)})", "fta", v["fta"], L["fta"]),
                 row("Aproveitamento esperado (FG%)", "fg_pct", v["fg_pct"], L["fg_pct"], pct=True),
                 row(f"Pontos esperados ({ABBR.get(tid)})", "pts", v["pts"], L["pts"])]
        sh = Wl10.get("sh_pts") if Wl10 else np.nan
        chain = v["pts"] * sh * ratio_min
        part_lab = f"{pc(Wl10.get('sh_fga'), 1)} dos FGA e {pc(sh, 1)} dos pontos da equipe no L10" if Wl10 else ""
        ch_txt = f"{f(v['pts'])} pontos da equipe × {pc(sh, 1)} (participação L10) × {f(min_exp, 0)}/{f(Wl10['mins'], 0)} min"
    elif m == "fg3m":
        rows += [row(f"Tentativas de 3 esperadas ({ABBR.get(tid)})", "fg3a", v["fg3a"], L["fg3a"]),
                 dict(lab=f"Tentativas de 3 permitidas por {ABBR.get(oid)} (temporada, por 100 posses)", k="fg3a_allowed",
                      val=f(ex_o.get("fg3a", np.nan)), league=f(lg.all.get("fg3a", np.nan)),
                      rel=sg(100 * (div(ex_o.get("fg3a", np.nan), lg.all.get("fg3a", np.nan)) - 1), 0) + "%", tier="referência", rng="", unit=""),
                 row("Aproveitamento de 3 esperado (equipe)", "fg3_pct", v["fg3_pct"], L["fg3_pct"], pct=True)]
        sh = Wl10.get("sh_fg3a") if Wl10 else np.nan
        p3 = Wl10.get("p3") if Wl10 else np.nan
        chain = v["fg3a"] * sh * ratio_min * p3
        part_lab = f"{pc(sh, 1)} das tentativas de 3 da equipe no L10, com {pc(p3, 1)} de acerto"
        ch_txt = f"{f(v['fg3a'])} 3PA da equipe × {pc(sh, 1)} (participação L10) × {f(min_exp, 0)}/{f(Wl10['mins'], 0)} min × {pc(p3, 1)}"
    pred = [r_["lab"] for r_ in rows if r_["tier"] == "preditivo"]
    note = ("Só posses, pace e tentativas de 3 mostraram ganho preditivo sobre referências simples (validação cronológica); "
            "os demais indicadores do potencial são contexto e não sustentam a leitura sozinhos.")
    side_ok = (chain > line) if side == "Over" else (chain < line)
    return dict(rows=rows, participation=part_lab, chain=jf(chain), chain_txt=ch_txt, chain_side=bool(side_ok) if np.isfinite(chain) else None,
                predictive=pred, note=note, ratio_min=jf(ratio_min))


# ------------------------------------------------------------------ disponibilidade
def bulletin_info(status):
    if status is None or not len(status):
        return dict(time="", source="", observed="", label="Boletim oficial indisponível nesta execução.")
    src = str(status.source.iloc[0])
    mt = re.search(r"(\d{4}-\d{2}-\d{2})_(\d{2})_(\d{2})(AM|PM)", src)
    pub = ""
    if mt:
        h = int(mt.group(2)) % 12 + (12 if mt.group(4) == "PM" else 0)
        ts = pd.Timestamp(f"{mt.group(1)} {h:02d}:{mt.group(3)}", tz=ET).tz_convert(SP)
        pub = f"{ts:%Hh%M}"
    obs = pd.Timestamp(status.observed_at.iloc[0]).tz_convert(SP)
    return dict(time=pub, source=src, observed=f"{obs:%d/%m %Hh%M}",
                label=f"Boletim oficial da NBA publicado às {pub} (Brasília), coletado às {obs:%Hh%M}." if pub else f"Boletim coletado às {obs:%Hh%M} (Brasília).")


ST_TXT = dict(out="fora", doubtful="em dúvida (improvável)", questionable="questionável", probable="provável", available="disponível")


def availability(pid, tid, status, bul, rot, names):
    st = "unverified"
    if status is not None and len(status):
        s = status[status.player_id == pid]
        if len(s):
            st = str(s.status.iloc[0]).lower()
    lab = ST_TXT.get(st, "não listado no boletim")
    txt = (f"{lab.capitalize()} no boletim. " if st != "unverified" else "Não listado no boletim: isso não confirma participação (só diz que a equipe não o reportou). ")
    txt += bul["label"]
    mates = []
    if status is not None and len(status):
        for r in status[(status.team_id == tid) & (status.player_id != pid)].itertuples():
            nm = names.get(int(r.player_id)) or (lambda s: f"{s.partition(', ')[2]} {s.partition(', ')[0]}".strip())(str(r.player))
            mates.append(f"{nm}: {ST_TXT.get(str(r.status).lower(), str(r.status))}")
    alerts = list(rot.get("alerts", [])) if rot else []
    absent = (rot or {}).get("absent", {})
    if absent and absent.get("min", 0) >= 0.08:
        alerts.append(f"Desfalques somam {pc(absent['min'])} dos minutos e {pc(absent.get('fga', 0))} dos arremessos da equipe na temporada: responsabilidades podem mudar.")
    return dict(status=st, label=lab, txt=txt, bulletin=bul, teammates=mates, alerts=alerts)


# ------------------------------------------------------------------ montagem
def side_word(side):
    return "mais de" if side == "Over" else "menos de"


def judge(val, line, side, tol=0.0):
    """+1 a favor do lado da seleção, −1 contra, 0 neutro."""
    if val is None or not np.isfinite(val):
        return 0
    d = (val - line) if side == "Over" else (line - val)
    return 1 if d > tol else -1 if d < -tol else 0


def build_one(sel, ctx):
    m, side, line = sel.metric, sel.side, float(sel.line)
    pid, tid = int(sel.player_id), None
    pr = ctx["proj"]
    prow = pr[(pr.game_id == sel.game_id) & (pr.player_id == pid)]
    if prow.empty:
        return None
    pj = prow.iloc[0]
    tid = int(pj.team_id)
    oid = int(pj.opp_team_id)
    fx = ctx["fx"][ctx["fx"].game_id == sel.game_id].iloc[0]
    home, away = int(fx.home_team_id), int(fx.away_team_id)
    pot = ctx["pots"][sel.game_id]
    fr = player_frame(ctx["p"], ctx["t"], pid, tid, ctx["target"])
    sus = sustain(fr, m)
    S, L10, L5 = sus["W"]["Temporada"], sus["W"]["L10"], sus["W"]["L5"]
    min_exp = float(pj.v3_min)
    refs = dict(v3=jf(pj["v3_" + m]), v71_mean=jf(pj["dec_mean_" + m]), v71_med=jf(pj["dec_med_" + m]), p10=jf(pj["p10_" + m]), p90=jf(pj["p90_" + m]),
                min_v3=jf(min_exp), method=str(sel.prob_method), prob=jf(sel.chance), odd_min=jf(sel.odd_min))
    refs["method_lbl"] = "distribuição empírica por faixa (V7.1, método congelado)" if refs["method"] == "empirica_por_faixa" else "binomial negativa (V7.1, método congelado)"
    refs["note"] = ("A linha é comparada com a média V7.1 e a mediana V7.1; a probabilidade experimental vem da distribuição V7.1 "
                    f"({refs['method_lbl']}). O V3 aparece só como referência de média da temporada e não sustenta a probabilidade.")
    link = pot_link(pot, ctx["lg"], tid, oid, m, L10, min_exp, line, side)
    dfn = defense_layers(ctx["dt"], ctx["cur"], oid, m, ctx["lg"])
    sim = similar(fr, ctx["dt"], oid, m, ctx["cur"], line, side)
    av = availability(pid, tid, ctx["status"], ctx["bul"], ctx["rots"].get((sel.game_id, tid)), ctx["names"])
    cls = ctx["classes"]
    crow = cls[(cls.game_id == sel.game_id) & (cls.player_id == pid) & (cls.metric == m)]
    cr = crow.iloc[0] if len(crow) else None

    fav, con, neu = [], [], []

    def put(j, txt, fam):
        (fav if j > 0 else con if j < 0 else neu).append(dict(t=txt, fam=fam))
    # sinais que compartilham informação (temporada, L5, L10, projeção, cadeia) NÃO são contados como confirmações independentes
    if L10:
        hits = int((fr.tail(10)[m] > line).sum() if side == "Over" else (fr.tail(10)[m] < line).sum())
        put(judge(L10[m], line, side), f"Produção recente: L10 {f(L10[m])} e L5 {f(L5[m])} {ML[m]} por jogo; {hits} de {L10['n']} do lado da seleção (linha {f(line)}).", "recente")
    if S:
        put(judge(S[m], line, side), f"Temporada: {f(S[m])} {ML[m]} por jogo em {S['n']} jogos.", "temporada")
    jm_ = (judge(refs["v71_mean"], line, side), judge(refs["v71_med"], line, side))
    put(jm_[0] if jm_[0] == jm_[1] else 0, f"Modelo{' (dividido entre média e mediana)' if jm_[0] != jm_[1] else ''}: média V7.1 {f(refs['v71_mean'])} e mediana V7.1 {f(refs['v71_med'])} contra a linha {f(line)}; "
        f"probabilidade experimental {pc(refs['prob'])} pela {refs['method_lbl']}. Usa a mesma história do jogador que a temporada e o L10.", "modelo")
    def_div = None
    if dfn:
        dv = (dfn["rel"] - 1) if dfn["rel"] is not None else dfn["p100_rel"]
        jd = 0 if dv is None or abs(dv) < 0.03 else (1 if (dv > 0) == (side == "Over") else -1)
        ab, rl = dfn["p100_rel"], (dfn["rel"] - 1) if dfn["rel"] is not None else None
        if ab is not None and rl is not None and abs(ab) >= 0.03 and abs(rl) >= 0.03 and np.sign(ab) != np.sign(rl):
            def_div = (f"Concessão absoluta e relativa divergem: {ABBR.get(oid)} cede {sg(100 * ab, 0)}% de {ML[m]} por posse vs. liga, "
                       f"mas {pc(dfn['rel'])} do que os ataques enfrentados costumavam produzir "
                       f"({'enfrentou ataques fortes nessa métrica' if ab > 0 else 'enfrentou ataques fracos nessa métrica'}). "
                       "A leitura da defesa fica inconclusiva.")
            jd = 0
        put(jd, (def_div or f"Defesa de {ABBR.get(oid)} (uma evidência): cede {sg(100 * dfn['p100_rel'], 0)}% de {ML[m]} por posse vs. liga"
                 + (f", {pc(dfn['rel'])} do que os ataques enfrentados costumavam produzir" if dfn["rel"] is not None else "") + "."), "defesa")
    if L10 and np.isfinite(min_exp):
        dmin = min_exp - L10["mins"]
        jm = 0 if abs(dmin) < 2 else (1 if (dmin > 0) == (side == "Over") else -1)
        put(jm, f"Minutos: V3 espera {f(min_exp, 0)} min; L10 {f(L10['mins'], 0)} min; temporada {f(S['mins'], 0)} min.", "minutos")
    d5 = sus["l5"]
    if d5 and d5.get("parts") and d5["kind"] in ("eficiência", "participação") and ((d5["delta"] > 0) == (side == "Over")):
        con.append(dict(t=f"A tendência recente a favor vem de {d5['kind']}, que oscila mais de jogo para jogo.", fam="sustentação"))
    # contexto, nunca confirmação: a cadeia do potencial reusa as taxas recentes; semelhantes com n ≤ 4 são só descrição
    if link["chain"] is not None:
        neu.append(dict(t=f"Cadeia do potencial coletivo: {f(link['chain'])} ({link['chain_txt']}). Usa as mesmas taxas recentes do jogador e o mesmo minuto do V3: "
                          "é contexto e não confirma a projeção.", fam="potencial"))
    if sim and sim.get("n"):
        if sim.get("insufficient"):
            neu.append(dict(t=f"Adversários semelhantes: {sim['summary'].split(' Descritivo')[0]}", fam="semelhantes"))
        else:
            put(judge(sim["mean"], line, side), f"Adversários semelhantes (descritivo): {sim['summary'].split(' Descritivo')[0]}", "semelhantes")
    rch = rotation_changes(ctx["p"], fr, tid)
    for x in rch:
        x["txt"] = f"{ctx['names'].get(x['pid'], x['pid'])}: {x['txt']}"
    sus["structural"]["rotation"] = [x["txt"] for x in rch]
    if rch:
        sus["structural"]["txt"] += " Alterações de rotação no período: " + "; ".join(x["txt"] for x in rch) + "."

    risks = []
    if cr is not None and isinstance(cr.risks, str) and cr.risks.strip():
        risks += [x.strip() for x in cr.risks.split(" | ") if x.strip()]
    elif isinstance(sel.risks, str) and sel.risks.strip():
        risks += [x.strip() for x in sel.risks.split(" | ") if x.strip()]
    if av["status"] in ("questionable", "doubtful", "probable"):
        risks.append(f"Boletim: {av['label']}.")
    mins10 = fr.tail(10).mins
    if len(mins10) >= 5:
        cv = mins10.std() / mins10.mean()
        med = mins10.median()
        low = int((mins10 < 0.75 * med).sum())
        if cv >= 0.2 or low:
            risks.append(f"Minutos voláteis: L10 entre {f(mins10.min(), 0)} e {f(mins10.max(), 0)} min (CV {f(cv, 2)}); {low} atuação(ões) abaixo de 75% da mediana ({f(med, 0)}).")
    risks += av["alerts"]
    unavail = [TRACKING[m], "Escalação titular e plano de minutos da comissão técnica não são públicos antes do jogo.",
               "Posição oficial PG/SG/SF/PF/C não está em fonte acessível; usamos a listada na ESPN e funções estatísticas (proxy)."]
    conds = []
    # extrapolações de taxa média (não são limites): produção esperada mantendo a taxa por minuto e uma quantidade de minutos
    if L10 and np.isfinite(min_exp):
        rate = L10[m + "_pm"] if m != "fg3m" else L10["fg3a_pm"] * L10["p3"]
        rate_s = S[m + "_pm"] if m != "fg3m" else S["fg3a_pm"] * S["p3"]
        if rate and rate > 0:
            conds.append(f"Extrapolação de média, não limite: mantendo a taxa do L10 ({f(rate, 3)} {ML[m]}/min), {f(min_exp, 0)} min (V3) dariam cerca de "
                         f"{f(rate * min_exp)}; com a taxa da temporada ({f(rate_s, 3)}/min), cerca de {f(rate_s * min_exp)}. Linha {f(line)} ({side_word(side)}).")
    if m == "fg3m" and L10 and S and np.isfinite(S["p3"]):
        conds.append(f"Volume e acerto: {f(L10['fg3a'])} tentativas de 3 por jogo no L10 com {pc(S['p3'], 1)} de acerto (temporada) dão cerca de {f(L10['fg3a'] * S['p3'])} cestas.")
    if m == "pts" and L10 and S and np.isfinite(S["ts"]):
        conds.append(f"Volume e eficiência: {f(L10['tsa'])} tentativas (FGA + 0,44·FTA) por jogo no L10 com TS% {pc(S['ts'], 1)} (temporada) dão cerca de {f(L10['tsa'] * 2 * S['ts'])} pontos.")
    rr = pot["table"]
    pr_ = rr[(rr.metric == "poss") & (rr.side == "total")]
    if len(pr_):
        conds.append(f"Ritmo perto do esperado: {f(pot['poss'])} posses por equipe (faixa 80% {f(pr_.lo.iloc[0])}–{f(pr_.hi.iloc[0])}).")
    conds.append("Status mantido até o T-15 e nenhuma mudança de rotação relevante no boletim seguinte.")

    main_for = next((x["t"] for x in fav if x["fam"] in ("recente", "modelo")), None)
    main_con = next((x["t"] for x in con), None)
    concl = (f"{side_word(side).capitalize()} {f(line)} {ML[m]}. A favor: {main_for or 'nenhum sinal individual claro'} "
             f"Contra: {(main_con or 'nenhum sinal contrário nos dados usados (não é garantia)').rstrip('.')}. "
             f"{sus['structural']['label'][0].upper() + sus['structural']['label'][1:]}. "
             "Temporada, L5, L10, V7.1 e a cadeia do potencial compartilham a mesma informação do jogador: a quantidade de sinais na mesma direção não mede confiança."
             + (f" {def_div}" if def_div else ""))
    axes = dict(
        convergence=dict(label=klass_lbl(str(sel.klass)), txt=(f"Força combinada {f(cr.score, 2)} (individual {f(cr.si, 2)}, adversário {f(cr.sa, 2)}; destaque principal ≥ 1,00, secundário ≥ 0,50). "
                                                     "Mede quantos sinais apontam no mesmo sentido, não a chance de acerto." if cr is not None else "Classificação existente.")),
        structural=dict(label=sus["structural"]["label"], txt=sus["structural"]["txt"]),
        coherence=coherence(refs, line, side),
        data=data_quality(fr, S, av, link),
        risk=dict(label=f"{len(risks)} risco(s)" if risks else "nenhum registrado", txt=(risks[0].split(":")[0] + (f" e mais {len(risks) - 1}" if len(risks) > 1 else "") + " (lista completa em Riscos contextuais).") if risks else "Nenhum risco contextual identificado (não confundir com ausência de evidências contrárias)."),
        uncertainty=dict(label=f"V7.1 10–90%: {f(refs['p10'], 0)}–{f(refs['p90'], 0)}",
                         txt=f"Intervalo de {f(refs['p90'] - refs['p10'], 0)} {ML[m]} para uma linha de {f(line)}; probabilidade experimental {pc(refs['prob'])} "
                             "(registro prospectivo ainda curto para atestar calibração)."),
    )
    synth = synthesis(m, side, line, S, L5, L10, sus, dfn, def_div, link, sim, axes, av, refs, min_exp, concl)
    return dict(
        key=f"{sel.game_id}|{pid}|{m}", game_id=sel.game_id, game=sel.game, tip=sel.tip, start_utc=str(sel.start_utc), player_id=pid, player=sel.player,
        team=ABBR.get(tid), opp=ABBR.get(oid), metric=m, side=side, line=line, klass=str(sel.klass), strength=str(sel.strength),
        score=jf(cr.score) if cr is not None else None, refs=refs, potential=link, sustain={k: v for k, v in sus.items() if k != "W"},
        defense=dfn, similar=sim, availability=av, fav=fav, con=con, neutral=neu, risks=risks, unavailable=unavail, conditions=conds,
        conclusion=concl, axes=axes, n_risks=len(risks), synthesis=synth)


VOL = dict(pts=("tsa", "tentativas (FGA + 0,44·FTA)"), reb=("game_reb", "rebotes registrados no jogo"), ast=("mates_fgm", "cestas dos companheiros"), fg3m=("fg3a", "tentativas de 3"))


def synthesis(m, side, line, S, L5, L10, sus, dfn, def_div, link, sim, axes, av, refs, min_exp, concl):
    """Item 9: síntese compacta ao fim de cada destaque (só dados já calculados acima)."""
    vk, vl = VOL[m]
    pr = sus.get("prior")
    rows = [
        ["Tendência individual", f"temporada {f(S[m])} · L10 {f(L10[m])} · L5 {f(L5[m])}" + (f" · 10 antes do L5 {f(pr['base'])}" if pr and pr.get("base") is not None else "")
         + f" — {sus['structural']['label']}"],
        ["Volume", f"{vl}: temporada {f(S[vk])} · L10 {f(L10[vk])} · L5 {f(L5[vk])}"],
        ["Minutos", f"temporada {f(S['mins'], 0)} · L10 {f(L10['mins'], 0)} · L5 {f(L5['mins'], 0)} · V3 hoje {f(min_exp, 0)}"],
        ["Concessão", (def_div or (f"{sg(100 * dfn['p100_rel'], 0)}% por posse vs. liga; relativa {pc(dfn['rel'])}" if dfn else "—"))],
        ["Potencial coletivo", "; ".join(f"{r['lab']} {r['val']} ({r['rel']}, {r['tier']})" for r in link["rows"][:2]) + " — contexto, não confirmação"],
        ["Histórico comparável", (sim["summary"].split(" Descritivo")[0] if sim and sim.get("n") else "sem jogos comparáveis na temporada")],
        ["Coerência matemática", axes["coherence"]["txt"]],
        ["Disponibilidade", av["txt"]],
        ["Conclusão", concl],
    ]
    return rows


def coherence(refs, line, side):
    vals = dict(V3=refs["v3"], **{"média V7.1": refs["v71_mean"], "mediana V7.1": refs["v71_med"]})
    js = {k: judge(v, line, side) for k, v in vals.items()}
    agree = [k for k, j in js.items() if j > 0]
    against = [k for k, j in js.items() if j < 0]
    lab = "coerente" if len(agree) == 3 else "dividida" if agree and against else "na linha" if not agree and not against else "parcial"
    return dict(label=lab, txt=", ".join(f"{k} {f(v)}" for k, v in vals.items()) + f" × linha {f(line)} ({side_word(side)}): "
                + (f"{len(agree)} de 3 referências do lado da seleção" + (f"; contra: {', '.join(against)}" if against else "") + "."))


def data_quality(fr, S, av, link):
    bits, miss = [], []
    n = len(fr)
    bits.append(f"{n} jogos dele na temporada")
    if n < 10:
        miss.append("amostra curta")
    l10 = fr.tail(10)
    if l10.mins.isna().any():
        miss.append("minutos ausentes em parte do L10")
    if av["bulletin"]["time"]:
        bits.append(f"boletim das {av['bulletin']['time']}")
    else:
        miss.append("sem boletim oficial")
    lab = "sem lacunas nas fontes disponíveis" if not miss else "com lacunas nas fontes disponíveis"
    return dict(label=lab, txt="; ".join(bits) + (f". Lacunas: {', '.join(miss)}." if miss else ".")
                + " Tracking, titularidade e plano de minutos continuam indisponíveis.")


def run(players, teams, rec_dir, sel_path, classes_path, out, mode, names=None, now=None):
    now = now or pd.Timestamp.now(tz="UTC")
    rec = Path(rec_dir)
    fxa = pd.read_csv(rec / "fixtures.csv", dtype={"game_id": str})
    proj = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str})
    man = json.loads((rec / "manifest.json").read_text()) if (rec / "manifest.json").exists() else {}
    target = man.get("target_date") or str(proj.target_date.iloc[0])
    status = pd.read_csv(rec / "status_pre_jogo.csv") if (rec / "status_pre_jogo.csv").exists() else None
    sel = pd.read_csv(sel_path, dtype={"game_id": str})
    sel = sel[sel.best.astype(str).str.lower() == "true"]
    classes = pd.read_csv(classes_path, dtype={"game_id": str}) if classes_path and Path(classes_path).exists() else pd.DataFrame(
        columns=["game_id", "player_id", "metric", "score", "si", "sa", "risks"])
    p, t = PT.load(players, teams)
    p, t = p[p.game_date < pd.Timestamp(target)], t[t.game_date < pd.Timestamp(target)]
    assert str(t.game_date.max().date()) < target, "base contém jogos da própria rodada"
    g = PT.team_games(t)
    lg = PT.League(g)
    lgt = PT.league_team_table(g, target)
    dt, cur = defense_table(g, target)
    names = dict(names or {})
    if status is not None:
        for r in status.itertuples():
            if isinstance(getattr(r, "player", None), str) and int(r.player_id) not in names:
                last, _, first = r.player.partition(", ")
                names[int(r.player_id)] = f"{first} {last}".strip()
    pots, rots = {}, {}
    for gid in sel.game_id.unique():
        fx = fxa[fxa.game_id == gid].iloc[0]
        h, a = int(fx.home_team_id), int(fx.away_team_id)
        pots[gid] = PT.game_potential(g, lg, h, a, target, lgt)
        for tid in (h, a):
            try:
                sh = PT.player_shares(p, t, tid, target)
                rots[(gid, tid)] = PT.rotation(proj[proj.game_id == gid], status, sh, tid, names)
            except Exception as ex:   # noqa: BLE001
                print(f"::warning::rotação {gid}/{tid}: {ex!r}")
    ctx = dict(p=p, t=t, proj=proj, fx=fxa, target=target, pots=pots, rots=rots, lg=lg, dt=dt, cur=cur, status=status, bul=bulletin_info(status),
               names=names, classes=classes)
    items, fails = [], []
    for r in sel.itertuples():
        try:
            x = build_one(r, ctx)
            if x:
                items.append(x)
        except Exception as ex:   # noqa: BLE001 — um destaque com falha não derruba os demais
            import traceback
            traceback.print_exc()
            fails.append(f"{r.player} {r.metric}: {ex!r}")
    doc = dict(target_date=target, mode=mode, mode_label=MODE_LBL.get(mode, mode), generated_at_utc=now.isoformat(), selections=Path(sel_path).name,
               bulletin=ctx["bul"], items=items, failures=fails,
               ordering_note="A ordem dos destaques não é ranking de probabilidade de acerto.")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    fo = out / f"BDH_{target}_{mode}_EVIDENCIA_{now:%Y%m%dT%H%M%SZ}.json"
    if fo.exists():
        raise SystemExit(f"{fo} já existe; nada foi sobrescrito")
    fo.write_text(json.dumps(doc, ensure_ascii=False, default=lambda o: jf(o) if isinstance(o, (np.floating, np.integer)) else str(o)), encoding="utf-8")
    return fo, doc


# ------------------------------------------------------------------ item 13: desempenho acumulado (auditoria)
def wilson(k, n, z=1.645):
    if not n:
        return (np.nan, np.nan)
    p_ = k / n
    d = 1 + z * z / n
    c = (p_ + z * z / (2 * n)) / d
    h = z * np.sqrt(p_ * (1 - p_) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


A1_START = "2026-12-03"   # mesma data de ops/book_audit.py (regra A1: cartão só com preço real)


def cumulative_html(ledger):
    """Desempenho acumulado das seleções registradas antes do jogo (records/ops/selecoes_resultado.csv): geral, calibração,
    por métrica, classe e direção, com IC 90% (Wilson). Descritivo; nada aqui altera modelo, critério ou registro."""
    import html as _h
    L = pd.read_csv(ledger, dtype={"game_id": str})
    L = L[L.resultado.isin(["bateu", "não bateu"])].copy()
    if L.empty:
        return ""
    L["ok"] = (L.resultado == "bateu").astype(int)
    order = {"PRELIMINAR": 0, "T60": 1, "T30": 2, "T15": 3}
    L["_o"] = L["mode"].map(order).fillna(0)
    L = L.sort_values("_o").drop_duplicates(["target_date", "game_id", "player_id", "metric", "side", "line"], keep="last")

    def row(lab, v):
        n, k = len(v), int(v.ok.sum())
        lo, hi = wilson(k, n)
        exp = v.chance.mean()
        return (f"<tr><td>{_h.escape(str(lab))}</td><td>{n}</td><td>{k}</td><td>{pc(k / n if n else np.nan)}</td><td>{pc(lo)}–{pc(hi)}</td>"
                f"<td>{pc(exp)}</td><td>{sg(100 * (k / n - exp), 0) if n else '—'} p.p.</td></tr>")
    head = "<tr><th>Grupo</th><th>n</th><th>Bateram</th><th>Taxa</th><th>IC 90%</th><th>Prob. média registrada</th><th>Real − registrado</th></tr>"
    parts = [row("Todas", L)]
    L["faixa"] = pd.cut(L.chance, [0, 0.55, 0.60, 0.65, 1.0], labels=["50–55%", "55–60%", "60–65%", "≥ 65%"], right=False)
    cal = "".join(row(f"prob. {b}", v) for b, v in L.groupby("faixa", observed=True))
    met = "".join(row(ML.get(m, m), v) for m, v in L.groupby("metric"))
    kl = "".join(row(klass_lbl(k), v) for k, v in L.groupby("klass"))
    dr = "".join(row("Mais de (Over)" if d == "Over" else "Menos de (Under)", v) for d, v in L.groupby("side"))
    brier = float(((L.chance - L.ok) ** 2).mean())
    days = L.target_date.nunique()
    a1 = str(A1_START)
    era = "".join(row(lab, v) for lab, v in (("Antes da regra A1 (sem exigir preço real)", L[L.target_date.astype(str) < a1]),
                                             ("Com a regra A1 (só preço real ‘vale’)", L[L.target_date.astype(str) >= a1])) if len(v))
    tb = lambda t, body: f"<h3>{t}</h3><div class='tw'><table>{head}{body}</table></div>"   # noqa: E731
    return ("<div class='card'><h2>Desempenho acumulado das seleções (registro prospectivo)</h2>"
            f"<p class='mu'>{len(L)} seleções únicas em {days} rodada(s) (a última edição antes do jogo vale; duplicatas entre edições não contam duas vezes). "
            "As seleções passaram a ser registradas a partir de 30/11; o livro de confirmação do V7.1 começou em 29/11, por isso tem uma rodada a mais. "
            f"Desde {pd.Timestamp(a1):%d/%m}, só entra seleção com preço real na última coleta antes do jogo (regra A1); as rodadas anteriores ficam como foram gravadas. "
            f"Brier {f(brier, 3)} (0 = perfeito; 0,25 = chutar 50%). IC 90% de Wilson. Com amostra deste tamanho os intervalos são largos: "
            "nada aqui permite concluir que o método funciona ou falha, e nenhum modelo ou critério é ajustado por estes números.</p>"
            + tb("Geral", "".join(parts)) + (tb("Por regra de seleção", era) if era else "") + tb("Calibração das probabilidades (faixas da probabilidade experimental)", cal)
            + tb("Por métrica", met) + tb("Por classificação", kl) + tb("Por direção", dr)
            + "<p class='mu'>Qualidade das leituras contextuais: ver os blocos do potencial (decomposição do erro e hipóteses H9–H16), "
              "que separam erro de ambiente, minutos, participação e eficiência.</p></div>")


def latest(out, target, mode, kind, ext):
    fs = sorted(Path(out).glob(f"BDH_{target}_{mode}_{kind}_*.{ext}"), key=lambda q: q.stem.rsplit("_", 1)[-1])
    return fs[-1] if fs else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--rec-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--mode", default="PRELIMINAR"); ap.add_argument("--selections"); ap.add_argument("--classes")
    ap.add_argument("--no-names", action="store_true")
    z = ap.parse_args()
    man = json.loads((Path(z.rec_dir) / "manifest.json").read_text())
    target = man["target_date"]
    sel = z.selections or latest(z.out, target, z.mode, "SELECOES", "csv")
    if not sel:
        print("EVIDENCIA: nenhuma seleção nesta execução")
        return
    cls = z.classes or (Path(str(sel).replace("_SELECOES_", "_CLASSES_")) if Path(str(sel).replace("_SELECOES_", "_CLASSES_")).exists() else None)
    names = {}
    if not z.no_names:
        try:
            import report_game as rg
            names = rg.load_registry()[0]
        except Exception as ex:  # noqa: BLE001
            print("::warning::nomes indisponíveis", repr(ex))
    fo, doc = run(z.players, z.teams, z.rec_dir, sel, cls, z.out, z.mode, names)
    print(json.dumps(dict(evidencia=fo.name, destaques=len(doc["items"]), falhas=doc["failures"]), ensure_ascii=False))


if __name__ == "__main__":
    main()
