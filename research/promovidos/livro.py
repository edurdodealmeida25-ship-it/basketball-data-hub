"""Livro de promovidos por horário + painel experimental (Eduardo, 06/12/2026) — só pesquisa, só lê os registros da operação.

Lê de `records/` (branch bdh/prospective-records): escalações de todos os horários, base do dia da sombra, registros da sombra,
odds (manhã, T-60, T-30 e a coleta pós-escalação do T-15), titulares realizados (ops/e1_tit) e o resultado (ledger).
As projeções do E1 são recalculadas com o código e os parâmetros congelados da sombra (ops/e1_sombra.py + .json), sem alterá-los.
Não grava nada em `records/`. Não calcula eficácia agregada: a régua (REGUA_PROMOVIDOS.md) só permite isso na leitura prevista.
"""
import argparse
import glob
import html as H
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for q in (ROOT / "ops", HERE.parent / "e1b" / "vendor"):
    sys.path.insert(0, str(q))
import book_audit as BA  # noqa: E402
import disponibilidade as DSP  # noqa: E402
import e1_sombra as ES  # noqa: E402
from odds_compare import name_key  # noqa: E402

M = ES.M
THR = 0.6
ORDER = ["PRELIMINAR", "T60", "T30", "T15"]
LAB = dict(PRELIMINAR="Manhã", T60="T-60", T30="T-30", T15="T-15")
MAIN = "T15"
ODDS_PAT = ("BDH_*_ODDSMANHA_*.json", "BDH_*_ODDS_RAW_*.json", "BDH_*_ODDSE1_*.json")
TEAM_FIX = {"LOS_ANGELES_CLIPPERS_NBA": "LA_CLIPPERS_NBA"}


def ts(stamp):
    return pd.to_datetime(stamp, format="%Y%m%dT%H%M%SZ", utc=True)


def team_map():
    import injury_ids as I
    return {k.upper().replace(" ", "_") + "_NBA": v for k, v in I.TEAMS.items()}


def group(st, st_rec):
    d = st - st_rec
    return "promovido" if d >= THR else ("rebaixado" if d <= -THR else ("titular_estavel" if st == 1 else "reserva_estavel"))


def lineup_rows(dd, B, rec):
    """Uma linha por jogador da base × coleta de escalação anterior ao início (game_status = 1)."""
    tgt = dd.name
    rows, names = [], {}
    for f in sorted(glob.glob(str(dd / f"BDH_{tgt}_*_ESCALACAO_*.json"))):
        mode, stamp = Path(f).name.split("_")[2], Path(f).stem.rsplit("_", 1)[-1]
        esc = DSP.times_escalacao(json.loads(Path(f).read_text(encoding="utf-8")))
        for tid, t in esc.items():
            names.update(t["nomes"])
            if str(t.get("game_status")) != "1" or not t["status"] or not t["titulares"]:
                continue
            for r in B[B.team_id == tid].itertuples(index=False):
                pid = int(r.player_id)
                st = 1.0 if pid in t["titulares"] else 0.0
                sr = rec.get(pid)
                rows.append(dict(data=tgt, game_id=r.game_id, team_id=tid, player_id=pid, horario=mode, coleta_escalacao_utc=ts(stamp),
                                 escalacao_arquivo=Path(f).name, status=t["status"], escalacao_ts_nba=t["ts"], inativo=pid in t["inativos"],
                                 st=st, st_rec=sr, st_rec_conhecido=sr is not None))
    return pd.DataFrame(rows), names


def odds_files(dd):
    out = []
    for pat in ODDS_PAT:
        for f in glob.glob(str(dd / pat)):
            out.append((ts(Path(f).stem.rsplit("_", 1)[-1]), Path(f)))
    return sorted(out)


def pick_market(files, cache, t_lineup, t_proj, match):
    """Primeira coleta de odds com o jogador feita depois da escalação (e das projeções, quando há registro);
    senão, a última anterior com o jogador (inválida no tempo, mas mantida no livro)."""
    need = max(t for t in (t_lineup, t_proj) if t is not None and pd.notna(t))
    for t, f in files:
        if t >= need:
            q = match(cache(f))
            if len(q):
                return q, True, ""
    for t, f in reversed(files):
        if t < need:
            q = match(cache(f))
            if len(q):
                return q, False, "odd anterior à escalação ou às projeções"
    return [], False, "sem mercado para o jogador" if files else "sem coleta de odds"


def build_day(dd, records, box, dist=None):
    tgt = dd.name
    bf = dd / f"BDH_{tgt}_E1BASE.csv"
    if not bf.exists():
        return None, None
    B = pd.read_csv(bf, dtype={"game_id": str})
    B["team_id"], B["player_id"] = B.team_id.astype("int64"), B.player_id.astype("int64")
    S, cov = ES.starters_by_pid(ES.load_cache(records, tgt), box)
    rec = ES.recent_start(box, S, tgt)
    Lr, names = lineup_rows(dd, B, rec)
    if Lr.empty:
        return None, None
    # última coleta de cada horário por jogador (antes do início)
    Lr = Lr.sort_values("coleta_escalacao_utc").groupby(["player_id", "horario"]).tail(1)
    Lr["st_rec_f"] = Lr.st_rec.fillna(Lr.st)
    Lr["grupo_identificado"] = [group(a, b) for a, b in zip(Lr.st, Lr.st_rec_f)]
    Lr.loc[Lr.inativo, "grupo_identificado"] = "inativo"
    X = Lr.merge(B.drop(columns=["target_date"], errors="ignore"), on=["game_id", "team_id", "player_id"], how="left")
    X = ES.shadow(X.assign(st_rec=X.st_rec_f))
    # registro original da sombra (T-30/T-15): horário em que as projeções foram gravadas e conferência do recálculo
    sh = []
    for f in sorted(glob.glob(str(dd / f"BDH_{tgt}_*_SOMBRAE1_*.csv"))):
        s = pd.read_csv(f, dtype={"game_id": str})
        s["horario"] = Path(f).name.split("_")[2]; s["sombra_arquivo"] = Path(f).name
        sh.append(s)
    if sh:
        s = pd.concat(sh, ignore_index=True)
        s["generated_utc"] = pd.to_datetime(s.generated_utc, utc=True)
        s = s[s.pregame.astype(str) == "True"].sort_values("generated_utc").groupby(["player_id", "horario"]).tail(1)
        keep = ["player_id", "horario", "generated_utc", "sombra_arquivo", "e1_min", "start_utc"] + [c for c in s.columns if c.startswith("op_")]
        X = X.merge(s[keep].rename(columns={"generated_utc": "projecoes_gravadas_utc", "e1_min": "e1_min_sombra"}), on=["player_id", "horario"], how="left")
        X["dif_recalculo_min"] = (X.e1_min - X.e1_min_sombra).abs()
    else:
        X["projecoes_gravadas_utc"] = pd.NaT; X["sombra_arquivo"] = None; X["start_utc"] = None
    try:      # quem não está no quinteto publicado não vem com nome na escalação: cadastro estático da NBA como apoio
        from nba_api.stats.static import players as _pl
        for x in _pl.get_players():
            names.setdefault(int(x["id"]), x["full_name"])
    except Exception:   # noqa: BLE001
        pass
    X["nome"] = X.player_id.map(lambda i: names.get(int(i), str(i)))
    X["key"] = X.nome.map(name_key)
    # realizado: titular (ESPN) e produção (ledger da operação)
    rf = Path(records) / "ops" / "e1_tit" / f"{tgt}.csv"
    if rf.exists():
        R = pd.read_csv(rf); R["key"] = R.name.map(name_key)
        R = R.drop_duplicates(["team_id", "key"])
        X = X.merge(R[["team_id", "key", "starter"]].rename(columns={"starter": "titular_real"}), on=["team_id", "key"], how="left")
    else:
        X["titular_real"] = None
    lf = Path(records) / "ledger" / f"{tgt}.csv"
    if lf.exists():
        Lg = pd.read_csv(lf, dtype={"game_id": str}).sort_values("generated_at_utc").drop_duplicates("player_id", keep="last")
        cols = ["player_id", "real_min"] + [f"real_{s}" for s in M] + [f"dec_mean_{s}" for s in M] + [f"p10_{s}" for s in M] + [f"p90_{s}" for s in M] + ["start_utc"]
        X = X.drop(columns=["start_utc"], errors="ignore").merge(Lg[[c for c in cols if c in Lg]], on="player_id", how="left")
        X["fechado"] = True
    else:
        X["fechado"] = False
    # só entra no livro quem foi identificado (ou realizado) como promovido ou rebaixado em algum horário
    flag = X.groupby("player_id").grupo_identificado.transform(lambda g: g.isin(["promovido", "rebaixado"]).any())
    if "titular_real" in X and X.titular_real.notna().any():
        stt = X.titular_real.map({True: 1.0, False: 0.0, "True": 1.0, "False": 0.0})
        X["grupo_realizado"] = [group(a, b) if pd.notna(a) else None for a, b in zip(stt, X.st_rec_f)]
        flag = flag | X.grupo_realizado.isin(["promovido", "rebaixado"])
        X["erro_de_confirmacao"] = [bool(pd.notna(a) and a != b) for a, b in zip(stt, X.st)]
    Bk = X[flag].copy()
    # mercado
    files = odds_files(dd)
    TM = team_map(); memo = {}
    def cache(f):
        if f not in memo:
            mk = BA.load_market(dd, files=[f])
            mk["team_id_sgo"] = mk.team_sgo.map(lambda x: TM.get(TEAM_FIX.get(x, x)))
            memo[f] = mk
        return memo[f]
    mrows = []
    for r in Bk.itertuples(index=False):
        tp = getattr(r, "projecoes_gravadas_utc", None)
        base = dict(data=tgt, game_id=r.game_id, team_id=r.team_id, player_id=r.player_id, nome=r.nome, horario=r.horario,
                    grupo_identificado=r.grupo_identificado, status=r.status, coleta_escalacao_utc=r.coleta_escalacao_utc, projecoes_gravadas_utc=tp)
        q, valid, why = pick_market(files, cache, r.coleta_escalacao_utc, tp,
                                    lambda mk, r=r: mk[(mk.key == r.key) & (mk.team_id_sgo.isna() | (mk.team_id_sgo == r.team_id))])
        if not len(q):
            mrows.append(dict(base, metric=None, temporal_valido=False, motivo=why))
            continue
        for m in q.itertuples(index=False):
            if pd.isna(m.line) or pd.isna(m.odd_over) or pd.isna(m.odd_under):
                continue
            ok = valid and (m.fetched < m.start) and r.status == "Confirmed"
            motivo = "" if ok else (why or ("escalação ainda não confirmada" if r.status != "Confirmed" else "coleta depois do início"))
            row = dict(base, metric=m.metric, linha=float(m.line), odd_over=float(m.odd_over), odd_under=float(m.odd_under), odds_coletadas_utc=m.fetched,
                       odds_arquivo=m.raw_file, inicio_utc=m.start, temporal_valido=bool(ok), motivo=motivo, p_casa=BA.no_vig(m.odd_over, m.odd_under),
                       v71=float(getattr(r, "base_" + m.metric)), e1=float(getattr(r, "e1_" + m.metric)))
            if dist is not None:
                ln = np.array([float(m.line)])
                row["p_v71"] = float(dist["V3"][m.metric].prob_over(np.array([row["v71"]]), ln)[0])
                row["p_e1"] = float(dist["TIT"][m.metric].prob_over(np.array([row["e1"]]), ln)[0])
            real = getattr(r, "real_" + m.metric, np.nan)
            row["real"] = real; row["devolucao"] = bool(pd.notna(real) and real == m.line)
            mrows.append(row)
    return Bk, pd.DataFrame(mrows)


# ------------------------------------------------------------------ distribuições congeladas (mesmo ajuste do retrospectivo)
def frozen_dist(z):
    sys.path.insert(0, str(HERE.parent / "e1c")); sys.path.insert(0, str(HERE.parent / "e1b"))
    import e1c as C
    import e1b as Bm
    from challengers import model as md
    _, _, E = C.build(z)
    dev, ajd, val, exp_, v_all = C.masks(E)
    fitm, cfit, ctgt = dev | v_all, dev, v_all
    cols = ["v3_min", "big_dst", "sm_dst", "dst"]
    m = md.fit_lin(E[cols].to_numpy(float)[dev], E.minutes_numeric.to_numpy(float)[dev])
    mins = {"V3": E.v3_min.to_numpy(float), "TIT": np.clip(md.pred_lin(m, E[cols].to_numpy(float)), 0, 48)}
    return {k: {s: Bm.dist(E, s, mins[k], mins[k], fitm, cfit, ctgt)["obj"][1] for s in M} for k in mins}


# ------------------------------------------------------------------ painel
def n(x, d=1):
    return "—" if x is None or pd.isna(x) else f"{float(x):.{d}f}".replace(".", ",").replace("-", "−")


def hm(t):
    return "—" if t is None or pd.isna(t) else pd.Timestamp(t).tz_convert("America/Sao_Paulo").strftime("%Hh%M")


CSS = """:root{color-scheme:light dark;--bg:light-dark(#fff,#07130d);--ink:light-dark(#0b0b10,#e9f3ee);--mu:light-dark(#5b6270,#9fb3a8);--line:light-dark(#e3e6ea,#1f3328);--card:light-dark(#f7f8fa,#0c1c14);--g:#00a862;--r:light-dark(#c2410c,#fb923c);--y:light-dark(#a16207,#facc15)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Inter,system-ui,sans-serif;overflow-x:clip}
.wrap{max-width:1180px;margin:0 auto;padding:18px 16px 40px}h1{font:700 clamp(24px,3.4vw,36px)/1.1 "Space Grotesk",Inter,sans-serif;margin:.2em 0 .3em;text-wrap:balance}h2{font:700 20px "Space Grotesk",Inter,sans-serif;margin:26px 0 8px}h3{font:700 18px "Space Grotesk",Inter,sans-serif;margin:0 0 2px}
.mu{color:var(--mu);font-size:13px}.warn{background:color-mix(in srgb,var(--y) 14%,transparent);border-radius:12px;padding:12px 16px;margin:12px 0}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:14px 0}@media(max-width:800px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
.kpi{border:1px solid var(--line);border-radius:12px;padding:12px}.kpi b{display:block;font:700 24px "Space Grotesk",Inter,sans-serif}.kpi span{font-size:13px;color:var(--mu)}
.grid{display:grid;grid-template-columns:minmax(0,1fr);gap:14px}
.card{border:1px solid var(--line);border-radius:14px;padding:14px 16px;background:var(--card)}
.tag{display:inline-block;font-size:11.5px;font-weight:600;padding:2px 9px;border-radius:99px;background:color-mix(in srgb,var(--y) 22%,transparent);margin:0 4px 4px 0}.tag.x{background:color-mix(in srgb,var(--mu) 16%,transparent)}.tag.b{background:color-mix(in srgb,var(--r) 22%,transparent)}
.tl{display:flex;flex-wrap:wrap;gap:4px;margin:8px 0}.tl span{font-size:11.5px;padding:3px 7px;border-radius:6px;background:color-mix(in srgb,var(--g) 16%,transparent);white-space:nowrap}.tl span.o{background:color-mix(in srgb,var(--mu) 16%,transparent)}.tl span.c{outline:1.5px solid var(--ink)}
table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}th{color:var(--mu);font-weight:600;font-size:12px}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.scroll{overflow-x:auto}"""
MET = dict(pts="Pontos", reb="Rebotes", ast="Assistências", fg3m="Cestas de 3")
GL = dict(promovido="Promovido a titular", rebaixado="Rebaixado ao banco", titular_estavel="Titular estável", reserva_estavel="Reserva estável", inativo="Inativo")


def card(g, mk, teams):
    g = g.assign(o=g.horario.map(ORDER.index)).sort_values("o")
    last = g.iloc[-1]
    grp = last.grupo_identificado
    tags = f"<span class='tag'>EXPERIMENTAL · não é seleção</span><span class='tag x'>{GL.get(grp, grp)}</span>"
    risks = []
    if last.status != "Confirmed":
        risks.append("escalação ainda esperada, não confirmada")
    if g.grupo_identificado.nunique() > 1:
        risks.append("a função mudou entre os horários")
    if not bool(last.st_rec_conhecido):
        risks.append("sem histórico de titularidade na temporada")
    if last.get("erro_de_confirmacao") is True:
        risks.append("erro de confirmação: o quinteto real foi outro"); tags += "<span class='tag b'>Erro de confirmação</span>"
    tl = "".join(f"<span class='{'' if r.st == 1 else 'o'}{' c' if r.status == 'Confirmed' else ''}'>{LAB[r.horario]} {hm(r.coleta_escalacao_utc)} · "
                 f"{'inativo' if r.inativo else ('titular' if r.st == 1 else 'banco')} ({'confirmado' if r.status == 'Confirmed' else 'esperado'})</span>" for r in g.itertuples())
    q = mk[(mk.player_id == last.player_id) & (mk.horario == last.horario) & mk.metric.notna()] if len(mk) else mk
    closed = bool(last.fechado) and pd.notna(last.get("real_min"))
    rows = (f"<tr><td>Minutos</td><td class=n>{n(last.v3_min)}</td><td class=n>{n(last.e1_min)}</td><td class=n>{n(last.e1_min - last.v3_min)}</td>"
            f"<td class=n>—</td><td class=n>—</td><td class=n>—</td><td class=n>{n(last.real_min) if closed else '—'}</td></tr>")
    for s in M:
        m = q[q.metric == s]
        rng = f"{n(last.get('p10_' + s), 0)} a {n(last.get('p90_' + s), 0)}" if pd.notna(last.get("p10_" + s, np.nan)) else "—"
        if len(m):
            m = m.iloc[0]
            lin = f"{n(m.linha)} · {n(m.odd_over, 2)} / {n(m.odd_under, 2)}<br><span class='mu'>{hm(m.odds_coletadas_utc)}{'' if m.temporal_valido else ' · fora da ordem'}</span>"
            pr = f"{n(100 * m.p_casa, 0)}% · {n(100 * m.p_v71, 0)}% · {n(100 * m.p_e1, 0)}%" if "p_e1" in m and pd.notna(m.get("p_e1", np.nan)) else f"{n(100 * m.p_casa, 0)}% · — · —"
        else:
            lin, pr = "sem linha", "—"
        rows += (f"<tr><td>{MET[s]}</td><td class=n>{n(last['base_' + s])}</td><td class=n>{n(last['e1_' + s])}</td><td class=n>{n(last['e1_' + s] - last['base_' + s])}</td>"
                 f"<td class=n>{rng}</td><td class=n>{lin}</td><td class=n>{pr}</td><td class=n>{n(last.get('real_' + s), 0) if closed else '—'}</td></tr>")
    if not len(q):
        risks.append("sem linha de mercado")
    elif not q.temporal_valido.any():
        risks.append("odd fora da ordem temporal (coletada antes da escalação confirmada ou das projeções); não entra na comparação com a casa")
    opp = ""
    return (f"<div class='card'>{tags}<h3>{H.escape(str(last.nome))}</h3><div class='mu'>{H.escape(teams.get(int(last.team_id), str(last.team_id)))}{opp} · titular em "
            f"{n(100 * last.st_rec_f, 0)}% dos últimos jogos</div><div class='tl'>{tl}</div><div class='scroll'><table><tr><th></th><th class=n>V7.1</th><th class=n>E1</th>"
            f"<th class=n>Diferença</th><th class=n>Faixa 10–90% (V7.1)</th><th class=n>Linha · over / under</th><th class=n>Over: casa · V7.1 · E1</th><th class=n>Resultado</th></tr>{rows}</table></div>"
            f"<p class='mu'><b>Riscos e invalidações:</b> {H.escape('; '.join(risks)) if risks else 'nenhum registrado'}.</p></div>")


def panel(Bk, Mk, cnt, out):
    import injury_ids as I
    teams = {v: k for k, v in I.TEAMS.items()}
    days = sorted(Bk.data.unique(), reverse=True)[:3] if len(Bk) else []
    body = ""
    for d in days:
        g = Bk[Bk.data == d]; mk = Mk[Mk.data == d] if len(Mk) else Mk
        cards = "".join(card(x, mk, teams) for _, x in sorted(g.groupby("player_id"), key=lambda kv: -abs(kv[1].e1_min.iloc[-1] - kv[1].v3_min.iloc[-1])))
        body += f"<h2>Rodada de {pd.Timestamp(d).strftime('%d/%m')}{' · encerrada' if g.fechado.all() else ' · antes dos resultados'}</h2><div class='grid'>{cards}</div>"
    r = cnt["regua"]
    html = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BDH · Painel experimental de promovidos</title><link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;700&display=swap" rel="stylesheet"><style>{CSS}</style></head><body><div class="wrap">
<div class="mu">BDH · painel experimental · separado da operação · atualizado em {pd.Timestamp(cnt['gerado_utc']).tz_convert('America/Sao_Paulo').strftime('%d/%m %Hh%M')} (Brasília)</div>
<h1>Promovidos a titular: casos identificados antes do jogo</h1>
<div class="warn"><b>Experimental.</b> Nenhum cartão é aposta nem seleção validada. O E1 não está no motor. Os resultados agregados só serão lidos com 300 promovidos, 210 com linha válida e 30 rodadas.</div>
<div class="kpis"><div class="kpi"><b>{r['promovidos_que_jogaram']} / 300</b><span>promovidos identificados no T-15 que jogaram</span></div>
<div class="kpi"><b>{r['promovidos_com_linha_valida']} / 210</b><span>com linha coletada depois da escalação confirmada</span></div>
<div class="kpi"><b>{r['rodadas']} / 30</b><span>rodadas gravadas</span></div>
<div class="kpi"><b>{cnt['erros_de_confirmacao']}</b><span>erros de confirmação · {cnt['ausencias']} ausências · {cnt['sem_linha']} sem linha</span></div></div>
{body or "<p>Nenhuma rodada com escalação e base gravadas ainda.</p>"}
<p class="mu">Cada cartão mostra o último horário gravado antes do jogo. Contorno = escalação confirmada. V7.1 e E1 saem do modelo congelado da sombra; a faixa de 10% a 90% é a do V7.1 registrado pela operação. Horários em Brasília.</p>
</div></body></html>"""
    (out / "painel.html").write_text(html, encoding="utf-8")


def counts(Bk, Mk):
    c = dict(gerado_utc=pd.Timestamp.now(tz="UTC").isoformat(), rodadas_no_livro=int(Bk.data.nunique()) if len(Bk) else 0)
    main = Bk[(Bk.horario == MAIN)] if len(Bk) else Bk
    prom = main[main.grupo_identificado == "promovido"] if len(main) else main
    played = prom[prom.get("real_min", pd.Series(dtype=float)).fillna(0) > 0] if len(prom) and "real_min" in prom else prom.iloc[0:0]
    valid = set()
    if len(Mk) and "temporal_valido" in Mk:
        v = Mk[(Mk.horario == MAIN) & (Mk.grupo_identificado == "promovido") & (Mk.temporal_valido == True)]  # noqa: E712
        valid = set(zip(v.data, v.player_id))
    c["regua"] = dict(promovidos_identificados=int(len(prom)), promovidos_que_jogaram=int(len(played)),
                      promovidos_com_linha_valida=int(sum((a, b) in valid for a, b in zip(played.data, played.player_id))) if len(played) else 0,
                      rodadas=int(main.data.nunique()) if len(main) else 0, rebaixados_identificados=int((main.grupo_identificado == "rebaixado").sum()) if len(main) else 0)
    c["por_horario"] = {h: {g: int(((Bk.horario == h) & (Bk.grupo_identificado == g)).sum()) for g in ("promovido", "rebaixado", "inativo")} for h in ORDER} if len(Bk) else {}
    c["erros_de_confirmacao"] = int(main.erro_de_confirmacao.sum()) if len(main) and "erro_de_confirmacao" in main else 0
    c["ausencias"] = int((prom.fechado & ~(prom.real_min.fillna(0) > 0)).sum()) if len(prom) and "real_min" in prom else 0
    c["sem_linha"] = int(len(prom) - sum((a, b) in set(zip(Mk[Mk.metric.notna()].data, Mk[Mk.metric.notna()].player_id)) for a, b in zip(prom.data, prom.player_id))) if len(prom) and len(Mk) else int(len(prom))
    if len(Mk) and "temporal_valido" in Mk:
        c["mercados"] = dict(total=int(Mk.metric.notna().sum()), validos=int((Mk.temporal_valido == True).sum()),  # noqa: E712
                             invalidos_por_motivo=Mk[Mk.temporal_valido != True].motivo.value_counts().to_dict())  # noqa: E712
    if len(Bk) and "dif_recalculo_min" in Bk:
        c["recalculo_x_sombra_max_dif_min"] = float(Bk.dif_recalculo_min.max()) if Bk.dif_recalculo_min.notna().any() else None
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True); ap.add_argument("--players", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--since", default="2026-12-06")
    ap.add_argument("--teams"); ap.add_argument("--starters"); ap.add_argument("--recent"); ap.add_argument("--injury")
    ap.add_argument("--no-dist", action="store_true")
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    dist = None
    if not z.no_dist:
        try:
            dist = frozen_dist(z)
        except Exception as ex:   # noqa: BLE001 — sem distribuição, o livro sai sem as probabilidades do modelo
            print("AVISO: distribuições não ajustadas:", repr(ex)[:300], flush=True)
    box = pd.read_parquet(z.players)
    box["team_id"], box["player_id"] = box.team_id.astype("int64"), box.player_id.astype("int64")
    books, mks = [], []
    for dd in sorted(Path(z.records).joinpath("reports").glob("20*")):
        if dd.name < z.since:
            continue
        Bk, Mk = build_day(dd, z.records, box, dist)
        if Bk is not None and len(Bk):
            books.append(Bk); mks.append(Mk)
    Bk = pd.concat(books, ignore_index=True) if books else pd.DataFrame()
    Mk = pd.concat(mks, ignore_index=True) if mks else pd.DataFrame()
    cnt = counts(Bk, Mk)
    Bk.drop(columns=["key", "o"], errors="ignore").to_csv(out / "livro_promovidos.csv", index=False, float_format="%.4f")
    Mk.to_csv(out / "livro_mercado.csv", index=False, float_format="%.4f")
    json.dump(cnt, open(out / "contagem.json", "w"), indent=1, ensure_ascii=False, default=str)
    panel(Bk, Mk, cnt, out)
    print(json.dumps(cnt, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
