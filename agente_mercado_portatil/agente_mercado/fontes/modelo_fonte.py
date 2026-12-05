"""MODELO para plugar a API de odds que o seu projeto já usa. Copie para fontes/minha_api.py, preencha e registre em
fontes/__init__.py (FONTES). Regras:
  - Uma cotação por casa × mercado × linha × seleção.
  - mercado: moneyline | spread | total | team_total_home | team_total_away | prop:<tipo> (tipo = chave de 'props' do esporte).
  - selecao: home | away | draw (moneyline/spread) ou over | under (totais e props).
  - linha: spread do ponto de vista da SELEÇÃO (mandante -5.5 e visitante +5.5); total/prop = a linha.
  - casa: use 'pinnacle' e 'betfair_ex_eu' (ou ponha o nome que a sua API usa em 'afiadas' no config/esportes.json).
  - odd decimal (americana: +150 -> 2.50; -110 -> 1.909).
"""
NOME = "minha_api"


def capturar(ec, opcoes):
    out = []
    # dados = chamar_sua_api(...)
    # for jogo in dados:
    #     for casa, mercado, selecao, linha, odd in ...:
    #         out.append({"fonte": NOME, "casa": casa, "evento_id": jogo["id"], "esporte": opcoes["esporte"],
    #                     "mandante": jogo["home"], "visitante": jogo["away"], "inicio_utc": jogo["start_utc"],
    #                     "mercado": mercado, "jogador": None, "selecao": selecao, "linha": linha, "odd": odd})
    return out, {"fonte": NOME, "chamadas": 1}


def americana_para_decimal(a):
    a = float(a)
    return round(1 + (a / 100 if a > 0 else 100 / -a), 4)
