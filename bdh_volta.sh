#!/usr/bin/env bash
# Uma volta do agendador do BDH (o laço do bdh-scheduler.yml e o disparo do relógio do Cloudflare, bdh-tick.yml).
# Roda a partir do checkout do bdh/game-reports, com records/ = bdh/prospective-records e main/ = scripts do main.
# 1) edições do motor vencidas (ops/scheduler.py) -> bdh-game-reports.yml
# 2) odds da NBA de 80 a 65 min antes de cada horário de início (main/nba_janela.py) -> nba-full.yml
# 3) edição nova do motor que o site ainda não importou (main/nba_aviso_site.py) -> nba-bdh.yml do site
# Env: GH_TOKEN (token do próprio workflow), FDH_DISPATCH_TOKEN (Actions do site; sem ele o passo 3 é pulado).
set -u
git -C records pull -q --rebase origin bdh/prospective-records || true
if python ops/scheduler.py --records records --jobs-out jobs.json; then
  python -c 'import json; [print(j["mode"], j["window_min"]) for j in json.load(open("jobs.json"))]' > dispatch.txt
  while read -r MODE WIN; do
    [ -z "$MODE" ] && continue
    gh workflow run bdh-game-reports.yml --ref bdh/game-reports -f mode="$MODE" -f window_min="$WIN" && echo "DISPARADO $MODE janela=$WIN $(date -u +%H:%MZ)"
  done < dispatch.txt
  # SLA do agendador (também é o registro de "em curso" que evita disparo duplicado)
  ( cd records
    git add -A ops/ 2>/dev/null || true
    if ! git diff --cached --quiet; then
      git commit -q -m "SLA agendador $(date -u +%Y-%m-%dT%H:%MZ)"
      for i in 1 2 3 4; do git push -q origin HEAD:bdh/prospective-records && break; git pull -q --rebase origin bdh/prospective-records; sleep 3; done
    fi ) || true
else
  echo "::warning::agendador falhou nesta volta"
fi
# odds da NBA de 80 a 65 min antes de cada horário de início (Eduardo, 19/12): não depende do cron do GitHub
ALVO=$(python3 main/nba_janela.py --records records 2>&1) || { echo "::warning::nba_janela falhou: $ALVO"; ALVO=""; }
case "$ALVO" in
  DISPARAR*) gh workflow run nba-full.yml --ref main && echo "CAPTURA ${ALVO#DISPARAR } $(date -u +%H:%MZ)" ;;
esac
# edição nova do motor: o site importa na hora, sem esperar o cron dele (Eduardo, 19/12: gatilho pelo Cloudflare)
if [ -n "${FDH_DISPATCH_TOKEN:-}" ]; then
  AV=$(GH_TOKEN="$FDH_DISPATCH_TOKEN" python3 main/nba_aviso_site.py --records records 2>&1) || { echo "::warning::nba_aviso_site falhou: $AV"; AV=""; }
  case "$AV" in
    AVISAR*) GH_TOKEN="$FDH_DISPATCH_TOKEN" gh workflow run nba-bdh.yml -R edurdodealmeida25-ship-it/fdh-web-publisher --ref main \
               && echo "SITE edição ${AV#AVISAR } $(date -u +%H:%MZ)" ;;
  esac
fi
exit 0
