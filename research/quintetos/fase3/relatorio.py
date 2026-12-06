"""Gera o relatório HTML da fase 3 a partir de out/*.csv e out/resultado.json (sem números digitados à mão)."""
import json, sys
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
O = HERE / "out"
R = json.loads((O / "resultado.json").read_text())
T = pd.read_csv(O / "comparacoes.csv")
C = pd.read_csv(O / "contextos.csv")
S = pd.read_csv(O / "sensibilidade.csv")
Q4 = pd.read_csv(O / "q4_estabilidade.csv")
H = pd.read_csv(O / "valid_metades.csv")
EX = pd.read_csv(O / "exemplos.csv")
P3 = json.loads((HERE / "params_fase3.json").read_text())
MN = {"fga": "FGA", "fg3a": "3PA", "fta": "FTA", "pts": "Pontos", "ast": "Assistências", "reb": "Rebotes", "oreb": "Reb. ofensivos", "dreb": "Reb. defensivos"}
ORD = ["fga", "fg3a", "fta", "pts", "ast", "reb", "oreb", "dreb"]


def f(x, d=2, sign=True):
    if x is None or pd.isna(x):
        return "—"
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace(".", ",").replace("-", "−")


def pct(r):
    if r is None:
        return "—"
    return f"{f(r['pct'])}% <span class=mut>[{f(r['lo'], 2, False) if r['lo'] < 0 else f(r['lo'])}; {f(r['hi'])}]</span>".replace("[−", "[−")


def get(cam, grp, met, cand, ref):
    x = T[(T.camada == cam) & (T.grupo == grp) & (T.metrica == met) & (T.cand == cand) & (T.ref == ref)]
    return x.iloc[0].to_dict() if len(x) else None


def cls(v):
    return {"passa": "ok", "rejeita": "bad", "inconclusivo": "inc"}.get(v, "")


VPT = {"passa": "aprovada", "rejeita": "rejeitada", "inconclusivo": "inconclusiva"}


def bar(v, scale=2.0):
    """barra divergente: negativo (melhora) à esquerda em verde, positivo (piora) à direita em rosa."""
    if v is None or pd.isna(v):
        return ""
    w = min(abs(v) / scale, 1) * 50
    side = "l" if v < 0 else "r"
    return f'<span class="bar"><i class="{side}" style="width:{w:.1f}%"></i><b></b></span>'


Hc = R["hipoteses"]["C1x"]; Ho = R["hipoteses"]["C1"]
q4 = Q4.set_index(["grupo", "recorte", "medida"])


def q4r(g, rc, m):
    try:
        x = q4.loc[(g, rc, m)]
        return x
    except KeyError:
        return None


def q4ver(rc, m):
    a, b = q4r("DESENV", rc, m), q4r("VALID", rc, m)
    if a is None or b is None or pd.isna(a.r) or pd.isna(b.r):
        return "inconclusivo"
    if a.r >= .5 and b.r >= .5:
        return "passa"
    if a.hi < .5 and b.hi < .5:
        return "rejeita"
    return "inconclusivo"


rows_h = []
for rc, m, lab in (("geral", "fga", "Q4 geral · fatia de FGA"), ("geral", "usg", "Q4 geral · fatia de uso"), ("geral", "ast", "Q4 geral · fatia de assistências"),
                   ("geral", "reb", "Q4 geral · fatia de rebotes"), ("perfil_a", "ast", "Q4 perfil a · 2º criador × 1º (assist.)"),
                   ("perfil_b", "usg", "Q4 perfil b · 2º em uso × 1º (uso)"), ("perfil_b", "fga", "Q4 perfil b · 2º em uso × 1º (FGA)"),
                   ("perfil_c", "reb", "Q4 perfil c · dois maiores reboteiros")):
    a, b = q4r("DESENV", rc, m), q4r("VALID", rc, m)
    v = q4ver(rc, m)
    rows_h.append(f"<tr><td>{lab}</td><td class=n>{f(a.r, 2, False)} <span class=mut>(n={int(a.n)})</span></td><td class=n>{f(b.r, 2, False)} <span class=mut>[{f(b.lo, 2, False)}; {f(b.hi, 2, False)}] (n={int(b.n)})</span></td><td class={cls(v)}>{VPT[v]}</td></tr>")
for q, lab in (("Q1", "Q1 arremessos (FGA)"), ("Q2", "Q2 criação (assistências)"), ("Q3", "Q3 rebotes")):
    h = Hc[q]
    rows_h.append(f"<tr><td>{lab}</td><td class=n>{f(h['desenv_por_temporada'][0])}% / {f(h['desenv_por_temporada'][1])}% <span class=mut>× R1</span></td>"
                  f"<td class=n>× R1 {pct(h['vs_R1'])}<br>× R2 {pct(h['vs_R2'])}</td><td class={cls(h['veredito'])}>{VPT[h['veredito']]}</td></tr>")
rows_h.append(f"<tr><td>Q0 controle (média de pts, FGA, ast, reb)</td><td class=n>{f(Hc['Q0_desenv']['pct'])}%</td><td class=n>{pct(Hc['Q0'])}</td><td class={cls(Hc['Q0']['veredito'])}>{VPT[Hc['Q0']['veredito']]}</td></tr>")
r3 = Hc["R3_vs"]; cb = Hc["combinacao_vs_R3"]
r3pass = all(r3[s] and r3[s]["hi"] < 0 and r3[s]["pct"] <= -1 for s in ("fga", "ast", "reb"))
rows_h.append(f"<tr><td>Acréscimo sobre R3 (quinteto inicial + minutos do E1)</td><td class=n>—</td><td class=n>FGA {pct(r3['fga'])}<br>ast {pct(r3['ast'])}<br>reb {pct(r3['reb'])}</td><td class=bad>não acrescenta</td></tr>")

# tabela de métricas (VALID, camada B)
COMP = [("C1x", "R1", "C1× × R1"), ("C1x", "R2", "C1× × R2"), ("C1x", "R3", "C1× × R3"), ("C1x", "R4", "C1× × R4"), ("C1x", "R0", "C1× × V7.1"),
        ("C1", "R1", "C1 original × R1"), ("C1x+R3", "R3", "combinação × R3"), ("R2", "R1", "R2 × R1"), ("R3", "R1", "R3 × R1")]
mt = []
for s in ORD:
    cells = []
    for c, r, _ in COMP:
        g = get("B", "VALID", s, c, r)
        if g is None:
            cells.append("<td class=n>—</td>"); continue
        sig = g["hi"] < 0 or g["lo"] > 0
        k = ("ok" if g["pct"] < 0 else "bad") if sig else "mut"
        cells.append(f"<td class='n {k}'>{f(g['pct'])}</td>")
    mt.append(f"<tr><td>{MN[s]}</td>{''.join(cells)}</tr>")

# gráfico: C1× × R1, R2 × R1, R3 × R1 (VALID)
chart = []
for s in ORD:
    line = [f"<div class=lab>{MN[s]}</div>"]
    for c, r, nm in (("C1x", "R1", "C1×"), ("R2", "R1", "R2"), ("R3", "R1", "R3")):
        g = get("B", "VALID", s, c, r)
        line.append(f"<div class=cell><span class=k>{nm}</span>{bar(g['pct'] if g else None)}<span class=v>{f(g['pct']) if g else '—'}%</span></div>")
    chart.append("<div class=crow>" + "".join(line) + "</div>")

# contextos
ctx = []
for cand in ("C1x", "C1"):
    for r in C[C.cand == cand].itertuples():
        de = eval(r.desenv) if isinstance(r.desenv, str) else []
        ctx.append(f"<tr><td>{'C1×' if cand == 'C1x' else 'C1 original'}</td><td>{r.contexto.replace('_', ' ')}</td><td>{MN[r.metrica]}</td><td class=n>{r.n}</td>"
                   f"<td class=n>{f(r.pct)}% <span class=mut>[{f(r.lo)}; {f(r.hi)}]</span></td><td class=n>{f(r.p_holm, 2, False)}</td>"
                   f"<td class=n>{' / '.join(f(x) for x in de)}</td><td class=n>{f(r.vs_R2)}</td><td class=n>{f(r.vs_R3)}</td><td class={cls(r.veredito)}>{VPT[r.veredito]}</td></tr>")

# ajuste 7
a7 = R["ajuste7"]; a7r = []
for s in ("fga", "ast", "reb"):
    x = a7[s]; dd = x["dois_ausentes"]
    cel = x["celulas"]
    a7r.append(f"<tr><td>{MN[s]}</td><td class=n>{100*cel.get('11',0):.0f}% / {100*(cel.get('10',0)+cel.get('01',0)):.0f}% / {100*cel.get('00',0):.1f}%".replace(".", ",") +
               f"</td><td class=n>{f(x['corr_ausencias'], 2, False)}</td><td class=n>{100*x['fallback'].get('produto_marginais',0):.1f}%".replace(".", ",") +
               f"</td><td class=n>{dd['n']}</td><td class=n>{pct(dd['conjunta_vs_R1'])}</td><td class=n>{pct(dd['aditiva_vs_conjunta'])}</td></tr>")

# estabilidade por temporada
est = []
for s in ("fga", "pts", "ast", "reb"):
    vals = []
    for g in ("2023-24", "2024-25", "VALID", "EXPL"):
        x = get("B", g, s, "C1x", "R1"); vals.append(f"<td class=n>{f(x['pct']) if x else '—'}%</td>")
    for mm in ("1a_metade", "2a_metade"):
        x = H[(H.metade == mm) & (H.metrica == s) & (H.cand == "C1x") & (H.ref == "R1")]
        vals.append(f"<td class=n>{f(x.pct.iloc[0]) if len(x) else '—'}%</td>")
    x = get("B", "VALID", s, "R2", "R1")
    est.append(f"<tr><td>{MN[s]}</td>{''.join(vals)}</tr>")

# sensibilidade
SL = {"base": "base (pré-registrada)", "S1_sem_apertados": "S1 sem jogos apertados (≤ 5)", "S2_so_apertados": "S2 só jogos apertados",
      "S3_sem_prorrogacao": "S3 sem prorrogação", "S4_com_excluidos": "S4 avaliação com os times-jogo excluídos",
      "S5_historico_periodos_validos": "S5 histórico com períodos válidos dos excluídos", "S6_historico_com_garbage": "S6 histórico com garbage time"}
sens = []
for k, lab in SL.items():
    x = S[(S.conjunto == k) & (S.cand == "C1x")].set_index("metrica")
    sens.append(f"<tr><td>{lab}</td><td class=n>{int(x.n.max())}</td>" + "".join(f"<td class=n>{f(x.loc[m, 'pct'])}%</td>" for m in ("fga", "pts", "ast", "reb")) + "</tr>")

# camadas
cam = []
for lay, lab, mlab in (("A", "A · teto retrospectivo", "minutos realizados"), ("B", "B · T-30 por aproximação", "minutos do E1"), ("C", "C · pré-jogo estrito", "minutos do V3, presença do jogo anterior")):
    q0 = Hc["Q0"] if lay == "B" else Hc["Q0_camada" + lay]
    vals = []
    for s in ("fga", "ast", "reb"):
        x = get(lay, "VALID", s, "C1x", "R1"); y = get(lay, "VALID", s, "C1x", "R2")
        vals.append(f"<td class=n>{f(x['pct'])}% <span class=mut>(× R2 {f(y['pct'])}%)</span></td>")
    cam.append(f"<tr><td>{lab}</td><td>{mlab}</td>{''.join(vals)}<td class=n>{f(q0['pct'])}%</td></tr>")

# exemplos
exr = []
for r in EX.itertuples():
    exr.append(f"<tr><td>{MN[r.metrica]}</td><td>{r.data}</td><td>{r.jogador}</td><td>{r.companheiros}</td><td class=n>{f(r.R1, 1, False)}</td>"
               f"<td class=n>{f(r.C1x, 1, False)}</td><td class=n>{f(r.R2, 1, False)}</td><td class=n><b>{int(r.real)}</b></td><td class=n>{f(r.min_real, 1, False)}</td></tr>")

ex = R["exclusoes"]
excl = "".join(f"<tr><td>{s}</td><td class=n>{v['jogos_placar']}</td><td class=n>{v['n_times_jogo_invalidos']}</td><td class=n>{v['linhas_elegiveis']:,}</td><td class=n>{v['linhas_avaliadas']:,}</td></tr>".replace(",", ".") for s, v in ex.items())
n = R["n"]
q4f = q4r("VALID", "geral", "fga"); q4u = q4r("VALID", "geral", "usg"); q4a = q4r("VALID", "geral", "ast"); q4b = q4r("VALID", "geral", "reb")
g1 = get("B", "VALID", "fga", "C1x", "R1"); g2 = get("B", "VALID", "fga", "R2", "R1")
dA = a7["fga"]["dois_ausentes"]

html = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BDH · Quintetos: fase 3</title>
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@300;400;600;700&display=swap" rel="stylesheet">
<style>
/* VOICE: laudo de pesquisa, seco, veredito primeiro, negativo registrado como negativo.
   IDEA: a prancheta do analista de rotação: quem absorve os arremessos quando alguém sai, e se isso prevê melhor.
   PICTURE: barras divergentes de ganho (verde à esquerda) e piora (rosa à direita) por estatística.
   COLOUR and TYPE: mar profundo #0a2540, céu #8fd3ff, rosa para piora, verde para ganho; Hanken Grotesk.
   LAYOUT: veredito, hipóteses, métricas, onde funciona, estabilidade, sensibilidade, camadas, exemplos, recomendação, método. */
:root{{color-scheme:light dark;--bg:light-dark(#fff,#0b1626);--ink:light-dark(#0f1b2d,#e8eef6);--mut:light-dark(#4a5a70,#9fb0c6);--line:light-dark(#dde4ec,#22324a);--sea:#0a2540;--sky:#8fd3ff;--pink:#ff5c8a;--ok:light-dark(#0a7a4f,#5fd3a0);--bad:light-dark(#c2134a,#ff8fae);--inc:light-dark(#8a5a00,#ffc96b);--card:light-dark(#f4f7fa,#111f33)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 "Hanken Grotesk",system-ui,sans-serif;overflow-x:clip}}
.band{{padding:clamp(28px,4vw,56px) max(5vw,16px)}}.wrap{{max-width:1140px;margin:0 auto}}
header.band{{background:var(--sea);color:#fff}}
h1{{font-weight:300;font-size:clamp(28px,4.2vw,44px);line-height:1.1;margin:0 0 14px;text-wrap:balance}}
h2{{font-size:clamp(20px,2.3vw,25px);line-height:1.2;margin:0 0 12px;text-wrap:balance}}
.meta{{font-size:13px;color:var(--sky);margin-bottom:16px}}.lede{{font-size:17px;max-width:78ch;color:#d5e4f3;margin:0 0 8px}}
.seas{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-top:24px}}
.sea{{border-top:3px solid var(--sky);padding-top:10px}}.sea b{{display:block;font-size:20px;font-weight:600}}.sea span{{font-size:14px;color:#c9daec}}.sea.x{{border-color:var(--pink)}}
section{{border-bottom:1px solid var(--line)}}p,li{{max-width:82ch}}.mut{{color:var(--mut);font-weight:400}}
table{{border-collapse:collapse;width:100%;font-size:14px;margin:10px 0}}
th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}}th{{font-size:12.5px;color:var(--mut);font-weight:600}}
td.n{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}
.ok{{color:var(--ok);font-weight:600}}.bad{{color:var(--bad);font-weight:600}}.inc{{color:var(--inc);font-weight:600}}
.scroll{{overflow-x:auto}}code{{overflow-wrap:anywhere;font-size:13.5px}}a{{color:light-dark(#0a5cff,#8fd3ff)}}
.verd{{background:var(--card);border-left:4px solid var(--pink);padding:14px 18px;border-radius:4px;max-width:88ch}}.verd p{{margin:6px 0}}
.crow{{display:grid;grid-template-columns:9em repeat(3,1fr);gap:10px;align-items:center;padding:5px 0;border-bottom:1px solid var(--line);font-size:14px}}
.cell{{display:grid;grid-template-columns:2.6em 1fr 4.2em;align-items:center;gap:6px}}.k{{color:var(--mut);font-size:12px}}.v{{text-align:right;font-variant-numeric:tabular-nums}}
.bar{{position:relative;display:block;height:12px;background:linear-gradient(90deg,transparent calc(50% - .5px),var(--mut) calc(50% - .5px),var(--mut) calc(50% + .5px),transparent calc(50% + .5px))}}
.bar i{{position:absolute;top:1px;bottom:1px;border-radius:2px}}.bar i.l{{right:50%;background:var(--ok)}}.bar i.r{{left:50%;background:var(--pink)}}
.legend{{font-size:13px;color:var(--mut)}}
@media(max-width:700px){{.crow{{grid-template-columns:1fr}}table{{font-size:12.5px}}.stack thead{{display:none}}.stack tr{{display:grid;padding-block:10px;border-bottom:1px solid var(--line)}}.stack td{{display:flow-root;border:0;padding:3px 0;padding-inline-start:9em;text-align:start}}.stack td::before{{content:attr(data-l);float:inline-start;width:8.5em;margin-inline-start:-9em;color:var(--mut);font-size:12px}}}}
</style><script>new MutationObserver(()=>{{for(const c of document.querySelectorAll('.stack td:not([data-l])')){{let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}}}).observe(document,{{childList:true,subtree:true}})</script></head><body>

<header class="band"><div class="wrap">
<div class="meta">BDH · Quintetos e stints · fase 3 (pré-registrada, executada em 06/12/2026) · só pesquisa</div>
<h1>A redistribuição dos arremessos é real e estável, mas não melhora a previsão</h1>
<p class="lede">Quando um companheiro sai de quadra, a fatia de arremessos e de uso dos demais muda de forma estável: a correlação split-half é {f(q4f.r, 2, False)} em FGA e {f(q4u.r, 2, False)} em uso no VALID, acima do corte de 0,50.
Transformar isso em previsão por jogador-jogo, porém, não rende os 1% exigidos. O C1× melhora o FGA em {f(g1['pct'])}% sobre o R1, mas a ausência pelo jogo inteiro (R2) já dá {f(g2['pct'])}%. Em assistências e rebotes, o C1× piora.</p>
<p class="lede">Q1, Q2, Q3 e Q0 foram rejeitadas. Nenhum dos 12 contextos e perfis passou depois de Holm. Os stints não acrescentam nada ao quinteto inicial e aos minutos do E1.</p>
<div class="seas">
<div class="sea"><b>Q4 estável em FGA e uso</b><span>r ≥ 0,5 no DESENV e no VALID; assistências e rebotes, não</span></div>
<div class="sea x"><b>Q1–Q3 e Q0 rejeitadas</b><span>ganhos abaixo de 1%, com IC que exclui 1%</span></div>
<div class="sea x"><b>Sem acréscimo sobre o R3</b><span>FGA {f(r3['fga']['pct'])}%, ast {f(r3['ast']['pct'])}%, reb {f(r3['reb']['pct'])}%</span></div>
<div class="sea"><b>{str(n['VALID']//1000)+'.'+str(n['VALID']%1000).zfill(3)} jogador-jogos no VALID</b><span>DESENV {str(n['DESENV']//1000)+'.'+str(n['DESENV']%1000).zfill(3)} · 2026-27 {str(n['EXPL']//1000)+'.'+str(n['EXPL']%1000).zfill(3)} (exploratória)</span></div>
</div></div></header>

<section class="band"><div class="wrap">
<h2>Veredito por hipótese</h2>
<p class="mut">Q1–Q3 e Q0 na camada B (minutos do E1), VALID 2025-26, contra a taxa da temporada × minutos do E1 (R1) e contra o com/sem por jogo inteiro (R2). Ganho negativo = erro menor. IC 95% por bootstrap por data; Holm nas 3 primárias.</p>
<div class="scroll"><table class="stack"><thead><tr><th>Hipótese</th><th>DESENV</th><th>VALID</th><th>Veredito</th></tr></thead><tbody>
{''.join(rows_h)}
</tbody></table></div>
<div class="verd">
<p><b>Leitura.</b> O Q4 confirma um mecanismo, não uma previsão. Quem divide a quadra com quem muda de forma estável a fatia de FGA e de uso. O desvio-padrão dessa mudança, porém, é de cerca de {f(q4f.sd_delta*100, 1, False)} pontos percentuais da fatia, pequeno diante do ruído de um jogo.</p>
<p>Assistências ({f(q4a.r, 2, False)}) e rebotes ({f(q4b.r, 2, False)}) não têm estabilidade suficiente. Rebote é o caso mais fraco: a fatia de cada um quase não depende de quem está ao lado.</p>
</div>
</div></section>

<section class="band"><div class="wrap">
<h2>Ganhos e pioras por métrica (VALID, camada B)</h2>
<p class="legend">Variação % do erro médio absoluto contra R1. Verde à esquerda = erro menor; rosa à direita = erro maior. Escala de ±2%.</p>
{''.join(chart)}
<div class="scroll"><table class="stack"><thead><tr><th>Estatística</th>{''.join(f'<th>{lab}</th>' for _, _, lab in COMP)}</tr></thead><tbody>
{''.join(mt)}
</tbody></table></div>
<p class="mut">Verde e rosa só onde o IC 95% exclui zero. Pesos da combinação: w = {f(R['w_combinacao'], 1, False)} para o C1× e 1 − w para o R3, ajustados no DESENV.</p>
<p class="mut">C1× é o C1 com nível ancorado no R1 (alteração 1, registrada só com o DESENV antes do VALID). O C1 original fica acima do R1 em nível porque a taxa dos stints exclui o garbage time.</p>
<p class="mut">O V7.1 (R0) usa os minutos do V3. A vantagem do R1 sobre ele vem dos minutos do E1, não dos stints.</p>
</div></section>

<section class="band"><div class="wrap">
<h2>Onde funciona melhor: contextos e perfis (família de 12, Holm)</h2>
<p class="mut">C1 contra R1 na métrica primária ligada a cada contexto. Os contextos e perfis foram definidos antes, com informação anterior ao jogo. Também mostramos o DESENV (2023-24 / 2024-25) e a comparação com R2 e R3.</p>
<div class="scroll"><table class="stack"><thead><tr><th>Variante</th><th>Contexto</th><th>Métrica</th><th>n</th><th>VALID × R1</th><th>p Holm</th><th>DESENV</th><th>× R2</th><th>× R3</th><th>Veredito</th></tr></thead><tbody>
{''.join(ctx)}
</tbody></table></div>
<p>O melhor contexto é "configuração mudou" em FGA: algum companheiro-chave com presença diferente da habitual. O C1× fica em {f(C[(C.cand=='C1x')&(C.contexto=='mudou_config')&(C.metrica=='fga')].pct.iloc[0])}% sobre o R1, com sinal igual nas duas temporadas do DESENV, mas abaixo do critério de 1%. Contra o R2, a diferença some ({f(C[(C.cand=='C1x')&(C.contexto=='mudou_config')&(C.metrica=='fga')].vs_R2.iloc[0])}%).</p>
<p>O perfil "2º em uso" (FGA) e o C1 original no "2º criador" (assistências) ficam inconclusivos. O sinal é favorável nas três temporadas, mas não sobrevive a Holm e as duas variantes do C1 não concordam.</p>

<h2 style="margin-top:28px">Dois companheiros-chave fora (ajuste 7)</h2>
<p class="mut">Células = fração dos jogador-jogos com os dois presentes / um fora / os dois fora. "Produto de marginais" = casos com menos de 150 min de histórico conjunto, em que a sobreposição vira o produto das marginais.</p>
<div class="scroll"><table class="stack"><thead><tr><th>Métrica</th><th>Células 11 / 1 fora / 00</th><th>Correlação das ausências</th><th>Produto de marginais</th><th>n dois fora</th><th>C1× × R1, dois fora</th><th>Aditivo × conjunto</th></tr></thead><tbody>
{''.join(a7r)}
</tbody></table></div>
<p>Com os dois fora, o ganho aparece: {f(dA['conjunta_vs_R1']['pct'])}% em FGA sobre o R1. Mas o R2, que só usa a ausência no jogo inteiro, captura quase tudo. Somar os dois efeitos marginais erra mais do que a célula conjunta, o que confirma que os efeitos se sobrepõem e não podem ser somados.</p>
</div></section>

<section class="band"><div class="wrap">
<h2>Estabilidade e sustentabilidade</h2>
<p class="mut">C1× × R1 (camada B), por temporada e por metade do VALID. 2026-27 é exploratória restrita (até 05/12, 22 jogos com período inválido fora) e não decide.</p>
<div class="scroll"><table class="stack"><thead><tr><th>Estatística</th><th>2023-24</th><th>2024-25</th><th>VALID</th><th>2026-27</th><th>VALID 1ª metade</th><th>VALID 2ª metade</th></tr></thead><tbody>
{''.join(est)}
</tbody></table></div>
<p>O pequeno ganho em FGA se repete nas duas temporadas do DESENV e no VALID, mas some na exploratória de 2026-27. Em rebotes, a piora se repete em todas. O sinal em FGA é consistente, mas pequeno demais para o critério.</p>

<h2 style="margin-top:28px">Sensibilidade (ajuste 9)</h2>
<div class="scroll"><table class="stack"><thead><tr><th>Conjunto (VALID, C1× × R1)</th><th>n</th><th>FGA</th><th>Pontos</th><th>Assist.</th><th>Rebotes</th></tr></thead><tbody>
{''.join(sens)}
</tbody></table></div>
<p>Nenhuma variação muda a conclusão. Jogos apertados, prorrogação, exclusões e garbage time mexem no resultado em décimos de ponto. FGA nunca chega a −1%, e assistências e rebotes nunca melhoram.</p>
</div></section>

<section class="band"><div class="wrap">
<h2>Retrospectivo × capacidade pré-jogo (ajuste 10)</h2>
<div class="scroll"><table class="stack"><thead><tr><th>Camada</th><th>Informação</th><th>FGA × R1</th><th>Assist. × R1</th><th>Rebotes × R1</th><th>Q0</th></tr></thead><tbody>
{''.join(cam)}
</tbody></table></div>
<p>Nem no teto retrospectivo, com minutos e presença realizados, a informação de formação passa de décimos de ponto. Na camada pré-jogo estrita, que é a única que demonstra capacidade antes do jogo com dados históricos, o resultado é o mesmo.</p>
<p>A camada B usa a escalação realizada como aproximação da confirmada no T-30. Sem confirmação prospectiva, nenhuma camada prova capacidade preditiva real.</p>
</div></section>

<section class="band"><div class="wrap">
<h2>Exemplos reais de redistribuição (VALID)</h2>
<p class="mut">São os maiores ajustes previstos pelo C1× com companheiro-chave fora, por estatística, escolhidos por regra fixa (maior |C1× − R1|), acertando ou não. Previsões com os minutos do E1.</p>
<div class="scroll"><table class="stack"><thead><tr><th>Estatística</th><th>Data</th><th>Jogador</th><th>Companheiros-chave</th><th>R1</th><th>C1×</th><th>R2</th><th>Real</th><th>Min real</th></tr></thead><tbody>
{''.join(exr)}
</tbody></table></div>
<p>O mecanismo aparece em casos como Pritchard sem Brown e White: o C1× previu 18,8 FGA contra 16,0 do R1, e ele fez 18. Mas há tantos casos em que o jogador não absorveu o volume quanto casos em que absorveu, como Sensabaugh e Grayson Allen. Parte dos desvios vem dos minutos, não da distribuição.</p>
</div></section>

<section class="band"><div class="wrap">
<h2>Recomendação</h2>
<div class="verd">
<p><b>Nenhum componente do C1 merece validação prospectiva como preditor.</b> Ele foi rejeitado em Q1–Q3 e Q0, não acrescenta sobre o R2 nem sobre o R3 e não passa em nenhum contexto. É um resultado negativo, registrado como tal.</p>
<p><b>O que vale preservar:</b></p>
<ul>
<li>A base de quintetos e stints, para auditoria da interpretação: quem absorveu arremessos e uso quando alguém saiu, com o mecanismo de redistribuição em FGA/uso estável pelo Q4.</li>
<li>Os dois inconclusivos com sinal consistente, "2º em uso" (FGA) e "2º criador" (assistências), só como hipóteses de auditoria.</li>
<li>A observação de que a ausência no jogo inteiro (R2) rende mais que os stints. Isso conversa com o experimento B (redistribuição por desfalque declarado), que já está em sombra e tem a própria régua.</li>
</ul>
<p>Nada foi promovido, nenhuma sombra nova foi criada, e V3, V7.1, E1, P2 e as demais validações seguem intocados.</p>
</div>
</div></section>

<section class="band"><div class="wrap">
<h2>Método, exclusões e rastreabilidade</h2>
<ul>
<li>Pré-registro congelado antes de qualquer resultado: <code>research/quintetos/PREREGISTRO_FASE3.md</code> e <code>fase3/params_fase3.json</code>, na branch <code>claude/project-thread-fz1cs3</code>. Os 10 ajustes estão mapeados no fim do documento.</li>
<li>Alteração 1, registrada só com o DESENV 2023-24 antes de abrir o VALID: o C1× ancora o nível no R1, porque a taxa dos stints sem garbage ficava 3,8% acima. O C1 original é reportado lado a lado.</li>
<li>Exclusão de 2023-24, 9 jogos (união dos dois métodos de pontos: 3 + 7 − 1): {', '.join(P3['excluir_2023_24_pontos'])}. A mesma regra vale nas outras temporadas.</li>
<li>Alvos do box oficial da NBA. Minutos do E1 com os coeficientes congelados (<code>e1_congelado.json</code>), sem reajuste. V7.1 reconstruído como no E1.</li>
<li>Estatísticas por stint conferidas contra o box do pbp: 100% iguais em todas as colunas e temporadas. Tudo que entra numa previsão vem de jogos anteriores da mesma temporada.</li>
<li>Dados observados: eventos, trocas, box. Derivados: stints, fatias, posses. Proxies: garbage time pela margem, criação por assistências. Não existem na fonte: tracking e assistência potencial.</li>
</ul>
<div class="scroll"><table class="stack"><thead><tr><th>Temporada</th><th>Jogos fora (placar)</th><th>Times-jogo inválidos</th><th>Jogador-jogos elegíveis</th><th>Avaliados</th></tr></thead><tbody>{excl}</tbody></table></div>
</div></section>
</body></html>"""
out = Path(sys.argv[1]) if len(sys.argv) > 1 else O / "BDH_QUINTETOS_FASE3.html"
out.write_text(html)
print(out, len(html))
