"""BDH · Inteligência esportiva — linha de mercado (§16), aplicada DEPOIS de a tese esportiva ser congelada.

Só lê coletas já gravadas no dia (ODDSMANHA da manhã, ODDS_RAW do T-60/T-30, ODDSE1 do T-15): nenhuma requisição nova.
Para cada captura: linha de consenso da fonte (bookOverUnder) e, por casa, linha, odd do Over e do Under (mesma casa) e o
horário da última atualização. "Primeira captura" é a primeira coleta gravada pelo BDH, não a abertura oficial do mercado.
Probabilidade sem margem só quando a mesma casa tem os dois lados na mesma linha. EV/odd mínima nunca são dados como
validados: só cenários condicionais de preço (se a chance real for X, a odd de equilíbrio é Y), com devolução em linha inteira.
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

import history as H
from history import PAR, jf
from odds_compare import american_to_decimal, name_key

STAT = {"points": "pts", "rebounds": "reb", "assists": "ast", "threePointersMade": "fg3m",
        # INTEL-1.1: mercados combinados já vêm nos mesmos objetos coletados (custo zero) e não eram lidos
        "points+rebounds": "pr", "points+assists": "pa", "rebounds+assists": "ra", "points+rebounds+assists": "pra"}
KIND = dict(ODDSMANHA="manhã", ODDS_RAW="T-60/T-30", ODDSE1="T-15 (após escalação)")


def _utc(x):
    t = pd.Timestamp(x)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def captures(day_dir, before=None):
    """Todas as capturas gravadas no dia (até `before`). Uma linha por evento × jogador × métrica × captura."""
    rows, seen = [], []
    fs = []
    for kind in KIND:
        fs += glob.glob(str(Path(day_dir) / f"BDH_*_{kind}_*.json"))
    for f in sorted(fs):
        try:
            d = json.loads(Path(f).read_text())
        except Exception:   # noqa: BLE001
            continue
        if not d.get("fetched_at_utc"):
            continue
        ft = _utc(d["fetched_at_utc"])
        if before is not None and ft > before:
            continue
        kind = next(k for k in KIND if f"_{k}_" in Path(f).name)
        for ev in d.get("data") or []:
            st = (ev.get("status") or {}).get("startsAt")
            if not st or ft >= _utc(st):
                continue
            seen.append((ft, ev.get("eventID")))   # o evento estava nesta captura (com ou sem a oferta de cada jogador)
            pl, O = ev.get("players") or {}, ev.get("odds") or {}
            overs = {(z.get("statID"), z.get("statEntityID"), z.get("periodID")) for z in O.values() if z.get("sideID") == "over" and z.get("betTypeID") == "ou"}
            for o0 in O.values():
                if (o0.get("betTypeID") != "ou" or o0.get("periodID") != "game" or o0.get("statID") not in STAT
                        or o0.get("statEntityID") not in pl):
                    continue
                if o0.get("sideID") == "over":
                    o, u = o0, O.get(o0.get("opposingOddID")) or {}
                elif o0.get("sideID") == "under" and (o0.get("statID"), o0.get("statEntityID"), o0.get("periodID")) not in overs:
                    o, u = {k: o0.get(k) for k in ("statID", "statEntityID", "bookOverUnder", "fairOverUnder", "openBookOverUnder")}, o0   # INTEL-1.2: mercado só de Under
                else:
                    continue
                p = pl[o["statEntityID"]]
                nm = p.get("name") or f"{p.get('firstName', '')} {p.get('lastName', '')}".strip()
                books = []
                ub = u.get("byBookmaker") or {}
                for bk in sorted(set(o.get("byBookmaker") or {}) | set(ub)):
                    books += book_lines(bk, (o.get("byBookmaker") or {}).get(bk), ub.get(bk))
                rows.append(dict(event=ev.get("eventID"), start=_utc(st), fetched=ft, kind=kind, file=Path(f).name, name=nm, key=name_key(nm),
                                 metric=STAT[o["statID"]], line=jf(pd.to_numeric(o.get("bookOverUnder"), errors="coerce"), 1),
                                 over=american_to_decimal(o.get("bookOdds")), under=american_to_decimal(u.get("bookOdds")),
                                 fair_over=american_to_decimal(o.get("fairOdds")), fair_under=american_to_decimal(u.get("fairOdds")),
                                 fair_line=jf(pd.to_numeric(o.get("fairOverUnder"), errors="coerce"), 1),
                                 open_line=jf(pd.to_numeric(o.get("openBookOverUnder"), errors="coerce"), 1), books=books))
    C = pd.DataFrame(rows)
    C.attrs["seen"] = seen
    return C


def offer_state(C, event, last_fetched):
    """Presença efetiva da oferta (INTEL-1.2, §19): retirada se uma captura POSTERIOR do mesmo evento não a traz;
    'evento ausente' se capturas posteriores não trouxeram o evento (falha de captura ou atualização parcial)."""
    seen = (C.attrs.get("seen") if C is not None else None) or []
    later = [(t, e) for t, e in seen if t > last_fetched]
    if any(e == event for _, e in later):
        return "retirada: o evento aparece numa captura posterior sem esta oferta"
    if later:
        return "evento ausente das capturas posteriores (falha de captura ou atualização parcial); vale a idade de cada cotação"
    return "presente na última captura do evento"


def exec_reason(price, age, cap_stale, withdrawn, max_age):
    """None = cotação executável; senão o motivo da exclusão da mesa (o preço fica preservado como histórico)."""
    if not price:
        return "sem preço"
    if withdrawn:
        return "oferta retirada"
    if cap_stale:
        return "captura desatualizada"
    if age is None:
        return "idade desconhecida da cotação"
    if age < -2:
        return "horário da cotação no futuro (inválido)"
    if age > max_age:
        return f"cotação vencida ({age:.0f} min > {max_age} min)"
    return None


def _side_prices(b):
    """{linha: (odd decimal, lastUpdatedAt, principal?)} de um lado de uma casa: linha principal + altLines, só preços disponíveis."""
    out = {}
    if not b:
        return out
    a = b.get("altLines") or []
    a = list(a.values()) if isinstance(a, dict) else (a if isinstance(a, list) else [])
    for z, is_main in [(b, True)] + [(z, False) for z in a]:
        ln = pd.to_numeric((z or {}).get("overUnder"), errors="coerce")
        if not np.isfinite(ln) or not (z or {}).get("available", True) or z.get("odds") is None:
            continue
        try:
            if abs(float(str(z.get("odds")).replace("+", ""))) < 100:   # odd americana inválida (|x| < 100)
                continue
        except (TypeError, ValueError):
            continue
        od = american_to_decimal(z.get("odds"))
        if od is None or od <= 1:
            continue
        key = float(ln)
        if key not in out or is_main:
            # INTEL-1.2: a alternativa usa só o próprio horário; sem ele, a idade é desconhecida (não herda o da linha principal)
            out[key] = (od, z.get("lastUpdatedAt"), is_main)
    return out


def book_lines(bk, bo, uo):
    """União das linhas Over e Under da casa (principal + alternativas), cada lado com preço, horário e disponibilidade próprios.
    Linha com preço só de um lado entra com o outro lado vazio (None); lado indisponível nunca recebe preço."""
    O, U = _side_prices(bo), _side_prices(uo)
    out = []
    for ln in sorted(set(O) | set(U)):
        o, u = O.get(ln), U.get(ln)
        out.append(dict(book=bk, line=jf(ln, 1), over=o and o[0], under=u and u[0], upd=(o or u)[1], upd_over=o and o[1], upd_under=u and u[1],
                        alt=not ((o and o[2]) or (u and u[2]))))
    return out


def no_vig(o, u):
    if not (o and u):
        return None
    return (1 / o) / (1 / o + 1 / u)


def breakeven(p_win, p_push=0.0):
    """Odd de equilíbrio (EV = 0) com devolução: p_win·(odd−1) − p_lose = 0 → odd = 1 + p_lose/p_win."""
    p_lose = 1 - p_win - p_push
    if not p_win or p_win <= 0:
        return None
    return jf(1 + p_lose / p_win, 2)


def match(C, name, metric, start_utc):
    if C is None or C.empty:
        return C
    st = _utc(start_utc)
    x = C[(C.key == name_key(name)) & (C.metric == metric)]
    return x[(x.start - st).abs() <= pd.Timedelta(minutes=45)].sort_values("fetched")


def read(C, pl, m, x, start_utc, edition_utc, dist_p=None):
    """Leitura de mercado de uma tese congelada (jogador pl, métrica m, dossiê x). Responde às perguntas 18–25."""
    T = PAR["market"]
    caps = match(C, pl["n"], m, start_utc)
    if caps is None or caps.empty:
        return dict(available=False, txt="Nenhuma casa com mercado deste jogador/métrica nas coletas gravadas do dia.")
    last, first = caps.iloc[-1], caps.iloc[0]
    age = (edition_utc - last.fetched).total_seconds() / 60
    def _age(ts, ref):
        try:
            return (ref - _utc(ts)).total_seconds() / 60 if ts else None
        except Exception:   # noqa: BLE001
            return None
    state = offer_state(C, last.event, last.fetched)
    withdrawn, cap_stale = state.startswith("retirada"), bool(age > T["stale_minutes"])
    books = []
    for b in last.books:
        upd_age = _age(b.get("upd"), last.fetched)
        a_o, a_u = _age(b.get("upd_over"), edition_utc), _age(b.get("upd_under"), edition_utc)
        # INTEL-1.2: elegibilidade por casa × jogador × métrica × linha × LADO, pela idade da própria cotação na edição
        xo = exec_reason(b.get("over"), a_o, cap_stale, withdrawn, T["book_stale_minutes"])
        xu = exec_reason(b.get("under"), a_u, cap_stale, withdrawn, T["book_stale_minutes"])
        # sem margem só com os DOIS lados executáveis agora (mesma casa e linha); com cotação vencida fica só como referência histórica
        nv = no_vig(b.get("over"), b.get("under")) if (xo is None and xu is None) else None
        books.append(dict(b, nv_over=jf(nv, 3), nv_hist=jf(no_vig(b.get("over"), b.get("under")), 3), upd_age=jf(upd_age, 0), stale=bool(upd_age is not None and upd_age > T["book_stale_minutes"]),
                          age_over=jf(a_o, 0), age_under=jf(a_u, 0), exec_over=xo is None, exec_under=xu is None, excl_over=xo, excl_under=xu))
    main = last.line
    # histórico do dia: TODAS as cotações de todas as capturas até agora (referência; pode ter sido retirada ou ter caído);
    # linha que só existiu numa captura anterior fica marcada (in_last = False)
    hist = []
    for cap in caps.itertuples():
        hist += [dict(b, fetched=cap.fetched) for b in cap.books if b["line"] is not None]
    last_lines = {b["line"] for b in books if b["line"] is not None}
    lines = sorted({h["line"] for h in hist} | ({main} if main is not None else set()))
    same = [b for b in books if b["line"] == main and b["nv_over"] is not None]
    # sem margem SÓ com os dois lados válidos da mesma casa na mesma linha (mediana entre casas); nunca a odd de consenso
    nv_cons = jf(float(np.median([b["nv_over"] for b in same])), 3) if same else None
    vals = np.asarray(x["vals"], float)
    ladder = []
    for L in lines:
        s = H.level_stats(vals, L)
        s10, s5 = H.level_stats(vals[-10:], L), H.level_stats(vals[-5:], L)
        pv, pp = (None, None)
        if dist_p is not None:
            import dossier as DS
            pv, pp = DS.v71_prob(dict(p=dist_p), L)
        bk = [b for b in books if b["line"] == L]      # só a ÚLTIMA captura válida: é o que está na mesa agora
        hb = [v for v in hist if v["line"] == L]
        bo = max((b for b in bk if b.get("over") and b["exec_over"]), key=lambda b: b["over"], default=None)     # só cotações executáveis
        bu = max((b for b in bk if b.get("under") and b["exec_under"]), key=lambda b: b["under"], default=None)
        ho = max((b for b in hb if b.get("over")), key=lambda b: (b["over"], b["fetched"]), default=None)   # histórico do dia (referência)
        hu = max((b for b in hb if b.get("under")), key=lambda b: (b["under"], b["fetched"]), default=None)
        ladder.append(dict(L=L, main=bool(L == main), in_last=bool(L in last_lines), n=s["n"], over=s["over"], under=s["under"], push=s["push"],
                           f_over=s["f_over"], f10=s10["f_over"], f5=s5["f_over"], v71_over=jf(pv, 3), v71_push=jf(pp, 3),
                           books=sorted({v["book"] for v in bk}), books_hist=sorted({v["book"] for v in hb}),
                           excl_over=[dict(book=b["book"], odd=b["over"], motivo=b["excl_over"]) for b in bk if b.get("over") and not b["exec_over"]],
                           excl_under=[dict(book=b["book"], odd=b["under"], motivo=b["excl_under"]) for b in bk if b.get("under") and not b["exec_under"]],
                           best_over=bo and bo["over"], best_over_book=bo and bo["book"], best_over_utc=bo and last.fetched.isoformat(),
                           best_over_age=bo and bo.get("age_over"), best_under=bu and bu["under"], best_under_book=bu and bu["book"],
                           best_under_utc=bu and last.fetched.isoformat(), best_under_age=bu and bu.get("age_under"),
                           hist_over=ho and ho["over"], hist_over_book=ho and ho["book"], hist_over_utc=ho and ho["fetched"].isoformat(),
                           hist_under=hu and hu["under"], hist_under_book=hu and hu["book"], hist_under_utc=hu and hu["fetched"].isoformat(),
                           eval_over=line_eval(s["f_over"], s10["f_over"]), eval_under=line_eval(None if s["f_over"] is None else 1 - s["f_over"],
                                                                                                  None if s10["f_over"] is None else 1 - s10["f_over"]),
                           dist_over=_dist((x.get("curve") or {}).get("over_level"), L), dist_under=_dist((x.get("curve") or {}).get("under_level"), L),
                           ctx_today=ctx_at(x, L),
                           nv_over=jf(float(np.median([b["nv_over"] for b in bk if b["nv_over"] is not None])), 3) if any(b["nv_over"] is not None for b in bk) else None))
    mv = None
    if len(caps) > 1:
        mv = dict(first_utc=first.fetched.isoformat(), first_kind=KIND[first.kind], first_line=first.line, first_cons_over=first.over, first_cons_under=first.under,
                  last_line=main, d_line=jf((main or 0) - (first.line or 0), 1) if main is not None and first.line is not None else None,
                  d_nv_consenso=jf((no_vig(last.over, last.under) or np.nan) - (no_vig(first.over, first.under) or np.nan), 3), n_caps=int(len(caps)))
    spread = jf(float(np.std([b["line"] for b in books if b["line"] is not None and not b.get("alt")] or [np.nan])), 2) if books else None
    origin = origin_view(x, main, books, ladder, mv)
    return dict(available=True, event=last.event, name_src=last["name"], capture_utc=last.fetched.isoformat(), capture_kind=KIND[last.kind], file=last.file,
                age_min=jf(age, 0), age_ref_utc=edition_utc.isoformat(), stale=cap_stale, offer_state=state,
                n_excluded=sum((not b["exec_over"] and bool(b.get("over"))) + (not b["exec_under"] and bool(b.get("under"))) for b in books), line=main, cons_over=last.over, cons_under=last.under,
                fair_over=getattr(last, "fair_over", None), fair_under=getattr(last, "fair_under", None), fair_line=getattr(last, "fair_line", None),
                n_caps=int(len(caps)), origin=origin,
                nv_over=nv_cons, cons_raw_over=jf(1 / last.over, 3) if last.over else None, cons_raw_under=jf(1 / last.under, 3) if last.under else None,
                cons_margin=jf((1 / last.over + 1 / last.under) - 1, 3) if last.over and last.under else None,
                first_capture_line=first.line, sgo_first_line=last.open_line, movement=mv, books=books, ladder=ladder,
                n_books=len({b["book"] for b in books if not b.get("alt")}), books_same_line=len([b for b in books if b["line"] == main and not b.get("alt")]),
                n_alt=len([b for b in books if b.get("alt")]), line_sd=spread,
                note="‘Primeira captura’ = primeira coleta gravada pelo BDH (não é a abertura oficial). Sem margem só com os dois lados da mesma casa na mesma linha. "
                     "Odd de consenso = referência da fonte (bookOdds), não é preço de casa; odd justa = fairOdds da fonte; melhor preço = maior odd registrada "
                     "por uma casa naquela linha e lado NA ÚLTIMA CAPTURA válida (o melhor do dia fica à parte, como histórico), com a idade da cotação de cada casa. "
                     f"INTEL-1.2: só é executável a cotação com idade própria ≤ {T['book_stale_minutes']} min na edição, numa captura com até {T['stale_minutes']} min, "
                     "e cuja oferta não foi retirada numa captura posterior do mesmo evento; as demais ficam em excl_* com o motivo. "
                     "Linhas alternativas Over e Under vêm de altLines (includeAltLines, disponível no plano gratuito sem custo extra), inclusive as oferecidas de um lado só; "
                     "ausência na coleta não é inexistência na casa.")


def line_eval(f, f10):
    """Avaliação da linha REAL pela frequência dela mesma (sem transportar a sustentação de outro nível)."""
    C = PAR["curve"]
    if f is None:
        return "sem histórico"
    if f >= C["over_sustained"] and (f10 is None or f10 >= 0.6):
        return "sustentada"
    if f >= C["over_sustained"]:
        return "sustentada na temporada, L10 abaixo"
    if f >= C["context_low"]:
        return "dependente de contexto"
    if f > C["atypical"]:
        return "pouco frequente"
    return "atípica"


def _dist(level, L):
    return None if level is None or L is None else jf(L - level, 1)


def ctx_at(x, L):
    """Frequência do Over na linha L dentro das células de HOJE (características conhecidas antes do jogo)."""
    vals = np.asarray(x.get("vals") or [], float)
    out = []
    for row in x.get("matrix", []):
        if row["kind"] not in ("pré-jogo", "pré-jogo*"):
            continue
        lab = (x.get("today") or {}).get(row["title"])
        c = next((c for c in row["cells"] if c["lab"] == lab), None)
        if not c or not c["idx"]:
            continue
        v = vals[c["idx"]]
        s = H.level_stats(v, L)
        out.append(dict(row=row["title"], cell=lab, n=s["n"], f_over=s["f_over"]))
    return out


def origin_view(x, main, books, ladder, mv):
    """Indicadores automáticos da origem de uma divergência (§10). Descritivos: não provam erro de precificação."""
    W = (x.get("identity") or {}).get("windows") or {}
    S, L10, L5 = W.get("temporada") or {}, W.get("L10") or {}, W.get("L5") or {}
    vals = np.asarray(x.get("vals") or [], float)
    o = {}
    if main is not None and len(vals):
        o["percentil_linha_temporada"] = jf(float((vals < main).mean()), 3)
        o["linha_menos_mediana_temporada"] = jf(main - (S.get("med") or np.nan), 1)
        o["linha_menos_mediana_L10"] = jf(main - (L10.get("med") or np.nan), 1)
        o["linha_atipica"] = bool(o["percentil_linha_temporada"] is not None and (o["percentil_linha_temporada"] <= 0.2 or o["percentil_linha_temporada"] >= 0.8))
        if S.get("mean") and L5.get("mean") is not None and abs(L5["mean"] - S["mean"]) / max(S["mean"], 1) >= 0.15:
            o["fase_recente"] = "linha mais perto do L5" if abs(main - L5["mean"]) < abs(main - (S.get("med") or 0)) else "linha mais perto da temporada"
    ls = [b["line"] for b in books if b["line"] is not None and not b.get("alt")]
    o["casas_linhas_distintas"] = len(set(ls))
    same = [b for b in books if b["line"] == main and b.get("over")]
    if len(same) >= 2:
        o["amplitude_odd_over_mesma_linha"] = jf(max(b["over"] for b in same) - min(b["over"] for b in same), 3)
    if mv:
        o["movimento_linha"] = mv.get("d_line")
        o["movimento_consenso_sem_margem"] = mv.get("d_nv_consenso")
    return o


def side_view(mk, x, side, level, sport_cls):
    """Perguntas 18–25 para um lado da tese, com a linha principal e as alternativas reais."""
    if not mk.get("available"):
        return dict(available=False, answers={str(k): "Não é possível concluir: sem mercado gravado." for k in range(18, 25)})
    L = mk["line"]
    lad = {r["L"]: r for r in mk["ladder"]}
    r = lad.get(L, {})
    over = side == "Over"
    f = r.get("f_over") if over else (1 - r["f_over"] if r.get("f_over") is not None else None)
    push = (r.get("push") or 0)
    nv = mk.get("nv_over")
    p_house = nv if over else (1 - nv if nv is not None else None)
    v71 = r.get("v71_over")
    v71_side = None if v71 is None else (v71 if over else 1 - v71 - (r.get("v71_push") or 0))
    # INTEL-1.2: a casa sem margem é condicional a não haver devolução; o V7.1 é comparado na MESMA definição
    vpush = r.get("v71_push") or 0
    v71_np = None if v71_side is None else (v71_side / (1 - vpush) if vpush < 1 else None)
    # preço executável = melhor odd de uma casa na ÚLTIMA captura (nunca a odd de consenso da fonte)
    odd_side = r.get("best_over") if over else r.get("best_under")
    div = jf(v71_np - p_house, 3) if v71_np is not None and p_house is not None else None
    W = x["identity"]["windows"]
    S, L5 = W["temporada"] or {}, W["L5"] or {}
    req = ("sem histórico" if f is None else "habitual" if f >= 0.65 else ("dependente de contexto" if f >= 0.35 else "atípica"))
    chase = None
    if S.get("med") is not None and L5.get("mean") is not None and S.get("mean"):
        rel = (L5["mean"] - S["mean"]) / max(S["mean"], 1)
        if abs(rel) >= 0.15:
            chase = abs(L - L5["mean"]) < abs(L - S["med"])
    # oferecida = linha na última captura, dentro do nível, com preço válido PARA ESTE LADO
    offered = [z for z in mk["ladder"] if level is not None and z.get("in_last") and (z.get("best_over") if over else z.get("best_under"))
               and ((over and z["L"] <= level) or ((not over) and z["L"] >= level))]
    pw_hist = None if f is None else f * (1 - push / max(r.get("n") or 1, 1))
    best = None
    for z in offered:
        o_ = z["best_over"] if over else z["best_under"]
        if best is None or (over and z["L"] < best[0]) or ((not over) and z["L"] > best[0]):
            best = (z["L"], o_, z["best_over_book"] if over else z["best_under_book"], z["best_over_age"] if over else z["best_under_age"])
    # cenários de equilíbrio na PRÓPRIA linha do preço acompanhado (ou na principal), com devolução em linha inteira
    rs = lad.get(best[0], r) if best else r
    fs = rs.get("f_over") if over else (1 - rs["f_over"] if rs.get("f_over") is not None else None)
    scen = []
    if fs is not None:
        n = rs.get("n") or 0
        pp = (rs.get("push") or 0) / n if n else 0
        scen.append(dict(src="frequência histórica (temporada)", line=rs.get("L"), p=jf(fs * (1 - pp), 3), push=jf(pp, 3), odd_eq=breakeven(fs * (1 - pp), pp)))
    v7 = rs.get("v71_over")
    if v7 is not None:
        vs = v7 if over else 1 - v7 - (rs.get("v71_push") or 0)
        scen.append(dict(src="V7.1 (distribuição congelada)", line=rs.get("L"), p=jf(vs, 3), push=rs.get("v71_push"), odd_eq=breakeven(vs, rs.get("v71_push") or 0)))
    nvl = rs.get("nv_over")
    if nvl is not None:
        ph = nvl if over else 1 - nvl
        scen.append(dict(src="casas sem margem (mesma casa, mesma linha)", line=rs.get("L"), p=jf(ph, 3), push=None, odd_eq=jf(1 / ph, 2) if ph else None))
    A = {}
    A["18"] = (f"Sim: {len(offered)} linha(s) dentro do nível esportivo ({', '.join(str(z['L']) for z in offered)})." if offered else
               f"Não: a casa não oferece linha {'≤' if over else '≥'} {level} neste momento." if level is not None else "Sem nível esportivo para comparar.")
    A["19"] = f"Linha {L}: exige produção {req} para {side} (histórico {('—' if f is None else f'{100 * f:.0f}%')} em {r.get('n', 0)} jogos; devoluções {push})."
    A["20"] = ("Linha mais perto do L5 do que da mediana da temporada, com fase recente ≥ 15% diferente: possível reação à fase recente." if chase else
               "Linha mais perto da mediana da temporada do que do L5." if chase is False else "Sem fase recente marcada (diferença L5 × temporada < 15%).")
    A["21"] = (f"V7.1 {100 * v71_np:.0f}% × casa sem margem {100 * p_house:.0f}% ({100 * div:+.0f} p.p.; ambos sem devolução)." if div is not None else
               "Sem V7.1 ou sem os dois lados da casa para medir a divergência.") + " Divergência não é vantagem."
    A["22"] = (f"{mk['books_same_line']} de {mk['n_books']} casas na linha {L} (desvio das linhas {mk['line_sd']}); captura {mk['capture_kind']} há {mk['age_min']} min"
               + (" — DESATUALIZADA" if mk["stale"] else "") + (f"; {sum(1 for b in mk['books'] if b['stale'])} casa(s) sem atualização recente" if any(b["stale"] for b in mk["books"]) else "") + ".")
    A["23"] = (f"Acompanhar {side} {best[0]} a {best[1]} ({best[2]}, cotação com {best[3]} min; melhor preço da última captura). Cenários de equilíbrio na linha {best[0]}: " +
               "; ".join(f"{s['src']} → odd {s['odd_eq']}" for s in scen) + "." if best else "Nenhuma linha/preço dentro do nível esportivo merece acompanhamento agora.")
    A["24"] = ("Invalida: mudança de linha para fora do nível, cotação desatualizada, mudança de disponibilidade/escalação, ou preço abaixo do equilíbrio do cenário escolhido.")
    return dict(available=True, line=L, f_hist=jf(f, 3), push=push, requirement=req, p_house=jf(p_house, 3), v71=jf(v71_side, 3), v71_sem_devolucao=jf(v71_np, 3), div_pp=div, odd=odd_side,
                stale=mk["stale"], chase_recent=chase, offered=[z["L"] for z in offered], scenarios=scen, best=best, answers=A, pw_hist=jf(pw_hist, 3),
                exec_line=best and best[0], exec_odd=best and best[1], exec_book=best and best[2], exec_age_min=best and best[3])
