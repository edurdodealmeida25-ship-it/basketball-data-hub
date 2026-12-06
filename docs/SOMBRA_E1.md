# Sombra E1 — minutos pela escalação confirmada

Pré-registrada em 05/12/2026; autorizada pelo Eduardo em 06/12/2026 ("Autorizar a sombra"). Só registro e conferência:
V3, V7.1, cartões, seleções, múltipla e as outras sombras não mudam.

## Origem
Retrospectivo em `research/e1` (pré-registro `research/e1/PREREGISTRO_E1.md`). Variante TIT (titularidade sozinha, sem a
ausência realizada): minutos −4,4% (VALID 2025-26) e −3,8% (TESTE 2026-27) contra o V3; pontos −1,1% nas duas contra o V7.1.
Os modelos ficam congelados em `ops/e1_sombra.json` (copiados de `research/e1/out/e1_congelado.json`).

## Rotina
| Quando | O quê | Arquivo |
|---|---|---|
| Manhã (PRELIMINAR) | titulares de cada jogo encerrado da temporada (ESPN), uma vez por data | `records/ops/e1_tit/<data>.csv` |
| Manhã (PRELIMINAR) | taxas por minuto do V7.1 dos jogadores do dia (motor congelado) | `reports/<d>/BDH_<d>_E1BASE.csv` |
| T-30 e T-15 | titular hoje (escalação da NBA desta execução) − titular nas últimas 5 aparições; minutos e produção da sombra | `reports/<d>/BDH_<d>_<MODO>_SOMBRAE1_<stamp>.csv` |
| Manhã seguinte | último registro pré-jogo de cada jogador × resultado; bloco "Sombra E1" na auditoria | `ops/e1_sombra_avaliacao.csv` |

## Régua
- ≥ 10 rodadas e ≥ 1.500 jogador-jogos.
- Minutos ≤ −3% contra o V3 e pontos ≤ −0,5% contra o mesmo modelo congelado com os minutos do V3, IC 95% (bootstrap por rodada) abaixo de 0.
- Rejeita se os titulares "Expected" da primeira escalação do dia divergirem dos "Confirmed" em mais de 25%.
- Também mostra pontos contra a média do V7.1 publicada (informativo).
