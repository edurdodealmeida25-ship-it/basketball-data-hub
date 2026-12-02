"""BDH V7 experimental — padronização de IDs, tipos, horários e registro de execução.

Não altera o baseline V3. Falha de forma explícita (nunca silenciosa) quando os
tipos ou chaves não estão no formato esperado.
"""
import hashlib
import json
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ID_COLS = ("team_id", "opp_team_id", "player_id")
TEAM_ALIAS = dict(zip(range(1610612737, 1610612767),
                      "ATL BOS CLE NOP CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHX POR SAC SAS OKC TOR UTA MEM WAS DET CHA".split()))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_any(path):
    path = str(path)
    if path.endswith(".parquet"):
        return pd.read_parquet(path)
    return pd.read_csv(path, dtype={"game_id": str}, low_memory=False)


def standardize(df, kind):
    """IDs -> int64, game_id -> texto com 10 dígitos, datas -> datetime, mando -> float (NaN se ausente)."""
    d = df.copy()
    d.columns = d.columns.str.lower()
    for c in ID_COLS:
        if c in d.columns:
            d[c] = pd.to_numeric(d[c], errors="raise").astype("int64")
    d["game_id"] = d.game_id.astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(10)
    d["game_date"] = pd.to_datetime(d.game_date, errors="raise").dt.normalize()
    d["season_label"] = d.season_label.astype(str)
    if "home" in d.columns:
        d["home"] = d.home.map(lambda x: np.nan if x is None or (isinstance(x, float) and np.isnan(x)) else float(bool(x)))
    keys = ["game_id", "team_id"] + (["player_id"] if kind == "players" else [])
    if d.duplicated(keys).any():
        raise ValueError(f"Chaves duplicadas em {kind}: {keys}")
    if kind == "teams" and (d.groupby("game_id").team_id.nunique() != 2).any():
        raise ValueError("Jogo sem exatamente dois times")
    return d


def validate_fixtures(fx, now_utc=None):
    """Calendário prospectivo: IDs inteiros, horário de início em UTC obrigatório e no futuro."""
    need = {"game_id", "home_team_id", "away_team_id", "start_utc"}
    if not need.issubset(fx.columns):
        raise ValueError(f"Calendário sem colunas obrigatórias: {sorted(need - set(fx.columns))}")
    f = fx.copy()
    f["game_id"] = f.game_id.astype(str)
    for c in ("home_team_id", "away_team_id"):
        f[c] = pd.to_numeric(f[c], errors="raise").astype("int64")
        if not f[c].isin(TEAM_ALIAS).all():
            raise ValueError("ID de time desconhecido no calendário")
    f["start_utc"] = pd.to_datetime(f.start_utc, utc=True, errors="raise")
    if f.game_id.duplicated().any():
        raise ValueError("Jogo duplicado no calendário")
    now_utc = now_utc or datetime.now(timezone.utc)
    f["started_at_run"] = f.start_utc <= now_utc
    return f


def git_sha():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def write_manifest(out, mode, inputs, extra=None, require_rows=None):
    """Registro de execução: run_id, commit, hashes das entradas e saídas, modo e horário UTC."""
    out = Path(out)
    if require_rows is not None and require_rows <= 0:
        raise ValueError("Execução sem linhas de saída — abortada para evitar registro vazio")
    m = dict(run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:8],
             model="BDH_V7_experimental_challengers", mode=mode, generated_at_utc=datetime.now(timezone.utc).isoformat(),
             git_sha=git_sha(), inputs={k: sha256(v) for k, v in inputs.items()},
             outputs={f.name: sha256(f) for f in sorted(out.glob("*")) if f.is_file() and f.name != "manifest.json"},
             baseline="V3 preservado em models/bdh_motor_v3.py; nenhum ajuste aplicado automaticamente")
    m.update(extra or {})
    (out / "manifest.json").write_text(json.dumps(m, indent=2, default=str))
    return m
