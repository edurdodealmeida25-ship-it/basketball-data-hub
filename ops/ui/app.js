{
'use strict';
/* ---------- utilidades ---------- */
const $=(s,r=document)=>r.querySelector(s);
const $$=(s,r=document)=>Array.from(r.querySelectorAll(s));
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pn=s=>{if(s==null)return null;if(typeof s==='number')return s;const t=String(s).replace(/<[^>]+>/g,'').replace(/−/g,'-').replace(/%|′|\s/g,'').replace(/\((\d+)º\)/,'');const m=t.match(/^[+-]?\d+(?:\.\d{3})*(?:,\d+)?|^[+-]?\d+(?:\.\d+)?/);if(!m)return null;let x=m[0];x=x.includes(',')?x.replace(/\./g,'').replace(',','.'):x;const v=parseFloat(x);return isNaN(v)?null:v};
const f1=(v,d=1)=>v==null||isNaN(v)?'—':Number(v).toFixed(d).replace('.',',');
const sg=(v,d=1)=>v==null?'—':(v>0?'+':v<0?'−':'')+f1(Math.abs(v),d);
const slug=s=>String(s).normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
const norm=s=>String(s).normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase();
const ic=n=>`<svg class="ic" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const ML={pts:'Pontos',reb:'Rebotes',ast:'Assistências',fg3m:'Cestas de 3',pra:'PRA',mins:'Minutos',stl:'Roubos',blk:'Tocos',tov:'Turnovers'};
const M4=['pts','reb','ast','fg3m'];
const ST={'':'Não listado','fora':'Fora','questionável':'Questionável','provável':'Provável'};
const stChip=s=>s==='fora'?`<span class="chip r">${ic('x')}Fora</span>`:s==='questionável'?`<span class="chip a">${ic('alert')}Questionável</span>`:s==='provável'?`<span class="chip a">Provável</span>`:`<span class="chip n">Não listado no boletim</span>`;
const dirChip=d=>!d?'<span class="mu">—</span>':d==='alta'?`<span class="chip b">${ic('up')}Alta</span>`:d==='baixa'?`<span class="chip b">${ic('down')}Baixa</span>`:`<span class="chip">${ic('eq')}Estabilidade</span>`;
const CS={'Cenário condicionado à disponibilidade':'Condicionado à disponibilidade'};
const KLD={'Convergência forte':'Destaque principal','Convergência moderada':'Destaque secundário'};
const clsChip=c=>(c=KLD[c]||c,!c?'<span class="mu">—</span>':/Convergência forte|Destaque principal/.test(c)?`<span class="chip b">${esc(c)}</span>`:/Convergência moderada|Destaque secundário/.test(c)?`<span class="chip b" style="background:transparent;border:1px solid var(--blue)">${esc(c)}</span>`:/conflito|condicionado/i.test(c)?`<span class="chip a" title="${esc(c)}">${esc(CS[c]||c)}</span>`:`<span class="chip">${esc(c)}</span>`);
const tm=a=>`<span class="tm">${esc(a)}</span>`;

let R,GAMES=[],G={},PL={},PLIST=[],META={};
const LZ=[];
function lazy(summary,fn,open,cls=''){const i=LZ.push(fn)-1;return `<details class="x ${cls}" data-lz="${i}"${open?' open':''}><summary>${summary}</summary><div class="bd"></div></details>`}
function fillLazy(d){if(!d||d.dataset.done)return;const i=+d.dataset.lz;if(isNaN(i)||!LZ[i])return;d.dataset.done=1;$('.bd',d).innerHTML=LZ[i]();$$('details[open][data-lz]',d).forEach(fillLazy)}
document.addEventListener('toggle',e=>{if(e.target.matches&&e.target.matches('details[data-lz]')&&e.target.open)fillLazy(e.target)},true);

/* ---------- tabelas ---------- */
function cellH(c){return typeof c==='string'?c:c.h}
function deco(h){const t=String(h).trim();if(t==='Fora')return '<span class="chip r">Fora</span>';if(/^Em dúvida/.test(t))return `<span class="chip a">${t}</span>`;if(t==='Provável')return '<span class="chip a">Provável</span>';if(t==='Disponível')return '<span class="chip n">Disponível</span>';return h}
function table(b,o={}){
  const hd=b.hd||[],rows=b.rows||[],num=b.num||[];
  const ncol=Math.max(1,...hd.map(r=>r.length),...rows.map(r=>r.length));
  const sortable=o.sort!==false&&rows.length>3&&hd.length===1;
  const id='t'+Math.random().toString(36).slice(2,8);
  let h='';
  if(o.filter!==false&&rows.length>14)h+=`<div class="tbar"><input type="search" aria-label="Filtrar tabela" placeholder="Filtrar ${rows.length} linhas…" data-filter="${id}"></div>`;
  h+=`<div class="tbl${rows.length>14?' tall':''}${ncol>5?' fc':''}"><table id="${id}">`;
  if(hd.length)h+='<thead>'+hd.map(r=>'<tr>'+r.map((c,j)=>`<th class="${num[j]?'nr':''}${sortable?' so':''}"${sortable?' tabindex="0" aria-sort="none"':''}${typeof c!=='string'&&c.span?` colspan="${c.span}"`:''}>${cellH(c)}</th>`).join('')+'</tr>').join('')+'</thead>';
  h+='<tbody>'+rows.map(r=>{if(r.length===1&&typeof r[0]!=='string'&&r[0].span)return `<tr class="sub"><td class="span" colspan="${ncol}">${r[0].h}</td></tr>`;return '<tr>'+r.map((c,j)=>`<td class="${num[j]?'nr':''}"${typeof c!=='string'&&c.v!=null?` data-v="${c.v}"`:''}${typeof c!=='string'&&c.span?` colspan="${c.span}"`:''}>${deco(cellH(c))}</td>`).join('')+'</tr>'}).join('')+'</tbody></table></div>';
  return h;
}
function sortTable(th){
  const tbl=th.closest('table'),tb=tbl.tBodies[0],j=[...th.parentNode.children].indexOf(th);
  const dir=th.getAttribute('aria-sort')==='descending'?'ascending':'descending';
  $$('th.so',tbl).forEach(x=>x.setAttribute('aria-sort','none'));th.setAttribute('aria-sort',dir);
  const rows=[...tb.rows].filter(r=>!r.classList.contains('sub'));
  const key=r=>{const c=r.cells[j];if(!c)return null;if(c.dataset.v)return +c.dataset.v;const v=pn(c.textContent);return v==null?c.textContent.trim().toLowerCase():v};
  rows.sort((a,b)=>{const x=key(a),y=key(b);if(x===y)return 0;if(x==null||x==='—')return 1;if(y==null||y==='—')return -1;const r=typeof x==='number'&&typeof y==='number'?x-y:String(x).localeCompare(String(y),'pt');return dir==='ascending'?r:-r});
  rows.forEach(r=>tb.appendChild(r));
}
document.addEventListener('click',e=>{const th=e.target.closest('th.so');if(th&&!th.closest('[data-own]'))sortTable(th)});
document.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches('th.so')&&!e.target.closest('[data-own]')){e.preventDefault();sortTable(e.target)}});
document.addEventListener('input',e=>{const id=e.target.dataset&&e.target.dataset.filter;if(!id)return;const q=norm(e.target.value);const t=document.getElementById(id);[...t.tBodies[0].rows].forEach(r=>{r.hidden=q&&!norm(r.textContent).includes(q)})});

/* ---------- árvore genérica ---------- */
function rb(bl){return (bl||[]).map(b=>{switch(b.t){
  case 'h':return `<h4>${esc(b.x)}</h4>`;
  case 'p':return b.warn?`<div class="note">${b.h}</div>`:`<p class="${b.mu?'mu sm':''}">${b.h}</p>`;
  case 'ul':return `<ul class="cl ${b.mu?'mu sm':''}">${b.i.map(x=>`<li>${x}</li>`).join('')}</ul>`;
  case 'tb':return table(b);
  case 'd':return lazy(b.s,()=>rb(b.c));
  case 'card':return `<div class="panel" style="margin:8px 0">${rb(b.c)}</div>`;
  default:return ''}}).join('')}

/* ---------- índice ---------- */
function build(){
  GAMES=R.games;GAMES.forEach(g=>{G[g.id]=g;g.label=`${g.away} @ ${g.home}`});
  const byLabel={};GAMES.forEach(g=>byLabel[g.label]=g);
  R.search.forEach(s=>{const g=byLabel[s.g];PL[s.n]={n:s.n,t:s.t,o:s.o,gid:g?g.id:'',tip:s.h,st:s.st,mn:s.mn,m:s.m,proj:{},reads:[],picks:[],pos:'',roles:[]}});
  GAMES.forEach(g=>{
    Object.entries(g.proj).forEach(([m,t])=>{t.rows.forEach(r=>{const o={};t.hd.forEach((h,i)=>o[h]=r[i]);const n=o['Jogador']&&o['Jogador'].t;if(!n)return;
      if(!PL[n])PL[n]={n,t:o['Time'].t,o:o['Time'].t===g.away?g.home:g.away,gid:g.id,tip:g.tip,st:'',mn:null,m:{},proj:{},reads:[],picks:[],pos:'',roles:[]};
      PL[n].proj[m]=o})});
    Object.entries(g.classes).forEach(([c,items])=>items.forEach(it=>{const p=PL[it.name];if(p){p.reads.push({cls:c,...it});const mp=it.x.match(/º vs ([GFC])\b/);if(mp&&!p.pos)p.pos=mp[1]}}));
    g.picks.forEach(pk=>{const p=PL[pk.name];if(p){p.picks.push(pk);p.pos=pk.pos||p.pos;p.roles=pk.tags.filter(t=>t!==p.t&&!/\(ESPN\)/.test(t))}});
    Object.entries(g.fichas).forEach(([n,f])=>{if(PL[n])PL[n].ficha=f});
    Object.entries(g.hist).forEach(([n,h])=>{if(PL[n])PL[n].hist=h});
  });
  PLIST=Object.values(PL);PLIST.forEach(p=>p.slug=slug(p.n));
}
function readFor(p,m){const pk=p.picks.find(x=>x.metric===m);if(pk){const c=(pk.chips.find(x=>/^Convergência|^Destaque (principal|secundário)|^Sinal|^Estab|^Cená/.test(x))||'');const d=(pk.chips.find(x=>/^Direção/.test(x))||'').replace('Direção: ','');const s=(pk.chips.find(x=>/^Sustentação/.test(x))||'').replace('Sustentação: ','');return {cls:c,dir:d,sus:s,x:pk.porque,flags:[],pick:pk}}
  const r=p.reads.find(x=>x.metric===m);if(r)return {cls:r.cls,dir:r.dir==='estabilidade'?'estabilidade':r.dir,sus:'',x:r.x,flags:r.flags};
  const pr=p.proj[m];if(pr&&pr['Classe'])return {cls:pr['Classe'].t,dir:'',sus:'',x:'',flags:[]};return null}

/* ---------- cabeçalho / navegação ---------- */
function audd(){const a=R.audit;if(!a)return '';const m=(a.h1+' '+a.meta).match(/(\d{2})\/(\d{2})(?:\/\d{4})?/);return m?`${m[1]}/${m[2]}`:''}
function shell(){
  const gl=GAMES.map(g=>`<a href="#jogo-${g.id}" data-nav="jogo-${g.id}" class="${g.picks.length?'hasc':''}"><span class="gm"><span>${esc(g.label)}</span><i>${esc(g.tip)}</i></span>${g.picks.length?`<span class="hl${g.picks.some(pk=>/forte|principal/.test(pkCls(pk)))?' st':''}" title="${g.picks.length} destaque(s)${g.picks.some(pk=>/forte|principal/.test(pkCls(pk)))?', com destaque principal':''}">${g.picks.length}</span>`:''}</a>`).join('')+'<p class="mu sm" style="margin:8px 10px 0">Número = destaques do confronto; contorno escuro = há destaque principal.</p>';
  $('#side').innerHTML=`<nav class="nav" aria-label="Seções">
   <a href="#visao" data-nav="visao">${ic('grid')}Visão geral</a>
   <a href="#destaques" data-nav="destaques">${ic('star')}Destaques da rodada<span class="ct">${GAMES.reduce((a,g)=>a+g.picks.length,0)}</span></a>
   <a href="#jogadores" data-nav="jogadores">${ic('users')}Jogadores<span class="ct">${PLIST.length}</span></a>
   <a href="#explorador" data-nav="explorador">${ic('search')}Explorador estatístico</a>
   ${(R.round||[]).length?`<a href="#rodada" data-nav="rodada">${ic('book')}Detalhes da rodada</a>`:''}${(R.extras||[]).map(x=>`<a href="#extra-${x.id}" data-nav="extra-${x.id}">${ic('pulse')}${esc(x.title)}</a>`).join('')}
   ${R.audit?`<a href="#auditoria" data-nav="auditoria">${ic('check')}Auditoria${audd()?`<span class="ct">${esc(audd())}</span>`:''}</a>`:''}
   <a href="#metodologia" data-nav="metodologia">${ic('book')}Metodologia</a>
   <a href="#status" data-nav="status">${ic('pulse')}Status operacional</a></nav>
   <h6>Confrontos · horário de Brasília</h6><nav class="nav" aria-label="Confrontos">${gl}</nav>`;
  const M=META;
  $('#hmeta').innerHTML=`<div class="k"><span>Rodada</span><b>${esc(M.date_br)}</b></div>
   <div class="k"><span>Relatório</span><b><span class="pill">${esc(M.kind)}</span></b></div>
   <div class="k"><span>Atualizado</span><b>${esc(M.generated)}</b></div>
   <div class="k opt"><span>Base</span><b class="st"><i class="dot"></i>até ${esc(M.base_br)}</b></div>
   <div class="k opt"><span>Boletim</span><b class="st"><i class="dot"></i>${esc(M.bulletin)}</b></div>
   ${M.next?`<div class="k opt"><span>Próxima atualização</span><b>${esc(M.next)}</b></div>`:''}`;
}
function mmeta(){const M=META;const el=document.getElementById('mmeta');if(el)el.innerHTML=`<span><b>${esc(M.date_br)}</b></span><span>${esc(M.kind)}</span><span>Atualizado <b>${esc(M.generated_time)}</b></span><span>Boletim <b>${esc(M.bulletin.replace(' (Brasília)',''))}</b></span>${M.next?`<span>Próxima <b>${esc(M.next)}</b></span>`:''}`}
function setNav(key){$$('[data-nav]').forEach(a=>{const on=a.dataset.nav===key;a.classList.toggle('on',on);if(on)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')})}

/* ---------- componentes ---------- */
const f5=s=>`<span class="f5" aria-label="Últimos 5: ${esc(s)}">${[...s].map(c=>`<i class="${c==='V'?'w':'l'}">${c}</i>`).join('')}</span>`;
function teamOf(g,ab){return g.head.teams.find(t=>t.ab===ab)||{}}
function gcard(g){
  const a=teamOf(g,g.away),h=teamOf(g,g.home);
  const pot=g.potential?g.potential.rows.find(r=>/Posses/.test(r.ind)):null;
  const out=Object.values(g.head.absences).join(' ').match(/fora:/g);
  const fs=g.picks.filter(pk=>/forte|principal/.test(pkCls(pk))).length,ms=g.picks.length-fs;
  return `<a class="gcard${g.picks.length?' hasc':''}" href="#jogo-${g.id}"><div class="r1"><span class="tip">${esc(g.tip)}</span><span>${g.picks.length?`${fs?`<span class="chip b">${fs} principa${fs>1?'is':'l'}</span> `:''}${ms?`<span class="chip">${ms} secundário${ms>1?'s':''}</span>`:''}`:'sem destaque'}</span></div>
   ${[a,h].map((t,i)=>`<div class="tm-row"><span class="sw" style="background:${esc(t.color)}"></span><span class="ab">${esc(t.ab)}</span><span class="rec">${esc(t.record)} · ${esc(t.rank)}</span>${f5(t.last5||'')}</div>`).join('')}
   <div class="r3">${pot?`<span class="pc pc-${esc(pot.ck)}">Ritmo ${esc(pot.cls.toLowerCase())}</span>`:''}${(()=>{const t=Object.entries(g.head.absences).filter(([k,x])=>/fora:/.test(x)).map(([k])=>k);const d=Object.entries(g.head.absences).filter(([k,x])=>/dúvida/.test(x)).map(([k])=>k);return (t.length?`<span class="chip r">Fora: ${esc(t.join(', '))}</span>`:'')+(d.length?`<span class="chip a">Dúvida: ${esc(d.join(', '))}</span>`:'')+(!t.length&&!d.length?'<span class="chip n">Sem desfalque relevante</span>':'')})()}</div></a>`;
}

/* L10 em barras */
function l10Series(p,m){
  if(p.ficha&&p.ficha.l10.length){return p.ficha.l10.slice().reverse().map(r=>({v:r.dnp?null:r[m],o:r.o.replace(/^(vs|@) /,''),ha:r.o.startsWith('@')?'@':'vs',min:r.min,d:r.d,dnp:r.dnp}))}
  const pk=p.picks.find(x=>x.metric===m);if(pk)return pk.l10.map(r=>({v:r.v,o:r.o,min:r.min,d:''}));return [];
}
function l10Chart(p,m){
  const s=l10Series(p,m);if(!s.length)return `<p class="mu sm">Sem as 10 últimas atuações detalhadas para este jogador nesta edição (só há ficha para quem joga ≥ 15 min).</p>`;
  const pr=p.proj[m]||{};const season=pr['Temp.']?pn(pr['Temp.'].t):null;
  const pk=p.picks.find(x=>x.metric===m);const line=pk?pk.line:null;
  const vals=s.map(x=>x.v).filter(v=>v!=null);const mx=Math.max(1,...vals,season||0,line||0)*1.22;
  const mins=s.map(x=>x.min).filter(v=>v!=null).sort((a,b)=>a-b);const med=mins.length?mins[Math.floor(mins.length/2)]:null;
  const atyp=x=>med!=null&&x.min!=null&&x.min<med*0.75;
  const plotH=100;
  const bars=s.map(x=>{const hit=line!=null&&x.v!=null?(pk.side==='Over'?x.v>line:x.v<line):null;
    const cls=x.dnp||x.v==null?'dnp':hit===true?'hit':hit===false?'miss':'';
    const h=x.v==null?100:Math.max(1.5,x.v/mx*100);
    return `<div class="col" title="${esc((x.d?x.d+' · ':'')+(x.ha?x.ha+' ':'')+x.o)}${x.min!=null?' · '+f1(x.min)+' min':''}${x.dnp?' · '+esc(x.dnp):''}"><div class="plot">${x.v==null?`<div class="bar dnp" aria-label="não jogou"></div><div class="val" style="bottom:40%">–</div>`:`<div class="bar ${cls}" style="height:${h}%"></div><div class="val" style="bottom:calc(${h}% + 2px)">${f1(x.v,0)}</div>`}</div><div class="opp">${esc(x.o)}</div><div class="min${atyp(x)?' atyp':''}">${x.min!=null?f1(x.min,0)+'′':'—'}</div></div>`}).join('');
  const refs=(season!=null?`<div class="ref" data-y="${season/mx}"></div>`:'')+(line!=null?`<div class="ref line" data-y="${line/mx}"></div>`:'');
  return `<div class="l10-wrap"><div class="l10" role="img" aria-label="${esc(ML[m])} nas últimas atuações: ${s.map(x=>x.v==null?'não jogou':f1(x.v,0)).join(', ')}">${bars}</div><div class="refs" aria-hidden="true">${refs}</div></div>
   <div class="legend">${season!=null?`<span><i></i>Média da temporada ${f1(season)}</span>`:''}${line!=null?`<span><i class="s"></i>Linha de referência ${f1(line)} (${pk.side==='Over'?'mais de':'menos de'})</span><span><i class="sq"></i>do lado da seleção</span><span><i class="sq2"></i>do outro lado</span>`:''}<span><i class="am"></i>minutos atípicos (&lt; 75% da mediana de minutos)</span><span>Ordem: mais antiga → mais recente</span></div>`;
}
/* posiciona as linhas de referência sobre a área das barras */
function placeRefs(root=document){$$('.l10-wrap',root).forEach(w=>{const plot=$('.plot',w);const refs=$('.refs',w);if(!plot||!refs)return;const wr=w.getBoundingClientRect(),pr=plot.getBoundingClientRect();refs.style.cssText=`position:absolute;left:0;right:0;top:${pr.top-wr.top}px;height:${pr.height}px;pointer-events:none`;$$('.ref',refs).forEach(r=>{r.style.top=(pr.height*(1-(+r.dataset.y)))+'px'})})}

function parseScore(x,key){const m=(x||'').match(new RegExp(key+' ([+\\-−]?\\d+,\\d+) \\(([^)]*\\))?\\)?'));return m?{v:pn(m[1]),d:(m[2]||'').replace(/\)$/,'')}:null}
function evidence(p,m){
  const E=evOf(p,m);if(E)return evFull(E.ev,p);
  const r=readFor(p,m);if(!r)return `<p class="mu sm">Sem leitura classificada para ${esc(ML[m].toLowerCase())}.</p>`;
  const x=r.x||'';const dir=r.dir;const ds=dir==='alta'?1:dir==='baixa'?-1:0;
  const fav=[],con=[],risk=[],conc=[];
  const ind=x.match(/individual ([+\-−]?\d+,\d+) \(([^;]*)\)/),adv=x.match(/adversário ([+\-−]?\d+,\d+) \(([^;]*)\)/),v71=x.match(/V7\.1 (coerente|neutra|incoerente) \(([^)]*)\)/),fc=x.match(/força combinada ([\d,]+)/);
  const put=(sc,txt)=>{if(!sc)return;const v=pn(sc);if(ds===0||v===0){conc.push(txt);return}(Math.sign(v)===ds?fav:con).push(txt)};
  if(ind)put(ind[1],`Tendência individual: ${esc(ind[2])} · pontuação ${esc(ind[1])}`);
  if(adv)put(adv[1],`Adversário: cede ${esc(adv[2])} · pontuação ${esc(adv[1])}`);
  if(v71){const t=`V7.1 ${esc(v71[1])}: ${esc(v71[2])}`;v71[1]==='coerente'?fav.push(t):v71[1]==='incoerente'?con.push(t):conc.push(t)}
  if(r.pick){const pk=r.pick;const n=pk.l10.filter(z=>z.v!=null).length;const h=pk.l10.filter(z=>z.hit).length;const t=`Últimas ${n}: ${h} de ${n} do lado da seleção (linha ${f1(pk.line)})`;h*2>n?fav.push(t):h*2<n?con.push(t):conc.push(t);
    (pk.signals||[]).forEach(([k,v])=>{if(/Risco contextual/.test(k)&&!/nenhum/.test(v))risk.push(esc(v));if(/Amostragem/.test(k))conc.push('Amostra: '+esc(v))})}
  (r.flags||[]).forEach(f=>risk.push(esc(f)));
  if(p.st)risk.push(`Boletim: ${esc(ST[p.st]||p.st)}`);
  const s=l10Series(p,m);const mins=s.map(z=>z.min).filter(v=>v!=null).sort((a,b)=>a-b);if(mins.length){const med=mins[Math.floor(mins.length/2)];const lo=s.filter(z=>z.min!=null&&z.min<med*.75).length;if(lo)risk.push(`${lo} das últimas ${s.length} atuações com minutos atípicos (&lt; 75% da mediana de ${f1(med,0)} min)`);const dn=s.filter(z=>z.dnp).length;if(dn)risk.push(`${dn} jogo(s) do time sem registro do jogador`)}
  const head=`${clsChip(r.cls)} ${dirChip(dir)}${r.sus?` <span class="chip">Sustentação: ${esc(r.sus)}</span>`:''}`;
  conc.unshift(`${esc(r.cls||'Sem classe')}${dir&&dir!=='estabilidade'?` · direção de ${esc(dir)}`:''}${r.sus?` · sustentação ${esc(r.sus)}`:''}${fc?` · força combinada ${esc(fc[1])} (forte ≥ 1,00; moderada ≥ 0,50)`:''}`);
  const col=(c,t,arr,none)=>`<div class="${c}"><h5>${t}</h5>${arr.length?`<ul>${arr.map(a=>`<li>${a}</li>`).join('')}</ul>`:`<div class="none">${none}</div>`}</div>`;
  return `<div class="read">${head}</div><div class="ev">${col('fav','Evidências favoráveis',fav,'Nenhuma no sentido da leitura.')}${col('con','Evidências contrárias',con,'Nenhuma registrada.')}${col('risk','Riscos contextuais',risk,'Nenhum identificado.')}${col('conc','Conclusão analítica',conc,'')}</div>`;
}
/* ---------- evidência estruturada do destaque (ops/evidence.py; uma fonte para cartão, tabela e análise) ---------- */
const AXL=[['convergence','Convergência estatística'],['structural','Mudança recente (sem sobreposição)'],['coherence','Coerência matemática'],['data','Qualidade e completude dos dados'],['risk','Risco contextual'],['uncertainty','Incerteza da projeção']];
const TIER={preditivo:'<span class="chip b" title="ganho preditivo demonstrado na validação cronológica">preditivo</span>',contextual:'<span class="chip" title="sem ganho preditivo sobre referências simples">contextual</span>','sem teste':'<span class="chip n">não testado</span>',referência:'<span class="chip n">referência</span>'};
function evOf(p,m){const pk=p.picks.find(x=>x.metric===m);return pk&&pk.ev?{pk,ev:pk.ev}:null}
function refsLine(ev){const r=ev.refs;return `V3 <b>${f1(r.v3)}</b> · média V7.1 <b>${f1(r.v71_mean)}</b> · mediana V7.1 <b>${f1(r.v71_med)}</b> · intervalo V7.1 10–90% <b>${f1(r.p10,0)}–${f1(r.p90,0)}</b>`}
function funcLayer(p){const bl=(p.ficha&&p.ficha.blocks)||[];for(let i=0;i<bl.length;i++){const b=bl[i];if(b.t==='p'&&/cede para essas funções/.test(b.h)){const u=bl[i+1];if(u&&u.t==='ul')return u.i.map(x=>x.replace(/<[^>]+>/g,'')).join(' · ')}}return ''}
function evDefense(ev,p){const d=ev.defense;if(!d)return '<p class="mu sm">Sem dados de defesa.</p>';const pr=p.proj[ev.metric]||{};const pos=defRank(pr['Adv. cede']?pr['Adv. cede'].t:'');const fl=funcLayer(p);
  const rows=d.layers.map(l=>[esc(l.lab),esc(l.val),esc(l.rank||''),esc(l.note||'')]);
  rows.splice(3,0,[ 'Concessão por posição',pos?`${pos.pct}% do esperado a ${esc(p.pos||'—')}`:'—',pos?esc(pos.txt):'—','real ÷ esperado na posição (critério da classificação)']);
  rows.splice(4,0,['Concessão por função',fl?esc(fl):'indisponível para este jogador','','funções = proxy estatístico; sinal fraco na validação']);
  return table({hd:[['Camada','Valor','Posição na liga','Leitura']],rows,num:[0,0,0,0]},{filter:false,sort:false})+`<p class="mu sm">${esc(d.family)}</p>`}
function evPot(ev){const P=ev.potential;return table({hd:[['Indicador','Esperado','Liga','Diferença','Faixa 80%','Previsibilidade']],rows:P.rows.map(r=>[esc(r.lab),esc(r.val),esc(r.league),esc(r.rel),esc(r.rng||'—'),TIER[r.tier]||esc(r.tier)]),num:[0,1,1,1,1,0]},{filter:false,sort:false})
  +`<p class="sm"><b>Participação dele:</b> ${esc(P.participation)}.</p>${P.chain!=null?`<p class="sm"><b>Referência da cadeia:</b> ${f1(P.chain)} ${esc(ML[ev.metric].toLowerCase())} = ${esc(P.chain_txt)}. <span class="mu">Contextual: não é projeção, não entra no V3/V7.1.</span></p>`:''}<p class="mu sm">${esc(P.note)}</p>`}
function evSustain(ev){const S=ev.sustain;const d=S.l5;
  let h=table({hd:[S.hdr],rows:S.rows.map(r=>r.map(esc)),num:[0,1,1,1,1]},{filter:false,sort:false});
  if(d&&d.parts)h+=`<p class="sm"><b>De onde vem a mudança (L5 × temporada):</b> ${d.parts.map(x=>`${esc(x.lab)} <b>${sg(x.part)}</b>`).join(' · ')} → fator principal: <b>${esc(d.kind)}</b>.</p>`;
  h+=`<p class="sm"><b>Mudança recente:</b> ${esc(S.structural.label)}. <span class="mu">${esc(S.structural.txt)}</span></p><p class="mu sm">L5 e L10 se sobrepõem; por isso a comparação que vale é o L5 contra os 10 jogos anteriores a ele. Nenhuma das duas comprova mudança de função.</p>`;return h}
function evSimilar(ev){const s=ev.similar;if(!s)return '<p class="mu sm">Sem dados.</p>';return `<p class="mu sm"><b>Critério:</b> ${esc(s.criterion)}</p>`+(s.rows.length?table({hd:[['Data','Adversário','Produção','Minutos','Adv. cedia /100 antes','Contexto']],rows:s.rows.map(r=>[esc(r.d),esc(r.o),f1(r.v,0),f1(r.min,0),f1(r.d100),esc(r.ctx)]),num:[0,0,1,1,1,0]},{filter:false,sort:false}):'')+`<p class="sm">${esc(s.summary)}</p>`}
function evAvail(ev){const a=ev.availability;return `<p class="sm">${esc(a.txt)}${a.bulletin&&a.bulletin.source?` <a href="${esc(a.bulletin.source)}" rel="noopener">PDF do boletim</a>`:''}</p>${a.teammates.length?`<p class="sm"><b>Companheiros no boletim:</b> ${a.teammates.map(esc).join(' · ')}</p>`:''}${a.alerts.length?`<ul class="cl sm">${a.alerts.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'<p class="mu sm">Sem retornos ou mudanças de rotação identificados na equipe.</p>'}`}
function evFull(ev,p){
  const col=(c,t,arr,none)=>`<div class="${c}"><h5>${t}</h5>${arr.length?`<ul>${arr.map(a=>`<li>${a}</li>`).join('')}</ul>`:`<div class="none">${none}</div>`}</div>`;
  const ax=`<dl class="axes">${AXL.map(([k,l])=>{const a=ev.axes[k]||{};return `<div><dt>${l}</dt><dd><b>${esc(a.label||'—')}</b><span>${esc(a.txt||'')}</span></dd></div>`}).join('')}</dl>`;
  return `<div class="read">${clsChip(ev.klass)} ${dirChip(ev.side==='Over'?'alta':'baixa')} <span class="mu sm">${refsLine(ev)} · prob. experimental <b>${Math.round(ev.refs.prob*100)}%</b> (${esc(ev.refs.method_lbl)})</span></div>
   <p class="mu sm">${esc(ev.refs.note)}</p>
   <div class="ev ev6">${col('fav','Evidências favoráveis',ev.fav.map(x=>esc(x.t)),'Nenhuma no sentido da leitura.')}${col('con','Evidências contrárias',ev.con.map(x=>esc(x.t)),'Nenhum sinal contra a leitura nos dados usados (não é garantia).')}${col('risk','Riscos contextuais',ev.risks.map(esc),'Nenhum identificado (não é o mesmo que ausência de evidência contrária).')}
   ${col('unav','Informações indisponíveis',ev.unavailable.map(esc),'')}${col('cond','Condições para a expectativa se sustentar',ev.conditions.map(esc),'')}${col('conc','Conclusão objetiva',[esc(ev.conclusion)],'')}</div>
   ${ev.neutral.length?`<div class="note i" style="margin-top:8px"><b>Contexto (não confirma nem contraria):</b><ul class="cl sm">${ev.neutral.map(x=>`<li>${esc(x.t)}</li>`).join('')}</ul></div>`:''}
   <h4 style="margin-top:14px">Eixos de leitura (separados; não formam nota nem contagem)</h4>${ax}
   ${lazy('Potencial do confronto ligado a '+esc(ML[ev.metric].toLowerCase()),()=>evPot(ev),true)}
   ${lazy('Sustentação da tendência · temporada, L10 e L5',()=>evSustain(ev),true)}
   ${lazy('Defesa adversária em camadas',()=>evDefense(ev,p),false)}
   ${lazy('Adversários semelhantes nesta métrica (descritivo)',()=>evSimilar(ev),false)}
   ${lazy('Disponibilidade e rotação',()=>evAvail(ev),false)}
   ${ev.synthesis?`<h4 style="margin-top:14px">Síntese do destaque</h4><dl class="syn">${ev.synthesis.map(([k,v])=>`<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>`:''}`;
}
/* ordenação alternativa dos destaques (não é ranking de probabilidade) */
const HSORT={cls:['Classificação (padrão)',(a,b)=>clsOrd(a)-clsOrd(b)||(b.pk.prob-a.pk.prob)],conv:['Intensidade da convergência',(a,b)=>(Math.abs((b.pk.ev||{}).score||0)-Math.abs((a.pk.ev||{}).score||0))],tip:['Horário',(a,b)=>GAMES.indexOf(a.g)-GAMES.indexOf(b.g)||clsOrd(a)-clsOrd(b)],metric:['Métrica',(a,b)=>M4.indexOf(a.pk.metric)-M4.indexOf(b.pk.metric)||clsOrd(a)-clsOrd(b)],risk:['Risco contextual (menos riscos primeiro)',(a,b)=>nRisk(a)-nRisk(b)||clsOrd(a)-clsOrd(b)]};
function clsOrd(x){const c=pkCls(x.pk);return /forte|principal/.test(c)?0:/moderada|secundário/.test(c)?1:2}
function nRisk(x){return x.pk.ev?x.pk.ev.n_risks:risksFor(PL[x.pk.name],x.pk.metric,x.pk).length}
function statGrid(p,m){
  const pr=p.proj[m]||{};const mm=(p.m||{})[m]||{};const mins=p.proj.mins||{};
  const g=(k)=>pr[k]?pr[k].t:'—';const E=evOf(p,m);const R=E?E.ev.refs:null;
  const cells=[['Temporada',g('Temp.')],['L5',g('L5')],['L10',g('L10')],['V3',R?f1(R.v3):g('V3'),1],['V7.1 média',R?f1(R.v71_mean):g('V7.1 média'),1],['V7.1 mediana',R?f1(R.v71_med):g('V7.1 mediana'),1],['Intervalo V7.1 10–90%',R?`${f1(R.p10,0)}–${f1(R.p90,0)}`:pr['10–90%']?pr['10–90%'].t:(mm.p10!=null?`${mm.p10}–${mm.p90}`:'—')],['Min. esperados (V3)',R?f1(R.min_v3):mins['V3']?mins['V3'].t:(p.mn!=null?f1(p.mn):'—')]];
  return `<dl class="stat-grid">${cells.map(c=>`<div class="${c[2]?'md':''}"><dt>${c[0]}</dt><dd>${esc(c[1])}</dd></div>`).join('')}</dl>`;
}
function modelBox(p,m){
  const pk=p.picks.find(x=>x.metric===m);const mm=(p.m||{})[m];
  let h=`<div class="box"><h5>Referência do modelo · V7.1 (método congelado${mm&&mm.method?': '+(mm.method==='empirica_por_faixa'?'distribuição empírica por faixa':'binomial negativa'):''})</h5>`;
  if(pk){h+=`<div class="big">${esc(pk.line_txt)}</div><div>Probabilidade experimental <b>${pk.prob}%</b> · odd teórica de equilíbrio <b class="num">${esc(pk.odd)}</b></div>${pk.other?`<div class="mu sm">Outras linhas: ${esc(pk.other)}</div>`:''}`}
  if(mm&&mm.lad&&mm.lad.length){h+=lazy(`Linhas do modelo (${mm.lad.length})`,()=>table({hd:[['Linha','Mais de','Odd teórica','Menos de','Odd teórica']],rows:mm.lad.map(([l,po])=>[f1(l),Math.round(po*100)+'%',po>0?f1(Math.ceil(100/po)/100,2):'—',Math.round((1-po)*100)+'%',po<1?f1(Math.ceil(100/(1-po))/100,2):'—']),num:[1,1,1,1,1]},{filter:false}),!pk)}
  else if(!pk)h+=`<p class="mu sm">Sem linhas do modelo para esta métrica.</p>`;
  h+=`<p class="mu sm" style="margin-top:6px">Odd teórica = 1 ÷ probabilidade experimental. Informação estatística do modelo, não do mercado.</p></div>`;
  const g=G[p.gid];
  h+=`<div class="box mk"><h5>Mercado (casas) · separado do modelo</h5><div>${pk&&pk.book?esc(pk.book.replace(/^casa: /,'Casa: ')):'Sem cotação coletada para este jogador.'}</div>${g?`<div class="mu sm" style="margin-top:6px">${esc(g.head.godds)}</div>`:''}</div>`;
  return `<div class="boxes">${h}</div>`;
}

/* ---------- visão geral ---------- */
function vOverview(){
  setNav('visao');
  const nOut=(META.out_bulletin||'—');
  const q=PLIST.filter(p=>p.st==='questionável').length,pv=PLIST.filter(p=>p.st==='provável').length,fo=PLIST.filter(p=>p.st==='fora').length;
  const picks=GAMES.flatMap(g=>g.picks.map(pk=>({pk,g})));
  const reads=GAMES.reduce((a,g)=>a+Object.values(g.classes).reduce((x,y)=>x+y.length,0),0);
  const withF=PLIST.filter(p=>p.ficha).length;
  let h=`<header style="display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;align-items:flex-end"><div><h1>Rodada de ${esc(META.date_br)}</h1><p class="lead">${esc(META.kind)} gerada às ${esc(META.generated_time)} (Brasília). ${esc(META.band_short)}</p></div></header>
  <section class="kpis" aria-label="Indicadores da rodada">
   <div class="kpi"><div class="v">${GAMES.length}</div><div class="l">Partidas</div><div class="d">${esc(GAMES[0].tip)} a ${esc(GAMES[GAMES.length-1].tip)}</div></div>
   <div class="kpi"><div class="v">${PLIST.length}</div><div class="l">Jogadores analisados</div><div class="d">${reads} leituras jogador × métrica</div></div>
   <div class="kpi"><div class="v">${picks.length}</div><div class="l">Destaques</div><div class="d">em ${GAMES.filter(g=>g.picks.length).length} confrontos</div></div>
   <div class="kpi bad"><div class="v">${esc(nOut)}</div><div class="l">Fora no boletim</div><div class="d">${fo} entre os analisados</div></div>
   <div class="kpi warn"><div class="v">${q+pv}</div><div class="l">Em dúvida</div><div class="d">${q} questionáveis · ${pv} provável</div></div>
   <div class="kpi"><div class="v">${esc(GAMES[0].tip)}</div><div class="l">Primeiro jogo</div><div class="d">${esc(GAMES[0].label)}</div></div>
   <div class="kpi"><div class="v">${GAMES.filter(g=>g.potential&&Object.keys(g.sections).length).length}/${GAMES.length}</div><div class="l">Cobertura</div><div class="d">análise A–I e potencial · ${withF} fichas L10</div></div>
  </section>
  ${highlights(picks)}${(R.pre||[]).length?`<section class="sec"><header><h2>Atualização desta edição</h2><span class="mu sm">mudanças desde a análise anterior</span></header><div class="panel">${rb(R.pre)}</div></section>`:''}
  <section class="sec"><header><h2>Tabela consolidada dos destaques</h2><span class="mu sm">${picks.length} seleções · compare, filtre e ordene · toque na linha para a análise completa</span></header>
   <div class="tbar"><input type="search" id="dq" placeholder="Filtrar por jogador, equipe ou confronto…" aria-label="Filtrar destaques"><select id="dc" aria-label="Classificação"><option value="">Todas as classificações</option>${[...new Set(picks.map(({pk})=>pkCls(pk)))].map(c=>`<option>${esc(c)}</option>`).join('')}</select><select id="dm" aria-label="Métrica"><option value="">Todas as métricas</option>${[...new Set(picks.map(({pk})=>pk.metric))].map(m=>`<option value="${m}">${ML[m]}</option>`).join('')}</select><select id="dd" aria-label="Direção"><option value="">Todas as direções</option><option value="alta">Alta</option><option value="baixa">Baixa</option></select></div>
   <div class="tbl fc"><table id="tdest"><thead><tr><th class="so" tabindex="0" aria-sort="none">Jogador</th><th>Confronto</th><th class="nr so" tabindex="0" aria-sort="none">Horário</th><th>Leitura</th><th class="hide-m so" tabindex="0" aria-sort="none">Classe</th><th class="nr so" tabindex="0" aria-sort="none">Prob. exp.</th><th class="nr hide-m so" tabindex="0" aria-sort="none">Odd teórica</th><th class="nr hide-m so" tabindex="0" aria-sort="none">Temp.</th><th class="nr hide-m so" tabindex="0" aria-sort="none">L5</th><th class="nr hide-m so" tabindex="0" aria-sort="none">V3</th><th class="nr hide-m so" tabindex="0" aria-sort="none">V7.1 média</th><th class="nr hide-m so" tabindex="0" aria-sort="none">L10 no lado</th><th class="hide-m">Boletim</th></tr></thead><tbody>
   ${picks.map(({pk,g})=>{const p=PL[pk.name]||{};const pr=(p.proj||{})[pk.metric]||{};const n=pk.l10.filter(z=>z.v!=null).length,hh=pk.l10.filter(z=>z.hit).length;const c=(pk.chips.find(x=>/^Converg|^Destaque (principal|secundário)|^Sinal/.test(x))||'');return `<tr class="click" data-go="#jogador-${slug(pk.name)}" tabindex="0" data-c="${esc(c)}" data-m="${pk.metric}" data-d="${pk.side==='Over'?'alta':'baixa'}"><td><b class="pn">${esc(pk.name)}</b> ${tm(pk.team)}<div class="mu sm">${esc(pk.pos)} · vs ${esc(pk.opp)}</div></td><td class="nw">${esc(g.label)}</td><td class="nr">${esc(g.tip)}</td><td>${dirChip(pk.side==='Over'?'alta':'baixa')} <span style="white-space:nowrap">${esc(pk.line_txt)}</span></td><td class="hide-m">${clsChip(c)}</td><td class="nr">${pk.prob}%</td><td class="nr hide-m">${esc(pk.odd)}</td><td class="nr hide-m">${pr['Temp.']?esc(pr['Temp.'].t):'—'}</td><td class="nr hide-m">${pr['L5']?esc(pr['L5'].t):'—'}</td><td class="nr hide-m">${f1(pk.proj_v3)}</td><td class="nr hide-m">${pr['V7.1 média']?esc(pr['V7.1 média'].t):'—'}</td><td class="nr hide-m">${hh}/${n}</td><td class="hide-m">${p.st?esc(ST[p.st]):'—'}</td></tr>`}).join('')}
   </tbody></table></div><p class="mu sm">Leitura = direção estatística da seleção (mais de / menos de). Verde e vermelho ficam reservados ao resultado; a direção não carrega juízo.</p></section>
  <section class="sec"><header><h2>Calendário da rodada</h2><span class="mu sm">horário de Brasília · campanha, posição e últimos 5</span></header><div class="cal">${GAMES.map(gcard).join('')}</div></section>
  <section class="sec grid g12">
   <div class="panel c7"><header><h3>Potencial dos confrontos</h3><span class="mu sm">posses por equipe e total esperado de pontos (faixa 80%)</span></header>${potOverview()}</div>
   <div class="panel c5"><header><h3>Desfalques por confronto</h3><span class="mu sm">boletim de ${esc(META.bulletin)}</span></header>${GAMES.map(g=>`<div style="padding:8px 0;border-bottom:1px solid var(--ln)"><a href="#jogo-${g.id}"><b>${esc(g.label)}</b></a> <span class="mu sm">${esc(g.tip)}</span>${Object.entries(g.head.absences).map(([t,x])=>`<div class="sm" style="margin-top:3px">${tm(t)} ${/nenhum/.test(x)?`<span class="mu">${esc(x)}</span>`:esc(x)}</div>`).join('')}</div>`).join('')}</div>
  </section>`;
  return h;
}

/* ranking defensivo: fonte usa 1º = mais cede; padroniza em "Xº que mais cede" (1º–15º) ou "Yº que menos cede" (16º–30º) */
function defRank(t){const m=String(t||'').match(/(\d+)%\s*\((\d+)º\)/);if(!m)return null;const pct=+m[1],r=+m[2];
  return {pct,r,txt:r<=15?`${r}º que mais cede`:`${31-r}º que menos cede`,side:pct>=100?'acima do esperado':'abaixo do esperado'}}
function defLine(t,opp,pos){const d=defRank(t);if(!d)return '<span class="mu">sem ranking defensivo</span>';
  return `${esc(opp)} cede <b>${d.pct}%</b> do esperado${pos?` a ${esc(pos)}`:''} · <span class="nw"><b>${d.txt}</b> <span class="mu">(de 30)</span></span>`}
function boldNums(s){let depth=0;return String(s||'').split(/(<[^>]+>)/).map(x=>{if(x[0]==='<'){if(/^<b[\s>]/.test(x))depth++;else if(/^<\/b>/.test(x))depth--;return x}
  return depth>0?x:x.replace(/(\d+(?:[.,]\d+)?(?:\s?%|º)?)/g,'<b>$1</b>')}).join('')}
function pkCls(pk){return pk.chips.find(x=>/^Converg|^Destaque (principal|secundário)|^Sinal/.test(x))||''}
function risksFor(p,m,pk){const out=[];
  (pk.signals||[]).forEach(([k,v])=>{if(/Risco contextual/.test(k)&&!/nenhum/.test(v))out.push(esc(v))});
  const r=p.reads.find(x=>x.metric===m);(r?r.flags:[]).forEach(f=>out.push(esc(f)));
  const s=l10Series(p,m);const mins=s.map(z=>z.min).filter(v=>v!=null).sort((a,b)=>a-b);
  if(mins.length){const med=mins[Math.floor(mins.length/2)];const lo=s.filter(z=>z.min!=null&&z.min<med*.75).length;if(lo)out.push(`${lo} de ${s.length} atuações com minutos atípicos`);const dn=s.filter(z=>z.dnp).length;if(dn)out.push(`${dn} jogo(s) do time sem o jogador`)}
  const v=(pk.porque.match(/V7\.1 (incoerente)/)||[])[1];if(v)out.push('V7.1 incoerente com a direção');
  return out}
function l10Mini(p,pk){const s=pk.l10;if(!s.length)return '';const vals=s.map(x=>x.v).filter(v=>v!=null);const mx=Math.max(1,...vals,pk.line)*1.05;
  const n=s.filter(x=>x.v!=null).length,h=s.filter(x=>x.hit).length;const cols=`style="grid-template-columns:repeat(${s.length},minmax(0,1fr))"`;
  return `<div class="mini" role="img" aria-label="Últimas ${n} atuações (adversário, valor, minutos): ${s.map(x=>`${x.o} ${x.v==null?'não jogou':f1(x.v,0)}${x.min!=null?' em '+f1(x.min,0)+' min':''}`).join('; ')}. ${h} de ${n} do lado da seleção">
   <div class="mbars" ${cols}>${s.map(x=>`<span class="${x.v==null?'dnp':x.hit?'hit':'miss'}" style="height:${x.v==null?100:Math.max(4,x.v/mx*100)}%" title="${esc(x.o)} · ${x.v==null?'—':f1(x.v,0)}${x.min!=null?' · '+f1(x.min,0)+' min':''}"><i>${x.v==null?'–':f1(x.v,0)}</i></span>`).join('')}<b class="mline" style="bottom:${pk.line/mx*100}%"></b></div>
   <div class="maxis" ${cols} aria-hidden="true">${s.map(x=>`<span class="mo">${esc(x.o||'')}</span>`).join('')}</div>
   <div class="maxis mm" ${cols} aria-hidden="true">${s.map(x=>`<span class="${x.low?'lo':''}">${x.min!=null?f1(x.min,0):'–'}</span>`).join('')}</div>
   <div class="mcap"><span>Últimas ${n} · mais antiga → recente · abaixo: adversário e minutos</span><span><b>${h}/${n}</b> do lado da seleção · linha ${f1(pk.line)}</span></div></div>`}
function hcard(pk,g){
  const p=PL[pk.name];const pr=p.proj[pk.metric]||{};const cls=pkCls(pk);const strong=/forte|principal/.test(cls);const mm=(p.m||{})[pk.metric]||{};
  const E=pk.ev,R=E?E.refs:null;const RK={'V3':'v3','V7.1 média':'v71_mean','V7.1 mediana':'v71_med'};
  const val=k=>R&&RK[k]?f1(R[RK[k]]):pr[k]?esc(pr[k].t):'—';
  const rng=R?`${f1(R.p10,0)}–${f1(R.p90,0)}`:pr['10–90%']?esc(pr['10–90%'].t):(mm.p10!=null?`${mm.p10}–${mm.p90}`:'—');
  const advT=pr['Adv. cede']?pr['Adv. cede'].t:'';
  const why=(pk.why||[]).find(x=>/cede|defesa|mais cede|menos cede/.test(x))||pk.why[1]||'';
  const main=pk.why[0]||'';
  const risks=E?E.risks.map(esc):risksFor(p,pk.metric,pk);
  const dir=pk.side==='Over'?'alta':'baixa';
  return `<a class="hc ${strong?'prem':'comp'}" href="#jogador-${p.slug}" aria-label="${esc(pk.name)}: ${esc(pk.line_txt)}, ${esc(cls)}. Abrir análise completa">
   <div class="hc-h"><div class="hc-who"><div class="hc-n">${esc(pk.name)}</div><div class="hc-s">${esc(pk.team)} vs ${esc(pk.opp)} · ${esc(g.tip)} · ${esc(pk.pos||p.pos)}</div></div><div class="hc-cls">${esc(cls)}</div></div>
   <div class="hc-b">
    <div class="hc-l"><span class="hc-m">${esc(ML[pk.metric])}</span><span class="hc-line">${pk.side==='Over'?'Mais de':'Menos de'} ${f1(pk.line)}</span>${dirChip(dir)}</div>
    <dl class="hc-k"><div><dt>Temporada</dt><dd>${val('Temp.')}</dd></div><div><dt>L5</dt><dd>${val('L5')}</dd></div><div class="md"><dt>V3</dt><dd>${val('V3')}</dd></div><div class="md"><dt>V7.1 média</dt><dd>${val('V7.1 média')}</dd></div><div class="md"><dt>V7.1 mediana</dt><dd>${val('V7.1 mediana')}</dd></div><div class="md rg"><dt>V7.1 10–90%</dt><dd>${rng}</dd></div></dl>
    <div class="hc-row"><span class="hc-def"><span class="lb">Defesa adversária</span> ${defLine(advT,pk.opp,pk.pos||p.pos)}</span><span>Prob. experimental <b>${pk.prob}%</b> · odd teórica <b>${esc(pk.odd)}</b></span></div>
    ${l10Mini(p,pk)}
    <div class="hc-t"><h5>Principal justificativa</h5><p>${boldNums(main)}</p>${why&&why!==main?`<p class="mu">${boldNums(why)}</p>`:''}${E?hcEv(E):''}</div>
    <div class="hc-f"><div class="hc-fr"><span class="lb">Disponibilidade</span>${stChip(p.st)}${E&&E.availability.bulletin.time?`<span class="mu sm">boletim ${esc(E.availability.bulletin.time)}</span>`:''}</div><div class="hc-fr"><span class="lb">Riscos contextuais</span><span class="hc-r">${risks.length?risks.slice(0,3).map(r=>`<span class="chip a">${r}</span>`).join(' ')+(risks.length>3?` <span class="mu sm">+${risks.length-3} na análise completa</span>`:''):'<span class="mu sm">Nenhum registrado</span>'}</span></div></div>
   </div></a>`}
function hcEv(ev){const P=ev.potential,S=ev.sustain;const pr=P.rows.find(r=>r.tier==='preditivo'&&r.k!=='poss')||P.rows[0];const d=S.l5;
  return `<p class="hc-ev"><span class="lb">Potencial ligado</span> ${esc(pr.lab)} <b>${esc(pr.val)}</b> (${esc(pr.rel)} vs liga) <span class="mu">· contexto, não confirma a projeção</span></p>
   <p class="hc-ev"><span class="lb">Mudança recente</span> ${d&&d.parts?`L5 <b>${f1(d.recent)}</b> × temp. <b>${f1(d.base)}</b>${S.prior&&S.prior.base!=null?` × 10 antes do L5 <b>${f1(S.prior.base)}</b>`:''}: ${esc(d.kind)}`:'—'}</p>
   <p class="hc-ev"><span class="lb">Coerência</span> ${esc(ev.axes.coherence.txt)}</p>`}
function hrow(pk,g){const p=PL[pk.name];const pr=p.proj[pk.metric]||{};const mm=(p.m||{})[pk.metric]||{};const cls=pkCls(pk);const strong=/forte|principal/.test(cls);
  const rng=pr['10–90%']?esc(pr['10–90%'].t):(mm.p10!=null?`${mm.p10}–${mm.p90}`:'—');const n=pk.l10.filter(z=>z.v!=null).length,hh=pk.l10.filter(z=>z.hit).length;
  const d=defRank(pr['Adv. cede']?pr['Adv. cede'].t:'');const risks=risksFor(p,pk.metric,pk);
  return `<a class="hr ${strong?'prem':''}" href="#jogador-${p.slug}"><span class="hr-n"><b>${esc(pk.name)}</b> <span class="mu">${esc(pk.team)} vs ${esc(pk.opp)} · ${esc(g.tip)}</span></span><span class="hr-l"><b>${pk.side==='Over'?'Mais de':'Menos de'} ${f1(pk.line)}</b> <span class="mu">${esc(ML[pk.metric])}</span></span><span class="hr-c">${esc(cls.replace('Convergência ','Conv. '))}</span><span class="hr-k"><span>V7.1 <b>${pr['V7.1 média']?esc(pr['V7.1 média'].t):'—'}</b> · ${rng}</span><span>L10 <b>${hh}/${n}</b></span><span><b>${pk.prob}%</b></span>${d?`<span class="hide-m">defesa ${esc(pk.opp)}: ${esc(d.txt)}</span>`:''}</span><span class="hr-f">${stChip(p.st)}${risks.length?`<span class="chip a">${risks.length} risco(s)</span>`:''}</span></a>`}
function highlights(picks){
  if(!picks.length)return `<section class="sec hl-sec"><header><h2>Principais destaques da rodada</h2></header><p class="mu">Nenhuma seleção nesta edição.</p></section>`;
  let so='cls';try{so=localStorage.getItem('bdh-hlsort')||'cls'}catch(e){}if(!HSORT[so])so='cls';
  const ps=picks.slice().sort(HSORT[so][1]);
  const strong=ps.filter(x=>/forte|principal/.test(pkCls(x.pk))),rest=ps.filter(x=>!/forte|principal/.test(pkCls(x.pk)));
  return `<section class="sec hl-sec" aria-labelledby="hl-t"><header><h2 id="hl-t">Principais destaques da rodada</h2><span class="mu sm">${strong.length} destaque(s) principal(is) · ${rest.length} secundário(s) · toque para a análise completa</span><select id="hlsort" aria-label="Ordenar destaques">${Object.entries(HSORT).map(([k,v])=>`<option value="${k}"${k===so?' selected':''}>Ordenar: ${v[0]}</option>`).join('')}</select><div class="seg hl-view" role="group" aria-label="Visualização dos destaques"><button type="button" data-v="cards" aria-pressed="true">Cartões</button><button type="button" data-v="list" aria-pressed="false">Compacta</button></div></header>
   <p class="mu sm hl-note">O destaque visual segue a classificação da convergência (critério existente); não é certeza de resultado. A probabilidade de cada cartão é a experimental da distribuição V7.1. Nenhuma ordenação é ranking de probabilidade de acerto.</p>
   <div class="hgrid">${ps.map(({pk,g})=>hcard(pk,g)).join('')}</div><div class="hlist" hidden>${ps.map(({pk,g})=>hrow(pk,g)).join('')}</div></section>`}
function hlView(v){const s=$('.hl-sec');if(!s)return;const g=$('.hgrid',s),l=$('.hlist',s);if(!g||!l)return;g.hidden=v==='list';l.hidden=v!=='list';$$('.hl-view button',s).forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v))}
function wireOverview(){const hs_=$('#hlsort');if(hs_)hs_.onchange=()=>{try{localStorage.setItem('bdh-hlsort',hs_.value)}catch(e){}const sec=$('.hl-sec');const picks=GAMES.flatMap(g=>g.picks.map(pk=>({pk,g})));const t=document.createElement('div');t.innerHTML=highlights(picks);sec.replaceWith(t.firstElementChild);wireOverview()};let v='cards';try{v=localStorage.getItem('bdh-hlview')||'cards'}catch(e){}hlView(v);
  $$('.hl-view button').forEach(b=>b.onclick=()=>{hlView(b.dataset.v);try{localStorage.setItem('bdh-hlview',b.dataset.v)}catch(e){}});
  const t=$('#tdest');if(!t)return;const f=()=>{const q=norm($('#dq').value),c=$('#dc').value,m=$('#dm').value,d=$('#dd').value;[...t.tBodies[0].rows].forEach(r=>{r.hidden=(q&&!norm(r.textContent).includes(q))||(c&&r.dataset.c!==c)||(m&&r.dataset.m!==m)||(d&&r.dataset.d!==d)})};['#dq','#dc','#dm','#dd'].forEach(s=>$(s).addEventListener('input',f))}
function gameStrip(g){if(!g.picks.length)return '';return `<div class="gstrip" aria-label="Destaques deste confronto"><span class="gs-t">Destaques deste confronto</span>${g.picks.map(pk=>{const c=pkCls(pk);return `<a class="gs ${/forte|principal/.test(c)?'prem':''}" href="#jogador-${slug(pk.name)}"><b>${esc(pk.name)}</b><span>${esc(pk.line_txt)}</span><span class="mu">${esc(c)} · ${pk.prob}%</span></a>`}).join('')}<button type="button" class="btn" data-sec="s-f">Ver cartões ${ic('chev')}</button></div>`}
function potOverview(){
  const rows=GAMES.filter(g=>g.potential).map(g=>{const r=g.potential.rows;const pos=r.find(x=>/Posses/.test(x.ind)),pts=r.find(x=>/Pontos/.test(x.ind)),p3=r.find(x=>/Tentativas de 3/.test(x.ind));return [`<a href="#jogo-${g.id}">${esc(g.label)}</a>`,pos?`${esc(pos.tot)} <span class="pc pc-${esc(pos.ck)}">${esc(pos.cls)}</span>`:'—',pts?`${esc(pts.tot)} <span class="mu">${esc(pts.rng)}</span>`:'—',p3?`${esc(p3.tot)} <span class="pc pc-${esc(p3.ck)}">${esc(p3.cls)}</span>`:'—']});
  return table({hd:[['Confronto','Posses/equipe','Pontos (total)','3PA (total)']],rows,num:[0,1,1,1]},{filter:false});
}

/* ---------- confronto ---------- */
const SECS=[['a','Visão geral'],['b','Campanha e indicadores'],['c','Disponibilidade'],['d','Potencial estatístico'],['e','Produção × concessão'],['f','Destaques'],['g','Todos os jogadores'],['h','Histórico comparável'],['i','Metodologia e rastreabilidade']];
function secH(k,t,sub=''){return `<header><span class="lt">${k.toUpperCase()}</span><h2>${esc(t)}</h2>${sub?`<span class="mu sm">${sub}</span>`:''}</header>`}
function findSec(g,letter){const k=Object.keys(g.sections).find(x=>x[0]===letter);return k?g.sections[k]:[]}
function vGame(id){
  const g=G[id];if(!g)return vOverview();setNav('jogo-'+id);
  const a=teamOf(g,g.away),hm=teamOf(g,g.home);
  const secA=findSec(g,'A'),tA=secA.find(b=>b.t==='tb');
  const teamRow=ab=>tA?tA.rows.find(r=>cellH(r[0]).includes('>'+ab+'<')):null;
  const rest=ab=>{const r=teamRow(ab);return r?cellH(r[7]||''):''};
  let h=`<div class="crumb"><a href="#visao">Visão geral</a>›<span>Confrontos</span>›<b>${esc(g.label)}</b></div>
  <label class="gpick"><span class="mu sm">Confronto</span><br><select id="gsel" aria-label="Escolher confronto">${GAMES.map(x=>`<option value="${x.id}"${x.id===id?' selected':''}>${esc(x.tip)} · ${esc(x.label)}</option>`).join('')}</select></label>
  <section class="panel sec" id="s-a" style="margin-top:4px"><div class="match">
   <div class="team"><span class="bd" style="background:${esc(a.color)}"></span><div><div class="nm">${esc(g.away)}</div><div class="sub">visitante · ${esc(a.record)} · ${esc(a.rank)}</div></div></div>
   <div class="vs"><div class="t">${esc(g.tip)}</div><div class="s">${esc(META.date_br)} · Brasília · em ${esc(g.home)}</div></div>
   <div class="team h"><span class="bd" style="background:${esc(hm.color)}"></span><div><div class="nm">${esc(g.home)}</div><div class="sub">mandante · ${esc(hm.record)} · ${esc(hm.rank)}</div></div></div></div>
   <dl class="facts">${[a,hm].map(t=>`<div><dt>${esc(t.ab)} · últimos 5 (mais recente à direita)</dt><dd>${f5(t.last5||'')} <span class="mu sm">${esc(t.streak)}</span></dd></div>`).join('')}
   ${[g.away,g.home].map(ab=>`<div><dt>${esc(ab)} · descanso</dt><dd>${esc(rest(ab).replace(/dia\(s\)/,'dia(s)'))||'—'}</dd></div>`).join('')}
   <div><dt>Destaques</dt><dd>${g.picks.length||'nenhum'}</dd></div></dl>${gameStrip(g)}</section>
  <nav class="subnav" aria-label="Seções do confronto">${SECS.map(([k,t])=>`<button type="button" data-sec="s-${k}">${t}</button>`).join('')}<a href="#visao" style="margin-left:auto">↩ Resumo da rodada</a></nav>`;
  // B
  h+=`<section class="sec" id="s-b">${secH('b','Campanha e indicadores','temporada, mando, ritmo e eficiência')}<div class="grid g12"><div class="c8">${tA?table(tA,{filter:false,sort:false}):''}${rb(secA.filter(b=>b!==tA))}</div>
   <div class="panel c4"><h3>Contexto do jogo</h3><ul class="cl">${g.head.ctx.map(x=>`<li>${x}</li>`).join('')}</ul><h4>Confrontos diretos recentes</h4><ul class="cl sm">${g.head.h2h.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div></div></section>`;
  // C
  h+=`<section class="sec" id="s-c">${secH('c','Disponibilidade','desfalques e impacto na rotação')}<div class="grid g12">${Object.entries(g.head.absences).map(([t,x])=>`<div class="panel c6"><h3>${tm(t)} ${/nenhum/.test(x)?'Sem desfalque relevante':'Desfalques'}</h3><p>${esc(x)}</p></div>`).join('')}</div>${rb(findSec(g,'B'))}</section>`;
  // D
  h+=`<section class="sec" id="s-d">${secH('d','Potencial estatístico do confronto',esc(g.potential?g.potential.summary:''))}${g.potential?potBlock(g):'<p class="mu">Sem potencial nesta edição.</p>'}</section>`;
  // E
  const secC=findSec(g,'C');const tC=secC.find(b=>b.t==='tb');
  h+=`<section class="sec" id="s-e">${secH('e','Produção × concessão coletiva','temporada, L5, L10 e por 100 posses; ranking entre 30 equipes')}${tC?mxBlock(tC,g):''}${rb(secC.filter(b=>b!==tC))}${lazy('Características do confronto (ritmo, fragilidades, resistência, desfalques, placar)',()=>rb(findSec(g,'D')))}</section>`;
  // F
  h+=`<section class="sec" id="s-f">${secH('f','Jogadores em destaque',g.picks.length?g.picks.length+' seleção(ões)':'nenhuma seleção neste confronto')}${g.picks.map(pk=>pickCard(pk)).join('')||'<p class="mu">Nenhum jogador atingiu os critérios de seleção neste confronto.</p>'}${readsTable(g)}</section>`;
  // G
  h+=`<section class="sec" id="s-g">${secH('g','Todos os jogadores e suas métricas','V3, V7.1 (média, mediana, intervalo) e forma recente · toque no nome para a análise')}<div class="tbar"><div class="seg" role="group" aria-label="Métrica" id="gm">${Object.keys(g.proj).map((m,i)=>`<button type="button" data-m="${m}" aria-pressed="${i===0}">${ML[m]||m}</button>`).join('')}</div></div><div id="gtab">${projTable(g,Object.keys(g.proj)[0])}</div></section>`;
  // H
  h+=`<section class="sec" id="s-h">${secH('h','Histórico comparável','mesmo adversário e adversários semelhantes · amostra sempre visível')}${histTable(g)}${rb(findSec(g,'F'))}</section>`;
  // I
  h+=`<section class="sec" id="s-i">${secH('i','Metodologia e rastreabilidade')}<div class="grid g12"><div class="panel c7"><h3>Síntese contextual</h3>${rb(findSec(g,'H'))}</div><div class="panel c5"><h3>Rastreabilidade</h3>${rb(findSec(g,'I'))}</div></div>${lazy('Divergências materiais entre modelos e forma recente',()=>rb(findSec(g,'G')))}</section>`;
  return h;
}
function potBlock(g){
  const P=g.potential;
  const rows=P.rows.map(r=>{const tot=pn(r.tot),lg=pn(r.lg);const rg=(r.rng.match(/[\d,.]+/g)||[]).map(pn);const lo=rg[0],hi=rg[1];
    let bar='';if(tot!=null&&lo!=null&&hi!=null){const mn=Math.min(lo,lg??lo),mx=Math.max(hi,lg??hi);const pad=(mx-mn)*.08||1;const L=mn-pad,W=(mx+pad)-L;const X=v=>((v-L)/W*100).toFixed(1);
      bar=`<div class="rng" title="faixa 80%: ${esc(r.rng)} · liga ${esc(r.lg)}"><span class="tr" style="left:${X(lo)}%;width:${(X(hi)-X(lo)).toFixed(1)}%"></span>${lg!=null?`<span class="lg" style="left:${X(lg)}%"></span>`:''}<span class="pt" style="left:${X(tot)}%"></span></div>`}
    return `<div class="pot-row"><div><b>${esc(r.ind)}</b><div><span class="pc pc-${esc(r.ck)}" title="${esc(r.cls)}">${esc(r.cls)}</span></div></div><div class="nr num">${esc(r.a)}</div><div class="nr num">${esc(r.h)}</div>${bar||'<div></div>'}<div class="nr num lgc"><b>${esc(r.tot)}</b><div class="mu sm">liga ${esc(r.lg)}</div></div></div>`}).join('');
  return `<div class="grid g12"><div class="panel c8"><div class="pot-row hd"><div>Indicador</div><div class="nr">${esc(g.away)}</div><div class="nr">${esc(g.home)}</div><div class="rngh">Total esperado · faixa 80% · <span style="opacity:.8">▍liga</span></div><div class="nr lgc">Total</div></div>${rows}</div>
   <div class="panel c4"><h3>Leitura</h3>${P.notes.map(n=>`<div class="sm" style="margin:6px 0">${n}</div>`).join('')}</div></div>${rb(P.more)}`;
}
function mxBlock(t,g){
  const hd=t.hd[0].map(cellH);
  const parse=h=>{const s=h.replace(/<[^>]+>/g,' ').replace(/\s+/g,' ');const m=s.match(/([\d.,]+%?) \((\d+)º\) L5 ([\d.,]+%?) · L10 ([\d.,]+%?)(?: \/100: ([\d.,]+) \((\d+)º\))?(?: · (casa|fora) ([\d.,]+%?))?/);return m?{v:m[1],rk:+m[2],l5:m[3],l10:m[4],p100:m[5],rk100:m[6],loc:m[7],locv:m[8]}:null};
  const cell=(x,raw)=>{if(!x)return `<div class="cell">${raw}</div>`;const d=pn(x.l5)!=null&&pn(x.v)?(pn(x.l5)/pn(x.v)-1)*100:null;const cls=x.rk<=5?'top':x.rk>=26?'bot':'';
    return `<div class="cell"><b>${esc(x.v)}</b><span class="rk ${cls}" title="ranking entre 30">${x.rk}º</span>${d!=null&&Math.abs(d)>=5?` <span class="delta ${d>0?'up':'dn'}" title="L5 vs temporada">${d>0?'▲':'▼'}${f1(Math.abs(d),0)}%</span>`:''}<div class="s">L5 ${esc(x.l5)} · L10 ${esc(x.l10)}</div>${x.p100?`<div class="s">/100: ${esc(x.p100)} (${esc(x.rk100)}º)${x.loc?` · ${esc(x.loc)} ${esc(x.locv)}`:''}</div>`:''}<div class="rkbar"><i style="width:${((31-x.rk)/30*100).toFixed(0)}%"></i></div></div>`};
  let h=`<div class="tbl"><div class="mx" style="min-width:0"><div class="h c0">Métrica</div><div class="h">${esc(g.away)} ataque × ${esc(g.home)} defesa<div class="pair mu" style="font-weight:500"><span>${esc(hd[1])}</span><span>${esc(hd[2])}</span></div></div><div class="h">${esc(g.home)} ataque × ${esc(g.away)} defesa<div class="pair mu" style="font-weight:500"><span>${esc(hd[3])}</span><span>${esc(hd[4])}</span></div></div>`;
  t.rows.forEach(r=>{h+=`<div class="mlab"><b>${cellH(r[0])}</b></div><div class="pair">${cell(parse(cellH(r[1])),cellH(r[1]))}${cell(parse(cellH(r[2])),cellH(r[2]))}</div><div class="pair">${cell(parse(cellH(r[3])),cellH(r[3]))}${cell(parse(cellH(r[4])),cellH(r[4]))}</div>`});
  return h+`</div></div><p class="mu sm">Ranking: 1º = mais produz / mais cede. Barra = posição no ranking. ▲▼ = variação do L5 sobre a temporada quando ≥ 5%. Destaque azul só para 1º–5º; tracejado para 26º–30º.</p>`;
}
function pickCard(pk){
  const p=PL[pk.name];const g=G[p.gid];
  return `<article class="pcard" style="margin:12px 0"><div class="hd"><div><div class="who"><a href="#jogador-${p.slug}">${esc(pk.name)}</a> ${tm(pk.team)}</div><div class="meta"><span>vs ${esc(pk.opp)}</span>·<span>${esc(pk.pos||p.pos)}${p.roles.length?' · '+esc(p.roles.join(', ')):''}</span>·${stChip(p.st)}</div></div>
   <div style="text-align:right"><div class="mu sm">Métrica analisada</div><div style="font-weight:700;color:var(--ink)">${esc(ML[pk.metric])} · ${pk.side==='Over'?'mais de':'menos de'} ${f1(pk.line)}</div></div></div>
   ${statGrid(p,pk.metric)}${modelBox(p,pk.metric)}${evidence(p,pk.metric)}
   <h4>Últimas 10 atuações · ${esc(ML[pk.metric])}</h4>${l10Chart(p,pk.metric)}
   <p style="margin-top:10px"><a class="btn" href="#jogador-${p.slug}">Análise completa ${ic('chev')}</a></p></article>`;
}
function readsTable(g){
  const items=Object.entries(g.classes).flatMap(([c,arr])=>arr.map(it=>({c,...it})));if(!items.length)return '';
  const rows=items.map(it=>{const ind=(it.x.match(/individual ([+\-−]?\d+,\d+)/)||[])[1]||'—';const adv=(it.x.match(/adversário ([+\-−]?\d+,\d+) \(([^,]*)/)||[]);const v=(it.x.match(/V7\.1 (\w+)/)||[])[1]||'—';
    return `<tr class="click" data-go="#jogador-${slug(it.name)}" tabindex="0"><td><b>${esc(it.name)}</b> ${tm(it.team)}</td><td>${esc(ML[it.metric])}</td><td>${clsChip(it.c)}</td><td>${dirChip(it.dir)}</td><td class="nr">${esc(ind)}</td><td class="nr">${esc(adv[1]||'—')} <span class="mu">${esc(adv[2]||'')}</span></td><td>${esc(v)}</td><td>${it.flags.map(f=>`<span class="chip a">${esc(f)}</span>`).join(' ')}</td></tr>`}).join('');
  return lazy(`Todas as leituras classificadas (${items.length}) · sinais isolados, conflitos, cenários e estabilidade`,()=>`<div class="tbar"><input type="search" placeholder="Filtrar leituras…" data-filter="rd-${g.id}" aria-label="Filtrar leituras"></div><div class="tbl tall fc"><table id="rd-${g.id}"><thead><tr><th class="so" tabindex="0" aria-sort="none">Jogador</th><th class="so" tabindex="0" aria-sort="none">Métrica</th><th class="so" tabindex="0" aria-sort="none">Classe</th><th>Direção</th><th class="nr so" tabindex="0" aria-sort="none">Individual</th><th class="nr so" tabindex="0" aria-sort="none">Adversário</th><th>V7.1</th><th>Riscos</th></tr></thead><tbody>${rows}</tbody></table></div><p class="mu sm">Individual e adversário: pontuações do critério de classificação (sinal = sentido). V7.1 = coerência da média V7.1 com a direção (confirmação, não voto).</p>`);
}
function projTable(g,m){
  const t=g.proj[m];if(!t)return '';
  const keep=['Jogador','Time','V3','V7.1 média','V7.1 mediana','10–90%','Temp.','L5','L10','Δ L5','Adv. cede','Δ volume','Classe'];
  const idx=keep.map(k=>t.hd.indexOf(k));const extra=t.hd.map((x,i)=>i).filter(i=>!idx.includes(i));
  const cols=[...idx.filter(i=>i>=0),...extra];
  const grp=new Set([t.hd.indexOf('V3'),t.hd.indexOf('Temp.'),t.hd.indexOf('Adv. cede')]);
  const nm=new Set(['V3','V7.1 média','V7.1 mediana','10–90%','Temp.','L5','L10','Δ L5','Adv. cede','Δ volume']);
  const lab={'V3':'V3','V7.1 média':'V7.1 média','V7.1 mediana':'V7.1 mediana','10–90%':'V7.1 10–90%'};
  return `<div class="tbl tall fc"><table id="pt-${g.id}"><thead><tr>${cols.map(i=>`<th class="so ${nm.has(t.hd[i])?'nr':''} ${grp.has(i)?'grp':''}" tabindex="0" aria-sort="none">${esc(lab[t.hd[i]]||t.hd[i])}</th>`).join('')}</tr></thead><tbody>${t.rows.map(r=>{const n=r[t.hd.indexOf('Jogador')].t;return `<tr class="click" data-go="#jogador-${slug(n)}" tabindex="0">${cols.map(i=>{const c=r[i]||{t:''};const k=t.hd[i];return `<td class="${nm.has(k)?'nr':''} ${grp.has(i)?'grp':''}"${c.v!=null?` data-v="${c.v}"`:''}>${k==='Jogador'?`<b class="pn">${esc(c.t)}</b>`:k==='Classe'?clsChip(c.t):k==='Adv. cede'&&defRank(c.t)?`${defRank(c.t).pct}% <span class="mu sm nw">· ${defRank(c.t).txt}</span>`:esc(c.t)}</td>`}).join('')}</tr>`}).join('')}</tbody></table></div>
  <p class="mu sm">Grupos: modelos (V3 · V7.1) | forma (temporada, L5, L10, Δ L5) | adversário e volume. V3 = projeção base; V7.1 = desafiante congelado (média, mediana e intervalo 10–90%). Adv. cede = real ÷ esperado que o adversário concede à posição do jogador; o ranking vem escrito como “que mais cede” (1º–15º) ou “que menos cede” (16º–30º da lista, contados do outro lado).</p>`;
}
function histTable(g){
  const ps=Object.entries(g.hist);if(!ps.length)return '';
  const rows=ps.map(([n,h])=>{const last=h.h2h[0];return `<tr class="click" data-go="#jogador-${slug(n)}" tabindex="0"><td><b>${esc(n)}</b> ${tm(h.team)}</td><td class="nr">${h.h2h.length}</td><td class="nr">${h.h2h.filter(r=>/2026-27/.test(r['Temp.']||'')).length}</td><td>${last?esc(last['Data']):'—'}</td><td class="nr">${last?esc(last['PTS / REB / AST / 3PM']):'—'}</td><td class="nr">${last?esc(last['Min']):'—'}</td><td>${last?esc(last['Comparabilidade']):'—'}</td></tr>`}).join('');
  return `<div class="tbl fc"><table id="hi-${g.id}"><thead><tr><th class="so" tabindex="0" aria-sort="none">Jogador</th><th class="nr so" tabindex="0" aria-sort="none">Jogos vs adv.</th><th class="nr so" tabindex="0" aria-sort="none">Nesta temporada</th><th>Último</th><th class="nr">PTS / REB / AST / 3PM</th><th class="nr">Min</th><th>Contexto</th></tr></thead><tbody>${rows}</tbody></table></div><p class="mu sm">Confronto direto é retrato, não ajuste: não entra na projeção. Todos os jogos e os adversários semelhantes ficam na página de cada jogador.</p>`;
}

/* ---------- jogador ---------- */
function vPlayer(sl){
  const p=PLIST.find(x=>x.slug===sl);if(!p)return vExplorer();const g=G[p.gid];setNav(g?'jogo-'+g.id:'jogadores');
  const m0=(p.picks[0]||{}).metric||(p.reads[0]||{}).metric||'pts';
  const ms=M4.filter(m=>p.proj[m]||(p.m&&p.m[m]));
  let h=`<div class="crumb"><a href="#visao">Visão geral</a>›${g?`<a href="#jogo-${g.id}">${esc(g.label)}</a>`:''}›<b>${esc(p.n)}</b></div>
  <article class="pcard"><div class="hd"><div><h1 style="margin:0">${esc(p.n)}</h1><div class="meta">${tm(p.t)}<span>vs ${esc(p.o)}</span>·<span>${g?esc(g.label)+' · '+esc(g.tip):''}</span>·<span>Posição ${esc(p.pos||'—')}${p.roles.length?' · '+esc(p.roles.join(', ')):''}</span>·${stChip(p.st)}</div></div>
   <div><div class="mu sm">Métrica analisada</div><div class="seg" role="group" aria-label="Métrica" id="pm">${ms.map(m=>`<button type="button" data-m="${m}" aria-pressed="${m===m0}">${ML[m]}</button>`).join('')}</div></div></div>
   <div id="pbody">${playerMetric(p,m0)}</div></article>`;
  h+=`<section class="sec"><header><h2>Últimas 10 atuações</h2><span class="mu sm">valor acima da barra · adversário e minutos abaixo</span></header><div class="panel"><div class="tbar"><div class="seg" role="group" aria-label="Métrica do gráfico" id="lm">${M4.map(m=>`<button type="button" data-m="${m}" aria-pressed="${m===m0}">${ML[m]}</button>`).join('')}</div></div><div id="l10c">${l10Chart(p,m0)}</div>
   ${p.ficha&&p.ficha.l10.length?lazy('Tabela detalhada (data, adversário, minutos, volume, TS%, contexto)',()=>table({hd:[['Data','Adv.','Min','PTS','REB','AST','3PM','Volume','TS%','Contexto']],rows:p.ficha.l10.map(r=>[r.d,esc(r.o),f1(r.min),r.dnp?`<span class="mu">${esc(r.dnp)}</span>`:String(r.pts),r.dnp?'':String(r.reb),r.dnp?'':String(r.ast),r.dnp?'':String(r.fg3m),esc(r.vol),esc(r.ts),esc(r.ctx)]),num:[0,0,1,1,1,1,1,0,1,0]},{filter:false})):''}</div></section>`;
  const hh=p.hist&&p.hist.h2h||[];
  h+=`<section class="sec"><header><h2>Contra ${esc(p.o)}</h2><span class="mu sm">n = ${hh.length} jogo(s) na base${hh.length?'':' · sem confronto direto registrado'}</span></header>${hh.length?`<div class="h2h">${hh.map(r=>`<div><div class="d">${esc(r['Data'])} · ${esc(r['Mando'])}</div><div class="p">${esc(r['PTS / REB / AST / 3PM'])}</div><div class="c">PTS / REB / AST / 3PM · ${esc(r['Min'])} min</div><div class="c">${esc(r['Volume']||'')} · TS ${esc(r['TS%']||'')}</div><div class="c" style="margin-top:4px">${/jogava no (\w+)/.test(r['Comparabilidade'])?`<span class="chip a">pelo ${esc(r['Comparabilidade'].match(/jogava no (\w+)/)[1])}</span> `:`<span class="chip n">pelo ${esc(p.t)}</span> `}${esc(r['Comparabilidade'].replace(/;? ?jogava no \w+/,''))}</div></div>`).join('')}</div>${p.hist.note?`<p class="mu sm">${esc(p.hist.note)}</p>`:''}`:''}${p.hist?lazy('Adversários semelhantes (perfil defensivo pré-jogo)',()=>rb(p.hist.blocks)):''}</section>`;
  h+=`<section class="sec"><header><h2>Todas as métricas</h2><span class="mu sm">modelos e forma recente</span></header>${allMetrics(p)}</section>`;
  if(p.ficha)h+=`<section class="sec"><header><h2>Volume e eficiência</h2><span class="mu sm">temporada, L5, L10 e 10 jogos antes do L5</span></header>${lazy('Ficha de minutos, volume e eficiência',()=>rb(p.ficha.blocks),false)}</section>`;
  const pk=p.picks[0];if(pk&&pk.signals.length)h+=`<section class="sec"><header><h2>Sinais por dimensão</h2><span class="mu sm">critério de classificação, sem alteração</span></header>${table({hd:[['Dimensão','Leitura']],rows:pk.signals.map(r=>r.map(esc)),num:[0,0]},{filter:false,sort:false})}</section>`;
  return h;
}
function playerMetric(p,m){return statGrid(p,m)+modelBox(p,m)+`<h4 style="margin-top:16px">Síntese · ${esc(ML[m])}</h4>`+evidence(p,m)}
function allMetrics(p){const ks=Object.keys(ML).filter(m=>p.proj[m]);if(!ks.length)return '<p class="mu">Sem projeções.</p>';
  const f=['V3','V7.1 média','V7.1 mediana','10–90%','Temp.','L5','L10','Classe'];
  return table({hd:[['Métrica','V3','V7.1 média','V7.1 mediana','V7.1 10–90%','Temporada','L5','L10','Classe']],rows:ks.map(m=>[ML[m],...f.map(k=>k==='Classe'?clsChip(p.proj[m][k]?p.proj[m][k].t:''):esc(p.proj[m][k]?p.proj[m][k].t:'—'))]),num:[0,1,1,1,1,1,1,1,0]},{filter:false})}

/* ---------- explorador ---------- */
const EX={q:'',team:'',game:'',m:'pts',st:'',min:0,cls:'',dir:'',sort:'v3',desc:true,page:0};
function exRows(){
  const out=[];PLIST.forEach(p=>{(EX.m?[EX.m]:M4).forEach(m=>{const pr=p.proj[m];const mm=(p.m||{})[m];if(!pr&&!mm)return;const r=readFor(p,m);
    const g=G[p.gid];const mins=p.proj.mins&&p.proj.mins['V3']?p.proj.mins['V3'].v??pn(p.proj.mins['V3'].t):p.mn;
    out.push({p,m,g,cls:r?r.cls:'',dir:r?r.dir:'',min:mins,season:pr&&pr['Temp.']?pr['Temp.'].v??pn(pr['Temp.'].t):null,l5:pr&&pr['L5']?pr['L5'].v??pn(pr['L5'].t):null,l10:pr&&pr['L10']?pr['L10'].v??pn(pr['L10'].t):null,v3:pr&&pr['V3']?pr['V3'].v:mm?mm.v3:null,mean:pr&&pr['V7.1 média']?pr['V7.1 média'].v:null,med:pr&&pr['V7.1 mediana']?pr['V7.1 mediana'].v:mm?mm.med:null,rng:pr&&pr['10–90%']?pr['10–90%'].t:mm?`${mm.p10}–${mm.p90}`:'—',vol:pr&&pr['Δ volume']?pr['Δ volume'].v:null,volt:pr&&pr['Δ volume']?pr['Δ volume'].t:'—'})})});
  const q=norm(EX.q);
  return out.filter(r=>(!q||norm(r.p.n).includes(q))&&(!EX.team||r.p.t===EX.team)&&(!EX.game||r.p.gid===EX.game)&&(!EX.st||(EX.st==='ok'?!r.p.st:r.p.st===EX.st))&&(r.min==null||r.min>=EX.min)&&(!EX.cls||r.cls===EX.cls)&&(!EX.dir||r.dir===EX.dir));
}
function vExplorer(){
  setNav('explorador');
  const teams=[...new Set(PLIST.map(p=>p.t))].sort();const cls=[...new Set(PLIST.flatMap(p=>M4.map(m=>{const r=readFor(p,m);return r?r.cls:''})).filter(Boolean))].sort();
  return `<h1>Explorador estatístico</h1><p class="lead">${PLIST.length} jogadores · filtre, ordene e abra a análise completa. A tabela renderiza só a página visível.</p>
  <div class="panel"><div class="tbar" style="gap:10px">
   <input type="search" id="xq" placeholder="Buscar jogador…" aria-label="Buscar jogador" value="${esc(EX.q)}">
   <select id="xt" aria-label="Equipe"><option value="">Todas as equipes</option>${teams.map(t=>`<option${t===EX.team?' selected':''}>${esc(t)}</option>`).join('')}</select>
   <select id="xg" aria-label="Confronto"><option value="">Todos os confrontos</option>${GAMES.map(g=>`<option value="${g.id}"${g.id===EX.game?' selected':''}>${esc(g.tip)} · ${esc(g.label)}</option>`).join('')}</select>
   <select id="xm" aria-label="Métrica"><option value="">Todas as métricas</option>${M4.map(m=>`<option value="${m}"${m===EX.m?' selected':''}>${ML[m]}</option>`).join('')}</select>
   <select id="xs" aria-label="Disponibilidade"><option value="">Qualquer disponibilidade</option><option value="ok"${EX.st==='ok'?' selected':''}>Não listado</option><option value="questionável"${EX.st==='questionável'?' selected':''}>Questionável</option><option value="provável"${EX.st==='provável'?' selected':''}>Provável</option><option value="fora"${EX.st==='fora'?' selected':''}>Fora</option></select>
   <select id="xc" aria-label="Classificação"><option value="">Qualquer classificação</option>${cls.map(c=>`<option${c===EX.cls?' selected':''}>${esc(c)}</option>`).join('')}</select>
   <select id="xd" aria-label="Direção"><option value="">Qualquer direção</option><option value="alta"${EX.dir==='alta'?' selected':''}>Alta</option><option value="baixa"${EX.dir==='baixa'?' selected':''}>Baixa</option><option value="estabilidade"${EX.dir==='estabilidade'?' selected':''}>Estabilidade</option></select>
   <label class="sm mu" style="display:flex;gap:6px;align-items:center">Minutos ≥ <input type="number" id="xn" min="0" max="48" step="1" value="${EX.min}" style="width:72px" aria-label="Minutos mínimos"></label>
   <button class="btn" type="button" id="xr">Limpar</button></div><div id="xout">${exTable()}</div></div>`;
}
function exTable(){
  const rows=exRows();const k=EX.sort;rows.sort((a,b)=>{const x=a[k],y=b[k];if(x==null&&y==null)return 0;if(x==null)return 1;if(y==null)return -1;const r=typeof x==='string'?x.localeCompare(y,'pt'):x-y;return EX.desc?-r:r});
  const per=40,pages=Math.max(1,Math.ceil(rows.length/per));EX.page=Math.min(EX.page,pages-1);const sl=rows.slice(EX.page*per,EX.page*per+per);
  const th=(key,l,c='')=>`<th class="so ${c}" data-k="${key}" tabindex="0" aria-sort="${EX.sort===key?(EX.desc?'descending':'ascending'):'none'}">${l}</th>`;
  return `<div class="tbl fc" data-own><table id="xt-t"><thead><tr>${th('name','Jogador')}<th class="hide-m">Confronto</th><th>Métrica</th><th class="hide-m">Boletim</th>${th('min','Min','nr')}${th('season','Temp.','nr grp')}${th('l5','L5','nr')}${th('l10','L10','nr')}${th('v3','V3','nr grp')}${th('mean','V7.1 média','nr hide-m')}${th('med','V7.1 med.','nr hide-m')}<th class="nr hide-m">V7.1 10–90%</th>${th('vol','Δ volume','nr hide-m grp')}<th class="hide-m">Classe</th><th>Direção</th></tr></thead><tbody>
   ${sl.map(r=>`<tr class="click" data-go="#jogador-${r.p.slug}" tabindex="0"><td><b class="pn">${esc(r.p.n)}</b> ${tm(r.p.t)}</td><td class="hide-m nw">${r.g?esc(r.g.label):''}</td><td>${ML[r.m]}</td><td class="hide-m">${r.p.st?esc(ST[r.p.st]):'—'}</td><td class="nr">${f1(r.min)}</td><td class="nr grp">${f1(r.season)}</td><td class="nr">${f1(r.l5)}</td><td class="nr">${f1(r.l10)}</td><td class="nr grp"><b>${f1(r.v3)}</b></td><td class="nr hide-m">${f1(r.mean)}</td><td class="nr hide-m">${f1(r.med,0)}</td><td class="nr hide-m">${esc(r.rng)}</td><td class="nr hide-m grp">${esc(r.volt)}</td><td class="hide-m">${clsChip(r.cls)}</td><td>${dirChip(r.dir)}</td></tr>`).join('')||`<tr><td colspan="15" class="mu">Nenhum jogador com esses filtros.</td></tr>`}</tbody></table></div>
   <div class="pager"><span>${rows.length} linhas · página ${EX.page+1} de ${pages}</span><button class="btn" type="button" data-pg="-1"${EX.page?'':' disabled'}>Anterior</button><button class="btn" type="button" data-pg="1"${EX.page<pages-1?'':' disabled'}>Próxima</button></div>`;
}
function wireExplorer(){
  const up=()=>{EX.page=0;$('#xout').innerHTML=exTable()};
  const bind=(id,k,num)=>{const el=$(id);if(el)el.addEventListener('input',()=>{EX[k]=num?(+el.value||0):el.value;up()})};
  bind('#xq','q');bind('#xt','team');bind('#xg','game');bind('#xm','m');bind('#xs','st');bind('#xc','cls');bind('#xd','dir');bind('#xn','min',1);
  $('#xr').onclick=()=>{Object.assign(EX,{q:'',team:'',game:'',m:'pts',st:'',min:0,cls:'',dir:'',page:0});render()};
  $('#xout').addEventListener('click',e=>{const th=e.target.closest('th[data-k]');if(th){const k=th.dataset.k==='name'?'name':th.dataset.k;if(EX.sort===k)EX.desc=!EX.desc;else{EX.sort=k;EX.desc=true}if(k==='name'){PLIST.forEach(p=>p.name=p.n)}$('#xout').innerHTML=exTable();return}const b=e.target.closest('[data-pg]');if(b){EX.page+=+b.dataset.pg;$('#xout').innerHTML=exTable()}});
  $('#xout').addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches('th[data-k]')){e.preventDefault();e.target.click()}});
}

/* ---------- jogadores (lista por equipe) ---------- */
function vPlayers(){
  setNav('jogadores');
  return `<h1>Jogadores</h1><p class="lead">Por confronto e equipe. Destaques primeiro; depois por minutos esperados.</p><div class="grid g12">${GAMES.map(g=>`<div class="panel c6"><header><h3><a href="#jogo-${g.id}">${esc(g.label)}</a> <span class="mu sm">${esc(g.tip)}</span></h3></header>${[g.away,g.home].map(t=>{const ps=PLIST.filter(p=>p.gid===g.id&&p.t===t).sort((a,b)=>(b.picks.length-a.picks.length)||((b.mn||0)-(a.mn||0)));return `<h4>${tm(t)} <span class="mu sm">${ps.length} jogadores</span></h4><div style="display:flex;flex-wrap:wrap;gap:6px">${ps.map(p=>`<a class="chip${p.picks.length?' b':''}" href="#jogador-${p.slug}">${esc(p.n)}${p.st?` · ${esc(ST[p.st])}`:''}</a>`).join('')}</div>`}).join('')}</div>`).join('')}</div>`;
}

/* ---------- auditoria ---------- */
function vAudit(){
  setNav('auditoria');const A=R.audit;if(!A)return '<p>Sem auditoria.</p>';
  const S=A.selections;const grpTables=[];A.sections.forEach(s=>{let cur=s.title.replace(/^\d+\.\s*/,'');s.blocks.forEach(b=>{if(b.t==='h')cur=b.x;if(b.t==='tb'&&b.hd[0]&&b.hd[0].some(x=>/Esperado/.test(cellH(x)))&&b.hd[0].some(x=>/^Real/.test(cellH(x))))grpTables.push({name:cur,b})})});
  const hits=S.filter(s=>s.hit).length;
  let h=`<h1>${esc(A.h1)}</h1><p class="lead">${esc(A.meta)}</p>
  <section class="kpis">${A.kpis.map(([v,l])=>`<div class="kpi"><div class="v">${esc(v)}</div><div class="l">${esc(l)}</div></div>`).join('')}<div class="kpi"><div class="v">${S.length-hits}</div><div class="l">não bateram</div></div></section>
  <div class="note i" style="margin-top:12px">${A.band}</div>
  <section class="sec grid g12"><div class="panel c6"><header><h3>Esperado × realizado</h3><div class="seg" role="group" aria-label="Agrupamento" id="ag">${grpTables.map((t,i)=>`<button type="button" data-i="${i}" aria-pressed="${i===0}">${esc(t.name.replace(/^Por /,'').replace(/^Over × Under$/,'Direção'))}</button>`).join('')}</div></header><div id="agc">${expReal(grpTables[0])}</div><div class="legend"><span><i class="sq" style="background:var(--blue)"></i>realizado</span><span><i style="border-top:0;border-left:2px solid var(--ink);height:12px;width:0"></i>esperado pelo modelo</span></div></div>
   <div class="panel c6"><header><h3>Erro com sinal por seleção</h3><span class="mu sm">real ÷ média V7.1 − 1</span></header>${signedErr(S)}<div class="legend"><span><i class="sq"></i>bateu</span><span><i class="sq" style="background:var(--red)"></i>não bateu</span></div></div></section>
  <section class="sec grid g12"><div class="panel c8"><header><h3>Decomposição do erro</h3><select id="wsel" aria-label="Seleção">${S.map((s,i)=>`<option value="${i}">${s.hit?'Bateu':'Não bateu'} · ${esc(s.name)} · ${esc(s.side)} ${f1(s.line)} ${esc(s.metric)}</option>`).join('')}</select></header><div id="wfc">${waterfall(S[0])}</div></div>
   <div class="panel c4"><header><h3>Evolução</h3><span class="mu sm">rodadas auditadas</span></header>${table({hd:[['Rodada','Seleções','Bateram','Real','Esperado']],rows:[['30/11',String(S.length),String(hits),A.kpis[1]?A.kpis[1][0]:'—',A.kpis[2]?A.kpis[2][0]:'—']],num:[0,1,1,1,1]},{filter:false,sort:false})}<p class="mu sm">A série começa nesta rodada. A partir da segunda rodada auditada, a linha do tempo de acerto real × esperado aparece aqui.</p></div></section>
  <section class="sec"><header><h2>Seleções</h2><span class="mu sm">toque para ver o detalhe do jogador</span></header>${S.map((s,i)=>lazy(`<span class="chip ${s.hit?'g':'r'}">${s.hit?'Bateu':'Não bateu'}</span> <b>${esc(s.name)}</b> ${tm(s.team)} <span class="mu sm">${esc(s.game)} · ${esc(s.side)} ${f1(s.line)} ${esc(s.metric)} · ${esc(s.cls)} · ${s.prob}% · V7.1 ${f1(s.proj)} → real ${f1(s.real)}</span>`,()=>auditDetail(s))).join('')}</section>
  <section class="sec"><header><h2>Seções completas da auditoria</h2><span class="mu sm">mesmo conteúdo e critérios do relatório pós-jogo</span></header>${A.sections.map(s=>lazy(esc(s.title),()=>rb(s.blocks))).join('')}</section>`;
  return h;
}
function expReal(t){if(!t)return '';const hd=t.b.hd[0].map(cellH);const iR=hd.findIndex(x=>/^Real/.test(x)),iE=hd.findIndex(x=>/^Esperado/.test(x)),iB=hd.findIndex(x=>/Bateram/.test(x));
  return `<div class="hb">${t.b.rows.map(r=>{const re=pn(cellH(r[iR])),ex=pn(cellH(r[iE]));return `<div>${cellH(r[0])}</div><div class="tr" title="real ${re}% · esperado ${ex}%"><span class="a" style="left:0;width:${re}%"></span><span class="e" style="left:${ex}%"></span></div><div class="v">${cellH(r[iB])} · ${re}% <span class="mu">× ${ex}%</span></div>`}).join('')}</div>`}
function signedErr(S){const rows=S.map(s=>({s,e:s.proj?(s.real/s.proj-1)*100:0})).sort((a,b)=>a.e-b.e);const mx=Math.max(50,...rows.map(r=>Math.abs(r.e)));
  return `<div class="div">${rows.map(({s,e})=>{const w=Math.abs(e)/mx*50;return `<div class="sm"><b>${esc(s.name)}</b> <span class="mu">${esc(s.side)} ${esc(s.metric)}</span></div><div class="tr" title="V7.1 ${f1(s.proj)} → real ${f1(s.real)}"><i class="${s.hit?'p':'m'}" style="${e<0?`right:50%`:`left:50%`};width:${w}%"></i></div><div class="v nr num">${sg(e,0)}%</div>`}).join('')}</div>`}
function waterfall(s){if(!s)return '';const keys=[['minutos','Minutos'],['volume','Volume'],['aproveitamento','Aproveit.'],['contexto','Contexto']];
  let cur=s.proj;const steps=[{l:'V7.1 média',a:0,b:cur,k:'base'}];keys.forEach(([k,l])=>{const pct=s.comp[k];const nx=pct==null?cur:cur*(1+pct/100);steps.push({l:`${l}${pct!=null?` ${sg(pct,0)}%`:' —'}`,a:Math.min(cur,nx),b:Math.max(cur,nx),k:nx>=cur?'up':'dn',d:nx-cur});cur=nx});
  const res=s.real-cur;const st=[...steps,{l:'Resíduo',a:Math.min(cur,s.real),b:Math.max(cur,s.real),k:'res',d:res},{l:'Real',a:0,b:s.real,k:'end'}];
  const mx=Math.max(...st.map(x=>x.b))*1.15||1;const n=st.length;
  return `<div class="wf" style="grid-template-columns:repeat(${n},minmax(0,1fr))" role="img" aria-label="Decomposição de ${esc(s.name)}">${st.map(x=>`<div class="c"><i class="${x.k}" style="bottom:${x.a/mx*100}%;height:${Math.max(.8,(x.b-x.a)/mx*100)}%"></i><b style="bottom:calc(${x.b/mx*100}% + 2px)">${x.k==='base'||x.k==='end'?f1(x.b):sg(x.d)}</b></div>`).join('')}</div><div class="wfl" style="grid-template-columns:repeat(${n},minmax(0,1fr))">${st.map(x=>`<div>${esc(x.l)}</div>`).join('')}</div>
  <p class="sm" style="margin-top:10px"><b>${esc(s.name)}</b> · ${esc(s.side)} ${f1(s.line)} ${esc(s.metric)} · causa registrada: ${s.tags.map(t=>`<span class="chip">${esc(t)}</span>`).join(' ')}${s.note?` · ${esc(s.note)}`:''}</p>
  <p class="mu sm">Leitura sequencial dos desvios publicados pela auditoria (cada componente multiplica o anterior); o resíduo é a parte que os componentes não explicam. Critérios da auditoria inalterados.</p>`}
function auditDetail(s){const A=R.audit;const sec5=A.sections.find(x=>/^5\./.test(x.title));let card='';if(sec5){const c=sec5.blocks.find(b=>b.t==='card'&&JSON.stringify(b.c).includes(s.name)&&JSON.stringify(b.c).includes(s.metric));if(c)card=rb(c.c)}
  return `<div class="grid g12"><div class="c6">${waterfall(s)}</div><div class="c6">${card||`<p class="mu sm">Ficha pós-jogo detalhada só para o jogo aprofundado. Componentes: ${Object.entries(s.comp).map(([k,v])=>`${esc(k)} ${sg(v,0)}%`).join(' · ')||'—'}.</p>`}</div></div>`}

/* ---------- metodologia / status ---------- */
function vMethod(){setNav('metodologia');const g=GAMES[0];
  return `<h1>Metodologia</h1><p class="lead">Como ler o relatório. Nada aqui altera V3, V7.1, critérios de seleção ou regras de auditoria.</p>
  <div class="grid g12"><div class="panel c6"><h3>Modelos exibidos</h3><dl class="facts" style="border:0;margin:0;grid-template-columns:minmax(0,1fr)">
   <div><dt>V3</dt><dd style="font-weight:400">Projeção base do motor congelado (minutos, pontos, rebotes, assistências, cestas de 3…).</dd></div>
   <div><dt>V7.1 média · V7.1 mediana · intervalo 10–90%</dt><dd style="font-weight:400">Distribuição do desafiante congelado. A probabilidade experimental das linhas sai só dela (pontos: empírica por faixa; rebotes, assistências e cestas de 3: binomial negativa).</dd></div>
   <div><dt>Odd teórica de equilíbrio</dt><dd style="font-weight:400">1 ÷ probabilidade experimental. É estatística do modelo; cotações das casas aparecem à parte, como mercado.</dd></div>
   <div><dt>Direção e sustentação</dt><dd style="font-weight:400">Direção (alta, baixa, estabilidade) diz o sentido da leitura; sustentação diz quanta evidência converge. Cor não indica juízo sobre mais de / menos de.</dd></div></dl></div>
   <div class="panel c6"><h3>Como ler (relatório de origem)</h3><ul class="cl">${R.howto.map(x=>`<li>${x}</li>`).join('')}</ul></div>
   <div class="panel c6"><h3>Potencial estatístico</h3>${g.potential?g.potential.notes.slice(0,1).map(n=>`<p class="sm">${n}</p>`).join(''):''}<p class="sm">Faixa sob o total: onde o realizado caiu em 8 de 10 jogos na validação. Só indicadores com ganho demonstrado recebem elevado / reduzido.</p></div>
   <div class="panel c6"><h3>Auditoria</h3>${(()=>{const s=R.audit&&R.audit.sections.find(x=>/^4\./.test(x.title));const d=s&&s.blocks.find(b=>b.t==='d');return d?rb(d.c):''})()}</div>
   <div class="panel c12"><h3>Limitações e fontes</h3><p class="sm">${R.footer}</p></div></div>`}
function vRound(){setNav('rodada');return `<h1>Detalhes da rodada</h1><p class="lead">Classes, alterações, entrega e método da edição, como no relatório de origem.</p><div class="panel">${rb(R.round)}</div>`}
function vExtra(id){const x=(R.extras||[]).find(e=>e.id===id);if(!x)return vOverview();setNav('extra-'+id);return `<h1>${esc(x.title)}</h1><div class="panel">${rb(x.blocks)}</div>`}
function vStatus(){setNav('status');const M=META;const C=M.cmp||{};
  return `<h1>Status operacional</h1><p class="lead">Origem dos dados desta edição e próximas entregas.</p>
  <div class="grid g12"><div class="panel c6"><h3>Edição</h3>${table({hd:[['Item','Valor']],rows:[['Tipo',esc(M.kind)],['Gerada às',esc(M.generated)],['Base estatística',`até ${esc(M.base_br)}`],['Boletim oficial',esc(M.bulletin)],['Fora no boletim',esc(M.out_bulletin)],['Registro de projeções',`<code>${esc(M.registry)}</code>`],['Motor congelado',`<code>${esc(M.engine)}</code>`],['Arquivo de origem',`<code>${esc(M.source)}</code>`],...(M.consistency?[['Fonte estruturada dos destaques',`${M.consistency.with_evidence} de ${M.consistency.picks} com evidência · <code>${esc(M.consistency.evidence||'—')}</code>`],['Conferência de consistência',M.consistency.issues.length?`<span class="chip a">${M.consistency.issues.length} divergência(s)</span> ${M.consistency.issues.map(esc).join('; ')}`:`${M.consistency.checked} comparações entre cartão, tabela, registro e projeções: nenhuma divergência`]]:[])],num:[0,0]},{filter:false,sort:false})}</div>
   <div class="panel c6"><h3>Próximas entregas</h3><p class="sm">T-60 = análise completa (1 h antes de cada horário) · T-30 = atualização complementar · T-15 = conferência final.</p>${table({hd:[['Horário do jogo','Jogos','T-60 completo']],rows:M.slots.map(s=>[esc(s.tip),esc(s.games),esc(s.t60)]),num:[1,0,1]},{filter:false,sort:false})}<p class="mu sm">${esc(M.band)}</p></div>
   ${(C.rows||[]).length?`<div class="panel c12"><h3>Relatório anterior × nova interface</h3>${table({hd:[['Critério','Formato anterior','Interface v2']],rows:C.rows.map(r=>r.map(esc)),num:[0,1,1]},{filter:false,sort:false})}<p class="mu sm">${esc(C.note||'')}</p></div>`:''}</div>`}

/* ---------- roteador ---------- */
function render(){
  LZ.length=0;const hs=(location.hash||'#visao').slice(1);let html;
  if(hs.startsWith('jogo-'))html=vGame(hs.slice(5));else if(hs.startsWith('jogador-'))html=vPlayer(hs.slice(8));else if(hs==='explorador')html=vExplorer();else if(hs==='jogadores')html=vPlayers();else if(hs==='auditoria')html=vAudit();else if(hs==='metodologia')html=vMethod();else if(hs==='status')html=vStatus();else if(hs==='rodada')html=vRound();else if(hs.startsWith('extra-'))html=vExtra(hs.slice(6));else html=vOverview();const hl=hs==='destaques';
  const main=$('#main');main.innerHTML=html+`<div class="foot">Basketball Data Hub · ${esc(META.date_br)} · motor V3 + V7.1 congelado <code>${esc(META.engine)}</code> · interface v2</div>`;
  $$('details[open][data-lz]',main).forEach(fillLazy);
  document.body.classList.remove('nav-open');window.scrollTo(0,0);if(hl){setNav('destaques');const s=$('.hl-sec',main);if(s)requestAnimationFrame(()=>{s.scrollIntoView({block:'start'});const h=$('#hl-t');if(h){h.tabIndex=-1;h.focus({preventScroll:true})}})}
  if(hs.startsWith('jogo-'))wireGame(hs.slice(5));if(hs.startsWith('jogador-'))wirePlayer(hs.slice(8));if(hs==='explorador')wireExplorer();if(hs==='auditoria')wireAudit();if(!hs||hs==='visao'||!/^(jogo-|jogador-|explorador|jogadores|auditoria|metodologia|status|rodada|extra-)/.test(hs))wireOverview();
  requestAnimationFrame(()=>placeRefs(main));
  const h1=$('h1',main);document.title=`BDH · ${h1?h1.textContent:'Rodada'} · ${META.date_br}`;
}
function wireGame(id){const g=G[id];
  $$('.gstrip [data-sec]').forEach(b=>b.onclick=()=>{const el=document.getElementById(b.dataset.sec);if(el)el.scrollIntoView({behavior:'smooth',block:'start'})});
  $$('.subnav button').forEach(b=>b.onclick=()=>{const el=document.getElementById(b.dataset.sec);if(el)el.scrollIntoView({behavior:'smooth',block:'start'})});
  const sel=$('#gsel');if(sel)sel.onchange=()=>{location.hash='jogo-'+sel.value};
  $('#gm')&&$('#gm').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;$$('#gm button').forEach(x=>x.setAttribute('aria-pressed',x===b));$('#gtab').innerHTML=projTable(g,b.dataset.m)});
  const secs=SECS.map(([k])=>document.getElementById('s-'+k)).filter(Boolean);
  const io=new IntersectionObserver(es=>{es.forEach(en=>{if(en.isIntersecting)$$('.subnav button').forEach(b=>b.classList.toggle('on',b.dataset.sec===en.target.id))})},{rootMargin:'-130px 0px -60% 0px'});secs.forEach(s=>io.observe(s));
}
function wirePlayer(sl){const p=PLIST.find(x=>x.slug===sl);if(!p)return;
  $('#pm')&&$('#pm').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;$$('#pm button').forEach(x=>x.setAttribute('aria-pressed',x===b));$('#pbody').innerHTML=playerMetric(p,b.dataset.m);$$('#lm button').forEach(x=>x.setAttribute('aria-pressed',x.dataset.m===b.dataset.m));$('#l10c').innerHTML=l10Chart(p,b.dataset.m);requestAnimationFrame(()=>placeRefs())});
  $('#lm')&&$('#lm').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;$$('#lm button').forEach(x=>x.setAttribute('aria-pressed',x===b));$('#l10c').innerHTML=l10Chart(p,b.dataset.m);requestAnimationFrame(()=>placeRefs())});
}
function wireAudit(){const S=R.audit.selections;const grp=[];R.audit.sections.forEach(s=>{let cur=s.title.replace(/^\d+\.\s*/,'');s.blocks.forEach(b=>{if(b.t==='h')cur=b.x;if(b.t==='tb'&&b.hd[0]&&b.hd[0].some(x=>/Esperado/.test(cellH(x)))&&b.hd[0].some(x=>/^Real/.test(cellH(x))))grp.push({name:cur,b})})});
  $('#ag').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;$$('#ag button').forEach(x=>x.setAttribute('aria-pressed',x===b));$('#agc').innerHTML=expReal(grp[+b.dataset.i])});
  $('#wsel').onchange=e=>{$('#wfc').innerHTML=waterfall(S[+e.target.value])}}
document.addEventListener('click',e=>{const tr=e.target.closest('tr[data-go]');if(tr&&!e.target.closest('a,button,input,select')){location.hash=tr.dataset.go.slice(1)}});
document.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.matches('tr[data-go]'))location.hash=e.target.dataset.go.slice(1);if(e.key==='Escape')document.body.classList.remove('nav-open')});
window.addEventListener('hashchange',render);
window.addEventListener('resize',()=>placeRefs());

/* ---------- tema e menu ---------- */
function curTheme(){const t=document.documentElement.dataset.theme;if(t)return t;return matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}
$('#theme').onclick=()=>{const n=curTheme()==='dark'?'light':'dark';document.documentElement.dataset.theme=n;try{localStorage.setItem('bdh-theme',n)}catch(e){}};
try{const t=localStorage.getItem('bdh-theme');if(t)document.documentElement.dataset.theme=t}catch(e){}
$('#menu').onclick=()=>{document.body.classList.toggle('nav-open');const o=document.body.classList.contains('nav-open');$('#menu').setAttribute('aria-expanded',o);if(o){const a=$('#side a');a&&a.focus()}};
$('#scrim').onclick=()=>document.body.classList.remove('nav-open');

/* ---------- carga ---------- */
async function load(){
  const t0=performance.now();
  const el=document.getElementById('bdh-data');const raw=el.textContent.trim();let txt;
  if(el.dataset.enc==='gzip'){
    if(typeof DecompressionStream==='undefined'){$('#main').innerHTML='<div class="loading">Este navegador não descompacta os dados do relatório. Abra em Chrome, Edge, Firefox ou Safari atualizados.</div>';return}
    const bin=atob(raw);const u=new Uint8Array(bin.length);for(let i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);
    txt=await new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
  }else txt=raw;
  R=JSON.parse(txt);META=R.meta;build();shell();mmeta();render();
  window.__bdh={loadMs:Math.round(performance.now()-t0)};
}
load().catch(err=>{$('#main').innerHTML=`<div class="loading">Falha ao carregar os dados: ${esc(err.message)}</div>`;console.error(err)});
}
