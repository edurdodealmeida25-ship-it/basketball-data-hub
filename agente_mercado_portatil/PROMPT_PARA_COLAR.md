# Prompt para colar no chat do projeto (troque NBA por NFL no outro projeto)

Copie o texto abaixo e cole numa mensagem do projeto, com o zip `agente_mercado_portatil.zip` anexado.

---

Anexei o `agente_mercado_portatil.zip`. É o agente de mercado e de banca do meu projeto de futebol (FDH), numa versão genérica para outros esportes. Quero integrá-lo à rotina de **NBA** deste projeto, como camada **experimental**: ele não muda o modelo nem as projeções. Leia primeiro o `GUIA.md` do zip. Depois:

1. **Instalar.** Descompacte a pasta `agente_mercado_portatil/` na raiz do repositório e rode `cd agente_mercado_portatil && python -m unittest discover -s testes -v`. Os 11 testes têm que passar.
2. **Fonte de odds.** Use a API de odds que este projeto já tem. Se for The Odds API ou OddsPapi, use o adaptador pronto (`fontes/the_odds_api.py` ou `fontes/oddspapi.py`) e confira o nome da variável da chave (`THE_ODDS_API_KEY` / `ODDSPAPI_KEY`) ou a conexão do projeto. Se for outra API, escreva um adaptador a partir de `fontes/modelo_fonte.py` e registre em `fontes/__init__.py`. Pinnacle e Betfair Exchange precisam estar entre as casas pedidas, porque são a referência da odd justa. Se a nossa API usa outros nomes para essas casas, ajuste `afiadas` em `config/esportes.json`. Faça UMA captura real e me diga quantos créditos ou consultas ela gastou.
3. **Exportar as apostas.** Escreva um exportador que transforme as apostas sugeridas da nossa rotina no formato de apostas do `GUIA.md` (id estável, mandante, visitante, inicio_utc, mercado, selecao, linha, odd, casa, registrado_em_utc, chance_modelo; props com `prop:<tipo>` e `jogador`). Se o nosso modelo não tiver chance para alguma aposta, deixe `chance_modelo` vazio: a banca corta essa aposta e mostra o motivo.
4. **Ligar na rotina:**
   - Véspera, junto da página do dia: `capturar` (abertura), `leitura --html` e `banca --html`. Coloque os dois blocos na página do dia, depois das apostas sugeridas, sem mudar o resto do layout.
   - Fechamento: tarefa agendada perto dos jogos (horários de Brasília no `GUIA.md`) com `capturar --apostas <apostas do dia> --janela-min 90`, que não gasta crédito quando não há jogo na janela.
   - Auditoria da manhã seguinte: `clv --data <ontem> --registrar` e `avaliar` (com os resultados de ontem). Inclua CLV médio, % de CLV positivo, CLV em pontos e ROI com × sem filtro na auditoria que já mandamos.
   - Guarde `dados/mercado/` num lugar que não se perca entre as sessões (pasta de arquivos do projeto ou repositório).
5. **Orçamento.** Calcule o consumo mensal de créditos com esses horários e me avise se passar do plano. Nesse caso, proponha menos capturas antes de cortar qualquer coisa.
6. **Entrega.** Abra um PR com tudo isso, rode uma prévia com os jogos de hoje e me mande a página com os blocos "Leitura do mercado" e "Banca e seleção".

Os limiares de `config/banca.json` são provisórios. Não os mude agora: depois de cerca de 1 semana de CLV medido, a gente revê com base na auditoria.
