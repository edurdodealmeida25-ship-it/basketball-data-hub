# Sombra R: regressão à média, fase recente e linha da casa (04/12/2026)

Pedido do Eduardo em 04/12: uma camada experimental para investigar regressão à média e possível supervalorização das tendências recentes pelo mercado. A pergunta é se o desempenho negativo das convergências do BDH vem de tendência individual temporária, de mudança nas linhas do mercado ou da metodologia de seleção.

## O que não muda

- V3 (`models/bdh_motor_v3.py`) e V7.1 (c75efdd) seguem congelados. Nenhuma versão matemática nova.
- A decisão V7.1 × V3 continua só com 3.000 jogador-jogos no livro. Esta camada não compara os dois.
- Nenhum cartão, limiar ou regra de seleção muda. A camada roda só em simulação.
- Linhas e odds das casas não entram no motor. Tudo aqui roda depois do modelo.
- Registros são gravados uma única vez. Definições e limiares ficam em `ops/shadow_r.json`, com o hash em cada linha, e não mudam durante a confirmação.

## O que a exploração das 4 rodadas mostrou

A exploração cobriu 30/11 a 03/12, com 1.312 mercados da casa em que dava para medir a fase (L5 contra a temporada, corte de 15%). Ela está dentro da amostra e não entra no acumulado.

| Recorte | Casos | Under: acerto | Esperado pela casa | Retorno do Under | Retorno do Over |
|---|---|---|---|---|---|
| Jogador em alta | 398 | 48,2% | 51,1% | −12,0% | −1,0% |
| Neutro | 587 | 54,9% | 50,3% | +2,4% | −15,2% |
| Jogador em baixa | 327 | 52,6% | 51,3% | −2,9% | −8,2% |
| Linha subiu desde a abertura | 186 | 48,4% | 52,5% | −13,4% | +1,8% |
| Linha igual | 836 | 55,6% | 51,1% | +2,6% | −14,9% |
| Linha caiu desde a abertura | 290 | 45,2% | 48,9% | −13,8% | +0,5% |

- A linha da casa quase não acompanha a fase: ela absorveu cerca de 7% da distância entre L5 e temporada (15% em pontos, 21% em rebotes, 7% em assistências).
- Jogador em alta não ficou abaixo da linha. Em assistências, o Over de quem estava em alta rendeu +13,4% em 98 casos.
- O movimento da linha não seguiu a fase: entre os jogadores em alta ela subiu em 12% dos casos e caiu em 20%; entre os em baixa, 12% e 23%.
- As convergências, sim, perderam: nas 48 leituras finais, 33,3% de acerto na linha da casa contra 50,9% esperado. O contrário da convergência de alta teria acertado 22 de 30.
- O lado da média da temporada acertou 63,1% em assistências (287 mercados) e 60,2% em cestas de 3 (289).
- O Under em todos os mercados acertou 52,6% e rendeu −2,6% (1.349 mercados). É o controle.

A exploração mediu a fase com temporada acima de zero e 15 minutos ou mais, sem o mínimo de 10 jogos nem os pisos; o registro prospectivo usa as definições do JSON.

A premissa de que o mercado supervaloriza a fase recente não se sustentou nesses dados. Por isso as hipóteses abaixo são neutras e a primeira delas testa a metodologia de seleção.

O estudo histórico já existente (`research/analysis/a4_trends.py` e `a4b_hot_streaks.py`) aponta na mesma direção para o motor. Em pontos, cerca de metade da variação por minutos persiste (0,48 em DESENV e 0,56 em VALID), contra 0,39 da variação por volume e 0,37 a 0,40 da variação por eficiência. O viés do V7.1 em quem está em alta ficou em +0,13 e −0,03 ponto.

## O que fica gravado antes do jogo

Código: `ops/shadow_r.py record`, chamado por `.github/workflows/bdh-game-reports.yml` em cada T-60 e T-30 com odds coletadas, depois da entrega. Arquivo: `BDH_<data>_<MODO>_SOMBRA_R_<stamp>.csv`, um registro por mercado da casa casado com uma projeção válida.

| Grupo de campos | Campos | Definição |
|---|---|---|
| Referências | `season_mean`, `l20_mean`, `l10_mean`, `l5_mean` e os `n_*` | Médias por jogo até a véspera, só jogos com minutos |
| Produção por minuto | `season_pm`, `l5_pm` | Produção ÷ minutos, na temporada e no L5 |
| Projeção contextual | `v71_mean`, `v71_med`, `v3_min` | Média e mediana do V7.1 congelado e os minutos do V3 |
| Fase recente | `fase_rel`, `fase` | (L5 − temporada) ÷ max(temporada, piso). Em alta a partir de +15%, em baixa a partir de −15% |
| Fonte da fase | `fonte`, `parte_minutos`, `parte_volume`, `parte_eficiencia` | Decomposição log-média, a mesma de `ops/matchup.decompose`. A fonte é a maior parcela |
| Mudança de função | `funcao_mudou` | Minutos do L5 a 20% ou mais de distância dos minutos da temporada |
| Linhas | `linha_abertura`, `linha_manha`, `linha_casa`, as odds de cada uma e `mov_linha` | Abertura informada pela fonte, coleta da manhã quando existe e o registro da execução |
| Leitura do BDH | `leitura_klass`, `leitura_dir`, `sinal`, `lado_leitura` | Classe e direção da leitura na mesma execução |
| Controle da temporada | `lado_temporada` | Over se a média da temporada está acima da linha da casa, Under se abaixo |

- A fase exige 10 ou mais jogos na temporada, 5 no L5 e 15 minutos ou mais por jogo. Os pisos do denominador são 3,0 em pontos, 1,5 em rebotes, 1,0 em assistências e 0,5 em cestas de 3.
- A fonte é minutos, volume ou eficiência em pontos e cestas de 3. Em rebotes e assistências é minutos ou participação (produção por minuto).
- Minutos ou função mudada indicam mudança estrutural. Eficiência indica tendência temporária. Volume e participação ficam no meio.
- O histórico temporal das linhas é a sequência abertura, manhã, T-60 e T-30. Cada execução fica preservada em `reports/<data>/`.

## Hipóteses pré-registradas

Todas são medidas na linha de consenso da casa: acerto contra a probabilidade da casa sem margem e retorno por unidade na odd gravada.

| Hipótese | Grupos | Lado testado | O que apoiaria |
|---|---|---|---|
| R1. A convergência perde pela combinação? | Convergência, só tendência individual, só defesa | Direção da leitura (alta = Over, baixa = Under) | Diferença da convergência abaixo da de cada sinal isolado |
| R2. O mercado supervaloriza a fase recente? | Em alta, neutro, em baixa; e em alta por fonte da fase | Under | Under em alta acima do controle; Under em alta por eficiência acima de Under em alta por minutos |
| R3. O movimento da linha explica o resultado? | Linha subiu, igual, caiu | Under | Diferença distinta do controle quando a linha se move, na mesma direção em 70% das rodadas |

- **Controle:** Under generalizado, nos mesmos mercados, linha, odd e horário de corte.
- **Secundárias:** só validam o que apareceu nas 4 rodadas iniciais e não contam como hipótese primária.
  - S1: contrário da convergência de alta (Under na linha da casa).
  - S2: lado da média da temporada em assistências e em cestas de 3.
- **Capacidade preditiva:** erro médio absoluto de temporada, L20, L10, L5 e V7.1 nos mesmos casos, no geral e por fase. É medida à parte: errar menos contra o resultado não garante vantagem contra a linha.

## Dependência entre jogadores, jogos e rodadas

- Há um registro por jogador, métrica e jogo: o último gravado antes do início.
- Os intervalos de 90% reamostram jogos inteiros, então os mercados do mesmo jogo entram ou saem juntos.
- O intervalo só aparece com 10 ou mais jogos. Com 3 jogos a reamostragem devolve faixas falsamente estreitas.
- Cada tabela mostra o número de casos e o de rodadas. A revisão exige o padrão em rodadas diferentes, não só no total.

## Conferência e revisão

- A auditoria da manhã (`routine.py como-foi`) chama `shadow_r.audit_block`. Ele confere o último registro antes de cada jogo, grava `ops/sombra_r_avaliacao.csv` uma vez por rodada e mostra o acumulado.
- O acumulado começa na primeira rodada gravada depois de 04/12. As 4 rodadas iniciais não entram.
- A revisão segue a regra das outras sombras: padrão em pelo menos 70% de 10 ou mais rodadas, com 150 ou mais casos. Antes disso nada vira regra e nada é promovido ao modelo oficial.

## Correções no relatório de auditoria (04/12)

| Onde | Correção | Código |
|---|---|---|
| Seção 9 | Jogo sem seleção por falta de preço real diz isso (regra A1) e lista as leituras da edição final. Antes dizia que o cartão tinha sido retirado na validação. | `audit_deep.no_selection_reason`, `cov_html` |
| Linha cedo | Mostra o horário de Brasília da coleta e avisa quando ela saiu a menos de 3 h do primeiro jogo. Em 03/12 a "manhã" foi coletada às 20h42. | `multipla.early_note` |
| Múltipla | Mostra o horário em que a múltipla foi registrada. | `multipla.multi_html` |
| Intervalos | Com menos de 10 jogos o intervalo não é exibido, em todos os quadros. | `book_audit.boot_games`, `ci_txt` |
| Sombras M | A nota diz que o acerto é do lado do modelo na linha da casa. | `shadow_m.summary_html` |
| Bloco 4 | Jogador que não está no registro de nomes aparece identificado, e não como um número. | `audit_potential.pname` |
| Seção 7 | Com uma classe só na rodada, o parágrafo de composição não mostra travessões. | `audit_deep.conv_html` |

Nenhuma dessas correções muda regra, limiar ou registro já gravado.
