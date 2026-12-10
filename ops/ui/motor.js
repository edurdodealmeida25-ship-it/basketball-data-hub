(async()=>{
// Motor BDH — plataforma de leitura da edição (Eduardo, 09/12). Só apresentação: lê o que a edição já gravou
// (dados do relatório enxuto, análise detalhada, banca, disponibilidade e mercado) e organiza em visão geral,
// dez seções por jogo e explorador de jogadores e mercados. Não recalcula projeções, chances, odds, stakes nem seleções.
// A página original da edição continua inteira na guia "Edição completa".
const $ = id => document.getElementById(id);
const E = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ok = x => x != null && x !== "" && isFinite(x);
const n1 = (x,d=1) => !ok(x) ? "–" : Number(x).toLocaleString("pt-BR",{minimumFractionDigits:d,maximumFractionDigits:d});
const n0 = x => n1(x,0);
const pc = x => !ok(x) ? "–" : Math.round(100*x)+"%";
const sg = (x,d=1) => !ok(x) ? "–" : (x>0?"+":"")+n1(x,d);
const od = x => !ok(x) ? "–" : n1(x,2);
const MK = {pts:"Pontos",reb:"Rebotes",ast:"Assistências",fg3m:"Cestas de 3",pr:"Pontos + rebotes",pa:"Pontos + assistências",ra:"Rebotes + assistências",pra:"Pontos + rebotes + assistências"};
const MK1 = {pts:"pontos",reb:"rebotes",ast:"assistências",fg3m:"cestas de 3",pr:"pts+reb",pa:"pts+ast",ra:"reb+ast",pra:"pts+reb+ast"};
const BASE = ["pts","reb","ast","fg3m"];
const STL = {available:"disponível",probable:"provável",questionable:"em dúvida",doubtful:"improvável",out:"fora"};
const SECS = ["Contexto esportivo","Identidade","Interação entre as equipes","Roteiro provável","Minutos, rotações e oportunidades",
  "Projeções e probabilidades","Inteligência de mercado","Oportunidades identificadas","Fundamentação das seleções","Riscos e ressalvas"];
const SHORT = ["Contexto","Identidade","Interação","Roteiro","Minutos","Projeções","Mercado","Oportunidades","Fundamentação","Riscos"];
// identidade das franquias: id oficial da NBA, nome, cor primária e secundária (só identidade; nunca sinal de confiança ou risco)
const TEAMS = {ATL:[1610612737,"Atlanta Hawks","#E03A3E","#C1D32F"],BOS:[1610612738,"Boston Celtics","#007A33","#BA9653"],BKN:[1610612751,"Brooklyn Nets","#000000","#A1A1A4"],
  CHA:[1610612766,"Charlotte Hornets","#1D1160","#00788C"],CHI:[1610612741,"Chicago Bulls","#CE1141","#000000"],CLE:[1610612739,"Cleveland Cavaliers","#860038","#FDBB30"],
  DAL:[1610612742,"Dallas Mavericks","#00538C","#B8C4CA"],DEN:[1610612743,"Denver Nuggets","#0E2240","#FEC524"],DET:[1610612765,"Detroit Pistons","#C8102E","#1D42BA"],
  GSW:[1610612744,"Golden State Warriors","#1D428A","#FFC72C"],HOU:[1610612745,"Houston Rockets","#CE1141","#C4CED4"],IND:[1610612754,"Indiana Pacers","#002D62","#FDBB30"],
  LAC:[1610612746,"LA Clippers","#C8102E","#1D428A"],LAL:[1610612747,"Los Angeles Lakers","#552583","#FDB927"],MEM:[1610612763,"Memphis Grizzlies","#5D76A9","#12173F"],
  MIA:[1610612748,"Miami Heat","#98002E","#F9A01B"],MIL:[1610612749,"Milwaukee Bucks","#00471B","#EEE1C6"],MIN:[1610612750,"Minnesota Timberwolves","#0C2340","#236192"],
  NOP:[1610612740,"New Orleans Pelicans","#0C2340","#C8102E"],NYK:[1610612752,"New York Knicks","#006BB6","#F58426"],OKC:[1610612760,"Oklahoma City Thunder","#007AC1","#EF3B24"],
  ORL:[1610612753,"Orlando Magic","#0077C0","#C4CED4"],PHI:[1610612755,"Philadelphia 76ers","#006BB6","#ED174C"],PHX:[1610612756,"Phoenix Suns","#1D1160","#E56020"],
  POR:[1610612757,"Portland Trail Blazers","#E03A3E","#000000"],SAC:[1610612758,"Sacramento Kings","#5A2D81","#63727A"],SAS:[1610612759,"San Antonio Spurs","#000000","#C4CED4"],
  TOR:[1610612761,"Toronto Raptors","#CE1141","#000000"],UTA:[1610612762,"Utah Jazz","#002B5C","#F9A01B"],WAS:[1610612764,"Washington Wizards","#002B5C","#E31837"]};
const tname = ab => (TEAMS[ab]||[0,ab])[1];
const c1 = ab => (TEAMS[ab]||[])[2] || "#555", c2 = ab => (TEAMS[ab]||[])[3] || "#999";
const tv = ab => `--tc:${c1(ab)};--tc2:${c2(ab)}`;
// escudo oficial servido pelo CDN público da NBA no navegador de quem abre a página (nada é copiado nem guardado);
// sem conexão, fica o monograma nas cores da franquia
// escudos oficiais carregados do CDN da NBA no navegador (Eduardo 09/12 23:48Z); monograma nas cores só se o carregamento falhar. Nada é guardado.
const logo = (ab, cls="") => `<span class="mb-logo ${cls}" style="${tv(ab)}" title="${E(tname(ab))}">${TEAMS[ab]?`<img alt="${E(ab)}" loading="lazy" src="https://cdn.nba.com/logos/nba/${TEAMS[ab][0]}/global/L/logo.svg" onerror="this.parentNode.classList.add('nol');this.remove()">`:""}<i>${E(ab)}</i></span>`;
const FOTOS = false;  // fotos dos jogadores desligadas (Eduardo 09/12: só escudos; sem autorização expressa para as fotos). Iniciais nas cores da equipe.
const ini = n => String(n||"").split(/\s+/).filter(w => /^[A-Za-zÀ-ÿ]/.test(w)).map(w => w[0]).slice(0,2).join("").toUpperCase();
const face = (pid, n, ab, cls="") => { const has = FOTOS && ok(pid) && Number(pid) > 0;
  return `<span class="mb-face ${cls}${has ? "" : " nol"}" style="${tv(ab)}">${has ? `<img alt="" loading="lazy" src="https://cdn.nba.com/headshots/nba/latest/260x190/${Number(pid)}.png" onerror="this.parentNode.classList.add('nol');this.remove()">` : ""}<i>${E(ini(n))}</i></span>`; };
// posição já gravada ("Nº que mais/menos cede", de 30) -> cor do mapa de calor. Laranja = cede mais, azul = cede menos. Não é confiança nem risco.
const rpos = s => { const m = /(\d+)º que (mais|menos) cede/.exec(String(s||"")); return m ? (m[2] === "mais" ? +m[1] : 31 - +m[1]) : null; };
const heatBg = s => { const p = rpos(s); if (p == null) return ""; const t = (p - 15.5) / 14.5, a = (0.08 + 0.5 * Math.abs(t)).toFixed(3);
  return t < 0 ? `rgba(232,131,58,${a})` : `rgba(59,111,182,${a})`; };
const heatA = s => { const b = heatBg(s); return b ? ` class="mb-heat" style="background:${b}"` : ""; };
const tchip = ab => `<span class="mb-tchip" style="${tv(ab)}">${logo(ab,"xs")}${E(ab)}</span>`;
// barra horizontal só para comparar valores já gravados (escala = maior valor exibido); nunca representa chance
const hbar = (v, max, ab, lab="") => ok(v) && max > 0 ? `<span class="mb-hb" style="${tv(ab)}"><i style="width:${Math.max(2, Math.min(100, 100*v/max)).toFixed(1)}%"></i></span>${lab}` : lab;

// ------------------------------------------------------------------ nomenclatura única (só texto exibido)
const REN = [[/média V7\.1 \(([\d.,]+); V3 ([\d.,]+)\)/g,"média do Motor BDH ($1; projeção $2)"],[/motor congelado \(V3 \+ V7\.1\)/g,"Motor BDH"],[/\(V3 \+ V7\.1\)/g,"(Motor BDH)"],[/V3 \+ V7\.1/g,"Motor BDH"],[/V3\/V7\.1/g,"Motor BDH"],
  [/\bdo V7\.1\b/g,"do Motor BDH"],[/\bdo V3\b/g,"do Motor BDH"],[/\bV7\.1\b/g,"Motor BDH"],[/\bV3\b/g,"Motor BDH"],
  [/\s?INTEL-1\.\d\b/g,""],[/^Inteligência esportiva$/,"Análise detalhada do Motor BDH"],[/^Inteligência$/,"Análise detalhada"],
  [/chance média do modelo/g,"chance média do Motor BDH (não validada)"],[/a chance do modelo/g,"a chance do Motor BDH (não validada)"],
  [/^Múltipla$/,"Múltipla (simulação)"]];
const SKIP = new Set(["SCRIPT","STYLE","TEXTAREA","INPUT"]);
const ren = t => { for (const [a,b] of REN) t = t.replace(a,b); return t; };
function relabel(root){
  if (!root) return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {acceptNode: n => SKIP.has(n.parentNode && n.parentNode.nodeName) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT});
  const ns = []; while (w.nextNode()) ns.push(w.currentNode);
  for (const n of ns) { const t = ren(n.nodeValue); if (t !== n.nodeValue) n.nodeValue = t; }
  root.querySelectorAll && root.querySelectorAll("[title]").forEach(e => { const t = ren(e.title); if (t !== e.title) e.title = t; });
}

// ------------------------------------------------------------------ dados já gravados na página
const unz = async el => { const bin = Uint8Array.from(atob(el.textContent.trim()), c => c.charCodeAt(0));
  return JSON.parse(await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream("gzip"))).text()); };
let I = null, IX = null;
try { if ($("bdh-intel")) I = await unz($("bdh-intel")); } catch (e) { I = null; }
try { if ($("bdh-intel-motor")) IX = await unz($("bdh-intel-motor")); } catch (e) { IX = null; }
const SEM = !I || window.BDH_MOTOR_SEM_ANALISE;
const Q = (I && I.q) || {}, LOGC = (I && I.logcols) || [];
if (IX && IX.games && IX.games.length) I = Object.assign({}, I || {}, {games: [...((I && I.games) || []), ...IX.games]});
const D = window.BDH_D;
const PIDS = new Map(); [I, IX].forEach(J => ((J && J.games) || []).forEach(g => (g.players||[]).forEach(p => { if (!PIDS.has(p.n)) PIDS.set(p.n, p.pid); })));
const fc = (n, ab, cls="sm") => face(PIDS.get(n), n, ab, cls);
if (!D) { relabel(document.body); return; }
let B = [];
try { B = (JSON.parse(($("bdh-banca")||{}).textContent || "{}").apostas) || []; } catch (e) { B = []; }
const SX = new Map((D.search||[]).map(s => [s.n, s]));
const ig = gd => I && I.games ? I.games.find(g => g.an === gd.away && g.hn === gd.home) || null : null;
const side = s => /^over|^mais/i.test(String(s)) ? "Over" : "Under";
const sideTxt = s => side(s) === "Over" ? "Mais de" : "Menos de";
const bOf = (n, m, s, l) => B.find(b => b.n === n && b.m === m && side(b.s) === side(s) && Number(b.l) === Number(l));
const gameKey = gd => `${gd.away}@${gd.home}`;
const PICKS = D.games.flatMap(gd => (gd.picks||[]).map(p => Object.assign({}, p, {gd, b: bOf(p.n, p.m, p.side, p.line)})));
const isPick = (n, m) => PICKS.some(p => p.n === n && (!m || p.m === m));

// g.dl vem indexado pela equipe de QUEM ATACA: g.dl[tid] = camadas da defesa que tid enfrenta hoje (a do adversário).
// Conferido na edição de 08/12: g.dl[ATL].pts traz 106,1 por 100 posses = defesa de BOS. Nunca indexar pelo adversário.
const defFaced = (g, attackerTid, m) => { const L = g && g.dl ? g.dl[String(attackerTid)] : null; return m ? (L && L[m]) || null : L; };

// ------------------------------------------------------------------ peças de interface
const tbl = (hd, rows, cls="") => `<div class="mb-tw"><table class="mb-t ${cls}"><thead><tr>${hd.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
const tr = (cells, cls="", at="") => `<tr${at}${cls?` class="${cls}"`:""}>${cells.map(c => c && typeof c === "object" ? `<td${c.a||""}>${c.h}</td>` : `<td>${c}</td>`).join("")}</tr>`;
const note = t => `<p class="mb-note">${t}</p>`;
const empty = t => `<p class="mb-empty">${E(t)}</p>`;
const stx = s => !s || s === "available" ? `<span class="mb-st">disponível</span>` : `<span class="mb-st s-${E(s)}">${E(STL[s]||s)}</span>`;
function situ(b){
  if (!b) return `<span class="mb-sit none">Sem stake</span><small>sem leitura da banca</small>`;
  if (b.dec === "aprovada") return `<span class="mb-sit ap">Aprovada pela banca</span>`;
  if (b.dec === "condicional") return `<span class="mb-sit cd">Condicional</span><small>se a casa pagar ${od(b.om)} ou mais</small>`;
  return `<span class="mb-sit none">Sem stake</span><small>${E(b.mot||b.dec||"")}</small>`;
}
const stake = b => b && ok(b.u) ? `${n1(b.u,2)} u` : "–";
const oddReq = b => b && ok(b.om) ? od(b.om) : "–";
const avail = b => b && ok(b.odd) ? `${od(b.odd)} <small>${E(b.casa||"")}</small>` : `<small>sem preço na linha</small>`;
const sec = (gid, i, body) => `<section class="mb-s${i === 1 ? " on" : ""}" id="g-${gid}-s${i}" data-sec="${i}"><h2><span class="mb-n">${i}</span>${E(SECS[i-1])}</h2>${body}</section>`;

// ------------------------------------------------------------------ ficha de um jogador × mercado (seleção ou não)
// Nível 1 no topo (linha, projeção, mercado); nível 2 nos painéis; nível 3 (tabelas completas e técnicas) recolhido.
const tech = t => `<p class="mb-note mb-tech">${t}</p>`;
const l3 = (title, body) => body ? `<details class="mb-l3"><summary>${title}</summary><div class="mb-l3b">${body}</div></details>` : "";
const kpi = (lab, val, sub="") => `<div class="mb-kpi"><span>${lab}</span><b>${val}</b>${sub ? `<small>${sub}</small>` : ""}</div>`;
const winLab = k => k === "temporada" ? "Temporada" : k;
function dossier(gd, n, m, sd, ln){
  const g = ig(gd), pl = g && g.players.find(x => x.n === n), x = pl && pl.m && pl.m[m], s = SX.get(n), sm = s && s.m && s.m[m];
  // seleção só quando jogador, jogo, mercado e, se informados, lado e linha coincidem exatamente
  const pk = PICKS.find(p => p.gd === gd && p.n === n && p.m === m && (!sd || (side(p.side) === sd && Number(p.line) === Number(ln))));
  const opp = pl ? (String(pl.tid) === String(g.home) ? g.an : g.hn) : (s && s.o) || "";
  const tm = pl ? pl.team : (s && s.t) || "";
  const mk0 = x && x.mk;
  const ref = pk ? [Number(pk.line), "linha da seleção"] : mk0 && mk0.available && ok(mk0.line) ? [Number(mk0.line), "linha principal da casa"] : null;
  const h2 = (x && x.op && x.op.h2h) || [];
  const W = (x && x.id && x.id.w) || {}, Mn = (x && x.id && x.id.min) || {}, ks = ["temporada","L10","L5"].filter(k => W[k]);
  const P = [], T3 = [];
  // ---- nível 1: linha esportiva, projeção e mercado
  const proj = sm ? sm.v3 : x && x.rf ? x.rf.v3 : null;
  const th = x && x.th ? x.th[pk ? side(pk.side) : sd || "Over"] : null, thU = x && x.th ? x.th.Under : null;
  const strip = `<div class="mb-kpis">${[
    pk ? kpi("Seleção", `${sideTxt(pk.side)} ${n1(pk.line)}`, E(MK1[m]||m)) : kpi("Nível esportivo", th && thU ? `${n1(th.level)} / ${n1(thU.level)}` : "–", "mais de / menos de"),
    kpi("Projeção", n1(proj), sm ? `faixa ${n1(sm.p10)}–${n1(sm.p90)}` : ""),
    pk ? kpi("Chance", `${pk.prob}%`, "não validada") : "",
    pk && pk.b ? kpi("Odd exigida", oddReq(pk.b), "pela banca") : "",
    mk0 && mk0.available ? kpi("Casa", n1(mk0.line), pk && pk.b && ok(pk.b.odd) ? `${od(pk.b.odd)} ${E(pk.b.casa||"")}` : "linha principal") : kpi("Casa", "–", "sem linha"),
    pk && pk.b ? `<div class="mb-kpi"><span>Banca</span>${situ(pk.b)}</div>` : ""].join("")}</div>`;
  // ---- 1. produção habitual e recente (gráfico de barras)
  if (ks.length) {
    const mx = Math.max(1, ...ks.map(k => W[k].q90 || W[k].mean || 0), ...h2.map(r => r.v || 0), ref ? ref[0] : 0) * 1.08, X = v => (100 * v / mx).toFixed(1);
    const bar = (lab, sub, inner) => `<div class="mb-cmpr"><span class="mb-cl">${lab}<small>${sub}</small></span><span class="mb-ct">${ref ? `<em class="mb-cref" style="left:${X(ref[0])}%"></em>` : ""}${inner}</span></div>`;
    P.push(["Produção habitual e recente", `<div class="mb-cmp" style="${tv(tm)}">` + ks.map(k => bar(winLab(k), `${n0(W[k].n)} jogos`,
        `<i class="mb-cband" style="left:${X(W[k].q10)}%;width:${Math.max(0, X(W[k].q90) - X(W[k].q10))}%"></i><i class="mb-cbar" style="width:${X(W[k].mean)}%"></i><b style="left:${X(W[k].mean)}%">${n1(W[k].mean)}</b>`)).join("")
      + (h2.length ? bar("Confrontos", "esta temporada", h2.map(r => `<i class="mb-cdot" style="left:${X(r.v)}%" title="${E(r.d)}: ${n1(r.v)}"></i>`).join("") + `<b style="left:${X(Math.max(...h2.map(r => r.v)))}%">${h2.map(r => n0(r.v)).join(" · ")}</b>`) : "")
      + `</div><p class="mb-cap">Média e faixa 10–90%${ref ? ` · tracejado: ${ref[1]} ${n1(ref[0])}` : ""}</p>`]);
    T3.push(`<h4>Janelas de produção</h4>` + tbl(["Janela","Jogos","Média","Mediana","Faixa 10–90%","Minutos"],
      ks.map(k => tr([winLab(k), n0(W[k].n), `<b>${n1(W[k].mean)}</b>`, n1(W[k].med), `${n1(W[k].q10)}–${n1(W[k].q90)}`, n1((Mn[k]||{}).mean)]))));
  } else if (s) P.push(["Produção habitual e recente", empty("Sem série detalhada deste jogador nesta edição.")]);
  // ---- 2. gráfico histórico jogo a jogo, por janela
  if (pl && pl.log && pl.log.rows && pl.log.rows.length) {
    const C = pl.log.cols, ix = k => C.indexOf(k), all = pl.log.rows;
    const parts = m === "pr" ? ["pts","reb"] : m === "pa" ? ["pts","ast"] : m === "ra" ? ["reb","ast"] : m === "pra" ? ["pts","reb","ast"] : [m];
    const val = r => { const v = parts.map(k => r[ix(k)]); return v.every(ok) ? v.reduce((a,b) => a + b, 0) : null; };
    const WIN = [["temporada","Temporada", all], ["L10","L10", all.slice(-10)], ["L5","L5", all.slice(-5)], ["conf","Confrontos", all.filter(r => r[ix("opp")] === opp)]];
    const mx = Math.max(1, ...all.map(val).filter(ok), ref ? ref[0] : 0);
    const chart = rows => !rows.length ? empty("Nenhum jogo nesta janela.") : `<div class="mb-l10${rows.length > 14 ? " dense" : ""}" style="${tv(tm)}">${ref ? `<span class="mb-ln" style="bottom:${(100*ref[0]/mx).toFixed(1)}%" title="${E(ref[1])} ${n1(ref[0])}"></span>` : ""}${rows.map(r => { const v = val(r), hit = pk && ok(v) ? (side(pk.side) === "Under" ? v < ref[0] : v > ref[0]) : null;
      return `<span class="mb-col${hit === false ? " miss" : ""}" title="${E(r[ix("d")])} · ${E(r[ix("opp")])} · ${n1(v)}"><i style="height:${ok(v) ? Math.max(2, 100*v/mx).toFixed(1) : 0}%"></i><b>${n0(v)}</b><small>${E(r[ix("opp")])}</small></span>`; }).join("")}</div>`;
    P.push(["Histórico", `<div class="mb-seg" role="tablist">${WIN.map(([k,lab,rows],i) => `<button type="button" data-pw="${k}" class="${i === 1 ? "on" : ""}">${lab} <small>${rows.length}</small></button>`).join("")}</div>`
      + WIN.map(([k,,rows],i) => `<div class="mb-pw${i === 1 ? " on" : ""}" data-pwv="${k}">${chart(rows)}</div>`).join("")
      + `<p class="mb-cap">${E(MK[m]||m)} por jogo${ref ? ` · tracejado: ${ref[1]} ${n1(ref[0])}` : ""}${pk ? " · barra clara: não bateu" : ""}</p>`]);
    const cols = ["d","opp","h","min","pts","reb","ast","fg3m","fga","fg3a","fta","mar"];
    T3.push(`<h4>Últimos 10 jogos</h4>` + tbl(["Data","Adv.","Local","Min","Pts","Reb","Ast","3PM","FGA","3PA","FTA","Placar"],
      all.slice(-10).reverse().map(r => tr(cols.map(k => { const v = r[ix(k)]; if (k === "h") return v ? "casa" : "fora"; if (k === "mar") return sg(v,0);
        if (k === "min") return n1(v); if (["d","opp"].includes(k)) return E(v); return parts.includes(k) ? `<b>${n0(v)}</b>` : n0(v); }))), "mb-num"));
  }
  // ---- 3. mudanças de minutos, função, volume e eficiência (valores já gravados, lado a lado)
  if (pl && pl.opps) {
    const O = pl.opps, ws = ["temporada","L10","L5"].filter(k => O[k] && ok(O[k].min));
    const line = (lab, k, f) => ws.some(w => ok(O[w][k])) ? `<tr><th>${lab}</th>${ws.map(w => `<td>${f(O[w][k])}</td>`).join("")}</tr>` : "";
    const regs = ((pl.reg && pl.reg.changes) || []).map(c => E(c.txt || c.kind || c.metric || "")).filter(Boolean);
    const rv = pl.rv && pl.rv.kind ? `${E(pl.rv.kind)} desde ${E(pl.rv.start)} (${n0(pl.rv.n_post)} jogos)${pl.rv.metrics && pl.rv.metrics[m] && pl.rv.metrics[m].txt ? `: ${E(pl.rv.metrics[m].txt)}` : ""}` : "";
    P.push(["Minutos, função, volume e eficiência", `<p class="mb-today"><b>Hoje:</b> ${E(fn(pl.lineup))} · ${n1(pl.pm)} min projetados · ${stx(pl.status)}</p>
      <table class="mb-mini"><thead><tr><th></th>${ws.map(w => `<th>${winLab(w)}</th>`).join("")}</tr></thead><tbody>${line("Minutos","min",n1)}${line("Arremessos","fga",n1)}${line("Tentativas de 3","fg3a",n1)}${line("Parcela dos arremessos","fga_share",pc)}${line("Aproveitamento (TS%)","ts",pc)}</tbody></table>
      ${rv || regs.length ? `<p><b>Mudança:</b> ${[rv, ...regs].filter(Boolean).join("; ")}</p>` : ""}${x && x.an && x.an["1"] ? `<p class="mb-sm">${E(ren(String(x.an["1"]).split("; ").slice(-1)[0]))}</p>` : ""}`]);
    const R = [["Minutos","min",n1],["Arremessos (FGA)","fga",n1],["Tentativas de 3","fg3a",n1],["Lances livres","fta",n1],["Parcela dos FGA da equipe","fga_share",pc],
      ["Aproveitamento (TS%)","ts",pc],["3P%","p3",pc],["Assistências","ast",n1],["Rebotes","reb",n1],["Rebotes ofensivos","oreb",n1],["Rebotes defensivos","dreb",n1]];
    const kk = Object.keys(O).filter(k => O[k] && typeof O[k] === "object" && ok(O[k].min));
    T3.push(`<h4>Minutos e oportunidades (todas as janelas)</h4>` + tbl(["", ...kk.map(winLab)], R.filter(([,k]) => kk.some(w => ok(O[w][k]))).map(([lab,k,f]) => tr([lab, ...kk.map(w => f(O[w][k]))]))));
  }
  // ---- 4. defesa adversária neste mercado: posições como mapa de calor; tabela completa no nível técnico
  const L = g && pl ? defFaced(g, pl.tid, m) : null;
  if (L && L.length) {
    const rk = L.filter(l => rpos(l.rank) != null);
    P.push([`Defesa de ${E(tname(opp))}`, `<div class="mb-chips">${rk.map(l => `<span class="mb-chip"${heatA(l.rank).replace(' class="mb-heat"', "")}><small>${E(String(l.lab).replace(/\s*\(.*\)$/, ""))}</small><b>${E(l.rank)}</b><em>${E(String(l.val).split(" · ").slice(-1)[0])}</em></span>`).join("")}</div>
      <p class="mb-cap">Posição entre 30 equipes · laranja = cede mais, azul = cede menos</p>`]);
    T3.push(`<h4>Defesa de ${E(tname(opp))} neste mercado</h4><div data-defp="${E(opp)}" data-m="${E(m)}">` + tbl(["Camada","Leitura","Posição"], L.map(l => tr([E(l.lab), `${E(l.val)}${l.note?`<br><small>${E(l.note)}</small>`:""}`, `<b>${E(l.rank)}</b>`]))) + `</div>`
      + (pk && pk.rank ? `<p class="mb-sm">${pk.rank.map(r => `${E(r[0])}: ${E(r[1])}`).join(" · ")}</p>` : ""));
  } else P.push([`Defesa de ${E(tname(opp))}`, empty("Sem leitura da defesa para este mercado.")]);
  // ---- 5. adversários enfrentados anteriormente: as duas janelas de confronto e as defesas parecidas
  const sim = x && x.op && x.op.sim;
  const A5 = [];
  A5.push(`<div class="mb-fact"><span>Esta temporada contra ${E(opp)}</span><b>${h2.length ? h2.map(r => `${n1(r.v)} <small>(${E(String(r.d).slice(0,5))})</small>`).join(" · ") : "nenhum jogo"}</b></div>`);
  if (pk && pk.h2h && pk.h2h.length) A5.push(`<div class="mb-fact"><span>Últimos ${pk.h2h.length} confrontos, com temporadas anteriores</span><b>${pk.h2h.map(r => `<i class="${r[2] ? "hit" : "miss"}">${n0(r[0])}</i>`).join("")} bateu ${pk.h2h.filter(r => r[2]).length} de ${pk.h2h.length}</b></div>`);
  if (pk && pk.sim && pk.sim.n) A5.push(`<div class="mb-fact"><span>Ele contra defesas parecidas</span><b>média ${n1(pk.sim.mean)} em ${n0(pk.sim.n)} jogo${pk.sim.n === 1 ? "" : "s"} · bateu ${n0(pk.sim.hits)} de ${n0(pk.sim.n)}</b></div>`);
  if (sim) A5.push(`<div class="mb-fact"><span>Jogadores parecidos contra esta defesa</span><b>${pc(sim.ratio)} da própria média <small>(${n0(sim.players)} jogadores, ${n0(sim.n)} jogos)</small></b></div>`);
  P.push(["Adversários enfrentados anteriormente", A5.join("")]);
  const T5 = [`<h4>Temporada atual contra ${E(opp)} <small>análise detalhada · ${h2.length} jogo${h2.length === 1 ? "" : "s"}</small></h4>` + (h2.length ? tbl(["Data","Valor","Minutos"], h2.map(r => tr([E(r.d), `<b>${n1(r.v)}</b>`, n1(r.min)]))) : empty("Nenhum jogo nesta temporada."))];
  if (pk && pk.h2h && pk.h2h.length) T5.push(`<h4>Últimos ${pk.h2h.length} confrontos, incluindo temporadas anteriores <small>base da seleção · bateu ${pk.h2h.filter(r => r[2]).length} de ${pk.h2h.length}</small></h4>` +
    tbl(["Mês/ano","Valor","Na linha da seleção"], pk.h2h.map(r => tr([`${E(String(r[1]).replace("*",""))}${String(r[1]).includes("*") ? " <small>esta temporada</small>" : ""}`, `<b>${n1(r[0])}</b>`, r[2] ? "bateu" : "não bateu"]))));
  if (sim) T5.push(`<h4>Jogadores de produção semelhante contra esta defesa <small>liga, temporada atual</small></h4><p class="mb-sm">${E(sim.txt)}</p>` + tbl(["Jogadores","Jogos","Relação com a própria média","Minutos","Volume","Estabilidade"], [tr([n0(sim.players), n0(sim.n), pc(sim.ratio), pc(sim.r_min), pc(sim.r_vol), E(sim.stability||"–")])]));
  if (pk && pk.sim && pk.sim.rows && pk.sim.rows.length) T5.push(`<h4>O próprio jogador contra defesas parecidas <small>base da seleção</small></h4>` + tbl(["Data","Adversário","Valor"], pk.sim.rows.map(r => tr(r.map(E)))));
  T3.push(T5.join(""));
  // ---- 6. fundamentação esportiva
  const why = (pk && pk.why || []).map(w => ren(String(w).split(" — origem")[0]));
  P.push(["Fundamentação esportiva", (why.length ? `<ul class="mb-why">${why.map(w => `<li>${E(w)}</li>`).join("")}</ul>` : "")
    + (x && x.cf && x.cf.length ? `<p><b>Presente hoje:</b> ${x.cf.map(c => E(ren(c))).join("; ")}.</p>` : "")
    + (x && x.ca ? `<p><b>Forma recente × adversários enfrentados</b> <small>(em investigação)</small>: ${E(x.ca)}</p>` : "") || empty("Sem fundamentação detalhada nesta edição.")]);
  const F3 = [];
  if (x && x.an) F3.push(`<h4>Perguntas da análise</h4>${tbl(["Pergunta","Resposta"], Object.keys(x.an).sort((a,b) => a-b).map(k => tr([E(Q[k]||k), E(ren(x.an[k]))])), "mb-qa")}`);
  if (x && x.re && x.re.groups && x.re.groups.length) F3.push(`<h4>Por roteiro do jogo</h4>` + tbl(["Situação no fim","Jogos","Força da amostra","Minutos","Valor médio"], x.re.groups.map(r => tr([E(r.lab), n0(r.n), E(r.band), n1(r.mins), n1(r.v)]))));
  if (x && x.td) F3.push(`<h4>Condições do jogo de hoje</h4>` + tbl(["Condição","Hoje"], Object.entries(x.td).map(([k,v]) => tr([E(k), E(v)]))));
  T3.push(F3.join(""));
  // ---- 7. evidências contrárias e riscos (do lado em leitura)
  const sides = pk ? [side(pk.side)] : sd ? [sd] : ["Over","Under"];
  const RK = [];
  if (x && x.th) sides.forEach(sd => { const t = x.th[sd]; if (!t) return;
    RK.push(`<p><b>${sd === "Over" ? "Mais de" : "Menos de"} ${n1(t.level)}:</b> leitura ${E(String(t.integrated||"–").toLowerCase())}</p>${(t.flags||[]).length ? `<ul class="mb-risk">${t.flags.map(f => `<li>${E(f.t)}</li>`).join("")}</ul>` : ""}`); });
  if (x && x.inv && x.inv.length) RK.push(`<p><b>Invalida a leitura:</b> ${x.inv.map(E).join("; ")}</p>`);
  P.push(["Evidências contrárias e riscos", RK.join("") || empty("Sem evidência contrária registrada.")]);
  const R3 = [];
  if (x && x.th) for (const sd of ["Over","Under"]) { const t = x.th[sd]; if (!t) continue;
    R3.push(tr([sd === "Over" ? "Mais de" : "Menos de", n1(t.level), `<b>${E(t.integrated||"–")}</b>${t.integrated_why&&t.integrated_why.length?`<br><small>${E(t.integrated_why.join("; "))}</small>`:""}`, (t.flags||[]).map(f => E(f.t)).join("; ") || "–"])); }
  const ex = x && x.ex ? Object.entries(x.ex).flatMap(([sd, L2]) => (L2||[]).map(r => tr([sd === "Over" ? "Mais de" : "Menos de", E(r.d), n1(r.v), n1(r.min), E(r.cls), E((r.f||[]).map(f => f.t).join("; "))]))) : [];
  T3.push((R3.length ? `<h4>Leitura integrada dos dois lados</h4>` + tbl(["Lado","Nível esportivo","Leitura integrada","Sinais contrários"], R3) : "") + (ex.length ? `<h4>Jogos fora do padrão</h4>` + tbl(["Lado","Data","Valor","Min","Classificação","Fatores"], ex) : ""));
  // ---- linhas e preços completos (nível técnico)
  const lad = (sm && sm.lad) || [];
  if (lad.length) T3.push(`<h4>Escada de linhas do Motor BDH <small>chance não validada · odd teórica = 1 ÷ chance, não é preço</small></h4>` + tbl(["Linha","Chance de mais de","Odd teórica (mais)","Chance de menos de","Odd teórica (menos)"],
    lad.map(([l, p]) => tr([`<b>${n1(l)}</b>`, pc(p), od(1/p), pc(1-p), od(1/(1-p))], (pk && Number(pk.line) === Number(l)) ? "mb-hl" : ""))));
  if (pk) T3.push(`<p class="mb-sm">Odd teórica do motor na linha da seleção: <b>${E(pk.odd)}</b> (equilíbrio do modelo; não é cotação nem a odd exigida pela banca).</p>`);
  if (mk0 && mk0.available) T3.push(`<h4>Mercado</h4>` + tbl(["Linha principal da casa","Consenso mais / menos","Linha justa","Justa mais / menos","Idade da cotação","Capturas"],
    [tr([n1(mk0.line), `${od(mk0.cons_over)} / ${od(mk0.cons_under)}`, n1(mk0.fair_line), `${od(mk0.fair_over)} / ${od(mk0.fair_under)}`, ok(mk0.age_min) ? `${n0(mk0.age_min)} min` : "–", n0(mk0.n_caps)])]));
  const bb = B.filter(b => b.n === n && b.m === m);
  if (bb.length) T3.push(`<h4>Banca</h4>` + tbl(["Linha","Odd exigida pela banca","Odd disponível na casa","Stake","Situação"], bb.map(b => tr([`${sideTxt(b.s)} ${n1(b.l)}`, od(b.om), avail(b), stake(b), situ(b)]))));
  const head = `<div class="mb-dh" style="${tv(tm)}">${face(pl ? pl.pid : PIDS.get(n), n, tm, "lg")}<div class="mb-dht"><b>${E(n)}</b><span>${logo(tm,"xs")} ${E(tname(tm))} contra ${logo(opp,"xs")} ${E(tname(opp))} · ${E(MK[m]||m)}</span></div>${strip}</div>`;
  const mob = matchMedia("(max-width: 720px)").matches;
  return head + `<div class="mb-dg">${P.map(([t,b],i) => `<details class="mb-p"${!mob || i < 2 ? " open" : ""}><summary><h3>${t}</h3></summary>${b}</details>`).join("")}</div>`
    + `<div class="mb-dt">${l3("Dados completos e técnicos desta ficha", T3.filter(Boolean).join(""))}</div>`;
}
// linha expansível: clique abre o dossiê logo abaixo
document.addEventListener("click", e => {
  const r = e.target.closest("tr[data-dx]"); if (!r || e.target.closest("a")) return;
  const nx = r.nextElementSibling;
  if (nx && nx.classList.contains("mb-dx")) { nx.remove(); r.classList.remove("open"); return; }
  const [gid, n, m, sd, ln] = JSON.parse(r.dataset.dx), gd = D.games.find(g => g.id === gid);
  const row = document.createElement("tr"); row.className = "mb-dx";
  row.innerHTML = `<td colspan="${r.children.length}">${dossier(gd, n, m, sd, ln)}</td>`; r.after(row); r.classList.add("open"); relabel(row);
});
document.addEventListener("click", e => { const b = e.target.closest("[data-pw]"); if (!b) return; const p = b.closest(".mb-p");
  p.querySelectorAll("[data-pw]").forEach(x => x.classList.toggle("on", x === b)); p.querySelectorAll("[data-pwv]").forEach(x => x.classList.toggle("on", x.dataset.pwv === b.dataset.pw)); });
const dx = (gd, n, m, sd, ln) => ` data-dx='${E(JSON.stringify(sd ? [gd.id, n, m, side(sd), Number(ln)] : [gd.id, n, m]))}'`;

const form = l5 => `<span class="mb-form">${String(l5||"").split("").map(c => `<i class="${c==="V"?"w":"l"}">${c}</i>`).join("")}</span>`;
const gteam = gd => { const T = ((gd.head||{}).teams)||[]; return ab => T.find(x => x.ab === ab) || {}; };
// odds do jogo: só reorganiza o texto já gravado
function godds(gd){ const t = (gd.head||{}).godds || ""; const m = /Vencedor:\s*(\w+)\s+([\d,]+)\s*·\s*(\w+)\s+([\d,]+)(?:\s*·\s*Handicap:\s*([^·]+?))?(?:\s*·\s*Total de pontos:\s*([\d,]+))?\s*—/.exec(t);
  if (!m) return t ? `<small>${E(t)}</small>` : "";
  return `<span class="mb-odds"><span><small>Vencedor</small>${E(m[1])} ${E(m[2])} · ${E(m[3])} ${E(m[4])}</span>${m[5]?`<span><small>Handicap</small>${E(m[5].trim())}</span>`:""}${m[6]?`<span><small>Total</small>${E(m[6])}</span>`:""}</span>`; }
function matchCard(gd){ const t = gteam(gd), np = (gd.picks||[]).length;
  const side = ab => `<div class="mb-mt" style="${tv(ab)}">${logo(ab,"lg")}<div><b>${E(tname(ab))}</b><small>${E(t(ab).record||"")} · ${E(t(ab).rank||"")}</small>${form(t(ab).last5)}</div></div>`;
  return `<a class="mb-match${gd.started ? " done" : ""}" href="#m-jogo-${E(gd.id)}" style="--ta:${c1(gd.away)};--th:${c1(gd.home)}">
    <div class="mb-band"></div><div class="mb-mrow">${side(gd.away)}<div class="mb-mc"><b>${E(gd.tip)}</b><small>${gd.started ? "iniciado" : "Brasília"}</small><small>${np} seleç${np === 1 ? "ão" : "ões"}</small></div>${side(gd.home).replace('class="mb-mt"','class="mb-mt r"')}</div>
    <div class="mb-mfoot">${godds(gd)}</div></a>`; }

// ------------------------------------------------------------------ visão geral (nível 1)
function overview(){
  const ap = B.filter(b => b.orig === "selecao" && b.dec === "aprovada").length, cd = B.filter(b => b.orig === "selecao" && b.dec === "condicional").length;
  const fig = (v, l) => `<div class="mb-fig"><b>${v}</b><span>${l}</span></div>`;
  const rows = PICKS.map(p => tr([`<a class="mb-gl" href="#m-jogo-${E(p.gd.id)}" title="${E(p.gd.tip)}">${logo(p.gd.away,"xs")}${logo(p.gd.home,"xs")} ${E(gameKey(p.gd))}</a>`,
    `${fc(p.n, p.t)} <b>${E(p.n)}</b> ${tchip(p.t)}`, `${E(MK[p.m]||p.m)} · ${sideTxt(p.side)} <b>${n1(p.line)}</b>`, n1(p.v3), `${p.prob}%`,
    oddReq(p.b), avail(p.b), `${situ(p.b)}${p.b && ok(p.b.u) ? ` <small>${stake(p.b)}</small>` : ""}`], "mb-x" + (p.gd.started ? " done" : ""), dx(p.gd, p.n, p.m, p.side, p.line)));
  const ch = (D.changes||[]).length ? `<div class="mb-news"><b>Boletim desde a manhã</b>${D.changes.map(c => `<span>${E(c.n)} <small>${E(c.t)}</small> ${E(STL[c.de]||c.de)} → ${stx(c.para)}</span>`).join("")}</div>` : "";
  return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>${E(D.meta.date)} · Edição ${E(String(D.meta.kind||"").split(" · ")[0])}</h1>
    <p class="mb-sub">Atualizado às ${E(D.meta.gen)} (Brasília)</p></header>
    <div class="mb-figs">${fig(D.games.length, "jogos")}${fig(PICKS.length, "oportunidades")}${fig(ap, "aprovadas pela banca")}${fig(cd, "condicionais")}</div>
    ${ch}
    <h2 class="mb-h2">Confrontos</h2><div class="mb-games">${D.games.map(matchCard).join("")}</div>
    <h2 class="mb-h2">Oportunidades para investigar</h2>
    ${PICKS.length ? tbl(["Jogo","Jogador","Seleção","Projeção","Chance (não validada)","Odd exigida pela banca","Odd na casa","Banca"], rows, "mb-sel") : empty("Nenhuma seleção esportiva nesta edição.")}
    <p class="mb-cap">Toque numa linha para abrir a ficha. A odd exigida pela banca é a que vale para a decisão; a chance do Motor BDH ainda não está validada.</p>`;
}

// ------------------------------------------------------------------ resultados e auditoria da rodada anterior (já gravados pela edição)
const AU = (I && I.audit) || null;
const dBR = d => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(d||"")); return m ? `${m[3]}/${m[2]}` : E(d); };
const bars = (L, mx, fmt=n0) => `<div class="mb-bars">${L.map(([lab, v, sub]) => `<div class="mb-br"><span>${E(lab)}</span><span class="mb-bt"><i style="width:${mx > 0 ? (100*v/mx).toFixed(1) : 0}%"></i></span><b>${fmt(v)}</b>${sub ? `<small>${sub}</small>` : ""}</div>`).join("")}</div>`;
const RS = {q: "", r: "", lim: 150};
function resultsView(){
  if (!AU || !AU.summary) return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Resultados</h1></header>${empty("Sem resultados gravados nesta edição.")}`;
  const S = AU.summary, G = S.geral || {}, LC = S["linha real da casa (mesmo lado)"] || {}, EC = S.economico_executavel || {};
  const fig = (v, l, sub="") => `<div class="mb-fig"><b>${v}</b><span>${l}</span>${sub ? `<small>${sub}</small>` : ""}</div>`;
  const cls = Object.entries((S.discriminacao_classes || {}).por_classe || {});
  const ci = (lab, r) => { const rate = r.n ? r.hits / r.n : null, lo = (r.ic90||[])[0], hi = (r.ic90||[])[1];
    return `<div class="mb-ci"><span>${E(lab)}</span><span class="mb-cit">${ok(lo) ? `<em style="left:${(100*lo).toFixed(1)}%;width:${(100*(hi-lo)).toFixed(1)}%"></em>` : ""}<i style="left:${(100*rate).toFixed(1)}%"></i></span><b>${pc(rate)}</b><small>${n0(r.hits)} de ${n0(r.n)}</small></div>`; };
  const integ = Object.entries(S).filter(([k]) => k.startsWith("integrada: "));
  const last = new Map(); (AU.rows||[]).forEach(r => last.set(r.thesis_id, r));
  const R = [...last.values()].filter(r => r.played && (!RS.q || String(r.player).toLowerCase().includes(RS.q.toLowerCase())) && (!RS.r || (RS.r === "hit" ? r.hit : !r.hit)));
  const rows = R.slice(0, RS.lim).map(r => tr([`${face(r.player_id, r.player, "", "sm")} <b>${E(r.player)}</b>`, E(MK[r.metric]||r.metric), `${r.side === "Over" ? "Mais de" : "Menos de"} ${n1(r.level)}`, `<b>${n1(r.real)}</b>`, r.hit ? "bateu" : "não bateu", E(r.integrated||"–"), E(r.mechanism||"–")]));
  return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Resultados da rodada de ${dBR(AU.day)}</h1>
    <p class="mb-sub">Todas as leituras do Motor BDH na rodada anterior, avaliadas depois dos jogos. Não são só as seleções oficiais.</p></header>
    <p class="mb-aviso2"><b>Seleções oficiais:</b> o resultado financeiro das seleções oficiais não está incorporado a esta edição. Ele está no relatório de auditoria da manhã. O retorno abaixo é uma simulação com todas as leituras que tinham preço executável.</p>
    <div class="mb-figs">${fig(pc(G.rate), "acerto na linha esportiva", `${n0(G.hits)} de ${n0(G.n)} · IC90 ${pc((G.ic90||[])[0])}–${pc((G.ic90||[])[1])}`)}${fig(LC.n ? pc(LC.hits/LC.n) : "–", "na linha real da casa", `${n0(LC.hits)} de ${n0(LC.n)}`)}${fig(sg(EC.retorno_u,2) + " u", "simulação: retorno das leituras com preço executável", `${n0(EC.n)} linhas · não é o resultado das seleções oficiais`)}${fig(n0((S.casos_independentes||{}).jogador_jogo), "combinações distintas de jogador e jogo", `${n0((S.casos_independentes||{}).linhas)} linhas`)}</div>
    <div class="mb-cols"><div class="mb-card"><h3>Acerto por classe esportiva <small>com intervalo de 90%</small></h3>${cls.map(([k,r]) => ci("Classe " + k, r)).join("")}</div>
    <div class="mb-card"><h3>Acerto por leitura integrada</h3>${integ.map(([k,r]) => ci(k.replace("integrada: ",""), r)).join("")}</div></div>
    <p class="mb-cap">Acompanhamento: ${E((S.discriminacao_classes||{}).nota || "")}. Atenção: ${E((S.casos_independentes||{}).nota || "")}.</p>
    <h2 class="mb-h2">Leituras da rodada</h2>
    <div class="mb-bar"><div class="mb-filter"><input id="mb-rq" type="search" placeholder="Buscar jogador" value="${E(RS.q)}">${[["","Todas"],["hit","Bateu"],["miss","Não bateu"]].map(([v,l]) => `<button type="button" data-rsk="${v}" class="${RS.r === v ? "on" : ""}">${l}</button>`).join("")}</div></div>
    <p class="mb-sub">${R.length} leitura${R.length === 1 ? "" : "s"} de quem jogou${R.length > RS.lim ? ` (mostrando ${RS.lim})` : ""}</p>
    ${tbl(["Jogador","Mercado","Nível esportivo","Real","Resultado","Leitura integrada","Mecanismo"], rows)}
    ${R.length > RS.lim ? `<p class="mb-more2"><button type="button" data-more="res">Mostrar mais ${Math.min(150, R.length - RS.lim)}</button> <button type="button" data-more="res-all">Mostrar todas (${R.length})</button></p>` : ""}`;
}
function auditView(){
  if (!AU || !AU.summary) return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Auditoria</h1></header>${empty("Sem auditoria gravada nesta edição.")}`;
  const S = AU.summary, me = Object.entries(S.mecanismos || {}).sort((a,b) => b[1]-a[1]), er = Object.entries(S.erros || {}).sort((a,b) => b[1]-a[1]), cl = S.clv_linha || {}, EC = S.economico_executavel || {};
  const mx = Math.max(1, ...me.map(x => x[1])), mx2 = Math.max(1, ...er.map(x => x[1]));
  return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Auditoria da rodada de ${dBR(AU.day)}</h1>
    <p class="mb-sub">Como cada leitura acertou ou errou: pelo mecanismo previsto, por outro mecanismo ou por erro de interpretação.</p></header>
    <div class="mb-cols"><div class="mb-card"><h3>Mecanismo do resultado</h3>${bars(me.map(([k,v]) => [k, v]), mx)}</div>
    <div class="mb-card"><h3>Onde estavam os erros</h3>${bars(er.map(([k,v]) => [k, v]), mx2)}</div></div>
    <div class="mb-cols"><div class="mb-card"><h3>Mercado</h3><div class="mb-fact"><span>CLV de linha (última captura antes do jogo)</span><b>${n0(cl.n)} linhas · média ${n1(cl.media,2)} · ${n0(cl.favoravel)} a favor, ${n0(cl.contra)} contra</b></div>
      <div class="mb-fact"><span>Simulação: retorno das leituras com preço executável (não é o resultado das seleções oficiais)</span><b>${sg(EC.retorno_u,2)} u em ${n0(EC.n)} linhas</b></div></div>
    <div class="mb-card"><h3>Amostra</h3><div class="mb-fact"><span>Não jogaram</span><b>${n0(S.nao_jogou)}</b></div><div class="mb-fact"><span>Combinações distintas de jogador e jogo</span><b>${n0((S.casos_independentes||{}).jogador_jogo)}</b></div></div></div>
    ${l3("Notas técnicas da auditoria", `<p class="mb-sm">${E(AU.note||"")}</p>${[["linha real da casa (mesmo lado)"],["economico_executavel"],["clv_linha"]].map(([k]) => S[k] && S[k].nota ? `<p class="mb-sm"><b>${E(k)}:</b> ${E(S[k].nota)}</p>` : "").join("")}<p class="mb-sm">Protocolo ${E(AU.protocol||"")} · gerado ${E(AU.generated_utc||"")}</p>`)}`;
}
// ------------------------------------------------------------------ arquivo técnico (nível 3)
function techView(){
  const cov = I && I.meta && I.meta.coverage;
  return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Arquivo técnico</h1>
    <p class="mb-sub">Tudo o que o Motor BDH gravou nesta edição, para conferência e auditoria. Nada aqui muda a leitura principal.</p></header>
    <div class="mb-card"><h3>Notas técnicas nas telas</h3><label class="mb-sw2"><input type="checkbox" id="mb-techon"${document.body.classList.contains("mb-tech-on") ? " checked" : ""}> mostrar as notas metodológicas dentro dos jogos e fichas</label></div>
    ${defView()}
    ${cov ? `<h2 class="mb-h2">Cobertura da análise</h2>${tbl(["Universo","Aprofundados","Triados","Sem leitura","Cobertura automática"], [tr([n0(cov.universo), n0(cov.aprofundados), n0(cov.triados), n0(cov.sem_leitura), pc(cov.cobertura_automatica)])])}${cov.sem_leitura_motivos ? `<p class="mb-sm">${Object.entries(cov.sem_leitura_motivos).map(([k,v]) => `${E(k)}: ${n0(v)}`).join(" · ")}</p>` : ""}` : ""}
    <h2 class="mb-h2">Edição completa</h2><p><a href="#m-completa">Abrir a edição original inteira</a> (todas as abas, análise detalhada, teses e auditoria completa).</p>
    <p class="mb-cap">Fonte: ${E(D.file||"")}</p>`;
}
// ------------------------------------------------------------------ jogo: resumo (nível 1) + dez dimensões em abas (nível 2)
function oppTable(ps, gd){
  return tbl(["Jogador","Seleção","Projeção","Chance (não validada)","Odd exigida pela banca","Odd na casa","Banca"],
    ps.map(p => tr([`${fc(p.n, p.t)} <b>${E(p.n)}</b> ${tchip(p.t)}`, `${E(MK[p.m])} · ${sideTxt(p.side)} <b>${n1(p.line)}</b>`, n1(p.v3), `${p.prob}%`, oddReq(p.b), avail(p.b), `${situ(p.b)}${p.b && ok(p.b.u) ? ` <small>${stake(p.b)}</small>` : ""}`], "mb-x" + (gd.started ? " done" : ""), dx(gd, p.n, p.m, p.side, p.line))), "mb-sel");
}
function gameSummary(gd, g){
  const h = gd.head || {}, ps = PICKS.filter(p => p.gd === gd), C = [];
  // contexto competitivo
  const abs = h.absences || {};
  C.push(["Contexto", [gd.away, gd.home].map(ab => `<p class="mb-sm">${logo(ab,"xs")} <b>${E(ab)}</b> ${E(String(abs[ab]||"sem registro").replace(/\s*—.*$/, ""))}</p>`).join("")
    + ((h.h2h||[])[0] ? `<p class="mb-sm"><b>Último confronto:</b> ${E(String(h.h2h[0]).replace(/\s*·\s*esta temporada$/, ""))}</p>` : "")]);
  // identidade: barras de comparação
  if (g) { const T = [[g.away, gd.away], [g.home, gd.home]].map(([id, ab]) => [ab, g.teams[id] || {}]);
    const row = (lab, k, f=n1) => { const v = T.map(([,t]) => t[k]), mx = Math.max(...v.filter(ok)); return `<div class="mb-irow"><span>${lab}</span>${T.map(([ab,t]) => `<span class="mb-iv">${hbar(t[k], mx, ab)}<b>${f(t[k])}</b></span>`).join("")}</div>`; };
    C.push(["Identidade", `<div class="mb-irow mb-ih"><span></span>${T.map(([ab]) => `<span>${tchip(ab)}</span>`).join("")}</div>${row("Ritmo","pace")}${row("Ataque","ortg")}${row("Defesa (cede)","drtg")}${row("Tentativas de 3","fg3a")}`]); }
  // interação: quem ataca quem, posições já gravadas (concessão coletiva)
  if (g && g.dl) C.push(["Interação", [[g.away, gd.away, gd.home], [g.home, gd.home, gd.away]].map(([id, ab, dab]) => { const L = defFaced(g, id) || {};
    return `<p class="mb-sm">${logo(ab,"xs")} <b>${E(ab)}</b> ataca a defesa de ${E(dab)}</p><div class="mb-chips sm">${BASE.map(m => { const l = (L[m]||[]).find(x => x.k === "coletiva") || (L[m]||[])[0];
      return l ? `<span class="mb-chip"${heatA(l.rank).replace(' class="mb-heat"', "")}><small>${E({pts:"Pontos",reb:"Rebotes",ast:"Assist.",fg3m:"Cestas de 3"}[m])}</small><b>${E(String(l.rank).replace(/ que (mais|menos) cede/, " $1"))}</b></span>` : ""; }).join("")}</div>`; }).join("")]);
  // roteiro
  const c = g && g.ctx;
  if (c && c.available) C.push(["Roteiro provável", `<div class="mb-rt"><b>${E(c.script||"–")}</b><span>${n1(c.poss)} posses esperadas</span><span>${E(gd.away)} ${n1(c.pts_away)} × ${n1(c.pts_home)} ${E(gd.home)}</span><span>margem esperada de ${E(gd.home)}: ${sg(c.exp_margin_home)}</span></div>`]);
  return `<div class="mb-sum">${C.map(([t,b]) => `<div class="mb-card"><h3>${t}</h3>${b}</div>`).join("")}</div>
    <h2 class="mb-h2">Impacto individual <small>${ps.length} oportunidade${ps.length === 1 ? "" : "s"} para investigar</small></h2>
    ${ps.length ? oppTable(ps, gd) : empty("Nenhuma seleção neste jogo.")}
    <p class="mb-cap">Toque numa linha para abrir a ficha · <a href="#m-explorar-${E(gd.id)}">todos os jogadores deste jogo</a></p>`;
}
// ------------------------------------------------------------------ jogo: dez seções
function s1(gd, g){
  const h = gd.head || {}, T = h.teams || [];
  const t = ab => T.find(x => x.ab === ab) || {};
  const tt = tbl(["", ...[gd.away, gd.home].map(ab => tchip(ab))], [["Mando","venue"],["Campanha","record"],["Posição","rank"],["Últimos 5","last5"],["Sequência","streak"]]
    .map(([l,k]) => tr([l, ...[gd.away, gd.home].map(ab => k === "last5" ? `<span class="mb-form">${String(t(ab)[k]||"").split("").map(c => `<i class="${c==="V"?"w":"l"}">${c}</i>`).join("")}</span>` : E(t(ab)[k]||"–"))])), "mb-cmp");
  const abs = g ? [[gd.away, g.away], [gd.home, g.home]].flatMap(([ab, id]) => ((g.teams[id]||{}).absences||[]).map(a => { const p = g.players.find(x => x.pid === a.pid);
    return tr([E(ab), E(a.n), stx(a.st), p && ok(p.pm) ? n1(p.pm) : "–"]); })) : [];
  const h2 = (h.h2h||[]).map(r => { const m = /^(\S+):\s*(.*?)\s+em\s+(\w+)\s+—\s+venceu\s+(\w+)(.*)$/.exec(r);
    return m ? tr([E(m[1]), E(m[2]), E(m[3]), E(m[4]), E((m[5]||"").replace(/^\s*·\s*/,""))]) : tr([E(r),"","","",""]); });
  return `<div class="mb-cols">${`<div>${tt}</div>`}<div><h3>Desfalques e dúvidas</h3>${abs.length ? tbl(["Equipe","Jogador","Boletim","Minutos que teria"], abs) : empty("Nenhum desfalque no boletim.")}
    ${h.absences ? note(Object.entries(h.absences).map(([k,v]) => `<b>${E(k)}:</b> ${E(v)}`).join("<br>")) : ""}</div></div>
    <div class="mb-cols"><div><h3>Confronto direto</h3>${h2.length ? tbl(["Data","Placar","Local","Vencedor",""], h2) : empty("Sem confronto recente.")}</div>
    <div><h3>Contexto</h3>${(h.ctx||[]).length ? `<ul>${h.ctx.map(c => `<li>${E(c)}</li>`).join("")}</ul>` : empty("Sem contexto registrado.")}${h.godds ? note(E(h.godds)) : ""}
    ${g && g.cq && g.cq.length ? `<p><b>Contexto qualitativo:</b> ${g.cq.map(c => E(c.txt||c.t||c)).join(" · ")}</p>` : ""}</div></div>`;
}
function s2(gd, g){
  if (!g) return empty("Sem análise detalhada nesta edição.");
  const T = [[g.away, gd.away], [g.home, gd.home]].map(([id, ab]) => [ab, g.teams[id] || {}]);
  const cmp = (k, f) => { const v = T.map(([,t]) => t[k]); const mx = Math.max(...v.filter(ok)); return `<div class="mb-cb">${T.map(([ab,t]) => hbar(t[k], mx, ab)).join("")}</div>`; };
  const row = (lab, k, k10, f=n1) => tr([lab, ...T.flatMap(([,t]) => [`<b>${f(t[k])}</b>`, k10 ? f(t[k10]) : ""]), cmp(k)]);
  return tbl(["", ...T.flatMap(([ab]) => [`${tchip(ab)} temporada`, "últimos 10"]), "Comparação"], [
    tr(["Campanha (vitórias / jogos)", ...T.flatMap(([,t]) => [`<b>${t.w ?? "–"} / ${t.n ?? "–"}</b>`, ""]), ""]),
    row("Ritmo (posses por 48 min)", "pace", "pace10"), row("Ataque (pontos por 100 posses)", "ortg", "ortg10"), row("Defesa (pontos cedidos por 100)", "drtg", "drtg10"),
    row("Tentativas de 3 por jogo", "fg3a"), row("Cestas assistidas", "ast_rate", null, pc), row("Rebote ofensivo", "oreb", null, pc), row("Perdas de bola por jogo", "tov")], "mb-cmp mb-id2")
    + tech("Comportamento habitual das equipes (dado observado). As barras só comparam os dois valores da temporada.");
}
function s3(gd, g){
  if (!g || !g.dl) return empty("Sem leitura da defesa adversária nesta edição.");
  const Zc = {peso_cede:"defesa favorável", peso_restringe:"defesa contrária", peso_misto:"leitura mista", peso_insuficiente:"informação insuficiente"};
  return `<div class="mb-cols">${[[g.away, gd.away, g.home, gd.home], [g.home, gd.home, g.away, gd.away]].map(([id, ab, oid, oab]) => {
    const L = defFaced(g, id) || {}, layers = [...new Set(BASE.flatMap(m => (L[m]||[]).map(l => l.k)))];
    const lab = k => { for (const m of BASE) { const l = (L[m]||[]).find(x => x.k === k); if (l) return String(l.lab).replace(/\s*\(.*\)$/, ""); } return k; };
    const rows = BASE.filter(m => (L[m]||[]).length).map(m => tr([E(MK[m]), ...layers.map(k => { const l = (L[m]||[]).find(x => x.k === k);
      return l ? {h: `<b>${E(l.rank)}</b><br><small>${E(String(l.val).replace(/do que esses ataques costumavam produzir/,"do habitual dos ataques"))}</small>`, a: heatA(l.rank)} : "–"; })]));
    const pls = g.players.filter(p => String(p.tid) === String(id) && p.proj), cnt = {}; let sem = 0;
    for (const p of pls) { const c = p.zn && p.zn.compat; const ws = c ? Object.keys(Zc).map(k => [k, c[k]]).filter(([,v]) => ok(v)) : [];
      if (!ws.length) { sem++; continue; } const [k] = ws.sort((a,b) => b[1]-a[1])[0]; cnt[k] = (cnt[k]||0) + 1; }
    const z = Object.keys(Zc).filter(k => cnt[k]).map(k => tr([Zc[k], n0(cnt[k])]));
    return `<div class="mb-tside" style="${tv(ab)}" data-att="${E(ab)}" data-def="${E(oab)}"><h3>${logo(ab,"sm")} ${E(tname(ab))} <small>ataca a defesa de ${E(oab)}</small></h3>${rows.length ? tbl(["Mercado", ...layers.map(k => E(lab(k)))], rows) : empty("Sem amostra.")}
      <h4>Zonas de arremesso</h4>${z.length ? tbl(["Leitura das zonas","Jogadores"], z.concat(sem ? [tr(["sem dado de zonas", n0(sem)])] : [])) : empty("Informação insuficiente: sem dado de zonas nesta edição.")}</div>`; }).join("")}</div>
    ${tech("Posição na concessão do adversário (laranja = cede mais, azul = cede menos). Uma defesa permissiva não favorece automaticamente todos os jogadores.")}`;
}
function s4(gd, g){
  const c = g && g.ctx;
  if (!c || !c.available) return empty("Sem projeção de roteiro nesta edição.");
  const tier = k => c.tiers && c.tiers[k] ? `<small>${E(c.tiers[k])}</small>` : "";
  return tbl(["Posses esperadas","Ritmo esperado",`Pontos ${E(gd.away)}`,`Pontos ${E(gd.home)}`,`Margem esperada de ${E(gd.home)}`,"Cenário"],
    [tr([`${n1(c.poss)} ${tier("poss")}`, `${n1(c.pace)} ${tier("pace")}`, `${n1(c.pts_away)} ${tier("pts")}`, `${n1(c.pts_home)} ${tier("pts")}`, sg(c.exp_margin_home), `<b>${E(c.script||"–")}</b>`])])
    + tech(`${E(String(c.note||"").replace(/^Potencial do confronto \([^)]*\):\s*/,""))} Cenários alternativos e risco de placar elástico entram como incerteza, não como previsão.`);
}
function s5(gd, g){
  if (!g) return empty("Sem dados de rotação nesta edição.");
  return [[g.away, gd.away], [g.home, gd.home]].map(([id, ab]) => {
    const t = g.teams[id] || {}, lu = t.lineup || {}, conf = lu.status === "Confirmed";
    const P = g.players.filter(p => String(p.tid) === String(id)).sort((a,b) => (b.pm||0) - (a.pm||0));
    const out = P.filter(p => p.status === "out"), act = P.filter(p => p.status !== "out");
    const role = p => (lu.starters||[]).includes(p.n) ? (conf ? "Titular confirmado" : "Titular esperado") : "Reserva";
    const o = p => p.opps || {}, mm = (p, w) => (o(p)[w]||{}).min;
    const rows = act.sort((a,b) => (role(a) === "Reserva") - (role(b) === "Reserva") || (b.pm||0) - (a.pm||0)).map(p => tr([`<b>${E(p.n)}</b>`, role(p), stx(p.status), hbar(p.pm, 48, ab, ` <b>${n1(p.pm)}</b>`), n1(mm(p,"temporada")), n1(mm(p,"L10")),
      p.rv && p.rv.kind ? `${E(p.rv.kind)} <small>desde ${E(p.rv.start)}, ${n0(p.rv.n_post)} j</small>` : "–"]));
    const outs = out.map(p => tr([`<b>${E(p.n)}</b>`, `<span class="mb-st s-out">fora</span>`, n1(p.pm), n1(mm(p,"temporada")), n1(mm(p,"L10"))]));
    const red = (t.redistribution||[]);
    const absN = (t.absences||[]).filter(a => a.st === "out").map(a => a.n);
    const redHtml = absN.map(nm => { const r = red.find(x => x.n === nm);
      if (!r || !r.n_without || !(r.rows||[]).length) return `<h4>Sem ${E(nm)}</h4>${empty(`Informação insuficiente: ${r && r.n_without ? `${n0(r.n_without)} jogo${r.n_without === 1 ? "" : "s"}` : "nenhum jogo"} da equipe sem ele na amostra. Não significa ausência de influência.`)}`;
      return `<h4>Sem ${E(nm)} <small>${n1(r.mpg)} min por jogo · ${n0(r.n_without)} jogos da equipe sem ele</small></h4>` +
        tbl(["Companheiro","Jogos com","Jogos sem","Δ Min","Δ Pts","Δ Reb","Δ Ast","Δ FGA","Δ 3PA","Δ FTA"], r.rows.map(x => tr([E(x.n), n0(x.n_with), x.n_without < 3 ? `${n0(x.n_without)} <small>amostra curta</small>` : n0(x.n_without),
          sg(x.d_mins), sg(x.d_pts), sg(x.d_reb), sg(x.d_ast), sg(x.d_fga), sg(x.d_fg3a), sg(x.d_fta)])), "mb-num"); }).join("");
    return `<h3 class="mb-th3" style="${tv(ab)}">${logo(ab,"sm")} ${E(tname(ab))} <small>escalação ${conf ? "confirmada" : lu.starters && lu.starters.length ? "esperada" : "não divulgada"}</small></h3>
      ${tbl(["Jogador","Função hoje","Boletim","Min projetados","Min temporada","Min últimos 10","Mudança de regime"], rows, "mb-min")}
      ${outs.length ? `<h4>Desfalques <small>fora da rotação de hoje; projeção original preservada só para consulta</small></h4>${tbl(["Jogador","Situação","Min projetados (original)","Min temporada","Min últimos 10"], outs, "mb-min2 mb-out")}` : ""}
      ${absN.length ? `<h4 class="mb-sub4">Redistribuição pelos desfalques</h4>${redHtml}` : ""}`; }).join("<hr>")
    + tech("Redistribuição = diferença média do companheiro nos jogos da equipe sem o desfalque (descritivo). Menos de 3 jogos sem ele = amostra curta.");
}
function s6(gd){
  const ps = (D.search||[]).filter(s => s.g === `${gd.away} @ ${gd.home}`);
  const cell = (s, k) => { const m = s.m && s.m[k]; if (!m) return "–"; const AI = {pts:1,reb:2,ast:3,fg3m:4}; const aj = s.a ? s.a[AI[k]] : null;
    return `<b>${n1(m.v3)}</b>${ok(aj) && Math.abs(aj - m.v3) >= 0.05 ? ` <small class="mb-aj">aj. ${n1(aj)}</small>` : ""}<br><small>${n1(m.p10)}–${n1(m.p90)}</small>`; };
  const row = s => tr([`${logo(s.t,"xs")} <b>${E(s.n)}</b> <small>${E(s.t)}</small>${isPick(s.n) ? ` <span class="mb-dot" title="tem seleção">seleção</span>` : ""}`, stx(s.s), `${n1(s.mn)}${s.a && ok(s.a[0]) && Math.abs(s.a[0]-s.mn) >= 0.05 ? ` <small class="mb-aj">aj. ${n1(s.a[0])}</small>` : ""}`, ...BASE.map(k => cell(s, k))]);
  const act = ps.filter(s => s.s !== "out").sort((a,b) => (b.mn||0) - (a.mn||0)), out = ps.filter(s => s.s === "out");
  const hd = ["Jogador","Boletim","Min","Pontos","Rebotes","Assistências","Cestas de 3"];
  return tech("Projeção do Motor BDH e faixa de 80% (10–90%). \"aj.\" = cenário ajustado aos desfalques, só informação. A chance de cada linha (não validada) está na ficha do jogador e no explorador.")
    + `<div class="mb-filter" data-ft="${E(gd.id)}">${["Todos", gd.away, gd.home].map((t,i) => `<button type="button" class="${i?"":"on"}" data-t="${i?E(t):""}">${E(i ? t : "Todos")}</button>`).join("")}</div>`
    + tbl(hd, act.map(row), "mb-p6 mb-proj") + (out.length ? `<h4>Fora do jogo <small>projeção original preservada só para consulta</small></h4>` + tbl(hd, out.map(row), "mb-p6 mb-out") : "");
}
function s7(gd, g){
  const bb = B.filter(b => b.g === gameKey(gd));
  const mrow = n => { const pl = g && g.players.find(x => x.n === n); return pl; };
  const rows = PICKS.filter(p => p.gd === gd).map(p => { const pl = mrow(p.n), mk = pl && pl.m && pl.m[p.m] && pl.m[p.m].mk;
    return tr([`<b>${E(p.n)}</b>`, `${E(MK[p.m])} · ${sideTxt(p.side)} ${n1(p.line)}`, mk && mk.available ? n1(mk.line) : "–", mk && mk.available ? `${od(mk.cons_over)} / ${od(mk.cons_under)}` : "–",
      mk && mk.available ? n1(mk.fair_line) : "–", mk && ok(mk.age_min) ? `${n0(mk.age_min)} min` : "–"]); });
  const mt = [...document.querySelectorAll("#mb-orig #mercado table")][0];
  const mr = mt ? [...mt.tBodies[0].rows].filter(r => r.textContent.includes(gameKey(gd))) : [];
  return (gd.head && gd.head.godds ? `<p>${E(gd.head.godds)}</p>` : "")
    + (rows.length ? `<h3>Linhas das seleções nas casas</h3>${tbl(["Jogador","Seleção","Linha principal da casa","Consenso mais / menos","Linha justa","Idade da cotação"], rows)}` : "")
    + (mr.length ? `<h3>Leitura do mercado</h3>${tbl([...mt.tHead.rows[0].cells].map(c => E(c.textContent)), mr.map(r => `<tr>${[...r.cells].map(c => `<td>${c.innerHTML}</td>`).join("")}</tr>`), "mb-clone")}` : "")
    + `<h3>Banca neste jogo</h3>${bb.length ? tbl(["Jogador","Mercado","Linha","Odd exigida pela banca","Odd disponível na casa","Stake","Situação"], bb.map(b => tr([`<b>${E(b.n)}</b>${b.multi ? ` <small>múltipla ${E(b.multi)}</small>` : ""}`, E(MK[b.m]||b.m), `${sideTxt(b.s)} ${n1(b.l)}`, od(b.om), avail(b), stake(b), situ(b)]))) : empty("Nenhuma linha deste jogo passou pela banca.")}`
    + tech("A leitura esportiva fica congelada antes da comparação com o mercado. Divergência com a casa não é, sozinha, oportunidade.");
}
function s8(gd){
  const ps = PICKS.filter(p => p.gd === gd);
  return ps.length ? `<ul class="mb-ol">${ps.map(p => `<li>${fc(p.n, p.t)} <b>${E(p.n)}</b> · ${E(MK[p.m])} ${sideTxt(p.side).toLowerCase()} ${n1(p.line)} · projeção ${n1(p.v3)} · chance ${p.prob}% (não validada) · ${situ(p.b)}</li>`).join("")}</ul><p class="mb-cap">A tabela com as fichas está no resumo do jogo, em Impacto individual.</p>` : empty("Sem seleção neste jogo.");
}
function s9(gd, g){
  const ps = PICKS.filter(p => p.gd === gd);
  if (!ps.length) return empty("Sem seleção neste jogo.");
  return ps.map(p => { const pl = g && g.players.find(x => x.n === p.n), x = pl && pl.m && pl.m[p.m], th = x && x.th && x.th[side(p.side)];
    return `<div class="mb-f9"><h3>${E(p.n)} · ${sideTxt(p.side).toLowerCase()} ${n1(p.line)} ${E(MK1[p.m])}</h3><ul>${(p.why||[]).map(w => `<li>${E(ren(String(w).split(" — origem")[0]))}</li>`).join("")}</ul>
      ${th ? `<p><b>Leitura esportiva:</b> ${E(String(th.integrated||"–").toLowerCase())}${th.integrated_why && th.integrated_why.length ? ` <small>· ${E(th.integrated_why[0])}</small>` : ""}</p>` : ""}
      ${x && x.cf && x.cf.length ? `<p><b>Condições presentes hoje:</b> ${x.cf.map(E).join("; ")}.</p>` : ""}</div>`; }).join("");
}
function s10(gd, g){
  const ps = PICKS.filter(p => p.gd === gd);
  const per = ps.map(p => { const pl = g && g.players.find(x => x.n === p.n), x = pl && pl.m && pl.m[p.m];
    const st = pl && pl.status && pl.status !== "available" ? [`boletim: ${STL[pl.status]||pl.status}`] : [];
    const fl = x && x.th && x.th[side(p.side)] ? (x.th[side(p.side)].flags||[]).map(f => f.t) : [];
    return [p, [...st, ...((x && x.inv) || [])], fl]; });
  const common = per.length > 1 ? per[0][1].filter(r => per.every(([,l]) => l.includes(r))) : [];
  const rows = per.map(([p, l, fl]) => tr([`<b>${E(p.n)}</b> <small>${E(MK1[p.m])}</small>`, E(l.filter(r => !common.includes(r)).join("; ") || "–"), E(fl.join("; ") || "–")]));
  return (common.length ? `<p><b>Comuns a todas as seleções:</b> ${E(common.join("; "))}.</p>` : "")
    + (rows.length ? tbl(["Seleção","Ressalvas próprias","Sinais contrários ao lado escolhido"], rows) : "")
    + `<ul class="mb-warn"><li>A chance exibida é a do Motor BDH e ainda <b>não está validada</b>: nas seleções oficiais, o acerto ficou abaixo da chance média (auditoria em andamento).</li>
      <li>Divergência entre o Motor BDH e a casa não é, sozinha, oportunidade.</li>${gd.started ? "<li>Jogo já iniciado: números congelados na última edição antes do início.</li>" : ""}</ul>`;
}
function gameView(gd){
  const g = ig(gd), h = gd.head || {}, T = h.teams || [], t = ab => T.find(x => x.ab === ab) || {};
  const brt = st => { const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(String(st)); if (!m) return "–";
    return new Date(Date.UTC(+m[1], +m[2]-1, +m[3], +m[4], +m[5])).toLocaleTimeString("pt-BR", {timeZone:"America/Sao_Paulo", hour:"2-digit", minute:"2-digit"}).replace(":", "h"); };
  const orig = g && g.origem ? `<p class="mb-orig">Análise detalhada da edição <b>${E(g.origem.edicao)}</b> das ${E(brt(g.origem.stamp))} (Brasília), a última gravada antes do início deste jogo.</p>` : "";
  return `<div class="mb-gv${gd.started ? " done" : ""}" id="g-${E(gd.id)}" data-mbg="${E(gd.id)}">
    <header class="mb-hero-g" style="--ta:${c1(gd.away)};--th:${c1(gd.home)}"><div class="mb-band"></div><div class="mb-mrow">
      ${[gd.away, gd.home].map((ab,i) => `<div class="mb-mt big${i?" r":""}" style="${tv(ab)}">${logo(ab,"xl")}<div><small class="mb-ven">${E(t(ab).venue||"")}</small><b>${E(tname(ab))}</b><small>${E(t(ab).record||"")} · ${E(t(ab).rank||"")} · ${E(t(ab).streak||"")}</small>${form(t(ab).last5)}</div></div>`).join(`<div class="mb-mc"><b>${E(gd.tip)}</b><small>${gd.started ? "iniciado" : "Brasília"}</small></div>`)}
      </div><div class="mb-mfoot">${godds(gd)}</div></header>
    <p class="mb-sub">${E(gd.ed||"")} · ${(gd.picks||[]).length} seleç${(gd.picks||[]).length === 1 ? "ão" : "ões"}</p>${orig}
    ${gameSummary(gd, g)}
    <h2 class="mb-h2">Análise por dimensão</h2>
    <nav class="mb-dtabs">${SHORT.map((x,i) => `<a href="#g-${E(gd.id)}-s${i+1}" data-mbj="${i+1}"${i === 0 ? ' class="on"' : ""}><b>${i+1}</b> ${E(x)}</a>`).join("")}</nav>
    <div class="mb-dims">${sec(gd.id,1,s1(gd,g))}${sec(gd.id,2,s2(gd,g))}${sec(gd.id,3,s3(gd,g))}${sec(gd.id,4,s4(gd,g))}${sec(gd.id,5,s5(gd,g))}
    ${sec(gd.id,6,s6(gd))}${sec(gd.id,7,s7(gd,g))}${sec(gd.id,8,s8(gd))}${sec(gd.id,9,s9(gd,g))}${sec(gd.id,10,s10(gd,g))}</div></div>`;
}

// ------------------------------------------------------------------ explorador: todos os jogadores e mercados
const EX = {g: "", t: "", m: "pts", q: "", only: false};
const fn = l => { const t = String(l||""), c = /Confirmed/.test(t); return /^titular/.test(t) ? (c ? "Titular confirmado" : "Titular esperado") : /quinteto|reserva/.test(t) ? "Reserva" : t.replace(/\s*\(.*\)$/, "") || "–"; };
function explorer(){
  const all = D.games.flatMap(gd => { const g = ig(gd); const ns = new Set([...((g && g.players)||[]).map(p => p.n), ...(D.search||[]).filter(s => s.g === `${gd.away} @ ${gd.home}`).map(s => s.n)]);
    return [...ns].map(n => ({gd, g, n, pl: g && g.players.find(p => p.n === n), s: SX.get(n)})); });
  const L = all.filter(r => (!EX.g || r.gd.id === EX.g) && (!EX.t || (r.pl ? r.pl.team : r.s && r.s.t) === EX.t) && (!EX.q || r.n.toLowerCase().includes(EX.q.toLowerCase())) && (!EX.only || isPick(r.n, EX.m)));
  const m = EX.m, teams = [...new Set(all.filter(r => !EX.g || r.gd.id === EX.g).map(r => r.pl ? r.pl.team : r.s && r.s.t).filter(Boolean))];
  const rows = L.map(r => { const x = r.pl && r.pl.m && r.pl.m[m], sm = r.s && r.s.m && r.s.m[m], W = x && x.id && x.id.w || {}, mk = x && x.mk, pk = PICKS.find(p => p.gd === r.gd && p.n === r.n && p.m === m);
    const st = (r.pl && r.pl.status) || (r.s && r.s.s);
    return [ (st === "out") ? 1 : 0, -((r.pl && r.pl.pm) || (r.s && r.s.mn) || 0), tr([`${fc(r.n, (r.pl && r.pl.team) || (r.s && r.s.t) || "")} <b>${E(r.n)}</b>${pk ? ` <span class="mb-dot">seleção</span>` : ""}`, tchip((r.pl && r.pl.team) || (r.s && r.s.t) || ""), `${logo(r.gd.away,"xs")}${logo(r.gd.home,"xs")} ${E(gameKey(r.gd))}`,
      st === "out" ? "Fora" : E(r.pl ? fn(r.pl.lineup) : "–"), stx(st), n1((r.pl && r.pl.pm) ?? (r.s && r.s.mn)),
      sm ? `<b>${n1(sm.v3)}</b>` : x && x.rf ? `<b>${n1(x.rf.v3)}</b>` : "–", sm ? `${n1(sm.p10)}–${n1(sm.p90)}` : "–",
      n1((W.temporada||{}).mean), n1((W.L10||{}).mean), n1((W.L5||{}).mean), mk && mk.available ? n1(mk.line) : "–",
      pk ? `${sideTxt(pk.side)} ${n1(pk.line)} · ${pk.prob}%` : "–"], "mb-x" + (st === "out" ? " mb-isout" : ""), dx(r.gd, r.n, m))]; })
    .sort((a,b) => a[0]-b[0] || a[1]-b[1]).map(r => r[2]);
  const btn = (k, v, lab) => `<button type="button" data-ek="${k}" data-ev="${E(v)}" class="${EX[k] === v ? "on" : ""}">${lab}</button>`;
  return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Explorar jogadores e mercados</h1>
    <p class="mb-sub">Todos os jogadores dos jogos da edição, selecionados ou não. Toque numa linha para abrir a ficha. Nada aqui é seleção nova: são os dados já gravados.</p></header>
    <div class="mb-bar"><div class="mb-filter">${btn("g","","Todos os jogos")}${D.games.map(gd => btn("g", gd.id, E(gameKey(gd)))).join("")}</div>
    <div class="mb-filter">${btn("t","","Todas as equipes")}${teams.map(t => btn("t", t, E(t))).join("")}</div>
    <div class="mb-filter">${Object.keys(MK).map(k => btn("m", k, E(MK[k]))).join("")}</div>
    <div class="mb-filter"><input id="mb-q" type="search" placeholder="Buscar jogador" value="${E(EX.q)}"><label><input type="checkbox" id="mb-only"${EX.only?" checked":""}> só seleções</label></div></div>
    <p class="mb-sub">${L.length} jogador${L.length === 1 ? "" : "es"} · ${E(MK[m])}${BASE.includes(m) ? "" : " (combinado: só dado observado; o Motor BDH não projeta combinados)"}</p>
    ${tbl(["Jogador","Equipe","Jogo","Função","Boletim","Min proj.","Projeção","Faixa 80%","Temporada","L10","L5","Linha da casa","Seleção"], rows, "mb-num mb-exp")}`;
}

// ------------------------------------------------------------------ radar de tendências: o universo inteiro, com as frequências já gravadas no nível esportivo
const RX = {g: "", m: "", s: "", f: "0.7", casa: true, lim: 200};
function radarView(){
  const R = [];
  D.games.forEach(gd => { const g = ig(gd); if (!g) return;
    g.players.forEach(p => Object.entries(p.m || {}).forEach(([m, x]) => ["Over","Under"].forEach(sd => { const t = x.th && x.th[sd]; if (!t || !ok(t.level)) return;
      const hs = (x.mk && x.mk.sides && x.mk.sides[sd]) || {}; R.push({gd, p, m, x, sd, t, hs}); }))); });
  const F = R.filter(r => (!RX.g || r.gd.id === RX.g) && (!RX.m || r.m === RX.m) && (!RX.s || r.sd === RX.s) && (!ok(+RX.f) || +RX.f === 0 || (ok(r.t.f10) && r.t.f10 >= +RX.f)) && (!RX.casa || r.hs.available))
    .sort((a,b) => (b.t.f10||0) - (a.t.f10||0) || (b.t.f||0) - (a.t.f||0));
  const fb = f => `<span class="mb-fb"><i style="width:${ok(f) ? (100*f).toFixed(0) : 0}%"></i></span> ${pc(f)}`;
  const rows = F.slice(0, RX.lim).map(r => { const pk = PICKS.find(q => q.gd === r.gd && q.n === r.p.n && q.m === r.m && side(q.side) === r.sd && Number(q.line) === Number(r.t.level));
    const pk2 = pk ? null : PICKS.find(q => q.gd === r.gd && q.n === r.p.n && q.m === r.m && side(q.side) === r.sd);
    return tr([`${fc(r.p.n, r.p.team)} <b>${E(r.p.n)}</b> ${tchip(r.p.team)}${pk ? ` <span class="mb-dot">seleção</span>` : pk2 ? ` <small>seleção em outra linha: ${sideTxt(pk2.side).toLowerCase()} ${n1(pk2.line)}</small>` : ""}`, `${logo(r.gd.away,"xs")}${logo(r.gd.home,"xs")} ${E(gameKey(r.gd))}`,
      E(MK[r.m]||r.m), `${r.sd === "Over" ? "Mais de" : "Menos de"} <b>${n1(r.t.level)}</b>`, fb(r.t.f), fb(r.t.f10), fb(r.t.f5),
      r.hs.available ? `${n1(r.hs.line)} · ${od(r.hs.odd)}` : "<small>sem casa</small>", E(r.t.integrated || "–")], "mb-x", dx(r.gd, r.p.n, r.m, r.sd, r.t.level)); });
  const sel = (k, opts) => `<div class="mb-filter">${opts.map(([v,l]) => `<button type="button" data-rk="${k}" data-rv="${E(v)}" class="${RX[k] === v ? "on" : ""}">${l}</button>`).join("")}</div>`;
  return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Radar de oportunidades</h1>
    <p class="mb-sub">Todos os jogadores e mercados com nível esportivo gravado, selecionados ou não. As frequências são as já gravadas pelo Motor BDH no nível esportivo. Frequência histórica não é probabilidade nem seleção.</p></header>
    <div class="mb-bar">${sel("g", [["","Todos os jogos"], ...D.games.map(gd => [gd.id, E(gameKey(gd))])])}${sel("m", [["","Todos os mercados"], ...Object.keys(MK).map(k => [k, E(MK[k])])])}
    ${sel("s", [["","Mais e menos"],["Over","Mais de"],["Under","Menos de"]])}${sel("f", [["0","L10: qualquer"],["0.6","L10 ≥ 60%"],["0.7","L10 ≥ 70%"],["0.8","L10 ≥ 80%"]])}
    <div class="mb-filter"><label><input type="checkbox" id="mb-rcasa"${RX.casa ? " checked" : ""}> só com linha da casa</label></div></div>
    <p class="mb-sub">${F.length} leitura${F.length === 1 ? "" : "s"}${F.length > RX.lim ? ` (mostrando ${RX.lim})` : ""} · ordem: frequência no L10</p>
    ${tbl(["Jogador","Jogo","Mercado","Nível esportivo","Temporada","L10","L5","Linha da casa · odd","Leitura integrada"], rows, "mb-radar")}
    ${F.length > RX.lim ? `<p class="mb-more2"><button type="button" data-more="radar">Mostrar mais ${Math.min(200, F.length - RX.lim)}</button> <button type="button" data-more="radar-all">Mostrar todas (${F.length})</button></p>` : ""}
    ${note("Temporada, L10 e L5 = parcela dos jogos acima (mais de) ou abaixo (menos de) do nível esportivo. A linha e a odd da casa podem ser diferentes do nível esportivo. Toque numa linha para abrir a ficha.")}`;
}

// ------------------------------------------------------------------ defesa: mapa de calor com as posições já gravadas
const DX = {k: "coletiva"};
function defView(){
  const T = []; D.games.forEach(gd => { const g = ig(gd); if (!g || !g.dl) return;
    [[g.away, gd.away, gd.home], [g.home, gd.home, gd.away]].forEach(([att, ab, dab]) => T.push({gd, dab, ab, L: defFaced(g, att) || {}})); });
  const LAY = [...new Set(T.flatMap(t => BASE.flatMap(m => (t.L[m]||[]).filter(l => rpos(l.rank) != null).map(l => l.k))))];
  const labOf = k => { for (const t of T) for (const m of BASE) { const l = (t.L[m]||[]).find(x => x.k === k); if (l) return String(l.lab).replace(/\s*\(.*\)$/, ""); } return k; };
  const k = LAY.includes(DX.k) ? DX.k : LAY[0];
  const ms = Object.keys(MK).filter(m => T.some(t => (t.L[m]||[]).some(l => l.k === k)));
  const rows = T.map(t => tr([`${logo(t.dab,"sm")} <b>${E(tname(t.dab))}</b><br><small>contra o ataque de ${E(t.ab)} · ${E(gameKey(t.gd))}</small>`,
    ...ms.map(m => { const l = (t.L[m]||[]).find(x => x.k === k); return l ? {h: `<b>${E(String(l.rank).replace(/ que (mais|menos) cede/, " $1"))}</b><br><small>${E(String(l.val).split(" · ")[0])}</small>`, a: heatA(l.rank)} : "–"; })]));
  return `<h2 class="mb-h2">Defesas do dia: mapa de calor</h2>
    <p class="mb-sub">Posição de cada defesa do dia na concessão, por mercado, entre 30 equipes (as mesmas leituras da dimensão Interação de cada jogo).</p>
    <div class="mb-bar"><div class="mb-filter">${LAY.map(x => `<button type="button" data-dk="${E(x)}" class="${x === k ? "on" : ""}">${E(labOf(x))}</button>`).join("")}</div></div>
    <p class="mb-legend"><span class="mb-sw" style="background:rgba(232,131,58,.55)"></span> cede mais · <span class="mb-sw" style="background:rgba(59,111,182,.55)"></span> cede menos · a cor mostra só a posição na concessão; não é confiança, aprovação nem risco.</p>
    ${T.length ? tbl(["Defesa", ...ms.map(m => E(MK[m]))], rows, "mb-hm") : empty("Sem leitura da defesa nesta edição.")}
    ${note("Uma defesa permissiva não favorece automaticamente todos os jogadores: veja a ficha de cada jogador.")}`;
}

// ------------------------------------------------------------------ mercado, disponibilidade, múltipla e edição completa
const clone = sel => { const el = document.querySelector("#mb-orig " + sel); if (!el) return ""; const c = el.cloneNode(true); c.removeAttribute("id"); c.querySelectorAll("[id]").forEach(x => x.removeAttribute("id")); return c.outerHTML; };
function marketView(){
  const gOf = b => D.games.find(gd => gameKey(gd) === b.g) || null;
  const TM = new Map(); [I, IX].forEach(J => ((J && J.games) || []).forEach(g => (g.players||[]).forEach(p => TM.set(p.n, p.team))));
  const rows = B.filter(b => !b.multi).map(b => { const gd = gOf(b), tm = TM.get(b.n) || (SX.get(b.n) || {}).t || "";
    return tr([`${fc(b.n, tm)} <b>${E(b.n)}</b> ${tm ? tchip(tm) : ""}`, gd ? `${logo(gd.away,"xs")}${logo(gd.home,"xs")} ${E(gameKey(gd))}` : "–", E(MK[b.m]||b.m), `${sideTxt(b.s)} <b>${n1(b.l)}</b>`,
      od(b.om), avail(b), stake(b), situ(b)], gd ? "mb-x" : "", gd ? dx(gd, b.n, b.m, b.s, b.l) : ""); });
  return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Mercado</h1>
    <p class="mb-sub">Decisões da banca desta edição e leituras de mercado gravadas. Não mudam projeções nem seleções.</p></header>
    <h2 class="mb-h2">Banca</h2>${rows.length ? tbl(["Jogador","Jogo","Mercado","Linha","Odd exigida pela banca","Odd disponível na casa","Stake","Situação"], rows, "mb-sel") : empty("Sem decisões da banca nesta edição.")}
    ${D.multi ? l3("Múltipla da manhã (simulação)", `<div class="mb-legacy">${clone("#p-multi .wrap") || empty("Sem múltipla nesta edição.")}</div>`) : ""}
    <details class="mb-more"><summary><h2 class="mb-h2">Leitura de mercado e disponibilidade (edição original)</h2></summary><div class="mb-legacy">${clone("#mercado") || empty("Sem leitura de mercado nesta edição.")}${clone("#disponibilidade") || ""}</div></details>`;
}
function multiView(){ return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Múltipla (simulação)</h1></header><div class="mb-legacy">${clone("#p-multi .wrap") || empty("Sem múltipla nesta edição.")}</div>`; }

// ------------------------------------------------------------------ montagem
document.body.classList.add("mb-on");
const app = document.createElement("div"); app.id = "mb-app";
const orig = document.createElement("div"); orig.id = "mb-orig";
[...document.body.childNodes].forEach(n => { if (!(n.nodeType === 1 && n.tagName === "SCRIPT")) orig.appendChild(n); });
document.body.prepend(orig); document.body.prepend(app);
// menu lateral por finalidade; no celular vira gaveta
const NAV = [["", [["visao", "◧", "Visão geral"]]],
  ["Jogos", D.games.map(gd => [`jogo-${gd.id}`, `${logo(gd.away,"xs")}${logo(gd.home,"xs")}`, `${E(gameKey(gd))} <small>${E(gd.tip)}</small>`, gd.started])],
  ["Análise", [["explorar", "⌕", "Jogadores"], ["radar", "◎", "Radar de oportunidades"], ["mercado", "$", "Mercado"]]],
  ["Desempenho", [["resultados", "✓", "Resultados"], ["auditoria", "▤", "Auditoria"]]],
  ["", [["tecnico", "☰", "Arquivo técnico"]]]];
const dm = /^(\d{2})\/(\d{2})\/(\d{4})/.exec(String(D.meta.date||"")), dObj = dm ? new Date(+dm[3], +dm[2]-1, +dm[1]) : null;
const WD = ["DOM","SEG","TER","QUA","QUI","SEX","SÁB"];
const slots = [...new Set(D.games.map(gd => gd.tip))];
const cal = `<div class="mb-cal">${dObj ? `<span class="mb-day on"><small>${WD[dObj.getDay()]}</small><b>${dm[1]}/${dm[2]}</b><em>rodada</em></span>` : ""}
  ${slots.map(t => `<span class="mb-slot"><b>${E(t)}</b>${D.games.filter(gd => gd.tip === t).map(gd => `<a href="#m-jogo-${E(gd.id)}" class="mb-sg${gd.started ? " done" : ""}">${logo(gd.away,"xs")}${logo(gd.home,"xs")}<span>${E(gameKey(gd))}</span></a>`).join("")}</span>`).join("")}</div>`;
app.innerHTML = `<aside class="mb-side"><div class="mb-brandx"><b>Motor BDH</b><small>Inteligência esportiva NBA</small></div>
  ${NAV.map(([h, L]) => `<div class="mb-ng">${h ? `<h6>${E(h)}</h6>` : ""}${L.map(([k, ic, l, st]) => `<a href="#m-${E(k)}" data-tab="${E(k)}"${st ? ' class="done"' : ""}><span class="mb-ic">${ic}</span><span>${l}</span></a>`).join("")}</div>`).join("")}
  <div class="mb-sfoot"><button type="button" id="mb-theme" aria-label="Alternar modo claro e escuro"><span class="mb-ic">◐</span><span>Modo escuro</span></button>
  <small>Edição ${E(String(D.meta.kind||"").split(" · ")[0])} · ${E(D.meta.gen)}</small></div></aside>
  <div class="mb-scrim"></div>
  <div class="mb-col0"><header class="mb-tbar"><button type="button" class="mb-burger" aria-label="Menu">☰</button>${cal}
    <input type="search" id="mb-gq" placeholder="Buscar jogador" aria-label="Buscar jogador"></header>
  ${SEM ? `<div class="mb-aviso"><b>Análise detalhada indisponível nesta execução.</b> ${IX && IX.games && IX.games.length ? "Jogos já iniciados mostram a última análise gravada antes do início; nos demais, " : ""}identidade, interação, roteiro, minutos e fundamentação ficam sem dados; projeções, seleções e mercado são os desta execução.</div>` : ""}
  <main id="mb-main"></main><footer class="mb-foot">Números do Motor BDH, sem alteração. Chance do Motor BDH não validada. Odd teórica do motor = equilíbrio do modelo (1 ÷ chance), não é cotação nem a odd exigida pela banca. Confronto direto, adversários semelhantes e histórico são contexto e não entram na projeção. Cores das equipes são identidade, não sinal. Escudos carregados do CDN da NBA no navegador (monograma nas cores se falhar); jogadores com iniciais nas cores da franquia. Fonte: ${E(D.file||"")}.</footer></div>`;
// tema claro/escuro, guardado só neste navegador
const setTheme = d => { document.body.classList.toggle("mb-dark", d); const t = $("mb-theme"); if (t) t.lastElementChild.textContent = d ? "Modo claro" : "Modo escuro"; try { localStorage.setItem("mb-theme", d ? "dark" : "light"); } catch (e) {} };
let th0 = null; try { th0 = localStorage.getItem("mb-theme"); } catch (e) {}
setTheme(th0 === "dark");
app.addEventListener("click", e => {
  if (e.target.closest("#mb-theme")) return setTheme(!document.body.classList.contains("mb-dark"));
  if (e.target.closest(".mb-burger")) return document.body.classList.toggle("mb-nav-open");
  if (e.target.closest(".mb-scrim") || e.target.closest(".mb-side a")) document.body.classList.remove("mb-nav-open");
});
app.addEventListener("keydown", e => { if (e.target.id === "mb-gq" && e.key === "Enter") { EX.q = e.target.value; EX.g = ""; EX.t = ""; views.explorar.innerHTML = explorer(); location.hash = "#m-explorar"; route(); } });
const main = $("mb-main");
// as guias de jogo ficam montadas (a conferência e os links internos dependem delas); as demais vistas são montadas ao abrir
const views = {};
D.games.forEach(gd => { const v = document.createElement("div"); v.className = "mb-view"; v.dataset.view = `jogo-${gd.id}`; v.innerHTML = gameView(gd); main.appendChild(v); views[`jogo-${gd.id}`] = v; });
const mk = (k, f) => { const v = document.createElement("div"); v.className = "mb-view"; v.dataset.view = k; v.innerHTML = f(); main.appendChild(v); views[k] = v; return v; };
mk("visao", overview); mk("mercado", marketView); mk("radar", radarView); mk("resultados", resultsView); mk("auditoria", auditView); mk("tecnico", techView); mk("explorar", explorer);
// rótulos das colunas para a leitura empilhada no celular
function labels(root){ root.querySelectorAll("table.mb-sel").forEach(t => { const h = [...t.tHead.rows[0].cells].map(c => c.textContent);
  [...t.tBodies[0].rows].filter(r => r.classList.contains("mb-x")).forEach(r => [...r.cells].forEach((c,i) => c.dataset.l = h[i] || "")); }); }
labels(main);
// dimensões em abas: uma de cada vez
function openDim(el, scroll){ if (!el) return; const box = el.parentNode, gv = el.closest(".mb-gv");
  box.querySelectorAll(":scope > .mb-s").forEach(x => x.classList.toggle("on", x === el));
  gv.querySelectorAll(".mb-dtabs a").forEach(a => a.classList.toggle("on", a.dataset.mbj === el.dataset.sec));
  if (scroll) gv.querySelector(".mb-dtabs").scrollIntoView({block:"start"}); }
function route(){
  let k = (location.hash || "").replace(/^#/, "");
  if (/^g-.+-s\d+$/.test(k)) { const el = $(k); if (el) { const v = el.closest(".mb-view"); show(v.dataset.view, false); openDim(el, true); return; } }
  if (k === "m-completa" || (k && !k.startsWith("m-") && document.querySelector("#mb-orig #p-" + k))) { document.body.classList.add("mb-show-orig"); markTab("tecnico"); window.scrollTo(0,0); return; }
  k = k.replace(/^m-/, "");
  k = {defesa: "tecnico", multi: "mercado"}[k] || k;
  const ex = /^explorar-(.+)$/.exec(k); if (ex) { EX.g = ex[1]; EX.t = ""; views.explorar.innerHTML = explorer(); k = "explorar"; }
  show(views[k] ? k : "visao", true);
}
function markTab(k){ app.querySelectorAll(".mb-side a[data-tab]").forEach(a => a.classList.toggle("on", a.dataset.tab === k)); }
function show(k, top){ document.body.classList.remove("mb-show-orig"); Object.entries(views).forEach(([kk, v]) => v.classList.toggle("on", kk === k)); markTab(k); if (top) window.scrollTo(0,0); }
addEventListener("hashchange", route);
// filtros
main.addEventListener("click", e => {
  const b = e.target.closest("[data-ek]");
  if (b) { EX[b.dataset.ek] = b.dataset.ev; if (b.dataset.ek === "g") EX.t = ""; views.explorar.innerHTML = explorer(); relabel(views.explorar); return; }
  const f = e.target.closest(".mb-filter[data-ft] button");
  if (f) { const box = f.parentNode; box.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === f));
    box.parentNode.querySelectorAll("table.mb-proj tbody tr, table.mb-out tbody tr").forEach(r => r.classList.toggle("mb-hide", !!f.dataset.t && !r.cells[0].textContent.includes(" " + f.dataset.t))); return; }
  const rk = e.target.closest("[data-rk]"); if (rk) { RX[rk.dataset.rk] = rk.dataset.rv; RX.lim = 200; views.radar.innerHTML = radarView(); relabel(views.radar); return; }
  const dk = e.target.closest("[data-dk]"); if (dk) { DX.k = dk.dataset.dk; views.tecnico.innerHTML = techView(); relabel(views.tecnico); return; }
  const mo = e.target.closest("[data-more]"); if (mo) { const k = mo.dataset.more;
    if (k.startsWith("radar")) { RX.lim = k === "radar-all" ? 1e9 : RX.lim + 200; views.radar.innerHTML = radarView(); relabel(views.radar); }
    else { RS.lim = k === "res-all" ? 1e9 : RS.lim + 150; views.resultados.innerHTML = resultsView(); } return; }
  const rs = e.target.closest("[data-rsk]"); if (rs) { RS.r = rs.dataset.rsk; RS.lim = 150; views.resultados.innerHTML = resultsView(); return; }
  const j = e.target.closest(".mb-dtabs [data-mbj]"); if (j) { e.preventDefault(); openDim($(j.getAttribute("href").slice(1)), false); }
});
main.addEventListener("input", e => { if (e.target.id === "mb-rq") { RS.q = e.target.value; RS.lim = 150; const pos = e.target.selectionStart; views.resultados.innerHTML = resultsView(); const q = $("mb-rq"); q.focus(); q.setSelectionRange(pos, pos); return; }
  if (e.target.id === "mb-q") { EX.q = e.target.value; const pos = e.target.selectionStart; views.explorar.innerHTML = explorer(); const q = $("mb-q"); q.focus(); q.setSelectionRange(pos, pos); } });
main.addEventListener("change", e => { if (e.target.id === "mb-only") { EX.only = e.target.checked; views.explorar.innerHTML = explorer(); }
  if (e.target.id === "mb-techon") document.body.classList.toggle("mb-tech-on", e.target.checked);
  if (e.target.id === "mb-rcasa") { RX.casa = e.target.checked; views.radar.innerHTML = radarView(); relabel(views.radar); } });
// a página original fica completa na guia "Edição completa"; a volta para o Motor BDH é pelo menu de cima
const back = document.createElement("a"); back.href = "#m-visao"; back.className = "mb-back"; back.textContent = "← Voltar ao Motor BDH"; orig.prepend(back);
document.title = "Motor BDH";
route();
relabel(document.body);
let busy = false;
new MutationObserver(ms => { if (busy) return; busy = true; try { ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 ? relabel(n) : (n.nodeType === 3 && relabel(n.parentNode||document.body)))); } finally { busy = false; } })
  .observe(document.body, {childList:true, subtree:true});
})();
