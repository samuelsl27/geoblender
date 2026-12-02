# SPDX-License-Identifier: GPL-3.0-or-later
"""El asiento del eje de una rampa por guía en la cara (spec 032, T04; HU-032-1; RF-032-04 con la DIFF-032a; plan 032 §5.3.1 y §5.4, A2).

``pit_guide_axis.seat`` lleva, en cada estación de la guía (las de la 017, cada ``w`` m), el borde de la banda del lado del hueco (en «dentro»,
el del lado de la roca) a la curva de nivel de la cara a la cota de la rasante, desplazado el margen hacia la roca, e itera guía → asiento →
longitud → rasante hasta que ninguna abscisa se mueve más de 1 mm (tope de 10 vueltas). Se compara con el oráculo a mano
(``tests/support/pit_guide_hand.py``) y con la forma cerrada de la cara plana; los rechazos (el desvío que haría falta, la cara que no llega a la
cota, el asiento que no converge) nombran la rampa, el campo, el valor y el lugar (UI-09). Los valores son de prueba, inventados.
"""

from __future__ import annotations

import math
import unittest
from fractions import Fraction
from unittest import mock

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender

grid_mod = import_geoblender("gis.grid")
messages = import_geoblender("design.messages")
pit_guide = import_geoblender("design.pit_guide")
axis_mod = import_geoblender("design.pit_guide_axis")

NAME = "RAMPA_GUIA"
CODE = "rampa_guia"
DEVIATION_FIELD = "des.pitramp.rampa_guia.deviation_m"
GUIDE_FIELD = "des.pitramp.rampa_guia.guide"
MM = 1e-3
PLANE = hand.PlaneFace(origin=(0.0, 0.0), rock=(0.0, 1.0))
"""La cara plana ``z = 400 + √3·y``: la roca al norte."""
EAST = ((0.0, -3.0), (100.0, -3.0))
"""Una guía recta hacia el este, 3 m al sur del pie de la cara plana (la roca a su izquierda)."""


def guide_of(points: object, start: float = 400.0, top: float = 420.0) -> object:
    """La guía ya leída (``pit_guide.Guide``) de ``points``, con sus cotas."""
    found = np.array(points, dtype=np.float64)
    found.flags.writeable = False
    return pit_guide.Guide(NAME, 1, found, tuple(range(1, len(found) + 1)), float(start), float(top), CODE)


def engine(points: object, face: object = PLANE.surface, *, start: float = 400.0, top: float = 420.0, mode: str = "widen",
           deviation_m: float = 15.0, margin_m: float = hand.MARGIN_M) -> object:
    return axis_mod.seat(guide_of(points, start, top), face, gradient_pct=10.0, deviation_m=deviation_m, margin_m=margin_m,
                         half_width_m=hand.WIDTH_M / 2, mode=mode, station_m=hand.STATION_M)


def oracle(points: object, face: object = PLANE.surface, *, start: float = 400.0, top: float = 420.0, mode: str = "widen",
           deviation_m: float = 15.0, rock: str = "left", margin_m: float = hand.MARGIN_M) -> object:
    grade = hand.Grade(Fraction(int(start)), Fraction(int(top)), hand.GRADIENT)
    return hand.seat(points, face, grade, deviation_m=deviation_m, mode=mode, rock=rock, margin_m=margin_m)


def worst(a: np.ndarray, b: np.ndarray) -> float:
    """La mayor diferencia (m) entre dos arrays de puntos `(n, 2)` (distancia) o de números `(n,)`."""
    d = np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    return float(np.max(np.abs(d) if d.ndim == 1 else np.linalg.norm(d, axis=-1)))


class SeatOnAPlaneTest(unittest.TestCase):
    """RF-032-04: la cara plana, con la guía recta paralela a su rumbo."""

    def test_widen_matches_the_closed_form_and_the_oracle(self) -> None:
        """RF-032-04 (DIFF-032a): en «ampliar», el borde del lado del hueco a 0,5 m de la curva de nivel hacia la roca y el eje a ``W/2`` más
        allá: ``s = q·σ``, ``z = 400 + 0,1·s`` y el desvío ``7,5 + (z − 400)/tan α``, a ≤ 1 mm, como el oráculo; la roca, a la izquierda."""
        seat = engine(EAST)
        s, z, offset = hand.plane_seat_by_formula(seat.sigma, z_start=400.0, offset0_m=3.0 + hand.MARGIN_M + hand.WIDTH_M / 2)
        self.assertEqual(seat.rock, "left")
        self.assertEqual(len(seat.sigma), 21)
        self.assertLess(float(np.max(np.abs(seat.s - s))), MM)
        self.assertLess(float(np.max(np.abs(seat.z - z))), MM)
        self.assertLess(float(np.max(np.abs(seat.offset - offset))), MM)
        ref = oracle(EAST)
        for name in ("sigma", "guide", "normal", "contour", "edge", "axis", "offset", "s", "z"):
            with self.subTest(campo=name):
                self.assertLess(worst(getattr(seat, name), getattr(ref, name)), MM)
        self.assertAlmostEqual(seat.deviation_m, ref.deviation_m, delta=MM)
        self.assertAlmostEqual(seat.length_m, ref.length_m, delta=MM)
        self.assertLessEqual(seat.iterations, axis_mod.MAX_ITERATIONS)

    def test_inside_puts_the_rock_edge_on_the_contour(self) -> None:
        """RF-032-04 (DIFF-032a), N-3: en «dentro», el borde del lado de la roca en la curva de nivel desplazado el margen hacia la roca (la
        lectura literal del RF) y el eje a ``W/2`` hacia el hueco, como el oráculo; con margen 0, el borde en la curva de nivel."""
        for margin in (hand.MARGIN_M, 0.0):
            with self.subTest(margen=margin):
                seat = engine(EAST, mode="inside", margin_m=margin)
                ref = oracle(EAST, mode="inside", margin_m=margin)
                self.assertLess(worst(seat.axis, ref.axis), MM)
                self.assertLess(float(np.max(np.abs(seat.z - ref.z))), MM)
                self.assertLess(float(np.max(np.abs(np.hypot(*(seat.edge - seat.contour).T) - margin))), 1e-9)
                self.assertLess(worst(seat.edge + hand.WIDTH_M / 2 * -seat.normal, seat.axis), 1e-9)
                level = PLANE.surface(seat.contour)
                self.assertLess(float(np.max(np.abs(level - seat.z))), MM)

    def test_the_margin_goes_toward_the_rock_in_both_modes(self) -> None:
        """RF-032-04 (DIFF-032a), N-3: el margen se lleva hacia la roca en los dos modos (pendiente de Samuel para «dentro»: una sola
        constante, :data:`MARGIN_TOWARD_ROCK`)."""
        self.assertEqual(dict(axis_mod.MARGIN_TOWARD_ROCK), {"widen": 1.0, "inside": 1.0})
        for mode in ("widen", "inside"):
            seat = engine(EAST, mode=mode)
            toward = np.einsum("ij,ij->i", seat.edge - seat.contour, seat.normal)
            self.assertLess(float(np.max(np.abs(toward - hand.MARGIN_M))), 1e-9)

    def test_the_rock_side_is_found_from_the_face(self) -> None:
        """RF-032-04: la misma guía al revés (hacia el oeste) tiene la roca a la derecha y da el mismo eje recorrido al revés, salvo la
        rasante, que sube en el sentido de la guía."""
        west = EAST[::-1]
        seat = engine(west)
        ref = oracle(west, rock="right")
        self.assertEqual(seat.rock, "right")
        self.assertLess(worst(seat.axis, ref.axis), MM)
        self.assertTrue(bool(np.all(seat.normal[:, 1] > 0.99)))

    def test_on_the_project_grid_a_plane_is_exact(self) -> None:
        """RF-032-04, plan A2: la cara de la rejilla, por interpolación bilineal entre centros de celda (la de la 017), reproduce un plano: el
        asiento en una rejilla de 1 m iguala al de la cara exacta a ≤ 1 mm."""
        grid = grid_mod.Grid(-20.0, 60.0, 1.0, 1.0, 140, 90)
        xx, yy = grid.centers()
        surface = PLANE.surface(np.stack([xx, yy], axis=-1))
        on_grid = engine(EAST, axis_mod.grid_face(surface, grid))
        exact = engine(EAST)
        self.assertLess(worst(on_grid.axis, exact.axis), MM)
        self.assertLess(float(np.max(np.abs(on_grid.z - exact.z))), MM)
        outside = axis_mod.grid_face(surface, grid)(np.array([[500.0, 500.0], [0.0, 0.0]]))
        self.assertTrue(math.isnan(float(outside[0])))
        self.assertAlmostEqual(float(outside[1]), 400.0, delta=1e-9)

    def test_absolute_coordinates_keep_the_millimetre(self) -> None:
        """RF-032-04, ADR-0005: la misma cara y la misma guía a 4,4 Mm al norte y 0,7 Mm al este dan el mismo eje (trasladado) a ≤ 1 mm: el
        cálculo va en el marco local del primer vértice."""
        dx, dy = 700000.0, 4400000.0
        moved = hand.PlaneFace(origin=(dx, dy), rock=(0.0, 1.0))
        far = engine([(x + dx, y + dy) for x, y in EAST], moved.surface)
        near = engine(EAST)
        self.assertLess(worst(far.axis - np.array([dx, dy]), near.axis), MM)
        self.assertLess(float(np.max(np.abs(far.z - near.z))), MM)

    def test_the_result_is_read_only_and_the_guide_is_not_modified(self) -> None:
        """RF-032-04, principio 7: la guía no se modifica y los arrays del asiento son de solo lectura."""
        guide = guide_of(EAST)
        before = guide.points.copy()
        seat = axis_mod.seat(guide, PLANE.surface, gradient_pct=10.0, deviation_m=15.0, margin_m=0.5, half_width_m=4.0, mode="widen",
                             station_m=5.0)
        np.testing.assert_array_equal(guide.points, before)
        for name in ("sigma", "guide", "normal", "contour", "edge", "axis", "offset", "s", "z"):
            with self.subTest(campo=name):
                self.assertFalse(getattr(seat, name).flags.writeable)

    def test_the_rasante_stops_at_the_top(self) -> None:
        """RF-032-04: la rasante sube con g desde la cota de arranque hasta la tope y sigue a la tope (el rellano final es de la T06)."""
        seat = engine(EAST, top=405.0)
        self.assertLess(float(np.max(np.abs(seat.z - np.minimum(400.0 + 0.1 * seat.s, 405.0)))), 1e-9)
        self.assertEqual(float(seat.z[-1]), 405.0)

    def test_program_errors(self) -> None:
        """Un modo que no es de la rampa, un paso o un semiancho no positivos son errores del programa (``ValueError``)."""
        for kwargs in ({"mode": "fuera"}, {"station_m": 0.0}, {"half_width_m": 0.0}, {"gradient_pct": 0.0}, {"deviation_m": -1.0},
                       {"margin_m": float("nan")}):
            values = {"gradient_pct": 10.0, "deviation_m": 15.0, "margin_m": 0.5, "half_width_m": 4.0, "mode": "widen", "station_m": 5.0,
                      **kwargs}
            with self.subTest(**{k: str(v) for k, v in kwargs.items()}), self.assertRaises(ValueError):
                axis_mod.seat(guide_of(EAST), PLANE.surface, **values)


class SeatRejectionTest(unittest.TestCase):
    """RF-032-04, CE-032-02, UI-09: los rechazos del asiento."""

    def test_beyond_the_deviation(self) -> None:
        """RF-032-04: con un desvío máximo de 10 m, el eje tendría que apartarse 13,27 m en la última estación: rechazo con la estación, su
        abscisa, el lugar (el punto de la guía), la cota y el desvío que haría falta, el del oráculo a ≤ 1 mm."""
        with self.assertRaises(hand.SeatRejected) as expected:
            oracle(EAST, deviation_m=10.0)
        with self.assertRaises(messages.DesignError) as caught:
            engine(EAST, deviation_m=10.0)
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_deviation")
        self.assertEqual(error.field, DEVIATION_FIELD)
        self.assertEqual(error.value, 10.0)
        self.assertEqual(error.values["station"], expected.exception.station)
        self.assertEqual((error.values["x"], error.values["y"]), (100.0, -3.0))
        self.assertAlmostEqual(error.values["needed"], expected.exception.needed_m, delta=MM)
        self.assertAlmostEqual(error.values["sigma"], 100.0, delta=1e-9)

    def test_the_face_never_reaches_the_level(self) -> None:
        """RF-032-04: una cara que no baja a la cota de la rasante cerca de la guía (siempre por encima): rechazo en la primera estación con
        la cota y el alcance de la búsqueda."""
        with self.assertRaises(messages.DesignError) as caught:
            engine(EAST, lambda p: np.full(np.shape(p)[:-1], 450.0))
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_no_contour")
        self.assertEqual(error.field, DEVIATION_FIELD)
        self.assertEqual((error.values["station"], error.values["x"], error.values["y"]), (0, 0.0, -3.0))
        self.assertEqual(error.values["z"], 400.0)
        self.assertGreater(error.values["reach"], 15.0)

    def test_a_seat_that_does_not_converge(self) -> None:
        """RF-032-04, plan A2: si en el tope de vueltas alguna abscisa aún se mueve más de 1 mm, rechazo claro con las vueltas y lo que se
        movió."""
        with mock.patch.object(axis_mod, "MAX_ITERATIONS", 1), self.assertRaises(messages.DesignError) as caught:
            engine(EAST)
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_seat_diverges")
        self.assertEqual(error.field, GUIDE_FIELD)
        self.assertEqual(error.values["iterations"], 1)
        self.assertGreater(error.values["moved"], MM)

    def test_every_rejection_names_the_ramp_the_field_the_value_and_the_place(self) -> None:
        """RF-032-04, UI-09: cada rechazo nombra la rampa, el campo, el valor y el lugar (x, y), en los dos idiomas."""
        cases = (lambda: engine(EAST, deviation_m=10.0), lambda: engine(EAST, lambda p: np.full(np.shape(p)[:-1], 450.0)))
        for case in cases:
            with self.assertRaises(messages.DesignError) as caught:
                case()
            error = caught.exception
            with self.subTest(code=error.code):
                self.assertIn(f"Rampa «{NAME}»", error.obj)
                self.assertIn(NAME, str(error))
                self.assertIn(error.field, str(error))
                self.assertIn("x = ", str(error))
                english = messages.render(error.code, language="en", **error.values)
                self.assertIn(NAME, english)
                self.assertIn("x = ", english)


if __name__ == "__main__":
    unittest.main()
