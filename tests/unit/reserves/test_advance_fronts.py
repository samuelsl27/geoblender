# SPDX-License-Identifier: GPL-3.0-or-later
"""El plan de avances con varios frentes y el modo por distancia (spec 022, T15; HU-022-2; RF-022-10, 12, 13; plan 022 A9, A9 bis, P-9, H-8; CE-022-03).

Dos niveles sobre la capa horizontal homogénea de ``tests.support.advance_case`` (celdas de 0,5 m, UTM):

- **El plan por frentes** (``advance_fronts.calibrate_plan``): cada frente (dominios disjuntos, P-9) se calibra contra su objetivo acumulado ``Σ reparto × objetivo``; la
  excavación combinada ``E[k]`` es el mínimo de los frentes y fuera de todo dominio, la partida; un reparto del 0 % deja al frente quieto en ese periodo (sin error);
  «el resto» toma lo alcanzable de **todos** los frentes; los dominios solapados se rechazan antes de calcular. Las cuentas a mano usan ``plan_data`` y la tabla por celda de
  ``advance_case`` (nunca el código que se prueba).
- **El modo por distancia** (``KernelEvaluator`` con ``mode = distance``): ``s`` es la distancia por el recinto desde el arranque; con un recinto sin obstáculos y una línea
  de arranque perpendicular al azimut da **la misma excavación** que el modo por azimut; con un obstáculo (un hueco del dominio) el rodeo alarga ``s`` y el frente tarda más en
  llegar (la cuenta a mano por celda con ``design.advance_distance``); un arranque o un dominio inconexo se rechazan o se avisan.
"""

from __future__ import annotations

import hashlib
import time
import unittest
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support.package import import_geoblender
from tests.support.timing import least_of

calibrate = import_geoblender("reserves.advance_calibrate")
fronts = import_geoblender("reserves.advance_fronts")
model = import_geoblender("reserves.plan_model")
messages = import_geoblender("reserves.messages")
distance = import_geoblender("design.advance_distance")
progress_module = import_geoblender("core.project.model")

ResError = messages.ResError
SOUTH = case_data.rect_phase("S", 10.0, 110.0, 10.0, 60.0)
NORTH = case_data.rect_phase("N", 10.0, 110.0, 60.0, 110.0)
CRITERIA = 0.0001


def two_fronts(shares: tuple[Any, Any] = (50.0, 50.0), *, south: Any = SOUTH, north: Any = NORTH, **options: Any) -> Any:
    options.setdefault("tolerance_pct", 0.01)
    return case_data.make_multi_case([case_data.FrontSpec("f1", (south,), shares[0]), case_data.FrontSpec("f2", (north,), shares[1])], **options)


class TwoFrontsTest(unittest.TestCase):
    """Dos frentes con reparto (RF-022-10, 12; CE-022-03)."""

    def test_each_front_reaches_its_half_at_the_hand_position(self) -> None:
        """CE-022-03: dos frentes 50/50 en dos dominios de 50 × 100 m: cada uno su mitad (50.000 t por periodo, 50.000 × k acumulado), la posición del cálculo a mano de su ancho
        (a ≤ 0,01 m con la tolerancia a 0,01 %) y, juntos, el objetivo del plan."""
        found = fronts.calibrate_plan(two_fronts().job)
        self.assertEqual([item.period for item in found.dates], ["a1", "a2", "a3", "a4"])
        for code in ("f1", "f2"):
            for number, period in enumerate(("a1", "a2", "a3", "a4"), start=1):
                with self.subTest(front=code, period=period):
                    item = found.result(code, period)
                    self.assertEqual(item.target, 50000.0 * number)
                    self.assertEqual(item.period_target, 50000.0)
                    self.assertFalse(item.fixed)
                    self.assertLessEqual(abs(item.reached - item.target), CRITERIA * 50000.0)
                    self.assertAlmostEqual(item.position_m, case_data.hand_position(item.target, width_m=50.0), delta=0.01)
        for period, total in zip(("a1", "a2", "a3", "a4"), (100000.0, 200000.0, 300000.0, 400000.0)):
            with self.subTest(period=period):
                self.assertAlmostEqual(found.result("f1", period).reached + found.result("f2", period).reached, total, delta=2 * CRITERIA * 50000.0)

    def test_unequal_domains_each_have_their_own_position(self) -> None:
        """CE-022-03: con dominios de 30 y 70 m de ancho y el 50/50, cada frente excava la mitad y sus posiciones difieren (el ancho manda): la de cada uno es la del cálculo a
        mano de su ancho."""
        found = fronts.calibrate_plan(two_fronts(south=case_data.rect_phase("S", 10.0, 110.0, 10.0, 40.0), north=case_data.rect_phase("N", 10.0, 110.0, 40.0, 110.0)).job)
        for code, width in (("f1", 30.0), ("f2", 70.0)):
            for period in ("a1", "a2", "a3", "a4"):
                with self.subTest(front=code, period=period):
                    item = found.result(code, period)
                    self.assertAlmostEqual(item.position_m, case_data.hand_position(item.target, width_m=width), delta=0.01)
        self.assertGreater(found.result("f1", "a3").position_m, found.result("f2", "a3").position_m)

    def test_the_combined_excavation_is_the_minimum_of_the_fronts_and_the_start_elsewhere(self) -> None:
        """A9: ``E[k]`` es el mínimo de las de los frentes: en cada dominio, la escalera de su frente en su posición (``design.advance_surface``); fuera de todo dominio, la partida
        **bit a bit**; una ventana que cubre los dos dominios (más una celda), de solo lectura, una excavación por periodo."""
        case = two_fronts()
        found = fronts.calibrate_plan(case.job)
        rows, cols = found.window
        start = case.job.start[rows, cols]
        self.assertEqual(len(found.excavations), 4)
        self.assertEqual(start.shape, found.excavations[0].shape)
        inside_s = case_data.inside_rect(10.0, 110.0, 10.0, 60.0)[rows, cols]
        inside_n = case_data.inside_rect(10.0, 110.0, 60.0, 110.0)[rows, cols]
        x, _y = case_data.cell_centers()
        surface = import_geoblender("design.advance_surface")
        for number, period in enumerate(("a1", "a2", "a3", "a4")):
            with self.subTest(period=period):
                grid = found.excavations[number]
                self.assertFalse(grid.flags.writeable)
                for code, inside in (("f1", inside_s), ("f2", inside_n)):
                    d = found.result(code, period).position_m
                    tread = surface.stair(d - (x - 10.0)[rows, cols], 9.0, np.tan(np.radians(75.0)), 3.5, 1004.0, case_data.Z_REF)
                    expected = surface.excavation(start, case_data.FLOOR + 0.0 * start, tread)
                    self.assertTrue(np.allclose(grid[inside], expected[inside], rtol=0.0, atol=1e-9))
                self.assertTrue(np.array_equal(grid[~(inside_s | inside_n)], start[~(inside_s | inside_n)]))
        self.assertTrue(all((later <= earlier).all() for earlier, later in zip(found.excavations, found.excavations[1:])))

    def test_a_front_with_a_zero_share_in_a_period_does_not_advance(self) -> None:
        """RF-022-10: el frente ``f2`` con el 0 % en el A2 (y el ``f1`` con el 100 %) no avanza en él: su posición y lo alcanzado son los del A1 (bit a bit), sin evaluaciones y sin
        error; su objetivo del periodo es 0; en el A3 sigue hasta su acumulado."""
        found = fronts.calibrate_plan(two_fronts(((50.0, 100.0, 50.0, 50.0), (50.0, 0.0, 50.0, 50.0))).job)
        first, second, third = (found.result("f2", code) for code in ("a1", "a2", "a3"))
        self.assertEqual(second.period_target, 0.0)
        self.assertEqual(second.position_m.hex(), first.position_m.hex())
        self.assertEqual(second.reached.hex(), first.reached.hex())
        self.assertEqual(second.evaluations, 0)
        self.assertEqual(second.target, 50000.0)
        self.assertFalse(np.array_equal(found.excavations[0], found.excavations[1]))  # el f1 sí avanzó
        self.assertEqual(third.target, 100000.0)
        self.assertLessEqual(abs(third.reached - 100000.0), CRITERIA * 50000.0)
        self.assertGreater(third.position_m, first.position_m)
        self.assertEqual(found.result("f1", "a2").target, 150000.0)
        self.assertLessEqual(abs(found.result("f1", "a2").reached - 150000.0), CRITERIA * 100000.0)

    def test_a_front_with_a_zero_share_from_the_start_stays_at_the_start(self) -> None:
        """RF-022-10: el 0 % en el primer periodo: nada excavado (lo alcanzado 0, la excavación de ese frente es la partida) y su posición es la de entrada de la escalera."""
        found = fronts.calibrate_plan(two_fronts(((100.0, 50.0, 50.0, 50.0), (0.0, 50.0, 50.0, 50.0))).job)
        first = found.result("f2", "a1")
        self.assertEqual((first.reached, first.evaluations, first.period_target), (0.0, 0, 0.0))
        rows, cols = found.window
        inside_n = case_data.inside_rect(10.0, 110.0, 60.0, 110.0)[rows, cols]
        self.assertTrue((found.excavations[0][inside_n] == case_data.GROUND).all())
        self.assertLessEqual(abs(found.result("f2", "a2").reached - 50000.0), CRITERIA * 50000.0)

    def test_overlapping_domains_are_rejected_before_calibrating(self) -> None:
        """RF-022-10, P-9, H-8: dos frentes que comparten una fase se rechazan nombrando los dos y la fase, antes de preparar nada."""
        case = case_data.make_multi_case([case_data.FrontSpec("f1", (SOUTH,), 50.0), case_data.FrontSpec("f2", (SOUTH,), 50.0)])
        with self.assertRaises(ResError) as caught:
            next(fronts.calibrate_plan_steps(case.job))
        self.assertEqual(caught.exception.code, "res.advance_domains_overlap")

    def test_shares_that_do_not_add_up_are_rejected(self) -> None:
        """RF-022-10: los repartos de un periodo que no suman 100 % (a dos decimales) se rechazan nombrando el periodo y la suma."""
        case = two_fronts((50.0, 40.0))
        with self.assertRaises(ResError) as caught:
            fronts.calibrate_plan(case.job)
        self.assertEqual(caught.exception.code, "res.advance_share_sum")

    def test_the_rest_takes_what_all_the_fronts_can_reach(self) -> None:
        """A7: el periodo «el resto» toma ``total − Σ anteriores`` con el total alcanzable de **todos** los frentes (1.455.000 t a mano entre los dos): 1.355.000 t, la mitad cada
        uno; cada frente llega a lo suyo (727.500 t, su columna entera)."""
        periods = (model.Period("a1", "A1", "years", years=1.0), model.Period("a2", "A2", "rest"))
        found = fronts.calibrate_plan(two_fronts(periods=periods).job)
        self.assertAlmostEqual(found.dates[1].target, 1455000.0 - 100000.0, delta=1e-6)
        for code in ("f1", "f2"):
            item = found.result(code, "a2")
            self.assertAlmostEqual(item.target, 727500.0, delta=1e-6)
            self.assertLessEqual(abs(item.reached - 727500.0), CRITERIA * 677500.0)

    def test_a_front_that_exhausts_its_domain_stops_the_plan(self) -> None:
        """RF-022-13: si un frente no alcanza su objetivo (aquí, 60 % de 1.455.000 t sobre un dominio de 727.500 t), se rechaza con el frente, el periodo, lo alcanzable y el
        objetivo; no se reparte la diferencia en el otro frente."""
        case = two_fronts((60.0, 40.0), years=(14.55,), production=100000.0)
        with self.assertRaises(ResError) as caught:
            fronts.calibrate_plan(case.job)
        error = caught.exception
        self.assertEqual(error.code, "res.advance_domain_exhausted")
        self.assertEqual((error.values["front"], error.values["period"]), ("F1", "A1"))
        self.assertAlmostEqual(error.values["reachable"], 727500.0, delta=1e-6)
        self.assertAlmostEqual(error.values["value"], 873000.0, delta=1e-6)

    def test_the_same_inputs_give_the_same_bits_and_the_inputs_do_not_change(self) -> None:
        """RF-022-12: mismas entradas, mismo resultado bit a bit (los avances y las excavaciones); la partida, la final y las bases no cambian (hash)."""
        case = two_fronts()

        def digest() -> str:
            sha = hashlib.sha256()
            for array in (case.job.start, case.job.front_input("f1").final, *case.job.bases.values()):
                sha.update(np.ascontiguousarray(array).tobytes())
            return sha.hexdigest()

        before = digest()
        first, second = fronts.calibrate_plan(case.job), fronts.calibrate_plan(two_fronts().job)
        self.assertEqual(before, digest())
        self.assertEqual([(item.front, item.period, item.position_m.hex(), item.reached.hex()) for item in first.results],
                         [(item.front, item.period, item.position_m.hex(), item.reached.hex()) for item in second.results])
        self.assertTrue(all(np.array_equal(a, b) for a, b in zip(first.excavations, second.excavations, strict=True)))

    def test_the_results_come_by_period_then_front_and_the_steps_are_short(self) -> None:
        """RF-022-12: los avances, por periodo y dentro por frente (el orden del plan); cada paso ≤ 0,3 s; los pasos nombran el frente y el periodo y el último lleva el resultado."""
        case = two_fronts()
        kept: list[list[Any]] = []

        def measure() -> float:
            steps = fronts.calibrate_plan_steps(case.job)
            seen, longest = [], 0.0
            while True:
                begin = time.perf_counter()
                try:
                    progress = next(steps)
                except StopIteration:
                    break
                longest = max(longest, time.perf_counter() - begin)
                seen.append(progress)
            kept[:] = [seen]
            return longest

        self.assertLess(least_of(measure, 0.3, max_attempts=5), 0.3)  # el techo no cambia: con carga ajena a ratos se mide otra vez
        (seen,) = kept
        self.assertTrue(all(isinstance(item, progress_module.Progress) for item in seen))
        found = seen[-1].result
        self.assertIsInstance(found, fronts.PlanCalibration)
        self.assertEqual([(item.period, item.front) for item in found.results], [(period, front) for period in ("a1", "a2", "a3", "a4") for front in ("f1", "f2")])
        self.assertTrue(all(item.done <= item.total for item in seen))
        every = list(fronts.calibrate_plan_steps(case.job, budget_s=1e-9))  # una unidad por paso: cada mensaje es el de su unidad
        self.assertTrue(any("F2" in item.message and "A3" in item.message for item in every[:-1]))
        self.assertTrue(any("Frente «F1»" in item.message or "frente «F1»" in item.message for item in every[:-1]))

    def test_closing_midway_leaves_nothing(self) -> None:
        """RF-022-12: cerrar el generador a mitad no da resultado y la siguiente pasada da lo mismo que una entera."""
        case = two_fronts()
        reference = fronts.calibrate_plan(case.job)
        steps = fronts.calibrate_plan_steps(case.job, budget_s=1e-9)
        for _ in range(30):
            self.assertIsNone(next(steps).result)
        steps.close()
        again = fronts.calibrate_plan(case.job)
        self.assertEqual([item.position_m.hex() for item in again.results], [item.position_m.hex() for item in reference.results])

    def test_a_plan_without_fronts_calibrates_nothing(self) -> None:
        """Un plan sin frentes (aún válido) da las fechas y ningún avance ni excavación."""
        case = case_data.make_multi_case([])
        found = fronts.calibrate_plan(case.job)
        self.assertEqual((found.results, found.excavations, found.window), ((), (), None))
        self.assertEqual(len(found.dates), 4)


def by_distance(*, start_x: float | None = 10.25, phase: Any = None, start: Any = None, azimuth: float | None = None, **options: Any) -> Any:
    phase = phase if phase is not None else case_data.rect_phase("A", 10.0, 110.0, 10.0, 110.0)
    spec = case_data.FrontSpec("f1", (phase,), 100.0, "distance", azimuth, start, start_x)
    options.setdefault("tolerance_pct", 0.01)
    return case_data.make_multi_case([spec], **options)


def by_azimuth(*, start_x: float | None = 10.25, phase: Any = None, **options: Any) -> Any:
    phase = phase if phase is not None else case_data.rect_phase("A", 10.0, 110.0, 10.0, 110.0)
    options.setdefault("tolerance_pct", 0.01)
    return case_data.make_multi_case([case_data.FrontSpec("f1", (phase,), 100.0, "azimuth", 90.0, None, start_x)], **options)


class DistanceModeTest(unittest.TestCase):
    """El modo por distancia (RF-022-10, A9 bis)."""

    def test_with_a_perpendicular_start_line_it_gives_the_azimuth_excavation(self) -> None:
        """RF-022-10: un recinto sin obstáculos y una línea de arranque perpendicular al azimut (por el centro de una columna de celdas): la distancia por el recinto es la
        coordenada por azimut y la excavación es la misma (≤ 10⁻⁹ m) con la cresta en la misma posición; la calibración da las mismas posiciones."""
        a = calibrate.KernelEvaluator(by_azimuth().job, "f1")
        b = calibrate.KernelEvaluator(by_distance().job, "f1")
        for evaluator in (a, b):
            for _ in evaluator.settle_steps(45.0):
                pass
        self.assertEqual(a.window, b.window)
        np.testing.assert_allclose(b.excavation, a.excavation, rtol=0.0, atol=1e-9)
        self.assertAlmostEqual(b.lower_m, a.lower_m, delta=1e-9)
        self.assertAlmostEqual(b.upper_m, a.upper_m, delta=1e-9)
        self.assertEqual(b.lower_m, 0.0)
        by_az = fronts.calibrate_plan(by_azimuth().job)
        by_di = fronts.calibrate_plan(by_distance().job)
        for period in ("a1", "a2", "a3", "a4"):
            with self.subTest(period=period):
                self.assertAlmostEqual(by_di.result("f1", period).position_m, by_az.result("f1", period).position_m, delta=1e-6)
                self.assertAlmostEqual(by_di.result("f1", period).reached, by_az.result("f1", period).reached, delta=1e-6)
                # el dominio empieza en x = 10 m, un cuarto de metro antes de la línea de arranque (s = −0,25 m)
                self.assertAlmostEqual(by_di.result("f1", period).position_m, case_data.hand_position(by_di.result("f1", period).target, first_m=-0.25), delta=0.01)

    def test_an_obstacle_lengthens_the_distance_and_the_front_takes_longer(self) -> None:
        """RF-022-10, A9 bis: un hueco del dominio (un obstáculo de 20 × 40 m) alarga el camino detrás de él: lo alcanzado en la posición calibrada es la cuenta a mano por celda
        con ``design.advance_distance`` (≤ 10⁻⁴ relativo) y el frente llega más tarde que el de azimut (que no ve el obstáculo) a los mismos objetivos."""
        phase = case_data.rect_phase("A", 10.0, 110.0, 10.0, 110.0, hole=(40.0, 40.0, 60.0, 80.0))
        found = fronts.calibrate_plan(by_distance(phase=phase).job)
        plain = fronts.calibrate_plan(by_azimuth(phase=phase).job)
        domain = case_data.inside_rect(10.0, 110.0, 10.0, 110.0) & ~case_data.inside_rect(40.0, 60.0, 40.0, 80.0)
        x, _y = case_data.cell_centers()
        seeds = domain & (x == 10.25)
        s = distance.geodesic(domain, seeds, 0.5)
        for period in ("a1", "a2", "a3", "a4"):
            with self.subTest(period=period):
                item = found.result("f1", period)
                wanted = case_data.CELL_M2 * float(case_data.tonnes_at(item.position_m - s[domain]).sum())
                self.assertAlmostEqual(item.reached, wanted, delta=CRITERIA * wanted)
                self.assertLessEqual(abs(item.reached - item.target), CRITERIA * 100000.0)
        self.assertGreater(found.result("f1", "a4").position_m, plain.result("f1", "a4").position_m + 0.1)
        self.assertGreater(found.result("f1", "a2").position_m, plain.result("f1", "a2").position_m)

    def test_a_point_start_measures_the_distance_round_the_domain(self) -> None:
        """RF-022-10, A9 bis: un punto de arranque (en el centro de una celda del borde oeste): ``s`` es 0 en él, la recta (exacta) a lo largo de su fila y, en la esquina lejana, la
        euclídea con un error ≤ 2,75 % (16 vecinos); el frente se calibra."""
        case = by_distance(start=((10.25, 60.25),))
        evaluator = calibrate.KernelEvaluator(case.job, "f1")
        s = evaluator.coordinate
        rows, cols = evaluator.window
        domain = evaluator.domain
        x, y = case_data.cell_centers()
        x, y = x[rows, cols], y[rows, cols]
        self.assertEqual(evaluator.lower_m, 0.0)
        seed = (np.abs(x - 10.25) < 1e-9) & (np.abs(y - 60.25) < 1e-9)
        self.assertEqual(float(s[seed][0]), 0.0)
        row = (np.abs(y - 60.25) < 1e-9) & domain
        np.testing.assert_allclose(s[row], x[row] - 10.25, rtol=0.0, atol=1e-9)
        corner = (np.abs(x - 109.75) < 1e-9) & (np.abs(y - 109.75) < 1e-9)
        euclid = float(np.hypot(109.75 - 10.25, 109.75 - 60.25))
        self.assertTrue(euclid <= float(s[corner][0]) <= euclid * 1.0275)
        found = fronts.calibrate_plan(case.job)
        for item in found.results:
            self.assertLessEqual(abs(item.reached - item.target), CRITERIA * 100000.0)
        self.assertGreater(found.result("f1", "a4").position_m, found.result("f1", "a1").position_m)

    def test_the_azimuth_is_not_needed_by_distance(self) -> None:
        """RF-022-10: un frente por distancia no necesita azimut (``None`` no es un rechazo)."""
        calibrate.KernelEvaluator(by_distance(azimuth=None).job, "f1")

    def test_a_disconnected_part_of_the_domain_is_never_reached(self) -> None:
        """RF-022-10, A9 bis: la parte del dominio a la que el camino no llega (un hueco de la fase entre dos mitades) nunca se excava y no entra en lo alcanzable; su área se da
        (``unreachable_m2``); un objetivo mayor que lo alcanzable agota el dominio (por azimut sí llegaría)."""
        west, east = case_data.rect_phase("W", 10.0, 60.0, 10.0, 110.0), case_data.rect_phase("E", 70.0, 110.0, 10.0, 110.0)
        spec = case_data.FrontSpec("f1", (west, east), 100.0, "distance", None, None, 10.25)
        case = case_data.make_multi_case([spec], years=(1.0,), production=800000.0, tolerance_pct=0.5)
        evaluator = calibrate.KernelEvaluator(case.job, "f1")
        self.assertAlmostEqual(evaluator.unreachable_m2, 40.0 * 100.0, delta=1e-9)
        for _ in evaluator.settle_steps(evaluator.upper_m):
            pass
        rows, cols = evaluator.window
        beyond = case_data.inside_rect(70.0, 110.0, 10.0, 110.0)[rows, cols]
        self.assertTrue((evaluator.excavation[beyond] == case_data.GROUND).all())
        with self.assertRaises(ResError) as caught:
            fronts.calibrate_plan(case.job)
        self.assertEqual(caught.exception.code, "res.advance_domain_exhausted")
        self.assertAlmostEqual(caught.exception.values["reachable"], case_data.reachable_tonnes(length_m=50.0), delta=1e-6)
        by_azimuth_case = case_data.make_multi_case([case_data.FrontSpec("f1", (west, east), 100.0, "azimuth", 90.0, None, 10.25)], years=(1.0,), production=800000.0)
        self.assertEqual(fronts.calibrate_plan(by_azimuth_case.job).result("f1", "a1").target, 800000.0)

    def test_a_start_outside_the_domain_is_rejected(self) -> None:
        """RF-022-10: un arranque que no toca el dominio se rechaza (``res.advance_start_missing`` con el frente), sin calcular."""
        with self.assertRaises(ResError) as caught:
            calibrate.KernelEvaluator(by_distance(start=((115.25, 60.0), (115.25, 90.0))).job, "f1")
        self.assertEqual(caught.exception.code, "res.advance_start_missing")
        self.assertIn("F1", caught.exception.text)
        self.assertNotIn("res.plan", caught.exception.text, "ninguna clave interna en el texto (T68, UI-08)")
        self.assertIn("Planificación ▸ Plan de avances… ▸ Frentes ▸ Editar…", caught.exception.text, "y dónde elegir otra capa de arranque")

    def test_preparing_by_steps_gives_the_evaluator_and_closing_leaves_nothing(self) -> None:
        """RF-022-10: ``prepare_steps`` da los pasos de la preparación (la distancia por el recinto, cancelable): el último lleva el evaluador, igual que crearlo de una vez; cada
        paso ≤ 0,15 s."""
        job = by_distance().job
        steps = calibrate.KernelEvaluator.prepare_steps(job, "f1", budget_s=1e-9)
        next(steps)
        steps.close()
        kept: list[Any] = []

        def measure() -> float:
            longest, last = 0.0, None
            steps = calibrate.KernelEvaluator.prepare_steps(job, "f1")
            while True:
                begin = time.perf_counter()
                try:
                    last = next(steps)
                except StopIteration:
                    break
                longest = max(longest, time.perf_counter() - begin)
            kept[:] = [last]
            return longest

        self.assertLess(least_of(measure, 0.15, max_attempts=5), 0.15)  # el techo no cambia: con carga ajena a ratos se mide otra vez
        (last,) = kept
        self.assertIsInstance(last.result, calibrate.KernelEvaluator)
        np.testing.assert_array_equal(last.result.coordinate, calibrate.KernelEvaluator(job, "f1").coordinate)


if __name__ == "__main__":
    unittest.main()
