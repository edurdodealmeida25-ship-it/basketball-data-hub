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
    rows = []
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
            pl, O = ev.get("players") or {}, ev.get("odds") or {}
            for o in O.values():
                if (o.get("betTypeID") != "ou" or o.get("periodID") != "game" or o.get("statID") not in STAT
                        or o.get("sideID") != "over" or o.get("statEntityID") not in pl):
                    continue
                p = pl[o["statEntityID"]]
                nm = p.get("name") or f"{p.get('firstName', '')} {p.get('lastName', '')}".strip()
                u = O.get(o.get("opposingOddID")) or {}
                books = []
                ub = u.get("byBookmaker") or {}
                for bk, bo in (o.get("byBookmaker") or {}).items():
                    uo = ub.get(bk) or {}
                    if bo.get("available", True):
                        lo = pd.to_numeric(bo.get("overUnder"), errors="coerce")
                        lu = pd.to_numeric(uo.get("overUnder"), errors="coerce")
                        books.append(dict(book=bk, line=jf(lo, 1), over=american_to_decimal(bo.get("odds")),
                                          under=american_to_decimal(uo.get("odds")) if uo and np.isfinite(lu) and lu == lo else None,
                                          upd=bo.get("lastUpdatedAt"), alt=False))
                    books += alt_lines(bk, bo, uo)
                rows.append(dict(event=ev.get("eventID"), start=_utc(st), fetched=ft, kind=kind, file=Path(f).name, name=nm, key=name_key(nm),
                                 metric=STAT[o["statID"]], line=jf(pd.to_numeric(o.get("bookOverUnder"), errors="coerce"), 1),
                                 over=american_to_decimal(o.get("bookOdds")), under=american_to_decimal(u.get("bookOdds")),
                                 fair_over=american_to_decimal(o.get("fairOdds")), fair_under=american_to_decimal(u.get("fairOdds")),
                                 fair_line=jf(pd.to_numeric(o.get("fairOverUnder"), errors="coerce"), 1),
                                 open_line=jf(pd.to_numeric(o.get("openBookOverUnder"), errors="coerce"), 1), books=books))
    return pd.DataFrame(rows)


def alt_lines(bk, bo, uo):
    """Linhas alternativas da casa (byBookmaker.<casa>.altLines, pedidas com includeAltLines). Under casado pela mesma linha na
    lista alternativa (ou principal) do lado oposto. Formato tolerante: lista de {overUnder, odds, available, lastUpdatedAt}."""
    def _lst(b):
        a = (b or {}).get("altLines") or []
        return list(a.values()) if isinstance(a, dict) else (a if isinstance(a, list) else [])
    U = {}
    for z in _lst(uo) + ([uo] if uo else []):
        ln = pd.to_numeric((z or {}).get("overUnder"), errors="coerce")
        if np.isfinite(ln) and (z or {}).get("available", True) and z.get("odds") is not None:
            U[float(ln)] = american_to_decimal(z.get("odds"))
    main = pd.to_numeric((bo or {}).get("overUnder"), errors="coerce")
    out = []
    for z in _lst(bo):
        ln = pd.to_numeric((z or {}).get("overUnder"), errors="coerce")
        if not np.isfinite(ln) or not z.get("available", True) or z.get("odds") is None or (np.isfinite(main) and ln == main):
            continue
        out.append(dict(book=bk, line=jf(ln, 1), over=american_to_decimal(z.get("odds")), under=U.get(float(ln)),
                        upd=z.get("lastUpdatedAt") or (bo or {}).get("lastUpdatedAt"), alt=True))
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
    books = []
    for b in last.books:
        nv = no_vig(b["over"], b["under"])
        upd_age = None
        if b.get("upd"):
            try:
                upd_age = (last.fetched - _utc(b["upd"])).total_seconds() / 60
            except Exception:   # noqa: BLE001
                upd_age = None
        books.append(dict(b, nv_over=jf(nv, 3), upd_age=jf(upd_age, 0), stale=bool(upd_age is not None and upd_age > T["book_stale_minutes"])))
    main = last.line
    # melhor preço por linha e lado em TODAS as capturas do dia até agora (a mais recente de cada casa × linha vale);
    # linha que só existiu numa captura anterior fica marcada (in_last = False)
    hist = {}
    for cap in caps.itertuples():
        for b in cap.books:
            if b["line"] is None:
                continue
            hist[(b["book"], b["line"])] = dict(b, fetched=cap.fetched)
    last_lines = {b["line"] for b in books if b["line"] is not None}
    lines = sorted({k[1] for k in hist} | ({main} if main is not None else set()))
    same = [b for b in books if b["line"] == main and b["nv_over"] is not None]
    nv_cons = jf(float(np.median([b["nv_over"] for b in same])), 3) if same else jf(no_vig(last.over, last.under), 3)
    vals = np.asarray(x["vals"], float)
    ladder = []
    for L in lines:
        s = H.level_stats(vals, L)
        s10, s5 = H.level_stats(vals[-10:], L), H.level_stats(vals[-5:], L)
        pv, pp = (None, None)
        if dist_p is not None:
            import dossier as DS
            pv, pp = DS.v71_prob(dict(p=dist_p), L)
        bk = [b for b in books if b["line"] == L]
        hb = [v for (bn, ln), v in hist.items() if ln == L]
        bo = max((b for b in hb if b.get("over")), key=lambda b: (b["over"], b["fetched"]), default=None)
        bu = max((b for b in hb if b.get("under")), key=lambda b: (b["under"], b["fetched"]), default=None)
        ladder.append(dict(L=L, main=bool(L == main), in_last=bool(L in last_lines or L == main), n=s["n"], over=s["over"], under=s["under"], push=s["push"],
                           f_over=s["f_over"], f10=s10["f_over"], f5=s5["f_over"], v71_over=jf(pv, 3), v71_push=jf(pp, 3),
                           books=sorted({v["book"] for v in hb}), best_over=bo and bo["over"], best_over_book=bo and bo["book"],
                           best_over_utc=bo and bo["fetched"].isoformat(), best_under=bu and bu["under"], best_under_book=bu and bu["book"],
                           best_under_utc=bu and bu["fetched"].isoformat(),
                           eval_over=line_eval(s["f_over"], s10["f_over"]), eval_under=line_eval(None if s["f_over"] is None else 1 - s["f_over"],
                                                                                                  None if s10["f_over"] is None else 1 - s10["f_over"]),
                           dist_over=_dist((x.get("curve") or {}).get("over_level"), L), dist_under=_dist((x.get("curve") or {}).get("under_level"), L),
                           ctx_today=ctx_at(x, L),
                           nv_over=jf(float(np.median([b["nv_over"] for b in bk if b["nv_over"] is not None])), 3) if any(b["nv_over"] is not None for b in bk) else None))
    mv = None
    if len(caps) > 1:
        mv = dict(first_utc=first.fetched.isoformat(), first_kind=KIND[first.kind], first_line=first.line, first_over=first.over, first_under=first.under,
                  last_line=main, d_line=jf((main or 0) - (first.line or 0), 1) if main is not None and first.line is not None else None,
                  d_nv=jf((no_vig(last.over, last.under) or np.nan) - (no_vig(first.over, first.under) or np.nan), 3), n_caps=int(len(caps)))
    spread = jf(float(np.std([b["line"] for b in books if b["line"] is not None and not b.get("alt")] or [np.nan])), 2) if books else None
    origin = origin_view(x, main, books, ladder, mv)
    return dict(available=True, event=last.event, name_src=last["name"], capture_utc=last.fetched.isoformat(), capture_kind=KIND[last.kind], file=last.file,
                age_min=jf(age, 0), age_ref_utc=edition_utc.isoformat(), stale=bool(age > T["stale_minutes"]), line=main, over=last.over, under=last.under,
                fair_over=getattr(last, "fair_over", None), fair_under=getattr(last, "fair_under", None), fair_line=getattr(last, "fair_line", None),
                n_caps=int(len(caps)), origin=origin,
                nv_over=nv_cons, raw_over=jf(1 / last.over, 3) if last.over else None, raw_under=jf(1 / last.under, 3) if last.under else None,
                margin=jf((1 / last.over + 1 / last.under) - 1, 3) if last.over and last.under else None,
                first_capture_line=first.line, sgo_first_line=last.open_line, movement=mv, books=books, ladder=ladder,
                n_books=len({b["book"] for b in books if not b.get("alt")}), books_same_line=len([b for b in books if b["line"] == main and not b.get("alt")]),
                n_alt=len([b for b in books if b.get("alt")]), line_sd=spread,
                note="‘Primeira captura’ = primeira coleta gravada pelo BDH (não é a abertura oficial). Sem margem só com os dois lados da mesma casa na mesma linha. "
                     "Odd de consenso = referência da fonte (bookOdds), não é preço de casa; odd justa = fairOdds da fonte; melhor preço = maior odd registrada "
                     "por uma casa naquela linha e lado, com casa e horário. Plano gratuito: a fonte omite parte das odds das casas e não traz escadas alternativas.")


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
        o["movimento_sem_margem"] = mv.get("d_nv")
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
    odd_side = mk.get("over") if over else mk.get("under")
    div = jf(v71_side - p_house, 3) if v71_side is not None and p_house is not None else None
    W = x["identity"]["windows"]
    S, L5 = W["temporada"] or {}, W["L5"] or {}
    req = ("sem histórico" if f is None else "habitual" if f >= 0.65 else ("dependente de contexto" if f >= 0.35 else "atípica"))
    chase = None
    if S.get("med") is not None and L5.get("mean") is not None and S.get("mean"):
        rel = (L5["mean"] - S["mean"]) / max(S["mean"], 1)
        if abs(rel) >= 0.15:
            chase = abs(L - L5["mean"]) < abs(L - S["med"])
    offered = [z for z in mk["ladder"] if level is not None and ((over and z["L"] <= level) or ((not over) and z["L"] >= level))]
    pw_hist = None if f is None else f * (1 - push / max(r.get("n") or 1, 1))
    scen = []
    if f is not None:
        n = r.get("n") or 0
        pp = push / n if n else 0
        scen.append(dict(src="frequência histórica (temporada)", p=jf(f * (1 - pp), 3), push=jf(pp, 3), odd_eq=breakeven(f * (1 - pp), pp)))
    if v71_side is not None:
        scen.append(dict(src="V7.1 (distribuição congelada)", p=jf(v71_side, 3), push=r.get("v71_push"), odd_eq=breakeven(v71_side, r.get("v71_push") or 0)))
    if p_house is not None:
        scen.append(dict(src="casa sem margem (consenso)", p=jf(p_house, 3), push=None, odd_eq=jf(1 / p_house, 2) if p_house else None))
    A = {}
    A["18"] = (f"Sim: {len(offered)} linha(s) dentro do nível esportivo ({', '.join(str(z['L']) for z in offered)})." if offered else
               f"Não: a casa não oferece linha {'≤' if over else '≥'} {level} neste momento." if level is not None else "Sem nível esportivo para comparar.")
    A["19"] = f"Linha {L}: exige produção {req} para {side} (histórico {('—' if f is None else f'{100 * f:.0f}%')} em {r.get('n', 0)} jogos; devoluções {push})."
    A["20"] = ("Linha mais perto do L5 do que da mediana da temporada, com fase recente ≥ 15% diferente: possível reação à fase recente." if chase else
               "Linha mais perto da mediana da temporada do que do L5." if chase is False else "Sem fase recente marcada (diferença L5 × temporada < 15%).")
    A["21"] = (f"V7.1 {100 * v71_side:.0f}% × casa sem margem {100 * p_house:.0f}% ({100 * div:+.0f} p.p.)." if div is not None else
               "Sem V7.1 ou sem os dois lados da casa para medir a divergência.") + " Divergência não é vantagem."
    A["22"] = (f"{mk['books_same_line']} de {mk['n_books']} casas na linha {L} (desvio das linhas {mk['line_sd']}); captura {mk['capture_kind']} há {mk['age_min']} min"
               + (" — DESATUALIZADA" if mk["stale"] else "") + (f"; {sum(1 for b in mk['books'] if b['stale'])} casa(s) sem atualização recente" if any(b["stale"] for b in mk["books"]) else "") + ".")
    best = None
    for z in offered:
        o_ = z["best_over"] if over else z["best_under"]
        if o_ and (best is None or (over and z["L"] < best[0]) or ((not over) and z["L"] > best[0])):
            best = (z["L"], o_)
    A["23"] = (f"Acompanhar {side} {best[0]} a {best[1]} (melhor preço gravado entre as casas). Cenários de equilíbrio: " +
               "; ".join(f"{s['src']} → odd {s['odd_eq']}" for s in scen) + "." if best else "Nenhuma linha/preço dentro do nível esportivo merece acompanhamento agora.")
    A["24"] = ("Invalida: mudança de linha para fora do nível, cotação desatualizada, mudança de disponibilidade/escalação, ou preço abaixo do equilíbrio do cenário escolhido.")
    return dict(available=True, line=L, f_hist=jf(f, 3), push=push, requirement=req, p_house=jf(p_house, 3), v71=jf(v71_side, 3), div_pp=div, odd=odd_side,
                stale=mk["stale"], chase_recent=chase, offered=[z["L"] for z in offered], scenarios=scen, best=best, answers=A, pw_hist=jf(pw_hist, 3))
