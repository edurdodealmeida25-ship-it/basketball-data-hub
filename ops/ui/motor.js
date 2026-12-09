(async()=>{
// Relatório único do Motor BDH (Eduardo, 09/12): reorganiza a guia de cada jogo em 10 seções e padroniza a nomenclatura.
// Só exibe o que a edição já gravou (dados do relatório enxuto + análise detalhada); não recalcula nada e não muda seleções.
const $ = id => document.getElementById(id);
const E = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const n1 = (x,d=1) => x==null||!isFinite(x) ? "–" : Number(x).toLocaleString("pt-BR",{minimumFractionDigits:d,maximumFractionDigits:d});
const pc = x => x==null||!isFinite(x) ? "–" : Math.round(100*x)+"%";
const sg = (x,d=1) => x==null||!isFinite(x) ? "–" : (x>0?"+":"")+n1(x,d);
const MK = {pts:"Pontos",reb:"Rebotes",ast:"Assistências",fg3m:"Cestas de 3"};
const STL = {available:"disponível",probable:"provável",questionable:"em dúvida",doubtful:"improvável",out:"fora"};
const SECS = ["Contexto esportivo","Identidade","Interação entre as equipes","Roteiro provável","Minutos, rotações e oportunidades",
  "Projeções e probabilidades","Inteligência de mercado","Oportunidades identificadas","Fundamentação das seleções","Riscos e ressalvas"];

const SHORT = ["Contexto","Identidade","Interação","Roteiro","Minutos","Projeções","Mercado","Oportunidades","Fundamentação","Riscos"];

// ------------------------------------------------------------------ nomenclatura única (só texto exibido)
const REN = [[/média V7\.1 \(([\d.,]+); V3 ([\d.,]+)\)/g,"média do Motor BDH ($1; projeção $2)"],[/motor congelado \(V3 \+ V7\.1\)/g,"Motor BDH"],[/\(V3 \+ V7\.1\)/g,"(Motor BDH)"],[/V3 \+ V7\.1/g,"Motor BDH"],[/V3\/V7\.1/g,"Motor BDH"],
  [/\bdo V7\.1\b/g,"do Motor BDH"],[/\bdo V3\b/g,"do Motor BDH"],[/\bV7\.1\b/g,"Motor BDH"],[/\bV3\b/g,"Motor BDH"],
  [/\s?INTEL-1\.\d\b/g,""],[/^Inteligência esportiva$/,"Análise detalhada do Motor BDH"],[/^Inteligência$/,"Análise detalhada"],
  [/chance média do modelo/g,"chance média do Motor BDH (não validada)"],[/a chance do modelo/g,"a chance do Motor BDH (não validada)"],
  [/^Múltipla$/,"Múltipla (simulação)"]];
const SKIP = new Set(["SCRIPT","STYLE","TEXTAREA","INPUT"]);
function relabel(root){
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {acceptNode: n => SKIP.has(n.parentNode && n.parentNode.nodeName) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT});
  const ns = []; while (w.nextNode()) ns.push(w.currentNode);
  for (const n of ns) { let t = n.nodeValue, o = t; for (const [a,b] of REN) t = t.replace(a,b); if (t !== o) n.nodeValue = t; }
  root.querySelectorAll && root.querySelectorAll("[title]").forEach(e => { let t = e.title, o = t; for (const [a,b] of REN) t = t.replace(a,b); if (t !== o) e.title = t; });
}

// ------------------------------------------------------------------ dados da análise detalhada (mesmo bloco da aba)
const unz = async el => { const bin = Uint8Array.from(atob(el.textContent.trim()), c => c.charCodeAt(0));
  return JSON.parse(await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream("gzip"))).text()); };
let I = null, IX = null;
try { if ($("bdh-intel")) I = await unz($("bdh-intel")); } catch (e) { I = null; }
try { if ($("bdh-intel-motor")) IX = await unz($("bdh-intel-motor")); } catch (e) { IX = null; }
const SEM = !I;   // a execução atual não tem análise detalhada
if (IX && IX.games && IX.games.length) I = {games: [...((I && I.games) || []), ...IX.games]};
const D = window.BDH_D || null;
const GD = {}; const ig = gid => { const d = GD[gid]; return I && d ? I.games.find(g => g.an === d.away && g.hn === d.home) : null; };

function sec(i, body){ return `<section class="mb-s" id="mb-${i}"><h2><span class="mb-n">${i}</span>${E(SECS[i-1])}</h2>${body}</section>`; }
const none = t => `<p class="note">${E(t)}</p>`;
const tbl = (hd, rows) => `<div class="tw"><table><thead><tr>${hd.map(h=>`<th>${E(h)}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;

function identity(g){
  if (!g) return none("Sem análise detalhada nesta edição.");
  const T = [[g.away,g.an],[g.home,g.hn]].map(([id,n]) => [n, g.teams[id]||{}]);
  const row = (lab, k, k10, f=n1) => [E(lab), ...T.map(([,t]) => `${f(t[k])}${k10?` <small class="mu">L10 ${f(t[k10])}</small>`:""}`)];
  return `<div class="mb-id">` + tbl(["", ...T.map(([n]) => n)], [
    row("Campanha (jogos / vitórias)", "n", null, x => x ?? "–").map((c,i)=> i ? `${c} / ${T[i-1][1].w ?? "–"}` : c),
    row("Ritmo (posses por 48 min)", "pace", "pace10"), row("Ataque (pontos por 100 posses)", "ortg", "ortg10"), row("Defesa (pontos cedidos por 100)", "drtg", "drtg10"),
    row("Tentativas de 3 por jogo", "fg3a"), row("Cestas assistidas", "ast_rate", null, pc), row("Rebote ofensivo", "oreb", null, pc), row("Perdas de bola por jogo", "tov")]) + `</div>` +
    `<p class="note">Comportamento habitual das equipes na temporada e nos últimos 10 jogos (dado observado).</p>`;
}

function interaction(g){
  if (!g || !g.dl) return none("Sem leitura da defesa adversária nesta edição.");
  const out = [];
  for (const [id, n, opp] of [[g.away, g.an, g.hn], [g.home, g.hn, g.an]]) {
    const L = g.dl[id] || {};
    const cells = Object.keys(MK).map(m => { const ly = (L[m]||[]).find(l => l.k === "relativa") || (L[m]||[])[0]; return ly ? `${E(MK[m])}: <b>${E(ly.rank)}</b> <small class="mu">${E(String(ly.val||"").replace(/do que esses ataques costumavam produzir/,"do habitual dos ataques"))}</small>` : null; }).filter(Boolean);
    // zonas.compat: peso_cede / peso_restringe / peso_misto / peso_insuficiente = parcela do perfil do jogador em cada leitura da defesa.
    // Cada jogador entra na categoria de maior peso; sem compatibilidade calculada = sem dado (nunca zero).
    const Zc = {peso_cede:"defesa favorável", peso_restringe:"defesa contrária", peso_misto:"leitura mista", peso_insuficiente:"informação insuficiente"};
    const pls = g.players.filter(p => p.tid == id && p.proj);
    const cnt = {}; let semZ = 0;
    for (const p of pls) {
      const c = p.zn && p.zn.compat;
      if (!c) { semZ++; continue; }
      const ws = Object.keys(Zc).map(k => [k, c[k]]).filter(([,v]) => v != null && isFinite(v));
      if (!ws.length) { semZ++; continue; }
      const [k] = ws.sort((a,b) => b[1]-a[1])[0]; cnt[k] = (cnt[k]||0) + 1;
    }
    const zt = Object.keys(Zc).filter(k => cnt[k]).map(k => `${cnt[k]} com ${Zc[k]}`);
    const zTxt = zt.length ? `Zonas de arremesso (categoria de maior peso no perfil de cada jogador): ${zt.join(", ")}${semZ?`; ${semZ} sem dado de zonas`:""} (descritivo).`
      : pls.length ? "Zonas de arremesso: sem dado nesta edição." : "";
    out.push(`<div class="mb-c"><h3>${E(n)} contra a defesa de ${E(opp)}</h3>${cells.length?`<ul>${cells.map(c=>`<li>${c}</li>`).join("")}</ul>`:none("sem amostra")}${zTxt?`<p class="note">${E(zTxt)}</p>`:""}</div>`);
  }
  return `<div class="mb-g">${out.join("")}</div><p class="note">Ranking da concessão do adversário ajustada aos ataques que ele enfrentou. Uma defesa permissiva não favorece automaticamente todos os jogadores: o detalhe por jogador está na análise detalhada.</p>`;
}

function script(g){
  const c = g && g.ctx;
  if (!c || !c.available) return none("Sem projeção de roteiro nesta edição.");
  return `<div class="mb-f">${[[n1(c.poss),"posses esperadas"],[n1(c.pace),"ritmo esperado"],[`${n1(c.pts_away)} × ${n1(c.pts_home)}`,`pontos (${g.an} × ${g.hn})`],[sg(c.exp_margin_home),`margem esperada de ${g.hn}`]]
    .map(([v,l])=>`<div><b>${E(v)}</b><span>${E(l)}</span></div>`).join("")}</div><p><b>Cenário:</b> ${E(c.script||"–")}.</p><p class="note">${E(String(c.note||"").replace(/^Potencial do confronto \([^)]*\):\s*/,""))} Cenários alternativos e risco de placar elástico entram como incerteza, não como previsão.</p>`;
}

function minutes(g){
  if (!g) return none("Sem dados de rotação nesta edição.");
  const parts = [];
  for (const [id, n] of [[g.away, g.an], [g.home, g.hn]]) {
    const t = g.teams[id] || {}, lu = t.lineup || {};
    const red = (t.redistribution || []).map(r => `<li>Sem <b>${E(r.n)}</b> (${n1(r.mpg)} min/j${r.n_without!=null?`, ${r.n_without} jogos sem ele`:""}): ${(r.rows||[]).filter(x=>Math.abs(x.d_mins||0)>=2||Math.abs(x.d_pts||0)>=2).slice(0,3).map(x=>`${E(x.n)} ${sg(x.d_mins)} min, ${sg(x.d_pts)} pts`).join("; ")||"sem mudança relevante nos companheiros"}</li>`).join("");
    const reg = g.players.filter(p => p.tid == id && p.rv && p.rv.kind).slice(0,4).map(p => `<li><b>${E(p.n)}</b>: ${E(p.rv.kind)} (desde ${E(p.rv.start||"–")}${p.rv.n_post!=null?`, ${p.rv.n_post} jogos`:""})</li>`).join("");
    const top = g.players.filter(p => p.tid == id && p.proj && p.pm != null).sort((a,b)=>b.pm-a.pm).slice(0,8).map(p => `${E(p.n)} ${n1(p.pm)}${p.status&&p.status!=="available"?` <small class="mu">(${E(STL[p.status]||p.status)})</small>`:""}`).join(" · ");
    parts.push(`<div class="mb-c"><h3>${E(n)}</h3><p><b>Escalação:</b> ${lu.starters&&lu.starters.length?E(lu.starters.join(", "))+` <small class="mu">(${E(lu.status==="Confirmed"?"confirmada":"esperada")})</small>`:"ainda não divulgada"}</p>
      <p><b>Minutos projetados:</b> ${top||"–"}</p>${red?`<p><b>Redistribuição pelos desfalques:</b></p><ul>${red}</ul>`:""}${reg?`<details class="mb-d"><summary>Mudanças de regime</summary><ul>${reg}</ul></details>`:""}</div>`);
  }
  return `<div class="mb-g">${parts.join("")}</div><p class="note">Exposição (minutos) e oportunidade (volume do time) vêm antes da participação e da eficiência individual. Redistribuição = diferença média nos jogos sem o desfalque (descritivo, amostra pequena).</p>`;
}

function grounds(gid, picks){
  const g = ig(gid);
  if (!picks.length) return none("Sem seleção neste jogo.");
  return picks.map(p => {
    const pl = g && g.players.find(x => x.n === p.n), x = pl && pl.m && pl.m[p.m], th = x && x.th && x.th[/^over|^mais/i.test(p.side)?"Over":"Under"];
    return `<div class="mb-c"><h3>${E(p.n)} · ${E(/^over|^mais/i.test(p.side)?"mais de":"menos de")} ${n1(p.line)} ${E(MK[p.m]||p.m)}</h3>
      <ul>${(p.why||[]).map(w=>`<li>${E(String(w).split(" — origem")[0])}</li>`).join("")}</ul>
      ${th?`<p class="mb-v"><span class="mb-chip ${/inconclus/i.test(th.integrated||"")?"mb-cq":/contr|desfav/i.test(th.integrated||"")?"mb-cn":"mb-cy"}">Leitura esportiva: ${E(String(th.integrated||"–").toLowerCase())}</span>${th.integrated_why&&th.integrated_why.length?` <small class="mu">${E(th.integrated_why[0])}</small>`:""}</p>`:""}</div>`;
  }).join("");
}

function risks(gid, picks, started){
  const g = ig(gid), per = [];
  for (const p of picks) {
    const pl = g && g.players.find(x => x.n === p.n), x = pl && pl.m && pl.m[p.m];
    const st = pl && pl.status && pl.status !== "available" ? [`boletim: ${STL[pl.status]||pl.status}`] : [];
    per.push([p, [...st, ...((x && x.inv) || [])]]);
  }
  // ressalva presente em todas as seleções aparece uma vez; cada seleção mostra só o que é dela
  const common = per.length > 1 ? per[0][1].filter(r => per.every(([,l]) => l.includes(r))) : [];
  const own = per.map(([p,l]) => [p, l.filter(r => !common.includes(r))]);
  const out = own.some(([,l]) => l.length) ? own.map(([p,l]) => `<li><b>${E(p.n)} (${E(MK[p.m]||p.m)}):</b> ${E(l.join("; ")||"sem ressalva própria")}</li>`)
    : per.length ? [`<li>Nenhuma ressalva própria de uma seleção nesta edição.</li>`] : [];
  return `${common.length?`<p><b>Comuns a todas as seleções:</b> ${E(common.join("; "))}.</p>`:""}${out.length?`<ul>${out.join("")}</ul>`:""}<ul class="note">
    <li>A chance exibida é a do Motor BDH e ainda <b>não está validada</b>: nas seleções oficiais, o acerto ficou abaixo da chance média (auditoria em andamento).</li>
    <li>Divergência entre o Motor BDH e a casa não é, sozinha, oportunidade.</li>
    ${started?"<li>Jogo já iniciado: números congelados na última edição antes do início.</li>":""}</ul>`;
}

// ------------------------------------------------------------------ limpeza visual (só esconde/agrupa o que já está na página; nada é recalculado nem removido)
const det = (label, els, cls="mb-d") => { if (!els.length) return null; const d = document.createElement("details"); d.className = cls;
  d.innerHTML = `<summary>${label}</summary>`; els[0].parentNode.insertBefore(d, els[0]); els.forEach(e => d.appendChild(e)); return d; };
function toggleRows(table, keep, label){
  const rows = [...table.tBodies[0].rows], hid = rows.filter(r => !keep(r));
  if (!hid.length || hid.length === rows.length) return;
  hid.forEach(r => r.classList.add("mb-hide"));
  const b = document.createElement("button"); b.className = "mb-more"; b.type = "button"; b.textContent = label(hid.length);
  b.onclick = () => { const on = hid[0].classList.contains("mb-hide"); hid.forEach(r => r.classList.toggle("mb-hide", !on)); b.textContent = on ? "Mostrar menos" : label(hid.length); };
  table.closest(".tw").after(b);
}
function tidyGame(frag, gd){
  const names = new Set((gd.picks||[]).map(p => p.n));
  const pt = frag.querySelector('[data-slot="proj"] table');
  if (pt && names.size) toggleRows(pt, r => [...names].some(n => r.cells[0] && r.cells[0].textContent.includes(n)), k => `Mostrar os outros ${k} jogadores`);
  frag.querySelectorAll('[data-slot="sel"] .card').forEach(c => {
    const kids = [...c.children]; const at = t => kids.findIndex(k => k.matches(".sub") && k.textContent.includes(t));
    const iw = at("Por que entrou"); if (iw >= 0) kids.slice(iw).forEach(k => k.classList.add("mb-hide"));   // está na seção 9
    const ih = kids.findIndex(k => k.matches(".sub") && /H2H|parecidas|Ranking/.test(k.textContent));
    if (ih >= 0) det("Contexto: confronto direto, defesas parecidas e ranking <small>(fora do modelo)</small>", kids.slice(ih, iw >= 0 ? iw : kids.length), "mb-d mb-dc");
  });
}
function tidyOverview(){
  const pane = $("p-geral"); if (!pane) return;
  pane.querySelectorAll("section.band:not(:first-of-type) .wrap > p.lead").forEach(p => det("Como ler", [p], "mb-d mb-how"));
  const tabOf = id => pane.querySelector(`#${id} table`);
  const dp = tabOf("disponibilidade");
  if (dp) toggleRows(dp, r => !/^\s*ok\s*$/i.test((r.cells[1]||{}).textContent||""), k => `Mostrar ${k} sem alerta`);
  pane.querySelectorAll("#mercado table").forEach(t => { if (/Decisão/.test(t.tHead ? t.tHead.textContent : ""))
    toggleRows(t, r => !/cortada/i.test(r.textContent), k => `Mostrar ${k} cortadas`); });
}

function restructure(pane, gd){
  const wrap = pane.querySelector(".wrap"); if (!wrap || wrap.dataset.mb) return;
  wrap.dataset.mb = "1";
  const kids = [...wrap.children];
  const pick = sel => kids.filter(k => k.matches(sel));
  const head = kids.filter(k => k.matches("h1, p.lead, .started"));
  const ctx = pick(".teams, .info");
  const iProj = kids.findIndex(k => k.matches("h2") && /projeç/i.test(k.textContent));
  const proj = iProj >= 0 ? kids.slice(iProj) : [];
  const iStake = kids.findIndex(k => k.matches("h2") && /stake/i.test(k.textContent));
  const stake = iStake >= 0 ? [kids[iStake], kids[iStake+1]].filter(Boolean) : [];
  const sel = pick(".sel, p.none");
  const g = ig(gd.id);
  const brt = st => { const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(String(st)); if (!m) return "–";
    return new Date(Date.UTC(+m[1], +m[2]-1, +m[3], +m[4], +m[5])).toLocaleTimeString("pt-BR", {timeZone:"America/Sao_Paulo", hour:"2-digit", minute:"2-digit"}).replace(":", "h"); };
  const orig = g && g.origem ? `<p class="mb-orig">Seções 2 a 5 e 9 com a análise detalhada da edição <b>${E(g.origem.edicao)}</b> das ${E(brt(g.origem.stamp))} (Brasília), a última gravada antes do início deste jogo.</p>` : "";
  const nav = orig + `<nav class="mb-nav">${SHORT.map((s,i)=>`<a href="#mb-${i+1}" data-mbj="${i+1}"><b>${i+1}</b> ${E(s)}</a>`).join("")}</nav>`;
  const frag = document.createElement("div"); frag.className = "mb";
  frag.innerHTML = nav + sec(1, `<div class="mb-slot" data-slot="ctx"></div>${g&&g.cq&&g.cq.length?`<p><b>Contexto qualitativo:</b> ${g.cq.map(c=>E(c.txt||c.t||c)).join(" · ")}</p>`:""}`)
    + sec(2, identity(g)) + sec(3, interaction(g)) + sec(4, script(g)) + sec(5, minutes(g))
    + sec(6, `<p class="note">Projeção e chance do Motor BDH. A chance ainda não está validada (ver seção 10).</p><div class="mb-slot" data-slot="proj"></div>`)
    + sec(7, `<div class="mb-slot" data-slot="stake"></div><p class="note">Linha e odd das casas de cada seleção: nos cartões da seção 8 (“Busque…”, odd mínima e stake). A leitura esportiva fica congelada antes da comparação com o mercado.</p>`)
    + sec(8, `<div class="mb-slot" data-slot="sel"></div>`) + sec(9, grounds(gd.id, gd.picks||[])) + sec(10, risks(gd.id, gd.picks||[], gd.started));
  wrap.innerHTML = ""; head.forEach(h => wrap.appendChild(h)); wrap.appendChild(frag);
  const put = (slot, els) => { const s = frag.querySelector(`[data-slot="${slot}"]`); els.forEach(e => s.appendChild(e)); if (!els.length) s.innerHTML = none("Nada registrado nesta edição."); };
  put("ctx", ctx); put("proj", proj); put("stake", stake); put("sel", sel);
  tidyGame(frag, gd);
  frag.querySelector(".mb-nav").addEventListener("click", e => { const a = e.target.closest("[data-mbj]"); if (!a) return; e.preventDefault(); frag.querySelector("#mb-"+a.dataset.mbj).scrollIntoView({block:"start"}); });
}

if (window.BDH_MOTOR_SEM_ANALISE || SEM) {
  const w = document.createElement("div"); w.className = "mb-aviso";
  w.innerHTML = "<b>Análise detalhada indisponível nesta execução.</b> As seções de identidade, interação, roteiro, minutos e fundamentação ficam sem dados; projeções, seleções e mercado são os desta execução.";
  const t = $("title") || document.querySelector("h1"); if (t && t.parentNode) t.parentNode.insertBefore(w, t.nextSibling);
}
if (D) D.games.forEach(gd => GD[gd.id] = gd);
if (D) D.games.forEach(gd => { const pane = $("p-"+gd.id); if (pane) restructure(pane, gd); });
tidyOverview();
relabel(document.body);
let busy = false;
new MutationObserver(ms => { if (busy) return; busy = true; try { ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 ? relabel(n) : (n.nodeType === 3 && relabel(n.parentNode||document.body)))); } finally { busy = false; } })
  .observe(document.body, {childList:true, subtree:true});
})();
