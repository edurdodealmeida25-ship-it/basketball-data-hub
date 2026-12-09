#!/usr/bin/env bash
# Prova (PR 57) de que o motor, as seleções, as projeções, as probabilidades e os parâmetros congelados não mudam.
# Compara a árvore deste commit com a ponta de bdh/game-reports (a base do PR).
set -euo pipefail
git fetch -q --depth=1 origin bdh/game-reports
BASE=$(git rev-parse FETCH_HEAD); HEAD_SHA=$(git rev-parse HEAD)
echo "base bdh/game-reports = $BASE"; echo "commit do PR          = $HEAD_SHA"; echo
echo "== 1. Arquivos alterados FORA de ops/intel/ e research/ (esperado: só workflows, com linhas apenas acrescentadas)"
git diff --numstat "$BASE" "$HEAD_SHA" -- . ':!ops/intel' ':!research'
DEL=$(git diff --numstat "$BASE" "$HEAD_SHA" -- . ':!ops/intel' ':!research' ':!.github/workflows/bdh-game-reports.yml' | awk '{s+=$2} END {print s+0}')
OUT=$(git diff --name-only "$BASE" "$HEAD_SHA" -- . ':!ops/intel' ':!research' ':!.github/workflows' | wc -l)
echo "arquivos fora de ops/intel, research e workflows: $OUT (esperado 0)"
echo; echo "== 2. Linhas REMOVIDAS no workflow operacional (esperado: nenhuma fora do passo de zonas)"
git diff "$BASE" "$HEAD_SHA" -- .github/workflows/bdh-game-reports.yml | grep -E '^-[^-]' || echo "(nenhuma)"
echo; echo "== 3. Hash dos arquivos do motor, da seleção e dos parâmetros congelados (base × PR)"
FAIL=0
for f in $(git ls-tree -r --name-only "$HEAD_SHA" | grep -E '^(scripts/|src/|config/|ops/[^/]+\.(py|json)$|ops/ui/|agente_mercado_portatil/)'); do
  a=$(git rev-parse "$BASE:$f" 2>/dev/null || echo ausente); b=$(git rev-parse "$HEAD_SHA:$f")
  if [ "$a" != "$b" ]; then echo "DIFERENTE: $f"; FAIL=1; fi
done
N=$(git ls-tree -r --name-only "$HEAD_SHA" | grep -cE '^(scripts/|src/|config/|ops/[^/]+\.(py|json)$|ops/ui/|agente_mercado_portatil/)')
echo "$N arquivos do motor/seleção/parâmetros conferidos; diferentes: $FAIL (0 = todos idênticos)"
[ "$OUT" = "0" ] && [ "$FAIL" = "0" ] && echo "RESULTADO: motor, seleções, projeções, probabilidades e parâmetros congelados INALTERADOS" || { echo "RESULTADO: há diferença"; exit 1; }
