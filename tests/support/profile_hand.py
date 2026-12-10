# SPDX-License-Identifier: GPL-3.0-or-later
"""El oráculo a mano de los perfiles (spec 028, T01; RF-028-01, 03, 04, 07 y 08; CE-028-01 a 03; plan 028 §5.4 A1 a A3).

**Independiente del producto** (no importa nada de ``geoblender``): float64 y fórmulas cerradas. Lo que construye:

- **Estaciones** (:func:`stations`; A1): la abscisa es la longitud en planta desde el primer vértice de la traza; hay una estación
  cada ``step_m`` (``0, step, 2·step, …`` mientras quede antes del final), una en **cada vértice** y una en el extremo. Una estación
  del paso a menos de 1 mm de la abscisa de un vértice no se añade (queda el vértice). La posición de una estación del paso es la del
  vértice anterior más ``(s − s_i)`` por el vector unitario del tramo.
- **Rechazos de una traza** (:func:`trace_problem`; RF-028-03): ``too_few_vertices`` (menos de dos vértices distintos, también la de
  longitud nula), ``repeated_vertex`` (dos vértices seguidos iguales) y ``outside_window`` (ningún tramo toca la ventana de trabajo).
- **La bilineal** (:func:`bilinear`; D-1): en el cuadro de los cuatro centros de celda que rodean el punto; NaN fuera del rectángulo de
  los centros o si un vecino con peso no nulo no tiene dato (RF-028-04). La rejilla (:class:`GridSpec`) sigue el convenio de
  ``gis.Grid``: esquina noroeste, fila 0 al norte, centros en ``west + (c + 0,5)·dx`` y ``north − (r + 0,5)·dy``.
- **Huecos** (:func:`holes`; RF-028-04): cada racha de estaciones sin cota, con la abscisa de su primera y de su última estación.
- **La serie** (:func:`series`; A3 y RF-028-07): un transversal en cada abscisa ``start + k·step`` hasta el final del eje; la tangente
  es la del tramo y, en un vértice interior, la bisectriz de los dos tramos; la normal izquierda es la tangente girada 90° a la
  izquierda; el transversal va del extremo izquierdo (``p + left·n``, su abscisa 0) al derecho (``p − right·n``). Su nombre, el PK
  (:func:`pk_name`, D-8). Los **cruces** (:func:`crossings`; RF-028-08): pares de transversales que se tocan o se solapan.
- **El área entre dos superficies** (:func:`area_between`; RF-028-14): en cada tramo entre estaciones consecutivas con las cuatro cotas,
  la diferencia ``d = zb − za`` es lineal; lo de encima es la integral de su parte positiva y lo de debajo, la de su parte negativa, con
  las fórmulas cerradas: ``h·(p₀ + p₁)/2`` si no cambia de signo, y ``h·p²/(2·(|d₀| + |d₁|))`` si cambia (``p``, el extremo del signo
  pedido). Un tramo con una cota que falta no cuenta (RF-028-04: los huecos no se unen).
- **Plano y cono** (:class:`Plane`, :func:`cone_z`): las superficies analíticas de CE-028-01 y 02 (el cono es el de la referencia de
  la 006, ``tests/referencia/gis/test_ref_cone_contours.py``).

Los valores de los casos son **inventados** (ninguno sale de un expediente ni es un valor por defecto del producto).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

MERGE_M = 1e-3
"""Una estación del paso a menos de esto de un vértice no se añade (plan 028 A1)."""

E0, N0 = 700_000.0, 4_400_000.0
"""El origen de los casos, en absolutas de un CRS proyectado (a 4,4 Mm, como los de la 006)."""

CONE_APEX = (E0 + 60.3, N0 + 59.6)
CONE_TOP_M, CONE_SLOPE = 900.0, 0.5


@dataclass(frozen=True)
class Stations:
    s: np.ndarray
    x: np.ndarray
    y: np.ndarray
    vertex: np.ndarray


@dataclass(frozen=True)
class GridSpec:
    west: float
    north: float
    dx: float
    dy: float
    ncols: int
    nrows: int

    def centers(self) -> tuple[np.ndarray, np.ndarray]:
        cols = self.west + (np.arange(self.ncols, dtype=np.float64) + 0.5) * self.dx
        rows = self.north - (np.arange(self.nrows, dtype=np.float64) + 0.5) * self.dy
        x, y = np.meshgrid(cols, rows)
        return x, y


@dataclass(frozen=True)
class Plane:
    z0: float
    gx: float
    gy: float
    x0: float
    y0: float

    def z(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        return self.z0 + self.gx * (np.asarray(x, dtype=np.float64) - self.x0) + self.gy * (np.asarray(y, dtype=np.float64) - self.y0)


@dataclass(frozen=True)
class Transversal:
    name: str
    pk_m: float
    trace: np.ndarray
    """``(2, 2)``: el extremo izquierdo (abscisa 0) y el derecho."""
    tangent: np.ndarray


def _points(trace: Sequence[Sequence[float]] | np.ndarray) -> np.ndarray:
    return np.asarray(trace, dtype=np.float64).reshape(-1, 2)


def _cumulative(points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    delta = np.diff(points, axis=0)
    lengths = np.hypot(delta[:, 0], delta[:, 1])
    unit = delta / lengths[:, None]
    return np.concatenate([[0.0], np.cumsum(lengths)]), lengths, unit


def stations(trace: Sequence[Sequence[float]] | np.ndarray, step_m: float) -> Stations:
    points = _points(trace)
    at, _, unit = _cumulative(points)
    total = float(at[-1])
    steps = [k * step_m for k in range(int(total // step_m) + 1) if k * step_m < total]
    steps = [s for s in steps if np.min(np.abs(at - s)) >= MERGE_M]
    s_all = sorted([(float(s), False) for s in steps] + [(float(s), True) for s in at])
    s_out, x_out, y_out, flags = [], [], [], []
    for s, is_vertex in s_all:
        if is_vertex:
            index = int(np.argmin(np.abs(at - s)))
            x, y = points[index]
        else:
            segment = min(int(np.searchsorted(at, s, side="right")) - 1, len(unit) - 1)
            x, y = points[segment] + (s - at[segment]) * unit[segment]
        s_out.append(s)
        x_out.append(float(x))
        y_out.append(float(y))
        flags.append(is_vertex)
    return Stations(np.array(s_out), np.array(x_out), np.array(y_out), np.array(flags))


def _clip(p: np.ndarray, q: np.ndarray, window: tuple[float, float, float, float]) -> bool:
    """Liang–Barsky: ¿el tramo ``pq`` toca el rectángulo ``window`` = (xmín, ymín, xmáx, ymáx)?"""
    t0, t1 = 0.0, 1.0
    d = q - p
    for pk, qk in ((-d[0], p[0] - window[0]), (d[0], window[2] - p[0]), (-d[1], p[1] - window[1]), (d[1], window[3] - p[1])):
        if pk == 0.0:
            if qk < 0.0:
                return False
            continue
        t = qk / pk
        if pk < 0.0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def trace_problem(trace: Sequence[Sequence[float]] | np.ndarray,
                  window: tuple[float, float, float, float] | None = None) -> str | None:
    points = _points(trace)
    if len({(float(x), float(y)) for x, y in points}) < 2:
        return "too_few_vertices"
    if np.any(np.all(np.diff(points, axis=0) == 0.0, axis=1)):
        return "repeated_vertex"
    if window is not None and not any(_clip(points[i], points[i + 1], window) for i in range(len(points) - 1)):
        return "outside_window"
    return None


def bilinear(grid: GridSpec, values: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    u = (np.asarray(x, dtype=np.float64) - grid.west) / grid.dx - 0.5
    v = (grid.north - np.asarray(y, dtype=np.float64)) / grid.dy - 0.5
    out = np.full(u.shape, np.nan)
    for k in range(u.size):
        uk, vk = float(u.flat[k]), float(v.flat[k])
        if not (0.0 <= uk <= grid.ncols - 1 and 0.0 <= vk <= grid.nrows - 1):
            continue
        c0 = min(int(math.floor(uk)), grid.ncols - 2)
        r0 = min(int(math.floor(vk)), grid.nrows - 2)
        fu, fv = uk - c0, vk - r0
        total = 0.0
        missing = False
        for dr, dc, weight in ((0, 0, (1 - fu) * (1 - fv)), (0, 1, fu * (1 - fv)), (1, 0, (1 - fu) * fv), (1, 1, fu * fv)):
            if weight == 0.0:
                continue
            value = float(values[r0 + dr, c0 + dc])
            if math.isnan(value):
                missing = True
                break
            total += weight * value
        if not missing:
            out.flat[k] = total
    return out


def holes(s: np.ndarray, z: np.ndarray) -> list[tuple[float, float]]:
    found: list[tuple[float, float]] = []
    start: float | None = None
    last = 0.0
    for sk, zk in zip(np.asarray(s, dtype=np.float64).tolist(), np.asarray(z, dtype=np.float64).tolist()):
        if math.isnan(zk):
            start = sk if start is None else start
            last = sk
        elif start is not None:
            found.append((start, last))
            start = None
    if start is not None:
        found.append((start, last))
    return found


def area_between(s: Sequence[float] | np.ndarray, za: Sequence[float] | np.ndarray,
                 zb: Sequence[float] | np.ndarray) -> tuple[float, float]:
    """El área (m²) de ``zb`` por encima y por debajo de ``za`` en las estaciones ``s``, tramo a tramo y con un bucle."""
    above = below = 0.0
    s_list = [float(v) for v in s]
    a_list, b_list = [float(v) for v in za], [float(v) for v in zb]
    for k in range(len(s_list) - 1):
        cotas = (a_list[k], a_list[k + 1], b_list[k], b_list[k + 1])
        if any(math.isnan(v) for v in cotas):
            continue
        h = s_list[k + 1] - s_list[k]
        d0, d1 = b_list[k] - a_list[k], b_list[k + 1] - a_list[k + 1]
        if d0 * d1 < 0.0:
            above += h * max(d0, d1) ** 2 / (2.0 * (abs(d0) + abs(d1)))
            below += h * min(d0, d1) ** 2 / (2.0 * (abs(d0) + abs(d1)))
        else:
            above += h * (max(d0, 0.0) + max(d1, 0.0)) / 2.0
            below += h * (max(-d0, 0.0) + max(-d1, 0.0)) / 2.0
    return above, below


def pk_name(pk_m: float) -> str:
    """El PK redondeado al milímetro (T03: sin redondear, 3,7 + 21·7,3 = 156,99999999999997 daba «P-0+157,.»)."""
    millimetres = int(round(pk_m * 1000.0))
    km, metres, fraction = millimetres // 1_000_000, millimetres // 1000 % 1000, f"{millimetres % 1000:03d}".rstrip("0")
    return f"P-{km}+{metres:03d}" + (f",{fraction}" if fraction else "")


def _tangent(at: np.ndarray, unit: np.ndarray, s: float) -> np.ndarray:
    inner = np.flatnonzero(np.abs(at[1:-1] - s) <= 1e-9)
    if inner.size:
        vertex = int(inner[0]) + 1
        bisector = unit[vertex - 1] + unit[vertex]
        return bisector / math.hypot(*bisector)
    segment = min(max(int(np.searchsorted(at, s, side="right")) - 1, 0), len(unit) - 1)
    return unit[segment]


def series(axis: Sequence[Sequence[float]] | np.ndarray, start_m: float, step_m: float, left_m: float,
           right_m: float) -> list[Transversal]:
    points = _points(axis)
    at, _, unit = _cumulative(points)
    total = float(at[-1])
    if step_m > total:
        raise ValueError(f"el paso ({step_m} m) es mayor que el eje ({total} m)")
    found: list[Transversal] = []
    k = 0
    while start_m + k * step_m <= total + 1e-9:
        pk = start_m + k * step_m
        tangent = _tangent(at, unit, pk)
        segment = min(max(int(np.searchsorted(at, pk, side="right")) - 1, 0), len(unit) - 1)
        centre = points[segment] + (pk - at[segment]) * unit[segment]
        normal = np.array([-tangent[1], tangent[0]])
        trace = np.array([centre + left_m * normal, centre - right_m * normal])
        found.append(Transversal(pk_name(pk), pk, trace, tangent))
        k += 1
    return found


def perpendicular_error_deg(axis: Sequence[Sequence[float]] | np.ndarray, item: Transversal) -> float:
    """El error (°) de la perpendicular del transversal ``item`` respecto de la tangente del eje en su PK (la del tramo; en un vértice,
    la bisectriz): ``|90° − ángulo(tangente, transversal)|``."""
    at, _, unit = _cumulative(_points(axis))
    tangent = _tangent(at, unit, item.pk_m)
    direction = np.asarray(item.trace[1], dtype=np.float64) - np.asarray(item.trace[0], dtype=np.float64)
    cosine = abs(float(np.dot(tangent, direction))) / math.hypot(*direction)
    return abs(90.0 - math.degrees(math.acos(min(1.0, cosine))))


def _touch(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> bool:
    def cross(o: np.ndarray, p: np.ndarray, q: np.ndarray) -> float:
        return float((p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0]))

    def on(o: np.ndarray, p: np.ndarray, q: np.ndarray) -> bool:
        return min(o[0], p[0]) - 1e-12 <= q[0] <= max(o[0], p[0]) + 1e-12 and min(o[1], p[1]) - 1e-12 <= q[1] <= max(o[1], p[1]) + 1e-12

    d1, d2, d3, d4 = cross(c, d, a), cross(c, d, b), cross(a, b, c), cross(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and d1 != 0 and d2 != 0 and ((d3 > 0) != (d4 > 0)) and d3 != 0 and d4 != 0:
        return True
    return any(value == 0 and on(*segment, point) for value, segment, point in
               ((d1, (c, d), a), (d2, (c, d), b), (d3, (a, b), c), (d4, (a, b), d)))


def crossings(items: Sequence[Transversal]) -> list[tuple[float, float]]:
    return [(items[i].pk_m, items[j].pk_m) for i in range(len(items)) for j in range(i + 1, len(items))
            if _touch(items[i].trace[0], items[i].trace[1], items[j].trace[0], items[j].trace[1])]


def cone_z(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    return CONE_TOP_M - CONE_SLOPE * np.hypot(np.asarray(x, dtype=np.float64) - CONE_APEX[0],
                                              np.asarray(y, dtype=np.float64) - CONE_APEX[1])
