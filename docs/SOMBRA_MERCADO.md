# Sombra M6: método de mercado (Under com EV ≥ +7%)

Pré-registrada em 04/12/2026, a pedido do Eduardo, a partir do guia de NBA Player Props de @nuncafoisorte_ (OddsNotifier).
Números declarados por ele, sem auditoria: 3.101 entradas na temporada 2025/26, odd média 1,95, stake média 1,22 u, ROI de 7,42%.

O método não tem modelo de jogador. Ele segue o mercado: quando a odd do Under cai numa casa de referência, procura outra casa
que ainda pague mais (ou que tenha uma linha melhor) e entra se o valor esperado passar de +7%. Aqui ele roda **só em sombra**:
nada entra no motor (V3 e V7.1 congelados em c75efdd), nas seleções, nos cartões, na múltipla nem na banca do agente de mercado.

## Regra (congelada em `ops/shadow_mercado.json`, hash em cada linha)

| Guia (OddsNotifier) | Sombra no BDH |
|---|---|
| Player Props, só Under | Under em pontos, rebotes, assistências, cestas de 3 e pts+reb+ast |
| Referências: Pinnacle, FanDuel, DraftKings | FanDuel e DraftKings (a Pinnacle não vem no plano gratuito da SportsGameOdds) |
| Fixed Limit 0,03 | queda de 0,03 ou mais na odd do Under da referência, na mesma linha, desde a coleta anterior; a queda de linha também conta |
| Horas para o jogo: 6 | só coletas nas últimas 6 h antes do jogo (T-60 e T-30); a coleta das 07h30 serve de "antes" |
| Ignorar odds acima da abertura | ignora se a linha está acima da de abertura, ou se na mesma linha a odd do Under está acima da de abertura (abertura de consenso da SGO) |
| EV mínimo 107% | EV = odd da outra casa × chance justa ≥ 1,07 |
| Odd mínima 1,25 | igual |
| Diferença mínima entre linhas 0,5 | candidatas na mesma linha ou numa linha pelo menos 0,5 acima (melhor para o Under) |
| Ignorar indisponíveis | igual (`available=false` e cotações paradas há mais de 24 h ficam fora) |
| Liquidez mínima £200 | não aplicável: a SGO não informa limite |
| Kelly ¼, banca 100 u, máx. 2 u, mín. 1,25 u (simples) | igual, em degraus de 0,25 u |

**Chance justa**: consenso sem margem das referências que cotam a linha (o mesmo critério do agente de mercado). Sem nenhuma
referência na linha, vale o consenso sem margem das outras casas que cotam os dois lados dela.

**Uma entrada** por jogo × jogador × estatística: a primeira coleta que passa na regra (a de maior EV dentro dela). Alertas que não
entram também ficam gravados, com o motivo, e servem de controle.

## Onde roda

- Pré-jogo: passo "Sombra M6" do `bdh-game-reports.yml` (PRELIMINAR, T-60, T-30). Lê a coleta desta execução e as anteriores do dia
  e grava `BDH_<d>_<MODO>_SOMBRAMERCADO_<stamp>.csv`. **Custo na SGO: 0 requisições e 0 objetos a mais.**
- Manhã (07h30): `routine.py como-foi` chama `shadow_mercado.audit_block`. Confere o resultado, calcula lucro e ROI com a stake da
  regra, CLV contra o fechamento justo (última coleta antes do jogo) e CLV em pontos, e grava `ops/sombra_mercado_avaliacao.csv`
  uma vez por rodada.

## Replay com as coletas reais (antes de ligar)

| Rodada | Coletas | Mercados com alerta | EV ≥ 1,00 | EV ≥ 1,03 | EV ≥ 1,07 (entra) |
|---|---|---|---|---|---|
| 02/12 | 10 | 253 | 17 | 2 | 0 |
| 03/12 | 5 | 56 | 1 | 0 | 0 |

Entre as casas americanas do plano gratuito, a diferença de preço quase nunca passa de +4%. Com a Pinnacle e casas como a Bet365 ou
a Novibet (as do guia), a dispersão é maior. A sombra vai medir isso; o grupo de controle "EV entre 0 e +7%" mostra se o sinal da
queda de odd tem valor mesmo sem chegar ao corte.

## Revisão

Mesma régua das sombras M1–M5: padrão em pelo menos 70% de 10 ou mais rodadas, com 150 ou mais casos. Os limiares não mudam com
os mesmos dados.
