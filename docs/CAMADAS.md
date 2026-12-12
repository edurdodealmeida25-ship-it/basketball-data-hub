# Camadas do site FDH: radar (D+2), prévia (D+1) e decisão (D0)

Pedido do Eduardo de 12/12/2026. O site mostra três dias por esporte: Hoje, Amanhã e Depois de amanhã. Cada dia tem uma camada que
diz o que aquele dia pode mostrar com honestidade. A edição de hoje (manhã, pré-jogo e pós-escalação) não muda; ela só passa a levar
`meta.camada = "decisao"` e `meta.data_jogo`.

| Camada | Dia | Conteúdo | Odds |
|---|---|---|---|
| `radar` | D+2 | jogos, projeções de minutos e estatísticas (V3 e V7.1 congelados), desfalques conhecidos, candidatas pela leitura esportiva | nenhuma (nenhuma consulta) |
| `previa` | D+1 | o mesmo, com o boletim da própria data quando já existe e a linha da casa onde já existir | 07h30 sem consulta; 23h30 com a consulta única do dia (SportsGameOdds, mesmo orçamento e reserva) |
| `decisao` | D0 | a edição de hoje | como hoje |

## Regras do radar e da prévia

- Sem seleção oficial, sem banca, sem stakes e sem múltipla. Tudo o que aparece é **candidata**, com `origem: "radar"` ou `origem: "previa"`
  e o selo "não é seleção oficial".
- A candidata entra pela leitura esportiva (`ops/leitura.py`, regras congeladas de 11/12) com força **moderada** ou **forte**, depois dos
  mesmos filtros das candidatas por leitura do D0: folga de pelo menos 8% entre a projeção do V3 e a linha, pelo menos 7 das últimas 10
  na direção, e chance do V7.1 na linha entre 55% e 77% (odd do motor de pelo menos 1,30, como na regra A1; sem isso apareciam linhas que
  a casa não oferece, como menos de 0,5 bola de 3 para quem não arremessa). No máximo 3 por jogo.
- **Linha**: na prévia, a linha principal das casas (a que tem mais casas), quando já existe. Sem ela, a **linha de referência do motor**:
  a linha .5 mais próxima da média entre a média da temporada e a das últimas 10. Ela é um proxy da linha principal da casa e vem
  rotulada como tal (`linha_fonte: "referencia_motor"`).
- **Odds**: `odd_motor = 1 ÷ chance` e `odd_min` = a odd mínima, arredondada para cima. `odd_casa` é null sem linha da casa. O campo
  `odd` (texto) mostra a odd da casa quando existe; sem ela, mostra a odd do motor.
- **Desfalques conhecidos**: quando já existe boletim oficial da própria data, vale o último publicado antes do início, com todas as
  categorias. Sem ele, entram como fora os jogadores que estavam **fora** no último boletim publicado para o time; dúvidas antigas não
  contam. Esses desfalques entram na projeção do motor pelo mesmo arquivo de status da operação, e por isso a redistribuição do V7.1
  vale para eles. Ficam listados em `desfalques` e em `head.absences`, com a origem.
- **Defesa**: na leitura, o rank vem da concessão coletiva da temporada (média por jogo do que os jogadores adversários produziram
  contra o time). É um dado observado, mais simples que o da edição de decisão.
- **Limitação declarada**: o descanso e a sequência de jogos são calculados sem os jogos que acontecem antes da data; o D0 confirma.

## Arquivos

- Páginas: `reports/<data do jogo>/BDH_<data do jogo>_RADAR_ENXUTO_<ts>.html` e `..._PREVIA_ENXUTO_<ts>.html`, no mesmo formato do
  objeto `D` do ENXUTO. O `meta` ganha `camada`, `data_jogo` e `aviso`; o D ganha `desfalques`. Cada candidata traz `leitura`, `origem`,
  `camada`, `linha_fonte`, `odd_casa`, `casa`, `odd_motor`, `odd_min` e `redist` (quando houver).
- Registro: `BDH_<data>_{RADAR,PREVIA}_REGISTRO_<ts>.json` (candidatas, teses, desfalques) e as projeções usadas em
  `camadas/<data>/<ts>_<camada>/` (shadow_projections, fixtures, status, manifest, ENGINE_SHA). Tudo só por acréscimo.
- Linhas da prévia: `BDH_<data>_PREVIA_LINHAS_<ts>.json`. Esse nome não é `ODDS_RAW` nem `ODDSMANHA`, e por isso a comparação com as
  casas, o CLV, as sombras e a múltipla do D0 não o leem.
- As edições de decisão ignoram as páginas RADAR e PREVIA da mesma pasta (`leitura.prev_leituras`, `pos_escalacao.latest`,
  `intel/page.find_page`).

## Horário

- **07h30 (manhã)**: radar D+2 e prévia D+1, sem consulta de linhas. O passo roda no **fim** da execução da manhã (PRELIMINAR), depois
  da entrega da edição de hoje, para não atrasar o D0, e leva cerca de 1,5–2 min (demonstração de 12/12). Termina antes das 7h40; o
  site importa às 7h50.
- **23h30 (noite)**: segunda prévia D+1, com a consulta única de linhas do dia. Decisão do Eduardo de 12/12: na demonstração, às 22h08
  só 4 dos 8 jogos do dia seguinte já tinham linhas de jogador, e às 7h30 do dia anterior a cobertura tende a ser menor. O agendador
  (`scheduler.previa_job`) dispara o modo `PREVIA` entre 23h30 e 02h00 de Brasília, até 3 tentativas, se ainda não houver
  PREVIA_ENXUTO de D+1 gerada desde as 23h00. O job `previa_noite` não roda o motor do dia. O site importa às 23h40.

## Auditoria (manhã seguinte ao D0)

`python ops/camadas.py auditar --records <records> --day <D0>` (no workflow: `auditar-pendente`). Para cada candidata do último radar e
da última prévia da data, o ledger `ops/camadas_auditoria.csv` (uma vez por rodada) registra:

- `na_decisao`: a mesma aposta (jogador, mercado e lado) apareceu na leitura do D0 (`*_LEITURA_*.json`), com `forca_d0` e `origem_d0`;
- `projecao_manteve`: o V3 do último registro pré-jogo do D0 continua do mesmo lado da linha;
- `linha_casa_d0` e `dif_linha`: a linha principal das casas no D0 contra a linha da candidata (mede o proxy);
- `bateu` (na linha da candidata) e `bateu_linha_casa_d0`.

O resumo `ops/<D0>/camadas_auditoria.json` separa radar e prévia: acerto, chance média, quantas se mantiveram na decisão, acerto
das que se mantiveram contra as que não se mantiveram, acerto por força, e o erro da linha de referência. A pergunta é quanto vale
planejar com antecedência. Com poucas rodadas, o resultado é descritivo e inconclusivo.

## O que não muda

V3, V7.1, parâmetros congelados, seleção oficial, chance oficial, banca, stakes e a múltipla oficial. O radar e a prévia não gravam
SELECOES, MERCADO, BANCA nem múltipla.
