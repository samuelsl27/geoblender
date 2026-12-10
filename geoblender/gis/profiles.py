# SPDX-License-Identifier: GPL-3.0-or-later
"""Perfiles de superficies (spec 028; RF-028-01 a 04; plan 028 §5.3 y §5.4 A1 y A2; ADR-0014).

Dominio puro, sin Blender: recibe las superficies ya cargadas (``Raster`` o ``Tin``); quien las lee —por ventana y con su
caché, plan P-2— es ``bl``. Todas las coordenadas son **absolutas** (CRS del proyecto, m, float64), y la abscisa y las cotas,
float64.

- :func:`stations` (A1): las estaciones de una traza; la abscisa es la longitud en planta desde el primer vértice; hay una en
  **cada vértice**, una cada ``step_m`` (``0, step, 2·step, …`` mientras quede antes del final) y una en el extremo; una del paso a
  menos de 1 mm (:data:`MERGE_M`) de un vértice no se añade.
- :func:`validate_trace` (RF-028-03): ``None`` o el :class:`~.reports.Rejection` de una traza con menos de dos vértices distintos
  (también la de longitud nula), con vértices seguidos repetidos o entera fuera de la ventana de trabajo, con la capa, la línea y
  el valor.
- :func:`sample_profile` (A2; RF-028-01, 02 y 04): la cota de cada superficie en cada estación —la bilineal de la rejilla
  (``gis.raster.sample``, D-1) o la lineal del TIN (``gis.tin.sample_tin``)—, NaN donde no hay dato, y los **huecos** de cada
  superficie como intervalos ``(s0, s1)``: la abscisa de la primera y de la última estación de cada racha sin cota. Superficies con
  distinto CRS o datum no se mezclan (``gis.profile_crs_mismatch``).
- :func:`series` (A3; RF-028-07 y 08): los transversales de un eje cada ``step_m`` desde ``start_m``, perpendiculares a la
  tangente (la del tramo; en un vértice interior, la bisectriz), de ``left_m`` a la izquierda a ``right_m`` a la derecha mirando en
  el sentido del eje, con su PK por nombre (:func:`pk_name`, D-8); el longitudinal opcional (la propia traza del eje); y los
  **cruces**, pares de PK de transversales que se tocan o se solapan, que se avisan (``gis.profile_series_crossings``) sin recortar
  ni mover nada. Un paso mayor que el eje se rechaza con su valor (``gis.profile_series_step_too_long``).

- :func:`area_between` (RF-028-14, P3): el área (m²) de una superficie del perfil por encima y por debajo de otra, por trapecios
  entre estaciones consecutivas, partiendo el tramo en el cruce exacto si la diferencia cambia de signo dentro de él; los tramos
  donde a una de las dos le falta la cota no se integran (RF-028-04: los huecos no se unen).

- Lo que pide la herramienta de perfil (spec 028, T09; RF-028-10; A2 y P-2): :func:`trace_window`, las filas y columnas de una
  rejilla que cubren la caja de la traza más una celda (lo que ``bl`` lee por ventana; la bilineal no necesita más), y
  :func:`nearest_line`, la línea más cercana a un punto dentro de una tolerancia (la tecla ``L``).
- Lo que dice el cursor sobre el alzado (spec 028, T10; RF-028-11): :func:`probe`, el :class:`Probe` de una abscisa —X e Y sobre la
  traza y la cota de cada superficie como la dibuja el alzado, NaN en un hueco—. Solo se lee el perfil: el cursor nunca entra en él.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..core.georef import Window
from ..core.i18n import format_number
from .grid import Grid
from .messages import GisError, render
from .raster import Raster, sample
from .reports import Rejection
from .tin import Tin, sample_tin

__all__ = [
    "MERGE_M",
    "Probe",
    "Profile",
    "Series",
    "Stations",
    "Transversal",
    "VERTEX_TOL_M",
    "area_between",
    "nearest_line",
    "pk_name",
    "probe",
    "sample_profile",
    "series",
    "stations",
    "trace_window",
    "validate_trace",
]

MERGE_M = 1e-3
"""Una estación del paso a menos de esto (m) de un vértice no se añade: queda el vértice (plan 028 A1)."""

_PROFILE = "Perfil"
_SERIES = "Serie de perfiles"

VERTEX_TOL_M = 1e-9
"""Un PK a menos de esto (m) de un vértice interior del eje lleva la tangente de la bisectriz (plan 028 A3)."""
_TOUCH_TOL = 1e-12

type NamedSurface = tuple[str, Raster | Tin]
"""Una superficie del perfil con su nombre visible (plan 028 §5.3)."""


@dataclass(frozen=True, slots=True, eq=False)
class Stations:
    """Las estaciones de una traza (A1): abscisa ``s`` (m, longitud en planta desde el primer vértice), ``x`` e ``y`` absolutas
    y ``vertex`` (verdadero en las que son vértices de la traza), cuatro arrays ``(n,)`` en orden de abscisa creciente."""

    s: np.ndarray
    x: np.ndarray
    y: np.ndarray
    vertex: np.ndarray

    def __len__(self) -> int:
        return len(self.s)

    @property
    def xy(self) -> np.ndarray:
        """Las estaciones como ``(n, 2)`` absolutas en float64 (un array nuevo)."""
        return np.column_stack((self.x, self.y))


@dataclass(frozen=True, slots=True, eq=False)
class Profile:
    """Un perfil (A2): sus ``stations``, los ``names`` de sus superficies en el orden pedido, las cotas ``z`` (m, float64, de
    forma ``(superficies, estaciones)``, NaN sin dato) y los ``holes`` de cada superficie: una tupla por superficie con sus
    intervalos ``(s0, s1)``, la abscisa de la primera y de la última estación de cada racha sin cota (RF-028-04)."""

    stations: Stations
    names: tuple[str, ...]
    z: np.ndarray
    holes: tuple[tuple[tuple[float, float], ...], ...]


def _points(trace: object) -> np.ndarray:
    """La traza como ``(k, 2)`` float64 y finita; si no lo es, un error del programa (``ValueError``)."""
    points = np.asarray(trace, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 2:
        raise ValueError(f"la traza es (k, 2) con X e Y absolutas, no {points.shape}")
    if not np.isfinite(points).all():
        raise ValueError("la traza tiene coordenadas que no son finitas")
    return points


def stations(trace: np.ndarray, step_m: float) -> Stations:
    """Las estaciones de ``trace`` (``(k, 2)`` absolutas) cada ``step_m`` m, con los vértices siempre y el final (A1). La traza
    se valida antes (:func:`validate_trace`): una con menos de dos vértices o con un tramo de longitud nula, o un paso que no es
    positivo y finito, son errores del programa (``ValueError``). ``trace`` no se modifica."""
    step = float(step_m)
    if not math.isfinite(step) or step <= 0.0:
        raise ValueError(f"el paso de las estaciones es positivo y finito, no {step_m!r}")
    points = _points(trace)
    if len(points) < 2:
        raise ValueError("la traza necesita al menos dos vértices: valídela antes con validate_trace")
    delta = np.diff(points, axis=0)
    lengths = np.hypot(delta[:, 0], delta[:, 1])
    if not (lengths > 0.0).all():
        raise ValueError("la traza tiene un tramo de longitud nula: valídela antes con validate_trace")
    unit = delta / lengths[:, None]
    at = np.concatenate([[0.0], np.cumsum(lengths)])
    total = float(at[-1])
    steps = np.arange(int(total // step) + 1, dtype=np.float64) * step
    steps = steps[steps < total]
    after = np.clip(np.searchsorted(at, steps), 0, len(at) - 1)
    before = np.clip(after - 1, 0, len(at) - 1)
    nearest = np.minimum(np.abs(at[after] - steps), np.abs(at[before] - steps))
    steps = steps[nearest >= MERGE_M]
    segment = np.minimum(np.searchsorted(at, steps, side="right") - 1, len(unit) - 1)
    along = points[segment] + (steps - at[segment])[:, None] * unit[segment]
    s_all = np.concatenate([steps, at])
    xy_all = np.concatenate([along, points])
    is_vertex = np.concatenate([np.zeros(len(steps), dtype=bool), np.ones(len(at), dtype=bool)])
    order = np.lexsort((is_vertex, s_all))
    return Stations(s_all[order], xy_all[order, 0].copy(), xy_all[order, 1].copy(), is_vertex[order])


def _touches(p: np.ndarray, q: np.ndarray, window: Window) -> bool:
    """Liang–Barsky: ¿el tramo ``pq`` toca el rectángulo de ``window``?"""
    t0, t1 = 0.0, 1.0
    dx, dy = float(q[0] - p[0]), float(q[1] - p[1])
    for pk, qk in ((-dx, float(p[0]) - window.xmin), (dx, window.xmax - float(p[0])),
                   (-dy, float(p[1]) - window.ymin), (dy, window.ymax - float(p[1]))):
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


def _xy_text(x: float, y: float) -> str:
    return f"X {format_number(x, 2)}  Y {format_number(y, 2)}"


def _box_text(xmin: float, ymin: float, xmax: float, ymax: float) -> str:
    return (f"X {format_number(xmin, 2)} a {format_number(xmax, 2)}, "
            f"Y {format_number(ymin, 2)} a {format_number(ymax, 2)}")


def validate_trace(trace: np.ndarray, window: Window | None, *, layer: str, line: int) -> Rejection | None:
    """``None`` si ``trace`` (``(k, 2)`` absolutas) vale para un perfil; si no, su :class:`~.reports.Rejection` (RF-028-03) con
    la línea ``line`` como fila y el texto con la capa ``layer``, la línea y el valor, en este orden de comprobación:

    - ``gis.profile_trace_too_few_vertices``: menos de dos vértices distintos (también la de longitud nula); el valor, cuántos;
    - ``gis.profile_trace_repeated_vertex``: dos vértices seguidos iguales; el valor, el número (desde 1) del que repite;
    - ``gis.profile_trace_outside_window``: ningún tramo toca ``window`` (no se comprueba con ``None``); el valor, la caja de
      la traza.

    Una traza que no es ``(k, 2)`` o con coordenadas no finitas es un error del programa (``ValueError``)."""
    points = _points(trace)
    distinct = len(np.unique(points, axis=0)) if len(points) else 0
    if distinct < 2:
        code = "gis.profile_trace_too_few_vertices"
        return Rejection(line, render(code, layer=layer, row=line, value=distinct), code)
    repeated = np.flatnonzero(np.all(np.diff(points, axis=0) == 0.0, axis=1))
    if repeated.size:
        index = int(repeated[0]) + 1
        code = "gis.profile_trace_repeated_vertex"
        text = render(code, layer=layer, row=line, value=index + 1,
                      xy=_xy_text(float(points[index, 0]), float(points[index, 1])))
        return Rejection(line, text, code)
    if window is not None and not any(_touches(points[i], points[i + 1], window) for i in range(len(points) - 1)):
        code = "gis.profile_trace_outside_window"
        low, high = points.min(axis=0), points.max(axis=0)
        text = render(code, layer=layer, row=line,
                      value=_box_text(float(low[0]), float(low[1]), float(high[0]), float(high[1])),
                      window=_box_text(window.xmin, window.ymin, window.xmax, window.ymax))
        return Rejection(line, text, code)
    return None


def _reference(name: str, surface: Raster | Tin) -> tuple[str, str]:
    """El CRS y la referencia vertical de una superficie como se comparan y se leen («EPSG:25830», «EPSG:5782» o «Nombre
    (nota)»): los del ráster, o los del ``meta`` del fichero del TIN, que nunca se suponen (``gis.profile_surface_crs_undeclared``)."""
    if isinstance(surface, Raster):
        vertical = surface.vertical
        if vertical.epsg is not None:
            label = f"EPSG:{vertical.epsg}"
        else:
            label = f"{vertical.name} ({vertical.note})" if vertical.note else vertical.name
        return f"EPSG:{surface.crs.epsg}", label
    crs, vertical_label = surface.meta.get("crs_epsg"), surface.meta.get("vertical")
    if isinstance(crs, bool) or not isinstance(crs, int) or not isinstance(vertical_label, str) or not vertical_label:
        raise GisError("gis.profile_surface_crs_undeclared", obj=name, field="crs", value=None, name=name)
    return f"EPSG:{crs}", vertical_label


def _holes(s: np.ndarray, z: np.ndarray) -> tuple[tuple[float, float], ...]:
    """Las rachas de NaN de ``z`` como ``(abscisa de la primera, abscisa de la última)`` (RF-028-04)."""
    missing = np.isnan(z)
    if not missing.any():
        return ()
    edges = np.diff(np.concatenate([[0], missing.astype(np.int8), [0]]))
    starts, stops = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1) - 1
    return tuple((float(s[a]), float(s[b])) for a, b in zip(starts, stops, strict=True))


def sample_profile(stations: Stations, surfaces: Sequence[NamedSurface]) -> Profile:
    """El perfil de ``surfaces`` (``(nombre, Raster | Tin)``, en el orden en que se dibujan) en ``stations`` (A2): la bilineal
    de cada rejilla (``gis.raster.sample``, D-1; NaN si le falta un vecino) y la lineal de cada TIN (``gis.tin.sample_tin``; NaN
    fuera), con sus huecos (RF-028-04). Coste O(n·N). Error para el usuario: ``gis.profile_crs_mismatch`` si dos superficies
    difieren en CRS o en referencia vertical, y ``gis.profile_surface_crs_undeclared`` si un TIN no los declara (RF-028-02). Sin
    superficies (``ValueError``) o con una que no es ``Raster`` ni ``Tin`` (``TypeError``), un error del programa. Nada de lo
    recibido se modifica."""
    if not isinstance(stations, Stations):
        raise TypeError(f"sample_profile: se esperaban Stations, no {type(stations).__name__}")
    items = list(surfaces)
    if not items:
        raise ValueError("sample_profile: un perfil necesita al menos una superficie")
    for item in items:
        if (not isinstance(item, tuple) or len(item) != 2 or not isinstance(item[0], str)
                or not isinstance(item[1], Raster | Tin)):
            raise TypeError("sample_profile: cada superficie es (nombre, Raster | Tin)")
    first_name, first_surface = items[0]
    first_crs, first_vertical = _reference(first_name, first_surface)
    for name, surface in items[1:]:
        crs, vertical = _reference(name, surface)
        if crs != first_crs:
            raise GisError("gis.profile_crs_mismatch", obj=_PROFILE, field="crs", value=crs, first=first_name,
                           name=name, detail=f"CRS {first_crs} frente a {crs}")
        if vertical != first_vertical:
            raise GisError("gis.profile_crs_mismatch", obj=_PROFILE, field="vertical", value=vertical, first=first_name,
                           name=name, detail=f"referencia vertical {first_vertical} frente a {vertical}")
    xy = stations.xy
    z = np.empty((len(items), len(stations)), dtype=np.float64)
    for row, (_name, surface) in enumerate(items):
        z[row] = sample(surface, xy, method="bilinear") if isinstance(surface, Raster) else sample_tin(surface, xy)
    holes = tuple(_holes(stations.s, z[row]) for row in range(len(items)))
    return Profile(stations, tuple(name for name, _ in items), z, holes)


# --- El área entre dos superficies (RF-028-14, P3) -------------------------------------------------------------------------------


def _surface_index(profile: Profile, index: object, field: str) -> int:
    """``index`` como número de superficie de ``profile``; uno que el perfil no tiene es ``gis.profile_area_surface_missing``."""
    if isinstance(index, bool) or not isinstance(index, int | np.integer):
        raise TypeError(f"area_between: el número de superficie «{field}» es un entero, no {index!r}")
    number = int(index)
    if not 0 <= number < len(profile.names):
        surfaces = ", ".join(f"{k} «{name}»" for k, name in enumerate(profile.names))
        raise GisError("gis.profile_area_surface_missing", obj=_PROFILE, field=field, value=number, surfaces=surfaces)
    return number


def area_between(profile: Profile, a: int, b: int) -> tuple[float, float]:
    """El área (m², CALCULADO) de la superficie ``b`` de ``profile`` por encima y por debajo de la superficie ``a`` (la primera
    elegida), como ``(above_m2, below_m2)``, las dos no negativas (RF-028-14). En cada tramo entre estaciones consecutivas la
    diferencia ``d = z_b − z_a`` es lineal en la abscisa: si no cambia de signo, su trapecio va entero a un lado; si cambia, el
    tramo se parte en el cruce exacto, ``s_k + h·d_k / (d_k − d_{k+1})``, y cada triángulo va a su lado. Un tramo con una de las
    cuatro cotas sin dato no se integra (RF-028-04). Coste O(n).

    Errores para el usuario: ``gis.profile_area_same_surface`` (``a == b``) y ``gis.profile_area_surface_missing`` (un número que
    el perfil no tiene; también uno negativo). Un número que no es entero es un error del programa (``TypeError``). Nada de lo
    recibido se modifica."""
    if not isinstance(profile, Profile):
        raise TypeError(f"area_between: se esperaba un Profile, no {type(profile).__name__}")
    first, second = _surface_index(profile, a, "a"), _surface_index(profile, b, "b")
    if first == second:
        raise GisError("gis.profile_area_same_surface", obj=_PROFILE, field="b", value=profile.names[second])
    s = np.asarray(profile.stations.s, dtype=np.float64)
    d = np.asarray(profile.z[second], dtype=np.float64) - np.asarray(profile.z[first], dtype=np.float64)
    d0, d1, h = d[:-1], d[1:], np.diff(s)
    known = ~(np.isnan(d0) | np.isnan(d1))
    d0, d1, h = d0[known], d1[known], h[known]
    crossing = d0 * d1 < 0.0
    same = ~crossing
    above = float(np.sum(h[same] * (np.maximum(d0[same], 0.0) + np.maximum(d1[same], 0.0)) / 2.0))
    below = float(np.sum(h[same] * (np.maximum(-d0[same], 0.0) + np.maximum(-d1[same], 0.0)) / 2.0))
    c0, c1, ch = d0[crossing], d1[crossing], h[crossing]
    if ch.size:
        x = ch * c0 / (c0 - c1)
        first_part, second_part = x * np.abs(c0) / 2.0, (ch - x) * np.abs(c1) / 2.0
        starts_above = c0 > 0.0
        above += float(np.sum(np.where(starts_above, first_part, second_part)))
        below += float(np.sum(np.where(starts_above, second_part, first_part)))
    return above, below


# --- La serie desde un eje (A3; RF-028-07 y 08) ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Transversal:
    """Un perfil transversal de una serie: su ``name`` (el PK, «P-0+050», D-8), su ``pk_m`` (la abscisa en el eje, m), su
    ``trace`` ``(2, 2)`` absoluta, del extremo izquierdo —su abscisa 0— al derecho mirando en el sentido del eje, y la
    ``tangent`` unitaria del eje en ese PK (la del tramo; en un vértice interior, la bisectriz)."""

    name: str
    pk_m: float
    trace: np.ndarray
    tangent: np.ndarray


@dataclass(frozen=True, slots=True, eq=False)
class Series:
    """Una serie de perfiles desde un eje (RF-028-07): los ``profiles`` transversales en orden de PK, el ``longitudinal`` (la
    traza del eje, ``(k, 2)``, o ``None`` si no se pidió), los ``crossings`` (pares ``(pk_a, pk_b)`` de transversales que se
    tocan o se solapan, RF-028-08) y ``length_m``, la longitud del eje en planta."""

    profiles: tuple[Transversal, ...]
    longitudinal: np.ndarray | None
    crossings: tuple[tuple[float, float], ...]
    length_m: float

    @property
    def warnings(self) -> tuple[str, ...]:
        """Los avisos en español: ``gis.profile_series_crossings`` con los PK de cada par que se corta, o nada."""
        if not self.crossings:
            return ()
        pairs = "; ".join(f"{pk_name(a)} / {pk_name(b)}" for a, b in self.crossings)
        return (render("gis.profile_series_crossings", value=pairs),)


def pk_name(pk_m: float) -> str:
    """El nombre de un transversal por su PK (D-8): «P-<km>+<metros con tres cifras>» y, si los hay, los milímetros tras una coma
    sin ceros al final («P-0+050», «P-1+250,5»). Se redondea al milímetro (999,9996 m es «P-1+000»)."""
    value = float(pk_m)
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"un PK es una abscisa finita y no negativa, no {pk_m!r}")
    km, rest = divmod(round(value * 1000.0), 1_000_000)
    metres, millimetres = divmod(rest, 1000)
    fraction = f"{millimetres:03d}".rstrip("0")
    return f"P-{km}+{metres:03d}" + (f",{fraction}" if fraction else "")


def _finite(name: str, value: float) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"series: {name} es un número finito, no {value!r}")
    return number


def _cross(o: np.ndarray, p: np.ndarray, q: np.ndarray) -> np.ndarray:
    """El producto vectorial ``(p − o) × (q − o)`` por filas (``(m, 2)`` cada uno)."""
    return (p[:, 0] - o[:, 0]) * (q[:, 1] - o[:, 1]) - (p[:, 1] - o[:, 1]) * (q[:, 0] - o[:, 0])


def _on(o: np.ndarray, p: np.ndarray, q: np.ndarray) -> np.ndarray:
    """¿``q`` está en la caja del tramo ``op``? (con :data:`_TOUCH_TOL`), por filas."""
    low, high = np.minimum(o, p) - _TOUCH_TOL, np.maximum(o, p) + _TOUCH_TOL
    return np.all((low <= q) & (q <= high), axis=1)


def _crossings(pks: np.ndarray, traces: np.ndarray) -> tuple[tuple[float, float], ...]:
    """Los pares de transversales (``traces`` ``(m, 2, 2)``) que se cortan, se tocan o se solapan en línea: O(m²) (A3)."""
    if len(traces) < 2:
        return ()
    i, j = np.triu_indices(len(traces), k=1)
    a, b, c, d = traces[i, 0], traces[i, 1], traces[j, 0], traces[j, 1]
    d1, d2, d3, d4 = _cross(c, d, a), _cross(c, d, b), _cross(a, b, c), _cross(a, b, d)
    proper = (((d1 > 0) != (d2 > 0)) & (d1 != 0) & (d2 != 0) & ((d3 > 0) != (d4 > 0)) & (d3 != 0) & (d4 != 0))
    touch = (((d1 == 0) & _on(c, d, a)) | ((d2 == 0) & _on(c, d, b)) | ((d3 == 0) & _on(a, b, c))
             | ((d4 == 0) & _on(a, b, d)))
    hit = np.flatnonzero(proper | touch)
    return tuple((float(pks[i[k]]), float(pks[j[k]])) for k in hit)


def series(axis: np.ndarray, start_m: float, step_m: float, left_m: float, right_m: float, *,
           longitudinal: bool = False) -> Series:
    """La serie de perfiles de ``axis`` (``(k, 2)`` absolutas, validado antes con :func:`validate_trace`) (A3; RF-028-07 y 08):
    un transversal en cada PK ``start_m + n·step_m`` hasta el final del eje, de ``left_m`` m a la izquierda a ``right_m`` m a la
    derecha, perpendicular a la tangente; con ``longitudinal``, la traza del eje como perfil longitudinal. Los transversales que se
    tocan se **avisan** (:attr:`Series.warnings`), sin recortarlos ni moverlos.

    Errores para el usuario: ``gis.profile_series_step_too_long`` (el paso es mayor que el eje; el valor, el paso) y
    ``gis.profile_series_start_outside_axis`` (la abscisa inicial fuera de 0 a la longitud del eje). Un eje con menos de dos
    vértices o un tramo de longitud nula, un paso que no es positivo, semianchos negativos o los dos nulos, o valores no finitos,
    son errores del programa (``ValueError``). ``axis`` no se modifica."""
    start, step = _finite("start_m", start_m), _finite("step_m", step_m)
    left, right = _finite("left_m", left_m), _finite("right_m", right_m)
    if step <= 0.0:
        raise ValueError(f"series: el paso es positivo, no {step_m!r}")
    if left < 0.0 or right < 0.0 or left + right == 0.0:
        raise ValueError(f"series: los semianchos son no negativos y no nulos los dos, no {left_m!r} y {right_m!r}")
    points = _points(axis)
    if len(points) < 2:
        raise ValueError("series: el eje necesita al menos dos vértices: valídelo antes con validate_trace")
    delta = np.diff(points, axis=0)
    lengths = np.hypot(delta[:, 0], delta[:, 1])
    if not (lengths > 0.0).all():
        raise ValueError("series: el eje tiene un tramo de longitud nula: valídelo antes con validate_trace")
    unit = delta / lengths[:, None]
    at = np.concatenate([[0.0], np.cumsum(lengths)])
    total = float(at[-1])
    shown_length = round(total, 3)
    if step > total:
        raise GisError("gis.profile_series_step_too_long", obj=_SERIES, field="step_m", value=step, length=shown_length)
    if start < 0.0 or start > total + VERTEX_TOL_M:
        raise GisError("gis.profile_series_start_outside_axis", obj=_SERIES, field="start_m", value=start,
                       length=shown_length)
    count = int(math.floor((total + VERTEX_TOL_M - start) / step)) + 1
    while start + count * step <= total + VERTEX_TOL_M:
        count += 1
    while count > 1 and start + (count - 1) * step > total + VERTEX_TOL_M:
        count -= 1
    pks = start + np.arange(count, dtype=np.float64) * step
    segment = np.clip(np.searchsorted(at, pks, side="right") - 1, 0, len(unit) - 1)
    centres = points[segment] + (pks - at[segment])[:, None] * unit[segment]
    tangents = unit[segment].copy()
    inner = at[1:-1]
    if len(inner):
        near = np.abs(pks[:, None] - inner[None, :]) <= VERTEX_TOL_M
        for row in np.flatnonzero(near.any(axis=1)):
            vertex = int(np.argmax(near[row])) + 1
            bisector = unit[vertex - 1] + unit[vertex]
            norm = math.hypot(float(bisector[0]), float(bisector[1]))
            tangents[row] = bisector / norm if norm > 0.0 else unit[vertex - 1]
    normals = np.column_stack((-tangents[:, 1], tangents[:, 0]))
    traces = np.stack((centres + left * normals, centres - right * normals), axis=1)
    found = tuple(Transversal(pk_name(float(pk)), float(pk), traces[n].copy(), tangents[n].copy())
                  for n, pk in enumerate(pks))
    return Series(found, points.copy() if longitudinal else None, _crossings(pks, traces), total)


# --- Lo que pide la herramienta de perfil (spec 028, T09; RF-028-10; A2 y P-2) ----------------------------------------------------


def trace_window(grid: Grid, low: Sequence[float], high: Sequence[float], *, margin: int = 1) -> tuple[slice, slice]:
    """Las filas y las columnas de ``grid`` (``slice`` sin paso, fila 0 al norte) de las celdas que tocan la caja absoluta de ``low``
    (X e Y mínimas) a ``high`` (máximas), más ``margin`` celdas a cada lado, recortadas a la rejilla: lo que se lee por ventana para
    muestrear la traza (con una celda más, la bilineal de cada estación tiene sus cuatro centros). Una caja fuera de la rejilla da la
    celda más cercana (nunca una ventana vacía: lo de fuera se muestrea como NaN). Una caja o un margen imposibles, ``ValueError``."""
    west, south, east, north = (float(value) for value in (*low[:2], *high[:2]))
    if not all(math.isfinite(value) for value in (west, south, east, north)) or east < west or north < south:
        raise ValueError(f"la caja de la traza va de su mínimo a su máximo, finitos, no de {(west, south)!r} a {(east, north)!r}")
    if isinstance(margin, bool) or not isinstance(margin, int) or margin < 0:
        raise ValueError(f"el margen de la ventana es un número de celdas no negativo, no {margin!r}")

    def span(start: float, stop: float, size: int) -> slice:
        first = math.floor(start) - margin
        last = math.floor(stop) + 1 + margin
        first, last = max(first, 0), min(last, size)
        if first >= last:  # entera fuera: la celda más cercana
            first = min(max(first, 0), size - 1)
            last = first + 1
        return slice(first, last)

    cols = span((west - grid.west) / grid.dx, (east - grid.west) / grid.dx, grid.ncols)
    rows = span((grid.north - north) / grid.dy, (grid.north - south) / grid.dy, grid.nrows)
    return rows, cols


def nearest_line(lines: Sequence[np.ndarray], point: Sequence[float], tolerance_m: float) -> int | None:
    """El índice en ``lines`` (polilíneas ``(k, 2)`` absolutas, ``k`` ≥ 1) de la más cercana en planta a ``point`` (X e Y) si está a
    ``tolerance_m`` o menos (la distancia a sus tramos o, con un solo vértice, a él); con dos igual de cerca, la primera; ``None`` si
    ninguna lo está o no hay líneas. Una tolerancia que no es positiva y finita, ``ValueError``."""
    tolerance = float(tolerance_m)
    if not math.isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError(f"la tolerancia es positiva y finita, no {tolerance_m!r}")
    p = np.asarray(point, dtype=np.float64)[:2]
    best: tuple[float, int] | None = None
    for index, line in enumerate(lines):
        points = _points(line)
        if not len(points):
            continue
        a, b = points[:-1], points[1:]
        if not len(a):
            distance = float(np.hypot(*(points[0] - p)))
        else:
            d = b - a
            length2 = np.einsum("ij,ij->i", d, d)
            t = np.where(length2 > 0.0, np.einsum("ij,ij->i", p - a, d) / np.where(length2 > 0.0, length2, 1.0), 0.0)
            closest = a + np.clip(t, 0.0, 1.0)[:, None] * d
            distance = float(np.min(np.hypot(closest[:, 0] - p[0], closest[:, 1] - p[1])))
        if distance <= tolerance and (best is None or distance < best[0]):
            best = (distance, index)
    return None if best is None else best[1]


# --- Lo que dice el cursor sobre el alzado (spec 028, T10; RF-028-11) ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Probe:
    """Lo que dice el cursor en la abscisa ``s`` (m) de un perfil: ``x`` e ``y`` absolutas sobre la traza y, por superficie (``names``,
    en el orden del perfil), su cota ``z`` (m, float64; NaN sin dato)."""

    s: float
    x: float
    y: float
    names: tuple[str, ...]
    z: tuple[float, ...]


def probe(profile: Profile, s_m: float) -> Probe | None:
    """El :class:`Probe` de ``profile`` en la abscisa ``s_m`` (RF-028-11): X e Y, lineales entre las dos estaciones que la rodean (las
    estaciones incluyen cada vértice, así que caen sobre la traza), y cada cota, **la del alzado**: la lineal entre esas dos estaciones,
    NaN si a una le falta (el alzado no une a través de un hueco, RF-028-04); en una estación, sus valores tal cual. Fuera de la primera
    y la última abscisa, ``None``; una abscisa que no es finita, ``ValueError``. Coste O(log n); ``profile`` no se modifica."""
    s = float(s_m)
    if not math.isfinite(s):
        raise ValueError(f"la abscisa del cursor es finita, no {s_m!r}")
    at = np.asarray(profile.stations.s, dtype=np.float64)
    if not len(at) or s < float(at[0]) or s > float(at[-1]):
        return None
    z = np.asarray(profile.z, dtype=np.float64)
    right = int(np.searchsorted(at, s, side="left"))
    if right < len(at) and float(at[right]) == s:
        x, y = float(profile.stations.x[right]), float(profile.stations.y[right])
        return Probe(s, x, y, tuple(profile.names), tuple(float(value) for value in z[:, right]))
    left = right - 1
    t = (s - float(at[left])) / (float(at[right]) - float(at[left]))

    def between(values: np.ndarray) -> float:
        a, b = float(values[left]), float(values[right])
        return a + (b - a) * t

    heights = tuple(between(row) if math.isfinite(row[left]) and math.isfinite(row[right]) else math.nan for row in z)
    return Probe(s, between(profile.stations.x), between(profile.stations.y), tuple(profile.names), heights)
