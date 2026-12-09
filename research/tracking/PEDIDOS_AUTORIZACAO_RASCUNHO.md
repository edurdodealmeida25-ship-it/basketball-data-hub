# Pedidos de autorização de acesso a dados de tracking (RASCUNHOS, NÃO ENVIADOS)

Preparados em 09/12/2026 para revisão do Eduardo. Nenhum contato foi feito e nenhuma coleta automatizada foi realizada nessas fontes.
Preencher antes de enviar: nome, e-mail de contato e, se quiser, o link do repositório (é privado; não precisa mandar).
Canal sugerido: formulário/e-mail de contato indicado em cada site (NBA House: página de contato ou suporte; CourtSketch: página "About").

---

## 1. NBA House (nbahouse.net), em inglês

**Subject:** Permission request: low-volume automated access to player tracking tables (personal sports-analytics project)

Hello NBA House team,

My name is [NOME]. I run a small personal sports-analytics project for the NBA called Basketball Data Hub (BDH). It studies how matchups, rotations and game script affect each player's opportunities (minutes, touches, shot attempts, rebound chances, potential assists) and audits its own pre-game readings after each game. It also compares those readings with sportsbook player-prop lines, for my own personal research. It is a non-public, internal tool: no public website, no app, no tips service, no resale and no redistribution of your data.

Your per-game tracking tables (potential assists, rebound chances, touches, drives, passes, catch-and-shoot 3PA, deflections) are exactly the information we lack. Your Terms mention scraping, so before doing anything automated we would like your permission or your preferred way of accessing this data.

What we would need:
- Volume: about 30–60 player pages per day on game days (only the players analysed that day), at most 1 request every few seconds, outside peak hours if you prefer. A clear User-Agent and a contact address on every request.
- Storage: we would keep the values in our private archive to audit past readings (historical storage, internal use only). We would credit NBA House as the source internally.
- No reselling, no republishing, no public display.

Questions:
1. Do you allow this kind of low-volume automated access? Under what conditions?
2. Do you offer an official API, a data feed or a structured export (CSV/JSON) of the per-game tracking tables?
3. If it is a paid or commercial arrangement, what are the conditions and prices (volume limits, historical seasons, update time after games)?
4. Which seasons are available per game, and when are tables updated after a game ends?

If you prefer that we do not automate anything, we will respect that and only consult the site manually.

Thank you,
[NOME]
[E-MAIL]

---

## 2. CourtSketch (courtsketch.com), em inglês

**Subject:** Question about data access, terms of use and structured exports (personal NBA analytics project)

Hello CourtSketch team,

My name is [NOME]. I run a small personal NBA analytics project called Basketball Data Hub (BDH). It studies how matchups, rotations and game script change each player's opportunities and audits its own pre-game readings after each game. It also compares those readings with sportsbook player-prop lines, for my own personal research. It is internal only: no public site, no app, no tips service, no resale and no redistribution.

Your tracking and play-by-play pages and the Statboard export look very useful for us (creation, rebound chances, shot zones, finishing types, turnovers by type, hustle, defense). We could not find a Terms of Use page (courtsketch.com/terms returns 404), so before automating anything we would like to ask for your permission and your preferred way of access.

What we would need:
- Volume: about 30–60 player or team views per game day (only the cases analysed that day), at most 1 request every few seconds, with a clear User-Agent and contact address. We would not touch /api/ (your robots.txt disallows it) unless you authorise it.
- Storage: keep the values in our private archive for historical audit; internal use only; CourtSketch credited as the source.

Questions:
1. Do you allow low-volume automated access to the public tables or the Statboard export? Under what conditions?
2. Do you have an official API or a structured export (CSV/JSON) per player and per game? Which fields are per game versus season-only?
3. Are there commercial or paid conditions for this use (limits, prices, historical seasons, update time after games)?
4. Do you have Terms of Use we should follow?

If you prefer manual use only, we will respect that.

Thank you,
[NOME]
[E-MAIL]

---

## Versão curta em português (para referência do Eduardo)

Os dois pedidos dizem a mesma coisa: o BDH é um projeto pessoal de análise da NBA que também compara as leituras com as linhas das casas (dito com transparência), uso interno, sem site público, revenda ou redistribuição. Queremos acesso automatizado de baixo volume (30 a 60 consultas por dia de jogo, uma a cada poucos segundos, identificadas) e guardar o histórico para auditoria. Perguntamos se permitem, se existe API oficial ou exportação estruturada, quais as condições comerciais, quais temporadas e com que atraso os dados saem. Se a resposta for "só manual", respeitamos.
