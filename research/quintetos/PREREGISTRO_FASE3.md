# Pré-registro da fase 3: distribuição de responsabilidades por formação (CONGELADO)

Versão Q-fase3-1, congelada em 06/12/2026 antes de qualquer resultado da fase 3. Parâmetros em `fase3/params_fase3.json`.

Autorização: o Eduardo aprovou a base revisada e a execução da fase 3 em 06/12/2026 às 16:55Z, condicionadas a 10 ajustes,
todos incorporados abaixo (seção "Ajustes do Eduardo"). O rascunho anterior fica preservado em `PREREGISTRO_FASE3_RASCUNHO.md`.

É só pesquisa. Nada aqui altera V3, V7.1, E1, P2, sombras, livro prospectivo, workflows da operação ou regras de seleção.
Nenhuma promoção ao motor e nenhuma sombra nova estão autorizadas.

## Pergunta
Saber quem divide a quadra com quem melhora a previsão de volume e produção individual (FGA, 3PA, FTA, pts, ast, reb, oreb, dreb)?
A comparação é com o que já explicam os minutos do E1, o quinteto inicial e a ausência no jogo inteiro.

## Dados, amostras e exclusões
- A base é a dos quintetos/stints da revisão 1. Pontos pelo valor de cada evento. FGA/3PA individuais pela regra oficial dos heaves a partir de 2025-26.
- Os alvos (o realizado) vêm do box oficial da NBA. Os atletas da ESPN são casados ao `player_id` pelo vetor do box ESPN, com mapa por maioria (como nos portões).
- **Destinação:**
  - DESENV = 2023-24 (com exclusão) + 2024-25.
  - VALID = 2025-26: veredito retrospectivo.
  - 2026-27 = exploratória restrita. Já foi explorada no E1, nunca decide e é reportada à parte, com as restrições do G5.
  - Confirmação = só prospectiva, em rodadas futuras.
- **Exclusão predefinida de 2023-24: 9 jogos.**
  - É a união dos jogos com placar divergente em algum dos dois métodos de pontos.
  - O placar corrido (pré-registrado) falha em 3: 401585363, 401585461 e 401585735.
  - O valor de cada evento (revisão 1) falha em 7: 401584717, 401585363, 401585387, 401585411, 401585412, 401585413 e 401616465.
  - Um jogo é comum aos dois (401585363), e 3 + 7 − 1 = 9.
  - Lista final: 401584717, 401585363, 401585387, 401585411, 401585412, 401585413, 401585461, 401585735, 401616465.
- **Mesma regra nas outras temporadas.** Saem os jogos com placar divergente em qualquer método e os times-jogo com algum período inválido. A lista vai no relatório.
- **Preservação.** Os portões originais, os resultados das rodadas anteriores e as limitações da fonte (`out/original_1a_rodada`, `out/original`, `out/revisado`) não são alterados. A fase 3 só lê a base.
- **Garbage time (proxy).** Stints do 4º período ou da prorrogação que começam com margem ≥ 25 (12–9 min restantes), ≥ 20 (9–6) ou ≥ 10 (< 6). Ficam fora da estimação das taxas e entram na avaliação, porque o alvo é o total do jogo.

## Camadas de informação (ajuste 10)
| Camada | Minutos | Disponibilidade dos companheiros | Quinteto inicial | Natureza |
|---|---|---|---|---|
| A — teto retrospectivo | realizados | realizada | realizado | explicativa; mede só a informação de distribuição |
| B — T-30 por aproximação (principal) | E1 congelado (V3 + titularidade) | realizada (como aproximação da conhecida no T-30) | realizado (como aproximação do confirmado) | retrospectiva; depende da hipótese de que a escalação confirmada é igual à realizada |
| C — pré-jogo estrito | V3 | quem jogou o jogo anterior do time | o do jogo anterior | só usa informação anterior ao dia; é a única capacidade pré-jogo demonstrável com histórico |

A capacidade preditiva antes do jogo só fica demonstrada de fato com confirmação prospectiva.
A camada B é o desenho do pré-registro ("× minutos do E1"). A e C são reportadas à parte e nunca se somam.

## Informação anterior ao jogo (ajuste 6)
Tudo que entra numa previsão vem só dos jogos anteriores da mesma temporada, em ordem de data:
- taxas, fatias e papéis;
- escolha dos companheiros-chave;
- sobreposições de minutos;
- células com/sem e quinteto inicial.

Do jogo previsto entram apenas os minutos de cada camada, a disponibilidade e o quinteto da camada.

Os papéis do Q4 (descritivo de estabilidade) usam a temporada inteira porque não são previsão. Eles nunca alimentam as previsões.

## Medidas em quadra (derivadas, sem tracking)
- Taxa por minuto em quadra de cada estatística, por stint.
- Uso ≈ (FGA + 0,44·FTA + TOV) do jogador sobre o do time em quadra.
- Fatias de FGA, ast e reb.
- Fatia de rebote = reb do jogador / todos os rebotes do jogo com ele em quadra (inclui os de equipe e os do adversário).
- Assistência potencial e tracking não existem na fonte.

## Candidato C1 (todos os parâmetros fixados antes, nada ajustado no VALID; ajuste 5)
- **Companheiros-chave de i para a estatística s.**
  - São os 2 companheiros com maior total de s na temporada até o jogo anterior.
  - Cada um precisa de ≥ 5 jogos e ≥ 150 min pelo time.
  - O critério é fixo, mas os nomes mudam ao longo da temporada porque só usam o passado.
- **Células conjuntas (ajuste 7: sem somar efeitos).**
  - Há 4 células: com X1 e X2, só com X1, só com X2, sem nenhum dos dois.
  - Cada célula tem taxa por minuto de i a partir dos stints anteriores, sem garbage.
  - Encolhimento empírico-Bayes para a taxa geral de i nos stints, com k = 300 min. A taxa geral é encolhida para a da temporada anterior, ou para a média da liga se não houver.
- **Peso de cada célula pela disponibilidade da camada.**
  - Ambos presentes: fração dos minutos de i em cada célula nos jogos anteriores em que os três jogaram. Se houver < 150 min nesses jogos, usa-se o produto das sobreposições marginais, e o fallback fica contado.
  - Um ausente: fração marginal com o outro.
  - Ambos ausentes: célula "sem nenhum".
- **Produção** = taxa combinada × minutos da camada.
- **Investigação do ajuste 7 (reportada, não decide):**
  - C1-aditivo, com a soma dos dois efeitos marginais;
  - número de casos com os dois ausentes;
  - minutos por célula e frequência do fallback;
  - correlação entre as ausências de X1 e X2.
- **C0 (controle de mecanismo)** é a mesma máquina sem companheiros: taxa geral dos stints sem garbage, encolhida. C1 − C0 isola o efeito dos companheiros, separando-o do efeito de excluir garbage e de encolher.

## Referências (preservadas, ajuste 3)
- **R0:** V7.1 reconstruído como no E1, com regressão v3 + decomp ajustada no DESENV para o VALID e no DESENV+VALID para 2026-27. Só para pts, reb e ast.
- **R1:** taxa da temporada até o jogo anterior (box NBA) × minutos da camada. É a referência "E1" do pré-registro.
- **R2:** com/sem por jogo inteiro, nas mesmas células de disponibilidade de X1/X2 em nível de jogo, encolhida para R1 com k = 300 min.
- **R3:** taxa de i nos jogos anteriores com o MESMO quinteto inicial do jogo (os 5 titulares idênticos), encolhida para R1 com k = 300 min.
- **R4:** fatia da temporada de i em quadra × volume por minuto do time × minutos.

## Hipóteses e critérios (ordem fixa: Q4, Q1, Q2, Q3, Q0)
| Id | Teste | Passa se |
|---|---|---|
| Q4 geral | Correlação split-half (jogos pares × ímpares) de Δfatia = fatia com X − fatia sem X, para duplas com ≥ 150 min em cada célula em cada metade. Fatias de FGA, uso, ast e reb | r ≥ 0,5 no DESENV e no VALID |
| Q4-perfis | O mesmo teste em 3 perfis fixos (papéis entre jogadores com ≥ 500 min no time-temporada). (a) 2º em fatia de ast × 1º em ast (fatia de ast). (b) 2º em uso × 1º em uso (fatia de uso e de FGA). (c) os 2 maiores em fatia de reb, nos dois sentidos (fatia de reb) | r ≥ 0,5 no perfil, no DESENV e no VALID, com o recorte fixo |
| Q1 arremessos | C1 × R1 e × R2 em FGA (primária), 3PA, FTA e pts, na camada B | ganho de MAE ≥ 1% sobre R1 e sobre R2, IC 95% (bootstrap por data) abaixo de 0 no VALID, Holm nas 3 primárias |
| Q2 criação | o mesmo, em ast | idem |
| Q3 rebotes | o mesmo, em reb (primária), oreb e dreb | idem |
| Q0 controle | média do ganho % de C1 sobre R1 em pts, fga, ast e reb (camada B) | ≥ 1% com IC abaixo de 0 |

- **R3 (ajuste 4)**, sempre reportado:
  - C1 × R3 com os minutos do E1 em todas as métricas;
  - a combinação w·C1 + (1−w)·R3, com w fixado no DESENV pela grade dos parâmetros.
  - Os stints só "acrescentam além do quinteto inicial e dos minutos do E1" se C1 vencer R3 e a combinação vencer R3 no VALID, com IC abaixo de 0.
- **Ajuste 8.** Q0 abaixo de 1% NÃO arquiva hipóteses específicas. Os perfis e contextos abaixo são avaliados à parte, cada um com C1 × R1 na métrica primária ligada a ele, numa família com Holm.
  - Contextos: (1) configuração mudou: algum companheiro-chave com disponibilidade diferente da maioria dos últimos 5 jogos de i; (2) promovidos (|Δtitularidade| ≥ 0,6 para cima); (3) rebaixados. Cada um nas 3 primárias = 9 testes.
  - Perfis: (a) ast, (b) fga, (c) reb, nos jogadores do perfil = 3 testes.
  - Família de 12 com Holm. Passa com ganho ≥ 1% e IC abaixo de 0 após Holm no VALID.
- **R0:** só informação; o V7.1 é um motor completo e não decide a hipótese.
- **Arquivamento:** baixa estabilidade geral em Q4 não arquiva nada sozinha.

## Sensibilidade (ajuste 9; reportada, não decide)
- (S1) Sem jogos apertados (margem final ≤ 5).
- (S2) Só jogos apertados.
- (S3) Sem jogos com prorrogação.
- (S4) A avaliação inclui os jogador-jogos dos times-jogo excluídos, com previsões feitas do histórico normal.
- (S5) O histórico usa os períodos válidos dos times-jogo excluídos.
- (S6) O histórico inclui o garbage time.

## Estabilidade e sustentabilidade
Os resultados vêm por temporada: 2023-24 e 2024-25 dentro do DESENV, VALID e 2026-27 exploratória. No VALID, também por metade da temporada.
Uma hipótese só é "aprovada" se o sinal se repetir nas duas temporadas do DESENV e no VALID.

## Veredito
- **Aprovada:** passa o critério no VALID com Holm e tem o mesmo sinal no DESENV.
- **Rejeitada:** ganho < 1% com IC que exclui ganho ≥ 1%, ou piora com IC acima de 0.
- **Inconclusiva:** demais casos.

Recomendação de validação prospectiva: só para componentes aprovados, ou inconclusivos com sinal consistente, e sempre como sombra a ser aprovada pelo Eduardo. Nenhuma está autorizada nesta fase.

## Ajustes do Eduardo (06/12/2026 16:55Z) e onde estão
1. **2023-24 menos os 9 jogos; 2024-25 DESENV; 2025-26 VALID; 2026-27 exploratória restrita:** seção "Dados".
2. **Portões, resultados anteriores, exclusões e limitações preservados:** seção "Dados" (só leitura).
3. **Q4, Q1, Q2, Q3 e Q0 com R0–R4:** "Hipóteses" e "Referências".
4. **Comparação específica com R3:** bloco R3 em "Hipóteses".
5. **Parâmetros, perfis e critérios de companheiros congelados no DESENV e sem ajuste após o VALID:** C1 e o arquivo de parâmetros. O único ajuste é w da combinação, feito no DESENV.
6. **Só informação anterior ao jogo:** seção própria.
7. **Sem soma automática de dois ausentes; dependência, sobreposição e amostra investigadas:** células conjuntas e investigação do C1.
8. **Q0 < 1% não arquiva perfis e contextos; multiplicidade respeitada:** família de 12 com Holm.
9. **Sensibilidade a jogos apertados, prorrogação e exclusões:** S1–S6.
10. **Retrospectivo × capacidade pré-jogo demonstrada:** camadas A/B/C.

## Registro de alterações (antes de abrir o VALID)
**Alteração 1 (06/12/2026, só com dados do DESENV 2023-24, antes de qualquer cálculo no VALID ou em 2026-27).**
A taxa dos stints exclui o garbage time, mas é multiplicada pelos minutos totais do jogo. No DESENV 2023-24, isso deixou o nível
do C0 3,8% acima do R1 em FGA (0,362 × 0,349 por minuto), um viés de nível que não tem relação com os companheiros.
- Variante C1× (e C1-aditivo×): o efeito dos companheiros entra como multiplicador sobre a taxa do R1, isto é, taxa R1 × (C1 ÷ C0).
  Assim o nível é o mesmo do R1 e só a informação de formação muda a previsão. C0× = R1 por construção.
- O C1 original, como pré-registrado, continua calculado e reportado lado a lado, com o mesmo critério. O veredito mostra os dois.
- Nenhum outro parâmetro (k, companheiros, sobreposição, garbage, critérios, contextos, perfis) mudou.
