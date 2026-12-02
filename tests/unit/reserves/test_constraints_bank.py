# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco de las restricciones con una carpeta sintética y una forma
inventada, sin el banco (spec 012, T32; CE-012-08; HU-012-5; RF-012-21, RF-012-22; plan 012 §7.1).

``tests/banco/a/test_constraints.py`` solo lo ejecuta el arnés de los bancos con el banco
real (lo hace una persona en el H3). Aquí se comprueba que se omite sin la variable (con la orden
que la activa) y sin la documentación privada de sus cifras y su forma (con su motivo); que lee ese
fichero; y que, con una carpeta **sintética** y una forma **inventada** (:data:`LAYOUT_TABLE`, creada
en ``%TEMP%`` y señalada por la variable solo dentro de cada prueba), declara las restricciones,
verifica las tres superficies y reproduce la cifra de referencia (inventada) del área medida; que
dice todo lo que no encuentra; y que cada tipo de incumplimiento hace fallar solo la comprobación
que le toca. Todo es inventado.

La carpeta (rejilla de 96 × 72 celdas de 1,0009 × 1,0008 m, celda nominal de 1 m²): una superficie
de partida en una rejilla del doble de resolución (MDT, fuera de las versiones); los GeoPackage de
la titularidad, el límite legal (con otro de un huso distinto, que se descarta por su CRS), y de
las cinco subzonas fuera de la versión, y el del contorno de obra, el perímetro, dentro; la versión
vigente con sus tres superficies (``Plano_…``, más un relieve, que no cuenta) y una superada con una
superficie que incumple (que no se usa). El perímetro queda dentro del límite legal (sin franja) y
sus bordes caen a 0,37 celdas de las aristas. El **área medida** es el corte dentro de la subzona 5
(«preferible no afectar»): en la final, 11 × 7 + 5 = **82 celdas** (la cifra de referencia
inventada, en celdas nominales), 11 × 3 = 33 en el desdoblado y ninguna en la excavación. La
subzona 1 se excava; la 4 (solo restauración) se rellena; la 2 (intocable) y la 3 (sin corte) no
se tocan. Todo son planos: la media por área del MDT es exacta.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tests.banco.a import test_constraints as bank
from tests.support import bank_figures, docs, resources
from tests.support import constraints_fixtures as fx
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
geotiff = import_geoblender("gis.geotiff")

LAYOUT_TABLE = {
    "superficies": 3,
    "patron_superficie": r"(?i)plano[_ ]",
    "patron_sombreado": r"(?i)relieve",
    "patron_limite_legal": r"(?i)titularidad",
    "patron_perimetro": r"(?i)contorno[_ ]obra",
    "patron_recintos": r"(?i)subzonas",
    "campos_zona": ["subzona"],
    "tipos_zona": {"2": "untouchable", "3": "no_cut", "4": "restoration_only", "5": "avoid"},
    "zonas_criterio": ["2", "3", "4"],
    "zona_informada": "5",
    "medida": {"zona": "5", "sentido": "corte"},
}
"""La forma **inventada** del banco sintético."""
LAYOUT = bank.Layout.from_mapping(LAYOUT_TABLE)
REFERENCE_AREA_M2 = 82.0
"""La cifra de referencia **inventada** del área medida (m², celdas nominales)."""
EXPECTED = bank.Expected(REFERENCE_AREA_M2, False)

WEST, NORTH = 433_000.0, 4_604_000.0
DX, DY = 1.0009, 1.0008
COLS, ROWS = 96, 72
GRID = gis.Grid(WEST, NORTH, DX, DY, COLS, ROWS)
CELL_M2 = DX * DY
LEGAL_BOX = (6.37, 6.37, 88.37, 66.37)
PERIMETER_BOX = (11.37, 9.37, 81.37, 61.37)
ZONE_BOXES = {
    1: (17.37, 13.37, 43.37, 33.37),
    2: (49.37, 13.37, 57.37, 21.37),
    3: (62.37, 13.37, 70.37, 21.37),
    4: (17.37, 39.37, 31.37, 49.37),
    5: (45.37, 37.37, 67.37, 55.37),
}
"""Las zonas y los límites, en celdas (columna, fila, columna, fila; la fila 0 al norte)."""
EXCAVATION = (slice(14, 33), slice(18, 43))
ZONE_4 = (slice(40, 49), slice(18, 31))
PATCH = (slice(41, 48), slice(49, 60))
PATCH_TAIL = (slice(48, 49), slice(49, 54))
HALF_PATCH = (slice(41, 44), slice(49, 60))
"""Las celdas de cada trabajo (filas, columnas): 7 × 11 + 5 = 82 de corte en la subzona 5."""
MEASURED_CELLS = 7 * 11 + 5
HALF_CELLS = 3 * 11
FLAWED = "flawed"
MORE = "more"

# La variante con franja: la forma admite también medir lo de fuera de un límite. El límite legal termina 5 filas antes que el perímetro, así que hay una franja de 70 columnas por 5 filas.
STRIP_LAYOUT_TABLE = {**LAYOUT_TABLE, "medida": {"zona": "limite_legal", "sentido": "relleno"}}
STRIP_LAYOUT = bank.Layout.from_mapping(STRIP_LAYOUT_TABLE)
STRIP_AREA_M2 = 57.0
"""La cifra de referencia **inventada** del área medida en la variante con franja (m², celdas nominales)."""
STRIP_EXPECTED = bank.Expected(STRIP_AREA_M2, True)
STRIP_LEGAL_BOX = (6.37, 6.37, 88.37, 56.37)
STRIP_FILL = (slice(57, 60), slice(20, 37))
STRIP_TAIL = (slice(60, 61), slice(20, 26))
STRIP_HALF = (slice(57, 59), slice(20, 37))
"""Las celdas rellenas en la franja (filas, columnas): 3 × 17 + 6 = 57 en la final y 2 × 17 = 34 en el desdoblado. La fila 56 es la de borde (contigua a una celda entera dentro del límite): no se
rellena."""
STRIP_CELLS = 3 * 17 + 6
STRIP_HALF_CELLS = 2 * 17


def _xy(column: float, row: float) -> tuple[float, float]:
    return WEST + column * DX, NORTH - row * DY


def _ring(box: tuple[float, float, float, float]) -> np.ndarray:
    left, top, right, bottom = box
    return np.array([_xy(left, top), _xy(left, bottom), _xy(right, bottom), _xy(right, top),
                     _xy(left, top)], dtype=np.float64)


def _feature(fid: int, box: tuple[float, float, float, float], **attributes: object):
    return fx.SourceFeature(fid, "POLYGON", (_ring(box),), attributes)


def _plane(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    return 650.0 + 0.02 * (x - WEST) + 0.03 * (y - (NORTH - ROWS * DY))


def _noise() -> np.ndarray:
    rows, columns = np.indices(GRID.shape)
    return 0.01 * np.sin(0.7 * rows + 1.3 * columns)  # por debajo de los 0,02 m de D-6


def _write(path: Path, grid: object, values: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    geotiff.GeoTiffIO().write(gis.Raster(grid, values, fx.CRS, fx.VERTICAL), path,
                              profile=gis.WriteProfile.PROJECT)


def _surfaces(flaw: str | None, strip: bool = False) -> dict[str, np.ndarray]:
    """Las tres superficies de diseño: desdoblado, excavación y final."""
    x, y = GRID.centers()
    ground = _plane(x, y) + _noise()
    third = ground.copy()
    third[EXCAVATION] -= 4.0
    third[HALF_PATCH] -= 2.0
    excavation = ground.copy()
    excavation[EXCAVATION] -= 10.0
    final = ground.copy()
    final[EXCAVATION] -= 8.0
    final[ZONE_4] += 1.5
    for cells in (PATCH, PATCH_TAIL):  # el área medida, 2 m justos bajo el plano (sin el ruido): su volumen se sabe a mano
        final[cells] = _plane(x, y)[cells] - 2.0
    if strip:
        third[STRIP_HALF] += 0.6
        final[STRIP_FILL] += 0.6
        final[STRIP_TAIL] += 0.6
        if flaw == FLAWED:
            third[58, 60] -= 1.5  # corte en la franja: dentro del perímetro y fuera del límite legal
        if flaw == MORE:
            final[60:61, 40:52] += 0.6  # 12 celdas más de relleno en la franja
        return {"desdoblado": third, "excavacion": excavation, "final": final}
    if flaw == FLAWED:
        final[45, 25] -= 3.0  # corte en la subzona 4 (solo restauración), que está rellena
        third[30, 92] -= 1.5  # corte fuera del límite legal
        excavation[64, 50] += 1.0  # relleno fuera del perímetro
    if flaw == MORE:
        final[51:52, 49:63] -= 2.0  # 14 celdas más de corte en la subzona 5
    return {"desdoblado": third, "excavacion": excavation, "final": final}


def build_bank(root: Path, *, flaw: str | None = None, drop: tuple[str, ...] = (),
               legal_epsg: int | None = None, strip: bool = False) -> Path:
    """La carpeta sintética en ``root``. ``flaw``: ``"flawed"`` (un corte en la zona 4, otro
    fuera del límite legal y un relleno fuera del perímetro) o ``"more"`` (14 celdas más de corte
    en la zona medida). ``drop``: lo que no se escribe (``"perimeter"``, ``"surface"``). ``legal_epsg``: el
    EPSG del GeoPackage del límite legal (por defecto, el de las superficies)."""
    x, y = GRID.centers()
    fine = gis.Grid(WEST, NORTH, DX / 2.0, DY / 2.0, COLS * 2, ROWS * 2)
    fx_, fy_ = fine.centers()
    _write(root / "entradas" / "MDT_sintetico.tif", fine, _plane(fx_, fy_))
    old = root / "disenos" / "V02_prueba_SUPERADO"
    bad = _plane(x, y)
    bad[66:69, 50:53] -= 20.0  # un corte fuera del perímetro: no debe usarse
    _write(old / "V02_Plano_final.tif", GRID, bad)
    version = root / "disenos" / "V03_prueba_VIGENTE"
    for name, values in _surfaces(flaw, strip).items():
        if name == "desdoblado" and "surface" in drop:
            continue
        _write(version / "modelos" / f"V03_Plano_{name}.tif", GRID, values)
    _write(version / "modelos" / "V03_Plano_final_relieve.tif", GRID,
           np.full(GRID.shape, 128.0))
    inputs = root / "entradas"
    crs = None if legal_epsg is None else fx.CATALOG.horizontal(legal_epsg)
    legal_box = STRIP_LEGAL_BOX if strip else LEGAL_BOX
    fx.write_gpkg_layer(inputs / "Titularidad_prueba.gpkg", "concesion", "POLYGON",
                        (("nombre", "TEXT"),), [_feature(1, legal_box, nombre="Concesión")],
                        crs=crs)
    if legal_epsg is None:
        fx.write_gpkg_layer(inputs / "Otro_huso_Titularidad.gpkg", "concesion", "POLYGON",
                            (("nombre", "TEXT"),), [_feature(1, legal_box, nombre="Otra")],
                            crs=fx.CATALOG.horizontal(25831))
    if "perimeter" not in drop:
        fx.write_gpkg_layer(version / "Contorno_obra.gpkg", "contorno", "POLYGON",
                            (("nombre", "TEXT"),), [_feature(1, PERIMETER_BOX, nombre="L1")])
    fx.write_gpkg_layer(version / "V03_Zonas.gpkg", "zonas", "POLYGON", (("tipo", "TEXT"),),
                        [_feature(1, ZONE_BOXES[1], tipo="corte")])
    fx.write_gpkg_layer(inputs / "Subzonas.gpkg", "subzonas", "POLYGON",
                        (("nombre", "TEXT"), ("subzona", "INTEGER")),
                        [_feature(number, box, nombre=f"Subzona {number}", subzona=number)
                         for number, box in ZONE_BOXES.items()])
    return root


def _run(folder: Path | None, expected: object = EXPECTED, layout: object = LAYOUT) -> tuple[unittest.TestResult, str]:
    """La comparación del banco con ``folder`` en la variable (``None``: sin ella) y la cifra y
    la forma inventadas en lugar de las del fichero privado."""
    environ = {key: value for key, value in os.environ.items() if key != bank.ENV}
    if folder is not None:
        environ[bank.ENV] = str(folder)
    suite = unittest.TestLoader().loadTestsFromTestCase(bank.ReferenceConstraintsTest)
    result = unittest.TestResult()
    output = io.StringIO()
    with mock.patch.dict(os.environ, environ, clear=True), contextlib.redirect_stderr(output), \
            mock.patch.object(bank, "private_figures", return_value=(expected, layout)):
        suite.run(result)
    return result, output.getvalue()


def _state(folder: Path) -> list[tuple[str, int, int]]:
    return sorted((str(path.relative_to(folder)), path.stat().st_size, path.stat().st_mtime_ns)
                  for path in folder.rglob("*") if path.is_file())


class BankHarnessTest(unittest.TestCase):
    """CE-012-08: la comparación del banco, con una carpeta sintética (RF-012-21, RF-012-22)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = Path(tempfile.mkdtemp(prefix="gb-012-t32-"))
        cls.good = build_bank(cls.temp / "bien")

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.temp, ignore_errors=True)

    def test_skipped_without_the_variable(self) -> None:
        """CE-012-08: sin ``GEOBLENDER_BANK_A_DIR``, o si no es una carpeta, la comparación
        se omite con la orden que la activa, sin fallar."""
        for folder in (None, self.temp / "no-existe"):
            with self.subTest(folder=folder):
                result, _ = _run(folder)
                self.assertTrue(result.wasSuccessful())
                self.assertEqual(result.testsRun, 0)
                (_, reason), = result.skipped
                self.assertIn("OMITIDO: a", reason)
                if folder is None:
                    self.assertIn("tools/check.py --banco", reason)

    def test_synthetic_bank_passes_and_stays_untouched(self) -> None:
        """CE-012-08, RF-012-21, RF-012-22: con la carpeta sintética, declara el límite legal,
        el perímetro y las zonas 2 a 5, verifica las tres superficies a 0 m³ fuera de los límites
        y en las zonas del criterio, reproduce los 82 m² (inventados) del área medida, imprime
        una línea por cifra sin nombres del banco y no cambia la carpeta."""
        before = _state(self.good)
        result, output = _run(self.good)
        self.assertEqual(_state(self.good), before)
        self.assertEqual((result.testsRun, result.failures, result.errors, result.skipped),
                         (3, [], [], []))
        lines = [line for line in output.splitlines() if line.startswith("CE-012-08")]
        self.assertEqual(len(lines), 1 + 3 + 1)
        for word in ("V03", "V02", "Titularidad", "Contorno_obra", "Subzonas", "MDT", "Otro_huso",
                     "relieve", str(self.good)):
            self.assertNotIn(word, output)
        found = bank.ReferenceConstraintsTest.result
        self.assertEqual(found.nominal_m2, 1.0)
        self.assertAlmostEqual(found.cell_area_m2, CELL_M2, delta=1e-12)
        self.assertEqual(sorted(found.zone_codes), ["2", "3", "4", "5"])
        self.assertEqual(found.declared, 2 + 4)
        self.assertEqual(found.reference_area_m2, REFERENCE_AREA_M2)
        self.assertEqual([item.label for item in found.surfaces],
                         [f"superficie {number} de 3" for number in (1, 2, 3)])
        legal = 82 * DX * 60 * DY
        self.assertLessEqual(abs(found.report.legal_m2 - legal), 1e-9 * legal)
        self.assertLessEqual(found.report.strip_m2, 1e-9 * legal)
        self.assertEqual([item.cells for item in found.surfaces],
                         [HALF_CELLS, 0, MEASURED_CELLS])
        self.assertEqual([item.edge_cells for item in found.surfaces], [0, 0, 0])
        for item in found.surfaces:
            self.assertFalse(item.check.fails)
        final = found.surfaces[2].check
        avoid = final.zone(found.zone_codes["5"][0])
        self.assertAlmostEqual(avoid.moved_m2, MEASURED_CELLS * CELL_M2, delta=1e-9)
        # el área medida queda 2 m justos bajo el plano de partida; las superficies se guardan en
        # float32 (cuantos de 6·10⁻⁵ m a 650 m de cota)
        self.assertAlmostEqual(avoid.cut_m3, MEASURED_CELLS * 2.0 * CELL_M2, delta=1e-3)

    def test_every_kind_of_flaw_fails_only_its_check(self) -> None:
        """CE-012-08, RF-012-22: un corte en la zona 4 de la final, otro fuera del límite legal
        en el desdoblado (que también está fuera del perímetro, que queda dentro) y un relleno
        fuera del perímetro de la excavación hacen fallar solo la comprobación de su superficie,
        cada uno con la suya; lo declarado y el área medida siguen bien."""
        folder = build_bank(self.temp / "defectos", flaw=FLAWED)
        result, _ = _run(folder)
        failed = sorted(str(test) for test, _ in result.failures)
        self.assertEqual(len(failed), 4, failed)
        self.assertTrue(all("test_limits_and_protected_zones_are_zero_in_every_surface" in text
                            for text in failed))
        self.assertIn("superficie 1 de 3", failed[0])
        self.assertIn("corte fuera del límite legal", failed[0])
        self.assertIn("superficie 1 de 3", failed[1])
        self.assertIn("movimiento fuera del perímetro", failed[1])
        self.assertIn("superficie 2 de 3", failed[2])
        self.assertIn("movimiento fuera del perímetro", failed[2])
        self.assertIn("superficie 3 de 3", failed[3])
        self.assertIn("corte en las zonas del criterio", failed[3])
        self.assertEqual(result.errors, [])
        self.assertEqual(result.testsRun, 3)

    def test_a_larger_area_than_the_reference_fails(self) -> None:
        """CE-012-08: 14 celdas más de corte en la zona medida que las 82 de la referencia
        inventada (lejos de su borde: no las explica la regla de borde) hacen fallar solo la
        reproducción de la cifra; los límites y las zonas del criterio siguen en 0 m³."""
        folder = build_bank(self.temp / "mas-area", flaw=MORE)
        result, _ = _run(folder)
        failed = [str(test) for test, _ in result.failures]
        self.assertEqual(len(failed), 1, failed)
        self.assertIn("test_the_measured_area_is_the_one_of_the_reference", failed[0])
        self.assertEqual(result.errors, [])

    def test_says_everything_it_does_not_find(self) -> None:
        """CE-012-08: sin el GeoPackage del perímetro y con solo dos superficies de diseño, la
        comparación falla con la lista de todo lo que no encuentra (no solo lo primero)."""
        folder = build_bank(self.temp / "incompleto", drop=("perimeter", "surface"))
        result, _ = _run(folder)
        self.assertEqual((result.testsRun, result.failures), (0, []))
        (_, text), = result.errors
        self.assertIn("BankShapeError", text)
        self.assertIn("el perímetro de actuación", text)
        self.assertIn("superficies de diseño de la versión vigente", text)
        self.assertIn("se esperaban 3", text)
        self.assertIn("hay 2", text)
        self.assertNotIn("el límite legal", text.rsplit("BankShapeError:", 1)[1])

    def test_a_layer_in_another_crs_is_not_the_limit(self) -> None:
        """CE-012-08 («por su nombre y su CRS»): un GeoPackage del límite legal en otro CRS que
        el de las superficies no se usa, y se dice que está en otro CRS."""
        folder = build_bank(self.temp / "otro-crs", legal_epsg=25831)
        result, _ = _run(folder)
        (_, text), = result.errors
        self.assertIn("el límite legal", text)
        self.assertIn("otro CRS", text)


class StripBankTest(unittest.TestCase):
    """CE-012-08: la variante con franja (el perímetro sobresale del límite legal) y el área medida fuera de un límite (RF-012-05, RF-012-21, RF-012-22)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = Path(tempfile.mkdtemp(prefix="gb-012-franja-"))
        cls.good = build_bank(cls.temp / "bien", strip=True)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.temp, ignore_errors=True)

    def run_strip(self, folder: Path, expected: object = STRIP_EXPECTED) -> tuple[unittest.TestResult, str]:
        return _run(folder, expected, STRIP_LAYOUT)

    def test_the_strip_and_the_fill_outside_a_limit_are_the_hand_figures(self) -> None:
        """CE-012-08, RF-012-05, RF-012-21, RF-012-22: la franja mide 70 columnas por 5 filas y el límite legal, 82 por 50 (a 10⁻⁹); el relleno fuera del límite legal son 34, 0 y 57 celdas (a
        mano), ninguna de borde; con ellas, 0 m³ en los tres criterios, y la comparación pasa sin cambiar la carpeta."""
        before = _state(self.good)
        result, output = self.run_strip(self.good)
        self.assertEqual(_state(self.good), before)
        self.assertEqual((result.testsRun, result.failures, result.errors, result.skipped), (3, [], [], []))
        self.assertEqual(len([line for line in output.splitlines() if line.startswith("CE-012-08")]), 1 + 3 + 1)
        found = bank.ReferenceConstraintsTest.result
        legal, strip = 82 * DX * 50 * DY, 70 * DX * 5 * DY
        self.assertLessEqual(abs(found.report.legal_m2 - legal), 1e-9 * legal)
        self.assertLessEqual(abs(found.report.strip_m2 - strip), 1e-9 * strip)
        self.assertEqual([item.cells for item in found.surfaces], [STRIP_HALF_CELLS, 0, STRIP_CELLS])
        self.assertEqual([item.edge_cells for item in found.surfaces], [0, 0, 0])
        for item in found.surfaces:
            self.assertFalse(item.check.fails)
        self.assertEqual(found.reference_area_m2, STRIP_AREA_M2)

    def test_a_cut_in_the_strip_fails_only_the_legal_limit(self) -> None:
        """CE-012-08, RF-012-22: un corte en la franja (dentro del perímetro y fuera del límite legal) hace fallar solo la comprobación del límite legal de su superficie."""
        result, _ = self.run_strip(build_bank(self.temp / "defectos", flaw=FLAWED, strip=True))
        failed = [str(test) for test, _ in result.failures]
        self.assertEqual(len(failed), 1, failed)
        self.assertIn("test_limits_and_protected_zones_are_zero_in_every_surface", failed[0])
        self.assertIn("superficie 1 de 3", failed[0])
        self.assertIn("corte fuera del límite legal", failed[0])
        self.assertEqual((result.errors, result.testsRun), ([], 3))

    def test_a_larger_fill_than_the_reference_or_a_wrong_strip_fail_only_their_check(self) -> None:
        """CE-012-08: 12 celdas más de relleno en la franja que las 57 de la referencia inventada hacen fallar solo la reproducción de la cifra; y una referencia sin franja, solo el informe de
        los límites."""
        result, _ = self.run_strip(build_bank(self.temp / "mas", flaw=MORE, strip=True))
        failed = [str(test) for test, _ in result.failures]
        self.assertEqual(len(failed), 1, failed)
        self.assertIn("test_the_measured_area_is_the_one_of_the_reference", failed[0])
        self.assertEqual(result.errors, [])
        result, _ = self.run_strip(self.good, bank.Expected(STRIP_AREA_M2, False))
        failed = [str(test) for test, _ in result.failures]
        self.assertEqual(len(failed), 1, failed)
        self.assertIn("test_the_limits_report_is_consistent_with_the_reference", failed[0])


class PrivateFiguresTest(unittest.TestCase):
    """CE-012-08: la cifra esperada y la forma del banco salen del fichero privado de la
    documentación, nunca del código; sin ella, la comparación se omite con su motivo."""

    def test_it_is_skipped_without_the_private_documentation_and_says_why(self) -> None:
        """CE-012-08: con la variable pero sin la documentación privada, la comparación se omite
        con su motivo (no cuenta como verde)."""
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.ReferenceConstraintsTest)
        result = unittest.TestResult()
        with tempfile.TemporaryDirectory(prefix="gbs-") as base, \
                mock.patch.dict(os.environ, {bank.ENV: base}), \
                mock.patch.object(resources, "is_available",
                                  lambda name: False if name == docs.DOCS else True), \
                contextlib.redirect_stderr(io.StringIO()):
            suite.run(result)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual(result.testsRun, 0)
        (_, reason), = result.skipped
        for needed in ("OMITIDO: a", "documentación privada", "GEOBLENDER_DOCS_DIR"):
            self.assertIn(needed, reason)

    def test_the_figure_and_the_layout_are_read_from_the_file(self) -> None:
        """CE-012-08: la cifra y la forma salen del fichero (aquí, uno inventado); una cifra que
        falta o una forma sin un dato es un error de forma."""
        found = {"criterio": bank.NAME,
                 "esperado": {"area_medida_m2": 82, "hay_franja": False},
                 "forma": LAYOUT_TABLE}
        with mock.patch.object(resources, "is_available", lambda name: True), \
                mock.patch.object(docs, "read", return_value=json.dumps(found)) as read:
            expected, layout = bank.private_figures()
        self.assertEqual(read.call_args.args[0], bank_figures.relpath("a", "CE-012-08"))
        self.assertEqual(expected, EXPECTED)
        self.assertEqual((layout.surfaces, layout.criterion_zones, layout.reported_zone),
                         (3, ("2", "3", "4"), "5"))
        for wrong in ({"area_medida_m2": 0, "hay_franja": False},
                      {"area_medida_m2": 82, "hay_franja": 0}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Expected.from_mapping(wrong)
        for wrong in ({**LAYOUT_TABLE, "superficies": 2.5}, {**LAYOUT_TABLE, "campos_zona": []},
                      {**LAYOUT_TABLE, "tipos_zona": {"2": "otra"}},
                      {**LAYOUT_TABLE, "zonas_criterio": ["9"]},
                      {**LAYOUT_TABLE, "zona_informada": "9"},
                      {**LAYOUT_TABLE, "medida": {"zona": "9", "sentido": "corte"}},
                      {**LAYOUT_TABLE, "medida": {"zona": "5", "sentido": "otro"}}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Layout.from_mapping(wrong)

    @docs.requires_docs
    def test_the_private_file_of_the_bank_has_the_shape_the_comparison_reads(self) -> None:
        """CE-012-08: el fichero privado de la documentación se lee con la forma que pide la
        comparación (su cifra no se mira aquí)."""
        expected, layout = bank.private_figures()
        self.assertGreater(expected.area_m2, 0.0)
        self.assertGreater(layout.surfaces, 0)
        self.assertTrue(layout.criterion_zones and layout.zone_types)


if __name__ == "__main__":
    unittest.main()
