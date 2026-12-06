"""Fase 2 — reconstrução de quintetos e stints a partir do play-by-play ESPN (só pesquisa).

Regras no PREREGISTRO.md. Nada é forçado: time-período sem 5 jogadores claros fica inválido e registrado.
Uso: python reconstruct.py --data <dir da coleta> --out <dir> [--seasons 2025-26,...]
"""
import argparse, json, math, re, sys
from pathlib import Path
import numpy as np
import pandas as pd

P = json.loads(Path(__file__).with_name("params.json").read_text())
EXC = tuple(P["excluir_da_inferencia"])
SIDE_STATS = ["heave", "heave_regra", "fga", "fgm", "fg3a", "fg3m", "fta", "ftm", "ast", "oreb", "dreb", "oreb_team", "dreb_team", "tov", "stl", "pf"]
PL_STATS = ["pts", "heave", "heave_regra", "fga", "fgm", "fg3a", "fg3m", "fta", "ftm", "ast", "oreb", "dreb", "tov", "stl"]


def s(x):
    """id como texto sem '.0'; vazio → None."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    t = str(x)
    return t[:-2] if t.endswith(".0") else t


def period_len(p):
    return P["periodo_s"] if p <= 4 else P["prorrogacao_s"]


def clock_rem(value, disp):
    try:
        v = float(value)
        if not math.isnan(v):
            return v
    except (TypeError, ValueError):
        pass
    d = str(disp or "")
    if ":" in d:
        parts = d.split(":")
        try:
            return int(parts[0]) * 60 + float(parts[1])
        except ValueError:
            return float("nan")
    try:
        return float(d)
    except ValueError:
        return float("nan")


def is_three(play):
    if str(play.get("scoring")) == "1":
        v = pd.to_numeric(play.get("value"), errors="coerce")
        if v in (2, 3):
            return v == 3
    t = str(play["text"] or "").lower()
    if "three point" in t or "3-pt" in t:
        return True
    try:
        x, y = float(play["x"]), float(play["y"])
    except (TypeError, ValueError):
        return False
    if math.isnan(x) or math.isnan(y) or x < 0 or y < -5:
        return False
    return (y <= 9 and abs(x - 25) >= 21.5) or math.hypot(x - 25, y) >= 23.5


def classify(play):
    ty = str(play["type"] or "").lower(); tx = str(play["text"] or "").lower()
    k = dict(sub=ty == "substitution" or "enters the game for" in tx,
             exc=any(e in ty or e in tx for e in EXC),
             ft="free throw" in ty, reb="rebound" in ty, tov=("turnover" in ty and ty != "no turnover") or ty == "traveling",
             foul="foul" in ty and "technical" not in ty and "technical" not in tx)
    k["fg"] = bool(play["shooting"]) and not k["ft"]
    return k


def infer_starters(pp, team, roster, prev_end):
    seen, subin, appear = [], set(), set()
    for pl in pp:
        k = pl["_k"]
        for a in (pl["p1"], pl["p2"], pl["p3"]):
            if a and roster.get(a) == team:
                appear.add(a)
        if k["sub"]:
            inn, out = pl["p1"], pl["p2"]
            if inn and roster.get(inn) == team:
                subin.add(inn)
            if out and roster.get(out) == team and out not in subin and out not in seen:
                seen.append(out)
        elif not k["exc"]:
            for a in (pl["p1"], pl["p2"], pl["p3"]):
                if a and roster.get(a) == team and a not in subin and a not in seen:
                    seen.append(a)
    if len(seen) == 5:
        return seen, "inferido"
    if len(seen) > 5:
        return seen, "falha_mais"
    if prev_end is not None:
        cand = [x for x in prev_end if x not in seen and x not in subin and x not in appear]
        if len(seen) + len(cand) == 5:
            return seen + cand, "completado"
    return seen, "falha_menos"


def heave_rule(r):
    """Regra oficial da NBA desde 2025-26 (revisão 1): arremesso ERRADO nos 3 s finais do 1º ao 3º período, de ≥ 36 pés,
    conta como tentativa do time, não do jogador. 'Início da jogada na quadra de defesa' não é observável (fica de fora)."""
    if r["scoring"] == 1 or r["period"] > 3 or not (r["_rem"] <= 3.0):
        return False
    try:
        x, y = float(r["x"]), float(r["y"])
    except (TypeError, ValueError):
        return False
    return not (math.isnan(x) or math.isnan(y)) and math.hypot(x - 25, y) >= 36


def game_rows(gid, gp, gbox, ginfo, regra_heave=False):
    roster = {a: t for a, t in zip(gbox.athlete, gbox.team_id) if a}
    home, away = s(ginfo["home_id"]), s(ginfo["away_id"])
    teams = (home, away)
    box_st = {t: [a for a, tt, st, dn in zip(gbox.athlete, gbox.team_id, gbox.starter, gbox.dnp) if tt == t and st and not dn] for t in teams}
    gp = gp.copy()
    ndup = int(gp.duplicated("play_id").sum())
    gp = gp.drop_duplicates("play_id")
    # ordem = ordem do arquivo da ESPN (cronológica); o sequenceNumber não é monotônico no tempo
    gp["seq_i"] = gp["_ord"] if "_ord" in gp else pd.to_numeric(gp.seq, errors="coerce")
    gp = gp.dropna(subset=["seq_i", "period"]).sort_values("seq_i", kind="mergesort")
    recs = gp.to_dict("records")
    for r in recs:
        for c in ("p1", "p2", "p3", "team_id"):
            r[c] = s(r[c])
        r["period"] = int(r["period"])
        r["_k"] = classify(r)
        r["_rem"] = clock_rem(r.get("clock_value"), r.get("clock"))
    # placar: variação por evento
    ph = pa = 0
    for r in recs:
        h = pd.to_numeric(r["home_score"], errors="coerce"); a = pd.to_numeric(r["away_score"], errors="coerce")
        h = ph if pd.isna(h) else int(h); a = pa if pd.isna(a) else int(a)
        r["_dh"], r["_da"] = h - ph, a - pa; ph, pa = h, a  # pré-registrado: variação do placar corrido
        v = pd.to_numeric(r.get("value"), errors="coerce")
        v = 0 if (pd.isna(v) or r["scoring"] != 1) else int(v)
        tm = roster.get(r["p1"]) if r["p1"] else None
        tm = tm or r["team_id"]
        r["_vh"], r["_va"] = (v if tm == home else 0), (v if tm == away else 0)  # alternativa: valor do evento
    maxp = max([r["period"] for r in recs], default=0)
    tp_rows, stints, psec, pst, attrib, pmap = [], [], {}, [], [], []
    prev_end = {t: None for t in teams}
    for p in range(1, maxp + 1):
        pp = [r for r in recs if r["period"] == p]
        L = period_len(p)
        start, status, anom = {}, {}, {t: 0 for t in teams}
        for t in teams:
            if p == 1 and len(box_st[t]) == 5:
                start[t], status[t] = list(box_st[t]), "box"
            else:
                start[t], status[t] = infer_starters(pp, t, roster, prev_end[t])
        on = {t: list(start[t]) for t in teams}
        segs = []
        cur = dict(start=0.0, plays=[], on={t: tuple(sorted(on[t])) for t in teams})
        last, back = 0.0, 0
        for r in pp:
            e = L - r["_rem"] if not math.isnan(r["_rem"]) else last
            if e < last - 0.05:
                back += 1
            e = min(max(e, last), L); last = e
            if r["_k"]["sub"]:
                inn, out = r["p1"], r["p2"]
                t = roster.get(inn) or roster.get(out) or r["team_id"]
                if t in on:
                    if out in on[t]:
                        on[t].remove(out)
                    else:
                        anom[t] += 1
                    if inn in on[t]:
                        anom[t] += 1
                    elif inn:
                        on[t].append(inn)
                snap = {tt: tuple(sorted(on[tt])) for tt in teams}
                if cur["plays"] or e > cur["start"]:
                    cur["end"] = e; segs.append(cur)
                    cur = dict(start=e, plays=[r], on=snap)
                else:
                    cur["on"] = snap; cur["plays"].append(r)
            else:
                cur["plays"].append(r)
        cur["end"] = L; segs.append(cur)
        for t in teams:
            prev_end[t] = list(on[t]) if status[t] not in ("falha_mais", "falha_menos") else None
        valid = {t: status[t] not in ("falha_mais", "falha_menos") and anom[t] == 0 and all(len(sg["on"][t]) == 5 for sg in segs)
                 for t in teams}
        # junta segmentos consecutivos com os mesmos quintetos
        merged = []
        for sg in segs:
            if merged and merged[-1]["on"] == sg["on"]:
                merged[-1]["end"] = sg["end"]; merged[-1]["plays"] += sg["plays"]
            elif sg["end"] - sg["start"] <= 0 and not [x for x in sg["plays"] if not x["_k"]["sub"]] and merged:
                continue
            else:
                merged.append(dict(sg))
        tot_sec = {t: 0.0 for t in teams}
        att = {t: [0, 0] for t in teams}
        for n, sg in enumerate(merged, 1):
            dur = sg["end"] - sg["start"]
            for r in sg["plays"]:
                if "_ord" in r:
                    pmap.append((int(r["_ord"]), p, n))
            row = dict(game_id=gid, period=p, stint=n, start=round(sg["start"], 1), end=round(sg["end"], 1), dur=round(dur, 1),
                       home5="-".join(sg["on"][home]), away5="-".join(sg["on"][away]),
                       valid=int(valid[home] and valid[away]))
            side = {t: dict.fromkeys(SIDE_STATS, 0) for t in teams}
            pts = {home: 0, away: 0}; ptsv = {home: 0, away: 0}
            for r in sg["plays"]:
                pts[home] += r["_dh"]; pts[away] += r["_da"]; ptsv[home] += r["_vh"]; ptsv[away] += r["_va"]
                k = r["_k"]
                if k["sub"]:
                    continue
                actor_team = roster.get(r["p1"]) if r["p1"] else None
                t = actor_team or r["team_id"]
                checks = []
                if k["fg"] and t in side:
                    side[t]["fga"] += 1; side[t]["fgm"] += int(r["scoring"] == 1); side[t]["heave"] += int("heave" in str(r["type"]).lower())
                    side[t]["heave_regra"] += int(regra_heave and heave_rule(r))
                    th = is_three(r); side[t]["fg3a"] += int(th); side[t]["fg3m"] += int(th and r["scoring"] == 1)
                    checks.append(r["p1"])
                    if r["scoring"] == 1 and r["p2"] and "assist" in str(r["text"]).lower():
                        side[t]["ast"] += 1; checks.append(r["p2"])
                elif k["ft"] and t in side:
                    side[t]["fta"] += 1; side[t]["ftm"] += int(r["scoring"] == 1); checks.append(r["p1"])
                elif k["reb"] and t in side:
                    o = "offensive" in str(r["type"]).lower()
                    if r["p1"] and actor_team:
                        side[t]["oreb" if o else "dreb"] += 1; checks.append(r["p1"])
                    else:
                        side[t]["oreb_team" if o else "dreb_team"] += 1
                elif k["tov"] and t in side:
                    side[t]["tov"] += 1
                    if r["p1"] and actor_team:
                        checks.append(r["p1"])
                    if r["p2"] and "steal" in str(r["text"]).lower() and roster.get(r["p2"]):
                        side[roster[r["p2"]]]["stl"] += 1; checks.append(r["p2"])
                elif k["foul"] and t in side and actor_team:
                    side[t]["pf"] += 1
                for a in checks:
                    ta = roster.get(a)
                    if ta in teams:
                        ok = a in sg["on"][ta]
                        att[ta][0] += int(ok); att[ta][1] += 1
                        if not ok:
                            attrib.append(dict(game_id=gid, period=p, seq=r["seq"], athlete=a, team_id=ta, type=r["type"], text=r["text"]))
            for t, suf in ((home, "_h"), (away, "_a")):
                for c in SIDE_STATS:
                    row[c + suf] = side[t][c]
                row["pts" + suf] = pts[t]; row["ptsv" + suf] = ptsv[t]
                row["poss" + suf] = round(side[t]["fga"] + 0.44 * side[t]["fta"] - side[t]["oreb"] + side[t]["tov"], 2)
                for a in sg["on"][t]:
                    psec[(t, a)] = psec.get((t, a), 0.0) + dur
                tot_sec[t] += dur * len(sg["on"][t])
            stints.append(row)
        pts_p = {home: sum(r["_dh"] for r in pp), away: sum(r["_da"] for r in pp)}
        ptsv_p = {home: sum(r["_vh"] for r in pp), away: sum(r["_va"] for r in pp)}
        for t in teams:
            tp_rows.append(dict(game_id=gid, period=p, team_id=t, status=status[t], n_inicio=len(start[t]), anomalias=anom[t],
                                relogio_volta=back, valid=int(valid[t]), seg_tam_ok=int(all(len(sg["on"][t]) == 5 for sg in segs)),
                                sec_coletivo=round(tot_sec[t], 1), pts_pbp=pts_p[t], pts_valor=ptsv_p[t], att_ok=att[t][0], att_n=att[t][1],
                                n_subs=sum(1 for r in pp if r["_k"]["sub"] and (roster.get(r["p1"]) or r["team_id"]) == t),
                                n_stints=len(merged)))
    # estatísticas individuais do pbp (independentes do quinteto)
    acc = {}
    for r in recs:
        k = r["_k"]
        if k["sub"]:
            continue
        def add(a, c, v=1):
            if a and roster.get(a):
                acc.setdefault((roster[a], a), dict.fromkeys(PL_STATS, 0))[c] += v
        if k["fg"]:
            add(r["p1"], "fga"); add(r["p1"], "heave", int("heave" in str(r["type"]).lower()))
            add(r["p1"], "heave_regra", int(regra_heave and heave_rule(r))); th = is_three(r); add(r["p1"], "fg3a", int(th))
            if r["scoring"] == 1:
                add(r["p1"], "fgm"); add(r["p1"], "fg3m", int(th)); add(r["p1"], "pts", 3 if th else 2)
                if r["p2"] and "assist" in str(r["text"]).lower():
                    add(r["p2"], "ast")
        elif k["ft"]:
            add(r["p1"], "fta")
            if r["scoring"] == 1:
                add(r["p1"], "ftm"); add(r["p1"], "pts")
        elif k["reb"] and r["p1"]:
            add(r["p1"], "oreb" if "offensive" in str(r["type"]).lower() else "dreb")
        elif k["tov"]:
            add(r["p1"], "tov")
            if r["p2"] and "steal" in str(r["text"]).lower():
                add(r["p2"], "stl")
    pl = [dict(game_id=gid, team_id=t, athlete=a, sec=round(psec.get((t, a), 0.0), 1), **acc.get((t, a), dict.fromkeys(PL_STATS, 0)))
          for (t, a) in set(psec) | set(acc)]
    fin_h = sum(r["_dh"] for r in recs); fin_a = sum(r["_da"] for r in recs)
    gsum = dict(game_id=gid, n_periodos=maxp, duplicados=ndup, pts_pbp_h=fin_h, pts_pbp_a=fin_a, n_eventos=len(recs),
                ptsv_h=sum(r["_vh"] for r in recs), ptsv_a=sum(r["_va"] for r in recs))
    return tp_rows, stints, pl, attrib, gsum, pmap


def run_season(data, out, sn):
    rd = lambda n: pd.read_csv(Path(data) / n, dtype=str, keep_default_na=False, na_values=[""])
    plays, box, games = rd(f"plays_{sn}.csv.gz"), rd(f"box_{sn}.csv.gz"), rd(f"games_{sn}.csv")
    plays["_ord"] = np.arange(len(plays))
    for c in ("scoring", "shooting"):
        plays[c] = pd.to_numeric(plays[c], errors="coerce").fillna(0).astype(int)
    for c in ("starter", "dnp"):
        box[c] = box[c].astype(str) == "True"
    box["athlete"] = box.athlete.map(s); box["team_id"] = box.team_id.map(s)
    bp = dict(tuple(plays.groupby("game_id", sort=False))); bb = dict(tuple(box.groupby("game_id", sort=False)))
    TP, ST, PL, AT, GS, PM = [], [], [], [], [], []
    for _, g in games.sort_values("game_id").iterrows():
        gid = g["game_id"]
        if gid not in bp or gid not in bb:
            GS.append(dict(game_id=gid, n_periodos=0, erro="sem eventos ou box")); continue
        a, b, c, d, e, f = game_rows(gid, bp[gid], bb[gid], g, regra_heave=sn >= "2025-26")
        TP += a; ST += b; PL += c; AT += d; GS.append(e); PM += f
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    w = lambda df, n: df.to_csv(out / n, index=False, float_format="%.4g",
                                compression={"method": "gzip", "mtime": 0} if n.endswith(".gz") else None)
    srt = lambda rows, keys: pd.DataFrame(rows).sort_values(keys, kind="mergesort") if rows else pd.DataFrame(rows)
    w(srt(TP, ["game_id", "period", "team_id"]), f"team_periods_{sn}.csv")
    w(srt(ST, ["game_id", "period", "stint"]), f"stints_{sn}.csv.gz")
    w(srt(PL, ["game_id", "team_id", "athlete"]), f"player_game_{sn}.csv.gz")
    w(srt(AT, ["game_id", "period", "seq", "athlete"]) if AT else pd.DataFrame(columns=["game_id"]), f"attrib_falhas_{sn}.csv")
    w(srt(GS, ["game_id"]), f"game_summary_{sn}.csv")
    pm = pd.DataFrame(PM, columns=["ord", "period", "stint"]).sort_values("ord")
    pm.insert(0, "game_id", plays.game_id.to_numpy()[pm.ord.to_numpy()])
    w(pm, f"play_stint_{sn}.csv.gz")
    print(sn, "jogos", len(GS), "times-período", len(TP), "stints", len(ST), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True); ap.add_argument("--seasons", default="")
    z = ap.parse_args()
    for sn in P["temporadas"]:
        if z.seasons and sn not in z.seasons.split(","):
            continue
        if (Path(z.data) / f"plays_{sn}.csv.gz").exists():
            run_season(z.data, z.out, sn)


if __name__ == "__main__":
    sys.exit(main())
