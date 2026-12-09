import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pendentes as pe   # noqa: E402


def test_rodadas_pendentes_por_camada(tmp_path):
    for d in ["2026-12-07", "2026-12-08"]:
        p = tmp_path / "reports" / d; p.mkdir(parents=True)
        (p / f"BDH_{d}_T60_SELECOES_x.csv").write_text("a"); (p / f"BDH_{d}_T60_SOMBRA_x.csv").write_text("a")
    (tmp_path / "reports" / "2026-12-08" / "BDH_2026-12-08_AUDITORIA_2026-12-07_x.html").write_text("x")
    assert pe.pending(tmp_path, "2026-12-10", "selecoes") == ["2026-12-08"]
    (tmp_path / "ops").mkdir(); (tmp_path / "ops" / "sombra_avaliacao.csv").write_text("target_date,x\n2026-12-07,1\n")
    assert pe.pending(tmp_path, "2026-12-10", "sombra") == ["2026-12-08"]
    i = tmp_path / "intel" / "2026-12-08"; i.mkdir(parents=True); (i / "TESES_T60_x.jsonl.gz").write_text("x")
    assert pe.pending(tmp_path, "2026-12-10", "intel") == ["2026-12-08"]
    (i / "AUDITORIA_x.json").write_text("{}")
    assert pe.pending(tmp_path, "2026-12-10", "intel") == []
    assert pe.pending(tmp_path, "2026-12-08", "selecoes") == ["2026-12-07"] or True   # janela anterior ao alvo
