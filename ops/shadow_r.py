"""BDH — sombra R: regressão à média, fase recente e linha da casa (pré-registrada em 04/12/2026, pedido do Eduardo).

Camada experimental, só simulação. Roda AO LADO da seleção oficial e não muda nenhum cartão, nenhum limiar, o V3 nem o V7.1
(c75efdd). Pergunta: o desempenho negativo das convergências vem de tendência individual temporária, de mudança nas linhas do
mercado ou da metodologia de seleção? Definições e limiares congelados em ops/shadow_r.json (o hash vai em cada linha).

Pré-jogo: cada T-60/T-30 com odds coletadas grava BDH_<data>_<MODO>_SOMBRA_R_<stamp>.csv, um registro por mercado da casa casado
com uma projeção válida, com:
  - referências separadas: média da temporada, L20, L10, L5, produção por minuto e a projeção contextual (média e mediana do V7.1);
  - fase recente (L5 contra a temporada) e a fonte dela: minutos, volume, participação ou eficiência, mais a marca de função mudada;
  - histórico da linha: abertura informada pela fonte, coleta da manhã (se houver) e o registro desta execução, com as odds;
  - a leitura do BDH na mesma execução (convergência, só tendência individual, só defesa) e a direção dela.

Manhã: a auditoria confere o último registro antes de cada jogo, grava ops/sombra_r_avaliacao.csv uma vez por rodada e mostra:
  R1  a convergência perde pela combinação?    lado da leitura na linha da casa: convergência × só tendência × só defesa
  R2  o mercado supervaloriza a fase recente?  Under em quem está em alta, neutro e em baixa; e em alta por fonte da fase
  R3  o movimento da linha explica?            Under quando a linha subiu, ficou igual ou caiu desde a abertura
  secundárias (validação das 4 rodadas iniciais): contrário da convergência de alta; lado da média da temporada
  capacidade preditiva: erro de temporada, L20, L10, L5 e V7.1 nos mesmos casos (separado do resultado contra a casa)
Controle em todas: Under generalizado, nos mesmos mercados, linha, odd e horário de corte. Dependência: um registro por jogador,
métrica e jogo; intervalos por reamostragem de jogos, exibidos só com 10 ou mais jogos.

Linhas e odds das casas nunca entram no motor: tudo aqui roda depois do modelo, só com o que já foi gravado.

Uso (pré-jogo, na raiz do checkout do motor):
  python ops_src/ops/shadow_r.py record --rec-dir <registro> --out <pasta do dia> --mode T60 --players P --raw <ODDS_RAW> [--classes C]
"""
import argparse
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
import shadow_m as SM  # noqa: E402

CFG_PATH = HERE / "shadow_r.json"
CFG = json.loads(CFG_PATH.read_text())
M = ["pts", "reb", "ast", "fg3m"]
LEDGER = ("ops", "sombra_r_avaliacao.csv")
WINDOWS = [("season", None), ("l20", 20), ("l10", 10), ("l5", 5)]
REFS = [("season_mean", "Temporada"), ("l20_mean", "L20"), ("l10_mean", "L10"), ("l5_mean", "L5"), ("v71_mean", "V7.1")]
SIGNAL = {kl: k for k, v in CFG["R1"]["grupos"].items() for kl in v}
HOT, COLD, FLAT = "em alta", "em baixa", "neutro"
REF_COLS = ["season_mean", "l20_mean", "l10_mean", "l5_mean", "n_season", "n_l20", "n_l10", "n_l5", "season_min", "l5_min", "season_pm", "l5_pm",
            "fase_rel", "fase", "fonte", "parte_minutos", "parte_volume", "parte_eficiencia", "funcao_mudou"]


def params_hash():
    return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()[:12]


# ------------------------------------------------------------------ referências por jogador (base pública do motor, até a véspera)
def _agg(v):
    return dict(n=int(len(v)), mins=float(v.minutes_numeric.mean()), tsa=float(v.tsa.mean()), fg3a=float(v.fg3a.mean()),
                **{m: float(v[m].mean()) for m in M})


def baselines(players, date):
    """Por jogador, a temporada até a véspera e as janelas L20, L10 e L5 (só jogos com minutos): médias por jogo de minutos,
    produção, arremessos (FGA + 0,44·FTA) e tentativas de 3. `players` é o parquet do motor ou um DataFrame já carregado."""
    p = players.copy() if isinstance(players, pd.DataFrame) else pd.read_parquet(players)
    p.columns = p.columns.str.lower()
    p["game_date"] = pd.to_datetime(p.game_date).dt.tz_localize(None).dt.normalize()
    p = p[(p.game_date < pd.Timestamp(date).normalize()) & (p.minutes_numeric.fillna(0) > 0)]
    if p.empty:
        return {}
    season = p.sort_values("game_date").season_label.iloc[-1]
    p = p[p.season_label == season].copy()
    for c in ("fga", "fta", "fg3a"):
        p[c] = pd.to_numeric(p[c], errors="coerce").fillna(0.0) if c in p else 0.0
    p["tsa"] = p.fga + 0.44 * p.fta
    p["player_id"] = pd.to_numeric(p.player_id).astype("int64")
    p = p.sort_values(["player_id", "game_date"])
    out = {}
    for pid, g in p.groupby("player_id"):
        out[int(pid)] = {k: _agg(g if n is None else g.tail(n)) for k, n in WINDOWS}
    return out


def decompose(base, recent, m):
    """Variação da produção por jogo (recente − temporada) em minutos, volume e eficiência (log-média; igual a ops/matchup.decompose).
    Em rebotes e assistências a segunda parcela é a participação (produção por minuto) e a terceira é zero."""
    if m == "pts":
        fb = [base["mins"], base["tsa"] / base["mins"], base["pts"] / max(base["tsa"], 1e-9)]
        fr = [recent["mins"], recent["tsa"] / recent["mins"], recent["pts"] / max(recent["tsa"], 1e-9)]
    elif m == "fg3m":
        fb = [base["mins"], base["fg3a"] / base["mins"], base["fg3m"] / max(base["fg3a"], 1e-9)]
        fr = [recent["mins"], recent["fg3a"] / recent["mins"], recent["fg3m"] / max(recent["fg3a"], 1e-9)]
    else:
        fb = [base["mins"], base[m] / base["mins"], 1.0]
        fr = [recent["mins"], recent[m] / recent["mins"], 1.0]
    yb, yr = base[m], recent[m]
    if yb <= 0 or yr <= 0 or min(fb + fr) <= 0:
        return None
    L = (yr - yb) / (np.log(yr) - np.log(yb)) if abs(yr - yb) > 1e-9 else yr
    return [float(L * np.log(a / b)) for a, b in zip(fr, fb)]


def phase(b, m):
    """Fase recente: (L5 − temporada) ÷ max(temporada, piso). Devolve (distância, rótulo); sem os mínimos, (nan, None)."""
    c = CFG["fase"]
    if not b:
        return np.nan, None
    s, r = b["season"], b["l5"]
    if s["n"] < c["min_jogos_temporada"] or r["n"] < CFG["referencias"]["janelas"]["l5"] or s["mins"] < c["min_minutos_temporada"]:
        return np.nan, None
    rel = (r[m] - s[m]) / max(s[m], c["piso"][m])
    return float(rel), (HOT if rel >= c["limiar"] else COLD if rel <= -c["limiar"] else FLAT)


def source(b, m, label):
    """Fonte da fase (só em alta ou em baixa): a maior parcela da decomposição. Devolve (fonte ou None, [minutos, volume, eficiência])."""
    nanp = [np.nan, np.nan, np.nan]
    if not b or label not in (HOT, COLD):
        return None, nanp
    parts = decompose(b["season"], b["l5"], m)
    if parts is None:
        return None, nanp
    names = CFG["fonte"]["partes"][m]
    k = int(np.argmax(np.abs(parts[:len(names)])))
    return names[k], parts


def role_changed(b):
    if not b or b["season"]["mins"] <= 0 or b["l5"]["n"] < CFG["referencias"]["janelas"]["l5"]:
        return None
    return bool(abs(b["l5"]["mins"] - b["season"]["mins"]) / b["season"]["mins"] >= CFG["fonte"]["limiar_funcao"])


def ref_fields(b, m):
    """Referências, fase, fonte e função de um jogador numa métrica (tudo vazio se ele não está na base)."""
    d = dict.fromkeys(REF_COLS, np.nan)
    d.update(fase=None, fonte=None, funcao_mudou=None)
    if not b:
        return d
    for k, _ in WINDOWS:
        d[f"{'season' if k == 'season' else k}_mean"] = b[k][m]
        d[f"n_{k}"] = b[k]["n"]
    d["season_min"], d["l5_min"] = b["season"]["mins"], b["l5"]["mins"]
    d["season_pm"] = b["season"][m] / b["season"]["mins"] if b["season"]["mins"] > 0 else np.nan
    d["l5_pm"] = b["l5"][m] / b["l5"]["mins"] if b["l5"]["mins"] > 0 else np.nan
    d["fase_rel"], d["fase"] = phase(b, m)
    d["fonte"], (d["parte_minutos"], d["parte_volume"], d["parte_eficiencia"]) = source(b, m, d["fase"])
    d["funcao_mudou"] = role_changed(b)
    return d


# ------------------------------------------------------------------ linhas: abertura e manhã
def _last(c):
    c = c[c.fetched < c.start]
    return c.sort_values("fetched").groupby(["event", "key", "metric"]).tail(1).reset_index(drop=True) if len(c) else c


def opening_market(raw_files):
    """Abertura informada pela fonte (openBookOverUnder / openBookOdds) no último registro desta execução antes do jogo."""
    import multipla as MP
    parts = []
    for f in raw_files or []:
        try:
            c, _ = MP.parse_raw(f)
        except Exception:   # noqa: BLE001
            continue
        if len(c):
            parts.append(c)
    if not parts:
        return pd.DataFrame()
    c = _last(pd.concat(parts, ignore_index=True))
    return c.assign(line=c.open_line, odd_over=c.open_over, odd_under=c.open_under) if len(c) else c


def morning_market(out):
    """Primeira coleta ODDSMANHA do dia que traga mercado antes do jogo (a mesma que a linha cedo usa)."""
    import multipla as MP
    for f in sorted(Path(out).glob("BDH_*_PRELIMINAR_ODDSMANHA_*.json")):
        try:
            c, _ = MP.parse_raw(f)
        except Exception:   # noqa: BLE001
            continue
        c = _last(c) if len(c) else c
        if len(c):
            return c
    return pd.DataFrame()


def _attach(X, mk, tag, with_time=True):
    cols = dict(linha_casa=f"linha_{tag}", odd_over=f"odd_over_{tag}", odd_under=f"odd_under_{tag}", coleta_casa_utc=f"coleta_{tag}_utc")
    X = X.reset_index(drop=True)
    if mk is None or len(mk) == 0:
        t = pd.DataFrame(dict(linha_casa=np.nan, odd_over=np.nan, odd_under=np.nan, coleta_casa_utc=None), index=X.index)
    else:
        t = BA.match_market(X[["player", "metric", "start_utc"]], mk)[list(cols)]
    t = t.rename(columns=cols)
    return pd.concat([X, t if with_time else t.drop(columns=cols["coleta_casa_utc"])], axis=1)


# ------------------------------------------------------------------ pré-jogo
def market_rows(proj, names, market, base=None, classes=None, open_mk=None, morn_mk=None):
    """Um registro por mercado da casa casado com uma projeção válida: referências, fase, fonte, linhas e a leitura do BDH."""
    b = proj.assign(player=proj.player_id.map(names))
    b = b[b.player.notna()]
    out = []
    for m in M:
        x = b[["game_id", "team_id", "player_id", "player", "start_utc", "v3_min", f"dec_mean_{m}", f"dec_med_{m}"]].rename(
            columns={f"dec_mean_{m}": "v71_mean", f"dec_med_{m}": "v71_med"}).assign(metric=m)
        x = BA.match_market(x, market)
        out.append(x[x.linha_casa.notna()])
    X = pd.concat(out, ignore_index=True) if out else pd.DataFrame()
    if X.empty:
        return X
    X["prob_casa_over"] = np.array([BA.no_vig(a, c) for a, c in zip(X.odd_over, X.odd_under)], dtype=float)
    X = _attach(X, open_mk, "abertura", with_time=False)
    X = _attach(X, morn_mk, "manha")
    X["mov_linha"] = X.linha_casa - X.linha_abertura
    X = pd.concat([X, pd.DataFrame([ref_fields((base or {}).get(int(p)), m) for p, m in zip(X.player_id, X.metric)], index=X.index)], axis=1)
    cl = {}
    if classes is not None and len(classes):
        for r in classes.itertuples():
            cl[(int(r.player_id), r.metric)] = (r.klass, str(r.direction))
    read = [cl.get((int(p), m), (None, None)) for p, m in zip(X.player_id, X.metric)]     # listas puras: None não vira NaN no meio do caminho
    sinal = [SIGNAL.get(k) for k, _ in read]
    X["leitura_klass"] = [k for k, _ in read]
    X["leitura_dir"] = [d for _, d in read]
    X["sinal"] = sinal
    X["lado_leitura"] = [({"alta": "Over", "baixa": "Under"}.get(d) if s else None) for s, (_, d) in zip(sinal, read)]
    X["lado_temporada"] = [SM.model_side(a, c) for a, c in zip(X.season_mean, X.linha_casa)]
    return X


def record(rec_dir, out, mode, raw_files, names, classes=None, base=None, now=None):
    """Monta e grava o arquivo da sombra R desta execução. Devolve (caminho ou None, contagens)."""
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    man = json.loads((Path(rec_dir) / "manifest.json").read_text())
    target = man["target_date"]
    market = BA.load_market(out, files=raw_files)
    X = market_rows(SM.projections(rec_dir), names, market, base, classes, opening_market(raw_files), morning_market(out))
    if X is None or X.empty:
        return None, dict(mercados=0, com_fase=0, com_leitura=0, com_abertura=0)
    R = X.copy()
    R["start_utc"] = pd.to_datetime(R.start_utc, utc=True, format="mixed").map(lambda t: t.isoformat())
    R.insert(0, "record_type", "SHADOW_R_PREGAME")
    R.insert(1, "target_date", target)
    R.insert(2, "mode", mode)
    R.insert(3, "generated_at_utc", now.isoformat())
    R["param_version"] = CFG["versao"]
    R["param_hash"] = params_hash()
    R["engine_note"] = "pós-modelo; só simulação; nada entra no motor"
    f = Path(out) / f"BDH_{target}_{mode}_SOMBRA_R_{now.strftime('%Y%m%dT%H%M%SZ')}.csv"
    R.to_csv(f, index=False)
    return f, dict(mercados=len(X), com_fase=int(X.fase.notna().sum()), com_leitura=int(X.sinal.notna().sum()),
                   com_abertura=int(X.linha_abertura.notna().sum()))


# ------------------------------------------------------------------ conferência (manhã)
def final_rows(day_dir):
    """Para cada jogo, o último arquivo da sombra R gravado antes do início."""
    fs = sorted(Path(day_dir).glob("BDH_*_SOMBRA_R_*.csv"))
    if not fs:
        return pd.DataFrame()
    R = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in fs], ignore_index=True)
    R["gen"] = pd.to_datetime(R.generated_at_utc, utc=True, format="mixed")
    R["start"] = pd.to_datetime(R.start_utc, utc=True, format="mixed")
    R = R[R.gen < R.start]
    if R.empty:
        return R
    R = R.join(R.groupby("game_id").gen.max().rename("last"), on="game_id")
    return R[R.gen == R["last"]].drop(columns="last").reset_index(drop=True)


def grade(R, act):
    """Resultado real por mercado: Under (controle), lado da leitura e lado da média da temporada, todos na linha da casa;
    e o erro absoluto de cada referência."""
    if R is None or R.empty:
        return R
    a = act[act.minutes_numeric.fillna(0) > 0].copy()
    a["player_id"] = pd.to_numeric(a.player_id).astype("int64")
    a = a.drop_duplicates("player_id").set_index("player_id")
    R = R.copy()
    R["real"] = [float(a.loc[int(p), m]) if int(p) in a.index else np.nan for p, m in zip(R.player_id, R.metric)]
    R["real_min"] = [float(a.loc[int(p), "minutes_numeric"]) if int(p) in a.index else np.nan for p in R.player_id]
    R["resultado"] = np.where(R.real.notna(), "jogou", "não jogou")
    sides = dict(under=pd.Series("Under", index=R.index), leitura=R.lado_leitura, temporada=R.lado_temporada)
    for tag, side in sides.items():
        side = side.where(side.isin(["Over", "Under"]))
        b = BA.book_fields(R.assign(side=side.fillna("Over")))
        bad = side.isna()
        R[f"acerto_{tag}"] = b.acerto_linha_casa.mask(bad, pd.NA)
        R[f"retorno_{tag}"] = b.retorno.mask(bad, np.nan)
        R[f"prob_{tag}"] = b.prob_casa.mask(bad, np.nan)
    for col, _ in REFS:
        R["erro_" + col.replace("_mean", "")] = (R.real - pd.to_numeric(R[col], errors="coerce")).abs()
    return R


def record_eval(records, day, G):
    f = Path(records).joinpath(*LEDGER)
    if G is None or G.empty:
        return False
    old = pd.read_csv(f, usecols=["target_date"]) if f.exists() else pd.DataFrame()
    if len(old) and day in set(old.target_date.astype(str)):
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    G.drop(columns=[c for c in ("gen", "start") if c in G.columns]).to_csv(f, mode="a", header=not f.exists(), index=False)
    return True


def _row(lab, v, tag, n_boot=2000):
    """Acerto do lado `tag` contra a probabilidade da casa e retorno por unidade; o intervalo só aparece com jogos suficientes."""
    r = SM._row(lab, v, ok=f"acerto_{tag}", ret=f"retorno_{tag}", exp=f"prob_{tag}", n_boot=n_boot)
    if r.get("n") and r.get("jogos", 0) < CFG["ic_min_jogos"]:
        for k in ("dif_ci", "ret_ci"):
            if k in r:
                r[k] = (np.nan, np.nan)
    return r


def summary(G, n_boot=2000):
    """Medidas pré-registradas no acumulado. Devolve {bloco: linhas}; cada linha traz n, rodadas, jogos, acerto, esperado e retorno."""
    out = {}
    if G is None or G.empty:
        return out
    mk = G[G.resultado == "jogou"].copy()
    if mk.empty:
        return out
    for c in ("linha_casa", "linha_abertura", "mov_linha", "season_mean", "fase_rel"):
        mk[c] = pd.to_numeric(mk[c], errors="coerce")
    ctl = lambda v, lab="Controle: Under nos mesmos mercados": _row(lab, v, "under", n_boot)   # noqa: E731
    # R1 — a convergência perde pela combinação?
    rd = mk[mk.sinal.notna()]
    if len(rd):
        labs = (("convergência", "Convergência (lado da leitura)"), ("só tendência", "Só tendência individual (lado da leitura)"),
                ("só defesa", "Só defesa (lado da leitura)"))
        out["R1"] = [_row(lab, rd[rd.sinal == k], "leitura", n_boot) for k, lab in labs] + [ctl(rd)]
    # R2 — o mercado supervaloriza a fase recente?
    ph = mk[mk.fase.notna()]
    if len(ph):
        rows = []
        for k in (HOT, FLAT, COLD):
            v = ph[ph.fase == k]
            r = _row(f"{k.capitalize()}: Under", v, "under", n_boot)
            if len(v):
                piso = v.metric.map(CFG["fase"]["piso"]).astype(float)
                r["linha_vs_temp"] = float(((v.linha_casa - v.season_mean) / np.maximum(v.season_mean, piso)).mean())
                r["fase_rel"] = float(v.fase_rel.mean())
            rows.append(r)
        hot = ph[ph.fase == HOT]
        for f in ("minutos", "volume", "participação", "eficiência"):
            rows.append(_row(f"Em alta por {f}: Under", hot[hot.fonte == f], "under", n_boot))
        rows.append(_row("Em alta com função mudada: Under", hot[hot.funcao_mudou.astype(str).str.lower() == "true"], "under", n_boot))
        out["R2"] = rows + [ctl(ph)]
    # R3 — o movimento da linha explica?
    mv = mk[mk.mov_linha.notna()]
    if len(mv):
        out["R3"] = [_row("Linha subiu desde a abertura: Under", mv[mv.mov_linha > 0], "under", n_boot),
                     _row("Linha igual: Under", mv[mv.mov_linha == 0], "under", n_boot),
                     _row("Linha caiu desde a abertura: Under", mv[mv.mov_linha < 0], "under", n_boot), ctl(mv)]
        both = mv[mv.fase.isin([HOT, COLD])]
        out["R3_fase"] = {k: dict(n=int((both.fase == k).sum()), subiu=float((both[both.fase == k].mov_linha > 0).mean()),
                                  caiu=float((both[both.fase == k].mov_linha < 0).mean())) for k in (HOT, COLD) if (both.fase == k).any()}
    # secundárias — validação prospectiva do que apareceu nas 4 rodadas iniciais
    out["S"] = [_row("S1. Contrário da convergência de alta (Under)", mk[(mk.sinal == "convergência") & (mk.lado_leitura == "Over")], "under", n_boot),
                _row("S2. Lado da média da temporada: assistências", mk[mk.metric == "ast"], "temporada", n_boot),
                _row("S2. Lado da média da temporada: cestas de 3", mk[mk.metric == "fg3m"], "temporada", n_boot),
                _row("Lado da média da temporada: todas as métricas", mk, "temporada", n_boot), ctl(mk, "Controle: Under em todos os mercados")]
    # capacidade preditiva: erro de cada referência nos mesmos casos
    ecols = ["erro_" + c.replace("_mean", "") for c, _ in REFS]
    pe = mk.dropna(subset=ecols)
    if len(pe):
        out["P"] = [dict(grupo=lab, n=len(v), **{c: float(v[c].mean()) for c in ecols})
                    for lab, v in (("Todos os mercados com referência", pe), ("Em alta", pe[pe.fase == HOT]), ("Em baixa", pe[pe.fase == COLD])) if len(v)]
    return out


def _table(rows, extra=None):
    pc, sg = BA.pc, BA.sg
    trs = []
    for r in rows:
        if not r.get("n"):
            trs.append(f"<tr><td>{_h.escape(r['grupo'])}</td><td class='n'>0</td><td colspan='5' class='mu'>sem casos</td></tr>")
            continue
        ci = lambda t, suf="": (f" <span class='mu'>({sg(100 * t[0])}{suf} a {sg(100 * t[1])}{suf})</span>" if t is not None and np.isfinite(t[0]) else "")   # noqa: E731
        dif = f"{sg(100 * r['dif'])}{ci(r.get('dif_ci'))}" if np.isfinite(r.get("dif", np.nan)) else "—"
        ret = f"{sg(100 * r['ret'])}%{ci(r.get('ret_ci'), '%')}" if np.isfinite(r.get("ret", np.nan)) else "—"
        ex = extra(r) if extra else ""
        trs.append(f"<tr><td>{_h.escape(r['grupo'])}{ex}</td><td class='n'>{r['n']}</td><td class='n'>{r.get('rodadas', 0)}</td><td class='n'>{pc(r['acerto'], 1)}</td>"
                   f"<td class='n'>{pc(r['esperado'], 1)}</td><td class='n'>{dif}</td><td class='n'>{ret}</td></tr>")
    return ("<div class='tw'><table><thead><tr><th>Grupo</th><th class='n'>n</th><th class='n'>Rodadas</th><th class='n'>Acerto</th><th class='n'>Esperado pela casa</th>"
            f"<th class='n'>Diferença p.p. (IC 90%)</th><th class='n'>Retorno/unid. (IC 90%)</th></tr></thead><tbody>{''.join(trs)}</tbody></table></div>")


def summary_html(S, G):
    pc, sg, n1 = BA.pc, BA.sg, BA.n1
    head = "<h2 id='sombra-r'>Sombra R: regressão à média e fase recente (pré-registrada em 04/12)</h2>"
    if not S:
        return (head + "<p class='mu'>Ainda sem rodada conferida. A camada grava, antes do jogo, as referências (temporada, L20, L10, L5, por minuto, V7.1), "
                "a fase recente com a fonte dela e o histórico da linha; só simulação, nenhum cartão muda.</p>")
    rounds = G.target_date.nunique() if G is not None and len(G) else 0
    H = [head, f"<p class='mu'>Acumulado de {rounds} rodada(s), só com registros gravados antes do jogo depois de 04/12. Camada experimental em simulação: nada aqui "
               "muda cartão, limiar, V3 ou V7.1 (ops/shadow_r.json, hash em cada registro). Acerto e retorno são do lado indicado na linha de consenso da casa; "
               f"o intervalo de 90% (reamostragem de jogos) só aparece com {CFG['ic_min_jogos']} ou mais jogos. Revisão só quando o padrão aparecer em pelo menos "
               "70% de 10 ou mais rodadas com 150 ou mais casos.</p>"]
    if S.get("R1"):
        H.append(f"<h3>R1. {_h.escape(CFG['R1']['nome'])}</h3>" + _table(S["R1"]) +
                 "<p class='mu'>Lado = direção da leitura do BDH na mesma execução (alta = Over, baixa = Under). Se a convergência ficar abaixo de cada sinal "
                 "isolado, o problema está na combinação, isto é, na metodologia de seleção.</p>")
    if S.get("R2"):
        ex = lambda r: (f"<div class='mu'>L5 {sg(100 * r['fase_rel'], 0)}% contra a temporada · linha da casa {sg(100 * r['linha_vs_temp'], 0)}% contra a temporada</div>"   # noqa: E731
                        if "linha_vs_temp" in r else "")
        H.append(f"<h3>R2. {_h.escape(CFG['R2']['nome'])}</h3>" + _table(S["R2"], ex) +
                 "<p class='mu'>Fase = (L5 − temporada) ÷ temporada, com corte de 15%. Se o mercado supervalorizasse a fase, o Under em quem está em alta "
                 "renderia acima do controle. Fonte da fase: minutos ou função mudada indicam mudança estrutural; eficiência indica tendência temporária.</p>")
    if S.get("R3"):
        fx = S.get("R3_fase") or {}
        txt = "; ".join(f"{k}: a linha subiu em {pc(v['subiu'])} e caiu em {pc(v['caiu'])} dos {v['n']} casos" for k, v in fx.items())
        H.append(f"<h3>R3. {_h.escape(CFG['R3']['nome'])}</h3>" + _table(S["R3"]) +
                 "<p class='mu'>Movimento = linha de consenso no último registro − linha de abertura informada pela fonte."
                 + (f" Fase × movimento: {_h.escape(txt)}." if txt else "") + "</p>")
    if S.get("S"):
        H.append("<h3>Validação do que apareceu nas 4 rodadas iniciais</h3>" + _table(S["S"]) +
                 "<p class='mu'>Achados depois do fato (30/11 a 03/12), aqui só com rodadas novas. Lado da média da temporada = Over se a média está acima "
                 "da linha da casa, Under se abaixo.</p>")
    if S.get("P"):
        ths = "".join(f"<th class='n'>{_h.escape(lab)}</th>" for _, lab in REFS)
        trs = "".join(f"<tr><td>{_h.escape(r['grupo'])}</td><td class='n'>{r['n']}</td>" +
                      "".join(f"<td class='n'>{n1(r['erro_' + c.replace('_mean', '')], 2)}</td>" for c, _ in REFS) + "</tr>" for r in S["P"])
        H.append("<h3>Capacidade preditiva: erro médio absoluto de cada referência nos mesmos casos</h3>"
                 f"<div class='tw'><table><thead><tr><th>Grupo</th><th class='n'>n</th>{ths}</tr></thead><tbody>{trs}</tbody></table></div>"
                 "<p class='mu'>Mede previsão do resultado, separada do resultado contra a casa: uma referência pode errar menos e ainda assim não ter "
                 "vantagem sobre a linha. O V3 não entra aqui; o livro de confirmação é quem decide V7.1 × V3.</p>")
    return "".join(H)


def audit_block(records, day, act, no_ledger=False):
    """Confere a rodada (último registro antes de cada jogo), grava uma vez e devolve o bloco HTML do acumulado."""
    G = grade(final_rows(Path(records) / "reports" / day), act)
    if G is not None and len(G) and not no_ledger:
        record_eval(records, day, G)
    f = Path(records).joinpath(*LEDGER)
    hist = pd.read_csv(f, dtype={"game_id": str}) if f.exists() else pd.DataFrame()
    if no_ledger and G is not None and len(G):
        hist = pd.concat([hist[hist.target_date.astype(str) != day] if len(hist) else hist, G], ignore_index=True)
    return summary_html(summary(hist), hist)


# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("record")
    a.add_argument("--rec-dir", required=True); a.add_argument("--out", required=True); a.add_argument("--mode", required=True)
    a.add_argument("--players"); a.add_argument("--classes")
    a.add_argument("--raw", nargs="*", help="ODDS_RAW desta execução (padrão: o mais recente do modo)")
    a.add_argument("--no-names", action="store_true")
    z = ap.parse_args()
    out = Path(z.out)
    raw = [Path(x) for x in (z.raw or [])] or sorted(out.glob(f"BDH_*_{z.mode}_ODDS_RAW_*.json"))[-1:]
    if not raw:
        print(json.dumps(dict(sombra_r="sem ODDS_RAW nesta execução; nada gravado")))
        return
    cls = pd.read_csv(z.classes, dtype={"game_id": str}) if z.classes and Path(z.classes).exists() else None
    names = {}
    if not z.no_names:
        import report_game as rg
        names = rg.load_registry()[0]
    if not names and cls is not None:   # parcial: só quem tem leitura
        names = dict(zip(cls.player_id.astype(int), cls.player))
    man = json.loads((Path(z.rec_dir) / "manifest.json").read_text())
    base = baselines(z.players, man["target_date"]) if z.players else {}
    f, cnt = record(z.rec_dir, out, z.mode, raw, names, cls, base)
    print(json.dumps(dict(sombra_r=str(f) if f else None, **cnt), ensure_ascii=False))


if __name__ == "__main__":
    main()
