"""Run once from a trusted admin terminal. Never prints or saves key material."""
import base64
import os
import secrets
import subprocess

REPO = 'edurdodealmeida25-ship-it/basketball-data-hub'
NAME = 'BDH_T60_LAB_AES_V1'


def gh(*args, data=None):
    env = {k:v for k,v in os.environ.items() if k not in ('GH_DEBUG','DEBUG','GH_HOST')}
    env.update(GH_PROMPT_DISABLED='1', GH_HOST='github.com')
    return subprocess.run(['gh', *args], input=data, stdout=subprocess.PIPE,
                          check=True, env=env, timeout=60).stdout.decode().splitlines()


def provision():
    names = gh('api', '--paginate', f'repos/{REPO}/actions/secrets',
               '--jq', '.secrets[].name')
    if NAME in names:
        print('Segredo já cadastrado. Valor preservado.')
        return
    gh('api', f'repos/{REPO}/actions/secrets/public-key', '--jq', '.key_id')
    gh('secret', 'set', NAME, '--repo', REPO,
       data=base64.b64encode(secrets.token_bytes(32)))
    if gh('api', f'repos/{REPO}/actions/secrets/{NAME}', '--jq', '.name') != [NAME]:
        raise RuntimeError('Cadastro sem confirmação')
    print('Cadastro confirmado pelo nome.')


if __name__ == '__main__':
    try:
        provision()
    except subprocess.SubprocessError:
        raise SystemExit('GitHub não confirmou o cadastro. Verifique a permissão Secrets.')
