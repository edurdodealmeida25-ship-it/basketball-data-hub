# BDH V7.1 experimental — etapa 2

Status: **experimental, nada promovido**. V3 intacto. Branch separada (`claude/v7-challengers`).

## Decisões desta etapa
- O modelo completo do V7 foi abandonado. Cada componente virou variante independente, testada por métrica.
- Toda escolha usa só a validação 2025-26. O holdout 2026-27 (até 28/11) aparece só como informação.
- Componente só entra se o ganho for significativo **e** de pelo menos 0,5% do erro do V3.
- Redistribuição automática por ausências anteriores: **desativada**. Redistribuição só em cenário com status declarado.
- Confirmação: rodadas prospectivas novas, regra em `prospective/PREREGISTRO_V7_1.json`.

## Candidatas congeladas (`challengers/candidate.py`)
- Média: V3 + decomposição minutos × volume × eficiência regularizada (minutos do V3), por métrica.
- Mediana: empírica por faixa (pontos); binomial negativa (rebotes, assistências, cestas de três).
- Fora: concessão defensiva (0,1% a 0,4% do erro), concessão por função, contexto, similaridade, confronto direto, modelo de minutos.

## Arquivos novos
| Arquivo | Função |
|---|---|
| `scripts/stage2_v7.py` | Variantes por métrica, segmentos, calibração por método, mediana, auditoria de participação histórica. |
| `challengers/candidate.py` | Candidatas congeladas e modelo condicional de cenário. |
| `challengers/audit.py` | Conjunto que o V3 projetaria × quem jogou. |
| `scripts/project_v7.py` | Projeção sombra das candidatas + cenários fora × joga para cada jogador em dúvida. |
| `scripts/audit_round.py` | Auditoria de uma rodada registrada e livro de confirmação. |
| `scripts/collect_injury_report.py` | Coleta do boletim oficial da NBA (PDF bruto, hash, horário, tabela com IDs por casamento exato). |
| `scripts/sync_drive.py` | Envio ao Drive por OAuth do usuário. **Não executado** (sem credenciais). |
| `.github/workflows/bdh-injury-collect.yml` | Coleta (manual; agendamento comentado, inativo). |
| `.github/workflows/bdh-prospective-audit.yml` | Auditoria das rodadas registradas com a base atual. |
| `prospective/` | Pré-registro e projeções registradas antes dos jogos. |

## Pendências que dependem do dono do projeto
1. Credenciais do Drive (`GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN`) como segredos do repositório — sem elas a base do Drive continua atrás da fonte e os boletins ficam só como artefato (90 dias).
2. Decidir se o agendamento da coleta de boletins vai para a branch principal.
3. Fonte de posição oficial e de escalações: não há na base; nada foi inferido.

Resultados completos: relatório `BDH_V7_1_etapa2_Claude.html` na pasta Relatorios do Drive.
