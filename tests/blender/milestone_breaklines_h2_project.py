# SPDX-License-Identifier: GPL-3.0-or-later
"""El proyecto del recorrido del hito H2 en la orden «Curvas y líneas de rotura del diseño…» (spec 028, T25; HU-028-3; RF-028-20,
RF-028-16; UI-04), como prueba de **hito** (construirlo tarda unos segundos).

``tests.support.profile_h2_project.build`` (con la otra copia del paquete, sin Blender) construye el proyecto; la extensión habilitada lo abre
con V01 activa y la orden de la T23 **ofrece** la superficie de la corta, la final y la explotación de la cantera de la 014 y el MDT de cada
avance por su nombre para una persona, con la cabeza, el pie y las rampas disponibles (ninguna con el rechazo de RF-028-17): lo que la sesión
principal recorre en pantalla en el H2.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar

import bpy

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.trees import remove_tree


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class H2ProjectInTheOrderTest(unittest.TestCase):
    """RF-028-20, RF-028-16, UI-04: el proyecto del H2, construido y abierto, en la lista de la orden de la T23."""

    built: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        from tests.support import profile_h2_project as h2  # la otra copia del paquete: solo para construirlo

        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-028h2b-"))
        cls.addClassCleanup(remove_tree, folder)
        cls.built = h2.build(folder)
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.op_module = _module("bl.ops.gis_breaklines")
        cls.i18n = _module("core.i18n")
        cls.scene_versions = _module("bl.scene.versions")
        cls.project = _module("core.project.open").open_project(cls.built.root, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.read() as conn:
            cls.v1 = _module("core.versions.read").version(conn, cls.built.versions[0])
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        self.addCleanup(lambda: self.scene_versions.set_active(bpy.context, type(self).project, None, remember=False))

    def test_the_order_offers_the_pit_the_quarry_and_the_advances(self) -> None:
        """RF-028-20, RF-028-16, UI-04: la lista de la orden en V01 tiene la corta, la final y la explotación de la cantera y los dos MDT de
        avance, cada uno con un nombre para una persona (no su dato); con cada uno, la cabeza, el pie y las rampas están disponibles (sin el
        rechazo de RF-028-17); los MDT, con las roturas de su frente aparte (T37)."""
        self.op_module.refresh_surfaces(self.project, self.v1.uid)
        offered = {name: label for name, label, _about in self.op_module.surface_items(None, None)}
        wanted = (self.built.pit, *self.built.quarry, *self.built.advances)
        self.assertEqual(len(self.built.quarry), 2)
        for surface in wanted:
            with self.subTest(surface=surface):
                self.assertIn(surface, offered)
                self.assertNotEqual(offered[surface], surface)
                state = self.op_module.state_of(self.project, self.v1.uid, surface, False)
                self.assertEqual(state.bench_refusal, "")
                self.assertEqual(state.bench_apart, surface in self.built.advances)
        print(f"  [H2] la orden ofrece: {', '.join(f'{offered[name]} ({name})' for name in wanted)}")


if __name__ == "__main__":
    unittest.main()
