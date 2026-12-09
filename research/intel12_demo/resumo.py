"""Resumo da demonstração INTEL-1.2 (reconstrução): página gerada, contagens de zonas/agenda/Radar e auditoria, para o PR."""
import gzip
import json
import shutil
import sys
from pathlib import Path

book, day, d, out = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
# só os arquivos DESTA reconstrução (a pasta copiada também tem as edições prospectivas do dia)
stamp = json.loads(Path("/tmp/pre.json").read_text().strip().splitlines()[-1])["intel"].split("_INTEL_")[1].split(".")[0]
pages = sorted(day.glob(f"BDH_{d}_T60_INTEL_{stamp}.html"))
if pages:
    shutil.copy(pages[-1], out / ("DEMO_" + pages[-1].name))
packs = sorted(day.glob(f"BDH_{d}_T60_INTEL_PACOTE_ESPORTE_{stamp}.json"))
doc = json.load(gzip.open(day / f"BDH_{d}_T60_INTEL_{stamp}.json.gz", "rt"))
R = dict(kind=doc.get("kind"), protocol=doc["protocol"], zonas=doc["sources"].get("zonas"), jogos=len(doc["games"]))
n = dict(jogadores=0, com_perfil_zonas=0, com_compat=0, metricas=0, com_agenda=0, mercado=0, exec=0, excluidas=0, retiradas=0)
ex = []
for gm in doc["games"]:
    for pl in gm["players"]:
        n["jogadores"] += 1
        z = pl.get("zonas") or {}
        n["com_perfil_zonas"] += bool((z.get("perfil") or {}).get("zonas"))
        n["com_compat"] += bool(z.get("compat"))
        for m, x in (pl.get("metrics") or {}).items():
            n["metricas"] += 1
            n["com_agenda"] += bool((x.get("agenda") or {}).get("L5_var") is not None)
            mk = x.get("market") or {}
            if mk.get("available"):
                n["mercado"] += 1
                n["excluidas"] += mk.get("n_excluded") or 0
                for z in mk.get("ladder", []):
                    for e in (z.get("excl_over") or []) + (z.get("excl_under") or []):
                        mot = e["motivo"].split(" (")[0]
                        n.setdefault("motivos", {})[mot] = n.setdefault("motivos", {}).get(mot, 0) + 1
                n.setdefault("estado_oferta", {})[mk.get("offer_state", "")[:40]] = n.setdefault("estado_oferta", {}).get(mk.get("offer_state", "")[:40], 0) + 1
                n["retiradas"] += str(mk.get("offer_state", "")).startswith("retirada")
                n["exec"] += any(sv.get("exec_odd") for sv in (mk.get("sides") or {}).values())
        if z.get("compat") and len(ex) < 6 and pl.get("metrics", {}).get("pts"):
            ex.append(dict(jogador=pl["n"], compat=z["compat"]["txt"], agenda=(pl["metrics"]["pts"].get("agenda") or {}).get("txt")))
R["contagens"] = n
R["exemplos"] = ex
R["defesas"] = {gm["an"] + "@" + gm["hn"]: {t: [(v["lbl"], v["leitura"], [j["n"] for j in v["jogadores"]]) for v in (tm.get("defesa_zonas") or {}).get("vulneraveis", [])]
                                         for t, tm in gm["teams"].items()} for gm in doc["games"]}
aud = sorted(book.glob(f"{d}/AUDITORIA_*.json"))
if aud:
    a = json.loads(aud[-1].read_text())
    R["auditoria"] = {k: a["summary"].get(k) for k in ("geral", "reconstruído (à parte)", "economico_executavel", "clv_linha", "casos_independentes") if k in a["summary"]}
R["pacote_esporte_kb"] = round(packs[-1].stat().st_size / 1024) if packs else None
(out / "RESUMO.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str))
print(json.dumps(R, ensure_ascii=False, default=str)[:3000])
