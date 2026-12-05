# E1 — minutos pela escalação confirmada (pré-registro, retrospectivo)

Congelado em 05/12/2026, antes de rodar com DESENV 2023-25. Autorizado por Eduardo em 05/12 às 22h22Z
(cartão "Autorizar o E1 (retrospectivo)"). **Só pesquisa**: o V3, o V7.1, os registros, as sombras e a operação
não mudam. A sombra prospectiva (T-30/T-15) só vem com um novo OK.

## Pergunta
Saber no T-30 quem é titular hoje (escalação confirmada da NBA) melhora os minutos do V3 e, pela cadeia
minutos → produção do V7.1, a projeção de pontos, além do que a ausência já explica?

## Dados
- Box score da NBA (billmill, `scripts/normalize_cloud.py`), temporada regular 2023-24 a 2026-27.
- Titularidade histórica: flag de titular da ESPN (`research/data/pbp/*_players.csv.gz`, branch de pesquisa
  `claude/project-thread-ph9tpd`), casada ao `player_id` da NBA pelo vetor (fga, fgm, fta, ftm, reb) no time-jogo
  (`starters.py`). Exigência: cobertura ≥ 99% por temporada.
- Elegíveis: os mesmos do V7.1 (≥ 10 jogos na temporada, mesmo time, V3 presente, jogou).

## Variáveis (todas conhecidas no T-30)
- `st`: titular hoje. `st_rec`: fração de titularidade nas 5 aparições anteriores (mín. 3), senão o jogo anterior.
- `dst = st − st_rec`; papel grande = `v3_min ≥ 28`.
- `redis_min_or`: redistribuição de minutos do próprio motor dado quem jogou — controle de **ausência** (teto:
  usa a ausência realizada, que é mais do que o boletim sabe).

## Variantes (parâmetros em `e1_params.json`)
| Variante | Minutos |
|---|---|
| BASE | V3 |
| AUS (controle) | V3 + ausência |
| TIT | V3 + dst × papel |
| TIT+AUS | V3 + dst × papel + ausência |
| PLACEBO (controle) | igual ao TIT, com os titulares embaralhados dentro do time-jogo |
| TIT+TAXA | minutos do TIT + fator de produção por minuto para promovidos |

Minutos: ridge (α = 1, `challengers.model.fit_lin`) ajustado só no DESENV (2023-24 e 2024-25).
Produção: a média do V7.1 (V3 + decomposição) com os minutos de cada variante, reajustada exatamente como o
baseline (VALID: ajuste no DESENV; TESTE: ajuste no DESENV + VALID). Referência simples: taxa da temporada × minutos.

## Critérios
**Sucesso retrospectivo** (VALID 2025-26 **e** TESTE 2026-27 até 28/11):
- minutos: MAE ≤ −3% contra o V3, IC 95% (bootstrap por data) abaixo de 0;
- pontos: MAE ≤ −0,5% contra o V7.1, IC 95% abaixo de 0;
- TIT+AUS melhora os minutos em ≥ 2 pp além do AUS.

**Rejeição** (basta uma):
- IC dos minutos no TESTE cruza 0;
- o ganho só aparece com a ausência (TIT sozinho não passa no VALID);
- o placebo reproduz ≥ 50% do ganho em minutos;
- cobertura do casamento < 99%.

O VALID escolhe entre TIT, TIT+AUS e TIT+TAXA pelo menor erro de pontos. O TESTE é consultado uma vez.

## Depois (fora deste OK)
Sombra no T-30/T-15 com a escalação "Confirmed" coletada desde 04/12: ≥ 10 rodadas e ≥ 1.500 jogador-jogos;
rejeita se "Expected" e "Confirmed" divergirem em > 25% dos titulares.
