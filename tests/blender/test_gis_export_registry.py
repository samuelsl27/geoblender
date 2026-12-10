# SPDX-License-Identifier: GPL-3.0-or-later
"""El registro de capas exportables al habilitar y deshabilitar Geoblender (spec 028, T21; HU-028-3; RF-028-22; plan 028 §5.3 y §5.8, 3; S-3;
principio 8).

``bl`` registra en ``gis.export_registry`` las familias que declaran ``design`` (``design.export_layers``) y ``reserves``
(``reserves.export_layers``) al habilitar, y las quita al deshabilitar: no queda ninguna. Habilitar otra vez las pone igual. Se ejecuta con
``tools/run_blender_tests.py``.
"""

import importlib
import unittest
from types import ModuleType

from tests.support import blender_ext
from tests.support.blender_ext import module_name


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class ExportRegistryRegistrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        cls.addClassCleanup(blender_ext.release)

    def test_enable_registers_the_families_and_disable_removes_them(self) -> None:
        """RF-028-22, S-3, principio 8: habilitada, están las familias de ``design`` y de ``reserves`` (en cualquier orden: ``bl.ops`` registra
        ``res`` antes que ``des``), y solo ellas, con sus mismas funciones; deshabilitada, el registro queda vacío; habilitada otra vez, igual."""
        for turn in ("primera", "otra vez"):
            with self.subTest(vez=turn):
                blender_ext.enable()
                registry = _module("gis.export_registry")
                declared = (*_module("design.export_layers").EXPORT_FAMILIES, *_module("reserves.export_layers").EXPORT_FAMILIES)
                self.assertEqual({family.code: (family.label_msgid, family.lister, family.reader) for family in registry.families()},
                                 {family.code: (family.label_msgid, family.lister, family.reader) for family in declared})
                self.assertEqual(len(registry.families()), len(declared))
                blender_ext.disable()
                self.assertEqual(registry.families(), ())


if __name__ == "__main__":
    unittest.main()
