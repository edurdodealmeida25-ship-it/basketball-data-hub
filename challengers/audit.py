"""BDH V7 experimental — auditoria de participação.

Reconstrói, para cada jogo, o conjunto de jogadores que o V3 projetaria (10+ jogos na temporada,
último time observado = time do jogo) e marca quem não entrou em quadra. Só usa o histórico
anterior a cada jogo para definir o conjunto; o desfecho (jogou / não jogou) é a auditoria.
"""
import numpy as np
import pandas as pd

LAM3 = 0.5 ** (1 / 3)


def v3_projection_set(p, t, min_games=10):
    p = p[p.minutes_numeric > 0].sort_values(["player_id", "game_date", "game_id"])
    sched = {k: (v.game_date.to_numpy(), v.game_id.to_numpy()) for k, v in t.sort_values("game_date").groupby(["team_id", "season_label"])}
    rows = []
    for (pid, season), g in p.groupby(["player_id", "season_label"]):
        dates, teams, mins, gids = g.game_date.to_numpy(), g.team_id.to_numpy(), g.minutes_numeric.to_numpy(), g.game_id.to_numpy()
        num = den = 0.0
        for k in range(len(g)):
            num, den = num * LAM3 + mins[k], den * LAM3 + 1
            if k + 1 < min_games:
                continue
            sd, sg = sched[(teams[k], season)]
            lo = np.searchsorted(sd, dates[k], side="right")
            nxt = dates[k + 1] if k + 1 < len(g) else None
            hi = len(sd) if nxt is None else np.searchsorted(sd, nxt, side="left")
            for c, j in enumerate(range(lo, hi)):          # jogos do time em que foi projetado e não jogou
                rows.append((sg[j], pid, teams[k], season, c, num / den, False))
            if nxt is not None and teams[k + 1] == teams[k]:
                rows.append((gids[k + 1], pid, teams[k], season, hi - lo, num / den, True))
    return pd.DataFrame(rows, columns=["game_id", "player_id", "team_id", "season_label", "c_miss", "v3_min_proj", "played"])


def summarize(A):
    A = A.assign(faixa_min=pd.cut(A.v3_min_proj, [0, 12, 20, 28, 48], labels=["<12", "12-20", "20-28", "28+"]),
                 ausencia=pd.cut(A.c_miss, [-1, 0, 1, 2, 4, 9, 999], labels=["0", "1", "2", "3-4", "5-9", "10+"]))
    out = []
    for seg in ("faixa_min", "ausencia"):
        g = A.groupby(["season_label", seg], observed=True)
        d = g.agg(projetados=("played", "size"), nao_jogaram=("played", lambda x: int((~x).sum())), taxa_dnp=("played", lambda x: float(1 - x.mean())),
                  minutos_fantasma=("v3_min_proj", lambda x: float(x[~A.loc[x.index, "played"]].sum()))).reset_index().rename(columns={seg: "nivel"})
        d.insert(1, "corte", seg)
        out.append(d)
    tot = A.groupby("season_label").agg(projetados=("played", "size"), nao_jogaram=("played", lambda x: int((~x).sum())), taxa_dnp=("played", lambda x: float(1 - x.mean())),
                                        minutos_fantasma=("v3_min_proj", lambda x: float(x[~A.loc[x.index, "played"]].sum()))).reset_index()
    tot.insert(1, "corte", "total"); tot.insert(2, "nivel", "todos")
    per_game = A.groupby(["season_label", "game_id", "team_id"]).apply(lambda x: x.v3_min_proj[~x.played].sum(), include_groups=False).groupby("season_label").mean()
    tot["min_fantasma_por_time_jogo"] = tot.season_label.map(per_game)
    return pd.concat([tot] + out, ignore_index=True)
