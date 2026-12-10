"""BDH · Inteligência esportiva — dossiê da rodada (linha esportiva, §4–15), para TODO o universo elegível.

Universo = todos os jogadores com jogo pela equipe nos últimos 15 jogos dela na temporada, mais os projetados pelo V3/V7.1
da rodada. Quem não tem amostra aparece com "cobertura insuficiente" (nunca some). Nada do mercado entra aqui.
Fontes internas: base do motor (players/teams parquet), registro prospectivo da execução (fixtures, shadow_projections,
status_pre_jogo), cache de titulares do E1 (records/ops/e1_tit), escalação/SOMBRAE1/SELECOES já gravados na pasta do dia,
distribuições congeladas do V7.1 (v71_dist.csv, quando a execução tem).
"""
from __future__ import annotations

import glob
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import history as H
from history import ALL, COMBOS, METRICS, ML, PAR, jf
import regime as RG
import thesis as TH

ABBR = H.PT.ABBR


def _latest(day_dir, pat, before=None):
    fs = sorted(glob.glob(str(Path(day_dir) / pat)), key=lambda f: Path(f).stem.rsplit("_", 1)[-1])
    if before is not None:
        fs = [f for f in fs if _stamp(f) and _stamp(f) <= before]
    return fs[-1] if fs else None


def _stamp(f):
    s = Path(f).stem.rsplit("_", 1)[-1]
    try:
        return datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def v71_table(dist_path):
    """{(player_id, metric): {mean, median, p_over(list em 0,5..60,5)}} do v71_dist.csv (ops/v71_probs.py; só linhas conferidas)."""
    out = {}
    if not dist_path or not Path(dist_path).exists():
        return out
    d = pd.read_csv(dist_path)
    for r in d.itertuples():
        if not getattr(r, "matches_record", False) or not isinstance(r.p_over, str) or not r.p_over:
            continue
        out[(int(r.player_id), r.metric)] = dict(mean=float(r.mean), median=float(r.median), p=json.loads(r.p_over))
    return out


def v71_prob(v, line):
    """P(acima da linha) e P(devolução) pela distribuição congelada. Linha .5: direto; inteira: P(X ≥ L+1) e P(X = L)."""
    if not v:
        return None, None
    p = v["p"]
    if float(line) != int(line) + 0.5 and float(line) == int(line):
        L = int(line)
        hi = p[L] if L < len(p) else 0.0                 # P(X > L + 0,5) = P(X ≥ L + 1)
        lo = p[L - 1] if 1 <= L <= len(p) else 1.0       # P(X > L − 0,5) = P(X ≥ L)
        return hi, max(lo - hi, 0.0)
    i = int(np.floor(line))
    return (p[i] if 0 <= i < len(p) else (1.0 if i < 0 else 0.0)), 0.0


def build(players, teams, rec_dir, day_dir, records, mode, now=None, dist=None, names=None, only_games=None, pbp_dir=None):
    now = now or datetime.now(timezone.utc)
    rec_dir, day_dir = Path(rec_dir), Path(day_dir)
    man = json.loads((rec_dir / "manifest.json").read_text())
    target = man["target_date"]
    p, t, g = H.load(players, teams)
    p = p[p.game_date < pd.Timestamp(target)]
    t = t[t.game_date < pd.Timestamp(target)]
    g = g[g.game_date < pd.Timestamp(target)]
    fx = pd.read_csv(rec_dir / "fixtures.csv", dtype={"game_id": str})
    proj = pd.read_csv(rec_dir / "shadow_projections.csv", dtype={"game_id": str})
    stp = rec_dir / "status_pre_jogo.csv"
    status = pd.read_csv(stp) if stp.exists() else pd.DataFrame(columns=["player_id", "team_id", "status", "observed_at", "source", "player"])
    st_map = {int(r.player_id): str(r.status) for r in status.itertuples() if pd.notna(r.player_id)}
    names = dict(names or {})
    for r in status.itertuples():
        if isinstance(r.player, str) and "," in r.player and int(r.player_id) not in names:
            a, c = r.player.split(",", 1)
            names[int(r.player_id)] = f"{c.strip()} {a.strip()}"
    # escalação, SOMBRAE1 e seleções DESTA edição (ou anteriores no dia), só se gravadas antes de `now`
    esc_f = _latest(day_dir, f"BDH_{target}_*_ESCALACAO_*.json", now)
    esc = {}
    if esc_f:
        try:
            import disponibilidade as DP
            esc = DP.times_escalacao(json.loads(Path(esc_f).read_text()))
            for x in esc.values():
                for pid, nm in x["nomes"].items():
                    names.setdefault(int(pid), nm)
        except Exception as ex:   # noqa: BLE001
            print("::warning::escalação ilegível", repr(ex))
    e1_f = _latest(day_dir, f"BDH_{target}_*_SOMBRAE1_*.csv", now)
    e1 = {}
    if e1_f:
        for r in pd.read_csv(e1_f).itertuples():
            e1[int(r.player_id)] = float(r.e1_min) if pd.notna(r.e1_min) else None
    sel_f = None
    for md in ("T15", "T30", "T60", "PRELIMINAR"):
        sel_f = sel_f or _latest(day_dir, f"BDH_{target}_{md}_SELECOES_*.csv", now)
    sel = {}
    if sel_f:
        s = pd.read_csv(sel_f)
        s = s[s.best.astype(str) == "True"] if "best" in s else s
        for r in s.itertuples():
            sel[(int(r.player_id), r.metric)] = dict(side=r.side, line=float(r.line), chance=float(r.chance), klass=r.klass)
            names.setdefault(int(r.player_id), r.player)
    V71 = v71_table(dist)
    pre_tabs = H.pregame_tables(g, target)
    rest = H.team_rest(g)
    starters, cov = H.starters_map(records, p, target) if records else (pd.Series(dtype=float), 0.0)
    H.MATE_GAMES.clear()
    for pid, gs in p[p.mins > 0].groupby("player_id").game_id:
        H.MATE_GAMES[int(pid)] = set(gs)
    OPP = H.Opp(p, g, target)
    # INTEL-1.2: zonas de arremesso (pbp ESPN em cache) — descritivas; fonte ausente não interrompe nada
    ZN, ZR, ZNT = None, {}, 0
    try:
        import zonas as ZZ
        season = str(g.season_label.iloc[-1]) if len(g) else None
        ZN = ZZ.Zones(pbp_dir, p, target, season, names=names) if pbp_dir and season else None
        if ZN is not None and ZN.ok:
            ZR, ZNT = ZN.ranks(sorted(set(g[g.season_label == season].team_id.astype(int))))
    except Exception as ex:   # noqa: BLE001
        print("::warning::zonas indisponíveis", repr(ex))
        ZN = None
    # 10/12 (em investigação, pré-registro research/contexto_adversarios): forma recente × adversários enfrentados, concessão à POSIÇÃO
    # até a véspera de cada jogo. Só texto na fundamentação; não entra na classe esportiva, seleções nem probabilidades.
    ADV = None
    try:
        import adversarios as AD
        qa = AD.player_games_pre(p, target)
        season_ = str(g.season_label.iloc[-1]) if len(g) else None
        pmap, _ = AD.positions_from_pbp(pbp_dir, p, target, [season_], names) if pbp_dir and season_ else (pd.Series(dtype=object), {})
        qa["pos"] = qa.player_id.map(pmap)
        ADV = dict(POS=AD.AsOf(qa, "pos", "posição"), ROLE=AD.AsOf(qa, "role_pre", "função"), pos=pmap,
                   role=qa.sort_values("game_date").groupby("player_id").role_pre.last())
    except Exception as ex:   # noqa: BLE001 — leitura descritiva; falha não interrompe nada
        print("::warning::forma × adversários indisponível", repr(ex))
    H.ADV = ADV
    lg = OPP.lg
    lgt = H.PT.league_team_table(g, target)
    games = []
    for r in fx.itertuples():
        if only_games and r.game_id not in only_games:
            continue
        h, a = int(r.home_team_id), int(r.away_team_id)
        start = pd.Timestamp(r.start_utc)
        start = start.tz_localize("UTC") if start.tzinfo is None else start
        try:
            pot = H.PT.game_potential(g, lg, h, a, target, lgt)
        except Exception as ex:   # noqa: BLE001
            print("::warning::potencial", r.game_id, repr(ex))
            pot = None
        gm = dict(id=r.game_id, home=h, away=a, hn=ABBR.get(h, str(h)), an=ABBR.get(a, str(a)), start_utc=start.isoformat(),
                  started=bool(now >= start), context=game_context(pot, h, a, g, target), teams={}, players=[])
        for tid, oid in ((h, a), (a, h)):
            gm["teams"][str(tid)] = team_identity(g, tid, target, st_map, p, names, esc.get(tid))
            U = universe(p, proj, tid, r.game_id, target)
            try:
                gm["teams"][str(tid)]["redistribution"] = team_redistribution(p, tid, target, st_map, esc.get(tid), names, U)
            except Exception as ex:   # noqa: BLE001
                print("::warning::redistribuição", tid, repr(ex))
            for pid in U:
                try:
                    pl = player_dossier(p, t, g, pid, tid, oid, target, pre_tabs, rest, starters, names, OPP, pot, proj, st_map, esc.get(tid),
                                        e1.get(pid), sel, V71, mode)
                except Exception as ex:   # noqa: BLE001 — um jogador com falha não derruba os demais
                    import traceback
                    traceback.print_exc()
                    pl = dict(pid=pid, tid=tid, n=names.get(pid, str(pid)), coverage="falha no cálculo", error=repr(ex), metrics={})
                if ZN is not None and ZN.ok:
                    try:
                        prof = ZN.player(pid)
                        pl["zonas"] = dict(perfil=prof, compat=ZZ.compat(prof, ZN.defense(oid), ZR.get(oid), ZNT))
                    except Exception as ex:   # noqa: BLE001
                        print("::warning::zonas do jogador", pid, repr(ex))
                gm["players"].append(pl)
        if ZN is not None and ZN.ok:   # sentido inverso: o que cada defesa cede e quem do outro lado mais arremessa ali
            for tid, oid in ((h, a), (a, h)):
                try:
                    dfn = ZN.defense(tid)
                    opp_pl = [(q["pid"], q["n"]) for q in gm["players"] if q["tid"] == oid]
                    prof = {q["pid"]: ((q.get("zonas") or {}).get("perfil")) for q in gm["players"] if q["tid"] == oid}
                    gm["teams"][str(tid)]["defesa_zonas"] = dict(perfil=dfn, rank=ZR.get(tid), n_times=ZNT,
                                                                vulneraveis=ZZ.vulnerabilities(dfn, opp_pl, prof))
                except Exception as ex:   # noqa: BLE001
                    print("::warning::zonas da defesa", tid, repr(ex))
        games.append(gm)
    return dict(target_date=target, mode=mode, generated_utc=now.isoformat(), protocol=PAR["protocol_version"],
                params_hash=params_hash(), sources=dict(rec_dir=str(rec_dir.name), manifest_run=man.get("run_id"), escalacao=esc_f and Path(esc_f).name,
                                                          sombrae1=e1_f and Path(e1_f).name, selecoes=sel_f and Path(sel_f).name,
                                                          v71_dist=bool(V71), titularidade_cobertura=jf(cov, 3),
                                                          base_ultima_data=str(p.game_date.max().date()) if len(p) else None,
                                                          zonas=(ZN.cover if ZN is not None and ZN.ok else (ZN.why if ZN is not None else "sem cache de pbp"))),
                games=games)


def params_hash():
    import hashlib
    return hashlib.sha256((H.HERE / "params.json").read_bytes()).hexdigest()[:12]


def universe(p, proj, tid, gid, target):
    """Jogadores elegíveis: jogaram pela equipe em algum dos últimos 15 jogos dela na temporada, ou foram projetados hoje."""
    k = PAR["history"]["recent_team_games_roster"]
    cur = p.season_label.max()
    tg = p[(p.team_id == tid) & (p.season_label == cur)][["game_id", "game_date"]].drop_duplicates().sort_values("game_date").tail(k).game_id
    rec = set(p[(p.team_id == tid) & p.game_id.isin(tg) & (p.mins > 0)].player_id)
    pj = set(proj[(proj.team_id == tid) & (proj.game_id == gid)].player_id.astype(int))
    # jogadores que mudaram de equipe: ficam só na equipe atual (último jogo)
    last = p[p.player_id.isin(rec | pj)].sort_values("game_date").groupby("player_id").team_id.last()
    keep = [int(x) for x in rec | pj if last.get(x, tid) == tid or x in pj]
    mins = p[(p.team_id == tid) & (p.season_label == cur)].groupby("player_id").mins.sum()
    return sorted(keep, key=lambda x: -mins.get(x, 0))


def game_context(pot, h, a, g, target):
    if not pot:
        return dict(available=False)
    v = pot["val"]
    em = v[h]["pts"] - v[a]["pts"]
    risk = "equilíbrio provável" if abs(em) < 5 else ("favoritismo moderado" if abs(em) < 10 else "risco de placar elástico")
    return dict(available=True, poss=jf(pot["poss"], 1), pace=jf(pot["pace"], 1), pts_home=jf(v[h]["pts"], 1), pts_away=jf(v[a]["pts"], 1),
                exp_margin_home=jf(em, 1), script=risk, tiers=dict(poss=H.PT.tier("poss"), pace=H.PT.tier("pace"), pts=H.PT.tier("pts")),
                note="Potencial do confronto (ops/potential.py): só posses, pace e 3PA mostraram ganho preditivo; margem esperada é referência de risco, não previsão de roteiro.")


def team_redistribution(p, tid, target, st_map, esc, names, U):
    """Companheiros relevantes fora hoje (boletim/escalação) ou com retorno possível (fora nos últimos jogos e disponíveis hoje)."""
    cur = p[p.game_date < pd.Timestamp(target)].season_label.max()
    q = p[(p.team_id == tid) & (p.season_label == cur) & (p.game_date < pd.Timestamp(target))]
    tg = q[["game_id", "game_date"]].drop_duplicates().sort_values("game_date").game_id.tolist()
    mpg = q[q.mins > 0].groupby("player_id").mins.mean()
    out_ids, back_ids = [], []
    for pid, v in mpg.items():
        if v < RG.RD["absent_min_mpg"]:
            continue
        pid = int(pid)
        out_today = st_map.get(pid) == "out" or (esc and pid in esc.get("inativos", set()))
        played = set(q[(q.player_id == pid) & (q.mins > 0)].game_id)
        miss = 0
        for gid in reversed(tg):
            if gid in played:
                break
            miss += 1
        if out_today:
            out_ids.append(pid)
        elif miss >= RG.R["mate_min_absent"]:
            back_ids.append(pid)
    res = []
    for flag, ids in (("fora hoje", out_ids), ("retorno possível (fora nos últimos jogos, sem restrição no boletim)", back_ids)):
        for z in RG.redistribution(p, tid, target, cur, ids, names, U):
            res.append(dict(z, situacao=flag))
    return res


def _rtg(w):
    return 100 * w["pg_pts"] / w["poss"] if w.get("poss") else None


def team_identity(g, tid, target, st_map, p, names, esc):
    pre = g[(g.team_id == tid) & (g.game_date < pd.Timestamp(target))]
    cur = pre.season_label.max()
    s = pre[pre.season_label == cur]
    if s.empty:
        return dict(n=0)
    ws, w10 = H.PT.window_stats(s), H.PT.window_stats(s.tail(10))
    ds, d10 = H.PT.window_stats(s, "al_"), H.PT.window_stats(s.tail(10), "al_")
    out = [dict(pid=int(pid), n=names.get(int(pid), str(pid)), st=stt) for pid, stt in st_map.items()
           if stt in ("out", "doubtful", "questionable") and int(pid) in set(p[(p.team_id == tid) & (p.season_label == cur)].player_id)]
    return dict(n=int(len(s)), w=int((s.pts > s.al_pts).sum()), pace=jf(ws["pace"], 1), pace10=jf(w10["pace"], 1),
                ortg=jf(_rtg(ws), 1), drtg=jf(_rtg(ds), 1), ortg10=jf(_rtg(w10), 1), drtg10=jf(_rtg(d10), 1),
                fg3a=jf(ws["fg3a"], 1), ast_rate=jf(ws["ast_rate"], 3), oreb=jf(ws["oreb_share"], 3), tov=jf(ws["tov"], 1),
                absences=out, lineup=(dict(status=esc["status"], starters=[names.get(int(k), str(k)) for k in esc["titulares"]]) if esc else None))


# ------------------------------------------------------------------ jogador
def _today_cells(m, oid, OPP, target, pre_tabs, g, tid, rest, home, starter_now, mates, mates_out, names):
    """Condição de HOJE em cada linha pré-jogo da matriz (mesmos rótulos das células)."""
    cur = g.season_label.max()
    cells = {}
    d = pd.Timestamp(target)
    k = _terc(_asof_today(g, cur, "al_" + H.TEAM_KEY[m], "al_poss"), oid) if m in H.TEAM_KEY else None
    if k is not None:
        cells[f"Adversário em {ML[m]} (até a véspera)"] = H.OPP_LBL[k]
    pace = _asof_today(g, cur, "pace")
    a, b = _terc(pace, tid), _terc(pace, oid)
    if a is not None and b is not None:
        cells["Ritmo esperado (até a véspera)"] = H.PACE_LBL[int(round((a + b) / 2))]
    if starter_now is not None:
        cells["Titularidade (ESPN)"] = "titular" if starter_now else "reserva"
    if home is not None:
        cells["Mando"] = "casa" if home else "fora"
    last = g[(g.team_id == tid) & (g.game_date < d)].game_date.max()
    if pd.notna(last):
        rd = (d - last).days
        cells["Descanso"] = "2º jogo seguido" if rd == 1 else ("1 dia" if rd == 2 else "2+ dias")
    for mid, mpg in mates:
        cells[f"Com {names.get(mid, mid)} ({mpg:.0f} min/j)"] = "ausente" if names.get(mid, mid) in mates_out else "presente"
    return cells


_TODAY_CACHE: dict = {}


def _asof_today(g, season, num, den=None):
    k = (id(g), season, num, den)
    if k not in _TODAY_CACHE:
        s = g[g.season_label == season]
        a = s.groupby("team_id")
        if den:
            v = 100 * a[num].sum() / a[den].sum()
        else:
            v = a[num].mean()
        v = v[a.size() >= 5]
        _TODAY_CACHE[k] = v
    return _TODAY_CACHE[k]


def _terc(v, team):
    if team not in v.index or len(v) < 10:
        return None
    r = v.rank(pct=True)[team]
    return 0 if r <= 1 / 3 else (2 if r > 2 / 3 else 1)


def player_dossier(p, t, g, pid, tid, oid, target, pre_tabs, rest, starters, names, OPP, pot, proj, st_map, esc, e1_min, sel, V71, mode):
    fr, info = H.player_games(p, t, g, pid, tid, target, pre_tabs, rest, starters)
    nm = names.get(pid, str(pid))
    pr = proj[(proj.player_id == pid) & (proj.team_id == tid)]
    prj = pr.iloc[0] if len(pr) else None
    status = st_map.get(pid, "available")
    if esc and pid in esc.get("inativos", set()):
        status = "out"
    starter_now = None
    lineup = None
    if esc and esc.get("titulares"):
        starter_now = pid in esc["titulares"]
        lineup = f"{'titular' if starter_now else 'fora do quinteto'} ({esc['status']})"
    out = dict(pid=pid, tid=tid, n=nm, status=status, lineup=lineup, games_n=int(len(fr)), n_cur=info.get("n_cur", 0),
               proj_min=jf(prj.v3_min, 1) if prj is not None else None, e1_min=jf(e1_min, 1),
               projected=prj is not None, metrics={})
    if len(fr) < PAR["history"]["min_games_any"]:
        out["coverage"] = f"cobertura insuficiente ({len(fr)} jogos)"
        return out
    out["coverage"] = "ok" if prj is not None else "sem projeção do V3/V7.1 (só leitura esportiva)"
    out["log"] = dict(cols=["d", "opp", "h", "min", "pts", "reb", "ast", "fg3m", "fga", "fg3a", "fta", "mar", "st", "rest", "ritmo"] + [f"o_{m}" for m in METRICS],
                      rows=[[f"{r.game_date:%d/%m/%y}", ABBR.get(int(r.opp_team_id), ""), r.home, jf(r.mins, 1), r.pts, r.reb, r.ast, r.fg3m, r.fga, r.fg3a, r.fta,
                             jf(r.margin, 0), None if pd.isna(r.starter) else int(r.starter), jf(r.rest, 0), r.pace_exp] + [getattr(r, "opp_" + m) for m in METRICS]
                            for r in fr.itertuples()])
    mates = H.teammates(p, tid, pid, target, info["cur"])
    mates_out = [names.get(mid, str(mid)) for mid, _ in mates if st_map.get(mid) == "out" or (esc and mid in esc.get("inativos", set()))]
    mates_back = [names.get(mid, str(mid)) for mid, _ in mates if names.get(mid, str(mid)) not in mates_out]
    reg = RG.detect(fr, mates, H.MATE_GAMES, names, dict(starter=starter_now, mates_out=mates_out, mates_back=mates_back))
    out["regime"] = reg
    out["opps"] = RG.opportunities(fr)
    out["combo_dep"] = RG.combo_dependence(fr) if COMBOS else None
    rmin = None
    for c in reg["changes"]:
        if c["kind"] in ("minutos", "titularidade") and not str(c["current"]).startswith("encerrada"):
            rmin = float(RG._cur(fr).iloc[c["i"]:].mins.median())
            break
    now_base = dict(status=status, proj_min=out["proj_min"], e1_min=e1_min, mates_out=mates_out, sel={},
                    v71={}, regime_min=rmin)
    levels_by = {}
    for m in ALL:
        v71 = V71.get((pid, m))
        x = dict(identity=H.identity(fr, m, info), curve=H.curve(fr, m))
        cv = x["curve"]
        mid = float(np.floor(np.median(fr[m])) + 0.5)
        levels = sorted({L for L in (cv["over_level"], cv["under_level"], mid) if L is not None})
        x["levels"] = levels
        x["matrix"] = H.matrix(fr, m, levels, mates, names)
        x["exceptions"] = dict(Over=H.exceptions(fr, m, cv["over_level"], "Over", mates, names),
                               Under=H.exceptions(fr, m, cv["under_level"], "Under", mates, names),
                               supera=H.surpasses(fr, m, cv["atypical_from"], mates, names))
        lay = OPP.layers(oid, m) if m not in COMBOS else None   # combinados: defesa lida nos componentes
        x["opp"] = dict(layers=lay["layers"] if lay else None, rel=(f"concessão relativa {lay['rel'] * 100:.0f}% do esperado" if lay and lay.get("rel") else None),
                        rel_v=lay.get("rel") if lay else None, p100_rel=lay.get("p100_rel") if lay else None,
                        similar=OPP.similar(pid, oid, m), h2h=OPP.h2h(fr, oid, m))
        x["reaction"] = H.reaction(fr, m)
        x["agenda"] = H.agenda(fr, m)   # INTEL-1.2: adversários anteriores (concessão até a véspera de cada jogo)
        ADV = getattr(H, "ADV", None)
        if ADV and m not in COMBOS:
            try:
                import adversarios as AD
                x["contexto_adv"] = AD.reading(fr, m, ADV["pos"].get(pid), ADV["role"].get(pid), oid, target, ADV["POS"], ADV["ROLE"],
                                               similar=x["opp"].get("similar"), abbr=ABBR)
            except Exception as ex:   # noqa: BLE001
                print("::warning::forma × adversários", pid, m, repr(ex))
        x["opportunity"] = opportunity(pot, tid, oid, m, fr)
        if v71:
            v71 = dict(mean=jf(v71["mean"], 2), median=jf(v71["median"], 2), p=v71["p"],
                       p_at={str(L): jf(v71_prob(v71, L)[0], 3) for L in levels})
        pg = (lambda k: jf(prj.get(k), 2) if prj is not None else None)   # noqa: E731 — combinados não têm projeção do motor
        ref = dict(v3=pg(f"v3_{m}"), v3_min=out["proj_min"], v71_mean=pg(f"dec_mean_{m}"), v71_med=pg(f"dec_med_{m}"), p10=pg(f"p10_{m}"), p90=pg(f"p90_{m}"),
                   v71_p_at=(v71 or {}).get("p_at"), sel=sel.get((pid, m)))
        x["refs"] = ref
        now = dict(now_base, v71={m: v71} if v71 else {}, sel={m: sel.get((pid, m))} if sel.get((pid, m)) else {},
                   cells=_today_cells(m, oid, OPP, target, pre_tabs, g, tid, rest, home_flag(proj, pid, tid, pot), starter_now, mates, mates_out, names))
        th = dict(Over=TH.classify_side(x, m, "Over", now), Under=TH.classify_side(x, m, "Under", now))
        x["thesis"] = th
        x["today"] = now["cells"]
        x["answers"] = TH.answers_sport(x, m, now, th)
        x["vals"] = fr[m].tolist()
        x["combo"] = m in COMBOS
        levels_by[m] = [cv["over_level"], cv["under_level"]]
        x.pop("p", None)
        if v71:
            x["v71_p"] = v71["p"][:45]
        out["metrics"][m] = x
    out["regime_view"] = RG.regime_view(fr, reg, levels_by)
    return out


def home_flag(proj, pid, tid, pot):
    if pot is None:
        return None
    return tid == pot.get("home")


def opportunity(pot, tid, oid, m, fr):
    """Potencial coletivo ligado à métrica (ops/potential.py) + participação L10 do jogador. Observado × derivado × proxy separados."""
    if not pot or m in COMBOS:
        return None
    v = pot["val"][tid]
    rows = []
    if m == "pts":
        rows = [("Posses esperadas", pot["poss"], "poss"), ("FGA esperados da equipe", v["fga"], "fga"), ("FTA esperados", v["fta"], "fta"),
                ("Pontos esperados da equipe", v["pts"], "pts")]
        share = fr.tail(10).pts.sum() / max(fr.tail(10).t_pts.sum(), 1)
        part = ("% dos pontos da equipe (L10, observado)", share)
    elif m == "fg3m":
        rows = [("Posses esperadas", pot["poss"], "poss"), ("3PA esperados da equipe", v["fg3a"], "fg3a"), ("3P% esperado", v["fg3_pct"], "fg3_pct")]
        part = ("% dos 3PA da equipe (L10, observado)", fr.tail(10).fg3a.sum() / max(fr.tail(10).t_fg3a.sum(), 1))
    elif m == "reb":
        tot = v["reb_avail"] + pot["val"][oid]["reb_avail"]
        rows = [("Posses esperadas", pot["poss"], "poss"), ("Rebotes disponíveis no jogo (derivado)", tot, "reb_avail")]
        part = ("% dos rebotes do jogo capturados em quadra (L10, proxy)", fr.tail(10).reb.sum() / max(fr.tail(10).reb_opp.sum(), 1))
    else:
        rows = [("Posses esperadas", pot["poss"], "poss"), ("Cestas esperadas da equipe", v["fgm"], "fgm"), ("Assistências esperadas da equipe", v["ast"], "ast")]
        part = ("% das cestas dos companheiros em quadra assistidas (L10, proxy)", fr.tail(10).ast.sum() / max(fr.tail(10).ast_opp.sum(), 1))
    return dict(rows=[dict(lab=a, v=jf(b, 2), tier=H.PT.tier(k)) for a, b, k in rows], part=dict(lab=part[0], v=jf(part[1], 3)),
                note="Valores esperados = referência coletiva (derivados). Só posses, pace e 3PA têm ganho preditivo demonstrado; o resto é contexto.")
