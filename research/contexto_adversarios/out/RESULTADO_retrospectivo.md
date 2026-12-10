# Forma recente × adversários enfrentados — avaliação retrospectivo

Pré-registro: research/contexto_adversarios/PREREGISTRO.md. Posições: {'posicoes': 648, 'cobertura_vinculo': {'2025-26': 0.983, '2026-27': 0.963}}.

## 1. Primária — precisão fora da amostra (MAE, mesmos casos para todos os modelos)
Calibração: 2025-26 (coeficientes). Teste: 2026-27 até 2026-12-09 (nunca usado para ajustar).
| Mercado | n teste | MAE M0 base | M1 atual | M2 integrada | M1i coletiva integrada | M2s posição separada | ΔM2×M1 | coef. M1 | coef. M2 |
|---|---|---|---|---|---|---|---|---|---|
| pts | 1725 | 4.991 | 4.986 | 5.027 | 4.985 | 5.025 | +0.81% | [0.3419, 0.9528] | [0.3425, 0.6277] |
| reb | 1672 | 1.981 | 1.976 | 1.976 | 1.976 | 1.976 | +0.02% | [0.2542, 0.8484] | [0.2539, 0.4467] |
| ast | 1396 | 1.613 | 1.614 | 1.627 | 1.615 | 1.627 | +0.76% | [0.3362, 0.8108] | [0.3444, 0.5824] |
| fg3m | 1445 | 1.163 | 1.163 | 1.167 | 1.164 | 1.167 | +0.34% | [0.1726, 0.4007] | [0.1721, 0.399] |

**Agregado (pesos iguais por mercado): ΔMAE M2 × M1 = +0.48% (IC90 por jogo +0.23% a +0.73%), n = 6238. Veredito: REFUTADA: ganho relevante descartado (IC90 não alcança o ganho mínimo).**

## 2. S1 — persistência do excesso recente por síntese (interpretação)
Persistência = inclinação de (real − habitual) sobre (L5 − habitual), sem intercepto; 1 = o excesso continua inteiro, 0 = some. Mercados juntos, normalizados pelo habitual.

**calibração 2025-26 (retrospectivo)**

| Síntese | n | persistência | IC90 |
|---|---|---|---|
| estrutural | 18429 | 0.42 | 0.38 a 0.45 |
| mesma evidência | 60 | 0.89 | -0.02 a 1.71 |
| contexto contradiz | 103 | -0.21 | -1.01 a 0.57 |
| sem explicação | 19950 | 0.20 | 0.17 a 0.23 |
| sem tendência | 15397 | 0.20 | 0.04 a 0.35 |

**teste 2026-27 (fora da amostra)**

| Síntese | n | persistência | IC90 |
|---|---|---|---|
| estrutural | 1708 | 0.28 | 0.15 a 0.41 |
| mesma evidência | 9 | — | — |
| contexto contradiz | 19 | — | — |
| sem explicação | 2397 | 0.18 | 0.08 a 0.27 |
| sem tendência | 2105 | 0.21 | -0.23 a 0.62 |
## 3. S2 — linhas reais das casas (manhã, sem margem) e convergência
Integridade (leitura da P2, sem alteração): Universo M3 gravado: 1439 linhas; sem resultado (não jogou/sem box): 6. | Depois de ficar só com a última gravação anterior ao início (por evento, jogador, métrica e lado): 1433 (fora 0). | Devoluções (resultado igual à linha) excluídas: 0. | Classificações lidas: 1759; sem execução prospectiva correspondente (descartadas): 0; marcadas como reconstrução (descartadas): 0. | Unidas à classificação da mesma edição: 910 de 1433 (64%); sem classificação correspondente: 523 (jogadores fora da classificação do confronto; não podem ter convergência e ficam fora do universo). | Seleções oficiais na MESMA linha avaliada (evento, jogador, métrica, lado e linha): 5. | Linha da casa da manhã: 1072 linhas com resultado; devoluções excluídas: 0. | Classificações lidas: 2552; sem execução prospectiva correspondente (descartadas): 0; marcadas como reconstrução (descartadas): 0. | Linha da casa unida à classificação da manhã (mesmo evento): 605 de 1072.

**Linha da casa (manhã)** — 604 linhas, 6 rodadas. Linhas em que a forma recente aponta o lado da linha, por síntese (acerto − probabilidade de referência 'ph'):

| Síntese | n | acerto | referência | diferença | com convergência (n / acerto) |
|---|---|---|---|---|---|
| contexto contradiz | 1 | 100.0% | 44.8% | +55.2 p.p. | 0 |
| estrutural | 97 | 49.5% | 51.1% | -1.6 p.p. | 11 / 45% |
| mesma evidência | 1 | 0.0% | 52.8% | -52.8 p.p. | 0 |
| sem explicação | 89 | 59.6% | 52.2% | +7.4 p.p. | 11 / 27% |

Critério S2: 1 linhas 'mesma evidência' (< 60): INCONCLUSIVO (amostra insuficiente). Segue prospectivo 10–19/12, leitura em 20/12.

**Universo de linhas do motor (M3) — convergência da P2** — 910 linhas, 6 rodadas. Linhas em que a forma recente aponta o lado da linha, por síntese (acerto − probabilidade de referência 'chance'):

| Síntese | n | acerto | referência | diferença | com convergência (n / acerto) |
|---|---|---|---|---|---|
| contexto contradiz | 1 | 100.0% | 65.2% | +34.8 p.p. | 0 |
| estrutural | 124 | 64.5% | 63.7% | +0.8 p.p. | 19 / 42% |
| mesma evidência | 1 | 100.0% | 62.4% | +37.6 p.p. | 0 |
| sem explicação | 142 | 66.2% | 61.7% | +4.5 p.p. | 20 / 30% |