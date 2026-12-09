# P2-C convergência — EXPLORATÓRIO (não decide) 2026-12-03 a 2026-12-09

## Integridade dos dados (cobertura e exclusões)
- Universo M3 gravado: 1298 linhas; sem resultado (não jogou/sem box): 6.
- Depois de ficar só com a última gravação anterior ao início (por evento, jogador, métrica e lado): 1292 (fora 0).
- Devoluções (resultado igual à linha) excluídas: 0.
- Classificações lidas: 1759; sem execução prospectiva correspondente (descartadas): 0; marcadas como reconstrução (descartadas): 0.
- Unidas à classificação da mesma edição: 861 de 1292 (67%); sem classificação correspondente: 431 (jogadores fora da classificação do confronto; não podem ter convergência e ficam fora do universo).
- Seleções oficiais na MESMA linha avaliada (evento, jogador, métrica, lado e linha): 4.
- Linha da casa da manhã: 1072 linhas com resultado; devoluções excluídas: 0.
- Classificações lidas: 2552; sem execução prospectiva correspondente (descartadas): 0; marcadas como reconstrução (descartadas): 0.
- Linha da casa unida à classificação da manhã (mesmo evento): 605 de 1072.

Universo das linhas do motor (faixa 0.55–0.67): 861 linhas, 5 rodadas, 18 jogos; com convergência 35.
## Primária
Diferença estratificada (com − sem): -32.9 p.p.; IC90 por jogo -46.4 a -18.1; por rodada -47.9 a -22.1; por jogador -47.4 a -17.9.
**Leitura: INCONCLUSIVO (amostra abaixo do mínimo pré-registrado).**

## S1. Componentes e quantidade de indicadores a favor do lado
| recorte | n | chance % | acerto % |
|---|---|---|---|
| I=sim | 123 | 62.9 | 64.2 |
| I=não | 738 | 62.6 | 63.4 |
| A=sim | 243 | 62.4 | 60.1 |
| A=não | 618 | 62.8 | 64.9 |
| Mo=sim | 130 | 62.9 | 63.1 |
| Mo=não | 731 | 62.6 | 63.6 |
| conv=sim | 35 | 62.0 | 34.3 |
| conv=não | 826 | 62.7 | 64.8 |
| 0 indicador(es) | 532 | 62.7 | 63.2 |
| 1 indicador(es) | 188 | 62.5 | 64.9 |
| 2 indicador(es) | 115 | 63.0 | 71.3 |
| 3 indicador(es) | 26 | 62.0 | 26.9 |
Inclinação (log-odds por indicador a mais, controlando mercado, lado, faixa e chance): -0.055; IC90 -0.257 a +0.177.

## S2. Retirada individual (diferença estratificada da variante × regra vigente)
| variante | n marcado | dif. p.p. [IC90 jogo] |
|---|---|---|
| conv | 35 | -32.9 [-45.4 a -18.9] |
| sem_I | 243 | -5.2 [-15.2 a +4.7] |
| sem_A | 123 | -0.3 [-8.9 a +7.9] |
| sem_Mo | 37 | -29.3 [-41.5 a -15.5] |

## S3. Independência dos indicadores (Spearman)
```
          si    sa  chance  score
si      1.00  0.12    0.06   0.14
sa      0.12  1.00    0.04   0.11
chance  0.06  0.04    1.00  -0.01
score   0.14  0.11   -0.01   1.00
```

- só I: sI -0.077
- só A: sA -0.047
- I e A juntos: sI -0.069, sA -0.041

## S4. Concentração (só com convergência)
| recorte | n | acerto % |
|---|---|---|
| metric=ast | 7 | 14.3 |
| metric=fg3m | 4 | 75.0 |
| metric=pts | 13 | 46.2 |
| metric=reb | 11 | 18.2 |
| side=Over | 26 | 30.8 |
| side=Under | 9 | 44.4 |
| _b=[0.55, 0.59) | 9 | 44.4 |
| _b=[0.59, 0.63) | 8 | 37.5 |
| _b=[0.63, 0.67) | 18 | 27.8 |
Jogadores com convergência: 31; com 3 ou mais linhas: 1.

## S5. Na linha da casa da manhã (604 linhas)
Logística: acerto ~ mercado + lado + faixa + prob. da casa (logit) + distância da linha + flag.
- conv: n 22, acerto 36.4% × 51.5%; coef. -0.663 [IC90 -1.455 a +0.167]
- sel: menos de 5 linhas; sem estimativa.

## S6. Referências
- Brier motor 0.2541 × casa 0.2463; Δ +0.0078 [IC90 +0.0032 a +0.0129].
- Com convergência na linha da casa: motor 58.0%, casa 52.2%, acerto 36.4%, retorno -0.355/un.
- Média da temporada: lado da média acerta 51.8% × lado do motor 52.0% (n 446).