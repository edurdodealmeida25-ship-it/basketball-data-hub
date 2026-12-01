# Potencial estatístico do confronto e auditoria em camadas

Pedido do Eduardo em 01/12/2026 (§1–§26). Esta etapa é **inteligência contextual independente**: não altera o V3 (baseline) nem o V7.1 (candidato congelado, SHA `c75efdd`), não cria V8 e não muda as regras das seleções nem os critérios de validação prospectiva.

Lógica: **potencial da partida → produção coletiva → distribuição das oportunidades → participação individual → eficiência → resultado.** A auditoria segue a mesma ordem.

## Arquivos

| Arquivo | Papel |
|---|---|
| `ops/potential.py` | Potencial pré-jogo por confronto, distribuição das oportunidades, 240 minutos. Grava `BDH_<data>_<modo>_POTENCIAL_<stamp>.csv` e `..._PARTICIPACAO_<stamp>.csv` uma única vez por execução, e uma página `..._POTENCIAL_<stamp>.html`. Insere uma seção recolhida em cada aba de jogo da vista de decisão (marcador `BDH:POTENCIAL`, antes de "Jogadores selecionados"). |
| `ops/audit_potential.py` | Blocos 1–8 acrescentados ao fim da auditoria aprofundada da manhã (`routine.py como-foi`). Grava `records/ops/decomposicao_selecoes.csv` e `records/ops/hipoteses_potencial.csv` uma vez por rodada. |
| `.github/workflows/bdh-game-reports.yml` | Passo novo, `continue-on-error`, depois do relatório do confronto (manhã e T-30). Se falhar, nada mais muda. |

## Como o esperado coletivo é formado (regra fixa, não calibrada em resultados)

* Só jogos **anteriores à data da rodada** (o código recorta e confere `data_max_date < target_date`). Nenhuma linha de mercado entra.
* Taxas de contagem por 100 posses (2PA, 3PA, FTA, TOV, STL, BLK, PF): `liga × (produção própria ÷ liga) × (concessão do adversário ÷ liga)`.
* Percentuais (2P%, 3P%, % de cestas assistidas, % dos rebotes ofensivos capturados): `própria + concessão do adversário − liga`. FT% só depende do próprio time.
* Posses e ritmo: `liga × (A ÷ liga) × (B ÷ liga)`.
* Ajuste pela força dos adversários já enfrentados (um passo) e pelo fator de mando da liga.
* Janelas combinadas com pesos fixos: temporada 0,5 · L10 0,3 · L5 0,2. Com menos de 5 jogos na temporada, a janela inclui a temporada anterior.
* Convertidos, errados, pontos, assistências e rebotes saem **por identidade** (erros = tentativas − convertidos; assistências = cestas × % assistidas; rebotes disponíveis = erros × rebotes por erro da liga). Assim as métricas são coerentes entre si (§7). Nem todo arremesso errado vira rebote (§3).
* Fórmulas e denominadores aparecem no relatório ("Todos os indicadores, fórmulas e denominadores"). Posses por equipe, posses médias do confronto e pace (por 48 min) ficam separados. Arremessos errados, rebotes registrados e oportunidades reais de rebote (indisponíveis) também.
* Rotação: o **cenário 240** reescala os minutos do V3 de quem pode jogar (dúvida pesa metade; improvável, um quarto; teto de 42 min) até fechar 240. É contextual e separado, e o V3 e o V7.1 seguem preservados. Também aponta quem jogou recentemente e está fora da projeção.
* Classe por indicador: distância à média da liga medida em desvios-padrão entre as médias das equipes. ≥ 0,5 é **elevado**, ≤ −0,5 é **reduzido** e o restante é **moderado**. **Sinais conflitantes** aparece quando a temporada e o L5 apontam para lados opostos. **Dados insuficientes** aparece com menos de 5 jogos.
* Disponibilidade e composição são **descritivas**: mostra quanto dos minutos, arremessos, rebotes e assistências da temporada está fora, os dias de descanso, os retornos à rotação e a soma dos minutos projetados contra 240. Nenhuma redistribuição automática é aplicada (§9).

## Validação cronológica (refinamentos 1, 2, 3 e 8 do Eduardo)

`ops/potential_validation.py` recalcula o esperado de cada jogo só com dados anteriores e compara com o realizado. A calibração vai de 15/11/2025 a 28/02/2026 (1410 equipes-jogo). O holdout cronológico cobre 01/03 a 12/04/2026 e 01 a 30/11/2026 (1098 equipes-jogo). Os intervalos de confiança de 90% vêm de bootstrap **por jogo**, então as duas equipes do mesmo jogo saem juntas.

Os baselines simples são três: a média da liga, a média da própria equipe e a média entre a produção da equipe e a concessão do adversário. Um indicador só é **preditivo** quando, no holdout, o MAE do esquema em uso fica abaixo do MAE do *melhor* baseline, com o IC 90% da diferença inteiro abaixo de zero e ganho de pelo menos 3%. Correlação positiva não basta.

| Indicador | Classe | MAE holdout (IC 90%) | RMSE | Viés | Melhor baseline (MAE) | Ganho sobre ele (IC da diferença) | Cobertura do intervalo 80% |
|---|---|---|---|---|---|---|---|
| Posses | **preditivo** | 3,54 (3,35–3,74) | 4,65 | +0,45 | própria+adv. 3,74 | +5,4% (-0,33 a -0,08) | 81% |
| Pace | **preditivo** | 3,14 (2,97–3,34) | 4,08 | +0,37 | própria+adv. 3,37 | +6,9% (-0,34 a -0,12) | 82% |
| FGA | **contextual** | 5,26 (5,06–5,47) | 6,71 | +0,20 | própria+adv. 5,16 | -1,9% (-0,00 a 0,20) | 81% |
| FGM | **contextual** | 4,07 (3,92–4,24) | 5,15 | +0,08 | própria+adv. 4,06 | -0,4% (-0,08 a 0,10) | 81% |
| Arremessos errados | **contextual** | 5,02 (4,83–5,21) | 6,34 | +0,12 | própria+adv. 5,02 | +0,1% (-0,11 a 0,09) | 83% |
| FG% | **contextual** | 4,2 p.p. (4,1 p.p.–4,4 p.p.) | 5,3 p.p. | -0,1 p.p. | própria+adv. 4,2 p.p. | +0,4% (-0,1 p.p. a 0,1 p.p.) | 83% |
| 3PA | **preditivo** | 4,77 (4,58–4,96) | 6,00 | -0,07 | própria 4,96 | +3,9% (-0,31 a -0,06) | 79% |
| 3PM | **contextual** | 2,95 (2,83–3,06) | 3,74 | -0,01 | própria+adv. 2,93 | -0,5% (-0,05 a 0,08) | 81% |
| 3P% | **contextual** | 6,3 p.p. (6,1 p.p.–6,6 p.p.) | 8,0 p.p. | +0,1 p.p. | liga 6,1 p.p. | -3,3% (0,1 p.p. a 0,3 p.p.) | 82% |
| Rebotes disponíveis | **contextual** | 5,01 (4,83–5,17) | 6,30 | +0,07 | própria+adv. 4,96 | -0,8% (-0,05 a 0,15) | 80% |
| OREB | **contextual** | 3,10 (2,97–3,22) | 3,88 | -0,07 | própria+adv. 3,02 | -2,4% (0,01 a 0,13) | 81% |
| Assistências | **contextual** | 3,94 (3,80–4,08) | 4,94 | -0,00 | própria+adv. 4,00 | +1,6% (-0,15 a 0,03) | 80% |
| FTA | **contextual** | 5,65 (5,40–5,87) | 7,15 | +0,24 | própria+adv. 5,64 | -0,1% (-0,11 a 0,14) | 79% |
| TOV | **contextual** | 2,97 (2,85–3,09) | 3,74 | +0,06 | própria+adv. 3,03 | +1,9% (-0,12 a 0,01) | 82% |
| Pontos | **contextual** | 9,73 (9,37–10,08) | 12,18 | +0,38 | própria+adv. 9,85 | +1,1% (-0,33 a 0,09) | 80% |

Leitura:

* **Preditivos:** posses, pace e tentativas de 3.
* **Contextuais:** assistências e pontos têm ganho pequeno, e o IC da diferença cruza zero. Seguem como contextuais até acumular evidência, sempre com prioridade de investigação. Volume (FGA), arremessos errados, rebotes disponíveis, OREB, FTA, TOV e 3P% não superam o baseline *própria + adversário*.
* **3P% e rebotes disponíveis** continuam sendo indicadores de baixa previsibilidade.
* Os erros de aproveitamento aparecem em pontos percentuais.

**Pesos das janelas (refinamento 2).** As janelas se sobrepõem: um jogo do L5 também está no L10, no L20 e na temporada. Por isso o peso efetivo do jogo mais recente é a soma dos pesos. Os esquemas foram comparados no holdout. A busca em grade (passo 0,25, escolhida só na calibração) selecionou {"season": 0.75, "l10": 0.25}. No holdout, ela não superou de forma consistente o esquema atual: ganha em uns indicadores e perde em outros, por centésimos. **Os pesos atuais (50/30/20) foram mantidos.** Trocar exigiria ganho fora da calibração, o que não apareceu.

MAE no holdout, por esquema:

| Esquema | Posses | FGA | 3PA | Assistências | Pontos | Rebotes disponíveis |
|---|---|---|---|---|---|---|
| L10 | 3,71 | 5,52 | 4,92 | 4,08 | 10,03 | 5,18 |
| L20 | 3,66 | 5,28 | 4,73 | 3,91 | 9,75 | 5,04 |
| L5 | 3,95 | 5,84 | 5,38 | 4,43 | 10,93 | 5,58 |
| atual 50/30/20 | 3,54 | 5,26 | 4,77 | 3,94 | 9,73 | 5,01 |
| escolhido na calibração (season75 l1025) | 3,61 | 5,22 | 4,79 | 3,91 | 9,68 | 4,98 |
| liga | 4,08 | 5,53 | 5,78 | 4,28 | 10,56 | 5,11 |
| própria | 3,95 | 5,48 | 4,96 | 4,17 | 10,31 | 5,11 |
| própria+adv. | 3,74 | 5,16 | 5,01 | 4,00 | 9,85 | 4,96 |
| temporada | 3,70 | 5,22 | 4,87 | 3,95 | 9,75 | 5,00 |

**Intervalos de previsão (refinamento 3).** Cada indicador tem uma faixa de 10–90%, feita com os quantis dos resíduos na calibração. A cobertura no holdout ficou em torno de 80% em todos os indicadores, portanto bem calibrada. No total do jogo, a faixa é aproximada pela largura × √2.

**Na tela.** Só os indicadores **preditivos** recebem *elevado/reduzido*. Os demais aparecem como **Contextual**, com uma seta indicando o lado da liga. O registro grava as duas coisas (`klass` = direção e `shown` = o que foi exibido), além de `tier`, `lo`, `hi` e os pesos usados.

## Decomposição do erro (§13–§16)

Cada resultado individual é escrito como produto de componentes:

* pontos = arremessos do time (FGA + 0,44·FTA) × minutos/48 × parcela dos arremessos por minuto em quadra × pontos por arremesso;
* cestas de 3 = 3PA do time × minutos/48 × parcela das tentativas × 3P%;
* rebotes = rebotes do jogo × minutos/48 × participação (**proxy** feita com a própria produção);
* assistências = FGA dos **companheiros** × FG% dos companheiros × minutos/48 × participação na criação (**proxy**). O denominador são as cestas do time menos as do próprio jogador.

Também ficam separados o **erro do motor** (real − V7.1) e o **erro da cadeia contextual** (real − referência da cadeia). A decomposição explica só o segundo. A tabela mostra, para cada componente, a faixa que ele receberia numa decomposição sequencial conforme a ordem de substituição. O Shapley usa a média de todas as ordens.

A referência usa o esperado coletivo registrado (ou reconstruído, sempre rotulado como tal), os minutos do V3 do registro preservado e a participação e eficiência das últimas 10 atuações. A diferença entre referência e real é repartida pelo **valor de Shapley**, que faz a média de todas as ordens de substituição. As parcelas somam exatamente a diferença e as interações são repartidas. A maior variação percentual não é, por si só, a maior contribuição.

Natureza da evidência (§15):

* minutos, ambiente, parcela de arremessos e conversão são medidos, portanto **fator observado e documentado**;
* participação em rebotes e assistências é proxy, portanto **fator associado**. Nunca vira prova de "menos oportunidades".

Um componente é citado quando contribui com pelo menos 2 pontos, 1 rebote, 1 assistência ou 0,5 cesta de 3. Sem componente contra e com o resultado dentro do p10–p90 do registro, a classificação é **variabilidade compatível**. Sem componente contra e fora do intervalo, é **causa não identificada**.

Qualidade (§16, revisada no refinamento 7). Todos os fatores são listados por contribuição, com a fração do total, o tamanho (relevante ≥ limiar; secundário ≥ metade) e a qualidade da evidência. O cenário só conta como confirmado quando minutos e ambiente **juntos** não desviaram contra a seleção (soma < metade do limiar):

* acerto sem desvio relevante, ou só com participação/eficiência a favor: **acerto com cenário confirmado**;
* acerto com minutos ou ambiente fora do previsto, componente contra ou contexto (prorrogação, placar elástico, 5+ faltas): **acerto apesar de cenário diferente**;
* erro com minutos ou ambiente contra, ou com contexto: **erro associado à mudança de contexto**;
* erro com contexto como previsto: **erro com cenário previsto confirmado**.

## Dependência (§17)

A auditoria mostra dois limites para P(acertos ≤ observado). O primeiro supõe seleções independentes (Poisson-binomial). O segundo supõe dependência total dentro de cada jogo (simulação em que o jogo inteiro acerta ou erra junto). O valor verdadeiro fica entre eles. Também mostra quantos jogos ficaram abaixo do esperado e quantos jogadores têm mais de uma seleção. Nenhum dos dois números comprova falha estrutural com uma rodada.

## Hipóteses prospectivas H9–H16 (§22)

As definições de H1–H8 não mudam. Cada hipótese nova é medida por rodada em `records/ops/hipoteses_potencial.csv`. Critério de revisão (o mesmo de H1–H8): padrão em ≥ 70% de ≥ 10 rodadas **e** ≥ 150 seleções. Nenhuma hipótese vale com uma rodada.

| Hipótese | Como é medida por rodada | Sustenta se, acumulado | Limitações |
|---|---|---|---|
| H9 continuidade depende de função/rotação | entre seleções Over com L5 ≥ 15% acima da temporada, taxa de acerto quando a alta veio com +10% de minutos × sem | acerto com minutos > sem minutos por ≥ 10 p.p. | amostra pequena; minutos podem mudar por desfalque |
| H10 ambiente explica erros de rebote | parcela do |desvio| das seleções de rebote atribuída ao ambiente (Shapley) | ≥ 30% em média | ambiente de rebote pouco previsível (r 0,12–0,23) |
| H11 cestas e criação nos erros de assistência | parcela atribuída a FGA e FG% do time × participação (proxy) | ambiente ≥ 30% | participação é proxy |
| H12 responsabilidades × minutos | seleções com minutos ±10% e produção em sentido oposto | ≥ 15% das seleções | não identifica quem absorveu sem tracking |
| H13 retornos reduzem tendências | retornos à rotação (fora do jogo anterior e de ≥ 3 dos últimos 5, ≥ 10 min) e efeito nos companheiros (bloco 4) | acerto das seleções de companheiros com retorno < sem, por ≥ 10 p.p. | confundido por outros desfalques |
| H14 concessão isolada insuficiente com ambiente reduzido | seleções Over em ambiente reduzido e acerto | acerto abaixo do esperado do V7.1 por ≥ 10 p.p. | depende da classe de ambiente |
| H15 aproveitamento × volume × ritmo | seleções em que o ambiente desviou no mesmo sentido do resultado (≥ limiar) | ≥ 30% das seleções | 3P% não se antecipa |
| H16 alta temporária | seleções Over com L5 ≥ 15% acima da temporada e acerto | acerto abaixo do esperado por ≥ 10 p.p. | sobrepõe H8 (não contar como evidência independente) |

## O que é medido e o que é proxy

* **Medido** (box score oficial, a mesma base do motor): posses, ritmo, FGA, FGM, 3PA, 3PM, FTA, OREB, DREB, AST, TOV, STL, BLK, PF, PTS, percentuais derivados, minutos, parcela de arremessos, tentativas de 3 e lances livres, e Usage.
* **Proxy** (calculada com a própria produção): participação em rebotes (REB%, rebotes ÷ rebotes do jogo) e na criação (AST%, assistências ÷ cestas do time).
* **Indisponível** e não inventado: Potential Assists, Rebound Chances, Touches e Passes.

### Fontes gratuitas de tracking (refinamento 6, em investigação)

* **NBA Stats (stats.nba.com):** `leaguedashptstats` (Passing tem POTENTIAL_AST e PASSES_MADE; Rebounding tem REB_CHANCES; Possessions tem TOUCHES) e, por jogo, `boxscoreplayertrackv3` (touches, passes, rebound chances). É gratuito e oficial, mas costuma recusar conexões de nuvem e exige cabeçalhos de navegador.
* **cdn.nba.com liveData:** box score e play-by-play por jogo. Não traz Potential Assists nem Rebound Chances, mas o play-by-play permitiria **medir** as oportunidades de rebote (cada erro e quem pegou).
* **pbpstats.com:** API gratuita derivada do play-by-play, com rebotes por tipo de erro e assistências por tipo de cesta.
* **Situação:** nenhuma dessas fontes foi consultada ainda. Este contêiner não alcança esses hosts. Uma sondagem só de leitura pelo GitHub Actions depende da autorização do Eduardo. Até lá, nenhum dado de tracking entra no relatório.
