# SPDX-License-Identifier: GPL-3.0-or-later
"""La comparación del banco A de las roturas de cabeza y pie con datos inventados (spec 028, T29; CE-028-06; RF-028-16, RF-028-19; D-13).

``tests/banco/a/test_breaklines.py`` solo lo ejecuta el arnés de los bancos con el banco real. Aquí se comprueba, en el «verde», que se omite sin la variable, la tolerancia de D-13
(``check_totals``, ``unmatched_levels``, ``on_multiple``), las bermas drenadas a la cota de su berma (``to_berm_levels``, decisión (a) del cierre), las cuentas de la salida (``by_level``, ``covered``, ``jaggedness``) y la lectura del fichero privado, con cifras inventadas."""

from __future__ import annotations

import contextlib
import io
import os
import unittest
from unittest import mock

import numpy as np

from tests.banco.a import test_breaklines as bank
from tests.support.bank_folder import BankShapeError


def line(kind: str, level: float, points: list[tuple[float, float]]) -> bank.Line:
    """Una línea inventada a la cota ``level``."""
    xy = np.asarray(points, dtype=np.float64)
    return bank.Line(kind, level, np.column_stack([xy, np.full(len(xy), level)]))


class SkippedTest(unittest.TestCase):
    def test_it_is_skipped_without_the_variable_and_says_how_to_run_it(self) -> None:
        """CE-028-06: sin ``GEOBLENDER_BANK_A_DIR`` la comparación se omite con la orden que la activa."""
        environ = {key: value for key, value in os.environ.items() if key != bank.ENV}
        suite = unittest.TestLoader().loadTestsFromTestCase(bank.BreaklinesBankTest)
        result = unittest.TestResult()
        with mock.patch.dict(os.environ, environ, clear=True), contextlib.redirect_stderr(io.StringIO()):
            suite.run(result)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(result.testsRun, 0)
        ((_, reason),) = result.skipped
        self.assertIn("OMITIDO: a", reason)
        self.assertIn("tools/check.py --banco", reason)


class ToleranceTest(unittest.TestCase):
    def test_a_the_levels_on_a_multiple(self) -> None:
        """CE-028-06, D-13: una cota está en un múltiplo de 5 si dista de él ±0,05 m como mucho."""
        self.assertTrue(bank.on_multiple(310.0, 5.0, 0.05))
        self.assertTrue(bank.on_multiple(309.96, 5.0, 0.05))
        self.assertFalse(bank.on_multiple(307.3, 5.0, 0.05))
        self.assertFalse(bank.on_multiple(310.06, 5.0, 0.05))

    def test_b_the_totals_inside_their_tolerance_pass_and_the_others_are_named(self) -> None:
        """CE-028-06, D-13: la longitud total por tipo, ±5 %; la que sale, con su cifra."""
        checks = bank.check_totals({"crest": 1040.0, "toe": 1060.0}, {"crest": 1000.0, "toe": 1000.0}, 5.0)
        self.assertEqual([(kind, inside) for kind, inside, _text in checks], [("crest", True), ("toe", False)])
        self.assertIn("+6,000 %", checks[1][2])
        self.assertEqual([inside for _kind, inside, _text in bank.check_totals({"crest": 949.0}, {"crest": 1000.0}, 5.0)], [False, True],
                         "−5,1 % sale; sin pies en ninguno de los dos, no hay diferencia")

    def test_c_a_level_without_its_pair_is_named(self) -> None:
        """CE-028-06, RF-028-16: cada cota de Geoblender tiene la suya en el guion a ±0,05 m."""
        self.assertEqual(bank.unmatched_levels([300.0, 305.04, 312.5], [300.0, 305.0, 310.0], 0.05), [312.5])


class FiguresTest(unittest.TestCase):
    def test_a_lengths_by_level(self) -> None:
        """CE-028-06: la longitud en planta por cota de un tipo, de menor a mayor."""
        lines = [line("crest", 305.0, [(0.0, 0.0), (3.0, 4.0)]), line("crest", 300.0, [(0.0, 0.0), (6.0, 8.0)]), line("toe", 300.0, [(0.0, 0.0), (1.0, 0.0)]),
                 line("crest", 305.0, [(0.0, 0.0), (0.0, 2.5)])]
        self.assertEqual(bank.by_level(lines, "crest"), {300.0: 10.0, 305.0: 7.5})

    def test_b_covered(self) -> None:
        """CE-028-06: lo que de unas líneas queda a una celda de otras: todo, la misma; nada, otra a 10 m."""
        here = [np.array([[0.2, 0.2, 300.0], [20.2, 0.2, 300.0]])]
        self.assertEqual(bank.covered(here, here), 1.0)
        self.assertEqual(bank.covered(here, [np.array([[0.2, 10.2, 300.0], [20.2, 10.2, 300.0]])]), 0.0)
        self.assertEqual(bank.covered([], here), 1.0)

    def test_c_jaggedness(self) -> None:
        """CE-028-06: una recta no tiene quiebro (1); unos dientes de 0,5 m, sí (más de 1)."""
        straight = [np.array([[0.0, 0.0, 300.0], [5.0, 0.0, 300.0], [10.0, 0.0, 300.0]])]
        self.assertAlmostEqual(bank.jaggedness(straight), 1.0)
        teeth = [np.array([[float(x), 0.5 * (x % 2), 300.0] for x in range(11)])]
        self.assertGreater(bank.jaggedness(teeth, 1.0), 1.05)


class DrainedBermsTest(unittest.TestCase):
    def test_a_the_cells_within_the_level_tolerance_take_the_level_of_their_berm(self) -> None:
        """CE-028-06, D-13, decisión (a) del cierre: las celdas con movimiento a ±0,05 m de la cota de su berma (ancla + k · altura) pasan a esa cota, también la que el fichero guarda
        en float32 un pelo por encima de los 0,05 m; las de más, las que no se mueven y las que no tienen cota se quedan. Ancla 290 m y bancos de 4 m, inventados."""
        values = np.array([[302.0, 302.02, float(np.float32(302.05)), 302.07, 306.0],
                           [np.nan, 301.97, 302.04, 303.5, 298.0]])
        before = values.copy()
        moved = np.ones(values.shape, dtype=bool)
        moved[1, 2] = False
        found, count = bank.to_berm_levels(values, moved, 4.0, 290.0, 0.05)
        expected = np.array([[302.0, 302.0, 302.0, 302.07, 306.0],
                             [np.nan, 302.0, 302.04, 303.5, 298.0]])
        np.testing.assert_array_equal(found, expected)
        self.assertEqual(count, 3, "las que cambian de cota: 302,02, 302,05 y 301,97")
        np.testing.assert_array_equal(values, before)

    def test_b_an_anchor_grid(self) -> None:
        """CE-028-06, decisión (a): con una rejilla de anclas, la cota de la berma de cada celda sale de su ancla."""
        values = np.array([[302.03, 303.03]])
        found, count = bank.to_berm_levels(values, np.ones(values.shape, dtype=bool), 4.0, np.array([[290.0, 291.0]]), 0.05)
        np.testing.assert_array_equal(found, [[302.0, 303.0]])
        self.assertEqual(count, 2)


class PrivateFileTest(unittest.TestCase):
    def test_a_the_expected_figures(self) -> None:
        """CE-028-06: las tolerancias, la equidistancia y las longitudes por superficie del fichero privado (cifras inventadas)."""
        found = bank.Expected.from_mapping({"cota_tolerancia_m": 0.05, "longitud_tolerancia_pct": 5.0, "multiplo_m": 5.0,
                                            "longitudes_m": {"alta": {"crest": 100.0, "toe": 120.0, "platform": 30.0}}})
        self.assertEqual((found.level_tol_m, found.length_tol_pct, found.multiple_m), (0.05, 5.0, 5.0))
        self.assertEqual(found.totals, {"alta": {"crest": 100.0, "toe": 120.0, "platform": 30.0}})
        with self.assertRaises(BankShapeError):
            bank.Expected.from_mapping({"cota_tolerancia_m": 0.05, "longitud_tolerancia_pct": 5.0, "multiplo_m": 5.0, "longitudes_m": {"alta": 3}})

    def test_b_the_shape(self) -> None:
        """CE-028-06: la forma del banco (patrón con sus grupos, capa, campos, tipos y lados de la ficha); una sin los tres tipos se rechaza."""
        shape = {"patron_roturas": r"(?i)^v(?P<version>\d+)_r_(?P<superficie>a|b)\.gpkg$", "capa": "r", "campo_tipo": "t", "campo_cota": "c",
                 "tipos": {"crest": "arriba", "toe": "abajo", "platform": "llano"}, "lados": {"a": "final", "b": "explotacion"}}
        found = bank.Layout.from_mapping(shape)
        self.assertEqual((found.kinds, found.platform, found.sides), ({"crest": "arriba", "toe": "abajo"}, "llano", {"a": "final", "b": "explotacion"}))
        self.assertTrue(found.lines.match("V3_r_a.gpkg"))
        with self.assertRaises(BankShapeError):
            bank.Layout.from_mapping({**shape, "tipos": {"crest": "arriba"}})
        with self.assertRaises(BankShapeError):
            bank.Layout.from_mapping({**shape, "lados": {"a": "otra"}})


if __name__ == "__main__":
    unittest.main()
