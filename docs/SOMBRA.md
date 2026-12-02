# Experimentos em sombra A, B e C (pré-registro, 02/12/2026)

Eduardo aprovou em 02/12 ("A, B e C em sombra"). O que vale para os três:

- Nada muda no V3, no V7.1, nas seleções entregues, nos relatórios nem no layout. A sombra só grava registros à parte.
- Os parâmetros foram congelados em `ops/shadow_experiments.json`. O ajuste usou só 2024-25 e 2025-26 (`research/analysis/shadow_coefs.py`). O teste de 2026-27 e as rodadas prospectivas não entraram em nenhum ajuste.
- Cada execução PRELIMINAR, T-60 e T-30 grava `reports/<d>/BDH_<d>_<MODO>_SOMBRA_<stamp>.csv` antes do jogo. A gravação acontece depois da entrega, em commit próprio.
- Na manhã seguinte, `ops/shadow_audit.py` usa o último registro pré-jogo de cada jogo, com prioridade T60 > T30 > PRELIMINAR. Ele acrescenta as linhas em `ops/sombra_avaliacao.csv` e reescreve `ops/sombra_resumo.csv`. A auditoria normal não muda.
- Critério de leitura fixado agora: discutir promoção só com pelo menos 10 rodadas e IC 95% (reamostragem por jogo) que exclua zero, a favor do experimento. Mesmo assim, só promover com aprovação do Eduardo.

| | Experimento | Como funciona | Base no relatório de 02/12 |
|---|---|---|---|
| A | Alerta de retorno de jogador-chave | Para os companheiros de quem voltou nos 5 jogos a partir do retorno, a média do V7.1 recebe um deslocamento fixo por métrica: pts −0,47, reb −0,13, ast −0,12, fg3m −0,07. Jogador-chave é quem tem pelo menos 8 das últimas 15 aparições na temporada com média de pelo menos 25 min e ficou pelo menos 5 jogos fora. Para quem volta hoje, vale o boletim: se estiver declarado fora ou "doubtful", o caso é registrado mas não ajusta. | Companheiros ficaram −0,44 e −0,49 pts abaixo do V7.1 em 2024-25 e 2025-26, com IC excluindo 0. |
| B | Redistribuição por desfalque declarado (pts) | Usa a redistribuição do próprio motor, com status do boletim (fora = 0). Aplica a correção ridge congelada sobre a média do V7.1: `v71 + ((Z − mu)/sd)·b`. O ajuste é centrado, então com Z = 0 a correção não é zero. | −0,97% de MAE na validação (IC < 0). No teste, −0,35% (IC cruza 0). Por isso o experimento é só sombra. |
| C | Regra sem Under "forte" e sem gatilho por função | É um filtro sobre as seleções entregues. Excluí as de Under em "Convergência forte" e aquelas cuja célula do adversário veio de "vs função". | Under forte ficou −5 a −6 pp abaixo do esperado. Gatilho por função ficou −9 a −16 pp. |

As probabilidades em sombra usam a mesma distribuição congelada do V7.1: empírica em pontos e binomial negativa nas demais métricas. Ela é só avaliada na média alternativa. Antes de usar a média refeita, o código confere se ela bate com a registrada; se não bater, aquele jogador fica sem sombra.

## D — leitura coletiva do jogo (aprovado por Eduardo em 02/12, 19h13Z)

O potencial do time no confronto (`ops/potential.py`, já gravado em cada execução) é comparado com o lado da seleção. Pares fixos:
- **Principais:** pts ↔ posses e cestas de 3 ↔ tentativas de 3. As duas métricas coletivas foram validadas no PR #25.
- **Secundários:** rebotes ↔ rebotes disponíveis e assistências ↔ assistências do time. São contextuais.

Classificação:
- **Conflito:** Over com o time "reduzido", ou Under com o time "elevado".
- **Apoio:** seleção alinhada com a classe do time.
- **Neutro:** demais casos.

Nada é filtrado. A conferência mede duas coisas: o resíduo do V7.1 por classe do time em todas as leituras, e o acerto das seleções em conflito × apoio. D ainda não tem retrospecto histórico: é confirmação só prospectiva.

Limitações conhecidas:

- A segue a definição do estudo, que conta aparições dentro da temporada. Quem volta depois de perder a temporada anterior inteira e tem menos de 8 jogos na atual não entra. É o caso de Haliburton em 01/12, com 5 jogos em 2026-27.
- C não reclassifica ninguém: só retira seleções.
