# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco de los avances, con datos sintéticos e inventados y sin el banco (spec 022, T48; CE-022-08; HU-022-2; RF-022-12, RF-022-14, RF-022-15, RF-022-22; D-5, D-9, D-16).

``tests/banco/b/test_plan_advances.py`` solo la ejecuta el arnés de los bancos con el banco real (``tools/check.py --banco``). Aquí, en el «verde», se comprueba que se omite sin la variable (con
la orden que la activa) y sin la documentación privada de sus cifras (con su motivo), que lee ese fichero, y **su montaje** con datos **sintéticos e inventados** (ni sus cifras, ni sus claves
ni sus nombres son de un proyecto; :data:`EXPECTED_TABLE` y :data:`LAYOUT_TABLE`): la lectura del resumen de los avances, de sus bloques y de la versión mayor del frente; el recuento de los
bloques; la **cubicación entre las superficies de avance** con el núcleo de la 011 (la columna de materiales: mineral, estéril y Σ avances = directa); la calibración del plan a las cifras de
los avances con el resolutor de Geoblender; la explicación de la diferencia con la versión anterior; y, de punta a punta, la comparación entera sobre un **banco sintético** (el que da
exactamente las cifras inventadas), con lo que se omite («sin ejecutar con los datos originales») y lo que falla el día que el banco trae las superficies de avance y su volumen no sale dentro
de lo que la referencia difiere de sus bloques (≤ 0,6 %, DIFF-022b); el ±0,1 % es del recuento de bloques.

El caso inventado, a mano: bloques de 6 × 3 × 3 m (54 m³) en una malla de 120 × 50 × 8; cada bloque de mineral pesa 80 t. Tres avances desde 2037-06-15 hasta 2039-06-15, 2040-06-15 y
2043-06-15 (730, 366 y 1.095 días: 2.191 en total). Mineral de la referencia: 180.800, 98.400 y 230.400 t (509.600 en total, así que los objetivos, a ritmo constante, son 509.600 × 730 / 2.191 =
169.789,14 t, 85.127,16 t y 254.683,71 t): +6,49 %, +15,59 % y −9,53 % del ritmo medio. Estéril: 2.400, 1.050 y 1.300 bloques de 54 m³ (129.600, 56.700 y 70.200 m³). La referencia da cifra solo
de los dos primeros avances. La versión anterior reparte distinto tres grupos de bloques: 140 de mineral (11.200 t) que la vigente tiene en el avance 2 estaban en el 1, 35 de mineral (2.800 t)
del 2 estaban en el 3 y 20 de estéril del 3 estaban en el 2.
"""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tests.banco.b import test_plan_advances as bank
from tests.support import bank_figures, docs, resources
from tests.support import quarry_fixtures as qfx
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
messages = import_geoblender("reserves.messages")
geotiff = import_geoblender("gis.geotiff")

EXPECTED_TABLE = {
    "avances": [
        {"codigo": "a1", "nombre": "Lote 1", "mineral_t": 180_800, "esteril_m3": 129_600},
        {"codigo": "a2", "nombre": "Lote 2", "mineral_t": 98_400, "esteril_m3": 56_700},
    ],
    "ritmo_pct": {"a1": 6.5, "a3": -9.5},
    "superficies_frente_a_bloques": 0.0033,
}
"""Las cifras **inventadas** de la referencia sintética (véase el módulo)."""
LAYOUT_TABLE = {
    "zona": "Z9", "clave_zona": "area", "clave_version": "edicion", "patron_version": r"(?i)^w(?P<version>\d+)$",
    "patron_resumen": r"(?i)^cuadro_lotes\.json$", "fichero_asignacion": "reparto.npz", "array_asignacion": "lote_id", "prefijo_avance": "Lote", "clave_avances": "lotes",
    "claves_avance": {"nombre": "lote", "desde": "abre", "hasta": "cierra", "anios": "dur_anios", "bloques": "celdas", "volumen": "vol", "mineral": "mena_t", "esteril": "est_m3"},
    "claves_modelo": {"peso": "w", "litologia": "lit", "meta": "desc", "malla": "grid", "litologias": "tipos", "x0": "ox0", "y0": "oy0", "paso_x": "sx", "paso_y": "sy", "paso_z": "sz",
                      "codigo": "k", "campo": "abrev", "nombre": "nom", "densidad": "dens", "aprovechamiento": "ley"},
    "patron_base_unidad": r"(?i)^piso_(?P<unidad>.+)\.tiff?$", "patron_terreno": r"(?i)^superficie_inicial\.tiff?$", "patron_pit": r"(?i)fondo_final.*\.tiff?$",
    "patron_superficie_avance": r"(?i)^perfil_lote(?P<avance>\d+)_.*_w(?P<version>\d+)\.tiff?$", "patron_curvas": r"(?i)^trazo_lote\d+_Z9_",
    "frente": {"codigo": "centro", "nombre": "Frente central", "dominio": "Frente central", "azimut": 0},
    "plan": {"codigo": "plan_prueba", "nombre": "Plan de prueba"},
}
"""La forma **inventada** del banco sintético."""
EXPECTED = bank.Expected.from_mapping(EXPECTED_TABLE)
LAYOUT = bank.Layout.from_mapping(LAYOUT_TABLE)
ADVANCES = EXPECTED.advances

START = datetime.date(2037, 6, 15)
DATES = (START, datetime.date(2039, 6, 15), datetime.date(2040, 6, 15), datetime.date(2043, 6, 15))
DAYS = (730, 366, 1_095)
YEARS = (1.999, 1.002, 2.998)
WEST = 391_000.0
SOUTH = 4_573_000.0
SHAPE = (8, 50, 120)
STEP = (6.0, 3.0, 3.0)
BLOCK_M3 = 54.0
ORE_T = 80.0
WASTE_T = 30.0
ORE_CODE = 9
WASTE_CODE = 2
COUNTS = {1: (2_260, 2_400), 2: (1_230, 1_050), 3: (2_880, 1_300)}
"""Los bloques de mineral (de 80 t) y de estéril (de 54 m³) de cada avance que dan **exactamente** las cifras inventadas (180.800 t / 129.600 m³…), más las del avance 3 (230.400 t / 70.200 m³)."""
TOTAL_ORE_T = 509_600.0
AREA_M2 = SHAPE[2] * STEP[0] * SHAPE[1] * STEP[1]
"""La planta del modelo: 720 × 150 m = 108.000 m²."""
GROUND_M = 640.0
META = {"area": "Z9", "grid": {"ox0": WEST, "oy0": SOUTH, "z0": 616.0, "sx": STEP[0], "sy": STEP[1], "sz": STEP[2]},
        "tipos": [{"abrev": "Est", "k": WASTE_CODE, "nom": "Estéril de prueba", "dens": 2.2, "ley": 0.0},
                  {"abrev": "Ut_1", "k": ORE_CODE, "nom": "Útil de prueba", "dens": 2.6, "ley": 1.0}]}
PIT_DEPTH_M = 600_480.0 / AREA_M2
"""La profundidad de un pit plano cuyo desmonte sobre la planta del modelo es el volumen de todos los bloques explotados (11.120 bloques de 54 m³ = 600.480 m³; 5,56 m)."""


def assignment_of(counts: dict[int, tuple[int, int]] = COUNTS) -> tuple[np.ndarray, np.ndarray]:
    """La asignación y la litología del modelo sintético: los bloques de cada avance, mineral primero, en el orden de la memoria."""
    assignment = np.zeros(SHAPE, dtype=np.int8)
    lithology = np.zeros(SHAPE, dtype=np.int8)
    flat_a, flat_l = assignment.reshape(-1), lithology.reshape(-1)
    position = 0
    for number, (ore, waste) in counts.items():
        flat_a[position:position + ore + waste] = number
        flat_l[position:position + ore] = ORE_CODE
        flat_l[position + ore:position + ore + waste] = WASTE_CODE
        position += ore + waste
    return assignment, lithology


def write_model(path: Path, lithology: np.ndarray, *, meta: dict | None = None) -> None:
    weight = np.where(lithology == ORE_CODE, ORE_T, np.where(lithology == WASTE_CODE, WASTE_T, np.nan)).astype(np.float32)
    np.savez(path, w=weight, lit=lithology, desc=np.array(json.dumps(META if meta is None else meta)))


def summary_of(version: int, zone: str = LAYOUT.zone, counts: dict[int, tuple[int, int]] = COUNTS) -> dict:
    rows = []
    for number, (ore, waste) in counts.items():
        rows.append({"lote": f"Lote{number}", "abre": DATES[number - 1].isoformat(), "cierra": DATES[number].isoformat(), "dur_anios": YEARS[number - 1], "celdas": ore + waste,
                     "vol": (ore + waste) * BLOCK_M3, "mena_t": ore * ORE_T, "est_m3": waste * BLOCK_M3})
    return {"edicion": f"w{version:02d}", "area": zone, "lotes": rows}


def surface(path: Path, values: np.ndarray, grid: object) -> None:
    geotiff.GeoTiffIO().write(gis.Raster(grid, values, qfx.CRS, qfx.VERTICAL), path, profile=gis.WriteProfile.PROJECT)


class Bank:
    """Un banco sintético en una carpeta temporal: dos versiones de los avances del frente (la anterior con tres grupos de bloques repartidos de otro modo), los de otro frente, el modelo de bloques, un
    GeoTIFF de la base de la unidad superior, el terreno y el pit final (plano, a :data:`PIT_DEPTH_M`) y, si se pide, las superficies de avance: de 2 y 4 m de excavación en toda la planta o, con
    ``surfaces_scale``, las que dan ese múltiplo del volumen de los bloques de cada avance (1,0: el de la referencia)."""

    def __init__(self, base: Path, *, previous: bool = True, west: bool = True, advance_surfaces: bool = False, surfaces_scale: float | None = None) -> None:
        self.folder = base / "banco"
        self.folder.mkdir()
        assignment, lithology = assignment_of()
        model = self.folder / "modelo"
        model.mkdir()
        write_model(model / "Bloques_A.npz", lithology)
        write_model(model / "Bloques_otro.npz", np.zeros((2, 3, 4), dtype=np.int8))
        versions = [(7, assignment)]
        if previous:
            older = assignment.copy()
            flat = older.reshape(-1)
            ore_a2 = np.flatnonzero((assignment.reshape(-1) == 2) & (lithology.reshape(-1) == ORE_CODE))
            waste_a3 = np.flatnonzero((assignment.reshape(-1) == 3) & (lithology.reshape(-1) == WASTE_CODE))[:20]
            flat[ore_a2[:140]] = 1
            flat[ore_a2[140:175]] = 3
            flat[waste_a3] = 2
            versions.insert(0, (3, older))
        for version, found in versions:
            folder = self.folder / f"Reparto_w{version:02d}"
            folder.mkdir()
            (folder / "cuadro_lotes.json").write_text(json.dumps(summary_of(version, LAYOUT.zone if west else "Z8")), encoding="utf-8")
            np.savez(folder / "reparto.npz", lote_id=found)
        other = self.folder / "otro" / "Reparto_w07"
        other.mkdir(parents=True)
        (other / "cuadro_lotes.json").write_text(json.dumps(summary_of(7, "Z8")), encoding="utf-8")
        np.savez(other / "reparto.npz", lote_id=np.zeros((2, 3, 4), dtype=np.int8))
        grid = gis.Grid(WEST - 60.0, SOUTH + SHAPE[1] * STEP[1] + 30.0, STEP[0], STEP[1], SHAPE[2] + 20, SHAPE[1] + 20)
        ground = np.full(grid.shape, GROUND_M)
        inside = np.zeros(grid.shape, dtype=bool)
        inside[10:10 + SHAPE[1], 10:10 + SHAPE[2]] = True
        topo = self.folder / "topografia"
        topo.mkdir()
        surface(topo / "Superficie_inicial.tif", ground, grid)
        surface(topo / "Fondo_final_modelo.tif", np.where(inside, GROUND_M - PIT_DEPTH_M, ground), grid)
        units = self.folder / "geologia"
        units.mkdir()
        small = gis.Grid(WEST, SOUTH + SHAPE[1] * STEP[1], STEP[0], STEP[1], SHAPE[2], SHAPE[1])
        surface(units / "Piso_Est.tif", np.full(small.shape, 600.0), small)
        if advance_surfaces:
            running = 0.0
            for number in (1, 2):
                running += sum(COUNTS[number]) * BLOCK_M3
                depth = 2.0 * number if surfaces_scale is None else surfaces_scale * running / AREA_M2
                surface(topo / f"Perfil_lote{number}_Z9_w07.tif", np.where(inside, GROUND_M - depth, ground), grid)
            surface(topo / "Perfil_lote1_Z9_w05.tif", ground, grid)


def run_bank(folder: Path | None) -> unittest.TestResult:
    """Ejecuta la comparación del banco sobre ``folder`` (``None``: sin la variable), con las cifras y la forma inventadas en lugar de las del fichero privado."""
    environ = {key: value for key, value in os.environ.items() if key != bank.ENV}
    if folder is not None:
        environ[bank.ENV] = str(folder)
    suite = unittest.TestLoader().loadTestsFromTestCase(bank.AdvancesBankTest)
    result = unittest.TestResult()
    with mock.patch.dict(os.environ, environ, clear=True), contextlib.redirect_stderr(io.StringIO()), mock.patch.object(bank, "private_figures", return_value=(EXPECTED, LAYOUT)):
        suite.run(result)
    return result


class SkippedTest(unittest.TestCase):
    """CE-022-08: sin ``GEOBLENDER_BANK_B_DIR`` la comparación se omite con la orden que la activa."""

    def test_it_is_skipped_without_the_variable_and_says_how_to_run_it(self) -> None:
        """CE-022-08: sin la variable, ninguna prueba se ejecuta y la omisión dice ``OMITIDO: b`` y ``tools/check.py --banco``."""
        result = run_bank(None)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(result.testsRun, 0)
        reasons = [reason for _, reason in result.skipped]
        self.assertTrue(reasons)
        for reason in reasons:
            self.assertIn("OMITIDO: b", reason)
            self.assertIn("GEOBLENDER_BANK_B_DIR", reason)
            self.assertIn("tools/check.py --banco", reason)

    def test_a_path_that_is_not_a_folder_is_skipped_without_writing_it(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            missing = Path(base, "no-existe")
            result = run_bank(missing)
            self.assertEqual(result.testsRun, 0)
            for _, reason in result.skipped:
                self.assertIn("OMITIDO: b", reason)
                self.assertIn("carpeta legible", reason)
                self.assertNotIn(str(missing), reason)

    def test_it_is_skipped_without_the_private_documentation_and_says_why(self) -> None:
        """CE-022-08: con la variable pero sin la documentación privada, que es donde están las cifras esperadas, la comparación se omite con su motivo (no cuenta como verde)."""
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.AdvancesBankTest)
        result = unittest.TestResult()
        with tempfile.TemporaryDirectory(prefix="gbp-") as base, mock.patch.dict(os.environ, {bank.ENV: base}), \
                mock.patch.object(resources, "is_available", lambda name: False if name == docs.DOCS else True), contextlib.redirect_stderr(io.StringIO()):
            suite.run(result)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual(result.testsRun, 0)
        (_, reason), = result.skipped
        for needed in ("OMITIDO: b", "documentación privada", "GEOBLENDER_DOCS_DIR"):
            self.assertIn(needed, reason)

    def test_the_figures_and_the_layout_are_read_from_the_file_and_match_the_synthetic_counts(self) -> None:
        """CE-022-08, D-16: las cifras y la forma salen del fichero (aquí, uno inventado), nunca del código; las tolerancias de D-16, 0,1 % y 0,6 %, son del código; lo que falta es un error de forma."""
        found = {"criterio": bank.NAME, "esperado": EXPECTED_TABLE, "forma": LAYOUT_TABLE}
        with mock.patch.object(resources, "is_available", lambda name: True), mock.patch.object(docs, "read", return_value=json.dumps(found)) as read:
            expected, layout = bank.private_figures()
        self.assertEqual(read.call_args.args[0], bank_figures.relpath("b", "CE-022-08"))
        self.assertEqual((expected, layout.zone, layout.front.azimuth_deg), (EXPECTED, "Z9", 0.0))
        self.assertEqual((bank.TOLERANCE, bank.SURFACE_VOLUME_TOLERANCE), (0.001, 0.006))
        for number, (ore, waste) in COUNTS.items():
            if number <= len(ADVANCES):
                self.assertEqual((ore * ORE_T, waste * BLOCK_M3), (ADVANCES[number - 1].ore_t, ADVANCES[number - 1].waste_m3))
        rows = EXPECTED_TABLE["avances"]
        for wrong in ({**EXPECTED_TABLE, "avances": [rows[1], rows[0]]}, {**EXPECTED_TABLE, "ritmo_pct": {}}, {**EXPECTED_TABLE, "superficies_frente_a_bloques": 0}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Expected.from_mapping(wrong)
        keys = dict(LAYOUT_TABLE["claves_avance"])
        del keys["mineral"]
        for wrong in ({**LAYOUT_TABLE, "claves_avance": keys}, {**LAYOUT_TABLE, "frente": {**LAYOUT_TABLE["frente"], "azimut": 90}}, {**LAYOUT_TABLE, "patron_version": "^w"}):
            with self.subTest(), self.assertRaises(bank.BankShapeError):
                bank.Layout.from_mapping(wrong)

    @docs.requires_docs
    def test_the_private_file_of_the_bank_has_the_shape_the_comparison_reads(self) -> None:
        """CE-022-08: el fichero privado de la documentación se lee con la forma que pide la comparación (sus cifras no se miran aquí)."""
        expected, layout = bank.private_figures()
        self.assertTrue(expected.advances and expected.pace_pct)
        self.assertGreater(expected.surfaces_vs_blocks, 0.0)
        self.assertIn(layout.front.azimuth_deg, bank.SWEEP_AZIMUTHS)


class ToleranceTest(unittest.TestCase):
    """D-16 (0.4, DIFF-022b): lo que queda fuera de ±0,1 % en el **recuento de bloques** (toneladas y m³) y de 0,6 % en el volumen de las superficies de avance (CE-022-08)."""

    def found(self, **changes: tuple[float, float]) -> dict[str, tuple[float, float]]:
        return {**{item.code: (item.ore_t, item.waste_m3) for item in ADVANCES}, **changes}

    def test_the_reference_itself_is_inside(self) -> None:
        self.assertEqual(bank.outside(self.found(), ADVANCES), [])

    def test_a_tenth_of_a_percent_is_relative_to_each_figure(self) -> None:
        """D-16: el 0,1 % es de la cifra de cada avance y de cada magnitud; justo dentro cuenta, un poco más, no; el signo no importa."""
        a1 = ADVANCES[0]
        self.assertEqual(bank.outside(self.found(a1=(a1.ore_t * 1.00099, a1.waste_m3 * 0.99901)), ADVANCES), [])
        self.assertEqual(bank.outside(self.found(a1=(a1.ore_t, a1.waste_m3 * 1.00101)), ADVANCES), ["a1:m3"])
        self.assertEqual(bank.outside(self.found(a1=(a1.ore_t * 0.9989, a1.waste_m3)), ADVANCES), ["a1:t"])
        self.assertEqual(bank.outside(self.found(a1=(1.0, 1.0), a2=(0.0, 0.0)), ADVANCES), ["a1:t", "a1:m3", "a2:t", "a2:m3"])

    def test_the_block_count_is_compared_at_a_tenth_of_a_percent(self) -> None:
        """D-16 (DIFF-022b): el recuento de bloques (``Tally``: mineral en t y estéril en m³ de cada avance) de los avances con cifra está a ±0,1 % de las de la referencia: +0,099 % pasa y +0,11 %
        falla; el avance 3 no tiene cifra y no cuenta."""
        spec = {number: bank.Tally(10, 0.0, item.ore_t, item.waste_m3) for number, item in enumerate(ADVANCES, start=1)}
        spec[3] = bank.Tally(1, 0.0, 1.0, 1.0)
        self.assertEqual(bank.outside_count(spec, ADVANCES), [])
        near = {**spec, 1: bank.Tally(10, 0.0, spec[1].ore_t * 1.00099, spec[1].waste_m3 * 0.99901)}
        self.assertEqual(bank.outside_count(near, ADVANCES), [])
        far = {**spec, 1: bank.Tally(10, 0.0, spec[1].ore_t * 1.0011, spec[1].waste_m3), 2: bank.Tally(10, 0.0, spec[2].ore_t, spec[2].waste_m3 * 0.9985)}
        self.assertEqual(bank.outside_count(far, ADVANCES), ["a1:t", "a2:m3"])
        self.assertEqual(bank.outside_count({2: spec[2]}, ADVANCES), ["a1:t", "a1:m3"])

    def test_the_volume_of_an_advance_surface_is_compared_at_six_tenths_of_a_percent(self) -> None:
        """D-16 (DIFF-022b): el volumen de las superficies de avance está dentro de lo que la referencia difiere de sus bloques (≤ 0,6 %) del volumen de los bloques de cada avance: +0,599 % pasa y +0,61 %
        falla; el signo no importa; lo que falta, está fuera. Las toneladas y el estéril no tienen tolerancia propia (se dan)."""
        blocks = {"a1": 251_640.0, "a2": 123_120.0}
        self.assertEqual(bank.outside_surfaces(blocks, blocks), [])
        self.assertEqual(bank.outside_surfaces({**blocks, "a2": blocks["a2"] * 1.00599}, blocks), [])
        self.assertEqual(bank.outside_surfaces({**blocks, "a2": blocks["a2"] * 1.0061}, blocks), ["a2"])
        self.assertEqual(bank.outside_surfaces({"a1": blocks["a1"] * 0.9939, "a2": blocks["a2"] * 0.99}, blocks), ["a1", "a2"])
        self.assertEqual(bank.outside_surfaces({"a2": blocks["a2"]}, blocks), ["a1"])
        self.assertEqual(bank.outside_surfaces({**blocks, "a1": blocks["a1"] * 1.003}, blocks, tolerance=0.002), ["a1"])

    def test_a_missing_advance_is_outside_and_a_reference_without_tonnes_cannot_be_compared(self) -> None:
        found = self.found()
        del found["a2"]
        self.assertEqual(bank.outside(found, ADVANCES), ["a2:t", "a2:m3"])
        with self.assertRaises(ValueError):
            bank.relative(1.0, 0.0)


class ReferenceTest(unittest.TestCase):
    """La lectura del resumen de los avances y la elección de la versión (RF-022-08)."""

    def test_the_summary_is_read_in_order(self) -> None:
        reference = bank.read_reference(summary_of(7), LAYOUT)
        self.assertEqual([(item.name, item.blocks, item.ore_t, item.waste_m3) for item in reference],
                         [("Lote1", 4_660, 180_800.0, 129_600.0), ("Lote2", 2_280, 98_400.0, 56_700.0), ("Lote3", 4_180, 230_400.0, 70_200.0)])
        self.assertEqual([item.days for item in reference], [730, 366, 1_095])

    def test_what_is_missing_or_is_not_a_number_is_a_shape_error(self) -> None:
        with self.assertRaisesRegex(bank.BankShapeError, "lotes"):
            bank.read_reference({}, LAYOUT)
        broken = summary_of(7)
        broken["lotes"][1]["mena_t"] = "mucho"
        with self.assertRaisesRegex(bank.BankShapeError, "mena_t"):
            bank.read_reference(broken, LAYOUT)
        gap = summary_of(7)
        gap["lotes"][2]["abre"] = "2040-09-01"
        with self.assertRaisesRegex(bank.BankShapeError, "fechas"):
            bank.read_reference(gap, LAYOUT)
        text = summary_of(7)
        text["lotes"][0]["cierra"] = "pronto"
        with self.assertRaisesRegex(bank.BankShapeError, "fecha"):
            bank.read_reference(text, LAYOUT)

    def test_the_results_of_the_front_come_by_version_and_not_those_of_another_front(self) -> None:
        """Los resultados del frente de la forma, de la versión menor a la mayor; el otro frente, ni se mira; sin ellos, el banco no los trae."""
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            built = Bank(Path(base))
            found = bank.front_results(bank.bank.files(built.folder), LAYOUT)
            self.assertEqual([item.version for item in found], [3, 7])
            self.assertTrue(all(item.assignment.name == "reparto.npz" and item.assignment.is_file() for item in found))
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            built = Bank(Path(base), west=False)
            with self.assertRaises(bank.NotInBank):
                bank.front_results(bank.bank.files(built.folder), LAYOUT)

    def test_a_version_without_its_assignment_is_a_shape_error(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            built = Bank(Path(base), previous=False)
            (built.folder / "Reparto_w07" / "reparto.npz").unlink()
            with self.assertRaisesRegex(bank.BankShapeError, "asignación"):
                bank.front_results(bank.bank.files(built.folder), LAYOUT)


class BlocksTest(unittest.TestCase):
    """El modelo de bloques y el recuento de cada avance (CE-022-08)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.base = tempfile.TemporaryDirectory(prefix="gbp-")
        cls.addClassCleanup(cls.base.cleanup)
        cls.built = Bank(Path(cls.base.name))
        cls.paths = bank.bank.files(cls.built.folder)
        cls.assignment, cls.lithology = assignment_of()

    def test_the_model_is_found_by_the_shape_of_the_assignment(self) -> None:
        """El modelo de bloques de un frente se reconoce por la forma de su asignación (otro ``.npz`` con pesos y litologías de otra forma no se confunde) y trae su malla, su volumen de bloque y sus
        unidades."""
        model = bank.block_model_of(self.paths, SHAPE, LAYOUT)
        self.assertEqual(model.shape, SHAPE)
        self.assertEqual(model.block_m3, BLOCK_M3)
        self.assertEqual(model.origin, (WEST, SOUTH))
        self.assertEqual(model.footprint, (WEST, SOUTH, WEST + 720.0, SOUTH + 150.0))
        self.assertEqual([(unit.field, unit.density_t_m3, unit.useful) for unit in model.units], [("Est", 2.2, False), ("Ut_1", 2.6, True)])
        with self.assertRaises(bank.NotInBank):
            bank.block_model_of(self.paths, (7, 7, 7), LAYOUT)

    def test_a_model_without_what_it_needs_is_a_shape_error(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            path = Path(base, "sin.npz")
            np.savez(path, w=np.zeros((2, 2, 2), dtype=np.float32))
            with self.assertRaisesRegex(bank.BankShapeError, "lit"):
                bank.read_block_model(path, LAYOUT)
            bad = Path(base, "mala.npz")
            np.savez(bad, w=np.zeros((2, 2, 2), dtype=np.float32), lit=np.zeros((2, 2, 2), dtype=np.int8), desc=np.array("{}"))
            with self.assertRaisesRegex(bank.BankShapeError, "descripción"):
                bank.read_block_model(bad, LAYOUT)
            objects = Path(base, "objetos.npz")
            np.savez(objects, lote_id=np.array([object()], dtype=object))
            with self.assertRaises(bank.BankShapeError):
                bank.read_assignment(objects, LAYOUT)

    def test_the_tally_gives_the_reference_figures_by_advance(self) -> None:
        """El mineral es Σ peso de los bloques de la unidad útil y el estéril, los demás bloques explotados por el volumen del bloque: las cifras exactas de cada avance (A1 180.800 t / 129.600 m³…)."""
        model = bank.block_model_of(self.paths, SHAPE, LAYOUT)
        found = bank.tally(self.assignment, model, (1, 2, 3))
        for number, (ore, waste) in COUNTS.items():
            self.assertEqual((found[number].blocks, found[number].volume_m3, found[number].ore_t, found[number].waste_m3), (ore + waste, (ore + waste) * BLOCK_M3, ore * ORE_T, waste * BLOCK_M3))
        with self.assertRaises(bank.BankShapeError):
            bank.tally(np.zeros((1, 1, 1), dtype=np.int8), model, (1,))

    def test_the_blocks_that_change_advance_explain_the_whole_difference(self) -> None:
        """La diferencia de cada avance entre dos asignaciones es lo que entra menos lo que sale por los bloques que cambian de avance (residuo 0): del 1 al 2, 140 bloques de mineral (11.200 t); del
        2 al 3, 20 de estéril (0 t), y del 3 al 2, 35 de mineral (2.800 t), entre la versión anterior y la nueva."""
        model = bank.block_model_of(self.paths, SHAPE, LAYOUT)
        base = bank.read_assignment(self.paths_by_version(3), LAYOUT)
        moved = bank.transfers(base, self.assignment, model)
        self.assertEqual([(item.source, item.target, item.blocks, item.ore_t) for item in moved], [(1, 2, 140, 11_200.0), (2, 3, 20, 0.0), (3, 2, 35, 2_800.0)])
        lines = bank.explanation(bank.tally(base, model, (1, 2, 3)), bank.tally(self.assignment, model, (1, 2, 3)), moved)
        self.assertEqual([(line.into_t, line.out_t, line.difference_t, line.residual_t) for line in lines],
                         [(0.0, 11_200.0, -11_200.0, 0.0), (14_000.0, 0.0, 14_000.0, 0.0), (0.0, 2_800.0, -2_800.0, 0.0)])
        self.assertAlmostEqual(lines[0].difference, -11_200.0 / (180_800.0 + 11_200.0), places=12)
        self.assertAlmostEqual(lines[1].difference, 14_000.0 / (98_400.0 - 14_000.0), places=12)

    def paths_by_version(self, version: int) -> Path:
        return next(item.assignment for item in bank.front_results(self.paths, LAYOUT) if item.version == version)

    def test_a_change_the_blocks_do_not_explain_leaves_a_residue(self) -> None:
        """Si el nuevo avance tiene mineral que no viene de otro (un bloque explotado de más), la diferencia ya no se explica solo con los traspasos: el residuo lo dice."""
        model = bank.block_model_of(self.paths, SHAPE, LAYOUT)
        base = self.assignment.copy()
        index = int(np.flatnonzero((base.reshape(-1) == 1) & (self.lithology.reshape(-1) == ORE_CODE))[0])
        base.reshape(-1)[index] = 0
        moved = bank.transfers(base, self.assignment, model)
        self.assertEqual(moved, ())
        lines = bank.explanation(bank.tally(base, model, (1,)), bank.tally(self.assignment, model, (1,)), moved)
        self.assertEqual(lines[0].residual_t, ORE_T)


class CalibrationTest(unittest.TestCase):
    """La calibración de la producción a las cifras de los avances con el calendario y el resolutor de Geoblender (RF-022-12; D-5)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.reference = bank.read_reference(summary_of(7), LAYOUT)
        cls.total = sum(item.ore_t for item in cls.reference)

    def test_the_plan_is_the_reference_dates_with_a_constant_production_and_the_rest(self) -> None:
        """RF-022-08: dos periodos por duración (con los años de las fechas, a 365,25 días por año) y «el resto»; un frente por azimut (aquí 0°) con el 100 %; producción constante del total entre los
        años de todo el calendario (509.600 t en 2.191 días: 509.600 × 365,25 / 2.191 = 84.952,72 t/año)."""
        plan = bank.pace_plan(self.reference, self.total, LAYOUT)
        self.assertEqual([(period.code, period.mode) for period in plan.periods], [("a1", "years"), ("a2", "years"), ("a3", "rest")])
        self.assertEqual([round(period.years * 365.25) for period in plan.periods[:2]], [730, 366])
        self.assertEqual((plan.fronts[0].mode, plan.fronts[0].azimuth_deg), ("azimuth", 0.0))
        self.assertAlmostEqual(plan.production_t, TOTAL_ORE_T * 365.25 / 2_191.0, places=6)
        self.assertAlmostEqual(plan.production_t, 84_952.72, places=2)
        self.assertEqual((plan.effective_tolerance_pct, plan.effective_days_per_year), (0.5, 365.25))
        with self.assertRaises(ValueError):
            bank.pace_plan(self.reference[:1], self.total, LAYOUT)

    def test_the_calendar_gives_the_dates_of_the_reference(self) -> None:
        """RF-022-09: las fechas de fin del calendario son las del resumen (15/06/2039, 15/06/2040 y 15/06/2043) y el último objetivo es lo que queda."""
        plan = bank.pace_plan(self.reference, self.total, LAYOUT)
        dates = bank.calendar.schedule(plan, total=self.total)
        self.assertEqual([item.end for item in dates], list(DATES[1:]))
        self.assertAlmostEqual(dates[-1].cumulative, self.total, places=6)
        self.assertAlmostEqual(dates[2].target, self.total - dates[1].cumulative, places=6)

    def test_the_pace_of_the_reference_against_the_constant_one(self) -> None:
        """La diferencia del ritmo de la referencia con el medio (CE-022-08), a mano: objetivos de 509.600 t por los días de cada avance entre 2.191, así que A1 +6,49 % (180.800 / 169.789,14), A2
        +15,59 % (98.400 / 85.127,16) y A3 −9,53 % (230.400 / 254.683,71)."""
        plan = bank.pace_plan(self.reference, self.total, LAYOUT)
        dates = bank.calendar.schedule(plan, total=self.total)
        for date, days in zip(dates, DAYS, strict=True):
            self.assertAlmostEqual(date.target, TOTAL_ORE_T * days / 2_191.0, places=4)
        pace = [bank.pace_percent(item.ore_t, date.target) for item, date in zip(self.reference, dates, strict=True)]
        self.assertEqual([round(value, 2) for value in pace], [6.49, 15.59, -9.53])
        self.assertLessEqual(abs(pace[0] - EXPECTED.pace_pct["a1"]), bank.PACE_PP)
        self.assertLessEqual(abs(pace[2] - EXPECTED.pace_pct["a3"]), bank.PACE_PP)

    def test_a_uniform_sweep_calibrates_each_period_proportional_to_time(self) -> None:
        """RF-022-12: sobre un barrido de filas iguales (80 filas de 750 t y 4 m), el resolutor de Geoblender da cada periodo dentro del 0,5 % de su objetivo y la posición del frente que da la cuenta a mano
        (la proporción del acumulado sobre el total por la longitud); el último periodo («el resto») llega al total."""
        sweep = bank.SweepEvaluator([750.0] * 80, 4.0)
        total = 60_000.0
        plan = bank.pace_plan(self.reference, total, LAYOUT)
        done = bank.calibrate_plan(plan, total, sweep)
        reached = done.reached_t()
        for date, advance, found in zip(done.dates, done.results, reached, strict=True):
            self.assertLessEqual(abs(found - date.target), 0.005 * date.target + 1e-6)
            self.assertAlmostEqual(advance.position_m, advance.reached / total * 320.0, delta=1e-6)
        self.assertAlmostEqual(math.fsum(reached), total, delta=1e-6)
        self.assertAlmostEqual(done.results[-1].reached, total, places=6)
        self.assertEqual(done.results[-1].position_m, 320.0)
        self.assertEqual([item.period for item in done.results], ["a1", "a2", "a3"])

    def test_the_sweep_is_the_cumulative_ore_by_row_and_follows_the_azimuth(self) -> None:
        """El evaluador barre por filas en el azimut: ``V(d)`` es lineal dentro de cada fila, 0 en el borde de partida y el total al final; a 0° la primera fila es la del sur y a 180°, la del norte;
        otro azimut no se admite."""
        sweep = bank.SweepEvaluator([15.0, 25.0, 40.0], 4.0)
        self.assertEqual((sweep.lower_m, sweep.upper_m, sweep.unit, sweep.zero_at_lower), (0.0, 12.0, "t", True))
        values = []
        for position in (0.0, 2.0, 4.0, 8.0, 12.0):
            steps = sweep.evaluate_steps(position)
            next(steps)
            with self.assertRaises(StopIteration) as stop:
                next(steps)
            values.append(stop.exception.value)
        self.assertEqual(values, [0.0, 7.5, 15.0, 40.0, 80.0])
        with self.assertRaises(ValueError):
            bank.SweepEvaluator([], 4.0)
        with self.assertRaises(ValueError):
            bank.SweepEvaluator([1.0, -1.0], 4.0)
        assignment, lithology = assignment_of()
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            write_model(Path(base, "m.npz"), lithology)
            model = bank.read_block_model(Path(base, "m.npz"), LAYOUT)
        swept = bank.sweep_of(model, assignment, 0.0)
        self.assertEqual(len(swept.positions), SHAPE[1] + 1)
        self.assertAlmostEqual(float(swept.cumulative[-1]), sum(item.ore_t for item in bank.read_reference(summary_of(7), LAYOUT)), places=6)
        by_row = np.where(assignment > 0, model.ore_t, 0.0).sum(axis=(0, 2))
        np.testing.assert_allclose(np.diff(swept.cumulative), by_row)
        np.testing.assert_allclose(np.diff(bank.sweep_of(model, assignment, 180.0).cumulative), by_row[::-1])
        with self.assertRaises(ValueError):
            bank.sweep_of(model, assignment, 90.0)

    def test_a_front_that_cannot_reach_the_total_is_refused(self) -> None:
        """RF-022-13: si lo que alcanza el barrido es menos que el objetivo (el dominio se agota), el resolutor rechaza con el frente, el periodo, lo alcanzable y el objetivo, sin repartir nada."""
        sweep = bank.SweepEvaluator([750.0] * 30, 4.0)
        plan = bank.pace_plan(self.reference, 60_000.0, LAYOUT)
        with self.assertRaises(messages.ResError) as raised:
            bank.calibrate_plan(plan, 60_000.0, sweep)
        self.assertEqual(raised.exception.code, "res.advance_domain_exhausted")


class CubicationTest(unittest.TestCase):
    """La cubicación entre superficies de avance con el núcleo de la 011 (CE-022-08, RF-022-15, RF-022-22; CE-022-05)."""

    GRID = gis.Grid(391_000.0, 4_573_020.0, 1.0, 1.0, 20, 20)

    @classmethod
    def setUpClass(cls) -> None:
        cls.base = tempfile.TemporaryDirectory(prefix="gbp-")
        cls.addClassCleanup(cls.base.cleanup)
        folder = Path(cls.base.name)
        cls.temp = folder / "temp"
        cls.temp.mkdir()
        grid = cls.GRID
        left = np.zeros(grid.shape, dtype=bool)
        left[:, :10] = True
        cls.ground = folder / "terreno.tif"
        surface(cls.ground, np.full(grid.shape, 100.0), grid)
        cls.first = folder / "avance1.tif"
        surface(cls.first, np.where(left, 96.0, 100.0), grid)
        cls.second = folder / "avance2.tif"
        surface(cls.second, np.where(left, 94.0, 98.0), grid)
        cls.units = (bank.UnitSpec("u1", "Estéril", False, 2.3, 97.0), bank.UnitSpec("u2", "Mineral", True, 2.5, None))

    def test_each_advance_is_cubicated_from_the_previous_surface_with_the_column(self) -> None:
        """RF-022-15: A1 baja la mitad oeste de 100 a 96 m (3 m de estéril sobre la base de 97 m y 1 m de mineral): 600 m³ de estéril y 200 m³ × 2,5 = 500 t; A2 baja el oeste a 94 m (2 m más, de
        mineral: 1.000 t) y el este a 98 m (2 m de estéril: 400 m³), medidos desde la superficie del avance anterior, no desde el terreno."""
        first, second = bank.cubicate_advances(self.ground, [self.first, self.second], self.units, self.temp)
        self.assertAlmostEqual(first.cut_m3, 800.0, places=6)
        self.assertAlmostEqual(first.waste_m3, 600.0, places=6)
        self.assertAlmostEqual(first.ore_t, 500.0, places=6)
        self.assertAlmostEqual(second.cut_m3, 400.0 + 400.0, places=6)
        self.assertAlmostEqual(second.waste_m3, 400.0, places=6)
        self.assertAlmostEqual(second.ore_t, 1_000.0, places=6)
        self.assertEqual(len(first.by_unit_m3), 2)

    def test_the_advances_add_up_to_the_direct_cubication(self) -> None:
        """CE-022-05: Σ avances = la cubicación directa del terreno a la última superficie (≤ 10⁻⁹), en desmonte, mineral y estéril."""
        advances = bank.cubicate_advances(self.ground, [self.first, self.second], self.units, self.temp)
        direct = bank.cubicate(self.ground, self.second, self.units, self.temp)
        self.assertAlmostEqual(math.fsum(item.cut_m3 for item in advances), direct.cut_m3, delta=1e-9 * direct.cut_m3)
        self.assertAlmostEqual(math.fsum(item.ore_t for item in advances), direct.ore_t, delta=1e-9 * direct.ore_t)
        self.assertAlmostEqual(math.fsum(item.waste_m3 for item in advances), direct.waste_m3, delta=1e-9 * direct.waste_m3)
        self.assertAlmostEqual(direct.ore_t, 1_500.0, places=6)
        self.assertAlmostEqual(direct.waste_m3, 1_000.0, places=6)

    def test_the_scope_limits_the_cubication_to_its_polygon(self) -> None:
        """El ámbito (la planta del modelo de bloques) recorta la cubicación: con la mitad oeste, A2 solo es mineral (1.000 t) y no tiene estéril."""
        ring = np.array([[391_000.0, 4_573_000.0], [391_010.0, 4_573_000.0], [391_010.0, 4_573_020.0], [391_000.0, 4_573_020.0]])
        scope = (bank.polygons.Polygon(1, "oeste", (ring,)),)
        first, second = bank.cubicate_advances(self.ground, [self.first, self.second], self.units, self.temp, scope=scope)
        self.assertAlmostEqual(first.ore_t, 500.0, places=6)
        self.assertAlmostEqual(first.waste_m3, 600.0, places=6)
        self.assertAlmostEqual(second.ore_t, 1_000.0, places=6)
        self.assertAlmostEqual(second.waste_m3, 0.0, places=6)

    def test_a_base_that_is_a_surface_and_a_surface_that_is_not_a_geotiff(self) -> None:
        """La base de una unidad puede ser un GeoTIFF (en la rejilla de la final o en otra, que se lleva a ella) y lo que no es un GeoTIFF es un error del lector, no una cifra."""
        base = Path(self.base.name, "base.tif")
        surface(base, np.full(self.GRID.shape, 97.0), self.GRID)
        units = (bank.UnitSpec("u1", "Estéril", False, 2.3, base), bank.UnitSpec("u2", "Mineral", True, 2.5, None))
        found = bank.cubicate(self.ground, self.first, units, self.temp)
        self.assertAlmostEqual(found.waste_m3, 600.0, places=6)
        self.assertAlmostEqual(found.ore_t, 500.0, places=6)
        broken = Path(self.base.name, "roto.tif")
        broken.write_bytes(b"no es un GeoTIFF")
        with self.assertRaises(Exception):  # noqa: B017 - el error del lector de GeoTIFF
            bank.cubicate(self.ground, broken, self.units, self.temp)
        with self.assertRaises(ValueError):
            bank.cubicate_advances(self.ground, [], self.units, self.temp)

    def test_the_advance_surfaces_are_found_by_name_and_the_highest_version_wins(self) -> None:
        """Las superficies de excavación al final de cada avance se reconocen por su nombre; de cada una, la versión mayor; sin ninguna, vacío; las curvas del plano no son superficies."""
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            names = ("Perfil_lote1_Z9_w05.tif", "Perfil_lote1_Z9_w07.tif", "Perfil_lote2_Z9_w07.tif", "Trazo_lote1_Z9_w07.gpkg",
                     "Trazo_lote2_Z9_w07.gpkg", "Trazo_lote1_Z8_w07.gpkg", "Perfil_final1_Z9_w03.tif")
            paths = []
            for index, name in enumerate(names):
                path = Path(base, name)
                path.write_bytes(bytes([index]))
                paths.append(path)
            found = bank.advance_surfaces(paths, LAYOUT)
            self.assertEqual({number: path.name for number, path in found.items()}, {1: "Perfil_lote1_Z9_w07.tif", 2: "Perfil_lote2_Z9_w07.tif"})
            self.assertEqual(bank.advance_surfaces(paths[3:], LAYOUT), {})
            self.assertEqual(bank.curve_files(paths, LAYOUT), 2)


class WholeBankTest(unittest.TestCase):
    """La comparación entera sobre un banco sintético que da exactamente las cifras inventadas (CE-022-08)."""

    def run_on(self, **options: bool) -> unittest.TestResult:
        with tempfile.TemporaryDirectory(prefix="gbp-") as base:
            built = Bank(Path(base), **options)
            return run_bank(built.folder)

    def test_everything_that_the_bank_brings_is_compared_and_the_advance_surfaces_are_skipped(self) -> None:
        """CE-022-08: con el banco sintético, las cifras de la referencia (A1 y A2 a ±0,1 %), el recuento de los bloques, la calibración (+6,5 % y −9,5 %), la explicación de la diferencia con la versión anterior y el pit
        (desmonte = el volumen de los bloques) **pasan**; la cubicación de las superficies de avance se **omite** («sin ejecutar con los datos originales») y no cuenta como verde."""
        result = self.run_on()
        self.assertEqual((result.failures, result.errors), ([], []))
        self.assertEqual(result.testsRun, 6)
        self.assertEqual(len(result.skipped), 1)
        reason = result.skipped[0][1]
        self.assertIn("OMITIDO: b: CE-022-08 sin ejecutar con los datos originales", reason)
        self.assertIn("A1, A2", reason)
        self.assertNotIn("A3", reason)

    def test_without_the_previous_version_the_difference_cannot_be_explained(self) -> None:
        """Sin la versión anterior de los avances, la explicación se omite con su motivo (y la calibración, las cifras y el recuento siguen pasando)."""
        result = self.run_on(previous=False)
        self.assertEqual((result.failures, result.errors), ([], []))
        reasons = sorted(reason for _, reason in result.skipped)
        self.assertEqual(len(reasons), 2)
        self.assertIn("la versión anterior", reasons[0] + reasons[1])

    def test_a_bank_without_the_front_is_skipped(self) -> None:
        """Sin los avances del frente, el banco no trae lo de CE-022-08: toda la comparación se omite con su motivo."""
        result = self.run_on(west=False)
        self.assertEqual((result.testsRun, result.failures, result.errors), (0, [], []))
        self.assertIn("OMITIDO: b: el banco no trae lo de CE-022-08", result.skipped[0][1])

    def test_with_the_advance_surfaces_it_cubicates_for_real_and_fails_if_they_are_not_inside_d16(self) -> None:
        """CE-022-08, D-16: si el banco trae las superficies de A1 y A2, la comparación **cubica de verdad** y falla, diciendo la cifra, si su volumen no sale a ≤ 0,6 % del de los bloques: las del banco sintético (2 y 4 m de excavación en
        toda la planta) no dan el volumen de los bloques de la referencia (≤ 0,6 %, DIFF-022b), así que falla una sola prueba, la de las superficies de avance (nunca se omite ni se ajusta nada)."""
        result = self.run_on(advance_surfaces=True)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.skipped, [])
        self.assertEqual(len(result.failures), 1)
        test, message = result.failures[0]
        self.assertIn("test_the_advance_surfaces_need_the_original_inputs", str(test))
        self.assertIn("['a1', 'a2']", message)

    def test_surfaces_that_give_the_volume_of_the_blocks_pass_and_ore_and_waste_have_no_tolerance_of_their_own(self) -> None:
        """CE-022-08, D-16 (DIFF-022b): si las superficies de avance dan el volumen de los bloques (1,0) o a ±0,5 %, la comparación **pasa** aunque el mineral y el estéril cubicados no salgan a ±0,1 % (se
        dan, sin tolerancia propia); a +0,7 % falla solo la de las superficies de avance y dice los dos avances."""
        for scale in (1.0, 1.005, 0.995):
            with self.subTest(escala=scale):
                result = self.run_on(advance_surfaces=True, surfaces_scale=scale)
                self.assertEqual((result.failures, result.errors, result.skipped), ([], [], []))
                self.assertEqual(result.testsRun, 6)
        result = self.run_on(advance_surfaces=True, surfaces_scale=1.007)
        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 1)
        self.assertIn("test_the_advance_surfaces_need_the_original_inputs", str(result.failures[0][0]))
        self.assertIn("['a1', 'a2']", result.failures[0][1])


if __name__ == "__main__":
    unittest.main()
