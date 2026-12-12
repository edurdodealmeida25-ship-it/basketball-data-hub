"""Resumo da demonstração pós-escalação: casos por tipo e como terminaram (uma rodada: descritivo, não valida)."""
import glob
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, "ops")
import leitura as LT  # noqa: E402
import potential as PT  # noqa: E402

out, day, players, teams = sys.argv[1:5]
items = {}
pages = sorted(glob.glob(f"{out}/BDH_{day}_POSESC_ENXUTO_*.html"))
tipos_por_pagina = {}
for f in pages:
    D, _, _ = LT.read_D(Path(f).read_text(encoding="utf-8"))
    c = Counter()
    for g in D["games"]:
        if g.get("started"):
            continue
        c["titular_novo"] += sum(1 for x in (g.get("escalacao") or {}).get("ganham_minutos", []) if "titular hoje" in x["motivo"])
        for p in g["picks"]:
            me = p.get("mudou_escalacao")
            if p.get("nova_por_escalacao"):
                c["nova"] += 1
            elif me:
                c[me["efeito"]] += 1
    tipos_por_pagina[Path(f).name] = dict(c)
for f in sorted(glob.glob(f"{out}/BDH_{day}_POSESC_REGISTRO_*.json")):
    for x in json.loads(Path(f).read_text(encoding="utf-8"))["itens"]:
        items[(x["jogo"], x["jogador"], x["mk"], x["lado"], x["linha"])] = x
p, _ = PT.load(players, teams)
q = p[(p.game_date == pd.Timestamp(day)) & (p.mins > 0)]
real = {int(r.player_id): r for r in q.itertuples()}
rows = []
for x in items.values():
    r = real.get(int(x["pid"])) if x.get("pid") else None
    v = None if r is None else float(sum(getattr(r, c) for c in LT.COMP[x["mk"]]))
    rows.append(dict(x, real=v, min_real=None if r is None else float(r.mins), bateu=LT._hit(v, x["lado"], x["linha"]) if v is not None else None))
R = pd.DataFrame(rows)
R.to_csv(f"{out}/casos_{day}.csv", index=False)
res = dict(dia=day, paginas=tipos_por_pagina,
           por_efeito={k: dict(n=int(len(v)), resolvidas=int(v.bateu.notna().sum()), acertos=int(v.bateu.fillna(False).astype(bool).sum()))
                       for k, v in R.groupby(R.efeito.fillna("nova"))} if len(R) else {},
           erro_minutos=dict(antes=round(float((R.minutos_antes - R.min_real).abs().mean()), 2), depois=round(float((R.minutos_depois - R.min_real).abs().mean()), 2),
                             n=int(R.min_real.notna().sum())) if len(R) and R.min_real.notna().any() else None,
           aviso="Uma rodada: descritivo, NÃO valida.")
Path(f"{out}/RESUMO_{day}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1))
