# SPDX-License-Identifier: GPL-3.0-or-later
"""El bucle de la rampa dentro de ``ascend`` (spec 018, T21c; HU-018-3; RF-018-16 a 21, RF-018-25; CE-018-05 y 06; plan 018 §5.4 A8 y A9).

CE-018-05 y 06 por ``pit_bench.ascend`` con las rampas de la corta (``job.ramps``, ``job.road_profiles`` y ``job.ramp_starts`` ya resueltos): 100 m de rampa por banco a 8,000 %
en la espiral (573 m de eje con los enlaces) y 80 m por banco en el zig-zag, con las aristas del pie partidas en los extremos del tramo y la cresta retranqueada con el término."""

from __future__ import annotations

import dataclasses
import math
import unittest

import numpy as np

from tests.support import pit_data as pd
from tests.support import pit_ramp_hand as hand
from tests.support import road_data as rd
from tests.support.package import import_geoblender
from tests.unit.design import test_pit_bench_down as down
from tests.unit.design import test_pit_bench_up as up

pit_bench = import_geoblender("design.pit_bench")
pit_model = import_geoblender("design.pit_model")
pit_ramp = import_geoblender("design.pit_ramp")
ramp_def = import_geoblender("design.pit_ramp_def")
messages = import_geoblender("design.messages")

W = float(hand.SECTION_M)
FACE_DEG = 65.0
ARC_PARAMS = up.params(arc_tol_m=pd.HYPOTHESES.arc_m, simplify_m=1e-6)
"""La tolerancia de arco de la corta con rampa (5 cm, la de la prueba de la T15: con 1 mm el desfase con la cara que salta ``W`` en cada rampa cuesta 36 s)."""


def road(**changes: float) -> object:
    return rd.road_profile(dataclasses.replace(rd.PIT_ROAD, **changes))


def spiral_job(start: object = None, **changes: object) -> object:
    profile = road(min_radius_m=7.0)
    ramp = ramp_def.PitRampDef("rampa", "Rampa 1", "spiral", "ccw", "banco 0", 8.0, profile.code, 0.0)
    return up.job(ramps=(ramp,), road_profiles=(profile,), ramp_starts=(start or pit_model.RampStart("rampa", bench=0),), params=ARC_PARAMS, **changes)


def zigzag_job(**changes: object) -> object:
    profile = road(min_radius_m=8.0)
    ramp = ramp_def.PitRampDef("rampa", "Rampa 1", "zigzag", "ccw", "banco 0", 10.0, profile.code, 0.0, 12.0, 40.0)
    sources = (pit_model.PitSource("fondo", pd.absolute(pd.rect_ring(pd.ZIGZAG_LENGTH_M, pd.ZIGZAG_WIDTH_M)), pd.FLOOR_Z_M),)
    return up.job(ramps=(ramp,), road_profiles=(profile,), ramp_starts=(pit_model.RampStart("rampa", bench=0),), sources=sources, params=ARC_PARAMS, **changes)


def line_of(found: object, kind: str, bench: int) -> np.ndarray:
    return next(item for item in found.polylines if item.kind == kind and item.bench == bench).vertices[:, :2]


class SpiralTest(unittest.TestCase):
    """CE-018-05 por ``ascend``: 100 m de rampa por banco a 8,000 %, 573 m de eje."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.found = pit_bench.ascend(spiral_job())
        cls.checked = cls.found.ramps[0]

    def test_five_benches_and_one_checked_ramp(self) -> None:
        self.assertEqual(self.found.count, 5)
        self.assertEqual(len(self.found.ramps), 1)
        self.assertEqual(self.checked.code, "rampa")
        self.assertTrue(self.found.reliable)

    def test_levels_and_gradient(self) -> None:
        """CE-018-05: la cota de cada banco, su ancla, y la pendiente del eje, la de la rampa."""
        self.assertEqual(set(np.unique(self.checked.benches)), {0, 1, 2, 3, 4})
        self.assertEqual((float(self.checked.z[0]), float(self.checked.z[-1])), (158.0, 198.0))
        self.assertLessEqual(self.checked.max_gradient_pct, 8.05)

    def test_100_m_of_ramp_per_bench(self) -> None:
        """CE-018-05: la construcción da 5 tramos de 100 m a 8,000 % (a ≤ 10⁻⁹) y un eje de unos 573 m."""
        total = hand.spiral_totals()
        axis = self.checked.path.axis
        self.assertAlmostEqual(axis[-1, 2] - axis[0, 2], 40.0, delta=1e-9)
        self.assertAlmostEqual(self.checked.length_m, float(total.axis_m), delta=40.0)
        self.assertFalse(self.checked.mean_exceeded)

    def test_feet_are_split_at_the_ends_of_the_tramo(self) -> None:
        """T21c: el pie de cada banco con rampa lleva vértices nuevos en el inicio y el fin del tramo."""
        feet = [item for item in self.found.polylines if item.kind == "foot"]
        self.assertEqual(len(feet), 5)
        self.assertTrue(all(len(item.vertices) > 2 for item in feet))
        self.assertGreater(len(feet[0].vertices), 720)

    def test_crest_follows_the_oracle_in_the_ramp(self) -> None:
        """RF-018-16: la cresta del banco 0 está a ``W + (z_{k+1} − z(s))/tan α`` del pie: de ``W + h/tan α`` al empezar a ``W`` al acabar."""
        foot = line_of(self.found, "foot", 0)
        crest = line_of(self.found, "crest", 0)
        near = np.array([float(np.hypot(*(foot - point).T).min()) for point in crest])
        full = W + 8.0 / math.tan(math.radians(FACE_DEG))
        self.assertAlmostEqual(float(near.max()), full, delta=0.3)
        self.assertTrue(bool(((near > W - 0.1) & (near < W + 0.5)).any()))
        self.assertTrue(bool(((near > 0.5 * (W + full) - 0.5) & (near < 0.5 * (W + full) + 0.5)).any()))

    def test_deterministic_bit_by_bit(self) -> None:
        again = pit_bench.ascend(spiral_job())
        for first, second in zip(self.found.polylines, again.polylines, strict=True):
            self.assertTrue(np.array_equal(first.vertices, second.vertices))
        self.assertTrue(np.array_equal(self.checked.path.axis, again.ramps[0].path.axis))

    def test_without_ramps_nothing_changes(self) -> None:
        plain = pit_bench.ascend(up.job())
        self.assertEqual(plain.ramps, ())
        self.assertEqual(len(plain.polylines[0].vertices), 720)


class StartTest(unittest.TestCase):
    def test_start_on_bench_two_starts_there(self) -> None:
        """RF-018-15: ``banco 2`` sitúa el inicio sobre la polilínea de ese banco: la rampa sube desde el banco 2."""
        found = pit_bench.ascend(spiral_job(pit_model.RampStart("rampa", bench=2)))
        self.assertEqual(set(np.unique(found.ramps[0].benches)), {2, 3, 4})
        self.assertEqual(float(found.ramps[0].z[0]), 174.0)

    def test_start_on_a_point_of_a_layer(self) -> None:
        north = pd.absolute((pd.CENTER + np.array([0.0, pd.CIRCLE_RADIUS_M]))[None, :])[0]
        found = pit_bench.ascend(spiral_job(pit_model.RampStart("rampa", point=(float(north[0]), float(north[1])), layer="gis_pts", name="p")))
        self.assertAlmostEqual(float(found.ramps[0].path.axis[0, 1]), float(north[1]) + W / 2.0, delta=0.5)

    def test_bench_not_reached_is_rejected(self) -> None:
        with self.assertRaises(messages.DesignError) as caught:
            pit_bench.ascend(spiral_job(pit_model.RampStart("rampa", bench=9)))
        self.assertEqual(caught.exception.code, "des.pit_start_invalid")


class ZigzagTest(unittest.TestCase):
    """CE-018-06 por ``ascend``: 80 m de tramo con g = 10 % en cada banco. Con más de un banco el pie real no es concéntrico (donde subió el tramo su cresta es oblicua y donde acaba hay
    un escalón): el zig-zag vuelve por un lado casi recto, con las aristas casi colineales fusionadas y hasta 5° de oblicuidad (DIFF-018e, opción A)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = zigzag_job()
        cls.found = pit_bench.ascend(cls.job)
        cls.checked = cls.found.ramps[0]

    def test_one_bench_has_a_tramo_of_80_m_at_10_percent(self) -> None:
        found = pit_bench.ascend(zigzag_job(start=pd.flat_terrain(pd.GRID, 166.0)))
        self.assertEqual(found.count, 1)
        checked = found.ramps[0]
        self.assertAlmostEqual(float(checked.path.axis[-1, 2] - checked.path.axis[0, 2]), 8.0, delta=1e-9)
        self.assertAlmostEqual(checked.length_m, 80.0, delta=1e-6)
        self.assertLessEqual(checked.max_gradient_pct, 10.0 + 1e-6)
        foot = line_of(found, "foot", 0)
        self.assertGreater(len(foot), 6)  # el lado del tramo, partido en su inicio, su fin y trozos de ≤ 5 m para que la cresta siga la pared

    def test_five_benches_climb_with_four_returns(self) -> None:
        """RF-018-17, CE-018-06: 5 bancos, 40 m de desnivel, la pendiente de la rampa y la cota de cada banco, la de su ancla."""
        axis = self.checked.path.axis
        self.assertEqual(self.found.count, 5)
        self.assertEqual(set(np.unique(self.checked.benches)), {0, 1, 2, 3, 4})
        self.assertAlmostEqual(float(axis[-1, 2] - axis[0, 2]), 40.0, delta=1e-9)
        self.assertEqual((float(axis[0, 2]), float(axis[-1, 2])), (158.0, 198.0))
        self.assertLessEqual(self.checked.max_gradient_pct, 10.0 + 1e-6)
        flat = np.flatnonzero(np.abs(np.diff(axis[:, 2])) < 1e-12)
        self.assertGreater(len(flat), 4 * 5)  # las cuatro plataformas de retorno, horizontales

    def test_length_is_the_hand_value_less_the_curves(self) -> None:
        """CE-018-06: 5·80 m de tramo + 4 plataformas de 40 m = 560 m de eje; las curvas redondeadas lo acortan (8 esquinas, ≤ 2R − πR/2 cada una)."""
        total = hand.zigzag_totals(5, hand.Fraction(40))
        self.assertAlmostEqual(float(total.ramp_m), 400.0, delta=1e-9)
        self.assertLess(self.checked.length_m, float(total.axis_m))
        self.assertGreater(self.checked.length_m, float(total.axis_m) - 8 * 6.0 - 10.0)

    def test_deterministic_bit_by_bit(self) -> None:
        again = pit_bench.ascend(zigzag_job())
        for first, second in zip(self.found.polylines, again.polylines, strict=True):
            self.assertTrue(np.array_equal(first.vertices, second.vertices))
        self.assertTrue(np.array_equal(self.checked.path.axis, again.ramps[0].path.axis))

    def test_the_prolongations_are_noticed_with_bench_and_place(self) -> None:
        """DIFF-018e (aceptada por Samuel, 23/11/2026): el tramo o la plataforma que pasan del lado casi recto del pie avisan (``des.pit_ramp_prolonged``) con el banco y el lugar."""
        found = [item for item in self.found.notices if item.code == "des.pit_ramp_prolonged"]
        self.assertGreater(len(found), 0)
        for item in found:
            self.assertEqual(set(item.values), {"entity", "bench", "value", "x", "y"})
            self.assertGreater(item.values["value"], 0.0)
            self.assertIn(item.values["bench"], {0, 1, 2, 3, 4})
        self.assertEqual(messages.lookup("des.pit_ramp_prolonged").severity, "warning")

    def test_a_side_that_does_not_fit_is_still_rejected_with_the_bench(self) -> None:
        """RF-018-20: un fondo de 110 m no da el lado de h/g + P = 120 m: se rechaza con el banco y los metros, sin relajar nada."""
        profile = road(min_radius_m=8.0)
        ramp = ramp_def.PitRampDef("rampa", "Rampa 1", "zigzag", "ccw", "banco 0", 10.0, profile.code, 0.0, 12.0, 40.0)
        sources = (pit_model.PitSource("fondo", pd.absolute(pd.rect_ring(110.0, pd.ZIGZAG_WIDTH_M)), pd.FLOOR_Z_M),)
        job = up.job(ramps=(ramp,), road_profiles=(profile,), ramp_starts=(pit_model.RampStart("rampa", bench=0),), sources=sources, params=ARC_PARAMS)
        with self.assertRaises(messages.DesignError) as caught:
            pit_bench.ascend(job)
        self.assertEqual(caught.exception.code, "des.pit_no_ramp_fit")
        self.assertEqual(caught.exception.values["bench"], 0)


def descent_job(kind: str = "spiral", **changes: object) -> object:
    """CE-018-05 y 06 en la corta descendente (DIFF-018f): el límite circular de 170 m de radio (cinco bancos de 8 m con ``BANCO_TENDIDO``, por el máximo de bancos: los cinco tramos no llegan a dar la vuelta, sin cruzar los quiebros que dejaron las rampas anteriores) con la espiral, o el rectángulo de 260 × 160 m con el zig-zag (con la cara a 65°: la pared que baja ``g/tan α`` por metro de rampa no pasa de la oblicuidad de 5° de DIFF-018e; cuatro bancos: con más, el lado casi recto de la cresta, acortado en cada banco y partido por las paredes de las rampas anteriores, deja de dar para el tramo)."""
    benches = 5
    if kind == "spiral":
        profile = road(min_radius_m=7.0)
        ramp = ramp_def.PitRampDef("rampa", "Rampa 1", "spiral", "ccw", "banco 0", 8.0, profile.code, 0.0)
        sources = (down.limite(pd.circle_ring(170.0)),)
    else:
        profile = road(min_radius_m=8.0)
        ramp = ramp_def.PitRampDef("rampa", "Rampa 1", "zigzag", "ccw", "banco 0", 10.0, profile.code, 0.0, 12.0, 40.0)
        sources = (down.limite(pd.rect_ring(260.0, 160.0)),)
        changes.setdefault("profile", down.profile(face_deg=FACE_DEG))
        benches = 4
    return down.job(ramps=(ramp,), road_profiles=(profile,), ramp_starts=(pit_model.RampStart("rampa", bench=0),), sources=sources,
                    params=down.params(arc_tol_m=pd.HYPOTHESES.arc_m, simplify_m=1e-6, max_benches=benches), **changes)


class DescendTest(unittest.TestCase):
    """CE-018-05 por ``descend`` (DIFF-018f): la rampa baja por la cresta de cada banco, de la cota de la cresta a la del pie, 100 m por banco a 8,000 %."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = descent_job()
        cls.found = pit_bench.descend(cls.job)
        cls.checked = cls.found.ramps[0]

    def test_five_benches_and_one_checked_ramp(self) -> None:
        self.assertEqual(self.found.count, 5)
        self.assertEqual(len(self.found.ramps), 1)
        self.assertEqual(self.checked.code, "rampa")
        self.assertTrue(self.found.reliable)

    def test_levels_and_gradient(self) -> None:
        """La rampa baja de la cota de la cresta del banco 0 (100 m) a la del pie del banco 4 (60 m), con la pendiente de la rampa."""
        self.assertEqual(set(np.unique(self.checked.benches)), {0, 1, 2, 3, 4})
        self.assertEqual((float(self.checked.z[0]), float(self.checked.z[-1])), (100.0, 60.0))
        self.assertLessEqual(self.checked.max_gradient_pct, 8.05)
        self.assertFalse(self.checked.mean_exceeded)

    def test_100_m_of_ramp_per_bench(self) -> None:
        total = hand.spiral_totals()
        axis = self.checked.path.axis
        self.assertAlmostEqual(axis[0, 2] - axis[-1, 2], 40.0, delta=1e-9)
        self.assertAlmostEqual(self.checked.length_m, float(total.axis_m), delta=40.0)

    def test_axis_runs_inside_the_crest_and_the_foot_follows_the_oracle(self) -> None:
        """RF-018-16: el eje parte a ``W/2`` de la cresta (hacia dentro) y el pie está a ``W + (z(s) - z_pie)/tan a`` de ella: de ``W + h/tan a`` a ``W``."""
        crest = line_of(self.found, "crest", 0)
        foot = line_of(self.found, "foot", 0)
        start = self.checked.path.axis[0, :2]
        self.assertAlmostEqual(float(np.hypot(*(crest - start).T).min()), W / 2.0, delta=0.1)
        near = np.array([float(np.hypot(*(crest - point).T).min()) for point in foot])
        full = W + 8.0 / math.tan(math.radians(38.0))
        self.assertAlmostEqual(float(near.max()), full, delta=0.3)
        self.assertTrue(bool(((near > W - 0.1) & (near < W + 0.5)).any()))
        self.assertTrue(bool(((near > 0.5 * (W + full) - 0.5) & (near < 0.5 * (W + full) + 0.5)).any()))

    def test_crests_are_split_at_the_ends_of_the_tramo(self) -> None:
        crests = [item for item in self.found.polylines if item.kind == "crest"]
        self.assertEqual(len(crests), 5)
        self.assertTrue(all(len(item.vertices) > 4 for item in crests))

    def test_deterministic_bit_by_bit(self) -> None:
        again = pit_bench.descend(self.job)
        for first, second in zip(self.found.polylines, again.polylines, strict=True):
            self.assertTrue(np.array_equal(first.vertices, second.vertices))
        self.assertTrue(np.array_equal(self.checked.path.axis, again.ramps[0].path.axis))

    def test_without_ramps_nothing_changes(self) -> None:
        plain = pit_bench.descend(down.job())
        self.assertEqual(plain.ramps, ())
        self.assertEqual(plain.count, 5)

    def test_start_on_bench_two_starts_there(self) -> None:
        job = dataclasses.replace(self.job, ramp_starts=(pit_model.RampStart("rampa", bench=2),))
        found = pit_bench.descend(job)
        self.assertEqual(set(np.unique(found.ramps[0].benches)), {2, 3, 4})
        self.assertEqual(float(found.ramps[0].z[0]), 84.0)

    def test_what_is_not_calculated_yet_is_a_clear_error(self) -> None:
        """Los bancos dobles, varios limites y el primer banco de altura variable con rampa no se calculan todavia: ``ValueError`` con el motivo, sin registrar nada."""
        with self.assertRaisesRegex(ValueError, "bancos dobles"):
            pit_bench.descend(dataclasses.replace(self.job, params=down.params(arc_tol_m=pd.HYPOTHESES.arc_m, simplify_m=1e-6, n_berm=2)))
        with self.assertRaisesRegex(ValueError, "varios l"):
            pit_bench.descend(dataclasses.replace(self.job, sources=(down.limite(), down.limite(pd.square_ring(40.0, (100.0, 100.0)), name="otro"))))
        with self.assertRaisesRegex(ValueError, "altura variable"):
            pit_bench.descend(dataclasses.replace(self.job, start=pd.inclined_terrain(pd.GRID)))


class DescendZigzagTest(unittest.TestCase):
    """CE-018-06 por ``descend`` (DIFF-018f): el zig-zag baja por lados casi rectos de la cresta, 80 m por banco a 10,000 % (cuatro bancos, tres retornos)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = descent_job("zigzag")
        cls.found = pit_bench.descend(cls.job)
        cls.checked = cls.found.ramps[0]

    def test_four_benches_descend_with_three_returns(self) -> None:
        axis = self.checked.path.axis
        self.assertEqual(self.found.count, 4)
        self.assertEqual(set(np.unique(self.checked.benches)), {0, 1, 2, 3})
        self.assertAlmostEqual(float(axis[0, 2] - axis[-1, 2]), 32.0, delta=1e-9)
        self.assertEqual((float(axis[0, 2]), float(axis[-1, 2])), (100.0, 68.0))
        self.assertLessEqual(self.checked.max_gradient_pct, 10.0 + 1e-6)
        flat = np.flatnonzero(np.abs(np.diff(axis[:, 2])) < 1e-12)
        self.assertGreater(len(flat), 3 * 3)

    def test_length_is_the_hand_value_less_the_curves(self) -> None:
        """CE-018-06: 4·80 m de tramo + 3 plataformas de 40 m = 440 m de eje; las curvas redondeadas lo acortan (6 esquinas, ≤ 2R − πR/2 cada una)."""
        total = hand.zigzag_totals(4, hand.Fraction(40))
        self.assertAlmostEqual(float(total.ramp_m), 320.0, delta=1e-9)
        self.assertLess(self.checked.length_m, float(total.axis_m))
        self.assertGreater(self.checked.length_m, float(total.axis_m) - 6 * 6.0 - 10.0)

    def test_the_prolongations_are_noticed_with_bench_and_place(self) -> None:
        """DIFF-018e (aceptada): el tramo o la plataforma que pasan del lado casi recto del pie avisan con el banco y el lugar, sin cambiar nada."""
        found = [item for item in self.found.notices if item.code == "des.pit_ramp_prolonged"]
        self.assertGreater(len(found), 0)
        for item in found:
            self.assertEqual(set(item.values), {"entity", "bench", "value", "x", "y"})
            self.assertGreater(item.values["value"], 0.0)

    def test_deterministic_bit_by_bit(self) -> None:
        again = pit_bench.descend(self.job)
        for first, second in zip(self.found.polylines, again.polylines, strict=True):
            self.assertTrue(np.array_equal(first.vertices, second.vertices))
        self.assertTrue(np.array_equal(self.checked.path.axis, again.ramps[0].path.axis))


if __name__ == "__main__":
    unittest.main()
