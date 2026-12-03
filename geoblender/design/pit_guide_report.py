# SPDX-License-Identifier: GPL-3.0-or-later
"""Las comprobaciones de la rampa por guía ya insertada (spec 032, T12; HU-032-2 y 4; RF-032-16, 17 y 18; CE-032-04; plan 032 §5.4 A9).

Se miden sobre la rejilla (ADR-0014: la rejilla manda) con las celdas de la banda (``pit_guide_axis.BandCells``: las de centro dentro de
su polígono, con la abscisa del eje de su punto más próximo y la cota de la rasante) y la inserción (``pit_guide_insert.Inserted``).
Nada se corrige ni se cambia; ninguna entrada se modifica.

- **Terraplén** (:func:`fill_stretches`, RF-032-16, D-8). Las celdas de la banda cuya rasante pasa de **su apoyo** más la tolerancia
  (``tolerance_m``; la HIPÓTESIS de D-8, :data:`FILL_TOLERANCE_M`): en «ampliar», el apoyo es la superficie de la corta sin rampa (la
  corta se excava hasta ella: lo que la rasante quede por encima va en el aire); en «dentro», el terreno de partida (lo que hay entre la
  corta y el terreno se deja: la rampa en un banco sin material que dejar va en terraplén, §8 de la spec). Las celdas se agrupan **en
  tramos por la abscisa**: cada celda cubre su abscisa ± media celda (dentro del eje) y dos tramos separados por una celda o menos son uno.
  De cada tramo, de dónde a dónde va (m), su longitud (la de lo que cubren sus celdas, m; a ≤ una celda), su volumen (**toda la altura** de
  sus celdas sobre el apoyo, ``Σ (z − apoyo)·dx²``, m³: lo que habría que rellenar) y su lugar (el centro de su celda más próxima a la
  mitad del tramo). Sin dato de apoyo no se dice nada.
- **Fuera** (:func:`check_limits`, RF-032-17, RF-018-15). Las celdas de la banda (con sus revueltas, rellanos y apartaderos) sobre un
  **intocable**, en una **zona sin rampa** o fuera del **corte admitido** de la 012 (el límite legal y el perímetro de actuación, ya
  compilados en su máscara): rechazo (``DesignError``, UI-09; nada se registra) con la rampa, el campo de la guía, la longitud del eje
  afectada (m, por tramos como el terraplén), desde dónde (m), el área (m²) y el volumen de banda (m³: el desmonte de la banda allí,
  ``Σ máx(terreno − z, 0)·dx²``) y el lugar (la mitad del primer tramo). Si hay varias causas, manda el intocable, luego la zona sin rampa
  y luego el corte admitido (:data:`REJECTIONS`).
- **Berma estrecha** (:func:`narrow_berms`, RF-032-18). La berma de cada cota que se dé (las de la corta, con su banco) es lo llano a esa
  cota en la superficie con la rampa, sin la banda; se mide **donde la toca la rampa**: en cada celda de berma vecina de la banda (las
  ocho vecinas), el mayor círculo inscrito en la berma que la toca (el de radio la distancia a la celda más próxima que no es berma, la
  banda incluida), y en cada una el mayor de los de su misma pieza de berma a menos de media berma de abscisa (así, donde la berma entronca
  con la rampa cuenta la berma que llega a ella y no la punta que la acompaña unos metros); el ancho es su diámetro menos media celda
  (``2·r − dx/2``: entre centros de celda, a ≤ media celda). Si el menor de una cota es menor que la berma del perfil menos
  :data:`BERM_TOL_CELLS` celdas, es un hallazgo con el banco, el ancho que queda y el lugar; la berma no se cambia. Un estrechamiento más
  corto que media berma a cada lado no se ve.

:func:`check` las hace en ese orden (el rechazo primero) y da los hallazgos en el tipo de la 018 (``pit_model.Finding``): la berma
estrecha, ``berm_width`` (el valor, el ancho que queda; el límite, la berma del perfil); el terraplén, ``ramp_fill`` (el valor, su
volumen en m³; el límite, 0 m³; en el detalle, la rampa, la longitud y el tramo).

**Las cifras** (A10; RF-032-19 y 20; T13), CALCULADO con el ámbito ``{"pit": PIT-nnn, "ramp": código}`` (``provenance.PIT_GUIDE_FIGURES``):

- **Del eje** (:func:`axis_figures`): la longitud del eje; la **de la rampa** (los tramos con pendiente de la rasante poligonal, las revueltas
  con ``g_r`` > 0 incluidas) y la **de los rellanos** (los intermedios y el final; una revuelta en rellano no es un rellano: se cuenta como
  revuelta, y lo que el eje sigue a la tope después, ninguna de las dos); las cotas de arranque y de llegada (las de la rasante en sus
  extremos); la pendiente media y la máxima de la 017 (``GuideAxis``: ``road_gradient.mean_gradient`` en sus estaciones); el radio mínimo
  (el de las curvas y el de eje de las revueltas; no existe sin ninguna); cuántas revueltas, rellanos y apartaderos; y el desvío máximo real
  (el del asiento, ``Seat.deviation_m``).
- **El retranqueo máximo de la coronación** (:func:`crown_setback_m`): de las celdas que la rampa deja por debajo del terreno de partida y
  la corta sin rampa no, la mayor distancia a la más próxima de las que ya lo estaban (centro a centro: a ≤ una celda); 0 si la rampa no
  toca la coronación (en «dentro», nunca).
- **Los volúmenes por banco** (:func:`ramp_volumes`; RF-032-20): en la ventana de la inserción, el **desmonte de más** (lo que la inserción
  baja frente a la corta sin rampa, la banda incluida: de ``S`` a la superficie antes del caballón), lo que **se deja** («dentro»: de ``S`` a
  esa superficie, sin pasar del terreno de partida; ``Inserted.left_m3``), el **caballón** rebajado (de la cota de la que baja a la rasante;
  ``Inserted.hump_m3``) y el **terraplén** (**todo** lo que la banda pasa de su apoyo —la corta sin rampa en «ampliar», el terreno en «dentro»—,
  sin la tolerancia de D-8, que es solo para el hallazgo ``ramp_fill``: con ella, lo de debajo subía la superficie y no entraba en la cifra, y
  las cifras no sumaban el volumen de la corta; RF-032-20). Cada uno se reparte en las rodajas
  ``[z₀ + k·h, z₀ + (k + 1)·h)`` de la corta con ``pit_surface.bench_volumes`` (la fórmula de la 011: el reparto de ``reserves.kernel`` lo
  reproduce, H-7) y cada total es la suma de sus bancos. El volumen de la corta con las rampas es el de la 018 sobre su superficie con ellas
  (``des.pit_cut_m3`` y ``des_pbk_``): banco a banco, el de antes más el desmonte de más menos lo dejado más el caballón (menos el terraplén
  que quede bajo el terreno de partida en «ampliar»: el que pasa del terreno no es volumen de la corta).

:func:`figures` las junta (:class:`GuideFigures`: los valores, los bancos y las cifras con su ámbito). Python puro (nivel 8), con numpy.
"""

from __future__ import annotations

import math
import time
from collections.abc import Generator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from ..core.provenance.figures import FigureSpec
from ..gis.grid import Grid
from .grids import label_components
from .messages import DesignError
from .morphology import dilate
from .params import PitRampParam, pitramp_key
from .pit_guide_axis import BandCells, GuideAxis, GuideBand
from .pit_guide_insert import Inserted
from .pit_model import Finding, FindingKind
from .pit_report import FLAT_TOL_M
from .pit_surface import bench_volumes
from .provenance import PIT_GUIDE_FIGURES, pit_guide_figures

__all__ = ["BERM_TOL_CELLS", "FIGURE_KEYS", "FILL_TOLERANCE_M", "GAP_CELLS", "REJECTIONS", "BenchVolumes", "FillStretch", "GuideFigures",
           "NarrowBerm", "RampVolumes", "axis_figures", "check", "check_limits", "crown_setback_m", "crown_setback_steps", "figures", "figures_steps",
           "fill_stretches", "narrow_berms", "ramp_volumes"]

FILL_TOLERANCE_M: float = 0.5
"""Lo que la rasante puede quedar por encima de su apoyo sin ir en terraplén (m): **HIPÓTESIS** de D-8 de la spec 032 (la de D-6 de la
025), aprobada como propuesta por defecto; quien llama la pasa con su procedencia."""
BERM_TOL_CELLS: float = 1.0
"""Lo que el ancho medido de una berma puede quedarse corto frente a la del perfil sin ser un hallazgo (celdas): la medida entre centros de
celda se queda corta media celda como mucho en una berma recta, y una más en una oblicua."""
GAP_CELLS: float = 1.0
"""Dos tramos por la abscisa separados por esto o menos (celdas) son uno."""
REJECTIONS: Mapping[str, str] = MappingProxyType({"untouchable": "des.pit_guide_band_untouchable", "noramp": "des.pit_guide_band_noramp",
                                                  "cut_allowed": "des.pit_guide_band_outside"})
"""Las causas del rechazo de la banda en el orden en que mandan y su código: el intocable, la zona sin rampa y el corte admitido."""
_BLOCK_PAIRS = 1 << 20
"""Parejas de celdas por bloque de las distancias."""
_TOL = 1e-9


@dataclass(frozen=True, slots=True)
class FillStretch:
    """Un tramo de la banda en terraplén (RF-032-16): de ``start_m`` a ``end_m`` de abscisa (m), su longitud (``length_m``: la que cubren sus
    celdas, m), su volumen (``volume_m3``: toda la altura de sus celdas sobre el apoyo, m³), sus celdas (``cells``) y su lugar (``place``,
    ``(x, y)`` absoluto)."""

    start_m: float
    end_m: float
    length_m: float
    volume_m3: float
    cells: int
    place: tuple[float, float]


@dataclass(frozen=True, slots=True)
class NarrowBerm:
    """Una berma que la rampa deja estrecha (RF-032-18): su ``bench``, su cota (``level_m``), el ancho que queda (``width_m``, m) y el
    lugar (``place``, ``(x, y)`` absoluto: la celda de la berma junto a la banda donde menos)."""

    bench: int
    level_m: float
    width_m: float
    place: tuple[float, float]


def _number(value: float, name: str, *, zero: bool) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0.0 or (number == 0.0 and not zero):
        raise ValueError(f"{name} debe ser un número finito {'no negativo' if zero else 'mayor que 0'}, no {value!r}")
    return number


def _of_grid(array: object, grid: Grid, name: str, dtype: type) -> np.ndarray:
    found = np.asarray(array, dtype=dtype)
    if found.shape != grid.shape:
        raise ValueError(f"{name} {found.shape} no es de la forma de la rejilla {grid.shape}")
    return found


def _centre(grid: Grid, row: int, col: int) -> tuple[float, float]:
    return float(grid.west + (col + 0.5) * grid.dx), float(grid.north - (row + 0.5) * grid.dy)


def _groups(s: np.ndarray, half: float, gap: float, length: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Los tramos de las abscisas ``s``: el orden de las celdas, el tramo de cada una (en ese orden) y, por tramo, dónde empieza y acaba y
    lo que cubren sus celdas (cada una, ``s ± half`` dentro de ``[0, length]``; separados por más de ``gap``, tramos distintos)."""
    order = np.argsort(s, kind="stable")
    lo = np.clip(s[order] - half, 0.0, length)
    hi = np.clip(s[order] + half, 0.0, length)
    reach = np.maximum.accumulate(hi)
    new = np.ones(len(order), dtype=bool)
    new[1:] = lo[1:] > reach[:-1] + gap + _TOL
    group = np.cumsum(new) - 1
    before = np.concatenate([[-np.inf], reach[:-1]])
    before[new] = -np.inf
    covered = np.maximum(hi - np.maximum(lo, before), 0.0)
    count = int(group[-1]) + 1
    starts = np.full(count, np.inf)
    ends = np.full(count, -np.inf)
    np.minimum.at(starts, group, lo)
    np.maximum.at(ends, group, hi)
    return order, group, starts, ends, np.bincount(group, weights=covered, minlength=count)


def _stretches(flagged: np.ndarray, cells: BandCells, grid: Grid, length_m: float, weights: np.ndarray) -> list[FillStretch]:
    """Los tramos por la abscisa de las celdas ``flagged`` de la ventana de ``cells`` con el volumen ``Σ weights·dx²``."""
    rows, cols = np.nonzero(flagged)
    if not len(rows):
        return []
    s = np.asarray(cells.abscissa, dtype=np.float64)[rows, cols]
    order, group, starts, ends, covered = _groups(s, grid.dx / 2.0, GAP_CELLS * grid.dx, length_m)
    area = grid.dx * grid.dy
    found = []
    for number in range(len(starts)):
        mine = order[group == number]
        middle = (starts[number] + ends[number]) / 2.0
        at = mine[int(np.argmin(np.abs(s[mine] - middle)))]
        place = _centre(grid, cells.rows.start + int(rows[at]), cells.cols.start + int(cols[at]))
        found.append(FillStretch(float(starts[number]), float(ends[number]), float(covered[number]), float(np.sum(weights[mine])) * area,
                                 len(mine), place))
    return found


def fill_stretches(cells: BandCells, grid: Grid, support: np.ndarray, *, tolerance_m: float, length_m: float) -> tuple[FillStretch, ...]:
    """Los tramos de la banda en terraplén (A9; RF-032-16; el método, en el módulo): las celdas de ``cells`` (en ``grid``) cuya rasante pasa
    de ``support`` (m, de la forma de la rejilla: en «ampliar», la corta sin rampa; en «dentro», el terreno de partida; ``NaN`` sin dato)
    más ``tolerance_m``, por tramos de la abscisa del eje (de 0 a ``length_m``), en su orden. ``ValueError`` si ``support`` no es de la
    rejilla o un número no es válido (errores del programa)."""
    tolerance = _number(tolerance_m, "la tolerancia del terraplén", zero=True)
    length = _number(length_m, "la longitud del eje", zero=True)
    base = _of_grid(support, grid, "el apoyo de la rampa", np.float64)[cells.rows, cells.cols]
    with np.errstate(invalid="ignore"):
        rise = np.asarray(cells.level, dtype=np.float64) - base
        flagged = np.asarray(cells.inside, dtype=bool) & np.isfinite(rise) & (rise > tolerance)
    return tuple(_stretches(flagged, cells, grid, length, np.where(flagged, rise, 0.0)[flagged]))


def _place(point: tuple[float, float]) -> dict[str, float]:
    return {"x": round(point[0], 2), "y": round(point[1], 2)}


def check_limits(band: GuideBand, cells: BandCells, grid: Grid, *, terrain: np.ndarray, cut_allowed: np.ndarray | None = None,
                 untouchable: np.ndarray | None = None, noramp: np.ndarray | None = None) -> None:
    """La banda frente a los límites (A9; RF-032-17; el método, en el módulo): ``DesignError`` (``des.pit_guide_band_untouchable``,
    ``_noramp`` o ``_outside``, :data:`REJECTIONS`) si alguna celda de la banda ``cells`` de ``band`` cae en ``untouchable`` o en
    ``noramp`` o fuera de ``cut_allowed`` (máscaras de la rejilla entera; ``None``, sin esa restricción), con la longitud del eje afectada,
    desde dónde, el área, el volumen de banda (con ``terrain``, el terreno de partida) y el lugar; si no, nada. ``ValueError`` si una
    máscara o el terreno no son de la rejilla (errores del programa)."""
    ground = _of_grid(terrain, grid, "el terreno de partida", np.float64)[cells.rows, cells.cols]
    inside = np.asarray(cells.inside, dtype=bool)
    masks = {"untouchable": untouchable, "noramp": noramp, "cut_allowed": cut_allowed}
    for reason, code in REJECTIONS.items():
        mask = masks[reason]
        if mask is None:
            continue
        here = _of_grid(mask, grid, f"la máscara «{reason}»", np.bool_)[cells.rows, cells.cols]
        offending = inside & (~here if reason == "cut_allowed" else here)
        if not offending.any():
            continue
        level = np.asarray(cells.level, dtype=np.float64)
        with np.errstate(invalid="ignore"):
            depth = np.where(np.isfinite(ground), np.maximum(ground - level, 0.0), 0.0)
        found = _stretches(offending, cells, grid, band.length_m, depth[offending])
        first = found[0]
        raise DesignError(code, obj=f"Rampa «{band.name}»", field=pitramp_key(band.code, PitRampParam.GUIDE),
                          value=round(sum(item.length_m for item in found), 3), profile=band.name, station=round(first.start_m, 3),
                          area=round(int(offending.sum()) * grid.dx * grid.dy, 3), volume=round(sum(item.volume_m3 for item in found), 3),
                          **_place(first.place))


# --- La berma estrecha ------------------------------------------------------------------------------------------------------


def _shifted(values: np.ndarray, dr: int, dc: int, fill: object) -> np.ndarray:
    """``out[r, c] = values[r + dr, c + dc]`` (``fill`` fuera)."""
    out = np.full(values.shape, fill, dtype=values.dtype)
    rows, cols = values.shape
    out[max(-dr, 0):rows - max(dr, 0), max(-dc, 0):cols - max(dc, 0)] = values[max(dr, 0):rows + min(dr, 0), max(dc, 0):cols + min(dc, 0)]
    return out


_NEIGHBOURS = tuple((dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc)


def _nearest(points: np.ndarray, others: np.ndarray, cap: float) -> np.ndarray:
    """La distancia de cada punto de ``points`` ``(m, 2)`` al más próximo de ``others`` ``(k, 2)``, sin pasar de ``cap``."""
    found = np.full(len(points), cap)
    if not len(others) or not len(points):
        return found
    block = max(1, _BLOCK_PAIRS // len(others))
    for first in range(0, len(points), block):
        part = points[first:first + block]
        distance = np.hypot(part[:, None, 0] - others[None, :, 0], part[:, None, 1] - others[None, :, 1]).min(axis=1)
        found[first:first + block] = np.minimum(found[first:first + block], distance)
    return found


def _berm_width(flat: np.ndarray, labels: np.ndarray, contact: np.ndarray, joint: np.ndarray, abscissa: np.ndarray, dx: float, berm: float
                ) -> tuple[np.ndarray, np.ndarray]:
    """El ancho de la berma ``flat`` (sus piezas, ``labels``) en cada celda de contacto (``contact``, con la ``abscissa`` de la banda
    vecina) del entronque (``joint``): ``(celdas, anchos)``."""
    cap = berm / 2.0 + dx
    candidates = flat & dilate(contact, cap + dx, dx)
    walls = ~flat & dilate(candidates, cap + dx, dx)
    where_p = np.argwhere(candidates)
    where_k = np.argwhere(contact)
    p = where_p * dx
    k = where_k * dx
    radius = _nearest(p, np.argwhere(walls) * dx, cap)
    piece_p = labels[candidates]
    piece_k = labels[contact]
    touching = np.zeros(len(k))
    block = max(1, _BLOCK_PAIRS // max(1, len(p)))
    for first in range(0, len(k), block):
        part = k[first:first + block]
        distance = np.hypot(part[:, None, 0] - p[None, :, 0], part[:, None, 1] - p[None, :, 1])
        fits = (distance <= radius[None, :] + _TOL) & (piece_k[first:first + block, None] == piece_p[None, :])
        touching[first:first + block] = np.max(np.where(fits, radius[None, :], 0.0), axis=1)
    s = abscissa[contact]
    widest = np.zeros(len(k))
    block = max(1, _BLOCK_PAIRS // max(1, len(k)))
    for first in range(0, len(k), block):
        part = k[first:first + block]
        close = np.hypot(part[:, None, 0] - k[None, :, 0], part[:, None, 1] - k[None, :, 1]) <= cap + _TOL  # del mismo lado de la banda
        near = (np.abs(s[first:first + block, None] - s[None, :]) <= berm / 2.0 + _TOL) & close & (piece_k[first:first + block, None] == piece_k[None, :])
        widest[first:first + block] = np.max(np.where(near, touching[None, :], 0.0), axis=1)
    mine = joint[contact]
    return where_k[mine], 2.0 * widest[mine] - dx / 2.0


def narrow_berms(surface: np.ndarray, grid: Grid, levels: np.ndarray, abscissa: np.ndarray, *, rows: slice, cols: slice,
                 berms: Sequence[tuple[int, float]], berm_m: float) -> tuple[NarrowBerm, ...]:
    """Las bermas que la rampa deja estrechas (A9; RF-032-18; el método, en el módulo) en la superficie con la rampa ``surface`` (m, de la
    forma de ``grid``, de celdas cuadradas): la banda son las celdas de ``levels`` con cota (``NaN`` fuera) y ``abscissa`` su abscisa del
    eje, en la ventana ``rows`` × ``cols`` de la rejilla; ``berms``, ``(banco, cota)`` de cada berma de la corta (sin el fondo); ``berm_m``,
    la berma del perfil. Una por cota, la peor, en el orden de ``berms``. ``ValueError`` si una forma no casa o un número no es válido."""
    berm = _number(berm_m, "la berma del perfil", zero=False)
    after = _of_grid(surface, grid, "la superficie con la rampa", np.float64)
    if grid.dx != grid.dy:
        raise ValueError(f"la berma se mide en una rejilla de celdas cuadradas, no de {grid.dx} × {grid.dy} m")
    r0, r1, _ = rows.indices(grid.nrows)
    c0, c1, _ = cols.indices(grid.ncols)
    band_levels = np.asarray(levels, dtype=np.float64)
    along = np.asarray(abscissa, dtype=np.float64)
    if band_levels.shape != (r1 - r0, c1 - c0) or along.shape != band_levels.shape:
        raise ValueError(f"las cotas {band_levels.shape} y las abscisas {along.shape} de la banda no son de su ventana ({rows}, {cols})")
    band_local = np.isfinite(band_levels)
    if not band_local.any() or not berms:
        return ()
    dx = grid.dx
    pad = int(math.ceil((1.5 * berm + 4.0 * dx) / dx)) + 2
    where = np.argwhere(band_local)
    top = max(r0 + int(where[:, 0].min()) - pad, 0)
    bottom = min(r0 + int(where[:, 0].max()) + pad + 1, grid.nrows)
    left = max(c0 + int(where[:, 1].min()) - pad, 0)
    right = min(c0 + int(where[:, 1].max()) + pad + 1, grid.ncols)
    region = after[top:bottom, left:right]
    band = np.zeros(region.shape, dtype=bool)
    s_band = np.full(region.shape, np.nan)
    lo_r, hi_r, lo_c, hi_c = max(top, r0), min(bottom, r1), max(left, c0), min(right, c1)  # la ventana dentro de la región
    inner = (slice(lo_r - top, hi_r - top), slice(lo_c - left, hi_c - left))
    outer = (slice(lo_r - r0, hi_r - r0), slice(lo_c - c0, hi_c - c0))
    band[inner] = band_local[outer]
    s_band[inner] = np.where(band_local, along, np.nan)[outer]
    level_band = np.full(region.shape, np.nan)
    level_band[inner] = band_levels[outer]
    step = np.zeros(region.shape)  # el mayor salto de cota de cada celda de la banda a sus vecinas de la banda
    for dr, dc in _NEIGHBOURS:
        with np.errstate(invalid="ignore"):
            step = np.fmax(step, np.abs(_shifted(level_band, dr, dc, np.nan) - level_band))
    step[~band] = np.nan
    total = np.zeros(region.shape)
    count = np.zeros(region.shape)
    for dr, dc in _NEIGHBOURS:
        near = _shifted(band, dr, dc, False)
        total += np.where(near, np.nan_to_num(_shifted(s_band, dr, dc, np.nan)), 0.0)
        count += near
    found = []
    for bench, level in berms:
        z = float(level)
        with np.errstate(invalid="ignore"):
            flat = np.isfinite(region) & (np.abs(region - z) <= FLAT_TOL_M) & ~band
        contact = flat & (count > 0)
        if not contact.any():
            continue
        closest = np.full(region.shape, np.inf)  # la banda vecina más cerca de la cota de la berma y su salto de cota
        reach = np.zeros(region.shape)
        for dr, dc in _NEIGHBOURS:
            with np.errstate(invalid="ignore"):
                closest = np.fmin(closest, np.abs(_shifted(level_band, dr, dc, np.nan) - z))
            reach = np.fmax(reach, _shifted(step, dr, dc, np.nan))
        labels = label_components(flat).grid
        faced = np.zeros(region.shape, dtype=bool)  # las celdas de berma junto a una cara (ni berma ni banda)
        for dr, dc in _NEIGHBOURS:
            faced |= flat & ~_shifted(flat | band, dr, dc, True)
        joint = contact & (closest <= reach + FLAT_TOL_M) & np.isin(labels, np.unique(labels[faced]))  # sin los huecos de la banda
        if not joint.any():
            continue
        with np.errstate(invalid="ignore", divide="ignore"):
            s_contact = total / count
        cells, widths = _berm_width(flat, labels, contact, joint, s_contact, dx, berm)
        worst = int(np.argmin(widths))
        if widths[worst] < berm - BERM_TOL_CELLS * dx - _TOL:
            row, col = (int(v) for v in cells[worst])
            found.append(NarrowBerm(int(bench), z, float(widths[worst]), _centre(grid, top + row, left + col)))
    return tuple(found)


# --- Todo ---------------------------------------------------------------------------------------------------------------------


def _decimal(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def check(band: GuideBand, cells: BandCells, inserted: Inserted, grid: Grid, *, start: np.ndarray, terrain: np.ndarray, tolerance_m: float,
          berm_m: float, berms: Sequence[tuple[int, float]] = (), cut_allowed: np.ndarray | None = None, untouchable: np.ndarray | None = None,
          noramp: np.ndarray | None = None) -> tuple[Finding, ...]:
    """**A9** (RF-032-16 a 18): las comprobaciones de la rampa ``band`` (sus celdas ``cells`` en ``grid``) insertada (``inserted``, en su
    modo) en la superficie de la corta sin rampa ``start``, con el terreno de partida ``terrain`` (m, de la forma de la rejilla): primero
    :func:`check_limits` con ``cut_allowed``, ``untouchable`` y ``noramp`` (el rechazo: nada se registra); después los hallazgos, en el
    orden de los tipos de la 018 y por banco: la berma estrecha (:func:`narrow_berms` con ``berms`` y la berma del perfil ``berm_m``) y el
    terraplén (:func:`fill_stretches` con ``tolerance_m``, :data:`FILL_TOLERANCE_M`; el apoyo, ``start`` en «ampliar» y ``terrain`` en
    «dentro»). Nada se corrige. ``ValueError`` si una forma no casa o un número no es válido (errores del programa)."""
    base_surface = _of_grid(start, grid, "la superficie de la corta sin rampa", np.float64)
    ground = _of_grid(terrain, grid, "el terreno de partida", np.float64)
    _of_grid(inserted.surface, grid, "la superficie con la rampa", np.float64)
    tolerance = _number(tolerance_m, "la tolerancia del terraplén", zero=True)
    berm = _number(berm_m, "la berma del perfil", zero=False)
    check_limits(band, cells, grid, terrain=ground, cut_allowed=cut_allowed, untouchable=untouchable, noramp=noramp)
    support = base_surface if inserted.mode == "widen" else ground
    stretches = fill_stretches(cells, grid, support, tolerance_m=tolerance, length_m=band.length_m)
    levels = np.where(np.asarray(cells.inside, dtype=bool), np.asarray(cells.level, dtype=np.float64), np.nan)
    narrow = narrow_berms(inserted.surface, grid, levels, cells.abscissa, rows=cells.rows, cols=cells.cols, berms=berms, berm_m=berm)
    out = [Finding(FindingKind.BERM_WIDTH, item.width_m, berm, item.place, item.bench, detail=band.name) for item in narrow]
    out += [Finding(FindingKind.RAMP_FILL, item.volume_m3, 0.0, item.place, None,
                    detail=f"{band.name}: {_decimal(item.length_m)} m, de {_decimal(item.start_m)} a {_decimal(item.end_m)} m del eje")
            for item in stretches]
    order = {kind: number for number, kind in enumerate(FindingKind)}
    return tuple(sorted(out, key=lambda item: (order[item.kind], -1 if item.bench is None else item.bench)))


# --- Las cifras (A10; T13) ------------------------------------------------------------------------------------------------------

FIGURE_KEYS: tuple[str, ...] = tuple(figure.key for figure in PIT_GUIDE_FIGURES)
"""Las claves de las cifras de una rampa por guía, en su orden (``provenance.PIT_GUIDE_FIGURES``)."""
_VOLUME_KINDS = ("cut", "left", "hump", "fill")


@dataclass(frozen=True, slots=True)
class BenchVolumes:
    """Los volúmenes de una rampa por guía en un banco (RF-032-20): la rodaja de ``foot_m`` a ``crest_m`` (``z₀ + k·h`` y la de encima, m) y, en
    ella, el desmonte de más (``cut_m3``), lo que se deja (``left_m3``), el caballón rebajado (``hump_m3``) y el terraplén (``fill_m3``), m³."""

    foot_m: float
    crest_m: float
    cut_m3: float
    left_m3: float
    hump_m3: float
    fill_m3: float


@dataclass(frozen=True, slots=True)
class RampVolumes:
    """Los volúmenes de una rampa por guía (RF-032-20): por banco (``benches``, :class:`BenchVolumes`, de abajo arriba, solo los que tienen
    alguno) y sus totales, la suma de sus bancos."""

    benches: tuple[BenchVolumes, ...]

    def _total(self, kind: str) -> float:
        return math.fsum(getattr(item, f"{kind}_m3") for item in self.benches)

    @property
    def cut_m3(self) -> float:
        """El desmonte de más (m³)."""
        return self._total("cut")

    @property
    def left_m3(self) -> float:
        """Lo que se deja (m³; «dentro»)."""
        return self._total("left")

    @property
    def hump_m3(self) -> float:
        """El caballón rebajado (m³)."""
        return self._total("hump")

    @property
    def fill_m3(self) -> float:
        """El terraplén (m³; todo, sin la tolerancia de D-8)."""
        return self._total("fill")


@dataclass(frozen=True, slots=True, eq=False)
class GuideFigures:
    """Las cifras de una rampa por guía (RF-032-19, 20): ``values`` (por la clave de :data:`FIGURE_KEYS`, en su orden; ``None``: no existe),
    ``benches`` (los volúmenes de cada banco, :class:`BenchVolumes`) y ``specs`` (las cifras CALCULADO con su unidad y su ámbito,
    ``provenance.pit_guide_figures``)."""

    values: Mapping[str, float | int | None]
    benches: tuple[BenchVolumes, ...]
    specs: tuple[FigureSpec, ...]


def axis_figures(axis: GuideAxis, band: GuideBand, *, deviation_m: float) -> dict[str, float | int | None]:
    """Las cifras del eje de una rampa por guía (RF-032-19; el método, en el módulo): las doce primeras de :data:`FIGURE_KEYS` (sin el
    retranqueo ni los volúmenes) del eje ``axis`` con su banda ``band`` (los apartaderos) y el desvío real del asiento ``deviation_m`` (m).
    ``ValueError`` si la banda no es la de esa rampa o el desvío no es un número finito no negativo."""
    if band.code != axis.code:
        raise ValueError(f"la banda de la rampa «{band.code}» no es la del eje de «{axis.code}»")
    deviation = _number(deviation_m, "el desvío real", zero=True)
    levels = axis.levels
    steps = np.diff(np.asarray(levels.breaks_s, dtype=np.float64))
    rises = np.diff(np.asarray(levels.breaks_z, dtype=np.float64))
    radii = [turn.radius_m for turn in axis.turns] + [turn.reverse_radius_m for turn in axis.turns if turn.bulb]
    if axis.curved.min_radius_m is not None:
        radii.append(axis.curved.min_radius_m)
    return {
        "des.pit_guide_axis_m": axis.length_m,
        "des.pit_guide_ramp_m": math.fsum(steps[np.abs(rises) > _TOL].tolist()),
        "des.pit_guide_landings_m": math.fsum(item.length_m for item in levels.landings),
        "des.pit_guide_z_start_m": float(axis.z[0]),
        "des.pit_guide_z_end_m": float(axis.z[-1]),
        "des.pit_guide_gradient_mean_pct": float(axis.mean_gradient_pct),
        "des.pit_guide_gradient_max_pct": float(axis.max_gradient_pct),
        "des.pit_guide_radius_min_m": min(radii, default=None),
        "des.pit_guide_switchbacks": len(axis.turns),
        "des.pit_guide_landings": len(levels.landings),
        "des.pit_guide_turnouts": len(band.turnouts),
        "des.pit_guide_deviation_m": deviation,
    }


def _window(array: object, grid: Grid, name: str, rows: slice, cols: slice) -> np.ndarray:
    return _of_grid(array, grid, name, np.float64)[rows, cols]


def ramp_volumes(inserted: Inserted, grid: Grid, *, start: np.ndarray, terrain: np.ndarray, anchor_m: float, height_m: float) -> RampVolumes:
    """Los volúmenes por banco de la rampa insertada ``inserted`` (RF-032-20; el método, en el módulo) en la corta sin rampa ``start`` con el
    terreno de partida ``terrain`` (m, de la forma de ``grid``; ``NaN`` sin dato: esa celda no cuenta) y las rodajas de la corta (``anchor_m``
    y ``height_m``). El terraplén es todo, sin tolerancia (la de D-8 es la del hallazgo, :func:`check`). ``ValueError`` si una forma no casa
    o un número no es válido (errores del programa)."""
    height = _number(height_m, "la altura de banco", zero=False)
    anchor = float(anchor_m)
    if not math.isfinite(anchor):
        raise ValueError(f"el ancla de las rodajas debe ser un número finito, no {anchor_m!r}")
    rows, cols = inserted.rows, inserted.cols
    before = _window(start, grid, "la corta sin rampa", rows, cols)
    ground = _window(terrain, grid, "el terreno de partida", rows, cols)
    after = _window(inserted.surface, grid, "la superficie con la rampa", rows, cols)
    hump = np.asarray(inserted.hump, dtype=bool)
    placed = np.where(hump, np.asarray(inserted.hump_top, dtype=np.float64), after)  # la superficie antes del caballón
    band = np.asarray(inserted.band, dtype=bool)
    support = before if inserted.mode == "widen" else ground
    with np.errstate(invalid="ignore"):
        valid = np.isfinite(before) & np.isfinite(placed)
        down = valid & (placed < before)
        up = valid & (placed > before) if inserted.mode == "inside" else np.zeros_like(valid)
        raised = np.fmin(placed, ground)  # lo que se deja no pasa del terreno (sin dato de terreno, no hay tope)
        flagged = band & np.isfinite(after) & np.isfinite(support) & (after > support)
        lowered = hump & np.isfinite(after)
    pieces = {"cut": (before[down], placed[down]), "left": (raised[up], before[up]), "hump": (placed[lowered], after[lowered]),
              "fill": (after[flagged], support[flagged])}
    area = grid.dx * grid.dy
    found: dict[int, dict[str, float]] = {}
    for kind, (upper, lower) in pieces.items():
        levels, volumes = bench_volumes(upper, lower, area, anchor, height)
        for level, volume in zip(levels[:-1].tolist(), volumes.tolist(), strict=True):
            if volume > 0.0:
                found.setdefault(int(round((level - anchor) / height)), dict.fromkeys(_VOLUME_KINDS, 0.0))[kind] += volume
    benches = tuple(BenchVolumes(anchor + k * height, anchor + (k + 1) * height, *(found[k][kind] for kind in _VOLUME_KINDS))
                    for k in sorted(found))
    return RampVolumes(benches)


def crown_setback_m(inserted: Inserted, grid: Grid, *, start: np.ndarray, terrain: np.ndarray) -> float | None:
    """El retranqueo máximo de la coronación por la rampa insertada ``inserted`` (RF-032-19; el método, en el módulo), con la corta sin rampa
    ``start`` y el terreno de partida ``terrain`` (m, de la forma de ``grid``): m, a ≤ una celda; 0 si la rampa no la retranquea; ``None`` si
    no hay corta en la ventana con la que medirlo. ``ValueError`` si una forma no casa. El de :func:`crown_setback_steps` de una vez."""
    return _drained(crown_setback_steps(inserted, grid, start=start, terrain=terrain, budget_s=math.inf))


def _drained[T](work: Generator[None, None, T]) -> T:
    while True:
        try:
            next(work)
        except StopIteration as done:
            return done.value


def crown_setback_steps(inserted: Inserted, grid: Grid, *, start: np.ndarray, terrain: np.ndarray, budget_s: float
                        ) -> Generator[None, None, float | None]:
    """:func:`crown_setback_m` **por pasos** (T34; RNF-032-04): cede el hilo (``yield``) cuando pasan ``budget_s`` segundos, entre bloques de las
    celdas retranqueadas (cada una se mide aparte y el máximo no depende del orden: el mismo valor, bit a bit)."""
    pad = int(math.ceil(float(inserted.reach_m) / grid.dx)) + 1
    r0, r1, _ = inserted.rows.indices(grid.nrows)
    c0, c1, _ = inserted.cols.indices(grid.ncols)
    rows = slice(max(r0 - pad, 0), min(r1 + pad, grid.nrows))
    cols = slice(max(c0 - pad, 0), min(c1 + pad, grid.ncols))
    before = _window(start, grid, "la corta sin rampa", rows, cols)
    ground = _window(terrain, grid, "el terreno de partida", rows, cols)
    after = _window(inserted.surface, grid, "la superficie con la rampa", rows, cols)
    with np.errstate(invalid="ignore"):
        old = np.isfinite(before) & np.isfinite(ground) & (ground - before > FLAT_TOL_M)
        fresh = np.isfinite(after) & np.isfinite(ground) & (ground - after > FLAT_TOL_M) & ~old
    if not fresh.any():
        return 0.0
    padded = np.pad(old, 1, constant_values=False)
    edge = old & ~(padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:])  # lo más próximo de fuera está en su borde
    if not edge.any():
        return None
    scale = np.array([grid.dy, grid.dx])
    points, others = np.argwhere(fresh) * scale, np.argwhere(edge) * scale
    block = max(1, _BLOCK_PAIRS // len(others))
    since = time.perf_counter()
    found = -math.inf
    for first in range(0, len(points), block):
        found = max(found, float(_nearest(points[first:first + block], others, math.inf).max()))
        if time.perf_counter() - since >= budget_s:
            yield
            since = time.perf_counter()
    return found


def figures(pit_code: str, axis: GuideAxis, band: GuideBand, inserted: Inserted, grid: Grid, *, deviation_m: float, start: np.ndarray,
            terrain: np.ndarray, anchor_m: float, height_m: float) -> GuideFigures:
    """Las cifras de :func:`figures_steps` de una vez (sin ceder el hilo)."""
    return _drained(figures_steps(pit_code, axis, band, inserted, grid, deviation_m=deviation_m, start=start, terrain=terrain, anchor_m=anchor_m,
                                  height_m=height_m, budget_s=math.inf))


def figures_steps(pit_code: str, axis: GuideAxis, band: GuideBand, inserted: Inserted, grid: Grid, *, deviation_m: float, start: np.ndarray,
                  terrain: np.ndarray, anchor_m: float, height_m: float, budget_s: float) -> Generator[None, None, GuideFigures]:
    """**A10** (RF-032-19, RF-032-20): las cifras de la rampa por guía del eje ``axis`` con su banda ``band``, insertada (``inserted``) en la
    corta ``pit_code`` (``PIT-001``) sin rampa ``start`` con el terreno de partida ``terrain`` en ``grid``: :func:`axis_figures` (con el
    desvío real del asiento ``deviation_m``), :func:`crown_setback_m` y los totales de :func:`ramp_volumes` (con las rodajas ``anchor_m`` y
    ``height_m`` de la corta; el terraplén, todo, sin tolerancia), con su ámbito ``{"pit": pit_code, "ramp": axis.code}``.
    ``ValueError`` si una forma no casa o un número no es válido (errores del programa). **Por pasos** (T34; RNF-032-04): el retranqueo
    (:func:`crown_setback_steps`) cede el hilo cuando pasan ``budget_s`` segundos."""
    values: dict[str, float | int | None] = axis_figures(axis, band, deviation_m=deviation_m)
    values["des.pit_guide_setback_m"] = yield from crown_setback_steps(inserted, grid, start=start, terrain=terrain, budget_s=budget_s)
    volumes = ramp_volumes(inserted, grid, start=start, terrain=terrain, anchor_m=anchor_m, height_m=height_m)
    values.update({f"des.pit_guide_{kind}_m3": getattr(volumes, f"{kind}_m3") for kind in _VOLUME_KINDS})
    ordered = {key: values[key] for key in FIGURE_KEYS}
    return GuideFigures(MappingProxyType(ordered), volumes.benches, pit_guide_figures(pit_code, axis.code, ordered))
