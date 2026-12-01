// Teste de interface do BDH v2 em navegador real (Chromium/Playwright).
// Uso: node ops/ui/ui_check.cjs <novo.html> <antigo.html> <pasta_saida>
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const [, , NEW, OLD, OUT] = process.argv;
fs.mkdirSync(OUT, { recursive: true });
const SIZES = [['desktop', 1440, 900], ['notebook', 1280, 800], ['tablet', 768, 1024], ['celular', 390, 844], ['celular-pequeno', 360, 740]];
const ROUTES = ['visao', 'jogo-atl-mia', 'jogador-ivica-zubac', 'explorador', 'auditoria', 'status'];

(async () => {
  const browser = await chromium.launch();
  const report = { errors: [], overflow: [], metrics: {}, checks: [] };
  const url = 'file://' + path.resolve(NEW);

  // desempenho: antigo × novo (média de 3 cargas)
  for (const [label, file] of [['antigo', OLD], ['novo', NEW]]) {
    const runs = [];
    for (let i = 0; i < 3; i++) {
      const pg = await browser.newPage({ viewport: { width: 1440, height: 900 } });
      const t0 = Date.now();
      await pg.goto('file://' + path.resolve(file), { waitUntil: 'load' });
      if (label === 'novo') await pg.waitForSelector('#main .kpis');
      const t = Date.now() - t0;
      const m = await pg.evaluate(() => ({ dom: document.getElementsByTagName('*').length, tables: document.querySelectorAll('table').length, details: document.querySelectorAll('details').length, heap: performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1048576) : null }));
      const cdp = await pg.context().newCDPSession(pg);
      const pm = await cdp.send('Performance.getMetrics').catch(() => ({ metrics: [] })).then(r => r);
      runs.push({ t, ...m });
      await pg.close();
    }
    report.metrics[label] = { load_ms_median: runs.map(r => r.t).sort((a, b) => a - b)[1], dom: runs[0].dom, tables: runs[0].tables, details: runs[0].details, heap_mb: runs[0].heap, bytes: fs.statSync(file).size };
  }

  for (const theme of ['light', 'dark']) {
    for (const [name, w, h] of SIZES) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: theme, deviceScaleFactor: 1 });
      const pg = await ctx.newPage();
      pg.on('pageerror', e => report.errors.push(`${theme}/${name}: ${e.message}`));
      pg.on('console', m => { if (m.type() === 'error') report.errors.push(`${theme}/${name} console: ${m.text()}`); });
      for (const r of ROUTES) {
        await pg.goto(url + '#' + r, { waitUntil: 'load' });
        await pg.waitForSelector('#main h1, #main .crumb', { timeout: 10000 });
        await pg.waitForTimeout(150);
        const o = await pg.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, dom: document.getElementsByTagName('*').length }));
        if (o.sw > o.cw + 1) report.overflow.push(`${theme}/${name}/${r}: scrollWidth ${o.sw} > ${o.cw}`);
        report.metrics[`dom_${r}`] = Math.max(report.metrics[`dom_${r}`] || 0, o.dom);
        const shoot = (theme === 'light' && ['desktop', 'celular'].includes(name)) || (theme === 'dark' && ['notebook', 'celular-pequeno'].includes(name)) || (name === 'tablet' && theme === 'light' && ['visao', 'jogo-atl-mia'].includes(r));
        if (shoot) await pg.screenshot({ path: path.join(OUT, `${theme}_${name}_${r}.png`), fullPage: false });
        if (name === 'desktop' && theme === 'light' && r === 'jogo-atl-mia') await pg.screenshot({ path: path.join(OUT, `${theme}_${name}_${r}_full.png`), fullPage: true });
      }
      await ctx.close();
    }
  }

  // interações (desktop claro)
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const pg = await ctx.newPage();
  pg.on('pageerror', e => report.errors.push('interação: ' + e.message));
  const ck = (n, ok, d = '') => report.checks.push({ n, ok: !!ok, d });
  await pg.goto(url + '#explorador'); await pg.waitForSelector('#xt-t');
  const n0 = await pg.$$eval('#xt-t tbody tr', r => r.length);
  await pg.fill('#xq', 'zubac'); await pg.waitForTimeout(100);
  const n1 = await pg.$$eval('#xt-t tbody tr', r => r.length);
  ck('Busca filtra o explorador', n1 >= 1 && n1 < n0, `${n0} → ${n1} linhas`);
  await pg.fill('#xq', ''); await pg.selectOption('#xt', 'IND'); await pg.waitForTimeout(100);
  const teams = await pg.$$eval('#xt-t tbody tr .tm', r => [...new Set(r.map(x => x.textContent))]);
  ck('Filtro de equipe', teams.length === 1 && teams[0] === 'IND', teams.join(','));
  await pg.selectOption('#xt', ''); await pg.selectOption('#xd', 'alta'); await pg.waitForTimeout(100);
  const dirs = await pg.$$eval('#xt-t tbody tr td:last-child', r => [...new Set(r.map(x => x.textContent.trim()))]);
  ck('Filtro de direção', dirs.length === 1 && dirs[0] === 'Alta', dirs.join(','));
  await pg.selectOption('#xd', '');
  await pg.click('#xt-t th[data-k="v3"]'); await pg.waitForTimeout(100);
  const v = await pg.$$eval('#xt-t tbody tr td:nth-child(9)', r => r.slice(0, 5).map(x => parseFloat(x.textContent.replace(',', '.'))));
  ck('Ordenação por V3', v.every((x, i) => i === 0 || v[i - 1] >= x) || v.every((x, i) => i === 0 || v[i - 1] <= x), v.join(' · '));
  await pg.click('[data-pg="1"]'); const pgt = await pg.textContent('.pager span');
  ck('Paginação', /página 2/.test(pgt), pgt);
  await pg.click('#xt-t tbody tr'); await pg.waitForSelector('#pbody');
  ck('Linha abre análise do jogador', (await pg.url()).includes('#jogador-'), await pg.url());
  await pg.goto(url + '#jogador-ivica-zubac'); await pg.waitForSelector('#lm');
  await pg.click('#lm button[data-m="reb"]'); await pg.waitForTimeout(100);
  const lab = await pg.getAttribute('#l10c .l10', 'aria-label');
  ck('Gráfico L10 alterna métrica', /Rebotes/.test(lab), lab.slice(0, 60));
  const refs = await pg.$$eval('#l10c .ref', r => r.map(x => x.style.top));
  ck('Linha de referência da temporada posicionada', refs.length >= 1 && refs.every(t => t && t !== 'auto'), refs.join(','));
  const det = await pg.$('details[data-lz]'); await det.click(); await pg.waitForTimeout(100);
  ck('Detalhe expansível renderiza sob demanda', await pg.$eval('details[data-lz][open] .bd', e => e.innerHTML.length > 50));
  await pg.goto(url + '#jogo-ind-cle'); await pg.waitForSelector('#gm');
  const before = await pg.$eval('#gtab tbody tr td:nth-child(3)', e => e.textContent);
  await pg.click('#gm button[data-m="reb"]'); await pg.waitForTimeout(50);
  const after = await pg.$eval('#gtab tbody tr td:nth-child(3)', e => e.textContent);
  ck('Seletor de métrica no confronto', before !== after, `${before} → ${after}`);
  await pg.click('#gtab thead th:nth-child(3)'); const so = await pg.getAttribute('#gtab thead th:nth-child(3)', 'aria-sort');
  ck('Ordenação de tabela genérica', so === 'descending', so);
  await pg.click('.subnav button[data-sec="s-h"]'); await pg.waitForTimeout(700);
  const y = await pg.evaluate(() => document.getElementById('s-h').getBoundingClientRect().top);
  ck('Navegação interna do confronto', y < 200 && y > 0, 'topo da seção em ' + Math.round(y) + 'px');
  // teclado
  await pg.goto(url + '#visao'); await pg.reload(); await pg.waitForSelector('#tdest');
  await pg.keyboard.press('Tab'); const f1 = await pg.evaluate(() => document.activeElement.className);
  ck('Primeiro Tab no link "pular para o conteúdo"', /skip/.test(f1), f1);
  await pg.focus('#tdest tbody tr'); await pg.keyboard.press('Enter'); await pg.waitForTimeout(100);
  ck('Enter abre destaque pelo teclado', (await pg.url()).includes('#jogador-'), await pg.url());
  await pg.goto(url + '#visao'); await pg.waitForSelector('.hgrid');
  const order = await pg.evaluate(() => { const ids = [...document.querySelectorAll('#main section')].map(s => s.querySelector('h2') ? s.querySelector('h2').textContent : ''); return ids; });
  ck('Destaques logo após os indicadores', /Principais destaques/.test(order[1] || ''), order.slice(0, 4).join(' | '));
  const prem = await pg.$$eval('.hc.prem', e => e.length), comp = await pg.$$eval('.hc.comp', e => e.length);
  ck('Cartões premium (fortes) e compactos (moderadas)', prem >= 1 && comp >= 1, `${prem} premium · ${comp} compactos`);
  const cols = await pg.$eval('.hgrid', e => getComputedStyle(e).gridTemplateColumns.split(' ').length);
  ck('Cartões em 2–3 colunas no desktop', cols >= 2 && cols <= 3, cols + ' colunas');
  await pg.selectOption('#dm', 'pts'); await pg.waitForTimeout(50);
  const visT = await pg.$$eval('#tdest tbody tr', r => r.filter(x => !x.hidden).length);
  ck('Filtro da tabela consolidada', visT >= 1 && visT < 7, visT + ' linhas visíveis');
  await pg.click('.hc'); await pg.waitForTimeout(150);
  ck('Cartão abre a análise do jogador', (await pg.url()).includes('#jogador-'), await pg.url());
  await pg.goto(url + '#jogo-atl-mia'); await pg.waitForSelector('.gstrip');
  ck('Resumo de destaques no topo do confronto', await pg.$$eval('.gstrip .gs', e => e.length) === 3);
  await pg.goto(url + '#auditoria'); await pg.waitForSelector('#wsel');
  await pg.selectOption('#wsel', '3'); ck('Waterfall troca a seleção', await pg.$eval('#wfc', e => e.textContent.includes('Hunter') || e.textContent.length > 50));
  await pg.click('#ag button[data-i="1"]'); ck('Esperado × realizado alterna grupo', await pg.$eval('#agc', e => /pontos|rebotes/.test(e.textContent)));
  // menu celular
  const c2 = await browser.newContext({ viewport: { width: 390, height: 844 } }); const p2 = await c2.newPage();
  await p2.goto(url + '#visao'); await p2.waitForSelector('#tdest'); await p2.click('#menu'); await p2.waitForTimeout(300);
  const vis = await p2.$eval('#side', e => e.getBoundingClientRect().left >= 0);
  ck('Menu compacto abre no celular', vis);
  await p2.screenshot({ path: path.join(OUT, 'light_celular_menu.png') });
  await p2.click('#side a[href="#jogo-tor-hou"]'); await p2.waitForTimeout(300);
  ck('Menu fecha e navega', (await p2.url()).includes('tor-hou') && !(await p2.evaluate(() => document.body.classList.contains('nav-open'))));
  // refinamentos finais (01/12 16:46)
  {
    const c4 = await browser.newContext({ viewport: { width: 1440, height: 900 } }); const p4 = await c4.newPage();
    p4.on('pageerror', e => report.errors.push('refinamentos: ' + e.message));
    await p4.goto(url + '#visao'); await p4.waitForSelector('.hgrid .hc');
    const rows = await p4.$$eval('.hgrid .hc', a => { const m = {}; a.forEach(x => { const r = x.getBoundingClientRect(); const k = Math.round(r.top); (m[k] = m[k] || []).push(Math.round(r.height)) }); return Object.values(m) });
    ck('Cartões da mesma linha com altura igual', rows.every(r => Math.max(...r) - Math.min(...r) <= 1), JSON.stringify(rows));
    const ax = await p4.$eval('.hgrid .hc', c => ({ o: c.querySelectorAll('.maxis:not(.mm) span').length, m: c.querySelectorAll('.maxis.mm span').length, b: c.querySelectorAll('.mbars span').length, ovf: [...c.querySelectorAll('.maxis span')].filter(s => s.scrollWidth > s.clientWidth + 1).length }));
    ck('L10 do cartão com adversário e minutos legíveis', ax.o === ax.b && ax.m === ax.b && ax.ovf === 0, JSON.stringify(ax));
    const rg = await p4.$$eval('.hgrid .hc', a => a.every(c => /V7\.1 10–90%/.test(c.querySelector('.hc-k').textContent) && /\d+–\d+/.test(c.querySelector('.hc-k .rg dd').textContent)));
    ck('Intervalo de previsão em todos os cartões', rg);
    const bn = await p4.$$eval('.hgrid .hc .hc-t p:first-of-type', a => a.every(p => p.querySelectorAll('b').length >= 1));
    ck('Números da justificativa em negrito', bn);
    const df = await p4.$$eval('.hgrid .hc .hc-def', a => a.map(x => x.textContent));
    ck('Ranking defensivo padronizado (mais/menos cede)', df.every(t => /\d+% do esperado.*\d+º que (mais|menos) cede \(de 30\)/.test(t)), df[0]);
    const ft = await p4.$$eval('.hgrid .hc .hc-f', a => a.every(f => /Disponibilidade/.test(f.textContent) && /Riscos contextuais/.test(f.textContent)));
    const fb = await p4.$$eval('.hgrid .hc', a => a.every(c => Math.abs(c.querySelector('.hc-f').getBoundingClientRect().bottom - c.getBoundingClientRect().bottom) < 20));
    ck('Disponibilidade e riscos no rodapé de todos os cartões', ft && fb);
    await p4.click('.hl-view button[data-v="list"]'); await p4.waitForTimeout(100);
    const lv = await p4.evaluate(() => ({ g: document.querySelector('.hgrid').offsetHeight === 0, l: document.querySelector('.hlist').offsetHeight === 0, n: document.querySelectorAll('.hlist .hr').length, c: document.querySelectorAll('.hgrid .hc').length }));
    await p4.reload(); await p4.waitForSelector('.hl-sec');
    const keep = await p4.evaluate(() => document.querySelector('.hgrid').offsetHeight === 0 && document.querySelector('.hlist').offsetHeight > 0);
    ck('Seletor cartões × compacta (e lembra a escolha)', lv.g && !lv.l && lv.n === lv.c && keep, JSON.stringify(lv));
    await p4.click('.hl-view button[data-v="cards"]');
    await p4.goto(url + '#visao'); await p4.click('#side a[href="#destaques"]'); await p4.waitForTimeout(300);
    const ds = await p4.evaluate(() => ({ top: Math.round(document.querySelector('.hl-sec').getBoundingClientRect().top), on: document.querySelector('#side a[href="#destaques"]').classList.contains('on') }));
    ck('Atalho “Destaques” no menu lateral', ds.on && ds.top >= 0 && ds.top <= 140, JSON.stringify(ds));
    await c4.close();
    for (const w of [390, 360]) {
      const c5 = await browser.newContext({ viewport: { width: w, height: 800 }, deviceScaleFactor: 1 }); const p5 = await c5.newPage();
      await p5.goto(url + '#visao'); await p5.waitForSelector('.hl-sec');
      const m = await p5.evaluate(() => ({ kpiH: Math.round(document.querySelector('.kpis').getBoundingClientRect().height), hlTop: Math.round(document.querySelector('.hl-sec').getBoundingClientRect().top + scrollY) }));
      ck(`KPIs compactos no celular (${w}px)`, m.kpiH <= 140 && m.hlTop < 800, JSON.stringify(m));
      await p5.screenshot({ path: path.join(OUT, `light_${w}_destaques_topo.png`) });
      await c5.close();
    }
  }
  // contraste básico de texto mudo
  for (const theme of ['light', 'dark']) {
    const c3 = await browser.newContext({ viewport: { width: 1280, height: 800 }, colorScheme: theme }); const p3 = await c3.newPage();
    await p3.goto(url + '#visao'); await p3.waitForSelector('#tdest');
    const cr = await p3.evaluate(() => {
      const lum = c => { const m = c.match(/\d+(\.\d+)?/g).map(Number); const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4 }; return .2126 * f(m[0]) + .7152 * f(m[1]) + .0722 * f(m[2]) };
      const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05) };
      const bg = getComputedStyle(document.querySelector('.kpi')).backgroundColor;
      const out = {};
      for (const [k, s] of [['texto', '.kpi .v'], ['mudo', '.kpi .l'], ['link', '.nav a']]) out[k] = +ratio(getComputedStyle(document.querySelector(s)).color, s === '.nav a' ? getComputedStyle(document.body).backgroundColor : bg).toFixed(2);
      return out;
    });
    ck(`Contraste (${theme})`, Object.values(cr).every(x => x >= 4.5), JSON.stringify(cr));
    await c3.close();
  }
  fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  await browser.close();
})();
