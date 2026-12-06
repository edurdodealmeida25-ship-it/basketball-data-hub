# Agente de mercado e de banca (experimental, 04/12/2026)

Pedido do Eduardo (04/12): ligar o agente de mercado e de banca do FDH (`agente_mercado_portatil/`, versão 0.1) à rotina da NBA,
como camada **experimental**. Nada entra no V3 nem no V7.1, e nada muda as seleções, os cartões, a múltipla ou os limiares do BDH.
Os limiares de `agente_mercado_portatil/config/banca.json` são **provisórios** e não mudam antes de ~1 semana de CLV medido.

## Fonte de odds: SportsGameOdds, sem custo extra

- Adaptador novo: `agente_mercado_portatil/agente_mercado/fontes/sportsgameodds.py` (moneyline, spread, total, total por equipe e
  props de jogador). Chave `SPORTSGAMEODDS_API_KEY` só no modo ao vivo.
- Na rotina o agente **não chama a API**: converte as coletas que o BDH já grava (`*_PRELIMINAR_ODDSMANHA_*.json` às 07h30 e
  `*_T60/T30_ODDS_RAW_*.json` perto dos jogos). Custo: 0 requisições e 0 objetos a mais.
- O plano gratuito só traz casas americanas. Sem Pinnacle e sem Betfair Exchange, a chance justa é o **consenso das casas sem margem**.
- Capturas com `available=false` ou paradas há mais de 24 h são ignoradas.

## Onde roda

| Quando (Brasília) | O quê |
|---|---|
| 07h30 (PRELIMINAR) | Exporta seleções + pernas da múltipla → leitura do mercado + banca → blocos "Leitura do mercado" e "Banca e seleção" no ENXUTO, depois da lista de seleções |
| T-60 e T-30 | Mesmo passo com as apostas do dia até ali (a primeira entrada com preço vale) e a coleta nova; o T-30 é o fechamento |
| Manhã seguinte (auditoria) | CLV da entrada × chance justa no fechamento, CLV em pontos quando a linha andou, ROI com × sem o filtro da banca, na seção "Linha cedo × linha de fechamento" |

- Exportador (`ops/mercado_agente.py`): `id` estável `data|jogo|prop:tipo|jogador|lado|linha`; odd = melhor casa na **mesma linha**
  da seleção na coleta mais recente; sem preço na linha, a aposta vai como estimada (condicional). `chance_modelo` = chance do V7.1
  na linha.
- Arquivos por edição em `reports/<d>/`: `BDH_<d>_<MODO>_MERCADO_{APOSTAS,LEITURA,BANCA}_<stamp>.json`.
- Registros na branch de registros: `mercado/clv/nba/registro_clv.jsonl` (encadeado por hash), `mercado/clv/nba/clv_<d>.json`,
  `mercado/avaliacao/<d>.json`.

## Orçamento (SportsGameOdds, plano gratuito: 2.500 objetos por mês)

Uso real 30/11 a 04/12: pico de 37 objetos por dia (≈ 3 objetos por jogo: manhã, T-60, T-30). Com ~8 jogos por noite, ≈ 720 a
1.100 objetos por mês. O agente soma **0**. Se ele fizesse capturas próprias (abertura + fechamento, como no GUIA), o consumo
dobraria e chegaria perto do teto; por isso reaproveita as coletas.

## Testes

`python -m unittest discover -s agente_mercado_portatil/testes` (11 originais + 4 do adaptador) e `pytest ops/tests/test_mercado_agente.py`.
