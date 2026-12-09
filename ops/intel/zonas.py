"""BDH · Inteligência esportiva — zonas de arremesso e compatibilidade jogador × defesa (INTEL-1.2, diretriz 09/12 §7–9).

DESCRITIVO. Não altera V3, V7.1, E1, seleções nem a classe esportiva; não aplica multiplicadores nem soma influências sobrepostas.
A concessão por zona já foi testada como PREDITOR (pesquisa de 02/12, a8_zones.py) e não passou no critério: aqui ela é só leitura.

Fonte: play-by-play da ESPN (arremessos com coordenada; cesta em (25, 0), distância conferida com o texto da jogada, erro mediano
de 0,6 pé no estudo de 02/12). Cache incremental em records/intel/pbp/<temporada>/ (ops/intel/pbp.py). Tudo até a VÉSPERA da data.

Zonas (observado = coordenada/texto da fonte; nada de tracking):
  aro (< 4 pés) · curta distância 4–14 pés (faixa RADIAL: aproxima o garrafão, não é o retângulo da pintura; chave 'garrafao') · média curta (14–18) · média longa (≥ 18, 2 pts) ·
  3 da zona morta lado A / lado B (|x − 25| ≥ 20; a fonte não diz se A é a esquerda de quem ataca) · 3 frontal (above the break).
Rótulos ESPN da jogada (pull-up, step back, infiltração, corte, rebote-arremesso, ponte aérea) são o texto da fonte, não tracking:
'Jump Shot' sem rótulo NÃO prova catch-and-shoot.

Defesa: o perfil de uma equipe vem dos arremessos dos ADVERSÁRIOS nos jogos contra ela (nunca da produção ofensiva dela), comparados
com o hábito de cada adversário nos jogos dele contra os outros times até a véspera (concessão relativa: frequência e eficiência).
"""
from __future__ import annotations

import glob
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ZONES = ["aro", "garrafao", "media_curta", "media_longa", "c3_a", "c3_b", "ab3"]
LBL = dict(aro="aro (< 4 pés)", garrafao="curta distância, 4–14 pés (faixa radial, aproxima o garrafão)", media_curta="média curta (14–18 pés)", media_longa="média longa (≥ 18 pés)",
           c3_a="3 da zona morta, lado A", c3_b="3 da zona morta, lado B", ab3="3 frontal (above the break)")
GROUP = dict(aro="interior", garrafao="interior", media_curta="média", media_longa="média", c3_a="3 da zona morta", c3_b="3 da zona morta", ab3="3 frontal")
TAGS = {"pull-up": "Pullup", "step back": "Step Back", "infiltração": "Driving", "corte": "Cutting", "rebote-arremesso": "Tip|Putback",
        "ponte aérea": "Alley Oop", "gancho": "Hook", "fadeaway": "Fade"}
ESPN_NBA = dict(ATL=1610612737, BOS=1610612738, BKN=1610612751, CHA=1610612766, CHI=1610612741, CLE=1610612739, DAL=1610612742, DEN=1610612743,
                DET=1610612765, GS=1610612744, HOU=1610612745, IND=1610612754, LAC=1610612746, LAL=1610612747, MEM=1610612763, MIA=1610612748,
                MIL=1610612749, MIN=1610612750, NO=1610612740, NY=1610612752, OKC=1610612760, ORL=1610612753, PHI=1610612755, PHX=1610612756,
                POR=1610612757, SAC=1610612758, SA=1610612759, TOR=1610612761, UTAH=1610612762, WSH=1610612764)
try:   # limiares congelados em params.json (protocolo INTEL-1.2); o padrão abaixo só vale fora da operação
    import json as _json
    P = _json.loads((Path(__file__).resolve().parent / "params.json").read_text(encoding="utf-8"))["zonas"]
except Exception:   # noqa: BLE001
    P = dict(min_share=0.10, min_shots_def=60, freq_rel=0.08, eff_pp=0.03, min_player_shots=40)


def jf(x, d=3):
    try:
        return None if x is None or not np.isfinite(float(x)) else round(float(x), d)
    except (TypeError, ValueError):
        return None


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    for a in (".", "'", ","):
        s = s.replace(a, "")
    for suf in (" jr", " sr", " iii", " ii", " iv"):
        if s.endswith(suf):
            s = s[: -len(suf)]
    return " ".join(s.split())


def classify(S):
    S = S.copy()
    S["ft"] = S.type.astype(str).str.contains("Free Throw", na=False)
    S = S[~S.ft].copy()
    S["three"] = S.text.astype(str).str.contains("three point", case=False, na=False)
    x, y = pd.to_numeric(S.x, errors="coerce"), pd.to_numeric(S.y, errors="coerce")
    bad = (x.abs() > 100) | (y.abs() > 100) | x.isna()
    txt = S.text.astype(str).str.extract(r"(\d+)-foot")[0].astype(float)
    S["dist"] = np.where(bad, txt, np.hypot(x - 25, y))
    corner = (~bad) & ((x - 25).abs() >= 20)
    # 3 sem coordenada válida: zona desconhecida (nunca 'frontal' por exclusão); fica fora dos perfis e entra na cobertura
    S["zone"] = np.select([S.three & bad, S.three & corner & (x < 25), S.three & corner, S.three, S.dist < 4, S.dist < 14, S.dist < 18, S.dist >= 18],
                          ["desconhecida", "c3_a", "c3_b", "ab3", "aro", "garrafao", "media_curta", "media_longa"], "desconhecida")
    rim = S.type.astype(str).str.contains("Layup|Dunk|Tip|Putback|Alley", na=False)
    S.loc[(S.zone == "desconhecida") & ~S.three & S.dist.isna() & rim, "zone"] = "aro"
    S["made"] = pd.to_numeric(S.made, errors="coerce").fillna(0).astype(int)
    S["pts"] = S.made * np.where(S.three, 3, 2)
    return S


def load_cache(pbp_dir, season):
    """Lê o cache (sementes + arquivos diários), sem duplicar jogo × sequência."""
    base = Path(pbp_dir) / season
    out = {}
    for kind in ("shots", "players", "games"):
        fs = sorted(glob.glob(str(base / f"{kind}_*.csv.gz")))
        if not fs:
            return None
        d = pd.concat([pd.read_csv(f, dtype={"game_id": str, "team_id": str, "athlete": str, "home_id": str, "away_id": str}) for f in fs], ignore_index=True)
        key = {"shots": ["game_id", "seq"], "players": ["game_id", "athlete"], "games": ["game_id"]}[kind]
        out[kind] = d.drop_duplicates(key, keep="last")
    return out


class Zones:
    """Perfis até a véspera de `target`. Jogos/jogadores ESPN casados com os IDs da NBA: time pela sigla; jogador pelo nome no MESMO
    jogo e time, confirmado pelo número de arremessos de quadra igual ao box do BDH (nunca só pelo nome)."""

    def __init__(self, pbp_dir, p, target, season, names=None):
        self.ok, self.why = False, None
        C = load_cache(pbp_dir, season) if pbp_dir else None
        if C is None:
            self.why = f"cache de arremessos da ESPN ausente ({pbp_dir}/{season})"
            return
        G = C["games"].copy()
        G["date"] = pd.to_datetime(G.date)
        G = G[G.date < pd.Timestamp(target)]
        e2n = {}
        for r in G.itertuples():
            e2n[str(r.home_id)], e2n[str(r.away_id)] = ESPN_NBA.get(r.home), ESPN_NBA.get(r.away)
        S = classify(C["shots"][C["shots"].game_id.isin(set(G.game_id))])
        S["date"] = S.game_id.map(dict(zip(G.game_id, G.date)))
        S["team"] = S.team_id.astype(str).map(e2n)
        hm, aw = dict(zip(G.game_id, G.home_id.astype(str))), dict(zip(G.game_id, G.away_id.astype(str)))
        S["opp"] = [e2n.get(aw[g] if str(t) == hm[g] else hm[g]) for g, t in zip(S.game_id, S.team_id.astype(str))]
        S = S.dropna(subset=["team", "opp", "date"])
        S["team"], S["opp"] = S.team.astype(int), S.opp.astype(int)
        self.target = pd.Timestamp(target)
        self.cover = dict(jogos=int(G.game_id.nunique()), ultima_data=str(G.date.max().date()) if len(G) else None, arremessos=int(len(S)),
                          zona_desconhecida=jf((S.zone == "desconhecida").mean()) if len(S) else None)
        self.unk = S[S.zone == "desconhecida"]
        self.S = S = S[S.zone != "desconhecida"].copy()   # fora de perfis, hábitos e denominadores; só na cobertura
        self._link(C["players"], p, G, names)
        self.lg = self._rates(S)
        self.ok = True
        self._def = {}

    # ---------------------------------------------------------------- vínculo de jogadores
    def _link(self, PL, p, G, names=None):
        self.a2p = {}
        if "player_name" not in p and names:   # o box da billmill não tem nome: usa o registro de nomes da rotina (player_id → nome)
            p = p.assign(player_name=p.player_id.map(lambda i: names.get(int(i))))
        if "player_name" not in p:
            self.cover["jogadores"] = "box sem nome: perfil individual indisponível"
            return
        box = p[(p.game_date < self.target) & (p.mins > 0)][["player_id", "player_name", "team_id", "game_date", "fga"]].dropna(subset=["player_name"]).copy()
        box["k"] = box.player_name.map(norm)
        PL = PL.merge(G[["game_id", "date"]], on="game_id")
        PL["k"] = PL.name.map(norm)
        fga = self.S.groupby(["game_id", "athlete"]).size()
        e2n = dict(zip(self.S.team_id.astype(str), self.S.team))
        PL["team"] = PL.team_id.astype(str).map(e2n)
        m = PL.merge(box, left_on=["k", "team", "date"], right_on=["k", "team_id", "game_date"], how="inner")
        m["fga_espn"] = [fga.get((g, a), 0) for g, a in zip(m.game_id, m.athlete.astype(str))]
        conf = m[m.fga_espn == m.fga]
        votes = conf.groupby(["athlete", "player_id"]).size().reset_index(name="n").sort_values("n", ascending=False).drop_duplicates("athlete")
        self.a2p = dict(zip(votes.athlete.astype(str), votes.player_id.astype(int)))
        self.S["pid"] = self.S.athlete.astype(str).map(self.a2p)
        tot = PL.athlete.astype(str).nunique()
        self.cover["jogadores_casados"] = jf(len(self.a2p) / tot if tot else None, 3)

    # ---------------------------------------------------------------- perfis
    @staticmethod
    def _rates(x):
        g = x.groupby("zone").agg(fga=("made", "size"), fgm=("made", "sum"), pts=("pts", "sum")).reindex(ZONES).fillna(0)
        tot = g.fga.sum()
        g["share"] = g.fga / tot if tot else np.nan
        g["fg"] = g.fgm / g.fga.replace(0, np.nan)
        g["pps"] = g.pts / g.fga.replace(0, np.nan)
        return g

    def player(self, pid):
        if not self.ok or "pid" not in self.S:
            return None
        x = self.S[self.S.pid == pid].sort_values(["date", "seq"])
        if len(x) < P["min_player_shots"]:
            return dict(n=int(len(x)), txt=f"amostra pequena ({len(x)} arremessos de quadra na base ESPN)") if len(x) else None
        gms = x.game_id.unique()
        r = self._rates(x)
        r10 = self._rates(x[x.game_id.isin(gms[-10:])])
        lg = self.lg
        z = [dict(z=k, lbl=LBL[k], fga_j=jf(r.fga[k] / len(gms), 2), share=jf(r.share[k]), share_l10=jf(r10.share[k]), fg=jf(r.fg[k]), fg_liga=jf(lg.fg[k]),
                  pps=jf(r.pps[k], 2), pts_j=jf(r.pts[k] / len(gms), 2), n=int(r.fga[k])) for k in ZONES]
        tags = {t: jf(x.type.astype(str).str.contains(pat, na=False).mean()) for t, pat in TAGS.items()}
        nu = int((self.unk.athlete.astype(str).map(self.a2p) == pid).sum()) if len(self.unk) else 0
        return dict(n=int(len(x)), jogos=int(len(gms)), zonas=z, rotulos_espn=tags,
                    cobertura=dict(zona_desconhecida=jf(nu / (nu + len(x))), base=self.cover.get("zona_desconhecida")),
                    nota="rótulos = texto da jogada na ESPN (não é tracking); 'Jump Shot' sem rótulo não prova catch-and-shoot")

    def defense(self, oid):
        """Arremessos dos adversários CONTRA `oid` × hábito de cada adversário nos jogos dele contra os outros (até a véspera)."""
        if not self.ok:
            return None
        if oid in self._def:
            return self._def[oid]
        S = self.S
        vs = S[S.opp == oid]
        if vs.empty:
            self._def[oid] = None
            return None
        rows, n_games = [], int(vs.game_id.nunique())
        hab = {}
        for tm in vs.team.unique():
            h = S[(S.team == tm) & (S.opp != oid)]
            hab[tm] = self._rates(h) if len(h) >= P.get("min_habit_shots", 200) else None   # sem referência suficiente: fica fora
        # INTEL-1.2: só entram no numerador e no denominador os jogos/arremessos COM referência do adversário (nada vira esperado zero)
        acc = {k: dict(n=0, e_n=0.0, n_fg=0, m_fg=0, e_fgm=0.0) for k in ZONES}
        tot_ref = 0
        for (gid, tm), x in vs.groupby(["game_id", "team"]):
            h = hab[tm]
            if h is None:
                continue
            tot_ref += len(x)
            for k in ZONES:
                nk = int((x.zone == k).sum())
                acc[k]["n"] += nk
                acc[k]["e_n"] += float(h.share[k]) * len(x)
                if np.isfinite(h.fg[k]) and nk:
                    acc[k]["n_fg"] += nk
                    acc[k]["m_fg"] += int(x[x.zone == k].made.sum())
                    acc[k]["e_fgm"] += float(h.fg[k]) * nk
        r = self._rates(vs)
        for k in ZONES:
            n, a = int(r.fga[k]), acc[k]
            rows.append(dict(z=k, lbl=LBL[k], n=n, n_ref=a["n"], n_ref_fg=a["n_fg"], cobertura_ref=jf(a["n"] / n if n else None),
                             fga_j=jf(n / n_games, 2), share=jf(r.share[k]), freq_rel=jf(a["n"] / a["e_n"] if a["e_n"] > 0 else None),
                             fg=jf(r.fg[k]), fg_esperado=jf(a["e_fgm"] / a["n_fg"] if a["n_fg"] else None),
                             eff_pp=jf((a["m_fg"] - a["e_fgm"]) / a["n_fg"] if a["n_fg"] else None), pps=jf(r.pps[k], 2)))
        out = dict(jogos=n_games, arremessos=int(len(vs)), arremessos_com_referencia=int(tot_ref), zonas=rows,
                   nota="concessão relativa: frequência (quantas tentativas na zona contra o hábito dos adversários) e eficiência (FG% − FG% habitual "
                        "dos mesmos adversários na zona); descritivo")
        self._def[oid] = out
        return out

    def ranks(self, teams):
        """Posição de cada defesa por zona (1 = cede mais em frequência relativa) entre as equipes com perfil."""
        D = {t: self.defense(t) for t in teams}
        D = {t: d for t, d in D.items() if d}
        out = {}
        for k in ZONES:
            zz = {t: next(z for z in d["zonas"] if z["z"] == k) for t, d in D.items()}
            v = sorted(((t, z["freq_rel"]) for t, z in zz.items() if z["freq_rel"] is not None and z["n_ref"] >= P["min_shots_def"]), key=lambda a: -a[1])
            for i, (t, _) in enumerate(v):
                out.setdefault(t, {})[k] = i + 1
        return out, len(D)


FAV = ("cede volume e eficiência", "cede volume (eficiência habitual)", "cede eficiência (volume habitual)")
CONTRA = ("restringe volume e eficiência", "restringe volume", "restringe eficiência")


def _mark(dz):
    """Leitura da zona. Favorável só sem sinal contrário; volume e eficiência em direções opostas = misto; sem referência = insuficiente."""
    if dz.get("n_ref", dz["n"]) < P["min_shots_def"] or dz["freq_rel"] is None:
        return "informação insuficiente"
    f = dz["freq_rel"] - 1
    if dz["eff_pp"] is None or dz.get("n_ref_fg", dz["n"]) < P["min_shots_def"]:   # eficiência ausente nunca vira zero
        return "cede volume (eficiência sem referência)" if f >= P["freq_rel"] else (
            "restringe volume (eficiência sem referência)" if f <= -P["freq_rel"] else "informação insuficiente")
    e = dz["eff_pp"]
    if f >= P["freq_rel"] and e >= P["eff_pp"]:
        return "cede volume e eficiência"
    if f >= P["freq_rel"]:
        return "cede volume (eficiência habitual)" if e > -P["eff_pp"] else "misto: cede volume, mas restringe a conversão"
    if e >= P["eff_pp"]:
        return "cede eficiência (volume habitual)" if f > -P["freq_rel"] else "misto: limita o volume, mas cede a conversão"
    if f <= -P["freq_rel"] and e <= -P["eff_pp"]:
        return "restringe volume e eficiência"
    if f <= -P["freq_rel"]:
        return "restringe volume"
    if e <= -P["eff_pp"]:
        return "restringe eficiência"
    return "dentro do hábito"


def compat(prof, dfn, rank=None, n_teams=None):
    """Cruzamento descritivo do perfil do jogador com a defesa de hoje, zona a zona, só onde o jogador concentra produção."""
    if not prof or "zonas" not in prof or not dfn:
        return None
    D = {z["z"]: z for z in dfn["zonas"]}
    rows = []
    for z in prof["zonas"]:
        if (z["share"] or 0) < P["min_share"]:
            continue
        d = D[z["z"]]
        rows.append(dict(z=z["z"], lbl=z["lbl"], share_jogador=z["share"], share_l10=z["share_l10"], fg_jogador=z["fg"], fg_liga=z["fg_liga"],
                         defesa_freq_rel=d["freq_rel"], defesa_eff_pp=d["eff_pp"], defesa_n=d["n"], defesa_cobertura=d.get("cobertura_ref"), leitura=_mark(d),
                         rank=(rank or {}).get(z["z"]), n_times=n_teams))
    rows.sort(key=lambda r: -(r["share_jogador"] or 0))
    W = lambda f: jf(sum(r["share_jogador"] for r in rows if f(r["leitura"])))   # noqa: E731
    w_fav, w_res = W(lambda l: l in FAV), W(lambda l: l in CONTRA)
    w_mix, w_ins = W(lambda l: l.startswith("misto")), W(lambda l: l.startswith("informação") or "sem referência" in l)
    if not rows:
        txt = "Jogador sem zona com ≥ 10% dos arremessos na amostra."
    else:
        parts = [f"{r['lbl']} ({r['share_jogador'] * 100:.0f}% dos arremessos): defesa {r['leitura']}"
                 + (f" (freq. {r['defesa_freq_rel'] * 100:.0f}% do hábito dos adversários, FG "
                    + (f"{r['defesa_eff_pp'] * 100:+.1f} p.p." if r["defesa_eff_pp"] is not None else "sem referência") + ")"
                    if r["defesa_freq_rel"] is not None else "")
                 for r in rows[:3]]
        txt = "; ".join(parts) + (f". Perfil: {w_fav * 100:.0f}% em zonas favoráveis, {w_res * 100:.0f}% contrárias, {w_mix * 100:.0f}% mistas"
                                  f" (volume e conversão em direções opostas), {w_ins * 100:.0f}% sem informação suficiente."
                                  " Descritivo: não é multiplicador nem probabilidade.")
    return dict(zonas=rows, peso_cede=w_fav, peso_restringe=w_res, peso_misto=w_mix, peso_insuficiente=w_ins, txt=txt)


def vulnerabilities(dfn, players, profiles, top=3):
    """Sentido inverso (§9): zonas em que a defesa cede e os jogadores ADVERSÁRIOS que mais arremessam nelas."""
    if not dfn:
        return []
    out = []
    for z in dfn["zonas"]:
        lab = _mark(z)
        if lab not in FAV:
            continue
        cand = []
        for pid, nm in players:
            pr = profiles.get(pid)
            if not pr or "zonas" not in pr:
                continue
            pz = next(q for q in pr["zonas"] if q["z"] == z["z"])
            if (pz["fga_j"] or 0) > 0:
                cand.append(dict(pid=pid, n=nm, fga_j=pz["fga_j"], share=pz["share"], fg=pz["fg"]))
        cand.sort(key=lambda c: -(c["fga_j"] or 0))
        out.append(dict(z=z["z"], lbl=z["lbl"], leitura=lab, freq_rel=z["freq_rel"], eff_pp=z["eff_pp"], n=z["n"], jogadores=cand[:top]))
    return out
