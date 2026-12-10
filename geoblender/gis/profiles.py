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

La serie (A3) y el área entre dos superficies (P3) llegan en las tareas T03 y T04 de la 028.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..core.georef import Window
from ..core.i18n import format_number
from .messages import GisError, render
from .raster import Raster, sample
from .reports import Rejection
from .tin import Tin, sample_tin

__all__ = [
    "MERGE_M",
    "Profile",
    "Stations",
    "sample_profile",
    "stations",
    "validate_trace",
]

MERGE_M = 1e-3
"""Una estación del paso a menos de esto (m) de un vértice no se añade: queda el vértice (plan 028 A1)."""

_PROFILE = "Perfil"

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
