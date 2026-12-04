# SPDX-License-Identifier: GPL-3.0-or-later
"""Las rampas por guía en el cálculo de la corta (spec 032, T14; HU-032-1; RF-032-02, RF-032-17, RF-032-19 a 21; plan 032 §5.2, §5.3.2 y
H-1, H-4).

``pit_store.compute_steps`` llama a :func:`guide_steps` **entre la superficie y la línea de cielo**, con el paso «Insertando las rampas por
guía…»: la línea de cielo, los hallazgos y las cifras de la corta ven la superficie con las rampas ya insertadas. Cada rampa por guía de la
corta (``PitJob.guides``, :class:`~design.pit_model.GuideRamp`: su definición y la capa de su guía, una **entrada** de la operación), **en el
orden en que se pidieron** (H-4), es la cadena del motor (A1 a A10, la del hito H1):

1. la guía (``pit_guide.read_guide``) contra la huella de la corta sin rampas por guía (su recinto; en «ampliar», contra el **corte admitido**,
   ``cut_allowed & ~untouchable``: la guía puede salir de la corta sin rampa, DIFF-032f, spec 032 T37), su fondo y su cresta más alta;
2. la **cara general** de la corta sin rampas por guía (H-1; DIFF-032c, :func:`general_face_of`): la de **sus polilíneas** vectoriales de la
   018 (exacta: sobre la rejilla, el asiento se apartaría hasta media diagonal de celda), los pies y la coronación en «ampliar» y el pie del
   fondo y las crestas en «dentro»; con varias polilíneas a una cota (varios fondos), la más próxima a la guía;
3. el asiento (``seat``, con la rasante provisional de los rellanos y las revueltas), suavizado donde las curvas de Rmín no caben (``smooth``,
   DIFF-032d, T35), las curvas de la 017 (``fit_curves``), las revueltas
   (``switchback_turns``, con su isla y su banda comprobadas en la superficie con las rampas anteriores, ``check_switchbacks``, con media
   celda de tolerancia y el corte admitido de la 012), el eje con su rasante (``guide_axis``), la banda (``band_of``) y sus celdas
   (``band_cells``);
4. **las rampas que se tocan** (H-4; §8 de la spec): las celdas de la banda, con sus ocho vecinas, que pisan las de una rampa anterior son el
   rechazo ``des.pit_guide_ramps_cross`` con las dos y el lugar (una corta con rampas que se cruzan no se calcula);
5. la inserción (``pit_guide_insert.insert_steps``, con el perfil de banco de la corta —el base o, sin él, el primero de los sectores—, el
   caballón ``hump_m`` y el lado del hueco de la banda) en la superficie con las rampas anteriores, por pasos;
6. las comprobaciones (``pit_guide_report.check``: el rechazo de la banda fuera del corte admitido, sobre un intocable o en una zona sin
   rampa, y los hallazgos de berma estrecha y de terraplén, con las cotas de berma de la corta con su banco y la tolerancia de D-8,
   :data:`FILL_TOLERANCE_SOURCE`) y las cifras (``pit_guide_report.figures``, con el ámbito ``{"pit", "ramp"}``).

Lo que da (:class:`GuidedPit`): la superficie de la corta con las rampas (``pit_surface.PitSurface``: la superficie, su recinto y sus
celdas de corte, el volumen y su reparto por bancos, de nuevo), la de antes (``before``: la del contraste con la 013, que es de la corta sin
rampas por guía) y cada rampa (:class:`GuidedRamp`) con su eje y su banda como ``RampPath`` (:func:`ramp_path`: la banda **asimétrica**, con
los dos semianchos). **Nada se escribe**; cerrar el generador a mitad no deja nada. Python puro (nivel 8), con numpy.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Generator, Sequence
from contextlib import closing
from dataclasses import dataclass

import numpy as np

from ..core.project.model import Progress
from ..core.provenance.figures import FigureSpec
from ..gis.grid import Grid
from ..gis.masks.compile import STEP_BUDGET_S
from . import pipeline, road_profiles
from .messages import DesignError
from .model import BenchProfile
from .params import PitRampParam, pitramp_key
from .pit_guide import Guide, read_guide
from .pit_guide_axis import (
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
    general_face,
    grid_face,
    guide_axis,
    level_line,
    seat_steps,
    smooth_steps,
    switchback_turns,
)
from .pit_guide_insert import Inserted, insert_steps
from .pit_guide_report import FILL_TOLERANCE_M, GuideFigures, check, figures_steps
from .pit_model import Finding, GuideRamp, PitJob, Polyline, PolylineKind, RampPath
from .pit_ramp_def import guide_values
from .pit_surface import PitSurface, bench_volumes
from .preview import Notice
from .zones import polygons_cells

__all__ = ["CHECK_STEP", "FIGURES_STEP", "FILL_TOLERANCE_SOURCE", "INSERT_PHASE", "PHASE", "RAMP_STEP", "SEAT_STEP", "STEP_TEXT", "SURFACE_STEP", "GuidedPit",
           "GuidedRamp", "general_face_of", "guide_steps", "ramp_of", "ramp_path", "stretches_of"]

PHASE = "pit_guide"
"""La fase de los pasos de las rampas por guía."""
STEP_TEXT = "Insertando las rampas por guía…"
"""El texto del paso de ``compute_steps`` (plan 032 §5.3.2)."""
INSERT_PHASE = "pit_guide_insert"
"""La fase de los pasos de la inserción de **una** rampa (``pit_guide_insert.insert_steps``, por bandas de filas): su avance es el de esa rampa."""
RAMP_STEP = "Insertando la rampa por guía «{name}»…"
"""El texto del paso con que empieza cada rampa (fase :data:`PHASE`, hechas las rampas de antes de un total de rampas): lo lee :func:`ramp_of` (spec 032, T16; RF-032-25)."""
FILL_TOLERANCE_SOURCE = ("HIPÓTESIS: D-8 de la spec 032 (la tolerancia del terraplén, 0,5 m: la de D-6 de la 025), aprobada como propuesta por "
                         "defecto; pit_guide_report.FILL_TOLERANCE_M")
"""La procedencia de la tolerancia del terraplén con que se comprueban las rampas por guía (``FILL_TOLERANCE_M``: el hallazgo; las cifras cuentan todo el terraplén, RF-032-20)."""
SEAT_STEP = "Asentando la rampa por guía «{name}»…"
"""El texto de los pasos del asiento de una rampa (``pit_guide_axis.seat_steps``, que cede el hilo por bloques de estaciones; T34, RNF-032-04)."""
CHECK_STEP = "Comprobando la rampa por guía «{name}»…"
"""El texto del paso con que empiezan las comprobaciones de una rampa, ya insertada (T34: el último paso, partido)."""
FIGURES_STEP = "Calculando las cifras de la rampa por guía «{name}»…"
"""El texto del paso con que empiezan las cifras de una rampa (T34)."""
SURFACE_STEP = "Rehaciendo el volumen de la corta con las rampas por guía…"
"""El texto del paso del reparto por bancos de la corta con las rampas (T34)."""
_TOUCH_CELLS = 1
"""Dos bandas se tocan si una celda de una es vecina (de las ocho) de una de la otra (H-4)."""


@dataclass(frozen=True, slots=True, eq=False)
class GuidedRamp:
    """Una rampa por guía calculada en la corta: su ``code`` y su ``name``, el modo, la guía leída, el asiento, el eje (``axis``, el que confirma su
    pendiente media: ``pit_ramp.confirm_mean``), la banda y sus celdas, la inserción, los hallazgos (``findings``, los de la 018), sus cifras
    (``figures``) y su eje y su banda como fila de ``des_prl_`` (``path``)."""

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
    figures: GuideFigures
    path: RampPath


@dataclass(frozen=True, slots=True, eq=False)
class GuidedPit:
    """La corta con sus rampas por guía: la superficie con ellas (``surface``), la de antes (``before``) y las rampas (``ramps``, en su orden)."""

    surface: PitSurface
    before: PitSurface
    ramps: tuple[GuidedRamp, ...] = ()

    @property
    def axes(self) -> tuple[GuideAxis, ...]:
        """El eje de cada rampa (los que confirman su pendiente media)."""
        return tuple(item.axis for item in self.ramps)

    @property
    def findings(self) -> tuple[Finding, ...]:
        """Los hallazgos de las rampas, en su orden."""
        return tuple(finding for item in self.ramps for finding in item.findings)

    @property
    def notices(self) -> tuple[Notice, ...]:
        """Los avisos de los ejes (las curvas de la 017, la pendiente sobre pd y la media sobre pm), en su orden."""
        return tuple(notice for item in self.ramps for notice in item.axis.notices)

    @property
    def figures(self) -> tuple[FigureSpec, ...]:
        """Las cifras de las rampas, con su ámbito ``{"pit", "ramp"}``, en su orden."""
        return tuple(spec for item in self.ramps for spec in item.figures.specs)


# --- La cara general -------------------------------------------------------------------------------------------------------


def _closed(polylines: Sequence[Polyline], kind: PolylineKind) -> dict[float, list[np.ndarray]]:
    found: dict[float, list[np.ndarray]] = {}
    for line in polylines:
        if line.closed and line.kind is kind:
            found.setdefault(line.z_m, []).append(np.asarray(line.vertices[:, :2], dtype=np.float64))
    return found


def _distance(ring: np.ndarray, points: np.ndarray) -> float:
    """La menor distancia de los puntos ``points`` al anillo ``ring`` (tramo a tramo)."""
    a = ring
    b = np.roll(ring, -1, axis=0)
    d = b - a
    length2 = np.einsum("ij,ij->i", d, d)
    rel = points[:, None, :] - a[None, :, :]
    t = np.clip(np.divide(np.einsum("pij,ij->pi", rel, d), length2, out=np.zeros((len(points), len(a))), where=length2 > 0.0), 0.0, 1.0)
    gap = rel - t[..., None] * d[None, :, :]
    return float(np.sqrt(np.einsum("pij,pij->pi", gap, gap)).min())


def _nearest(rings: Sequence[np.ndarray], points: np.ndarray) -> np.ndarray:
    """De las polilíneas de una cota, la más próxima a la guía (la primera, en un empate)."""
    if len(rings) == 1:
        return rings[0]
    return min(enumerate(rings), key=lambda item: (_distance(item[1], points), item[0]))[1]


def general_face_of(polylines: Sequence[Polyline], mode: str, points: np.ndarray) -> Face:
    """La **cara general** de la corta sin rampas por guía (RF-032-04, DIFF-032c) de sus polilíneas ``polylines`` para una rampa en el modo ``mode``
    (``widen``: los pies de los bancos y la coronación, la cresta más alta; ``inside``: el pie del fondo y las crestas) con la guía ``points``
    (absolutas ``(k, 2)``: con varias polilíneas a una cota, la más próxima a ella), como ``pit_guide_axis.general_face``. ``ValueError`` si no
    hay dos (un error del programa: una corta calculada tiene al menos su fondo y una cresta)."""
    feet = _closed(polylines, PolylineKind.FOOT)
    crests = _closed(polylines, PolylineKind.CREST)
    if not feet or not crests:
        raise ValueError("la cara general de una corta sale de sus pies y sus crestas, y esta no tiene de los dos")
    guide = np.asarray(points, dtype=np.float64)
    floor = min(feet)
    if mode == "widen":
        chosen = [(level, feet[level]) for level in sorted(feet)]
        top = max(crests)
        if top > chosen[-1][0]:
            chosen.append((top, crests[top]))
    else:
        chosen = [(floor, feet[floor]), *((level, crests[level]) for level in sorted(crests) if level > floor)]
    return general_face([(level, _nearest(rings, guide)) for level, rings in chosen])


# --- Una rampa -----------------------------------------------------------------------------------------------------------------


def _bench_profile(job: PitJob) -> BenchProfile:
    """El perfil de banco con que se insertan las rampas por guía: el base o, sin él, el primero de los sectores (las anclas y la altura son las de todos)."""
    return job.profile if job.profile is not None else job.bench_profiles[0]


def _limit(allowed: np.ndarray, grid: Grid) -> Callable[[np.ndarray], np.ndarray]:
    """La función que dice si cada punto absoluto ``(…, 2)`` cae en una celda de ``allowed`` (fuera de la rejilla, no)."""

    def inside(points: np.ndarray) -> np.ndarray:
        p = np.asarray(points, dtype=np.float64)
        col = np.floor((p[..., 0] - grid.west) / grid.dx)
        row = np.floor((grid.north - p[..., 1]) / grid.dy)
        good = np.isfinite(col) & np.isfinite(row) & (col >= 0) & (row >= 0) & (col < grid.ncols) & (row < grid.nrows)
        out = np.zeros(p.shape[:-1], dtype=bool)
        out[good] = allowed[row[good].astype(np.int64), col[good].astype(np.int64)]
        return out

    return inside


def _mask(cells: BandCells, shape: tuple[int, int]) -> np.ndarray:
    found = np.zeros(shape, dtype=bool)
    found[cells.rows, cells.cols] = np.asarray(cells.inside, dtype=bool)
    return found


def _touching(mask: np.ndarray) -> np.ndarray:
    """``mask`` con sus ocho vecinas (:data:`_TOUCH_CELLS`)."""
    padded = np.pad(mask, _TOUCH_CELLS, constant_values=False)
    rows, cols = mask.shape
    out = np.zeros_like(mask)
    for dr in range(2 * _TOUCH_CELLS + 1):
        for dc in range(2 * _TOUCH_CELLS + 1):
            out |= padded[dr:dr + rows, dc:dc + cols]
    return out


_STRETCH_TOL_M = 1e-9
"""La tolerancia (m) con que un trozo de eje cae dentro de una revuelta o de un rellano (:func:`stretches_of`)."""


def stretches_of(stations: Sequence[float] | np.ndarray, *, switchbacks: Sequence[tuple[float, float]], landings: Sequence[tuple[float, float]]
                 ) -> tuple[str | None, ...]:
    """Los tramos con nombre (``RampPath.stretches``; spec 032, T18) de las estaciones de abscisas ``stations`` (crecientes, repetidas donde el ancho
    cambia de golpe): el de cada una es el del **trozo de eje que empieza en ella**, ``switchback`` si cae entero (a :data:`_STRETCH_TOL_M`) en una de
    las revueltas ``switchbacks`` y si no ``landing`` si cae en uno de los rellanos ``landings`` (``(desde, hasta)`` en m de abscisa), o ``None``; un
    trozo de longitud nula (una estación repetida), solo si está estrictamente dentro; la última estación, ``None``. Las capas de QGIS dibujan con ellos
    cada revuelta y cada rellano entre estaciones: donde un tramo no empieza o acaba en una estación (un rellano intermedio, las contracurvas de una
    bombilla), su línea es la de las estaciones que caen dentro."""
    s = np.asarray(stations, dtype=np.float64)
    found: list[str | None] = []
    tol = _STRETCH_TOL_M
    for k in range(len(s) - 1):
        lo, hi = float(s[k]), float(s[k + 1])
        label = None
        for name, spans in (("switchback", switchbacks), ("landing", landings)):
            if hi - lo > tol:
                inside = any(lo >= a - tol and hi <= b + tol for a, b in spans)
            else:
                inside = any(a + tol < lo < b - tol for a, b in spans)
            if inside:
                label = name
                break
        found.append(label)
    return (*found, None) if len(s) else ()


def ramp_path(band: GuideBand, *, anchor_m: float, height_m: float, turns: Sequence[object] = ()) -> RampPath:
    """El eje y la banda de una rampa por guía como fila de ``des_prl_`` (``RampPath`` del tipo ``guide``): por estación de la banda (las del eje y
    las de sus cambios de ancho, repetidas), su punto, la cota de la rasante y los dos semianchos, con la media en ``half_width_m``; el banco, el de
    la cota de arranque (``⌊(z₀ − ancla)/h⌋``); y (T18) sus tramos con nombre (:func:`stretches_of`): las revueltas ``turns`` del eje
    (``SwitchbackTurn``: de ``entry_m`` a ``exit_m``, la revuelta entera) y los rellanos de su rasante (``band.levels.landings``, también el final)."""
    axis = np.column_stack([np.asarray(band.points, dtype=np.float64), np.asarray(band.z, dtype=np.float64)])
    left = np.asarray(band.left_m, dtype=np.float64)
    right = np.asarray(band.right_m, dtype=np.float64)
    bench = int(math.floor((float(band.z[0]) - anchor_m) / height_m + 1e-9))
    stretches = stretches_of(band.stations, switchbacks=[(float(getattr(turn, "entry_m")), float(getattr(turn, "exit_m"))) for turn in turns],
                             landings=[(float(item.start_m), float(item.end_m)) for item in band.levels.landings])
    return RampPath(band.code, bench, axis, (left + right) / 2.0, "guide", left, right, stretches)


def _cross(code: str, name: str, mask: np.ndarray, owners: np.ndarray, names: Sequence[str], grid: Grid) -> None:
    """H-4: la banda ``mask`` de la rampa ``code`` (``name``) toca la de una anterior (``owners``: el número de la rampa de cada celda, desde 1)."""
    hit = _touching(mask) & (owners > 0)
    if not hit.any():
        return
    row, col = (int(value) for value in np.argwhere(hit)[0])
    x, y = grid.west + (col + 0.5) * grid.dx, grid.north - (row + 0.5) * grid.dy
    raise DesignError("des.pit_guide_ramps_cross", obj=f"Rampa «{name}»", field=pitramp_key(code, PitRampParam.GUIDE), value=name, profile=name,
                      other=names[int(owners[row, col]) - 1], x=round(x, 2), y=round(y, 2))


@dataclass(frozen=True, slots=True, eq=False)
class _Pit:
    """Lo que comparten las rampas de una corta: el perfil de banco, su tangente, los perfiles de pista, el fondo, la cresta más alta, la huella, las cotas
    de berma con su banco, las zonas sin rampa y el corte admitido."""

    bench: BenchProfile
    tan_face: float
    floor_m: float
    crest_m: float
    footprint: np.ndarray
    berms: tuple[tuple[int, float], ...]
    levels: tuple[float, ...]
    noramp: np.ndarray | None
    allowed: np.ndarray


def _pit(job: PitJob, polylines: Sequence[Polyline], surface: PitSurface) -> _Pit:
    bench = _bench_profile(job)
    feet = sorted({(line.z_m, line.bench) for line in polylines if line.kind is PolylineKind.FOOT})
    crests = [line.z_m for line in polylines if line.kind is PolylineKind.CREST]
    floor = min(level for level, _bench in feet)
    berms = tuple(dict((number, level) for level, number in feet if level > floor).items())
    noramp = None if job.noramp is None else polygons_cells(job.noramp, job.grid)
    return _Pit(bench, math.tan(math.radians(bench.face_deg)), floor, max(crests, default=floor), np.asarray(surface.enclosure, dtype=bool), berms,
                tuple(sorted({level for level, _bench in feet})), noramp, job.cut_allowed & ~job.untouchable)


def _one(job: PitJob, polylines: Sequence[Polyline], item: GuideRamp, pit: _Pit, current: np.ndarray, owners: np.ndarray, names: Sequence[str],
         budget_s: float) -> Generator[Progress, None, GuidedRamp]:
    grid = job.grid
    ramp = item.ramp
    values = guide_values(ramp)
    road = {profile.code: profile for profile in job.road_profiles}[ramp.road_profile]
    half = road_profiles.derived(road).half_width_m
    widen = values.mode == "widen"  # DIFF-032f: en «ampliar», la guía dentro del corte admitido; en «dentro», de la corta sin rampa
    guide = read_guide(item.layer, values.guide.feature, grid, pit.allowed if widen else pit.footprint, ramp=ramp.name, code=ramp.code,
                       layer_name=item.layer_name, levels=values.levels, floor_m=pit.floor_m, crest_m=pit.crest_m, region="cut" if widen else "pit")
    face = general_face_of(polylines, values.mode, guide.points)
    vertices = () if values.switchbacks is None else values.switchbacks.vertices
    provisional = None
    if values.landings:
        start = (float(guide.points[0][0]), float(guide.points[0][1]))
        line = level_line(guide.start_m, guide.top_m, ramp.gradient_pct, landings=values.landings, ramp=ramp.name, code=ramp.code, place=lambda s: start)
        provisional = lambda s: line.at(s, curves=False)  # noqa: E731 - la rasante provisional del asiento, con sus rellanos
    seated: Seat = yield from _paced(seat_steps(
        guide, face, gradient_pct=ramp.gradient_pct, deviation_m=values.deviation_m, margin_m=values.margin_m, half_width_m=half, mode=values.mode,
        station_m=road.station_step_m, levels=provisional, switchbacks=vertices, budget_s=budget_s), Progress(PHASE, 0, 1, SEAT_STEP.format(name=ramp.name)))
    seated = yield from _paced(smooth_steps(
        guide, seated, road, gradient_pct=ramp.gradient_pct, deviation_m=values.deviation_m, margin_m=values.margin_m, levels=provisional,
        switchbacks=vertices, budget_s=budget_s), Progress(PHASE, 0, 1, SEAT_STEP.format(name=ramp.name)))  # DIFF-032d: donde Rmín no cabe
    yield Progress(PHASE, 0, 1, f"Asentada la rampa por guía «{ramp.name}»")
    curved = fit_curves(guide, seated, road, margin_m=values.margin_m, layer=item.layer_name, switchbacks=vertices)
    turns = () if values.switchbacks is None else switchback_turns(guide, curved, road, values.switchbacks, half_width_m=half)
    axis = guide_axis(guide, curved, road, gradient_pct=ramp.gradient_pct, landings=values.landings, final_landing=values.final_landing,
                      kv_m=values.kv_m, turns=turns)
    if turns:
        check_switchbacks(axis, grid_face(current, grid), berm_levels_m=pit.levels, tolerance_m=grid.dx / 2.0, limit=_limit(pit.allowed, grid),
                          behind=behind_switchbacks(guide, seated, vertices))  # DIFF-032e: la isla de una revuelta detrás de la cara, en la roca
    band = band_of(axis, half_width_m=half, rocks=seated.rocks, turnouts=values.turnouts, final_landing=values.final_landing)
    cells = band_cells(band, grid)
    mask = _mask(cells, grid.shape)
    _cross(ramp.code, ramp.name, mask, owners, names, grid)
    yield Progress(PHASE, 0, 1, f"Eje y banda de la rampa por guía «{ramp.name}»")
    bench = pit.bench
    inserted: Inserted = yield from pipeline.forward(insert_steps(
        current, grid, cells.level, rows=cells.rows, cols=cells.cols, mode=values.mode, height_m=bench.height_m, tan_face=pit.tan_face,
        berm_m=bench.berm_m, anchor_m=bench.anchor_m, rings=cells.rings, terrain=job.start, hollow=cells.hollow, hump_m=values.hump_m, name=ramp.name,
        budget_s=budget_s))
    yield Progress(PHASE, 0, 1, CHECK_STEP.format(name=ramp.name))
    found = check(band, cells, inserted, grid, start=current, terrain=job.start, tolerance_m=FILL_TOLERANCE_M, berm_m=bench.berm_m, berms=pit.berms,
                  cut_allowed=job.cut_allowed, untouchable=job.untouchable, noramp=pit.noramp)
    yield Progress(PHASE, 0, 1, FIGURES_STEP.format(name=ramp.name))
    numbers = yield from _paced(figures_steps(job.code, axis, band, inserted, grid, deviation_m=seated.deviation_m, start=current, terrain=job.start,
                                              anchor_m=bench.anchor_m, height_m=bench.height_m, budget_s=budget_s),
                                Progress(PHASE, 0, 1, FIGURES_STEP.format(name=ramp.name)))  # el terraplén de las cifras, todo (RF-032-20); la tolerancia, solo en el hallazgo
    owners[mask & (owners == 0)] = len(names) + 1
    return GuidedRamp(ramp.code, ramp.name, values.mode, guide, seated, axis, band, cells, inserted, found, numbers,
                      ramp_path(band, anchor_m=bench.anchor_m, height_m=bench.height_m, turns=axis.turns))


def _paced[T](work: Generator[None, None, T], step: Progress) -> Generator[Progress, None, T]:
    """Lleva ``work`` (un cálculo que cede el hilo con ``yield`` y devuelve su resultado) cediendo ``step`` en cada pausa; cerrar el generador lo
    cierra."""
    with closing(work):
        while True:
            try:
                next(work)
            except StopIteration as done:
                return done.value
            yield step


def _with(job: PitJob, before: PitSurface, values: np.ndarray, step: Progress) -> Generator[Progress, None, PitSurface]:
    """La superficie de la corta ``before`` con ``values`` (la rejilla entera con las rampas): su recinto, sus celdas de corte, su volumen y su reparto por
    bancos, de nuevo, como ``pit_surface``; lo que no cambia, igual. Cede ``step`` antes del reparto por bancos (T34: en la rejilla del volumen
    esperado, cada mitad es de unos 0,1 s)."""
    grid = job.grid
    surface = np.array(values, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        changed = ~((surface == before.surface) | (np.isnan(surface) & np.isnan(before.surface)))
        cut_cells = surface < job.start
    enclosure = np.asarray(before.enclosure, dtype=bool) | changed
    stepped = np.where(enclosure, np.where(changed, surface, before.stepped), np.nan)
    rows = np.where(cut_cells, job.start - surface, 0.0)
    cut_m3 = math.fsum(rows.sum(axis=1).tolist()) * grid.cell_area
    yield step
    levels, by_bench = bench_volumes(job.start, surface, grid.cell_area, job.anchor_m, job.height_m)
    return PitSurface(surface, stepped, enclosure, np.array(before.blocked, dtype=bool), cut_cells, cut_m3, levels, by_bench, before.triangles, before.points)


def ramp_of(step: Progress) -> tuple[int, int, str] | None:
    """La rampa que empieza en el paso ``step`` de :func:`guide_steps` (spec 032, T16; RF-032-25: el avance **por rampa** de la barra de estado): su número (desde 1), cuántas
    hay y su nombre; ``None`` si ``step`` no es el que empieza una rampa (los de dentro de una rampa, los de otras fases y el último)."""
    head, tail = RAMP_STEP.split("{name}")
    message = step.message
    if step.phase != PHASE or step.done >= step.total or not message.startswith(head) or not message.endswith(tail) or len(message) < len(head) + len(tail):
        return None
    return step.done + 1, step.total, message[len(head):len(message) - len(tail)]


def guide_steps(job: PitJob, polylines: Sequence[Polyline], surface: PitSurface, *, budget_s: float = STEP_BUDGET_S
                ) -> Generator[Progress, None, GuidedPit]:
    """Las rampas por guía de ``job`` (``PitJob.guides``) en la corta de polilíneas ``polylines`` y superficie ``surface`` (la de la 018, con sus
    espirales y zig-zags), por pasos (el método, en el módulo): devuelve el :class:`GuidedPit`. Sin rampas por guía, la misma superficie. Los rechazos
    (``DesignError``) salen al avanzar, con la rampa, el campo y el lugar; cerrar el generador a mitad no deja nada."""
    if not job.guides:
        return GuidedPit(surface, surface, ())
    pit = _pit(job, polylines, surface)
    current = np.asarray(surface.surface, dtype=np.float64)
    owners = np.zeros(job.grid.shape, dtype=np.int64)
    done: list[GuidedRamp] = []
    count = len(job.guides)
    for index, item in enumerate(job.guides):
        yield Progress(PHASE, index, count, RAMP_STEP.format(name=item.ramp.name))
        guided = yield from _one(job, polylines, item, pit, current, owners, [ramp.name for ramp in done], budget_s)
        done.append(guided)
        current = np.asarray(guided.inserted.surface, dtype=np.float64)
    found = yield from _with(job, surface, current, Progress(PHASE, count, count, SURFACE_STEP))
    yield Progress(PHASE, count, count, "Rampas por guía insertadas")
    return GuidedPit(found, surface, tuple(done))
