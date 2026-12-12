# Edição pós-escalação (pedido de 11/12/2026, site FDH)

Código: `ops/pos_escalacao.py`; limiares: `ops/pos_escalacao.json`; testes: `ops/tests/test_pos_escalacao.py`.
Roda nas execuções T-60/T-30/T-15 depois da sombra E1, só se houver jogo por começar com escalação **Confirmed** da NBA.
Grava `reports/<d>/BDH_<d>_POSESC_ENXUTO_<carimbo>.html` (cópia da última página do dia com os recálculos; o site importa a
mais recente) e `BDH_<d>_POSESC_REGISTRO_<carimbo>.json` (registro pré-jogo para auditoria), com commit próprio imediato.

**Recálculo:** ausência confirmada → redistribuição pelos jogos sem o jogador (`leitura.com_sem`, n_jogos); titular novo →
média dele como titular na temporada (cache ESPN de titulares do E1), encolhida para o E1; titular habitual no banco → minutos
do E1; dúvida que joga → projeção normal. Produção pela taxa por minuto do V3; chance pela escada do motor deslocada (aproximação).

**Efeito em cada seleção:** saiu (fora ou deixa de passar: chance ≥ 55%, odd ≥ 1,30, odd × chance ≥ 1), inverte (lado oposto
≥ 55%), reforça / enfraquece (± 2 p.p.), neutro. Seleção nova por escalação: passa agora e não passava, na linha principal de uma
casa (coleta ≤ 90 min), até 3 por jogo.

**O que NÃO muda:** SELECOES, banca, stakes, múltipla, V3/V7.1. A seleção oficial do dia é a da última edição pré-escalação.
Sem marcação individual (sem tracking): só defesa por posição e zonas da ESPN, que já estão na página.

**Decisão do Eduardo (12/12): só informação e auditoria.** Seleção oficial, banca e stakes seguem a pré-escalação. Por ~2 semanas,
duas versões são registradas em paralelo (`jogadores` no POSESC_REGISTRO): recálculo completo e sem a regra do E1 (titular habitual
no banco mantém os minutos do V3). A página mostra a completa. Toda manhã, `python ops/pos_escalacao.py auditar` grava
`records/ops/posesc_auditoria.csv` e `records/ops/<d>/posesc_auditoria.json`: erro e viés de minutos e de projeção (normal × completo
× sem E1) e calibração das seleções por grupo (nova, reforça, enfraquece, saiu, inverte, neutro): acerto real × chance mostrada
depois do recálculo, com Brier da chance mostrada e da anterior.
