# SPDX-License-Identifier: GPL-3.0-or-later
"""La banda de una rampa por guía (spec 032, T08; HU-032-3; RF-032-14, con RF-032-06 y 13; CE-032-03, el rellano, el apartadero y la banda
de la revuelta; plan 032 §5.4, A5).

``pit_guide_axis.band_of`` da la banda del eje con su rasante (``guide_axis``): semiancho ``W/2`` a cada lado; en la revuelta, ``W/2 + Δ``
por dentro (de ``Ri`` a ``Re + W/2``); en un apartadero, su ancho del lado de la roca a lo largo de su longitud, horizontal a su cota; en el
rellano final, el ancho pedido (lo que pasa de ``W``, del lado de la roca). Los bordes, con ``pit_ramp.Band``; el polígono, con
``pit_band.band_polygon``; las celdas (``band_cells``: centro dentro, D-16 de la 013), con la cota de la rasante por la abscisa de su punto
más próximo del eje (``quarry.axis_abscissa``) y la del apartadero en las suyas.

El oráculo es ``tests/support/pit_guide_hand.py`` (``switchback``, ``switchback_band_area``, ``rectangle_area``, ``ce03_turnout``,
``BandPiece``). Las guías no cruzan ninguna berma (N-9). Valores de prueba, inventados.
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender

messages = import_geoblender("design.messages")
params = import_geoblender("design.params")
pit_guide = import_geoblender("design.pit_guide")
pit_ramp = import_geoblender("design.pit_ramp")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
road_axis = import_geoblender("design.road_axis")
road_profiles = import_geoblender("design.road_profiles")
axis_mod = import_geoblender("design.pit_guide_axis")
grid_mod = import_geoblender("gis.grid")

NAME = "RAMPA_GUIA"
CODE = "rampa_guia"
LAYER = "guias_rampa"
MM = 1e-3
TOL_M = 1e-9
PER_MIL = 1e-3
"""La tolerancia relativa de las longitudes y las áreas frente al oráculo (T08: ≤ 0,1 %)."""
FAR = np.array([500000.0, 4400000.0])
"""Un origen lejano (UTM, 4,4 Mm al norte): el resultado no cambia (ADR-0005)."""
HALF = hand.WIDTH_M / 2

Landing = pit_ramp_def.Landing
FinalLanding = pit_ramp_def.FinalLanding
Turnout = pit_ramp_def.Turnout
Switchbacks = pit_ramp_def.Switchbacks


def profile() -> object:
    """Un perfil de pista de prueba: pd 12 %, pm 10 %, w = 5 m, R = 30 m y Rmín = 15 m."""
    return road_profiles.RoadProfile("pista_rampa", "PISTA_RAMPA", 4.5, 3.0, 1.25, 2.5, 12.0, hand.STATION_M, 10.0, 30.0,
                                     hand.CE01_RMIN_M, 53.0, 31.0, 48.0, "Pista de transporte")


def guide_of(points: object, start: float, top: float) -> object:
    found = np.array(points, dtype=np.float64)
    found.flags.writeable = False
    return pit_guide.Guide(NAME, 1, found, tuple(range(1, len(found) + 1)), float(start), float(top), CODE)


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
    return axis_mod.Seat(sigma, axis, normal, axis, axis, axis, np.zeros(len(sigma)), sigma.copy(), np.full(len(sigma), z), 1, "right",
                         "widen", ("right", "left"))


def ring_area(ring: np.ndarray) -> float:
    x, y = np.asarray(ring, dtype=np.float64).T
    return abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))) / 2


class SwitchbackCase:
    """El giro de 150° de CE-032-03 (dos tramos de 100 m; ``mirror``, el simétrico: giro a la derecha; ``origin``, trasladado) con la
    rasante al 10 % que entra en la revuelta a 410 m y la pendiente ``g_r`` en ella."""

    def __init__(self, *, mirror: bool = False, origin: np.ndarray | None = None, gradient: float = 0.0) -> None:
        sign = -1.0 if mirror else 1.0
        points = np.array([hand.CE03_BEFORE, hand.CE03_VERTEX, hand.CE03_AFTER])
        points[:, 1] *= sign
        self.hand = hand.switchback(points[1], points[0], points[2], inner_m=hand.CE03_INNER_M, width_m=hand.WIDTH_M,
                                    widening_m=hand.CE03_WIDENING_M)
        self.origin = np.zeros(2) if origin is None else np.asarray(origin, dtype=np.float64)
        self.points = points + self.origin
        start = 410.0 - 0.1 * (100.0 - self.hand.tangent_m)
        self.guide = guide_of(self.points, start, 414.0)
        curved = axis_mod.fit_curves(self.guide, flat_seat(self.points), profile(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=(2,))
        turns = axis_mod.switchback_turns(self.guide, curved, profile(), Switchbacks((2,), hand.CE03_INNER_M, hand.CE03_WIDENING_M, gradient),
                                          half_width_m=HALF)
        self.axis = axis_mod.guide_axis(self.guide, curved, profile(), gradient_pct=10.0, turns=turns)

    def band(self, **kwargs: object) -> object:
        return axis_mod.band_of(self.axis, half_width_m=HALF, rocks=("right", "left"), **kwargs)


class WallCase:
    """La rampa de CE-032-03 del rellano y el apartadero: en la pared de un banco (``StraightWall``, roca al norte), una guía recta hacia el
    este a 7 m del pie, de 400 a 409 m al 10 % con un rellano de 20 m a 405 m, «ampliar» con margen 0,5 m."""

    def __init__(self, *, length: float = 130.0, final: object = None, origin: np.ndarray | None = None) -> None:
        self.origin = np.zeros(2) if origin is None else np.asarray(origin, dtype=np.float64)
        self.guide = guide_of(np.array(((0.0, 7.0), (length, 7.0))) + self.origin, 400.0, 409.0)
        self.landings = (Landing(20.0, level=405.0),)
        provisional = axis_mod.level_line(400.0, 409.0, 10.0, landings=self.landings, final_landing=final, ramp=NAME, code=CODE,
                                          place=lambda s: (0.0, 0.0))

        def wall(points: np.ndarray) -> np.ndarray:
            return hand.CE03_BENCH_WALL.surface(np.asarray(points, dtype=np.float64) - self.origin)

        self.seat = axis_mod.seat(self.guide, wall, gradient_pct=10.0, deviation_m=3.0, margin_m=hand.MARGIN_M, half_width_m=HALF,
                                  mode="widen", station_m=hand.STATION_M, levels=provisional.at)
        curved = axis_mod.fit_curves(self.guide, self.seat, profile(), margin_m=hand.MARGIN_M, layer=LAYER)
        self.axis = axis_mod.guide_axis(self.guide, curved, profile(), gradient_pct=10.0, landings=self.landings, final_landing=final)

    def band(self, **kwargs: object) -> object:
        return axis_mod.band_of(self.axis, half_width_m=HALF, rocks=self.seat.rocks, **kwargs)


class SwitchbackBandTest(unittest.TestCase):
    """RF-032-13, A5, CE-032-03: la banda en la revuelta va de ``Ri`` a ``Re + W/2`` (el sobreancho, por dentro)."""

    def test_area_equals_the_hand_one(self) -> None:
        """RF-032-13, CE-032-03: el área de la banda es la de los dos tramos rectos, ``W·2·(100 − T)``, más la de la revuelta, ``125π`` m²
        (la corona de ``Ri`` a ``Re + W/2`` del giro): igual al oráculo a ≤ 0,1 %; la longitud del eje, igual."""
        case = SwitchbackCase()
        band = case.band()
        sb = case.hand
        expected = hand.WIDTH_M * 2 * (100.0 - sb.tangent_m) + hand.switchback_band_area(sb)
        self.assertLess(abs(band.area_m2 / expected - 1.0), PER_MIL)
        self.assertAlmostEqual(band.length_m, 2 * (100.0 - sb.tangent_m) + sb.arc_m, delta=TOL_M)

    def test_inner_edge_at_ri_and_outer_at_re_plus_half_width(self) -> None:
        """RF-032-13: en el arco, el borde de dentro (a la izquierda, giro a la izquierda) está a ``Ri`` = 10 m del centro de la isla y el de
        fuera a ``Re + W/2`` = 20 m, a ≤ 1 mm; en los tramos, los dos a ``W/2``; con estaciones en el arco cada grado como mucho."""
        case = SwitchbackCase()
        band = case.band()
        (turn,) = case.axis.turns
        s = band.stations
        arc = (s > turn.start_m + TOL_M) & (s < turn.end_m - TOL_M)
        straight = (s < turn.start_m - TOL_M) | (s > turn.end_m + TOL_M)
        left, right = band.band.left[:, :2], band.band.right[:, :2]
        self.assertLess(float(np.max(np.abs(np.hypot(*(left[arc] - case.hand.center).T) - hand.CE03_INNER_M))), MM)
        self.assertLess(float(np.max(np.abs(np.hypot(*(right[arc] - case.hand.center).T) - case.hand.outer_m))), MM)
        self.assertTrue(np.allclose(band.left_m[arc], HALF + hand.CE03_WIDENING_M, atol=TOL_M))
        self.assertTrue(np.allclose(band.right_m[arc], HALF, atol=TOL_M))
        self.assertTrue(np.allclose(band.left_m[straight], HALF, atol=TOL_M))
        self.assertTrue(np.allclose(band.right_m[straight], HALF, atol=TOL_M))
        turning = np.degrees(np.abs(np.diff(np.unwrap(np.arctan2(*np.diff(band.points[arc], axis=0).T)))))
        self.assertLessEqual(float(turning.max(initial=0.0)), axis_mod.ARC_STEP_DEG + 1e-6)

    def test_a_right_turn_widens_on_the_right(self) -> None:
        """RF-032-13: el giro a la derecha (el simétrico) lleva el sobreancho a la derecha y la misma área."""
        case = SwitchbackCase(mirror=True)
        band = case.band()
        (turn,) = case.axis.turns
        arc = (band.stations > turn.start_m + TOL_M) & (band.stations < turn.end_m - TOL_M)
        self.assertTrue(np.allclose(band.right_m[arc], HALF + hand.CE03_WIDENING_M, atol=TOL_M))
        self.assertAlmostEqual(band.area_m2, SwitchbackCase().band().area_m2, delta=1e-6)

    def test_the_polygon_and_the_breaklines(self) -> None:
        """A5: los bordes son un ``pit_ramp.Band`` (borde izquierdo, eje y derecho con la cota de la rasante) y el polígono, el de
        ``pit_band.band_polygon`` sin margen: el borde izquierdo de ida y el derecho de vuelta, sin vértices repetidos seguidos."""
        band = SwitchbackCase().band()
        self.assertIsInstance(band.band, pit_ramp.Band)
        self.assertEqual(band.band.half_width_m, HALF)
        self.assertTrue(np.array_equal(band.band.axis[:, 2], band.z))
        self.assertTrue(np.array_equal(band.band.left[:, 2], band.z))
        steps = np.hypot(*np.diff(np.vstack([band.polygon, band.polygon[:1]]), axis=0).T)
        self.assertGreater(float(steps.min()), 0.0)
        self.assertAlmostEqual(ring_area(band.polygon), band.area_m2, delta=1e-9)
        self.assertFalse(band.polygon.flags.writeable)

    def test_far_from_the_origin_the_same_band(self) -> None:
        """ADR-0005: a 4,4 Mm al norte, la misma banda (trasladada) y la misma área a ≤ 1 mm²."""
        near, far = SwitchbackCase().band(), SwitchbackCase(origin=FAR).band()
        self.assertLess(float(np.max(np.hypot(*(far.polygon - FAR - near.polygon).T))), MM)
        self.assertAlmostEqual(far.area_m2, near.area_m2, delta=1e-6)

    def test_cell_levels_by_the_abscissa_in_the_switchback(self) -> None:
        """RF-032-13, A5: con la revuelta al 5 %, cada celda de la banda en el arco lleva la cota de la rasante en la abscisa de su punto más
        próximo del eje, ``410 + 0,05·Re·θ`` (θ, el ángulo desde la tangencia de entrada), a ≤ 1 cm; y fuera del polígono, ninguna."""
        case = SwitchbackCase(gradient=5.0)
        band = case.band()
        (turn,) = case.axis.turns
        grid = grid_mod.Grid(-10.0, 100.0, 0.5, 0.5, 260, 240)
        cells = axis_mod.band_cells(band, grid)
        xx, yy = grid.centers()
        x, y = xx[cells.rows, cells.cols][cells.inside], yy[cells.rows, cells.cols][cells.inside]
        rel = np.column_stack([x, y]) - case.hand.center
        first = np.asarray(turn.start, dtype=np.float64) - case.hand.center
        theta = np.mod(np.arctan2(rel[:, 1], rel[:, 0]) - math.atan2(first[1], first[0]), 2 * math.pi)
        on_arc = theta < abs(turn.deflection_rad) - 0.02
        self.assertGreater(int(on_arc.sum()), 500)
        expected = turn.level_in_m + 0.05 * turn.radius_m * theta[on_arc]
        self.assertLess(float(np.max(np.abs(cells.level[cells.inside][on_arc] - expected))), 0.01)
        self.assertLess(abs(cells.count * grid.cell_area / band.area_m2 - 1.0), 0.01)
        self.assertTrue(np.all(np.isnan(cells.level[~cells.inside])))


class BulbBandTest(unittest.TestCase):
    """RF-032-13, A5 (T29): la banda de la revuelta en bombilla de CE-032-03 (175°): de ``Ri`` a ``Re + W/2`` en el arco principal y ``W``
    en las contracurvas, frente a la de a mano (``hand.ce03_bulb``, ``bulb_band_area``)."""

    @classmethod
    def setUpClass(cls) -> None:
        points = np.array([hand.CE03_BULB_BEFORE, hand.CE03_BULB_VERTEX, hand.CE03_BULB_AFTER])
        cls.hand = hand.ce03_bulb()
        cls.straight = 150.0 - cls.hand.tangent_m
        guide = guide_of(points, 410.0 - 0.1 * (cls.straight + cls.hand.reverse_m), 414.0)
        curved = axis_mod.fit_curves(guide, flat_seat(points), profile(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=(2,))
        turns = axis_mod.switchback_turns(guide, curved, profile(), Switchbacks((2,), hand.CE03_INNER_M, hand.CE03_WIDENING_M, 0.0),
                                          half_width_m=HALF)
        cls.axis = axis_mod.guide_axis(guide, curved, profile(), gradient_pct=10.0, turns=turns)
        cls.band = axis_mod.band_of(cls.axis, half_width_m=HALF, rocks=("left", "right"))

    def test_area_equals_the_hand_one(self) -> None:
        """RF-032-13: el área de la banda es la de los dos tramos rectos, ``W·2·(150 − T)``, más la de la bombilla (la corona de ``Ri`` a
        ``Re + W/2`` del arco principal y ``W`` en las contracurvas): igual al oráculo a ≤ 0,1 %; la longitud del eje, igual."""
        expected = hand.WIDTH_M * 2 * self.straight + hand.bulb_band_area(self.hand)
        self.assertLess(abs(self.band.area_m2 / expected - 1.0), PER_MIL)
        self.assertAlmostEqual(self.band.length_m, 2 * self.straight + self.hand.total_m, delta=TOL_M)

    def test_edges_of_the_main_arc_and_of_the_reverse_curves(self) -> None:
        """RF-032-13: en el arco principal, el borde de dentro (a la izquierda) a ``Ri`` = 10 m del centro de la isla y el de fuera a
        ``Re + W/2`` = 20 m; en cada contracurva, sin sobreancho, a ``Rc ± W/2`` de su centro; a ≤ 1 mm."""
        (turn,) = self.axis.turns
        s, band = self.band.stations, self.band
        left, right = band.band.left[:, :2], band.band.right[:, :2]
        main = (s > turn.start_m + TOL_M) & (s < turn.end_m - TOL_M)
        self.assertLess(float(np.max(np.abs(np.hypot(*(left[main] - self.hand.center).T) - hand.CE03_INNER_M))), MM)
        self.assertLess(float(np.max(np.abs(np.hypot(*(right[main] - self.hand.center).T) - self.hand.outer_m))), MM)
        for (lo, hi), centre in zip(((turn.entry_m, turn.start_m), (turn.end_m, turn.exit_m)), self.hand.reverse_centers):
            mine = (s > lo + TOL_M) & (s < hi - TOL_M)
            self.assertGreater(int(mine.sum()), 10)
            self.assertTrue(np.allclose(band.left_m[mine], HALF, atol=TOL_M) and np.allclose(band.right_m[mine], HALF, atol=TOL_M))
            self.assertLess(float(np.max(np.abs(np.hypot(*(left[mine] - centre).T) - (hand.CE01_RMIN_M + HALF)))), MM)
            self.assertLess(float(np.max(np.abs(np.hypot(*(right[mine] - centre).T) - (hand.CE01_RMIN_M - HALF)))), MM)

    def test_the_cells_cover_the_band_once(self) -> None:
        """A5: las celdas de centro dentro del polígono suman su área a ≤ 1 % (los dos tramos, separados ``W`` donde el eje los deja, no se
        solapan: un polígono que se cruzara perdería celdas)."""
        grid = grid_mod.Grid(-10.0, 60.0, 0.5, 0.5, 340, 130)
        cells = axis_mod.band_cells(self.band, grid)
        self.assertLess(abs(cells.count * grid.cell_area / self.band.area_m2 - 1.0), 0.01)


class LandingAndTurnoutTest(unittest.TestCase):
    """RF-032-06, RF-032-14, A5, CE-032-03: el rellano de 20 m a 405 m y el apartadero de 15 × 4 m del lado de la roca."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = WallCase()
        cls.band = cls.case.band(turnouts=(Turnout(hand.CE03_TURNOUT_LENGTH_M, hand.CE03_TURNOUT_WIDTH_M, station=52.5),))

    def test_lengths_and_area_of_the_landing_and_the_turnout(self) -> None:
        """RF-032-06, RF-032-14, CE-032-03: el rellano mide 20 m (de 50 a 70 m); el apartadero, 15 m de largo (de 52,5 a 67,5 m) y 60 m²
        (``rectangle_area``), horizontal a 405 m y a la izquierda (la roca, al norte): a ≤ 0,1 %."""
        (landing,) = self.case.axis.levels.landings
        self.assertAlmostEqual(landing.start_m, 50.0, delta=MM)
        self.assertAlmostEqual(landing.length_m, 20.0, delta=TOL_M)
        (turnout,) = self.band.turnouts
        self.assertEqual((turnout.number, turnout.side), (1, "left"))
        self.assertEqual((turnout.start_m, turnout.length_m, turnout.width_m, turnout.level_m), (52.5, 15.0, 4.0, 405.0))
        self.assertAlmostEqual(turnout.end_m, 67.5, delta=TOL_M)
        area = hand.rectangle_area(hand.CE03_TURNOUT_LENGTH_M, hand.CE03_TURNOUT_WIDTH_M)
        self.assertLess(abs(turnout.area_m2 / area - 1.0), PER_MIL)

    def test_the_turnout_is_the_hand_rectangle(self) -> None:
        """RF-032-14, CE-032-03: el apartadero es el rectángulo de a mano (``ce03_turnout``: 2,5 m después del comienzo del rellano, contra el
        borde de la roca): cada vértice del de a mano está a ≤ 1 cm del contorno del motor y el área de la banda crece sus 60 m²."""
        (turnout,) = self.band.turnouts
        ring = np.asarray(turnout.ring)
        for corner in hand.ce03_turnout().turnout.ring:
            self.assertLess(float(np.min(np.hypot(*(ring - corner).T))), 0.01)
        plain = self.case.band()
        self.assertLess(abs((self.band.area_m2 - plain.area_m2) / 60.0 - 1.0), PER_MIL)
        self.assertLess(abs(plain.area_m2 / (hand.WIDTH_M * self.case.axis.length_m) - 1.0), PER_MIL)

    def test_a_turnout_by_level_starts_where_the_gradient_line_reaches_it(self) -> None:
        """RF-032-14: el apartadero a la cota 405 m empieza donde la rasante la alcanza (el comienzo del rellano, 50 m); el de la cota 402 m,
        a 20 m, horizontal a 402 m."""
        band = self.case.band(turnouts=(Turnout(15.0, 4.0, level=405.0), Turnout(10.0, 3.0, level=402.0)))
        first, second = band.turnouts
        self.assertAlmostEqual(first.start_m, 50.0, delta=MM)
        self.assertEqual(first.level_m, 405.0)
        self.assertAlmostEqual(second.start_m, 20.0, delta=MM)
        self.assertEqual((second.number, second.level_m, second.length_m), (2, 402.0, 10.0))

    def test_cells_with_the_level_of_the_hand_pieces(self) -> None:
        """A5, CE-032-03: en una rejilla de 0,5 m, las celdas de la banda (centro dentro) llevan la cota de las piezas de a mano (la del tramo
        por la abscisa de su punto más próximo; la del apartadero, 405 m) a ≤ 1 cm donde las dos dicen que hay banda; su área, la del polígono
        a ≤ 1 %; las del apartadero, a 405 m y numeradas."""
        grid = grid_mod.Grid(-5.0, 30.0, 0.5, 0.5, 290, 60)
        cells = axis_mod.band_cells(self.band, grid)
        xx, yy = grid.centers()
        points = np.column_stack([xx[cells.rows, cells.cols][cells.inside], yy[cells.rows, cells.cols][cells.inside]])
        case = hand.ce03_turnout()
        level = np.full(len(points), np.inf)
        for piece in case.widened:
            level = np.where(piece.contains(points), np.minimum(level, piece.level(points)), level)
        both = np.isfinite(level)
        before_top = cells.abscissa[cells.inside] <= 109.0  # las piezas de a mano acaban en la tope, a 110 m; el eje sigue a ella
        self.assertGreater(int((both & before_top).sum()), 0.98 * int(before_top.sum()))
        self.assertLess(float(np.max(np.abs(cells.level[cells.inside][both] - level[both]))), 0.01)
        self.assertLess(abs(cells.count * grid.cell_area / self.band.area_m2 - 1.0), 0.01)
        mine = cells.turnout == 1
        self.assertAlmostEqual(int(mine.sum()) * grid.cell_area, 60.0, delta=3.0)
        self.assertTrue(np.all(cells.level[mine] == 405.0))
        self.assertTrue(np.all(cells.inside[mine]))

    def test_the_edge_with_its_level_for_the_ring(self) -> None:
        """A6, A7 (T10): ``band_cells`` da el borde de la banda con su cota para el anillo de la inserción: el polígono ``(m, 3)`` de solo
        lectura con la cota de la rasante en cada estación y la del apartadero (405 m) en sus vértices ensanchados; y su ventana deja fuera
        del polígono el ancho del anillo (``pit_guide_insert.RING_CELLS`` celdas): ninguna celda a esa distancia del borde queda fuera."""
        insert = import_geoblender("design.pit_guide_insert")
        grid = grid_mod.Grid(-5.0, 30.0, 0.5, 0.5, 290, 60)
        cells = axis_mod.band_cells(self.band, grid)
        (edges,) = cells.rings
        self.assertFalse(edges.flags.writeable)
        self.assertTrue(np.array_equal(edges[:, :2], np.asarray(self.band.polygon)))
        both = np.vstack([np.asarray(self.band.band.left)[:, :2], np.asarray(self.band.band.right)[::-1, :2]])
        kept = np.hypot(*(both - np.roll(both, 1, axis=0)).T) > TOL_M  # sin los repetidos, como el polígono
        stations = np.concatenate([self.band.z, self.band.z[::-1]])[kept]
        widened = (np.concatenate([self.band.left_m, self.band.right_m[::-1]]) > hand.WIDTH_M / 2 + TOL_M)[kept]
        self.assertGreaterEqual(int(widened.sum()), 2)
        self.assertTrue(np.all(edges[widened, 2] == 405.0))
        self.assertTrue(np.array_equal(edges[~widened, 2], stations[~widened]))
        xx, yy = grid.centers()
        polygon = np.asarray(self.band.polygon)
        reach = insert.RING_CELLS * grid.dx
        near = np.zeros(xx.shape, dtype=bool)
        for (ax, ay), (bx, by) in zip(polygon, np.roll(polygon, -1, axis=0)):
            ex, ey = bx - ax, by - ay
            u = np.clip(((xx - ax) * ex + (yy - ay) * ey) / (ex * ex + ey * ey), 0.0, 1.0)
            near |= np.hypot(xx - ax - u * ex, yy - ay - u * ey) <= reach
        window = np.zeros(xx.shape, dtype=bool)
        window[cells.rows, cells.cols] = True
        self.assertFalse(bool(np.any(near & ~window)))

    def test_the_same_far_from_the_origin(self) -> None:
        """ADR-0005: a 4,4 Mm al norte, el mismo apartadero (trasladado) a ≤ 1 mm."""
        far = WallCase(origin=FAR).band(turnouts=(Turnout(15.0, 4.0, station=52.5),))
        (near,), (moved,) = self.band.turnouts, far.turnouts
        self.assertLess(float(np.max(np.hypot(*(np.asarray(moved.ring) - FAR - near.ring).T))), MM)


class FinalLandingTest(unittest.TestCase):
    """RF-032-06, A5: el rellano final, a la cota tope, con el ancho pedido (lo que pasa de ``W``, del lado de la roca)."""

    def test_the_final_landing_widens_toward_the_rock(self) -> None:
        """RF-032-06: un rellano final de 25 × 12,5 m: en sus 25 m el semiancho del lado de la roca (la izquierda) es ``12,5 − W/2`` y el
        otro, ``W/2``; el área de la banda es la de ``W`` por la longitud del eje más ``(12,5 − W)·25`` m², a ≤ 0,1 % (la curva de la 017 en
        el cambio de pendiente de la tope, a mitad de la cual empieza el rellano, tuerce la franja ensanchada: menos de 1 m²)."""
        final = FinalLanding(25.0, 12.5)
        case = WallCase(length=145.0, final=final)
        band = case.band(final_landing=final)
        landing = band.final
        self.assertIsNotNone(landing)
        self.assertAlmostEqual(landing.length_m, 25.0, delta=TOL_M)
        s = band.stations
        inside = (s > landing.start_m + TOL_M) & (s < landing.end_m - TOL_M)
        self.assertGreater(int(inside.sum()), 3)
        self.assertTrue(np.allclose(band.left_m[inside], 12.5 - HALF, atol=TOL_M))
        self.assertTrue(np.allclose(band.right_m[inside], HALF, atol=TOL_M))
        self.assertTrue(np.allclose(band.z[inside], 409.0, atol=TOL_M))
        expected = hand.WIDTH_M * band.length_m + hand.rectangle_area(25.0, 12.5 - hand.WIDTH_M)
        self.assertLess(abs(band.area_m2 / expected - 1.0), PER_MIL)

    def test_the_final_landing_must_be_that_of_the_gradient_line(self) -> None:
        """Error del programa: el rellano final que se da a la banda es el de la rasante del eje (con él, sin él)."""
        case = WallCase()
        with self.assertRaises(ValueError):
            case.band(final_landing=FinalLanding(25.0, 12.5))


class TurnoutRejectionTest(unittest.TestCase):
    """RF-032-15: el apartadero que no cabe se rechaza con cuál, la medida necesaria y la disponible y el lugar; nada se registra."""

    def assert_rejected(self, caught: object) -> dict:
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_turnout_place")
        self.assertEqual(error.field, params.pitramp_key(CODE, params.PitRampParam.TURNOUTS))
        self.assertIn(NAME, str(error))
        return dict(error.values)

    def test_a_turnout_beyond_the_end_of_the_axis(self) -> None:
        """RF-032-15: el apartadero de 15 m desde la abscisa 120 m de un eje de 130 m no cabe: dice su número, de dónde a dónde iría y el
        tramo del eje donde cabe (0 a 130 m)."""
        case = WallCase()
        with self.assertRaises(messages.DesignError) as caught:
            case.band(turnouts=(Turnout(5.0, 3.0, station=10.0), Turnout(15.0, 4.0, station=120.0)))
        values = self.assert_rejected(caught)
        self.assertEqual((values["turnout"], values["station"], values["end"], values["low"]), (2, 120.0, 135.0, 0.0))
        self.assertAlmostEqual(values["high"], case.axis.length_m, delta=0.001)
        self.assertIn("x", values)

    def test_a_turnout_in_the_switchback(self) -> None:
        """RF-032-15: el apartadero no cabe en una revuelta: el que la pisa se rechaza con el tramo recto de antes (del comienzo del eje a la
        tangencia de entrada)."""
        case = SwitchbackCase()
        (turn,) = case.axis.turns
        with self.assertRaises(messages.DesignError) as caught:
            case.band(turnouts=(Turnout(15.0, 4.0, station=turn.start_m - 5.0),))
        values = self.assert_rejected(caught)
        self.assertEqual(values["low"], 0.0)
        self.assertAlmostEqual(values["high"], turn.start_m, delta=0.001)

    def test_the_rock_sides_are_one_per_stretch(self) -> None:
        """Error del programa: un lado de la roca por tramo entre revueltas (``Seat.rocks``)."""
        case = SwitchbackCase()
        with self.assertRaises(ValueError):
            axis_mod.band_of(case.axis, half_width_m=HALF, rocks=("right",))
        with self.assertRaises(ValueError):
            axis_mod.band_of(case.axis, half_width_m=HALF, rocks=("right", "up"))


class TurningBandCellsTest(unittest.TestCase):
    """A5, regresión de la T30 (CE-032-01 de principio a fin): un eje que gira más de 90° deja celdas de la banda sin abscisa."""

    def test_every_cell_inside_the_polygon_is_a_band_cell(self) -> None:
        """RF-032-14 (A5, D-16 de la 013): en un eje con curvas que da la vuelta (al este, al norte y al oeste, más allá del plano de su
        principio), **toda** celda con el centro dentro del polígono de la banda es de la banda, con la abscisa de su punto más próximo del eje
        y su cota. La regla de la 014 (``quarry.axis_abscissa``) deja fuera, en la unión redonda de fuera de un vértice, las celdas que quedan
        antes del plano perpendicular del principio del eje o después del de su final (los extremos planos de un corredor): en uno que da la
        vuelta, eso abría huecos en medio de la banda (86 celdas en CE-032-01, con una cota que no era la de la rasante)."""
        points = np.array([(0.0, 0.0), (80.0, 0.0), (80.0, 60.0), (-60.0, 60.0), (-60.0, 120.0)])
        guide = guide_of(points, 400.0, 425.0)
        curved = axis_mod.fit_curves(guide, flat_seat(points), profile(), margin_m=hand.MARGIN_M, layer=LAYER)
        axis = axis_mod.guide_axis(guide, curved, profile(), gradient_pct=10.0)
        band = axis_mod.band_of(axis, half_width_m=HALF, rocks=("left",))
        grid = grid_mod.Grid(-80.0, 140.0, 0.5, 0.5, 340, 360)
        cells = axis_mod.band_cells(band, grid)
        zones = import_geoblender("design.zones")
        units = zones.to_cell_units([np.asarray(band.polygon)], grid)[0] - np.array([cells.cols.start, cells.rows.start], dtype=np.float64)
        expected = zones.cells_inside([units], *cells.inside.shape)
        self.assertEqual(int(np.count_nonzero(expected & ~cells.inside)), 0)
        self.assertTrue(np.array_equal(cells.inside, expected))
        xx, yy = grid.centers()
        centres = np.column_stack([xx[cells.rows, cells.cols][cells.inside], yy[cells.rows, cells.cols][cells.inside]])
        path = np.asarray(axis.points, dtype=np.float64)
        rel = centres[:, None, :] - path[None, :-1, :]
        step = np.diff(path, axis=0)
        u = np.clip(np.einsum("pki,ki->pk", rel, step) / np.einsum("ki,ki->k", step, step), 0.0, 1.0)
        gap = np.hypot(*(rel - u[..., None] * step[None]).transpose(2, 0, 1))
        self.assertLess(float(gap.min(axis=1).max()), HALF + 0.5)
        self.assertTrue(bool(np.all(np.isfinite(cells.level[cells.inside]))))
        self.assertLess(abs(cells.count * grid.cell_area / band.area_m2 - 1.0), 0.01)


if __name__ == "__main__":
    unittest.main()
