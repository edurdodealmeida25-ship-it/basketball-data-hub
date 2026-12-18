# BDH no Claude Code

Regras do projeto: `README.md` (e `docs/README.md` / `docs/MOTOR_BDH.md` quando existirem no branch).

## Fluxo de mudança: quem constrói nunca avalia o próprio trabalho
1. `planner` lê o código e escreve o plano (passos, arquivos que mudam, riscos). Não edita.
2. `builder` faz um passo por vez: teste que falha primeiro, depois o código, testes e um commit por passo.
3. `reviewer`, sempre um subagente novo, confere o commit, lê o diff, faz teste de mutação numa cópia e aponta bugs, testes faltando e segredos expostos antes de cada PR. Não edita.
Agentes em `.claude/agents/`.

## Modelos
- `Explore` (buscas que só leem: mapear o repo, achar onde algo é usado, listar o que o diff mudou): `haiku`.
  Substitui o Explore padrão neste repositório.
- `planner` e `builder`: o mesmo modelo da conversa (`inherit`).
- `reviewer`: `opus` com esforço alto, porque é a última barreira antes do PR.

## Testes
Os comandos ficam em `.claude/testes.txt` (um por linha; cada branch lista os seus). No main:
- `python -m unittest -q test_nba_batch`
- `python -m unittest discover -q -s nba_audit`

Ao encerrar, o hook `.claude/hooks/testes_ao_parar.py` roda esses comandos; se algum falhar, o Claude segue
corrigindo (até 3 rodadas, depois para e explica). `.claude/settings.json` bloqueia ler `.env` e `git reset --hard`.
