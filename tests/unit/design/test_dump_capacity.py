# SPDX-License-Identifier: GPL-3.0-or-later
"""La curva de capacidad de un destino del estéril (spec 031, T07; HU-031-1; RF-031-04; plan 031 §5.4 A3 y H-10).

Sin proyecto y con mallas de ≤ 120 × 120 celdas (``tests.support.dump_data``). Los oráculos son de **otra manera** que el código: la curva por forma cerrada e integral exacta de
``dump_data.capacity_curve`` (un punto por ancla ``z₀ + k·h``, hasta la cima o la cota máxima, con un último punto en la cota máxima si no es un ancla) y la suma celda a celda por nudos
(``cell_sum_surface``), de la que salen el volumen y el área con el espesor mínimo. La curva sale de **la misma envolvente** de la T06 (``DumpEnvelope``), sin recalcularla.

Cubre: RF-031-04 (el volumen, el área, la altura máxima y los bancos con la coronación en cada ancla, hasta la cota máxima o hasta que no cabe otro banco, con la capacidad máxima)
y H-10 (un último punto a la cota máxima si no es un ancla).
"""

from __future__ import annotations

import math
import unittest
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design.test_dump_envelope import ABS, Scene, cells_of, digest, make_grid, make_profile

surface_mod = import_geoblender("design.dump_surface")
model = import_geoblender("design.dump_model")
domain = import_geoblender("design.dump_domain")

E_M = 0.02
"""El espesor mínimo de la 012 (``res.verify.min_thickness_m``, 0,02 m, ADOPTADO)."""
TOLERANCE_CE = 1e-3


def curve_of(scene: Scene, *, max_crown_m: float | None = None, e_m: float = E_M, period: str = "") -> tuple[Any, ...]:
    return surface_mod.compute_capacity_curve(scene.envelope, max_crown_m=max_crown_m, min_thickness_m=e_m, period=period)


def cell_area(scene: Scene, crown_m: float | None) -> float:
    """El área (m²) de las celdas con más de ``E_M`` de relleno, por la suma celda a celda de ``dump_data`` (sin la envolvente)."""
    surface, ground = dd.cell_sum_surface(dd.PROFILE, crown_m, cell_m=scene.cell, ground_m=scene.ground_m, spill_m=scene.spill_m, zones=scene.zones)
    return float(((surface - ground) > E_M).sum()) * scene.cell * scene.cell


class AnalyticCurveTest(unittest.TestCase):
    """RF-031-04: cada punto de la curva del cuadrado de 200 m es el del oráculo (a ≤ 0,1 %); la capacidad máxima es el último volumen."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scene = Scene(cell=2.0)
        cls.curve = curve_of(cls.scene)
        cls.wanted = dd.capacity_curve(200.0, dd.PROFILE)

    def test_one_point_per_anchor_up_to_the_summit(self) -> None:
        """Un punto por ancla (1.009 a 1.054 m); el siguiente (1.063 m) no añade volumen: «no cabe otro banco» y no está en la curva."""
        self.assertEqual([round(p.level_m, 9) for p in self.curve], [round(r.crown_m, 9) for r in self.wanted])
        self.assertEqual([round(p.level_m, 9) for p in self.curve], [1009.0, 1018.0, 1027.0, 1036.0, 1045.0, 1054.0])
        self.assertTrue(all(isinstance(p, model.CapacityPoint) for p in self.curve))

    def test_each_volume_matches_the_oracle_and_the_surface_of_its_crown(self) -> None:
        """Cada volumen: el de la forma cerrada y la integral exacta a ≤ 0,1 % (CE-031-01), y el de la superficie ``S_c`` de la T06 con la misma coronación (la misma ``F``: sin recalcular)."""
        for point, row in zip(self.curve, self.wanted):
            with self.subTest(level=point.level_m):
                self.assertLessEqual(abs(point.volume_m3 / row.volume_m3 - 1.0), TOLERANCE_CE)
                fill, cut = surface_mod.fill_cut_m3(self.scene.envelope, point.level_m)
                self.assertEqual(cut, 0.0)
                self.assertLessEqual(abs(point.volume_m3 - fill), 1e-9 * fill)

    def test_the_curve_never_decreases_and_the_capacity_is_the_last_volume(self) -> None:
        volumes = [p.volume_m3 for p in self.curve]
        self.assertEqual(volumes, sorted(volumes))
        self.assertTrue(all(b > a * (1.0 + 1e-9) for a, b in zip(volumes, volumes[1:])))
        self.assertEqual(model.capacity_of(self.curve), volumes[-1])
        self.assertAlmostEqual(volumes[-1], dd.frusta_volume(200.0, dd.PROFILE, None), delta=TOLERANCE_CE * volumes[-1])

    def test_each_area_is_the_cell_count_with_more_than_the_minimum_thickness(self) -> None:
        """El área (m²) es la de las celdas con ``S − z > e`` (la berma del pie, a nivel del apoyo, no cuenta), igual a la de la suma celda a celda por nudos."""
        for point in self.curve:
            with self.subTest(level=point.level_m):
                self.assertEqual(point.area_m2, cell_area(self.scene, point.level_m))
        self.assertGreater(self.curve[0].area_m2, 0.0)
        self.assertLess(self.curve[0].area_m2, dd.PERIMETER_SIDE_M**2)
        self.assertEqual([p.area_m2 for p in self.curve], sorted(p.area_m2 for p in self.curve))

    def test_the_minimum_thickness_decides_the_area_and_not_the_volume(self) -> None:
        """Con un espesor mínimo mayor (2 m) el área baja y el volumen no cambia: ``e`` es del área (plan A3)."""
        strict = curve_of(self.scene, e_m=2.0)
        for loose, tight in zip(self.curve, strict):
            self.assertEqual(loose.volume_m3, tight.volume_m3)
            self.assertLess(tight.area_m2, loose.area_m2)

    def test_the_maximum_height_is_the_crown_over_the_ground_and_the_summit_at_the_end(self) -> None:
        """Con la coronación en un ancla, la altura máxima es la de la coronación sobre el terreno (9, 18… m); la última, con la cima (1.047,2 m), la de la pirámide."""
        for point, row in zip(self.curve[:-1], self.wanted[:-1]):
            self.assertAlmostEqual(point.height_max_m, point.level_m - dd.GROUND_M, places=9)
            self.assertAlmostEqual(point.height_max_m, row.height_max_m, places=9)
        last = self.curve[-1]
        self.assertLess(last.height_max_m, 54.0)
        self.assertAlmostEqual(last.height_max_m, self.wanted[-1].height_max_m, delta=1.0)

    def test_the_number_of_benches_is_one_per_anchor_reached(self) -> None:
        """Los bancos: 1 con la coronación en 1.009 m, 2 en 1.018… y 6 en la cima (el sexto, que la corona)."""
        self.assertEqual([p.benches for p in self.curve], [1, 2, 3, 4, 5, 6])

    def test_the_figures_are_plain_numbers_of_the_calculated_kind(self) -> None:
        for point in self.curve:
            self.assertEqual(point.period, "")
            for value in (point.level_m, point.volume_m3, point.area_m2, point.height_max_m):
                self.assertTrue(math.isfinite(value) and isinstance(value, float))
            self.assertIsInstance(point.benches, int)


class MaximumCrownTest(unittest.TestCase):
    """H-10: hasta la cota máxima; si no es un ancla, un último punto a esa cota; si lo es, sin duplicarla."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scene = Scene(cell=2.0)

    def test_a_maximum_that_is_an_anchor_ends_the_curve_there(self) -> None:
        curve = curve_of(self.scene, max_crown_m=1027.0)
        self.assertEqual([round(p.level_m, 9) for p in curve], [1009.0, 1018.0, 1027.0])
        self.assertLessEqual(abs(curve[-1].volume_m3 / dd.frusta_volume(200.0, dd.PROFILE, 1027.0) - 1.0), TOLERANCE_CE)
        self.assertEqual(model.capacity_of(curve), curve[-1].volume_m3)

    def test_a_maximum_that_is_not_an_anchor_adds_a_last_point_at_that_level(self) -> None:
        """1.032 m: la coronación plana a media altura del cuarto banco; cuatro bancos, 32 m de altura, volumen a ≤ 0,1 %; el oráculo da la misma curva."""
        curve = curve_of(self.scene, max_crown_m=1032.0)
        wanted = dd.capacity_curve(200.0, dd.PROFILE, max_crown_m=1032.0)
        self.assertEqual([round(p.level_m, 9) for p in curve], [1009.0, 1018.0, 1027.0, 1032.0])
        self.assertEqual([round(p.level_m, 9) for p in curve], [round(r.crown_m, 9) for r in wanted])
        last = curve[-1]
        self.assertLessEqual(abs(last.volume_m3 / dd.analytic_volume(200.0, dd.PROFILE, 1032.0) - 1.0), TOLERANCE_CE)
        self.assertAlmostEqual(last.height_max_m, 32.0, places=9)
        self.assertEqual(last.benches, 4)
        self.assertGreater(last.volume_m3, curve[-2].volume_m3)
        self.assertEqual(model.capacity_of(curve), last.volume_m3)

    def test_a_maximum_below_the_first_anchor_gives_one_point_at_that_level(self) -> None:
        curve = curve_of(self.scene, max_crown_m=1004.0)
        self.assertEqual([p.level_m for p in curve], [1004.0])
        self.assertAlmostEqual(curve[0].height_max_m, 4.0, places=9)
        self.assertEqual(curve[0].benches, 1)
        self.assertLessEqual(abs(curve[0].volume_m3 / dd.analytic_volume(200.0, dd.PROFILE, 1004.0) - 1.0), TOLERANCE_CE)

    def test_a_maximum_not_above_the_ground_gives_an_empty_curve_and_zero_capacity(self) -> None:
        for crown in (1000.0, 990.0):
            curve = curve_of(self.scene, max_crown_m=crown)
            self.assertEqual(curve, ())
            self.assertEqual(model.capacity_of(curve), 0.0)

    def test_a_maximum_above_the_summit_does_not_add_a_point(self) -> None:
        """Con la cota máxima sobre la cima (1.200 m) la curva es la de la cima: otro banco no añade volumen y la cota máxima no repite el volumen."""
        self.assertEqual(curve_of(self.scene, max_crown_m=1200.0), curve_of(self.scene))

    def test_a_maximum_that_is_not_a_number_is_a_programming_error(self) -> None:
        for bad in (math.nan, math.inf, True, "1030"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                curve_of(self.scene, max_crown_m=bad)  # type: ignore[arg-type]


class NoRoomForAnotherBenchTest(unittest.TestCase):
    """«No cabe otro banco»: un perímetro pequeño acaba en su cima; con derrame, la curva sigue la integral exacta."""

    def make(self, side: float, spill_m: float = 0.0, ground_m: float = dd.GROUND_M) -> tuple[Any, Any]:
        grid = make_grid()
        support = np.full(grid.shape, ground_m)
        rect = dd.Rect(120.0 - side / 2.0, 120.0 - side / 2.0, 120.0 + side / 2.0, 120.0 + side / 2.0)
        cells = domain.dump_cells(((rect.ring() + ABS,),), grid, spill_m=spill_m, fill_allowed=np.ones(grid.shape, dtype=bool), data=np.isfinite(support))
        return surface_mod.compute_envelope(cells, support, make_profile(), "exact"), rect

    def test_a_small_square_stops_at_its_summit(self) -> None:
        """60 m: el tercer banco no cabe (su pie a 41,7 m > 30 m); dos bancos y la cima en el segundo; el oráculo da los mismos puntos a ≤ 0,1 %."""
        envelope, _ = self.make(60.0)
        curve = surface_mod.compute_capacity_curve(envelope, max_crown_m=None, min_thickness_m=E_M)
        wanted = dd.capacity_curve(60.0, dd.PROFILE)
        self.assertEqual([round(p.level_m, 9) for p in curve], [round(r.crown_m, 9) for r in wanted])
        self.assertEqual(len(curve), 2)
        for point, row in zip(curve, wanted):
            self.assertLessEqual(abs(point.volume_m3 / row.volume_m3 - 1.0), 5e-3)
        self.assertEqual(curve[-1].benches, 2)

    def test_the_spill_gives_the_exact_integral_curve(self) -> None:
        envelope, _ = self.make(120.0, spill_m=6.0)
        curve = surface_mod.compute_capacity_curve(envelope, max_crown_m=None, min_thickness_m=E_M)
        wanted = dd.capacity_curve(120.0, dd.PROFILE, spill_m=6.0)
        self.assertEqual([round(p.level_m, 9) for p in curve], [round(r.crown_m, 9) for r in wanted])
        for point, row in zip(curve, wanted):
            self.assertLessEqual(abs(point.volume_m3 / row.volume_m3 - 1.0), 2e-3, point.level_m)


class SupportsTest(unittest.TestCase):
    """Un apoyo que no está en el ancla, con restricciones o con pendiente: la curva sale de la misma envolvente."""

    def test_a_ground_off_the_anchor_starts_at_the_first_anchor_above_it(self) -> None:
        """Terreno a 1.002,2 m: el primer ancla con volumen es 1.009 m (el piso anclado de 1.000 m queda bajo el terreno y no cuenta), como el oráculo."""
        scene = Scene(ground_m=1002.2)
        curve = curve_of(scene)
        wanted = dd.capacity_curve(200.0, dd.PROFILE, ground_m=1002.2)
        self.assertEqual([round(p.level_m, 9) for p in curve], [round(r.crown_m, 9) for r in wanted])
        self.assertEqual(round(curve[0].level_m, 9), 1009.0)
        for point, row in zip(curve, wanted):
            self.assertLessEqual(abs(point.volume_m3 / row.volume_m3 - 1.0), TOLERANCE_CE, point.level_m)
        self.assertAlmostEqual(curve[0].height_max_m, 6.8, places=9)
        self.assertEqual(curve[0].benches, 1)
        self.assertEqual([p.benches for p in curve], list(range(1, len(curve) + 1)))

    def test_the_pond_and_the_untouchable_take_capacity_away_on_every_level(self) -> None:
        """Las zonas (balsa e intocables dentro del perímetro) quitan capacidad en cada punto: la curva con ellas es la de la suma celda a celda con ellas (≤ 0,5 %) y menor que la libre."""
        free, restricted = Scene(), Scene(zones=dd.ZONES)
        curve_free, curve = curve_of(free), curve_of(restricted)
        # las zonas son semillas del pie: la cima baja y la curva acaba antes (1.027 m: otro banco no añade volumen), con los mismos niveles
        self.assertEqual([p.level_m for p in curve], [p.level_m for p in curve_free][: len(curve)])
        self.assertEqual([round(p.level_m, 9) for p in curve], [1009.0, 1018.0, 1027.0])
        self.assertLess(len(curve), len(curve_free))
        for point, loose in zip(curve, curve_free):
            with self.subTest(level=point.level_m):
                wanted = dd.cell_sum_volume(dd.PROFILE, point.level_m, zones=dd.ZONES)
                self.assertLessEqual(abs(point.volume_m3 / wanted - 1.0), 5e-3)
                self.assertLess(point.volume_m3, loose.volume_m3)
                self.assertLess(point.area_m2, loose.area_m2)

    def test_a_sloping_support_starts_at_the_first_anchor_with_volume_and_matches_the_surface(self) -> None:
        """Un apoyo con pendiente: el primer punto es el primer ancla con volumen (el de abajo, 0 m³), y el volumen de cada nivel es el de la superficie ``S_c`` de la T06."""
        grid = make_grid()
        x = (np.arange(grid.ncols) + 0.5) * grid.dx
        support = np.broadcast_to(1000.0 + 0.05 * x[None, :], grid.shape).copy()
        scene = Scene(support=support, ground_m=1000.0)
        curve = curve_of(scene)
        self.assertGreater(len(curve), 2)
        first = curve[0].level_m
        self.assertGreater(curve[0].volume_m3, 0.0)
        self.assertEqual(surface_mod.fill_cut_m3(scene.envelope, first - 9.0)[0], 0.0, "el ancla de debajo del primer punto no da volumen")
        for point in curve:
            fill, cut = surface_mod.fill_cut_m3(scene.envelope, point.level_m)
            self.assertEqual(cut, 0.0)
            self.assertLessEqual(abs(point.volume_m3 - fill), 1e-9 * fill)
        volumes = [p.volume_m3 for p in curve]
        self.assertEqual(volumes, sorted(volumes))


class StepsAndInputsTest(unittest.TestCase):
    """Por pasos, sin tocar las entradas y determinista (principios 7 y 9; ADR-0005)."""

    def setUp(self) -> None:
        self.scene = Scene(cell=2.0)

    def test_the_steps_end_with_the_curve_and_can_be_closed_midway(self) -> None:
        steps = list(surface_mod.capacity_curve_steps(self.scene.envelope, max_crown_m=None, min_thickness_m=E_M, budget_s=0.0))
        self.assertGreater(len(steps), 5)
        self.assertEqual({step.phase for step in steps}, {"capacity"})
        self.assertTrue(all(step.result is None for step in steps[:-1]))
        self.assertEqual(steps[-1].result, curve_of(self.scene))
        generator = surface_mod.capacity_curve_steps(self.scene.envelope, max_crown_m=None, min_thickness_m=E_M, budget_s=0.0)
        next(generator)
        generator.close()  # cerrar a mitad no deja nada ni lanza

    def test_the_inputs_are_not_modified_and_the_result_is_deterministic(self) -> None:
        env = self.scene.envelope
        before = (digest(env.ground), digest(env.stairs), digest(env.envelope), digest(env.fill))
        first, second = curve_of(self.scene), curve_of(self.scene)
        self.assertEqual(first, second)
        self.assertEqual(before, (digest(env.ground), digest(env.stairs), digest(env.envelope), digest(env.fill)))
        self.assertIsInstance(first, tuple)

    def test_the_period_labels_every_point_of_a_hole_curve(self) -> None:
        """En un relleno de hueco cada punto lleva su periodo (T11); en una escombrera exterior, vacío."""
        curve = curve_of(self.scene, max_crown_m=1018.0, period="p2")
        self.assertEqual({p.period for p in curve}, {"p2"})
        self.assertEqual(model.capacity_of(curve, "p2"), curve[-1].volume_m3)

    def test_wrong_inputs_are_programming_errors(self) -> None:
        for bad in (-0.1, math.nan, math.inf, True, "0.02"):
            with self.subTest(thickness=bad), self.assertRaises((ValueError, TypeError)):
                curve_of(self.scene, e_m=bad)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            surface_mod.compute_capacity_curve(object(), max_crown_m=None, min_thickness_m=E_M)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
