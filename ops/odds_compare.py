"""BDH — comparação PÓS-MODELO: odd da casa (SportsGameOdds) × odd mínima do nosso modelo.

Regra do spec mestre: linhas e odds de casas NUNCA entram no motor. Este script só roda depois que o relatório de
confronto (ops/matchup_report.py) já gravou as seleções (CSV *_SELECOES_*) e a página; ele lê essas seleções, busca as
odds na SportsGameOdds e marca, para cada linha 🔎 Buscar, se alguma casa paga a nossa odd mínima ou mais.
Tudo o que vem da casa fica arquivado com o horário da busca (JSON bruto + CSV da comparação).

Plano gratuito (Amateur): 10 requisições/minuto e 2.500 objetos por mês (1 evento = 1 objeto; atualização a cada ~10 min).
Por isso: só busca os jogos da janela do relatório, uma página por execução, com teto diário e mensal de objetos
registrado num livro-caixa (ops/odds_usage.csv na branch de registros).

A chave vem só da variável de ambiente SPORTSGAMEODDS_API_KEY, vai no cabeçalho x-api-key e nunca é impressa.

Uso: python ops/odds_compare.py --out <pasta de relatórios do dia> --mode T60 --ledger <csv> [--raw-json arquivo (teste, sem rede)]
"""
import argparse
import html
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

API = "https://api.sportsgameodds.com/v2/events/"
SP = ZoneInfo("America/Sao_Paulo")
STAT = dict(pts="points", reb="rebounds", ast="assists", fg3m="threePointersMade")   # statIDs da SportsGameOdds (NBA)
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
BOOK = dict(fanduel="FanDuel", draftkings="DraftKings", betmgm="BetMGM", caesars="Caesars", espnbet="ESPN BET", bovada="Bovada",
            unibet="Unibet", pointsbet="PointsBet", williamhill="William Hill")
DAY_CAP = int(os.environ.get("SGO_DAY_CAP_OBJECTS", "60"))       # T-60/T-30 ~30/dia + coleta da manhã ~12 (03/12: era 40)
MONTH_CAP = int(os.environ.get("SGO_MONTH_CAP_OBJECTS", "2000"))  # plano gratuito: 2.500/mês; reserva de 500 para testes manuais


def e(x):
    return html.escape(str(x))


def american_to_decimal(s):
    """'-110' → 1.91; '+150' → 2.50. Retorna None se não for número."""
    try:
        a = float(str(s).replace("+", ""))
    except (TypeError, ValueError):
        return None
    if a == 0:
        return None
    return round(1 + (a / 100 if a > 0 else 100 / -a), 3)


def norm_name(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z ]", " ", s.replace(".", "").replace("'", ""))
    return " ".join(w for w in s.split() if w not in ("jr", "sr", "ii", "iii", "iv"))


# Apelidos: o mesmo jogador com nomes diferentes na casa e na base (Eduardo, 03/12). Chave e valor já normalizados;
# os dois lados viram o nome da base. Acrescentar aqui quando a auditoria mostrar 'sem_jogador' por diferença de nome.
ALIASES = {
    "herb jones": "herbert jones",
    "alexandre sarr": "alex sarr",
}


def name_key(s):
    """Nome normalizado + tabela de apelidos: é a chave da junção entre casa e base."""
    k = norm_name(s)
    return ALIASES.get(k, k)


# ------------------------------------------------------------------ orçamento (livro-caixa só por acréscimo)
def budget(ledger, now):
    if not ledger.exists():
        return 0, 0
    lg = pd.read_csv(ledger)
    if lg.empty:
        return 0, 0
    t = pd.to_datetime(lg.fetched_at_utc, utc=True)
    day = int(lg.objects[t.dt.date == now.date()].sum())
    month = int(lg.objects[t > now - pd.Timedelta(days=30)].sum())
    return day, month


def log_usage(ledger, row):
    ledger.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([row]).to_csv(ledger, mode="a", header=not ledger.exists(), index=False)


# ------------------------------------------------------------------ busca
def fetch_events(key, starts_after, starts_before, limit):
    """Uma requisição: eventos NBA com odds abertas que começam na janela. Nunca imprime a chave."""
    # includeAltLines (INTEL-1.1, 07/12): linhas alternativas por casa no mesmo objeto (custo de objetos igual: 1 evento = 1 objeto);
    # os campos principais (odds/overUnder de cada casa) não mudam, a escada alternativa vem em byBookmaker.<casa>.altLines
    params = dict(leagueID="NBA", oddsAvailable="true", includeAltLines="true", startsAfter=starts_after, startsBefore=starts_before, limit=str(limit))
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params), headers={"x-api-key": key, "accept": "application/json",
                                                                                     "user-agent": "bdh-odds-compare"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = json.loads(r.read().decode())
            return r.status, params, body
    except urllib.error.HTTPError as ex:
        try:
            msg = json.loads(ex.read().decode()).get("error", "")
        except Exception:  # noqa: BLE001
            msg = ""
        return ex.code, params, dict(success=False, error=str(msg)[:200])
    except (urllib.error.URLError, TimeoutError) as ex:
        return 0, params, dict(success=False, error=type(ex).__name__)


# ------------------------------------------------------------------ comparação
def find_player(events, start_utc, player):
    """Evento que começa até 45 min do horário do nosso jogo e tem um jogador com o mesmo nome normalizado."""
    target = name_key(player)
    for ev in events:
        st = (ev.get("status") or {}).get("startsAt")
        if st and abs((pd.Timestamp(st) - pd.Timestamp(start_utc)).total_seconds()) > 45 * 60:
            continue
        for pid, p in (ev.get("players") or {}).items():
            nm = p.get("name") or f"{p.get('firstName', '')} {p.get('lastName', '')}"
            if name_key(nm) == target:
                return ev, pid
    return None, None


def compare(sel, events, fetched_at):
    """Para cada (jogador, estatística, lado) das seleções: cada casa com linha e odd; a odd mínima aplicável vem do degrau
    do nosso modelo com a mesma linha, ou de um degrau mais difícil (mínima conservadora). Linha da casa mais difícil que
    todos os nossos degraus = fora da faixa (não avaliada)."""
    rows = []
    for (gid, pid_our, metric, side), g in sel.groupby(["game_id", "player_id", "metric", "side"], sort=False):
        f = g.iloc[0]
        rungs = sorted(zip(g.line.astype(float), g.odd_min.astype(float), g.chance.astype(float)))
        base = dict(game_id=gid, game=f.game, tip=f.tip, player_id=pid_our, player=f.player, team=f.team, metric=metric, side=side,
                    our_lines=" · ".join(f"{L:g}@{o:.2f}" for L, o, _ in rungs), fetched_at_utc=fetched_at)
        ev, sgo_pid = find_player(events, f.start_utc, f.player)
        if ev is None:
            rows.append(dict(base, status="sem_jogador", note="jogador não encontrado nas odds da casa"))
            continue
        odd_id = f"{STAT[metric]}-{sgo_pid}-game-ou-{side.lower()}"
        od = (ev.get("odds") or {}).get(odd_id)
        if not od:
            rows.append(dict(base, status="sem_mercado", sgo_event=ev.get("eventID"), odd_id=odd_id, note="mercado não aberto na casa"))
            continue
        any_book = False
        for bk, b in (od.get("byBookmaker") or {}).items():
            if b.get("available") is False or b.get("overUnder") in (None, "") or b.get("odds") in (None, ""):
                continue
            try:
                B = float(b["overUnder"])
            except ValueError:
                continue
            dec = american_to_decimal(b["odds"])
            if dec is None:
                continue
            any_book = True
            # Over: chance(X > B) ≥ chance(X > L) se B ≤ L → usa o menor degrau L ≥ B. Under: o maior degrau L ≤ B.
            if side == "Over":
                cand = [r for r in rungs if r[0] >= B]
                rung = cand[0] if cand else None
            else:
                cand = [r for r in rungs if r[0] <= B]
                rung = cand[-1] if cand else None
            r = dict(base, sgo_event=ev.get("eventID"), odd_id=odd_id, bookmaker=bk, book_line=B, book_odds_american=b["odds"], book_odds=dec,
                     book_updated_at=b.get("lastUpdatedAt"), consensus_line=od.get("bookOverUnder"), consensus_odds=american_to_decimal(od.get("bookOdds")),
                     fair_odds=american_to_decimal(od.get("fairOdds")))
            if rung is None:
                rows.append(dict(r, status="fora_da_faixa", note="linha da casa mais difícil que as nossas"))
            else:
                exact = rung[0] == B
                rows.append(dict(r, status="vale" if dec >= rung[1] else "nao_vale", our_line=rung[0], odd_min=rung[1], chance=rung[2],
                                 edge_pct=round(100 * (dec * rung[2] - 1), 1), note="mesma linha" if exact else "linha da casa mais fácil: mínima conservadora"))
        if not any_book:
            rows.append(dict(base, status="sem_mercado", sgo_event=ev.get("eventID"), odd_id=odd_id, note="nenhuma casa com odd disponível"))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ HTML
def section(cmp, fetched_at, note=None):
    when = pd.Timestamp(fetched_at).tz_convert(SP)
    out = ["<section class='tab' id='casas'><div class='band'><b>Casas × nosso modelo</b> (SportsGameOdds, plano gratuito; odds atualizadas a cada ~10 min pela fonte). "
           f"Buscadas às <b>{when:%Hh%M}</b> (Brasília). Comparação feita <b>depois</b> do modelo: nenhuma odd de casa entra no motor. "
           "<b>▲</b> = casa acima da odd teórica de equilíbrio do modelo; <b>▼</b> = casa abaixo. Linha da casa mais fácil que a nossa: compara com a odd teórica da nossa linha (comparação conservadora). "
           "As odds da casa podem ter mudado depois da busca. Odd teórica não comprova vantagem real.</div>"]
    if note:
        out.append(f"<p class='mu'>{e(note)}</p>")
    if cmp is None or cmp.empty:
        out.append("<p>Sem comparação nesta execução.</p></section>")
        return "".join(out), dict(vale=0, nao_vale=0)
    cnt = dict(vale=int((cmp.status == "vale").sum()), nao_vale=int((cmp.status == "nao_vale").sum()))
    out.append(f"<div class='kpis'><div class='kpi'><b class='g'>{cnt['vale']}</b>casa acima</div><div class='kpi'><b class='r'>{cnt['nao_vale']}</b>casa abaixo</div></div>")
    order = dict(vale=0, nao_vale=1, fora_da_faixa=2, sem_mercado=3, sem_jogador=4)
    keys = cmp.groupby(["game", "tip", "player", "team", "metric", "side", "our_lines"], sort=False)
    blocks = []
    for (game, tip, player, team, metric, side, ours), g in keys:
        g = g.assign(_o=g.status.map(order)).sort_values(["_o", "book_odds"], ascending=[True, False])
        rank = g._o.min()
        head = (f"<div class='card'><div class='nm'>{e(player)} ({e(team)}) · {e(side)} {e(ML.get(metric, metric))} <span class='mu'>{e(game)} {e(tip)}</span></div>"
                f"<div class='mu'>Nossas linhas @ odd teórica de equilíbrio: {e(ours)}</div>")
        if g.status.iloc[0] in ("sem_jogador", "sem_mercado") and len(g) == 1:
            blocks.append((rank, head + f"<p class='mu'>{e(g.note.iloc[0])}.</p></div>"))
            continue
        trs = []
        for x in g.itertuples():
            mark = dict(vale="▲ casa acima da odd teórica", nao_vale="▼ casa abaixo da odd teórica", fora_da_faixa="— fora da faixa").get(x.status, x.status)
            mn = f"{x.odd_min:.2f} (linha {x.our_line:g})" if pd.notna(getattr(x, "odd_min", None)) else "—"
            trs.append(f"<tr><td>{e(BOOK.get(x.bookmaker, x.bookmaker))}</td><td>{x.book_line:g}</td><td><b>{x.book_odds:.2f}</b> <span class='mu'>({e(x.book_odds_american)})</span></td>"
                       f"<td>{mn}</td><td>{mark}</td></tr>")
        cons = g.iloc[0]
        foot = (f"<div class='mu'>Consenso das casas: linha {e(cons.consensus_line)} a {cons.consensus_odds:.2f}" if pd.notna(cons.get("consensus_odds")) else "<div class='mu'>")
        foot += (f" · odd justa sem margem {cons.fair_odds:.2f}" if pd.notna(cons.get("fair_odds")) else "") + "</div>"
        blocks.append((rank, head + "<table style='width:100%;font-size:13px;border-collapse:collapse'><tr class='mu'><td>Casa</td><td>Linha</td><td>Odd</td><td>Nossa odd teórica</td><td></td></tr>"
                       + "".join(trs) + "</table>" + foot + "</div>"))
    out += [b for _, b in sorted(blocks, key=lambda x: x[0])]
    out.append("</section>")
    return "".join(out), cnt


def inject(page_path, sec):
    """Acrescenta a aba 'Casas' à página de confronto desta mesma execução (antes de ser gravada na branch de registros).
    Âncoras estáveis da página: <!--BDH:TABS_END--> e <!--BDH:SECTIONS_END-->; marcadores antigos da aba Combinados como reserva."""
    page = page_path.read_text(encoding="utf-8")
    if "id='casas'" in page:
        return False
    tabs, secs = "<!--BDH:TABS_END-->", "<!--BDH:SECTIONS_END-->"
    if tabs in page and secs in page:
        page = page.replace(tabs, "<button data-t='casas'>Casas</button>" + tabs, 1).replace(secs, sec + secs, 1)
    else:
        btn = "<button data-t='combinados'>Combinados</button>"
        anchor = "<section class='tab' id='combinados'>"
        if btn not in page or anchor not in page:
            return False
        page = page.replace(btn, btn + "<button data-t='casas'>Casas</button>", 1).replace(anchor, sec + anchor, 1)
    page_path.write_text(page, encoding="utf-8")
    return True


# ------------------------------------------------------------------ principal
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="pasta dos relatórios do dia (onde estão *_SELECOES_* e *_CONFRONTO_*)")
    ap.add_argument("--mode", default="T60")
    ap.add_argument("--ledger", required=True, help="CSV do orçamento de chamadas (só acrescenta)")
    ap.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", "local"))
    ap.add_argument("--raw-json", help="resposta salva da API (teste/reprocessamento, sem rede)")
    ap.add_argument("--newer", help="só considera SELECOES mais novos que este arquivo (ex.: daily.log da execução); "
                                    "evita reaproveitar as seleções de outra janela (incidente de 05/12)")
    z = ap.parse_args()
    out, ledger = Path(z.out), Path(z.ledger)
    sels = sorted(out.glob(f"BDH_*_{z.mode}_SELECOES_*.csv"))
    if z.newer and Path(z.newer).exists():
        ref = Path(z.newer).stat().st_mtime
        sels = [p for p in sels if p.stat().st_mtime > ref]
    if not sels:
        print(json.dumps(dict(odds="sem seleções nesta execução; nada a comparar")))
        return
    sel_path = sels[-1]
    stamp = sel_path.stem.rsplit("_", 1)[-1]
    prefix = sel_path.name.split("_SELECOES_")[0]
    page_path = out / f"{prefix}_CONFRONTO_{stamp}.html"
    sel = pd.read_csv(sel_path, dtype={"game_id": str})
    now = pd.Timestamp.now(tz="UTC")
    fetched_at = now.isoformat()

    if z.raw_json:
        raw = json.loads(Path(z.raw_json).read_text())
        events, fetched_at, note = raw.get("data", []), raw.get("fetched_at_utc", fetched_at), None
    else:
        key = os.environ.get("SPORTSGAMEODDS_API_KEY", "").strip()
        if not key:
            print("ODDS: segredo SPORTSGAMEODDS_API_KEY ausente — comparação com casas pulada")
            return
        raw_path = out / f"{prefix}_ODDS_RAW_{stamp}.json"
        if raw_path.exists():
            # registros são só acréscimo: a coleta pré-jogo deste stamp já existe e nunca é regravada
            print(json.dumps(dict(odds=f"{raw_path.name} já existe; coleta não repetida (nunca sobrescreve)")))
            return
        started = pd.to_datetime(sel.start_utc, utc=True) <= now
        if started.any():
            print(f"ODDS: {sel[started].game.nunique() if 'game' in sel else int(started.sum())} jogo(s) já iniciado(s) fora da coleta")
            sel = sel[~started]
        if sel.empty:
            print(json.dumps(dict(odds="todos os jogos destas seleções já começaram; nada a coletar")))
            return
        n_games = sel.game_id.nunique()
        day, month = budget(ledger, now)
        if day + n_games > DAY_CAP or month + n_games > MONTH_CAP:
            note = f"Orçamento do plano gratuito atingido (hoje {day}/{DAY_CAP}, 30 dias {month}/{MONTH_CAP} objetos): odds não buscadas nesta execução."
            print("::warning::" + note)
            events = None
        else:
            st = pd.to_datetime(sel.start_utc, utc=True)
            code, params, body = fetch_events(key, (st.min() - pd.Timedelta(minutes=5)).isoformat(), (st.max() + pd.Timedelta(minutes=5)).isoformat(), n_games + 2)
            ok = code == 200 and body.get("success", True)
            events = (body.get("data") or []) if ok else None
            log_usage(ledger, dict(fetched_at_utc=fetched_at, run_id=z.run_id, mode=z.mode, http=code, requests=1,
                                   objects=max(1, len(events or [])), games_requested=n_games))
            raw_path.write_text(json.dumps(dict(source="SportsGameOdds /v2/events", fetched_at_utc=fetched_at, http=code, params=params,
                                                note="arquivo de comparação pós-modelo; nunca usado pelo motor", **body), ensure_ascii=False), encoding="utf-8")
            note = None if events is not None else f"Falha ao buscar odds (HTTP {code}{': ' + body.get('error') if body.get('error') else ''})."
            if note:
                print("::warning::ODDS " + note)
    cmp = compare(sel, events, fetched_at) if events is not None else None
    if cmp is not None and not cmp.empty:
        cmp.insert(0, "record_type", "POST_MODEL_ODDS_COMPARISON")
        cmp.to_csv(out / f"{prefix}_ODDS_COMPARA_{stamp}.csv", index=False)
    sec, cnt = section(cmp, fetched_at, note)
    injected = page_path.exists() and inject(page_path, sec)
    if not injected:
        sec_plain = sec.replace(" class='tab'", "")
        (out / f"{prefix}_ODDS_{stamp}.html").write_text(
            f"<meta charset='utf-8'><title>BDH casas × modelo</title><div class='wrap'>{sec_plain}</div>", encoding="utf-8")
    print(json.dumps(dict(odds_events=None if events is None else len(events), rows=0 if cmp is None else len(cmp), **cnt, injected=injected)))


if __name__ == "__main__":
    main()
