"""BDH · Edição pós-jogo para o site FDH (NBA-12; Eduardo 12/12/2026 19:32Z). Só auditoria.

Na manhã seguinte, pega a última página de decisão da rodada (manhã/T-60/T-30; a pós-escalação é só informação) e grava uma cópia
com nome próprio, BDH_<d>_POSJOGO_ENXUTO_<stamp>.html, meta.edicao "posjogo" e meta.camada "auditoria", para que nunca seja lida
como a decisão do dia. Cada aposta recebe `posjogo`:
  previsto   {min, fga, pts, reb, ast, fg3m}  (minutos e projeções V3 que a página mostrava; fga = FGA por minuto na temporada × min)
  realizado  {min, fga, pts, reb, ast, fg3m, pf, titular}
  valor, resultado (ganhou | perdeu | devolvida | anulada), origem_erro (só quando perdeu) e detalhe.
Cada jogo recebe `placar` {away, home, margem}.

origem_erro: regra FIXA, aplicada nesta ordem, e só conta o que pesou CONTRA o lado da aposta (Over/Under):
  1 lesao                saiu cedo: menos da metade dos minutos previstos, sem 5 faltas e sem placar elástico;
  2 faltas               5 ou mais faltas e menos minutos que o previsto (Over);
  3 blowout              margem final ≥ 20 e minutos abaixo do previsto (Over) — "placar elástico" do audit_deep;
  4 funcao / desfalque_inesperado / minutos
                         erro de minutos contra o lado ≥ max(4 min, 15% do previsto): titular diferente do previsto → funcao;
                         colega com ≥ 20 min previstos que não jogou sem estar fora/dúvida antes → desfalque_inesperado;
                         senão → minutos;
  5 funcao               titular diferente do previsto, mesmo sem erro grande de minutos;
  6 volume               volume por minuto ≥ 10% contra o lado (pts: FGA + 0,44·FTA; 3PM: 3PA; reb e ast: a própria taxa);
  7 eficiencia           aproveitamento ≥ 10% contra o lado (pts: TS%; 3PM: 3P%); sem tracking não há eficiência em reb/ast;
  8 variacao_natural     o resto.
Os limiares vêm da auditoria existente (audit_deep: TOL 10%, 20 pontos de margem, 5 faltas) e ficam fixos.

Ledger por acréscimo: records/ops/posjogo_auditoria.csv (uma vez por rodada). Nada volta para o motor.
Uso: python ops/posjogo.py --day-dir records/reports/<d> --day <d> --players <parquet> --teams <parquet> --ledger <csv> [--records records]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

MK = ("pts", "reb", "ast", "fg3m")
COMP = {"pts": ("pts",), "reb": ("reb",), "ast": ("ast",), "fg3m": ("fg3m",), "pra": ("pts", "reb", "ast"), "pr": ("pts", "reb"),
        "pa": ("pts", "ast"), "ra": ("reb", "ast")}
REGRA = dict(saiu_cedo=0.5, faltas=5, blowout=20, min_abs=4.0, min_rel=0.15, colega_min=20.0, tol=0.10)
RUIM = ("out", "doubtful", "questionable", "inativo")
DECISAO = ("PRELIMINAR", "T60", "T30")
_ST = re.compile(r"_([A-Z0-9]+)_ENXUTO_(\d{8}T\d{6}Z)\.html$")


def _r(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if x != x else round(x, d)


def pagina_base(day_dir, day):
    """Última página de decisão da rodada (lean junta as edições: jogo iniciado mostra a última edição antes do início)."""
    fs = []
    for f in Path(day_dir).glob(f"BDH_{day}_*_ENXUTO_*.html"):
        m = _ST.search(f.name)
        if m and m.group(1) in DECISAO:
            fs.append((m.group(2), f))
    return sorted(fs)[-1][1] if fs else None


def _prep(p):
    import pandas as pd
    p = p.copy()
    p.columns = p.columns.str.lower()
    p["game_date"] = pd.to_datetime(p.game_date).dt.tz_localize(None).dt.normalize()
    if "minutes_numeric" not in p and "min" in p:
        p["minutes_numeric"] = p["min"].astype(float)
    return p


def referencia(p, day):
    """Taxas da temporada até a véspera por jogador: volume por minuto e aproveitamento."""
    import pandas as pd
    b = p[(p.game_date < pd.Timestamp(day)) & (p.minutes_numeric > 0)]
    if "season_label" in b:
        b = b[b.season_label == b.season_label.max()]
    out = {}
    for pid, g in b.groupby("player_id"):
        mn = float(g.minutes_numeric.sum())
        if mn <= 0:
            continue
        s = lambda c: float(g[c].sum()) if c in g else 0.0   # noqa: E731
        tsa = s("fga") + 0.44 * s("fta")
        out[int(pid)] = dict(fga_pm=s("fga") / mn, tsa_pm=tsa / mn, fg3a_pm=s("fg3a") / mn, reb_pm=s("reb") / mn, ast_pm=s("ast") / mn,
                             ts=s("pts") / (2 * tsa) if tsa else None, fg3_pct=s("fg3m") / s("fg3a") if s("fg3a") else None)
    return out


def titulares_reais(records, day, box_day):
    """Mapa player_id → titularidade conhecida no dia, pela cache ESPN do E1 (records/ops/e1_tit/<d>.csv). Vazio se a cache não existir."""
    try:
        import e1_sombra as E1
        import pandas as pd
        f = Path(records).joinpath(*E1.CACHE, f"{day}.csv")
        if not f.exists():
            return None
        C = pd.read_csv(f, dtype={"game_id": str, "athlete": str})
        box_day = box_day.copy()
        for frame in (C, box_day):
            ids = pd.to_numeric(frame["team_id"], errors="raise")
            if (ids.dropna() % 1 != 0).any():
                raise ValueError("team_id fracionário")
            frame["team_id"] = ids.astype("Int64")
        players = pd.to_numeric(box_day["player_id"], errors="raise")
        if players.isna().any() or (players % 1 != 0).any() or players.duplicated().any():
            raise ValueError("player_id inválido ou ambíguo")
        box_day["player_id"] = players.astype("int64")
        S, _ = E1.starters_by_pid(C, box_day)
        if S.empty:
            return None
        return {int(r.player_id): str(r.starter).lower() == "true"
                for r in S.itertuples() if str(r.starter).lower() in ("true", "false")}
    except Exception as ex:   # noqa: BLE001
        print("::warning::pós-jogo: titulares", repr(ex))
        return None


def _harm(ratio, s):
    """Quanto a razão realizado/referência pesou contra o lado (positivo = contra)."""
    return None if ratio is None else (1 - ratio) if s > 0 else (ratio - 1)


def origem(pk, prev, real, ref, margem, colegas_fora, tit_prev, tit_real):
    """(origem_erro, detalhe) pela regra fixa. prev/real: dicts com min; real com pf e totais."""
    R = REGRA
    s = 1 if pk.get("side") == "Over" else -1
    pm, rm = prev.get("min"), real.get("min") or 0.0
    dmin = (rm - pm) if pm is not None else 0.0
    contra_min = -s * dmin            # > 0: os minutos pesaram contra o lado
    pf = real.get("pf") or 0
    blow = margem is not None and abs(margem) >= R["blowout"]
    if s > 0 and pm and rm < R["saiu_cedo"] * pm and pf < R["faltas"] and not blow:
        return "lesao", f"saiu cedo: {_r(rm)} min de {_r(pm)} previstos"
    if pf >= R["faltas"] and s > 0 and dmin < 0:
        return "faltas", f"{int(pf)} faltas; {_r(rm)} min de {_r(pm)} previstos"
    if blow and s > 0 and dmin < 0:
        return "blowout", f"placar elástico (margem {int(abs(margem))}); {_r(rm)} min de {_r(pm)} previstos"
    troca = tit_prev is not None and tit_real is not None and tit_prev != tit_real
    if pm and contra_min >= max(R["min_abs"], R["min_rel"] * pm):
        if troca:
            return "funcao", f"{'titular' if tit_real else 'reserva'} contra o previsto; {_r(rm)} min de {_r(pm)}"
        if colegas_fora:
            return "desfalque_inesperado", f"{', '.join(colegas_fora)} não jogou; {_r(rm)} min de {_r(pm)}"
        return "minutos", f"{_r(rm)} min de {_r(pm)} previstos"
    if troca:
        return "funcao", f"{'titular' if tit_real else 'reserva'} contra o previsto"
    m = pk.get("m")
    if ref and rm > 0:
        if m == "pts":
            vol = ((real.get("fga") or 0) + 0.44 * (real.get("fta") or 0)) / rm / ref["tsa_pm"] if ref.get("tsa_pm") else None
            tsa = (real.get("fga") or 0) + 0.44 * (real.get("fta") or 0)
            efi = (real.get("pts") / (2 * tsa)) / ref["ts"] if tsa and ref.get("ts") else None
        elif m == "fg3m":
            vol = (real.get("fg3a") or 0) / rm / ref["fg3a_pm"] if ref.get("fg3a_pm") else None
            efi = (real.get("fg3m") / real["fg3a"]) / ref["fg3_pct"] if real.get("fg3a") and ref.get("fg3_pct") else None
        elif m in ("reb", "ast"):
            vol = (real.get(m) or 0) / rm / ref[f"{m}_pm"] if ref.get(f"{m}_pm") else None
            efi = None
        else:
            vol = efi = None
        hv, he = _harm(vol, s), _harm(efi, s)
        if hv is not None and hv >= R["tol"]:
            return "volume", f"volume por minuto {_r(100 * (vol - 1), 0):+.0f}% contra a temporada"
        if he is not None and he >= R["tol"]:
            return "eficiencia", f"aproveitamento {_r(100 * (efi - 1), 0):+.0f}% contra a temporada"
    return "variacao_natural", "minutos, volume e aproveitamento dentro do normal"


def resultado(v, side, line):
    if v is None:
        return "anulada"
    if v == line:
        return "devolvida"
    return "ganhou" if (v > line) == (side == "Over") else "perdeu"


def construir(D, p, t, day, records=None, names=None):
    """Acrescenta posjogo às apostas e placar aos jogos. Devolve as linhas do ledger."""
    import pandas as pd
    import report_game as rg
    import site_onda2 as O2
    p = _prep(p)
    ids = O2._ids(D, p, names)
    q = p[p.game_date == pd.Timestamp(day)]
    real = {int(r.player_id): r for r in q.itertuples()}
    ref = referencia(p, day)
    tit = titulares_reais(records, day, q) if records else None
    pts = {}
    if t is not None:
        tt = _prep(t)
        for r in tt[tt.game_date == pd.Timestamp(day)].itertuples():
            pts[rg.ABBR.get(int(r.team_id))] = float(r.pts)
    S = {(x.get("n"), x.get("t")): x for x in D.get("search", [])}
    linhas = []
    for g in D.get("games", []):
        a, h = pts.get(g.get("away")), pts.get(g.get("home"))
        g["placar"] = dict(away=_r(a, 0), home=_r(h, 0), margem=_r(abs(a - h), 0)) if a is not None and h is not None else None
        margem = g["placar"]["margem"] if g["placar"] else None
        for pk in g.get("picks", []):
            x = S.get((pk.get("n"), pk.get("t")), {})
            pid = ids.get((pk.get("n"), pk.get("t")))
            R = real.get(pid) if pid is not None else None
            mn = pk.get("mn") if pk.get("mn") is not None else x.get("mn")
            rf = ref.get(pid) if pid is not None else None
            prev = dict(min=_r(mn), fga=_r(rf["fga_pm"] * mn) if rf and mn else None,
                        **{m: _r(((x.get("m") or {}).get(m) or {}).get("v3")) for m in MK})
            if pk.get("m") in MK and pk.get("v3") is not None:
                prev[pk["m"]] = _r(pk["v3"])
            jogou = R is not None and (getattr(R, "minutes_numeric", 0) or 0) > 0
            rl = None
            if R is not None:
                rl = dict(min=_r(R.minutes_numeric), **{c: _r(getattr(R, c, None), 0) for c in ("fga", "fta", "fg3a", "pts", "reb", "ast", "fg3m", "pf")})
                rl["titular"] = tit.get(pid) if tit is not None and jogou else None
            v = float(sum(getattr(R, c) for c in COMP.get(pk.get("m"), ()))) if jogou and pk.get("m") in COMP else None
            res = resultado(v, pk.get("side"), pk.get("line"))
            oe = det = None
            if res == "perdeu":
                d = pk.get("disp") or x.get("disp") or {}
                tp = d.get("titular_confirmado") if d.get("titular_confirmado") is not None else d.get("titular_previsto")
                fora = []
                for c in D.get("search", []):
                    if c.get("t") != pk.get("t") or c.get("n") == pk.get("n") or (c.get("mn") or 0) < REGRA["colega_min"]:
                        continue
                    if (c.get("s") or "available") in RUIM:
                        continue
                    cid = ids.get((c.get("n"), c.get("t")))
                    cr = real.get(cid) if cid is not None else None
                    if cid is not None and (cr is None or not (getattr(cr, "minutes_numeric", 0) or 0) > 0):
                        fora.append(c["n"])
                oe, det = origem(pk, prev, rl or {}, rf, margem, fora, tp, rl.get("titular") if rl else None)
            pk["posjogo"] = dict(previsto=prev, realizado=rl, valor=_r(v), resultado=res, origem_erro=oe, detalhe=det)
            linhas.append(dict(target_date=day, jogo=g.get("id"), jogador=pk.get("n"), mk=pk.get("m"), lado=pk.get("side"), linha=pk.get("line"),
                               odd=pk.get("odd"), dec_banca=pk.get("dec_banca"), min_prev=prev["min"], min_real=rl and rl["min"], valor=_r(v),
                               resultado=res, origem_erro=oe, detalhe=det))
    return linhas


def gerar(day_dir, day, p, t, ledger=None, records=None, now=None, names=None):
    import pandas as pd
    import site_contrato as SC
    base = pagina_base(day_dir, day)
    if base is None:
        return None
    html = base.read_text(encoding="utf-8")
    D, _, _ = SC.read_D(html)
    linhas = construir(D, p, t, day, records=records, names=names)
    now = now or datetime.now(timezone.utc)
    st = now.strftime("%Y%m%dT%H%M%SZ")
    out = Path(day_dir) / f"BDH_{day}_POSJOGO_ENXUTO_{st}.html"
    from collections import Counter
    res = Counter(x["resultado"] for x in linhas)
    M = D.setdefault("meta", {})
    M.update(edicao="posjogo", camada="auditoria", experimental=False, kind="Pós-jogo · auditoria",
             posjogo=dict(versao="posjogo-1 (2026-12-12)", gerada_utc=now.isoformat(timespec="seconds"), base=base.name,
                          resultados=dict(res), origens=dict(Counter(x["origem_erro"] for x in linhas if x["origem_erro"])),
                          regra=REGRA, nota="Só auditoria. Não é a decisão do dia: a seleção, a banca e as stakes foram as da edição base."))
    D["file"] = out.name
    out.write_text(SC.write_D(html, D), encoding="utf-8")
    if ledger and linhas:
        f = Path(ledger)
        old = pd.read_csv(f) if f.exists() else pd.DataFrame()
        if not (len(old) and day in set(old.target_date.astype(str))):
            f.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(linhas).to_csv(f, mode="a", header=not f.exists(), index=False)
    return out, linhas


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("--day-dir", "--day", "--players", "--teams"):
        ap.add_argument(k, required=True)
    ap.add_argument("--ledger")
    ap.add_argument("--records")
    a = ap.parse_args(argv)
    import pandas as pd
    if any(Path(a.day_dir).glob(f"BDH_{a.day}_POSJOGO_ENXUTO_*.html")):
        print(f"PÓS-JOGO: {a.day} já tem edição pós-jogo"); return None
    p, t = pd.read_parquet(a.players), pd.read_parquet(a.teams)
    pp = _prep(p)
    if not (pp.game_date == pd.Timestamp(a.day)).any():
        print(f"PÓS-JOGO: base ainda sem os jogos de {a.day}"); return None
    r = gerar(a.day_dir, a.day, p, t, ledger=a.ledger, records=a.records)
    if r is None:
        print(f"PÓS-JOGO: sem página de decisão em {a.day}"); return None
    from collections import Counter
    print(f"PÓS-JOGO: {r[0].name} · {dict(Counter(x['resultado'] for x in r[1]))} · origens "
          f"{dict(Counter(x['origem_erro'] for x in r[1] if x['origem_erro']))}")
    return r[0]


if __name__ == "__main__":
    main()
