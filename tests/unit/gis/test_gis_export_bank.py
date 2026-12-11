# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco B de «Capas a GeoPackage…» con datos inventados (spec 028, T29; CE-028-07; RF-028-22).

``tests/banco/b/test_gis_export.py`` solo lo ejecuta el arnés de los bancos con el banco real. Aquí se comprueba, en el «verde», que se omite sin la variable y sus ayudas (la misma
rejilla, la ventana del proyecto, el fondo de la corta, la igualdad bit a bit y la lectura del fichero privado), con datos inventados."""

from __future__ import annotations

import contextlib
import io
import os
import unittest
from unittest import mock

import numpy as np

from tests.banco.b import test_gis_export as bank
from tests.support.bank_folder import BankShapeError
from tests.support.package import import_geoblender

grid_mod = import_geoblender("gis.grid")


class SkippedTest(unittest.TestCase):
    def test_it_is_skipped_without_the_variable_and_says_how_to_run_it(self) -> None:
        """CE-028-07: sin ``GEOBLENDER_BANK_B_DIR`` la comparación se omite con la orden que la activa."""
        environ = {key: value for key, value in os.environ.items() if key != bank.ENV}
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.GisExportBankTest)
        result = unittest.TestResult()
        with mock.patch.dict(os.environ, environ, clear=True), contextlib.redirect_stderr(io.StringIO()):
            suite.run(result)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(result.testsRun, 0)
        ((_, reason),) = result.skipped
        self.assertIn("OMITIDO: b", reason)
        self.assertIn("tools/check.py --banco", reason)


class HelpersTest(unittest.TestCase):
    grid = grid_mod.Grid(1000.25, 2000.75, 0.5, 0.5, 40, 30)

    def test_a_same_grid(self) -> None:
        """CE-028-07: dos rejillas son la misma con su origen escrito con otros decimales, y no si cambia la forma o el origen."""
        self.assertTrue(bank.same_grid(self.grid, grid_mod.Grid(1000.2500001, 2000.75, 0.5, 0.5, 40, 30)))
        self.assertFalse(bank.same_grid(self.grid, grid_mod.Grid(1000.25, 2000.75, 0.5, 0.5, 41, 30)))
        self.assertFalse(bank.same_grid(self.grid, grid_mod.Grid(1000.75, 2000.75, 0.5, 0.5, 40, 30)))

    def test_b_the_window_of_the_project(self) -> None:
        """CE-028-07: la caja de lo excavado con su margen, ajustada hacia fuera al paso de celda; sin nada excavado, el rechazo."""
        mask = np.zeros(self.grid.shape, dtype=bool)
        mask[10:12, 4:9] = True
        self.assertEqual(bank.window_of(self.grid, mask, 3.0, 1.0), (999.0, 1991.0, 1008.0, 1999.0))
        with self.assertRaises(BankShapeError):
            bank.window_of(self.grid, np.zeros(self.grid.shape, dtype=bool), 3.0, 1.0)

    def test_c_the_floor_is_the_largest_flat_below_the_ground(self) -> None:
        """CE-028-07: el fondo es la mayor meseta a su cota por debajo del terreno; sin ninguna, el rechazo."""
        ground = np.full((10, 10), 300.0)
        pit = ground.copy()
        pit[1:3, 1:3] = 280.0
        pit[5:9, 5:9] = 280.02
        pit[0, 9] = 280.0
        found = bank.floor_mask(pit, ground, 280.0)
        self.assertEqual(int(found.sum()), 16)
        self.assertTrue(found[5:9, 5:9].all())
        with self.assertRaises(BankShapeError):
            bank.floor_mask(pit, ground, 250.0)

    def test_d_same_bits(self) -> None:
        """CE-028-07: la igualdad de las coordenadas es bit a bit."""
        a = np.array([[700000.125, 4400000.5, 310.25]])
        self.assertTrue(bank.same_bits(a, a.copy()))
        self.assertFalse(bank.same_bits(a, a + 1e-9))
        self.assertFalse(bank.same_bits(a, a[:, :2]))


class PrivateFileTest(unittest.TestCase):
    def test_the_parameters_and_the_shape(self) -> None:
        """CE-028-07: los parámetros (cifras inventadas) y la forma del fichero privado; un patrón de pit sin el grupo de su fondo se rechaza."""
        found = bank.Params.from_mapping({"crs_epsg": 25830, "vertical_epsg": 5782, "cota_fondo_m": 300, "altura_banco_m": 10, "talud_deg": 55, "berma_m": 4, "celda_m": 1,
                                          "margen_m": 50, "desfase_m": 0.2, "simplificacion_m": 1})
        self.assertEqual((found.crs_epsg, found.floor_m, found.height_m, found.pad_m), (25830, 300.0, 10.0, 50.0))
        layout = bank.Layout.from_mapping({"patron_terreno": "(?i)^t\\.tif$", "patron_pit": "(?i)^p_(?P<fondo>\\d+)\\.tif$", "excluir_carpetas": "(?i)viejo"})
        self.assertEqual(layout.pit.match("P_300.tif").group("fondo"), "300")
        with self.assertRaises(BankShapeError):
            bank.Layout.from_mapping({"patron_terreno": "t", "patron_pit": "p", "excluir_carpetas": "v"})


if __name__ == "__main__":
    unittest.main()
