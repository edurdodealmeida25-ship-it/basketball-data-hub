# Sombra M5: arremesso de 3 de recepção × defesa (03/12/2026)

Pedido do Eduardo em 03/12, a partir do gráfico "Catch & Shoot Matchups" da M.C. Analytics (02/12). Ele pediu para testar a ideia e incorporá-la ao modelo se fosse válida.

## Como o BDH mede (números próprios, sem copiar a fonte)

- Arremesso de recepção é a tentativa de 3 que a ESPN marca como "Jump Shot", ou seja, sem pullup, step back nem fade away. 98% das cestas desse tipo têm assistência. Os volumes batem com o gráfico: Tristan da Silva tem 6,6 (6,2 no gráfico), Ja'Kobe Walter 5,3 (5,5) e Michael Porter Jr. 4,5 (4,2).
- Defesa é o número de tentativas de recepção que o adversário cede por jogo. Esse número é encolhido para a liga com K = 10 jogos e dividido pela média da liga.
- Quadrantes:
  - UR: volume acima da média e defesa fraca.
  - UL: volume acima da média e defesa forte.
  - LR e LL: pouco volume, que servem de controle.
- O motor já usa a concessão de cestas de 3 do adversário (dfac_fg3m). A pergunta do estudo é se o recorte de recepção acrescenta algo além disso.

## Resultado histórico (research/analysis/a13_catch_shoot.py)

O estudo cobre 37.490 jogador-jogos de arremessadores (5 ou mais jogos e 3 ou mais 3PA por jogo). A base de comparação é a média de 3PM do jogador multiplicada pela concessão de 3 do adversário.

| Recorte | Resíduo UR | Resíduo UL | Linha sintética UR | Linha sintética UL |
|---|---|---|---|---|
| DESENV (23-24 e 24-25) | −0,03 | −0,05 | 45,7% | 41,2% |
| VALID (25-26) | −0,14 | −0,13 | 44,4% | 39,4% |
| TESTE (26-27) | −0,13 | −0,09 | 40,1% | 40,3% |

- Depois de descontar a concessão de 3 que o motor já usa, defesa fraca e defesa forte deixam o mesmo resíduo. Os intervalos de 90% se sobrepõem nos três recortes.
- Na linha sintética, UR fica cerca de 5 p.p. acima de UL em DESENV e em VALID, mas empata no TESTE. Essa vantagem vem da concessão geral de 3, que o motor já conhece.
- O termo de recepção foi ajustado em DESENV e aplicado fora da amostra. Ele não reduziu o erro: o MSE variou +0,04% na VALID e +0,13% no TESTE. A régua da ablação pede ganho de 0,5% ou mais.

## Contra a casa (research/analysis/a13b_book_check.py)

Nas rodadas de 30/11 a 02/12, com a linha de consenso da casa:
- UR acertou 13 de 26 Overs (50%), contra 49,7% implícitos. O retorno foi de −1,1 unidade.
- Quando o V7.1 também estava acima da linha, foram 9 de 21.

No gráfico de 02/12, conferido com os quadrantes do próprio gráfico, UR foi 7 de 10 Overs e LL foi 8 de 11. Foi uma rodada boa para os dois quadrantes e não separa um do outro.

## Decisão

O sinal não passou, então não entra no motor. Fica gravado como sombra M5 em `ops/shadow_cs.py`, com as regras congeladas em `ops/shadow_cs.json`.
- **Gravação:** acontece no T-60 e no T-30 que têm odds.
- **Conferência:** acontece na auditoria da manhã e vai para `ops/sombra_cs_avaliacao.csv`.
- **Base própria:** fica em `records/ops/pbp_cs/<data>.csv`.
- **Revisão:** como nas sombras M1–M4, só com padrão em 70% de 10 ou mais rodadas e 150 ou mais casos.
