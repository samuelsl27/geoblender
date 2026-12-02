# SPDX-License-Identifier: GPL-3.0-or-later
"""El *priority-flood* y las depresiones creadas por un destino del estéril (spec 031, T10; HU-031-4; RF-031-08; CE-031-05; RNF-031-04, RNF-031-05; plan 031 §5.4 A6, P-8, P-9, H-15, §7.3 y §9, S-6; D-5).

Es el módulo mínimo de hidrología de ``design`` (R-37 lo ampliará con la rasante, las clases «tocada», «heredada» y «agravada» y los canales). Solo habla de arrays y de números.

- **El nivel de llenado** (:func:`priority_flood_steps`, :func:`priority_flood`; A6, P-8). ``PF(S)`` es el nivel al que se llena cada celda de una superficie ``S``: el *Priority-Flood* de Barnes et al.
  (2014) con **4 vecinos** (los mismos vecinos en diseño y en verificación). Los **desagües** son las celdas **con dato que lindan con ``NaN`` o con el borde de la rejilla** (el
  borde *del dato*: con el borde de la ventana de trabajo como desagüe, las charcas se vaciarían por él) y los **sumideros declarados** (la balsa, un canal; H-15); cada desagüe vale **su propia cota**.
  **Sin rasante mínima** (H-15: la de R-37) y **nunca** añade un desagüe ni toca la superficie (D-5): ``PF ≥ S``, ``PF = S`` en los desagües, y el resultado es un array nuevo. Se llama con **toda la
  rejilla de datos** y no con la ventana del destino: un destino que cierra una vaguada crea la charca **aguas arriba, fuera de su huella** (CE-031-05, T-1).
- **Las depresiones** (:func:`depressions_steps`, :func:`depressions`). Una depresión es una **componente 4-conexa** de ``PF(S) − S > e`` (``e`` = ``res.verify.min_thickness_m``, P-9: lo da quien llama),
  con su **área** (m²), su **volumen** ``Σ (PF − S)·A``, su profundidad máxima, su **cota de desborde** (``máx PF`` de la componente; dentro de una componente ``PF`` es constante: dos celdas vecinas
  con la cota por debajo del nivel comparten nivel) y su **lugar** (la celda más baja, la primera por filas si hay dos iguales, y el centroide; absolutos).
- **Las creadas** (:func:`created_depressions_steps`, :func:`created_depressions`, :func:`depression_check_steps`, :func:`compute_depression_check`). Una depresión del apoyo+destino ``S`` es **creada**
  si **no toca** ninguna del apoyo ``z`` (ninguna de sus celdas está en ``PF(z) − z > e``): la depresión que ya tenía el apoyo, cercada o agravada por el destino, no cuenta (de R-37 son las clases
  «tocada», «heredada» y «agravada»). ``depression_check_steps`` encadena las dos pasadas del *priority-flood* (la del apoyo se puede pasar ya hecha: una pasada menos por destino de la cadena, ``before_level``)
  y las creadas, y entrega un :class:`DepressionCheck`.

**El bucle por celda** (plan §9, S-6: la excepción menor al principio 9 que aprobó Samuel el 29/11/2026). El nivel de llenado se propaga desde los desagües por el camino de menor cota máxima, que es
secuencial por naturaleza: es un bucle de Python por celda con ``heapq`` (la variante de Barnes con una pila para las celdas que quedan bajo el nivel que se propaga: solo las que están sobre él entran
en el montículo), **por pasos de** ``budget_s`` **como mucho** (0,05 s; la unidad son :data:`CELLS_PER_UNIT` celdas procesadas y ``pace_progress`` las agrupa) y con progreso. Cerrar el generador a
mitad no deja nada (solo guarda listas locales) y con las mismas entradas el resultado es el mismo bit a bit (el montículo ordena por ``(cota, celda)``). La medición de la pasada real (RNF-031-04) está en
la *Verificación* de la T10 y la repite ``tests/support/dump_perf.py``.

Ninguna entrada se modifica: cada llamada da arrays nuevos de float64. Python puro (nivel 8), con numpy. **Perezoso** (RNF-001-03): habilitar Geoblender no lo importa.
"""

from __future__ import annotations

import heapq
import math
from array import array
from collections.abc import Generator, Iterator
from contextlib import closing
from dataclasses import dataclass

import numpy as np

from ..core.project.model import Progress
from ..gis.grid import Grid
from ..gis.masks.compile import STEP_BUDGET_S
from . import grids
from .dump_model import Depression
from .seeds import pace_progress

__all__ = [
    "CELLS_PER_UNIT",
    "CHECK_PHASE",
    "FLOOD_PHASE",
    "LABEL_PHASE",
    "Depression",
    "DepressionCheck",
    "compute_depression_check",
    "created_depressions",
    "created_depressions_steps",
    "depression_check_steps",
    "depressions",
    "depressions_steps",
    "priority_flood",
    "priority_flood_steps",
]

FLOOD_PHASE = "flood"
"""La fase de los pasos del nivel de llenado."""
LABEL_PHASE = "components"
"""La fase de los pasos de las componentes conexas (la de ``design.grids``)."""
CHECK_PHASE = "depressions"
"""La fase de los pasos que reúnen las depresiones, y la del último de la comprobación."""
CELLS_PER_UNIT = 1_500
"""Las celdas que se procesan antes de ceder el hilo: ``pace_progress`` agrupa estas unidades en pasos de ``budget_s`` (≈ 1,5 ms cada una con el Python de Blender)."""
_LOAD_CHUNK = 250_000
"""Las celdas que se copian al marco en cada unidad de carga (≈ 1 a 3 ms)."""
_OBJECTS_PER_UNIT = 500
"""Las depresiones que se crean antes de ceder el hilo (≈ 8 µs cada una)."""
_NEIGHBORS = 4


# --- Las entradas ----------------------------------------------------------------------------------------------------------------


def _surface(value: object, what: str) -> np.ndarray:
    """``value`` como rejilla de float64 de 2 dimensiones y con celdas, sin infinitos (``NaN`` es «sin dato»); sin copiarla si ya lo es."""
    found = np.asarray(value)
    if found.ndim != 2 or found.size == 0:
        raise ValueError(f"{what} es una rejilla de 2 dimensiones con celdas, no {found.shape}")
    found = found.astype(np.float64, copy=False)
    if np.isinf(found).any():
        raise ValueError(f"{what} tiene valores infinitos (una celda sin dato es NaN)")
    return found


def _budget(value: float) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"el presupuesto de un paso (s) es positivo y finito, no {value!r}")
    return number


def _depth(value: float) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        raise ValueError(f"la profundidad mínima de una depresión (m) es finita y no negativa, no {value!r}")
    return number


def _four(neighbors: object) -> None:
    if isinstance(neighbors, bool) or not isinstance(neighbors, int) or neighbors != _NEIGHBORS:
        raise ValueError(f"el nivel de llenado se calcula con {_NEIGHBORS} vecinos (los de diseño y verificación), no con {neighbors!r}")


def _sinks(outlets: object | None, shape: tuple[int, int]) -> np.ndarray | None:
    if outlets is None:
        return None
    found = np.asarray(outlets)
    if found.shape != shape:
        raise ValueError(f"los sumideros son una máscara de la forma de la superficie {shape}, no {found.shape}")
    return found.astype(bool, copy=False)


def _level(value: object, shape: tuple[int, int], what: str) -> np.ndarray:
    found = np.asarray(value)
    if found.shape != shape:
        raise ValueError(f"{what} es de la forma de la superficie {shape}, no {found.shape}")
    return found.astype(np.float64, copy=False)


def _grid_shape(grid: Grid, shape: tuple[int, int]) -> None:
    if not isinstance(grid, Grid):
        raise TypeError(f"la rejilla es una Grid de gis.grid, no {grid!r}")
    if grid.shape != shape:
        raise ValueError(f"la rejilla es de {grid.shape[0]} × {grid.shape[1]} celdas y la superficie, de {shape[0]} × {shape[1]}")


# --- El nivel de llenado ---------------------------------------------------------------------------------------------------------


def priority_flood_steps(surface: np.ndarray, outlets: np.ndarray | None = None, *, neighbors: int = _NEIGHBORS, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """El nivel de llenado ``PF(surface)`` por pasos de ``budget_s`` como mucho: el último ``Progress`` (fase :data:`FLOOD_PHASE`) lleva en ``result`` un array de float64 de la forma de la superficie
    con el nivel (m; ``NaN`` donde no hay dato).

    ``surface`` es una rejilla de 2 dimensiones (``NaN`` es una celda sin dato); ``outlets``, una máscara booleana de su forma con los **sumideros declarados** (opcional; una celda sin dato no es desagüe);
    ``neighbors``, 4 (y ningún otro número: los mismos vecinos en diseño y en verificación). Los desagües son las celdas con dato que lindan con una sin dato o con el borde de la rejilla, y los sumideros: cada uno vale su cota. ``ValueError``
    **al llamar** si las entradas no valen (no es de 2 dimensiones, sin celdas, con infinitos, sumideros de otra forma, vecinos o presupuesto que no valen). Ninguna entrada se modifica; cerrar el generador a
    mitad no deja nada."""
    found = _surface(surface, "la superficie")
    _four(neighbors)
    sinks = _sinks(outlets, found.shape)
    work = _flood_units(found, sinks)
    return pace_progress(work, _budget(budget_s), phase=FLOOD_PHASE, running="Calculando el nivel de llenado…", finished="Nivel de llenado calculado",
                         total=max(4, found.size // 100_000))


def priority_flood(surface: np.ndarray, outlets: np.ndarray | None = None, *, neighbors: int = _NEIGHBORS) -> np.ndarray:
    """:func:`priority_flood_steps` de una vez: el array de niveles (m). Mismos rechazos."""
    last: Progress | None = None
    for last in priority_flood_steps(surface, outlets, neighbors=neighbors):
        pass
    if last is None or not isinstance(last.result, np.ndarray):  # inalcanzable: el último paso lo lleva
        raise RuntimeError("el nivel de llenado no dio resultado")
    return last.result


def _flood_units(surface: np.ndarray, sinks: np.ndarray | None) -> Generator[None, None, np.ndarray]:
    """Las unidades de :func:`priority_flood_steps`: la carga de la rejilla en un marco sin dato (una unidad por trozo) y el *priority-flood*, que cede el hilo cada
    :data:`CELLS_PER_UNIT` celdas procesadas. Lo único que guarda son sus listas locales: cerrarlo no deja nada."""
    rows, cols = surface.shape
    width = cols + 2
    framed = np.empty((rows + 2, width))
    framed[0, :] = framed[-1, :] = framed[:, 0] = framed[:, -1] = np.nan
    band = max(1, _LOAD_CHUNK // cols)
    for start in range(0, rows, band):
        framed[1 + start:1 + min(rows, start + band), 1:-1] = surface[start:start + band]
        yield
    data = ~np.isnan(framed)
    yield
    inner = data[1:-1, 1:-1]
    drain = np.zeros(framed.shape, dtype=bool)
    drain[1:-1, 1:-1] = inner & ~(data[:-2, 1:-1] & data[2:, 1:-1] & data[1:-1, :-2] & data[1:-1, 2:])
    yield
    if sinks is not None:
        drain[1:-1, 1:-1] |= inner & sinks
    closed = bytearray((~data).astype(np.uint8).tobytes())
    yield
    outlet_cells = np.flatnonzero(drain)
    flat = framed.ravel()
    yield
    elevation = memoryview(flat)  # las cotas sin copiarlas (más rápido al azar que una lista de floats y sin los 70 MB de objetos)
    heap = list(zip(flat[outlet_cells].tolist(), outlet_cells.tolist(), strict=True))
    for _height, cell in heap:
        closed[cell] = 1
    heapq.heapify(heap)
    pop, push = heapq.heappop, heapq.heappush
    raised = array("q")  # las celdas cuyo nivel pasa de su cota y el nivel: en arrays de bytes, que numpy lee sin copiar
    raised_to = array("d")
    stack: list[int] = []
    yield
    here = 0.0
    count = 0
    while True:
        if stack:
            cell = stack.pop()
        elif heap:
            here, cell = pop(heap)
        else:
            break
        for other in (cell - 1, cell + 1, cell - width, cell + width):
            if not closed[other]:
                closed[other] = 1
                height = elevation[other]
                if height > here:
                    push(heap, (height, other))
                else:
                    if height < here:
                        raised.append(other)
                        raised_to.append(here)
                    stack.append(other)
        count += 1
        if count >= CELLS_PER_UNIT:
            count = 0
            yield
    found = surface.copy()
    yield
    if raised:
        index = np.frombuffer(raised, dtype=np.int64)
        target = (index // width - 1) * cols + (index % width - 1)
        yield
        found.reshape(-1)[target] = np.frombuffer(raised_to, dtype=np.float64)
        yield
    return found


# --- Las depresiones -------------------------------------------------------------------------------------------------------------


def _pump[T](steps: Iterator[Progress]) -> Generator[Progress, None, T]:
    """Pasa los pasos de ``steps`` y devuelve el resultado del último (el que lo lleva). Cerrarlo cierra ``steps``."""
    with closing(steps):  # type: ignore[type-var]
        for progress in steps:
            if progress.result is None:
                yield progress
            else:
                return progress.result  # type: ignore[return-value]
    raise RuntimeError("los pasos no dieron resultado")  # inalcanzable: el último paso lo lleva


def _mask_units(surface: np.ndarray, level: np.ndarray, min_depth_m: float) -> Generator[None, None, tuple[np.ndarray, np.ndarray]]:
    """La profundidad ``PF − S`` y la máscara de lo que pasa de ``min_depth_m`` (una celda sin dato es ``NaN`` y no pasa de nada): devuelve ``(profundidad, máscara)``."""
    depth = level - surface
    yield None
    mask = depth > min_depth_m
    yield None
    return depth, mask


def _collect_units(surface: np.ndarray, level: np.ndarray, depth: np.ndarray, labels: grids.Labels, keep: np.ndarray, grid: Grid) -> Generator[None, None, tuple[Depression, ...]]:
    """Las unidades que reúnen una :class:`~design.dump_model.Depression` por componente de ``keep`` (las etiquetas que valen): sumas, máximos y mínimos por etiqueta con ``bincount`` y ``ufunc.at``,
    sin ordenar (O(celdas de depresión))."""
    count = labels.count
    positive = labels.grid.ravel() > 0
    yield None
    where = np.flatnonzero(positive)
    del positive
    yield None
    label = labels.grid.ravel()[where] - 1
    yield None
    cols = (where % grid.ncols).astype(np.float64)
    yield None
    rows = (where // grid.ncols).astype(np.float64)
    sizes = labels.sizes.astype(np.float64)
    yield None
    deep = depth.ravel()[where]
    low = surface.ravel()[where]
    yield None
    high = level.ravel()[where]
    yield None
    volume = np.bincount(label, weights=deep, minlength=count) * grid.cell_area
    mean_col = np.bincount(label, weights=cols, minlength=count) / sizes
    mean_row = np.bincount(label, weights=rows, minlength=count) / sizes
    yield None
    deepest = np.zeros(count)
    np.maximum.at(deepest, label, deep)
    spill = np.full(count, -np.inf)
    np.maximum.at(spill, label, high)
    lowest = np.full(count, np.inf)
    np.minimum.at(lowest, label, low)
    yield None
    ties = np.flatnonzero(low == lowest[label])
    first = np.full(count, -1, dtype=np.int64)
    first[label[ties][::-1]] = ties[::-1]  # la primera por filas gana (``where`` va en orden de fila y columna)
    yield None
    found: list[Depression] = []
    for number in np.flatnonzero(keep).tolist():
        cell = int(first[number])
        place = (float(grid.west + (cols[cell] + 0.5) * grid.dx), float(grid.north - (rows[cell] + 0.5) * grid.dy))
        centroid = (float(grid.west + (mean_col[number] + 0.5) * grid.dx), float(grid.north - (mean_row[number] + 0.5) * grid.dy))
        found.append(Depression(float(sizes[number] * grid.cell_area), float(volume[number]), float(deepest[number]), float(spill[number]), place, centroid))
        if len(found) % _OBJECTS_PER_UNIT == 0:
            yield None
    yield None
    return tuple(found)


def _keep_units(labels: grids.Labels, mask: np.ndarray, touching: np.ndarray | None) -> Generator[None, None, np.ndarray]:
    """Las etiquetas que valen: todas menos las que tienen alguna celda en ``touching`` (``keep[k − 1]`` es la de la etiqueta ``k``)."""
    keep = np.ones(labels.count, dtype=bool)
    if touching is not None:
        both = mask & touching
        yield None
        touched = np.zeros(labels.count + 1, dtype=bool)
        yield None
        touched[labels.grid[both]] = True
        yield None
        keep &= ~touched[1:]
    yield None
    return keep


def _depression_steps(surface: np.ndarray, level: np.ndarray, grid: Grid, min_depth_m: float, touching: np.ndarray | None, budget_s: float) -> Generator[Progress, None, tuple[Depression, ...]]:
    """Los pasos de :func:`depressions_steps` como generador con resultado (para encadenarlos): la máscara, las componentes y la reunión."""
    depth, mask = yield from _pump(pace_progress(_mask_units(surface, level, min_depth_m), budget_s, phase=CHECK_PHASE, running="Buscando las depresiones…",
                                                 finished="Depresiones localizadas", total=4))
    if not mask.any():
        return ()
    labels = yield from _pump(grids.label_components_steps(mask, budget_s=budget_s))
    keep = yield from _pump(pace_progress(_keep_units(labels, mask, touching), budget_s, phase=CHECK_PHASE, running="Descartando las depresiones del apoyo…",
                                          finished="Depresiones del apoyo descartadas", total=4))
    if not keep.any():
        return ()
    return (yield from _pump(pace_progress(_collect_units(surface, level, depth, labels, keep, grid), budget_s, phase=CHECK_PHASE, running="Midiendo las depresiones…",
                                           finished="Depresiones medidas", total=8)))


def depressions_steps(surface: np.ndarray, level: np.ndarray, grid: Grid, min_depth_m: float, *, touching: np.ndarray | None = None,
                      budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Las depresiones de ``surface`` por pasos de ``budget_s`` como mucho: el último ``Progress`` (fase :data:`CHECK_PHASE`) lleva en ``result`` la tupla de
    :class:`~design.dump_model.Depression`, una por componente 4-conexa de ``level − surface > min_depth_m``, en el orden de su primera celda (por filas).

    ``level`` es el nivel de llenado de ``surface`` (:func:`priority_flood`) y ``grid``, su rejilla (la que da las coordenadas absolutas, en float64, y el área de celda exacta). Con ``touching`` (una máscara
    de la forma de la superficie), **se omiten** las depresiones con alguna celda en ella. ``ValueError`` **al llamar** si las formas no coinciden o la profundidad o el presupuesto no valen."""
    found = _surface(surface, "la superficie")
    _grid_shape(grid, found.shape)
    filled = _level(level, found.shape, "el nivel de llenado")
    depth = _depth(min_depth_m)
    skipped = None if touching is None else _mask_of(touching, found.shape)
    return _final(_depression_steps(found, filled, grid, depth, skipped, _budget(budget_s)))


def _mask_of(value: object, shape: tuple[int, int]) -> np.ndarray:
    found = np.asarray(value)
    if found.shape != shape:
        raise ValueError(f"las celdas que se tocan son una máscara de la forma de la superficie {shape}, no {found.shape}")
    return found.astype(bool, copy=False)


def _final[T](steps: Generator[Progress, None, T]) -> Iterator[Progress]:
    """Los pasos de ``steps`` y, al acabar, un último ``Progress`` (fase :data:`CHECK_PHASE`) con su resultado."""
    with closing(steps):
        result = yield from steps
    yield Progress(CHECK_PHASE, 1, 1, "Depresiones comprobadas", result=result)


def depressions(surface: np.ndarray, level: np.ndarray, grid: Grid, min_depth_m: float, *, touching: np.ndarray | None = None) -> tuple[Depression, ...]:
    """:func:`depressions_steps` de una vez: la tupla de depresiones. Mismos rechazos."""
    last: Progress | None = None
    for last in depressions_steps(surface, level, grid, min_depth_m, touching=touching):
        pass
    if last is None or not isinstance(last.result, tuple):  # inalcanzable: el último paso lo lleva
        raise RuntimeError("las depresiones no dieron resultado")
    return last.result


# --- Las creadas -----------------------------------------------------------------------------------------------------------------


def created_depressions_steps(before: np.ndarray, before_level: np.ndarray, after: np.ndarray, after_level: np.ndarray, grid: Grid, min_depth_m: float, *,
                              budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Las depresiones **creadas** (RF-031-08) por pasos de ``budget_s`` como mucho: las de ``after`` (el apoyo más el destino) con su nivel ``after_level`` que **no tocan** ninguna de ``before`` (el apoyo)
    con su nivel ``before_level``: ninguna de sus celdas tiene ``before_level − before > min_depth_m``. El último ``Progress`` lleva en ``result`` la tupla de ``Depression``. ``ValueError`` **al llamar**
    si las formas no coinciden. Nunca añade un desagüe ni toca ninguna superficie (D-5)."""
    start = _surface(before, "el apoyo")
    end = _surface(after, "la superficie con el destino")
    if end.shape != start.shape:
        raise ValueError(f"el apoyo es de {start.shape[0]} × {start.shape[1]} celdas y la superficie con el destino, de {end.shape[0]} × {end.shape[1]}")
    start_level = _level(before_level, start.shape, "el nivel de llenado del apoyo")
    end_level = _level(after_level, start.shape, "el nivel de llenado de la superficie con el destino")
    _grid_shape(grid, start.shape)
    depth = _depth(min_depth_m)
    return _final(_created_steps(start, start_level, end, end_level, grid, depth, _budget(budget_s)))


def _created_steps(before: np.ndarray, before_level: np.ndarray, after: np.ndarray, after_level: np.ndarray, grid: Grid, min_depth_m: float,
                   budget_s: float) -> Generator[Progress, None, tuple[Depression, ...]]:
    _depth_unused, support = yield from _pump(pace_progress(_mask_units(before, before_level, min_depth_m), budget_s, phase=CHECK_PHASE, running="Buscando las depresiones del apoyo…",
                                                            finished="Depresiones del apoyo localizadas", total=4))
    del _depth_unused
    return (yield from _depression_steps(after, after_level, grid, min_depth_m, support, budget_s))


def created_depressions(before: np.ndarray, before_level: np.ndarray, after: np.ndarray, after_level: np.ndarray, grid: Grid, min_depth_m: float) -> tuple[Depression, ...]:
    """:func:`created_depressions_steps` de una vez: la tupla de depresiones creadas. Mismos rechazos."""
    last: Progress | None = None
    for last in created_depressions_steps(before, before_level, after, after_level, grid, min_depth_m):
        pass
    if last is None or not isinstance(last.result, tuple):  # inalcanzable: el último paso lo lleva
        raise RuntimeError("las depresiones creadas no dieron resultado")
    return last.result


@dataclass(frozen=True, eq=False, slots=True)
class DepressionCheck:
    """La comprobación de depresiones de un destino (RF-031-08; ``des_dfn_``): las depresiones ``created`` (creadas por el destino, con su área, volumen, cota de desborde y lugar) y los niveles de
    llenado del apoyo (``before_level``) y de la superficie con el destino (``after_level``), float64 de la rejilla entera. El del apoyo se puede reutilizar en la comprobación del destino siguiente de la
    cadena (una pasada menos)."""

    created: tuple[Depression, ...]
    before_level: np.ndarray
    after_level: np.ndarray


def depression_check_steps(before: np.ndarray, after: np.ndarray, grid: Grid, min_depth_m: float, *, outlets: np.ndarray | None = None, before_level: np.ndarray | None = None,
                           budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """La comprobación de depresiones (A6) por pasos de ``budget_s`` como mucho: el nivel de llenado del apoyo ``before`` (si no se da ``before_level``), el de la superficie con el destino ``after`` y
    las depresiones creadas. El último ``Progress`` (fase :data:`CHECK_PHASE`) lleva en ``result`` un :class:`DepressionCheck`.

    ``before`` y ``after`` son **de toda la rejilla de datos** (no de la ventana del destino: una charca aguas arriba cae fuera de su huella) y de la forma de ``grid``; ``outlets``, los sumideros
    declarados (una máscara de esa forma; los mismos en las dos pasadas); ``min_depth_m``, la profundidad mínima de una depresión (``res.verify.min_thickness_m``, P-9). ``ValueError`` **al llamar** si las formas
    no coinciden. Nunca añade un desagüe ni toca ninguna superficie (D-5); cerrar el generador a mitad no deja nada."""
    start = _surface(before, "el apoyo")
    end = _surface(after, "la superficie con el destino")
    if end.shape != start.shape:
        raise ValueError(f"el apoyo es de {start.shape[0]} × {start.shape[1]} celdas y la superficie con el destino, de {end.shape[0]} × {end.shape[1]}")
    _grid_shape(grid, start.shape)
    depth = _depth(min_depth_m)
    sinks = _sinks(outlets, start.shape)
    given = None if before_level is None else _level(before_level, start.shape, "el nivel de llenado del apoyo")  # el mismo array si ya es float64: se reutiliza tal cual
    return _final(_check_steps(start, end, grid, depth, sinks, given, _budget(budget_s)))


def _check_steps(before: np.ndarray, after: np.ndarray, grid: Grid, min_depth_m: float, sinks: np.ndarray | None, before_level: np.ndarray | None,
                 budget_s: float) -> Generator[Progress, None, DepressionCheck]:
    support_level = before_level
    if support_level is None:
        support_level = yield from _pump(priority_flood_steps(before, sinks, budget_s=budget_s))
    end_level = yield from _pump(priority_flood_steps(after, sinks, budget_s=budget_s))
    created = yield from _created_steps(before, support_level, after, end_level, grid, min_depth_m, budget_s)
    return DepressionCheck(created, support_level, end_level)


def compute_depression_check(before: np.ndarray, after: np.ndarray, grid: Grid, min_depth_m: float, *, outlets: np.ndarray | None = None,
                             before_level: np.ndarray | None = None) -> DepressionCheck:
    """:func:`depression_check_steps` de una vez: la :class:`DepressionCheck`. Mismos rechazos."""
    last: Progress | None = None
    for last in depression_check_steps(before, after, grid, min_depth_m, outlets=outlets, before_level=before_level):
        pass
    if last is None or not isinstance(last.result, DepressionCheck):  # inalcanzable: el último paso lo lleva
        raise RuntimeError("la comprobación de depresiones no dio resultado")
    return last.result
