#!/usr/bin/env bash
# BDH — operação diária (V3 intacto; V7.1 congelado, só sombra). Não cria nem altera modelo.
# 1) base atualizada  2) boletim oficial  3) projeção sombra pré-jogo  4) auditoria de rodadas anteriores
# Uso: scripts/run_daily.sh <pasta_de_registros>   (pasta = checkout da branch bdh/prospective-records)
# Todo arquivo de registro é gravado uma única vez; nada existente é alterado ou apagado.
set -euo pipefail
REC="${1:?informe a pasta de registros}"
P=data/processed/players_regular.parquet; T=data/processed/teams_regular.parquet
ENGINE=$(git rev-parse HEAD)
echo "MOTOR $ENGINE $(python -c "import sys;sys.path.insert(0,'.');from challengers import candidate as c;print(c.SPEC_VERSION)")"
python scripts/normalize_cloud.py > /dev/null
python - <<'PY'
import json
m = json.load(open("data/processed/normalization.json"))
for s in m["sources"][-2:]:
    print("BASE", s["kind"], "jogos:", s["games"], "ultima data:", s["last_date"][:10], "sha256:", s["sha256"][:16])
PY
python scripts/collect_injury_report.py --out data/injury_reports > injury.log 2>&1 && grep -E '"report_time_et"|"rows"|"reason_method"' injury.log || echo "::warning::coleta do boletim falhou"
python scripts/fixtures_espn.py --out fixtures.csv --meta fx.json
TARGET=$(python -c "import json;print(json.load(open('fx.json'))['target_date'])")
GAMES=$(python -c "import json;print(json.load(open('fx.json'))['games'])")
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
# jogos já iniciados precisam ter registro pré-jogo anterior; se não tiverem, avisar (não há como recuperar)
python - "$REC" "$TARGET" <<'PY'
import sys, json, glob, csv
rec, target = sys.argv[1], sys.argv[2]
started = json.load(open("fx.json"))["started_game_ids"]
have = set()
for f in glob.glob(f"{rec}/prospective/{target}/*/shadow_projections.csv"):
    for r in csv.DictReader(open(f)):
        if r["record_type"].startswith("prospective_"):
            have.add(r["game_id"])
miss = [g for g in started if g not in have]
print(f"COBERTURA jogos iniciados: {len(started)} | com registro pré-jogo: {len(started) - len(miss)}")
if miss:
    print("::warning::JOGO INICIADO SEM REGISTRO PRÉ-JOGO: " + ", ".join(miss))
PY
if [ "$GAMES" -gt 0 ]; then
  STATUS_ARG=""
  if python scripts/injury_to_status.py --reports data/injury_reports --date "$TARGET" --out status.csv > status.log 2>&1; then STATUS_ARG="--status status.csv"; grep -E '"rows"|"games_with_pregame_report"' status.log; else echo "::warning::sem status oficial; projeções saem como não verificadas"; fi
  python scripts/project_v7.py --players "$P" --teams "$T" --fixtures fixtures.csv --date "$TARGET" $STATUS_ARG --out runs/shadow 2> /dev/null
  D="$REC/prospective/$TARGET/$STAMP"
  [ -e "$D" ] && { echo "::error::registro $D já existe; nada foi sobrescrito"; exit 1; }
  mkdir -p "$D"
  cp -n runs/shadow/* fixtures.csv fx.json "$D"/; [ -f status.csv ] && cp -n status.csv "$D"/status_pre_jogo.csv
  echo "$ENGINE" > "$D"/ENGINE_SHA
  echo "REGISTRO $D"
else
  echo "Sem jogos futuros em $TARGET: nenhuma projeção registrada"
fi
# auditoria: toda data registrada, anterior à rodada de hoje, ainda sem resumo
for dir in "$REC"/prospective/20*/; do
  [ -d "$dir" ] || continue
  d=$(basename "$dir"); [ "$d" \< "$TARGET" ] || continue
  [ -f "$REC/audits/$d.json" ] && continue
  echo "== auditoria $d"
  python scripts/audit_round.py --projections $(find "$dir" -name shadow_projections.csv | sort) --players "$P" --ledger "$REC/ledger" --summary "$REC/audits/$d.json"
done
# trava: nenhum arquivo já registrado pode ter sido alterado ou apagado
if [ -d "$REC/.git" ] && [ -n "$(git -C "$REC" status --porcelain | grep -v '^??' || true)" ]; then
  echo "::error::arquivo de registro existente foi alterado ou apagado — abortando sem gravar"; git -C "$REC" status --porcelain; exit 1
fi
