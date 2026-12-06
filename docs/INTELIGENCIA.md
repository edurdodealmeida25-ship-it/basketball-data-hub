# BDH — Motor de Inteligência Esportiva e Mercado v1.0 (`ops/intel/`)

Spec do Eduardo de 06/12/2026 (§1–25). Camada **opcional e isolada**: não altera V3, V7.1, seleções, regras, E1, livro de
promovidos, sombras, P2, múltipla, relatórios nem horários. Roda depois da entrega e das sombras, com `continue-on-error`,
commit próprio e arquivos próprios. Protocolo `INTEL-1.0`, limiares congelados em `ops/intel/params.json`.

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
7. **Pacote para a IA** (`pack.py`): `BDH_<d>_<MODO>_INTEL_PACOTE_<stamp>.json` com números, protocolo das 25 perguntas,
   instruções e esquema de resposta. `priority` = casos mais informativos por jogo.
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
python ops/intel/run.py importar --pack <PACOTE.json> --resposta <resposta.json> --out <reports/d>
python ops/intel/run.py pagina --intel <INTEL.json.gz> --page <ENXUTO.html> [--audit A.json] [--ia IA.json] --out <novo.html>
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

## Limitações efetivas

- Tempo à frente/atrás durante o jogo exige play-by-play, que não está na base diária: a matriz usa placar final (descritivo).
- Titularidade histórica só nas datas com cache do E1 (temporada atual); antes disso aparece como desconhecida.
- Presença de companheiro vem do box (proxy do que boletim/escalação mostram antes do jogo).
- "Funções semelhantes" = produção por minuto parecida na métrica (sem posição/tracking).
- Sem IA automática no Actions: a interpretação é importada pelo pacote (Claude/ChatGPT). Custo zero de API.
- Base de quintetos não entra na rotina diária (branch de pesquisa); serve à auditoria manual.
- Frequências são históricas, sobrepostas entre janelas e contextos, e não são probabilidades calibradas.
