# SPDX-License-Identifier: GPL-3.0-or-later
"""Casos de referencia de la rampa de la corta por guía (spec 032, T01; HU-032-1 a 4; CE-032-01 a 05; plan 032 §7.1).

Cada clase tiene **el caso con sus cifras a mano** (del oráculo ``tests/support/pit_guide_hand.py``, independiente del producto), que
se comprueban ya, y **el cable del motor**: mientras la pieza del motor que el CE necesita no exista, la prueba comprueba ese rojo
(``ModuleNotFoundError`` del módulo, o la función que falta) en lugar de marcarse ``expectedFailure``, que la regla TST-07 y
``tools/check.py`` no dan por verde. La tarea que crea la pieza **ve fallar el cable** y lo sustituye por la comparación del motor con
estas cifras (si su tarea no completa el CE, lo pasa a la pieza que aún falte; nunca a un verde sin comparar):

| CE | Pieza | Tarea |
| --- | --- | --- |
| CE-032-01, el eje | ``design.pit_guide_axis.seat`` | T04 (hecha: compara) |
| CE-032-01, entronques y caras | ``design.pit_guide_insert.insert_steps`` | T09 (hecha: compara sobre una banda dada); T30 (hecha: de principio a fin, en la cara general) |
| CE-032-02 | ``design.pit_guide_axis.seat`` | T04 (hecha: compara) |
| CE-032-03, revuelta, rellano y apartadero | ``design.pit_guide_axis.band_of`` | T08 (hecha: compara) |
| CE-032-03, la revuelta en bombilla | ``design.pit_guide_axis.switchback_turns`` | T29 (hecha: compara) |
| CE-032-03, desmonte del apartadero | ``design.pit_guide_report.figures`` | T13 (hecha: compara de principio a fin) |
| CE-032-04 | ``design.pit_guide_report.check`` | T12 (hecha: compara; el terraplén de las cifras, T13) |
| CE-032-01 y 03, las cifras | ``design.pit_guide_report.figures`` | T13 (hecha: compara; CE-032-01 sobre la banda dada) |
| CE-032-05 | ``design.pit_guide_report.figures`` | T13 (hecha: compara de principio a fin); T30 (con el margen hacia el hueco) |

Desde la spec 0.4 (T30; DIFF-032c y DIFF-032b) el asiento de CE-032-01 y 02 es el de la **cara general** de su corta (la que une los pies de
los bancos: ``hand.ce01_general``), y el margen de «dentro» va hacia el hueco (CE-032-05, con margen).
"""

from __future__ import annotations

import math
import unittest
from fractions import Fraction

import numpy as np

from tests.support import pit_guide_cells as cells
from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender
from tests.unit.design.test_pit_guide_figures import Inside1Bench, Landing1Bench

TOL_M = 1e-9
SQRT3 = math.sqrt(3.0)
MM = 1e-3
"""La tolerancia del eje del motor frente al de a mano (RF-032-04, CE-032-01 y 02): 1 mm en planta y en cota."""


def assert_engine_missing(test: unittest.TestCase, module: str, name: str, task: str) -> None:
    """El rojo de un CE cuyo motor no existe: ``geoblender.<module>`` no se importa (``ModuleNotFoundError`` de ese mismo módulo) o no tiene
    ``name``. Cuando la ``task`` lo crea, esto falla y la tarea pone aquí la comparación del motor con el oráculo."""
    try:
        found = import_geoblender(module)
    except ModuleNotFoundError as error:
        test.assertEqual(error.name, f"geoblender.{module}", "falla otra importación, no la del motor que falta")
        return
    test.assertFalse(hasattr(found, name), f"«{module}.{name}» ya existe: la {task} sustituye este cable por la comparación del motor "
                                            "con el oráculo a mano (tests/support/pit_guide_hand.py)")


def engine_seat(guide: object = hand.CE01_GUIDE, face: object = None, *, deviation_m: float = hand.CE01_DEVIATION_M) -> object:
    """El asiento del motor (``design.pit_guide_axis.seat``) con los datos de CE-032-01: la cara general exacta de su corta (la del oráculo,
    DIFF-032c) salvo que se dé otra, rasante al 10 % de 400 a 440 m, «ampliar», W = 8 m, margen 0,5 m y estaciones cada 5 m."""
    pit_guide = import_geoblender("design.pit_guide")
    axis = import_geoblender("design.pit_guide_axis")
    points = np.array(guide, dtype=np.float64)
    points.flags.writeable = False
    found = pit_guide.Guide("CE-032-01", 1, points, tuple(range(1, len(points) + 1)), hand.FLOOR_Z_M, hand.CE01_TOP_Z_M, "ce_032_01")
    return axis.seat(found, hand.ce01_general if face is None else face, gradient_pct=float(hand.GRADIENT) * 100.0,
                     deviation_m=deviation_m, margin_m=hand.MARGIN_M, half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M)


def engine_profile() -> object:
    """El perfil de pista de prueba de CE-032-03: pd 12 %, pm 10 %, w = 5 m, R = 30 m y Rmín = 15 m."""
    road_profiles = import_geoblender("design.road_profiles")
    return road_profiles.RoadProfile("pista_rampa", "PISTA_RAMPA", 4.5, 3.0, 1.25, 2.5, 12.0, hand.STATION_M, 10.0, 30.0, hand.CE01_RMIN_M,
                                     53.0, 31.0, 48.0, "Pista de transporte")


def engine_guide(points: object, start: float, top: float) -> object:
    pit_guide = import_geoblender("design.pit_guide")
    found = np.array(points, dtype=np.float64)
    found.flags.writeable = False
    return pit_guide.Guide("CE-032-03", 1, found, tuple(range(1, len(found) + 1)), float(start), float(top), "ce_032_03")


def engine_switchback_axis(gradient_pct: float) -> object:
    """El eje del motor con la revuelta de CE-032-03 (giro de 150° a la izquierda en ``(100, 12)``, tramos de 100 m, Ri = 10 m, Δ = 2 m,
    W = 8 m) con la pendiente ``gradient_pct`` en ella: la rasante al 10 % entra en la revuelta a 410 m. El asiento es la guía misma (sin
    cara: la revuelta no depende de él)."""
    axis = import_geoblender("design.pit_guide_axis")
    road_axis = import_geoblender("design.road_axis")
    pit_ramp_def = import_geoblender("design.pit_ramp_def")
    sb = hand.ce03_switchback()
    points = np.array([hand.CE03_BEFORE, hand.CE03_VERTEX, hand.CE03_AFTER])
    guide = engine_guide(points, hand.CE03_SWITCHBACK_Z_M - float(hand.GRADIENT) * (100.0 - sb.tangent_m), 414.0)
    cum = np.array([0.0, 100.0, 200.0])
    sigma = np.union1d(np.asarray(road_axis.stations_for(200.0, hand.STATION_M)), [100.0])
    leg = np.clip(np.searchsorted(cum, sigma, side="right") - 1, 0, 1)
    line = points[leg] + ((sigma - cum[leg]) / 100.0)[:, None] * (points[leg + 1] - points[leg])
    line[-1] = points[-1]
    seat = axis.Seat(sigma, line, np.zeros_like(line), line, line, line, np.zeros(len(sigma)), sigma.copy(), np.full(len(sigma), 410.0), 1,
                     "right", "widen", ("right", "left"))
    profile = engine_profile()
    curved = axis.fit_curves(guide, seat, profile, margin_m=hand.MARGIN_M, layer="ce_032_03", switchbacks=(2,))
    turns = axis.switchback_turns(guide, curved, profile, pit_ramp_def.Switchbacks((2,), hand.CE03_INNER_M, hand.CE03_WIDENING_M,
                                                                                   gradient_pct), half_width_m=hand.WIDTH_M / 2)
    return axis.guide_axis(guide, curved, profile, gradient_pct=float(hand.GRADIENT) * 100.0, turns=turns)


def engine_bulb_axis(gradient_pct: float) -> object:
    """El eje del motor con la revuelta en bombilla de CE-032-03 (T29: giro de 175° a la izquierda en ``(150, 20)``, tramos de 150 m,
    Ri = 10 m, Δ = 2 m, W = 8 m, contracurvas de Rmín = 15 m) con la pendiente ``gradient_pct`` en el arco principal: la rasante al 10 % entra
    en él a 410 m. El asiento es la guía misma (sin cara: la revuelta no depende de él)."""
    axis = import_geoblender("design.pit_guide_axis")
    road_axis = import_geoblender("design.road_axis")
    pit_ramp_def = import_geoblender("design.pit_ramp_def")
    sb = hand.ce03_bulb()
    points = np.array([hand.CE03_BULB_BEFORE, hand.CE03_BULB_VERTEX, hand.CE03_BULB_AFTER])
    guide = engine_guide(points, hand.CE03_SWITCHBACK_Z_M - float(hand.GRADIENT) * (150.0 - sb.tangent_m + sb.reverse_m), 414.0)
    cum = np.array([0.0, 150.0, 300.0])
    sigma = np.union1d(np.asarray(road_axis.stations_for(300.0, hand.STATION_M)), [150.0])
    leg = np.clip(np.searchsorted(cum, sigma, side="right") - 1, 0, 1)
    line = points[leg] + ((sigma - cum[leg]) / 150.0)[:, None] * (points[leg + 1] - points[leg])
    line[-1] = points[-1]
    seat = axis.Seat(sigma, line, np.zeros_like(line), line, line, line, np.zeros(len(sigma)), sigma.copy(), np.full(len(sigma), 410.0), 1,
                     "left", "widen", ("left", "right"))
    profile = engine_profile()
    curved = axis.fit_curves(guide, seat, profile, margin_m=hand.MARGIN_M, layer="ce_032_03", switchbacks=(2,))
    turns = axis.switchback_turns(guide, curved, profile, pit_ramp_def.Switchbacks((2,), hand.CE03_INNER_M, hand.CE03_WIDENING_M,
                                                                                   gradient_pct), half_width_m=hand.WIDTH_M / 2)
    return axis.guide_axis(guide, curved, profile, gradient_pct=float(hand.GRADIENT) * 100.0, turns=turns)


def engine_landing_axis() -> tuple[object, tuple[str, ...]]:
    """El eje del motor del rellano de CE-032-03 y sus lados de la roca: en la pared de un banco (roca al norte), una guía recta hacia el
    este a 7 m del pie, de 400 a 409 m al 10 % con un rellano de 20 m a 405 m, «ampliar» con margen 0,5 m."""
    axis = import_geoblender("design.pit_guide_axis")
    pit_ramp_def = import_geoblender("design.pit_ramp_def")
    guide = engine_guide(((0.0, 7.0), (130.0, 7.0)), hand.FLOOR_Z_M, 409.0)
    landings = (pit_ramp_def.Landing(20.0, level=405.0),)
    provisional = axis.level_line(hand.FLOOR_Z_M, 409.0, 10.0, landings=landings, ramp="CE-032-03", code="ce_032_03",
                                  place=lambda s: (0.0, 0.0))
    seat = axis.seat(guide, hand.CE03_BENCH_WALL.surface, gradient_pct=10.0, deviation_m=3.0, margin_m=hand.MARGIN_M,
                     half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M, levels=provisional.at)
    profile = engine_profile()
    curved = axis.fit_curves(guide, seat, profile, margin_m=hand.MARGIN_M, layer="ce_032_03")
    return axis.guide_axis(guide, curved, profile, gradient_pct=10.0, landings=landings), seat.rocks


def engine_ce04(dx: float, ground_m: float) -> tuple[object, object, object, object, np.ndarray]:
    """La rampa del motor de CE-032-04, ``(banda, celdas, inserción, rejilla, superficie)``: el eje de una guía recta hacia el este de
    ``(0, 0)`` a ``(60, 0)`` (sin cara: el asiento es la guía), de 400 a 406 m al 10 %, W = 8 m, la roca al norte, su banda y sus celdas en
    una rejilla de ``dx`` (los bordes de la banda, en bordes de celda), insertada en «ampliar» en una superficie llana a ``ground_m`` (la
    corta sin rampa y el terreno de partida)."""
    axis_mod = import_geoblender("design.pit_guide_axis")
    insert = import_geoblender("design.pit_guide_insert")
    road_axis = import_geoblender("design.road_axis")
    grid_mod = import_geoblender("gis.grid")
    length = hand.CE04_LENGTH_M
    points = np.array([(0.0, 0.0), (length, 0.0)])
    guide = engine_guide(points, hand.FLOOR_Z_M, hand.FLOOR_Z_M + float(hand.GRADIENT) * length)
    sigma = np.asarray(road_axis.stations_for(length, hand.STATION_M), dtype=np.float64)
    line = np.column_stack([sigma, np.zeros_like(sigma)])
    seat = axis_mod.Seat(sigma, line, np.zeros_like(line), line, line, line, np.zeros(len(sigma)), sigma.copy(), np.full(len(sigma), 400.0), 1,
                         "left", "widen", ("left",))
    profile = engine_profile()
    curved = axis_mod.fit_curves(guide, seat, profile, margin_m=hand.MARGIN_M, layer="ce_032_04")
    band = axis_mod.band_of(axis_mod.guide_axis(guide, curved, profile, gradient_pct=float(hand.GRADIENT) * 100.0),
                            half_width_m=hand.WIDTH_M / 2, rocks=("left",))
    grid = grid_mod.Grid(-20.0, 20.0, dx, dx, int(round(100.0 / dx)), int(round(40.0 / dx)))
    cells_found = axis_mod.band_cells(band, grid)
    ground = np.full(grid.shape, ground_m)
    inserted = insert.insert(ground, grid, cells_found.level, rows=cells_found.rows, cols=cells_found.cols, mode="widen",
                             height_m=hand.HEIGHT_M, tan_face=hand.TAN_FACE, berm_m=hand.BERM_M, anchor_m=hand.FLOOR_Z_M,
                             rings=cells_found.rings, terrain=ground, hollow=cells_found.hollow)
    return band, cells_found, inserted, grid, ground


def engine_ce04_check(dx: float, ground_m: float, **masks: object) -> tuple[object, ...]:
    """Las comprobaciones del motor (``design.pit_guide_report.check``) sobre la rampa de CE-032-04 (:func:`engine_ce04`), con la tolerancia
    de D-8 y las máscaras ``masks``."""
    report = import_geoblender("design.pit_guide_report")
    band, cells_found, inserted, grid, ground = engine_ce04(dx, ground_m)
    found_masks = {name: mask(grid) for name, mask in masks.items()}
    return report.check(band, cells_found, inserted, grid, start=ground, terrain=ground, tolerance_m=hand.CE04_TOLERANCE_M,
                        berm_m=hand.BERM_M, **found_masks)


def engine_band_of(found: object, rocks: tuple[str, ...], **kwargs: object) -> object:
    axis = import_geoblender("design.pit_guide_axis")
    return axis.band_of(found, half_width_m=hand.WIDTH_M / 2, rocks=rocks, **kwargs)


def largest(a: np.ndarray, b: np.ndarray) -> float:
    """La mayor distancia (m) entre dos arrays de puntos ``(n, 2)`` o la mayor diferencia entre dos de números ``(n,)``."""
    d = np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    return float(np.max(np.abs(d) if d.ndim == 1 else np.hypot(d[:, 0], d[:, 1])))


def segments_cross(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> bool:
    def side(p: np.ndarray, q: np.ndarray, r: np.ndarray) -> float:
        return float((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]))
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


class AxisOnTheFaceTest(unittest.TestCase):
    """CE-032-01: la corta de seis bancos de 10 m, cara de 60° y berma de 5 m sobre el octógono irregular, y la guía de nueve vértices: rampa al
    10 % del fondo (400 m) a la cresta del banco 4 (440 m), «ampliar», W = 8 m, margen 0,5 m, desvío 10 m, estaciones cada 5 m, asentada en
    la **cara general** de la corta (la que une los pies de sus bancos; DIFF-032c, spec 0.4). ``stepped``, el asiento en la cara escalonada
    (el de la spec 0.3), solo para dar las bandas de las pruebas de la inserción sobre una banda dada."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pit = hand.ce01_pit()
        cls.seat = hand.ce01_seat()
        cls.stepped = hand.seat(hand.CE01_GUIDE, cls.pit.surface, hand.ce01_grade(), deviation_m=hand.CE01_DEVIATION_M)

    def test_the_018_ramps_do_not_fit(self) -> None:
        """RF-032-04, CE-032-01: el caso es uno donde la espiral y el zig-zag de la 018 no caben: el lado más largo del fondo (60 m) no da
        los ``h/g`` = 100 m de un tramo de zig-zag, y un vértice del fondo deja al eje de la espiral (a ``W/2`` del pie) un radio de 4 m,
        menor que Rmín = 15 m. El fondo es convexo y sus lados miden de 43 a 60 m."""
        ring = np.array(hand.CE01_FLOOR)
        sides = np.hypot(*(np.roll(ring, -1, axis=0) - ring).T)
        self.assertAlmostEqual(float(sides.max()), 60.0, delta=TOL_M)
        self.assertGreater(float(sides.min()), 43.0)
        self.assertLess(float(sides.max()), float(hand.HEIGHT_M / hand.GRADIENT))
        self.assertLess(hand.WIDTH_M / 2, hand.CE01_RMIN_M)

    def test_the_guide_is_valid(self) -> None:
        """RF-032-03, CE-032-01: la guía no se corta a sí misma y queda dentro de la corta (a menos de 59,6 m del fondo, la coronación)."""
        guide = np.array(hand.CE01_GUIDE)
        crossings = [(i, j) for i in range(len(guide) - 1) for j in range(i + 2, len(guide) - 1)
                     if segments_cross(guide[i], guide[i + 1], guide[j], guide[j + 1])]
        self.assertEqual(crossings, [])
        self.assertLess(float(self.pit.distance(guide).max()), 5 * hand.RUN_M + 10 / SQRT3)

    def test_axis_by_hand(self) -> None:
        """RF-032-04, CE-032-01: el eje asentado a mano en la cara general: 81 estaciones, 14 vueltas, desvío real 9,0768 m (≤ 10 m), la cota de
        cada estación la de la rasante en su abscisa (``400 + 0,1·s`` hasta 440 m), la cota tope a 400 m de eje y el eje entero de 415,668 m
        (lo que pasa de 400 m, a 440 m)."""
        seat = self.seat
        self.assertEqual((len(seat.s), seat.iterations), (81, 14))
        self.assertAlmostEqual(seat.deviation_m, 9.0768, delta=1e-4)
        self.assertAlmostEqual(seat.length_m, 415.668, delta=1e-3)
        self.assertLess(float(np.max(np.abs(seat.z - np.minimum(400.0 + 0.1 * seat.s, 440.0)))), TOL_M)
        self.assertEqual(hand.ce01_grade().crossings([Fraction(440)]), (400,))

    def test_band_edge_on_the_contour_and_band_in_cut(self) -> None:
        """RF-032-04 (DIFF-032a y DIFF-032c), CE-032-01: en cada estación, la curva de nivel de la cara general a la cota de la rasante (en
        todas: también en las bermas), el borde del lado del hueco a 0,5 m de ella hacia la roca y toda la banda (los dos bordes y el eje) en
        desmonte frente a la corta escalonada sin rampa: ``S ≥ z``."""
        seat = self.seat
        self.assertLess(float(np.max(np.abs(hand.ce01_general(seat.contour) - seat.z))), 1e-8)
        self.assertLess(float(np.max(np.abs(np.hypot(*(seat.edge - seat.contour).T) - hand.MARGIN_M))), TOL_M)
        rock_edge = seat.axis + hand.WIDTH_M / 2 * seat.normal
        for points in (seat.edge, seat.axis, rock_edge):
            self.assertTrue(bool(np.all(self.pit.surface(points) >= seat.z - 1e-9)))

    def test_the_seat_does_not_jump_the_berms(self) -> None:
        """RF-032-04 (DIFF-032c), RF-032-10, CE-032-01: la rasante cruza las bermas 410, 420 y 430 a 100, 200 y 300 m. En la cara escalonada
        (``stepped``), entre las dos estaciones que las cruzan, la curva de nivel salta la berma (su distancia al fondo crece al menos B =
        5 m): ahí no cabían las curvas de la 017. En la general, no: crece lo que sube la rasante entre ellas por ``a/h`` (menos de 0,6 m)."""
        for seat, jumps in ((self.stepped, True), (self.seat, False)):
            distance = self.pit.distance(seat.contour)
            for level in (410.0, 420.0, 430.0):
                with self.subTest(berma=level, escalonada=jumps):
                    i = int(np.nonzero((seat.z[:-1] < level) & (seat.z[1:] >= level))[0][0])
                    grown = float(distance[i + 1] - distance[i])
                    if jumps:
                        self.assertGreater(grown, hand.BERM_M)
                    else:
                        self.assertAlmostEqual(grown, float(seat.z[i + 1] - seat.z[i]) / hand.GENERAL_SLOPE, delta=1e-9)
                        self.assertLess(grown, 0.6)

    def test_engine_axis(self) -> None:
        """RF-032-04, CE-032-01: el eje del motor, sobre la cara general exacta de la corta, a ≤ 1 mm del de a mano en planta y en cota, con las
        mismas 81 estaciones, el mismo lado de la roca, el mismo desvío real (9,0768 m) y la misma longitud (415,668 m); y lo mismo el borde, la
        curva de nivel y el desvío por estación."""
        found = engine_seat()
        seat = self.seat
        self.assertEqual((len(found.s), found.rock), (81, "right"))
        self.assertLessEqual(found.iterations, 10)
        for name in ("sigma", "guide", "normal", "contour", "edge", "axis", "offset", "s", "z"):
            with self.subTest(campo=name):
                self.assertLess(largest(getattr(found, name), getattr(seat, name)), MM)
        self.assertAlmostEqual(found.deviation_m, seat.deviation_m, delta=MM)
        self.assertAlmostEqual(found.length_m, seat.length_m, delta=MM)

    def test_engine_axis_on_the_project_grid(self) -> None:
        """RF-032-04, CE-032-01: sobre la cara general **de la rejilla** (0,5 m, interpolación bilineal entre centros de celda; la de
        ``grid_face``), el eje se aparta del de a mano ≤ 1 cm (medido: 4,9 mm) salvo en la estación 0, donde la cara general dobla en el borde
        del fondo y la rejilla no sabe dónde dentro de la celda: ≤ ``dx/2`` (medido: 0,25 m); la cota, ≤ 1 cm (medido: 4,5 mm). **No es el
        1 mm de CE-032-01**, que se cumple con la cara exacta (prueba anterior) y con la que ``general_face`` construye con las polilíneas
        (``test_pit_guide_seat``); en la escalonada, la rejilla apartaba el eje hasta ``√2·dx`` donde saltaba una berma."""
        grid_mod = import_geoblender("gis.grid")
        axis = import_geoblender("design.pit_guide_axis")
        step = 0.5
        grid = grid_mod.Grid(-80.0, 200.0, step, step, 440, 500)
        xx, yy = grid.centers()
        found = engine_seat(face=axis.grid_face(hand.ce01_general(np.stack([xx, yy], axis=-1)), grid))
        seat = self.seat
        apart = np.hypot(*(found.axis - seat.axis).T)
        self.assertLess(float(apart[1:].max()), 0.01)
        self.assertLessEqual(float(apart[0]), step / 2 + 1e-9)
        self.assertLess(float(np.max(np.abs(found.z - seat.z))), 0.01)

    def test_engine_end_to_end(self) -> None:
        """RF-032-04, RF-032-05, RF-032-09, RF-032-10, RF-032-16, RF-032-18, CE-032-01 **de principio a fin** (T30): guía → asiento en la cara
        general → curvas → rasante → banda → celdas de 0,5 m → inserción «ampliar» en la corta escalonada sin rampa (con el anillo) →
        comprobaciones. El eje asentado, a ≤ 1 mm del de a mano; las curvas de la 017 caben sin bajar de Rmín (29, la menor de 16,07 m); el eje
        con curvas llega a 440 m; **ninguna cara** de lo que cambia pasa de α (salvo redondeo); **cada berma que cruza entronca** a su cota (410,
        420 y 430 m, y la de 440 m donde acaba): lo llano a esa cota fuera de la banda es una sola pieza con las celdas de la banda a esa cota
        (≥ 99,5 % de sus celdas) y cada trozo grande la toca; y ni terraplén ni bermas estrechas (``check`` no da ningún hallazgo); fuera de la
        ventana nada cambia."""
        axis_mod = import_geoblender("design.pit_guide_axis")
        insert = import_geoblender("design.pit_guide_insert")
        report = import_geoblender("design.pit_guide_report")
        grid_mod = import_geoblender("gis.grid")
        guide = engine_guide(hand.CE01_GUIDE, hand.FLOOR_Z_M, hand.CE01_TOP_Z_M)
        seat = axis_mod.seat(guide, hand.ce01_general, gradient_pct=float(hand.GRADIENT) * 100.0, deviation_m=hand.CE01_DEVIATION_M,
                             margin_m=hand.MARGIN_M, half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M)
        self.assertLess(largest(seat.axis, self.seat.axis), MM)
        self.assertLess(largest(seat.z, self.seat.z), MM)
        profile = engine_profile()
        curved = axis_mod.fit_curves(guide, seat, profile, margin_m=hand.MARGIN_M, layer="ce_032_01")
        self.assertEqual(curved.curve_count, 29)
        self.assertGreaterEqual(curved.min_radius_m, hand.CE01_RMIN_M)
        axis = axis_mod.guide_axis(guide, curved, profile, gradient_pct=float(hand.GRADIENT) * 100.0)
        self.assertAlmostEqual(float(axis.z[-1]), hand.CE01_TOP_Z_M, delta=TOL_M)
        band = axis_mod.band_of(axis, half_width_m=hand.WIDTH_M / 2, rocks=seat.rocks)
        dx = 0.5
        grid = grid_mod.Grid(-90.0, 190.0, dx, dx, 540, 560)
        xx, yy = grid.centers()
        surface = self.pit.surface(np.stack([xx, yy], axis=-1))
        terrain = np.full(grid.shape, self.pit.terrain_z)
        found_cells = axis_mod.band_cells(band, grid)
        found = insert.insert(surface, grid, found_cells.level, rows=found_cells.rows, cols=found_cells.cols, mode="widen",
                              height_m=hand.HEIGHT_M, tan_face=hand.TAN_FACE, berm_m=hand.BERM_M, anchor_m=hand.FLOOR_Z_M,
                              rings=found_cells.rings, terrain=terrain, hollow=found_cells.hollow)
        self.assertLessEqual(cells.steepest(found.surface, dx, found.surface != surface), hand.TAN_FACE * (1.0 + 1e-12))
        levels = np.full(grid.shape, np.nan)
        levels[found_cells.rows, found_cells.cols] = np.where(found_cells.inside, found_cells.level, np.nan)
        in_band = np.isfinite(levels)
        for level in (410.0, 420.0, 430.0, 440.0):
            with self.subTest(berma=level):
                berm = (np.abs(found.surface - level) <= 1e-9) & ~in_band
                joint = in_band & (np.abs(levels - level) <= float(hand.GRADIENT) * dx * math.sqrt(2.0))
                self.assertTrue(bool(joint.any()))
                whole = cells.components(berm | joint)
                joined = berm & (whole == whole[tuple(np.argwhere(joint)[0])])
                self.assertGreater(int(np.count_nonzero(joined)), 0.995 * int(berm.sum()))
                labels = cells.components(berm)
                sizes = np.bincount(labels.ravel())[1:]
                for number in np.nonzero(sizes > 0.01 * sizes.sum())[0]:
                    self.assertTrue(bool(np.any(cells.grown(labels == number + 1) & joint)))
        berms = tuple((bench, hand.FLOOR_Z_M + bench * hand.HEIGHT_M) for bench in range(1, hand.BENCHES))
        self.assertEqual(report.check(band, found_cells, found, grid, start=surface, terrain=terrain, tolerance_m=hand.CE04_TOLERANCE_M,
                                      berm_m=hand.BERM_M, berms=berms), ())
        outside = np.ones(surface.shape, dtype=bool)
        outside[found.rows, found.cols] = False
        self.assertTrue(np.array_equal(found.surface[outside], surface[outside]))

    def test_engine_insertion(self) -> None:
        """RF-032-09, RF-032-10, CE-032-01: la inserción «ampliar» del motor sobre **una banda dada** que cruza la berma de 410 m: la
        del eje asentado a mano en la cara escalonada de este caso (``stepped``) entre 60 y 140 m de eje (de 406 a 414 m; las piezas de
        ``hand.axis_pieces``, W = 8 m), en
        celdas de 0,5 m sobre la cara exacta de la corta. **Cada celda** (una de cada nueve, por el coste del oráculo) está a ≤ ``tan α·√2·dx``
        de la inserción continua del oráculo (``pit_guide_cells.continuous_insertion``: el escalón de la 013 del cono de ``hand.inserted``
        por cada tramo entre bermas, sin bajar de la cara de α desde la banda; medido: 1,02 m, porque la cara del motor arranca en el centro
        de la celda de la banda y no en el borde del polígono); **ninguna cara** de lo que cambia pasa de α (salvo redondeo); la berma de
        410 m **entronca** con la rampa donde su rasante está a esa cota (a menos de ``g·dx·√2``) y sigue entera con su ancho (sin un círculo
        de ``B/2 − dx``, una sola pieza a menos de ``B/2 + dx`` del entronque; y la comprobación del motor, T12, RF-032-18, no da ninguna
        berma estrecha); fuera de la ventana nada cambia; y el desmonte de más se queda
        corto un 2,7 % frente al continuo en esas celdas (media celda por la altura de la pared).

        **Con el anillo** (T10: el borde de las piezas con su cota, ``rings``; las celdas de fuera de la banda a ``RING_CELLS`` celdas de él,
        con su valor exacto, partido por las cotas de berma), lo mismo, y además cada celda a menos de 0,1 m de la inserción continua
        (medido: 0,082 m, junto a los extremos de la banda) y el desmonte de más, el continuo a ≤ 0,1 % (medido: −0,067 %).

        CE-032-01 **de principio a fin** (guía → asiento en la cara general → curvas → rasante → banda → inserción), en
        :meth:`test_engine_end_to_end` (T30)."""
        insert = import_geoblender("design.pit_guide_insert")
        grid_mod = import_geoblender("gis.grid")
        seat = self.stepped
        part = (seat.s >= 60.0) & (seat.s <= 140.0)
        pieces = cells.split_at_levels(hand.axis_pieces(seat.axis[part], seat.z[part]), [410.0, 420.0])
        dx = 0.5
        grid = grid_mod.Grid(-90.0, 200.0, dx, dx, 540, 560)
        xx, yy = grid.centers()
        points = np.stack([xx, yy], axis=-1)
        surface = self.pit.surface(points)
        levels = cells.band_levels(pieces, points)
        band = np.isfinite(levels)
        self.assertLess(float(levels[band].min()), 410.0)
        self.assertGreater(float(levels[band].max()), 410.0)
        sample = (slice(None, None, 3), slice(None, None, 3))
        expected = cells.continuous_insertion(points[sample], pieces, self.pit.surface)
        rings = [np.column_stack([piece.ring, piece.level(piece.ring)]) for piece in pieces]
        report = import_geoblender("design.pit_guide_report")
        nearest = np.argmin(np.hypot(points[band][:, None, 0] - seat.axis[part][None, :, 0], points[band][:, None, 1] - seat.axis[part][None, :, 1]),
                            axis=1)
        abscissa = np.full(levels.shape, np.nan)
        abscissa[band] = seat.s[part][nearest]
        whole = (slice(0, grid.nrows), slice(0, grid.ncols))
        berms = tuple((bench, hand.FLOOR_Z_M + bench * hand.HEIGHT_M) for bench in range(1, hand.BENCHES))
        for ring in (False, True):
            with self.subTest(anillo=ring):
                found = insert.insert(surface, grid, levels, rows=slice(0, grid.nrows), cols=slice(0, grid.ncols), mode="widen",
                                      height_m=hand.HEIGHT_M, tan_face=hand.TAN_FACE, berm_m=hand.BERM_M, anchor_m=hand.FLOOR_Z_M,
                                      rings=rings if ring else ())
                self.check_insertion(found, surface, points, levels, expected, sample, dx, ring=ring)
                self.assertEqual(report.narrow_berms(found.surface, grid, levels, abscissa, rows=whole[0], cols=whole[1], berms=berms,
                                                     berm_m=hand.BERM_M), ())

    def check_insertion(self, found: object, surface: np.ndarray, points: np.ndarray, levels: np.ndarray, expected: np.ndarray,
                        sample: tuple[slice, slice], dx: float, *, ring: bool) -> None:
        """Las comprobaciones de :meth:`test_engine_insertion`, sin el anillo o con él."""
        band = np.isfinite(levels)
        worst = float(np.max(np.abs(found.surface[sample] - expected)))
        self.assertLess(worst, 0.1 if ring else hand.TAN_FACE * math.sqrt(2.0) * dx)
        self.assertLessEqual(cells.steepest(found.surface, dx, found.surface != surface), hand.TAN_FACE * (1.0 + 1e-12))
        berm = (np.abs(found.surface - 410.0) <= 1e-9) & ~band
        joint = band & (np.abs(levels - 410.0) <= float(hand.GRADIENT) * dx * math.sqrt(2.0))
        whole = cells.components(berm | joint)
        self.assertGreater(int(np.count_nonzero(berm & (whole == whole[tuple(np.argwhere(joint)[0])]))), 0.995 * int(berm.sum()))
        labels = cells.components(berm)
        sizes = np.bincount(labels.ravel())[1:]
        joints = points[joint]
        for number in np.nonzero(sizes > 0.01 * sizes.sum())[0]:
            piece = labels == number + 1
            self.assertTrue(bool(np.any(cells.grown(piece) & joint)))
            core = cells.eroded(piece, (hand.BERM_M / 2 - dx) / dx)
            near = points[core]
            self.assertEqual(int(cells.components(core).max()), 1)
            gap = float(np.min(np.hypot(near[:, None, 0] - joints[None, :, 0], near[:, None, 1] - joints[None, :, 1])))
            self.assertLess(gap, hand.BERM_M / 2 + dx)
        outside = np.ones(surface.shape, dtype=bool)
        outside[found.rows, found.cols] = False
        self.assertTrue(np.array_equal(found.surface[outside], surface[outside]))
        shortfall = float(np.sum(surface[sample] - found.surface[sample])) / float(np.sum(surface[sample] - expected)) - 1.0
        if ring:
            self.assertLess(abs(shortfall), 1e-3)
        else:
            self.assertAlmostEqual(shortfall, -0.029, delta=0.003)

    def test_engine_figures(self) -> None:
        """RF-032-19, RF-032-20, CE-032-01: las cifras del motor sobre **la banda dada** de :meth:`test_engine_insertion` (con el anillo, en
        celdas de 0,5 m): el desmonte de más de cada banco (del de 400 m al de 450 m)
        y su total, los de la inserción continua del oráculo (``pit_guide_cells.continuous_insertion`` en las celdas a menos de tres de las que
        cambian, repartida con ``bench_volumes``) a ≤ 0,1 % (medido: −0,055 a −0,080 %); ni caballón ni nada dejado, y el terraplén (todo, sin tolerancia) a menos de 5 cm de una celda; y el
        retranqueo de la coronación, ``W + margen`` = 8,5 m (cada banco de encima retrocede eso) a ≤ ``√2·dx`` (medido: 9,01 m, centro a
        centro de celda). La banda dada es la del asiento en la cara escalonada (``stepped``), donde el borde del hueco va en la cara de cada
        banco; el desvío real y la longitud del eje del asiento en la cara general, en :meth:`test_engine_axis`."""
        insert = import_geoblender("design.pit_guide_insert")
        report = import_geoblender("design.pit_guide_report")
        pit_surface = import_geoblender("design.pit_surface")
        morphology = import_geoblender("design.morphology")
        grid_mod = import_geoblender("gis.grid")
        seat = self.stepped
        part = (seat.s >= 60.0) & (seat.s <= 140.0)
        pieces = cells.split_at_levels(hand.axis_pieces(seat.axis[part], seat.z[part]), [410.0, 420.0])
        dx = 0.5
        grid = grid_mod.Grid(-90.0, 200.0, dx, dx, 540, 560)
        xx, yy = grid.centers()
        points = np.stack([xx, yy], axis=-1)
        surface = self.pit.surface(points)
        terrain = np.full(surface.shape, hand.FLOOR_Z_M + hand.BENCHES * hand.HEIGHT_M)
        rings = [np.column_stack([piece.ring, piece.level(piece.ring)]) for piece in pieces]
        found = insert.insert(surface, grid, cells.band_levels(pieces, points), rows=slice(0, grid.nrows), cols=slice(0, grid.ncols),
                              mode="widen", height_m=hand.HEIGHT_M, tan_face=hand.TAN_FACE, berm_m=hand.BERM_M, anchor_m=hand.FLOOR_Z_M,
                              rings=rings)
        volumes = report.ramp_volumes(found, grid, start=surface, terrain=terrain, anchor_m=hand.FLOOR_Z_M, height_m=hand.HEIGHT_M)
        near = morphology.dilate(found.surface != surface, 3 * dx, dx)
        expected = np.array(surface)
        expected[near] = cells.continuous_insertion(points[near], pieces, self.pit.surface)
        levels, by_hand = pit_surface.bench_volumes(surface, expected, grid.cell_area, hand.FLOOR_Z_M, hand.HEIGHT_M)
        oracle = dict(zip(levels[:-1].tolist(), by_hand.tolist(), strict=True))
        self.assertEqual([item.foot_m for item in volumes.benches], [hand.FLOOR_Z_M + k * hand.HEIGHT_M for k in range(hand.BENCHES)])
        for item in volumes.benches:
            with self.subTest(banco=item.foot_m):
                self.assertLess(abs(item.cut_m3 / oracle[item.foot_m] - 1.0), 1e-3)
        self.assertLess(abs(volumes.cut_m3 / math.fsum(by_hand.tolist()) - 1.0), 1e-3)
        self.assertEqual((volumes.left_m3, volumes.hump_m3), (0.0, 0.0))
        self.assertLess(volumes.fill_m3, 0.05 * grid.cell_area)  # RF-032-20: todo el terraplén (medido: una celda 1,1 cm sobre la berma de 410 m que cruza, 0,0027 m³)
        setback = report.crown_setback_m(found, grid, start=surface, terrain=terrain)
        self.assertLess(abs(setback - (hand.WIDTH_M + hand.MARGIN_M)), math.sqrt(2.0) * dx)


class ShiftedGuideTest(unittest.TestCase):
    """CE-032-02: el primer tramo de la guía de CE-032-01 (50 m, paralelo al lado sur del fondo, a 6 m) desplazado hacia el hueco, asentado
    en la cara general de la corta (DIFF-032c): allí, el plano ``400 + (h/a)·D``."""

    def test_shifted_3_m_gives_the_same_axis(self) -> None:
        """RF-032-04, CE-032-02: desplazado 3 m (dentro del desvío de 10 m) da el mismo eje a ≤ 10⁻⁹ m: el de la forma cerrada de la cara
        general plana, con el eje a ``4,5 + (z − 400)·a/h`` del pie y ``s = q·σ``, ``q = 1/√(1 − (g·a/h)²)``."""
        base = hand.ce01_seat(hand.ce02_guide(0.0))
        moved = hand.ce01_seat(hand.ce02_guide(hand.CE02_SHIFT_OK_M))
        self.assertLess(float(np.max(np.abs(base.axis - moved.axis))), TOL_M)
        self.assertLess(float(np.max(np.abs(base.z - moved.z))), TOL_M)
        s, z, offset = hand.plane_seat_by_formula(base.sigma, z_start=400.0, offset0_m=-1.5, tan_face=hand.GENERAL_SLOPE)
        self.assertLess(float(np.max(np.abs(base.s - s))), TOL_M)
        self.assertLess(float(np.max(np.abs(base.offset - offset))), TOL_M)
        self.assertLess(float(np.max(np.abs(base.axis[:, 1] + 4.5 + (z - 400.0) / hand.GENERAL_SLOPE))), TOL_M)

    def test_shifted_beyond_the_deviation_is_rejected(self) -> None:
        """RF-032-04, CE-032-02: desplazado 12 m, se rechaza en la última estación, (55, 6), con el desvío que haría falta:
        ``10,5 + 5·q·a/h`` = 15,9183 m."""
        with self.assertRaises(hand.SeatRejected) as caught:
            hand.ce01_seat(hand.ce02_guide(hand.CE02_SHIFT_FAR_M))
        self.assertEqual(caught.exception.station, 10)
        self.assertEqual(tuple(caught.exception.point), (55.0, 6.0))
        self.assertAlmostEqual(caught.exception.needed_m, 10.5 + 5.0 * hand.GENERAL_DRIFT_Q / hand.GENERAL_SLOPE, delta=TOL_M)
        self.assertAlmostEqual(caught.exception.needed_m, 15.9183, delta=1e-4)

    def test_engine(self) -> None:
        """RF-032-04, CE-032-02: el motor da, con la guía desplazada 3 m, el mismo eje que sin desplazar y que el de a mano (≤ 1 mm en planta y
        en cota); desplazada 12 m, el rechazo en la estación 10, (55, 6), con el desvío que haría falta, 15,9183 m (≤ 1 mm), y el máximo, 10 m."""
        messages = import_geoblender("design.messages")
        base = engine_seat(hand.ce02_guide(0.0))
        moved = engine_seat(hand.ce02_guide(hand.CE02_SHIFT_OK_M))
        by_hand = hand.ce01_seat(hand.ce02_guide(hand.CE02_SHIFT_OK_M))
        for found in (base, moved):
            self.assertLess(largest(found.axis, by_hand.axis), MM)
            self.assertLess(largest(found.z, by_hand.z), MM)
        self.assertLess(largest(moved.axis, base.axis), MM)
        with self.assertRaises(messages.DesignError) as caught:
            engine_seat(hand.ce02_guide(hand.CE02_SHIFT_FAR_M))
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_deviation")
        self.assertEqual(error.value, hand.CE01_DEVIATION_M)
        self.assertEqual((error.values["station"], error.values["x"], error.values["y"]), (10, 55.0, 6.0))
        self.assertAlmostEqual(error.values["needed"], 10.5 + 5.0 * hand.GENERAL_DRIFT_Q / hand.GENERAL_SLOPE, delta=MM)


class SwitchbackLandingTurnoutTest(unittest.TestCase):
    """CE-032-03: la revuelta en rellano (Ri = 10 m, Δ = 2 m, W = 8 m) con su isla en la berma ancha, y el rellano y el apartadero."""

    def test_switchback_by_hand(self) -> None:
        """RF-032-13, CE-032-03: ``Re = 16`` m, tangente ``16·(2 + √3)`` = 59,713 m, arco ``40π/3`` = 41,888 m, cota de salida 410 m en
        rellano y ``410 + 0,05·40π/3`` = 412,094 m al 5 %, y la banda de la revuelta ``125π`` m²."""
        sb = hand.ce03_switchback()
        self.assertEqual(sb.radius_m, 16.0)
        self.assertAlmostEqual(sb.tangent_m, 59.7128, delta=1e-4)
        self.assertAlmostEqual(sb.arc_m, 41.8879, delta=1e-4)
        self.assertEqual(hand.CE03_SWITCHBACK_Z_M + 0.0 * sb.arc_m, 410.0)
        self.assertAlmostEqual(hand.CE03_SWITCHBACK_Z_M + hand.CE03_SWITCHBACK_GRADIENT * sb.arc_m, 412.0944, delta=1e-4)
        self.assertAlmostEqual(hand.switchback_band_area(sb), 125 * math.pi, delta=TOL_M)
        half = (math.pi - abs(sb.deflection_rad)) / 2
        limit = hand.bulb(hand.CE03_VERTEX, hand.CE03_BEFORE, hand.CE03_AFTER, inner_m=hand.CE03_INNER_M, width_m=hand.WIDTH_M,
                          widening_m=hand.CE03_WIDENING_M, reverse_m=hand.CE03_BULB_REVERSE_M, distance_m=sb.radius_m / math.sin(half))
        self.assertLess(abs(limit.reverse_rad), 1e-7)
        self.assertAlmostEqual(limit.tangent_m, sb.tangent_m, delta=1e-6)
        self.assertAlmostEqual(limit.total_m, sb.arc_m, delta=1e-6)
        self.assertLess(largest(np.array([limit.center]), np.array([sb.center])), 1e-6)

    def test_bulb_by_hand(self) -> None:
        """RF-032-13, CE-032-03 (T29): la revuelta de 175° entre tramos de 150 m no cabe con el arco único (tangente ``16·tan 87,5°`` =
        366,46 m) y sí en bombilla: ``Re`` = 16 m, contracurvas de 15 m, la tangente ``W/(2·sen 2,5°)`` = 91,702 m (los ejes de los dos
        tramos, a ``W`` = 8 m donde el eje los deja), el centro a más de ``Re`` del vértice y la isla entera sobre la berma ancha de 410 m."""
        sb = hand.ce03_bulb()
        self.assertAlmostEqual(16.0 * math.tan(math.radians(87.5)), 366.46, delta=0.01)
        self.assertEqual((sb.radius_m, sb.reverse_radius_m), (16.0, 15.0))
        self.assertAlmostEqual(sb.tangent_m, 4.0 / math.sin(math.radians(2.5)), delta=1e-9)
        self.assertAlmostEqual(sb.tangent_m, 91.702, delta=1e-3)
        self.assertAlmostEqual(float(np.hypot(*(np.asarray(sb.entry) - sb.exit_point))), hand.WIDTH_M, delta=1e-9)
        self.assertGreater(sb.distance_m, sb.radius_m)
        self.assertEqual(hand.CE03_WALL.lowest_on_disc(sb.center, hand.CE03_INNER_M), 410.0)

    def test_engine_bulb(self) -> None:
        """RF-032-13, RF-032-15, CE-032-03 (T29): el motor forma la bombilla de 175° con ``Re`` ≥ Rmín, la isla sobre la berma de 410 m, y
        sus cifras —radios, tangente, giros, arcos, centro, longitud del eje y cotas de entrada y de salida del arco principal (en rellano y al
        5 %)— a ≤ 1 mm de las de a mano; su banda a ≤ 0,1 %; y en las cifras del eje, una revuelta y el radio mínimo, el de las contracurvas."""
        axis_mod = import_geoblender("design.pit_guide_axis")
        report = import_geoblender("design.pit_guide_report")
        sb = hand.ce03_bulb()
        straight = 150.0 - sb.tangent_m
        for gradient in (0.0, 5.0):
            with self.subTest(pendiente=gradient):
                axis = engine_bulb_axis(gradient)
                (turn,) = axis.turns
                self.assertTrue(turn.bulb)
                self.assertGreaterEqual(turn.radius_m, engine_profile().min_radius_m)
                for name in ("radius_m", "reverse_radius_m", "reverse_rad", "tangent_m", "arc_m", "reverse_m", "total_m"):
                    self.assertAlmostEqual(getattr(turn, name), getattr(sb, name), delta=MM, msg=name)
                for found, expected in ((turn.center, sb.center), (turn.entry_point, sb.entry), (turn.exit_point, sb.exit_point)):
                    self.assertLess(largest(np.array([found]), np.array([expected])), MM)
                self.assertAlmostEqual(turn.level_in_m, hand.CE03_SWITCHBACK_Z_M, delta=MM)
                self.assertAlmostEqual(turn.level_out_m, hand.CE03_SWITCHBACK_Z_M + gradient / 100.0 * sb.arc_m, delta=MM)
                self.assertAlmostEqual(axis.length_m, 2 * straight + sb.total_m, delta=MM)
                self.assertIsNone(axis_mod.check_switchbacks(axis, hand.CE03_WALL.surface, berm_levels_m=(400.0, 410.0, 420.0),
                                                             tolerance_m=0.0))
                band = engine_band_of(axis, ("left", "right"))
                expected = hand.WIDTH_M * 2 * straight + hand.bulb_band_area(sb)
                self.assertLess(abs(band.area_m2 / expected - 1.0), 1e-3)
                values = report.axis_figures(axis, band, deviation_m=0.0)
                self.assertEqual(values["des.pit_guide_switchbacks"], 1)
                self.assertAlmostEqual(values["des.pit_guide_radius_min_m"], sb.reverse_radius_m, delta=MM)
                self.assertAlmostEqual(values["des.pit_guide_axis_m"], 2 * straight + sb.total_m, delta=MM)

    def test_island_on_the_berm_below(self) -> None:
        """RF-032-13, RF-032-15, CE-032-03: la isla (centro a 28 m, radio 10 m) cae entera sobre la berma ancha de 410 m; con el vértice 14 m
        más al sur, no: su punto más bajo está a ``400 + 4·√3`` m y del centro a la cresta hay 8,2265 m (hacen falta 10)."""
        sb = hand.ce03_switchback()
        self.assertEqual(hand.CE03_WALL.lowest_on_disc(sb.center, hand.CE03_INNER_M), 410.0)
        moved = hand.switchback((100.0, -2.0), (0.0, -2.0), (hand.CE03_AFTER[0], 48.0), inner_m=hand.CE03_INNER_M, width_m=hand.WIDTH_M,
                                widening_m=hand.CE03_WIDENING_M)
        self.assertAlmostEqual(float(moved.center[1]), 14.0, delta=TOL_M)
        self.assertAlmostEqual(hand.CE03_WALL.lowest_on_disc(moved.center, hand.CE03_INNER_M), 400.0 + 4.0 * SQRT3, delta=TOL_M)
        self.assertAlmostEqual(float(moved.center[1]) - 10 / SQRT3, 8.2265, delta=1e-4)

    def test_landing_and_turnout_by_hand(self) -> None:
        """RF-032-06, RF-032-14, CE-032-03: el rellano de 20 m a 405 m (90 m con pendiente, 110 m de eje) y el apartadero de 15 × 4 m (60 m²)
        con su desmonte, 351,77 m³ (300 m³ de retranquear la cara 4 m a lo largo de 15 m y lo de sus dos extremos), convergido a ≤ 10⁻⁴."""
        grade = hand.CE03_GRADE
        self.assertEqual((grade.ramp_m, grade.landings_m, grade.axis_m), (90, 20, 110))
        self.assertEqual(hand.rectangle_area(hand.CE03_TURNOUT_LENGTH_M, hand.CE03_TURNOUT_WIDTH_M), 60.0)
        fine, coarse = hand.ce03_turnout_cut_m3(0.1), hand.ce03_turnout_cut_m3(0.2)
        self.assertAlmostEqual(fine, 351.77, delta=0.05)
        self.assertLess(abs(fine / coarse - 1.0), 1e-4)
        self.assertGreater(fine, hand.CE03_TURNOUT_WIDTH_M * 5.0 * hand.CE03_TURNOUT_LENGTH_M)

    def test_engine_band(self) -> None:
        """RF-032-13, RF-032-14, CE-032-03: el motor da Re, la tangente, la longitud y las cotas de la revuelta (en rellano y al 5 %) a ≤ 1 mm
        de las de a mano, y su banda (``W·2·(100 − T)`` más los ``125π`` m² de la revuelta) a ≤ 0,1 %; y, en la pared de un banco, el rellano
        de 20 m a 405 m y el apartadero de 15 × 4 m (60 m², del lado de la roca, 2,5 m después del comienzo del rellano): sus longitudes, su
        área a ≤ 0,1 % y sus vértices a ≤ 1 cm de los del rectángulo de a mano."""
        sb = hand.ce03_switchback()
        for gradient, level_out in ((0.0, 410.0), (5.0, 410.0 + 0.05 * sb.arc_m)):
            with self.subTest(pendiente=gradient):
                axis = engine_switchback_axis(gradient)
                (turn,) = axis.turns
                for name in ("radius_m", "tangent_m", "arc_m"):
                    self.assertAlmostEqual(getattr(turn, name), getattr(sb, name), delta=MM)
                self.assertLess(largest(np.array([turn.center]), np.array([sb.center])), MM)
                self.assertAlmostEqual(turn.level_in_m, hand.CE03_SWITCHBACK_Z_M, delta=MM)
                self.assertAlmostEqual(turn.level_out_m, level_out, delta=MM)
                self.assertAlmostEqual(axis.length_m, 2 * (100.0 - sb.tangent_m) + sb.arc_m, delta=MM)
                band = engine_band_of(axis, ("right", "left"))
                expected = hand.WIDTH_M * 2 * (100.0 - sb.tangent_m) + hand.switchback_band_area(sb)
                self.assertLess(abs(band.area_m2 / expected - 1.0), 1e-3)
        pit_ramp_def = import_geoblender("design.pit_ramp_def")
        axis, rocks = engine_landing_axis()
        (landing,) = axis.levels.landings
        grade = hand.CE03_GRADE
        start = float(grade.crossings([Fraction(405)])[0])
        self.assertAlmostEqual(landing.start_m, start, delta=MM)
        self.assertAlmostEqual(landing.length_m, float(grade.landings_m), delta=MM)
        turnout_m = (hand.CE03_TURNOUT_LENGTH_M, hand.CE03_TURNOUT_WIDTH_M)
        band = engine_band_of(axis, rocks, turnouts=(pit_ramp_def.Turnout(*turnout_m, station=start + hand.CE03_TURNOUT_FROM_M),))
        (turnout,) = band.turnouts
        self.assertEqual((turnout.side, turnout.level_m), ("left", 405.0))
        self.assertAlmostEqual(turnout.length_m, hand.CE03_TURNOUT_LENGTH_M, delta=MM)
        self.assertLess(abs(turnout.area_m2 / hand.rectangle_area(*turnout_m) - 1.0), 1e-3)
        for corner in hand.ce03_turnout().turnout.ring:
            self.assertLess(float(np.min(np.hypot(*(np.asarray(turnout.ring) - corner).T))), 0.01)

    def test_engine_turnout_cut(self) -> None:
        """RF-032-14, RF-032-20, CE-032-03: de principio a fin (guía → asiento → eje → banda → celdas → inserción → cifras), el desmonte de
        más de la rampa con el apartadero menos el de la rampa sin él es el del apartadero de a mano (351,77 m³) a ≤ 0,1 % en celdas de 1, 0,5
        y 0,25 m (medido: −0,014, −0,074 y −0,044 %); y el rellano, 20 m, la rampa, 90 m, y los recuentos (un rellano, un apartadero)."""
        expected = hand.ce03_turnout_cut_m3(0.1)
        for dx in (1.0, 0.5, 0.25):
            with self.subTest(celda=dx):
                plain = Landing1Bench(dx, turnout=False).figures().values
                wide = Landing1Bench(dx, turnout=True).figures().values
                cut = wide["des.pit_guide_cut_m3"] - plain["des.pit_guide_cut_m3"]
                self.assertLess(abs(cut / expected - 1.0), 1e-3)
                self.assertAlmostEqual(wide["des.pit_guide_landings_m"], float(hand.CE03_GRADE.landings_m), delta=MM)
                self.assertAlmostEqual(wide["des.pit_guide_ramp_m"], float(hand.CE03_GRADE.ramp_m), delta=MM)
                self.assertEqual((wide["des.pit_guide_landings"], wide["des.pit_guide_turnouts"], plain["des.pit_guide_turnouts"]), (1, 1, 0))

    def test_engine_switchback_figures(self) -> None:
        """RF-032-13, RF-032-19, CE-032-03: las cifras del eje del motor con la revuelta, las de a mano a ≤ 1 mm: una revuelta, el radio mínimo
        el de su eje (``Re`` = 16 m: los tramos son rectos), el eje ``2·(100 − T) + arco``, la cota de arranque ``410 − 0,1·(100 − T)`` y la de
        llegada, la tope (414 m), y la longitud con pendiente: ``100 − T`` más 40 m en rellano y, con el 5 % en la revuelta, ``100 − T`` más el
        arco más lo que falta al 10 % hasta la tope; ningún rellano (la revuelta en rellano se cuenta como revuelta)."""
        report = import_geoblender("design.pit_guide_report")
        sb = hand.ce03_switchback()
        straight = 100.0 - sb.tangent_m
        for gradient, ramp in ((0.0, straight + 40.0), (5.0, straight + sb.arc_m + (414.0 - 410.0 - 0.05 * sb.arc_m) / 0.1)):
            with self.subTest(pendiente=gradient):
                axis = engine_switchback_axis(gradient)
                values = report.axis_figures(axis, engine_band_of(axis, ("right", "left")), deviation_m=0.0)
                self.assertEqual((values["des.pit_guide_switchbacks"], values["des.pit_guide_landings"]), (1, 0))
                self.assertAlmostEqual(values["des.pit_guide_radius_min_m"], sb.radius_m, delta=MM)
                self.assertAlmostEqual(values["des.pit_guide_axis_m"], 2 * straight + sb.arc_m, delta=MM)
                self.assertAlmostEqual(values["des.pit_guide_z_start_m"], hand.CE03_SWITCHBACK_Z_M - 0.1 * straight, delta=MM)
                self.assertAlmostEqual(values["des.pit_guide_z_end_m"], 414.0, delta=MM)
                self.assertAlmostEqual(values["des.pit_guide_ramp_m"], ramp, delta=MM)
                self.assertAlmostEqual(values["des.pit_guide_gradient_max_pct"], 10.0, delta=1e-6)


class FillAndOutsideTest(unittest.TestCase):
    """CE-032-04: la banda que sube sobre una berma llana sin cara que excavar y la que sale del límite."""

    def test_fill_by_hand(self) -> None:
        """RF-032-16, CE-032-04: 8 m de banda que sube al 10 % 60 m desde la berma, con 0,5 m de tolerancia: terraplén desde los 5 m, 55 m de
        largo y ``8·0,1·(60² − 5²)/2`` = 1.430 m³."""
        found = hand.fill_wedge(hand.WIDTH_M, float(hand.GRADIENT), hand.CE04_LENGTH_M, hand.CE04_TOLERANCE_M)
        self.assertEqual((found.start_m, found.length_m), (5.0, 55.0))
        self.assertAlmostEqual(found.volume_m3, 1430.0, delta=1e-9)

    def test_outside_by_hand(self) -> None:
        """RF-032-17, CE-032-04: la misma banda bajo el terreno a 410 m, cortada a 50 m por el límite: 10 m, 80 m² y 360 m³ de banda fuera."""
        found = hand.band_outside(hand.WIDTH_M, float(hand.GRADIENT), hand.FLOOR_Z_M, hand.CE04_TERRAIN_Z_M, hand.CE04_LIMIT_M,
                                  hand.CE04_LENGTH_M)
        self.assertEqual(found, (10.0, 80.0, 360.0))

    def test_engine(self) -> None:
        """RF-032-16, RF-032-17, CE-032-04: el motor (guía → eje → banda → celdas → inserción «ampliar» → comprobaciones), en celdas de 1,
        0,5 y 0,25 m: sobre la berma llana a 400 m, **un** hallazgo en terraplén con el volumen de a mano a ≤ 0,1 % (aquí, exacto: los
        bordes caen en bordes de celda) y su longitud, 55 m, a ≤ una celda; bajo el terreno a 410 m con el corte admitido hasta los 50 m, el
        rechazo ``des.pit_guide_band_outside`` con la longitud, el área y el volumen de banda fuera de a mano a ≤ 0,1 %."""
        messages = import_geoblender("design.messages")
        pit_model = import_geoblender("design.pit_model")
        expected = hand.fill_wedge(hand.WIDTH_M, float(hand.GRADIENT), hand.CE04_LENGTH_M, hand.CE04_TOLERANCE_M)
        outside = hand.band_outside(hand.WIDTH_M, float(hand.GRADIENT), hand.FLOOR_Z_M, hand.CE04_TERRAIN_Z_M, hand.CE04_LIMIT_M,
                                    hand.CE04_LENGTH_M)

        def limited(grid: object) -> np.ndarray:
            return grid.centers()[0] < hand.CE04_LIMIT_M

        for dx in (1.0, 0.5, 0.25):
            with self.subTest(celda=dx):
                (found,) = engine_ce04_check(dx, hand.FLOOR_Z_M)
                self.assertIs(found.kind, pit_model.FindingKind.RAMP_FILL)
                self.assertLess(abs(found.value / expected.volume_m3 - 1.0), 1e-3)
                length = float(found.detail.split(": ")[1].split(" m")[0].replace(",", "."))
                self.assertAlmostEqual(length, expected.length_m, delta=dx)
                with self.assertRaises(messages.DesignError) as caught:
                    engine_ce04_check(dx, hand.CE04_TERRAIN_Z_M, cut_allowed=limited)
                error = caught.exception
                self.assertEqual(error.code, "des.pit_guide_band_outside")
                for got, want in zip((error.value, error.values["area"], error.values["volume"]), outside, strict=True):
                    self.assertLess(abs(got / want - 1.0), 1e-3)

    def test_engine_figures(self) -> None:
        """RF-032-16, RF-032-20, CE-032-04: el terraplén de las cifras es **todo** el que la banda pasa de su apoyo, sin la tolerancia de D-8
        (que es solo para el hallazgo; regresión de RF-032-20: con ella, lo de debajo subía la superficie y no entraba en la cifra): el de a
        mano, ``W·g·L²/2`` = 1.440 m³, a ≤ 0,1 % en celdas de 1, 0,5 y 0,25 m (exacto: los bordes en bordes de celda), todo en el banco de
        400 m; el del hallazgo sigue con la tolerancia (1.430 m³), y lo que los separa es la cuña de debajo de ella, ``W·g·(tol/g)²/2`` = 10 m³;
        sin desmonte de más (la berma es llana y la banda va por encima)."""
        report = import_geoblender("design.pit_guide_report")
        expected = hand.fill_wedge(hand.WIDTH_M, float(hand.GRADIENT), hand.CE04_LENGTH_M, 0.0)
        flagged = hand.fill_wedge(hand.WIDTH_M, float(hand.GRADIENT), hand.CE04_LENGTH_M, hand.CE04_TOLERANCE_M)
        for dx in (1.0, 0.5, 0.25):
            with self.subTest(celda=dx):
                _band, _cells, inserted, grid, ground = engine_ce04(dx, hand.FLOOR_Z_M)
                volumes = report.ramp_volumes(inserted, grid, start=ground, terrain=ground, anchor_m=hand.FLOOR_Z_M, height_m=hand.HEIGHT_M)
                self.assertLess(abs(volumes.fill_m3 / expected.volume_m3 - 1.0), 1e-3)
                self.assertEqual([item.foot_m for item in volumes.benches], [hand.FLOOR_Z_M])
                (finding,) = engine_ce04_check(dx, hand.FLOOR_Z_M)
                self.assertLess(abs(finding.value / flagged.volume_m3 - 1.0), 1e-3)
                below = expected.volume_m3 - flagged.volume_m3
                self.assertLess(abs((volumes.fill_m3 - finding.value) / below - 1.0), 0.05)
                self.assertEqual((volumes.cut_m3, volumes.left_m3), (0.0, 0.0))


class InsideTest(unittest.TestCase):
    """CE-032-05: la rampa «dentro» en la pared de un banco (terreno a 410 m), de 400 a 408 m al 10 %, con el margen de 0,5 m hacia el hueco
    (DIFF-032b, spec 0.4; la cara general de un banco es la pared misma)."""

    def test_volumes_by_hand(self) -> None:
        """RF-032-11, CE-032-05: no excava nada (0 m³) y deja 2.856,87 m³: los ``(W + margen)·g·L²/2`` = 2.720 m³ de la cara trasladada
        ``W`` más el margen hacia el hueco a lo largo de la rampa, la cuña entre el borde de la roca y la pared y el cono de su extremo;
        convergido a ≤ 10⁻⁶ (con 0,05 m; con 0,2 m, a 2·10⁻⁴: la cuña del margen pide más que la cara). Sin margen (la spec 0.3),
        2.696,1 m³."""
        cut, left = hand.ce05_volumes_m3(0.1)
        _, fine = hand.ce05_volumes_m3(0.05)
        self.assertEqual(cut, 0.0)
        self.assertAlmostEqual(left, 2856.87, delta=0.01)
        self.assertLess(abs(left / fine - 1.0), 1e-6)
        self.assertGreater(left, (hand.WIDTH_M + hand.CE05_MARGIN_M) * float(hand.GRADIENT) * 80.0 ** 2 / 2)
        self.assertAlmostEqual(hand.ce05_volumes_m3(0.1, margin_m=0.0)[1], 2696.1, delta=0.05)

    def test_engine(self) -> None:
        """RF-032-11, RF-032-20, CE-032-05: de principio a fin (guía → asiento «dentro» con el margen hacia el hueco → eje → banda → celdas →
        inserción → cifras), el motor no excava fuera de la corta sin rampa (0 m³, por debajo del volumen de media celda por la altura del
        banco), no retranquea la coronación y deja el volumen de a mano (2.856,87 m³) a ≤ 0,1 % en celdas de 0,5 y 0,25 m (medido: −0,016 y
        −0,003 %), sin terraplén; la rampa, 80 m al 10 %. En celdas de 1 m, a ≤ 1 % (medido: −0,63 %): la cuña de 0,25 m entre el borde de la
        roca y la pared (8,7 m³) es más estrecha que la celda y sus centros caen en el borde de la banda."""
        _cut, left = hand.ce05_volumes_m3(0.1)
        for dx, tolerance in ((1.0, 1e-2), (0.5, 1e-3), (0.25, 1e-3)):
            with self.subTest(celda=dx):
                values = Inside1Bench(dx).figures().values
                self.assertLessEqual(values["des.pit_guide_cut_m3"], dx * dx / 2.0 * hand.HEIGHT_M)
                self.assertEqual((values["des.pit_guide_cut_m3"], values["des.pit_guide_setback_m"], values["des.pit_guide_fill_m3"]),
                                 (0.0, 0.0, 0.0))
                self.assertLess(abs(values["des.pit_guide_left_m3"] / left - 1.0), tolerance)
                self.assertAlmostEqual(values["des.pit_guide_ramp_m"], 80.0, delta=MM)


if __name__ == "__main__":
    unittest.main()
