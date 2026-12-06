# Incidente 05/12: coletas de odds pré-jogo sobrescritas

**O que houve.** A segunda janela T-60/T-30 da noite (MEM@POR) não gerou SELECOES próprias. O `odds_compare.py` reaproveitou
as SELECOES da primeira janela e buscou BOS@DET de novo com o jogo já em andamento (início 00h30Z), regravando:

| arquivo | original (pré-jogo) | sobrescrito por |
|---|---|---|
| T60_ODDS_RAW/COMPARA_20261205T225503Z | 12c0eb9, coleta 22h55Z | 1e3c757 (run 47592582203), coleta 01h22Z |
| T30_ODDS_RAW/COMPARA_20261205T235134Z | 358346d, coleta 23h51Z | 3a1197e (run 47597302691), coleta 02h17Z |

**Restauro (06/12, aprovado pelo Eduardo).** Os arquivos em `reports/2026-12-05/` voltaram ao conteúdo pré-jogo dos commits
originais. As versões pós-início e a página `*_ODDS_*.html` criada por elas ficam em `pos_inicio/` só como registro, fora
do alcance dos leitores do dia. Correção de código: PR #50 (nunca sobrescreve, pula jogo iniciado, só SELECOES da execução).

**Reauditoria** (`reauditoria.csv`). Os livros (`ops/selecoes_preco.csv`, `ops/selecoes_resultado.csv`,
`mercado/clv/nba/`) gravam uma vez por rodada e não foram alterados; a correção de 05/12 vale por este adendo.
- A1: Tatum e Queta (reb Over 6,5) passam de `sem_coleta` para `fora_da_faixa` (casas em 7,5). Seleções oficiais: 0 antes e depois.
- A2: linha da casa 7,5; prob. casa sem margem Tatum 54,4%, Queta 47,1%; ambas não bateram (6 reb).
- CLV: Isaiah Joe under 3,5 = −3,3% (preço); Queta over 6,5 = +1,0 ponto (linha subiu de 6,5 para 7,5).
- MEM@POR (Kris Murray): nunca houve coleta pré-jogo; continua sem fechamento, irrecuperável.

Motor V3/V7.1 e regras de seleção não foram afetados.
