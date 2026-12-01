"""Rótulos de exibição (Eduardo, 01/12 18h03Z): 'Convergência forte/moderada' viram
'Destaque principal/secundário' em tudo que o usuário lê. Critérios e nomes internos dos
registros (coluna klass dos CSVs, ledgers) continuam iguais: isto é só texto de tela."""

KLASS = {"Convergência forte": "Destaque principal", "Convergência moderada": "Destaque secundário"}
STRENGTH = {"forte": "principal", "moderada": "secundário"}

# do mais específico para o mais genérico
_PHRASES = [
    ("Destaques prioritários · convergência forte (", "Destaques principais ("),
    ("Destaques secundários · convergência moderada (", "Destaques secundários ("),
    ("Nenhuma convergência forte ou moderada neste jogo", "Nenhum destaque principal ou secundário neste jogo"),
    ("Nenhuma convergência forte na rodada", "Nenhum destaque principal na rodada"),
    ("chegou a convergência (forte ou moderada)", "chegou a destaque (principal ou secundário)"),
    ("<b>forte ≥ 1,00</b>, <b>moderada ≥ 0,50</b>", "<b>destaque principal ≥ 1,00</b>, <b>secundário ≥ 0,50</b>"),
    ("forte ≥ 1,00; moderada ≥ 0,50", "destaque principal ≥ 1,00; secundário ≥ 0,50"),
    ("forte ≥ 1,00, moderada ≥ 0,50", "destaque principal ≥ 1,00, secundário ≥ 0,50"),
    ("incoerente impede ‘forte’", "incoerente impede ‘destaque principal’"),
    ("todas as fortes primeiro, depois todas as moderadas", "todos os destaques principais primeiro, depois os secundários"),
    ("Por que a convergência moderada saiu com probabilidade média maior que a forte",
     "Por que o destaque secundário saiu com probabilidade média maior que o principal"),
    ("Por que a probabilidade média da convergência moderada ficou acima da forte",
     "Por que a probabilidade média do destaque secundário ficou acima da do principal"),
    ("Convergência moderada sai com probabilidade média maior que a forte",
     "Destaque secundário sai com probabilidade média maior que o principal"),
    ("Convergência moderada × forte", "Destaque secundário × principal"),
    ("probabilidade média moderada &gt; forte", "probabilidade média secundário &gt; principal"),
    ("probabilidade média moderada > forte", "probabilidade média secundário > principal"),
    ("Convergência forte", "Destaque principal"),
    ("Convergência moderada", "Destaque secundário"),
    ("convergência forte", "destaque principal"),
    ("convergência moderada", "destaque secundário"),
]


def disp(text):
    """Troca os rótulos antigos pelos de exibição num texto/HTML pronto."""
    if not isinstance(text, str):
        return text
    for a, b in _PHRASES:
        text = text.replace(a, b)
    return text


def klass(k):
    return KLASS.get(k, k)
