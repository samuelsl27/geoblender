# SPDX-License-Identifier: GPL-3.0-or-later
"""El eje de una rampa por guía (spec 032; HU-032-1; plan 032 §5.3.1 y §5.4): por ahora, **el asiento en la cara** (T04; RF-032-04 con la
DIFF-032a; A2), **las curvas horizontales** (T05; RF-032-05; A3) y **la rasante** con sus rellanos y acuerdos y la comprobación del eje 3D
de la 017 (T06; RF-032-06 a 08; A4). La revuelta (A4) y la banda (A5) vienen en las T07 y T08.

**El asiento** (:func:`seat`). La cara es la superficie de la corta **sin rampas por guía** (H-1), una función de los puntos en planta
(:data:`Face`; la de la rejilla del proyecto, :func:`grid_face`, por interpolación bilineal entre centros de celda, la misma regla que la 017).
En cada **estación** de la guía (``0, w, 2w, …`` y la última en su extremo, ``road_axis.stations_for`` de la 017) se busca por la **normal** de
la guía (la del tramo; en un vértice, la bisectriz de las de sus dos tramos) el punto ``c`` de la curva de nivel de la cara a la cota de la
rasante: el último punto de la normal, yendo hacia la roca, con la cara a esa cota o por debajo antes de pasarla (en una berma a su cota, el pie
del banco de encima), y de los cruces que haya, el que deja el eje más cerca de la guía; barrido de :data:`SCAN_M` y bisección. Con la DIFF-032a:

- en «ampliar» (``widen``), el **borde de la banda del lado del hueco** queda en ``c`` desplazado el margen hacia la roca, y el eje, a ``W/2``
  más allá, hacia la roca: toda la banda en desmonte;
- en «dentro» (``inside``), el **borde del lado de la roca** queda en ``c`` desplazado el margen (hacia la roca, la lectura literal de
  RF-032-04; pendiente de Samuel, N-3: el sentido del margen de cada modo está **solo** en :data:`MARGIN_TOWARD_ROCK`), y el eje, a ``W/2``
  hacia el hueco.

La abscisa del eje es la longitud de la poligonal de sus puntos por las estaciones, y la cota, la de la rasante en esa abscisa
(``z₀ + g·s`` hasta la cota tope y luego la tope; los rellanos, las revueltas y los acuerdos, T06 y T07). Como la rasante depende de la longitud
y la longitud del asiento, se itera guía → asiento → longitud → rasante hasta que ninguna abscisa se mueve más de :data:`CONVERGED_M` (1 mm),
con un tope de :data:`MAX_ITERATIONS` vueltas. **Al cruzar la cota de una berma, el asiento salta la berma** (del pie de un banco al del de
encima) en el tramo de ``w`` m que la cruza: es lo que recoge el oráculo de la T01 con la misma regla de estaciones (N-4).

**La roca** es el lado de la guía hacia el que sube la cara (la media, en las estaciones, de la cara a un lado menos la cara al otro, a la
distancia de búsqueda): la rampa no tiene un parámetro de lado.

**Rechazos** (``DesignError``, UI-09; nada se registra): la estación donde la cara no llega a la cota de la rasante a menos de la distancia de
búsqueda (el desvío máximo más el desplazamiento del eje más :data:`REACH_EXTRA_M`; ``des.pit_guide_no_contour``), el asiento que se aparta de
la guía más que el desvío máximo (``des.pit_guide_deviation``, con la estación donde más y el desvío que haría falta, CE-032-02) y el que no
converge (``des.pit_guide_seat_diverges``). Todo en float64, en el **marco local del primer vértice** de la guía (ADR-0005); la guía no se
modifica.

**Las curvas** (:func:`fit_curves`; A3). El eje asentado (la poligonal de sus estaciones) se simplifica a ``margin_m/2`` (Douglas–Peucker
de la 017: así el eje no se aparta del asentado más de la mitad del margen que el asiento dejó entre el borde de la banda y la curva de
nivel) y cada vértice se sustituye por un arco con las reglas de la 017, **llamándolas** (``road_axis.axis_of`` con R, Rmín y ``w`` del
perfil de pista; RF-017-13 y 14): el radio baja al que cabe si las tangentes no caben (aviso ``des.road_radius_reduced``) y, si el que cabe
es menor que Rmín, rechazo con el mensaje de la 017 (``des.road_radius_below_min``, con la capa de la guía, la rampa, el perfil, el vértice
del eje asentado —su estación más uno—, los tramos, el radio que cabría y el lugar): **no baja de Rmín**. ``road_axis.plan_of_line`` da, en
cada estación del eje con curvas, la abscisa del eje asentado que le corresponde y su cota. Un **vértice de revuelta** no se redondea aquí
(A4, T07): el eje se parte en la estación más cercana al vértice de la guía y cada tramo se forma aparte. **Al cruzar una berma** el eje
asentado la salta en un tramo de ``w`` m (N-4): la simplificación a ``margin_m/2`` no borra ese salto, y si en él no cabe Rmín, se rechaza
como cualquier otro vértice.

**La rasante** (:func:`level_line`, :func:`guide_axis`; A4). Sobre la abscisa del eje: ``z₀ + g·s`` fuera de los rellanos; cada rellano
intermedio, horizontal y de su longitud, desde donde la rasante alcanza su cota (o desde su abscisa, si se dio así), en el orden de sus
abscisas; la cota tope con la pendiente g; el rellano final, a la tope; y la tope hasta el final del eje. Con ``kv_m``, cada cambio de
pendiente se une con una parábola de longitud ``kv·|Δg|`` centrada en el vértice, que tiene que caber en los dos tramos que une. La
rasante sin acuerdos es también la **provisional del asiento** (``seat(…, levels=…)``, A2). :func:`guide_axis` la pone **sobre la abscisa
del eje con curvas** (no la cota interpolada de ``plan_of_line``, que no ve los cambios de pendiente) y comprueba el eje con las reglas del
eje 3D de la 017 (``road_gradient.check_axis_3d``, RF-017-18): cada tramo sobre pd avisa (``des.pit_guide_gradient``) y la media sobre pm
avisa (``des.pit_ramp_mean_gradient``) y pide la confirmación de RF-017-17 (``pit_ramp.confirm_mean``, la de la 018); el eje **no se
corrige**. Rechazos: ``des.pit_guide_landing_place``, ``des.pit_guide_axis_short`` y ``des.pit_guide_vertical_curve``.

Python puro (nivel 8): numpy y lo de ``design``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import TYPE_CHECKING

import numpy as np

from ..gis.grid import Grid
from .messages import DesignError
from .params import PIT_GUIDE_MODES, PitRampParam, pitramp_key
from .pit_guide import Guide
from .preview import Notice
from .road_axis import Axis, LinePlan, RadiusBelowMinimum, axis_of, plan_of_line, stations_for
from .road_gradient import check_axis_3d, mean_gradient
from .road_section import sample_terrain

if TYPE_CHECKING:
    from .road_profiles import RoadProfile

__all__ = [
    "CONVERGED_M",
    "MARGIN_TOWARD_ROCK",
    "MAX_ITERATIONS",
    "REACH_EXTRA_M",
    "SCAN_M",
    "CurvedAxis",
    "Face",
    "GuideAxis",
    "LevelLine",
    "PlacedLanding",
    "Seat",
    "VerticalCurve",
    "fit_curves",
    "grid_face",
    "guide_axis",
    "level_line",
    "seat",
]

Face = Callable[[np.ndarray], np.ndarray]
"""La cara de la corta sin rampa: la cota (m) en los puntos absolutos ``(…, 2)`` de planta, de la forma ``(…)``; ``NaN`` sin dato."""

CONVERGED_M = 1e-3
"""La iteración del asiento termina cuando ninguna abscisa del eje se mueve más que esto (m; plan A2)."""
MAX_ITERATIONS = 10
"""El tope de vueltas de la iteración del asiento (plan A2); sin converger, ``des.pit_guide_seat_diverges``."""
SCAN_M = 0.25
"""El paso (m) del barrido de la normal con que se busca la curva de nivel antes de la bisección."""
REACH_EXTRA_M = 10.0
"""Lo que se busca por la normal (m) más allá del desvío máximo y del desplazamiento del eje, para decir el desvío que haría falta."""
MARGIN_TOWARD_ROCK: Mapping[str, float] = MappingProxyType({"widen": 1.0, "inside": 1.0})
"""El sentido del margen de cada modo (+1 hacia la roca, −1 hacia el hueco): **hacia la roca en los dos**, como dice RF-032-04 (0.3). En
«dentro» está pendiente de Samuel (N-3: la propuesta es hacia el hueco); es el único sitio que cambiar."""
_BISECTIONS = 40
"""Las bisecciones del cruce: ``SCAN_M/2⁴⁰`` < 10⁻¹² m."""
_VERTEX_TOL_M = 1e-9
"""Una estación a menos de esto (m) de un vértice interior de la guía está en él (su normal, la bisectriz)."""
_DEVIATION_TOL_M = 1e-9
"""La tolerancia (m) del desvío real frente al máximo."""


@dataclass(frozen=True, slots=True, eq=False)
class Seat:
    """El eje asentado en la cara por estaciones (A2), todo en absolutas float64 de solo lectura: la abscisa de la guía ``sigma`` (m), el punto
    de la guía ``guide`` y su normal unitaria hacia la roca ``normal``, el punto ``contour`` de la curva de nivel, el borde asentado ``edge`` (del
    lado del hueco en «ampliar», del de la roca en «dentro»), el eje ``axis``, su desvío con signo respecto de la guía ``offset`` (m, + hacia la
    roca), la abscisa del eje ``s`` (m) y su cota ``z`` (m); ``iterations``, las vueltas hasta converger; ``rock``, el lado de la roca
    (``"right"`` o ``"left"`` del sentido de la guía); ``mode``, el modo."""

    sigma: np.ndarray
    guide: np.ndarray
    normal: np.ndarray
    contour: np.ndarray
    edge: np.ndarray
    axis: np.ndarray
    offset: np.ndarray
    s: np.ndarray
    z: np.ndarray
    iterations: int
    rock: str
    mode: str

    @property
    def deviation_m(self) -> float:
        """El desvío máximo real del eje respecto de la guía (m; RF-032-19)."""
        return float(np.max(np.abs(self.offset)))

    @property
    def length_m(self) -> float:
        """La longitud del eje asentado (m)."""
        return float(self.s[-1])


def grid_face(surface: np.ndarray, grid: Grid) -> Face:
    """La cara de una superficie de la rejilla ``grid`` (``(nrows, ncols)``, m; ``NaN`` sin dato) por interpolación bilineal entre los cuatro
    centros de celda vecinos (``road_section.sample_terrain``, la regla de la 017; ``NaN`` fuera de los centros). La superficie no se copia ni
    se modifica."""
    values = np.asarray(surface, dtype=np.float64)
    if values.shape != (grid.nrows, grid.ncols):
        raise ValueError(f"la superficie de la cara es de la forma de la rejilla {(grid.nrows, grid.ncols)}, no {values.shape}")

    def face(points: np.ndarray) -> np.ndarray:
        p = np.asarray(points, dtype=np.float64)
        return sample_terrain(values, grid, p[..., 0], p[..., 1])

    return face


def _positive(value: float, what: str, *, zero: bool = False) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0.0 or (number == 0.0 and not zero):
        raise ValueError(f"{what} debe ser un número {'no negativo' if zero else 'positivo'} y finito, no {value!r}")
    return number


def _stations(points: np.ndarray, station_m: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``(σ, puntos, normales a la derecha)`` de las estaciones de la guía (``points``, locales): la normal del tramo; en un vértice interior,
    la bisectriz de las de sus dos tramos."""
    legs = np.diff(points, axis=0)
    lengths = np.hypot(legs[:, 0], legs[:, 1])
    units = legs / lengths[:, None]
    right = np.column_stack([units[:, 1], -units[:, 0]])
    cum = np.concatenate([[0.0], np.cumsum(lengths)])
    sigma = np.array(stations_for(float(cum[-1]), station_m))
    leg = np.clip(np.searchsorted(cum, sigma, side="right") - 1, 0, len(legs) - 1)
    found = points[leg] + (sigma - cum[leg])[:, None] * units[leg]
    normals = right[leg].copy()
    for j in range(1, len(legs)):
        at = np.abs(sigma - cum[j]) <= _VERTEX_TOL_M
        if np.any(at):
            bisector = right[j - 1] + right[j]
            normals[at] = bisector / math.hypot(*bisector)
    return sigma, found, normals


def _rock_side(face: Callable[[np.ndarray], np.ndarray], points: np.ndarray, right: np.ndarray, reach: float) -> float:
    """+1 si la roca (la cara que sube) está a la derecha de la guía, −1 a la izquierda: el signo de la media, en las estaciones y a las
    distancias del barrido hasta ``reach``, de la cara a la derecha menos la cara a la izquierda (solo los pares con dato); +1 si no se puede
    decir (y la búsqueda dirá dónde no hay curva de nivel)."""
    t = np.arange(SCAN_M, reach + SCAN_M / 2, SCAN_M)
    ahead = points[:, None, :] + t[None, :, None] * right[:, None, :]
    behind = points[:, None, :] - t[None, :, None] * right[:, None, :]
    rise = face(ahead) - face(behind)
    finite = rise[np.isfinite(rise)]
    return -1.0 if finite.size and float(np.mean(finite)) < 0.0 else 1.0


def _crossings(face: Callable[[np.ndarray], np.ndarray], points: np.ndarray, normals: np.ndarray, z: np.ndarray, shift: float,
               reach: float) -> np.ndarray:
    """Por estación, el ``t`` de la normal (hacia la roca) de la curva de nivel ``z``: el último punto con la cara ≤ ``z`` antes de pasar de
    ``z``, el que deja el eje (``t + shift``) más cerca de la guía; ``NaN`` si no hay ninguno a ``± reach``. Barrido de :data:`SCAN_M` y
    bisección, a la vez en todas las estaciones."""
    t = np.arange(-reach, reach + SCAN_M / 2, SCAN_M)
    level = face(points[:, None, :] + t[None, :, None] * normals[:, None, :])
    below = level <= z[:, None]
    above = level > z[:, None]
    starts = below[:, :-1] & above[:, 1:]
    cost = np.where(starts, np.abs(t[None, :-1] + shift), np.inf)
    pick = np.argmin(cost, axis=1)
    found = np.isfinite(cost[np.arange(len(z)), pick])
    lo, hi = t[pick].copy(), t[pick + 1].copy()
    for _ in range(_BISECTIONS):
        mid = 0.5 * (lo + hi)
        low = face(points + mid[:, None] * normals) <= z
        lo, hi = np.where(low, mid, lo), np.where(low, hi, mid)
    return np.where(found, lo, np.nan)


def _frozen(array: np.ndarray) -> np.ndarray:
    found = np.array(array, dtype=np.float64)
    found.flags.writeable = False
    return found


def seat(guide: Guide, face: Face, *, gradient_pct: float, deviation_m: float, margin_m: float, half_width_m: float, mode: str,
         station_m: float, levels: Callable[[np.ndarray], np.ndarray] | None = None) -> Seat:
    """El eje de la rampa de ``guide`` asentado en la cara ``face`` (A2 con la DIFF-032a; el método, en el módulo): la rasante sube con
    ``gradient_pct`` (%) desde la cota de arranque de la guía hasta la tope; ``deviation_m``, el desvío máximo del eje respecto de la guía (m);
    ``margin_m``, el margen del borde de la banda (m); ``half_width_m``, el semiancho de la banda ``W/2`` (m); ``mode``, ``"widen"`` («ampliar»)
    o ``"inside"`` («dentro»); ``station_m``, el paso de las estaciones (m, el de la 017); ``levels``, la rasante provisional (la cota en
    cada abscisa del eje; A4: :meth:`LevelLine.at` con ``curves=False``, con sus rellanos), y sin ella ``z₀ + g·s`` hasta la tope. Rechaza con ``des.pit_guide_no_contour``,
    ``des.pit_guide_deviation`` o ``des.pit_guide_seat_diverges``; un valor fuera de su dominio es un error del programa (``ValueError``)."""
    if mode not in PIT_GUIDE_MODES:
        raise ValueError(f"el modo de la rampa por guía es {' o '.join(PIT_GUIDE_MODES)}, no {mode!r}")
    gradient = _positive(gradient_pct, "la pendiente") / 100.0
    allowed = _positive(deviation_m, "el desvío máximo", zero=True)
    margin = _positive(margin_m, "el margen", zero=True)
    half = _positive(half_width_m, "el semiancho de la banda")
    step = _positive(station_m, "el paso de las estaciones")
    origin = np.array(guide.points[0], dtype=np.float64)
    local = np.asarray(guide.points, dtype=np.float64) - origin

    def local_face(points: np.ndarray) -> np.ndarray:
        return np.asarray(face(points + origin), dtype=np.float64)

    start, top = float(guide.start_m), float(guide.top_m)

    def rasante(s: np.ndarray) -> np.ndarray:
        if levels is not None:
            return np.asarray(levels(s), dtype=np.float64)
        return np.minimum(start + gradient * s, top)

    margin_shift = MARGIN_TOWARD_ROCK[mode] * margin
    shift = margin_shift + (half if mode == "widen" else -half)
    reach = allowed + abs(shift) + REACH_EXTRA_M
    sigma, points, right = _stations(local, step)
    side = _rock_side(local_face, points, right, reach)
    normals = side * right
    field = pitramp_key(guide.code, PitRampParam.DEVIATION)
    s = sigma.copy()
    moved = math.inf
    for iteration in range(1, MAX_ITERATIONS + 1):
        z = rasante(s)
        ts = _crossings(local_face, points, normals, z, shift, reach)
        missing = np.flatnonzero(np.isnan(ts))
        if missing.size:
            k = int(missing[0])
            raise DesignError("des.pit_guide_no_contour", obj=f"Rampa «{guide.ramp}»", field=field, value=allowed, profile=guide.ramp,
                              station=k, sigma=round(float(sigma[k]), 3), z=round(float(z[k]), 3), reach=round(reach, 3),
                              **_place(points[k] + origin))
        offset = ts + shift
        axis = points + offset[:, None] * normals
        s_new = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(axis, axis=0).T))])
        moved = float(np.max(np.abs(s_new - s)))
        if moved <= CONVERGED_M:
            k = int(np.argmax(np.abs(offset)))
            if abs(offset[k]) > allowed + _DEVIATION_TOL_M:
                raise DesignError("des.pit_guide_deviation", obj=f"Rampa «{guide.ramp}»", field=field, value=allowed, profile=guide.ramp,
                                  station=k, sigma=round(float(sigma[k]), 3), z=round(float(z[k]), 3),
                                  needed=round(float(abs(offset[k])), 3), **_place(points[k] + origin))
            contour = points + ts[:, None] * normals
            return Seat(_frozen(sigma), _frozen(points + origin), _frozen(normals), _frozen(contour + origin),
                        _frozen(contour + margin_shift * normals + origin), _frozen(axis + origin), _frozen(offset), _frozen(s_new),
                        _frozen(rasante(s_new)), iteration, "right" if side > 0 else "left", mode)
        s = s_new
    raise DesignError("des.pit_guide_seat_diverges", obj=f"Rampa «{guide.ramp}»", field=pitramp_key(guide.code, PitRampParam.GUIDE),
                      value=guide.fid, profile=guide.ramp, iterations=MAX_ITERATIONS, moved=round(moved, 3), tolerance=CONVERGED_M,
                      **_place(guide.points[0]))


def _place(point: np.ndarray) -> dict[str, float]:
    return {"x": round(float(point[0]), 2), "y": round(float(point[1]), 2)}


# --- Las curvas horizontales (A3; T05) -----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class CurvedAxis:
    """El eje de la rampa con sus curvas horizontales (A3; RF-032-05): un tramo por cada trozo del eje asentado entre dos vértices de
    revuelta (uno solo sin revueltas), cada uno un eje de la 017 (``runs``, :class:`~design.road_axis.Axis`: rectas y arcos, sus estaciones
    cada ``w`` m, sus curvas y sus desviaciones) con la línea asentada en sus estaciones (``lines``, :class:`~design.road_axis.LinePlan`: la
    abscisa del eje asentado que corresponde a cada estación y su cota); ``first``, la estación del asiento donde empieza cada tramo;
    ``switchbacks``, la estación del asiento de cada vértice de revuelta (sin redondear: el final de un tramo y el comienzo del siguiente);
    ``simplify_m``, la tolerancia de la simplificación (``margin_m/2``); ``notices``, los avisos de la 017 (``des.road_radius_reduced``) con
    el vértice del eje asentado."""

    runs: tuple[Axis, ...]
    lines: tuple[LinePlan, ...]
    first: tuple[int, ...]
    switchbacks: tuple[int, ...]
    simplify_m: float
    notices: tuple[Notice, ...]

    @property
    def length_m(self) -> float:
        """La longitud del eje con curvas (m): la suma de sus tramos."""
        return math.fsum(run.length_m for run in self.runs)

    @property
    def starts_m(self) -> tuple[float, ...]:
        """La abscisa (m) donde empieza cada tramo en el eje entero."""
        found, at = [], 0.0
        for run in self.runs:
            found.append(at)
            at += run.length_m
        return tuple(found)

    @property
    def curve_count(self) -> int:
        """El número de curvas (sin las revueltas, que son de la T07)."""
        return sum(run.curve_count for run in self.runs)

    @property
    def min_radius_m(self) -> float | None:
        """El radio mínimo real de las curvas (m); ``None`` sin curvas."""
        return min((run.min_radius_m for run in self.runs if run.min_radius_m is not None), default=None)

    @property
    def deviation_m(self) -> float:
        """La desviación máxima (m) del eje con curvas frente al asentado (la de la 017: simplificación más arcos; una cota)."""
        return max(run.deviation_m for run in self.runs)


def _switchback_stations(guide: Guide, seated: Seat, switchbacks: Sequence[int]) -> tuple[int, ...]:
    """La estación del asiento de cada vértice de revuelta (``switchbacks``, sus números en la capa): la de abscisa de la guía más cercana
    al vértice. ``ValueError`` (error del programa: la T07 rechaza antes con su campo) si un número no es un vértice interior de la guía o dos
    caen en la misma estación o en un extremo."""
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(np.asarray(guide.points, dtype=np.float64), axis=0).T))])
    sigma = np.asarray(seated.sigma, dtype=np.float64)
    found: list[int] = []
    for number in switchbacks:
        if number not in guide.numbers[1:-1]:
            raise ValueError(f"la revuelta en el vértice {number!r} no es un vértice interior de la guía {guide.numbers}")
        k = int(np.argmin(np.abs(sigma - cum[guide.numbers.index(number)])))
        if not 0 < k < len(sigma) - 1 or (found and k <= found[-1]):
            raise ValueError(f"la revuelta en el vértice {number} cae en la estación {k} del asiento: en un extremo o en la de otra revuelta")
        found.append(k)
    return tuple(found)


def fit_curves(guide: Guide, seated: Seat, profile: RoadProfile, *, margin_m: float, layer: str, switchbacks: Sequence[int] = ()) -> CurvedAxis:
    """Las curvas horizontales del eje asentado ``seated`` de ``guide`` (A3; RF-032-05; el método, en el módulo) con el radio R, el mínimo
    Rmín y el paso ``w`` del perfil de pista ``profile``: simplificado a ``margin_m/2`` y con las reglas de la 017 (``road_axis.axis_of``),
    partido en los vértices de revuelta ``switchbacks`` (sus números en la capa; no se redondean). ``layer``, el nombre de la capa de la guía
    (para el rechazo). Si en algún vértice solo cabe un radio menor que Rmín, ``DesignError`` ``des.road_radius_below_min`` (el de la 017) con
    el de menor radio de todo el eje; nada se modifica. ``ValueError`` si un valor está fuera de su dominio (un error del programa)."""
    tolerance = _positive(margin_m, "el margen", zero=True) / 2.0
    count = len(seated.sigma)
    breaks = _switchback_stations(guide, seated, switchbacks)
    bounds = (0, *breaks, count - 1)
    axis = np.asarray(seated.axis, dtype=np.float64)
    levels = np.asarray(seated.z, dtype=np.float64)
    runs: list[Axis] = []
    lines: list[LinePlan] = []
    notices: list[Notice] = []
    offenders: list = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        points = axis[a:b + 1]
        try:
            run = axis_of(points, profile.curve_radius_m, profile.min_radius_m, profile.station_step_m, simplify_m=tolerance)
        except RadiusBelowMinimum as error:
            offenders.extend(replace(curve, vertex=curve.vertex + a) for curve in error.offenders)
            continue
        runs.append(run)
        lines.append(plan_of_line(run, np.column_stack([points, levels[a:b + 1]])))
        notices.extend(Notice(item.code, {**item.values, "vertex": int(item.values["vertex"]) + a}) for item in run.notices(guide.ramp))
    if offenders:
        raise RadiusBelowMinimum(offenders, profile.min_radius_m).error(layer=layer, entity=guide.ramp, profile=profile) from None
    return CurvedAxis(tuple(runs), tuple(lines), bounds[:-1], breaks, tolerance, tuple(notices))


# --- La rasante: pendiente, rellanos y acuerdos (A4; T06) ----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PlacedLanding:
    """Un rellano de la rasante, situado (RF-032-06): su número (el orden en que se dio, desde 1; 0 el final), la abscisa donde empieza
    (``start_m``), su longitud de eje y su cota (m); ``final``, si es el rellano final (a la cota tope)."""

    number: int
    start_m: float
    length_m: float
    level_m: float
    final: bool

    @property
    def end_m(self) -> float:
        """La abscisa donde acaba (m)."""
        return self.start_m + self.length_m


@dataclass(frozen=True, slots=True)
class VerticalCurve:
    """Un acuerdo vertical parabólico (RF-032-07): el vértice de la rasante que redondea (``station_m`` y ``level_m``, m), su longitud
    ``kv·|Δg|`` (m, centrada en el vértice) y las pendientes de entrada y de salida (%)."""

    station_m: float
    level_m: float
    length_m: float
    gradient_in_pct: float
    gradient_out_pct: float

    @property
    def start_m(self) -> float:
        """La abscisa donde empieza (m)."""
        return self.station_m - self.length_m / 2.0

    @property
    def end_m(self) -> float:
        """La abscisa donde acaba (m)."""
        return self.station_m + self.length_m / 2.0


@dataclass(frozen=True, slots=True, eq=False)
class LevelLine:
    """La rasante de una rampa por guía sobre la abscisa de su eje (A4; RF-032-06 y 07): de la cota de arranque ``start_m`` a la tope
    ``top_m`` con la pendiente ``gradient_pct`` (%); los vértices de la rasante poligonal (``breaks_s`` y ``breaks_z``, m, de solo lectura;
    el último, el final del eje si se dio su longitud); los rellanos situados, por abscisa y con el final al cabo (``landings``); los acuerdos
    de ``kv_m`` (``curves``; vacío sin ``kv_m``); la abscisa donde se alcanza la tope (``top_station_m``), el final de la rasante pedida
    (``end_m``: la tope más el rellano final) y la longitud que cubre (``length_m``: la del eje, si se dio, o ``end_m``)."""

    start_m: float
    top_m: float
    gradient_pct: float
    kv_m: float | None
    breaks_s: np.ndarray
    breaks_z: np.ndarray
    landings: tuple[PlacedLanding, ...]
    curves: tuple[VerticalCurve, ...]
    top_station_m: float
    end_m: float
    length_m: float

    @property
    def ramp_m(self) -> float:
        """La longitud con pendiente (m): ``(tope − arranque)/g``."""
        return (self.top_m - self.start_m) * 100.0 / self.gradient_pct

    @property
    def landings_m(self) -> float:
        """La longitud de los rellanos intermedios (m)."""
        return math.fsum(item.length_m for item in self.landings if not item.final)

    @property
    def final_m(self) -> float:
        """La longitud del rellano final (m; 0 sin él)."""
        return math.fsum(item.length_m for item in self.landings if item.final)

    def at(self, s: np.ndarray, *, curves: bool = True) -> np.ndarray:
        """La cota de la rasante (m) en las abscisas ``s`` (m; antes del comienzo, la de arranque, y después del final, la tope): la poligonal
        y, con ``curves`` (y ``kv_m``), los acuerdos parabólicos ``z = z_v − g₁·L/2 + g₁·x + Δg·x²/(2L)``, ``x`` desde su comienzo."""
        x = np.asarray(s, dtype=np.float64)
        z = np.interp(x, self.breaks_s, self.breaks_z)
        if not curves:
            return z
        for curve in self.curves:
            g1, g2 = curve.gradient_in_pct / 100.0, curve.gradient_out_pct / 100.0
            inside = (x >= curve.start_m) & (x <= curve.end_m)
            if np.any(inside):
                u = x[inside] - curve.start_m
                z[inside] = curve.level_m - g1 * curve.length_m / 2.0 + g1 * u + (g2 - g1) * u * u / (2.0 * curve.length_m)
        return z


_LEVEL_TOL_M = 1e-9
"""La tolerancia (m) de las abscisas de la rasante: un rellano que empieza a 10⁻⁹ m del final del anterior empieza en él."""
_FLAT_CHANGE = 1e-12
"""Un cambio de pendiente (tanto por uno) menor que esto no es un cambio: no lleva acuerdo."""


def _shown_place(place: Callable[[float], Sequence[float]], s: float) -> dict[str, float]:
    x, y = place(float(s))
    return {"x": round(float(x), 2), "y": round(float(y), 2)}


def _landing_start(landing: object, s: float, z: float, pct: float) -> float:
    """La abscisa donde empieza ``landing`` desde el punto ``(s, z)`` de la rasante: la suya o donde la rasante alcanza su cota."""
    station = getattr(landing, "station", None)
    if station is not None:
        return float(station)
    return s + (float(getattr(landing, "level")) - z) * 100.0 / pct


def level_line(start_m: float, top_m: float, gradient_pct: float, *, landings: Sequence[object] = (), final_landing: object = None,
               kv_m: float | None = None, length_m: float | None = None, ramp: str, code: str,
               place: Callable[[float], Sequence[float]]) -> LevelLine:
    """La rasante de la rampa ``ramp`` (de código ``code``) sobre la abscisa de su eje (A4; RF-032-06 y 07): ``z₀ + g·s`` desde
    ``start_m`` con ``gradient_pct`` (%) fuera de los rellanos; cada rellano intermedio de ``landings`` (``pit_ramp_def.Landing``: su
    longitud y su cota **o** su abscisa), horizontal y de su longitud, desde donde la rasante alcanza su cota (o desde su abscisa), en el
    orden de sus abscisas; la tope ``top_m`` con la pendiente g después del último; el rellano final de ``final_landing``
    (``pit_ramp_def.FinalLanding``), a la tope; con ``length_m`` (la longitud del eje), la tope hasta su final. Con ``kv_m``, cada cambio de
    pendiente se une con una parábola de longitud ``kv·|Δg|`` centrada en el vértice (su pendiente queda entre las dos que une, ≤ g ≤ pd).
    ``place`` da el lugar (x, y absolutos) de una abscisa, para los rechazos (UI-09; nada se registra ni se corrige):
    ``des.pit_guide_landing_place`` (un rellano que empieza dentro del anterior o donde la rasante ya llegó a la tope),
    ``des.pit_guide_axis_short`` (el eje no llega a la tope con su rellano final) y ``des.pit_guide_vertical_curve`` (un acuerdo más largo
    que alguno de los tramos que une). En float64; las abscisas, ``Δz·100/g``, exactas con cifras redondas. ``ValueError`` si un valor está
    fuera de su dominio (un error del programa: la definición ya los comprobó)."""
    start, top = float(start_m), float(top_m)
    pct = _positive(gradient_pct, "la pendiente")
    if not top > start:
        raise ValueError(f"la cota tope ({top}) debe estar por encima de la de arranque ({start})")
    s, z = 0.0, start
    breaks: list[tuple[float, float]] = [(s, z)]
    placed: list[PlacedLanding] = []
    pending = list(enumerate(landings, start=1))
    while pending:
        index = min(range(len(pending)), key=lambda i: (_landing_start(pending[i][1], s, z, pct), pending[i][0]))
        number, landing = pending.pop(index)
        begin = _landing_start(landing, s, z, pct)
        high = s + (top - z) * 100.0 / pct
        if begin < s - _LEVEL_TOL_M or begin >= high - _LEVEL_TOL_M:
            raise DesignError("des.pit_guide_landing_place", obj=f"Rampa «{ramp}»", field=pitramp_key(code, PitRampParam.LANDINGS),
                              value=number, profile=ramp, landing=number, station=round(begin, 3),
                              z=round(z + (begin - s) * pct / 100.0, 3), low=round(s, 3), high=round(high, 3),
                              **_shown_place(place, max(begin, 0.0)))
        begin = max(begin, s)
        given = getattr(landing, "level", None)
        level = float(given) if getattr(landing, "station", None) is None and given is not None else z + (begin - s) * pct / 100.0
        length = _positive(getattr(landing, "length_m"), "la longitud del rellano")
        if begin > s:
            breaks.append((begin, level))
        breaks.append((begin + length, level))
        placed.append(PlacedLanding(number, begin, length, level, False))
        s, z = begin + length, level
    s += (top - z) * 100.0 / pct
    top_station = s
    breaks.append((s, top))
    if final_landing is not None:
        final = _positive(getattr(final_landing, "length_m"), "el largo del rellano final")
        placed.append(PlacedLanding(0, s, final, top, True))
        s += final
        breaks.append((s, top))
    end = covered = s
    if length_m is not None:
        covered = float(length_m)
        if covered < end - _LEVEL_TOL_M:
            raise DesignError("des.pit_guide_axis_short", obj=f"Rampa «{ramp}»", field=pitramp_key(code, PitRampParam.LEVELS), value=top,
                              profile=ramp, length=round(covered, 3), needed=round(end, 3), start=start, gradient=pct,
                              landings=round(math.fsum(item.length_m for item in placed if not item.final), 3),
                              final=round(end - top_station, 3), **_shown_place(place, covered))
        if covered > end + _LEVEL_TOL_M:
            breaks.append((covered, top))
        else:
            covered = end
    bs = np.array([item[0] for item in breaks], dtype=np.float64)
    bz = np.array([item[1] for item in breaks], dtype=np.float64)
    curves: list[VerticalCurve] = []
    if kv_m is not None:
        kv = _positive(kv_m, "el parámetro del acuerdo vertical")
        steps = np.diff(bs)
        slopes = np.diff(bz) / steps
        for i in range(1, len(bs) - 1):
            change = float(slopes[i] - slopes[i - 1])
            if abs(change) <= _FLAT_CHANGE:
                continue
            needed = kv * abs(change)
            available = float(min(steps[i - 1], steps[i]))
            if needed > available + _LEVEL_TOL_M:
                raise DesignError("des.pit_guide_vertical_curve", obj=f"Rampa «{ramp}»", field=pitramp_key(code, PitRampParam.KV), value=kv,
                                  profile=ramp, station=round(float(bs[i]), 3), z=round(float(bz[i]), 3), needed=round(needed, 3),
                                  available=round(available, 3), kv_max=round(available / abs(change), 3),
                                  **_shown_place(place, float(bs[i])))
            curves.append(VerticalCurve(float(bs[i]), float(bz[i]), needed, float(slopes[i - 1] * 100.0), float(slopes[i] * 100.0)))
    return LevelLine(start, top, pct, None if kv_m is None else float(kv_m), _frozen(bs), _frozen(bz), tuple(placed), tuple(curves),
                     top_station, end, covered)


@dataclass(frozen=True, slots=True, eq=False)
class GuideAxis:
    """El eje 3D de una rampa por guía con su rasante (A4; RF-032-06 a 08): ``code`` y ``name`` de la rampa, su perfil de pista
    (``profile``), el eje con curvas (``curved``, :class:`CurvedAxis`), la rasante (``levels``, :class:`LevelLine`), las estaciones del eje
    entero (``stations``, m: las de sus tramos, seguidas, sin repetir la de un vértice de revuelta), sus puntos (``points``, ``(n, 2)``
    absolutos) y su cota (``z``), de solo lectura; los avisos (los de las curvas de la 017, ``des.pit_guide_gradient`` por cada tramo sobre
    pd y ``des.pit_ramp_mean_gradient`` si la media pasa de pm), la pendiente media y la mayor (%) y si la media pasa de pm
    (``mean_exceeded``: la corta no se crea sin ``pit_ramp.confirm_mean``, la confirmación de RF-017-17 de la 018)."""

    code: str
    name: str
    profile: RoadProfile
    curved: CurvedAxis
    levels: LevelLine
    stations: np.ndarray
    points: np.ndarray
    z: np.ndarray
    notices: tuple[Notice, ...]
    mean_gradient_pct: float
    max_gradient_pct: float
    mean_exceeded: bool

    @property
    def length_m(self) -> float:
        """La longitud del eje con curvas (m)."""
        return float(self.stations[-1])

    @property
    def line(self) -> np.ndarray:
        """El eje con su cota por estaciones, ``(n, 3)`` absolutas y de solo lectura: la línea del eje 3D (RF-017-18)."""
        return _frozen(np.column_stack([self.points, self.z]))


def _whole(curved: CurvedAxis) -> tuple[Axis, np.ndarray, np.ndarray]:
    """El eje entero por estaciones: ``(eje, estaciones, puntos)``. Con un tramo, el suyo; con varios (revueltas), una vista del primero con
    las estaciones, los puntos y el azimut de todos seguidos (sin repetir el primero de cada tramo, que es el último del anterior) y sin
    curvas: la que leen las comprobaciones de la 017 (solo estaciones y puntos; las curvas ya cumplen Rmín, A3)."""
    if len(curved.runs) == 1:
        run = curved.runs[0]
        return run, np.asarray(run.stations, dtype=np.float64), np.asarray(run.points, dtype=np.float64)
    stations, points, azimuth = [], [], []
    for k, (run, offset) in enumerate(zip(curved.runs, curved.starts_m)):
        cut = 0 if k == 0 else 1
        stations.append(np.asarray(run.stations, dtype=np.float64)[cut:] + offset)
        points.append(np.asarray(run.points, dtype=np.float64)[cut:])
        azimuth.append(np.asarray(run.azimuth, dtype=np.float64)[cut:])
    s, p = _frozen(np.concatenate(stations)), _frozen(np.concatenate(points))
    whole = replace(curved.runs[0], curves=(), length_m=float(s[-1]), stations=s, points=p, azimuth=_frozen(np.concatenate(azimuth)))
    return whole, s, p


def guide_axis(guide: Guide, curved: CurvedAxis, profile: RoadProfile, *, gradient_pct: float, landings: Sequence[object] = (),
               final_landing: object = None, kv_m: float | None = None) -> GuideAxis:
    """La rasante del eje con curvas ``curved`` de ``guide`` (A4; RF-032-06 a 08; el método, en :func:`level_line`) **sobre su abscisa**
    (no la cota interpolada de ``road_axis.plan_of_line``, que no ve los cambios de pendiente; N-9), desde la cota de arranque de la guía a
    su tope con ``gradient_pct`` (%), los rellanos ``landings``, el rellano final ``final_landing`` y los acuerdos de ``kv_m``; la tope sigue
    hasta el final del eje. Después, la comprobación del eje 3D de la 017 (RF-017-18, ``road_gradient.check_axis_3d`` con el perfil de pista
    ``profile``): cada tramo entre estaciones sobre pd avisa (``des.pit_guide_gradient``, con su abscisa y su lugar) y la media sobre pm
    avisa (``des.pit_ramp_mean_gradient``) y pide la confirmación de RF-017-17 (``mean_exceeded``); **el eje no se corrige**. Los rechazos,
    los de :func:`level_line`, con el lugar en el eje."""
    whole, stations, points = _whole(curved)

    def place(s: float) -> tuple[float, float]:
        return float(np.interp(s, stations, points[:, 0])), float(np.interp(s, stations, points[:, 1]))

    levels = level_line(guide.start_m, guide.top_m, gradient_pct, landings=landings, final_landing=final_landing, kv_m=kv_m,
                        length_m=float(stations[-1]), ramp=guide.ramp, code=guide.code, place=place)
    z = levels.at(stations)
    notices: list[Notice] = list(curved.notices)
    exceeded = False
    for item in check_axis_3d(whole, z, profile, guide.ramp):
        if item.code == "des.road_axis3d_gradient":
            notices.append(Notice("des.pit_guide_gradient", dict(item.values)))
        elif item.code == "des.road_mean_gradient":
            exceeded = True
            notices.append(Notice("des.pit_ramp_mean_gradient", dict(item.values)))
    gradients = np.abs(np.diff(z)) / np.diff(stations)
    return GuideAxis(guide.code, guide.ramp, profile, curved, levels, _frozen(stations), _frozen(points), _frozen(z), tuple(notices),
                     mean_gradient(stations, z) * 100.0, float(gradients.max(initial=0.0)) * 100.0, exceeded)
