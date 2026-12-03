# Validação contra a casa: ajustes de 03/12/2026

Especificação do Eduardo de 03/12/2026. Base: registros pré-jogo da branch `bdh/prospective-records` (commit 154ab78), motor no SHA c75efdd, rodadas de 29/11 a 02/12.

## O que não muda

- V3 (`models/bdh_motor_v3.py`) e V7.1 (c75efdd) seguem congelados. Nenhuma versão matemática nova.
- A decisão V7.1 × V3 continua só com 3.000 jogador-jogos no livro.
- Registros são gravados uma única vez. Nada é sobrescrito.
- Linhas e odds das casas não entram no motor. Tudo abaixo roda depois do modelo.

## A1. Cartão só existe com preço real

Código: `ops/book_audit.py` (`price_status`, `official`), chamado por `routine.py como-foi`.

- Uma leitura só vira seleção se, na última coleta de odds antes do início do jogo, ao menos uma casa tem status `vale` no `ODDS_COMPARA` para o mesmo jogador, métrica, lado e linha.
- Se a casa só paga em outro degrau da escada, o status é `outra_linha`, e a leitura fica sem preço.
- A leitura sem preço fica em `ops/selecoes_preco.csv` e não entra em `ops/selecoes_resultado.csv` nem na taxa de acerto das seleções.
- Para cada leitura ficam gravados a casa, a linha, a odd e o horário da coleta.
- Vale a partir da rodada de 03/12 (`A1_START`). As rodadas de 30/11 a 02/12 continuam em `selecoes_resultado.csv` como foram gravadas. Em `selecoes_preco.csv` elas aparecem reprocessadas uma vez, marcadas como `anterior_A1`.
- Se o status de preço não puder ser lido numa rodada com A1, `selecoes_resultado.csv` não é gravado para ela. Isso evita gravar seleção sem preço.

A regra estrita (mesma linha) dá 9 leituras `vale` nas 42 seleções de 30/11 a 02/12. A tabela da especificação mostra 12 porque conta `vale` em qualquer degrau da escada; as 3 de diferença ficam como `outra_linha`.

## A2. Auditoria medida contra a casa

Código: `book_audit.load_market`, `match_market`, `book_fields` e `block_html`.

| Campo | Definição |
|---|---|
| `linha_casa` | Linha principal de consenso (`bookOverUnder`) no último registro coletado antes de `startsAt` |
| `prob_casa` | Probabilidade do lado, sem a margem: (1 ÷ odd do lado) ÷ (1 ÷ odd do over + 1 ÷ odd do under) |
| `acerto_linha_casa` | Resultado do mesmo lado medido na linha da casa. Empate exato fica sem acerto. |
| `retorno` | +(odd − 1) se bateu e −1 se não bateu, na odd de consenso gravada |

O quadro acumulado novo mostra o acerto contra `prob_casa` e o retorno médio por unidade, com intervalo de 90% por reamostragem de jogos (2.000 repetições). O quadro contra o modelo fica ao lado.

Aceite: reprocessando as 3 rodadas sem os apelidos novos, saem 40 seleções com linha da casa, 37,5% de acerto contra 51,4% esperado e retorno de −31,1%. Com os apelidos, Alex Sarr passa a casar e são 42 seleções, com 38,1% contra 51,3% e retorno de −29,7%.

## Sombras M1 a M4

Código: `ops/shadow_m.py`. Limiares em `ops/shadow_m.json`, registrados em 03/12 antes da rodada e com o hash gravado em cada linha. Elas não mudam nenhum cartão.

- **Pré-jogo:** cada T-60 ou T-30 com odds coletadas grava `BDH_<d>_<MODO>_SOMBRA_M_<stamp>.csv`, depois da entrega. Os escopos são três:
  - `mercado`: todo mercado da casa casado com uma projeção válida.
  - `cartao`: os cartões oficiais da execução.
  - `universo_m3`: a melhor linha entre 55% e 67% de quem tem V3 de 20 min ou mais, a partir de `v71_dist.csv`.
- **Manhã:** a auditoria confere o último registro antes de cada jogo, grava `ops/sombra_m_avaliacao.csv` uma vez por rodada e mostra o acumulado.
- **Revisão:** só quando o padrão aparecer em pelo menos 70% de 10 ou mais rodadas, com 150 ou mais casos. M1 em rebotes fica em aberto. M4 só vira candidata se o retorno seguir positivo e o controle não explicar tudo.

Para conferir a gravação, os ODDS_RAW de 30/11 a 02/12 foram reprocessados pela mesma rotina. Ela reproduz os números da especificação:

| Sombra | Especificação | Reprocessado |
|---|---|---|
| M1, casa 10% acima da mediana | 81 casos, +3,0 min e +3,2 pts | 80 casos, +3,0 min e +3,2 pts |
| M1, casa 10% abaixo | 57 casos, −1,6 min e −2,6 pts | 57 casos, −1,7 min e −2,6 pts |
| M4 | 287 mercados, 62,0% contra 53,1%, retorno +10,6% | 288 mercados, 62,2% contra 53,1%, retorno +10,7% |

A diferença de 1 mercado no M4 é o apelido Herb Jones. Esse reprocessamento é só conferência: ele está dentro da amostra e não entra no acumulado.

## Minutos e disponibilidade

- **Apelidos na junção de odds:** `odds_compare.ALIASES` traz Herb/Herbert Jones e Alexandre/Alex Sarr.
- **Alerta "casa precifica, BDH não projeta":**
  - Pré-jogo: `BDH_<d>_<MODO>_CASA_SEM_PROJECAO_<stamp>.csv` e uma linha no log.
  - Auditoria: bloco "Minutos e disponibilidade".
  - Exige o registro completo de nomes, para não gerar falso alerta.
- **Erro de minutos do V3 por faixa:** 25 min ou mais, de 15 a 25 e abaixo de 15, na rodada e no acumulado do livro. No acumulado até 02/12: 3,4, 4,9 e 5,2 min.
- **Escalação confirmada perto do jogo:** ainda não existe fonte gratuita. Fica como lacuna.

## Correções no relatório de auditoria

| Onde | Correção | Código |
|---|---|---|
| Resumo | O texto é escolhido pela diferença real. Com 8 de 13 contra 8,1 esperados, sai "dentro do esperado". | `audit_deep.verdict` |
| Seção 4 | A folga é mostrada a favor do lado. Exemplo: "0,8 abaixo da linha 6,5". | `audit_deep.margin_txt` |
| Seções 4 e 5 | A margem estreita tem limiar declarado (folga a favor abaixo de 2,5 em pontos e de 1,0 nas demais métricas) e é medida no valor exibido. | `MARGIN_NARROW` |
| Seção 7 | Título neutro, e o texto diz qual classe saiu maior na rodada. | `conv_html` |
| Seção 10, H3 | Usa "secundário" e "principal". | `hyp_html` |
| Seção 5 e bloco 2 | "Arremessos errados (chances de rebote)" para os erros. "Rebotes disponíveis" só para os rebotes registrados. | `audit_deep` e `audit_potential` |
| Seção 9 e bloco 8 | A "Edição que valeu" sai do mesmo registro (`final_classes`). As edições contam só para os jogos que trouxeram. | `ops_table` |
| Bloco 8 | Mostra o horário do T-60 que cumpriu a janela de 100 a 50 min. | `ops_table` |
| Blocos 5 e 6 | Separa "cenário diferente a favor" de "cenário diferente contra". | `audit_potential.judge` |
| Bloco 3 | Usa "dentro de 1 desvio" em vez de "confirmado" e compara o esperado do BDH com a média da temporada do time. | `audit_potential` |
| Acumulado e seção 11 | Explica que o livro começou em 29/11 e as seleções em 30/11. | `evidence`, `audit_deep` e `routine` |
