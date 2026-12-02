# SPDX-License-Identifier: GPL-3.0-or-later
"""La inserción de la rampa por guía en una superficie de la rejilla (spec 032, T09; HU-032-2; RF-032-09, RF-032-10; plan 032 §5.4
A6, con la N-2 de la sesión principal; S-5).

Es una de las piezas de ``design`` que ``reserves`` podrá llamar (S-5: el frente de un avance, T20): **solo habla de arrays y de
números** (la superficie, las cotas de la banda en su ventana de la rejilla, la altura de banco, la tangente de la cara, la berma y el
ancla llegan como números, no como un ``BenchProfile`` ni como una ``GuideBand``) y la rejilla, como ``gis.grid.Grid``.

**El modo «ampliar»** (``widen``; A6). La banda son sus celdas (las de centro dentro de su polígono, D-16 de la 013; quien llama las da
con la cota de la rasante, ``NaN`` fuera de ella: ``pit_guide_axis.band_cells``). Cada celda de la banda es **semilla** de una envolvente
ascendente **euclídea exacta** (``envelopes.exact_steps``, H-3: el *chamfer* daría 0,09 m de error en una cara de 12 m) con la pendiente
media del perfil ``t = h/a`` (``a = h/tan α + B``), y la envolvente se escalona en corte con ``benching.bench_cut`` con la altura y el
ancla de la corta, de modo que sus bermas quedan en las mismas cotas ``z₀ + n·h`` que las de la superficie. El resultado es ``S' =
mín(S, máx(C, D))`` fuera de la banda y la cota de la rasante en ella, con ``D`` la envolvente **descendente** exacta de la banda con
``tan α`` (abajo).

- **La siembra (N-2).** Sembrar la envolvente con la cota de la rasante ``z`` dejaría un escalón vertical en el borde de la banda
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
- **La ventana** (A6). Como ``C ≥ E`` y ``E(p) ≥ E_mín + t·d(p, banda)``, ``C`` no corta nada a más de ``(S_máx − E_mín)/t`` de las
  celdas de la banda (``S_máx``, la mayor cota de la superficie con dato): la envolvente se calcula solo en la caja de la banda ampliada
  ese alcance y una celda, recortada a la rejilla. Fuera de ella la superficie sale **bit a bit** como entró.
- **La rejilla manda** (ADR-0014). Las semillas son los centros de las celdas de la banda: la cara arranca en el centro de la celda de la
  banda más próxima, no en el borde exacto del polígono, que queda entre 0 y una celda más allá. Frente a la inserción continua del
  oráculo (``tests/support/pit_guide_hand.py``) la diferencia de cota de una celda es, como mucho, ``tan α`` por esa distancia.

**Lo que da** (:class:`Inserted`): la superficie con la rampa (la rejilla entera, nueva y de solo lectura), la ventana y, en ella, las
celdas de la banda, las de **desmonte de más** (fuera de la banda, ``S' < S``) y las de la banda **por encima** de la superficie (las
que comprueba el terraplén de A9, T12). Una celda sin dato (``NaN``) sigue sin dato: ni la rampa ni la envolvente lo inventan. Ninguna
entrada se modifica. Por pasos de ``budget_s`` como mucho (:func:`insert_steps`, ``Progress``) y de una vez (:func:`insert`). El modo
«dentro» (A7) es de la T10 y el caballón (A8), de la T11.

Python puro (nivel 8), con numpy.
"""

from __future__ import annotations

import math
from collections.abc import Generator, Iterator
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

__all__ = ["MODES", "Inserted", "insert", "insert_steps", "reach_m", "seed_levels"]

MODES: tuple[str, ...] = ("widen",)
"""Los modos de la inserción que hay: «ampliar» (``widen``, A6)."""
LEVEL_TOL_M = 1e-9
"""Lo que puede faltarle a una rasante para ser de la berma de encima (m): una cota de berma calculada con redondeo no siembra el
banco de debajo."""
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


def seed_levels(levels: np.ndarray, *, height_m: float, tan_face: float, berm_m: float, anchor_m: float) -> np.ndarray:
    """Las semillas de la envolvente de las cotas de rasante ``levels`` (m; N-2): ``E = z_k + (z − z_k)·h/(a·tan α)``, con ``a = h/tan α +
    B`` y ``z_k = z₀ + ⌊(z − z₀)/h⌋·h`` la cota de berma de debajo (a :data:`LEVEL_TOL_M` de una cota de berma, la rasante es de esa
    berma: ``E = z``). Es el inverso del escalón en corte: ``bench_cut(E) = z``. ``NaN`` (y ``±inf``) siguen como están. Array nuevo."""
    h = _positive(height_m, "la altura de banco")
    tangent = _positive(tan_face, "la tangente de la cara")
    berm = _positive(berm_m, "la berma", zero=True)
    base = _finite(anchor_m, "el ancla")
    z = np.asarray(levels, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        below = base + np.floor((z - base + LEVEL_TOL_M) / h) * h
        below = np.minimum(below, z)  # la que cae a LEVEL_TOL_M por debajo de una berma, a la berma
        return below + (z - below) * (h / (h + berm * tangent))


def reach_m(surface_max_m: float, seed_min_m: float, *, height_m: float, tan_face: float, berm_m: float) -> float:
    """El alcance de la inserción (m): ``(S_máx − E_mín)·a/h``, la distancia a la banda a partir de la cual el escalón de la envolvente ya
    no baja de ninguna cota de la superficie (0 si ``S_máx ≤ E_mín``)."""
    h = _positive(height_m, "la altura de banco")
    run = h / _positive(tan_face, "la tangente de la cara") + _positive(berm_m, "la berma", zero=True)
    return max(_finite(surface_max_m, "la cota máxima de la superficie") - _finite(seed_min_m, "la semilla mínima"), 0.0) * run / h


@dataclass(frozen=True, slots=True, eq=False)
class Inserted:
    """Una rampa insertada: ``surface`` (m, la rejilla entera, nueva y de solo lectura: la de partida fuera de la ventana, bit a bit), la
    ventana ``rows`` × ``cols`` de la rejilla y, en ella (máscaras de su forma, de solo lectura), ``band`` (las celdas de la banda, a la
    cota de su rasante), ``cut`` (fuera de la banda, las que bajan: el desmonte de más, ``S' < S``) y ``fill`` (las de la banda por encima
    de la superficie de partida, ``z > S``); el modo y el alcance (``reach_m``, m) con el que se calculó la ventana."""

    surface: np.ndarray
    rows: slice
    cols: slice
    band: np.ndarray
    cut: np.ndarray
    fill: np.ndarray
    mode: str
    reach_m: float

    def __post_init__(self) -> None:
        for name in ("surface", "band", "cut", "fill"):
            getattr(self, name).flags.writeable = False


def _check(surface: np.ndarray, grid: Grid, levels: np.ndarray, rows: slice, cols: slice, mode: str) -> tuple[slice, slice]:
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
    return slice(r0, r1), slice(c0, c1)


def _empty(surface: np.ndarray, mode: str) -> Inserted:
    nothing = np.zeros((0, 0), dtype=bool)
    return Inserted(surface.copy(), slice(0, 0), slice(0, 0), nothing, nothing.copy(), nothing.copy(), mode, 0.0)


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


def _units(surface: np.ndarray, grid: Grid, levels: np.ndarray, rows: slice, cols: slice, *, mode: str, height_m: float,
           tan_face: float, berm_m: float, anchor_m: float, name: str, budget_s: float) -> Generator[None, None, Inserted]:
    """Las unidades de :func:`insert_steps`."""
    yield None
    band_local = np.isfinite(levels)
    if not band_local.any():
        return _empty(surface, mode)
    seeds_local = seed_levels(levels, height_m=height_m, tan_face=tan_face, berm_m=berm_m, anchor_m=anchor_m)
    finite = surface[np.isfinite(surface)]
    yield None
    if not finite.size:
        return _empty(surface, mode)
    reach = reach_m(float(finite.max()), float(seeds_local[band_local].min()), height_m=height_m, tan_face=tan_face, berm_m=berm_m)
    pad = int(math.ceil(reach / grid.dx)) + 1
    where = np.argwhere(band_local)
    r_lo, c_lo = (int(v) for v in where.min(axis=0))
    r_hi, c_hi = (int(v) for v in where.max(axis=0))
    w_rows = slice(max(rows.start + r_lo - pad, 0), min(rows.start + r_hi + pad + 1, grid.nrows))
    w_cols = slice(max(cols.start + c_lo - pad, 0), min(cols.start + c_hi + pad + 1, grid.ncols))
    shape = (w_rows.stop - w_rows.start, w_cols.stop - w_cols.start)
    seed = np.full(shape, np.inf)
    band = np.zeros(shape, dtype=bool)
    level = np.full(shape, np.nan)
    # lo común a la ventana de las cotas y a la de la inserción (todas las celdas de la banda están en las dos)
    r_a, r_b = max(rows.start, w_rows.start), min(rows.stop, w_rows.stop)
    c_a, c_b = max(cols.start, w_cols.start), min(cols.stop, w_cols.stop)
    given = (slice(r_a - rows.start, r_b - rows.start), slice(c_a - cols.start, c_b - cols.start))
    inner = (slice(r_a - w_rows.start, r_b - w_rows.start), slice(c_a - w_cols.start, c_b - w_cols.start))
    seed[inner] = np.where(band_local[given], seeds_local[given], np.inf)
    band[inner] = band_local[given]
    level[inner] = levels[given]
    window = Grid(grid.west + w_cols.start * grid.dx, grid.north - w_rows.start * grid.dy, grid.dx, grid.dy, shape[1], shape[0])
    run = height_m / tan_face + berm_m
    envelope = yield from _envelope(seed, window, height_m / run, Direction.UP, name, budget_s)
    below = yield from _envelope(np.where(band, level, -np.inf), window, tan_face, Direction.DOWN, name, budget_s)
    found = surface.copy()
    base = surface[w_rows, w_cols]
    out = found[w_rows, w_cols]
    cut = np.zeros(shape, dtype=bool)
    fill = np.zeros(shape, dtype=bool)
    band_rows = max(1, BAND_CELLS // max(1, shape[1]))
    for top in range(0, shape[0], band_rows):
        part = slice(top, min(top + band_rows, shape[0]))
        stairs = bench_cut(envelope.grid[part], height_m, tan_face, berm_m, anchor_m)
        np.maximum(stairs, below.grid[part], out=stairs)  # nunca más de α por debajo del borde de la banda
        here = base[part]
        with np.errstate(invalid="ignore"):
            lowered = np.fmin(here, stairs)  # NaN en la superficie: fmin daría la escalera; se deja sin dato abajo
            lowered[~np.isfinite(here)] = np.nan
            mine = band[part] & np.isfinite(here)
            lowered[mine] = level[part][mine]
            cut[part] = ~band[part] & (lowered < here)
            fill[part] = mine & (level[part] > here)
        out[part] = lowered
        yield None
    return Inserted(found, w_rows, w_cols, band, cut, fill, mode, reach)


def insert_steps(surface: np.ndarray, grid: Grid, levels: np.ndarray, *, rows: slice, cols: slice, mode: str, height_m: float,
                 tan_face: float, berm_m: float, anchor_m: float, name: str = "", budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Inserta una rampa por guía en la superficie ``surface`` (m, float64, de la forma de ``grid``, ``NaN`` sin dato) por pasos de
    ``budget_s`` como mucho (plan A6; véase el módulo): ``levels`` son las cotas de la rasante de las celdas de la banda (m; ``NaN`` fuera
    de ella) en la ventana ``rows`` × ``cols`` de la rejilla (la de ``pit_guide_axis.band_cells``); ``mode``, uno de :data:`MODES`;
    ``height_m`` (``h``), ``tan_face`` (``tan α``), ``berm_m`` (``B``) y ``anchor_m`` (``z₀``), el perfil de banco y el ancla de la corta
    (las mismas cotas de berma que la superficie). El último ``Progress`` (fase «pit_guide_insert») lleva en ``result`` el
    :class:`Inserted`. Cerrar el generador a mitad no deja nada; las entradas no se modifican.

    Una forma que no casa, celdas no cuadradas, un modo desconocido o un dato del perfil que no es un número finito positivo (la berma, no
    negativo) son errores del programa (``ValueError``) al llamar. La envolvente comprueba su punto fijo (RF-013-15) y lanza su
    ``DesignError`` si falla, con ``name`` como nombre."""
    cells = np.asarray(surface, dtype=np.float64)
    cotas = np.asarray(levels, dtype=np.float64)
    rows, cols = _check(cells, grid, cotas, rows, cols, mode)
    _positive(height_m, "la altura de banco")
    _positive(tan_face, "la tangente de la cara")
    _positive(berm_m, "la berma", zero=True)
    _finite(anchor_m, "el ancla")
    work = _units(cells, grid, cotas, rows, cols, mode=mode, height_m=float(height_m), tan_face=float(tan_face), berm_m=float(berm_m),
                  anchor_m=float(anchor_m), name=name, budget_s=budget_s)
    return pace_progress(work, budget_s, phase=_PHASE, running=_RUNNING, finished=_FINISHED)


def insert(surface: np.ndarray, grid: Grid, levels: np.ndarray, *, rows: slice, cols: slice, mode: str, height_m: float, tan_face: float,
           berm_m: float, anchor_m: float, name: str = "") -> Inserted:
    """:func:`insert_steps` de una vez: el :class:`Inserted`."""
    result = None
    for progress in insert_steps(surface, grid, levels, rows=rows, cols=cols, mode=mode, height_m=height_m, tan_face=tan_face,
                                 berm_m=berm_m, anchor_m=anchor_m, name=name):
        result = progress.result
    assert isinstance(result, Inserted)
    return result
