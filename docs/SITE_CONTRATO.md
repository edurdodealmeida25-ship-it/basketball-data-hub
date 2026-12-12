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
