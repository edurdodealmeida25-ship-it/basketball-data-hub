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
* Classe por indicador: distância à média da liga medida em desvios-padrão entre as médias das equipes. ≥ 0,5 é **elevado**, ≤ −0,5 é **reduzido** e o restante é **moderado**. **Sinais conflitantes** aparece quando a temporada e o L5 apontam para lados opostos. **Dados insuficientes** aparece com menos de 5 jogos.
* Disponibilidade e composição são **descritivas**: mostra quanto dos minutos, arremessos, rebotes e assistências da temporada está fora, os dias de descanso, os retornos à rotação e a soma dos minutos projetados contra 240. Nenhuma redistribuição automática é aplicada (§9).

## Validação retrospectiva (testes do §26)

Regra aplicada sem ajuste a cada jogo, só com os dados anteriores. Amostra de 2025-26: 640 equipes-jogo, um dia a cada três, de dezembro a abril. Amostra de 2026-27: 328 equipes-jogo, de 08 a 30/11.

| Indicador | r 25-26 | r 26-27 | Leitura |
|---|---|---|---|
| Tentativas de 3 | 0,58 | 0,50 | antecipa bem o volume |
| Posses | 0,46 | 0,30 | bom |
| Assistências | 0,42 | 0,33 | bom |
| Pontos | 0,38 | 0,31 | moderado |
| Cestas de 3 | 0,37 | 0,25 | moderado (o volume ajuda, o aproveitamento não) |
| FTA / TOV / PF | 0,32–0,35 | 0,29–0,34 | moderado |
| FGA / FGM / FG% | 0,28–0,34 | 0,24–0,31 | moderado |
| Rebotes ofensivos | 0,28 | 0,15 | fraco |
| Arremessos errados | 0,24 | 0,19 | fraco |
| Rebotes disponíveis | 0,23 | 0,12 | fraco |
| **3P%** | **0,07** | **−0,04** | **não se antecipa** |

Conclusão: o volume se antecipa e o aproveitamento quase não. Nos rebotes, a diferença real entre jogos classificados como elevado e como reduzido é de cerca de 2,6 por equipe. Por isso a classe de rebotes é contexto, e não um sinal forte. Isto também é evidência de partida para H10, H14 e H15.

## Decomposição do erro (§13–§16)

Cada resultado individual é escrito como produto de componentes:

* pontos = arremessos do time (FGA + 0,44·FTA) × minutos/48 × parcela dos arremessos por minuto em quadra × pontos por arremesso;
* cestas de 3 = 3PA do time × minutos/48 × parcela das tentativas × 3P%;
* rebotes = rebotes do jogo × minutos/48 × participação (**proxy** feita com a própria produção);
* assistências = FGA do time × FG% do time × minutos/48 × participação na criação (**proxy**).

A referência usa o esperado coletivo registrado (ou reconstruído, sempre rotulado como tal), os minutos do V3 do registro preservado e a participação e eficiência das últimas 10 atuações. A diferença entre referência e real é repartida pelo **valor de Shapley**, que faz a média de todas as ordens de substituição. As parcelas somam exatamente a diferença e as interações são repartidas. A maior variação percentual não é, por si só, a maior contribuição.

Natureza da evidência (§15):

* minutos, ambiente, parcela de arremessos e conversão são medidos, portanto **fator observado e documentado**;
* participação em rebotes e assistências é proxy, portanto **fator associado**. Nunca vira prova de "menos oportunidades".

Um componente é citado quando contribui com pelo menos 2 pontos, 1 rebote, 1 assistência ou 0,5 cesta de 3. Sem componente contra e com o resultado dentro do p10–p90 do registro, a classificação é **variabilidade compatível**. Sem componente contra e fora do intervalo, é **causa não identificada**.

Qualidade (§16):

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
* **Indisponível** e não inventado: Potential Assists, Rebound Chances, Touches e Passes. Buscar fontes gratuitas de tracking fica para a P2.
