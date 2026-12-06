# Odds no T-15 depois da escalação (experimental)

Aprovado pelo Eduardo em 06/12/2026 para a validação do E1 nos promovidos a titular. Só registro; nada volta para o motor.

**Ordem na execução do T-15:** escalação e disponibilidade → registro das projeções V7.1 e E1 (`BDH_<d>_T15_SOMBRAE1_*.csv`) →
coleta de odds (`ops/odds_t15.py`) → `BDH_<d>_T15_ODDSE1_<horário>.json`, com os três horários no bloco `ordem`.

**Isolamento:** o arquivo não se chama `ODDS_RAW`. Comparação com casas, CLV, sombras de mercado, agente de mercado, múltipla e
auditoria não o leem; o fechamento delas continua sendo o do T-30. A especificação da sombra do E1 não muda. Só a pesquisa
(`research/promovidos/livro.py`) lê a coleta.

**Orçamento (SportsGameOdds, 1 jogo = 1 objeto, mesmo livro-caixa `ops/odds_usage.csv`, modo `T15E1`):**
- só os jogos da faixa que ainda não começaram e têm registro da sombra; uma requisição por execução;
- cede a vez: guarda 2 objetos (T-60 e T-30) para cada jogo do dia que começa depois da faixa atual e só coleta se, com essa reserva,
  o dia ficar dentro de 60; sem a agenda do dia, guarda 30. Também não coleta se os 30 dias passariam de 2.000 − 300;
- teto próprio de 16 objetos por dia;
- o passo é opcional (`continue-on-error`, 2 minutos): falha, corte ou falta de chave não afetam a execução.

Consumo: hoje a operação gasta 3 objetos por jogo (manhã, T-60, T-30); com o T-15, 4. Um dia de 15 jogos cabe inteiro no teto de 60;
acima disso, o T-15 é o primeiro a ceder e as rotinas existentes seguem intactas.

**Integridade (06/12):** o coletor só aceita o registro de projeções criado na mesma execução (arquivo posterior ao início dela e
gravado há no máximo 15 minutos), grava o `run_id`, o início da requisição, o recebimento da resposta e, por partida, a escalação e as
projeções usadas. Nunca grava por cima de uma coleta. No livro, uma comparação com a casa só é válida com projeção gravada antes, feita
com a mesma escalação, e com a requisição de odds posterior às duas; os demais casos ficam registrados como inválidos, com o motivo.

**Painel depois de cada faixa:** `BDH_<d>_<MODO>_PAINELE1_*.html` no T-60, T-30 e T-15, gerado só com arquivos já gravados.
