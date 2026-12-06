# Adendo — revisão 1 da base de quintetos (06/12/2026)

Autorização: Eduardo, 06/12/2026 16:35Z (opção A com ressalvas). O `PREREGISTRO.md` e os resultados originais NÃO são
sobrescritos: a 1ª rodada fica em `out/original_1a_rodada/`, a reexecução dos critérios originais em `out/original/`
e a revisão em `out/revisado/`. Limiares de todos os portões: os mesmos de `params.json`, sem flexibilização.

## Ajuste 1 — pontos pelo valor dos eventos
- Pontos = soma de `scoreValue` dos eventos com `scoringPlay` (cestas e lances livres), atribuídos ao time do autor.
- O mesmo método para todos os jogos e as quatro temporadas. Não se escolhe o método jogo a jogo.
- Os dois métodos são reportados nas quatro temporadas: placar corrido (`pts`) e valor do evento (`ptsv`).
- Reconciliação: por jogador (G6b pts × box NBA), por time-jogo e jogo (G3), por período (G7, parcial ESPN).

## Ajuste 2 — regra oficial da NBA para heaves (a partir de 2025-26)
- Regra (NBA, 2025-26): arremesso de ≥ 36 pés nos 3 s finais do 1º ao 3º período, com a jogada iniciada na quadra de
  defesa. Se errado, conta como tentativa do TIME, não do jogador.
- Implementação: ERRO + período ≤ 3 + relógio ≤ 3,0 s + distância pela coordenada ≥ 36 pés → `heave_regra`.
  "Jogada iniciada na quadra de defesa" não é observável no play-by-play: o critério não é aplicado (proxy, declarado).
- Não se exclui todo arremesso de longa distância: o tipo "Heave" da ESPN no 4º período ou na prorrogação continua
  individual, e antes de 2025-26 nada muda.
- Os eventos brutos continuam na base. Contagem coletiva (stints, posses) mantém `fga` com todos os arremessos.
  A contagem individual oficial é `fga − heave_regra` e `fg3a − heave_regra`.

## 2026-27
- Sem aprovação integral enquanto G5 falhar. Lista de jogos e períodos problemáticos (`out/revisado/problemas_*.csv`),
  viés das exclusões (prorrogação, margem, mando, mês, time) e uso restrito proposto: só times-jogo integralmente
  reconciliados, com as exclusões registradas.

## Denominadores
Cada portão traz `n`, falhas e excluídos. Métricas condicionadas à reconstrução válida aparecem ao lado das
incondicionais (ex.: G2 em todos os times-jogo; G5 condicionado aos times-jogo válidos).

## Bruto
O JSON bruto (artefato do Actions 15989244026, expira em 06/03/2027) é copiado para `research/quintetos/raw/`
(com SHA256SUMS) e para a pasta do projeto.
