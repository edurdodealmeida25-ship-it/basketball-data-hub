# Motor BDH — documento de referência

Diretriz do Eduardo, 09/12/2026 (definitiva): o BDH tem **um único motor oficial, o Motor BDH**. Não existem motores
paralelos, prognósticos concorrentes nem versões alternativas em operação. Análises, oportunidades, relatórios,
auditorias e resultados se ligam ao Motor BDH. Este documento é a porta de entrada; os demais arquivos de `docs/`
são documentação técnica e histórica (ver `docs/README.md`).

## 1. O que é o Motor BDH

O motor reúne, sem alterar nenhuma regra aprovada, as peças validadas que antes tinham nomes próprios:

| Componente do Motor BDH | Nome técnico/histórico | Onde está | Situação |
|---|---|---|---|
| Projeção (média e minutos) | V3 | `scripts/run_daily.sh`, motor congelado em `ENGINE_SHA c75efdd` | congelado |
| Chance e linha a buscar | V7.1 (distribuições) | idem + `ops/report_game.py` | congelado |
| Seleções (cartão) | critério de convergência (gera o cartão) | `ops/report_game.py`, `ops/v71_probs.py` | congelado; chances rotuladas **não validadas** durante a P2 |
| Inteligência esportiva e de mercado | INTEL-1.0 / 1.1 / 1.2 | `ops/intel/` (protocolo, pacotes, teses, auditoria) | em uso |
| Contexto, disponibilidade, mercado e banca | agentes de 04/12 | `ops/disponibilidade.py`, `ops/mercado_agente.py` | em uso (só marcam; não mudam o motor) |
| Relatório da edição | INTERFACE / ENXUTO / INTEL | `ops/ui/` | substituídos na entrega pelo relatório MOTOR |

Os nomes V3, V7.1, E1, INTEL-1.x e M1–M6 aparecem **somente** em registros históricos, documentação técnica, testes e
nomes de arquivos internos. Na interface e nas conversas o nome é "Motor BDH".

Princípios: a unificação não elimina nada validado, não muda regras aprovadas e não incorpora o que foi reprovado.
Uma melhoria só entra no motor depois de testada isoladamente, pré-registrada, auditada e comprovadamente superior.
Experimentos não ficam como alternativas operacionais permanentes.

## 2. Relatório único por edição

Cada edição (PRELIMINAR, T60, T30, T15) grava `reports/<d>/BDH_<d>_<MODO>_MOTOR_<stamp>.html` (`ops/ui/motor.py`),
construído a partir da página INTEL da **mesma execução** (ou do ENXUTO, quando não há INTEL). Não recalcula nada:
os dados da edição ficam idênticos (teste `ops/tests/test_motor_report.py`).

Dez seções por jogo, nesta ordem: 1 contexto · 2 identidade · 3 interação · 4 roteiro · 5 minutos e oportunidades ·
6 projeções e probabilidades · 7 mercado · 8 oportunidades · 9 fundamentação · 10 riscos.

Regras de exibição:
- Ausência de dado aparece como "sem dado", nunca como zero.
- Sem a análise da edição, a página mostra um aviso (não finge análise).
- Jogo já iniciado mantém a última análise **prospectiva anterior ao início** (pacote `kind = prospectivo`, gerado antes
  do `start_utc`), com a nota de origem (edição e horário de Brasília).
- Conferência renderizada: `node ops/ui/motor_check.cjs <html...>` (10 seções em ordem, seleções e chances iguais,
  aviso "não validada", nenhum nome antigo, nenhum `undefined/NaN`, título "Motor BDH").

Entrega: publicar o arquivo MOTOR mais recente no artefato da rodada e anexá-lo na conversa. O Drive recebe só
MOTOR + AUDITORIA. O painel de promovidos (PAINELE1) saiu da entrega.

## 3. Rotinas

| Rotina | Quando (Brasília) | O que faz |
|---|---|---|
| Manhã | 07h30 | PRELIMINAR + auditoria de **todas** as rodadas pendentes + referências externas + base de zonas |
| Manhã sem jogos | 07h30 | o agendador dispara uma PRELIMINAR só de auditoria quando há pendência (seleções, sombras ou teses) |
| T-60 | 1 h antes de cada faixa de início | edição completa (P0) |
| T-30 | 30 min antes | atualização complementar (boletim) |
| T-15 | 15 min antes | checagem final |

Agendador: `bdh-scheduler.yml` (main) roda `ops/scheduler.py` de `bdh/game-reports` a cada 5 min e dispara
`bdh-game-reports.yml`. Data da rodada = data de Nova York.

**Auditoria independente de jogos** (`ops/pendentes.py`):
- A pendência sai dos artefatos de cada camada: seleções sem página `BDH_*_AUDITORIA_<d>_*.html`; sombras sem linhas em
  `ops/sombra_avaliacao.csv`; teses (`intel/<d>/TESES_*`) sem `intel/<d>/AUDITORIA_*.json`. Janela: 10 dias.
- O agendador usa a **união** das três camadas.
- Marcador `ops/<d>/auditoria_manha.csv`: uma linha `iniciada` por tentativa e, ao fim, `concluida` (nada pendente) ou
  `incompleta` (com o que faltou). Falha parcial continua pendente e é refeita; máximo de 3 tentativas por dia.
- Cada conferência é idempotente (uma vez por rodada).

Recuperação manual: disparar `bdh-game-reports.yml` (ref `bdh/game-reports`, modo PRELIMINAR). Em dia sem jogos ela só audita.

Desativados (09/12, com `if: false` no workflow): sombra M5, sombra M6 e painel de promovidos. As sombras C, D e M4
continuam nos arquivos congelados dos demais experimentos (o código pré-registrado não foi modificado para separá-las).

## 4. Experimentos autorizados (classificação aprovada em 09/12 20:04Z)

| Experimento | Situação | Prazo |
|---|---|---|
| Sombras A e B | experimental temporário | 20/12 |
| M1 + M2 (juntas) | experimental temporário | 20/12 |
| E1 + promovidos (experimento único) | experimental temporário | 31/12 |
| P2 (calibração da convergência) | hipótese prioritária, pré-registrada | leitura em 20/12 |
| M3 | indicador de calibração da auditoria | permanente |
| C, D (como sinal), M4, M5, M6 | arquivados | — |

No prazo, cada experimento é incorporado ao motor (se comprovadamente superior) ou arquivado. Nada fica como
alternativa operacional.

## 5. P2 — critério de convergência

Pré-registro: branch `claude/p2-convergencia-1796848194`, `research/p2_calibracao/PREREGISTRO_P2_CONVERGENCIA.md`,
`p2_convergencia.py` e `p2_convergencia_params.json`. Rodadas de 10/12 a 19/12, leitura em 20/12. Mínimo de 40 linhas
com convergência e 7 rodadas; abaixo disso o resultado é **inconclusivo**. Até lá a regra de convergência não é
invertida, removida nem alterada, e nenhum critério é ajustado depois de ver o prospectivo.
Execução: `python research/p2_calibracao/p2_convergencia.py --records <checkout de bdh/prospective-records>`.

## 6. Integridade

- Motor congelado: `ENGINE_SHA c75efdd`; parâmetros congelados não mudam sem aprovação do Eduardo.
- Prova de inalteração: `bash research/intel12_demo/prova_inalterado.sh` (lista qualquer arquivo do motor, da seleção
  ou dos parâmetros que difira da base; nenhum arquivo é excluído da prova).
- Testes: `python -m pytest -q ops/tests ops/intel/tests` (o repositório não tem CI em PR; rodar antes de cada merge).
- Registros só por acréscimo em `bdh/prospective-records`; correção vai em adendo (`ops/<d>/incidente_*/`).

## 7. Governança e fontes

Claude investiga, documenta e propõe; o ChatGPT audita de forma independente; o Eduardo decide. Merge só com a
autorização dele. Fontes só gratuitas: a investigação de tracking está encerrada e nada é contratado até haver
resultado financeiro positivo, consistente e auditado.

## 8. Histórico da consolidação (09/12/2026)

- PR 57 (inteligência 1.2: correções reproduzidas, zonas, Radar) mesclado após a auditoria do ChatGPT.
- PR 58 (relatório único MOTOR, 10 seções, nomenclatura única) mesclado.
- PR 59 (rotinas: auditoria independente de jogos, entrega MOTOR, desativação de M5/M6/promovidos) mesclado; a
  auditoria completa de 08/12 foi recuperada na execução de 09/12 21:58Z (marcador `concluida`).
