#!/usr/bin/env bash
# Contagem única × dupla do desfalque (Eduardo 12/12), nas rodadas já gravadas, em CÓPIAS. Nunca grava nos registros.
# Pós-escalação: refaz cada edição (escalações T-30/T-15 gravadas) com o código atual, que registra as duas contagens, e audita.
# Leitura: força sem o ponto da redistribuição × resultado (registros LEITURA reais de 11/12 e da demonstração de 10/12).
set -uo pipefail
OUT=research/contagem_unica/out; mkdir -p "$OUT"
P=data/processed/players_regular.parquet; T=data/processed/teams_regular.parquet
for DAY in 2026-12-10 2026-12-11; do
  W=/tmp/d_$DAY; rm -rf $W; mkdir -p $W
  cp records/reports/$DAY/* $W/; rm -f $W/BDH_${DAY}_POSESC_*
  for esc in $(ls $W/BDH_${DAY}_T30_ESCALACAO_*.json $W/BDH_${DAY}_T15_ESCALACAO_*.json 2>/dev/null | sort -t_ -k5); do
    st=$(basename "$esc" | grep -oP '\d{8}T\d{6}Z')
    rec=$(ls -d records/prospective/$DAY/*/ | sed 's#/$##' | awk -F/ -v s="$st" '$NF < s' | sort | tail -1)
    mor=$(ls -d records/prospective/$DAY/*/ | sed 's#/$##' | sort | head -1)
    now=$(python -c "import datetime as d;print((d.datetime.strptime('$st','%Y%m%dT%H%M%SZ')+d.timedelta(minutes=2)).replace(tzinfo=d.timezone.utc).isoformat())")
    python ops/pos_escalacao.py --day-dir $W --rec-dir "$rec" --records records --morning-rec "$mor" --players $P --teams $T --now "$now" > /dev/null 2>&1 || echo "falhou $esc"
  done
  python ops/pos_escalacao.py auditar --day-dir $W --day $DAY --players $P --teams $T --ledger /tmp/posesc_$DAY.csv --out $OUT/posesc_$DAY.json | cut -c1-3000
  cp /tmp/posesc_$DAY.csv $OUT/ 2>/dev/null || true
  # redistribuição nova (soma fechada), com × sem ajuste, nas mesmas edições refeitas
  python ops/desfalque.py auditar --day-dir $W --day $DAY --players $P --teams $T --ledger /tmp/desf_$DAY.csv --out $OUT/desfalque_$DAY.json | cut -c1-2000
  cp /tmp/desf_$DAY.csv $OUT/ 2>/dev/null || true
  mkdir -p $OUT/demo; L=$(ls $W/BDH_${DAY}_POSESC_DESFALQUE_*.json 2>/dev/null | sort | tail -1); [ -n "$L" ] && cp "$L" $OUT/demo/
  L=$(ls $W/BDH_${DAY}_POSESC_ENXUTO_*.html 2>/dev/null | sort | tail -1); [ -n "$L" ] && cp "$L" $OUT/demo/
  python - "$P" "$DAY" <<'PY'
import sys, pandas as pd
p = pd.read_parquet(sys.argv[1]); print("BASE ultima data:", p.game_date.max(), "jogos do dia:", int((pd.to_datetime(p.game_date) == pd.Timestamp(sys.argv[2])).sum()))
PY
  LD=records/reports/$DAY; ls $LD/BDH_${DAY}_*_LEITURA_*.json 2>/dev/null | grep -qv MERCADO_LEITURA || LD=research/leitura_demo/out
  python research/contagem_unica/leitura_recount.py $LD $DAY $P $T $OUT/leitura_$DAY.csv
done
