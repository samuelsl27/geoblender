# SPDX-License-Identifier: GPL-3.0-or-later
"""El guardián de los datos de clientes: el paso «clientes» de ``tools/check.py``
(constitución, principio 7).

Se ejecuta con el Python de Blender desde la raíz del repositorio, con la carpeta de la
documentación o sin ella (entonces la busca como ``tools/check_docs.py``: la de
``GEOBLENDER_DOCS_DIR`` o la carpeta madre)::

    & "<Python de Blender>" -B tools/check_client_data.py [carpeta de la documentación]

**Falla cerrado**: sin documentación, o sin una lista válida en ella, termina con 1. No tiene
ninguna opción ni variable que lo desactive.

Busca en los ficheros que git versiona (y en los nuevos que no ignora), en su ruta y en su
contenido, los patrones de la lista privada de la documentación
(``gbtools.client_data.LIST_RELPATH``): **el código no tiene ninguno**. Además, todo
fichero que no se puede revisar como texto (binario, formato de datos, imagen, documento,
comprimido o de un tipo desconocido) tiene que estar en la lista de aprobados
(``gbtools.client_data.APPROVED_RELPATH``) con su ruta y su sha256; si no, la salida
propone la fila que falta, con el motivo sin escribir. Cada hallazgo se
escribe como ``fichero:línea: [patrón]``, sin el texto que casó; qué es cada identificador
se mira en la lista. La búsqueda en un texto cualquiera es
``gbtools.client_data.search_text``. Códigos de salida: 0 sin hallazgos, 1 con hallazgos o
sin una lista válida, 2 error de uso o de entorno.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True  # sin __pycache__ en Z: (plan 001 §5.3)

import json  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402
from collections.abc import Mapping, Sequence  # noqa: E402
from pathlib import Path  # noqa: E402

from gbtools import client_data, repo  # noqa: E402

USAGE = "Uso: tools/check_client_data.py [carpeta de la documentación]"


def _documentation(args: Sequence[str], root: Path, environ: Mapping[str, str] | None) -> Path:
    """La carpeta de la documentación: la dada o la que encuentra ``repo.find_docs``."""
    if args:
        return repo.docs_root(Path(args[0]))
    found = repo.find_docs(root, os.environ if environ is None else environ)
    if found is None:
        raise repo.DocsProblem("no se ha encontrado la documentación (la carpeta madre o GEOBLENDER_DOCS_DIR)")
    return repo.docs_root(found)


def approval_advice(root: Path, files: Sequence[str], hits: Sequence[client_data.Hit]) -> list[str]:
    """Cómo aprobar cada fichero sin aprobar. Solo los de ruta sin nada prohibido (el
    hallazgo lleva su ruta sin tapar): uno con la ruta tapada no se aprueba, se quita."""
    known = set(files)
    paths = [hit.path for hit in hits if hit.ident == client_data.UNAPPROVED and hit.path in known]
    if not paths:
        return []
    lines = [
        f"{client_data.UNAPPROVED}: no se puede revisar como texto. Revíselo entero (de dónde "
        "sale y qué lleva dentro); si viene de un dato real o no se sabe de dónde viene, no "
        "se aprueba sin Samuel. Si no lleva nada de un cliente, añada su fila, con el motivo, a "
        f"«ficheros» de {client_data.APPROVED_RELPATH} de la documentación:"
    ]
    for path in paths:
        row = {"ruta": path, "sha256": client_data.fingerprint((root / path).read_bytes()),
               "motivo": "<qué es, de dónde sale y cómo se revisó>"}
        lines.append("    " + json.dumps(row, ensure_ascii=False) + ",")
    return lines


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    """``root`` y ``environ`` (el de git y el de la documentación) solo los cambian las
    pruebas."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) > 1 or (args and args[0].startswith("-")):
        print(USAGE, file=sys.stderr)
        return 2
    started = time.perf_counter()
    root = repo.repo_root() if root is None else Path(root)
    try:
        rules = client_data.load(_documentation(args, root, environ))
    except (client_data.ListProblem, repo.DocsProblem) as exc:
        print(f"Datos de clientes: NO se puede comprobar, y sin comprobar es un fallo: {exc}")
        return 1
    try:
        files = client_data.tracked_files(root, environ)
    except OSError as exc:
        print(f"Datos de clientes: NO se puede comprobar: {exc}", file=sys.stderr)
        return 2
    hits = client_data.scan(root, rules, files)
    for hit in hits:
        print(hit)
    advice = approval_advice(root, files, hits)
    for line in advice:
        print(line)
    seconds = f"{time.perf_counter() - started:.1f}".replace(".", ",")
    summary = f"{len(files)} ficheros y {len(rules.patterns)} patrones en {seconds} s"
    if hits:
        print(
            f"Datos de clientes: {len(hits)} hallazgos ({summary}). Los datos de clientes "
            "no entran en el código: quite cada uno o llévelo a la documentación; qué es "
            f"cada identificador está en {client_data.LIST_RELPATH} de la documentación."
        )
        return 1
    print(f"Datos de clientes: correcto, 0 hallazgos ({summary})")
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(_stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    sys.exit(main())
