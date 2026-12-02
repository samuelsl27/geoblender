# SPDX-License-Identifier: GPL-3.0-or-later
"""La calibración de la posición de un frente con el kernel de la 011 (spec 022, T14; HU-022-2; RF-022-12, 13; plan 022 A9, P-7,
P-8, H-5, H-9; CE-022-03).

Dos niveles. **El resolutor** (``solve_front_steps``) con evaluadores falsos de una función conocida: la regula falsi de Illinois y su
bisección de respaldo, la tolerancia referida al **objetivo del periodo** (H-5), el dominio agotado y el salto (RF-022-13; ni el
plan se crea ni se reparte la diferencia), las evaluaciones y los pasos (cancelar a mitad no deja nada). **El evaluador del kernel**
(``KernelEvaluator``) sobre una capa horizontal homogénea con un frente por azimut (``tests.support.advance_case``; los oráculos
solo usan ``plan_data``): lo que da es lo que da la cubicación de la 011 con los mismos pesos de celda (un dominio de fracciones
exactas, sin alinear a la malla), las toneladas de las unidades útiles in situ con ``tonnage.tonnage`` o los m³ de desmonte, las
fases que no cuentan (D-15) fuera de la cifra, la falta de densidad, de columna o la unidad útil suelta (P-8: los K no mueven la
posición), el resultado bit a bit y las entradas intactas. La comparación de cada periodo con el cálculo a mano de CE-022-03 está
en ``tests/referencia/res/test_ref_advance_calibration.py``.
"""

from __future__ import annotations

import hashlib
import time
import unittest
from collections.abc import Callable, Generator
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.support.timing import least_of

calibrate = import_geoblender("reserves.advance_calibrate")
calendar = import_geoblender("reserves.advance_calendar")
model = import_geoblender("reserves.plan_model")
polygons = import_geoblender("reserves.polygons")
kernel = import_geoblender("reserves.kernel")
tonnage = import_geoblender("reserves.tonnage")
params = import_geoblender("reserves.params")
messages = import_geoblender("reserves.messages")
surface = import_geoblender("design.advance_surface")
progress_module = import_geoblender("core.project.model")
gis_grid = import_geoblender("gis.grid")

ResError = messages.ResError


class FakeEvaluator:
    """Un evaluador de una función conocida ``f(d)`` (no decreciente), con las evaluaciones anotadas."""

    unit = "t"

    def __init__(self, function: Callable[[float], float], lower: float = 0.0, upper: float = 100.0, *, zero_at_lower: bool = True) -> None:
        self.function = function
        self.lower_m, self.upper_m, self.zero_at_lower = lower, upper, zero_at_lower
        self.calls: list[float] = []
        self.settled: list[float] = []

    def evaluate_steps(self, position_m: float) -> Generator[None, None, float]:
        self.calls.append(position_m)
        yield
        return self.function(position_m)

    def settle_steps(self, position_m: float) -> Generator[None, None, None]:
        self.settled.append(position_m)
        yield


def fake_plan(years: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0), tolerance_pct: float | None = None) -> Any:
    return case_data.make_plan(years=years, tolerance_pct=tolerance_pct)


def run(plan: Any, targets: Any, evaluator: Any, **options: Any) -> Any:
    """Agota los pasos y da la calibración del último."""
    last = None
    for last in calibrate.solve_front_steps(plan, "f1", targets, evaluator, **options):
        pass
    assert last is not None and isinstance(last.result, calibrate.FrontCalibration)
    return last.result


def targets_of(plan: Any) -> Any:
    return calendar.front_targets(plan, calendar.schedule(plan))


class SolverTest(unittest.TestCase):
    """El resolutor con evaluadores falsos (RF-022-12, 13; H-5)."""

    def test_a_linear_function_is_solved_in_one_evaluation_per_period(self) -> None:
        """RF-022-12: con ``f(d) = 1000·d`` la regula falsi da la raíz exacta en la primera evaluación de cada periodo; la posición es el
        objetivo acumulado entre 1000 y lo alcanzado es el objetivo."""
        plan = fake_plan()
        fake = FakeEvaluator(lambda d: 1000.0 * d, upper=500.0)
        found = run(plan, targets_of(plan), fake)
        self.assertEqual([item.period for item in found.results], ["a1", "a2", "a3", "a4"])
        for number, item in enumerate(found.results, start=1):
            with self.subTest(period=item.period):
                self.assertAlmostEqual(item.position_m, 100.0 * number, delta=1e-9)
                self.assertAlmostEqual(item.reached, 100000.0 * number, delta=1e-6)
                self.assertEqual(item.target, 100000.0 * number)
                self.assertEqual(item.period_target, 100000.0)
                self.assertEqual(item.evaluations, 1)
                self.assertFalse(item.fixed)
        self.assertEqual(found.reachable, 500000.0)
        self.assertEqual(found.evaluations, 1 + 4)  # el alcanzable y una por periodo
        self.assertEqual(len(fake.calls), 5)
        self.assertEqual(fake.settled, [item.position_m for item in found.results])  # cada periodo se asienta con su posición

    def test_a_quadratic_function_converges_within_the_tolerance_in_few_evaluations(self) -> None:
        """RF-022-12: ``f(d) = d²`` (la primera parte de una excavación): cada periodo cae dentro de la tolerancia (0,5 % del objetivo
        del periodo, por defecto) en menos de 12 evaluaciones; la posición del periodo ``k`` no baja de la del anterior."""
        plan = fake_plan()
        fake = FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0)
        found = run(plan, targets_of(plan), fake)
        previous = 0.0
        for item in found.results:
            with self.subTest(period=item.period):
                self.assertLessEqual(abs(item.reached - item.target), 0.005 * item.period_target)
                self.assertLess(item.evaluations, 12)
                self.assertGreaterEqual(item.position_m, previous)
                previous = item.position_m
                self.assertEqual(item.reached, 25.0 * item.position_m * item.position_m)

    def test_the_tolerance_is_referred_to_the_target_of_the_period_not_to_the_accumulated_one(self) -> None:
        """RF-022-12, H-5: el segundo periodo es de 2.000 t sobre 100.000 acumuladas; con 0,5 % la diferencia máxima es de 10 t (no
        de 510), así que hay que iterar aunque la primera estimación ya esté a menos de 510 t."""
        plan = fake_plan(years=(1.0, 0.02))
        fake = FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0)
        found = run(plan, targets_of(plan), fake)
        second = found.results[1]
        self.assertEqual(second.target, 102000.0)
        self.assertEqual(second.period_target, 2000.0)
        self.assertLessEqual(abs(second.reached - 102000.0), 10.0)
        self.assertGreater(second.evaluations, 1)

    def test_a_wider_tolerance_stops_earlier(self) -> None:
        """RF-022-12: 5 % admite una diferencia de 100 t en un periodo de 2.000 t; con menos evaluaciones que con 0,5 %."""
        loose, strict = fake_plan(years=(1.0, 0.02), tolerance_pct=5.0), fake_plan(years=(1.0, 0.02), tolerance_pct=0.5)
        found_loose = run(loose, targets_of(loose), FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0))
        found_strict = run(strict, targets_of(strict), FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0))
        self.assertLessEqual(abs(found_loose.results[1].diff), 100.0)
        self.assertLessEqual(found_loose.results[1].evaluations, found_strict.results[1].evaluations)

    def test_the_bisection_fallback_converges_when_the_falsi_budget_is_spent(self) -> None:
        """RF-022-12: con ``falsi_limit = 0`` todo es bisección; converge igual (≤ 31 evaluaciones por periodo) y a lo mismo."""
        plan = fake_plan()
        reference = run(plan, targets_of(plan), FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0))
        found = run(plan, targets_of(plan), FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0), falsi_limit=0)
        for item, base in zip(found.results, reference.results):
            with self.subTest(period=item.period):
                self.assertLessEqual(abs(item.reached - item.target), 0.005 * item.period_target)
                self.assertLessEqual(item.evaluations, 31)
                self.assertAlmostEqual(item.position_m, base.position_m, delta=0.5)

    def test_a_very_steep_function_still_converges(self) -> None:
        """RF-022-12: una función casi plana y luego casi vertical (``d²⁰``, la peor para la regula falsi) converge con el respaldo
        dentro de la tolerancia y de 40 evaluaciones."""
        plan = fake_plan(years=(1.0,))
        fake = FakeEvaluator(lambda d: 200000.0 * (d / 100.0) ** 20, upper=100.0)
        found = run(plan, targets_of(plan), fake)
        self.assertLessEqual(abs(found.results[0].diff), 0.005 * 100000.0)
        self.assertLessEqual(found.results[0].evaluations, 40)

    def test_a_plateau_in_front_of_the_crest_is_crossed(self) -> None:
        """RF-022-12: ``V = 0`` hasta ``d = 30`` (la escalera aún no ha mordido) y lineal después: el primer periodo cae donde debe."""
        plan = fake_plan(years=(1.0,))
        fake = FakeEvaluator(lambda d: 0.0 if d < 30.0 else 2000.0 * (d - 30.0), lower=0.0, upper=200.0)
        found = run(plan, targets_of(plan), fake)
        self.assertAlmostEqual(found.results[0].position_m, 80.0, delta=0.3)

    def test_the_domain_is_exhausted(self) -> None:
        """RF-022-13: si lo alcanzable (``V(d_máx)``) no llega al objetivo, el frente agota su dominio: el error nombra el frente, el
        periodo, lo alcanzable, el objetivo y la causa, y no hay resultado (ni se reparte en otro periodo)."""
        plan = fake_plan()
        fake = FakeEvaluator(lambda d: 1000.0 * d, upper=250.0)  # alcanzable: 250.000 t; objetivo del tercero: 300.000
        with self.assertRaises(ResError) as caught:
            run(plan, targets_of(plan), fake)
        error = caught.exception
        self.assertEqual(error.code, "res.advance_domain_exhausted")
        self.assertEqual(error.values["front"], "Frente 1")
        self.assertEqual(error.values["period"], "A3")
        self.assertEqual(error.values["reachable"], 250000.0)
        self.assertEqual(error.values["value"], 300000.0)
        self.assertEqual(error.values["unit"], "t")
        text = error.text
        for part in ("Frente 1", "A3", "250000 t", "300000 t"):
            self.assertIn(part, text)
        self.assertEqual(fake.settled, [], "no se asienta nada antes de rechazar")

    def test_reaching_the_last_cubic_metre_within_the_tolerance_is_not_an_exhaustion(self) -> None:
        """RF-022-13: un objetivo que supera lo alcanzable por menos que la tolerancia (el redondeo de «el resto») se alcanza en ``d_máx``."""
        plan = fake_plan(years=(1.0,))
        fake = FakeEvaluator(lambda d: 999.9999999 * d, upper=100.0)
        found = run(plan, targets_of(plan), fake)
        self.assertEqual(found.results[0].position_m, 100.0)

    def test_a_jump_bigger_than_the_tolerance_is_reported_with_its_size(self) -> None:
        """RF-022-13, H-9: una función con un salto (un banco entero entre dos posiciones: 0 → 120.000 t en ``d = 40``) que el objetivo
        no puede atravesar: el intervalo se agota (< 10⁻⁶ m), error ``res.advance_jump`` con el frente, el periodo, el salto y lo que
        se queda del objetivo; no hay resultado."""
        plan = fake_plan(years=(1.0,))
        fake = FakeEvaluator(lambda d: 0.0 if d < 40.0 else 120000.0 + d, upper=100.0)
        with self.assertRaises(ResError) as caught:
            run(plan, targets_of(plan), fake)
        error = caught.exception
        self.assertEqual(error.code, "res.advance_jump")
        self.assertEqual(error.values["front"], "Frente 1")
        self.assertEqual(error.values["period"], "A1")
        self.assertAlmostEqual(error.values["value"], 120040.0, delta=1e-3)
        self.assertAlmostEqual(error.values["diff"], 20040.0, delta=1e-3)
        self.assertLess(len(fake.calls), 80, "el intervalo se agota con las evaluaciones de la bisección")

    def test_a_jump_inside_the_tolerance_is_accepted(self) -> None:
        """RF-022-13: el mismo salto con una tolerancia que lo cubre (30 % de 100.000 t) no es un error: se toma el mejor extremo."""
        plan = fake_plan(years=(1.0,), tolerance_pct=30.0)
        fake = FakeEvaluator(lambda d: 0.0 if d < 40.0 else 120000.0 + d, upper=100.0)
        found = run(plan, targets_of(plan), fake)
        self.assertLessEqual(abs(found.results[0].diff), 30000.0)

    def test_targets_must_be_those_of_the_front_and_its_periods(self) -> None:
        """Errores del programa, al llamar: objetivos de otro frente o de otros periodos, o un objetivo negativo (``period_target`` 0 es el
        reparto de 0 %, que se calibra: no avanza, T15)."""
        plan = fake_plan()
        good = targets_of(plan)
        fake = FakeEvaluator(lambda d: d, upper=10.0)
        with self.assertRaises(ValueError):
            calibrate.solve_front_steps(plan, "f1", good[:3], fake)
        with self.assertRaises(ValueError):
            calibrate.solve_front_steps(plan, "otro", good, fake)
        with self.assertRaises(ValueError):
            calibrate.solve_front_steps(plan, "f1", (calendar.FrontTarget("f1", "a1", -1.0, 0.0), *good[1:]), fake)
        with self.assertRaises(ValueError):
            calibrate.solve_front_steps(plan, "f1", good, fake, budget_s=0.0)
        self.assertEqual(fake.calls, [], "al llamar no se evalúa nada")

    def test_a_period_with_a_zero_target_does_not_advance(self) -> None:
        """RF-022-10 (T15): un periodo con ``period_target`` 0 (el reparto del 0 %) no avanza: su posición y lo alcanzado son los del periodo anterior (la entrada de la escalera y 0
        si es el primero), sin evaluaciones ni asentar nada; los demás se calibran contra su acumulado; ``after_period`` se llama en todos, en orden."""
        plan = fake_plan()
        good = targets_of(plan)
        middle = (good[0], calendar.FrontTarget("f1", "a2", 0.0, good[0].cumulative), calendar.FrontTarget("f1", "a3", 100000.0, 200000.0),
                  calendar.FrontTarget("f1", "a4", 100000.0, 300000.0))
        fake, seen = FakeEvaluator(lambda d: 1000.0 * d, upper=500.0), []
        found = run(plan, middle, fake, after_period=seen.append)
        first, second, third = found.results[0], found.results[1], found.results[2]
        self.assertEqual((second.position_m, second.reached, second.evaluations, second.period_target), (first.position_m, first.reached, 0, 0.0))
        self.assertEqual(second.target, 100000.0)
        self.assertAlmostEqual(third.reached, 200000.0, delta=500.0)
        self.assertEqual(seen, ["a1", "a2", "a3", "a4"])
        self.assertEqual(fake.settled, [first.position_m, third.position_m, found.results[3].position_m])
        initial = (calendar.FrontTarget("f1", "a1", 0.0, 0.0), calendar.FrontTarget("f1", "a2", 100000.0, 100000.0), *good[2:])
        again = run(plan, initial, FakeEvaluator(lambda d: 1000.0 * max(d - 7.0, 0.0), lower=7.0, upper=500.0))
        self.assertEqual((again.results[0].position_m, again.results[0].reached, again.results[0].evaluations), (7.0, 0.0, 0))
        self.assertAlmostEqual(again.results[1].reached, 100000.0, delta=500.0)

    def test_closing_the_steps_midway_leaves_nothing(self) -> None:
        """RF-022-12: cerrar el generador a mitad (Esc) no da resultado ni asienta un periodo a medias; una pasada nueva con otro evaluador
        da lo mismo que una entera."""
        plan = fake_plan()
        reference = run(plan, targets_of(plan), FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0))
        fake = FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0)
        steps = calibrate.solve_front_steps(plan, "f1", targets_of(plan), fake, budget_s=1e-9)
        seen = [next(steps) for _ in range(3)]
        self.assertTrue(all(item.result is None for item in seen))
        steps.close()
        self.assertLessEqual(len(fake.settled), 1)
        again = run(plan, targets_of(plan), FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0))
        self.assertEqual([(item.position_m, item.reached) for item in again.results], [(item.position_m, item.reached) for item in reference.results])

    def test_the_steps_report_the_front_and_the_period_and_the_last_one_carries_the_result(self) -> None:
        """UI-10: cada paso nombra el frente y el periodo que calibra; el último lleva el resultado; ``done`` nunca pasa de ``total``."""
        plan = fake_plan(years=(1.0, 1.0))
        steps = list(calibrate.solve_front_steps(plan, "f1", targets_of(plan), FakeEvaluator(lambda d: 1000.0 * d, upper=500.0), budget_s=1e-9))
        self.assertTrue(all(isinstance(item, progress_module.Progress) for item in steps))
        self.assertTrue(all(item.result is None for item in steps[:-1]))
        self.assertIsInstance(steps[-1].result, calibrate.FrontCalibration)
        self.assertTrue(any("Frente 1" in item.message and "A2" in item.message for item in steps[:-1]))
        self.assertTrue(all(item.done <= item.total for item in steps))
        self.assertEqual([item.done for item in steps], sorted(item.done for item in steps))

    def test_the_same_inputs_give_the_same_bits(self) -> None:
        """RF-022-12: mismas entradas, mismo resultado bit a bit (orden de evaluación fijo)."""
        plan = fake_plan()
        first = FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0)
        second = FakeEvaluator(lambda d: 25.0 * d * d, upper=200.0)
        a, b = run(plan, targets_of(plan), first), run(plan, targets_of(plan), second)
        self.assertEqual(first.calls, second.calls)
        self.assertEqual([(i.position_m.hex(), i.reached.hex()) for i in a.results], [(i.position_m.hex(), i.reached.hex()) for i in b.results])


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


class KernelEvaluatorTest(unittest.TestCase):
    """El evaluador del kernel sobre la capa horizontal (RF-022-12; P-7, P-8; D-4, D-15)."""

    def evaluator(self, case: Any | None = None) -> Any:
        case = case if case is not None else case_data.make_case()
        return calibrate.KernelEvaluator(case.job, "f1")

    @staticmethod
    def value(evaluator: Any, position_m: float) -> float:
        last = None
        steps = evaluator.evaluate_steps(position_m)
        try:
            while True:
                next(steps)
        except StopIteration as stop:
            last = stop.value
        return last

    def test_before_the_crest_nothing_is_dug_and_past_the_stair_everything_is(self) -> None:
        """RF-022-11, 12: con la cresta en la línea de arranque (``d = s_mín``) ``V = 0``; en ``d_máx`` la escalera ya llegó a la final en todo
        el dominio y ``V`` es la columna entera: ``Σ útiles ρ·espesor × área`` a mano. Nada se excava hasta que la cresta entra."""
        evaluator = self.evaluator()
        self.assertTrue(evaluator.zero_at_lower)
        self.assertEqual(self.value(evaluator, evaluator.lower_m), 0.0)
        self.assertAlmostEqual(self.value(evaluator, evaluator.upper_m), case_data.reachable_tonnes(), delta=1e-6 * case_data.reachable_tonnes())
        self.assertAlmostEqual(self.value(evaluator, evaluator.upper_m + 50.0), case_data.reachable_tonnes(), delta=1e-6 * case_data.reachable_tonnes())

    def test_the_bounds_are_those_of_the_domain_and_the_stair(self) -> None:
        """A9: ``s`` va de 0 (la línea) a la longitud del dominio (en el centro de celda); ``d_máx = s_máx + ⌈(z_ref − z_final)/h⌉·a``
        (la escalera es escalonada: con la fracción sola no llegaría a la final en toda la columna); ``z_ref`` es el ancla por
        encima del suelo."""
        evaluator = self.evaluator()
        self.assertEqual(evaluator.z_ref_m, case_data.Z_REF)
        self.assertAlmostEqual(evaluator.lower_m, 0.25, delta=1e-9)
        self.assertAlmostEqual(evaluator.upper_m, case_data.LENGTH_M - 0.25 + 10 * pdata.FRONT_PROFILE.run_m, delta=1e-9)
        self.assertEqual(evaluator.unit, "t")
        self.assertEqual(evaluator.evaluations, 0, "crear el evaluador no evalúa nada")

    def test_the_figure_is_the_kernel_of_the_cubication_with_the_same_weights(self) -> None:
        """P-7: ``V(d)`` es la suma de las toneladas útiles in situ del kernel de la 011 sobre la rejilla **entera** con los
        pesos de ``polygons.weights`` (un dominio con fracciones exactas: sus bordes no caen en la malla), calculada aparte con
        bandas de 256 filas; igual a ≤ 10⁻¹⁰ relativo (solo cambia el orden de las sumas)."""
        case = case_data.make_case(phases=(("A", 10.2, 109.9, True),))
        evaluator = self.evaluator(case)
        job = case.job
        grid = job.grid
        xx, yy = grid.centers()
        s = surface.coordinate_azimuth(xx, yy, job.front_input("f1").start_xy, 90.0)
        domain = polygons.domain_edges([polygons.Polygon(1, "front", job.phase("A").polygons[0].rings)], grid)
        for position in (12.3, 27.7, 45.1, 80.0):
            with self.subTest(position=position):
                tread = surface.stair(position - s, 9.0, float(np.tan(np.radians(75.0))), 3.5, 1004.0, case_data.Z_REF)
                final = surface.excavation(job.start, job.front_input("f1").final, tread)
                accumulators = kernel.Accumulators(grid, domains=1, units=8)
                for first in range(0, grid.nrows, 256):
                    rows = slice(first, min(first + 256, grid.nrows))
                    weights = polygons.weights([domain[0].edges], None, grid, rows)
                    bases = tuple(None if code == "u8" else job.bases[code][rows] for code in job.column.codes)
                    kernel.band_step(accumulators, kernel.BandValues(first, job.start[rows], final[rows], bases=bases, thicknesses=(None,) * 8), weights)
                result = accumulators.result()
                volumes = [tonnage.UnitVolume(tonnage.ALL_DOMAINS, None, code, float(result.unit_volume_m3[1, number]))
                           for number, code in enumerate(job.column.codes)]
                expected = tonnage.tonnage(volumes, job.column, job.params).total.useful_t
                found = self.value(evaluator, position)
                self.assertGreater(expected, 0.0)
                self.assertAlmostEqual(found, expected, delta=1e-10 * expected)

    def test_a_phase_that_does_not_count_is_left_out_of_the_figure(self) -> None:
        """D-15: la fase B (que no cuenta) está **delante** del frente y A (que cuenta) detrás: ``V`` es la de A sola, la cuenta a mano con
        ``F(d − 50) − F(d − 100)``; lo alcanzable es solo A; y la posición para un objetivo es la de la cuenta a mano de A."""
        phases = (("B", 10.0, 60.0, False), ("A", 60.0, 110.0, True))
        case = case_data.make_case(phases=phases)
        evaluator = self.evaluator(case)
        self.assertAlmostEqual(evaluator.lower_m, 50.25, delta=1e-9, msg="solo las celdas que cuentan fijan el intervalo")
        for position in (70.0, 95.5, 120.0):
            with self.subTest(position=position):
                hand = case_data.WIDTH_M * case_data.hand_tonnes_per_width(position, length_m=50.0, first_m=50.0)
                self.assertAlmostEqual(self.value(evaluator, position), hand, delta=2e-3 * max(hand, 1.0))
        self.assertAlmostEqual(self.value(evaluator, evaluator.upper_m), case_data.reachable_tonnes(length_m=50.0), delta=1e-6 * case_data.reachable_tonnes(50.0))
        found = calibrate.solve_front(case.job, "f1", case.targets)
        self.assertAlmostEqual(found.results[0].position_m, case_data.hand_position(100000.0, length_m=50.0, first_m=50.0), delta=0.1)

    def test_a_front_whose_phases_do_not_count_reaches_nothing(self) -> None:
        """D-15, RF-022-13: sin ninguna fase que cuente no hay nada que calibrar: lo alcanzable es 0 y el primer objetivo agota el dominio."""
        case = case_data.make_case(phases=(("A", 10.0, 110.0, False),))
        with self.assertRaises(ResError) as caught:
            calibrate.solve_front(case.job, "f1", case.targets)
        self.assertEqual(caught.exception.code, "res.advance_domain_exhausted")
        self.assertEqual(caught.exception.values["reachable"], 0.0)

    def test_the_magnitude_in_cubic_metres_counts_the_whole_cut(self) -> None:
        """D-4: con ``m3`` la cifra es el desmonte del dominio, sin columna ni densidades: la posición es la del cálculo a mano con la
        integración exacta de ``plan_data``; con una producción de 10.000 m³/año."""
        case = case_data.make_case(magnitude="m3", production=10000.0, column=False, density=False)
        found = calibrate.solve_front(case.job, "f1", case.targets)
        self.assertEqual(found.results[0].target, 10000.0)
        for item in found.results:
            with self.subTest(period=item.period):
                self.assertAlmostEqual(item.position_m, case_data.hand_position_m3(item.target), delta=0.05)
                self.assertLessEqual(abs(item.reached - item.target), 0.005 * item.period_target)
        self.assertAlmostEqual(found.reachable, case_data.WIDTH_M * case_data.LENGTH_M * (case_data.GROUND - case_data.FLOOR), delta=1e-6 * found.reachable)

    def test_the_swell_factors_do_not_move_the_front(self) -> None:
        """P-8: la calibración usa densidades y no K: otros K, el mismo resultado bit a bit."""
        first = calibrate.solve_front(case_data.make_case().job, "f1", case_data.make_case().targets)
        second = calibrate.solve_front(case_data.make_case(swell_factor=1.7).job, "f1", case_data.make_case().targets)
        self.assertEqual([(i.position_m.hex(), i.reached.hex()) for i in first.results], [(i.position_m.hex(), i.reached.hex()) for i in second.results])

    def test_the_density_of_a_waste_unit_is_not_needed_but_that_of_a_useful_one_is(self) -> None:
        """RF-022-13, RF-011-17: sin la densidad de un estéril (u2) se calibra; sin la de una útil (u3) no: ``res.advance_density_missing``
        con la unidad, antes de evaluar nada."""
        ok = case_data.make_case(skip_density=("u2",))
        self.assertEqual(len(calibrate.solve_front(ok.job, "f1", ok.targets).results), 4)
        bad = case_data.make_case(skip_density=("u3",))
        with self.assertRaises(ResError) as caught:
            calibrate.KernelEvaluator(bad.job, "f1")
        self.assertEqual(caught.exception.code, "res.advance_density_missing")
        self.assertEqual(caught.exception.values["value"], "U3")
        self.assertIn("U3", caught.exception.text)
        none = case_data.make_case(density=False)
        with self.assertRaises(ResError) as again:
            calibrate.KernelEvaluator(none.job, "f1")
        self.assertEqual(again.exception.code, "res.advance_density_missing")

    def test_toneladas_need_a_column_of_materials(self) -> None:
        """RF-022-13: en toneladas sin columna, ``res.advance_column_missing`` con el plan y la magnitud; en m³ se calibra."""
        case = case_data.make_case(column=False)
        with self.assertRaises(ResError) as caught:
            calibrate.KernelEvaluator(case.job, "f1")
        self.assertEqual(caught.exception.code, "res.advance_column_missing")
        self.assertEqual(caught.exception.values["plan"], "Plan")
        self.assertEqual(caught.exception.values["value"], "t")

    def test_a_loose_useful_unit_is_rejected(self) -> None:
        """P-8, H-12: una unidad útil «suelta» (un acopio) no se calibra: ``res.advance_loose_useful`` con la unidad."""
        case = case_data.make_case(loose_first=True)
        with self.assertRaises(ResError) as caught:
            calibrate.KernelEvaluator(case.job, "f1")
        self.assertEqual(caught.exception.code, "res.advance_loose_useful")
        self.assertEqual(caught.exception.values["value"], "U1")

    def test_a_front_without_azimuth_or_by_distance(self) -> None:
        """RF-022-10: sin azimut, ``res.advance_param_missing`` con su clave; por distancia (T15: ``test_advance_fronts``) no hace falta azimut."""
        with self.assertRaises(ResError) as caught:
            calibrate.KernelEvaluator(case_data.make_case(azimuth=None).job, "f1")
        self.assertEqual(caught.exception.code, "res.advance_param_missing")
        self.assertEqual(caught.exception.value, "res.plan.p.front.f1.azimuth_deg", "la clave, en el valor del error y no en el texto (T68, UI-08)")
        self.assertNotIn("res.plan.p.front", caught.exception.text)
        self.assertIn("(«Frente 1»)", caught.exception.text)
        calibrate.KernelEvaluator(case_data.make_case(mode="distance", azimuth=None).job, "f1")

    def test_a_threshold_jump_is_reported(self) -> None:
        """RF-022-13, H-9: ``V(d)`` solo salta donde el kernel cuenta una celda con **todo** su espesor al pasar del espesor mínimo (D-6, RF-011-04):
        con un espesor mínimo de 5 m sobre un dominio de 1 × 100 m (dos columnas de celdas) el objetivo de 4 t cae dentro del salto
        (de 0 a más de 500 t, cuando las 200 celdas de una columna pasan de 5 m) y el frente no lo alcanza: ``res.advance_jump`` con
        el salto."""
        case = case_data.make_case(phases=(("A", 10.0, 11.0, True),), production=4.0, years=(1.0,), min_thickness_m=5.0)
        with self.assertRaises(ResError) as caught:
            calibrate.solve_front(case.job, "f1", case.targets)
        self.assertEqual(caught.exception.code, "res.advance_jump")
        self.assertGreater(caught.exception.values["value"], 4.0)

    def test_the_same_inputs_give_the_same_bits_and_the_inputs_do_not_change(self) -> None:
        """RF-022-12: dos pasadas del mismo trabajo dan el mismo resultado bit a bit y las mismas evaluaciones; la superficie de partida, la
        final, las bases y los polígonos no cambian (hash)."""
        case = case_data.make_case()
        job = case.job
        before = digest(job.start, job.front_input("f1").final, *[job.bases[code] for code in sorted(job.bases)], job.phase("A").polygons[0].rings[0])
        first = calibrate.solve_front(job, "f1", case.targets)
        second = calibrate.solve_front(job, "f1", case.targets)
        self.assertEqual([(i.position_m.hex(), i.reached.hex(), i.evaluations) for i in first.results],
                         [(i.position_m.hex(), i.reached.hex(), i.evaluations) for i in second.results])
        self.assertEqual(first.reachable.hex(), second.reachable.hex())
        after = digest(job.start, job.front_input("f1").final, *[job.bases[code] for code in sorted(job.bases)], job.phase("A").polygons[0].rings[0])
        self.assertEqual(before, after)

    def test_four_periods_land_within_the_tolerance_in_few_evaluations(self) -> None:
        """CE-022-03, RF-022-12: los cuatro periodos proporcionales al tiempo (100.000 t/año) caen dentro de 0,5 % de su objetivo, con la
        posición creciente y 12 evaluaciones o menos por resolución; el calendario es el de ``plan_data``."""
        case = case_data.make_case()
        found = calibrate.solve_front(case.job, "f1", case.targets)
        self.assertEqual([item.target for item in found.results], [100000.0, 200000.0, 300000.0, 400000.0])
        positions = [item.position_m for item in found.results]
        self.assertEqual(positions, sorted(positions))
        for item in found.results:
            with self.subTest(period=item.period):
                self.assertLessEqual(abs(item.diff_pct), 0.5)
                self.assertLessEqual(item.evaluations, 12)
                self.assertEqual(item.front, "f1")

    def test_each_step_is_short_and_closing_midway_leaves_the_evaluator_as_it_was(self) -> None:
        """RNF-022-05: cada paso del evaluador y del resolutor tarda ≤ 0,15 s (240 × 240 celdas); cerrar a mitad de una evaluación no
        cambia nada: el siguiente resultado coincide con el de una pasada entera."""
        case = case_data.make_case()
        def measure() -> float:
            slowest, last = 0.0, time.perf_counter()
            for _item in calibrate.solve_front_steps(case.plan, "f1", case.targets, calibrate.KernelEvaluator(case.job, "f1")):
                now = time.perf_counter()
                slowest, last = max(slowest, now - last), now
            return slowest

        self.assertLess(least_of(measure, 0.15, max_attempts=5), 0.15)  # el techo no cambia: con carga ajena a ratos se mide otra vez
        cancelled = calibrate.KernelEvaluator(case.job, "f1")
        partial = calibrate.solve_front_steps(case.plan, "f1", case.targets, cancelled, budget_s=1e-9)
        for _ in range(4):
            next(partial)
        partial.close()
        again = calibrate.solve_front(case.job, "f1", case.targets)
        reference = progress_result(calibrate.solve_front_steps(case.plan, "f1", case.targets, calibrate.KernelEvaluator(case.job, "f1")))
        self.assertEqual([(i.position_m.hex(), i.reached.hex()) for i in again.results], [(i.position_m.hex(), i.reached.hex()) for i in reference.results])

    def test_the_figure_is_of_the_accumulated_excavation_and_never_goes_back(self) -> None:
        """A9: ``V`` mide la excavación acumulada ``mín(E[k−1], E_d)``: tras asentar un periodo con la cresta en 40 m, evaluar una posición
        anterior (20 m) da lo mismo que en 40 m (lo ya excavado no se rellena) y una posterior, más; sin asentar, 20 m da menos."""
        evaluator = self.evaluator()
        before = self.value(evaluator, 20.0)
        at_forty = self.value(evaluator, 40.0)
        self.assertLess(before, at_forty)
        for _ in evaluator.settle_steps(40.0):
            pass
        self.assertEqual(self.value(evaluator, 20.0).hex(), at_forty.hex())
        self.assertEqual(self.value(evaluator, 40.0).hex(), at_forty.hex())
        self.assertGreater(self.value(evaluator, 45.0), at_forty)

    def test_settling_a_period_keeps_the_excavation_of_the_front(self) -> None:
        """A9, A10: tras asentar un periodo la excavación acumulada del frente (la ventana) es ``E`` en el dominio y la partida fuera de
        él, nunca por encima de la partida ni por debajo de la final, y la ventana es la caja del dominio más una celda."""
        case = case_data.make_case(phases=(("A", 10.0, 60.0, True),))
        evaluator = calibrate.KernelEvaluator(case.job, "f1")
        steps = evaluator.settle_steps(30.0)
        while True:
            try:
                next(steps)
            except StopIteration:
                break
        window = evaluator.excavation
        self.assertFalse(window.flags.writeable)
        rows, cols = evaluator.window
        self.assertEqual(window.shape, (rows.stop - rows.start, cols.stop - cols.start))
        self.assertLessEqual(float(np.nanmax(window)), case_data.GROUND)
        self.assertGreaterEqual(float(np.nanmin(window)), case_data.FLOOR)
        self.assertLess(float(np.nanmin(window)), case_data.GROUND)
        self.assertTrue(np.all(window[~evaluator.domain] == case_data.GROUND))

    def test_preparing_the_evaluator_is_done_in_short_units_and_gives_the_same_evaluator(self) -> None:
        """RNF-022-05, RF-022-12, RF-022-29: preparar el evaluador (``prepare``: las celdas del dominio, la coordenada del frente y los pesos por banda) da **varias unidades de trabajo** (una por
        banda, no una sola llamada de 0,2 s con una rejilla de varios millones de celdas, medido en la T45) y **el mismo evaluador, bit a bit**, que crearlo de una vez; la unidad anuncia el frente por su nombre."""
        grid = gis_grid.Grid(case_data.ORIGIN_X, case_data.ORIGIN_Y + 500, 1.0, 1.0, 400, 500)
        case = case_data.make_multi_case([case_data.FrontSpec("f1", (case_data.rect_phase("A", 2.0, 398.0, 2.0, 498.0),), 100.0)], grid=grid, production=4e6, tolerance_pct=0.5)
        steps = calibrate.KernelEvaluator.prepare(case.job, "f1")
        messages = []
        try:
            while True:
                messages.append(next(steps))
        except StopIteration as stop:
            prepared = stop.value
        self.assertGreater(len(messages), 5, "una unidad por banda, además de las del dominio")
        self.assertTrue(all(item.startswith("Preparando el frente «") for item in messages), set(messages))
        direct = calibrate.KernelEvaluator(case.job, "f1")
        self.assertEqual((prepared.lower_m, prepared.upper_m, prepared.z_ref_m), (direct.lower_m, direct.upper_m, direct.z_ref_m))
        self.assertEqual(digest(prepared.domain, prepared.coordinate), digest(direct.domain, direct.coordinate))
        for position in (30.0, 140.0, direct.upper_m):
            self.assertEqual(self.value(prepared, position), self.value(direct, position))


def progress_result(steps: Any) -> Any:
    last = None
    for last in steps:
        pass
    return last.result


if __name__ == "__main__":
    unittest.main()
