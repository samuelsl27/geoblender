# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de prueba de las escombreras, los rellenos y el balance de tierras (spec 031, T01; plan 031 §5.4, §7.1 y §7.3; CE-031-01 a 05).

Todo es sintético (ningún dato de cliente), en coordenadas **locales** (m desde la esquina suroeste; ``x`` al este, ``y`` al norte; la fila 0 de una rejilla es el
norte) y float64. Cada función que da un array da uno **nuevo**. No importa el código que prueba (``design``, ``reserves``): los oráculos son de fuerza bruta, de
integración exacta o de forma cerrada, para que una prueba compare dos maneras de hacer la misma cuenta. Las cuentas de cada docstring están hechas a mano; las
comprueban ``tests/unit/design/test_dump_data.py`` y ``tests/unit/reserves/test_balance_data.py`` otra vez, de otra manera.

**El destino (design).**

- **El perfil** (:data:`PROFILE`): h = 9 m, α = 34°, B = 5 m, con el ancla en 1.000 m (el terreno llano): avance ``a = h/tan α + B = 18,3430 m``. **Son valores de prueba
  (los de CE-031-01); ninguno es un valor por defecto del producto** (HIPÓTESIS).
- **El terreno llano y el perímetro** (:func:`flat_terrain`, :data:`PERIMETER`): 120 × 120 celdas de 2 m (240 m, más que el perímetro de 200 m más el derrame y 3 celdas por
  lado: :func:`window_cells_needed`), a 1.000 m; el cuadrado de 200 m en ``[20, 220]²`` (10.000 celdas con el centro dentro, D-16).
- **El perfil por nudos** (:func:`profile_height`): la escalera del RF-013-23 (*berma primero*, anclada a ``z₀ + k·h``) en función de la **profundidad** ``d`` desde el pie, a
  trozos lineales (la berma de ``B`` y la cara de ``h/tan α``), sin la fórmula del RF: es el oráculo del escalonado en relleno.
- **El volumen analítico** (CE-031-01), de **tres maneras**: :func:`frusta_volume`, la forma cerrada de los troncos de pirámide (cada banco es el tronco de
  ``h/3·(A₁ + A₂ + √(A₁·A₂))`` entre el cuadrado del pie de su cara y el de su coronación, y la cima, una pirámide); :func:`analytic_volume`, la integral exacta de la altura
  por el perímetro de cada isóbata (Simpson sobre trozos donde el integrando es de grado 2: exacta), que admite derrame y cualquier coronación; y :func:`cell_sum_volume`,
  la suma celda a celda (``numpy.interp`` sobre los nudos), que admite además **zonas** (la balsa y los intocables) y el desplazamiento medio de celda del pie.
- **La curva de capacidad** (:func:`capacity_curve`): un punto por ancla desde el primero con volumen hasta que otro banco no añade (la cima) o hasta la cota máxima
  (con un último punto si no es un ancla, H-10).
- **Las zonas** (:data:`ZONES`): una balsa «sin relleno» (30 × 40 m) y un intocable vecino (20 × 20 m, a 6 m) y otro lejano; :func:`lost_alone` y :func:`lost_marginal` (H-14: no suman).
- **La vaguada** (:func:`valley`, CE-031-05): un valle en V que baja al sur y desagua por el borde del dato, con una meseta y una **fosa propia** de 450 m³; una presa
  de 10 m a la cota 1.008 lo cierra y deja un estanque de 1.944 m³ (continuo) aguas arriba, con cota de desborde 1.008 m.
- **El hueco con la excavación por periodos** (:func:`hole`, RF-031-18): 80 × 80 m que se excavan en tres periodos (la mitad oeste, hasta 20 m en el primero; la este,
  5, 12 y 20 m) y se rellenan hasta 997 m; :func:`hole_capacity_by_hand` con la euclídea por fuerza bruta de la 013 y sus escalones en racionales.
- **A escala** (:func:`scale_terrain`, :func:`scale_hole_supports`): la rejilla de 3,2 M celdas de 1 m (la de ``constraints_data``), un destino de 50 ha y un hueco
  de 12 ha con 20 periodos, generados al pedirlos.

**El balance (reserves).** Dos unidades estériles con K distintos, dos destinos con prioridad y tres periodos (:func:`ce031_03`, :func:`ce031_04` y variantes), el balance
**a mano** (:func:`hand_place`: colocar por prioridad con arrastre, A9), el K máximo en forma cerrada y por bisección (:func:`hand_kmax_closed_form`, :func:`hand_kmax`), la
comparación literal del déficit (:func:`hand_literal_deficit`), datos aleatorios (:func:`random_case`) y el caso a escala de 10 destinos × 20 periodos × 10 unidades
(:func:`scale_balance_case`). Los números de las docstrings de ``ce031_03`` y ``ce031_04`` están hechos a mano.

**Los hashes** (:func:`sha256_of`, :func:`balance_fingerprint`): para «ninguna entrada cambia» y para anotar los datos de cada verificación.
"""

from __future__ import annotations

import bisect
import dataclasses
import functools
import hashlib
import math
import random
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from tests.support import constraints_data
from tests.support import design_oracles as oracles

# --- Geometría: perfil, terreno, perímetro --------------------------------------------------------------------------------

GROUND_M = 1000.0
"""La cota del terreno llano (m)."""
CELL_M = 2.0
"""El paso de las rejillas pequeñas (m)."""
FLAT_ROWS = FLAT_COLS = 120
"""Las celdas del terreno llano: 240 m, ≥ 100 × 100 y con la ventana del destino de sobra."""
PERIMETER_SIDE_M = 200.0
"""El lado del perímetro cuadrado de CE-031-01 (m)."""
EPS_VOLUME = 1e-9
"""La tolerancia relativa de «otro banco no añade volumen» (plan 031 A3)."""


@dataclass(frozen=True, slots=True)
class Rect:
    """Un rectángulo ``[x0, x1] × [y0, y1]`` (m, locales)."""

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def area(self) -> float:
        return self.width * self.height

    def ring(self) -> np.ndarray:
        """El anillo abierto antihorario, float64 ``(4, 2)``."""
        return np.array([[self.x0, self.y0], [self.x1, self.y0], [self.x1, self.y1], [self.x0, self.y1]], dtype=np.float64)

    def signed_distance(self, x: float | np.ndarray, y: float | np.ndarray) -> float | np.ndarray:
        """La distancia con signo al borde (negativa dentro, positiva fuera): la del cuadrado a un punto."""
        dx = np.maximum(self.x0 - np.asarray(x, dtype=np.float64), np.asarray(x, dtype=np.float64) - self.x1)
        dy = np.maximum(self.y0 - np.asarray(y, dtype=np.float64), np.asarray(y, dtype=np.float64) - self.y1)
        outside = np.hypot(np.maximum(dx, 0.0), np.maximum(dy, 0.0))
        return np.where((dx > 0.0) | (dy > 0.0), outside, np.maximum(dx, dy))

    def distance(self, x: float | np.ndarray, y: float | np.ndarray) -> float | np.ndarray:
        """La distancia al rectángulo (0 dentro)."""
        return np.maximum(self.signed_distance(x, y), 0.0)


PERIMETER = Rect(20.0, 20.0, 220.0, 220.0)
"""El perímetro cuadrado de 200 m (40.000 m²) del terreno llano."""


@dataclass(frozen=True, slots=True)
class DumpProfile:
    """Un perfil de banco de prueba: altura ``h_m``, cara ``face_deg``, berma ``berm_m`` y ancla ``anchor_m`` (m). **Valores de prueba, no del producto.**"""

    h_m: float
    face_deg: float
    berm_m: float
    anchor_m: float

    @property
    def tan_face(self) -> float:
        return math.tan(math.radians(self.face_deg))

    @property
    def foot_m(self) -> float:
        """La huella horizontal de una cara: ``h / tan α``."""
        return self.h_m / self.tan_face

    @property
    def run_m(self) -> float:
        """El avance de un banco: ``a = h / tan α + B``."""
        return self.foot_m + self.berm_m

    @property
    def general_tan(self) -> float:
        """La tangente del talud general: ``h / a``."""
        return self.h_m / self.run_m


PROFILE = DumpProfile(h_m=9.0, face_deg=34.0, berm_m=5.0, anchor_m=GROUND_M)
"""El perfil de CE-031-01: h = 9 m, α = 34°, B = 5 m (valores de prueba), con el ancla en el terreno llano."""


def window_cells_needed(side_m: float, spill_m: float, cell_m: float, margin_cells: int = 3) -> int:
    """Las celdas por lado de la ventana de un destino: el perímetro más el derrame por los dos lados más ``margin_cells`` celdas por lado (plan A1)."""
    return math.ceil((side_m + 2.0 * spill_m) / cell_m) + 2 * margin_cells


def cell_centers(rows: int, cols: int, cell_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Los centros de celda ``(x, y)`` de una rejilla de ``rows × cols`` (la fila 0 es el norte), arrays nuevos float64."""
    x = (np.arange(cols, dtype=np.float64) + 0.5) * cell_m
    y = (rows - np.arange(rows, dtype=np.float64) - 0.5) * cell_m
    return np.broadcast_to(x, (rows, cols)).copy(), np.broadcast_to(y[:, None], (rows, cols)).copy()


def flat_terrain(rows: int = FLAT_ROWS, cols: int = FLAT_COLS, ground_m: float = GROUND_M) -> np.ndarray:
    """El terreno llano a ``ground_m`` (un array nuevo)."""
    return np.full((rows, cols), ground_m, dtype=np.float64)


def rect_mask(rect: Rect, rows: int, cols: int, cell_m: float) -> np.ndarray:
    """Las celdas cuyo **centro** está dentro de ``rect`` (la regla de la 013, D-16)."""
    xs = (np.arange(cols, dtype=np.float64) + 0.5) * cell_m
    ys = (rows - np.arange(rows, dtype=np.float64) - 0.5) * cell_m
    inside_x = (xs >= rect.x0) & (xs <= rect.x1)
    inside_y = (ys >= rect.y0) & (ys <= rect.y1)
    return inside_y[:, None] & inside_x[None, :]


# --- El perfil por nudos -------------------------------------------------------------------------------------------------


def _knots(profile: DumpProfile, ground_m: float, depth_max_m: float) -> tuple[list[float], list[float]]:
    """Los nudos ``(profundidad, cota)`` de la escalera en relleno del RF-013-23 sobre un terreno a ``ground_m``, hasta pasar de ``depth_max_m``.

    La envolvente a profundidad ``d`` es ``ground + d·h/a``: el piso ``n`` y la fracción ``f`` salen de ``(ground − z₀)/h + d/a``. Con ``f₀`` la fracción en el pie (``d = 0``),
    el primer periodo empieza en ``d = −f₀·a``; cada periodo es una berma de ``B`` a su piso y una cara de ``h/tan α`` que sube ``h``."""
    h, a, b = profile.h_m, profile.run_m, profile.berm_m
    shifted = (ground_m - profile.anchor_m) / h
    n0 = math.floor(shifted + 1e-12)
    f0 = max(shifted - n0, 0.0)
    start = -f0 * a
    level = profile.anchor_m + n0 * h
    depths: list[float] = []
    heights: list[float] = []
    j = 0
    while True:
        s = start + j * a
        low = level + j * h
        depths += [s, s + b]
        heights += [low, low]
        if s + a > depth_max_m:
            depths.append(s + a)
            heights.append(low + h)
            return depths, heights
        j += 1


def _interp(depths: list[float], heights: list[float], d: float) -> float:
    i = bisect.bisect_right(depths, d) - 1
    i = min(max(i, 0), len(depths) - 2)
    d0, d1, z0, z1 = depths[i], depths[i + 1], heights[i], heights[i + 1]
    return z1 if d1 == d0 else z0 + (z1 - z0) * (d - d0) / (d1 - d0)


def profile_height(d_m: float, profile: DumpProfile = PROFILE, ground_m: float = GROUND_M) -> float:
    """La cota de la escalera (m) a ``d_m`` metros dentro del pie, sobre un terreno a ``ground_m``: la berma del pie primero (a nivel de su piso anclado a ``z₀ + k·h``) y
    luego la cara. Igual a ``bench_fill(ground + d·h/a, h, tan α, B, z₀)`` del RF-013-23."""
    depths, heights = _knots(profile, ground_m, d_m + profile.run_m)
    return _interp(depths, heights, d_m)


# --- El volumen analítico ------------------------------------------------------------------------------------------------


def frusta_volume(side_m: float, profile: DumpProfile, crown_m: float | None, ground_m: float = GROUND_M) -> float:
    """El volumen de la pirámide escalonada de un cuadrado de ``side_m`` **en forma cerrada**, con el ancla en el terreno y sin derrame: la suma de los troncos de pirámide
    ``h/3·(A₁ + A₂ + √(A₁·A₂))`` de cada banco (de su pie, a ``k·a + B`` del borde, a su coronación) con la coronación ``crown_m`` (``None``: la cima, donde la cara
    llega al centro y el tronco es una pirámide)."""
    if profile.anchor_m != ground_m:
        raise ValueError("la forma cerrada de los troncos pide el ancla en el terreno")
    half = side_m / 2.0
    a, b, h, tan = profile.run_m, profile.berm_m, profile.h_m, profile.tan_face
    top = math.inf if crown_m is None else crown_m
    total = 0.0
    k = 0
    while True:
        foot = k * a + b  # profundidad a la que empieza la cara k
        if foot >= half:
            break
        room = top - (ground_m + k * h)
        if room <= 0.0:
            break
        rise = min(h, room)
        side1 = side_m - 2.0 * foot
        reach = foot + rise / tan  # profundidad a la que la cara llega a ``rise``
        if reach >= half:  # la cara llega al centro: una pirámide de base side1 y altura (half − foot)·tan α
            total += side1**2 * (half - foot) * tan / 3.0
            break
        side2 = side_m - 2.0 * reach
        total += rise / 3.0 * (side1**2 + side2**2 + side1 * side2)
        if rise < h:
            break
        k += 1
    return total


def analytic_volume(side_m: float, profile: DumpProfile, crown_m: float | None, *, spill_m: float = 0.0, ground_m: float = GROUND_M) -> float:
    """El volumen (m³) de un destino cuadrado de ``side_m`` con derrame ``spill_m`` (el pie, ``spill_m`` fuera del cuadrado) y coronación ``crown_m`` (``None``: sin cortar),
    por la integral **exacta** ``∫ g(s)·w(s) ds`` de la altura ``g(s) = máx(0, mín(F(s), c) − z)`` por el perímetro ``w(s) = −A'(s)`` de la isóbata a la profundidad ``s``
    (``A(s)`` es el área de lo que está a ``s`` o más dentro del pie: el cuadrado ensanchado por ``spill − s`` con esquinas redondas, y el cuadrado menguado después).
    ``g`` y ``w`` son lineales en cada trozo (se parte en los nudos, en la cota de coronación, en la del terreno y en el derrame): Simpson es exacto."""
    half = side_m / 2.0
    depth_max = spill_m + half
    depths, heights = _knots(profile, ground_m, depth_max + profile.run_m)
    top = math.inf if crown_m is None else crown_m

    def height(s: float) -> float:
        return max(0.0, min(_interp(depths, heights, s), top) - ground_m)

    def weight(s: float) -> float:
        if s < spill_m:
            return 4.0 * side_m + 2.0 * math.pi * (spill_m - s)
        return 4.0 * max(side_m - 2.0 * (s - spill_m), 0.0)

    cuts = {0.0, depth_max}
    if 0.0 < spill_m < depth_max:
        cuts.add(spill_m)
    for s in depths:
        if 0.0 < s < depth_max:
            cuts.add(s)
    for (s0, z0), (s1, z1) in zip(zip(depths, heights), zip(depths[1:], heights[1:])):
        for level in (ground_m, top):
            if math.isfinite(level) and (z0 - level) * (z1 - level) < 0.0:
                s = s0 + (s1 - s0) * (level - z0) / (z1 - z0)
                if 0.0 < s < depth_max:
                    cuts.add(s)
    ordered = sorted(cuts)
    total = []
    for u, v in zip(ordered, ordered[1:]):
        m = 0.5 * (u + v)
        total.append((v - u) / 6.0 * (height(u) * weight(u) + 4.0 * height(m) * weight(m) + height(v) * weight(v)))
    return math.fsum(total)


# --- La suma celda a celda y las zonas ------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Zone:
    """Una zona de la 012 dentro del perímetro: ``code``, ``kind`` (``no_fill``: la balsa «sin relleno»; ``untouchable``: un intocable) y su rectángulo."""

    code: str
    kind: str
    rect: Rect


ZONES: tuple[Zone, ...] = (
    Zone("huerta", "no_fill", Rect(60.0, 110.0, 90.0, 150.0)),
    Zone("intocable", "untouchable", Rect(96.0, 110.0, 116.0, 130.0)),
    Zone("intocable_lejano", "untouchable", Rect(150.0, 60.0, 170.0, 80.0)),
)
"""La balsa (30 × 40 m = 1.200 m²), un intocable vecino a 6 m (20 × 20 = 400 m²) y otro lejano (400 m²), todos dentro del perímetro de 200 m."""


def zone_area_inside(zone: Zone, perimeter: Rect = PERIMETER, cell_m: float = CELL_M, rows: int = FLAT_ROWS, cols: int = FLAT_COLS) -> float:
    """El área (m²) de las celdas de la zona dentro del perímetro (el centro de la celda dentro de las dos)."""
    cells = rect_mask(zone.rect, rows, cols, cell_m) & rect_mask(perimeter, rows, cols, cell_m)
    return float(cells.sum()) * cell_m * cell_m


@functools.lru_cache(maxsize=256)
def _surface(profile: DumpProfile, crown_m: float | None, cell_m: float, rows: int, cols: int, rect: Rect, spill_m: float, zones: tuple[Zone, ...],
             foot_offset_m: float, ground_m: float) -> tuple[np.ndarray, np.ndarray]:
    x, y = cell_centers(rows, cols, cell_m)
    inside_footprint = rect.signed_distance(x, y) <= spill_m
    depth = spill_m - rect.signed_distance(x, y) + foot_offset_m
    in_zone = np.zeros((rows, cols), bool)
    for zone in zones:
        depth = np.minimum(depth, zone.rect.distance(x, y) + foot_offset_m)
        in_zone |= (x >= zone.rect.x0) & (x <= zone.rect.x1) & (y >= zone.rect.y0) & (y <= zone.rect.y1)
    depth_max = float(depth[inside_footprint].max()) if inside_footprint.any() else 0.0
    depths, heights = _knots(profile, ground_m, depth_max + profile.run_m)
    floor = np.interp(np.maximum(depth, 0.0), depths, heights)
    top = math.inf if crown_m is None else crown_m
    rise = np.maximum(np.minimum(floor, top) - ground_m, 0.0)
    rise[~inside_footprint | in_zone] = 0.0
    ground = np.full((rows, cols), ground_m, dtype=np.float64)
    surface = ground + rise
    ground.setflags(write=False)
    surface.setflags(write=False)
    return surface, ground


def cell_sum_surface(profile: DumpProfile = PROFILE, crown_m: float | None = None, *, cell_m: float = CELL_M, rows: int = FLAT_ROWS, cols: int = FLAT_COLS,
                     rect: Rect = PERIMETER, spill_m: float = 0.0, zones: tuple[Zone, ...] = (), foot_offset_m: float = 0.0,
                     ground_m: float = GROUND_M) -> tuple[np.ndarray, np.ndarray]:
    """La superficie ``S = máx(z, mín(F, c))`` de un destino rectangular sobre terreno llano, **celda a celda** (``numpy.interp`` sobre los nudos del perfil), y el terreno
    ``z``: la profundidad de cada celda es la distancia de su centro al pie (el borde del perímetro ensanchado por ``spill_m``) o a la zona más próxima (las zonas no
    se rellenan: las celdas cuyo centro cae en una valen ``z``). ``foot_offset_m`` desplaza el pie hacia dentro (media celda en una rejilla con las semillas en los centros
    de las celdas de fuera: la trampa de la T06). Dos arrays nuevos (de solo lectura en la caché: se copian)."""
    surface, ground = _surface(profile, crown_m, cell_m, rows, cols, rect, spill_m, tuple(zones), foot_offset_m, ground_m)
    return surface.copy(), ground.copy()


def cell_sum_volume(profile: DumpProfile = PROFILE, crown_m: float | None = None, **options: object) -> float:
    """El volumen (m³) de :func:`cell_sum_surface`: ``Σ (S − z)·A`` con ``math.fsum``."""
    surface, ground = cell_sum_surface(profile, crown_m, **options)  # type: ignore[arg-type]
    cell = float(options.get("cell_m", CELL_M))  # type: ignore[arg-type]
    return math.fsum((surface - ground).ravel().tolist()) * cell * cell


def lost_alone(zone: Zone, profile: DumpProfile, crown_m: float | None, **options: object) -> float:
    """La capacidad (m³) que quita **sola** una zona: el volumen sin zonas menos el volumen con solo ella."""
    return cell_sum_volume(profile, crown_m, **options) - cell_sum_volume(profile, crown_m, zones=(zone,), **options)


def lost_marginal(zone: Zone, profile: DumpProfile, crown_m: float | None, zones: tuple[Zone, ...] = ZONES, **options: object) -> float:
    """La capacidad (m³) que quita **de más** una zona estando las demás: el volumen con las demás menos el volumen con todas. Las pérdidas de las zonas no suman (H-14)."""
    others = tuple(other for other in zones if other != zone)
    return cell_sum_volume(profile, crown_m, zones=others, **options) - cell_sum_volume(profile, crown_m, zones=tuple(zones), **options)


# --- La curva de capacidad ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CapacityRow:
    """Un punto de la curva de capacidad: la coronación, el volumen (m³) y la altura máxima del relleno (m)."""

    crown_m: float
    volume_m3: float
    height_max_m: float


def capacity_curve(side_m: float, profile: DumpProfile, *, ground_m: float = GROUND_M, spill_m: float = 0.0, max_crown_m: float | None = None) -> list[CapacityRow]:
    """La curva de capacidad de un destino cuadrado (plan A3): un punto por ancla ``z₀ + k·h`` por encima del terreno, desde el primero con volumen hasta la cota máxima o,
    sin ella, hasta que otro banco no añade volumen (la cima); con ``max_crown_m`` que no es un ancla, un último punto a esa cota (H-10)."""
    half = side_m / 2.0
    depths, heights = _knots(profile, ground_m, spill_m + half + profile.run_m)
    apex = _interp(depths, heights, spill_m + half)

    def row(crown: float) -> CapacityRow:
        volume = analytic_volume(side_m, profile, crown, spill_m=spill_m, ground_m=ground_m)
        return CapacityRow(crown, volume, max(0.0, min(apex, crown) - ground_m))

    first = math.floor((ground_m - profile.anchor_m) / profile.h_m + 1e-12) + 1
    rows: list[CapacityRow] = []
    k = first
    previous = 0.0
    while True:
        crown = profile.anchor_m + k * profile.h_m
        if max_crown_m is not None and crown > max_crown_m + 1e-12:
            break
        point = row(crown)
        if point.volume_m3 <= previous * (1.0 + EPS_VOLUME) and rows:
            break
        if point.volume_m3 <= 0.0:
            break
        rows.append(point)
        previous = point.volume_m3
        k += 1
    if max_crown_m is not None and (not rows or abs(rows[-1].crown_m - max_crown_m) > 1e-12):
        last = row(max_crown_m)
        if last.volume_m3 > 0.0 and (not rows or last.volume_m3 > rows[-1].volume_m3 * (1.0 + EPS_VOLUME)):
            rows.append(last)
    return rows


# --- La vaguada (CE-031-05) -------------------------------------------------------------------------------------------------

VALLEY_CELL_M = 5.0
VALLEY_ROWS = VALLEY_COLS = 80
VALLEY_BASE_M = 1000.0
VALLEY_AXIS_SLOPE = 0.04
"""La pendiente del eje del valle hacia el sur (m/m)."""
VALLEY_SIDE_SLOPE = 0.2
"""La pendiente de las laderas (m/m)."""
VALLEY_PLATEAU_M = 1020.0
VALLEY_CREST_M = 1008.0
"""La cota de la cresta de la presa, que es la de desborde del estanque."""
VALLEY_DAM_Y_M = (100.0, 110.0)
VALLEY_PIT = (slice(30, 33), slice(4, 7))
"""Las celdas de la fosa propia del apoyo: 3 × 3 en la meseta, 2 m por debajo de ella."""


@dataclass(frozen=True, eq=False, slots=True)
class ValleyCase:
    """Una vaguada cerrada: el apoyo ``z`` (con su fosa), la superficie ``s`` (apoyo y presa), la cresta, las filas de la presa, el estanque y la fosa."""

    cell_m: float
    z: np.ndarray
    s: np.ndarray
    crest_m: float
    dam_rows: slice
    pond_cells: np.ndarray
    pond_cell_m3: float
    pond_continuum_m3: float
    pit_cells: np.ndarray
    pit_volume_m3: float
    pit_spill_m: float


def valley(nodata_rows: int = 0) -> ValleyCase:
    """La vaguada de CE-031-05: el eje ``z = 1000 + 0,04·y`` con laderas de 0,2 m/m (``|x − 200|``) cortadas por una meseta a 1.020 m, que desagua por el sur; una **fosa propia**
    (3 × 3 celdas de 5 m a 1.018 m: 450 m³, desborde 1.020 m) en la meseta; y una presa en ``y ∈ [100, 110)`` que sube lo que esté por debajo de 1.008 m. Aguas arriba de la
    presa queda un estanque: en el continuo ``V = (D − z_eje(110))³ / (3·m·s) = 3,6³/(3·0,2·0,04) = 1.944 m³``, con su cota de desborde en 1.008 m. ``nodata_rows`` filas
    sin dato (``NaN``) al sur: el borde del dato frente al del dominio."""
    x, y = cell_centers(VALLEY_ROWS, VALLEY_COLS, VALLEY_CELL_M)
    z = np.minimum(VALLEY_BASE_M + VALLEY_AXIS_SLOPE * y + VALLEY_SIDE_SLOPE * np.abs(x - 200.0), VALLEY_PLATEAU_M)
    pit = np.zeros(z.shape, bool)
    pit[VALLEY_PIT] = True
    z[pit] = VALLEY_PLATEAU_M - 2.0
    dam_mask_rows = (y[:, 0] >= VALLEY_DAM_Y_M[0]) & (y[:, 0] < VALLEY_DAM_Y_M[1])
    rows = np.nonzero(dam_mask_rows)[0]
    dam_rows = slice(int(rows.min()), int(rows.max()) + 1)
    s = z.copy()
    s[dam_rows, :] = np.maximum(z[dam_rows, :], VALLEY_CREST_M)
    upstream = np.zeros(z.shape, bool)
    upstream[: dam_rows.start, :] = True
    pond = upstream & (z < VALLEY_CREST_M)
    area = VALLEY_CELL_M * VALLEY_CELL_M
    pond_m3 = math.fsum(((VALLEY_CREST_M - z[pond]) * area).tolist())
    depth_at_dam = VALLEY_CREST_M - (VALLEY_BASE_M + VALLEY_AXIS_SLOPE * VALLEY_DAM_Y_M[1])
    continuum = depth_at_dam**3 / (3.0 * VALLEY_SIDE_SLOPE * VALLEY_AXIS_SLOPE)
    if nodata_rows:
        z[-nodata_rows:, :] = np.nan
        s[-nodata_rows:, :] = np.nan
    pit_m3 = float(pit.sum()) * area * 2.0
    return ValleyCase(VALLEY_CELL_M, z, s, VALLEY_CREST_M, dam_rows, pond, pond_m3, continuum, pit, pit_m3, VALLEY_PLATEAU_M)


# --- El hueco con la excavación por periodos (RF-031-18) ---------------------------------------------------------------------

HOLE_ROWS = HOLE_COLS = 60
HOLE_RECT = Rect(20.0, 20.0, 100.0, 100.0)
HOLE_DEPTHS: tuple[tuple[float, float], ...] = ((20.0, 5.0), (20.0, 12.0), (20.0, 20.0))
"""La profundidad (m) al final de cada periodo de la mitad oeste (``x < 60``) y de la este: la oeste ya está en su fondo al acabar el primero y la este sigue."""
HOLE_CROWN_M = 997.0
"""La coronación máxima (``max_crown_m``): 3 m bajo el terreno."""
HOLE_MIN_THICKNESS_M = 0.1
"""El espesor mínimo de prueba (``res.verify.min_thickness_m``): la excavación que queda por encima de él cuenta como «sigue»."""


@dataclass(frozen=True, eq=False, slots=True)
class HoleCase:
    """Un hueco: su perímetro, la excavación al final de cada periodo (``supports``) y la final, la coronación máxima, el perfil y el espesor mínimo."""

    cell_m: float
    hole: Rect
    ground_m: float
    crown_m: float
    profile: DumpProfile
    min_thickness_m: float
    supports: tuple[np.ndarray, ...]
    final: np.ndarray


def hole() -> HoleCase:
    """El hueco de 80 × 80 m en ``[20, 100]²`` de una rejilla de 60 × 60 celdas de 2 m a 1.000 m: tres periodos (:data:`HOLE_DEPTHS`), excavación de paredes verticales."""
    inside = rect_mask(HOLE_RECT, HOLE_ROWS, HOLE_COLS, CELL_M)
    x, _ = cell_centers(HOLE_ROWS, HOLE_COLS, CELL_M)
    west = inside & (x < 60.0)
    east = inside & (x >= 60.0)
    supports = []
    for west_depth, east_depth in HOLE_DEPTHS:
        z = flat_terrain(HOLE_ROWS, HOLE_COLS)
        z[west] = GROUND_M - west_depth
        z[east] = GROUND_M - east_depth
        supports.append(z)
    return HoleCase(CELL_M, HOLE_RECT, GROUND_M, HOLE_CROWN_M, PROFILE, HOLE_MIN_THICKNESS_M, tuple(supports), supports[-1].copy())


def hole_restricted(case: HoleCase, support: np.ndarray) -> np.ndarray:
    """Las celdas del hueco cuya excavación **sigue** después de ``support`` (``z_p − z_final > e``): restringidas, no se rellenan."""
    inside = rect_mask(case.hole, *support.shape, case.cell_m)
    return inside & ((support - case.final) > case.min_thickness_m)


@dataclass(frozen=True, eq=False, slots=True)
class HandHole:
    """La capacidad a mano de un hueco: el volumen, la superficie y las celdas restringidas."""

    volume_m3: float
    surface: np.ndarray
    restricted: np.ndarray


def hole_capacity_by_hand(case: HoleCase, support: np.ndarray) -> HandHole:
    """La capacidad de un hueco sobre ``support`` **a mano** (plan A2 y A7): las semillas son todas las celdas fuera del perímetro y las restringidas, a la cota del apoyo;
    la envolvente ascendente, la **euclídea exacta por fuerza bruta** de la 013 (``design_oracles.brute_force_euclidean``); la escalera en relleno, el RF-013-23 en
    racionales (``design_oracles.hand_stairs``); y ``S = máx(z, mín(F, c))`` en las celdas libres."""
    inside = rect_mask(case.hole, *support.shape, case.cell_m)
    restricted = hole_restricted(case, support)
    free = inside & ~restricted
    surface = support.copy()
    if free.any():
        seeds = np.where(free, np.nan, support)
        envelope = oracles.brute_force_euclidean(seeds, case.profile.general_tan, case.cell_m)
        stairs = oracles.hand_stairs(envelope[free], case.profile.h_m, case.profile.tan_face, case.profile.berm_m, case.profile.anchor_m, fill=True)
        surface[free] = np.maximum(support[free], np.minimum(stairs, case.crown_m))
    volume = math.fsum((surface - support).ravel().tolist()) * case.cell_m * case.cell_m
    return HandHole(volume, surface, restricted)


# --- A escala (RNF-031-01) -------------------------------------------------------------------------------------------------------

SCALE_ROWS, SCALE_COLS = constraints_data.ROWS, constraints_data.COLS
"""La rejilla de la spec: 3,2 M celdas de 1 m (la de ``constraints_data``)."""
SCALE_CELL_M = 1.0
SCALE_DUMP = Rect(427.0, 537.0, 1227.0, 1162.0)
"""Un destino de 50 ha (800 × 625 m = 500.000 m²) dentro de la rejilla, con más de 3 celdas de ventana por lado."""
SCALE_HOLE = Rect(600.0, 700.0, 1000.0, 1000.0)
"""Un hueco de 12 ha (400 × 300 m) para los 20 periodos de RNF-031-01 y el cálculo de T11."""
SCALE_HOLE_FINAL_DEPTH_M = 60.0


def scale_terrain() -> np.ndarray:
    """El terreno llano a ``GROUND_M`` en la rejilla de 3,2 M celdas (un array nuevo de 25 MB)."""
    return flat_terrain(SCALE_ROWS, SCALE_COLS)


def scale_hole_supports(periods: int = 20) -> Iterator[np.ndarray]:
    """El apoyo de cada uno de los ``periods`` periodos de un hueco a escala, uno a uno (cada uno es un array nuevo de 25 MB): el fondo del hueco baja
    ``60·p/periods`` m en el periodo ``p``."""
    pit = rect_mask(SCALE_HOLE, SCALE_ROWS, SCALE_COLS, SCALE_CELL_M)
    for p in range(1, periods + 1):
        z = flat_terrain(SCALE_ROWS, SCALE_COLS)
        z[pit] = GROUND_M - SCALE_HOLE_FINAL_DEPTH_M * p / periods
        yield z


# --- Hashes --------------------------------------------------------------------------------------------------------------------------


def sha256_of(*arrays: np.ndarray) -> str:
    """El SHA-256 (hexadecimal) de la forma, el tipo y los bytes de los arrays: para «ninguna entrada cambia» y para anotar los datos."""
    digest = hashlib.sha256()
    for array in arrays:
        digest.update(repr((array.shape, str(array.dtype))).encode())
        digest.update(np.ascontiguousarray(array).tobytes())
    return digest.hexdigest()


# --- El balance (reserves) -----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SterileUnit:
    """Una unidad estéril: ``code``, su volumen in situ por periodo (m³), su K (``None`` si falta) y si es **suelta** (no se esponja)."""

    code: str
    in_situ_m3: tuple[float, ...]
    swell: float | None
    loose: bool = False


@dataclass(frozen=True, slots=True)
class Destination:
    """Un destino: ``code``, ``priority`` (1 se rellena primero), su capacidad por periodo (m³; la de la curva, o la del periodo en un hueco) y los periodos en que
    está abierto (``opens`` y ``closes``, índices desde 0, inclusive)."""

    code: str
    priority: int
    capacity_m3: tuple[float, ...]
    opens: int
    closes: int

    def is_open(self, period: int) -> bool:
        return self.opens <= period <= self.closes


@dataclass(frozen=True, slots=True)
class BalanceCase:
    """Un caso de balance: periodos, unidades estériles, destinos y, por periodo, los excedentes ``S``, la re-excavación ``R`` y lo colocado por otras entidades ``O``."""

    periods: tuple[str, ...]
    units: tuple[SterileUnit, ...]
    destinations: tuple[Destination, ...]
    surplus_m3: tuple[float, ...]
    re_excavation_m3: tuple[float, ...]
    other_fills_m3: tuple[float, ...]


def _constant(value: float, periods: int) -> tuple[float, ...]:
    return (value,) * periods


def ce031_03() -> BalanceCase:
    """CE-031-03: dos periodos; u1 (K = 1,20; 100.000 y 80.000 m³ in situ) y u2 (K = 1,35; 50.000 y 40.000); D1 (prioridad 1, 150.000 m³) y D2 (2, 200.000), abiertos los
    dos periodos; ``S = (10.000; 0)``, ``R = (0; 4.000)`` y ``O = (7.500; 0)``.

    A mano. P1: 100.000·1,20 + 50.000·1,35 = 187.500; + S 10.000 = 197.500 disponible; − O 7.500 = 190.000 a colocar: D1 150.000 y D2 40.000. P2: 80.000·1,20 + 40.000·1,35 =
    150.000; + R 4.000 = 154.000: D1 está lleno y D2 recibe los 154.000 de sus 160.000 libres (6.000 de holgura). K máximo ``(Cap − sueltas − S − R + O)/V_in``: P1 (350.000 −
    10.000 + 7.500)/150.000 = 2,31667; P2 (350.000 − 10.000 − 4.000 + 7.500)/270.000 = 1,27222."""
    return BalanceCase(
        ("P1", "P2"),
        (SterileUnit("u1", (100000.0, 80000.0), 1.20), SterileUnit("u2", (50000.0, 40000.0), 1.35)),
        (Destination("D1", 1, _constant(150000.0, 2), 0, 1), Destination("D2", 2, _constant(200000.0, 2), 0, 1)),
        (10000.0, 0.0), (0.0, 4000.0), (7500.0, 0.0),
    )


def ce031_03_with_loose() -> BalanceCase:
    """CE-031-03 más una unidad **suelta** u3 (10.000 y 5.000 m³ in situ, sin K: no se esponja): suma 10.000 y 5.000 al disponible tal cual y se resta de la capacidad en el
    K máximo: ``(350.000 − 15.000 − 10.000 − 4.000 + 7.500)/270.000`` en P2."""
    base = ce031_03()
    return dataclasses.replace(base, units=base.units + (SterileUnit("u3", (10000.0, 5000.0), None, loose=True),))


def ce031_03_closed_d1() -> BalanceCase:
    """CE-031-03 con D1 de 300.000 m³ **abierto solo en P1** (``closes = 0``) y D2 de 200.000: P1 coloca 190.000 en D1 (le quedan 110.000 sin usar al cerrar) y P2, 154.000 en D2.
    El K máximo hasta P2 es ``(200.000 − 4.000)/120.000 = 1,63333`` (P2 solo cuenta con D2), y no los 1,8278 de la forma cerrada con los dos destinos abiertos."""
    base = ce031_03()
    return dataclasses.replace(base, destinations=(Destination("D1", 1, _constant(300000.0, 2), 0, 0), Destination("D2", 2, _constant(200000.0, 2), 0, 1)))


def ce031_03_without_k() -> BalanceCase:
    """CE-031-03 con u2 **sin K** (con volumen): el balance sale sin esponjado ni diferencia, con la unidad que falta (RF-011-17)."""
    base = ce031_03()
    return dataclasses.replace(base, units=(base.units[0], dataclasses.replace(base.units[1], swell=None)))


def ce031_04() -> BalanceCase:
    """CE-031-04: tres periodos; una unidad estéril (K = 1,2; 50.000, 100.000 y 30.000 m³ in situ); D1 (prioridad 1, 100.000 m³), D2 (2, 60.000) abiertos desde P1 y D3 (3,
    200.000) que **abre en P3**; sin S, R ni O.

    A mano. P1: 60.000 a D1 (le quedan 40.000). P2: 120.000: D1 40.000 y D2 60.000; sobran **20.000**: el déficit acumulado, con D1 y D2 llenos y K máximo
    ``160.000/150.000 = 1,0667`` (< 1,2). P3: 36.000 + 20.000 de arrastre = 56.000 a D3, que abre: el arrastre vuelve a 0 y le quedan 144.000 (K máximo 360.000/180.000 = 2)."""
    return BalanceCase(
        ("P1", "P2", "P3"),
        (SterileUnit("u1", (50000.0, 100000.0, 30000.0), 1.2),),
        (Destination("D1", 1, _constant(100000.0, 3), 0, 2), Destination("D2", 2, _constant(60000.0, 3), 0, 2), Destination("D3", 3, _constant(200000.0, 3), 2, 2)),
        (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0),
    )


@dataclass(frozen=True, slots=True)
class HandPeriod:
    """Un periodo del balance a mano: el esponjado de las no sueltas (``swollen_m3``), lo suelto, el disponible ``Σ V·K + sueltas + S + R``, lo colocado por otras entidades, lo
    que hay que colocar (``disponible + arrastre − O``), lo que falta (si es negativo), lo colocado por destino, el arrastre (el déficit acumulado), la capacidad libre al final
    por destino (0 en un destino no abierto), la diferencia ``disponible − colocado`` y los destinos llenos."""

    name: str
    swollen_m3: float
    loose_m3: float
    surplus_m3: float
    re_excavation_m3: float
    available_m3: float
    other_m3: float
    to_place_m3: float
    shortage_m3: float
    placed_m3: tuple[float, ...]
    carry_m3: float
    free_end_m3: tuple[float, ...]
    difference_m3: float
    full_destinations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HandBalance:
    """El balance a mano: los periodos, la capacidad cerrada sin usar (``stranded_m3``: lo que le queda a un destino que se cierra antes del último periodo) y lo que falta."""

    periods: tuple[HandPeriod, ...]
    stranded_m3: float
    shortage_m3: float


def hand_missing_k(case: BalanceCase) -> tuple[str, ...]:
    """Las unidades no sueltas con volumen y sin K."""
    return tuple(u.code for u in case.units if not u.loose and u.swell is None and any(v > 0.0 for v in u.in_situ_m3))


def hand_place(case: BalanceCase, common_k: float | None = None) -> HandBalance:
    """El balance a mano (plan A8 y A9): por periodo, ``disponible = Σ V·K (las sueltas, tal cual) + S + R``; ``a colocar = disponible + arrastre − O`` (negativo: ``falta``); se
    coloca en los destinos **abiertos** por prioridad creciente, cada uno hasta su capacidad libre ``cap_p − colocado hasta ahora``; lo que sobra es el arrastre. ``common_k``
    sustituye a los K de todas las unidades no sueltas (para el K máximo). Una unidad sin K da ``ValueError`` con su código."""
    missing = hand_missing_k(case)
    if missing and common_k is None:
        raise ValueError(f"las unidades {', '.join(missing)} no tienen K: el balance sale sin esponjado ni diferencia")
    destinations = case.destinations
    order = sorted(range(len(destinations)), key=lambda i: destinations[i].priority)
    cumulative = [0.0] * len(destinations)
    carry = 0.0
    stranded = 0.0
    shortage_total = 0.0
    periods: list[HandPeriod] = []
    for p, name in enumerate(case.periods):
        swollen = math.fsum(u.in_situ_m3[p] * ((common_k if common_k is not None else u.swell) or 0.0) for u in case.units if not u.loose)
        loose = math.fsum(u.in_situ_m3[p] for u in case.units if u.loose)
        available = swollen + loose + case.surplus_m3[p] + case.re_excavation_m3[p]
        other = case.other_fills_m3[p]
        need = available + carry - other
        to_place, shortage = max(need, 0.0), max(-need, 0.0)
        placed = [0.0] * len(destinations)
        remaining = to_place
        for i in order:
            if not destinations[i].is_open(p):
                continue
            free = max(destinations[i].capacity_m3[p] - cumulative[i], 0.0)
            take = min(remaining, free)
            placed[i] = take
            cumulative[i] += take
            remaining -= take
        free_end = tuple(destinations[i].capacity_m3[p] - cumulative[i] if destinations[i].is_open(p) else 0.0 for i in range(len(destinations)))
        full = tuple(destinations[i].code for i in range(len(destinations)) if destinations[i].is_open(p) and free_end[i] <= 1e-9)
        for i, destination in enumerate(destinations):
            if destination.closes == p and p < len(case.periods) - 1:
                stranded += destination.capacity_m3[p] - cumulative[i]
        carry = remaining
        shortage_total += shortage
        periods.append(HandPeriod(name, swollen, loose, case.surplus_m3[p], case.re_excavation_m3[p], available, other, to_place, shortage, tuple(placed), carry,
                                  free_end, available - math.fsum(placed) - other, full))
    return HandBalance(tuple(periods), stranded, shortage_total)


def hand_first_deficit_period(balance: HandBalance) -> int | None:
    """El índice del primer periodo con arrastre > 0 (el del aviso al calcular, RF-031-16), o ``None``."""
    for index, period in enumerate(balance.periods):
        if period.carry_m3 > 1e-6:
            return index
    return None


def hand_literal_deficit(case: BalanceCase, period: int) -> float:
    """La comparación literal de RF-031-16, sin cierres anticipados: el estéril disponible acumulado menos lo colocado por otras entidades menos la capacidad de los destinos
    **abiertos ya** (``opens ≤ period``), con 0 de suelo."""
    balance = hand_place(case)
    demand = math.fsum(p.available_m3 - p.other_m3 for p in balance.periods[: period + 1])
    capacity = math.fsum(d.capacity_m3[period] for d in case.destinations if d.opens <= period)
    return max(0.0, demand - capacity)


def hand_kmax_closed_form(case: BalanceCase, period: int) -> float:
    """El K máximo admisible hasta ``period`` en **forma cerrada**, ``K = (Cap − sueltas − S − R + O)/V_in``, válida sin destinos cerrados: ``Cap`` la capacidad de los destinos
    abiertos ya, ``V_in`` el estéril no suelto in situ acumulado, y el resto, sumas acumuladas."""
    upto = slice(0, period + 1)
    v_in = math.fsum(math.fsum(u.in_situ_m3[upto]) for u in case.units if not u.loose)
    loose = math.fsum(math.fsum(u.in_situ_m3[upto]) for u in case.units if u.loose)
    capacity = math.fsum(d.capacity_m3[period] for d in case.destinations if d.opens <= period)
    return (capacity - loose - math.fsum(case.surplus_m3[upto]) - math.fsum(case.re_excavation_m3[upto]) + math.fsum(case.other_fills_m3[upto])) / v_in


def hand_kmax(case: BalanceCase, period: int) -> float:
    """El K máximo admisible hasta ``period`` **por bisección** sobre :func:`hand_place` (valida con destinos cerrados): el mayor K común con el que el arrastre al final de
    ``period`` es 0. ``nan`` si ni con K = 0 cabe; ``inf`` si no hay estéril que esponjar."""
    tolerance = 1e-9

    def carry(k: float) -> float:
        return hand_place(case, k).periods[period].carry_m3

    if carry(0.0) > tolerance:
        return math.nan
    high = 1e4
    if carry(high) <= tolerance:
        return math.inf
    low = 0.0
    for _ in range(200):
        middle = 0.5 * (low + high)
        if carry(middle) <= tolerance:
            low = middle
        else:
            high = middle
    return low


def random_case(seed: int, units: int, periods: int, destinations: int, closures: bool = True) -> BalanceCase:
    """Un caso aleatorio (``random.Random(seed)``, repetible): unidades con K entre 1,05 y 1,5 (alguna suelta), volúmenes in situ de 1.000 a 50.000 m³ por periodo, destinos con
    prioridades 1 a ``destinations`` repartidas al azar, capacidad entre el 15 y el 55 % del estéril y apertura entre el primer periodo y la mitad; con ``closures``, algunos cierran
    antes del último periodo. S, R y O son pequeños (≤ 2.000 m³): ningún periodo falta material."""
    rng = random.Random(seed)
    swollen_guess = 0.0
    built: list[SterileUnit] = []
    for index in range(units):
        loose = rng.random() < 0.2
        volumes = tuple(round(rng.uniform(1000.0, 50000.0), 1) for _ in range(periods))
        swollen_guess += sum(volumes) * 1.3
        built.append(SterileUnit(f"u{index + 1}", volumes, None if loose else round(rng.uniform(1.05, 1.5), 3), loose))
    priorities = list(range(1, destinations + 1))
    rng.shuffle(priorities)
    dests: list[Destination] = []
    for index in range(destinations):
        capacity = round(rng.uniform(0.15, 0.55) * swollen_guess / max(destinations, 1) * 2.0, 1)
        opens = rng.randrange(0, max(1, periods // 2))
        closes = periods - 1 if not closures or rng.random() < 0.5 else rng.randrange(opens, periods)
        dests.append(Destination(f"D{index + 1}", priorities[index], _constant(capacity, periods), opens, closes))
    surplus = tuple(round(rng.uniform(0.0, 2000.0), 1) for _ in range(periods))
    reexc = tuple(round(rng.uniform(0.0, 2000.0), 1) for _ in range(periods))
    other = tuple(round(rng.uniform(0.0, 1500.0), 1) if rng.random() < 0.5 else 0.0 for _ in range(periods))
    return BalanceCase(tuple(f"P{p + 1}" for p in range(periods)), tuple(built), tuple(dests), surplus, reexc, other)


SCALE_BALANCE_SEED = 20261129


def scale_balance_case(destinations: int = 10, periods: int = 20, units: int = 10) -> BalanceCase:
    """El caso de RNF-031-03: 10 destinos × 20 periodos × 10 unidades (aleatorio y repetible)."""
    return random_case(SCALE_BALANCE_SEED, units, periods, destinations)


def balance_fingerprint(case: BalanceCase) -> str:
    """El SHA-256 de un caso (por su ``repr``, repetible): para anotar los datos a escala y comprobar que el generador es determinista."""
    return hashlib.sha256(repr(case).encode()).hexdigest()
