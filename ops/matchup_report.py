"""BDH — página da rodada com as perguntas de confronto (função, posição, ritmo, forma, defesas parecidas, sensibilidade).
Leitura descritiva sobre a base anterior à rodada; não altera projeções nem registros.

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

PAGE_CSS = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#0f1513);--ink:light-dark(#0d1a17,#e8efe9);--mut:light-dark(#4d5e59,#9fb1aa);--line:light-dark(#dfe6e3,#25332f);--top:#00463c}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}body{margin:0;overflow-x:clip;background:var(--bg);color:var(--ink);font:15px/1.5 Inter,system-ui,sans-serif}
.wrap{max-width:900px;margin:auto;padding-left:max(5vw,16px,env(safe-area-inset-left,0px));padding-right:max(5vw,16px,env(safe-area-inset-right,0px))}header{background:var(--top);color:#fff;padding:18px 0 12px;margin-top:calc(-1*env(safe-area-inset-top,0px));padding-top:calc(env(safe-area-inset-top,0px) + 18px)}
header h1{font:700 1.4rem 'Inter Tight',Inter,sans-serif;margin:0}header p{margin:4px 0;opacity:.9;font-size:.9rem}
nav.jump{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}nav.jump a{color:#fff;border:1px solid #ffffff55;border-radius:99px;padding:2px 10px;font-size:.85rem;text-decoration:none}
section.game{border-bottom:2px solid var(--line);padding:10px 0 16px}section.game h2{font:700 1.2rem 'Inter Tight',Inter,sans-serif;margin:10px 0 0}
.howto{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:12px 0}.howto summary{cursor:pointer;font-weight:600}
footer{color:var(--mut);font-size:12px;padding:16px 0}
"""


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
    lab = "Confronto"
    fx = fx.sort_values("start_utc")
    o = [f"<title>BDH {meta['target_date']} {lab}</title><meta name='claude:viewport-fit-sides' content='cover'>",
         "<link href='https://fonts.googleapis.com/css2?family=Inter+Tight:wght@700&family=Inter:wght@400;600&display=swap' rel='stylesheet'>",
         f"<style>{PAGE_CSS}{M.MU_CSS}</style>",
         f"<header><div class='wrap'><h1>NBA {pd.Timestamp(meta['target_date']):%d/%m} · Perguntas do confronto</h1>"
         f"<p>{len(fx)} jogos · base até {mx.hist_max} · gerado {now.tz_convert(SP):%d/%m %H:%M} Brasília</p><nav class='jump'>"
         + "".join(f"<a href='#g{i}'>{ABBR[int(g.away_team_id)]}@{ABBR[int(g.home_team_id)]} {g.start_utc.tz_convert(SP):%H:%M}</a>" for i, g in enumerate(fx.itertuples()))
         + "</nav></div></header><main class='wrap'>",
         "<details class='howto'><summary>Como ler</summary><ul>"
         "<li><b>% do esperado / do normal</b>: produção real ÷ o que aquele jogador costuma fazer por minuto, nos minutos que jogou. 100% = normal; 115% = 15% acima.</li>"
         "<li><b>Defesa — o que cede</b>: contra este time, quanto rendem os adversários de cada função (proxy estatístico) e de cada posição listada (G/F/C).</li>"
         "<li><b>Forma</b>: L5 contra a temporada, separando minutos, volume (tentativas) e aproveitamento. Alta por aproveitamento tende a regredir.</li>"
         "<li><b>Defesas parecidas</b>: jogos do jogador contra adversários com perfil parecido ao de hoje naquela métrica, medido só com dados de antes de cada jogo.</li>"
         "<li><b>Defesa forte × fraca</b>: se o jogador cai mais que o típico contra defesas fortes (varia) ou mantém o nível (sobrepõe).</li>"
         "<li>Nada aqui muda as projeções V3/V7.1. Amostras aparecem em cada linha; abaixo de 4–5 jogos não há leitura.</li></ul></details>"]
    for i, g in enumerate(fx.itertuples()):
        home, away = int(g.home_team_id), int(g.away_team_id)
        pr = proj[proj.game_id == g.game_id].copy()
        pr["v3_min"] = pr.v3_min.astype(float)
        pr = pr.sort_values("v3_min", ascending=False)
        players = [(int(r.player_id), int(r.team_id), str(r.status).lower() if pd.notna(r.status) else "unverified") for r in pr.itertuples()]
        o.append(f"<section class='game' id='g{i}'><h2>{ABBR[away]} @ {ABBR[home]} · {g.start_utc.tz_convert(SP):%H:%M}</h2>")
        try:
            o.append(M.render_game_matchup(mx, home, away, players, ABBR))
        except Exception as e:  # noqa: BLE001 — falha visível, nunca silenciosa
            o.append(f"<p>Falha ao montar o confronto: {M._e(repr(e))}</p>")
            print("::error::", g.game_id, repr(e))
        o.append("</section>")
    o.append(f"<footer>Leitura descritiva do BDH, independente de linhas de casas. Motor {M._e(str(meta.get('git_sha'))[:7])} · registro {M._e(meta.get('run_id'))}.</footer></main>")
    return "".join(o)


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
    path.write_text(build_page(mx, fx, proj, meta, now), encoding="utf-8")
    print(json.dumps(dict(file=str(path), games=len(fx), positions=mx.pos_cov)))


if __name__ == "__main__":
    main()
