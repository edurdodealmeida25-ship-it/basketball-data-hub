"""Livro de promovidos por horário + painel experimental (Eduardo, 06/12/2026) — só pesquisa, só lê os registros da operação.

Lê de `records/` (branch bdh/prospective-records): escalações de todos os horários, base do dia da sombra, registros da sombra,
odds (manhã, T-60, T-30 e a coleta pós-escalação do T-15), titulares realizados (ops/e1_tit) e o resultado (ledger).
As projeções do E1 são recalculadas com o código e os parâmetros congelados da sombra (ops/e1_sombra.py + .json), sem alterá-los.
Não grava nada em `records/`. Não calcula eficácia agregada: a régua (REGUA_PROMOVIDOS.md) só permite isso na leitura prevista.
"""
import argparse
import glob
import html as H
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for q in (ROOT / "ops",):
    sys.path.insert(0, str(q))
import book_audit as BA  # noqa: E402
import disponibilidade as DSP  # noqa: E402
import e1_sombra as ES  # noqa: E402
from odds_compare import name_key  # noqa: E402

M = ES.M
THR = 0.6
ORDER = ["PRELIMINAR", "T60", "T30", "T15"]
LAB = dict(PRELIMINAR="Manhã", T60="T-60", T30="T-30", T15="T-15")
MAIN = "T15"
ODDS_PAT = ("BDH_*_ODDSMANHA_*.json", "BDH_*_ODDS_RAW_*.json", "BDH_*_ODDSE1_*.json")
TEAM_FIX = {"LOS_ANGELES_CLIPPERS_NBA": "LA_CLIPPERS_NBA"}


def ts(stamp):
    return pd.to_datetime(stamp, format="%Y%m%dT%H%M%SZ", utc=True)


# nome do time -> team_id da NBA (cópia de research/e1b/vendor/injury_ids.py, para não depender de nba_api dentro da operação)
TEAMS = {"Atlanta Hawks": 1610612737, "Boston Celtics": 1610612738, "Cleveland Cavaliers": 1610612739, "New Orleans Pelicans": 1610612740,
 "Chicago Bulls": 1610612741, "Dallas Mavericks": 1610612742, "Denver Nuggets": 1610612743, "Golden State Warriors": 1610612744, "Houston Rockets": 1610612745,
 "LA Clippers": 1610612746, "Los Angeles Lakers": 1610612747, "Miami Heat": 1610612748, "Milwaukee Bucks": 1610612749, "Minnesota Timberwolves": 1610612750,
 "Brooklyn Nets": 1610612751, "New York Knicks": 1610612752, "Orlando Magic": 1610612753, "Indiana Pacers": 1610612754, "Philadelphia 76ers": 1610612755,
 "Phoenix Suns": 1610612756, "Portland Trail Blazers": 1610612757, "Sacramento Kings": 1610612758, "San Antonio Spurs": 1610612759,
 "Oklahoma City Thunder": 1610612760, "Toronto Raptors": 1610612761, "Utah Jazz": 1610612762, "Memphis Grizzlies": 1610612763,
 "Washington Wizards": 1610612764, "Detroit Pistons": 1610612765, "Charlotte Hornets": 1610612766}


def team_map():
    return {k.upper().replace(" ", "_") + "_NBA": v for k, v in TEAMS.items()}


def group(st, st_rec):
    d = st - st_rec
    return "promovido" if d >= THR else ("rebaixado" if d <= -THR else ("titular_estavel" if st == 1 else "reserva_estavel"))


def lineup_rows(dd, B, rec):
    """Uma linha por jogador da base × coleta de escalação anterior ao início (game_status = 1)."""
    tgt = dd.name
    rows, names = [], {}
    for f in sorted(glob.glob(str(dd / f"BDH_{tgt}_*_ESCALACAO_*.json"))):
        mode, stamp = Path(f).name.split("_")[2], Path(f).stem.rsplit("_", 1)[-1]
        esc = DSP.times_escalacao(json.loads(Path(f).read_text(encoding="utf-8")))
        for tid, t in esc.items():
            names.update(t["nomes"])
            if str(t.get("game_status")) != "1" or not t["status"] or not t["titulares"]:
                continue
            for r in B[B.team_id == tid].itertuples(index=False):
                pid = int(r.player_id)
                st = 1.0 if pid in t["titulares"] else 0.0
                sr = rec.get(pid)
                rows.append(dict(data=tgt, game_id=r.game_id, team_id=tid, player_id=pid, horario=mode, coleta_escalacao_utc=ts(stamp),
                                 escalacao_arquivo=Path(f).name, status=t["status"], escalacao_ts_nba=t["ts"], inativo=pid in t["inativos"],
                                 st=st, st_rec=sr, st_rec_conhecido=sr is not None))
    return pd.DataFrame(rows), names


def odds_files(dd):
    """Coletas de odds do dia: (início da requisição, caminho, meta). Na coleta do T-15 os horários vêm do bloco `ordem`."""
    out = []
    for pat in ODDS_PAT:
        for f in glob.glob(str(dd / pat)):
            f = Path(f)
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except Exception:   # noqa: BLE001
                continue
            o = d.get("ordem") or {}
            req = pd.to_datetime(o.get("requisicao_iniciada_utc") or d.get("fetched_at_utc"), utc=True, errors="coerce")
            if pd.isna(req):
                continue
            upd = {}
            for ev in d.get("data") or []:
                pl = ev.get("players") or {}
                for od in (ev.get("odds") or {}).values():
                    if od.get("betTypeID") != "ou" or od.get("periodID") != "game" or od.get("statID") not in BA.STAT or od.get("statEntityID") not in pl:
                        continue
                    q = pl[od["statEntityID"]]
                    nm = q.get("name") or f"{q.get('firstName', '')} {q.get('lastName', '')}".strip()
                    ts_ = [b.get("lastUpdatedAt") for b in (od.get("byBookmaker") or {}).values() if b.get("lastUpdatedAt")]
                    if ts_:
                        k = (name_key(nm), BA.STAT[od["statID"]])
                        upd[k] = max([upd[k]] + ts_) if k in upd else max(ts_)
            out.append((req, f, dict(requisicao=req, resposta=pd.to_datetime(o.get("resposta_recebida_utc"), utc=True, errors="coerce") if o else pd.NaT,
                                     projecoes_arquivo=o.get("projecoes_arquivo"), run_id=o.get("run_id"), jogos=set((o.get("jogos") or {}).keys()),
                                     pos_escalacao="ODDSE1" in f.name, fonte=upd)))
    return sorted(out, key=lambda x: x[0])


def pick_market(files, cache, t_lineup, t_proj, match, sombra_arquivo=None):
    """Mercado do jogador para um horário do livro. Só é temporalmente válido com: projeção gravada antes (registro verificável),
    requisição de odds posterior à escalação e à projeção e, na coleta do T-15, o mesmo arquivo de projeções da execução.
    Sem isso, devolve a última coleta anterior com o jogador, marcada como inválida (o caso fica no livro)."""
    has_proj = t_proj is not None and pd.notna(t_proj)
    need = max(t for t in (t_lineup, t_proj) if t is not None and pd.notna(t))
    for t, f, meta in files:
        if t >= need:
            q = match(cache(f))
            if not len(q):
                continue
            if not has_proj:
                return q, meta, False, "sem registro prévio da projeção"
            if meta["pos_escalacao"] and meta["projecoes_arquivo"] != sombra_arquivo:
                return q, meta, False, "coleta de odds de outra execução (projeções não correspondem)"
            return q, meta, True, ""
    for t, f, meta in reversed(files):
        if t < need:
            q = match(cache(f))
            if len(q):
                return q, meta, False, "odd anterior à escalação ou às projeções"
    return [], None, False, "sem mercado para o jogador" if files else "sem coleta de odds"


def context(dd, B, rec, box, S):
    """Contexto esportivo por time e jogador, só com dados anteriores ao jogo: adversário, horário, quem saiu/entrou, histórico na função."""
    tgt = dd.name
    info = {}
    for f in sorted(glob.glob(str(dd / f"BDH_{tgt}_*_ESCALACAO_*.json"))):
        raw = json.loads(Path(f).read_text(encoding="utf-8"))
        for g in ((raw.get("dados") or {}).get("games") or []):
            h, a = g.get("homeTeam") or {}, g.get("awayTeam") or {}
            for me, op, casa in ((h, a, True), (a, h, False)):
                if me.get("teamId"):
                    info[int(me["teamId"])] = dict(adversario=op.get("teamAbbreviation"), time=me.get("teamAbbreviation"), casa=casa, hora_et=g.get("gameStatusText"))
    b = box[(box.minutes_numeric > 0) & (pd.to_datetime(box.game_date) < pd.Timestamp(tgt)) & (box.season_label == box.season_label.max())].copy()
    b["game_date"] = pd.to_datetime(b.game_date).dt.normalize()
    b = b.merge(S, on=["game_date", "team_id", "player_id"], how="left")
    b["stt"] = b.starter.map({True: 1.0, False: 0.0, "True": 1.0, "False": 0.0})
    hist = {}
    for (pid, stt), g in b.dropna(subset=["stt"]).groupby(["player_id", "stt"]):
        hist.setdefault(int(pid), {})["titular" if stt == 1 else "reserva"] = dict(jogos=int(len(g)), min=float(g.minutes_numeric.mean()),
                                                                                  pts=float(g.pts.mean()), reb=float(g.reb.mean()), ast=float(g.ast.mean()))
    return info, hist


def who_changed(rowset, names):
    """Para uma coleta de escalação de um time: titulares habituais fora do quinteto (e por quê) e quem entrou no lugar."""
    out = [f"{names.get(int(r.player_id), r.player_id)} ({'inativo' if r.inativo else 'no banco'})" for r in rowset.itertuples()
           if r.st == 0 and pd.notna(r.st_rec) and r.st_rec >= 0.6]
    inn = [str(names.get(int(r.player_id), r.player_id)) for r in rowset.itertuples() if r.st == 1 and pd.notna(r.st_rec) and r.st_rec <= 0.4]
    return out, inn


def names_from_cache(C, box):
    """player_id -> nome, pelos titulares/reservas da ESPN casados ao caixa da NBA (mesma chave da sombra). Só para exibição."""
    if C.empty:
        return {}
    C = C.dropna(subset=["team_id"]).copy()
    C["date"] = pd.to_datetime(C.date).dt.normalize(); C["team_id"] = C.team_id.astype("int64")
    Bx = box[box.minutes_numeric > 0][["game_date", "team_id", "player_id"] + ES.VEC].copy()
    Bx["date"] = pd.to_datetime(Bx.game_date).dt.normalize()
    for c in ES.VEC:
        Bx[c], C[c] = Bx[c].astype(int), C[c].astype(int)
    key = ["date", "team_id"] + ES.VEC
    J = C[C.groupby(key).athlete.transform("size") == 1].merge(Bx[Bx.groupby(key).player_id.transform("size") == 1][key + ["player_id"]], on=key)
    return {int(k): v for k, v in J.groupby("player_id").name.agg(lambda x: x.value_counts().index[0]).items()}


def game_starts(dd, records, rec_dir=None):
    """game_id -> início do jogo (UTC), pelos registros da operação: sombra E1, projeções da execução e ledger."""
    tgt, out = dd.name, {}
    srcs = sorted(glob.glob(str(dd / f"BDH_{tgt}_*_SOMBRAE1_*.csv")))
    srcs += [str(Path(rec_dir) / "shadow_projections.csv")] if rec_dir else []
    srcs += [str(Path(records) / "ledger" / f"{tgt}.csv")]
    for f in srcs:
        if not Path(f).exists():
            continue
        try:
            d = pd.read_csv(f, dtype={"game_id": str}, usecols=lambda c: c in ("game_id", "start_utc"))
        except Exception:   # noqa: BLE001
            continue
        if "game_id" not in d or "start_utc" not in d:
            continue
        d["start_utc"] = pd.to_datetime(d.start_utc, utc=True, errors="coerce")
        for g, t in d.dropna().groupby("game_id").start_utc.min().items():
            out.setdefault(str(g), t)
    return out


def drop_after_start(Lr, starts):
    """Descarta coletas de escalação feitas no início do jogo ou depois; a coluna nova conta quantas saíram por jogador e horário.
    Jogo sem horário conhecido fica como estava (só o filtro game_status da fonte)."""
    if Lr.empty:
        return Lr
    st = Lr.game_id.astype(str).map(starts)
    pos = st.notna() & (pd.to_datetime(Lr.coleta_escalacao_utc, utc=True) >= pd.to_datetime(st, utc=True))
    n = Lr[pos].groupby(["player_id", "horario"]).size().rename("coletas_pos_inicio_descartadas").reset_index()
    out = Lr[~pos].merge(n, on=["player_id", "horario"], how="left")
    out["coletas_pos_inicio_descartadas"] = out.coletas_pos_inicio_descartadas.fillna(0).astype(int)
    return out


def build_day(dd, records, box, dist=None, rec_dir=None):
    tgt = dd.name
    bf = dd / f"BDH_{tgt}_E1BASE.csv"
    if not bf.exists():
        return None, None
    B = pd.read_csv(bf, dtype={"game_id": str})
    B["team_id"], B["player_id"] = B.team_id.astype("int64"), B.player_id.astype("int64")
    S, cov = ES.starters_by_pid(ES.load_cache(records, tgt), box)
    rec = ES.recent_start(box, S, tgt)
    Lr, names = lineup_rows(dd, B, rec)
    if Lr.empty:
        return None, None
    # última coleta de cada horário por jogador ANTES do início: o game_status da fonte pode atrasar, então vale o horário do jogo
    Lr = drop_after_start(Lr, game_starts(dd, records, rec_dir))
    if Lr.empty:
        return None, None
    Lr = Lr.sort_values("coleta_escalacao_utc").groupby(["player_id", "horario"]).tail(1)
    Lr["st_rec_f"] = Lr.st_rec.fillna(Lr.st)
    Lr["grupo_identificado"] = [group(a, b) for a, b in zip(Lr.st, Lr.st_rec_f)]
    Lr.loc[Lr.inativo, "grupo_identificado"] = "inativo"
    X = Lr.merge(B.drop(columns=["target_date"], errors="ignore"), on=["game_id", "team_id", "player_id"], how="left")
    X = ES.shadow(X.assign(st_rec=X.st_rec_f))
    # registro original da sombra (T-30/T-15): horário em que as projeções foram gravadas e conferência do recálculo
    sh = []
    for f in sorted(glob.glob(str(dd / f"BDH_{tgt}_*_SOMBRAE1_*.csv"))):
        s = pd.read_csv(f, dtype={"game_id": str})
        s["horario"] = Path(f).name.split("_")[2]; s["sombra_arquivo"] = Path(f).name
        sh.append(s)
    if sh:
        s = pd.concat(sh, ignore_index=True)
        s["generated_utc"] = pd.to_datetime(s.generated_utc, utc=True)
        s = s[s.pregame.astype(str) == "True"].sort_values("generated_utc").groupby(["player_id", "horario"]).tail(1)
        keep = ["player_id", "horario", "generated_utc", "sombra_arquivo", "e1_min", "start_utc", "escalacao"] + [c for c in s.columns if c.startswith("op_")]
        X = X.merge(s[keep].rename(columns={"generated_utc": "projecoes_gravadas_utc", "e1_min": "e1_min_sombra", "escalacao": "sombra_escalacao"}),
                    on=["player_id", "horario"], how="left")
        # a projeção só vale como registro prévio se foi feita com a MESMA escalação da linha do livro
        same = X.sombra_escalacao == X.escalacao_arquivo
        X.loc[~same, ["projecoes_gravadas_utc", "sombra_arquivo"]] = [pd.NaT, None]
        X["dif_recalculo_min"] = (X.e1_min - X.e1_min_sombra).abs()
    else:
        X["projecoes_gravadas_utc"] = pd.NaT; X["sombra_arquivo"] = None; X["start_utc"] = None; X["sombra_escalacao"] = None
    for k, v in names_from_cache(ES.load_cache(records, tgt), box).items():      # nomes da ESPN casados pelo vetor de estatísticas
        names.setdefault(k, v)
    try:      # quem não está no quinteto publicado não vem com nome na escalação: cadastro estático da NBA como apoio
        from nba_api.stats.static import players as _pl
        for x in _pl.get_players():
            names.setdefault(int(x["id"]), x["full_name"])
    except Exception:   # noqa: BLE001
        pass
    X["nome"] = X.player_id.map(lambda i: names.get(int(i), str(i)))
    X["key"] = X.nome.map(name_key)
    info, hist = context(dd, B, rec, box, S)
    X["adversario"] = X.team_id.map(lambda t: (info.get(int(t)) or {}).get("adversario"))
    X["time"] = X.team_id.map(lambda t: (info.get(int(t)) or {}).get("time"))
    X["casa"] = X.team_id.map(lambda t: (info.get(int(t)) or {}).get("casa"))
    X["hora_et"] = X.team_id.map(lambda t: (info.get(int(t)) or {}).get("hora_et"))
    chg = {}
    for (tid, arq), g in Lr.groupby(["team_id", "escalacao_arquivo"]):
        chg[(tid, arq)] = who_changed(g, names)
    X["fora_do_quinteto"] = ["; ".join(chg.get((t, a), ([], []))[0]) for t, a in zip(X.team_id, X.escalacao_arquivo)]
    X["entraram_no_quinteto"] = ["; ".join(chg.get((t, a), ([], []))[1]) for t, a in zip(X.team_id, X.escalacao_arquivo)]
    for role in ("titular", "reserva"):
        for k in ("jogos", "min", "pts"):
            X[f"hist_{role}_{k}"] = X.player_id.map(lambda i, role=role, k=k: (hist.get(int(i), {}).get(role) or {}).get(k))
    # faixa de previsão disponível antes do jogo: a do V7.1 gravada pela operação na execução (quando o painel roda dentro dela)
    pf = Path(rec_dir) / "shadow_projections.csv" if rec_dir else None
    if pf is not None and pf.exists():
        P = pd.read_csv(pf, dtype={"game_id": str}).drop_duplicates("player_id", keep="last")
        cols = ["player_id"] + [c for s_ in M for c in (f"p10_{s_}", f"p90_{s_}") if c in P] + (["start_utc"] if "start_utc" in P else [])
        X = X.drop(columns=["start_utc"], errors="ignore").merge(P[cols], on="player_id", how="left")
    # realizado: titular (ESPN) e produção (ledger da operação)
    rf = Path(records) / "ops" / "e1_tit" / f"{tgt}.csv"
    if rf.exists():
        R = pd.read_csv(rf); R["key"] = R.name.map(name_key)
        R = R.drop_duplicates(["team_id", "key"])
        X = X.merge(R[["team_id", "key", "starter"]].rename(columns={"starter": "titular_real"}), on=["team_id", "key"], how="left")
    else:
        X["titular_real"] = None
    lf = Path(records) / "ledger" / f"{tgt}.csv"
    if lf.exists():
        Lg = pd.read_csv(lf, dtype={"game_id": str}).sort_values("generated_at_utc").drop_duplicates("player_id", keep="last")
        cols = ["player_id", "real_min"] + [f"real_{s}" for s in M] + [f"dec_mean_{s}" for s in M] + [f"p10_{s}" for s in M] + [f"p90_{s}" for s in M] + ["start_utc"]
        X = X.drop(columns=["start_utc"] + [c for c in X if c[:4] in ("p10_", "p90_")], errors="ignore").merge(Lg[[c for c in cols if c in Lg]], on="player_id", how="left")
        X["fechado"] = True
    else:
        X["fechado"] = False
    # só entra no livro quem foi identificado (ou realizado) como promovido ou rebaixado em algum horário
    flag = X.groupby("player_id").grupo_identificado.transform(lambda g: g.isin(["promovido", "rebaixado"]).any())
    if "titular_real" in X and X.titular_real.notna().any():
        stt = X.titular_real.map({True: 1.0, False: 0.0, "True": 1.0, "False": 0.0})
        X["grupo_realizado"] = [group(a, b) if pd.notna(a) else None for a, b in zip(stt, X.st_rec_f)]
        flag = flag | X.grupo_realizado.isin(["promovido", "rebaixado"])
        X["erro_de_confirmacao"] = [bool(pd.notna(a) and a != b) for a, b in zip(stt, X.st)]
    Bk = X[flag].copy()
    # mercado
    files = odds_files(dd)
    TM = team_map(); memo = {}
    def cache(f):
        if f not in memo:
            mk = BA.load_market(dd, files=[f])
            mk["team_id_sgo"] = mk.team_sgo.map(lambda x: TM.get(TEAM_FIX.get(x, x)))
            memo[f] = mk
        return memo[f]
    mrows = []
    for r in Bk.itertuples(index=False):
        tp = getattr(r, "projecoes_gravadas_utc", None)
        base = dict(data=tgt, game_id=r.game_id, team_id=r.team_id, player_id=r.player_id, nome=r.nome, horario=r.horario,
                    grupo_identificado=r.grupo_identificado, status=r.status, coleta_escalacao_utc=r.coleta_escalacao_utc,
                    escalacao_arquivo=r.escalacao_arquivo, projecoes_gravadas_utc=tp, projecoes_arquivo=getattr(r, "sombra_arquivo", None))
        q, meta, valid, why = pick_market(files, cache, r.coleta_escalacao_utc, tp,
                                          lambda mk, r=r: mk[(mk.key == r.key) & (mk.team_id_sgo.isna() | (mk.team_id_sgo == r.team_id))],
                                          sombra_arquivo=getattr(r, "sombra_arquivo", None))
        if not len(q):
            mrows.append(dict(base, metric=None, temporal_valido=False, motivo=why))
            continue
        for m in q.itertuples(index=False):
            if pd.isna(m.line) or pd.isna(m.odd_over) or pd.isna(m.odd_under):
                continue
            resp = meta["resposta"] if pd.notna(meta["resposta"]) else m.fetched
            ok = valid and (resp < m.start) and r.status == "Confirmed"
            motivo = "" if ok else (why or ("escalação ainda não confirmada" if r.status != "Confirmed" else "resposta das odds depois do início"))
            row = dict(base, metric=m.metric, linha=float(m.line), odd_over=float(m.odd_over), odd_under=float(m.odd_under),
                       odds_requisicao_utc=meta["requisicao"], odds_resposta_utc=meta["resposta"], odds_fonte_atualizada_utc=meta["fonte"].get((r.key, m.metric)),
                       odds_coletadas_utc=m.fetched, odds_arquivo=m.raw_file, odds_run_id=meta["run_id"], inicio_utc=m.start,
                       temporal_valido=bool(ok), motivo=motivo, p_casa=BA.no_vig(m.odd_over, m.odd_under),
                       v71=float(getattr(r, "base_" + m.metric)), e1=float(getattr(r, "e1_" + m.metric)))
            if dist is not None:
                ln = np.array([float(m.line)])
                row["p_v71"] = float(dist["V3"][m.metric].prob_over(np.array([row["v71"]]), ln)[0])
                row["p_e1"] = float(dist["TIT"][m.metric].prob_over(np.array([row["e1"]]), ln)[0])
            real = getattr(r, "real_" + m.metric, np.nan)
            row["real"] = real; row["devolucao"] = bool(pd.notna(real) and real == m.line)
            mrows.append(row)
    return Bk, pd.DataFrame(mrows)


# ------------------------------------------------------------------ distribuições congeladas (mesmo ajuste do retrospectivo)
def frozen_dist(z):
    sys.path.insert(0, str(HERE.parent / "e1c")); sys.path.insert(0, str(HERE.parent / "e1b"))
    import e1c as C
    import e1b as Bm
    from challengers import model as md
    _, _, E = C.build(z)
    dev, ajd, val, exp_, v_all = C.masks(E)
    fitm, cfit, ctgt = dev | v_all, dev, v_all
    cols = ["v3_min", "big_dst", "sm_dst", "dst"]
    m = md.fit_lin(E[cols].to_numpy(float)[dev], E.minutes_numeric.to_numpy(float)[dev])
    mins = {"V3": E.v3_min.to_numpy(float), "TIT": np.clip(md.pred_lin(m, E[cols].to_numpy(float)), 0, 48)}
    return {k: {s: Bm.dist(E, s, mins[k], mins[k], fitm, cfit, ctgt)["obj"][1] for s in M} for k in mins}


# ------------------------------------------------------------------ painel
def n(x, d=1):
    return "—" if x is None or pd.isna(x) else f"{float(x):.{d}f}".replace(".", ",").replace("-", "−")


def hm(t):
    return "—" if t is None or pd.isna(t) else pd.Timestamp(t).tz_convert("America/Sao_Paulo").strftime("%Hh%M")


CSS = """:root{color-scheme:light dark;--bg:light-dark(#fff,#07130d);--ink:light-dark(#0b0b10,#e9f3ee);--mu:light-dark(#5b6270,#9fb3a8);--line:light-dark(#e3e6ea,#1f3328);--card:light-dark(#f7f8fa,#0c1c14);--g:#00a862;--r:light-dark(#c2410c,#fb923c);--y:light-dark(#a16207,#facc15)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Inter,system-ui,sans-serif;overflow-x:clip}
.wrap{max-width:1180px;margin:0 auto;padding:18px 16px 40px}h1{font:700 clamp(24px,3.4vw,36px)/1.1 "Space Grotesk",Inter,sans-serif;margin:.2em 0 .3em;text-wrap:balance}h2{font:700 20px "Space Grotesk",Inter,sans-serif;margin:26px 0 8px}h3{font:700 18px "Space Grotesk",Inter,sans-serif;margin:0 0 2px}
.mu{color:var(--mu);font-size:13px}.warn{background:color-mix(in srgb,var(--y) 14%,transparent);border-radius:12px;padding:12px 16px;margin:12px 0}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:14px 0}@media(max-width:800px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
.kpi{border:1px solid var(--line);border-radius:12px;padding:12px}.kpi b{display:block;font:700 24px "Space Grotesk",Inter,sans-serif}.kpi span{font-size:13px;color:var(--mu)}
.grid{display:grid;grid-template-columns:minmax(0,1fr);gap:14px}
.card{border:1px solid var(--line);border-radius:14px;padding:14px 16px;background:var(--card)}
.tag{display:inline-block;font-size:11.5px;font-weight:600;padding:2px 9px;border-radius:99px;background:color-mix(in srgb,var(--y) 22%,transparent);margin:0 4px 4px 0}.tag.x{background:color-mix(in srgb,var(--mu) 16%,transparent)}.tag.b{background:color-mix(in srgb,var(--r) 22%,transparent)}
.tl{display:flex;flex-wrap:wrap;gap:4px;margin:8px 0}.tl span{font-size:11.5px;padding:3px 7px;border-radius:6px;background:color-mix(in srgb,var(--g) 16%,transparent);white-space:nowrap}.tl span.o{background:color-mix(in srgb,var(--mu) 16%,transparent)}.tl span.c{outline:1.5px solid var(--ink)}
table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}th{color:var(--mu);font-weight:600;font-size:12px}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.scroll{overflow-x:auto}"""
MET = dict(pts="Pontos", reb="Rebotes", ast="Assistências", fg3m="Cestas de 3")
GL = dict(promovido="Promovido a titular", rebaixado="Rebaixado ao banco", titular_estavel="Titular estável", reserva_estavel="Reserva estável", inativo="Inativo")


def br_time(r):
    """Horário do jogo em Brasília: pelo início gravado; sem ele, o texto da NBA (ET)."""
    t = pd.to_datetime(r.get("start_utc"), utc=True, errors="coerce") if "start_utc" in r else pd.NaT
    if pd.notna(t):
        return t.tz_convert("America/Sao_Paulo").strftime("%Hh%M")
    try:      # texto da NBA, "7:30 pm ET" -> Brasília, na data da rodada
        txt = str(r.get("hora_et") or "")
        t = pd.Timestamp(f"{r['data']} {txt.replace(' ET', '')}", tz="America/New_York")
        return t.tz_convert("America/Sao_Paulo").strftime("%Hh%M")
    except Exception:   # noqa: BLE001
        return str(r.get("hora_et") or "")


def card(g, mk, teams):
    g = g.assign(o=g.horario.map(ORDER.index)).sort_values("o")
    last = g.iloc[-1]
    grp = last.grupo_identificado
    tags = f"<span class='tag'>EXPERIMENTAL · não é seleção</span><span class='tag x'>{GL.get(grp, grp)}</span>"
    risks = []
    if last.status != "Confirmed":
        risks.append("escalação ainda esperada, não confirmada")
    if g.grupo_identificado.nunique() > 1:
        risks.append("a função mudou entre os horários")
    if not bool(last.st_rec_conhecido):
        risks.append("sem histórico de titularidade na temporada")
    if last.get("erro_de_confirmacao") is True:
        risks.append("erro de confirmação: o quinteto real foi outro"); tags += "<span class='tag b'>Erro de confirmação</span>"
    tl = "".join(f"<span class='{'' if r.st == 1 else 'o'}{' c' if r.status == 'Confirmed' else ''}'>{LAB[r.horario]} {hm(r.coleta_escalacao_utc)} · "
                 f"{'inativo' if r.inativo else ('titular' if r.st == 1 else 'banco')} ({'confirmado' if r.status == 'Confirmed' else 'esperado'})</span>" for r in g.itertuples())
    q = mk[(mk.player_id == last.player_id) & (mk.horario == last.horario) & mk.metric.notna()] if len(mk) else mk
    closed = bool(last.fechado) and pd.notna(last.get("real_min"))
    rows = (f"<tr><td>Minutos</td><td class=n>{n(last.v3_min)}</td><td class=n>{n(last.e1_min)}</td><td class=n>{n(last.e1_min - last.v3_min)}</td>"
            f"<td class=n>—</td><td class=n>—</td><td class=n>—</td><td class=n>{n(last.real_min) if closed else '—'}</td></tr>")
    for s in M:
        m = q[q.metric == s]
        rng = f"{n(last.get('p10_' + s), 0)} a {n(last.get('p90_' + s), 0)}" if pd.notna(last.get("p10_" + s, np.nan)) else "—"
        if len(m):
            m = m.iloc[0]
            lin = f"{n(m.linha)} · {n(m.odd_over, 2)} / {n(m.odd_under, 2)}<br><span class='mu'>{hm(m.odds_requisicao_utc)}{' · válida' if m.temporal_valido else ' · fora da ordem'}</span>"
            pr = f"{n(100 * m.p_casa, 0)}% · {n(100 * m.p_v71, 0)}% · {n(100 * m.p_e1, 0)}%" if "p_e1" in m and pd.notna(m.get("p_e1", np.nan)) else f"{n(100 * m.p_casa, 0)}% · — · —"
        else:
            lin, pr = "sem linha", "—"
        rows += (f"<tr><td>{MET[s]}</td><td class=n>{n(last['base_' + s])}</td><td class=n>{n(last['e1_' + s])}</td><td class=n>{n(last['e1_' + s] - last['base_' + s])}</td>"
                 f"<td class=n>{rng}</td><td class=n>{lin}</td><td class=n>{pr}</td><td class=n>{n(last.get('real_' + s), 0) if closed else '—'}</td></tr>")
    if not len(q):
        risks.append("sem linha de mercado")
    elif not q.temporal_valido.any():
        risks.append("odd fora da ordem temporal (" + "; ".join(sorted(set(q.motivo.astype(str)))) + "); não entra na comparação com a casa")
    opp = ""
    if pd.notna(last.get("adversario", np.nan)) and last.get("adversario"):
        opp = f" {'×' if last.casa else 'em'} {H.escape(str(last.adversario))} · {H.escape(br_time(last))}"
    ctx = []
    if grp == "promovido" and last.get("fora_do_quinteto"):
        ctx.append("Fora do quinteto habitual: " + H.escape(str(last.fora_do_quinteto)))
    if grp in ("rebaixado", "inativo") and last.get("entraram_no_quinteto"):
        ctx.append("Entrou no quinteto: " + H.escape(str(last.entraram_no_quinteto)))
    hs = []
    for role, lab in (("titular", "como titular"), ("reserva", "como reserva")):
        j = last.get(f"hist_{role}_jogos")
        if pd.notna(j) and j:
            hs.append(f"{lab}, {int(j)} jogos: {n(last[f'hist_{role}_min'])} min e {n(last[f'hist_{role}_pts'])} pts")
    ctx.append("Na temporada, " + ("; ".join(hs) if hs else "sem histórico com titularidade conhecida"))
    ctx_html = "".join(f"<div class='mu'>{x}.</div>" for x in ctx)
    return (f"<div class='card'>{tags}<h3>{H.escape(str(last.nome))}</h3><div class='mu'>{H.escape(teams.get(int(last.team_id), str(last.team_id)))}{opp} · titular em "
            f"{n(100 * last.st_rec_f, 0)}% dos últimos jogos</div>{ctx_html}<div class='tl'>{tl}</div><div class='scroll'><table><tr><th></th><th class=n>V7.1</th><th class=n>E1</th>"
            f"<th class=n>Diferença</th><th class=n>Faixa 10–90% (V7.1)</th><th class=n>Linha · over / under</th><th class=n>Over: casa · V7.1 · E1</th><th class=n>Resultado</th></tr>{rows}</table></div>"
            f"<p class='mu'><b>Riscos e invalidações:</b> {H.escape('; '.join(risks)) if risks else 'nenhum registrado'}.</p></div>")


def panel(Bk, Mk, cnt, out, name="painel.html"):
    teams = {v: k for k, v in TEAMS.items()}
    days = sorted(Bk.data.unique(), reverse=True)[:3] if len(Bk) else []
    body = ""
    for d in days:
        g = Bk[Bk.data == d]; mk = Mk[Mk.data == d] if len(Mk) else Mk
        cards = "".join(card(x, mk, teams) for _, x in sorted(g.groupby("player_id"), key=lambda kv: -abs(kv[1].e1_min.iloc[-1] - kv[1].v3_min.iloc[-1])))
        body += f"<h2>Rodada de {pd.Timestamp(d).strftime('%d/%m')}{' · encerrada' if g.fechado.all() else ' · antes dos resultados'}</h2><div class='grid'>{cards}</div>"
    r = cnt["regua"]; P = cnt["promovidos_no_t15"]
    html = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BDH · Painel experimental de promovidos</title><link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;700&display=swap" rel="stylesheet"><style>{CSS}</style></head><body><div class="wrap">
<div class="mu">BDH · painel experimental · separado da operação · atualizado em {pd.Timestamp(cnt['gerado_utc']).tz_convert('America/Sao_Paulo').strftime('%d/%m %Hh%M')} (Brasília)</div>
<h1>Promovidos a titular: casos identificados antes do jogo</h1>
<div class="warn"><b>Experimental.</b> Nenhum cartão é aposta nem seleção validada. O E1 não está no motor. Os resultados agregados só serão lidos com 300 promovidos, 210 com linha válida e 30 rodadas.</div>
<div class="kpis"><div class="kpi"><b>{P['identificados']}</b><span>promovidos identificados no T-15 · {P['confirmados']} com escalação confirmada</span></div>
<div class="kpi"><b>{r['promovidos_que_jogaram']} / 300</b><span>que jogaram · {P['ausentes']} ausentes · {P['erro_de_confirmacao']} erros de confirmação · {P['aguardando_resultado']} aguardando</span></div>
<div class="kpi"><b>{r['promovidos_com_linha_valida']} / 210</b><span>com mercado válido no tempo · {P['com_mercado']} com mercado</span></div>
<div class="kpi"><b>{r['rodadas']} / 30</b><span>rodadas encerradas · rebaixados (controle): {cnt['rebaixados_no_t15']['identificados']}</span></div></div>
{body or "<p>Nenhuma rodada com escalação e base gravadas ainda.</p>"}
<p class="mu">Cada cartão mostra o último horário gravado antes do jogo. Contorno = escalação confirmada. V7.1 e E1 saem do modelo congelado da sombra; a faixa de 10% a 90% é a do V7.1 registrado pela operação (o E1 ainda não tem faixa própria). As chances do V7.1 e do E1 na linha entram na atualização da manhã seguinte. Horários em Brasília.</p>
</div></body></html>"""
    (out / name).write_text(html, encoding="utf-8")


def counts(Bk, Mk):
    """Só contagens e integridade. Nenhuma eficácia agregada (a régua só permite na leitura prevista)."""
    c = dict(gerado_utc=pd.Timestamp.now(tz="UTC").isoformat(), rodadas_no_livro=int(Bk.data.nunique()) if len(Bk) else 0)
    main = Bk[Bk.horario == MAIN] if len(Bk) else Bk
    mk = Mk[(Mk.horario == MAIN) & Mk.metric.notna()] if len(Mk) and "metric" in Mk else pd.DataFrame(columns=["data", "player_id", "temporal_valido"])
    with_line = set(zip(mk.data, mk.player_id)); valid = set(zip(mk[mk.temporal_valido == True].data, mk[mk.temporal_valido == True].player_id))  # noqa: E712
    def bloco(g):
        if not len(g):
            return dict(identificados=0, confirmados=0, jogaram=0, ausentes=0, erro_de_confirmacao=0, aguardando_resultado=0, com_mercado=0, com_mercado_valido=0)
        conf = g[g.status == "Confirmed"]
        real = conf.real_min if "real_min" in conf else pd.Series(np.nan, index=conf.index)
        played = conf[real.fillna(0) > 0]
        err = conf.erro_de_confirmacao.fillna(False).astype(bool) if "erro_de_confirmacao" in conf else pd.Series(False, index=conf.index)
        ks = list(zip(played.data, played.player_id))
        return dict(identificados=int(len(g)), confirmados=int(len(conf)), jogaram=int(len(played)),
                    ausentes=int((conf.fechado & ~(real.fillna(0) > 0)).sum()), erro_de_confirmacao=int(err.sum()),
                    aguardando_resultado=int((~conf.fechado).sum()), com_mercado=int(sum(k in with_line for k in ks)),
                    com_mercado_valido=int(sum(k in valid for k in ks)))
    for g in ("promovido", "rebaixado"):
        c[g + "s_no_t15"] = bloco(main[main.grupo_identificado == g] if len(main) else main)
    p = c["promovidos_no_t15"]
    pm = main[main.grupo_identificado == "promovido"] if len(main) else main
    jog = int((pm.real_min.fillna(0) > 0).sum()) if len(pm) and "real_min" in pm else 0      # unidade da régua: identificado no T-15 que jogou
    c["regua"] = dict(promovidos_identificados=p["identificados"], promovidos_que_jogaram=jog, promovidos_com_linha_valida=p["com_mercado_valido"],
                      rodadas=int(main[main.fechado].data.nunique()) if len(main) else 0)
    c["por_horario"] = {h: {g: int(((Bk.horario == h) & (Bk.grupo_identificado == g)).sum()) for g in ("promovido", "rebaixado", "inativo")}
                        | {"confirmados": int(((Bk.horario == h) & (Bk.status == "Confirmed")).sum())} for h in ORDER} if len(Bk) else {}
    if len(Mk) and "temporal_valido" in Mk:
        c["mercados"] = dict(total=int(Mk.metric.notna().sum()), validos=int((Mk.temporal_valido == True).sum()),  # noqa: E712
                             invalidos_por_motivo=Mk[Mk.temporal_valido != True].motivo.value_counts().to_dict())  # noqa: E712
    if len(Bk) and "dif_recalculo_min" in Bk:
        if "coletas_pos_inicio_descartadas" in Bk:
            c["linhas_com_coleta_pos_inicio_descartada"] = int((Bk.coletas_pos_inicio_descartadas.fillna(0) > 0).sum())
        c["recalculo_x_sombra_max_dif_min"] = float(Bk.dif_recalculo_min.max()) if Bk.dif_recalculo_min.notna().any() else None
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True); ap.add_argument("--players", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--since", default="2026-12-06")
    ap.add_argument("--day", help="só esta rodada (painel dentro da execução da operação)")
    ap.add_argument("--rec-dir", help="registro da execução: faixa de previsão do V7.1 antes do jogo")
    ap.add_argument("--panel-name", default="painel.html")
    ap.add_argument("--teams"); ap.add_argument("--starters"); ap.add_argument("--recent"); ap.add_argument("--injury")
    ap.add_argument("--no-dist", action="store_true")
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    dist = None
    if not z.no_dist:
        try:
            dist = frozen_dist(z)
        except Exception as ex:   # noqa: BLE001 — sem distribuição, o livro sai sem as probabilidades do modelo
            print("AVISO: distribuições não ajustadas:", repr(ex)[:300], flush=True)
    box = pd.read_parquet(z.players)
    box["team_id"], box["player_id"] = box.team_id.astype("int64"), box.player_id.astype("int64")
    books, mks = [], []
    for dd in sorted(Path(z.records).joinpath("reports").glob("20*")):
        if dd.name < z.since or (z.day and dd.name != z.day):
            continue
        Bk, Mk = build_day(dd, z.records, box, dist, rec_dir=z.rec_dir if z.day else None)
        if Bk is not None and len(Bk):
            books.append(Bk); mks.append(Mk)
    Bk = pd.concat(books, ignore_index=True) if books else pd.DataFrame()
    Mk = pd.concat(mks, ignore_index=True) if mks else pd.DataFrame()
    cnt = counts(Bk, Mk)
    if not z.day:      # o livro acumulado só é gravado pela pesquisa; dentro da execução sai apenas o painel da rodada
        Bk.drop(columns=["key", "o"], errors="ignore").to_csv(out / "livro_promovidos.csv", index=False, float_format="%.4f")
        Mk.to_csv(out / "livro_mercado.csv", index=False, float_format="%.4f")
        json.dump(cnt, open(out / "contagem.json", "w"), indent=1, ensure_ascii=False, default=str)
    panel(Bk, Mk, cnt, out, z.panel_name)
    print(json.dumps(cnt, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
