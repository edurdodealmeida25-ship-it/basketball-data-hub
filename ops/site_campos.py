"""BDH — campos da onda 1 do site FDH (pedido do Eduardo de 12/12, pontos NBA-13, 01, 09, 10 e 07; aprovado 19:23Z).

Só EXPÕE no objeto D o que a operação já calcula ou já coletou nesta edição. Não muda projeção, chance, seleção, banca, stakes
nem múltipla. Chamado por ops/site_contrato.py (último passo sobre o ENXUTO), com a pasta do dia.

NBA-13  meta.edicao (nome estável) e meta.experimental (T-15).
NBA-01  disp em cada aposta e em cada jogador da busca: status do boletim, horário do boletim, titular previsto/confirmado
        (escalações da NBA que o agente de disponibilidade já baixa), inativo; restrição de minutos e chance de jogar ficam
        null (sem fonte gratuita estruturada). revisao {motivo, desde} pela regra congelada do agente de disponibilidade
        (níveis rebaixar/retirar, ou atenção por quinteto ou colega com mudança nova desde a manhã).
NBA-09  cobertura da casa oficial (Betano/bet365, coleta odds-api.net da edição): ok, coleta_pendente, falha_fornecedor,
        nao_aberto, jogador_sem_linha, sem_correspondencia, suspenso, expirada; cobertura_casa e coleta_utc.
NBA-10  escada_casa [{linha, over, casa_over, under, casa_under}] e linha_principal (Betano) em cada aposta.
NBA-07  head.roteiro por jogo (handicap/total da SportsGameOdds já mostrados, saldo por 100 posses, ritmo, risco de placar
        elástico descritivo, back-to-back e dias de descanso) e depende_jogo_disputado em cada aposta. Descritivo; não entra
        na projeção (roteiro suspenso como preditor desde 06/12).
Casamento de jogador por nome exato + time (nunca aproximado); sem casamento = null.
"""
from __future__ import annotations

import gzip
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDICAO = {"PRELIMINAR": "manha", "T60": "t60", "T30": "t30", "T15": "t15", "POSESC": "posesc", "PREVIA": "previa_d1", "RADAR": "radar_d2",
          "POSJOGO": "posjogo"}
EXPERIMENTAL = {"t15"}
DISP_CFG = json.loads((HERE / "disponibilidade.json").read_text(encoding="utf-8"))
LEIT_CFG = json.loads((HERE / "leitura.json").read_text(encoding="utf-8"))
INTEL_CFG = json.loads((HERE / "intel" / "params.json").read_text(encoding="utf-8"))
STALE_MIN = INTEL_CFG["market"]["stale_minutes"]          # mesma idade máxima de cotação da INTEL
SALDO_ELASTICO = 8.0                                       # o mesmo corte do texto "risco de placar elástico" (matchup_decision)
METRIC = {"player points": "pts", "player rebounds": "reb", "player assists": "ast", "player threes": "fg3m", "player 3pt field goals": "fg3m"}
BOOKS = ("betano", "bet365")
LABEL = dict(betano="Betano", bet365="bet365")
MATCH_MIN = 45
RUIM = ("out", "doubtful", "questionable", "inativo")


def _stamp(p):
    m = re.search(r"_(\d{8}T\d{6}Z)\.", Path(str(p)).name)
    return m.group(1) if m else ""


def _key(nome):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s)).strip()


def _arquivo(day_dir, target, mode, tipo, stamp, ext):
    """Arquivo da mesma edição (mesmo carimbo) ou o último do modo até o carimbo da página."""
    if not day_dir:
        return None
    day_dir = Path(day_dir)
    fs = sorted(day_dir.glob(f"BDH_{target}_{mode}_{tipo}_*.{ext}"), key=_stamp)
    same = [f for f in fs if _stamp(f) == stamp]
    if same:
        return same[-1]
    if stamp:   # mesma execução: os passos depois do ENXUTO (disponibilidade, mercado) gravam com carimbo até ~15 min depois
        lim = (datetime.strptime(stamp, "%Y%m%dT%H%M%SZ") + timedelta(minutes=15)).strftime("%Y%m%dT%H%M%SZ")
        fs = [f for f in fs if _stamp(f) <= lim]
    return fs[-1] if fs else None


# ------------------------------------------------------------------ NBA-13
def edicao(D, mode):
    m = D.setdefault("meta", {})
    m["edicao"] = EDICAO.get(mode or "", m.get("edicao"))
    m["experimental"] = m.get("edicao") in EXPERIMENTAL


# ------------------------------------------------------------------ NBA-01
def _escalacao(raw):
    """{(time, nome normalizado): (titular?, inativo?)} e {time: (status, coletado_utc)} das escalações da NBA."""
    jog, times = {}, {}
    if not raw or not raw.get("ok"):
        return jog, times
    for g in (raw.get("dados") or {}).get("games", []):
        for side in ("homeTeam", "awayTeam"):
            t = g.get(side) or {}
            ab = t.get("teamAbbreviation")
            ps = t.get("players") or []
            st = {str(p.get("lineupStatus") or "") for p in ps}
            status = "Confirmed" if "Confirmed" in st else ("Expected" if "Expected" in st else None)
            times[ab] = (status, raw.get("coletado_utc"))
            for p in ps:
                nm = p.get("playerName") or f"{p.get('firstName', '')} {p.get('lastName', '')}"
                inat = str(p.get("rosterStatus") or "").lower() == "inactive"
                jog[(ab, _key(nm))] = (bool(p.get("position")) and not inat, inat)
    return jog, times


def _boletim_et(day_dir, target, mode, stamp):
    f = _arquivo(day_dir, target, mode, "DISPONIBILIDADE", stamp, "csv")
    if not f:
        return None, None
    import csv
    with open(f, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return (rows[0].get("boletim_et") or None, rows[0].get("gerado_utc") or None) if rows else (None, None)


def disp_jogador(x, jog, times, bol_et):
    t = x.get("t")
    st = x.get("s") or "available"
    tit, inat = jog.get((t, _key(x.get("n"))), (None, False))
    status, col = times.get(t, (None, None))
    if status and tit is None:
        tit = False                       # o time tem escalação e o jogador não está entre os titulares
    return dict(status=st, boletim_et=bol_et, inativo=bool(inat),
                titular_previsto=tit if status == "Expected" else (tit if status == "Confirmed" else None),
                titular_confirmado=tit if status == "Confirmed" else None,
                escalacao_status=status, escalacao_utc=col,
                restricao_min=None, chance_jogar=None, fonte_restricao="indisponivel")


def revisao(pk, x, search_time, desde):
    """Regra congelada do agente de disponibilidade (ops/disponibilidade.json): rebaixar/retirar, ou atenção quando o motivo é
    o quinteto ou um colega importante com mudança nova desde a manhã. Provável e boletim não enviado não bastam."""
    d = pk.get("disp") or {}
    mot = []
    st = "inativo" if d.get("inativo") else d.get("status")
    if st in DISP_CFG["retirar_status"]:
        mot.append(f"jogador {st}")
    elif st in DISP_CFG["rebaixar_status"]:
        mot.append("jogador em dúvida")
    v3 = pk.get("mn") if pk.get("mn") is not None else (x or {}).get("mn")
    if v3 is not None and v3 >= DISP_CFG["titular_min_v3"] and d.get("escalacao_status") and d.get("titular_previsto") is False:
        mot.append(f"projeta {v3:.0f} min, mas está fora do quinteto {'confirmado' if d['escalacao_status'] == 'Confirmed' else 'esperado'}")
    for c in search_time:
        if c.get("n") == pk.get("n") or (c.get("mn") or 0) < DISP_CFG["colega_min_v3"]:
            continue
        s, s0 = c.get("s"), c.get("s0")
        if s in RUIM and s0 is not None and s0 not in RUIM:
            mot.append(f"colega {c['n']}: {s} (novo desde a manhã)")
    return dict(motivo="; ".join(mot), desde=desde) if mot else None


def aplicar_disp(D, day_dir, target, mode, stamp):
    raw = None
    f = _arquivo(day_dir, target, mode, "ESCALACAO", stamp, "json")
    if f:
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            raw = None
    jog, times = _escalacao(raw)
    bol_et, gerado = _boletim_et(day_dir, target, mode, stamp)
    started = {f"{g['away']} @ {g['home']}" for g in D.get("games", []) if g.get("started")}
    S = {}
    for x in D.get("search", []):
        if x.get("g") in started:
            continue
        x["disp"] = disp_jogador(x, jog, times, bol_et)
        S[(x.get("n"), x.get("t"))] = x
    n = 0
    for g in D.get("games", []):
        if g.get("started"):
            continue
        for pk in g.get("picks", []):
            x = S.get((pk.get("n"), pk.get("t")))
            pk["disp"] = x["disp"] if x else disp_jogador(dict(n=pk.get("n"), t=pk.get("t")), jog, times, bol_et)
            time_ = [c for c in S.values() if c.get("t") == pk.get("t")]
            desde = (pk["disp"].get("escalacao_utc") if pk["disp"].get("escalacao_status") else None) or gerado
            pk["revisao"] = revisao(pk, x, time_, desde)
            n += 1
    return dict(escalacao=bool(raw and raw.get("ok")), boletim_et=bol_et, apostas=n)


# ------------------------------------------------------------------ NBA-09 e NBA-10
def tabela_casas(snaps):
    """(evento, casa, jogador, métrica) → {(lado, linha): (odd, disponível, source_ts)}; inclui as indisponíveis (suspenso)."""
    t, com_props = {}, set()
    for eid, body in (snaps or {}).items():
        for i in (body or {}).get("items") or []:
            m = METRIC.get(str(i.get("metric", "")).lower())
            if not m or i.get("bookmaker") not in BOOKS:
                continue
            try:
                side, val = str(i["line"]).split()
                val, side = float(val), side.lower()
                odd = float(i["odds"]) if i.get("odds") not in (None, "") else None
            except (KeyError, ValueError, TypeError):
                continue
            if side not in ("over", "under"):
                continue
            if side == "under" and i["bookmaker"] == "bet365":
                continue                                  # bet365 só vale no Over (regra de 12/12)
            com_props.add(str(eid))
            k = (str(eid), i["bookmaker"], _key(i.get("player_name") or i.get("selection_name") or ""), m)
            t.setdefault(k, {})[(side, val)] = (odd, i.get("is_available") is not False and odd is not None, i.get("source_ts"))
    return t, com_props


def _evento(evs, start):
    if start is None:
        return None
    for ev in evs or []:
        try:
            st = datetime.fromtimestamp(int(ev["start_time"]), tz=timezone.utc)
        except (KeyError, TypeError, ValueError):
            continue
        if abs(st - start) <= timedelta(minutes=MATCH_MIN) and set(BOOKS) & set((ev.get("bookmakers") or {}).keys()):
            return ev
    return None


def _ts(x):
    try:
        return datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def cobertura(pk, start, raw, T, com_props):
    """(código, escada_casa, linha_principal)."""
    if raw is None:
        return "coleta_pendente", None, None
    calls = raw.get("calls") or []
    if any(c.get("path") == "events" and c.get("http") != 200 for c in calls):
        return "falha_fornecedor", None, None
    if not calls and raw.get("note"):
        return "coleta_pendente", None, None          # teto de créditos: nada consultado
    ev = _evento(raw.get("events"), start)
    if ev is None:
        return "nao_aberto", None, None
    eid = str(ev["event_id"])
    snaps = raw.get("snapshots") or {}
    if eid not in snaps:
        falhou = any(c.get("path") == f"events/{eid}/odds/snapshot" and c.get("http") != 200 for c in calls)
        return ("falha_fornecedor" if falhou else "coleta_pendente"), None, None
    if eid not in com_props:
        return "nao_aberto", None, None
    pkey, m = _key(pk.get("n")), pk.get("m")
    bk = {b: T.get((eid, b, pkey, m)) for b in BOOKS}
    if not any(bk.values()):
        return "jogador_sem_linha", None, None
    lines = sorted({L for d in bk.values() if d for (_, L) in d})
    escada = []
    for L in lines:
        row = dict(linha=L, over=None, casa_over=None, under=None, casa_under=None)
        for b, d in bk.items():
            for sd in ("over", "under"):
                v = (d or {}).get((sd, L))
                if v and v[1] and (row[sd] is None or v[0] > row[sd]):
                    row[sd], row[f"casa_{sd}"] = v[0], LABEL[b]
        escada.append(row)
    bet = bk.get("betano") or {}
    both = sorted(v for (s, v) in bet if s == "under" and ("over", v) in bet)
    principal = None if not both else both[len(both) // 2]
    sd, L = ("over" if str(pk.get("side", "")).lower().startswith(("over", "mais")) else "under"), float(pk.get("line"))
    exatos = [d[(sd, L)] for d in bk.values() if d and (sd, L) in d]
    if not exatos:
        return "sem_correspondencia", escada, principal
    vivos = [v for v in exatos if v[1]]
    if not vivos:
        return "suspenso", escada, principal
    col = _ts(raw.get("fetched_at_utc"))
    idades = [(col - _ts(v[2])).total_seconds() / 60 for v in vivos if col and _ts(v[2])]
    if idades and min(idades) > STALE_MIN:
        return "expirada", escada, principal
    return "ok", escada, principal


def aplicar_cobertura(D, day_dir, target, mode, stamp, tip_utc):
    raw, f = None, _arquivo(day_dir, target, mode, "ODDSBR_RAW", stamp, "json.gz")
    if f:
        try:
            raw = json.loads(gzip.decompress(f.read_bytes()))
        except (OSError, ValueError):
            raw = dict(calls=[dict(path="events", http=-1)])
    T, com = tabela_casas((raw or {}).get("snapshots"))
    col = (raw or {}).get("fetched_at_utc")
    cont = {}
    for g in D.get("games", []):
        if g.get("started"):
            continue
        start = tip_utc(D.get("meta", {}).get("data_jogo") or target, g.get("tip", ""))
        for pk in g.get("picks", []):
            c, esc, princ = cobertura(pk, start, raw, T, com)
            pk.update(cobertura=c, cobertura_casa="Betano/bet365", coleta_utc=col, escada_casa=esc, linha_principal=princ)
            cont[c] = cont.get(c, 0) + 1
    return dict(arquivo=f.name if f else None, codigos=cont)


# ------------------------------------------------------------------ NBA-07
_HCP = re.compile(r"Handicap:\s*([A-Z]{2,4})\s*([+\-−]?\d+(?:,\d+)?)")
_TOT = re.compile(r"Total de pontos:\s*(\d+(?:,\d+)?)")
_QDO = re.compile(r"SportsGameOdds,\s*(\d{1,2}h\d{2})")
_SALDO = re.compile(r"saldo por 100 posses da temporada, ([A-Z]{2,4}) leva vantagem de ([\d,]+) pontos")
_RITMO = re.compile(r"Ritmo esperado de ([\d,]+) posses por equipe \(faixa 80% ([\d,]+)–([\d,]+)\)")


def _f(s):
    return float(str(s).replace(",", ".").replace("−", "-"))


def descanso(teams, target):
    """{sigla: dias de descanso} pelo último jogo de cada time antes da data (base de times da operação)."""
    if teams is None:
        return {}
    import pandas as pd
    import report_game as rg
    t = pd.read_parquet(teams) if isinstance(teams, (str, Path)) else teams.copy()
    t.columns = t.columns.str.lower()
    t["game_date"] = pd.to_datetime(t.game_date).dt.tz_localize(None).dt.normalize()
    t = t[t.game_date < pd.Timestamp(target)]
    last = t.groupby("team_id").game_date.max()
    return {rg.ABBR.get(int(k)): int((pd.Timestamp(target) - v).days - 1) for k, v in last.items()}


def roteiro(g, rest):
    h = g.get("head") or {}
    od, ctx = h.get("godds") or "", h.get("ctx") or []
    r = dict(spread=None, favorito=None, total=None, fonte_odds=None, coleta_odds=None, saldo100=None, lider_saldo=None,
             ritmo=None, ritmo_faixa80=None, risco_blowout=None, b2b={}, descanso_dias={}, descritivo=True)
    m = _HCP.search(od)
    if m:
        v = _f(m.group(2))
        r["spread"] = abs(v)
        r["favorito"] = m.group(1) if v < 0 else next((t for t in (g.get("away"), g.get("home")) if t != m.group(1)), None)
    m = _TOT.search(od)
    if m:
        r["total"] = _f(m.group(1))
    if r["spread"] is not None or r["total"] is not None:
        r["fonte_odds"] = "SportsGameOdds (consenso das casas)"
        mq = _QDO.search(od)
        r["coleta_odds"] = mq.group(1) if mq else None
    for c in ctx:
        m = _SALDO.search(c)
        if m:
            r["lider_saldo"], r["saldo100"] = m.group(1), _f(m.group(2))
        m = _RITMO.search(c)
        if m:
            r["ritmo"], r["ritmo_faixa80"] = _f(m.group(1)), [_f(m.group(2)), _f(m.group(3))]
    he = LEIT_CFG["roteiro"]["handicap_elastico"]
    if r["spread"] is not None and r["spread"] >= he:
        r["risco_blowout"] = "alto"
    elif (r["saldo100"] or 0) >= SALDO_ELASTICO or (r["spread"] is not None and r["spread"] >= he - 3):
        r["risco_blowout"] = "medio"
    elif r["spread"] is not None or r["saldo100"] is not None:
        r["risco_blowout"] = "baixo"
    texto = " ".join(ctx)
    for t in (g.get("away"), g.get("home")):
        if t in rest:
            r["descanso_dias"][t] = rest[t]
            r["b2b"][t] = rest[t] == 0
        else:
            r["b2b"][t] = True if re.search(rf"\b{t}\b[^.]*back-to-back", texto) else None
    return r


def aplicar_roteiro(D, rest):
    n = 0
    for g in D.get("games", []):
        r = roteiro(g, rest)
        g.setdefault("head", {})["roteiro"] = r
        for pk in g.get("picks", []):
            over = str(pk.get("side", "")).lower().startswith(("over", "mais"))
            pk["depende_jogo_disputado"] = bool(over and (pk.get("mn") or 0) >= DISP_CFG["titular_min_v3"]
                                                and r["risco_blowout"] in ("medio", "alto"))
            n += pk["depende_jogo_disputado"]
    return dict(depende_jogo_disputado=n)


def aplicar(D, nome, day_dir=None, teams=None, players=None):
    import sys
    sys.path.insert(0, str(HERE))
    from ui.lean import tip_utc
    m = re.search(r"BDH_(\d{4}-\d{2}-\d{2})_([A-Z0-9]+)_", Path(str(nome)).name)
    target, mode = (m.group(1), m.group(2)) if m else (D.get("meta", {}).get("data_jogo"), None)
    stamp = _stamp(nome)
    edicao(D, mode)
    out = dict(edicao=D["meta"].get("edicao"))
    if mode in ("RADAR", "PREVIA"):
        out["roteiro"] = aplicar_roteiro(D, {})
        return out
    try:
        rest = descanso(teams, target) if teams is not None else {}
    except Exception as ex:   # noqa: BLE001
        print("::warning::site_campos: descanso", repr(ex))
        rest = {}
    out["roteiro"] = aplicar_roteiro(D, rest)
    if day_dir:
        out["disp"] = aplicar_disp(D, day_dir, target, mode, stamp)
        out["cobertura"] = aplicar_cobertura(D, day_dir, target, mode, stamp, tip_utc)
    try:   # onda 2 (Eduardo 12/12 19:32Z): mudanca, fatores_mercado, correlacoes, alerta_retorno
        import site_onda2 as O2
        out["onda2"] = O2.aplicar(D, nome, day_dir=day_dir, target=target, mode=mode, stamp=stamp, players=players, teams=teams)
    except Exception as ex:   # noqa: BLE001
        print("::warning::site_campos: onda 2", repr(ex))
    if day_dir:
        try:   # onda 3 / NBA-03 (Eduardo 12/12 19:32Z): promovidos a titular, sempre experimental, da sombra E1 da edição
            import site_promovidos as SP
            out["promovidos"] = SP.aplicar(D, day_dir, target, stamp, players=players)
        except Exception as ex:   # noqa: BLE001
            print("::warning::site_campos: promovidos", repr(ex))
    return out
