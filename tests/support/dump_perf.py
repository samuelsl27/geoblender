# SPDX-License-Identifier: GPL-3.0-or-later
"""El guion de medida del *priority-flood* de los destinos del estéril (spec 031, T10; plan 031 §7.3 y §9, S-6; HT-6; RNF-031-04 y RNF-031-05).

El guion del plan (``…/scratchpad/plan031/pf.py``) estaba en el *scratchpad* de la sesión del plan, sin versionar: aquí se **recrea** desde su descripción (terreno ondulado con ruido y desagüe en el
borde, a 250.000 y 1.000.000 celdas) y mide la **pasada real** (:func:`design.hydrology.priority_flood_steps`, por pasos), no una réplica. Lo usa la T33 en ``tests/rendimiento/``.

- :func:`wavy_terrain`: el terreno de la medida (una ladera que baja al sureste, colinas, un ondulado menor y ruido de 30 cm, con las celdas del borde bajas: desagua por él); con la semilla de siempre da,
  a 250.000 y a 1.000.000 de celdas, ≈ 22 % de las celdas en depresión (el plan: 50.541 y 251.835, el 20 y el 25 %).
- :func:`measure_flood`: una pasada del nivel de llenado a ``rows × cols`` celdas, llevada como el temporizador del modal (:func:`drive`): lo que tardó, los µs por celda, el paso más largo y
  cuántos hubo.
- :func:`scale_check`: la comprobación completa (**dos pasadas y el etiquetado**) de un destino de 50 ha en la rejilla de 3,2 M celdas, con el apoyo ondulado y un montículo de 800 × 625 m como destino.
- :func:`main`: imprime las dos cosas (``python -B -s -X utf8 -m tests.support.dump_perf`` desde la raíz del código, con ``PYTHONPATH=.deps/site`` y el Python de Blender).

Solo sintéticos y reproducibles (``numpy.random.default_rng`` con semilla): ningún dato de cliente. Python de Blender (su numpy 2.3.4).
"""

from __future__ import annotations

import dataclasses
import math
import sys
import time
from collections.abc import Generator
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender

hydro = import_geoblender("design.hydrology")
grid_mod = import_geoblender("gis.grid")
design_model = import_geoblender("design.model")
dump_domain = import_geoblender("design.dump_domain")
dump_model = import_geoblender("design.dump_model")
stage_mod = import_geoblender("design.dump_stage_store")
store_mod = import_geoblender("design.dump_store")

SEED = 20261129
MIN_DEPTH_M = 0.02
"""``res.verify.min_thickness_m`` (0,02 m, ADOPTADO, 012): la profundidad mínima de una depresión (P-9)."""
BASE_M = 1000.0
TILT = 0.2
"""La pendiente de la ladera (m/m)."""


def wavy_terrain(rows: int, cols: int, seed: int = SEED, *, tilt: float = TILT) -> np.ndarray:
    """Un terreno de ``rows × cols`` celdas de 1 m (fila 0 al norte): una ladera de ``tilt`` (0,2 por defecto) m/m al sureste, colinas de ±6 m y ≈ 120 m de periodo, un ondulado de ±1,5 m y ≈ 26 m y ruido de 30 cm; las celdas
    del borde bajan 5 m, de modo que el agua sale por el borde (sin ninguna celda sin dato). Un array nuevo de float64."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:rows, 0:cols].astype(np.float64)
    z = BASE_M - tilt * (x + 0.7 * y) + 6.0 * np.sin(x / 19.0) * np.cos(y / 23.0) + 1.5 * np.sin((x + y) / 4.1) + rng.normal(0.0, 0.3, (rows, cols))
    z[:4, :] -= 5.0
    z[-4:, :] -= 5.0
    z[:, :4] -= 5.0
    z[:, -4:] -= 5.0
    return z


@dataclasses.dataclass(slots=True)
class Driven:
    """Lo que dio llevar unos pasos como el temporizador del modal: lo que tardó cada llamada (``calls``, s), el tiempo de pared de todo (``wall_s``), el de cada fase (``phases``) y el resultado."""

    calls: list[float] = dataclasses.field(default_factory=list)
    cpu_calls: list[float] = dataclasses.field(default_factory=list)
    phases: dict[str, float] = dataclasses.field(default_factory=dict)
    wall_s: float = 0.0
    result: Any = None

    @property
    def longest_s(self) -> float:
        """La llamada más larga, en pared."""
        return max(self.calls, default=0.0)

    @property
    def longest_cpu_s(self) -> float:
        """La llamada más larga, en CPU del proceso (``time.process_time``: no cuenta lo que gastan otros programas; su resolución en Windows es de unos 16 ms)."""
        return max(self.cpu_calls, default=0.0)


def drive(steps: Any) -> Driven:
    """Lleva ``steps`` (un iterador de ``Progress``) hasta el final, midiendo cada ``next`` como lo haría el temporizador del modal."""
    done = Driven()
    began = time.perf_counter()
    iterator = iter(steps)
    while True:
        tick, cpu = time.perf_counter(), time.process_time()
        try:
            step = next(iterator)
        except StopIteration:
            break
        spent = time.perf_counter() - tick
        done.calls.append(spent)
        done.cpu_calls.append(time.process_time() - cpu)
        done.phases[step.phase] = done.phases.get(step.phase, 0.0) + spent
        if step.result is not None:
            done.result = step.result
    done.wall_s = time.perf_counter() - began
    return done


@dataclasses.dataclass(frozen=True, slots=True)
class FloodMeasure:
    """Una pasada del nivel de llenado: ``cells``, ``seconds`` (tiempo de pared de todos los pasos), ``us_per_cell``, las celdas en depresión (``depressed``: ``PF − S > e``), los ``steps`` y el más largo
    (``longest_step_s``, de ``next``)."""

    cells: int
    seconds: float
    us_per_cell: float
    depressed: int
    steps: int
    longest_step_s: float


def measure_flood(rows: int, cols: int, *, seed: int = SEED) -> FloodMeasure:
    """El nivel de llenado de un terreno ondulado de ``rows × cols`` celdas, por pasos (la pasada real)."""
    z = wavy_terrain(rows, cols, seed)
    driven = drive(hydro.priority_flood_steps(z))
    level = driven.result
    assert isinstance(level, np.ndarray)
    depressed = int(np.count_nonzero(level - z > MIN_DEPTH_M))
    return FloodMeasure(rows * cols, driven.wall_s, driven.wall_s / (rows * cols) * 1e6, depressed, len(driven.calls), max(driven.calls))


@dataclasses.dataclass(frozen=True, slots=True)
class CheckMeasure:
    """La comprobación completa de un destino a escala: ``cells`` de la rejilla, ``seconds`` de todo (RNF-031-04: ≤ 10 s), los ``steps``, el paso más largo, el tiempo del nivel (``flood_s``, las dos
    pasadas) y del resto (``labels_s``: etiquetado y medida), y las depresiones ``created`` por el montículo."""

    cells: int
    seconds: float
    steps: int
    longest_step_s: float
    flood_s: float
    labels_s: float
    created: int


def scale_destination() -> tuple[np.ndarray, np.ndarray, Any]:
    """El apoyo (ondulado, de toda la rejilla de 3,2 M celdas), el apoyo con el destino (un montículo de caras 1:3 y hasta 12 m de altura sobre el terreno del rectángulo de 50 ha, que cierra la ladera y
    crea charcas aguas arriba) y la rejilla."""
    z = wavy_terrain(dd.SCALE_ROWS, dd.SCALE_COLS)
    rect = dd.SCALE_DUMP
    x, y = dd.cell_centers(dd.SCALE_ROWS, dd.SCALE_COLS, dd.SCALE_CELL_M)
    inside = np.minimum.reduce([x - rect.x0, rect.x1 - x, y - rect.y0, rect.y1 - y])
    s = z + np.minimum(12.0, np.maximum(inside, 0.0) / 3.0)
    grid = grid_mod.Grid(500_000.0, 4_400_000.0 + dd.SCALE_ROWS * dd.SCALE_CELL_M, dd.SCALE_CELL_M, dd.SCALE_CELL_M, dd.SCALE_COLS, dd.SCALE_ROWS)
    return z, s, grid


def scale_check(*, reuse_support_level: bool = False) -> CheckMeasure:
    """La comprobación de depresiones de un destino de 50 ha sobre 3,2 M celdas (RNF-031-04): las dos pasadas del *priority-flood*, el etiquetado y la medida. Con ``reuse_support_level``, el nivel del
    apoyo se calcula antes (y no se cuenta): la pasada que ahorra el destino siguiente de la cadena."""
    z, s, grid = scale_destination()
    before_level = hydro.priority_flood(z) if reuse_support_level else None
    driven = drive(hydro.depression_check_steps(z, s, grid, MIN_DEPTH_M, before_level=before_level))
    flood = driven.phases.get(hydro.FLOOD_PHASE, 0.0)
    return CheckMeasure(z.size, driven.wall_s, len(driven.calls), max(driven.calls), flood, driven.wall_s - flood, len(driven.result.created))



# --- Los trabajos a escala (spec 031, T33; plan 031 §7.3; RNF-031-01, 02, 04 y 05) ------------------------------------------------------------

CLOCK_TICK_S = 0.015625
"""La resolución del reloj de CPU de Windows (``time.process_time``: 15,625 ms): una llamada medida en ``k`` tics ha tardado entre ``k − 1`` y ``k + 1``; solo está por encima de un presupuesto si, con un
tic descontado, lo pasa (la regla de la T49 de la 016)."""
GENTLE_TILT = 0.02
"""La pendiente de la ladera del terreno de los destinos a escala (m/m): el 2 %, para que 20 tongadas de 4 m (80 m) quepan en un destino de 50 ha."""
PROFILE_CODE = "expl"
PROFILE_H_M = 4.0
PROFILE_FACE_DEG = 36.0
PROFILE_BERM_M = 5.0
TONGADAS = 20
"""Las tongadas (los puntos de la curva de capacidad) del destino de RNF-031-01."""
ZONE_SIDE_M = 40.0
"""El lado de las zonas «sin relleno» de la escala (m): 1.600 m² cada una, dentro del perímetro."""
ORIGIN = np.array([500_000.0, 4_400_000.0])
"""El origen absoluto (oeste, sur) de la rejilla de ``dump_data`` a escala: un norte de 4,4 Mm (un float32 lo redondearía a 0,5 m)."""


def gentle_terrain() -> np.ndarray:
    """El terreno ondulado de los destinos a escala: el de :func:`wavy_terrain` con una ladera del :data:`GENTLE_TILT` (un array nuevo de 25 MB)."""
    return wavy_terrain(dd.SCALE_ROWS, dd.SCALE_COLS, tilt=GENTLE_TILT)


def scale_grid() -> Any:
    """La rejilla de 3,2 M celdas de 1 m (la de la spec) con su origen absoluto."""
    return grid_mod.Grid(float(ORIGIN[0]), float(ORIGIN[1]) + dd.SCALE_ROWS * dd.SCALE_CELL_M, dd.SCALE_CELL_M, dd.SCALE_CELL_M, dd.SCALE_COLS, dd.SCALE_ROWS)


def absolute_parts(rect: dd.Rect) -> Any:
    """El perímetro de un destino (un polígono rectangular) en coordenadas absolutas float64."""
    return ((rect.ring() + ORIGIN,),)


def zone_rects(zones: int) -> tuple[dd.Rect, ...]:
    """Las ``zones`` zonas «sin relleno» de :data:`ZONE_SIDE_M` m repartidas en el destino de 50 ha (5 por fila, centradas en su casilla)."""
    rect = dd.SCALE_DUMP
    per_row = 5
    rows = max(1, -(-zones // per_row))
    found = []
    for index in range(zones):
        column, row = index % per_row, index // per_row
        cx = rect.x0 + rect.width * (column + 0.5) / per_row
        cy = rect.y0 + rect.height * (row + 0.5) / rows
        found.append(dd.Rect(cx - ZONE_SIDE_M / 2, cy - ZONE_SIDE_M / 2, cx + ZONE_SIDE_M / 2, cy + ZONE_SIDE_M / 2))
    return tuple(found)


def scale_profile() -> Any:
    """El perfil de banco de la escala: 4 m, 36° y berma de 5 m, con el ancla en el terreno de partida (valores de prueba, no del producto)."""
    return design_model.BenchProfile(PROFILE_CODE, "PERFIL_EXPL_PERF", PROFILE_H_M, PROFILE_FACE_DEG, PROFILE_BERM_M, dd.GROUND_M)


def crown_for_levels(support: np.ndarray, perimeters: Any, grid: Any, profile: Any, levels: int, excluded: np.ndarray | None = None) -> float:
    """La cota máxima de coronación (m) que da ``levels`` tongadas: la del ancla ``levels − 1`` por encima de la primera que está por encima del terreno más bajo del perímetro **donde se puede rellenar**
    (sin las celdas de ``excluded``: las zonas «sin relleno», que no cuentan para el primer banco)."""
    base = dump_domain.dump_cells(perimeters, grid, spill_m=0.0, fill_allowed=np.ones(grid.shape, dtype=bool), data=np.isfinite(support))
    usable = base.perimeter if excluded is None else base.perimeter & ~excluded[base.window]
    low = float(support[base.window][usable].min())
    first = math.floor((low - profile.anchor_m) / profile.height_m + 1e-9) + 1
    return float(profile.anchor_m + (first + levels - 1) * profile.height_m)


def scale_job(zones: int = 0, *, closing: str = "capacity", target_m3: float | None = None, metric: str = "exact", support: np.ndarray | None = None, levels: int = TONGADAS) -> Any:
    """El destino de **50 ha** (800 × 625 m) con ``levels`` tongadas sobre la rejilla de 3,2 M celdas (:func:`gentle_terrain` si no se da el apoyo) y ``zones`` zonas «sin relleno» de la 012
    (:func:`zone_rects`): un ``DumpJob`` listo para ``design.dump_store.compute_steps``. ``closing`` y ``target_m3``, el cierre a un volumen."""
    grid = scale_grid()
    ground = gentle_terrain() if support is None else support
    profile = scale_profile()
    perimeters = absolute_parts(dd.SCALE_DUMP)
    zone_masks = tuple(dump_model.RestrictionZone(f"zona{index + 1:02d}", dd.rect_mask(rect, dd.SCALE_ROWS, dd.SCALE_COLS, dd.SCALE_CELL_M)) for index, rect in enumerate(zone_rects(zones)))
    forbidden = np.zeros(grid.shape, dtype=bool)
    for zone in zone_masks:
        forbidden |= zone.mask
    crown = crown_for_levels(ground, perimeters, grid, profile, levels, forbidden if zones else None)
    spec = dump_model.DumpSpec("DMP-001", name="Destino de escala", kind="exterior", layer="perimetros", priority=1, profile=PROFILE_CODE, spill_m=0.0, closing=closing, metric=metric, max_crown_m=crown,
                               target_volume_m3=target_m3)
    shape = grid.shape
    return dump_model.DumpJob(spec=spec, grid=grid, support=ground, profile=profile, perimeters=perimeters, fill_allowed=np.ones(shape, dtype=bool), untouchable=np.zeros(shape, dtype=bool),
                              zones=zone_masks, min_thickness_m=MIN_DEPTH_M)


HOLE_CROWN_M = 997.0
HOLE_MIN_THICKNESS_M = 0.1


def hole_front_supports(periods: int = 20) -> Any:
    """El apoyo de cada uno de los ``periods`` periodos de un hueco a escala, uno a uno (cada uno es un array nuevo de 25 MB): el frente de excavación avanza de oeste a este ``100/periods`` % de la anchura del
    hueco por periodo (el caso de la T11: lo ya excavado, a 60 m de profundidad; lo demás, sin tocar), de modo que cada periodo tiene su capacidad y «donde la excavación sigue» sin rellenar."""
    rect = dd.SCALE_HOLE
    xs = (np.arange(dd.SCALE_COLS, dtype=np.float64) + 0.5) * dd.SCALE_CELL_M
    pit = dd.rect_mask(rect, dd.SCALE_ROWS, dd.SCALE_COLS, dd.SCALE_CELL_M)
    for period in range(1, periods + 1):
        front = rect.x0 + rect.width * period / periods
        z = dd.flat_terrain(dd.SCALE_ROWS, dd.SCALE_COLS)
        z[pit & (xs <= front)[None, :]] = dd.GROUND_M - dd.SCALE_HOLE_FINAL_DEPTH_M
        yield z


def scale_hole_job(periods: int = 20) -> Any:
    """Un relleno de hueco de 12 ha (:data:`dump_data.SCALE_HOLE`) con ``periods`` periodos sobre la rejilla de 3,2 M celdas (el frente de excavación avanza de oeste a este: :func:`hole_front_supports`),
    relleno hasta 997 m."""
    grid = scale_grid()
    spec = dump_model.DumpSpec("DMP-001", name="Relleno de hueco de escala", kind="hole", layer="perimetros", priority=1, profile=PROFILE_CODE, spill_m=0.0, closing="capacity", metric="exact",
                               max_crown_m=HOLE_CROWN_M)
    supports = tuple(dump_model.PeriodSurface(f"p{index:02d}", surface) for index, surface in enumerate(hole_front_supports(periods), start=1))
    shape = grid.shape
    return dump_model.DumpJob(spec=spec, grid=grid, support=dd.scale_terrain(), profile=design_model.BenchProfile(PROFILE_CODE, "PERFIL_ESCOMBRERA", 9.0, PROFILE_FACE_DEG, PROFILE_BERM_M, dd.GROUND_M),
                              perimeters=absolute_parts(dd.SCALE_HOLE), fill_allowed=np.ones(shape, dtype=bool), untouchable=np.zeros(shape, dtype=bool), hole_supports=supports,
                              min_thickness_m=HOLE_MIN_THICKNESS_M)


def scale_stage_job(periods: int = 20) -> tuple[Any, Any]:
    """El destino de 50 ha sin zonas y el ``StageJob`` de su estado al final de cada uno de ``periods`` periodos (lo colocado, acumulado, crece del 5 al 95 % de la capacidad): ``(DumpJob, StageJob)``."""
    job = scale_job(0)
    capacity = store_mod.compute(job).curve[-1].volume_m3
    names = tuple(f"p{index:02d}" for index in range(1, periods + 1))
    rows = tuple(dump_model.StageRow(job.spec.code, name, capacity * (0.05 + 0.9 * index / max(periods - 1, 1))) for index, name in enumerate(names))
    return job, dump_model.StageJob((job,), rows, names)


def _no_sink(dump: str, period: str, window: Any, surface: np.ndarray) -> Generator[None, None, None]:
    """Un ``sink`` que no escribe nada (la medida es la del cálculo, sin el disco)."""
    return None
    yield  # un generador sin unidades de trabajo


def stage_steps(stage: Any) -> Any:
    """Los pasos del estado de ``stage`` (``dump_stage_store.stage_steps``), sin escribir."""
    return stage_mod.stage_steps(stage, sink=_no_sink)



def main() -> int:
    """Imprime la medida de la pasada a 250.000 y 1.000.000 celdas y la de la comprobación a 3,2 M."""
    print("Pasada real del priority-flood (heapq, 4 vecinos, por pasos de 0,05 s):")
    for rows, cols in ((500, 500), (1000, 1000)):
        got = measure_flood(rows, cols)
        print(f"  {got.cells:>9,} celdas: {got.seconds:6.3f} s, {got.us_per_cell:5.3f} µs por celda, {got.depressed:,} en depresión, "
              f"{got.steps} pasos, el más largo {got.longest_step_s * 1000:5.1f} ms")
    extrapolated = got.us_per_cell * dd.SCALE_ROWS * dd.SCALE_COLS / 1e6
    print(f"  extrapolado a {dd.SCALE_ROWS * dd.SCALE_COLS:,} celdas: {extrapolated:5.2f} s por pasada")
    print("Comprobación de un destino de 50 ha en la rejilla de 3,2 M celdas (dos pasadas y el etiquetado):")
    for reuse in (False, True):
        got = scale_check(reuse_support_level=reuse)
        print(f"  {'con' if reuse else 'sin'} el nivel del apoyo hecho: {got.seconds:6.2f} s (nivel {got.flood_s:5.2f} s, el resto {got.labels_s:5.2f} s), "
              f"{got.steps} pasos, el más largo {got.longest_step_s * 1000:5.1f} ms, {got.created} depresiones creadas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
