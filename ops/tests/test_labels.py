import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from labels import disp, klass  # noqa: E402


def test_display_labels_only():
    assert klass("Convergência forte") == "Destaque principal"
    assert klass("Convergência moderada") == "Destaque secundário"
    assert klass("Sinais em conflito") == "Sinais em conflito"
    h = ("<h3>Destaques prioritários · convergência forte (2)</h3><span class='chip'>Convergência moderada</span>"
         "<p>Nenhuma convergência forte na rodada.</p> forte ≥ 1,00; moderada ≥ 0,50")
    out = disp(h)
    assert "onvergência forte" not in out and "onvergência moderada" not in out
    assert "Destaques principais (2)" in out and "Destaque secundário" in out
    assert "Nenhum destaque principal na rodada" in out and "destaque principal ≥ 1,00; secundário ≥ 0,50" in out
