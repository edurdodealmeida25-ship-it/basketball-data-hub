"""Estudo pedido por Eduardo (02/12, aprovado às 20h47Z): a concessão por ZONA da quadra prevê além do V7.1?

Fonte: play-by-play da ESPN (research/data/pbp). Cada arremesso de quadra traz a coordenada; a cesta fica em (25, 0) (confere com a
distância escrita no texto: erro mediano de 0,6 pé). Zonas: aro (< 4 pés), garrafão (4–14, 2 pts), média (≥ 14, 2 pts),
3 da zona morta (|x − 25| ≥ 20) e 3 frontal. Rebotes: ligados ao último arremesso errado antes deles (zona curta = aro + garrafão,
longa = média + 3 + lance livre longo não existe → lances livres contam como curtos). O local da PEGADA não existe na fonte.

Tudo pré-jogo: perfis só com jogos ANTERIORES da mesma temporada, encolhidos para a liga (ou para a temporada anterior do jogador).
Teste: mesma régua da ablação (a5_ablation.py) — correção ridge do resíduo do V7.1, ajustada em DESENV → avaliada na VALID;
reajustada em DESENV+VALID → avaliada no TESTE. 'Útil' se ganho ≥ 0,5% do erro com IC 95% < 0 na VALID e mesmo sinal no TESTE.
Também mede o ganho INCREMENTAL sobre a concessão coletiva que o motor já conhece (dfac)."""
import sys, unicodedata
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
sys.path.insert(0, "/tmp/claude-0/engine")
from challengers import model as md

PBP = Path("research/data/pbp"); OUT = Path("research/out"); RO = Path("/tmp/claude-0/research_out")
SEAS = ["2023-24", "2024-25", "2025-26", "2026-27"]
Z5 = ["aro", "garrafao", "media", "c3", "ab3"]
ESPN2NBA = {"GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS"}


def norm(s):
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().replace(".", "").replace("'", "").replace(" jr", "").replace(" iii", "").replace(" ii", "").strip()


def load():
    G, S, Rb, P = [], [], [], []
    for s in SEAS:
        g = pd.read_csv(PBP / f"{s}_games.csv.gz", dtype={"game_id": str}); g["season"] = s; G.append(g)
        S.append(pd.read_csv(PBP / f"{s}_shots.csv.gz", dtype={"game_id": str, "team_id": str}).assign(season=s))
        Rb.append(pd.read_csv(PBP / f"{s}_rebounds.csv.gz", dtype={"game_id": str, "team_id": str}).assign(season=s))
        P.append(pd.read_csv(PBP / f"{s}_players.csv.gz", dtype={"game_id": str, "team_id": str}).assign(season=s))
    return pd.concat(G), pd.concat(S), pd.concat(Rb), pd.concat(P)


def zones(S):
    S = S.copy()
    S["ft"] = S.type.str.contains("Free Throw", na=False)
    S["three"] = S.text.str.contains("three point", case=False, na=False)
    d = np.hypot(S.x - 25, S.y - 0.0)
    txt = S.text.str.extract(r"(\d+)-foot")[0].astype(float)
    bad = (S.x.abs() > 100) | (S.y.abs() > 100)
    S["dist"] = np.where(bad, txt, d)
    S["zone"] = np.select([S.ft, S.three & ((S.x - 25).abs() >= 20), S.three, S.dist < 4, S.dist < 14], ["ft", "c3", "ab3", "aro", "garrafao"], "media")
    S.loc[~S.ft & ~S.three & S.dist.isna() & S.type.str.contains("Layup|Dunk|Tip|Putback|Alley", na=False), "zone"] = "aro"
    S["pts"] = S.made * np.where(S.ft, 1, np.where(S.three, 3, 2))
    return S


def link_rebounds(S, Rb):
    """zona do arremesso errado que gerou cada rebote (último arremesso errado anterior no mesmo jogo)."""
    miss = S[S.made == 0][["game_id", "seq", "zone", "team_id"]].rename(columns={"team_id": "shot_team"}).sort_values("seq")
    Rb = Rb.dropna(subset=["seq"]).sort_values("seq")
    out = pd.merge_asof(Rb, miss, on="seq", by="game_id", direction="backward")
    out["short"] = out.zone.isin(["aro", "garrafao", "ft"])
    return out


def main():
    G, S, Rb, P = load()
    S = zones(S)
    RL = link_rebounds(S, Rb)
    # ----- mapa jogo ESPN → jogo NBA (data + mandante + visitante) e time ESPN → NBA
    from nba_api.stats.static import teams as nt, players as npl
    ab2id = {t["abbreviation"]: t["id"] for t in nt.get_teams()}
    G["home_nba"] = G.home.map(lambda a: ab2id.get(ESPN2NBA.get(a, a))); G["away_nba"] = G.away.map(lambda a: ab2id.get(ESPN2NBA.get(a, a)))
    e2n = {}
    for r in G.itertuples():
        e2n[str(r.home_id)] = r.home_nba; e2n[str(r.away_id)] = r.away_nba
    T = pd.read_parquet("/tmp/claude-0/rdata/teams.parquet")
    T["game_date"] = pd.to_datetime(T.game_date).dt.normalize(); T["team_id"] = pd.to_numeric(T.team_id).astype("int64")
    th = T[T.home.astype(bool)][["game_id", "game_date", "team_id"]].rename(columns={"team_id": "home_nba"})
    G["date"] = pd.to_datetime(G.date)
    gm = G.merge(th, left_on=["date", "home_nba"], right_on=["game_date", "home_nba"], how="left")
    print("jogos ESPN→NBA:", gm.game_id_y.notna().mean().round(4), len(gm))
    gmap = dict(zip(gm.game_id_x, gm.game_id_y)); gdate = dict(zip(gm.game_id_x, gm.date)); gseas = dict(zip(gm.game_id_x, gm.season))
    home = dict(zip(gm.game_id_x, gm.home_id.astype(str))); away = dict(zip(gm.game_id_x, gm.away_id.astype(str)))
    for D in (S, RL):
        D["date"] = D.game_id.map(gdate); D["opp"] = [away[g] if t == home[g] else home[g] for g, t in zip(D.game_id, D.team_id.astype(str))]
    # ----- jogador ESPN → NBA (nome; desempate pelo time no jogo)
    ids = {}
    for p in npl.get_players():
        ids.setdefault(norm(p["full_name"]), p["id"])
    P["nba"] = P.name.map(lambda n: ids.get(norm(n)))
    a2n = {int(k): int(v) for k, v in P.dropna(subset=["nba", "athlete"]).drop_duplicates("athlete").set_index("athlete").nba.items()}
    print("jogadores ESPN→NBA:", round(P.drop_duplicates("athlete").nba.notna().mean(), 4))

    # ================= perfis por jogo (somas) =================
    fg = S[~S.ft]
    # concessão: o que o ADVERSÁRIO arremessou contra a defesa 'opp'
    dz = fg.groupby(["game_id", "opp", "zone"]).agg(fga=("made", "size"), pts=("pts", "sum")).unstack("zone", fill_value=0)
    dz.columns = [f"{a}_{b}" for a, b in dz.columns]; dz = dz.reset_index()
    mz = S[(S.made == 0)].groupby(["game_id", "team_id"]).zone.apply(lambda z: pd.Series({"miss_short": z.isin(["aro", "garrafao", "ft"]).sum(), "miss_long": (~z.isin(["aro", "garrafao", "ft"])).sum()})).unstack().reset_index()
    # jogador: arremessos por zona e rebotes defensivos por tipo de erro
    pz = fg.groupby(["game_id", "athlete", "zone"]).agg(fga=("made", "size"), pts=("pts", "sum")).unstack("zone", fill_value=0)
    pz.columns = [f"{a}_{b}" for a, b in pz.columns]; pz = pz.reset_index()
    dr = RL[RL.type.eq("Defensive Rebound")].groupby(["game_id", "athlete"]).short.agg(["sum", "size"]).rename(columns={"sum": "dreb_short", "size": "dreb"}).reset_index()
    dr["dreb_long"] = dr.dreb - dr.dreb_short

    def cum_before(df, key, cols, date_col="date"):
        """soma acumulada por chave dentro da temporada, ANTES do jogo (exclui o próprio jogo)."""
        df = df.sort_values(date_col)
        c = df.groupby(key + ["season"])[cols].cumsum() - df[cols]
        n = df.groupby(key + ["season"]).cumcount()
        return df.assign(**{f"pre_{k}": c[k] for k in cols}, pre_n=n)

    for D in (dz, pz, dr):
        D["date"] = D.game_id.map(gdate); D["season"] = D.game_id.map(gseas)
    zc = [f"{a}_{z}" for a in ("fga", "pts") for z in Z5]
    for c in zc:
        for D in (dz, pz):
            if c not in D: D[c] = 0
    dz = cum_before(dz, ["opp"], zc)
    # liga, antes da data (média por jogo-time), por temporada
    lg = dz.groupby(["season", "date"])[zc].sum().groupby(level=0).cumsum().groupby(level=0).shift(1)
    lgn = dz.groupby(["season", "date"]).size().groupby(level=0).cumsum().groupby(level=0).shift(1)
    lg = lg.div(lgn, axis=0).reset_index()
    dz = dz.merge(lg, on=["season", "date"], how="left", suffixes=("", "_lg"))
    K = 10.0
    for c in zc:
        own = dz[f"pre_{c}"] / dz.pre_n.where(dz.pre_n > 0)
        dz[f"rel_{c}"] = ((dz.pre_n * own.fillna(0) + K * dz[f"{c}_lg"]) / (dz.pre_n + K)) / dz[f"{c}_lg"]
    # perda de arremessos curtos/longos do ATAQUE adversário (para rebotes defensivos do jogador)
    mz["date"] = mz.game_id.map(gdate); mz["season"] = mz.game_id.map(gseas)
    mz = cum_before(mz, ["team_id"], ["miss_short", "miss_long"])
    ml = mz.groupby(["season", "date"])[["miss_short", "miss_long"]].sum().groupby(level=0).cumsum().groupby(level=0).shift(1)
    mln = mz.groupby(["season", "date"]).size().groupby(level=0).cumsum().groupby(level=0).shift(1)
    ml = ml.div(mln, axis=0).reset_index()
    mz = mz.merge(ml, on=["season", "date"], how="left", suffixes=("", "_lg"))
    for c in ("miss_short", "miss_long"):
        own = mz[f"pre_{c}"] / mz.pre_n.where(mz.pre_n > 0)
        mz[f"rel_{c}"] = ((mz.pre_n * own.fillna(0) + K * mz[f"{c}_lg"]) / (mz.pre_n + K)) / mz[f"{c}_lg"]
    # jogador: dieta de arremessos ANTES do jogo-alvo (temporada até a véspera, encolhida para a temporada anterior / liga).
    # A linha-alvo vem do elenco do jogo (todos que estavam na súmula), não de quem arremessou — sem viés de seleção.
    fz = [f"fga_{z}" for z in Z5]
    pz = pz.sort_values("date")
    post = pz.groupby(["athlete", "season"])[fz].cumsum()
    pz[[f"post_{c}" for c in fz]] = post.to_numpy()
    tg = P.dropna(subset=["athlete"]).drop_duplicates(["game_id", "athlete"])[["game_id", "athlete", "team_id", "season"]].copy()
    tg["date"] = tg.game_id.map(gdate); tg = tg.dropna(subset=["date"]).sort_values("date")
    tg["athlete"] = tg.athlete.astype("int64"); pz["athlete"] = pz.athlete.astype("int64")
    tg = pd.merge_asof(tg, pz[["date", "athlete", "season"] + [f"post_{c}" for c in fz]].rename(columns={"season": "s_prof"}),
                       on="date", by="athlete", direction="backward", allow_exact_matches=False)
    same = tg.s_prof.eq(tg.season)
    for c in fz:
        tg[f"pre_{c}"] = tg[f"post_{c}"].where(same, 0).fillna(0)
    prev = pz.groupby(["athlete", "season"])[fz].sum()
    prev = prev.div(prev.sum(1), axis=0)
    seas_prev = {s: SEAS[i - 1] for i, s in enumerate(SEAS) if i}
    lshare = pz.groupby("season")[fz].sum(); lshare = lshare.div(lshare.sum(1), axis=0)
    pri = np.array([prev.loc[k].to_numpy() if k in prev.index else lshare.loc[s].to_numpy()
                    for k, s in zip(zip(tg.athlete, tg.season.map(seas_prev)), tg.season)])
    tot = tg[[f"pre_{c}" for c in fz]].to_numpy(float); KP = 60.0
    share = (tot + KP * pri) / (tot.sum(1, keepdims=True) + KP)
    for i, z in enumerate(Z5):
        tg[f"sh_{z}"] = share[:, i]
    tg["pre_fga_total"] = tot.sum(1)
    # rebotes defensivos: fração vinda de erros curtos, antes do jogo
    dr = dr.sort_values("date"); dr["athlete"] = dr.athlete.astype("int64")
    dr[["post_s", "post_n"]] = dr.groupby(["athlete", "season"])[["dreb_short", "dreb"]].cumsum().to_numpy()
    tg = pd.merge_asof(tg.sort_values("date"), dr[["date", "athlete", "season", "post_s", "post_n"]].rename(columns={"season": "s_reb"}),
                       on="date", by="athlete", direction="backward", allow_exact_matches=False)
    okr = tg.s_reb.eq(tg.season)
    tg["sh_short"] = (tg.post_s.where(okr, 0).fillna(0) + 20 * 0.62) / (tg.post_n.where(okr, 0).fillna(0) + 20)
    # ================= variáveis do jogador × defesa (todas pré-jogo) =================
    tg["team_id"] = tg.team_id.astype(str)
    tg["opp"] = [away[g] if t == home[g] else home[g] for g, t in zip(tg.game_id, tg.team_id)]
    X = tg.merge(dz[["game_id", "opp"] + [f"rel_{c}" for c in zc]], on=["game_id", "opp"], how="left")
    relpp = {z: X[f"rel_pts_{z}"] for z in Z5}
    lsh = np.array([lshare.loc[s].to_numpy() for s in X.season])
    X["zone_pts"] = sum(X[f"sh_{z}"] * relpp[z] for z in Z5) - 1
    X["zone_pts_net"] = X.zone_pts + 1 - sum(lsh[:, i] * relpp[z] for i, z in enumerate(Z5))
    s3 = X.sh_c3 + X.sh_ab3
    X["zone_3pa"] = (X.sh_c3 * X.rel_fga_c3 + X.sh_ab3 * X.rel_fga_ab3) / s3.where(s3 > 0) - 1
    X["zone_3pa_net"] = X.zone_3pa - ((X.rel_fga_c3 * lsh[:, 3] + X.rel_fga_ab3 * lsh[:, 4]) / (lsh[:, 3] + lsh[:, 4]) - 1)
    X["zone_3pe"] = (X.sh_c3 * X.rel_pts_c3 / X.rel_fga_c3 + X.sh_ab3 * X.rel_pts_ab3 / X.rel_fga_ab3) / s3.where(s3 > 0) - 1
    X = X.merge(mz[["game_id", "team_id", "rel_miss_short", "rel_miss_long"]].rename(columns={"team_id": "opp"}).assign(opp=lambda d: d.opp.astype(str)),
                on=["game_id", "opp"], how="left")
    X["zone_reb"] = X.sh_short * X.rel_miss_short + (1 - X.sh_short) * X.rel_miss_long - 1
    X["zone_reb_net"] = X.zone_reb - (0.62 * X.rel_miss_short + 0.38 * X.rel_miss_long - 1)
    X["nba_player"] = X.athlete.map(a2n); X["nba_game"] = X.game_id.map(gmap)
    F = X[["nba_game", "nba_player", "zone_pts", "zone_pts_net", "zone_3pa", "zone_3pa_net", "zone_3pe", "zone_reb", "zone_reb_net"]]
    F = F.dropna(subset=["nba_game", "nba_player"]).drop_duplicates(["nba_game", "nba_player"])
    F["nba_player"] = F.nba_player.astype("int64")
    F.to_parquet(RO / "a8_zone_features.parquet", index=False)
    return F


def evaluate(F):
    B = pd.read_parquet(RO / "base_full.parquet")
    C = pd.read_parquet(RO / "chain.parquet")
    key = ["game_id", "player_id"]
    Xc = C.merge(B[key + ["dfac_pts", "dfac_reb", "dfac_fg3m", "dfac_fg3a"]], on=key, how="left")
    Xc = Xc.merge(F.rename(columns={"nba_game": "game_id", "nba_player": "player_id"}), on=key, how="left")
    Xc = Xc[Xc.split.isin(["DESENV", "VALID", "TESTE"]) & Xc.v71_mean.notna()].reset_index(drop=True)
    cov = Xc.groupby(["split", "metric"]).zone_pts.apply(lambda s: s.notna().mean()).unstack().round(3)
    print("cobertura das variáveis de zona nas leituras:\n", cov)
    rows = []
    for m, feats in (("pts", {"Concessão por zona (bruta)": ["zone_pts"], "Concessão por zona (líquida do nível geral)": ["zone_pts_net"]}),
                     ("fg3m", {"3PA cedidos por zona (canto/frontal)": ["zone_3pa"], "3PA por zona (líquido)": ["zone_3pa_net"], "Eficiência de 3 cedida por zona": ["zone_3pe"]}),
                     ("reb", {"Rebotes: erros curtos/longos do adversário × perfil do jogador": ["zone_reb"], "Rebotes por zona (líquido)": ["zone_reb_net"]})):
        d = Xc[Xc.metric == m].reset_index(drop=True)
        y = d.actual.to_numpy(float); base = d.v71_mean.to_numpy(float); r = y - base; v = d.v71_mean
        dfac = pd.DataFrame({"dfac": (d["dfac_" + m] - 1) * v})
        cfgs = {"Concessão coletiva (referência que o motor já tem)": dfac}
        for k, cols in feats.items():
            Z = pd.DataFrame({c: d[c].fillna(0) * v for c in cols})
            cfgs[k] = Z
            cfgs[k + " + coletiva"] = pd.concat([dfac, Z], axis=1)
        for target, fit in (("VALID", d.split == "DESENV"), ("TESTE", d.split.isin(["DESENV", "VALID"]))):
            tm = (d.split == target).to_numpy(); fit = fit.to_numpy()
            e0 = np.abs(base[tm] - y[tm]); dts = d.game_date.to_numpy()[tm]
            ref = None
            for name, Z in cfgs.items():
                Zn = Z.astype(float).fillna(0).to_numpy()
                mdl = md.fit_lin(Zn[fit], r[fit], alpha=10.0)
                pr = np.clip(base + md.pred_lin(mdl, Zn) - mdl["b0"], 0, None)
                e1 = np.abs(pr[tm] - y[tm])
                dm = fast_boot_mean(e1 - e0, dts)
                row = dict(metric=m, split=target, config=name, n=int(tm.sum()), mae_v71=e0.mean(), d_mae=dm[0], lo=dm[1], hi=dm[2], pct=100 * dm[0] / e0.mean())
                if name.startswith("Concessão coletiva"):
                    ref = e1
                elif name.endswith("+ coletiva") and ref is not None:
                    di = fast_boot_mean(e1 - ref, dts)
                    row.update(d_inc=di[0], inc_lo=di[1], inc_hi=di[2], pct_inc=100 * di[0] / e0.mean())
                rows.append(row)
    Rz = pd.DataFrame(rows)
    Rz.to_csv(OUT / "a8_zones.csv", index=False)
    pd.set_option("display.width", 250)
    print(Rz.round(4).to_string(index=False))
    return Rz


if __name__ == "__main__":
    F = main() if "--eval-only" not in sys.argv else pd.read_parquet(RO / "a8_zone_features.parquet")
    evaluate(F)
