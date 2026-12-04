"""BDH — agente de disponibilidade (desfalques + escalação confirmada). Camada de SINAL e SOMBRA, versão 0.1 de 04/12/2026.

Pedido do Eduardo (04/12): acompanhar desfalques e a escalação confirmada perto do jogo e marcar as seleções e as pernas da
múltipla afetadas. Nada aqui entra no V3 nem no V7.1 (congelados em c75efdd) e nada muda chances, cartões, seleções ou a
múltipla: o agente só MARCA (ok / atenção / rebaixar / retirar), mostra o porquê e grava tudo para a auditoria do dia seguinte.

Fontes (gratuitas e oficiais da NBA, casadas por ID exato, nunca por nome aproximado):
  1. Boletim oficial de lesões (official.nba.com, PDF), que a rotina JÁ baixa em cada execução (data/injury_reports).
     Dá fora / provável desfalque / dúvida / provável e os times que ainda não enviaram o boletim.
  2. Escalações do dia da NBA (o JSON por trás de nba.com/players/todays-lineups):
     stats.nba.com/js/data/leaders/00_daily_lineups_<AAAAMMDD>.json. Para cada jogo e time: o quinteto inicial com
     lineupStatus "Expected" (projetado) ou "Confirmed" (oficial, perto do jogo) e, quando confirmado, os inativos
     (rosterStatus "Inactive"). personId = ID do registro nba_api usado pelo BDH.
  Sem a fonte 2 (rede, bloqueio), o agente segue só com o boletim e diz isso na página.

Níveis (limiares congelados em ops/disponibilidade.json):
  retirar   jogador fora, provável desfalque ou inativo confirmado.
  rebaixar  jogador em dúvida.
  atenção   jogador provável; time sem boletim enviado; jogador com minutos de titular (V3 >= titular_min_v3) fora do quinteto
            (esperado ou confirmado: pode ser só o sexto homem, por isso não rebaixa; a base não guarda quem costuma ser titular);
            colega importante (V3 >= colega_min_v3, jogou o último jogo do time) fora, provável desfalque, em dúvida ou inativo.
  ok        nada disso.
"Novo desde a manhã" = mudou depois do registro das 07h30 (a linha da múltipla foi pega antes da mudança).

Comandos:
  pre        (PRELIMINAR, T60, T30, T15) baixa a escalação, marca as seleções ativas e as pernas da múltipla e grava
             BDH_<d>_<MODO>_ESCALACAO_<stamp>.json (bruto) e BDH_<d>_<MODO>_DISPONIBILIDADE_<stamp>.csv; encaixa o bloco
             "Disponibilidade" no ENXUTO da edição (--page), depois da lista de seleções.
  auditoria  (manhã seguinte; também via routine.py como-foi) usa a última marcação antes do início de cada seleção final
             e de cada perna da múltipla: acerto por nível, quem não jogou e se tinha sido marcado, acerto sem os
             rebaixados/retirados. Registro só por acréscimo em ops/disponibilidade_avaliacao.csv (branch de registros).
"""
import argparse
import glob
import hashlib
import html
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
CFG = json.loads((HERE / "disponibilidade.json").read_text(encoding="utf-8"))
SP = ZoneInfo("America/Sao_Paulo")
MODES = ("PRELIMINAR", "T60", "T30", "T15")
LEDGER = ("ops", "disponibilidade_avaliacao.csv")
NIVEIS = ("retirar", "rebaixar", "atenção", "ok")
COR = {"retirar": "#b42318", "rebaixar": "#c2410c", "atenção": "var(--warn)", "ok": "var(--over)"}
EST_PT = dict(out="fora", doubtful="provável desfalque", questionable="dúvida", probable="provável", inativo="inativo (confirmado)",
              nao_enviado="boletim do time não enviado", sem_aviso="sem aviso")
COLS = ["mode", "target_date", "gerado_utc", "origem", "game_id", "game", "start_utc", "player_id", "player", "team", "team_id", "metric",
        "side", "line", "nivel", "estado", "estado_manha", "quinteto", "v3_min", "colegas", "novo_desde_manha", "motivos",
        "boletim_et", "escalacao_status", "escalacao_coletada_utc", "escalacao_fonte_ok"]
e = lambda x: html.escape(str(x))   # noqa: E731
ABBR = {}
try:
    import report_game as _rg   # só o mapa de siglas (sem rede)
    ABBR = dict(_rg.ABBR)
except Exception:   # noqa: BLE001
    pass


def _now():
    return datetime.now(timezone.utc)


def _t(x):
    try:
        t = pd.Timestamp(x)
        return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    except Exception:   # noqa: BLE001
        return None


def _pid(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ fonte 2: escalações do dia (NBA)
def coletar(target, now=None, cfg=CFG, get=None):
    """Baixa o JSON de escalações da NBA para a data (Nova York). Nunca inventa: em falha, devolve o erro registrado."""
    now = now or _now()
    url = cfg["fonte_escalacao"].format(yyyymmdd=str(target).replace("-", ""))
    meta = dict(fonte="nba.com todays-lineups (stats.nba.com/js/data/leaders)", url=url, coletado_utc=now.isoformat())
    injetado = get is not None
    if get is None:
        import requests
        hdr = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
               "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com", "Accept": "application/json"}
        get = lambda u: requests.get(u, headers=hdr, timeout=cfg["timeout_s"])   # noqa: E731
    err = None
    for i in range(cfg["tentativas"]):
        try:
            r = get(url)
            if r.status_code == 200:
                dados = r.json()
                if isinstance(dados, dict) and "games" in dados:
                    return dict(meta, ok=True, http=200, sha256=hashlib.sha256(r.content).hexdigest(), dados=dados)
                err = "resposta sem 'games'"
            else:
                err = f"HTTP {r.status_code}"
        except Exception as ex:   # noqa: BLE001
            err = repr(ex)[:200]
        if not injetado and i + 1 < cfg["tentativas"]:
            time.sleep(2 * (i + 1))
    return dict(meta, ok=False, erro=err, dados=None)


def times_escalacao(raw):
    """{team_id: {status: Confirmed|Expected, titulares: {pid: pos}, inativos: {pid}, nomes: {pid: nome}, ts, game_status}}"""
    out = {}
    if not raw or not raw.get("ok") or not raw.get("dados"):
        return out
    for g in raw["dados"].get("games", []):
        for side in ("homeTeam", "awayTeam"):
            t = g.get(side) or {}
            tid = _pid(t.get("teamId"))
            if tid is None:
                continue
            ps = t.get("players") or []
            st = {str(p.get("lineupStatus") or "") for p in ps}
            x = dict(status="Confirmed" if "Confirmed" in st else ("Expected" if "Expected" in st else ""), titulares={}, inativos=set(),
                     nomes={}, ts=max((str(p.get("timestamp") or "") for p in ps), default=""), game_status=g.get("gameStatus"),
                     game_id_nba=g.get("gameId"))
            for p in ps:
                pid = _pid(p.get("personId"))
                if pid is None:
                    continue
                x["nomes"][pid] = p.get("playerName") or f"{p.get('firstName', '')} {p.get('lastName', '')}".strip()
                if str(p.get("rosterStatus") or "").lower() == "inactive":
                    x["inativos"].add(pid)
                elif p.get("position"):
                    x["titulares"][pid] = p.get("position")
            out[tid] = x
    return out


# ------------------------------------------------------------------ fonte 1: boletim oficial (já baixado pela rotina)
def boletim(injury_dir, target):
    """Último boletim baixado nesta execução: ({pid: (status, motivo)}, {team_id sem boletim}, horário ET, nomes)."""
    fs = sorted(glob.glob(f"{injury_dir}/**/injury_report_*.csv", recursive=True), key=lambda f: Path(f).name)
    if not fs:
        return {}, set(), None, {}
    b = pd.read_csv(fs[-1], dtype={"player_id": "Int64", "team_id": "Int64"})
    gd = pd.Timestamp(target).strftime("%m/%d/%Y")
    st, ns, nomes = {}, set(), {}
    for r in b.itertuples():
        s = str(r.status)
        if s == "NOT_YET_SUBMITTED":
            if str(getattr(r, "game_date", gd)) == gd and pd.notna(r.team_id):
                ns.add(int(r.team_id))
            continue
        if pd.isna(r.player_id):
            continue
        st[int(r.player_id)] = (s.lower(), str(r.reason) if pd.notna(r.reason) else "")
        if isinstance(r.player, str) and "," in r.player:
            a, c = r.player.split(",", 1)
            nomes[int(r.player_id)] = f"{c.strip()} {a.strip()}"
    return st, ns, str(b.report_time_et.iloc[0]) if len(b) else None, nomes


def status_manha(mor_rec):
    f = Path(mor_rec) / "status_pre_jogo.csv" if mor_rec else None
    if f is None or not f.exists():
        return None
    return {int(r.player_id): str(r.status).lower() for r in pd.read_csv(f).itertuples()}


def ultimo_jogo(players, target):
    """{team_id: {pid que jogou o último jogo do time antes da data}} e nomes (base de jogos do BDH)."""
    if players is None:
        return None, {}
    p = pd.read_parquet(players) if isinstance(players, (str, Path)) else players.copy()
    p.columns = p.columns.str.lower()
    p["game_date"] = pd.to_datetime(p.game_date).dt.tz_localize(None).dt.normalize()
    p = p[p.game_date < pd.Timestamp(target)]
    nomes = {}
    if "player_name" in p:
        nomes = {int(a): b for a, b in p.sort_values("game_date")[["player_id", "player_name"]].dropna().itertuples(index=False)}
    out = {}
    for tid, g in p.groupby("team_id"):
        last = g.game_date.max()
        x = g[(g.game_date == last) & (g.minutes_numeric.fillna(0) > 0)]
        out[int(tid)] = set(pd.to_numeric(x.player_id).astype(int))
    return out, nomes


# ------------------------------------------------------------------ estado e marcação
def estado(pid, tid, inj, nao_env, esc):
    t = esc.get(tid) or {}
    if pid in t.get("inativos", set()):
        return "inativo"
    s = (inj.get(pid) or ("", ""))[0]
    if s in ("out", "doubtful", "questionable", "probable"):
        return s
    return "nao_enviado" if tid in nao_env else "sem_aviso"


def quinteto(pid, tid, esc):
    t = esc.get(tid)
    if not t or not t.get("status"):
        return "sem escalação"
    tipo = "confirmado" if t["status"] == "Confirmed" else "esperado"
    return ("titular " if pid in t["titulares"] else "fora do quinteto ") + tipo


def colegas(pid, tid, proj, inj, nao_env, esc, s0, recentes, nome, cfg=CFG):
    """Colegas importantes afetados: [(nome, estado legível, novo_desde_manha)]."""
    out = []
    tm = proj[(proj.team_id == tid) & (proj.player_id != pid) & (proj.v3_min >= cfg["colega_min_v3"])]
    for r in tm.drop_duplicates("player_id").itertuples():
        c = int(r.player_id)
        if recentes is not None and c not in recentes.get(tid, set()):
            continue   # já fora no último jogo do time: o histórico recente já reflete a ausência
        st = estado(c, tid, inj, nao_env, esc)
        if st not in ("out", "doubtful", "questionable", "inativo"):
            continue
        lab = EST_PT[st]
        novo = s0 is not None and s0.get(c, "available") not in ("out", "doubtful", "questionable")
        out.append((nome(c), lab, bool(novo)))
    return out


def marcar(st, q, v3, cols, cfg=CFG):
    """(nível, motivos)."""
    mot = []
    if st in cfg["retirar_status"]:
        return "retirar", [f"jogador {EST_PT[st]}"]
    nivel = "ok"
    if st in cfg["rebaixar_status"]:
        nivel = "rebaixar"
        mot.append(f"jogador em {EST_PT[st]}")
    if st in cfg["atencao_status"]:
        mot.append("jogador provável no boletim")
    if st == "nao_enviado":
        mot.append("time ainda não enviou o boletim")
    if v3 is not None and v3 >= cfg["titular_min_v3"] and q.startswith("fora do quinteto"):
        mot.append(f"V3 projeta {v3:.0f} min, mas não está no quinteto {q.rsplit(' ', 1)[-1]}")
    for n, lab, novo in cols:
        mot.append(f"colega {n}: {lab}" + (" (novo desde a manhã)" if novo else ""))
    if nivel == "ok" and mot:
        nivel = "atenção"
    return nivel, mot


def itens_ativos(day_dir, now):
    """Seleções ativas (última edição de cada jogo, via routine.final_selections) + pernas da múltipla oficial, jogos não iniciados."""
    import routine
    rows = []
    s = routine.final_selections(day_dir)
    for r in (s.to_dict("records") if len(s) else []):
        rows.append(dict(r, origem="selecao"))
    try:
        import multipla as MP
        _, X = MP.official_file(day_dir)
        if len(X) and "escopo" in X:
            for r in X[X.escopo == "multipla"].to_dict("records"):
                rows.append(dict(r, origem="multipla"))
    except Exception as ex:   # noqa: BLE001
        print(f"::warning::múltipla indisponível para a disponibilidade ({ex!r})")
    out, seen = [], set()
    for r in rows:
        st = _t(r.get("start_utc"))
        k = (r["origem"], str(r.get("game_id")), _pid(r.get("player_id")), r.get("metric"), r.get("side"), float(r.get("line")))
        if k in seen or st is None or st <= pd.Timestamp(now):
            continue
        seen.add(k)
        out.append(r)
    return out


def avaliar(itens, proj, inj, nao_env, esc, s0, recentes, nomes, ctx):
    nome = lambda c: nomes.get(c) or f"ID {c}"   # noqa: E731
    v3 = {(int(a), int(b)): float(c) for a, b, c in proj[["player_id", "team_id", "v3_min"]].itertuples(index=False)}
    team_of = {int(a): int(b) for a, b in proj[["player_id", "team_id"]].itertuples(index=False)}
    rows = []
    for r in itens:
        pid = _pid(r.get("player_id"))
        tid = _pid(r.get("team_id")) or team_of.get(pid)
        if tid is None:
            continue
        st = estado(pid, tid, inj, nao_env, esc)
        q = quinteto(pid, tid, esc)
        vm = v3.get((pid, tid))
        cs = colegas(pid, tid, proj, inj, nao_env, esc, s0, recentes, nome)
        nivel, mot = marcar(st, q, vm, cs)
        s_m = None if s0 is None else s0.get(pid, "available")
        novo = (s0 is not None and st in ("out", "doubtful", "questionable", "inativo") and s_m not in ("out", "doubtful", "questionable")) \
            or any(x[2] for x in cs)
        t = esc.get(tid) or {}
        rows.append(dict(ctx, origem=r["origem"], game_id=str(r.get("game_id")), game=r.get("game"), start_utc=str(r.get("start_utc")),
                         player_id=pid, player=r.get("player"), team=r.get("team") or ABBR.get(tid, ""), team_id=tid, metric=r.get("metric"),
                         side=r.get("side"), line=float(r.get("line")), nivel=nivel, estado=st, estado_manha=s_m or "", quinteto=q,
                         v3_min=None if vm is None else round(vm, 1), colegas=" | ".join(f"{a}: {b}" for a, b, _ in cs),
                         novo_desde_manha=bool(novo), motivos=" | ".join(mot), escalacao_status=t.get("status", "")))
    return rows


# ------------------------------------------------------------------ página (bloco no ENXUTO)
CSS = ("<style>.dp .selo{font-size:12px;font-weight:600;border-radius:999px;padding:2px 8px;color:#fff;white-space:nowrap}"
       ".dp .exp{display:inline-block;font:600 11px Inter,sans-serif;border:1px solid var(--warn);color:var(--warn);"
       "border-radius:999px;padding:2px 8px;margin-left:8px;vertical-align:4px}.dp .dq{display:block;font-size:12px;color:var(--mu)}</style>")


def _desc(r):
    side = {"Over": "mais de", "Under": "menos de"}.get(r["side"], r["side"])
    met = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="bolas de 3", pra="pts+reb+ast").get(r["metric"], r["metric"])
    orig = " <small>(múltipla)</small>" if r["origem"] == "multipla" else ""
    return f"<b>{e(r['player'])}</b> <small>{e(r['team'])} · {e(r['game'])}</small><br>{side} {str(r['line']).replace('.', ',')} {met}{orig}"


def html_bloco(rows, esc_raw, esc, bol_et, now, jogos):
    cnt = {n: sum(1 for r in rows if r["nivel"] == n) for n in NIVEIS}
    fonte = (f"escalações da NBA coletadas às {pd.Timestamp(esc_raw['coletado_utc']).tz_convert(SP):%H:%M}" if esc_raw and esc_raw.get("ok")
             else f"escalações da NBA indisponíveis nesta execução ({e((esc_raw or {}).get('erro') or 'não coletadas')}); só o boletim")
    H = [CSS, "<section class='band dp' id='disponibilidade' style='border-top:1px solid var(--ln)'><div class='wrap'>",
         "<h2>Disponibilidade<span class='exp'>sinal · sombra</span></h2>",
         "<p class='lead' style='margin-top:6px'>Para cada seleção e perna da múltipla: o jogador está liberado, o quinteto já foi "
         "confirmado e algum colega importante saiu? O agente só marca. Não muda o modelo, as chances nem as seleções.</p>",
         "<div class='figs'>" + "".join(f"<div class='fg'><b>{cnt[n]}</b><span>{n}</span></div>" for n in NIVEIS) + "</div>"]
    rows = sorted(rows, key=lambda r: (NIVEIS.index(r["nivel"]), r["start_utc"]))
    tr = []
    for r in rows:
        mot = r["motivos"] or "sem aviso"
        nv = " <small>· novo desde a manhã</small>" if r["novo_desde_manha"] else ""
        tr.append(f"<tr><td>{_desc(r)}</td><td><span class='selo' style='background:{COR[r['nivel']]}'>{e(r['nivel'])}</span>{nv}</td>"
                  f"<td>{e(EST_PT.get(r['estado'], r['estado']))}<span class='dq'>{e(r['quinteto'])}</span></td><td><small>{e(mot)}</small></td></tr>")
    if tr:
        H.append("<div class='tw' style='margin-top:14px'><table><thead><tr><th>Seleção</th><th>Marcação</th><th>Jogador</th><th>Por quê</th>"
                 "</tr></thead><tbody>" + "".join(tr) + "</tbody></table></div>")
    else:
        H.append("<p>Nenhuma seleção ou perna da múltipla em jogo que ainda não começou.</p>")
    q = []
    for tid, gname in jogos:
        t = esc.get(tid)
        if not t or not t.get("status"):
            continue
        tit = ", ".join(f"{e(t['nomes'].get(p, p))} ({e(pos)})" for p, pos in t["titulares"].items())
        ina = f" · inativos: {', '.join(e(t['nomes'].get(p, p)) for p in t['inativos'])}" if t["inativos"] else ""
        q.append(f"<li><b>{e(ABBR.get(tid, tid))}</b> <small>({e(gname)})</small> — quinteto "
                 f"{'<b>confirmado</b>' if t['status'] == 'Confirmed' else 'esperado'}: {tit}{ina}</li>")
    if q:
        H.append("<details style='margin-top:10px'><summary>Quintetos da NBA</summary><ul>" + "".join(q) + "</ul></details>")
    H.append(f"<p class='note' style='margin-top:10px'>Agente de disponibilidade {e(CFG['versao'])} · boletim oficial "
             f"{e(bol_et or 'indisponível')} ET · {fonte} · gerado às {now.astimezone(SP):%H:%M} (Brasília). Retirar = fora, provável "
             "desfalque ou inativo; rebaixar = dúvida; atenção = colega importante fora, boletim não "
             "enviado, jogador provável ou fora do quinteto com minutos de titular.</p></div></section>")
    return "".join(H)


def inject(page, blk):
    """Encaixa o bloco na Visão geral do ENXUTO, depois da lista de seleções (antes das guias dos jogos)."""
    import re
    if "id='disponibilidade'" in page:
        page = re.sub(r"<style>\.dp .*?</section>", "", page, count=1, flags=re.S)
    i = page.find('<div id="gpanes">')
    j = page.rfind("</div>", 0, i) if i >= 0 else -1
    return page[:j] + blk + page[j:] if j >= 0 else page + blk


# ------------------------------------------------------------------ pré-jogo
def cmd_pre(z, now=None, get=None):
    now = now or _now()
    day_dir = Path(z.day_dir)
    d, mode = day_dir.name, z.mode
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    rec = Path(z.rec_dir)
    if getattr(z, "lineups_file", None):
        raw = json.loads(Path(z.lineups_file).read_text(encoding="utf-8"))
    else:
        raw = coletar(d, now, get=get)
    (day_dir / f"BDH_{d}_{mode}_ESCALACAO_{stamp}.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    esc = times_escalacao(raw)
    inj, nao_env, bol_et, n_inj = boletim(z.injury_dir, d)
    proj = pd.read_csv(rec / "shadow_projections.csv")
    proj["player_id"] = proj.player_id.astype(int)
    proj["team_id"] = proj.team_id.astype(int)
    s0 = status_manha(getattr(z, "morning_rec", None))
    recentes, n_base = ultimo_jogo(getattr(z, "players", None), d)
    nomes = {**n_base, **n_inj}
    for t in esc.values():
        nomes.update(t["nomes"])
    itens = itens_ativos(day_dir, now)
    for r in itens:
        if _pid(r.get("player_id")) is not None and r.get("player"):
            nomes.setdefault(_pid(r["player_id"]), r["player"])
    ctx = dict(mode=mode, target_date=d, gerado_utc=now.isoformat(), boletim_et=bol_et or "",
               escalacao_coletada_utc=raw.get("coletado_utc", ""), escalacao_fonte_ok=bool(raw.get("ok")))
    rows = avaliar(itens, proj, inj, nao_env, esc, s0, recentes, nomes, ctx)
    pd.DataFrame(rows, columns=COLS).to_csv(day_dir / f"BDH_{d}_{mode}_DISPONIBILIDADE_{stamp}.csv", index=False)
    if getattr(z, "page", None) and Path(z.page).exists():
        fx = pd.read_csv(rec / "fixtures.csv") if (rec / "fixtures.csv").exists() else pd.DataFrame()
        jogos = []
        for g in fx.itertuples():
            if _t(g.start_utc) is not None and _t(g.start_utc) > pd.Timestamp(now):
                nm = f"{ABBR.get(int(g.away_team_id), '?')}@{ABBR.get(int(g.home_team_id), '?')}"
                jogos += [(int(g.away_team_id), nm), (int(g.home_team_id), nm)]
        p = Path(z.page)
        p.write_text(inject(p.read_text(encoding="utf-8"), html_bloco(rows, raw, esc, bol_et, now, jogos)), encoding="utf-8")
    out = dict(disponibilidade="ok", itens=len(rows), niveis={n: sum(1 for r in rows if r["nivel"] == n) for n in NIVEIS},
               escalacao=("ok" if raw.get("ok") else f"falhou: {raw.get('erro')}"), times_com_escalacao=len(esc),
               confirmados=sum(1 for t in esc.values() if t["status"] == "Confirmed"), boletim_et=bol_et, pagina=getattr(z, "page", None))
    print(json.dumps(out, ensure_ascii=False))
    return out


# ------------------------------------------------------------------ auditoria (manhã seguinte)
def ultima_marcacao(day_dir):
    """Última marcação de cada item gravada antes do início do jogo."""
    fs = sorted(Path(day_dir).glob("BDH_*_DISPONIBILIDADE_*.csv"))
    if not fs:
        return pd.DataFrame(columns=COLS)
    x = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in fs], ignore_index=True)
    if x.empty:
        return x
    x["_g"] = pd.to_datetime(x.gerado_utc, utc=True)
    x = x[x._g < pd.to_datetime(x.start_utc, utc=True)]
    return x.sort_values("_g").drop_duplicates(["origem", "game_id", "player_id", "metric", "side", "line"], keep="last").drop(columns="_g")


def audit(records, day, act, no_ledger=False):
    rec = Path(records)
    m = ultima_marcacao(rec / "reports" / day)
    if m.empty:
        return None
    a = act[act.minutes_numeric.fillna(0) > 0].copy() if act is not None and len(act) else pd.DataFrame(columns=["player_id"])
    a["player_id"] = a.player_id.astype("int64")
    a = a.drop_duplicates("player_id").set_index("player_id")
    res = []
    for r in m.itertuples():
        pid = int(r.player_id)
        if pid not in a.index:
            res.append(("não jogou", None, None))
            continue
        v = float(a.loc[pid, r.metric])
        hit = v > r.line if r.side == "Over" else v < r.line
        res.append(("bateu" if hit else "não bateu", v, float(a.loc[pid, "minutes_numeric"])))
    m = m.assign(resultado=[x[0] for x in res], real=[x[1] for x in res], minutos=[x[2] for x in res], dia=day)
    lf = rec.joinpath(*LEDGER)
    hist = pd.read_csv(lf, dtype={"game_id": str}) if lf.exists() else pd.DataFrame()
    if not no_ledger and (hist.empty or day not in set(hist.dia.astype(str))):
        lf.parent.mkdir(parents=True, exist_ok=True)
        m.to_csv(lf, mode="a", header=not lf.exists(), index=False)
        hist = pd.concat([hist, m], ignore_index=True)
    elif no_ledger:
        hist = pd.concat([hist[hist.dia.astype(str) != day] if len(hist) else hist, m], ignore_index=True)
    return dict(dia=m, acum=hist)


def _resumo(x):
    """Por nível: n, não jogou, bateu entre os que jogaram."""
    out = {}
    for n in NIVEIS:
        g = x[x.nivel == n]
        j = g[g.resultado != "não jogou"]
        out[n] = dict(n=len(g), dnp=int((g.resultado == "não jogou").sum()), jogaram=len(j), bateu=int((j.resultado == "bateu").sum()))
    return out


def _taxa(b, j):
    return f"{b}/{j} ({b / j * 100:.0f}%)".replace(".", ",") if j else "—"


def _linha(x):
    j = x[x.resultado != "não jogou"]
    filt = j[~j.nivel.isin(["retirar", "rebaixar"])]
    dnp = x[x.resultado == "não jogou"]
    marc = dnp[dnp.nivel.isin(["retirar", "rebaixar"])]
    return (f"<td class='n'>{len(x)}</td><td class='n'>{_taxa(int((j.resultado == 'bateu').sum()), len(j))}</td>"
            f"<td class='n'>{_taxa(int((filt.resultado == 'bateu').sum()), len(filt))}</td>"
            f"<td class='n'>{len(dnp)} <small>({len(marc)} marcados antes)</small></td>")


def audit_html(X, day):
    H = ["<h3 id='disponibilidade-agente'>Agente de disponibilidade (sinal · sombra)</h3>",
         "<p class='mu'>Última marcação antes do início de cada seleção final e de cada perna da múltipla, conferida com o jogo. "
         "<b>Sem rebaixar/retirar</b> = acerto se as seleções marcadas como rebaixar ou retirar tivessem saído. <b>Não jogou</b> conta quem "
         "ficou fora e quantos o agente tinha marcado como rebaixar/retirar antes do jogo. Nada disso muda o modelo ou as seleções.</p>"]
    if X is None:
        H.append(f"<p>Rodada de {pd.Timestamp(day):%d/%m}: o agente ainda não tinha marcações gravadas.</p>")
        return "".join(H)
    m, h = X["dia"], X["acum"]
    H.append("<div class='tw'><table><thead><tr><th></th><th class='n'>Itens</th><th class='n'>Acerto (jogaram)</th>"
             "<th class='n'>Sem rebaixar/retirar</th><th class='n'>Não jogou</th></tr></thead><tbody>"
             f"<tr><td>Rodada de {pd.Timestamp(day):%d/%m}</td>{_linha(m)}</tr>"
             f"<tr><td>Acumulado ({h.dia.nunique()} rodada(s))</td>{_linha(h)}</tr></tbody></table></div>")
    s = _resumo(h)
    H.append("<p class='mu'>Acumulado por nível: " + " · ".join(
        f"{n}: {s[n]['n']} itens, acerto {_taxa(s[n]['bateu'], s[n]['jogaram'])}, {s[n]['dnp']} não jogaram" for n in NIVEIS) + ".</p>")
    fl = m[m.nivel != "ok"]
    if len(fl):
        tr = "".join(f"<tr><td>{e(r.player)} <small>{e(r.team)} · {e(r.metric)} {e(r.side)} {e(r.line)}{' · múltipla' if r.origem == 'multipla' else ''}</small></td>"
                     f"<td>{e(r.nivel)}</td><td><small>{e(r.motivos if isinstance(r.motivos, str) else '')}</small></td>"
                     f"<td>{e(r.resultado)}{'' if r.real is None or r.real != r.real else f' ({r.real:g})'}</td></tr>" for r in fl.itertuples())
        H.append("<details><summary>Itens marcados</summary><div class='tw'><table><thead><tr><th>Seleção</th><th>Nível</th><th>Por quê</th>"
                 f"<th>Resultado</th></tr></thead><tbody>{tr}</tbody></table></div></details>")
    if h.dia.nunique() < 10:
        H.append("<p><b>Leitura:</b> amostra curta. Os limiares do agente só serão revistos depois de cerca de 2 semanas de rodadas.</p>")
    return "".join(H)


def audit_block(records, day, act, no_ledger=False):
    return audit_html(audit(records, day, act, no_ledger), day)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("pre")
    a.add_argument("--day-dir", required=True)
    a.add_argument("--mode", required=True, choices=MODES)
    a.add_argument("--rec-dir", required=True)
    a.add_argument("--injury-dir", default="data/injury_reports")
    a.add_argument("--morning-rec")
    a.add_argument("--players")
    a.add_argument("--page")
    a.add_argument("--lineups-file", help="usar um JSON de escalação já gravado (sem rede)")
    a = sub.add_parser("auditoria")
    a.add_argument("--records", required=True)
    a.add_argument("--day", required=True)
    a.add_argument("--players", required=True)
    a.add_argument("--no-ledger", action="store_true")
    z = ap.parse_args()
    if z.cmd == "pre":
        cmd_pre(z)
    else:
        import routine
        X = audit(z.records, z.day, routine.actuals(pd.read_parquet(z.players), z.day), z.no_ledger)
        print(json.dumps(None if X is None else _resumo(X["dia"]), ensure_ascii=False))


if __name__ == "__main__":
    main()
