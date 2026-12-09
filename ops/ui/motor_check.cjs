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
    await p.route(/cdn\.nba\.com|espncdn/, r => r.abort());   // escudos: recurso externo opcional; sem ele a página mostra o monograma nas cores da equipe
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
        // regressão (auditoria ChatGPT 09/12): a defesa exibida tem de ser a do ADVERSÁRIO.
        // Na seção 2, "Defesa (pontos cedidos por 100)" traz o valor de cada equipe; na seção 3, o bloco de quem ataca
        // precisa mostrar, em Pontos, o "por 100 posses" da defesa adversária (data-def).
        const idt = [...el.querySelectorAll('#g-' + g.id + '-s2 tbody tr')].find(r => /Defesa \(pontos cedidos/.test(r.cells[0].textContent));
        const drtg = idt ? { [g.away]: idt.cells[1].textContent.trim(), [g.home]: idt.cells[3].textContent.trim() } : null;
        const defs = [...el.querySelectorAll('#g-' + g.id + '-s3 [data-att]')].map(b => {
          const pr = [...b.querySelectorAll('tbody tr')].find(r => /Pontos/.test(r.cells[0].textContent));
          return !drtg || !pr ? null : pr.cells[1].textContent.includes(drtg[b.dataset.def] + ' por 100 posses'); }).filter(v => v !== null);
        const defesa_ok = defs.every(Boolean);
        return { id: g.id, secoes: hs.length, ordem: JSON.stringify(hs) === JSON.stringify(SECS), picks, n_picks: (g.picks||[]).length,
                 aviso: /não está validada|não validada/.test((el.querySelector('#g-' + g.id + '-s10') || {}).textContent || ''),
                 sem_lixo: !/undefined|NaN|\[object Object\]/.test(txt), defesa_ok, defesa_conferida: defs.length };
      });
      // visão geral: tabela consolidada com todas as seleções da edição e a mesma chance
      const ov = document.querySelector('[data-view="visao"]'); const ovt = ov ? ov.textContent : '';
      const ov_ok = games.every(g => (g.picks || []).every(pk => ovt.includes(pk.n) && ovt.includes(pk.prob + '%')));
      const body = document.querySelector('#mb-app').innerText + [...document.querySelectorAll('.mb-view')].map(v => v.textContent).join(' ');
      return { titulo: document.title, guias: panes, nomes_antigos: (body.match(/\bV7\.1\b|\bV3\b|INTEL-1\.\d/g) || []).length,
               lixo_global: (body.match(/undefined|NaN|\[object Object\]/g) || []).length,
               aviso_global: /não validada/.test(body), sem_analise: !!document.querySelector('.mb-aviso'), visao_geral: ov_ok };
    }, SECS);
    r.fichas = await p.evaluate(() => {
      const out = [];
      document.querySelectorAll('.mb-view[data-view^="jogo-"] table.mb-sel tr.mb-x').forEach(tr => {
        tr.click(); const dx = tr.nextElementSibling; const dp = dx && dx.querySelector('[data-defp]');
        if (dp) { const gv = tr.closest('.mb-gv'); const blk = gv.querySelector(`[data-att][data-def="${dp.dataset.defp}"]`);
          const lab = { pts: 'Pontos', reb: 'Rebotes', ast: 'Assistências', fg3m: 'Cestas de 3' }[dp.dataset.m];
          const row = blk && [...blk.querySelectorAll('tbody tr')].find(r => r.cells[0].textContent.trim() === lab);
          const first = dp.querySelector('tbody tr td:nth-child(2)');
          out.push(!!(row && first && row.cells[1].textContent.replace(/\s+/g, ' ').includes(first.textContent.split(/\s{2,}|liga|real|calend/)[0].replace(/\s+/g, ' ').trim().slice(0, 18)))); }
        tr.click(); });
      return { conferidas: out.length, ok: out.length > 0 || !document.querySelector('.mb-view[data-view^="jogo-"] table.mb-sel tr.mb-x') ? out.every(Boolean) : false }; });
    // regressão (ChatGPT 09/12): no gráfico histórico, barras e tracejado usam a mesma escala vertical
    r.escala = await p.evaluate(() => {
      const tr = document.querySelector('.mb-view[data-view="visao"] table.mb-sel tr.mb-x'); if (!tr) return { conferidas: 0, ok: true };
      document.querySelector('.mb-view[data-view="visao"]').classList.add('on'); tr.click();
      const res = [];
      tr.nextElementSibling.querySelectorAll('.mb-l10').forEach(c => { const ln = c.querySelector('.mb-ln'); if (!ln) return;
        const pw = c.closest('.mb-pw'); const was = pw && pw.classList.contains('on'); if (pw) pw.classList.add('on');
        const box = c.getBoundingClientRect(), bw = parseFloat(getComputedStyle(c).borderBottomWidth) || 0, base = box.bottom - bw;
        const ref = parseFloat(String(ln.title).replace(/.* /, '').replace(',', '.')), yl = base - ln.getBoundingClientRect().top;
        c.querySelectorAll('.mb-col').forEach(col => { const v = parseFloat(String(col.title).split(' · ').pop().replace(',', '.')); const i = col.querySelector('i');
          if (!(v > 0) || !(ref > 0)) return; const h = i.getBoundingClientRect().height; if (h <= 2.5) return;
          res.push(Math.abs(h / v - yl / ref) * ref <= 1.5); });
        if (pw && !was) pw.classList.remove('on'); });
      tr.click(); return { conferidas: res.length, ok: res.length > 0 && res.every(Boolean) }; });
    r.arquivo = path.basename(f); r.erros = errs;
    r.ok = r.titulo === 'Motor BDH' && r.visao_geral && r.fichas.ok && r.escala.ok && r.nomes_antigos === 0 && r.lixo_global === 0 && r.aviso_global && !errs.length &&
           r.guias.length > 0 && r.guias.every(g => g.secoes === 10 && g.ordem && g.picks && g.aviso && g.sem_lixo && g.defesa_ok);
    if (!r.ok) bad++; out.push(r); await p.close();
  }
  console.log(JSON.stringify(out, null, 1)); await b.close(); process.exit(bad ? 1 : 0);
})();
