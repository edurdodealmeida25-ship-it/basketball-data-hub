"""BDH — rotina diária (pedido do Eduardo, 01/12/2026): relatório completo pela manhã + uma validação T-30 por horário de jogo.

Dois passos, ambos só de apresentação (nada volta para o motor, nenhum registro existente é alterado):

  como-foi   (manhã)  confere as seleções da rodada anterior com o que aconteceu: para cada jogo vale a última edição
                      gravada ANTES do início (linha principal de cada cartão). Acrescenta a aba "Como foi ontem" à página
                      de confronto desta execução e grava, uma única vez por rodada, o resultado em ops/selecoes_resultado.csv.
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


def cmd_como_foi(z):
    day = z.day or prev_round(z.records, z.target)
    if not day:
        print(json.dumps(dict(como_foi="sem rodada anterior com seleções")))
        return
    sel = final_selections(Path(z.records) / "reports" / day)
    act = actuals(pd.read_parquet(z.players), day)
    ledger = Path(z.records) / "ops" / "selecoes_resultado.csv"
    if act.empty:
        g, body = None, f"<p class='mu'>Os resultados de {pd.Timestamp(day):%d/%m} ainda não estão na base: a conferência sai na próxima execução.</p>"
        band = ""
    else:
        g = grade(sel, act)
        hist = pd.read_csv(ledger, dtype={"game_id": str}) if ledger.exists() else pd.DataFrame()
        if len(g) and (hist.empty or day not in set(hist.target_date.astype(str))):   # grava uma única vez por rodada
            ledger.parent.mkdir(parents=True, exist_ok=True)
            cols = ["target_date", "mode", "generated_at_utc", "game_id", "game", "tip", "start_utc", "player_id", "player", "team",
                    "metric", "side", "line", "chance", "odd_min", "klass", "real", "resultado"]
            g[cols].to_csv(ledger, mode="a", header=not ledger.exists(), index=False)
            hist = pd.read_csv(ledger, dtype={"game_id": str})
        body, head = como_foi_html(g, day, hist)
        band = f"<div class='band'>{head} <a href='#comofoi' onclick=\"document.querySelector('#tabs button[data-t=comofoi]').click();return false\">Ver seleção por seleção ›</a></div>" if head else ""
    page = this_run_page(Path(z.records) / "reports" / z.target, z.max_age_min)
    if page is None:
        print(json.dumps(dict(como_foi="sem página desta execução; nada alterado", day=day)))
        return
    page.write_text(inject_tab(page.read_text(), "comofoi", "Como foi ontem", body, band))
    print(json.dumps(dict(como_foi="ok", day=day, page=page.name, n=0 if g is None else len(g),
                          bateu=0 if g is None else int((g.resultado == "bateu").sum()))))


# ------------------------------------------------------------------ ajuste aos desfalques (T-30)
def morning_first(paths):
    """Entre arquivos PRELIMINAR do dia (ordenados), o primeiro gerado a partir das 09h de Brasília (o relatório da manhã);
    regerações posteriores (por exemplo, após mudança de código) não substituem a base de comparação."""
    paths = sorted(paths, key=lambda p: Path(p).stem.rsplit("_", 1)[-1])
    am = [p for p in paths if _ts(Path(p).stem).tz_convert(SP).hour >= 9]
    return am + [p for p in paths if p not in am]


def morning_rec(records, target, cur_rec):
    """Registro usado pela análise da manhã (primeiro PRELIMINAR a partir das 09h); sem ele, o primeiro registro do dia."""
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
        return ("<div class='band'><b>Validação T-30:</b> nenhum status mudou no boletim desde a análise da manhã; "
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
    block = (f"<div class='band'><b>Validação T-30: {len(changes)} mudança(s) no boletim desde a análise da manhã.</b><ul>{''.join(lis)}</ul></div>"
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
    page.write_text(inject_resumo(page.read_text(), block))
    print(json.dumps(dict(ajuste="ok", page=page.name, morning=mor.name, mudancas=nch, linhas=nrows)))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("como-foi")
    a.add_argument("--records", required=True); a.add_argument("--players", required=True); a.add_argument("--target", required=True)
    a.add_argument("--day", help="rodada a conferir (padrão: a anterior com seleções)")
    a.add_argument("--max-age-min", type=float, default=30)
    b = sub.add_parser("ajuste")
    b.add_argument("--records", required=True); b.add_argument("--rec-dir", required=True); b.add_argument("--target", required=True)
    b.add_argument("--max-age-min", type=float, default=30); b.add_argument("--no-names", action="store_true")
    z = ap.parse_args()
    (cmd_como_foi if z.cmd == "como-foi" else cmd_ajuste)(z)


if __name__ == "__main__":
    main()
