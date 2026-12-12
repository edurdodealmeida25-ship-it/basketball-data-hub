"""Contagem única × dupla na leitura (Eduardo 12/12): força recalculada sem o ponto da redistribuição (o V7.1 já redistribui quem
está fora no boletim) contra o resultado real. Aproximação: o teto por alerta 'mudaria a seleção' não é desfeito."""
import glob, json, re, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, "ops")
import leitura as LT
import potential as PT
import report_game as rg

day_dir, day, P, T, out = sys.argv[1:6]
p, _ = PT.load(P, T)
names, _ = rg.load_registry()
ctx = LT.Ctx(p, day, names=names, abbr=rg.ABBR)
items = {}
for f in sorted(glob.glob(f"{day_dir}/BDH_{day}_*_LEITURA_*.json"), key=lambda x: re.search(r"(\d{8}T\d{6}Z)", x).group(1)):
    if "MERCADO" in f or "POSESC" in f:
        continue
    for x in json.loads(Path(f).read_text()).get("itens", []):
        items[(x["jogo"], x["jogador"], x["mk"], x["lado"], x["linha"])] = x
q = p[(p.game_date == pd.Timestamp(day)) & (p.mins > 0)]
real = {int(r.player_id): r for r in q.itertuples()}
F = LT.CFG["forca"]
rows = []
for x in items.values():
    pid = x.get("pid") or ctx.pid(x["jogador"], x.get("time"))
    v = None if pid is None or int(pid) not in real else float(sum(getattr(real[int(pid)], c) for c in LT.COMP[x["mk"]]))
    rd = x.get("redist") or {}
    pts_u = x["pontos"]
    tirou = False
    if rd.get("mensuravel") and abs(rd.get("delta_metrica", 0)) >= 0.05 * max(float(x["linha"]), 1):
        if (rd["delta_metrica"] > 0) == (x["lado"] == "Over"):
            pts_u -= 1; tirou = True
    fu = "forte" if pts_u >= F["forte"] else ("moderada" if pts_u >= F["moderada"] else "fraca")
    if x["forca"] == "moderada" and fu == "forte":
        fu = "moderada"   # o teto por alerta não é desfeito
    rows.append(dict(day=day, jogador=x["jogador"], mk=x["mk"], lado=x["lado"], linha=x["linha"], origem=x.get("origem"), forca=x["forca"],
                     forca_unica=fu, tirou_ponto=tirou, chance=(x.get("chance") or 0) / 100 if x.get("chance") is not None else None,
                     chance_redist=rd.get("chance_redistribuida"), bateu=LT._hit(v, x["lado"], float(x["linha"]))))
A = pd.DataFrame(rows)
A.to_csv(out, index=False)
r = A[A.bateu.notna()]
g = lambda k: {a: dict(n=int(len(b)), acertos=int(b.bateu.astype(bool).sum())) for a, b in r.groupby(k)}
c = r[r.chance_redist.notna() & r.chance.notna()]
y = c.bateu.astype(bool).astype(float)
br = dict(n=int(len(c)), acerto=round(float(y.mean()), 3) if len(c) else None, chance_motor=round(float(c.chance.mean()), 3) if len(c) else None,
          chance_redistribuida=round(float(c.chance_redist.mean()), 3) if len(c) else None,
          brier_motor=round(float(((c.chance - y) ** 2).mean()), 4) if len(c) else None,
          brier_redistribuida=round(float(((c.chance_redist - y) ** 2).mean()), 4) if len(c) else None)
print("LEITURA_RESUMO", json.dumps(dict(day=day, apostas=int(len(r)), com_ponto_redistribuicao=int(r.tirou_ponto.sum()), por_forca=g("forca"),
                                         por_forca_unica=g("forca_unica"), chance_redistribuida=br), ensure_ascii=False))
