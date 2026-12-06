"""Pesquisa BDH — histórico do boletim oficial de lesões (fonte gratuita: ak-static.cms.nba.com).
Para cada dia com jogos, baixa o boletim publicado mais próximo ANTES de 17h ET (aprox. T-120 dos jogos de 19h)
e extrai (jogo, time, jogador, status, motivo). Usa o parser da operação (cópia somente leitura).
Saída: research/data/injury_history.csv + injury_history_meta.json (url, horário, hash por dia)."""
import sys, json, hashlib, io
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd, requests
sys.path.insert(0, str(Path(__file__).parent))
import _injury_lib as L

def urls(day):
    for hh, mm in ((5,0),(4,30),(4,0),(3,30),(3,0),(2,30),(1,30),(12+0-12,0)):
        h12 = f"{hh:02d}" if hh else "12"
        ap = "PM"
        yield f"{h12}:{mm:02d}{ap}", f"https://ak-static.cms.nba.com/referee/injury/Injury-Report_{day}_{h12}_{mm:02d}{ap}.pdf"
        if mm == 0:
            yield f"{h12}:00{ap}", f"https://ak-static.cms.nba.com/referee/injury/Injury-Report_{day}_{h12}{ap}.pdf"

def one(day):
    for t, u in urls(day):
        try:
            r = requests.get(u, timeout=12, headers={"User-Agent": "Mozilla/5.0"})
        except requests.RequestException:
            continue
        if r.status_code == 200 and r.content[:4] == b"%PDF":
            try:
                rows = L.parse(r.content)
            except Exception as e:
                return dict(day=day, url=u, time=t, error=str(e)), []
            for x in rows: x["report_day"] = day; x["report_time_et"] = t
            return dict(day=day, url=u, time=t, sha256=hashlib.sha256(r.content).hexdigest(), rows=len(rows)), rows
    return dict(day=day, url=None), []

def main():
    days = sorted(set(sys.argv[1].split(",")))
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "research/data"); out.mkdir(parents=True, exist_ok=True)
    meta, allr = [], []
    with ThreadPoolExecutor(12) as ex:
        for m, rows in ex.map(one, days):
            meta.append(m); allr.extend(rows)
    pd.DataFrame(allr).to_csv(out/"injury_history.csv", index=False)
    (out/"injury_history_meta.json").write_text(json.dumps(meta, indent=1))
    ok = sum(1 for m in meta if m.get("rows"))
    print("dias", len(days), "com boletim", ok, "linhas", len(allr))

if __name__ == "__main__":
    main()
