"""BDH — contrato da página ENXUTO com o site FDH (auditoria do site, pedido do Eduardo de 12/12).

Último passo antes de gravar a página: deixa o objeto D (e o bloco da banca) coerentes para o conversor do site.
Não recalcula o motor, a chance oficial, a seleção, a banca, as stakes nem a múltipla registrada; só nomeia, cruza e marca.

1. `meta.camada` sempre preenchida, pelo modo do arquivo: PRELIMINAR (manhã) = "previa"; T60/T30/T15/POSESC = "decisao";
   RADAR = "radar"; PREVIA (D+1) = "previa".
2. Uma odd mínima por aposta: `odd_min` = a odd mínima da banca (`om`) quando a linha está na banca; sem banca, a odd justa.
   `odd_min_fonte` diz qual ("banca" ou "motor"). `odd_justa` = 1 ÷ chance, arredondada para cima (como no SELECOES).
3. Múltipla: cada perna leva a decisão da banca (`dec_banca`, `mot_banca`). Se alguma perna não está aprovada nem condicional,
   a múltipla sai de `multi.multis` e vai para `multi.multis_retiradas`, com `status` "retirada" e `motivo_status`.
   O registro da múltipla (MULTIPLA_*.json/csv) não muda.
4. Origem × decisão: cada linha da banca leva `origem_decisao` ("motor" ou "multipla") e `pick` ("linha", "vizinha",
   "leitura" ou null); cada aposta que está na banca leva `origem_decisao`, `dec_banca` e `u_banca`.
5. `prob` com uma casa decimal: a chance da linha no SELECOES (`ln`, a mesma da escada) quando existe.

Uso: python ops/site_contrato.py --page <ENXUTO.html>   (idempotente; pode rodar mais de uma vez)
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

VERSAO = "site-1 (2026-12-12)"
CAMADA_MODO = {"PRELIMINAR": "previa", "T60": "decisao", "T30": "decisao", "T15": "decisao", "POSESC": "decisao",
               "RADAR": "radar", "PREVIA": "previa", "POSJOGO": "auditoria"}
VALE = ("aprovada", "condicional")
MK = {"pts": "pontos", "reb": "rebotes", "ast": "assistências", "fg3m": "cestas de 3"}
_RX_BANCA = re.compile(r"(<script type='application/json' id='bdh-banca'>)(.*?)(</script>)", re.S)


def modo_do_arquivo(nome: str) -> str | None:
    m = re.search(r"BDH_\d{4}-\d{2}-\d{2}_([A-Z0-9]+)_", Path(str(nome)).name)
    return m.group(1) if m else None


def camada_do_arquivo(nome: str) -> str | None:
    return CAMADA_MODO.get(modo_do_arquivo(nome) or "")


def _num(x):
    try:
        return float(str(x).replace(",", "."))
    except (TypeError, ValueError):
        return None


def odd_justa(prob_pct):
    p = _num(prob_pct)
    return math.ceil(10000 / p) / 100 if p and p > 0 else None


def _lado(s) -> str:
    return "over" if re.match(r"^(over|mais)", str(s or ""), re.I) else "under"


def chave(n, m, s, l):
    return (str(n), str(m), _lado(s), _num(l))


def _txt(n, m, s, l):
    return f"{n} {'mais' if _lado(s) == 'over' else 'menos'} de {str(l).replace('.', ',')} {MK.get(m, m)}"


def prob_decimal(pk: dict):
    """Chance da própria linha no SELECOES (uma casa decimal, igual à escada); senão o valor gravado, com uma casa."""
    L = _num(pk.get("line"))
    for row in pk.get("ln") or []:
        if len(row) > 1 and _num(row[0]) == L and _num(row[1]) is not None:
            return round(_num(row[1]), 1)
    p = _num(pk.get("prob"))
    return None if p is None else round(p, 1)


def normalizar(D: dict, banca: dict | None, nome: str = "") -> dict:
    """Aplica os 5 itens ao D (e à banca, no lugar). Devolve um resumo com os avisos de coerência."""
    meta = D.setdefault("meta", {})
    meta["camada"] = camada_do_arquivo(nome or D.get("file", "")) or meta.get("camada") or "decisao"
    import site_campos as SCP   # NBA-13 (12/12): nome estável da edição
    SCP.edicao(D, modo_do_arquivo(nome or D.get("file", "")))
    if not meta.get("data_jogo"):
        dt = str(meta.get("date", "")).split("/")
        if len(dt) == 3:
            meta["data_jogo"] = f"{dt[2]}-{dt[1]}-{dt[0]}"
    B = {}
    for b in (banca or {}).get("apostas") or []:
        B.setdefault(chave(b.get("n"), b.get("m"), b.get("s"), b.get("l")), b)
    avisos = []
    # ---- apostas dos jogos (motor, leitura, escalação, radar/prévia)
    motor_linha, motor_trio, outras = set(), {}, set()
    for g in D.get("games", []):
        for pk in g.get("picks", []):
            p = prob_decimal(pk)
            if p is not None:
                pk["prob"] = p
            pk["odd_justa"] = odd_justa(pk.get("prob"))
            k = chave(pk.get("n"), pk.get("m"), pk.get("side"), pk.get("line"))
            b = B.get(k)
            if b is not None and b.get("om"):
                pk["odd_min"], pk["odd_min_fonte"] = float(b["om"]), "banca"
            else:
                pk["odd_min"], pk["odd_min_fonte"] = pk["odd_justa"], "motor"
            if (pk.get("origem") or "motor") == "motor":
                motor_linha.add(k)
                motor_trio.setdefault(k[:3], set()).update(_num(r[0]) for r in (pk.get("ln") or []) if r)
            else:
                outras.add(k)
    # ---- banca: origem da decisão e aposta correspondente
    for k, b in B.items():
        if k in motor_linha:
            b["pick"] = "linha"
        elif k[3] in motor_trio.get(k[:3], set()):
            b["pick"] = "vizinha"
        elif k in outras:
            b["pick"] = "leitura"
        else:
            b["pick"] = None
        b["origem_decisao"] = "multipla" if b.get("orig") == "multipla" and b["pick"] not in ("linha", "vizinha") else "motor"
        if b.get("dec") in VALE and b["origem_decisao"] == "motor" and b["pick"] is None:
            avisos.append(f"banca {b.get('dec')} sem aposta do motor: {_txt(b.get('n'), b.get('m'), b.get('s'), b.get('l'))}")
    for g in D.get("games", []):
        for pk in g.get("picks", []):
            b = B.get(chave(pk.get("n"), pk.get("m"), pk.get("side"), pk.get("line")))
            if b is not None:
                pk.update(origem_decisao=b["origem_decisao"], dec_banca=b.get("dec"), u_banca=b.get("u"))
            else:
                for f in ("origem_decisao", "dec_banca", "u_banca"):
                    pk.pop(f, None)
    # ---- múltipla: só com pernas aprovadas ou condicionais na banca
    U = D.get("multi")
    if isinstance(U, dict):
        manter, retiradas = [], list(U.get("multis_retiradas") or [])
        for m in U.get("multis") or []:
            if "odd_justa" not in m:
                m["odd_justa"] = m.get("odd_min")
            cortes = []
            for leg in m.get("legs") or []:
                if "odd_justa" not in leg:
                    leg["odd_justa"] = leg.get("odd_min")
                b = B.get(chave(leg.get("player"), leg.get("metric"), leg.get("side"), leg.get("line")))
                leg["dec_banca"] = b.get("dec") if b else None
                leg["mot_banca"] = b.get("mot") if b else None
                if b is not None and b.get("om"):
                    leg["odd_min"], leg["odd_min_fonte"] = float(b["om"]), "banca"
                else:
                    leg["odd_min"], leg["odd_min_fonte"] = leg["odd_justa"], "motor"
                # perna "exposição correlacionada" (12/12) passou na banca: só não leva stake simples porque outra linha da tese leva
                if banca is not None and leg["dec_banca"] not in VALE and leg["mot_banca"] != "exposição correlacionada":
                    cortes.append(f"{_txt(leg.get('player'), leg.get('metric'), leg.get('side'), leg.get('line'))} "
                                  f"({leg['dec_banca'] or 'sem decisão'}{' · ' + leg['mot_banca'] if leg['mot_banca'] else ''})")
            if banca is None:
                m["status"] = "sem_banca"
                manter.append(m)
            elif cortes:
                m["status"] = "retirada"
                m["motivo_status"] = "perna cortada na banca: " + "; ".join(cortes)
                retiradas.append(m)
            else:
                m["status"] = "valida"
                manter.append(m)
        U["multis"], U["multis_retiradas"] = manter, retiradas
    meta["contrato_site"] = dict(versao=VERSAO, banca=banca is not None, avisos=avisos)
    return dict(camada=meta["camada"], avisos=avisos,
                retiradas=[m.get("id") for m in (U or {}).get("multis_retiradas", [])] if isinstance(U, dict) else [])


def ler_banca(html: str):
    m = _RX_BANCA.search(html)
    if not m:
        return None
    try:
        return json.loads(m.group(2))
    except ValueError:
        return None


def gravar_banca(html: str, banca: dict) -> str:
    js = json.dumps(banca, ensure_ascii=False).replace("</", "<\\/")
    return _RX_BANCA.sub(lambda m: m.group(1) + js + m.group(3), html, count=1)


def read_D(html: str):
    i = html.index("const D = ") + len("const D = ")
    D, end = json.JSONDecoder().raw_decode(html[i:])
    return D, i, i + end


def write_D(html: str, D: dict) -> str:
    _, a, b = read_D(html)
    return html[:a] + json.dumps(D, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + html[b:]


def aplicar_pagina(path, day_dir=None, teams=None, players=None) -> dict:
    p = Path(path)
    html = p.read_text(encoding="utf-8")
    D, _, _ = read_D(html)
    banca = ler_banca(html)
    r = normalizar(D, banca, p.name)
    try:   # onda 1 do site (12/12): disp/revisao, cobertura, escada da casa, roteiro; só expõe o que já foi coletado
        import site_campos as SCP
        r["onda1"] = SCP.aplicar(D, p.name, day_dir=day_dir, teams=teams, players=players)
    except Exception as ex:   # noqa: BLE001
        print("::warning::contrato do site: campos da onda 1", repr(ex))
    html = write_D(html, D)
    if banca is not None:
        html = gravar_banca(html, banca)
    p.write_text(html, encoding="utf-8")
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--page", required=True, nargs="+")
    ap.add_argument("--day-dir", help="pasta do dia (escalação, disponibilidade e coleta da Betano/bet365 da edição)")
    ap.add_argument("--teams", help="base de times (parquet) para dias de descanso")
    ap.add_argument("--players", help="base de jogadores (parquet): fatores por mercado e alerta de retorno")
    a = ap.parse_args(argv)
    for f in a.page:
        r = aplicar_pagina(f, a.day_dir, a.teams, a.players)
        print("CONTRATO SITE:", Path(f).name, json.dumps(r, ensure_ascii=False))
        for x in r["avisos"]:
            print("::warning::contrato do site:", x)


if __name__ == "__main__":
    main()
