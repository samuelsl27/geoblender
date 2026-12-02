# SPDX-License-Identifier: GPL-3.0-or-later
"""Comprobar y reparar una capa de fases dibujada fuera (spec 022, T10; HU-022-1; RF-022-04 y RF-022-05; plan 022 §5.4 A6; CE-022-02; ADR-0034).

Una capa de fases que viene de QGIS o de un CAD (**la capa dibujada**: :class:`DrawnPhase`, con el campo de área si lo trae) puede tener huecos entre fases, solapes, partes fuera del recinto, polígonos
que no son válidos, astillas y un campo de área desfasado de su geometría. Todo es **en vectores**: la capa no pasa por la malla, así que la
geometría que dibujó la persona **no se cuantiza**.

**Comprobar** (:func:`check`, :func:`check_steps`; RF-022-04). Da hallazgos (:class:`~reserves.phases_model.PhaseFinding`) y **nunca cambia la capa**, por este orden:

1. ``res.phase_invalid``: cada polígono que ``gis.polygons.problems`` no da por válido (se corta a sí mismo, sin área, un hueco fuera de su contorno) y dos polígonos de una misma fase que se solapan.
2. ``res.phase_overlap``: cada **solape** entre dos fases (cada parte, con su área en m², su lugar y las dos fases: ``phase`` es la de menor orden). Los pares los da ``problem_steps``; cada parte, el
   ``overlay`` «intersection» de las dos fases.
3. ``res.phase_gap``: cada **hueco**, entre fases o con el recinto: el ``overlay`` «difference» del recinto menos la unión de las fases, con su área, su lugar y las fases vecinas (las que más frontera
   común tienen con él, con las aristas del hueco que coinciden con las suyas). **Sin falsos huecos**: ``overlay`` da a veces huecos que no lo son con los pinzamientos (dos celdas en diagonal: 2 a 66 m²,
   hallazgo de T08), así que cada candidato se **contrasta con otra manera**: se toma un punto estrictamente dentro de él (el centroide, o el punto medio del tramo más ancho de una franja horizontal a
   media altura si el centroide cae fuera) y se cuenta en cuántas fases cae por par-impar de un rayo (``ray_counts``, que no usa ``overlay``): si cae en alguna, no es un hueco y no se da. Los que
   miden ``tol_m2`` o menos (``res.phases.report_tol_m2``, 0,01 m², D-6) tampoco. Con un polígono no válido en la capa **no se buscan huecos**: la unión de las fases no está definida; se repara primero.
4. ``res.phase_outside_enclosure``: lo que **sale del recinto** (``overlay`` «difference» de cada fase menos el recinto).
5. ``res.phase_sliver``: cada **astilla**, un polígono de una fase de área < ``min_area_m2`` (exacta, de la geometría) o de ancho < ``min_width_m`` (la máscara de su polígono a paso ``step_m``, a
   fracción ≥ 0,5, sin ninguna celda tras la apertura de ``min_width_m/2``, como las reglas de T06; el ancho es el de T06 ``(2d − 1)`` celdas), solo si las reglas lo traen. Sin ``step_m`` no hay ancho
   por erosión y el ancho que se da es el medio (``2·área/perímetro``).
6. ``res.phase_area_stale``: si la capa trae campo de área (``area_field``, su nombre), cada fase cuyo valor difiera del área de su geometría en más de ``tol_m2``: con el valor del campo (``value``),
   el de la geometría (``actual``; ``area_m2``) y la diferencia (``difference``). **El informe usa la geometría, nunca el campo.**

Un hallazgo que es un error (``res.phase_sliver``: :attr:`PhaseFinding.blocking`) no impide **comprobar**; sí que se cree una partición con él (:func:`repair` lo rechaza).

**Reparar** (:func:`repair`, :func:`repair_steps`; RF-022-05). Da una :class:`~reserves.phases_model.Partition` **nueva** y la capa de entrada no cambia (sus arrays son de solo lectura). Con las
fases por **orden de prioridad** ``(order, nombre)`` (P-14: el desempate se fija):

1. **Lo que sale del recinto se recorta** (``overlay`` «intersection»).
2. **Un solape pasa a la fase de menor orden**: a la otra se le resta (``overlay`` «difference»).
3. **Un hueco pasa a la vecina con más frontera común** (la suma de las longitudes de las aristas del hueco que coinciden con el anillo de cada fase, con ``box_pairs`` y ``segment_distance``; un
   hueco rodeado por una fase en tres de sus lados es de esa fase); con la misma longitud, la de menor orden. Un hueco sin ninguna vecina va a la fase con el papel «resto» y, sin ella, es un error
   (``res.phase_unassigned``): no se crea la partición. Se unen con ``overlay`` «union».
4. **Restos y astillas** (solo si las reglas traen ``min_area_m2`` o ``min_width_m``; vectores, hasta :data:`MAX_PASSES` pasadas como la malla de T06): un polígono de una fase menor que el área mínima
   o más estrecho que el ancho mínimo pasa a la vecina con más frontera común; una fase **no pierde su última parte**: la mayor se queda, y si es una astilla sin otra vecina, es un error
   (``res.phase_sliver``).
5. **Soldar** (:func:`weld`): los vértices a ≤ 1 mm (``gis.polygons.TOLERANCE_M``) de otro pasan a ser **el mismo punto exacto** (el primero que aparece, en orden de fase) y el vértice de una fase
   que cae en la arista de otra se **inserta** en ella (el propio vértice, no su proyección, como ``overlay``): así las fronteras comunes se emparejan arista a arista (``build_topology`` de T08).
6. **El informe** (:class:`~reserves.phases_model.PhaseGain`): el área que gana o pierde cada fase (de la geometría dibujada a la reparada, m² y %).

**La geometría dibujada se conserva**: un polígono al que ninguna operación toca queda **tal cual** (sus vértices, con los mismos bits; solo se orienta, el exterior antihorario y los huecos horarios,
como el resto de las particiones, y se le añaden los vértices de las fases vecinas que caen en sus aristas), y los de uno que sí se toca (recorte, resta o unión) son los suyos más los cruces. El único cambio
de un vértice es soldar los que están a ≤ 1 mm de otro de otra fase. La salida pasa por ``build_topology`` (que se lanza al final: un ``ValueError`` si no lo cumple) y su Σ áreas es el recinto
(≤ 10⁻⁹ relativo).

**Por pasos y sin rastro** (§5.3.2): :func:`check_steps` y :func:`repair_steps` son generadores de ``Progress`` (``volumes.paced``) de ≤ 0,05 s por paso (un paso no parte una sola operación de
``overlay``); cerrarlos a mitad no deja nada (todo es local) y las entradas no se modifican. **Determinista**: mismas entradas, mismo resultado bit a bit (ordenaciones totales, sin tiempos).
"""

from __future__ import annotations

import math
from collections.abc import Generator, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..core.georef import Window
from ..core.i18n import format_number
from ..core.project.model import Progress
from ..design.morphology import opening
from ..gis.coverage import band_coverage, polygon_edges, signed_area
from ..gis.grid import Grid, aligned_grid
from ..gis.polygons import (
    AREA_TOLERANCE_M2,
    TOLERANCE_M,
    box_pairs,
    chain,
    following,
    overlay,
    problem_steps,
    ray_counts,
    segment_distance,
    splice,
)
from .messages import ResError
from .phases_model import Partition, Phase, PhaseFinding, PhaseGain, PhaseRules, PhaseSpec, place_text
from .phases_rules import sliver_findings
from .phases_topology import topology_steps
from .phases_vector import group_rings, phase_metrics
from .polygons import Polygon
from .volumes import STEP_BUDGET_S, paced

__all__ = [
    "MAX_PASSES",
    "DrawnPhase",
    "check",
    "check_steps",
    "repair",
    "repair_steps",
    "weld",
]

MAX_PASSES = 5
"""Las pasadas de restos y astillas (como ``phases_rules.MAX_PASSES``): hasta que no cambia nada."""
AREA_RELATIVE = 1e-9
"""Σ áreas de la reparación frente al recinto, relativo; también «el área no cambió» al recortar o restar."""
VERTICES_PER_UNIT = 20000
"""Los vértices que se sueldan entre dos pasos."""
_BAND_ROWS = 128
_MASK_FRACTION = 0.5
_TIE = 1e-12
_AREA_TOLERANCE = 1e-12
_RADIUS_TOLERANCE = 1e-9
_NO_NEIGHBOURS = "—"

Rings = tuple[np.ndarray, ...]
"""Los anillos absolutos de un polígono: el primero, el exterior; los demás, sus huecos."""


# --- Lo que entra --------------------------------------------------------------------------------------------------------------------


def _ring(value: object, what: str) -> np.ndarray:
    """``value`` como anillo abierto ``(k, 2)`` float64 finito (una copia **de solo lectura**: la capa dibujada nunca se modifica), de al menos tres vértices."""
    found = np.array(value, dtype=np.float64)
    if found.ndim != 2 or found.shape[1] < 2:
        raise ValueError(f"{what}: un anillo es un array (k, 2), no una forma {found.shape}")
    found = np.ascontiguousarray(found[:, :2])
    if len(found) > 1 and np.array_equal(found[0], found[-1]):
        found = np.ascontiguousarray(found[:-1])
    if len(found) < 3:
        raise ValueError(f"{what}: un anillo tiene al menos tres vértices, no {len(found)}")
    if not np.isfinite(found).all():
        raise ValueError(f"{what} tiene coordenadas no finitas")
    found.flags.writeable = False
    return found


@dataclass(frozen=True, slots=True, eq=False)
class DrawnPhase:
    """Una fase de la capa dibujada: su ``spec`` (nombre, orden —la prioridad: gana el menor—, papel, cuenta y resto), sus ``polygons`` (cada uno, sus anillos ABSOLUTOS float64: el primero, el exterior, y
    los demás, sus huecos, **en cualquier sentido y cerrados o no**; se copian **de solo lectura**: la capa se lee y no se modifica) y ``area_field_m2``, el valor del campo de área de la capa si lo
    trae (``None`` si no)."""

    spec: PhaseSpec
    polygons: tuple[tuple[np.ndarray, ...], ...]
    area_field_m2: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.spec, PhaseSpec):
            raise TypeError(f"la especificación de una fase es un PhaseSpec, no {self.spec!r}")
        polygons = tuple(tuple(_ring(ring, f"la fase «{self.spec.name}»") for ring in rings) for rings in self.polygons)
        if not polygons or any(not rings for rings in polygons):
            raise ValueError(f"la fase «{self.spec.name}» no tiene geometría")
        object.__setattr__(self, "polygons", polygons)
        if self.area_field_m2 is not None:
            if isinstance(self.area_field_m2, bool) or not isinstance(self.area_field_m2, (int, float, np.floating)):
                raise TypeError(f"el campo de área de una fase es un número real, no {self.area_field_m2!r}")
            if not math.isfinite(float(self.area_field_m2)):
                raise ValueError(f"el campo de área de la fase «{self.spec.name}» no es finito")
            object.__setattr__(self, "area_field_m2", float(self.area_field_m2))

    @property
    def name(self) -> str:
        """El nombre de la fase."""
        return self.spec.name


@dataclass(slots=True)
class _State:
    """La capa preparada: las fases **por orden de prioridad**, sus polígonos orientados (el exterior antihorario y los huecos horarios; los anillos son los de la capa, o vistas invertidas de ellos),
    el recinto y el origen entero de las cuentas locales."""

    phases: tuple[DrawnPhase, ...]
    polys: list[list[Rings]]
    enclosure: tuple[Rings, ...]
    origin: np.ndarray


def _orient(rings: Rings) -> Rings:
    out = []
    for number, ring in enumerate(rings):
        area = signed_area(ring)
        out.append(ring[::-1] if (area < 0.0 if number == 0 else area > 0.0) else ring)
    return tuple(out)


def _prepare(layer: Sequence[DrawnPhase], enclosure: Sequence[Polygon]) -> _State:
    phases = tuple(layer)
    for phase in phases:
        if not isinstance(phase, DrawnPhase):
            raise TypeError(f"una fase de la capa es un DrawnPhase, no {phase!r}")
    if not phases:
        raise ValueError("la capa de fases no tiene ninguna fase")
    parts = tuple(enclosure)
    if not parts or not all(isinstance(part, Polygon) for part in parts):
        raise ValueError("el recinto son uno o más polígonos")
    seen: set[str] = set()
    for phase in phases:
        if phase.name in seen:
            raise ResError("res.phase_name_duplicate", obj="Capa de fases", field="name", value=phase.name)
        seen.add(phase.name)
    ordered = tuple(sorted(phases, key=lambda item: (item.spec.order, item.name)))
    polys = [[_orient(rings) for rings in phase.polygons] for phase in ordered]
    rings_e = tuple(tuple(_ring(ring, "el recinto") for ring in part.rings) for part in parts)
    points = np.concatenate([ring for rings in (*_flat(polys), *rings_e) for ring in rings])
    origin = np.floor(points.min(axis=0))
    return _State(ordered, polys, rings_e, origin)


def _flat(polys: Sequence[Sequence[Rings]]) -> Iterator[Rings]:
    """Todos los polígonos de todas las fases, en orden."""
    for rings_list in polys:
        yield from rings_list


def _need_step(rules: PhaseRules | None, code: str) -> None:
    if rules is not None and rules.min_width_m is not None:
        rules.require(code, "step_m")


# --- Los pasos -----------------------------------------------------------------------------------------------------------------------


def _progress(work: Generator[str, None, Any], budget_s: float, phase: str, done_message: str) -> Iterator[Progress]:
    """Las unidades de ``work`` (cada ``yield``, un mensaje) agrupadas en pasos de ``budget_s`` como mucho; el último ``Progress`` lleva el resultado."""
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
            yield Progress(phase, done, max(8, done + 1), message)
    finally:
        steps.close()
    yield Progress(phase, done + 1, done + 1, done_message, result=result)


def _run(steps: Any, message: str) -> Generator[str, None, Any]:
    """Los pasos de un generador de otro módulo (``problem_steps``, ``sliver_findings``…) como unidades de trabajo; devuelve su resultado."""
    try:
        while True:
            try:
                next(steps)
            except StopIteration as stop:
                return stop.value
            yield message
    finally:
        steps.close()


def _drain_progress(steps: Iterator[Progress], message: str) -> Generator[str, None, Any]:
    last: Progress | None = None
    try:
        for last in steps:
            yield message
    finally:
        close = getattr(steps, "close", None)
        if close is not None:
            close()
    if last is None:  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("un paso de la reparación no dio resultado")
    return last.result


# --- La geometría de apoyo ----------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Piece:
    """Una parte de una región de ``overlay``: sus anillos (**absolutos**), su área (m²) y su lugar (X, Y absolutas: dentro de ella)."""

    rings: Rings
    area_m2: float
    place: tuple[float, float]


def _moments(rings: Rings, origin: np.ndarray) -> tuple[float, float, float]:
    """(área con signo, momento en X, momento en Y) de un polígono en locales de ``origin`` (los huecos, horarios, restan)."""
    area = mx = my = 0.0
    for ring in rings:
        local = ring - origin
        x, y = local[:, 0], local[:, 1]
        xn, yn = np.roll(x, -1), np.roll(y, -1)
        cross = x * yn - xn * y
        area += 0.5 * math.fsum(cross.tolist())
        mx += math.fsum(((x + xn) * cross).tolist()) / 6.0
        my += math.fsum(((y + yn) * cross).tolist()) / 6.0
    return area, mx, my


def _interior_point(rings: Rings) -> tuple[float, float]:
    """Un punto **estrictamente dentro** del polígono: el punto medio del tramo más ancho de la franja horizontal a media altura (entre las dos Y de vértice del medio)."""
    ys = np.unique(np.concatenate([ring[:, 1] for ring in rings]))
    if len(ys) < 2:
        return float(rings[0][0, 0]), float(rings[0][0, 1])
    k = len(ys) // 2
    y = 0.5 * (float(ys[k - 1]) + float(ys[k]))
    xs: list[np.ndarray] = []
    for ring in rings:
        a, b = ring, np.roll(ring, -1, axis=0)
        span = (a[:, 1] > y) != (b[:, 1] > y)
        xs.append(a[span, 0] + (y - a[span, 1]) * (b[span, 0] - a[span, 0]) / (b[span, 1] - a[span, 1]))
    found = np.sort(np.concatenate(xs))
    widths = found[1::2] - found[0::2]
    widest = int(np.argmax(widths))
    return 0.5 * (float(found[2 * widest]) + float(found[2 * widest + 1])), y


def _inside(point: tuple[float, float], rings: Rings) -> bool:
    """Si ``point`` está dentro del polígono (par-impar de un rayo hacia +X; los huecos cuentan)."""
    start = np.concatenate(rings)
    end = np.concatenate([np.roll(ring, -1, axis=0) for ring in rings])
    return bool(ray_counts(np.array([point], dtype=np.float64), start, end)[0, 0] % 2 == 1)


def _place(rings: Rings, origin: np.ndarray) -> tuple[float, float]:
    """El lugar de un polígono: su centroide si cae dentro y, si no, un punto interior (``X, Y`` absolutas)."""
    area, mx, my = _moments(rings, origin)
    if area > 0.0:
        centroid = (float(origin[0] + mx / area), float(origin[1] + my / area))
        if _inside(centroid, rings):
            return centroid
    return _interior_point(rings)


def _pieces(region_edges: np.ndarray, origin: np.ndarray) -> list[_Piece]:
    """Las partes de una región de ``overlay`` (sus aristas relativas a ``origin``): absolutas, de mayor a menor área y, a igual área, por su lugar."""
    found = []
    for rings in group_rings(chain(region_edges)):
        absolute = tuple(ring + origin for ring in rings)
        area, _ = phase_metrics([absolute])
        found.append(_Piece(absolute, area, _place(absolute, origin)))
    return sorted(found, key=lambda piece: (-piece.area_m2, piece.place))


def _edge_arrays(rings_list: Sequence[Rings], origin: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    starts, ends = [], []
    for rings in rings_list:
        for ring in rings:
            local = ring - origin
            starts.append(local)
            ends.append(np.roll(local, -1, axis=0))
    if not starts:
        return np.zeros((0, 2)), np.zeros((0, 2))
    return np.concatenate(starts), np.concatenate(ends)


class _Boundary:
    """Las aristas de todas las fases (locales) con su fase: mide fronteras comunes y cuenta en cuántas fases cae un punto."""

    def __init__(self, polys: Sequence[Sequence[Rings]], origin: np.ndarray) -> None:
        self.origin = origin
        self.phases = len(polys)
        starts, ends, owner = [], [], []
        for number, rings_list in enumerate(polys):
            start, end = _edge_arrays(rings_list, origin)
            starts.append(start)
            ends.append(end)
            owner.append(np.full(len(start), number, dtype=np.int64))
        self.start = np.concatenate(starts) if starts else np.zeros((0, 2))
        self.end = np.concatenate(ends) if ends else np.zeros((0, 2))
        self.owner = np.concatenate(owner) if owner else np.zeros(0, dtype=np.int64)
        self.boxes = np.concatenate([np.minimum(self.start, self.end) - TOLERANCE_M, np.maximum(self.start, self.end) + TOLERANCE_M], axis=1)

    def shared(self, rings: Rings, skip: int | None = None) -> dict[int, float]:
        """La longitud (m) de las aristas de ``rings`` (absolutas) que coinciden con las de cada fase (a ≤ 1 mm sus dos extremos y su punto medio), por número de fase; sin las de ``skip``."""
        if not len(self.start):
            return {}
        a = np.concatenate([ring - self.origin for ring in rings])
        b = np.concatenate([np.roll(ring - self.origin, -1, axis=0) for ring in rings])
        boxes = np.concatenate([np.minimum(a, b) - TOLERANCE_M, np.maximum(a, b) + TOLERANCE_M], axis=1)
        mine, theirs = box_pairs(boxes, self.boxes)
        if not mine.size:
            return {}
        segment = np.stack([self.start[theirs], self.end[theirs]], axis=1)
        ok = np.ones(len(mine), dtype=bool)
        for points in (a[mine], b[mine], 0.5 * (a[mine] + b[mine])):
            ok &= segment_distance(np.stack([points, points], axis=1), segment) <= TOLERANCE_M
        lengths = np.hypot(*(b[mine] - a[mine]).T)
        found: dict[int, float] = {}
        for number in np.unique(self.owner[theirs[ok]]).tolist():
            if number != skip:
                found[int(number)] = math.fsum(lengths[ok][self.owner[theirs[ok]] == number].tolist())
        return found

    def covering(self, point: tuple[float, float]) -> np.ndarray:
        """En cuántas fases está ``point`` (par-impar, ``ray_counts``): 0 si no está en ninguna."""
        local = np.array([[point[0] - self.origin[0], point[1] - self.origin[1]]], dtype=np.float64)
        return ray_counts(local, self.start, self.end, self.owner, self.phases)[0] % 2


def _neighbours(shared: dict[int, float]) -> list[int]:
    """Las fases vecinas, de más a menos frontera común y, a igual longitud, por orden de prioridad (su número: P-14)."""
    return sorted(shared, key=lambda number: (-shared[number], number))


def _region_edges(first: Sequence[Rings], second: Sequence[Rings], op: str, origin: np.ndarray) -> np.ndarray:
    """Las aristas de ``overlay(first, second, op)`` relativas a ``origin`` (una región vacía, ``(0, 2, 2)``)."""
    return overlay([list(rings) for rings in first], [list(rings) for rings in second], op, origin=origin).edges_local


def _polygons_of(region_edges: np.ndarray, origin: np.ndarray) -> list[Rings]:
    """Los polígonos ``(exterior, *huecos)`` absolutos de las aristas de una región."""
    return [tuple(ring + origin for ring in rings) for rings in group_rings(chain(region_edges))]


def _area_of(polygons: Sequence[Rings]) -> float:
    return phase_metrics(polygons)[0]


def _slender_width(rings: Rings) -> float:
    """El ancho medio de un polígono (``2·área/perímetro``): el que se da si no hay paso de malla."""
    area, perimeter = phase_metrics([rings])
    return 2.0 * area / perimeter if perimeter > 0.0 else 0.0


def _mask_of(rings: Rings, step: float) -> tuple[np.ndarray, Grid]:
    """La máscara de un polígono en su propia malla (la caja más dos celdas por lado, alineada a ``step``): las celdas con ≥ 0,5 de su área dentro."""
    points = np.concatenate(rings)
    low, high = points.min(axis=0), points.max(axis=0)
    margin = 2.0 * step
    grid = aligned_grid(Window(float(low[0] - margin), float(low[1] - margin), float(high[0] + margin), float(high[1] + margin)), step)
    edges = polygon_edges(rings, grid)
    mask = np.zeros(grid.shape, dtype=bool)
    for start in range(0, grid.nrows, _BAND_ROWS):
        cells = band_coverage(edges, grid, slice(start, min(grid.nrows, start + _BAND_ROWS)))
        mask[cells.rows, cells.cols] = cells.fraction >= _MASK_FRACTION - _TIE
    return mask, grid


# --- Las astillas (vectores) ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Sliver:
    """Un polígono de una fase que es una astilla: ``phase`` y ``polygon`` (posiciones), su ``area_m2``, su ``width_m`` y su ``place``."""

    phase: int
    polygon: int
    area_m2: float
    width_m: float
    place: tuple[float, float]


def _slivers(state: _State, polys: Sequence[Sequence[Rings]], rules: PhaseRules | None) -> Generator[str, None, list[_Sliver]]:
    """Los polígonos de ``polys`` (en el orden de las fases de ``state``) que son una astilla según ``rules`` (``min_area_m2`` y ``min_width_m``)."""
    if rules is None or (rules.min_area_m2 is None and rules.min_width_m is None):
        return []
    step = rules.step_m
    found: list[_Sliver] = []
    for number, rings_list in enumerate(polys):
        for index, rings in enumerate(rings_list):
            area, _ = phase_metrics([rings])
            small = rules.min_area_m2 is not None and area < rules.min_area_m2 * (1.0 - _AREA_TOLERANCE)
            thin = False
            width = _slender_width(rings)
            if step is not None and (small or rules.min_width_m is not None):
                mask, grid = _mask_of(rings, step)
                yield f"Midiendo el ancho de un polígono de «{state.phases[number].name}»…"
                if rules.min_width_m is not None:
                    half = 0.5 * rules.min_width_m
                    if math.floor(half / step + _RADIUS_TOLERANCE) >= 1:
                        thin = not (mask.any() and bool(opening(mask, half, step).any()))
                if (small or thin) and mask.any():
                    wide = yield from _run(sliver_findings(mask.astype(np.int32), (state.phases[number].spec,), grid, rules.min_width_m or 0.0, math.inf),
                                           f"Midiendo el ancho de «{state.phases[number].name}»…")
                    widths = [finding.width_m for finding in wide if finding.width_m is not None]
                    if widths:
                        width = max(widths)
            if small or thin:
                found.append(_Sliver(number, index, area, width, _place(rings, state.origin)))
            yield f"Astillas de «{state.phases[number].name}»…"
    return found


def _sliver_finding(name: str, sliver: _Sliver) -> PhaseFinding:
    x, y = sliver.place
    return PhaseFinding("res.phase_sliver", phase=name, place=sliver.place, area_m2=sliver.area_m2, width_m=sliver.width_m,
                        values={"phase": name, "value": format_number(sliver.area_m2, 2), "width": format_number(sliver.width_m, 2), "place": place_text(x, y)})


# --- Comprobar -----------------------------------------------------------------------------------------------------------------------


def check_steps(layer: Sequence[DrawnPhase], enclosure: Sequence[Polygon], *, area_field: str | None = None, tol_m2: float, rules: PhaseRules | None = None,
                budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de :func:`check` de ``budget_s`` como mucho: el último ``Progress`` lleva en ``result`` la tupla de hallazgos.

    Al llamar, sin calcular nada: ``TypeError`` o ``ValueError`` si la capa o el recinto no son lo que se espera, ``res.phase_name_duplicate`` si dos fases se llaman igual y ``res.phase_param_missing``
    si ``rules`` trae ``min_width_m`` y no ``step_m``. Cerrar el generador a mitad no deja nada; la capa no se modifica."""
    if isinstance(tol_m2, bool) or not isinstance(tol_m2, (int, float)) or not math.isfinite(float(tol_m2)) or tol_m2 < 0.0:
        raise ValueError(f"el umbral para dar un hallazgo es un área en m² mayor o igual que 0, no {tol_m2!r}")
    state = _prepare(layer, enclosure)
    _need_step(rules, "capa")
    return _progress(_check_units(state, area_field, float(tol_m2), rules), budget_s, "phases_check", "Fases comprobadas")


def check(layer: Sequence[DrawnPhase], enclosure: Sequence[Polygon], *, area_field: str | None = None, tol_m2: float, rules: PhaseRules | None = None) -> tuple[PhaseFinding, ...]:
    """Los hallazgos de la capa dibujada ``layer`` frente al ``enclosure`` (véase el módulo): polígonos no válidos, solapes, huecos, lo que sale del recinto, astillas (si ``rules`` trae
    ``min_area_m2`` o ``min_width_m``) y áreas desfasadas (si se da el nombre del campo, ``area_field``). Nunca cambia la capa. ``tol_m2`` es el umbral de informe
    (``res.phases.report_tol_m2``, 0,01 m²)."""
    last: Progress | None = None
    for last in check_steps(layer, enclosure, area_field=area_field, tol_m2=tol_m2, rules=rules):
        pass
    if last is None or not isinstance(last.result, tuple):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la comprobación no dio hallazgos")
    return last.result


def _geometry_problems(state: _State) -> Generator[str, None, tuple[list[PhaseFinding], set[tuple[int, int]], list[tuple[int, int, float]]]]:
    """``(hallazgos de polígonos no válidos, los (fase, polígono) no válidos, los solapes entre fases (fase menor, fase mayor, área))``."""
    flat: list[Rings] = []
    where: list[tuple[int, int]] = []
    for number, rings_list in enumerate(state.polys):
        for index, rings in enumerate(rings_list):
            flat.append(rings)
            where.append((number, index))
    found = yield from _run(problem_steps(flat), "Comprobando los polígonos…")
    invalid: list[PhaseFinding] = []
    bad: set[tuple[int, int]] = set()
    overlaps: list[tuple[int, int, float]] = []
    for problem in found:
        number, index = where[problem.index]
        if problem.problem == "overlap":
            other = where[problem.other] if problem.other is not None else (number, index)
            if other[0] == number:
                bad.add((number, index))
                invalid.append(_invalid(state, number, index, "overlap"))
            else:
                overlaps.append((min(number, other[0]), max(number, other[0]), float(problem.area_m2 or 0.0)))
        else:
            bad.add((number, index))
            invalid.append(_invalid(state, number, index, problem.problem))
    return invalid, bad, overlaps


def _invalid(state: _State, number: int, index: int, problem: str) -> PhaseFinding:
    name = state.phases[number].name
    ring = state.polys[number][index][0]
    return PhaseFinding("res.phase_invalid", phase=name, place=(float(ring[0, 0]), float(ring[0, 1])), values={"phase": name, "value": problem})


def _check_units(state: _State, area_field: str | None, tol: float, rules: PhaseRules | None) -> Generator[str, None, tuple[PhaseFinding, ...]]:
    phases, origin = state.phases, state.origin
    invalid, bad, pairs = yield from _geometry_problems(state)
    valid = [[rings for index, rings in enumerate(rings_list) if (number, index) not in bad] for number, rings_list in enumerate(state.polys)]
    found: list[PhaseFinding] = list(invalid)
    # Los solapes entre fases: cada parte de la intersección de las dos fases.
    for first, second in sorted({(a, b) for a, b, _ in pairs}):
        edges = _region_edges(valid[first], valid[second], "intersection", origin)
        yield f"Solape entre «{phases[first].name}» y «{phases[second].name}»…"
        for piece in _pieces(edges, origin):
            if piece.area_m2 > tol:
                found.append(_overlap(phases[first].name, phases[second].name, piece))
    # Los huecos: el recinto menos la unión de las fases (con un polígono no válido no se buscan).
    if not bad:
        found.extend((yield from _gaps(state, valid, tol)))
    # Lo que sale del recinto.
    for number, rings_list in enumerate(valid):
        if not rings_list:
            continue
        edges = _region_edges(rings_list, state.enclosure, "difference", origin)
        yield f"Lo que sale del recinto de «{phases[number].name}»…"
        for piece in _pieces(edges, origin):
            if piece.area_m2 > tol:
                x, y = piece.place
                found.append(PhaseFinding("res.phase_outside_enclosure", phase=phases[number].name, place=piece.place, area_m2=piece.area_m2,
                                          values={"phase": phases[number].name, "value": format_number(piece.area_m2, 2), "place": place_text(x, y)}))
    # Las astillas.
    for sliver in (yield from _slivers(state, valid, rules)):
        found.append(_sliver_finding(phases[sliver.phase].name, sliver))
    # Las áreas desfasadas.
    if area_field is not None:
        for number, phase in enumerate(phases):
            if phase.area_field_m2 is None:
                continue
            actual = _area_of(state.polys[number])
            difference = phase.area_field_m2 - actual
            if abs(difference) > tol:
                ring = state.polys[number][0][0]
                found.append(PhaseFinding("res.phase_area_stale", phase=phase.name, place=(float(ring[0, 0]), float(ring[0, 1])), area_m2=actual,
                                          values={"field": area_field, "phase": phase.name, "value": format_number(phase.area_field_m2, 2), "actual": format_number(actual, 2),
                                                  "tolerance": format_number(tol, 2), "difference": difference}))
        yield "Áreas de los campos comprobadas"
    return tuple(found)


def _overlap(first: str, second: str, piece: _Piece) -> PhaseFinding:
    x, y = piece.place
    return PhaseFinding("res.phase_overlap", phase=first, other=second, place=piece.place, area_m2=piece.area_m2,
                        values={"phase": first, "other": second, "value": format_number(piece.area_m2, 2), "place": place_text(x, y)})


def _true_gaps(state: _State, valid: Sequence[Sequence[Rings]], boundary: _Boundary, floor: float) -> Generator[str, None, list[tuple[_Piece, dict[int, float]]]]:
    """Los huecos del recinto de más de ``floor`` m², cada uno con su frontera común con cada fase: los candidatos de ``overlay``, **sin los falsos** (un punto dentro del candidato que cae en una fase)."""
    flat = [rings for rings_list in valid for rings in rings_list]
    edges = _region_edges(state.enclosure, flat, "difference", state.origin)
    yield "Buscando lo que no cubre ninguna fase…"
    found: list[tuple[_Piece, dict[int, float]]] = []
    for piece in _pieces(edges, state.origin):
        if piece.area_m2 <= floor:
            continue
        if boundary.covering(piece.place).any():  # un falso hueco: el punto de su interior está en una fase
            continue
        found.append((piece, boundary.shared(piece.rings)))
        yield "Contando la frontera de un hueco…"
    return found


def _gaps(state: _State, valid: Sequence[Sequence[Rings]], tol: float) -> Generator[str, None, list[PhaseFinding]]:
    phases = state.phases
    boundary = _Boundary(valid, state.origin)
    found: list[PhaseFinding] = []
    for piece, shared in (yield from _true_gaps(state, valid, boundary, tol)):
        near = _neighbours(shared)
        x, y = piece.place
        names = ", ".join(f"«{phases[number].name}»" for number in near) or _NO_NEIGHBOURS
        found.append(PhaseFinding("res.phase_gap", phase=phases[near[0]].name if near else "", other=phases[near[1]].name if len(near) > 1 else "", place=piece.place,
                                  area_m2=piece.area_m2, values={"value": format_number(piece.area_m2, 2), "place": place_text(x, y), "phases": names}))
    return found


# --- Reparar -------------------------------------------------------------------------------------------------------------------------


def repair_steps(layer: Sequence[DrawnPhase], enclosure: Sequence[Polygon], rules: PhaseRules, *, code: str = "fases", budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de :func:`repair` de ``budget_s`` como mucho: el último ``Progress`` lleva en ``result`` la :class:`Partition`.

    Al llamar, sin calcular nada: lo mismo que :func:`check_steps` (``code`` es el de la partición, para ``res.phase_param_missing``). Cerrar el generador a mitad no deja nada; la capa no se modifica."""
    if not isinstance(rules, PhaseRules):
        raise TypeError(f"las reglas son un PhaseRules, no {rules!r}")
    state = _prepare(layer, enclosure)
    _need_step(rules, code)
    return _progress(_repair_units(state, rules), budget_s, "phases_repair", "Fases reparadas")


def repair(layer: Sequence[DrawnPhase], enclosure: Sequence[Polygon], rules: PhaseRules, *, code: str = "fases") -> Partition:
    """La :class:`Partition` **nueva** que repara la capa dibujada ``layer`` con las ``rules`` (véase el módulo): sin huecos ni solapes, Σ áreas = el recinto, con las fronteras comunes soldadas y el
    informe del área que gana o pierde cada fase en ``gains``. La capa de entrada no cambia. Los polígonos no válidos, un hueco sin vecina ni fase «resto» (``res.phase_unassigned``) y una astilla
    sin otra vecina (``res.phase_sliver``) se rechazan."""
    last: Progress | None = None
    for last in repair_steps(layer, enclosure, rules, code=code):
        pass
    if last is None or not isinstance(last.result, Partition):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la reparación no dio una partición")
    return last.result


def _repair_units(state: _State, rules: PhaseRules) -> Generator[str, None, Partition]:
    phases, origin = state.phases, state.origin
    invalid, bad, pairs = yield from _geometry_problems(state)
    if invalid:
        raise ValueError(invalid[0].text() + " La reparación no arregla un polígono que no es válido.")
    before = [_area_of(rings_list) for rings_list in state.polys]
    polys: list[list[Rings]] = [list(rings_list) for rings_list in state.polys]
    # 1 · Lo que sale del recinto, recortado.
    enclosure_start, enclosure_end = _edge_arrays(state.enclosure, origin)
    low = np.minimum(enclosure_start, enclosure_end) - TOLERANCE_M
    high = np.maximum(enclosure_start, enclosure_end) + TOLERANCE_M
    for number, rings_list in enumerate(polys):
        clipped: list[Rings] = []
        for rings in rings_list:
            box_low, box_high = rings[0].min(axis=0) - origin, rings[0].max(axis=0) - origin
            if not ((low <= box_high) & (high >= box_low)).all(axis=1).any():  # ninguna arista del recinto llega: entero dentro o entero fuera
                if _inside_enclosure(rings, state):
                    clipped.append(rings)
                continue
            edges = _region_edges([rings], state.enclosure, "intersection", origin)
            area = _area_of(_polygons_of(edges, origin))
            if abs(area - _area_of([rings])) <= AREA_RELATIVE * max(1.0, area):
                clipped.append(rings)
            else:
                clipped.extend(_polygons_of(edges, origin))
            yield f"Recortando «{phases[number].name}» con el recinto…"
        _require_geometry(phases[number].name, clipped)
        polys[number] = clipped
    # 2 · Un solape pasa a la fase de menor orden.
    for number in range(len(polys)):
        for winner in sorted({first for first, second, _ in pairs if second == number}):
            if not polys[winner]:
                continue
            edges = _region_edges(polys[number], polys[winner], "difference", origin)
            area = _area_of(_polygons_of(edges, origin))
            yield f"Quitando a «{phases[number].name}» lo que solapa con «{phases[winner].name}»…"
            if abs(area - _area_of(polys[number])) > AREA_RELATIVE * max(1.0, area):
                polys[number] = _polygons_of(edges, origin)
                _require_geometry(phases[number].name, polys[number])
    # 3 · Un hueco pasa a la vecina con más frontera común.
    boundary = _Boundary(polys, origin)
    adds: dict[int, list[Rings]] = {}
    for piece, shared in (yield from _true_gaps(state, polys, boundary, AREA_TOLERANCE_M2)):
        near = _neighbours(shared)
        if near:
            target = near[0]
        else:
            rest = [number for number, phase in enumerate(phases) if phase.spec.rest]
            if not rest:
                x, y = piece.place
                raise ResError("res.phase_unassigned", obj="Capa de fases", field="gap", value=format_number(piece.area_m2, 2), place=place_text(x, y))
            target = rest[0]
        adds.setdefault(target, []).append(piece.rings)
    for number in sorted(adds):
        edges = _region_edges(polys[number], adds[number], "union", origin)
        polys[number] = _polygons_of(edges, origin)
        yield f"Dando a «{phases[number].name}» sus huecos…"
    # 4 · Restos y astillas, en vectores.
    if rules.min_area_m2 is not None or rules.min_width_m is not None:
        yield from _settle(state, polys, rules)
    # 5 · Las fronteras comunes soldadas.
    polys = yield from weld(polys, [phase.name for phase in phases])
    # 6 · La partición, el informe y la comprobación.
    made: list[Phase] = []
    gains: list[PhaseGain] = []
    for number, phase in enumerate(phases):
        area, perimeter = phase_metrics(polys[number])
        made.append(Phase(phase.spec, tuple(polys[number]), area, perimeter))
        gains.append(PhaseGain(phase.name, before[number], area))
    partition = Partition(tuple(made), None, rules, tuple(gains))
    wanted = overlay([list(rings) for rings in state.enclosure], [], "union", origin=origin).area_m2
    if abs(partition.area_m2 - wanted) > AREA_RELATIVE * wanted:
        raise RuntimeError(f"la reparación no cubre el recinto: Σ áreas {partition.area_m2!r} frente a {wanted!r} m²")
    yield from _drain_progress(topology_steps(partition, [Polygon(1, "", rings) for rings in state.enclosure]), "Comprobando la topología…")
    return partition


def _inside_enclosure(rings: Rings, state: _State) -> bool:
    """Si el primer vértice del polígono está dentro del recinto (par-impar sobre todos sus anillos)."""
    start, end = _edge_arrays(state.enclosure, state.origin)
    point = (rings[0][0] - state.origin)[None, :]
    return bool(ray_counts(point, start, end)[0, 0] % 2 == 1)


def _require_geometry(name: str, polygons: Sequence[Rings]) -> None:
    if not polygons:
        raise ValueError(f"La fase «{name}» se queda sin geometría al repararla (está dentro de otra de menor orden o fuera del recinto).")


def _settle(state: _State, polys: list[list[Rings]], rules: PhaseRules) -> Generator[str, None, None]:
    """Los restos y astillas: cada polígono de una fase de área o ancho menores que el mínimo pasa a la vecina con más frontera común (sin perder la última parte de una fase), hasta
    :data:`MAX_PASSES` pasadas; lo que queda es un error (``res.phase_sliver``)."""
    phases, origin = state.phases, state.origin
    for _ in range(MAX_PASSES):
        found = yield from _slivers(state, polys, rules)
        movable: list[_Sliver] = []
        for number in range(len(polys)):
            mine = [sliver for sliver in found if sliver.phase == number]
            if len(mine) == len(polys[number]):  # todas lo son: la mayor se queda
                keep = max(mine, key=lambda sliver: (sliver.area_m2, -sliver.polygon))
                mine = [sliver for sliver in mine if sliver is not keep]
            movable.extend(mine)
        if not movable:
            break
        boundary = _Boundary(polys, origin)
        moves: dict[int, list[Rings]] = {}
        gone: dict[int, set[int]] = {}
        for sliver in movable:
            rings = polys[sliver.phase][sliver.polygon]
            near = _neighbours(boundary.shared(rings, skip=sliver.phase))
            if not near:
                continue
            moves.setdefault(near[0], []).append(rings)
            gone.setdefault(sliver.phase, set()).add(sliver.polygon)
        if not moves:
            break
        for number, indices in gone.items():
            polys[number] = [rings for index, rings in enumerate(polys[number]) if index not in indices]
        for number in sorted(moves):
            polys[number] = _polygons_of(_region_edges(polys[number], moves[number], "union", origin), origin)
            yield f"Dando a «{phases[number].name}» sus restos…"
    left = yield from _slivers(state, polys, rules)
    if left:
        first = left[0]
        raise ResError("res.phase_sliver", obj="Capa de fases", field="min_area_m2", value=format_number(first.area_m2, 2), phase=phases[first.phase].name,
                       width=format_number(first.width_m, 2), place=place_text(*first.place))


# --- Soldar --------------------------------------------------------------------------------------------------------------------------


def weld(polys: Sequence[Sequence[Rings]], names: Sequence[str] | None = None) -> Generator[str, None, list[list[Rings]]]:
    """Las fronteras comunes de ``polys`` (por fase, sus polígonos con anillos absolutos; el resultado es una lista nueva) emparejadas arista a arista: (1) los vértices a ≤ 1 mm
    (``gis.polygons.TOLERANCE_M``) de otro pasan a ser **el mismo punto exacto** (el primero que aparece, por orden de fase, polígono y anillo); (2) el vértice que cae en el interior de una arista
    (a ≤ 1 mm) se **inserta** en ella (el propio vértice, no su proyección). Se quitan los vértices seguidos iguales y los anillos de menos de tres vértices o sin área. Generador de unidades de
    trabajo (para ``paced``); devuelve las fases. Las entradas no cambian."""
    meta: list[tuple[int, int, int]] = []
    pieces: list[np.ndarray] = []
    for number, rings_list in enumerate(polys):
        for index, rings in enumerate(rings_list):
            for position, ring in enumerate(rings):
                meta.append((number, index, position))
                pieces.append(np.asarray(ring, dtype=np.float64)[:, :2])
    if not pieces:
        return [[] for _ in polys]
    points = np.concatenate(pieces)
    # 1 · Cada vértice, al primero que está a ≤ 1 mm.
    table: dict[tuple[int, int], list[int]] = {}
    snapped = points.copy()
    for k in range(len(points)):
        x, y = float(points[k, 0]), float(points[k, 1])
        cell = (math.floor(x / TOLERANCE_M), math.floor(y / TOLERANCE_M))
        best, best_d = -1, math.inf
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other in table.get((cell[0] + dx, cell[1] + dy), ()):
                    d = math.hypot(x - float(snapped[other, 0]), y - float(snapped[other, 1]))
                    if d <= TOLERANCE_M and d < best_d:
                        best, best_d = other, d
        if best >= 0:
            snapped[k] = snapped[best]
        else:
            table.setdefault(cell, []).append(k)
        if k % VERTICES_PER_UNIT == VERTICES_PER_UNIT - 1:
            yield "Soldando las fronteras…"
    sizes = np.array([len(piece) for piece in pieces], dtype=np.int64)
    ring_of = np.repeat(np.arange(len(pieces), dtype=np.int64), sizes)
    # Sin vértices seguidos iguales ni anillos de menos de tres vértices.
    keep = ~np.all(snapped == snapped[following(ring_of)], axis=1)
    snapped, ring_of = snapped[keep], ring_of[keep]
    enough = np.bincount(ring_of, minlength=len(pieces))[ring_of] >= 3
    snapped, ring_of = snapped[enough], ring_of[enough]
    yield "Fronteras soldadas"
    # 2 · El vértice que cae en la arista de otra, insertado en ella.
    if len(snapped):
        unique = np.unique(snapped, axis=0)
        nxt = following(ring_of)
        a, b = snapped, snapped[nxt]
        boxes = np.concatenate([np.minimum(a, b) - TOLERANCE_M, np.maximum(a, b) + TOLERANCE_M], axis=1)
        pboxes = np.concatenate([unique, unique], axis=1)
        edge, point = box_pairs(boxes, pboxes)
        if edge.size:
            p = unique[point]
            start, end = a[edge], b[edge]
            ok = ~(np.all(p == start, axis=1) | np.all(p == end, axis=1))
            edge, p, start, end = edge[ok], p[ok], start[ok], end[ok]
            near = segment_distance(np.stack([p, p], axis=1), np.stack([start, end], axis=1)) <= TOLERANCE_M
            edge, p, start, end = edge[near], p[near], start[near], end[near]
            direction = end - start
            t = ((p - start) * direction).sum(axis=1) / (direction * direction).sum(axis=1)
            inside = (t > 0.0) & (t < 1.0)
            edge, p, t = edge[inside], p[inside], t[inside]
            if edge.size:
                snapped, ring_of = splice(snapped, ring_of, edge, t, p)
    yield "Vértices comunes insertados"
    # De vuelta a fases, polígonos y anillos.
    out: list[list[list[np.ndarray]]] = [[[] for _ in rings_list] for rings_list in polys]
    for number, (phase, index, position) in enumerate(meta):
        mine = snapped[ring_of == number]
        if len(mine) < 3 or abs(signed_area(mine)) <= AREA_TOLERANCE_M2:
            if position == 0:
                out[phase][index] = []
                continue
            continue
        if not out[phase][index] and position > 0:  # el exterior se perdió: tampoco hay huecos
            continue
        out[phase][index].append(np.ascontiguousarray(mine))
    return [[tuple(rings) for rings in rings_list if rings] for rings_list in out]
