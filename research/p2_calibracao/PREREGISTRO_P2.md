# P2 — Recalibração das pernas da múltipla (pré-registro, 06/12/2026)

Aprovada por Eduardo em 06/12/2026, às 13h25Z, exclusivamente como pesquisa prospectiva. A P2 não altera:

- os motores V3 e V7.1;
- as sombras;
- as seleções;
- a regra da múltipla, `ops/multipla.json`, versão 2026-12-03, hash `50ef1e83db12`.

As múltiplas continuam só em simulação. A P3 e a P4 não foram autorizadas.

Os parâmetros estão congelados em `p2_params.json`. O código de avaliação é `p2_avaliacao.py`. Os dois foram gravados antes da primeira rodada elegível.

## 1. Pergunta

A chance do BDH acrescenta informação à probabilidade da casa sem margem nas pernas que a regra da múltipla considera?

Ausência de evidência não é evidência de ausência. Um IC que contém zero é **inconclusivo**.

## 2. Rodadas e horizonte

- São elegíveis as rodadas a partir de **07/12/2026**.
- As rodadas de 03 a 05/12 serviram para estimar o k e ficam fora da avaliação. Elas só podem ser rodadas com `--exploratorio`.
- **Horizonte mínimo:** 10 rodadas elegíveis e 150 pernas candidatas únicas, valendo o que acontecer por último.
- Esse é um piso para a primeira leitura, não uma garantia de poder estatístico. Se der inconclusivo nesse ponto, a resposta é continuar acumulando dados, não declarar ausência de efeito.

## 3. Métrica primária (única)

- **Fórmula:** ΔBrier = Brier(corrigida) − Brier(casa), nas **pernas candidatas únicas**.
- **Chance corrigida:** logit(p) = logit(casa) + k × [logit(BDH) − logit(casa)], com **k = 0,21 congelado**.
- **Origem do k:** foi estimado nas rodadas de 03 a 05/12, com IC 90% de −0,56 a 1,02. Ele é o objeto do teste, não uma correção confiável. Por isso não é exibido no relatório.
- **Intervalo:** IC 90% por bootstrap agrupado por rodada e jogo (2.000 reamostragens, semente 20261206).
- **Sensibilidade:** bootstrap agrupado só por rodada, quando houver pelo menos 5 rodadas.

**Leitura, fixada antes dos dados:**

| Resultado | Leitura |
|---|---|
| IC inteiro abaixo de 0 | A corrigida supera a casa. É evidência de informação incremental do BDH. |
| IC inteiro acima de 0 | A corrigida, com k = 0,21, piora a casa. Isso não prova que a informação é zero. |
| IC contém 0 | Inconclusivo. |

## 4. Medidas secundárias (não decidem)

Todas usam o mesmo bootstrap.

- **Calibração do BDH em três níveis, separados:**
  - universo: todo o mercado da manhã, no lado do modelo;
  - candidatas;
  - pernas efetivamente selecionadas na múltipla.
- **Em cada nível:**
  - acerto real menos a chance do BDH;
  - Brier do BDH, da casa e da corrigida;
  - ΔBrier do BDH contra a casa.
- **Recortes pré-registrados como hipóteses, não como filtros:**
  - EV acima de 15% contra EV até 15%;
  - vantagem acima de 10 pp contra vantagem até 10 pp.
  - Hipótese: a diferença entre o real e o BDH é mais negativa acima do limite. Esses limites não viram regra.
- **Duplas possíveis:** são só descritivas. São combinações das mesmas pernas, não observações independentes, e nunca entram como amostra.

## 5. Dados, duplicidade, horários e preços

- **Fonte:** branch `bdh/prospective-records`.
- **Arquivo de pernas:** `reports/<d>/BDH_<d>_PRELIMINAR_MULTIPLA_*.csv`, o arquivo oficial do dia, pela mesma lógica de `ops/multipla.official_file`.
- **Arquivo do universo:** `BDH_<d>_PRELIMINAR_MERCADO_MANHA_*.csv`.
- **Hash da regra:** uma rodada com hash diferente de `50ef1e83db12` é excluída e registrada.
- **Horários:** a perna sai se foi gravada ou coletada depois do início do jogo.
- **Preço executável:** a odd da casa precisa ser maior que 1 e o lado oposto precisa estar na mesma casa e na mesma linha. Sem isso, não há probabilidade sem margem.
- **Duplicidade:** uma perna única é a combinação de data, jogador, métrica, lado e linha. A mesma perna em várias casas conta uma vez.
- **Escolha entre casas (regra fixa, independente do EV):**
  - a probabilidade da casa é a **média das probabilidades sem margem das casas que ofereciam aquela perna**;
  - o EV das medidas secundárias usa a melhor odd disponível.
  - *Reconciliação de 06/12:* a diferença entre 52,4% no geral e 51,5% na média ponderada dos recortes de EV vinha de duas deduplicações diferentes. O geral ficava com a primeira casa do arquivo; os recortes ficavam com a casa de maior EV. Esta regra única elimina a diferença.
- **Devoluções:** jogador sem minutos ou sem resultado nas fontes fica fora e é contado em `p2_problemas.csv`. Um resultado igual à linha conta como devolução e é excluído. Com linhas x,5, isso não deveria ocorrer.
- **Resultado real:**
  - vem dos registros que a auditoria já grava: `ops/clv_avaliacao.csv`, `ops/sombra_m_avaliacao.csv`, `ops/sombra_avaliacao.csv`, `ops/selecoes_preco.csv` e `ledger/*.csv`;
  - os conflitos entre fontes são contados;
  - as pernas sem cobertura são listadas, junto com o possível viés.

## 6. Dependência

- As pernas do mesmo jogador e do mesmo jogo não são independentes. A rodada também traz um choque comum.
- O IC primário reamostra por jogo dentro da rodada. A sensibilidade reamostra por rodada.
- Na amostra exploratória de 03 a 05/12, a coleta da manhã só pegou **7 jogos** (3, 2 e 2), porque as props ainda não estavam abertas para os demais. Com tão poucos jogos, qualquer IC fica frágil. Na rodada de 06/12, a coleta já cobriu 7 jogos num único dia.

## 7. Resultado exploratório de referência (03 a 05/12, NÃO elegível)

Rodado com `--exploratorio` sobre o mesmo código:

| Nível | Pernas | BDH | Casa | Corrigida | Real | ΔBrier corr − casa (IC 90% por jogo) |
|---|---|---|---|---|---|---|
| Candidatas | 176 | 61,4% | 52,5% | 54,4% | 55,1% | −0,0001 (−0,004 a +0,004) |
| Universo | 373 | 55,9% | 52,6% | 53,3% | 54,7% | +0,0001 (−0,001 a +0,001) |
| Selecionadas | 7 | 71,1% | 56,4% | 59,7% | 42,9% | sem IC (n pequeno) |

- **Real − BDH nas candidatas:** −6,2 pp, com IC 90% por jogo de −12,3 a +0,4. É inconclusivo quando se agrupa por jogo.
- **EV > 15%:** 58 pernas, BDH 62,6%, casa 49,8%, real 46,6%.
- **EV ≤ 15%:** 118 pernas, BDH 60,8%, casa 53,8%, real 59,3%.

## 8. O que não muda

Nada disso altera a seleção, a ordem das pernas, os limiares, o relatório (exceto o aviso da P1 simplificada), os motores ou as sombras. Uma revisão deste protocolo depois de 07/12 só vale com nova aprovação do Eduardo, registrada por escrito, e não apaga esta versão.
