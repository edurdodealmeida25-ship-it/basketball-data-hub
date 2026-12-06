"""Testes sintéticos da reconstrução (não usam dados reais)."""
import pandas as pd
import reconstruct as R

H, A = "1", "2"
HP = [f"h{i}" for i in range(1, 9)]
AP = [f"a{i}" for i in range(1, 9)]


def box():
    rows = [dict(game_id="g", team_id=H, athlete=a, starter=i < 5, dnp=False) for i, a in enumerate(HP)]
    rows += [dict(game_id="g", team_id=A, athlete=a, starter=i < 5, dnp=False) for i, a in enumerate(AP)]
    return pd.DataFrame(rows)


def pl(seq, per, clock, typ, team, p1=None, p2=None, text="", scoring=0, shooting=0, hs=None, as_=None, x=25, y=5, value=None):
    return dict(game_id="g", play_id=str(seq), seq=seq, period=per, clock=clock, clock_value=None, type=typ, team_id=team,
                p1=p1, p2=p2, p3=None, scoring=scoring, shooting=shooting, home_score=hs, away_score=as_, x=x, y=y, text=text, value=value)


def run(plays):
    g = dict(home_id=H, away_id=A)
    return R.game_rows("g", pd.DataFrame(plays), box(), g)


def test_basico_troca_e_minutos():
    ps = [pl(1, 1, "12:00", "Jumpball", H, "h5", "a5"),
          pl(2, 1, "11:00", "Jump Shot", H, "h1", "h2", "h1 makes jumper (h2 assists)", 1, 1, 2, 0, value=2),
          pl(3, 1, "6:00", "Substitution", H, "h6", "h1", "h6 enters the game for h1"),
          pl(4, 1, "5:00", "Defensive Rebound", A, "a1"),
          pl(5, 1, "0:00", "End Period", None)]
    # 2º período: h6 continua, h1 volta na troca; inferência
    for i, a in enumerate(["h2", "h3", "h4", "h5", "h6"]):
        ps.append(pl(10 + i, 2, "11:00", "Personal Foul", H, a))
    for i, a in enumerate(AP[:5]):
        ps.append(pl(20 + i, 2, "11:00", "Personal Foul", A, a))
    tp, st, plr, att, gs, _ = run(ps)
    tp = pd.DataFrame(tp)
    assert (tp.valid == 1).all(), tp
    assert set(tp.status) == {"box", "inferido"}
    sec = {r["athlete"]: r["sec"] for r in plr}
    assert sec["h1"] == 360 and sec["h6"] == 360 + 720 and sec["h2"] == 1440
    assert all(r["sec_coletivo"] == 5 * 720 for r in tp.to_dict("records"))
    assert att == []
    assert gs["pts_pbp_h"] == 2


def test_completado_e_falha():
    ps = [pl(1, 1, "11:00", "Personal Foul", H, "h1"), pl(2, 1, "0:00", "End Period", None)]
    # 2º período: só 4 aparecem; h5 (em quadra no fim do 1º) não aparece → completado
    for i, a in enumerate(["h1", "h2", "h3", "h4"]):
        ps.append(pl(10 + i, 2, "10:00", "Personal Foul", H, a))
    for i, a in enumerate(AP[:3]):  # visitante: só 3, e a4/a5 aparecem depois de entrar? não → completado também
        ps.append(pl(20 + i, 2, "10:00", "Personal Foul", A, a))
    ps.append(pl(30, 2, "9:00", "Substitution", A, "a6", "a7", "a6 enters the game for a7"))  # a7 sai sem estar → falha_mais? não: a7 vira titular inferido
    tp, *_ = run(ps)
    tp = pd.DataFrame(tp).set_index(["period", "team_id"])
    assert tp.loc[(2, H), "status"] == "completado"
    # visitante: a1,a2,a3 + a7 (sai antes de entrar) = 4; completa com quem estava no fim do 1º e não aparece: a4,a5 → 6 > 5 → falha
    assert tp.loc[(2, A), "status"] == "falha_menos"
    assert tp.loc[(2, A), "valid"] == 0


def test_tres_pela_coordenada():
    assert R.is_three(dict(text="x misses jumper", x=50, y=2))
    assert not R.is_three(dict(text="x misses jumper", x=30, y=10))
    assert R.is_three(dict(text="x misses 26-foot three point jumper", x=None, y=None))


def test_troca_no_mesmo_relogio_lance_livre():
    ps = [pl(1, 1, "6:00", "Shooting Foul", A, "a1"),
          pl(2, 1, "6:00", "Free Throw - 1 of 2", H, "h1", text="h1 makes free throw 1 of 2", scoring=1, shooting=1, hs=1, value=1),
          pl(3, 1, "6:00", "Substitution", H, "h6", "h2", "h6 enters the game for h2"),
          pl(4, 1, "6:00", "Free Throw - 2 of 2", H, "h1", text="h1 makes free throw 2 of 2", scoring=1, shooting=1, hs=2, value=1),
          pl(5, 1, "0:00", "End Period", None)]
    tp, st, plr, att, gs, _ = run(ps)
    assert att == []
    st = pd.DataFrame(st)
    assert st.pts_h.sum() == 2 and st.fta_h.sum() == 2
    assert len(st) == 2  # um corte só


if __name__ == "__main__":
    for f in [v for k, v in dict(globals()).items() if k.startswith("test_")]:
        f(); print("ok", f.__name__)
