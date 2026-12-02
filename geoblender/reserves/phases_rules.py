# SPDX-License-Identifier: GPL-3.0-or-later
"""Las reglas de las fases en la malla (spec 022, T05; HU-022-1; RF-022-01, RF-022-02; plan 022 §5.4 A1 pasos 1 a 5, §5.3.2 y §2.1; DIFF-022 2; P-3, P-4, P-14).

Una partición se hace **en la malla** (un ráster de etiquetas a paso ``g``) y se escribe en vectores (T07 en adelante): las reglas son morfología de disco exacta y distancia
exacta al más próximo, que ya tiene ``design`` (``morphology``, ``grids``; 7–14 ms por 400.000 celdas), con las reglas como datos (:class:`reserves.phases_model.PhaseRules`)
y ninguna coordenada escrita en una regla. Este módulo hace los **pasos 1 a 8** de A1 (1 a 5 en T05; franjas, restos y astillas, 6 a 8, en T06):

1. **El recinto** como máscara: una celda es del recinto si la fracción de su área dentro es ≥ 0,5 (``gis.coverage.band_coverage``, con una tolerancia de 10⁻¹² contra el
   redondeo). La ventana es la caja del recinto más :data:`~reserves.phases_model.MARGIN_CELLS` celdas por lado, alineada con la rejilla del proyecto.
2. **Las marcas a etiquetas, en orden de prioridad** (menor ``order`` primero y, a igual orden, por nombre: P-14). Un polígono marca las celdas con la fracción ≥ 0,5; un
   punto, su celda; una línea, **las celdas que cruza** (las que pisa con longitud). Cada etiqueta solo reclama celdas que ninguna otra ha reclamado, de modo que en un solape
   gana la de menor orden. Solo las celdas del recinto pasan a tener dueño. Una marca sin ninguna celda dentro del recinto se avisa y se ignora: ``res.phase_mark_outside`` si
   queda fuera (nombrándola) o ``res.phase_mark_empty`` si no cubre ninguna celda de la malla.
3. **La dilatación**: para cada fase en orden, la dilatación con el disco exacto (``design.morphology.dilate``) de lo que **reclamó** (la marca menos lo que ya era de otra, aunque
   caiga fuera del recinto: una marca a caballo del borde dilata desde su parte de fuera) ∩ recinto ∩ sin dueño.
4. **La extensión hasta el límite** (H-4, DIFF-022 2): las celdas del recinto sin dueño a ≤ ``extension_m`` del borde del recinto **y** a ≤ ``extension_m`` de una celda con dueño
   toman la etiqueta de la **más próxima** (``design.grids.nearest_value_steps``; a igual distancia, la de menor orden, porque la etiqueta es el rango de prioridad). Las
   distancias son entre centros de celda (la misma convención del disco de la dilatación: con ``extension_m`` = 3 y ``g`` = 1, una franja de 3 celdas de fondo desde el borde, que
   incluye los huecos del recinto) y se miden **una vez**, con lo que tienen dueño al empezar el paso.
5. **El papel «resto»** (H-3): la fase con ``rest`` (a lo sumo una) recibe todas las celdas del recinto sin dueño. Sin ella, lo no asignado es un hallazgo ``res.phase_unassigned``
   por cada zona conexa (4-conexa, ``design.grids.label_components_steps``), con su área y su lugar (el centro de la celda de la zona más cercana a su centroide), y **no se crea
   la partición** (``Assignment.creatable`` es falso, RF-022-01).

6. **Franjas contra el límite** (:func:`settle_labels`): de cada fase, lo que no sobrevive a ``opening(fase, min_width_m / 2)`` y toca el borde del recinto (a ≤ 1,5 celdas)
   pasa a la fase con la que linda. Se trabaja con las **zonas 4-conexas** de lo perdido; cada zona pasa **entera** a la fase vecina (4-adyacente) con más frontera común (a
   igual frontera, la de menor orden: P-14) y, si no linda con ninguna otra fase, se queda. Dos salvaguardas (decisiones menores de T06, revisables): lo perdido a menos de
   ``(√2 − 1)·min_width_m / 2 + 1,5`` celdas de lo que sobrevive es el **redondeo** de la apertura en una esquina convexa (en cada cruce entre una frontera y el borde del recinto
   las dos fases perderían su esquina) y **no** es una franja: se queda; y una celda que ya pasó de fase en una pasada no vuelve a pasar por esta regla (las pasadas
   convergen; sin esto, una franja delgada contra el límite iría y vendría).
7. **Restos**: las componentes 4-conexas de cada fase con área < ``min_area_m2`` pasan a la vecina (4-adyacente) con **más frontera común** (las adyacencias de celda; a igual
   frontera, la de menor orden). Una fase no pierde su última componente (la mayor se queda y se lista como astilla en el paso 8: la persona lo ve, no se borra una fase).
   Los pasos 6 y 7 se repiten hasta que no cambia nada, **como mucho** :data:`MAX_PASSES` veces.
8. **Astillas** (:func:`sliver_findings`, RF-022-03): lo que queda como componente 4-conexa de una fase con área < ``min_area_m2`` o **de la que no sobrevive ni una
   celda** a la apertura (su ancho es menor que ``min_width_m``) es una astilla: se lista con su fase, su área, su ancho (el diámetro del mayor disco inscrito, a ± una celda: P-4)
   y su lugar (``res.phase_sliver``, un error), **no se asigna a otra fase** y no se crea la partición (``Assignment.creatable`` es falso). El ancho de una zona que no
   sobrevive a la apertura no se confunde con el redondeo de las esquinas: ninguna celda de la zona sobrevive.

**Por pasos y sin rastro** (§5.3.2): :func:`assign_steps` es un generador de ``Progress`` (``volumes.paced``) de ≤ 0,05 s por paso, con los pasos de ``design`` dentro; cerrarlo a
mitad no deja nada (todo es local) y las entradas no se modifican. El resultado, el ``Assignment``, va en el ``result`` del último ``Progress``. **Determinista**: mismas entradas,
mismo resultado bit a bit (orden de prioridad fijo, sin paralelismo ni tiempos).

Las áreas de los hallazgos son de la malla (celdas × su área): la frontera de una fase queda a ≤ media celda de la regla (P-4) y la simplificación la lleva a vértices replanteables.
"""

from __future__ import annotations

import math
from collections.abc import Generator, Iterator
from typing import Any

import numpy as np

from ..core.i18n import format_number
from ..core.project.model import Progress
from ..design.grids import dilate_square, label_components_steps, nearest_value_steps
from ..design.morphology import dilate_steps, opening_steps
from ..gis.coverage import FRACTION_EPSILON, band_coverage, polygon_edges
from ..gis.grid import Grid
from .phases_model import (
    LABEL_NONE,
    Assignment,
    PhaseFinding,
    PhaseMark,
    PhasesJob,
    PhaseSpec,
    place_text,
)
from .polygons import scope_edges
from .volumes import STEP_BUDGET_S, paced

__all__ = [
    "BAND_ROWS",
    "MARK_FRACTION",
    "MAX_PASSES",
    "assign_steps",
    "line_cells",
    "settle_labels",
    "sliver_findings",
]

BAND_ROWS = 128
"""Las filas de cada unidad de trabajo al rasterizar un polígono (la fracción exacta de cada celda por bandas)."""
MARK_FRACTION = 0.5
"""La fracción del área de una celda dentro de un polígono (el recinto o una marca) para que la celda sea suya (A1 pasos 1 y 2)."""
_TIE = 1e-12
"""Lo que se resta a :data:`MARK_FRACTION` contra el redondeo: una arista que pasa por el centro de una celda da 0,5 exacto o 0,5 − 10⁻¹⁶."""
_RADIUS_TOLERANCE = 1e-9
"""La tolerancia de un radio en celdas (la de ``design.morphology``): el cociente ``m / paso`` puede quedarse un último decimal por debajo de un entero."""
MAX_PASSES = 5
"""Las veces que se repiten las franjas y los restos (A1 pasos 6 y 7) como mucho."""
_CORNER = math.sqrt(2.0) - 1.0
"""La distancia a la que una apertura de radio ``r`` deja la punta de una esquina convexa de 90° (el redondeo), en radios: ``r·(√2 − 1)``."""
_CORNER_CELLS = 1.5
"""Lo que se suma, en celdas, al redondeo de una esquina para absorber la malla."""
_AREA_TOLERANCE = 1e-12
"""Lo que se resta al área mínima contra el redondeo (celdas × su área)."""
_PHASE = "phases"
_RULES = ("dilation_m", "extension_m", "min_width_m", "min_area_m2")


def assign_steps(job: PhasesJob, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de las reglas 1 a 5 de A1 sobre ``job`` (véase el módulo), de ``budget_s`` como mucho: el último ``Progress`` lleva el :class:`Assignment` en ``result``.

    Al llamar, sin calcular nada: ``res.phase_param_missing`` si falta la dilatación, la extensión, el ancho mínimo o el área mínima (no hay valor por defecto). Los demás rechazos de ``job`` ya los hizo
    al crearse. Cerrar el generador a mitad no deja nada; las entradas no se modifican."""
    if not isinstance(job, PhasesJob):
        raise TypeError(f"el trabajo es un PhasesJob, no {job!r}")
    job.rules.require(job.code, *_RULES)
    return _progress(_units(job), budget_s)


def _progress(work: Generator[str, None, Assignment], budget_s: float) -> Iterator[Progress]:
    """Las unidades de ``work`` (cada ``yield``, un mensaje) agrupadas en pasos de ``budget_s`` como mucho."""
    steps = paced(work, budget_s)
    done, total = 0, 8
    try:
        while True:
            try:
                message = next(steps)
            except StopIteration as stop:
                result = stop.value
                break
            done += 1
            total = max(total, done + 1)
            yield Progress(_PHASE, done, total, message)
    finally:
        steps.close()
    yield Progress(_PHASE, total, total, "Reglas de las fases aplicadas", result=result)


def _drain(steps: Iterator[Progress], message: str) -> Generator[str, None, Any]:
    """Los pasos de ``design`` como unidades de trabajo; devuelve el ``result`` del último."""
    last: Progress | None = None
    try:
        for last in steps:
            yield message
    finally:
        close = getattr(steps, "close", None)
        if close is not None:
            close()
    if last is None:  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("un paso de las reglas no dio resultado")
    return last.result


# --- Las unidades --------------------------------------------------------------------------------------------------------------------


def _units(job: PhasesJob) -> Generator[str, None, Assignment]:
    grid = job.grid()
    step = job.step_m
    ordered = job.ordered
    specs = tuple(mark.spec for mark in ordered)
    findings: list[PhaseFinding] = []
    # 1 · El recinto.
    yield "Marcando el recinto…"
    enclosure = yield from _polygon_cells(scope_edges(job.enclosure, grid), grid, "el recinto")
    inside = enclosure[1]
    # 2 · Las marcas, por prioridad: cada etiqueta reclama solo lo que nadie ha reclamado.
    claimed = np.zeros(grid.shape, dtype=np.int32)
    for number, mark in enumerate(ordered, start=1):
        yield f"Marcando «{mark.name}»…"
        touched, claim = yield from _mark_cells(mark, grid)
        warning = _mark_warning(job, mark, touched, claim, inside, grid)
        if warning is not None:
            findings.append(warning)
            continue
        claimed[claim & (claimed == LABEL_NONE)] = number
    owner = np.where(inside, claimed, LABEL_NONE).astype(np.int32)
    # 3 · La dilatación, fase a fase y en orden, sobre lo que no tiene dueño.
    dilation = float(job.rules.dilation_m)  # type: ignore[arg-type]
    if dilation > 0.0:
        for number, mark in enumerate(ordered, start=1):
            source = claimed == number
            if not source.any():
                continue
            reached = yield from _drain(dilate_steps(source, dilation, step), f"Dilatando «{mark.name}»…")
            owner[reached & inside & (owner == LABEL_NONE)] = number
    # 4 · La extensión hasta el límite (una sola vez, con lo que tiene dueño ahora).
    extension = float(job.rules.extension_m)  # type: ignore[arg-type]
    if extension > 0.0 and owner.any():
        yield from _extend(owner, inside, extension, step)
    # 5 · El resto, o lo no asignado como hallazgo.
    free = inside & (owner == LABEL_NONE)
    if free.any():
        rest = [number for number, spec in enumerate(specs, start=1) if spec.rest]
        if rest:
            owner[free] = rest[0]
        else:
            findings.extend((yield from _unassigned(free, grid)))
    # 6 a 8 · Franjas contra el límite, restos y astillas (lo perdido en una astilla no se asigna).
    width, area = float(job.rules.min_width_m), float(job.rules.min_area_m2)  # type: ignore[arg-type]
    yield from settle_labels(owner, inside, step, width, area, len(specs))
    findings.extend((yield from sliver_findings(owner, specs, grid, width, area)))
    return Assignment(grid, owner, inside, specs, step, tuple(findings))


# --- 1 y 2 · Las celdas de un polígono, un punto o una línea ------------------------------------------------------------------------


def _polygon_cells(edges: np.ndarray, grid: Grid, what: str) -> Generator[str, None, tuple[np.ndarray, np.ndarray]]:
    """``(tocadas, de su propiedad)`` de un polígono (sus aristas relativas a la esquina suroeste): las celdas con alguna fracción de su área dentro y las que tienen al menos
    :data:`MARK_FRACTION`, por bandas de :data:`BAND_ROWS` filas (una unidad cada una)."""
    touched = np.zeros(grid.shape, dtype=bool)
    owned = np.zeros(grid.shape, dtype=bool)
    # Solo las filas que alcanzan las aristas (la fila 0 es la del norte; ``edges`` son metros desde el sur).
    low, high = float(edges[..., 1].min()), float(edges[..., 1].max())
    first = max(0, int(math.floor(grid.nrows - high / grid.dy)) - 1)
    stop = min(grid.nrows, int(math.ceil(grid.nrows - low / grid.dy)) + 1)
    for start in range(first, stop, BAND_ROWS):
        band = slice(start, min(stop, start + BAND_ROWS))
        cells = band_coverage(edges, grid, band)
        touched[cells.rows, cells.cols] = True
        owned[cells.rows, cells.cols] = cells.fraction >= MARK_FRACTION - _TIE
        yield f"Rasterizando {what}…"
    return touched, owned


def _mark_cells(mark: PhaseMark, grid: Grid) -> Generator[str, None, tuple[np.ndarray, np.ndarray]]:
    """``(tocadas, reclamadas)`` por una marca en toda la ventana: de un polígono, las que tocan y las de fracción ≥ 0,5; de un punto o una línea, las mismas."""
    if not mark.parts:
        empty = np.zeros(grid.shape, dtype=bool)
        return empty, empty
    if mark.kind == "polygon":
        edges = polygon_edges(mark.parts, grid)
        return (yield from _polygon_cells(edges, grid, f"«{mark.name}»"))
    cells = np.zeros(grid.shape, dtype=bool)
    for part in mark.parts:
        rows, cols = (_point_cells if mark.kind == "point" else line_cells)(part, grid)
        cells[rows, cols] = True
    yield f"Marcando «{mark.name}»…"
    return cells, cells


def _grid_coordinates(points: np.ndarray, grid: Grid) -> tuple[np.ndarray, np.ndarray]:
    """Los puntos absolutos en unidades de celda: columna (hacia el este) y fila (hacia el sur, desde el borde norte), con los números reales de la malla."""
    return (points[:, 0] - grid.west) / grid.dx, (grid.north - points[:, 1]) / grid.dy


def _inside(rows: np.ndarray, cols: np.ndarray, grid: Grid) -> tuple[np.ndarray, np.ndarray]:
    keep = (rows >= 0) & (rows < grid.nrows) & (cols >= 0) & (cols < grid.ncols)
    return rows[keep], cols[keep]


def _point_cells(points: np.ndarray, grid: Grid) -> tuple[np.ndarray, np.ndarray]:
    """La celda de cada punto (los que caen fuera de la ventana, no)."""
    u, v = _grid_coordinates(points, grid)
    return _inside(np.floor(v).astype(np.int64), np.floor(u).astype(np.int64), grid)


def _crossings(start: np.ndarray, delta: np.ndarray, limit: int) -> tuple[np.ndarray, np.ndarray]:
    """Los cortes de cada segmento (de ``start`` a ``start + delta``, en unidades de celda) con las líneas enteras de la malla dentro de ``[0, limit]``: ``(segmento, t)``."""
    lo, hi = np.minimum(start, start + delta), np.maximum(start, start + delta)
    first = np.maximum(np.floor(lo) + 1.0, 0.0)
    last = np.minimum(np.ceil(hi) - 1.0, float(limit))
    count = np.maximum(last - first + 1.0, 0.0).astype(np.int64)
    owner = np.repeat(np.arange(start.size), count)
    offset = np.arange(owner.size, dtype=np.float64) - np.repeat((np.cumsum(count) - count).astype(np.float64), count)
    return owner, (first[owner] + offset - start[owner]) / delta[owner]


def line_cells(points: np.ndarray, grid: Grid) -> tuple[np.ndarray, np.ndarray]:
    """``(filas, columnas)`` de las celdas de la ventana que cruza la línea de ``points`` (absolutos, ``(k, 2)``): las que pisa con **longitud** (una que solo toca por una
    esquina no cuenta). Cada segmento se parte en las líneas de la malla y cada trozo cae en su celda; una línea exactamente sobre una línea de la malla cae en la celda de su
    lado sur y este (determinista). Los que quedan fuera de la ventana, no se dan."""
    u, v = _grid_coordinates(points, grid)
    au, av, du, dv = u[:-1], v[:-1], np.diff(u), np.diff(v)
    count = au.size
    xo, xt = _crossings(au, np.where(du == 0.0, 1.0, du), grid.ncols)
    yo, yt = _crossings(av, np.where(dv == 0.0, 1.0, dv), grid.nrows)
    keep_x, keep_y = du[xo] != 0.0, dv[yo] != 0.0
    edges = np.arange(count)
    owner = np.concatenate([edges, edges, xo[keep_x], yo[keep_y]])
    t = np.concatenate([np.zeros(count), np.ones(count), xt[keep_x], yt[keep_y]])
    order = np.lexsort((t, owner))
    owner, t = owner[order], t[order]
    same = np.flatnonzero((owner[1:] == owner[:-1]) & (t[1:] > t[:-1]))  # solo los trozos con longitud
    middle = 0.5 * (t[same] + t[same + 1])
    segment = owner[same]
    cu = au[segment] + middle * du[segment]
    cv = av[segment] + middle * dv[segment]
    rows, cols = _inside(np.floor(cv).astype(np.int64), np.floor(cu).astype(np.int64), grid)
    return rows, cols


def _mark_warning(job: PhasesJob, mark: PhaseMark, touched: np.ndarray, claim: np.ndarray, inside: np.ndarray, grid: Grid) -> PhaseFinding | None:
    """El aviso de una marca que no toma ninguna celda del recinto (nombrándola), o ``None``. La de la fase «resto» sin geometría no es un aviso: solo recibe lo que le toque."""
    if not mark.parts and mark.rest:
        return None
    if mark.parts and not (touched & inside).any():
        return PhaseFinding("res.phase_mark_outside", phase=mark.name, area_m2=0.0,
                            values={"mark": mark.name, "layer": job.layer, "value": format_number(0.0, 2)})
    if not (claim & inside).any():
        return PhaseFinding("res.phase_mark_empty", phase=mark.name,
                            values={"mark": mark.name, "layer": job.layer, "value": job.step_m})
    return None


# --- 4 · La extensión hasta el límite ------------------------------------------------------------------------------------------------


def _extend(owner: np.ndarray, inside: np.ndarray, extension: float, step: float) -> Generator[str, None, None]:
    """Da a las celdas del recinto sin dueño a ≤ ``extension`` del borde del recinto y de una celda con dueño la etiqueta de la más próxima (en su sitio)."""
    radius = extension / step + _RADIUS_TOLERANCE
    limit = radius * radius
    nearest = yield from _drain(nearest_value_steps(owner > LABEL_NONE, owner.astype(np.float64), step), "Extendiendo hasta el límite…")
    border = yield from _drain(nearest_value_steps(~inside, np.zeros(owner.shape), step), "Midiendo hasta el borde del recinto…")
    take = (inside & (owner == LABEL_NONE) & (nearest.cells2 >= 0) & (nearest.cells2 <= limit)
            & (border.cells2 >= 0) & (border.cells2 <= limit))
    owner[take] = nearest.value[take].astype(np.int32)
    yield "Extensión hecha"


# --- 5 · Lo no asignado --------------------------------------------------------------------------------------------------------------


def _unassigned(free: np.ndarray, grid: Grid) -> Generator[str, None, list[PhaseFinding]]:
    """Un hallazgo ``res.phase_unassigned`` por cada zona conexa de lo no asignado, con su área y su lugar (la celda de la zona más cercana a su centroide; a igual
    distancia, la primera por filas)."""
    labels = yield from _drain(label_components_steps(free), "Buscando lo que queda sin fase…")
    flat = labels.grid.ravel()
    cells = np.flatnonzero(flat)
    zone = flat[cells]
    row, col = np.divmod(cells, grid.ncols)
    sizes = labels.sizes.astype(np.float64)
    centre_row = np.bincount(zone, weights=row, minlength=labels.count + 1)[1:] / sizes
    centre_col = np.bincount(zone, weights=col, minlength=labels.count + 1)[1:] / sizes
    far = (row - centre_row[zone - 1]) ** 2 + (col - centre_col[zone - 1]) ** 2
    order = np.lexsort((cells, far, zone))
    first = np.unique(zone[order], return_index=True)[1]
    best = order[first]
    found: list[PhaseFinding] = []
    for index in range(labels.count):
        at = best[index]
        x = grid.west + (float(col[at]) + 0.5) * grid.dx
        y = grid.north - (float(row[at]) + 0.5) * grid.dy
        area = float(labels.sizes[index]) * grid.cell_area
        found.append(PhaseFinding("res.phase_unassigned", place=(x, y), area_m2=area,
                                  values={"value": format_number(area, 2), "place": place_text(x, y)}))
    yield "Lo no asignado, listado"
    return found


# --- 6 y 7 · Franjas contra el límite y restos ---------------------------------------------------------------------------------------


def _crop(mask: np.ndarray) -> tuple[slice, slice] | None:
    """La caja de las celdas de ``mask`` con una celda de margen por lado (recortada a la malla), o ``None`` si no hay ninguna."""
    rows = np.flatnonzero(mask.any(axis=1))
    if rows.size == 0:
        return None
    cols = np.flatnonzero(mask.any(axis=0))
    nrows, ncols = mask.shape
    return (slice(max(0, int(rows[0]) - 1), min(nrows, int(rows[-1]) + 2)), slice(max(0, int(cols[0]) - 1), min(ncols, int(cols[-1]) + 2)))


def _best_neighbours(zones: np.ndarray, owner: np.ndarray, own: int, phases: int, crop: tuple[slice, slice]) -> tuple[np.ndarray, np.ndarray]:
    """De cada zona de ``zones`` (``> 0``; las demás celdas, 0), ``(zona, fase)`` con la fase **vecina** (4-adyacente, distinta de ``own`` y con dueño) de más frontera común:
    las adyacencias de celda entre la zona y la fase; a igual frontera, la de menor etiqueta (la de menor orden: P-14). Las zonas sin vecina no salen."""
    zone, near = zones[crop], owner[crop]
    parts = []
    for a, b in ((zone[:-1], near[1:]), (zone[1:], near[:-1]), (zone[:, :-1], near[:, 1:]), (zone[:, 1:], near[:, :-1])):
        pick = (a > 0) & (b > 0) & (b != own)
        parts.append(a[pick].astype(np.int64) * (phases + 1) + b[pick])
    keys = np.concatenate(parts)
    if keys.size == 0:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    found, times = np.unique(keys, return_counts=True)
    which, label = np.divmod(found, phases + 1)
    order = np.lexsort((label, -times, which))
    which, label = which[order], label[order]
    first = np.concatenate(([True], which[1:] != which[:-1]))
    return which[first], label[first]


def _hand_over(owner: np.ndarray, zones: np.ndarray, count: int, chosen: tuple[np.ndarray, np.ndarray], crop: tuple[slice, slice]) -> np.ndarray:
    """Pasa en ``owner`` cada zona de ``chosen = (zona, fase)`` a su fase (solo dentro de ``crop``) y da la máscara de las celdas que cambiaron."""
    target = np.zeros(count + 1, np.int32)
    target[chosen[0]] = chosen[1]
    moved = np.zeros(owner.shape, dtype=bool)
    new = target[zones[crop]]
    pick = new > 0
    view = owner[crop]
    view[pick] = new[pick]
    moved[crop] = pick
    return moved


def settle_labels(owner: np.ndarray, inside: np.ndarray, step: float, min_width_m: float, min_area_m2: float,
                  phases: int) -> Generator[str, None, int]:
    """Los pasos 6 y 7 de A1 sobre ``owner`` (``int32``, 0 ninguna y ``1 … phases`` las fases por orden de prioridad; **se modifica en su sitio**): franjas contra el límite y
    restos, repetidos hasta que no cambia nada y como mucho :data:`MAX_PASSES` veces (véase el módulo). Una unidad de trabajo por cada ``yield`` (``assign_steps`` las agrupa en
    pasos). Devuelve las pasadas que cambiaron algo (0 si ya estaba)."""
    half = 0.5 * min_width_m
    opens = math.floor(half / step + _RADIUS_TOLERANCE) >= 1  # con menos de una celda de radio la apertura no cambia nada
    corner = _CORNER * half + _CORNER_CELLS * step
    cell_area = step * step
    small_limit = min_area_m2 * (1.0 - _AREA_TOLERANCE)
    smalls = small_limit > cell_area  # con menos de una celda de área mínima, ninguna componente es un resto
    border = inside & dilate_square(~inside, 1)
    frozen = np.zeros(owner.shape, dtype=bool)
    passes = 0
    for _ in range(MAX_PASSES):
        changed = False
        # 6 · Las franjas: lo que no sobrevive a la apertura, no es redondeo de una esquina y toca el borde, a la vecina con más frontera.
        for number in range(1, phases + 1 if opens else 1):
            mask = owner == number
            if not mask.any():
                continue
            kept = yield from _drain(opening_steps(mask, half, step), f"Franjas de la fase {number}…")
            lost = mask & ~kept & ~frozen
            if not kept.any() or not lost.any():
                continue
            near = yield from _drain(dilate_steps(kept, corner, step), f"Esquinas de la fase {number}…")
            lost &= ~near
            if not (lost & border).any():
                continue
            zones = yield from _drain(label_components_steps(lost), f"Zonas de la fase {number}…")
            touching = np.unique(zones.grid[lost & border])
            crop = _crop(lost)
            if crop is None:
                continue
            chosen = _best_neighbours(zones.grid, owner, number, phases, crop)
            keep = np.isin(chosen[0], touching)
            moved = _hand_over(owner, zones.grid, zones.count, (chosen[0][keep], chosen[1][keep]), crop)
            if moved.any():
                frozen |= moved
                changed = True
            yield f"Franjas de la fase {number}, hechas"
        # 7 · Los restos: las componentes menores que el área mínima, a la vecina con más frontera (la mayor de una fase no se mueve).
        for number in range(1, phases + 1 if smalls else 1):
            mask = owner == number
            if not mask.any():
                continue
            zones = yield from _drain(label_components_steps(mask), f"Restos de la fase {number}…")
            small = zones.sizes.astype(np.float64) * cell_area < small_limit
            if not small.any():
                continue
            if small.all():
                small[int(np.argmax(zones.sizes))] = False
                if not small.any():
                    continue
            picked = np.zeros(zones.count + 1, dtype=bool)
            picked[1:] = small
            only = np.where(picked[zones.grid], zones.grid, 0).astype(np.int32)
            crop = _crop(only > 0)
            if crop is None:
                continue
            moved = _hand_over(owner, only, zones.count, _best_neighbours(only, owner, number, phases, crop), crop)
            changed = changed or bool(moved.any())
            yield f"Restos de la fase {number}, hechos"
        if not changed:
            break
        passes += 1
    return passes


# --- 8 · Las astillas ----------------------------------------------------------------------------------------------------------------


def _sliver_place(cells: np.ndarray, grid: Grid) -> tuple[float, float]:
    """El centro de la celda de ``cells`` (índices planos, ascendentes) más cercana a su centroide; a igual distancia, la primera por filas."""
    row, col = np.divmod(cells, grid.ncols)
    far = (row - row.sum() / row.size) ** 2 + (col - col.sum() / col.size) ** 2
    at = int(np.lexsort((cells, far))[0])
    return grid.west + (float(col[at]) + 0.5) * grid.dx, grid.north - (float(row[at]) + 0.5) * grid.dy


def _sliver_width(cells: np.ndarray, grid: Grid) -> Generator[str, None, float]:
    """El ancho de una zona (m): el diámetro del mayor disco inscrito, ``(2d − 1)`` celdas con ``d`` la mayor distancia entre centros de una celda de la zona a la celda más
    próxima de fuera (exacto a ± una celda: P-4)."""
    row, col = np.divmod(cells, grid.ncols)
    r0, c0 = int(row.min()) - 1, int(col.min()) - 1
    box = np.zeros((int(row.max()) - r0 + 2, int(col.max()) - c0 + 2), dtype=bool)
    box[row - r0, col - c0] = True
    near = yield from _drain(nearest_value_steps(~box, np.zeros(box.shape), grid.dx), "Midiendo el ancho de una astilla…")
    return float((2.0 * math.sqrt(float(near.cells2[box].max())) - 1.0) * grid.dx)


def sliver_findings(owner: np.ndarray, specs: tuple[PhaseSpec, ...], grid: Grid, min_width_m: float,
                    min_area_m2: float) -> Generator[str, None, list[PhaseFinding]]:
    """El paso 8 de A1: un hallazgo ``res.phase_sliver`` por cada componente 4-conexa de una fase (``specs[k − 1]`` es la de la etiqueta ``k``) con área < ``min_area_m2`` o de
    la que no sobrevive ni una celda a la apertura de ``min_width_m / 2`` (su ancho es menor que el mínimo), con su fase, su área, su ancho y su lugar; por fase (en orden de
    prioridad) y, dentro de cada una, por la primera celda de la zona (por filas). No cambia ``owner``: una astilla no se asigna a otra fase."""
    half = 0.5 * min_width_m
    opens = math.floor(half / grid.dx + _RADIUS_TOLERANCE) >= 1
    small_limit = min_area_m2 * (1.0 - _AREA_TOLERANCE)
    found: list[PhaseFinding] = []
    for number, spec in enumerate(specs, start=1):
        mask = owner == number
        if not mask.any():
            continue
        zones = yield from _drain(label_components_steps(mask), f"Astillas de «{spec.name}»…")
        small = zones.sizes.astype(np.float64) * grid.cell_area < small_limit
        thin = np.zeros(zones.count, dtype=bool)
        if opens:
            kept = yield from _drain(opening_steps(mask, half, grid.dx), f"Anchos de «{spec.name}»…")
            thin = np.bincount(zones.grid[kept], minlength=zones.count + 1)[1:] == 0
        ids = np.flatnonzero(small | thin) + 1
        if ids.size == 0:
            continue
        flat = zones.grid.ravel()
        cells = np.flatnonzero(flat)
        order = np.argsort(flat[cells], kind="stable")
        cells, label = cells[order], flat[cells][order]
        for zone in ids:
            mine = cells[np.searchsorted(label, zone, "left"):np.searchsorted(label, zone, "right")]
            x, y = _sliver_place(mine, grid)
            width = yield from _sliver_width(mine, grid)
            area = float(mine.size) * grid.cell_area
            found.append(PhaseFinding("res.phase_sliver", phase=spec.name, place=(x, y), area_m2=area, width_m=width,
                                      values={"phase": spec.name, "value": format_number(area, 2), "width": format_number(width, 2),
                                              "place": place_text(x, y)}))
        yield f"Astillas de «{spec.name}», listadas"
    return found
