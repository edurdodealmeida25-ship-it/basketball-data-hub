# Piloto de tracking — matriz de cobertura (09/12/2026)

Execuções no GitHub Actions desta branch (`bdh-tracking-piloto.yml`): runs 48361916578 (fase 1), 48363020364 (fase 1, sites), 48364785461 (fase 2).
Brutos: `research/tracking/out/PILOTO_*.json`, `MATRIZ_*.csv`, `FASE2_*.json`.

Legenda do estado: **anunciado** (a fonte diz que tem) · **acessível** (o endereço responde) · **coletado** (os números vieram na resposta) · **validado** (conferidos contra o box do BDH) · **bloqueado** (sem resposta ou proibido).
HTTP 200 não prova dado: só "coletado" e "validado" contam como disponibilidade estatística.

| Fonte | Acesso no piloto | Estado | Granularidade vista | Famílias vistas | Coleta automática gratuita | Restrição de uso |
|---|---|---|---|---|---|---|
| NBA Stats API (nba_api 1.12.0: LeagueDashPtStats, BoxScorePlayerTrackV3, ShotLocations, Hustle, Synergy…) | 3 consultas, timeout 30 s, 1 nova tentativa: ReadTimeout nas 3; o disjuntor marcou as outras 30 como não testadas | **bloqueado** a partir do Actions | não verificada | anunciado: assistências potenciais, chances de rebote, C&S, pull-up, drives, defesa, hustle, zonas | **Não** (sem resposta da API a partir do Actions; não contornamos) | Termos da NBA; sem contorno de bloqueio |
| NBA Stats (arquivo estático, mesmo host) | HTTP 200, JSON de escalações | acessível e coletado (já em uso na operação) | jogo × time | escalações | Sim (já usado) | — |
| NBA CDN liveData (box ao vivo) | HTTP 403 | **bloqueado** | — | — | Não | — |
| NBA House | robots: /tracking permitido, /api e /export proibidos. Páginas com tabela | **coletado** (amostra): Trae Young, últimos 10 jogos com Min, Ast, **Pot. ast**, Reb, **Reb ch.**, Touches, Drives, Passes, C&S 3PA, Defl. | jogador × jogo (≈ 10 jogos na página) | criação, rebotes, toques, drives, C&S, deflections | **Não**: os termos proíbem scraping ("We may suspend accounts used for… scraping, reselling our content") | Consulta manual, sem automação |
| CourtSketch | robots proíbe só /api; páginas com tabela (tracking-pbp, scoring_composition); statboard com botão de exportar | acessível; tabelas públicas | não confirmada por jogo | anunciado: criação, chances de rebote, zonas, finalizações, turnovers por tipo, hustle, defesa | Não confirmada: página de termos não encontrada (404); sem permissão expressa, não automatizamos | Exportação manual possível; pedir permissão antes de automatizar |
| Statyx Data Lab / API | Data Lab renderiza no navegador (sem tabela no HTML); API sem chave → 401 | anunciado; API **paga** | — | potenciais, zonas, tipos de jogada, defesa por zona | **Não**: termos proíbem scraping; licença pessoal, não comercial; API exige plano Pro (não contratado) | CSV manual do Data Lab, uso pessoal |
| BALLDONTLIE | API sem chave → 401 | anunciado; **pago** (GOAT) | — | tracking por jogo | Não (pago, não contratado) | — |
| ESPN play-by-play (já usada) | 8 datas novas buscadas no Actions, 0 falhas | **coletado e validado** (arremessos casados com o box pelo número de tentativas; 96,3% dos jogadores ESPN → NBA) | arremesso × jogo, com coordenada | zonas, rótulos da jogada (pull-up, infiltração, corte, rebote-arremesso) | **Sim** (cache incremental na manhã) | — |

## Conclusão do piloto
- Nenhuma fonte gratuita de **tracking** (assistências potenciais, chances de rebote, catch-and-shoot, drives, contestação, hustle) é automatizável hoje dentro das regras: a API do NBA Stats não responde a partir do Actions, NBA House e Statyx proíbem scraping, BALLDONTLIE e Statyx API são pagas, CourtSketch não tem termos publicados.
- O que entrou na operação: zonas e rótulos de jogada pelo play-by-play da ESPN (fonte já usada, validada contra o box).
- Recomendação para integração definitiva (decisão do Eduardo):
  1. **Sem custo, imediato**: importação padronizada de CSV exportado manualmente (Statyx Data Lab ou CourtSketch statboard), só para os casos aprofundados do dia. Exige confirmar se o uso pessoal cobre o BDH.
  2. **Pedir permissão por escrito** à NBA House ou ao CourtSketch para coleta de baixo volume (≈ 1 página por jogador aprofundado por dia).
  3. **Pago, com menor atrito técnico**: BALLDONTLIE GOAT ou Statyx Pro (US$ 24,99/mês). Não contratado.
- Assistências potenciais continuam como **indisponíveis** na INTEL; os proxies atuais (cestas dos companheiros em quadra) seguem rotulados como proxy.
