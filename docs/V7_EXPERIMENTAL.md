# BDH V7 experimental — módulos desafiantes

Status: **experimental, nada promovido**. O V3 (`models/bdh_motor_v3.py`) continua sendo o baseline e não foi alterado.
Origem: análise independente da rodada de 29/11/2026.

## O que foi adicionado

| Arquivo | Função |
|---|---|
| `challengers/bdh_io.py` | Padronização de IDs (int64), `game_id`, datas, mando, horário de início em UTC; registro de execução com `run_id`, commit e hashes; aborta se a saída vier vazia. |
| `challengers/availability.py` | Validação do arquivo de status pré-jogo (fora, dúvida, provável, limite de minutos, escalação). Só `out` invalida a projeção; o resto marca como condicional. |
| `challengers/features.py` | Variáveis ponto-no-tempo: minutos, volume por minuto, eficiência regularizada, mudança de função, concessão por métrica e por 100 posses, ritmo, concessão por função com encolhimento, similaridade de adversários por métrica, confronto direto contextualizado, descanso/mando/desnível, proxy de disponibilidade e redistribuição. |
| `challengers/model.py` | Dois estágios (minutos → métricas) ajustados em conjunto; PRA = P + R + A; intervalos e probabilidades empíricas. |
| `scripts/backtest_v7.py` | Backtest retrospectivo com ablação, na mesma amostra do V3. |
| `scripts/project_v7.py` | Projeção prospectiva **sombra** (V3 e desafiantes lado a lado; nada substitui o V3). |
| `scripts/sync_drive.py` | Envio ao Drive por conta de serviço. **Não executado** — depende de credencial. |
| `.github/workflows/bdh-v7-backtest.yml` | Execução manual do backtest na nuvem. |

## Desenho do teste

- Treino: 2023-24 + 2024-25 (41.832 linhas). Validação: 2025-26 (21.136). Holdout: 2026-27 até 28/11 (2.128).
- Amostra: exatamente a do V3 (jogador com 10+ jogos na temporada, no mesmo time do jogo anterior, que jogou). A réplica do V3 bate com o motor original (diferença 0,0 no replay de 27/11, 205 jogadores).
- Validação: modelo ajustado só no treino. Holdout: reajustado em treino + validação, mesma especificação.
- Intervalos de 95% por reamostragem de datas de jogo (400 repetições).
- Critério definido antes de olhar o holdout: um módulo "melhorou" se o ganho é significativo na validação **e** se confirma no holdout; "precisa de mais evidência" se só a validação confirma; "não agregou" se não há ganho em nenhum dos dois.

## Resultado resumido (V3 → modelo completo)

| Métrica | MAE validação | MAE holdout | RMSE validação | RMSE holdout |
|---|---|---|---|---|
| Pontos | 4,656 → 4,605 (−0,051; IC −0,069 a −0,032) | 4,748 → 4,719 (−0,029; IC −0,078 a +0,025) | −0,106 (IC −0,130 a −0,085) | −0,084 (IC −0,143 a −0,025) |
| Rebotes | 1,913 → 1,898 (−0,015; IC −0,021 a −0,009) | 1,939 → 1,940 (+0,001; IC −0,011 a +0,014) | −0,033 (IC −0,042 a −0,024) | −0,016 (IC −0,030 a −0,002) |
| Assistências | 1,366 → 1,360 (−0,006; IC −0,011 a −0,002) | 1,404 → 1,411 (+0,007; IC −0,002 a +0,015) | −0,024 (IC −0,030 a −0,018) | −0,009 (IC −0,019 a +0,001) |
| Bolas de três | 0,903 → 0,904 (+0,001; IC −0,002 a +0,003) | 0,986 → 0,978 (−0,008; IC −0,015 a −0,001) | −0,015 (IC −0,018 a −0,012) | −0,029 (IC −0,040 a −0,020) |
| PRA | 6,103 → 6,026 (−0,077; IC −0,104 a −0,052) | 6,083 → 6,073 (−0,010; IC −0,071 a +0,056) | −0,143 (IC −0,179 a −0,111) | −0,110 (IC −0,182 a −0,040) |

Leitura: ganho pequeno (1% a 2%), consistente no erro quadrático; no erro absoluto só a validação confirma.

## Veredito por módulo

**Melhorou (validação e holdout, erro quadrático)**
- Separação minutos × volume × eficiência regularizada (item 4). Responde por quase todo o ganho.

**Precisa de mais evidência**
- Concessão por métrica ajustada pelo ritmo (6): significativa na validação em todas as métricas; no holdout a direção é a mesma, mas o intervalo ainda inclui zero em parte delas.
- Concessão por função com encolhimento (8, 9): ganha na validação; no holdout não. O encolhimento em si ajuda (k = 160 melhor que 40, 10 e 0, nessa ordem).
- Redistribuição por desfalques com proxy (2): ganho mínimo na validação, piora em rebotes e assistências no holdout. Com a disponibilidade real (teto, usa informação posterior) o ganho seria de −0,111 em pontos — o maior de todos. Falta arquivo histórico de boletins.
- Projeção de minutos (3): melhora na validação (4,860 → 4,831), não no holdout (4,441 → 4,474).
- Incerteza e probabilidades (14): cobertura próxima do nominal em pontos, rebotes, assistências e PRA; bolas de três subcobre. Só meia temporada de teste.
- PRA coerente (13): a soma é melhor no holdout e pior na validação frente ao PRA independente do V3.

**Não agregou**
- Mudança recente de função (5), similaridade de adversários (7), confronto direto contextualizado (10, igual ao simples), descanso/mando/desnível (11).
- Controle de dupla contagem (12): implementado (ajuste conjunto), mas a soma de correções separadas deu o mesmo erro; correlação máxima entre ajustes de 0,44.

**Sem dado**
- Posição oficial (8): a base não tem. O módulo usa funções estatísticas e um proxy claramente marcado como não oficial.
- Disponibilidade real (1): o validador está pronto; não há histórico arquivado para testar.

## Limitações

- Amostra condicionada a quem jogou; holdout curto (282 jogos).
- Modelos lineares ajustados por erro quadrático: o ganho em MAE é menor que em RMSE.
- Limiar de função, meias-vidas e pseudo-contagens foram fixados a priori, sem otimização.
- Sem linhas de casas: a calibração usa limiares sintéticos derivados da própria projeção.
- Replay histórico nunca é registro pré-jogo.

## Como rodar

```
python scripts/backtest_v7.py --players data/processed/players_regular.parquet --teams data/processed/teams_regular.parquet --out runs/v7_backtest
python scripts/project_v7.py --players ... --teams ... --fixtures fixtures.csv --date AAAA-MM-DD --status status.csv --out runs/v7_shadow
```
