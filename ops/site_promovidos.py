"""BDH · Site FDH, onda 3 / NBA-03: promovidos a titular (Eduardo 12/12/2026 19:32Z). SEMPRE experimental.

Lê a sombra E1 já gravada na edição (BDH_<d>_<MODO>_SOMBRAE1_<stamp>.csv, T-30/T-15, escalação da NBA) e lista, por jogo, quem é
titular hoje sem ser titular habitual (titular em até 40% dos jogos recentes: o mesmo corte da pós-escalação). Cada item traz:
min_reserva, min_titular e jogos_titular (temporada, cache ESPN de titulares do E1), projecao (V7.1 oficial, minutos do V3),
projecao_e1 (mesmas taxas com os minutos da sombra) e volume {fga, ast, reb} como reserva × como titular.

Nada muda na projeção oficial, na chance, na seleção, na banca ou na múltipla: o E1 segue em sombra até 31/12 com régua
pré-registrada. Sem sombra na edição (manhã, T-60): promovidos = null. Com sombra e ninguém promovido: [].
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ST_REC_MAX = json.loads((HERE / "pos_escalacao.json").read_text(encoding="utf-8"))["titular_novo"]["st_rec_max"]   # 0,4
MK = ("pts", "reb", "ast", "fg3m")
VOL = ("fga", "ast", "reb")


def _r(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if x != x else round(x, d)


def sombra(day_dir, target, stamp):
    """Último SOMBRAE1 do dia até o carimbo da página + 15 min (a sombra grava logo depois do ENXUTO)."""
    import site_campos as SCP
    return SCP._arquivo(day_dir, target, "*", "SOMBRAE1", stamp, "csv")


def historico(p, S, target):
    """{player_id: dict(jogos_titular, min_titular, min_reserva, volume)} na temporada até a véspera. S = titulares (E1)."""
    import pandas as pd
    if S is None or len(S) == 0:
        return {}
    b = p.copy()
    b.columns = b.columns.str.lower()
    b["game_date"] = pd.to_datetime(b.game_date).dt.tz_localize(None).dt.normalize()
    if "minutes_numeric" not in b and "min" in b:
        b["minutes_numeric"] = b["min"].astype(float)
    b = b[(b.minutes_numeric > 0) & (b.game_date < pd.Timestamp(target))]
    if "season_label" in b:
        b = b[b.season_label == b.season_label.max()]
    S = S.copy()
    S["game_date"] = pd.to_datetime(S.game_date).dt.tz_localize(None).dt.normalize()
    b = b.merge(S[["game_date", "team_id", "player_id", "starter"]], on=["game_date", "team_id", "player_id"], how="inner")
    out = {}
    for pid, g in b.groupby("player_id"):
        tit = g.starter.astype(str).str.lower() == "true"
        T, R = g[tit], g[~tit]
        out[int(pid)] = dict(jogos_titular=int(len(T)), jogos_reserva=int(len(R)),
                             min_titular=_r(T.minutes_numeric.mean()) if len(T) else None,
                             min_reserva=_r(R.minutes_numeric.mean()) if len(R) else None,
                             volume={k: dict(reserva=_r(R[k].mean()) if len(R) else None, titular=_r(T[k].mean()) if len(T) else None)
                                     for k in VOL if k in g})
    return out


def aplicar(D, day_dir, target, stamp, players=None, records=None, nomes=None):
    """Grava g["promovidos"] em cada jogo não iniciado. Devolve um resumo."""
    import pandas as pd
    import report_game as rg
    f = sombra(day_dir, target, stamp) if day_dir else None
    jogos = [g for g in D.get("games", []) if not g.get("started")]
    if not f:
        for g in jogos:
            g["promovidos"] = None
        return dict(sombra=None, promovidos=0)
    E = pd.read_csv(f)
    E = E[(E.st >= 0.5) & (E.st_rec <= ST_REC_MAX)]
    p = pd.read_parquet(players) if isinstance(players, (str, Path)) else players
    hist, nm = {}, {}
    if p is not None:
        import site_onda2 as O2
        nm = {v: k[0] for k, v in O2._ids(D, p, nomes).items()}
        if records is None and day_dir:
            records = Path(day_dir).resolve().parents[1]
        try:
            import e1_sombra as E1
            box = p.copy()
            box.columns = box.columns.str.lower()
            if "minutes_numeric" not in box and "min" in box:
                box["minutes_numeric"] = box["min"].astype(float)
            S, _ = E1.starters_by_pid(E1.load_cache(records, target), box)
            hist = historico(p, S, target)
        except Exception as ex:   # noqa: BLE001
            print("::warning::promovidos: histórico de titulares", repr(ex))
    if not nm:
        try:
            nm = dict(nomes or rg.load_registry()[0])
        except Exception:   # noqa: BLE001
            nm = {}
    n = 0
    for g in jogos:
        L = []
        for r in E.itertuples():
            ab = rg.ABBR.get(int(r.team_id))
            if ab not in (g.get("away"), g.get("home")):
                continue
            H = hist.get(int(r.player_id), {})
            L.append(dict(jogador=nm.get(int(r.player_id)), player_id=int(r.player_id), time=ab, experimental=True,
                          escalacao_status=getattr(r, "lineup_status", None), titular_recente=_r(100 * r.st_rec, 0),
                          min_reserva=H.get("min_reserva"), min_titular=H.get("min_titular"), jogos_titular=H.get("jogos_titular"),
                          min_v3=_r(r.v3_min), min_e1=_r(r.e1_min),
                          projecao={m: _r(getattr(r, f"base_{m}", None)) for m in MK},
                          projecao_e1={m: _r(getattr(r, f"e1_{m}", None)) for m in MK},
                          volume=H.get("volume") or {k: dict(reserva=None, titular=None) for k in VOL}))
        g["promovidos"] = sorted(L, key=lambda x: -(x["min_e1"] or 0))
        n += len(L)
    D.setdefault("meta", {})["promovidos"] = dict(
        experimental=True, sombra=Path(f).name, corte_titular_recente=ST_REC_MAX,
        nota="Sombra E1 (até 31/12, régua pré-registrada): projecao = V7.1 oficial; projecao_e1 só experimento. Nada muda na seleção.")
    return dict(sombra=Path(f).name, promovidos=n)
