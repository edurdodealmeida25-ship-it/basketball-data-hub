// Varredura rápida de uma edição gerada: abre todas as rotas em 1440 e 390 px e acusa erro de JS, rota vazia ou rolagem lateral.
// Uso: NODE_PATH=$(npm root -g) node ops/ui/smoke.cjs <arquivo.html> [...]
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const b = await chromium.launch(); let bad = 0;
  for (const f of process.argv.slice(2)) {
    const url = 'file://' + path.resolve(f); const probs = [];
    for (const w of [1440, 390]) {
      const c = await b.newContext({ viewport: { width: w, height: 900 }, deviceScaleFactor: 1 }); const p = await c.newPage();
      p.on('pageerror', e => probs.push(`${w}: ${e.message}`));
      await p.goto(url); await p.waitForSelector('#main h1', { timeout: 15000 });
      const routes = await p.$$eval('#side a[href^="#"]', a => [...new Set(a.map(x => x.getAttribute('href')))]);
      const pl = await p.$$eval('.hgrid .hc', a => a.map(x => x.getAttribute('href')));
      for (const r of [...routes, ...pl, '#explorador', '#status']) {
        await p.evaluate(h => { location.hash = h }, r); await p.waitForTimeout(120);
        const o = await p.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, n: document.querySelector('#main').textContent.trim().length }));
        if (o.sw > o.cw + 1) probs.push(`${w} ${r}: rolagem lateral ${o.sw}>${o.cw}`);
        if (o.n < 40) probs.push(`${w} ${r}: rota vazia`);
      }
      await c.close();
    }
    console.log((probs.length ? 'FALHA ' : 'OK    ') + path.basename(f) + (probs.length ? '\n  ' + probs.join('\n  ') : ''));
    bad += probs.length;
  }
  await b.close(); process.exit(bad ? 1 : 0);
})();
