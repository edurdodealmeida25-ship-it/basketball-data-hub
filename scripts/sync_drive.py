"""BDH V7 experimental — envio de bases e resultados ao Google Drive (pasta do BDH).

NÃO EXECUTADO na homologação: depende de uma conta de serviço com acesso à pasta, guardada
como segredo (variável GDRIVE_SERVICE_ACCOUNT_JSON). Nunca grave credenciais no repositório.
Requer: pip install google-api-python-client google-auth
Não sobrescreve: cada envio cria um arquivo novo, com o run_id no nome, preservando os anteriores.
"""
import argparse
import json
import os
from pathlib import Path

FOLDERS = dict(dados="1fOnBlG6zd6ofsTAN5mvEOZX5RI04LcF2", auditorias="1Q67slP9Uksl2zzRw6sJb-siwDAGIk5Bs",
               relatorios="1qe0P1iUuJzp5jfGojrKb4N931qhSwlCa", versoes="1_4FsZFvrN-YXG2_Lqw7CTchdqSkRigcE")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", choices=FOLDERS, required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("files", nargs="+")
    z = ap.parse_args()
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    info = json.loads(os.environ["GDRIVE_SERVICE_ACCOUNT_JSON"])
    creds = service_account.Credentials.from_service_account_info(info, scopes=["https://www.googleapis.com/auth/drive.file"])
    drive = build("drive", "v3", credentials=creds)
    for f in map(Path, z.files):
        name = f"{f.stem}__{z.run_id}{f.suffix}"
        r = drive.files().create(body=dict(name=name, parents=[FOLDERS[z.folder]]), media_body=MediaFileUpload(str(f)), fields="id,name").execute()
        print(json.dumps(r))


if __name__ == "__main__":
    main()
