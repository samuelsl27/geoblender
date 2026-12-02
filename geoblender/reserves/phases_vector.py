# SPDX-License-Identifier: GPL-3.0-or-later
"""Vectorizar y recortar al recinto (spec 022, T07; HU-022-1; RF-022-01; plan 022 §5.4 A2 y §5.3.2; ADR-0034).

De las etiquetas por celda de las reglas (:class:`reserves.phases_model.Assignment`; T05 y T06) a los **polígonos de las fases** en coordenadas absolutas float64 (el cálculo es en
locales de la malla: metros desde su esquina suroeste, con los nodos como múltiplos exactos del paso):

1. **Extensión fuera del recinto.** Las celdas sin etiqueta a ≤ :data:`~reserves.phases_model.MARGIN_CELLS` celdas de una con etiqueta (entre centros) toman la de la más próxima
   (``design.grids.nearest_value_steps``; a igual distancia, la de menor etiqueta): así el recorte con el recinto no pierde superficie en las celdas que
   el borde del recinto parte (las de fracción < 0,5, que las reglas no asignan).
2. **El contorno por las aristas de la malla.** Cada arista entre dos celdas de etiqueta distinta es una arista dirigida **con la fase a su izquierda** para cada fase que toca
   (el exterior queda antihorario y los huecos, horarios). Los nodos son las esquinas de celda: un nodo común a tres etiquetas es **un solo punto**, el mismo para todas las
   fases. Un nodo por el que el contorno de **todas** las fases sigue recto (dos etiquetas y cuatro celdas repartidas por mitades) no es un vértice; uno por el que hay tres
   etiquetas, un giro o un cruce de cuatro aristas, sí (el vértice de una fase en la recta de otra se conserva para que las fronteras se emparejen, A3).
3. **Los anillos.** Cada arista continúa con la de su misma fase que sale de su extremo; en un nodo con dos salidas (dos celdas de la fase en diagonal) gana la que más gira a la
   izquierda, el anillo más ceñido: dos piezas que se tocan en un vértice quedan en dos anillos y un hueco que toca su exterior, aparte. Cada hueco va al exterior más pequeño que lo
   contiene (:func:`group_rings`).
4. **El recorte exacto con el recinto** (``gis.polygons.overlay``, «intersection»): solo los polígonos a cuyo contorno llegan las aristas del recinto; los que quedan enteros dentro
   se quedan como están y los que quedan enteros fuera se descartan. El borde exterior es el del recinto: ``Σ áreas = área(recinto)`` a ≤ 10⁻⁹ relativo (el redondeo es ≈ 10⁻¹⁶).
5. **El resultado** (:class:`~reserves.phases_model.Partition`): las fases por orden de prioridad con sus polígonos (cada uno, sus anillos con el exterior antihorario y los huecos
   horarios), su área y su perímetro **calculados de la geometría** (:func:`phase_metrics`) y, **como avisos** (``Partition.findings``, nunca un error: la partición existe), lo que no es
   como debería: la parte del recinto que ninguna celda alcanza (``res.phase_gap``: un recinto con una parte más estrecha que media celda y a más de tres celdas de cualquier fase) y un polígono
   que ``gis.polygons.problems`` no da por válido (``res.phase_invalid``: por ejemplo un hueco que toca su exterior en un vértice, con las celdas en diagonal).

**Por pasos y sin rastro** (§5.3.2): :func:`vectorize_steps` es un generador de ``Progress`` (``volumes.paced``) de ≤ 0,05 s por paso: una banda de filas, un grupo de aristas, un
polígono recortado, una fase comprobada; cerrarlo a mitad no deja nada (todo es local) y las entradas no se modifican. **Determinista**: mismas entradas, mismo resultado bit a bit
(ordenaciones totales, sin tiempos ni paralelismo). La simplificación y la topología son de T08 (``reserves.phases_topology``) y los vértices numerados, de T09 (:func:`number_vertices`).

**Los vértices numerados** (T09; A5; RF-022-07; D-10). :func:`numbered_rings` da, de cada anillo de cada fase, sus vértices **en sentido horario desde el más al norte** (a igual Y, el de menor X: el
exterior se invierte, los huecos ya son horarios) con su **número global y único**: el primero que aparece recorriendo las fases por ``(order, nombre)`` (no por su posición en la partición) y, dentro
de cada una, sus polígonos por **área descendente** (a igual área, por su vértice de partida) y de cada polígono su exterior primero y luego sus huecos por área descendente: no depende del orden en
que estén guardados. Un vértice es el mismo (el mismo número, en todas las fases que lo comparten) si cae en la misma clave de 1 mm (``gis.polygons.TOLERANCE_M``: la del grafo de T08). Las
coordenadas se quedan como están (absolutas, float64); :func:`number_vertices` da la partición con ``Phase.vertices`` rellenas y el área y el perímetro de cada fase **recalculados de su geometría**
(:func:`phase_metrics`), nunca copiados de un atributo.
"""

from __future__ import annotations

import math
from collections.abc import Generator, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..core.i18n import format_number
from ..core.project.model import Progress
from ..design.grids import nearest_value_steps
from ..gis.coverage import signed_area
from ..gis.grid import Grid
from ..gis.polygons import AREA_TOLERANCE_M2, TOLERANCE_M, chain, local_edges, overlay, problems, ray_counts
from .phases_model import (
    MARGIN_CELLS,
    Assignment,
    Partition,
    Phase,
    PhaseFinding,
    PhaseRules,
    VertexRow,
    place_text,
)
from .polygons import Polygon
from .volumes import STEP_BUDGET_S, paced

__all__ = [
    "BAND_ROWS",
    "NumberedRing",
    "group_rings",
    "number_vertices",
    "numbered_rings",
    "phase_metrics",
    "vectorize",
    "vectorize_steps",
]

BAND_ROWS = 128
"""Las filas de cada unidad de trabajo al buscar las aristas entre etiquetas."""
EDGES_PER_UNIT = 4000
"""Las aristas que se enlazan en anillos entre dos pasos."""
_PHASE = "vectorize"
_TOTAL = 8
_GAP_TOLERANCE = 1e-9
"""Σ áreas frente al área del recinto, relativo, por encima del cual se busca la parte que no cubre ninguna fase."""


# --- Lo público ---------------------------------------------------------------------------------------------------------------------


def vectorize_steps(assignment: Assignment, enclosure: Sequence[Polygon], *, rules: PhaseRules | None = None,
                    budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de A2 sobre ``assignment`` con el ``enclosure`` (los polígonos del recinto, absolutos y válidos, sin solaparse), de ``budget_s`` como mucho: el último ``Progress`` lleva la
    :class:`Partition` en ``result`` (con las ``rules`` dadas, si se dan, y el paso de la malla).

    Al llamar, sin calcular nada: ``ValueError`` si la asignación no se puede crear (``Assignment.creatable``: lo no asignado o una astilla, RF-022-01 y RF-022-03, se corrigen antes)
    o el recinto no son polígonos. Cerrar el generador a mitad no deja nada; las entradas no se modifican."""
    if not isinstance(assignment, Assignment):
        raise TypeError(f"la asignación es un Assignment, no {assignment!r}")
    parts = tuple(enclosure)
    if not parts or not all(isinstance(part, Polygon) for part in parts):
        raise ValueError("el recinto son uno o más polígonos")
    if not assignment.creatable:
        raise ValueError("no se vectoriza una asignación que no se puede crear: tiene un hallazgo que es un error")
    return _progress(_units(assignment, parts, rules if rules is not None else PhaseRules()), budget_s)


def vectorize(assignment: Assignment, enclosure: Sequence[Polygon], *, rules: PhaseRules | None = None) -> Partition:
    """:func:`vectorize_steps` de una vez: la :class:`Partition`."""
    last: Progress | None = None
    for last in vectorize_steps(assignment, enclosure, rules=rules):
        pass
    if last is None or not isinstance(last.result, Partition):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("el vectorizado no dio una partición")
    return last.result


def group_rings(rings: Sequence[np.ndarray]) -> list[tuple[np.ndarray, ...]]:
    """Los anillos ``rings`` (arrays ``(k, 2)`` en locales, abiertos; el exterior antihorario y los huecos horarios) agrupados en polígonos ``(exterior, *huecos)``: cada hueco va al
    exterior **más pequeño** que lo contiene (el punto medio de su primera arista, par-impar). Un anillo de área ≤ :data:`~gis.polygons.AREA_TOLERANCE_M2` se descarta; los polígonos
    salen en el orden de sus exteriores. ``RuntimeError`` si un hueco no está dentro de ningún exterior (un contorno mal formado)."""
    areas = [signed_area(ring) for ring in rings]
    outers = [k for k, area in enumerate(areas) if area > AREA_TOLERANCE_M2]
    holes = [k for k, area in enumerate(areas) if area < -AREA_TOLERANCE_M2]
    smallest_first = sorted(outers, key=lambda k: (areas[k], k))
    boxes = {k: (rings[k].min(axis=0), rings[k].max(axis=0)) for k in outers}
    owned: dict[int, list[int]] = {k: [] for k in outers}
    for hole in holes:
        probe = 0.5 * (rings[hole][0] + rings[hole][1])
        for outer in smallest_first:
            low, high = boxes[outer]
            if (probe >= low).all() and (probe <= high).all() and _contains(rings[outer], probe):
                owned[outer].append(hole)
                break
        else:
            raise RuntimeError("un hueco del contorno no está dentro de ningún exterior")
    return [(rings[k], *(rings[h] for h in owned[k])) for k in outers]


def phase_metrics(polygons: Sequence[Sequence[np.ndarray]]) -> tuple[float, float]:
    """El área y el perímetro (m² y m) de unos polígonos ``(exterior, *huecos)`` **de su geometría**: la suma con signo de las áreas de sus anillos (respecto a su primer vértice:
    con coordenadas absolutas de UTM no se pierde precisión) y la de las longitudes de sus aristas."""
    areas: list[float] = []
    lengths: list[float] = []
    for rings in polygons:
        for ring in rings:
            areas.append(signed_area(ring))
            lengths.append(float(np.hypot(*(np.roll(ring, -1, axis=0) - ring).T).sum()))
    return math.fsum(areas), math.fsum(lengths)


# --- Los vértices numerados (T09) ----------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class NumberedRing:
    """Un anillo con sus vértices numerados (RF-022-07): la ``phase``, su ``part`` (1, 2… por área descendente), su ``ring`` (0 el exterior; 1, 2… sus huecos), sus ``points``
    (``(k, 2)`` float64 absolutos, de solo lectura, en sentido horario desde el más al norte) y el ``numbers`` de cada uno (``int64``, de solo lectura, globales)."""

    phase: str
    part: int
    ring: int
    points: np.ndarray
    numbers: np.ndarray


def _open_ring(ring: np.ndarray) -> np.ndarray:
    points = np.asarray(ring, dtype=np.float64)[:, :2]
    if len(points) > 1 and np.array_equal(points[0], points[-1]):
        points = points[:-1]
    return points


def _clockwise_from_north(ring: np.ndarray) -> np.ndarray:
    """``ring`` (abierto) en sentido horario, empezando por su vértice más al norte (a igual Y, el de menor X)."""
    points = _open_ring(ring)
    if signed_area(points) > 0.0:
        points = points[::-1]
    start = int(np.lexsort((points[:, 0], -points[:, 1]))[0])
    return np.ascontiguousarray(np.roll(points, -start, axis=0))


def _read_only(array: np.ndarray) -> np.ndarray:
    array.flags.writeable = False
    return array


def _rank(points: np.ndarray) -> tuple[float, float, float]:
    """La clave para ordenar anillos: área descendente y, a igual área, su vértice de partida (el más al norte y, a igual Y, el de menor X)."""
    return (-abs(signed_area(points)), -float(points[0, 1]), float(points[0, 0]))


def numbered_rings(partition: Partition) -> tuple[NumberedRing, ...]:
    """Los anillos de todas las fases de ``partition`` con sus vértices numerados (véase el módulo): por ``(order, nombre)`` de fase, y de cada una, polígono por polígono con el exterior primero.
    Una fase sin geometría no da ningún anillo."""
    if not isinstance(partition, Partition):
        raise TypeError(f"la partición es un Partition, no {partition!r}")
    numbers: dict[tuple[int, int], int] = {}
    found: list[NumberedRing] = []
    for phase in sorted(partition.phases, key=lambda item: (item.spec.order, item.name)):
        polygons: list[tuple[tuple[float, float, float], list[np.ndarray]]] = []
        for rings in phase.polygons:
            ordered = [_clockwise_from_north(ring) for ring in rings]
            holes = sorted(ordered[1:], key=_rank)
            polygons.append((_rank(ordered[0]), [ordered[0], *holes]))
        for part, (_, rings_) in enumerate(sorted(polygons, key=lambda item: item[0]), start=1):
            for index, points in enumerate(rings_):
                keys = np.rint(points / TOLERANCE_M).astype(np.int64).tolist()
                labels = np.empty(len(keys), dtype=np.int64)
                for k, (kx, ky) in enumerate(keys):
                    labels[k] = numbers.setdefault((kx, ky), len(numbers) + 1)
                found.append(NumberedRing(phase.name, part, index, _read_only(points), _read_only(labels)))
    return tuple(found)


def number_vertices(partition: Partition) -> Partition:
    """La ``partition`` con sus vértices numerados (T09; A5): cada fase, con la misma geometría y el mismo orden de la partición, lleva en ``vertices`` sus :class:`VertexRow` (el número global, la
    fase, la posición 0, 1, 2… en la secuencia de la fase y X e Y absolutas float64) y su ``area_m2`` y su ``perimeter_m`` **recalculados de su geometría** (:func:`phase_metrics`): el valor que
    traiga la entrada no se lee. La entrada no cambia."""
    rows: dict[str, list[VertexRow]] = {phase.name: [] for phase in partition.phases}
    for ring in numbered_rings(partition):
        sequence = rows[ring.phase]
        for (x, y), number in zip(ring.points.tolist(), ring.numbers.tolist(), strict=True):
            sequence.append(VertexRow(int(number), ring.phase, len(sequence), float(x), float(y)))
    phases = []
    for phase in partition.phases:
        area, perimeter = phase_metrics(phase.polygons)
        phases.append(Phase(phase.spec, phase.polygons, area, perimeter, tuple(rows[phase.name])))
    return Partition(tuple(phases), partition.step_m, partition.rules, partition.gains, partition.findings)


# --- Los pasos ----------------------------------------------------------------------------------------------------------------------


def _progress(work: Generator[str, None, Partition], budget_s: float) -> Iterator[Progress]:
    """Las unidades de ``work`` (cada ``yield``, un mensaje) agrupadas en pasos de ``budget_s`` como mucho."""
    steps = paced(work, budget_s)
    done = 0
    try:
        while True:
            try:
                message = next(steps)
            except StopIteration as stop:
                result = stop.value
                break
            done += 1
            yield Progress(_PHASE, done, max(_TOTAL, done + 1), message)
    finally:
        steps.close()
    yield Progress(_PHASE, done + 1, done + 1, "Fases vectorizadas", result=result)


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
        raise RuntimeError("un paso del vectorizado no dio resultado")
    return last.result


def _units(assignment: Assignment, enclosure: tuple[Polygon, ...], rules: PhaseRules) -> Generator[str, None, Partition]:
    grid = assignment.grid
    corner = np.array([grid.west, grid.north - grid.nrows * grid.dy], dtype=np.float64)
    # 1 · Las etiquetas, extendidas fuera del recinto.
    yield "Extendiendo las fases fuera del recinto…"
    labels = yield from _extended(assignment)
    # 2 · Las aristas entre etiquetas distintas, por bandas de filas.
    padded = np.zeros((grid.nrows + 2, grid.ncols + 2), dtype=np.int32)
    padded[1:-1, 1:-1] = labels
    parts: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    for start in range(0, grid.nrows, BAND_ROWS):
        stop = min(grid.nrows, start + BAND_ROWS)
        parts.append(_band_edges(padded, start, stop, last=stop == grid.nrows))
        yield "Trazando las fronteras…"
    # 3 · Las aristas de cada etiqueta, enlazadas en anillos.
    rings_by_label = yield from _trace(parts, padded, grid)
    # 4 · Los polígonos de cada fase (huecos con su exterior).
    shapes: list[list[tuple[np.ndarray, ...]]] = []
    for number in range(1, len(assignment.specs) + 1):
        shapes.append(group_rings(rings_by_label.get(number, [])))
        yield f"Agrupando los anillos de «{assignment.specs[number - 1].name}»…"
    # 5 · El recorte exacto con el recinto, polígono a polígono.
    clipper = _Clipper(enclosure, corner)
    clipped: list[list[tuple[np.ndarray, ...]]] = []
    for spec, polygons in zip(assignment.specs, shapes, strict=True):
        kept: list[tuple[np.ndarray, ...]] = []
        for rings in polygons:
            kept.extend(clipper.clip(rings))
            yield f"Recortando «{spec.name}» con el recinto…"
        clipped.append(kept)
    # 6 · Las fases con su área y su perímetro, y lo que no es como debe.
    phases: list[Phase] = []
    findings: list[PhaseFinding] = []
    for spec, polygons in zip(assignment.specs, clipped, strict=True):
        area, perimeter = phase_metrics(polygons)
        absolute = tuple(tuple(ring + corner for ring in rings) for rings in polygons)
        phases.append(Phase(spec, absolute, area, perimeter))
        for problem in problems(list(absolute)):
            ring = absolute[problem.index][0]
            findings.append(PhaseFinding("res.phase_invalid", phase=spec.name, place=(float(ring[0, 0]), float(ring[0, 1])),
                                         values={"phase": spec.name, "value": problem.problem}))
        yield f"Comprobando «{spec.name}»…"
    findings.extend((yield from _gaps(clipper, phases, corner, grid)))
    return Partition(tuple(phases), assignment.step_m, rules, findings=tuple(findings))


def _extended(assignment: Assignment) -> Generator[str, None, np.ndarray]:
    """``labels`` más las celdas sin etiqueta a ≤ :data:`MARGIN_CELLS` celdas de una con ella, con la etiqueta de la más próxima (una copia: la entrada no se toca)."""
    labels = assignment.labels
    extended = labels.copy()
    if labels.any():
        nearest = yield from _drain(nearest_value_steps(labels > 0, labels.astype(np.float64), assignment.step_m), "Buscando la fase más próxima…")
        take = (labels == 0) & (nearest.cells2 >= 0) & (nearest.cells2 <= MARGIN_CELLS * MARGIN_CELLS)
        extended[take] = nearest.value[take].astype(np.int32)
    return extended


def _band_edges(padded: np.ndarray, start: int, stop: int, *, last: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Las aristas dirigidas (origen y destino como número de nodo y su etiqueta) con la fase a la izquierda de las filas ``start:stop``: las horizontales por encima de cada una
    (y por debajo de la última si ``last``) y las verticales a su izquierda y derecha. El nodo ``(i, j)`` es la esquina de la fila ``i`` (norte) y la columna ``j`` (oeste)."""
    ncols = padded.shape[1] - 2
    width = ncols + 1
    origins: list[np.ndarray] = []
    targets: list[np.ndarray] = []
    owners: list[np.ndarray] = []
    stop_h = stop + 1 if last else stop
    upper, lower = padded[start:stop_h, 1:-1], padded[start + 1:stop_h + 1, 1:-1]
    rows, cols = np.nonzero(upper != lower)
    rows = rows + start
    below, above = lower[rows - start, cols], upper[rows - start, cols]
    node = rows * width + cols
    for owner, keep, forward in ((below, below > 0, False), (above, above > 0, True)):
        a, b = node[keep], node[keep] + 1
        origins.append(a if forward else b)  # la de debajo, hacia el oeste; la de arriba, hacia el este
        targets.append(b if forward else a)
        owners.append(owner[keep])
    left, right = padded[start + 1:stop + 1, 0:-1], padded[start + 1:stop + 1, 1:]
    rows, cols = np.nonzero(left != right)
    rows = rows + start
    west, east = left[rows - start, cols], right[rows - start, cols]
    here = rows * width + cols
    south = here + width
    for owner, keep, up in ((west, west > 0, True), (east, east > 0, False)):
        origins.append(south[keep] if up else here[keep])  # la de la izquierda, hacia el norte; la de la derecha, hacia el sur
        targets.append(here[keep] if up else south[keep])
        owners.append(owner[keep])
    return np.concatenate(origins), np.concatenate(targets), np.concatenate(owners).astype(np.int64)


def _trace(parts: list[tuple[np.ndarray, np.ndarray, np.ndarray]], padded: np.ndarray,
           grid: Grid) -> Generator[str, None, dict[int, list[np.ndarray]]]:
    """Los anillos (arrays ``(k, 2)`` en locales) de cada etiqueta, a partir de sus aristas ``parts``."""
    frm = np.concatenate([part[0] for part in parts])
    to = np.concatenate([part[1] for part in parts])
    label = np.concatenate([part[2] for part in parts])
    order = np.lexsort((to, frm, label))
    frm, to, label = frm[order], to[order], label[order]
    total = len(frm)
    width = grid.ncols + 1
    nodes = (grid.nrows + 1) * width
    yield "Ordenando las aristas…"
    keys = label * nodes + frm
    wanted = label * nodes + to
    first = np.searchsorted(keys, wanted, side="left")
    last = np.searchsorted(keys, wanted, side="right")
    if total and (last - first < 1).any():
        raise RuntimeError("una frontera entre fases no está cerrada")
    successor = first.copy()
    forked = np.flatnonzero(last - first == 2)
    if forked.size:  # dos celdas de la fase en diagonal: gana el giro más a la izquierda (el anillo más ceñido)
        fi, fj = np.divmod(frm, width)
        ti, tj = np.divmod(to, width)
        dx, dy = tj - fj, -(ti - fi)  # la dirección de cada arista, con el norte hacia +y
        a, b = first[forked], first[forked] + 1
        turn_a = dx[forked] * dy[a] - dy[forked] * dx[a]
        turn_b = dx[forked] * dy[b] - dy[forked] * dx[b]
        successor[forked] = np.where(turn_b > turn_a, b, a)
    if forked.size and (last - first > 2).any():  # inalcanzable: una esquina de malla da como mucho dos salidas por fase
        raise RuntimeError("un nodo de la malla tiene más de dos salidas de una fase")
    yield "Enlazando las aristas…"
    # Los nodos por los que el contorno de todas las fases sigue recto no son vértices.
    tl, tr, bl, br = padded[:-1, :-1], padded[:-1, 1:], padded[1:, :-1], padded[1:, 1:]
    straight = (((tl == tr) & (bl == br) & (tl != bl)) | ((tl == bl) & (tr == br) & (tl != tr))).ravel()
    nxt = successor.tolist()
    seen = bytearray(total)
    found: dict[int, list[np.ndarray]] = {}
    pending = 0
    south = grid.nrows
    for begin in range(total):
        if seen[begin]:
            continue
        cycle: list[int] = []
        edge = begin
        while not seen[edge]:
            seen[edge] = 1
            cycle.append(edge)
            edge = nxt[edge]
        if edge != begin:  # inalcanzable: cada arista tiene una sola entrante
            raise RuntimeError("un contorno de fase no se cierra sobre sí mismo")
        ids = frm[np.asarray(cycle, dtype=np.int64)]
        ids = ids[~straight[ids]]
        if len(ids) < 3:
            continue
        ids = np.roll(ids, -int(np.argmin(ids)))  # empieza por su nodo menor: el mismo anillo siempre
        row, col = np.divmod(ids, width)
        ring = np.empty((len(ids), 2), dtype=np.float64)
        ring[:, 0] = col * grid.dx
        ring[:, 1] = (south - row) * grid.dy
        found.setdefault(int(label[begin]), []).append(ring)
        pending += len(cycle)
        if pending >= EDGES_PER_UNIT:
            pending = 0
            yield "Enlazando las aristas…"
    yield "Anillos enlazados"
    return found


# --- El recorte ---------------------------------------------------------------------------------------------------------------------


class _Clipper:
    """El recinto en locales de la esquina suroeste de la malla: recorta polígonos (``(exterior, *huecos)`` locales) con él."""

    def __init__(self, enclosure: tuple[Polygon, ...], corner: np.ndarray) -> None:
        self.enclosure = [part.rings for part in enclosure]
        self.corner = corner
        edges = np.concatenate([local_edges(rings, corner) for rings in self.enclosure])
        self.start, self.end = edges[:, 0], edges[:, 1]
        self.low = np.minimum(self.start, self.end) - TOLERANCE_M
        self.high = np.maximum(self.start, self.end) + TOLERANCE_M

    def area(self) -> float:
        """El área del recinto (m²): la unión de sus polígonos."""
        return float(overlay(self.enclosure, [], "union", origin=self.corner).area_m2)

    def touches(self, rings: tuple[np.ndarray, ...]) -> bool:
        """Si alguna arista del recinto llega a la caja del polígono."""
        low, high = rings[0].min(axis=0), rings[0].max(axis=0)
        return bool(((self.low <= high) & (self.high >= low)).all(axis=1).any())

    def inside(self, point: np.ndarray) -> bool:
        return bool(ray_counts(point[None, :], self.start, self.end)[0, 0] % 2 == 1)

    def clip(self, rings: tuple[np.ndarray, ...]) -> list[tuple[np.ndarray, ...]]:
        """``rings ∩ recinto`` como polígonos ``(exterior, *huecos)``: entero dentro, tal cual; entero fuera, nada; si no, el recorte exacto."""
        if not self.touches(rings):
            return [rings] if self.inside(rings[0][0]) else []
        region = overlay([[ring + self.corner for ring in rings]], self.enclosure, "intersection", origin=self.corner)
        return group_rings(chain(region.edges_local))

    def uncovered(self, polygons: list[tuple[np.ndarray, ...]]) -> Any:
        """La ``Region`` del recinto menos esos polígonos (locales)."""
        return overlay(self.enclosure, [[ring + self.corner for ring in rings] for rings in polygons], "difference", origin=self.corner)


def _gaps(clipper: _Clipper, phases: list[Phase], corner: np.ndarray, grid: Grid) -> Generator[str, None, list[PhaseFinding]]:
    """Un hallazgo ``res.phase_gap`` por cada parte del recinto que ninguna fase cubre (con Σ áreas = el recinto, ninguno)."""
    yield "Comprobando que las fases cubren el recinto…"
    wanted = clipper.area()
    total = math.fsum(phase.area_m2 or 0.0 for phase in phases)
    if abs(total - wanted) <= max(_GAP_TOLERANCE * wanted, AREA_TOLERANCE_M2):
        return []
    polygons = [tuple(ring - corner for ring in rings) for phase in phases for rings in phase.polygons]
    region = clipper.uncovered(polygons)
    yield "Buscando lo que no cubre ninguna fase…"
    margin = MARGIN_CELLS * grid.dx
    found: list[PhaseFinding] = []
    for part in region.parts:
        x, y = part.centroid
        near = [phase.name for phase in phases
                if any((ring.min(axis=0) - margin <= (x, y)).all() and (ring.max(axis=0) + margin >= (x, y)).all() for rings in phase.polygons for ring in rings[:1])]
        names = ", ".join(f"«{name}»" for name in (near or [phase.name for phase in phases]))
        found.append(PhaseFinding("res.phase_gap", place=(x, y), area_m2=part.area_m2,
                                  values={"value": format_number(part.area_m2, 2), "place": place_text(x, y), "phases": names}))
    return found


def _contains(ring: np.ndarray, point: np.ndarray) -> bool:
    """Si ``point`` está dentro del anillo ``ring`` (par-impar, un rayo hacia +X)."""
    return bool(ray_counts(point[None, :], ring, np.roll(ring, -1, axis=0))[0, 0] % 2 == 1)
