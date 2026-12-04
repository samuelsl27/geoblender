# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco B de la rampa por guía con datos sintéticos e inventados (spec 032, T24; CE-032-06; RF-032-01, RF-032-03; D-11).

``tests/banco/b/test_pit_guide.py`` solo lo ejecuta el arnés de los bancos con el banco real. Aquí se comprueba, en el «verde», que se omite sin la variable, la tolerancia de D-11
(``checks``, ``outside``) y la guía (``hairpins``, ``guide_of``) con una horquilla inventada en una huella rectangular inventada."""

from __future__ import annotations

import contextlib
import io
import math
import os
import unittest
from unittest import mock

import numpy as np

from tests.banco.b import test_pit_guide as bank
from tests.support.package import import_geoblender

grid_mod = import_geoblender("gis.grid")

EXPECTED = bank.Expected(length_m=300.0, length_tol_pct=5.0, mean_min_pct=9.0, mean_max_pct=10.0, max_pct=10.0, cut_m3=50_000.0, cut_tol_pct=10.0, fill_m3=0.0,
                         switchbacks=1)
"""Cifras inventadas para la tolerancia (no son las del banco)."""


def hairpin(radius_m: float = 10.0, leg_m: float = 60.0, step_m: float = 0.5) -> np.ndarray:
    """Una horquilla inventada: un tramo hacia el oeste, media vuelta de ``radius_m`` y un tramo hacia el este, en locales con una cota que sube."""
    west = np.column_stack([np.arange(leg_m, 0.0, -step_m), np.zeros(int(leg_m / step_m))])
    angles = np.linspace(math.pi / 2.0, 3.0 * math.pi / 2.0, 61)
    arc = np.column_stack([radius_m * np.cos(angles), -radius_m + radius_m * np.sin(angles)])
    east = np.column_stack([np.arange(step_m, leg_m + step_m, step_m), np.full(int(leg_m / step_m), -2.0 * radius_m)])
    xy = np.vstack([west, arc, east]) + np.array([100.0, 100.0])
    z = 50.0 + 0.1 * bank.stations(xy)
    return np.column_stack([xy, z])


class SkippedTest(unittest.TestCase):
    def test_it_is_skipped_without_the_variable_and_says_how_to_run_it(self) -> None:
        """CE-032-06: sin ``GEOBLENDER_BANK_B_DIR`` la comparación se omite con la orden que la activa."""
        environ = {key: value for key, value in os.environ.items() if key != bank.ENV}
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.PitGuideBankTest)
        result = unittest.TestResult()
        with mock.patch.dict(os.environ, environ, clear=True), contextlib.redirect_stderr(io.StringIO()):
            suite.run(result)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(result.testsRun, 0)
        ((_, reason),) = result.skipped
        self.assertIn("OMITIDO: b", reason)
        self.assertIn("tools/check.py --banco", reason)


class ToleranceTest(unittest.TestCase):
    def test_the_figures_inside_their_tolerance_pass_and_the_others_are_named(self) -> None:
        """D-11: longitud ±5 %, media entre las dos cifras, máxima ≤ la de diseño, desmonte ±10 %, ningún hallazgo de terraplén y las revueltas."""
        good = bank.Figures(310.0, 9.5, 10.0, 54_000.0, 0.2, False, 1)
        self.assertEqual(bank.outside(good, EXPECTED), [])
        bad = bank.Figures(320.0, 10.5, 10.5, 56_000.0, 3.0, True, 2)
        self.assertEqual(bank.outside(bad, EXPECTED), ["longitud", "pendiente media", "pendiente máxima", "desmonte de más", "terraplén", "revueltas"])
        self.assertEqual(len(bank.checks(good, EXPECTED)), 6)


class GuideTest(unittest.TestCase):
    def test_the_hairpin_is_the_half_turn(self) -> None:
        """La revuelta es el tramo que gira 180° (sus extremos, los del arco) y su vértice, el de en medio del arco; la pendiente en él se mide."""
        axis = hairpin()
        ((i, j),) = bank.hairpins(axis)
        s = bank.stations(axis)
        self.assertTrue(math.radians(bank.HAIRPIN_DEG) * 10.0 - 1.0 <= s[j] - s[i] <= math.pi * 10.0 + 1.0)
        apex = bank.apex_of(axis, (i, j))
        self.assertAlmostEqual(float(axis[apex, 0]), 90.0, delta=0.1)
        self.assertAlmostEqual(bank.hairpin_gradient_pct(axis, (i, j)), 10.0, delta=1e-6)
        self.assertEqual(bank.hairpins(axis[: i + 1]), [])

    def test_the_guide_is_brought_inside_the_footprint_with_the_hairpin_in_a_vertex(self) -> None:
        """RF-032-03: los puntos fuera de la huella (o a menos de la distancia pedida de su borde) se llevan dentro; la guía no sale de la huella y la revuelta es un vértice."""
        grid = grid_mod.Grid(0.0, 200.0, 0.5, 0.5, 400, 400)
        footprint = np.zeros(grid.shape, dtype=bool)
        footprint[180:230, 100:350] = True  # de x = 50 a 175 m y de y = 85 a 110 m: el segundo tramo (y = 80 m) queda fuera
        guide = bank.guide_of(hairpin(), footprint, grid, inset_m=1.0, simplify_m=0.5)
        self.assertIsNotNone(guide.switchback)
        assert guide.switchback is not None
        np.testing.assert_allclose(guide.points[guide.switchback - 1], [90.0, 90.0], atol=1.0)  # el vértice de en medio del tramo que gira 170°
        self.assertGreater(bank.turn_at(guide.points, guide.switchback), 0.0)
        self.assertGreater(guide.moved_max_m, 0.0)
        inside = bank._Inside(footprint, footprint, grid)
        for a, b in zip(guide.points[:-1], guide.points[1:]):
            self.assertTrue(inside.segment(a, b))
        self.assertLess(len(guide.points), 40)


if __name__ == "__main__":
    unittest.main()
