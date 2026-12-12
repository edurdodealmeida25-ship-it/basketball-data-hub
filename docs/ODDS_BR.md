# Preço da Betano e da bet365 na seleção (odds-api.net)

Decisão do Eduardo de 12/12/2026, depois do teste de cobertura (8 jogos de 12/12: Betano com linha principal Over/Under de todo
jogador e escada de Over; bet365 só Over em degraus; Pinnacle só linha principal; Betfair sem linhas de jogador).

## Regras

1. **Casa**: Betano. bet365 só no Over e só quando o degrau corresponde exatamente à linha ("20+ pontos" = mais de 19,5; a API já
   entrega `over 19.5`). Entre as duas vale a que pagar mais; `casa` registra qual foi.
2. **Regra A1 com linha exata**: a leitura só vira seleção se a Betano ou a bet365 pagam a odd mínima na mesma linha e no mesmo lado,
   na última coleta T-60/T-30 antes do jogo. Linha diferente não conta.
3. **Leitura sem preço na casa**: as cortadas ficam em `ops/selecoes_preco.csv` (como a A1 já fazia) e em
   `ops/selecoes_preco_br.csv`, com o preço da Betano/bet365 e o da SportsGameOdds lado a lado.
4. **Auditoria paralela**: a regra antiga (SportsGameOdds) segue calculada (`*_sgo`). Por ~2 semanas a auditoria compara acerto,
   retorno e os Under cortados. Jogo sem coleta da Betano/bet365 (falha da fonte) usa a SportsGameOdds como reserva (`fonte_preco = sgo_reserva`).
5. **Prévia D+1**: não é cortada. `odds_br.py abertura` registra em `ops/oddsbr_abertura.csv` quando os jogos de D+1 aparecem na Betano
   (na manhã, no T-60/T-30 e na prévia das 23h30; no máximo 1 checagem a cada 50 min).
6. **Pós-escalação**: o T-15 busca de novo (`BDH_<d>_T15_ODDSBR_*`), só registro; a seleção oficial segue a pré-escalação.

Banca, stakes, múltipla e agente de mercado continuam com a SportsGameOdds (sem mudança).

## Arquivos

- `BDH_<d>_<MODO>_ODDSBR_RAW_<stamp>.json.gz`: respostas brutas (eventos + snapshots), nunca regravadas.
- `BDH_<d>_<MODO>_ODDSBR_COMPARA_<stamp>.csv`: um degrau por linha, status `vale`/`nao_vale`/`sem_linha`/`sem_mercado`/`sem_jogador`/`sem_coleta`.
- `BDH_<d>_<MODO>_ODDSBR_<stamp>.html`: página curta da edição (seleções com preço e leituras sem preço).
- `ops/oddsbr_usage.csv`: créditos (1 por requisição). Tetos: 600/dia, 40 mil/30 dias (plano Starter: 50 mil/mês).

Segredo: `ODDS_API_NET_KEY` (cabeçalho `X-API-Key`). Nada daqui entra no motor.

## Odd mínima ajustada pelo mercado (registro paralelo, 12/12)

- Chance do mercado, nesta ordem (método gravado em `fonte_chance_mercado`):
  1. `betano`: a Betano tem os dois lados na linha exata, (1 ÷ odd do lado) ÷ (1 ÷ odd do Over + 1 ÷ odd do Under);
  2. `sgo_consenso`: consenso da SportsGameOdds na mesma linha, com os dois lados;
  3. `betano_degrau_margem_principal` (só Over, degraus): (1 ÷ odd do degrau) ÷ (soma das probabilidades da linha principal da Betano
     do mesmo jogador e mercado) — Eduardo 12/12; a auditoria separa este método para ver se a margem estimada distorce o resultado;
  4. senão, vazia (a chance ajustada fica vazia).
- Chance ajustada = 0,5 × chance do motor + 0,5 × chance do mercado (`AJ_PESO`). Odd mínima ajustada = 1 ÷ chance ajustada, com piso de 1,30 (`AJ_PISO`).
- Registro em cada degrau do ODDSBR_COMPARA (`chance_mercado`, `chance_ajustada`, `odd_min_ajustada`, `passaria_ajustada`) e em
  `ops/selecoes_preco_br.csv` (com `retorno_ajustada`). Na página (objeto D do ENXUTO), cada aposta ganha `chance_ajustada`
  (em %, como `prob`) e `odd_min_ajustada` (texto, como `odd`). A seleção oficial NÃO muda.
- A auditoria compara as três versões (Betano/bet365 com a odd do motor, SportsGameOdds, odd ajustada): acerto, esperado,
  real − esperado e retorno. O peso só é revisto depois de ~2 semanas.
