#!/usr/bin/env bash
# Demonstração da leitura esportiva (ops/leitura.py) com dados reais de uma rodada passada, em CÓPIAS (/tmp/day).
# Nunca grava em bdh/prospective-records. Reproduz cada edição T-60 na ordem, com o registro (rec dir) gravado antes dela
# e o "agora" igual ao carimbo da página, para que jogos já iniciados herdem a leitura anterior.
set -euo pipefail
DAY=${DAY:-2026-12-10}
OUT=research/leitura_demo/out; mkdir -p "$OUT" /tmp/day
cp records/reports/$DAY/* /tmp/day/
for page in $(ls /tmp/day/BDH_${DAY}_T60_ENXUTO_*.html | sort); do
  st=$(basename "$page" | grep -oP '\d{8}T\d{6}Z')
  rec=$(ls -d records/prospective/$DAY/*/ | sed 's#/$##' | awk -F/ -v s="$st" '$NF < s' | sort | tail -1)
  now=$(python -c "import datetime as d;print(d.datetime.strptime('$st','%Y%m%dT%H%M%SZ').replace(tzinfo=d.timezone.utc).isoformat())")
  echo "== $st  rec=$rec"
  python ops/leitura.py --page "$page" --rec-dir "$rec" --day-dir /tmp/day --players data/processed/players_regular.parquet \
    --teams data/processed/teams_regular.parquet --pbp-dir /tmp/pbp --now "$now"
done
cp /tmp/day/BDH_${DAY}_T60_LEITURA_*.json "$OUT/"
last=$(ls /tmp/day/BDH_${DAY}_T60_ENXUTO_*.html | sort | tail -1); cp "$last" "$OUT/"
python research/leitura_demo/resumo.py /tmp/day "$DAY" data/processed/players_regular.parquet data/processed/teams_regular.parquet "$OUT"
