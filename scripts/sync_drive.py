"""BDH V7.1 — envio de bases, boletins e resultados ao Google Drive (pasta do BDH).

NÃO EXECUTADO na homologação: depende de credenciais que só o dono da pasta pode criar.
Usa OAuth do próprio usuário (segredos GDRIVE_CLIENT_ID, GDRIVE_CLIENT_SECRET, GDRIVE_REFRESH_TOKEN),
porque conta de serviço não tem cota para gravar em pasta pessoal do Drive.
Nunca grave credenciais no repositório. Não sobrescreve: cada envio cria um arquivo novo com o run_id no nome.
"""
import argparse
import json
import os
from pathlib import Path

import requests

FOLDERS = dict(dados="1fOnBlG6zd6ofsTAN5mvEOZX5RI04LcF2", auditorias="1Q67slP9Uksl2zzRw6sJb-siwDAGIk5Bs",
               relatorios="1qe0P1iUuJzp5jfGojrKb4N931qhSwlCa", versoes="1_4FsZFvrN-YXG2_Lqw7CTchdqSkRigcE")


def token():
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data=dict(
        client_id=os.environ["GDRIVE_CLIENT_ID"], client_secret=os.environ["GDRIVE_CLIENT_SECRET"],
        refresh_token=os.environ["GDRIVE_REFRESH_TOKEN"], grant_type="refresh_token"))
    r.raise_for_status()
    return r.json()["access_token"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", choices=FOLDERS, required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("files", nargs="+")
    z = ap.parse_args()
    if not all(os.environ.get(k) for k in ("GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET", "GDRIVE_REFRESH_TOKEN")):
        raise SystemExit("Credenciais do Drive ausentes — nada foi enviado")
    h = {"Authorization": "Bearer " + token()}
    for f in map(Path, z.files):
        meta = dict(name=f"{f.stem}__{z.run_id}{f.suffix}", parents=[FOLDERS[z.folder]])
        r = requests.post("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,name,size", headers=h, timeout=300,
                          files={"metadata": (None, json.dumps(meta), "application/json"), "file": (f.name, f.read_bytes())})
        r.raise_for_status()
        print(json.dumps(r.json()))


if __name__ == "__main__":
    main()
