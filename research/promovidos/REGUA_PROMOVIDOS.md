# Régua dos promovidos a titular — registrada em 06/12/2026, antes de qualquer dado prospectivo

Aprovada pelo Eduardo em 06/12/2026 ("Livro, painel e odds no T-15", com as condições da mensagem das 09h53 de Brasília).
Nenhum critério abaixo muda depois da primeira rodada gravada. A sombra do E1 (`ops/e1_sombra.json`, versão E1-sombra-2026-12-06)
fica exatamente como está; E2, E3, normalização forçada para 240 e motor de roteiro não entram.

## Unidade
Um **promovido identificado antes do jogo** é o jogador da base do dia (`BDH_<d>_E1BASE.csv`) que aparece como titular na última
escalação gravada antes do início (horário principal: T-15) e cuja titularidade recente é ≤ 0,4 (titular hoje − titular nos 5
últimos ≥ 0,6). Rebaixados (≤ −0,6) são o controle, com a mesma conta. Erros de confirmação (identificado e não começou), ausências
(identificado e não jogou) e casos sem linha ficam no livro e são contados à parte; só entram na eficácia os que jogaram.

## Ordem temporal
Uma comparação com a casa só é válida quando: escalação coletada ≤ projeções gravadas ≤ odds coletadas < início do jogo.
Os casos fora dessa ordem ficam no livro com `temporal_valido = False` e o motivo, e não entram nas validações 2 e 3.

## Horizonte
- Primeira leitura de eficácia: ≥ 300 promovidos identificados no horário principal que jogaram, ≥ 210 deles com linha
  temporalmente válida, ≥ 30 rodadas. Antes disso, só integridade (cobertura, divergência, falhas de coleta, contagens).
- O retrospectivo estima 271 casos para o efeito inteiro de pontos e 1.084 para metade. Por isso: se a primeira leitura for
  inconclusiva (intervalo cruza zero), há uma segunda e última leitura com 1.084 promovidos ou no fim da temporada regular, o que
  vier primeiro. Cada leitura usa intervalo de 97,5% (duas leituras, erro total de 5%).

## Três validações, separadas
1. **Esportiva (contra o V7.1, mesmos jogadores).** Passa se, nos promovidos: o erro absoluto de minutos cair ≥ 15% e o de pontos
   ≥ 4%, ambos com o intervalo por rodada inteiro abaixo de zero; e a calibração melhorar (viés de pontos mais perto de zero e
   parcela de resultados abaixo da projeção mais perto de 50%). Rebotes, assistências e cestas de 3 são relatados em separado e
   não podem piorar com intervalo inteiro acima de zero.
2. **Preditiva contra o mercado.** Brier do E1 menor que o da casa sem margem, nos mercados temporalmente válidos dos promovidos,
   com o intervalo por jogador inteiro abaixo de zero. Métricas relatadas em separado; a decisão é no conjunto.
3. **Econômica.** Simulação com os preços coletados depois da escalação: 1 unidade no lado em que a chance do E1 supera a da casa
   sem margem em ≥ 3 pontos percentuais, à odd registrada. Passa com retorno > 0 e intervalo por rodada inteiro acima de zero.

O E1 pode ser aprovado como melhoria de projeção (1) sem demonstrar 2 ou 3. Nenhuma das três promove nada sozinha: promoção ao
motor e qualquer uso em seleção dependem de nova aprovação do Eduardo.

## Cobertura do elenco (referência auxiliar)
Código congelado em `research/e1b` (commit 138f085). Fora das seleções e dos relatórios da operação. Avaliada só em jogos a partir de
06/12/2026, na primeira leitura (≥ 30 rodadas): passa se o erro de minutos for menor que o da média simples da temporada com
intervalo por rodada abaixo de zero e a faixa de 10% a 90% cobrir entre 75% e 85% dos casos.
