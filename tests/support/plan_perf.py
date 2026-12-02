# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de rendimiento de las fases y los avances (spec 022, T45; plan 022 §7.3; ``tests/rendimiento/res/test_plan_perf.py``).

Solo sintéticos: se generan al pedirlos, no se versionan y los borra quien los escribe. Son los guiones de medida de ``plan.md`` §7.3 (que vivían en el *scratchpad* de la sesión del plan)
y los de las tareas T08 a T30, convertidos en funciones, a la escala de la spec (§5): un recinto de **40 ha** con celdas de 1 m **en la rejilla de 1.960 × 1.610 celdas (3,2 M, la de
``res_perf``)**:

- :func:`phases_case` y :func:`run_phases`: **20 fases** de 40 ha (800 × 500 m, celdas de 1 m: 400.000) con sus reglas, el vectorizado, la simplificación a 2 m y los vértices
  numerados (RNF-022-01).
- :func:`wavy_partition`: una partición **a mano de 20 fases con ≈ 32.000 vértices** (los 20 dominios de ``res_perf.domain_rings``: bordes ondulados compartidos) que pasa por el grafo de
  arcos, la simplificación y la numeración: el tamaño de la spec (≤ 50.000 vértices) donde el recinto de 40 ha, con celdas de 1 m, da unos 1.000.
- :func:`synthetic_prepared`: un ``PreparedAdvances`` **sin proyecto** de dos frentes sobre ``rows × cols`` celdas de 1 m (por defecto las 3,2 M de ``res_perf``) con ocho unidades, un relleno,
  una escombrera y la restauración, con 4 periodos (o los que se pidan): el caso de RNF-022-02, 03, 05 y 06 (es el de ``milestone_plan_run`` de la T30 generalizado a esa rejilla).
- :func:`drive`: lleva los pasos de un cálculo como el temporizador del modal y anota cada llamada (el tiempo de pared y el de CPU del proceso), el progreso y el tiempo de cada fase.
- :func:`disk_bytes`, :func:`terrain_values` y :func:`noise_values`: lo que ocupa en disco una superficie real y una de ruido a toda la precisión de un float64 (el peor caso de RNF-022-03).

Python de Blender (su numpy 2.3.4) y la biblioteca estándar; ningún dato de cliente.
"""

from __future__ import annotations

import dataclasses
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import plan_data as pdata
from tests.support import quarry_fixtures as qfx
from tests.support import res_perf
from tests.support.package import import_geoblender
from tests.unit.reserves import test_phases_vector as vt

advance_store = import_geoblender("reserves.advance_store")
figures = import_geoblender("reserves.advance_figures")
model = import_geoblender("reserves.plan_model")
phases_model = import_geoblender("reserves.phases_model")
polygons = import_geoblender("reserves.polygons")
topology = import_geoblender("reserves.phases_topology")
vector = import_geoblender("reserves.phases_vector")
surfaces = import_geoblender("reserves.surfaces")
volumes = import_geoblender("reserves.volumes")
gis_grid = import_geoblender("gis.grid")
gis_raster = import_geoblender("gis.raster")

ROWS, COLS = res_perf.ROWS, res_perf.COLS
"""La rejilla de rendimiento: 1.610 filas × 1.960 columnas de 1 m (3,2 M celdas)."""
CELLS = ROWS * COLS
PHASES = 20
SIMPLIFY_M = 2.0
FILL_BOX = (slice(100, 160), slice(100, 200))
"""El relleno (en el periodo 2)."""
DUMP_BOX = (slice(300, 360), slice(600, 700))
"""La escombrera (en el periodo 3)."""
MIB = 1024**2


# --- RNF-022-01: las fases -----------------------------------------------------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True, slots=True)
class PhasesCase:
    """Las 20 fases de 40 ha: sus marcas (absolutas), el recinto y la caja."""

    box: tuple[float, float, float, float]
    parts: Any
    marks: list[Any]


def phases_case() -> PhasesCase:
    """Las 20 marcas de ``plan_data.marks_twenty`` en el recinto de 800 × 500 m."""
    box = (0.0, 0.0, *pdata.ENCLOSURE_40HA_SIZE_M)
    return PhasesCase(box, vt.box_enclosure(box), vt.from_data(pdata.marks_twenty()))


@dataclasses.dataclass(frozen=True, slots=True)
class PhasesRun:
    """Una pasada de las 20 fases: lo que costó cada parte (s), los vértices numerados y la partición simplificada."""

    seconds: dict[str, float]
    vertices: int
    partition: Any
    simplified: Any

    @property
    def total_s(self) -> float:
        return sum(self.seconds.values())


def run_phases(case: PhasesCase) -> PhasesRun:
    """Las reglas de la malla, el vectorizado, la simplificación a 2 m con topología y los vértices numerados de ``case``."""
    job = vt.job_of(case.marks, box=case.box, dilation=20.0, extension=5.0, width=12.0, area=600.0)
    times: dict[str, float] = {}
    started = time.perf_counter()
    assignment = vt.assign(job)
    times["reglas"] = time.perf_counter() - started
    started = time.perf_counter()
    partition, _ = vt.run(assignment, case.parts)
    times["vectorizado"] = time.perf_counter() - started
    started = time.perf_counter()
    simplified = topology.simplify(topology.build_topology(partition, case.parts), SIMPLIFY_M)
    times["simplificación"] = time.perf_counter() - started
    started = time.perf_counter()
    numbered = vector.number_vertices(simplified)
    times["vértices"] = time.perf_counter() - started
    return PhasesRun(times, sum(len(phase.vertices) for phase in numbered.phases), partition, simplified)


def wavy_partition() -> tuple[Any, Any]:
    """Una partición de 20 fases con bordes ondulados compartidos (≈ 32.000 vértices) y su recinto: las dos fases vecinas comparten el mismo trazado, al revés (``res_perf.domain_rings``)."""
    rings = res_perf.domain_rings()
    phases = []
    for number, ring in enumerate(rings, start=1):
        closed = np.ascontiguousarray(ring[:-1], dtype=np.float64)
        area, perimeter = vector.phase_metrics(((closed,),))
        phases.append(phases_model.Phase(phases_model.PhaseSpec(f"F{number:02d}", number), ((closed,),), area, perimeter))
    every = np.concatenate(list(rings))
    low, high = every.min(axis=0), every.max(axis=0)
    enclosure = (polygons.Polygon(1, "recinto", (pdata.rect_ring(float(low[0]), float(low[1]), float(high[0]), float(high[1])),)),)
    return phases_model.Partition(tuple(phases), 1.0), enclosure


# --- RNF-022-02, 03, 05 y 06: el plan de avances ---------------------------------------------------------------------------------------------


def synthetic_prepared(folder: Path, rows: int = ROWS, cols: int = COLS, *, periods: int = 4) -> Any:
    """Un ``PreparedAdvances`` sin proyecto de dos frentes (50/50) sobre ``rows`` × ``cols`` celdas de 1 m, con ocho unidades, un relleno (periodo 2), una escombrera (periodo 3) y la
    restauración, de ``periods`` periodos de un año (la producción anual crece con el área y se reparte entre los periodos: el plan entero saca lo mismo con 4 que con 8). La partida se escribe
    en ``folder``, como la lee el cálculo."""
    grid = gis_grid.Grid(case_data.ORIGIN_X, case_data.ORIGIN_Y + rows, 1.0, 1.0, cols, rows)
    half = rows / 2.0
    case = case_data.make_multi_case([case_data.FrontSpec("f1", (case_data.rect_phase("S", 2.0, cols - 2.0, 2.0, half - 2.0),), 50.0),
                                      case_data.FrontSpec("f2", (case_data.rect_phase("N", 2.0, cols - 2.0, half + 2.0, rows - 2.0),), 50.0)], grid=grid,
                                     years=(1.0,) * periods, production=8e6 * rows * cols / 400000.0 * 4.0 / periods, tolerance_pct=0.5)
    fill = np.full(grid.shape, np.nan)
    fill[FILL_BOX] = 1105.0
    dump = np.full(grid.shape, np.nan)
    dump[DUMP_BOX] = 1110.0
    fills = (model.Fill("relleno", "Relleno", "fill", "a2", "relleno"), model.Fill("escombrera", "Escombrera", "dump", "a3", "escombrera"))
    plan = dataclasses.replace(case.plan, fills=fills, restore_lag_m=50.0, restore_angle_deg=45.0)
    job = model.AdvanceJob(plan, grid, case.job.start, case.job.phases, case.job.fronts, (model.FillInput("relleno", fill), model.FillInput("escombrera", dump)), np.full(grid.shape, 1050.0),
                           (), case.job.column, case.job.bases, case.job.thicknesses, case.job.params, case.job.min_thickness_m, case.job.presence_m, case.job.face_tolerance_deg, None)
    final, temporary = figures.temporary_paths(folder, stem="start")(volumes.START, "")
    for _ in figures.write_surface_steps(gis_raster.Raster(grid, np.asarray(job.start), qfx.CRS, qfx.VERTICAL), final, temporary):
        pass
    source = surfaces.grid_source(temporary, name="Partida", crs=qfx.CRS, vertical=qfx.VERTICAL)
    request = advance_store.AdvanceRequest(plan=plan.code, partition="x", start="start")
    return advance_store.PreparedAdvances(request, None, job, {volumes.START: source}, {}, "res_phs_x", (), {}, {}, {}, (), 25830, 1.0)  # type: ignore[arg-type]


@dataclasses.dataclass(slots=True)
class Driven:
    """Unos pasos llevados hasta el final (o hasta cerrarlos): el último resultado y, por llamada, lo que tardó en pared (``calls``) y en CPU del proceso (``cpu``), con la fase de cada una."""

    result: Any = None
    wall_s: float = 0.0
    calls: list[float] = dataclasses.field(default_factory=list)
    cpu: list[float] = dataclasses.field(default_factory=list)
    phases: list[str] = dataclasses.field(default_factory=list)
    messages: list[str] = dataclasses.field(default_factory=list)

    @property
    def longest_s(self) -> float:
        return max(self.calls, default=0.0)

    @property
    def longest_cpu_s(self) -> float:
        return max(self.cpu, default=0.0)

    def by_phase(self) -> dict[str, float]:
        """El tiempo de pared de cada fase (``advance_calibrate``…), en el orden en que aparecen."""
        found: dict[str, float] = {}
        for phase, seconds in zip(self.phases, self.calls, strict=True):
            found[phase] = found.get(phase, 0.0) + seconds
        return found

    def longest_in(self) -> tuple[float, str, str]:
        """La llamada más larga, su fase y su mensaje."""
        if not self.calls:
            return 0.0, "", ""
        index = max(range(len(self.calls)), key=self.calls.__getitem__)
        return self.calls[index], self.phases[index], self.messages[index]


def drive(steps: Iterator[Any], *, stop_after: int | None = None) -> Driven:
    """Lleva ``steps`` como el temporizador del modal: cada ``next`` medido en pared y en CPU del proceso. Con ``stop_after``, se cierra tras esas llamadas (Esc): ``wall_s`` incluye cerrarlo."""
    done = Driven()
    began = time.perf_counter()
    iterator = iter(steps)
    try:
        while True:
            wall, cpu = time.perf_counter(), time.process_time()
            try:
                step = next(iterator)
            except StopIteration:
                break
            done.calls.append(time.perf_counter() - wall)
            done.cpu.append(time.process_time() - cpu)
            done.phases.append(str(getattr(step, "phase", "")))
            done.messages.append(str(getattr(step, "message", "")))
            if getattr(step, "result", None) is not None:
                done.result = step.result
            if stop_after is not None and len(done.calls) >= stop_after:
                break
    finally:
        closer = getattr(iterator, "close", None)
        if closer is not None:
            closer()
    done.wall_s = time.perf_counter() - began
    return done


def disk_bytes(values: np.ndarray, folder: Path) -> int:
    """Lo que ocupa en disco ``values`` (celdas de 1 m, fila 0 al norte) escrito como los MDT y las excavaciones del cálculo (``write_surface_steps``: GeoTIFF comprimido)."""
    rows, cols = values.shape
    grid = gis_grid.Grid(case_data.ORIGIN_X, case_data.ORIGIN_Y + rows, 1.0, 1.0, cols, rows)
    final, temporary = figures.temporary_paths(folder, stem="disk")("mdt", "")
    for _ in figures.write_surface_steps(gis_raster.Raster(grid, values, qfx.CRS, qfx.VERTICAL), final, temporary):
        pass
    return int(Path(temporary).stat().st_size)


def terrain_values(rows: int = ROWS, cols: int = COLS) -> np.ndarray:
    """Un terreno como el de ``res_perf`` (colinas, un ondulado de metros y ruido de 5 cm, con un hueco sin dato) en las ``rows`` × ``cols`` celdas del noroeste de la rejilla de la spec:
    lo que ocupa una superficie **real** (un MDT de verdad no es llano ni comprime tanto como los datos del caso)."""
    grid = gis_grid.Grid(res_perf.WEST, res_perf.NORTH, 1.0, 1.0, res_perf.COLS, res_perf.ROWS)
    x, y = grid.centers()
    found = res_perf.surfaces(x, y, [res_perf.START])[res_perf.START]
    return np.ascontiguousarray(found[:rows, :cols])


def noise_values(rows: int = ROWS, cols: int = COLS, *, seed: int = 5) -> np.ndarray:
    """Ruido a toda la precisión de un float64 sobre 1.100 m (lo que menos comprime: el peor caso)."""
    return 1100.0 + np.random.default_rng(seed).random((rows, cols)) * 20.0
