# SPDX-License-Identifier: GPL-3.0-or-later
"""Habilitar Geoblender de cero no importa lo que se difiere al primer uso (spec 031, T52; RNF-001-03 de la spec 001: habilitar ≤ 0,57 s).

El guardián del árbol sintáctico (``tests/unit/architecture/test_lazy_registration.py``) ve los imports de nivel de módulo; este ve además lo que ``register()`` llamara y lo importara
de paso: habilita la extensión de cero y mira ``sys.modules``. Lo mide con cifra ``tests/rendimiento/blender/perf_registration.py``. Se ejecuta con ``tools/run_blender_tests.py``.
"""

import unittest

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.deferred_modules import DEFERRED_T52


class DeferredAtEnableTest(unittest.TestCase):
    def loaded(self) -> set[str]:
        """Los módulos de la extensión importados ahora, sin el prefijo de la copia de pruebas."""
        prefix = module_name() + "."
        return {name.removeprefix(prefix) for name in blender_ext.loaded_modules()}

    def test_enabling_twice_does_not_import_what_is_left_for_first_use(self) -> None:
        """RNF-001-03 (spec 001), spec 031 T52, principio 8: habilitar de cero no importa ningún módulo de :data:`DEFERRED_T52`; deshabilitar y volver a habilitar sobre los mismos
        módulos (como en las preferencias) tampoco, y registra lo mismo."""
        with blender_ext.fresh():
            for turn in ("de cero", "otra vez"):
                with self.subTest(vez=turn):
                    blender_ext.enable()
                    self.assertTrue(blender_ext.is_enabled())
                    self.assertEqual(sorted(set(DEFERRED_T52) & self.loaded()), [])
                    blender_ext.disable()
                    self.assertFalse(blender_ext.is_enabled())


if __name__ == "__main__":
    unittest.main()
