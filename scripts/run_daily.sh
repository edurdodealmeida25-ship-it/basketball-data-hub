#!/usr/bin/env bash
# BDH — operação diária (V3 intacto; V7.1 congelado, só sombra). Não cria nem altera modelo.
# 1) base atualizada  2) boletim oficial  3) projeção sombra pré-jogo  4) auditoria de rodadas anteriores
# Uso: scripts/run_daily.sh <pasta_de_registros>   (pasta = checkout da branch bdh/prospective-records)
set -euo pipefail
REC="${1:?informe a pasta de registros}"
P=data/processed/players_regular.parquet; T=data/processed/teams_regular.parquet
python scripts/normalize_cloud.py > /dev/null
python - <<'PY'
import json
m = json.load(open("data/processed/normalization.json"))
for s in m["sources"][-2:]:
    print("BASE", s["kind"], "jogos:", s["games"], "ultima data:", s["last_date"][:10], "sha256:", s["sha256"][:16])
PY
python scripts/collect_injury_report.py --out data/injury_reports > injury.log 2>&1 && grep -E '"report_time_et"|"rows"|casamento' injury.log || echo "::warning::coleta do boletim falhou"
python scripts/fixtures_espn.py --out fixtures.csv --meta fx.json
TARGET=$(python -c "import json;print(json.load(open('fx.json'))['target_date'])")
NY=$(python -c "import json;print(json.load(open('fx.json'))['ny_date'])")
GAMES=$(python -c "import json;print(json.load(open('fx.json'))['games'])")
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
if [ "$GAMES" -gt 0 ]; then
  STATUS_ARG=""
  if python scripts/injury_to_status.py --reports data/injury_reports --date "$NY" --out status.csv > status.log 2>&1; then STATUS_ARG="--status status.csv"; grep -E '"rows"|"games_with_pregame_report"' status.log; else echo "::warning::sem status oficial; projeções saem como não verificadas"; fi
  python scripts/project_v7.py --players "$P" --teams "$T" --fixtures fixtures.csv --date "$TARGET" $STATUS_ARG --out runs/shadow 2> /dev/null
  D="$REC/prospective/$TARGET/$STAMP"; mkdir -p "$D"
  cp runs/shadow/* fixtures.csv "$D"/; [ -f status.csv ] && cp status.csv "$D"/status_pre_jogo.csv
  echo "REGISTRO $D"
else
  echo "Sem jogos futuros hoje ($TARGET): nenhuma projeção registrada"
fi
# auditoria: toda data registrada, anterior a hoje, ainda sem resumo
for dir in "$REC"/prospective/20*/; do
  [ -d "$dir" ] || continue
  d=$(basename "$dir"); [ "$d" \< "$TARGET" ] || continue
  [ -f "$REC/audits/$d.json" ] && continue
  echo "== auditoria $d"
  python scripts/audit_round.py --projections $(find "$dir" -name shadow_projections.csv | sort) --players "$P" --ledger "$REC/ledger/ledger.csv" --summary "$REC/audits/$d.json"
done
