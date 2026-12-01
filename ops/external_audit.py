"""BDH — auditoria de referências externas (pedido do Eduardo, 30/11 20h48 Brasília).

Dicas de terceiros (ex.: M.C. Analytics) são gravadas ANTES do primeiro jogo em `external_picks/<data>_<FONTE>.csv`
e conferidas depois com o resultado real, ao lado das nossas seleções da mesma rodada. Nunca entram no modelo.

Regra (as dicas não trazem linha):
  - "watch"/"like" = esperar jogo acima do normal → acerto se o valor real ≥ média do jogador na temporada ANTES do jogo;
  - "avoid" = esperar jogo abaixo do normal → acerto se o valor real < essa média;
  - "over"/"under" com coluna `line` (tabelas com linha, ex.: Projections vs Odds) → acerto se passou/ficou abaixo da linha;
  - métrica vazia = pontos; jogador "*" = todos do time com ≥ 20 min/jogo (ex.: "props de rebote dos Wizards");
  - quem não jogou fica fora da conta ("não jogou").
Nossas seleções: a melhor linha (best=True) do último registro gerado antes do início do jogo; acerto se bateu a linha.

Uso: python ops/external_audit.py --players P --teams T --date AAAA-MM-DD --picks-dir external_picks --reports records/reports/<data> --out <pasta>
"""
import argparse
import glob
import html
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import matchup as M  # noqa: E402

ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
ABBR = dict(zip(range(1610612737, 1610612767),
                "ATL BOS CLE NOP CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHX POR SAC SAS OKC TOR UTA MEM WAS DET CHA".split()))
AB2ID = {v: k for k, v in ABBR.items()}


def season_avgs(p_before, pid, tid=None):
    v = p_before[p_before.player_id == pid]
    if len(v):
        last_season = v.season.max()
        v = v[v.season == last_season]
    v = v[v.mins > 0]
    return v, (v[["pts", "reb", "ast", "fg3m", "mins"]].mean() if len(v) else None)


def audit_external(picks, p_day, p_before, names):
    key = {M._norm(n): pid for pid, n in names.items()}
    rows = []
    for x in picks.itertuples():
        metric = x.metric if isinstance(x.metric, str) and x.metric in ML else "pts"
        tid = AB2ID.get(str(x.team))
        if str(x.player) == "*":
            cur = p_before[p_before.season == p_before.season.max()].sort_values("game_date")
            last = cur.groupby("player_id").tail(1)
            cands = []
            for pid in last[last.team_id == tid].player_id.unique():   # elenco atual: último jogo pelo time
                _, a = season_avgs(p_before, pid)
                if a is not None and a["mins"] >= 20:
                    cands.append(int(pid))
        else:
            pid = key.get(M._norm(x.player))
            cands = [pid] if pid else []
            if not cands:
                rows.append(dict(game=x.game, player=x.player, stance=x.stance, metric=metric, result="nome não encontrado"))
                continue
        for pid in cands:
            _, a = season_avgs(p_before, pid)
            d = p_day[(p_day.player_id == pid) & (p_day.mins > 0)]
            base = dict(game=x.game, player=names.get(pid, x.player), group=None if str(x.player) != "*" else x.note, stance=x.stance, metric=metric,
                        season_avg=None if a is None else round(float(a[metric]), 2))
            if d.empty or a is None:
                rows.append(dict(base, result="não jogou"))
                continue
            val = float(d[metric].iloc[0])
            line = getattr(x, "line", None)
            if x.stance in ("over", "under") and line is not None and pd.notna(line):   # dica com linha (ex.: tabela Projections vs Odds)
                base["line"] = float(line)
                hit = val > float(line) if x.stance == "over" else val < float(line)
            else:
                hit = val >= a[metric] if x.stance in ("watch", "like", "over") else val < a[metric]
            rows.append(dict(base, actual=val, result="acerto" if hit else "erro"))
    return pd.DataFrame(rows)


def audit_ours(reports_dir, date, p_day):
    files = sorted(glob.glob(str(Path(reports_dir) / f"BDH_{date}_*_SELECOES_*.csv")))
    if not files:
        return pd.DataFrame()
    s = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in files], ignore_index=True)
    s = s[s.best.astype(str) == "True"]
    s["gen"] = pd.to_datetime(s.generated_at_utc, utc=True)
    s["start"] = pd.to_datetime(s.start_utc, utc=True)
    s = s[s.gen < s.start].sort_values("gen").groupby(["game_id", "player_id", "metric"]).tail(1)
    rows = []
    for x in s.itertuples():
        d = p_day[(p_day.player_id == int(x.player_id)) & (p_day.mins > 0)]
        base = dict(game=x.game, player=x.player, metric=x.metric, side=x.side, line=x.line, odd_teorica=x.odd_min, prob=x.chance, mode=x.mode)
        if d.empty:
            rows.append(dict(base, result="não jogou"))
            continue
        val = float(d[x.metric].iloc[0])
        hit = val > x.line if x.side == "Over" else val < x.line
        rows.append(dict(base, actual=val, result="acerto" if hit else "erro"))
    return pd.DataFrame(rows)


def rate(df):
    if df is None or not len(df) or "result" not in df.columns:
        return (0, 0)
    v = df[df.result.isin(["acerto", "erro"])]
    return (int((v.result == "acerto").sum()), len(v))


def page(date, ext, ours, source):
    e = lambda x: html.escape(str(x))
    ke, ne = rate(ext)
    ko, no = rate(ours)
    def tab(df, cols):
        if df.empty:
            return "<p>Nada a conferir.</p>"
        return ("<table><tr>" + "".join(f"<th>{e(c)}</th>" for c in cols) + "</tr>"
                + "".join("<tr>" + "".join(f"<td>{e('' if pd.isna(r.get(c)) else r.get(c))}</td>" for c in cols) + "</tr>" for r in df.to_dict("records")) + "</table>")
    pct = lambda k, n: f"{k}/{n} ({round(100 * k / n)}%)" if n else "—"
    return (f"<meta charset='utf-8'><title>BDH {date} referência externa</title><style>body{{font:14px system-ui;margin:16px;max-width:860px}}"
            "table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid #ddd;padding:3px 5px;text-align:left}</style>"
            f"<h1>Referência externa × nosso modelo — {date}</h1>"
            f"<p><b>{e(source)}:</b> {pct(ke, ne)} &nbsp;·&nbsp; <b>Nossas seleções:</b> {pct(ko, no)}</p>"
            "<p style='color:#666'>Dicas externas não trazem linha: ‘observar’ acerta se o jogador ficou na média da temporada ou acima; ‘evitar’, se ficou abaixo. "
            "Nossas seleções acertam se bateram a linha registrada antes do jogo. As duas medidas não são equivalentes; o acumulado de várias rodadas é o que conta. "
            "Nada disso entra no modelo.</p>"
            f"<h2>{e(source)}</h2>{tab(ext, ['game', 'player', 'group', 'stance', 'metric', 'season_avg', 'actual', 'result'])}"
            f"<h2>Nossas seleções</h2>{tab(ours, ['game', 'player', 'metric', 'side', 'line', 'odd_teorica', 'actual', 'result'])}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--date", required=True); ap.add_argument("--picks-dir", nargs="+", required=True)
    ap.add_argument("--reports", required=True); ap.add_argument("--out", required=True)
    z = ap.parse_args()
    files = [f for d in z.picks_dir for f in sorted(glob.glob(str(Path(d) / f"{z.date}_*.csv")))]
    if not files:
        print(json.dumps(dict(external_audit="sem dicas externas gravadas para a data")))
        return
    praw, traw = pd.read_parquet(z.players), pd.read_parquet(z.teams)
    day = pd.Timestamp(z.date)
    p_all, _ = M.prep(praw, traw, day + pd.Timedelta(days=1))
    p_day, p_before = p_all[p_all.game_date == day], p_all[p_all.game_date < day]
    if p_day.empty:
        print(json.dumps(dict(external_audit="resultados do dia ainda não estão na base")))
        return
    import matchup_report as R
    names = R.load_names()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    ours = audit_ours(z.reports, z.date, p_day)
    for f in files:
        picks = pd.read_csv(f)
        source = str(picks.source.iloc[0])
        tag = Path(f).stem.split("_", 1)[1]
        ext = audit_external(picks, p_day, p_before, names)
        ext.insert(0, "source", source)
        ext.to_csv(out / f"BDH_{z.date}_EXTERNAL_AUDIT_{tag}.csv", index=False)
        (out / f"BDH_{z.date}_EXTERNAL_AUDIT_{tag}.html").write_text(page(z.date, ext, ours, source), encoding="utf-8")
        print(json.dumps(dict(source=source, external=rate(ext), ours=rate(ours))))
    if len(ours):
        ours.to_csv(out / f"BDH_{z.date}_OUR_SELECTIONS_AUDIT.csv", index=False)


if __name__ == "__main__":
    main()
