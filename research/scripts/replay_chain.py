"""Pesquisa BDH — reprodução histórica da cadeia contextual (classificação + regra de seleção), com o código CONGELADO
de ops/matchup.py, ops/matchup_detail.py e ops/matchup_report.py (importados sem alteração).

Para cada data D: só jogos < D (temporada corrente) para janelas, concessão por posição/função e perfis.
Diferenças inevitáveis em relação à produção (documentadas no relatório):
  - posição: elencos ESPN ATUAIS (não há histórico gratuito de posição); sem casamento → função estatística (peso 0,5), como na produção;
  - status: boletim oficial histórico das ~17h ET do dia (fonte gratuita ak-static.cms.nba.com); 'questionable/doubtful' → condicionado;
  - cenário condicionado por minutos (cond_min) do motor: não reproduzido (exige o cenário do dia);
  - amostra: jogadores elegíveis do V3 que efetivamente entraram em quadra (a produção também projeta quem acaba não jogando).
Saída: research/out/chain.parquet (uma linha por jogador × métrica analisada)."""
import sys, re, unicodedata
from pathlib import Path
import numpy as np, pandas as pd
ENGINE = Path("/tmp/claude-0/engine")
sys.path.insert(0, str(ENGINE / "ops"))
import matchup as M          # noqa
import matchup_detail as D_  # noqa
OUT = Path("research/out"); DATA = Path("research/data")
LINES = np.arange(0, 61) + 0.5
MIN_ODD = 1.50
METRICS = M.METRICS

def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b", " ", re.sub(r"[.'’\-]", " ", s)))

def best_rung(po, side, a10=None):
    ch = po if side == "Over" else 1 - po
    ok = (ch >= 0.55) & (ch <= 0.85) & (np.ceil(100 / np.maximum(ch, 1e-9)) / 100 >= MIN_ODD)
    if not ok.any():
        return None, None, 0
    idx = np.where(ok)[0]
    k = idx[np.argmax(ch[idx])]
    return float(LINES[k]), float(ch[k]), int(ok.sum())

def main():
    base = pd.read_parquet(OUT / "base.parquet")
    base = base[base.season_label.isin(["2024-25", "2025-26", "2026-27"])].reset_index()
    probs = {m: np.load(OUT / f"probs_{m}.npy") for m in METRICS}
    allbase_idx = pd.read_parquet(OUT / "base.parquet", columns=["game_id"]).index  # alinhamento com probs
    p = pd.read_parquet(DATA / "players.parquet"); t = pd.read_parquet(DATA / "teams.parquet")
    from nba_api.stats.static import players as _pl
    names = {x["id"]: x["full_name"] for x in _pl.get_players()}   # registro estático do nba_api (mesma fonte da operação)
    # posições ESPN atuais por casamento único de nome
    espn = pd.read_csv(DATA / "espn_rosters_current.csv") if (DATA / "espn_rosters_current.csv").exists() else pd.DataFrame(columns=["name", "pos"])
    nk = pd.Series({pid: norm(n) for pid, n in names.items()})
    pos_all = {}
    for r in espn.itertuples():
        if r.pos not in ("G", "F", "C"): continue
        c = nk.index[nk == norm(r.name)]
        if len(c) == 1: pos_all[int(c[0])] = r.pos
    pos_all = pd.Series(pos_all, dtype=object)
    # boletins históricos: status por (dia, time, nome)
    st_map = {}
    ih = DATA / "injury_history.csv"
    if ih.exists():
        inj = pd.read_csv(ih)
        inj = inj[inj.player.notna()]
        for r in inj.itertuples():
            nm = str(r.player)
            if "," in nm:
                last, first = nm.split(",", 1); nm = first.strip() + " " + last.strip()
            d = pd.to_datetime(r.game_date, format="%m/%d/%Y", errors="coerce") if isinstance(r.game_date, str) else pd.NaT
            day = d if pd.notna(d) else pd.Timestamp(r.report_day)
            st_map[(day.normalize(), norm(nm))] = str(r.status).lower()
    rows = []
    dates = sorted(base.game_date.unique())
    for D in dates:
        D = pd.Timestamp(D)
        season = f"{D.year if D.month >= 10 else D.year - 1}-{(D.year + 1 if D.month >= 10 else D.year) % 100:02d}"
        pp, tt_ = M.prep(p[p.season_label == season], t[t.season_label == season], D)
        if pp.empty: continue
        q = M.player_games(pp)
        roles = M.season_role_table(q, season)
        conc_role = M.concession(q, season, roles[roles != "Rotação curta"])
        pos, _ = M.play_positions(q, season, pos_all[pos_all.index.isin(q.player_id.unique())])
        conc_pos = M.concession(q, season, pos) if len(pos) else pd.DataFrame()
        g = q.sort_values(["game_date", "game_id"]).groupby(["player_id", "team_id"])
        cur_by = {k: v for k, v in g}
        today = base[base.game_date == D]
        for r in today.itertuples():
            pid, tid, oid = int(r.player_id), int(r.team_id), int(r.opp_team_id)
            cur = cur_by.get((pid, tid))
            if cur is None or len(cur) < 3: continue
            W = D_.player_windows(cur)
            S, L5 = W[0][1], W[1][1]
            if S["mins"] < 15: continue
            focus = ["pts"] + (["reb"] if S["reb"] >= 5 else []) + (["ast"] if S["ast"] >= 4 else []) + (["fg3m"] if S["fg3a"] >= 4 else [])
            st = st_map.get((D, norm(names.get(pid, ""))), "unverified")
            ps, role = pos.get(pid), roles.get(pid, "—")
            for m in focus:
                oc = None
                if ps and len(conc_pos):
                    v = conc_pos[(conc_pos.defense == oid) & (conc_pos.grp == ps)]
                    if len(v) and v.iloc[0].n_pg >= 20:
                        x = v.iloc[0]; oc = (float(x[f"ratio_{m}"]), int(x[f"rank_{m}"]), int(x.n_pg), f"vs {ps}")
                if oc is None and role and len(conc_role):
                    v = conc_role[(conc_role.defense == oid) & (conc_role.grp == role)]
                    if len(v) and v.iloc[0].n_pg >= 12:
                        x = v.iloc[0]; oc = (float(x[f"ratio_{m}"]), int(x[f"rank_{m}"]), int(x.n_pg), "vs função")
                oc_kind = None if not oc else ("posição" if oc[3].startswith("vs ") and oc[3] != "vs função" else "função")
                form = D_.origin(S, L5, m); form10 = D_.origin(S, W[2][1], m)
                mean71 = getattr(r, f"v71_mean_{m}")
                model_rel = (mean71 / S[m] - 1) if S[m] and np.isfinite(mean71) else np.nan
                cl = D_.classify(m, form, form10, oc, oc_kind, model_rel, 0, st, None, S["n"], (L5 or {}).get("n", 0), None, [])
                side = "Over" if cl["direction"] == "alta" else "Under" if cl["direction"] == "baixa" else None
                po = probs[m][r.index]
                line = chance = None; nr = 0
                if side and np.isfinite(po).all():
                    line, chance, nr = best_rung(po, side)
                sel = cl["klass"] in ("Convergência forte", "Convergência moderada") and side is not None and S["mins"] >= 20 and line is not None
                parts = form.get("parts") or [np.nan] * 3
                rows.append(dict(
                    idx=r.index, game_id=r.game_id, game_date=D, season=season, split=r.split, player_id=pid, team_id=tid, opp_team_id=oid, metric=m,
                    actual=getattr(r, m), minutes=r.minutes_numeric, v3=getattr(r, f"v3_{m}"), v71_mean=mean71, v71_med=getattr(r, f"v71_med_{m}"),
                    p10=getattr(r, f"v71_p10_{m}"), p90=getattr(r, f"v71_p90_{m}"), v3_min=r.v3_min,
                    s_avg=S[m], l5_avg=L5[m], l10_avg=W[2][1][m], s_min=S["mins"], l5_min=L5["mins"], l10_min=W[2][1]["mins"], n_season=S["n"],
                    prev10=(W[3][1] or {}).get(m), prev10_min=(W[3][1] or {}).get("mins"),
                    s_tsa=S["tsa"], l5_tsa=L5["tsa"], s_fg3a=S["fg3a"], l5_fg3a=L5["fg3a"],
                    form_kind=form.get("kind"), form_rel=form.get("rel"), form_delta=form.get("delta"),
                    part_min=parts[0], part_vol=parts[1] if len(parts) > 1 else np.nan, part_eff=parts[2] if len(parts) > 2 else np.nan,
                    form10_rel=form10.get("rel"), oc_ratio=oc[0] if oc else np.nan, oc_rank=oc[1] if oc else np.nan, oc_n=oc[2] if oc else np.nan,
                    oc_kind=oc_kind, pos=ps, role=role, status=st, klass=cl["klass"], direction=cl["direction"], strength=cl["strength"],
                    score=cl["score"], si=cl["dims"]["si"], sa=cl["dims"]["sa"], coh=cl["dims"]["coh"], side=side, line=line, chance=chance,
                    n_rungs=nr, selected=sel))
        print(D.date(), len(rows), flush=True) if D.day == 1 else None
    out = pd.DataFrame(rows)
    out.to_parquet(OUT / "chain.parquet", index=False)
    print(out.groupby(["split", "selected"]).size())

if __name__ == "__main__":
    main()
