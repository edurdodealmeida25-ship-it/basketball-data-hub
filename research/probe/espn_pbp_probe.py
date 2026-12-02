"""Sonda: o play-by-play da ESPN traz coordenadas de arremesso e tipos de jogada suficientes para medir
pontos/arremessos cedidos por zona e rebotes por zona do arremesso errado? Só leitura; grava um resumo."""
import json, sys, urllib.request, collections, math
from pathlib import Path
ids = sys.argv[1:] or ["401910075", "401910074", "401910070"]
out = {}
for gid in ids:
    u = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={gid}"
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
    except Exception as e:
        out[gid] = {"erro": repr(e)}; continue
    plays = d.get("plays", [])
    shots = [p for p in plays if p.get("shootingPlay")]
    coords = [p.get("coordinate") for p in shots if p.get("coordinate")]
    valid = [c for c in coords if c and abs(c.get("x", -1e9)) < 1e6 and c.get("x", -1) >= 0]
    types = collections.Counter(p.get("type", {}).get("text") for p in plays)
    reb = [p for p in plays if "rebound" in (p.get("type", {}).get("text") or "").lower()]
    # zona simples pela distância ao aro (cesta em x=25, y≈0 ou 94; ESPN usa meia-quadra 0–50 × 0–47)
    def dist(c):
        return math.hypot(c["x"] - 25, c["y"] - 0)
    zones = collections.Counter("garrafão(<8ft)" if dist(c) < 8 else "média" if dist(c) < 22 else "3pt" for c in valid)
    out[gid] = dict(jogadas=len(plays), arremessos=len(shots), com_coordenada=len(coords), coordenada_valida=len(valid),
                    rebotes=len(reb), exemplo_arremesso=shots[0] if shots else None, exemplo_rebote=reb[0] if reb else None,
                    zonas=dict(zones), tipos_top=types.most_common(25))
Path("research/probe/espn_pbp_probe.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
print(json.dumps({k: {kk: v for kk, v in x.items() if kk in ("jogadas", "arremessos", "com_coordenada", "coordenada_valida", "rebotes", "zonas", "erro")} for k, x in out.items()}, indent=1))
