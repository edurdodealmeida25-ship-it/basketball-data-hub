# Odds no T-15 depois da escalação (experimental)

Aprovado pelo Eduardo em 06/12/2026 para a validação do E1 nos promovidos a titular. Só registro; nada volta para o motor.

**Ordem na execução do T-15:** escalação e disponibilidade → registro das projeções V7.1 e E1 (`BDH_<d>_T15_SOMBRAE1_*.csv`) →
coleta de odds (`ops/odds_t15.py`) → `BDH_<d>_T15_ODDSE1_<horário>.json`, com os três horários no bloco `ordem`.

**Isolamento:** o arquivo não se chama `ODDS_RAW`. Comparação com casas, CLV, sombras de mercado, agente de mercado, múltipla e
auditoria não o leem; o fechamento delas continua sendo o do T-30. A especificação da sombra do E1 não muda. Só a pesquisa
(`research/promovidos/livro.py`) lê a coleta.

**Orçamento (SportsGameOdds, 1 jogo = 1 objeto, mesmo livro-caixa `ops/odds_usage.csv`, modo `T15E1`):**
- só os jogos da faixa que ainda não começaram e têm registro da sombra; uma requisição por execução;
- cede a vez: não coleta se o dia passaria de 60 − 10 objetos ou os 30 dias de 2.000 − 300;
- teto próprio de 16 objetos por dia;
- o passo é opcional (`continue-on-error`, 2 minutos): falha, corte ou falta de chave não afetam a execução.

Consumo: hoje a operação gasta 3 objetos por jogo (manhã, T-60, T-30); com o T-15, 4. Em dias de até 12 jogos, tudo cabe
(12 × 4 = 48 ≤ 50). Em dias de 13 a 15 jogos, as últimas faixas ficam sem a coleta do T-15 e as rotinas existentes seguem intactas.
