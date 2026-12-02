# SPDX-License-Identifier: GPL-3.0-or-later
"""La rasante de una rampa por guía (spec 032, T06; HU-032-1; RF-032-06, 07 y 08; plan 032 §5.4, A4).

``pit_guide_axis.level_line`` da la rasante sobre la abscisa del eje: ``z₀ + g·s`` fuera de los rellanos; cada rellano intermedio,
horizontal y de su longitud, desde donde la rasante alcanza su cota (o desde su abscisa); el rellano final, a la cota tope; más allá, la
cota tope hasta el final del eje; y, con ``kv_m``, cada cambio de pendiente con un acuerdo parabólico de longitud ``kv·|Δg|`` centrado en el
vértice. ``guide_axis`` la pone **sobre la abscisa del eje con curvas** (``fit_curves``, T05; no la cota interpolada de ``plan_of_line``,
N-9) y comprueba el eje con las reglas del eje 3D de la 017 (RF-017-18: pendiente entre estaciones ≤ pd, media ≤ pm), sin corregirlo; la
media que pasa de pm pide la confirmación de RF-017-17 (``pit_ramp.confirm_mean``, la de la 018). ``seat`` acepta esa rasante (sin
acuerdos) como la provisional del asiento (A2).

El oráculo es ``tests/support/pit_guide_hand.py`` (``Grade``, en racionales, y ``seat``). Las guías no cruzan ninguna berma (N-9: el salto
de berma de CE-032-01 está pendiente de Samuel). Valores de prueba, inventados.
"""

from __future__ import annotations

import math
import unittest
from fractions import Fraction

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender

messages = import_geoblender("design.messages")
params = import_geoblender("design.params")
pit_guide = import_geoblender("design.pit_guide")
pit_ramp = import_geoblender("design.pit_ramp")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
provenance = import_geoblender("design.provenance")
axis_mod = import_geoblender("design.pit_guide_axis")
road_profiles = import_geoblender("design.road_profiles")

NAME = "RAMPA_GUIA"
CODE = "rampa_guia"
LAYER = "guias_rampa"
MM = 1e-3
TOL_M = 1e-9
FAR = np.array([500000.0, 4400000.0])
"""Un origen lejano (UTM, 4,4 Mm al norte): el resultado no cambia (ADR-0005)."""

Landing = pit_ramp_def.Landing
FinalLanding = pit_ramp_def.FinalLanding


def profile(max_pct: float = 12.0, mean_pct: float = 10.0) -> object:
    """Un perfil de pista de prueba: pd y pm pedidas, w = 5 m, R = 30 m y Rmín = 15 m."""
    return road_profiles.RoadProfile("pista_rampa", "PISTA_RAMPA", 4.5, 3.0, 1.25, 2.5, max_pct, hand.STATION_M, mean_pct, 30.0,
                                     hand.CE01_RMIN_M, 53.0, 31.0, 48.0, "Pista de transporte")


def guide_of(points: object, top: float, numbers: tuple[int, ...] | None = None) -> object:
    found = np.array(points, dtype=np.float64)
    found.flags.writeable = False
    return pit_guide.Guide(NAME, 1, found, numbers or tuple(range(1, len(found) + 1)), hand.FLOOR_Z_M, float(top), CODE)


def nowhere(s: float) -> tuple[float, float]:
    """El lugar de una abscisa para la rasante sola (sin eje): el origen."""
    return 0.0, 0.0


def line(top: float = 409.0, landings: tuple = (), final: object = None, kv: float | None = None, length: float | None = None,
         start: float = hand.FLOOR_Z_M, gradient: float = 10.0) -> object:
    return axis_mod.level_line(start, top, gradient, landings=landings, final_landing=final, kv_m=kv, length_m=length, ramp=NAME, code=CODE,
                               place=nowhere)


def oracle(top: int = 409, landings: tuple = (), final: Fraction = Fraction(0)) -> object:
    return hand.Grade(Fraction(400), Fraction(top), hand.GRADIENT, tuple((Fraction(z), Fraction(n)) for z, n in landings), final)


SAMPLES = np.linspace(-5.0, 160.0, 3301)
"""Abscisas de comparación (cada 5 cm), antes del comienzo y más allá del final incluidas."""


class LevelLineTest(unittest.TestCase):
    """RF-032-06: la rasante con rellanos, frente a la de a mano (``Grade``, exacta en racionales)."""

    def test_gradient_intermediate_and_final_landing(self) -> None:
        """RF-032-06: de 400 a 409 m al 10 % con un rellano de 20 m a 405 m y uno final de 25 m: 90 m con pendiente, 135 m de eje; la cota
        de cada abscisa iguala la de a mano a ≤ 10⁻⁹ m (y a 1 mm, lo que pide la spec) y la tope se alcanza exacta a 110 m."""
        found = line(landings=(Landing(20.0, level=405.0),), final=FinalLanding(25.0, 12.5))
        hand_line = oracle(landings=((405, 20),), final=Fraction(25))
        self.assertLess(float(np.max(np.abs(found.at(SAMPLES) - hand_line.z(SAMPLES)))), TOL_M)
        self.assertEqual((found.ramp_m, found.landings_m, found.final_m, found.end_m), (90.0, 20.0, 25.0, 135.0))
        self.assertEqual(found.length_m, 135.0)
        self.assertEqual(found.top_station_m, 110.0)
        self.assertEqual(float(found.at(np.array([110.0]))[0]), 409.0)
        self.assertEqual(float(found.at(np.array([135.0]))[0]), 409.0)
        self.assertEqual([(item.number, item.start_m, item.length_m, item.level_m, item.final) for item in found.landings],
                         [(1, 50.0, 20.0, 405.0, False), (0, 110.0, 25.0, 409.0, True)])
        self.assertEqual(found.curves, ())

    def test_a_landing_by_abscissa_is_the_same_as_by_level(self) -> None:
        """RF-032-01 y 06: el rellano a la abscisa 50 m es el de la cota 405 m (la rasante llega a 405 m a 50 m)."""
        by_level = line(landings=(Landing(20.0, level=405.0),))
        by_station = line(landings=(Landing(20.0, station=50.0),))
        self.assertTrue(np.array_equal(by_level.at(SAMPLES), by_station.at(SAMPLES)))
        self.assertEqual(by_station.landings[0].level_m, 405.0)

    def test_landings_in_any_order_go_by_abscissa(self) -> None:
        """RF-032-06: dos rellanos, uno por abscisa (a 20 m, cota 402 m) y otro por cota (406 m), dados al revés: van por su abscisa
        (numerados como se dieron) y la rasante iguala la de a mano."""
        found = line(landings=(Landing(10.0, level=406.0), Landing(5.0, station=20.0)))
        hand_line = oracle(landings=((402, 5), (406, 10)))
        self.assertLess(float(np.max(np.abs(found.at(SAMPLES) - hand_line.z(SAMPLES)))), TOL_M)
        self.assertEqual([(item.number, item.start_m) for item in found.landings], [(2, 20.0), (1, 65.0)])
        self.assertEqual(found.top_station_m, 105.0)

    def test_beyond_the_ramp_the_axis_stays_at_the_top(self) -> None:
        """RF-032-06: un eje de 120 m con 90 m de rampa sigue a la cota tope hasta su final (``length_m``)."""
        found = line(length=120.0)
        self.assertEqual(found.length_m, 120.0)
        self.assertEqual(found.end_m, 90.0)
        self.assertLess(float(np.max(np.abs(found.at(SAMPLES) - oracle(final=Fraction(30)).z(SAMPLES)))), TOL_M)

    def test_an_axis_too_short_is_rejected(self) -> None:
        """RF-032-06: la cota tope tiene que alcanzarse con la pendiente g: un eje de 130 m para 90 m de rampa, 20 de rellano y 25 de rellano
        final (135 m) se rechaza con la longitud, la necesaria, el desnivel, la pendiente y el lugar del final del eje; nada se corrige."""
        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.level_line(400.0, 409.0, 10.0, landings=(Landing(20.0, level=405.0),), final_landing=FinalLanding(25.0, 12.5), kv_m=None,
                                length_m=130.0, ramp=NAME, code=CODE, place=lambda s: (1000.0 + s, 2000.0))
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_axis_short")
        self.assertEqual(error.field, params.pitramp_key(CODE, params.PitRampParam.LEVELS))
        values = error.values
        self.assertEqual((values["length"], values["needed"], values["start"], values["value"]), (130.0, 135.0, 400.0, 409.0))
        self.assertEqual((values["landings"], values["final"], values["gradient"]), (20.0, 25.0, 10.0))
        self.assertEqual((values["x"], values["y"]), (1130.0, 2000.0))

    def test_a_landing_out_of_place_is_rejected(self) -> None:
        """RF-032-06, RF-032-15: un rellano que empieza dentro del anterior (a 60 m, cuando el de 405 m acaba a 70 m) o donde la rasante ya
        llegó a la tope (a 95 m) se rechaza con su número, su abscisa, su cota, el intervalo admitido y el lugar."""
        cases = (((Landing(20.0, level=405.0), Landing(5.0, station=60.0)), 2, 60.0, 70.0, 110.0),
                 ((Landing(5.0, station=95.0),), 1, 95.0, 0.0, 90.0))
        for landings, number, station, low, high in cases:
            with self.subTest(rellano=number, abscisa=station), self.assertRaises(messages.DesignError) as caught:
                axis_mod.level_line(400.0, 409.0, 10.0, landings=landings, final_landing=None, kv_m=None, length_m=None, ramp=NAME, code=CODE,
                                    place=lambda s: (s, -s))
            error = caught.exception
            self.assertEqual(error.code, "des.pit_guide_landing_place")
            self.assertEqual(error.field, params.pitramp_key(CODE, params.PitRampParam.LANDINGS))
            values = error.values
            self.assertEqual((values["landing"], values["station"], values["low"], values["high"]), (number, station, low, high))
            self.assertEqual((values["x"], values["y"]), (station, -station))


class VerticalCurveTest(unittest.TestCase):
    """RF-032-07 (D-6): con ``kv_m``, los acuerdos parabólicos, frente a los de a mano (``Grade.z_kv``, exactos)."""

    def test_curves_equal_the_hand_ones(self) -> None:
        """RF-032-07: con Kv = 100 m, los cuatro cambios de pendiente (al entrar y salir del rellano de 405 m, al llegar a la tope y al
        rellano final) son parábolas de 10 m centradas en el vértice; la cota iguala la de a mano a ≤ 10⁻⁹ m, la pendiente no pasa de g
        (≤ pd) y las longitudes de los acuerdos se dan."""
        found = line(landings=(Landing(20.0, level=405.0),), final=FinalLanding(25.0, 12.5), kv=100.0)
        hand_line = oracle(landings=((405, 20),), final=Fraction(25))
        samples = np.linspace(0.0, 135.0, 2701)
        expected = np.array([float(hand_line.z_kv(Fraction(value), Fraction(100))) for value in samples])
        self.assertLess(float(np.max(np.abs(found.at(samples) - expected))), TOL_M)
        self.assertEqual([(curve.station_m, curve.length_m, curve.level_m) for curve in found.curves],
                         [(50.0, 10.0, 405.0), (70.0, 10.0, 405.0), (110.0, 10.0, 409.0)])
        self.assertEqual([(curve.gradient_in_pct, curve.gradient_out_pct) for curve in found.curves], [(10.0, 0.0), (0.0, 10.0), (10.0, 0.0)])
        slope = np.diff(found.at(samples)) / np.diff(samples)
        self.assertLessEqual(float(np.max(np.abs(slope))), 0.1 + TOL_M)
        self.assertEqual(float(found.at(np.array([135.0]))[0]), 409.0)
        self.assertLess(float(np.max(np.abs(found.at(samples, curves=False) - hand_line.z(samples)))), TOL_M)

    def test_without_kv_there_are_no_curves(self) -> None:
        """D-6: sin Kv, la rasante es poligonal, como en la 017."""
        self.assertEqual(line(landings=(Landing(20.0, level=405.0),), kv=None).curves, ())

    def test_a_curve_that_does_not_fit_is_rejected(self) -> None:
        """RF-032-07, RF-032-15: con Kv = 300 m el acuerdo de 30 m no cabe en el rellano de 20 m: rechazo con la abscisa, la cota, la longitud
        que necesita, la que cabe, el Kv que cabría y el lugar; no se cambia Kv por su cuenta."""
        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.level_line(400.0, 409.0, 10.0, landings=(Landing(20.0, level=405.0),), final_landing=None, kv_m=300.0, length_m=None,
                                ramp=NAME, code=CODE, place=lambda s: (s, 7.0))
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_vertical_curve")
        self.assertEqual(error.field, params.pitramp_key(CODE, params.PitRampParam.KV))
        values = error.values
        self.assertEqual((values["value"], values["station"], values["z"], values["needed"], values["available"], values["kv_max"]),
                         (300.0, 50.0, 405.0, 30.0, 20.0, 200.0))
        self.assertEqual((values["x"], values["y"]), (50.0, 7.0))


class SeatWithLandingsTest(unittest.TestCase):
    """A2 con A4: la rasante con rellanos es la provisional del asiento, frente al asiento de a mano con la misma ``Grade``."""

    def test_the_seat_follows_the_landing(self) -> None:
        """RF-032-04 y 06: en la pared de un banco (``StraightWall``; roca al norte), una guía recta hacia el este a 7 m del pie, de 400 a
        409 m al 10 % con un rellano de 20 m a 405 m (el de CE-032-03): el eje asentado, su abscisa y su cota igualan las de a mano a ≤ 1 mm;
        en el rellano el eje va paralelo al pie."""
        guide = guide_of(((0.0, 7.0), (130.0, 7.0)), 409.0)
        levels = line(landings=(Landing(20.0, level=405.0),))
        found = axis_mod.seat(guide, hand.CE03_BENCH_WALL.surface, gradient_pct=10.0, deviation_m=3.0, margin_m=hand.MARGIN_M,
                              half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M, levels=levels.at)
        expected = hand.seat(np.array(guide.points), hand.CE03_BENCH_WALL.surface, hand.CE03_GRADE, deviation_m=3.0, rock="left")
        self.assertLess(float(np.max(np.hypot(*(np.asarray(found.axis) - expected.axis).T))), MM)
        self.assertLess(float(np.max(np.abs(np.asarray(found.s) - expected.s))), MM)
        self.assertLess(float(np.max(np.abs(np.asarray(found.z) - expected.z))), MM)
        flat = (np.asarray(found.z) == 405.0)
        self.assertGreaterEqual(int(flat.sum()), 4)
        self.assertLess(float(np.ptp(np.asarray(found.axis)[flat, 1])), MM)

    def test_without_levels_the_seat_is_unchanged(self) -> None:
        """T04: sin ``levels``, la rasante del asiento es ``z₀ + g·s`` hasta la tope, como antes."""
        guide = guide_of(((0.0, 7.0), (130.0, 7.0)), 409.0)
        kwargs = {"gradient_pct": 10.0, "deviation_m": 3.0, "margin_m": hand.MARGIN_M, "half_width_m": hand.WIDTH_M / 2, "mode": "widen",
                  "station_m": hand.STATION_M}
        plain = axis_mod.seat(guide, hand.CE03_BENCH_WALL.surface, **kwargs)
        given = axis_mod.seat(guide, hand.CE03_BENCH_WALL.surface, levels=line().at, **kwargs)
        self.assertTrue(np.array_equal(np.asarray(plain.axis), np.asarray(given.axis)))
        self.assertTrue(np.array_equal(np.asarray(plain.z), np.asarray(given.z)))


class GuideAxisTest(unittest.TestCase):
    """RF-032-06, 07 y 08: la rasante sobre la abscisa del eje con curvas (A4, N-9) y la comprobación de la 017."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.guide = guide_of(hand.CE01_GUIDE[:3], 409.0)
        cls.seat = axis_mod.seat(cls.guide, hand.ce01_pit().surface, gradient_pct=10.0, deviation_m=hand.CE01_DEVIATION_M,
                                 margin_m=hand.MARGIN_M, half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M)
        cls.curved = axis_mod.fit_curves(cls.guide, cls.seat, profile(), margin_m=hand.MARGIN_M, layer=LAYER)

    def axis(self, road: object = None, **kwargs: object) -> object:
        return axis_mod.guide_axis(self.guide, self.curved, profile() if road is None else road, gradient_pct=10.0, **kwargs)

    def test_levels_on_the_abscissa_of_the_curved_axis(self) -> None:
        """RF-032-06, N-9: el eje con curvas (tres curvas, más corto que el asentado) lleva en cada estación la cota de la rasante en **su**
        abscisa, igual a la de a mano a ≤ 1 mm (a 10⁻⁹ m), no la cota interpolada de ``plan_of_line`` (que difiere 16 cm); la tope, 409 m,
        se alcanza exacta a 90 m y sigue hasta el final del eje."""
        found = self.axis()
        run = self.curved.runs[0]
        self.assertTrue(np.array_equal(found.stations, run.stations))
        self.assertTrue(np.array_equal(found.points, run.points))
        self.assertEqual(found.length_m, self.curved.length_m)
        extra = Fraction(self.curved.length_m) - 90
        expected = oracle(final=extra).z(found.stations)
        self.assertLess(float(np.max(np.abs(found.z - expected))), TOL_M)
        self.assertLess(float(np.max(np.abs(found.z - expected))), MM)
        self.assertEqual(float(found.z[0]), 400.0)
        self.assertEqual(float(found.z[-1]), 409.0)
        self.assertTrue(np.array_equal(found.z[found.stations >= 90.0], np.full(int(np.sum(found.stations >= 90.0)), 409.0)))
        self.assertGreater(float(np.max(np.abs(found.z - self.curved.lines[0].levels))), 0.1)
        line3 = found.line
        self.assertEqual(line3.shape, (len(found.stations), 3))
        self.assertFalse(line3.flags.writeable)

    def test_landing_and_curves_on_the_axis(self) -> None:
        """RF-032-06 y 07: con un rellano de 5 m a 404 m y Kv = 50 m, la cota en cada estación del eje con curvas es la de a mano
        (``z_kv``) a ≤ 10⁻⁹ m."""
        found = self.axis(landings=(Landing(5.0, level=404.0),), kv_m=50.0)
        extra = Fraction(self.curved.length_m) - 95
        hand_line = oracle(landings=((404, 5),), final=extra)
        expected = np.array([float(hand_line.z_kv(Fraction(value), Fraction(50))) for value in found.stations])
        self.assertLess(float(np.max(np.abs(found.z - expected))), TOL_M)
        self.assertEqual(len(found.levels.curves), 3)
        self.assertEqual(float(found.z[-1]), 409.0)

    def test_the_axis_too_short_for_the_final_landing_is_rejected_at_its_end(self) -> None:
        """RF-032-06: un rellano final más largo de lo que queda de eje se rechaza en el final del eje (su lugar, absoluto)."""
        with self.assertRaises(messages.DesignError) as caught:
            self.axis(final_landing=FinalLanding(30.0, 10.0))
        values = caught.exception.values
        self.assertEqual(caught.exception.code, "des.pit_guide_axis_short")
        self.assertAlmostEqual(values["length"], self.curved.length_m, delta=1e-3)
        self.assertEqual(values["needed"], 120.0)
        end = self.curved.runs[0].points[-1]
        self.assertEqual((values["x"], values["y"]), (round(float(end[0]), 2), round(float(end[1]), 2)))

    def test_mean_within_pm_needs_no_confirmation(self) -> None:
        """RF-032-08 (RF-017-17 y 18): pd = 12 % y pm = 10 %: con g = 10 % y el eje horizontal al final, la media no pasa de pm; ningún tramo
        pasa de pd; ``pit_ramp.confirm_mean`` (la de la 018) no pide nada. Los avisos son los de las curvas (radio reducido)."""
        found = self.axis()
        self.assertFalse(found.mean_exceeded)
        self.assertLess(found.mean_gradient_pct, 10.0)
        self.assertAlmostEqual(found.mean_gradient_pct, 900.0 / found.length_m, delta=1e-9)
        self.assertAlmostEqual(found.max_gradient_pct, 10.0, delta=1e-9)
        self.assertEqual({notice.code for notice in found.notices}, {"des.road_radius_reduced"})
        self.assertIsNone(pit_ramp.confirm_mean(found))

    def test_mean_over_pm_asks_for_confirmation(self) -> None:
        """RF-032-08 (RF-017-17): con pm = 8 % la media pasa: aviso ``des.pit_ramp_mean_gradient`` con la media, el límite y los tramos más
        empinados (abscisa y lugar); la corta no se crea sin la confirmación (``des.pit_ramp_mean_over``) y con ella, sí; el eje no cambia."""
        road = profile(12.0, 8.0)
        found = self.axis(road)
        self.assertTrue(found.mean_exceeded)
        notice = next(item for item in found.notices if item.code == "des.pit_ramp_mean_gradient")
        self.assertEqual((notice.values["entity"], notice.values["limit"]), (NAME, 8.0))
        self.assertAlmostEqual(notice.values["mean"], found.mean_gradient_pct, delta=1e-9)
        self.assertTrue(notice.values["stretches"])
        with self.assertRaises(messages.DesignError) as caught:
            pit_ramp.confirm_mean(found)
        self.assertEqual(caught.exception.code, "des.pit_ramp_mean_over")
        confirmation = provenance.ramp_confirmation(CODE, found.mean_gradient_pct, "acceso de prueba", "ingeniero", "2026-12-02T10:00:00Z")
        self.assertIs(pit_ramp.confirm_mean(found, confirmation), confirmation)
        self.assertTrue(np.array_equal(found.z, self.axis().z))

    def test_stretches_over_pd_are_warned_not_corrected(self) -> None:
        """RF-032-08 (RF-017-18): con pd = 9 % (por debajo de g, que la definición ya rechaza), cada tramo con pendiente avisa
        ``des.pit_guide_gradient`` con su abscisa, su pendiente, el límite y su lugar; la rasante no se corrige."""
        found = self.axis(profile(9.0, 10.0))
        warned = [item for item in found.notices if item.code == "des.pit_guide_gradient"]
        steep = np.flatnonzero(np.diff(found.z) / np.diff(found.stations) > 0.09 + 1e-9)
        self.assertEqual([item.values["station"] for item in warned], [float(found.stations[i]) for i in steep])
        first = warned[0].values
        self.assertEqual((first["entity"], first["limit"]), (NAME, 9.0))
        self.assertAlmostEqual(first["gradient"], 10.0, delta=1e-9)
        self.assertEqual((first["x"], first["y"]), (float(found.points[steep[0], 0]), float(found.points[steep[0], 1])))
        self.assertTrue(np.array_equal(found.z, self.axis().z))

    def test_far_from_the_origin_the_same_levels(self) -> None:
        """ADR-0005: la misma rampa a 4,4 Mm al norte da las mismas cotas."""
        pit = hand.ce01_pit()

        def face(points: np.ndarray) -> np.ndarray:
            return pit.surface(np.asarray(points) - FAR)

        guide = guide_of(np.array(hand.CE01_GUIDE[:3]) + FAR, 409.0)
        seated = axis_mod.seat(guide, face, gradient_pct=10.0, deviation_m=hand.CE01_DEVIATION_M, margin_m=hand.MARGIN_M,
                               half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M)
        curved = axis_mod.fit_curves(guide, seated, profile(), margin_m=hand.MARGIN_M, layer=LAYER)
        found = axis_mod.guide_axis(guide, curved, profile(), gradient_pct=10.0)
        self.assertLess(float(np.max(np.abs(found.z - self.axis().z))), MM)
        self.assertLess(float(np.max(np.hypot(*(found.points - FAR - self.axis().points).T))), MM)


class SwitchbackRunsTest(unittest.TestCase):
    """A4 con A3: un eje partido en un vértice de revuelta (la revuelta en sí es de la T07) lleva la rasante por la abscisa del eje entero."""

    def test_the_abscissa_runs_through_both_runs(self) -> None:
        """RF-032-06: los dos tramos del giro de 150° de CE-032-03 (sin redondear) dan una sola abscisa creciente, sin repetir la estación
        del vértice, de 0 a 200 m, y la cota de la rasante (400 → 409 m al 10 %, rellano de 20 m a 405 m) en ella."""
        points = np.array((hand.CE03_BEFORE, hand.CE03_VERTEX, hand.CE03_AFTER))
        legs = np.diff(points, axis=0)
        sigma = np.arange(0.0, 200.0 + 1e-9, hand.STATION_M)
        leg = np.minimum((sigma // 100.0).astype(int), 1)
        along = points[leg] + ((sigma - 100.0 * leg) / 100.0)[:, None] * legs[leg]
        level = np.full(len(sigma), 410.0)
        normal = np.zeros_like(along)
        seated = axis_mod.Seat(sigma, along, normal, along, along, along, np.zeros(len(sigma)), sigma.copy(), level, 1, "right", "widen")
        guide = guide_of(points, 409.0, (1, 2, 3))
        curved = axis_mod.fit_curves(guide, seated, profile(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=(2,))
        found = axis_mod.guide_axis(guide, curved, profile(), gradient_pct=10.0, landings=(Landing(20.0, level=405.0),))
        self.assertEqual(len(curved.runs), 2)
        self.assertTrue(bool(np.all(np.diff(found.stations) > 0.0)))
        self.assertEqual(len(found.stations), 41)
        self.assertAlmostEqual(float(found.stations[-1]), 200.0, delta=1e-6)
        self.assertTrue(np.array_equal(found.points[20], np.asarray(hand.CE03_VERTEX)))
        expected = oracle(landings=((405, 20),), final=Fraction(found.length_m) - 110).z(found.stations)
        self.assertLess(float(np.max(np.abs(found.z - expected))), TOL_M)
        self.assertEqual(float(found.z[-1]), 409.0)


if __name__ == "__main__":
    unittest.main()
