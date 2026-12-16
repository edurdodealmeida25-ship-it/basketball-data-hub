# Mercados NBA — simulação offline

Na pasta deste arquivo, com Python 3.11 ou superior, execute `python sim.py` para calcular a conciliação e `python -m unittest -v` para reproduzir os testes. Não há cliente HTTP, credencial, agendamento ou envio ao inbox.

## Auditoria

base.csv é uma cópia de ops/oddsbr_usage.csv da branch bdh/prospective-records, com SHA-256 c28f213474bf3f24aa967bdb46e137750a3e1cc8c3ec2234912aa5c384a7baf8.
ajustes.csv documenta cinco execuções de dezembro de 2026. Em cada linha, run_id identifica a execução do GitHub Actions neste repositório. Os horários UTC das duas primeiras são os da resposta de eventos. Os demais são da primeira chamada registrada. Os jogos solicitados foram inferidos dos eventos consultados.

| Execução | Evidência | Estimativa |
|---|---|---:|
|49669564224|Eventos e duas consultas iniciais|3|
|49669870510|Eventos e 40 + 42 páginas|83|
|49673621670|Contador final e 42 páginas|43|
|49683425930|Contador final e 33 páginas|34|
|49688149879|Contador final e 42 páginas|43|

A execução 49668335284 parou antes da consulta. A simulação considera uma unidade por chamada, sem confirmação do fornecedor. conciliado.csv contém 316 + 206 = 522 unidades estimadas. Totais UTC de 15 e 16 de dezembro passam a 211 e 88. Nunca substitua o histórico ativo pela cópia. Antes de incorporar ajustes, conferir a cobrança, baixar o histórico atualizado e usar reconcile sobre ele. Gravar com verificação da revisão de origem e recalcular se ela mudar.

## Limites técnicos

A simulação usa um CSV fixo e SQLite compartilhado localmente. Cada tentativa reserva uma unidade antes da resposta. Falhas continuam pendentes e contam no orçamento. A janela móvel exclui o instante exato de 30 dias atrás. Os testes reproduzem contagens com dados sintéticos. A janela de planejamento de duas horas é experimental. O empacotador espera linhas já normalizadas com 12 campos da mesma rodada. Validação externa em cópia do inbox preservou dois eventos e 129.846 linhas após descompressão.

## Antes de ativar

1. Obter o conversor original de snapshots e comparar campo a campo com uma amostra conhecida. Validar tipos, rodada, horários e identificação dos eventos antes de aceitar atualizações.
2. Centralizar todos os consumidores de odds-api.net, inclusive abertura e coletas manuais. Usar armazenamento transacional persistente comum aos runners. Não copiar um SQLite por job. Reservar com relógio UTC do servidor e chave única por operação, jogo, página e tentativa. Impedir duplicação entre o diário de chamadas e o CSV. Conciliar pendências antes de repetir chamadas incertas.
3. Ligar o planejador ao scheduler em modo de simulação. Consultar agenda local antes de gastar, proteger a cota do motor e calcular o saldo a cada página. Não usar os limites experimentais como autorização para gastar.
4. Separar coleta de entrega. Persistir pacote validado com hash e data, reenviar sem coletar novamente, impedir regressão de horário e preservar a última versão completa. Testar em inbox isolado.
5. Rotacionar a chave exposta antes de usar credenciais. Só então avaliar um piloto com autorização de consumo e teto definido.

## Ponte de homologação com o BDH

Rode os testes a partir de research/nba_markets_offline no checkout completo da branch, com Git, pandas e numpy instalados. O arquivo test_bridge.py importa ops/scheduler.py e ops/odds_br.py do mesmo commit. Para executar apenas os testes originais sem essas dependências, use `python -m unittest test_sim`.

O módulo bridge.py usa um Git bare temporário exclusivo. Cada chamada de teste cria primeiro um commit com a reserva no CSV e no diário. A atualização de refs/heads/test-ledger exige que a revisão anterior ainda seja a mesma. Se outra execução vencer, a perdedora relê o saldo. Um segundo commit registra a resposta. Falhas sem resposta permanecem pendentes e continuam no saldo. O campo http_fail igual a zero também pode representar uma reserva pendente. Consulte o diário. Os campos de contagem de jogos ficam zerados no teste por chamada.

Os testes verificam o orçamento pelo leitor real do BDH, substituem a função de rede em events e snapshot e exercitam a decisão T60 do scheduler com agenda sintética e vínculo explícito entre IDs. A chave lógica da janela deve ser estável entre tentativas. O teste de concorrência usa quatro processos e um repositório local. O teto de 400 por dia para mercados é experimental. O limite compartilhado permanece 600 por dia UTC e 40.000 em 30 dias.

A ponte serve apenas para repositórios descartáveis. Ela cria uma árvore mínima, sem preservar outros arquivos. Não aponte para uma branch real. Em produção, usar um serviço comum de reservas com transações ou preservar a árvore remota e condicionar cada gravação à revisão lida. Substituir o lançamento agregado de log_usage ao ativar registros por chamada para evitar duplicação. Os testes não executam os fluxos completos de abertura e coleta. A publicação em diretório temporário espera linhas previamente convertidas. O conversor de snapshots brutos e o transporte entre runners continuam fora deste ensaio.
