# Múltipla da manhã e linha cedo × fechamento (03/12/2026)

Pedido do Eduardo de 03/12: ter a múltipla cedo, no relatório das 07h30, e medir na auditoria se vale pegar a linha cedo.
O motor não muda (V3 e V7.1 congelados em c75efdd). Tudo aqui roda depois do modelo. As odds das casas servem para escolher e auditar, nunca para projetar.

Código: `ops/multipla.py`. Regra congelada: `ops/multipla.json` (o hash vai em cada linha gravada). Testes: `ops/tests/test_multipla.py`.

## Manhã (PRELIMINAR das 07h30)

1. **Coleta de odds da manhã.** Uma requisição à SportsGameOdds com todos os jogos do dia. O arquivo é `BDH_<d>_PRELIMINAR_ODDSMANHA_<stamp>.json`. O nome difere de `*_ODDS_RAW_*` de propósito, para que a linha de fechamento da A1, da A2 e das sombras continue vindo só do T-60/T-30.
   - No máximo 2 coletas por dia. A segunda só acontece se a primeira cobriu menos da metade dos jogos com mercado de jogador.
   - Teto diário passou de 40 para 60 objetos (`SGO_DAY_CAP_OBJECTS`). A manhã também deixa 150 objetos de reserva no teto de 30 dias, para o T-60/T-30.
2. **Pernas candidatas.** Para cada casa, jogador, métrica, lado e linha (só linhas x,5), lemos a chance do V7.1 na mesma linha da casa, na distribuição congelada (`v71_dist.csv`). A perna entra se cumprir tudo isto:
   - preço real (A1): a odd da casa é igual ou maior que a odd mínima do modelo (1 ÷ chance);
   - vantagem sobre a casa (A2): a chance do modelo é maior que a probabilidade da casa sem margem (mesma casa, mesma linha);
   - a chance é de pelo menos 55% e a odd da casa é de pelo menos 1,30;
   - o jogador está fora do boletim ou disponível. "Provável" entra com aviso. Colega de time com V3 de 24 min ou mais em dúvida, improvável ou fora também gera aviso.
3. **Múltipla.** Uma perna por jogo, todas na mesma casa, porque é assim que o bilhete existe. As pernas sem aviso vêm primeiro e depois as de maior chance. A dupla usa as 2 primeiras e a tripla as 3 primeiras.
   - A chance da múltipla é o produto das chances. Jogos diferentes são tratados como independentes, o que é uma hipótese.
   - A margem da casa se acumula: a odd paga é o produto das odds, e cada perna já traz a margem dela. O relatório mostra a margem acumulada e a odd que a casa pagaria sem margem.
4. **Registro.** Antes do primeiro jogo, gravamos `BDH_<d>_PRELIMINAR_MULTIPLA_<stamp>.csv` (pernas e candidatas) e `.json` (para o relatório). Também gravamos `BDH_<d>_PRELIMINAR_MERCADO_MANHA_<stamp>.csv`, com todo mercado casado com a projeção e o lado do modelo, que alimenta a conferência da linha cedo. Vale a primeira múltipla do dia.
5. **Relatório enxuto.** Ganha a guia "Múltipla" em todas as edições do dia.

## Auditoria (manhã seguinte)

- **Múltipla:** cada perna é conferida na linha da casa. A perna de quem não jogou é anulada e a odd dela sai do produto. Os resultados vão para `ops/multipla_resultado.csv`, uma vez por rodada.
- **Linha cedo × fechamento (CLV):** os grupos são as pernas da múltipla, as candidatas, as leituras finais do BDH e o mercado todo no lado do modelo. Para cada um, comparamos a linha e a odd da manhã com a última coleta antes do jogo:
  - linha a favor: a linha andou e a da manhã ficou melhor para o nosso lado;
  - CLV de preço, só quando a linha não mudou: odd da manhã × probabilidade de fechamento sem margem − 1;
  - retorno na linha cedo × retorno na linha de fechamento.
  - Os resultados vão para `ops/clv_avaliacao.csv`, uma vez por rodada.
- **Sem coleta da manhã** (rodadas antigas): a linha cedo é a abertura que a própria fonte informa (`openBookOverUnder`/`openBookOdds`), marcada como "abertura".
- **Régua para tirar conclusão:** 10 rodadas e 150 casos, a mesma das sombras.

## Primeira leitura (30/11 a 02/12, abertura da fonte × fechamento)

O lado do modelo foi definido pela projeção da manhã contra a linha de abertura, para não usar informação do fechamento.

| Grupo | Casos | Linha a favor / contra | Retorno na abertura | Retorno no fechamento |
|---|---|---|---|---|
| Mercado todo, lado do modelo | 1.383 (1.253 com resultado) | 28,5% / 6,3% | +2,9% (IC 90%: −1,6% a +7,4%) | −6,4% (IC 90%: −10,5% a −2,0%) |
| Leituras finais do BDH | 42 | 16,7% / 14,3% | −20,8% | −29,7% |

- No mercado todo, a linha andou para o lado do modelo bem mais vezes do que contra ele.
- Na mesma linha, a odd de abertura foi um pouco pior (CLV de preço de −2,4%), porque a margem é maior na abertura.
- São só 3 rodadas, e a abertura da fonte pode ser anterior às 07h30. É um indício, não uma regra.
