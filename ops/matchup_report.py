"""BDH — página visual da rodada com as perguntas do confronto (ritmo, concessão por posição/função, forma,
defesas parecidas, varia × sobrepõe). Leitura descritiva sobre a base anterior à rodada; não altera projeções nem registros.

Uso: python ops/matchup_report.py --players P --teams T --rec-dir <registro prospectivo> --out <pasta> [--rosters espn.csv]
"""
import argparse
import ast
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import matchup as M  # noqa: E402

SP = ZoneInfo("America/Sao_Paulo")
ABBR = dict(zip(range(1610612737, 1610612767),
                "ATL BOS CLE NOP CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHX POR SAC SAS OKC TOR UTA MEM WAS DET CHA".split()))

PAGE = r"""<title>BDH __DATE__ Confronto</title><meta name='claude:viewport-fit-sides' content='cover'>
<style>
/* VOICE work
   IDEA folha de scout de comissão técnica: cada jogo é uma ficha com o ritmo, o mapa de calor da defesa e os jogadores
   PICTURE mapa de calor de concessão (% do normal) por posição/função, lado a lado para as duas defesas
   COLOUR branco, tinta quase preta, divergente azul (segura) ↔ vermelho (cede) com cinza no 100%, verde-escuro de cabeçalho
   TYPE system sans, números proporcionais; tabular só nas grades
   LAYOUT ficha: título+abas, ritmo, dois mapas lado a lado (empilham <720px), jogadores em duas colunas (empilham) */
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#191919);--plane:light-dark(#f6f7f6,#0f1110);--ink:light-dark(#191919,#efefef);--mut:light-dark(#666666,#9c9c9c);--grid:light-dark(#e7e7e7,#303030);--axis:light-dark(#c2c2c2,#474747);--top:#00463c;--s1:light-dark(#257de0,#338ced);--b3:#1b64be;--b2:#6aabf1;--b1:#b6d5f8;--n0:light-dark(#efefef,#383838);--r1:#f6c3c0;--r2:#ef8a84;--r3:#c92f31;--warn:light-dark(#8a5a00,#f0c065)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--plane);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;overflow-x:clip}
.pad{padding-left:max(4vw,16px,env(safe-area-inset-left,0px));padding-right:max(4vw,16px,env(safe-area-inset-right,0px))}
header{background:var(--top);color:#fff;margin-top:calc(-1*env(safe-area-inset-top,0px));padding-top:calc(env(safe-area-inset-top,0px) + 18px);padding-bottom:14px}
header h1{font-size:clamp(1.5rem,4vw,2.1rem);line-height:1.1;margin:0;letter-spacing:-.02em}
header p{margin:6px 0 0;opacity:.85;font-size:13px}
.jump{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}.jump a{color:#fff;border:1px solid #ffffff55;border-radius:99px;padding:3px 10px;font-size:13px;text-decoration:none;white-space:nowrap}
main{max-width:1180px;margin:0 auto;padding-block:14px 30px}
.key{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;font-size:13px;color:var(--mut);margin:4px 0 12px}
.sw{display:inline-flex;gap:2px;vertical-align:middle}.sw i{width:18px;height:12px;border-radius:2px;display:inline-block}
.game{background:var(--bg);border-radius:14px;padding:14px 16px 16px;margin:0 0 16px;box-shadow:0 0 0 1px var(--grid)}
.gh{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px}.gh h2{margin:0;font-size:1.45rem;letter-spacing:-.02em}.gh .t{color:var(--mut);font-size:14px}
.tabs{margin-left:auto;display:flex;border:1px solid var(--axis);border-radius:9px;overflow:hidden}
.tabs button{font:600 13px system-ui,sans-serif;border:0;background:transparent;color:var(--ink);padding:7px 11px;cursor:pointer;min-width:44px}
.tabs button[aria-pressed=true]{background:var(--ink);color:var(--bg)}
.blk{margin-top:14px}.bh{display:flex;align-items:center;gap:8px;font-weight:700;font-size:14px;margin-bottom:6px}
.badge{font-size:11px;font-weight:600;border-radius:99px;padding:1px 8px;border:1px solid var(--axis);color:var(--mut)}
.badge.ok{border-color:var(--s1);color:var(--s1)}
.pace{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:4px 10px;align-items:center;font-size:13px}
.track{position:relative;height:22px}.track .ln{position:absolute;top:50%;left:0;right:0;height:1px;background:var(--grid)}
.track .lg{position:absolute;top:2px;bottom:2px;width:2px;background:var(--axis)}
.track .dot{position:absolute;top:50%;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;background:var(--s1);box-shadow:0 0 0 2px var(--bg)}
.track .gm{position:absolute;top:50%;width:12px;height:12px;margin:-6px 0 0 -6px;transform:rotate(45deg);background:var(--ink)}
.num{font-variant-numeric:tabular-nums;white-space:nowrap}.mut{color:var(--mut)}
.heat{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:12px}
.hm table{border-collapse:separate;border-spacing:2px;width:100%;font-size:13px}
.hm th{font-weight:600;color:var(--mut);font-size:12px;padding:2px 4px;text-align:center}.hm th.rl{text-align:left}
.hm td{text-align:center;border-radius:4px;padding:5px 2px;font-variant-numeric:tabular-nums;cursor:default}
.hm td.rl{text-align:left;background:none;white-space:nowrap;font-weight:600;padding-left:0}
.hm tr.func td:not(.rl){opacity:.5}.hm tr.func td.rl{color:var(--mut);font-weight:400}
.hm tr.sep td{padding:0;height:4px}
.hm caption{text-align:left;font-weight:700;font-size:13px;padding-bottom:2px}
.pl-wrap{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:10px 18px}
.pl{border-top:1px solid var(--grid);padding:9px 0 6px}
.pn{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 8px}.pn b{font-size:15px}.chip{font-size:11.5px;color:var(--mut);border:1px solid var(--grid);border-radius:99px;padding:0 7px;white-space:nowrap}
.chip.d{color:var(--warn);border-color:var(--warn)}.chip.o{color:var(--ink);font-weight:600;border:0;border-radius:4px}
.viz{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.3fr) minmax(0,1fr);gap:10px;margin-top:6px;align-items:end}
.cap{font-size:11.5px;color:var(--mut);margin-bottom:2px;white-space:nowrap}
.form .big{font-size:20px;font-weight:700;letter-spacing:-.01em}.form .ar{font-size:13px}
.drv{font-size:11.5px;font-weight:600;border-radius:4px;padding:0 5px;background:var(--n0);white-space:nowrap}
.drv.efic{background:color-mix(in srgb,var(--warn) 22%,transparent);color:var(--warn)}
.strip,.gauge{position:relative;height:22px}.strip .ln{position:absolute;left:0;right:0;top:50%;height:1px;background:var(--grid)}
.sd{position:absolute;top:50%;width:9px;height:9px;margin:-4.5px 0 0 -4.5px;border-radius:50%;background:var(--s1);box-shadow:0 0 0 1.5px var(--bg);opacity:.85}
.av{position:absolute;top:2px;bottom:2px;width:2px;margin-left:-1px;background:var(--ink)}
.gauge .bar{position:absolute;left:0;right:0;top:8px;height:6px;border-radius:3px;background:var(--n0)}
.lgm{position:absolute;top:0;width:0;height:0;margin-left:-4px;border:4px solid transparent;border-top:6px solid var(--mut)}
.gd{position:absolute;top:50%;width:11px;height:11px;margin:-5.5px 0 0 -5.5px;border-radius:50%;background:var(--mut);box-shadow:0 0 0 2px var(--bg)}.gd.k{background:var(--ink)}
.ax{display:flex;justify-content:space-between;font-size:11px;color:var(--mut)}
.form .ar{display:block}
.tl{font-size:11.5px;font-weight:600;white-space:nowrap}
.tip{position:fixed;z-index:9;pointer-events:none;background:var(--ink);color:var(--bg);font-size:12px;padding:5px 8px;border-radius:6px;max-width:260px;display:none}
details.how{background:var(--bg);border-radius:12px;padding:10px 14px;margin-bottom:12px;box-shadow:0 0 0 1px var(--grid);font-size:13.5px}
details.how summary{cursor:pointer;font-weight:600}details.how li{margin:3px 0}
footer{font-size:12px;color:var(--mut);padding-bottom:24px}
@media(max-width:560px){.viz{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.viz .form{grid-column:1/-1;display:flex;gap:10px;align-items:baseline}.gh h2{font-size:1.25rem}.tabs{margin-left:0}}
</style>
<header class="pad"><h1>NBA __DDMM__ · Confronto</h1><p>__NG__ jogos · base até __HIST__ · gerado __GEN__ (Brasília)</p><nav class="jump">__JUMP__</nav></header>
<main class="pad">
<div class="key"><span><span class="sw"><i style="background:var(--b3)"></i><i style="background:var(--b2)"></i><i style="background:var(--b1)"></i><i style="background:var(--n0)"></i><i style="background:var(--r1)"></i><i style="background:var(--r2)"></i><i style="background:var(--r3)"></i></span> segura ← 100% → cede</span><span>números = % do normal do adversário</span><span>esmaecido = sinal fraco</span></div>
<details class="how"><summary>Como ler · confiabilidade</summary><ul>
<li><b>Ritmo</b>: posses por jogo. ◆ = ritmo esperado do jogo; traço cinza = média da liga.</li>
<li><b>Defesa</b>: o que os adversários renderam contra ela, em % do que cada um costuma fazer por minuto (100 = normal). Linhas: Geral, posição listada (G/F/C, ESPN) e função estatística (proxy). <b>Estável</b>: geral (0,6–0,8 entre metades da temporada). <b>Moderado</b>: posição (0,14–0,45). <b>Fraco</b>: função (0,05–0,19), por isso esmaecida.</li>
<li><b>Forma</b>: L5 contra a temporada; a etiqueta diz o que puxou a variação (minutos, volume ou aproveitamento; aproveitamento tende a regredir).</li>
<li><b>Defesas parecidas</b>: cada ponto é um jogo contra adversário de perfil parecido ao de hoje na métrica (perfil medido só com dados anteriores àquele jogo); traço = média dele na temporada. Retrato: não previu o jogo seguinte nos testes.</li>
<li><b>Varia × sobrepõe</b>: diferença do jogador entre defesas fracas e fortes, em pontos percentuais; ▼ = jogador típico. Não se repete entre metades da temporada, então quase todos ficam “padrão”.</li>
<li>Nada aqui muda as projeções V3/V7.1. Passe o dedo/mouse nos números e pontos para ver amostra e datas.</li></ul></details>
<div id="games"></div>
<footer>Leitura descritiva do BDH, independente de linhas de casas. Posições: ESPN (G/F/C), casadas por nome único: __POSCOV__. Motor __ENGINE__ · registro __RUN__.</footer>
</main><div class="tip" id="tip"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
{
const D = JSON.parse(document.getElementById('data').textContent);
const MET = [['pts','PTS'],['reb','REB'],['ast','AST'],['fg3m','3PM']];
const ML = {pts:'pontos',reb:'rebotes',ast:'assistências',fg3m:'cestas de 3'};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (x, d=1) => x == null ? '—' : Number(x).toFixed(d).replace('.', ',');
const pc = x => x == null ? '—' : Math.round(100 * x);
function heatColor(r){
  if (r == null) return ['transparent','var(--mut)'];
  const v = 100 * r;
  if (v <= 85) return ['var(--b3)','#fff'];
  if (v <= 90) return ['var(--b2)','#0b0b0b'];
  if (v <= 95) return ['var(--b1)','#0b0b0b'];
  if (v < 105) return ['var(--n0)','var(--ink)'];
  if (v < 110) return ['var(--r1)','#0b0b0b'];
  if (v < 115) return ['var(--r2)','#0b0b0b'];
  return ['var(--r3)','#fff'];
}
function paceBlock(g){
  const P = g.pace, vals = [P.lg, P.exp, ...P.teams.map(t => t.season), ...P.teams.map(t => t.l10)].filter(v => v != null);
  const lo = Math.floor(Math.min(...vals) - 1.5), hi = Math.ceil(Math.max(...vals) + 1.5);
  const X = v => (100 * (v - lo) / (hi - lo)).toFixed(2) + '%';
  const row = (lab, v, cls, tip, right) => `<span class="num"><b>${esc(lab)}</b></span><div class="track"><div class="ln"></div><div class="lg" style="left:${X(P.lg)}"></div><div class="${cls}" style="left:${X(v)}" data-tip="${esc(tip)}"></div></div><span class="num mut">${right}</span>`;
  let h = P.teams.map(t => row(t.ab, t.season, 'dot', `${t.ab}: ${fmt(t.season)} posses/jogo na temporada (${t.rank}º de 30) · L10 ${fmt(t.l10)}`, `${fmt(t.season)} · ${t.rank}º`)).join('');
  h += row('Jogo', P.exp, 'gm', `Ritmo esperado: ${fmt(P.exp)} posses (liga ${fmt(P.lg)})`, `${fmt(P.exp)}`);
  const warn = P.teams.filter(t => Math.abs(t.rk_pa - t.rk_drtg) >= 8).map(t => `${t.ab}: ${t.rk_pa}º em pontos cedidos/jogo, ${t.rk_drtg}º por posse`);
  return `<div class="blk"><div class="bh">Ritmo <span class="badge ok">estável</span><span class="mut" style="font-weight:400;font-size:12px">liga ${fmt(P.lg)} · escala ${lo}–${hi}</span></div><div class="pace">${h}</div>${warn.length ? `<div class="mut" style="font-size:12px;margin-top:4px">⚠ ritmo ≠ defesa — ${esc(warn.join(' · '))}</div>` : ''}</div>`;
}
function heatBlock(g){
  const one = ab => {
    const rows = g.conc[ab] || [];
    let last = null, body = '';
    for (const r of rows){
      if (last && last !== r.kind) body += `<tr class="sep"><td colspan="5"></td></tr>`;
      last = r.kind;
      const lab = r.kind === 'pos' ? ({G:'Armadores (G)',F:'Alas (F)',C:'Pivôs (C)'}[r.label] || r.label) : r.label;
      body += `<tr class="${r.kind}"><td class="rl">${esc(lab)}</td>` + MET.map(([m]) => {
        const c = r.cells[m]; const [bg, fg] = heatColor(c[0]);
        return `<td style="background:${bg};color:${fg}" data-tip="${esc(`Defesa ${ab} · ${lab} · ${ML[m]}: ${pc(c[0])}% do normal · ${c[1]}º de 30 que mais cede · ${c[2]} atuações`)}">${pc(c[0])}</td>`;
      }).join('') + `</tr>`;
    }
    return `<div class="hm"><table><caption>Defesa ${esc(ab)} cede</caption><thead><tr><th class="rl"></th>${MET.map(([,l]) => `<th>${l}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>`;
  };
  return `<div class="blk"><div class="bh">O que cada defesa cede <span class="badge ok">geral: estável</span><span class="badge">posição: moderado</span><span class="badge">função: fraco</span></div><div class="heat">${one(g.away)}${one(g.home)}</div></div>`;
}
function simStrip(p, m){
  const s = p.m[m].sim, f = p.m[m].form;
  if (!s || s.n < 4) return `<div class="cap">Defesas parecidas</div><div class="mut" style="font-size:12px">menos de 4 jogos</div>`;
  const avg = f ? f.season : null, vals = s.g.map(x => x[3]);
  const mx = Math.max(4, ...vals, (avg || 0) * 1.6);
  const X = v => (3 + 94 * v / mx).toFixed(2) + '%';
  const dots = s.g.map(x => `<i class="sd" style="left:${X(x[3])}" data-tip="${esc(`${x[0]} vs ${x[1]} · ${x[2]} min · ${x[3]} ${ML[m]} (esperado ${fmt(x[4])})`)}"></i>`).join('');
  const tick = avg != null ? `<i class="av" style="left:${X(avg)}" data-tip="${esc(`Média na temporada: ${fmt(avg)}`)}"></i>` : '';
  return `<div class="cap">Defesas parecidas · ${s.n} j · <b style="color:var(--ink)">${pc(s.ratio)}%</b></div><div class="strip"><div class="ln"></div>${tick}${dots}</div><div class="ax"><span>0</span><span>${fmt(mx,0)}</span></div>`;
}
function gauge(p, m){
  const s = p.m[m].sens;
  if (s.rs == null) return `<div class="cap">Varia × sobrepõe</div><div class="mut" style="font-size:12px">amostra curta</div>`;
  const sp = 100 * (s.rw - s.rs), lg = 100 * (s.lg_w - s.lg_s), R = 40;
  const X = v => (4 + 92 * (Math.max(-R, Math.min(R, v)) + R) / (2 * R)).toFixed(2) + '%';
  const word = s.label === 'varia mais que o típico' ? 'varia' : s.label.startsWith('mantém') ? 'sobrepõe' : 'padrão';
  return `<div class="cap">Varia × sobrepõe · <span class="tl" style="color:${word === 'padrão' ? 'var(--mut)' : 'var(--ink)'}">${word}</span></div><div class="gauge"><div class="bar"></div><i class="lgm" style="left:${X(lg)}" data-tip="${esc(`Jogador típico: ${fmt(lg,0)} p.p. entre defesas fracas e fortes`)}"></i><i class="gd ${word === 'padrão' ? '' : 'k'}" style="left:${X(sp)}" data-tip="${esc(`Vs defesas fortes ${pc(s.rs)}% do normal (${s.ns} j) · vs fracas ${pc(s.rw)}% (${s.nw} j) · diferença ${fmt(sp,0)} p.p. · típico ${fmt(lg,0)} p.p.`)}"></i></div><div class="ax"><span>sobrepõe</span><span>varia</span></div>`;
}
function formBox(p, m){
  const f = p.m[m].form;
  if (!f) return `<div class="form"><div class="cap">Forma L5</div>—</div>`;
  const d = f.delta || 0, ar = Math.abs(d) < 0.05 ? '·' : d > 0 ? '▲' : '▼';
  const drv = f.driver ? `<span class="drv ${f.driver}" data-tip="${esc(`Variação ${fmt(d)}: minutos ${fmt(f.parts[0])}, volume ${fmt(f.parts[1])}, aproveitamento ${fmt(f.parts[2])}`)}">${{min:'por minutos',vol:(m === 'pts' || m === 'fg3m') ? 'por volume' : 'por taxa/min',efic:'por aproveitamento'}[f.driver]}</span>` : `<span class="drv">estável</span>`;
  return `<div class="form"><div class="cap">Forma L5 · ${ML[m]}</div><div><span class="big">${fmt(f.l5)}</span> <span class="ar mut">${ar} temp ${fmt(f.season)}</span></div><div>${drv}</div></div>`;
}
function oppChip(p, m, opp){
  const o = p.m[m].opp_pos;
  if (!o || o[1] < 20 || Math.abs(o[0] - 1) < 0.06) return '';
  const [bg, fg] = heatColor(o[0]);
  return `<span class="chip o" style="background:${bg};color:${fg}" data-tip="${esc(`${opp} cede ${pc(o[0])}% do normal em ${ML[m]} a ${p.pos} (${o[1]} atuações)`)}">${esc(opp)} → ${esc(p.pos)} ${pc(o[0])}%</span>`;
}
function players(g, m){
  return `<div class="blk"><div class="bh">Jogadores · ${ML[m]}</div><div class="pl-wrap">` + [g.away, g.home].map(ab => {
    const opp = ab === g.away ? g.home : g.away;
    const ps = g.players.filter(p => p.team === ab);
    return `<div><div class="mut" style="font-size:12px;font-weight:700">${esc(ab)}</div>` + (ps.map(p => `<div class="pl"><div class="pn"><b>${esc(p.name)}</b><span class="chip">${esc(p.role)}${p.pos ? ' · ' + esc(p.pos) : ''}</span>${p.doubt ? '<span class="chip d">em dúvida</span>' : ''}${oppChip(p, m, opp)}<span class="mut" style="font-size:11.5px">${fmt(p.min5,0)} min L5</span></div><div class="viz">${formBox(p, m)}<div>${simStrip(p, m)}</div><div>${gauge(p, m)}</div></div></div>`).join('') || '<div class="mut" style="font-size:12px">sem jogadores com 18+ min</div>') + `</div>`;
  }).join('') + `</div></div>`;
}
const root = document.getElementById('games');
root.innerHTML = D.games.map((g, i) => `<section class="game" id="g${i}"><div class="gh"><h2>${esc(g.away)} @ ${esc(g.home)}</h2><span class="t">${esc(g.tip)}</span><div class="tabs" role="group">${MET.map(([m, l], j) => `<button data-g="${i}" data-m="${m}" aria-pressed="${j === 0}">${l}</button>`).join('')}</div></div>${paceBlock(g)}${heatBlock(g)}<div class="pls">${players(g, 'pts')}</div></section>`).join('');
root.addEventListener('click', e => {
  const b = e.target.closest('.tabs button'); if (!b) return;
  const sec = b.closest('.game'), g = D.games[+b.dataset.g];
  sec.querySelectorAll('.tabs button').forEach(x => x.setAttribute('aria-pressed', x === b));
  sec.querySelector('.pls').innerHTML = players(g, b.dataset.m);
});
const tip = document.getElementById('tip');
document.addEventListener('pointerover', e => {
  const t = e.target.closest('[data-tip]');
  const txt = t ? t.dataset.tip : null;
  if (!txt) { tip.style.display = 'none'; return; }
  tip.textContent = txt; tip.style.display = 'block';
});
document.addEventListener('pointermove', e => { if (tip.style.display === 'block'){ const x = Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8); tip.style.left = x + 'px'; tip.style.top = (e.clientY + 14) + 'px'; } });
}
</script>"""


def load_names():
    import requests
    try:
        r = requests.get("https://raw.githubusercontent.com/swar/nba_api/master/src/nba_api/stats/library/data.py", timeout=30)
        r.raise_for_status()
        for node in ast.parse(r.text).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "players" for t in node.targets):
                return {int(x[0]): f"{x[2]} {x[1]}" for x in ast.literal_eval(node.value)}
    except Exception as e:  # noqa: BLE001
        print("::warning::registro de nomes indisponível:", repr(e))
    return {}


def build_page(mx, fx, proj, meta, now):
    fx = fx.sort_values("start_utc")
    games, fails = [], []
    for g in fx.itertuples():
        home, away = int(g.home_team_id), int(g.away_team_id)
        pr = proj[proj.game_id == g.game_id].copy()
        pr["v3_min"] = pr.v3_min.astype(float)
        pr = pr.sort_values("v3_min", ascending=False)
        players = [(int(r.player_id), int(r.team_id), str(r.status).lower() if pd.notna(r.status) else "unverified") for r in pr.itertuples()]
        try:
            G = M.game_data(mx, home, away, players, ABBR)
        except Exception as e:  # noqa: BLE001 — falha visível, nunca silenciosa
            fails.append(g.game_id)
            print("::error::", g.game_id, repr(e))
            continue
        G["tip"] = f"{g.start_utc.tz_convert(SP):%H:%M}"
        games.append(G)
    data = json.dumps(dict(games=games), ensure_ascii=False).replace("</", "<\\/")
    jump = "".join(f"<a href='#g{i}'>{G['away']}@{G['home']} {G['tip']}</a>" for i, G in enumerate(games))
    rep = {"__DATE__": meta["target_date"], "__DDMM__": f"{pd.Timestamp(meta['target_date']):%d/%m}", "__NG__": str(len(games)),
           "__HIST__": M._e(mx.hist_max), "__GEN__": f"{now.tz_convert(SP):%d/%m %H:%M}", "__JUMP__": jump,
           "__POSCOV__": f"{mx.pos_cov.get('matched', 0)} de {mx.pos_cov.get('roster', 0)}", "__ENGINE__": M._e(str(meta.get("git_sha"))[:7]),
           "__RUN__": M._e(meta.get("run_id")), "__DATA__": data}
    page = PAGE
    for k, v in rep.items():
        page = page.replace(k, v)
    return page, fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--rec-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--rosters", help="CSV team,name,pos (ESPN); sem ele, busca na ESPN")
    ap.add_argument("--all-games", action="store_true", help="inclui jogos já iniciados (só para revisão)")
    ap.add_argument("--window-min", type=int, default=0, help="só jogos que começam nos próximos N minutos (0 = todos)")
    ap.add_argument("--mode", default="PRELIMINAR")
    z = ap.parse_args()
    rec = Path(z.rec_dir)
    meta = json.loads((rec / "manifest.json").read_text())
    proj = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str})
    fx = pd.read_csv(rec / "fixtures.csv", dtype={"game_id": str})
    fx["start_utc"] = pd.to_datetime(fx.start_utc, utc=True)
    now = pd.Timestamp.now(tz="UTC")
    if not z.all_games:
        fx = fx[fx.start_utc > now]
    if z.window_min:
        fx = fx[fx.start_utc <= now + pd.Timedelta(minutes=z.window_min)]
    if fx.empty:
        print(json.dumps(dict(games=0, note="nenhum jogo na janela")))
        return
    names = load_names()
    if z.rosters:
        ros, errs = pd.read_csv(z.rosters), []
    else:
        ros, errs = M.fetch_espn_rosters()
    if errs:
        print("::warning::ESPN rosters:", errs[:3])
    mx = M.Matchup(pd.read_parquet(z.players), pd.read_parquet(z.teams), meta["target_date"], names, ros)
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    path = out / f"BDH_{meta['target_date']}_{z.mode}_CONFRONTO_{now:%Y%m%dT%H%M%SZ}.html"
    page, fails = build_page(mx, fx, proj, meta, now)
    path.write_text(page, encoding="utf-8")
    print(json.dumps(dict(file=str(path), games=len(fx), failures=fails, positions=mx.pos_cov)))
    if fails:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
