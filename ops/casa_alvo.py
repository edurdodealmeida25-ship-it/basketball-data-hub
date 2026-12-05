"""BDH — medição no preço da casa em que o Eduardo aposta (Stake internacional). Pedido de 04/12/2026.

Só contabilidade, depois do modelo. Nada aqui entra no motor (V3 e V7.1 congelados em c75efdd), nem muda cartão, limiar,
regra A1 ou seleção. Este módulo não faz requisição: lê o que o BDH já gravou antes do jogo.

Por que existe: as odds gravadas vêm de casas americanas (FanDuel, DraftKings, BetMGM, Caesars, ESPN BET, Bovada) e o
Eduardo só consegue apostar na Stake. "Vale", retorno e acerto contra a linha, medidos no consenso dessas casas, só servem
para ele se a linha e a odd da Stake forem parecidas. Esta camada mede isso assim que a fonte entregar a Stake.

Entradas (todas gravadas antes do jogo):
  *_ODDS_RAW_*      linha e odd da casa-alvo em byBookmaker, na última coleta antes do início;
  *_ODDS_COMPARA_*  status de cada leitura só com as linhas da casa-alvo (vale / não vale / outra linha);
  *_SOMBRA_R_*      universo de mercados com projeção, média da temporada, leitura e linha de consenso.

Saídas (uma vez por rodada, só quando a casa-alvo veio na coleta):
  ops/casa_alvo_avaliacao.csv  mercados com preço na casa-alvo, conferidos nos dois preços;
  ops/casa_alvo_leituras.csv   leituras finais com o status do preço na casa-alvo.

Definições fixas em ops/casa_alvo.json (hash em cada linha gravada).
"""
import hashlib
import html as _h
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import book_audit as BA  # noqa: E402
import multipla as MP  # noqa: E402
import odds_compare as OC  # noqa: E402
import shadow_m as SM  # noqa: E402
import shadow_r as SR  # noqa: E402

CFG_PATH = HERE / "casa_alvo.json"
CFG = json.loads(CFG_PATH.read_text())
BOOK, NAME = CFG["casa"], CFG["nome"]
LEDGER = ("ops", "casa_alvo_avaliacao.csv")
READ_LEDGER = ("ops", "casa_alvo_leituras.csv")
PRICES = [("alvo", "linha_alvo", "odd_over_alvo", "odd_under_alvo"), ("consenso", "linha_casa", "odd_over", "odd_under")]
SIDES = [("modelo", "Lado do modelo (média do V7.1)"), ("temporada", "Lado da média da temporada"),
         ("under", "Under em tudo (controle)"), ("leitura", "Direção da leitura do BDH")]
READ_STATUS = [("vale", "vale (odd da casa igual ou acima da odd mínima)"), ("nao_vale", "não vale (odd da casa abaixo da odd mínima)"),
               ("linha_dificil", "só tem linha mais difícil que a da leitura"), ("sem_preco", "sem o mercado na casa")]
HARDER = {"outra_linha", "fora_da_faixa"}   # status do ODDS_COMPARA em que a casa só tem linha mais difícil que a da leitura
READ_COLS = ["target_date", "game_id", "game", "start_utc", "player_id", "player", "metric", "side", "line", "chance", "odd_min", "klass",
             "real", "resultado", "status_alvo", "linha_preco_alvo", "odd_alvo", "coleta_alvo_utc", "acerto_alvo", "retorno_alvo",
             "status_preco", "casa", "odd_casa", "param_version", "param_hash"]


def params_hash():
    return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()[:12]


# ------------------------------------------------------------------ preço da casa-alvo (ODDS_RAW)
def scan(day_dir, book=None, files=None):
    """Lê as coletas da rodada. Devolve (mercado da casa-alvo, casas presentes).
    Mercado: por evento, jogador e métrica, a última coleta antes do início em que a casa tem Over e Under na mesma linha."""
    book = book or BOOK
    rows, books = [], set()
    for f in (files if files is not None else sorted(Path(day_dir).glob("BDH_*_ODDS_RAW_*.json"))):
        try:
            _, offs = MP.parse_raw(f)
        except Exception:   # noqa: BLE001
            continue
        if offs.empty:
            continue
        offs = offs[offs.fetched < offs.start]
        books |= set(offs.book.astype(str))
        o = offs[(offs.book == book) & (offs.side == "Over") & offs.odd_opp.notna()]
        rows.append(o.rename(columns={"odd": "odd_over", "odd_opp": "odd_under"})[
            ["event", "start", "fetched", "raw_file", "name", "key", "metric", "line", "odd_over", "odd_under"]])
    cols = ["event", "start", "fetched", "raw_file", "name", "key", "metric", "line", "odd_over", "odd_under"]
    if not rows or not sum(len(r) for r in rows):
        return pd.DataFrame(columns=cols), books
    m = pd.concat(rows, ignore_index=True)
    return m.sort_values("fetched").groupby(["event", "key", "metric"]).tail(1).reset_index(drop=True), books


def attach(R, mk):
    """Linha e odds da casa-alvo ao lado do consenso, para cada mercado do último registro da sombra R."""
    R = R.reset_index(drop=True).copy()
    if R.empty:
        return R.assign(linha_alvo=np.nan, odd_over_alvo=np.nan, odd_under_alvo=np.nan, coleta_alvo_utc=None)
    x = BA.match_market(R[["player", "metric", "start_utc"]], mk)
    R["linha_alvo"], R["odd_over_alvo"], R["odd_under_alvo"], R["coleta_alvo_utc"] = x.linha_casa, x.odd_over, x.odd_under, x.coleta_casa_utc
    return R


def _side(ref, line):
    return [SM.model_side(float(a), float(b)) if pd.notna(a) and pd.notna(b) else None for a, b in zip(ref, line)]


def grade(R):
    """Os quatro lados, cada um definido e conferido na linha de cada preço (casa-alvo e consenso), nos mesmos mercados.
    R já traz o resultado real (shadow_r.grade). Só ficam os mercados com preço na casa-alvo."""
    if R is None or R.empty or "linha_alvo" not in R:
        return pd.DataFrame()
    G = R[pd.to_numeric(R.linha_alvo, errors="coerce").notna()].reset_index(drop=True).copy()
    if G.empty:
        return G
    for px, lc, oo, ou in PRICES:
        line = pd.to_numeric(G[lc], errors="coerce")
        sides = dict(modelo=_side(G.v71_mean, line), temporada=_side(G.season_mean, line), under=["Under"] * len(G),
                     leitura=[s if s in ("Over", "Under") else None for s in G.lado_leitura])
        for tag, side in sides.items():
            side = pd.Series(side, index=G.index, dtype=object)
            bad = ~side.isin(["Over", "Under"])
            b = BA.book_fields(pd.DataFrame(dict(side=side.where(~bad, "Over"), real=G.real, resultado=G.resultado, linha_casa=line,
                                                 odd_over=pd.to_numeric(G[oo], errors="coerce"), odd_under=pd.to_numeric(G[ou], errors="coerce"))))
            G[f"lado_{tag}_{px}"] = side.where(~bad, None)
            G[f"acerto_{tag}_{px}"] = b.acerto_linha_casa.mask(bad, pd.NA)
            G[f"retorno_{tag}_{px}"] = b.retorno.mask(bad, np.nan)
            G[f"prob_{tag}_{px}"] = b.prob_casa.mask(bad, np.nan)
        G[f"margem_{px}"] = 1 / pd.to_numeric(G[oo], errors="coerce") + 1 / pd.to_numeric(G[ou], errors="coerce") - 1
    G["dif_linha"] = pd.to_numeric(G.linha_alvo) - pd.to_numeric(G.linha_casa)
    G["mesma_linha"] = G.dif_linha.abs() < 1e-9
    G["casa_alvo"], G["param_version"], G["param_hash"] = BOOK, CFG["versao"], params_hash()
    return G


# ------------------------------------------------------------------ leituras finais (ODDS_COMPARA só com a casa-alvo)
def reading_status(x_all, day_dir, book=None):
    """Cada leitura final com o status do preço olhando só as linhas da casa-alvo. O status A1 original (qualquer casa) fica ao lado.
    Mesma conta da regra A1: com a linha da casa igual à da leitura ou mais fácil, compara a odd da casa com a odd mínima da leitura
    (mínima conservadora). O acerto é conferido na linha da casa, que é onde a aposta seria feita."""
    if x_all is None or len(x_all) == 0:
        return pd.DataFrame(columns=READ_COLS)
    keep = [c for c in ["target_date", "game_id", "game", "start_utc", "player_id", "player", "metric", "side", "line", "chance", "odd_min", "klass",
                        "real", "resultado", "status_preco", "casa", "odd_casa"] if c in x_all.columns]
    base = x_all[keep].reset_index(drop=True)
    s = BA.price_status(base.drop(columns=[c for c in ("status_preco", "casa", "odd_casa") if c in base.columns]), day_dir, book=book or BOOK)
    st = s.status_preco.where(s.status_preco.isin(["vale", "nao_vale"]), np.where(s.status_preco.isin(HARDER), "linha_dificil", "sem_preco"))
    out = base.copy()
    out["status_alvo"], out["linha_preco_alvo"], out["odd_alvo"], out["coleta_alvo_utc"] = st, s.linha_preco, s.odd_casa, s.coleta_preco_utc
    real = pd.to_numeric(out.real, errors="coerce")
    played = (out.resultado != "não jogou") & real.notna() & out.status_alvo.isin(["vale", "nao_vale"]) & (real != out.linha_preco_alvo)
    hit = np.where(out.side == "Over", real > out.linha_preco_alvo, real < out.linha_preco_alvo)
    out["acerto_alvo"] = pd.array(np.where(played, hit, None), dtype="boolean")
    out["retorno_alvo"] = np.where(played, np.where(hit, out.odd_alvo - 1, -1.0), np.nan)
    out["param_version"], out["param_hash"] = CFG["versao"], params_hash()
    return out.reindex(columns=READ_COLS)


def _append_once(records, rel, day, df):
    f = Path(records).joinpath(*rel)
    if df is None or df.empty:
        return False
    old = pd.read_csv(f, usecols=["target_date"]) if f.exists() else pd.DataFrame()
    if len(old) and day in set(old.target_date.astype(str)):
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    df.drop(columns=[c for c in ("gen", "start") if c in df.columns]).to_csv(f, mode="a", header=not f.exists(), index=False)
    return True


# ------------------------------------------------------------------ resumo
def _row(lab, v, tag, px, n_boot):
    return SM._row(lab, v, ok=f"acerto_{tag}_{px}", ret=f"retorno_{tag}_{px}", exp=f"prob_{tag}_{px}", n_boot=n_boot)


def summary(G, L=None, n_boot=2000):
    """G = acumulado de mercados com preço na casa-alvo; L = acumulado de leituras finais com status na casa-alvo."""
    S = {}
    if G is not None and len(G):
        mo, mc = pd.to_numeric(G.margem_alvo, errors="coerce"), pd.to_numeric(G.margem_consenso, errors="coerce")
        same = G.mesma_linha.astype(bool)
        S["preco"] = dict(n=len(G), rodadas=G.target_date.nunique(), jogos=G.game_id.nunique(), mesma_linha=float(same.mean()),
                          dif_abs=float(pd.to_numeric(G.dif_linha)[~same].abs().mean()) if (~same).any() else np.nan,
                          margem_alvo=float(mo.mean()), margem_consenso=float(mc.mean()))
        S["lados"] = [dict(tag=tag, alvo=_row(lab, G, tag, "alvo", n_boot), consenso=_row(lab, G, tag, "consenso", n_boot)) for tag, lab in SIDES]
    if L is not None and len(L):
        rows = []
        for k, lab in READ_STATUS:
            y = L[L.status_alvo == k]
            j = y[y.acerto_alvo.notna()]
            rows.append(dict(status=lab, n=len(y), conferidas=len(j), acertos=int(j.acerto_alvo.astype(bool).sum()) if len(j) else 0,
                             ret=float(j.retorno_alvo.mean()) if len(j) else np.nan, odd=float(j.odd_alvo.mean()) if len(j) else np.nan))
        S["leituras"] = rows
        S["leituras_n"] = len(L)
        S["a1_vale"] = int((L.status_preco == "vale").sum()) if "status_preco" in L else 0
    return S


# ------------------------------------------------------------------ HTML
def _side_table(rows):
    pc, sg = BA.pc, BA.sg
    cell = lambda r: ((f"<td class='n'>{pc(r['acerto'], 1)}</td><td class='n'>{pc(r['esperado'], 1)}</td>"   # noqa: E731
                       f"<td class='n'>{sg(100 * r['ret'])}%{BA.ci_txt(r.get('ret_ci'), suf='%')}</td>") if r.get("n")
                      else "<td class='n mu' colspan='3'>sem casos</td>")
    trs = "".join(f"<tr><td>{_h.escape(x['alvo']['grupo'])}</td><td class='n'>{x['alvo'].get('n', 0)}</td>{cell(x['alvo'])}{cell(x['consenso'])}</tr>" for x in rows)
    return ("<div class='tw'><table><thead><tr><th rowspan='2'>Lado</th><th class='n' rowspan='2'>n</th>"
            f"<th class='n' colspan='3'>Na {_h.escape(NAME)}</th><th class='n' colspan='3'>No consenso das casas americanas</th></tr>"
            "<tr><th class='n'>Acerto</th><th class='n'>Esperado</th><th class='n'>Retorno/unid. (IC 90%)</th>"
            "<th class='n'>Acerto</th><th class='n'>Esperado</th><th class='n'>Retorno/unid. (IC 90%)</th></tr></thead>"
            f"<tbody>{trs}</tbody></table></div>")


def _read_table(rows):
    pc, sg, n1 = BA.pc, BA.sg, BA.n1
    trs = "".join(f"<tr><td>{_h.escape(r['status'])}</td><td class='n'>{r['n']}</td>"
                  + (f"<td class='n'>{r['acertos']} de {r['conferidas']}</td><td class='n'>{n1(r['odd'], 2)}</td><td class='n'>{sg(100 * r['ret'])}%</td>"
                     if r["conferidas"] else "<td class='n mu' colspan='3'>—</td>") + "</tr>" for r in rows)
    return ("<div class='tw'><table><thead><tr><th>Preço na casa</th><th class='n'>Leituras</th><th class='n'>Bateram</th>"
            f"<th class='n'>Odd média</th><th class='n'>Retorno/unid.</th></tr></thead><tbody>{trs}</tbody></table></div>")


def summary_html(S, day, cov):
    """cov = dict(n_consenso, n_alvo, casas) da rodada do dia."""
    pc, n1 = BA.pc, BA.n1
    nm = _h.escape(NAME)
    d = pd.Timestamp(day)
    H = [f"<h2 id='casa-alvo'>No preço da {nm}</h2>",
         f"<p class='mu'>O Eduardo aposta só na {nm}. As demais medidas deste relatório usam o consenso de casas americanas. Aqui os mesmos mercados são "
         f"conferidos na linha e na odd da {nm}, lidas das coletas já gravadas antes do jogo. Só contabilidade: nada muda cartão, limiar, regra A1 ou motor "
         "(ops/casa_alvo.json, hash em cada registro).</p>"]
    casas = ", ".join(OC.BOOK.get(b, b) for b in sorted(cov.get("casas") or []))
    if not cov.get("n_alvo"):
        H.append(f"<p><b>Rodada de {d:%d/%m}: a coleta não trouxe preços da {nm}</b> (0 de {cov.get('n_consenso', 0)} mercados de jogador). "
                 + (f"Casas na coleta: {_h.escape(casas)}. " if casas else "")
                 + f"Sem a {nm} na fonte, “vale”, retorno e acerto contra a linha seguem medidos em preços de outras casas; o resultado na {nm} não está medido.</p>")
    else:
        H.append(f"<p>Rodada de {d:%d/%m}: a {nm} tem preço em {cov['n_alvo']} de {cov.get('n_consenso', 0)} mercados de jogador.</p>")
    if S.get("preco"):
        p = S["preco"]
        H.append(f"<h3>Linha e margem da {nm} contra o consenso</h3>"
                 f"<p>Acumulado de {p['rodadas']} rodada(s), {p['jogos']} jogo(s) e {p['n']} mercados com os dois preços. A {nm} usa a mesma linha do consenso em "
                 f"{pc(p['mesma_linha'], 1)} dos mercados"
                 + (f"; quando difere, a distância média é de {n1(p['dif_abs'], 2)}. " if np.isfinite(p["dif_abs"]) else ". ") +
                 f"Margem da {nm}: {pc(p['margem_alvo'], 1)}. Margem do consenso: {pc(p['margem_consenso'], 1)}.</p>")
        H.append("<h3>Mesmos mercados, dois preços</h3>" + _side_table(S["lados"])
                 + "<p class='mu'>Cada lado é definido na linha de cada preço. Esperado = probabilidade daquele preço sem a margem. "
                 f"O intervalo de 90% (reamostragem de jogos) só aparece com {CFG['ic_min_jogos']} ou mais jogos.</p>")
    if S.get("leituras"):
        H.append(f"<h3>Leituras finais: a {nm} paga a odd mínima?</h3>" + _read_table(S["leituras"])
                 + f"<p class='mu'>{S['leituras_n']} leitura(s) finais nas rodadas em que a {nm} veio na coleta; {S['a1_vale']} com “vale” pela regra A1, "
                 f"que aceita qualquer casa. Aqui só conta a {nm}: linha igual à da leitura ou mais fácil, e odd comparada com a odd mínima da leitura "
                 "(1 ÷ chance do modelo). O acerto é conferido na linha da casa.</p>")
    return "".join(H)


def audit_block(records, day, act, x_all=None, no_ledger=False, n_boot=2000):
    """Bloco da auditoria da manhã. x_all = leituras finais já anotadas pela rotina (book_audit.annotate)."""
    records = Path(records)
    day_dir = records / "reports" / day
    mk, books = scan(day_dir)
    cov = dict(n_consenso=len(BA.load_market(day_dir)), n_alvo=len(mk), casas=sorted(books))
    G = L = pd.DataFrame()
    if len(mk):
        R = SR.final_rows(day_dir)
        if len(R):
            G = grade(attach(SR.grade(R, act), mk))
        L = reading_status(x_all, day_dir)
        if not no_ledger:
            _append_once(records, LEDGER, day, G)
            _append_once(records, READ_LEDGER, day, L)
    hist = []
    for rel, cur in ((LEDGER, G), (READ_LEDGER, L)):
        f = records.joinpath(*rel)
        h = pd.read_csv(f, dtype={"game_id": str}) if f.exists() else pd.DataFrame()
        if len(cur):
            old = h[h.target_date.astype(str) != day] if len(h) else h
            h = pd.concat([old, cur], ignore_index=True) if len(old) else cur.reset_index(drop=True)
        hist.append(h)
    return summary_html(summary(hist[0], hist[1], n_boot), day, cov)
