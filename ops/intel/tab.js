(async()=>{
const el = document.getElementById("intel");
if (!el) return;
let I;
try {
  const src = document.getElementById("bdh-intel");
  if (src.dataset.enc === "gzip-b64") {
    const bin = Uint8Array.from(atob(src.textContent.trim()), c => c.charCodeAt(0));
    I = JSON.parse(await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream("gzip"))).text());
  } else I = JSON.parse(src.textContent);
} catch (e) { el.innerHTML = `<p class="none">Não foi possível abrir os dados da aba neste navegador (${String(e)}). Use um navegador atualizado.</p>`; return; }
const E = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const n1 = (x,d=1) => x==null||!isFinite(x) ? "–" : Number(x).toLocaleString("pt-BR",{minimumFractionDigits:d,maximumFractionDigits:d});
const pc = x => x==null||!isFinite(x) ? "–" : Math.round(100*x)+"%";
const od = x => x==null ? "–" : Number(x).toLocaleString("pt-BR",{minimumFractionDigits:2,maximumFractionDigits:2});
const MK = {pts:"Pontos",reb:"Rebotes",ast:"Assistências",fg3m:"Cestas de 3",pr:"PTS+REB",pa:"PTS+AST",ra:"REB+AST",pra:"PTS+REB+AST"};
const MKs = {pts:"PTS",reb:"REB",ast:"AST",fg3m:"3PM",pr:"P+R",pa:"P+A",ra:"R+A",pra:"P+R+A"};
const CMB = {pr:["pts","reb"],pa:["pts","ast"],ra:["reb","ast"],pra:["pts","reb","ast"]};
const SP = {A:"Padrão robusto",B:"Padrão condicional",C:"Contrário ao contexto atual",D:"Contradição material",E:"Sinal experimental",F:"Inconclusivo"};
const IC = {"Tese fundamentada para investigação":"fund","Tese condicional":"cond","Sinal experimental":"exp","Alerta ou contradição material":"alert","Inconclusiva":"inc"};
const ICs = {"Tese fundamentada para investigação":"Fundamentada","Tese condicional":"Condicional","Sinal experimental":"Experimental","Alerta ou contradição material":"Alerta","Inconclusiva":"Inconclusiva"};
const ORDER = ["Tese fundamentada para investigação","Tese condicional","Sinal experimental","Alerta ou contradição material","Inconclusiva"];
const STL = {available:"disponível",probable:"provável",questionable:"em dúvida",doubtful:"improvável",out:"fora"};
const K = {obs:'<span class="k k-obs">observado</span>',calc:'<span class="k k-calc">cálculo</span>',int:'<span class="k k-int">interpretação</span>',exp:'<span class="k k-exp">experimental</span>'};
const W = {B:"condição",C:"contra o contexto de hoje",D:"contradição",E:"experimental",F:"inconclusivo",M:"comparação com motor (não entra na classe esportiva)"};
const icl = c => `<span class="cl c-${IC[c]||"inc"}">${E(ICs[c]||c||"—")}</span>`;
const scl = c => `<span class="cl c-${E(c)}" title="${E(SP[c])}">${E(c)} · ${E(SP[c]||"")}</span>`;
const LOGC = I.logcols;
const col = k => LOGC.indexOf(k);
const gv = (r,m) => CMB[m] ? CMB[m].reduce((a,k)=>a+(+r[col(k)]||0),0) : r[col(m)];
const AUD = I.audit && I.audit.day===I.meta.date ? new Map(I.audit.rows.map(r=>[`${r.player_id}|${r.metric}|${r.side}`,r])) : null;
let S = {v:"mesa", g:null, p:null, m:"pts", fm:"all", fc:"all", fg:"all", fs:"all", fsc:"all", fia:"all", q:""};
const iaSt = x => x.ai&&x.ai.esporte ? (x.ai.mercado?"ia2":"ia1") : (x.aip?"prev":"pend");
const IAL = {ia2:"IA esporte + mercado",ia1:"IA esporte (mercado pendente)",prev:"IA de edição anterior",pend:"IA pendente · só automático"};
const iab = x => { const k = iaSt(x); return `<span class="k ${k==="pend"?"k-calc":k==="prev"?"k-exp":"k-int"}">${IAL[k]}</span>`; };
const go = o => { Object.assign(S,o); render(); el.scrollIntoView({block:"start"}); };
const gname = g => `${g.an} @ ${g.hn}`;
const sides = () => I.games.flatMap(g => g.players.flatMap(p => Object.entries(p.m||{}).flatMap(([m,x]) => ["Over","Under"].map(s => ({g,p,m,x,s,t:x.th[s]})).filter(z=>z.t.level!=null))));

function figs(arr){ return `<div class="figs2">${arr.map(([v,l])=>`<div><b>${E(v)}</b><span>${E(l)}</span></div>`).join("")}</div>`; }

// ------------------------------------------------------------------ A. mesa da rodada
function mesa(){
  const all = sides();
  const cnt = c => all.filter(z=>z.t.integrated===c).length;
  const nP = I.games.reduce((a,g)=>a+g.players.length,0), nNo = I.games.reduce((a,g)=>a+g.players.filter(p=>!p.proj).length,0);
  const nMk = I.meta.market_info ? I.meta.market_info.players_metrics_with_market : 0;
  let h = `<h1>Inteligência esportiva</h1><p class="lead">${E(I.meta.date)} · ${E(I.meta.mode_label)} · linha esportiva congelada às ${E(I.meta.frozen_brt)} (Brasília) e cruzada depois com o mercado gravado · ${E(I.meta.kind)} · protocolo ${E(I.meta.protocol)}</p>`;
  h += `<div class="itop"><button class="ibtn on" id="iradar">Radar de Tendências</button></div>`;
  h += figs([[nP,"jogadores analisados"],[nNo,"sem projeção do V7.1"],[nMk,"jogador × métrica com casa"],[cnt(ORDER[0]),"fundamentadas"],[cnt(ORDER[1]),"condicionais"],[cnt(ORDER[2]),"experimentais"],[cnt(ORDER[3]),"alertas"],[cnt(ORDER[4]),"inconclusivas"],[all.filter(z=>iaSt(z.x)==="ia1"||iaSt(z.x)==="ia2").length,"lados com interpretação da IA"]]);
  const cv = I.meta.coverage;
  if (cv) h += `<div class="sec"><h3>Cobertura da investigação</h3>${figs([[cv.universo,"jogador × métrica no universo"],[pc(cv.cobertura_automatica??cv.cobertura_estruturada),"cobertura automática (não é IA)"],[cv.disponibilizados_triagem??cv.triados,"disponibilizados para triagem"],[cv.disponibilizados_aprofundamento??cv.aprofundados,"enviados para aprofundamento"],[cv.sem_leitura,"sem leitura (motivo explícito)"]])}${cv.aprofundados_aceitos_ia!=null?figs([[cv.aprofundados_aceitos_ia,"aprofundados aceitos pela IA"],[cv.revisao_excecao_registrada?`sim · ${cv.excecoes_registradas} exceções`:"não registrada","revisão por exceção da triagem"],[cv.nao_interpretados_ia,"não interpretados pela IA"],[pc(cv.cobertura_ia),"cobertura da IA"]]):`<p class="mu">Interpretação da IA ainda não registrada para esta edição.</p>`}<p class="mu">Cobertura automática = leitura esportiva automática (aprofundados + triados), não interpretação da IA. Triagem só esportiva (sem mercado, sem V3/V7.1). Sem leitura: ${Object.entries(cv.sem_leitura_motivos||{}).map(([k,v])=>`${E(k)} ${v}`).join(" · ")||"—"}. ${K.calc}</p></div>`;
  h += `<div class="gl">Classificação = leitura para investigar, não autorização de aposta. Cada lado (Over/Under) tem nível próprio, tirado só do histórico do jogador, antes de olhar a casa. ${K.obs} box/registro · ${K.calc} número calculado em Python · ${K.int} texto interpretativo · ${K.exp} depende de mecanismo não validado. Sem interpretação importada, o caso aparece como <b>IA pendente</b>: os números e a classificação são automáticos. Ausente = dado que não existe nas fontes (nunca é preenchido).</div>`;
  h += `<div class="sec"><h3>Partidas</h3><div class="tw"><table><tr><th>Jogo</th><th>Início</th><th>Roteiro (referência)</th>${ORDER.map(c=>`<th>${icl(c)}</th>`).join("")}<th>Jogadores</th></tr>` +
    I.games.map(g => { const z = all.filter(a=>a.g===g); return `<tr class="row" data-g="${E(g.id)}"${g.started?' style="opacity:.55"':""}><td><b>${E(gname(g))}</b></td><td>${E(g.tip)}${g.started?" · iniciado":""}</td><td>${E(g.ctx.script||"—")}</td>${ORDER.map(c=>`<td>${z.filter(a=>a.t.integrated===c).length}</td>`).join("")}<td>${g.players.length}</td></tr>`; }).join("") + `</table></div></div>`;
  h += `<div class="sec"><h3>Teses da rodada</h3><p class="mu">Todos os lados com nível esportivo, inclusive de jogadores sem seleção do V7.1 e sem preço. Toque para abrir a ficha.</p>
    <div class="itop"><select id="ifg"><option value="all">Todos os jogos</option>${I.games.map(g=>`<option value="${E(g.id)}"${S.fg===g.id?" selected":""}>${E(gname(g))}</option>`).join("")}</select>
    <select id="ifm"><option value="all">Todas as métricas</option>${Object.entries(MK).map(([k,v])=>`<option value="${k}"${S.fm===k?" selected":""}>${v}</option>`).join("")}</select>
    <select id="ifs"><option value="all">Over e Under</option><option value="Over"${S.fs==="Over"?" selected":""}>Over</option><option value="Under"${S.fs==="Under"?" selected":""}>Under</option></select>
    <select id="ifsc"><option value="all">Classe esportiva (todas)</option>${Object.entries(SP).map(([k,v])=>`<option value="${k}"${S.fsc===k?" selected":""}>${k} · ${v}</option>`).join("")}</select>
    <select id="ifc"><option value="all">Classe integrada (todas)</option>${ORDER.map(c=>`<option${S.fc===c?" selected":""}>${E(c)}</option>`).join("")}</select>
    <select id="ifia"><option value="all">IA: todos</option>${Object.entries(IAL).map(([k,v])=>`<option value="${k}"${S.fia===k?" selected":""}>${v}</option>`).join("")}</select>
    <input class="q" id="iq" type="search" placeholder="Jogador ou time" value="${E(S.q)}"></div><div class="tw" id="ilist"></div></div>`;
  if (I.audit) h += auditBlock();
  el.innerHTML = h;
  el.querySelectorAll("[data-g]").forEach(r => r.onclick = () => go({v:"jogo", g:r.dataset.g}));
  $i("iradar").onclick = () => go({v:"radar"});
  const upd = () => { ["fg","fm","fs","fsc","fc","fia"].forEach(k => S[k] = $i("i"+k).value); S.q = $i("iq").value; list(all); };
  ["ifg","ifm","ifs","ifsc","ifc","ifia"].forEach(i => $i(i).onchange = upd); $i("iq").oninput = upd; list(all);
}
const $i = id => document.getElementById(id);
function list(all){
  const q = S.q.trim().toLowerCase();
  let z = all.filter(a => (S.fm==="all"||a.m===S.fm) && (S.fc==="all"||a.t.integrated===S.fc) && (S.fg==="all"||a.g.id===S.fg) && (S.fs==="all"||a.s===S.fs) && (S.fsc==="all"||a.t.cls===S.fsc) && (S.fia==="all"||iaSt(a.x)===S.fia) && (!q || (a.p.n+" "+a.p.team+" "+gname(a.g)).toLowerCase().includes(q)));
  z.sort((a,b)=>ORDER.indexOf(a.t.integrated)-ORDER.indexOf(b.t.integrated) || (b.t.f||0)-(a.t.f||0));
  const tot = z.length; z = z.slice(0,250);
  $i("ilist").innerHTML = `<table><tr><th>Jogador</th><th>Jogo</th><th>Tese</th><th>Esportiva</th><th>Hist.</th><th>Casa</th><th>Integrada</th><th>IA</th></tr>` + z.map(a => {
    const mk = a.x.mk||{}, sv = (mk.sides||{})[a.s]||{};
    return `<tr class="row" data-gp="${E(a.g.id)}|${a.p.pid}|${a.m}"><td><b>${E(a.p.n)}</b> <span class="mu">${E(a.p.team)}${a.p.proj?"":" · sem projeção"}</span></td><td>${E(gname(a.g))} ${E(a.g.tip)}</td>
      <td>${a.s==="Over"?"Mais de":"Menos de"} ${n1(a.t.level)} ${MKs[a.m]}</td><td>${scl(a.t.cls)}</td><td>${pc(a.t.f)} <span class="mu">${a.t.n} j</span></td>
      <td>${mk.available?`${n1(mk.line)} · ${od(sv.odd)}${sv.f_hist!=null?` <span class="mu">hist ${pc(sv.f_hist)}</span>`:""}`:'<span class="mu">sem casa</span>'}</td><td>${icl(a.t.integrated)}</td><td>${iab(a.x)}</td></tr>`; }).join("") + `</table>` + (tot>250?`<p class="mu">Mostrando 250 de ${tot}; use os filtros.</p>`:"");
  $i("ilist").querySelectorAll("[data-gp]").forEach(r => r.onclick = () => { const [g,p,m] = r.dataset.gp.split("|"); go({v:"ficha", g, p:+p, m}); });
}

// ------------------------------------------------------------------ B. visão do jogo
function jogo(){
  const g = I.games.find(x=>x.id===S.g); if (!g) return go({v:"mesa"});
  const c = g.ctx;
  let h = `<div class="itop"><button class="ibtn" data-back>← Mesa da rodada</button></div><h1>${E(gname(g))}</h1><p class="lead">Início ${E(g.tip)} (Brasília)${g.started?" · já iniciado":""}</p>`;
  if (c && c.available) h += figs([[n1(c.poss),"posses esperadas"],[n1(c.pace),"pace esperado"],[`${n1(c.pts_away)} × ${n1(c.pts_home)}`,`pontos esperados ${g.an} × ${g.hn}`],[c.script,"roteiro (referência de risco)"]]) + `<p class="mu">${E(c.note)} ${K.calc}</p>`;
  const T = g.teams;
  const tr = (lab,k,f=n1) => `<tr><td>${lab}</td>${[g.away,g.home].map(t=>`<td>${f((T[t]||{})[k])}</td>`).join("")}</tr>`;
  h += `<div class="sec"><h3>Identidade das equipes ${K.obs}</h3><div class="tw"><table><tr><th></th><th>${E(g.an)}</th><th>${E(g.hn)}</th></tr>
    <tr><td>Campanha</td>${[g.away,g.home].map(t=>`<td>${(T[t]||{}).w??"–"}-${((T[t]||{}).n??0)-((T[t]||{}).w??0)}</td>`).join("")}</tr>
    ${tr("Pace (temporada)","pace")}${tr("Pace L10","pace10")}${tr("Pontos por 100 posses (ataque)","ortg")}${tr("Pontos cedidos por 100 posses","drtg")}${tr("Ataque L10","ortg10")}${tr("Defesa L10","drtg10")}${tr("3PA por 100 posses","fg3a")}${tr("% cestas assistidas","ast_rate",pc)}${tr("% rebotes ofensivos","oreb",pc)}${tr("Turnovers por 100 posses","tov")}</table></div></div>`;
  h += `<div class="sec"><h3>Disponibilidade</h3>` + [g.away,g.home].map(t => { const x = T[t]||{}; return `<p class="qa"><b>${E(t===g.home?g.hn:g.an)}:</b> ${x.absences&&x.absences.length?x.absences.map(a=>`${E(a.n)} (${E(a.st)})`).join(", "):"ninguém fora/em dúvida no boletim desta edição"}${x.lineup?` · escalação ${E(x.lineup.status)}: ${E(x.lineup.starters.join(", "))}`:" · escalação ainda não publicada"}</p>`; }).join("") + `</div>`;
  h += `<div class="sec"><h3>Jogadores (todos os elegíveis)</h3><div class="itop">${Object.entries(MK).map(([k,v])=>`<button class="ibtn${S.m===k?" on":""}" data-m="${k}">${v}</button>`).join("")}</div><div class="tw"><table><tr><th>Jogador</th><th>Status</th><th>Min V3</th><th>Habitual</th><th>Over</th><th>Under</th><th>Casa</th></tr>` +
    g.players.map(p => { const x = (p.m||{})[S.m];
      if (!x) return `<tr><td><b>${E(p.n)}</b> <span class="mu">${E(p.team)}</span></td><td>${E(STL[p.status]||p.status)}</td><td>${n1(p.pm,0)}</td><td colspan="4" class="mu">${E(p.cov)}</td></tr>`;
      const w = x.id.w.temporada||{}, mk = x.mk||{};
      const sd = s => { const t = x.th[s]; return t.level==null?`<span class="mu">sem nível</span>`:`${n1(t.level)} ${scl(t.cls)}<br><span class="mu">${pc(t.f)} · ${icl(t.integrated)}</span>`; };
      return `<tr class="row" data-p="${p.pid}"><td><b>${E(p.n)}</b> <span class="mu">${E(p.team)}${p.proj?"":" · sem projeção"}</span></td><td>${E(STL[p.status]||p.status)}${p.lineup?`<br><span class="mu">${E(p.lineup)}</span>`:""}</td><td>${n1(p.pm,0)}</td>
        <td>${n1(w.med)} <span class="mu">(${n1(w.q10)}–${n1(w.q90)})</span></td><td>${sd("Over")}</td><td>${sd("Under")}</td><td>${mk.available?`${n1(mk.line)} <span class="mu">${od(((mk.ladder||[]).find(z=>z.main)||{}).best_over)}/${od(((mk.ladder||[]).find(z=>z.main)||{}).best_under)}</span>`:'<span class="mu">—</span>'}</td></tr>`; }).join("") + `</table></div></div>`;
  el.innerHTML = h;
  el.querySelector("[data-back]").onclick = () => go({v:"mesa"});
  el.querySelectorAll("[data-m]").forEach(b => b.onclick = () => go({m:b.dataset.m}));
  el.querySelectorAll("[data-p]").forEach(r => r.onclick = () => go({v:"ficha", p:+r.dataset.p}));
}

// ------------------------------------------------------------------ C–I. ficha individual
function curveSvg(x, mk){
  const st = x.cv.s; if (!st.length) return "";
  const w = Math.max(320, st.length*22), h = 170, bw = (w-40)/st.length;
  const Y = f => 140 - 120*f;
  let s = `<svg viewBox="0 0 ${w} ${h}" width="100%" style="max-width:${w}px" role="img" aria-label="Curva de sustentação">`;
  [0,0.5,1].forEach(f => s += `<line x1="30" x2="${w}" y1="${Y(f)}" y2="${Y(f)}" stroke="var(--ln)"/><text x="0" y="${Y(f)+4}">${f*100}%</text>`);
  st.forEach((r,i) => { const [L,n,k,k10,n10,k5,n5] = r; const f = n?k/n:0, x0 = 32+i*bw;
    const zone = x.cv.o!=null && L<=x.cv.o ? "var(--over)" : (x.cv.u!=null && L>=x.cv.u ? "var(--under)" : "var(--mu)");
    s += `<rect x="${x0}" y="${Y(f)}" width="${bw-3}" height="${140-Y(f)}" fill="${zone}" opacity=".55"><title>Mais de ${L}: ${k}/${n} (${pc(f)}) · L10 ${k10}/${n10} · L5 ${k5}/${n5}</title></rect>`;
    if (n10) s += `<circle cx="${x0+bw/2-1}" cy="${Y(k10/n10)}" r="3" fill="var(--ink)"><title>L10 ${k10}/${n10}</title></circle>`;
    if (n5) s += `<rect x="${x0+bw/2-4}" y="${Y(k5/n5)-1}" width="6" height="2.5" fill="var(--warn)"><title>L5 ${k5}/${n5}</title></rect>`;
    if (i%Math.ceil(st.length/14)===0) s += `<text x="${x0}" y="156">${L}</text>`; });
  if (mk && mk.available && mk.line!=null) { const i = st.findIndex(r=>r[0]>=mk.line); if (i>=0){ const xx = 32+i*bw+(mk.line===st[i][0]?bw/2:0); s += `<line x1="${xx}" x2="${xx}" y1="12" y2="142" stroke="var(--ink)" stroke-dasharray="4 3"/><text x="${xx+3}" y="12">casa ${n1(mk.line)}</text>`; } }
  return s + `</svg><p class="mu">Barras = % de jogos acima de cada degrau (temporada) · ● L10 · ▬ L5 · verde = sustenta Over, azul = sustenta Under, cinza = depende do contexto. ${K.calc}</p>`;
}
const vals = (p,m) => p.log.rows.map(r=>gv(r,m));
const fAt = (v,L,side) => { const o = v.filter(a=>a>L).length, u = v.filter(a=>a<L).length, d = o+u; return {k: side==="Over"?o:u, d, push: v.length-d, f: d?(side==="Over"?o:u)/d:null}; };

function ficha(){
  const g = I.games.find(x=>x.id===S.g), p = g && g.players.find(q=>q.pid===S.p);
  if (!p) return go({v:"mesa"});
  if (!p.m || !p.m[S.m]) S.m = Object.keys(p.m||{})[0] || "pts";
  const x = (p.m||{})[S.m];
  let h = `<div class="itop"><button class="ibtn" data-back>← ${E(gname(g))}</button><button class="ibtn" data-mesa>Mesa</button></div>
    <h1>${E(p.n)}</h1><p class="lead">${E(p.team)} · ${E(gname(g))} ${E(g.tip)} · boletim: ${E(STL[p.status]||p.status)}${p.lineup?" · "+E(p.lineup):""} · V3 ${n1(p.pm,0)} min${p.e1!=null?` · E1 ${n1(p.e1,0)} min ${K.exp}`:""} · ${E(p.cov)}</p>`;
  if (!x) { el.innerHTML = h + `<p class="none">Cobertura insuficiente: ${E(p.cov)}. O jogador continua listado, mas não há amostra para curva e matriz.</p>`; bindTop(); return; }
  h += `<div class="itop">${Object.keys(p.m).map(k=>`<button class="ibtn${S.m===k?" on":""}" data-m="${k}">${MK[k]}</button>`).join("")}</div>`;
  const mk = x.mk||{}, v = vals(p,S.m);
  // resumo para decisão
  h += `<div class="sides">` + ["Over","Under"].map(s => { const t = x.th[s], sv = (mk.sides||{})[s]||{}, a = AUD && AUD.get(`${p.pid}|${S.m}|${s}`);
    const fl = k => t.flags.filter(f=>f.w===k);
    return `<div class="side"><h4>${s==="Over"?"Mais de":"Menos de"} ${t.level==null?"—":n1(t.level)} ${MKs[S.m]}</h4><div style="margin-top:6px">${scl(t.cls)} ${icl(t.integrated)}</div>
      <div class="grow"><span>Temporada / L10 / L5</span><span>${pc(t.f)} / ${pc(t.f10)} / ${pc(t.f5)} <span class="mu">(${t.n??0} jogos · IC 90% ${pc(t.lo)}–${pc(t.hi)})</span> ${K.calc}</span>
      <span>Casa</span><span>${mk.available?`linha ${n1(sv.line)} · melhor odd atual ${od(sv.odd)}${sv.exec_odd?` · acompanhar ${n1(sv.exec_line)} a ${od(sv.exec_odd)} (${E(sv.exec_book||"")}, cotação com ${sv.exec_age_min??"–"} min)`:""} · exige produção <b>${E(sv.requirement)}</b> (hist ${pc(sv.f_hist)}) · casa sem margem ${pc(sv.p_house)} · V7.1 ${pc(sv.v71)}`:"sem mercado gravado"}</span></div>
      ${["D","C","E","B","F"].map(k=>fl(k).length?`<p class="qa"><b>${W[k]}:</b></p><ul>${fl(k).map(f=>`<li>${E(f.k)}: ${E(f.t)}${k==="E"?" "+K.exp:""}</li>`).join("")}</ul>`:"").join("")}
      ${t.integrated_why&&t.integrated_why.length?`<p class="mu">Integrada: ${E(t.integrated_why.join("; "))}</p>`:""}
      ${a?`<p class="qa"><b>Realizado:</b> ${a.played?`${n1(a.real,0)} em ${n1(a.minutes,0)} min (V3 ${n1(a.proj_min,0)}) · ${a.hit?"bateu":"não bateu"} · ${E(a.mechanism)}${a.errors&&a.errors.length?" · "+E(a.errors.join(", ")):""}${a.deviations&&a.deviations.length?` <span class="mu">(desvios × habitual: ${E(a.deviations.join(", "))})</span>`:""}${a.market_hit!=null?` · linha principal da casa: ${a.market_hit?"bateu":"não bateu"} (esportivo)`:""}${a.ret_unit!=null?` · econômico ${n1(a.ret_unit,2)} u a ${od(a.exec_odd)} ${E(a.exec_book||"")} na linha ${n1(a.exec_line)}`:""}`:"não jogou"}</p>`:""}</div>`; }).join("") + `</div>`;
  const tr = (p.tri||{})[S.m];
  if (tr) h += `<p class="mu">Triagem esportiva: <b>${E(tr.d)}</b>${tr.s!=null?` (escore ${tr.s})`:""} · ${E(tr.r)}${tr.w&&tr.w.length?" · "+E(tr.w.join("; ")):""} ${K.calc}</p>`;
  h += aiBlock(x);
  h += regBlock(g, p, x);
  // D. curva
  h += `<div class="sec"><h3>D · Curva de sustentação</h3><p class="mu">${E(x.cv.note)}</p>${curveSvg(x,mk)}<details><summary>Tabela dos degraus</summary><div class="tw"><table><tr><th>Degrau</th><th>Temporada</th><th>IC 90%</th><th>L10</th><th>L5</th><th>Margem média acima / abaixo</th></tr>${x.cv.s.map(r=>`<tr><td>Mais de ${r[0]}</td><td>${r[2]}/${r[1]} (${pc(r[1]?r[2]/r[1]:null)})</td><td>${pc(r[7])}–${pc(r[8])}</td><td>${r[3]}/${r[4]}</td><td>${r[5]}/${r[6]}</td><td>${n1(r[9])} / ${n1(r[10])}</td></tr>`).join("")}</table></div></details></div>`;
  // E. matriz
  const lvs = [...new Set([...(x.lv||[]), ...(mk.available&&mk.line!=null?[mk.line]:[])])].sort((a,b)=>a-b);
  h += `<div class="sec"><h3>E · Matriz de contexto</h3><p class="mu">Cada célula: jogos acima do degrau / jogos da célula (devolução em linha inteira não conta). ${K.obs} pré-jogo = conhecido antes do jogo; realizado = circunstância do próprio jogo (descritiva, não se sabe antes). * titularidade e presença de companheiro vêm do box/ESPN (proxy do que o boletim/escalação mostram antes). Faixas: 1–4 exploratória, 5–9 preliminar, 10–19 com ressalvas, 20+ maior sustentação. Toque numa célula para ver os jogos.</p>
    <div class="itop">Degrau: <select id="ilv">${lvs.map(L=>`<option value="${L}"${L===(S.lv??x.th.Over.level??lvs[0])?" selected":""}>${L}${mk.line===L?" (casa)":""}</option>`).join("")}</select></div><div class="tw" id="imx"></div><div id="igl"></div></div>`;
  // F. exceções
  const exT = (arr, t) => arr && arr.length ? `<h4 style="margin:12px 0 4px">${t}</h4><div class="tw"><table><tr><th>Jogo</th><th>Valor</th><th>Min</th><th>Classe</th><th>Fatores</th></tr>${arr.map(e=>`<tr><td>${E(e.d)} ${E(p.log.rows[e.i][col("opp")])}</td><td>${n1(e.v,0)}</td><td>${n1(e.min,0)}</td><td>${E(e.cls)}</td><td>${e.f.map(f=>`${E(f.k)}: ${E(f.t)}${f.src.startsWith("observ")?K.obs:K.int}`).join("<br>")||"—"}</td></tr>`).join("")}</table></div>` : "";
  h += `<div class="sec"><h3>F · Exceções</h3><p class="mu">Jogos que contrariaram o nível e, simetricamente, os que superaram um nível difícil. "Explicado" = fator observado no box naquele jogo (associação, não causa).</p>
    ${exT(x.ex.Over,`Abaixo do nível de Over ${n1(x.th.Over.level)}`)}${exT(x.ex.Under,`Acima do nível de Under ${n1(x.th.Under.level)}`)}${x.cv.at===x.th.Under.level?"":exT(x.ex.supera,`Superou o nível atípico ${n1(x.cv.at)}`)}
    <p class="qa"><b>As circunstâncias estão presentes hoje?</b> ${E(x.an["10"])} ${K.calc}</p></div>`;
  // identidade, adversário, oportunidades, roteiro
  const wr = (lab,w) => w?`<tr><td>${lab}</td><td>${w.n}</td><td>${n1(w.mean)}</td><td>${n1(w.med)}</td><td>${n1(w.sd)}</td><td>${n1(w.q10)}–${n1(w.q90)}</td><td>${n1(w.min,0)}–${n1(w.max,0)}</td></tr>`:"";
  h += `<div class="sec"><h3>Identidade ${K.obs}</h3><div class="tw"><table><tr><th></th><th>Jogos</th><th>Média</th><th>Mediana</th><th>Desvio</th><th>10–90%</th><th>Mín–máx</th></tr>${wr("Temporada",x.id.w.temporada)}${wr("L10",x.id.w.L10)}${wr("L5",x.id.w.L5)}${wr("Minutos (temporada)",x.id.min.temporada)}${wr("Minutos L5",x.id.min.L5)}</table></div>
    <p class="qa">Minutos ${E(x.id.ms)} · titular em ${pc(x.id.st)} dos ${x.id.stn} jogos com escalação conhecida (L5 ${pc(x.id.st5)}) · volume (${E(x.id.vol.col)}) temporada ${n1(x.id.vol.season)}, L10 ${n1(x.id.vol.l10)}, L5 ${n1(x.id.vol.l5)}${x.id.mixed?" · amostra inclui a temporada anterior":""}</p><p class="qa"><b>Tendência:</b> ${E(x.id.tr)}. ${E(x.id.trtxt)} ${E(x.id.drv)}</p></div>`;
  const op = x.op||{};
  const lay = ((g.dl||{})[String(p.tid)]||{})[S.m];
  h += `<div class="sec"><h3>Interação com o adversário</h3>${lay?`<div class="tw"><table><tr><th>Camada</th><th>Valor</th><th>Ranking</th><th>Nota</th></tr>${lay.map(l=>`<tr><td>${E(l.lab)}</td><td>${E(l.val)}</td><td>${E(l.rank)}</td><td>${E(l.note)}</td></tr>`).join("")}</table></div>`:""}
    <p class="qa"><b>Funções semelhantes contra esta defesa:</b> ${E((op.sim||{}).txt||"—")} ${K.calc}</p><p class="qa"><b>Confrontos diretos na amostra:</b> ${op.h2h&&op.h2h.length?op.h2h.map(r=>`${E(r.d)}: ${n1(r.v,0)} (${n1(r.min,0)} min)`).join(" · "):"nenhum"}</p>
    <p class="mu">Concessão absoluta e influência relativa ficam separadas; nenhuma vira multiplicador da projeção.</p></div>`;
  h += zoneBlock(g, p, x);
  const oo = x.oo;
  h += `<div class="sec"><h3>Oportunidades e roteiro</h3>${oo?`<div class="tw"><table><tr><th>Componente</th><th>Valor</th><th>Previsibilidade</th></tr>${oo.rows.map(r=>`<tr><td>${E(r.lab)}</td><td>${n1(r.v)}</td><td>${E(r.tier)}</td></tr>`).join("")}<tr><td>${E(oo.part.lab)}</td><td>${pc(oo.part.v)}</td><td>participação</td></tr></table></div><p class="mu">${E(oo.note)}</p>`:""}
    <div class="tw"><table><tr><th>Placar final</th><th>Jogos</th><th>Min</th><th>${MKs[S.m]}</th><th>Por 36 min</th><th>FGA</th></tr>${x.re.groups.map(r=>`<tr><td>${E(r.lab)}</td><td>${r.n} <span class="mu">${E(r.band)}</span></td><td>${n1(r.mins)}</td><td>${n1(r.v)}</td><td>${n1(r.rate)}</td><td>${n1(r.fga)}</td></tr>`).join("")}</table></div><p class="mu">${E(x.re.note)} Roteiro de hoje (referência de risco, não previsão): ${E(g.ctx.script||"—")}.</p></div>`;
  // G. mercado
  const ageNow = mk.capture_utc ? Math.round((Date.parse(I.meta.page_utc)-Date.parse(mk.capture_utc))/60000) : null;
  h += `<div class="sec"><h3>G · Mercado (depois da tese congelada)</h3>` + (mk.available ? `<p class="qa">Captura ${E(mk.capture_kind)} às ${E(mk.capture_brt)} · idade na edição ${mk.age_min} min · <b>idade quando esta página foi gerada (${E(I.meta.page_brt)}): ${ageNow??"–"} min</b>${(ageNow??0)>90?" · <b style='color:var(--warn)'>cotação antiga</b>":""}${I.meta.market_refreshed_brt?` · coletas relidas às ${E(I.meta.market_refreshed_brt)}`:""} · linha principal ${n1(mk.line)} · consenso da fonte Over ${od(mk.cons_over??mk.over)} / Under ${od(mk.cons_under??mk.under)} (referência, não é preço de casa)${mk.fair_over?` · justa da fonte ${od(mk.fair_over)}/${od(mk.fair_under)}`:""} · sem margem Over ${pc(mk.nv_over)} · ${mk.books_same_line}/${mk.n_books} casas na linha principal</p>
    ${mk.movement?`<p class="qa">Movimento desde a primeira captura do BDH (${E(mk.movement.first_kind)}): linha ${n1(mk.movement.first_line)} → ${n1(mk.movement.last_line)}, sem margem do consenso ${(mk.movement.d_nv_consenso??mk.movement.d_nv)!=null?((mk.movement.d_nv_consenso??mk.movement.d_nv)>0?"+":"")+Math.round(100*(mk.movement.d_nv_consenso??mk.movement.d_nv))+" p.p.":"–"} (${mk.movement.n_caps} capturas). Não é a abertura oficial.</p>`:`<p class="mu">Uma captura só: sem movimento medido.</p>`}
    <div class="tw"><table><tr><th>Linha real</th><th>Melhor Over atual (casa · idade)</th><th>Melhor Under atual (casa · idade)</th><th>Melhor do dia (histórico)</th><th>Hist. Over (temp · L10 · L5)</th><th>A linha por si</th><th>Distância ao nível esportivo</th><th>Hoje (células)</th><th>V7.1 Over</th><th>Sem margem Over</th></tr>${mk.ladder.map(z=>`<tr${z.main?' style="font-weight:600"':""}${z.in_last===false?' style="opacity:.6"':""}><td>${n1(z.L)}${z.main?" (principal)":""}${z.in_last===false?" <span class='mu'>só em captura anterior</span>":""}</td><td>${od(z.best_over)} <span class="mu">${E(z.best_over_book||"")}${z.best_over_age!=null?` · ${z.best_over_age} min`:""}</span></td><td>${od(z.best_under)} <span class="mu">${E(z.best_under_book||"")}${z.best_under_age!=null?` · ${z.best_under_age} min`:""}</span></td><td class="mu">O ${od(z.hist_over)} ${E(z.hist_over_book||"")} ${E(z.ho_brt||"")}<br>U ${od(z.hist_under)} ${E(z.hist_under_book||"")} ${E(z.hu_brt||"")}</td><td>${pc(z.f_over)} · ${pc(z.f10)} · ${pc(z.f5)}${z.push?` <span class="mu">${z.push} dev.</span>`:""}</td><td>Over ${E(z.eval_over||"–")}<br>Under ${E(z.eval_under||"–")}</td><td>Over ${z.dist_over==null?"–":(z.dist_over>0?"+":"")+n1(z.dist_over)} · Under ${z.dist_under==null?"–":(z.dist_under>0?"+":"")+n1(z.dist_under)}</td><td class="mu">${(z.ctx_today||[]).map(c=>`${E(c.cell)} ${pc(c.f_over)} (${c.n})`).join("<br>")||"–"}</td><td>${pc(z.v71_over)}</td><td>${pc(z.nv_over)}</td></tr>`).join("")}</table></div>
    <p class="mu">Cada linha é avaliada pela própria frequência (não herda a sustentação de um nível mais favorável). Melhor preço atual = maior odd de uma casa na última captura válida, com a idade da própria cotação; melhor do dia = histórico (pode ter sido retirado e não é executável). Linha só em captura anterior = retirada. Linhas alternativas vêm de altLines da fonte (Over e Under, inclusive oferecidas de um lado só); ausência na coleta não é inexistência na casa. ${mk.origin?`Origem possível da divergência: linha no percentil ${pc(mk.origin.percentil_linha_temporada)} da temporada${mk.origin.linha_atipica?" (atípica)":""} · ${mk.origin.fase_recente?E(mk.origin.fase_recente)+" · ":""}${mk.origin.casas_linhas_distintas} linha(s) distinta(s) entre casas. Descritivo, não prova erro de preço.`:""}</p>
    <details><summary>Casas (${mk.n_books})</summary><div class="tw"><table><tr><th>Casa</th><th>Linha</th><th>Over</th><th>Under</th><th>Sem margem (mesma casa)</th><th>Idade Over</th><th>Idade Under</th></tr>${mk.books.map(b=>`<tr><td>${E(b.book)}${b.alt?' <span class="mu">alt</span>':""}</td><td>${n1(b.line)}</td><td>${od(b.over)}</td><td>${od(b.under)}</td><td>${pc(b.nv_over)}</td><td>${b.over?(b.age_over??"–")+" min":"–"}</td><td>${b.under?(b.age_under??"–")+" min":"–"}${b.stale?" ⚠":""}</td></tr>`).join("")}</table></div></details>
    ${["Over","Under"].map(s=>{ const sv=(mk.sides||{})[s]; if(!sv||!sv.answers) return ""; return `<details><summary>Perguntas de mercado · ${s}</summary>${Object.entries(sv.answers).map(([k,a])=>`<p class="qa"><b>${k}. ${E(I.q[k])}</b> ${E(a)}</p>`).join("")}<p class="mu">Cenários de preço condicionais: ${sv.scenarios.map(c=>`${E(c.src)} ${pc(c.p)} → equilíbrio ${od(c.odd_eq)}`).join(" · ")}. Nenhum EV é dado como validado.</p></details>`; }).join("")}`
    : `<p class="none">Nenhuma casa com este jogador e métrica nas coletas gravadas do dia. A leitura esportiva continua valendo; a classe integrada fica inconclusiva.</p>`) + `</div>`;
  // jogos
  h += `<div class="sec"><details><summary>Todos os jogos da amostra (${p.log.rows.length})</summary><div class="tw">${gameTable(p, p.log.rows.map((_,i)=>i))}</div></details></div>`;
  el.innerHTML = h; bindTop();
  el.querySelectorAll("[data-m]").forEach(b => b.onclick = () => go({m:b.dataset.m, lv:null}));
  const mx = () => { const L = +$i("ilv").value; S.lv = L; $i("imx").innerHTML = matrixTable(x, p, L); $i("igl").innerHTML="";
    $i("imx").querySelectorAll("[data-ix]").forEach(c => c.onclick = () => { const [ri,ci] = c.dataset.ix.split(",").map(Number); const cell = x.mx[ri].c[ci];
      $i("igl").innerHTML = `<div class="gl"><b>${E(x.mx[ri].t)} · ${E(cell[0])}</b> (${cell[1]} jogos)<div class="tw">${gameTable(p, cell[3], L)}</div></div>`; }); };
  $i("ilv").onchange = mx; mx();
}
function bindTop(){ const b = el.querySelector("[data-back]"); if (b) b.onclick = () => go({v:"jogo"}); const m = el.querySelector("[data-mesa]"); if (m) m.onclick = () => go({v:"mesa"}); }
function matrixTable(x, p, L){
  const v = vals(p,S.m);
  return `<table><tr><th>Contexto</th><th>Tipo</th><th colspan="4">Mais de ${L} · Menos de ${L}</th></tr>` + x.mx.map((r,ri) => `<tr><td>${E(r.t)}</td><td class="mu">${E(r.k)}</td>${r.c.map((c,ci) => {
    const vv = c[3].map(i=>v[i]); const o = fAt(vv,L,"Over"), u = fAt(vv,L,"Under"); const isToday = (x.td||{})[r.t]===c[0];
    return `<td class="cell ${c[1]===0?"b0":c[1]<5?"b1":""}" data-ix="${ri},${ci}"${isToday?' style="box-shadow:inset 0 0 0 2px var(--warn)"':""}><b>${E(c[0])}</b>${isToday?' <span class="k k-exp">hoje</span>':""}<br>${o.k}/${o.d} (${pc(o.f)}) · ${u.k}/${u.d} (${pc(u.f)})${o.push?` · ${o.push} dev.`:""}<br><span class="mu">${E(c[2])}</span></td>`; }).join("")}</tr>`).join("") + `</table>`;
}
function gameTable(p, idx, L){
  const c = LOGC, m = S.m;
  return `<table><tr><th>Data</th><th>Adv.</th><th>Mando</th><th>Min</th><th>PTS</th><th>REB</th><th>AST</th><th>3PM</th><th>FGA</th><th>3PA</th><th>FTA</th><th>Placar</th><th>Titular</th><th>Descanso</th></tr>` + idx.map(i => { const r = p.log.rows[i];
    const hit = L==null?"":(gv(r,m)>L?"background:#00a86222":gv(r,m)<L?"background:#3557e822":"");
    return `<tr style="${hit}"><td>${E(r[col("d")])}</td><td>${E(r[col("opp")])}</td><td>${r[col("h")]?"casa":"fora"}</td><td>${n1(r[col("min")],0)}</td><td>${r[col("pts")]}</td><td>${r[col("reb")]}</td><td>${r[col("ast")]}</td><td>${r[col("fg3m")]}</td><td>${r[col("fga")]}</td><td>${r[col("fg3a")]}</td><td>${r[col("fta")]}</td><td>${r[col("mar")]>0?"+":""}${r[col("mar")]}</td><td>${r[col("st")]==null?"?":r[col("st")]?"sim":"não"}</td><td>${r[col("rest")]??"–"}</td></tr>`; }).join("") + `</table>`;
}
function aiBlock(x){
  const li = arr => (arr&&arr.length) ? arr.map(E).join(" · ") : '<span class="mu">—</span>';
  const qa = (o) => Object.entries(o||{}).map(([k,v])=>`<p class="qa"><b>${k}. ${E(I.q[k])}</b> ${E(v)}</p>`).join("");
  const conf = `<div class="grow"><span>Confirma se</span><span>${li(x.cf||[])} ${K.calc}</span><span>Invalida se</span><span>${li(x.inv||[])} ${K.calc}</span></div>`;
  const auto = `<details><summary>Respostas automáticas 1–17 (só números, sem interpretação) ${K.calc}</summary>${qa(x.an)}</details>`;
  const a = x.ai;
  if (a && a.esporte) { const s = a.esporte, m = a.mercado;
    return `<div class="sec"><h3>H · Conclusão explicada pela IA ${K.int}</h3>
    <p class="mu">Etapa esportiva: ${E(s.interpreter)} · importada ${E(s.imported_utc)} · ${E(s.temporal)} · registro ${E(s.registro)}. ${m?`Etapa de mercado: ${E(m.interpreter)} · ${E(m.imported_utc)}.`:"Etapa de mercado ainda pendente."}</p>
    <p class="qa"><b>Conclusão esportiva (congelada antes do mercado):</b> ${E(s.conclusao_esportiva)}</p><p class="qa"><b>Níveis a investigar:</b> ${li(s.niveis_investigar)}</p>
    ${s.tese?`<p class="qa"><b>Tese registrada:</b> ${E(s.tese.lado)} ${n1(s.tese.nivel)} · mecanismo: ${E(s.tese.mecanismo_principal)} · direções: ${Object.entries(s.tese.direcoes||{}).map(([k,v])=>`${E(k)} ${E(v)}`).join(", ")} · dados ausentes: ${li(s.tese.dados_ausentes)}</p>`:""}
    <div class="grow"><span>A favor</span><span>${li(s.a_favor)}</span><span>Contra</span><span>${li(s.contra)}</span><span>Confirma se</span><span>${li(s.confirmar_se)}</span><span>Invalida se</span><span>${li(s.invalidar_se)}</span></div>
    ${m?`<p class="qa"><b>Mercado:</b> ${icl(m.classe_integrada)} · acompanhar: ${E(m.linha_acompanhar)}</p>${m.invalidar_se&&m.invalidar_se.length?`<p class="qa"><b>Invalida a avaliação de mercado:</b> ${li(m.invalidar_se)}</p>`:""}`:`<p class="mu">Classe integrada automática nos cartões acima ${K.calc}; a da IA aparece depois da etapa de mercado.</p>`}
    <details><summary>Respostas da IA (${m?"25":"17"} perguntas)</summary>${qa(s.respostas)}${m?qa(m.respostas):""}</details>${auto}</div>`; }
  let h = `<div class="sec"><h3>H · Conclusão <span class="k k-calc">IA pendente</span></h3><p class="mu">Nenhuma interpretação da IA foi importada para esta edição. O texto abaixo é montado automaticamente com os números (sem interpretação livre) e não deve ser lido como análise da IA.</p>
    <p class="qa"><b>17. ${E(I.q["17"])}</b> ${E(x.an["17"])} ${K.calc}</p>${conf}`;
  if (x.aip && x.aip.esporte) { const p = x.aip.esporte;
    h += `<div class="gl"><b>Interpretação de edição anterior (${E(p.edicao)}), não revalidada para esta edição ${K.exp}:</b> ${E(p.conclusao_esportiva)}${x.aip.mercado?` · mercado naquela edição: ${E(x.aip.mercado.classe_integrada)}`:""}</div>`; }
  return h + auto + `</div>`;
}
function auditBlock(){
  const A = I.audit, S2 = A.summary||{}; const G = S2.geral||{};
  const rows = Object.entries(S2).filter(([k])=>k.startsWith("classe")||k.startsWith("integrada")||k==="geral"||k==="com interpretação da IA");
  return `<div class="sec"><h3>I · Auditoria ${A.day===I.meta.date?"desta rodada":"da rodada de "+E(A.day)} (tese pré-jogo × realizado)</h3><p class="mu">${E(A.note||"")} Taxa = lados que bateram no nível esportivo. Retorno = 1 unidade na linha e no preço gravados da casa (devolução = 0). IC 90% de Wilson. Mecanismo: cada componente (exposição, oportunidade coletiva, participação, eficiência, roteiro) é comparado ao habitual; "pelo mecanismo previsto" só quando o nível ainda bateria com os desvios favoráveis de volta ao habitual. Influência adversária não é separável num jogo (evidência insuficiente). Amostra de uma rodada não valida nada.</p>
    <div class="tw"><table><tr><th>Grupo</th><th>n</th><th>Bateram</th><th>Taxa</th><th>IC 90%</th><th>Hist. médio</th><th>Com casa</th><th>Retorno (u)</th></tr>${rows.map(([k,v])=>`<tr><td>${E(k)}</td><td>${v.n}</td><td>${v.hits}</td><td>${pc(v.rate)}</td><td>${pc(v.ic90[0])}–${pc(v.ic90[1])}</td><td>${pc(v.f_hist)}</td><td>${v.market_n}</td><td>${v.ret==null?"–":n1(v.ret,2)}</td></tr>`).join("")}</table></div>
    <p class="qa"><b>Mecanismos (teses automáticas):</b> ${Object.entries(S2.mecanismos||{}).map(([k,v])=>`${E(k)} ${v}`).join(" · ")}</p>
    ${S2.ia_teses?`<p class="qa"><b>Teses estruturadas da IA (${S2.ia_teses.n}):</b> ${Object.entries(S2.ia_teses.categorias||{}).map(([k,v])=>`${E(k)} ${v}`).join(" · ")} ${K.int}</p>`:`<p class="mu">Teses estruturadas da IA: nenhuma auditada nesta rodada.</p>`}
    ${S2.casos_independentes?`<p class="mu">Casos independentes: ${S2.casos_independentes.jogador_jogo} jogador-jogo em ${S2.casos_independentes.linhas} lados (${E(S2.casos_independentes.nota)}). Linha esportiva ${S2["linha esportiva"].hits}/${S2["linha esportiva"].n} · linha real da casa ${S2["linha real da casa (mesmo lado)"].hits}/${S2["linha real da casa (mesmo lado)"].n}${S2.clv_linha?` · CLV de linha: ${S2.clv_linha.favoravel} a favor, ${S2.clv_linha.contra} contra (${E(S2.clv_linha.nota)})`:""}. ${E((S2.discriminacao_classes||{}).nota||"")}</p>`:""}<p class="qa"><b>Tipos de erro:</b> ${Object.entries(S2.erros||{}).map(([k,v])=>`${E(k)} ${v}`).join(" · ")||"—"} · não jogaram: ${S2.nao_jogou??0}</p></div>`;
}
function regBlock(g, p, x){
  let h = `<div class="sec"><h3>Regime, oportunidades e redistribuição ${K.calc}</h3>`;
  const ch = (p.reg||{}).changes||[];
  h += `<p class="qa"><b>O histórico representa o jogador de hoje?</b> ${ch.length?ch.map(c=>`${E(c.kind)} ${E(c.direction)} desde ${E(c.start)} (${c.n_post} jogos depois × ${c.n_pre} antes${c.pre!=null?`; ${n1(c.pre,2)} → ${n1(c.post,2)} ${E(c.unit)}`:""}) · ${E(c.current)}`).join("<br>"):"sem mudança estrutural detectada na temporada atual"}</p><p class="mu">${E((p.reg||{}).note||"")}</p>`;
  const rv = p.rv, rm = rv && (rv.metrics||{})[S.m];
  if (rm) h += `<p class="qa"><b>Antes × depois (${E(rv.kind)} desde ${E(rv.start)}):</b> ${rm.txt?E(rm.txt):`média ${n1((rm.pre||{}).mean)} → ${n1((rm.post||{}).mean)}`} · minutos ${n1(rv.min_pre_med,0)} → ${n1(rv.min_post_med,0)} · ${Object.entries(rm.f_over||{}).map(([L,v])=>`mais de ${L}: ${pc(v.pre)} → ${pc(v.post)}`).join(" · ")}</p><p class="mu">${E(rv.note)}</p>`;
  const o = p.opps;
  if (o && o.temporada) { const R = [["min","Minutos",1],["fga","FGA",1],["fg2a","2PA",1],["fg3a","3PA",1],["fta","FTA",1],["tsa_pm","Tentativas por 36",1],["fga_share","% dos FGA da equipe em quadra",0],["ts","TS%",0],["p3","3P%",0],["fg3a_share","3PA/FGA",0],["ast","AST",2],["ast_rate","AST por cesta dos companheiros em quadra (proxy)",0],["reb","REB",2],["reb_cap","Captura de rebotes (proxy)",0],["oreb","OREB",2],["dreb","DREB",2],["oreb_cap","Captura ofensiva (proxy)",0],["dreb_cap","Captura defensiva (proxy)",0]];
    h += `<details><summary>Exposição × oportunidade × participação × eficiência</summary><div class="tw"><table><tr><th></th><th>Temporada</th><th>L10</th><th>L5</th></tr>${R.filter(([k])=>o.temporada[k]!=null).map(([k,l,d])=>`<tr><td>${E(l)}</td>${["temporada","L10","L5"].map(w=>`<td>${d?n1((o[w]||{})[k],d):pc((o[w]||{})[k])}</td>`).join("")}</tr>`).join("")}</table></div><p class="mu">Observado: ${E(o.labels.observado)}. Derivado: ${E(o.labels.derivado)}. Proxy: ${E(o.labels.proxy)}. Indisponível: ${E(o.labels.indisponivel)}.</p></details>`; }
  const rd = ((g.teams||{})[String(p.tid)]||{}).redistribution||[];
  if (rd.length) h += `<details><summary>Redistribuição de responsabilidades (${rd.length})</summary>${rd.map(z=>`<p class="qa"><b>${E(z.n)}</b> · ${E(z.situacao)} · ${z.n_without} jogos sem ele</p>${z.rows&&z.rows.length?`<div class="tw"><table><tr><th>Jogador</th><th>com/sem</th><th>Δ min</th><th>Δ FGA</th><th>Δ 3PA</th><th>Δ FTA</th><th>Δ AST</th><th>Δ REB</th><th>Δ FGA/36</th></tr>${z.rows.map(r=>`<tr${r.pid===p.pid?' style="font-weight:600"':""}><td>${E(r.n)}</td><td>${r.n_with}/${r.n_without}</td><td>${n1(r.d_mins)}</td><td>${n1(r.d_fga)}</td><td>${n1(r.d_fg3a)}</td><td>${n1(r.d_fta)}</td><td>${n1(r.d_ast)}</td><td>${n1(r.d_reb)}</td><td>${n1(r.d_fga36)}</td></tr>`).join("")}</table></div>`:""}<p class="mu">${E(z.note)}</p>`).join("")}</details>`;
  if (x.cb && p.cdep && p.cdep[S.m]) { const d = p.cdep[S.m]; h += `<p class="qa"><b>Combinado:</b> correlação entre componentes ${Object.entries(d.corr).map(([k,v])=>`${E(k)} ${n1(v,2)}`).join(" · ")} · participação ${Object.entries(d.share).map(([k,v])=>`${MKs[k]} ${pc(v)}`).join(" · ")}. Histórico do total no mesmo jogo; nenhuma probabilidade presume independência.</p>`; }
  const cq = (g.cq||[]).filter(c=>!c.jogador||c.jogador===p.n);
  if (cq.length) h += `<p class="qa"><b>Contexto qualitativo importado ${K.int}:</b></p><ul>${cq.map(c=>`<li><b>${E(c.status)}</b> · ${E(c.tipo)} · ${E(c.informacao)} — ${E(c.interpretacao)} <span class="mu">(${E(c.fonte)}, ${E(c.publicado_utc||c.coletado_utc)}, confiança ${E(c.confianca)}; não altera projeções)</span></li>`).join("")}</ul>`;
  return h + `</div>`;
}
// ------------------------------------------------------------------ INTEL-1.2: Radar de Tendências (§17) — triagem visual do universo, sem pontuação
const ODMIN = 1.50;   // filtro de investigação configurável na tela; não é aprovação econômica
function radarRows(){
  const out = [];
  for (const g of I.games) for (const p of g.players) for (const [m,x] of Object.entries(p.m||{})) {
    if (!p.log) continue;
    const v = vals(p,m), mk = x.mk||{};
    for (const s of ["Over","Under"]) {
      const t = x.th[s]; if (t.level==null) continue;
      const sv = (mk.sides||{})[s]||{};
      const L = sv.exec_line ?? (mk.available ? mk.line : t.level);
      const all = fAt(v,L,s), l10 = fAt(v.slice(-10),L,s), l5 = fAt(v.slice(-5),L,s);
      const seq = v.slice(-10).map(a => a===L ? "=" : ((s==="Over"?a>L:a<L) ? "✓" : "✗"));
      const h2h = ((x.op||{}).h2h||[]);
      const h2hk = h2h.filter(r => s==="Over" ? r.v>L : r.v<L).length;
      const id = x.id||{}, mins = id.min||{};
      const mL10 = (mins.L10||{}).mean, mT = (mins.temporada||{}).mean;
      const dMin = mL10!=null && mT ? mL10/mT-1 : null;
      const regs = ((p.reg||{}).changes||[]).filter(c=>!String(c.current||"").startsWith("encerrada"));
      // zonas só nas métricas de arremesso; em 3PM só as zonas de 3 (nunca a compatibilidade do perfil inteiro)
      const Z3 = ["c3_a","c3_b","ab3"], zcAll = (p.zn||{}).compat;
      const zr = zcAll && ["pts","fg3m","pr","pa","pra"].includes(m) ? zcAll.zonas.filter(q => m!=="fg3m" || Z3.includes(q.z)) : null;
      // INTEL-1.2: favorável/contrário só pelas leituras inequívocas (misto e sem referência ficam fora)
      const ZF = ["cede volume e eficiência","cede volume (eficiência habitual)","cede eficiência (volume habitual)"], ZR = ["restringe volume e eficiência","restringe volume","restringe eficiência"];
      const zw = f => zr.filter(q=>f(q.leitura)).reduce((a,q)=>a+(q.share_jogador||0),0);
      const zc = zr ? {peso_cede: zw(l=>ZF.includes(l)), peso_restringe: zw(l=>ZR.includes(l)), peso_misto: zw(l=>l.startsWith("misto")),
                       peso_insuficiente: zw(l=>l.startsWith("informação")||l.includes("sem referência"))} : null;
      const contra = t.flags.filter(f=>"CD".includes(f.w)).length;
      out.push({g,p,m,x,s,t,L,house: !!mk.available, odd: sv.exec_odd ?? null, book: sv.exec_book, age: sv.exec_age_min, all, l10, l5, seq, h2h, h2hk, mL10, mT, dMin,
        proj: p.e1 ?? p.pm, st5: id.st5, regs, zc, contra, ag: x.ag, ia: iaSt(x), tri: ((p.tri||{})[m]||{}).d, rel: (x.op||{}).rel_v});
    }
  }
  return out;
}
function radar(){
  const R = radarRows();
  let h = `<div class="itop"><button class="ibtn" data-mesa>← Mesa</button></div><h1>Radar de Tendências</h1>
  <p class="lead">Todo o universo com nível esportivo (inclusive fora das seleções do V7.1). Linha = a da casa quando há preço executável; senão, a principal da casa; sem casa, o nível esportivo. Frequência histórica não é probabilidade. Não há pontuação: a ordem é só a frequência no L10.</p>
  <div class="gl">${K.calc} triagem automática · ${K.int} interpretação da IA (coluna "Análise"). Preço = melhor cotação EXECUTÁVEL (idade própria dentro do limite); vencidas e retiradas não aparecem aqui. Odd mínima ${ODMIN.toFixed(2).replace(".",",")} é filtro de investigação, não aprovação.</div>
  <div class="itop"><select id="rg"><option value="all">Todos os jogos</option>${I.games.map(g=>`<option value="${E(g.id)}">${E(gname(g))}</option>`).join("")}</select>
  <select id="rm"><option value="all">Todos os mercados</option>${Object.entries(MK).map(([k,v])=>`<option value="${k}">${v}</option>`).join("")}</select>
  <select id="rs"><option value="all">Over e Under</option><option>Over</option><option>Under</option></select>
  <select id="rf"><option value="0">Freq. L10: qualquer</option><option value="0.6">L10 ≥ 60%</option><option value="0.7" selected>L10 ≥ 70%</option><option value="0.8">L10 ≥ 80%</option></select>
  <label class="mu">odd ≥ <input id="ro" type="number" step="0.05" value="${ODMIN}" style="width:5em"></label>
  <select id="rp"><option value="house" selected>Com linha da casa</option><option value="yes">Só com preço executável</option><option value="all">Todo o universo (inclui níveis sem casa)</option></select>
  <select id="rx"><option value="all">Matchup: todos</option><option value="cede">Zonas: defesa cede o perfil</option><option value="rest">Zonas: defesa restringe</option><option value="perm">Concessão relativa ≥ 105%</option><option value="forte">Concessão relativa ≤ 95%</option></select>
  <select id="rmin"><option value="all">Minutos: todos</option><option value="up">L10 ≥ +8% vs temporada</option><option value="down">L10 ≤ −8%</option></select>
  <select id="rr"><option value="all">Regime: todos</option><option value="reg">Com mudança em vigor</option><option value="tit">Titularidade mudou (L5 × temporada)</option></select>
  <select id="rc"><option value="all">Contradições: todas</option><option value="0">Sem contradição</option><option value="1">Com contradição</option></select>
  <select id="ria"><option value="all">Análise: todas</option>${Object.entries(IAL).map(([k,v])=>`<option value="${k}">${v}</option>`).join("")}</select>
  <input class="q" id="rq" type="search" placeholder="Jogador ou time"></div><p class="mu" id="rn"></p><div class="tw" id="rl"></div>`;
  el.innerHTML = h; bindTop();
  const val = id => $i(id).value;
  const draw = () => {
    const q = val("rq").trim().toLowerCase(), fmin = +val("rf"), omin = +val("ro")||0;
    let z = R.filter(r => (val("rg")==="all"||r.g.id===val("rg")) && (val("rm")==="all"||r.m===val("rm")) && (val("rs")==="all"||r.s===val("rs"))
      && (r.l10.f??0) >= fmin && (val("rp")!=="house" || r.house) && (r.odd==null ? val("rp")!=="yes" : r.odd >= omin)
      && (val("rx")==="all" || (val("rx")==="cede" && r.zc && (r.zc.peso_cede||0) >= 0.3) || (val("rx")==="rest" && r.zc && (r.zc.peso_restringe||0) >= 0.3)
          || (val("rx")==="perm" && r.rel!=null && r.rel>=1.05) || (val("rx")==="forte" && r.rel!=null && r.rel<=0.95))
      && (val("rmin")==="all" || (val("rmin")==="up" && r.dMin!=null && r.dMin>=0.08) || (val("rmin")==="down" && r.dMin!=null && r.dMin<=-0.08))
      && (val("rr")==="all" || (val("rr")==="reg" && r.regs.length) || (val("rr")==="tit" && r.st5!=null && r.x.id && r.x.id.st!=null && Math.abs(r.st5-r.x.id.st)>=0.4))
      && (val("rc")==="all" || (val("rc")==="0" ? !r.contra : r.contra>0)) && (val("ria")==="all" || r.ia===val("ria"))
      && (!q || (r.p.n+" "+r.p.team+" "+gname(r.g)).toLowerCase().includes(q)));
    z.sort((a,b)=>(b.l10.f??0)-(a.l10.f??0) || (b.all.f??0)-(a.all.f??0));
    $i("rn").textContent = `${z.length} de ${R.length} lados. Toque numa linha para abrir a origem da tendência.`;
    $i("rl").innerHTML = `<table><tr><th>Jogador</th><th>Mercado</th><th>Lado · linha</th><th>Odd (casa · idade)</th><th>Últimos 10</th><th>Temp · L10 · L5</th><th>H2H</th><th>Min L10 / temp · proj.</th><th>Tit. L5</th><th>Matchup</th><th>Calendário L5</th><th>Regime</th><th>Contra</th><th>Análise</th></tr>` +
      z.slice(0,300).map((r,i)=>`<tr class="row" data-ri="${R.indexOf(r)}"${r.g.started?' style="opacity:.55"':""}><td><b>${E(r.p.n)}</b><br><span class="mu">${E(r.p.team)} · ${E(gname(r.g))} ${E(r.g.tip)}</span></td><td>${MKs[r.m]}</td>
        <td>${r.s==="Over"?"Mais":"Menos"} de ${n1(r.L)}${r.L!==r.t.level?`<br><span class="mu">nível esp. ${n1(r.t.level)}</span>`:""}</td>
        <td>${r.odd?`<b>${od(r.odd)}</b><br><span class="mu">${E(r.book||"")} · ${r.age??"–"} min</span>`:'<span class="mu">sem preço executável</span>'}</td>
        <td style="font-family:monospace;white-space:nowrap">${r.seq.join("")}</td>
        <td>${pc(r.all.f)} · <b>${pc(r.l10.f)}</b> · ${pc(r.l5.f)}<br><span class="mu">${r.all.k}/${r.all.d}</span></td>
        <td>${r.h2h.length?`${r.h2hk}/${r.h2h.length}<br><span class="mu">${r.h2h.map(q=>n1(q.v,0)).join(" ")}</span>`:"–"}</td>
        <td>${n1(r.mL10,0)} / ${n1(r.mT,0)}${r.dMin!=null?` <span class="mu">(${r.dMin>0?"+":""}${Math.round(100*r.dMin)}%)</span>`:""}<br><span class="mu">proj. ${n1(r.proj,0)}</span></td>
        <td>${pc(r.st5)}</td>
        <td>${r.rel!=null?`conc. ${pc(r.rel)}`:""}${r.zc?`<br><span class="mu">zonas: cede ${pc(r.zc.peso_cede)} · restringe ${pc(r.zc.peso_restringe)} · misto ${pc(r.zc.peso_misto)} · sem ref. ${pc(r.zc.peso_insuficiente)}</span>`:""}</td>
        <td>${r.ag&&r.ag.L5_var!=null?`${r.ag.L5_var>0?"+":""}${Math.round(100*r.ag.L5_var)}% <span class="mu">(calend. ${r.ag.L5_cal>0?"+":""}${Math.round(100*r.ag.L5_cal)}%)</span>`:"–"}</td>
        <td>${r.regs.length?E(r.regs.map(c=>c.kind).join(", ")):"–"}</td><td>${r.contra||"–"}</td><td>${iab(r.x)}<br><span class="mu">${E(r.tri||"")}</span></td></tr>`).join("") + `</table>${z.length>300?`<p class="mu">Mostrando 300 de ${z.length}; refine os filtros.</p>`:""}`;
    $i("rl").querySelectorAll("[data-ri]").forEach(tr => tr.onclick = () => { const r = R[+tr.dataset.ri]; go({v:"ficha", g:r.g.id, p:r.p.pid, m:r.m, lv:r.L}); });
  };
  ["rg","rm","rs","rf","ro","rp","rx","rmin","rr","rc","ria"].forEach(i => $i(i).onchange = draw); $i("rq").oninput = draw; $i("ro").oninput = draw; draw();
}
function zoneBlock(g, p, x){
  const zn = p.zn, ag = x.ag;
  let h = "";
  if (ag && ag.txt) h += `<div class="sec"><h3>Adversários anteriores (calendário) ${K.calc}</h3><div class="tw"><table><tr><th></th><th>Jogos</th><th>Média</th><th>Min</th><th>Por 36</th><th>Concessão dos adversários (mediana = 100%)</th><th>Fortes / permissivos</th></tr>${["temporada","L10","L5"].map(k=>{const w=ag[k]; return w?`<tr><td>${k}</td><td>${w.n}</td><td>${n1(w.media)}</td><td>${n1(w.min,0)}</td><td>${n1(w.por36)}</td><td>${pc(w.adv_rel)} <span class="mu">(${w.adv_n} com dado)</span></td><td>${w.adv_fortes} / ${w.adv_permissivos}</td></tr>`:"";}).join("")}</table></div><p class="qa">${E(ag.txt)}</p><p class="mu">Concessão de cada adversário até a véspera daquele jogo (sem vazamento). Referência proporcional, não efeito estimado.</p></div>`;
  if (zn && zn.perfil && zn.perfil.zonas) {
    const pf = zn.perfil, c = zn.compat;
    const dz = (((g.teams||{})[String(p.tid===+g.home?g.away:g.home)]||{}).defesa_zonas||{}).perfil;
    const D = dz ? Object.fromEntries(dz.zonas.map(z=>[z.z,z])) : {};
    h += `<div class="sec"><h3>Zonas de arremesso × defesa de hoje ${K.obs}</h3><p class="mu">Play-by-play da ESPN até a véspera (${pf.n} arremessos em ${pf.jogos} jogos). Defesa = arremessos dos adversários contra ela × hábito desses adversários contra os outros times (só adversários com referência). Arremessos sem coordenada válida ficam em zona desconhecida (${pc((pf.cobertura||{}).zona_desconhecida)} da base). Descritivo: não é multiplicador.</p>
      <div class="tw"><table><tr><th>Zona</th><th>Tent./jogo</th><th>% do perfil (L10)</th><th>FG% (liga)</th><th>Pts/arremesso</th><th>Defesa: freq. relativa</th><th>Defesa: FG − esperado</th><th>Amostra def.</th><th>Leitura</th></tr>${pf.zonas.map(z=>{const d=D[z.z]||{}; const cr=((c||{}).zonas||[]).find(q=>q.z===z.z); return `<tr${(z.share||0)>=0.1?' style="font-weight:600"':""}><td>${E(z.lbl)}</td><td>${n1(z.fga_j)}</td><td>${pc(z.share)} (${pc(z.share_l10)})</td><td>${pc(z.fg)} (${pc(z.fg_liga)})</td><td>${n1(z.pps,2)}</td><td>${pc(d.freq_rel)}</td><td>${d.eff_pp!=null?(d.eff_pp>0?"+":"")+n1(100*d.eff_pp)+" p.p.":"–"}</td><td>${d.n??"–"}${d.cobertura_ref!=null?` <span class="mu">(${pc(d.cobertura_ref)} c/ ref.)</span>`:""}</td><td>${E(cr?cr.leitura:"")}</td></tr>`;}).join("")}</table></div>
      ${c?`<p class="qa">${E(c.txt)}</p>`:""}<p class="mu">Rótulos da ESPN no perfil: ${Object.entries(pf.rotulos_espn||{}).map(([k,v])=>`${E(k)} ${pc(v)}`).join(" · ")}. ${E(pf.nota)}.</p></div>`;
  } else if (zn && zn.perfil && zn.perfil.txt) h += `<div class="sec"><h3>Zonas de arremesso</h3><p class="mu">${E(zn.perfil.txt)}</p></div>`;
  return h;
}
function render(){ if (S.v==="jogo") jogo(); else if (S.v==="ficha") ficha(); else if (S.v==="radar") radar(); else mesa(); }
// aba na barra de guias da interface
const tabs = document.getElementById("tabs");
if (tabs && !tabs.querySelector('[data-k="intel"]')) { const a = document.createElement("a"); a.href = "#intel"; a.dataset.k = "intel"; a.innerHTML = `Inteligência<small>${sides().filter(z=>z.t.integrated===ORDER[0]).length} fund.</small>`; tabs.appendChild(a); }
render();
if (!location.hash && document.getElementById("bdh-intel").dataset.open === "1") location.hash = "#intel";
else if (location.hash==="#intel") dispatchEvent(new HashChangeEvent("hashchange"));
})();
