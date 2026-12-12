# Contrato da página ENXUTO com o site FDH

Pedido do Eduardo de 12/12/2026, depois da auditoria do site (módulo NBA). Código: `ops/site_contrato.py`, último passo sobre o
ENXUTO no workflow (depois da leitura esportiva). Também roda dentro de `ops/camadas.py` (radar/prévia) e `ops/pos_escalacao.py`.
Idempotente. Não muda o motor, a chance oficial, a seleção, as stakes da banca nem o registro da múltipla: só nomeia, cruza e marca.

## Campos

| Onde | Campo | Situação | O que é |
|---|---|---|---|
| `D.meta` | `camada` | sempre preenchido | pelo modo do arquivo: `PRELIMINAR` (manhã) = `"previa"`; `T60`/`T30`/`T15`/`POSESC` = `"decisao"`; `RADAR` = `"radar"`; `PREVIA` (D+1) = `"previa"` |
| `D.meta` | `contrato_site` | novo | `{versao, banca, avisos}`: versão do contrato, se a página tinha banca, avisos de coerência |
| aposta (`games[].picks[]`) | `prob` | agora com 1 casa | chance da própria linha no SELECOES (a mesma da escada `ln`), ex. 63,5 |
| aposta | `odd_justa` | novo | 1 ÷ chance, arredondada para cima (como o SELECOES) |
| aposta | `odd_min` | novo no D0 (no radar/prévia muda de sentido) | **a** odd mínima: a da banca (`om`) quando a linha está na banca; senão igual à `odd_justa` |
| aposta | `odd_min_fonte` | novo | `"banca"` ou `"motor"` |
| aposta | `origem_decisao`, `dec_banca`, `u_banca` | novos, só se a linha está na banca | origem da decisão (`"motor"` ou `"multipla"`), decisão e stake da banca |
| banca (`#bdh-banca`, `apostas[]`) | `origem_decisao` | novo | `"motor"` (seleção do motor) ou `"multipla"` (aprovada só por ser perna da múltipla) |
| banca | `pick` | novo | aposta correspondente no D: `"linha"` (mesma linha, origem motor), `"vizinha"` (linha vizinha do mesmo cartão, em `ln`), `"leitura"` (só candidata da leitura) ou `null` |
| banca | `multis` | novo | todas as múltiplas da perna (`multi` continua com a primeira) |
| `D.multi.multis[]` | `status` | novo | `"valida"` ou `"sem_banca"` (edição sem banca, ex. T-15) |
| `D.multi.multis[]` | `odd_justa` | novo | igual à antiga `odd_min` da múltipla (produto das chances) |
| `D.multi.multis_retiradas[]` | (lista nova) | novo | múltiplas com perna que não está aprovada nem condicional na banca, com `status: "retirada"` e `motivo_status` |
| perna (`legs[]`) | `odd_justa` | novo | a antiga `odd_min` da perna (1 ÷ chance) |
| perna | `odd_min`, `odd_min_fonte` | **muda de sentido** | odd mínima da banca (`om`) quando a perna está na banca; senão a justa |
| perna | `dec_banca`, `mot_banca` | novos | decisão e motivo da banca para a perna |

`D.multi.candidatas_lista` não muda (é a lista de candidatas, não decisões).

## Regras

- A múltipla só fica em `multis` se todas as pernas estiverem aprovadas ou condicionais na banca. Senão vai para `multis_retiradas`;
  não é recalculada com menos pernas (isso criaria uma múltipla que a regra congelada de 03/12 não gerou).
- Linha da banca aprovada ou condicional, de origem motor, sem aposta correspondente vira aviso em `meta.contrato_site.avisos`.
- Correção junto: a mesma perna em duas múltiplas (dupla e tripla) entrava só na primeira na banca (`mercado_agente.multiplas`).

## Uma linha por tese na banca (Eduardo, 12/12 18:33Z)

Mesmo jogo, jogador, mercado e lado em linhas diferentes (ex.: Mitchell menos de 15,5 e de 16,5) é a mesma tese. Só a melhor linha
leva stake: aprovada antes de condicional, depois o maior valor esperado e, no empate, a melhor linha do motor no SELECOES. As outras
saem como `dec: "cortada"`, `mot: "exposição correlacionada"`, com `corr: true` e `corr_com` (chave da linha principal) no bloco da
banca. Uma perna de múltipla marcada assim não derruba a múltipla, porque passou na banca. Chave `UMA_LINHA_POR_TESE` do agente
(padrão ligado). Com a exposição liberada, outra aposta antes barrada por limite pode entrar (em 12/12: Sensabaugh mais de 1,5 bola de 3).

Perna de múltipla avaliada como aposta simples (caso Edey): segue a regra de qualquer aposta. Fica aprovada só se a odd da casa
pagar a odd mínima da banca (`om`); sem preço, fica condicional; abaixo disso, é cortada. O agente já fazia assim, então nada mudou.

## Onda 1 dos pontos NBA do site (Eduardo, 12/12 19:23Z) — `ops/site_campos.py`

Só expõe no D o que a edição já coletou (escalações da NBA, boletim, coleta Betano/bet365, odds do jogo da SGO, base de times).
Nada muda projeção, chance, seleção, banca, stakes ou múltipla. Jogo já iniciado fica com o retrato da edição anterior.

| Ponto | Onde | Campo | O que é |
|---|---|---|---|
| NBA-13 | `meta` | `edicao` | `manha`, `t60`, `t30`, `t15`, `posesc`, `previa_d1`, `radar_d2` (nome estável; `kind` segue só para exibir) |
| NBA-13 | `meta` | `experimental` | `true` na T-15 |
| NBA-01 | aposta e jogador da busca | `disp` | `{status, boletim_et, inativo, titular_previsto, titular_confirmado, escalacao_status, escalacao_utc, restricao_min: null, chance_jogar: null, fonte_restricao: "indisponivel"}` |
| NBA-01 | aposta | `revisao` | `{motivo, desde}` ou null. Regra congelada do agente de disponibilidade: jogador fora/provável desfalque/inativo/em dúvida; titular projetado (≥ 28 min) fora do quinteto; colega importante (≥ 24 min) fora/dúvida com mudança nova desde a manhã |
| NBA-09 | aposta | `cobertura` | `ok`, `coleta_pendente`, `falha_fornecedor`, `nao_aberto`, `jogador_sem_linha`, `sem_correspondencia`, `suspenso`, `expirada` (cotação com mais de 90 min na coleta, o limite da INTEL) |
| NBA-09 | aposta | `cobertura_casa`, `coleta_utc` | sempre "Betano/bet365" (a casa oficial desde 12/12) e o horário da coleta |
| NBA-10 | aposta | `escada_casa` | `[{linha, over, casa_over, under, casa_under}]` (Betano com os dois lados; bet365 só Over) |
| NBA-10 | aposta | `linha_principal` | linha principal da Betano (a que tem Over e Under) |
| NBA-07 | `games[].head` | `roteiro` | `{spread, favorito, total, fonte_odds, coleta_odds, saldo100, lider_saldo, ritmo, ritmo_faixa80, risco_blowout, b2b, descanso_dias, descritivo: true}` |
| NBA-07 | aposta | `depende_jogo_disputado` | `true` em Over de quem projeta ≥ 28 min com risco médio ou alto |

`risco_blowout` (descritivo, não validado): alto com handicap ≥ 9,5 (o corte da leitura); médio com saldo por 100 posses ≥ 8
(o corte do texto "risco de placar elástico") ou handicap ≥ 6,5; baixo quando há dado e nada disso; null sem dado.
Na manhã a Betano não é consultada: `cobertura` sai `coleta_pendente`.

## Onda 2 (Eduardo, 12/12 19:32Z) — `ops/site_onda2.py`

| Ponto | Onde | Campo | O que é |
|---|---|---|---|
| NBA-02 | jogador da busca | `mudanca` | `{de_edicao, de_min, para_min, mercados: {pts: {de, para}, ...}, motivo, detalhe}` quando os minutos ou alguma média mudaram desde a edição anterior do dia |
| NBA-02 | aposta | `mudanca` | `{de_edicao, de_linha, para_linha, de_odd, para_odd, de_media, para_media, de_min, para_min, motivo, detalhe}` |
| NBA-02 | — | `motivo` | `status`, `desfalque_companheiro`, `escalacao`, `mercado` (só linha/odd) ou `base`, por regra fixa nessa ordem. Substitui o motivo que o site deduzia |
| NBA-05 | aposta | `fatores_mercado` | componentes com `{temporada, recente (últimos 5), projetado, tipo}`: pontos = `minutos, fga, fta, uso (proxy), ts`; rebotes = `minutos, reb36, oreb, dreb, parcela_time, oportunidades (proxy)`; assistências = `minutos, ast36, aproveitamento_colegas (proxy)`; 3PM = `minutos, fg3a, fg3a36, fg3_pct, defesa (rank, proxy)`; mais `n_jogos` e `projecao_mercado`. Sem tracking: nada de assistências potenciais |
| NBA-11 | aposta | `correlacoes` | `[{com, tipo, conjunta, independente, lift, n}]`; tipos `mesmo_jogador`, `mesmo_desfalque`, `ast_pts_colega`, `reb_mesma_rotacao`, `frequencia_conjunta` (lift encolhido da leitura ≥ 10% longe de 1) |
| NBA-11 | `multi.multis[]` | `correlacao`, `chance_ajustada_correlacao` | "nenhuma relevante" ou "pernas do mesmo jogo"; o ajuste fica null: **só marca, a chance da múltipla não muda até a P2 ser validada** |
| NBA-04 | aposta | `alerta_retorno` | `[{quem, jogos_sem, jogos_com, faltou_ultimos, prod_sem, prod_com, metrica, experimental: true}]`: colega (≥ 20 min) que faltou em ≥ 2 dos últimos 5 jogos do time e não está fora agora, com produção do jogador ≥ 10% maior sem ele (≥ 3 jogos de cada lado). Só alerta |

## Onda 3 (Eduardo, 12/12 19:32Z) — `ops/posjogo.py` e `ops/site_promovidos.py`

**NBA-12 Edição pós-jogo.** Página própria `reports/<d>/BDH_<d>_POSJOGO_ENXUTO_<stamp>.html`, gerada na manhã seguinte (tenta D−1..D−3,
porque a base das 07h30 pode ir só até D−2; uma vez por rodada). É a cópia da última página de decisão da rodada (manhã/T-60/T-30; a
pós-escalação é só informação) com `meta.edicao: "posjogo"` e `meta.camada: "auditoria"`, para nunca ser lida como a decisão do dia.
Nenhuma rotina do BDH a usa como edição anterior ou base (leitura, pós-escalação, INTEL, onda 2 a ignoram).

| Onde | Campo | O que é |
|---|---|---|
| `meta` | `edicao`, `camada`, `kind` | `"posjogo"`, `"auditoria"`, "Pós-jogo · auditoria" |
| `meta` | `posjogo` | `{versao, gerada_utc, base (página de origem), resultados {ganhou, perdeu, devolvida, anulada}, origens {...}, regra, nota}` |
| `games[]` | `placar` | `{away, home, margem}` ou null |
| aposta | `posjogo.previsto` | `{min, fga, pts, reb, ast, fg3m}`: minutos e projeções V3 da página; `fga` = FGA por minuto na temporada × min (derivado) |
| aposta | `posjogo.realizado` | `{min, fga, fta, fg3a, pts, reb, ast, fg3m, pf, titular}` ou null se não jogou; `titular` null sem a cache ESPN do E1 |
| aposta | `posjogo.valor`, `resultado` | valor da métrica; `ganhou`, `perdeu`, `devolvida` ou `anulada` (não jogou) |
| aposta | `posjogo.origem_erro`, `detalhe` | só quando perdeu; regra fixa abaixo. Null nos demais |

`origem_erro`, nesta ordem, contando só o que pesou contra o lado da aposta: `lesao` (saiu cedo: < 50% dos minutos, sem 5 faltas e
sem placar elástico) → `faltas` (≥ 5 e menos minutos) → `blowout` (margem ≥ 20 e menos minutos) → erro de minutos ≥ max(4, 15%):
`funcao` se o quinteto foi outro, `desfalque_inesperado` se um colega de ≥ 20 min previstos e não marcado fora/dúvida não jogou,
senão `minutos` → `funcao` (quinteto diferente sem erro grande) → `volume` (por minuto, ≥ 10%: pts FGA+0,44·FTA, 3PM 3PA, reb/ast a
própria taxa) → `eficiencia` (≥ 10%: TS% em pts, 3P% em 3PM) → `variacao_natural`. Limiares do audit_deep (TOL 10%, margem 20,
5 faltas), fixos. Ledger por acréscimo `records/ops/posjogo_auditoria.csv`.

**NBA-03 Promovidos a titular** (sempre `experimental: true`). Em cada jogo não iniciado, `promovidos` lido da sombra E1 gravada na
edição (`BDH_<d>_<MODO>_SOMBRAE1_<stamp>.csv`): titular hoje e titular em até 40% dos jogos recentes (o corte da pós-escalação).
`null` = ainda sem sombra (manhã, T-60, 1ª T-30: a sombra é gravada depois da página, então chega na pós-escalação e nas faixas
seguintes); `[]` = sombra sem promovidos.

| Onde | Campo | O que é |
|---|---|---|
| `games[]` | `promovidos[]` | `{jogador, player_id, time, experimental: true, escalacao_status, titular_recente (%), min_reserva, min_titular, jogos_titular, min_v3, min_e1, projecao {pts, reb, ast, fg3m} (V7.1 oficial), projecao_e1 {…} (sombra), volume {fga, ast, reb: {reserva, titular}}}` |
| `meta` | `promovidos` | `{experimental: true, sombra, corte_titular_recente, nota}` |

A pós-escalação passa a receber os campos das ondas 1–3 (antes só tinha o contrato da página).
