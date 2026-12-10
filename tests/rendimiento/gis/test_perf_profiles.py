# SPDX-License-Identifier: GPL-3.0-or-later
"""Rendimiento de los perfiles (spec 028, T02 y T03; RNF-028-01, RNF-028-03 y RNF-028-07; plan 028 §7.3 y S-6).

Se ejecuta con ``tools/check.py --rendimiento``: el Python de Blender (su numpy 2.3.4) en el PC de referencia de la spec 001 §5.
Cada cifra es la mediana de 5 repeticiones, en una línea ``RNF-028-nn: …`` con el equipo y el intérprete.

- RNF-028-01: el perfil de **5 rejillas de 1.700 × 1.700 celdas de 1 m** (un tamaño inventado, algo mayor que el volumen de RNF-028-01) sobre una traza de 2 km con estaciones cada
  0,5 m (4.001 estaciones más los vértices), **con las rejillas ya leídas** (la caché de la herramienta, plan P-2): estaciones y
  muestreo, ≤ 1 s.
- S-6: aparte, y sin presupuesto (se informa), **leer las 5 rejillas por ventana** —el rectángulo de la traza más una celda,
  como ``design.surfaces.read_surface_window``— desde sus GeoTIFF del perfil ``project`` en ``%TEMP%``: la primera lectura y la
  mediana de 5. La primera no es «en frío» del todo: el sistema acaba de escribir los ficheros y los tiene en su caché.
- RNF-028-03 (T03): la **serie de 60 transversales de 400 m** (200 m a cada lado, cada 50 m desde el PK 25) sobre un **eje de 3 km**
  y su longitudinal, cada perfil con :func:`gis.profiles.stations` cada 1 m y :func:`gis.profiles.sample_profile` de **4 rejillas de
  1.700 × 1.700 celdas de 2 m** (tamaño inventado) ya leídas: serie, estaciones y muestreo, ≤ 5 s.
- RNF-028-07: el pico de memoria adicional (``tracemalloc``) del perfil en memoria y de la lectura por ventana, ≤ 1,5 GB.

Datos inventados (``tests/support/gis_perf.py``, la superficie de RNF-006-01), generados aquí y no versionados.
"""

from __future__ import annotations

import math
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

from tests.support import gis_perf as perf
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
georef = import_geoblender("core.georef")
geotiff = import_geoblender("gis.geotiff")
reader = import_geoblender("gis.geotiff.reader")
profiles = import_geoblender("gis.profiles")

PROFILE_BUDGET_S = 1.0  # RNF-028-01
SERIES_BUDGET_S = 5.0  # RNF-028-03
SERIES_SURFACES = 4
SERIES_CELL_M = 2.0  # 1.700 × 1.700 celdas de 2 m: tamaño inventado que cabe el eje de 3 km con sus transversales
SERIES_AXIS_M = 3000.0
SERIES_START_M, SERIES_STEP_M, SERIES_SIDE_M = 25.0, 50.0, 200.0
SERIES_STATION_M = 1.0
MEMORY_BUDGET_BYTES = int(1.5 * 1024**3)  # RNF-028-07
SURFACES = 5
NCOLS, NROWS = 1700, 1700  # celdas de 1 m: tamaño inventado, mayor que el volumen de RNF-028-01
STEP_M = 0.5
TRACE_LENGTH_M = 2000.0
CATALOG = georef.load_catalog()
CRS, VERTICAL = CATALOG.horizontal(25830), CATALOG.vertical(5782)
GRID = gis.Grid(perf.WEST, perf.SOUTH + NROWS, 1.0, 1.0, NCOLS, NROWS)
IO = geotiff.GeoTiffIO()


def _trace() -> np.ndarray:
    """Tres vértices dentro de la rejilla y 2.000 m exactos en planta."""
    a = np.array([perf.WEST + 100.3, perf.SOUTH + 200.7])
    b = np.array([perf.WEST + 900.1, perf.SOUTH + 1150.2])
    direction = np.array([940.0, -300.0]) / math.hypot(940.0, -300.0)
    c = b + (TRACE_LENGTH_M - float(np.hypot(*(b - a)))) * direction
    return np.vstack([a, b, c])


def _values(k: int) -> np.ndarray:
    x, y = GRID.centers()
    values = perf.surface(x, y) - 6.0 * k + 0.3 * k * np.sin(x / 37.0)
    if k == 2:
        values[900:1000, 500:650] = np.nan  # un hueco que corta la traza
    return values


class _Data:
    folder: Path
    rasters: list[object]
    files: list[Path]


_DATA = _Data()
_TEMP: tempfile.TemporaryDirectory | None = None


def setUpModule() -> None:
    global _TEMP
    _TEMP = tempfile.TemporaryDirectory(prefix="gb-prf-perf-")
    _DATA.folder = Path(_TEMP.name)
    _DATA.rasters, _DATA.files = [], []
    for k in range(SURFACES):
        raster = gis.Raster(GRID, _values(k), CRS, VERTICAL)
        path = _DATA.folder / f"gis_dtm_s{k}.tif"
        IO.write(raster, path, profile=gis.WriteProfile.PROJECT)
        _DATA.rasters.append(raster)
        _DATA.files.append(path)


def tearDownModule() -> None:
    global _TEMP
    if _TEMP is not None:
        _TEMP.cleanup()
        _TEMP = None


def _profile(rasters: list[object]) -> object:
    stations = profiles.stations(_trace(), STEP_M)
    return profiles.sample_profile(stations, [(f"Superficie {k + 1}", r) for k, r in enumerate(rasters)])


def _read_windows() -> list[object]:
    """Las 5 rejillas leídas por la ventana de la traza más una celda (plan 028 A2)."""
    trace = _trace()
    low, high = trace.min(axis=0), trace.max(axis=0)
    found = []
    for path in _DATA.files:
        with path.open("rb") as stream:
            header = reader.read_header(stream, path.stat().st_size, path.name, catalog=CATALOG)
            c0 = max(int(math.floor((low[0] - header.x0) / header.dx)) - 1, 0)
            c1 = min(int(math.ceil((high[0] - header.x0) / header.dx)) + 1, header.width)
            r0 = max(int(math.floor((header.y0 - high[1]) / header.dy)) - 1, 0)
            r1 = min(int(math.ceil((header.y0 - low[1]) / header.dy)) + 1, header.height)
            values = reader.read_window(stream, header, (r0, r1), (c0, c1))
        grid = gis.Grid(header.x0 + c0 * header.dx, header.y0 - r0 * header.dy, header.dx, header.dy, c1 - c0, r1 - r0)
        found.append(gis.Raster(grid, values, header.crs, header.vertical))
    return found


class ProfilePerformanceTest(unittest.TestCase):
    def test_rnf_028_01_in_memory(self) -> None:
        """RNF-028-01: 5 rejillas de 1.700 × 1.700 celdas ya leídas, traza de 2 km cada 0,5 m: ≤ 1 s (mediana de 5); y RNF-028-07."""
        times, found = perf.measure(lambda: _profile(_DATA.rasters))
        self.assertEqual(found.z.shape[0], SURFACES)
        self.assertAlmostEqual(float(found.stations.s[-1]), TRACE_LENGTH_M, delta=1e-9)
        self.assertEqual(len(found.holes[2]), 1)
        peak = perf.peak_bytes(lambda: _profile(_DATA.rasters))
        perf.report(f"RNF-028-01: perfil de {SURFACES} rejillas de {perf.count(NCOLS * NROWS)} celdas de 1 m ya leídas, "
                    f"traza de 2 km con {perf.count(len(found.stations))} estaciones: {perf.median_line(times)} "
                    f"(presupuesto {perf.number(PROFILE_BUDGET_S, 1)} s); pico de memoria "
                    f"{perf.number(peak / 1024**2, 1)} MB; {perf.MACHINE}")
        self.assertLessEqual(float(np.median(times)), PROFILE_BUDGET_S)
        self.assertLessEqual(peak, MEMORY_BUDGET_BYTES)

    def test_s6_first_read_by_window(self) -> None:
        """S-6 (RNF-028-01 aparte, sin presupuesto): leer las 5 rejillas por la ventana de la traza; se informa de la primera
        lectura y de la mediana de 5. El perfil de lo leído es el de las rejillas enteras, bit a bit (RF-028-01)."""
        start = time.perf_counter()
        first = _read_windows()
        first_s = time.perf_counter() - start
        times, found = perf.measure(_read_windows)
        peak = perf.peak_bytes(_read_windows)
        cells = sum(r.grid.ncols * r.grid.nrows for r in found)
        perf.report(f"RNF-028-01 (S-6): lectura por ventana de {SURFACES} GeoTIFF ({perf.count(cells)} celdas en total): "
                    f"primera {perf.number(first_s)} s (ficheros recién escritos, en la caché del sistema); "
                    f"{perf.median_line(times)}; pico de memoria {perf.number(peak / 1024**2, 1)} MB; {perf.MACHINE}")
        whole, windowed = _profile(_DATA.rasters), _profile(first)
        self.assertTrue(np.array_equal(whole.z, windowed.z, equal_nan=True))
        self.assertLessEqual(peak, MEMORY_BUDGET_BYTES)


def _series_axis() -> np.ndarray:
    """Tres vértices a más de 200 m del borde de la rejilla de la serie y 3.000 m exactos en planta."""
    a = np.array([perf.WEST + 300.0, perf.SOUTH + 400.0])
    b = np.array([perf.WEST + 1500.0, perf.SOUTH + 1100.0])
    direction = np.array([1000.0, 900.0]) / math.hypot(1000.0, 900.0)
    c = b + (SERIES_AXIS_M - float(np.hypot(*(b - a)))) * direction
    return np.vstack([a, b, c])


def _series_profiles(surfaces: list[tuple[str, object]]) -> tuple[object, list[object]]:
    """La serie (RF-028-07) y el perfil de cada transversal y del longitudinal (estaciones y muestreo)."""
    found = profiles.series(_series_axis(), SERIES_START_M, SERIES_STEP_M, SERIES_SIDE_M, SERIES_SIDE_M, longitudinal=True)
    traces = [item.trace for item in found.profiles] + [found.longitudinal]
    return found, [profiles.sample_profile(profiles.stations(trace, SERIES_STATION_M), surfaces) for trace in traces]


class SeriesPerformanceTest(unittest.TestCase):
    surfaces: list[tuple[str, object]]

    @classmethod
    def setUpClass(cls) -> None:
        grid = gis.Grid(perf.WEST, perf.SOUTH + NROWS * SERIES_CELL_M, SERIES_CELL_M, SERIES_CELL_M, NCOLS, NROWS)
        x, y = grid.centers()
        cls.surfaces = [(f"Superficie {k + 1}", gis.Raster(grid, perf.surface(x, y) - 8.0 * k, CRS, VERTICAL))
                        for k in range(SERIES_SURFACES)]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.surfaces = []

    def test_rnf_028_03_series(self) -> None:
        """RNF-028-03: 60 transversales de 400 m sobre un eje de 3 km, y su longitudinal, con 4 superficies ya leídas: ≤ 5 s
        (mediana de 5); y RNF-028-07."""
        times, (found, sampled) = perf.measure(lambda: _series_profiles(self.surfaces))
        self.assertEqual(len(found.profiles), 60)
        self.assertEqual(found.crossings, ())
        self.assertAlmostEqual(found.length_m, SERIES_AXIS_M, delta=1e-9)
        self.assertFalse(any(np.isnan(item.z).any() for item in sampled))
        stations = sum(len(item.stations) for item in sampled)
        peak = perf.peak_bytes(lambda: _series_profiles(self.surfaces))
        perf.report(f"RNF-028-03: serie de {len(found.profiles)} transversales de {perf.number(2 * SERIES_SIDE_M, 0)} m y el "
                    f"longitudinal de un eje de {perf.number(SERIES_AXIS_M / 1000.0, 0)} km ({perf.count(stations)} estaciones) "
                    f"con {SERIES_SURFACES} rejillas de {perf.count(NCOLS * NROWS)} celdas de "
                    f"{perf.number(SERIES_CELL_M, 0)} m ya leídas: {perf.median_line(times)} (presupuesto "
                    f"{perf.number(SERIES_BUDGET_S, 1)} s); pico de memoria {perf.number(peak / 1024**2, 1)} MB; {perf.MACHINE}")
        self.assertLessEqual(float(np.median(times)), SERIES_BUDGET_S)
        self.assertLessEqual(peak, MEMORY_BUDGET_BYTES)


if __name__ == "__main__":
    unittest.main()
