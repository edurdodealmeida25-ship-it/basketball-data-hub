#!/usr/bin/env bash
# BDH — radar D+2 e prévia D+1 do site FDH (pedido de 12/12), uma vez por dia na manhã. Ver ops/camadas.py e docs/CAMADAS.md.
# Uso (na raiz do checkout do motor congelado, como o workflow): bash ops_src/ops/camadas.sh <records> <data D0> [pasta ops] [manha|noite]
#   manha (07h30): radar D+2 e prévia D+1 SEM consulta de linhas.  noite (23h30, decisão do Eduardo de 12/12): só a prévia D+1, com a
#   consulta única de linhas do dia (o site importa às 23h40).
# Motor usado como está: scripts/project_v7.py --date <data do jogo> e ops/v71_probs.py. Trabalho em pasta temporária;
# nos registros só entram reports/<data do jogo>/BDH_<data>_{RADAR,PREVIA}_* e camadas/<data>/<stamp>_<camada>/ (só acréscimo).
set -uo pipefail
REC=${1:?records}; T0=${2:?data D0}; OPS=${3:-ops_src/ops}; MODO=${4:-manha}
DIAS="2 1"; [ "$MODO" = noite ] && DIAS="1"
P=data/processed/players_regular.parquet; T=data/processed/teams_regular.parquet
PBP=""; [ -d "$REC/intel/pbp" ] && PBP="--pbp-dir $REC/intel/pbp"
for k in $DIAS; do
  X=$(python -c "import datetime as d;print(d.date.fromisoformat('$T0')+d.timedelta(days=$k))")
  CAM=$([ "$k" = 2 ] && echo radar || echo previa)
  W=$(mktemp -d); OUT="$REC/reports/$X"
  if ! python "$OPS/camadas.py" calendario --date "$X" --out "$W/fixtures.csv" --meta "$W/fx.json"; then
    echo "::warning::CAMADAS $CAM: calendário de $X indisponível"; continue
  fi
  G=$(python -c "import json;print(json.load(open('$W/fx.json'))['games'])")
  if [ "$G" -eq 0 ]; then echo "CAMADAS $CAM: sem jogos em $X"; continue; fi
  python "$OPS/camadas.py" boletim --reports data/injury_reports --date "$X" --fixtures "$W/fixtures.csv" --out "$W/status_pre_jogo.csv" --records "$REC" \
    || echo "::warning::CAMADAS $CAM: boletim indisponível; projeções sem desfalques conhecidos"
  ST=""; [ -s "$W/status_pre_jogo.csv" ] && ST="--status $W/status_pre_jogo.csv"
  if ! python scripts/project_v7.py --players "$P" --teams "$T" --fixtures "$W/fixtures.csv" --date "$X" $ST --out "$W/proj" 2> "$W/proj.err"; then
    echo "::warning::CAMADAS $CAM: projeção do motor falhou para $X"; tail -5 "$W/proj.err"; continue
  fi
  cp "$W/fixtures.csv" "$W/proj/"; [ -f "$W/status_pre_jogo.csv" ] && cp "$W/status_pre_jogo.csv" "$W/proj/"
  git rev-parse HEAD > "$W/proj/ENGINE_SHA"
  python "$OPS/v71_probs.py" --players "$P" --teams "$T" --rec-dir "$W/proj" --out "$W/dist.csv" > /dev/null \
    || echo "::warning::CAMADAS $CAM: distribuições do V7.1 indisponíveis (sem chance, sem candidatas)"
  RAW=""
  if [ "$CAM" = previa ] && [ "$MODO" = noite ]; then
    L=$(python "$OPS/camadas.py" linhas --date "$X" --fixtures "$W/fixtures.csv" --out-dir "$OUT" --ledger "$REC/ops/odds_usage.csv" | tee /dev/stderr | grep -oP '^LINHAS \K.*' || true)
    [ -n "$L" ] && RAW="--raw $L"
  fi
  python "$OPS/camadas.py" gerar --camada "$CAM" --date "$X" --rec-dir "$W/proj" --dist "$W/dist.csv" --players "$P" --teams "$T" \
    --out-dir "$OUT" --records "$REC" $RAW $PBP || echo "::warning::CAMADAS $CAM: página de $X não gerada"
done
exit 0
