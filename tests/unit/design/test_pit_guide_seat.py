# SPDX-License-Identifier: GPL-3.0-or-later
"""El asiento del eje de una rampa por guía en la cara (spec 032, T04 y T30; HU-032-1; RF-032-04 con la DIFF-032a, la DIFF-032c y la
DIFF-032b; plan 032 §5.3.1 y §5.4, A2).

``pit_guide_axis.seat`` lleva, en cada estación de la guía (las de la 017, cada ``w`` m), el borde de la banda del lado del hueco (en «dentro»,
el del lado de la roca) a la curva de nivel de la cara a la cota de la rasante, desplazado el margen hacia la roca en «ampliar» y hacia el
hueco en «dentro», e itera guía → asiento →
longitud → rasante hasta que ninguna abscisa se mueve más de 1 mm (tope de 10 vueltas). La cara es la **cara general** de la corta sin
rampa (T30): ``pit_guide_axis.general_face`` la construye con las polilíneas de los pies («ampliar») o de las crestas («dentro») de los bancos,
reglada entre cada dos, y se compara con la del oráculo. Se compara con el oráculo a mano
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
FAR = np.array([700000.0, 4400000.0])
"""Un origen lejano (UTM, 4,4 Mm al norte): el resultado no cambia (ADR-0005)."""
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
        """RF-032-04 (DIFF-032a y DIFF-032b): en «dentro», el borde del lado de la roca en la curva de nivel desplazado el margen hacia el
        hueco y el eje a ``W/2`` más allá, hacia el hueco, como el oráculo; con margen 0, el borde en la curva de nivel."""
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

    def test_the_margin_goes_toward_the_rock_in_widen_and_toward_the_hollow_inside(self) -> None:
        """RF-032-04 (DIFF-032a y DIFF-032b): el margen se lleva hacia la roca en «ampliar» (toda la banda en desmonte) y hacia el hueco en
        «dentro» (la banda sobre lo que se deja, sin excavar la franja del margen); el sentido, en una sola constante,
        :data:`MARGIN_TOWARD_ROCK`."""
        self.assertEqual(dict(axis_mod.MARGIN_TOWARD_ROCK), {"widen": 1.0, "inside": -1.0})
        for mode, sign in (("widen", 1.0), ("inside", -1.0)):
            with self.subTest(modo=mode):
                seat = engine(EAST, mode=mode)
                toward = np.einsum("ij,ij->i", seat.edge - seat.contour, seat.normal)
                self.assertLess(float(np.max(np.abs(toward - sign * hand.MARGIN_M))), 1e-9)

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


def offset_ring(floor: np.ndarray, distance: float, step_deg: float) -> np.ndarray:
    """El anillo a ``distance`` (m) del fondo convexo ``floor`` (antihorario): sus lados desplazados y, en cada vértice, el arco de ese radio
    con un vértice cada ``step_deg`` como mucho (las cuerdas, por dentro del arco: la flecha es ``r·(1 − cos(paso/2))``)."""
    ring = np.asarray(floor, dtype=np.float64)
    if distance == 0.0:
        return ring.copy()
    found = []
    count = len(ring)
    for i in range(count):
        before, here, after = ring[i - 1], ring[i], ring[(i + 1) % count]
        a0 = math.atan2(*(here - before)[::-1]) - math.pi / 2
        a1 = math.atan2(*(after - here)[::-1]) - math.pi / 2
        turn = (a1 - a0) % (2 * math.pi)
        steps = max(1, int(math.ceil(math.degrees(turn) / step_deg)))
        for k in range(steps + 1):
            angle = a0 + turn * k / steps
            found.append(here + distance * np.array([math.cos(angle), math.sin(angle)]))
    return np.array(found)


def pit_lines(mode: str, step_deg: float, origin: np.ndarray | None = None) -> list[tuple[float, np.ndarray]]:
    """Las polilíneas de la corta de CE-032-01 con que se construye su cara general: en «ampliar», los pies de sus seis bancos (400 a 450 m) y
    la coronación (460 m); en «dentro», el pie del fondo (400 m) y las crestas de sus seis bancos (410 a 460 m)."""
    floor = np.array(hand.CE01_FLOOR)
    crest = hand.HEIGHT_M / hand.TAN_FACE
    if mode == "widen":
        offsets = [k * hand.RUN_M for k in range(6)] + [5 * hand.RUN_M + crest]
    else:
        offsets = [0.0] + [k * hand.RUN_M + crest for k in range(6)]
    shift = np.zeros(2) if origin is None else origin
    return [(400.0 + 10.0 * k, offset_ring(floor, d, step_deg) + shift) for k, d in enumerate(offsets)]


class GeneralFaceTest(unittest.TestCase):
    """RF-032-04 (DIFF-032c), T30: ``general_face``, la cara general construida con las polilíneas de los pies o de las crestas de la 018."""

    pit = hand.ce01_pit()
    distances = np.linspace(-20.0, 80.0, 401)

    def sample(self) -> np.ndarray:
        """Puntos de 0 a 80 m del fondo de CE-032-01 hacia el sur, el este y el noroeste (dos lados y una esquina) y dentro del fondo."""
        rays = []
        for centre, direction in (((30.0, 0.0), (0.0, -1.0)), ((100.0, 47.5), (0.976, -0.217)), ((-5.0, 95.0), (-0.6, 0.8))):
            rays.append(np.asarray(centre) + np.maximum(self.distances, 0.0)[:, None] * np.asarray(direction) / math.hypot(*direction))
        rays.append(np.array([[40.0, 60.0], [10.0, 20.0]]))
        return np.concatenate(rays)

    def test_widen_and_inside_equal_the_hand_ones(self) -> None:
        """RF-032-04 (DIFF-032c): con los pies (y la coronación) la de «ampliar» y con el pie del fondo y las crestas la de «dentro», reglada
        entre cada dos polilíneas (``z_k + Δz·d_k/(d_k + d_k+1)``), igual a la del oráculo a ≤ 1 mm con las esquinas en arcos de 0,5° (la flecha,
        ≤ 0,6 mm a 60 m); dentro del fondo, su cota; fuera de la coronación, la suya; a 4,4 Mm al norte, lo mismo."""
        points = self.sample()
        for mode in ("widen", "inside"):
            expected = self.pit.general(points, mode)
            for origin in (None, FAR):
                with self.subTest(modo=mode, lejos=origin is not None):
                    face = axis_mod.general_face(pit_lines(mode, 0.5, origin))
                    shift = 0.0 if origin is None else origin
                    self.assertLess(float(np.max(np.abs(face(points + shift) - expected))), MM)
        face = axis_mod.general_face(pit_lines("widen", 0.5))
        self.assertEqual(float(face(np.array([40.0, 60.0]))), 400.0)
        self.assertEqual(float(face(np.array([400.0, 60.0]))), 460.0)
        self.assertEqual(face(np.zeros((3, 4, 2))).shape, (3, 4))
        self.assertTrue(math.isnan(float(face(np.array([math.nan, 0.0])))))

    def test_the_seat_on_it_equals_the_hand_one(self) -> None:
        """RF-032-04 (DIFF-032c), CE-032-01: el asiento de los tres primeros vértices de la guía de CE-032-01 (hasta 409 m, rodeando la esquina
        de ``(60, 0)``) en la cara general construida con los pies de la 018 es el del oráculo en su cara general exacta a ≤ 1 mm."""
        guide = guide_of(hand.CE01_GUIDE[:3], top=409.0)
        found = axis_mod.seat(guide, axis_mod.general_face(pit_lines("widen", 0.5)), gradient_pct=10.0, deviation_m=hand.CE01_DEVIATION_M,
                              margin_m=hand.MARGIN_M, half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M)
        ref = hand.seat(hand.CE01_GUIDE[:3], hand.ce01_general, hand.Grade(Fraction(400), Fraction(409)),
                        deviation_m=hand.CE01_DEVIATION_M)
        self.assertEqual(found.rock, "right")
        for name in ("contour", "edge", "axis", "s", "z"):
            with self.subTest(campo=name):
                self.assertLess(worst(getattr(found, name), getattr(ref, name)), MM)

    def test_any_ring_by_brute_force(self) -> None:
        """RF-032-04 (DIFF-032c): con un anillo interior en L (con un vértice entrante) dado en sentido horario y uno exterior cuadrado, en
        6.400 puntos (también junto a los vértices y sobre las celdas del índice), la cota reglada es la de medir todos los tramos y el
        dentro o fuera por par-impar, a ≤ 10⁻⁹ m."""
        inner = np.array([(0.0, 0.0), (0.0, 30.0), (12.0, 30.0), (12.0, 12.0), (30.0, 12.0), (30.0, 0.0)])
        outer = np.array([(-20.0, -20.0), (50.0, -20.0), (50.0, 50.0), (-20.0, 50.0)])
        face = axis_mod.general_face([(400.0, inner), (410.0, outer)])
        xs = np.linspace(-30.0, 60.0, 80)
        points = np.stack(np.meshgrid(xs, xs), axis=-1).reshape(-1, 2)

        def brute(ring: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            a, b = ring, np.roll(ring, -1, axis=0)
            rel = points[:, None, :] - a[None]
            e = b - a
            u = np.clip(np.einsum("pki,ki->pk", rel, e) / np.einsum("ki,ki->k", e, e), 0.0, 1.0)
            d = np.hypot(*(rel - u[..., None] * e[None]).transpose(2, 0, 1)).min(axis=1)
            spans = (a[:, 1] <= points[:, 1:2]) != (b[:, 1] <= points[:, 1:2])
            with np.errstate(divide="ignore", invalid="ignore"):
                cross = a[:, 0] + (points[:, 1:2] - a[:, 1]) * e[:, 0] / e[:, 1]
            return d, np.count_nonzero(spans & (points[:, 0:1] < cross), axis=1) % 2 == 1

        d0, in0 = brute(inner)
        d1, in1 = brute(outer)
        expected = np.where(in0, 400.0, np.where(in1, 400.0 + 10.0 * d0 / (d0 + d1), 410.0))
        self.assertLess(float(np.max(np.abs(face(points) - expected))), 1e-9)

    def test_program_errors(self) -> None:
        """Menos de dos polilíneas, cotas que no suben, un anillo de menos de tres vértices o con algo que no es finito son errores del
        programa (``ValueError``)."""
        lines = pit_lines("widen", 5.0)
        for bad in ([lines[0]], [lines[1], lines[0]], [lines[0], (410.0, lines[1][1][:2])],
                    [lines[0], (410.0, np.vstack([lines[1][1], [[math.nan, 0.0]]]))]):
            with self.subTest(polilineas=len(bad)), self.assertRaises(ValueError):
                axis_mod.general_face(bad)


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
