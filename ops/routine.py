"""BDH — rotina diária (pedido do Eduardo, 01/12/2026): relatório completo pela manhã + uma validação T-30 por horário de jogo.

Dois passos, ambos só de apresentação (nada volta para o motor, nenhum registro existente é alterado):

  como-foi   (manhã)  confere as seleções da rodada anterior com o que aconteceu: para cada jogo vale a última edição
                      gravada ANTES do início (linha principal de cada cartão). Gera um relatório próprio de auditoria
                      (BDH_<rodada>_AUDITORIA_<dia conferido>_<stamp>.html), separado da projeção do dia, e grava, uma única
                      vez por rodada, o resultado em ops/selecoes_resultado.csv.
  ajuste     (T-30)   compara o boletim atual com o da análise da manhã; para os times com desfalque novo, mostra a
                      projeção ajustada aos desfalques (cenário condicionado do motor congelado, cond_*) da manhã e de agora,
                      ao lado da projeção principal (V3). Acrescenta o bloco no topo do resumo da página desta execução.

Uso (na raiz do checkout do motor, dentro do workflow):
  python ops_src/ops/routine.py como-foi --records records --players data/processed/players_regular.parquet --target 2026-12-01
  python ops_src/ops/routine.py ajuste   --records records --rec-dir records/prospective/2026-12-01/<stamp> --target 2026-12-01
"""
import argparse
import html
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labels import disp  # noqa: E402  rótulos de exibição
import book_audit as BA  # noqa: E402  A1/A2: preço real e auditoria contra a casa (03/12)

SP = ZoneInfo("America/Sao_Paulo")
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3", pra="pontos + rebotes + assistências")
ST = dict(out="fora", doubtful="provável desfalque", questionable="dúvida", probable="provável", available="disponível")
M = ["pts", "reb", "ast", "fg3m"]
e = lambda x: html.escape(str(x))


def n1(x):
    return f"{float(x):.1f}".replace(".", ",")


def line_txt(side, line, metric):
    return f"{'Mais' if side == 'Over' else 'Menos'} de {n1(line)} {ML.get(metric, metric)}"


def _ts(stem):
    t = pd.Timestamp(stem.rsplit("_", 1)[-1])
    return t.tz_localize("UTC") if t.tzinfo is None else t


def this_run_page(out, max_age_min=30, now=None):
    """Página de confronto gerada nesta execução (nunca mexe em relatório antigo)."""
    pages = sorted(Path(out).glob("BDH_*_CONFRONTO_*.html"), key=lambda p: p.stem.rsplit("_", 1)[-1])
    if not pages:
        return None
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    return pages[-1] if now - _ts(pages[-1].stem) <= pd.Timedelta(minutes=max_age_min) else None


# ------------------------------------------------------------------ como foi (manhã)
def final_selections(day_dir):
    """Para cada jogo, a linha principal (best) da última edição gravada antes do início."""
    files = sorted(Path(day_dir).glob("BDH_*_SELECOES_*.csv"))
    if not files:
        return pd.DataFrame()
    s = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in files], ignore_index=True)
    s["gen"] = pd.to_datetime(s.generated_at_utc, utc=True)
    s["start"] = pd.to_datetime(s.start_utc, utc=True)
    s = s[s.gen < s.start]
    s = s[s.best.astype(str).str.lower() == "true"]
    if s.empty:
        return s
    # jogo que teve validação antes do início (mesmo sem cartão) não usa preliminar
    val = set()
    for m in Path(day_dir).glob("BDH_*_T[36]0_MANIFEST_*.json"):
        for r in json.loads(m.read_text()).get("reports", []):
            if pd.Timestamp(r["generated_at_utc"]) < pd.Timestamp(r["start_utc"]):
                val.add(str(r["game_id"]))
    s = s[~(s.game_id.astype(str).isin(val) & ~s["mode"].isin(["T30", "T60"]))]
    if s.empty:
        return s
    # a validação (T30; T60 nas rodadas antigas) prevalece sobre preliminares regeradas no dia; entre iguais, a mais recente
    s["prio"] = s["mode"].isin(["T30", "T60"]).astype(int)
    best = s.sort_values(["prio", "gen"]).groupby("game_id").tail(1)[["game_id", "prio", "gen"]]
    s = s.merge(best, on=["game_id", "prio", "gen"])
    return s.drop(columns="prio").drop_duplicates(["game_id", "player_id", "metric", "side"]).reset_index(drop=True)


def actuals(players, day):
    p = players.copy()
    p.columns = p.columns.str.lower()
    p["game_date"] = pd.to_datetime(p.game_date).dt.normalize()
    a = p[p.game_date == pd.Timestamp(day)].copy()
    a["player_id"] = pd.to_numeric(a.player_id).astype("int64")
    a["pra"] = a.pts + a.reb + a.ast
    return a


def grade(sel, act):
    """Resultado por seleção: bateu / não bateu / não jogou (sem resultado = rodada ainda fora da base)."""
    if sel.empty:
        return sel
    a = act[act.minutes_numeric.fillna(0) > 0].set_index("player_id") if "minutes_numeric" in act.columns else act.set_index("player_id")
    rows = []
    for r in sel.itertuples():
        pid = int(r.player_id)
        if pid in a.index:
            v = float(a.loc[pid, r.metric] if not isinstance(a.loc[pid], pd.DataFrame) else a.loc[pid].iloc[0][r.metric])
            hit = v > r.line if r.side == "Over" else v < r.line
            rows.append(dict(real=v, resultado="bateu" if hit else "não bateu"))
        else:
            rows.append(dict(real=None, resultado="não jogou"))
    return pd.concat([sel.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


def como_foi_html(g, day, hist):
    if g is None or g.empty:
        return f"<p class='mu'>Nenhuma seleção gravada antes do início para {e(day)}.</p>", ""
    jog = g[g.resultado != "não jogou"]
    hits = int((jog.resultado == "bateu").sum())
    exp = float(jog.chance.mean()) if len(jog) else float("nan")
    d = pd.Timestamp(day)
    head = (f"<b>Como foi {d:%d/%m}:</b> {hits} de {len(jog)} seleções bateram"
            + (f" ({hits / len(jog):.0%}; o modelo esperava {exp:.0%})" if len(jog) else "")
            + (f" · {len(g) - len(jog)} não jogou" if len(g) > len(jog) else "") + ".")
    rows = []
    for r in g.sort_values(["tip", "game", "player"]).itertuples():
        ic = dict(bateu="✅", **{"não bateu": "❌", "não jogou": "➖"})[r.resultado]
        real = "—" if r.real is None or pd.isna(r.real) else n1(r.real)
        rows.append(f"<tr><td>{e(r.game)} {e(r.tip)}</td><td>{e(r.player)} <span class='mu'>{e(r.team)}</span></td>"
                    f"<td>{e(line_txt(r.side, r.line, r.metric))}</td><td class='n'>{n1(r.odd_min)}</td><td class='n'>{real}</td><td>{ic} {e(r.resultado)}</td></tr>")
    tot = ""
    if hist is not None and len(hist):
        hj = hist[hist.resultado != "não jogou"]
        if len(hj):
            hh = int((hj.resultado == "bateu").sum())
            tot = (f"<p class='mu'>Acumulado desde {pd.Timestamp(hist.target_date.min()):%d/%m} ({hist.target_date.nunique()} rodada(s)): "
                   f"{hh} de {len(hj)} ({hh / len(hj):.0%}); o modelo esperava {hj.chance.mean():.0%}. "
                   "Poucas rodadas não avaliam o modelo: a comparação útil é acerto real × chance esperada, com centenas de seleções.</p>")
    body = (f"<p>{head}</p>{tot}<div class='tw'><table><thead><tr><th>Jogo</th><th>Jogador</th><th>Seleção</th><th class='n'>Odd teórica</th>"
            f"<th class='n'>Real</th><th>Resultado</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
            "<p class='mu'>Vale a linha principal de cada cartão na última edição gravada antes do início do jogo. "
            "‘Não jogou’ fica fora da conta. Resultado real da base oficial de estatísticas.</p>")
    return body, head


def inject_tab(page_html, tab_id, label, body, band=""):
    if "<!--BDH:TABS_END-->" not in page_html or "<!--BDH:SECTIONS_END-->" not in page_html:
        return page_html
    page_html = page_html.replace("<!--BDH:TABS_END-->", f"<button data-t='{tab_id}'>{e(label)}</button><!--BDH:TABS_END-->", 1)
    page_html = page_html.replace("<!--BDH:SECTIONS_END-->", f"<section class='tab' id='{tab_id}'><h2>{e(label)}</h2>{body}</section><!--BDH:SECTIONS_END-->", 1)
    if band:
        page_html = inject_resumo(page_html, band)
    return page_html


def inject_resumo(page_html, block):
    key = "<section class='tab' id='resumo'>"
    return page_html.replace(key, key + block, 1) if key in page_html else page_html


def prev_round(records, target):
    days = sorted(p.name for p in (Path(records) / "reports").glob("20*") if p.name < target and any(p.glob("BDH_*_SELECOES_*.csv")))
    return days[-1] if days else None


CSS = (":root{--bg:#f6f7f9;--card:#fff;--tx:#1b1f24;--mu:#5d6673;--ln:#e2e5ea;--ac:#1f5fbf;--ok:#1a7f37;--bad:#c62828;--blue:#e8f0fc}"
       "@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#111418;--card:#1a1e24;--tx:#e8eaed;--mu:#9aa3ae;--ln:#2c323a;--ac:#6ea8ff;--ok:#4cc26b;--bad:#ff6b6b;--blue:#18263b}}"
       ":root[data-theme=dark]{--bg:#111418;--card:#1a1e24;--tx:#e8eaed;--mu:#9aa3ae;--ln:#2c323a;--ac:#6ea8ff;--ok:#4cc26b;--bad:#ff6b6b;--blue:#18263b}"
       "*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}"
       ".wrap{max-width:860px;margin:0 auto;padding:12px 16px 40px}h1{font-size:20px;margin:6px 0 2px}h2{font-size:16px;margin:20px 0 8px}"
       ".mu{color:var(--mu);font-size:12.5px}.band{background:var(--blue);border-radius:8px;padding:10px 12px;margin:10px 0;font-size:14px}"
       ".kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:10px 0}.kpi{background:var(--card);border:1px solid var(--ln);border-radius:8px;padding:8px;text-align:center}.kpi b{display:block;font-size:20px}"
       ".tw{overflow-x:auto;border:1px solid var(--ln);border-radius:8px;background:var(--card)}table{border-collapse:collapse;width:100%;font-size:13px}"
       "th,td{padding:6px 8px;border-bottom:1px solid var(--ln);text-align:left;vertical-align:top}td.n,th.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}")


def breakdown(g, col, lab):
    j = g[g.resultado != "não jogou"]
    if j.empty or col not in j.columns:
        return ""
    rows = []
    for k, x in j.groupby(col):
        h_ = int((x.resultado == "bateu").sum())
        rows.append(f"<tr><td>{e(ML.get(k, k) if col == 'metric' else k)}</td><td class='n'>{h_} de {len(x)}</td><td class='n'>{h_ / len(x):.0%}</td><td class='n'>{x.chance.mean():.0%}</td></tr>")
    return (f"<h2>Por {e(lab)}</h2><div class='tw'><table><thead><tr><th>{e(lab.capitalize())}</th><th class='n'>Bateram</th><th class='n'>Acerto</th>"
            f"<th class='n'>Esperado</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>")


def engine_block(audit):
    if not audit or audit.get("status") != "ok":
        return ""
    lv = audit.get("livro", {})
    return ("<h2>Motor: quem foi projetado e não jogou</h2>"
            f"<p>{audit['nao_jogaram']} dos {audit['projetados']} jogadores projetados não entraram em quadra ({audit['taxa_dnp']:.0%}); "
            f"{audit.get('dnp_marcados_fora', 0)} estavam marcados como fora no boletim e {audit.get('dnp_sem_aviso', 0)} não tinham aviso.</p>"
            f"<p class='mu'>Livro de confirmação do V7.1: {lv.get('n', 0)} de {lv.get('minimo_para_decidir', 3000)} projeções necessárias "
            f"({lv.get('rodadas', 0)} rodada(s)). " "O livro começou na rodada de 29/11 e as seleções passaram a ser registradas a partir de 30/11; por isso o livro tem uma rodada a mais que o acumulado das seleções. "
            "A decisão sobre as candidatas só acontece quando o livro completar, sem espiar antes.</p>")


def audit_page(g, day, hist, audit, generated):
    d = pd.Timestamp(day)
    if g is None or g.empty:
        body = f"<p class='mu'>Nenhuma seleção de {d:%d/%m} para conferir (ou resultados ainda fora da base).</p>"
        kp = ""
    else:
        body, head = como_foi_html(g, day, hist)
        jog = g[g.resultado != "não jogou"]
        hits = int((jog.resultado == "bateu").sum())
        kp = (f"<div class='kpis'><div class='kpi'><b>{hits} de {len(jog)}</b>bateram</div>"
              f"<div class='kpi'><b>{(hits / len(jog) if len(jog) else 0):.0%}</b>acerto real</div>"
              f"<div class='kpi'><b>{(jog.chance.mean() if len(jog) else 0):.0%}</b>esperado pelo modelo</div></div>")
        body = body + breakdown(g, "klass", "classe") + breakdown(g, "metric", "métrica")
    return (f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>BDH Auditoria {d:%d/%m}</title><style>{CSS}</style></head><body><div class='wrap'>"
            f"<h1>Auditoria da rodada de {d:%d/%m/%Y}</h1><div class='mu'>gerada às {generated.tz_convert(SP):%Hh%M} (Brasília) · "
            "seleções gravadas antes do início × resultado real</div>"
            f"{kp}<h2>Seleção por seleção</h2>{body}{engine_block(audit)}</div></body></html>")


def cmd_como_foi(z):
    day = z.day or prev_round(z.records, z.target)
    if not day:
        print(json.dumps(dict(como_foi="sem rodada anterior com seleções")))
        return
    sel = final_selections(Path(z.records) / "reports" / day)
    act = actuals(pd.read_parquet(z.players), day)
    ledger = Path(z.records) / "ops" / "selecoes_resultado.csv"
    g, hist = None, None
    no_ledger = getattr(z, "no_ledger", False)
    x_all, price_ok = None, False
    if not act.empty:
        g = grade(sel, act)
        hist = pd.read_csv(ledger, dtype={"game_id": str}) if ledger.exists() else pd.DataFrame()
        # A1/A2 (Eduardo, 03/12): status do preço real e linha da casa de cada leitura final; contabilidade, nada volta ao motor
        if len(g):
            try:
                x_all = BA.annotate(g, Path(z.records) / "reports" / day)
                price_ok = True
            except Exception as ex:   # noqa: BLE001
                import traceback
                traceback.print_exc()
                print(f"::warning::status de preço (A1) indisponível ({ex!r})")
        a1 = str(day) >= BA.A1_START
        if a1 and len(g) and not price_ok:
            print("::warning::A1 exige o status de preço: selecoes_resultado.csv não gravado nesta rodada (reprocessar quando o preço estiver disponível)")
            g_off = g.iloc[0:0]
        else:
            g_off = BA.official(x_all, day) if (a1 and price_ok) else g
        if len(g) and not no_ledger and (hist.empty or day not in set(hist.target_date.astype(str))) and (price_ok or not a1):   # uma única vez por rodada
            ledger.parent.mkdir(parents=True, exist_ok=True)
            cols = ["target_date", "mode", "generated_at_utc", "game_id", "game", "tip", "start_utc", "player_id", "player", "team",
                    "metric", "side", "line", "chance", "odd_min", "klass", "real", "resultado"]
            if len(g_off):
                g_off[cols].to_csv(ledger, mode="a", header=not ledger.exists(), index=False)
            hist = pd.read_csv(ledger, dtype={"game_id": str}) if ledger.exists() else pd.DataFrame()
        if not no_ledger:
            try:
                BA.backfill_prices(z.records, ledger, skip={day})
                if price_ok:
                    BA.record_prices(z.records, day, x_all)
                    BA.record_prices_br(z.records, day, x_all)
            except Exception as ex:   # noqa: BLE001
                print(f"::warning::registro de preços falhou ({ex!r})")
        g = g_off
    af = Path(z.records) / "audits" / f"{day}.json"
    audit = json.loads(af.read_text()) if af.exists() else None
    now = pd.Timestamp.now(tz="UTC")
    out = Path(getattr(z, "out", None) or Path(z.records) / "reports" / z.target)
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"BDH_{z.target}_AUDITORIA_{day}_{now:%Y%m%dT%H%M%SZ}.html"   # relatório separado (pedido do Eduardo, 01/12)
    page = deep_page(z, g, day, audit, now)
    page = page if page else audit_page(g, day, hist, audit, now)
    page = book_blocks(z, day, x_all, act, page)
    f.write_text(disp(page), encoding="utf-8")   # rótulos de exibição
    print(json.dumps(dict(como_foi="ok", day=day, file=f.name, n=0 if g is None else len(g),
                          bateu=0 if g is None else int((g.resultado == "bateu").sum()),
                          leituras=0 if x_all is None else len(x_all),
                          com_preco=0 if x_all is None else int((x_all.status_preco == "vale").sum()))))


def _insert(page, blk, where="top"):
    """Acrescenta um bloco: 'top' = logo depois do sumário (ou antes da primeira seção); 'end' = antes do fim da página."""
    if not blk:
        return page
    if where == "top":
        i = page.find("</ol>")
        i = i + len("</ol>") if i >= 0 and "class='toc'" in page[:i] else page.find("<h2")
    else:
        i = page.rfind("</div></body></html>")
    return page[:i] + blk + page[i:] if i >= 0 else page + blk


def book_blocks(z, day, x_all, act, page):
    """Blocos novos de 03/12: preço real e resultado contra a casa (A1/A2), disponibilidade e sombras M1–M4.
    Cada um falha sozinho, sem derrubar a auditoria."""
    rec = Path(z.records)
    try:
        pf = rec.joinpath(*BA.PRICE_LEDGER)
        hist = pd.read_csv(pf, dtype={"game_id": str}) if pf.exists() else pd.DataFrame()
        if getattr(z, "no_ledger", False) and x_all is not None and len(x_all):
            hist = pd.concat([hist[hist.target_date.astype(str) != day] if len(hist) else hist, x_all.reindex(columns=BA.PRICE_COLS)], ignore_index=True)
        page = _insert(page, BA.block_html(x_all, hist, day), "top")
        try:   # Eduardo 12/12: regra Betano/bet365 × SportsGameOdds lado a lado
            bf = rec.joinpath(*BA.BR_LEDGER)
            bh = pd.read_csv(bf, dtype={"game_id": str}) if bf.exists() else pd.DataFrame()
            if getattr(z, "no_ledger", False) and x_all is not None and "status_preco_sgo" in x_all:
                bh = pd.concat([bh[bh.target_date.astype(str) != day] if len(bh) else bh, x_all.reindex(columns=BA.BR_COLS)], ignore_index=True)
            page = _insert(page, BA.br_block_html(x_all, bh), "top")
        except Exception as ex:   # noqa: BLE001
            print(f"::warning::bloco Betano/bet365 falhou ({ex!r})")
    except Exception as ex:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"::warning::bloco contra a casa falhou ({ex!r})")
    try:
        blk = ["<h2 id='disponibilidade'>Minutos e disponibilidade</h2>", BA.minutes_html(BA.minutes_by_band(rec / "ledger", day), day)]
        names = getattr(z, "_names", None)
        if names is None:
            names = {}
            if not getattr(z, "no_names", False):
                import report_game as rg
                names = rg.load_registry()[0]
        if names:
            proj = set()
            for sp in (rec / "prospective" / day).glob("*/shadow_projections.csv"):
                x = pd.read_csv(sp)
                proj |= set(x[x.valid_projection.astype(str).str.lower() == "true"].player_id.astype(int))
            keys = {BA.name_key(names[p]) for p in proj if p in names}
            a = act[act.minutes_numeric.notna()] if act is not None and len(act) else pd.DataFrame(columns=["player_id", "minutes_numeric"])
            mins = {BA.name_key(names[int(p)]): float(m) for p, m in zip(a.player_id, a.minutes_numeric) if int(p) in names}
            blk.append(BA.unprojected_html(BA.unprojected(BA.load_market(rec / "reports" / day), keys, mins)))
        page = _insert(page, "".join(blk), "end")
    except Exception as ex:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"::warning::bloco de disponibilidade falhou ({ex!r})")
    try:   # agente de disponibilidade (Eduardo, 04/12; sinal e sombra): marcações antes do jogo × resultado
        import disponibilidade as DSP
        if act is not None and len(act):
            page = _insert(page, DSP.audit_block(rec, day, act, getattr(z, "no_ledger", False)), "end")
    except Exception as ex:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"::warning::agente de disponibilidade na auditoria falhou ({ex!r})")
    try:
        import shadow_m as SMm
        if act is not None and len(act):
            page = _insert(page, SMm.audit_block(rec, day, act, getattr(z, "no_ledger", False)), "end")
    except Exception as ex:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"::warning::sombras M falharam ({ex!r})")
    try:
        import shadow_cs as SCS
        if act is not None and len(act):
            page = _insert(page, SCS.audit_block(rec, day, act, getattr(z, "no_ledger", False)), "end")
    except Exception as ex:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"::warning::sombra M5 (recepção) falhou ({ex!r})")
    try:   # sombra M6 (Eduardo, 04/12): método de mercado de @nuncafoisorte_ — Under, EV ≥ +7%, queda de odd nas referências
        import shadow_mercado as SMK
        if act is not None and len(act):
            page = _insert(page, SMK.audit_block(rec, day, act, getattr(z, "no_ledger", False)), "end")
    except Exception as ex:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"::warning::sombra M6 (método de mercado) falhou ({ex!r})")
    try:   # sombra E1 (Eduardo, 06/12): minutos pela escalação confirmada, modelo congelado do retrospectivo (research/e1)
        import e1_sombra as SE1
        if act is not None and len(act):
            page = _insert(page, SE1.audit_block(rec, day, act, getattr(z, "no_ledger", False)), "end")
    except Exception as ex:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"::warning::sombra E1 (escalação confirmada) falhou ({ex!r})")
    try:
        import multipla as MP   # múltipla da manhã e linha cedo × fechamento (Eduardo, 03/12); contabilidade pós-modelo
        if act is not None and len(act):
            blk = MP.audit_block(rec, day, act, getattr(z, "no_ledger", False))
            try:   # agente de mercado (Eduardo, 04/12; experimental): CLV da entrada e ROI com × sem a banca, na mesma seção do CLV
                import mercado_agente as AGM
                blk += AGM.audit_block(rec, day, act, getattr(z, "no_ledger", False))
            except Exception as ex2:   # noqa: BLE001
                import traceback
                traceback.print_exc()
                print(f"::warning::agente de mercado na auditoria falhou ({ex2!r})")
            page = _insert(page, blk, "top")
    except Exception as ex:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"::warning::múltipla / linha cedo falhou ({ex!r})")
    return page


HYP_LEDGER = ("ops", "auditoria_hipoteses.csv")


def deep_page(z, g, day, audit, now):
    """Auditoria aprofundada (ops/audit_deep.py, itens 1–10 do Eduardo em 01/12). Grava a linha de cada hipótese uma única vez
    por rodada. Se faltar alguma base (ex.: teste sem times), devolve None e a página simples continua valendo."""
    teams = getattr(z, "teams", None)
    if g is None or g.empty or not teams or not Path(teams).exists():
        return None
    try:
        import audit_deep as AD
        import report_game as rg
        from matchup_report import ABBR
        names = getattr(z, "_names", None)
        if names is None:
            names = {} if getattr(z, "no_names", False) else rg.load_registry()[0]
            z._names = names
        led = Path(z.records).joinpath(*HYP_LEDGER)
        hist = pd.read_csv(led) if led.exists() else pd.DataFrame()
        done = set() if hist.empty else set(hist.target_date.astype(str))
        if not getattr(z, "no_ledger", False):
            # rodadas anteriores conferidas antes desta auditoria existir: registra as hipóteses delas uma vez (só leitura dos registros)
            sl = Path(z.records) / "ops" / "selecoes_resultado.csv"
            old = pd.read_csv(sl, dtype={"game_id": str}) if sl.exists() else pd.DataFrame()
            for d_ in sorted(set(old.target_date.astype(str)) - done - {day}) if len(old) else []:
                try:
                    _, c_ = AD.build(old[old.target_date.astype(str) == d_].reset_index(drop=True), d_, z.records, z.players, teams, names, ABBR, hist, None, now)
                    led.parent.mkdir(parents=True, exist_ok=True)
                    c_.to_csv(led, mode="a", header=not led.exists(), index=False)
                    hist, done = pd.read_csv(led), done | {d_}
                except Exception as ex:
                    print(f"::warning::hipóteses de {d_} não registradas ({ex!r})")
        page, cur = AD.build(g, day, z.records, z.players, teams, names, ABBR, hist, audit, now, getattr(z, "deep_game", None))
        page = potential_blocks(z, g, day, names, page)
        page = cumulative_block(z, page)
        if not getattr(z, "no_ledger", False) and day not in done:
            led.parent.mkdir(parents=True, exist_ok=True)
            cur.to_csv(led, mode="a", header=not led.exists(), index=False)
        return page
    except Exception as ex:   # a auditoria simples nunca deixa de sair
        import traceback
        traceback.print_exc()
        print(f"::warning::auditoria aprofundada falhou ({ex!r}); publicada a versão simples")
        return None


def potential_blocks(z, g, day, names, page):
    """Blocos 1–8 da auditoria na estrutura do potencial (ops/audit_potential.py, pedido do Eduardo 01/12). Acrescenta ao fim da
    página aprofundada; qualquer falha deixa a página como estava. Grava a decomposição e H9–H16 uma única vez por rodada."""
    try:
        import audit_potential as AP
        blocks, S, hyp = AP.build_blocks(g, day, z.records, z.players, z.teams, names)
        if not getattr(z, "no_ledger", False):
            AP.record(z.records, day, S, hyp)
        i = page.rfind("</div></body></html>")
        return page[:i] + blocks + page[i:] if i >= 0 else page + blocks
    except Exception as ex:   # noqa: BLE001 — a auditoria aprofundada nunca deixa de sair por causa deste bloco
        import traceback
        traceback.print_exc()
        print(f"::warning::blocos do potencial falharam ({ex!r}); auditoria aprofundada publicada sem eles")
        return page


def cumulative_block(z, page):
    """Item 13 (01/12, 17h13Z): desempenho acumulado com calibração e IC; falha nunca derruba a auditoria."""
    try:
        import evidence as EV
        sl = Path(z.records) / "ops" / "selecoes_resultado.csv"
        if not sl.exists():
            return page
        blk = EV.cumulative_html(sl)
        i = page.rfind("</div></body></html>")
        return page[:i] + blk + page[i:] if i >= 0 else page + blk
    except Exception as ex:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"::warning::desempenho acumulado falhou ({ex!r})")
        return page


# ------------------------------------------------------------------ ajuste aos desfalques (T-30)
def morning_first(paths):
    """Entre arquivos PRELIMINAR do dia (ordenados), o primeiro gerado a partir das 07h30 de Brasília (o relatório da manhã);
    regerações posteriores (por exemplo, após mudança de código) não substituem a base de comparação."""
    paths = sorted(paths, key=lambda p: Path(p).stem.rsplit("_", 1)[-1])
    am = [p for p in paths if (lambda t: (t.hour, t.minute) >= (7, 30))(_ts(Path(p).stem).tz_convert(SP))]
    return am + [p for p in paths if p not in am]


def morning_rec(records, target, cur_rec):
    """Registro usado pela análise da manhã (primeiro PRELIMINAR a partir das 07h30); sem ele, o primeiro registro do dia."""
    day = Path(records) / "prospective" / target
    mans = morning_first((Path(records) / "reports" / target).glob(f"BDH_{target}_PRELIMINAR_MANIFEST_*.json"))
    for m in mans:
        name = Path(json.loads(m.read_text()).get("rec_dir", "")).name
        if name and (day / name).exists() and name < Path(cur_rec).name:
            return day / name
    recs = sorted(d for d in day.glob("20*") if d.name < Path(cur_rec).name and (d / "shadow_projections.csv").exists())
    return recs[0] if recs else None


def status_map(d):
    f = Path(d) / "status_pre_jogo.csv"
    if not f.exists():
        return {}
    s = pd.read_csv(f)
    return {int(r.player_id): (str(r.status), str(getattr(r, "player", "")), int(r.team_id)) for r in s.itertuples()}


def adjust_block(cur_rec, mor_rec, names, abbr, selected):
    cs, ms = status_map(cur_rec), status_map(mor_rec)
    changes = []
    for pid, (st, nm, tid) in cs.items():
        old = ms.get(pid, ("não listado", nm, tid))[0]
        if st != old:
            changes.append((tid, pid, nm, old, st))
    if not changes:
        return ("<div class='band'><b>Atualização T-30 (complementar ao T-60):</b> nenhum status mudou no boletim desde a análise da manhã; "
                "as projeções e seleções da manhã continuam valendo.</div>"), 0, 0
    pc = pd.read_csv(Path(cur_rec) / "shadow_projections.csv")
    pm = pd.read_csv(Path(mor_rec) / "shadow_projections.csv")
    k = ["player_id", "team_id"]
    j = pc.merge(pm[k + [f"cond_{m}" for m in M] + ["cond_min"]], on=k, how="left", suffixes=("", "_m"))
    lis = []
    for tid, pid, nm, old, st in sorted(changes):
        who = names.get(pid) or (" ".join(reversed(nm.split(", "))) if ", " in nm else nm) or f"ID {pid}"
        lis.append(f"<li><b>{e(who)}</b> ({e(abbr.get(tid, tid))}): {e(ST.get(old, old))} → <b>{e(ST.get(st, st))}</b></li>")
    hit = {tid for tid, *_ in changes}
    rows = []
    for r in j[j.team_id.isin(hit) & j.valid_projection.astype(bool)].sort_values(["team_id", "v3_min"], ascending=[True, False]).itertuples():
        if pd.isna(r.cond_min) or r.v3_min < 12:
            continue
        dm = r.cond_min - (r.cond_min_m if pd.notna(r.cond_min_m) else r.cond_min)
        if abs(dm) < 0.5 and int(r.player_id) not in selected:
            continue
        star = " ⭐" if int(r.player_id) in selected else ""
        cells = "".join(f"<td class='n'>{n1(getattr(r, 'v3_' + m))} · {n1(getattr(r, 'cond_' + m + '_m')) if pd.notna(getattr(r, 'cond_' + m + '_m')) else '—'} → <b>{n1(getattr(r, 'cond_' + m))}</b></td>" for m in M)
        rows.append(f"<tr><td>{e(names.get(int(r.player_id), 'ID ' + str(r.player_id)))}{star} <span class='mu'>{e(abbr.get(int(r.team_id), ''))}</span></td>"
                    f"<td class='n'>{n1(r.cond_min_m) if pd.notna(r.cond_min_m) else '—'} → <b>{n1(r.cond_min)}</b></td>{cells}</tr>")
    tab = ""
    if rows:
        tab = ("<div class='tw'><table><thead><tr><th>Jogador</th><th class='n'>Minutos (manhã → agora)</th><th class='n'>Pontos</th><th class='n'>Rebotes</th>"
               "<th class='n'>Assist.</th><th class='n'>Cestas de 3</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
               "<p class='mu'>Em cada métrica: projeção principal (V3, não redistribui minutos) · ajustada aos desfalques de manhã → <b>ajustada agora</b>. "
               "A ajustada é o cenário condicionado do motor congelado (V7.1), recalculado com o boletim mais recente; ⭐ = tem cartão nesta página. "
               "Os cartões e as odds teóricas continuam usando a projeção principal.</p>")
    block = (f"<div class='band'><b>Atualização T-30 (complementar ao T-60): {len(changes)} mudança(s) no boletim desde a análise da manhã.</b><ul>{''.join(lis)}</ul></div>"
             + (f"<h3>Projeção ajustada aos desfalques (colegas de time)</h3>{tab}" if tab else ""))
    return block, len(changes), len(rows)


def cmd_ajuste(z):
    out = Path(z.records) / "reports" / z.target
    page = this_run_page(out, z.max_age_min)
    if page is None:
        print(json.dumps(dict(ajuste="sem página desta execução; nada alterado")))
        return
    mor = morning_rec(z.records, z.target, z.rec_dir)
    if mor is None:
        print(json.dumps(dict(ajuste="sem análise da manhã para comparar")))
        return
    import report_game as rg
    from matchup_report import ABBR
    names, _ = rg.load_registry() if not z.no_names else ({}, "")
    sels = sorted(out.glob(f"BDH_{z.target}_*_SELECOES_{page.stem.rsplit('_', 1)[-1]}.csv"))
    selected = set(pd.read_csv(sels[-1]).player_id.astype(int)) if sels else set()
    block, nch, nrows = adjust_block(z.rec_dir, mor, names, ABBR, selected)
    page.write_text(disp(inject_resumo(page.read_text(), block)))
    print(json.dumps(dict(ajuste="ok", page=page.name, morning=mor.name, mudancas=nch, linhas=nrows)))



# ------------------------------------------------------------------ SLA em três etapas (geração, publicação, entrega)
DUE_MIN = dict(T60=60, T30=30, T15=15)


def _git_time(records, rel):
    import subprocess
    try:
        out = subprocess.run(["git", "-C", str(records), "log", "--diff-filter=A", "--format=%aI", "-1", "--", rel],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return pd.Timestamp(out).tz_convert("UTC") if out else None
    except Exception:
        return None


def sla_rows(records, day):
    """Uma linha por jogo × modo (T60/T30/T15): prazo, geração (manifesto), publicação (commit na branch de registros)
    e entrega no chat (ops/<dia>/entregas_chat.csv, registrada pela operação). Cada etapa é auditada separadamente."""
    rep = Path(records) / "reports" / day
    pubf = Path(records) / "ops" / day / "publicacoes.csv"
    publog = {}
    if pubf.exists():
        pl = pd.read_csv(pubf)
        publog = pl.sort_values("published_utc").drop_duplicates("file").set_index("file").published_utc.to_dict()
    rows = []
    for m in sorted(rep.glob(f"BDH_{day}_T[136][05]_MANIFEST_*.json")):
        man = json.loads(m.read_text())
        mode = man.get("mode")
        if mode not in DUE_MIN:
            continue
        for r in man.get("reports", []):
            start = pd.Timestamp(r["start_utc"])
            due = start - pd.Timedelta(minutes=DUE_MIN[mode])
            gen = pd.Timestamp(r["generated_at_utc"])
            pub = pd.Timestamp(publog[r["file"]]) if r["file"] in publog else _git_time(records, f"reports/{day}/{r['file']}")
            rows.append(dict(game_id=r["game_id"], matchup=r["matchup"], mode=mode, start_utc=start, due_utc=due,
                             generated_utc=gen, published_utc=pub, file=r["file"]))
    if not rows:
        return pd.DataFrame()
    d = pd.DataFrame(rows).sort_values("generated_utc").drop_duplicates(["game_id", "mode"], keep="first")   # vale a 1ª edição
    ent = Path(records) / "ops" / day / "entregas_chat.csv"
    if ent.exists():
        e_ = pd.read_csv(ent)
        e_["delivered_utc"] = pd.to_datetime(e_.delivered_utc, utc=True)
        first = e_.sort_values("delivered_utc").drop_duplicates(["game_id", "mode"])
        d = d.merge(first[["game_id", "mode", "delivered_utc"]], on=["game_id", "mode"], how="left")
    else:
        d["delivered_utc"] = pd.NaT
    for k, c in (("geracao", "generated_utc"), ("publicacao", "published_utc"), ("entrega", "delivered_utc")):
        t = pd.to_datetime(d[c], utc=True)
        d[k] = ["sem registro" if pd.isna(x) else ("no prazo" if x <= dd else "atrasado") for x, dd in zip(t, d.due_utc)]
        d[k + "_min_antes_prazo"] = ((d.due_utc - t).dt.total_seconds() / 60).round(1)
    return d


def cmd_entrega(z):
    d = sla_rows(z.records, z.day)
    if d.empty:
        print(json.dumps(dict(entrega="sem manifestos T60/T30/T15", day=z.day)))
        return
    out = Path(z.records) / "ops" / z.day / "sla_entrega.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        print(json.dumps(dict(entrega="já auditado; nada sobrescrito", file=str(out))))
        return
    d.to_csv(out, index=False)
    tot = {m: dict(d[d["mode"] == m][k].value_counts()) for m in d["mode"].unique() for k in ["entrega"]}
    print(json.dumps(dict(entrega="ok", file=str(out), linhas=len(d), resumo={m: {kk: int(v) for kk, v in x.items()} for m, x in tot.items()}), ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("como-foi")
    a.add_argument("--records", required=True); a.add_argument("--players", required=True); a.add_argument("--target", required=True)
    a.add_argument("--day", help="rodada a conferir (padrão: a anterior com seleções)")
    a.add_argument("--max-age-min", type=float, default=30)
    a.add_argument("--teams", help="base de times (habilita a auditoria aprofundada)")
    a.add_argument("--deep-game", help="jogo a aprofundar (ex.: WAS@CHA; padrão: o que teve mais erros)")
    a.add_argument("--out", help="pasta de saída (padrão: records/reports/<target>)")
    a.add_argument("--no-ledger", action="store_true", help="não grava registros (reprocessamento de rodada antiga)")
    a.add_argument("--no-names", action="store_true")
    b = sub.add_parser("ajuste")
    b.add_argument("--records", required=True); b.add_argument("--rec-dir", required=True); b.add_argument("--target", required=True)
    b.add_argument("--max-age-min", type=float, default=30); b.add_argument("--no-names", action="store_true")
    c = sub.add_parser("entrega")
    c.add_argument("--records", required=True); c.add_argument("--day", required=True)
    z = ap.parse_args()
    dict(**{"como-foi": cmd_como_foi, "ajuste": cmd_ajuste, "entrega": cmd_entrega})[z.cmd](z)


if __name__ == "__main__":
    main()
