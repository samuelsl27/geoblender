# SPDX-License-Identifier: GPL-3.0-or-later
"""«Curvas y líneas de rotura del diseño…», donde se busca (spec 028, T46; hallazgo 6 del H3; HU-028-3; RF-028-20, RF-028-23; UI-06, UI-13),
**sin proyecto** (el diálogo y lo exportado, con un proyecto, en ``milestone_gis_export_breaklines.py``).

- RF-028-23 (a): la orden tiene **una** definición, con su casa en Proyecto ▸ Intercambio ▸ Exportar ▸ Terreno y SIG, y dos accesos
  cruzados (↗, la misma orden): Diseño ▸ Exportar (el último grupo del menú) y Topografía ▸ Exportar, justo tras «Capas a GeoPackage…».
- RF-028-23, UI-13 (b): los dos menús la dibujan con su rótulo y la marca ↗, entregada (sin «Disponible en …»), y es la clase real.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import unittest
from types import ModuleType
from typing import Any

import bpy

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.fake_layout import FakeLayout, draw

EXPORT = "geoblender.gis_export_breaklines"
GPKG = "geoblender.gis_export_gpkg"
HOME = "GEOBLENDER_MT_io_export"
DESIGN = "GEOBLENDER_MT_ui_design"
TOPOGRAPHY = "GEOBLENDER_MT_ui_topography"
LABEL = "Curvas y líneas de rotura del diseño…"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _group(shown: FakeLayout, title: str) -> list[Any]:
    """Los comandos dibujados del grupo de rótulo ``title`` de un menú, en su orden."""
    start = next(index for index, item in enumerate(shown.items) if item.kind == "label" and item.text == title)
    group = [item for item in shown.items[start + 1:] if item.kind in ("operator", "menu", "label")]
    return group[:next((n for n, item in enumerate(group) if item.kind == "label"), len(group))]


class ExportBreaklinesMenusTest(unittest.TestCase):
    """Con la extensión habilitada y sin proyecto: el catálogo y los dos menús."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.load_file()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.commands = _module("bl.ui.commands")
        cls.i18n = _module("core.i18n")
        cls.op_module = _module("bl.ops.gis_breaklines")

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def test_a_one_definition_and_two_cross_accesses(self) -> None:
        """RF-028-23: una sola definición (su casa, Exportar ▸ Terreno y SIG) y dos accesos cruzados, en Diseño ▸ Exportar y en Topografía ▸
        Exportar tras «Capas a GeoPackage…»."""
        catalog = self.commands.catalog()
        command = catalog.commands[EXPORT]
        self.assertEqual((command.home, command.home_group, command.entry, command.label_es), (HOME, "Terrain and GIS", "R-61", LABEL))
        places = {(menu_id, group.label): [(item.key, item.cross) for item in group.items if not item.separator]
                  for menu_id, menu in catalog.menus.items() for group in menu.groups
                  if any(item.key == EXPORT for item in group.items)}
        self.assertEqual(sorted(places), sorted([(HOME, "Terrain and GIS"), (DESIGN, "Export"), (TOPOGRAPHY, "Export")]))
        self.assertIn((EXPORT, False), places[(HOME, "Terrain and GIS")])
        self.assertEqual(places[(DESIGN, "Export")], [(EXPORT, True)])
        topography = [key for key, _cross in places[(TOPOGRAPHY, "Export")]]
        self.assertEqual(topography[topography.index(GPKG) + 1], EXPORT)
        self.assertIn((EXPORT, True), places[(TOPOGRAPHY, "Export")])
        self.assertEqual(catalog.menus[DESIGN].groups[-1].label, "Export", "el último grupo de Diseño")

    def test_b_both_menus_draw_the_real_order(self) -> None:
        """RF-028-23, UI-13: Diseño ▸ Exportar y Topografía ▸ Exportar dibujan la orden real, con su rótulo y la marca ↗, entregada."""
        cls = self.commands.registered_class(EXPORT)
        self.assertIs(cls, self.op_module.GEOBLENDER_OT_gis_export_breaklines)
        self.assertFalse(self.commands.is_provisional(cls))
        for menu_id, before in ((DESIGN, None), (TOPOGRAPHY, "Capas a GeoPackage…")):
            with self.subTest(menu=menu_id):
                group = _group(draw(getattr(bpy.types, menu_id), bpy.context), "Exportar")
                found = [item for item in group if item.target == EXPORT]
                self.assertEqual(len(found), 1, [item.text for item in group])
                self.assertEqual(found[0].text, "↗ " + LABEL)
                self.assertTrue(found[0].enabled)
                if before is not None:
                    self.assertEqual(group[group.index(found[0]) - 1].text, before)
                self.assertFalse([item.text for item in group if item.text.startswith("Disponible en")])


if __name__ == "__main__":
    unittest.main()
