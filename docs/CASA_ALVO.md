# Medição no preço da Stake (04/12/2026)

O Eduardo aposta só na Stake (internacional). As odds que o BDH grava vêm de casas americanas, em que ele não consegue apostar. Esta camada mede os mesmos mercados na linha e na odd da Stake.

## O que foi encontrado em 04/12

- Nas 30 coletas de T-60 e T-30 gravadas de 30/11 a 03/12 e nas 2 coletas da manhã, a Stake não aparece nenhuma vez.
- As casas presentes são FanDuel, DraftKings, ESPN BET, Caesars, Bovada e BetMGM, com poucos registros de PointsBet, Unibet e William Hill.
- O coletor (`ops/odds_compare.py`) não filtra casas. Ele recebe o que o plano entrega.
- O BDH usa o plano gratuito da SportsGameOdds. Segundo o site da fonte em 04/12/2026, esse plano cobre 9 casas, exatamente as 9 acima.
- A fonte lista a Stake (identificador `stake`) com props de jogador da NBA, mas só nos planos pagos. O primeiro deles custa US$ 149 por mês, ou US$ 99 por mês no plano anual, e tem 7 dias de teste.

Enquanto a Stake não vier na coleta, “vale”, retorno e acerto contra a linha seguem medidos em preços de outras casas.

## O que a camada faz

Código: `ops/casa_alvo.py`, chamado pela auditoria da manhã (`routine.py como-foi`). Definições fixas em `ops/casa_alvo.json`, com o hash em cada linha gravada.

- Não faz requisição e não gasta cota. Lê os `*_ODDS_RAW_*`, os `*_ODDS_COMPARA_*` e os registros da sombra R, todos gravados antes do jogo.
- Preço da Stake: linha e odds do campo `byBookmaker`, na última coleta antes do início, com Over e Under na mesma linha.
- Universo: os mercados do último registro da sombra R antes de cada jogo que também têm preço na Stake. São os mesmos casos e o mesmo horário de corte para os dois preços.

| Medida | Como é feita |
|---|---|
| Cobertura | Mercados com preço na Stake sobre os mercados com consenso, por rodada |
| Linha e margem | Quanto a linha da Stake coincide com o consenso e a margem de cada preço |
| Lado do modelo | Over se a média do V7.1 está acima da linha, Under se abaixo, definido na linha de cada preço |
| Lado da média da temporada | Mesma regra, com a média da temporada |
| Under em tudo | Controle |
| Direção da leitura | Alta = Over, baixa = Under, só onde há leitura |
| Leituras finais | A Stake paga a odd mínima? Mesma conta da regra A1, olhando só a Stake |

Cada lado é conferido contra a probabilidade sem margem daquele preço e pelo retorno por unidade na odd dele. O intervalo de 90% reamostra jogos inteiros e só aparece com 10 ou mais jogos.

Status das leituras finais na Stake:

| Status | Significado |
|---|---|
| `vale` | Linha da Stake igual à da leitura ou mais fácil, com odd igual ou acima da odd mínima da leitura |
| `nao_vale` | Mesma situação, com odd abaixo da odd mínima |
| `linha_dificil` | A Stake só tem linha mais difícil que a da leitura |
| `sem_preco` | A Stake não tem o mercado |

O acerto das leituras é conferido na linha da Stake, que é onde a aposta seria feita.

## Registros

Gravados uma vez por rodada, só quando a Stake veio na coleta:

- `ops/casa_alvo_avaliacao.csv`: mercados com preço na Stake, conferidos nos dois preços.
- `ops/casa_alvo_leituras.csv`: leituras finais com o status do preço na Stake.

## O que não muda

- V3 e V7.1 (c75efdd) seguem congelados. Nenhuma linha ou odd entra no motor.
- Cartões, limiares e a regra A1 seguem iguais. A regra A1 continua aceitando qualquer casa da coleta.
- `book_audit.price_status` ganhou um parâmetro opcional para olhar uma casa só. Sem ele, o comportamento é o de antes.

## Quando a Stake passar a vir na coleta

Nada precisa mudar neste módulo: o bloco passa a mostrar os números na rodada seguinte. Dois cuidados antes de trocar de plano:

1. **Fixar a lista de casas na requisição.** Um plano com mais casas pode mudar o consenso (`bookOverUnder`, `bookOdds`) e deixa a regra A1 mais fácil de cumprir, porque ela aceita a melhor odd entre todas as casas. Isso mudaria a seleção durante a confirmação. A requisição deve pedir as 9 casas atuais mais a Stake.
2. **Decidir se a regra A1 deve olhar só a Stake.** Hoje um cartão pode “valer” por uma casa em que o Eduardo não aposta. Trocar isso é mudança de regra e fica para decisão dele, fora do período de confirmação ou com registro explícito da data.
