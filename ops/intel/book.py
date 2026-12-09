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
from history import ALL, COMBOS, METRICS, PAR, jf

ORDER = {"PRELIMINAR": 0, "T60": 1, "T30": 2, "T15": 3}


def thesis_id(date, gid, pid, m):
    return f"{date}|{gid}|{pid}|{m}"


def _rid(tid, mode, stamp):
    return hashlib.sha1(f"{tid}|{mode}|{stamp}".encode()).hexdigest()[:16]


def _kind(x):
    """Tipo do registro; INTEL-1.0 sem marcação conta como prospectivo (era o único gerado pela rotina)."""
    return x or "prospectivo"


def previous(book_dir, target, mode, stamp, kind=None):
    """Último registro de cada thesis_id em edições ANTERIORES do mesmo dia e do MESMO tipo (INTEL-1.2: uma reconstrução nunca
    é 'revisada' por um prospectivo nem o contrário)."""
    out = {}
    for f in sorted(glob.glob(str(Path(book_dir) / target / "TESES_*.jsonl.gz")), key=lambda q: Path(q).name.split("_")[-1]):
        if Path(f).name.split("_")[-1].split(".")[0] >= stamp:
            continue
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for ln in fh:
                r = json.loads(ln)
                if kind is None or _kind(r.get("kind")) == _kind(kind):
                    out[r["thesis_id"]] = r
    return out


def _side_rec(th, ms):
    return dict(level=th.get("level"), cls=th.get("cls"), f=th.get("f"), f10=th.get("f10"), f5=th.get("f5"), n=th.get("n"), ic90=[th.get("lo"), th.get("hi")],
                flags=th.get("flags"), market=None if not ms else {k: ms.get(k) for k in ("line", "f_hist", "push", "requirement", "p_house", "v71", "div_pp", "odd",
                                                                                                  "stale", "offered", "best", "scenarios", "exec_line", "exec_odd",
                                                                                                  "exec_book", "exec_age_min")},
                integrated=th.get("integrated"), integrated_why=th.get("integrated_why"))


def records(doc, stamp, kind, prev):
    target, mode = doc["target_date"], doc["mode"]
    out = []
    for gm in doc["games"]:
        for pl in gm["players"]:
            for m in ALL:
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
                        market=None if not mk.get("available") else dict(event=mk.get("event"), capture_utc=mk.get("capture_utc"), capture_kind=mk.get("capture_kind"), file=mk.get("file"),
                                                                           line=mk.get("line"), cons_over=mk.get("cons_over"), cons_under=mk.get("cons_under"), nv_over=mk.get("nv_over"),
                                                                           books=[{k: b.get(k) for k in ("book", "line", "over", "under", "upd_over", "upd_under", "alt")}
                                                                                  for b in mk.get("books", [])],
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
    recs = records(doc, stamp, kind, previous(book_dir, target, mode, stamp, kind))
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
    """Por thesis_id E tipo: versão da manhã e a última gerada antes do início (a que vale). INTEL-1.2: prospectivo e reconstruído
    são separados ANTES de escolher a última versão; uma reconstrução nunca substitui o registro prospectivo."""
    by = {}
    for r in rows:
        if pd.Timestamp(r["generated_utc"]) >= pd.Timestamp(r["start_utc"]):
            continue
        k = r["thesis_id"] if _kind(r.get("kind")) == "prospectivo" else f"{r['thesis_id']}#{_kind(r.get('kind'))}"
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
    for c, parts in COMBOS.items():
        b[c] = b[list(parts)].sum(axis=1, min_count=len(parts))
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
            row = dict(thesis_id=r["thesis_id"], record_id=r["record_id"], kind=r["kind"], mode=r["mode"], date=day, game_id=r["game_id"], player_id=pid, player=r["player"],
                       metric=m, side=s, level=L, start_utc=r.get("start_utc"), sport_cls=sd["cls"], integrated=sd.get("integrated"), editions=v["n"],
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
            # resultado esportivo (nível da tese) ≠ resultado na linha principal da casa ≠ resultado econômico executável.
            # Econômico só com preço de uma casa (exec_*: melhor odd da última captura, dentro do nível); a odd de consenso da fonte
            # nunca é tratada como preço. Registros INTEL-1.0 (sem exec_*) ficam sem retorno econômico, sem reclassificação.
            econ, ex_hit = None, None
            eln, eod = mk.get("exec_line"), mk.get("exec_odd")
            if eln is not None and eod:
                ex_hit = None if val == eln else bool(val > eln if s == "Over" else val < eln)
                econ = 0.0 if val == eln else (eod - 1 if ex_hit else -1.0)
            ln = mk.get("line")
            offered = bool(mk.get("offered")) if "offered" in mk else (ln is not None and ((s == "Over" and ln <= L) or (s == "Under" and ln >= L)))
            row.update(played=True, real=val, minutes=jf(a.mins, 1), proj_min=proj_min, hit=bool(hit), mechanism=mech, errors=errs,
                       components={k: dict(hab=v[0], real=v[1], st=v[2]) for k, v in comp.items()}, deviations=dev,
                       team_poss=jf(a.g_poss, 1), margin=jf(a.margin, 0),
                       market_event=(r.get("market") or {}).get("event"),
                       market_offered=offered, market_line=ln, p_house=mk.get("p_house"), v71=mk.get("v71"), f_hist=sd.get("f"),
                       market_hit=(None if ln is None else (None if val == ln else bool(val > ln if s == "Over" else val < ln))),
                       exec_line=eln, exec_odd=eod, exec_book=mk.get("exec_book"), exec_age_min=mk.get("exec_age_min"), exec_hit=ex_hit,
                       ret_unit=jf(econ, 3), econ_src=("preço de casa (última captura)" if econ is not None else
                                                      "sem preço executável registrado" if "exec_odd" in mk or not mk else "registro INTEL-1.0 (sem preço por casa)"))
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
    if m in COMBOS:   # combinado: só exposição e produção por 36 (componentes auditados em cada métrica)
        v = df[list(COMBOS[m])].sum(axis=1)
        return None, v / df.mins.clip(lower=1) * 36, None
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
           reb=("oportunidade", "participacao"), ast=("oportunidade", "participacao"), **{c: ("exposicao", "participacao") for c in COMBOS})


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
    # INTEL-1.2: o resumo geral é só do prospectivo; reconstruções ficam à parte e nunca se misturam
    rec = A[A["kind"].map(_kind) != "prospectivo"] if "kind" in A else A.iloc[0:0]
    A = A[A["kind"].map(_kind) == "prospectivo"] if "kind" in A else A
    pl = A[A.played == True]   # noqa: E712
    S = {}
    if len(rec):
        rp = rec[rec.played == True]   # noqa: E712
        S["reconstruído (à parte)"] = dict(n=int(len(rp)), hits=int(rp.hit.sum()) if len(rp) else 0, nota="reconstrução: não entra no resumo prospectivo")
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


# ------------------------------------------------------------------ INTEL-1.1: auditoria do que a IA antecipou (§11) e CLV (§12)
MECH_COMP = {"exposição": "exposicao", "oportunidade coletiva": "oportunidade", "participação": "participacao", "volume": "participacao",
             "função": "participacao", "redistribuição": "participacao", "eficiência": "eficiencia", "roteiro": "roteiro"}
DIR_ST = {"sobe": "acima", "cai": "abaixo", "estável": "normal"}
RISK_WORDS = dict(exposicao=("minut", "exposi", "rotação", "restri"), participacao=("particip", "arremess", "uso", "função", "volume", "tentativ"),
                  eficiencia=("efici", "aproveit", "conversão", "%"), oportunidade=("ritmo", "posse", "oportunid"),
                  roteiro=("placar", "roteiro", "elástic", "blowout", "garbage"))


def classify_ai(tz, comp, val, played, status=None):
    """Classifica a tese estruturada da IA contra o realizado (8 categorias do §11). Bater a linha nunca comprova o mecanismo."""
    if not played:
        return ("erro de antecipação do contexto" if status != "out" else "mecanismo não verificável com os dados disponíveis"), None
    side, L = tz.get("lado"), tz.get("nivel")
    try:
        L = float(L)
    except (TypeError, ValueError):
        return "mecanismo não verificável com os dados disponíveis", None
    hit = val > L if side == "Over" else val < L
    key = MECH_COMP.get(tz.get("mecanismo_principal"))
    dirs = tz.get("direcoes") or {}
    st = {k: (v[2] if isinstance(v, (list, tuple)) else v) for k, v in comp.items()}
    if key == "roteiro":
        # margem final elástica não comprova o roteiro previsto (pode vir de um único período, de garbage time ou de outro mecanismo):
        # sem estados de placar/stints na base operacional, o roteiro é não verificável
        compatible = None
    elif key:
        want = DIR_ST.get(dirs.get(key))
        main_obs = st.get(key)
        compatible = None if want is None or main_obs in (None, "sem dado", "n/a") else (main_obs == want)
    else:
        compatible = None
    if hit:
        if compatible is None:
            return "mecanismo não verificável com os dados disponíveis", True
        return ("acerto com mecanismo observado compatível" if compatible else "acerto por mecanismo diferente"), True
    unf = "abaixo" if side == "Over" else "acima"
    bad = [k for k in ("exposicao", "oportunidade", "participacao", "eficiencia") if st.get(k) == unf]
    # risco concretizado só com declaração ESTRUTURADA anterior (tese.riscos_componentes) do componente que falhou;
    # coincidência de palavras no texto livre não basta (fica só como marcação de referência, risk_text_match)
    declared = {str(c) for c in (tz.get("riscos_componentes") or [])}
    if any(k in declared for k in bad):
        return "risco previamente sinalizado que se concretizou", False
    if not bad:
        if all(st.get(k) in ("sem dado", "n/a", None) for k in ("exposicao", "participacao")) or st.get("roteiro") == "elástico":
            return "mecanismo não verificável com os dados disponíveis", False
        return "variância dentro do comportamento habitual", False
    if "exposicao" in bad:
        return "erro de antecipação do contexto", False
    if "participacao" in bad or "oportunidade" in bad:
        return "erro de interpretação da função ou participação", False
    return "erro de produção ou eficiência", False


def risk_text_match(tz, comp):
    """Só referência: o texto livre de contradições/invalidação cita palavras do componente que falhou. Nunca vira categoria."""
    st = {k: (v[2] if isinstance(v, (list, tuple)) else v) for k, v in comp.items()}
    unf = "abaixo" if tz.get("lado") == "Over" else "acima"
    bad = [k for k in ("exposicao", "oportunidade", "participacao", "eficiencia") if st.get(k) == unf]
    risks = " ".join(map(str, (tz.get("contradicoes") or []) + (tz.get("criterios_invalidacao") or []))).lower()
    return bool(any(any(w in risks for w in RISK_WORDS[k]) for k in bad))


def audit_ai(ia_items, players, teams, day):
    """Uma linha por tese estruturada da IA (etapa esportiva, pré-jogo): lado, nível, mecanismo, direções × realizado."""
    items = [it for it in ia_items if isinstance(it.get("tese"), dict) and it["tese"].get("lado") in ("Over", "Under")]
    if not items:
        return pd.DataFrame()
    p, t, g = H.load(players, teams)
    R = realized(p, t, g, day)
    HB, out = {}, []
    for it in items:
        tz = it["tese"]
        _, gid, pid, m = it["key"].split("|")
        pid = int(pid)
        a = R.loc[pid] if pid in R.index else None
        if isinstance(a, pd.DataFrame):
            a = a.iloc[0]
        played = a is not None and np.isfinite(a.mins) and a.mins > 0
        comp = components(HB, p, t, g, day, pid, a, m, None) if played else {}
        val = float(a[m]) if played else None
        cat, hit = classify_ai(tz, comp, val, played, it.get("status"))
        out.append(dict(key=it["key"], record_id=it.get("record_id"), game_id=gid, player_id=pid,
                        interpretation_id=it.get("interpretation_id") or f"{it.get('resposta_sha256') or it.get('imported_utc')}:{it['key']}",
                        risk_text_match=risk_text_match(tz, comp) if played else None, player=it.get("jogador"), metric=m, side=tz.get("lado"), level=tz.get("nivel"),
                        mechanism=tz.get("mecanismo_principal"), directions="|".join(f"{k}:{v}" for k, v in (tz.get("direcoes") or {}).items()),
                        real=val, hit=hit, category=cat, interpreter=it.get("interpreter"), imported_utc=it.get("imported_utc"),
                        interpreted_utc=it.get("interpretado_utc"), temporal=it.get("temporal"),
                        observed="|".join(f"{k}:{v[2]}" for k, v in comp.items()) if comp else None))
    return pd.DataFrame(out)


def clv(A, day_dir):
    """Linha/preço da edição × última captura pré-jogo (proxy de fechamento gravado pelo BDH, não o fechamento oficial)."""
    if A is None or A.empty or not day_dir or "market_line" not in A:
        return A
    import market as MK
    C = MK.captures(day_dir)
    if C is None or C.empty:
        return A
    rows = []
    for r in A.itertuples():
        if not getattr(r, "market_line", None) or pd.isna(r.market_line):
            rows.append((None, None))
            continue
        # INTEL-1.2: liga pelo eventID da oferta gravada na tese; sem ele, pelo início do jogo (±45 min). Se sobrar mais de um evento
        # (registro antigo ambíguo), CLV fica indisponível: nunca outro jogo do mesmo nome.
        ev = getattr(r, "market_event", None)
        st = getattr(r, "start_utc", None)
        base = C[(C.metric == r.metric) & (C.key == MK.name_key(r.player))].sort_values("fetched")
        if ev is not None and not (isinstance(ev, float) and pd.isna(ev)):
            x = base[base.event == ev]
        else:
            x = MK.match(C, r.player, r.metric, st) if st else base
            if x["event"].nunique() > 1:
                x = x.iloc[0:0]
        if x.empty:
            rows.append((None, None))
            continue
        last = x.iloc[-1]
        d = (last.line - r.market_line) if last.line is not None else None
        rows.append((last.line, None if d is None else (d if r.side == "Over" else -d)))
    A = A.copy()
    A["close_line"], A["clv_line"] = [a for a, _ in rows], [b for _, b in rows]
    return A


def summarize_v11(A, AI=None):
    """Recortes separados (§11–12): automáticas × IA, linha esportiva × linha real, prospectivo × reconstruído, jogador-jogo únicos."""
    S = {}
    if A is not None and not A.empty:
        pl = A[A.played == True]   # noqa: E712
        S["casos_independentes"] = dict(linhas=int(len(pl)), jogador_jogo=int(pl[["player_id", "game_id"]].drop_duplicates().shape[0]) if len(pl) else 0,
                                        nota="lados, níveis, métricas e edições do mesmo jogador-jogo não são evidências independentes")
        for kind, grp in pl.groupby("kind"):
            S[f"tipo: {kind}"] = dict(n=int(len(grp)), hits=int(grp.hit.sum()),
                                      jogador_jogo=int(grp[["player_id", "game_id"]].drop_duplicates().shape[0]))
        mk = pl[pl.market_hit.notna()] if "market_hit" in pl else pl.iloc[0:0]
        S["linha esportiva"] = dict(n=int(len(pl)), hits=int(pl.hit.sum()))
        S["linha real da casa (mesmo lado)"] = dict(n=int(len(mk)), hits=int(mk.market_hit.astype(bool).sum()) if len(mk) else 0,
                                                    nota="resultado esportivo na linha principal; não é resultado econômico")
        ex = pl[pl.ret_unit.notna()] if "ret_unit" in pl else pl.iloc[0:0]
        S["economico_executavel"] = dict(n=int(len(ex)), retorno_u=jf(ex.ret_unit.sum(), 2) if len(ex) else None,
                                         nota="só com preço de uma casa na última captura (exec_line/exec_odd/exec_book); odd de consenso nunca é preço")
        if "clv_line" in pl and pl.clv_line.notna().any():
            c = pl.clv_line.dropna()
            S["clv_linha"] = dict(n=int(len(c)), media=jf(c.mean(), 2), favoravel=int((c > 0).sum()), contra=int((c < 0).sum()),
                                  nota="última captura pré-jogo do BDH como proxy de fechamento")
        disc = {}
        for c, grp in pl.groupby("sport_cls"):
            k = int(grp.hit.sum())
            lo, hi = H.wilson(k, len(grp))
            disc[c] = dict(n=int(len(grp)), hits=k, ic90=[lo, hi])
        S["discriminacao_classes"] = dict(por_classe=disc, nota="acompanhamento; não autoriza inverter ou ajustar parâmetros com esta amostra")
    if AI is not None and not AI.empty:
        # cada interpretação mantém id e horário; revisões e edições do mesmo caso NÃO são observações independentes:
        # conta-se a última interpretação pré-jogo de cada caso (key) e, à parte, os jogador-jogo únicos; prospectivo × reconstruído separados
        ord_ = AI.assign(_t=AI.interpreted_utc.fillna(AI.imported_utc).astype(str)).sort_values("_t")
        tcol = ord_.temporal.astype(str) if "temporal" in ord_ else pd.Series("", index=ord_.index)
        U = ord_.assign(_tp=tcol).drop_duplicates(["_tp", "key"], keep="last")   # INTEL-1.2: deduplica DENTRO de cada tipo temporal
        S["ia_teses"] = dict(interpretacoes=int(len(AI)), casos_unicos=int(len(U)), jogador_jogo=int(U[["player_id", "game_id"]].drop_duplicates().shape[0]),
                             nota="conta-se a última interpretação pré-jogo de cada caso; revisões e edições não contam como observações independentes")
        for tmp in ("prospectivo", "reconstruído"):
            g = U[U.temporal.astype(str) == tmp] if "temporal" in U else U.iloc[0:0]
            S[f"ia_teses: {tmp}"] = dict(n=int(len(g)), jogador_jogo=int(g[["player_id", "game_id"]].drop_duplicates().shape[0]) if len(g) else 0,
                                         categorias=g.category.value_counts().to_dict() if len(g) else {},
                                         hits=int(g.hit.fillna(False).astype(bool).sum()) if len(g) else 0, jogaram=int(g.real.notna().sum()) if len(g) else 0,
                                         risco_citado_so_no_texto=int(g.risk_text_match.fillna(False).astype(bool).sum()) if len(g) else 0)
        outros = U[~U.temporal.astype(str).isin(["prospectivo", "reconstruído"])] if "temporal" in U else U.iloc[0:0]
        if len(outros):
            S["ia_teses: sem marcação temporal (INTEL-1.0)"] = dict(n=int(len(outros)), categorias=outros.category.value_counts().to_dict())
    return S
