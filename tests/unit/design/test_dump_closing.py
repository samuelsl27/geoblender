# SPDX-License-Identifier: GPL-3.0-or-later
"""El cierre de un destino del estéril a un volumen (spec 031, T08; HU-031-1; RF-031-05; CE-031-02; plan 031 §5.4 A4, P-6; H-11, H-12, D-8, D-9).

Sin proyecto y con mallas de ≤ 120 × 120 celdas (``tests.support.dump_data``). El oráculo es de **otra manera** que el código: la superficie del banco parcial desplazado ``δ`` hacia
dentro es, celda a celda, la de la escalera por nudos de ``dump_data`` con el pie desplazado (``foot_offset_m = −δ``) y, **en forma cerrada**, el volumen del cuadrado de 200 m es
``V(c_l; L) + V(c_u; L − 2δ) − V(c_l; L − 2δ)`` (la integral exacta de ``dump_data.analytic_volume``: un cuadrado de lado menor para el banco que se desplaza), sin ``bench_fill`` ni envolvente.

Cubre: RF-031-05 (el volumen pedido a ≤ 0,1 %, con el último banco parcial **solo en el interior** y a no menos de la distancia mínima a la cresta; la zona muerta con ``d_min > B``;
un volumen mayor que la capacidad) y CE-031-02.
"""

from __future__ import annotations

import math
import unittest
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design.test_dump_envelope import Scene, digest
from tests.unit.design.test_dump_capacity import E_M, curve_of

surface_mod = import_geoblender("design.dump_surface")
model = import_geoblender("design.dump_model")
messages = import_geoblender("design.messages")

TOLERANCE = 1e-3
"""D-9: el volumen a ≤ 0,1 % de V."""
B_M = dd.PROFILE.berm_m
A_M = dd.PROFILE.run_m


def close_to(scene: Scene, curve: tuple[Any, ...], volume: float, *, d_min: float = B_M, tolerance: float = TOLERANCE, name: str = "Norte") -> Any:
    return surface_mod.compute_closing(scene.envelope, curve, volume, min_thickness_m=E_M, min_crest_distance_m=d_min, tolerance=tolerance, name=name)


def volume_of(scene: Scene, surface: np.ndarray) -> float:
    """El volumen ``Σ (S − z)·A`` de una superficie de la ventana, sumado aparte (sin el código del cierre)."""
    return math.fsum(((surface - scene.envelope.ground)).ravel().tolist()) * scene.envelope.cell_area_m2


def levels_around(curve: tuple[Any, ...], index: int) -> tuple[float | None, float, float, float]:
    """``(c_l, c_u, V_l, V_u)`` del tramo que acaba en el punto ``index`` de la curva (el de debajo del primero, el terreno: sin cota y 0 m³)."""
    upper = curve[index]
    if index == 0:
        return None, upper.level_m, 0.0, upper.volume_m3
    return curve[index - 1].level_m, upper.level_m, curve[index - 1].volume_m3, upper.volume_m3


def oracle_surface(scene: Scene, lower: float | None, upper: float, shift_m: float) -> tuple[np.ndarray, np.ndarray]:
    """La superficie de la rejilla entera del banco parcial ``máx(S_{c_l}, mín(F(E − t·δ), c_u))`` por la escalera de nudos con el pie ``δ`` más adentro, y el terreno."""
    options: dict[str, Any] = dict(cell_m=scene.cell, rows=scene.grid.nrows, cols=scene.grid.ncols, ground_m=scene.ground_m, spill_m=scene.spill_m, zones=scene.zones)
    top, ground = dd.cell_sum_surface(dd.PROFILE, upper, foot_offset_m=-shift_m, **options)
    base = ground if lower is None else dd.cell_sum_surface(dd.PROFILE, lower, **options)[0]
    return np.maximum(base, top), ground


def analytic_partial(lower: float | None, upper: float, shift_m: float) -> float:
    """El volumen exacto (m³) del cuadrado de 200 m con el banco parcial desplazado ``δ``: ``V(c_l; L) + V(c_u; L − 2δ) − V(c_l; L − 2δ)``."""
    low = dd.GROUND_M if lower is None else lower
    inner = dd.PERIMETER_SIDE_M - 2.0 * shift_m
    return dd.analytic_volume(dd.PERIMETER_SIDE_M, dd.PROFILE, low) + dd.analytic_volume(inner, dd.PROFILE, upper) - dd.analytic_volume(inner, dd.PROFILE, low)


class ReachedVolumeTest(unittest.TestCase):
    """RF-031-05 y CE-031-02: el volumen pedido, entre cada dos puntos de la curva, a ≤ 0,1 %; la superficie es la del oráculo celda a celda."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scene = Scene(cell=2.0)
        cls.curve = curve_of(cls.scene)

    def fractions(self) -> list[tuple[int, float, float]]:
        """Tres volúmenes por tramo de la curva; el último tramo (1.045 a 1.054 m: la cima añade 32 m³, el 0,0053 %) cabe en la tolerancia de un ancla y lo prueba ``AnchorAndCapacityTest``."""
        found = []
        for index in range(len(self.curve)):
            _low, _up, v_low, v_up = levels_around(self.curve, index)
            if v_up - v_low <= 4.0 * TOLERANCE * v_up:
                continue
            for fraction in (0.15, 0.5, 0.9):
                found.append((index, fraction, v_low + fraction * (v_up - v_low)))
        return found

    def test_every_requested_volume_is_reached_within_a_tenth_of_a_percent(self) -> None:
        """Quince volúmenes (tres por tramo de la curva, también bajo el primer ancla y hasta la cima): a ≤ 0,1 % de V, con el volumen de su superficie sumado aparte, en no más de 14 evaluaciones."""
        for index, fraction, volume in self.fractions():
            with self.subTest(interval=index, fraction=fraction):
                found = close_to(self.scene, self.curve, volume)
                self.assertLessEqual(abs(found.volume_m3 / volume - 1.0), TOLERANCE)
                self.assertLessEqual(abs(volume_of(self.scene, found.surface) - found.volume_m3), 1e-9 * volume)
                self.assertEqual(found.requested_m3, volume)
                self.assertLessEqual(found.evaluations, 14)
                self.assertTrue(found.partial)

    def test_the_surface_is_the_oracle_cell_by_cell(self) -> None:
        """La superficie del cierre es, celda a celda y a ≤ 1 µm, la de la escalera de nudos con el pie ``δ`` más adentro (otra manera de calcularla: sin envolvente ni ``bench_fill``)."""
        for index, fraction, volume in self.fractions():
            with self.subTest(interval=index, fraction=fraction):
                found = close_to(self.scene, self.curve, volume)
                lower, upper, _vl, _vu = levels_around(self.curve, index)
                wanted, _ground = oracle_surface(self.scene, lower, upper, found.shift_m)
                self.assertLessEqual(float(np.abs(found.compose(self.scene.support) - wanted).max()), 1e-6)

    def test_the_volume_is_the_closed_form_of_the_shifted_bench(self) -> None:
        """El volumen del banco desplazado ``δ`` es el de la forma cerrada ``V(c_l; L) + V(c_u; L − 2δ) − V(c_l; L − 2δ)`` a ≤ 0,1 % (celdas de 2 m: +0,02 %)."""
        for index, fraction, volume in self.fractions():
            with self.subTest(interval=index, fraction=fraction):
                found = close_to(self.scene, self.curve, volume)
                lower, upper, _vl, _vu = levels_around(self.curve, index)
                self.assertLessEqual(abs(found.volume_m3 / analytic_partial(lower, upper, found.shift_m) - 1.0), TOLERANCE)

    def test_the_figures_of_the_closing_are_those_of_its_surface(self) -> None:
        """El ancla (la berma de debajo del banco parcial), el desplazamiento, la coronación, el área, la altura máxima y los bancos: números finitos y los de la superficie."""
        index = 2
        _l, _u, v_low, v_up = levels_around(self.curve, index)
        found = close_to(self.scene, self.curve, 0.5 * (v_low + v_up))
        self.assertEqual((found.anchor_m, found.crown_m), (1018.0, 1027.0))
        self.assertGreater(found.shift_m, 0.0)
        for value in (found.volume_m3, found.area_m2, found.height_max_m, found.shift_m):
            self.assertTrue(math.isfinite(value) and isinstance(value, float))
        self.assertGreater(found.height_max_m, 18.0)
        self.assertLessEqual(found.height_max_m, 27.0 + 1e-9)
        self.assertEqual(found.benches, 3)
        ground = self.scene.envelope.ground
        self.assertEqual(found.area_m2, float(((found.surface - ground) > E_M).sum()) * self.scene.envelope.cell_area_m2)
        self.assertAlmostEqual(found.height_max_m, float((found.surface - ground).max()), places=9)

    def test_below_the_first_anchor_the_partial_bench_rests_on_the_ground(self) -> None:
        """Con un volumen menor que el del primer ancla, el banco parcial es el primero y se apoya en el terreno (ancla de debajo: 1.000 m)."""
        found = close_to(self.scene, self.curve, 0.4 * self.curve[0].volume_m3)
        self.assertEqual((found.anchor_m, found.crown_m, found.benches), (1000.0, 1009.0, 1))
        self.assertTrue(found.partial)


class OnlyInsideTest(unittest.TestCase):
    """RF-031-05: el último banco parcial va **solo en el interior** (hacia dentro de su posición natural), a no menos de la distancia mínima a la cresta del talud exterior."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scene = Scene(cell=2.0)
        cls.curve = curve_of(cls.scene)
        cls.index = 2
        _l, _u, v_low, v_up = levels_around(cls.curve, cls.index)
        cls.found = close_to(cls.scene, cls.curve, 0.5 * (v_low + v_up))

    def test_the_surface_is_between_the_two_full_banks(self) -> None:
        """``S_{c_l} ≤ S ≤ S_{c_u}`` en toda celda: el banco parcial no sale de la posición natural del banco entero (solo en el interior) ni baja del de debajo."""
        env = self.scene.envelope
        lower = surface_mod.surface(env, self.found.anchor_m)
        upper = surface_mod.surface(env, self.found.crown_m)
        self.assertTrue(bool((self.found.surface >= lower).all()))
        self.assertTrue(bool((self.found.surface <= upper).all()))
        raised = self.found.surface > lower + E_M
        self.assertTrue(bool(raised.any()))
        self.assertTrue(bool((upper[raised] > lower[raised] + E_M).all()), "el banco parcial pisa una celda donde el entero no está")
        self.assertTrue(bool((self.found.surface[~env.fill] == env.ground[~env.fill]).all()))

    def test_the_foot_of_the_partial_face_is_the_natural_one_moved_in_by_delta(self) -> None:
        """A lo largo de la fila central, el pie de la cara parcial está a ``k·a + B + δ`` del borde (el natural, ``k·a + B``, más ``δ``) con la precisión de una celda, y su distancia a la cresta de la
        cara de debajo (``k·a``) es ``B + δ``: no menos que la distancia mínima por defecto, la berma ``B``."""
        k = round((self.found.anchor_m - dd.GROUND_M) / dd.PROFILE.h_m)
        row = self.scene.grid.nrows // 2
        depth = (np.arange(self.scene.grid.ncols) + 0.5) * self.scene.cell - dd.PERIMETER.x0
        line = self.found.compose(self.scene.support)[row]
        inside = (depth > 0.0) & (depth < 0.5 * dd.PERIMETER_SIDE_M)
        first = depth[inside & (line > self.found.anchor_m + 1e-6)].min()
        foot = k * A_M + B_M + self.found.shift_m
        self.assertGreater(first, foot - 1e-9)
        self.assertLessEqual(first, foot + self.scene.cell + 1e-9)
        self.assertGreaterEqual(foot - k * A_M, B_M)

    def test_the_default_distance_is_the_berm_and_never_leaves_a_dead_zone(self) -> None:
        """D-8, H-12: con la distancia mínima por defecto (la berma ``B``) ``δ_min = 0`` y todo volumen entre dos puntos de la curva se alcanza."""
        self.assertEqual(self.found.min_shift_m, 0.0)
        self.assertGreaterEqual(self.found.shift_m, 0.0)
        shorter = close_to(self.scene, self.curve, 0.5 * (levels_around(self.curve, self.index)[2] + levels_around(self.curve, self.index)[3]), d_min=0.5 * B_M)
        self.assertEqual(shorter.min_shift_m, 0.0)
        self.assertEqual(shorter.shift_m, self.found.shift_m)


class DeadZoneTest(unittest.TestCase):
    """H-11, S-4: con ``d_min > B`` hay volúmenes que ningún banco parcial interior da: se rechazan con los dos alcanzables más próximos y no se elige ninguno."""

    D_MIN_M = 9.0
    """9 m: una distancia mínima mayor que la berma de 5 m (``δ_min`` = 4 m)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scene = Scene(cell=2.0)
        cls.curve = curve_of(cls.scene)
        cls.index = 2
        cls.lower, cls.upper, cls.v_low, cls.v_up = levels_around(cls.curve, cls.index)
        surface, _ground = oracle_surface(cls.scene, cls.lower, cls.upper, cls.D_MIN_M - B_M)
        cls.reachable = volume_of(cls.scene, surface[cls.scene.envelope.window])

    def test_a_volume_between_the_last_partial_bench_and_the_full_one_is_rejected_with_the_two_nearest(self) -> None:
        wanted = 0.5 * (self.reachable + self.v_up)
        with self.assertRaises(messages.DesignError) as caught:
            close_to(self.scene, self.curve, wanted, d_min=self.D_MIN_M)
        error = caught.exception
        self.assertEqual(error.code, "des.dump_close_dead_zone")
        self.assertAlmostEqual(error.values["lower"] / self.reachable, 1.0, delta=1e-9)
        self.assertAlmostEqual(error.values["upper"] / self.v_up, 1.0, delta=1e-12)
        self.assertEqual((error.values["distance"], error.values["berm"], error.values["value"]), (self.D_MIN_M, B_M, wanted))
        text = error.text
        for needed in ("«Norte»", "9", "5"):
            self.assertIn(needed, text)
        self.assertIn("no elige", text.lower())

    def test_a_volume_below_the_last_partial_bench_is_reached_with_a_shift_of_at_least_the_minimum(self) -> None:
        wanted = 0.5 * (self.reachable + self.v_low)
        found = close_to(self.scene, self.curve, wanted, d_min=self.D_MIN_M)
        self.assertLessEqual(abs(found.volume_m3 / wanted - 1.0), TOLERANCE)
        self.assertGreaterEqual(found.shift_m, self.D_MIN_M - B_M - 1e-9)
        self.assertEqual(found.min_shift_m, self.D_MIN_M - B_M)

    def test_a_volume_at_the_last_partial_bench_is_reached_at_the_minimum_shift(self) -> None:
        found = close_to(self.scene, self.curve, self.reachable * (1.0 + 5e-4), d_min=self.D_MIN_M)
        self.assertLessEqual(abs(found.volume_m3 / (self.reachable * (1.0 + 5e-4)) - 1.0), TOLERANCE)
        self.assertGreaterEqual(found.shift_m, self.D_MIN_M - B_M - 1e-9)

    def test_the_full_bench_itself_stays_reachable_with_any_minimum_distance(self) -> None:
        """El banco entero (``δ = 0``) es una coronación de la curva, no un banco parcial: se alcanza con cualquier distancia mínima."""
        found = close_to(self.scene, self.curve, self.v_up, d_min=self.D_MIN_M)
        self.assertEqual((found.shift_m, found.crown_m, found.partial), (0.0, self.upper, False))


class AnchorAndCapacityTest(unittest.TestCase):
    """Un volumen exactamente en un ancla, la tolerancia en los extremos y un volumen mayor que la capacidad."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scene = Scene(cell=2.0)
        cls.curve = curve_of(cls.scene)

    def test_a_volume_in_an_anchor_gives_the_full_bank_without_a_shift(self) -> None:
        """El volumen de un punto de la curva da su superficie ``S_c`` (bit a bit la de la T06), sin banco parcial y sin evaluar nada."""
        for index, point in enumerate(self.curve):
            if index and point.volume_m3 <= self.curve[index - 1].volume_m3 * (1.0 + 2.0 * TOLERANCE):
                continue  # la cima (1.054 m) no añade ni el 0,1 %: el cierre da el ancla de debajo, que ya cabe en la tolerancia (probado aparte)
            with self.subTest(level=point.level_m):
                found = close_to(self.scene, self.curve, point.volume_m3)
                self.assertEqual((found.shift_m, found.crown_m, found.anchor_m, found.partial, found.evaluations), (0.0, point.level_m, point.level_m, False, 0))
                self.assertEqual(digest(found.surface), digest(surface_mod.surface(self.scene.envelope, point.level_m)))
                self.assertEqual(found.volume_m3, point.volume_m3)
                self.assertEqual((found.area_m2, found.height_max_m, found.benches), (point.area_m2, point.height_max_m, point.benches))

    def test_a_volume_within_the_tolerance_of_an_anchor_gives_that_anchor(self) -> None:
        point = self.curve[2]
        for factor in (1.0 - 9e-4, 1.0 + 9e-4):
            found = close_to(self.scene, self.curve, point.volume_m3 * factor)
            self.assertEqual((found.shift_m, found.crown_m, found.partial), (0.0, point.level_m, False))

    def test_a_volume_greater_than_the_capacity_is_rejected_with_the_capacity(self) -> None:
        capacity = model.capacity_of(self.curve)
        with self.assertRaises(messages.DesignError) as caught:
            close_to(self.scene, self.curve, capacity * 1.01)
        error = caught.exception
        self.assertEqual(error.code, "des.dump_close_over_capacity")
        self.assertEqual(error.values["capacity"], capacity)
        self.assertEqual(error.values["value"], capacity * 1.01)
        self.assertIn("«Norte»", error.text)

    def test_a_volume_a_hair_over_the_capacity_gives_the_lowest_anchor_within_the_tolerance(self) -> None:
        """Hasta un 0,1 % sobre la capacidad no se rechaza: da la **coronación más baja** de la curva que lo contiene a ≤ 0,1 % (aquí 1.045 m: la cima, 1.054 m, añade 32 m³, el 0,0053 %)."""
        volume = model.capacity_of(self.curve) * (1.0 + 5e-4)
        found = close_to(self.scene, self.curve, volume)
        lowest = next(point for point in self.curve if point.volume_m3 >= volume * (1.0 - TOLERANCE))
        self.assertEqual((found.shift_m, found.crown_m, found.partial), (0.0, lowest.level_m, False))
        self.assertEqual(lowest.level_m, 1045.0)
        self.assertLessEqual(abs(found.volume_m3 / volume - 1.0), TOLERANCE)

    def test_the_summit_volume_is_within_the_tolerance_of_the_anchor_below(self) -> None:
        """El volumen de la cima (1.054 m) se da con la coronación de 1.045 m, sin desplazar: la diferencia es el 0,0053 %."""
        found = close_to(self.scene, self.curve, self.curve[-1].volume_m3)
        self.assertEqual((found.crown_m, found.partial, found.shift_m), (1045.0, False, 0.0))
        self.assertLessEqual(abs(found.volume_m3 / self.curve[-1].volume_m3 - 1.0), TOLERANCE)

    def test_an_empty_curve_has_no_capacity_and_rejects_every_volume(self) -> None:
        with self.assertRaises(messages.DesignError) as caught:
            close_to(self.scene, (), 1000.0)
        self.assertEqual(caught.exception.code, "des.dump_close_over_capacity")
        self.assertEqual(caught.exception.values["capacity"], 0.0)


class MaximumCrownTest(unittest.TestCase):
    """H-10: con una cota máxima que no es un ancla, el último punto es el tope del banco parcial (nunca pasa de esa cota) y la capacidad es su volumen."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scene = Scene(cell=2.0)
        cls.curve = curve_of(cls.scene, max_crown_m=1032.0)

    def test_a_volume_above_the_last_anchor_closes_under_the_maximum_crown(self) -> None:
        self.assertEqual([round(p.level_m, 9) for p in self.curve], [1009.0, 1018.0, 1027.0, 1032.0])
        volume = 0.5 * (self.curve[2].volume_m3 + self.curve[3].volume_m3)
        found = close_to(self.scene, self.curve, volume)
        self.assertLessEqual(abs(found.volume_m3 / volume - 1.0), TOLERANCE)
        self.assertEqual((found.anchor_m, found.crown_m), (1027.0, 1032.0))
        self.assertLessEqual(float(found.surface.max()), 1032.0 + 1e-9)
        wanted, _ground = oracle_surface(self.scene, 1027.0, 1032.0, found.shift_m)
        self.assertLessEqual(float(np.abs(found.compose(self.scene.support) - wanted).max()), 1e-6)

    def test_the_capacity_is_the_volume_at_the_maximum_crown(self) -> None:
        with self.assertRaises(messages.DesignError):
            close_to(self.scene, self.curve, self.curve[-1].volume_m3 * 1.01)
        self.assertEqual(close_to(self.scene, self.curve, self.curve[-1].volume_m3).crown_m, 1032.0)


class RestrictedAndSlopingTest(unittest.TestCase):
    """Con zonas dentro del perímetro y con un apoyo en pendiente: el volumen a ≤ 0,1 %, nada fuera de ``M`` ni en las zonas, corte 0."""

    def test_the_zones_and_the_outside_keep_the_ground(self) -> None:
        scene = Scene(zones=dd.ZONES)
        curve = curve_of(scene)
        volume = 0.5 * (curve[0].volume_m3 + curve[1].volume_m3)
        found = close_to(scene, curve, volume)
        self.assertLessEqual(abs(found.volume_m3 / volume - 1.0), TOLERANCE)
        env = scene.envelope
        self.assertTrue(bool((found.surface[~env.fill] == env.ground[~env.fill]).all()))
        self.assertTrue(bool((found.surface >= env.ground).all()))
        self.assertEqual(surface_mod.fill_cut_m3(env, found.crown_m)[1], 0.0)

    def test_a_sloping_support_reaches_the_volume_and_never_cuts(self) -> None:
        grid = Scene(cell=2.0).grid
        x = (np.arange(grid.ncols) + 0.5) * grid.dx
        support = np.broadcast_to(1000.0 + 0.05 * x[None, :], grid.shape).copy()
        scene = Scene(support=support, ground_m=1000.0)
        curve = curve_of(scene)
        for index in range(len(curve)):
            _l, _u, v_low, v_up = levels_around(curve, index)
            volume = v_low + 0.4 * (v_up - v_low)
            with self.subTest(interval=index):
                found = close_to(scene, curve, volume)
                self.assertLessEqual(abs(found.volume_m3 / volume - 1.0), TOLERANCE)
                self.assertTrue(bool((found.surface >= scene.envelope.ground).all()))
                self.assertEqual(surface_mod.fill_cut_m3(scene.envelope, found.crown_m)[1], 0.0)


class StepsAndInputsTest(unittest.TestCase):
    """Por pasos, sin tocar las entradas y determinista (principios 7 y 9; ADR-0005); los errores del programa."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scene = Scene(cell=2.0)
        cls.curve = curve_of(cls.scene)
        cls.volume = 0.5 * (cls.curve[1].volume_m3 + cls.curve[2].volume_m3)

    def steps(self, **options: Any) -> Any:
        return surface_mod.close_to_volume_steps(self.scene.envelope, self.curve, self.volume, min_thickness_m=E_M, min_crest_distance_m=B_M, name="Norte", **options)

    def test_the_steps_report_each_evaluation_and_end_with_the_closing(self) -> None:
        steps = list(self.steps(budget_s=0.0))
        found = close_to(self.scene, self.curve, self.volume)
        self.assertEqual({step.phase for step in steps}, {"closing"})
        self.assertTrue(all(step.result is None for step in steps[:-1]))
        self.assertGreaterEqual(len(steps), found.evaluations + 1)
        self.assertEqual(steps[-1].result.shift_m, found.shift_m)
        self.assertEqual(digest(steps[-1].result.surface), digest(found.surface))
        generator = self.steps(budget_s=0.0)
        next(generator)
        generator.close()  # cerrar a mitad no deja nada ni lanza

    def test_the_inputs_are_not_modified_and_the_result_is_deterministic(self) -> None:
        env = self.scene.envelope
        before = (digest(env.ground), digest(env.stairs), digest(env.envelope), digest(env.fill), self.curve)
        first, second = close_to(self.scene, self.curve, self.volume), close_to(self.scene, self.curve, self.volume)
        self.assertEqual((first.shift_m, first.volume_m3, first.evaluations), (second.shift_m, second.volume_m3, second.evaluations))
        self.assertEqual(digest(first.surface), digest(second.surface))
        self.assertEqual(before, (digest(env.ground), digest(env.stairs), digest(env.envelope), digest(env.fill), self.curve))
        self.assertFalse(first.surface.flags.writeable)

    def test_the_whole_grid_composition_keeps_the_support_outside_the_window(self) -> None:
        found = close_to(self.scene, self.curve, self.volume)
        whole = found.compose(self.scene.support)
        self.assertEqual(whole.shape, self.scene.grid.shape)
        mask = np.ones(whole.shape, dtype=bool)
        mask[self.scene.envelope.window] = False
        self.assertTrue(bool((whole[mask] == self.scene.support[mask]).all()))
        with self.assertRaises(ValueError):
            found.compose(np.zeros((3, 3)))

    def test_wrong_inputs_are_programming_errors(self) -> None:
        for bad in (0.0, -1.0, math.nan, math.inf, True, "100"):
            with self.subTest(volume=bad), self.assertRaises((ValueError, TypeError)):
                close_to(self.scene, self.curve, bad)  # type: ignore[arg-type]
        for bad in (0.0, -1e-3, 1.0, 2.0, math.nan, True):
            with self.subTest(tolerance=bad), self.assertRaises((ValueError, TypeError)):
                close_to(self.scene, self.curve, self.volume, tolerance=bad)  # type: ignore[arg-type]
        for bad in (0.0, -6.0, math.nan, math.inf, True):
            with self.subTest(distance=bad), self.assertRaises((ValueError, TypeError)):
                close_to(self.scene, self.curve, self.volume, d_min=bad)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            surface_mod.compute_closing(object(), self.curve, self.volume, min_thickness_m=E_M, min_crest_distance_m=B_M)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            surface_mod.compute_closing(self.scene.envelope, (object(),), self.volume, min_thickness_m=E_M, min_crest_distance_m=B_M)  # type: ignore[arg-type]
        with self.assertRaises((ValueError, TypeError)):
            surface_mod.compute_closing(self.scene.envelope, self.curve, self.volume, min_thickness_m=-1.0, min_crest_distance_m=B_M)

    def test_a_curve_of_several_periods_is_not_a_dump_curve(self) -> None:
        """La curva de un relleno de hueco lleva periodos: el cierre es de una escombrera exterior (una curva de un solo periodo)."""
        mixed = (model.CapacityPoint(1009.0, 1.0, 1.0, 1.0, 1, "p1"), model.CapacityPoint(1018.0, 2.0, 1.0, 1.0, 1, "p2"))
        with self.assertRaises(ValueError):
            close_to(self.scene, mixed, 1.5)


if __name__ == "__main__":
    unittest.main()
