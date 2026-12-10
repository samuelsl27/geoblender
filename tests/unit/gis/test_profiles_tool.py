# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que la herramienta de perfil pide al dominio (spec 028, T09; RF-028-10; plan 028 §5.4 A2 y P-2).

- :func:`gis.profiles.trace_window`: las filas y columnas de una rejilla que cubren una caja de la traza más una celda (lo que se lee
  por ventana), recortadas a la rejilla; una traza fuera de ella da una ventana de una celda.
- :func:`gis.profiles.nearest_line`: la línea más cercana a un punto dentro de una tolerancia (la tecla ``L``), o ninguna.

Valores inventados.
"""

import unittest

import numpy as np

from tests.support.package import import_geoblender

profiles = import_geoblender("gis.profiles")
gis = import_geoblender("gis")

WEST, NORTH = 431000.0, 4402000.0
GRID = gis.Grid(WEST, NORTH, 2.0, 2.0, 50, 40)


class TraceWindowTest(unittest.TestCase):
    """RF-028-10, P-2: la ventana de la traza."""

    def test_the_box_plus_one_cell(self) -> None:
        """La caja de 10,5 a 30,2 m al este del borde oeste y de 20,1 a 49,9 m al sur del norte cubre las columnas 5 a 15 y las filas 10 a
        24; con una celda más, 4 a 16 y 9 a 25 (``stop`` exclusivo)."""
        rows, cols = profiles.trace_window(GRID, (WEST + 10.5, NORTH - 49.9), (WEST + 30.2, NORTH - 20.1))
        self.assertEqual((rows, cols), (slice(9, 26), slice(4, 17)))

    def test_bilinear_on_the_window_equals_the_whole_grid(self) -> None:
        """Lo muestreado en la ventana es, bit a bit, lo muestreado en la rejilla entera (la celda de más basta a la bilineal)."""
        catalog = import_geoblender("core.georef").load_catalog()
        x, y = GRID.centers()
        values = 300.0 + 0.3 * (x - WEST) + 0.1 * np.sin(y / 7.0)
        whole = gis.Raster(GRID, values, catalog.horizontal(25830), catalog.vertical(5782))
        trace = np.array([(WEST + 3.3, NORTH - 70.0), (WEST + 61.7, NORTH - 4.4), (WEST + 90.0, NORTH - 30.0)])
        rows, cols = profiles.trace_window(GRID, trace.min(axis=0), trace.max(axis=0))
        sub = gis.Grid(GRID.west + cols.start * GRID.dx, GRID.north - rows.start * GRID.dy, GRID.dx, GRID.dy, cols.stop - cols.start,
                       rows.stop - rows.start)
        part = gis.Raster(sub, values[rows, cols].copy(), whole.crs, whole.vertical)
        stations = profiles.stations(trace, 0.5)
        a = profiles.sample_profile(stations, [("A", whole)])
        b = profiles.sample_profile(stations, [("A", part)])
        self.assertTrue(np.array_equal(a.z, b.z, equal_nan=True))
        self.assertLess(sub.ncols * sub.nrows, GRID.ncols * GRID.nrows)

    def test_clipped_to_the_grid_and_never_empty(self) -> None:
        """Una caja que sale de la rejilla se recorta; una entera fuera, una sola celda (el muestreo da NaN fuera)."""
        rows, cols = profiles.trace_window(GRID, (WEST - 50.0, NORTH - 200.0), (WEST + 5.0, NORTH + 30.0))
        self.assertEqual((rows, cols), (slice(0, 40), slice(0, 4)))
        rows, cols = profiles.trace_window(GRID, (WEST + 500.0, NORTH + 500.0), (WEST + 600.0, NORTH + 600.0))
        self.assertEqual((rows.stop - rows.start, cols.stop - cols.start), (1, 1))
        self.assertTrue(0 <= rows.start < 40 and 0 <= cols.start < 50)


class NearestLineTest(unittest.TestCase):
    """RF-028-10: la línea bajo el ratón."""

    LINES = [np.array([(0.0, 0.0), (100.0, 0.0)]), np.array([(0.0, 10.0), (50.0, 60.0), (50.0, 200.0)]), np.array([(200.0, 0.0), (200.0, 1.0)])]

    def test_the_nearest_within_the_tolerance(self) -> None:
        self.assertEqual(profiles.nearest_line(self.LINES, (40.0, 3.0), 5.0), 0)
        self.assertEqual(profiles.nearest_line(self.LINES, (52.0, 120.0), 5.0), 1)
        self.assertEqual(profiles.nearest_line(self.LINES, (30.0, 41.0), 5.0), 1)  # junto al primer tramo de la segunda
        self.assertEqual(profiles.nearest_line(self.LINES, (200.0, 4.0), 5.0), 2)  # pasado su extremo, la distancia al extremo

    def test_none_beyond_the_tolerance_or_without_lines(self) -> None:
        self.assertIsNone(profiles.nearest_line(self.LINES, (150.0, 100.0), 5.0))
        self.assertIsNone(profiles.nearest_line([], (0.0, 0.0), 5.0))

    def test_ties_go_to_the_first(self) -> None:
        lines = [np.array([(0.0, 1.0), (10.0, 1.0)]), np.array([(0.0, -1.0), (10.0, -1.0)])]
        self.assertEqual(profiles.nearest_line(lines, (5.0, 0.0), 2.0), 0)


if __name__ == "__main__":
    unittest.main()
