"""BDH — campos da onda 2 do site FDH (Eduardo, 12/12 19:32Z): NBA-02, NBA-05, NBA-11 e NBA-04.

Só descreve; não muda projeção, chance, seleção, banca, stakes nem múltipla. Chamado por ops/site_campos.py.

NBA-02  mudanca: para cada jogador (e aposta) cujos minutos ou média mudaram desde a edição anterior do dia, de/para e um motivo
        por regra fixa, nesta ordem: status (o próprio status mudou), desfalque_companheiro (status de um colega mudou),
        escalacao (edição pós-escalação ou mudou o titular previsto/confirmado), mercado (só a linha/odd da aposta mudou), base.
        Substitui o motivo que o site deduzia comparando as edições.
NBA-05  fatores_mercado: componentes por mercado (temporada e últimas 5, dos boxes da base), cada um com o tipo
        (observado, derivado ou proxy). Assistências potenciais e tracking não existem: o aproveitamento dos colegas é proxy.
NBA-11  correlacoes: dependência entre apostas do mesmo jogo (mesmo jogador, assistência × pontos de colega, rebotes de dois
        da mesma rotação, mesmo desfalque), com a frequência conjunta da leitura quando houver. SÓ MARCA: a chance da
        múltipla não muda até a P2 ser validada (Eduardo 12/12).
NBA-04  alerta_retorno (experimental): colega que estava fora nos últimos jogos e volta, quando o jogador produziu acima do
        normal sem ele. Só alerta; não mexe na projeção.
"""
from __future__ import annotations

import re
from pathlib import Path

MK = ("pts", "reb", "ast", "fg3m")
RUIM = ("out", "doubtful", "questionable", "inativo")
RET = dict(janela=5, min_faltas=2, colega_min=20.0, min_jogos=3, ganho_min=0.10)   # NBA-04 (limiares fixados na criação)
REL_LIFT = 0.10                                                                      # NBA-11: |lift encolhido − 1| relevante


def _r(x, d=1):
    try:
        return None if x is None or x != x else round(float(x), d)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ NBA-02
def edicao_anterior(day_dir, target, stamp):
    """D da última página ENXUTO do dia antes desta (manhã, T-60, T-30, T-15 ou pós-escalação)."""
    import site_contrato as SC
    fs = []
    for f in Path(day_dir).glob(f"BDH_{target}_*_ENXUTO_*.html"):
        m = re.search(r"_([A-Z0-9]+)_ENXUTO_(\d{8}T\d{6}Z)\.html$", f.name)
        if m and m.group(1) not in ("RADAR", "PREVIA", "POSJOGO") and m.group(2) < stamp:
            fs.append((m.group(2), f))
    for _, f in sorted(fs, reverse=True):
        try:
            D, _, _ = SC.read_D(f.read_text(encoding="utf-8"))
            return D
        except (ValueError, OSError):
            continue
    return None


def _proj(x):
    return {k: _r((x.get("m") or {}).get(k, {}).get("v3")) for k in MK}


def aplicar_mudanca(D, prev, mode):
    if not prev:
        return 0
    ed0 = f"{prev.get('meta', {}).get('kind', '')} · {prev.get('meta', {}).get('gen', '')}".strip(" ·")
    P = {(x.get("n"), x.get("t")): x for x in prev.get("search", [])}
    started = {f"{g['away']} @ {g['home']}" for g in D.get("games", []) if g.get("started")}
    by_team = {}
    for x in D.get("search", []):
        by_team.setdefault(x.get("t"), []).append(x)

    def status_mudou(x, y):
        return (x.get("s") or "available") != (y.get("s") or "available")

    def motivo(x, y):
        if status_mudou(x, y):
            return "status", f"status {y.get('s') or 'available'} → {x.get('s') or 'available'}"
        col = [c for c in by_team.get(x.get("t"), []) if c.get("n") != x.get("n") and (c.get("n"), c.get("t")) in P
               and status_mudou(c, P[(c.get("n"), c.get("t"))])]
        if col:
            return "desfalque_companheiro", "; ".join(f"{c['n']}: {P[(c['n'], c['t'])].get('s') or 'available'} → {c.get('s') or 'available'}"
                                                      for c in col[:3])
        d0, d1 = (y.get("disp") or {}), (x.get("disp") or {})
        if mode == "POSESC" or (d0.get("titular_previsto"), d0.get("titular_confirmado")) != (d1.get("titular_previsto"), d1.get("titular_confirmado")):
            return "escalacao", "escalação da NBA (titulares)"
        return "base", "base ou boletim atualizado sem mudança de status no time"

    n = 0
    for x in D.get("search", []):
        x.pop("mudanca", None)
        y = P.get((x.get("n"), x.get("t")))
        if x.get("g") in started or y is None:
            continue
        a, b = _proj(y), _proj(x)
        dm = _r(y.get("mn")) != _r(x.get("mn"))
        dk = {k: dict(de=a[k], para=b[k]) for k in MK if a[k] != b[k]}
        if dm or dk:
            mt, det = motivo(x, y)
            x["mudanca"] = dict(de_edicao=ed0, de_min=_r(y.get("mn")), para_min=_r(x.get("mn")), mercados=dk, motivo=mt, detalhe=det)
            n += 1
    PK = {}
    for g in prev.get("games", []):
        for pk in g.get("picks", []):
            PK[(pk.get("n"), pk.get("m"), str(pk.get("side", "")).lower())] = pk
    S = {(x.get("n"), x.get("t")): x for x in D.get("search", [])}
    for g in D.get("games", []):
        if g.get("started"):
            continue
        for pk in g.get("picks", []):
            pk.pop("mudanca", None)
            q = PK.get((pk.get("n"), pk.get("m"), str(pk.get("side", "")).lower()))
            if q is None:
                continue
            x = S.get((pk.get("n"), pk.get("t"))) or {}
            mx = x.get("mudanca")
            proj = mx and (pk.get("m") in mx["mercados"] or mx["de_min"] != mx["para_min"])
            linha = (q.get("line"), q.get("odd")) != (pk.get("line"), pk.get("odd"))
            if not proj and not linha:
                continue
            pk["mudanca"] = dict(de_edicao=ed0, de_linha=q.get("line"), para_linha=pk.get("line"), de_odd=q.get("odd"), para_odd=pk.get("odd"),
                                 de_media=(mx or {}).get("mercados", {}).get(pk.get("m"), {}).get("de") if proj else _r(q.get("v3")),
                                 para_media=(mx or {}).get("mercados", {}).get(pk.get("m"), {}).get("para") if proj else _r(pk.get("v3")),
                                 de_min=(mx or {}).get("de_min") if proj else _r(q.get("mn")),
                                 para_min=(mx or {}).get("para_min") if proj else _r(pk.get("mn")),
                                 motivo=mx["motivo"] if proj else "mercado",
                                 detalhe=mx["detalhe"] if proj else "só a linha ou a odd mudou")
    return n


# ------------------------------------------------------------------ NBA-05
def _base(p, target):
    import pandas as pd
    p = p.copy()
    p.columns = p.columns.str.lower()
    p["game_date"] = pd.to_datetime(p.game_date).dt.tz_localize(None).dt.normalize()
    p = p[p.game_date < pd.Timestamp(target)]
    if "season_label" in p:
        p = p[p.season_label == p.season_label.max()]
    if "minutes_numeric" not in p and "min" in p:
        p["minutes_numeric"] = p["min"].astype(float)
    return p


def _comp(g, f, n=5):
    """(temporada, últimas n) de uma função por jogo agregada."""
    g = g.sort_values("game_date")
    return _r(f(g)), _r(f(g.tail(n)))


def _ids(D, p, names=None):
    """{(nome, time): player_id} por nome exato da base (nunca aproximado); nomes ambíguos ficam de fora."""
    import report_game as rg
    out, amb = {}, set()
    nomes = names
    if nomes is None and "player_name" not in p:
        try:
            nomes, _ = rg.load_registry()
        except Exception:   # noqa: BLE001
            nomes = {}
    last = p.sort_values("game_date").drop_duplicates("player_id", keep="last")
    for r in last.itertuples():
        nm = nomes.get(int(r.player_id)) if nomes else getattr(r, "player_name", None)
        if not nm:
            continue
        k = (str(nm), rg.ABBR.get(int(r.team_id)))
        if k in out and out[k] != int(r.player_id):
            amb.add(k)
        out[k] = int(r.player_id)
    for k in amb:
        out.pop(k, None)
    return out


def fatores(p, t, pid, m, mn_proj, v3):
    me = p[p.player_id == pid]
    me = me[me.minutes_numeric > 0]
    if me.empty:
        return None
    tm = t.rename(columns={c: f"t_{c}" for c in t.columns if c not in ("game_id", "team_id")})
    j = me.merge(tm, on=["game_id", "team_id"], how="left")
    per36 = lambda c: (lambda g: 36 * g[c].sum() / g.minutes_numeric.sum() if g.minutes_numeric.sum() else None)   # noqa: E731
    mean = lambda c: (lambda g: g[c].mean())   # noqa: E731

    def item(f, tipo, proj=None):
        a, b = _comp(j, f)
        return dict(temporada=a, recente=b, projetado=_r(proj), tipo=tipo)
    F = dict(minutos=item(mean("minutes_numeric"), "observado", mn_proj))
    if m == "pts":
        F.update(fga=item(mean("fga"), "observado"), fta=item(mean("fta"), "observado"),
                 uso=item(lambda g: 36 * (g.fga + 0.44 * g.fta + g.tov).sum() / g.minutes_numeric.sum(), "proxy"),
                 ts=item(lambda g: 100 * g.pts.sum() / (2 * (g.fga + 0.44 * g.fta).sum()) if (g.fga + g.fta).sum() else None, "derivado"))
    elif m == "reb":
        F.update(reb36=item(per36("reb"), "derivado"), oreb=item(mean("oreb"), "observado"), dreb=item(mean("dreb"), "observado"))
        if "t_reb" in j:
            F["parcela_time"] = item(lambda g: 100 * g.reb.sum() / g.t_reb.sum() if g.t_reb.sum() else None, "derivado")
        if "t_fga" in j and "t_fgm" in j:
            F["oportunidades"] = item(lambda g: (g.t_fga - g.t_fgm).mean(), "proxy")   # arremessos errados do próprio time
    elif m == "ast":
        F.update(ast36=item(per36("ast"), "derivado"))
        if "t_fgm" in j:
            F["aproveitamento_colegas"] = item(lambda g: 100 * (g.t_fgm - g.fgm).sum() / (g.t_fga - g.fga).sum()
                                               if (g.t_fga - g.fga).sum() else None, "proxy")
    elif m == "fg3m":
        F.update(fg3a=item(mean("fg3a"), "observado"), fg3a36=item(per36("fg3a"), "derivado"),
                 fg3_pct=item(lambda g: 100 * g.fg3m.sum() / g.fg3a.sum() if g.fg3a.sum() else None, "derivado"))
    F["n_jogos"] = int(len(j))
    F["projecao_mercado"] = _r(v3)
    return F


def aplicar_fatores(D, p, t, target):
    if p is None:
        return 0
    p = _base(p, target)
    t = _base(t, target) if t is not None else None
    ids = _ids(D, p)
    n = 0
    for g in D.get("games", []):
        if g.get("started"):
            continue
        for pk in g.get("picks", []):
            pid = ids.get((pk.get("n"), pk.get("t")))
            F = fatores(p, t if t is not None else p.iloc[0:0], pid, pk.get("m"), pk.get("mn"), pk.get("v3")) if pid else None
            pk["fatores_mercado"] = F
            if F and pk.get("m") == "fg3m":
                F["defesa"] = dict(rank=pk.get("rank") or [], tipo="proxy")
            n += F is not None
    return n


# ------------------------------------------------------------------ NBA-11
def _tipo(a, b, mesmo_time):
    if a.get("n") == b.get("n"):
        return "mesmo_jogador"
    fa = {f.get("jogador") for f in ((a.get("redist") or {}).get("fora") or [])}
    fb = {f.get("jogador") for f in ((b.get("redist") or {}).get("fora") or [])}
    if fa & fb:
        return "mesmo_desfalque"
    if mesmo_time and {a.get("m"), b.get("m")} == {"ast", "pts"}:
        return "ast_pts_colega"
    if mesmo_time and a.get("m") == b.get("m") == "reb":
        return "reb_mesma_rotacao"
    return None


def aplicar_correlacoes(D):
    n = 0
    for g in D.get("games", []):
        if g.get("started"):
            continue
        P = g.get("picks", [])
        comb = {}
        for c in g.get("combinadas") or []:
            a, b = c.get("pernas", [{}, {}])[:2]
            k = frozenset([(a.get("jogador"), a.get("mk"), a.get("lado"), a.get("linha")), (b.get("jogador"), b.get("mk"), b.get("lado"), b.get("linha"))])
            comb[k] = c
        for pk in P:
            out = []
            for q in P:
                if q is pk:
                    continue
                tp = _tipo(pk, q, pk.get("t") == q.get("t"))
                c = comb.get(frozenset([(pk.get("n"), pk.get("m"), pk.get("side"), pk.get("line")), (q.get("n"), q.get("m"), q.get("side"), q.get("line"))]))
                lift = (c or {}).get("lift_encolhido")
                if tp is None and not (lift and abs(lift - 1) >= REL_LIFT):
                    continue
                out.append(dict(com=f"{q.get('n')} {q.get('m')} {q.get('side')} {q.get('line')}", tipo=tp or "frequencia_conjunta",
                                conjunta=(c or {}).get("chance_conjunta"), independente=(c or {}).get("chance_independente"),
                                lift=lift, n=(c or {}).get("n_juntos")))
            pk["correlacoes"] = out
            n += bool(out)
    U = D.get("multi")
    if isinstance(U, dict):
        for m in (U.get("multis") or []) + (U.get("multis_retiradas") or []):
            jogos = [l.get("game") for l in m.get("legs") or []]
            mesmo = len(set(jogos)) < len(jogos)
            m["correlacao"] = "pernas do mesmo jogo" if mesmo else "nenhuma relevante"
            m["chance_ajustada_correlacao"] = None     # a chance da múltipla não muda até a P2 ser validada
    return n


# ------------------------------------------------------------------ NBA-04
def aplicar_retorno(D, p, target):
    if p is None:
        return 0
    p = _base(p, target)
    ids = _ids(D, p)
    S = {(x.get("n"), x.get("t")): x for x in D.get("search", [])}
    n = 0
    for g in D.get("games", []):
        if g.get("started"):
            continue
        for pk in g.get("picks", []):
            pk.pop("alerta_retorno", None)
            pid, tm = ids.get((pk.get("n"), pk.get("t"))), pk.get("t")
            if not pid:
                continue
            me = p[p.player_id == pid]
            if me.empty:
                continue
            tid = int(me.sort_values("game_date").team_id.iloc[-1])
            tg = p[p.team_id == tid]
            jogos = sorted(tg.game_id.unique(), key=lambda x: tg[tg.game_id == x].game_date.iloc[0])
            ult = set(jogos[-RET["janela"]:])
            met = pk.get("m")
            alertas = []
            for (cn, ct), c in S.items():
                if ct != tm or cn == pk.get("n") or (c.get("s") or "available") in RUIM:
                    continue
                cid = ids.get((cn, ct))
                if not cid:
                    continue
                cg = tg[(tg.player_id == cid) & (tg.minutes_numeric > 0)]
                if cg.empty or cg.minutes_numeric.mean() < RET["colega_min"]:
                    continue
                faltou = ult - set(cg.game_id)
                if len(faltou) < RET["min_faltas"]:
                    continue
                mj = me[me.minutes_numeric > 0]
                sem, com = mj[~mj.game_id.isin(cg.game_id)], mj[mj.game_id.isin(cg.game_id)]
                if len(sem) < RET["min_jogos"] or len(com) < RET["min_jogos"]:
                    continue
                a, b = float(sem[met].mean()), float(com[met].mean())
                if b > 0 and (a - b) / b >= RET["ganho_min"]:
                    alertas.append(dict(quem=cn, jogos_sem=int(len(sem)), jogos_com=int(len(com)), faltou_ultimos=int(len(faltou)),
                                        prod_sem=_r(a), prod_com=_r(b), metrica=met, experimental=True))
            if alertas:
                pk["alerta_retorno"] = alertas
                n += 1
    return n


def aplicar(D, nome, day_dir=None, target=None, mode=None, stamp=None, players=None, teams=None):
    import pandas as pd
    out = {}
    if day_dir and target and stamp:
        out["mudanca"] = aplicar_mudanca(D, edicao_anterior(day_dir, target, stamp), mode)
    out["correlacoes"] = aplicar_correlacoes(D)
    p = pd.read_parquet(players) if isinstance(players, (str, Path)) else players
    t = pd.read_parquet(teams) if isinstance(teams, (str, Path)) else teams
    if p is not None and target:
        out["fatores_mercado"] = aplicar_fatores(D, p, t, target)
        out["alerta_retorno"] = aplicar_retorno(D, p, target)
    return out
