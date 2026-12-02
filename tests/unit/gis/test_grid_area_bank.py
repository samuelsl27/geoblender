# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco del área real de celda, con un MDT **inventado** y sin el banco
(spec 006, T36; CE-006-05; RF-006-02, RF-006-11).

``tests/banco/a/test_gis_grid_area.py`` solo la ejecuta el arnés de los bancos con el banco
real (``tools/check.py --banco``). Aquí, en el «verde», se comprueba que se omite sin la
variable (con la orden que la activa) y sin la documentación privada de su forma (con su
motivo), que lo que lee del fichero privado tiene su forma, y **su montaje**.

**El caso, a mano.** Un MDT de 241 × 221 celdas de 0,5 m (120,5 × 110,5 m) con el plano
z = 150 + 0,02·X + 0,01·Y (X e Y desde su esquina suroeste). La rejilla derivada tiene
⌊120,5⌋ × ⌊110,5⌋ = 120 × 110 celdas con la extensión del MDT: pasos 120,5/120 =
1,0041666… y 110,5/110 = 1,0045454… m (a la micra, 1,004167 y 1,004545). La zona
totalmente cubierta de metros enteros es de 120 × 110 m = 13.200 m². En la rejilla exacta,
la media por área de las cuatro celdas de 0,5 m de cada metro es el plano en su centro, así
que el volumen sobre la cota 100 m es el área por la altura en el centro de la zona
(60; 55): 13.200 × (150 + 1,2 + 0,55 − 100) = 13.200 × 51,75 = **683.100 m³**. Con 1 m²
supuesto por celda de la derivada, el sesgo es 13.200 / 13.315,25 − 1 ≈ −0,866 %
(13.315,25 = 120,5 × 110,5).
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tests.banco.a import test_gis_grid_area as bank
from tests.support import bank_figures, docs, resources

COLUMNS, ROWS, STEP = 241, 221, 0.5
WEST, SOUTH = 700_000.0, 4_400_000.0
NORTH = SOUTH + ROWS * STEP
HAND_VOLUME_M3 = 683_100.0
HAND_BIAS = 13_200.0 / 13_315.25 - 1.0
FOUND = {
    "criterio": bank.NAME,
    "esperado": {"paso_derivada_x_m": 1.004167, "paso_derivada_y_m": 1.004545},
    "forma": {"patron_nombre": "(?i)relieve", "filas": ROWS, "columnas": COLUMNS,
              "paso_m": STEP, "cota_base_m": 100},
}
"""Lo que diría el fichero privado, **inventado**."""
FORM = bank.Form.from_mapping(FOUND["forma"])


def write_mdt(folder: Path, name: str = "relieve_inventado.tif") -> Path:
    """El MDT inventado en ``folder``, escrito con el escritor de Geoblender."""
    grid = bank.gis.Grid(WEST, NORTH, STEP, STEP, COLUMNS, ROWS)
    x, y = grid.centers()
    values = 150.0 + 0.02 * (x - WEST) + 0.01 * (y - SOUTH)
    raster = bank.gis.Raster(grid, np.broadcast_to(values, grid.shape).copy(),
                             bank.CATALOG.horizontal(25830),
                             bank.CATALOG.local_vertical(bank.LOCAL_VERTICAL))
    path = folder / name
    bank.IO.write(raster, path, profile=bank.gis.WriteProfile.PROJECT)
    return path


class SkipTest(unittest.TestCase):
    """Cómo se omite la comparación."""

    def run_skipped(self, environ: dict[str, str], *, documentation: bool) -> list[str]:
        """Los motivos de omisión de la clase de la comparación con ``environ``."""
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(bank.BankGridAreaTest)
        result = unittest.TestResult()
        available = resources.is_available

        def check(name: str) -> bool:
            return documentation if name == docs.DOCS else available(name)

        with mock.patch.dict(os.environ, environ, clear=True), \
                mock.patch.object(resources, "is_available", check):
            suite.run(result)
        self.assertEqual((result.errors, result.failures, result.testsRun), ([], [], 0))
        return [reason for _case, reason in result.skipped]

    def test_it_is_skipped_without_the_variable(self) -> None:
        """CE-006-05: sin la variable, la omisión dice ``OMITIDO: a`` y
        ``tools/check.py --banco``."""
        environ = {key: value for key, value in os.environ.items() if key != bank.shape.ENV}
        (reason,) = self.run_skipped(environ, documentation=True)
        self.assertIn("OMITIDO: a", reason)
        self.assertIn("tools/check.py --banco", reason)

    def test_it_is_skipped_without_the_private_documentation(self) -> None:
        """CE-006-05: con la variable y sin la documentación privada, que es donde está la
        forma del MDT, la comparación se omite con su motivo (no cuenta como verde)."""
        with tempfile.TemporaryDirectory(prefix="gbg-") as folder:
            environ = {**os.environ, bank.shape.ENV: folder}
            (reason,) = self.run_skipped(environ, documentation=False)
        self.assertIn("OMITIDO: a", reason)
        self.assertIn("documentación privada", reason)
        self.assertIn("GEOBLENDER_DOCS_DIR", reason)


class FiguresTest(unittest.TestCase):
    """Lo que se lee del fichero privado."""

    def test_the_figures_and_the_form_are_read_from_the_file(self) -> None:
        """CE-006-05: los pasos esperados y la forma salen del fichero (aquí, uno
        inventado); una clave que falta o no es positiva es un error de forma."""
        with mock.patch.object(resources, "is_available", lambda name: True), \
                mock.patch.object(docs, "read", return_value=json.dumps(FOUND)) as read:
            expected, form = bank.private_figures()
        self.assertEqual(read.call_args.args[0], bank_figures.relpath("a", bank.NAME))
        self.assertEqual((expected.step_x_m, expected.step_y_m), (1.004167, 1.004545))
        self.assertEqual((form.rows, form.columns, form.step_m, form.base_m),
                         (ROWS, COLUMNS, STEP, 100.0))
        for wrong in ({**FOUND["forma"], "filas": 0}, {**FOUND["forma"], "columnas": 2.5},
                      {**FOUND["forma"], "patron_nombre": "("}):
            with self.subTest(forma=wrong), self.assertRaises(bank.BankShapeError):
                bank.Form.from_mapping(wrong)
        with self.assertRaises(bank.BankShapeError):
            bank.Expected.from_mapping({"paso_derivada_x_m": 1.0})

    @docs.requires_docs
    def test_the_private_file_of_the_bank_has_the_form_the_comparison_reads(self) -> None:
        """CE-006-05: el fichero privado de la documentación se lee con la forma que pide la
        comparación (sus cifras no se miran aquí)."""
        expected, form = bank.private_figures()
        self.assertGreater(min(form.rows, form.columns), 0)
        self.assertGreater(min(expected.step_x_m, expected.step_y_m), 1.0)


class SetupTest(unittest.TestCase):
    """El montaje de la comparación con el MDT inventado."""

    def test_a_bank_without_its_mdt_fails(self) -> None:
        """CE-006-05: un banco sin el MDT (otro nombre) no da verde: la comparación falla
        diciendo que no hay «ningún MDT como el del banco»."""
        with tempfile.TemporaryDirectory(prefix="gbg-") as folder:
            write_mdt(Path(folder), "otra_cosa.tif")
            with mock.patch.dict(os.environ, {bank.shape.ENV: folder}), \
                    mock.patch.object(bank, "private_figures",
                                      return_value=(bank.Expected(1.004167, 1.004545), FORM)):
                with self.assertRaisesRegex(AssertionError, "ningún MDT como el del banco"):
                    bank.BankGridAreaTest.setUpClass()

    def test_the_comparison_of_the_invented_mdt_gives_the_hand_figures(self) -> None:
        """CE-006-05, RF-006-02, RF-006-11: con el MDT inventado (dos copias iguales cuentan
        como una), los pasos de la derivada, la zona de 13.200 m², el volumen de 683.100 m³
        en la rejilla exacta y en el MDT, la derivada a ±0,01 % con su área real y el sesgo
        de −0,866 % con 1 m² supuesto (véase el módulo)."""
        with tempfile.TemporaryDirectory(prefix="gbg-") as base:
            folder = Path(base)
            write_mdt(folder)
            (folder / "copia").mkdir()
            write_mdt(folder / "copia")
            mdts = bank._distinct_mdts(bank._candidates(folder, FORM))
            self.assertEqual([copies for _source, copies in mdts], [2])
            with mock.patch.object(bank, "_report"):
                (result,) = bank.compare_all(mdts, FORM.base_m)
        self.assertEqual((round(result.derived_grid.dx, 6), round(result.derived_grid.dy, 6)),
                         (1.004167, 1.004545))
        self.assertEqual((result.derived_grid.ncols, result.derived_grid.nrows), (120, 110))
        self.assertEqual(result.zone.area_m2, 13_200.0)
        self.assertAlmostEqual(result.exact_m3 / HAND_VOLUME_M3, 1.0, delta=1e-6)
        self.assertAlmostEqual(result.mdt_net_m3 / HAND_VOLUME_M3, 1.0, delta=1e-6)
        self.assertLessEqual(result.conservation_error, bank.CONSERVATION)
        self.assertLessEqual(abs(result.real_difference), bank.TOLERANCE)
        self.assertLessEqual(abs(result.nominal_difference - HAND_BIAS), bank.TOLERANCE)
        self.assertIn("banco A, MDT 1 de 1, 2 copias iguales", bank._line(result))


if __name__ == "__main__":
    unittest.main()
