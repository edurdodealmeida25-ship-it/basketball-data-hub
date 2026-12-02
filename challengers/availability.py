"""BDH V7 experimental — validação de disponibilidade, lesões, escalações e restrição de minutos.

Arquivo de status pré-jogo (CSV), uma linha por jogador:
    player_id, team_id, status, observed_at, source[, minutes_cap][, lineup]
status ∈ {out, doubtful, questionable, probable, available}
lineup (opcional) ∈ {starter, bench}
minutes_cap (opcional): limite de minutos informado pela fonte.

Regras:
- observed_at precisa ser anterior ao início do jogo do jogador e não pode estar no futuro;
- fonte obrigatória; nenhuma ausência é inferida por falta de linha no arquivo;
- só `out` (fato) remove a projeção; os demais status apenas marcam a linha como condicional
  (não existe histórico arquivado de boletins para calibrar a chance de jogar por status).
"""
import pandas as pd

STATUSES = {"out", "doubtful", "questionable", "probable", "available"}


def load_status(path, fixtures=None, now_utc=None):
    s = pd.read_csv(path)
    need = {"player_id", "team_id", "status", "observed_at", "source"}
    if not need.issubset(s.columns):
        raise ValueError(f"Status sem colunas obrigatórias: {sorted(need - set(s.columns))}")
    for c in ("player_id", "team_id"):
        s[c] = pd.to_numeric(s[c], errors="raise").astype("int64")
    s["status"] = s.status.astype(str).str.lower().str.strip()
    if not s.status.isin(STATUSES).all():
        raise ValueError(f"Status inválido: {sorted(set(s.status) - STATUSES)}")
    if s.duplicated(["player_id", "team_id"]).any():
        raise ValueError("Jogador duplicado no arquivo de status")
    if s.source.isna().any() or (s.source.astype(str).str.strip() == "").any():
        raise ValueError("Fonte ausente no arquivo de status")
    s["observed_at"] = pd.to_datetime(s.observed_at, utc=True, errors="raise")
    now_utc = now_utc or pd.Timestamp.now(tz="UTC")
    if (s.observed_at > now_utc).any():
        raise ValueError("Status observado no futuro")
    if fixtures is not None:
        tip = pd.concat([fixtures[["home_team_id", "start_utc"]].rename(columns={"home_team_id": "team_id"}),
                         fixtures[["away_team_id", "start_utc"]].rename(columns={"away_team_id": "team_id"})])
        s = s.merge(tip, on="team_id", how="left")
        late = s.start_utc.notna() & (s.observed_at >= s.start_utc)
        if late.any():
            raise ValueError("Status observado depois do início da partida — não pode ser usado em projeção pré-jogo")
    if "minutes_cap" not in s.columns:
        s["minutes_cap"] = float("nan")
    return s


def apply_status(proj, status):
    """Marca cada projeção. Não redistribui nada: a redistribuição é módulo separado e validado à parte."""
    q = proj.merge(status[["player_id", "team_id", "status", "minutes_cap", "source", "observed_at"]],
                   on=["player_id", "team_id"], how="left")
    q["status"] = q.status.fillna("unverified")
    q["valid_projection"] = q.status.ne("out")
    q["conditional"] = q.status.isin(["doubtful", "questionable", "unverified"])
    return q
