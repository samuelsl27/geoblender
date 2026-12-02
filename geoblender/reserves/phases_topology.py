# SPDX-License-Identifier: GPL-3.0-or-later
"""El grafo de arcos y la simplificación con topología (spec 022, T08; HU-022-1; RF-022-06; plan 022 §5.4 A3 y A4 y §2.1; ADR-0034).

Simplificar el anillo de cada fase por separado desincroniza los vértices comunes y deja huecos y solapes. Aquí cada **frontera común** se simplifica **una sola vez**:

1. **El grafo** (:func:`build_topology`, A3). Los vértices de todas las fases se redondean a la clave de 1 mm (``gis.polygons.TOLERANCE_M``) y cada arista dirigida de una fase se empareja con su
   opuesta en otra. Una arista sin pareja es el borde exterior del recinto; **una arista interior sin pareja es un hueco o un solape** (``ValueError``, salvo que la partición ya lo avise
   como ``res.phase_gap``: entonces se queda como está y se cuenta en :attr:`Topology.loose_edges`). Las aristas con el mismo par de fases entre dos nodos (un nodo es un vértice de grado ≠ 2 o
   de cambio de par) forman un **arco** (:class:`Arc`); un arco cerrado sin nodos (una isla) es un anillo. Cada anillo de cada fase queda como la secuencia de sus arcos
   (:class:`RingPath`: cada :class:`Leg`, un arco y si se recorre al revés).
2. **La simplificación** (:func:`simplify_steps`, A4). Cada arco **interior** se simplifica **una vez** con Douglas–Peucker abierto (los extremos fijos; para una isla,
   ``gis.offset.simplify_ring``) con la tolerancia pedida: los dos lados usan **el mismo arco**, así que ningún vértice común se desincroniza. Los arcos contra el borde del recinto **no se
   simplifican** (su área no cambia). Después se reconstruyen las fases y se **verifica**: (a) ninguna fase desaparece (``res.phase_vanishes``: rechazo con la fase y la tolerancia); (b) ningún
   par de arcos se cruza ni se toca (los pares que ya lo hacían antes de simplificar se ignoran); (c) ``gis.polygons.problem_steps`` no da más problemas que antes (un pinzamiento diagonal que ya
   había se tolera y se conserva tal cual) y (d) Σ áreas no cambia (≤ 10⁻⁹ relativo). Si falla algo de (b) a (d), **la tolerancia de los arcos implicados se divide por 2**, hasta
   :data:`MAX_HALVINGS` veces (la desviación máxima sigue ≤ la tolerancia pedida); si no se resuelve, rechazo ``res.phase_simplify_crossing`` con la fase y la tolerancia.
3. **El informe**: el área que gana o pierde cada fase (:class:`~reserves.phases_model.PhaseGain`, m² y %).

**Por pasos y sin rastro** (§5.3.2): :func:`topology_steps` y :func:`simplify_steps` son generadores de ``Progress`` (``volumes.paced``) de ≤ 0,05 s por paso; cerrarlos a mitad no deja nada
(todo es local) y las entradas no se modifican. **Determinista**: mismas entradas, mismo resultado bit a bit (ordenaciones totales, sin tiempos ni paralelismo).
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Generator, Iterator, Sequence
from dataclasses import dataclass

import numpy as np

from ..core.project.model import Progress
from ..gis.coverage import signed_area
from ..gis.offset import simplify_ring
from ..gis.polygons import AREA_TOLERANCE_M2, TOLERANCE_M, box_pairs, problem_steps
from .messages import ResError
from .phases_model import Partition, Phase, PhaseGain
from .phases_vector import phase_metrics
from .polygons import Polygon
from .volumes import STEP_BUDGET_S, paced

__all__ = [
    "MAX_HALVINGS",
    "Arc",
    "Leg",
    "RingPath",
    "Simplified",
    "Topology",
    "build_topology",
    "simplify",
    "simplify_steps",
    "topology_steps",
]

MAX_HALVINGS = 6
"""Las veces que se puede dividir por 2 la tolerancia de un arco (A4): la desviación máxima sigue ≤ la tolerancia pedida."""
AREA_RELATIVE = 1e-9
"""Σ áreas antes y después de simplificar, relativo."""
EDGES_PER_UNIT = 4000
"""Las aristas que se enlazan en arcos entre dos pasos."""
VERTICES_PER_UNIT = 20000
"""Los vértices de arcos que se simplifican entre dos pasos."""
PAIRS_PER_UNIT = 40000
"""Los pares de segmentos que se comparan entre dos pasos."""
_MAX_ROUNDS = 4 * (MAX_HALVINGS + 1)
_PHASE = "simplify"
_TOTAL = 8
_POINTS_PER_CHUNK = 2_000_000


# --- Los datos ----------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Arc:
    """Una frontera de la partición entre dos nodos: sus ``points`` (``(k, 2)`` float64 absolutos, de solo lectura; un arco cerrado repite el primero al final), el ``nodes`` de cada uno (el
    número del vértice del grafo) y el ``pair`` de fases (posiciones en la partición, la menor primero; ``(p, -1)`` si no tiene otra fase: el borde exterior o una arista suelta). Va con la
    fase ``pair[0]`` a su izquierda. ``ring`` es un arco cerrado sin nodos (una isla)."""

    points: np.ndarray
    nodes: np.ndarray
    pair: tuple[int, int]
    ring: bool = False

    @property
    def boundary(self) -> bool:
        """Si no tiene otra fase al otro lado: nunca se simplifica."""
        return self.pair[1] < 0


@dataclass(frozen=True, slots=True)
class Leg:
    """Un tramo de un anillo: el ``arc`` (su posición en :attr:`Topology.arcs`) y si el anillo lo recorre al ``reverse``."""

    arc: int
    reverse: bool


@dataclass(frozen=True, slots=True)
class RingPath:
    """Un anillo de una fase como la secuencia de sus arcos: ``phase``, ``polygon`` y ``ring`` (0, el exterior; los demás, sus huecos) son las posiciones en la partición."""

    phase: int
    polygon: int
    ring: int
    legs: tuple[Leg, ...]


@dataclass(frozen=True, slots=True, eq=False)
class Topology:
    """El grafo de arcos de una :class:`~reserves.phases_model.Partition` (A3): sus ``arcs``, los ``rings`` de todas las fases en el orden de la partición, el número de vértices del grafo
    (``nodes``) y ``loose_edges`` (las aristas interiores sin pareja que la partición ya avisaba como ``res.phase_gap``: se quedan como están)."""

    partition: Partition
    arcs: tuple[Arc, ...]
    rings: tuple[RingPath, ...]
    nodes: int
    loose_edges: int = 0


@dataclass(frozen=True, slots=True, eq=False)
class Simplified:
    """El resultado de simplificar: la ``partition`` (con el área que gana o pierde cada fase en ``gains``), la ``tolerance_m`` pedida, las ``halvings`` de cada arco (cuántas veces se dividió
    su tolerancia por 2, ``int64`` en el orden de ``Topology.arcs``) y las ``rounds`` de verificación que hicieron falta."""

    partition: Partition
    tolerance_m: float
    halvings: np.ndarray
    rounds: int


# --- Lo público ---------------------------------------------------------------------------------------------------------------------


def topology_steps(partition: Partition, enclosure: Sequence[Polygon] | None = None, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de A3 sobre ``partition``, de ``budget_s`` como mucho: el último ``Progress`` lleva la :class:`Topology` en ``result``. Con el ``enclosure`` (los polígonos del recinto, absolutos)
    se comprueba que toda arista sin pareja está en su borde: una que no lo está es un hueco o un solape (``ValueError``, salvo que ``partition`` ya lo avise como ``res.phase_gap``)."""
    if not isinstance(partition, Partition):
        raise TypeError(f"la partición es un Partition, no {partition!r}")
    parts = None if enclosure is None else tuple(enclosure)
    if parts is not None and not all(isinstance(part, Polygon) for part in parts):
        raise ValueError("el recinto son polígonos")
    return _progress(_topology_units(partition, parts), budget_s, "Grafo de fronteras listo")


def build_topology(partition: Partition, enclosure: Sequence[Polygon] | None = None) -> Topology:
    """:func:`topology_steps` de una vez: la :class:`Topology`."""
    result = _last(topology_steps(partition, enclosure))
    if not isinstance(result, Topology):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("el grafo de fronteras no dio una topología")
    return result


def simplify_steps(topology: Topology, tolerance_m: float, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de A4 sobre ``topology`` con la tolerancia ``tolerance_m`` (> 0, finita), de ``budget_s`` como mucho: el último ``Progress`` lleva el :class:`Simplified` en ``result``.

    ``res.phase_vanishes`` si una fase desaparecería y ``res.phase_simplify_crossing`` si, dividiendo la tolerancia de los arcos implicados hasta :data:`MAX_HALVINGS` veces, siguen cruzados
    (ambos, ``ResError``: no se devuelve nada dudoso). Cerrar el generador a mitad no deja nada; las entradas no se modifican."""
    if not isinstance(topology, Topology):
        raise TypeError(f"la topología es un Topology, no {topology!r}")
    if isinstance(tolerance_m, bool) or not isinstance(tolerance_m, int | float | np.floating | np.integer):
        raise TypeError(f"la tolerancia es un número real, no {tolerance_m!r}")
    tolerance = float(tolerance_m)
    if not math.isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError(f"la tolerancia de simplificación es un número positivo, no {tolerance_m!r}")
    return _progress(_simplify_units(topology, tolerance), budget_s, "Fronteras simplificadas")


def simplify(topology: Topology, tolerance_m: float) -> Partition:
    """:func:`simplify_steps` de una vez: la :class:`~reserves.phases_model.Partition` simplificada, con el informe del área de cada fase en ``gains``."""
    result = _last(simplify_steps(topology, tolerance_m))
    if not isinstance(result, Simplified):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la simplificación no dio un resultado")
    return result.partition


# --- Los pasos ----------------------------------------------------------------------------------------------------------------------


def _progress(work: Generator[str, None, object], budget_s: float, done_message: str) -> Iterator[Progress]:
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
    yield Progress(_PHASE, done + 1, done + 1, done_message, result=result)


def _last(steps: Iterator[Progress]) -> object:
    last: Progress | None = None
    for last in steps:
        pass
    if last is None:  # inalcanzable
        raise RuntimeError("no hubo ningún paso")
    return last.result


# --- A3 · El grafo de arcos ---------------------------------------------------------------------------------------------------------


def _ring_points(ring: object) -> np.ndarray:
    points = np.asarray(ring, dtype=np.float64)[:, :2]
    if len(points) > 1 and np.array_equal(points[0], points[-1]):
        points = points[:-1]
    return points


def _node_ids(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """El número de vértice del grafo de cada punto (la clave de 1 mm) y el primer punto de cada número."""
    keys = np.round(points / TOLERANCE_M).astype(np.int64)
    keys -= keys.min(axis=0)
    span = keys.max(axis=0) + 1
    if int(span[0]) * int(span[1]) < 2**62:
        _, first, inverse = np.unique(keys[:, 0] * span[1] + keys[:, 1], return_index=True, return_inverse=True)
    else:  # inalcanzable con coordenadas de proyecto
        _, first, inverse = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    return inverse.reshape(-1).astype(np.int64), first.astype(np.int64)


def _near_boundary(points: np.ndarray, start: np.ndarray, end: np.ndarray) -> np.ndarray:
    """La distancia de cada punto al segmento más próximo de ``start``–``end``."""
    direction = end - start
    length2 = (direction * direction).sum(axis=1)
    safe = np.where(length2 > 0.0, length2, 1.0)
    out = np.empty(len(points), dtype=np.float64)
    chunk = max(1, _POINTS_PER_CHUNK // max(1, len(start)))
    for low in range(0, len(points), chunk):
        part = points[low:low + chunk]
        rel = part[:, None, :] - start[None, :, :]
        t = np.clip((rel * direction[None, :, :]).sum(axis=2) / safe[None, :], 0.0, 1.0)
        t = np.where(length2[None, :] > 0.0, t, 0.0)
        offset = rel - t[:, :, None] * direction[None, :, :]
        out[low:low + chunk] = np.sqrt((offset * offset).sum(axis=2)).min(axis=1)
    return out


def _on_enclosure(a: np.ndarray, b: np.ndarray, enclosure: tuple[Polygon, ...]) -> np.ndarray:
    """Si cada arista ``a``→``b`` está a lo largo del borde del recinto (sus extremos y su punto medio, a ≤ 1 mm de él)."""
    starts: list[np.ndarray] = []
    ends: list[np.ndarray] = []
    for part in enclosure:
        for ring in part.rings:
            points = _ring_points(ring)
            starts.append(points)
            ends.append(np.roll(points, -1, axis=0))
    start, end = np.concatenate(starts), np.concatenate(ends)
    ok = np.ones(len(a), dtype=bool)
    for points in (a, b, 0.5 * (a + b)):
        ok &= _near_boundary(points, start, end) <= TOLERANCE_M
    return ok


def _topology_units(partition: Partition, enclosure: tuple[Polygon, ...] | None) -> Generator[str, None, Topology]:
    # Los anillos de todas las fases, seguidos.
    metas: list[tuple[int, int, int]] = []
    pieces: list[np.ndarray] = []
    for p, phase in enumerate(partition.phases):
        for i, rings in enumerate(phase.polygons):
            for j, ring in enumerate(rings):
                metas.append((p, i, j))
                pieces.append(_ring_points(ring))
    yield "Reuniendo las fronteras…"
    if not pieces:
        return Topology(partition, (), (), 0)
    sizes = np.array([len(piece) for piece in pieces], dtype=np.int64)
    offset = np.cumsum(sizes) - sizes
    points = np.concatenate(pieces)
    total = len(points)
    ring_of = np.repeat(np.arange(len(pieces), dtype=np.int64), sizes)
    phase_of_ring = np.array([meta[0] for meta in metas], dtype=np.int64)
    following = np.arange(1, total + 1, dtype=np.int64)
    following[offset + sizes - 1] = offset
    node, first = _node_ids(points)
    node_xy = points[first]
    nodes = len(first)
    u, v = node, node[following]
    if (u == v).any():
        raise ValueError("una frontera tiene dos vértices seguidos a ≤ 1 mm: no se puede enlazar")
    owner = phase_of_ring[ring_of]
    yield "Numerando los vértices…"
    # Cada arista con su opuesta en otra fase.
    key = u * nodes + v
    order = np.argsort(key, kind="stable")
    sorted_key = key[order]
    if total > 1 and (sorted_key[1:] == sorted_key[:-1]).any():
        raise ValueError("dos fases tienen una arista igual y del mismo sentido: se solapan; repare la partición antes de simplificarla")
    wanted = v * nodes + u
    at = np.minimum(np.searchsorted(sorted_key, wanted), total - 1)
    opposite = np.where(sorted_key[at] == wanted, order[at], -1)
    other = np.where(opposite >= 0, owner[np.maximum(opposite, 0)], -1)
    ids = np.arange(total, dtype=np.int64)
    represents = (opposite < 0) | (owner < other) | ((owner == other) & (ids < opposite))
    loose = 0
    unmatched = np.flatnonzero(opposite < 0)
    if enclosure is not None and unmatched.size:
        outside = unmatched[~_on_enclosure(points[unmatched], points[following[unmatched]], enclosure)]
        if outside.size:
            if not any(finding.code in ("res.phase_gap", "res.phase_overlap") for finding in partition.findings):
                where = points[outside[0]]
                raise ValueError(f"la fase «{partition.phases[int(owner[outside[0]])].name}» tiene una frontera sin pareja en {where[0]:.2f}, {where[1]:.2f}: "
                                 "hay un hueco o un solape entre fases; repare la partición antes de simplificarla")
            loose = int(outside.size)
    yield "Emparejando las fronteras…"
    # Los nodos: grado ≠ 2 o cambio de par de fases.
    edges = np.flatnonzero(represents)
    start, end = u[edges], v[edges]
    pair = owner[edges] * (len(partition.phases) + 1) + (other[edges] + 1)
    indegree = np.bincount(end, minlength=nodes)
    outdegree = np.bincount(start, minlength=nodes)
    incoming = np.full(nodes, -1, dtype=np.int64)
    outgoing = np.full(nodes, -1, dtype=np.int64)
    incoming[end] = np.arange(len(edges))
    outgoing[start] = np.arange(len(edges))
    through = np.zeros(nodes, dtype=bool)
    simple = np.flatnonzero((indegree == 1) & (outdegree == 1))
    through[simple[pair[incoming[simple]] == pair[outgoing[simple]]]] = True
    follow = np.where(through[end], outgoing[end], -1).tolist()
    yield "Enlazando las fronteras…"
    # Los arcos: de cada nodo hacia delante y, lo que queda, los ciclos sin nodos.
    arc_of = np.full(len(edges), -1, dtype=np.int64)
    chains: list[tuple[list[int], bool]] = []
    visited = bytearray(len(edges))
    pending = 0
    for phase_two in (False, True):
        candidates = np.flatnonzero(~through[start]) if not phase_two else np.arange(len(edges))
        for begin in candidates.tolist():
            if visited[begin]:
                continue
            chain: list[int] = []
            edge = begin
            while edge >= 0 and not visited[edge]:
                visited[edge] = 1
                chain.append(edge)
                edge = follow[edge]
            arc_of[chain] = len(chains)
            chains.append((chain, phase_two))
            pending += len(chain)
            if pending >= EDGES_PER_UNIT:
                pending = 0
                yield "Enlazando las fronteras…"
    arcs: list[Arc] = []
    for chain, ring in chains:
        members = np.asarray(chain, dtype=np.int64)
        ends = np.concatenate([[start[members[0]]], end[members]])
        first_edge = int(edges[members[0]])
        low, high = int(owner[first_edge]), int(other[first_edge])
        arcs.append(Arc(_frozen(node_xy[ends]), _frozen(ends), (low, high), ring))
    yield "Arcos formados"
    # Cada anillo, como la secuencia de sus arcos.
    arc_of_edge = np.full(total, -1, dtype=np.int64)
    arc_of_edge[edges] = arc_of
    matched = np.flatnonzero(~represents)
    arc_of_edge[matched] = arc_of_edge[opposite[matched]]
    paths: list[RingPath] = []
    for number, (p, i, j) in enumerate(metas):
        low, size = int(offset[number]), int(sizes[number])
        arc = arc_of_edge[low:low + size]
        forward = represents[low:low + size]
        change = (arc != np.roll(arc, 1)) | (forward != np.roll(forward, 1))
        cuts = np.flatnonzero(change)
        if not cuts.size:
            legs = (Leg(int(arc[0]), not bool(forward[0])),)
        else:
            arc, forward = np.roll(arc, -int(cuts[0])), np.roll(forward, -int(cuts[0]))
            starts = np.concatenate([[0], np.flatnonzero((arc[1:] != arc[:-1]) | (forward[1:] != forward[:-1])) + 1])
            legs = tuple(Leg(int(arc[s]), not bool(forward[s])) for s in starts)
        paths.append(RingPath(p, i, j, legs))
        if number % 256 == 255:
            yield "Recorriendo los anillos…"
    return Topology(partition, tuple(arcs), tuple(paths), nodes, loose)


def _frozen(array: np.ndarray) -> np.ndarray:
    out = np.ascontiguousarray(array)
    if out.flags.writeable:
        out = out.copy()
        out.flags.writeable = False
    return out


# --- A4 · Simplificar -----------------------------------------------------------------------------------------------------------------


def _distance_to_segment(points: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """La distancia de cada punto al segmento ``a``–``b`` (a un punto, si son el mismo)."""
    direction = b - a
    length2 = float(direction @ direction)
    rel = points - a
    if length2 <= 0.0:
        return np.hypot(rel[:, 0], rel[:, 1])
    t = np.clip((rel[:, 0] * direction[0] + rel[:, 1] * direction[1]) / length2, 0.0, 1.0)
    return np.hypot(rel[:, 0] - t * direction[0], rel[:, 1] - t * direction[1])


def _douglas_peucker(points: np.ndarray, tolerance: float) -> np.ndarray:
    """Los índices que se quedan de la polilínea abierta ``points`` (los extremos, siempre): ningún vértice quitado queda a más de ``tolerance`` del resultado."""
    count = len(points)
    keep = np.zeros(count, dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, count - 1)]
    while stack:
        first, last = stack.pop()
        if last - first < 2:
            continue
        distance = _distance_to_segment(points[first + 1:last], points[first], points[last])
        at = int(np.argmax(distance))
        if distance[at] > tolerance:
            middle = first + 1 + at
            keep[middle] = True
            stack.append((first, middle))
            stack.append((middle, last))
    return np.flatnonzero(keep)


def _simplify_arc(arc: Arc, tolerance: float) -> np.ndarray:
    """Los índices de ``arc.points`` que se quedan con la tolerancia ``tolerance``."""
    count = len(arc.points)
    if count <= 2:
        return np.arange(count)
    if not arc.ring:
        return _douglas_peucker(arc.points, tolerance)
    ring = arc.points[:-1]  # una isla: un anillo (todos sus vértices son distintos)
    kept = simplify_ring(ring, tolerance)
    where = {point.tobytes(): index for index, point in enumerate(ring)}
    return np.array([where[point.tobytes()] for point in kept] + [count - 1], dtype=np.int64)


def _assemble(topology: Topology, points: list[np.ndarray]) -> Generator[str, None, tuple[list[list[tuple[np.ndarray, ...]]], np.ndarray, np.ndarray]]:
    """Las fases reconstruidas con los arcos ``points``: sus polígonos (los anillos que se quedan sin área se van; un exterior sin área se lleva sus huecos), su área y su perímetro."""
    count = len(topology.partition.phases)
    built: list[dict[int, list[np.ndarray] | None]] = [{} for _ in range(count)]
    weight = 0
    for path in topology.rings:
        parts = [(points[leg.arc][::-1] if leg.reverse else points[leg.arc])[:-1] for leg in path.legs]
        ring = np.ascontiguousarray(np.concatenate(parts) if len(parts) > 1 else parts[0])
        alive = len(ring) >= 3 and abs(signed_area(ring)) > AREA_TOLERANCE_M2
        group = built[path.phase]
        if path.ring == 0:
            group[path.polygon] = [ring] if alive else None
        elif alive and group.get(path.polygon) is not None:
            group[path.polygon].append(ring)  # type: ignore[union-attr]
        weight += len(ring)
        if weight >= VERTICES_PER_UNIT:
            weight = 0
            yield "Reconstruyendo las fases…"
    geometry: list[list[tuple[np.ndarray, ...]]] = []
    areas = np.zeros(count, dtype=np.float64)
    perimeters = np.zeros(count, dtype=np.float64)
    for p, group in enumerate(built):
        polygons = [tuple(rings) for _, rings in sorted(group.items()) if rings is not None]
        geometry.append(polygons)
        areas[p], perimeters[p] = phase_metrics(polygons)
        yield "Reconstruyendo las fases…"
    return geometry, areas, perimeters


def _segments(arcs: Sequence[Arc], kept: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Los segmentos de los arcos simplificados: su inicio, su fin, el vértice de grafo de cada uno y el arco."""
    starts, ends, first, last, owner = [], [], [], [], []
    for k, (arc, idx) in enumerate(zip(arcs, kept, strict=True)):
        if len(idx) < 2:
            continue
        pts, nodes = arc.points[idx], arc.nodes[idx]
        starts.append(pts[:-1])
        ends.append(pts[1:])
        first.append(nodes[:-1])
        last.append(nodes[1:])
        owner.append(np.full(len(idx) - 1, k, dtype=np.int64))
    if not starts:
        empty = np.zeros((0, 2))
        return empty, empty, np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros(0, np.int64)
    return (np.concatenate(starts), np.concatenate(ends), np.concatenate(first), np.concatenate(last), np.concatenate(owner))


def _row_distance(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """La distancia de cada punto ``p`` al segmento ``a``–``b`` de su fila."""
    direction, rel = b - a, p - a
    length2 = (direction * direction).sum(axis=1)
    t = np.clip((rel * direction).sum(axis=1) / np.where(length2 > 0.0, length2, 1.0), 0.0, 1.0)
    t = np.where(length2 > 0.0, t, 0.0)
    offset = rel - t[:, None] * direction
    return np.sqrt((offset * offset).sum(axis=1))


def _cross(u: np.ndarray, w: np.ndarray) -> np.ndarray:
    return u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]


def _arc_conflicts(arcs: Sequence[Arc], kept: Sequence[np.ndarray]) -> Generator[str, None, set[tuple[int, int]]]:
    """Los pares de arcos (``(menor, mayor)``, también un arco consigo mismo) cuyos segmentos se cruzan, se tocan a ≤ 1 mm sin compartir un vértice del grafo o, compartiéndolo, vuelven uno sobre
    otro. En una topología válida, ninguno."""
    a, b, first, last, owner = _segments(arcs, kept)
    found: set[tuple[int, int]] = set()
    if len(a) < 2:
        return found
    boxes = np.concatenate([np.minimum(a, b), np.maximum(a, b)], axis=1)
    i_all, j_all = box_pairs(boxes + np.array([-TOLERANCE_M, -TOLERANCE_M, TOLERANCE_M, TOLERANCE_M]), boxes)
    keep = i_all < j_all
    i_all, j_all = i_all[keep], j_all[keep]
    order = np.lexsort((j_all, i_all))
    i_all, j_all = i_all[order], j_all[order]
    yield "Comprobando los cruces entre fronteras…"
    for low in range(0, len(i_all), PAIRS_PER_UNIT):
        i, j = i_all[low:low + PAIRS_PER_UNIT], j_all[low:low + PAIRS_PER_UNIT]
        aa, ab, ba, bb = first[i] == first[j], first[i] == last[j], last[i] == first[j], last[i] == last[j]
        shared = aa | ab | ba | bb
        bad = np.zeros(len(i), dtype=bool)
        free = ~shared
        if free.any():
            fi, fj = i[free], j[free]
            r, s = b[fi] - a[fi], b[fj] - a[fj]
            side_p, side_q = _cross(r, a[fj] - a[fi]), _cross(r, b[fj] - a[fi])
            side_a, side_b = _cross(s, a[fi] - a[fj]), _cross(s, b[fi] - a[fj])
            crossing = (side_p * side_q < 0.0) & (side_a * side_b < 0.0)
            near = np.minimum.reduce([_row_distance(a[fj], a[fi], b[fi]), _row_distance(b[fj], a[fi], b[fi]),
                                      _row_distance(a[fi], a[fj], b[fj]), _row_distance(b[fi], a[fj], b[fj])]) <= TOLERANCE_M
            bad[free] = crossing | near
        touching = np.flatnonzero(shared)
        if touching.size:
            ti, tj = i[touching], j[touching]
            same = ((aa & bb) | (ab & ba))[touching]
            other_i = np.where((aa | ab)[touching][:, None], b[ti], a[ti])
            other_j = np.where((aa | ba)[touching][:, None], b[tj], a[tj])
            fold = same | (_row_distance(other_i, a[tj], b[tj]) <= TOLERANCE_M) | (_row_distance(other_j, a[ti], b[ti]) <= TOLERANCE_M)
            bad[touching] = fold
        for x, y in zip(owner[i[bad]].tolist(), owner[j[bad]].tolist(), strict=True):
            found.add((min(x, y), max(x, y)))
        yield "Comprobando los cruces entre fronteras…"
    return found


def _problems(geometry: list[list[tuple[np.ndarray, ...]]]) -> Generator[str, None, Counter[tuple[int, str, int]]]:
    """Los problemas de ``gis.polygons.problem_steps`` de todos los polígonos, como ``(fase, problema, otra fase o −1)`` con su cuenta."""
    flat: list[tuple[np.ndarray, ...]] = []
    owner: list[int] = []
    for p, polygons in enumerate(geometry):
        for rings in polygons:
            flat.append(rings)
            owner.append(p)
    steps = problem_steps(flat)
    while True:
        try:
            next(steps)
        except StopIteration as stop:
            found = stop.value
            break
        yield "Comprobando las fases…"
    return Counter((owner[item.index], item.problem, owner[item.other] if item.other is not None else -1) for item in found)


def _simplify_units(topology: Topology, tolerance: float) -> Generator[str, None, Simplified]:
    partition = topology.partition
    arcs = topology.arcs
    names = [phase.name for phase in partition.phases]
    before = np.array([phase.area_m2 if phase.area_m2 is not None else phase_metrics(phase.polygons)[0] for phase in partition.phases], dtype=np.float64)
    levels = np.zeros(len(arcs), dtype=np.int64)
    kept: list[np.ndarray] = [np.arange(len(arc.points)) for arc in arcs]
    cache: dict[tuple[int, int], np.ndarray] = {}
    pending = [k for k, arc in enumerate(arcs) if not arc.boundary]
    baseline_conflicts: set[tuple[int, int]] | None = None
    baseline_problems: Counter[tuple[int, str, int]] | None = None
    rounds = 0
    while True:
        rounds += 1
        # 1 · Cada arco interior, una vez, con su tolerancia.
        weight = 0
        for k in pending:
            level = int(levels[k])
            if (k, level) not in cache:
                cache[(k, level)] = _simplify_arc(arcs[k], tolerance / 2.0**level)
            kept[k] = cache[(k, level)]
            weight += len(arcs[k].points)
            if weight >= VERTICES_PER_UNIT:
                weight = 0
                yield "Simplificando las fronteras…"
        yield "Simplificando las fronteras…"
        geometry, areas, perimeters = yield from _assemble(topology, [arc.points[idx] for arc, idx in zip(arcs, kept, strict=True)])
        # 2 · Una fase que desaparece se rechaza.
        for p, name in enumerate(names):
            if before[p] > AREA_TOLERANCE_M2 and areas[p] <= AREA_TOLERANCE_M2:
                raise ResError("res.phase_vanishes", obj=f"Partición de fases, fase «{name}»", field="simplify_m", value=tolerance, phase=name)
        # 3 · Los cruces entre arcos, los problemas de los polígonos y Σ áreas.
        implicated_arcs: set[int] = set()
        implicated_phases: set[int] = set()
        conflicts = yield from _arc_conflicts(arcs, kept)
        if conflicts:
            if baseline_conflicts is None:
                baseline_conflicts = yield from _arc_conflicts(arcs, [np.arange(len(arc.points)) for arc in arcs])
            for pair in conflicts - baseline_conflicts:
                implicated_arcs.update(pair)
        if not implicated_arcs:
            found = yield from _problems(geometry)
            if found:
                if baseline_problems is None:
                    baseline_problems = yield from _problems([list(phase.polygons) for phase in partition.phases])
                for (p, _, other), _count in (found - baseline_problems).items():
                    implicated_phases.add(p)
                    if other >= 0:
                        implicated_phases.add(other)
            total = float(before.sum())
            if not implicated_phases and abs(float(areas.sum()) - total) > AREA_RELATIVE * total:
                implicated_phases.update(range(len(names)))
        if not implicated_arcs and not implicated_phases:
            break
        # 4 · Se divide por 2 la tolerancia de los arcos implicados, o se rechaza.
        targets = [k for k in range(len(arcs))
                   if not arcs[k].boundary and levels[k] < MAX_HALVINGS and len(kept[k]) < len(arcs[k].points)
                   and (k in implicated_arcs or arcs[k].pair[0] in implicated_phases or arcs[k].pair[1] in implicated_phases)]
        if not targets or rounds >= _MAX_ROUNDS:
            culprit = min(implicated_arcs) if implicated_arcs else -1
            phase = arcs[culprit].pair[0] if culprit >= 0 else min(implicated_phases)
            raise ResError("res.phase_simplify_crossing", obj=f"Partición de fases, fase «{names[phase]}»", field="simplify_m", value=tolerance, phase=names[phase],
                           times=int(levels.max(initial=0)))
        levels[targets] += 1
        pending = targets
    phases = tuple(Phase(old.spec, tuple(geometry[p]), float(areas[p]), float(perimeters[p])) for p, old in enumerate(partition.phases))
    gains = tuple(PhaseGain(names[p], float(before[p]), float(areas[p])) for p in range(len(names)))
    result = Partition(phases, partition.step_m, partition.rules, gains, partition.findings)
    return Simplified(result, tolerance, levels, rounds)
