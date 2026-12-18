"""Hook Stop do Claude Code: roda os testes do BDH quando o Claude vai encerrar.

Se algum teste falhar, sai com código 2 e devolve o erro ao Claude, que segue corrigindo
em vez de parar. Depois de 3 rodadas seguidas com falha na mesma sessão, deixa parar e
avisa, para não ficar em laço. Os comandos vêm de .claude/testes.txt (um por linha), para
cada branch declarar os próprios testes. Se um comando não conseguir rodar (módulo faltando
no ambiente, nenhum teste encontrado), avisa sem bloquear.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

LIMITE = 3
RAIZ = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


def comandos():
    """Linhas de .claude/testes.txt; sem o arquivo, os testes do main."""
    arq = RAIZ / ".claude" / "testes.txt"
    linhas = arq.read_text().splitlines() if arq.exists() else [
        "python -m unittest -q test_nba_batch", "python -m unittest discover -q -s nba_audit"]
    for linha in linhas:
        linha = linha.strip()
        if linha and not linha.startswith("#"):
            cmd = shlex.split(linha)
            if cmd[0] in ("python", "python3"):
                cmd[0] = sys.executable
            yield cmd


def nao_rodou(saida):
    """Nenhum teste encontrado, ou falta um pacote de fora do repositório (não um módulo do BDH)."""
    if "NO TESTS RAN" in saida or "no tests ran" in saida:
        return True
    faltando = re.findall(r"No module named '([\w.]+)'", saida)
    if not faltando:
        return False
    arquivos = set(p.as_posix() for p in RAIZ.rglob("*.py") if ".git" not in p.parts)
    for ref in ("HEAD", "origin/main"):  # módulo apagado ou renomeado também é erro de código
        try:
            arquivos |= set(subprocess.run(["git", "ls-tree", "-r", "--name-only", ref], cwd=RAIZ,
                                           capture_output=True, text=True).stdout.splitlines())
        except OSError:
            pass
    for nome in faltando:
        raiz = nome.split(".")[0]
        if any(Path(a).stem == raiz or raiz in Path(a).parts[:-1] for a in arquivos):
            return False  # módulo do próprio repositório: é erro de código, não de ambiente
    return True


def main():
    try:
        dados = json.load(sys.stdin)
    except Exception:
        dados = {}
    contador = Path(tempfile.gettempdir()) / f"bdh-stop-{dados.get('session_id', 'sem-sessao')}"
    falhas, sem_rodar = [], []
    for cmd in comandos():
        try:
            r = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as erro:
            sem_rodar.append(f"{shlex.join(cmd[1:])}: {erro}")
            continue
        saida = r.stdout + r.stderr
        if r.returncode != 0 and nao_rodou(saida):
            sem_rodar.append(f"{shlex.join(cmd[1:])}: não rodou neste ambiente")
        elif r.returncode != 0:
            falhas.append(f"$ {shlex.join(cmd[1:])}\n{saida[-3000:]}")

    if sem_rodar:
        print("Testes que não rodaram (avise no relatório):\n" + "\n".join(sem_rodar), file=sys.stderr)
    if not falhas:
        contador.unlink(missing_ok=True)
        return 0

    rodadas = int(contador.read_text()) + 1 if contador.exists() else 1
    if rodadas > LIMITE:
        contador.unlink(missing_ok=True)
        print(f"Testes do BDH ainda falham depois de {LIMITE} rodadas de correção. "
              "Parando: diga ao Eduardo quais testes falham e por quê.", file=sys.stderr)
        return 0
    contador.write_text(str(rodadas))
    print(f"Testes do BDH falharam (rodada {rodadas} de {LIMITE}). Corrija antes de encerrar; "
          "não pule, desative ou apague teste.\n\n" + "\n\n".join(falhas), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
