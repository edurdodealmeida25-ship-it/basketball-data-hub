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
const TEAMS = {ATL:["Atlanta Hawks","atl"],BOS:["Boston Celtics","bos"],BKN:["Brooklyn Nets","bkn"],CHA:["Charlotte Hornets","cha"],CHI:["Chicago Bulls","chi"],
  CLE:["Cleveland Cavaliers","cle"],DAL:["Dallas Mavericks","dal"],DEN:["Denver Nuggets","den"],DET:["Detroit Pistons","det"],GSW:["Golden State Warriors","gs"],
  HOU:["Houston Rockets","hou"],IND:["Indiana Pacers","ind"],LAC:["LA Clippers","lac"],LAL:["Los Angeles Lakers","lal"],MEM:["Memphis Grizzlies","mem"],
  MIA:["Miami Heat","mia"],MIL:["Milwaukee Bucks","mil"],MIN:["Minnesota Timberwolves","min"],NOP:["New Orleans Pelicans","no"],NYK:["New York Knicks","ny"],
  OKC:["Oklahoma City Thunder","okc"],ORL:["Orlando Magic","orl"],PHI:["Philadelphia 76ers","phi"],PHX:["Phoenix Suns","phx"],POR:["Portland Trail Blazers","por"],
  SAC:["Sacramento Kings","sac"],SAS:["San Antonio Spurs","sa"],TOR:["Toronto Raptors","tor"],UTA:["Utah Jazz","utah"],WAS:["Washington Wizards","wsh"]};
const tname = ab => (TEAMS[ab]||[ab])[0];
// escudo: arquivo estático público da ESPN; sem acesso, fica a sigla
const logo = (ab, cls="") => `<span class="mb-logo ${cls}" data-ab="${E(ab)}">${TEAMS[ab]?`<img alt="" loading="lazy" src="https://a.espncdn.com/i/teamlogos/nba/500/${TEAMS[ab][1]}.png" onerror="this.remove()">`:""}<i>${E(ab)}</i></span>`;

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

// ------------------------------------------------------------------ peças de interface
const tbl = (hd, rows, cls="") => `<div class="mb-tw"><table class="mb-t ${cls}"><thead><tr>${hd.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
const tr = (cells, cls="", at="") => `<tr${at}${cls?` class="${cls}"`:""}>${cells.map(c => `<td>${c}</td>`).join("")}</tr>`;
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
const avail = b => b && ok(b.odd) ? `${od(b.odd)} <small>${E(b.casa||"")}</small>` : `<small>sem preço na linha</small>`;
const sec = (gid, i, body) => `<section class="mb-s" id="g-${gid}-s${i}" data-sec="${i}"><h2><span class="mb-n">${i}</span>${E(SECS[i-1])}</h2>${body}</section>`;

// ------------------------------------------------------------------ dossiê de um jogador × mercado (seleção ou não)
function dossier(gd, n, m){
  const g = ig(gd), pl = g && g.players.find(x => x.n === n), x = pl && pl.m && pl.m[m], s = SX.get(n), sm = s && s.m && s.m[m];
  const pk = PICKS.find(p => p.gd === gd && p.n === n && p.m === m);
  const opp = pl ? (String(pl.tid) === String(g.home) ? g.an : g.hn) : (s && s.o) || "";
  const oppId = pl ? (String(pl.tid) === String(g.home) ? g.away : g.home) : null;
  const P = [];
  // 1. produção habitual e recente
  if (x && x.id && x.id.w) {
    const W = x.id.w, Mn = x.id.min || {};
    P.push(["Produção habitual e recente", tbl(["Janela","Jogos","Média","Mediana","Faixa 10–90%","Minutos"],
      ["temporada","L10","L5"].filter(k => W[k]).map(k => tr([k === "temporada" ? "Temporada" : k, n0(W[k].n), `<b>${n1(W[k].mean)}</b>`, n1(W[k].med), `${n1(W[k].q10)}–${n1(W[k].q90)}`, n1((Mn[k]||{}).mean)]))) +
      (x.an && x.an["1"] ? note(E(ren(x.an["1"]))) : "")]);
  } else if (s) P.push(["Produção habitual e recente", empty("Sem série detalhada deste jogador nesta edição.")]);
  // 2. últimos jogos
  if (pl && pl.log && pl.log.rows && pl.log.rows.length) {
    const C = pl.log.cols, ix = k => C.indexOf(k), rows = pl.log.rows.slice(-10).reverse();
    const cols = ["d","opp","h","min","pts","reb","ast","fg3m","fga","fg3a","fta","mar"];
    P.push(["Últimos 10 jogos", tbl(["Data","Adv.","Local","Min","Pts","Reb","Ast","3PM","FGA","3PA","FTA","Placar"],
      rows.map(r => tr(cols.map(k => { const v = r[ix(k)]; if (k === "h") return v ? "casa" : "fora"; if (k === "mar") return sg(v,0);
        if (k === "min") return n1(v); if (["d","opp"].includes(k)) return E(v); const hi = (BASE.includes(m) && k === m) || (m.length > 2 && m.includes(k[0]) && ["pts","reb","ast"].includes(k));
        return hi ? `<b>${n0(v)}</b>` : n0(v); }))), "mb-num")]);
  }
  // 3. histórico de confrontos
  const h2 = (x && x.op && x.op.h2h) || [];
  P.push(["Histórico contra " + E(opp), h2.length ? tbl(["Data","Valor","Minutos"], h2.map(r => tr([E(r.d), `<b>${n1(r.v)}</b>`, n1(r.min)]))) +
    (pk && pk.h2h && pk.h2h.length ? note(`Na linha da seleção: bateu ${pk.h2h.filter(r => r[2]).length} de ${pk.h2h.length}.`) : "")
    : empty("Sem jogo anterior contra este adversário na base.")]);
  // 4. adversários semelhantes
  const sim = x && x.op && x.op.sim;
  P.push(["Contra adversários semelhantes", (sim ? `<p>${E(sim.txt)}</p>` + tbl(["Jogadores","Jogos","Relação com a própria média","Minutos","Volume","Estabilidade"],
      [tr([n0(sim.players), n0(sim.n), pc(sim.ratio), pc(sim.r_min), pc(sim.r_vol), E(sim.stability||"–")])]) : "") +
    (pk && pk.sim && pk.sim.rows && pk.sim.rows.length ? `<h4>Defesas parecidas que ele enfrentou</h4>` + tbl(["Data","Adversário","Valor"], pk.sim.rows.map(r => tr(r.map(E)))) : "") ||
    empty("Sem leitura de adversários semelhantes para este mercado.")]);
  // 5. defesa atual
  const L = g && g.dl && oppId && g.dl[oppId] && g.dl[oppId][m];
  P.push([`Defesa de ${E(opp)} neste mercado`, L && L.length ? tbl(["Camada","Leitura","Posição"], L.map(l => tr([E(l.lab), `${E(l.val)}${l.note?`<br><small>${E(l.note)}</small>`:""}`, `<b>${E(l.rank)}</b>`])))
    + (pk && pk.rank ? note(pk.rank.map(r => `${E(r[0])}: ${E(r[1])}`).join(" · ") + " (por posição)") : "") : empty("Sem leitura da defesa para este mercado.")]);
  // 6. minutos e oportunidades
  if (pl && pl.opps) {
    const O = pl.opps, ks = Object.keys(O).filter(k => O[k] && typeof O[k] === "object" && ok(O[k].min));
    const R = [["Minutos","min",n1],["Arremessos (FGA)","fga",n1],["Tentativas de 3","fg3a",n1],["Lances livres","fta",n1],["Parcela dos FGA da equipe","fga_share",pc],
      ["Aproveitamento (TS%)","ts",pc],["3P%","p3",pc],["Assistências","ast",n1],["Rebotes","reb",n1],["Rebotes ofensivos","oreb",n1],["Rebotes defensivos","dreb",n1]];
    P.push(["Minutos e oportunidades de produção", tbl(["", ...ks.map(k => k === "temporada" ? "Temporada" : E(k))], R.filter(([,k]) => ks.some(w => ok(O[w][k])))
      .map(([lab,k,f]) => tr([lab, ...ks.map(w => f(O[w][k]))]))) +
      `<p><b>Hoje:</b> ${E(pl.lineup||"–")} · ${n1(pl.pm)} min projetados · boletim: ${E(STL[pl.status]||pl.status||"–")}</p>` +
      (pl.rv && pl.rv.kind ? note(`Mudança de regime (${E(pl.rv.kind)}, desde ${E(pl.rv.start)}, ${pl.rv.n_post} jogos): ${E((pl.rv.metrics && pl.rv.metrics[m] && pl.rv.metrics[m].txt) || "")}`) : "")]);
  }
  // 7. fundamentação esportiva
  const F = [];
  if (pk && pk.why) F.push(`<h4>Por que entrou</h4><ul>${pk.why.map(w => `<li>${E(ren(String(w).split(" — origem")[0]))}</li>`).join("")}</ul>`);
  if (x && x.an) F.push(`<h4>Perguntas da análise</h4>${tbl(["Pergunta","Resposta"], Object.keys(x.an).sort((a,b) => a-b).map(k => tr([E(Q[k]||k), E(ren(x.an[k]))])), "mb-qa")}`);
  if (x && x.re && x.re.groups && x.re.groups.length) F.push(`<h4>Por roteiro do jogo</h4>` + tbl(["Situação no fim","Jogos","Força da amostra","Minutos","Valor médio"], x.re.groups.map(r => tr([E(r.lab), n0(r.n), E(r.band), n1(r.mins), n1(r.v)]))));
  if (x && x.cf && x.cf.length) F.push(`<h4>Condições presentes hoje</h4><ul>${x.cf.map(c => `<li>${E(ren(c))}</li>`).join("")}</ul>`);
  if (x && x.td) F.push(`<h4>Condições do jogo de hoje</h4>` + tbl(["Condição","Hoje"], Object.entries(x.td).map(([k,v]) => tr([E(k), E(v)]))));
  P.push(["Fundamentação esportiva", F.join("") || empty("Sem fundamentação detalhada nesta edição.")]);
  // 8. evidências contrárias e riscos
  const R = [];
  if (x && x.th) for (const sd of ["Over","Under"]) { const t = x.th[sd]; if (!t) continue;
    R.push(tr([sd === "Over" ? "Mais de" : "Menos de", `${n1(t.level)}`, `<b>${E(t.integrated||"–")}</b>${t.integrated_why&&t.integrated_why.length?`<br><small>${E(t.integrated_why.join("; "))}</small>`:""}`,
      (t.flags||[]).map(f => E(f.t)).join("; ") || "–"])); }
  const ex = x && x.ex ? Object.entries(x.ex).flatMap(([sd, L]) => (L||[]).map(r => tr([sd === "Over" ? "Mais de" : "Menos de", E(r.d), n1(r.v), n1(r.min), E(r.cls), E((r.f||[]).map(f => f.t).join("; "))]))) : [];
  P.push(["Evidências contrárias e riscos", (R.length ? tbl(["Lado","Nível esportivo","Leitura integrada","Sinais contrários"], R) : "") +
    (x && x.inv && x.inv.length ? `<h4>O que invalida a leitura</h4><ul>${x.inv.map(i => `<li>${E(i)}</li>`).join("")}</ul>` : "") +
    (ex.length ? `<h4>Jogos fora do padrão</h4>` + tbl(["Lado","Data","Valor","Min","Classificação","Fatores"], ex) : "") || empty("Sem evidência contrária registrada.")]);
  // 9. linhas e preços
  const LP = [];
  const lad = (sm && sm.lad) || [];
  if (lad.length) LP.push(`<h4>Escada de linhas do Motor BDH <small>(chance não validada)</small></h4>` + tbl(["Linha","Chance de mais de","Odd mínima (mais)","Chance de menos de","Odd mínima (menos)"],
    lad.map(([l, p]) => { const b1 = bOf(n, m, "Over", l), b2 = bOf(n, m, "Under", l);
      return tr([`<b>${n1(l)}</b>`, pc(p), od(1/p), pc(1-p), od(1/(1-p))], (pk && Number(pk.line) === Number(l)) ? "mb-hl" : ""); })));
  const mk = x && x.mk;
  if (mk && mk.available) LP.push(`<h4>Mercado</h4>` + tbl(["Linha principal da casa","Consenso mais / menos","Linha justa","Justa mais / menos","Idade da cotação","Capturas"],
    [tr([n1(mk.line), `${od(mk.cons_over)} / ${od(mk.cons_under)}`, n1(mk.fair_line), `${od(mk.fair_over)} / ${od(mk.fair_under)}`, ok(mk.age_min) ? `${n0(mk.age_min)} min` : "–", n0(mk.n_caps)])]));
  const bb = B.filter(b => b.n === n && b.m === m);
  if (bb.length) LP.push(`<h4>Banca</h4>` + tbl(["Linha","Odd exigida","Odd disponível","Stake","Situação"], bb.map(b => tr([`${sideTxt(b.s)} ${n1(b.l)}`, od(b.om), avail(b), stake(b), situ(b)]))));
  P.push(["Linhas e preços", LP.join("") || empty("Sem linhas registradas para este mercado.")]);
  const head = `<div class="mb-dh"><b>${E(n)}</b> <span>${E(pl ? pl.team : (s && s.t) || "")} contra ${E(opp)} · ${E(MK[m]||m)}${pk ? ` · seleção: ${E(pk.txt)}` : ""}</span></div>`;
  return head + `<div class="mb-dg">${P.map(([t,b]) => `<div class="mb-p"><h3>${t}</h3>${b}</div>`).join("")}</div>`;
}
// linha expansível: clique abre o dossiê logo abaixo
document.addEventListener("click", e => {
  const r = e.target.closest("tr[data-dx]"); if (!r || e.target.closest("a")) return;
  const nx = r.nextElementSibling;
  if (nx && nx.classList.contains("mb-dx")) { nx.remove(); r.classList.remove("open"); return; }
  const [gid, n, m] = JSON.parse(r.dataset.dx), gd = D.games.find(g => g.id === gid);
  const row = document.createElement("tr"); row.className = "mb-dx";
  row.innerHTML = `<td colspan="${r.children.length}">${dossier(gd, n, m)}</td>`; r.after(row); r.classList.add("open"); relabel(row);
});
const dx = (gd, n, m) => ` data-dx='${E(JSON.stringify([gd.id, n, m]))}'`;

// ------------------------------------------------------------------ visão geral
function overview(){
  const ap = B.filter(b => b.orig === "selecao" && b.dec === "aprovada").length, cd = B.filter(b => b.orig === "selecao" && b.dec === "condicional").length;
  const fig = (v, l) => `<div class="mb-fig"><b>${v}</b><span>${l}</span></div>`;
  const conf = D.games.map(gd => { const h = gd.head || {}, T = h.teams || [];
    const t = ab => T.find(x => x.ab === ab) || {};
    return `<a class="mb-game${gd.started ? " done" : ""}" href="#m-jogo-${E(gd.id)}">
      <div class="mb-gt">${[gd.away, gd.home].map(ab => `<div class="mb-team">${logo(ab)}<div><b>${E(tname(ab))}</b><small>${E(t(ab).record||"")} · ${E(t(ab).rank||"")} · ${E(t(ab).venue||"")}</small></div></div>`).join(`<span class="mb-at">@</span>`)}</div>
      <div class="mb-gm"><b>${E(gd.tip)}</b><small>${gd.started ? "iniciado" : "início (Brasília)"}</small><small>${(gd.picks||[]).length} seleç${(gd.picks||[]).length === 1 ? "ão" : "ões"}</small></div></a>`; }).join("");
  const rows = PICKS.map(p => tr([`${logo(p.t,"sm")} <a href="#m-jogo-${E(p.gd.id)}">${E(gameKey(p.gd))}</a> <small>${E(p.gd.tip)}</small>`,
    `<b>${E(p.n)}</b> <small>${E(p.t)}</small>`, E(MK[p.m]||p.m), `${sideTxt(p.side)} <b>${n1(p.line)}</b>`, n1(p.v3), `${p.prob}%`, E(p.odd),
    avail(p.b), stake(p.b), situ(p.b)], "mb-x" + (p.gd.started ? " done" : ""), dx(p.gd, p.n, p.m)));
  const ch = (D.changes||[]).length ? `<div class="mb-box"><b>Boletim: ${D.changes.length} mudança${D.changes.length>1?"s":""} desde a manhã</b>${tbl(["Jogador","Equipe","Jogo","Antes","Agora"],
    D.changes.map(c => tr([E(c.n), E(c.t), E(c.g), E(STL[c.de]||c.de), stx(c.para)])))}</div>` : "";
  return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>${E(D.meta.date)} · Edição ${E(String(D.meta.kind||"").split(" · ")[0])}</h1>
    <p class="mb-sub">Atualizado às ${E(D.meta.gen)} (Brasília) · ${E(String(D.meta.kind||"").split(" · ").slice(1).join(" · ")||"")}</p></header>
    <div class="mb-figs">${fig(D.games.length, "jogos")}${fig(PICKS.length, "seleções esportivas")}${fig(ap, "aprovadas pela banca")}${fig(cd, "condicionais")}</div>
    ${ch}
    <h2 class="mb-h2">Seleções da edição</h2>
    <p class="mb-legend"><span class="mb-sit ap">Aprovada pela banca</span> stake definido · <span class="mb-sit cd">Condicional</span> só entra se a casa pagar a odd indicada · <span class="mb-sit none">Sem stake</span> seleção esportiva sem aposta, com o motivo · Chance do Motor BDH ainda não validada.</p>
    ${PICKS.length ? tbl(["Jogo","Jogador","Mercado","Linha","Projeção","Chance (não validada)","Odd mínima","Odd disponível","Stake","Situação"], rows, "mb-sel") : empty("Nenhuma seleção esportiva nesta edição.")}
    ${note("Toque numa linha para abrir a ficha do jogador: produção, confrontos, adversários semelhantes, defesa, minutos, fundamentação, riscos e preços.")}
    <h2 class="mb-h2">Confrontos</h2><div class="mb-games">${conf}</div>`;
}

// ------------------------------------------------------------------ jogo: dez seções
function s1(gd, g){
  const h = gd.head || {}, T = h.teams || [];
  const t = ab => T.find(x => x.ab === ab) || {};
  const tt = tbl(["", ...[gd.away, gd.home].map(ab => `${logo(ab,"sm")} ${E(ab)}`)], [["Mando","venue"],["Campanha","record"],["Posição","rank"],["Últimos 5","last5"],["Sequência","streak"]]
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
  const row = (lab, k, k10, f=n1) => tr([lab, ...T.flatMap(([,t]) => [f(t[k]), k10 ? f(t[k10]) : ""])]);
  return tbl(["", ...T.flatMap(([ab]) => [`${E(ab)} temporada`, `${E(ab)} últimos 10`])], [
    tr(["Campanha (vitórias / jogos)", ...T.flatMap(([,t]) => [`${t.w ?? "–"} / ${t.n ?? "–"}`, ""])]),
    row("Ritmo (posses por 48 min)", "pace", "pace10"), row("Ataque (pontos por 100 posses)", "ortg", "ortg10"), row("Defesa (pontos cedidos por 100)", "drtg", "drtg10"),
    row("Tentativas de 3 por jogo", "fg3a"), row("Cestas assistidas", "ast_rate", null, pc), row("Rebote ofensivo", "oreb", null, pc), row("Perdas de bola por jogo", "tov")], "mb-cmp mb-num")
    + note("Comportamento habitual das equipes (dado observado).");
}
function s3(gd, g){
  if (!g || !g.dl) return empty("Sem leitura da defesa adversária nesta edição.");
  const Zc = {peso_cede:"defesa favorável", peso_restringe:"defesa contrária", peso_misto:"leitura mista", peso_insuficiente:"informação insuficiente"};
  return `<div class="mb-cols">${[[g.away, gd.away, g.home, gd.home], [g.home, gd.home, g.away, gd.away]].map(([id, ab, oid, oab]) => {
    const L = g.dl[oid] || {}, layers = [...new Set(BASE.flatMap(m => (L[m]||[]).map(l => l.k)))];
    const lab = k => { for (const m of BASE) { const l = (L[m]||[]).find(x => x.k === k); if (l) return String(l.lab).replace(/\s*\(.*\)$/, ""); } return k; };
    const rows = BASE.filter(m => (L[m]||[]).length).map(m => tr([E(MK[m]), ...layers.map(k => { const l = (L[m]||[]).find(x => x.k === k);
      return l ? `<b>${E(l.rank)}</b><br><small>${E(String(l.val).replace(/do que esses ataques costumavam produzir/,"do habitual dos ataques"))}</small>` : "–"; })]));
    const pls = g.players.filter(p => String(p.tid) === String(id) && p.proj), cnt = {}; let sem = 0;
    for (const p of pls) { const c = p.zn && p.zn.compat; const ws = c ? Object.keys(Zc).map(k => [k, c[k]]).filter(([,v]) => ok(v)) : [];
      if (!ws.length) { sem++; continue; } const [k] = ws.sort((a,b) => b[1]-a[1])[0]; cnt[k] = (cnt[k]||0) + 1; }
    const z = Object.keys(Zc).filter(k => cnt[k]).map(k => tr([Zc[k], n0(cnt[k])]));
    return `<div><h3>${logo(ab,"sm")} ${E(ab)} ataca a defesa de ${E(oab)}</h3>${rows.length ? tbl(["Mercado", ...layers.map(k => E(lab(k)))], rows) : empty("Sem amostra.")}
      <h4>Zonas de arremesso</h4>${z.length ? tbl(["Leitura das zonas","Jogadores"], z.concat(sem ? [tr(["sem dado de zonas", n0(sem)])] : [])) : empty("Informação insuficiente: sem dado de zonas nesta edição.")}</div>`; }).join("")}</div>
    ${note("Posição na concessão do adversário. Uma defesa permissiva não favorece automaticamente todos os jogadores: veja a ficha de cada jogador.")}`;
}
function s4(gd, g){
  const c = g && g.ctx;
  if (!c || !c.available) return empty("Sem projeção de roteiro nesta edição.");
  const tier = k => c.tiers && c.tiers[k] ? `<small>${E(c.tiers[k])}</small>` : "";
  return tbl(["Posses esperadas","Ritmo esperado",`Pontos ${E(gd.away)}`,`Pontos ${E(gd.home)}`,`Margem esperada de ${E(gd.home)}`,"Cenário"],
    [tr([`${n1(c.poss)} ${tier("poss")}`, `${n1(c.pace)} ${tier("pace")}`, `${n1(c.pts_away)} ${tier("pts")}`, `${n1(c.pts_home)} ${tier("pts")}`, sg(c.exp_margin_home), `<b>${E(c.script||"–")}</b>`])])
    + note(`${E(String(c.note||"").replace(/^Potencial do confronto \([^)]*\):\s*/,""))} Cenários alternativos e risco de placar elástico entram como incerteza, não como previsão.`);
}
function s5(gd, g){
  if (!g) return empty("Sem dados de rotação nesta edição.");
  return [[g.away, gd.away], [g.home, gd.home]].map(([id, ab]) => {
    const t = g.teams[id] || {}, lu = t.lineup || {}, conf = lu.status === "Confirmed";
    const P = g.players.filter(p => String(p.tid) === String(id)).sort((a,b) => (b.pm||0) - (a.pm||0));
    const out = P.filter(p => p.status === "out"), act = P.filter(p => p.status !== "out");
    const role = p => (lu.starters||[]).includes(p.n) ? (conf ? "Titular confirmado" : "Titular esperado") : "Reserva";
    const o = p => p.opps || {}, mm = (p, w) => (o(p)[w]||{}).min;
    const rows = act.sort((a,b) => (role(a) === "Reserva") - (role(b) === "Reserva") || (b.pm||0) - (a.pm||0)).map(p => tr([`<b>${E(p.n)}</b>`, role(p), stx(p.status), `<b>${n1(p.pm)}</b>`, n1(mm(p,"temporada")), n1(mm(p,"L10")),
      p.rv && p.rv.kind ? `${E(p.rv.kind)} <small>desde ${E(p.rv.start)}, ${n0(p.rv.n_post)} j</small>` : "–"]));
    const outs = out.map(p => tr([`<b>${E(p.n)}</b>`, `<span class="mb-st s-out">fora</span>`, n1(p.pm), n1(mm(p,"temporada")), n1(mm(p,"L10"))]));
    const red = (t.redistribution||[]);
    const absN = (t.absences||[]).filter(a => a.st === "out").map(a => a.n);
    const redHtml = absN.map(nm => { const r = red.find(x => x.n === nm);
      if (!r || !r.n_without || !(r.rows||[]).length) return `<h4>Sem ${E(nm)}</h4>${empty(`Informação insuficiente: ${r && r.n_without ? `${n0(r.n_without)} jogo${r.n_without === 1 ? "" : "s"}` : "nenhum jogo"} da equipe sem ele na amostra. Não significa ausência de influência.`)}`;
      return `<h4>Sem ${E(nm)} <small>${n1(r.mpg)} min por jogo · ${n0(r.n_without)} jogos da equipe sem ele</small></h4>` +
        tbl(["Companheiro","Jogos com","Jogos sem","Δ Min","Δ Pts","Δ Reb","Δ Ast","Δ FGA","Δ 3PA","Δ FTA"], r.rows.map(x => tr([E(x.n), n0(x.n_with), x.n_without < 3 ? `${n0(x.n_without)} <small>amostra curta</small>` : n0(x.n_without),
          sg(x.d_mins), sg(x.d_pts), sg(x.d_reb), sg(x.d_ast), sg(x.d_fga), sg(x.d_fg3a), sg(x.d_fta)])), "mb-num"); }).join("");
    return `<h3>${logo(ab,"sm")} ${E(tname(ab))} <small>escalação ${conf ? "confirmada" : lu.starters && lu.starters.length ? "esperada" : "não divulgada"}</small></h3>
      ${tbl(["Jogador","Função hoje","Boletim","Min projetados","Min temporada","Min últimos 10","Mudança de regime"], rows, "mb-min")}
      ${outs.length ? `<h4>Desfalques <small>fora da rotação de hoje; projeção original preservada só para consulta</small></h4>${tbl(["Jogador","Situação","Min projetados (original)","Min temporada","Min últimos 10"], outs, "mb-min2 mb-out")}` : ""}
      ${absN.length ? `<h4 class="mb-sub4">Redistribuição pelos desfalques</h4>${redHtml}` : ""}`; }).join("<hr>")
    + note("Redistribuição = diferença média do companheiro nos jogos da equipe sem o desfalque (descritivo). Menos de 3 jogos sem ele = amostra curta.");
}
function s6(gd){
  const ps = (D.search||[]).filter(s => s.g === `${gd.away} @ ${gd.home}`);
  const cell = (s, k) => { const m = s.m && s.m[k]; if (!m) return "–"; const AI = {pts:1,reb:2,ast:3,fg3m:4}; const aj = s.a ? s.a[AI[k]] : null;
    return `<b>${n1(m.v3)}</b>${ok(aj) && Math.abs(aj - m.v3) >= 0.05 ? ` <small class="mb-aj">aj. ${n1(aj)}</small>` : ""}<br><small>${n1(m.p10)}–${n1(m.p90)}</small>`; };
  const row = s => tr([`<b>${E(s.n)}</b> <small>${E(s.t)}</small>${isPick(s.n) ? ` <span class="mb-dot" title="tem seleção">seleção</span>` : ""}`, stx(s.s), `${n1(s.mn)}${s.a && ok(s.a[0]) && Math.abs(s.a[0]-s.mn) >= 0.05 ? ` <small class="mb-aj">aj. ${n1(s.a[0])}</small>` : ""}`, ...BASE.map(k => cell(s, k))]);
  const act = ps.filter(s => s.s !== "out").sort((a,b) => (b.mn||0) - (a.mn||0)), out = ps.filter(s => s.s === "out");
  const hd = ["Jogador","Boletim","Min","Pontos","Rebotes","Assistências","Cestas de 3"];
  return note("Projeção do Motor BDH e faixa de 80% (10–90%). \"aj.\" = cenário ajustado aos desfalques, só informação. A chance de cada linha (não validada) está na ficha do jogador e no explorador.")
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
    + `<h3>Banca neste jogo</h3>${bb.length ? tbl(["Jogador","Mercado","Linha","Odd exigida","Odd disponível","Stake","Situação"], bb.map(b => tr([`<b>${E(b.n)}</b>${b.multi ? ` <small>múltipla ${E(b.multi)}</small>` : ""}`, E(MK[b.m]||b.m), `${sideTxt(b.s)} ${n1(b.l)}`, od(b.om), avail(b), stake(b), situ(b)]))) : empty("Nenhuma linha deste jogo passou pela banca.")}`
    + note("A leitura esportiva fica congelada antes da comparação com o mercado. Divergência com a casa não é, sozinha, oportunidade.");
}
function s8(gd){
  const ps = PICKS.filter(p => p.gd === gd);
  return (ps.length ? tbl(["Jogador","Mercado","Linha","Projeção","Mediana","Min","Chance (não validada)","Odd mínima","Odd disponível","Stake","Situação"],
    ps.map(p => tr([`<b>${E(p.n)}</b> <small>${E(p.t)}</small>`, E(MK[p.m]), `${sideTxt(p.side)} <b>${n1(p.line)}</b>`, n1(p.v3), n1(p.med), n1(p.mn), `${p.prob}%`, E(p.odd), avail(p.b), stake(p.b), situ(p.b)], "mb-x", dx(gd, p.n, p.m))), "mb-sel") : empty("Sem seleção neste jogo."))
    + note(`Toque numa seleção para abrir a ficha completa. Para investigar outros jogadores e mercados deste jogo, use o <a href="#m-explorar-${E(gd.id)}">explorador</a>.`);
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
    <header class="mb-ghead">${[gd.away, gd.home].map(ab => `<div class="mb-team big">${logo(ab)}<div><b>${E(tname(ab))}</b><small>${E(t(ab).record||"")} · ${E(t(ab).rank||"")}</small></div></div>`).join(`<div class="mb-vs"><b>${E(gd.tip)}</b><small>${gd.started ? "iniciado" : "Brasília"}</small></div>`)}</header>
    <p class="mb-sub">${E(gd.ed||"")} · ${(gd.picks||[]).length} seleç${(gd.picks||[]).length === 1 ? "ão" : "ões"}</p>${orig}
    <nav class="mb-nav">${SHORT.map((s,i) => `<a href="#g-${E(gd.id)}-s${i+1}" data-mbj="${i+1}"><b>${i+1}</b> ${E(s)}</a>`).join("")}</nav>
    ${sec(gd.id,1,s1(gd,g))}${sec(gd.id,2,s2(gd,g))}${sec(gd.id,3,s3(gd,g))}${sec(gd.id,4,s4(gd,g))}${sec(gd.id,5,s5(gd,g))}
    ${sec(gd.id,6,s6(gd))}${sec(gd.id,7,s7(gd,g))}${sec(gd.id,8,s8(gd))}${sec(gd.id,9,s9(gd,g))}${sec(gd.id,10,s10(gd,g))}</div>`;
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
    return [ (st === "out") ? 1 : 0, -((r.pl && r.pl.pm) || (r.s && r.s.mn) || 0), tr([`<b>${E(r.n)}</b>${pk ? ` <span class="mb-dot">seleção</span>` : ""}`, E((r.pl && r.pl.team) || (r.s && r.s.t) || ""), E(gameKey(r.gd)),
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

// ------------------------------------------------------------------ mercado, disponibilidade, múltipla e edição completa
const clone = sel => { const el = document.querySelector("#mb-orig " + sel); if (!el) return ""; const c = el.cloneNode(true); c.removeAttribute("id"); c.querySelectorAll("[id]").forEach(x => x.removeAttribute("id")); return c.outerHTML; };
function marketView(){
  return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Mercado, banca e disponibilidade</h1>
    <p class="mb-sub">Leituras experimentais gravadas pela edição. Não mudam projeções nem seleções.</p></header>
    <div class="mb-legacy">${clone("#mercado") || empty("Sem leitura de mercado nesta edição.")}${clone("#disponibilidade") || ""}</div>`;
}
function multiView(){ return `<header class="mb-hero"><div class="mb-brand">Motor BDH</div><h1>Múltipla (simulação)</h1></header><div class="mb-legacy">${clone("#p-multi .wrap") || empty("Sem múltipla nesta edição.")}</div>`; }

// ------------------------------------------------------------------ montagem
document.body.classList.add("mb-on");
const app = document.createElement("div"); app.id = "mb-app";
const orig = document.createElement("div"); orig.id = "mb-orig";
[...document.body.childNodes].forEach(n => { if (!(n.nodeType === 1 && n.tagName === "SCRIPT")) orig.appendChild(n); });
document.body.prepend(orig); document.body.prepend(app);
const tabs = [["visao","Visão geral"], ...D.games.map(gd => [`jogo-${gd.id}`, `${gameKey(gd)} <small>${E(gd.tip)}</small>`, gd.started]), ["explorar","Explorar jogadores"], ["mercado","Mercado e banca"]]
  .concat(D.multi ? [["multi","Múltipla (simulação)"]] : []).concat([["completa","Edição completa"]]);
app.innerHTML = `<nav class="mb-top"><span class="mb-logo-t">Motor BDH</span>${tabs.map(([k,l,st]) => `<a href="#m-${E(k)}" data-tab="${E(k)}"${st?' class="done"':""}>${l}</a>`).join("")}</nav>
  ${SEM ? `<div class="mb-aviso"><b>Análise detalhada indisponível nesta execução.</b> ${IX && IX.games && IX.games.length ? "Jogos já iniciados mostram a última análise gravada antes do início; nos demais, " : ""}identidade, interação, roteiro, minutos e fundamentação ficam sem dados; projeções, seleções e mercado são os desta execução.</div>` : ""}
  <main id="mb-main"></main><footer class="mb-foot">Números do Motor BDH, sem alteração. Chance do Motor BDH não validada. Odd mínima = odd teórica de equilíbrio do modelo, não é cotação de casa. Confronto direto, adversários semelhantes e histórico são contexto e não entram na projeção. Fonte: ${E(D.file||"")}.</footer>`;
const main = $("mb-main");
// as guias de jogo ficam montadas (a conferência e os links internos dependem delas); as demais vistas são montadas ao abrir
const views = {};
D.games.forEach(gd => { const v = document.createElement("div"); v.className = "mb-view"; v.dataset.view = `jogo-${gd.id}`; v.innerHTML = gameView(gd); main.appendChild(v); views[`jogo-${gd.id}`] = v; });
const mk = (k, f) => { const v = document.createElement("div"); v.className = "mb-view"; v.dataset.view = k; v.innerHTML = f(); main.appendChild(v); views[k] = v; return v; };
mk("visao", overview); mk("mercado", marketView); if (D.multi) mk("multi", multiView); mk("explorar", explorer);
// rótulos das colunas para a leitura empilhada no celular
function labels(root){ root.querySelectorAll("table.mb-sel").forEach(t => { const h = [...t.tHead.rows[0].cells].map(c => c.textContent);
  [...t.tBodies[0].rows].filter(r => r.classList.contains("mb-x")).forEach(r => [...r.cells].forEach((c,i) => c.dataset.l = h[i] || "")); }); }
labels(main);
function route(){
  let k = (location.hash || "").replace(/^#/, "");
  if (/^g-.+-s\d+$/.test(k)) { const el = $(k); if (el) { const v = el.closest(".mb-view"); show(v.dataset.view, false); el.scrollIntoView({block:"start"}); return; } }
  if (k === "m-completa" || (k && !k.startsWith("m-") && document.querySelector("#mb-orig #p-" + k))) { document.body.classList.add("mb-show-orig"); markTab("completa"); window.scrollTo(0,0); return; }
  k = k.replace(/^m-/, "");
  const ex = /^explorar-(.+)$/.exec(k); if (ex) { EX.g = ex[1]; EX.t = ""; views.explorar.innerHTML = explorer(); k = "explorar"; }
  show(views[k] ? k : "visao", true);
}
function markTab(k){ app.querySelectorAll(".mb-top a").forEach(a => a.classList.toggle("on", a.dataset.tab === k)); const a = app.querySelector(`.mb-top a[data-tab="${k}"]`); if (a) a.scrollIntoView({inline:"nearest", block:"nearest"}); }
function show(k, top){ document.body.classList.remove("mb-show-orig"); Object.entries(views).forEach(([kk, v]) => v.classList.toggle("on", kk === k)); markTab(k); if (top) window.scrollTo(0,0); }
addEventListener("hashchange", route);
// filtros
main.addEventListener("click", e => {
  const b = e.target.closest("[data-ek]");
  if (b) { EX[b.dataset.ek] = b.dataset.ev; if (b.dataset.ek === "g") EX.t = ""; views.explorar.innerHTML = explorer(); relabel(views.explorar); return; }
  const f = e.target.closest(".mb-filter[data-ft] button");
  if (f) { const box = f.parentNode; box.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === f));
    box.parentNode.querySelectorAll("table.mb-proj tbody tr, table.mb-out tbody tr").forEach(r => r.classList.toggle("mb-hide", !!f.dataset.t && !r.cells[0].textContent.includes(" " + f.dataset.t))); return; }
  const j = e.target.closest(".mb-nav [data-mbj]"); if (j) { e.preventDefault(); const el = $(j.getAttribute("href").slice(1)); if (el) el.scrollIntoView({block:"start"}); }
});
main.addEventListener("input", e => { if (e.target.id === "mb-q") { EX.q = e.target.value; const pos = e.target.selectionStart; views.explorar.innerHTML = explorer(); const q = $("mb-q"); q.focus(); q.setSelectionRange(pos, pos); } });
main.addEventListener("change", e => { if (e.target.id === "mb-only") { EX.only = e.target.checked; views.explorar.innerHTML = explorer(); } });
// a página original fica completa na guia "Edição completa"; a volta para o Motor BDH é pelo menu de cima
const back = document.createElement("a"); back.href = "#m-visao"; back.className = "mb-back"; back.textContent = "← Voltar ao Motor BDH"; orig.prepend(back);
document.title = "Motor BDH";
route();
relabel(document.body);
let busy = false;
new MutationObserver(ms => { if (busy) return; busy = true; try { ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 ? relabel(n) : (n.nodeType === 3 && relabel(n.parentNode||document.body)))); } finally { busy = false; } })
  .observe(document.body, {childList:true, subtree:true});
})();
