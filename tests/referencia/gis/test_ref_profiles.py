# SPDX-License-Identifier: GPL-3.0-or-later
"""Casos de referencia de los perfiles (spec 028, T01; HU-028-1 y 2; CE-028-01 a 03; plan 028 §7.1).

Cada clase tiene **el caso con sus cifras a mano** (del oráculo ``tests/support/profile_hand.py``, independiente del producto), que se
comprueban ya, y **el cable del motor**: mientras la pieza del motor que el CE necesita no exista, la prueba comprueba ese rojo
(``ModuleNotFoundError`` del módulo, o la función que falta) en lugar de marcarse ``expectedFailure``, que la regla TST-07 y
``tools/check.py`` no dan por verde. La tarea que crea la pieza **ve fallar el cable** y lo sustituye por la comparación del motor con
estas cifras:

| CE | Pieza | Tarea |
| --- | --- | --- |
| CE-028-01, plano (también a −81°) | ``gis.profiles.sample_profile`` | T02 (hecha: el motor frente al oráculo) |
| CE-028-02, cono de la 006 | ``gis.profiles.sample_profile`` | T02 (hecha; el alzado sin comprimir: T08) |
| CE-028-03, serie cada 50 m | ``gis.profiles.series`` | T03 (hecha); el CSV reabierto bit a bit: T07 (hecha) |

El contrato que esperan estas pruebas es el del plan 028 §5.3: ``profiles.stations(trace (k, 2), step_m)`` con ``s``, ``x`` e ``y``;
``profiles.sample_profile(stations, [(nombre, Raster | Tin), …])`` con ``z`` de forma ``(superficies, estaciones)`` y NaN en los
huecos; y ``profiles.series(axis, start_m, step_m, left_m, right_m)`` con ``profiles``, cada uno con ``name``, ``pk_m`` y ``trace``
``(2, 2)`` del extremo izquierdo al derecho.
"""

from __future__ import annotations

import math
import sqlite3
import unittest

import numpy as np

from tests.support import profile_csv
from tests.support import profile_hand as hand
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
georef = import_geoblender("core.georef")
CATALOG = georef.load_catalog()
CRS, VERTICAL = CATALOG.horizontal(25830), CATALOG.vertical(5782)

TOL_PLANE_M = 1e-9
"""CE-028-01: el perfil de un plano, ≤ 10⁻⁹ m de la cota analítica."""
TOL_CONE_M = 0.01
"""CE-028-02: el perfil del cono por su vértice, ≤ 0,01 m del teórico para radios ≥ 20 m."""
MIN_RADIUS_M = 20.0
TOL_PERPENDICULAR_DEG = 0.01
"""CE-028-03 y RF-028-07: cada transversal, perpendicular al eje ±0,01°."""

E0, N0 = hand.E0, hand.N0
PLANE = hand.Plane(400.0, 0.12, -0.05, E0, N0)
"""CE-028-01: z = 400 + 0,12·(x − E0) − 0,05·(y − N0) sobre una rejilla de 200 × 200 celdas de 1 m (valores inventados)."""
PLANE_GRID = hand.GridSpec(west=E0, north=N0 + 200.0, dx=1.0, dy=1.0, ncols=200, nrows=200)
PLANE_TRACE = [(E0 + 10.2, N0 + 15.7), (E0 + 120.4, N0 + 80.3), (E0 + 175.0, N0 + 30.9)]
"""CE-028-01: traza de tres vértices que no caen en centros de celda."""
ANGLE_DEG = -81.0
"""CE-028-01 y 02: la traza a −81° del este, la de la sección del frente norte que RecMin comprimía (spec 028 §1)."""
STEP_M = 0.5


def _skewed_trace(start: tuple[float, float], length_m: float) -> list[tuple[float, float]]:
    angle = math.radians(ANGLE_DEG)
    return [start, (start[0] + length_m * math.cos(angle), start[1] + length_m * math.sin(angle))]


PLANE_SKEWED = _skewed_trace((E0 + 100.3, N0 + 190.1), 180.0)
CONE_SIZE = 120
CONE_GRID = hand.GridSpec(west=E0, north=N0 + CONE_SIZE, dx=1.0, dy=1.0, ncols=CONE_SIZE, nrows=CONE_SIZE)
CONE_TRACE = [(E0 + 0.5, hand.CONE_APEX[1]), (E0 + CONE_SIZE - 0.5, hand.CONE_APEX[1])]
"""CE-028-02: la traza de oeste a este por el vértice del cono, de centro a centro de la rejilla."""
SERIES_AXIS = [(E0 + 20.0, N0 + 20.0), (E0 + 170.0, N0 + 20.0), (E0 + 170.0, N0 + 140.0)]
"""CE-028-03: eje en L de 150 + 120 m; serie cada 50 m desde 0 con 25 m a cada lado (valores inventados)."""
SERIES_STEP_M, SERIES_SIDE_M = 50.0, 25.0


def assert_engine_missing(test: unittest.TestCase, module: str, name: str, task: str) -> None:
    """El rojo de un CE cuyo motor no existe: ``geoblender.<module>`` no se importa (``ModuleNotFoundError`` de ese mismo módulo) o no
    tiene ``name``. Cuando la ``task`` lo crea, esto falla y la tarea pone aquí la comparación del motor con el oráculo."""
    try:
        found = import_geoblender(module)
    except ModuleNotFoundError as error:
        test.assertEqual(error.name, f"geoblender.{module}", "falla otra importación, no la del motor que falta")
        return
    test.assertFalse(hasattr(found, name), f"«{module}.{name}» ya existe: la {task} sustituye este cable por la comparación del motor "
                                            "con el oráculo a mano (tests/support/profile_hand.py)")


def _raster(grid: hand.GridSpec, values: np.ndarray) -> object:
    values.flags.writeable = False
    return gis.Raster(gis.Grid(grid.west, grid.north, grid.dx, grid.dy, grid.ncols, grid.nrows), values, CRS, VERTICAL)


def _engine_profile(raster: object, trace: list[tuple[float, float]]) -> object:
    profiles = import_geoblender("gis.profiles")
    return profiles.sample_profile(profiles.stations(np.asarray(trace), STEP_M), [("Superficie", raster)])


def _oracle_profile(grid: hand.GridSpec, values: np.ndarray, trace: list[tuple[float, float]]) -> tuple[hand.Stations, np.ndarray]:
    found = hand.stations(trace, STEP_M)
    return found, hand.bilinear(grid, values, found.x, found.y)


class Ce01PlaneTest(unittest.TestCase):
    """CE-028-01: en un plano inclinado, las cotas del perfil coinciden con las analíticas (≤ 10⁻⁹ m) en todas las estaciones, también
    en una traza a −81°."""

    def test_oracle_matches_the_plane(self) -> None:
        values = PLANE.z(*PLANE_GRID.centers())
        for trace in (PLANE_TRACE, PLANE_SKEWED):
            stations, z = _oracle_profile(PLANE_GRID, values, trace)
            self.assertFalse(np.isnan(z).any())
            self.assertLess(float(np.max(np.abs(z - PLANE.z(stations.x, stations.y)))), TOL_PLANE_M)

    def test_skewed_trace_keeps_its_length(self) -> None:
        """La abscisa de la última estación de la traza a −81° es su longitud en planta: nada se proyecta sobre los ejes."""
        stations = hand.stations(PLANE_SKEWED, STEP_M)
        self.assertAlmostEqual(float(stations.s[-1]), 180.0, delta=TOL_PLANE_M)

    def test_engine(self) -> None:
        """El motor (T02): las mismas estaciones que el oráculo, bit a bit, y cotas a ≤ 10⁻⁹ m de las analíticas y de la bilineal
        del oráculo, con las dos trazas; sin huecos."""
        values = PLANE.z(*PLANE_GRID.centers())
        raster = _raster(PLANE_GRID, values)
        for trace in (PLANE_TRACE, PLANE_SKEWED):
            with self.subTest(trace=trace):
                expected, oracle = _oracle_profile(PLANE_GRID, values, trace)
                found = _engine_profile(raster, trace)
                for name in ("s", "x", "y"):
                    self.assertTrue(np.array_equal(getattr(found.stations, name), getattr(expected, name)), name)
                self.assertLess(float(np.max(np.abs(found.z[0] - PLANE.z(expected.x, expected.y)))), TOL_PLANE_M)
                self.assertLess(float(np.max(np.abs(found.z[0] - oracle))), TOL_PLANE_M)
                self.assertEqual(found.holes, ((),))
        self.assertAlmostEqual(float(_engine_profile(raster, PLANE_SKEWED).stations.s[-1]), 180.0, delta=TOL_PLANE_M)


class Ce02ConeTest(unittest.TestCase):
    """CE-028-02: en el cono de la 006 (celda de 1 m), el perfil por el vértice queda a ≤ 0,01 m del teórico para radios ≥ 20 m."""

    def test_oracle_is_within_a_centimetre(self) -> None:
        values = hand.cone_z(*CONE_GRID.centers())
        stations, z = _oracle_profile(CONE_GRID, values, CONE_TRACE)
        radius = np.hypot(stations.x - hand.CONE_APEX[0], stations.y - hand.CONE_APEX[1])
        far = radius >= MIN_RADIUS_M
        self.assertGreater(int(far.sum()), 100)
        self.assertLessEqual(float(np.max(np.abs(z[far] - hand.cone_z(stations.x[far], stations.y[far])))), TOL_CONE_M)

    def test_engine(self) -> None:
        """El motor (T02): a ≤ 0,01 m del cono teórico para radios ≥ 20 m y a ≤ 10⁻⁹ m de la bilineal del oráculo."""
        values = hand.cone_z(*CONE_GRID.centers())
        found = _engine_profile(_raster(CONE_GRID, values), CONE_TRACE)
        stations = found.stations
        radius = np.hypot(stations.x - hand.CONE_APEX[0], stations.y - hand.CONE_APEX[1])
        far = radius >= MIN_RADIUS_M
        self.assertGreater(int(far.sum()), 100)
        self.assertLessEqual(float(np.max(np.abs(found.z[0][far] - hand.cone_z(stations.x[far], stations.y[far])))), TOL_CONE_M)
        _, oracle = _oracle_profile(CONE_GRID, values, CONE_TRACE)
        self.assertLess(float(np.max(np.abs(found.z[0] - oracle))), TOL_PLANE_M)


class Ce03SeriesTest(unittest.TestCase):
    """CE-028-03: en un eje en L, la serie cada 50 m da los PK esperados y cada transversal es perpendicular al eje (±0,01°); su CSV
    reabierto reproduce las cotas guardadas bit a bit."""

    def test_oracle_pks_and_perpendicularity(self) -> None:
        found = hand.series(SERIES_AXIS, 0.0, SERIES_STEP_M, SERIES_SIDE_M, SERIES_SIDE_M)
        self.assertEqual([item.pk_m for item in found], [0.0, 50.0, 100.0, 150.0, 200.0, 250.0])
        self.assertEqual([item.name for item in found], ["P-0+000", "P-0+050", "P-0+100", "P-0+150", "P-0+200", "P-0+250"])
        for item in found:
            self.assertLessEqual(hand.perpendicular_error_deg(SERIES_AXIS, item), TOL_PERPENDICULAR_DEG)
            self.assertAlmostEqual(float(np.hypot(*(item.trace[1] - item.trace[0]))), 2 * SERIES_SIDE_M, delta=TOL_PLANE_M)
        self.assertEqual(hand.crossings(found), [])

    def test_engine(self) -> None:
        """El motor (T03): los PK y los nombres del oráculo, los mismos transversales bit a bit, cada uno perpendicular al eje
        (±0,01°) y de 50 m, sin cruces ni avisos; el longitudinal, la traza del eje."""
        profiles = import_geoblender("gis.profiles")
        found = profiles.series(np.asarray(SERIES_AXIS), 0.0, SERIES_STEP_M, SERIES_SIDE_M, SERIES_SIDE_M, longitudinal=True)
        expected = hand.series(SERIES_AXIS, 0.0, SERIES_STEP_M, SERIES_SIDE_M, SERIES_SIDE_M)
        self.assertEqual([item.pk_m for item in found.profiles], [0.0, 50.0, 100.0, 150.0, 200.0, 250.0])
        self.assertEqual([item.name for item in found.profiles], [item.name for item in expected])
        for item, oracle in zip(found.profiles, expected, strict=True):
            self.assertTrue(np.array_equal(item.trace, oracle.trace), item.name)
            self.assertLessEqual(hand.perpendicular_error_deg(SERIES_AXIS, item), TOL_PERPENDICULAR_DEG)
            self.assertAlmostEqual(float(np.hypot(*(item.trace[1] - item.trace[0]))), 2 * SERIES_SIDE_M, delta=TOL_PLANE_M)
        self.assertEqual(found.crossings, ())
        self.assertEqual(found.warnings, ())
        self.assertTrue(np.array_equal(found.longitudinal, np.asarray(SERIES_AXIS)))

    def test_csv_reopened_gives_the_saved_values_bit_for_bit(self) -> None:
        """CE-028-03, segunda parte (T07; RF-028-12, RF-028-04): la serie (y su longitudinal) sobre el plano de CE-028-01 y otro con
        un bloque sin dato, guardada en sus tablas y leída (lo guardado), a CSV y reabierto con ``tests/support/profile_csv.py`` (que no
        importa el producto): cada perfil con su PK y, en cada estación, la abscisa, X, Y y las dos cotas **bit a bit**; los huecos
        (el bloque y lo que sale de la rejilla al sur del eje), celdas vacías."""
        store = import_geoblender("gis.profile_store")
        profiles = import_geoblender("gis.profiles")
        gpkg_base = import_geoblender("core.gpkg.base")
        values = PLANE.z(*PLANE_GRID.centers())
        holed = values + 5.0
        holed[100:140, 60:120] = np.nan
        surfaces = [("Terreno", _raster(PLANE_GRID, values)), ("Explotación", _raster(PLANE_GRID, holed))]
        axis = np.asarray(SERIES_AXIS)
        found = profiles.series(axis, 0.0, SERIES_STEP_M, SERIES_SIDE_M, SERIES_SIDE_M, longitudinal=True)
        traces = [(item.name, item.pk_m, item.trace) for item in found.profiles] + [("Longitudinal", None, found.longitudinal)]
        sections = [store.Section(index, name, pk, trace, profiles.sample_profile(profiles.stations(trace, STEP_M), surfaces))
                    for index, (name, pk, trace) in enumerate(traces)]
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        gpkg_base.create_base(conn, CRS)
        locators = {table.part: store.dataset_locator("Serie", table.part) for table in store.TABLES}
        rows = {"trace": store.trace_rows(sections, CRS.epsg), "st": store.station_rows(sections),
                "srf": [(name, name.lower(), "", "", "current", "0" * 64) for name, _raster_ in surfaces]}
        with conn:
            for part, locator in locators.items():
                store.write_table(conn, part, locator, rows[part], srs_id=CRS.epsg, identifier=f"Serie {locator}")
        saved, stored_surfaces = store.read_tables(conn, locators)
        stored = store.StoredProfile("Serie", store.KIND_SERIES, "", "", store.PROFILE, {}, saved, stored_surfaces, ())
        header = store.profile_csv_header(stored, project="Referencia", crs="EPSG:25830", vertical="EPSG:5782")
        parsed = profile_csv.parse(store.profile_csv_bytes(store.profile_csv_rows(stored, header=header)))
        self.assertEqual(parsed.surfaces, ["Terreno", "Explotación"])
        self.assertEqual([item.name for item in parsed.sections],
                         ["P-0+000", "P-0+050", "P-0+100", "P-0+150", "P-0+200", "P-0+250", "Longitudinal"])
        holes = 0
        for section, csv_section in zip(saved, parsed.sections, strict=True):
            with self.subTest(profile=section.name):
                s, x, y, z = csv_section.arrays()
                points = section.profile.stations
                self.assertEqual((s.tobytes(), x.tobytes(), y.tobytes()), (points.s.tobytes(), points.x.tobytes(), points.y.tobytes()))
                self.assertTrue(np.array_equal(np.isnan(z), np.isnan(section.profile.z)))
                self.assertEqual(np.nan_to_num(z).tobytes(), np.nan_to_num(section.profile.z).tobytes())
                holes += int(np.isnan(z).sum())
        self.assertGreater(holes, 0, "la serie cruza huecos")


if __name__ == "__main__":
    unittest.main()
