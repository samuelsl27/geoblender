# SPDX-License-Identifier: GPL-3.0-or-later
"""El oráculo a mano de los perfiles (spec 028, T01 y T04; RF-028-01, 03, 04, 07, 08 y 14; CE-028-01 a 03): se prueba a sí mismo contra casos
triviales con su forma cerrada (trazas rectas y en L, rejillas de un plano, ejes rectos y en arco) a ≤ 10⁻⁹ m."""

from __future__ import annotations

import math
import unittest

import numpy as np

from tests.support import profile_hand as hand

TOL_M = 1e-9


class StationsTest(unittest.TestCase):
    def test_straight_trace_every_step_and_its_end(self) -> None:
        """RF-028-01: estaciones cada paso desde el primer vértice y la última en el extremo, aunque no caiga en un múltiplo."""
        found = hand.stations([(0.0, 0.0), (10.5, 0.0)], 2.0)
        self.assertEqual(found.s.tolist(), [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 10.5])
        self.assertEqual(found.x.tolist(), [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 10.5])
        self.assertEqual(found.y.tolist(), [0.0] * 7)

    def test_every_vertex_is_a_station(self) -> None:
        """RF-028-01: una traza en L de 3 + 4 m con paso 2 m tiene estación en el vértice (s = 3) aunque no sea múltiplo del paso."""
        found = hand.stations([(0.0, 0.0), (3.0, 0.0), (3.0, 4.0)], 2.0)
        self.assertEqual(found.s.tolist(), [0.0, 2.0, 3.0, 4.0, 6.0, 7.0])
        self.assertEqual(list(zip(found.x.tolist(), found.y.tolist())),
                         [(0.0, 0.0), (2.0, 0.0), (3.0, 0.0), (3.0, 1.0), (3.0, 3.0), (3.0, 4.0)])
        self.assertEqual(found.vertex.tolist(), [True, False, True, False, False, True])

    def test_station_within_a_millimetre_of_a_vertex_is_the_vertex(self) -> None:
        """Plan 028 A1: una estación del paso a menos de 1 mm de un vértice no se duplica; queda el vértice."""
        found = hand.stations([(0.0, 0.0), (4.0005, 0.0)], 2.0)
        self.assertEqual(found.s.tolist(), [0.0, 2.0, 4.0005])

    def test_abscissa_is_the_planar_length(self) -> None:
        """RF-028-01: la abscisa es la longitud en planta; una traza a −81° del este de 100 m termina en s = 100."""
        start = np.array([1_000.0, 2_000.0])
        end = start + 100.0 * np.array([math.cos(math.radians(-81.0)), math.sin(math.radians(-81.0))])
        found = hand.stations([start, end], 0.5)
        self.assertAlmostEqual(float(found.s[-1]), 100.0, delta=TOL_M)
        self.assertEqual(len(found.s), 201)


class TraceTest(unittest.TestCase):
    def test_rejections(self) -> None:
        """RF-028-03: menos de dos vértices distintos, longitud nula y vértices repetidos seguidos se rechazan con su motivo."""
        self.assertEqual(hand.trace_problem([(0.0, 0.0)]), "too_few_vertices")
        self.assertEqual(hand.trace_problem([(1.0, 1.0), (1.0, 1.0)]), "too_few_vertices")
        self.assertEqual(hand.trace_problem([(0.0, 0.0), (1.0, 0.0), (1.0, 0.0), (2.0, 0.0)]), "repeated_vertex")
        self.assertIsNone(hand.trace_problem([(0.0, 0.0), (1.0, 0.0)]))

    def test_outside_the_window(self) -> None:
        """RF-028-03: la traza entera fuera de la ventana de trabajo se rechaza; la que la toca, no."""
        window = (0.0, 0.0, 100.0, 100.0)
        self.assertEqual(hand.trace_problem([(200.0, 0.0), (300.0, 0.0)], window), "outside_window")
        self.assertIsNone(hand.trace_problem([(-50.0, 50.0), (50.0, 50.0)], window))


class BilinearTest(unittest.TestCase):
    def setUp(self) -> None:
        self.grid = hand.GridSpec(west=0.0, north=10.0, dx=1.0, dy=1.0, ncols=10, nrows=10)

    def test_plane_is_exact(self) -> None:
        """D-1: la bilineal reproduce un plano exactamente en cualquier punto entre centros."""
        plane = hand.Plane(400.0, 0.12, -0.05, 0.0, 0.0)
        values = plane.z(*self.grid.centers())
        x = np.array([0.5, 3.25, 7.9, 9.5])
        y = np.array([9.5, 4.1, 0.5, 5.0])
        self.assertLess(float(np.max(np.abs(hand.bilinear(self.grid, values, x, y) - plane.z(x, y)))), TOL_M)

    def test_outside_the_centres_and_missing_neighbours(self) -> None:
        """RF-028-04: fuera del rectángulo de los centros, o con un vecino sin dato, no hay cota (NaN)."""
        values = np.zeros((10, 10))
        values[4, 4] = np.nan
        x = np.array([0.4, 4.6, 6.5])
        y = np.array([5.0, 5.4, 2.5])
        found = hand.bilinear(self.grid, values, x, y)
        self.assertTrue(math.isnan(found[0]))
        self.assertTrue(math.isnan(found[1]))
        self.assertEqual(found[2], 0.0)

    def test_saddle_is_the_bilinear_form(self) -> None:
        """D-1: en un cuadro de cuatro centros con 0, 0, 0 y 1, el centro vale 1/4 (bilineal, no la media de una diagonal)."""
        values = np.zeros((10, 10))
        values[0, 1] = 1.0  # fila 0 = norte: el centro (1,5; 9,5)
        found = hand.bilinear(self.grid, values, np.array([1.0]), np.array([9.0]))
        self.assertAlmostEqual(float(found[0]), 0.25, delta=TOL_M)


class HolesTest(unittest.TestCase):
    def test_runs_of_missing_stations(self) -> None:
        """RF-028-04: cada racha de estaciones sin cota es un hueco con la abscisa de su primera y de su última estación."""
        s = np.arange(8, dtype=np.float64)
        z = np.array([1.0, np.nan, np.nan, 2.0, 3.0, np.nan, 4.0, np.nan])
        self.assertEqual(hand.holes(s, z), [(1.0, 2.0), (5.0, 5.0), (7.0, 7.0)])
        self.assertEqual(hand.holes(s, np.ones(8)), [])


class AreaTest(unittest.TestCase):
    def test_constant_difference_is_a_rectangle(self) -> None:
        """RF-028-14: con 2,5 m de diferencia constante en 12 m, 30 m² por encima de la primera y nada por debajo (y al revés)."""
        s, za = [0.0, 3.0, 7.5, 12.0], [100.0, 101.0, 99.0, 104.0]
        zb = [z + 2.5 for z in za]
        self.assertEqual(hand.area_between(s, za, zb), (30.0, 0.0))
        self.assertEqual(hand.area_between(s, zb, za), (0.0, 30.0))

    def test_crossing_inside_a_segment(self) -> None:
        """RF-028-14: una diferencia de +4 a −4 en 10 m se cruza a 5 m: dos triángulos de 10 m²."""
        self.assertEqual(hand.area_between([0.0, 10.0], [100.0, 100.0], [104.0, 96.0]), (10.0, 10.0))
        # +2 → −1 en 4 m y −1 → +3 en 6 m: encima 8/3 + 27/4 y debajo 2/3 + 3/4.
        above, below = hand.area_between([0.0, 4.0, 10.0], [0.0, 0.0, 0.0], [2.0, -1.0, 3.0])
        self.assertAlmostEqual(above, 8.0 / 3.0 + 27.0 / 4.0, delta=TOL_M)
        self.assertAlmostEqual(below, 2.0 / 3.0 + 3.0 / 4.0, delta=TOL_M)

    def test_holes_are_not_joined(self) -> None:
        """RF-028-04: los tramos con una cota que falta, en cualquiera de las dos, no cuentan."""
        s, za = [0.0, 1.0, 2.0, 3.0, 4.0], [0.0, 0.0, 0.0, np.nan, 0.0]
        zb = [1.0, np.nan, 1.0, 1.0, 1.0]
        self.assertEqual(hand.area_between(s, za, zb), (0.0, 0.0))
        self.assertEqual(hand.area_between(s[:3] + [3.0], [0.0] * 4, [1.0, np.nan, 1.0, 1.0]), (1.0, 0.0))


class SeriesTest(unittest.TestCase):
    def test_straight_axis(self) -> None:
        """RF-028-07: eje recto al este de 120 m, paso 50 m desde 0: PK 0, 50 y 100; cada transversal va de la izquierda (norte) a la
        derecha (sur) mirando en el sentido del eje."""
        found = hand.series([(0.0, 0.0), (120.0, 0.0)], 0.0, 50.0, 10.0, 15.0)
        self.assertEqual([item.pk_m for item in found], [0.0, 50.0, 100.0])
        self.assertEqual([item.name for item in found], ["P-0+000", "P-0+050", "P-0+100"])
        np.testing.assert_allclose(found[1].trace, [(50.0, 10.0), (50.0, -15.0)], atol=TOL_M)

    def test_vertex_uses_the_bisector(self) -> None:
        """Plan 028 A3: en el vértice de un eje en L (este y luego norte) la normal es la de la bisectriz (45°)."""
        found = hand.series([(0.0, 0.0), (50.0, 0.0), (50.0, 50.0)], 50.0, 50.0, 10.0, 10.0)
        self.assertEqual(found[0].pk_m, 50.0)
        half = 10.0 / math.sqrt(2.0)
        np.testing.assert_allclose(found[0].trace, [(50.0 - half, half), (50.0 + half, -half)], atol=TOL_M)

    def test_arc_axis_is_perpendicular(self) -> None:
        """RF-028-07: sobre un arco de radio 100 discretizado cada grado, cada transversal es perpendicular al tramo (±0,01°)."""
        angles = np.radians(np.arange(0.0, 91.0))
        axis = np.column_stack([100.0 * np.cos(angles), 100.0 * np.sin(angles)])
        for item in hand.series(axis, 0.0, 25.0, 5.0, 5.0):
            self.assertLessEqual(hand.perpendicular_error_deg(axis, item), 0.01)

    def test_pk_names(self) -> None:
        """D-8: el PK con kilómetros y metros a tres cifras; los decimales, con coma."""
        self.assertEqual(hand.pk_name(0.0), "P-0+000")
        self.assertEqual(hand.pk_name(1_250.0), "P-1+250")
        self.assertEqual(hand.pk_name(12.5), "P-0+012,5")
        self.assertEqual(hand.pk_name(3.7 + 21 * 7.3), "P-0+157")  # 156,99999999999997 (T03)
        self.assertEqual(hand.pk_name(999.9996), "P-1+000")

    def test_crossings_on_a_tight_turn(self) -> None:
        """RF-028-08: en una revuelta cerrada los transversales de 30 m a cada lado se cortan; en recta, ninguno."""
        tight = [(0.0, 0.0), (40.0, 0.0), (40.0, 10.0), (0.0, 10.0)]
        self.assertTrue(hand.crossings(hand.series(tight, 0.0, 10.0, 30.0, 30.0)))
        self.assertEqual(hand.crossings(hand.series([(0.0, 0.0), (100.0, 0.0)], 0.0, 10.0, 30.0, 30.0)), [])

    def test_step_longer_than_the_axis(self) -> None:
        """RF-028-08: un paso mayor que la longitud del eje es un rechazo."""
        with self.assertRaises(ValueError):
            hand.series([(0.0, 0.0), (40.0, 0.0)], 0.0, 50.0, 5.0, 5.0)


class ConeTest(unittest.TestCase):
    def test_cone_formula(self) -> None:
        """CE-028-02: el cono de la 006, z = 900 − 0,5·r desde su vértice."""
        x0, y0 = hand.CONE_APEX
        self.assertEqual(float(hand.cone_z(np.array([x0]), np.array([y0]))[0]), 900.0)
        self.assertAlmostEqual(float(hand.cone_z(np.array([x0 + 30.0]), np.array([y0 + 40.0]))[0]), 875.0, delta=TOL_M)


if __name__ == "__main__":
    unittest.main()
