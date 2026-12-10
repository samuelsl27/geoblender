# SPDX-License-Identifier: GPL-3.0-or-later
"""Estaciones, validación de la traza y muestreo de un perfil (spec 028, T02; RF-028-01 a 04; plan 028 §5.3 y §5.4 A1 y A2).

``gis.profiles`` frente al oráculo a mano (``tests/support/profile_hand.py``): las mismas estaciones bit a bit, la bilineal de la
rejilla (D-1) y la lineal del TIN sobre un plano, los huecos como intervalos con la abscisa de su primera y su última estación sin
cota, los rechazos de una traza con capa, línea y valor, y el rechazo de superficies con distinto CRS o datum. Rejillas de
≤ 200 × 200 celdas y valores inventados.
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from tests.support import profile_hand as hand
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
georef = import_geoblender("core.georef")
profiles = import_geoblender("gis.profiles")

TOL_M = 1e-9
E0, N0 = hand.E0, hand.N0
CATALOG = georef.load_catalog()
CRS = CATALOG.horizontal(25830)
VERTICAL = CATALOG.vertical(5782)
PLANE = hand.Plane(512.0, 0.08, 0.03, E0, N0)
GRID = hand.GridSpec(west=E0, north=N0 + 100.0, dx=1.0, dy=1.0, ncols=100, nrows=100)
TRACES = (
    [(E0 + 5.3, N0 + 7.1), (E0 + 90.2, N0 + 60.4)],
    [(E0 + 10.0, N0 + 10.0), (E0 + 13.0, N0 + 10.0), (E0 + 13.0, N0 + 14.0)],
    [(E0 + 20.0, N0 + 20.0), (E0 + 24.0005, N0 + 20.0)],
    [(E0 + 40.1, N0 + 95.2), (E0 + 40.1 + 80.0 * math.cos(math.radians(-81.0)), N0 + 95.2 + 80.0 * math.sin(math.radians(-81.0)))],
    [(E0 + 2.0, N0 + 2.0), (E0 + 50.0, N0 + 80.0), (E0 + 97.0, N0 + 3.0), (E0 + 60.0, N0 + 40.0)],
)
WINDOW = georef.Window(E0, N0, E0 + 100.0, N0 + 100.0)


def _grid(spec: hand.GridSpec = GRID):
    return gis.Grid(spec.west, spec.north, spec.dx, spec.dy, spec.ncols, spec.nrows)


def _raster(values: np.ndarray, crs=CRS, vertical=VERTICAL, spec: hand.GridSpec = GRID):
    values.flags.writeable = False
    return gis.Raster(_grid(spec), values, crs, vertical)


def _plane_raster():
    return _raster(PLANE.z(*GRID.centers()))


def _plane_tin(meta: dict | None = None):
    """Dos triángulos que cubren el cuadro [E0, E0 + 100] × [N0, N0 + 100], con los vértices sobre el plano."""
    x = np.array([E0, E0 + 100.0, E0 + 100.0, E0])
    y = np.array([N0, N0, N0 + 100.0, N0 + 100.0])
    vertices = np.column_stack([x, y, PLANE.z(x, y)])
    faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int32)
    given = {"crs_epsg": 25830, "vertical": "EPSG:5782"} if meta is None else meta
    return gis.Tin(vertices, faces, np.empty((0, 2), dtype=np.int32), np.zeros(4, dtype=np.uint8), meta=given)


class StationsTest(unittest.TestCase):
    def test_same_stations_as_the_oracle(self) -> None:
        """RF-028-01 (A1): vértices siempre, un punto cada paso y el final, sin duplicar a menos de 1 mm; bit a bit como el
        oráculo, también la marca de vértice."""
        for trace in TRACES:
            for step in (0.5, 1.0, 2.0, 7.3):
                with self.subTest(trace=trace, step=step):
                    found = profiles.stations(np.asarray(trace), step)
                    expected = hand.stations(trace, step)
                    for name in ("s", "x", "y", "vertex"):
                        self.assertTrue(np.array_equal(getattr(found, name), getattr(expected, name)), name)
                    self.assertEqual(found.s.dtype, np.float64)

    def test_vertices_and_the_end_are_stations(self) -> None:
        """RF-028-01: la traza en L de 3 + 4 m con paso 2 m tiene estación en el vértice (s = 3) y en el final (s = 7)."""
        found = profiles.stations(np.array([(0.0, 0.0), (3.0, 0.0), (3.0, 4.0)]), 2.0)
        self.assertEqual(found.s.tolist(), [0.0, 2.0, 3.0, 4.0, 6.0, 7.0])
        self.assertEqual(found.vertex.tolist(), [True, False, True, False, False, True])
        self.assertEqual(found.xy.shape, (6, 2))
        self.assertEqual(len(found), 6)

    def test_step_must_be_positive(self) -> None:
        """Un paso nulo, negativo o no finito es un error del programa (el paso lo valida la orden)."""
        for step in (0.0, -1.0, math.inf, math.nan):
            with self.subTest(step=step), self.assertRaises(ValueError):
                profiles.stations(np.array([(0.0, 0.0), (1.0, 0.0)]), step)

    def test_trace_is_not_modified(self) -> None:
        trace = np.array(TRACES[1])
        trace.flags.writeable = False
        profiles.stations(trace, 1.0)


class ValidateTraceTest(unittest.TestCase):
    """RF-028-03: una traza no válida se rechaza con la capa, la línea y el valor."""

    def _rejected(self, trace, code: str, window=WINDOW):
        found = profiles.validate_trace(np.asarray(trace, dtype=np.float64), window, layer="Ejes norte", line=7)
        self.assertIsNotNone(found)
        self.assertEqual(found.code, code)
        self.assertEqual(found.row, 7)
        self.assertIn("«Ejes norte»", found.reason)
        self.assertIn("7", found.reason)
        self.assertEqual(hand.trace_problem(trace, None if window is None else
                                            (window.xmin, window.ymin, window.xmax, window.ymax)),
                         code.removeprefix("gis.profile_trace_"))
        return found

    def test_valid_traces(self) -> None:
        for trace in TRACES:
            with self.subTest(trace=trace):
                self.assertIsNone(profiles.validate_trace(np.asarray(trace), WINDOW, layer="Ejes", line=1))
                self.assertIsNone(profiles.validate_trace(np.asarray(trace), None, layer="Ejes", line=1))

    def test_too_few_vertices(self) -> None:
        """Un solo vértice, o todos iguales (longitud nula): el valor es el número de vértices distintos."""
        found = self._rejected([(E0 + 1.0, N0 + 1.0)], "gis.profile_trace_too_few_vertices")
        self.assertIn("1 vértice", found.reason)
        self._rejected([(E0 + 1.0, N0 + 1.0)] * 3, "gis.profile_trace_too_few_vertices")

    def test_repeated_vertex(self) -> None:
        """Dos vértices seguidos iguales: el valor es el número del vértice repetido y sus coordenadas."""
        found = self._rejected([(E0 + 1.0, N0 + 1.0), (E0 + 5.0, N0 + 1.0), (E0 + 5.0, N0 + 1.0), (E0 + 9.0, N0 + 3.0)],
                               "gis.profile_trace_repeated_vertex")
        self.assertIn("vértice 3", found.reason)
        self.assertIn("700 005,00", found.reason)

    def test_outside_the_work_window(self) -> None:
        """Una traza que no toca la ventana de trabajo; una que la cruza sin vértices dentro sí vale."""
        found = self._rejected([(E0 - 50.0, N0 - 50.0), (E0 - 10.0, N0 - 20.0)], "gis.profile_trace_outside_window")
        self.assertIn("ventana de trabajo", found.reason)
        self.assertIsNone(profiles.validate_trace(np.array([(E0 - 10.0, N0 + 50.0), (E0 + 110.0, N0 + 50.0)]), WINDOW,
                                                  layer="Ejes", line=1))

    def test_malformed_input_is_a_program_error(self) -> None:
        for trace in (np.zeros((3, 3)), np.array([(0.0, 0.0), (math.nan, 1.0)])):
            with self.subTest(trace=trace), self.assertRaises(ValueError):
                profiles.validate_trace(trace, WINDOW, layer="Ejes", line=1)


class SampleProfileTest(unittest.TestCase):
    def test_plane_raster_and_tin(self) -> None:
        """RF-028-01 (D-1): en un plano, la bilineal de la rejilla y la lineal del TIN dan la cota analítica (≤ 10⁻⁹ m) y la
        rejilla coincide con la bilineal del oráculo."""
        raster, tin = _plane_raster(), _plane_tin()
        values = PLANE.z(*GRID.centers())
        trace = [(E0 + 0.5, N0 + 0.5), (E0 + 60.0, N0 + 99.5), (E0 + 99.5, N0 + 10.25)]
        stations = profiles.stations(np.asarray(trace), 0.5)
        found = profiles.sample_profile(stations, [("Terreno", raster), ("Diseño", tin)])
        self.assertEqual(found.names, ("Terreno", "Diseño"))
        self.assertEqual(found.z.shape, (2, len(stations)))
        self.assertEqual(found.z.dtype, np.float64)
        self.assertIs(found.stations, stations)
        expected = PLANE.z(stations.x, stations.y)
        self.assertLess(float(np.max(np.abs(found.z - expected))), TOL_M)
        self.assertLess(float(np.max(np.abs(found.z[0] - hand.bilinear(GRID, values, stations.x, stations.y)))), TOL_M)
        self.assertEqual(found.holes, ((), ()))

    def test_holes_are_intervals_and_never_joined(self) -> None:
        """RF-028-04: un bloque sin dato y el tramo fuera de la rejilla son huecos, NaN en sus estaciones, con la abscisa de su
        primera y su última estación sin cota, como el oráculo."""
        values = PLANE.z(*GRID.centers())
        values[40:50, 30:45] = np.nan
        raster = _raster(values)
        trace = np.array([(E0 + 10.0, N0 + 55.0), (E0 + 130.0, N0 + 55.0)])
        stations = profiles.stations(trace, 0.5)
        found = profiles.sample_profile(stations, [("Con hueco", raster)])
        oracle = hand.bilinear(GRID, values, stations.x, stations.y)
        self.assertTrue(np.array_equal(np.isnan(found.z[0]), np.isnan(oracle)))
        expected = hand.holes(stations.s, oracle)
        self.assertEqual(len(expected), 2)
        self.assertEqual(found.holes, (tuple(expected),))
        first, last = found.holes[0][0]
        self.assertLess(first, last)
        inside = (stations.s >= first) & (stations.s <= last)
        self.assertTrue(np.isnan(found.z[0][inside]).all())
        self.assertFalse(np.isnan(found.z[0][stations.s < first]).any())

    def test_tin_outside_is_a_hole(self) -> None:
        """RF-028-04: fuera del TIN no hay cota."""
        stations = profiles.stations(np.array([(E0 + 50.0, N0 + 50.0), (E0 + 150.0, N0 + 50.0)]), 1.0)
        found = profiles.sample_profile(stations, [("TIN", _plane_tin())])
        self.assertEqual(len(found.holes[0]), 1)
        self.assertGreater(found.holes[0][0][0], 50.0 - TOL_M)
        self.assertEqual(found.holes[0][0][1], float(stations.s[-1]))

    def test_inputs_are_not_modified(self) -> None:
        """Constitución, principio 7: ni la traza ni las superficies se tocan (arrays de solo lectura)."""
        trace = np.array(TRACES[0])
        trace.flags.writeable = False
        stations = profiles.stations(trace, 1.0)
        profiles.sample_profile(stations, [("Terreno", _plane_raster())])


class SurfaceReferenceTest(unittest.TestCase):
    """RF-028-02: un perfil no mezcla superficies con distinto CRS o datum."""

    def setUp(self) -> None:
        self.stations = profiles.stations(np.array(TRACES[0]), 1.0)

    def _error(self, surfaces) -> object:
        with self.assertRaises(gis.GisError) as caught:
            profiles.sample_profile(self.stations, surfaces)
        return caught.exception

    def test_other_crs_is_rejected(self) -> None:
        error = self._error([("Terreno", _plane_raster()), ("Final", _raster(PLANE.z(*GRID.centers()),
                                                                            crs=CATALOG.horizontal(25829)))])
        self.assertEqual(error.code, "gis.profile_crs_mismatch")
        self.assertIn("«Terreno»", error.text)
        self.assertIn("«Final»", error.text)
        self.assertIn("EPSG:25829", error.text)

    def test_other_vertical_datum_is_rejected(self) -> None:
        local = georef.VerticalRef("local", None, "Referencia local", None, "NP-0 inventado")
        error = self._error([("Terreno", _plane_raster()), ("Final", _raster(PLANE.z(*GRID.centers()), vertical=local))])
        self.assertEqual(error.code, "gis.profile_crs_mismatch")
        self.assertIn("NP-0 inventado", error.text)

    def test_tin_compared_by_its_meta(self) -> None:
        """Un TIN lleva su CRS y su datum en el ``meta`` de su fichero; distinto CRS se rechaza y sin ellos no se suponen."""
        profiles.sample_profile(self.stations, [("Terreno", _plane_raster()), ("TIN", _plane_tin())])
        error = self._error([("Terreno", _plane_raster()), ("TIN", _plane_tin({"crs_epsg": 25829, "vertical": "EPSG:5782"}))])
        self.assertEqual(error.code, "gis.profile_crs_mismatch")
        error = self._error([("TIN", _plane_tin({}))])
        self.assertEqual(error.code, "gis.profile_surface_crs_undeclared")
        self.assertIn("«TIN»", error.text)

    def test_no_surface_is_a_program_error(self) -> None:
        with self.assertRaises(ValueError):
            profiles.sample_profile(self.stations, [])
        with self.assertRaises(TypeError):
            profiles.sample_profile(self.stations, [("Otra", np.zeros((3, 3)))])


if __name__ == "__main__":
    unittest.main()
