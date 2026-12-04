# SPDX-License-Identifier: GPL-3.0-or-later
"""La rampa por guía en el frente de un avance (spec 032, T20; HU-032-5; RF-032-22 con la DIFF-022j de la spec 022; plan 032 §5.1, S-5).

Es la pieza de ``design`` que ``reserves`` llama para el frente de un avance (S-5): como ``pit_guide_insert``, **solo habla de arrays, números
y de la definición de la rampa**; no sabe de planes, periodos ni frentes. El frente de un avance es **una superficie de la rejilla** (la
excavación del avance, ``design.advance_surface``: la escalera rígida de su perfil sobre la final), sin las polilíneas vectoriales de la 018:

1. **La guía** (``pit_guide.read_guide``) contra la huella de lo excavado en el dominio del frente (``domain`` y la superficie por debajo del
   terreno original ``ground``), su fondo (la menor cota excavada de esa huella) y su cresta más alta (la mayor cota del terreno en ella: donde la
   cara llega al terreno, como la polilínea de cresta de arriba de la corta; spec 032, T22). Como en la corta (H-1 de la 032), la
   guía, la cara y el asiento son los del frente **sin ninguna rampa por guía** (spec 032, T33: ni las de este avance ni las de los anteriores, cuyo desmonte
   sigue excavado y quebraría la cara donde se asienta; quien llama lo da en ``plain``); la inserción, en la superficie con las anteriores.
   **En «ampliar»** (spec 032, T37; DIFF-032f) la guía puede salir de lo excavado: se comprueba contra el **corte admitido del avance**, el
   dominio del frente dentro de la huella de la **corta final** de su fase (donde la final queda por debajo del terreno; :func:`_guide_cut`);
   el fondo y la cresta siguen siendo los de lo excavado.
2. **La cara general del frente** (:func:`front_face`; RF-032-04 con la DIFF-032c): en la rejilla, la **envolvente euclídea exacta** de la
   superficie con la pendiente general del perfil ``t = h/(h/tan α + B)`` —ascendente en «ampliar» (``mín_q [g(q) + t·|p − q|]``, la que pasa
   por los **pies**) y descendente en «dentro» (``máx_q [g(q) − t·|p − q|]``, por las **crestas**)—, con cada celda de la escalera (entre la
   final y el terreno) llevada antes a la cota que la cara general tiene **en ella**: en una cara de banco de cota ``S`` sobre la berma ``z_k``
   de debajo, ``g = z_k + (S − z_k)·t/tan α`` (en «dentro», con la de encima ``z_k+1``, ``g = z_k+1 − (z_k+1 − S)·t/tan α``); una berma, su
   cota; la final, tal cual; el terreno sin excavar **no cuenta**, en los dos modos: por las crestas, la cara general acaba en la más alta, como
   la de la corta, y no sube por las paredes del frente; por los pies, sigue por encima del terreno, como la de la corta por encima de su cresta,
   para que una rampa llegue a la coronación (con el terreno como semilla, la cara se quedaba en su cota y no tenía curva de nivel a ella;
   spec 032, T22). Así el pie (o la cresta) sale del valor de las celdas de la cara, no del centro de la última celda de
   berma, y la envolvente da la cara general entre centros de celda; :func:`~design.pit_guide_axis.grid_face` la interpola (bilineal, la
   regla de la 017). **El error frente a la cara vectorial** lo mide ``tests/unit/reserves/test_advance_guide.py`` y lo dice la ficha de
   ``des``. La envolvente se limita a la caja de la guía ampliada por lo que busca el asiento y por la subida de la rampa a la pendiente ``t``.
3. **El asiento (suavizado donde las curvas de Rmín no caben, DIFF-032d), las curvas, las revueltas, el eje, la banda y sus celdas**
   (``pit_guide_axis``), con las mismas reglas que en la corta.
4. **Las rampas que se tocan** (H-4 de la 032): las celdas de la banda, con sus ocho vecinas, que pisan las de una rampa anterior del mismo
   avance: rechazo ``des.pit_guide_ramps_cross``.
5. **La inserción** (``pit_guide_insert.insert_steps``) en la superficie con las rampas anteriores, con el perfil de banco del frente, el
   caballón y el lado del hueco; en «dentro», nada sube de la superficie de partida del avance (``before``). Como la excavación del frente
   (RF-022-11), la rampa **solo cambia su dominio**: fuera de él la superficie sale como entró (la cara de los bancos que retroceden se corta
   en su borde, como las paredes del arranque del frente). En «ampliar», **nada baja de la corta final** (DIFF-032f): la envolvente que bajaría
   de ella en su huella se queda en ella (:func:`_over_final`) y la banda que quedaría por debajo sale del corte admitido (abajo).
6. **Las comprobaciones** (``pit_guide_report.check``: la banda fuera del dominio del frente —o, en «ampliar», por debajo de la corta final en
   su huella— es el rechazo ``des.pit_guide_band_outside``; la
   berma estrecha y el terraplén, hallazgos con la tolerancia de D-8) y **las cifras** (las de ``pit_guide_report.figures``, por la clave
   de ``PIT_GUIDE_FIGURES``, y los volúmenes por banco), con la superficie de partida del avance como terreno: el retranqueo de coronación y lo
   que se deja se miden frente a lo excavado **en ese avance**.

Lo que da (:class:`GuidedFront`): la superficie con las rampas (la rejilla entera, nueva y de solo lectura) y cada rampa (:class:`FrontGuided`)
con su eje y su banda como ``RampPath``. **Nada se escribe** y ninguna entrada se modifica; cerrar el generador a mitad no deja nada. Python
puro (nivel 8), con numpy.

**Leer la rampa de un avance** (spec 032, T31; RF-032-02, 21 y 22): una rampa de un avance es **la misma definición** que la de una corta (la fila de
``des_pit_ramp`` y sus valores ``des.pitramp.{q}.*``, de tipo ``guide``); el plan de avances nombra por avance los códigos de las suyas
(``res.plan.{p}.ramps.{f}.{i}``, de ``reserves``). :func:`read_front_ramps` las lee como ``pit_store._ramps`` lee las de una corta —el tipo, la pendiente,
el perfil de pista y, de los suyos, los que tienen valor; ``pit_ramp_def.check_ramp`` con la pendiente máxima de su perfil— de una :class:`RampSource`:
:class:`ProjectRampSource` (lo vivo de una versión: lo que lee una operación que empezara ahora; la capa de la guía la lee quien llama, con sus
comprobaciones) o :class:`FrozenRampSource` (lo congelado de una operación: reproducir sin proyecto), y da las :class:`FrontRamp` con **las claves que
lee** (las de cada rampa y las de su perfil de pista, sin la clase normativa: los parámetros de la operación) y **las capas de sus guías** (sus
entradas). Así no sabe de planes, periodos ni frentes: quien llama dice el lugar (``place``) y el campo de los rechazos.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Any, Protocol

import numpy as np

from ..core.project.model import Progress
from ..gis.grid import Grid
from ..gis.masks.compile import STEP_BUDGET_S
from ..gis.messages import GisError
from ..gis.vector import FeatureLayer
from . import pipeline, road_profiles
from .envelopes import SlopeField, exact_steps
from .messages import DesignError
from .model import Direction
from .params import PITRAMP_GUIDE_ONLY, PitRampParam, RoadProfileParam, pitramp_key, road_profile_key
from .pit_guide import Guide, read_guide
from .pit_guide_axis import (
    REACH_EXTRA_M,
    BandCells,
    Face,
    GuideAxis,
    GuideBand,
    Seat,
    band_cells,
    band_of,
    behind_switchbacks,
    check_switchbacks,
    fit_curves,
    grid_face,
    guide_axis,
    level_line,
    seat,
    smooth,
    switchback_turns,
)
from .pit_guide_insert import Inserted, insert_steps
from .pit_guide_report import FIGURE_KEYS, FILL_TOLERANCE_M, BenchVolumes, FillStretch, axis_figures, check, crown_setback_m, fill_stretches, ramp_volumes
from .pit_guide_store import ramp_path
from .pit_model import Finding, RampPath
from .pit_ramp_def import PIT_RAMP_GUIDE, PitRampDef, check_ramp, guide_values
from .road_profiles import RoadProfile

__all__ = ["FACE_TOL_M", "PHASE", "READ_COMMON", "CarriedGuide", "FrontGuided", "FrontRamp", "FrozenRampSource", "GuidedFront", "ProjectRampSource", "RampLine", "RampSource",
           "RampsRead", "carried_guide_steps", "front_face", "front_steps", "ramp_lines", "read_front_ramps"]

PHASE = "pit_guide_front"
"""La fase de los pasos de las rampas por guía de un frente."""
FACE_TOL_M = 1e-6
"""Lo que tiene que separarse una celda de la final y del terreno para ser de la escalera del frente (m): la que no, va tal cual a la cara."""
_LEVEL_TOL = 1e-9
_TOUCH_CELLS = 1


@dataclass(frozen=True, slots=True, eq=False)
class FrontRamp:
    """Una rampa por guía del frente de un avance, ya leída: su definición (``ramp``, de tipo ``guide``; sus valores, con
    ``pit_ramp_def.guide_values``), la capa de líneas de su guía (``layer``, una **entrada**: no se modifica) con su nombre (``layer_name``) y su
    perfil de pista de la 017 (``road``, el de ``ramp.road_profile``). :class:`TypeError` o :class:`ValueError` si no es una rampa por guía o el
    perfil no es el suyo (errores del programa)."""

    ramp: PitRampDef
    layer: FeatureLayer
    layer_name: str
    road: RoadProfile

    def __post_init__(self) -> None:
        if not isinstance(self.ramp, PitRampDef):
            raise TypeError(f"la definición de una rampa por guía es PitRampDef, no {self.ramp!r}")
        if self.ramp.type != PIT_RAMP_GUIDE:
            raise ValueError(f"la rampa {self.ramp.code!r} es de tipo {self.ramp.type!r}, no una rampa por guía")
        if not isinstance(self.layer, FeatureLayer):
            raise TypeError(f"la guía de la rampa {self.ramp.code!r} es una capa de entidades, no {self.layer!r}")
        if not isinstance(self.road, RoadProfile) or self.road.code != self.ramp.road_profile:
            raise ValueError(f"el perfil de pista de la rampa {self.ramp.code!r} es «{self.ramp.road_profile}», no {self.road!r}")


@dataclass(frozen=True, slots=True, eq=False)
class FrontGuided:
    """Una rampa por guía insertada en el frente de un avance: su ``code`` y su ``name``, el modo, la guía leída, el asiento, el eje, la banda y
    sus celdas, la inserción, los hallazgos (``findings``, los de la 018), sus cifras (``values``, por la clave de
    ``pit_guide_report.FIGURE_KEYS``, en su orden; ``None``: no existe), sus volúmenes por banco (``benches``), su eje y su banda como fila de
    ``des_prl_`` (``path``) y (spec 032, T32) los tramos en terraplén de los hallazgos ``ramp_fill`` (``fills``: los de
    ``pit_guide_report.fill_stretches`` con el mismo apoyo y la misma tolerancia, en su orden, uno por hallazgo), con su longitud y su abscisa."""

    code: str
    name: str
    mode: str
    guide: Guide
    seat: Seat
    axis: GuideAxis
    band: GuideBand
    cells: BandCells
    inserted: Inserted
    findings: tuple[Finding, ...]
    values: Mapping[str, float | int | None]
    benches: tuple[BenchVolumes, ...]
    path: RampPath
    fills: tuple[FillStretch, ...] = ()


@dataclass(frozen=True, slots=True, eq=False)
class GuidedFront:
    """El frente de un avance con sus rampas por guía: la superficie con ellas (``surface``, la rejilla entera, de solo lectura; la de partida
    bit a bit sin rampas) y las rampas (``ramps``, en su orden)."""

    surface: np.ndarray
    ramps: tuple[FrontGuided, ...] = ()


# --- La cara general del frente --------------------------------------------------------------------------------------------


def _general_values(surface: np.ndarray, ground: np.ndarray, final: np.ndarray, *, mode: str, height_m: float, tan_face: float,
                    slope: float, anchor_m: float) -> np.ndarray:
    """Cada celda de la escalera (estrictamente entre la final y el terreno) llevada a la cota de la cara general en ella; la final, tal cual; las
    que no están excavadas, sin dato (no son semilla, en los dos modos: por las crestas, la cara no sube por el terreno de fuera; por los pies, sigue
    por encima de la coronación y tiene curva de nivel a la cota del terreno)."""
    values = np.array(surface, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        stair = np.isfinite(values) & ~(values <= final + FACE_TOL_M) & ~(values >= ground - FACE_TOL_M)
    s = values[stair]
    ratio = slope / tan_face
    if mode == "widen":
        berm = anchor_m + np.floor((s - anchor_m) / height_m + _LEVEL_TOL) * height_m
        values[stair] = berm + (s - berm) * ratio
    else:
        berm = anchor_m + np.ceil((s - anchor_m) / height_m - _LEVEL_TOL) * height_m
        values[stair] = berm - (berm - s) * ratio
    with np.errstate(invalid="ignore"):
        values[~(np.asarray(surface, dtype=np.float64) < ground - FACE_TOL_M)] = np.nan  # el terreno sin excavar no es semilla (en los dos modos)
    return values


def front_face(surface: np.ndarray, grid: Grid, *, ground: np.ndarray, final: np.ndarray, mode: str, height_m: float, face_deg: float,
               berm_m: float, anchor_m: float, rows: slice, cols: slice, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, Face]:
    """La **cara general** del frente de un avance (véase el módulo, 2) en la ventana ``rows`` × ``cols`` de ``grid``, por pasos: la superficie
    ``surface`` del frente (m, de la forma de ``grid``; ``NaN`` sin dato), el terreno original ``ground`` y la final ``final`` (las celdas que
    son una de las dos no son de la escalera; las del terreno sin excavar no son semilla), el modo (``widen``: por los pies; ``inside``: por las crestas) y el perfil de banco del frente.
    Devuelve la :data:`~design.pit_guide_axis.Face` (bilineal entre centros de celda; ``NaN`` fuera de la ventana). Nada se modifica."""
    if mode not in ("widen", "inside"):
        raise ValueError(f"el modo de la cara general es «widen» o «inside», no {mode!r}")
    tan_face = math.tan(math.radians(float(face_deg)))
    slope = float(height_m) / (float(height_m) / tan_face + float(berm_m))
    window = (rows, cols)
    values = _general_values(np.asarray(surface, dtype=np.float64)[window], np.asarray(ground, dtype=np.float64)[window],
                             np.asarray(final, dtype=np.float64)[window], mode=mode, height_m=float(height_m), tan_face=tan_face,
                             slope=slope, anchor_m=float(anchor_m))
    sub = Grid(grid.west + cols.start * grid.dx, grid.north - rows.start * grid.dy, grid.dx, grid.dy,
               cols.stop - cols.start, rows.stop - rows.start)
    direction = Direction.UP if mode == "widen" else Direction.DOWN
    envelope = yield from pipeline.forward(exact_steps(values, sub, SlopeField(slope), direction, name="la cara general del frente",
                                                       budget_s=budget_s))
    found = np.full(grid.shape, np.nan)
    placed = np.asarray(envelope.grid, dtype=np.float64)  # type: ignore[attr-defined]
    found[window] = np.where(np.isfinite(placed), placed, np.nan)
    return grid_face(found, grid)


# --- Las rampas de un frente -----------------------------------------------------------------------------------------------


def _touching(mask: np.ndarray) -> np.ndarray:
    padded = np.pad(mask, _TOUCH_CELLS, constant_values=False)
    rows, cols = mask.shape
    out = np.zeros_like(mask)
    for dr in range(2 * _TOUCH_CELLS + 1):
        for dc in range(2 * _TOUCH_CELLS + 1):
            out |= padded[dr:dr + rows, dc:dc + cols]
    return out


def _cross(code: str, name: str, mask: np.ndarray, owners: np.ndarray, names: Sequence[str], grid: Grid) -> None:
    hit = _touching(mask) & (owners > 0)
    if not hit.any():
        return
    row, col = (int(value) for value in np.argwhere(hit)[0])
    x, y = grid.west + (col + 0.5) * grid.dx, grid.north - (row + 0.5) * grid.dy
    raise DesignError("des.pit_guide_ramps_cross", obj=f"Rampa «{name}»", field=pitramp_key(code, PitRampParam.GUIDE), value=name, profile=name,
                      other=names[int(owners[row, col]) - 1], x=round(x, 2), y=round(y, 2))


def _limit(allowed: np.ndarray, grid: Grid) -> Callable[[np.ndarray], np.ndarray]:
    def inside(points: np.ndarray) -> np.ndarray:
        p = np.asarray(points, dtype=np.float64)
        col = np.floor((p[..., 0] - grid.west) / grid.dx)
        row = np.floor((grid.north - p[..., 1]) / grid.dy)
        good = np.isfinite(col) & np.isfinite(row) & (col >= 0) & (row >= 0) & (col < grid.ncols) & (row < grid.nrows)
        out = np.zeros(p.shape[:-1], dtype=bool)
        out[good] = allowed[row[good].astype(np.int64), col[good].astype(np.int64)]
        return out

    return inside


def _footprint(plain: np.ndarray, ground: np.ndarray, domain: np.ndarray, anchor_m: float) -> tuple[np.ndarray, float, float]:
    """La huella de lo excavado del frente sin rampas por guía ``plain`` en su dominio (las celdas por debajo del terreno original ``ground``), su
    **fondo** (la menor cota excavada) y su **cresta más alta**: la mayor cota del **terreno original** en esa huella, la de donde la cara del
    frente llega al terreno (como la cresta más alta de la corta, la de su polilínea de cresta de arriba). No la mayor cota **excavada**: en la
    rejilla, la celda excavada más alta queda por debajo del borde de la cara hasta una celda por ``tan α`` (con celdas de 2 m y caras de 75°,
    hasta 7,5 m), y una rampa no podría llegar por ella a la coronación (spec 032, T22; CE-032-07). Sin huella, los dos son el ancla."""
    with np.errstate(invalid="ignore"):
        footprint = domain & np.isfinite(plain) & (plain < ground - FACE_TOL_M)
    excavated = plain[footprint]
    if not excavated.size:
        return footprint, float(anchor_m), float(anchor_m)
    return footprint, float(excavated.min()), float(ground[footprint].max())


def _final_footprint(final: np.ndarray, ground: np.ndarray, domain: np.ndarray) -> np.ndarray:
    """La huella de la corta final de la fase en el dominio del frente: donde la final ``final`` queda por debajo del terreno original ``ground``."""
    with np.errstate(invalid="ignore"):
        return domain & np.isfinite(final) & (final < ground - FACE_TOL_M)


def _guide_cut(plain: np.ndarray, ground: np.ndarray, domain: np.ndarray, final: np.ndarray, anchor_m: float, mode: str
               ) -> tuple[np.ndarray, float, float, str]:
    """Contra qué se comprueba la guía (RF-032-03; spec 032, T37, DIFF-032f), el fondo y la cresta (los de lo excavado, :func:`_footprint`) y de
    qué sale (``pit_guide.REGIONS``): en «dentro», la huella de lo excavado; en «ampliar», el corte admitido del avance (el dominio del frente
    dentro de la huella de la corta final)."""
    footprint, floor_m, crest_m = _footprint(plain, ground, domain, anchor_m)
    if mode != "widen":
        return footprint, floor_m, crest_m, "pit"
    return _final_footprint(final, ground, domain), floor_m, crest_m, "front"


def _below_final(cells: BandCells, final: np.ndarray, footprint: np.ndarray) -> np.ndarray:
    """Las celdas de la banda ``cells`` (máscara de la rejilla entera) cuya rasante queda por debajo de la corta final ``final`` en su huella
    ``footprint``: fuera del corte admitido del avance (DIFF-032f)."""
    found = np.zeros(final.shape, dtype=bool)
    level = np.asarray(cells.level, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        found[cells.rows, cells.cols] = (np.asarray(cells.inside, dtype=bool) & footprint[cells.rows, cells.cols]
                                         & (level < final[cells.rows, cells.cols] - FACE_TOL_M))
    return found


def _over_final(inserted: Inserted, final: np.ndarray, footprint: np.ndarray, surface: np.ndarray, grid: Grid) -> Inserted:
    """La inserción en «ampliar» **sin bajar de la corta final** (DIFF-032f): fuera de la banda, lo que la envolvente deja por debajo de la final
    ``final`` en su huella ``footprint`` se queda en ella (el desmonte de más y el caballón, de nuevo). Sin nada por debajo, la misma inserción."""
    rows, cols = inserted.rows, inserted.cols
    if rows.stop - rows.start <= 0 or cols.stop - cols.start <= 0:
        return inserted
    found = np.array(inserted.surface, dtype=np.float64)
    part = found[rows, cols]
    floor = final[rows, cols]
    with np.errstate(invalid="ignore"):
        low = footprint[rows, cols] & ~np.asarray(inserted.band, dtype=bool) & np.isfinite(part) & (part < floor)
    if not low.any():
        return inserted
    part[low] = floor[low]
    with np.errstate(invalid="ignore"):
        cut = inserted.cut & (part < surface[rows, cols])
    if not (low & inserted.hump).any():
        return replace(inserted, surface=found, cut=cut)
    with np.errstate(invalid="ignore"):
        hump = inserted.hump & (part < inserted.hump_top)
    hump_top = np.where(hump, inserted.hump_top, np.nan)
    hump_m3 = float(np.sum(hump_top[hump] - part[hump])) * grid.dx * grid.dy
    return replace(inserted, surface=found, cut=cut, hump=hump, hump_top=hump_top, hump_m3=hump_m3)


def _face_window(points: np.ndarray, grid: Grid, reach_m: float) -> tuple[slice, slice]:
    lo = points.min(axis=0) - reach_m
    hi = points.max(axis=0) + reach_m
    rows = slice(max(int(math.floor((grid.north - hi[1]) / grid.dy)) - 1, 0), min(int(math.ceil((grid.north - lo[1]) / grid.dy)) + 1, grid.nrows))
    cols = slice(max(int(math.floor((lo[0] - grid.west) / grid.dx)) - 1, 0), min(int(math.ceil((hi[0] - grid.west) / grid.dx)) + 1, grid.ncols))
    return rows, cols


def _one(surface: np.ndarray, grid: Grid, item: FrontRamp, *, plain: np.ndarray, ground: np.ndarray, before: np.ndarray, final: np.ndarray, domain: np.ndarray,
         height_m: float, face_deg: float, berm_m: float, anchor_m: float, owners: np.ndarray, names: Sequence[str], budget_s: float
         ) -> Generator[Progress, None, FrontGuided]:
    ramp = item.ramp
    values = guide_values(ramp)
    road = item.road
    half = road_profiles.derived(road).half_width_m
    admitted, floor_m, crest_m, region = _guide_cut(plain, ground, domain, final, anchor_m, values.mode)  # DIFF-032f: en «ampliar», el corte admitido
    guide = read_guide(item.layer, values.guide.feature, grid, admitted, ramp=ramp.name, code=ramp.code, layer_name=item.layer_name,
                       levels=values.levels, floor_m=floor_m, crest_m=crest_m, region=region)
    tan_face = math.tan(math.radians(face_deg))
    slope = height_m / (height_m / tan_face + berm_m)
    reach = values.deviation_m + values.margin_m + 2.0 * half + REACH_EXTRA_M + (guide.top_m - floor_m + height_m) / slope
    rows, cols = _face_window(np.asarray(guide.points, dtype=np.float64), grid, reach)
    face = yield from front_face(plain, grid, ground=ground, final=final, mode=values.mode, height_m=height_m, face_deg=face_deg,
                                 berm_m=berm_m, anchor_m=anchor_m, rows=rows, cols=cols, budget_s=budget_s)
    vertices = () if values.switchbacks is None else values.switchbacks.vertices
    provisional = None
    if values.landings:
        start = (float(guide.points[0][0]), float(guide.points[0][1]))
        line = level_line(guide.start_m, guide.top_m, ramp.gradient_pct, landings=values.landings, ramp=ramp.name, code=ramp.code, place=lambda s: start)
        provisional = lambda s: line.at(s, curves=False)  # noqa: E731 - la rasante provisional del asiento, con sus rellanos
    seated = seat(guide, face, gradient_pct=ramp.gradient_pct, deviation_m=values.deviation_m, margin_m=values.margin_m, half_width_m=half,
                  mode=values.mode, station_m=road.station_step_m, levels=provisional, switchbacks=vertices)
    seated = smooth(guide, seated, road, gradient_pct=ramp.gradient_pct, deviation_m=values.deviation_m, margin_m=values.margin_m,
                    levels=provisional, switchbacks=vertices)  # DIFF-032d (T35): donde las curvas de Rmín no caben
    yield Progress(PHASE, 0, 1, f"Asentada la rampa por guía «{ramp.name}»")
    curved = fit_curves(guide, seated, road, margin_m=values.margin_m, layer=item.layer_name, switchbacks=vertices)
    turns = () if values.switchbacks is None else switchback_turns(guide, curved, road, values.switchbacks, half_width_m=half)
    axis = guide_axis(guide, curved, road, gradient_pct=ramp.gradient_pct, landings=values.landings, final_landing=values.final_landing,
                      kv_m=values.kv_m, turns=turns)
    lowest = math.floor((floor_m - anchor_m) / height_m - _LEVEL_TOL)
    highest = math.ceil((crest_m - anchor_m) / height_m + _LEVEL_TOL)
    levels = tuple(anchor_m + k * height_m for k in range(lowest, highest + 1))
    if turns:
        check_switchbacks(axis, grid_face(surface, grid), berm_levels_m=levels, tolerance_m=grid.dx / 2.0, limit=_limit(domain, grid),
                          behind=behind_switchbacks(guide, seated, vertices))  # DIFF-032e: la isla de una revuelta detrás de la cara, en la roca
    band = band_of(axis, half_width_m=half, rocks=seated.rocks, turnouts=values.turnouts, final_landing=values.final_landing)
    cells = band_cells(band, grid)
    mask = np.zeros(grid.shape, dtype=bool)
    mask[cells.rows, cells.cols] = np.asarray(cells.inside, dtype=bool)
    _cross(ramp.code, ramp.name, mask, owners, names, grid)
    yield Progress(PHASE, 0, 1, f"Eje y banda de la rampa por guía «{ramp.name}»")
    inserted: Inserted = yield from pipeline.forward(insert_steps(
        surface, grid, cells.level, rows=cells.rows, cols=cells.cols, mode=values.mode, height_m=height_m, tan_face=tan_face, berm_m=berm_m,
        anchor_m=anchor_m, rings=cells.rings, terrain=before, hollow=cells.hollow, hump_m=values.hump_m, name=ramp.name, budget_s=budget_s))
    inserted = _within(inserted, domain, surface, before, grid)
    allowed = domain
    if values.mode == "widen":  # DIFF-032f: nada baja de la corta final; la banda que bajaría, fuera del corte admitido
        below = _final_footprint(final, ground, domain)
        inserted = _over_final(inserted, final, below, surface, grid)
        allowed = domain & ~_below_final(cells, final, below)
    berms = tuple((int(round((level - anchor_m) / height_m)), level) for level in levels if floor_m + _LEVEL_TOL < level <= crest_m + _LEVEL_TOL)
    found = check(band, cells, inserted, grid, start=surface, terrain=before, tolerance_m=FILL_TOLERANCE_M, berm_m=berm_m, berms=berms,
                  cut_allowed=allowed)
    fills = fill_stretches(cells, grid, surface if inserted.mode == "widen" else before, tolerance_m=FILL_TOLERANCE_M, length_m=band.length_m)
    figures: dict[str, float | int | None] = axis_figures(axis, band, deviation_m=seated.deviation_m)
    figures["des.pit_guide_setback_m"] = crown_setback_m(inserted, grid, start=surface, terrain=before)
    volumes = ramp_volumes(inserted, grid, start=surface, terrain=before, anchor_m=anchor_m, height_m=height_m)
    figures.update({f"des.pit_guide_{kind}_m3": getattr(volumes, f"{kind}_m3") for kind in ("cut", "left", "hump", "fill")})
    owners[mask & (owners == 0)] = len(names) + 1
    return FrontGuided(ramp.code, ramp.name, values.mode, guide, seated, axis, band, cells, inserted, found,
                       MappingProxyType({key: figures[key] for key in FIGURE_KEYS}), volumes.benches,
                       ramp_path(band, anchor_m=anchor_m, height_m=height_m, turns=axis.turns), fills)


@dataclass(frozen=True, slots=True, eq=False)
class RampLine:
    """Una línea de una rampa por guía de un avance para su capa (spec 032, T32; RF-032-23): su ``kind`` (``ramp``, el eje; ``band``, el anillo de la banda; ``switchback`` o
    ``landing``, el trozo de eje de una revuelta o de un rellano: los tipos de ``design.pit_layer.KINDS``), sus vértices ``points`` ``(n, 3)`` (absolutos, con la cota de la
    rasante en la Z; de solo lectura), su cota (``z_m``: la de una línea llana; ``None`` si sube) y si es un anillo (``closed``: sin repetir el primer vértice)."""

    kind: str
    points: np.ndarray
    z_m: float | None
    closed: bool

    @property
    def length_m(self) -> float:
        """Su longitud en planta (m; la de un anillo, cerrado)."""
        points = np.vstack([self.points, self.points[:1]]) if self.closed else self.points
        return float(np.hypot(*np.diff(points[:, :2], axis=0).T).sum())


def ramp_lines(ramp: FrontGuided) -> tuple[RampLine, ...]:
    """Las líneas de la rampa por guía ``ramp`` de un avance, en el orden de las capas de cortas (spec 032, T18 y T32; RF-032-23): su eje (``ramp``, por estaciones) y, tras él,
    el anillo de su banda y sus revueltas y sus rellanos en el orden del eje (``design.pit_layer.guide_lines``, la misma regla que ``des_pit_<vNN>``). Solo lee."""
    from .pit_layer import RampBand, guide_lines  # al usarlo: las capas de cortas no se cargan con el plan

    path = ramp.path
    axis = np.array(path.axis, dtype=np.float64)
    axis.flags.writeable = False
    found = [RampLine("ramp", axis, None, False)]
    band = RampBand(path.code, path.bench, path.axis, path.left_m, path.right_m, tuple(path.stretches or (None,) * len(path.axis)))
    for kind, points, level, closed in guide_lines(band):
        line = np.array(points, dtype=np.float64)
        line.flags.writeable = False
        found.append(RampLine(kind, line, level, closed))
    return tuple(found)


def _within(inserted: Inserted, domain: np.ndarray, surface: np.ndarray, before: np.ndarray, grid: Grid) -> Inserted:
    """La inserción **solo en el dominio del frente** (como su excavación, RF-022-11: cada frente actúa en su dominio): fuera de él, la superficie
    sale como entró, y las celdas y los volúmenes (lo que se deja, el caballón) son los de dentro."""
    rows, cols = inserted.rows, inserted.cols
    if rows.stop - rows.start <= 0 or cols.stop - cols.start <= 0 or bool(np.all(domain[rows, cols])):
        return inserted
    mine = domain[rows, cols]
    found = np.array(inserted.surface, dtype=np.float64)
    part = found[rows, cols]
    part[~mine] = surface[rows, cols][~mine]
    left = inserted.left & mine
    hump = inserted.hump & mine
    hump_top = np.where(hump, inserted.hump_top, np.nan)
    placed = np.where(hump, hump_top, part)  # lo que se deja se mide antes del caballón, como en la inserción
    with np.errstate(invalid="ignore"):
        left_m3 = float(np.sum(np.maximum(np.fmin(placed, before[rows, cols])[left] - surface[rows, cols][left], 0.0)))
        hump_m3 = float(np.sum(hump_top[hump] - part[hump]))
    area = grid.dx * grid.dy
    return replace(inserted, surface=found, cut=inserted.cut & mine, fill=inserted.fill & mine, left=left, left_m3=left_m3 * area,
                   hump=hump, hump_top=hump_top, hump_m3=hump_m3 * area)


def _grid_array(array: np.ndarray, grid: Grid, what: str, dtype: type) -> np.ndarray:
    found = np.asarray(array, dtype=dtype)
    if found.shape != grid.shape:
        raise ValueError(f"{what} es de la forma de la rejilla {grid.shape}, no {found.shape}")
    return found


def front_steps(surface: np.ndarray, grid: Grid, ramps: Sequence[FrontRamp], *, ground: np.ndarray, before: np.ndarray, final: np.ndarray,
                domain: np.ndarray, height_m: float, face_deg: float, berm_m: float, anchor_m: float, plain: np.ndarray | None = None,
                budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, GuidedFront]:
    """Las rampas por guía ``ramps`` (en su orden, H-4) en la superficie ``surface`` del frente de un avance (m, de la forma de ``grid``: su
    excavación), por pasos (el método, en el módulo): ``ground`` es el terreno original (la huella de lo excavado), ``before`` la superficie de
    partida del avance (lo excavado hasta el avance anterior: el tope de «dentro» y el terreno de las cifras), ``final`` la superficie final de
    su fase, ``domain`` (máscara booleana de la rejilla) el dominio del frente y ``height_m``, ``face_deg``, ``berm_m`` y ``anchor_m`` su perfil
    de banco. ``plain`` (spec 032, T33; de la forma de ``grid``; por defecto, ``surface``) es el frente **sin ninguna rampa por guía** (ni las de este avance ni las
    de los anteriores, que ``surface`` ya lleva porque lo excavado sigue excavado): de él salen la huella de la guía, su fondo y su cresta, la cara general y el asiento;
    la inserción, en ``surface`` con las anteriores. Devuelve el :class:`GuidedFront`; sin rampas, la misma superficie. Los rechazos (``DesignError``) salen al avanzar, con la rampa,
    el campo y el lugar; ``ValueError`` si una forma no casa (errores del programa)."""
    base = _grid_array(surface, grid, "la superficie del frente", np.float64)
    if not ramps:
        return GuidedFront(base, ())
    earth = _grid_array(ground, grid, "el terreno original", np.float64)
    start = _grid_array(before, grid, "la superficie de partida del avance", np.float64)
    bottom = _grid_array(final, grid, "la superficie final", np.float64)
    mine = _grid_array(domain, grid, "el dominio del frente", np.bool_)
    bare = base if plain is None else _grid_array(plain, grid, "el frente sin rampas por guía", np.float64)
    current = base
    owners = np.zeros(grid.shape, dtype=np.int64)
    done: list[FrontGuided] = []
    count = len(ramps)
    for index, item in enumerate(ramps):
        if not isinstance(item, FrontRamp):
            raise TypeError(f"una rampa del frente es una FrontRamp, no {item!r}")
        yield Progress(PHASE, index, count, f"Insertando la rampa por guía «{item.ramp.name}»…")
        guided = yield from _one(current, grid, item, plain=bare, ground=earth, before=start, final=bottom, domain=mine, height_m=float(height_m),
                                 face_deg=float(face_deg), berm_m=float(berm_m), anchor_m=float(anchor_m), owners=owners,
                                 names=[ramp.name for ramp in done], budget_s=budget_s)
        done.append(guided)
        current = np.asarray(guided.inserted.surface, dtype=np.float64)
    yield Progress(PHASE, count, count, "Rampas por guía del frente insertadas")
    result = np.array(current, dtype=np.float64)
    result.flags.writeable = False
    return GuidedFront(result, tuple(done))


# --- La guía traída al avance siguiente (spec 032, T33) ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class CarriedGuide:
    """La guía de una rampa traída al avance siguiente (:func:`carried_guide_steps`): sus vértices (``points``, ``(k, 2)`` absolutos, los mismos y en
    el mismo orden que la línea dada), lo que se movió cada uno hacia la roca por su normal (``shifts``, m; 0 si no se movió) y cuáles se midieron
    (``measured``: los demás toman el de sus vecinos medidos, por la abscisa). ``moved`` dice si se movió (alguno medido)."""

    points: np.ndarray
    shifts: np.ndarray
    measured: np.ndarray

    @property
    def moved(self) -> bool:
        """Si la guía se movió: algún vértice tiene las dos caras a la cota de su rasante."""
        return bool(np.any(self.measured))

    @classmethod
    def kept(cls, line: np.ndarray) -> CarriedGuide:
        """La guía tal como está (sin superficie del avance siguiente o sin caras a la cota de la rampa)."""
        points = np.array(np.asarray(line, dtype=np.float64).reshape(-1, 2), dtype=np.float64)
        return cls(points, np.zeros(len(points)), np.zeros(len(points), dtype=bool))


def _vertex_normals(points: np.ndarray) -> np.ndarray:
    """La normal unitaria de cada vértice (la izquierda de la tangente: la bisectriz de sus dos tramos; en los extremos y donde los dos tramos se
    vuelven atrás, la del tramo de llegada). Los vértices repetidos toman la de su vecino distinto."""
    count = len(points)
    tangents = np.zeros((count, 2))
    for index in range(count):
        back = next((points[index] - points[j] for j in range(index - 1, -1, -1) if np.hypot(*(points[index] - points[j])) > _LEVEL_TOL), None)
        ahead = next((points[j] - points[index] for j in range(index + 1, count) if np.hypot(*(points[j] - points[index])) > _LEVEL_TOL), None)
        parts = [item / np.hypot(*item) for item in (back, ahead) if item is not None]
        tangent = parts[0] + parts[1] if len(parts) == 2 else (parts[0] if parts else np.array([1.0, 0.0]))
        if np.hypot(*tangent) < 1e-6:  # se vuelve atrás: la del tramo de llegada
            tangent = parts[0]
        tangents[index] = tangent / np.hypot(*tangent)
    return np.column_stack((-tangents[:, 1], tangents[:, 0]))


def _crossings(values: np.ndarray, ts: np.ndarray) -> np.ndarray:
    """Las abscisas ``t`` (interpoladas) donde ``values`` (de ``ts``) cambia de signo o es 0, entre muestras con dato."""
    good = np.isfinite(values[:-1]) & np.isfinite(values[1:])
    a, b = values[:-1], values[1:]
    with np.errstate(invalid="ignore"):
        change = good & (((a <= 0.0) & (b > 0.0)) | ((a >= 0.0) & (b < 0.0)))
    index = np.flatnonzero(change)
    if not index.size:
        return np.empty(0)
    fa, fb = a[index], b[index]
    return ts[index] + (ts[index + 1] - ts[index]) * fa / (fa - fb)


def carried_guide_steps(item: FrontRamp, line: np.ndarray, grid: Grid, *, source: np.ndarray, target: np.ndarray, ground: np.ndarray, final: np.ndarray,
                        domain: np.ndarray, height_m: float, face_deg: float, berm_m: float, anchor_m: float, span_m: float,
                        budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, CarriedGuide]:
    """**La guía de la rampa ``item`` llevada al avance siguiente** (spec 032, T33; RF-032-04 y 22), por pasos: cada vértice de ``line`` (la línea de su
    guía con sus vértices tal como están, absolutos) se mueve **por su normal hacia la roca** la distancia horizontal entre la **cara general** del frente
    en el avance de origen (``source``: su excavación sin rampas por guía) y la del siguiente (``target``), **a la cota de la rasante** en ese vértice
    (``z₀ + g·s`` por la abscisa de la guía, con sus rellanos, hasta la tope). ``ground``, ``final``, ``domain`` y el perfil, los del frente (los de
    :func:`front_steps`); ``span_m``, lo que puede estar la cara siguiente más allá de la de origen (m: dónde se busca). La roca es el lado de la normal
    hacia el que sube la cara de origen. Un vértice sin las dos caras a su cota toma lo que se mueven sus vecinos medidos (por la abscisa); sin
    ninguno, la guía queda como está (:meth:`CarriedGuide.kept`). Los rechazos de la guía (``des.pit_guide_*``) salen como en el cálculo. Nada se
    modifica."""
    raw = np.array(np.asarray(line, dtype=np.float64).reshape(-1, 2), dtype=np.float64)
    ramp = item.ramp
    values = guide_values(ramp)
    half = road_profiles.derived(item.road).half_width_m
    plain = _grid_array(source, grid, "el frente de origen", np.float64)
    after = _grid_array(target, grid, "el frente siguiente", np.float64)
    earth = _grid_array(ground, grid, "el terreno original", np.float64)
    bottom = _grid_array(final, grid, "la superficie final", np.float64)
    mine = _grid_array(domain, grid, "el dominio del frente", np.bool_)
    admitted, floor_m, crest_m, region = _guide_cut(plain, earth, mine, bottom, anchor_m, values.mode)
    guide = read_guide(item.layer, values.guide.feature, grid, admitted, ramp=ramp.name, code=ramp.code, layer_name=item.layer_name,
                       levels=values.levels, floor_m=floor_m, crest_m=crest_m, region=region)
    tan_face = math.tan(math.radians(float(face_deg)))
    slope = float(height_m) / (float(height_m) / tan_face + float(berm_m))
    reach = values.deviation_m + values.margin_m + 2.0 * half + REACH_EXTRA_M + (guide.top_m - floor_m + float(height_m)) / slope + max(float(span_m), 0.0)
    rows, cols = _face_window(raw, grid, reach)
    faces = []
    for surface in (plain, after):
        faces.append((yield from front_face(surface, grid, ground=earth, final=bottom, mode=values.mode, height_m=height_m, face_deg=face_deg,
                                            berm_m=berm_m, anchor_m=anchor_m, rows=rows, cols=cols, budget_s=budget_s)))
    before_face, after_face = faces
    stations = np.concatenate(([0.0], np.cumsum(np.hypot(*np.diff(raw, axis=0).T))))
    gradient = ramp.gradient_pct / 100.0
    if values.landings:
        start = (float(raw[0][0]), float(raw[0][1]))
        level = level_line(guide.start_m, guide.top_m, ramp.gradient_pct, landings=values.landings, ramp=ramp.name, code=ramp.code, place=lambda s: start)
        heights = np.array([level.at(float(s), curves=False) for s in stations])
    elif guide.top_m >= guide.start_m:
        heights = np.minimum(guide.start_m + gradient * stations, guide.top_m)
    else:
        heights = np.maximum(guide.start_m - gradient * stations, guide.top_m)
    normals = _vertex_normals(raw)
    step = min(grid.dx, grid.dy) / 4.0
    ts = np.arange(-reach, reach + step / 2.0, step)
    probe = 2.0 * max(grid.dx, grid.dy)
    shifts = np.zeros(len(raw))
    measured = np.zeros(len(raw), dtype=bool)
    for index, (point, normal, z) in enumerate(zip(raw, normals, heights, strict=True)):
        ahead, behind = (float(before_face(point + sign * probe * normal)) for sign in (1.0, -1.0))
        if not (math.isfinite(ahead) and math.isfinite(behind)) or ahead == behind:
            continue
        toward = normal if ahead > behind else -normal  # la roca: hacia donde sube la cara de origen
        ray = point + ts[:, None] * toward
        here = _crossings(before_face(ray) - z, ts)
        if not here.size:
            continue
        t0 = float(here[np.argmin(np.abs(here))])
        there = _crossings(after_face(ray) - z, ts)
        there = there[there >= t0 - step]
        if not there.size:
            continue
        shifts[index] = float(there.min()) - t0
        normals[index] = toward
        measured[index] = True
    yield Progress(PHASE, 1, 1, f"Guía de la rampa por guía «{ramp.name}» llevada al avance siguiente")
    if not measured.any():
        return CarriedGuide.kept(raw)
    for index in np.flatnonzero(~measured):  # sin las dos caras a su cota: lo de sus vecinos medidos, con su lado de la roca
        shifts[index] = float(np.interp(stations[index], stations[measured], shifts[measured]))
        nearest = np.flatnonzero(measured)[np.argmin(np.abs(stations[measured] - stations[index]))]
        if float(np.dot(normals[index], normals[nearest])) < 0.0:
            normals[index] = -normals[index]
    points = raw + shifts[:, None] * normals
    points.flags.writeable = False
    return CarriedGuide(points, shifts, measured)


# --- Leer la rampa de un avance (spec 032, T31) -----------------------------------------------------------------------------


READ_COMMON: tuple[PitRampParam, ...] = (PitRampParam.TYPE, PitRampParam.GRADIENT, PitRampParam.ROAD_PROFILE)
"""Los valores de la 018 que lee también una rampa por guía (como ``pit_store._GUIDE_COMMON``): el tipo, la pendiente y el perfil de pista."""
_ROAD_READ: tuple[RoadProfileParam, ...] = tuple(item for item in RoadProfileParam if item is not RoadProfileParam.CLASS)
"""Los valores del perfil de pista que son parámetros de la operación: los 14 menos su clase normativa (como ``provenance.pit_params``)."""


class RampSource(Protocol):
    """De dónde se lee una rampa de un avance: los nombres de las definiciones de rampa (código → nombre), los valores resueltos de unas claves (``None``: sin valor),
    el perfil de pista de un código (``None`` si no existe), los nombres de los perfiles de pista (código → nombre) y la capa de entidades de una guía por su nombre (``ValueError`` o ``GisError`` si no lo es)."""

    def ramp_names(self) -> Mapping[str, str]: ...

    def values(self, keys: Sequence[str]) -> Mapping[str, Any]: ...

    def road_profile(self, code: str) -> RoadProfile | None: ...

    def road_names(self) -> Mapping[str, str]: ...

    def guide_layer(self, name: str) -> FeatureLayer: ...


@dataclass(frozen=True, slots=True, eq=False)
class RampsRead:
    """Las rampas de un avance leídas (:func:`read_front_ramps`): las :class:`FrontRamp` en su orden, las claves de los parámetros que se leyeron (``keys``, sin repetir) y los
    nombres de las capas de sus guías (``layers``, sin repetir: entradas de la operación)."""

    ramps: tuple[FrontRamp, ...] = ()
    keys: tuple[str, ...] = ()
    layers: tuple[str, ...] = ()


def read_front_ramps(codes: Sequence[str], source: RampSource, *, place: str, field: str) -> RampsRead:
    """Las rampas por guía de códigos ``codes`` (en su orden, sin repetir) de ``source`` (véase el módulo). Los rechazos (``DesignError``), con el lugar ``place`` (el avance,
    para una persona) y el campo ``field`` (la clave del plan que las nombra): un código que no es una definición de rampa (``des.pit_guide_advance_ramp_unknown``), una que no es
    por guía (``des.pit_guide_advance_ramp_type``), un perfil de pista que la versión no tiene (``des.pit_guide_advance_road_unknown``), un valor que falta o está fuera de rango y la
    pendiente por encima de la máxima del perfil (los de ``check_ramp``) y la capa de la guía que no está (``des.pit_guide_layer_unknown``)."""
    if not codes:
        return RampsRead()
    names = dict(source.ramp_names())
    found: list[FrontRamp] = []
    keys: list[str] = []
    layers: dict[str, FeatureLayer] = {}
    for code in dict.fromkeys(codes):
        if code not in names:
            raise DesignError("des.pit_guide_advance_ramp_unknown", obj=place, field=field, value=code, place=place, ramps=", ".join(names.values()) or "—")
        name = names[code]
        type_key = pitramp_key(code, PitRampParam.TYPE)
        if source.values([type_key]).get(type_key) != PIT_RAMP_GUIDE:
            raise DesignError("des.pit_guide_advance_ramp_type", obj=place, field=field, value=code, place=place, ramp=name)
        read = (*READ_COMMON, *PITRAMP_GUIDE_ONLY)
        resolved = source.values([pitramp_key(code, param) for param in read])
        values = {param.value: resolved.get(pitramp_key(code, param)) for param in read}
        wanted = values.get(PitRampParam.ROAD_PROFILE.value)
        road = source.road_profile(wanted) if isinstance(wanted, str) and wanted else None
        if isinstance(wanted, str) and wanted and road is None:
            raise DesignError("des.pit_guide_advance_road_unknown", obj=place, field=pitramp_key(code, PitRampParam.ROAD_PROFILE), value=wanted, place=place, ramp=name,
                              profiles=", ".join(source.road_names().values()) or "—")
        ramp = check_ramp(name, code, values, max_gradient_pct=1.0 if road is None else road.max_gradient_pct, road_profile_name="" if road is None else road.name)
        assert road is not None  # check_ramp rechaza la rampa sin perfil de pista
        layer_name = guide_values(ramp).guide.layer
        if layer_name not in layers:
            try:
                layers[layer_name] = source.guide_layer(layer_name)
            except (ValueError, GisError):
                raise DesignError("des.pit_guide_layer_unknown", obj=f"Rampa «{name}»", field=pitramp_key(code, PitRampParam.GUIDE), value=layer_name, profile=name,
                                  layer=layer_name) from None
        found.append(FrontRamp(ramp, layers[layer_name], layer_name, road))
        keys += [pitramp_key(code, param) for param in READ_COMMON]
        keys += [pitramp_key(code, param) for param in PITRAMP_GUIDE_ONLY if getattr(ramp, param.value) is not None]  # leer uno sin fila la crearía «sin confirmar»
        keys += [road_profile_key(road.code, param) for param in _ROAD_READ]
    return RampsRead(tuple(found), tuple(dict.fromkeys(keys)), tuple(layers))


class ProjectRampSource:
    """:class:`RampSource` de lo vivo de la versión ``version_uid`` de ``project`` (lo que lee una operación que empezara ahora: versión → proyecto → valor por defecto de su
    definición; nada se escribe); la capa de una guía, con ``guide_layer`` (la lee quien llama, con sus comprobaciones: el CRS)."""

    def __init__(self, project: Any, version_uid: str, guide_layer: Callable[[str], FeatureLayer]) -> None:
        self._project = project
        self._version = version_uid
        self._guide_layer = guide_layer

    def ramp_names(self) -> Mapping[str, str]:
        from .pit_ramp_def import read_ramps  # al usarlo: el plan sin rampas por guía no lo carga

        with self._project.read() as conn:
            return {item.code: item.name for item in read_ramps(conn)}

    def values(self, keys: Sequence[str]) -> Mapping[str, Any]:
        from ..core.params import PROJECT_SCOPE, VERSION_SCOPE, ParameterStore, definition

        wanted = list(dict.fromkeys(keys))
        with self._project.read() as conn:
            found = ParameterStore(self._project).resolve_many(conn, wanted, (VERSION_SCOPE, PROJECT_SCOPE), version=self._version) if wanted else {}
        values: dict[str, Any] = {}
        for key in wanted:
            resolved = found.get(key)
            if resolved is not None:
                values[key] = None if resolved.value_json is None else json.loads(resolved.value_json)
            else:
                declared = definition(key)
                values[key] = None if declared is None else declared.default
        return values

    def road_profile(self, code: str) -> RoadProfile | None:
        stored_by_code = self._stored()
        if code not in stored_by_code:
            return None
        keys = [road_profile_key(code, param) for param in RoadProfileParam]
        return road_profiles.road_profiles_from(self.values(keys), (code,), stored_by_code)[code]

    def road_names(self) -> Mapping[str, str]:
        return self._stored()

    def _stored(self) -> dict[str, str]:
        with self._project.read() as conn:
            stored = road_profiles.read_profiles(conn)
        road_profiles.check_names(stored)
        return {item.code: item.name for item in stored}

    def guide_layer(self, name: str) -> FeatureLayer:
        return self._guide_layer(name)


class FrozenRampSource:
    """:class:`RampSource` de lo **congelado** de una operación (reproducir sin proyecto): sus parámetros congelados (``values``: clave → valor), el nombre de cada rampa que anotó
    en sus ajustes (``names``; el código, la que no lo tiene) y la capa de cada guía de sus entradas congeladas (``guide_layer``)."""

    def __init__(self, values: Mapping[str, Any], names: Mapping[str, str], guide_layer: Callable[[str], FeatureLayer]) -> None:
        self._values = dict(values)
        prefix = "des.pitramp."
        codes = {key[len(prefix):].rsplit(".", 1)[0] for key in self._values if key.startswith(prefix)}
        self._names = {code: str(names.get(code, code)) for code in sorted(codes)}
        self._guide_layer = guide_layer

    def ramp_names(self) -> Mapping[str, str]:
        return dict(self._names)

    def values(self, keys: Sequence[str]) -> Mapping[str, Any]:
        return {key: self._values.get(key) for key in keys}

    def road_profile(self, code: str) -> RoadProfile | None:
        from .road_store import frozen_profile  # al usarlo: reproducir unos avances sin rampas por guía no carga las pistas

        if not any(key.startswith(f"des.roadprofile.{code}.") for key in self._values):
            return None
        return frozen_profile(self._values, code)

    def road_names(self) -> Mapping[str, str]:
        prefix = "des.roadprofile."
        return {code: code for code in sorted({key[len(prefix):].split(".", 1)[0] for key in self._values if key.startswith(prefix)})}

    def guide_layer(self, name: str) -> FeatureLayer:
        return self._guide_layer(name)
