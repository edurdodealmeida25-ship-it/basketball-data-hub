// Conferência da página Motor BDH renderizada em navegador real (Chromium/Playwright).
// Uso: node ops/ui/motor_check.cjs <BDH_..._MOTOR_....html> [mais páginas...]  → JSON com o resultado; sai com código 1 se algo falhar.
const { chromium } = require('playwright');
const path = require('path');
const SECS = ["Contexto esportivo","Identidade","Interação entre as equipes","Roteiro provável","Minutos, rotações e oportunidades",
  "Projeções e probabilidades","Inteligência de mercado","Oportunidades identificadas","Fundamentação das seleções","Riscos e ressalvas"];
(async () => {
  const b = await chromium.launch(); let bad = 0; const out = [];
  for (const f of process.argv.slice(2)) {
    const p = await b.newPage({ viewport: { width: 1280, height: 900 } });
    const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errs.push(m.text()); });
    await p.route(/espncdn\.com/, r => r.abort());   // escudos: recurso externo opcional; a página tem a sigla como alternativa
    await p.goto('file://' + path.resolve(f)); await p.waitForTimeout(2500);
    const r = await p.evaluate((SECS) => {
      const games = window.BDH_D ? window.BDH_D.games : [];
      const panes = games.map(g => {
        const el = document.getElementById('g-' + g.id); if (!el) return { id: g.id, ok: false, motivo: 'sem guia' };
        const hs = [...el.querySelectorAll('.mb-s > h2')].map(h => h.textContent.replace(/^\d+/, '').trim());
        const txt = el.textContent;
        // seleções da edição presentes na seção 8 com a mesma linha e chance
        const s8 = el.querySelector('#g-' + g.id + '-s8'); const s8t = s8 ? s8.textContent : '';
        const picks = (g.picks || []).every(pk => s8t.includes(pk.n) && s8t.includes(pk.prob + '%'));
        return { id: g.id, secoes: hs.length, ordem: JSON.stringify(hs) === JSON.stringify(SECS), picks, n_picks: (g.picks||[]).length,
                 aviso: /não está validada|não validada/.test((el.querySelector('#g-' + g.id + '-s10') || {}).textContent || ''),
                 sem_lixo: !/undefined|NaN|\[object Object\]/.test(txt) };
      });
      // visão geral: tabela consolidada com todas as seleções da edição e a mesma chance
      const ov = document.querySelector('[data-view="visao"]'); const ovt = ov ? ov.textContent : '';
      const ov_ok = games.every(g => (g.picks || []).every(pk => ovt.includes(pk.n) && ovt.includes(pk.prob + '%')));
      const body = document.querySelector('#mb-app').innerText + [...document.querySelectorAll('.mb-view')].map(v => v.textContent).join(' ');
      return { titulo: document.title, guias: panes, nomes_antigos: (body.match(/\bV7\.1\b|\bV3\b|INTEL-1\.\d/g) || []).length,
               lixo_global: (body.match(/undefined|NaN|\[object Object\]/g) || []).length,
               aviso_global: /não validada/.test(body), sem_analise: !!document.querySelector('.mb-aviso'), visao_geral: ov_ok };
    }, SECS);
    r.arquivo = path.basename(f); r.erros = errs;
    r.ok = r.titulo === 'Motor BDH' && r.visao_geral && r.nomes_antigos === 0 && r.lixo_global === 0 && r.aviso_global && !errs.length &&
           r.guias.length > 0 && r.guias.every(g => g.secoes === 10 && g.ordem && g.picks && g.aviso && g.sem_lixo);
    if (!r.ok) bad++; out.push(r); await p.close();
  }
  console.log(JSON.stringify(out, null, 1)); await b.close(); process.exit(bad ? 1 : 0);
})();
