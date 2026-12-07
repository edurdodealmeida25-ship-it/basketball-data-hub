"""BDH · Inteligência esportiva — livro prospectivo de teses (§20) e auditoria da interpretação (§21).

Livro: um arquivo por edição, records/intel/<data>/TESES_<MODO>_<stamp>.jsonl.gz, gravado uma vez (nunca sobrescreve).
Cada registro = jogador × métrica, com os dois lados (Over e Under) avaliados separadamente, inclusive inconclusivos,
alertas e casos sem mercado. thesis_id é estável na rodada (data-jogo-jogador-métrica); record_id é único por edição;
`revisa` aponta o record_id da edição anterior e `estado` diz se a leitura foi mantida, revisada ou é nova.
`kind` separa registro genuinamente prospectivo (gerado antes do início, com dados até a véspera) de análise reconstruída.

Auditoria (manhã seguinte): última versão pré-jogo de cada tese contra o box realizado. Classifica o mecanismo
(acerto pelo mecanismo previsto / por mecanismo diferente / erro apesar do mecanismo compatível / erro de interpretação /
inconclusivo) e os tipos de erro (exposição, volume, participação, eficiência, roteiro, disponibilidade, mercado).
Decomposição descritiva, não prova de causalidade. Qualidade da interpretação, da probabilidade e resultado econômico
ficam separados.
"""
from __future__ import annotations

import glob
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

import history as H
from history import METRICS, PAR, jf

ORDER = {"PRELIMINAR": 0, "T60": 1, "T30": 2, "T15": 3}


def thesis_id(date, gid, pid, m):
    return f"{date}|{gid}|{pid}|{m}"


def _rid(tid, mode, stamp):
    return hashlib.sha1(f"{tid}|{mode}|{stamp}".encode()).hexdigest()[:16]


def previous(book_dir, target, mode, stamp):
    """Último registro de cada thesis_id em edições ANTERIORES do mesmo dia."""
    out = {}
    for f in sorted(glob.glob(str(Path(book_dir) / target / "TESES_*.jsonl.gz")), key=lambda q: Path(q).name.split("_")[-1]):
        if Path(f).name.split("_")[-1].split(".")[0] >= stamp:
            continue
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for ln in fh:
                r = json.loads(ln)
                out[r["thesis_id"]] = r
    return out


def _side_rec(th, ms):
    return dict(level=th.get("level"), cls=th.get("cls"), f=th.get("f"), f10=th.get("f10"), f5=th.get("f5"), n=th.get("n"), ic90=[th.get("lo"), th.get("hi")],
                flags=th.get("flags"), market=None if not ms else {k: ms.get(k) for k in ("line", "f_hist", "push", "requirement", "p_house", "v71", "div_pp", "odd",
                                                                                                  "stale", "offered", "best", "scenarios")},
                integrated=th.get("integrated"), integrated_why=th.get("integrated_why"))


def records(doc, stamp, kind, prev):
    target, mode = doc["target_date"], doc["mode"]
    out = []
    for gm in doc["games"]:
        for pl in gm["players"]:
            for m in METRICS:
                x = pl.get("metrics", {}).get(m)
                tid = thesis_id(target, gm["id"], pl["pid"], m)
                base = dict(thesis_id=tid, record_id=_rid(tid, mode, stamp), kind=kind, protocol=doc["protocol"], params_hash=doc["params_hash"],
                            date=target, mode=mode, generated_utc=doc["generated_utc"], game_id=gm["id"], start_utc=gm["start_utc"], team_id=pl["tid"],
                            player_id=pl["pid"], player=pl["n"], metric=m, status=pl.get("status"), coverage=pl.get("coverage"), sources=doc["sources"])
                if not x:
                    base.update(sport_conclusion=f"Inconclusiva: {pl.get('coverage')}", sides=None)
                else:
                    mk = x.get("market") or {}
                    cv = x["curve"]
                    base.update(
                        n=cv["n"], habitual=x["identity"]["windows"]["temporada"],
                        levels=dict(over=cv["over_level"], under=cv["under_level"], context=cv["context_zone"], atypical=cv["atypical_from"]),
                        contexts_failing=[dict(row=r["title"], kind=r["kind"], cell=c["lab"], n=c["n"], lv=c["lv"]) for r in x["matrix"] for c in r["cells"]
                                          if c["n"] >= 5 and any(v.get("f") is not None and (v["f"] < 0.5) for v in c["lv"].values())][:12],
                        today=x.get("today"), refs=dict({k: v for k, v in x["refs"].items() if k != "v71_p_at"}, e1_min=pl.get("e1_min")),
                        sides={s: _side_rec(x["thesis"][s], (mk.get("sides") or {}).get(s)) for s in ("Over", "Under")},
                        market=None if not mk.get("available") else dict(capture_utc=mk.get("capture_utc"), capture_kind=mk.get("capture_kind"), file=mk.get("file"),
                                                                           line=mk.get("line"), over=mk.get("over"), under=mk.get("under"), nv_over=mk.get("nv_over"),
                                                                           books=[{k: b[k] for k in ("book", "line", "over", "under")} for b in mk.get("books", [])],
                                                                           first_capture_line=mk.get("first_capture_line"), stale=mk.get("stale")),
                        sport_conclusion=x["answers"].get("17"),
                        evidence_for=[f"{s} {x['thesis'][s]['level']}: {x['thesis'][s].get('f')} em {x['thesis'][s].get('n')} j" for s in ("Over", "Under")
                                      if x["thesis"][s].get("level") is not None],
                        evidence_against=[f["t"] for s in ("Over", "Under") for f in x["thesis"][s]["flags"]],
                        invalidation=invalidation(x, pl), confirmation=confirmation(x, pl),
                        ai=x.get("ai"))
                p = prev.get(tid)
                if p is None:
                    base.update(revisa=None, estado="nova")
                else:
                    same = (p.get("sides") or {}) and base.get("sides") and all(
                        (p["sides"][s]["level"], p["sides"][s]["cls"]) == (base["sides"][s]["level"], base["sides"][s]["cls"]) for s in ("Over", "Under"))
                    base.update(revisa=p["record_id"], estado="mantida" if same else "revisada")
                out.append(base)
    return out


def invalidation(x, pl):
    c = ["jogador fora ou minutos limitados (boletim/escalação)", "mudança de titularidade em relação ao padrão"]
    for s in ("Over", "Under"):
        for f in x["thesis"][s]["flags"]:
            if f["w"] in "CE":
                c.append(f"{s}: {f['t']}")
    if (x.get("market") or {}).get("available"):
        c.append("linha da casa sair do nível esportivo ou cotação desatualizada")
    return c[:8]


def confirmation(x, pl):
    """Condições observáveis antes do jogo que mantêm a leitura (automáticas, a partir dos números do dossiê)."""
    c = []
    mi = (x["identity"]["minutes"].get("temporada") or {}).get("med")
    if mi:
        c.append(f"minutos esperados perto da mediana habitual ({mi:.0f} min) e sem restrição no boletim")
    st = x["identity"].get("starter_rate")
    if st is not None:
        c.append("mantém a função de titular" if st >= 0.5 else "mantém a função de reserva com o mesmo papel")
    for s in ("Over", "Under"):
        t = x["thesis"][s]
        if t.get("level") is not None and t["cls"] in "AB":
            c.append(f"{s} {t['level']}: as condições da célula de hoje na matriz se repetem (nenhum sinal C/D novo)")
    return c[:6]


def write(book_dir, doc, stamp, kind):
    target, mode = doc["target_date"], doc["mode"]
    d = Path(book_dir) / target
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"TESES_{mode}_{stamp}.jsonl.gz"
    if f.exists():
        raise SystemExit(f"{f} já existe; nada foi sobrescrito")
    recs = records(doc, stamp, kind, previous(book_dir, target, mode, stamp))
    with gzip.open(f, "wt", encoding="utf-8") as fh:
        for r in recs:
            fh.write(json.dumps(H.clean(r), ensure_ascii=False, default=str, allow_nan=False) + "\n")
    return f, recs


def load_day(book_dir, day):
    rows = []
    for f in sorted(glob.glob(str(Path(book_dir) / day / "TESES_*.jsonl.gz"))):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            rows += [json.loads(ln) for ln in fh]
    return rows


# ------------------------------------------------------------------ auditoria
def last_pregame(rows):
    """Por thesis_id: versão da manhã e a última gerada antes do início (a que vale)."""
    by = {}
    for r in rows:
        if pd.Timestamp(r["generated_utc"]) >= pd.Timestamp(r["start_utc"]):
            continue
        k = r["thesis_id"]
        by.setdefault(k, []).append(r)
    out = {}
    for k, v in by.items():
        v = sorted(v, key=lambda r: (r["generated_utc"], ORDER.get(r["mode"], 9)))
        out[k] = dict(first=v[0], last=v[-1], n=len(v))
    return out


def realized(p, t, g, day):
    d = pd.Timestamp(day)
    b = p[p.game_date == d].copy()
    tt = t[t.game_date == d][["game_id", "team_id", "pts", "fga", "fg3a", "reb", "fgm"]].rename(columns=lambda c: c if c in ("game_id", "team_id") else "t_" + c)
    oo = t[t.game_date == d][["game_id", "team_id", "pts", "reb"]].rename(columns={"team_id": "opp_team_id", "pts": "o_pts", "reb": "o_reb"})
    gp = g[g.game_date == d][["game_id", "team_id", "poss"]].rename(columns={"poss": "g_poss"})
    b = b.merge(tt, on=["game_id", "team_id"], how="left").merge(oo, on=["game_id", "opp_team_id"], how="left").merge(gp, on=["game_id", "team_id"], how="left")
    b["margin"] = b.t_pts - b.o_pts
    return b.set_index("player_id")


def audit(book_dir, day, players, teams, starters=None, market_results=True):
    rows = load_day(book_dir, day)
    if not rows:
        return None
    p, t, g = H.load(players, teams)
    R = realized(p, t, g, day)
    if R.empty:
        return None
    P = last_pregame(rows)
    HB = {}
    out = []
    for k, v in P.items():
        r = v["last"]
        if not r.get("sides"):
            continue
        pid = int(r["player_id"])
        a = R.loc[pid] if pid in R.index else None
        if isinstance(a, pd.DataFrame):
            a = a.iloc[0]
        m = r["metric"]
        proj_min = (r.get("refs") or {}).get("v3_min")
        for s in ("Over", "Under"):
            sd = r["sides"][s]
            if sd.get("level") is None:
                continue
            L = sd["level"]
            row = dict(thesis_id=k, record_id=r["record_id"], kind=r["kind"], mode=r["mode"], date=day, game_id=r["game_id"], player_id=pid, player=r["player"],
                       metric=m, side=s, level=L, sport_cls=sd["cls"], integrated=sd.get("integrated"), editions=v["n"],
                       morning_cls=((v["first"].get("sides") or {}).get(s) or {}).get("cls"))
            if a is None or not np.isfinite(a.mins) or a.mins <= 0:
                row.update(played=False, mechanism="inconclusivo (evidência insuficiente: não jogou)",
                           errors=["antecipação (disponibilidade)"] if r.get("status") != "out" else [], real=None)
                out.append(row)
                continue
            val = float(a[m])
            hit = val > L if s == "Over" else val < L
            comp = components(HB, p, t, g, day, pid, a, m, proj_min)
            mech, etype, dev = classify_mechanism(comp, hit, s, sd["cls"], val, L, m)
            errs = etype
            mk = sd.get("market") or {}
            econ = None
            ln = mk.get("line")
            offered = ln is not None and ((s == "Over" and ln <= L) or (s == "Under" and ln >= L))
            if offered and mk.get("odd"):
                w = val > ln if s == "Over" else val < ln
                econ = 0.0 if val == ln else (mk["odd"] - 1 if w else -1.0)
            row.update(played=True, real=val, minutes=jf(a.mins, 1), proj_min=proj_min, hit=bool(hit), mechanism=mech, errors=errs,
                       components={k: dict(hab=v[0], real=v[1], st=v[2]) for k, v in comp.items()}, deviations=dev,
                       team_poss=jf(a.g_poss, 1), margin=jf(a.margin, 0),
                       market_offered=bool(offered), market_line=mk.get("line"), market_odd=mk.get("odd"), p_house=mk.get("p_house"), v71=mk.get("v71"), f_hist=sd.get("f"),
                       ret_unit=jf(econ, 3), market_hit=(None if mk.get("line") is None else (None if val == mk["line"] else bool(val > mk["line"] if s == "Over" else val < mk["line"]))))
            out.append(row)
    return pd.DataFrame(out)


# ------------------------------------------------------------------ mecanismo
TOL = dict(exposicao=0.15, oportunidade=0.10, participacao=0.20, eficiencia=0.15)
LAB = dict(exposicao="exposição (minutos)", oportunidade="oportunidade coletiva", participacao="volume/participação", eficiencia="eficiência",
           adversario="influência adversária", roteiro="roteiro")


def _parts(df, tm, m):
    """Componentes por jogo: oportunidade coletiva, participação (volume próprio / oportunidade) e eficiência."""
    if m == "pts":
        own = df.fga + 0.44 * df.fta
        return tm.poss if "poss" in tm else None, own / df.mins.clip(lower=1) * 36, (df.pts / (2 * own)).where(own >= 5)
    if m == "fg3m":
        return tm.poss if "poss" in tm else None, df.fg3a / df.mins.clip(lower=1) * 36, (df.fg3m / df.fg3a).where(df.fg3a >= 3)
    if m == "reb":
        opp = tm.t_reb + tm.o_reb
        return opp, df.reb / opp, None
    opp = tm.t_fgm - df.fgm
    return opp, df.ast / opp.clip(lower=1), None


def _team_frame(t, g, df):
    """df (linhas de jogador) + colunas da equipe no mesmo jogo, sem mudar o número de linhas."""
    k = ["game_id", "team_id"]
    T = t[k + ["reb", "fgm"]].rename(columns={"reb": "t_reb", "fgm": "t_fgm"}).drop_duplicates(k)
    O = t[["game_id", "opp_team_id", "reb"]].rename(columns={"opp_team_id": "team_id", "reb": "o_reb"}).drop_duplicates(k)
    G = g[k + ["poss"]].drop_duplicates(k)
    base = df.drop(columns=[c for c in ("t_reb", "t_fgm", "o_reb", "poss") if c in df], errors="ignore").reset_index(drop=True)
    return base.merge(T, on=k, how="left").merge(O, on=k, how="left").merge(G, on=k, how="left")


def components(HB, p, t, g, day, pid, a, m, proj_min):
    """Habitual (antes do dia, mesma temporada; < 5 jogos → últimos 25) × realizado, por componente do mecanismo."""
    key = (pid, m)
    if key not in HB:
        h = p[(p.player_id == pid) & (p.game_date < pd.Timestamp(day)) & (p.mins > 0)].sort_values("game_date")
        cur = h[h.season == h.season.iloc[-1]] if len(h) and "season" in h else h
        h = cur if len(cur) >= 5 else h.tail(25)
        tm = _team_frame(t, g, h)
        opp, part, eff = _parts(tm, tm, m)
        HB[key] = dict(n=len(h), mins=h.mins.mean() if len(h) else None, opp=None if opp is None else opp.mean(), part=part.mean() if len(h) else None,
                       eff=None if eff is None else eff.mean())
    hb = HB[key]
    tm = _team_frame(t, g, pd.DataFrame([a]))
    opp, part, eff = _parts(tm, tm, m)

    def st(h, r, tol, absolute=False):
        if h is None or r is None or not np.isfinite(h) or not np.isfinite(r) or hb["n"] < 5:
            return [jf(h, 3), jf(r, 3), "sem dado"]
        d = (r - h) if absolute else (r - h) / max(abs(h), 1e-9)
        return [jf(h, 3), jf(r, 3), "acima" if d > tol else "abaixo" if d < -tol else "normal"]
    ref = proj_min if proj_min else hb["mins"]
    C = dict(exposicao=st(ref, float(a.mins), TOL["exposicao"]),
             oportunidade=st(hb["opp"], None if opp is None else float(opp.iloc[0]), TOL["oportunidade"]),
             participacao=st(hb["part"], float(part.iloc[0]), TOL["participacao"]),
             eficiencia=["n/a", "n/a", "n/a"] if eff is None else st(hb["eff"], float(eff.iloc[0]) if pd.notna(eff.iloc[0]) else None, 0.08 if m == "pts" else 0.12, True),
             adversario=["—", "—", "sem dado"],   # não separável num único jogo: evidência insuficiente
             roteiro=["—", jf(a.margin, 0), "elástico" if abs(a.margin) >= PAR["contexts"]["blowout"] else "normal"])
    return C


REL = dict(pts=("exposicao", "participacao", "eficiencia"), fg3m=("exposicao", "participacao", "eficiencia"),
           reb=("oportunidade", "participacao"), ast=("oportunidade", "participacao"))


def _cf(val, C, comps, which):
    """Contrafactual aproximado: valor realizado com os componentes 'which' de volta ao habitual (produção ≈ produto dos componentes)."""
    f = 1.0
    for k in comps:
        h, r, s = C[k]
        if s in which and isinstance(h, (int, float)) and isinstance(r, (int, float)) and r > 0:
            f *= h / r
    return val * f


def classify_mechanism(C, hit, side, cls, val=None, L=None, m="pts"):
    """Nunca confirma o mecanismo só porque bateu. Acerto pelo mecanismo previsto = continuaria batendo com os componentes
    favoráveis de volta ao habitual. Erro atribuído a um componente = voltaria a bater se só ele estivesse no habitual."""
    fav, unf = ("acima", "abaixo") if side == "Over" else ("abaixo", "acima")
    comps = REL[m]
    beats = (lambda v: v > L) if side == "Over" else (lambda v: v < L)
    dev = [f"{LAB[k]} {C[k][2]}" for k in ("exposicao", "oportunidade", "participacao", "eficiencia") if C[k][2] in ("acima", "abaixo")] + \
          (["roteiro elástico"] if C["roteiro"][2] == "elástico" else [])
    if any(C[k][2] == "sem dado" for k in ("exposicao", "participacao")) or val is None:
        return "inconclusivo (evidência insuficiente)", ["evidência insuficiente"], dev
    if hit:
        if beats(_cf(val, C, comps, (fav,))):
            return "acerto pelo mecanismo previsto", [], dev
        return "acerto por mecanismo diferente", [], dev
    errs = []
    for k in comps:
        if C[k][2] == unf and beats(_cf(val, C, (k,), (unf,))):
            errs.append(k)
    if not errs:   # nenhum componente sozinho explica: todos os desvios desfavoráveis medidos entram como fatores associados
        errs = [k for k in comps if C[k][2] == unf]
    if not errs:
        return "erro apesar do mecanismo compatível", ["produção (variância dentro do habitual)"], dev
    T = dict(exposicao="reação (roteiro/minutos)" if C["roteiro"][2] == "elástico" else "antecipação (exposição)",
             oportunidade="antecipação (oportunidade coletiva)", participacao="interpretação (participação/função)", eficiencia="produção (eficiência)")
    E = [T[k] for k in errs]
    if errs == ["eficiencia"]:
        return "erro apesar do mecanismo compatível", E, dev
    if E[0].startswith("reação"):
        return "erro por reação ao roteiro", E, dev
    if cls in ("C", "D"):
        return "erro com risco sinalizado", E, dev
    return "erro de interpretação", E, dev


def summarize(A):
    if A is None or A.empty:
        return {}
    pl = A[A.played == True]   # noqa: E712
    S = {}
    for key, grp in (("geral", pl), *[(f"classe {c}", v) for c, v in pl.groupby("sport_cls")], *[(f"integrada: {c}", v) for c, v in pl.groupby("integrated", dropna=True)]):
        n, k = len(grp), int(grp.hit.sum()) if len(grp) else 0
        lo, hi = H.wilson(k, n)
        mk = grp[grp.ret_unit.notna()] if "ret_unit" in grp else grp.iloc[0:0]
        S[key] = dict(n=n, hits=k, rate=jf(k / n if n else None, 3), ic90=[lo, hi], f_hist=jf(grp.f_hist.mean(), 3),
                      market_n=int(len(mk)), ret=jf(mk.ret_unit.sum(), 2) if len(mk) else None, p_house=jf(mk.p_house.mean(), 3) if len(mk) else None)
    if "ia_esporte" in pl and pl.ia_esporte.any():
        g = pl[pl.ia_esporte == True]   # noqa: E712
        k = int(g.hit.sum())
        lo, hi = H.wilson(k, len(g))
        S["com interpretação da IA"] = dict(n=len(g), hits=k, rate=jf(k / len(g), 3), ic90=[lo, hi], f_hist=jf(g.f_hist.mean(), 3), market_n=0, ret=None, p_house=None)
    S["mecanismos"] = pl.mechanism.value_counts().to_dict()
    S["erros"] = pd.Series([e for es in pl.errors for e in es]).value_counts().to_dict() if len(pl) else {}
    S["nao_jogou"] = int((A.played == False).sum())   # noqa: E712
    return S
