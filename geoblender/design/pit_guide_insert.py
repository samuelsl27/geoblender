# SPDX-License-Identifier: GPL-3.0-or-later
"""La inserción de la rampa por guía en una superficie de la rejilla (spec 032, T09, T10 y T11; HU-032-2; RF-032-09 a RF-032-12;
plan 032 §5.4 A6, A7 y A8; S-5).

Es una de las piezas de ``design`` que ``reserves`` podrá llamar (S-5: el frente de un avance, T20): **solo habla de arrays y de
números** (la superficie, las cotas de la banda y de su anillo en su ventana de la rejilla, el terreno de partida, la altura de banco, la
tangente de la cara, la berma y el ancla llegan como números, no como un ``BenchProfile`` ni como una ``GuideBand``) y la rejilla, como
``gis.grid.Grid``.

**El modo «ampliar»** (``widen``; A6). La banda son sus celdas (las de centro dentro de su polígono, D-16 de la 013; quien llama las da
con la cota de la rasante, ``NaN`` fuera de ella: ``pit_guide_axis.band_cells``). Cada celda de la banda es **semilla** de una envolvente
ascendente **euclídea exacta** (``envelopes.exact_steps``, H-3: el *chamfer* daría 0,09 m de error en una cara de 12 m) con la pendiente
media del perfil ``t = h/a`` (``a = h/tan α + B``), y la envolvente se escalona en corte con ``benching.bench_cut`` con la altura y el
ancla de la corta, de modo que sus bermas quedan en las mismas cotas ``z₀ + n·h`` que las de la superficie. El resultado es ``S' =
mín(S, máx(C, D))`` fuera de la banda y la cota de la rasante en ella, con ``D`` la envolvente **descendente** exacta de la banda con
``tan α`` (abajo).

- **La siembra.** Sembrar la envolvente con la cota de la rasante ``z`` dejaría un escalón vertical en el borde de la banda
  (``bench_cut(z) − z`` llega a ``h·B·tan α/(h + B·tan α)``). Se siembra **el inverso del escalón**: ``E = z_k + (z − z_k)·h/(a·tan α)``,
  con ``z_k = z₀ + ⌊(z − z₀)/h⌋·h`` la cota de berma de debajo (una rasante a la cota de una berma es de la berma: ``E = z``), de modo que
  ``bench_cut(E) = z`` en la semilla y, desde el borde, la cara sube con ``α`` hasta la cota de la berma de encima, sigue la berma de
  ``B`` y el banco siguiente (:func:`seed_levels`). Como ``bench_cut`` no baja al crecer ``E``, ``C`` es el **mínimo de los escalones
  que arrancan en cada celda de la banda**: la cara de cada banco de encima retrocede el ancho de la banda más lo que pide su ángulo
  (RF-032-09).
- **Por qué entroncan las bermas** (RF-032-10). ``C`` tiene sus bermas en las cotas de las de ``S``: donde la rasante cruza la cota de
  una berma, la berma retranqueada que acompaña a la rampa por el lado de la roca (la de las celdas de debajo de esa cota) y la de ``S``
  por el lado del hueco (las de encima) se juntan a esa cota; ninguna berma se corta.
- **Ninguna cara pasa de α** (RF-032-09). La envolvente exacta tiene pendiente ``t`` entre centros de celda y el escalón la multiplica
  por ``a·tan α/h`` como mucho: entre dos celdas, ``|C(p) − C(q)| ≤ tan α·|p − q|``. El borde de la banda arranca con la cara de ``α`` (la
  siembra). Pero el escalón de **otra** parte de la banda puede bajar al lado de una celda más alta: donde la rampa acaba de cruzar la
  cota de una berma, la berma que dejan las celdas de debajo pasa junto a las de encima, y el borde de la banda quedaría como un escalón
  (en CE-032-01, 1,0 m en una celda de 0,5 m: 63,6°). Por eso ``C`` nunca baja de ``D(p) = máx_q [z(q) − tan α·|p − q|]`` (la envolvente
  descendente exacta de las celdas de la banda con su cota): desde el borde de la banda, la cara baja con ``α`` como mucho. ``D`` no
  rellena nada (``mín`` con ``S``) y donde la banda no se vuelve sobre sí misma no cuenta (``D ≤ C``).

**El anillo** (A6 y A7, T10). Con solo las celdas de la banda como semillas, la cara arranca en el centro de la celda de la banda más
próxima, no en el borde del polígono, que queda entre 0 y una celda más allá: el desmonte de más salía corto un 1,4 a un 3,3 % frente a la
inserción continua. Por eso quien llama da también **el borde de la banda con su cota** (``rings``: anillos ``(k, 3)`` con la cota de cada
vértice, lineal a lo largo de cada lado; el de ``pit_guide_axis.band_cells``) y las celdas de fuera de la banda a menos de
:data:`RING_CELLS` celdas de él son semillas con **su valor exacto**: el de la envolvente continua desde el borde, ``mín_q [E(z(q)) +
t·|p − q|]`` en la que se escalona y ``máx_q [z(q) − tan α·|p − q|]`` en ``D``, en forma cerrada lado a lado (en cada tramo de lado entre
dos cotas de berma la semilla es lineal a lo largo del lado). **No vale la cota del punto más próximo del borde**: la semilla salta
``h·(1 − h/(a·tan α))`` en cada cota de berma (el inverso del escalón), de modo que junto al cruce de una berma el mínimo está en el lado de
debajo aunque el punto más próximo esté en el de encima (en la banda de CE-032-01 que cruza la berma de 410 m, el punto más próximo dejaba
el desmonte de más un 0,33 % corto; el valor exacto, a lo que da la envolvente entre centros de celda). Así la cara sale del borde del
polígono, no del centro de una celda, y la envolvente exacta la lleva hacia fuera.

**El modo «dentro»** (``inside``; A7, RF-032-11). La rampa va sobre material que se deja: ``E↓`` es la envolvente **descendente** exacta
de las semillas de la banda y de su anillo, ``F = bench_fill(E↓)`` con las mismas anclas (*berma primero*: desde el borde de la banda la
cara baja con ``α`` hasta la cota de la berma de debajo y sigue su berma de ``B``), y ``S' = máx(S, mín(F, U, T))`` fuera de la banda y la
cota de la rasante en ella, con ``U`` la envolvente **ascendente** exacta de la banda con ``tan α`` (el espejo de ``D``) y ``T`` el terreno
de partida: **nada sube del terreno de partida** y, como la superficie de la corta es el terreno fuera de su huella, **nada cambia fuera de
la huella de la corta**. Es el espejo exacto de «ampliar» (``bench_fill(S, …, z₀) = −bench_cut(−S, …, −z₀)``): se calcula con las mismas
piezas sobre las cotas cambiadas de signo, con la semilla ``E = z_k − (z_k − z)·h/(a·tan α)`` (``z_k`` la cota de berma de encima; a la
cota de una berma, ``E = z``: la cara baja desde el borde). **Fuera de la banda nada baja** (``S' ≥ S``: 0 m³ de desmonte fuera de la corta
sin rampa) y el **volumen que se deja** es ``Σ (mín(S', T) − S)·dx²`` donde sube (``left_m3``: lo que la rampa en el aire deja por encima
del terreno no es material que se deja, sino terraplén, que comprueba la T12).

- **La ventana** (A6 y A7). Como ``C ≥ E`` y ``E(p) ≥ E_mín + t·d(p, banda)``, ``C`` no corta nada a más de ``(S_máx − E_mín)/t`` de las
  celdas de la banda y de su anillo (``S_máx``, la mayor cota de la superficie con dato; en «dentro», ``(E_máx − S_mín)/t``): la envolvente
  se calcula solo en la caja de esas celdas ampliada ese alcance y una celda, recortada a la rejilla. Fuera de ella la superficie sale **bit
  a bit** como entró.
- **La rejilla manda** (ADR-0014). Las semillas son centros de celda: sin el anillo, la cara arranca en el centro de la celda de la banda
  más próxima y la diferencia de cota de una celda frente a la inserción continua es, como mucho, ``tan α`` por esa distancia; con él, la
  que queda es la de la envolvente exacta entre centros de celda del anillo.

**Lo que da** (:class:`Inserted`): la superficie con la rampa (la rejilla entera, nueva y de solo lectura), la ventana y, en ella, las
celdas de la banda, las de **desmonte de más** (fuera de la banda, ``S' < S``), las de la banda **por encima** de la superficie (las que
comprueba el terraplén de A9, T12) y, en «dentro», las que **suben** (``S' > S``) con el volumen que se deja. Una celda sin dato (``NaN``)
sigue sin dato: ni la rampa ni la envolvente lo inventan; en «dentro», donde el terreno no tiene dato, la superficie no sube. Ninguna entrada
se modifica. Por pasos de ``budget_s`` como mucho (:func:`insert_steps`, ``Progress``) y de una vez (:func:`insert`).

**El caballón** (A8, RF-032-12; T11). Con ``hump_m`` = ``d`` > 0, en la **franja del lado del hueco** —las celdas de fuera de la banda a
``d`` como mucho del borde de la banda que mira al hueco (``hollow``: por vértice de cada anillo de ``rings``, si el lado que empieza en
él es de ese borde; el de ``pit_guide_axis.band_cells``), cuyo punto más próximo del borde está en uno de esos lados (no en los extremos de
la banda ni en el borde de la roca: allí la cara de la corta sube y no se toca) y que quedan fuera del polígono— lo que la inserción deja
**por encima de la rasante** (la del punto más próximo de ese borde, lineal en cada lado) baja a ella: así no queda un caballón colgado
entre la banda y el hueco (en «ampliar», el que deja el margen: la cara de la envolvente sube desde el borde de la banda y la de la corta
baja hacia el hueco desde la curva de nivel de la rasante). Lo de más allá de ``d`` no se toca. Su volumen sale **aparte**: ``hump`` (las
celdas que bajan), ``hump_top`` (la cota de la que baja cada una) y ``hump_m3`` (``Σ (S'_inserción − z)·dx²``); ``cut``, ``fill``, ``left``
y ``left_m3`` son los de la inserción sin el caballón, de modo que lo que baja la superficie de partida es el desmonte de más, menos lo que
se deja, más el caballón. Con ``d`` = 0 (por defecto), nada.

Python puro (nivel 8), con numpy.
"""

from __future__ import annotations

import math
from collections.abc import Generator, Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass

import numpy as np

from ..core.project.model import Progress
from ..gis.grid import Grid
from ..gis.masks.compile import STEP_BUDGET_S
from .benching import bench_cut
from .envelopes import Envelope, SlopeField, exact_steps
from .model import Direction
from .seeds import pace_progress

__all__ = ["MODES", "RING_CELLS", "Inserted", "insert", "insert_steps", "reach_m", "seed_levels"]

MODES: tuple[str, ...] = ("widen", "inside")
"""Los modos de la inserción: «ampliar» (``widen``, A6) y «dentro» (``inside``, A7)."""
LEVEL_TOL_M = 1e-9
"""Lo que puede faltarle a una rasante para ser de la berma de encima (m; en «dentro», sobrarle para ser de la de debajo): una cota de
berma calculada con redondeo no siembra el banco de al lado."""
RING_CELLS = 2.0
"""El ancho del anillo (celdas): las celdas de fuera de la banda a esta distancia de su borde como mucho (la de su centro) son semillas con
su valor exacto. Medido frente a la inserción continua del oráculo de las pruebas: con una, el desmonte de más (o lo dejado) queda a un
0,09 % en celdas de 1 m; con dos, a menos del 0,06 % en celdas de 1, 0,5 y 0,25 m, también donde la banda cruza la cota de una berma."""
TIE_M = 1e-9
"""Lo que tiene que estar más cerca una celda del borde del hueco que del resto del borde para ser de la franja del caballón (m): frente a
la esquina con un extremo de la banda, las dos distancias son la misma."""
BAND_CELLS = 262_144
"""Las celdas de una banda de filas del escalonado y la composición (un paso): unos pocos milisegundos de numpy."""

_PHASE = "pit_guide_insert"
_RUNNING = "Insertando la rampa por guía…"
_FINISHED = "Rampa por guía insertada"


def _positive(value: float, name: str, *, zero: bool = False) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0.0 or (number == 0.0 and not zero):
        raise ValueError(f"{name} debe ser un número finito {'no negativo' if zero else 'mayor que 0'}, no {value!r}")
    return number


def _finite(value: float, name: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} debe ser un número finito, no {value!r}")
    return number


def _cut_seeds(z: np.ndarray, h: float, tangent: float, berm: float, base: float) -> np.ndarray:
    """``z_k + (z − z_k)·h/(a·tan α)`` con ``z_k`` la berma de debajo (la del escalón en corte)."""
    with np.errstate(invalid="ignore"):
        below = base + np.floor((z - base + LEVEL_TOL_M) / h) * h
        below = np.minimum(below, z)  # la que cae a LEVEL_TOL_M por debajo de una berma, a la berma
        return below + (z - below) * (h / (h + berm * tangent))


def seed_levels(levels: np.ndarray, *, height_m: float, tan_face: float, berm_m: float, anchor_m: float, mode: str = "widen") -> np.ndarray:
    """Las semillas de la envolvente de las cotas de rasante ``levels`` (m), el inverso del escalón del modo ``mode``. En «ampliar», ``E =
    z_k + (z − z_k)·h/(a·tan α)``, con ``a = h/tan α + B`` y ``z_k = z₀ + ⌊(z − z₀)/h⌋·h`` la cota de berma de debajo (a :data:`LEVEL_TOL_M`
    de una cota de berma, la rasante es de esa berma: ``E = z``): ``bench_cut(E) = z``. En «dentro», el espejo, ``E = z_k − (z_k − z)·h/(a·tan
    α)`` con ``z_k`` la de encima: ``bench_fill(E) = z``. ``NaN`` (y ``±inf``) siguen como están. Array nuevo."""
    h = _positive(height_m, "la altura de banco")
    tangent = _positive(tan_face, "la tangente de la cara")
    berm = _positive(berm_m, "la berma", zero=True)
    base = _finite(anchor_m, "el ancla")
    if mode not in MODES:
        raise ValueError(f"el modo de la inserción es uno de {', '.join(MODES)}, no {mode!r}")
    z = np.asarray(levels, dtype=np.float64)
    if mode == "inside":
        return -_cut_seeds(-z, h, tangent, berm, -base)
    return _cut_seeds(z, h, tangent, berm, base)


def reach_m(surface_max_m: float, seed_min_m: float, *, height_m: float, tan_face: float, berm_m: float) -> float:
    """El alcance de la inserción (m): ``(S_máx − E_mín)·a/h``, la distancia a la banda a partir de la cual el escalón de la envolvente ya
    no baja de ninguna cota de la superficie (0 si ``S_máx ≤ E_mín``). En «dentro», con las cotas cambiadas de signo: ``(E_máx − S_mín)·a/h``."""
    h = _positive(height_m, "la altura de banco")
    run = h / _positive(tan_face, "la tangente de la cara") + _positive(berm_m, "la berma", zero=True)
    return max(_finite(surface_max_m, "la cota máxima de la superficie") - _finite(seed_min_m, "la semilla mínima"), 0.0) * run / h


@dataclass(frozen=True, slots=True, eq=False)
class Inserted:
    """Una rampa insertada: ``surface`` (m, la rejilla entera, nueva y de solo lectura: la de partida fuera de la ventana, bit a bit), la
    ventana ``rows`` × ``cols`` de la rejilla y, en ella (máscaras de su forma, de solo lectura), ``band`` (las celdas de la banda, a la
    cota de su rasante), ``cut`` (fuera de la banda, las que bajan: el desmonte de más, ``S' < S``), ``fill`` (las de la banda por encima
    de la superficie de partida, ``z > S``) y ``left`` (en «dentro», las que suben, ``S' > S``: la rampa va sobre material que se deja;
    ninguna en «ampliar»), todas de la inserción sin el caballón; ``hump`` (las que el caballón baja a la rasante, A8) y ``hump_top`` (la
    cota de la que baja cada una, m; ``NaN`` en las demás); el modo, el alcance (``reach_m``, m) con el que se calculó la ventana, el volumen
    que se deja (``left_m3``, m³: ``Σ (mín(S', T) − S)·dx²`` en ``left``; 0 en «ampliar») y el del caballón (``hump_m3``, m³: ``Σ
    (hump_top − z)·dx²``; 0 sin él)."""

    surface: np.ndarray
    rows: slice
    cols: slice
    band: np.ndarray
    cut: np.ndarray
    fill: np.ndarray
    left: np.ndarray
    mode: str
    reach_m: float
    left_m3: float
    hump: np.ndarray
    hump_top: np.ndarray
    hump_m3: float

    def __post_init__(self) -> None:
        for name in ("surface", "band", "cut", "fill", "left", "hump", "hump_top"):
            getattr(self, name).flags.writeable = False


def _check(surface: np.ndarray, grid: Grid, levels: np.ndarray, rows: slice, cols: slice, mode: str, rings: tuple[np.ndarray, ...],
           terrain: np.ndarray | None, hollow: tuple[np.ndarray, ...], hump_m: float) -> tuple[slice, slice]:
    if surface.shape != grid.shape:
        raise ValueError(f"la superficie {surface.shape} no es de la forma de la rejilla {grid.shape}")
    if grid.dx != grid.dy:
        raise ValueError(f"la inserción se calcula en una rejilla de celdas cuadradas, no de {grid.dx} × {grid.dy} m")
    if mode not in MODES:
        raise ValueError(f"el modo de la inserción es uno de {', '.join(MODES)}, no {mode!r}")
    r0, r1, _ = rows.indices(grid.nrows)
    c0, c1, _ = cols.indices(grid.ncols)
    if rows.step not in (None, 1) or cols.step not in (None, 1) or (r1 - r0, c1 - c0) != levels.shape or levels.ndim != 2:
        raise ValueError(f"las cotas de la banda {levels.shape} no son de la forma de su ventana de la rejilla ({rows}, {cols})")
    for ring in rings:
        if ring.ndim != 2 or ring.shape[1] != 3 or len(ring) < 2 or not bool(np.all(np.isfinite(ring))):
            raise ValueError(f"un borde de la banda es un anillo (k, 3) con k ≥ 2 y sus cotas, todo finito; no {ring.shape}")
    if terrain is not None and terrain.shape != grid.shape:
        raise ValueError(f"el terreno de partida {terrain.shape} no es de la forma de la rejilla {grid.shape}")
    if mode == "inside" and terrain is None:
        raise ValueError("la inserción «dentro» necesita el terreno de partida: nada sube por encima de él")
    if hollow and (len(hollow) != len(rings) or any(flags.shape != (len(ring),) for flags, ring in zip(hollow, rings))):
        raise ValueError(f"el lado del hueco del borde es uno por vértice de cada anillo ({len(rings)} anillos), no {[f.shape for f in hollow]}")
    if hump_m > 0.0 and not (rings and hollow):
        raise ValueError("el caballón necesita el borde de la banda (rings) y su lado del hueco (hollow)")
    return slice(r0, r1), slice(c0, c1)


def _empty(surface: np.ndarray, mode: str) -> Inserted:
    nothing = np.zeros((0, 0), dtype=bool)
    return Inserted(surface.copy(), slice(0, 0), slice(0, 0), nothing, nothing.copy(), nothing.copy(), nothing.copy(), mode, 0.0, 0.0,
                    nothing.copy(), np.zeros((0, 0)), 0.0)


def _envelope(seed: np.ndarray, window: Grid, tangent: float, direction: Direction, name: str, budget_s: float
              ) -> Generator[None, None, Envelope]:
    """La envolvente euclídea exacta de ``seed`` en ``window`` (una unidad por paso de ``exact_steps``)."""
    found = None
    steps = exact_steps(seed, window, SlopeField(tangent), direction, name=name, budget_s=budget_s)
    with closing(steps):
        for progress in steps:
            if progress.result is not None:
                found = progress.result
            yield None
    assert isinstance(found, Envelope)  # exact_steps siempre termina con el resultado
    return found


def _placed(values: np.ndarray, rows: slice, cols: slice, w_rows: slice, w_cols: slice, empty: float) -> np.ndarray:
    """``values`` (de la ventana ``rows`` × ``cols``) en la ventana ``w_rows`` × ``w_cols``, con ``empty`` en lo que no viene."""
    shape = (w_rows.stop - w_rows.start, w_cols.stop - w_cols.start)
    found = np.full(shape, empty, dtype=values.dtype)
    r_a, r_b = max(rows.start, w_rows.start), min(rows.stop, w_rows.stop)
    c_a, c_b = max(cols.start, w_cols.start), min(cols.stop, w_cols.stop)
    if r_a < r_b and c_a < c_b:
        found[r_a - w_rows.start:r_b - w_rows.start, c_a - w_cols.start:c_b - w_cols.start] = \
            values[r_a - rows.start:r_b - rows.start, c_a - cols.start:c_b - cols.start]
    return found


def _side_best(start: float, slope: float, along: np.ndarray, across: np.ndarray, rate: float, low: float, high: float,
               sign: float) -> np.ndarray:
    """El óptimo en ``u ∈ [low, high]`` de ``start + slope·u + sign·rate·√((u − along)² + across²)`` (el mínimo con ``sign = +1``, el
    máximo con ``sign = −1``): el punto estacionario recortado y los dos extremos (la función es convexa, o cóncava, en ``u``)."""
    candidates = [np.full(along.shape, low), np.full(along.shape, high)]
    if abs(slope) < rate:
        candidates.append(np.clip(along - sign * slope * across / math.sqrt(rate * rate - slope * slope), low, high))
    values = [start + slope * u + sign * rate * np.hypot(u - along, across) for u in candidates]
    return np.minimum.reduce(values) if sign > 0 else np.maximum.reduce(values)


def _ring(rings: tuple[np.ndarray, ...], band: np.ndarray, grid: Grid, rows: slice, cols: slice, sign: float, *, height_m: float,
          tan_face: float, berm_m: float, anchor_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Las semillas exactas del anillo en la ventana ``rows`` × ``cols`` (cotas con el signo ``sign``; ``anchor_m`` ya con él): ``(la de
    la envolvente que se escalona, +inf fuera del anillo; la de D, −inf fuera)``. Lado a lado de cada borde, en la caja del lado ampliada
    el ancho del anillo, en el marco local de la ventana (sin las coordenadas absolutas); cada lado, partido por las cotas de berma que
    cruza (en cada tramo, ``E(z) = z_k + (z − z_k)·h/(a·tan α)`` es lineal a lo largo del lado: el valor de su extremo de arriba es el
    límite por debajo de la berma, el ínfimo)."""
    shape = band.shape
    stairs = np.full(shape, np.inf)
    faces = np.full(shape, -np.inf)
    near = np.full(shape, np.inf)
    width = RING_CELLS * grid.dx
    t = height_m / (height_m / tan_face + berm_m)
    ratio = height_m / (height_m + berm_m * tan_face)
    origin = np.array([grid.west + cols.start * grid.dx, grid.north - rows.start * grid.dy])
    for ring in rings:
        local = ring[:, :2] - origin
        heights = sign * ring[:, 2]
        for (ax, ay), (bx, by), wa, wb in zip(local, np.roll(local, -1, axis=0), heights, np.roll(heights, -1)):
            lo_c = max(int(math.floor((min(ax, bx) - width) / grid.dx - 0.5)), 0)
            hi_c = min(int(math.ceil((max(ax, bx) + width) / grid.dx - 0.5)) + 1, shape[1])
            lo_r = max(int(math.floor((-max(ay, by) - width) / grid.dy - 0.5)), 0)
            hi_r = min(int(math.ceil((-min(ay, by) + width) / grid.dy - 0.5)) + 1, shape[0])
            if lo_c >= hi_c or lo_r >= hi_r:
                continue
            x = ((np.arange(lo_c, hi_c, dtype=np.float64) + 0.5) * grid.dx)[None, :] - ax
            y = (-(np.arange(lo_r, hi_r, dtype=np.float64) + 0.5) * grid.dy)[:, None] - ay
            length = math.hypot(bx - ax, by - ay)
            ex, ey = ((bx - ax) / length, (by - ay) / length) if length > 0.0 else (1.0, 0.0)
            along = x * ex + y * ey
            across = np.abs(x * ey - y * ex)
            here = (slice(lo_r, hi_r), slice(lo_c, hi_c))
            np.minimum(near[here], np.hypot(np.clip(along, 0.0, length) - along, across), out=near[here])
            rise = (wb - wa) / length if length > 0.0 else 0.0
            np.maximum(faces[here], _side_best(wa, rise, along, across, tan_face, 0.0, length, -1.0), out=faces[here])
            low_n = math.ceil((min(wa, wb) - anchor_m) / height_m)
            high_n = math.floor((max(wa, wb) - anchor_m) / height_m)
            marks = [0.0, *sorted((anchor_m + n * height_m - wa) / rise for n in range(low_n, high_n + 1)
                                  if min(wa, wb) < anchor_m + n * height_m < max(wa, wb)), length]
            for u0, u1 in zip(marks, marks[1:]):
                middle = wa + rise * (u0 + u1) / 2.0
                berm = anchor_m + math.floor((middle - anchor_m) / height_m) * height_m
                start = berm + (wa - berm) * ratio
                np.minimum(stairs[here], _side_best(start, rise * ratio, along, across, t, u0, u1, 1.0), out=stairs[here])
    outside = ~band & (near <= width)
    stairs[~outside] = np.inf
    faces[~outside] = -np.inf
    return stairs, faces


def _strip(rings: tuple[np.ndarray, ...], hollow: tuple[np.ndarray, ...], band: np.ndarray, window: Grid, distance: float) -> np.ndarray:
    """La franja del caballón en la ventana ``window`` (A8): la cota de la rasante del punto más próximo del borde del hueco en las celdas de
    fuera de ``band`` y del polígono a ``distance`` como mucho de él cuyo punto más próximo del borde entero está en un lado del hueco (a
    :data:`TIE_M`: una celda frente a una esquina con un extremo no lo es); ``NaN`` en las demás. Lado a lado, en la caja de cada lado
    ampliada ``distance``, en el marco local de la ventana."""
    shape = band.shape
    near_hollow = np.full(shape, np.inf)
    near_other = np.full(shape, np.inf)
    level = np.full(shape, np.nan)
    origin = np.array([window.west, window.north])
    for ring, flags in zip(rings, hollow):
        local = ring[:, :2] - origin
        x_ring, y_ring = local[:, 0], local[:, 1]
        counter = float(np.dot(x_ring, np.roll(y_ring, -1)) - np.dot(y_ring, np.roll(x_ring, -1))) > 0.0
        outward = 1.0 if counter else -1.0  # fuera del polígono: a la derecha de cada lado si es antihorario, a la izquierda si no
        for (ax, ay), (bx, by), za, zb, flag in zip(local, np.roll(local, -1, axis=0), ring[:, 2], np.roll(ring[:, 2], -1), flags):
            lo_c = max(int(math.floor((min(ax, bx) - distance) / window.dx - 0.5)), 0)
            hi_c = min(int(math.ceil((max(ax, bx) + distance) / window.dx - 0.5)) + 1, shape[1])
            lo_r = max(int(math.floor((-max(ay, by) - distance) / window.dy - 0.5)), 0)
            hi_r = min(int(math.ceil((-min(ay, by) + distance) / window.dy - 0.5)) + 1, shape[0])
            if lo_c >= hi_c or lo_r >= hi_r:
                continue
            x = ((np.arange(lo_c, hi_c, dtype=np.float64) + 0.5) * window.dx)[None, :] - ax
            y = (-(np.arange(lo_r, hi_r, dtype=np.float64) + 0.5) * window.dy)[:, None] - ay
            length = math.hypot(bx - ax, by - ay)
            ex, ey = ((bx - ax) / length, (by - ay) / length) if length > 0.0 else (1.0, 0.0)
            along = x * ex + y * ey
            across = x * ey - y * ex  # > 0 a la derecha del lado
            u = np.clip(along, 0.0, length)
            gap = np.hypot(u - along, across)
            here = (slice(lo_r, hi_r), slice(lo_c, hi_c))
            if flag:
                better = (gap < near_hollow[here]) & (outward * across > 0.0)
                near_hollow[here] = np.where(better, gap, near_hollow[here])
                rise = (zb - za) / length if length > 0.0 else 0.0
                level[here] = np.where(better, za + rise * u, level[here])
            else:
                np.minimum(near_other[here], gap, out=near_other[here])
    strip = ~band & (near_hollow <= distance) & (near_hollow < near_other - TIE_M)
    return np.where(strip, level, np.nan)


def _units(surface: np.ndarray, grid: Grid, levels: np.ndarray, rows: slice, cols: slice, *, mode: str, height_m: float,
           tan_face: float, berm_m: float, anchor_m: float, rings: tuple[np.ndarray, ...], terrain: np.ndarray | None,
           hollow: tuple[np.ndarray, ...], hump_m: float, name: str, budget_s: float) -> Generator[None, None, Inserted]:
    """Las unidades de :func:`insert_steps`. «Dentro» es «ampliar» con las cotas cambiadas de signo (``sign = −1``): la superficie, las
    cotas de la banda y de su borde y el ancla; las distancias no cambian."""
    yield None
    sign = -1.0 if mode == "inside" else 1.0
    band_local = np.isfinite(levels)
    if not band_local.any():
        return _empty(surface, mode)
    flipped = sign * surface
    anchor = sign * anchor_m
    t = height_m / (height_m / tan_face + berm_m)
    seeds_local = np.where(band_local, _cut_seeds(sign * levels, height_m, tan_face, berm_m, anchor), np.inf)
    edge = np.where(band_local, sign * levels, -np.inf)
    if rings:
        ring_stairs, ring_faces = _ring(rings, band_local, grid, rows, cols, sign, height_m=height_m, tan_face=tan_face,
                                        berm_m=berm_m, anchor_m=anchor)
        seeds_local = np.minimum(seeds_local, ring_stairs)
        edge = np.maximum(edge, ring_faces)
    seeded = np.isfinite(seeds_local)
    finite = flipped[np.isfinite(flipped)]
    yield None
    if not finite.size:
        return _empty(surface, mode)
    reach = reach_m(float(finite.max()), float(seeds_local[seeded].min()), height_m=height_m, tan_face=tan_face, berm_m=berm_m)
    pad = int(math.ceil(reach / grid.dx)) + 1
    where = np.argwhere(seeded)
    r_lo, c_lo = (int(v) for v in where.min(axis=0))
    r_hi, c_hi = (int(v) for v in where.max(axis=0))
    w_rows = slice(max(rows.start + r_lo - pad, 0), min(rows.start + r_hi + pad + 1, grid.nrows))
    w_cols = slice(max(cols.start + c_lo - pad, 0), min(cols.start + c_hi + pad + 1, grid.ncols))
    if hump_m > 0.0:  # la franja del caballón, en la ventana aunque la envolvente no llegue a ella
        corners = np.vstack([ring[:, :2] for ring in rings])
        x_lo, y_lo = corners.min(axis=0) - hump_m
        x_hi, y_hi = corners.max(axis=0) + hump_m
        w_rows = slice(max(min(w_rows.start, int(math.floor((grid.north - y_hi) / grid.dy)) - 1), 0),
                       min(max(w_rows.stop, int(math.ceil((grid.north - y_lo) / grid.dy)) + 1), grid.nrows))
        w_cols = slice(max(min(w_cols.start, int(math.floor((x_lo - grid.west) / grid.dx)) - 1), 0),
                       min(max(w_cols.stop, int(math.ceil((x_hi - grid.west) / grid.dx)) + 1), grid.ncols))
    shape = (w_rows.stop - w_rows.start, w_cols.stop - w_cols.start)
    seed = _placed(seeds_local, rows, cols, w_rows, w_cols, np.inf)
    band = _placed(band_local, rows, cols, w_rows, w_cols, False)
    level = _placed(levels, rows, cols, w_rows, w_cols, np.nan)
    face_seed = _placed(edge, rows, cols, w_rows, w_cols, -np.inf)
    window = Grid(grid.west + w_cols.start * grid.dx, grid.north - w_rows.start * grid.dy, grid.dx, grid.dy, shape[1], shape[0])
    envelope = yield from _envelope(seed, window, t, Direction.UP, name, budget_s)  # con su signo: en «dentro», la descendente
    below = yield from _envelope(face_seed, window, tan_face, Direction.DOWN, name, budget_s)
    strip = _strip(rings, hollow, band, window, hump_m) if hump_m > 0.0 else None
    yield None
    found = surface.copy()
    base = surface[w_rows, w_cols]
    out = found[w_rows, w_cols]
    ground = None if terrain is None else terrain[w_rows, w_cols]
    cut = np.zeros(shape, dtype=bool)
    fill = np.zeros(shape, dtype=bool)
    left = np.zeros(shape, dtype=bool)
    left_m3 = 0.0
    hump = np.zeros(shape, dtype=bool)
    hump_top = np.full(shape, np.nan)
    hump_m3 = 0.0
    band_rows = max(1, BAND_CELLS // max(1, shape[1]))
    for top in range(0, shape[0], band_rows):
        part = slice(top, min(top + band_rows, shape[0]))
        stairs = bench_cut(envelope.grid[part], height_m, tan_face, berm_m, anchor)
        np.maximum(stairs, below.grid[part], out=stairs)  # nunca más de α por debajo (en «dentro», por encima) del borde de la banda
        here = base[part]
        mine = band[part] & np.isfinite(here)
        with np.errstate(invalid="ignore"):
            moved = sign * np.fmin(sign * here, stairs)  # NaN en la superficie: fmin daría la escalera; se deja sin dato abajo
            moved[~np.isfinite(here)] = np.nan
            if ground is not None and sign < 0:
                cap = ground[part]
                moved = np.where(np.isfinite(cap), np.maximum(here, np.minimum(moved, cap)), here)  # ni sobre el terreno ni sin él
            moved[mine] = level[part][mine]
            cut[part] = ~band[part] & (moved < here)
            fill[part] = mine & (moved > here)
            if sign < 0:
                up = moved > here
                left[part] = up
                assert ground is not None  # _check lo exige en «dentro»
                left_m3 += float(np.sum(np.maximum(np.fmin(moved, ground[part])[up] - here[up], 0.0)))
            if strip is not None:  # el caballón (A8): lo que queda por encima de la rasante en la franja baja a ella
                target = strip[part]
                high = np.isfinite(target) & (moved > target)
                hump[part] = high
                hump_top[part][high] = moved[high]
                hump_m3 += float(np.sum(moved[high] - target[high]))
                moved[high] = target[high]
        out[part] = moved
        yield None
    area = grid.dx * grid.dy
    return Inserted(found, w_rows, w_cols, band, cut, fill, left, mode, reach, left_m3 * area, hump, hump_top, hump_m3 * area)


def insert_steps(surface: np.ndarray, grid: Grid, levels: np.ndarray, *, rows: slice, cols: slice, mode: str, height_m: float,
                 tan_face: float, berm_m: float, anchor_m: float, rings: Sequence[np.ndarray] = (), terrain: np.ndarray | None = None,
                 hollow: Sequence[np.ndarray] = (), hump_m: float = 0.0, name: str = "", budget_s: float = STEP_BUDGET_S
                 ) -> Iterator[Progress]:
    """Inserta una rampa por guía en la superficie ``surface`` (m, float64, de la forma de ``grid``, ``NaN`` sin dato) por pasos de
    ``budget_s`` como mucho (plan A6 y A7; véase el módulo): ``levels`` son las cotas de la rasante de las celdas de la banda (m; ``NaN``
    fuera de ella) en la ventana ``rows`` × ``cols`` de la rejilla (la de ``pit_guide_axis.band_cells``, que deja sitio al anillo);
    ``rings``, el borde de la banda con su cota (anillos ``(k, 3)`` absolutos, ``BandCells.rings``; sin él, sin anillo: la cara arranca en
    el centro de la celda de la banda); ``terrain``, el terreno de partida (m, de la forma de ``grid``; lo necesita «dentro» y «ampliar» no
    lo usa); ``mode``, uno de :data:`MODES`; ``height_m`` (``h``), ``tan_face`` (``tan α``), ``berm_m`` (``B``) y ``anchor_m`` (``z₀``),
    el perfil de banco y el ancla de la corta (las mismas cotas de berma que la superficie); ``hump_m``, la distancia del caballón (m, A8;
    0 sin él) y ``hollow``, por vértice de cada anillo de ``rings``, si el lado que empieza en él es del borde del hueco
    (``BandCells.hollow``; lo necesita el caballón). El último ``Progress`` (fase
    «pit_guide_insert») lleva en ``result`` el :class:`Inserted`. Cerrar el generador a mitad no deja nada; las entradas no se modifican.

    Una forma que no casa, celdas no cuadradas, un modo desconocido, un borde que no es ``(k, 3)`` finito con ``k ≥ 2``, «dentro» sin
    terreno, un dato del perfil que no es un número finito positivo (la berma y el caballón, no negativo), un lado del hueco que no es uno
    por vértice de cada anillo o un caballón sin borde o sin su lado del hueco son errores del programa (``ValueError``) al llamar. La envolvente comprueba su punto fijo (RF-013-15) y lanza su ``DesignError`` si falla, con ``name`` como nombre."""
    cells = np.asarray(surface, dtype=np.float64)
    cotas = np.asarray(levels, dtype=np.float64)
    edges = tuple(np.asarray(ring, dtype=np.float64) for ring in rings)
    ground = None if terrain is None else np.asarray(terrain, dtype=np.float64)
    sides = tuple(np.asarray(flags, dtype=bool) for flags in hollow)
    hump = _positive(hump_m, "la distancia del caballón", zero=True)
    rows, cols = _check(cells, grid, cotas, rows, cols, mode, edges, ground, sides, hump)
    _positive(height_m, "la altura de banco")
    _positive(tan_face, "la tangente de la cara")
    _positive(berm_m, "la berma", zero=True)
    _finite(anchor_m, "el ancla")
    work = _units(cells, grid, cotas, rows, cols, mode=mode, height_m=float(height_m), tan_face=float(tan_face), berm_m=float(berm_m),
                  anchor_m=float(anchor_m), rings=edges, terrain=ground, hollow=sides, hump_m=hump, name=name, budget_s=budget_s)
    return pace_progress(work, budget_s, phase=_PHASE, running=_RUNNING, finished=_FINISHED)


def insert(surface: np.ndarray, grid: Grid, levels: np.ndarray, *, rows: slice, cols: slice, mode: str, height_m: float, tan_face: float,
           berm_m: float, anchor_m: float, rings: Sequence[np.ndarray] = (), terrain: np.ndarray | None = None,
           hollow: Sequence[np.ndarray] = (), hump_m: float = 0.0, name: str = "") -> Inserted:
    """:func:`insert_steps` de una vez: el :class:`Inserted`."""
    result = None
    for progress in insert_steps(surface, grid, levels, rows=rows, cols=cols, mode=mode, height_m=height_m, tan_face=tan_face,
                                 berm_m=berm_m, anchor_m=anchor_m, rings=rings, terrain=terrain, hollow=hollow, hump_m=hump_m,
                                 name=name):
        result = progress.result
    assert isinstance(result, Inserted)
    return result
