"""BDH — potencial estatístico do confronto (inteligência contextual independente; pedido do Eduardo em 01/12, §2–§7, §9–§10, §20).

Responde, antes do jogo e só com jogos ANTERIORES à data da rodada:
  1. Quantas oportunidades estatísticas a partida deve oferecer (posses, arremessos, erros, rebotes disponíveis,
     assistências, três, lances livres, turnovers, roubos, tocos, faltas, pontos), por equipe e no total.
  2. Valores absolutos, por 100 posses (ajustados pelo ritmo) e relativos à liga, com a referência histórica
     (produção própria e concessão do adversário) e a média da liga.
  3. Uma classificação descritiva por métrica (potencial elevado / moderado / reduzido / sinais conflitantes /
     dados insuficientes) com o motivo.
  4. Como as oportunidades se distribuem dentro de cada equipe (participação nos arremessos, três, lances livres,
     rebotes, assistências, uso, minutos) e a distribuição dos 240 minutos projetados pelo motor congelado.

Regras (§25): não altera V3/V7.1 nem entra em nenhuma projeção; não usa linhas de mercado; não inventa tracking
(Potential Assists, Rebound Chances e Touches NÃO existem na base: tudo que se aproxima deles é proxy e vem rotulado);
o arquivo *_POTENCIAL_<stamp>.csv é gravado uma única vez por execução e é o que a auditoria compara com o realizado.

Como o esperado é formado (fixo, documentado em docs/POTENCIAL.md; não foi ajustado a resultados):
  - taxas de contagem por 100 posses: liga × (produção própria ajustada ÷ liga) × (concessão do adversário ajustada ÷ liga);
  - percentuais: produção própria + concessão do adversário − liga (aditivo);
  - posses: liga × (posses A ÷ liga) × (posses B ÷ liga);
  - "ajustada" = corrigida pela força dos adversários já enfrentados (um passo) e pelo fator de mando da liga;
  - três janelas (temporada, L10, L5) combinadas com pesos fixos 0,5 / 0,3 / 0,2;
  - arremessos convertidos, errados, pontos, assistências e rebotes saem por identidade das taxas acima
    (ex.: errados = tentativas − convertidos), para a leitura ser coerente (§7).
"""
import argparse
import html
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

SP = ZoneInfo("America/Sao_Paulo")
ABBR = dict(zip(range(1610612737, 1610612767),
                "ATL BOS CLE NOP CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHX POR SAC SAS OKC TOR UTA MEM WAS DET CHA".split()))
W = dict(season=0.5, l10=0.3, l5=0.2)          # pesos fixos das janelas (não calibrados em resultados)
Z_CUT = 0.5                                     # |z| ≥ 0,5 desvio entre médias das equipes = elevado/reduzido
MIN_GAMES = 5
RATE_STATS = ["fg2a", "fg3a", "fta", "tov", "stl", "blk", "pf"]          # contagens por 100 posses
PCT_STATS = ["fg2_pct", "fg3_pct", "ft_pct", "ast_rate", "oreb_share"]   # percentuais (aditivos)
OWN_ONLY = {"ft_pct"}                                                     # a defesa praticamente não influencia
# indicador -> (rótulo, casas decimais, é percentual)
IND = {
    "poss": ("Posses por equipe (total = média do confronto)", 1, False), "pace": ("Pace (posses normalizadas para 48 min)", 1, False),
    "fga": ("Arremessos tentados (FGA)", 1, False), "fgm": ("Arremessos convertidos (FGM)", 1, False),
    "miss": ("Arremessos errados", 1, False), "fg_pct": ("Aproveitamento geral (FG%)", 1, True),
    "fg2_pct": ("Aproveitamento de 2 (2P%)", 1, True), "fg3_pct": ("Aproveitamento de 3 (3P%)", 1, True),
    "fg3a": ("Tentativas de 3 (3PA)", 1, False), "fg3m": ("Cestas de 3 (3PM)", 1, False),
    "efg": ("eFG%", 1, True), "ts": ("TS%", 1, True),
    "reb_avail": ("Rebotes disponíveis (registrados a partir dos erros)", 1, False), "oreb": ("Rebotes ofensivos", 1, False), "dreb": ("Rebotes defensivos", 1, False),
    "oreb_share": ("Rebotes ofensivos capturados (% das chances)", 1, True),
    "ast": ("Assistências esperadas (equipe)", 1, False), "ast_rate": ("Cestas assistidas (%)", 1, True),
    "fta": ("Lances livres tentados", 1, False), "ft_pct": ("Lances livres (FT%)", 1, True),
    "tov": ("Turnovers", 1, False), "stl": ("Roubos", 1, False), "blk": ("Tocos", 1, False), "pf": ("Faltas", 1, False),
    "pts": ("Pontos esperados", 1, False), "ortg": ("Pontos por 100 posses (ORtg)", 1, False),
}
MAIN_TABLE = ["poss", "fga", "fg_pct", "miss", "reb_avail", "ast", "fg3a", "pts"]   # tabela obrigatória do §20
CLASS_LBL = dict(contexto="Contextual (baixa previsibilidade)", elevado="Potencial elevado", moderado="Potencial moderado", reduzido="Potencial reduzido",
                 conflito="Sinais conflitantes", insuficiente="Dados insuficientes")


def e(x):
    return html.escape(str(x))


def fmt(x, d=1, pct=False):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    if not np.isfinite(x):
        return "—"
    return (f"{100 * x:.{d}f}%" if pct else f"{x:.{d}f}").replace(".", ",")


# ------------------------------------------------------------------ base
def load(players, teams):
    p = pd.read_parquet(players) if isinstance(players, (str, Path)) else players.copy()
    t = pd.read_parquet(teams) if isinstance(teams, (str, Path)) else teams.copy()
    for d in (p, t):
        d.columns = d.columns.str.lower()
        d["game_id"] = d.game_id.astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(10)
        d["game_date"] = pd.to_datetime(d.game_date).dt.tz_localize(None).dt.normalize()
        for c in ("team_id", "opp_team_id") + (("player_id",) if "player_id" in d.columns else ()):
            d[c] = pd.to_numeric(d[c]).astype("int64")
    if "minutes_numeric" not in p.columns:
        p["minutes_numeric"] = p["min"].astype(float)
    p["mins"] = p.minutes_numeric.astype(float)
    return p, t


def team_games(t):
    """Uma linha por equipe-jogo: produção própria (sem prefixo) e o que o adversário fez nesse jogo (al_*)."""
    t = t.copy()
    if "poss" not in t.columns or t["poss"].isna().any():
        t["poss"] = t.fga - t.oreb + t.tov + 0.44 * t.fta
    if "pace" not in t.columns or t["pace"].isna().any():
        t["pace"] = t.poss * 48 / t["min"].astype(float).clip(lower=48)
    t["fg2a"], t["fg2m"] = t.fga - t.fg3a, t.fgm - t.fg3m
    t["miss"] = t.fga - t.fgm
    base = ["poss", "pace", "fga", "fgm", "fg2a", "fg2m", "fg3a", "fg3m", "fta", "ftm", "oreb", "dreb", "reb", "ast", "tov", "stl", "blk", "pf", "pts", "miss"]
    opp = t[["game_id", "team_id"] + base].rename(columns={"team_id": "opp_team_id", **{c: "al_" + c for c in base}})
    g = t.merge(opp, on=["game_id", "opp_team_id"], how="inner")
    g["home"] = pd.to_numeric(g["home"].map({True: 1, False: 0, 1: 1, 0: 0}), errors="coerce") if "home" in g.columns else np.nan
    g["glen"] = g["min"].astype(float).clip(lower=48) if "min" in g.columns else 48.0
    return g.sort_values(["team_id", "game_date", "game_id"]).reset_index(drop=True)


def window_stats(rows, pre=""):
    """Totais de uma janela de jogos (pre='' = produção própria; 'al_' = o que os adversários fizeram = concessão)."""
    s = {c: rows[pre + c].sum() for c in ["poss", "fga", "fgm", "fg2a", "fg2m", "fg3a", "fg3m", "fta", "ftm", "oreb", "reb", "ast", "tov", "stl", "blk", "pf", "pts", "miss"]}
    opp = "al_" if pre == "" else ""
    s["opp_dreb"] = rows[opp + "dreb"].sum()
    n = len(rows)
    poss = s["poss"] or np.nan
    out = {k: 100 * s[k] / poss for k in RATE_STATS}
    out.update(poss=s["poss"] / n if n else np.nan, pace=rows["pace"].mean() if n else np.nan,
               fg2_pct=s["fg2m"] / s["fg2a"] if s["fg2a"] else np.nan, fg3_pct=s["fg3m"] / s["fg3a"] if s["fg3a"] else np.nan,
               ft_pct=s["ftm"] / s["fta"] if s["fta"] else np.nan, ast_rate=s["ast"] / s["fgm"] if s["fgm"] else np.nan,
               oreb_share=s["oreb"] / (s["oreb"] + s["opp_dreb"]) if (s["oreb"] + s["opp_dreb"]) else np.nan,
               reb_per_miss=(s["oreb"] + s["opp_dreb"]) / s["miss"] if s["miss"] else np.nan, n=n,
               # referência histórica simples (médias por jogo), para comparação com o realizado
               **{f"pg_{k}": s[k] / n if n else np.nan for k in ["fga", "fgm", "fg3a", "fg3m", "fta", "oreb", "reb", "ast", "tov", "stl", "blk", "pf", "pts", "miss"]})
    return out


class League:
    """Médias da liga até a véspera (temporada atual; com < 150 jogos, inclui a anterior) e fatores de mando."""

    def __init__(self, g):
        self.g = g
        cur = g.season_label.max()
        L = g[g.season_label == cur]
        if L.game_id.nunique() < 150:
            L = g
        self.rows = L
        self.all = window_stats(L)
        self.home = window_stats(L[L.home == 1])
        self.away = window_stats(L[L.home == 0])
        # dispersão entre equipes (médias de temporada) para classificar o ambiente sem usar só ranking
        per_team = {tid: {k: float(np.nanmean(v)) for k, v in realized_table(x).items()} for tid, x in L.groupby("team_id") if len(x) >= MIN_GAMES}
        self.team_sd = {k: float(np.nanstd([v[k] for v in per_team.values()], ddof=1)) if len(per_team) > 2 else np.nan for k in IND}
        self.mean = derive(self.all)
        # dispersão jogo a jogo (equipe), usada na auditoria para dizer se o realizado ficou dentro do normal
        self.game_sd = {k: float(np.nanstd(v, ddof=1)) for k, v in realized_table(L).items() if k in IND}

    def home_factor(self, k, is_home):
        side = self.home if is_home else self.away
        if k in PCT_STATS:
            return side[k] - self.all[k]
        if k == "poss":
            return 0.0
        return side[k] / self.all[k] if self.all[k] else 1.0


def realized_table(rows):
    """Valores realizados por equipe-jogo nas mesmas definições do esperado (para dispersão e auditoria)."""
    r = rows
    out = dict(poss=r.poss, pace=r.pace, fga=r.fga, fgm=r.fgm, miss=r.miss, fg_pct=r.fgm / r.fga, fg2_pct=r.fg2m / r.fg2a,
               fg3_pct=r.fg3m / r.fg3a.replace(0, np.nan), fg3a=r.fg3a, fg3m=r.fg3m, efg=(r.fgm + 0.5 * r.fg3m) / r.fga,
               ts=r.pts / (2 * (r.fga + 0.44 * r.fta)), reb_avail=r.oreb + r.al_dreb, oreb=r.oreb, dreb=r.dreb,
               oreb_share=r.oreb / (r.oreb + r.al_dreb), ast=r.ast, ast_rate=r.ast / r.fgm, fta=r.fta, ft_pct=r.ftm / r.fta.replace(0, np.nan),
               tov=r.tov, stl=r.stl, blk=r.blk, pf=r.pf, pts=r.pts, ortg=100 * r.pts / r.poss)
    return {k: pd.Series(v).astype(float).values for k, v in out.items()}


def derive(rate, poss=None):
    """Da taxa (por 100 posses / percentuais) para valores por jogo, por identidade (coerência entre métricas, §7)."""
    poss = rate["poss"] if poss is None else poss
    f = poss / 100
    fg2a, fg3a, fta = rate["fg2a"] * f, rate["fg3a"] * f, rate["fta"] * f
    fg2m, fg3m, ftm = fg2a * rate["fg2_pct"], fg3a * rate["fg3_pct"], fta * rate["ft_pct"]
    fga, fgm = fg2a + fg3a, fg2m + fg3m
    pts = 2 * fg2m + 3 * fg3m + ftm
    miss = fga - fgm
    reb_avail = miss * rate.get("reb_per_miss", np.nan)     # rebotes que de fato saem dos erros deste time (não todo erro vira rebote)
    oreb = reb_avail * rate["oreb_share"]
    return dict(poss=poss, pace=rate.get("pace", poss), fga=fga, fgm=fgm, miss=miss, fg_pct=fgm / fga if fga else np.nan,
                fg2_pct=rate["fg2_pct"], fg3_pct=rate["fg3_pct"], fg3a=fg3a, fg3m=fg3m, efg=(fgm + 0.5 * fg3m) / fga if fga else np.nan,
                ts=pts / (2 * (fga + 0.44 * fta)) if fga else np.nan, reb_avail=reb_avail, oreb=oreb, dreb=reb_avail - oreb,
                oreb_share=rate["oreb_share"], ast=fgm * rate["ast_rate"], ast_rate=rate["ast_rate"], fta=fta, ft_pct=rate["ft_pct"],
                tov=rate["tov"] * f, stl=rate["stl"] * f, blk=rate["blk"] * f, pf=rate["pf"] * f, pts=pts, ortg=100 * pts / poss if poss else np.nan)


# ------------------------------------------------------------------ esperado do confronto
def sos(g, tid, rows, lg_team):
    """Força dos adversários enfrentados: média da concessão (e da produção) desses adversários ÷ liga, na temporada."""
    opp_def, opp_off = [], []
    for oid in rows.opp_team_id:
        o = lg_team.get(int(oid))
        if o:
            opp_def.append(o["al"])
            opp_off.append(o["own"])
    return opp_def, opp_off


def _combine(own, allowed, lg, k):
    if k in PCT_STATS:
        if k in OWN_ONLY:
            return own[k]
        return own[k] + allowed[k] - lg[k]
    return lg[k] * (own[k] / lg[k]) * (allowed[k] / lg[k]) if lg[k] else np.nan


def _adj(stats, against, lg, k, mult=True):
    """Ajuste de um passo pela força dos adversários: divide (ou subtrai) o quanto esses adversários fogem da liga."""
    if not against:
        return stats[k]
    m = np.nanmean([a[k] for a in against])
    if k in PCT_STATS:
        return stats[k] - (m - lg[k])
    return stats[k] * lg[k] / m if m else stats[k]


def combine_rates(wins, weights=None):
    """Combina as taxas das janelas com pesos fixos (as janelas se sobrepõem: o L5 também está no L10 e na temporada)."""
    weights = weights or W
    comb = {}
    keys = RATE_STATS + PCT_STATS + ["poss", "pace", "reb_per_miss"]
    for k in keys:
        vals = [(weights.get(w, 0.0), wins[w]["rate"][k]) for w in wins if weights.get(w, 0.0) > 0 and np.isfinite(wins[w]["rate"].get(k, np.nan))]
        comb[k] = sum(w * v for w, v in vals) / sum(w for w, _ in vals) if vals else np.nan
    return comb


def expected_team(g, lg, tid, oid, is_home, date, lg_team, weights=None):
    """Taxas esperadas da equipe `tid` contra `oid` (por janela e combinadas) + referências históricas."""
    pre = g[g.game_date < pd.Timestamp(date)]
    cur = pre.season_label.max()
    A = pre[(pre.team_id == tid) & (pre.season_label == cur)]
    B = pre[(pre.team_id == oid) & (pre.season_label == cur)]
    if len(A) < MIN_GAMES or len(B) < MIN_GAMES:   # início de temporada: inclui a anterior
        A, B = pre[pre.team_id == tid].tail(max(len(A), 20)), pre[pre.team_id == oid].tail(max(len(B), 20))
    opp_def_A, _ = sos(g, tid, A, lg_team)          # quem A enfrentou: o quanto esses times cedem
    _, opp_off_B = sos(g, oid, B, lg_team)          # quem B enfrentou: o quanto esses times produzem
    L = lg.all
    keys = RATE_STATS + PCT_STATS + ["poss", "reb_per_miss"]
    wins = {}
    for wname, n in (("season", None), ("l20", 20), ("l10", 10), ("l5", 5)):
        a = A if n is None else A.tail(n)
        b = B if n is None else B.tail(n)
        if len(a) == 0 or len(b) == 0:
            continue
        own, al = window_stats(a), window_stats(b, "al_")
        rate = {}
        for k in RATE_STATS + PCT_STATS:
            o_ = _adj(own, opp_def_A, L, k)
            d_ = _adj(al, opp_off_B, L, k)
            v = _combine({k: o_}, {k: d_}, L, k)
            hf = lg.home_factor(k, is_home)
            rate[k] = v + hf if k in PCT_STATS else v * hf
        rate["poss"] = L["poss"] * (own["poss"] / L["poss"]) * (window_stats(b)["poss"] / L["poss"])
        rate["pace"] = L["pace"] * (own["pace"] / L["pace"]) * (window_stats(b)["pace"] / L["pace"])
        rate["reb_per_miss"] = L["reb_per_miss"]
        wins[wname] = dict(rate=rate, n_a=len(a), n_b=len(b), own=own, al=al)
    return dict(rate=combine_rates(wins, weights), weights=weights, wins=wins, n_a=len(A), n_b=len(B), own=wins.get("season", {}).get("own"), al=wins.get("season", {}).get("al"))


def league_team_table(g, date):
    pre = g[g.game_date < pd.Timestamp(date)]
    cur = pre.season_label.max()
    S = pre[pre.season_label == cur]
    return {int(tid): dict(own=window_stats(x), al=window_stats(x, "al_")) for tid, x in S.groupby("team_id") if len(x) >= 3}


CAL_PATH = Path(__file__).with_name("potential_calibration.json")


def calibration():
    """Classe de previsibilidade e quantis dos resíduos (ops/potential_validation.py, estimados só no período de calibração)."""
    try:
        return json.loads(CAL_PATH.read_text())
    except Exception:   # noqa: BLE001
        return {}


CAL = calibration()


def tier(k):
    t = CAL.get("tiers", {}).get(k)
    return t["tier"] if t else "sem teste"


def interval(k, v, total=False):
    """Intervalo de previsão 10–90% (resíduos da calibração). No total do jogo, soma de duas equipes: largura × √2 (aproximação)."""
    q = CAL.get("intervals", {}).get(k)
    if not q or not np.isfinite(v):
        return (np.nan, np.nan)
    f = np.sqrt(2) if total else 1.0
    mid = (q["q10"] + q["q90"]) / 2
    half = (q["q90"] - q["q10"]) / 2 * f
    return (v + mid * (2 if total else 1) - half, v + mid * (2 if total else 1) + half)


def display_class(k, klass):
    """O que aparece na tela: direção só vira ‘elevado/reduzido’ em indicador com ganho preditivo demonstrado (item 1)."""
    if klass in ("insuficiente", "conflito"):
        return klass
    return klass if tier(k) == "preditivo" else "contexto"


def classify(z_main, z_short, n_ok):
    if not n_ok:
        return "insuficiente"
    if np.isfinite(z_short) and np.isfinite(z_main) and ((z_main >= Z_CUT and z_short <= -Z_CUT) or (z_main <= -Z_CUT and z_short >= Z_CUT)):
        return "conflito"
    if not np.isfinite(z_main):
        return "insuficiente"
    return "elevado" if z_main >= Z_CUT else ("reduzido" if z_main <= -Z_CUT else "moderado")


def game_potential(g, lg, home, away, date, lg_team=None, weights=None):
    """Potencial do confronto: valores esperados por equipe e total, referências e classe por indicador."""
    lg_team = lg_team if lg_team is not None else league_team_table(g, date)
    ex = {home: expected_team(g, lg, home, away, True, date, lg_team, weights), away: expected_team(g, lg, away, home, False, date, lg_team, weights)}
    poss = (ex[home]["rate"]["poss"] + ex[away]["rate"]["poss"]) / 2     # as duas equipes têm praticamente as mesmas posses
    pace = (ex[home]["rate"]["pace"] + ex[away]["rate"]["pace"]) / 2
    val = {}
    for tid in (home, away):
        val[tid] = derive(ex[tid]["rate"], poss=poss)
        val[tid]["pace"] = pace
    for tid, oid in ((home, away), (away, home)):
        val[tid]["dreb"] = val[oid]["reb_avail"] - val[oid]["oreb"]
    for tid, oid in ((home, away), (away, home)):
        # rebotes disponíveis PARA a equipe = os que saem dos erros dos dois lados; a equipe captura oreb + dreb
        val[tid]["reb"] = val[tid]["oreb"] + val[tid]["dreb"]
    total = {}
    for k in IND:
        a, b = val[home].get(k, np.nan), val[away].get(k, np.nan)
        if k in ("poss", "pace"):
            total[k] = (a + b) / 2
        elif IND[k][2] or k in ("ortg",):
            total[k] = np.nan
        else:
            total[k] = a + b
    # percentuais do jogo (agregados)
    fga_t = val[home]["fga"] + val[away]["fga"]
    total["fg_pct"] = (val[home]["fgm"] + val[away]["fgm"]) / fga_t
    total["fg3_pct"] = (val[home]["fg3m"] + val[away]["fg3m"]) / (val[home]["fg3a"] + val[away]["fg3a"])
    total["ast_rate"] = total["ast"] / (val[home]["fgm"] + val[away]["fgm"])
    total["reb_avail"] = val[home]["reb_avail"] + val[away]["reb_avail"]
    # classes: valor combinado e L5 (curto prazo) contra a dispersão entre equipes da liga
    short = {}
    for tid, oid in ((home, away), (away, home)):
        w5 = ex[tid]["wins"].get("l5")
        short[tid] = derive(w5["rate"], poss=w5["rate"]["poss"]) if w5 else None
    rows = []
    n_ok = all(ex[t]["n_a"] >= MIN_GAMES and ex[t]["n_b"] >= MIN_GAMES for t in (home, away))
    for k in IND:
        sd = lg.team_sd.get(k, np.nan)
        lgv = lg.mean.get(k, np.nan)
        for side, tid in (("home", home), ("away", away), ("total", None)):
            if tid is None:
                v = total.get(k, np.nan)
                if not np.isfinite(v):
                    continue
                pair = not (IND[k][2] or k in ("poss", "pace"))
                lref = 2 * lgv if pair else lgv
                sdx = sd * np.sqrt(2) if pair else sd
                vs = (sum(short[t][k] for t in (home, away)) if pair else np.mean([short[t][k] for t in (home, away)])) if all(short.values()) else np.nan
                if k == "reb_avail" and all(short.values()):
                    vs = short[home]["reb_avail"] + short[away]["reb_avail"]
            else:
                v, lref, sdx = val[tid].get(k, np.nan), lgv, sd
                vs = short[tid][k] if short[tid] else np.nan
                if k in ("dreb", "reb") and short[tid]:
                    vs = np.nan
            z = (v - lref) / sdx if sdx and np.isfinite(sdx) and sdx > 0 else np.nan
            zs = (vs - lref) / sdx if sdx and np.isfinite(sdx) and sdx > 0 and np.isfinite(vs) else np.nan
            kl = classify(z, zs, n_ok)
            lo, hi = interval(k, v, total=(tid is None and not (IND[k][2] or k in ("poss", "pace"))))
            rows.append(dict(metric=k, side=side, team_id=tid, expected=v, league=lref, z=z, z_l5=zs, klass=kl, tier=tier(k),
                             shown=display_class(k, kl), lo=lo, hi=hi))
    P = pd.DataFrame(rows)
    return dict(table=P, val=val, total=total, ex=ex, home=home, away=away, poss=poss, pace=pace, n_ok=n_ok)


def reasons(pot, k):
    """Motivo curto da classe de um indicador do jogo (sem ranking: valores absolutos, relativos e por 100 posses)."""
    h, a = pot["home"], pot["away"]
    ex = pot["ex"]
    T = pot["table"]
    row = T[(T.metric == k) & (T.side == "total")]
    if row.empty:
        row = T[(T.metric == k) & (T.side == "home")]
    r = row.iloc[0]
    rel = (r.expected / r.league - 1) if r.league else np.nan
    bits = []
    src = {"fga": ["fg2a", "fg3a"], "fg3a": ["fg3a"], "miss": ["fg2_pct", "fg3_pct"], "reb_avail": ["fg2_pct", "fg3_pct", "oreb_share"],
           "ast": ["ast_rate", "fg2_pct"], "pts": ["fg2_pct", "fg3_pct", "fta"], "fta": ["fta"], "tov": ["tov"], "poss": [], "fg_pct": ["fg2_pct", "fg3_pct"]}
    for kk in src.get(k, [k] if k in RATE_STATS + PCT_STATS else []):
        for tid, oid in ((a, h), (h, a)):
            own, al = ex[tid].get("own"), ex[oid].get("al")
            if not own or not al:
                continue
            lg = None
            pct = kk in PCT_STATS
            ov, dv = own[kk], al[kk]
            bits.append(f"{ABBR.get(tid, tid)} produz {fmt(ov, 1, pct)}{'' if pct else '/100'} e {ABBR.get(oid, oid)} cede {fmt(dv, 1, pct)}{'' if pct else '/100'} ({IND.get(kk, (kk,))[0] if kk in IND else kk})")
    txt = f"{fmt(rel * 100, 0)}% vs. liga" if np.isfinite(rel) else ""
    if k in ("poss", "fga", "miss", "reb_avail", "ast", "fg3a", "pts", "fta", "tov"):
        txt += f" · ritmo esperado {fmt(pot['poss'])} posses"
    if r.klass == "conflito":
        txt += " · temporada e últimos 5 jogos apontam em sentidos opostos"
    return txt, bits[:4]


# ------------------------------------------------------------------ disponibilidade, rotação e distribuição das oportunidades
STATUS_LBL = dict(available="disponível", probable="provável", questionable="dúvida", doubtful="dúvida (improvável)", out="fora",
                  unverified="não verificado")


def team_context(g, tid, date):
    pre = g[(g.team_id == tid) & (g.game_date < pd.Timestamp(date))].sort_values("game_date")
    if pre.empty:
        return dict(rest=np.nan, b2b=False, last=None)
    last = pre.game_date.iloc[-1]
    rest = (pd.Timestamp(date) - last).days - 1
    return dict(rest=rest, b2b=rest == 0, last=last)


def player_shares(p, t, tid, date, n=10):
    """Participação de cada jogador da equipe nas oportunidades dos jogos em que esteve em quadra (últimos n da equipe).
    Tudo aqui é PRODUÇÃO medida no box score (proxy de oportunidade), não tracking."""
    pre_t = t[(t.team_id == tid) & (t.game_date < pd.Timestamp(date))].sort_values("game_date")
    cur = pre_t.season_label.max() if len(pre_t) else None
    season_ids = set(pre_t[pre_t.season_label == cur].game_id)
    last_ids = list(pre_t.game_id.tail(n))
    P = p[(p.team_id == tid) & (p.game_id.isin(season_ids))]
    tt = pre_t.set_index("game_id")
    rows = []
    for pid, x in P.groupby("player_id"):
        x = x[x.mins > 0].sort_values("game_date")
        if x.empty:
            continue
        lx = x[x.game_id.isin(last_ids)]
        use = lx if len(lx) >= 3 else x.tail(n)
        tm = tt.loc[use.game_id]
        glen = tm["min"].astype(float).clip(lower=48).sum() if "min" in tm.columns else 48.0 * len(use)
        on = use.mins.sum() / glen if glen else np.nan
        sh = {}
        for k, tk in (("fga", "fga"), ("fg3a", "fg3a"), ("fta", "fta"), ("reb", "reb"), ("oreb", "oreb"), ("dreb", "dreb"), ("ast", "fgm")):
            den = tm[tk].sum()
            sh[k] = use[k].sum() / den if den else np.nan
        # participação nas assistências = assistências ÷ cestas do time (proxy de criação; inclui a conversão dos companheiros)
        games_missed_recent = sum(1 for gid in last_ids[-5:] if gid not in set(x.game_id))
        rows.append(dict(player_id=int(pid), n_season=len(x), n_used=len(use), min_season=x.mins.mean(), min_l10=use.mins.mean(),
                         min_l5=x.mins.tail(5).mean(), on_court=on, usg=use.usg_pct.mean() if "usg_pct" in use else np.nan,
                         **{f"sh_{k}": v for k, v in sh.items()},
                         pts_l10=use.pts.mean(), reb_l10=use.reb.mean(), ast_l10=use.ast.mean(), fg3m_l10=use.fg3m.mean(),
                         fga_l10=use.fga.mean(), fg3a_l10=use.fg3a.mean(), fta_l10=use.fta.mean(),
                         missed_last5=games_missed_recent, last_game=x.game_date.max(),
                         season_share_min=x.mins.sum() / max(1, len(season_ids)) / 240,
                         season_share_fga=x.fga.sum() / max(1, pre_t[pre_t.game_id.isin(season_ids)].fga.sum()),
                         season_share_reb=x.reb.sum() / max(1, pre_t[pre_t.game_id.isin(season_ids)].reb.sum()),
                         season_share_ast=x.ast.sum() / max(1, pre_t[pre_t.game_id.isin(season_ids)].ast.sum()),
                         season_share_fg3a=x.fg3a.sum() / max(1, pre_t[pre_t.game_id.isin(season_ids)].fg3a.sum())))
    return pd.DataFrame(rows)


def rotation(proj, status, shares, tid, names):
    """Distribuição dos 240 minutos projetados pelo V3 (registro preservado) por status, com incoerências e alertas."""
    sp = proj[proj.team_id == tid].copy()
    st = {}
    if status is not None and len(status):
        s = status[status.team_id == tid]
        st = dict(zip(s.player_id.astype(int), s.status.astype(str)))
    sp["st"] = [st.get(int(pid), s0 if isinstance(s0, str) else "unverified") for pid, s0 in zip(sp.player_id, sp.status)]
    sp = sp.merge(shares, on="player_id", how="left") if len(shares) else sp
    out_ids = {pid for pid, s in st.items() if s == "out"}
    play = sp[~sp.st.isin(["out"])]
    total = float(play.v3_min.sum())
    flags = []
    if abs(total - 240) > 12:
        flags.append(f"Os minutos projetados para quem pode jogar somam {fmt(total, 0)} (regulamentar 240): composição projetada incoerente, ler com cautela.")
    groups = {}
    for r in sp.itertuples():
        groups.setdefault(STATUS_LBL.get(r.st, r.st), []).append(r)
    alerts = []
    for r in play.itertuples():
        nm = names.get(int(r.player_id), str(r.player_id))
        ns = getattr(r, "n_season", np.nan)
        if np.isfinite(ns) and ns < MIN_GAMES:
            alerts.append(f"{nm}: só {int(ns)} jogo(s) na temporada (projeção com pouca base).")
        if getattr(r, "missed_last5", 0) >= 3:
            # item 8 (01/12, 17h46Z): confirmado só quando o boletim o lista como disponível/provável; senão é inferência pelo histórico
            if r.st in ("available", "probable"):
                alerts.append(f"{nm}: retorno confirmado pelo boletim ({STATUS_LBL.get(r.st, r.st)}), depois de ficar fora de {int(r.missed_last5)} dos últimos 5 jogos; "
                              "pode tirar minutos e volume de companheiros.")
            else:
                alerts.append(f"{nm}: possível retorno, inferido pelo histórico (fora de {int(r.missed_last5)} dos últimos 5 jogos) e pela projeção do V3; "
                              "o boletim não confirma (não listado). Pode tirar minutos e volume de companheiros.")
        if r.st in ("questionable", "doubtful"):
            alerts.append(f"{nm}: em dúvida no boletim ({fmt(r.v3_min, 0)} min projetados em jogo).")
    if len(shares):
        proj_ids = set(sp.player_id.astype(int))
        recent = shares[(~shares.player_id.isin(proj_ids)) & (shares.missed_last5 <= 1) & (shares.min_l5 >= 10)]
        for r in recent.itertuples():
            alerts.append(f"{names.get(int(r.player_id), r.player_id)}: jogou {fmt(r.min_l5, 0)} min por jogo recentemente e não está na projeção do V3.")
    # desfalques relevantes: quanto da produção da temporada está fora
    gone = shares[shares.player_id.isin(out_ids)] if len(shares) else shares
    absent = {k: float(gone[f"season_share_{k}"].sum()) if len(gone) else 0.0 for k in ("min", "fga", "reb", "ast", "fg3a")}
    return dict(sp=sp, total=total, flags=flags, alerts=alerts, groups=groups, absent=absent,
                out_names=[names.get(int(i), str(i)) for i in out_ids if len(shares) and i in set(shares.player_id)])


# ------------------------------------------------------------------ registro (CSV gravado uma vez por execução)
REG_COLS = ["target_date", "mode", "generated_at_utc", "data_max_date", "game_id", "start_utc", "home_team_id", "away_team_id",
            "game", "side", "team_id", "team", "metric", "expected", "league", "z", "z_l5", "klass",
            "season_own", "season_opp_allowed", "l10_own", "l10_opp_allowed", "n_team", "n_opp", "absent_share", "rest_days",
            "tier", "shown", "lo", "hi", "weights"]
PART_COLS = ["target_date", "mode", "generated_at_utc", "game_id", "team_id", "team", "player_id", "player", "status", "v3_min",
             "min_season", "min_l10", "n_season", "usg", "sh_fga", "sh_fg3a", "sh_fta", "sh_reb", "sh_oreb", "sh_dreb", "sh_ast", "on_court", "missed_last5"]
PG_REF = dict(fga="pg_fga", fgm="pg_fgm", fg3a="pg_fg3a", fg3m="pg_fg3m", fta="pg_fta", oreb="pg_oreb", reb="pg_reb", ast="pg_ast", tov="pg_tov",
              stl="pg_stl", blk="pg_blk", pf="pg_pf", pts="pg_pts", miss="pg_miss")


def registry_rows(pot, meta, game, gid, start, rot):
    out = []
    for r in pot["table"].itertuples():
        tid = r.team_id
        own = al = own10 = al10 = np.nan
        if tid is not None and np.isfinite(tid):
            tid = int(tid)
            oid = pot["away"] if tid == pot["home"] else pot["home"]
            k = PG_REF.get(r.metric, r.metric)
            exA, exB = pot["ex"][tid]["wins"], pot["ex"][oid]["wins"]
            own = exA.get("season", {}).get("own", {}).get(k, np.nan)
            al = exB.get("season", {}).get("al", {}).get(k, np.nan)
            own10 = exA.get("l10", {}).get("own", {}).get(k, np.nan)
            al10 = exB.get("l10", {}).get("al", {}).get(k, np.nan)
        out.append(dict(target_date=meta["target_date"], mode=meta["mode"], generated_at_utc=meta["generated_at_utc"], data_max_date=meta["data_max_date"],
                        game_id=gid, start_utc=start, home_team_id=pot["home"], away_team_id=pot["away"], game=game, side=r.side,
                        team_id=tid if tid is not None and np.isfinite(tid) else "", team=ABBR.get(tid, "") if tid is not None and np.isfinite(tid) else "",
                        metric=r.metric, expected=r.expected, league=r.league, z=r.z, z_l5=r.z_l5, klass=r.klass,
                        season_own=own, season_opp_allowed=al, l10_own=own10, l10_opp_allowed=al10,
                        n_team=pot["ex"][tid]["n_a"] if tid is not None and np.isfinite(tid) else "", n_opp=pot["ex"][tid]["n_b"] if tid is not None and np.isfinite(tid) else "",
                        absent_share=json.dumps({k: round(v, 3) for k, v in rot[tid]["absent"].items()}) if tid is not None and np.isfinite(tid) and tid in rot else "",
                        rest_days="", tier=r.tier, shown=r.shown, lo=r.lo, hi=r.hi, weights=json.dumps(W)))
    return out


# ------------------------------------------------------------------ HTML (seção "Potencial Estatístico do Confronto")
CSS = """
.pt{width:100%;border-collapse:collapse;font-size:12.5px}.pt th,.pt td{padding:4px 6px;border-bottom:1px solid var(--ln,#e2e5ea);text-align:right;white-space:nowrap}
.pt th:first-child,.pt td:first-child{text-align:left;white-space:normal}.pt th{font-weight:600;color:var(--mu,#5d6673)}
.pc{display:inline-block;border-radius:10px;padding:1px 7px;font-size:11.5px;font-weight:600;white-space:nowrap}
.pc-elevado{background:#e3f4e8;color:#1a7f37}.pc-reduzido{background:#fdecea;color:#c62828}.pc-moderado{background:#eef1f5;color:#4b5563}
.pc-conflito{background:#fff4d6;color:#9a6700}.pc-insuficiente{background:#eef1f5;color:#8a93a0}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .pc-elevado{background:#12301c;color:#4cc26b}:root:not([data-theme="light"]) .pc-reduzido{background:#3a1717;color:#ff6b6b}:root:not([data-theme="light"]) .pc-moderado,:root:not([data-theme="light"]) .pc-insuficiente{background:#232830;color:#9aa3ae}:root:not([data-theme="light"]) .pc-conflito{background:#3a2f12;color:#e3b341}}
.ptw{overflow-x:auto;-webkit-overflow-scrolling:touch}
"""


SHORT_LBL = dict(elevado="Elevado", moderado="Moderado", reduzido="Reduzido", conflito="Conflito", insuficiente="Insuficiente")


def chip(k):
    return f"<span class='pc pc-{k}' title='{e(CLASS_LBL.get(k, k))}'>{e(SHORT_LBL.get(k, k))}</span>"


FORMULAS = [
    ("Posses por equipe", "FGA − OREB + TOV + 0,44·FTA (box score oficial); no esperado, as duas equipes recebem a média do confronto"),
    ("Posses médias do confronto", "(posses A + posses B) ÷ 2"),
    ("Pace", "posses × 48 ÷ minutos jogados pela equipe (normaliza prorrogação)"),
    ("Arremessos errados", "FGA − FGM (só arremessos de quadra)"),
    ("Rebotes registrados", "OREB + DREB creditados aos jogadores e à equipe no box score"),
    ("Rebotes disponíveis (esperado)", "arremessos errados esperados × (rebotes por erro de quadra na liga); inclui rebotes de lance livre na média da liga"),
    ("Oportunidades reais de rebote", "indisponíveis: exigem play-by-play/tracking (Rebound Chances); não são estimadas"),
    ("Assistências da equipe", "FGM da equipe × % de cestas assistidas"),
    ("Cestas dos companheiros", "FGM da equipe − FGM do próprio jogador (denominador da participação na criação)"),
    ("Participação nos arremessos", "(FGA + 0,44·FTA do jogador ÷ o mesmo do time) ÷ (minutos do jogador ÷ minutos do jogo)"),
    ("Intervalo 80%", "quantis 10–90% dos resíduos esperado − realizado no período de calibração (validação cronológica)"),
]


def chip_for(row):
    k = row.shown if hasattr(row, "shown") else row.klass
    if k == "contexto":
        arrow = {"elevado": " ↑", "reduzido": " ↓"}.get(row.klass, "")
        return f"<span class='pc pc-insuficiente' title='{e(CLASS_LBL['contexto'])}'>Contextual{arrow}</span>"
    return chip(k)


def rotation_scenario(sp):
    """Cenário contextual (separado do V3/V7.1): minutos de quem pode jogar reescalados para 240, dúvida pesa metade.
    Não substitui nenhuma projeção; só mostra a composição coerente com os minutos regulamentares."""
    w = sp.st.map(dict(out=0.0, doubtful=0.25, questionable=0.5)).fillna(1.0)
    base = sp.v3_min.astype(float) * w
    if base.sum() <= 0:
        return sp.assign(scen_min=np.nan)
    scen = base * 240 / base.sum()
    for _ in range(5):            # ninguém acima de 42 min; o excesso volta proporcionalmente aos demais
        over = scen > 42
        if not over.any():
            break
        extra = (scen[over] - 42).sum()
        scen[over] = 42
        free = ~over & (scen > 0)
        scen[free] += extra * scen[free] / scen[free].sum()
    return sp.assign(scen_min=scen)


def section_html(pot, rot, names, ctx, title=True):
    """Seção compacta: tabela obrigatória (§20) com intervalo, leitura por previsibilidade, jogadores expostos, 240 minutos e fórmulas."""
    h, a = pot["home"], pot["away"]
    A, H = ABBR.get(a, a), ABBR.get(h, h)
    T = pot["table"]

    def cell(k, side):
        r = T[(T.metric == k) & (T.side == side)]
        return r.iloc[0] if len(r) else None

    rows = []
    for k in MAIN_TABLE:
        lab, d, pct = IND[k]
        ra, rh, rt = cell(k, "away"), cell(k, "home"), cell(k, "total")
        ref = rt if rt is not None else ra
        tot = rt.expected if rt is not None else np.nan
        lo, hi = (getattr(ref, "lo", np.nan), getattr(ref, "hi", np.nan))
        iv = f"{fmt(lo, 0 if not pct else 1, pct)}–{fmt(hi, 0 if not pct else 1, pct)}" if np.isfinite(lo) else "—"
        rows.append(f"<tr><td>{e(lab.split(' (')[0])}<br>{chip_for(ref)}</td><td>{fmt(ra.expected, d, pct)}</td><td>{fmt(rh.expected, d, pct)}</td>"
                    f"<td><b>{fmt(tot, d, pct)}</b><br><span class='mu'>{iv}</span></td><td>{fmt(ref.league, d, pct)}</td></tr>")
    main = (f"<div class='ptw'><table class='pt'><tr><th>Indicador</th><th>{e(A)}</th><th>{e(H)}</th><th>Total<br>(80%)</th><th>Liga</th></tr>"
            + "".join(rows) + "</table></div><p class='mu'>Posses: por equipe; total = média do confronto. Faixa sob o total: onde o realizado caiu em 8 de 10 jogos "
            "na validação. ‘Contextual’: indicador sem ganho demonstrado sobre um baseline simples; a seta só indica o lado da liga.</p>")
    shown = {k: (cell(k, "total") if cell(k, "total") is not None else cell(k, "home")) for k in IND}
    sh = {k: getattr(v, "shown", v.klass) if v is not None else None for k, v in shown.items()}
    raw = {k: v.klass if v is not None else None for k, v in shown.items()}
    story = []
    if sh.get("poss") in ("elevado", "reduzido"):
        story.append(f"Ritmo {'acima' if sh['poss'] == 'elevado' else 'abaixo'} da liga ({fmt(pot['poss'])} posses por equipe): {'mais' if sh['poss'] == 'elevado' else 'menos'} oportunidades de tudo.")
    if sh.get("fg3a") in ("elevado", "reduzido"):
        story.append(f"Volume de três {'alto' if sh['fg3a'] == 'elevado' else 'baixo'} nas tentativas; o aproveitamento de três não se antecipa e fica só como contexto.")
    if sh.get("ast") in ("elevado", "reduzido"):
        story.append(f"Assistências esperadas {'acima' if sh['ast'] == 'elevado' else 'abaixo'} da liga.")
    if raw.get("fg_pct") in ("elevado", "reduzido") or raw.get("reb_avail") in ("elevado", "reduzido"):
        story.append("Aproveitamento e rebotes disponíveis aparecem só como contexto (baixa previsibilidade): mais acerto tende a deixar menos rebote, e o contrário.")
    if not story:
        story.append("Nenhum indicador de boa previsibilidade foge da liga o suficiente para um destaque.")
    det = []
    for k, (lab, d, pct) in IND.items():
        ra, rh, rt = cell(k, "away"), cell(k, "home"), cell(k, "total")
        if ra is None:
            continue
        ref = rt if rt is not None else ra
        txt, bits = reasons(pot, k) if k in ("poss", "fga", "miss", "reb_avail", "ast", "fg3a", "pts", "fta", "tov", "fg_pct") else ("", [])
        det.append(f"<tr><td>{e(lab)}</td><td>{fmt(ra.expected, d, pct)}</td><td>{fmt(rh.expected, d, pct)}</td>"
                   f"<td>{fmt(rt.expected, d, pct) if rt is not None else '—'}</td><td>{fmt(ra.league, d, pct)}</td><td>{chip_for(ref)}</td></tr>"
                   + (f"<tr><td colspan='6' class='mu' style='text-align:left;white-space:normal'>{e(txt)}{(' · ' + e('; '.join(bits))) if bits else ''}</td></tr>" if txt or bits else ""))
    full = (f"<details><summary>Todos os indicadores, fórmulas e denominadores</summary><div class='ptw'><table class='pt'>"
            f"<tr><th>Indicador</th><th>{e(A)}</th><th>{e(H)}</th><th>Total</th><th>Liga (equipe)</th><th>Leitura</th></tr>{''.join(det)}</table></div>"
            "<p class='mu'>Esperado = combinação fixa (temporada 50%, L10 30%, L5 20%; as janelas se sobrepõem) da produção própria e da concessão do adversário, "
            "ajustadas pela força dos adversários já enfrentados e pelo mando. Contagens multiplicam taxas por 100 posses; percentuais somam desvios. "
            "Direção: distância à média da liga em desvios entre equipes (≥ 0,5 / ≤ −0,5); só vira ‘elevado/reduzido’ em indicador com ganho preditivo demonstrado. "
            "Nenhum valor usa linhas de mercado.</p><ul class='mu'>" + "".join(f"<li><b>{e(a_)}</b>: {e(b_)}</li>" for a_, b_ in FORMULAS) + "</ul></details>")
    expo = []
    for k, sk, lab in (("ast", "sh_ast", "das assistências"), ("fg3a", "sh_fg3a", "das tentativas de 3"), ("fga", "sh_fga", "dos arremessos")):
        c = sh.get(k)
        if c not in ("elevado", "reduzido"):
            continue
        for tid in (a, h):
            sp = rot[tid]["sp"]
            if sk not in sp.columns:
                continue
            top = sp[~sp.st.isin(["out"])].dropna(subset=[sk]).sort_values(sk, ascending=False).head(2)
            for r in top.itertuples():
                if getattr(r, sk) >= 0.15:
                    expo.append(f"{names.get(int(r.player_id), r.player_id)} ({ABBR.get(tid)}): {fmt(getattr(r, sk) * 100, 0)}% {lab} da equipe nos últimos jogos; ambiente {CLASS_LBL[c].lower().replace('potencial ', '')}.")
    expo_html = ("<ul class='mu'>" + "".join(f"<li>{e(x)}</li>" for x in expo[:6]) + "</ul>") if expo else "<p class='mu'>Nenhum jogador destacado: o ambiente previsível não foge da liga o suficiente.</p>"
    rot_html = []
    for tid in (a, h):
        R = rot[tid]
        ab = R["absent"]
        abs_txt = (f"Fora: {fmt(100 * ab['min'], 0)}% dos minutos, {fmt(100 * ab['fga'], 0)}% dos arremessos, {fmt(100 * ab['reb'], 0)}% dos rebotes e "
                   f"{fmt(100 * ab['ast'], 0)}% das assistências da equipe na temporada." if ab["min"] > 0.005 else "Nenhum jogador com minutos na temporada está fora no boletim.")
        c_ = ctx.get(tid, {})
        rest = c_.get("rest")
        rest_txt = ("" if rest is None or not np.isfinite(rest) else (" · segundo jogo em noites seguidas" if rest == 0 else f" · {int(rest)} dia(s) de descanso"))
        sc = rotation_scenario(R["sp"]).sort_values("v3_min", ascending=False)
        trs = "".join(f"<tr><td>{e(names.get(int(r.player_id), r.player_id))}<br><span class='mu'>{e(STATUS_LBL.get(r.st, r.st))}</span></td><td>{fmt(r.v3_min, 0)}</td>"
                      f"<td><b>{fmt(r.scen_min, 0)}</b></td></tr>" for r in sc.itertuples() if r.v3_min >= 3 or r.scen_min >= 3)
        rot_html.append(f"<p><b>{e(ABBR.get(tid))}</b>: V3 soma <b>{fmt(R['total'], 0)}</b> min para quem pode jogar (regulamentar 240){e(rest_txt)}.<br>"
                        f"<span class='mu'>{e(abs_txt)}</span></p><div class='ptw'><table class='pt'><tr><th>Jogador</th><th>V3</th>"
                        f"<th>Cenário 240</th></tr>{trs}</table></div>"
                        + "".join(f"<p class='mu'>⚠️ {e(x)}</p>" for x in R["flags"] + R["alerts"][:5]))
    head = "<h3>Potencial estatístico do confronto</h3>" if title else ""
    return (head + main + "<p class='mu'>" + " ".join(e(s) for s in story) + "</p>"
            + "<p class='mu'><b>Jogadores mais expostos a esse ambiente</b></p>" + expo_html
            + full + "<details><summary>Rotação: 240 minutos, disponibilidade e cenário contextual</summary>" + "".join(rot_html)
            + "<p class='mu'>‘Cenário 240’ é contextual e separado: reescala os minutos do V3 de quem pode jogar (dúvida pesa metade; improvável, um quarto; "
              "teto de 42 min) para fechar 240. V3 e V7.1 ficam como estão e são a referência da auditoria. Participações = produção no box score "
              "(proxy de oportunidade), não tracking.</p></details>")


def summary_line(pot):
    T = pot["table"]
    bits = []
    for k, lab in (("poss", "ritmo"), ("fga", "arremessos"), ("ast", "assistências"), ("fg3a", "três (volume)"), ("pts", "pontos"), ("reb_avail", "rebotes")):
        r = T[(T.metric == k) & (T.side == "total")]
        if len(r):
            x = r.iloc[0]
            k_ = getattr(x, "shown", x.klass)
            bits.append(f"{lab}: {'contextual' if k_ == 'contexto' else CLASS_LBL[k_].replace('Potencial ', '').lower()}")
    return " · ".join(bits)


# ------------------------------------------------------------------ execução
def run(players, teams, rec_dir, out, mode, names=None, now=None):
    now = now or pd.Timestamp.now(tz="UTC")
    rec = Path(rec_dir)
    fx = pd.read_csv(rec / "fixtures.csv")
    proj = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str})
    man = json.loads((rec / "manifest.json").read_text()) if (rec / "manifest.json").exists() else {}
    target = man.get("target_date") or str(proj.target_date.iloc[0])
    status = pd.read_csv(rec / "status_pre_jogo.csv") if (rec / "status_pre_jogo.csv").exists() else None
    p, t = load(players, teams)
    p, t = p[p.game_date < pd.Timestamp(target)], t[t.game_date < pd.Timestamp(target)]    # §25: nada posterior ao início
    data_max = str(t.game_date.max().date())
    assert data_max < target, "base contém jogos da própria rodada"
    g = team_games(t)
    lg = League(g)
    lgt = league_team_table(g, target)
    names = names if names is not None else {}
    if status is not None:
        for r in status.itertuples():
            if isinstance(getattr(r, "player", None), str) and int(r.player_id) not in names:
                last, _, first = r.player.partition(", ")
                names[int(r.player_id)] = f"{first} {last}".strip()
    meta = dict(target_date=target, mode=mode, generated_at_utc=now.isoformat(), data_max_date=data_max)
    reg, part, sections = [], [], {}
    for fxr in fx.itertuples():
        h, a = int(fxr.home_team_id), int(fxr.away_team_id)
        gname = f"{ABBR.get(a)}@{ABBR.get(h)}"
        try:
            pot = game_potential(g, lg, h, a, target, lgt)
            rot, ctx = {}, {}
            for tid in (h, a):
                sh = player_shares(p, t, tid, target)
                rot[tid] = rotation(proj[proj.game_id == fxr.game_id], status, sh, tid, names)
                ctx[tid] = team_context(g, tid, target)
                for r in rot[tid]["sp"].itertuples():
                    part.append({**{k: meta[k] for k in ("target_date", "mode", "generated_at_utc")}, "game_id": fxr.game_id, "team_id": tid, "team": ABBR.get(tid),
                                 "player_id": int(r.player_id), "player": names.get(int(r.player_id), ""), "status": r.st, "v3_min": r.v3_min,
                                 **{c: getattr(r, c, np.nan) for c in PART_COLS[11:]}})
            rows = registry_rows(pot, meta, gname, fxr.game_id, fxr.start_utc, rot)
            for row in rows:
                if row["team_id"] != "":
                    row["rest_days"] = ctx[int(row["team_id"])]["rest"]
            reg += rows
            sections[f"{ABBR.get(a, '').lower()}-{ABBR.get(h, '').lower()}"] = dict(html=section_html(pot, rot, names, ctx), html_inj=section_html(pot, rot, names, ctx, title=False),
                                                                                      line=summary_line(pot), poss=pot["poss"], lg_poss=lg.mean["poss"],
                                                                                      poss_lo=_tot(pot, "poss", "lo"), poss_hi=_tot(pot, "poss", "hi"),
                                                                                      game=gname, start=fxr.start_utc)
        except Exception as ex:   # noqa: BLE001 — falha visível por jogo, nunca derruba os demais
            import traceback
            traceback.print_exc()
            print(f"::warning::potencial do confronto {gname} falhou ({ex!r})")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = f"{now:%Y%m%dT%H%M%SZ}"
    f_reg = out / f"BDH_{target}_{mode}_POTENCIAL_{stamp}.csv"
    f_part = out / f"BDH_{target}_{mode}_PARTICIPACAO_{stamp}.csv"
    for f, rows, cols in ((f_reg, reg, REG_COLS), (f_part, part, PART_COLS)):
        if f.exists():
            raise SystemExit(f"{f} já existe; nada foi sobrescrito")
        pd.DataFrame(rows, columns=cols).to_csv(f, index=False)
    return dict(target=target, registry=f_reg, participation=f_part, sections=sections, stamp=stamp)


def _tot(pot, k, c):
    r = pot["table"][(pot["table"].metric == k) & (pot["table"].side == "total")]
    return float(r[c].iloc[0]) if len(r) else np.nan


PACE_RX = r"Ritmo esperado de cerca de (\d+) posses, (acima|abaixo|perto) da média da liga \((\d+)\): [^<]*"


def align_pace(page, sections):
    """Item 8 (01/12): o contexto do jogo citava a estimativa DESCRITIVA da seção D (posses = FGA − OREB + TOV + 0,44·FTA,
    por jogo, incluindo prorrogação, média contra adversários de ritmo parecido), enquanto o potencial usa as posses oficiais
    com janelas, força dos adversários e mando, validadas fora da amostra. Para não haver duas conclusões, o contexto passa a
    citar o estimador validado e mostra o descritivo entre parênteses, com a diferença de definição explicada."""
    import re as _re
    for tid_, s in sections.items():
        if "poss" not in s or not np.isfinite(s["poss"]):
            continue
        anchor = f"<section class='tab' id='{tid_}'>"
        i = page.find(anchor)
        if i < 0:
            continue
        j = page.find("<section class='tab'", i + len(anchor))
        j = len(page) if j < 0 else j
        seg = page[i:j]

        def rep(mt):
            v, lg_ = s["poss"], s["lg_poss"]
            rel = "acima" if v > lg_ + 1 else "abaixo" if v < lg_ - 1 else "perto"
            eff = ("mais posses tendem a inflar números." if rel == "acima" else "menos posses tendem a segurar números." if rel == "abaixo" else "sem efeito claro.")
            return (f"Ritmo esperado de {fmt(v)} posses por equipe (faixa 80% {fmt(s['poss_lo'])}–{fmt(s['poss_hi'])}), {rel} da média da liga ({fmt(lg_)}): {eff} "
                    f"Estimador do potencial, validado fora da amostra. A estimativa descritiva da seção D ({mt.group(1)}, liga {mt.group(3)}) usa outra definição de posse "
                    "(FGA − OREB + TOV + 0,44·FTA, cerca de 2 acima da oficial) e só a média contra adversários de ritmo parecido: serve de contexto, não orienta a leitura.")
        seg2 = _re.sub(PACE_RX, rep, seg, count=1)
        seg2 = seg2.replace("Estimativa descritiva ≈", "Estimativa descritiva (não é o ritmo esperado do potencial; outra definição de posse, ~2 acima da oficial) ≈", 1)
        page = page[:i] + seg2 + page[j:]
    return page


def inject(page, sections):
    """Coloca a seção recolhida no topo de cada aba de jogo da vista de decisão (antes dos jogadores selecionados)."""
    if "BDH:POTENCIAL" in page:
        return page
    page = page.replace("</style>", CSS + "</style>", 1)
    try:
        page = align_pace(page, sections)
    except Exception as ex:   # noqa: BLE001 — o alinhamento do texto nunca impede a injeção
        print(f"::warning::alinhamento do ritmo falhou ({ex!r})")
    for tid_, s in sections.items():
        anchor = f"<section class='tab' id='{tid_}'>"
        i = page.find(anchor)
        if i < 0:
            continue
        j = page.find("<h3>Jogadores selecionados", i)
        if j < 0:
            continue
        block = (f"<!--BDH:POTENCIAL--><details class='pot'><summary>Potencial estatístico do confronto · <span class='mu'>{e(s['line'])}</span></summary>"
                 f"{s['html_inj']}</details>")
        page = page[:j] + block + page[j:]
    return page


def standalone(res, mode, now):
    head = (f"<!doctype html><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>BDH potencial {res['target']}</title><style>"
            ":root{--bg:#f6f7f9;--card:#fff;--tx:#1b1f24;--mu:#5d6673;--ln:#e2e5ea}"
            "@media (prefers-color-scheme:dark){:root:not([data-theme='light']){--bg:#111418;--card:#1a1e24;--tx:#e8eaed;--mu:#9aa3ae;--ln:#2c323a}}"
            "body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.45 system-ui,sans-serif}.wrap{max-width:860px;margin:0 auto;padding:12px 16px 40px}"
            ".mu{color:var(--mu);font-size:12.5px}details,.card{background:var(--card);border:1px solid var(--ln);border-radius:8px;padding:8px 10px;margin:8px 0}"
            "summary{cursor:pointer;font-weight:600}" + CSS + "</style><div class='wrap'>"
            f"<h1>Potencial estatístico dos confrontos · {res['target']}</h1><p class='mu'>Edição {e(mode)} gerada às {now.tz_convert(SP):%d/%m %Hh%M} (Brasília). "
            "Inteligência contextual independente: não altera V3/V7.1 nem as seleções.</p>")
    body = []
    for tid_, s in sorted(res["sections"].items(), key=lambda kv: str(kv[1]["start"])):
        tip = pd.Timestamp(s["start"]).tz_convert(SP)
        body.append(f"<div class='card'><h2>{e(s['game'])} · {tip:%Hh%M}</h2>{s['html']}</div>")
    return head + "".join(body) + "</div>"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--rec-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--mode", default="PRELIMINAR"); ap.add_argument("--no-names", action="store_true")
    z = ap.parse_args()
    names = {}
    if not z.no_names:
        try:
            import report_game as rg
            names = rg.load_registry()[0]
        except Exception as ex:  # noqa: BLE001
            print("::warning::nomes indisponíveis", repr(ex))
    now = pd.Timestamp.now(tz="UTC")
    res = run(z.players, z.teams, z.rec_dir, z.out, z.mode, names, now)
    out = Path(z.out)
    pages = sorted(out.glob(f"BDH_{res['target']}_{z.mode}_CONFRONTO_*.html"), key=lambda q: q.stem.rsplit("_", 1)[-1])
    injected = None
    if pages:
        pg = pages[-1]
        txt = pg.read_text(encoding="utf-8")
        new = inject(txt, res["sections"])
        if new != txt:
            pg.write_text(new, encoding="utf-8")
            injected = pg.name
    f_html = out / f"BDH_{res['target']}_{z.mode}_POTENCIAL_{res['stamp']}.html"
    f_html.write_text(standalone(res, z.mode, now), encoding="utf-8")
    print(json.dumps(dict(potencial="ok", jogos=len(res["sections"]), registro=res["registry"].name, html=f_html.name, injetado=injected)))


if __name__ == "__main__":
    main()
