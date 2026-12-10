# SPDX-License-Identifier: GPL-3.0-or-later
"""La serie de perfiles desde un eje (spec 028, T03; RF-028-07 y 08; D-8; plan 028 §5.3 y §5.4 A3).

``gis.profiles.series`` frente al oráculo a mano (``tests/support/profile_hand.py``): los mismos PK y nombres («P-0+050», D-8), los
mismos transversales bit a bit —del extremo izquierdo (abscisa 0) al derecho mirando en el sentido del eje, perpendiculares a la
tangente del tramo y, en un vértice interior, a la bisectriz (±0,01°)—, el longitudinal opcional (la propia traza del eje), los
cruces como pares de PK que se avisan sin recortar ni mover nada, y el rechazo del paso mayor que el eje con el valor del paso.
Ejes y valores inventados.
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from tests.support import profile_hand as hand
from tests.support.package import import_geoblender

gis = import_geoblender("gis")
messages = import_geoblender("gis.messages")
profiles = import_geoblender("gis.profiles")

TOL_DEG = 0.01  # RF-028-07: perpendicular a la tangente ±0,01°
E0, N0 = hand.E0, hand.N0
L_AXIS = [(E0 + 20.0, N0 + 20.0), (E0 + 170.0, N0 + 20.0), (E0 + 170.0, N0 + 140.0)]
"""Eje en L de 150 + 120 m (el de CE-028-03)."""


def _arc(radius: float, sweep_deg: float, pieces: int, centre: tuple[float, float] = (E0 + 300.0, N0 + 300.0)) -> np.ndarray:
    """Un arco poligonal de ``pieces`` tramos, en sentido antihorario desde el este del centro."""
    angles = np.radians(np.linspace(0.0, sweep_deg, pieces + 1))
    return np.column_stack([centre[0] + radius * np.cos(angles), centre[1] + radius * np.sin(angles)])


AXES = (
    np.array(L_AXIS),
    _arc(120.0, 90.0, 9),
    np.array([(E0 + 5.3, N0 + 7.1), (E0 + 5.3 + 400.0 * math.cos(math.radians(-81.0)),
                                      N0 + 7.1 + 400.0 * math.sin(math.radians(-81.0)))]),
    np.array([(E0, N0), (E0 + 37.3, N0 + 12.9), (E0 + 61.0, N0 - 40.2), (E0 + 140.7, N0 - 41.0), (E0 + 150.0, N0 + 30.0)]),
)
CASES = ((0.0, 50.0, 25.0, 25.0), (12.5, 20.0, 10.0, 40.0), (3.7, 7.3, 0.0, 15.0), (0.0, 30.0, 60.0, 5.0))


def _series(axis, start=0.0, step=50.0, left=25.0, right=25.0, **kwargs):
    return profiles.series(np.asarray(axis, dtype=np.float64), start, step, left, right, **kwargs)


class SeriesTest(unittest.TestCase):
    def test_same_series_as_the_oracle(self) -> None:
        """RF-028-07 (A3): los PK, los nombres, los transversales y las tangentes del oráculo, bit a bit, con cuatro ejes (en L, un
        arco, uno a −81° y uno quebrado) y cuatro combinaciones de abscisa inicial, paso y semianchos."""
        for axis in AXES:
            for start, step, left, right in CASES:
                with self.subTest(axis=axis.tolist(), case=(start, step, left, right)):
                    found = _series(axis, start, step, left, right)
                    expected = hand.series(axis, start, step, left, right)
                    self.assertEqual([p.pk_m for p in found.profiles], [p.pk_m for p in expected])
                    self.assertEqual([p.name for p in found.profiles], [p.name for p in expected])
                    for got, want in zip(found.profiles, expected, strict=True):
                        self.assertEqual(got.trace.shape, (2, 2))
                        self.assertEqual(got.trace.dtype, np.float64)
                        self.assertTrue(np.array_equal(got.trace, want.trace), got.name)
                        self.assertTrue(np.array_equal(got.tangent, want.tangent), got.name)
                    self.assertEqual(list(found.crossings), hand.crossings(expected))

    def test_each_cross_section_is_perpendicular(self) -> None:
        """RF-028-07: cada transversal, perpendicular a la tangente del eje ±0,01° (la del tramo; en un vértice, la bisectriz), y
        de longitud ``left + right``."""
        for axis in AXES:
            found = _series(axis, 0.0, 10.0, 12.0, 30.0)
            for item in found.profiles:
                with self.subTest(axis=axis.tolist(), pk=item.pk_m):
                    self.assertLessEqual(hand.perpendicular_error_deg(axis, item), TOL_DEG)
                    self.assertAlmostEqual(float(np.hypot(*(item.trace[1] - item.trace[0]))), 42.0, delta=1e-9)

    def test_vertex_uses_the_bisector(self) -> None:
        """A3: en el vértice interior del eje en L (PK 150) la tangente es la bisectriz de este y norte; en el final, la del último
        tramo."""
        found = _series(L_AXIS, 0.0, 50.0, 25.0, 25.0)
        at_vertex = next(p for p in found.profiles if p.pk_m == 150.0)
        self.assertTrue(np.allclose(at_vertex.tangent, [math.sqrt(0.5), math.sqrt(0.5)], atol=1e-15))
        self.assertTrue(np.array_equal(found.profiles[0].tangent, [1.0, 0.0]))
        self.assertTrue(np.array_equal(found.profiles[-1].tangent, [0.0, 1.0]))

    def test_abscissa_zero_is_on_the_left(self) -> None:
        """RF-028-07: la abscisa 0 del transversal es su extremo izquierdo mirando en el sentido del eje. Eje hacia el este: la
        izquierda es el norte; con 10 m a la izquierda y 30 a la derecha, el extremo 0 está 10 m al norte del eje."""
        axis = [(E0, N0), (E0 + 100.0, N0)]
        found = _series(axis, 0.0, 25.0, 10.0, 30.0)
        for item in found.profiles:
            with self.subTest(pk=item.pk_m):
                self.assertAlmostEqual(float(item.trace[0, 1]), N0 + 10.0, delta=1e-9)
                self.assertAlmostEqual(float(item.trace[1, 1]), N0 - 30.0, delta=1e-9)
                self.assertAlmostEqual(float(item.trace[0, 0]), E0 + item.pk_m, delta=1e-9)
        reverse = _series(axis[::-1], 0.0, 25.0, 10.0, 30.0)
        self.assertAlmostEqual(float(reverse.profiles[0].trace[0, 1]), N0 - 10.0, delta=1e-9)

    def test_pk_names(self) -> None:
        """D-8: el nombre es el PK «P-<km>+<m con tres cifras>», con los decimales tras una coma; como el oráculo, y sin
        «P-0+1000» al redondear al milímetro."""
        for pk in (0.0, 50.0, 250.5, 1050.0, 12345.678, 999.25, 3000.0, 7.3 * 11):
            with self.subTest(pk=pk):
                self.assertEqual(profiles.pk_name(pk), hand.pk_name(pk))
        self.assertEqual(profiles.pk_name(50.0), "P-0+050")
        self.assertEqual(profiles.pk_name(1250.5), "P-1+250,5")
        self.assertEqual(profiles.pk_name(999.9996), "P-1+000")
        self.assertEqual(profiles.pk_name(49.99999999999), "P-0+050")

    def test_longitudinal_is_the_axis(self) -> None:
        """RF-028-07: sin marcar, no hay longitudinal; marcado, es la propia traza del eje (una copia en float64)."""
        axis = np.array(L_AXIS)
        self.assertIsNone(_series(axis).longitudinal)
        found = _series(axis, longitudinal=True)
        self.assertTrue(np.array_equal(found.longitudinal, axis))
        self.assertIsNot(found.longitudinal, axis)
        self.assertEqual(found.longitudinal.dtype, np.float64)
        self.assertAlmostEqual(found.length_m, 270.0, delta=1e-9)

    def test_input_is_not_modified(self) -> None:
        """Constitución (no se modifica una entrada): el eje, de solo lectura, queda igual."""
        axis = np.array(L_AXIS)
        axis.flags.writeable = False
        before = axis.copy()
        _series(axis, longitudinal=True)
        self.assertTrue(np.array_equal(axis, before))


class CrossingsTest(unittest.TestCase):
    """RF-028-08: los transversales que se cortan dentro de su semiancho (una curva cerrada) se avisan con sus PK y no se recortan
    ni se mueven."""

    def test_tight_curve_warns_with_the_pks(self) -> None:
        axis = _arc(20.0, 180.0, 12)
        found = _series(axis, 0.0, 10.0, 30.0, 30.0)
        expected = hand.series(axis, 0.0, 10.0, 30.0, 30.0)
        pairs = hand.crossings(expected)
        self.assertGreater(len(pairs), 0)
        self.assertEqual(list(found.crossings), pairs)
        for got, want in zip(found.profiles, expected, strict=True):
            self.assertTrue(np.array_equal(got.trace, want.trace), "ningún transversal se recorta ni se mueve")
        self.assertEqual(len(found.warnings), 1)
        text = found.warnings[0]
        for a, b in pairs:
            self.assertIn(f"{profiles.pk_name(a)} / {profiles.pk_name(b)}", text)
        self.assertEqual(messages.MESSAGES["gis.profile_series_crossings"].severity, "warning")

    def test_overlapping_and_touching_sections(self) -> None:
        """Dos transversales que solo se tocan en un extremo o que se solapan en línea cuentan como cruce, como en el oráculo."""
        axis = [(E0, N0), (E0 + 10.0, N0), (E0 + 10.0, N0 + 10.0), (E0, N0 + 10.0)]
        for left, right in ((5.0, 5.0), (10.0, 0.0), (0.0, 10.0), (2.0, 2.0)):
            with self.subTest(left=left, right=right):
                found = _series(axis, 0.0, 5.0, left, right)
                self.assertEqual(list(found.crossings), hand.crossings(hand.series(axis, 0.0, 5.0, left, right)))

    def test_straight_axis_has_no_crossings(self) -> None:
        found = _series([(E0, N0), (E0 + 3000.0, N0 + 10.0)], 0.0, 50.0, 200.0, 200.0)
        self.assertEqual(found.crossings, ())
        self.assertEqual(found.warnings, ())


class RejectionTest(unittest.TestCase):
    """RF-028-08: el paso mayor que el eje rechaza la serie con el valor del paso; lo que no es una entrada válida del programa es
    un ``ValueError``."""

    def test_step_longer_than_the_axis(self) -> None:
        with self.assertRaises(gis.GisError) as caught:
            _series(L_AXIS, 0.0, 300.5, 25.0, 25.0)
        error = caught.exception
        self.assertEqual(error.code, "gis.profile_series_step_too_long")
        self.assertEqual(error.field, "step_m")
        self.assertEqual(error.value, 300.5)
        self.assertIn("300,5 m", error.text)
        self.assertIn("270", error.text)
        self.assertIn("300.5 m", messages.render(error.code, language="en", **error.values))

    def test_step_equal_to_the_axis(self) -> None:
        """El paso igual a la longitud del eje vale: dos transversales, en el principio y en el final."""
        found = _series(L_AXIS, 0.0, 270.0, 25.0, 25.0)
        self.assertEqual([p.name for p in found.profiles], ["P-0+000", "P-0+270"])

    def test_start_outside_the_axis(self) -> None:
        with self.assertRaises(gis.GisError) as caught:
            _series(L_AXIS, 280.0, 5.0, 25.0, 25.0)
        self.assertEqual(caught.exception.code, "gis.profile_series_start_outside_axis")
        self.assertEqual(caught.exception.field, "start_m")
        self.assertIn("280 m", caught.exception.text)

    def test_program_errors(self) -> None:
        for args in ((0.0, 0.0, 1.0, 1.0), (0.0, -5.0, 1.0, 1.0), (0.0, math.nan, 1.0, 1.0), (0.0, 10.0, -1.0, 1.0),
                     (0.0, 10.0, 0.0, 0.0), (math.inf, 10.0, 1.0, 1.0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                _series(L_AXIS, *args)
        for axis in ([(E0, N0)], [(E0, N0), (E0, N0), (E0 + 5.0, N0)], np.zeros((3, 3))):
            with self.subTest(axis=axis), self.assertRaises(ValueError):
                _series(axis)


if __name__ == "__main__":
    unittest.main()
