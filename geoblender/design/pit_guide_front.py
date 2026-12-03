# SPDX-License-Identifier: GPL-3.0-or-later
"""La rampa por guía en el frente de un avance (spec 032, T20; HU-032-5; RF-032-22 con la DIFF-022j de la spec 022; plan 032 §5.1, S-5).

Es la pieza de ``design`` que ``reserves`` llama para el frente de un avance (S-5): como ``pit_guide_insert``, **solo habla de arrays, números
y de la definición de la rampa**; no sabe de planes, periodos ni frentes. El frente de un avance es **una superficie de la rejilla** (la
excavación del avance, ``design.advance_surface``: la escalera rígida de su perfil sobre la final), sin las polilíneas vectoriales de la 018:

1. **La guía** (``pit_guide.read_guide``) contra la huella de lo excavado en el dominio del frente (``domain`` y la superficie por debajo del
   terreno original ``ground``), su fondo y su cresta (la menor y la mayor cota excavada de esa huella). Como en la corta (H-1 de la 032), la
   guía, la cara y el asiento son los del frente **sin rampas por guía**; la inserción, en la superficie con las anteriores.
2. **La cara general del frente** (:func:`front_face`; RF-032-04 con la DIFF-032c): en la rejilla, la **envolvente euclídea exacta** de la
   superficie con la pendiente general del perfil ``t = h/(h/tan α + B)`` —ascendente en «ampliar» (``mín_q [g(q) + t·|p − q|]``, la que pasa
   por los **pies**) y descendente en «dentro» (``máx_q [g(q) − t·|p − q|]``, por las **crestas**)—, con cada celda de la escalera (entre la
   final y el terreno) llevada antes a la cota que la cara general tiene **en ella**: en una cara de banco de cota ``S`` sobre la berma ``z_k``
   de debajo, ``g = z_k + (S − z_k)·t/tan α`` (en «dentro», con la de encima ``z_k+1``, ``g = z_k+1 − (z_k+1 − S)·t/tan α``); una berma, su
   cota; la final y el terreno, tal cual (en «dentro», el terreno sin excavar no cuenta: la cara general por las crestas acaba en la más alta,
   como la de la corta, y no sube por las paredes del frente). Así el pie (o la cresta) sale del valor de las celdas de la cara, no del centro de la última celda de
   berma, y la envolvente da la cara general entre centros de celda; :func:`~design.pit_guide_axis.grid_face` la interpola (bilineal, la
   regla de la 017). **El error frente a la cara vectorial** lo mide ``tests/unit/reserves/test_advance_guide.py`` y lo dice la ficha de
   ``des``. La envolvente se limita a la caja de la guía ampliada por lo que busca el asiento y por la subida de la rampa a la pendiente ``t``.
3. **El asiento, las curvas, las revueltas, el eje, la banda y sus celdas** (``pit_guide_axis``), con las mismas reglas que en la corta.
4. **Las rampas que se tocan** (H-4 de la 032): las celdas de la banda, con sus ocho vecinas, que pisan las de una rampa anterior del mismo
   avance: rechazo ``des.pit_guide_ramps_cross``.
5. **La inserción** (``pit_guide_insert.insert_steps``) en la superficie con las rampas anteriores, con el perfil de banco del frente, el
   caballón y el lado del hueco; en «dentro», nada sube de la superficie de partida del avance (``before``). Como la excavación del frente
   (RF-022-11), la rampa **solo cambia su dominio**: fuera de él la superficie sale como entró (la cara de los bancos que retroceden se corta
   en su borde, como las paredes del arranque del frente).
6. **Las comprobaciones** (``pit_guide_report.check``: la banda fuera del dominio del frente es el rechazo ``des.pit_guide_band_outside``; la
   berma estrecha y el terraplén, hallazgos con la tolerancia de D-8) y **las cifras** (las de ``pit_guide_report.figures``, por la clave
   de ``PIT_GUIDE_FIGURES``, y los volúmenes por banco), con la superficie de partida del avance como terreno: el retranqueo de coronación y lo
   que se deja se miden frente a lo excavado **en ese avance**.

Lo que da (:class:`GuidedFront`): la superficie con las rampas (la rejilla entera, nueva y de solo lectura) y cada rampa (:class:`FrontGuided`)
con su eje y su banda como ``RampPath``. **Nada se escribe** y ninguna entrada se modifica; cerrar el generador a mitad no deja nada. Python
puro (nivel 8), con numpy.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType

import numpy as np

from ..core.project.model import Progress
from ..gis.grid import Grid
from ..gis.masks.compile import STEP_BUDGET_S
from ..gis.vector import FeatureLayer
from . import pipeline, road_profiles
from .envelopes import SlopeField, exact_steps
from .messages import DesignError
from .model import Direction
from .params import PitRampParam, pitramp_key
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
    check_switchbacks,
    fit_curves,
    grid_face,
    guide_axis,
    level_line,
    seat,
    switchback_turns,
)
from .pit_guide_insert import Inserted, insert_steps
from .pit_guide_report import FIGURE_KEYS, FILL_TOLERANCE_M, BenchVolumes, axis_figures, check, crown_setback_m, ramp_volumes
from .pit_guide_store import ramp_path
from .pit_model import Finding, RampPath
from .pit_ramp_def import PIT_RAMP_GUIDE, PitRampDef, guide_values
from .road_profiles import RoadProfile

__all__ = ["FACE_TOL_M", "PHASE", "FrontGuided", "FrontRamp", "GuidedFront", "front_face", "front_steps"]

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
    ``pit_guide_report.FIGURE_KEYS``, en su orden; ``None``: no existe), sus volúmenes por banco (``benches``) y su eje y su banda como fila de
    ``des_prl_`` (``path``)."""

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


@dataclass(frozen=True, slots=True, eq=False)
class GuidedFront:
    """El frente de un avance con sus rampas por guía: la superficie con ellas (``surface``, la rejilla entera, de solo lectura; la de partida
    bit a bit sin rampas) y las rampas (``ramps``, en su orden)."""

    surface: np.ndarray
    ramps: tuple[FrontGuided, ...] = ()


# --- La cara general del frente --------------------------------------------------------------------------------------------


def _general_values(surface: np.ndarray, ground: np.ndarray, final: np.ndarray, *, mode: str, height_m: float, tan_face: float,
                    slope: float, anchor_m: float) -> np.ndarray:
    """Cada celda de la escalera (estrictamente entre la final y el terreno) llevada a la cota de la cara general en ella; las demás, tal cual (en
    «dentro», sin las que no están excavadas: la cara por las crestas no sube por el terreno de fuera, que en «ampliar» es la coronación)."""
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
            values[~(np.asarray(surface, dtype=np.float64) < ground - FACE_TOL_M)] = np.nan  # por las crestas: el terreno sin excavar no es semilla
    return values


def front_face(surface: np.ndarray, grid: Grid, *, ground: np.ndarray, final: np.ndarray, mode: str, height_m: float, face_deg: float,
               berm_m: float, anchor_m: float, rows: slice, cols: slice, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, Face]:
    """La **cara general** del frente de un avance (véase el módulo, 2) en la ventana ``rows`` × ``cols`` de ``grid``, por pasos: la superficie
    ``surface`` del frente (m, de la forma de ``grid``; ``NaN`` sin dato), el terreno original ``ground`` y la final ``final`` (las celdas que
    son una de las dos no son de la escalera), el modo (``widen``: por los pies; ``inside``: por las crestas) y el perfil de banco del frente.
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
    with np.errstate(invalid="ignore"):
        footprint = domain & np.isfinite(plain) & (plain < ground - FACE_TOL_M)
    excavated = plain[footprint]
    floor_m = float(excavated.min()) if excavated.size else float(anchor_m)
    crest_m = float(excavated.max()) if excavated.size else float(anchor_m)
    guide = read_guide(item.layer, values.guide.feature, grid, footprint, ramp=ramp.name, code=ramp.code, layer_name=item.layer_name,
                       levels=values.levels, floor_m=floor_m, crest_m=crest_m)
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
    yield Progress(PHASE, 0, 1, f"Asentada la rampa por guía «{ramp.name}»")
    curved = fit_curves(guide, seated, road, margin_m=values.margin_m, layer=item.layer_name, switchbacks=vertices)
    turns = () if values.switchbacks is None else switchback_turns(guide, curved, road, values.switchbacks, half_width_m=half)
    axis = guide_axis(guide, curved, road, gradient_pct=ramp.gradient_pct, landings=values.landings, final_landing=values.final_landing,
                      kv_m=values.kv_m, turns=turns)
    lowest = math.floor((floor_m - anchor_m) / height_m - _LEVEL_TOL)
    highest = math.ceil((crest_m - anchor_m) / height_m + _LEVEL_TOL)
    levels = tuple(anchor_m + k * height_m for k in range(lowest, highest + 1))
    if turns:
        check_switchbacks(axis, grid_face(surface, grid), berm_levels_m=levels, tolerance_m=grid.dx / 2.0, limit=_limit(domain, grid))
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
    berms = tuple((int(round((level - anchor_m) / height_m)), level) for level in levels if floor_m + _LEVEL_TOL < level <= crest_m + _LEVEL_TOL)
    found = check(band, cells, inserted, grid, start=surface, terrain=before, tolerance_m=FILL_TOLERANCE_M, berm_m=berm_m, berms=berms,
                  cut_allowed=domain)
    figures: dict[str, float | int | None] = axis_figures(axis, band, deviation_m=seated.deviation_m)
    figures["des.pit_guide_setback_m"] = crown_setback_m(inserted, grid, start=surface, terrain=before)
    volumes = ramp_volumes(inserted, grid, start=surface, terrain=before, anchor_m=anchor_m, height_m=height_m)
    figures.update({f"des.pit_guide_{kind}_m3": getattr(volumes, f"{kind}_m3") for kind in ("cut", "left", "hump", "fill")})
    owners[mask & (owners == 0)] = len(names) + 1
    return FrontGuided(ramp.code, ramp.name, values.mode, guide, seated, axis, band, cells, inserted, found,
                       MappingProxyType({key: figures[key] for key in FIGURE_KEYS}), volumes.benches,
                       ramp_path(band, anchor_m=anchor_m, height_m=height_m, turns=axis.turns))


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
                domain: np.ndarray, height_m: float, face_deg: float, berm_m: float, anchor_m: float, budget_s: float = STEP_BUDGET_S
                ) -> Generator[Progress, None, GuidedFront]:
    """Las rampas por guía ``ramps`` (en su orden, H-4) en la superficie ``surface`` del frente de un avance (m, de la forma de ``grid``: su
    excavación), por pasos (el método, en el módulo): ``ground`` es el terreno original (la huella de lo excavado), ``before`` la superficie de
    partida del avance (lo excavado hasta el avance anterior: el tope de «dentro» y el terreno de las cifras), ``final`` la superficie final de
    su fase, ``domain`` (máscara booleana de la rejilla) el dominio del frente y ``height_m``, ``face_deg``, ``berm_m`` y ``anchor_m`` su perfil
    de banco. Devuelve el :class:`GuidedFront`; sin rampas, la misma superficie. Los rechazos (``DesignError``) salen al avanzar, con la rampa,
    el campo y el lugar; ``ValueError`` si una forma no casa (errores del programa)."""
    base = _grid_array(surface, grid, "la superficie del frente", np.float64)
    if not ramps:
        return GuidedFront(base, ())
    earth = _grid_array(ground, grid, "el terreno original", np.float64)
    start = _grid_array(before, grid, "la superficie de partida del avance", np.float64)
    bottom = _grid_array(final, grid, "la superficie final", np.float64)
    mine = _grid_array(domain, grid, "el dominio del frente", np.bool_)
    current = base
    owners = np.zeros(grid.shape, dtype=np.int64)
    done: list[FrontGuided] = []
    count = len(ramps)
    for index, item in enumerate(ramps):
        if not isinstance(item, FrontRamp):
            raise TypeError(f"una rampa del frente es una FrontRamp, no {item!r}")
        yield Progress(PHASE, index, count, f"Insertando la rampa por guía «{item.ramp.name}»…")
        guided = yield from _one(current, grid, item, plain=base, ground=earth, before=start, final=bottom, domain=mine, height_m=float(height_m),
                                 face_deg=float(face_deg), berm_m=float(berm_m), anchor_m=float(anchor_m), owners=owners,
                                 names=[ramp.name for ramp in done], budget_s=budget_s)
        done.append(guided)
        current = np.asarray(guided.inserted.surface, dtype=np.float64)
    yield Progress(PHASE, count, count, "Rampas por guía del frente insertadas")
    result = np.array(current, dtype=np.float64)
    result.flags.writeable = False
    return GuidedFront(result, tuple(done))
