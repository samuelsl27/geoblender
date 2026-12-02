# SPDX-License-Identifier: GPL-3.0-or-later
"""La capacidad de un relleno de hueco por periodo (spec 031, T11; HU-031-3; RF-031-18; plan 031 §5.4 A7, H-7 y H-19).

Sin proyecto y con la rejilla de 60 × 60 celdas de 2 m de ``tests.support.dump_data.hole`` (80 × 80 m que se excavan en tres periodos: la mitad oeste hasta 20 m en el primero y la este 5, 12 y 20 m;
coronación máxima 997 m; espesor mínimo 0,1 m). Los oráculos son de **otra manera** que el código: la envolvente euclídea por fuerza bruta de la 013 (``design_oracles.brute_force_euclidean``), la
escalera en racionales (``design_oracles.hand_stairs``) y la suma celda a celda, con las celdas cuya excavación sigue como semillas a la cota de su apoyo (A7). El pie se mide, como el código (T06,
hallazgo 1 de la T01), desde el borde de la celda de semilla: a la envolvente de la fuerza bruta se le resta media celda de talud general.

**Qué se exige de la curva entre periodos (hallazgo 2 de la T01).** «Capacidad no decreciente» **no vale en general**: con las celdas cuya excavación sigue como semillas a la cota de su apoyo, un hueco
cuya mitad pendiente se hace más honda **baja** la capacidad de ese periodo (la envolvente de lo más hondo deja menos relleno pegado). Lo que se exige: **capacidad 0 antes de excavar**, la de cada periodo
contra el cálculo a mano, **el prisma entero al acabar** y que dentro de **un** periodo la curva no decrece.

Cubre: RF-031-18 (la capacidad al final de cada periodo con el apoyo de ese periodo, ningún relleno donde la excavación sigue, la coronación máxima obligatoria, antes de excavar 0).
"""

from __future__ import annotations

import hashlib
import math
import unittest
from typing import Any

import numpy as np

from tests.support import design_oracles as oracles
from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design.test_dump_domain import ABS, make_profile, make_spec

grid_mod = import_geoblender("gis.grid")
model = import_geoblender("design.dump_model")
hole_mod = import_geoblender("design.dump_hole")
surface_mod = import_geoblender("design.dump_surface")

ROWS = COLS = dd.HOLE_ROWS
CELL = dd.CELL_M
E_M = dd.HOLE_MIN_THICKNESS_M
CROWN_M = dd.HOLE_CROWN_M
REL = 1e-9


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


def make_grid() -> Any:
    return grid_mod.Grid(ABS[0], ABS[1] + ROWS * CELL, CELL, CELL, COLS, ROWS)


PERIMETERS = ((dd.HOLE_RECT.ring() + ABS,),)


def job_of(supports: tuple[np.ndarray, ...] | None = None, codes: tuple[str, ...] | None = None, *, crown_m: float | None = CROWN_M, e_m: float = E_M,
           untouchable: np.ndarray | None = None, **changes: Any) -> Any:
    """Un relleno de hueco con los apoyos de ``dd.hole()`` (o los dados), sus periodos P1, P2…, la coronación máxima y el espesor mínimo."""
    case = dd.hole()
    found = case.supports if supports is None else supports
    names = codes if codes is not None else tuple(f"P{index + 1}" for index in range(len(found)))
    spec = make_spec(kind="hole", name="Relleno del hueco", max_crown_m=crown_m, **changes)
    shape = (ROWS, COLS)
    return model.DumpJob(spec=spec, grid=make_grid(), support=dd.flat_terrain(ROWS, COLS), profile=make_profile(), perimeters=PERIMETERS, fill_allowed=np.ones(shape, dtype=bool),
                         untouchable=np.zeros(shape, dtype=bool) if untouchable is None else untouchable,
                         hole_supports=tuple(model.PeriodSurface(code, surface, f"Periodo {code}") for code, surface in zip(names, found, strict=True)), min_thickness_m=e_m)


def oracle(support: np.ndarray, final: np.ndarray, *, crown_m: float = CROWN_M, e_m: float = E_M) -> tuple[float, np.ndarray, np.ndarray]:
    """El relleno de ``support`` a mano: ``(volumen, superficie, celdas restringidas)``. Las celdas del hueco cuya excavación sigue (``z − z_final > e``) y todo lo de fuera del perímetro son semillas a
    la cota del apoyo; la envolvente, la euclídea por fuerza bruta menos la media celda del pie; la escalera, ``hand_stairs`` en relleno; ``S = máx(z, mín(F, c))`` en las celdas libres."""
    case = dd.hole()
    inside = dd.rect_mask(dd.HOLE_RECT, ROWS, COLS, CELL)
    restricted = inside & ((support - final) > e_m)
    free = inside & ~restricted
    surface = support.copy()
    if free.any():
        profile = dd.PROFILE
        envelope = oracles.brute_force_euclidean(np.where(free, np.nan, support), profile.general_tan, CELL) - 0.5 * profile.general_tan * CELL
        stairs = oracles.hand_stairs(envelope[free], profile.h_m, profile.tan_face, profile.berm_m, profile.anchor_m, fill=True)
        surface[free] = np.maximum(support[free], np.minimum(stairs, crown_m))
    assert case.hole == dd.HOLE_RECT
    return math.fsum((surface - support).ravel().tolist()) * CELL * CELL, surface, restricted


class HandCalculationTest(unittest.TestCase):
    """RF-031-18: la capacidad de cada periodo, con el apoyo de ese periodo, es la del cálculo a mano; antes de excavar, 0; al acabar, el prisma entero."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.hole()
        cls.before = dd.flat_terrain(ROWS, COLS)
        cls.job = job_of((cls.before, *cls.case.supports), ("P0", "P1", "P2", "P3"))
        cls.found = hole_mod.compute_hole(cls.job)
        cls.final = cls.case.supports[-1]

    def period(self, code: str) -> Any:
        return next(item for item in self.found.periods if item.period == code)

    def test_one_entry_per_period_in_the_order_of_the_supports(self) -> None:
        self.assertEqual([item.period for item in self.found.periods], ["P0", "P1", "P2", "P3"])
        self.assertEqual([item.name for item in self.found.periods], ["Periodo P0", "Periodo P1", "Periodo P2", "Periodo P3"])

    def test_before_the_excavation_the_capacity_is_zero(self) -> None:
        """Un periodo antes de excavar (el terreno sin tocar: toda la excavación «sigue») tiene **capacidad 0** y su curva es un solo punto de volumen 0 con su periodo (``capacity_of`` no falla)."""
        item = self.period("P0")
        self.assertEqual(item.capacity_m3, 0.0)
        self.assertEqual(len(item.curve), 1)
        self.assertEqual((item.curve[0].volume_m3, item.curve[0].area_m2, item.curve[0].height_max_m, item.curve[0].benches, item.curve[0].period), (0.0, 0.0, 0.0, 0, "P0"))
        self.assertEqual(item.curve[0].level_m, CROWN_M)
        self.assertEqual(model.capacity_of(self.found.curve, "P0"), 0.0)

    def test_each_period_capacity_is_the_hand_calculation(self) -> None:
        """La capacidad de cada periodo (la última de su curva, **al final del periodo**, H-7) coincide con el cálculo a mano (≤ 10⁻⁹ relativo): 0, y la de P1 y P2 con su excavación a medias."""
        for code, support in (("P1", self.case.supports[0]), ("P2", self.case.supports[1]), ("P3", self.case.supports[2])):
            with self.subTest(period=code):
                wanted, _surface, _restricted = oracle(support, self.final)
                self.assertGreater(wanted, 0.0)
                self.assertLessEqual(abs(self.period(code).capacity_m3 - wanted), REL * wanted)

    def test_the_last_period_fills_the_whole_prism(self) -> None:
        """Al acabar la excavación (P3) el hueco entero (80 × 80 m, 17 m de fondo a la coronación 997 m: ``17·80·80``) se rellena: 108.800 m³, exacto."""
        self.assertAlmostEqual(self.period("P3").capacity_m3, 17.0 * 80.0 * 80.0, delta=1e-6)
        self.assertEqual(self.period("P3").restricted_cells, 0)

    def test_the_capacity_is_not_monotone_between_periods(self) -> None:
        """Hallazgo 2 de la T01, dicho en una prueba: la capacidad de P2 es **menor** que la de P1 (la mitad este, más honda, deja menos relleno pegado a la oeste); lo que sí vale es 0 antes de excavar
        y el prisma entero (el máximo) al acabar."""
        p1, p2, p3 = (self.period(code).capacity_m3 for code in ("P1", "P2", "P3"))
        self.assertLess(p2, p1)
        self.assertGreater(p3, p1)
        self.assertGreater(p3, p2)

    def test_within_a_period_the_curve_never_decreases(self) -> None:
        for item in self.found.periods:
            with self.subTest(period=item.period):
                volumes = [point.volume_m3 for point in item.curve]
                self.assertEqual(volumes, sorted(volumes))
                self.assertTrue(all(point.period == item.period for point in item.curve))

    def test_the_curve_of_a_period_ends_at_the_maximum_crown(self) -> None:
        """La curva de cada periodo sube hasta la cota máxima (997 m, que no es un ancla: un último punto, H-10): su último nivel es ``max_crown_m``."""
        for code in ("P1", "P2", "P3"):
            with self.subTest(period=code):
                self.assertEqual(self.period(code).curve[-1].level_m, CROWN_M)
        self.assertGreater(len(self.period("P3").curve), 0)

    def test_the_flat_curve_is_the_periods_in_order(self) -> None:
        """``hole_curves`` es la tupla de todos los puntos por periodo, en el orden de los periodos: ``capacity_of(curve, p)`` da la capacidad de cada uno, también del que no tiene nada."""
        curve = hole_mod.compute_hole_curves(self.job)
        self.assertEqual(curve, self.found.curve)
        self.assertEqual([point.period for point in curve], sorted((point.period for point in curve), key=lambda code: int(code[1:])))
        for item in self.found.periods:
            self.assertEqual(model.capacity_of(curve, item.period), item.capacity_m3)


class NoFillWhereTheExcavationContinuesTest(unittest.TestCase):
    """RF-031-18: las celdas cuya excavación sigue después del periodo (``z_p − z_final > e``) **no se rellenan**; son semillas del pie a la cota de su apoyo."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.hole()
        cls.job = job_of()
        cls.final = cls.case.supports[-1]
        cls.east = dd.rect_mask(dd.Rect(60.0, 20.0, 100.0, 100.0), ROWS, COLS, CELL)

    def test_the_restricted_cells_are_the_hand_ones(self) -> None:
        """En P1 y P2 la mitad este (800 celdas) sigue excavándose; en P3, ninguna. La máscara es de la rejilla entera, booleana y nueva."""
        for index, expected in ((0, self.east), (1, self.east), (2, np.zeros_like(self.east))):
            with self.subTest(period=index + 1):
                found = hole_mod.restricted_cells(self.job, f"P{index + 1}")
                self.assertEqual(found.dtype, np.bool_)
                self.assertEqual(found.shape, (ROWS, COLS))
                np.testing.assert_array_equal(found, expected)
                np.testing.assert_array_equal(found, dd.hole_restricted(self.case, self.case.supports[index]))

    def test_no_cubic_metre_is_placed_there_at_any_crown(self) -> None:
        """Con la envolvente de cada periodo, ni a la cima ni a la coronación máxima se rellena una celda restringida: la superficie es el apoyo, bit a bit (0 m³, no «poco»)."""
        for code in ("P1", "P2"):
            envelope = hole_mod.compute_hole_envelope(self.job, code)
            window = envelope.window
            inside = self.east[window]
            for crown in (None, CROWN_M, 990.0):
                with self.subTest(period=code, crown=crown):
                    surface = surface_mod.surface(envelope, crown)
                    self.assertEqual(float(np.abs(surface[inside] - envelope.ground[inside]).sum()), 0.0)
                    self.assertGreater(float((surface - envelope.ground).sum()), 0.0)

    def test_the_restricted_cells_are_seeds_at_the_level_of_their_support(self) -> None:
        """Las celdas que siguen son semillas del pie a la cota del apoyo del periodo (995 m en P1), no del terreno (A7)."""
        cells = hole_mod.hole_cells(self.job, "P1")
        window = cells.window
        inside = self.east[window]
        self.assertTrue(cells.seeds[inside].all())
        self.assertFalse(cells.fill[inside].any())
        np.testing.assert_array_equal(cells.seed_levels(self.case.supports[0])[inside], np.full(int(inside.sum()), 995.0))

    def test_the_restricted_area_is_reported(self) -> None:
        found = hole_mod.compute_hole(self.job)
        self.assertEqual([item.restricted_cells for item in found.periods], [800, 800, 0])
        self.assertEqual([item.restricted_area_m2 for item in found.periods], [3200.0, 3200.0, 0.0])

    def test_a_remaining_cut_up_to_the_minimum_thickness_does_not_count(self) -> None:
        """«Sigue» es ``z_p − z_final > e`` (estricto): una excavación que queda por debajo del espesor mínimo o igual a él no restringe; un poco más, sí (valores binarios exactos: 1/32, 1/16 y 1/8 m con
        ``e`` = 1/16 m)."""
        final = self.final
        inside = dd.rect_mask(dd.HOLE_RECT, ROWS, COLS, CELL)
        for remaining, expected in ((0.03125, 0), (0.0625, 0), (0.125, int(inside.sum()))):
            with self.subTest(remaining=remaining):
                support = np.where(inside, final + remaining, final)
                job = job_of((support, final), e_m=0.0625)
                self.assertEqual(int(hole_mod.restricted_cells(job, "P1").sum()), expected)

    def test_no_data_does_not_restrict_and_is_not_filled(self) -> None:
        """Una celda sin dato (``NaN``) en el apoyo de un periodo ni sigue ni se rellena: el resultado es finito."""
        support = self.case.supports[0].copy()
        support[30, 30] = np.nan
        job = job_of((support, self.final))
        self.assertFalse(bool(hole_mod.restricted_cells(job, "P1")[30, 30]))
        found = hole_mod.compute_hole(job)
        self.assertTrue(all(math.isfinite(item.capacity_m3) for item in found.periods))


class RestrictionsOfThe012Test(unittest.TestCase):
    """RF-031-07 en un hueco: un intocable de la 012 dentro del hueco tampoco se rellena en ningún periodo."""

    def test_an_untouchable_inside_the_hole_gets_no_fill(self) -> None:
        untouchable = dd.rect_mask(dd.Rect(40.0, 40.0, 60.0, 60.0), ROWS, COLS, CELL)
        plain = hole_mod.compute_hole(job_of()).periods[-1].capacity_m3
        job = job_of(untouchable=untouchable)
        found = hole_mod.compute_hole(job)
        self.assertLess(found.periods[-1].capacity_m3, plain)
        envelope = hole_mod.compute_hole_envelope(job, "P3")
        window = envelope.window
        surface = surface_mod.surface(envelope, CROWN_M)
        self.assertEqual(float(np.abs(surface[untouchable[window]] - envelope.ground[untouchable[window]]).sum()), 0.0)


class InputsAndErrorsTest(unittest.TestCase):
    """Los errores del programa, que la preparación rechaza antes (RF-031-02, H-9), y «ninguna entrada se modifica»."""

    def test_the_maximum_crown_is_required_in_a_hole(self) -> None:
        """H-9: sin cota máxima el relleno de un hueco no tiene fin: la preparación la rechaza (``des.dump_crown_missing``) y el cálculo no la inventa."""
        job = job_of(crown_m=None)
        with self.assertRaises(ValueError):
            hole_mod.compute_hole(job)

    def test_only_a_hole_has_periods(self) -> None:
        """Un trabajo que no es un ``DumpJob`` o un destino exterior son errores del programa."""
        with self.assertRaises(TypeError):
            hole_mod.compute_hole("DMP-001")
        job = job_of()
        exterior = model.DumpJob(spec=make_spec(max_crown_m=CROWN_M), grid=job.grid, support=job.support, profile=job.profile, perimeters=job.perimeters, fill_allowed=job.fill_allowed,
                                 untouchable=job.untouchable)
        with self.assertRaises(ValueError):
            hole_mod.compute_hole(exterior)

    def test_an_unknown_period_is_an_error(self) -> None:
        job = job_of()
        for call in (hole_mod.restricted_cells, hole_mod.hole_cells, hole_mod.compute_hole_envelope):
            with self.subTest(call=call.__name__), self.assertRaises(KeyError):
                call(job, "P9")

    def test_no_input_is_modified_and_every_call_gives_new_arrays(self) -> None:
        job = job_of()
        before = digest(*(item.surface for item in job.hole_supports), job.support, job.fill_allowed, job.untouchable)
        first = hole_mod.compute_hole(job)
        second = hole_mod.compute_hole(job)
        self.assertEqual(digest(*(item.surface for item in job.hole_supports), job.support, job.fill_allowed, job.untouchable), before)
        self.assertEqual(first.curve, second.curve)
        self.assertEqual([item.capacity_m3 for item in first.periods], [item.capacity_m3 for item in second.periods])
        one = hole_mod.restricted_cells(job, "P1")
        one[:] = False
        self.assertTrue(hole_mod.restricted_cells(job, "P1").any())

    def test_a_period_with_a_nonexistent_envelope_gives_none(self) -> None:
        """Antes de excavar no hay nada que rellenar: la envolvente del periodo es ``None`` (no hay celdas libres) y la curva, el punto de volumen 0."""
        job = job_of((dd.flat_terrain(ROWS, COLS), *dd.hole().supports), ("P0", "P1", "P2", "P3"))
        self.assertIsNone(hole_mod.compute_hole_envelope(job, "P0"))
        self.assertIsNotNone(hole_mod.compute_hole_envelope(job, "P1"))


class StepsTest(unittest.TestCase):
    """Por pasos y cancelable (como el resto de los cálculos del destino): el último ``Progress`` lleva el resultado."""

    def test_the_last_step_carries_the_result_and_the_others_do_not(self) -> None:
        job = job_of()
        steps = list(hole_mod.hole_steps(job, budget_s=0.0))  # un paso por unidad de trabajo
        self.assertGreater(len(steps), 4)
        self.assertTrue(all(step.result is None for step in steps[:-1]))
        self.assertIsInstance(steps[-1].result, hole_mod.HoleCapacity)
        self.assertEqual(steps[-1].phase, "hole")
        self.assertEqual([step.done for step in steps], sorted(step.done for step in steps))

    def test_the_curves_steps_carry_the_flat_curve(self) -> None:
        steps = list(hole_mod.hole_curves_steps(job_of(), budget_s=0.0))
        self.assertGreater(len(steps), 1)
        self.assertIsInstance(steps[-1].result, tuple)
        self.assertTrue(all(isinstance(point, model.CapacityPoint) for point in steps[-1].result))

    def test_closing_the_generator_midway_leaves_nothing(self) -> None:
        job = job_of()
        before = digest(*(item.surface for item in job.hole_supports))
        generator = hole_mod.hole_steps(job, budget_s=0.0)
        next(generator)
        generator.close()
        self.assertEqual(digest(*(item.surface for item in job.hole_supports)), before)


if __name__ == "__main__":
    unittest.main()
