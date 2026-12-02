# SPDX-License-Identifier: GPL-3.0-or-later
"""CE-022-03: la calibración de un frente por azimut en una capa horizontal homogénea contra el cálculo a mano (spec 022, T14; RF-022-11,
RF-022-12; plan 022 A8, A9, §7.1).

Un yacimiento sintético en capa horizontal homogénea (el suelo a 1.100 m, la final a 1.020 m, ocho unidades de 10 m con las densidades de
``tests.support.plan_data``, seis útiles), un dominio de 100 × 100 m en UTM (celdas de 0,5 m), el frente por azimut 90° con el perfil
9/3,5/75/60 (ancla 1.004 m; cota de referencia 1.103 m) y cuatro periodos de un año a 100.000 t/año (objetivos acumulados 100.000, 200.000,
300.000 y 400.000 t). **La cuenta a mano no usa el código que se prueba**: la escalera es ``plan_data.stair_by_hand`` (cara primero, la berma
de 5 m a la cota de ancla, la cresta del banco más alto en ``u = 0``), la profundidad ``depth_by_hand``, las toneladas por m² de cada
profundidad se suman unidad a unidad (las de arriba se cortan enteras antes que las de abajo) y se integran a lo largo del azimut con una
cuadratura de 1 cm; la posición a mano es la raíz de ``ancho × integral = objetivo``.

- Cada periodo cae dentro de la tolerancia de calibración (0,5 % del objetivo del periodo) y **la posición es la del cálculo a mano**: con la
  tolerancia a 0,01 %, a ≤ 0,01 m (la cuadratura de la malla de 0,5 m frente a la integral continua; medido: ≤ 0,002 m en los cuatro periodos).
- Lo alcanzado que da el código es lo que da el cálculo a mano en esa posición (≤ 0,15 %).
- En m³ (la integración exacta de ``plan_data``), la posición coincide a ≤ 0,01 m (medido: ≤ 0,002 m).
- Lo alcanzable es la columna entera bajo el dominio: 1.455.000 t a mano.
- **Con dos frentes al 50/50 (T15)** en dos dominios de 50 × 100 m, cada uno su mitad: 50.000 t por periodo, y la posición de cada uno es la del cálculo a mano de su ancho
  (la de un frente de 100 m con 100.000 t por periodo: V crece con el ancho); con un ancho de 30 m y otro de 70 m, cada uno la suya.
"""

from __future__ import annotations

import unittest

from tests.support import advance_case as case_data
from tests.support.package import import_geoblender

calibrate = import_geoblender("reserves.advance_calibrate")
fronts = import_geoblender("reserves.advance_fronts")

TARGETS = (100000.0, 200000.0, 300000.0, 400000.0)


class FlatLayerCalibrationTest(unittest.TestCase):
    """CE-022-03: cuatro periodos proporcionales al tiempo con un frente por azimut en una capa horizontal."""

    def test_the_reachable_amount_is_the_whole_column(self) -> None:
        """A9: ``V(d_máx)`` = 100 × 100 m² × 10 m × Σ(densidades útiles) = 1.455.000 t."""
        case = case_data.make_case()
        found = calibrate.solve_front(case.job, "f1", case.targets)
        self.assertEqual(case_data.reachable_tonnes(), 1455000.0)
        self.assertAlmostEqual(found.reachable, 1455000.0, delta=1e-9 * 1455000.0)

    def test_each_period_is_within_the_tolerance_and_at_the_hand_position(self) -> None:
        """RF-022-12: con la tolerancia a 0,01 % (10 t por periodo) la posición de cada periodo es la del cálculo a mano a ≤ 0,01 m y lo
        alcanzable en esa posición, a mano, difiere del objetivo ≤ 0,15 %; con 0,5 % (por defecto), cada periodo cae dentro de ella."""
        tight = case_data.make_case(tolerance_pct=0.01)
        found = calibrate.solve_front(tight.job, "f1", tight.targets)
        for item, target in zip(found.results, TARGETS):
            with self.subTest(period=item.period, tolerance="0,01 %"):
                self.assertEqual(item.target, target)
                self.assertLessEqual(abs(item.reached - target), 0.0001 * 100000.0)
                hand = case_data.hand_position(target)
                self.assertAlmostEqual(item.position_m, hand, delta=0.01)
                at_position = case_data.WIDTH_M * case_data.hand_tonnes_per_width(item.position_m)
                self.assertAlmostEqual(at_position, target, delta=0.0015 * 100000.0)
        default = case_data.make_case()
        found = calibrate.solve_front(default.job, "f1", default.targets)
        for item, target in zip(found.results, TARGETS):
            with self.subTest(period=item.period, tolerance="0,5 %"):
                self.assertLessEqual(abs(item.reached - target), 0.005 * 100000.0)
                self.assertLessEqual(abs(item.diff_pct), 0.5)
                at_position = case_data.WIDTH_M * case_data.hand_tonnes_per_width(item.position_m)
                self.assertAlmostEqual(at_position, item.reached, delta=0.0015 * 100000.0)
                self.assertAlmostEqual(item.position_m, case_data.hand_position(target), delta=0.5)

    def test_the_cubic_metres_match_the_exact_integration(self) -> None:
        """RF-022-11, RF-022-12: calibrado en m³ (10.000 m³/año), la posición coincide con la integración exacta de ``plan_data`` a ≤ 0,01 m."""
        case = case_data.make_case(magnitude="m3", production=10000.0, column=False, density=False, tolerance_pct=0.01)
        found = calibrate.solve_front(case.job, "f1", case.targets)
        for item in found.results:
            with self.subTest(period=item.period):
                self.assertAlmostEqual(item.position_m, case_data.hand_position_m3(item.target), delta=0.01)
                self.assertLessEqual(abs(item.reached - item.target), 0.0001 * item.period_target)


class TwoFrontsCalibrationTest(unittest.TestCase):
    """CE-022-03: dos frentes al 50/50 con dominios disjuntos; cada uno, su mitad (RF-022-10, 12)."""

    def case(self, split: float) -> object:
        south = case_data.rect_phase("S", 10.0, 110.0, 10.0, split)
        north = case_data.rect_phase("N", 10.0, 110.0, split, 110.0)
        return case_data.make_multi_case([case_data.FrontSpec("f1", (south,), 50.0), case_data.FrontSpec("f2", (north,), 50.0)], tolerance_pct=0.01)

    def test_each_front_reaches_half_the_target_at_the_hand_position_of_its_width(self) -> None:
        """Dos dominios de 50 m de ancho: 50.000 t por periodo cada uno (acumulado 50.000 × k) y la posición del cálculo a mano de 50 m de ancho (a ≤ 0,01 m); con 30 y 70 m,
        la de cada ancho. Entre los dos suman el objetivo del plan (100.000 t por periodo)."""
        for split, widths in ((60.0, (50.0, 50.0)), (40.0, (30.0, 70.0))):
            found = fronts.calibrate_plan(self.case(split).job)
            for code, width in zip(("f1", "f2"), widths):
                for number, period in enumerate(("a1", "a2", "a3", "a4"), start=1):
                    with self.subTest(split=split, front=code, period=period):
                        item = found.result(code, period)
                        self.assertEqual((item.target, item.period_target), (50000.0 * number, 50000.0))
                        self.assertLessEqual(abs(item.reached - item.target), 0.0001 * 50000.0)
                        self.assertAlmostEqual(item.position_m, case_data.hand_position(item.target, width_m=width), delta=0.01)
            for number, period in enumerate(("a1", "a2", "a3", "a4"), start=1):
                with self.subTest(split=split, total=period):
                    total = found.result("f1", period).reached + found.result("f2", period).reached
                    self.assertAlmostEqual(total, 100000.0 * number, delta=2 * 0.0001 * 50000.0)


if __name__ == "__main__":
    unittest.main()
