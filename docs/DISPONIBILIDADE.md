# Agente de disponibilidade (sinal e sombra)

Pedido do Eduardo em 04/12/2026. Acompanha desfalques e a escalação confirmada perto do jogo e marca as seleções e as pernas
da múltipla afetadas. **Não muda o V3 nem o V7.1 (congelados em c75efdd), nem chances, cartões, seleções ou a múltipla.**
Só marca, explica o porquê e grava a marcação para a auditoria do dia seguinte.

## Fontes (gratuitas, oficiais, casadas por ID exato)

| Fonte | O que dá | Como entra |
|---|---|---|
| Boletim oficial de lesões da NBA (PDF em ak-static.cms.nba.com) | fora, provável desfalque, dúvida, provável; times que ainda não enviaram | a rotina já baixa a cada execução (`data/injury_reports`) |
| Escalações do dia da NBA (`stats.nba.com/js/data/leaders/00_daily_lineups_<AAAAMMDD>.json`, o JSON de nba.com/players/todays-lineups) | quinteto inicial "Expected" (projetado) ou "Confirmed" (oficial, perto do jogo) e, quando confirmado, os inativos | baixado pelo agente a cada edição; o bruto fica em `BDH_<d>_<MODO>_ESCALACAO_<stamp>.json` |

O `personId` da NBA é o mesmo ID do registro nba_api usado pelo BDH. Sem a segunda fonte (rede, bloqueio), o agente segue só
com o boletim e diz isso na página.

## Níveis (limiares congelados em `ops/disponibilidade.json`)

- **retirar**: jogador fora, provável desfalque ou inativo confirmado.
- **rebaixar**: jogador em dúvida.
- **atenção**: jogador provável; time sem boletim enviado; jogador com minutos de titular (V3 ≥ 28) fora do quinteto
  (pode ser só o sexto homem, por isso não rebaixa); colega importante (V3 ≥ 24 e que jogou o último jogo do time) fora,
  provável desfalque, em dúvida ou inativo.
- **ok**: nada disso.

"Novo desde a manhã" marca o que mudou depois do registro das 07h30, quando a linha da múltipla foi pega.

## Onde roda

- Workflow `bdh-game-reports.yml`, passo "Agente de disponibilidade", em todas as edições (PRELIMINAR, T60, T30 e T15).
  Grava `BDH_<d>_<MODO>_DISPONIBILIDADE_<stamp>.csv` e, quando há ENXUTO, encaixa o bloco "Disponibilidade" depois da lista de
  seleções. No T-15 só grava (não há ENXUTO), e é a edição mais perto do quinteto confirmado.
- Auditoria da manhã (`routine.py como-foi`): última marcação antes do início de cada seleção final e de cada perna da múltipla,
  acerto por nível, quem não jogou e se tinha sido marcado, acerto sem os rebaixados/retirados. Registro só por acréscimo em
  `ops/disponibilidade_avaliacao.csv` (branch de registros).

## Regras

- Nada entra no motor nem nas seleções. Promover qualquer nível a regra (por exemplo, tirar seleções "retirar") exige o OK do Eduardo.
- Limiares não mudam com os mesmos dados; revisão só depois de cerca de 2 semanas de rodadas auditadas.
