"""BDH — múltipla da manhã e linha cedo × linha de fechamento (pedido do Eduardo, 03/12/2026).

Só seleção e contabilidade DEPOIS do modelo: nada aqui entra no V3 nem no V7.1 (congelados em c75efdd). As odds das casas
servem para escolher e auditar, nunca para projetar. Regra congelada em ops/multipla.json (hash gravado em cada linha).

Manhã (relatório das 07h30, modo PRELIMINAR):
  1. Uma coleta de odds de todos os jogos do dia na SportsGameOdds (BDH_<d>_PRELIMINAR_ODDSMANHA_<stamp>.json). O nome é
     diferente de *_ODDS_RAW_* de propósito: a linha de fechamento da A1/A2 e das sombras continua vindo só do T-60/T-30.
  2. Pernas candidatas: para cada casa, jogador, métrica, lado e linha (só linhas x,5), a chance do V7.1 na MESMA linha da casa
     (distribuição congelada, v71_dist.csv). A perna entra se:
       - preço real (A1): a odd da casa paga a odd mínima do modelo (1 ÷ chance) ou mais;
       - vantagem sobre a casa (A2): chance do modelo acima da probabilidade da casa sem margem (mesma casa, mesma linha);
       - chance ≥ 55% e odd da casa ≥ 1,30;
       - jogador fora do boletim (ou disponível); 'provável' entra com aviso; colega de time importante em dúvida vira aviso.
  3. Múltipla: uma perna por jogo, todas na mesma casa (é assim que o bilhete existe), ordenadas sem aviso primeiro e depois
     pela chance. Dupla = 2 primeiras, tripla = 3 primeiras.
     Chance da múltipla = produto das chances (jogos diferentes tratados como independentes; hipótese, não fato).
     A margem da casa se acumula: a odd paga é o produto das odds, e cada perna já traz a margem dela.
  4. Grava BDH_<d>_PRELIMINAR_MULTIPLA_<stamp>.csv (pernas e candidatas) e .json (para o relatório enxuto), uma vez por dia,
     antes do primeiro jogo; e BDH_<d>_PRELIMINAR_MERCADO_MANHA_<stamp>.csv (todo mercado casado com projeção, lado do modelo)
     para a conferência da linha cedo.

Auditoria (manhã seguinte, routine.py como-foi):
  - múltipla: perna a perna na linha da casa; perna de quem não jogou fica anulada (a odd sai do produto);
    ops/multipla_resultado.csv, uma vez por rodada;
  - linha cedo × fechamento (CLV): para cada perna, candidata, leitura final e mercado no lado do modelo, compara a linha e a odd
    da manhã (ou, sem coleta da manhã, a abertura que a própria fonte informa) com a última coleta antes do jogo;
    ops/clv_avaliacao.csv, uma vez por rodada.

Uso (pré-jogo, na raiz do checkout do motor):
  python ops_src/ops/multipla.py manha --rec-dir <registro> --out <pasta do dia> --dist v71_dist.csv --ledger records/ops/odds_usage.csv
"""
import argparse
import hashlib
import html
import json
import math
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import book_audit as BA  # noqa: E402
import odds_compare as OC  # noqa: E402

CFG_PATH = HERE / "multipla.json"
CFG = json.loads(CFG_PATH.read_text())
SP = ZoneInfo("America/Sao_Paulo")
STAT = BA.STAT
ML = BA.ML
MULTI_LEDGER = ("ops", "multipla_resultado.csv")
CLV_LEDGER = ("ops", "clv_avaliacao.csv")
e = lambda x: html.escape(str(x))   # noqa: E731


def params_hash():
    return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()[:12]


def odd_min(c):
    return math.ceil(100 / c) / 100 if c and c > 0 else np.nan


def clean(x):
    """Para JSON: NaN vira null e tipos do numpy viram nativos."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if x is pd.NA or x is None:
        return None
    return x


def side_prob(odd, odd_opp):
    """Probabilidade do lado sem a margem, com as duas odds da mesma casa na mesma linha."""
    if not (odd and odd_opp) or not (np.isfinite(odd) and np.isfinite(odd_opp)):
        return np.nan
    return (1 / odd) / (1 / odd + 1 / odd_opp)


# ------------------------------------------------------------------ leitura das coletas
def parse_raw(path):
    """Uma coleta (JSON gravado pelo BDH). Devolve (consenso, ofertas):
    consenso = linha principal de cada jogador/métrica (bookOverUnder) com odds over/under e a abertura informada pela fonte;
    ofertas  = cada casa, lado e linha com a odd do lado e a do lado oposto na mesma casa e linha."""
    d = json.loads(Path(path).read_text())
    ft = BA._utc(d.get("fetched_at_utc"))
    cons, offs = [], []
    for ev in d.get("data") or []:
        st = (ev.get("status") or {}).get("startsAt")
        if not st:
            continue
        st = BA._utc(st)
        pl, O = ev.get("players") or {}, ev.get("odds") or {}
        for o in O.values():
            if (o.get("betTypeID") != "ou" or o.get("periodID") != "game" or o.get("statID") not in STAT
                    or o.get("sideID") != "over" or o.get("statEntityID") not in pl):
                continue
            p = pl[o["statEntityID"]]
            nm = p.get("name") or f"{p.get('firstName', '')} {p.get('lastName', '')}".strip()
            u = O.get(o.get("opposingOddID")) or {}
            base = dict(event=ev.get("eventID"), start=st, fetched=ft, raw_file=Path(path).name, name=nm, key=OC.name_key(nm), metric=STAT[o["statID"]])
            cons.append(dict(base, line=pd.to_numeric(o.get("bookOverUnder"), errors="coerce"),
                             odd_over=OC.american_to_decimal(o.get("bookOdds")), odd_under=OC.american_to_decimal(u.get("bookOdds")),
                             open_line=pd.to_numeric(o.get("openBookOverUnder"), errors="coerce"),
                             open_over=OC.american_to_decimal(o.get("openBookOdds")), open_under=OC.american_to_decimal(u.get("openBookOdds"))))
            ub = u.get("byBookmaker") or {}
            for bk, b in (o.get("byBookmaker") or {}).items():
                for side, mine, opp in (("Over", b, ub.get(bk) or {}), ("Under", ub.get(bk) or {}, b)):
                    if mine.get("available") is False:
                        continue
                    L = pd.to_numeric(mine.get("overUnder"), errors="coerce")
                    dec = OC.american_to_decimal(mine.get("odds"))
                    if not np.isfinite(L) or dec is None:
                        continue
                    Lo = pd.to_numeric(opp.get("overUnder"), errors="coerce")
                    do = OC.american_to_decimal(opp.get("odds")) if opp.get("available") is not False and Lo == L else None
                    offs.append(dict(base, book=bk, side=side, line=float(L), odd=dec, odd_opp=do if do else np.nan, updated=mine.get("lastUpdatedAt")))
    return pd.DataFrame(cons), pd.DataFrame(offs)


def closing(day_dir, files=None):
    """Linha de fechamento: por evento, jogador e métrica, a última coleta T-60/T-30 (*_ODDS_RAW_*) antes do início."""
    fs = files if files is not None else sorted(Path(day_dir).glob("BDH_*_ODDS_RAW_*.json"))
    parts = []
    for f in fs:
        try:
            c, _ = parse_raw(f)
        except Exception:   # noqa: BLE001
            continue
        if len(c):
            parts.append(c[c.fetched < c.start])
    if not parts:
        return pd.DataFrame()
    m = pd.concat(parts, ignore_index=True)
    return m.sort_values("fetched").groupby(["event", "key", "metric"]).tail(1).reset_index(drop=True)


def early(day_dir):
    """Linha cedo: a coleta da manhã (a primeira válida do dia) se existir; senão, a abertura que a fonte informa no fechamento."""
    fs = sorted(Path(day_dir).glob("BDH_*_PRELIMINAR_ODDSMANHA_*.json"))
    for f in fs:
        c, _ = parse_raw(f)
        if len(c):
            c = c[c.fetched < c.start]
            return c.assign(fonte_cedo="manha"), f.name
    c = closing(day_dir)
    if c.empty:
        return c, None
    c = c.assign(line=c.open_line, odd_over=c.open_over, odd_under=c.open_under, fonte_cedo="abertura")
    return c[c.line.notna()], "abertura informada pela fonte"


# ------------------------------------------------------------------ pernas e múltipla (manhã)
def _dist_index(dist):
    if dist is None or len(dist) == 0:
        return {}
    idx = {}
    for r in dist.itertuples():
        if not getattr(r, "p_over", None) or not isinstance(r.p_over, str):
            continue
        idx[(int(r.player_id), r.metric)] = (np.array(json.loads(r.p_over), dtype=float), float(r.mean))
    return idx


def chance_at(probs, L, side):
    """Chance do lado na linha L (x,5), lida da grade congelada do V7.1 (linhas 0,5 a 60,5)."""
    if probs is None or not np.isfinite(L) or L % 1 != 0.5 or L < 0.5 or L > 60.5:
        return np.nan
    po = float(probs[int(L - 0.5)])
    return po if side == "Over" else 1 - po


def info_frame(proj, names, classes=None):
    """Quem é quem: nome (registro por ID; sem ele, o arquivo de classes), time, jogo e horário."""
    x = proj.copy()
    x["player"] = x.player_id.map(names) if names else np.nan
    if classes is not None and len(classes):
        c = classes.drop_duplicates("player_id").set_index("player_id")
        x["player"] = x.player.fillna(x.player_id.map(c.player))
        x["team"] = x.player_id.map(c.team)
        gm = classes.drop_duplicates("game_id").set_index("game_id").game
        x["game"] = x.game_id.map(gm)
    for col in ("team", "game"):
        if col not in x:
            x[col] = np.nan
    x["start"] = pd.to_datetime(x.start_utc, utc=True, format="mixed")
    x["tip"] = x.start.dt.tz_convert(SP).dt.strftime("%Hh%M")
    return x[x.player.notna()].copy()


def teammate_risk(proj):
    """Aviso por time: colega com V3 ≥ colega_v3_min em dúvida, fora ou questionável no boletim."""
    D = CFG["disponibilidade"]
    r = proj[(proj.v3_min.fillna(0) >= D["colega_v3_min"]) & proj.status.isin(D["colega_status_risco"])]
    out = {}
    for t, g in r.groupby("team_id"):
        out[int(t)] = g
    return out


def candidates(offers, info, dist, now, status_col="status"):
    """Pernas que passam pela regra congelada. info = info_frame (uma linha por jogador projetado)."""
    P, D = CFG["perna"], CFG["disponibilidade"]
    if offers is None or offers.empty or info.empty:
        return pd.DataFrame()
    probs = _dist_index(dist)
    risk = teammate_risk(info)
    by_key = {}
    for r in info.itertuples():
        by_key.setdefault(OC.name_key(r.player), []).append(r)
    rows = []
    for o in offers[offers.metric.isin(P["metricas"])].itertuples():
        cand = [r for r in by_key.get(o.key, []) if abs((r.start - o.start).total_seconds()) <= 45 * 60]
        if not cand:
            continue
        r = cand[0]
        if r.start <= now:
            continue
        st = str(getattr(r, status_col) or "unverified")
        if st not in D["status_ok"] + D["status_aviso"]:
            continue
        pr = probs.get((int(r.player_id), o.metric))
        if pr is None:
            continue
        if P["so_linhas_meias"] and o.line % 1 != 0.5:
            continue
        c = chance_at(pr[0], o.line, o.side)
        pc_ = side_prob(o.odd, o.odd_opp)
        if not np.isfinite(c) or not np.isfinite(pc_):
            continue
        om = odd_min(c)
        avisos = []
        if st in D["status_aviso"]:
            avisos.append(f"{r.player} está como provável no boletim")
        tm = risk.get(int(r.team_id))
        if tm is not None:
            tm = tm[tm.player_id != r.player_id]
            if len(tm):
                avisos.append("colega importante no boletim: " + ", ".join(f"{a} ({b})" for a, b in zip(tm.player.fillna(tm.player_id.astype(str)), tm.status)))
        rows.append(dict(game_id=r.game_id, game=r.game, tip=r.tip, start_utc=r.start.isoformat(), player_id=int(r.player_id), player=r.player,
                         team=r.team, team_id=int(r.team_id), metric=o.metric, side=o.side, line=o.line, book=o.book, odd=o.odd, odd_opp=o.odd_opp,
                         chance=round(c, 4), odd_min=om, prob_casa=round(pc_, 4), vantagem_pp=round(100 * (c - pc_), 1), ev=round(o.odd * c - 1, 4),
                         v71_mean=pr[1], status_boletim=st, avisos=" | ".join(avisos), coleta_utc=o.fetched.isoformat(), atualizada_casa=o.updated))
    C = pd.DataFrame(rows)
    if C.empty:
        return C
    ok = (C.chance >= P["chance_min"]) & (C.odd >= P["odd_min_casa"]) & (C.vantagem_pp > 100 * P["vantagem_min_pp"])
    if P["exige_vale"]:
        ok &= C.odd >= C.odd_min
    C = C[ok].copy()
    C["aviso"] = C.avisos.str.len() > 0
    return C.sort_values(["aviso", "chance"], ascending=[True, False]).reset_index(drop=True)


def _pack(L, nome, mid):
    ch, pcs, od = float(np.prod(L.chance)), float(np.prod(L.prob_casa)), float(np.prod(L.odd))
    return dict(id=mid, nome=nome, book=L.book.iloc[0], odd=round(od, 2), chance=round(ch, 4), prob_casa=round(pcs, 4), odd_min=odd_min(ch),
                odd_justa_casa=round(1 / pcs, 2), margem=round(1 - od * pcs, 4), ev_bdh=round(od * ch - 1, 4), ev_casa=round(od * pcs - 1, 4),
                legs=L.to_dict("records"))


def build(C):
    """Múltiplas da mesma casa, uma perna por jogo. Devolve lista (dupla, tripla quando houver)."""
    if C is None or C.empty:
        return []
    best = None
    for bk, g in C.groupby("book"):
        pool = g.sort_values(["aviso", "chance"], ascending=[True, False]).drop_duplicates("game_id").head(max(CFG["multipla"]["tamanhos"]))
        if len(pool) < min(CFG["multipla"]["tamanhos"]):
            continue
        score = (len(pool), -int(pool.aviso.sum()), float(np.prod(pool.odd * pool.chance)))
        if best is None or score > best[0]:
            best = (score, pool)
    if best is None:
        return []
    pool = best[1].reset_index(drop=True)
    out = []
    for n in CFG["multipla"]["tamanhos"]:
        if len(pool) >= n:
            out.append(_pack(pool.head(n), {2: "Dupla", 3: "Tripla"}.get(n, f"{n} pernas"), {2: "D", 3: "T"}.get(n, str(n))))
    return out


def market_frame(cons, info, dist, now):
    """Todo mercado da manhã casado com projeção válida, com o lado do modelo (média do V7.1 × linha) e a chance desse lado."""
    if cons is None or cons.empty or info.empty:
        return pd.DataFrame()
    probs = _dist_index(dist)
    by_key = {}
    for r in info.itertuples():
        by_key.setdefault(OC.name_key(r.player), []).append(r)
    rows = []
    for c in cons.itertuples():
        cand = [r for r in by_key.get(c.key, []) if abs((r.start - c.start).total_seconds()) <= 45 * 60]
        if not cand or not np.isfinite(c.line) or cand[0].start <= now:
            continue
        r = cand[0]
        pr = probs.get((int(r.player_id), c.metric))
        mean = pr[1] if pr else np.nan
        side = None if not np.isfinite(mean) or mean == c.line else ("Over" if mean > c.line else "Under")
        rows.append(dict(game_id=r.game_id, game=r.game, tip=r.tip, start_utc=r.start.isoformat(), player_id=int(r.player_id), player=r.player, team=r.team,
                         metric=c.metric, line=float(c.line), odd_over=c.odd_over, odd_under=c.odd_under, v71_mean=mean, side=side,
                         chance=chance_at(pr[0], c.line, side) if pr and side else np.nan, coleta_utc=c.fetched.isoformat()))
    return pd.DataFrame(rows)


def snapshot(out, rec_dir, ledger, target, now, key=None, raw_json=None):
    """Coleta da manhã: no máximo max_coletas_manha por dia; a segunda só se a primeira cobriu menos que cobertura_min_refazer
    dos jogos com mercado de jogador. Respeita o teto diário e deixa reserva no mensal para o T-60/T-30."""
    B = CFG["orcamento"]
    prev = sorted(Path(out).glob(f"BDH_{target}_PRELIMINAR_ODDSMANHA_*.json"))
    fx = pd.read_csv(Path(rec_dir) / "fixtures.csv", dtype={"game_id": str})
    fx["start"] = pd.to_datetime(fx.start_utc, utc=True, format="mixed")
    fx = fx[fx.start > now]
    if fx.empty:
        return None, "sem jogos por começar"
    if prev:
        c, _ = parse_raw(prev[-1])
        cov = c.event.nunique() / max(len(fx), 1) if len(c) else 0.0
        if len(prev) >= B["max_coletas_manha"] or cov >= B["cobertura_min_refazer"]:
            return prev[0], "coleta da manhã já feita"
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    f = Path(out) / f"BDH_{target}_PRELIMINAR_ODDSMANHA_{stamp}.json"
    if raw_json:
        body = json.loads(Path(raw_json).read_text())
        f.write_text(json.dumps(dict(body, fetched_at_utc=body.get("fetched_at_utc", now.isoformat())), ensure_ascii=False), encoding="utf-8")
        return f, "teste"
    if not key:
        return None, "segredo SPORTSGAMEODDS_API_KEY ausente"
    n = len(fx)
    day, month = OC.budget(Path(ledger), now)
    if day + n > OC.DAY_CAP or month + n > OC.MONTH_CAP - B["reserva_mensal_objetos"]:
        return None, f"orçamento: hoje {day}/{OC.DAY_CAP}, 30 dias {month}/{OC.MONTH_CAP} (reserva {B['reserva_mensal_objetos']} para o T-60/T-30)"
    code, params, body = OC.fetch_events(key, (fx.start.min() - pd.Timedelta(minutes=5)).isoformat(), (fx.start.max() + pd.Timedelta(minutes=5)).isoformat(), n + 2)
    ok = code == 200 and body.get("success", True)
    events = (body.get("data") or []) if ok else None
    OC.log_usage(Path(ledger), dict(fetched_at_utc=now.isoformat(), run_id=os.environ.get("GITHUB_RUN_ID", "local"), mode="PRELIMINAR", http=code, requests=1,
                                    objects=max(1, len(events or [])), games_requested=n))
    if events is None:
        return None, f"falha ao buscar odds (HTTP {code})"
    f.write_text(json.dumps(dict(source="SportsGameOdds /v2/events", fetched_at_utc=now.isoformat(), http=code, params=params,
                                 note="coleta da manhã (múltipla e linha cedo); pós-modelo, nunca usada pelo motor", **body), ensure_ascii=False), encoding="utf-8")
    return f, "coletada"


def record(out, target, raw, info, dist, now):
    """Monta e grava a múltipla e o mercado da manhã a partir da coleta. Uma vez por dia (a primeira com pernas)."""
    out = Path(out)
    done = sorted(out.glob(f"BDH_{target}_PRELIMINAR_MULTIPLA_*.json"))
    for f in done:
        j = json.loads(f.read_text())
        if j.get("multis"):
            return f, j
    cons, offs = parse_raw(raw)
    C = candidates(offs, info, dist, now)
    multis = build(C)
    X = market_frame(cons, info, dist, now)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    meta = dict(record_type="MULTIPLA_MANHA", target_date=target, generated_at_utc=now.isoformat(), raw_file=Path(raw).name,
                param_version=CFG["versao"], param_hash=params_hash(), engine_note="pós-modelo; nada entra no motor")
    parts = []
    for m in multis:
        L = pd.DataFrame(m["legs"]).assign(escopo="multipla", multi_id=m["id"], multi_odd=m["odd"], multi_chance=m["chance"],
                                            multi_prob_casa=m["prob_casa"], multi_odd_min=m["odd_min"], multi_margem=m["margem"])
        parts.append(L)
    if len(C):
        parts.append(C.assign(escopo="candidata"))
    R = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["escopo"])
    for k, v in reversed(list(meta.items())):
        R.insert(0, k, v)
    R.to_csv(out / f"BDH_{target}_PRELIMINAR_MULTIPLA_{stamp}.csv", index=False)
    if len(X):
        for k, v in reversed(list(meta.items())):
            X.insert(0, k, v)
        X.to_csv(out / f"BDH_{target}_PRELIMINAR_MERCADO_MANHA_{stamp}.csv", index=False)
    n_games = len({g for g in info.game_id[info.start > now]}) if len(info) else 0
    j = dict(gerada_utc=now.isoformat(), gerada=pd.Timestamp(now).tz_convert(SP).strftime("%d/%m %Hh%M"),
             coleta=pd.Timestamp(cons.fetched.iloc[0]).tz_convert(SP).strftime("%Hh%M") if len(cons) else None,
             jogos=n_games, jogos_com_props=int(cons.event.nunique()) if len(cons) else 0, candidatas=int(len(C)),
             candidatas_lista=C.head(12).to_dict("records") if len(C) else [], multis=multis, versao=CFG["versao"], hash=params_hash(),
             regra=dict(chance_min=CFG["perna"]["chance_min"], odd_min_casa=CFG["perna"]["odd_min_casa"]))
    jf = out / f"BDH_{target}_PRELIMINAR_MULTIPLA_{stamp}.json"
    jf.write_text(json.dumps(clean(j), ensure_ascii=False), encoding="utf-8")
    return jf, j


# ------------------------------------------------------------------ auditoria (manhã seguinte)
def official_file(day_dir):
    """A múltipla oficial do dia: o primeiro arquivo com múltipla (gravado antes do primeiro jogo); sem nenhuma, o primeiro do dia."""
    fs = sorted(Path(day_dir).glob("BDH_*_PRELIMINAR_MULTIPLA_*.csv"))
    for f in fs:
        x = pd.read_csv(f, dtype={"game_id": str})
        if "escopo" in x and (x.escopo == "multipla").any():
            return f, x
    return (fs[0], pd.read_csv(fs[0], dtype={"game_id": str})) if fs else (None, pd.DataFrame())


def official_json(day_dir):
    """O JSON que o relatório enxuto mostra: o da múltipla oficial; sem múltipla, o mais recente (diz por que não houve)."""
    fs = sorted(Path(day_dir).glob("BDH_*_PRELIMINAR_MULTIPLA_*.json"))
    for f in fs:
        if json.loads(f.read_text()).get("multis"):
            return f
    return fs[-1] if fs else None


def _real(act, pid, metric):
    a = act[(act.player_id == int(pid)) & (act.minutes_numeric.fillna(0) > 0)]
    return float(a.iloc[0][metric]) if len(a) else np.nan


def grade_multis(X, act, day):
    """Uma linha por múltipla: pernas que valeram, anuladas (não jogou), resultado e retorno de 1 unidade."""
    M = X[X.escopo == "multipla"].copy() if len(X) else X
    if M.empty or act is None or act.empty:
        return pd.DataFrame()
    a = act.copy()
    a["player_id"] = pd.to_numeric(a.player_id).astype("int64")
    M["real"] = [_real(a, p, m) for p, m in zip(M.player_id, M.metric)]
    M["perna"] = np.where(M.real.isna(), "anulada", np.where(np.where(M.side == "Over", M.real > M.line, M.real < M.line), "bateu", "não bateu"))
    rows = []
    for mid, g in M.groupby("multi_id", sort=False):
        v = g[g.perna != "anulada"]
        if v.empty:
            res, odd, ch, pcs = "anulada", np.nan, np.nan, np.nan
        else:
            odd, ch, pcs = float(np.prod(v.odd)), float(np.prod(v.chance)), float(np.prod(v.prob_casa))
            res = "bateu" if (v.perna == "bateu").all() else "não bateu"
        rows.append(dict(target_date=day, multi_id=mid, book=g.book.iloc[0], generated_at_utc=g.generated_at_utc.iloc[0], pernas=len(g),
                         pernas_validas=len(v), pernas_bateram=int((g.perna == "bateu").sum()), odd=odd, chance=ch, prob_casa=pcs, resultado=res,
                         retorno=(odd - 1 if res == "bateu" else -1.0 if res == "não bateu" else 0.0),
                         detalhe=" | ".join(f"{r.player} {r.side} {r.line:g} {r.metric}: {'—' if pd.isna(r.real) else f'{r.real:g}'} ({r.perna})" for r in g.itertuples()),
                         param_hash=g.param_hash.iloc[0]))
    return pd.DataFrame(rows)


def clv_rows(day_dir, act, extra=None):
    """Linha cedo × fechamento por grupo. Grupos: pernas da múltipla, candidatas, leituras finais (extra) e mercado no lado do modelo."""
    E, fonte = early(day_dir)
    Cl = closing(day_dir)
    if E.empty or Cl.empty:
        return pd.DataFrame(), fonte
    groups = []
    f, X = official_file(day_dir)
    if len(X):
        for esc, lab in (("multipla", "Pernas da múltipla"), ("candidata", "Pernas candidatas da manhã")):
            g = X[X.escopo == esc]
            if len(g):
                groups.append(g.drop_duplicates(["player_id", "metric", "side"]).assign(grupo=lab))
    mk = sorted(Path(day_dir).glob("BDH_*_PRELIMINAR_MERCADO_MANHA_*.csv"))
    if mk:
        mm = pd.read_csv(mk[0], dtype={"game_id": str})
        mm = mm[mm.side.notna()]
        if len(mm):
            groups.append(mm.assign(grupo="Mercado todo, lado do modelo"))
    else:
        sm = sorted(Path(day_dir).glob("BDH_*_SOMBRA_M_*.csv"))
        if sm:
            import shadow_m as SMm
            R = SMm.final_rows(day_dir)
            if len(R):
                R = R[(R.escopo == "mercado") & R.side.notna()]
                groups.append(R.assign(grupo="Mercado todo, lado do modelo"))
    if extra is not None and len(extra):
        groups.append(extra.assign(grupo="Leituras finais do BDH"))
    if not groups:
        return pd.DataFrame(), fonte
    a = act.copy() if act is not None and len(act) else pd.DataFrame(columns=["player_id", "minutes_numeric"])
    if len(a):
        a["player_id"] = pd.to_numeric(a.player_id).astype("int64")
    ei = {(k, m): r for r in E.itertuples() for k, m in [(r.key, r.metric)]}
    ci = {(k, m): r for r in Cl.itertuples() for k, m in [(r.key, r.metric)]}
    rows = []
    for G in groups:
        for r in G.itertuples():
            k = (OC.name_key(r.player), r.metric)
            ea, cl = ei.get(k), ci.get(k)
            if ea is None or cl is None or not (np.isfinite(ea.line) and np.isfinite(cl.line)):
                continue
            st = BA._utc(r.start_utc)
            if abs((cl.start - st).total_seconds()) > 45 * 60:
                continue
            over = r.side == "Over"
            oe = ea.odd_over if over else ea.odd_under
            oc = cl.odd_over if over else cl.odd_under
            pcl = side_prob(cl.odd_over, cl.odd_under)
            pcl = pcl if over else (1 - pcl if np.isfinite(pcl) else np.nan)
            same = ea.line == cl.line
            real = _real(a, r.player_id, r.metric) if len(a) else np.nan
            def res(L, o):
                if not np.isfinite(real) or not o:
                    return pd.NA, np.nan
                if real == L:
                    return pd.NA, 0.0
                h = real > L if over else real < L
                return h, (o - 1 if h else -1.0)
            hc, rc = res(ea.line, oe)
            hf, rf = res(cl.line, oc)
            rows.append(dict(grupo=r.grupo, fonte_cedo=ea.fonte_cedo, game_id=str(r.game_id), start_utc=st.isoformat(), player_id=int(r.player_id),
                             player=r.player, metric=r.metric, side=r.side, linha_cedo=ea.line, odd_cedo=oe, coleta_cedo_utc=ea.fetched.isoformat(),
                             linha_fech=cl.line, odd_fech=oc, prob_fech=pcl, coleta_fech_utc=cl.fetched.isoformat(),
                             mov_linha=(cl.line - ea.line) * (1 if over else -1), mesma_linha=bool(same),
                             clv_preco=(oe * pcl - 1) if same and oe and np.isfinite(pcl) else np.nan, real=real,
                             acerto_cedo=hc, retorno_cedo=rc, acerto_fech=hf, retorno_fech=rf))
    return pd.DataFrame(rows), fonte


def _append_once(records, rel, day, df):
    f = Path(records).joinpath(*rel)
    old = pd.read_csv(f, dtype={"game_id": str}) if f.exists() else pd.DataFrame()
    if df is None or df.empty or (len(old) and day in set(old.target_date.astype(str))):
        return old
    f.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(f, mode="a", header=not f.exists(), index=False)
    return pd.read_csv(f, dtype={"game_id": str})


def clv_summary(H, n_boot=2000):
    out = []
    for lab in ["Pernas da múltipla", "Pernas candidatas da manhã", "Leituras finais do BDH", "Mercado todo, lado do modelo"]:
        x = H[H.grupo == lab] if len(H) else H
        if x is None or x.empty:
            continue
        x = x.assign(target_date=x.target_date.astype(str))
        s = x[x.mesma_linha.astype(str).str.lower() == "true"]
        r = x[pd.to_numeric(x.retorno_cedo, errors="coerce").notna() & pd.to_numeric(x.retorno_fech, errors="coerce").notna()]
        mv = pd.to_numeric(x.mov_linha, errors="coerce")
        out.append(dict(grupo=lab, n=len(x), rodadas=x.target_date.nunique(), a_favor=float((mv > 0).mean()), contra=float((mv < 0).mean()),
                        mov=float(mv.mean()), mov_ci=BA.boot_games(x.assign(mov_linha=mv), "mov_linha", None, n_boot),
                        n_preco=len(s), clv=float(pd.to_numeric(s.clv_preco, errors="coerce").mean()) if len(s) else np.nan,
                        clv_ci=BA.boot_games(s.assign(clv_preco=pd.to_numeric(s.clv_preco, errors="coerce")), "clv_preco", None, n_boot) if len(s) else (np.nan, np.nan),
                        n_ret=len(r), ret_cedo=float(pd.to_numeric(r.retorno_cedo).mean()) if len(r) else np.nan,
                        ret_fech=float(pd.to_numeric(r.retorno_fech).mean()) if len(r) else np.nan,
                        dif_ci=BA.boot_games(r.assign(retorno_cedo=pd.to_numeric(r.retorno_cedo), retorno_fech=pd.to_numeric(r.retorno_fech)),
                                             "retorno_cedo", "retorno_fech", n_boot) if len(r) else (np.nan, np.nan)))
    return out


EARLY_MIN_LEAD_H = 3.0   # só exibição: coleta "cedo" a menos disso do primeiro jogo ganha aviso (não muda regra nem registro)


def early_note(R):
    """Horário de Brasília da coleta usada como linha cedo na rodada e a antecedência até o primeiro jogo (texto do relatório)."""
    if R is None or len(R) == 0 or "coleta_cedo_utc" not in R or "fonte_cedo" not in R:
        return ""
    m = R[R.fonte_cedo == "manha"]
    if m.empty:
        return ""
    t = pd.to_datetime(m.coleta_cedo_utc, utc=True, format="mixed").min()
    lead = (pd.to_datetime(m.start_utc, utc=True, format="mixed").min() - t).total_seconds() / 3600
    txt = f"Coleta feita às {t.tz_convert(SP):%Hh%M} de Brasília, {BA.n1(lead)} h antes do primeiro jogo."
    if lead < EARLY_MIN_LEAD_H:
        txt += (f" <b>Atenção:</b> a coleta saiu a menos de {EARLY_MIN_LEAD_H:.0f} h do primeiro jogo; nesta rodada o quadro não compara "
                "manhã com fechamento.")
    return txt


def clv_html(S, fontes, day, nota=""):
    C = CFG["clv"]
    H = ["<h2 id='clv'>Linha cedo × linha de fechamento</h2>",
         "<p class='mu'>Pergunta do Eduardo (03/12): vale pegar a linha cedo? Para cada grupo, comparamos a linha e a odd da manhã com a última coleta antes "
         "do jogo (T-60/T-30). <b>Linha a favor</b> = a linha andou depois e a da manhã ficou melhor para o nosso lado (Over: a linha subiu; Under: caiu). "
         "<b>CLV de preço</b> (só quando a linha não mudou) = odd da manhã × probabilidade de fechamento sem margem − 1: positivo quer dizer que a odd da manhã "
         "valia mais do que o mercado acabou pagando. Sem coleta da manhã na rodada, a comparação usa a abertura que a própria fonte informa (marcado).</p>"]
    if fontes:
        H.append(f"<p class='mu'>Rodada de {pd.Timestamp(day):%d/%m}: linha cedo = {e(fontes)}.{' ' + nota if nota else ''}</p>")
    if not S:
        H.append("<p>Sem casos conferidos ainda.</p>")
        return "".join(H)
    trs = []
    for r in S:
        ci = lambda t, mul=1, suf="": f"<span class='mu'>({BA.sg(mul * t[0])}{suf} a {BA.sg(mul * t[1])}{suf})</span>" if np.isfinite(t[0]) else ""   # noqa: E731
        trs.append(f"<tr><td>{e(r['grupo'])}</td><td class='n'>{r['n']} <span class='mu'>/ {r['rodadas']} rod.</span></td>"
                   f"<td class='n'>{BA.pc(r['a_favor'])} / {BA.pc(r['contra'])}</td><td class='n'>{BA.sg(r['mov'], 2)} {ci(r['mov_ci'])}</td>"
                   f"<td class='n'>{r['n_preco']}: {BA.sg(100 * r['clv'])}% {ci(r['clv_ci'], 100, '%')}</td>"
                   f"<td class='n'>{r['n_ret']}: {BA.sg(100 * r['ret_cedo'])}% × {BA.sg(100 * r['ret_fech'])}% {ci(r['dif_ci'], 100, ' p.p.')}</td></tr>")
    H.append("<div class='tw'><table><thead><tr><th>Grupo</th><th class='n'>Casos</th><th class='n'>Linha a favor / contra</th><th class='n'>Movimento médio (IC 90%)</th>"
             "<th class='n'>CLV de preço, mesma linha (IC 90%)</th><th class='n'>Retorno cedo × fechamento (dif. IC 90%)</th></tr></thead>"
             f"<tbody>{''.join(trs)}</tbody></table></div>")
    big = [r for r in S if r["rodadas"] >= C["revisao_min_rodadas"] and r["n"] >= C["revisao_min_casos"]]
    if not big:
        H.append(f"<p><b>Leitura:</b> amostra ainda curta para concluir (régua do projeto: {C['revisao_min_rodadas']} rodadas e {C['revisao_min_casos']} casos). "
                 "Até lá, o número é acompanhamento, não regra.</p>")
    else:
        msg = []
        for r in big:
            lo = r["clv_ci"][0]
            msg.append(f"{r['grupo']}: " + ("pegar cedo deu vantagem de preço (IC acima de zero)" if np.isfinite(lo) and lo > 0
                                             else "sem vantagem comprovada em pegar cedo"))
        H.append("<p><b>Leitura:</b> " + e("; ".join(msg)) + ".</p>")
    return "".join(H)


def multi_html(G, hist, day):
    H = ["<h2 id='multipla'>Múltipla da manhã</h2>",
         "<p class='mu'>Registrada antes do primeiro jogo com a regra congelada (ops/multipla.json). Chance da múltipla = produto das chances das pernas; "
         "a margem da casa se acumula em cada perna. Perna de quem não jogou fica anulada e sai do produto. Retorno em 1 unidade, na odd gravada da casa indicada.</p>"]
    if G is not None and len(G):
        if "generated_at_utc" in G:
            t = pd.to_datetime(G.generated_at_utc, utc=True, format="mixed").min()
            H.append(f"<p class='mu'>Rodada de {pd.Timestamp(day):%d/%m}: registrada às {t.tz_convert(SP):%Hh%M} de Brasília.</p>")
        for r in G.itertuples():
            H.append(f"<p><b>{e(r.multi_id)} · {e(OC.BOOK.get(r.book, r.book))}</b> — {e(r.resultado)} · odd {BA.n1(r.odd, 2)} · chance BDH {BA.pc(r.chance)} "
                     f"· casa sem margem {BA.pc(r.prob_casa)}<br><span class='mu'>{e(r.detalhe)}</span></p>")
    else:
        H.append(f"<p>Rodada de {pd.Timestamp(day):%d/%m}: sem múltipla registrada.</p>")
    v = hist[hist.resultado.isin(["bateu", "não bateu"])] if hist is not None and len(hist) else pd.DataFrame()
    if len(v):
        H.append(f"<p><b>Acumulado:</b> {int((v.resultado == 'bateu').sum())} de {len(v)} múltiplas bateram · esperado pelo BDH {BA.n1(v.chance.sum())} · "
                 f"esperado pela casa sem margem {BA.n1(v.prob_casa.sum())} · retorno médio {BA.sg(100 * v.retorno.mean())}% por unidade "
                 f"em {v.target_date.nunique()} rodada(s).</p>")
    return "".join(H)


def audit_block(records, day, act, no_ledger=False, n_boot=2000):
    """Confere a múltipla e a linha cedo da rodada, grava uma vez por rodada e devolve o HTML (múltipla + CLV)."""
    rec = Path(records)
    day_dir = rec / "reports" / day
    _, X = official_file(day_dir)
    G = grade_multis(X, act, day) if len(X) else pd.DataFrame()
    mh = rec.joinpath(*MULTI_LEDGER)
    hist = pd.read_csv(mh) if mh.exists() else pd.DataFrame()
    if len(G) and not no_ledger:
        hist = _append_once(rec, MULTI_LEDGER, day, G)
    elif len(G):
        hist = pd.concat([hist[hist.target_date.astype(str) != day] if len(hist) else hist, G], ignore_index=True)
    extra = None
    pf = rec.joinpath(*BA.PRICE_LEDGER)
    if pf.exists():
        p = pd.read_csv(pf, dtype={"game_id": str})
        extra = p[p.target_date.astype(str) == day]
    R, fonte = clv_rows(day_dir, act, extra)
    ch = rec.joinpath(*CLV_LEDGER)
    H = pd.read_csv(ch, dtype={"game_id": str}) if ch.exists() else pd.DataFrame()
    if len(R):
        R.insert(0, "target_date", day)
        R["param_hash"] = params_hash()
        if not no_ledger:
            H = _append_once(rec, CLV_LEDGER, day, R)
        else:
            H = pd.concat([H[H.target_date.astype(str) != day] if len(H) else H, R], ignore_index=True)
    return multi_html(G, hist, day) + clv_html(clv_summary(H, n_boot) if len(H) else [], fonte, day, early_note(R))


# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("manha")
    a.add_argument("--rec-dir", required=True); a.add_argument("--out", required=True); a.add_argument("--dist")
    a.add_argument("--ledger", required=True); a.add_argument("--classes"); a.add_argument("--raw-json", help="teste, sem rede")
    a.add_argument("--no-names", action="store_true")
    z = ap.parse_args()
    now = pd.Timestamp.now(tz="UTC")
    rec, out = Path(z.rec_dir), Path(z.out)
    target = json.loads((rec / "manifest.json").read_text())["target_date"]
    raw, why = snapshot(out, rec, z.ledger, target, now, os.environ.get("SPORTSGAMEODDS_API_KEY", "").strip(), z.raw_json)
    if raw is None:
        print(json.dumps(dict(multipla=None, motivo=why), ensure_ascii=False))
        return
    names = {}
    if not z.no_names:
        import report_game as rg
        names = rg.load_registry()[0]
    cls = z.classes or next(iter(sorted(out.glob(f"BDH_{target}_PRELIMINAR_CLASSES_*.csv"))[-1:]), None)
    classes = pd.read_csv(cls, dtype={"game_id": str}) if cls and Path(cls).exists() else None
    proj = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str})
    proj = proj[proj.valid_projection.astype(str).str.lower() == "true"].copy()
    proj["player_id"] = proj.player_id.astype("int64")
    info = info_frame(proj, names, classes)
    dist = pd.read_csv(z.dist, dtype={"game_id": str}) if z.dist and Path(z.dist).exists() else None
    jf, j = record(out, target, raw, info, dist, now)
    print(json.dumps(dict(multipla=str(jf), coleta=why, multis=len(j.get("multis", [])), candidatas=j.get("candidatas"),
                          jogos=j.get("jogos"), jogos_com_props=j.get("jogos_com_props")), ensure_ascii=False))


if __name__ == "__main__":
    main()
