# SPDX-License-Identifier: GPL-3.0-or-later
"""El oráculo a mano de la rampa de la corta por guía (spec 032, T01; HU-032-1 a 3; RF-032-04, 06, 07, 09, 11, 13, 14 y 16;
CE-032-01 a 05; plan 032 §5.4 A2, A4, A5, A6 y A7, con la DIFF-032a y, desde la spec 0.4 (T30), la DIFF-032c y la DIFF-032b).

**Independiente del producto** (no importa nada de ``geoblender``): float64 y fórmulas cerradas, :class:`~fractions.Fraction` en la
rasante, bisección a 10⁻¹² m donde hay que resolver una cota y cuadratura de punto medio de una superficie **exacta punto a punto** donde
hay que integrar un volumen. Lo que construye, en el marco local de cada caso (m; ``x`` al este, ``y`` al norte):

- **La cara de la corta sin rampa** (:class:`PolygonPit`, :class:`StraightWall`, :class:`PlaneFace`): ``S = mín(terreno, escalón(D))``,
  con ``D`` la distancia euclídea al fondo y el escalón de corte de la 013 (*cara primero*, :func:`stair`): ``z₀ + n·h + mín((D − n·a)·tan α,
  h)``, ``a = h/tan α + B``, ``n = ⌊D/a⌋``. Es la corta ascendente de la 018 desde un fondo convexo (las esquinas, redondeadas).
- **La cara general** (:meth:`PolygonPit.general`; RF-032-04 con la DIFF-032c, spec 0.4): la superficie reglada que une los **pies** de los
  bancos en «ampliar» —``z₀ + (h/a)·D`` hasta el pie del último banco; de ahí a la coronación, la cara de ese banco; fuera, el terreno— y la
  que une las **crestas** en «dentro» —del pie del fondo a la cresta del primer banco, su cara; de ahí, ``z₀ + (h/a)·(D + B)`` hasta la
  coronación; fuera, el terreno—. Las dos son lisas (sin el salto de las bermas); la de los pies queda por debajo de ``S`` (toda la banda en
  desmonte) y la de las crestas, por encima (la banda sobre material que se deja). Con un solo banco las dos son la pared misma.
- **El asiento** (:func:`seat`; A2 con la DIFF-032a, la DIFF-032c y la DIFF-032b): estaciones de la guía cada ``w`` m (``0, w, 2w, …`` y la
  última en su extremo, la regla de ``road_axis.stations_for`` de la 017); en cada una, por la normal de la guía (la del tramo; en un vértice,
  la bisectriz), el punto ``c`` de la curva de nivel de la cara que se le dé (la general, en los casos de CE-032-01 y 02) a la cota de la
  rasante: el **último** punto de la normal, yendo hacia la roca, con la cara ``≤ z``, el cruce más cercano a la guía. En «ampliar» (``widen``)
  el **borde del lado del hueco** queda en ``c`` desplazado ``margen`` **hacia la roca** y el eje a ``W/2`` más allá; en «dentro»
  (``inside``) el **borde del lado de la roca** queda en ``c`` desplazado ``margen`` **hacia el hueco** (DIFF-032b) y el eje a ``W/2`` más
  allá, hacia el hueco. La abscisa ``s`` es la longitud de la poligonal del eje por las estaciones y la cota ``z(s)`` la de la rasante; se
  itera guía → asiento → longitud → rasante hasta que ninguna abscisa cambia más de 10⁻¹¹ m. El **desvío** es el del eje respecto de la guía
  por su normal (RF-032-04: «sin que el eje se aparte de la guía más que el desvío máximo»); si alguna estación lo pasa, :class:`SeatRejected`
  con la estación, el lugar y el desvío que haría falta (el mayor). **En la cara escalonada** ``S`` (la de la 0.3), al cruzar la cota de una
  berma el asiento salta la berma (de la cresta del banco de debajo al pie del de encima) en un tramo de ``w`` m; en la general, no.
- **La rasante** (:class:`Grade`; A4): ``z(s) = z₀ + g·s`` fuera de los rellanos; cada rellano, horizontal y de su longitud, empieza donde la
  rasante alcanza su cota; el rellano final, a la cota tope (más allá, horizontal). Con ``kv`` (:meth:`Grade.z_kv`), cada cambio de pendiente se
  une con una parábola de longitud ``kv·|Δg|`` (``g`` en tanto por uno) centrada en el vértice.
- **La revuelta en rellano** (:func:`switchback`; A4): arco de radio de eje ``Re = Ri + W/2 + Δ`` tangente a los dos tramos que llegan al
  vértice, tangente ``T = Re·tan(|δ|/2)``, longitud ``Re·|δ|`` y centro en el lado interior; la isla, el círculo de radio ``Ri`` con ese
  centro, que tiene que quedar sobre la berma de debajo (:meth:`PolygonPit.lowest_on_disc`). La de 180° entre dos tramos antiparalelos a
  ``2·Re``: :func:`hairpin_arc` (``π·Re``). **La revuelta en bombilla** (:func:`bulb`, T29), donde la tangente del arco único no cabe: el
  arco principal de radio ``Re`` alrededor de un centro en la bisectriz interior, unido a cada tramo por una contracurva de radio ``Rc``
  tangente al tramo y, por fuera, al círculo principal, en el marco del tramo de llegada y por simetría respecto de la bisectriz; el centro,
  con la regla de :func:`bulb_distance`; su banda, :func:`bulb_band_area`.
- **La banda** (A5): ``W`` en recta (``W·L``), ``Ri`` a ``Re + W/2`` en la revuelta (``|δ|/2·((Re + W/2)² − Ri²)``), el apartadero y el
  rellano final, rectángulos de su largo y su ancho (:func:`switchback_band_area`, :func:`rectangle_area`).
- **La inserción dentro de un banco** (:class:`BandPiece`, :func:`inserted`, :func:`volume_m3`; A6 y A7 donde no hay berma por medio): sobre
  la banda, la rasante; fuera, en «ampliar» ``mín(S, mín_q z(q) + tan α·|p − q|)`` y en «dentro» ``máx(S, mín(terreno, máx_q z(q) − tan α·|p
  − q|))``: **la cara de α que arranca en el borde de la banda**, sin escalón (RF-032-09: ninguna cara pasa de α). Exacto punto a punto
  (el óptimo de ``q`` en cada lado de cada pieza, con ``z`` lineal, en forma cerrada) e integrado con cuadratura de punto medio.
- **Las comprobaciones** (A9): el terraplén de una banda que sube sobre una berma llana (:func:`fill_wedge`) y la banda fuera de un límite
  recto (:func:`band_outside`).

Los casos de CE-032-01 a 05, al final (:func:`ce01_pit`, :data:`CE01_GUIDE`…), con valores de prueba **inventados** (ninguno es un valor por
defecto del producto ni sale de un expediente).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

import numpy as np

# --- El perfil de banco de los casos (valores de prueba) -------------------------------------------------------------------------
HEIGHT_M = 10.0
"""Altura de banco (m)."""
FACE_DEG = 60.0
"""Ángulo de cara (°)."""
TAN_FACE = math.sqrt(3.0)
"""``tan 60° = √3``."""
BERM_M = 5.0
"""Berma (m)."""
RUN_M = HEIGHT_M / TAN_FACE + BERM_M
"""Avance de un banco, ``a = h/tan α + B``."""
FLOOR_Z_M = 400.0
"""Cota del fondo de las cortas de los casos (m)."""
BENCHES = 6
"""Bancos de la corta de CE-032-01 (seis de 10 m: del fondo a 400 m al terreno a 460 m)."""
WIDTH_M = 8.0
"""Ancho de la banda, ``W`` (m)."""
GRADIENT = Fraction(1, 10)
"""La pendiente de diseño, ``g = 10 %``, en tanto por uno."""
MARGIN_M = 0.5
"""Margen del borde de la banda (m; DIFF-032a): hacia la roca en «ampliar» y hacia el hueco en «dentro» (DIFF-032b)."""
STATION_M = 5.0
"""Paso de las estaciones de la guía (m)."""
DRIFT_Q = math.sqrt(300.0 / 299.0)
"""``ds/dσ`` del asiento sobre una cara plana con la guía paralela a su rumbo: ``1/√(1 − (g/tan α)²)`` y ``(g/tan α)² = 0,01/3`` (exacto)."""
GENERAL_SLOPE = HEIGHT_M / RUN_M
"""La pendiente de la cara general, ``h/a`` (la del talud general: los pies o las crestas de los bancos, uno cada ``a`` m)."""
GENERAL_DRIFT_Q = 1.0 / math.sqrt(1.0 - (float(GRADIENT) / GENERAL_SLOPE) ** 2)
"""``ds/dσ`` del asiento sobre la cara general plana (la de una pared recta) con la guía paralela a su rumbo: ``1/√(1 − (g·a/h)²)``."""

_ROOT_TOL_M = 1e-12
_SCAN_M = 0.25
_CONVERGED_M = 1e-11


# --- La cara de la corta sin rampa ------------------------------------------------------------------------------------------------


def stair(distance: Any, *, z0: float = FLOOR_Z_M, height: float = HEIGHT_M, tan_face: float = TAN_FACE, berm: float = BERM_M,
          benches: int = BENCHES) -> np.ndarray:
    """La cota de la corta ascendente a la distancia ``distance`` (m, ≥ 0) del fondo: el escalonado de corte de la 013 (*cara primero*)
    de la envolvente ``z₀ + (h/a)·D``, ``z₀ + n·h + mín((D − n·a)·tan α, h)``, sin pasar de ``z₀ + bancos·h`` (el terreno llano)."""
    d = np.maximum(np.asarray(distance, dtype=np.float64), 0.0)
    run = height / tan_face + berm
    n = np.floor(d / run)
    level = z0 + n * height + np.minimum((d - n * run) * tan_face, height)
    return np.minimum(level, z0 + benches * height)


@dataclass(frozen=True)
class PolygonPit:
    """La corta ascendente desde un fondo **convexo** (anillo antihorario ``(k, 2)``, sin repetir el primero) a ``z0``, con ``benches`` bancos
    del perfil de los casos y el terreno llano en su coronación."""

    ring: np.ndarray
    z0: float = FLOOR_Z_M
    benches: int = BENCHES

    def __post_init__(self) -> None:
        ring = np.asarray(self.ring, dtype=np.float64)
        edges = np.roll(ring, -1, axis=0) - ring
        turns = edges[:, 0] * np.roll(edges, -1, axis=0)[:, 1] - edges[:, 1] * np.roll(edges, -1, axis=0)[:, 0]
        if ring.ndim != 2 or ring.shape[1] != 2 or len(ring) < 3 or not np.all(turns > 0):
            raise ValueError("el fondo debe ser un anillo convexo antihorario de al menos tres vértices")
        object.__setattr__(self, "ring", ring)

    @property
    def terrain_z(self) -> float:
        return self.z0 + self.benches * HEIGHT_M

    def distance(self, points: Any) -> np.ndarray:
        """La distancia euclídea (m) de cada punto ``(…, 2)`` al fondo (0 dentro)."""
        p = np.asarray(points, dtype=np.float64)
        a = self.ring
        b = np.roll(a, -1, axis=0)
        best = np.full(p.shape[:-1], np.inf)
        inside = np.ones(p.shape[:-1], dtype=bool)
        for (ax, ay), (bx, by) in zip(a, b):
            ex, ey = bx - ax, by - ay
            px, py = p[..., 0] - ax, p[..., 1] - ay
            u = np.clip((px * ex + py * ey) / (ex * ex + ey * ey), 0.0, 1.0)
            best = np.minimum(best, np.hypot(px - u * ex, py - u * ey))
            inside &= ex * py - ey * px >= 0.0
        return np.where(inside, 0.0, best)

    def surface(self, points: Any) -> np.ndarray:
        """``S`` en cada punto: el escalón de la distancia al fondo."""
        return stair(self.distance(points), z0=self.z0, benches=self.benches)

    def lowest_on_disc(self, center: Any, radius: float) -> float:
        """La cota más baja de ``S`` en el círculo de centro ``center`` y radio ``radius``: ``escalón(máx(D(centro) − r, 0))`` (la distancia
        al fondo baja como mucho 1 m por metro y lo hace hacia él)."""
        d = float(self.distance(np.asarray(center, dtype=np.float64)))
        return float(stair(max(d - radius, 0.0), z0=self.z0, benches=self.benches))

    def general(self, points: Any, mode: str = "widen") -> np.ndarray:
        """La **cara general** en cada punto (DIFF-032c; ver el módulo): en «ampliar» (``widen``), la de los pies, ``z₀ + (h/a)·D`` hasta el pie
        del último banco (``D = (bancos − 1)·a``) y, más allá, ``S`` (la cara de ese banco y el terreno); en «dentro» (``inside``), la de las
        crestas, ``S`` hasta la cresta del primer banco (``D = h/tan α``) y, más allá, ``mín(z₀ + (h/a)·(D + B), terreno)``."""
        d = self.distance(points)
        if mode == "widen":
            return np.where(d <= (self.benches - 1) * RUN_M, self.z0 + GENERAL_SLOPE * d, stair(d, z0=self.z0, benches=self.benches))
        if mode == "inside":
            crest = HEIGHT_M / TAN_FACE
            return np.where(d <= crest, stair(d, z0=self.z0, benches=self.benches),
                            np.minimum(self.z0 + GENERAL_SLOPE * (d + BERM_M), self.terrain_z))
        raise ValueError(f"modo «{mode}»")


@dataclass(frozen=True)
class StraightWall:
    """Una pared recta e indefinida: el fondo a ``z0`` en ``y < 0`` y los bancos del perfil hacia el norte (la roca en ``+y``), con
    ``benches`` bancos y el terreno llano encima. Con ``wide_berm_m``, la berma del primer banco mide eso en lugar de ``B``."""

    z0: float = FLOOR_Z_M
    benches: int = 1
    wide_berm_m: float | None = None

    @property
    def terrain_z(self) -> float:
        return self.z0 + self.benches * HEIGHT_M

    def _distance(self, y: np.ndarray) -> np.ndarray:
        """La distancia equivalente del escalón: ``y`` hasta la berma ancha, que vale como una berma de ``B``."""
        d = np.maximum(y, 0.0)
        if self.wide_berm_m is None:
            return d
        crest = HEIGHT_M / TAN_FACE
        return np.where(d <= crest + self.wide_berm_m, np.minimum(d, crest + BERM_M), d - (self.wide_berm_m - BERM_M))

    def surface(self, points: Any) -> np.ndarray:
        p = np.asarray(points, dtype=np.float64)
        return stair(self._distance(p[..., 1]), z0=self.z0, benches=self.benches)

    def lowest_on_disc(self, center: Any, radius: float) -> float:
        """La cota más baja de ``S`` en el círculo: la de su punto más al sur (``S`` no baja hacia el norte)."""
        c = np.asarray(center, dtype=np.float64)
        return float(self.surface(np.array([c[0], c[1] - radius])))


@dataclass(frozen=True)
class PlaneFace:
    """Un plano inclinado ``z = z_ref + tan α·(p − origin)·n``, con ``n`` el unitario hacia la roca (sin fondo ni terreno)."""

    origin: tuple[float, float]
    rock: tuple[float, float]
    z_ref: float = FLOOR_Z_M
    tan_face: float = TAN_FACE

    def surface(self, points: Any) -> np.ndarray:
        p = np.asarray(points, dtype=np.float64)
        n = np.asarray(self.rock, dtype=np.float64)
        n = n / math.hypot(*n)
        return self.z_ref + self.tan_face * ((p[..., 0] - self.origin[0]) * n[0] + (p[..., 1] - self.origin[1]) * n[1])


# --- La rasante (A4) --------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Grade:
    """La rasante de una rampa: de ``start`` a ``top`` (m) con la pendiente ``gradient`` (tanto por uno), los rellanos intermedios
    ``landings`` (``(cota, longitud)``, cotas crecientes entre ``start`` y ``top``) y el rellano final de ``final`` m. Todo en racionales."""

    start: Fraction
    top: Fraction
    gradient: Fraction = GRADIENT
    landings: tuple[tuple[Fraction, Fraction], ...] = ()
    final: Fraction = Fraction(0)

    def __post_init__(self) -> None:
        if not 0 < self.gradient or not self.top > self.start:
            raise ValueError("la pendiente debe ser positiva y la cota tope mayor que la de arranque")
        levels = [level for level, _ in self.landings]
        if levels != sorted(levels) or any(not self.start < level < self.top for level in levels):
            raise ValueError("los rellanos van en cotas crecientes entre la de arranque y la tope")

    @property
    def ramp_m(self) -> Fraction:
        """La longitud con pendiente, ``(tope − arranque)/g``."""
        return (self.top - self.start) / self.gradient

    @property
    def landings_m(self) -> Fraction:
        return sum((length for _, length in self.landings), Fraction(0))

    @property
    def axis_m(self) -> Fraction:
        """La longitud de eje de la rampa: con pendiente, rellanos y rellano final."""
        return self.ramp_m + self.landings_m + self.final

    def breakpoints(self) -> tuple[tuple[Fraction, Fraction], ...]:
        """Los vértices ``(s, z)`` de la rasante, del arranque al fin del rellano final."""
        found = [(Fraction(0), self.start)]
        s, z = Fraction(0), self.start
        for level, length in self.landings:
            s += (level - z) / self.gradient
            z = level
            found.append((s, z))
            if length:
                s += length
                found.append((s, z))
        s += (self.top - z) / self.gradient
        found.append((s, self.top))
        if self.final:
            found.append((s + self.final, self.top))
        return tuple(found)

    def z(self, s: Any) -> Any:
        """La cota de la rasante en la abscisa ``s`` (exacta con un ``Fraction``; float64 con un número o un array). Más allá del final,
        la cota tope."""
        points = self.breakpoints()
        if isinstance(s, Fraction):
            if s <= 0:
                return self.start
            for (s0, z0), (s1, z1) in zip(points, points[1:]):
                if s <= s1:
                    return z0 + (z1 - z0) * (s - s0) / (s1 - s0)
            return self.top
        xs = np.array([float(p[0]) for p in points])
        zs = np.array([float(p[1]) for p in points])
        return np.interp(np.asarray(s, dtype=np.float64), xs, zs)

    def crossings(self, levels: Sequence[Fraction]) -> tuple[Fraction, ...]:
        """La abscisa donde la rasante alcanza cada cota de ``levels`` (la primera vez)."""
        points = self.breakpoints()
        found = []
        for level in levels:
            for (s0, z0), (s1, z1) in zip(points, points[1:]):
                if z0 < level <= z1:
                    found.append(s0 + (level - z0) * (s1 - s0) / (z1 - z0))
                    break
            else:
                raise ValueError(f"la rasante no alcanza la cota {level}")
        return tuple(found)

    def z_kv(self, s: Fraction, kv: Fraction) -> Fraction:
        """La cota con acuerdos verticales parabólicos (RF-032-07): en cada vértice interior de la rasante con cambio de pendiente ``Δg``, la
        parábola de longitud ``L = kv·|Δg|`` centrada en él, ``z = z_v − g₁·L/2 + g₁·x + Δg·x²/(2L)``, ``x`` desde su comienzo. Exacta."""
        points = self.breakpoints()
        for i in range(1, len(points) - 1):
            (sa, za), (sv, zv), (sb, zb) = points[i - 1], points[i], points[i + 1]
            g1, g2 = (zv - za) / (sv - sa), (zb - zv) / (sb - sv)
            length = kv * abs(g2 - g1)
            if length > min(sv - sa, sb - sv):
                raise ValueError("el acuerdo no cabe en los tramos que une")
            if length and sv - length / 2 <= s <= sv + length / 2:
                x = s - (sv - length / 2)
                return zv - g1 * length / 2 + g1 * x + (g2 - g1) * x * x / (2 * length)
        return self.z(Fraction(s))


# --- El asiento en la cara (A2, DIFF-032a) ----------------------------------------------------------------------------------------


def stations_for(length_m: float, step_m: float) -> np.ndarray:
    """Las abscisas ``0, w, 2w, …`` y la última en el extremo (sin repetirla si es múltiplo de ``w``), como la 017."""
    count = int(math.floor(length_m / step_m + 1e-9))
    found = np.arange(count + 1, dtype=np.float64) * step_m
    if length_m - found[-1] > 1e-9:
        found = np.append(found, length_m)
    else:
        found[-1] = length_m
    return found


def _rock_normal(direction: np.ndarray, rock: str) -> np.ndarray:
    dx, dy = direction
    return np.array([dy, -dx]) if rock == "right" else np.array([-dy, dx])


def guide_stations(guide: Any, step_m: float, rock: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``(σ, puntos, normales hacia la roca)`` de las estaciones de la guía: la normal del tramo; en un vértice interior, la bisectriz de las
    de sus dos tramos. ``rock``: ``"right"`` o ``"left"`` del sentido de la guía."""
    g = np.asarray(guide, dtype=np.float64)
    legs = np.diff(g, axis=0)
    lengths = np.hypot(legs[:, 0], legs[:, 1])
    if len(g) < 2 or np.any(lengths <= 1e-9):
        raise ValueError("la guía necesita dos vértices distintos y ningún tramo nulo")
    units = legs / lengths[:, None]
    normals = np.array([_rock_normal(u, rock) for u in units])
    cum = np.concatenate([[0.0], np.cumsum(lengths)])
    sigma = stations_for(float(cum[-1]), step_m)
    points, found = [], []
    for value in sigma:
        k = int(min(max(np.searchsorted(cum, value, side="right") - 1, 0), len(legs) - 1))
        points.append(g[k] + (value - cum[k]) * units[k])
        n = normals[k]
        for j in range(1, len(legs)):
            if abs(value - cum[j]) <= 1e-9:
                n = normals[j - 1] + normals[j]
                n = n / math.hypot(*n)
                break
        found.append(n)
    return sigma, np.array(points), np.array(found)


@dataclass(frozen=True)
class Seat:
    """El eje asentado por estaciones: abscisa de la guía ``sigma``, punto ``guide`` y normal ``normal`` (hacia la roca), el punto ``contour``
    de la curva de nivel, el borde asentado ``edge`` (del lado del hueco en «ampliar», del de la roca en «dentro»), el eje ``axis``, su desvío
    con signo ``offset`` (hacia la roca, +), la abscisa del eje ``s`` y la cota ``z``; ``iterations``, las vueltas hasta converger."""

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

    @property
    def deviation_m(self) -> float:
        """El desvío máximo real del eje respecto de la guía (m)."""
        return float(np.max(np.abs(self.offset)))

    @property
    def length_m(self) -> float:
        return float(self.s[-1])


class SeatRejected(ValueError):
    """La rampa no se asienta: en la estación ``station`` (en ``point``, el de la guía), el eje tendría que apartarse ``needed_m`` y el
    desvío máximo es ``allowed_m`` (el mayor de los que faltan; ``needed_m`` infinito si la normal no corta la curva de nivel)."""

    def __init__(self, station: int, point: np.ndarray, needed_m: float, allowed_m: float) -> None:
        self.station, self.point, self.needed_m, self.allowed_m = station, point, needed_m, allowed_m
        super().__init__(f"estación {station} en ({point[0]:.3f}, {point[1]:.3f}): hace falta un desvío de {needed_m:.3f} m "
                         f"y el máximo es {allowed_m:.3f} m")


def _crossings(surface: Callable[[np.ndarray], np.ndarray], points: np.ndarray, normals: np.ndarray, z: np.ndarray, shift: float,
               reach: float) -> np.ndarray:
    """Por estación, el ``t`` de la normal donde la curva de nivel ``z`` corta yendo hacia la roca (el último ``t`` con ``S ≤ z`` antes de
    pasar de ``z``), el cruce que deja el eje (``t + shift``) más cerca de la guía; NaN si no hay ninguno en ``±reach``. Barrido de 0,25 m
    y bisección hasta 10⁻¹² m, a la vez en todas las estaciones."""
    t = np.arange(-reach, reach + _SCAN_M / 2, _SCAN_M)
    below = surface(points[:, None, :] + t[None, :, None] * normals[:, None, :]) <= z[:, None]
    starts = below[:, :-1] & ~below[:, 1:]
    cost = np.where(starts, np.abs(t[None, :-1] + shift), np.inf)
    pick = np.argmin(cost, axis=1)
    found = np.isfinite(cost[np.arange(len(z)), pick])
    lo, hi = t[pick].copy(), t[pick + 1].copy()
    while np.max(hi - lo) > _ROOT_TOL_M:
        mid = 0.5 * (lo + hi)
        low = surface(points + mid[:, None] * normals) <= z
        lo, hi = np.where(low, mid, lo), np.where(low, hi, mid)
    return np.where(found, lo, np.nan)


def seat(guide: Any, surface: Callable[[np.ndarray], np.ndarray], grade: Grade, *, step_m: float = STATION_M,
         deviation_m: float, margin_m: float = MARGIN_M, width_m: float = WIDTH_M, mode: str = "widen", rock: str = "right",
         reach_m: float | None = None) -> Seat:
    """El eje asentado (A2 con la DIFF-032a; ver el módulo). ``mode``: ``"widen"`` («ampliar») o ``"inside"`` («dentro»). La curva de nivel se
    busca en la normal a ``± reach_m`` de la guía (por defecto, el desvío más el desplazamiento del eje más 10 m, para poder decir el
    desvío que haría falta), con un barrido de 0,25 m y bisección."""
    if mode not in ("widen", "inside"):
        raise ValueError(f"modo «{mode}»")
    sigma, points, normals = guide_stations(guide, step_m, rock)
    toward = 1.0 if mode == "widen" else -1.0
    shift = toward * (margin_m + width_m / 2)
    reach = deviation_m + abs(shift) + 10.0 if reach_m is None else reach_m
    s = sigma.copy()
    for iteration in range(1, 101):
        z = np.asarray(grade.z(s), dtype=np.float64)
        ts = _crossings(surface, points, normals, z, shift, reach)
        missing = np.nonzero(np.isnan(ts))[0]
        if len(missing):
            raise SeatRejected(int(missing[0]), points[missing[0]], math.inf, deviation_m)
        offset = ts + shift
        axis = points + offset[:, None] * normals
        steps = np.hypot(*np.diff(axis, axis=0).T)
        s_new = np.concatenate([[0.0], np.cumsum(steps)])
        if np.max(np.abs(s_new - s)) <= _CONVERGED_M:
            worst = int(np.argmax(np.abs(offset)))
            if abs(offset[worst]) > deviation_m + 1e-12:
                raise SeatRejected(worst, points[worst], float(abs(offset[worst])), deviation_m)
            contour = points + ts[:, None] * normals
            edge = contour + toward * margin_m * normals
            return Seat(sigma, points, normals, contour, edge, axis, offset, s_new, np.asarray(grade.z(s_new), dtype=np.float64),
                        iteration)
        s = s_new
    raise RuntimeError("el asiento no converge en 100 vueltas")


def plane_seat_by_formula(sigma: Any, *, z_start: float, gradient: float = float(GRADIENT), offset0_m: float,
                          tan_face: float = TAN_FACE) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """El asiento en forma cerrada sobre una cara plana con la guía recta y paralela a su rumbo, la rasante sin rellanos y la estación 0 a
    la cota de arranque: ``s = q·σ`` con ``q = 1/√(1 − (g/tan α)²)``, ``z = z₀ + g·s`` y el desvío del eje ``offset0 + (z − z₀)/tan α``
    (``offset0``, el de la estación 0). Devuelve ``(s, z, desvío)``."""
    q = 1.0 / math.sqrt(1.0 - (gradient / tan_face) ** 2)
    s = q * np.asarray(sigma, dtype=np.float64)
    z = z_start + gradient * s
    return s, z, offset0_m + (z - z_start) / tan_face


# --- La revuelta en rellano y la banda (A4, A5) -----------------------------------------------------------------------------------


def axis_radius(inner_m: float, width_m: float, widening_m: float) -> float:
    """``Re = Ri + W/2 + Δ`` (RF-032-13)."""
    return inner_m + width_m / 2 + widening_m


@dataclass(frozen=True)
class Switchback:
    """Una revuelta: radio de eje ``radius_m``, radio interior ``inner_m``, sobreancho ``widening_m``, semiancho ``half_width_m``, giro
    ``deflection_rad`` (con signo: + a la izquierda), tangente ``tangent_m``, arco ``arc_m``, centro ``center`` y tangentes de entrada
    ``start`` y de salida ``end``."""

    radius_m: float
    inner_m: float
    widening_m: float
    half_width_m: float
    deflection_rad: float
    tangent_m: float
    arc_m: float
    center: np.ndarray
    start: np.ndarray
    end: np.ndarray

    @property
    def outer_m(self) -> float:
        """El radio del borde exterior de la banda: ``Re + W/2``."""
        return self.radius_m + self.half_width_m


def switchback(vertex: Any, before: Any, after: Any, *, inner_m: float, width_m: float, widening_m: float) -> Switchback:
    """El arco de radio ``Re`` tangente a los tramos ``before → vertex`` y ``vertex → after`` (giro ``0 < |δ| < π``)."""
    v, a, b = (np.asarray(p, dtype=np.float64) for p in (vertex, before, after))
    u1 = (v - a) / math.hypot(*(v - a))
    u2 = (b - v) / math.hypot(*(b - v))
    delta = math.atan2(u1[0] * u2[1] - u1[1] * u2[0], float(u1 @ u2))
    if not 1e-9 < abs(delta) < math.pi - 1e-9:
        raise ValueError("una revuelta en un vértice necesita un giro entre 0 y 180° (la de 180°: hairpin_arc)")
    radius = axis_radius(inner_m, width_m, widening_m)
    tangent = radius * math.tan(abs(delta) / 2)
    start = v - tangent * u1
    left = np.array([-u1[1], u1[0]])
    center = start + math.copysign(radius, delta) * left
    return Switchback(radius, inner_m, widening_m, width_m / 2, delta, tangent, radius * abs(delta), center, start, v + tangent * u2)


def hairpin_arc(inner_m: float, width_m: float, widening_m: float) -> float:
    """El arco de la revuelta de 180° entre dos tramos antiparalelos a ``2·Re``: ``π·Re``."""
    return math.pi * axis_radius(inner_m, width_m, widening_m)


def switchback_band_area(sb: Switchback) -> float:
    """El área de la banda en la revuelta: la corona de ``Ri`` a ``Re + W/2`` del giro."""
    return abs(sb.deflection_rad) / 2 * (sb.outer_m ** 2 - sb.inner_m ** 2)


@dataclass(frozen=True)
class Bulb:
    """Una revuelta en bombilla (T29): el arco principal de radio de eje ``radius_m`` alrededor del centro ``center`` de la isla, en la
    bisectriz interior del vértice a ``distance_m`` de él (``offset_m``, la distancia del centro a cada tramo: ``distance·sen(θ/2)``, con
    ``θ = π − |δ|`` el ángulo interior), unido a cada tramo por una **contracurva** de radio ``reverse_radius_m`` (gira al revés, del lado de
    fuera) que gira ``reverse_rad`` (φ); el arco principal gira ``sweep_rad`` (ψ = |δ| + 2φ, sin signo). El eje deja el tramo de llegada en
    ``entry`` (a ``tangent_m`` del vértice), entra en el arco principal en ``start``, sale de él en ``end`` y llega al tramo de salida en
    ``exit_point``; ``reverse_centers``, los centros de las dos contracurvas."""

    radius_m: float
    inner_m: float
    widening_m: float
    half_width_m: float
    reverse_radius_m: float
    deflection_rad: float
    distance_m: float
    offset_m: float
    reverse_rad: float
    sweep_rad: float
    tangent_m: float
    arc_m: float
    reverse_m: float
    center: np.ndarray
    entry: np.ndarray
    start: np.ndarray
    end: np.ndarray
    exit_point: np.ndarray
    reverse_centers: tuple[np.ndarray, np.ndarray]

    @property
    def outer_m(self) -> float:
        """El radio del borde exterior de la banda en el arco principal: ``Re + W/2``."""
        return self.radius_m + self.half_width_m

    @property
    def total_m(self) -> float:
        """La longitud del eje de la revuelta, de ``entry`` a ``exit_point``: las dos contracurvas y el arco principal."""
        return self.arc_m + 2 * self.reverse_m


def _bulb_tangent(distance_m: float, half_angle: float, radius_m: float, reverse_m: float) -> float:
    """Del vértice al punto donde el eje deja el tramo (m), con el centro a ``distance_m`` en la bisectriz (``half_angle`` = θ/2)."""
    offset = distance_m * math.sin(half_angle)
    return distance_m * math.cos(half_angle) + math.sqrt(max((radius_m + reverse_m) ** 2 - (offset + reverse_m) ** 2, 0.0))


def bulb_distance(half_angle: float, radius_m: float, reverse_m: float, width_m: float) -> float:
    """La distancia del vértice al centro de la bombilla (m) con la **regla de la T29**: la más próxima al vértice que cumple a la vez que el
    eje **no pasa del vértice** (``distance ≥ Re``: el arco principal llega como mucho al vértice) y que **las bandas de los dos tramos no se
    solapan** donde el eje los deja (sus ejes, a ``2·T·sen(θ/2) ≥ W`` uno del otro). ``T`` es cóncava en la distancia hasta la del arco único
    (``Re/sen(θ/2)``, donde vale ``Re·cot(θ/2)``): la menor que cumple lo segundo, por bisección a 10⁻¹² m. ``ValueError`` si ni el arco único
    lo cumple (``2·Re·cos(θ/2) < W``: un giro suave, que no es una revuelta)."""
    single = radius_m / math.sin(half_angle)

    def apart(distance: float) -> float:
        return 2 * _bulb_tangent(distance, half_angle, radius_m, reverse_m) * math.sin(half_angle) - width_m

    if apart(single) < 0.0:
        raise ValueError("ni el arco único separa las bandas de los dos tramos: el giro es demasiado suave para una revuelta en bombilla")
    low, high = 0.0, single
    if apart(low) < 0.0:
        while high - low > _ROOT_TOL_M:
            mid = (low + high) / 2
            low, high = (mid, high) if apart(mid) < 0.0 else (low, mid)
        low = high
    return max(radius_m, low)


def bulb(vertex: Any, before: Any, after: Any, *, inner_m: float, width_m: float, widening_m: float, reverse_m: float,
         distance_m: float | None = None) -> Bulb:
    """La revuelta en bombilla en ``vertex`` entre los tramos ``before → vertex`` y ``vertex → after`` (giro ``0 < |δ| < π``), con las
    contracurvas de radio ``reverse_m`` y el centro a ``distance_m`` del vértice en la bisectriz interior (sin ella, :func:`bulb_distance`).
    A mano, en el marco del tramo de llegada (origen en el vértice, ``x`` en su sentido, ``y`` hacia dentro del giro): el centro en
    ``(−d·cos(θ/2), d·sen(θ/2))``; la contracurva, tangente al tramo (su centro a ``reverse_m`` del lado de fuera) y por fuera al círculo del
    arco principal (``|Q − C| = Re + Rc``), en ``x_Q = x_C − √((Re + Rc)² − (h + Rc)²)``; su giro, el ángulo de ``(0, 1)`` a ``C − Q``; el
    tramo de salida, lo simétrico respecto de la bisectriz. Con ``distance = Re/sen(θ/2)`` es el arco único de :func:`switchback`."""
    v, a, b = (np.asarray(p, dtype=np.float64) for p in (vertex, before, after))
    u1 = (v - a) / math.hypot(*(v - a))
    u2 = (b - v) / math.hypot(*(b - v))
    delta = math.atan2(u1[0] * u2[1] - u1[1] * u2[0], float(u1 @ u2))
    if not 1e-9 < abs(delta) < math.pi - 1e-9:
        raise ValueError("una revuelta en un vértice necesita un giro entre 0 y 180°")
    radius = axis_radius(inner_m, width_m, widening_m)
    half_angle = (math.pi - abs(delta)) / 2
    distance = bulb_distance(half_angle, radius, reverse_m, width_m) if distance_m is None else float(distance_m)
    offset = distance * math.sin(half_angle)
    x_c = -distance * math.cos(half_angle)
    run = math.sqrt(max((radius + reverse_m) ** 2 - (offset + reverse_m) ** 2, 0.0))
    x_q = x_c - run
    phi = math.atan2(run, offset + reverse_m)
    centre_l = np.array([x_c, offset])
    q1_l = np.array([x_q, -reverse_m])
    p1_l = q1_l + reverse_m * (centre_l - q1_l) / (radius + reverse_m)
    bisector = np.array([-math.cos(half_angle), math.sin(half_angle)])

    def mirror(p: np.ndarray) -> np.ndarray:
        return 2 * float(p @ bisector) * bisector - p

    inward = math.copysign(1.0, delta) * np.array([-u1[1], u1[0]])

    def world(p: np.ndarray) -> np.ndarray:
        return v + p[0] * u1 + p[1] * inward

    entry_l = np.array([x_q, 0.0])
    return Bulb(radius, inner_m, widening_m, width_m / 2, reverse_m, delta, distance, offset, phi, abs(delta) + 2 * phi, -x_q,
                radius * (abs(delta) + 2 * phi), reverse_m * phi, world(centre_l), world(entry_l), world(p1_l), world(mirror(p1_l)),
                world(mirror(entry_l)), (world(q1_l), world(mirror(q1_l))))


def bulb_band_area(sb: Bulb) -> float:
    """El área de la banda en la revuelta en bombilla: la corona de ``Ri`` a ``Re + W/2`` del arco principal y la de ``W`` de ancho en cada
    contracurva (``φ·Rc·W``)."""
    return sb.sweep_rad / 2 * (sb.outer_m ** 2 - sb.inner_m ** 2) + 2 * sb.reverse_rad * sb.reverse_radius_m * 2 * sb.half_width_m


def rectangle_area(length_m: float, width_m: float) -> float:
    """La banda de un tramo recto, un apartadero o el rellano final."""
    return length_m * width_m


# --- Las comprobaciones (A9) -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FillStretch:
    """Un tramo en terraplén: dónde empieza (abscisa, m), su longitud (m) y su volumen (m³)."""

    start_m: float
    length_m: float
    volume_m3: float


def fill_wedge(width_m: float, gradient: float, length_m: float, tolerance_m: float) -> FillStretch:
    """Una banda de ``W`` que arranca a la cota de una berma llana y sube con ``g`` a lo largo de ``L``: el tramo donde pasa de la berma más
    que la tolerancia (desde ``tol/g``) y su volumen, el de **toda** la altura de esas celdas, ``W·g·(L² − (tol/g)²)/2``."""
    start = tolerance_m / gradient
    if length_m <= start:
        return FillStretch(start, 0.0, 0.0)
    return FillStretch(start, length_m - start, width_m * gradient * (length_m ** 2 - start ** 2) / 2)


def band_outside(width_m: float, gradient: float, z_start: float, terrain_z: float, limit_m: float, end_m: float
                 ) -> tuple[float, float, float]:
    """Una banda recta de ``W`` que sube con ``g`` desde ``z_start`` bajo un terreno llano y cruza en perpendicular un límite recto en la
    abscisa ``limit_m``: ``(longitud fuera, área fuera, volumen de banda fuera)``, este último el desmonte de la banda fuera del límite,
    ``W·∫(terreno − z(s)) ds`` de ``limit_m`` a ``end_m``."""
    length = end_m - limit_m
    volume = width_m * ((terrain_z - z_start) * length - gradient * (end_m ** 2 - limit_m ** 2) / 2)
    return length, width_m * length, volume


# --- La inserción dentro de un banco (A6, A7, sin berma por medio) ----------------------------------------------------------------


@dataclass(frozen=True)
class BandPiece:
    """Una pieza convexa de la banda (anillo ``(k, 2)``) con la cota lineal ``z = z_ref + slope·(p − origin)·direction``."""

    ring: np.ndarray
    origin: np.ndarray
    direction: np.ndarray
    z_ref: float
    slope: float

    def level(self, points: np.ndarray) -> np.ndarray:
        rel = points - self.origin
        return self.z_ref + self.slope * (rel[..., 0] * self.direction[0] + rel[..., 1] * self.direction[1])

    def contains(self, points: np.ndarray) -> np.ndarray:
        ring = self.ring
        signs = []
        for a, b in zip(ring, np.roll(ring, -1, axis=0)):
            signs.append((b[0] - a[0]) * (points[..., 1] - a[1]) - (b[1] - a[1]) * (points[..., 0] - a[0]))
        stacked = np.stack(signs)
        return np.all(stacked >= 0.0, axis=0) | np.all(stacked <= 0.0, axis=0)


def axis_pieces(axis: Any, z: Any, width_m: float = WIDTH_M) -> list[BandPiece]:
    """Las piezas de la banda de un eje poligonal ``(n, 2)`` con su cota por vértice: un cuadrilátero de semiancho ``W/2`` por tramo, con la
    cota de la abscisa del punto más próximo del tramo."""
    pts = np.asarray(axis, dtype=np.float64)
    zs = np.asarray(z, dtype=np.float64)
    pieces = []
    for a, b, za, zb in zip(pts, pts[1:], zs, zs[1:]):
        length = math.hypot(*(b - a))
        e = (b - a) / length
        n = np.array([-e[1], e[0]]) * width_m / 2
        ring = np.array([a - n, b - n, b + n, a + n])
        pieces.append(BandPiece(ring, a, e, float(za), float((zb - za) / length)))
    return pieces


def rectangle_piece(corner: Any, along: Any, length_m: float, width_m: float, z: float) -> BandPiece:
    """Un rectángulo horizontal a la cota ``z`` (apartadero, rellano final): de ``corner``, ``length_m`` en la dirección ``along`` y
    ``width_m`` a su izquierda."""
    c = np.asarray(corner, dtype=np.float64)
    e = np.asarray(along, dtype=np.float64)
    e = e / math.hypot(*e)
    n = np.array([-e[1], e[0]])
    ring = np.array([c, c + length_m * e, c + length_m * e + width_m * n, c + width_m * n])
    return BandPiece(ring, c, e, float(z), 0.0)


def _cone(points: np.ndarray, pieces: Sequence[BandPiece], tan_face: float, sign: float) -> np.ndarray:
    """``mín_q z(q) + tan α·|p − q|`` (``sign = +1``) o ``máx_q z(q) − tan α·|p − q|`` (``sign = −1``) sobre los lados de las piezas, con el
    óptimo de cada lado en forma cerrada (``z`` lineal en el lado)."""
    best = np.full(points.shape[:-1], np.inf if sign > 0 else -np.inf)
    for piece in pieces:
        ring = piece.ring
        for a, b in zip(ring, np.roll(ring, -1, axis=0)):
            length = math.hypot(*(b - a))
            e = (b - a) / length
            za, zb = piece.level(a), piece.level(b)
            k = float((zb - za) / length)
            rel = points - a
            up = rel[..., 0] * e[0] + rel[..., 1] * e[1]
            d = np.abs(rel[..., 0] * e[1] - rel[..., 1] * e[0])
            u = np.clip(up - sign * k * d / math.sqrt(tan_face ** 2 - k ** 2), 0.0, length)
            value = float(za) + k * u + sign * tan_face * np.hypot(u - up, d)
            best = np.minimum(best, value) if sign > 0 else np.maximum(best, value)
    return best


def inserted(points: Any, pieces: Sequence[BandPiece], surface: Callable[[np.ndarray], np.ndarray], *, mode: str, terrain_z: float,
             tan_face: float = TAN_FACE) -> np.ndarray:
    """La superficie con la rampa en ``points`` (dentro de un banco: ninguna berma entre la banda y el terreno). En la banda, su cota (la
    menor de las piezas que la contienen); fuera, en «ampliar» ``mín(S, cono de corte)`` y en «dentro» ``máx(S, mín(terreno, cono de
    relleno))``."""
    p = np.asarray(points, dtype=np.float64)
    base = surface(p)
    level = np.full(p.shape[:-1], np.inf)
    for piece in pieces:
        level = np.where(piece.contains(p), np.minimum(level, piece.level(p)), level)
    if mode == "widen":
        outside = np.minimum(base, _cone(p, pieces, tan_face, 1.0))
    elif mode == "inside":
        outside = np.maximum(base, np.minimum(terrain_z, _cone(p, pieces, tan_face, -1.0)))
    else:
        raise ValueError(f"modo «{mode}»")
    return np.where(np.isfinite(level), level, outside)


def volume_m3(pieces: Sequence[BandPiece], surface: Callable[[np.ndarray], np.ndarray], *, mode: str, terrain_z: float,
              window: tuple[float, float, float, float], step_m: float = 0.1) -> tuple[float, float]:
    """``(desmonte, relleno)`` (m³) de la superficie con la rampa frente a ``S`` en la ventana ``(x0, y0, x1, y1)``: cuadratura de punto
    medio de paso ``step_m`` de la diferencia exacta punto a punto."""
    x0, y0, x1, y1 = window
    xs = np.arange(x0 + step_m / 2, x1, step_m)
    ys = np.arange(y0 + step_m / 2, y1, step_m)
    cut = fill = 0.0
    for row in np.array_split(ys, max(1, len(ys) // 64)):
        grid = np.stack(np.meshgrid(xs, row), axis=-1)
        diff = inserted(grid, pieces, surface, mode=mode, terrain_z=terrain_z) - surface(grid)
        cut += float(np.sum(np.where(diff < 0, -diff, 0.0)))
        fill += float(np.sum(np.where(diff > 0, diff, 0.0)))
    area = step_m * step_m
    return cut * area, fill * area


def wall_axis(grade: Grade, *, x_start: float, mode: str, margin_m: float = MARGIN_M, width_m: float = WIDTH_M,
              z0: float = FLOOR_Z_M, tan_face: float = TAN_FACE) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """El eje asentado **continuo** en la cara plana del primer banco de :class:`StraightWall` (guía hacia el este, roca al norte), en los
    vértices de la rasante: ``(puntos (n, 2), z, s)``. En los tramos con pendiente ``dx/ds = 1/q`` y ``y = (z − z₀)/tan α + desplazamiento``; en
    los rellanos, ``dx/ds = 1``. El margen, hacia la roca en «ampliar» y hacia el hueco en «dentro» (DIFF-032b)."""
    shift = (1.0 if mode == "widen" else -1.0) * (margin_m + width_m / 2)
    q = 1.0 / math.sqrt(1.0 - (float(grade.gradient) / tan_face) ** 2)
    pts, zs, ss = [], [], []
    x = x_start
    previous: tuple[Fraction, Fraction] | None = None
    for s, z in grade.breakpoints():
        if previous is not None:
            ds = float(s - previous[0])
            x += ds / q if z != previous[1] else ds
        pts.append((x, (float(z) - z0) / tan_face + shift))
        zs.append(float(z))
        ss.append(float(s))
        previous = (s, z)
    return np.array(pts), np.array(zs), np.array(ss)


# --- Los casos de CE-032-01 a 05 (valores de prueba inventados) ------------------------------------------------------------------

CE01_FLOOR = ((0.0, 0.0), (60.0, 0.0), (95.0, 25.0), (105.0, 70.0), (80.0, 110.0), (35.0, 120.0), (-5.0, 95.0), (-20.0, 45.0))
"""CE-032-01: el fondo, un octógono convexo e irregular (antihorario) con lados de 43 a 60 m: ninguno da los ``h/g + P`` ≥ 100 m de un
tramo de zig-zag con g = 10 %, y su vértice agudo no da Rmín a la espiral."""
CE01_GUIDE = ((5.0, -6.0), (55.0, -6.0), (103.0, 11.0), (121.0, 56.0), (114.0, 105.0), (81.0, 139.0), (32.0, 157.0), (-13.0, 137.0),
              (-52.0, 104.0))
"""CE-032-01: la guía, nueve vértices en sentido antihorario (el hueco a la izquierda, la roca a la derecha) que rodean la corta desde el
fondo; el primer tramo, de 50 m, paralelo al lado sur del fondo a 6 m de él (el de CE-032-02). El tercer vértice, en ``(103, 11)`` desde la
spec 0.4 (antes ``(102, 11)``): en la cara general, ahí solo cabían 14,63 m de radio, menos que Rmín."""
CE01_TOP_Z_M = FLOOR_Z_M + 4 * HEIGHT_M
"""CE-032-01: la cota tope, la cresta del banco 4 (440 m): 40 m de desnivel, 400 m de rampa al 10 %."""
CE01_DEVIATION_M = 10.0
"""CE-032-01: el desvío máximo (m; 8 m hasta la spec 0.3, en la cara escalonada); el real de la guía en la cara general es 9,0768 m."""
CE01_RMIN_M = 15.0
"""CE-032-01: el radio mínimo del perfil de pista de la rampa (m): la espiral de la 018, con su eje a ``W/2`` del pie en un fondo con
vértices, tendría radios de 4 m."""
CE02_SHIFT_OK_M = 3.0
CE02_SHIFT_FAR_M = 12.0
"""CE-032-02: el primer tramo de la guía de CE-032-01 desplazado 3 m hacia el hueco (dentro del desvío) y 12 m (fuera)."""

CE03_INNER_M = 10.0
CE03_WIDENING_M = 2.0
"""CE-032-03: radio interior ``Ri`` y sobreancho ``Δ`` (m): ``Re = 10 + 4 + 2 = 16 m``."""
CE03_VERTEX = (100.0, 12.0)
CE03_BEFORE = (0.0, 12.0)
CE03_AFTER = (100.0 - 100.0 * math.sqrt(3.0) / 2, 62.0)
"""CE-032-03: la revuelta, un giro a la izquierda de 150° en ``(100, 12)``: llega hacia el este y sale a 150° (hacia el oeste-noroeste)."""
CE03_SWITCHBACK_Z_M = FLOOR_Z_M + HEIGHT_M
CE03_SWITCHBACK_GRADIENT = 0.05
"""CE-032-03: la revuelta entra a 410 m, en rellano (0 %) o con el 5 %."""
CE03_WALL = StraightWall(benches=2, wide_berm_m=40.0)
"""CE-032-03: la pared con la berma ancha de 40 m a 410 m (desde la cresta del primer banco) donde se apoya la isla."""
CE03_BULB_VERTEX = (150.0, 20.0)
CE03_BULB_BEFORE = (0.0, 20.0)
CE03_BULB_AFTER = (150.0 + 150.0 * math.cos(math.radians(175.0)), 20.0 + 150.0 * math.sin(math.radians(175.0)))
CE03_BULB_REVERSE_M = CE01_RMIN_M
"""CE-032-03 con la revuelta en bombilla (T29): un giro a la izquierda de 175° en ``(150, 20)`` entre dos tramos de 150 m (casi
paralelos, como dos tramos de una misma cara), con las contracurvas de Rmín = 15 m: el arco único pediría ``16·tan 87,5°`` = 366,5 m de
tangente; la bombilla, ``W/(2·sen 2,5°)`` = 91,70 m, con la isla sobre la berma ancha de 410 m de :data:`CE03_WALL`."""
CE03_GRADE = Grade(Fraction(400), Fraction(409), GRADIENT, ((Fraction(405), Fraction(20)),))
"""CE-032-03: la rampa del rellano y el apartadero, en la pared de un banco (terreno a 410 m): de 400 a 409 m al 10 % con un rellano de
20 m a 405 m (90 m con pendiente y 110 m de eje)."""
CE03_BENCH_WALL = StraightWall(benches=1)
CE03_TURNOUT_LENGTH_M = 15.0
CE03_TURNOUT_WIDTH_M = 4.0
CE03_TURNOUT_FROM_M = 2.5
"""CE-032-03: el apartadero, de 15 × 4 m del lado de la roca, empieza 2,5 m después del comienzo del rellano (centrado en él)."""

CE04_LENGTH_M = 60.0
CE04_TOLERANCE_M = 0.5
CE04_LIMIT_M = 50.0
CE04_TERRAIN_Z_M = 410.0
"""CE-032-04: una banda de 60 m que arranca a la cota de una berma llana a 400 m y sube al 10 % (tolerancia de 0,5 m, la HIPÓTESIS de D-8);
y la misma bajo un terreno llano a 410 m, cortada a 50 m por un límite perpendicular."""

CE05_GRADE = Grade(Fraction(400), Fraction(408), GRADIENT)
CE05_MARGIN_M = MARGIN_M
"""CE-032-05: la rampa «dentro» en la pared de un banco (terreno a 410 m): de 400 a 408 m al 10 % (80 m), con el margen de 0,5 m hacia el
hueco (DIFF-032b; hasta la spec 0.3, sin margen: hacia la roca habría excavado la franja del margen)."""


def ce01_pit() -> PolygonPit:
    """La corta de CE-032-01: el fondo :data:`CE01_FLOOR` a 400 m, seis bancos de 10 m, terreno a 460 m."""
    return PolygonPit(np.array(CE01_FLOOR))


def ce01_grade() -> Grade:
    """La rasante de CE-032-01: de 400 a 440 m al 10 %, sin rellanos."""
    return Grade(Fraction(int(FLOOR_Z_M)), Fraction(int(CE01_TOP_Z_M)), GRADIENT)


def ce01_seat(guide: Any = CE01_GUIDE, deviation_m: float = CE01_DEVIATION_M) -> Seat:
    """El asiento de CE-032-01 (o de otra guía sobre su corta) en su **cara general** (la de los pies; DIFF-032c): «ampliar», roca a la
    derecha, estaciones cada 5 m, margen 0,5 m."""
    return seat(guide, ce01_general, ce01_grade(), deviation_m=deviation_m)


def ce01_general(points: Any) -> np.ndarray:
    """La cara general de CE-032-01 en «ampliar» (la que une los pies de sus bancos)."""
    return ce01_pit().general(points, "widen")


def ce02_guide(shift_m: float) -> tuple[tuple[float, float], ...]:
    """El primer tramo de la guía de CE-032-01 desplazado ``shift_m`` hacia el hueco (al norte)."""
    (x0, y0), (x1, y1) = CE01_GUIDE[0], CE01_GUIDE[1]
    return (x0, y0 + shift_m), (x1, y1 + shift_m)


def ce03_switchback() -> Switchback:
    """La revuelta de CE-032-03 con ``W`` = 8 m."""
    return switchback(CE03_VERTEX, CE03_BEFORE, CE03_AFTER, inner_m=CE03_INNER_M, width_m=WIDTH_M, widening_m=CE03_WIDENING_M)


def ce03_bulb() -> Bulb:
    """La revuelta en bombilla de CE-032-03 (T29) con ``W`` = 8 m y la regla de :func:`bulb_distance`."""
    return bulb(CE03_BULB_VERTEX, CE03_BULB_BEFORE, CE03_BULB_AFTER, inner_m=CE03_INNER_M, width_m=WIDTH_M, widening_m=CE03_WIDENING_M,
                reverse_m=CE03_BULB_REVERSE_M)


@dataclass(frozen=True)
class TurnoutCase:
    """El rellano y el apartadero de CE-032-03: las piezas de la banda sin y con el apartadero, la ventana y el apartadero."""

    plain: list[BandPiece]
    widened: list[BandPiece]
    window: tuple[float, float, float, float]
    turnout: BandPiece
    landing_start: np.ndarray


def ce03_turnout() -> TurnoutCase:
    """Las piezas de CE-032-03 (rellano y apartadero) sobre la pared de un banco, en «ampliar» con margen 0,5 m."""
    points, zs, _ = wall_axis(CE03_GRADE, x_start=0.0, mode="widen")
    plain = axis_pieces(points, zs)
    landing = points[1]
    edge_y = landing[1] + WIDTH_M / 2
    corner = (landing[0] + CE03_TURNOUT_FROM_M, edge_y)
    turnout = rectangle_piece(corner, (1.0, 0.0), CE03_TURNOUT_LENGTH_M, CE03_TURNOUT_WIDTH_M, float(zs[1]))
    window = (corner[0] - 10.0, edge_y - 2.0, corner[0] + CE03_TURNOUT_LENGTH_M + 10.0, edge_y + CE03_TURNOUT_WIDTH_M + 6.0)
    return TurnoutCase(plain, [*plain, turnout], window, turnout, landing)


def ce03_turnout_cut_m3(step_m: float = 0.1) -> float:
    """El desmonte del apartadero de CE-032-03: el de la corta con él menos el de la corta sin él (m³)."""
    case = ce03_turnout()
    wall = CE03_BENCH_WALL
    with_it, _ = volume_m3(case.widened, wall.surface, mode="widen", terrain_z=wall.terrain_z, window=case.window, step_m=step_m)
    without, _ = volume_m3(case.plain, wall.surface, mode="widen", terrain_z=wall.terrain_z, window=case.window, step_m=step_m)
    return with_it - without


def ce05_pieces(margin_m: float = CE05_MARGIN_M) -> tuple[list[BandPiece], tuple[float, float, float, float]]:
    """Las piezas de la banda «dentro» de CE-032-05 (con el margen ``margin_m`` hacia el hueco) y la ventana de la cuadratura."""
    points, zs, _ = wall_axis(CE05_GRADE, x_start=0.0, mode="inside", margin_m=margin_m)
    window = (float(points[0, 0]) - 20.0, -WIDTH_M - 10.0, float(points[-1, 0]) + 20.0, float(points[-1, 1]) + WIDTH_M)
    return axis_pieces(points, zs), window


def ce05_volumes_m3(step_m: float = 0.1, margin_m: float = CE05_MARGIN_M) -> tuple[float, float]:
    """``(desmonte, dejado)`` (m³) de CE-032-05 con el margen ``margin_m`` hacia el hueco: el desmonte es 0 y lo dejado, el relleno sobre la
    corta sin rampa."""
    pieces, window = ce05_pieces(margin_m)
    wall = CE03_BENCH_WALL
    return volume_m3(pieces, wall.surface, mode="inside", terrain_z=wall.terrain_z, window=window, step_m=step_m)
