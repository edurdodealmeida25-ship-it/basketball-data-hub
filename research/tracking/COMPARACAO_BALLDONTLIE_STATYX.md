# BALLDONTLIE GOAT × Statyx (API): comparação objetiva (09/12/2026, nada contratado)

Fontes lidas hoje: página de preços e documentação da BALLDONTLIE (nba.balldontlie.io), Termos da BALLDONTLIE (atualizados em 20/10/2026), documentação da API da Statyx (api.statyx.io/docs.html), Termos da Statyx (vigentes desde 01/12/2026) e página do Data Lab da Statyx.
Legenda: **D** = campo documentado com endpoint e parâmetro; **A** = só anunciado (descrição, sem campo/exemplo); **—** = não encontrado.

## Custo, limites e licença

| | BALLDONTLIE GOAT (NBA) | Statyx API |
|---|---|---|
| Preço | US$ 39,99/mês ou US$ 383,90/ano (por liga); teste de 7 dias a 5 req/min | **Não publicado na documentação nem nos termos.** No piloto (09/12) a página mostrava "Pro US$ 24,99/mês"; os termos atuais só citam o plano "All Access". Confirmar antes de qualquer decisão |
| Limite de requisições | 600/min | "por chave, janela de 1 min", sem número publicado |
| Licença de uso | "qualquer finalidade lícita, pessoal ou comercial"; permite copiar, guardar em cache, arquivar, combinar e analisar; sem exigência de atribuição; proíbe só montar uma API ou feed de dados concorrente | Termos gerais: "licença limitada para uso pessoal, não comercial"; "não copiar, redistribuir nem comercializar"; proíbe scraping. Os "API Terms" próprios não foram encontrados em texto. Armazenamento histórico **não está coberto** pelo texto lido |
| Reembolso | não reembolsável; cancela quando quiser | não reembolsável; renovação automática |
| Atualização | "tempo real" para box ao vivo; sem prazo publicado para tracking | Data Lab: "duas vezes por dia, após a rodada"; API sem prazo publicado |
| Histórico | tracking por jogo desde 2018-19 ("cobertura varia"); avançadas v2 (chances de rebote, toques, passes) desde 2015; médias desde 1996 | Data Lab desde 2024-25; zonas por jogo e titulares "desde 2024-25"; demais endpoints sem faixa publicada |

## Campos prioritários

| Campo | BALLDONTLIE GOAT | Granularidade | Statyx API | Granularidade |
|---|---|---|---|---|
| Assistências potenciais | **D** tracking `passing` (`potential_ast`) | jogador × jogo | **D** `/players/{id}/potential-assists` ("por jogo") | jogador × jogo |
| Chances de rebote | **D** avançadas v2 `rebound_chances_off/def/total` (só jogo inteiro) + tracking `rebounding` | jogador × jogo | **—** (só "medido" no Data Lab, sem endpoint) | — |
| Catch-and-shoot | **D** tracking `catchshoot` | jogador × jogo | **D** `shooting-splits` | jogador × temporada (sem "por jogo" documentado) |
| Pull-up | **D** tracking `pullupshot` | jogador × jogo | **D** `shooting-splits` | jogador × temporada |
| Drives | **D** tracking `drives` | jogador × jogo | **D** `/drives` | jogador × temporada |
| Toques | **D** tracking `possessions`, `elbow/post/painttouch` + v2 `touches` | jogador × jogo | **A** em `advanced-stats` e `assist-profile` | não claro |
| Passes | **D** tracking `passing` + v2 `passes` | jogador × jogo | **A** em `assist-profile` | temporada |
| Tipos de jogada | **D** médias `playtype` (11 tipos) | jogador/time × temporada | **D** `play-types` e `play-type-defense` | jogador × temporada; defesa por time |
| Zonas ofensivas | **D** shot charts + médias `shooting` (`by_zone`, 5 ft) | arremesso / temporada | **D** `shot-zones` e `shot-zone-games` | jogador × jogo (desde 2024-25) |
| Zonas defensivas | **D** shot defense (desde 2018-19) | jogador/time | **D** `shot-zone-defense` | time × temporada / últimos N |
| Turnovers | box por jogo | jogador × jogo | **A** dentro de `drives` | temporada |
| Roubos e tocos | box por jogo | jogador × jogo | só no combinado Stl+Blk de `matchup-history` | jogador × jogo |
| Hustle | **D** médias `hustle` + v2 (deflections, box-outs, screen assists, loose balls) | jogador × jogo (v2) | **A** em `advanced-stats` (contested, deflections, box-outs) | não claro |
| Play-by-play | **D** endpoint de jogadas (parâmetros não detalhados) | evento | — | — |

## Leitura

1. **BALLDONTLIE GOAT cobre por jogo todos os campos prioritários documentados**, incluindo chances de rebote e assistências potenciais, com histórico desde 2018-19 (tracking) e licença que permite guardar e analisar. O custo é de US$ 40 por mês.
2. **Statyx é mais barata (se o preço do piloto se confirmar)**, mas:
   - não documenta chances de rebote na API;
   - entrega quase tudo por temporada, não por jogo;
   - tem histórico só desde 2024-25;
   - os termos lidos dão licença pessoal e não comercial, proíbem copiar, e os termos da API não foram encontrados.
   Para a auditoria jogo a jogo do BDH, isso pesa mais que o preço.
3. **O que só se confirma no teste**: se os campos vêm preenchidos para todos os jogadores e jogos (HTTP 200 não prova), o atraso depois do jogo e a cobertura de 2018-19 a 2025-26. O teste de 7 dias da BALLDONTLIE (5 req/min) permitiria verificar isso sem mensalidade. Mesmo assim, exige cadastro e cartão, então precisa da decisão do Eduardo.
4. **Perguntas à Statyx antes de qualquer decisão**: preço e limites da API, termos da API (armazenamento histórico e uso pessoal com comparação de linhas), chances de rebote por jogo e splits por jogo.

Nada foi contratado, cadastrado ou testado com chave.
