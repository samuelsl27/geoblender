# SPDX-License-Identifier: GPL-3.0-or-later
"""Ninguna prueba ni comprobación puede escribir en el NAS por la variable del puesto de
quien publica (``GEOBLENDER_NAS_ESPEJO``; spec 007, RF-007-17: de ella sale el destino
del espejo).

Los entornos de las órdenes (``gbtools.blender``) y el de las pruebas la cambian de nombre
a ``GEOBLENDER_NAS_VIGILADO``, que la publicación no lee: así nada la toma como destino, y
la regla EXP-01 sigue vigilando que esa ruta no esté escrita en el código.
"""

import ast
import os
import unittest
from pathlib import Path

from tests.support import network
from tests.support.repo import ROOT, tools_on_path

tools_on_path()

import publish  # noqa: E402
from gbtools import blender, layout  # noqa: E402
from gbtools.rules import platform  # noqa: E402

MIRROR, WATCHED = layout.ENV_NAS_MIRROR, layout.ENV_NAS_WATCHED
# Una carpeta inventada, con letra de unidad que no se usa.
NAS = "Q:\\\\carpeta-inventada\\\\espejo-inventado"


class NeutralEnvironmentTest(unittest.TestCase):
    def test_the_environments_of_the_commands_lose_the_destination(self) -> None:
        """RF-007-17: el Python de Blender y el Blender que lanzan las herramientas no reciben el destino del espejo (con cualquier mayúscula), y su valor queda en la variable vigilada; el entorno de partida no cambia."""
        self.assertNotEqual(MIRROR, WATCHED)
        for name in (MIRROR, MIRROR.lower()):
            base = {name: NAS, "OTRA": "x"}
            for env in (blender.python_env(ROOT, base), blender.isolated_env(ROOT / "perfil", base)):
                with self.subTest(variable=name, blender="BLENDER_USER_RESOURCES" in env):
                    self.assertEqual([key for key in env if key.upper() == MIRROR], [])
                    self.assertEqual((env[WATCHED], env["OTRA"]), (NAS, "x"))
            self.assertEqual(base, {name: NAS, "OTRA": "x"})
        self.assertNotIn(WATCHED, blender.python_env(ROOT, {MIRROR: ""}))
        self.assertEqual(blender.python_env(ROOT, {WATCHED: NAS})[WATCHED], NAS)

    def test_the_test_process_has_no_destination(self) -> None:
        """RF-007-17: el proceso que ejecuta las pruebas, también sin ``tools/check.py``, no tiene el destino del espejo: lo quita ``tests/__init__.py``."""
        self.assertEqual([key for key in os.environ if key.upper() == MIRROR], [])

    def test_the_publication_never_reads_the_watched_variable(self) -> None:
        """RF-007-17: la publicación no toma como destino la variable vigilada."""
        self.assertIsNone(publish.resolve_destination(None, {WATCHED: NAS}))

    def test_the_watched_path_is_still_guarded(self) -> None:
        """RF-007-04 / EXP-01: con el valor en la variable vigilada, la ruta del NAS sigue prohibida en el código y una carpeta de pruebas de red dentro del espejo sigue rechazada."""
        found = platform.forbidden_paths(ROOT, {WATCHED: NAS})
        self.assertTrue(any(item.pattern.search("x = 'carpeta-inventada/espejo-inventado/x'") for item in found))
        with self.assertRaises(ValueError):
            network.net_test_dir({network.NET_TEST_DIR_ENV: NAS + "\\\\pruebas", WATCHED: NAS})

    def test_every_call_to_the_publication_gives_its_environment(self) -> None:
        """RF-007-17: en ninguna prueba se llama a ``publish.main`` sin su entorno (con el del proceso podría tomar el destino de verdad)."""
        calls: list[tuple[str, int, bool]] = []
        for path in sorted((ROOT / "tests").rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            if "publish.main" not in text:
                continue
            for node in ast.walk(ast.parse(text, filename=str(path))):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "main"
                        and isinstance(node.func.value, ast.Name) and node.func.value.id == "publish"):
                    calls.append((Path(path).name, node.lineno, "environ" in {item.arg for item in node.keywords}))
        self.assertTrue(calls)
        self.assertEqual([call for call in calls if not call[2]], [])


if __name__ == "__main__":
    unittest.main()
