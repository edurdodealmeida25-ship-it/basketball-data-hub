# Forma recente contextualizada pelos adversários enfrentados — pré-registro (10/12/2026)

Pedido do Eduardo de 10/12/2026 00:11Z. Investigação isolada no Motor BDH (branch `claude/project-thread-g3j3nj`). Este arquivo, `params.json` e
`avaliar.py` foram gravados ANTES de qualquer execução da avaliação; nenhum critério pode ser ajustado depois de ver resultados.

**Não muda:** projeções, probabilidades, seleções, parâmetros, stakes, classe esportiva, operação diária e o pré-registro da P2 (leitura 20/12).
A leitura integrada é descritiva: não aplica multiplicador à produção individual, não trata associação como causa e não soma forma recente e
adversário quando a forma recente já foi construída contra o mesmo tipo de defesa.

## 1. Lacuna
A agenda do INTEL-1.2 (`history.agenda`) mede a dificuldade dos adversários anteriores só pela concessão COLETIVA. A concessão por posição
(`ops/matchup.concession`: real ÷ esperado dos jogadores daquela posição) existe, mas não entra na leitura da forma recente. Na convergência,
forma recente (I) e concessão do próximo adversário (A) são somadas como sinais separados; na exploração da P2 as linhas com convergência acertaram
34% (n 35) contra 65% sem. Hipótese de mecanismo: parte da "forma" é o próprio calendário à posição, e somá-la ao adversário do dia conta a mesma
evidência duas vezes.

## 2. Leitura integrada (código: `ops/intel/adversarios.py`)
- Concessão de cada defesa à posição ESPN (G/F/C, registrada jogo a jogo no pbp da ESPN; moda por jogador) e, como sinal fraco, à função estatística
  calculada só com jogos anteriores. Razão real ÷ esperado, esperado = taxa por minuto do jogador ANTES daquele jogo × minutos; encolhimento do
  `ops/matchup` (pts 60, reb 25, ast 15, fg3m 8). Toda concessão usa só jogos estritamente anteriores à data do confronto histórico.
- Calendário à posição = média da concessão dos adversários do L5 ÷ média na temporada − 1 (L5 com ≥ 4 adversários conhecidos).
- Síntese (régua fixa): sem tendência (|L5/temporada − 1| < 10%); estrutural (minutos ou volume explicam ≥ metade da variação); mesma evidência
  (calendário no mesmo sentido explica ≥ metade e o próximo adversário mantém o ambiente, tolerância 5%); contexto contradiz (calendário explica,
  mas o próximo ambiente é o oposto); sem explicação (nenhum dos anteriores).

## 3. Primária — precisão fora da amostra (única que decide sobre "melhora a antecipação")
- Casos: jogador-jogo com ≥ 10 jogos anteriores na temporada, ≥ 15 min/jogo antes do jogo, habitual mínimo por mercado, todos os atributos
  disponíveis (mesmos casos para todos os modelos). Calibração 2025-26 (coeficientes por OLS sem intercepto em real − habitual); teste 2026-27
  até 09/12, nunca usado para ajustar.
- M0 habitual; **M1 metodologia atual** = habitual + a·(L5 − habitual) + b·habitual·(concessão coletiva do próximo ÷ a enfrentada na temporada − 1)
  (forma e adversário separados e somados); **M2 integrada** = habitual + a·(L5 − habitual − parte do calendário à posição) +
  b·habitual·(concessão à posição do próximo ÷ a enfrentada − 1). Sensibilidades M1i (integrada com coletiva) e M2s (posição sem integração).
- Métrica: MAE; agregado com pesos iguais por mercado (pts, reb, ast, fg3m); IC90 por bootstrap agrupado por jogo (2.000, semente 20261210).
- Confirmada: ΔMAE(M2 × M1) ≤ −0,5% e IC90 inteiro < 0. Refutada: limite inferior do IC90 > −0,5% (ganho relevante descartado).
  Outros casos ou n < 3.000: inconclusiva. Os modelos são instrumentos de medida, não candidatos a entrar no motor.

## 4. Secundárias (descritivas; não decidem sozinhas)
- **S1 interpretação:** persistência do excesso recente (inclinação de real − habitual sobre L5 − habitual, normalizada) por síntese, na
  calibração e no teste. Apoia a interpretação se, no teste, estrutural − mesma evidência ≥ 0,15 com IC90 > 0 (n ≥ 150 em cada); não apoia se
  o IC90 superior < 0,15.
- **S2 linhas reais:** linhas da casa da manhã (sem margem) de 03/12 a 09/12 e universo M3 com a marca de convergência, lidos com o código
  congelado da P2 (só leitura). Nas linhas em que a forma recente aponta o lado: acerto − probabilidade da casa por síntese. Apoia se
  "mesma evidência" ficar ≤ −8 p.p. com IC90 < 0 e n ≥ 60; n < 60 = inconclusivo.
- **Prospectivo:** o mesmo S2 em 10–19/12, leitura em 20/12, independente da P2 (não altera nem usa seus critérios).

## 5. Riscos e controles
- Vazamento: concessão, função, habitual e L5 calculados só com jogos anteriores; a posição é rótulo de elenco (moda dos registros ESPN), não resultado.
- Dependência: o mesmo jogador aparece em vários mercados e jogos → bootstrap por jogo.
- Multiplicidade: só a primária decide; S1/S2 com muitos recortes geram hipóteses, não conclusões.
- Dupla contagem: M2 retira da forma a parte associada ao calendário antes de considerar o próximo adversário.
- Cobertura de posição: depende do vínculo ESPN → NBA (≈ 96% nas zonas); jogadores sem posição saem dos casos e a contagem é impressa.

## 6. Consequência
Qualquer resultado mantém o motor como está. Confirmação autoriza apenas propor ao Eduardo, após auditoria do ChatGPT, usar a síntese na
convergência; refutação mantém a leitura só como texto descritivo (ou a retira, se ele preferir).
