# SPDX-License-Identifier: GPL-3.0-or-later
"""HITO H1 de la rampa de la corta por guía (spec 032, T13b; HU-032-1 a 4; RF-032-03 a 06, 09 a 11, 13, 14, 16, 17, 19 y 20; CE-032-01 a
05; plan 032 §7.1 y §7.5).

**CE-032-01 a 05 de principio a fin, sin Blender y con el motor real**, antes de la fase B (si un error del núcleo llegara a Blender, no se
sabría dónde buscar). Cada CE en **una sola pasada**: la guía como capa de entidades → ``pit_guide.read_guide`` (comprobada contra la huella
de la corta) → la cara general (``pit_guide_axis.general_face`` con las polilíneas de pie o de cresta) → ``seat`` → ``fit_curves`` → las
revueltas (``switchback_turns``) → ``guide_axis`` → ``band_of`` y ``band_cells`` → ``pit_guide_insert.insert`` (con el anillo y el lado del
hueco) → ``pit_guide_report.check`` → ``figures``; y lo que la spec pide en cada CE, frente al oráculo a mano
(``tests/support/pit_guide_hand.py``, independiente del producto) con las tolerancias del CE. Las piezas sueltas, con sus variantes y sus
celdas de 1, 0,5 y 0,25 m, están en ``tests/referencia/des/test_ref_pit_guide.py``: aquí no se repiten, se encadenan.

Todo en coordenadas absolutas a 4,4 Mm al norte (:data:`ORIGIN`; ADR-0005) y en celdas de 0,5 m (CE-032-04, de 1 m: el límite del CE):

- **CE-032-01** (y 02): la corta de seis bancos sale **de la 018** (``pit_bench.ascend`` desde el fondo del caso y ``pit_surface.rasterize``):
  sus pies y su coronación dan la cara general y su superficie, la corta sin rampa (a ≤ 0,2 mm del escalón exacto con un arco de 10⁻⁵ m;
  HIPÓTESIS de prueba, D-14 de la 018: con el de 1 mm, cada desfase se abre ~0,85 mm y la cara general se aparta 1,8 cm en la coronación,
  más que el milímetro del CE). La huella, su recinto.
- **CE-032-03 a 05**: la pared recta del oráculo (``StraightWall``); su cara general, con el pie y la cresta de su banco como anillos
  (la de un banco es la pared misma); la huella, toda la ventana (la pared es un trozo de una corta mayor: la guía de CE-032-03 va a 7 m
  del pie, detrás de la cresta). La revuelta y la bombilla, y la guía de CE-032-04 sobre la berma llana, se asientan en la propia guía
  (como en la referencia: la revuelta no depende del asiento y la berma llana no tiene curva de nivel).

Paso «hito» (P-16): la corta de la 018 con un arco de 10⁻⁵ m, la cara general en la rejilla y la inserción continua del oráculo pasan de 1 s.
"""

from __future__ import annotations

import math
import sys
import unittest
from dataclasses import dataclass
from fractions import Fraction
from functools import cache

import numpy as np

from tests.referencia.des.test_ref_pit_guide import engine_profile
from tests.support import pit_data as pd
from tests.support import pit_guide_cells as cells
from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender

grid_mod = import_geoblender("gis.grid")
vector = import_geoblender("gis.vector")
messages = import_geoblender("design.messages")
model = import_geoblender("design.model")
pit_model = import_geoblender("design.pit_model")
pit_bench = import_geoblender("design.pit_bench")
pit_surface = import_geoblender("design.pit_surface")
pit_guide = import_geoblender("design.pit_guide")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
axis_mod = import_geoblender("design.pit_guide_axis")
insert_mod = import_geoblender("design.pit_guide_insert")
report = import_geoblender("design.pit_guide_report")

ORIGIN = np.array([700000.0, 4400000.0])
"""El origen absoluto de los casos (m; un UTM inventado, 4,4 Mm al norte): los marcos locales del oráculo se desplazan aquí."""
DX = 0.5
"""El lado de las celdas de los casos (m)."""
MM = 1e-3
"""La tolerancia de las cotas y los puntos del eje frente a los de a mano (CE-032-01 a 03)."""
REL = 1e-3
"""La de los volúmenes y las áreas frente a los analíticos (CE-032-03 a 05): ≤ 0,1 %."""
ARC_M = 1e-5
"""El arco del desfase de la 018 con que se construye la corta de CE-032-01 (HIPÓTESIS de prueba)."""
H, TAN, B, FLOOR, HALF = hand.HEIGHT_M, hand.TAN_FACE, hand.BERM_M, hand.FLOOR_Z_M, hand.WIDTH_M / 2
GRADIENT_PCT = float(hand.GRADIENT) * 100.0
LAYER = "guias_rampa"
PIT = "PIT-001"
REPORT: list[str] = []


def tearDownModule() -> None:
    """El informe corto del H1 (a la salida de errores)."""
    print("\nINFORME H1 (spec 032, T13b):\n  " + "\n  ".join(REPORT), file=sys.stderr)


def absolute(points: object) -> np.ndarray:
    return np.asarray(points, dtype=np.float64) + ORIGIN


def local(points: object) -> np.ndarray:
    return np.asarray(points, dtype=np.float64) - ORIGIN


def grid_of(west: float, north: float, width: float, height: float, dx: float = DX) -> object:
    """La rejilla de ``width`` × ``height`` m con la esquina noroeste en ``(west, north)`` locales."""
    return grid_mod.Grid(ORIGIN[0] + west, ORIGIN[1] + north, dx, dx, int(round(width / dx)), int(round(height / dx)))


def centers(grid: object) -> np.ndarray:
    xx, yy = grid.centers()
    return np.stack([xx, yy], axis=-1)


def read(points: object, grid: object, footprint: np.ndarray, *, code: str, start: float | None, top: float, crest: float) -> object:
    """La guía ``points`` (locales) escrita como la única línea de una capa de entidades y leída con ``read_guide``."""
    line = absolute(points)
    layer = vector.FeatureLayer("line", (1,), (((line,),),), (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": ("guía",)})
    found = pit_guide.read_guide(layer, "guía", grid, footprint, ramp=code.upper(), code=code, layer_name=LAYER,
                                 levels=pit_ramp_def.GuideLevels(start, top), floor_m=FLOOR, crest_m=crest)
    np.testing.assert_array_equal(layer.parts[0][0][0], line)
    return found


def on_the_guide(guide: object, rocks: tuple[str, ...]) -> object:
    """El asiento en la propia guía (como en la referencia, sin cara): sus estaciones de la 017, cada vértice incluido."""
    road_axis = import_geoblender("design.road_axis")
    points = np.asarray(guide.points)
    legs = np.hypot(*np.diff(points, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(legs)])
    sigma = np.union1d(np.asarray(road_axis.stations_for(float(cum[-1]), hand.STATION_M)), cum[1:-1])
    leg = np.clip(np.searchsorted(cum, sigma, side="right") - 1, 0, len(legs) - 1)
    line = points[leg] + ((sigma - cum[leg]) / legs[leg])[:, None] * (points[leg + 1] - points[leg])
    line[-1] = points[-1]
    return axis_mod.Seat(sigma, line, np.zeros_like(line), line, line, line, np.zeros(len(sigma)), sigma.copy(),
                         np.full(len(sigma), guide.start_m), 1, rocks[0], "widen", rocks)


def wall_face() -> object:
    """La cara general de :class:`hand.StraightWall` de un banco con su pie (400 m, ``y = 0``) y su cresta (410 m, ``y = h/tan α``) como
    anillos rectangulares absolutos muy largos: entre los dos, ``400 + tan α·y``, la pared misma."""
    crest = H / TAN
    foot = absolute([(-2000.0, -2000.0), (2000.0, -2000.0), (2000.0, 0.0), (-2000.0, 0.0)])
    top = absolute([(-2000.0 - crest, -2000.0 - crest), (2000.0 + crest, -2000.0 - crest), (2000.0 + crest, crest), (-2000.0 - crest, crest)])
    return axis_mod.general_face([(FLOOR, foot), (FLOOR + H, top)])


def inserted(base: np.ndarray, grid: object, found_cells: object, *, mode: str, terrain: np.ndarray) -> object:
    return insert_mod.insert(base, grid, found_cells.level, rows=found_cells.rows, cols=found_cells.cols, mode=mode, height_m=H,
                             tan_face=TAN, berm_m=B, anchor_m=FLOOR, rings=found_cells.rings, terrain=terrain, hollow=found_cells.hollow)


def figures_of(axis: object, band: object, found: object, grid: object, *, deviation_m: float, start: np.ndarray,
               terrain: np.ndarray) -> object:
    return report.figures(PIT, axis, band, found, grid, deviation_m=deviation_m, start=start, terrain=terrain, anchor_m=FLOOR, height_m=H)


def changed_faces_ok(found: object, base: np.ndarray, dx: float = DX) -> bool:
    """Ninguna cara de lo que cambia pasa de α (salvo redondeo) y fuera de la ventana nada cambia."""
    outside = np.ones(base.shape, dtype=bool)
    outside[found.rows, found.cols] = False
    steep = cells.steepest(found.surface, dx, found.surface != base)
    return steep <= TAN * (1.0 + 1e-12) and bool(np.array_equal(found.surface[outside], base[outside]))


# --- CE-032-01 y 02: la corta de la 018 ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class Pit018:
    """La corta de CE-032-01 calculada por la 018: rejilla, superficie sin rampa, terreno, huella, cara general de «ampliar» y polilíneas."""

    grid: object
    surface: np.ndarray
    terrain: np.ndarray
    footprint: np.ndarray
    face: object
    benches: object
    crest_m: float


@cache
def pit_018() -> Pit018:
    """El fondo de CE-032-01 (a 400 m) por ``pit_bench.ascend`` con el perfil de los casos (10 m, 60°, 5 m) hasta el terreno llano a 460 m,
    su superficie por ``pit_surface.rasterize`` y su cara general de «ampliar» con sus pies y su coronación."""
    grid = grid_of(-90.0, 190.0, 280.0, 280.0)
    terrain = np.full((grid.nrows, grid.ncols), FLOOR + hand.BENCHES * H)
    job = pit_model.PitJob(
        request=pit_model.PitRequest(name="Corta 1", fields=pit_model.LayerFields(layer="gis_fea_fondos", name_field="nombre"), mode="up",
                                     start="terreno", level_field="cota_m"),
        code=PIT, grid=grid, start=terrain, cut_allowed=np.ones(grid.shape, bool), fill_allowed=np.zeros(grid.shape, bool),
        untouchable=np.zeros(grid.shape, bool), sources=(pit_model.PitSource("fondo", absolute(hand.CE01_FLOOR), FLOOR),),
        params=pit_model.PitParams(arc_tol_m=ARC_M, simplify_m=ARC_M / 10.0),
        profile=model.BenchProfile("banco_10_60_5", "BANCO_10_60_5", H, hand.FACE_DEG, B, FLOOR))
    benches = pit_bench.ascend(job)
    raster = pit_surface.rasterize(job, benches, crs=pd.CRS, vertical=pd.VERTICAL)
    feet = sorted((float(item.vertices[0, 2]), np.asarray(item.vertices[:, :2])) for item in benches.polylines if item.kind.value == "foot")
    (crown,) = [(float(item.vertices[0, 2]), np.asarray(item.vertices[:, :2])) for item in benches.polylines
                if item.kind.value == "crest" and item.bench == benches.count - 1]
    return Pit018(grid, np.asarray(raster.surface, dtype=np.float64), terrain, np.asarray(raster.enclosure, dtype=bool),
                  axis_mod.general_face([*feet, crown]), benches, crown[0])


def ce01_seat(points: object, pit: Pit018) -> object:
    guide = read(points, pit.grid, pit.footprint, code="ce_032_01", start=None, top=hand.CE01_TOP_Z_M, crest=pit.crest_m)
    return guide, axis_mod.seat(guide, pit.face, gradient_pct=GRADIENT_PCT, deviation_m=hand.CE01_DEVIATION_M, margin_m=hand.MARGIN_M,
                                half_width_m=HALF, mode="widen", station_m=hand.STATION_M)


@dataclass(frozen=True, eq=False)
class Ce01:
    guide: object
    seat: object
    curved: object
    axis: object
    band: object
    cells: object
    inserted: object
    findings: tuple[object, ...]
    figures: object


@cache
def ce01() -> Ce01:
    """CE-032-01 de principio a fin: rampa al 10 % del fondo (400 m) a la cresta del banco 4 (440 m), «ampliar», W = 8 m, margen 0,5 m,
    desvío 10 m, estaciones cada 5 m, en la corta de la 018."""
    pit = pit_018()
    guide, seat = ce01_seat(hand.CE01_GUIDE, pit)
    profile = engine_profile()
    curved = axis_mod.fit_curves(guide, seat, profile, margin_m=hand.MARGIN_M, layer=LAYER)
    axis = axis_mod.guide_axis(guide, curved, profile, gradient_pct=GRADIENT_PCT)
    band = axis_mod.band_of(axis, half_width_m=HALF, rocks=seat.rocks)
    found_cells = axis_mod.band_cells(band, pit.grid)
    found = inserted(pit.surface, pit.grid, found_cells, mode="widen", terrain=pit.terrain)
    berms = tuple((bench, FLOOR + bench * H) for bench in range(1, hand.BENCHES))
    findings = report.check(band, found_cells, found, pit.grid, start=pit.surface, terrain=pit.terrain, tolerance_m=hand.CE04_TOLERANCE_M,
                            berm_m=B, berms=berms, cut_allowed=np.ones(pit.grid.shape, bool), untouchable=np.zeros(pit.grid.shape, bool))
    values = figures_of(axis, band, found, pit.grid, deviation_m=seat.deviation_m, start=pit.surface, terrain=pit.terrain)
    return Ce01(guide, seat, curved, axis, band, found_cells, found, findings, values)


# --- CE-032-03: la revuelta, la bombilla y el rellano con el apartadero ---------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class Run:
    """Una rampa de principio a fin en una pared: guía, asiento, eje, banda, celdas, inserción, hallazgos, cifras, rejilla y superficies."""

    guide: object
    seat: object
    axis: object
    band: object
    cells: object
    inserted: object
    findings: tuple[object, ...]
    figures: object
    grid: object
    start: np.ndarray
    terrain: np.ndarray


def wall_run(wall: object, points: object, *, start: float, top: float, grid: object, mode: str, seat_on_face: bool, rocks: tuple[str, ...] = (),
             landings: tuple[object, ...] = (), turnouts: tuple[object, ...] = (), switchbacks: object = None, margin_m: float = hand.MARGIN_M,
             deviation_m: float = 3.0, cut_allowed: np.ndarray | None = None) -> Run:
    """Una rampa de principio a fin en la pared ``wall`` (la huella, toda la rejilla)."""
    surface = wall.surface(local(centers(grid)))
    terrain = np.full(grid.shape, wall.terrain_z)
    crest = getattr(wall, "crest_m", wall.terrain_z)
    guide = read(points, grid, np.ones(grid.shape, dtype=bool), code="ce_032_0x", start=start, top=top, crest=crest)
    vertices = () if switchbacks is None else switchbacks.vertices
    if seat_on_face:
        provisional = axis_mod.level_line(guide.start_m, guide.top_m, GRADIENT_PCT, landings=landings, ramp=guide.ramp, code=guide.code,
                                          place=lambda s: (0.0, 0.0))
        seat = axis_mod.seat(guide, wall_face(), gradient_pct=GRADIENT_PCT, deviation_m=deviation_m, margin_m=margin_m, half_width_m=HALF,
                             mode=mode, station_m=hand.STATION_M, levels=provisional.at if landings else None)
    else:
        seat = on_the_guide(guide, rocks)
    profile = engine_profile()
    curved = axis_mod.fit_curves(guide, seat, profile, margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=vertices)
    turns = () if switchbacks is None else axis_mod.switchback_turns(guide, curved, profile, switchbacks, half_width_m=HALF)
    axis = axis_mod.guide_axis(guide, curved, profile, gradient_pct=GRADIENT_PCT, landings=landings, turns=turns)
    band = axis_mod.band_of(axis, half_width_m=HALF, rocks=seat.rocks, turnouts=turnouts)
    found_cells = axis_mod.band_cells(band, grid)
    found = inserted(surface, grid, found_cells, mode=mode, terrain=terrain)
    berms = tuple((bench, FLOOR + bench * H) for bench in range(1, wall.benches))
    findings = report.check(band, found_cells, found, grid, start=surface, terrain=terrain, tolerance_m=hand.CE04_TOLERANCE_M, berm_m=B,
                            berms=berms, cut_allowed=cut_allowed)
    values = figures_of(axis, band, found, grid, deviation_m=seat.deviation_m, start=surface, terrain=terrain)
    return Run(guide, seat, axis, band, found_cells, found, findings, values, grid, surface, terrain)


@cache
def ce03_switchback() -> Run:
    """La revuelta en rellano de CE-032-03: giro de 150° a la izquierda en ``(100, 12)``, tramos de 100 m, Ri = 10 m, Δ = 2 m, sobre la
    berma ancha de 410 m de la pared de dos bancos; rasante al 10 % que entra en ella a 410 m y sube a 414 m."""
    sb = hand.ce03_switchback()
    start = hand.CE03_SWITCHBACK_Z_M - float(hand.GRADIENT) * (100.0 - sb.tangent_m)
    return wall_run(hand.CE03_WALL, (hand.CE03_BEFORE, hand.CE03_VERTEX, hand.CE03_AFTER), start=start, top=414.0,
                    grid=grid_of(-20.0, 80.0, 140.0, 100.0), mode="widen", seat_on_face=False, rocks=("right", "left"),
                    switchbacks=pit_ramp_def.Switchbacks((2,), hand.CE03_INNER_M, hand.CE03_WIDENING_M, 0.0))


@cache
def ce03_bulb() -> Run:
    """La revuelta en bombilla de CE-032-03 (T29): giro de 175° a la izquierda en ``(150, 20)``, tramos de 150 m, en rellano."""
    sb = hand.ce03_bulb()
    start = hand.CE03_SWITCHBACK_Z_M - float(hand.GRADIENT) * (150.0 - sb.tangent_m + sb.reverse_m)
    return wall_run(hand.CE03_WALL, (hand.CE03_BULB_BEFORE, hand.CE03_BULB_VERTEX, hand.CE03_BULB_AFTER), start=start, top=414.0,
                    grid=grid_of(-20.0, 70.0, 200.0, 70.0), mode="widen", seat_on_face=False, rocks=("left", "right"),
                    switchbacks=pit_ramp_def.Switchbacks((2,), hand.CE03_INNER_M, hand.CE03_WIDENING_M, 0.0))


LANDING_START_M = float(hand.CE03_GRADE.crossings([Fraction(405)])[0])
"""Donde empieza el rellano de 405 m de CE-032-03 (50 m de eje)."""


@cache
def ce03_landing(turnout: bool) -> Run:
    """El rellano de 20 m a 405 m de CE-032-03 (y, si se pide, el apartadero de 15 × 4 m 2,5 m después de su comienzo): en la pared de un
    banco, una guía recta hacia el este a 7 m del pie, de 400 a 409 m al 10 %, «ampliar», margen 0,5 m, desvío 3 m."""
    turnouts = (pit_ramp_def.Turnout(hand.CE03_TURNOUT_LENGTH_M, hand.CE03_TURNOUT_WIDTH_M,
                                     station=LANDING_START_M + hand.CE03_TURNOUT_FROM_M),) if turnout else ()
    return wall_run(hand.CE03_BENCH_WALL, ((0.0, 7.0), (130.0, 7.0)), start=FLOOR, top=409.0, grid=grid_of(-20.0, 40.0, 170.0, 60.0),
                    mode="widen", seat_on_face=True, landings=(pit_ramp_def.Landing(20.0, level=405.0),), turnouts=turnouts)


# --- CE-032-04 y 05 -----------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Level:
    """Una superficie llana a ``z`` (la berma de CE-032-04 o el terreno a 410 m) de una corta cuya cresta más alta está a ``crest_m``."""

    z: float
    crest_m: float
    benches: int = 1

    @property
    def terrain_z(self) -> float:
        return self.z

    def surface(self, points: np.ndarray) -> np.ndarray:
        return np.full(np.asarray(points).shape[:-1], self.z)


def ce04(ground_m: float, cut_allowed: np.ndarray | None = None) -> Run:
    """CE-032-04: la guía recta de ``(0, 0)`` a ``(60, 0)``, de 400 a 406 m al 10 %, roca al norte, «ampliar», en celdas de 1 m, sobre una
    superficie llana a ``ground_m`` (la corta sin rampa y el terreno de partida)."""
    grid = grid_of(-20.0, 20.0, 100.0, 40.0, dx=1.0)
    top = FLOOR + float(hand.GRADIENT) * hand.CE04_LENGTH_M
    return wall_run(Level(ground_m, FLOOR + H), ((0.0, 0.0), (hand.CE04_LENGTH_M, 0.0)), start=FLOOR, top=top, grid=grid,
                    mode="widen", seat_on_face=False, rocks=("left",), cut_allowed=cut_allowed)


@cache
def ce05() -> Run:
    """CE-032-05: «dentro» en la pared de un banco (terreno a 410 m), guía recta hacia el este por el pie, de 400 a 408 m al 10 % (80 m de
    eje: la guía mide ``80/q`` más 1 mm), margen 0,5 m hacia el hueco, desvío 5 m."""
    return wall_run(hand.CE03_BENCH_WALL, ((0.0, 0.0), ((80.0 + 1e-3) / hand.DRIFT_Q, 0.0)), start=FLOOR, top=408.0,
                    grid=grid_of(-30.0, 20.0, 150.0, 50.0), mode="inside", seat_on_face=True, margin_m=hand.CE05_MARGIN_M, deviation_m=5.0)


def largest(a: np.ndarray, b: np.ndarray) -> float:
    d = np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    return float(np.max(np.abs(d) if d.ndim == 1 else np.hypot(d[:, 0], d[:, 1])))


def kinds(findings: tuple[object, ...]) -> list[str]:
    return [item.kind.value for item in findings]


# --- Las pruebas ----------------------------------------------------------------------------------------------------------------------


class Ce01EndToEndTest(unittest.TestCase):
    """CE-032-01 de principio a fin en la corta de la 018."""

    def test_the_018_pit_is_the_hand_one(self) -> None:
        """RF-032-04 (DIFF-032c), CE-032-01: la corta de la 018 (seis bancos, salida a superficie, fiable) es la del oráculo: su superficie,
        el escalón exacto a ≤ 1 mm en cada celda, y la cara general de sus pies, la de a mano a ≤ 1 mm."""
        pit = pit_018()
        self.assertEqual((pit.benches.count, pit.benches.reliable), (hand.BENCHES, True))
        points = local(centers(pit.grid))
        by_hand = hand.ce01_pit()
        surface = float(np.max(np.abs(pit.surface - by_hand.surface(points))))
        face = float(np.max(np.abs(pit.face(centers(pit.grid)) - hand.ce01_general(points))))
        REPORT.append(f"CE-032-01: corta de la 018 (arco {ARC_M:g} m): superficie a {surface * 1000:.3f} mm del escalón exacto, cara general a "
                      f"{face * 1000:.3f} mm de la de a mano")
        self.assertLess(surface, MM)
        self.assertLess(face, MM)

    def test_axis_berms_faces_and_figures(self) -> None:
        """RF-032-03, RF-032-04, RF-032-05, RF-032-09, RF-032-10, RF-032-16, RF-032-18, RF-032-19, RF-032-20, CE-032-01: guía leída de su capa
        (nueve vértices, del fondo a 440 m) → asiento en la cara general de la 018, a ≤ 1 mm del de a mano en planta y en cota (81 estaciones,
        desvío real 9,0768 m) → curvas de la 017 sin bajar de Rmín → eje que llega a 440 m → banda → inserción «ampliar»: ninguna cara pasa
        de α, cada berma que cruza (410, 420, 430 y 440 m) entronca, fuera de la ventana nada cambia → ``check`` sin hallazgos → las cifras:
        cotas 400 y 440 m, 400 m con pendiente, la máxima del 10 %, el desvío real del asiento, ni dejado ni caballón ni terraplén,
        y el desmonte de más, el de la inserción continua del oráculo sobre el mismo eje a ≤ 0,1 % (una celda de cada nueve)."""
        case = ce01()
        by_hand = hand.ce01_seat()
        self.assertEqual((len(case.seat.s), case.seat.rock), (81, "right"))
        self.assertLess(largest(local(case.seat.axis), by_hand.axis), MM)
        self.assertLess(largest(case.seat.z, by_hand.z), MM)
        self.assertAlmostEqual(case.seat.deviation_m, by_hand.deviation_m, delta=MM)
        self.assertGreaterEqual(case.curved.min_radius_m, hand.CE01_RMIN_M)
        self.assertAlmostEqual(float(case.axis.z[0]), FLOOR, delta=1e-9)
        self.assertAlmostEqual(float(case.axis.z[-1]), hand.CE01_TOP_Z_M, delta=1e-9)
        pit = pit_018()
        found = case.inserted
        self.assertTrue(changed_faces_ok(found, pit.surface))
        levels = np.full(pit.grid.shape, np.nan)
        levels[case.cells.rows, case.cells.cols] = np.where(case.cells.inside, case.cells.level, np.nan)
        in_band = np.isfinite(levels)
        for level in (410.0, 420.0, 430.0, 440.0):
            with self.subTest(berma=level):
                berm = (np.abs(found.surface - level) <= 1e-6) & ~in_band
                joint = in_band & (np.abs(levels - level) <= float(hand.GRADIENT) * DX * math.sqrt(2.0))
                self.assertTrue(bool(joint.any()))
                whole = cells.components(berm | joint)
                joined = berm & (whole == whole[tuple(np.argwhere(joint)[0])])
                self.assertGreater(int(np.count_nonzero(joined)), 0.995 * int(berm.sum()))
        self.assertEqual(case.findings, ())
        values = case.figures.values
        self.assertEqual((values["des.pit_guide_z_start_m"], values["des.pit_guide_z_end_m"]), (FLOOR, hand.CE01_TOP_Z_M))
        self.assertAlmostEqual(values["des.pit_guide_ramp_m"], float(hand.ce01_grade().ramp_m), delta=MM)
        self.assertAlmostEqual(values["des.pit_guide_gradient_max_pct"], GRADIENT_PCT, delta=1e-6)
        self.assertAlmostEqual(values["des.pit_guide_deviation_m"], by_hand.deviation_m, delta=MM)
        self.assertEqual((values["des.pit_guide_switchbacks"], values["des.pit_guide_landings"], values["des.pit_guide_turnouts"]), (0, 0, 0))
        self.assertEqual((values["des.pit_guide_left_m3"], values["des.pit_guide_hump_m3"], values["des.pit_guide_fill_m3"]), (0.0, 0.0, 0.0))
        self.assertAlmostEqual(math.fsum(item.cut_m3 for item in case.figures.benches), values["des.pit_guide_cut_m3"],
                               delta=1e-9 * values["des.pit_guide_cut_m3"])
        engine, oracle = sampled_cut(case, pit)
        REPORT.append(f"CE-032-01: eje {values['des.pit_guide_axis_m']:.3f} m, {case.curved.curve_count} curvas (la menor de "
                      f"{case.curved.min_radius_m:.2f} m), desvío {values['des.pit_guide_deviation_m']:.4f} m; desmonte de más "
                      f"{values['des.pit_guide_cut_m3']:,.1f} m³, retranqueo {values['des.pit_guide_setback_m']:.2f} m; en la muestra, el "
                      f"motor {engine:,.1f} frente a {oracle:,.1f} m³ del oráculo continuo ({(engine / oracle - 1) * 100:+.3f} %)")
        self.assertLess(abs(engine / oracle - 1.0), REL)


def sampled_cut(case: Ce01, pit: Pit018) -> tuple[float, float]:
    """El desmonte de más del motor y el de la inserción continua del oráculo (``pit_guide_cells.continuous_insertion``, sobre las piezas
    del eje de la banda del motor —con sus curvas, que el oráculo no construye, por estaciones de la 017 y cada grado en los arcos— partidas en
    las cotas de berma) en una celda de cada nueve de la ventana, en m³ (×9 por la celda)."""
    found = case.inserted
    rows = np.arange(found.rows.start, found.rows.stop)[::3]
    cols = np.arange(found.cols.start, found.cols.stop)[::3]
    rr, cc = np.meshgrid(rows, cols, indexing="ij")
    points = local(centers(pit.grid)[rr, cc])
    keep = np.concatenate([[True], np.diff(case.band.stations) > 1e-9])
    pieces = cells.split_at_levels(hand.axis_pieces(local(case.band.points[keep]), case.band.z[keep]), [410.0, 420.0, 430.0])
    by_hand = hand.ce01_pit()
    expected = cells.continuous_insertion(points, pieces, by_hand.surface)
    base = by_hand.surface(points)
    area = 9.0 * pit.grid.cell_area
    engine = float(np.sum(pit.surface[rr, cc] - found.surface[rr, cc])) * area
    oracle = float(np.sum(base - expected)) * area
    return engine, oracle


class Ce02EndToEndTest(unittest.TestCase):
    """CE-032-02: el primer tramo de la guía de CE-032-01 desplazado hacia el hueco, en la misma corta de la 018."""

    def test_shifted_guides(self) -> None:
        """RF-032-03, RF-032-04, CE-032-02: leída de su capa, la guía desplazada 3 m da el mismo eje que sin desplazar y que el de a mano
        (≤ 1 mm en planta y en cota); desplazada 12 m, el rechazo ``des.pit_guide_deviation`` en la estación 10, (55, 6), con el desvío que
        haría falta, 15,9183 m (≤ 1 mm), y el máximo, 10 m."""
        pit = pit_018()
        _guide, base = ce01_seat(hand.ce02_guide(0.0), pit)
        _guide, moved = ce01_seat(hand.ce02_guide(hand.CE02_SHIFT_OK_M), pit)
        by_hand = hand.ce01_seat(hand.ce02_guide(hand.CE02_SHIFT_OK_M))
        for found in (base, moved):
            self.assertLess(largest(local(found.axis), by_hand.axis), MM)
            self.assertLess(largest(found.z, by_hand.z), MM)
        with self.assertRaises(messages.DesignError) as caught:
            ce01_seat(hand.ce02_guide(hand.CE02_SHIFT_FAR_M), pit)
        error = caught.exception
        self.assertEqual((error.code, error.value, error.values["station"]), ("des.pit_guide_deviation", hand.CE01_DEVIATION_M, 10))
        self.assertLess(largest(np.array([[error.values["x"], error.values["y"]]]), absolute([(55.0, 6.0)])), 0.01)
        expected = 10.5 + 5.0 * hand.GENERAL_DRIFT_Q / hand.GENERAL_SLOPE
        self.assertAlmostEqual(error.values["needed"], expected, delta=MM)
        REPORT.append(f"CE-032-02: desplazada 3 m, el eje a {largest(local(moved.axis), by_hand.axis) * 1000:.3f} mm del de a mano; 12 m, "
                      f"rechazo en la estación 10 con {error.values['needed']:.4f} m (a mano {expected:.4f})")


class Ce03EndToEndTest(unittest.TestCase):
    """CE-032-03: la revuelta en rellano (arco único y bombilla) y el rellano con el apartadero, cada uno de principio a fin.

    La revuelta y la bombilla van, como en la referencia, sobre la propia guía (la revuelta no depende del asiento): el tramo de salida sube
    de 410 a 414 m por encima de la berma ancha de 410 m, así que la inserción los deja en terraplén y ``check`` lo dice (con la berma que
    estrechan); de ellas se comprueba lo que pide el CE (la revuelta, su isla y su banda), que el terraplén de las cifras es todo lo que la
    banda sube sobre la corta sin rampa (RF-032-20: sin la tolerancia de D-8, que es la de los hallazgos, así que no es menor que el de ellos)
    y que fuera de la ventana nada cambia, no las caras junto al terraplén (en «ampliar» no se construye talud de relleno)."""

    def check_turn(self, run: Run, sb: object, straight_m: float, total_m: float, *, bulb: bool) -> None:
        (turn,) = run.axis.turns
        self.assertEqual(turn.bulb, bulb)
        self.assertGreaterEqual(turn.radius_m, engine_profile().min_radius_m)
        for name in ("radius_m", "tangent_m", "arc_m"):
            self.assertAlmostEqual(getattr(turn, name), getattr(sb, name), delta=MM, msg=name)
        self.assertLess(largest(local(np.array([turn.center])), np.array([sb.center])), MM)
        self.assertAlmostEqual(turn.level_in_m, hand.CE03_SWITCHBACK_Z_M, delta=MM)
        self.assertAlmostEqual(turn.level_out_m, hand.CE03_SWITCHBACK_Z_M, delta=MM)
        self.assertAlmostEqual(run.axis.length_m, 2 * straight_m + total_m, delta=MM)
        face = lambda p: hand.CE03_WALL.surface(local(p))  # noqa: E731 - la cara de la pared, en absolutas
        self.assertIsNone(axis_mod.check_switchbacks(run.axis, face, berm_levels_m=(400.0, 410.0, 420.0), tolerance_m=0.0))
        values = run.figures.values
        self.assertEqual((values["des.pit_guide_switchbacks"], values["des.pit_guide_landings"]), (1, 0))
        self.assertAlmostEqual(values["des.pit_guide_axis_m"], 2 * straight_m + total_m, delta=MM)
        self.assertAlmostEqual(values["des.pit_guide_z_end_m"], 414.0, delta=MM)
        fills = [item.value for item in run.findings if item.kind.value == "ramp_fill"]
        rows, cols = run.inserted.rows, run.inserted.cols
        rise = np.where(run.inserted.band, run.inserted.surface[rows, cols] - run.start[rows, cols], 0.0)
        raised = math.fsum(rise[rise > 0.0].tolist()) * run.grid.cell_area
        self.assertAlmostEqual(values["des.pit_guide_fill_m3"], raised, delta=1e-9 * max(1.0, raised))
        self.assertGreaterEqual(values["des.pit_guide_fill_m3"], math.fsum(fills) * (1.0 - 1e-9))
        outside = np.ones(run.start.shape, dtype=bool)
        outside[run.inserted.rows, run.inserted.cols] = False
        self.assertTrue(np.array_equal(run.inserted.surface[outside], run.start[outside]))

    def test_switchback(self) -> None:
        """RF-032-03, RF-032-13, RF-032-15, RF-032-19, CE-032-03: la revuelta de 150° en rellano (Ri = 10 m, Δ = 2 m, W = 8 m) leída de su capa,
        de principio a fin hasta las cifras: ``Re`` = 16 m, la tangente 59,713 m, el arco 41,888 m, el centro, las cotas de entrada y salida
        (410 m) y el eje ``2·(100 − T) + arco`` a ≤ 1 mm de los de a mano; la isla sobre la berma ancha de 410 m; la banda, ``W·2·(100 − T) +
        125π`` m² a ≤ 0,1 %; una revuelta en las cifras, sin terraplén, y la inserción sin caras de más de α."""
        sb = hand.ce03_switchback()
        run = ce03_switchback()
        self.check_turn(run, sb, 100.0 - sb.tangent_m, sb.arc_m, bulb=False)
        expected = hand.WIDTH_M * 2 * (100.0 - sb.tangent_m) + hand.switchback_band_area(sb)
        self.assertLess(abs(run.band.area_m2 / expected - 1.0), REL)
        self.assertAlmostEqual(run.figures.values["des.pit_guide_radius_min_m"], sb.radius_m, delta=MM)
        REPORT.append(f"CE-032-03 revuelta: Re {run.axis.turns[0].radius_m:.4f} m, eje {run.axis.length_m:.4f} m (a mano "
                      f"{2 * (100.0 - sb.tangent_m) + sb.arc_m:.4f}), banda {run.band.area_m2:.2f} m² (a mano {expected:.2f}), desmonte de más "
                      f"{run.figures.values['des.pit_guide_cut_m3']:,.1f} m³, hallazgos {kinds(run.findings)}")

    def test_bulb(self) -> None:
        """RF-032-03, RF-032-13, RF-032-15, RF-032-19, CE-032-03 (T29): la revuelta de 175° en rellano, en bombilla, de principio a fin: ``Re``
        = 16 m ≥ Rmín, contracurvas de 15 m, la tangente 91,702 m, el arco principal, el centro y el eje a ≤ 1 mm de los de a mano, la isla
        sobre la berma de 410 m, la banda a ≤ 0,1 % y, en las cifras, el radio mínimo el de las contracurvas."""
        sb = hand.ce03_bulb()
        run = ce03_bulb()
        self.check_turn(run, sb, 150.0 - sb.tangent_m, sb.total_m, bulb=True)
        (turn,) = run.axis.turns
        for name in ("reverse_radius_m", "reverse_rad", "reverse_m", "total_m"):
            self.assertAlmostEqual(getattr(turn, name), getattr(sb, name), delta=MM, msg=name)
        expected = hand.WIDTH_M * 2 * (150.0 - sb.tangent_m) + hand.bulb_band_area(sb)
        self.assertLess(abs(run.band.area_m2 / expected - 1.0), REL)
        self.assertAlmostEqual(run.figures.values["des.pit_guide_radius_min_m"], sb.reverse_radius_m, delta=MM)
        REPORT.append(f"CE-032-03 bombilla: Re {turn.radius_m:.4f} m, contracurvas {turn.reverse_radius_m:.4f} m, eje {run.axis.length_m:.4f} m "
                      f"(a mano {2 * (150.0 - sb.tangent_m) + sb.total_m:.4f}), banda {run.band.area_m2:.2f} m² (a mano {expected:.2f})")

    def test_landing_and_turnout(self) -> None:
        """RF-032-03, RF-032-04, RF-032-06, RF-032-14, RF-032-19, RF-032-20, CE-032-03: en la pared de un banco, leída de su capa y asentada en
        su cara general, la rampa de 400 a 409 m con el rellano de 20 m a 405 m, de principio a fin hasta las cifras, con el apartadero de 15 ×
        4 m y sin él: el rellano, 20 m, desde los 50 m de eje; la rampa, 90 m; el apartadero, del lado de la roca a 405 m con 60 m² a ≤ 0,1 %;
        un rellano y un apartadero en las cifras; y el desmonte de más de la rampa con el apartadero menos el de sin él, el del apartadero de a
        mano (351,77 m³) a ≤ 0,1 %; sin terraplén."""
        plain, wide = ce03_landing(False), ce03_landing(True)
        (landing,) = wide.axis.levels.landings
        self.assertAlmostEqual(landing.start_m, LANDING_START_M, delta=MM)
        self.assertAlmostEqual(landing.length_m, float(hand.CE03_GRADE.landings_m), delta=MM)
        (turnout,) = wide.band.turnouts
        self.assertEqual((turnout.side, turnout.level_m), ("left", 405.0))
        self.assertLess(abs(turnout.area_m2 / hand.rectangle_area(hand.CE03_TURNOUT_LENGTH_M, hand.CE03_TURNOUT_WIDTH_M) - 1.0), REL)
        values = wide.figures.values
        self.assertAlmostEqual(values["des.pit_guide_landings_m"], float(hand.CE03_GRADE.landings_m), delta=MM)
        self.assertAlmostEqual(values["des.pit_guide_ramp_m"], float(hand.CE03_GRADE.ramp_m), delta=MM)
        self.assertEqual((values["des.pit_guide_landings"], values["des.pit_guide_turnouts"], plain.figures.values["des.pit_guide_turnouts"]),
                         (1, 1, 0))
        for run in (plain, wide):
            self.assertEqual(run.figures.values["des.pit_guide_fill_m3"], 0.0)
            self.assertTrue(changed_faces_ok(run.inserted, run.start))
        cut = values["des.pit_guide_cut_m3"] - plain.figures.values["des.pit_guide_cut_m3"]
        expected = hand.ce03_turnout_cut_m3(0.1)
        REPORT.append(f"CE-032-03 rellano y apartadero: desmonte del apartadero {cut:.2f} m³ frente a {expected:.2f} a mano "
                      f"({(cut / expected - 1) * 100:+.3f} %); rampa {values['des.pit_guide_ramp_m']:.3f} m, rellano "
                      f"{values['des.pit_guide_landings_m']:.3f} m")
        self.assertLess(abs(cut / expected - 1.0), REL)


class Ce04EndToEndTest(unittest.TestCase):
    """CE-032-04: el terraplén sobre una berma llana y la banda que sale del límite, en celdas de 1 m."""

    def test_fill_and_outside(self) -> None:
        """RF-032-03, RF-032-16, RF-032-17, RF-032-20, CE-032-04: leída de su capa, la rampa recta de 60 m de 400 a 406 m sobre la berma
        llana a 400 m da **un** hallazgo en terraplén con el volumen de a mano (1.430 m³) a ≤ 0,1 % y su longitud (55 m) a ≤ una celda, y
        en las cifras todo el terraplén, sin la tolerancia (RF-032-20: ``W·g·L²/2`` = 1.440 m³ a ≤ 0,1 %), sin desmonte de más; bajo el terreno a 410 m con el corte admitido hasta x = 50 m, el rechazo
        ``des.pit_guide_band_outside`` con la longitud, el área y el volumen de banda fuera de a mano (10 m, 80 m², 360 m³) a ≤ 0,1 %."""
        pit_model_kind = pit_model.FindingKind.RAMP_FILL
        expected = hand.fill_wedge(hand.WIDTH_M, float(hand.GRADIENT), hand.CE04_LENGTH_M, hand.CE04_TOLERANCE_M)
        run = ce04(FLOOR)
        (finding,) = run.findings
        self.assertIs(finding.kind, pit_model_kind)
        self.assertLess(abs(finding.value / expected.volume_m3 - 1.0), REL)
        length = float(finding.detail.split(": ")[1].split(" m")[0].replace(",", "."))
        self.assertAlmostEqual(length, expected.length_m, delta=1.0)
        values = run.figures.values
        whole = hand.fill_wedge(hand.WIDTH_M, float(hand.GRADIENT), hand.CE04_LENGTH_M, 0.0)
        self.assertLess(abs(values["des.pit_guide_fill_m3"] / whole.volume_m3 - 1.0), REL)
        self.assertEqual((values["des.pit_guide_cut_m3"], values["des.pit_guide_left_m3"]), (0.0, 0.0))
        grid = grid_of(-20.0, 20.0, 100.0, 40.0, dx=1.0)
        allowed = local(centers(grid))[..., 0] < hand.CE04_LIMIT_M
        outside = hand.band_outside(hand.WIDTH_M, float(hand.GRADIENT), FLOOR, hand.CE04_TERRAIN_Z_M, hand.CE04_LIMIT_M, hand.CE04_LENGTH_M)
        with self.assertRaises(messages.DesignError) as caught:
            ce04(hand.CE04_TERRAIN_Z_M, cut_allowed=allowed)
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_band_outside")
        got = (error.value, error.values["area"], error.values["volume"])
        for found, want in zip(got, outside, strict=True):
            self.assertLess(abs(found / want - 1.0), REL)
        REPORT.append(f"CE-032-04: terraplén {finding.value:.2f} m³ (a mano {expected.volume_m3:.2f}) en {length:g} m; fuera del límite "
                      f"{got[0]:g} m, {got[1]:g} m², {got[2]:g} m³ (a mano {outside})")


class Ce05EndToEndTest(unittest.TestCase):
    """CE-032-05: la rampa «dentro» con el margen hacia el hueco."""

    def test_inside(self) -> None:
        """RF-032-03, RF-032-04, RF-032-11, RF-032-20, CE-032-05: leída de su capa y asentada «dentro» en la cara general de la pared (la de
        sus crestas: la pared misma) con el margen de 0,5 m hacia el hueco, de principio a fin hasta las cifras: no excava fuera de la corta
        sin rampa (0 m³, por debajo del volumen de media celda por la altura), no retranquea la coronación, deja el volumen de a mano
        (2.856,87 m³) a ≤ 0,1 %, sin terraplén ni hallazgos; la rampa, 80 m al 10 %."""
        run = ce05()
        _cut, left = hand.ce05_volumes_m3(0.1)
        values = run.figures.values
        self.assertLessEqual(values["des.pit_guide_cut_m3"], DX * DX / 2.0 * H)
        self.assertEqual((values["des.pit_guide_cut_m3"], values["des.pit_guide_setback_m"], values["des.pit_guide_fill_m3"]), (0.0, 0.0, 0.0))
        self.assertAlmostEqual(values["des.pit_guide_ramp_m"], 80.0, delta=MM)
        self.assertEqual(run.findings, ())
        REPORT.append(f"CE-032-05: desmonte {values['des.pit_guide_cut_m3']:g} m³, dejado {values['des.pit_guide_left_m3']:,.2f} m³ frente a "
                      f"{left:,.2f} a mano ({(values['des.pit_guide_left_m3'] / left - 1) * 100:+.3f} %)")
        self.assertLess(abs(values["des.pit_guide_left_m3"] / left - 1.0), REL)


if __name__ == "__main__":
    unittest.main()
