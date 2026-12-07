# BDH — Motor de Inteligência Esportiva e Mercado v1.1 (`ops/intel/`)

Spec do Eduardo de 06/12/2026 (§1–25). Camada **opcional e isolada**: não altera V3, V7.1, seleções, regras, E1, livro de
promovidos, sombras, P2, múltipla, relatórios nem horários. Roda depois da entrega e das sombras, com `continue-on-error`,
commit próprio e arquivos próprios. Protocolo `INTEL-1.0`, limiares congelados em `ops/intel/params.json`.

## INTEL-1.1 (Eduardo 07/12/2026 — P0, P1 e verificação do P2)

O que mudou em relação ao 1.0 (V3, V7.1, seleções, E1, sombras, P2, múltipla e banca intocados):

| Item | Como ficou |
|---|---|
| Cobertura (§2.1) | `triage.py` decide para TODO jogador × métrica: **aprofundar** (perguntas completas, até 6/jogo por escore esportivo), **triagem** (linha compacta, revisão por exceção da IA) ou **sem leitura** (motivo explícito). Pacote traz `cobertura`, `triagem` e `sem_leitura`. A IA pede aprofundamento em `triagem.excecoes`; a edição seguinte aprofunda esses casos. Casos mantidos e já interpretados não voltam. |
| Independência (§2.2) | Triagem e classe esportiva não usam mercado nem V3/V7.1. Sinal do V7.1 e minutos do V3 viram `w="M"` (comparação, fora da classe). Pergunta 14 (V7.1) e 15 (E1) foram para a etapa 2, junto com o mercado; o pacote esportivo não tem nenhum campo de motor (testado). |
| Linhas reais (§2.3) | Escada com todas as linhas vistas nas coletas do dia (marca as que só existiram antes), melhor preço por lado com casa e horário, avaliação da linha pela própria frequência, distância ao nível esportivo e frequência nas células de hoje. Consenso da fonte (`bookOdds`), odd justa da fonte (`fairOdds`) e melhor preço de casa ficam separados. Combinados (PR, PA, RA, PRA) já vinham nos objetos e agora são lidos. |
| Idade (§2.4) | O pacote de mercado relê as coletas até a sua geração e mede `idade_cotacao_min` nesse momento; `horarios` separa edição, congelamento, interpretação, importação e pacote. A página mostra idade na edição e idade quando a página foi gerada. |
| Regimes (§3) | `regime.py`: ponto de mudança do indicador de função (titularidade, minutos, tentativas/min, parcela dos FGA, criação, 3PA/FGA, companheiro ausente), nunca da frequência na linha; antes × depois decomposto em exposição × volume × conversão; vigência hoje. |
| Oportunidades (§4) | Min, FGA, 2PA, 3PA, FTA, tentativas/36, parcela dos FGA em quadra, TS%, 3P%, OREB/DREB e capturas (proxy), assistência por cesta dos companheiros (proxy). |
| Redistribuição (§7) | Por equipe: companheiro relevante fora hoje ou com retorno possível → com × sem para cada jogador (min, FGA, 3PA, FTA, AST, REB, FGA/36). |
| Combinados (§8) | PR, PA, RA, PRA somados no mesmo jogo: curva, matriz, exceções, correlação entre componentes. Sem probabilidade combinada. |
| Contexto qualitativo (§9) | `contexto.py`: arquivo com `"etapa": "contexto"` em `intel/<d>/entrada/`; validação de fonte, horário, status (confirmado/esperado/rumor/hipótese) e confiança; aparece na ficha e no pacote, nunca altera projeções. |
| Origem da divergência (§10) | Perguntas 26–31 na etapa 2 + indicadores automáticos (percentil da linha, fase recente, casas em linhas distintas, amplitude de preço, movimento). |
| Auditoria (§11–12) | Tese estruturada obrigatória na resposta esportiva (lado, nível, mecanismo, direções, condições, contradições, invalidação, evidências, dados ausentes). Auditoria em 8 categorias (`auditoria_ia_teses.csv`), separada da automática; CLV de linha pela última captura pré-jogo; recortes prospectivo × reconstruído, linha esportiva × linha real, jogador-jogo únicos e discriminação das classes (só acompanhamento). |

**Correções da auditoria do PR 56 (07/12):** preço de casa = só a última captura válida (por casa, linha e lado, com a idade de cada
cotação); o melhor do dia fica como histórico e linha retirada não é preço atual; alternativas = união Over/Under (inclusive de um lado só);
sem margem só com os dois lados válidos da mesma casa e linha; cenários de equilíbrio na linha do preço, com devolução. A resposta da IA
copia o `pack_sha256` do pacote (o hash esportivo inclui a triagem; pacotes de mercado da mesma edição têm hashes próprios); respostas
INTEL-1.0 seguem válidas sem hash. Auditoria da IA: roteiro e "risco concretizado" só com evidência estruturada (`tese.riscos_componentes`),
senão "mecanismo não verificável"/erro; última interpretação de cada caso, prospectivo × reconstruído separados; resultado econômico só com
preço de casa (`exec_*`), separado do resultado esportivo. Cobertura automática ≠ cobertura da IA (aceitos, exceções registradas, não interpretados).

Modelo do arquivo de contexto qualitativo: `ops/intel/contexto.py` (`MODELO`).

Pendências (registradas, não implementadas): perfil por zonas e reação durante o jogo (dados de coordenadas e stints só na base de pesquisa
até 05/12; a coleta diária do M5 baixa o mesmo play-by-play mas guarda só agregados de 3PA); tracking (assistências potenciais, chances de
rebote, tipos de jogada) depende do resultado da verificação de fontes no PR.

## Fluxo de uma edição (manhã, T-60, T-30, T-15)

1. **Linha esportiva** (`dossier.py`, `history.py`): todo jogador que jogou pela equipe nos últimos 15 jogos dela ou que foi
   projetado hoje. Sem amostra → "cobertura insuficiente" (continua listado). Só jogos com `game_date < data da rodada`.
2. **Teses** (`thesis.py`): Over e Under avaliados separadamente, cada um com seu nível (A robusto, B condicional,
   C contrário ao contexto atual, D contradição material, E experimental, F inconclusivo) e os sinais separados por tipo.
3. **Congelamento**: grava `sport_frozen_utc` e `sport_hash` antes de abrir o mercado.
4. **Mercado** (`market.py`): só coletas já gravadas no dia (ODDSMANHA, ODDS_RAW, ODDSE1) até o horário da edição e antes do
   início. Linha principal, alternativas por casa, sem margem (mesma casa, mesma linha), movimento desde a primeira captura do BDH
   (não é abertura oficial), casas desatualizadas, cenários condicionais de preço com devolução. Nenhum EV dado como validado.
5. **Classe integrada** (§17): fundamentada / condicional / experimental / alerta / inconclusiva. A casa só "confirma o campo"
   quando oferece o nível esportivo (Over: linha ≤ nível; Under: linha ≥ nível). Não autoriza aposta.
6. **Livro** (`book.py`): `records/intel/<d>/TESES_<MODO>_<stamp>.jsonl.gz`, um registro por jogador × métrica, gravado uma vez.
   `thesis_id` estável, `record_id` por edição, `revisa` + `estado` (nova/mantida/revisada), `kind` prospectivo × reconstruído.
7. **IA em duas etapas** (`pack.py`): `BDH_<d>_<MODO>_INTEL_PACOTE_ESPORTE_<stamp>.json` (perguntas 1–17, nenhum campo de
   mercado, até 6 casos por jogo; no T-60/T-30/T-15 só os casos novos ou revisados). A resposta importada é validada e
   congelada em `records/intel/<d>/IA_ESPORTE_*.json`; só então sai o `..._PACOTE_MERCADO_*.json` (18–25) com a
   interpretação congelada + coletas da casa. Validação: protocolo, etapa, edição, intérprete, chaves, duplicidades,
   perguntas, respostas repetidas/genéricas, fontes, fatos citados, média × mediana, odds e comparações, direção da linha,
   escalação esperada × confirmada, mercado citado na etapa esportiva. Interpretação de outra edição nunca é associada:
   aparece rotulada como "edição anterior, não revalidada". Sem interpretação = "IA pendente" (só automático).
8. **Interface** (`page.py`, `tab.js`, `tab.css`): aba **Inteligência** dentro do ENXUTO da edição, gravada em arquivo novo
   `BDH_<d>_<MODO>_INTEL_<stamp>.html` (o ENXUTO original não muda). Mesa da rodada (A), jogo (B), ficha (C) com curva (D),
   matriz com os jogos de cada célula (E), exceções (F), mercado (G), conclusão/IA (H) e auditoria (I).
9. **Auditoria** (manhã seguinte): última versão pré-jogo × box realizado → mecanismo e tipos de erro;
   `records/intel/<d>/AUDITORIA_*.json` e `records/intel/auditoria_teses.csv`.

## Comandos

```
python ops/intel/run.py pre --players P --teams T --rec-dir <prospective/d/stamp> --day-dir <reports/d> --records <records> --book-dir <records/intel> --mode T60 [--dist v71_dist.csv]
python ops/intel/run.py reconstruir ... --now 2026-12-05T22:57:00+00:00     # rodada histórica (marca 'reconstruído')
python ops/intel/run.py auditar --players P --teams T --book-dir <records/intel> --day 2026-12-05
python ops/intel/run.py importar --book-dir <records/intel> --day-dir <reports/d> --day <d>     # pendentes de intel/<d>/entrada/
python ops/intel/run.py importar --resposta <resposta.json> --book-dir <records/intel> --day-dir <reports/d>
python ops/intel/run.py pagina --intel <INTEL.json.gz> --page <ENXUTO.html> [--audit A.json] [--book-dir records/intel] --out <novo.html>
python -m pytest ops/intel/tests -q
```

## Reaproveitado × construído

| Reaproveitado | Para quê |
|---|---|
| `ops/potential.py` (load, team_games, League, game_potential, window_stats, tier) | base, posses/pace/pontos esperados, previsibilidade por variável |
| `ops/evidence.py` (sustain/structural, defense_table/defense_layers, wilson) | tendência L5 × 10 anteriores, defesa em camadas, IC de Wilson |
| `ops/e1_sombra.py` (load_cache, starters_by_pid) | titularidade histórica (cache ESPN já gravado) |
| `ops/disponibilidade.py` (times_escalacao) | escalação da edição (titular/inativo) |
| `ops/odds_compare.py` (american_to_decimal, name_key) | odds decimais e casamento de nomes |
| `ops/v71_probs.py` (v71_dist.csv do próprio workflow) | probabilidade congelada do V7.1 em qualquer linha (inteira com devolução) |
| `ops/report_game.py` (load_registry) | nomes por ID |
| SELECOES, SOMBRAE1, ESCALACAO, ODDSMANHA/ODDS_RAW/ODDSE1, status_pre_jogo, shadow_projections | referências V3/V7.1/E1, disponibilidade e mercado já gravados |
| ENXUTO (`ops/ui/lean_tpl.html`) | interface; a aba entra numa cópia |

Construído: universo completo, identidade por jogador/métrica, curva por degraus (temporada/L10/L5, IC, magnitude),
matriz de contexto com células → jogos (pré-jogo × realizado), exceções simétricas com fatores observados × hipóteses,
funções semelhantes contra a defesa, reação ao placar final, motor A–F simétrico, protocolo 1–25 com respostas automáticas,
cruzamento de mercado por casa/linha/horário, classe integrada, livro com revisões, auditoria de mecanismo, pacote e
importação da IA, aba na interface, testes.

## Uso diário com Claude ou ChatGPT (sem sessão de programação)

1. Depois da rotina (07h30, T-60, T-30 ou T-15), pegue no Drive (pasta Relatórios) ou na branch `bdh/prospective-records`
   (`reports/<d>/`) o arquivo `BDH_<d>_<MODO>_INTEL_PACOTE_ESPORTE_<stamp>.json`.
2. Envie o arquivo ao Claude ou ao ChatGPT com a frase: "Siga as instruções do campo instructions e responda só com o JSON de
   response_schema." Salve a resposta como `.json`.
3. No GitHub, branch `bdh/prospective-records`, pasta `intel/<d>/entrada/`: Add file → Upload files → envie a resposta.
4. Em Actions → "BDH inteligência · importar IA" → Run workflow (data da rodada). Sem esse clique, a próxima rotina
   (T-60/T-30/T-15) importa sozinha. Erros de validação ficam listados no log e em `intel/<d>/IA_*.json` (campo `rejected`);
   corrija e envie de novo.
5. A importação gera `..._INTEL_PACOTE_MERCADO_...json` (Drive e `reports/<d>/`). Repita os passos 2–4 com ele.
6. A página atualizada sai como `BDH_<d>_<MODO>_INTEL_<stamp>_IA_<ETAPA>_<hora>.html` no Drive e em `reports/<d>/`.

## Limitações efetivas

- Tempo à frente/atrás durante o jogo exige play-by-play, que não está na base diária: a matriz usa placar final (descritivo).
- Titularidade histórica só nas datas com cache do E1 (temporada atual); antes disso aparece como desconhecida.
- Presença de companheiro vem do box (proxy do que boletim/escalação mostram antes do jogo).
- "Funções semelhantes" = produção por minuto parecida na métrica (sem posição/tracking).
- Sem IA automática no Actions: a interpretação é importada pelo pacote (Claude/ChatGPT). Custo zero de API.
- Base de quintetos não entra na rotina diária (branch de pesquisa); serve à auditoria manual.
- Auditoria do mecanismo: componentes (exposição, oportunidade coletiva, participação, eficiência, roteiro) contra o
  habitual, com contrafactual multiplicativo aproximado; influência adversária não é separável num jogo (evidência insuficiente).
- Frequências são históricas, sobrepostas entre janelas e contextos, e não são probabilidades calibradas.
