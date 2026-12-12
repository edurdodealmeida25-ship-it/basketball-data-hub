"""BDH — preço das casas brasileiras (Betano e bet365) pela odds-api.net, PÓS-MODELO (Eduardo, 12/12/2026).

Decisão do Eduardo (12/12, depois do teste de cobertura):
  1. Casa: Betano. bet365 só no Over e só quando o degrau corresponde exatamente à linha ("20+ pontos" = mais de 19,5; a API
     já entrega o degrau como 'over 19.5'). Entre as duas vale a que pagar mais; a coluna `casa` registra qual foi.
  2. Regra A1 com linha exata: só vira seleção se a Betano ou a bet365 pagarem a odd mínima na MESMA linha e no MESMO lado.
  3. Cortadas por preço = "leitura sem preço na casa", com o preço da Betano e o da SportsGameOdds lado a lado.
  4. A SportsGameOdds segue gravada em paralelo (o que ela selecionaria) para a comparação de ~2 semanas.
  5. Prévia D+1 não é cortada: só registramos a que horas as linhas de D+1 aparecem na Betano (subcomando `abertura`).
  6. Pós-escalação: nova busca do preço no T-15 (registro e auditoria; a seleção oficial segue a pré-escalação).

Nada daqui entra no motor. Linhas e odds das casas só são comparadas depois que as seleções já foram gravadas.

Plano Starter: 50 mil créditos/mês, 60 req/min; 1 requisição = 1 crédito (medido em 12/12, independe do tamanho).
Por execução: 1 consulta de eventos + 1 snapshot por jogo. Teto diário e mensal no livro-caixa ops/oddsbr_usage.csv.
A chave vem só da variável ODDS_API_NET_KEY, vai no cabeçalho X-API-Key e nunca é impressa.

Uso:
  python ops/odds_br.py coletar  --out <pasta do dia> --mode T60 --ledger records/ops/oddsbr_usage.csv [--newer daily.log] [--raw-json f]
  python ops/odds_br.py abertura --records records --target <d> --ledger records/ops/oddsbr_usage.csv
"""
import argparse
import gzip
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from odds_compare import name_key  # noqa: E402

API = "https://api.odds-api.net/v1"
SP = ZoneInfo("America/Sao_Paulo")
BOOKS = ("betano", "bet365")            # casas onde o Eduardo aposta (decidem a A1)
REF = ("pinnacle",)                     # só referência (linha principal com odd sem margem); nunca decide
LABEL = dict(betano="Betano", bet365="bet365", pinnacle="Pinnacle")
METRIC = {"player points": "pts", "player rebounds": "reb", "player assists": "ast",
          "player threes": "fg3m", "player 3pt field goals": "fg3m"}
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
DAY_CAP = int(os.environ.get("ODDSBR_DAY_CAP", "600"))
MONTH_CAP = int(os.environ.get("ODDSBR_MONTH_CAP", "40000"))   # plano: 50 mil; reserva de 10 mil para testes e imprevistos
# Odd mínima ajustada pelo mercado (Eduardo 12/12, SÓ REGISTRO PARALELO; a seleção oficial segue com a odd mínima do motor).
# chance ajustada = PESO × chance do motor + (1 − PESO) × chance do mercado; odd mínima ajustada = max(PISO, 1 ÷ chance ajustada).
# Peso de partida 0,5; revisão só depois de ~2 semanas de auditoria (o peso que deixar o esperado mais perto do real).
AJ_PESO = 0.5
AJ_PISO = 1.30
MATCH_MIN = 45                                                   # evento da casa até 45 min do horário do nosso jogo


def e(x):
    return html.escape(str(x))


# ------------------------------------------------------------------ orçamento
def budget(ledger, now):
    if not ledger.exists():
        return 0, 0
    lg = pd.read_csv(ledger)
    if lg.empty:
        return 0, 0
    t = pd.to_datetime(lg.fetched_at_utc, utc=True)
    return int(lg.credits[t.dt.date == now.date()].sum()), int(lg.credits[t > now - pd.Timedelta(days=30)].sum())


def log_usage(ledger, row):
    ledger.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([row]).to_csv(ledger, mode="a", header=not ledger.exists(), index=False)


# ------------------------------------------------------------------ rede
def get(path, params, key):
    """Uma requisição GET. Devolve (http, corpo). Nunca imprime a chave."""
    url = f"{API}/{path}?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    req = urllib.request.Request(url, headers={"X-API-Key": key, "accept": "application/json", "user-agent": "bdh-odds-br"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as ex:
        try:
            body = json.loads(ex.read().decode())
        except Exception:  # noqa: BLE001
            body = {}
        return ex.code, dict(error=str(body.get("detail", ""))[:300])
    except (urllib.error.URLError, TimeoutError, ValueError) as ex:
        return 0, dict(error=type(ex).__name__)


def events(key, t0, t1):
    return get("events", dict(sport="basketball", league="NBA", start_from=int(t0.timestamp()), start_to=int(t1.timestamp()),
                              limit=100, include_bookmaker_ids="true"), key)


def snapshot(key, eid):
    return get(f"events/{eid}/odds/snapshot", dict(bookmakers=",".join(BOOKS + REF), types="player prop", periods="full time",
                                                   metrics=",".join(METRIC), price_fields="all"), key)


# ------------------------------------------------------------------ preços
def price_table(snaps):
    """Linhas de jogador por (evento, casa, jogador, métrica) → {(lado, linha): (odd, odd_sem_margem, source_ts)}."""
    t = {}
    for eid, body in snaps.items():
        for i in (body or {}).get("items") or []:
            m = METRIC.get(str(i.get("metric", "")).lower())
            if not m or i.get("is_available") is False or i.get("odds") in (None, ""):
                continue
            try:
                side, val = str(i["line"]).split()
                val = float(val)
            except (KeyError, ValueError):
                continue
            side = side.lower()
            if side not in ("over", "under"):
                continue
            k = (str(eid), i["bookmaker"], name_key(i.get("player_name") or i.get("selection_name") or ""), m)
            t.setdefault(k, {})[(side, val)] = (float(i["odds"]), i.get("odds_no_vig"), i.get("source_ts"))
    return t


def main_line(d):
    """Linha principal = a única linha com Over e Under na mesma casa (Betano/Pinnacle)."""
    both = sorted(v for (s, v) in d if s == "under" and ("over", v) in d)
    return both[0] if len(both) == 1 else (None if not both else both[len(both) // 2])


def match_event(evs, start_utc, player, table):
    """Evento da casa que começa até MATCH_MIN do nosso jogo e tem o jogador em alguma casa."""
    st = pd.Timestamp(start_utc)
    st = st.tz_localize("UTC") if st.tzinfo is None else st.tz_convert("UTC")
    pk = name_key(player)
    near = [ev for ev in evs if abs(pd.Timestamp(int(ev["start_time"]), unit="s", tz="UTC") - st) <= pd.Timedelta(minutes=MATCH_MIN)]
    for ev in near:
        if any(k[0] == str(ev["event_id"]) and k[2] == pk for k in table):
            return ev, True
    return (near[0] if near else None), False


def sgo_prices(out, prefix, stamp):
    """Preço da SportsGameOdds na mesma execução (ODDS_COMPARA do mesmo carimbo), na MESMA linha: maior odd entre as casas
    americanas com status vale/nao_vale e linha da casa igual à nossa; também o consenso. Só referência (item 3 e 4)."""
    f = Path(out) / f"{prefix}_ODDS_COMPARA_{stamp}.csv"
    res = {}
    if not f.exists():
        return res
    c = pd.read_csv(f, dtype={"game_id": str})
    if c.empty or "our_line" not in c:
        return res
    for r in c.itertuples():
        try:
            same = float(r.book_line) == float(r.our_line)
        except (TypeError, ValueError):
            same = False
        k = (str(r.game_id), int(r.player_id), r.metric, r.side)
        cur = res.setdefault(k, dict(cons_line=getattr(r, "consensus_line", None), cons_odds=getattr(r, "consensus_odds", None), lines={}))
        if same and r.status in ("vale", "nao_vale"):
            L = float(r.our_line)
            if L not in cur["lines"] or float(r.book_odds) > cur["lines"][L][1]:
                cur["lines"][L] = (r.bookmaker, float(r.book_odds), r.status)
    return res


def no_vig(o_side, o_over, o_under):
    """(1 ÷ odd do lado) ÷ (1 ÷ odd do Over + 1 ÷ odd do Under)."""
    try:
        return (1 / float(o_side)) / (1 / float(o_over) + 1 / float(o_under))
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def sgo_consensus(out, prefix, stamp):
    """Consenso da SportsGameOdds (bookOverUnder/bookOdds) da mesma execução: {(jogador, métrica): (linha, odd over, odd under)}."""
    from odds_compare import american_to_decimal
    f = Path(out) / f"{prefix}_ODDS_RAW_{stamp}.json"
    res = {}
    if not f.exists():
        return res
    try:
        body = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return res
    stat = dict(points="pts", rebounds="reb", assists="ast", threePointersMade="fg3m")
    for ev in body.get("data") or []:
        odds = ev.get("odds") or {}
        for pid, pl in (ev.get("players") or {}).items():
            nm = pl.get("name") or f"{pl.get('firstName', '')} {pl.get('lastName', '')}"
            for sid, m in stat.items():
                ov, un = odds.get(f"{sid}-{pid}-game-ou-over") or {}, odds.get(f"{sid}-{pid}-game-ou-under") or {}
                try:
                    L = float(ov.get("bookOverUnder"))
                    if float(un.get("bookOverUnder")) != L:
                        continue
                except (TypeError, ValueError):
                    continue
                oo, uu = american_to_decimal(ov.get("bookOdds")), american_to_decimal(un.get("bookOdds"))
                if oo and uu:
                    res[(name_key(nm), m)] = (L, oo, uu)
    return res


def market_chance(table, pk, metric, side, line, cons, eid=None):
    """Chance do mercado no lado e na linha exata, nesta ordem (Eduardo 12/12), devolvendo (chance, método):
      'betano'                       a Betano tem Over e Under nessa linha: sem margem pelos dois lados;
      'sgo_consenso'                 consenso da SportsGameOdds na mesma linha, com os dois lados;
      'betano_degrau_margem_principal' só Over, degrau da escada da Betano: (1 ÷ odd do degrau) ÷ (soma das probabilidades
                                     implícitas da linha principal da Betano do mesmo jogador e mercado);
      None                           sem chance do mercado (a chance ajustada fica vazia)."""
    sd = side.lower()
    books = [d for k, d in table.items() if k[1] == "betano" and k[2] == pk and k[3] == metric and (eid is None or k[0] == eid)]
    for d in books:
        o, u = d.get(("over", line)), d.get(("under", line))
        if o and u:
            return no_vig(o[0] if sd == "over" else u[0], o[0], u[0]), "betano"
    c = cons.get((pk, metric))
    if c and c[0] == line:
        return no_vig(c[1] if sd == "over" else c[2], c[1], c[2]), "sgo_consenso"
    if sd == "over":
        for d in books:
            deg = d.get(("over", line))
            ml = main_line(d)
            if deg and ml is not None and d.get(("over", ml)) and d.get(("under", ml)):
                over_round = 1 / d[("over", ml)][0] + 1 / d[("under", ml)][0]
                return min(0.99, (1 / deg[0]) / over_round), "betano_degrau_margem_principal"
    return None, None


def ajuste(chance_motor, chance_mkt):
    """(chance ajustada, odd mínima ajustada) ou (None, None) sem chance do mercado."""
    if chance_mkt is None or chance_motor is None or not np.isfinite(chance_motor):
        return None, None
    ch = AJ_PESO * float(chance_motor) + (1 - AJ_PESO) * float(chance_mkt)
    return round(ch, 4), round(max(AJ_PISO, 1 / ch), 2)


def compare(sel, evs, snaps, fetched_at, sgo=None, cons=None):
    """Uma linha por degrau das seleções (jogador, métrica, lado, linha): Betano na mesma linha e lado, bet365 só no Over e só
    no degrau exato, a melhor das duas decide (status vale/nao_vale); sem a linha nas duas = sem_linha. Pinnacle e SGO ao lado."""
    sgo = sgo or {}
    table = price_table(snaps)
    rows = []
    for r in sel.itertuples():
        side, L, omin = str(r.side), float(r.line), float(r.odd_min)
        base = dict(game_id=str(r.game_id), game=r.game, tip=r.tip, start_utc=r.start_utc, player_id=int(r.player_id), player=r.player,
                    team=r.team, metric=r.metric, side=side, line=L, odd_min=omin, chance=float(r.chance), fetched_at_utc=fetched_at,
                    best=str(getattr(r, "best", "")) == "True")
        s = sgo.get((str(r.game_id), int(r.player_id), r.metric, side))
        if s:
            b = s["lines"].get(L)
            base.update(sgo_casa=b[0] if b else None, sgo_odd=b[1] if b else None, sgo_status=b[2] if b else "sem_linha",
                        sgo_linha_consenso=s["cons_line"], sgo_odd_consenso=s["cons_odds"])
        else:
            base.update(sgo_status="sem_coleta")
        ev, found = match_event(evs, r.start_utc, r.player, table)
        if ev is None or str(ev["event_id"]) not in snaps or not (snaps.get(str(ev["event_id"])) or {}).get("items"):
            rows.append(dict(base, status="sem_coleta", nota="jogo sem coleta da Betano/bet365 nesta execução"))
            continue
        eid = str(ev["event_id"])
        base["event_id"] = eid
        if not found:
            rows.append(dict(base, status="sem_jogador", nota="jogador sem linhas na Betano/bet365"))
            continue
        pk = name_key(r.player)
        sd = side.lower()
        bt = table.get((eid, "betano", pk, r.metric), {})
        b3 = table.get((eid, "bet365", pk, r.metric), {})
        pn = table.get((eid, "pinnacle", pk, r.metric), {})
        o_bt = bt.get((sd, L))
        o_b3 = b3.get(("over", L)) if sd == "over" else None    # bet365: só Over e só o degrau exato
        ml = main_line(bt)
        pml = main_line(pn)
        po = pn.get((sd, L))
        base.update(betano_odd=o_bt[0] if o_bt else None, bet365_odd=o_b3[0] if o_b3 else None, betano_linha_principal=ml,
                    betano_ts=o_bt[2] if o_bt else None, bet365_ts=o_b3[2] if o_b3 else None,
                    pinnacle_linha_principal=pml, pinnacle_odd=po[0] if po else None, pinnacle_odd_sem_margem=po[1] if po else None)
        cm, fonte = market_chance(table, pk, r.metric, side, L, cons or {}, eid)
        ca, oa = ajuste(float(r.chance), cm)
        base.update(chance_mercado=None if cm is None else round(cm, 4), fonte_chance_mercado=fonte, chance_ajustada=ca, odd_min_ajustada=oa)
        cands = [(o[0], bk) for o, bk in ((o_bt, "betano"), (o_b3, "bet365")) if o]
        if not cands:
            if not bt and not b3:
                rows.append(dict(base, status="sem_mercado", nota="mercado do jogador não aberto na Betano/bet365"))
            else:
                why = "Under só existe na linha principal" if sd == "under" else "linha exata não oferecida"
                rows.append(dict(base, status="sem_linha", nota=f"{why} (linha principal da Betano: {ml if ml is not None else '—'})"))
            continue
        odd, bk = max(cands)
        base["passaria_ajustada"] = None if oa is None else bool(odd >= oa)
        rows.append(dict(base, status="vale" if odd >= omin else "nao_vale", casa=bk, odd_casa=odd,
                         edge_pct=round(100 * (odd * float(r.chance) - 1), 1), nota="mesma linha e mesmo lado"))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ página
STATUS_TXT = dict(vale="paga a odd mínima", nao_vale="abaixo da odd mínima", sem_linha="linha exata não oferecida",
                  sem_mercado="mercado não aberto", sem_jogador="jogador sem linhas", sem_coleta="sem coleta")


def page(cmp, fetched_at, mode, note=None):
    when = pd.Timestamp(fetched_at).tz_convert(SP)
    css = ("body{font:14px system-ui,sans-serif;margin:0;background:#f6f7f9;color:#1d2433}.w{max-width:980px;margin:auto;padding:16px}"
           "h1{font-size:20px}.mu{color:#667085;font-size:12px}table{border-collapse:collapse;width:100%;background:#fff;margin:8px 0 18px}"
           "td,th{padding:6px 8px;border-bottom:1px solid #eaecf0;text-align:left;font-size:13px}th{background:#f2f4f7}"
           ".ok{color:#067647;font-weight:600}.no{color:#b42318}.k{display:inline-block;background:#fff;border:1px solid #eaecf0;border-radius:8px;"
           "padding:8px 12px;margin:0 8px 8px 0}.k b{font-size:20px;display:block}")
    out = [f"<!doctype html><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>BDH preço Betano/bet365 {e(mode)}</title>"
           f"<style>{css}</style><div class='w'><h1>Preço na Betano e na bet365 · {e(mode)}</h1>"
           f"<p class='mu'>Buscado às {when:%d/%m %Hh%M} (Brasília) pela odds-api.net, depois das seleções gravadas. Regra A1 com linha exata: "
           "só é seleção se a Betano ou a bet365 pagam a odd mínima na mesma linha e no mesmo lado (bet365 só no Over, degrau exato). "
           "As odds podem ter mudado depois da busca. Nada daqui entra no motor.</p>"]
    if note:
        out.append(f"<p class='no'>{e(note)}</p>")
    if cmp is None or cmp.empty:
        out.append("<p>Sem comparação nesta execução.</p></div>")
        return "".join(out)
    best = cmp[cmp.best] if "best" in cmp and cmp.best.any() else cmp
    n_ok = int((best.status == "vale").sum())
    out.append(f"<div><span class='k'><b class='ok'>{n_ok}</b>leituras com preço</span><span class='k'><b class='no'>{len(best) - n_ok}</b>"
               f"leituras sem preço na casa</span><span class='k'><b>{int((best.get('sgo_status') == 'vale').sum())}</b>a SGO selecionaria</span></div>")
    f2 = lambda v: "—" if v is None or pd.isna(v) else f"{float(v):.2f}"   # noqa: E731
    for lab, part in (("Seleções (preço real na casa)", cmp[cmp.status == "vale"]), ("Leituras sem preço na casa", cmp[cmp.status != "vale"])):
        out.append(f"<h2>{lab}</h2>")
        if part.empty:
            out.append("<p class='mu'>Nenhuma.</p>")
            continue
        out.append("<table><tr><th>Jogo</th><th>Jogador</th><th>Leitura</th><th>Odd mín.</th><th>Betano</th><th>bet365</th><th>Casa</th>"
                   "<th>SGO (mesma linha)</th><th>Situação</th></tr>")
        for x in part.sort_values(["tip", "game", "player", "metric", "line"]).itertuples():
            star = " ★" if getattr(x, "best", False) else ""
            sgo = f"{f2(getattr(x, 'sgo_odd', None))} {e(getattr(x, 'sgo_casa', '') or '')}".strip()
            sit = STATUS_TXT.get(x.status, x.status)
            nota = getattr(x, "nota", "")
            out.append(f"<tr><td>{e(x.game)} {e(x.tip)}</td><td>{e(x.player)}{star}</td><td>{'Mais de' if x.side == 'Over' else 'Menos de'} {x.line:g} "
                       f"{e(ML.get(x.metric, x.metric))}</td><td>{x.odd_min:.2f}</td><td>{f2(getattr(x, 'betano_odd', None))}</td>"
                       f"<td>{f2(getattr(x, 'bet365_odd', None))}</td><td>{e(LABEL.get(getattr(x, 'casa', None) or '', '—'))}</td><td>{sgo}</td>"
                       f"<td class='{'ok' if x.status == 'vale' else 'no'}'>{e(sit)}<div class='mu'>{e(nota)}</div></td></tr>")
        out.append("</table>")
    out.append("<p class='mu'>★ = melhor linha da leitura. Pinnacle e consenso da SportsGameOdds ficam no CSV (ODDSBR_COMPARA) só como referência.</p></div>")
    return "".join(out)


# ------------------------------------------------------------------ seleções da execução
def selections(out, mode, newer):
    """SELECOES desta execução. No T-15 (sem SELECOES próprias), a última edição T-60/T-30 de cada jogo ainda não iniciado:
    é a nova busca de preço depois das escalações (item 6), só registro."""
    out = Path(out)
    fs = sorted(out.glob(f"BDH_*_{mode}_SELECOES_*.csv"), key=lambda p: p.stem.rsplit("_", 1)[-1])
    if newer and Path(newer).exists():
        ref = Path(newer).stat().st_mtime
        fs = [p for p in fs if p.stat().st_mtime > ref]
    if fs:
        p = fs[-1]
        return pd.read_csv(p, dtype={"game_id": str}), p.name.split("_SELECOES_")[0], p.stem.rsplit("_", 1)[-1]
    if mode != "T15":
        return None, None, None
    prev = sorted([p for m in ("T60", "T30") for p in out.glob(f"BDH_*_{m}_SELECOES_*.csv")], key=lambda p: p.stem.rsplit("_", 1)[-1])
    if not prev:
        return None, None, None
    parts = []
    for p in prev:
        x = pd.read_csv(p, dtype={"game_id": str})
        x["_stamp"] = p.stem.rsplit("_", 1)[-1]
        parts.append(x)
    s = pd.concat(parts, ignore_index=True)
    last = s.groupby("game_id")._stamp.transform("max")
    s = s[s._stamp == last].drop(columns="_stamp")
    target = prev[-1].name.split("_")[1]
    return s, f"BDH_{target}_T15", pd.Timestamp.now(tz="UTC").strftime("%Y%m%dT%H%M%SZ")


def coletar(z):
    out, ledger = Path(z.out), Path(z.ledger)
    sel, prefix, stamp = selections(out, z.mode, z.newer)
    if sel is None or sel.empty:
        print(json.dumps(dict(odds_br="sem seleções nesta execução; nada a buscar")))
        return
    now = pd.Timestamp.now(tz="UTC")
    fetched_at = now.isoformat()
    note = None
    if z.raw_json:
        raw = json.loads(gzip.decompress(Path(z.raw_json).read_bytes()) if z.raw_json.endswith(".gz") else Path(z.raw_json).read_text())
        evs, snaps, fetched_at = raw.get("events", []), raw.get("snapshots", {}), raw.get("fetched_at_utc", fetched_at)
    else:
        key = os.environ.get("ODDS_API_NET_KEY", "").strip()
        if not key:
            print("ODDSBR: segredo ODDS_API_NET_KEY ausente; preço da Betano/bet365 não buscado")
            return
        raw_path = out / f"{prefix}_ODDSBR_RAW_{stamp}.json.gz"
        if raw_path.exists():
            print(json.dumps(dict(odds_br=f"{raw_path.name} já existe; coleta não repetida (nunca sobrescreve)")))
            return
        st = pd.to_datetime(sel.start_utc, utc=True)
        sel = sel[st > now].copy()
        if sel.empty:
            print(json.dumps(dict(odds_br="todos os jogos destas seleções já começaram; nada a buscar")))
            return
        st = pd.to_datetime(sel.start_utc, utc=True)
        need = 1 + sel.game_id.nunique()
        day, month = budget(ledger, now)
        evs, snaps, calls = [], {}, []
        if day + need > DAY_CAP or month + need > MONTH_CAP:
            note = f"Teto de créditos atingido (hoje {day}/{DAY_CAP}, 30 dias {month}/{MONTH_CAP}): preço não buscado nesta execução."
            print("::warning::ODDSBR " + note)
        else:
            code, body = events(key, st.min() - pd.Timedelta(minutes=60), st.max() + pd.Timedelta(minutes=60))
            calls.append(dict(path="events", http=code))
            evs = body.get("items") or [] if code == 200 else []
            if code != 200:
                note = f"Falha ao listar eventos (HTTP {code})."
            want = {}
            for g in sel.drop_duplicates("game_id").itertuples():
                t = pd.Timestamp(g.start_utc)
                t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
                for ev in evs:
                    if abs(pd.Timestamp(int(ev["start_time"]), unit="s", tz="UTC") - t) <= pd.Timedelta(minutes=MATCH_MIN) and \
                            set(BOOKS) & set((ev.get("bookmakers") or {}).keys()):
                        want[str(ev["event_id"])] = ev
            for eid in sorted(want):
                code, body = snapshot(key, eid)
                calls.append(dict(path=f"events/{eid}/odds/snapshot", http=code))
                if code == 200:
                    snaps[eid] = body
            log_usage(ledger, dict(fetched_at_utc=fetched_at, run_id=z.run_id, mode=z.mode, kind="coletar", credits=len(calls),
                                   games_requested=sel.game_id.nunique(), events_found=len(want), http_fail=sum(c["http"] != 200 for c in calls)))
            raw_path.write_bytes(gzip.compress(json.dumps(dict(source="odds-api.net /v1", fetched_at_utc=fetched_at, mode=z.mode, calls=calls,
                                                               note="preço pós-modelo; nunca usado pelo motor", events=evs, snapshots=snaps),
                                                          ensure_ascii=False).encode("utf-8"), 9))
    cmp = compare(sel, evs, snaps, fetched_at, sgo_prices(out, prefix, stamp), sgo_consensus(out, prefix, stamp))
    if not cmp.empty:
        cmp.insert(0, "record_type", "POST_MODEL_ODDS_BR")
        cmp.insert(1, "mode", z.mode)
        cmp.to_csv(out / f"{prefix}_ODDSBR_COMPARA_{stamp}.csv", index=False)
    (out / f"{prefix}_ODDSBR_{stamp}.html").write_text(page(cmp, fetched_at, z.mode, note), encoding="utf-8")
    vc = cmp.status.value_counts().to_dict() if not cmp.empty else {}
    print(json.dumps(dict(odds_br=f"{prefix}_ODDSBR_COMPARA_{stamp}.csv", linhas=len(cmp), jogos_com_preco=len(snaps), **vc), ensure_ascii=False))


# ------------------------------------------------------------------ abertura das linhas de D+1 (item 5)
def abertura(z):
    """Registra se a Betano/bet365 já abriram as linhas de jogadores dos jogos de D+1 (data de Nova York seguinte ao alvo).
    No máximo 1 checagem a cada 50 min e nenhuma depois que todos os jogos de D+1 já apareceram com linhas na Betano.
    Custo: 1 consulta de eventos + 1 snapshot (do primeiro jogo com a Betano mapeada). Registro: ops/oddsbr_abertura.csv."""
    rec, ledger = Path(z.records), Path(z.ledger)
    f = rec / "ops" / "oddsbr_abertura.csv"
    now = pd.Timestamp.now(tz="UTC")
    d1 = (pd.Timestamp(z.target) + pd.Timedelta(days=1)).date().isoformat()
    old = pd.read_csv(f, dtype={"event_id": str}) if f.exists() else pd.DataFrame()
    if len(old):
        o = old[old.data_d1.astype(str) == d1]
        if len(o):
            last = pd.to_datetime(o.checked_at_utc, utc=True).max()
            if now - last < pd.Timedelta(minutes=50):
                print(json.dumps(dict(abertura="checagem recente; pulada")))
                return
            lastrows = o[pd.to_datetime(o.checked_at_utc, utc=True) == last]
            if len(lastrows) and lastrows.betano_props.fillna(0).gt(0).all():
                print(json.dumps(dict(abertura=f"linhas de {d1} já abertas na Betano; nada a checar")))
                return
    key = os.environ.get("ODDS_API_NET_KEY", "").strip()
    if not key:
        print("ODDSBR: segredo ODDS_API_NET_KEY ausente; abertura não checada")
        return
    day, month = budget(ledger, now)
    if day + 2 > DAY_CAP or month + 2 > MONTH_CAP:
        print("::warning::ODDSBR teto de créditos: abertura não checada")
        return
    t0 = pd.Timestamp(d1).tz_localize("America/New_York") + pd.Timedelta(hours=6)
    code, body = events(key, t0.tz_convert("UTC"), (t0 + pd.Timedelta(days=1)).tz_convert("UTC"))
    calls = 1
    evs = body.get("items") or [] if code == 200 else []
    rows = []
    for ev in evs:
        bk = ev.get("bookmakers") or {}
        rows.append(dict(checked_at_utc=now.isoformat(), data_d1=d1, event_id=str(ev["event_id"]),
                         jogo=f"{ev.get('away_team')} @ {ev.get('home_team')}",
                         start_utc=pd.Timestamp(int(ev["start_time"]), unit="s", tz="UTC").isoformat(),
                         betano_mapeado="betano" in bk, bet365_mapeado="bet365" in bk, pinnacle_mapeado="pinnacle" in bk,
                         betano_props=None, bet365_props=None, casas=len(bk)))
    probe = next((r for r in rows if r["betano_mapeado"] or r["bet365_mapeado"]), None)
    if probe:
        c2, b2 = snapshot(key, probe["event_id"])
        calls += 1
        if c2 == 200:
            cnt = (b2.get("bookmaker_counts") or {})
            probe["betano_props"], probe["bet365_props"] = int(cnt.get("betano", 0)), int(cnt.get("bet365", 0))
    for r in rows:
        if r is not probe:
            r["betano_props"] = 0 if not r["betano_mapeado"] else None
            r["bet365_props"] = 0 if not r["bet365_mapeado"] else None
    log_usage(ledger, dict(fetched_at_utc=now.isoformat(), run_id=z.run_id, mode="ABERTURA", kind="abertura", credits=calls,
                           games_requested=len(rows), events_found=sum(r["betano_mapeado"] for r in rows), http_fail=int(code != 200)))
    if not rows:
        rows = [dict(checked_at_utc=now.isoformat(), data_d1=d1, event_id="", jogo=f"nenhum evento (HTTP {code})", start_utc="",
                     betano_mapeado=False, bet365_mapeado=False, pinnacle_mapeado=False, betano_props=0, bet365_props=0, casas=0)]
    f.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(f, mode="a", header=not f.exists(), index=False)
    print(json.dumps(dict(abertura=d1, eventos=len(evs), betano_mapeados=sum(bool(r["betano_mapeado"]) for r in rows),
                          amostra=probe and dict(evento=probe["event_id"], betano=probe["betano_props"], bet365=probe["bet365_props"])), ensure_ascii=False))


# ------------------------------------------------------------------ campos para o site (item 6 do pedido de 12/12)
def anotar(D, day_dir, target, mode, stamp):
    """Acrescenta a cada aposta (seleção do motor ou candidata da leitura) dos jogos ainda não iniciados: casa e odd_casa
    (Betano/bet365 na linha exata e no lado, a que pagar mais; vazio se nenhuma oferece), chance_mercado,
    chance_ajustada (em %, como `prob`), odd_min_ajustada (texto com vírgula, como `odd`) e passaria_ajustada. Usa a coleta
    ODDSBR da mesma edição (mesmo carimbo; senão a última do modo). Só registro paralelo: `prob` e `odd` não mudam."""
    day_dir = Path(day_dir)
    f = day_dir / f"BDH_{target}_{mode}_ODDSBR_RAW_{stamp}.json.gz"
    if not f.exists():
        fs = sorted(day_dir.glob(f"BDH_{target}_{mode}_ODDSBR_RAW_*.json.gz"), key=lambda p: p.stem.split("_")[-1])
        if not fs:
            return 0
        f = fs[-1]
    raw = json.loads(gzip.decompress(f.read_bytes()))
    st = f.name.split("_ODDSBR_RAW_")[1].split(".")[0]
    table = price_table(raw.get("snapshots") or {})
    cons = sgo_consensus(day_dir, f"BDH_{target}_{mode}", st)
    n = 0
    for g in D.get("games", []):
        if g.get("started"):
            continue
        for pk in g.get("picks", []):
            try:
                L, ch = float(pk["line"]), float(pk.get("prob")) / 100
            except (KeyError, TypeError, ValueError):
                continue
            key = name_key(pk.get("n", ""))
            cm, fonte = market_chance(table, key, pk.get("m"), str(pk.get("side", "")), L, cons)
            ca, oa = ajuste(ch, cm)
            pk["chance_mercado"] = None if cm is None else round(100 * cm)
            pk["chance_ajustada"] = None if ca is None else round(100 * ca)
            pk["odd_min_ajustada"] = None if oa is None else f"{oa:.2f}".replace(".", ",")
            sd = str(pk.get("side", "")).lower()
            cand = [(d.get((sd, L))[0], k[1]) for k, d in table.items() if k[2] == key and k[3] == pk.get("m") and k[1] == "betano" and d.get((sd, L))]
            cand += [(d.get(("over", L))[0], k[1]) for k, d in table.items()
                     if sd == "over" and k[2] == key and k[3] == pk.get("m") and k[1] == "bet365" and d.get(("over", L))]
            best, bk = max(cand) if cand else (None, None)
            pk["casa"] = LABEL.get(bk) if bk else None              # Betano ou bet365 (a que paga mais na linha exata e no lado)
            pk["odd_casa"] = None if best is None else f"{best:.2f}".replace(".", ",")
            pk["passaria_ajustada"] = None if (oa is None or best is None) else bool(best >= oa)
            pk["fonte_chance_mercado"] = fonte
            n += 1
    D.setdefault("meta", {})["odd_ajustada"] = dict(peso_motor=AJ_PESO, piso=AJ_PISO, coleta=f.name,
                                                    nota="Registro paralelo (Eduardo 12/12): a seleção oficial segue com a odd mínima do motor.")
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("coletar")
    c.add_argument("--out", required=True)
    c.add_argument("--mode", default="T60")
    c.add_argument("--ledger", required=True)
    c.add_argument("--newer")
    c.add_argument("--raw-json")
    c.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", "local"))
    a = sp.add_parser("abertura")
    a.add_argument("--records", required=True)
    a.add_argument("--target", required=True)
    a.add_argument("--ledger", required=True)
    a.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", "local"))
    z = ap.parse_args(argv)
    coletar(z) if z.cmd == "coletar" else abertura(z)


if __name__ == "__main__":
    main()
