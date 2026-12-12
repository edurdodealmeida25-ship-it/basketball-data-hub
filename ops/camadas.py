"""BDH — camadas do site FDH por dia: radar (D+2), prévia (D+1) e decisão (D0). Pedido do Eduardo de 12/12.

Cada dia mostra só o que pode mostrar com honestidade:
  radar  D+2: jogos, projeções de minutos e estatísticas (V3 e V7.1 congelados), desfalques conhecidos e candidatas pela leitura
              esportiva (força moderada ou forte). Sem odds: odd e odd_min vêm da linha de referência do motor; a odd da casa fica null.
  prévia D+1: o mesmo, com o boletim da data quando já existe e a linha da casa onde já existir (no máximo 1 consulta por dia,
              dentro do orçamento da SportsGameOdds). Sem linha, a odd da casa fica null e a candidata continua pela leitura.
  decisão D0: a edição de hoje, sem mudança (só ganha meta.camada = "decisao").

Radar e prévia NÃO têm seleção oficial, banca, stakes nem múltipla. Candidatas levam origem "radar" ou "previa".
Registro próprio (BDH_<data>_<CAMADA>_REGISTRO_<stamp>.json + projeções em camadas/<data>/<stamp>_<camada>/) e auditoria própria:
a tese do D+2 e do D+1 se manteve no D0, e acertou?

O motor congelado (ENGINE_SHA) é usado como está: scripts/project_v7.py --date <data do jogo> e ops/v71_probs.py. Este arquivo só
monta calendário, boletim conhecido, página e registro. Limiares em ops/camadas.json.

Uso (na raiz do checkout do motor, como os demais passos do workflow):
  python ops_src/ops/camadas.py calendario --date D --out fixtures.csv --meta fx.json
  python ops_src/ops/camadas.py boletim --reports data/injury_reports --date D --fixtures fixtures.csv --out status_pre_jogo.csv
  python ops_src/ops/camadas.py linhas --date D --fixtures fixtures.csv --out-dir records/reports/D --ledger records/ops/odds_usage.csv
  python ops_src/ops/camadas.py gerar --camada radar|previa --date D --rec-dir <projeção> --dist dist.csv --players P --teams T \
         --out-dir records/reports/D --records records
  python ops_src/ops/camadas.py auditar --records records --day D --players P --teams T
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE / "intel"))
CFG = json.loads((HERE / "camadas.json").read_text(encoding="utf-8"))
SP = ZoneInfo("America/Sao_Paulo")
ET = ZoneInfo("America/New_York")
ROT = dict(radar="Radar", previa="Prévia", decisao="Decisão")
DN = dict(radar="D+2", previa="D+1")
STL = {"out": "fora", "doubtful": "duvidoso", "questionable": "questionável", "probable": "provável"}
AVISO = "Não é seleção oficial: sem banca, sem stakes e sem múltipla. Candidatas para planejamento, com registro e auditoria próprios."


def n1(x, d=1):
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",")


def br(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def stamp(now):
    return now.strftime("%Y%m%dT%H%M%SZ")


# ------------------------------------------------------------------ 1. calendário da data (ESPN, sem fabricar IDs)
def calendario(date, now=None, payload=None):
    """Jogos de temporada regular da data (Nova York) ainda não iniciados. Mesma regra do scripts/fixtures_espn.py congelado,
    com a data como parâmetro (o script congelado só busca hoje)."""
    now = now or datetime.now(timezone.utc)
    IDS = _fixture_ids()
    if payload is None:
        import requests
        r = requests.get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
                         params={"dates": date.replace("-", ""), "limit": 100}, timeout=45)
        r.raise_for_status()
        payload = r.json()
    day = pd.Timestamp(date).date()
    fx = []
    for g in payload.get("events", []):
        c = g["competitions"][0]
        dt = pd.to_datetime(c["date"], utc=True)
        if int(g.get("season", {}).get("type", 0)) != 2 or dt.tz_convert(ET).date() != day:
            continue
        if dt <= now or c["status"]["type"]["state"] != "pre":
            continue
        pair = {x["homeAway"]: IDS[x["team"]["abbreviation"]] for x in c["competitors"]}
        fx.append(dict(game_id="espn:" + str(g["id"]), home_team_id=pair["home"], away_team_id=pair["away"], start_utc=dt.isoformat(), fixture_source="ESPN"))
    return pd.DataFrame(fx, columns=["game_id", "home_team_id", "away_team_id", "start_utc", "fixture_source"])


def _fixture_ids():
    """IDs das equipes do script congelado (scripts/fixtures_espn.py), sem copiar a tabela."""
    import ast
    src = Path("scripts/fixtures_espn.py")
    if src.exists():
        for node in ast.parse(src.read_text()).body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "IDS":
                return {k.arg: ast.literal_eval(k.value) for k in node.value.keywords}
    import report_game as rg   # reserva: siglas oficiais + apelidos da ESPN
    ids = {v: k for k, v in rg.ABBR.items()}
    for a, b in dict(GS="GSW", NO="NOP", NY="NYK", SA="SAS", UTAH="UTA", WSH="WAS").items():
        ids[a] = ids[b]
    return ids


# ------------------------------------------------------------------ 2. boletim conhecido
def gravados(records, date, dias=10):
    """Status pré-jogo já gravados pela operação (prospective/<d>/<stamp>/status_pre_jogo.csv, d < date): a rodada só baixa o boletim
    mais recente, então os times que não jogaram ontem só aparecem aqui (problema visto na prévia de 13/12)."""
    rows = []
    base = Path(records) / "prospective"
    ds = sorted(p.name for p in base.glob("20*") if p.name < date)[-dias:] if base.exists() else []
    for d in ds:
        for f in sorted((base / d).glob("*/status_pre_jogo.csv")):
            try:
                q = pd.read_csv(f, dtype={"player_id": "Int64", "team_id": "Int64"})
            except Exception:   # noqa: BLE001
                continue
            if q.empty:
                continue
            q["report_utc"] = pd.to_datetime(q.observed_at, utc=True, errors="coerce")
            q["gd"] = pd.Timestamp(d)
            rows.append(q)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def boletim(reports_dir, date, fx, now=None, records=None):
    """Status pré-jogo para uma data futura. Com boletim oficial da própria data: o último antes do início (todas as categorias).
    Sem ele: FORA no último boletim publicado para o time (desfalque conhecido), entre os baixados nesta execução e os status já
    gravados nos registros. Devolve (status_csv, resumo)."""
    now = pd.Timestamp(now or datetime.now(timezone.utc))
    files = sorted(glob.glob(f"{reports_dir}/**/injury_report_*.csv", recursive=True))
    cols = ["player_id", "team_id", "status", "observed_at", "source", "matchup", "player", "origem", "jogo_boletim", "reason"]
    G = gravados(records, date) if records else pd.DataFrame()
    if (not files and G.empty) or fx.empty:
        return pd.DataFrame(columns=cols), dict(boletins=len(files), times_com_boletim_da_data=[], linhas=0)
    parts = []
    if files:
        d = pd.concat([pd.read_csv(f, dtype={"player_id": "Int64", "team_id": "Int64"}) for f in files], ignore_index=True)
        d["report_utc"] = pd.to_datetime(d.report_time_et).dt.tz_localize(ET).dt.tz_convert("UTC")
        d["gd"] = pd.to_datetime(d.game_date, format="%m/%d/%Y", errors="coerce")
        parts.append(d)
    if not G.empty:
        parts.append(G[[c for c in G.columns if c in ("player_id", "team_id", "status", "source", "matchup", "player", "report_utc", "gd", "reason")]])
    d = pd.concat(parts, ignore_index=True)
    d = d[d.report_utc.notna() & (d.report_utc <= now)]
    fx = fx.copy()
    fx["start_utc"] = pd.to_datetime(fx.start_utc, utc=True)
    tip = {}
    for g in fx.itertuples():
        tip[int(g.home_team_id)] = g.start_utc
        tip[int(g.away_team_id)] = g.start_utc
    out, com_data = [], []
    for tid, t0 in tip.items():
        q = d[(d.team_id == tid) & (d.report_utc < t0)]
        hoje = q[q.gd == pd.Timestamp(date)]
        hoje = hoje[hoje.report_utc == hoje.report_utc.max()] if len(hoje) else hoje
        if len(hoje) and (hoje.player_id.notna() & (hoje.status != "NOT_YET_SUBMITTED")).any():   # só vale se o time já enviou
            cur = hoje[hoje.report_utc == hoje.report_utc.max()]
            origem = "boletim da data"
            com_data.append(tid)
        else:
            prev = q[q.gd < pd.Timestamp(date)]
            if prev.empty:
                continue
            last = prev[prev.report_utc == prev.report_utc.max()]
            last = last[last.gd == last.gd.max()]
            cur = last[last.status.astype(str).str.lower() == "out"]
            origem = "último boletim (desfalque conhecido)"
        cur = cur[cur.player_id.notna() & (cur.status != "NOT_YET_SUBMITTED")]
        for r in cur.itertuples():
            out.append(dict(player_id=int(r.player_id), team_id=int(tid), status=str(r.status).lower(),
                            observed_at=r.report_utc.strftime("%Y-%m-%dT%H:%M:%S+00:00"), source=r.source, matchup=r.matchup, player=r.player,
                            origem=origem, jogo_boletim=r.gd.date().isoformat() if pd.notna(r.gd) else "", reason=getattr(r, "reason", None)))
    S = pd.DataFrame(out, columns=cols).drop_duplicates(["player_id", "team_id"])
    return S, dict(boletins=len(files), status_gravados=int(len(G)), times_com_boletim_da_data=sorted(com_data), linhas=int(len(S)),
                   por_status=S.status.value_counts().to_dict(), por_origem=S.origem.value_counts().to_dict())


# ------------------------------------------------------------------ 3. linhas da prévia (no máximo 1 consulta por dia)
def linhas(date, fx, out_dir, ledger, now=None, key=None, raw_json=None):
    import odds_compare as OC
    now = now or datetime.now(timezone.utc)
    B = CFG["previa_odds"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    feitas = [f for f in out_dir.glob(f"BDH_{date}_PREVIA_LINHAS_*.json")
              if (m := re.search(r"_(\d{8})T", f.name)) and m.group(1) == now.strftime("%Y%m%d")]
    if len(feitas) >= B["consultas_max_por_dia"]:
        return sorted(feitas)[-1], "consulta de hoje já feita"
    fx = fx.copy()
    fx["start"] = pd.to_datetime(fx.start_utc, utc=True)
    if fx.empty:
        return None, "sem jogos"
    f = out_dir / f"BDH_{date}_PREVIA_LINHAS_{stamp(now)}.json"
    if raw_json:
        body = json.loads(Path(raw_json).read_text())
        f.write_text(json.dumps(dict(body, fetched_at_utc=body.get("fetched_at_utc", now.isoformat())), ensure_ascii=False), encoding="utf-8")
        return f, "teste"
    if not key:
        return None, "segredo SPORTSGAMEODDS_API_KEY ausente"
    n = len(fx)
    day, month = OC.budget(Path(ledger), pd.Timestamp(now))
    if day + n > OC.DAY_CAP or month + n > OC.MONTH_CAP - B["reserva_mensal_objetos"]:
        return None, f"orçamento: hoje {day}/{OC.DAY_CAP}, 30 dias {month}/{OC.MONTH_CAP} (reserva {B['reserva_mensal_objetos']})"
    code, params, body = OC.fetch_events(key, (fx.start.min() - pd.Timedelta(minutes=5)).isoformat(), (fx.start.max() + pd.Timedelta(minutes=5)).isoformat(), n + 2)
    ok = code == 200 and body.get("success", True)
    events = (body.get("data") or []) if ok else None
    OC.log_usage(Path(ledger), dict(fetched_at_utc=now.isoformat(), run_id=os.environ.get("GITHUB_RUN_ID", "local"), mode="PREVIA", http=code, requests=1,
                                    objects=max(1, len(events or [])), games_requested=n))
    if events is None:
        return None, f"falha ao buscar linhas (HTTP {code})"
    f.write_text(json.dumps(dict(source="SportsGameOdds /v2/events", fetched_at_utc=now.isoformat(), http=code, params=params,
                                 note="prévia D+1 (site FDH); só informação, nunca usada pelo motor", **body), ensure_ascii=False), encoding="utf-8")
    return f, "coletada"


# ------------------------------------------------------------------ 4. página
def team_table(p):
    """Uma linha por equipe-jogo com o placar (soma dos jogadores) e o do adversário."""
    t = p.groupby(["game_id", "game_date", "team_id", "opp_team_id", "season_label"], as_index=False).pts.sum()
    o = t[["game_id", "team_id", "pts"]].rename(columns={"team_id": "opp_team_id", "pts": "opp_pts"})
    return t.merge(o, on=["game_id", "opp_team_id"]).sort_values(["game_date", "game_id"])


def snapshot(tt, tid, abbr, season):
    import matchup_decision as MD
    cur = tt[tt.season_label == season]
    rec = {t: (int((v.pts > v.opp_pts).sum()), int((v.pts < v.opp_pts).sum())) for t, v in cur.groupby("team_id")}
    w, l_ = rec.get(tid, (0, 0))
    ab = abbr.get(tid, "?")
    east = ab in MD.EAST
    same = [t for t in rec if (abbr.get(t) in MD.EAST) == east]
    pct = {t: rec[t][0] / max(1, sum(rec[t])) for t in same}
    pos = 1 + sum(1 for t in same if pct[t] > pct.get(tid, 0))
    res = ["V" if r.pts > r.opp_pts else "D" for r in cur[cur.team_id == tid].itertuples()]
    k = 1
    while res and k < len(res) and res[-k - 1] == res[-1]:
        k += 1
    streak = f"{k} {'vitória' if res[-1] == 'V' else 'derrota'}{'s' if k > 1 else ''} seguida{'s' if k > 1 else ''}" if res else ""
    return dict(ab=ab, record=f"{w}–{l_}", rank=f"{pos}º {'Leste' if east else 'Oeste'}", last5="".join(res[-5:]), streak=streak)


def team_h2h(tt, a, h, abbr, n=3):
    q = tt[(tt.team_id == a) & (tt.opp_team_id == h)].sort_values("game_date").tail(n)
    out = []
    for r in q[::-1].itertuples():
        win = abbr[a] if r.pts > r.opp_pts else abbr[h]
        out.append(f"{r.game_date:%d/%m/%y}: {abbr[a]} {int(r.pts)} × {int(r.opp_pts)} {abbr[h]} — venceu {win}")
    return out


def defense_rank(p, season, m, comp):
    """Concessão coletiva da temporada: média por jogo do que os jogadores adversários produziram contra cada time (1º = mais cede)."""
    q = p[(p.season_label == season) & (p.mins > 0)]
    g = q.assign(v=q[comp].sum(axis=1)).groupby(["opp_team_id", "game_id"]).v.sum().groupby(level=0).agg(["mean", "size"])
    g = g[g["size"] >= CFG["defesa"]["min_jogos"]]
    order = g["mean"].sort_values(ascending=False)
    return {int(t): i + 1 for i, t in enumerate(order.index)}, len(order)


def ref_line(vals_season, vals_l10):
    x = (float(np.mean(vals_season)) + float(np.mean(vals_l10))) / 2
    return float(np.floor(x) + 0.5)


def offers_frame(raw):
    if not raw:
        return None, None, None
    import multipla as MU
    import odds_compare as OC
    cons, offs = MU.parse_raw(raw)
    body = json.loads(Path(raw).read_text())
    if len(offs):
        offs = offs.assign(key=offs.name.map(OC.name_key))
    return offs, body.get("data") or [], body.get("fetched_at_utc")


def gerar(camada, date, rec_dir, dist_csv, players, teams, out_dir, records=None, raw=None, now=None, names=None, zones_dir=None, p=None):
    import leitura as LT
    import matchup_decision as MD
    import matchup_detail as DT
    import potential as PT
    import report_game as rg
    now = now or datetime.now(timezone.utc)
    rec = Path(rec_dir)
    fx = pd.read_csv(rec / "fixtures.csv", dtype={"game_id": str})
    proj = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str})
    dist = DT.load_dist(dist_csv)
    if p is None:
        p, _ = PT.load(players, teams)
    if names is None:
        names, _ = rg.load_registry()
    names = dict(names)
    stf = rec / "status_pre_jogo.csv"
    S = pd.read_csv(stf) if stf.exists() else pd.DataFrame(columns=["player_id", "status"])
    status = {int(r.player_id): str(r.status) for r in S.itertuples() if pd.notna(r.player_id)}
    for r in S.itertuples():
        if isinstance(getattr(r, "player", None), str) and "," in r.player:
            s_, f_ = r.player.split(",", 1)
            names.setdefault(int(r.player_id), f"{f_.strip()} {s_.strip()}")
    abbr = rg.ABBR
    offs, events, fetched = offers_frame(raw) if camada == "previa" else (None, None, None)
    zones = None
    if zones_dir:
        try:
            import zonas as ZZ
            zones = ZZ.Zones(zones_dir, p, date, str(p[p.game_date < pd.Timestamp(date)].season_label.max()), names=names)
        except Exception as ex:   # noqa: BLE001
            print("::warning::camadas: zonas indisponíveis", repr(ex))
    ctx = LT.Ctx(p, date, names=names, status=status, zones=zones, offers=offs, abbr=abbr)
    # redistribuição por desfalque (ops/desfalque.py, SÓ AUDITORIA): na prévia, só quem está FORA no boletim da data ("desfalque confirmado").
    # O motor já conhece esses desfalques (status_pre_jogo) → o ajuste é a diferença entre as divisões e soma zero no time.
    conf = {}
    if camada == "previa" and "origem" in S.columns:
        for r in S[(S.status.astype(str).str.lower() == "out") & (S.origem == "boletim da data")].itertuples():
            if pd.notna(r.player_id) and pd.notna(r.team_id):
                conf.setdefault(int(r.team_id), {})[int(r.player_id)] = False
    desf_reg = dict(escolhas=[], jogadores=[], times=[])
    season = ctx.cur
    tt = team_table(ctx.p)
    nm = lambda pid: names.get(pid, str(pid))   # noqa: E731
    fx2 = fx.copy()
    fx2["start_utc"] = pd.to_datetime(fx2.start_utc, utc=True)
    search = MD.search_data(proj, dist, nm, abbr, fx2)
    C = CFG["candidatas"]
    order = ["fraca", "moderada", "forte"]
    franks = {m: defense_rank(ctx.p, season, m, LT.COMP[m]) for m in C["metricas"]}
    gen = now.astimezone(SP)
    kind = f"{ROT[camada]} {DN[camada]} · gerado {gen:%Hh%M} de {gen:%d/%m}"
    games, reg, desf = [], [], []
    mpg = ctx.mpg
    for g in fx2.sort_values(["start_utc", "game_id"]).itertuples():
        a, h = int(g.away_team_id), int(g.home_team_id)
        A, H = abbr[a], abbr[h]
        gname = f"{A} @ {H}"
        teams_ = []
        for tid, venue in ((a, "fora"), (h, "casa")):
            teams_.append(dict(snapshot(tt, tid, abbr, season), color=_color(abbr[tid]), venue=venue))
        absences = {}
        for tid in (a, h):
            rows = S[S.team_id == tid] if len(S) else S
            parts = []
            for r in rows.itertuples():
                v = float(mpg.get((tid, int(r.player_id)), 0.0)) if (tid, int(r.player_id)) in mpg.index else 0.0
                if r.status in ("out", "doubtful", "questionable") and v >= CFG["desfalques"]["mpg_min_mostrar"]:
                    pts_ = ctx.pc[(ctx.pc.player_id == int(r.player_id)) & (ctx.pc.team_id == tid)].pts.mean()
                    nmx = names.get(int(r.player_id), str(r.player))
                    parts.append(f"{STL.get(r.status, r.status)}: {nmx} ({n1(v)} min, {n1(pts_)} pts)")
                    desf.append(dict(jogo=gname, jogador=nmx, time=abbr[tid], status=r.status, min_temporada=round(v, 1),
                                     origem=r.origem, boletim_utc=r.observed_at, jogo_do_boletim=r.jogo_boletim, motivo=r.reason if isinstance(r.reason, str) else None))
            if parts:
                src = rows.origem.iloc[0] if len(rows) else ""
                absences[abbr[tid]] = "; ".join(parts) + f" — {src}."
        godds = ""
        if events:
            ev = MD._match_event(events, A, H, g.start_utc)
            if ev:
                html = MD.game_odds_html(ev, A, H, fetched) or ""
                godds = re.sub(r"<[^>]+>", "", html)
        ctx_txt = [f"{ROT[camada]} {DN[camada]}: projeções do motor congelado com a base até a véspera de hoje; "
                   + ("linhas das casas onde já existem (consulta única do dia)." if camada == "previa" else "sem odds (nenhuma consulta)."),
                   "Descanso e sequência de jogos são calculados sem os jogos que acontecem antes desta data; o D0 confirma."]
        G = dict(id=f"{A.lower()}-{H.lower()}", away=A, home=H, tip=g.start_utc.tz_convert(SP).strftime("%Hh%M"),
                 head=dict(teams=teams_, godds=godds, h2h=team_h2h(tt, a, h, abbr), absences=absences, ctx=ctx_txt),
                 picks=[], ed=kind, started=False)
        rt = LT.roteiro(G)
        cands = []
        for s in (x for x in search if x["g"] == gname):
            tid, oid = ctx.ab2id.get(s["t"]), ctx.ab2id.get(s["o"])
            pid = ctx.pid(s["n"], s["t"])
            if not pid or status.get(pid) in ("out", "doubtful"):
                continue
            hist = ctx.pc[ctx.pc.player_id == pid].sort_values("game_date")
            if len(hist) < CFG["linha_referencia"]["min_jogos_temporada"]:
                continue
            rec10 = ctx.p[(ctx.p.player_id == pid) & (ctx.p.mins > 0)].sort_values("game_date").tail(10)
            if len(rec10) < 8:
                continue
            for m in C["metricas"]:
                mv = (s.get("m") or {}).get(m)
                if not mv or mv.get("v3") is None:
                    continue
                comp = LT.COMP[m]
                v3 = float(mv["v3"])
                vals = rec10[comp].sum(axis=1).tolist()
                odd_casa, casa, coleta, fonte = None, None, None, "referencia_motor"
                L = None
                if offs is not None and len(offs):
                    import odds_compare as OC
                    o = offs[(offs.key == OC.name_key(s["n"])) & (offs.metric == m)]
                    if len(o):
                        L = float(o.groupby("line").book.nunique().sort_values().index[-1])
                        fonte = "casa"
                if L is None:
                    L = ref_line(hist[comp].sum(axis=1), vals)
                side = "Over" if v3 > L else "Under"
                folga = abs(v3 - L) / max(L, 0.5)
                if folga < C["folga_min"]:
                    continue
                hit = [(v > L) if side == "Over" else (v < L) for v in vals]
                if sum(hit) < C["l10_min"]:
                    continue
                po = LT.interp_over(mv.get("lad"), L)
                ch = None if po is None else (po if side == "Over" else 1 - po)
                if not ch or ch < C["chance_min"] or 1 / ch < C["odd_motor_min"]:   # odd ≥ 1,30 como a regra A1 (corta linhas que a casa não oferece, ex.: Under 0,5 de quem não arremessa)
                    continue
                if fonte == "casa":
                    ob = o[(o.line == L) & (o.side == side)]
                    if len(ob):
                        best = ob.sort_values("odd").iloc[-1]
                        odd_casa, casa, coleta = round(float(best.odd), 2), str(best.book), str(best.fetched)
                opp = [abbr.get(int(x), "") for x in rec10.opp_team_id]
                hh = ctx.p[(ctx.p.player_id == pid) & (ctx.p.opp_team_id == oid) & (ctx.p.mins > 0)].sort_values("game_date").tail(3)
                h2h = [[float(v), f"{d:%m/%y}", bool((v > L) if side == "Over" else (v < L))] for v, d in zip(hh[comp].sum(axis=1), hh.game_date)][::-1]
                rk, nr = franks[m]
                rank = []
                if oid in rk:
                    r_ = rk[oid]
                    rank = [[CFG["defesa"]["rotulo"], f"{r_}º que mais cede" if r_ <= nr / 2 else f"{nr + 1 - r_}º que menos cede"]]
                odd_motor = round(1 / ch, 2)
                odd_min = float(np.ceil(100 / ch) / 100)
                lin_txt = (f"linha principal das casas {n1(L)}" if fonte == "casa" else f"linha de referência do motor {n1(L)} (proxy da linha da casa)")
                pk = dict(n=s["n"], t=s["t"], o=s["o"], side=side, line=L, m=m, v3=v3, med=mv.get("med"), mn=s.get("mn"), prob=round(100 * ch),
                          l10=[[v, a_, bool(h_)] for v, a_, h_ in zip(vals[::-1], opp[::-1], hit[::-1])], h2h=h2h, rank=rank, sim=None, ln=[],
                          chips=[], why=[f"{lin_txt[0].upper() + lin_txt[1:]} contra projeção {n1(v3)} do motor ({100 * folga:.0f}% de folga) e {sum(hit)} de 10 na direção."])
                red = LT.redistribuicao(ctx, pk, tid, pid, mv.get("lad")) if tid and pid else None
                le = LT.leitura(ctx, pk, G, pid, tid, oid, red, rt)
                if order.index(le["forca"]) < order.index(C["forca_min"]):
                    continue
                pk.update(leitura=le, origem=camada, camada=camada, linha_fonte=fonte, odd_casa=odd_casa, casa=casa, coleta_utc=coleta,
                          odd_motor=odd_motor, odd_min=odd_min, odd=n1(odd_casa if odd_casa else odd_motor, 2),
                          txt=f"{'Mais' if side == 'Over' else 'Menos'} de {n1(L)} {LT.MLBL.get(m, m)}",
                          chips=[f"{ROT[camada]} {DN[camada]} · não é seleção oficial", f"Leitura {le['forca']}",
                                 "Odd da casa" + (f" ({casa})" if casa else "") if odd_casa else "Sem odd da casa: odd do motor"])
                if red:
                    pk["redist"] = red
                    if red.get("texto"):
                        pk["why"].append(red["texto"])
                cands.append(pk)
        cands.sort(key=lambda x: (-x["leitura"]["pontos"], -(x.get("prob") or 0)))
        G["picks"] = cands[:C["max_por_jogo"]]
        ab_conf = {t: conf[t] for t in (ctx.ab2id.get(A), ctx.ab2id.get(H)) if t in conf}
        if ab_conf:
            try:
                import desfalque as DF
                lads_ = {(x["n"], m): v.get("lad") for x in search if x["g"] == gname for m, v in (x.get("m") or {}).items()}
                rg_ = DF.ajustar(dict(games=[G], search=search), ctx, {G["id"]: ab_conf}, lads_, "desfalque confirmado")
                for k in desf_reg:
                    desf_reg[k] += rg_[k]
            except Exception as ex:   # noqa: BLE001
                print("::warning::camadas: redistribuição por desfalque", repr(ex))
        for pk in G["picks"]:
            le = pk["leitura"]
            reg.append(dict(jogo=G["id"], sigla=f"{A}@{H}", inicio_utc=g.start_utc.isoformat(), jogador=pk["n"], pid=ctx.pid(pk["n"], pk["t"]),
                            time=pk["t"], adv=pk["o"], mk=pk["m"], lado=pk["side"], linha=pk["line"], linha_fonte=pk["linha_fonte"],
                            odd_casa=pk["odd_casa"], casa=pk["casa"], odd_motor=pk["odd_motor"], odd_min=pk["odd_min"], chance=pk["prob"],
                            v3=pk["v3"], med=pk["med"], minutos=pk["mn"], forca=le["forca"], pontos=le["pontos"], tese=le["tese"],
                            fatores=le["fatores"], contra=le["contra"], redist=pk.get("redist"), ajuste_desfalque=pk.get("ajuste_desfalque")))
        games.append(G)
    st = stamp(now)
    page = f"BDH_{date}_{camada.upper()}_ENXUTO_{st}.html"
    D = dict(games=games, search=search, file=page, changes=[],
             meta=dict(date=br(date), gen=gen.strftime("%Hh%M"), kind=kind, camada=camada, data_jogo=date, aviso=AVISO,
                       camadas=dict(versao=CFG["versao"], gerada_utc=now.isoformat(timespec="seconds"), base_ate=str(ctx.p.game_date.max().date()),
                                    linhas=("consulta única do dia: " + Path(raw).name) if raw else "nenhuma",
                                    nota="Candidatas pela leitura esportiva (moderada ou forte). Sem seleção oficial, banca, stakes ou múltipla.")),
             desfalques=desf)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    import ui.lean as LN
    (out_dir / page).write_text(LN.render(D), encoding="utf-8")
    regf = out_dir / f"BDH_{date}_{camada.upper()}_REGISTRO_{st}.json"
    regf.write_text(json.dumps(dict(versao=CFG["versao"], camada=camada, data_jogo=date, gerada_utc=now.isoformat(timespec="seconds"), pagina=page,
                                    base_ate=D["meta"]["camadas"]["base_ate"], linhas=Path(raw).name if raw else None,
                                    jogos=len(games), desfalques=desf, itens=reg), ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if camada == "previa":
        import desfalque as DF
        (out_dir / f"BDH_{date}_PREVIA_DESFALQUE_{st}.json").write_text(json.dumps(dict(DF.meta(), camada="previa", data_jogo=date, pagina=page,
                                                                                         gerada_utc=now.isoformat(timespec="seconds"), **desf_reg),
                                                                                    ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if records:
        R = Path(records) / "camadas" / date / f"{st}_{camada}"
        if not R.exists():
            R.mkdir(parents=True)
            for f in ("shadow_projections.csv", "fixtures.csv", "status_pre_jogo.csv", "manifest.json", "ENGINE_SHA"):
                if (rec / f).exists():
                    shutil.copy2(rec / f, R / f)
    return out_dir / page, regf, D


def _color(ab):
    import matchup_report as MR
    return MR.COLOR.get(ab, "#475569")


# ------------------------------------------------------------------ 5. auditoria: a tese do D+2/D+1 se manteve no D0, e acertou?
def _hit(v, side, line):
    if v is None or v == line:
        return None
    return bool(v > line) if side == "Over" else bool(v < line)


def _stamp(f):
    m = re.search(r"(\d{8}T\d{6}Z)", str(f))
    return m.group(1) if m else ""


def decisao_itens(day_dir, day):
    """Última leitura pré-jogo de cada aposta/candidata da edição de decisão (registros *_LEITURA_*.json do D0)."""
    items = {}
    for f in sorted(glob.glob(str(Path(day_dir) / f"BDH_{day}_*_LEITURA_*.json")), key=_stamp):
        for x in json.loads(Path(f).read_text(encoding="utf-8")).get("itens", []):
            items[(x["jogador"], x["mk"], x["lado"])] = x
    return items


def decisao_v3(records, day):
    """V3 do último registro pré-jogo do D0 por jogador (prospective/<d>/<stamp>/shadow_projections.csv)."""
    out = {}
    for f in sorted(glob.glob(str(Path(records) / "prospective" / day / "*" / "shadow_projections.csv"))):
        q = pd.read_csv(f)
        if "record_type" in q.columns:
            q = q[q.record_type.astype(str).str.startswith("prospective_")]
        for r in q.itertuples():
            out[int(r.player_id)] = {m: float(getattr(r, "v3_" + m)) for m in ("pts", "reb", "ast", "fg3m") if hasattr(r, "v3_" + m)}
    return out


def decisao_linhas(day_dir):
    """Linha principal das casas no D0 (última coleta antes do início), por jogador e métrica."""
    try:
        import multipla as MU
        c = MU.closing(day_dir)
    except Exception:   # noqa: BLE001
        return {}
    if c is None or not len(c):
        return {}
    return {(r.key, r.metric): float(r.line) for r in c.itertuples() if np.isfinite(r.line)}


def auditar(records, day, p, ledger=None):
    import leitura as LT
    import odds_compare as OC
    day_dir = Path(records) / "reports" / day
    regs = sorted(day_dir.glob(f"BDH_{day}_*_REGISTRO_*.json"), key=_stamp)
    regs = [f for f in regs if re.search(rf"BDH_{day}_(RADAR|PREVIA)_REGISTRO_", f.name)]
    if not regs:
        return None
    last = {}
    for f in regs:   # uma edição por camada: a última gerada (radar e prévia saem uma vez por dia)
        R = json.loads(f.read_text(encoding="utf-8"))
        last[R["camada"]] = (f, R)
    dec = decisao_itens(day_dir, day)
    v3d = decisao_v3(records, day)
    lnd = decisao_linhas(day_dir)
    q = p[(p.game_date == pd.Timestamp(day)) & (p.mins > 0)]
    real = {int(r.player_id): r for r in q.itertuples()}
    rows = []
    for cam, (f, R) in last.items():
        for x in R.get("itens", []):
            pid = x.get("pid")
            v = None if pid is None or int(pid) not in real else float(sum(getattr(real[int(pid)], c) for c in LT.COMP[x["mk"]]))
            d0 = dec.get((x["jogador"], x["mk"], x["lado"]))
            v3 = (v3d.get(int(pid)) or {}).get(x["mk"]) if pid is not None else None
            L = float(x["linha"])
            proj_manteve = None if v3 is None else bool((v3 > L) if x["lado"] == "Over" else (v3 < L))
            Ld = lnd.get((OC.name_key(x["jogador"]), x["mk"]))
            rows.append(dict(target_date=day, camada=cam, registro=f.name, jogo=x["jogo"], jogador=x["jogador"], mk=x["mk"], lado=x["lado"],
                             linha=L, linha_fonte=x.get("linha_fonte"), odd_casa=x.get("odd_casa"), chance=(x.get("chance") or 0) / 100,
                             forca=x["forca"], pontos=x["pontos"], na_decisao=d0 is not None, forca_d0=(d0 or {}).get("forca"),
                             origem_d0=(d0 or {}).get("origem"), linha_d0=(d0 or {}).get("linha"), v3_d0=v3, projecao_manteve=proj_manteve,
                             linha_casa_d0=Ld, dif_linha=None if Ld is None else round(Ld - L, 2),
                             jogou=v is not None, real=v, bateu=_hit(v, x["lado"], L),
                             bateu_linha_casa_d0=None if Ld is None else _hit(v, x["lado"], Ld)))
    A = pd.DataFrame(rows)
    if ledger:
        lf = Path(ledger)
        old = pd.read_csv(lf) if lf.exists() else pd.DataFrame()
        if len(A) and A["real"].notna().any() and not (len(old) and "real" in old and old[old.target_date.astype(str) == day]["real"].notna().any()):   # só com resultados na base
            lf.parent.mkdir(parents=True, exist_ok=True)
            A.to_csv(lf, mode="a", header=not lf.exists(), index=False)
    return resumo(A)


def resumo(A):
    if A is None or not len(A):
        return dict(candidatas=0)
    A = A.copy()
    grp = lambda d, k: {str(a): dict(n=int(len(b)), acertos=int(b.bateu.astype(bool).sum()), taxa=round(float(b.bateu.astype(bool).mean()), 3))   # noqa: E731
                        for a, b in d[d.bateu.notna()].groupby(k)}
    out = {}
    for cam, B in A.groupby("camada"):
        res = B[B.bateu.notna()]
        out[str(cam)] = dict(
            candidatas=int(len(B)), resolvidas=int(len(res)), acertos=int(res.bateu.astype(bool).sum()),
            chance_media=round(float(res.chance.mean()), 3) if len(res) else None,
            manteve_na_decisao=dict(n=int(B.na_decisao.astype(bool).sum()), de=int(len(B))),
            projecao_manteve=dict(n=int(B.projecao_manteve.fillna(False).astype(bool).sum()), de=int(B.projecao_manteve.notna().sum())),
            acerto_se_manteve=grp(B, "na_decisao"), acerto_por_forca=grp(B, "forca"),
            linha_casa_d0=dict(n=int(B.dif_linha.notna().sum()),
                               dif_media=round(float(B.dif_linha.mean()), 2) if B.dif_linha.notna().any() else None,
                               dif_abs_media=round(float(B.dif_linha.abs().mean()), 2) if B.dif_linha.notna().any() else None))
    out["nota"] = "Planejamento antecipado: descritivo até várias rodadas; não valida nem refuta. Candidatas não são seleção oficial."
    return out


# ------------------------------------------------------------------ CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("calendario"); a1.add_argument("--date", required=True); a1.add_argument("--out", required=True); a1.add_argument("--meta")
    a2 = sub.add_parser("boletim"); a2.add_argument("--reports", required=True); a2.add_argument("--date", required=True)
    a2.add_argument("--fixtures", required=True); a2.add_argument("--out", required=True); a2.add_argument("--records")
    a3 = sub.add_parser("linhas"); a3.add_argument("--date", required=True); a3.add_argument("--fixtures", required=True)
    a3.add_argument("--out-dir", required=True); a3.add_argument("--ledger", required=True); a3.add_argument("--raw-json")
    a4 = sub.add_parser("gerar"); a4.add_argument("--camada", choices=["radar", "previa"], required=True); a4.add_argument("--date", required=True)
    a4.add_argument("--rec-dir", required=True); a4.add_argument("--dist", required=True); a4.add_argument("--players", required=True)
    a4.add_argument("--teams", required=True); a4.add_argument("--out-dir", required=True); a4.add_argument("--records")
    a4.add_argument("--raw"); a4.add_argument("--pbp-dir")
    a5 = sub.add_parser("auditar"); a5.add_argument("--records", required=True); a5.add_argument("--day", required=True)
    a5.add_argument("--players", required=True); a5.add_argument("--teams", required=True); a5.add_argument("--ledger"); a5.add_argument("--out")
    a6 = sub.add_parser("auditar-pendente", help="manhã: audita as rodadas de D−3 a D−1 que já têm resultado na base, uma vez cada")
    a6.add_argument("--records", required=True); a6.add_argument("--target", required=True)
    a6.add_argument("--players", required=True); a6.add_argument("--teams", required=True)
    z = ap.parse_args(argv)
    if z.cmd == "auditar-pendente":
        # a base de resultados pode chegar um dia depois: tenta D−1, D−2 e D−3; o ledger só grava a rodada com resultados, uma vez
        for k in (3, 2, 1):
            prev = str((pd.Timestamp(z.target) - pd.Timedelta(days=k)).date())
            if not (Path(z.records) / "reports" / prev).is_dir():
                print(f"CAMADAS (auditoria): sem pasta de {prev}")
                continue
            main(["auditar", "--records", z.records, "--day", prev, "--players", z.players, "--teams", z.teams,
                  "--ledger", str(Path(z.records) / "ops" / "camadas_auditoria.csv"), "--out", str(Path(z.records) / "ops" / prev / "camadas_auditoria.json")])
        return
    if z.cmd == "calendario":
        now = datetime.now(timezone.utc)
        fx = calendario(z.date, now)
        fx.to_csv(z.out, index=False)
        meta = dict(target_date=z.date, games=len(fx), generated_at_utc=now.isoformat(), first_tip_utc=fx.start_utc.min() if len(fx) else None)
        if z.meta:
            Path(z.meta).write_text(json.dumps(meta))
        print("CAMADAS calendário:", json.dumps(meta))
    elif z.cmd == "boletim":
        fx = pd.read_csv(z.fixtures, dtype={"game_id": str})
        S, res = boletim(z.reports, z.date, fx, records=z.records)
        S.to_csv(z.out, index=False)
        print("CAMADAS boletim:", json.dumps(dict(res, date=z.date), ensure_ascii=False, default=str))
    elif z.cmd == "linhas":
        fx = pd.read_csv(z.fixtures, dtype={"game_id": str})
        f, msg = linhas(z.date, fx, z.out_dir, z.ledger, key=os.environ.get("SPORTSGAMEODDS_API_KEY"), raw_json=z.raw_json)
        print(f"CAMADAS linhas: {msg}" + (f" · {Path(f).name}" if f else ""))
        if f:
            print(f"LINHAS {f}")
    elif z.cmd == "gerar":
        page, regf, D = gerar(z.camada, z.date, z.rec_dir, z.dist, z.players, z.teams, z.out_dir, z.records, z.raw, zones_dir=z.pbp_dir)
        from collections import Counter
        cs = [pk for g in D["games"] for pk in g["picks"]]
        print(f"CAMADAS {z.camada}: {page.name} · {len(D['games'])} jogos · {len(cs)} candidatas {dict(Counter(pk['leitura']['forca'] for pk in cs))} · "
              f"{sum(1 for pk in cs if pk['odd_casa'])} com odd da casa · {len(D['desfalques'])} desfalques · registro {regf.name}")
    elif z.cmd == "auditar":
        import leitura as LT
        import potential as PT
        if LT.ja_auditada(z.ledger, z.day):
            print(f"CAMADAS (auditoria): {z.day} já auditada")
            return
        p, _ = PT.load(z.players, z.teams)
        R = auditar(z.records, z.day, p, z.ledger)
        if R is None:
            print(f"CAMADAS (auditoria): sem radar/prévia para {z.day}")
            return
        if z.ledger and Path(z.ledger).exists():
            R["acumulado"] = resumo(pd.read_csv(z.ledger))
        if z.out:
            Path(z.out).parent.mkdir(parents=True, exist_ok=True)
            Path(z.out).write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
        print("CAMADAS (auditoria):", json.dumps(R, ensure_ascii=False))


if __name__ == "__main__":
    main()
