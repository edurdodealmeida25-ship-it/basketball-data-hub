# Confronto jogador × defesa: relatório comparativo (sombra)

Base até 2026-12-17 · DESENV 2023-24, 2024-25 · VALID 2025-26 · TESTE 2026-27 · 67.314 linhas elegíveis · núcleo de perfil escolhido na VALID: h = 1,50, kp = 80.

Régua (a mesma das rodadas anteriores): ganho ≥ 0,5% do erro absoluto médio do motor atual com IC 95% < 0 na VALID, confirmado no TESTE com IC < 0 e p de Holm < 0,05 na família de 96 comparações. IC por reamostragem de datas.

## 1. Erro da média (MAE) contra o motor atual

Variação relativa do MAE (negativo = erra menos). VALID / TESTE.

| Variante | pts | reb | ast | fg3m | stl | blk | fga | fg3a | pra | pr | pa | ra |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| V1_normalizacao | -0,04% / +0,06% | -0,11% / +0,04% | +0,11% / +0,13% | +0,06% / -0,11% | -0,11% / +0,03% | -0,19% / +0,05% | -0,12% / +0,02% | -0,02% / -0,18% | -0,04% / +0,06% | -0,07% / +0,06% | -0,02% / +0,07% | -0,04% / +0,10% |
| V2_perfil | -0,26% / -0,17% | -0,30% / -0,16% | -0,52% / -0,09% | -0,38% / +0,12% | -0,17% / -0,23% | -0,22% / -0,34% | -0,18% / -0,14% | -0,55% / -0,24% | -0,41% / -0,27% | -0,28% / -0,24% | -0,41% / -0,25% | -0,43% / -0,16% |
| V2t_defesa_inteira | -0,20% / -0,19% | -0,29% / -0,12% | -0,49% / -0,06% | -0,34% / +0,11% | -0,22% / -0,21% | -0,12% / -0,17% | -0,08% / -0,13% | -0,40% / -0,18% | -0,37% / -0,25% | -0,24% / -0,24% | -0,35% / -0,26% | -0,44% / -0,12% |
| V3m_transfer_mult | -0,31% / -0,12% | -0,42% / -0,12% | -0,42% / +0,03% | -0,32% / +0,08% | -0,26% / -0,19% | -0,48% / -0,21% | -0,31% / -0,12% | -0,55% / -0,42% | -0,45% / -0,22% | -0,34% / -0,20% | -0,43% / -0,20% | -0,47% / -0,08% |
| V3a_transfer_adit | -0,34% / +0,01% | -0,34% / -0,27% | -0,42% / -0,01% | -0,35% / +0,09% | -0,23% / -0,11% | -0,03% / -0,25% | -0,36% / -0,12% | -0,64% / -0,30% | -0,50% / -0,29% | -0,37% / -0,19% | -0,48% / -0,14% | -0,44% / -0,24% |
| V4_contexto | -0,28% / -0,08% | -0,35% / +0,01% | -0,27% / +0,13% | -0,51% / -0,14% | -0,11% / -0,12% | -0,50% / -0,27% | -0,33% / -0,17% | -0,85% / -0,72% | -0,38% / -0,10% | -0,29% / -0,14% | -0,37% / -0,14% | -0,30% / +0,13% |
| V5_completo | -0,28% / -0,08% | -0,32% / -0,03% | -0,32% / +0,08% | -0,50% / -0,18% | -0,14% / -0,15% | -0,50% / -0,28% | -0,33% / -0,17% | **-0,84% / -0,72%** | -0,40% / -0,12% | -0,29% / -0,15% | -0,38% / -0,15% | -0,33% / +0,07% |

MAE do motor atual (réplica) para referência: pts 2025-26 4,634; reb 2025-26 1,909; ast 2025-26 1,367; fg3m 2025-26 0,911; pts 2026-27 4,674; reb 2026-27 1,912; ast 2026-27 1,379; fg3m 2026-27 0,944.

Vereditos: não agregou 86, precisa de mais evidência 9, melhorou 1.

Atenção: a primeira rodada do TESTE usou p empírico da reamostragem (400 réplicas) e deu 0 "melhorou" e 10 "precisa de mais evidência". Depois de ver esse resultado, o p passou para a aproximação normal (1000 réplicas), porque o p empírico tem piso que impede qualquer item de passar no Holm com 96 testes. O único "melhorou" (fg3a, V5_completo, p de Holm 0,048) só aparece com o método novo. Trate como indício, não como confirmação.

## 2. Probabilidade contra o mercado sem margem (consenso das casas americanas)

Brier na linha principal do consenso, última coleta antes do jogo. Positivo = o modelo erra mais que a casa. A coluna “combinação” mede se o modelo acrescenta algo ao mercado (regressão logística casa + modelo, deixando um dia de fora).

| Mercado | n | Brier casa | Δ oficial (V0) | Δ sombra (V3m) | Combinação − casa (V3m) | Peso do modelo |
|---|---|---|---|---|---|---|
| pts | 1286 | 0,2491 | 0,0103 [+0,0060; +0,0156] | 0,0106 [+0,0074; +0,0146] | 0,00012 [-0,0000; +0,0002] | -0,04 |
| reb | 1264 | 0,2475 | 0,0054 [+0,0014; +0,0095] | 0,0056 [+0,0014; +0,0099] | 0,00023 [-0,0003; +0,0008] | 0,10 |
| ast | 1135 | 0,2409 | 0,0067 [+0,0012; +0,0117] | 0,0074 [+0,0028; +0,0117] | 0,00063 [+0,0003; +0,0009] | 0,03 |
| fg3m | 1166 | 0,2422 | 0,0002 [-0,0028; +0,0039] | 0,0011 [-0,0024; +0,0054] | -0,00037 [-0,0019; +0,0017] | 0,44 |
| todos | 4851 | 0,2451 | 0,0058 [+0,0039; +0,0079] | 0,0063 [+0,0045; +0,0082] | -0,00002 [-0,0002; +0,0002] | 0,10 |

## 3. Retorno com as odds reais da Betano (12 a 17/12)

Uma entrada por jogador e mercado (a de maior valor esperado). Regra do painel: odd ≥ 1,50, odd ≥ odd mínima do motor e chance > casa sem margem + 12 p.p. IC 90% por reamostragem de datas.

| Variante | Critério | n | Acerto | Chance média | Odd média | Retorno por unidade |
|---|---|---|---|---|---|---|
| V0 | regra do painel | 299 | 50,8% | 67,1% | 1,86 | -6,2% [-10,8%; +1,2%] |
| V0 | valor esperado > 5%, odd ≥ 1,50 | 1005 | 37,4% | 46,2% | 3,30 | -6,2% [-13,6%; -0,4%] |
| V0 | lado do modelo na linha principal | 2036 | 55,0% | 58,7% | 1,76 | -3,9% [-6,2%; -1,9%] |
| V1 | regra do painel | 299 | 51,8% | 67,3% | 1,85 | -4,6% [-12,1%; +2,1%] |
| V1 | valor esperado > 5%, odd ≥ 1,50 | 1007 | 36,8% | 45,8% | 3,36 | -7,8% [-14,2%; -2,7%] |
| V1 | lado do modelo na linha principal | 2035 | 55,0% | 58,7% | 1,76 | -4,0% [-6,1%; -2,1%] |
| V3m | regra do painel | 304 | 49,0% | 67,3% | 1,86 | -9,6% [-16,7%; -2,3%] |
| V3m | valor esperado > 5%, odd ≥ 1,50 | 985 | 39,3% | 47,7% | 3,16 | -2,1% [-8,8%; +3,0%] |
| V3m | lado do modelo na linha principal | 2036 | 53,9% | 58,7% | 1,76 | -5,8% [-8,4%; -3,9%] |
| V4 | regra do painel | 320 | 50,6% | 66,9% | 1,86 | -6,5% [-13,5%; +0,5%] |
| V4 | valor esperado > 5%, odd ≥ 1,50 | 988 | 40,8% | 48,8% | 3,08 | -1,5% [-8,3%; +4,2%] |
| V4 | lado do modelo na linha principal | 2035 | 54,1% | 58,8% | 1,76 | -5,5% [-9,1%; -2,7%] |
| V5 | regra do painel | 311 | 51,1% | 67,0% | 1,86 | -5,6% [-11,3%; +2,0%] |
| V5 | valor esperado > 5%, odd ≥ 1,50 | 982 | 40,1% | 48,4% | 3,11 | -3,0% [-9,3%; +1,5%] |
| V5 | lado do modelo na linha principal | 2035 | 54,3% | 58,8% | 1,76 | -5,2% [-8,4%; -2,8%] |

## 4. O mercado exagera a forma recente?

Forma = (média dos últimos 10 − média da temporada) ÷ média da temporada. Inclinações por regressão; IC 90% por datas. “Linha segue a forma” > 0 quer dizer que a casa move a linha com a forma. “Real − linha” < 0 seria exagero da casa (quem está quente fica abaixo da linha).

| Mercado | n | Linha segue a forma | Real − linha | Real − oficial (V0) | Real − sombra (V3m) |
|---|---|---|---|---|---|
| pts | 1286 | 0,41 [+0,302; +0,510] | -0,16 [-0,435; +0,068] | -0,20 [-0,557; +0,085] | -0,20 [-0,521; +0,074] |
| reb | 1264 | 0,43 [+0,322; +0,502] | 0,11 [-0,102; +0,320] | 0,01 [-0,243; +0,230] | 0,02 [-0,200; +0,251] |
| ast | 1135 | 0,08 [+0,010; +0,175] | -0,02 [-0,210; +0,141] | -0,41 [-0,606; -0,204] | -0,41 [-0,597; -0,221] |
| fg3m | 1166 | 0,19 [+0,119; +0,254] | -0,07 [-0,364; +0,189] | -0,09 [-0,465; +0,196] | -0,09 [-0,450; +0,176] |
| todos | 4851 | 0,25 [+0,191; +0,299] | -0,03 [-0,205; +0,125] | -0,17 [-0,412; +0,020] | -0,17 [-0,392; +0,020] |

## 5. Pós-jogo: o efeito do adversário se confirmou?

Inclinação entre o fator previsto (antes do jogo) e o volume realizado contra o adversário, relativo ao volume neutro do jogador. 1 = confirmou na escala prevista; 0 = nada.

| Mercado | Componente | n | Desvio do fator | Inclinação (perfil) | Inclinação (defesa inteira) |
|---|---|---|---|---|---|
| pts | tsa | 1904 | 2,9% | 0,99 [+0,51; +1,48] | 0,98 [+0,51; +1,49] |
| fg3m | fg3a | 1820 | 5,3% | 0,77 [+0,33; +1,20] | 0,93 [+0,44; +1,43] |
| reb | reb | 1904 | 4,1% | 0,71 [+0,30; +1,03] | 0,66 [+0,18; +1,00] |
| ast | ast | 1902 | 5,4% | 0,48 [+0,00; +0,99] | 0,53 [+0,03; +1,10] |

Hipóteses geradas (não aplicadas):
- pts: o fator do adversário (tsa) se confirmou na escala prevista (inclinação 0.99, IC90 [+0.51, +1.48]), mas varia pouco entre adversários (desvio 2.9%).
- fg3m: o fator do adversário (fg3a) se confirmou na escala prevista (inclinação 0.77, IC90 [+0.33, +1.20]), mas varia pouco entre adversários (desvio 5.3%).
- reb: o fator do adversário (reb) se confirmou na escala prevista (inclinação 0.71, IC90 [+0.30, +1.03]), mas varia pouco entre adversários (desvio 4.1%).
- ast: sem evidência firme de que o fator do adversário (ast) antecipe o volume real nesta janela (inclinação 0.48, IC90 [+0.00, +0.99]).
- ast: a maior fonte dos erros fora da faixa 10–90 é volume (173 de 184 casos).
- fg3m: a maior fonte dos erros fora da faixa 10–90 é eficiencia (76 de 137 casos).
- pts: a maior fonte dos erros fora da faixa 10–90 é eficiencia (229 de 420 casos).
- reb: a maior fonte dos erros fora da faixa 10–90 é volume (230 de 268 casos).


## 6. Exemplos reais (replay com odds gravadas da Betano)

Cada linha segue a ordem do item 1: identidade (habitual), normalização (neutra), o que o adversário cede, efeito em % e unidades, contexto, esperado, faixa provável, e só então o mercado. “Real” é o resultado do jogo (✓/✗ na linha indicada). Contagem de classes por dia: 2026-12-16: sem valor 599, condicional 64, experimental 25, dados insuficientes 22; 2026-12-17: sem valor 125, condicional 20, experimental 4, dados insuficientes 4.


### LAC @ CHA · 16/12 21h00 (Brasília)

Mercados cobertos: condicional 4, experimental 1, sem valor 52, dados insuficientes 6.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Kris Dunn · rebotes | 3,9 / 4,2 | 3,4 | -8,1% / -5,9% | -8,1% = -0,28 un. | 0,07 un. (20,1 min) | 3,4 / 3,5 | 1–6 | Mais 2,5 @ 2,18 (1 min antes) | 60% / 63% / 42% | condicional | 2 ✗ |
| Ryan Kalkbrenner · assistências | 1,4 / 1,3 | 1,3 | +6,3% / +5,2% | +6,3% = 0,08 un. | 0,06 un. (16,4 min) | 1,5 / 1,4 | 0–3 | Mais 0,5 @ 1,65 (1 min antes) | 73% / 71% / 56% | condicional | 0 ✗ |
| Brook Lopez · pontos | 13,2 / 10,1 | 11,9 | -4,0% / -1,8% | -4,0% = -0,48 un. | 0,06 un. (24,9 min) | 11,6 / 12,1 | 4–20 | Mais 9,5 @ 1,90 (1 min antes) | 63% / 65% / 49% | condicional | 7 ✗ |
| Rui Hachimura · rebotes | 6,2 / 6,6 | 6,5 | -7,4% / -5,9% | -7,4% = -0,48 un. | -0,06 un. (30,7 min) | 6,0 / 6,3 | 3–10 | Mais 4,5 @ 1,72 (1 min antes) | 67% / 70% / 54% | condicional | 6 ✓ |
| Naz Reid · pontos | 17,1 / 16,4 | 19,1 | +2,7% / +2,3% | +2,7% = 0,51 un. | -0,37 un. (33,7 min) | 19,0 / 18,4 | 10–28 | Mais 16,5 @ 1,95 (1 min antes) | 62% / 57% / 47% | experimental | 7 ✗ |
| Coby White · assistências | 4,5 / 5,3 | 5,3 | +3,1% / +5,2% | +3,1% = 0,16 un. | -0,05 un. (29,8 min) | 5,3 / 5,3 | 2–9 | Mais 4,5 @ 1,91 (1 min antes) | 59% / 57% / 49% | sem valor | 2 ✗ |

### CLE @ ORL · 16/12 21h00 (Brasília)

Mercados cobertos: condicional 9, experimental 2, sem valor 39.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Desmond Bane · assistências | 3,0 / 3,5 | 3,1 | +3,8% / +3,8% | +3,8% = 0,12 un. | -0,07 un. (32,6 min) | 3,2 / 3,2 | 1–6 | Menos 3,5 @ 2,07 (1 min antes) | 61% / 62% / 45% | condicional | 3 ✓ |
| Meleek Thomas · pontos | 12,0 / 10,2 | 10,7 | -5,3% / -4,0% | -5,3% = -0,56 un. | 0,36 un. (21,2 min) | 10,5 / 10,9 | 3–18 | Mais 6,5 @ 1,75 (1 min antes) | 71% / 75% / 53% | condicional | 8 ✓ |
| Desmond Bane · rebotes | 3,6 / 2,7 | 3,3 | +0,1% / -1,9% | +0,1% = 0,00 un. | -0,08 un. (32,6 min) | 3,4 / 3,4 | 1–7 | Menos 3,5 @ 2,07 (1 min antes) | 57% / 57% / 45% | condicional | 3 ✓ |
| Jalen Suggs · rebotes | 5,6 / 5,8 | 5,7 | -2,4% / -1,9% | -2,4% = -0,14 un. | -0,06 un. (27,2 min) | 5,6 / 5,7 | 2–9 | Mais 4,5 @ 1,90 (1 min antes) | 62% / 63% / 49% | condicional | 3 ✗ |
| Goga Bitadze · pontos | 5,4 / 5,6 | 7,3 | +2,3% / +1,9% | +2,3% = 0,17 un. | 0,04 un. (24,5 min) | 7,6 / 7,4 | 1–15 | Menos 8,5 @ 1,85 (1 min antes) | 63% / 63% / 50% | condicional | 9 ✗ |
| Anthony Black · pontos | 14,1 / 11,4 | 12,5 | +1,1% / +1,9% | +1,1% = 0,14 un. | -0,21 un. (29,3 min) | 12,8 / 12,7 | 5–21 | Menos 14,5 @ 1,87 (1 min antes) | 62% / 63% / 49% | condicional | 7 ✓ |

### WAS @ BOS · 16/12 21h00 (Brasília)

Mercados cobertos: condicional 5, sem valor 54.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Jordan Walsh · assistências | 0,4 / 0,2 | 0,3 | +12,8% / +10,5% | +12,8% = 0,04 un. | 0,02 un. (15,5 min) | 0,5 / 0,5 | 0–2 | Menos 0,5 @ 2,12 (1 min antes) | 67% / 68% / 44% | condicional | 0 ✓ |
| Sam Hauser · cestas de 3 | 2,3 / 2,0 | 2,1 | -1,0% / -0,7% | -1,0% = -0,02 un. | 0,01 un. (21,1 min) | 2,1 / 2,1 | 0–4 | Menos 2,5 @ 2,00 (1 min antes) | 65% / 65% / 46% | condicional | 3 ✗ |
| Sam Hauser · pontos | 8,2 / 7,3 | 7,9 | +2,7% / +2,0% | +2,7% = 0,22 un. | 0,05 un. (21,1 min) | 8,5 / 8,3 | 2–16 | Menos 10,5 @ 1,82 (1 min antes) | 66% / 70% / 51% | condicional | 13 ✗ |
| AJ Dybantsa · rebotes | 7,5 / 8,7 | 8,3 | -4,1% / -2,8% | -4,1% = -0,34 un. | -0,20 un. (34,1 min) | 7,7 / 7,8 | 4–12 | Mais 6,5 @ 1,91 (1 min antes) | 62% / 62% / 49% | condicional | 5 ✗ |
| Sam Hauser · rebotes | 2,9 / 2,3 | 2,7 | +8,9% / +5,9% | +8,9% = 0,24 un. | 0,02 un. (21,1 min) | 3,0 / 2,8 | 1–6 | Menos 3,5 @ 1,82 (1 min antes) | 65% / 68% / 51% | condicional | 4 ✗ |
| Baylor Scheierman · cestas de 3 | 1,4 / 1,8 | 1,5 | +1,8% / -0,7% | +1,8% = 0,03 un. | 0,01 un. (21,5 min) | 1,6 / 1,5 | 0–3 | Menos 1,5 @ 2,10 (1 min antes) | 56% / 57% / 44% | sem valor | 2 ✗ |

### GSW @ IND · 16/12 21h00 (Brasília)

Mercados cobertos: condicional 3, experimental 2, sem valor 44, dados insuficientes 2.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Brandon Williams · assistências | 2,1 / 1,7 | 1,8 | +0,9% / +1,4% | +0,9% = 0,02 un. | 0,10 un. (15,9 min) | 1,9 / 2,0 | 0–4 | Menos 2,5 @ 1,82 (1 min antes) | 69% / 69% / 51% | condicional | 1 ✓ |
| Gui Santos · rebotes | 3,7 / 3,0 | 3,7 | +0,7% / +1,3% | +0,7% = 0,02 un. | 0,07 un. (22,0 min) | 3,8 / 3,8 | 1–7 | Menos 4,5 @ 1,87 (1 min antes) | 67% / 67% / 49% | condicional | 2 ✓ |
| Yaxel Lendeborg · pontos | 19,2 / 17,6 | 19,0 | -0,4% / -0,2% | -0,4% = -0,08 un. | -0,24 un. (32,3 min) | 18,8 / 18,9 | 9–28 | Menos 21,5 @ 1,83 (1 min antes) | 67% / 66% / 51% | condicional | 15 ✓ |
| Andrew Nembhard · assistências | 7,4 / 7,1 | 7,3 | +4,6% / +3,6% | +4,6% = 0,33 un. | -0,12 un. (31,6 min) | 7,5 / 7,2 | 4–12 | Mais 5,5 @ 1,65 (1 min antes) | 72% / 68% / 56% | experimental | 6 ✓ |
| Draymond Green · assistências | 6,0 / 4,5 | 5,8 | +0,7% / +1,4% | +0,7% = 0,04 un. | 0,00 un. (26,7 min) | 5,7 / 5,7 | 3–9 | Mais 4,5 @ 1,75 (1 min antes) | 65% / 64% / 53% | experimental | 5 ✓ |
| Pascal Siakam · rebotes | 5,6 / 5,0 | 5,0 | -2,0% / -0,5% | -2,0% = -0,10 un. | -0,07 un. (29,7 min) | 4,9 / 5,0 | 2–9 | Menos 5,5 @ 1,82 (1 min antes) | 63% / 61% / 51% | sem valor | 2 ✓ |

### PHX @ DET · 16/12 21h00 (Brasília)

Mercados cobertos: condicional 5, experimental 3, sem valor 38, dados insuficientes 4.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| John Collins · assistências | 0,8 / 0,9 | 0,9 | -2,2% / -2,4% | -2,2% = -0,02 un. | -0,00 un. (24,8 min) | 1,0 / 1,0 | 0–3 | Menos 1,5 @ 1,65 (1 min antes) | 74% / 73% / 56% | condicional | 2 ✗ |
| Daniss Jenkins · assistências | 4,4 / 4,2 | 4,3 | -1,2% / -2,4% | -1,2% = -0,05 un. | -0,09 un. (32,8 min) | 4,2 / 4,3 | 1–7 | Menos 5,5 @ 1,62 (1 min antes) | 74% / 72% / 57% | condicional | 5 ✓ |
| Duncan Robinson · rebotes | 1,9 / 1,9 | 2,0 | -0,4% / +0,3% | -0,4% = -0,01 un. | -0,03 un. (29,4 min) | 2,1 / 2,1 | 0–5 | Menos 2,5 @ 1,82 (1 min antes) | 65% / 65% / 51% | condicional | 3 ✗ |
| Daniss Jenkins · pontos | 15,0 / 16,2 | 15,9 | -2,4% / -0,3% | -2,4% = -0,38 un. | -0,32 un. (32,8 min) | 15,6 / 15,7 | 7–25 | Menos 17,5 @ 1,85 (1 min antes) | 64% / 64% / 50% | condicional | 14 ✓ |
| Khaman Maluach · assistências | 0,9 / 0,6 | 0,9 | -8,2% / -8,1% | -8,2% = -0,07 un. | 0,01 un. (22,2 min) | 0,9 / 1,0 | 0–2 | Menos 1,5 @ 1,53 (1 min antes) | 76% / 73% / 60% | condicional | 0 ✓ |
| Devin Booker · assistências | 5,0 / 4,7 | 4,9 | -9,9% / -8,1% | -9,9% = -0,48 un. | -0,09 un. (34,9 min) | 4,4 / 4,8 | 2–7 | Menos 4,5 @ 2,12 (1 min antes) | 57% / 49% / 44% | experimental | 4 ✓ |

### SAS @ TOR · 16/12 21h30 (Brasília)

Mercados cobertos: condicional 4, experimental 6, sem valor 44.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Harrison Barnes · rebotes | 1,3 / 1,6 | 1,4 | -4,4% / -4,4% | -4,4% = -0,06 un. | 0,12 un. (14,7 min) | 1,6 / 1,6 | 0–4 | Menos 2,5 @ 1,67 (31 min antes) | 77% / 76% / 55% | condicional | 0 ✓ |
| Allen Graves · rebotes | 3,7 / 5,1 | 4,1 | -1,0% / +0,2% | -1,0% = -0,04 un. | 0,04 un. (20,7 min) | 4,1 / 4,1 | 1–7 | Menos 4,5 @ 1,87 (10 min antes) | 62% / 62% / 49% | condicional | 7 ✗ |
| RJ Barrett · pontos | 20,3 / 20,6 | 20,6 | -4,7% / -3,1% | -4,7% = -0,96 un. | -0,45 un. (31,5 min) | 19,5 / 20,2 | 10–29 | Mais 16,5 @ 1,80 (10 min antes) | 64% / 67% / 51% | condicional | 17 ✓ |
| Dylan Harper · assistências | 4,2 / 4,1 | 3,7 | -3,4% / -2,9% | -3,4% = -0,13 un. | 0,04 un. (26,4 min) | 3,6 / 3,6 | 1–6 | Menos 4,5 @ 1,62 (10 min antes) | 70% / 69% / 57% | condicional | 7 ✗ |
| Jordan McLaughlin · rebotes | 1,5 / 1,4 | 1,6 | -5,2% / -4,4% | -5,2% = -0,08 un. | 0,16 un. (13,8 min) | 1,7 / 1,8 | 0–4 | Menos 1,5 @ 2,27 (31 min antes) | 57% / 51% / 41% | experimental | 6 ✗ |
| Allen Graves · pontos | 6,3 / 8,9 | 6,8 | -4,4% / -3,1% | -4,4% = -0,30 un. | 0,07 un. (20,7 min) | 6,9 / 7,1 | 1–13 | Menos 7,5 @ 2,00 (10 min antes) | 61% / 57% / 46% | experimental | 4 ✓ |

### DAL @ BKN · 16/12 21h30 (Brasília)

Mercados cobertos: condicional 5, experimental 1, sem valor 53.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Santi Aldama · pontos | 6,2 / 5,3 | 6,3 | -1,0% / +0,6% | -1,0% = -0,06 un. | 0,28 un. (17,2 min) | 6,6 / 6,7 | 1–13 | Menos 8,5 @ 1,98 (10 min antes) | 70% / 69% / 47% | condicional | 10 ✗ |
| Daniel Gafford · rebotes | 6,0 / 7,4 | 7,2 | -7,8% / -7,5% | -7,8% = -0,56 un. | -0,02 un. (27,5 min) | 6,5 / 7,0 | 3–11 | Menos 8,5 @ 1,72 (10 min antes) | 76% / 71% / 54% | condicional | 7 ✓ |
| Santi Aldama · cestas de 3 | 0,8 / 0,6 | 0,8 | +2,0% / +1,4% | +2,0% = 0,02 un. | 0,04 un. (17,2 min) | 0,9 / 0,9 | 0–2 | Menos 1,5 @ 1,65 (10 min antes) | 78% / 78% / 56% | condicional | 1 ✓ |
| Santi Aldama · assistências | 0,9 / 1,0 | 1,2 | +2,9% / +2,8% | +2,9% = 0,03 un. | 0,05 un. (17,2 min) | 1,3 / 1,3 | 0–3 | Menos 1,5 @ 1,93 (10 min antes) | 65% / 65% / 48% | condicional | 0 ✓ |
| Santi Aldama · rebotes | 3,1 / 2,8 | 3,4 | -8,3% / -7,5% | -8,3% = -0,28 un. | 0,13 un. (17,2 min) | 3,2 / 3,4 | 1–6 | Menos 4,5 @ 1,62 (10 min antes) | 76% / 72% / 57% | condicional | 1 ✓ |
| Day'Ron Sharpe · assistências | 3,9 / 4,0 | 4,2 | +5,1% / +4,1% | +5,1% = 0,21 un. | -0,04 un. (27,4 min) | 4,3 / 4,1 | 2–7 | Mais 3,5 @ 2,07 (10 min antes) | 60% / 57% / 45% | experimental | 6 ✓ |

### UTA @ CHI · 16/12 22h00 (Brasília)

Mercados cobertos: condicional 3, experimental 1, sem valor 38, dados insuficientes 4.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Brice Sensabaugh · rebotes | 3,7 / 3,8 | 4,5 | -2,2% / -1,6% | -2,2% = -0,10 un. | 0,02 un. (26,1 min) | 4,3 / 4,4 | 1–8 | Mais 3,5 @ 2,20 (4 min antes) | 59% / 60% / 42% | condicional | 13 ✓ |
| Brice Sensabaugh · pontos | 12,1 / 14,3 | 15,0 | -2,5% / -1,5% | -2,5% = -0,37 un. | 0,07 un. (26,1 min) | 14,5 / 14,8 | 6–24 | Mais 10,5 @ 1,82 (4 min antes) | 70% / 72% / 51% | condicional | 13 ✓ |
| Matas Buzelis · rebotes | 4,9 / 5,1 | 5,0 | -1,4% / -0,7% | -1,4% = -0,07 un. | -0,05 un. (28,2 min) | 4,9 / 4,9 | 2–9 | Menos 5,5 @ 1,85 (4 min antes) | 63% / 63% / 50% | condicional | 3 ✓ |
| Isaac Okoro · cestas de 3 | 1,0 / 1,1 | 1,1 | -6,1% / -3,2% | -6,1% = -0,07 un. | -0,00 un. (26,8 min) | 1,1 / 1,1 | 0–3 | Menos 1,5 @ 1,57 (4 min antes) | 71% / 69% / 59% | experimental | 2 ✗ |
| Brice Sensabaugh · cestas de 3 | 2,1 / 2,5 | 2,4 | -14,3% / -11,4% | -14,3% = -0,34 un. | 0,01 un. (26,1 min) | 2,1 / 2,4 | 0–4 | Mais 1,5 @ 1,88 (4 min antes) | 59% / 66% / 49% | sem valor | 1 ✗ |
| Jalen Smith · assistências | 2,4 / 2,8 | 2,6 | -4,0% / -3,6% | -4,0% = -0,10 un. | -0,01 un. (25,8 min) | 2,5 / 2,6 | 0–5 | Mais 1,5 @ 1,62 (4 min antes) | 68% / 70% / 57% | sem valor | 4 ✓ |

### MIA @ MEM · 16/12 22h00 (Brasília)

Mercados cobertos: condicional 3, experimental 2, sem valor 52.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Isaiah Stewart · assistências | 0,7 / 0,5 | 0,7 | +5,2% / +4,8% | +5,2% = 0,04 un. | 0,02 un. (19,9 min) | 0,9 / 0,8 | 0–2 | Menos 0,5 @ 2,65 (4 min antes) | 47% / 49% / 35% | condicional | 0 ✓ |
| Jerami Grant · pontos | 10,8 / 11,8 | 9,5 | +2,2% / +2,0% | +2,2% = 0,21 un. | 0,14 un. (20,3 min) | 10,1 / 10,0 | 3–18 | Menos 11,5 @ 1,88 (4 min antes) | 61% / 62% / 49% | condicional | 11 ✓ |
| Jerami Grant · rebotes | 1,8 / 1,2 | 1,5 | +1,5% / +1,4% | +1,5% = 0,02 un. | 0,03 un. (20,3 min) | 1,7 / 1,7 | 0–4 | Menos 2,5 @ 1,53 (4 min antes) | 74% / 74% / 61% | condicional | 0 ✓ |
| Bobby Portis Jr. · assistências | 1,1 / 0,4 | 0,7 | -1,9% / -3,2% | -1,9% = -0,01 un. | 0,03 un. (17,4 min) | 0,8 / 0,9 | 0–2 | Menos 0,5 @ 2,57 (4 min antes) | 48% / 48% / 36% | experimental | 1 ✗ |
| Bam Adebayo · rebotes | 8,6 / 9,8 | 8,7 | -8,2% / -6,4% | -8,2% = -0,72 un. | -0,13 un. (32,4 min) | 7,9 / 8,5 | 4–12 | Menos 8,5 @ 1,95 (4 min antes) | 60% / 54% / 47% | experimental | 5 ✓ |
| Jerami Grant · assistências | 1,8 / 1,6 | 1,5 | +5,5% / +4,8% | +5,5% = 0,09 un. | 0,02 un. (20,3 min) | 1,7 / 1,7 | 0–4 | Menos 1,5 @ 2,32 (4 min antes) | 51% / 53% / 40% | sem valor | 3 ✗ |

### SAC @ OKC · 16/12 22h00 (Brasília)

Mercados cobertos: condicional 3, experimental 1, sem valor 51.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Precious Achiuwa · pontos | 9,5 / 8,5 | 9,5 | +2,1% / +1,1% | +2,1% = 0,20 un. | 0,08 un. (21,9 min) | 9,8 / 9,7 | 3–17 | Mais 6,5 @ 1,88 (4 min antes) | 70% / 69% / 49% | condicional | 12 ✓ |
| Zach LaVine · rebotes | 4,0 / 4,7 | 4,4 | +4,6% / +3,4% | +4,6% = 0,20 un. | -0,09 un. (31,8 min) | 4,6 / 4,4 | 2–8 | Mais 3,5 @ 1,98 (4 min antes) | 62% / 59% / 47% | condicional | 3 ✗ |
| Darius Acuff Jr. · pontos | 25,5 / 24,6 | 26,8 | -0,0% / +1,1% | -0,0% = -0,01 un. | -0,72 un. (36,7 min) | 26,2 / 26,0 | 16–36 | Mais 23,5 @ 1,93 (4 min antes) | 62% / 62% / 48% | condicional | 10 ✗ |
| Darius Acuff Jr. · cestas de 3 | 3,1 / 2,8 | 3,2 | +13,0% / +12,4% | +13,0% = 0,41 un. | -0,09 un. (36,7 min) | 3,5 / 3,1 | 1–6 | Mais 2,5 @ 1,82 (4 min antes) | 65% / 59% / 51% | experimental | 0 ✗ |
| Kenrich Williams · assistências | 1,4 / 1,5 | 1,5 | +4,8% / +1,6% | +4,8% = 0,07 un. | -0,01 un. (24,4 min) | 1,7 / 1,6 | 0–4 | Menos 1,5 @ 2,12 (4 min antes) | 54% / 54% / 44% | sem valor | 3 ✗ |
| De'Andre Hunter · pontos | 15,0 / 16,5 | 16,0 | +3,0% / +1,1% | +3,0% = 0,49 un. | -0,40 un. (34,9 min) | 16,3 / 15,8 | 7–25 | Mais 13,5 @ 1,80 (4 min antes) | 63% / 60% / 51% | sem valor | 14 ✓ |

### NYK @ NOP · 16/12 22h00 (Brasília)

Mercados cobertos: condicional 5, experimental 3, sem valor 46.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Saddiq Bey · pontos | 14,2 / 9,9 | 12,8 | -8,6% / -6,9% | -8,6% = -1,10 un. | -0,15 un. (26,6 min) | 12,0 / 12,9 | 4–20 | Mais 8,5 @ 1,93 (4 min antes) | 72% / 75% / 48% | condicional | 15 ✓ |
| Yves Missi · rebotes | 8,4 / 8,4 | 7,8 | -1,3% / -1,6% | -1,3% = -0,10 un. | 0,14 un. (19,2 min) | 7,6 / 7,6 | 4–12 | Mais 5,5 @ 1,83 (4 min antes) | 73% / 72% / 51% | condicional | 1 ✗ |
| Derik Queen · assistências | 2,1 / 2,0 | 2,2 | -6,3% / -6,5% | -6,3% = -0,14 un. | 0,01 un. (23,2 min) | 2,1 / 2,3 | 0–4 | Menos 2,5 @ 1,93 (4 min antes) | 65% / 61% / 48% | condicional | 1 ✓ |
| Saddiq Bey · rebotes | 4,4 / 4,2 | 4,1 | -2,6% / -1,6% | -2,6% = -0,11 un. | -0,05 un. (26,6 min) | 4,1 / 4,1 | 1–7 | Mais 3,5 @ 2,20 (4 min antes) | 55% / 55% / 42% | condicional | 5 ✓ |
| Josh Hart · rebotes | 6,5 / 6,8 | 6,3 | +3,0% / +3,7% | +3,0% = 0,19 un. | -0,09 un. (30,6 min) | 6,4 / 6,2 | 3–10 | Menos 7,5 @ 1,78 (4 min antes) | 67% / 69% / 52% | condicional | 4 ✓ |
| Jalen Green · cestas de 3 | 1,2 / 1,2 | 1,4 | -4,4% / -3,1% | -4,4% = -0,06 un. | -0,02 un. (27,9 min) | 1,4 / 1,4 | 0–3 | Menos 1,5 @ 1,93 (4 min antes) | 63% / 60% / 48% | experimental | 3 ✗ |

### MIL @ HOU · 16/12 22h30 (Brasília)

Mercados cobertos: condicional 8, experimental 3, sem valor 42, dados insuficientes 6.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Ousmane Dieng · pontos | 5,6 / 7,3 | 6,1 | -1,8% / -1,4% | -1,8% = -0,11 un. | 0,16 un. (18,6 min) | 6,4 / 6,4 | 0–13 | Menos 8,5 @ 1,93 (20 min antes) | 71% / 71% / 48% | condicional | 12 ✗ |
| Ousmane Dieng · cestas de 3 | 0,9 / 1,3 | 1,0 | -2,5% / -1,3% | -2,5% = -0,02 un. | 0,02 un. (18,6 min) | 1,0 / 1,0 | 0–2 | Menos 1,5 @ 1,78 (20 min antes) | 74% / 73% / 52% | condicional | 2 ✗ |
| Ousmane Dieng · rebotes | 2,4 / 3,4 | 2,8 | -6,0% / -5,2% | -6,0% = -0,17 un. | 0,07 un. (18,6 min) | 2,8 / 2,9 | 0–6 | Menos 3,5 @ 1,90 (20 min antes) | 69% / 67% / 49% | condicional | 5 ✗ |
| Ousmane Dieng · assistências | 2,7 / 4,0 | 3,5 | -2,3% / -1,7% | -2,3% = -0,08 un. | 0,08 un. (18,6 min) | 3,4 / 3,4 | 1–6 | Menos 3,5 @ 2,18 (20 min antes) | 57% / 57% / 43% | condicional | 4 ✗ |
| AJ Green · pontos | 6,4 / 6,8 | 6,6 | -0,8% / -1,4% | -0,8% = -0,05 un. | 0,23 un. (17,3 min) | 6,9 / 6,9 | 1–13 | Menos 7,5 @ 1,95 (20 min antes) | 61% / 61% / 47% | condicional | 8 ✗ |
| Kel'el Ware · cestas de 3 | 0,9 / 1,3 | 1,2 | -1,5% / -1,3% | -1,5% = -0,02 un. | -0,01 un. (27,8 min) | 1,2 / 1,2 | 0–3 | Menos 1,5 @ 1,75 (20 min antes) | 67% / 66% / 53% | condicional | 0 ✓ |

### LAL @ MIN · 16/12 23h30 (Brasília)

Mercados cobertos: condicional 7, sem valor 46.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Quentin Grimes · pontos | 12,7 / 13,5 | 13,8 | -4,1% / -3,9% | -4,1% = -0,57 un. | -0,15 un. (31,4 min) | 13,4 / 14,0 | 6–22 | Mais 9,5 @ 1,90 (17 min antes) | 74% / 72% / 49% | condicional | 14 ✓ |
| Quentin Grimes · assistências | 3,0 / 3,8 | 3,5 | -8,4% / -8,2% | -8,4% = -0,29 un. | -0,04 un. (31,4 min) | 3,2 / 3,4 | 1–6 | Mais 2,5 @ 2,37 (17 min antes) | 59% / 63% / 39% | condicional | 1 ✗ |
| Trey Lyles · assistências | 1,1 / 1,1 | 1,2 | -0,0% / -0,3% | -0,0% = -0,00 un. | 0,01 un. (23,8 min) | 1,3 / 1,3 | 0–3 | Menos 1,5 @ 1,98 (17 min antes) | 65% / 66% / 47% | condicional | 2 ✗ |
| Jake LaRavia · assistências | 2,0 / 1,6 | 2,0 | -8,8% / -8,2% | -8,8% = -0,18 un. | 0,00 un. (25,8 min) | 1,9 / 2,1 | 0–4 | Mais 1,5 @ 2,40 (17 min antes) | 54% / 56% / 38% | condicional | 4 ✓ |
| Ziaire Williams · assistências | 1,5 / 1,0 | 1,4 | -9,1% / -8,2% | -9,1% = -0,12 un. | 0,02 un. (21,2 min) | 1,4 / 1,5 | 0–3 | Mais 0,5 @ 1,75 (17 min antes) | 68% / 72% / 53% | condicional | 0 ✗ |
| Rudy Gobert · rebotes | 10,2 / 9,3 | 10,6 | -3,0% / -2,6% | -3,0% = -0,32 un. | -0,17 un. (32,4 min) | 9,9 / 10,1 | 5–15 | Menos 11,5 @ 1,70 (17 min antes) | 69% / 67% / 54% | condicional | 5 ✓ |

### DAL @ PHI · 17/12 21h00 (Brasília)

Mercados cobertos: condicional 6, experimental 2, sem valor 46.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Naji Marshall · rebotes | 2,4 / 1,7 | 2,0 | -0,3% / -1,0% | -0,3% = -0,01 un. | 0,07 un. (21,8 min) | 2,2 / 2,2 | 0–5 | Menos 2,5 @ 2,07 (16 min antes) | 64% / 63% / 45% | condicional | 4 ✗ |
| Naji Marshall · assistências | 3,0 / 1,8 | 2,4 | +5,8% / +5,1% | +5,8% = 0,14 un. | 0,08 un. (21,8 min) | 2,5 / 2,4 | 0–5 | Menos 3,5 @ 1,78 (16 min antes) | 74% / 77% / 52% | condicional | 1 ✓ |
| Morez Johnson Jr. · pontos | 6,6 / 7,4 | 8,1 | -0,5% / -0,3% | -0,5% = -0,04 un. | 0,30 un. (22,1 min) | 8,2 / 8,2 | 2–15 | Menos 9,5 @ 1,93 (16 min antes) | 65% / 65% / 48% | condicional | 3 ✓ |
| Jaylen Brown · pontos | 21,4 / 22,3 | 19,0 | +0,3% / +1,5% | +0,3% = 0,05 un. | -0,31 un. (28,8 min) | 19,1 / 19,0 | 10–28 | Mais 15,5 @ 1,88 (16 min antes) | 67% / 66% / 49% | condicional | 6 ✗ |
| Naji Marshall · pontos | 10,3 / 8,7 | 9,7 | +0,1% / -0,3% | +0,1% = 0,01 un. | 0,33 un. (21,8 min) | 10,0 / 9,9 | 3–17 | Menos 12,5 @ 1,75 (16 min antes) | 70% / 70% / 53% | condicional | 15 ✗ |
| Morez Johnson Jr. · rebotes | 4,9 / 5,5 | 5,7 | -2,7% / -1,0% | -2,7% = -0,16 un. | 0,20 un. (22,1 min) | 5,4 / 5,5 | 2–9 | Menos 6,5 @ 1,72 (16 min antes) | 69% / 68% / 54% | condicional | 2 ✓ |

### POR @ IND · 17/12 21h00 (Brasília)

Mercados cobertos: condicional 1, experimental 2, sem valor 43, dados insuficientes 4.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Pascal Siakam · pontos | 22,1 / 20,7 | 19,9 | -2,7% / -1,3% | -2,7% = -0,53 un. | 0,10 un. (28,8 min) | 19,4 / 19,7 | 10–28 | Menos 21,5 @ 1,87 (16 min antes) | 64% / 62% / 49% | condicional | 18 ✓ |
| Pascal Siakam · assistências | 3,5 / 3,0 | 3,0 | -10,2% / -8,7% | -10,2% = -0,31 un. | 0,01 un. (28,8 min) | 2,8 / 3,1 | 1–5 | Menos 3,5 @ 1,72 (16 min antes) | 69% / 63% / 54% | experimental | 3 ✓ |
| Pascal Siakam · rebotes | 5,5 / 4,5 | 4,6 | -4,0% / -2,7% | -4,0% = -0,19 un. | 0,02 un. (28,8 min) | 4,5 / 4,7 | 2–8 | Menos 5,5 @ 1,67 (16 min antes) | 68% / 66% / 55% | experimental | 1 ✓ |
| Andrew Nembhard · assistências | 7,3 / 6,9 | 7,1 | -9,8% / -8,7% | -9,8% = -0,69 un. | 0,01 un. (31,6 min) | 6,3 / 7,0 | 3–10 | Menos 6,5 @ 2,10 (16 min antes) | 56% / 48% / 44% | sem valor | 9 ✗ |
| Deni Avdija · assistências | 6,2 / 6,4 | 6,5 | -1,5% / +0,7% | -1,5% = -0,10 un. | -0,11 un. (33,5 min) | 6,3 / 6,3 | 3–10 | Menos 6,5 @ 2,07 (16 min antes) | 56% / 56% / 45% | sem valor | 7 ✗ |
| Andrew Nembhard · pontos | 13,3 / 9,7 | 12,7 | -1,7% / -1,3% | -1,7% = -0,21 un. | 0,01 un. (31,6 min) | 12,5 / 12,5 | 5–21 | Menos 13,5 @ 1,93 (16 min antes) | 58% / 58% / 48% | sem valor | 10 ✓ |

### ATL @ DEN · 17/12 23h00 (Brasília)

Mercados cobertos: condicional 13, sem valor 36.

| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Nikola Jokić · rebotes | 10,4 / 10,4 | 9,7 | -1,1% / -0,5% | -1,1% = -0,11 un. | -0,21 un. (33,7 min) | 9,4 / 9,4 | 5–14 | Menos 11,5 @ 1,93 (20 min antes) | 74% / 73% / 48% | condicional | 11 ✓ |
| Trevon Brazile · rebotes | 4,4 / 3,2 | 4,2 | +0,8% / -0,5% | +0,8% = 0,03 un. | 0,12 un. (18,9 min) | 4,2 / 4,2 | 1–8 | Menos 6,5 @ 1,67 (20 min antes) | 83% / 83% / 55% | condicional | 9 ✗ |
| Trevon Brazile · cestas de 3 | 0,7 / 0,8 | 0,6 | -1,3% / -0,8% | -1,3% = -0,01 un. | 0,02 un. (18,9 min) | 0,7 / 0,7 | 0–2 | Menos 0,5 @ 2,40 (20 min antes) | 56% / 55% / 38% | condicional | 1 ✗ |
| Trevon Brazile · assistências | 0,3 / 0,2 | 0,3 | +3,7% / +3,8% | +3,7% = 0,01 un. | 0,01 un. (18,9 min) | 0,5 / 0,5 | 0–2 | Menos 0,5 @ 1,87 (20 min antes) | 69% / 70% / 50% | condicional | 0 ✓ |
| Jamal Murray · assistências | 5,1 / 4,4 | 4,6 | +2,6% / +3,8% | +2,6% = 0,12 un. | -0,11 un. (33,8 min) | 4,7 / 4,6 | 2–8 | Menos 5,5 @ 1,93 (20 min antes) | 66% / 68% / 48% | condicional | 10 ✗ |
| Luguentz Dort · assistências | 1,3 / 0,6 | 1,0 | +3,8% / +5,4% | +3,8% = 0,04 un. | 0,01 un. (23,6 min) | 1,2 / 1,2 | 0–3 | Menos 1,5 @ 1,85 (20 min antes) | 68% / 69% / 50% | condicional | 4 ✗ |
