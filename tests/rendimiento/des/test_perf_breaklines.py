# SPDX-License-Identifier: GPL-3.0-or-later
"""Rendimiento de las curvas y las líneas de rotura del diseño (spec 028, T15 y T18; RNF-028-04, RNF-028-05 y RNF-028-07; plan 028 §7.3).

Se ejecuta a mano o con ``tools/check.py --rendimiento``: el Python de Blender (su numpy 2.3.4) en el PC de referencia de la spec 001 §5,
en disco local (``%TEMP%``). Cada cifra es la mediana de 5 repeticiones, en una línea ``RNF-028-nn: …`` con el equipo y el intérprete.

- RNF-028-04: **el trabajo** ``des_design_contours`` entero (``workers/des_design_contours.py`` en el hilo, con el ``WorkerContext`` de la
  004: leer la superficie de ``in/``, las curvas de 1 m con maestras cada 5 m y el desfase del diseño, y escribirlas en ``out/``) sobre
  una superficie de diseño de **1.700 × 1.700 celdas de 1 m** (tamaño inventado) con unos 150 m de desnivel: ≤ 15 s.
- RNF-028-05: **el trabajo** ``des_breaklines`` entero (``workers/des_breaklines.py`` en el hilo: leer la superficie y su rejilla de
  cotas de berma de ``in/``, las cabezas y los pies de cada berma y escribirlos en ``out/``) de una corta de **20 bancos** sobre una
  rejilla de **1.700 × 1.700 celdas de 1 m** (tamaño inventado): ≤ 10 s.
- RNF-028-07: el pico de memoria adicional (``tracemalloc``) de cada trabajo, ≤ 1,5 GB.

Datos inventados, generados aquí y no versionados: una corta elíptica de 15 bancos de 10 m (caras de 5 m en planta y bermas llanas de
18 m a cotas redondas, de 710 a 840 m), fondo a 700 m y, fuera, una ladera suave.
"""

from __future__ import annotations

import dataclasses
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tests.support import gis_perf as perf
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
georef = import_geoblender("core.georef")
geotiff = import_geoblender("gis.geotiff")
gis_jobs = import_geoblender("gis.jobs")
design_jobs = import_geoblender("design.jobs")
protocol = import_geoblender("jobs.protocol")
job_paths = import_geoblender("jobs.paths")
worker_api = import_geoblender("jobs.worker_api")
worker = import_geoblender("workers.des_design_contours")
breaklines_worker = import_geoblender("workers.des_breaklines")
breaklines = import_geoblender("design.breaklines")

CONTOURS_BUDGET_S = 15.0  # RNF-028-04
BREAKLINES_BUDGET_S = 10.0  # RNF-028-05
PIT_FLOOR_M, PIT_BENCHES, PIT_BENCH_M, PIT_FACE_M, PIT_BERM_M, PIT_FLOOR_R_M = 612.7, 20, 9.3, 4.0, 15.0, 110.0
"""La corta de RNF-028-05 (inventada): 20 bancos de 9,3 m (caras de 4 m en planta, bermas de 15 m) desde un fondo a 612,7 m."""
MEMORY_BUDGET_BYTES = int(1.5 * 1024**3)  # RNF-028-07
NCOLS, NROWS = 1700, 1700  # celdas de 1 m: tamaño inventado
RELIEF_RANGE_M = (140.0, 160.0)  # «unos 150 m de desnivel»
FLOOR_M, BENCHES, BENCH_M, FACE_M, BERM_M = 700.0, 15, 10.0, 5.0, 18.0
FLOOR_R_M = 120.0
RULES = {"base_m": 0.0, "interval_m": 1.0, "index_every_m": 5.0, "index_offset_m": -0.25, "simplify_m": 0.2, "min_length_m": 2.5}
CATALOG = georef.load_catalog()
CRS, VERTICAL = CATALOG.horizontal(25830), CATALOG.vertical(5782)
GRID = gis.Grid(perf.WEST, perf.SOUTH + NROWS, 1.0, 1.0, NCOLS, NROWS)


def design_surface() -> np.ndarray:
    """La corta escalonada sintética (véase el módulo) en :data:`GRID`, de norte a sur."""
    x, y = GRID.centers()
    r = np.hypot(x - (perf.WEST + NCOLS / 2), (y - (perf.SOUTH + NROWS / 2)) / 0.8)
    z = np.full(x.shape, FLOOR_M)
    start = FLOOR_R_M
    for bench in range(BENCHES):
        bottom = FLOOR_M + bench * BENCH_M
        face = (r >= start) & (r < start + FACE_M)
        z[face] = bottom + BENCH_M * (r[face] - start) / FACE_M
        start += FACE_M
        z[(r >= start) & (r < start + BERM_M)] = bottom + BENCH_M
        start += BERM_M
    outside = r >= start - BERM_M
    z[outside] = FLOOR_M + BENCHES * BENCH_M + 0.004 * (r[outside] - (start - BERM_M))
    return z


def benched_pit() -> tuple[np.ndarray, np.ndarray]:
    """La corta elíptica de 20 bancos de RNF-028-05 en :data:`GRID` y su rejilla de cotas de berma (el fondo y las bermas, a su cota;
    ``NaN`` en las caras y fuera)."""
    x, y = GRID.centers()
    r = np.hypot(x - (perf.WEST + NCOLS / 2), (y - (perf.SOUTH + NROWS / 2)) / 0.8)
    z = np.full(x.shape, PIT_FLOOR_M)
    berm = r < PIT_FLOOR_R_M
    start = PIT_FLOOR_R_M
    for bench in range(PIT_BENCHES):
        bottom = PIT_FLOOR_M + bench * PIT_BENCH_M
        face = (r >= start) & (r < start + PIT_FACE_M)
        z[face] = bottom + PIT_BENCH_M * (r[face] - start) / PIT_FACE_M
        start += PIT_FACE_M
        flat = (r >= start) & (r < start + PIT_BERM_M)
        z[flat] = bottom + PIT_BENCH_M
        berm |= flat
        start += PIT_BERM_M
    outside = r >= start
    z[outside] = PIT_FLOOR_M + PIT_BENCHES * PIT_BENCH_M + 0.03 * (r[outside] - start)
    return z, np.where(berm, z, np.nan)


class _Data:
    folder: Path
    surface: Path
    cells: int
    relief: float
    pit: Path
    berms: Path


_DATA = _Data()
_TEMP: tempfile.TemporaryDirectory | None = None


def setUpModule() -> None:
    global _TEMP
    _TEMP = tempfile.TemporaryDirectory(prefix="gb-dcn-perf-")
    _DATA.folder = Path(_TEMP.name)
    values = design_surface()
    _DATA.cells, _DATA.relief = values.size, float(np.nanmax(values) - np.nanmin(values))
    _DATA.surface = _DATA.folder / "des_srf_corta.tif"
    geotiff.GeoTiffIO().write(gis.Raster(GRID, values, CRS, VERTICAL), _DATA.surface, profile=gis.WriteProfile.PROJECT)
    pit, berms = benched_pit()
    _DATA.pit, _DATA.berms = _DATA.folder / "des_srf_corta20.tif", _DATA.folder / "des_brm_corta20.tif"
    geotiff.GeoTiffIO().write(gis.Raster(GRID, pit, CRS, VERTICAL), _DATA.pit, profile=gis.WriteProfile.PROJECT)
    geotiff.GeoTiffIO().write(gis.Raster(GRID, berms, CRS, VERTICAL), _DATA.berms, profile=gis.WriteProfile.PROJECT)


def tearDownModule() -> None:
    global _TEMP
    if _TEMP is not None:
        _TEMP.cleanup()
        _TEMP = None


def _context() -> object:
    """Un ``WorkerContext`` de ``des_design_contours`` con su carpeta, la superficie ya copiada a ``in/`` (lo que hace ``bl`` antes de
    lanzarlo, fuera de la medida)."""
    params = {"name": "Corta", "crs": gis_jobs.crs_json(CRS), "vertical": gis_jobs.vertical_json(VERTICAL), **RULES,
              "count": _DATA.cells}
    request = protocol.new_request(design_jobs.DESIGN_CONTOURS, label="Rendimiento", owner="des", params=params,
                                   operation_uid="op-rendimiento", environment="blender", timeout_s=600.0,
                                   grace_s=design_jobs.CANCEL_GRACE_S)
    folder = job_paths.job_dir(_DATA.folder / "jobs", request.job_uid).create()
    copied = {design_jobs.INPUT_SURFACE: folder.copy_input(_DATA.surface, design_jobs.INPUT_SURFACE)}
    request = dataclasses.replace(request, inputs=copied)
    protocol.write_request(folder, request)
    return worker_api.WorkerContext(request, folder, worker_api.QueueSink())


def _breaklines_context() -> object:
    """Un ``WorkerContext`` de ``des_breaklines`` con la superficie de la corta y su rejilla de bermas ya copiadas a ``in/`` (lo que hace
    ``bl`` antes de lanzarlo, fuera de la medida)."""
    params, arrays = design_jobs.breakline_job_payload(breaklines.BreaklineSources(("berms",), berms="des_brm_corta20"))
    params.update({"name": "des_srf_corta20", "crs": gis_jobs.crs_json(CRS), "vertical": gis_jobs.vertical_json(VERTICAL),
                   "count": NCOLS * NROWS})
    request = protocol.new_request(design_jobs.DESIGN_BREAKLINES, label="Rendimiento", owner="des", params=params,
                                   operation_uid="op-rendimiento", environment="blender", timeout_s=600.0,
                                   grace_s=design_jobs.CANCEL_GRACE_S)
    folder = job_paths.job_dir(_DATA.folder / "jobs", request.job_uid).create()
    copied = {design_jobs.INPUT_SURFACE: folder.copy_input(_DATA.pit, design_jobs.INPUT_SURFACE),
              design_jobs.INPUT_BERMS: folder.copy_input(_DATA.berms, design_jobs.INPUT_BERMS)}
    copied.update((name, folder.write_array(name, array)) for name, array in arrays.items())
    request = dataclasses.replace(request, inputs=copied)
    protocol.write_request(folder, request)
    return worker_api.WorkerContext(request, folder, worker_api.QueueSink())


class BreaklinesPerformanceTest(unittest.TestCase):
    def test_rnf_028_05_and_07_the_job(self) -> None:
        """RNF-028-05: el trabajo de las roturas de cabeza y pie de una corta de 20 bancos sobre 1.700 × 1.700 celdas, ≤ 10 s (mediana de
        5); RNF-028-07: su pico de memoria adicional, ≤ 1,5 GB."""
        contexts = [_breaklines_context() for _ in range(perf.REPETITIONS + 1)]
        times, summary = perf.measure(lambda: breaklines_worker.main(contexts.pop()))
        self.assertGreaterEqual(summary["lines"], 2 * PIT_BENCHES)
        last = contexts.pop()
        peak = perf.peak_bytes(lambda: breaklines_worker.main(last))
        perf.report(f"RNF-028-05: trabajo des_breaklines, roturas de una corta de {PIT_BENCHES} bancos sobre {perf.count(NCOLS * NROWS)} "
                    f"celdas de 1 m ({perf.count(summary['lines'])} líneas, {perf.count(summary['vertices'])} vértices): "
                    f"{perf.median_line(times)} (presupuesto {perf.number(BREAKLINES_BUDGET_S, 1)} s); {perf.MACHINE}")
        perf.report(f"RNF-028-07: pico de memoria adicional del trabajo de las líneas de rotura: {perf.number(peak / 1024**2, 1)} MB "
                    f"(presupuesto {perf.number(MEMORY_BUDGET_BYTES / 1024**2, 1)} MB); {perf.MACHINE}")
        self.assertLessEqual(float(np.median(times)), BREAKLINES_BUDGET_S)
        self.assertLessEqual(peak, MEMORY_BUDGET_BYTES)


class DesignContoursPerformanceTest(unittest.TestCase):
    def test_rnf_028_04_and_07_the_job(self) -> None:
        """RNF-028-04: el trabajo de las curvas de 1 m de una superficie de diseño de 1.700 × 1.700 celdas con unos 150 m de desnivel,
        ≤ 15 s (mediana de 5); RNF-028-07: su pico de memoria adicional, ≤ 1,5 GB."""
        self.assertTrue(RELIEF_RANGE_M[0] <= _DATA.relief <= RELIEF_RANGE_M[1], _DATA.relief)
        contexts = [_context() for _ in range(perf.REPETITIONS + 1)]
        times, summary = perf.measure(lambda: worker.main(contexts.pop()))
        self.assertGreater(summary["contours"], 150)
        self.assertGreaterEqual(summary["index"], 30)
        last = contexts.pop()
        peak = perf.peak_bytes(lambda: worker.main(last))
        perf.report(f"RNF-028-04: trabajo des_design_contours, curvas de 1 m de {perf.count(_DATA.cells)} celdas de 1 m con "
                    f"{perf.number(_DATA.relief, 1)} m de desnivel ({perf.count(summary['contours'])} curvas, "
                    f"{perf.count(summary['vertices'])} vértices): {perf.median_line(times)} (presupuesto "
                    f"{perf.number(CONTOURS_BUDGET_S, 1)} s); {perf.MACHINE}")
        perf.report(f"RNF-028-07: pico de memoria adicional del trabajo de las curvas de diseño: {perf.number(peak / 1024**2, 1)} MB "
                    f"(presupuesto {perf.number(MEMORY_BUDGET_BYTES / 1024**2, 1)} MB); {perf.MACHINE}")
        self.assertLessEqual(float(np.median(times)), CONTOURS_BUDGET_S)
        self.assertLessEqual(peak, MEMORY_BUDGET_BYTES)


if __name__ == "__main__":
    unittest.main()
