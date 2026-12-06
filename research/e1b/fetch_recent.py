"""Titulares realizados (ESPN, resumo do jogo) para as datas depois do fim do play-by-play da pesquisa (01/12/2026).
Saída: CSV no formato da cache da sombra (ops/e1_sombra.CACHE_COLS)."""
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ops"))
import e1_sombra as S  # noqa: E402

d0, d1, out = date.fromisoformat(sys.argv[1]), date.fromisoformat(sys.argv[2]), Path(sys.argv[3])
rows = []
for i in range((d1 - d0).days + 1):
    d = d0 + timedelta(i)
    try:
        evs = S.day_events(d)
    except Exception as e:  # noqa: BLE001
        print(d, "falhou", e); continue
    if not evs:
        print(d, "sem jogos encerrados" if evs is None else "sem jogos"); continue
    with ThreadPoolExecutor(8) as ex:
        r = [x for y in ex.map(S.game_rows, evs) for x in y]
    print(d, len(evs), "jogos", len(r), "linhas"); rows += r
out.parent.mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows, columns=S.CACHE_COLS).to_csv(out, index=False)
