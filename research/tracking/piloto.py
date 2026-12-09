"""BDH · Piloto de fontes de tracking (diretriz 09/12, §5–6). SÓ LEITURA, limitado e sem contorno de bloqueio.

Roda no GitHub Actions (o container de desenvolvimento não tem saída para estes hosts). Para cada fonte, poucas requisições,
timeout curto, no máximo 1 nova tentativa, pausa entre chamadas. Registra o que foi OBSERVADO: status HTTP, campos, linhas,
granularidade, GP, identificadores. Nada vai para a operação. Saída: research/tracking/out/PILOTO_<stamp>.json + MATRIZ_<stamp>.csv.

Fontes pagas (Statyx Pro, BALLDONTLIE GOAT) não são contratadas: só se registra o que o acesso anônimo responde.
Sites (NBA House, CourtSketch, Statyx Data Lab): só robots.txt e a página pública indicada, para registrar se os dados vêm no HTML
ou por API pública; nenhuma coleta sistemática sem autorização de uso.
"""
from __future__ import annotations

import inspect
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

OUT = Path(__file__).resolve().parent / "out"
UA = {"User-Agent": "Mozilla/5.0 (BDH piloto; pesquisa; baixo volume)"}
PAUSE, TIMEOUT = 2.0, 30
LOG: list[dict] = []
FAILS = {"seq": 0}   # disjuntor: 3 falhas seguidas do NBA Stats → as demais consultas ao host são registradas como não testadas


def _rec(fonte, item, **k):
    k.update(fonte=fonte, item=item)
    LOG.append(k)
    print(json.dumps(k, ensure_ascii=False, default=str)[:400])
    return k


# ------------------------------------------------------------------ NBA Stats via nba_api
def _kw(cls, want):
    """Casa os parâmetros desejados com os nomes REAIS da versão instalada (ex.: date_from_nullable)."""
    sig = inspect.signature(cls.__init__).parameters
    out = {}
    for k, v in want.items():
        hit = [p for p in sig if p == k] or [p for p in sig if p.startswith(k)]
        if hit:
            out[hit[0]] = v
    return out, sorted(sig)


def nba(endpoint, want, item):
    from nba_api.stats import endpoints as E
    cls = getattr(E, endpoint, None)
    if cls is None:
        return _rec("NBA Stats (nba_api)", item, endpoint=endpoint, status="endpoint inexistente na versão instalada"), None
    kw, sig = _kw(cls, want)
    if FAILS["seq"] >= 3:
        return _rec("NBA Stats (nba_api)", item, endpoint=endpoint, params=kw, status="não testado (host sem resposta em 3 consultas seguidas)"), None
    for tent in (1, 2):
        t0 = time.time()
        try:
            r = cls(**kw, timeout=TIMEOUT)
            dfs = r.get_data_frames()
            time.sleep(PAUSE)
            info = [dict(linhas=len(d), colunas=list(d.columns)) for d in dfs]
            FAILS["seq"] = 0
            return _rec("NBA Stats (nba_api)", item, endpoint=endpoint, params=kw, status="ok", segundos=round(time.time() - t0, 1), tabelas=info), dfs
        except Exception as ex:   # noqa: BLE001
            err = repr(ex)[:300]
            time.sleep(PAUSE * 2)
    FAILS["seq"] += 1
    return _rec("NBA Stats (nba_api)", item, endpoint=endpoint, params=kw, status="falha", erro=err, tentativas=2), None


def pilot_nba(day, season, box):
    """day = 'MM/DD/YYYY'. Valida contra o box do BDH (billmill) do mesmo dia."""
    res = {}
    d_iso = datetime.strptime(day, "%m/%d/%Y").date().isoformat()
    B = box[box.game_date.dt.date.astype(str) == d_iso] if box is not None else None
    for fam in ["Passing", "Rebounding", "CatchShoot", "PullUpShot", "Drives", "Possessions", "Defense", "Efficiency", "PaintTouch", "SpeedDistance"]:
        for pot in ("Player", "Team"):
            if pot == "Team" and fam not in ("Passing", "Rebounding", "CatchShoot", "PullUpShot", "Drives"):
                continue
            rec, dfs = nba("LeagueDashPtStats", dict(player_or_team=pot, pt_measure_type=fam, per_mode_simple="Totals", season=season,
                                                     season_type_all_star="Regular Season", date_from=day, date_to=day, last_n_games=0),
                           f"LeagueDashPtStats {pot} {fam} (DateFrom=DateTo)")
            if dfs:
                df = dfs[0]
                gp = df["GP"].value_counts().to_dict() if "GP" in df else None
                rec["gp_valores"] = gp
                if pot == "Player" and B is not None and "PLAYER_ID" in df:
                    ids_b = set(B.player_id.astype(int))
                    ids_t = set(df.PLAYER_ID.astype(int))
                    rec["validacao_box"] = dict(box_jogadores=len(ids_b), tracking_jogadores=len(ids_t), em_ambos=len(ids_b & ids_t),
                                                so_tracking=len(ids_t - ids_b), so_box=len(ids_b - ids_t))
                    for col, bc in (("AST", "ast"), ("REB", "reb"), ("MIN", "mins")):
                        if col in df:
                            m = df[["PLAYER_ID", col]].merge(B[["player_id", bc]], left_on="PLAYER_ID", right_on="player_id")
                            if len(m):
                                rec["validacao_box"][f"{col}_igual"] = round(float((abs(m[col].astype(float) - m[bc].astype(float)) < (1.01 if col == "MIN" else 0.01)).mean()), 3)
                    res[f"{pot}_{fam}"] = df
    return res


def pilot_boxtrack(game_ids, box):
    out = {}
    for gid in game_ids:
        rec, dfs = nba("BoxScorePlayerTrackV3", dict(game_id=gid), f"BoxScorePlayerTrackV3 {gid}")
        if dfs:
            df = dfs[0]
            cols = [c for c in df.columns]
            rec["campos_chave"] = [c for c in cols if any(k in c.lower() for k in ("reboundchance", "passes", "touches", "secondaryassist", "freethrowassist",
                                                                                   "contested", "uncontested", "defendedatrim", "potential"))]
            if box is not None and "personId" in df:
                B = box[box.game_id == gid]
                m = df.merge(B, left_on="personId", right_on="player_id")
                if "assists" in df and len(m):
                    rec["validacao_box_ast_igual"] = round(float((m.assists.astype(float) == m.ast.astype(float)).mean()), 3)
                rec["validacao_box_jogadores"] = dict(track=int(len(df)), box=int(len(B)), casados=int(len(m)))
            out[gid] = df
    return out


def pilot_other_nba(season, day, team_id, player_id, gid):
    nba("LeagueDashPlayerShotLocations", dict(season=season, per_mode_detailed="Totals", distance_range="By Zone", date_from=day, date_to=day),
        "LeagueDashPlayerShotLocations por zona (DateFrom=DateTo)")
    nba("LeagueDashTeamShotLocations", dict(season=season, per_mode_detailed="Totals", distance_range="By Zone", measure_type_simple="Opponent",
                                             date_from=day, date_to=day), "LeagueDashTeamShotLocations Opponent por zona (DateFrom=DateTo)")
    rec, dfs = nba("ShotChartDetail", dict(team_id=0, player_id=0, game_id_nullable=gid, context_measure_simple="FGA", season_nullable=season),
                   f"ShotChartDetail jogo {gid} (todas as tentativas)")
    if dfs:
        rec["zonas"] = dfs[0]["SHOT_ZONE_BASIC"].value_counts().to_dict() if "SHOT_ZONE_BASIC" in dfs[0] else None
    nba("LeagueDashPtTeamDefend", dict(season=season, per_mode_simple="Totals", defense_category="Overall", date_from=day, date_to=day),
        "LeagueDashPtTeamDefend (DateFrom=DateTo)")
    nba("LeagueDashPtDefend", dict(season=season, per_mode_simple="Totals", defense_category="Less Than 6Ft", date_from=day, date_to=day),
        "LeagueDashPtDefend <6 ft (DateFrom=DateTo)")
    nba("SynergyPlayTypes", dict(season=season, play_type_nullable="Isolation", player_or_team_abbreviation="P", type_grouping_nullable="offensive",
                                 per_mode_simple="Totals"), "SynergyPlayTypes Isolation (só temporada?)")
    nba("BoxScoreHustleV2", dict(game_id=gid), f"BoxScoreHustleV2 {gid}")
    nba("BoxScoreMatchupsV3", dict(game_id=gid), f"BoxScoreMatchupsV3 {gid}")
    nba("PlayerDashPtPass", dict(player_id=player_id, team_id=team_id, season=season, per_mode_simple="Totals", date_from=day, date_to=day),
        f"PlayerDashPtPass jogador {player_id} (destinatários)")


# ------------------------------------------------------------------ sites públicos e APIs comerciais (só sondagem)
def http(fonte, url, item, expect_json=False):
    try:
        r = requests.get(url, headers=UA, timeout=TIMEOUT)
        time.sleep(PAUSE)
        body = r.text[:200000]
        info = dict(url=url, http=r.status_code, bytes=len(r.content), tipo=r.headers.get("content-type", ""))
        if expect_json:
            try:
                j = r.json()
                info["json_chaves"] = list(j)[:20] if isinstance(j, dict) else f"lista[{len(j)}]"
            except Exception:   # noqa: BLE001
                info["json_chaves"] = None
        else:
            low = body.lower()
            info.update(tem_tabela_html="<table" in low, menciona_potential="potential" in low, menciona_csv="csv" in low,
                        script_next_data="__next_data__" in low, disallow=[ln for ln in body.splitlines() if ln.lower().startswith("disallow")][:15]
                        if url.endswith("robots.txt") else None)
        # links internos que parecem API/JSON/CSV (para saber se os números vêm de uma API pública ou só no HTML)
        import re
        info["refs_api"] = sorted(set(re.findall(r'["\'](/?(?:api|_next/data|data|export)[^"\'\s]{0,80})["\']', body)))[:15]
        return _rec(fonte, item, status="ok" if r.ok else "http", **info), body
    except Exception as ex:   # noqa: BLE001
        return _rec(fonte, item, url=url, status="falha", erro=repr(ex)[:300]), None


def pilot_sites():
    pilot_cdn()
    # mesmo host do NBA Stats, arquivo estático já usado pela operação (escalações): separa "host inacessível" de "API sem resposta"
    http("NBA Stats (arquivo estático)", "https://stats.nba.com/js/data/leaders/00_daily_lineups_20261207.json", "escalações 07/12 (estático)", expect_json=True)
    for u in ("https://nbahouse.net/robots.txt", "https://nbahouse.net/tracking", "https://nbahouse.net/tracking/rebound-chances",
              "https://nbahouse.net/tracking/screen-assists", "https://nbahouse.net/trae-young", "https://nbahouse.net/terms"):
        http("NBA House", u, u.split(".net")[1] or "/")
    for u in ("https://courtsketch.com/robots.txt", "https://courtsketch.com/tracking", "https://courtsketch.com/game-finder",
              "https://courtsketch.com/tracking-pbp", "https://courtsketch.com/statboard", "https://www.courtsketch.com/scoring_composition"):
        http("CourtSketch", u, u.split(".com")[1])
    for u in ("https://statyx.io/robots.txt", "https://statyx.io/nba-props/data-lab", "https://statyx.io/nba-matchup", "https://api.statyx.io/docs.html",
              "https://statyx.io/terms"):
        http("Statyx", u, u.split("statyx.io")[1])
    http("Statyx", "https://api.statyx.io/v1/nba/shot-zone-defense", "API sem chave (espera 401/403)", expect_json=True)
    http("BALLDONTLIE", "https://api.balldontlie.io/nba/v1/stats/tracking", "API sem chave (espera 401)", expect_json=True)


def pilot_cdn():
    """CDN pública da NBA (liveData): box por jogo, inclusive campos além do tradicional, sem o host stats.nba.com."""
    for u in ("https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json",):
        rec, body = http("NBA CDN (liveData)", u, "placar do dia", expect_json=True)
        try:
            gid = json.loads(body)["scoreboard"]["games"][0]["gameId"]
        except Exception:   # noqa: BLE001
            gid = None
        if gid:
            rec2, b2 = http("NBA CDN (liveData)", f"https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{gid}.json", "box por jogo", expect_json=True)
            try:
                st = json.loads(b2)["game"]["homeTeam"]["players"][0]["statistics"]
                rec2["campos_jogador"] = sorted(st)
            except Exception:   # noqa: BLE001
                pass


def main(day="12/07/2026", season="2026-27"):
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        import nba_api
        ver = getattr(nba_api, "__version__", None)
    except Exception:   # noqa: BLE001
        ver = None
    box = None
    bp = Path("data/processed/players_regular.parquet")
    if bp.exists():
        box = pd.read_parquet(bp)
        box["game_date"] = pd.to_datetime(box.game_date)
    d_iso = datetime.strptime(day, "%m/%d/%Y").date().isoformat()
    gids = sorted(box[box.game_date.dt.date.astype(str) == d_iso].game_id.astype(str).unique())[:2] if box is not None else []
    _rec("BDH", "box do dia (billmill)", jogos=len(gids), game_ids=gids, nba_api_versao=ver)
    res = pilot_nba(day, season, box)
    pilot_boxtrack(gids, box)
    if gids and box is not None:
        b = box[box.game_id == gids[0]].sort_values("ast", ascending=False).iloc[0]
        pilot_other_nba(season, day, int(b.team_id), int(b.player_id), gids[0])
    # cobertura histórica: mesma consulta de criação/rebotes em datas antigas (2024-25 e 2019-20)
    for d_h, s_h in (("01/15/2025", "2024-25"), ("01/15/2020", "2019-20")):
        for fam in ("Passing", "Rebounding"):
            rec, dfs = nba("LeagueDashPtStats", dict(player_or_team="Player", pt_measure_type=fam, per_mode_simple="Totals", season=s_h,
                                                     season_type_all_star="Regular Season", date_from=d_h, date_to=d_h, last_n_games=0),
                           f"LeagueDashPtStats Player {fam} histórico {d_h}")
            if dfs:
                rec["gp_valores"] = dfs[0]["GP"].value_counts().to_dict() if "GP" in dfs[0] else None
    # hustle e turnovers por data (roubos, bloqueios, deflections, contestações, box-outs)
    rec, dfs = nba("LeagueHustleStatsPlayer", dict(season=season, per_mode_time="Totals", date_from=day, date_to=day), "LeagueHustleStatsPlayer (DateFrom=DateTo)")
    nba("PlayerDashPtReb", dict(player_id=int(box.sort_values("reb").player_id.iloc[-1]) if box is not None and len(box) else 0, team_id=0, season=season,
                                per_mode_simple="Totals", date_from=day, date_to=day), "PlayerDashPtReb (rebotes contestados/distância)")
    pilot_sites()
    # amostra bruta das páginas públicas (só HTML, para conferência manual; nenhuma coleta sistemática)
    (OUT / f"PILOTO_{stamp}.json").write_text(json.dumps(dict(gerado_utc=stamp, dia=day, temporada=season, nba_api=ver, registros=LOG),
                                                         ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    pd.DataFrame([{k: (json.dumps(v, ensure_ascii=False, default=str)[:300] if isinstance(v, (dict, list)) else v) for k, v in r.items()} for r in LOG]) \
        .to_csv(OUT / f"MATRIZ_{stamp}.csv", index=False)
    # amostra bruta pequena (só as famílias que responderam), para conferência manual
    for k, df in list(res.items())[:6]:
        df.head(40).to_csv(OUT / f"AMOSTRA_{k}_{stamp}.csv", index=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
