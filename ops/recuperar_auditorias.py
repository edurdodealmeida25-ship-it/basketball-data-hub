"""Reprocessamento limitado aos registros pré-jogo de dezembro, sem consultas externas."""
from pathlib import Path
import pandas as pd
import sys
import tempfile
import shutil

def incluir_final(p):
    """Somente para a reconstrução. NBA Stats player_game_logs season=2027,
    jogo 0062600001. A temporada regular (002) não inclui a final da Copa.
    """
    import hashlib
    import io
    raw=Path(__file__).with_name("copa_20261211.csv").read_bytes()
    if hashlib.sha256(raw).hexdigest() != "e5b68ad40c0ae16c27f75972a2ffa68e2489395dd289945665abbbf5d4447397":
        raise ValueError("Resultado da Copa alterado")
    q=pd.read_csv(io.BytesIO(raw),dtype={"game_id":str},parse_dates=["game_date"])
    if p.game_date.eq(pd.Timestamp("2026-12-11")).any():
        raise ValueError("Conflito com o calendário da final")
    return pd.concat([p,q],ignore_index=True)


def recuperar(root, p, modulo, nome, dias):
    livro=root/'ops'/'reconstrucao_202612'/nome
    livro.parent.mkdir(parents=True, exist_ok=True)
    presentes=set(pd.read_csv(livro).target_date.astype(str)) if livro.exists() else set()
    with tempfile.TemporaryDirectory() as td:
        temp=Path(td)/nome
        if livro.exists():
            shutil.copyfile(livro,temp)
        alterado=False
        for dia in dias:
            pasta=root/'reports'/dia
            if dia in presentes or not pasta.is_dir():
                continue
            q=p[p.game_date==pd.Timestamp(dia)]
            if q.empty or q.player_id.duplicated().any():
                raise ValueError(f'{dia} sem resultados ou identidade ambígua')
            antes=temp.stat().st_size if temp.exists() else 0
            modulo.auditar(root if nome=='camadas_auditoria.csv' else pasta,dia,p,temp)
            if not temp.exists() or temp.stat().st_size==antes:
                print(f'::notice::{nome} sem novas linhas em {dia}')
                continue
            dados=pd.read_csv(temp)
            if dia not in set(dados.target_date.astype(str)):
                raise ValueError('Data ausente no livro recuperado')
            print(nome,dia,len(dados[dados.target_date.eq(dia)]))
            alterado=True
        if alterado:
            shutil.copyfile(temp,livro)

if __name__=='__main__':
    import leitura, pos_escalacao, camadas, potential
    root=Path(sys.argv[1])
    p,_=potential.load(sys.argv[2],sys.argv[3])
    p=incluir_final(p)
    falhas=[]
    for modulo,nome in [(leitura,'leitura_auditoria.csv'),(pos_escalacao,'posesc_auditoria_v2.csv'),(camadas,'camadas_auditoria.csv')]:
        try:
            recuperar(root,p,modulo,nome,[f'2026-12-{n:02d}' for n in range(11,16)])
        except Exception as exc:
            falhas.append(nome)
            print(f'::error::{nome} falhou na recuperação: {exc}')
    if falhas:
        raise SystemExit(', '.join(falhas))
