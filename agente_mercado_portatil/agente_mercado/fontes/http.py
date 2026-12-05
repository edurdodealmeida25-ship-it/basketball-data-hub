import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request


def get(url, params=None, headers=None, tentativas=3):
    """GET JSON com até 3 tentativas em 429/5xx. Devolve (dados, cabeçalhos, status)."""
    q = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None}, safe=",:")
    u = f"{url}?{q}" if q else url
    h = {"Accept": "application/json", "Accept-Encoding": "identity", "User-Agent": "agente-mercado/0.1", **(headers or {})}
    for i in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=40) as resp:
                return json.loads(resp.read().decode("utf-8")), dict(resp.headers), resp.status
        except urllib.error.HTTPError as e:
            corpo = e.read().decode("utf-8", "ignore")[:300]
            if e.code in (429, 500, 502, 503, 504) and i < tentativas - 1:
                time.sleep(2 * (i + 1))
                continue
            return {"erro": corpo}, dict(e.headers or {}), e.code
    return {"erro": "sem resposta"}, {}, 0


def chave(*nomes):
    for n in nomes:
        v = os.environ.get(n)
        if v:
            return v
    return None
