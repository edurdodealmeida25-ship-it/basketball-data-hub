# Redistribuição por desfalque com soma fechada (só auditoria)

Pedido do Eduardo de 12/12/2026. **Só auditoria por ~2 semanas** (com × sem ajuste, como a regra E1). Não muda projeção, chance,
seleção oficial, prévia, banca, stakes nem múltipla.

## O que já existia
- O V7.1 congelado (`challengers/features.redistribution`) já reparte os minutos e o volume de quem está **fora no boletim**, em
  proporção aos minutos e ao uso recentes dos companheiros. A chance oficial já inclui esse efeito.
- A leitura (`ops/leitura.py`, ponto da redistribuição) e a pós-escalação (`ops/pos_escalacao.py`, `com_sem`) somavam o efeito por
  cima. Isso é contagem dupla. As duas edições agora registram as **duas contagens** (`contagem_unica` em `leitura.json` e
  `pos_escalacao.json`; padrão `false` = comportamento anterior). A medição nas rodadas gravadas está em `research/contagem_unica/`.

## Método (`ops/desfalque.py`)
1. Parte livre do ausente = média dele por jogo (minutos, tentativas de 2, de 3, lances livres, assistências, rebotes) × fração
   dos últimos 10 jogos do time em que ele jogou (nos outros, a média dos companheiros já não o tinha).
2. Divisão nova entre os companheiros projetados:
   - histórico desta temporada: ganho de cada companheiro sem × com ele (só ganhos positivos);
   - rotação por posição (proxy pelo perfil por 36 min: armador, ala, pivô; sem posição oficial nem tracking);
   - peso do histórico = n_sem / (n_sem + 5), com mínimo de 3 jogos sem ele; abaixo disso, só a posição.
3. Ajuste = divisão nova − divisão proporcional que o motor já faz (ausência que o motor já conhecia; soma zero no time) ou a
   divisão inteira (ausência nova, ex.: inativo só na escalação; soma = parte livre do ausente). O time fica com 240 minutos e
   os mesmos arremessos; `soma_ajuste` no registro confere isso (0).
4. Médias: Δpontos = (Δ2PA + Δ3PA + 0,44 ΔLL) × pontos por tentativa do jogador; Δ3 = Δ3PA × % de 3; rebotes e assistências
   diretos. Assistências **reais** (sem fonte grátis de assistências potenciais), rotulado.
5. Chance: a distribuição do motor deslocada pelo Δ (mesmo método da pós-escalação).

## Onde aparece
- Pós-escalação: `ajuste_desfalque` nas escolhas afetadas (marca "escalação confirmada"); registro
  `reports/<d>/BDH_<d>_POSESC_DESFALQUE_<stamp>.json`. Substitui a redistribuição da edição na comparação (não soma).
- Prévia D+1: só quem está fora no **boletim da data** (marca "desfalque confirmado"); registro
  `reports/<data do jogo>/BDH_<d>_PREVIA_DESFALQUE_<stamp>.json` e o campo no item do `PREVIA_REGISTRO`.

Campo para o site:
```json
"ajuste_desfalque": {"saiu": "Keldon Johnson", "media_antes": 2.6, "media_depois": 3.1, "chance_antes": 0.41, "chance_depois": 0.47,
                     "minutos_delta": 1.8, "base": "9 jogos sem ele", "marca": "desfalque confirmado", "nota": "Só auditoria..."}
```

## Auditoria
Manhã: `python ops/desfalque.py auditar --day-dir records/reports/<D-1> --day <D-1> ... --ledger records/ops/desfalque_auditoria.csv`
→ `records/ops/<D-1>/desfalque_auditoria.json`: acerto, chance sem × com, Brier sem × com, erro da média sem × com, por camada.
Vale o último registro antes do início de cada jogo. Leitura depois de ~2 semanas; antes disso, descritivo.
