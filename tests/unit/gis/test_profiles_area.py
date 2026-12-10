# SPDX-License-Identifier: GPL-3.0-or-later
"""El área entre dos superficies de un perfil (spec 028, T04; RF-028-14 y RF-028-04; plan 028 §5.3).

``gis.profiles.area_between(profile, a, b)`` da ``(above_m2, below_m2)``: el área de la superficie ``b`` por encima y por debajo de
la primera, ``a``, por trapecios entre estaciones consecutivas, partiendo el tramo en el cruce exacto cuando la diferencia cambia de
signo, y sin integrar los tramos donde a una de las dos le falta la cota (los huecos no se unen). Se compara con la suma a mano del
oráculo (``tests/support/profile_hand.area_between``, otra formulación) en las mismas estaciones, a ≤ 10⁻⁶ relativo: diferencia
constante, cruce dentro de un tramo, huecos y los perfiles reales del plano inclinado de CE-028-01. Valores inventados.
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from tests.support import profile_hand as hand
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
georef = import_geoblender("core.georef")
profiles = import_geoblender("gis.profiles")

REL_TOL = 1e-6
"""RF-028-14: error ≤ 10⁻⁶ relativo frente al cálculo a mano en las mismas estaciones."""
E0, N0 = hand.E0, hand.N0
CATALOG = georef.load_catalog()
CRS, VERTICAL = CATALOG.horizontal(25830), CATALOG.vertical(5782)
GRID = hand.GridSpec(west=E0, north=N0 + 200.0, dx=1.0, dy=1.0, ncols=200, nrows=200)
PLANE = hand.Plane(400.0, 0.12, -0.05, E0, N0)
"""El plano inclinado de CE-028-01 (T01): z = 400 + 0,12·Δx − 0,05·Δy."""
OTHER = hand.Plane(404.0, -0.03, 0.02, E0, N0)
"""Un segundo plano inventado que corta al primero dentro de la rejilla."""
TRACE = [(E0 + 10.2, N0 + 15.7), (E0 + 120.4, N0 + 80.3), (E0 + 175.0, N0 + 30.9)]
"""La traza de tres vértices de CE-028-01."""
SKEWED = [(E0 + 100.3, N0 + 190.1),
          (E0 + 100.3 + 180.0 * math.cos(math.radians(-81.0)), N0 + 190.1 + 180.0 * math.sin(math.radians(-81.0)))]
"""La traza de 180 m a −81° de CE-028-01."""
STEP_M = 0.5


def _raster(values: np.ndarray) -> object:
    values.flags.writeable = False
    return gis.Raster(gis.Grid(GRID.west, GRID.north, GRID.dx, GRID.dy, GRID.ncols, GRID.nrows), values, CRS, VERTICAL)


def _profile(s: list[float], *rows: list[float]) -> object:
    """Un perfil a mano: estaciones sobre el eje X y las cotas dadas, una fila por superficie."""
    s_array = np.asarray(s, dtype=np.float64)
    stations = profiles.Stations(s_array, s_array.copy(), np.zeros_like(s_array), np.ones(len(s_array), dtype=bool))
    z = np.asarray(rows, dtype=np.float64)
    names = tuple(f"Superficie {k + 1}" for k in range(len(rows)))
    holes = tuple(tuple(hand.holes(s_array, z[k])) for k in range(len(rows)))
    return profiles.Profile(stations, names, z, holes)


def _sampled(trace: list[tuple[float, float]], *surfaces: tuple[str, np.ndarray]) -> object:
    stations = profiles.stations(np.asarray(trace), STEP_M)
    return profiles.sample_profile(stations, [(name, _raster(values)) for name, values in surfaces])


class AreaTest(unittest.TestCase):
    def assert_matches_hand(self, profile: object, a: int, b: int) -> tuple[float, float]:
        found = profiles.area_between(profile, a, b)
        expected = hand.area_between(profile.stations.s, profile.z[a], profile.z[b])
        self.assertIsInstance(found, tuple)
        self.assertEqual(len(found), 2)
        for got, want in zip(found, expected, strict=True):
            self.assertIsInstance(got, float)
            self.assertGreaterEqual(got, 0.0)
            self.assertLessEqual(abs(got - want), REL_TOL * max(abs(want), 1.0), f"{found} frente a {expected} a mano")
        return found

    def test_constant_difference(self) -> None:
        """RF-028-14: 2,5 m de diferencia constante sobre un perfil quebrado de 12 m: 30 m² por encima de la primera y nada por
        debajo; con el orden cambiado, al revés."""
        za = [100.0, 101.0, 99.0, 104.0]
        profile = _profile([0.0, 3.0, 7.5, 12.0], za, [z + 2.5 for z in za])
        above, below = self.assert_matches_hand(profile, 0, 1)
        self.assertAlmostEqual(above, 30.0, delta=1e-9)
        self.assertEqual(below, 0.0)
        self.assertEqual(profiles.area_between(profile, 1, 0), (below, above))

    def test_crossing_inside_a_segment(self) -> None:
        """RF-028-14: la diferencia cambia de signo dentro del tramo y se parte en el cruce exacto (no se reparte el trapecio):
        +2 → −1 en 4 m y −1 → +3 en 6 m dan 8/3 + 27/4 m² por encima y 2/3 + 3/4 m² por debajo."""
        profile = _profile([0.0, 4.0, 10.0], [50.0, 50.0, 50.0], [52.0, 49.0, 53.0])
        above, below = self.assert_matches_hand(profile, 0, 1)
        self.assertAlmostEqual(above, 8.0 / 3.0 + 27.0 / 4.0, delta=1e-9)
        self.assertAlmostEqual(below, 2.0 / 3.0 + 3.0 / 4.0, delta=1e-9)
        symmetric = _profile([0.0, 10.0], [100.0, 100.0], [104.0, 96.0])
        self.assertEqual(profiles.area_between(symmetric, 0, 1), (10.0, 10.0))

    def test_touching_is_not_a_crossing(self) -> None:
        """RF-028-14: una diferencia que llega a 0 en una estación y sigue del mismo signo no reparte nada al otro lado."""
        profile = _profile([0.0, 2.0, 6.0], [10.0, 10.0, 10.0], [12.0, 10.0, 13.0])
        self.assertEqual(self.assert_matches_hand(profile, 0, 1), (8.0, 0.0))

    def test_holes_are_not_joined(self) -> None:
        """RF-028-04 y 14: un tramo con una cota que falta, en cualquiera de las dos superficies, no se integra: los huecos no se
        unen por encima ni por debajo."""
        profile = _profile([0.0, 1.0, 2.0, 3.0, 5.0, 6.0],
                           [0.0, 0.0, 0.0, math.nan, 0.0, 0.0],
                           [1.0, math.nan, 1.0, 1.0, -2.0, -2.0])
        above, below = self.assert_matches_hand(profile, 0, 1)
        self.assertEqual((above, below), (0.0, 2.0))
        self.assertEqual(profiles.area_between(_profile([0.0, 1.0], [math.nan, math.nan], [1.0, 2.0]), 0, 1), (0.0, 0.0))

    def test_real_profiles_of_the_inclined_plane(self) -> None:
        """RF-028-14 con CE-028-01: el plano inclinado de la T01 y otro que lo corta, muestreados (bilineal) en la traza de tres
        vértices y en la de 180 m a −81°; el motor frente a la suma a mano en las mismas estaciones, por encima y por debajo, en
        los dos órdenes. En una recta la diferencia de dos planos es lineal: la integral analítica coincide."""
        centres = GRID.centers()
        first, second = PLANE.z(*centres), OTHER.z(*centres)
        for trace in (TRACE, SKEWED):
            with self.subTest(vertices=len(trace)):
                profile = _sampled(trace, ("Plano", first), ("Otro", second))
                self.assertFalse(np.isnan(profile.z).any())
                above, below = self.assert_matches_hand(profile, 0, 1)
                self.assertGreater(above, 0.0)
                self.assertGreater(below, 0.0)
                self.assertEqual(self.assert_matches_hand(profile, 1, 0), (below, above))
        # La recta a −81°: d(s) = d₀ + g·s, con su integral cerrada de la parte positiva y de la negativa.
        start, end = np.asarray(SKEWED[0]), np.asarray(SKEWED[1])
        d0 = float(OTHER.z(start[0], start[1]) - PLANE.z(start[0], start[1]))
        d1 = float(OTHER.z(end[0], end[1]) - PLANE.z(end[0], end[1]))
        self.assertLess(d0 * d1, 0.0)
        length = 180.0
        exact_above = length * max(d0, d1) ** 2 / (2.0 * (abs(d0) + abs(d1)))
        exact_below = length * min(d0, d1) ** 2 / (2.0 * (abs(d0) + abs(d1)))
        above, below = profiles.area_between(_sampled(SKEWED, ("Plano", first), ("Otro", second)), 0, 1)
        self.assertLessEqual(abs(above - exact_above), REL_TOL * exact_above)
        self.assertLessEqual(abs(below - exact_below), REL_TOL * exact_below)

    def test_real_profile_with_a_hole(self) -> None:
        """RF-028-04 y 14: con un bloque sin dato en la segunda rejilla, los tramos del hueco no cuentan y el resto coincide con la
        suma a mano; sin el hueco el área es mayor."""
        centres = GRID.centers()
        first, second = PLANE.z(*centres), OTHER.z(*centres)
        holed = second.copy()
        holed[150:170, 30:60] = math.nan
        whole = _sampled(TRACE, ("Plano", first), ("Otro", second))
        profile = _sampled(TRACE, ("Plano", first), ("Otro", holed))
        self.assertTrue(profile.holes[1])
        above, below = self.assert_matches_hand(profile, 0, 1)
        whole_above, whole_below = profiles.area_between(whole, 0, 1)
        self.assertLess(above + below, whole_above + whole_below)

    def test_profile_is_not_modified(self) -> None:
        """Nada de lo recibido se modifica."""
        profile = _profile([0.0, 4.0, 10.0], [50.0, math.nan, 50.0], [52.0, 49.0, 53.0])
        before = profile.z.copy(), profile.stations.s.copy()
        profiles.area_between(profile, 0, 1)
        np.testing.assert_array_equal(profile.z, before[0])
        np.testing.assert_array_equal(profile.stations.s, before[1])


class RejectionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = _profile([0.0, 1.0], [1.0, 1.0], [2.0, 2.0])

    def test_same_surface_twice(self) -> None:
        """RF-028-14: el área es entre dos superficies; la misma dos veces se rechaza nombrándola."""
        with self.assertRaises(gis.GisError) as caught:
            profiles.area_between(self.profile, 1, 1)
        error = caught.exception
        self.assertEqual(error.code, "gis.profile_area_same_surface")
        self.assertEqual(error.field, "b")
        self.assertIn("«Superficie 2»", error.text)

    def test_surface_not_in_the_profile(self) -> None:
        """RF-028-14: un número de superficie que el perfil no tiene (también negativo) se rechaza con el valor y las que tiene."""
        for a, b, field, value in ((0, 2, "b", 2), (-1, 0, "a", -1), (5, 0, "a", 5)):
            with self.subTest(a=a, b=b):
                with self.assertRaises(gis.GisError) as caught:
                    profiles.area_between(self.profile, a, b)
                error = caught.exception
                self.assertEqual(error.code, "gis.profile_area_surface_missing")
                self.assertEqual((error.field, error.value), (field, value))
                self.assertIn(str(value), error.text)
                self.assertIn("«Superficie 1»", error.text)
                self.assertIn("«Superficie 2»", error.text)

    def test_index_that_is_not_an_integer(self) -> None:
        """Un índice que no es entero (o es booleano) es un error del programa."""
        for bad in (True, 1.0, "1"):
            with self.subTest(bad=bad), self.assertRaises(TypeError):
                profiles.area_between(self.profile, 0, bad)


if __name__ == "__main__":
    unittest.main()
