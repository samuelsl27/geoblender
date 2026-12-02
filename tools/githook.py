# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que ejecutan los ganchos de git de ``tools/githooks`` (constitución, principio 7: en
el código no entran datos de clientes). No se llama a mano: lo lanza git.

::

    githook.py commit-msg <fichero del mensaje>
    githook.py pre-commit
    githook.py pre-push <remoto> <dirección>      (las referencias, por la entrada)

Códigos: 0 pasa; 1 bloqueado, también si no se puede comprobar (sin la lista de la
documentación o con cualquier error). No tiene opción ni variable que lo desactive. Lo
que hace cada gancho está en ``gbtools.upload_gate``.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True  # sin __pycache__ en el repositorio

import os  # noqa: E402
from collections.abc import Mapping, Sequence  # noqa: E402
from pathlib import Path  # noqa: E402

from gbtools import upload_gate  # noqa: E402

BLOCKED = "BLOQUEADO"
ADVICE = (
    "Los datos de clientes no entran en el código (docs/sdd/confidencialidad.md de la "
    "documentación). Quite cada hallazgo; qué es cada identificador está en las listas de "
    "docs/bancos/ de la documentación. Ante la duda es confidencial: pregunte a Samuel."
)


def _run(name: str, args: Sequence[str], root: Path, environ: Mapping[str, str], stdin: str | None) -> list[str]:
    if name == "commit-msg" and len(args) == 1:
        return upload_gate.check_message(root, Path(args[0]), environ)
    if name == "pre-commit" and not args:
        return upload_gate.check_staged(root, environ)
    if name == "pre-push" and len(args) == 2:
        text = sys.stdin.buffer.read().decode("utf-8", "replace") if stdin is None else stdin
        return upload_gate.check_push(root, args[1], text, environ=environ)
    raise upload_gate.GuardProblem(f"gancho desconocido o sin sus argumentos: {name}")


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path | None = None,
    environ: Mapping[str, str] | None = None,
    stdin: str | None = None,
) -> int:
    """``root``, ``environ`` y ``stdin`` solo los cambian las pruebas."""
    args = list(sys.argv[1:] if argv is None else argv)
    name = args.pop(0) if args else "(ninguno)"
    root = Path(__file__).resolve().parents[1] if root is None else Path(root)
    try:
        found = _run(name, args, root, os.environ if environ is None else environ, stdin)
    except upload_gate.GuardProblem as exc:
        found = [str(exc), *exc.lines]
    except Exception as exc:  # cualquier fallo bloquea: sin comprobar no pasa nada
        found = [f"el gancho no pudo comprobar: {type(exc).__name__}: {exc}"]
    if not found:
        return 0
    print(f"{BLOCKED} por el gancho {name} de Geoblender:", file=sys.stderr)
    for line in found:
        print(f"  {line}", file=sys.stderr)
    print(ADVICE, file=sys.stderr)
    return 1


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        _reconfigure = getattr(_stream, "reconfigure", None)
        if _reconfigure is not None:
            _reconfigure(errors="replace")
    sys.exit(main())
