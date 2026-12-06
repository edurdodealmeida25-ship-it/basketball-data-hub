# RASCUNHO — pré-registro da fase 3 (distribuição de responsabilidades por formação)

Status: rascunho para aprovação do Eduardo. A execução depende da aprovação final da base (revisão 1) e de novo OK.
Nada aqui muda motores (V3, V7.1), sombras (inclusive E1), parâmetros ou operação.

## Pergunta
Saber quem divide a quadra com quem melhora a previsão de volume e produção individual (FGA, 3PA, FTA, pts, ast,
oreb, dreb) além do que já explicam os minutos (E1) e a ausência no jogo inteiro?

## Dados e amostras
- Base: quintetos/stints revisão 1. Só times-jogo integralmente reconciliados. Exclusões listadas, e o viés é medido
  pelos grupos de `vies_exclusoes`.
- DESENV = 2023-24 + 2024-25 (ajuste). VALID = 2025-26 (escolha e veredito retrospectivo).
  2026-27 = exploratória restrita (já explorada; nunca decide). Confirmação = rodadas futuras, prospectivas.
- Informação pré-jogo: disponibilidade e titulares. No retrospectivo, a titularidade realizada é um TETO
  (como no E1). Taxas e sobreposições só com jogos anteriores à data, sem vazamento.
- Garbage time (proxy definido antes): stints do 4º período ou da prorrogação com margem ≥ 25 (12–9 min restantes),
  ≥ 20 (9–6) ou ≥ 10 (< 6). Ficam fora da estimação das taxas e entram na avaliação.

## Medidas em quadra (derivadas; sem tracking)
- Uso ≈ (FGA + 0,44·FTA + TOV) do jogador / do time em quadra. Fatia de FGA, de 3PA e de FTA.
- Criação (proxy) = fatia das assistências + arremessos convertidos sem assistência. Assistência potencial não existe.
- Oportunidade de rebote = arremessos errados com o jogador em quadra (próprios → OREB; do adversário → DREB).
  A fatia exclui o rebote de equipe.

## Hipóteses (ordem fixa) e critérios
| Id | Teste | Passa se |
|---|---|---|
| Q4 estabilidade | Correlação split-half (jogos pares × ímpares) da diferença "com X × sem X" nas fatias, para duplas com ≥ 150 min juntos e ≥ 150 min separados em cada metade | r ≥ 0,5 (geral) |
| Q4-perfis | Mesmo teste em 3 perfis definidos ANTES: (a) 2º armador × criador principal (maior fatia de ast); (b) 2º pontuador × maior uso; (c) pivô × outro pivô (maior fatia de reb) | r ≥ 0,5 no perfil, confirmado no VALID sem refazer o recorte |
| Q1 arremessos | Candidato C1 × referências na previsão de FGA/3PA/FTA/pts por jogador-jogo | ganho ≥ 1% de MAE sobre R1 e sobre R2, IC 95% (bootstrap por data) excluindo 0 no VALID |
| Q2 criação | Idem para ast | idem |
| Q3 rebotes | Idem para oreb+dreb | idem |
| Q0 controle | Ganho de C1 sobre R1 (E1) no conjunto | se < 1% ou IC cruzando 0, a frente é arquivada (resultado negativo registrado) |

Baixa estabilidade geral em Q4 NÃO arquiva Q1–Q3 sozinha: os perfis de Q4-perfis seguem para teste próprio.
Multiplicidade: Holm em Q1, Q2 e Q3 (desfechos primários FGA, ast e reb).

## Candidato C1 (congelado no DESENV)
Taxa por minuto do jogador condicionada à configuração esperada dos companheiros-chave (até 2 por jogador, os de maior
efeito no DESENV):
- Companheiro fora do jogo → taxa "sem X".
- Companheiro presente → mistura "com X"/"sem X" pela sobreposição de minutos histórica.
- Taxas encolhidas para a taxa geral do jogador (empírico-Bayes, k = 300 min).
- Produção = taxa × minutos do E1 (congelado).

## Referências (preservadas)
R0 V7.1 · R1 taxa da temporada × minutos E1 · R2 com/sem por jogo inteiro (experimento B) · R3 fatia condicionada
ao quinteto inicial confirmado · R4 fatia média da temporada × volume do time.

## Recortes de avaliação (definidos antes)
Todos os jogador-jogos e o subconjunto em que a disponibilidade ou a titularidade de um companheiro-chave difere dos
últimos 5 jogos (onde a informação de formação deveria importar). Promovidos e rebaixados à parte, sem dupla
contagem com o E1.

## Validações separadas (decisão do Eduardo)
Esportiva (ganho sobre V7.1/E1 e calibração) · contra o mercado (probabilidade sem margem; só onde houver linha
coletada antes da informação) · econômica (só simulação). A fase 3 trata só da esportiva e da preditiva.
