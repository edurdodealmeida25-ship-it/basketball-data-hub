# Agente de mercado + agente de banca, versão portátil (NBA e NFL)

Versão 0.1, 04/12/2026. É a mesma lógica dos agentes do FDH (PR 40 e PR 41), sem StatsHub e sem nada de futebol.
Só usa Python padrão (3.9 ou mais novo), sem instalar pacote nenhum.

## O que ele faz

1. **Captura as odds** da sua API (abertura na véspera e fechamento perto do jogo) e guarda cada captura.
2. **Lê o mercado** para cada aposta sugerida pelo seu projeto: chance justa sem margem (Pinnacle, depois Betfair Exchange, depois a média das casas), odd justa, se a nossa odd bate essa odd justa, para onde a linha andou e um selo: *mercado concorda*, *neutro* ou *mercado contra*.
3. **Mede o CLV** no dia seguinte: odd de entrada × chance justa no fechamento − 1. Se a linha andou (ex.: total 227,5 virou 230,5), mostra o CLV em **pontos**.
4. **Banca** (opcional): mistura a chance do modelo (40%) com a do mercado (60%), corta o que não tem valor de pelo menos 2%, define a stake por Kelly ¼ (teto de 2 u) e aplica limites por jogo e por dia. Múltiplas com pernas do mesmo jogo são cortadas, porque as pernas são correlacionadas.

Mercados prontos: moneyline, spread, total, total por equipe e props de jogador (pontos, rebotes, assistências, cestas de 3, PRA… na NBA; jardas de passe, corrida e recepção, recepções… na NFL). A lista fica em `config/esportes.json`.

## Fontes de odds já prontas

| Fonte | Variável da chave | Observação |
|---|---|---|
| The Odds API | `THE_ODDS_API_KEY` | 1 chamada traz todos os jogos do esporte. Custo testado: 3 créditos (moneyline, spread e total). Props custam por jogo. |
| OddsPapi | `ODDSPAPI_KEY` | 1 chamada por jogo, no máximo 3 casas. O plano grátis (250 consultas por mês) aperta com 10 jogos por noite. |
| Arquivo | nenhuma | Lê odds já convertidas, para quando o projeto busca as odds por conta própria. |
| Outra API | a dela | Use `agente_mercado/fontes/modelo_fonte.py`. O Claude do projeto escreve o adaptador (o prompt abaixo já pede isso). |

As duas primeiras foram testadas hoje com jogos reais da NBA e da NFL. Os exemplos estão em `exemplos/`.

## Passo a passo (o que você faz)

1. **Baixe o zip** `agente_mercado_portatil.zip`.
2. **Abra o projeto de NBA** no Claude e **anexe o zip** numa mensagem do chat do projeto.
3. **Na mesma mensagem, cole o prompt** do arquivo `PROMPT_PARA_COLAR.md`. Troque `NBA` por `NFL` quando for fazer no outro projeto.
4. **Chave da API.** Se a API de odds de lá já funciona por uma conexão do projeto (sem chave no código), não precisa fazer nada. Se ela usa uma chave como segredo do ambiente, confira o nome da variável: `THE_ODDS_API_KEY` para a The Odds API e `ODDSPAPI_KEY` para a OddsPapi. Se o nome for outro, o Claude de lá ajusta.
5. **Aprove o PR** que o Claude de lá abrir. Ele vai colocar a pasta no repositório, ligar o agente na rotina e mostrar um teste.
6. **Repita no projeto de NFL** (passos 2 a 5).

Se preferir fazer à mão: descompacte e copie a pasta `agente_mercado_portatil/` para a raiz do repositório. Teste com `cd agente_mercado_portatil && python -m unittest discover -s testes -v`.

## Como fica a rotina lá (o prompt pede isso)

| Quando (Brasília) | Comando | Para quê |
|---|---|---|
| Véspera, junto da página do dia | `capturar` + `leitura` + `banca` | Abertura, leitura do mercado e seleção na página |
| Perto dos jogos (NBA: ~20h e ~22h30; NFL domingo: ~14h, ~17h30 e ~21h30; jogos de quinta e segunda: ~21h30) | `capturar --apostas ... --janela-min 90` | Fechamento. Não gasta crédito se nenhuma aposta começa na janela. |
| Manhã seguinte, na auditoria | `clv --registrar` + `avaliar` | CLV e ROI com e sem o filtro da banca |

**Créditos da The Odds API:** cada captura custa cerca de 3 créditos por esporte. Com 4 capturas por dia são uns 360 créditos por mês para um esporte só. No plano grátis de 500 créditos, os dois esportes juntos não cabem. Use `--janela-min` e deixe as props só para os jogos com aposta de prop.

## Regras que valem igual ao FDH

- É **experimental**. Não muda o modelo nem as projeções, só acrescenta uma camada de leitura ao lado.
- Os limiares da banca (`config/banca.json`) são **provisórios**. Os definitivos só saem depois de mais ou menos 1 semana de CLV medido em cada esporte.
- CLV é o primeiro sinal, antes do ROI: CLV médio positivo numa amostra grande indica que a gente está pegando preço melhor que o fechamento.
- `prob_por_ponto` (CLV aproximado quando a linha muda) vem **desligado**. Só ligue com uma estimativa medida no próprio esporte. Na NFL, os números-chave 3 e 7 deixam essa conta enganosa.

## Formato das apostas (o que o projeto de lá precisa exportar)

JSON (uma lista) ou JSONL, uma aposta por linha:

```json
{"id": "2026-12-05|ATL-PHI|total|over|227.5",
 "mandante": "Atlanta Hawks", "visitante": "Philadelphia 76ers", "inicio_utc": "2026-12-05T00:10:00Z",
 "mercado": "total", "selecao": "over", "linha": 227.5,
 "odd": 1.95, "casa": "draftkings", "registrado_em_utc": "2026-12-04T14:20:00Z",
 "chance_modelo": 0.56}
```

- `mercado`: `moneyline`, `spread`, `total`, `team_total_home`, `team_total_away` ou `prop:<tipo>` (ex.: `prop:pontos`, junto com `"jogador": "Joel Embiid"`).
- `selecao`: `over`/`under` (também aceita `mais`/`menos`), `home`/`away`, ou o nome do time.
- `linha` do spread vem do ponto de vista da seleção: visitante −1,5 é `"selecao": "away", "linha": -1.5`.
- Sem `odd`, a aposta é tratada como linha estimada e fica **condicional**: só entra se a casa pagar a odd mínima indicada.
- `registrado_em_utc` é a hora em que a aposta foi feita. Sem uma captura depois desse horário, não há CLV.
- Os nomes dos times podem vir diferentes da API ("Hawks" e "Atlanta Hawks" batem). O horário pode diferir em até 6 horas.

## Comandos

```bash
python -m agente_mercado capturar --esporte nba --fonte the_odds_api [--apostas apostas.json --janela-min 90]
python -m agente_mercado leitura  --esporte nba --apostas apostas.json --saida leitura.json --html leitura.html
python -m agente_mercado banca    --leitura leitura.json [--multiplas multiplas.json] --saida banca.json --html banca.html
python -m agente_mercado clv      --esporte nba --apostas apostas_de_ontem.json --data 2026-12-04 --registrar
python -m agente_mercado avaliar  --banca banca_de_ontem.json --resultados resultados.json --clv clv_2026-12-04.json
python -m agente_mercado acumulado --esporte nba
```

As capturas e os registros ficam em `dados/mercado/` (ou na pasta da variável `AGENTE_MERCADO_DIR`). Os arquivos `--html` são blocos prontos para encaixar na página do dia.
