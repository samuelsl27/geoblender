# SPDX-License-Identifier: GPL-3.0-or-later
"""El oráculo a mano de la rampa por guía (spec 032, T01; RF-032-04, 06, 07, 09, 11, 13, 14 y 16; CE-032-01 a 05): se prueba a sí mismo
contra casos triviales con su forma cerrada (guía recta sobre un plano inclinado, revueltas de 90°, 150° y 180° con radios redondos,
rasantes con rellanos, banda a nivel) a ≤ 10⁻⁹ m."""

from __future__ import annotations

import math
import unittest
from fractions import Fraction

import numpy as np

from tests.support import design_oracles as oracles
from tests.support import pit_guide_hand as hand

TOL_M = 1e-9
SQRT3 = math.sqrt(3.0)


class StairTest(unittest.TestCase):
    def test_stair_is_the_cut_stairs_of_the_013(self) -> None:
        """RF-032-04: la cara de la corta sin rampa es el escalonado de corte de la 013 (*cara primero*) de la envolvente ``z₀ + (h/a)·D``:
        igual a ``design_oracles.hand_stairs`` (racionales) en 61 distancias, del fondo a la coronación."""
        distances = np.linspace(0.0, 5 * hand.RUN_M + 10 / SQRT3, 61)
        envelope = hand.FLOOR_Z_M + distances * hand.HEIGHT_M / hand.RUN_M
        expected = oracles.hand_stairs(envelope, hand.HEIGHT_M, hand.TAN_FACE, hand.BERM_M, hand.FLOOR_Z_M)
        self.assertLess(float(np.max(np.abs(hand.stair(distances) - expected))), TOL_M)

    def test_benches_berms_and_terrain(self) -> None:
        """RF-032-04: el pie a 400 m, la cresta a ``h/tan α``, la berma de 5 m a 410 m, el pie siguiente a ``a = h/tan α + B`` y el
        terreno a 460 m tras seis bancos."""
        crest = 10 / SQRT3
        found = hand.stair([0.0, crest / 2, crest, crest + 2.5, hand.RUN_M, hand.RUN_M + crest, 200.0])
        expected = [400.0, 405.0, 410.0, 410.0, 410.0, 420.0, 460.0]
        self.assertLess(float(np.max(np.abs(found - expected))), TOL_M)


class PitTest(unittest.TestCase):
    def test_distance_to_the_floor(self) -> None:
        """RF-032-04: la distancia al fondo de CE-032-01: 0 dentro, la perpendicular a un lado y la euclídea a un vértice."""
        pit = hand.ce01_pit()
        found = pit.distance(np.array([(30.0, 50.0), (30.0, -7.0), (-3.0, -4.0)]))
        self.assertLess(float(np.max(np.abs(found - [0.0, 7.0, 5.0]))), TOL_M)

    def test_the_floor_must_be_convex_and_counterclockwise(self) -> None:
        """RF-032-04: un fondo horario o cóncavo no es de este oráculo."""
        with self.assertRaises(ValueError):
            hand.PolygonPit(np.array(hand.CE01_FLOOR[::-1]))
        with self.assertRaises(ValueError):
            hand.PolygonPit(np.array([(0.0, 0.0), (10.0, 0.0), (5.0, 1.0), (10.0, 10.0), (0.0, 10.0)]))

    def test_lowest_on_a_disc(self) -> None:
        """RF-032-13: la cota más baja de un círculo es la de la distancia al fondo menos el radio (o el fondo)."""
        pit = hand.ce01_pit()
        self.assertAlmostEqual(pit.lowest_on_disc((30.0, -20.0), 4.0), float(hand.stair(16.0)), delta=TOL_M)
        self.assertEqual(pit.lowest_on_disc((30.0, -3.0), 4.0), hand.FLOOR_Z_M)
        wall = hand.StraightWall(benches=2, wide_berm_m=40.0)
        self.assertEqual(wall.lowest_on_disc((0.0, 20.0), 10.0), 410.0)
        self.assertAlmostEqual(wall.lowest_on_disc((0.0, 14.0), 10.0), 400.0 + 4.0 * SQRT3, delta=TOL_M)

    def test_wide_berm_wall(self) -> None:
        """RF-032-13: la pared con berma ancha: la cara hasta 410 m, 40 m de berma y la cara siguiente."""
        wall = hand.StraightWall(benches=2, wide_berm_m=40.0)
        crest = 10 / SQRT3
        found = wall.surface(np.array([(0.0, -1.0), (0.0, crest), (0.0, crest + 39.0), (0.0, crest + 40.0 + crest / 2), (0.0, 99.0)]))
        self.assertLess(float(np.max(np.abs(found - [400.0, 410.0, 410.0, 415.0, 420.0]))), TOL_M)


class GeneralFaceTest(unittest.TestCase):
    """La cara general de la corta sin rampa (RF-032-04 con la DIFF-032c, spec 0.4)."""

    pit = hand.ce01_pit()
    distances = np.linspace(0.0, 75.0, 3001)
    points = np.column_stack([np.full_like(distances, 30.0), -distances])
    """Al sur del lado sur del fondo de CE-032-01, a ``D`` = 0 a 75 m de él."""

    def test_widen_joins_the_feet(self) -> None:
        """RF-032-04 (DIFF-032c): en «ampliar», la de los pies: ``z₀ + (h/a)·D`` (a la cota de cada pie en ``k·a``), nunca por encima de ``S`` (se
        separa de ella ``h·B/a`` = 4,641 m como mucho, en cada cresta), y la cara del último banco y el terreno más allá de su pie."""
        found = self.pit.general(self.points, "widen")
        surface = self.pit.surface(self.points)
        self.assertLessEqual(float(np.max(found - surface)), TOL_M)
        feet = np.arange(6) * hand.RUN_M
        self.assertLess(float(np.max(np.abs(self.pit.general(np.column_stack([np.full(6, 30.0), -feet]), "widen") - (400.0 + 10.0 * np.arange(6))))),
                        TOL_M)
        below = self.distances <= 5 * hand.RUN_M
        self.assertLess(float(np.max(np.abs(found[below] - (400.0 + hand.GENERAL_SLOPE * self.distances[below])))), TOL_M)
        self.assertLess(float(np.max(np.abs(found[~below] - surface[~below]))), TOL_M)
        self.assertAlmostEqual(float(np.max(surface - found)), hand.BERM_M * hand.GENERAL_SLOPE, delta=0.01)

    def test_inside_joins_the_crests(self) -> None:
        """RF-032-04 (DIFF-032c): en «dentro», la de las crestas: la cara del primer banco hasta su cresta y luego ``z₀ + (h/a)·(D + B)`` (a la
        cota de cada cresta en ``k·a + h/tan α``) hasta la coronación, nunca por debajo de ``S``."""
        found = self.pit.general(self.points, "inside")
        surface = self.pit.surface(self.points)
        self.assertGreaterEqual(float(np.min(found - surface)), -TOL_M)
        crests = np.arange(6) * hand.RUN_M + 10.0 / SQRT3
        at = self.pit.general(np.column_stack([np.full(6, 30.0), -crests]), "inside")
        self.assertLess(float(np.max(np.abs(at - (410.0 + 10.0 * np.arange(6))))), TOL_M)
        first = self.distances <= 10.0 / SQRT3
        self.assertLess(float(np.max(np.abs(found[first] - surface[first]))), TOL_M)

    def test_one_bench_is_the_wall_itself(self) -> None:
        """RF-032-04 (DIFF-032c): con un solo banco, las dos caras generales son la pared misma (los casos de CE-032-03 y 05)."""
        one = hand.PolygonPit(np.array(hand.CE01_FLOOR), benches=1)
        for mode in ("widen", "inside"):
            with self.subTest(modo=mode):
                self.assertLess(float(np.max(np.abs(one.general(self.points, mode) - one.surface(self.points)))), TOL_M)
        with self.assertRaises(ValueError):
            one.general(self.points, "fuera")

    def test_the_seat_on_it_does_not_jump_the_berms(self) -> None:
        """RF-032-04 (DIFF-032c), CE-032-01: el asiento de CE-032-01 en la cara general tiene la curva de nivel a ``D = (z − 400)·a/h`` del fondo
        en todas sus estaciones (sin el salto de berma de la cara escalonada); el borde, 0,5 m más allá por la normal; y toda la banda en desmonte."""
        seat = hand.ce01_seat()
        self.assertLess(float(np.max(np.abs(self.pit.distance(seat.contour) - (seat.z - 400.0) / hand.GENERAL_SLOPE))), 1e-9)
        self.assertLess(float(np.max(np.abs(np.hypot(*(seat.edge - seat.contour).T) - hand.MARGIN_M))), 1e-9)
        for points in (seat.edge, seat.axis, seat.axis + hand.WIDTH_M / 2 * seat.normal):
            self.assertTrue(bool(np.all(self.pit.surface(points) >= seat.z - 1e-9)))


class GradeTest(unittest.TestCase):
    def test_grade_with_an_intermediate_and_a_final_landing(self) -> None:
        """RF-032-06: de 400 a 409 m al 10 % con un rellano de 20 m a 405 m y uno final de 25 m: 90 m con pendiente, 135 m de eje, la cota
        tope alcanzada exacta y horizontal en los rellanos."""
        grade = hand.Grade(Fraction(400), Fraction(409), Fraction(1, 10), ((Fraction(405), Fraction(20)),), Fraction(25))
        self.assertEqual(grade.breakpoints(), ((0, 400), (50, 405), (70, 405), (110, 409), (135, 409)))
        self.assertEqual((grade.ramp_m, grade.landings_m, grade.axis_m), (90, 20, 135))
        self.assertEqual([grade.z(Fraction(s)) for s in (0, 25, 50, 60, 70, 90, 110, 120, 500)],
                         [400, Fraction(805, 2), 405, 405, 405, 407, 409, 409, 409])
        self.assertLess(float(np.max(np.abs(grade.z(np.array([25.0, 60.0, 90.0])) - [402.5, 405.0, 407.0]))), TOL_M)
        self.assertEqual(grade.crossings([Fraction(405), Fraction(409)]), (50, 110))

    def test_ce01_grade_reaches_each_berm_every_100_m(self) -> None:
        """RF-032-06, CE-032-01: 40 m al 10 % son 400 m; las bermas 410, 420 y 430 y la cota tope 440, a 100, 200, 300 y 400 m."""
        grade = hand.ce01_grade()
        self.assertEqual(grade.axis_m, 400)
        self.assertEqual(grade.crossings([Fraction(410), Fraction(420), Fraction(430), Fraction(440)]), (100, 200, 300, 400))

    def test_rejects_bad_grades(self) -> None:
        """RF-032-03: la cota tope no por encima de la de arranque, la pendiente no positiva o un rellano fuera de las cotas."""
        for args in ((Fraction(400), Fraction(400)), (Fraction(400), Fraction(410), Fraction(0)),
                     (Fraction(400), Fraction(410), Fraction(1, 10), ((Fraction(415), Fraction(5)),))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                hand.Grade(*args)

    def test_vertical_curve(self) -> None:
        """RF-032-07: con ``kv`` = 100 m, el paso del 10 % al rellano (``Δg = −0,1``) es una parábola de 10 m centrada en el vértice: igual a
        las tangentes en sus extremos (404,5 y 405 m) y ``|Δg|·L/8`` = 0,125 m por debajo del vértice en su centro; fuera, la rasante."""
        grade = hand.Grade(Fraction(400), Fraction(409), Fraction(1, 10), ((Fraction(405), Fraction(20)),))
        kv = Fraction(100)
        self.assertEqual(grade.z_kv(Fraction(45), kv), Fraction(809, 2))
        self.assertEqual(grade.z_kv(Fraction(50), kv), Fraction(405) - Fraction(1, 8))
        self.assertEqual(grade.z_kv(Fraction(55), kv), 405)
        self.assertEqual(grade.z_kv(Fraction(30), kv), 403)
        step = Fraction(1, 1000)
        slope_in = (grade.z_kv(Fraction(45) + step, kv) - grade.z_kv(Fraction(45), kv)) / step
        self.assertLess(abs(slope_in - Fraction(1, 10)), Fraction(1, 10000))
        with self.assertRaises(ValueError):
            grade.z_kv(Fraction(50), Fraction(1000))


class PlaneSeatTest(unittest.TestCase):
    """El asiento sobre un plano inclinado de 60° con la guía recta y paralela a su rumbo: ``s = q·σ``, ``q = √(300/299)``."""

    face = hand.PlaneFace(origin=(0.0, 0.0), rock=(0.0, 1.0))
    guide = ((0.0, 2.0), (100.0, 2.0))
    grade = hand.Grade(Fraction(400), Fraction(420))

    def test_widen_matches_the_closed_form(self) -> None:
        """RF-032-04 (DIFF-032a): en «ampliar», el borde del lado del hueco en la curva de nivel más 0,5 m y el eje 4 m más allá: el desvío
        ``2,5 + (z − 400)/tan α`` y la abscisa ``q·σ``, a ≤ 10⁻⁹ m en las 21 estaciones."""
        found = hand.seat(self.guide, self.face.surface, self.grade, deviation_m=10.0, rock="left")
        s, z, offset = hand.plane_seat_by_formula(found.sigma, z_start=400.0, offset0_m=2.5)
        self.assertEqual(len(found.sigma), 21)
        for got, want in ((found.s, s), (found.z, z), (found.offset, offset), (found.axis[:, 1], 2.0 + offset), (found.axis[:, 0], found.sigma)):
            self.assertLess(float(np.max(np.abs(got - want))), TOL_M)
        self.assertLess(float(np.max(np.abs(self.face.surface(found.contour) - found.z))), TOL_M)
        self.assertLess(float(np.max(np.abs(found.edge[:, 1] - found.contour[:, 1] - 0.5))), TOL_M)
        self.assertAlmostEqual(hand.DRIFT_Q, 1.0 / math.sqrt(1.0 - (0.1 / SQRT3) ** 2), delta=1e-15)

    def test_inside_matches_the_closed_form(self) -> None:
        """RF-032-04 (DIFF-032a y DIFF-032b): en «dentro», el borde del lado de la roca 0,5 m **hacia el hueco** de la curva de nivel y el eje
        4 m más allá: el desvío ``−6,5 + (z − 400)/tan α``."""
        found = hand.seat(self.guide, self.face.surface, self.grade, deviation_m=10.0, rock="left", mode="inside")
        s, z, offset = hand.plane_seat_by_formula(found.sigma, z_start=400.0, offset0_m=-6.5)
        self.assertLess(float(np.max(np.abs(found.offset - offset))), TOL_M)
        self.assertLess(float(np.max(np.abs(found.z - z))), TOL_M)
        self.assertLess(float(np.max(np.abs(found.edge[:, 1] - found.contour[:, 1] + 0.5))), TOL_M)

    def test_shifting_the_guide_along_its_normal_gives_the_same_axis(self) -> None:
        """RF-032-04, CE-032-02: la guía desplazada 3 m por su normal hacia el hueco (dentro de un desvío de 12 m) da el mismo eje a ≤ 10⁻⁹ m."""
        moved = ((0.0, -1.0), (100.0, -1.0))
        first = hand.seat(self.guide, self.face.surface, self.grade, deviation_m=12.0, rock="left")
        second = hand.seat(moved, self.face.surface, self.grade, deviation_m=12.0, rock="left")
        self.assertLess(float(np.max(np.abs(first.axis - second.axis))), TOL_M)
        self.assertLess(float(np.max(np.abs(first.z - second.z))), TOL_M)

    def test_rejects_with_the_deviation_it_would_need(self) -> None:
        """RF-032-04, CE-032-02: con 3 m de desvío no se asienta; hace falta el de la última estación, ``2,5 + 10·q/tan α``."""
        with self.assertRaises(hand.SeatRejected) as caught:
            hand.seat(self.guide, self.face.surface, self.grade, deviation_m=3.0, rock="left")
        self.assertEqual(caught.exception.station, 20)
        self.assertAlmostEqual(caught.exception.needed_m, 2.5 + 10.0 * hand.DRIFT_Q / SQRT3, delta=TOL_M)
        self.assertEqual(tuple(caught.exception.point), (100.0, 2.0))

    def test_stations_follow_the_017_rule(self) -> None:
        """RF-032-04: ``0, w, 2w, …`` y la última en el extremo, sin repetirla; en un vértice, la normal es la bisectriz."""
        self.assertEqual(list(hand.stations_for(12.0, 5.0)), [0.0, 5.0, 10.0, 12.0])
        self.assertEqual(list(hand.stations_for(10.0, 5.0)), [0.0, 5.0, 10.0])
        sigma, points, normals = hand.guide_stations(((0.0, 0.0), (10.0, 0.0), (10.0, 10.0)), 5.0, "right")
        self.assertEqual(list(sigma), [0.0, 5.0, 10.0, 15.0, 20.0])
        self.assertLess(float(np.max(np.abs(normals[2] - np.array([1.0, -1.0]) / math.sqrt(2.0)))), 1e-15)
        self.assertLess(float(np.max(np.abs(normals[0] - [0.0, -1.0]))), 1e-15)
        self.assertLess(float(np.max(np.abs(points[3] - [10.0, 5.0]))), 1e-15)


class SwitchbackTest(unittest.TestCase):
    def test_right_angle_with_round_radii(self) -> None:
        """RF-032-13: Ri = 10, W = 8 y Δ = 2 dan ``Re`` = 16 m; a 90° la tangente es 16 m, el arco ``8π`` y el centro ``(−16, ±16)``."""
        left = hand.switchback((0.0, 0.0), (-50.0, 0.0), (0.0, 50.0), inner_m=10.0, width_m=8.0, widening_m=2.0)
        self.assertEqual((left.radius_m, left.outer_m), (16.0, 20.0))
        self.assertAlmostEqual(left.tangent_m, 16.0, delta=TOL_M)
        self.assertAlmostEqual(left.arc_m, 8 * math.pi, delta=TOL_M)
        self.assertLess(float(np.max(np.abs(left.center - [-16.0, 16.0]))), TOL_M)
        self.assertLess(float(np.max(np.abs(left.end - [0.0, 16.0]))), TOL_M)
        right = hand.switchback((0.0, 0.0), (-50.0, 0.0), (0.0, -50.0), inner_m=10.0, width_m=8.0, widening_m=2.0)
        self.assertLess(float(np.max(np.abs(right.center - [-16.0, -16.0]))), TOL_M)
        self.assertAlmostEqual(hand.switchback_band_area(left), 75 * math.pi, delta=TOL_M)

    def test_150_degrees_of_ce03(self) -> None:
        """RF-032-13, CE-032-03: a 150°, ``T = 16·tan 75° = 16·(2 + √3)``, el arco ``16·5π/6 = 40π/3`` y la isla a 16 m de la entrada."""
        sb = hand.ce03_switchback()
        self.assertAlmostEqual(math.degrees(sb.deflection_rad), 150.0, delta=1e-9)
        self.assertAlmostEqual(sb.tangent_m, 16 * (2 + SQRT3), delta=TOL_M)
        self.assertAlmostEqual(sb.arc_m, 40 * math.pi / 3, delta=TOL_M)
        self.assertLess(float(np.max(np.abs(np.hypot(*(sb.center - sb.end)) - 16.0))), TOL_M)
        self.assertLess(float(np.max(np.abs(sb.center - [100 - 16 * (2 + SQRT3), 28.0]))), TOL_M)
        self.assertAlmostEqual(hand.switchback_band_area(sb), 125 * math.pi, delta=TOL_M)

    def test_hairpin(self) -> None:
        """RF-032-13: la revuelta de 180° entre tramos antiparalelos a 32 m: ``π·Re = 16π``; un vértice sin giro o de 180°, no."""
        self.assertAlmostEqual(hand.hairpin_arc(10.0, 8.0, 2.0), 16 * math.pi, delta=TOL_M)
        for after in ((100.0, 0.0), (-100.0, 0.0)):
            with self.subTest(after=after), self.assertRaises(ValueError):
                hand.switchback((0.0, 0.0), (-50.0, 0.0), after, inner_m=10.0, width_m=8.0, widening_m=2.0)


class BulbTest(unittest.TestCase):
    """T29: la revuelta en bombilla del oráculo (``bulb``, ``bulb_distance``, ``bulb_band_area``)."""

    @staticmethod
    def round_case(sign: float = 1.0) -> object:
        """``Re`` = 16 m, ``Rc`` = 14 m y el centro a 16 m del vértice con ``sen(θ/2) = 1/4``: ``h`` = 4 m, ``h + Rc`` = 18 y ``Re + Rc``
        = 30 (el triángulo 3-4-5: el tramo que recorre la contracurva a lo largo del tramo, 24 m)."""
        deflection = math.pi - 2 * math.asin(0.25)
        after = (100 * math.cos(deflection), sign * 100 * math.sin(deflection))
        return hand.bulb((0.0, 0.0), (-100.0, 0.0), after, inner_m=10.0, width_m=8.0, widening_m=2.0, reverse_m=14.0, distance_m=16.0)

    def test_round_numbers(self) -> None:
        """RF-032-13: el centro en ``(−4√15, 4)``, la tangente ``4√15 + 24``, la contracurva gira ``acos(3/5)``, el arco principal
        ``|δ| + 2·acos(3/5)``, el eje deja el tramo en ``(−4√15 − 24, 0)`` y entra en el arco principal en ``(−4√15 − 12,8; −5,6)``; a la
        derecha, lo simétrico."""
        sb = self.round_case()
        root = 4 * math.sqrt(15.0)
        self.assertEqual((sb.radius_m, sb.reverse_radius_m), (16.0, 14.0))
        self.assertAlmostEqual(sb.offset_m, 4.0, delta=TOL_M)
        self.assertAlmostEqual(sb.tangent_m, root + 24.0, delta=TOL_M)
        self.assertAlmostEqual(sb.reverse_rad, math.acos(0.6), delta=1e-12)
        self.assertAlmostEqual(sb.sweep_rad, abs(sb.deflection_rad) + 2 * math.acos(0.6), delta=1e-12)
        self.assertAlmostEqual(sb.arc_m, 16 * sb.sweep_rad, delta=TOL_M)
        self.assertAlmostEqual(sb.reverse_m, 14 * math.acos(0.6), delta=TOL_M)
        for found, expected in ((sb.center, (-root, 4.0)), (sb.entry, (-root - 24.0, 0.0)), (sb.start, (-root - 12.8, -5.6)),
                                (sb.reverse_centers[0], (-root - 24.0, -14.0))):
            self.assertLess(float(np.max(np.abs(np.asarray(found) - expected))), TOL_M)
        right = self.round_case(-1.0)
        for found, expected in ((right.center, (-root, -4.0)), (right.start, (-root - 12.8, 5.6))):
            self.assertLess(float(np.max(np.abs(np.asarray(found) - expected))), TOL_M)

    def test_tangencies(self) -> None:
        """RF-032-13: cada contracurva es tangente a su tramo (su centro a ``Rc`` del punto donde el eje lo deja, en la normal) y, por fuera,
        al círculo principal (``|Q − C| = Re + Rc``, el punto de contacto en los dos círculos); el arco principal lleva de ``start`` a ``end``
        girando ``ψ``; el tramo de salida, a la tangente del vértice."""
        for sb in (self.round_case(), self.round_case(-1.0), hand.ce03_bulb()):
            c = np.asarray(sb.center)
            sign = math.copysign(1.0, sb.deflection_rad)
            for q, point in zip(sb.reverse_centers, (sb.start, sb.end)):
                self.assertAlmostEqual(float(np.hypot(*(q - c))), sb.radius_m + sb.reverse_radius_m, delta=TOL_M)
                self.assertAlmostEqual(float(np.hypot(*(point - q))), sb.reverse_radius_m, delta=TOL_M)
                self.assertAlmostEqual(float(np.hypot(*(point - c))), sb.radius_m, delta=TOL_M)
            rel = np.asarray(sb.start) - c
            turn = sign * sb.sweep_rad
            turned = c + [rel[0] * math.cos(turn) - rel[1] * math.sin(turn), rel[0] * math.sin(turn) + rel[1] * math.cos(turn)]
            self.assertLess(float(np.hypot(*(turned - sb.end))), TOL_M)
            q1 = np.asarray(sb.reverse_centers[0]) - sb.entry
            self.assertAlmostEqual(float(np.hypot(*q1)), sb.reverse_radius_m, delta=TOL_M)

    def test_the_single_arc_is_its_limit(self) -> None:
        """RF-032-13: con el centro a ``Re/sen(θ/2)`` del vértice, la bombilla es el arco único de CE-032-03 (sin contracurvas)."""
        single = hand.ce03_switchback()
        half = (math.pi - abs(single.deflection_rad)) / 2
        sb = hand.bulb(hand.CE03_VERTEX, hand.CE03_BEFORE, hand.CE03_AFTER, inner_m=10.0, width_m=8.0, widening_m=2.0, reverse_m=15.0,
                       distance_m=16.0 / math.sin(half))
        self.assertAlmostEqual(sb.reverse_rad, 0.0, delta=1e-7)
        for name in ("tangent_m", "arc_m"):
            self.assertAlmostEqual(getattr(sb, name), getattr(single, name), delta=1e-6)
        for found, expected in ((sb.center, single.center), (sb.start, single.start), (sb.end, single.end), (sb.entry, single.start)):
            self.assertLess(float(np.hypot(*(np.asarray(found) - expected))), 1e-6)

    def test_the_rule_of_the_centre(self) -> None:
        """T29: a 150° (CE-032-03) el centro va a ``Re`` del vértice (el arco principal pasa por él; las bandas de los tramos ya quedan a
        20,6 m); a 175° (la bombilla de CE-032-03), más lejos, donde los ejes de los dos tramos quedan a ``W`` = 8 m al dejarlos: la tangente,
        ``W/(2·sen 2,5°)`` = 91,70 m; un giro suave (20°), sin bombilla."""
        sb = hand.bulb(hand.CE03_VERTEX, hand.CE03_BEFORE, hand.CE03_AFTER, inner_m=10.0, width_m=8.0, widening_m=2.0, reverse_m=15.0)
        self.assertEqual(sb.distance_m, 16.0)
        self.assertGreater(float(np.hypot(*(np.asarray(sb.entry) - sb.exit_point))), 20.6)
        tight = hand.ce03_bulb()
        self.assertGreater(tight.distance_m, 16.0)
        self.assertAlmostEqual(float(np.hypot(*(np.asarray(tight.entry) - tight.exit_point))), 8.0, delta=1e-9)
        self.assertAlmostEqual(tight.tangent_m, 4.0 / math.sin(math.radians(2.5)), delta=1e-9)
        self.assertAlmostEqual(tight.tangent_m, 91.702, delta=1e-3)
        with self.assertRaises(ValueError):
            hand.bulb_distance(math.radians(80.0), 16.0, 15.0, 8.0)

    def test_band_area(self) -> None:
        """RF-032-13: la corona del arco principal y ``W`` de ancho en las contracurvas."""
        sb = self.round_case()
        expected = sb.sweep_rad / 2 * (20.0 ** 2 - 10.0 ** 2) + 2 * math.acos(0.6) * 14.0 * 8.0
        self.assertAlmostEqual(hand.bulb_band_area(sb), expected, delta=TOL_M)


class BandAndChecksTest(unittest.TestCase):
    def test_band_areas(self) -> None:
        """RF-032-14: el apartadero y el rellano final, rectángulos (15 × 4 = 60 m²; 25 × 12,5 = 312,5 m²)."""
        self.assertEqual(hand.rectangle_area(15.0, 4.0), 60.0)
        self.assertEqual(hand.rectangle_area(25.0, 12.5), 312.5)

    def test_fill_wedge_against_a_sum(self) -> None:
        """RF-032-16, CE-032-04: el terraplén de una banda de 8 m que sube al 10 % 60 m desde una berma llana, con 0,5 m de tolerancia: desde
        los 5 m, 55 m y 1.430 m³; igual a la suma por franjas de 1 mm a ≤ 10⁻⁶ relativo."""
        found = hand.fill_wedge(8.0, 0.1, 60.0, 0.5)
        self.assertEqual((found.start_m, found.length_m), (5.0, 55.0))
        self.assertAlmostEqual(found.volume_m3, 1430.0, delta=1e-9)
        s = np.arange(0.0005, 60.0, 0.001)
        height = 0.1 * s
        self.assertAlmostEqual(float(np.sum(np.where(height > 0.5, height, 0.0))) * 0.001 * 8.0 / 1430.0, 1.0, delta=1e-6)
        self.assertEqual(hand.fill_wedge(8.0, 0.1, 4.0, 0.5).volume_m3, 0.0)

    def test_band_outside_a_limit(self) -> None:
        """RF-032-17, CE-032-04: la banda de 60 m bajo un terreno a 410 m, cortada a 50 m: 10 m, 80 m² y ``8·(10·10 − 0,1·1.100/2)`` = 360 m³."""
        self.assertEqual(hand.band_outside(8.0, 0.1, 400.0, 410.0, 50.0, 60.0), (10.0, 80.0, 360.0))


class InsertionTest(unittest.TestCase):
    """La inserción dentro de un banco con una banda a nivel (``g = 0``), lejos de sus extremos: forma cerrada por metro."""

    wall = hand.StraightWall(benches=1)

    def level_band(self, y_axis: float, z: float = 405.0) -> hand.BandPiece:
        return hand.axis_pieces(np.array([(-100.0, y_axis), (300.0, y_axis)]), np.array([z, z]))[0]

    def test_inside_leaves_w_times_height(self) -> None:
        """RF-032-11: en «dentro», la banda a 405 m con su borde de la roca en la curva de nivel deja ``W·(z − z₀)`` = 40 m³ por metro: la cara
        trasladada ``W`` hacia el hueco (100 m de pared: 4.000 m³ a ≤ 10⁻⁴), y no excava nada."""
        band = self.level_band(5.0 / SQRT3 - 4.0)
        cut, left = hand.volume_m3([band], self.wall.surface, mode="inside", terrain_z=410.0, window=(0.0, -20.0, 100.0, 5.0), step_m=0.1)
        self.assertEqual(cut, 0.0)
        self.assertAlmostEqual(left / 4000.0, 1.0, delta=1e-4)

    def test_a_turnout_cuts_its_width_times_the_wall(self) -> None:
        """RF-032-09, RF-032-14: en «ampliar», un apartadero de 4 m a lo largo de la banda a 405 m retranquea la cara de encima 4 m: ``A·(zT −
        z)`` = 20 m³ por metro (100 m: 2.000 m³ a ≤ 10⁻⁴), y la cara arranca en el borde, sin escalón (lo más alto junto a él es la banda)."""
        y_axis = 5.0 / SQRT3 + 0.5 + 4.0
        band = self.level_band(y_axis)
        turnout = hand.rectangle_piece((-100.0, y_axis + 4.0), (1.0, 0.0), 400.0, 4.0, 405.0)
        window = (0.0, 0.0, 100.0, 25.0)
        plain, _ = hand.volume_m3([band], self.wall.surface, mode="widen", terrain_z=410.0, window=window, step_m=0.1)
        wider, _ = hand.volume_m3([band, turnout], self.wall.surface, mode="widen", terrain_z=410.0, window=window, step_m=0.1)
        self.assertAlmostEqual((wider - plain) / 2000.0, 1.0, delta=1e-4)
        near = hand.inserted(np.array([(50.0, y_axis + 4.001), (50.0, y_axis + 4.0 + 1.0)]), [band], self.wall.surface, mode="widen",
                             terrain_z=410.0)
        self.assertLess(float(np.max(np.abs(near - [405.0 + 0.001 * SQRT3, 405.0 + SQRT3]))), 1e-9)

    def test_wall_axis_equals_the_station_seat(self) -> None:
        """RF-032-04: sin rellanos, el eje continuo de la pared (:func:`wall_axis`) pasa por las estaciones del asiento a ≤ 10⁻⁹ m."""
        grade = hand.CE05_GRADE
        seat = hand.seat(((0.0, -2.0), (100.0, -2.0)), self.wall.surface, grade, deviation_m=10.0, rock="left", mode="inside",
                         margin_m=0.0)
        points, zs, ss = hand.wall_axis(grade, x_start=0.0, mode="inside", margin_m=0.0)
        inside = seat.s <= float(ss[-1]) + 1e-9
        y = np.interp(seat.axis[inside, 0], points[:, 0], points[:, 1])
        self.assertLess(float(np.max(np.abs(seat.axis[inside, 1] - y))), TOL_M)
        self.assertAlmostEqual(float(ss[-1]), 80.0, delta=1e-12)
        self.assertAlmostEqual(float(points[-1, 0]), 80.0 / hand.DRIFT_Q, delta=TOL_M)


if __name__ == "__main__":
    unittest.main()
