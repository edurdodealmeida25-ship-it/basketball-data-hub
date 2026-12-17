"""Teste histórico isolado. Estes horários simulam o relógio do executor."""
from risco import avaliar, prever
import pandas as pd
from pathlib import Path
import sys, json

if __name__ == '__main__':
    if sys.argv[1]=='captura':
        arquivo=Path('registros/reports/2026-12-15/BDH_2026-12-15_T30_SOMBRA_M_20261216T001916Z.csv')
        quadro=prever(pd.read_csv(arquivo),pd.Timestamp('2026-12-16T00:20Z'))
        assert len(quadro)==13
        quadro.to_csv('historico.csv',index=False)
    else:
        livro=pd.read_csv('registros/ledger/2026-12-15.csv')
        dados=pd.read_csv('historico.csv')
        lote=dados.assign(recebido='2026-12-16T00:21Z')
        invalido=dados.assign(recebido=dados.start_utc,v3_min=0)
        assert avaliar(invalido,livro)['avaliados']==0
        rel=avaliar(pd.concat([lote,lote,invalido]),livro)
        assert rel==avaliar(lote,livro)
        assert rel['avaliados']==13 and rel['pendentes']==0 and rel['erros_6min']==4
        print('Histórico isolado',json.dumps(rel))
