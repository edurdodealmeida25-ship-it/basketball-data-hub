"""Base sintética no esquema da billmill (só para testes; nenhum número daqui vai para relatório).

Liga pequena com perfis plantados (armador, arremessador, pivô, ala) e defesas com fraquezas
plantadas por perfil, para conferir que o fator por perfil recupera o efeito sem vazar o futuro."""
import numpy as np
import pandas as pd

ROLES = dict(
    armador=dict(min=32, tsa=0.55, ast=0.28, reb=0.13, fg3a_sh=0.40, oreb_sh=0.10, stl=0.045, blk=0.01, usg=0.27),
    arremessador=dict(min=28, tsa=0.45, ast=0.08, reb=0.14, fg3a_sh=0.65, oreb_sh=0.10, stl=0.03, blk=0.01, usg=0.21),
    pivo=dict(min=27, tsa=0.42, ast=0.07, reb=0.38, fg3a_sh=0.05, oreb_sh=0.33, stl=0.02, blk=0.07, usg=0.20),
    ala=dict(min=24, tsa=0.40, ast=0.09, reb=0.20, fg3a_sh=0.35, oreb_sh=0.18, stl=0.03, blk=0.02, usg=0.18),
)
TEAM0 = 1610612737


def make(n_teams=8, seasons=("2023-24", "2024-25", "2025-26", "2026-27"), rounds=6, seed=7, weak=None):
    """weak: {time_idx: (perfil, componente, multiplicador)} — fraqueza plantada da defesa."""
    rng = np.random.default_rng(seed)
    weak = weak if weak is not None else {0: ("armador", "ast", 1.35), 1: ("pivo", "reb", 1.30), 2: ("arremessador", "fg3a", 1.30)}
    teams = [TEAM0 + i for i in range(n_teams)]
    roster = {}
    pid = 1000
    for t in teams:
        roster[t] = []
        for role in ["armador", "arremessador", "pivo", "ala", "ala", "armador", "pivo", "ala"]:
            roster[t].append((pid, role, rng.normal(1.0, 0.08)))
            pid += 1
    P, T = [], []
    gid = 1
    for si, season in enumerate(seasons):
        day = pd.Timestamp(f"{2023 + si}-10-25")
        for _ in range(rounds):
            order = rng.permutation(teams)
            for r in range(n_teams - 1):          # rodízio: cada time enfrenta todos
                rot = [order[0]] + list(np.roll(order[1:], r))          # método do círculo
                pairs = [(rot[i], rot[n_teams - 1 - i]) for i in range(n_teams // 2)]
                for h, a in pairs:
                    g = f"{gid:010d}"; gid += 1
                    pace = rng.normal(99, 3)
                    tot = {}
                    for team, opp, home in ((h, a, 1), (a, h, 0)):
                        oi = teams.index(opp)
                        acc = dict(pts=0, reb=0, ast=0, fg3m=0, fg3a=0, fta=0, oreb=0, fga=0)
                        for p_, role, skill in roster[team]:
                            R = ROLES[role]
                            mn = float(np.clip(rng.normal(R["min"], 4), 4, 44))
                            mult = {}
                            if oi in weak and weak[oi][0] == role:
                                mult[weak[oi][1]] = weak[oi][2]
                            tsa = rng.poisson(mn * R["tsa"] * skill)
                            fta = rng.binomial(tsa, 0.2)
                            fga = int(round(tsa - 0.44 * fta))
                            fg3a = rng.binomial(max(fga, 0), min(R["fg3a_sh"] * mult.get("fg3a", 1), 0.95))
                            fg3m = rng.binomial(fg3a, 0.36)
                            fg2m = rng.binomial(max(fga - fg3a, 0), 0.52)
                            ftm = rng.binomial(fta, 0.78)
                            reb = rng.poisson(mn * R["reb"] * mult.get("reb", 1))
                            oreb = rng.binomial(reb, R["oreb_sh"])
                            ast = rng.poisson(mn * R["ast"] * mult.get("ast", 1))
                            row = dict(game_id=g, team_id=team, opp_team_id=opp, player_id=p_, game_date=day, season_label=season,
                                       home=home, minutes_numeric=mn, fgm=fg2m + fg3m, fga=fga, fg3m=fg3m, fg3a=fg3a, ftm=ftm, fta=fta,
                                       pts=2 * fg2m + 3 * fg3m + ftm, reb=reb, oreb=oreb, dreb=reb - oreb, ast=ast,
                                       stl=rng.poisson(mn * R["stl"]), blk=rng.poisson(mn * R["blk"]), tov=rng.poisson(mn * 0.06),
                                       usg_pct=R["usg"] * skill, pf=rng.poisson(2), plus_minus=0)
                            P.append(row)
                            for k in acc:
                                acc[k] += row[k]
                        tot[team] = acc
                    for team, opp, home in ((h, a, 1), (a, h, 0)):
                        T.append(dict(game_id=g, team_id=team, opp_team_id=opp, game_date=day, season_label=season, home=home,
                                      pace=pace, poss=pace, net_rating=(tot[team]["pts"] - tot[opp]["pts"]) / pace * 100, **tot[team]))
                day = day + pd.Timedelta(days=2)
    return pd.DataFrame(P), pd.DataFrame(T)
