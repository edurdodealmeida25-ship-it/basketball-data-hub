"""Piloto de tracking — fase 2 (09/12): das páginas públicas que responderam com tabela, verificar se o DADO é coletável e se confere
com o box do BDH. Poucas requisições (≤ 8), só páginas permitidas pelo robots.txt; lê os termos de uso antes de qualquer conclusão.
Saída: research/tracking/out/FASE2_<stamp>.json"""
import io
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0 (BDH piloto; pesquisa; baixo volume)"}
OUT = Path(__file__).resolve().parent / "out"


def get(u):
    r = requests.get(u, headers=UA, timeout=30)
    time.sleep(2)
    return r


def terms(u):
    try:
        r = get(u)
        txt = re.sub(r"<[^>]+>", " ", r.text)
        txt = re.sub(r"\s+", " ", txt)
        hits = []
        for kw in ("scrap", "automat", "crawl", "robot", "commercial", "redistribut", "personal use", "reproduc", "data mining", "API"):
            for m in re.finditer(kw, txt, flags=re.I):
                hits.append(txt[max(0, m.start() - 160): m.end() + 160])
                break
        return dict(url=u, http=r.status_code, trechos=hits[:10])
    except Exception as ex:   # noqa: BLE001
        return dict(url=u, erro=repr(ex)[:200])


def tables(u, n=2):
    try:
        r = get(u)
        ts = pd.read_html(io.StringIO(r.text))
        return r, [dict(linhas=len(t), colunas=[str(c) for c in t.columns][:40], amostra=t.head(3).astype(str).values.tolist()) for t in ts[:n]], ts
    except Exception as ex:   # noqa: BLE001
        return None, [dict(erro=repr(ex)[:200])], []


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    R = {}
    R["termos_nbahouse"] = terms("https://nbahouse.net/terms")
    R["termos_courtsketch"] = [terms("https://courtsketch.com/terms"), terms("https://courtsketch.com/about")]
    R["termos_statyx"] = terms("https://statyx.io/terms-of-service")
    _, R["nbahouse_jogador"], ts = tables("https://nbahouse.net/trae-young", 4)
    _, R["nbahouse_tracking"], _ = tables("https://nbahouse.net/tracking", 1)
    _, R["courtsketch_tracking_pbp"], _ = tables("https://courtsketch.com/tracking-pbp", 1)
    # validação: log do jogador na NBA House × box do BDH (Trae Young = 1629027)
    box = Path("data/processed/players_regular.parquet")
    if ts and box.exists():
        b = pd.read_parquet(box)
        b = b[b.player_id == 1629027]
        val = []
        for t in ts:
            cols = [str(c).lower() for c in t.columns]
            if not any("ast" in c for c in cols) or not any("date" in c or "data" in c for c in cols):
                continue
            t.columns = cols
            dc = next(c for c in cols if "date" in c or "data" in c)
            ac = next(c for c in cols if c in ("ast", "assists") or c.startswith("ast"))
            t["_d"] = pd.to_datetime(t[dc], errors="coerce")
            m = t.dropna(subset=["_d"]).merge(b.assign(_d=pd.to_datetime(b.game_date)), on="_d", how="inner")
            if len(m):
                val.append(dict(tabela_colunas=cols[:30], casados=int(len(m)),
                                ast_igual=round(float((pd.to_numeric(m[ac], errors="coerce") == m.ast).mean()), 3)))
        R["validacao_box_trae_young"] = val or "nenhuma tabela com data e AST casou com o box"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (OUT / f"FASE2_{stamp}.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(R, ensure_ascii=False, default=str)[:6000])


if __name__ == "__main__":
    sys.exit(main())
