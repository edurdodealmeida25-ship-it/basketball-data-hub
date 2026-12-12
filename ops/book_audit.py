"""BDH — seleção e auditoria medidas contra a casa (especificação do Eduardo, 03/12/2026).

Só contabilidade, depois do modelo: nada aqui entra no motor (V3 e V7.1 congelados em c75efdd) nem muda projeção.
Usa apenas o que o BDH já grava antes do jogo: *_SELECOES_*, *_ODDS_COMPARA_* e *_ODDS_RAW_* da rodada.

A1  Cartão só existe com preço real. Uma leitura vira seleção se, na última coleta de odds antes do início do jogo, ao menos
    uma casa tem status 'vale' no ODDS_COMPARA para o mesmo jogador, métrica, lado e linha. Sem isso é 'leitura sem preço':
    não entra em ops/selecoes_resultado.csv nem na taxa de acerto das seleções. Vale a partir da rodada A1_START; as rodadas
    anteriores continuam gravadas como foram (nada é sobrescrito).
A2  Auditoria contra a casa: linha principal de consenso (bookOverUnder) na última coleta antes do jogo, probabilidade da casa
    sem margem, acerto do mesmo lado na linha da casa e retorno por unidade na odd gravada; acumulado com IC de 90% por
    reamostragem de jogos. Registro: ops/selecoes_preco.csv, uma vez por rodada, com todas as leituras finais (com e sem preço).

Disponibilidade (mesma especificação): apelidos na junção (odds_compare.ALIASES), alerta 'casa precifica, BDH não projeta'
e erro de minutos do V3 por faixa.
"""
import html
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from odds_compare import american_to_decimal, name_key  # noqa: E402

A1_START = "2026-12-03"          # primeira rodada com a regra A1 (rodadas anteriores: registro original preservado)
# Eduardo 12/12: a partir desta rodada a A1 usa o preço da Betano/bet365 (odds-api.net, ops/odds_br.py) com linha EXATA e mesmo lado.
# A SportsGameOdds continua calculada em paralelo (colunas *_sgo) e é a reserva quando o jogo não teve coleta da Betano/bet365.
BR_START = "2026-12-12"
BR_LEDGER = ("ops", "selecoes_preco_br.csv")
BR_COLS = ["target_date", "fonte_preco", "game_id", "game", "tip", "start_utc", "player_id", "player", "team", "metric", "side", "line",
           "chance", "odd_min", "klass", "real", "resultado", "status_preco", "casa", "odd_casa", "betano_odd", "bet365_odd",
           "coleta_preco_utc", "status_preco_sgo", "casa_sgo", "linha_preco_sgo", "odd_casa_sgo", "linha_casa", "odd_over", "odd_under",
           "retorno_casa", "retorno_sgo", "chance_mercado", "fonte_chance_mercado", "chance_ajustada", "odd_min_ajustada", "passaria_ajustada",
           "retorno_ajustada"]
STAT = dict(points="pts", rebounds="reb", assists="ast", threePointersMade="fg3m")
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
STATUS_ORDER = ["vale", "nao_vale", "outra_linha", "fora_da_faixa", "sem_mercado", "sem_jogador", "sem_coleta"]
STATUS_LBL = dict(vale="vale (preço real ≥ odd mínima)", nao_vale="não vale (casa abaixo da odd mínima)",
                  outra_linha="casa só tem preço em outra linha", fora_da_faixa="linha da casa fora da faixa",
                  sem_mercado="mercado não aberto", sem_jogador="jogador não encontrado na casa", sem_coleta="sem coleta antes do jogo")
PRICE_LEDGER = ("ops", "selecoes_preco.csv")
PRICE_COLS = ["target_date", "regra", "mode", "generated_at_utc", "game_id", "game", "tip", "start_utc", "player_id", "player", "team",
              "metric", "side", "line", "chance", "odd_min", "klass", "real", "resultado",
              "status_preco", "casa", "linha_preco", "odd_casa", "coleta_preco_utc",
              "linha_casa", "odd_over", "odd_under", "coleta_casa_utc", "prob_casa", "odd_lado", "acerto_linha_casa", "retorno", "retorno_casa"]
BANDS = [(25, 99, "25 min ou mais"), (15, 25, "15 a 25 min"), (0, 15, "abaixo de 15 min")]
e = lambda x: html.escape(str(x))   # noqa: E731


def pc(x, d=0):
    return "—" if x is None or not np.isfinite(x) else f"{100 * x:.{d}f}%".replace(".", ",")


def n1(x, d=1):
    return "—" if x is None or not np.isfinite(x) else f"{x:.{d}f}".replace(".", ",")


def sg(x, d=1):
    return "—" if x is None or not np.isfinite(x) else (("+" if x > 0 else "−" if x < 0 else "") + f"{abs(x):.{d}f}".replace(".", ","))


def _utc(x):
    t = pd.Timestamp(x)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


# ------------------------------------------------------------------ mercado (ODDS_RAW)
def load_market(day_dir, files=None):
    """Mercados de jogador (ou, game, pontos/rebotes/assistências/cestas de 3) de todos os ODDS_RAW da rodada; por evento,
    jogador e métrica vale o último registro coletado antes do início (startsAt). Linha = bookOverUnder (consenso);
    odds = bookOdds do over e do under."""
    rows = []
    for f in (files if files is not None else sorted(Path(day_dir).glob("BDH_*_ODDS_RAW_*.json"))):
        f = Path(f)
        try:
            d = json.loads(f.read_text())
        except Exception:   # noqa: BLE001
            continue
        ft = _utc(d.get("fetched_at_utc"))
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
                rows.append(dict(event=ev.get("eventID"), start=_utc(st), fetched=ft, raw_file=f.name, name=nm, key=name_key(nm),
                                 team_sgo=p.get("teamID"), metric=STAT[o["statID"]], line=pd.to_numeric(o.get("bookOverUnder"), errors="coerce"),
                                 odd_over=american_to_decimal(o.get("bookOdds")), odd_under=american_to_decimal(u.get("bookOdds"))))
    if not rows:
        return pd.DataFrame(columns=["event", "start", "fetched", "raw_file", "name", "key", "team_sgo", "metric", "line", "odd_over", "odd_under"])
    m = pd.DataFrame(rows)
    return m.sort_values("fetched").groupby(["event", "key", "metric"]).tail(1).reset_index(drop=True)


def no_vig(odd_over, odd_under):
    """Probabilidade do Over sem a margem: (1 ÷ odd do over) ÷ (1 ÷ odd do over + 1 ÷ odd do under)."""
    if not (odd_over and odd_under) or not (np.isfinite(odd_over) and np.isfinite(odd_under)):
        return np.nan
    return (1 / odd_over) / (1 / odd_over + 1 / odd_under)


def match_market(df, market, name_col="player", start_col="start_utc"):
    """Linha de consenso da casa para cada linha de df (mesmo nome pela chave com apelidos, mesma métrica, início a até 45 min)."""
    out = []
    idx = {}
    for r in market.itertuples():
        idx.setdefault((r.key, r.metric), []).append(r)
    for r in df.itertuples():
        cand = idx.get((name_key(getattr(r, name_col)), r.metric), [])
        st = _utc(getattr(r, start_col))
        cand = [c for c in cand if abs((c.start - st).total_seconds()) <= 45 * 60]
        if not cand or not np.isfinite(cand[-1].line):
            out.append(dict(linha_casa=np.nan, odd_over=np.nan, odd_under=np.nan, coleta_casa_utc=None))
            continue
        c = cand[-1]
        out.append(dict(linha_casa=float(c.line), odd_over=c.odd_over if c.odd_over else np.nan, odd_under=c.odd_under if c.odd_under else np.nan,
                        coleta_casa_utc=c.fetched.isoformat()))
    return pd.concat([df.reset_index(drop=True), pd.DataFrame(out, index=range(len(df)))], axis=1)


def book_fields(df):
    """A2: prob_casa (lado, sem margem), odd do lado, acerto do mesmo lado na linha da casa e retorno de 1 unidade.
    Exige side, real, linha_casa, odd_over, odd_under. Empate exato na linha (linha inteira) fica sem acerto e retorno 0."""
    d = df.copy()
    po = np.array([no_vig(a, b) for a, b in zip(d.odd_over, d.odd_under)], dtype=float)
    over = (d.side == "Over").to_numpy()
    d["prob_casa"] = np.where(over, po, 1 - po)
    d["odd_lado"] = np.where(over, d.odd_over, d.odd_under)
    real = pd.to_numeric(d.get("real"), errors="coerce").to_numpy(dtype=float)
    lc = d.linha_casa.to_numpy(dtype=float)
    ok = np.isfinite(real) & np.isfinite(lc) & np.isfinite(d.prob_casa.to_numpy(dtype=float))
    if "resultado" in d:
        ok &= (d.resultado != "não jogou").to_numpy()
    hit = np.where(over, real > lc, real < lc)
    push = ok & (real == lc)
    d["acerto_linha_casa"] = pd.array(np.where(ok & ~push, hit, None), dtype="boolean")
    d["retorno"] = np.where(ok & ~push, np.where(hit, d.odd_lado - 1, -1.0), np.where(push, 0.0, np.nan))
    return d


# ------------------------------------------------------------------ A1: preço real da seleção (ODDS_COMPARA)
def _compares(day_dir):
    out = []
    for f in sorted(Path(day_dir).glob("BDH_*_ODDS_COMPARA_*.csv"), key=lambda p: p.stem.rsplit("_", 1)[-1]):
        c = pd.read_csv(f, dtype={"game_id": str})
        if c.empty:
            continue
        c["_file"] = f.name
        c["_fetched"] = pd.to_datetime(c.fetched_at_utc, utc=True)
        out.append(c)
    return out


def price_status(sel, day_dir):
    """Para cada seleção: status do preço na última coleta antes do início que trouxe o mesmo jogador, métrica e lado.
    'vale' só quando alguma casa paga a odd mínima NA MESMA LINHA da seleção (regra A1); quando o 'vale' é de outro degrau
    da escada, fica 'outra_linha'. Grava a casa de maior odd, a linha, a odd e o horário da coleta."""
    comps = _compares(day_dir)
    rows = []
    for r in sel.itertuples():
        st = _utc(r.start_utc)
        best = None
        for c in comps:
            if c._fetched.iloc[0] >= st:
                continue
            m = c[(c.game_id.astype(str) == str(r.game_id)) & (c.player_id.astype("int64") == int(r.player_id)) & (c.metric == r.metric) & (c.side == r.side)]
            if len(m):
                best = m
        if best is None:
            rows.append(dict(status_preco="sem_coleta", casa=None, linha_preco=np.nan, odd_casa=np.nan, coleta_preco_utc=None))
            continue
        ft = best._fetched.iloc[0].isoformat()
        same = best[np.isclose(pd.to_numeric(best.get("our_line", pd.Series(np.nan, index=best.index)), errors="coerce").fillna(-1), float(r.line))] \
            if "our_line" in best.columns else best.iloc[0:0]
        pick = None
        for k in ("vale", "nao_vale"):
            x = same[same.status == k]
            if len(x):
                pick = (k, x.sort_values("book_odds", ascending=False).iloc[0])
                break
        if pick is None:
            sts = set(best.status)
            k = "outra_linha" if sts & {"vale", "nao_vale"} else next((s for s in STATUS_ORDER if s in sts), "sem_mercado")
            rows.append(dict(status_preco=k, casa=None, linha_preco=np.nan, odd_casa=np.nan, coleta_preco_utc=ft))
            continue
        k, x = pick
        rows.append(dict(status_preco=k, casa=x.bookmaker, linha_preco=float(x.book_line), odd_casa=float(x.book_odds), coleta_preco_utc=ft))
    return pd.concat([sel.reset_index(drop=True), pd.DataFrame(rows, index=range(len(sel)))], axis=1)


def _compares_br(day_dir):
    """Coletas da Betano/bet365 que decidem a A1: só as do T-60/T-30 (a do T-15, pós-escalação, é registro e auditoria)."""
    out = []
    fs = [f for m in ("T60", "T30") for f in Path(day_dir).glob(f"BDH_*_{m}_ODDSBR_COMPARA_*.csv")]
    for f in sorted(fs, key=lambda p: p.stem.rsplit("_", 1)[-1]):
        c = pd.read_csv(f, dtype={"game_id": str})
        if c.empty:
            continue
        c["_fetched"] = pd.to_datetime(c.fetched_at_utc, utc=True)
        out.append(c)
    return out


def price_status_br(sel, day_dir):
    """Status A1 pela Betano/bet365: última coleta T-60/T-30 antes do início em que o JOGO teve preço (status ≠ sem_coleta);
    nela, a linha do mesmo jogador, métrica, lado e linha exata. Jogo sem coleta → None (a SportsGameOdds fica de reserva)."""
    comps = _compares_br(day_dir)
    rows = []
    for r in sel.itertuples():
        st = _utc(r.start_utc)
        hit = None
        for c in comps:
            if c._fetched.iloc[0] >= st:
                continue
            g = c[(c.game_id.astype(str) == str(r.game_id)) & (c.status != "sem_coleta")]
            if not len(g):
                continue
            m = g[(g.player_id.astype("int64") == int(r.player_id)) & (g.metric == r.metric) & (g.side == r.side)
                  & np.isclose(g.line.astype(float), float(r.line))]
            hit = (m.iloc[0] if len(m) else None, g._fetched.iloc[0].isoformat())
        if hit is None:
            rows.append(None)
            continue
        m, ft = hit
        if m is None:
            rows.append(dict(status="sem_linha", casa=None, odd=np.nan, bt=np.nan, b3=np.nan, ft=ft, aj={}))
        else:
            rows.append(dict(status=m.status, casa=m.get("casa") if isinstance(m.get("casa"), str) else None,
                             odd=float(m.odd_casa) if pd.notna(m.get("odd_casa")) else np.nan,
                             bt=float(m.betano_odd) if pd.notna(m.get("betano_odd")) else np.nan,
                             b3=float(m.bet365_odd) if pd.notna(m.get("bet365_odd")) else np.nan, ft=ft,
                             aj={k: m.get(k) for k in AJ_COLS if k in m.index and pd.notna(m.get(k))}))
    return rows


AJ_COLS = ("chance_mercado", "fonte_chance_mercado", "chance_ajustada", "odd_min_ajustada", "passaria_ajustada")


def apply_br(x, day_dir):
    """Troca o status A1 pelo da Betano/bet365 onde o jogo teve coleta; guarda o da SportsGameOdds em *_sgo (auditoria paralela)."""
    x = x.copy()
    for c in ("status_preco", "casa", "linha_preco", "odd_casa", "coleta_preco_utc"):
        x[c + "_sgo"] = x[c]
    x["fonte_preco"], x["betano_odd"], x["bet365_odd"] = "sgo_reserva", np.nan, np.nan
    for c in AJ_COLS:
        x[c] = pd.Series([None] * len(x), dtype=object)
    x["casa"] = x["casa"].astype(object)
    x["coleta_preco_utc"] = x["coleta_preco_utc"].astype(object)
    x["status_preco"] = x["status_preco"].astype(object)
    for i, b in enumerate(price_status_br(x, day_dir)):
        if b is None:
            continue
        x.loc[i, ["fonte_preco", "status_preco", "casa", "coleta_preco_utc"]] = ["betano_bet365", b["status"], b["casa"], b["ft"]]
        x.loc[i, ["linha_preco", "odd_casa", "betano_odd", "bet365_odd"]] = [float(x.line.iloc[i]) if b["casa"] else np.nan, b["odd"], b["bt"], b["b3"]]
        for k, v in b.get("aj", {}).items():
            x.at[i, k] = v
    return x


def annotate(g, day_dir, market=None):
    """Seleções finais conferidas (routine.grade) + status A1 + campos A2. Não altera nenhuma coluna existente.
    Desde BR_START, o status A1 vem da Betano/bet365 (linha exata); o da SportsGameOdds fica nas colunas *_sgo."""
    if g is None or g.empty:
        return g
    x = price_status(g, day_dir)
    if str(g.target_date.iloc[0]) >= BR_START:
        x = apply_br(x, day_dir)
    x = match_market(x, load_market(day_dir) if market is None else market)
    x = book_fields(x)
    ok = x.status_preco == "vale"
    hit_book = np.where(x.side == "Over", x.real > x.linha_preco, x.real < x.linha_preco)
    played = (x.resultado != "não jogou") & pd.to_numeric(x.real, errors="coerce").notna()
    x["retorno_casa"] = np.where(ok & played, np.where(hit_book, x.odd_casa - 1, -1.0), np.nan)
    if "status_preco_sgo" in x:
        ok2 = x.status_preco_sgo == "vale"
        lp2 = pd.to_numeric(x.linha_preco_sgo, errors="coerce")
        hit2 = np.where(x.side == "Over", x.real > lp2, x.real < lp2)
        x["retorno_sgo"] = np.where(ok2 & played, np.where(hit2, pd.to_numeric(x.odd_casa_sgo, errors="coerce") - 1, -1.0), np.nan)
    if "passaria_ajustada" in x:   # odd mínima ajustada pelo mercado (registro paralelo, Eduardo 12/12): mesma odd e linha da Betano/bet365
        ok3 = x.passaria_ajustada.map(lambda v: str(v).lower() == "true").astype(bool) & (x.fonte_preco == "betano_bet365")
        x["retorno_ajustada"] = np.where(ok3 & played, np.where(hit_book, x.odd_casa - 1, -1.0), np.nan)
    x["regra"] = "A1" if str(g.target_date.iloc[0]) >= A1_START else "anterior_A1"
    return x


def official(x, day):
    """Seleções oficiais da rodada: a partir de A1_START, só as com preço real ('vale')."""
    if x is None or x.empty or str(day) < A1_START:
        return x
    return x[x.status_preco == "vale"].reset_index(drop=True)


def record_prices(records, day, x):
    """Grava as leituras finais da rodada (com e sem preço) uma única vez em ops/selecoes_preco.csv."""
    f = Path(records).joinpath(*PRICE_LEDGER)
    old = pd.read_csv(f, dtype={"game_id": str}) if f.exists() else pd.DataFrame()
    if x is None or x.empty or (len(old) and day in set(old.target_date.astype(str))):
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    x.reindex(columns=PRICE_COLS).to_csv(f, mode="a", header=not f.exists(), index=False)
    return True


def record_prices_br(records, day, x):
    """Desde BR_START: preço da Betano/bet365 e da SportsGameOdds lado a lado, uma vez por rodada (ops/selecoes_preco_br.csv)."""
    f = Path(records).joinpath(*BR_LEDGER)
    if x is None or x.empty or str(day) < BR_START or "status_preco_sgo" not in x:
        return False
    if f.exists() and day in set(pd.read_csv(f, usecols=["target_date"]).target_date.astype(str)):
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    x.reindex(columns=BR_COLS).to_csv(f, mode="a", header=not f.exists(), index=False)
    return True


def br_block_html(x_round, hist):
    """Bloco da auditoria (Eduardo 12/12): regra Betano/bet365 × regra SportsGameOdds, na rodada e no acumulado desde BR_START."""
    def stats(d, st, ret, chance="chance"):
        v = d[d[st] == "vale"] if st != "passaria_ajustada" else d[d[st].map(lambda q: str(q).lower() == "true") & (d.fonte_preco == "betano_bet365")]
        r = pd.to_numeric(v[ret], errors="coerce").dropna() if ret in v else pd.Series(dtype=float)
        k = int((v.resultado == "bateu").sum())
        n = int(v.resultado.isin(["bateu", "não bateu"]).sum())
        esp = pd.to_numeric(v[v.resultado.isin(["bateu", "não bateu"])].get(chance, pd.Series(dtype=float)), errors="coerce").mean() if n else np.nan
        dif = (k / n - esp) * 100 if n and np.isfinite(esp) else np.nan
        return (f"<td class='n'>{len(v)}</td><td class='n'>{k}/{n} ({pc(k / n if n else np.nan)})</td><td class='n'>{pc(esp)}</td>"
                f"<td class='n'>{sg(dif)} p.p.</td><td class='n'>{sg(100 * r.mean()) + '%' if len(r) else '—'}</td><td class='n'>{int((v.side == 'Under').sum())}</td>")
    H = ["<h2 id='casa-br'>Betano/bet365 × SportsGameOdds</h2>",
         f"<p class='mu'>Desde {pd.Timestamp(BR_START):%d/%m} a seleção oficial exige que a Betano ou a bet365 paguem a odd mínima na mesma linha e no mesmo lado "
         "(bet365 só no Over, degrau exato). A regra antiga, com a SportsGameOdds, segue calculada em paralelo para a comparação de ~2 semanas. "
         "Retorno = 1 unidade na odd gravada de cada fonte. Jogo sem coleta da Betano/bet365 usa a SportsGameOdds como reserva. "
         "Odd mínima ajustada (só registro, desde 12/12): chance = 0,5 × motor + 0,5 × mercado sem margem (Betano na linha exata, senão consenso "
         "da SportsGameOdds), odd mínima = 1 ÷ chance com piso de 1,30; o esperado dessa linha usa a chance ajustada.</p>"]
    head = ("<tr><th>Grupo</th><th>Regra</th><th class='n'>Seleções</th><th class='n'>Bateram</th><th class='n'>Esperado</th><th class='n'>Real − esperado</th>"
            "<th class='n'>Retorno</th><th class='n'>Under</th></tr>")
    trs = []
    for lab, d in (("Rodada", x_round), ("Acumulado", hist)):
        if d is None or not len(d) or "status_preco_sgo" not in d:
            continue
        trs.append(f"<tr><td>{lab} ({len(d)} leituras)</td><td>Betano/bet365</td>{stats(d, 'status_preco', 'retorno_casa')}</tr>")
        trs.append(f"<tr><td></td><td>SportsGameOdds</td>{stats(d, 'status_preco_sgo', 'retorno_sgo')}</tr>")
        if "passaria_ajustada" in d:
            trs.append(f"<tr><td></td><td>Betano/bet365 com odd mínima ajustada (registro paralelo)</td>"
                       f"{stats(d, 'passaria_ajustada', 'retorno_ajustada', 'chance_ajustada')}</tr>")
            for mt, dm in d.groupby(d.get("fonte_chance_mercado", pd.Series(index=d.index, dtype=object)).fillna("sem")):
                if mt != "sem":   # Eduardo 12/12: separar o método da chance do mercado (margem estimada nos degraus)
                    trs.append(f"<tr><td></td><td class='mu'>· ajustada, método {e(mt)}</td>{stats(dm, 'passaria_ajustada', 'retorno_ajustada', 'chance_ajustada')}</tr>")
    if not trs:
        return ""
    H.append(f"<div class='tw'><table><thead>{head}</thead><tbody>{''.join(trs)}</tbody></table></div>")
    d = x_round if x_round is not None and len(x_round) and "status_preco_sgo" in x_round else hist
    both = d[pd.to_numeric(d.betano_odd, errors="coerce").notna() & pd.to_numeric(d.odd_casa_sgo, errors="coerce").notna()
             & np.isclose(pd.to_numeric(d.linha_preco_sgo, errors="coerce").fillna(-1), d.line.astype(float))]
    if len(both):
        dif = (pd.to_numeric(both.betano_odd) / pd.to_numeric(both.odd_casa_sgo) - 1) * 100
        H.append(f"<p class='mu'>Mesma linha nas duas fontes ({len(both)} leituras): a odd da Betano ficou, na mediana, {sg(float(dif.median()))}% "
                 "em relação à melhor casa americana da SportsGameOdds.</p>")
    lost = d[(d.side == "Under") & (d.status_preco_sgo == "vale") & (d.status_preco != "vale")]
    if len(lost):
        H.append(f"<p class='mu'>Under que a SportsGameOdds selecionaria e a Betano/bet365 cortou: {len(lost)} "
                 f"({int((lost.resultado == 'bateu').sum())} bateram).</p>")
    return "".join(H)


def backfill_prices(records, sel_ledger, skip=()):
    """Rodadas já conferidas antes desta regra existir: registra uma vez, a partir dos arquivos pré-jogo e do resultado já gravado
    em selecoes_resultado.csv (marcadas 'anterior_A1'; o registro original não muda)."""
    sl = Path(sel_ledger)
    if not sl.exists():
        return []
    L = pd.read_csv(sl, dtype={"game_id": str})
    f = Path(records).joinpath(*PRICE_LEDGER)
    done = set(pd.read_csv(f).target_date.astype(str)) if f.exists() else set()
    out = []
    for d in sorted(set(L.target_date.astype(str)) - done - set(skip)):
        if d >= A1_START:   # rodadas com A1 gravam o preço no dia da conferência (o livro delas só tem as 'vale')
            continue
        day_dir = Path(records) / "reports" / d
        if not day_dir.exists():
            continue
        x = annotate(L[L.target_date.astype(str) == d].reset_index(drop=True), day_dir)
        if record_prices(records, d, x):
            out.append(d)
    return out


# ------------------------------------------------------------------ estatística
def boot_games(df, col, minus=None, n=2000, seed=7, game_col="game_id"):
    """IC de 90% por reamostragem de jogos (o jogo inteiro entra ou sai junto) para média(col) − média(minus).
    Vetorizado: soma por jogo e sorteio de jogos com reposição."""
    d = df[pd.to_numeric(df[col], errors="coerce").notna()]
    if d.empty:
        return np.nan, np.nan
    key = d[game_col].astype(str) + "|" + (d["target_date"].astype(str) if "target_date" in d else "")
    a = pd.to_numeric(d[col]).astype(float) - (pd.to_numeric(d[minus]).astype(float) if minus else 0.0)
    g = pd.DataFrame(dict(k=key.to_numpy(), a=a.to_numpy())).groupby("k").a.agg(["sum", "count"])
    if len(g) < 2:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(g), (n, len(g)))
    S, C = g["sum"].to_numpy()[idx].sum(1), g["count"].to_numpy()[idx].sum(1)
    v = S / C
    return float(np.percentile(v, 5)), float(np.percentile(v, 95))


def book_summary(x, n=2000):
    """Acerto na linha da casa × prob_casa e retorno por unidade, com IC 90% por jogos."""
    v = x[x.acerto_linha_casa.notna()].copy()
    if v.empty:
        return None
    v["ok"] = v.acerto_linha_casa.astype(float)
    return dict(n=len(v), hit=v.ok.mean(), exp=v.prob_casa.mean(), diff=v.ok.mean() - v.prob_casa.mean(), diff_ci=boot_games(v, "ok", "prob_casa", n),
                ret=v.retorno.mean(), ret_ci=boot_games(v, "retorno", None, n), rounds=v.target_date.nunique() if "target_date" in v else 1, games=v.game_id.nunique())


def model_summary(x):
    v = x[x.resultado.isin(["bateu", "não bateu"])]
    if v.empty:
        return None
    return dict(n=len(v), hit=(v.resultado == "bateu").mean(), exp=v.chance.mean())


# ------------------------------------------------------------------ HTML
def _status_table(x, title):
    rows = []
    for k in STATUS_ORDER:
        y = x[x.status_preco == k]
        if y.empty:
            continue
        j = y[y.resultado.isin(["bateu", "não bateu"])]
        h = int((j.resultado == "bateu").sum())
        rows.append(f"<tr><td>{e(STATUS_LBL[k])}</td><td class='n'>{len(y)}</td><td class='n'>{h} de {len(j)}</td></tr>")
    return (f"<h3>{e(title)}</h3><div class='tw'><table><thead><tr><th>Status do preço na última coleta</th><th class='n'>Leituras</th>"
            f"<th class='n'>Bateram (nossa linha)</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>")


def _quadro(groups):
    trs = []
    for lab, x in groups:
        m, b = model_summary(x), book_summary(x)
        if m is None and b is None:
            continue
        mc = f"<td class='n'>{m['n']}</td><td class='n'>{pc(m['hit'], 1)}</td><td class='n'>{pc(m['exp'], 1)}</td>" if m else "<td>—</td><td>—</td><td>—</td>"
        if b:
            lo, hi = b["diff_ci"]
            rl, rh = b["ret_ci"]
            bc = (f"<td class='n'>{b['n']}</td><td class='n'>{pc(b['hit'], 1)}</td><td class='n'>{pc(b['exp'], 1)}</td>"
                  f"<td class='n'>{sg(100 * b['diff'])} <span class='mu'>({sg(100 * lo)} a {sg(100 * hi)})</span></td>"
                  f"<td class='n'>{sg(100 * b['ret'])}% <span class='mu'>({sg(100 * rl)}% a {sg(100 * rh)}%)</span></td>")
        else:
            bc = "<td colspan='5' class='mu'>sem linha da casa</td>"
        trs.append(f"<tr><td>{e(lab)}</td>{mc}{bc}</tr>")
    return ("<div class='tw'><table><thead><tr><th rowspan='2'>Grupo</th><th colspan='3'>Na nossa linha (contra o modelo)</th>"
            "<th colspan='5'>Na linha da casa (contra a casa)</th></tr><tr><th class='n'>n</th><th class='n'>Acerto</th><th class='n'>Esperado modelo</th>"
            "<th class='n'>n</th><th class='n'>Acerto</th><th class='n'>Esperado casa</th><th class='n'>Diferença p.p. (IC 90%)</th><th class='n'>Retorno/unid. (IC 90%)</th></tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table></div>")


def block_html(x_round, hist, day):
    """Bloco da auditoria: A1 (contagem por status) e A2 (contra a casa), na rodada e no acumulado."""
    d = pd.Timestamp(day)
    H = ["<h2 id='casa'>Preço real e resultado contra a casa</h2>"]
    rule = (f"<p class='mu'>Regra A1 (desde {pd.Timestamp(A1_START):%d/%m}): uma leitura só vira seleção se, na última coleta de odds antes do início, "
            "ao menos uma casa paga a odd mínima na mesma linha, lado e métrica. Sem isso, é ‘leitura sem preço’: fica registrada em "
            "ops/selecoes_preco.csv e fora da taxa de acerto das seleções. Rodadas anteriores a essa data seguem gravadas como foram; aqui elas "
            "aparecem reprocessadas só para comparação.</p>")
    H.append(rule)
    if x_round is not None and len(x_round):
        n_ok = int((x_round.status_preco == "vale").sum())
        H.append(f"<p><b>Rodada de {d:%d/%m}:</b> {len(x_round)} leituras finais; {n_ok} com preço real "
                 f"({'entram' if str(day) >= A1_START else 'entrariam'} como seleção) e {len(x_round) - n_ok} sem preço.</p>")
        H.append(_status_table(x_round, f"Leituras por status de preço · {d:%d/%m}"))
        trs = []
        for r in x_round.sort_values(["status_preco", "game", "player"]).itertuples():
            casa = (f"{e(r.casa)} {n1(r.linha_preco)} @ {n1(r.odd_casa, 2)}" if isinstance(r.casa, str) and r.casa else "—")
            lc = "—" if not np.isfinite(r.linha_casa) else f"{n1(r.linha_casa)} · {pc(r.prob_casa)}"
            ac = "—" if pd.isna(r.acerto_linha_casa) else ("✅" if bool(r.acerto_linha_casa) else "❌")
            ret = "—" if not np.isfinite(r.retorno) else sg(r.retorno, 2)
            ic = {"bateu": "✅", "não bateu": "❌"}.get(r.resultado, "➖")
            trs.append(f"<tr><td>{e(r.player)} <span class='mu'>{e(r.game)}</span></td><td>{'Mais' if r.side == 'Over' else 'Menos'} de {n1(r.line)} {e(ML.get(r.metric, r.metric))}</td>"
                       f"<td class='n'>{n1(r.odd_min, 2)}</td><td>{e(r.status_preco)}</td><td class='n'>{casa}</td><td class='n'>{ic} {n1(r.real)}</td>"
                       f"<td class='n'>{lc}</td><td class='n'>{ac}</td><td class='n'>{ret}</td></tr>")
        H.append("<details><summary>Leitura por leitura</summary><div class='tw'><table><thead><tr><th>Jogador</th><th>Nossa linha</th><th class='n'>Odd mín.</th>"
                 "<th>Status</th><th class='n'>Casa · linha @ odd</th><th class='n'>Real</th><th class='n'>Linha da casa · prob. casa</th>"
                 f"<th class='n'>Acerto na linha da casa</th><th class='n'>Retorno</th></tr></thead><tbody>{''.join(trs)}</tbody></table></div></details>")
    if hist is not None and len(hist):
        h = hist.copy()
        rounds = h.target_date.nunique()
        H.append(f"<h3>Acumulado ({rounds} rodada(s), {pd.Timestamp(h.target_date.min()):%d/%m} a {pd.Timestamp(h.target_date.max()):%d/%m})</h3>")
        H.append(_status_table(h, "Leituras por status de preço · acumulado"))
        groups = [("Todas as leituras finais", h), ("Só com preço real (vale)", h[h.status_preco == "vale"])]
        groups += [(ML.get(m, m).capitalize(), y) for m, y in h.groupby("metric")]
        H.append(_quadro(groups))
        v = h[(h.status_preco == "vale") & np.isfinite(pd.to_numeric(h.retorno_casa, errors="coerce"))]
        if len(v):
            H.append(f"<p class='mu'>As {len(v)} leituras com preço real renderam {sg(100 * pd.to_numeric(v.retorno_casa).mean())}% por unidade na odd da casa gravada "
                     f"(odd média {n1(v.odd_casa.mean(), 2)}).</p>")
        H.append("<p class='mu'>Linha da casa = linha principal de consenso (bookOverUnder) na última coleta antes do jogo. Esperado casa = probabilidade do lado "
                 "sem a margem: (1 ÷ odd do lado) ÷ (1 ÷ odd do over + 1 ÷ odd do under). Retorno: 1 unidade na odd de consenso gravada, +(odd − 1) se bateu, −1 se não. "
                 "Intervalos de 90% por reamostragem de jogos (2.000 repetições). O quadro contra o modelo fica ao lado e não é reescrito.</p>")
    return "".join(H)


# ------------------------------------------------------------------ disponibilidade
def minutes_by_band(ledger_dir, upto_day):
    """Erro médio absoluto dos minutos do V3 por faixa projetada (livro de confirmação, só quem jogou e conta para o livro)."""
    fs = sorted(f for f in Path(ledger_dir).glob("20*.csv") if f.stem <= str(upto_day))
    if not fs:
        return None
    L = pd.concat([pd.read_csv(f, usecols=lambda c: c in ("target_date", "v3_min", "real_min", "played", "counts_for_confirmation")) for f in fs], ignore_index=True)
    L = L[L.counts_for_confirmation.astype(str).str.lower().eq("true") & L.real_min.notna()]
    if L.empty:
        return None
    L["err"] = (L.real_min - L.v3_min).abs()
    out = []
    for lo, hi, lab in BANDS:
        for scope, y in (("rodada", L[L.target_date.astype(str) == str(upto_day)]), ("acumulado", L)):
            z = y[(y.v3_min >= lo) & (y.v3_min < hi)]
            out.append(dict(faixa=lab, escopo=scope, n=len(z), mae=z.err.mean() if len(z) else np.nan))
    return pd.DataFrame(out), L.target_date.nunique(), len(L)


def minutes_html(res, day):
    if res is None:
        return ""
    t, rounds, n = res
    trs = []
    for lab in [b[2] for b in BANDS]:
        a = t[(t.faixa == lab) & (t.escopo == "rodada")].iloc[0]
        b = t[(t.faixa == lab) & (t.escopo == "acumulado")].iloc[0]
        trs.append(f"<tr><td>{e(lab)}</td><td class='n'>{n1(a.mae)} min <span class='mu'>(n={a.n})</span></td><td class='n'>{n1(b.mae)} min <span class='mu'>(n={b.n})</span></td></tr>")
    return ("<h3>Erro de minutos do V3 por faixa projetada</h3><div class='tw'><table><thead><tr><th>Minutos projetados</th>"
            f"<th class='n'>Rodada {pd.Timestamp(day):%d/%m}</th><th class='n'>Acumulado ({rounds} rodadas, {n} jogador-jogos)</th></tr></thead><tbody>{''.join(trs)}</tbody></table></div>"
            "<p class='mu'>Erro médio absoluto entre os minutos do V3 e os reais, no livro de confirmação (só quem jogou). Medido em toda auditoria; "
            "nenhum ajuste matemático sai daqui.</p>")


def unprojected(market, projected_keys, act_by_key=None):
    """'Casa precifica, BDH não projeta': jogadores com linha na casa e sem projeção válida no BDH. Só descritivo."""
    if market is None or market.empty:
        return pd.DataFrame()
    m = market[~market.key.isin(projected_keys)]
    if m.empty:
        return pd.DataFrame()
    rows = []
    for k, y in m.groupby("key"):
        r = dict(key=k, name=y.name.iloc[0], team_sgo=y.team_sgo.iloc[0], start=y.start.min(),
                 mercados="; ".join(f"{ML.get(a.metric, a.metric)} {n1(a.line)}" for a in y.sort_values("metric").itertuples()))
        if act_by_key is not None:
            r["min_real"] = act_by_key.get(k, np.nan)
        rows.append(r)
    return pd.DataFrame(rows).sort_values(["start", "name"]).reset_index(drop=True)


def unprojected_html(u, scope="rodada"):
    if u is None or u.empty:
        return "<h3>Casa precifica, BDH não projeta</h3><p class='mu'>Nenhum jogador com linha na casa ficou sem projeção.</p>"
    lis = "".join(f"<li><b>{e(r.name)}</b> <span class='mu'>{e(str(r.team_sgo).replace('_NBA', '').replace('_', ' ').title())}</span> · {e(r.mercados)}"
                  + (f" · jogou {n1(r.min_real)} min" if "min_real" in u and np.isfinite(r.min_real) and r.min_real > 0 else
                     (" · não jogou" if "min_real" in u and np.isfinite(r.min_real) else "")) + "</li>" for r in u.itertuples())
    return (f"<h3>Casa precifica, BDH não projeta ({len(u)})</h3><ul>{lis}</ul><p class='mu'>Jogadores com linha na casa (ODDS_RAW da {e(scope)}) e sem projeção "
            "válida no BDH. Alerta descritivo: indica minutos que a casa espera e o motor não vê (retorno, troca, base desatualizada). Nada é ajustado.</p>")
