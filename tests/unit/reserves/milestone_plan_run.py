# SPDX-License-Identifier: GPL-3.0-or-later
"""Las cifras de calcular un plan de avances por pasos con 400.000 celdas (spec 022, T30; RF-022-12 a 24 y RF-022-29; RNF-022-02, RNF-022-03, RNF-022-05 y RNF-022-06; plan 022 §7.3).

Paso «hito» (P-15): monta una rejilla de 400.000 celdas de 1 m (40 ha) con dos frentes, ocho unidades, un relleno, una escombrera y la restauración, y pasa de 1 s; el «verde» (``tools/check.py``) no
lo descubre y lo ejecuta el paso «hito» de ``--completo``. Mide **calcular un plan de 4 periodos × 2 frentes de punta a punta** con ``advance_run.advance_calculate_steps`` (calibrar, escribir y cubicar cada
excavación, la capacidad, componer, escribir y comprobar cada MDT, las áreas, los momentos y las toneladas): el tiempo total, **el mayor paso** (RNF-022-05: ≤ 0,2 s por llamada del hilo de Blender) y el
mayor hueco entre dos avisos de progreso (RF-022-29: ≤ 1 s), con **el disco** que ocupa cada avance (RNF-022-03: ≤ 25 MiB) y sin dejar nada si se cierra a mitad. Se anotan en el informe de salida.
"""

from __future__ import annotations

import dataclasses
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import quarry_fixtures as qfx
from tests.support.package import import_geoblender

advance_run = import_geoblender("reserves.advance_run")
advance_store = import_geoblender("reserves.advance_store")
figures = import_geoblender("reserves.advance_figures")
model = import_geoblender("reserves.plan_model")
surfaces = import_geoblender("reserves.surfaces")
volumes = import_geoblender("reserves.volumes")
gis_grid = import_geoblender("gis.grid")
gis_raster = import_geoblender("gis.raster")

REPORT: list[str] = []
BIG_ROWS, BIG_COLS = 500, 800
"""La rejilla de 400.000 celdas de 1 m (40 ha)."""
STEP_LIMIT_S = 0.2
"""RNF-022-05: cada llamada del hilo de Blender."""
GAP_LIMIT_S = 1.0
"""RF-022-29: el progreso, al menos cada segundo."""
TOTAL_LIMIT_S = 60.0
"""RNF-022-02: un plan de 4 periodos × 2 frentes en disco local (con 3,2 M celdas)."""
DISK_LIMIT_BYTES = 25 * 1024 * 1024
"""RNF-022-03: lo que ocupa cada avance."""


def tearDownModule() -> None:
    """El informe corto (a la salida de errores)."""
    print("\nINFORME T30:\n  " + "\n  ".join(REPORT), file=sys.stderr)


def synthetic(folder: Path, rows: int = BIG_ROWS, cols: int = BIG_COLS) -> Any:
    """Un ``PreparedAdvances`` sin proyecto de dos frentes sobre ``rows`` × ``cols`` celdas de 1 m (por defecto 400.000: el caso de ``advance_case``; la producción crece con el área), con un relleno en el
    periodo 1, una escombrera en el 2 y la restauración."""
    grid = gis_grid.Grid(case_data.ORIGIN_X, case_data.ORIGIN_Y + rows, 1.0, 1.0, cols, rows)
    half = rows / 2.0
    case = case_data.make_multi_case([case_data.FrontSpec("f1", (case_data.rect_phase("S", 2.0, cols - 2.0, 2.0, half - 2.0),), 50.0),
                                      case_data.FrontSpec("f2", (case_data.rect_phase("N", 2.0, cols - 2.0, half + 2.0, rows - 2.0),), 50.0)], grid=grid,
                                     production=8e6 * rows * cols / 400000.0, tolerance_pct=0.5)
    fill = np.full(grid.shape, np.nan)
    fill[100:160, 100:200] = 1105.0
    dump = np.full(grid.shape, np.nan)
    dump[300:360, 600:700] = 1110.0
    fills = (model.Fill("relleno", "Relleno", "fill", "a1", "relleno"), model.Fill("escombrera", "Escombrera", "dump", "a2", "escombrera"))
    plan = dataclasses.replace(case.plan, fills=fills, restore_lag_m=50.0, restore_angle_deg=45.0)
    job = model.AdvanceJob(plan, grid, case.job.start, case.job.phases, case.job.fronts, (model.FillInput("relleno", fill), model.FillInput("escombrera", dump)), np.full(grid.shape, 1050.0),
                           (), case.job.column, case.job.bases, case.job.thicknesses, case.job.params, case.job.min_thickness_m, case.job.presence_m, case.job.face_tolerance_deg, None)
    final, temporary = figures.temporary_paths(folder, stem="start")(volumes.START, "")
    steps = figures.write_surface_steps(gis_raster.Raster(grid, np.asarray(job.start), qfx.CRS, qfx.VERTICAL), final, temporary)
    for _ in steps:
        pass
    source = surfaces.grid_source(temporary, name="Partida", crs=qfx.CRS, vertical=qfx.VERTICAL)
    request = advance_store.AdvanceRequest(plan=plan.code, partition="x", start="start")
    return advance_store.PreparedAdvances(request, None, job, {volumes.START: source}, {}, "res_phs_x", (), {}, {}, {}, (), 25830, 1.0)  # type: ignore[arg-type]


class RunTest(unittest.TestCase):
    """RNF-022-02, RNF-022-03, RNF-022-05 y RF-022-29: lo que cuesta calcular el plan entero con 400.000 celdas."""

    def test_four_periods_by_two_fronts_run_in_short_steps_and_leave_nothing_when_closed(self) -> None:
        """RNF-022-02, RNF-022-03, RNF-022-05, RNF-022-06, RF-022-12 a 24, RF-022-29: calcular de punta a punta un plan de 4 periodos × 2 frentes con 400.000 celdas cuesta ≤ 60 s, cada paso ≤ 0,2 s
        y el hueco entre dos avisos de progreso ≤ 1 s; cada avance (su excavación y su MDT) ocupa ≤ 25 MiB en disco; cerrar a mitad no deja ningún temporal. Anotado: tiempo total, mayor paso y por fase."""
        with tempfile.TemporaryDirectory(prefix="gbm-") as base:
            prepared = synthetic(Path(base))
            folder = Path(base) / "run"
            started = last = time.perf_counter()
            longest = 0.0
            by_phase: dict[str, float] = {}
            count = 0
            steps = advance_run.advance_calculate_steps(prepared, directory=folder)
            result = None
            for item in steps:
                now = time.perf_counter()
                longest = max(longest, now - last)
                by_phase[item.phase] = by_phase.get(item.phase, 0.0) + (now - last)
                last = time.perf_counter()
                count += 1
                result = item.result
            seconds = time.perf_counter() - started
            self.assertIsInstance(result, advance_run.AdvanceCalculation)
            self.assertTrue(result.creatable)
            self.assertLess(seconds, TOTAL_LIMIT_S)
            self.assertLess(longest, STEP_LIMIT_S)
            self.assertLess(longest, GAP_LIMIT_S)
            sizes = [item.path.stat().st_size for item in result.outcome.grids]
            self.assertEqual(len(sizes), 8)
            for period in ("a1", "a2", "a3", "a4"):
                per_advance = sum(item.path.stat().st_size for item in result.outcome.grids if item.period == period)
                self.assertLess(per_advance, DISK_LIMIT_BYTES)
            REPORT.append(f"calcular 4 periodos × 2 frentes (400.000 celdas): {seconds:.1f} s, {count} pasos, el mayor {longest * 1000:.0f} ms; por fase " +
                          ", ".join(f"{name.removeprefix('advance_')} {value:.1f} s" for name, value in by_phase.items()))
            REPORT.append(f"disco por avance: {max(sum(item.path.stat().st_size for item in result.outcome.grids if item.period == p) for p in ('a1', 'a2', 'a3', 'a4')) / 1048576:.1f} MiB (≤ 25)")
            result.discard()
            self.assertEqual([path for path in folder.rglob("*") if path.is_file()], [])
            closed = Path(base) / "closed"
            partial = advance_run.advance_calculate_steps(prepared, directory=closed)
            for item in partial:
                if item.phase == "advance_checks":
                    break
            partial.close()
            self.assertEqual([path for path in closed.rglob("*") if path.is_file()], [])


if __name__ == "__main__":
    unittest.main()
