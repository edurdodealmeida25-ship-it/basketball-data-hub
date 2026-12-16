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

Rode os testes a partir de research/nba_markets_offline no checkout completo da branch, com Git, pandas, numpy e cryptography instalados. O arquivo test_bridge.py importa ops/scheduler.py e ops/odds_br.py do mesmo commit. Para executar apenas os testes originais sem essas dependências, use `python -m unittest test_sim`.

O módulo bridge.py usa um Git bare temporário exclusivo. Cada chamada de teste cria primeiro um commit com a reserva no CSV e no diário. A atualização de refs/heads/test-ledger exige que a revisão anterior ainda seja a mesma. Se outra execução vencer, a perdedora relê o saldo. Um segundo commit registra a resposta. Falhas sem resposta permanecem pendentes e continuam no saldo. O campo http_fail igual a zero também pode representar uma reserva pendente. Consulte o diário. Os campos de contagem de jogos ficam zerados no teste por chamada.

Os testes verificam o orçamento pelo leitor real do BDH, substituem a função de rede em events e snapshot e exercitam a decisão T60 do scheduler com agenda sintética e vínculo explícito entre IDs. A chave lógica da janela deve ser estável entre tentativas. O teste de concorrência usa quatro processos e um repositório local. O teto de 400 por dia para mercados é experimental. O limite compartilhado permanece 600 por dia UTC e 40.000 em 30 dias.

A ponte serve apenas para repositórios descartáveis. Ela cria uma árvore mínima, sem preservar outros arquivos. Não aponte para uma branch real. Em produção, usar um serviço comum de reservas com transações ou preservar a árvore remota e condicionar cada gravação à revisão lida. Substituir o lançamento agregado de log_usage ao ativar registros por chamada para evitar duplicação. Os testes não executam os fluxos completos de abertura e coleta. A publicação em diretório temporário espera linhas previamente convertidas. O conversor de snapshots brutos e o transporte entre runners continuam fora deste ensaio.

## Reservas compartilhadas no laboratório Git

O módulo shared.py mantém a árvore do checkout e altera somente lab/usage.csv e lab/requests.json. Exige a branch bdh/lab-reserva-206, um marcador e uma linha inicial de saldo sintético. Cada cliente lê a revisão, valida a correspondência entre diário e CSV, aplica a mudança e faz push sem força. Quando outro cliente avança a branch, o perdedor relê e recalcula. Se a situação permanecer incerta, a chamada não prossegue. Nunca use dados reais nesse laboratório.

Os testes de test_shared.py criam clientes com checkouts independentes contra um servidor Git em diretório temporário. Exercitam disputa sincronizada, cancelamento, diário incompleto, janela T60, paginação simulada e reentrega em pasta temporária. Execute `python -m unittest -q` nesta pasta com o checkout completo. Não é necessário fornecer token nem chave de odds.

### Ensaio no GitHub

O teste remoto usou a integração GitHub para gravar duas propostas irmãs a partir da revisão 11c86f6b29f83af4c72b00835855ab0a63c19472. A atualização para 488c25a9f7e7680d7bca455f243d4c78ee78c347 venceu. A outra retornou erro genérico. A releitura confirmou 599 + 1 unidades, uma reserva e o marcador intacto. O código de orçamento rejeitou a segunda tentativa com saldo esgotado. A revisão 775957c564942b280b06e902971230dd15122f04 marca resposta fictícia 200. Nenhuma consulta ao fornecedor foi feita.

O caminho HTTPS do cliente Python ainda não foi executado em runners do Actions. O laboratório valida concorrência e integridade, sem substituir o armazenamento de produção. Cada página geraria dois commits, o que pode exceder a capacidade operacional do GitHub em rodadas grandes. Antes da ativação, medir a carga com dados sintéticos e avaliar reservas por lote ou serviço transacional. Preservar histórico e pendências em caso de falha. Não habilitar coletas pagas com este cliente.

## Reservas por lote

Use batch.collect no laboratório para uma janela T60 com identificador estável entre tentativas. O teto por chamada da função é uma reserva integral, por padrão 50 unidades. O primeiro commit retém o lote no saldo compartilhado antes da consulta de eventos. O segundo registra eventos e páginas efetivamente consultados, devolvendo a diferença. Os limites são 600 por dia UTC e 40.000 em 30 dias, com subcota experimental de 400 para mercados. O horário final é o da última chamada para uma contagem conservadora na janela móvel.

Em caso de interrupção, paginação incompleta, mudança do dia UTC ou erro de gravação, trate o lote pendente como comprometido até conciliação. Não há liberação automática por tempo. Não repita a janela com outro identificador. A função requer respostas injetadas e o repositório de teste. O workflow bdh-lotes-offline usa Git temporário no runner e não publica dados.

## Integração T60 e reentrega offline

t60.execute usa o plano do scheduler e o mapeamento explícito ESPN para selecionar apenas jogos T60. Cada jogo tem uma janela estável por data e ID. A reserva padrão de 50 por jogo inclui a busca de eventos. A resposta normalizada é compactada e cifrada antes da liquidação. O diário recebe o SHA-256 do arquivo cifrado. A entrega reúne os jogos em um arquivo temporário e preserva a versão anterior se a validação falhar. Use uma pasta de teste por rodada.

t60.retry recupera lotes liquidados mesmo depois da janela, sem nova consulta ou gravação de consumo. Se um lote faltar, estiver pendente ou não passar na conferência, a entrega para. Não usar o diário público para dados brutos ou pacotes reais. Em produção será necessário armazenamento privado durável com controle de acesso, retenção e limites de tamanho. A proteção de arquivo vale apenas para processos no mesmo sistema de arquivos. Os testes exercitam a entrada normalizada, sem acesso à API ou publicação no site.

## Pacotes privados de homologação

Passe vault=Vault(diretorio, chave) para t60.execute e t60.retry. Use diretório exclusivo fora do checkout, com permissões 0700 e chave aleatória de 32 bytes fornecida separadamente. A chave de teste é efêmera. O teste com um segundo processo transmite a chave pela entrada padrão e compara os arquivos finais byte a byte. O teste entre máquinas usa apenas o artefato sintético descrito abaixo.

O formato usa nonce aleatório de 12 bytes e AES-256-GCM. O identificador lógico da janela autentica o vínculo com o lote. Os arquivos privados têm modo 0600. A entrega final permanece no formato JSON gzip esperado pelo publicador e deve ficar em uma pasta protegida. Um erro de armazenamento mantém a reserva pendente. Uma falha posterior de liquidação pode deixar um objeto órfão. Não o remova sem conferir o diário e as operações em andamento.

Esta implementação exige sistema de arquivos compartilhado entre processos. Runners independentes precisam de armazenamento persistente e gestão de chaves antes do uso real. Não há migração automática de antigos pacotes embutidos no diário.

## Persistência entre executores independentes

O job test cria dois lotes artificiais e envia um único arquivo t60.bin pelo serviço de artefatos do GitHub Actions. A retenção solicitada é de um dia. O job recover baixa pelo ID, em outra máquina, e recebe os dois hashes pelo canal de saídas dos jobs. A rede fica desligada durante a criação e a recuperação. O teste falha se o identificador de inicialização do Linux coincidir ou se a saída gzip não for idêntica à original.

transfer.seal recebe a chave separadamente e cifra os lotes, a cópia do diário e o mapeamento de eventos com AES-GCM. A autenticação vincula o arquivo ao repositório, execução e commit. transfer.restore recria um cofre temporário e usa a rotina de reentrega sem chamar o coletor. O artefato representa uma versão imutável para leitura. Ele não coordena reservas concorrentes nem substitui um banco transacional.

A rotina runner_demo.py usa exclusivamente exemplos fictícios e uma chave de demonstração derivável de informações públicas. Não há confidencialidade para os exemplos. Nunca use essa rotina para dados reais. Para operação contínua, forneça chave privada de 32 bytes por um gerenciador de segredos aos dois executores, defina a política de retenção e mantenha uma referência confiável ao ID, escopo e hashes fora do pacote. O workflow atual recupera na mesma execução. Não instala agendamento nem publica no site.

## Recuperação em execuções distintas

O fluxo bdh-t60-cross.yml é acionado por alteração de cross.json na branch de homologação. O campo source igual a 0 gera o artefato. Após o sucesso, um segundo commit com o ID numérico da execução de origem recupera o pacote durante o prazo de retenção de um dia. O teste confere fluxo, evento, origem, branch, revisão, perfil, máquina e SHA-256. Uma nova execução de recuperação não inicia a coleta. A suíte bdh-lotes-offline continua sendo um ensaio separado.

O perfil fixture usa exclusivamente dados de teste com chave pública reproduzível. O perfil private exige BDH_T60_LAB_AES_V1 no GitHub Actions Secrets, com 32 bytes aleatórios em Base64 padrão. O valor deve ser o mesmo nas duas execuções. Este perfil não recorre à chave de demonstração. Os testes unitários usam chaves descartáveis em memória. A chave é exclusiva da homologação e não autentica chamadas ao provedor de odds. Nunca coloque o valor no JSON, no histórico Git, em saídas do job ou em artefatos.

Para provisionar em uma sessão administrativa autorizada, confira se o nome está livre e execute `openssl rand -base64 32 | gh secret set BDH_T60_LAB_AES_V1 --repo edurdodealmeida25-ship-it/basketball-data-hub`. A API de segredos exige permissão de escrita. O perfil privado precisa de duas novas execuções com profile igual a private. Não reutilize o artefato fixture.

### Cadastro sem imprimir a chave

Em uma sessão administrativa confiável com Python 3 e GitHub CLI autenticado, execute `python3 provision.py` nesta pasta. O script consulta os nomes, interrompe em caso de erro de acesso e preserva o segredo se já estiver cadastrado. Quando necessário, gera 32 bytes aleatórios e transmite a chave por entrada padrão para gh secret set. A confirmação verifica apenas o nome. Não execute provisionamentos simultâneos. A API de gravação do GitHub não tem operação exclusiva de criação.

A validação privada exige a presença do segredo no runner. Se faltou no primeiro teste, após cadastrar o segredo reexecute o workflow produtor completo para obter uma nova tentativa. Apenas depois de confirmar a criação do artefato atualize source com o ID da execução produtora. Os testes unitários do provisionamento usam mocks e nunca administram segredos no Actions.

## Conversão e conferência do publicador

snapshots.convert recebe uma lista ordenada de páginas com event, data e at. O horário é o da captura de cada página. snapshots.adapt envolve uma fonte de respostas injetada no T60. A demonstração usa eventos e ofertas fictícios no formato bruto. Não há cliente de rede no conversor. O campo booleano da posição 11 registra se a casa consta na lista de preços desatualizados daquela página.

publisher_check.verify recebe o módulo do publicador fornecido separadamente e uma lista de páginas. Confere a conversão, o gzip, o índice e a reconstrução dos arquivos de detalhe em diretório temporário. Não copia a implementação do publicador para esta branch nem envia commits ao inbox.

A verificação local usou uma captura histórica filtrada de 644 ofertas e um ensaio de ida e volta de 129.846 linhas já normalizadas, reconstruídas em 84 páginas. A segunda amostra testa preservação de dados, sem comprovar cobertura de todas as variantes brutas. A instalação local não testa o deploy ou a interface web.

## Entrega privada de homologação

private_sender.py prepara a amostra de teste localmente após aprovação da revisão pelo Actions. Aceita apenas o SHA-256 sintético fixado no teste. Cifra o pacote para lab_receiver.pub usando X25519 efêmero, HKDF-SHA256 e AES-GCM. A revisão, o ID da execução e o destino integram os dados autenticados. Só a chave pública do laboratório fica neste checkout. O agente do destinatário acompanha a execução e transporta o envelope para uma branch privada. Nenhum token do destinatário é fornecido ao produtor. Não remova a restrição da amostra para enviar dados reais.

O agente local verifica a última execução da branch a cada dois minutos. Ele usa o ID da execução como identificador de entrega e recusa substituir uma entrega existente. A prévia é descartável e a publicação oficial permanece fora do fluxo.
