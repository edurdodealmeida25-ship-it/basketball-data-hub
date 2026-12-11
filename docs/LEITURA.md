# Leitura esportiva por aposta (pedido de 11/12/2026, site FDH)

Código: `ops/leitura.py`; limiares congelados: `ops/leitura.json`; testes: `ops/tests/test_leitura.py`.
Passo do workflow `bdh-game-reports.yml` logo depois do agente de mercado, sobre o ENXUTO da edição (objeto `D`, que o site FDH lê).

**O que muda na página:** cada aposta ganha `leitura` = `{forca, tese, fatores, contra, pontos, versao, origem, zonas?}`; com companheiro
relevante FORA, `redist` (minutos, arremessos, projeção e chance recalculados) e uma frase no "por que"; cada jogo ganha `combinadas`
(pares do mesmo jogo com chance conjunta histórica) e até 3 candidatas por leitura (`origem: "leitura"`, odd real de uma casa e odd mínima).
Registro pré-jogo: `reports/<d>/BDH_<d>_<MODO>_LEITURA_<carimbo>.json`. Jogo iniciado mantém a leitura da última edição anterior ao início.

**O que NÃO muda:** V3, V7.1, chance oficial (`prob`), seleção, banca, stakes, múltipla oficial (uma perna por jogo, independência mantida).
A redistribuição informa `mudaria_selecao`, mas a seleção oficial segue a regra congelada.

**Força (regras):** pontos somados de sustentação do motor, L10, H2H, defesa em camadas (top 10), folga da projeção, defesas parecidas,
redistribuição, handicap (placar elástico), ritmo esperado e zonas (proxy ESPN). forte ≥ 4, moderada ≥ 2. Dúvida do próprio jogador no
boletim ou redistribuição que derrubaria o corte limitam a moderada.

**Redistribuição:** média sem × com o companheiro na temporada, encolhida por n_sem/(n_sem+5) e aplicada só na fração dos últimos 10 jogos
do jogador em que o companheiro jogou (a forma recente já absorveu o resto). Vários fora = soma (pode superestimar). Descritivo, não causal.

**Combinadas:** lift = frequência conjunta ÷ produto das frequências nos jogos juntos (2 temporadas), encolhido por n/(n+20), mínimo de
8 jogos juntos; chance conjunta = chance do motor A × chance B × lift, dentro dos limites de Fréchet. Só simulação.

**Dados táticos:** só fontes gratuitas. Zonas e rótulos de jogada vêm do texto/coordenada do play-by-play da ESPN (INTEL-1.2): proxy,
não tracking. Tipo de jogada (pick-and-roll, isolação etc.) por defesa não tem fonte gratuita utilizável: fica de fora.

**Site FDH:** o conversor `bdh_nba.py` (repositório do publicador) precisa repassar os campos novos; patch em
`research/leitura_demo/fdh_bdh_nba_leitura.patch`. O site já lê `a.leitura`.

**Auditoria (condição do OK de 11/12):** toda manhã, `python ops/leitura.py auditar` confere a última leitura pré-jogo da rodada anterior
e grava `records/ops/leitura_auditoria.csv` (por acréscimo) e `records/ops/<d>/leitura_auditoria.json`: acerto por força
(forte / moderada / fraca) e por origem (motor / leitura), e combinadas com Brier conjunta × independente. Combinadas seguem só em
simulação até algumas semanas de auditoria.
