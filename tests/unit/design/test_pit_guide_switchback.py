# SPDX-License-Identifier: GPL-3.0-or-later
"""La revuelta en rellano de una rampa por guía (spec 032, T07; HU-032-3; RF-032-13 y 15; CE-032-03, la parte de la revuelta; plan 032
§5.4, A4).

En el vértice marcado como revuelta, el eje es un **arco de radio de eje** ``Re = Ri + W/2 + Δ`` tangente a los dos tramos que llegan a él
(tangente ``T = Re·tan(|δ|/2)``, longitud ``Re·|δ|``, centro del lado de la isla) con la pendiente ``g_r`` de la revuelta (0 % = rellano);
la isla, el círculo de radio ``Ri`` con ese centro, cae sobre la berma de debajo. ``pit_guide_axis.switchback_turns`` forma los arcos sobre
el eje con curvas (``fit_curves``, que se parte en el vértice), ``guide_axis`` los mete en el eje entero con su rasante y
``check_switchbacks`` comprueba la isla y el límite. Los rechazos (RF-032-15) dicen cuál, por qué, la medida necesaria y la disponible y el
lugar. ``seat`` asienta una guía que se invierte con el lado de la roca de cada tramo entre revueltas.

El oráculo es ``tests/support/pit_guide_hand.py`` (``switchback``, ``StraightWall.lowest_on_disc``, ``Grade``, ``seat``). Las guías no
cruzan ninguna berma (N-9). Valores de prueba, inventados.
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
pit_ramp_def = import_geoblender("design.pit_ramp_def")
road_axis = import_geoblender("design.road_axis")
axis_mod = import_geoblender("design.pit_guide_axis")
road_profiles = import_geoblender("design.road_profiles")

NAME = "RAMPA_GUIA"
CODE = "rampa_guia"
LAYER = "guias_rampa"
MM = 1e-3
TOL_M = 1e-9
SQRT3 = math.sqrt(3.0)
FAR = np.array([500000.0, 4400000.0])
"""Un origen lejano (UTM, 4,4 Mm al norte): el resultado no cambia (ADR-0005)."""
SWITCHBACKS_FIELD = params.pitramp_key(CODE, params.PitRampParam.SWITCHBACKS)
BERMS = (400.0, 410.0, 420.0)
"""Las cotas de las bermas de la pared de CE-032-03 (con el fondo)."""

Switchbacks = pit_ramp_def.Switchbacks


def profile(minimum_m: float = hand.CE01_RMIN_M) -> object:
    """Un perfil de pista de prueba: pd 12 %, pm 10 %, w = 5 m, R = 30 m y el Rmín pedido."""
    return road_profiles.RoadProfile("pista_rampa", "PISTA_RAMPA", 4.5, 3.0, 1.25, 2.5, 12.0, hand.STATION_M, 10.0, max(30.0, minimum_m),
                                     minimum_m, 53.0, 31.0, 48.0, "Pista de transporte")


def guide_of(points: object, start: float, top: float, numbers: tuple[int, ...] | None = None) -> object:
    found = np.array(points, dtype=np.float64)
    found.flags.writeable = False
    return pit_guide.Guide(NAME, 1, found, numbers or tuple(range(1, len(found) + 1)), float(start), float(top), CODE)


def flat_seat(points: object, z: float = 410.0) -> object:
    """Un asiento sintético (sin cara): el eje es la guía misma por las estaciones de la 017 (con el vértice de la revuelta entre ellas)."""
    guide = np.array(points, dtype=np.float64)
    legs = np.diff(guide, axis=0)
    lengths = np.hypot(*legs.T)
    cum = np.concatenate([[0.0], np.cumsum(lengths)])
    sigma = np.union1d(np.asarray(road_axis.stations_for(float(cum[-1]), hand.STATION_M)), cum[1:-1])
    leg = np.clip(np.searchsorted(cum, sigma, side="right") - 1, 0, len(legs) - 1)
    axis = guide[leg] + ((sigma - cum[leg]) / lengths[leg])[:, None] * legs[leg]
    axis[-1] = guide[-1]
    normal = np.zeros_like(axis)
    return axis_mod.Seat(sigma, axis, normal, axis, axis, axis, np.zeros(len(sigma)), sigma.copy(), np.full(len(sigma), z), 1, "right", "widen")


def ce03(*, inner: float = hand.CE03_INNER_M, widening: float = hand.CE03_WIDENING_M, gradient: float = 0.0) -> object:
    return Switchbacks((2,), inner, widening, gradient)


class Case:
    """El giro de 150° a la izquierda de CE-032-03 (dos tramos de 100 m; ``shift``, el mismo desplazado en ``y``; ``mirror``, simétrico
    respecto de ``y = 0``: giro a la derecha; ``origin``, trasladado): la rasante al 10 % entra en la revuelta a 410 m (la cota de arranque
    se elige para ello con la tangente de a mano) y llega a la tope, 414 m, antes del final del eje."""

    def __init__(self, *, shift: float = 0.0, mirror: bool = False, origin: np.ndarray | None = None, legs: float = 100.0,
                 top: float = 414.0) -> None:
        sign = -1.0 if mirror else 1.0
        before, vertex = np.array(hand.CE03_BEFORE), np.array(hand.CE03_VERTEX)
        after = vertex + legs / 100.0 * (np.array(hand.CE03_AFTER) - vertex)
        before = vertex + legs / 100.0 * (before - vertex)
        points = np.array([before, vertex, after]) + [0.0, shift]
        points[:, 1] *= sign
        self.hand = hand.switchback(points[1], points[0], points[2], inner_m=hand.CE03_INNER_M, width_m=hand.WIDTH_M,
                                    widening_m=hand.CE03_WIDENING_M)
        self.points = points + (0.0 if origin is None else origin)
        self.origin = np.zeros(2) if origin is None else origin
        self.start = 410.0 - 0.1 * (legs - self.hand.tangent_m)
        self.guide = guide_of(self.points, self.start, top)
        self.seat = flat_seat(self.points)
        self.curved = axis_mod.fit_curves(self.guide, self.seat, profile(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=(2,))

    def turns(self, switchbacks: object = None, road: object = None) -> tuple:
        return axis_mod.switchback_turns(self.guide, self.curved, profile() if road is None else road, ce03() if switchbacks is None
                                         else switchbacks, half_width_m=hand.WIDTH_M / 2)

    def axis(self, gradient: float = 0.0, **kwargs: object) -> object:
        turns = self.turns(ce03(gradient=gradient))
        return axis_mod.guide_axis(self.guide, self.curved, profile(), gradient_pct=10.0, turns=turns, **kwargs)


class SwitchbackArcTest(unittest.TestCase):
    """RF-032-13, CE-032-03: la revuelta de 150° con Ri = 10 m, Δ = 2 m y W = 8 m frente a la de a mano."""

    def test_radius_tangent_arc_and_centre_equal_the_hand_ones(self) -> None:
        """RF-032-13, CE-032-03: ``Re = Ri + W/2 + Δ = 16`` m, tangente ``16·(2 + √3)`` = 59,713 m, arco ``40π/3`` = 41,888 m, el giro de
        150° a la izquierda, el centro de la isla ``(100 − T, 28)`` y los puntos de tangencia, a ≤ 1 mm (a 10⁻⁹ m) de los de a mano; lo mismo
        a la derecha (simétrico) y a 4,4 Mm al norte."""
        for name, case in (("izquierda", Case()), ("derecha", Case(mirror=True)), ("lejos", Case(origin=FAR))):
            with self.subTest(caso=name):
                (turn,) = case.turns()
                sb = case.hand
                self.assertEqual((turn.vertex, turn.radius_m, turn.inner_m, turn.widening_m, turn.half_width_m), (2, 16.0, 10.0, 2.0, 4.0))
                self.assertEqual(turn.outer_m, sb.outer_m)
                self.assertAlmostEqual(turn.deflection_rad, sb.deflection_rad, delta=TOL_M)
                self.assertAlmostEqual(turn.tangent_m, sb.tangent_m, delta=TOL_M)
                self.assertAlmostEqual(turn.tangent_m, 59.7128, delta=1e-4)
                self.assertAlmostEqual(turn.arc_m, 40 * math.pi / 3, delta=TOL_M)
                for found, expected in ((turn.center, sb.center), (turn.start, sb.start), (turn.end, sb.end),
                                        (turn.corner, np.asarray(hand.CE03_VERTEX) * [1, -1 if name == "derecha" else 1])):
                    self.assertLess(float(np.hypot(*(np.asarray(found) - case.origin - expected))), TOL_M)
                self.assertAlmostEqual(turn.start_m, 100.0 - sb.tangent_m, delta=TOL_M)
                self.assertAlmostEqual(turn.end_m, turn.start_m + turn.arc_m, delta=TOL_M)
                self.assertFalse(np.asarray(turn.center).flags.writeable)

    def test_the_axis_runs_through_the_arc(self) -> None:
        """RF-032-13: el eje entero es el primer tramo hasta la tangencia, el arco y el segundo desde la otra tangencia: ``2·(100 − T) + Re·δ``
        m, con estaciones cada 5 m y la última en su extremo (las de la 017); las del arco están a ``Re`` del centro y las de los tramos, en
        sus rectas; el eje empieza y acaba en la guía."""
        case = Case()
        found = case.axis()
        (turn,) = found.turns
        sb = case.hand
        length = 2 * (100.0 - sb.tangent_m) + sb.arc_m
        self.assertAlmostEqual(found.length_m, length, delta=TOL_M)
        self.assertTrue(np.array_equal(found.stations, road_axis.stations_for(found.length_m, hand.STATION_M)))
        s = found.stations
        on_arc = (s >= turn.start_m) & (s <= turn.end_m)
        self.assertGreaterEqual(int(on_arc.sum()), 8)
        self.assertLess(float(np.max(np.abs(np.hypot(*(found.points[on_arc] - sb.center).T) - 16.0))), TOL_M)
        before = s < turn.start_m
        self.assertLess(float(np.max(np.abs(found.points[before, 1] - 12.0))), TOL_M)
        self.assertLess(float(np.max(np.abs(found.points[before, 0] - s[before]))), TOL_M)
        after = s > turn.end_m
        line = np.asarray(hand.CE03_AFTER) - np.asarray(hand.CE03_VERTEX)
        rel = found.points[after] - np.asarray(hand.CE03_VERTEX)
        self.assertLess(float(np.max(np.abs(rel[:, 0] * line[1] - rel[:, 1] * line[0]))) / 100.0, TOL_M)
        self.assertLess(float(np.max(np.hypot(*np.diff(found.points, axis=0).T))), hand.STATION_M + TOL_M)
        self.assertLess(float(np.hypot(*(found.points[0] - case.points[0]))), TOL_M)
        self.assertLess(float(np.hypot(*(found.points[-1] - case.points[-1]))), TOL_M)

    def test_levels_in_a_landing_and_with_a_gradient(self) -> None:
        """RF-032-13, CE-032-03: la revuelta entra a 410 m y sale a 410 m en rellano (0 %) y a ``410 + 0,05·40π/3`` = 412,094 m al 5 %, a
        ≤ 1 mm (a 10⁻⁹ m); la cota de cada estación es la de a mano (``Grade`` con la revuelta como un tramo de su pendiente) y la tope,
        414 m, se alcanza con g = 10 % después de la revuelta."""
        case = Case()
        sb = case.hand
        for gradient, out in ((0.0, 410.0), (5.0, 410.0 + 0.05 * 40 * math.pi / 3)):
            with self.subTest(pendiente=gradient):
                found = case.axis(gradient)
                (turn,) = found.turns
                self.assertEqual(turn.gradient_pct, gradient)
                self.assertAlmostEqual(turn.level_in_m, 410.0, delta=TOL_M)
                self.assertAlmostEqual(turn.level_out_m, out, delta=TOL_M)
                self.assertAlmostEqual(turn.level_out_m, (410.0, 412.0944)[gradient > 0], delta=1e-4)
                start, arc = Fraction(100.0 - sb.tangent_m), Fraction(sb.arc_m)
                expected = np.array([float(self.hand_level(value, start, arc, Fraction(case.start), gradient)) for value in found.stations])
                self.assertLess(float(np.max(np.abs(found.z - expected))), TOL_M)
                self.assertEqual(float(found.z[-1]), 414.0)
                self.assertAlmostEqual(found.levels.top_station_m, float(start + arc) + (414.0 - out) / 0.1, delta=1e-9)

    @staticmethod
    def hand_level(s: float, start: Fraction, arc: Fraction, z0: Fraction, gradient_pct: float) -> Fraction:
        """La rasante a mano: ``z₀ + g·s`` hasta la revuelta, ``g_r`` en ella y ``g`` después, hasta la tope (414 m)."""
        g, gr = Fraction(1, 10), Fraction(gradient_pct) / 100
        x = Fraction(s)
        if x <= start:
            z = z0 + g * x
        elif x <= start + arc:
            z = z0 + g * start + gr * (x - start)
        else:
            z = z0 + g * start + gr * arc + g * (x - start - arc)
        return min(z, Fraction(414))

    def test_the_island_lies_on_the_berm_below(self) -> None:
        """RF-032-13, CE-032-03: la isla (centro a 28 m, radio 10 m) cae entera sobre la berma ancha de 410 m de la pared de a mano: la
        comprobación no rechaza nada."""
        case = Case()
        found = case.axis()
        self.assertEqual(hand.CE03_WALL.lowest_on_disc(case.hand.center, hand.CE03_INNER_M), 410.0)
        self.assertIsNone(axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=BERMS, tolerance_m=0.0))

    def test_the_hand_hairpin_is_the_limit_of_the_arc(self) -> None:
        """RF-032-13: el arco de 179° (casi la revuelta de 180° de a mano entre dos tramos antiparalelos a ``2·Re``) mide casi ``π·Re``."""
        before, vertex = (-2000.0, 0.0), (0.0, 0.0)
        turn = math.radians(179.0)
        after = (vertex[0] - 2000.0 * math.cos(math.pi - turn), 2000.0 * math.sin(math.pi - turn))
        guide = guide_of((before, vertex, after), 400.0, 420.0)
        curved = axis_mod.fit_curves(guide, flat_seat((before, vertex, after)), profile(), margin_m=hand.MARGIN_M, layer=LAYER,
                                     switchbacks=(2,))
        (found,) = axis_mod.switchback_turns(guide, curved, profile(), ce03(), half_width_m=hand.WIDTH_M / 2)
        self.assertAlmostEqual(found.arc_m, 16.0 * turn, delta=TOL_M)
        self.assertLess(abs(found.arc_m - hand.hairpin_arc(10.0, 8.0, 2.0)), 0.3)


class BulbCase:
    """Una revuelta en bombilla (T29) sobre un asiento sintético (la guía misma): por defecto la de CE-032-03 a 175° (dos tramos de 150 m
    casi paralelos, como dos de una misma cara; ``mirror``, simétrica: a la derecha; ``origin``, trasladada); ``points``, otros tres puntos.
    La rasante al 10 % entra en el arco principal a 410 m (la cota de arranque se elige para ello con la bombilla de a mano)."""

    def __init__(self, *, mirror: bool = False, origin: np.ndarray | None = None, points: object = None, top: float = 414.0) -> None:
        base = np.array(points if points is not None else (hand.CE03_BULB_BEFORE, hand.CE03_BULB_VERTEX, hand.CE03_BULB_AFTER))
        if mirror:
            base[:, 1] *= -1.0
        self.hand = hand.bulb(base[1], base[0], base[2], inner_m=hand.CE03_INNER_M, width_m=hand.WIDTH_M, widening_m=hand.CE03_WIDENING_M,
                              reverse_m=hand.CE01_RMIN_M)
        self.origin = np.zeros(2) if origin is None else np.asarray(origin, dtype=np.float64)
        self.points = base + self.origin
        self.leg_m = float(np.hypot(*(base[1] - base[0])))
        self.arc_start_m = self.leg_m - self.hand.tangent_m + self.hand.reverse_m
        self.start = 410.0 - 0.1 * self.arc_start_m
        self.guide = guide_of(self.points, self.start, top)
        self.curved = axis_mod.fit_curves(self.guide, flat_seat(self.points), profile(), margin_m=hand.MARGIN_M, layer=LAYER,
                                          switchbacks=(2,))

    def turns(self, gradient: float = 0.0) -> tuple:
        return axis_mod.switchback_turns(self.guide, self.curved, profile(), ce03(gradient=gradient), half_width_m=hand.WIDTH_M / 2)

    def axis(self, gradient: float = 0.0) -> object:
        return axis_mod.guide_axis(self.guide, self.curved, profile(), gradient_pct=10.0, turns=self.turns(gradient))


class BulbTest(unittest.TestCase):
    """RF-032-13 (T29): donde la tangente del arco único no cabe, la revuelta es una **bombilla**: el arco principal de radio ``Re``
    alrededor de un centro en la bisectriz interior del vértice, unido a cada tramo por una contracurva de radio Rmín, frente a la de a mano
    (``hand.bulb``)."""

    def test_a_175_degree_switchback_forms_as_a_bulb(self) -> None:
        """RF-032-13, CE-032-03: la revuelta de 175° entre dos tramos de 150 m (el arco único pediría 366,5 m de tangente: antes de la T29,
        rechazada) se forma: ``Re`` = 16 m ≥ Rmín = 15 m, contracurvas de Rmín, la tangente (91,70 m), los giros, los arcos, el centro de la
        isla y los cuatro puntos de tangencia, a ≤ 1 mm (a 10⁻⁹ m) de los de a mano; a la izquierda, a la derecha y a 4,4 Mm al norte (a
        10⁻⁶ m: allí las direcciones de los tramos llevan el redondeo de las coordenadas, ~10⁻⁹ m, y la tangente de un giro de 175° lo
        multiplica por ~1/sen²(2,5°))."""
        for name, case, tol in (("izquierda", BulbCase(), TOL_M), ("derecha", BulbCase(mirror=True), TOL_M),
                                ("lejos", BulbCase(origin=FAR), 1e-6)):
            with self.subTest(caso=name):
                (turn,) = case.turns()
                sb = case.hand
                self.assertEqual((turn.radius_m, turn.reverse_radius_m), (16.0, hand.CE01_RMIN_M))
                self.assertGreaterEqual(turn.radius_m, profile().min_radius_m)
                self.assertTrue(turn.bulb)
                for field, expected in (("deflection_rad", sb.deflection_rad), ("reverse_rad", sb.reverse_rad), ("tangent_m", sb.tangent_m),
                                        ("arc_m", sb.arc_m), ("reverse_m", sb.reverse_m), ("total_m", sb.total_m)):
                    self.assertAlmostEqual(getattr(turn, field), expected, delta=tol, msg=field)
                self.assertAlmostEqual(turn.sweep_rad, math.copysign(sb.sweep_rad, sb.deflection_rad), delta=tol)
                self.assertAlmostEqual(turn.tangent_m, 91.702, delta=MM)
                for found, expected in ((turn.center, sb.center), (turn.entry_point, sb.entry), (turn.start, sb.start), (turn.end, sb.end),
                                        (turn.exit_point, sb.exit_point), (turn.reverse_centers[0], sb.reverse_centers[0]),
                                        (turn.reverse_centers[1], sb.reverse_centers[1])):
                    self.assertLess(float(np.hypot(*(np.asarray(found) - case.origin - expected))), tol)
                self.assertAlmostEqual(turn.entry_m, case.leg_m - sb.tangent_m, delta=tol)
                self.assertAlmostEqual(turn.start_m, case.arc_start_m, delta=tol)
                self.assertAlmostEqual(turn.exit_m, turn.entry_m + sb.total_m, delta=tol)

    def test_the_axis_runs_through_the_bulb(self) -> None:
        """RF-032-13: el eje entero es el tramo de llegada hasta donde lo deja, la contracurva, el arco principal, la otra contracurva y el
        tramo de salida: ``2·(150 − T) + 2·Rc·φ + Re·ψ`` m, con estaciones cada 5 m (las de la 017); las de cada contracurva, a ``Rc`` de su
        centro, y las del arco principal, a ``Re`` del de la isla; el eje no da saltos ni pasa del vértice."""
        case = BulbCase()
        found = case.axis()
        (turn,) = found.turns
        sb = case.hand
        self.assertAlmostEqual(found.length_m, 2 * (case.leg_m - sb.tangent_m) + sb.total_m, delta=TOL_M)
        self.assertTrue(np.array_equal(found.stations, road_axis.stations_for(found.length_m, hand.STATION_M)))
        s, points = found.stations, np.asarray(found.points)
        for lo, hi, centre, radius in ((turn.entry_m, turn.start_m, sb.reverse_centers[0], hand.CE01_RMIN_M),
                                       (turn.start_m, turn.end_m, sb.center, 16.0), (turn.end_m, turn.exit_m, sb.reverse_centers[1], hand.CE01_RMIN_M)):
            mine = (s >= lo) & (s <= hi)
            self.assertGreaterEqual(int(mine.sum()), 2)
            self.assertLess(float(np.max(np.abs(np.hypot(*(points[mine] - centre).T) - radius))), TOL_M)
        before = s < turn.entry_m
        self.assertLess(float(np.max(np.abs(points[before, 1] - 20.0))), TOL_M)
        self.assertLess(float(np.max(np.hypot(*np.diff(points, axis=0).T))), hand.STATION_M + TOL_M)
        self.assertGreater(float(np.min(points[:, 0])), -TOL_M)
        self.assertLess(float(np.max(points[:, 0])), hand.CE03_BULB_VERTEX[0])
        self.assertLess(float(np.hypot(*(points[-1] - case.points[-1]))), TOL_M)

    def test_levels_with_the_gradient_of_the_stretch_in_the_reverse_curves(self) -> None:
        """RF-032-13: la pendiente de la revuelta ``g_r`` va en el arco principal (entra a 410 m y sale a 410 m en rellano y a
        ``410 + 0,05·Re·ψ`` al 5 %); las contracurvas llevan la del tramo (10 %): la cota de cada estación iguala la de a mano a 10⁻⁹ m."""
        case = BulbCase()
        sb = case.hand
        for gradient in (0.0, 5.0):
            with self.subTest(pendiente=gradient):
                found = case.axis(gradient)
                (turn,) = found.turns
                self.assertAlmostEqual(turn.level_in_m, 410.0, delta=TOL_M)
                self.assertAlmostEqual(turn.level_out_m, 410.0 + gradient / 100.0 * sb.arc_m, delta=TOL_M)
                start, arc = Fraction(case.arc_start_m), Fraction(sb.arc_m)
                expected = [float(SwitchbackArcTest.hand_level(value, start, arc, Fraction(case.start), gradient)) for value in found.stations]
                self.assertLess(float(np.max(np.abs(found.z - np.array(expected)))), TOL_M)
                self.assertEqual(float(found.z[-1]), 414.0)

    def test_the_island_lies_on_the_berm_below(self) -> None:
        """RF-032-13, CE-032-03: la isla de la bombilla (centro a 22,9 m, radio 10 m) cae entera sobre la berma ancha de 410 m; y la banda
        del arco principal (de Ri a ``Re + W/2``, por los ψ = 284,5° de su giro) queda dentro de un límite en ``y = 45`` m y sale de uno en
        ``y = 40`` m."""
        case = BulbCase()
        found = case.axis()
        self.assertEqual(hand.CE03_WALL.lowest_on_disc(case.hand.center, hand.CE03_INNER_M), 410.0)
        self.assertIsNone(axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=BERMS, tolerance_m=0.0))
        top = float(case.hand.center[1]) + case.hand.outer_m
        self.assertIsNone(axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=BERMS, tolerance_m=0.0,
                                                     limit=lambda points: np.asarray(points)[..., 1] < top + 0.1))
        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=BERMS, tolerance_m=0.0,
                                       limit=lambda points: np.asarray(points)[..., 1] < top - 2.0)
        self.assertEqual(caught.exception.code, "des.pit_guide_switchback_outside")

    def test_the_switchbacks_that_fitted_do_not_change(self) -> None:
        """T29: la revuelta de 150° de CE-032-03 con tramos de 100 m, cuyo arco único cabe, sigue siendo ese arco (sin contracurvas: el eje
        deja el tramo donde empieza el arco)."""
        (turn,) = Case().turns()
        self.assertFalse(turn.bulb)
        self.assertEqual((turn.reverse_rad, turn.reverse_m, turn.total_m), (0.0, 0.0, turn.arc_m))
        self.assertAlmostEqual(turn.sweep_rad, turn.deflection_rad, delta=TOL_M)
        self.assertLess(float(np.hypot(*(np.asarray(turn.entry_point) - turn.start))), TOL_M)
        self.assertLess(float(np.hypot(*(np.asarray(turn.exit_point) - turn.end))), TOL_M)
        self.assertEqual((turn.entry_m, turn.exit_m), (turn.start_m, turn.end_m))

    def test_a_150_degree_switchback_with_short_stretches(self) -> None:
        """RF-032-13 (T29): la de 150° con tramos de 50 m (el arco único pediría 59,713 m) es una bombilla con el centro a ``Re`` del
        vértice (el arco principal pasa por él) y 39,840 m de tangente, igual a la de a mano."""
        before, vertex, after = (np.array(p) for p in (hand.CE03_BEFORE, hand.CE03_VERTEX, hand.CE03_AFTER))
        points = (vertex + 0.5 * (before - vertex), vertex, vertex + 0.5 * (after - vertex))
        case = BulbCase(points=points, top=412.0)
        (turn,) = case.turns()
        self.assertTrue(turn.bulb)
        self.assertEqual(case.hand.distance_m, 16.0)
        self.assertAlmostEqual(turn.tangent_m, case.hand.tangent_m, delta=TOL_M)
        self.assertAlmostEqual(turn.tangent_m, 39.840, delta=MM)
        self.assertAlmostEqual(float(np.hypot(*(np.asarray(turn.center) - vertex))), 16.0, delta=TOL_M)
        self.assertLess(float(np.hypot(*(np.asarray(turn.center) - case.hand.center))), TOL_M)

    def test_parallel_stretches_at_twice_the_axis_radius(self) -> None:
        """RF-032-13 (T29): dos tramos paralelos a ``2·Re`` = 32 m unidos por una guía en U con dos revueltas de 90° (los vértices a 32 m):
        los dos arcos únicos caben justos y forman el semicírculo de ``π·Re``, sin contracurvas."""
        points = ((0.0, 0.0), (100.0, 0.0), (100.0, 32.0), (0.0, 32.0))
        guide = guide_of(points, 400.0, 412.0)
        curved = axis_mod.fit_curves(guide, flat_seat(points), profile(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=(2, 3))
        turns = axis_mod.switchback_turns(guide, curved, profile(), Switchbacks((2, 3), hand.CE03_INNER_M, hand.CE03_WIDENING_M, 0.0),
                                          half_width_m=hand.WIDTH_M / 2)
        self.assertEqual([turn.bulb for turn in turns], [False, False])
        self.assertAlmostEqual(math.fsum(turn.arc_m for turn in turns), 16.0 * math.pi, delta=TOL_M)
        self.assertAlmostEqual(turns[1].start_m, turns[0].end_m, delta=TOL_M)
        for turn in turns:
            self.assertLess(float(np.hypot(*(np.asarray(turn.center) - (84.0, 16.0)))), TOL_M)


class SeatedBulbTest(unittest.TestCase):
    """RF-032-04 y 13 (T29), de la guía a la rasante: una guía que sube por una cara plana a 60° y vuelve por la misma cara. Desde la spec
    0.7, su vértice queda a 5,27 m del eje asentado del lado de la roca, fuera de la banda (W/2 = 4 m): la revuelta va excavada detrás de la
    cara y el eje, por la guía, con sus dos tramos a 3,2° de las curvas de nivel; la revuelta es de 173,56° (antes, asentada, 173,38°): el
    arco único pediría ``16·tan 86,8°`` ≈ 284 m de tangente (antes de la T29, rechazada) y la bombilla, ``W/(2·sen 3,2°)`` ≈ 71,2 m."""

    FACE = hand.PlaneFace(origin=(0.0, -10.0), rock=(0.0, 1.0))
    POINTS = ((0.0, 0.0), (160.0, 9.0), (0.0, 18.0))

    def test_the_switchback_between_two_stretches_of_one_face(self) -> None:
        """RF-032-13: el eje asentado se forma con la bombilla: ``Re`` = 16 m ≥ Rmín, la tangente, el arco principal, las contracurvas y el
        centro iguales a los de a mano sobre los dos tramos asentados (``hand.bulb``) a 10⁻⁹ m; los ejes de los dos tramos, a ``W`` donde
        el eje los deja; la rasante (10 % también en la revuelta) llega a la tope."""
        guide = guide_of(self.POINTS, 400.0, 425.0)
        seated = axis_mod.seat(guide, self.FACE.surface, gradient_pct=10.0, deviation_m=10.0, margin_m=hand.MARGIN_M,
                               half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M, switchbacks=(2,))
        self.assertEqual(seated.rocks, ("left", "right"))
        curved = axis_mod.fit_curves(guide, seated, profile(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=(2,))
        (turn,) = axis_mod.switchback_turns(guide, curved, profile(), ce03(gradient=10.0), half_width_m=hand.WIDTH_M / 2)
        self.assertTrue(turn.bulb)
        # Spec 0.7: el vértice de la guía, fuera de la banda asentada, lleva el eje por la guía (antes, asentado, 173,38°).
        self.assertAlmostEqual(turn.deflection_deg, 173.56, delta=0.01)
        self.assertGreater(16.0 * math.tan(abs(turn.deflection_rad) / 2), 270.0)
        self.assertGreaterEqual(turn.radius_m, profile().min_radius_m)
        first, second = curved.runs
        sb = hand.bulb(turn.corner, first.vertices[-2], second.vertices[1], inner_m=hand.CE03_INNER_M, width_m=hand.WIDTH_M,
                       widening_m=hand.CE03_WIDENING_M, reverse_m=hand.CE01_RMIN_M)
        for field in ("tangent_m", "arc_m", "reverse_m", "reverse_rad"):
            self.assertAlmostEqual(getattr(turn, field), getattr(sb, field), delta=TOL_M, msg=field)
        self.assertLess(float(np.hypot(*(np.asarray(turn.center) - sb.center))), TOL_M)
        self.assertAlmostEqual(float(np.hypot(*(np.asarray(turn.entry_point) - turn.exit_point))), hand.WIDTH_M, delta=TOL_M)
        found = axis_mod.guide_axis(guide, curved, profile(), gradient_pct=10.0, turns=(turn,))
        self.assertEqual(float(found.z[-1]), 425.0)
        self.assertLess(float(np.max(np.hypot(*np.diff(found.points, axis=0).T))), hand.STATION_M + TOL_M)


class SwitchbackRejectionTest(unittest.TestCase):
    """RF-032-15: la revuelta que no cabe se rechaza con cuál, por qué, la medida necesaria y la disponible y el lugar; nada se cambia."""

    def assert_rejected(self, caught: object, code: str) -> dict:
        error = caught.exception
        self.assertEqual(error.code, code)
        self.assertEqual(error.field, SWITCHBACKS_FIELD)
        self.assertEqual(error.values["profile"], NAME)
        self.assertIn("no se calcula nada con esta rampa", error.text)
        return error.values

    def test_axis_radius_below_the_minimum(self) -> None:
        """RF-032-15 (D-5): con Rmín = 20 m, el radio de eje de 16 m no basta: rechazo con el vértice, el necesario (20 m), el disponible
        (16 m), el radio interior que haría falta (14 m) y el lugar del vértice; el radio de eje no baja de Rmín."""
        case = Case()
        with self.assertRaises(messages.DesignError) as caught:
            case.turns(road=profile(20.0))
        values = self.assert_rejected(caught, "des.pit_guide_switchback_radius")
        self.assertEqual((values["vertex"], values["needed"], values["available"], values["inner_min"]), (2, 20.0, 16.0, 14.0))
        self.assertEqual((values["x"], values["y"]), hand.CE03_VERTEX)

    def test_tangent_longer_than_the_stretch(self) -> None:
        """RF-032-15 (T29): con tramos de 30 m, ni la tangente del arco único (59,713 m) ni la de la bombilla (39,840 m, la menor: la que se
        pide) caben: rechazo con la de la bombilla (la necesaria) y el tramo recto (la disponible) y el lugar. Con tramos de 50 m, la
        bombilla cabe (``BulbTest``)."""
        case = Case(legs=30.0, top=411.0)
        with self.assertRaises(messages.DesignError) as caught:
            case.turns()
        values = self.assert_rejected(caught, "des.pit_guide_switchback_tangent")
        self.assertEqual(values["vertex"], 2)
        expected = hand.bulb(hand.CE03_VERTEX, hand.CE03_BEFORE, hand.CE03_AFTER, inner_m=hand.CE03_INNER_M, width_m=hand.WIDTH_M,
                             widening_m=hand.CE03_WIDENING_M, reverse_m=hand.CE01_RMIN_M).tangent_m
        self.assertAlmostEqual(values["needed"], expected, delta=MM)
        self.assertAlmostEqual(values["needed"], 39.840, delta=MM)
        self.assertAlmostEqual(values["available"], 30.0, delta=MM)
        self.assertEqual((values["x"], values["y"]), hand.CE03_VERTEX)

    def test_a_vertex_without_turn(self) -> None:
        """RF-032-13 y 15: una revuelta en un vértice sin giro (tres puntos en línea) se rechaza con el giro (0°) y el lugar."""
        points = ((0.0, 0.0), (100.0, 0.0), (200.0, 0.0))
        guide = guide_of(points, 400.0, 410.0)
        curved = axis_mod.fit_curves(guide, flat_seat(points), profile(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=(2,))
        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.switchback_turns(guide, curved, profile(), ce03(), half_width_m=hand.WIDTH_M / 2)
        values = self.assert_rejected(caught, "des.pit_guide_switchback_angle")
        self.assertEqual((values["vertex"], values["angle"], values["x"], values["y"]), (2, 0.0, 100.0, 0.0))

    def test_the_island_off_the_berm_below(self) -> None:
        """RF-032-15, CE-032-03: con el vértice 14 m más al sur, la isla (centro a 14 m) no cae sobre la berma de 410 m: del centro a la
        cresta hay 8,2265 m (``14 − 10/√3``) y hacen falta 10: rechazo con las dos medidas, la cota de la berma y el centro; con 2 m de
        tolerancia (media celda de una rejilla gruesa) cabe."""
        case = Case(shift=-14.0)
        found = case.axis()
        (turn,) = found.turns
        self.assertAlmostEqual(float(turn.center[1]), 14.0, delta=TOL_M)
        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=BERMS, tolerance_m=0.0)
        values = self.assert_rejected(caught, "des.pit_guide_switchback_island")
        self.assertEqual((values["vertex"], values["needed"], values["berm"]), (2, 10.0, 410.0))
        self.assertAlmostEqual(values["available"], 14.0 - 10.0 / SQRT3, delta=MM)
        self.assertAlmostEqual(values["available"], 8.2265, delta=MM)
        self.assertEqual((values["x"], values["y"]), (round(float(turn.center[0]), 2), 14.0))
        self.assertIsNone(axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=BERMS, tolerance_m=2.0))

    def test_the_berm_below_is_the_highest_not_above_the_switchback(self) -> None:
        """RF-032-13: la berma de debajo es la más alta que no pasa de la cota de entrada de la revuelta (410 m): con 420 m también en la
        lista, la isla de CE-032-03 sigue sobre la de 410 m; sin las de 410 y 420 m, sobre la de 400 m (cabe de sobra)."""
        found = Case().axis()
        for berms in ((410.0, 420.0, 400.0), (400.0,)):
            with self.subTest(bermas=berms):
                self.assertIsNone(axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=berms, tolerance_m=0.0))
        with self.assertRaises(ValueError):
            axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=(420.0,), tolerance_m=0.0)

    def test_the_band_of_the_switchback_out_of_the_limit(self) -> None:
        """RF-032-15, RF-032-17: con el límite en ``y = 40`` m, la banda de la revuelta (de Ri a ``Re + W/2`` = 20 m del centro, entre las
        dos tangencias) sale: llega a 20 m y el límite está a ``12/sen 60°`` = 13,856 m por el rayo de la tangencia de salida: rechazo con
        las dos medidas y el punto por donde sale; con el límite en ``y = 50`` m, cabe."""
        found = Case().axis()

        def inside(limit_y: float) -> object:
            return lambda points: np.asarray(points)[..., 1] < limit_y

        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=BERMS, tolerance_m=0.0, limit=inside(40.0))
        values = self.assert_rejected(caught, "des.pit_guide_switchback_outside")
        self.assertEqual((values["vertex"], values["needed"]), (2, 20.0))
        self.assertAlmostEqual(values["available"], 12.0 / math.sin(math.radians(60.0)), delta=MM)
        self.assertAlmostEqual(values["y"], 40.0, delta=0.01)
        self.assertIsNone(axis_mod.check_switchbacks(found, hand.CE03_WALL.surface, berm_levels_m=BERMS, tolerance_m=0.0, limit=inside(50.0)))

    def test_a_switchback_where_the_gradient_line_already_reached_the_top(self) -> None:
        """RF-032-15: una revuelta donde la rasante ya llegó a la tope (de 400 a 403 m al 10 %: 30 m; la revuelta empieza a 40,29 m) no
        cabe: rechazo con su abscisa, su cota, el intervalo admitido y el lugar."""
        case = Case()
        guide = guide_of(case.points, 400.0, 403.0)
        turns = axis_mod.switchback_turns(guide, case.curved, profile(), ce03(), half_width_m=hand.WIDTH_M / 2)
        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.guide_axis(guide, case.curved, profile(), gradient_pct=10.0, turns=turns)
        values = self.assert_rejected(caught, "des.pit_guide_switchback_place")
        self.assertEqual((values["vertex"], values["low"], values["high"]), (2, 0.0, 30.0))
        self.assertAlmostEqual(values["station"], 100.0 - case.hand.tangent_m, delta=MM)
        self.assertEqual((values["x"], values["y"]), (round(float(case.hand.start[0]), 2), 12.0))

    def test_switchback_vertices_must_be_inner_vertices_of_the_guide(self) -> None:
        """RF-032-15, N-7: el número de una revuelta tiene que ser el de un vértice interior de la guía en su capa (los extremos, el que no
        existe y el repetido que se quitó al leerla, no): rechazo con el número y los que valen, antes de asentar nada."""
        guide = guide_of(((0.0, 7.0), (60.0, 7.0), (120.0, 7.0), (180.0, 7.0)), 400.0, 409.0, (1, 3, 4, 5))
        for number in (1, 2, 5, 9):
            with self.subTest(vertice=number), self.assertRaises(messages.DesignError) as caught:
                axis_mod.check_switchback_vertices(guide, (number,))
            values = self.assert_rejected(caught, "des.pit_guide_switchback_vertex")
            self.assertEqual((values["vertex"], values["vertices"]), (number, "3, 4"))
        self.assertEqual(axis_mod.check_switchback_vertices(guide, (3, 4)), (1, 2))
        with self.assertRaises(messages.DesignError):
            axis_mod.seat(guide, hand.CE03_BENCH_WALL.surface, gradient_pct=10.0, deviation_m=3.0, margin_m=hand.MARGIN_M,
                          half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M, switchbacks=(2,))

    def test_turns_must_match_the_switchbacks_of_the_axis(self) -> None:
        """A4: el eje partido en revueltas necesita su arco (un error del programa si falta o sobra)."""
        case = Case()
        with self.assertRaises(ValueError):
            axis_mod.guide_axis(case.guide, case.curved, profile(), gradient_pct=10.0)
        with self.assertRaises(ValueError):
            axis_mod.switchback_turns(case.guide, case.curved, profile(), Switchbacks((2, 3), 10.0, 2.0, 0.0), half_width_m=4.0)


class SeatOfAReversingGuideTest(unittest.TestCase):
    """A2 con A4: una guía que se invierte en una revuelta tiene la roca a un lado en un tramo y al otro en el siguiente."""

    POINTS = ((0.0, 0.0), (50.0, 0.0), (0.0, 2.0))
    """Hacia el este 50 m y de vuelta hacia el oeste (con 2 m hacia el norte), sobre una cara plana que sube hacia el norte a 60°."""
    FACE = hand.PlaneFace(origin=(0.0, -10.0), rock=(0.0, 1.0))

    def seat(self, switchbacks: tuple[int, ...]) -> object:
        guide = guide_of(self.POINTS, 400.0, 410.0)
        return axis_mod.seat(guide, self.FACE.surface, gradient_pct=10.0, deviation_m=8.0, margin_m=hand.MARGIN_M,
                             half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M, switchbacks=switchbacks)

    def test_each_stretch_has_its_rock_side(self) -> None:
        """RF-032-04 y 13: con la revuelta en el vértice 2, la roca (el norte) queda a la izquierda del primer tramo y a la derecha del
        segundo; el vértice es una estación (su normal, la bisectriz de las dos normales hacia la roca) y el primer tramo iguala el asiento
        de a mano a ≤ 1 mm; todo el eje queda al norte de la curva de nivel de su cota (en desmonte)."""
        found = self.seat((2,))
        self.assertEqual((found.rock, found.rocks), ("left", ("left", "right")))
        vertex = int(np.flatnonzero(np.asarray(found.sigma) == 50.0)[0])
        self.assertEqual(vertex, 10)
        self.assertGreater(float(found.normal[vertex, 1]), 0.99)
        self.assertGreater(float(np.min(np.asarray(found.normal)[:, 1])), 0.99)
        first = hand.seat(np.array(self.POINTS[:2]), self.FACE.surface, hand.Grade(Fraction(400), Fraction(410)), deviation_m=8.0,
                          rock="left")
        self.assertLess(float(np.max(np.hypot(*(np.asarray(found.axis)[:10] - first.axis[:10]).T))), MM)
        self.assertLess(float(np.max(np.abs(np.asarray(found.z)[:10] - first.z[:10]))), MM)
        level = self.FACE.surface(np.asarray(found.axis))
        self.assertTrue(bool(np.all(level >= np.asarray(found.z) - 1e-9)))
        self.assertLessEqual(found.iterations, axis_mod.MAX_ITERATIONS)

    def test_without_the_switchback_one_side_for_the_whole_guide(self) -> None:
        """A2 (T04): sin la revuelta, el lado de la roca es uno para toda la guía (aquí, el del segundo tramo, el más largo) y el primer
        tramo no encuentra la curva de nivel de su cota hacia ese lado: rechazo en la estación 0."""
        with self.assertRaises(messages.DesignError) as caught:
            self.seat(())
        self.assertEqual((caught.exception.code, caught.exception.values["station"]), ("des.pit_guide_no_contour", 0))


class SwitchbackRunsOfTheGradientTest(unittest.TestCase):
    """A4 con A3: la rasante por la abscisa del eje entero con la revuelta. Sustituye a ``SwitchbackRunsTest`` de la T06
    (``test_pit_guide_gradient``), que fijaba los dos tramos seguidos sin el arco, provisional hasta esta tarea (N-10)."""

    def test_the_landing_after_the_switchback_on_the_hand_grade(self) -> None:
        """RF-032-06 y 13: la revuelta en rellano de CE-032-03 desde 400 m al 10 % es un rellano de su arco a la cota donde empieza; con un
        rellano de 5 m a 405 m después, la cota de cada estación iguala la de a mano (``Grade``) a ≤ 10⁻⁹ m."""
        case = Case()
        guide = guide_of(case.points, 400.0, 406.0)
        turns = axis_mod.switchback_turns(guide, case.curved, profile(), ce03(), half_width_m=hand.WIDTH_M / 2)
        found = axis_mod.guide_axis(guide, case.curved, profile(), gradient_pct=10.0, turns=turns,
                                    landings=(pit_ramp_def.Landing(5.0, level=405.0),))
        (turn,) = found.turns
        z_in = 400.0 + 0.1 * turn.start_m
        grade = hand.Grade(Fraction(400), Fraction(406), hand.GRADIENT, ((Fraction(z_in), Fraction(turn.arc_m)), (Fraction(405), Fraction(5))),
                           Fraction(found.length_m) - Fraction(turn.arc_m) - 65)
        self.assertLess(float(np.max(np.abs(found.z - grade.z(found.stations)))), TOL_M)
        self.assertEqual([item.level_m for item in found.levels.landings], [405.0])


if __name__ == "__main__":
    unittest.main()
