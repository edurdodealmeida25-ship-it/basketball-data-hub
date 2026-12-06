"""Portões de qualidade G1–G9 por temporada, reconciliação com o calendário oficial da NBA e amostra de auditoria manual.
Uso: python gates.py --data <coleta> --rec <reconstrução> --rec2 <2ª reconstrução> --players <nba players parquet>
                     --teams <nba teams parquet> --out <dir>
"""
import argparse, hashlib, json, re, sys, unicodedata
from pathlib import Path
import numpy as np
import pandas as pd

P = json.loads(Path(__file__).with_name("params.json").read_text())
G = P["portoes"]
IDS = dict(ATL=1610612737, BOS=1610612738, BKN=1610612751, CHA=1610612766, CHI=1610612741, CLE=1610612739,
           DAL=1610612742, DEN=1610612743, DET=1610612765, GS=1610612744, HOU=1610612745, IND=1610612754,
           LAC=1610612746, LAL=1610612747, MEM=1610612763, MIA=1610612748, MIL=1610612749, MIN=1610612750,
           NO=1610612740, NY=1610612752, OKC=1610612760, ORL=1610612753, PHI=1610612755, PHX=1610612756,
           POR=1610612757, SAC=1610612758, SA=1610612759, TOR=1610612761, UTAH=1610612762, WSH=1610612764)
STATS = G["G6b_estatisticas_individuais"]["stats"]


def nm(x):
    x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().lower()
    x = re.sub(r"[^a-z ]", " ", x)
    return " ".join(w for w in x.split() if w not in {"jr", "sr", "ii", "iii", "iv", "v"})


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def frac(ok, n):
    return float(ok) / n if n else float("nan")


def season(z, sn, NBA_P, NBA_T, out):
    D, R = Path(z.data), Path(z.rec)
    games = pd.read_csv(D / f"games_{sn}.csv", dtype={"game_id": str, "home_id": str, "away_id": str})
    sb = pd.read_csv(D / f"scoreboard_{sn}.csv", dtype={"game_id": str}) if (D / f"scoreboard_{sn}.csv").exists() else pd.DataFrame()
    box = pd.read_csv(D / f"box_{sn}.csv.gz", dtype={"game_id": str, "team_id": str, "athlete": str})
    tp = pd.read_csv(R / f"team_periods_{sn}.csv", dtype={"game_id": str, "team_id": str})
    stn = pd.read_csv(R / f"stints_{sn}.csv.gz", dtype={"game_id": str})
    plg = pd.read_csv(R / f"player_game_{sn}.csv.gz", dtype={"game_id": str, "team_id": str, "athlete": str})
    gs = pd.read_csv(R / f"game_summary_{sn}.csv", dtype={"game_id": str})
    man = json.loads((D / "coleta_manifest.json").read_text())["temporadas"].get(sn, {})
    a, b = P["temporadas"][sn]
    res, prob = {}, {}

    # ---------- G8: calendário oficial NBA × ESPN
    nt = NBA_T[(NBA_T.season_label == sn) & (NBA_T.game_date >= a) & (NBA_T.game_date <= b)].copy()
    nt["date"] = nt.game_date.dt.strftime("%Y-%m-%d")
    ng = nt.groupby("game_id").agg(date=("date", "first"), t=("team_id", lambda s: tuple(sorted(int(x) for x in s)))).reset_index()
    games["t"] = [tuple(sorted((IDS.get(h, -1), IDS.get(w, -2)))) for h, w in zip(games.home, games.away)]
    m = ng.merge(games[["game_id", "date", "t"]].rename(columns={"game_id": "espn_id"}), on=["date", "t"], how="left")
    miss = m[m.espn_id.isna()].copy()
    if len(miss) and len(sb):
        sb["t"] = [tuple(sorted((IDS.get(h, -1), IDS.get(w, -2)))) for h, w in zip(sb.home, sb.away)]
        x = miss.merge(sb[["date", "t", "game_id", "season_type", "completed", "status"]], on=["date", "t"], how="left")
        miss = x.assign(motivo=np.where(x.game_id_y.isna(), "sem evento ESPN na data", "evento ESPN não baixado: " + x.status.astype(str)))
    falhas_dia = man.get("dias_falha", [])
    espn_only = games[~games.game_id.isin(m.espn_id.dropna())]
    res["G8_cobertura"] = dict(jogos_nba=int(len(ng)), casados=int(m.espn_id.notna().sum()), nba_sem_espn=int(len(miss)),
                               espn_sem_nba=int(len(espn_only)), espn_sem_nba_lista=espn_only[["game_id", "date", "home", "away"]].to_dict("records"),
                               dias_falha=falhas_dia, jogos_falha=man.get("jogos_falha", []),
                               nba_sem_espn_lista=miss.drop(columns=["t"], errors="ignore").astype(str).to_dict("records")[:50])
    res["G8_cobertura"]["passa"] = bool(len(miss) == 0 and not falhas_dia and not man.get("jogos_falha"))
    mp = m.dropna(subset=["espn_id"]).rename(columns={"game_id": "nba_game_id"})[["nba_game_id", "espn_id"]]
    gnba = dict(zip(mp.espn_id, mp.nba_game_id))
    # universo dos portões = jogos do calendário oficial NBA (exclui All-Star, Rising Stars, final da Copa etc.)
    keep = set(gnba)
    tp, stn, plg, gs = (d[d.game_id.isin(keep)].copy() for d in (tp, stn, plg, gs))
    games = games[games.game_id.isin(keep)].copy()

    # ---------- G1 cinco em quadra
    res["G1_cinco_em_quadra"] = dict(frac=frac(tp.valid.sum(), len(tp)), n=int(len(tp)),
                                     status=tp.status.value_counts().to_dict(),
                                     invalidos_por_status=tp[tp.valid == 0].status.value_counts().to_dict(),
                                     com_anomalia=int((tp.anomalias > 0).sum()), relogio_volta=int((tp.relogio_volta > 0).sum()))
    res["G1_cinco_em_quadra"]["n_invalidos"] = int((tp.valid == 0).sum())
    res["G1_cinco_em_quadra"]["passa"] = res["G1_cinco_em_quadra"]["frac"] >= G["G1_cinco_em_quadra"]["min_frac_time_periodo"]
    tg_valid = tp.groupby(["game_id", "team_id"]).valid.min().rename("tg_valid").reset_index()

    # ---------- G4 atribuição
    v = tp[tp.valid == 1]
    res["G4_atribuicao"] = dict(frac=frac(v.att_ok.sum(), v.att_n.sum()), n=int(v.att_n.sum()),
                                frac_todos=frac(tp.att_ok.sum(), tp.att_n.sum()))
    res["G4_atribuicao"]["n_excluidos_periodos_invalidos"] = int(tp.att_n.sum() - v.att_n.sum())
    res["G4_atribuicao"]["passa"] = res["G4_atribuicao"]["frac"] >= G["G4_atribuicao"]["min_frac_eventos"]

    # ---------- G5 minutos coletivos (todos os times-jogo, inclusive inválidos)
    gs2 = gs.set_index("game_id")
    tg = tp.groupby(["game_id", "team_id"]).agg(sec=("sec_coletivo", "sum"), nper=("period", "max")).reset_index()
    tg["alvo"] = 5 * (2880 + 300 * (tg.nper - 4).clip(lower=0))
    tg = tg.merge(tg_valid, on=["game_id", "team_id"], how="left")
    ok5 = (tg.sec - tg.alvo).abs() <= G["G5_minutos_coletivos"]["tol_s"]
    tgv = tg
    res["G5_minutos_coletivos"] = dict(frac=frac(ok5.sum(), len(tg)), n=int(len(tg)), n_falhas=int((~ok5).sum()),
                                       falhas_em_time_jogo_invalido=int(((~ok5.to_numpy()) & (tgv.tg_valid.to_numpy() == 0)).sum()),
                                       frac_condicionado_validos=frac(((tgv.sec - tgv.alvo).abs() <= 5)[tgv.tg_valid == 1].sum(), int((tgv.tg_valid == 1).sum())))
    res["G5_minutos_coletivos"]["passa"] = res["G5_minutos_coletivos"]["frac"] >= G["G5_minutos_coletivos"]["min_frac_time_jogo"]

    # ---------- G3 placar final (pbp = ESPN = NBA)
    gg = games.set_index("game_id")
    j = gs.merge(games[["game_id", "home_final", "away_final", "home", "away"]], on="game_id", how="left")
    nbapts = NBA_T.set_index(["game_id", "team_id"]).pts.to_dict()
    def nba_pts(eid, abbr):
        k = gnba.get(eid)
        return nbapts.get((k, IDS.get(abbr))) if k else np.nan
    j["nba_h"] = [nba_pts(e, h) for e, h in zip(j.game_id, j.home)]; j["nba_a"] = [nba_pts(e, w) for e, w in zip(j.game_id, j.away)]
    ok3 = (j.pts_pbp_h == j.home_final) & (j.pts_pbp_a == j.away_final) & (j.nba_h == j.home_final) & (j.nba_a == j.away_final)
    ok3v = (j.ptsv_h == j.home_final) & (j.ptsv_a == j.away_final) & (j.nba_h == j.home_final) & (j.nba_a == j.away_final)
    if z.revisao:
        ok3 = ok3v
    res["G3_placar_final"] = dict(frac=frac(ok3.sum(), len(j)), n=int(len(j)), pbp_eq_espn=frac(((j.pts_pbp_h == j.home_final) & (j.pts_pbp_a == j.away_final)).sum(), len(j)),
                                  espn_eq_nba=frac(((j.nba_h == j.home_final) & (j.nba_a == j.away_final)).sum(), len(j)),
                                  falhas=j[~ok3][["game_id", "pts_pbp_h", "home_final", "nba_h", "pts_pbp_a", "away_final", "nba_a"]].astype(str).to_dict("records")[:30])
    res["G3_placar_final"]["alternativa_valor_evento"] = frac(((j.ptsv_h == j.home_final) & (j.ptsv_a == j.away_final) & (j.nba_h == j.home_final) & (j.nba_a == j.away_final)).sum(), len(j))
    res["G3_placar_final"]["algum_metodo"] = frac((ok3 | ((j.ptsv_h == j.home_final) & (j.ptsv_a == j.away_final) & (j.nba_h == j.home_final) & (j.nba_a == j.away_final))).sum(), len(j))
    res["G3_placar_final"]["metodo"] = "valor de cada evento de pontuação" if z.revisao else "placar corrido (pré-registrado)"
    res["G3_placar_final"]["n_falhas"] = int((~ok3).sum())
    res["G3_placar_final"]["falhas"] = j[~ok3][["game_id", "pts_pbp_h", "ptsv_h", "home_final", "nba_h", "pts_pbp_a", "ptsv_a", "away_final", "nba_a"]].astype(str).to_dict("records")[:40]
    res["G3_placar_final"]["passa"] = res["G3_placar_final"]["frac"] >= G["G3_placar_final"]["min_frac_jogos"]

    # ---------- G7 pontos por período × parcial ESPN
    lines = {}
    for _, r in games.iterrows():
        for side, tid in (("home", r.home_id), ("away", r.away_id)):
            try:
                for i, x in enumerate(json.loads(r[f"{side}_lines"]), 1):
                    lines[(r.game_id, str(tid), i)] = float(x)
            except Exception:  # noqa: BLE001
                pass
    tp["parcial"] = [lines.get((g_, t_, p_)) for g_, t_, p_ in zip(tp.game_id, tp.team_id, tp.period)]
    ok7 = tp.parcial.notna() & ((tp.pts_valor if z.revisao else tp.pts_pbp) == tp.parcial)
    res["G7_pontos_por_periodo"] = dict(frac=frac(ok7.sum(), len(tp)), n=int(len(tp)), sem_parcial=int(tp.parcial.isna().sum()))
    res["G7_pontos_por_periodo"]["alternativa_valor_evento"] = frac((tp.parcial.notna() & (tp.pts_valor == tp.parcial)).sum(), len(tp))
    res["G7_pontos_por_periodo"]["n_falhas"] = int((~ok7).sum())
    res["G7_pontos_por_periodo"]["passa"] = res["G7_pontos_por_periodo"]["frac"] >= G["G7_pontos_por_periodo"]["min_frac_time_periodo"]

    # ---------- casamento de jogadores ESPN → NBA, sem circularidade:
    # vetor do BOX ESPN (pts, reb, ast, stl, blk, pf, +/-), não das contagens do pbp que serão validadas.
    # Pares únicos no time-jogo → mapa atleta ESPN → player_id NBA por maioria (≥ 90% e ≥ 2 jogos) → aplicado a todos.
    def bx(k, st):
        try:
            d = dict(zip(json.loads(k), json.loads(st)))
            return [float(d[c]) for c in ("points", "rebounds", "assists", "steals", "blocks", "fouls", "plusMinus")]
        except Exception:  # noqa: BLE001
            return None
    bv = box.assign(v=[bx(k, st) for k, st in zip(box["keys"], box["stats"])]).dropna(subset=["v"])
    VC = ["v_pts", "v_reb", "v_ast", "v_stl", "v_blk", "v_pf", "v_pm"]
    bv[VC] = pd.DataFrame(bv.v.tolist(), index=bv.index)
    bv["nba_game_id"] = bv.game_id.map(gnba)
    tid_ab = {}
    for _, r in games.iterrows():
        tid_ab[(r.game_id, str(r.home_id))] = r.home; tid_ab[(r.game_id, str(r.away_id))] = r.away
    bv["nba_team"] = pd.Series([IDS.get(tid_ab.get((g_, str(t_)))) for g_, t_ in zip(bv.game_id, bv.team_id)], index=bv.index, dtype=float)
    np_ = NBA_P[NBA_P.game_id.isin(set(gnba.values()))].copy()
    nv = np_.assign(v_pts=np_.pts_nba, v_reb=np_.reb_nba, v_ast=np_.ast_nba, v_stl=np_.stl, v_blk=np_.blk, v_pf=np_.pf,
                    v_pm=pd.to_numeric(np_.plus_minus, errors="coerce"))
    nv[VC] = nv[VC].astype(float)
    ub = bv[~bv.duplicated(["nba_game_id", "nba_team"] + VC, keep=False)]
    un = nv[~nv.duplicated(["game_id", "team_id"] + VC, keep=False)]
    pairs = ub.merge(un[["game_id", "team_id", "player_id"] + VC], left_on=["nba_game_id", "nba_team"] + VC,
                     right_on=["game_id", "team_id"] + VC, suffixes=("", "_n"))
    cnt = pairs.groupby(["athlete", "player_id"]).size().rename("n").reset_index()
    cnt["tot"] = cnt.groupby("athlete").n.transform("sum")
    best = cnt.sort_values("n", ascending=False).drop_duplicates("athlete")
    best = best[(best.n >= 2) & (best.n / best.tot >= 0.9)]
    amap = dict(zip(best.athlete, best.player_id))
    plg["nba_game_id"] = plg.game_id.map(gnba)
    plg["player_id"] = plg.athlete.map(amap)
    jj = plg.merge(np_.drop(columns=["team_id"]), left_on=["nba_game_id", "player_id"], right_on=["game_id", "player_id"],
                   how="left", suffixes=("", "_nba"))
    n_all = len(plg)
    jj = jj[jj.minutes_numeric.notna()].copy()
    res["casamento_jogadores"] = dict(metodo="vetor do box ESPN (pts, reb, ast, stl, blk, pf, +/-) + mapa por maioria",
                                      atletas_mapeados=len(amap), atletas=int(plg.athlete.nunique()),
                                      frac_jogador_jogo=frac(len(jj), n_all), n=int(n_all))
    jj = jj.merge(tg_valid, on=["game_id", "team_id"], how="left")

    # ---------- G2 minutos individuais (times-jogo com todos os períodos válidos)
    if z.revisao and "heave_regra" in jj:
        jj["fga"] = jj.fga - jj.heave_regra; jj["fg3a"] = jj.fg3a - jj.heave_regra
    ja = jj[jj.minutes_numeric > 0]
    ea = (ja.sec / 60 - ja.minutes_numeric).abs()
    jv = jj[(jj.tg_valid == 1) & (jj.minutes_numeric > 0)]
    err = (jv.sec / 60 - jv.minutes_numeric).abs()
    res["G2_minutos_individuais"] = dict(frac=frac((err <= G["G2_minutos_individuais"]["tol_min"]).sum(), len(err)),
                                         mediana_erro=float(err.median()) if len(err) else None, n=int(len(err)),
                                         p95_erro=float(err.quantile(.95)) if len(err) else None,
                                         n_excluidos=int(len(ja) - len(jv)), frac_todos=frac((ea <= 1).sum(), len(ea)), n_todos=int(len(ea)))
    g2 = res["G2_minutos_individuais"]
    g2["passa"] = bool(g2["frac"] >= G["G2_minutos_individuais"]["min_frac"] and g2["mediana_erro"] <= G["G2_minutos_individuais"]["max_mediana_erro_min"])

    # ---------- G6b estatísticas individuais × NBA (independe do quinteto)
    g6b = {}
    for c in STATS:
        cn = c + "_nba"
        if cn in jj:
            g6b[c] = frac((jj[c] == jj[cn]).sum(), len(jj))
    diag = {}
    if "heave" in jj and not z.revisao:
        diag["fga_sem_heave"] = frac(((jj.fga - jj.heave) == jj.fga_nba).sum(), len(jj))
        if "fg3a_nba" in jj:
            diag["fg3a_sem_heave"] = frac(((jj.fg3a - jj.heave) == jj.fg3a_nba).sum(), len(jj))
    res["G6b_estatisticas_individuais"] = dict(frac_exato=g6b, n=int(len(jj)), diagnostico=diag)
    res["G6b_estatisticas_individuais"]["passa"] = bool(all(x >= G["G6b_estatisticas_individuais"]["min_frac_exato"] for x in g6b.values()))

    # ---------- G6 posses × box oficial NBA
    poss = []
    for side, tcol in (("_h", "home_id"), ("_a", "away_id")):
        x = stn.groupby("game_id")["poss" + side].sum().rename("poss").reset_index()
        x["team_id"] = x.game_id.map(games.set_index("game_id")[tcol]); poss.append(x)
    poss = pd.concat(poss)
    poss["nba_game_id"] = poss.game_id.map(gnba)
    poss["nba_team"] = pd.Series([IDS.get(tid_ab.get((g_, str(t_)))) for g_, t_ in zip(poss.game_id, poss.team_id)], index=poss.index, dtype=float)
    nt2 = NBA_T.assign(poss_nba=NBA_T.fga + 0.44 * NBA_T.fta - NBA_T.oreb + NBA_T.tov)[["game_id", "team_id", "poss_nba"]]
    pq = poss.merge(nt2, left_on=["nba_game_id", "nba_team"], right_on=["game_id", "team_id"], how="inner", suffixes=("", "_n"))
    d6 = (pq.poss - pq.poss_nba).abs()
    res["G6_posses"] = dict(frac=frac((d6 <= G["G6_posses"]["tol_posses"]).sum(), len(pq)), n=int(len(pq)),
                            dif_media=float((pq.poss - pq.poss_nba).mean()) if len(pq) else None)
    res["G6_posses"]["passa"] = res["G6_posses"]["frac"] >= G["G6_posses"]["min_frac_time_jogo"]

    # ---------- G9 reprodutibilidade
    if z.rec2:
        files = sorted(p.name for p in R.glob(f"*_{sn}.csv*"))
        diff = [f for f in files if not (Path(z.rec2) / f).exists() or sha(R / f) != sha(Path(z.rec2) / f)]
        res["G9_reprodutibilidade"] = dict(arquivos=len(files), diferentes=diff, passa=not diff,
                                           sha256={f: sha(R / f) for f in files})

    # ---------- problemas / descrição
    prob["duplicados"] = int(gs.duplicados.sum()) if "duplicados" in gs else None
    prob["prorrogacoes"] = int((gs.n_periodos > 4).sum())
    prob["trocas_por_time_jogo_mediana"] = float(tp.groupby(["game_id", "team_id"]).n_subs.sum().median())
    prob["stints_por_jogo_mediana"] = float(stn.groupby("game_id").size().median())
    prob["stints_validos_frac_tempo"] = frac((stn.dur * stn.valid).sum(), stn.dur.sum())
    prob["times_jogo_todos_validos"] = frac(tg_valid.tg_valid.sum(), len(tg_valid))
    prob["rebotes_equipe_frac"] = frac(stn[["oreb_team_h", "dreb_team_h", "oreb_team_a", "dreb_team_a"]].sum().sum(),
                                       stn[["oreb_h", "dreb_h", "oreb_team_h", "dreb_team_h", "oreb_a", "dreb_a", "oreb_team_a", "dreb_team_a"]].sum().sum())
    if z.revisao:
        gm = games[["game_id", "date", "home", "away", "home_id", "away_id", "home_final", "away_final"]].copy()
        gm["margem"] = (pd.to_numeric(gm.home_final) - pd.to_numeric(gm.away_final)).abs()
        gm = gm.merge(gs[["game_id", "n_periodos"]], on="game_id")
        tv = tg_valid.merge(gm, on="game_id")
        tv["mandante"] = tv.team_id == tv.home_id.astype(str)
        tv["prorrogacao"] = tv.n_periodos > 4
        tv["mes"] = tv.date.str[:7]
        vies = dict(n_validos=int(tv.tg_valid.sum()), n_excluidos=int((tv.tg_valid == 0).sum()))
        for nmv, grp in (("validos", tv[tv.tg_valid == 1]), ("excluidos", tv[tv.tg_valid == 0])):
            vies[nmv] = dict(prorrogacao=frac(grp.prorrogacao.sum(), len(grp)), margem_media=float(grp.margem.mean()) if len(grp) else None,
                             margem_ate_5=frac((grp.margem <= 5).sum(), len(grp)), mandante=frac(grp.mandante.sum(), len(grp)))
        vies["excluidos_por_mes"] = tv[tv.tg_valid == 0].groupby("mes").size().to_dict()
        vies["excluidos_por_time"] = tv[tv.tg_valid == 0].assign(t=np.where(tv[tv.tg_valid == 0].mandante, tv[tv.tg_valid == 0].home, tv[tv.tg_valid == 0].away)).groupby("t").size().sort_values(ascending=False).head(10).to_dict()
        res["vies_exclusoes"] = vies
        bad = tp[tp.valid == 0].merge(gm[["game_id", "date", "home", "away", "n_periodos"]], on="game_id")
        bad[["game_id", "date", "home", "away", "period", "team_id", "status", "n_inicio", "anomalias", "n_subs"]].to_csv(Path(out) / f"problemas_{sn}.csv", index=False)
    nec = ["G1_cinco_em_quadra", "G2_minutos_individuais", "G3_placar_final", "G4_atribuicao", "G5_minutos_coletivos",
           "G7_pontos_por_periodo", "G8_cobertura", "G9_reprodutibilidade"]
    res["fase3_viavel"] = bool(all(res.get(k, {}).get("passa") for k in nec))
    res["problemas"] = prob

    # ---------- amostra para auditoria manual
    rng = np.random.default_rng(20261206)
    cat = {}
    bad = set(tp[tp.valid == 0].game_id); comp = set(tp[tp.status == "completado"].game_id); ot = set(gs[gs.n_periodos > 4].game_id)
    clean = set(gs.game_id) - bad - comp - ot
    for nmc, pool in (("limpo", clean), ("completado", comp - bad), ("falha", bad), ("prorrogacao", ot - bad)):
        pool = sorted(pool)
        if pool:
            cat[nmc] = pool[int(rng.integers(len(pool)))]
    plays = pd.read_csv(D / f"plays_{sn}.csv.gz", dtype=str)
    PM = pd.read_csv(R / f"play_stint_{sn}.csv.gz", dtype={"game_id": str})
    names = dict(zip(box.athlete, box.name))
    adir = Path(out) / "auditoria_amostra"; adir.mkdir(parents=True, exist_ok=True)
    for nmc, gid in cat.items():
        t = tp[tp.game_id == gid]
        per = int(t[t.valid == 0].period.min()) if (t.valid == 0).any() else int(t[t.status == "completado"].period.min()) if (t.status == "completado").any() else (5 if nmc == "prorrogacao" else 2)
        s_ = stn[(stn.game_id == gid) & (stn.period == per)]
        pp = plays[(plays.game_id == gid) & (plays.period == str(per))].copy()
        pp = pp.sort_index()
        L = 720 if per <= 4 else 300
        lines_ = [f"# {sn} · {nmc} · jogo {gid} · período {per}", "", "Status: " + "; ".join(f"{r.team_id}={r.status} (válido={r.valid}, anomalias={r.anomalias})" for r in t[t.period == per].itertuples()), ""]
        pm = PM[(PM.game_id == gid) & (PM.period == per)]
        for r in s_.itertuples():
            lines_.append(f"## stint {r.stint}: {r.start:.0f}s–{r.end:.0f}s · casa: " + ", ".join(names.get(x, x) for x in str(r.home5).split("-")) +
                          " · visitante: " + ", ".join(names.get(x, x) for x in str(r.away5).split("-")))
            for q in plays.loc[pm[pm.stint == r.stint].ord.to_numpy()].itertuples():
                lines_.append(f"- {q.seq} · {q.clock} · {str(q.type).replace(chr(10), ' ')} · {str(q.text).replace(chr(10), ' ')}")
        (adir / f"{sn}_{nmc}_{gid}_P{per}.md").write_text("\n".join(lines_))
    res["auditoria_amostra"] = cat
    return res


def _rem(v, d):
    try:
        x = float(v)
        if x == x:
            return x
    except (TypeError, ValueError):
        pass
    d = str(d)
    if ":" in d:
        a, b = d.split(":", 1); return int(a) * 60 + float(b)
    try:
        return float(d)
    except ValueError:
        return 0.0


def main():
    ap = argparse.ArgumentParser()
    for k in ("data", "rec", "players", "teams", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--rec2", default="")
    ap.add_argument("--revisao", action="store_true", help="revisão 1: pontos pelo valor do evento e FGA/3PA pela regra oficial de heaves")
    z = ap.parse_args()
    NP = pd.read_parquet(z.players); NT = pd.read_parquet(z.teams)
    for d in (NP, NT):
        d["game_date"] = pd.to_datetime(d.game_date).dt.normalize()
        d["team_id"] = pd.to_numeric(d.team_id).astype(float)
        d["game_id"] = d.game_id.astype(str)
    NP = NP.rename(columns={c: c + "_nba" for c in STATS + ["reb"]})
    NP["minutes_numeric"] = pd.to_numeric(NP.minutes_numeric)
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    allres = {}
    for sn in P["temporadas"]:
        if (Path(z.rec) / f"team_periods_{sn}.csv").exists():
            allres[sn] = season(z, sn, NP, NT, out)
            print(sn, json.dumps({k: (v.get("frac", v.get("passa")) if isinstance(v, dict) else v) for k, v in allres[sn].items()}, default=str)[:900], flush=True)
    (out / "portoes.json").write_text(json.dumps(allres, indent=1, ensure_ascii=False, default=str))
    rows = []
    for sn, r in allres.items():
        for k, v in r.items():
            if isinstance(v, dict) and "passa" in v:
                rows.append(dict(temporada=sn, portao=k, valor=v.get("frac", v.get("frac_exato")), passa=v["passa"]))
    pd.DataFrame(rows).to_csv(out / "portoes.csv", index=False)


if __name__ == "__main__":
    sys.exit(main())
