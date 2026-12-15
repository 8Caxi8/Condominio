"""Migração única: acrescenta a coluna 'registado' a um movimentos.csv antigo.

A data de registo de cada linha vem do histórico do git: o commit em que a
linha apareceu pela primeira vez no ficheiro. Linhas que nunca foram
"commitadas" recebem o momento atual (foram lançadas depois do último commit).

Uso:  python3 -m condo.migrar db/movimentos.csv
Escreve db/movimentos.migrado.csv e mostra um relatório. O original não é
alterado: confira o relatório e só depois substitua o ficheiro.
"""
import csv
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .manager import CAMPOS

ANTIGOS = CAMPOS[:-1]   # cabeçalho sem 'registado'


def primeiro_commit(ficheiro: Path, row: dict) -> str | None:
    """Data do primeiro commit em que aparece uma linha com a mesma
    data, tipo, ref e fração (o resto da linha pode ter sido editado
    depois, p. ex. 'Daniel' -> 'daniel')."""
    padrao = ",".join([re.escape(row["data"]), re.escape(row["tipo"]),
                       re.escape(row["ref"]), "[^,]*",
                       re.escape(row["fracao"])]) + ","
    try:
        out = subprocess.run(
            ["git", "log", "--reverse", f"-G^{padrao}",
             "--date=format-local:%Y-%m-%dT%H:%M:%S", "--format=%cd",
             "--", ficheiro.name],
            cwd=ficheiro.parent, capture_output=True, text=True, check=True,
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return None
    return out[0] if out else None


def migrar(ficheiro: Path) -> Path:
    with open(ficheiro, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames == CAMPOS:
            sys.exit(f"{ficheiro} já tem a coluna 'registado'.")
        if reader.fieldnames != ANTIGOS:
            sys.exit(f"cabeçalho inesperado em {ficheiro}")
        linhas = [r for r in reader if any(r.values())]   # sem linhas vazias

    agora = datetime.now().isoformat(timespec="seconds")
    print(f"{'linha':<6}{'data':<12}{'tipo':<13}{'ref':<13}{'fr':<3}"
          f"{'registado':<21}origem")
    for n, row in enumerate(linhas, start=2):
        quando = primeiro_commit(ficheiro, row)
        origem = "git"
        if quando is None:
            quando, origem = agora, "sem commit → agora"
        row["registado"] = quando
        print(f"{n:<6}{row['data']:<12}{row['tipo']:<13}{row['ref']:<13}"
              f"{row['fracao']:<3}{quando:<21}{origem}")

    destino = ficheiro.with_suffix(".migrado.csv")
    with open(destino, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS)
        writer.writeheader()
        writer.writerows(linhas)
    print(f"\nEscrito {destino}. Confira e depois:\n"
          f"  mv {destino} {ficheiro}")
    return destino


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("uso: python3 -m condo.migrar CAMINHO/movimentos.csv")
    migrar(Path(sys.argv[1]))