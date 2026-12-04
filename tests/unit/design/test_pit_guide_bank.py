# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco B de la rampa por guía con datos sintéticos e inventados (spec 032, T24; CE-032-06; RF-032-01, RF-032-03; D-11).

``tests/banco/b/test_pit_guide.py`` solo lo ejecuta el arnés de los bancos con el banco real. Aquí se comprueba, en el «verde», que se omite sin la variable, la tolerancia de D-11
(``checks``, ``outside``) y la guía (``hairpins``, ``DrawnGuide``, ``outside_vertices``) con una horquilla y una guía inventadas."""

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
        """La revuelta de la referencia es el tramo que gira 180° (sus extremos, los del arco); la pendiente en él se mide."""
        axis = hairpin()
        ((i, j),) = bank.hairpins(axis)
        s = bank.stations(axis)
        self.assertTrue(math.radians(bank.HAIRPIN_DEG) * 10.0 - 1.0 <= s[j] - s[i] <= math.pi * 10.0 + 1.0)
        self.assertAlmostEqual(bank.hairpin_gradient_pct(axis, (i, j)), 10.0, delta=1e-6)
        self.assertEqual(bank.hairpins(axis[: i + 1]), [])

    def test_the_drawn_guide_is_read_as_it_is(self) -> None:
        """RF-032-01: la guía dibujada por la cara se lee del fichero privado tal cual (sus vértices y el de su revuelta), sin moverla; los vértices fuera de una huella se dicen."""
        guide = bank.DrawnGuide.from_mapping({"vertices": [[10, 10], [70.5, 12], [12, 30], [75, 40]], "revuelta": 2})
        np.testing.assert_array_equal(guide.points, [[10.0, 10.0], [70.5, 12.0], [12.0, 30.0], [75.0, 40.0]])
        self.assertEqual(guide.switchback, 2)
        self.assertFalse(guide.points.flags.writeable)
        self.assertAlmostEqual(guide.length_m, float(bank.stations(guide.points)[-1]))
        self.assertGreater(bank.turn_at(guide.points, 2), 150.0)
        self.assertIsNone(bank.DrawnGuide.from_mapping({"vertices": [[0, 0], [5, 0]], "revuelta": None}).switchback)
        grid = grid_mod.Grid(0.0, 50.0, 0.5, 0.5, 200, 100)
        footprint = np.zeros(grid.shape, dtype=bool)
        footprint[:, :120] = True  # de x = 0 a 60 m
        self.assertEqual(bank.outside_vertices(guide.points, footprint, grid), [2, 4])
        self.assertEqual(bank.outside_vertices(guide.points + np.array([0.0, 100.0]), footprint, grid), [1, 2, 3, 4])  # fuera de la rejilla

    def test_a_guide_of_another_shape_is_refused(self) -> None:
        """Una guía sin dos vértices, con un vértice que no es un par de números o repetido, o con la revuelta en un extremo o fuera, no se lee."""
        for table in ({"vertices": [[0, 0]], "revuelta": None}, {"vertices": [[0, 0], [1]], "revuelta": None}, {"vertices": [[0, 0], [1, True]], "revuelta": None},
                      {"vertices": [[0, 0], [0, 0], [1, 1]], "revuelta": None}, {"vertices": [[0, 0], [5, 0], [0, 1]], "revuelta": 1},
                      {"vertices": [[0, 0], [5, 0], [0, 1]], "revuelta": 3}, {"vertices": [[0, 0], [5, 0], [0, 1]], "revuelta": True}, {"revuelta": None}):
            with self.subTest(table=table), self.assertRaises(bank.BankShapeError):
                bank.DrawnGuide.from_mapping(table)


if __name__ == "__main__":
    unittest.main()
