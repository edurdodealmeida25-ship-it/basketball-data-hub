"""BDH — inteligência de confronto (descritiva). Responde, por jogo:

  1. Como cada time cede para cada FUNÇÃO estatística de jogador (proxy, não posição oficial).
  2. Como cada time cede para cada POSIÇÃO listada (G/F/C da ESPN, quando o casamento por nome é único).
  3. Como é o ritmo (pace) de cada time e o ritmo esperado do jogo.
  4. Como o jogador está rendendo (temporada, L5, L10) e se a variação vem de minutos, volume ou eficiência.
  5. Como o jogador rende contra defesas parecidas com a de hoje (similaridade específica por métrica,
     perfil defensivo de cada adversário calculado só com jogos ANTERIORES àquela partida).
  6. Se o jogador varia conforme a defesa ou se a sobrepõe (sensibilidade ao adversário, comparada ao jogador típico).

Regras: só dados anteriores à data da rodada; nada entra na projeção (sem multiplicadores sobre V3/V7.1);
toda leitura traz tamanho de amostra; posições só da fonte listada, nunca inventadas.

"Esperado" em todo o módulo = taxa por minuto do próprio jogador na temporada (antes do jogo, ou
leave-one-out quando a pergunta é sobre a defesa) × minutos jogados. Assim a concessão e a
sensibilidade descontam quem jogou e quanto jogou.
"""
import re
import unicodedata

import numpy as np
import pandas as pd

METRICS = ["pts", "reb", "ast", "fg3m"]
MLBL = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
ROLE_ORDER = ["Criador primário", "Pivô/reboteiro", "Arremessador", "Pontuador de volume", "Coadjuvante"]
POS_LBL = dict(G="armadores/alas-armadores (G)", F="alas (F)", C="pivôs (C)")
# peso (em unidades esperadas) que puxa razões de amostra pequena para 1,0 — só para ordenar e frasear
SHRINK = dict(pts=60.0, reb=25.0, ast=15.0, fg3m=8.0)
ESPN_IDS = dict(ATL=1610612737, BOS=1610612738, BKN=1610612751, CHA=1610612766, CHI=1610612741, CLE=1610612739, DAL=1610612742, DEN=1610612743,
                DET=1610612765, GS=1610612744, HOU=1610612745, IND=1610612754, LAC=1610612746, LAL=1610612747, MEM=1610612763, MIA=1610612748,
                MIL=1610612749, MIN=1610612750, NO=1610612740, NY=1610612752, OKC=1610612760, ORL=1610612753, PHI=1610612755, PHX=1610612756,
                POR=1610612757, SAC=1610612758, SA=1610612759, TOR=1610612761, UTAH=1610612762, WSH=1610612764)


def pct(x):
    return "—" if x is None or not np.isfinite(x) else f"{100 * x:.0f}%"


def sg(x, d=1):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{d}f}".replace(".", ",")


def n1(x, d=1):
    return "—" if x is None or not np.isfinite(x) else f"{x:.{d}f}".replace(".", ",")


# ------------------------------------------------------------------ preparação
def prep(p, t, date):
    """p, t: logs de jogadores e equipes (colunas minúsculas). Retorna cópias só com jogos < date."""
    p, t = p.copy(), t.copy()
    for d in (p, t):
        d.columns = d.columns.str.lower()
        d["game_id"] = d.game_id.astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(10)
        d["game_date"] = pd.to_datetime(d.game_date).dt.tz_localize(None).dt.normalize()
        for c in ["team_id", "opp_team_id"] + (["player_id"] if "player_id" in d.columns else []):
            d[c] = pd.to_numeric(d[c]).astype("int64")
    date = pd.Timestamp(date)
    p = p[p.game_date < date]
    t = t[t.game_date < date]
    p["mins"] = p["minutes_numeric"].astype(float) if "minutes_numeric" in p.columns else p["min"].astype(float)
    t["tposs"] = t.fga - t.oreb + t.tov + 0.44 * t.fta
    return p, t


def team_games(t):
    """Uma linha por equipe-jogo com o que ela produziu e o que cedeu (al_*)."""
    cols = ["pts", "reb", "oreb", "dreb", "ast", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "tov", "tposs"]
    opp = t[["game_id", "team_id"] + cols].rename(columns={"team_id": "opp_team_id", **{c: "al_" + c for c in cols}})
    g = t.merge(opp, on=["game_id", "opp_team_id"], how="inner")
    g["pace"] = (g.tposs + g.al_tposs) / 2
    g["miss"] = (g.fga - g.fgm) + (g.al_fga - g.al_fgm)
    return g.sort_values(["team_id", "game_date", "game_id"]).reset_index(drop=True)


# ------------------------------------------------------------------ perfis defensivos só com dados anteriores
FEATS = dict(
    pts=["d_rtg", "d_ts", "d_fga100"],
    reb=["d_reb_pg", "d_miss_pg", "d_reb_share"],
    ast=["d_ast100", "d_ast_rate", "d_ts"],
    fg3m=["d_fg3a100", "d_fg3m100", "d_fg3p"],
)
PRIMARY = dict(pts="d_rtg", reb="d_reb_pg", ast="d_ast100", fg3m="d_fg3m100")
FEAT_LBL = dict(d_rtg="pontos cedidos/100 posses", d_ts="TS% cedido", d_fga100="arremessos cedidos/100", d_reb_pg="rebotes cedidos/jogo",
                d_miss_pg="arremessos errados/jogo (oportunidades de rebote)", d_reb_share="% dos rebotes do jogo com o adversário",
                d_ast100="assistências cedidas/100", d_ast_rate="% das cestas adversárias assistidas", d_fg3a100="tentativas de 3 cedidas/100",
                d_fg3m100="cestas de 3 cedidas/100", d_fg3p="3P% cedido")
MIN_GAMES_PROFILE = 8


def _profile_from_sums(s, n):
    return dict(
        d_rtg=100 * s["al_pts"] / s["al_tposs"], d_ts=s["al_pts"] / (2 * (s["al_fga"] + 0.44 * s["al_fta"])),
        d_fga100=100 * s["al_fga"] / s["al_tposs"], d_reb_pg=s["al_reb"] / n, d_miss_pg=s["miss"] / n,
        d_reb_share=s["al_reb"] / (s["al_reb"] + s["reb"]), d_ast100=100 * s["al_ast"] / s["al_tposs"],
        d_ast_rate=s["al_ast"] / s["al_fgm"], d_fg3a100=100 * s["al_fg3a"] / s["al_tposs"],
        d_fg3m100=100 * s["al_fg3m"] / s["al_tposs"], d_fg3p=s["al_fg3m"] / s["al_fg3a"], d_n=n)


SUMCOLS = ["al_pts", "al_tposs", "al_fga", "al_fta", "al_reb", "reb", "miss", "al_ast", "al_fgm", "al_fg3a", "al_fg3m"]


def pregame_profiles(g):
    """Perfil defensivo de cada equipe ANTES de cada um de seus jogos (soma acumulada deslocada, dentro da temporada).
    Com menos de 8 jogos na temporada, usa a temporada anterior completa (marcado em d_src)."""
    g = g.sort_values(["team_id", "season_label", "game_date", "game_id"])
    cs = g.groupby(["team_id", "season_label"])[SUMCOLS].cumsum() - g[SUMCOLS]
    n = g.groupby(["team_id", "season_label"]).cumcount()
    prof = pd.DataFrame(_profile_from_sums(cs, n.replace(0, np.nan)), index=g.index)
    prof["d_src"] = np.where(n >= MIN_GAMES_PROFILE, "temporada até a véspera", "")
    # temporada anterior completa como reserva
    full = {k: _profile_from_sums(v[SUMCOLS].sum(), len(v)) for k, v in g.groupby(["team_id", "season_label"])}
    seasons = sorted(g.season_label.unique())
    prev = {s: seasons[i - 1] for i, s in enumerate(seasons) if i}
    for i in np.where(n < MIN_GAMES_PROFILE)[0]:
        idx = g.index[i]
        key = (g.at[idx, "team_id"], prev.get(g.at[idx, "season_label"]))
        if key in full:
            for c, v in full[key].items():
                prof.at[idx, c] = v
            prof.at[idx, "d_src"] = "temporada anterior"
        else:
            prof.loc[idx, [c for c in prof.columns if c.startswith("d_") and c != "d_src"]] = np.nan
    out = g[["game_id", "team_id", "opp_team_id", "game_date", "season_label"]].join(prof)
    return out[out.d_src != ""]


def current_profiles(g, season):
    cur = g[g.season_label == season]
    return pd.DataFrame({tid: _profile_from_sums(v[SUMCOLS].sum(), len(v)) for tid, v in cur.groupby("team_id")}).T


# ------------------------------------------------------------------ jogadores: base por minuto
def player_games(p):
    q = p[p.mins > 0].copy()
    q["tsa"] = q.fga + 0.44 * q.fta
    q = q.sort_values(["player_id", "game_date", "game_id"]).reset_index(drop=True)
    grp = q.groupby(["player_id", "season_label"])
    for c in METRICS + ["mins"]:
        q["cum_" + c] = grp[c].cumsum() - q[c]      # antes do jogo
        q["tot_" + c] = grp[c].transform("sum")      # temporada inteira (para leave-one-out)
    q["prior_n"] = grp.cumcount()
    for c in METRICS:
        q["exp_pre_" + c] = np.where(q.prior_n >= 5, q["cum_" + c] / q.cum_mins.replace(0, np.nan) * q.mins, np.nan)
        loo_min = (q.tot_mins - q.mins).replace(0, np.nan)
        q["exp_loo_" + c] = (q["tot_" + c] - q[c]) / loo_min * q.mins
    q["n_season"] = grp.game_id.transform("count")
    return q


def season_role_table(q, season):
    """Função estatística principal (mutuamente exclusiva) por jogador na temporada. Proxy — não é posição."""
    s = q[q.season_label == season].groupby("player_id").agg(n=("game_id", "count"), mins=("mins", "sum"), pts=("pts", "sum"), reb=("reb", "sum"),
                                                              ast=("ast", "sum"), fg3a=("fg3a", "sum"), fga=("fga", "sum"), blk=("blk", "sum"))
    per = s[["pts", "reb", "ast", "fg3a", "fga", "blk"]].div(s.mins, axis=0) * 36
    mpg = s.mins / s.n
    role = pd.Series("Coadjuvante", index=s.index)
    vol = (per.fga >= 15) | (per.pts >= 20)
    role[vol] = "Pontuador de volume"
    role[(per.fg3a >= 7) & ~vol] = "Arremessador"
    role[(per.reb >= 10) | (per.blk >= 1.8)] = "Pivô/reboteiro"
    role[per.ast >= 7] = "Criador primário"
    role[(s.n < 5) | (mpg < 10)] = "Rotação curta"
    return role


# ------------------------------------------------------------------ posições listadas (ESPN) por casamento único de nome
def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[.'’\-]", " ", s)
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", " ", s)
    return " ".join(s.split())


def fetch_espn_rosters(timeout=30):
    import requests
    rows, errs = [], []
    for ab in ESPN_IDS:
        try:
            r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{ab.lower()}/roster", timeout=timeout)
            r.raise_for_status()
            for a in r.json().get("athletes", []):
                rows.append(dict(team=ab, name=a.get("displayName"), pos=(a.get("position") or {}).get("abbreviation")))
        except Exception as e:  # noqa: BLE001
            errs.append(f"{ab}: {e!r}")
    return pd.DataFrame(rows, columns=["team", "name", "pos"]), errs


def map_positions(rosters, names, q, season):
    """ESPN (nome, time) -> player_id. Só aceita casamento único entre jogadores que atuaram pelo mesmo time na temporada.
    Retorna Series player_id -> G/F/C e estatística de cobertura."""
    if rosters is None or rosters.empty or not names:
        return pd.Series(dtype=object), dict(matched=0, roster=0, ambiguous=0)
    played = q[q.season_label == season].groupby("team_id").player_id.unique().to_dict()
    pos, amb = {}, 0
    for r in rosters.itertuples():
        tid = ESPN_IDS.get(str(r.team))
        if tid is None or r.pos not in ("G", "F", "C"):
            continue
        key = _norm(r.name)
        cands = [pid for pid in played.get(tid, []) if _norm(names.get(int(pid), "")) == key]
        if len(cands) == 1:
            pos[int(cands[0])] = r.pos
        elif len(cands) > 1:
            amb += 1
    return pd.Series(pos, dtype=object), dict(matched=len(pos), roster=int(len(rosters)), ambiguous=amb)


def play_positions(q, season, espn, min_games=5, min_mpg=12, out_today=None):
    """Posição DE JOGO entre F e C (pedido do Eduardo, 30/11): a ESPN dá só G/F/C de elenco e erra o papel de alguns grandes
    (ex.: Diabaté listado F, joga de pivô; Naz Reid listado C, joga de ala-pivô aberto ao lado dele). Regras, por 36 min na temporada:
      F → C: jogo interior puro (menos de 2,5 tentativas de 3 e ≥ 10,5 rebotes);
      C → F: grande que abre a quadra (≥ 5 tentativas de 3 e < 11 rebotes) E que divide o time com um pivô interior de ≥ 20 min/jogo.
    Com out_today (boletim do dia), pivô interior que está FORA não conta: o ala-pivô aberto volta a ser C naquele jogo.
    G não muda. Retorna (Series posição, lista de mudanças (player_id, ESPN, jogo, motivo))."""
    if espn is None or not len(espn):
        return espn, []
    c = q[q.season_label == season]
    s = c.groupby("player_id").agg(n=("game_id", "count"), mins=("mins", "sum"), reb=("reb", "sum"), fg3a=("fg3a", "sum"), tid=("team_id", "last"))
    per = s[["reb", "fg3a"]].div(s.mins.replace(0, np.nan), axis=0) * 36
    per["mpg"], per["n"], per["tid"] = s.mins / s.n, s.n, s.tid
    per = per[(per.n >= min_games) & (per.mpg >= min_mpg)]
    inter = (per.fg3a < 2.5) & (per.reb >= 10.5)
    out, ch = espn.copy(), []
    for pid, r in per.iterrows():
        e_ = espn.get(int(pid))
        if e_ == "F" and inter[pid]:
            out[int(pid)] = "C"
            ch.append((int(pid), "F", "C", f"{r.fg3a:.1f} tentativas de 3 e {r.reb:.1f} rebotes por 36 min"))
        elif e_ == "C" and r.fg3a >= 5 and r.reb < 11:
            mates = per[(per.tid == r.tid) & (per.index != pid) & inter & (per.mpg >= 20) & ~per.index.isin(list(out_today or []))]
            if len(mates):
                out[int(pid)] = "F"
                ch.append((int(pid), "C", "F", f"{r.fg3a:.1f} tentativas de 3 e {r.reb:.1f} rebotes por 36 min, ao lado de um pivô interior"))
    return out, ch


# ------------------------------------------------------------------ 1/2. concessão por grupo (função ou posição)
def concession(q, season, group):
    """Por defesa × grupo × métrica: produção real ÷ esperada (própria taxa leave-one-out × minutos) dos adversários."""
    c = q[(q.season_label == season) & (q.n_season >= 5)].copy()
    c["grp"] = c.player_id.map(group)
    c = c.dropna(subset=["grp"])
    rows = []
    for (d, gname), v in c.groupby(["opp_team_id", "grp"]):
        r = dict(defense=int(d), grp=gname, n_pg=len(v), n_games=v.game_id.nunique())
        for m in METRICS:
            A, E = v[m].sum(), v["exp_loo_" + m].sum()
            r[f"ratio_{m}"] = A / E if E > 0 else np.nan
            r[f"shr_{m}"] = (A + SHRINK[m]) / (E + SHRINK[m])
            r[f"act_{m}"] = A / r["n_games"]
            r[f"exp_{m}"] = E / r["n_games"]
        rows.append(r)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    for m in METRICS:   # 1 = quem MAIS cede acima do esperado para aquele grupo
        df[f"rank_{m}"] = df.groupby("grp")[f"shr_{m}"].rank(ascending=False, method="min")
    return df


def concession_lines(df, tid, kind):
    """Frases curtas: onde a defesa mais cede e onde mais segura."""
    v = df[df.defense == tid] if len(df) else df
    if v.empty:
        return []
    items = []
    for r in v.itertuples():
        for m in METRICS:
            if r.n_pg < 12:
                continue
            items.append((getattr(r, f"shr_{m}") - 1, r.grp, m, getattr(r, f"ratio_{m}"), int(getattr(r, f"rank_{m}")), r.n_pg, r.n_games,
                          getattr(r, f"act_{m}"), getattr(r, f"exp_{m}")))
    if not items:
        return []
    items.sort(key=lambda x: -x[0])
    lab = (lambda g: g.lower()) if kind == "função" else (lambda g: POS_LBL.get(g, g))
    out = []
    hi = [x for x in items if x[0] >= 0.06][:2]
    lo = [x for x in sorted(items, key=lambda x: x[0]) if x[0] <= -0.06][:2]
    if hi:
        out.append("Cede mais: " + "; ".join(f"{MLBL[m]} a {lab(g)} {pct(r)} ({k}º/30, {npg} atuações)" for _, g, m, r, k, npg, ng, a, e in hi))
    if lo:
        out.append("Segura mais: " + "; ".join(f"{MLBL[m]} a {lab(g)} {pct(r)} ({k}º/30, {npg} atuações)" for _, g, m, r, k, npg, ng, a, e in lo))
    if not out:
        out.append(f"Sem desvio relevante por {kind}: tudo entre 94% e 106% do esperado.")
    return out


# ------------------------------------------------------------------ 3. ritmo
def pace_block(g, season, home, away):
    cur = g[g.season_label == season]
    sp = cur.groupby("team_id").pace.mean()
    lg = sp.mean()
    rk = sp.rank(ascending=False, method="min")
    res = dict(lg=lg)
    for tid in (home, away):
        v = cur[cur.team_id == tid]
        res[tid] = dict(season=v.pace.mean(), l10=v.pace.tail(10).mean(), l5=v.pace.tail(5).mean(), rank=int(rk.get(tid, 0)), n=len(v),
                        loc=v[v.home == (tid == home)].pace.mean() if "home" in v.columns else np.nan,
                        pa_pg=v.al_pts.mean(), drtg=100 * v.al_pts.sum() / v.al_tposs.sum())
    res["exp"] = lg + (res[home]["season"] - lg) + (res[away]["season"] - lg)
    # ritmo x defesa (não confundir): ranks de pontos cedidos por jogo vs por 100 posses
    pa = cur.groupby("team_id").al_pts.mean().rank(method="min")
    dr = (100 * cur.groupby("team_id").al_pts.sum() / cur.groupby("team_id").al_tposs.sum()).rank(method="min")
    for tid in (home, away):
        res[tid]["rk_pa"], res[tid]["rk_drtg"] = int(pa.get(tid, 0)), int(dr.get(tid, 0))
    return res


def pace_word(x, lg):
    return "rápido" if x > lg + 1.5 else "lento" if x < lg - 1.5 else "médio"


# ------------------------------------------------------------------ 4. forma: minutos × volume × eficiência
def decompose(base, recent, m):
    """Variação da produção por jogo (recente − temporada) dividida em minutos, volume e eficiência (decomposição log-média)."""
    if base is None or recent is None:
        return None
    if m == "pts":
        fb = [base["mins"], base["tsa"] / base["mins"], base["pts"] / max(base["tsa"], 1e-9)]
        fr = [recent["mins"], recent["tsa"] / recent["mins"], recent["pts"] / max(recent["tsa"], 1e-9)]
    elif m == "fg3m":
        fb = [base["mins"], base["fg3a"] / base["mins"], base["fg3m"] / max(base["fg3a"], 1e-9)]
        fr = [recent["mins"], recent["fg3a"] / recent["mins"], recent["fg3m"] / max(recent["fg3a"], 1e-9)]
    else:
        fb = [base["mins"], base[m] / base["mins"], 1.0]
        fr = [recent["mins"], recent[m] / recent["mins"], 1.0]
    yb, yr = base[m], recent[m]
    if yb <= 0 or yr <= 0 or min(fb + fr) <= 0:
        return dict(base=yb, recent=yr, delta=yr - yb, parts=None)
    L = (yr - yb) / (np.log(yr) - np.log(yb)) if abs(yr - yb) > 1e-9 else yr
    parts = [L * np.log(a / b) for a, b in zip(fr, fb)]
    return dict(base=yb, recent=yr, delta=yr - yb, parts=parts)


def _agg(v):
    if v.empty:
        return None
    s = v[["mins", "pts", "reb", "ast", "fg3m", "fg3a", "tsa"]].mean().to_dict()
    s["n"] = len(v)
    s["ts"] = v.pts.sum() / (2 * v.tsa.sum()) if v.tsa.sum() else np.nan
    return s


def form_line(fs, fr, m, wlab):
    d = decompose(fs, fr, m)
    if d is None:
        return None, None
    txt = f"{MLBL[m].capitalize()} {wlab} {n1(d['recent'])} vs {n1(d['base'])} na temporada ({sg(d['delta'])})"
    tag = "estável"
    if d["parts"] and abs(d["delta"]) >= max(0.12 * d["base"], 0.6 if m in ("pts", "reb", "ast") else 0.4):
        mi, vo, ef = d["parts"]
        names = ["minutos", "volume (tentativas/min)" if m in ("pts", "fg3m") else "taxa por minuto", "aproveitamento"]
        main = int(np.argmax(np.abs(d["parts"])))
        tag = ("alta" if d["delta"] > 0 else "queda") + " puxada por " + names[main]
        txt += f": minutos {sg(mi)}, {'volume' if m in ('pts', 'fg3m') else 'taxa/min'} {sg(vo)}" + (f", aproveitamento {sg(ef)}" if m in ("pts", "fg3m") else "")
        if main == 2 and d["delta"] > 0:
            tag += " — tende a regredir"
    return txt, tag


# ------------------------------------------------------------------ 5. defesas parecidas (por métrica, perfil pré-jogo)
def zstats(pre):
    cols = sorted({c for v in FEATS.values() for c in v})
    return pre[cols].mean(), pre[cols].std(ddof=0)


def similar_games(pg, pre, prof_today, opp, m, mu, sd, k=8):
    """Jogos do jogador cujos adversários tinham, ANTES daquele jogo, o perfil mais parecido com o do adversário de hoje."""
    f = FEATS[m]
    x = pg.merge(pre[["game_id", "team_id", "d_src"] + f].rename(columns={"team_id": "opp_team_id"}), on=["game_id", "opp_team_id"], how="inner")
    x = x[(x.mins >= 10) & x["exp_pre_" + m].notna()].dropna(subset=f)
    if x.empty or opp not in prof_today.index:
        return None
    zt = (prof_today.loc[opp, f].astype(float) - mu[f]) / sd[f]
    zx = (x[f] - mu[f]) / sd[f]
    x = x.assign(dist=np.sqrt(((zx - zt.values) ** 2).sum(axis=1) / len(f)))
    x = x[x.dist <= 1.0].nsmallest(k, "dist")
    if x.empty:
        return None
    A, E = x[m].sum(), x["exp_pre_" + m].sum()
    return dict(n=len(x), mean=x[m].mean(), med=x[m].median(), sd=x[m].std(), mins=x.mins.mean(), ratio=A / E if E > 0 else np.nan,
                dist=x.dist.mean(), rows=x.sort_values("game_date", ascending=False))


# ------------------------------------------------------------------ 6. sensibilidade à defesa
def tercile_labels(pre, season_col="season_label"):
    """Para cada métrica, classifica o perfil pré-jogo de cada adversário em forte/média/fraca (terços dentro da temporada).
    Forte = cede menos naquela métrica."""
    out = pre[["game_id", "team_id", season_col]].copy()
    for m in METRICS:
        c = PRIMARY[m]
        r = pre.groupby(season_col)[c].rank(pct=True)
        out["t_" + m] = np.where(r <= 1 / 3, "forte", np.where(r > 2 / 3, "fraca", "média"))
    return out.rename(columns={"team_id": "opp_team_id"})


def sensitivity_table(q, terc, min_games=15):
    """Razão real/esperado contra defesas fortes e fracas, por jogador e métrica, + referência da liga."""
    x = q.merge(terc.drop(columns=["season_label"]), on=["game_id", "opp_team_id"], how="inner")
    x = x[x.mins >= 10]
    res, league = {}, {}
    for m in METRICS:
        e = "exp_pre_" + m
        y = x[x[e].notna()]
        lg = y.groupby("t_" + m).apply(lambda v: v[m].sum() / v[e].sum(), include_groups=False)
        league[m] = dict(forte=lg.get("forte", np.nan), fraca=lg.get("fraca", np.nan))
        res[m] = y[["player_id", "game_id", "game_date", "opp_team_id", "t_" + m, m, e, "mins"]]
    return res, league


def player_sensitivity(sens, league, pid, m, rng):
    y = sens[m][sens[m].player_id == pid]
    e = "exp_pre_" + m
    s, w = y[y["t_" + m] == "forte"], y[y["t_" + m] == "fraca"]
    out = dict(n_s=len(s), n_w=len(w), lg_s=league[m]["forte"], lg_w=league[m]["fraca"])
    if len(s) < 5 or len(w) < 5 or min(s[e].sum(), w[e].sum()) < 3:
        out["label"] = "amostra insuficiente"
        return out
    rs, rw = s[m].sum() / s[e].sum(), w[m].sum() / w[e].sum()
    spread = rw - rs
    bs = []
    sv, se_, wv, we = s[m].values, s[e].values, w[m].values, w[e].values
    for _ in range(300):
        i, j = rng.integers(0, len(s), len(s)), rng.integers(0, len(w), len(w))
        bs.append(wv[j].sum() / max(we[j].sum(), 1e-9) - sv[i].sum() / max(se_[i].sum(), 1e-9))
    lo, hi = np.percentile(bs, [10, 90])
    lg_spread = league[m]["fraca"] - league[m]["forte"]
    # Validação (docs/MATCHUP.md): a diferença forte×fraca individual NÃO se repete entre metades da amostra
    # (correlação ≈ 0 em pontos, rebotes e 3; 0,18 em assistências). Por isso o padrão é "dentro do padrão da liga"
    # e só casos extremos recebem outro rótulo, sempre como sinal fraco.
    if lo > lg_spread and spread > 2 * lg_spread:
        label = "varia mais que o típico"
    elif rs >= 1.0 and hi < 0 and len(s) >= 10:
        label = "mantém o nível contra defesas fortes"
    else:
        label = "dentro do padrão da liga"
    out.update(rs=rs, rw=rw, spread=spread, lo=lo, hi=hi, lg_spread=lg_spread, label=label)
    return out


# ------------------------------------------------------------------ orquestração
class Matchup:
    def __init__(self, p, t, date, names=None, rosters=None):
        self.date = pd.Timestamp(date)
        self.season = f"{self.date.year if self.date.month >= 10 else self.date.year - 1}-{(self.date.year + 1 if self.date.month >= 10 else self.date.year) % 100:02d}"
        self.names = names or {}
        p, t = prep(p, t, self.date)
        self.g = team_games(t)
        self.pre = pregame_profiles(self.g)
        self.mu, self.sd = zstats(self.pre)
        self.prof = current_profiles(self.g, self.season)
        self.q = player_games(p)
        self.roles = season_role_table(self.q, self.season)
        self.conc_role = concession(self.q, self.season, self.roles[self.roles != "Rotação curta"])
        self.conc_all = concession(self.q, self.season, pd.Series("todos", index=self.q.player_id.unique()))
        self.pos_espn, self.pos_cov = map_positions(rosters, self.names, self.q, self.season)
        self.pos, self.pos_changes = play_positions(self.q, self.season, self.pos_espn)
        self.pos_cov = dict(self.pos_cov, adjusted=len(self.pos_changes))
        self.conc_pos = concession(self.q, self.season, self.pos) if len(self.pos) else pd.DataFrame()
        self.terc = tercile_labels(self.pre)
        self.sens, self.league = sensitivity_table(self.q, self.terc)
        self.rng = np.random.default_rng(20261130)
        self.hist_max = str(self.g.game_date.max().date()) if len(self.g) else None

    def nm(self, pid):
        return self.names.get(int(pid), f"ID {pid}")

    def team(self, tid, oid, home):
        conc_r = concession_lines(self.conc_role, tid, "função")
        conc_p = concession_lines(self.conc_pos, tid, "posição") if len(self.conc_pos) else []
        v = self.conc_all[self.conc_all.defense == tid]
        gen = []
        if len(v):
            x = v.iloc[0]
            gen = [", ".join(f"{MLBL[m]} {pct(x[f'ratio_{m}'])} ({int(x[f'rank_{m}'])}º)" for m in METRICS)]
        return dict(conc_all=gen, conc_role=conc_r, conc_pos=conc_p,
                    role_tbl=self.conc_role[self.conc_role.defense == tid] if len(self.conc_role) else pd.DataFrame(),
                    pos_tbl=self.conc_pos[self.conc_pos.defense == tid] if len(self.conc_pos) else pd.DataFrame())

    def player(self, pid, tid, oid):
        v = self.q[(self.q.player_id == pid)]
        cur = v[(v.season_label == self.season) & (v.team_id == tid)]
        if len(cur) < 3:
            return None
        fs, f5, f10 = _agg(cur), _agg(cur.tail(5)), _agg(cur.tail(10))
        role = self.roles.get(pid, "—")
        res = dict(pid=pid, name=self.nm(pid), team=tid, role=role, pos=self.pos.get(pid), n=len(cur), fs=fs, f5=f5, f10=f10, metrics={})
        for m in METRICS:
            t5, tag5 = form_line(fs, f5, m, "L5")
            t10, tag10 = form_line(fs, f10, m, "L10")
            sim = similar_games(v, self.pre, self.prof, oid, m, self.mu, self.sd)
            sen = player_sensitivity(self.sens, self.league, pid, m, self.rng)
            # como o adversário de hoje cede para a função / posição deste jogador
            opp_role = self.conc_role[(self.conc_role.defense == oid) & (self.conc_role.grp == role)] if len(self.conc_role) else pd.DataFrame()
            opp_pos = self.conc_pos[(self.conc_pos.defense == oid) & (self.conc_pos.grp == res["pos"])] if len(self.conc_pos) and res["pos"] else pd.DataFrame()
            res["metrics"][m] = dict(form5=t5, tag5=tag5, form10=t10, tag10=tag10, sim=sim, sens=sen,
                                     opp_role=opp_role.iloc[0].to_dict() if len(opp_role) else None,
                                     opp_pos=opp_pos.iloc[0].to_dict() if len(opp_pos) else None)
        return res


# ------------------------------------------------------------------ dados para a página visual
def _f(x, d=3):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, d) if np.isfinite(x) else None


def _conc_cells(row):
    return {m: [_f(row[f"ratio_{m}"]), int(row[f"rank_{m}"]), int(row["n_pg"])] for m in METRICS}


def _driver(fs, f5, m):
    d = decompose(fs, f5, m)
    if not d:
        return None
    out = dict(season=_f(d["base"], 2), l5=_f(d["recent"], 2), delta=_f(d["delta"], 2), driver=None)
    if d["parts"] and abs(d["delta"]) >= max(0.12 * d["base"], 0.6 if m in ("pts", "reb", "ast") else 0.4):
        k = int(np.argmax(np.abs(d["parts"])))
        out["driver"] = ["min", "vol", "efic"][k]
        out["parts"] = [_f(x, 2) for x in d["parts"]]
    return out


def game_data(mx, home, away, players, ABBR, max_players=5):
    """Tudo o que a página visual precisa para um jogo, em JSON simples (sem texto analítico)."""
    pb = pace_block(mx.g, mx.season, home, away)
    G = dict(away=ABBR[away], home=ABBR[home],
             pace=dict(lg=_f(pb["lg"], 1), exp=_f(pb["exp"], 1),
                       teams=[dict(ab=ABBR[t], season=_f(pb[t]["season"], 1), l10=_f(pb[t]["l10"], 1), rank=pb[t]["rank"],
                                   rk_pa=pb[t]["rk_pa"], rk_drtg=pb[t]["rk_drtg"]) for t in (away, home)]),
             conc={}, players=[])
    for tid in (away, home):
        rows = []
        a = mx.conc_all[mx.conc_all.defense == tid]
        if len(a):
            rows.append(dict(label="Geral", kind="geral", cells=_conc_cells(a.iloc[0])))
        if len(mx.conc_pos):
            for gname in ("G", "F", "C"):
                v = mx.conc_pos[(mx.conc_pos.defense == tid) & (mx.conc_pos.grp == gname)]
                if len(v):
                    rows.append(dict(label=gname, kind="pos", cells=_conc_cells(v.iloc[0])))
        for gname in ROLE_ORDER:
            v = mx.conc_role[(mx.conc_role.defense == tid) & (mx.conc_role.grp == gname)] if len(mx.conc_role) else []
            if len(v):
                rows.append(dict(label=gname, kind="func", cells=_conc_cells(v.iloc[0])))
        G["conc"][ABBR[tid]] = rows
    for tid in (away, home):
        oid = home if tid == away else away
        shown = 0
        for pid, t_, st in players:
            if t_ != tid or st == "out" or shown >= max_players:
                continue
            r = mx.player(pid, tid, oid)
            if not r or r["fs"]["mins"] < 18:
                continue
            shown += 1
            P = dict(name=r["name"], team=ABBR[tid], role=r["role"], pos=r["pos"], doubt=st in ("doubtful", "questionable"), n=r["n"],
                     min=_f(r["fs"]["mins"], 1), min5=_f(r["f5"]["mins"], 1), m={})
            for m in METRICS:
                x = r["metrics"][m]
                sim = x["sim"]
                sen = x["sens"]
                P["m"][m] = dict(
                    form=_driver(r["fs"], r["f5"], m),
                    sim=None if not sim else dict(n=sim["n"], ratio=_f(sim["ratio"]),
                                                  g=[[f"{z.game_date:%d/%m/%y}", ABBR.get(int(z.opp_team_id), "?"), int(round(z.mins)), int(z[m]), _f(z["exp_pre_" + m], 1)]
                                                     for _, z in sim["rows"].iterrows()]),
                    sens=dict(label=sen["label"], rs=_f(sen.get("rs")), rw=_f(sen.get("rw")), ns=sen["n_s"], nw=sen["n_w"],
                              lg_s=_f(sen["lg_s"]), lg_w=_f(sen["lg_w"])),
                    opp_pos=None if not x["opp_pos"] else [_f(x["opp_pos"][f"ratio_{m}"]), int(x["opp_pos"]["n_pg"])],
                    opp_role=None if not x["opp_role"] else [_f(x["opp_role"][f"ratio_{m}"]), int(x["opp_role"]["n_pg"])])
            G["players"].append(P)
    return G


def _e(x):
    import html as _h
    return _h.escape("" if x is None else str(x))
