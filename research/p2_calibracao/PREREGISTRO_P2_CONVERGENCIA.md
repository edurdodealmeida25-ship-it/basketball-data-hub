# P2-C — Convergência e acerto das seleções (adendo ao pré-registro da P2, 09/12/2026)

Aprovado por Eduardo em 09/12/2026 20:18Z como **hipótese prioritária, não conclusão**. Registrado antes de qualquer rodada prospectiva (a primeira elegível é 10/12).

**O que NÃO muda:** a regra de convergência (`ops/matchup_detail.classify`), as seleções, o cartão, o motor e a P2 original (métrica primária ΔBrier, k = 0,21). Nenhum critério abaixo pode ser ajustado depois de conhecidos os resultados prospectivos. Os parâmetros estão congelados em `p2_convergencia_params.json`; o código é `p2_convergencia.py`.

## 1. Origem (exploratório; não decide)
Nas linhas do próprio motor com chance de 55–67% (universo M3, 03–07/12):
- com convergência: 34,3% de acerto (n 35);
- sem convergência: 64,8% (n 1.257);
- diferença de −30,6 p.p. (IC90 por jogo de −42,9 a −15,6).

Esses dados já foram vistos e só entram na saída `--exploratorio`.

## 2. Hipótese H-P2c
Nas mesmas linhas, controlando mercado, lado e faixa de chance, as linhas que a regra vigente marca como convergência (forte ou moderada, com a direção igual ao lado da linha) acertam menos que as demais.

## 3. Dados
- **Rodadas prospectivas:** de 10/12 a 19/12 (data de Nova York); leitura em 20/12. Só registros gravados antes do início de cada jogo (última edição T-60/T-30 anterior ao início). Reconstruções (`kind` reconstruído) ficam fora.
- **Universo principal:** `ops/sombra_m_avaliacao.csv`, escopo `universo_m3`, unido à classificação `reports/<d>/*_(T60|T30)_CLASSES_*.csv` por data, jogador e métrica.
- **Linha da casa:** `PRELIMINAR_MERCADO_MANHA` com a classificação da manhã, resultado de `ledger/<d>.csv` e média da temporada de `sombra_m_avaliacao`.
- **Condição operacional:** o universo M3 e as classificações precisam continuar sendo gravados até 19/12. A consolidação das rotinas preserva isso, porque o M3 virou o indicador de calibração.

## 4. Métrica primária (única que decide)
- **Diferença:** acerto com convergência menos acerto sem convergência, estratificada por mercado × lado × faixa de chance (55–59, 59–63, 63–67%), com pesos de Mantel-Haenszel.
- **Intervalo:** IC90 por bootstrap agrupado por **jogo** (4.000 reamostragens, semente 20261209).
- **Sensibilidade:** bootstrap agrupado por rodada (com pelo menos 5 rodadas) e por jogador.

| Resultado em 20/12 | Leitura |
|---|---|
| Menos de 40 linhas com convergência, ou menos de 7 rodadas | **Inconclusivo** (amostra insuficiente) |
| Diferença ≤ −10 p.p. e IC90 inteiro abaixo de 0 | Confirmada |
| IC90 acima de −5 p.p., ou IC com zero e efeito menor que 5 p.p. | Refutada / efeito pequeno |
| Outros casos | Inconclusivo |

A confirmação **não muda a regra automaticamente**. Ela autoriza apenas propor a Eduardo um teste em paralelo, só na auditoria.

## 5. Análises secundárias (descritivas; não decidem; muitos recortes)
- **S1, componentes e quantidade:** acerto por indicador a favor do lado (forma recente I, concessão do adversário A, coerência da projeção Mo) e pelo número de indicadores (0 a 3). Inclinação logística por indicador a mais, controlando mercado, lado, faixa e chance.
- **S2, retirada individual:** a diferença estratificada da regra vigente comparada com as variantes sem I, sem A e sem a exigência de coerência. Mede o ganho ou a perda incremental de cada componente.
- **S3, independência:** correlação de Spearman entre a pontuação individual, a do adversário, a força combinada e a chance; coeficientes de I e A isolados e juntos.
- **S4, concentração:** por mercado, lado, faixa e jogadores repetidos.
- **S5, selecionados × não selecionados na linha da casa:** logística do acerto em função de mercado, lado, faixa, probabilidade da casa (logit) e distância da linha à mediana do motor, mais a marca de convergência ou de seleção.
- **S6, referências:** Brier do motor contra o da casa sem margem; retorno no preço da casa; lado da média da temporada.

## 6. Dependência e multiplicidade
- **Unidade:** data × jogador × métrica × lado. O mesmo jogador pode ter Over e Under em linhas diferentes. Por isso o agrupamento é por jogo, com sensibilidade por jogador e por rodada.
- **Multiplicidade:** só a primária decide. Nas secundárias são mais de 20 recortes, e qualquer um com IC fora de zero é candidato a hipótese nova, nunca conclusão.

## 7. Saída
`research/p2_calibracao/out/P2C_prospectivo_ate_<d>.md` e o CSV do universo. A leitura entra na auditoria do Motor BDH em 20/12.

## 8. Verificações de integridade (09/12, 21:29Z, antes da 1ª rodada prospectiva; hipóteses e réguas inalteradas)
Pedidas por Eduardo após a auditoria do ChatGPT. São implementadas em `p2_convergencia.py` e impressas na seção "Integridade" de cada saída.
- **Reconstruções:** uma classificação só entra se o seu `projection_run_id` corresponder ao `run_id` de um `manifest.json` em `records/prospective/<d>/`, com `mode` prospectivo e a mesma data. Reconstruções não gravam ali. Arquivos marcados "RECONSTRU" também saem. Em 03–08/12: 0 descartes.
- **Correspondência:** a união usa data, evento (game_id), jogador, métrica e edição (mesmo `mode`). A classificação precisa ter sido gravada até 5 minutos depois do registro M3 da mesma execução e antes do início. O registro M3 vale na última gravação pré-jogo por evento, jogador, métrica e lado. Jogadores sem classificação do confronto (≈ 1/3 das linhas M3) ficam fora do universo, porque não podem ter convergência.
- **Devoluções:** um resultado igual à linha é excluído e contado, no M3 e na linha da casa (Brier e retorno). Em 03–08/12: 0, porque todas as linhas terminam em ,5.
- **Seleções:** são casadas por evento, jogador, métrica, lado e **linha**.
- **Cobertura:** cada etapa da união imprime quantas linhas entram e quantas saem.
