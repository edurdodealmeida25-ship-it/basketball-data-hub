#!/usr/bin/env bash
# Demonstração da edição pós-escalação (ops/pos_escalacao.py) com a rodada real de $DAY, em CÓPIAS (/tmp/day).
# Para cada escalação gravada nas execuções T-30/T-15, gera a edição com o "agora" 2 min depois da escalação. Nunca grava nos registros.
set -euo pipefail
DAY=${DAY:-2026-12-10}
OUT=research/posesc_demo/out; mkdir -p "$OUT" /tmp/day
cp records/reports/$DAY/* /tmp/day/
for esc in $(ls /tmp/day/BDH_${DAY}_T30_ESCALACAO_*.json /tmp/day/BDH_${DAY}_T15_ESCALACAO_*.json | sort -t_ -k5); do
  st=$(basename "$esc" | grep -oP '\d{8}T\d{6}Z')
  rec=$(ls -d records/prospective/$DAY/*/ | sed 's#/$##' | awk -F/ -v s="$st" '$NF < s' | sort | tail -1)
  mor=$(ls -d records/prospective/$DAY/*/ | sed 's#/$##' | sort | head -1)
  now=$(python -c "import datetime as d;print((d.datetime.strptime('$st','%Y%m%dT%H%M%SZ')+d.timedelta(minutes=2)).replace(tzinfo=d.timezone.utc).isoformat())")
  echo "== $(basename $esc)  rec=$rec"
  python ops/pos_escalacao.py --day-dir /tmp/day --rec-dir "$rec" --records records --morning-rec "$mor" \
    --players data/processed/players_regular.parquet --teams data/processed/teams_regular.parquet --now "$now" || true
done
cp /tmp/day/BDH_${DAY}_POSESC_* "$OUT/" 2>/dev/null || true
python research/posesc_demo/resumo.py "$OUT" "$DAY" data/processed/players_regular.parquet data/processed/teams_regular.parquet
