# SPDX-License-Identifier: GPL-3.0-or-later
"""Instala los ganchos de git de ``tools/githooks`` en este repositorio, o comprueba que
siguen activos (constitución, principio 7). ``tools/publish.py`` se niega sin ellos.

Con el Python de Blender, desde la raíz del repositorio de código, una vez en cada clon (y
otra si cambian de sitio el repositorio o Blender)::

    & "<Blender>\\5.2\\python\\bin\\python.exe" -B tools/install_hooks.py
    & "<Blender>\\5.2\\python\\bin\\python.exe" -B tools/install_hooks.py --comprobar

La instalación solo escribe en ``.git``: los enlaces de ``.git/geoblender-hooks``,
``core.hooksPath`` y ``geoblender.python`` (``gbtools.upload_gate.install_hooks``). No hay
orden para quitarlos. Códigos: 0 activos; 1 no lo están; 2 uso.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from collections.abc import Mapping, Sequence  # noqa: E402
from pathlib import Path  # noqa: E402

from gbtools import repo, upload_gate  # noqa: E402

OPTION_CHECK = "--comprobar"
USAGE = f"Uso: tools/install_hooks.py [{OPTION_CHECK}]"


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path | None = None,
    python: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    """``root``, ``python`` y ``environ`` solo los cambian las pruebas."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args not in ([], [OPTION_CHECK]):
        print(USAGE, file=sys.stderr)
        return 2
    root = repo.repo_root(Path(__file__)) if root is None else Path(root)
    try:
        if not args:
            folder = upload_gate.install_hooks(root, python or Path(sys.executable), environ)
            print(f"Ganchos instalados: core.hooksPath = {folder.as_posix()}")
        problem = upload_gate.hooks_problem(root, environ)
    except (upload_gate.GuardProblem, OSError) as exc:
        problem = str(exc)
    if problem is not None:
        print(f"Los ganchos NO están activos: {problem}")
        return 1
    print("Ganchos activos: commit-msg, pre-commit y pre-push")
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        _reconfigure = getattr(_stream, "reconfigure", None)
        if _reconfigure is not None:
            _reconfigure(errors="replace")
    sys.exit(main())
