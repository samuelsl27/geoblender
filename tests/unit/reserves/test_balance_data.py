# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de prueba del balance de tierras (spec 031, T01; plan 031 §7.1; CE-031-03 y CE-031-04; RF-031-09 a 12, 15 y 16).

Recorre la parte del balance de ``tests.support.dump_data`` antes de que la use nadie, con las cuentas **hechas aquí a mano** (números escritos en la prueba, sin
llamar al generador) y la ecuación del balance con datos aleatorios a ≤ 10⁻⁹. Todo es sintético (ningún dato de cliente) y rápido.

Los casos (valores de **prueba**, ninguno es un valor por defecto del producto):

- **CE-031-03** (:func:`dump_data.ce031_03`): dos periodos; dos unidades estériles (u1, K = 1,20; u2, K = 1,35); dos destinos (D1, prioridad 1 y 150.000 m³; D2,
  prioridad 2 y 200.000 m³); excedentes S = (10.000; 0), re-excavación R = (0; 4.000) y lo colocado por otras entidades O = (7.500; 0).
- **CE-031-04** (:func:`dump_data.ce031_04`): tres periodos; una unidad (K = 1,2); D1 (100.000), D2 (60.000) y D3 (200.000, abre en el tercero).
"""

from __future__ import annotations

import math
import unittest

from tests.support import dump_data as dd

HAND = 1e-9


def rel(a: float, b: float) -> float:
    return abs(a - b) / max(abs(b), 1e-300)


def near(test: unittest.TestCase, got: tuple[float, ...], want: tuple[float, ...], delta: float = 1e-6) -> None:
    """Dos tuplas de cifras iguales a ``delta`` m³ (los K de prueba no son exactos en binario)."""
    test.assertEqual(len(got), len(want))
    for a, b in zip(got, want):
        test.assertAlmostEqual(a, b, delta=delta)


class Ce03Test(unittest.TestCase):
    """CE-031-03: los términos, lo colocado y el K máximo admisible, a mano."""

    def test_the_data_as_written(self) -> None:
        case = dd.ce031_03()
        self.assertEqual(case.periods, ("P1", "P2"))
        self.assertEqual([(u.code, u.swell, u.loose) for u in case.units], [("u1", 1.20, False), ("u2", 1.35, False)])
        self.assertEqual(case.units[0].in_situ_m3, (100000.0, 80000.0))
        self.assertEqual(case.units[1].in_situ_m3, (50000.0, 40000.0))
        self.assertEqual([(d.code, d.priority) for d in case.destinations], [("D1", 1), ("D2", 2)])
        self.assertEqual(case.surplus_m3, (10000.0, 0.0))
        self.assertEqual(case.re_excavation_m3, (0.0, 4000.0))
        self.assertEqual(case.other_fills_m3, (7500.0, 0.0))

    def test_terms_placed_and_free_by_hand(self) -> None:
        balance = dd.hand_place(dd.ce031_03())
        p1, p2 = balance.periods
        # P1: 100.000 × 1,20 + 50.000 × 1,35 = 187.500; + S 10.000 + R 0 = 197.500; − O 7.500 = 190.000 a colocar: D1 150.000, D2 40.000
        self.assertAlmostEqual(p1.swollen_m3, 187500.0, delta=HAND * 187500)
        self.assertAlmostEqual(p1.available_m3, 197500.0, delta=HAND * 197500)
        self.assertAlmostEqual(p1.to_place_m3, 190000.0, delta=HAND * 190000)
        near(self, p1.placed_m3, (150000.0, 40000.0))
        self.assertAlmostEqual(p1.carry_m3, 0.0, delta=1e-6)
        near(self, p1.free_end_m3, (0.0, 160000.0))
        # P2: 80.000 × 1,20 + 40.000 × 1,35 = 150.000; + 0 + R 4.000 = 154.000; O 0: D1 lleno, D2 recibe 154.000 de sus 160.000 libres
        self.assertAlmostEqual(p2.swollen_m3, 150000.0, delta=HAND * 150000)
        self.assertAlmostEqual(p2.available_m3, 154000.0, delta=HAND * 154000)
        near(self, p2.placed_m3, (0.0, 154000.0))
        self.assertAlmostEqual(p2.carry_m3, 0.0, delta=1e-6)
        near(self, p2.free_end_m3, (0.0, 6000.0))
        self.assertAlmostEqual(balance.stranded_m3, 0.0, delta=1e-6)
        self.assertAlmostEqual(balance.shortage_m3, 0.0, delta=1e-6)
        for period in balance.periods:  # la ecuación: Diferencia = Disponible − Colocado, con O dentro de lo colocado
            placed = sum(period.placed_m3) + period.other_m3
            self.assertAlmostEqual(period.difference_m3, period.available_m3 - placed, delta=HAND * period.available_m3)
        self.assertAlmostEqual(balance.periods[0].difference_m3, 0.0, delta=1e-6)

    def test_the_maximum_admissible_k_by_hand(self) -> None:
        case = dd.ce031_03()
        # K = (Cap − sueltas − S − R + O) / V_in con Cap = 350.000 (todo abierto desde P1) y V_in acumulado
        k1 = (350000.0 - 0.0 - 10000.0 - 0.0 + 7500.0) / 150000.0
        k2 = (350000.0 - 0.0 - 10000.0 - 4000.0 + 7500.0) / 270000.0
        self.assertAlmostEqual(k1, 2.3166666666666667, delta=1e-12)
        self.assertAlmostEqual(k2, 1.2722222222222222, delta=1e-12)
        self.assertAlmostEqual(dd.hand_kmax_closed_form(case, 0), k1, delta=1e-9)
        self.assertAlmostEqual(dd.hand_kmax_closed_form(case, 1), k2, delta=1e-9)
        self.assertAlmostEqual(dd.hand_kmax(case, 0), k1, delta=1e-6)
        self.assertAlmostEqual(dd.hand_kmax(case, 1), k2, delta=1e-6)
        # el K vigente medio (1,25) cabe con 6.000 m³ de holgura: 6.000 / 350.000 = 1,714 %
        self.assertLess(1.25, k2)

    def test_a_loose_unit_is_not_swollen(self) -> None:
        case = dd.ce031_03_with_loose()
        loose = [u for u in case.units if u.loose]
        self.assertEqual([u.code for u in loose], ["u3"])
        self.assertEqual(loose[0].swell, None)
        self.assertEqual(loose[0].in_situ_m3, (10000.0, 5000.0))
        p1, p2 = dd.hand_place(case).periods
        self.assertAlmostEqual(p1.swollen_m3, 187500.0, delta=HAND * 187500)
        self.assertAlmostEqual(p1.loose_m3, 10000.0, delta=1e-9)
        self.assertAlmostEqual(p1.available_m3, 207500.0, delta=HAND * 207500)  # 187.500 + 10.000 sueltos + S 10.000
        self.assertAlmostEqual(p2.available_m3, 159000.0, delta=HAND * 159000)  # 150.000 + 5.000 + R 4.000
        # K máximo: las sueltas se restan de la capacidad y no se multiplican: (350.000 − 15.000 − 10.000 − 4.000 + 7.500) / 270.000
        k2 = (350000.0 - 15000.0 - 10000.0 - 4000.0 + 7500.0) / 270000.0
        self.assertAlmostEqual(dd.hand_kmax_closed_form(case, 1), k2, delta=1e-9)
        self.assertAlmostEqual(dd.hand_kmax(case, 1), k2, delta=1e-6)

    def test_a_destination_that_closes_early_strands_capacity_and_changes_k(self) -> None:
        case = dd.ce031_03_closed_d1()
        self.assertEqual([(d.code, d.opens, d.closes) for d in case.destinations], [("D1", 0, 0), ("D2", 0, 1)])
        self.assertEqual([max(d.capacity_m3) for d in case.destinations], [300000.0, 200000.0])
        balance = dd.hand_place(case)
        p1, p2 = balance.periods
        near(self, p1.placed_m3, (190000.0, 0.0))  # prioridad 1 lo recibe todo
        near(self, p2.placed_m3, (0.0, 154000.0))
        self.assertAlmostEqual(balance.stranded_m3, 110000.0, delta=1e-6)  # lo que le queda a D1 (300.000 − 190.000) al cerrar sin usar
        # K máximo hasta P2: P2 solo cuenta con D2 (200.000): 120.000·K + 4.000 ≤ 200.000, K ≤ 196.000 / 120.000; sin el cierre saldría 1,8278
        k2 = 196000.0 / 120000.0
        self.assertAlmostEqual(k2, 1.6333333333333333, delta=1e-12)
        self.assertAlmostEqual(dd.hand_kmax(case, 1), k2, delta=1e-6)
        open_all = (500000.0 - 10000.0 - 4000.0 + 7500.0) / 270000.0
        self.assertAlmostEqual(dd.hand_kmax_closed_form(case, 1), open_all, delta=1e-9)
        self.assertGreater(abs(open_all - k2), 0.1, "la forma cerrada no vale con un destino cerrado")

    def test_a_unit_without_k_is_named(self) -> None:
        case = dd.ce031_03_without_k()
        self.assertEqual(dd.hand_missing_k(case), ("u2",))
        with self.assertRaises(ValueError) as caught:
            dd.hand_place(case)
        self.assertIn("u2", str(caught.exception))
        self.assertEqual(dd.hand_missing_k(dd.ce031_03()), ())


class Ce04Test(unittest.TestCase):
    """CE-031-04: tres periodos en los que el segundo no cabe: el déficit acumulado exacto, y el siguiente sí cabe."""

    def test_the_second_period_does_not_fit(self) -> None:
        case = dd.ce031_04()
        self.assertEqual(case.periods, ("P1", "P2", "P3"))
        self.assertEqual([(d.code, d.priority, d.opens) for d in case.destinations], [("D1", 1, 0), ("D2", 2, 0), ("D3", 3, 2)])
        balance = dd.hand_place(case)
        p1, p2, p3 = balance.periods
        # P1: 50.000 × 1,2 = 60.000 a D1 (le quedan 40.000)
        self.assertAlmostEqual(p1.to_place_m3, 60000.0, delta=HAND * 60000)
        near(self, p1.placed_m3, (60000.0, 0.0, 0.0))
        self.assertAlmostEqual(p1.carry_m3, 0.0, delta=1e-6)
        # P2: 100.000 × 1,2 = 120.000: D1 40.000 y D2 60.000; sobran 20.000, el déficit acumulado exacto; D1 y D2 llenos
        self.assertAlmostEqual(p2.to_place_m3, 120000.0, delta=HAND * 120000)
        near(self, p2.placed_m3, (40000.0, 60000.0, 0.0))
        self.assertAlmostEqual(p2.carry_m3, 20000.0, delta=1e-6)
        near(self, p2.free_end_m3[:2], (0.0, 0.0))
        self.assertEqual(p2.full_destinations, ("D1", "D2"))
        # P3: 30.000 × 1,2 = 36.000 más el arrastre 20.000 = 56.000, a D3 (que abre): sí cabe
        self.assertAlmostEqual(p3.to_place_m3, 56000.0, delta=HAND * 56000)
        near(self, p3.placed_m3, (0.0, 0.0, 56000.0))
        self.assertAlmostEqual(p3.carry_m3, 0.0, delta=1e-6)
        self.assertAlmostEqual(p3.free_end_m3[2], 144000.0, delta=1e-6)
        near(self, tuple(p.carry_m3 for p in balance.periods), (0.0, 20000.0, 0.0))

    def test_the_warning_period_is_the_first_with_carry(self) -> None:
        balance = dd.hand_place(dd.ce031_04())
        self.assertEqual(dd.hand_first_deficit_period(balance), 1)
        self.assertIsNone(dd.hand_first_deficit_period(dd.hand_place(dd.ce031_03())))

    def test_the_literal_comparison_and_the_maximum_k(self) -> None:
        case = dd.ce031_04()
        # sin cierres anticipados el déficit coincide con la comparación literal de RF-031-16: el estéril esponjado acumulado menos la capacidad abierta
        self.assertAlmostEqual(dd.hand_literal_deficit(case, 0), 0.0, delta=1e-9)
        self.assertAlmostEqual(dd.hand_literal_deficit(case, 1), (60000.0 + 120000.0) - (100000.0 + 60000.0), delta=1e-6)
        self.assertAlmostEqual(dd.hand_literal_deficit(case, 2), 0.0, delta=1e-9)
        balance = dd.hand_place(case)
        for index in range(3):
            self.assertAlmostEqual(dd.hand_literal_deficit(case, index), balance.periods[index].carry_m3, delta=1e-6)
        k2 = 160000.0 / 150000.0  # P2: 100.000 + 60.000 de capacidad abierta entre 150.000 m³ de estéril in situ acumulado: sale por debajo de 1,2
        k3 = 360000.0 / 180000.0
        self.assertAlmostEqual(dd.hand_kmax_closed_form(case, 1), k2, delta=1e-9)
        self.assertAlmostEqual(dd.hand_kmax_closed_form(case, 2), k3, delta=1e-9)
        self.assertAlmostEqual(dd.hand_kmax(case, 1), k2, delta=1e-6)
        self.assertAlmostEqual(dd.hand_kmax(case, 2), k3, delta=1e-6)
        self.assertLess(k2, 1.2)
        self.assertAlmostEqual(k3, 2.0, delta=1e-12)


class RandomEquationTest(unittest.TestCase):
    """RF-031-09 y 10: la ecuación del balance con datos aleatorios, a ≤ 10⁻⁹ relativo, y que nunca se coloca más de la capacidad."""

    def test_the_equation_holds_with_random_data(self) -> None:
        for seed in range(40):
            case = dd.random_case(seed, units=5, periods=8, destinations=4)
            balance = dd.hand_place(case)
            carry = 0.0
            total_available = math.fsum(p.available_m3 for p in balance.periods)
            self.assertGreater(total_available, 0.0)
            for index, period in enumerate(balance.periods):
                placed = math.fsum(period.placed_m3)
                self.assertLessEqual(rel(period.difference_m3, period.available_m3 - placed - period.other_m3), 1e-9)
                # lo que entra es lo que se coloca más lo que se arrastra más lo que falta
                lhs = period.available_m3 + carry
                rhs = placed + period.other_m3 + period.carry_m3 - period.shortage_m3
                self.assertLessEqual(abs(lhs - rhs), 1e-9 * max(lhs, 1.0), f"semilla {seed} periodo {index}")
                carry = period.carry_m3
            for d_index, destination in enumerate(case.destinations):
                placed_in = math.fsum(p.placed_m3[d_index] for p in balance.periods)
                self.assertLessEqual(placed_in, max(destination.capacity_m3) + 1e-6, "nunca más de la capacidad")

    def test_random_cases_are_deterministic_and_vary_with_the_seed(self) -> None:
        a, b = dd.random_case(7, 5, 8, 4), dd.random_case(7, 5, 8, 4)
        self.assertEqual(dd.balance_fingerprint(a), dd.balance_fingerprint(b))
        self.assertNotEqual(dd.balance_fingerprint(a), dd.balance_fingerprint(dd.random_case(8, 5, 8, 4)))
        self.assertEqual((len(a.units), len(a.periods), len(a.destinations)), (5, 8, 4))
        self.assertEqual(sorted(d.priority for d in a.destinations), [1, 2, 3, 4])
        self.assertTrue(any(u.loose for seed in range(20) for u in dd.random_case(seed, 10, 8, 4).units), "alguna unidad suelta entre las aleatorias")

    def test_the_closed_form_matches_the_bisection_without_closures(self) -> None:
        for seed in range(15):
            case = dd.random_case(seed, units=4, periods=6, destinations=3, closures=False)
            for index in range(len(case.periods)):
                closed, bisected = dd.hand_kmax_closed_form(case, index), dd.hand_kmax(case, index)
                if closed < 0.0:  # ni con K = 0 cabe (aún no se ha abierto ningún destino): la bisección lo dice con nan
                    self.assertTrue(math.isnan(bisected), f"semilla {seed} periodo {index}")
                else:
                    self.assertLess(abs(bisected - closed), 1e-6, f"semilla {seed} periodo {index}")


class ScaleCaseTest(unittest.TestCase):
    """RNF-031-03: 10 destinos × 20 periodos × 10 unidades, para la T33."""

    def test_the_scale_case(self) -> None:
        case = dd.scale_balance_case()
        self.assertEqual((len(case.destinations), len(case.periods), len(case.units)), (10, 20, 10))
        self.assertTrue(all(len(u.in_situ_m3) == 20 for u in case.units))
        self.assertTrue(all(len(d.capacity_m3) == 20 for d in case.destinations))
        self.assertEqual(sorted(d.priority for d in case.destinations), list(range(1, 11)))
        self.assertEqual(dd.balance_fingerprint(case), dd.balance_fingerprint(dd.scale_balance_case()))
        balance = dd.hand_place(case)
        self.assertEqual(len(balance.periods), 20)
        self.assertGreater(math.fsum(p.available_m3 for p in balance.periods), 0.0)


if __name__ == "__main__":
    unittest.main()
