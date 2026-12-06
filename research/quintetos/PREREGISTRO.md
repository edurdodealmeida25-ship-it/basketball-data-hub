# Pré-registro — piloto de quintetos e stints (fases 1 e 2)

Autorização: Eduardo, 06/12/2026 13:07Z (card "Autorizar fases 1 e 2") + exigências 1–10 da mensagem de 13:07Z.
Escopo: só pesquisa. Branch `claude/project-thread-fz1cs3`, workflow `bdh-quintetos.yml` (próprio, concorrência própria).
Não toca V3, V7.1, sombras, parâmetros, seleções, operação nem `bdh/game-reports`. **Não testa hipóteses** (Q0–Q4 e R0–R4 ficam
preservadas, como no estudo de viabilidade). A fase 3 depende de nova aprovação.

Este arquivo e `params.json` são gravados ANTES da primeira execução. Limiares não mudam depois de ver dados.
Correções de bug no código ficam registradas no histórico de commits e na seção "Registro de alterações" abaixo.

## Fase 1 — coleta (`collect.py`)
- Fonte: ESPN `site.api.espn.com/apis/site/v2/sports/basketball/nba/{scoreboard,summary}` (sem chave).
- Universo: temporada regular (season.type = 2) de 2023-24 até 05/12/2026.
- Falha de consulta diária NUNCA vira "dia sem jogos": tentativas com espera; falha persistente é registrada (`dias_falha`).
- Calendário independente: game logs oficiais da NBA (`basketball-data.billmill.org`, mesma fonte do BDH). Todo jogo da
  NBA precisa estar casado a um jogo ESPN ou listado como faltante com motivo; jogos só da ESPN (All-Star, final da Copa etc.) são listados.
- Preservação: (a) JSON bruto do resumo de cada jogo (plays, boxscore, header), comprimido, com fonte, horário da coleta,
  sha256 e versão do coletor → artefato do Actions (90 dias); (b) tabela normalizada com TODOS os eventos (sem descartar tipos)
  → commit na branch; (c) box score ESPN por jogador com todas as estatísticas.

## Fase 2 — reconstrução (`reconstruct.py`)
1. 1º período: os 5 titulares observados no box score.
2. Demais períodos: inferência pelos eventos antes da 1ª troca do jogador (regra do pbpstats): conta quem aparece em
   evento ou sai numa substituição antes de entrar. Ignora faltas técnicas, expulsões e atraso de jogo.
   Mapeamento atleta→time pelo elenco do box score.
3. Se faltar jogador: completa só com quem estava em quadra no fim do período anterior, não aparece em nenhum evento do
   período e não entra por substituição; aceita só se completar exatamente 5 (marcado `completado`).
   Se não fechar 5, ou passar de 5: o time-período é FALHA e fica fora (registrado). Nada é forçado.
4. Substituições aplicadas na ordem da sequência ESPN; várias no mesmo relógio formam um só corte; lance livre entre
   trocas fica com o quinteto vigente na sua sequência. Troca de quem não está em quadra, ou entrada de quem já está,
   vira anomalia do time-período.
5. Prorrogação = 300 s. Eventos duplicados (mesmo id) removidos e contados. Relógio que volta dentro do período é contado.
6. Stint = intervalo sem troca em nenhum dos dois times. Pontos do stint pela variação do placar.
7. Observado × proxy: rebote individual e rebote de equipe em colunas separadas; posses são DERIVADAS (FGA + 0,44·FTA − OREB + TOV).

## Portões (todos por temporada)
| Portão | Critério |
|---|---|
| G1 cinco em quadra | ≥ 99% dos times-período válidos (5 em quadra o período todo) |
| G2 minutos individuais | ≥ 98% dos jogador-jogos com erro ≤ 1 min contra o minuto oficial NBA; mediana ≤ 0,3 min |
| G3 placar final | ≥ 99,5% dos jogos: placar do play-by-play = placar ESPN = placar NBA |
| G4 atribuição | ≥ 99,5% dos eventos individuais (arremesso, LL, assistência, rebote individual, erro, roubo) com o autor em quadra |
| G5 minutos coletivos | ≥ 99% dos times-jogo com 5×(2880 + 300·prorrogações) s ± 5 s |
| G6 posses | ≥ 95% dos times-jogo com |posses pbp − posses do box oficial NBA| ≤ 2 |
| G6b estatísticas individuais | ≥ 98% dos jogador-jogos idênticos ao box oficial NBA em cada estatística (pts, fga, fta, fg3a, ast, oreb, dreb, tov) |
| G7 eventos por período | ≥ 99,5% dos times-período com pontos do pbp = parcial oficial (ESPN linescore) |
| G8 cobertura | 0 jogos do calendário NBA sem conta (casado ou com motivo) |
| G9 reprodutibilidade | duas execuções da reconstrução com os mesmos dados → sha256 idênticos |

G1–G5, G7–G9 são requisito para declarar a fase 3 viável na temporada. G6/G6b medem a qualidade da fonte para as
estatísticas; se falharem, a conclusão diz em que estatística e quanto, sem ajuste posterior do limiar.

## Auditoria manual
Amostra estratificada (temporada × {limpo, completado, falha/anomalia, prorrogação}), sorteio com semente fixa 20261206.
Para cada jogo sorteado, linha do tempo de um período com o quinteto de cada evento, revisada à mão contra o texto da ESPN.

## Registro de alterações
- 06/12 13:2x (1ª execução, run 47653848382): coleta completa e sem falhas; reconstrução parou num relógio malformado
  ("1:39:00", 9 eventos). Correção: relógio inválido vira ausente.
- Ordem dos eventos: o pré-registro dizia "ordem da sequência ESPN". O `sequenceNumber` NÃO é cronológico (a ESPN
  insere jogadas tardias): pelo `sequenceNumber`, 52% dos times-período tinham relógio voltando; pela ordem do arquivo
  da ESPN, 0%. Passa a valer a ordem do arquivo. (Bug de código, detectado antes de calcular qualquer portão.)
- Perda de posse: tipos sem a palavra "turnover" ("Traveling") passam a contar; "No Turnover" deixa de contar.
- Bola de 3: arremesso convertido usa o valor observado (2 ou 3); coordenada com y entre −5 e 0 (atrás da linha da
  cesta, canto) deixava de ser classificada — corrigido.
- Posses: OREB = rebote ofensivo individual (o mesmo conceito do box oficial); rebote de equipe fica em coluna própria.
- Pontos: mantido o método pré-registrado (variação do placar corrido). Como diagnóstico, também é gravada a soma do
  valor de cada cesta (`ptsv`, `pts_valor`); os portões G3/G7 reportam as duas, mas passam/falham pela pré-registrada.
- Arremesso de desespero ("Heave"): continua contado como FGA (é observado como arremesso); coluna `heave` separada e
  diagnóstico de FGA/3PA sem heave nos portões. Limiar de G6b não muda.
- .gz gravado com mtime 0 (o carimbo de horário do gzip quebrava a comparação de sha256 do G9 sem mudar o conteúdo).
- Testes locais desses ajustes usaram o box da ESPN (não o oficial da NBA) só para achar bugs de código.
- 1ª rodada de portões (run 47656420975) revelou dois vícios de MEDIÇÃO, corrigidos antes do resultado final:
  (a) a base oficial NBA não tem nome do jogador; o casamento caiu no vetor (pts, fga, fta, oreb, dreb) do pbp, o que
  tornava G6b circular nessas estatísticas e deixava 4–7% dos jogador-jogos sem par. Novo casamento: vetor do BOX ESPN
  (pts, reb, ast, stl, blk, pf, +/-) em pares únicos → mapa atleta ESPN → player_id NBA por maioria (≥ 2 jogos, ≥ 90%).
  (b) jogos fora do calendário NBA (All-Star, Rising Stars, final da Copa), que a ESPN marca como temporada regular,
  entravam no denominador dos portões. Universo dos portões = jogos casados ao calendário oficial NBA.
  Limiares não mudaram.
