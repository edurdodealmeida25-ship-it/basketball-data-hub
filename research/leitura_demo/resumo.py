"""Resumo da demonstração: o que a leitura produziu e como as apostas de 10/12 terminaram por força da leitura.
Só descritivo (uma rodada): NÃO é validação. Registro: a última edição pré-jogo de cada jogo."""
import glob
import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, "ops")
import leitura as LT  # noqa: E402
import potential as PT  # noqa: E402
import report_game as rg  # noqa: E402

day_dir, day, players, teams, out = sys.argv[1:6]
items, combos = {}, {}
for f in sorted(glob.glob(f"{day_dir}/BDH_{day}_T60_ENXUTO_*.html")):
    D, _, _ = LT.read_D(Path(f).read_text(encoding="utf-8"))
    for g in D["games"]:
        if g.get("started"):
            continue
        for p in g["picks"]:
            if "leitura" in p:
                items[(g["id"], p["n"], p["m"], p["side"], p["line"])] = dict(jogo=f"{g['away']}@{g['home']}", t=p.get("t"), origem=p.get("origem"),
                                                                            prob=p.get("prob"), odd=p.get("odd"), le=p["leitura"], red=p.get("redist"))
        combos[g["id"]] = g.get("combinadas", [])
p, _ = PT.load(players, teams)
p = p[p.game_date == pd.Timestamp(day)]
names, _ = rg.load_registry()
inv = {}
for k, v in names.items():
    inv.setdefault(v, []).append(k)
real = {}
for r in p.itertuples():
    real[int(r.player_id)] = r
rows = []
for (gid, n, m, side, line), x in items.items():
    ids = inv.get(n, [])
    r = real.get(ids[0]) if len(ids) == 1 else None
    v = None if r is None or not r.mins else sum(getattr(r, c) for c in LT.COMP[m])
    hit = None if v is None or v == line else ((v > line) if side == "Over" else (v < line))
    rows.append(dict(jogo=x["jogo"], jogador=n, mk=m, lado=side, linha=line, origem=x["origem"], chance=x["prob"], odd=x["odd"], forca=x["le"]["forca"],
                     pontos=x["le"]["pontos"], redist=bool(x["red"] and x["red"].get("mensuravel")),
                     delta=(x["red"] or {}).get("delta_metrica"), chance_redist=(x["red"] or {}).get("chance_redistribuida"), real=v, bateu=hit))
R = pd.DataFrame(rows)
R.to_csv(f"{out}/apostas_{day}.csv", index=False)
cb = []
for gid, L in combos.items():
    for c in L:
        a, b = c["pernas"]
        hits = []
        for leg in (a, b):
            ids = inv.get(leg["jogador"], [])
            r = real.get(ids[0]) if len(ids) == 1 else None
            v = None if r is None or not r.mins else sum(getattr(r, k) for k in LT.COMP[leg["mk"]])
            hits.append(None if v is None or v == leg["linha"] else ((v > leg["linha"]) if leg["lado"] == "Over" else (v < leg["linha"])))
        if None in hits:
            continue
        y = float(hits[0] and hits[1])
        cb.append(dict(ind=c["chance_independente"], conj=c["chance_conjunta"], n=c["n_juntos"], y=y))
C = pd.DataFrame(cb)
res = dict(dia=day, apostas=len(R), por_forca={k: dict(n=int(len(v)), resolvidas=int(v.bateu.notna().sum()), acertos=int(v.bateu.fillna(False).sum()))
                                            for k, v in R.groupby("forca")},
           por_origem={k: int(len(v)) for k, v in R.groupby("origem")}, com_redistribuicao=int(R.redist.sum()),
           combinadas=dict(n=int(len(C)), brier_independente=round(float(((C.ind - C.y) ** 2).mean()), 4) if len(C) else None,
                           brier_conjunta=round(float(((C.conj - C.y) ** 2).mean()), 4) if len(C) else None,
                           acerto_real=round(float(C.y.mean()), 3) if len(C) else None,
                           media_ind=round(float(C.ind.mean()), 3) if len(C) else None, media_conj=round(float(C.conj.mean()), 3) if len(C) else None),
           aviso="Uma rodada só: descritivo, NÃO valida nem refuta a leitura.")
Path(f"{out}/RESUMO_{day}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1))
