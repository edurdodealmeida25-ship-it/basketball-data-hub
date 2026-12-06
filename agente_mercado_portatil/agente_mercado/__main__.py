"""Linha de comando do agente de mercado portátil.

  python -m agente_mercado capturar --esporte nba --fonte the_odds_api [--apostas apostas.json] [--janela-min 180]
  python -m agente_mercado leitura  --esporte nba --apostas apostas.json [--saida leitura.json] [--html leitura.html]
  python -m agente_mercado banca    --leitura leitura.json [--multiplas multiplas.json] [--saida banca.json] [--html banca.html]
  python -m agente_mercado clv      --esporte nba --apostas apostas_de_ontem.json --data AAAA-MM-DD [--registrar]
  python -m agente_mercado avaliar  --banca banca.json --resultados resultados.json [--clv clv.json]
  python -m agente_mercado acumulado --esporte nba

Pastas: --base (padrão: variável AGENTE_MERCADO_DIR ou ./dados/mercado). Configs: --config-esportes e --config-banca
(padrão: config/ ao lado do pacote).
"""
import argparse
import datetime as dt
import html
import json
import os
import sys

from . import banca as B
from . import fontes
from . import nucleo as N

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _salvar(p, obj):
    if not p:
        print(json.dumps(obj, ensure_ascii=False, indent=1))
        return
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    json.dump(obj, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"gravado: {p}", file=sys.stderr)


def _dias_das_apostas(apostas):
    ds = set()
    for a in apostas:
        x = N.t(a.get("inicio_utc"))
        if x:
            for k in (-1, 0, 1):
                ds.add((x + dt.timedelta(days=k)).strftime("%Y-%m-%d"))
    return sorted(ds) or None


def cmd_capturar(a, cfg):
    ec = N.cfg_esporte(cfg, a.esporte)
    ag = N.agora()
    apostas = N.ler_json_ou_jsonl(a.apostas) if a.apostas else []
    inicio_ate = ag + dt.timedelta(minutes=a.janela_min) if a.janela_min else None
    if apostas and inicio_ate:
        alvo = [x for x in apostas if N.t(x.get("inicio_utc")) and ag <= N.t(x["inicio_utc"]) <= inicio_ate]
        if not alvo:
            print(f"nenhuma aposta começa nos próximos {a.janela_min} min: nada a capturar (0 consultas)")
            return
        apostas = alvo
    fonte = fontes.obter(a.fonte)
    op = {"esporte": a.esporte, "agora": ag, "inicio_ate": inicio_ate, "arquivo": a.arquivo, "cache_dir": os.path.join(a.base, "cache"),
          "casas": a.casas.split(",") if a.casas else None}
    props_bets = [x for x in apostas if str(x.get("mercado", "")).startswith("prop")]
    if a.fonte == "the_odds_api" and props_bets and not a.sem_props:
        tipos = {str(x["mercado"]).split(":", 1)[1] if ":" in str(x["mercado"]) else x.get("tipo_prop") for x in props_bets}
        op["props"] = sorted({(ec.get("props", {}).get(t_) or {}).get("the_odds_api") for t_ in tipos} - {None})
        op["eventos_props_fn"] = lambda cs: sorted({e["evento_id"] for e in (N.Eventos(cs).achar(x) for x in props_bets) if e})
    if a.fonte == "oddspapi" and apostas:
        op["so_eventos"] = set()
        op["filtro_evento"] = lambda f: any(N.mesmo_time(x.get("mandante"), f.get("participant1Name")) and
                                            N.mesmo_time(x.get("visitante"), f.get("participant2Name")) for x in apostas)
    cs, consumo = fonte.capturar(ec, op)
    ps = N.salvar_captura(cs, a.base, a.esporte, ag, meta={**consumo, "cotacoes": len(cs)})
    print(json.dumps({"cotacoes": len(cs), "eventos": len({c["evento_id"] for c in cs}), "arquivos": ps, "consumo": consumo}, ensure_ascii=False, indent=1))


def cmd_leitura(a, cfg):
    ec = N.cfg_esporte(cfg, a.esporte)
    apostas = N.ler_json_ou_jsonl(a.apostas)
    cs = N.carregar_capturas(a.base, a.esporte, _dias_das_apostas(apostas))
    R = N.leitura(apostas, cs, ec, N.t(a.ate) if a.ate else None)
    _salvar(a.saida, R)
    if a.html:
        open(a.html, "w", encoding="utf-8").write(html_leitura(R))


def cmd_banca(a, cfg):
    L = json.load(open(a.leitura, encoding="utf-8"))
    M = N.ler_json_ou_jsonl(a.multiplas) if a.multiplas else []
    R = B.selecionar(L, M, B.config(a.config_banca))
    _salvar(a.saida, R)
    if a.html:
        open(a.html, "w", encoding="utf-8").write(html_banca(R))


def cmd_clv(a, cfg):
    ec = N.cfg_esporte(cfg, a.esporte)
    apostas = N.ler_json_ou_jsonl(a.apostas)
    cs = N.carregar_capturas(a.base, a.esporte, _dias_das_apostas(apostas))
    R = N.clv(apostas, cs, ec)
    R["data"] = a.data
    saida = a.saida or os.path.join(a.base, "clv", a.esporte, f"clv_{a.data}.json")
    _salvar(saida, R)
    if a.registrar:
        n = N.registrar(os.path.join(a.base, "clv", a.esporte, "registro_clv.jsonl"), R, a.data)
        print(f"registro: +{n} linhas", file=sys.stderr)
    print(json.dumps(R["resumo"], ensure_ascii=False, indent=1))


def cmd_avaliar(a, cfg):
    bn = json.load(open(a.banca, encoding="utf-8"))
    res = N.ler_json_ou_jsonl(a.resultados)
    if res and isinstance(res[0], dict) and "resultado" not in res[0] and len(res) == 1:
        res = res[0]
    cl = json.load(open(a.clv, encoding="utf-8")) if a.clv else None
    _salvar(a.saida, B.avaliar(bn, res, cl))


def cmd_acumulado(a, cfg):
    print(json.dumps(N.acumulado(os.path.join(a.base, "clv", a.esporte, "registro_clv.jsonl")), ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- HTML simples (fragmento para colar na página do projeto)
def _pct(x):
    return "—" if x is None else f"{x * 100:.1f}%"


def _desc(ap):
    s = f'{ap.get("mandante")} × {ap.get("visitante")} · {ap.get("mercado")}'
    if ap.get("jogador"):
        s += f' · {ap["jogador"]}'
    return s + f' · {ap.get("selecao")} {ap.get("linha") if ap.get("linha") is not None else ""}'


def html_leitura(R):
    cor = {"mercado concorda": "#1a7f37", "mercado contra": "#cf222e", "neutro": "#9a6700"}
    linhas = []
    for it in R["itens"]:
        l, ap = it["mercado_leitura"], it["aposta"]
        linhas.append(f'<tr><td>{html.escape(_desc(ap))}</td><td>{ap.get("odd") or "—"}</td><td>{l.get("odd_justa_mercado") or "—"}</td>'
                      f'<td>{_pct(l.get("valor_vs_mercado"))}</td><td>{html.escape(str(l.get("movimento") or "—"))}</td>'
                      f'<td style="color:{cor.get(l["selo"], "#57606a")};font-weight:600">{html.escape(l["selo"])}</td>'
                      f'<td>{html.escape(str(l.get("fonte_chance") or l.get("motivo") or ""))}</td></tr>')
    return ('<section class="leitura-mercado"><h3>Leitura do mercado</h3><table><thead><tr><th>Aposta</th><th>Nossa odd</th>'
            '<th>Odd justa</th><th>Valor</th><th>Movimento</th><th>Selo</th><th>Fonte</th></tr></thead><tbody>'
            + "".join(linhas) + "</tbody></table></section>")


def html_banca(R):
    linhas = []
    for x in sorted(R["apostas"], key=lambda x: ({"aprovada": 0, "condicional": 1}.get(x["decisao"], 2), -(x.get("ve_u") or 0))):
        extra = x.get("motivo") or (f'odd mínima {x.get("odd_entrada_min")}' if x["decisao"] == "condicional" else "")
        linhas.append(f'<tr><td>{html.escape(_desc(x["aposta"]))}</td><td>{x["decisao"]}</td><td>{x.get("stake_u") or "—"}</td>'
                      f'<td>{x.get("confianca") or ""}</td><td>{_pct(x.get("valor"))}</td><td>{html.escape(extra)}</td></tr>')
    r = R["resumo"]
    return (f'<section class="banca"><h3>Banca e seleção</h3><p>{r["aprovadas"]} aprovadas, {r["condicionais"]} condicionais, '
            f'exposição {r["exposicao_u"]} u</p><table><thead><tr><th>Aposta</th><th>Decisão</th><th>Stake (u)</th><th>Conf.</th>'
            '<th>Valor</th><th>Motivo</th></tr></thead><tbody>' + "".join(linhas) + "</tbody></table></section>")


def main(argv=None):
    p = argparse.ArgumentParser(prog="agente_mercado")
    p.add_argument("--base", default=os.environ.get("AGENTE_MERCADO_DIR", os.path.join("dados", "mercado")))
    p.add_argument("--config-esportes", default=os.path.join(RAIZ, "config", "esportes.json"))
    p.add_argument("--config-banca", default=os.path.join(RAIZ, "config", "banca.json"))
    sp = p.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("capturar")
    c.add_argument("--esporte", required=True)
    c.add_argument("--fonte", default="the_odds_api")
    c.add_argument("--apostas")
    c.add_argument("--janela-min", type=int)
    c.add_argument("--casas")
    c.add_argument("--arquivo")
    c.add_argument("--sem-props", action="store_true")
    c = sp.add_parser("leitura")
    c.add_argument("--esporte", required=True)
    c.add_argument("--apostas", required=True)
    c.add_argument("--ate")
    c.add_argument("--saida")
    c.add_argument("--html")
    c = sp.add_parser("banca")
    c.add_argument("--leitura", required=True)
    c.add_argument("--multiplas")
    c.add_argument("--saida")
    c.add_argument("--html")
    c = sp.add_parser("clv")
    c.add_argument("--esporte", required=True)
    c.add_argument("--apostas", required=True)
    c.add_argument("--data", required=True)
    c.add_argument("--saida")
    c.add_argument("--registrar", action="store_true")
    c = sp.add_parser("avaliar")
    c.add_argument("--banca", required=True)
    c.add_argument("--resultados", required=True)
    c.add_argument("--clv")
    c.add_argument("--saida")
    c = sp.add_parser("acumulado")
    c.add_argument("--esporte", required=True)
    a = p.parse_args(argv)
    cfg = N.carregar_config(a.config_esportes)
    {"capturar": cmd_capturar, "leitura": cmd_leitura, "banca": cmd_banca, "clv": cmd_clv, "avaliar": cmd_avaliar,
     "acumulado": cmd_acumulado}[a.cmd](a, cfg)


if __name__ == "__main__":
    main()
