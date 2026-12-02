# SPDX-License-Identifier: GPL-3.0-or-later
"""CE-031-03 y CE-031-04: el balance de tierras de referencia, a mano (spec 031, T14 y T15; HU-031-2, HU-031-3; RF-031-09, 11, 12, 15, 16, 19; plan 031 §5.4 A8 a A11, §7.1; constitución, principio 2).

Dos periodos; dos unidades estériles con K distintos (u1, K = 1,20; u2, K = 1,35) y dos destinos con prioridad (D1, 1, 150.000 m³; D2, 2, 200.000 m³); excedentes S = (10.000; 0), re-excavación
R = (0; 4.000) y lo que coloca otra entidad O = (7.500; 0). **Los números de esta prueba son los del cálculo a mano de la spec y no salen de ningún código**:

- P1: 100.000 · 1,20 + 50.000 · 1,35 = 187.500 esponjado; + S = 197.500 disponible; − O = 190.000 a colocar: D1 150.000 y D2 40.000 (le quedan 160.000 libres); P2: 80.000 · 1,20 + 40.000 · 1,35 =
  150.000; + R = 154.000: D1 está lleno y D2 recibe los 154.000 (le quedan 6.000). La diferencia (disponible − colocado − O) es 0 y la ecuación cuadra a ≤ 10⁻⁹ relativo.
- **K máximo** (el mayor K común de todo lo estéril in situ hasta el periodo con el que el arrastre es 0): ``K = (Cap − sueltas − S − R + O)/V_in``: P1 (350.000 − 10.000 + 7.500)/150.000 = 2,316667;
  P2 (350.000 − 10.000 − 4.000 + 7.500)/270.000 = 1,272222, a ≤ 10⁻⁶ de K; con una unidad **suelta** (10.000 y 5.000 m³: no se esponja) y con D1 (300.000) **cerrado** tras P1 (en P2 solo cuenta
  D2: (200.000 − 4.000)/120.000 = 1,633333 y no los 1,8278 de la forma cerrada con los dos destinos); con el K máximo aplicado a todas las unidades el estéril **cabe justo** (sin déficit y sin holgura).

**CE-031-04 (T15)**: tres periodos, una unidad (K = 1,2; 50.000 · 100.000 · 30.000 m³ in situ), D1 (prioridad 1, 100.000 m³) y D2 (2, 60.000) abiertos desde P1 y D3 (3, 200.000) que abre en P3; sin S, R ni O.

- P1: 60.000 esponjados, todos a D1 (le quedan 40.000; D2 libre, 60.000). P2: 120.000 esponjados: D1 40.000 y D2 60.000; **sobran 20.000, el déficit acumulado**, con D1 y D2 llenos; el K máximo del periodo
  es 160.000/(150.000) = 1,0667 (menor que el K vigente, 1,2). **El aviso sale en P2**, no al final. P3: 36.000 + 20.000 de arrastre = 56.000 a D3, que abre: el arrastre vuelve a 0 (el acumulado lo dice) y
  le quedan 144.000; el K máximo del periodo, 360.000/180.000 = 2.
"""

from __future__ import annotations

import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.reserves import test_balance_place as bp

place_module = import_geoblender("reserves.balance_place")
terms_module = import_geoblender("reserves.balance_terms")

REL = 1e-9
K_TOLERANCE = 1e-6

KMAX_P1 = 347500.0 / 150000.0
KMAX_P2 = 343500.0 / 270000.0
KMAX_P2_WITH_D1_CLOSED = 196000.0 / 120000.0
KMAX_P2_WITH_LOOSE = (350000.0 - 15000.0 - 10000.0 - 4000.0 + 7500.0) / 270000.0


def close(test: unittest.TestCase, found: float, expected: float, rel: float = REL) -> None:
    test.assertLessEqual(abs(found - expected), rel * max(abs(expected), 1.0), f"{found!r} no es {expected!r}")


def kmax_of(case: Any, period: str, k: float | None = None) -> Any:
    return place_module.max_admissible_k(bp.terms_of(case, k), bp.capacities_of(case), bp.openings_of(case), period)


class Ce031ThreeTest(unittest.TestCase):
    """CE-031-03: los términos, lo colocado y el K máximo admisible, iguales al cálculo a mano."""

    def setUp(self) -> None:
        self.case = dd.ce031_03()
        self.terms = bp.terms_of(self.case)
        self.placed = bp.run(self.case)

    def test_the_terms_of_the_balance_are_the_hand_terms(self) -> None:
        """RF-031-09: 187.500 esponjado + 10.000 = 197.500 (P1) y 150.000 + 4.000 = 154.000 (P2); O = 7.500 y 0."""
        p1, p2 = self.terms.periods
        for found, expected in ((p1.swollen_m3, 187500.0), (p1.available_m3, 197500.0), (p1.other_fill_m3, 7500.0), (p2.swollen_m3, 150000.0), (p2.available_m3, 154000.0), (p2.other_fill_m3, 0.0)):
            close(self, found, expected)
        self.assertEqual([(unit.unit, unit.k) for unit in p1.units], [("u1", 1.2), ("u2", 1.35)])

    def test_what_is_placed_in_each_destination_is_the_hand_placement(self) -> None:
        """RF-031-11: P1 190.000 a colocar (D1 150.000, D2 40.000; libre al final 0 y 160.000); P2 154.000 (D1 0; D2 154.000; libre 0 y 6.000); sin arrastre."""
        p1, p2 = (self.placed.period(name) for name in ("P1", "P2"))
        close(self, p1.to_place_m3, 190000.0)
        close(self, p2.to_place_m3, 154000.0)
        for period, placed, free in ((p1, (150000.0, 40000.0), (0.0, 160000.0)), (p2, (0.0, 154000.0), (0.0, 6000.0))):
            for item, expected_placed, expected_free in zip(period.dumps, placed, free, strict=True):
                close(self, item.placed_m3, expected_placed)
                close(self, item.free_after_m3, expected_free)
            self.assertEqual((period.carry_out_m3, period.missing_m3), (0.0, 0.0))
        self.assertEqual(self.placed.stranded, ())

    def test_the_equation_closes_to_1e_9_relative(self) -> None:
        """RF-031-09: ``disponible − colocado − O`` es 0 en los dos periodos y la ecuación de los términos cuadra con la colocación."""
        for term, available, placed, other in ((self.terms.periods[0], 197500.0, 190000.0, 7500.0), (self.terms.periods[1], 154000.0, 154000.0, 0.0)):
            close(self, available - placed - other, 0.0)
            period = self.placed.period(term.period)
            residual = terms_module.equation_residual(term, period.placed_m3, period.carry_in_m3, period.carry_out_m3, period.missing_m3)
            self.assertLessEqual(abs(residual), REL * available)

    def test_the_maximum_k_of_each_period_is_the_hand_closed_form(self) -> None:
        """RF-031-12: 347.500/150.000 = 2,316667 (P1) y 343.500/270.000 = 1,272222 (P2), a ≤ 10⁻⁶ de K."""
        p1, p2 = kmax_of(self.case, "P1"), kmax_of(self.case, "P2")
        self.assertLessEqual(abs(p1.kmax - KMAX_P1), K_TOLERANCE)
        self.assertLessEqual(abs(p2.kmax - KMAX_P2), K_TOLERANCE)
        self.assertFalse(p1.below_one or p2.below_one)

    def test_the_slack_with_the_k_in_force_is_the_hand_slack(self) -> None:
        """RF-031-12: con los K vigentes caben con 160.000 m³ de holgura en P1 (45,714 % de los 350.000) y 6.000 en P2 (1,714 %); sin déficit."""
        p1, p2 = kmax_of(self.case, "P1"), kmax_of(self.case, "P2")
        close(self, p1.slack_m3, 160000.0)
        close(self, p2.slack_m3, 6000.0)
        close(self, p1.slack_pct, 100.0 * 160000.0 / 350000.0)
        close(self, p2.slack_pct, 100.0 * 6000.0 / 350000.0)
        self.assertEqual((p1.deficit_m3, p2.deficit_m3), (0.0, 0.0))

    def test_with_the_maximum_k_everywhere_the_waste_fits_exactly(self) -> None:
        """«Cabe justo»: con el K máximo de P2 en todas las unidades no suelta el déficit es 0 y la holgura, ≤ 10⁻³ m³ (la resolución del K)."""
        found = kmax_of(self.case, "P2", kmax_of(self.case, "P2").kmax)
        self.assertEqual(found.deficit_m3, 0.0)
        self.assertLessEqual(found.slack_m3, 1e-3)

    def test_with_a_loose_unit_the_loose_volume_is_taken_from_the_capacity(self) -> None:
        """Una unidad suelta (10.000 y 5.000 m³) no se esponja y cuenta tal cual: P2, (350.000 − 15.000 − 10.000 − 4.000 + 7.500)/270.000."""
        found = kmax_of(dd.ce031_03_with_loose(), "P2")
        self.assertLessEqual(abs(found.kmax - KMAX_P2_WITH_LOOSE), K_TOLERANCE)

    def test_with_a_closed_destination_the_closed_form_does_not_hold(self) -> None:
        """D1 (300.000) cerrado tras P1: en P2 solo cuenta D2, (200.000 − 4.000)/120.000 = 1,633333 (y no los 1,8278 de la forma cerrada con los dos destinos); P1 usa los dos: 497.500/150.000."""
        case = dd.ce031_03_closed_d1()
        self.assertLessEqual(abs(kmax_of(case, "P2").kmax - KMAX_P2_WITH_D1_CLOSED), K_TOLERANCE)
        self.assertLessEqual(abs(kmax_of(case, "P1").kmax - 497500.0 / 150000.0), K_TOLERANCE)
        self.assertLess(KMAX_P2_WITH_D1_CLOSED, 1.8278 - 0.1)
        found = bp.run(case)
        close(self, found.stranded_m3, 110000.0)


class Ce031FourTest(unittest.TestCase):
    """CE-031-04: tres periodos, el segundo no cabe: el aviso sale en el segundo, con el déficit acumulado exacto (los números son los del cálculo a mano)."""

    def setUp(self) -> None:
        case = dd.ce031_04()
        self.table = place_module.balance(bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case), period_names={"P1": "Periodo 1", "P2": "Periodo 2", "P3": "Periodo 3"})

    def test_the_warning_is_in_the_second_period_with_the_exact_accumulated_deficit(self) -> None:
        """RF-031-16: un solo aviso, en P2, con 20.000 m³ de déficit acumulado, D1 y D2 llenos y el K máximo 160.000/150.000 de ese periodo."""
        warnings = [item for item in self.table.findings if item.code == "res.balance_deficit"]
        self.assertEqual([item.period for item in warnings], ["P2"])
        close(self, warnings[0].value, 20000.0)
        self.assertEqual((warnings[0].values["period"], warnings[0].values["dumps"]), ("Periodo 2", "D1, D2"))
        self.assertLessEqual(abs(warnings[0].values["kmax"] - 160000.0 / 150000.0), K_TOLERANCE)

    def test_the_accumulated_deficit_of_each_period_is_the_hand_one(self) -> None:
        """RF-031-15: 0 en P1, 20.000 en P2 (esponjado acumulado 180.000 − capacidad de los dos destinos abiertos 160.000) y 0 en P3 (216.000 − 360.000: lo absorbe D3)."""
        for code, deficit in (("P1", 0.0), ("P2", 20000.0), ("P3", 0.0)):
            self.assertEqual(self.table.row(code, cumulative=True).deficit_m3, deficit)

    def test_the_period_rows_are_the_hand_rows(self) -> None:
        """Esponjado 60.000 · 120.000 · 36.000; colocado 60.000 · 100.000 · 56.000; capacidad libre al final 100.000 · 0 · 144.000; K máximo 3,2 · 1,0667 · 2."""
        for code, swollen, placed, free, kmax in (("P1", 60000.0, 60000.0, 100000.0, 3.2), ("P2", 120000.0, 100000.0, 0.0, 160000.0 / 150000.0), ("P3", 36000.0, 56000.0, 144000.0, 2.0)):
            row = self.table.row(code)
            close(self, row.swollen_m3, swollen)
            close(self, row.placed_m3, placed)
            close(self, row.free_m3, free)
            self.assertLessEqual(abs(row.kmax - kmax), K_TOLERANCE)


if __name__ == "__main__":
    unittest.main()
