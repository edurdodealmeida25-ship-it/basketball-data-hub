# BDH — Perguntas do confronto (módulo descritivo)

Código: `ops/matchup.py` (cálculo e dados por jogo) e `ops/matchup_report.py` (página visual da rodada `BDH_<data>_<modo>_CONFRONTO_<stamp>.html`).

Formato padrão dos relatórios (definido por Eduardo em 30/11, a partir da página de referência dele): abas fixas por jogo (time @ time hora) + aba Resumo; badges com as cores dos times; 📰 Notícias que mudam o jogo (desfalques do boletim oficial com o efeito dos cenários condicionais do motor); Destaques = convergências em cartões (nome, leitura, número grande = projeção V3 registrada, mediana V7.1 abaixo); linha cinza de evidências (L10 jogo a jogo, L5 e temporada, minutos com ↑/↓, o que puxou a variação, defesa ▲▲/▲/●/▼/▼▼ com ranking contra a posição, defesas parecidas, projeção com intervalo); caixa ⚠️ de risco; 'Quase entraram' e 'Todos os jogadores' recolhidos. Sem linhas, odds ou unidades de casas.

Convergência: volume do jogador no L5 (minutos ou tentativas, variação ≥ 15% e mínimo absoluto) e defesa adversária contra a posição (top-8 que mais cede com ≥ 106%, ou top-8 que menos cede com ≤ 94%) na mesma direção, sem alta puxada por aproveitamento nem status em dúvida; só métricas relevantes ao jogador.
Roda no workflow `bdh-game-reports.yml` depois dos relatórios (PRELIMINAR e T60; não em T15), com `continue-on-error`:
uma falha aqui nunca bloqueia o relatório T-60. **Não altera projeções V3/V7.1, registros nem o pré-registro.**

## O que responde

| Pergunta | Como é medido |
|---|---|
| Como o time cede para cada **função**? | Adversários agrupados por função estatística (proxy, não posição): Criador primário (ast/36 ≥ 7), Pivô/reboteiro (reb/36 ≥ 10 ou tocos/36 ≥ 1,8), Pontuador de volume (FGA/36 ≥ 15 ou pts/36 ≥ 20), Arremessador (3PA/36 ≥ 7), Coadjuvante. Razão = produção real contra a defesa ÷ (taxa por minuto do próprio jogador na temporada, sem aquele jogo × minutos jogados). |
| Como cede para cada **posição**? | Mesma razão, por posição **listada pela ESPN (G/F/C)**, casada por nome único entre os jogadores que atuaram pelo time. Nome ambíguo → sem posição. PG/SG/SF/PF não existem em fonte gratuita confiável acessível. A posição atual é aplicada aos jogos passados. |
| Como é o **pace**? | Posses por jogo (média das duas equipes; FGA − OREB + TOV + 0,44·FTA): temporada, L10, ranking, ritmo esperado do jogo (aditivo sobre a média da liga). Alerta quando pontos cedidos por jogo e por posse divergem 8+ posições (ritmo ≠ defesa). |
| Como o **jogador** está rendendo? | Temporada × L5 × L10; variação de pontos decomposta em minutos × volume (FGA + 0,44·FTA por minuto) × aproveitamento (decomposição log-média, soma exata). Alta puxada por aproveitamento é marcada como "tende a regredir". |
| Como rende contra **defesas parecidas**? | Por métrica, os até 8 jogos do jogador (temporada atual e anterior, 10+ min) cujo adversário tinha — **com dados só anteriores àquele jogo** — o perfil mais próximo do adversário de hoje (distância z média ≤ 1,0). Pontos: DRtg, TS% cedido, FGA cedidos/100. Rebotes: rebotes cedidos/jogo, arremessos errados/jogo, % dos rebotes do jogo. Assistências: ast cedidas/100, % de cestas assistidas, TS% cedido. 3: 3PA e 3PM cedidas/100, 3P% cedido. Mostra datas, adversário, minutos, valor, esperado, média, mediana e desvio. |
| **Varia com a defesa ou sobrepõe?** | Razão real/esperado contra o terço de defesas mais fortes e mais fracas naquela métrica (perfil pré-jogo), comparada ao jogador típico da liga. |

## Validação (base 2025-26 + 2026-27 até 29/11/2026)

Feita antes de exibir, para saber o que é sinal e o que é ruído:

- **Defesa no geral** (razão de todos os adversários): correlação entre metades da temporada 2025-26 = pontos 0,84 · rebotes 0,84 · assistências 0,76 · 3 0,61. Traço estável.
- **Parte própria da posição** (razão da posição ÷ razão geral da defesa): pontos 0,45 · 3 0,37 · assistências 0,28 · rebotes 0,14. Sinal moderado.
- **Parte própria da função**: 0,05–0,19. Sinal fraco — exibido com o rótulo "sinal fraco".
- **Sensibilidade individual** (diferença fraca − forte do jogador, metade A × B): pontos −0,05 · rebotes −0,04 · 3 −0,05 · assistências 0,18. **Não é traço estável**: por padrão a leitura é "dentro do padrão da liga" (todo jogador rende ~98% do normal em pontos contra defesas fortes e ~106% contra fracas); só casos extremos recebem outro rótulo: 'varia' exige o intervalo de 80% acima da diferença do jogador típico; 'sobrepõe' exige render 100%+ contra defesas fortes e intervalo inteiro abaixo de zero.
- **Defesas parecidas → jogo seguinte**: correlação entre a razão nos jogos parecidos e real/esperado no jogo (1.200 jogador-jogos amostrados de 2026-27, tudo pré-jogo): pontos −0,01 · rebotes 0,05 · assistências −0,03 · 3 0,06. **Sem poder preditivo** — exibido como "retrato", coerente com o teste do V7.1.

Conclusão: nenhuma destas leituras justifica ajuste automático nas projeções. A mais útil para contexto é a concessão geral e por posição.

## Limitações

- Funções são proxies estatísticos. Posições são G/F/C listadas hoje, aplicadas ao passado.
- Sem dados de rastreamento (quem marcou quem); concessão é do time inteiro em quadra.
- Amostras: concessão só aparece em frases com 12+ atuações (função) ou 20+ (posição); defesas parecidas exigem 4+ jogos; sensibilidade, 5+ jogos em cada terço.
- Perfil defensivo usa a temporada até a véspera; com menos de 8 jogos, a temporada anterior completa.

## 🔎 Linha a buscar (pedido do Eduardo em 30/11)

Só nos destaques (convergências), no lado da leitura (alta → Over, baixa → Under). As chances vêm do **método congelado do V7.1** (ver "Revisão do T-60 de 30/11", item 6): empírica por faixa nos pontos e binomial negativa nos rebotes, assistências e cestas de 3. A página mostra até 3 linhas x,5 com chance entre 55% e 85%, cada uma com a **odd mínima = 1 ÷ chance** e o acerto no L10. Isso é **saída** do modelo: nenhuma linha ou odd de casa entra no motor (documento mestre, princípio 14). A calibração dessas chances ainda não foi auditada (a cobertura dos intervalos do V7.1 está na validação prospectiva pré-registrada).

## Odd mínima ≥ 1.40 e combinados (pedido do Eduardo em 30/11)

- Linhas cuja odd teórica de equilíbrio (1 ÷ probabilidade) fica abaixo de 1.50 são descartadas (`MIN_ODD`; era 1.40 até 30/11 18h27, pedido do Eduardo).
- Aba **Combinados**: múltiplas de jogos diferentes (melhor perna de cada jogo; chance = produto, tratando jogos como independentes; odd mínima = 1 ÷ produto) e combinados do mesmo jogo (jogadores diferentes, uma perna por jogador). No mesmo jogo, a chance conjunta fica **não estimada**: as pernas são correlacionadas e o registro não guarda simulações conjuntas do V7.1. O produto simples aparece só como referência.
- **Registro prospectivo** (só acrescenta, separado de `prospective/` e do pré-registro V7.1): cada execução grava `reports/<data>/BDH_<data>_<modo>_SELECOES_<stamp>.csv` (`record_type=PROSPECTIVE_SELECTION`, uma linha por perna) e `..._COMBINADOS_<stamp>.csv` (`PROSPECTIVE_COMBO`, pernas em JSON), com SHA do motor, run_id da projeção e horário de geração. Na auditoria vale o último registro gerado antes do início do primeiro jogo da combinada; registros posteriores ao início não contam.

## Revisão de 30/11 (Eduardo): coletivo antes do individual

Módulo novo `ops/matchup_detail.py`; `ops/matchup_report.py` monta cada jogo na ordem **A–I**:
A informações gerais (campanha, mando, pace, ORtg/DRtg/Net, descanso) · B disponibilidade (todos os jogadores do boletim com status, minutos habituais, função, horário de publicação; impacto com × sem) · C produção × concessão coletiva (13 métricas + pace/ratings; temporada, L5, L10, ranking, mando, por jogo e por 100 posses, leitura do ambiente) · D características do confronto (8 perguntas da história provável, adversários do L10 com referências pré-jogo, concessão absoluta × por 100 × relativa) · E análise individual (classe, direção, sustentação, riscos; fichas com volume/eficiência em temporada, L5, L10 e 10 jogos antes do L5; L10 do time com contexto) · F histórico comparável (mesmo adversário, adversários semelhantes jogo a jogo, frequências com numerador/denominador) · G projeções (todas as métricas de todos os jogadores, ordenáveis; divergências V3 × V7.1) · H síntese · I rastreabilidade (registro, SHA, base, boletim, hashes).

**Classificação** (descritiva, não é probabilidade). Sinais independentes: individual (mudança L5 × temporada ≥ 10% puxada por minutos/volume; ≥ 15% = forte), defesa (razão real ÷ esperado contra a posição G/F/C — ou função — e ranking: top-8 ≥ 106% forte, top-12 ≥ 104% moderado; simétrico para baixo), modelo (média V7.1 vs temporada ≥ 5%) e ambiente coletivo (produção do time e concessão do adversário por 100 posses no top/bottom-10).
- Convergência forte: individual forte + defesa forte por posição + modelo, na mesma direção, nada contra.
- Convergência moderada: individual (não só eficiência) + defesa ou ambiente na mesma direção, nada contra.
- Sinal individual isolado / Sinal defensivo isolado / Sinais em conflito (individual contra defesa ou ambiente) / Cenário condicionado à disponibilidade (status em dúvida ou cenário do motor com ≥ 3 min de diferença) / Dados insuficientes (< 8 jogos ou L5 incompleto) / Estabilidade.
- Riscos contextuais ficam à parte e não mudam direção, classe nem projeção: disponibilidade, rotação, desgaste (com histórico individual em back-to-back quando há ≥ 4 jogos), placar desequilibrado, eficiência excepcional, amostra pequena, mudança de função.
- Resumo: todas as convergências fortes e depois todas as moderadas (≥ 20 min/jogo), por minutos; contagem de todas as classes; sem cota por jogo. Classificação completa gravada em `BDH_<data>_<modo>_CLASSES_<stamp>.csv`; no T-60, o resumo lista o que mudou desde o preliminar.

**Probabilidade experimental do modelo e odd teórica de equilíbrio** substituem "chance" e "odd mínima" (colunas `chance`/`odd_min` dos CSVs mantidas por compatibilidade). Sem instrução de aposta. **Combinados** saíram do relatório operacional; o código está em `ops/matchup_combos.py` para estudo futuro.

**Indisponível nas fontes acessíveis (não inventado):** posição oficial PG/SG/SF/PF/C, titularidade, escalações, tracking (oportunidades de rebote, assistências potenciais), desfalques históricos de cada jogo, lesão durante o jogo, restrição de minutos, deslocamento entre cidades.

## Revisão do T-60 de 30/11 (Eduardo) — itens 1 a 13

Motores V3 e V7.1 intocados; pré-registro intocado; nenhuma versão matemática nova.

- **Probabilidade (item 6).** `ops/v71_probs.py` refaz, com o código congelado do motor (`challengers/*`, `scripts/project_v7.py` no SHA do registro) e os mesmos dados, a distribuição preditiva de cada jogador-alvo: **pontos = distribuição empírica do resíduo por faixa de projeção** (`md.Uncertainty`); **rebotes, assistências e cestas de 3 = binomial negativa** com média do V7.1 e dispersão por faixa (`md.CountNB`). Antes de exportar, confere média e mediana contra `shadow_projections.csv` (tolerância 1e-6); jogador que não bate fica **sem probabilidade** (nunca outro método no lugar). Conferência na execução de 30/11: 652 linhas, 0 divergências. O passo do workflow é só leitura e `continue-on-error`; sem o arquivo, a página não mostra linhas. Cada seleção grava `prob_method`. A calibração de um método não valida o outro.
- **Sem dupla contagem (item 1).** Medido na base: concessão por posição × concessão geral do adversário r = 0,69–0,89; concessão coletiva por 100 × geral r = 0,85–0,92. Por isso, concessão por posição e ambiente coletivo contam como **uma** dimensão (adversário); o ambiente coletivo é contexto, não voto. A média do V7.1 é **checagem de coerência**: não soma pontos; "incoerente" impede "forte".
- **Pontuação contínua (itens 2 e 9).** Individual: `sinal × min(|var|/15%, 1,5) × min(|Δ|/mínimo absoluto, 1) × persistência (L10 × temporada: 1 / 0,6 / 0,3) × (1 − parcela de eficiência)`; mínimos absolutos pts 2, reb 1, ast 1, 3PM 0,5. Adversário: `clip((razão − 1)/8%, ±1,5) × ranking (top/bottom-10 = 1, senão 0,5) × amostra (≥ 40 jogos 1; ≥ 20 0,8; senão 0,6) × confiabilidade (função = 0,5)`. Combinado = menor dos dois quando têm o mesmo sinal; forte ≥ 1,0 (e não incoerente), moderada ≥ 0,5; conflito quando os dois passam de 0,5 em sentidos opostos. 14% e 16% dão notas vizinhas (fim do degrau). Cada destaque tem a tabela "Sinais por dimensão" (magnitude, origem, intensidade da concessão, convergência coletiva, coerência, amostra, disponibilidade, risco).
- **Desfalques (itens 3 e 10).** Para cada fora/dúvida relevante: quem absorve minutos, FGA, AST e REB (com → sem; separado o efeito em jogos **isolados**), composição defensiva, amostra. Se em menos de 3 jogos o desfalque foi o único relevante (outro de ≥ 20 min também fora), o veredito é **impacto misturado**; sem redistribuição automática e sem causalidade.
- **Comparação T-60 × preliminar (item 4).** Só jogos presentes nas duas versões, por `game_id` e `player_id`, em grupos: mudança real de disponibilidade, de projeção, de classificação, jogo fora do escopo (já iniciado) e jogo ainda não processado (fora deste lote; não é ausência nem falha).
- **Janelas (item 5).** Temporada (atuações), últimos 10 jogos do time, últimas 10 e últimas 5 atuações, participação (jogou X dos últimos N do time) e frequências condicionadas à participação; zero ≠ ausência ≠ dado indisponível.
- **Ritmo (item 7).** Sem supor que o time mais extremo dita o ritmo: histórico de cada time contra adversários lentos e rápidos; o pace esperado é estimativa descritiva.
- **Coletivo (itens 8 e 11).** Quatro situações: convergência positiva 🟢, convergência negativa 🔴, resistência defensiva 🟠, possível compensação/conflito 🟡. Cada sinal coletivo é ligado aos jogadores que o carregam, ou diz que não há conclusão individual robusta.
- **Controle de entrega (item 12).** Tabela por jogo: horário oficial, T-60 previsto, geração, publicação, notificação (quando registrada), boletim usado, última revisão e situação. Jogo futuro fora do lote não é ausência nem falha.

## Vista de decisão (pedido do Eduardo, 30/11 20h26)

A página abre com o essencial para decidir; a análise A–I e a matemática ficam em "Ver detalhes".
- **Resumo:** só os jogadores selecionados da rodada (⭐ fortes primeiro, depois por probabilidade).
- **Topo de cada jogo** (`ops/matchup_decision.py`): campanha, últimos 3 confrontos diretos (todas as temporadas da base, marcando os desta temporada), posição na conferência (por % de vitórias), últimos 5 (V/D) e sequência; odds do jogo (vencedor, handicap e total, consenso SportsGameOdds); desfalques e dúvidas de ≥ 15 min/jogo com o que sai por jogo; 2–3 frases (saldo, ritmo esperado, back-to-back, principal ponto do confronto).
- **Cartão por jogador selecionado** (convergência com linha de odd teórica ≥ 1,50): linha, odd teórica com probabilidade experimental, odd da casa (melhor casa na mesma linha, ou linha/odd de consenso), projeção V3 e mediana V7.1, últimas 10 atuações com adversário e minutos (e o motivo visível no box score quando jogou bem menos: 5–6 faltas, placar elástico ≥ 20 ou "não identificado") e as 3 últimas contra o adversário de hoje (verde = bateu a linha), 2–3 frases de porquê (forma, defesa contra a posição com ranking, linha × projeção) e o principal risco.
- **Odds de casas** são só informação e nunca entram no motor. A página sai com marcadores `<!--BDH:GODDS …-->` / `<!--BDH:BOOK …-->`; no T-60, depois da coleta, o passo `matchup_decision.py --fill-odds` preenche a página **desta execução** com o último `*_ODDS_RAW_*.json` do dia (nunca altera relatório antigo). Páginas geradas depois de uma coleta já saem preenchidas com o horário da cotação.

## Posição de jogo (pedido do Eduardo, 30/11 20h36)

A ESPN só traz G/F/C de elenco e errava o papel de alguns grandes (Diabaté listado F, joga de pivô; Naz Reid listado C, joga de ala-pivô aberto ao lado dele). `matchup.play_positions` ajusta só F ↔ C pelo perfil da temporada (por 36 min): **F → C** com menos de 2,5 tentativas de 3 e ≥ 10,5 rebotes; **C → F** com ≥ 5 tentativas de 3 e < 11 rebotes, e só se o time tem um pivô interior de ≥ 20 min/jogo. G não muda. Em 30/11: 9 ajustes (ex.: Diabaté, Sabonis, Giannis → C; Naz Reid, Jay Huff → F). A concessão histórica usa a posição da temporada; o jogador de hoje usa a posição do jogo, que considera o boletim (se o pivô interior do time está fora, o ala-pivô aberto volta a ser C naquele jogo). Recalculado em toda execução, para todos os jogadores; a página mostra "de jogo; ESPN X" quando houve ajuste.

## Referências externas (pedido do Eduardo, 30/11 20h48)

Dicas de terceiros (ex.: M.C. Analytics no X) são gravadas **antes do primeiro jogo** em `external_picks/<data>_<FONTE>.csv` (game-reports) ou `external_picks/` em bdh/prospective-records, com os prints em `external_picks/screenshots/<data>/`. **Nunca entram no modelo.** No PRELIMINAR do dia seguinte, `ops/external_audit.py` confere a véspera:
- as dicas não trazem linha: "observar" acerta se o jogador ficou na própria média da temporada (antes do jogo) ou acima; "evitar" acerta se ficou abaixo; métrica vazia = pontos; "props de rebote do time X" = todos do elenco atual com ≥ 20 min/jogo; quem não jogou sai da conta;
- nossas seleções: melhor linha do último registro gerado antes do início; acerta se bateu a linha;
- saída em `reports/<véspera>/BDH_<véspera>_EXTERNAL_AUDIT_<FONTE>.csv/.html`. As duas medidas não são equivalentes; o que conta é o acumulado de várias rodadas.
- **Aba "🔎 Buscar jogador"** (pedido do Eduardo, 30/11 21h19): todos os jogadores com projeção na rodada (também os fora/em dúvida, marcados), com projeção V3, mediana e intervalo provável (8 em 10 jogos, quantis 10–90) do V7.1 e as linhas ao redor da mediana (pontos ± 4,5; demais ± 2,5) com probabilidade experimental do método congelado e odd teórica para Mais e Menos. Não é seleção.
