# BDH no Claude Code

Regras do projeto: `README.md` (e `docs/README.md` / `docs/MOTOR_BDH.md` quando existirem no branch).

## Fluxo de mudança: quem constrói nunca avalia o próprio trabalho
1. `planner` lê o código e escreve o plano (passos, arquivos que mudam, riscos). Não edita.
2. `builder` faz um passo por vez: teste que falha primeiro, depois o código, testes e um commit por passo.
3. `reviewer` confere o commit, lê o diff, faz teste de mutação numa cópia e aponta bugs, testes faltando e segredos expostos antes de cada PR. Não edita.
Agentes em `.claude/agents/`.

## Testes
- `python -m unittest -q test_nba_batch`
- `python -m unittest discover -s nba_audit`
- Se o branch tiver outras pastas com `test_*.py` (ex.: `ops/tests`, `ops/intel/tests`), rode-as também com
  `python -m unittest discover -s <pasta>`.
