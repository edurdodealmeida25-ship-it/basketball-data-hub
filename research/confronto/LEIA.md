# Confronto jogador × defesa (pesquisa em sombra)

Status: **sombra**. Nada aqui é lido pelo motor oficial (V3 / V7.1), pela operação, pelo painel ou pelos registros. Nenhuma variante foi promovida.

## O que é

Um conjunto de variantes do motor que incorporam o adversário da próxima partida. Elas seguem a ordem de análise pedida:

1. Identidade do jogador: minutos, volume por minuto, eficiência regularizada e titularidade. O EWMA do motor atual é reaproveitado sem mudança.
2. Normalização pelo adversário: cada jogo passado é dividido pelo fator do adversário enfrentado. O fator é calculado só com jogos anteriores à data (point-in-time).
3. Traços defensivos do próximo adversário, por perfil funcional:
   - o vetor de perfil do jogador vem só do box score: uso EWMA, ast/36, fração de 3, taxa de lances livres, reb/36, fração de rebote ofensivo, blk/36 e minutos;
   - um núcleo gaussiano (h) pondera quanto a defesa cedeu a jogadores de perfil parecido;
   - há encolhimento hierárquico perfil → time (kt) → liga.
   O perfil é um proxy estatístico e não uma posição ou papel observado.
4. Cruzamento por componente:
   - volume: tsa, fga, fg3a, fta, reb, oreb, ast, stl e blk;
   - eficiência: pontos por arremesso e % de 3.
   Os mercados (pts, reb, ast, 3PM, FGA, stl, blk e combos) saem da recomposição minutos × volume × eficiência.
5. Contexto: um modelo de minutos com dados anteriores ao jogo (V4).
6. Projeção quantitativa: o empilhamento por ridge (α=1) do motor atual, ajustado em conjunto com os termos novos. Isso evita contar o adversário duas vezes, porque o ridge decide o peso de cada termo diante dos outros.
7. Probabilidade: a mesma família de distribuições do motor (`Uncertainty` empírica por decil e `CountNB`), reimplementada de forma vetorizada com a mesma matemática. O teste garante igualdade.
8. Validação no mercado, separada e depois da projeção (`mercado_confronto.py`).

### Variantes

| Variante | O que muda em relação ao motor atual (V0) |
|---|---|
| V1_normalizacao | histórico normalizado pelo adversário enfrentado |
| V2_perfil | + fator do próximo adversário pelo perfil (multiplicativo, nos termos do ridge) |
| V2t_defesa_inteira | idem, mas com a defesa inteira (sem perfil); controle |
| V3m_transfer_mult | efeito em unidades reais, multiplicativo (taxa neutra × fator) |
| V3a_transfer_adit | efeito aditivo em unidades (resíduo médio cedido) |
| V3r_transfer_reg | taxa neutra e taxa neutra × (fator − 1) como termos separados; o ridge decide o peso do fator em vez de multiplicar direto |
| V4_contexto | V3m + modelo de minutos por contexto |
| V5_completo | tudo junto |

A abordagem hierárquica é o próprio encolhimento perfil → time → liga. Os hiperparâmetros (h, kp, kt) foram escolhidos só na VALID (`out/escolha_fator_valid.csv`). Ficou h = 1,50, kp = 80, kt = 80.

## Regras de tempo (sem vazamento)

- Os fatores de defesa usam somas prefixadas por (adversário, temporada) até o dia anterior. Jogos do mesmo dia não entram. Isso tem teste em `test_confronto.py`.
- Nenhum minuto realizado nem informação posterior ao horário da previsão entra nas variáveis. O modelo de minutos usa só o histórico e o calendário.
- Valores ausentes viram 0 nas variáveis do ridge. Antes era a mediana global, que vazava o futuro; isso foi corrigido.
- Separação temporal:
  - DESENV: 2023-24 e 2024-25;
  - VALID: 2025-26, onde se escolhe;
  - TESTE: 2026-27, refeito com DESENV+VALID.

O TESTE foi olhado duas vezes. Na primeira, o p vinha da reamostragem empírica (400 réplicas) e nada passou. Depois disso, o p passou para a aproximação normal (1000 réplicas). Essa troca foi feita depois de ver o TESTE, então o resultado da segunda rodada é um indício, não uma confirmação limpa.

## Régua de promoção

É a mesma das rodadas anteriores:
- ganho ≥ 0,5% do MAE do motor atual, com IC 95% < 0 na VALID;
- confirmado no TESTE com IC < 0 e p de Holm < 0,05.

A família tem 96 comparações (8 variantes × 12 mercados). Os IC vêm de reamostragem por datas (1000 réplicas). O p usa a aproximação normal do desvio da reamostragem. A troca para esse método aconteceu depois da primeira olhada no TESTE (ver acima).

O intervalo de previsão (faixa p10–p90 de um jogo) é medido pela cobertura em `out/cobertura.csv`. Ele é diferente do IC da média e da sensibilidade, que não são usados como faixa.

## Resultados (base até 17/12/2026)

Detalhe completo em `out_mercado/RELATORIO.md`.

- **Média (MAE):** as variantes com adversário ganham de 0,2% a 0,5% na VALID, quase sempre abaixo da régua. No TESTE o ganho é menor e não é significativo. Vereditos: 86 "não agregou", 9 "precisa de mais evidência" e 1 "melhorou". O único é fg3a (tentativas de 3) no V5_completo: −0,84% na VALID, −0,72% no TESTE, Holm p = 0,048. O Brier também melhora (p de Holm 0,0018). Com o p empírico da primeira rodada, nenhum item passa; por isso o fg3a fica como indício.
- **Só normalização (V1):** efeito ~0.
- **Minutos por contexto:** piores que os minutos do V3 (+0,4% na VALID, +1,0% no TESTE, significativo). Não promover.
- **Contra o mercado sem margem (consenso SGO, 4.851 linhas, 16 dias):** todas as variantes têm Brier pior que a casa, em cerca de +0,006 no geral, com IC que exclui 0. A regressão casa + modelo não acrescenta informação (peso do modelo ~0,1).
- **Betano (12 a 17/12, odds gravadas):**
  - todo retorno é negativo;
  - regra do painel no V0: −6,2% [−10,8%; +1,2%], 50,8% de acerto contra 67% previstos;
  - V3m: −9,6%.
  - Quando o modelo diverge mais de 12 p.p. da casa, quem acerta é a casa.
- **Forma recente:**
  - a casa move a linha com a forma (inclinação 0,25), mas o resultado real − linha não tem inclinação significativa, então o mercado não exagera;
  - o motor exagera em assistências: o resíduo tem inclinação −0,41 [−0,61; −0,20]. Isso é uma hipótese, não foi aplicada.
- **Pós-jogo:**
  - o fator do adversário se confirma na escala prevista para pts, 3PA e reb (inclinação 0,7 a 1,0) e de forma fraca em assistências;
  - o fator varia pouco entre adversários, com desvio de 3% a 5%, o que explica o ganho pequeno;
  - fora da faixa 10–90, o erro vem da eficiência em pts e 3PM e do volume em reb e ast.

## Classificação das entradas (item 11)

Regra fixa, em `relatorio_confronto.py::classe`, aplicada nesta ordem:

1. **dados insuficientes:** menos de 15 jogos anteriores ou menos de 40 observações da defesa.
2. **sem valor:** a variante de sombra (V3m) não passa a regra do painel. A regra é odd ≥ 1,50, valor esperado ≥ 0 e chance > casa sem margem + 12 p.p.
3. **fundamentada:** o veredito do mercado para V3m é "melhorou", os minutos de contexto estão a até 3 do V3 e o V0 passa no mesmo lado. Hoje nenhum mercado tem "melhorou" na V3m, então nenhuma entrada é fundamentada.
4. **condicional:** o V0 também passa no mesmo lado.
5. **experimental:** o resto.

A tabela de exemplos traz as colunas pedidas no item 12:
- habitual, normalizado, o que o adversário cede, efeito em % e unidades;
- contexto, expectativa final, faixa;
- melhor linha, odd, probabilidades, justificativa e riscos.

Os exemplos são um **replay**: os minutos são os do V3, sem informação de lesão nem de titular do dia.

## Como rodar

O backtest roda no GitHub Actions (`.github/workflows/bdh-confronto.yml`), porque a base billmill bloqueia acesso fora dele. Os resultados voltam para `research/confronto/out/` num commit `[skip ci]`.

Com `out/` presente e os ODDS_RAW / ODDSBR_RAW extraídos localmente:

```
python research/confronto/mercado_confronto.py --pred research/confronto/out --market <pasta das odds> --out research/confronto/out_mercado --names research/confronto/dados/nomes_jogadores.csv
python research/confronto/posjogo_confronto.py --pred research/confronto/out --out research/confronto/out_mercado
python research/confronto/relatorio_confronto.py --bt research/confronto/out --mkt research/confronto/out_mercado --pj research/confronto/out_mercado --names research/confronto/dados/nomes_jogadores.csv --out research/confronto/out_mercado
python -m pytest -q research/confronto
```

Nenhum crédito da odds-api.net foi gasto. Só foram usadas odds já capturadas no BDH.

## Limitações

- Não há dados de rastreamento nem de posição. O perfil é um vetor de box score e não um papel observado. Assistências potenciais não existem na base.
- Arremessos assistidos e zonas estão só no play-by-play de 2026-27 e não foram usados.
- A Betano cobre só 6 dias, e o consenso SGO cobre 16. Os IC de retorno são largos.
- O fg3a que passou na régua é tentativas de 3, um mercado que a Betano não oferece. O efeito em 3PM convertidas não passou.
- Os 96 testes foram corrigidos por Holm, mas a escolha do núcleo e da régua veio de rodadas anteriores. Ainda existe algum viés de seleção entre rodadas.

## Riscos

- Promover uma variante com base em ganho de MAE de 0,5% não muda o resultado contra a casa. O mercado já incorpora o adversário.
- O fator de defesa em escala real é pequeno (3% a 5%). Um ajuste grande no painel com base nele seria ruído.

## Recomendação

Manter tudo em sombra. Não promover nenhuma variante ao motor oficial.

Hipóteses para a próxima rodada, cada uma com teste próprio antes de qualquer mudança:
- a) reduzir a reação do motor à forma recente em assistências;
- b) usar o fator de 3PA só como componente interno de 3PM;
- c) revisar a calibração da regra do painel, que prevê 67% e acerta 51% na Betano.
