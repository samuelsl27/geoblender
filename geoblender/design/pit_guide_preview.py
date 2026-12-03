# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de la vista previa de una rampa por guía (spec 032, T15; HU-032-1; RF-032-23, RF-015-26; plan 032 §5.5; UI-12, UI-31).

``design.pit_preview`` los añade a la vista previa de la corta (``PitPreview.guides``) y ``bl.draw.pit`` los dibuja. **Solo se lee**: la capa
de la guía, el trabajo de la corta y lo que dejó «Calcular»; nada se escribe ni se modifica.

- **Antes de calcular** (:func:`guides_before`): de cada rampa por guía del trabajo (``PitJob.guides``), su guía leída de la capa
  (``pit_guide.guide_line``: con los mismos rechazos que «Calcular», que la vista previa da como su rechazo), el arranque y la tope en sus
  extremos, sus revueltas en su vértice y los trozos de la guía en celdas fuera del corte admitido, sobre un intocable o en una zona sin
  rampa (:func:`outside_pieces`: «Calcular» la rechazará así, RF-032-17). El eje, la banda, los rellanos y las revueltas necesitan la cara
  general de la corta **calculada** (DIFF-032c): salen tras calcular.
- **Tras calcular** (:func:`guides_after`, de ``PitOutcome.extra``): la guía, el eje con su rasante rotulada cada
  :data:`~design.preview.GUIDE_STATION_M` m (:func:`station_marks`), la banda con su cota (``BandCells.rings``), los rellanos sobre el eje
  (:func:`landing_lines`), la isla de cada revuelta (:func:`circle`), lo **retranqueado** (las celdas del desmonte de más de la inserción, a
  la cota de la corta con la rampa) y lo que va **en terraplén** (:func:`fill_cells`: las de la banda por encima de su apoyo más la tolerancia
  de D-8, el mismo apoyo que la comprobación: la corta de antes en «ampliar» y el terreno de partida en «dentro»).
- Las piezas de dibujo: la guía discontinua (:func:`dashes`) y las rayas de unas celdas (:func:`cell_hatch`: una por celda, el sombreado; o
  una cruz, la trama), que dan **forma** a lo que también dice el color (UI-31).

Los largos de los trazos y el paso de los rótulos son **de dibujo**, no cifras mineras. Python puro (nivel 8), con numpy; perezoso
(``design.pit_preview`` lo importa).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np

from ..gis.grid import Grid
from .pit_guide import guide_line
from .pit_guide_report import FILL_TOLERANCE_M
from .pit_ramp_def import guide_values
from .pit_store import GUIDE_RAMPS
from .preview import GUIDE_STATION_M, GuideCells, GuideMark, Notice, PitGuideRamp
from .zones import polygons_cells

__all__ = [
    "CIRCLE_SIDES",
    "DASH_CELLS",
    "DASH_MIN_M",
    "GAP_FRACTION",
    "blocked_cells",
    "cell_hatch",
    "circle",
    "dash_m",
    "dashes",
    "fill_cells",
    "guide_notices",
    "guides_after",
    "guides_before",
    "landing_lines",
    "outside_pieces",
    "station_marks",
]

DASH_MIN_M = 4.0
DASH_CELLS = 2.0
"""El trazo de la guía discontinua: :data:`DASH_MIN_M` m o :data:`DASH_CELLS` celdas, lo mayor (:func:`dash_m`; de dibujo)."""
GAP_FRACTION = 0.75
"""El hueco entre dos trazos de la guía, en fracción del trazo (de dibujo)."""
CIRCLE_SIDES = 48
"""Los lados del círculo de la isla de una revuelta (de dibujo)."""
_BEFORE = "surface_without_guides"
"""La clave de ``PitOutcome.extra`` con la superficie de la corta sin rampas por guía."""


# --- Las piezas de dibujo ------------------------------------------------------------------------------------------------------------


def dash_m(cell_m: float) -> float:
    """El largo del trazo de la guía discontinua sobre celdas de ``cell_m`` m."""
    return max(DASH_MIN_M, DASH_CELLS * float(cell_m))


def dashes(points: Any, dash: float) -> np.ndarray:
    """La poligonal ``points`` (``(k, 2)`` absolutos) **discontinua**: tramos ``(m, 2, 2)`` absolutos (float64) de trazos de ``dash`` m y huecos
    de :data:`GAP_FRACTION` de él, a lo largo de la poligonal (un trazo sigue por el codo), el primero desde su primer vértice. Sin longitud,
    ninguno."""
    p = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(p) < 2:
        return np.empty((0, 2, 2), dtype=np.float64)
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    total = float(along[-1])
    if total <= 0.0:
        return np.empty((0, 2, 2), dtype=np.float64)
    period = dash * (1.0 + GAP_FRACTION)
    pieces: list[np.ndarray] = []
    for start in np.arange(0.0, total, period):
        end = min(start + dash, total)
        inner = along[(along > start) & (along < end)]
        t = np.concatenate([[start], inner, [end]])
        xy = np.column_stack([np.interp(t, along, p[:, 0]), np.interp(t, along, p[:, 1])])
        pieces.append(np.stack([xy[:-1], xy[1:]], axis=1))
    return np.concatenate(pieces)


def station_marks(stations: Any, points: Any, z: Any, *, every_m: float = GUIDE_STATION_M) -> tuple[GuideMark, ...]:
    """Los rótulos de la rasante de un eje (sus ``stations`` crecientes, m; sus ``points`` ``(n, 2)`` absolutos y su cota ``z``) cada
    ``every_m`` m de eje, **sin los extremos** (que son el arranque y la llegada): su lugar y su cota interpolados en la abscisa."""
    s = np.asarray(stations, dtype=np.float64)
    p = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    levels = np.asarray(z, dtype=np.float64)
    found: list[GuideMark] = []
    at = float(every_m)
    while at < float(s[-1]) - 1e-9:
        level = float(np.interp(at, s, levels))
        found.append(GuideMark("station", float(np.interp(at, s, p[:, 0])), float(np.interp(at, s, p[:, 1])), level, station_m=at, level_m=level))
        at += float(every_m)
    return tuple(found)


def landing_lines(stations: Any, points: Any, landings: Iterable[Any]) -> tuple[np.ndarray, ...]:
    """Cada rellano (``start_m``, ``end_m`` y ``level_m``) sobre el eje de ``stations`` y ``points``: la línea ``(k, 3)`` absoluta de su comienzo
    a su final por los vértices del eje que caen dentro, a la cota del rellano."""
    s = np.asarray(stations, dtype=np.float64)
    p = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    found: list[np.ndarray] = []
    for item in landings:
        start, end = float(item.start_m), float(item.end_m)
        t = np.concatenate([[start], s[(s > start) & (s < end)], [end]])
        found.append(np.column_stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1]), np.full(len(t), float(item.level_m))]))
    return tuple(found)


def circle(center: Sequence[float], radius_m: float, z: float, *, sides: int = CIRCLE_SIDES) -> np.ndarray:
    """El círculo de radio ``radius_m`` alrededor de ``center`` (absoluto) a la cota ``z``: anillo ``(sides + 1, 3)`` cerrado."""
    angle = np.linspace(0.0, 2.0 * math.pi, int(sides) + 1)
    found = np.column_stack([center[0] + radius_m * np.cos(angle), center[1] + radius_m * np.sin(angle), np.full(len(angle), float(z))])
    found[-1] = found[0]
    return found


def cell_hatch(cells: GuideCells, *, cross: bool = False) -> np.ndarray:
    """Las rayas de las celdas ``cells`` a la cota de cada una: tramos ``(m, 2, 3)`` absolutos, por celda la raya de oeste a este por su centro
    (el sombreado) y, con ``cross``, también la de norte a sur (la trama en cruz), fila a fila de norte a sur."""
    centres = cells.centres()
    if not len(centres):
        return np.empty((0, 2, 3), dtype=np.float64)
    z = np.asarray(cells.z, dtype=np.float64)[np.nonzero(cells.mask)]
    half_x, half_y = cells.dx / 2.0, cells.dy / 2.0
    across = np.stack([np.column_stack([centres[:, 0] - half_x, centres[:, 1], z]), np.column_stack([centres[:, 0] + half_x, centres[:, 1], z])], axis=1)
    if not cross:
        return across
    down = np.stack([np.column_stack([centres[:, 0], centres[:, 1] + half_y, z]), np.column_stack([centres[:, 0], centres[:, 1] - half_y, z])], axis=1)
    return np.concatenate([across, down])


def _window_cells(grid: Grid, rows: slice, cols: slice, mask: np.ndarray, z: np.ndarray) -> GuideCells:
    r0 = rows.indices(grid.nrows)[0]
    c0 = cols.indices(grid.ncols)[0]
    chosen = np.array(mask, dtype=bool)
    return GuideCells(grid.west + c0 * grid.dx, grid.north - r0 * grid.dy, grid.dx, grid.dy, chosen, np.where(chosen, np.asarray(z, dtype=np.float64), np.nan))


def fill_cells(cells: Any, grid: Grid, support: np.ndarray, *, tolerance_m: float = FILL_TOLERANCE_M) -> GuideCells:
    """Las celdas de la banda ``cells`` (``BandCells``: su ventana, ``inside`` y ``level``) en terraplén: su rasante pasa de ``support`` (m, la
    rejilla entera) más ``tolerance_m`` (la regla de ``pit_guide_report.fill_stretches``), a la cota de la rasante."""
    level = np.asarray(cells.level, dtype=np.float64)
    base = np.asarray(support, dtype=np.float64)[cells.rows, cells.cols]
    with np.errstate(invalid="ignore"):
        flagged = np.asarray(cells.inside, dtype=bool) & np.isfinite(level - base) & (level - base > float(tolerance_m))
    return _window_cells(grid, cells.rows, cells.cols, flagged, level)


def blocked_cells(job: Any) -> np.ndarray:
    """Las celdas donde no puede ir una rampa (RF-032-17): fuera del corte admitido, en un intocable o en una zona sin rampa del trabajo ``job``."""
    blocked = ~np.asarray(job.cut_allowed, dtype=bool) | np.asarray(job.untouchable, dtype=bool)
    if job.noramp is not None:
        blocked = blocked | polygons_cells(job.noramp, job.grid)
    return blocked


def outside_pieces(points: Any, grid: Grid, blocked: np.ndarray) -> tuple[np.ndarray, float]:
    """Los trozos de la poligonal ``points`` en celdas de ``blocked`` (o fuera de la rejilla): tramos ``(m, 2, 2)`` absolutos y su longitud (m).
    Cada tramo se parte por las líneas de la rejilla que cruza y el centro de cada trozo dice su celda (la regla de ``pit_guide``)."""
    p = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    found: list[np.ndarray] = []
    for a, b in zip(p[:-1], p[1:], strict=True):
        d = b - a
        cuts = [np.array([0.0, 1.0])]
        for axis, origin, step, sign in ((0, grid.west, grid.dx, 1.0), (1, grid.north, grid.dy, -1.0)):
            if d[axis] == 0.0:
                continue
            low, high = sorted(((a[axis] - origin) * sign / step, (b[axis] - origin) * sign / step))
            lines = np.arange(math.ceil(low), math.floor(high) + 1, dtype=np.float64)
            cuts.append((origin + sign * lines * step - a[axis]) / d[axis])
        t = np.unique(np.clip(np.concatenate(cuts), 0.0, 1.0))
        if t.size < 2:
            continue
        middle = a + ((t[:-1] + t[1:]) / 2.0)[:, None] * d
        col = np.floor((middle[:, 0] - grid.west) / grid.dx).astype(np.int64)
        row = np.floor((grid.north - middle[:, 1]) / grid.dy).astype(np.int64)
        inside = (row >= 0) & (row < grid.nrows) & (col >= 0) & (col < grid.ncols)
        out = ~inside
        out[inside] = blocked[row[inside], col[inside]]
        if out.any():
            ends = a + t[:, None] * d
            found.append(np.stack([ends[:-1][out], ends[1:][out]], axis=1))
    pieces = np.concatenate(found) if found else np.empty((0, 2, 2), dtype=np.float64)
    return pieces, float(np.hypot(*(pieces[:, 1] - pieces[:, 0]).T).sum()) if len(pieces) else 0.0


# --- Antes de calcular ---------------------------------------------------------------------------------------------------------------


def _before(item: Any, job: Any, blocked: np.ndarray) -> PitGuideRamp:
    ramp = item.ramp
    values = guide_values(ramp)
    points, numbers = guide_line(item.layer, values.guide.feature, ramp=ramp.name, code=ramp.code, layer_name=item.layer_name)
    marks = [GuideMark("start", float(points[0, 0]), float(points[0, 1]), level_m=None if values.levels.start is None else float(values.levels.start)),
             GuideMark("end", float(points[-1, 0]), float(points[-1, 1]), level_m=float(values.levels.top))]
    for vertex in () if values.switchbacks is None else values.switchbacks.vertices:
        if vertex in numbers:  # un vértice que no está en la guía lo rechaza «Calcular» (check_switchback_vertices)
            corner = points[numbers.index(vertex)]
            marks.append(GuideMark("switchback", float(corner[0]), float(corner[1]), number=int(vertex)))
    outside, length = outside_pieces(points, job.grid, blocked)
    return PitGuideRamp(ramp.code, ramp.name, values.mode, points, numbers, tuple(marks), outside, length)


def guides_before(job: Any) -> tuple[PitGuideRamp, ...]:
    """Lo que dibuja la vista previa de las rampas por guía del trabajo ``job`` antes de calcular (véase el módulo). Una guía que no se lee es
    el ``DesignError`` de «Calcular» (``des.pit_guide_*``)."""
    if not job.guides:
        return ()
    blocked = blocked_cells(job)
    return tuple(_before(item, job, blocked) for item in job.guides)


# --- Tras calcular -------------------------------------------------------------------------------------------------------------------


def _island_level(turn: Any, axis: Any) -> float:
    levels = [value for value in (turn.level_in_m, turn.level_out_m) if math.isfinite(value)]
    if levels:
        return sum(levels) / len(levels)
    return float(np.interp(turn.start_m, axis.stations, axis.z))


def _after(guided: Any, job: Any, support: np.ndarray) -> PitGuideRamp:
    axis, band, cells, inserted = guided.axis, guided.band, guided.cells, guided.inserted
    grid = job.grid
    line = np.asarray(axis.line, dtype=np.float64)
    marks = [GuideMark("start", float(line[0, 0]), float(line[0, 1]), float(line[0, 2]), station_m=0.0, level_m=float(line[0, 2])),
             GuideMark("end", float(line[-1, 0]), float(line[-1, 1]), float(line[-1, 2]), station_m=float(axis.length_m), level_m=float(line[-1, 2])),
             *station_marks(axis.stations, axis.points, axis.z)]
    islands = []
    for turn in axis.turns:
        level = _island_level(turn, axis)
        islands.append(circle(turn.center, float(turn.inner_m), level))
        marks.append(GuideMark("switchback", float(turn.center[0]), float(turn.center[1]), level, number=int(turn.vertex), radius_m=float(turn.radius_m)))
    landings = tuple(band.levels.landings)
    for item in landings:
        x = float(np.interp(item.start_m, axis.stations, axis.points[:, 0]))
        y = float(np.interp(item.start_m, axis.stations, axis.points[:, 1]))
        marks.append(GuideMark("landing", x, y, float(item.level_m), station_m=float(item.start_m), level_m=float(item.level_m),
                               number=0 if item.final else int(item.number), length_m=float(item.length_m)))
    rings = tuple(np.vstack([ring, ring[:1]]) for ring in (np.asarray(ring, dtype=np.float64) for ring in cells.rings))
    setback = _window_cells(grid, inserted.rows, inserted.cols, inserted.cut, np.asarray(inserted.surface, dtype=np.float64)[inserted.rows, inserted.cols])
    values = guided.figures.values
    return PitGuideRamp(guided.code, guided.name, guided.mode, np.asarray(guided.guide.points), tuple(guided.guide.numbers), tuple(marks),
                        np.empty((0, 2, 2), dtype=np.float64), 0.0, calculated=True, axis=line, band=rings,
                        landings=landing_lines(axis.stations, axis.points, landings), islands=tuple(islands), setback=setback,
                        fill=fill_cells(cells, grid, support), length_m=float(axis.length_m), gradient_mean_pct=float(axis.mean_gradient_pct),
                        setback_m=values.get("des.pit_guide_setback_m"), cut_m3=values.get("des.pit_guide_cut_m3"), fill_m3=values.get("des.pit_guide_fill_m3"))


def guides_after(outcome: Any, job: Any) -> tuple[PitGuideRamp, ...]:
    """Lo que dibuja la vista previa de las rampas por guía que dejó «Calcular» en ``outcome`` (``PitOutcome.extra``) con el trabajo ``job``
    (su rejilla y su terreno de partida), en su orden (véase el módulo). Sin rampas por guía, ninguna."""
    ramps = tuple(outcome.extra.get(GUIDE_RAMPS, ()))
    if not ramps:
        return ()
    previous = np.asarray(outcome.extra[_BEFORE].surface, dtype=np.float64)
    found: list[PitGuideRamp] = []
    for guided in ramps:
        support = previous if guided.mode == "widen" else np.asarray(job.start, dtype=np.float64)
        found.append(_after(guided, job, support))
        previous = np.asarray(guided.inserted.surface, dtype=np.float64)
    return tuple(found)


# --- Lo que dice ---------------------------------------------------------------------------------------------------------------------


def guide_notices(guides: Iterable[PitGuideRamp], *, gradients: dict[str, float] | None = None) -> tuple[Notice, ...]:
    """Lo que dice la vista previa de cada rampa por guía: antes de calcular, su guía y que lo demás sale al calcular (y, en alerta, lo que cae
    fuera); tras calcular, su eje, su pendiente media, el retranqueo, el desmonte de más y el terraplén. ``gradients``: la pendiente pedida de
    cada rampa (su código), para antes de calcular."""
    found: list[Notice] = []
    for item in guides:
        if item.calculated:
            assert item.axis is not None
            found.append(Notice("des.preview_pit_guide_calculated", {
                "ramp": item.name, "length": float(item.length_m), "start_level": float(item.axis[0, 2]), "end_level": float(item.axis[-1, 2]),
                "gradient": float(item.gradient_mean_pct or 0.0), "setback": float(item.setback_m or 0.0), "cut": float(item.cut_m3 or 0.0),
                "fill": float(item.fill_m3 or 0.0)}))
            continue
        top = next((mark.level_m for mark in item.marks if mark.kind == "end"), None)
        length = float(np.hypot(*np.diff(item.guide, axis=0).T).sum())
        found.append(Notice("des.preview_pit_guide_before", {"ramp": item.name, "vertices": len(item.guide), "length": length,
                                                              "top": float(top or 0.0), "gradient": float((gradients or {}).get(item.code, 0.0))}))
        if item.outside_m > 0.0:
            found.append(Notice("des.preview_pit_guide_outside", {"ramp": item.name, "length": float(item.outside_m)}))
    return tuple(found)
