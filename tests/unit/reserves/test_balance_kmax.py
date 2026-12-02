# SPDX-License-Identifier: GPL-3.0-or-later
"""El K máximo admisible (spec 031, T14; HU-031-2; RF-031-12, 19; CE-031-03; RNF-031-03; plan 031 §5.4 A10, H-4, H-6, S-3; ADR-0035).

``reserves.balance_place.max_admissible_k`` da, hasta un periodo ``p``, **el mayor multiplicador común de todo lo estéril in situ hasta ``p``** (lo suelto no se esponja, H-4) con el que el arrastre
hasta ``p`` es 0, por bisección sobre la colocación con arrastre de A9; con el K vigente da además el déficit o la holgura (m³ y % de la capacidad). Las cuentas son a mano con los casos de
``tests.support.dump_data``: la forma cerrada ``K = (Cap − sueltas − S − R + O)/V_in`` (sin destinos cerrados), la bisección sobre ``hand_place`` (con ellos) y los números de la docstring de cada caso.

- CE-031-03: K máximo 347.500/150.000 en P1 y 343.500/270.000 en P2, a ≤ 10⁻⁶; con D1 cerrado tras P1, 196.000/120.000 (y no la forma cerrada, 1,8278);
- sin destinos cerrados coincide con la forma cerrada; con ellos, con la bisección a mano; también con 40 casos aleatorios;
- con el K máximo cabe justo (arrastre 0) y con un poco más no cabe; el déficit con el K vigente es ``(K − K_max)·V_in`` sin cierres;
- puede salir menor que 1 y se dice (``res.balance_kmax_below_one``), sin recortar; sin esponjado que mover o sin que quepa ni con K = 0 no hay K máximo;
- balance de 10 destinos × 20 periodos y el K máximo de todos los periodos, ≤ 2 s (RNF-031-03).
"""

from __future__ import annotations

import dataclasses
import math
import time
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.reserves import test_balance_export as ex
from tests.unit.reserves import test_balance_place as bp
from tests.unit.reserves import test_balance_prepare as prep

balance_export = import_geoblender("reserves.balance_export")
place_module = import_geoblender("reserves.balance_place")
model = import_geoblender("reserves.balance_model")
messages = import_geoblender("reserves.messages")

K_TOLERANCE = 1e-6
REL = 1e-9


def kmax_of(case: Any, period: int | None = None, k: float | None = None) -> Any:
    """El K máximo de un caso de ``dump_data`` hasta el periodo de índice ``period`` (el último si no se da), con los K vigentes del caso (o ``k`` para todos)."""
    name = case.periods[-1 if period is None else period]
    return place_module.max_admissible_k(bp.terms_of(case, k), bp.capacities_of(case), bp.openings_of(case), name)


def with_k(case: Any, k: float) -> Any:
    """Los términos del caso con el K común ``k`` en todas las unidades no sueltas (para comprobar que con el K máximo cabe justo)."""
    return bp.terms_of(case, k)


class Ce031KMaxTest(unittest.TestCase):
    """CE-031-03 (RF-031-12): dos unidades con K distintos (1,20 y 1,35) y dos destinos con prioridad; el K máximo, a mano."""

    def setUp(self) -> None:
        self.case = dd.ce031_03()

    def test_the_maximum_k_of_each_period_is_the_hand_calculation(self) -> None:
        """P1: (350.000 − 10.000 + 7.500)/150.000 = 347.500/150.000 = 2,31667. P2: (350.000 − 10.000 − 4.000 + 7.500)/270.000 = 343.500/270.000 = 1,27222."""
        p1, p2 = (kmax_of(self.case, index) for index in (0, 1))
        self.assertEqual((p1.period, p1.state), ("P1", "bounded"))
        self.assertEqual((p2.period, p2.state), ("P2", "bounded"))
        self.assertLessEqual(abs(p1.kmax - 347500.0 / 150000.0), K_TOLERANCE)
        self.assertLessEqual(abs(p2.kmax - 343500.0 / 270000.0), K_TOLERANCE)

    def test_it_is_the_closed_form_without_closed_destinations(self) -> None:
        for index in range(len(self.case.periods)):
            self.assertLessEqual(abs(kmax_of(self.case, index).kmax - dd.hand_kmax_closed_form(self.case, index)), K_TOLERANCE)

    def test_the_default_period_is_the_last_one(self) -> None:
        self.assertEqual(kmax_of(self.case).period, "P2")
        self.assertEqual(kmax_of(self.case), kmax_of(self.case, 1))

    def test_with_the_maximum_k_the_waste_fits_exactly_and_with_a_little_more_it_does_not(self) -> None:
        """El K máximo es el límite: con él el arrastre hasta el periodo es 0 y con K + 10⁻⁶ ya hay déficit; no hay otro K mayor que quepa."""
        for index, name in enumerate(self.case.periods):
            found = kmax_of(self.case, index)
            fits = place_module.place(with_k(self.case, found.kmax), bp.capacities_of(self.case), bp.openings_of(self.case))
            self.assertLessEqual(fits.period(name).carry_out_m3, 1e-6)
            more = place_module.place(with_k(self.case, found.kmax + 2 * K_TOLERANCE), bp.capacities_of(self.case), bp.openings_of(self.case))
            self.assertGreater(more.period(name).carry_out_m3, 0.0)

    def test_the_slack_with_the_k_in_force_is_in_cubic_metres_and_in_percent_of_the_capacity(self) -> None:
        """Con los K vigentes P1 coloca 190.000 de los 350.000 (D1 lleno, D2 con 160.000 libres: holgura 160.000 = 45,714 %) y P2 deja 6.000 libres (1,714 %); sin déficit."""
        p1, p2 = (kmax_of(self.case, index) for index in (0, 1))
        self.assertEqual((p1.deficit_m3, p2.deficit_m3), (0.0, 0.0))
        self.assertLessEqual(abs(p1.slack_m3 - 160000.0), REL * 160000.0)
        self.assertLessEqual(abs(p2.slack_m3 - 6000.0), REL * 6000.0)
        self.assertEqual((p1.capacity_m3, p2.capacity_m3), (350000.0, 350000.0))
        self.assertLessEqual(abs(p1.slack_pct - 100.0 * 160000.0 / 350000.0), 1e-9)
        self.assertLessEqual(abs(p2.slack_pct - 100.0 * 6000.0 / 350000.0), 1e-9)
        self.assertEqual((p1.deficit_pct, p2.deficit_pct), (0.0, 0.0))

    def test_the_slack_is_the_capacity_minus_what_is_placed(self) -> None:
        """Sin cierres la holgura es la capacidad menos todo lo colocado hasta el periodo: P2 coloca 190.000 + 154.000 = 344.000 de los 350.000 (6.000)."""
        found = kmax_of(self.case, 1)
        placed = 190000.0 + 154000.0
        self.assertLessEqual(abs(found.slack_m3 - (found.capacity_m3 - placed)), REL * found.capacity_m3)

    def test_with_two_loose_units_the_loose_volume_counts_as_it_is(self) -> None:
        """CE-031-03 más una unidad suelta (10.000 y 5.000 m³): la suelta no se esponja y se resta de la capacidad: P2 (350.000 − 15.000 − 10.000 − 4.000 + 7.500)/270.000."""
        case = dd.ce031_03_with_loose()
        found = kmax_of(case, 1)
        self.assertLessEqual(abs(found.kmax - (350000.0 - 15000.0 - 10000.0 - 4000.0 + 7500.0) / 270000.0), K_TOLERANCE)
        self.assertLessEqual(abs(found.kmax - dd.hand_kmax_closed_form(case, 1)), K_TOLERANCE)


class ClosedDestinationTest(unittest.TestCase):
    """H-6: un destino que se cierra deja su capacidad sin usar; el K máximo con él **no** es la forma cerrada."""

    def test_a_closed_destination_gives_the_hand_bisection_and_not_the_closed_form(self) -> None:
        """CE-031-03 con D1 (300.000) abierto solo en P1: en P2 solo cuenta D2: (200.000 − 4.000)/120.000 = 1,63333 y no los 1,8278 de la forma cerrada con los dos destinos."""
        case = dd.ce031_03_closed_d1()
        found = kmax_of(case, 1)
        self.assertLessEqual(abs(found.kmax - 196000.0 / 120000.0), K_TOLERANCE)
        self.assertLessEqual(abs(found.kmax - dd.hand_kmax(case, 1)), K_TOLERANCE)
        self.assertGreater(abs(found.kmax - dd.hand_kmax_closed_form(case, 1)), 0.1)
        self.assertEqual(found.capacity_m3, 200000.0)  # solo D2 está abierto en P2

    def test_the_first_period_uses_both_destinations(self) -> None:
        """P1 (D1 300.000 y D2 200.000 abiertos): (500.000 − 10.000 + 7.500)/150.000 = 3,31667."""
        found = kmax_of(dd.ce031_03_closed_d1(), 0)
        self.assertLessEqual(abs(found.kmax - 497500.0 / 150000.0), K_TOLERANCE)

    def test_with_the_maximum_k_it_fits_exactly(self) -> None:
        case = dd.ce031_03_closed_d1()
        found = kmax_of(case, 1)
        fits = place_module.place(with_k(case, found.kmax), bp.capacities_of(case), bp.openings_of(case))
        self.assertLessEqual(fits.period("P2").carry_out_m3, 1e-6)
        more = place_module.place(with_k(case, found.kmax + 2 * K_TOLERANCE), bp.capacities_of(case), bp.openings_of(case))
        self.assertGreater(more.period("P2").carry_out_m3, 0.0)


class Ce031FourKMaxTest(unittest.TestCase):
    """CE-031-04 (RF-031-12, 16): el K máximo de cada periodo y el déficit con el K vigente, a mano."""

    def setUp(self) -> None:
        self.case = dd.ce031_04()

    def test_each_period_has_its_maximum_k(self) -> None:
        """P1 160.000/50.000 = 3,2; P2 160.000/150.000 = 1,06667 (menor que el 1,2 vigente); P3 360.000/180.000 = 2 (abre D3)."""
        found = [kmax_of(self.case, index) for index in range(3)]
        for item, expected in zip(found, (3.2, 160000.0 / 150000.0, 2.0), strict=True):
            self.assertLessEqual(abs(item.kmax - expected), K_TOLERANCE)

    def test_the_deficit_of_the_second_period_is_the_distance_to_the_maximum_k_times_the_waste(self) -> None:
        """P2 no cabe con K = 1,2: déficit 20.000 = (1,2 − 1,06667)·150.000, el 12,5 % de los 160.000 de capacidad; sin holgura."""
        p2 = kmax_of(self.case, 1)
        self.assertLessEqual(abs(p2.deficit_m3 - 20000.0), REL * 20000.0)
        self.assertLessEqual(abs(p2.deficit_m3 - (1.2 - p2.kmax) * 150000.0), 1e-3)
        self.assertLessEqual(abs(p2.deficit_pct - 12.5), 1e-9)
        self.assertEqual((p2.slack_m3, p2.slack_pct), (0.0, 0.0))
        self.assertLess(p2.kmax, 1.2)

    def test_the_period_that_fits_has_slack_and_the_one_after_the_deficit_is_covered(self) -> None:
        """P1: 60.000 de 160.000: holgura 100.000 (62,5 %); P3 abre D3 y absorbe el déficit: sin déficit y con 144.000 libres de D3 (el arrastre de P2 ya se colocó)."""
        p1, p3 = kmax_of(self.case, 0), kmax_of(self.case, 2)
        self.assertLessEqual(abs(p1.slack_m3 - 100000.0), REL * 100000.0)
        self.assertLessEqual(abs(p1.slack_pct - 62.5), 1e-9)
        self.assertEqual(p3.deficit_m3, 0.0)
        self.assertLessEqual(abs(p3.slack_m3 - 144000.0), REL * 144000.0)

    def test_the_deficit_is_the_literal_comparison(self) -> None:
        for index, name in enumerate(self.case.periods):
            self.assertLessEqual(abs(kmax_of(self.case, index).deficit_m3 - dd.hand_literal_deficit(self.case, index)), 1e-6, name)


class RandomCasesTest(unittest.TestCase):
    """RF-031-12: 40 casos aleatorios (con y sin cierres) contra la bisección a mano y, sin cierres, contra la forma cerrada."""

    def test_forty_random_cases_match_the_hand_bisection_in_every_period(self) -> None:
        for seed in range(40):
            case = dd.random_case(seed, 1 + seed % 6, 3 + seed % 5, 2 + seed % 4)
            for index, name in enumerate(case.periods):
                with self.subTest(seed=seed, period=name):
                    found = kmax_of(case, index)
                    expected = dd.hand_kmax(case, index)
                    if math.isnan(expected):
                        self.assertEqual((found.state, found.kmax), ("never_fits", None))
                    elif math.isinf(expected):
                        self.assertEqual((found.state, found.kmax), ("no_swell", None))
                    else:
                        self.assertEqual(found.state, "bounded")
                        self.assertLessEqual(abs(found.kmax - expected), K_TOLERANCE)

    def test_forty_random_cases_without_closures_match_the_closed_form(self) -> None:
        checked = 0
        for seed in range(40):
            case = dd.random_case(seed, 1 + seed % 4, 3 + seed % 5, 2 + seed % 3, closures=False)
            for index in range(len(case.periods)):
                found = kmax_of(case, index)
                if found.state != "bounded":
                    continue
                checked += 1
                self.assertLessEqual(abs(found.kmax - dd.hand_kmax_closed_form(case, index)), K_TOLERANCE, f"semilla {seed}, periodo {index}")
        self.assertGreater(checked, 40)

    def test_the_slack_or_the_deficit_agree_with_the_placement_of_the_period(self) -> None:
        """Con el K vigente el déficit es el arrastre del periodo y la holgura, la capacidad libre de los destinos abiertos al final: uno de los dos es 0."""
        for seed in range(40):
            case = dd.random_case(seed, 1 + seed % 6, 3 + seed % 5, 2 + seed % 4)
            placed = bp.run(case)
            for index, name in enumerate(case.periods):
                with self.subTest(seed=seed, period=name):
                    found = kmax_of(case, index)
                    period = placed.period(name)
                    self.assertEqual(found.deficit_m3, period.carry_out_m3)
                    self.assertAlmostEqual(found.slack_m3, math.fsum(item.free_after_m3 for item in period.dumps), delta=1e-6)
                    self.assertTrue(found.deficit_m3 == 0.0 or found.slack_m3 <= 1e-6)


class BelowOneTest(unittest.TestCase):
    """RF-031-12: puede salir menor que 1 (ni sin esponjar cabe) y se dice, sin recortar al rango de un K físico."""

    def case(self, capacity: float = 90000.0) -> Any:
        return dd.BalanceCase(("P1",), (dd.SterileUnit("u1", (100000.0,), 1.2),), (dd.Destination("D1", 1, (capacity,), 0, 0),), (0.0,), (0.0,), (0.0,))

    def test_a_maximum_k_below_one_is_given_as_it_comes_and_is_said(self) -> None:
        """100.000 m³ in situ en un destino de 90.000: K máximo 0,9, menor que 1: no se recorta a 1 y ``below_one`` lo dice; con el K de 1,2 faltan 30.000 m³ (el 33,3 % de la capacidad)."""
        found = kmax_of(self.case())
        self.assertLessEqual(abs(found.kmax - 0.9), K_TOLERANCE)
        self.assertTrue(found.below_one)
        self.assertLessEqual(abs(found.deficit_m3 - 30000.0), REL * 30000.0)
        self.assertLessEqual(abs(found.deficit_pct - 100.0 * 30000.0 / 90000.0), 1e-9)

    def test_the_warning_of_the_catalogue_carries_the_period_and_the_value(self) -> None:
        """``res.balance_kmax_below_one``: un aviso con el periodo y el K máximo (con la cifra tal cual sale), en español y en inglés."""
        found = kmax_of(self.case())
        finding = found.finding("Primero")
        self.assertEqual((finding.code, finding.severity, finding.period), ("res.balance_kmax_below_one", "warning", "P1"))
        self.assertLessEqual(abs(finding.value - 0.9), K_TOLERANCE)
        spanish = finding.text("es")
        self.assertIn("«Primero»", spanish)
        self.assertIn("menor que 1", spanish)
        self.assertIn("0,9", spanish)
        self.assertIn("less than 1", finding.text("en"))

    def test_a_maximum_k_of_one_or_more_gives_no_warning(self) -> None:
        found = kmax_of(self.case(capacity=130000.0))
        self.assertFalse(found.below_one)
        self.assertIsNone(found.finding())
        self.assertLessEqual(abs(found.kmax - 1.3), K_TOLERANCE)

    def test_it_is_below_one_in_a_whole_table_when_a_destination_is_too_small(self) -> None:
        """CE-031-03 con los destinos a la mitad: P2 ``(175.000 − 10.000 − 4.000 + 7.500)/270.000 = 0,6241 < 1``."""
        base = dd.ce031_03()
        case = dataclasses.replace(base, destinations=tuple(dataclasses.replace(item, capacity_m3=tuple(0.5 * value for value in item.capacity_m3)) for item in base.destinations))
        found = kmax_of(case, 1)
        self.assertLessEqual(abs(found.kmax - 168500.0 / 270000.0), K_TOLERANCE)
        self.assertTrue(found.below_one)


class NoMaximumTest(unittest.TestCase):
    """Sin esponjado que mover, o sin que quepa ni con K = 0, no hay K máximo: se dice y no se inventa."""

    def test_nothing_to_swell_means_there_is_no_maximum_k(self) -> None:
        """Solo estéril suelto (no se esponja): ningún K cambia nada y no hay K máximo; la holgura o el déficit sí."""
        case = dd.BalanceCase(("P1",), (dd.SterileUnit("u1", (40000.0,), None, loose=True),), (dd.Destination("D1", 1, (100000.0,), 0, 0),), (0.0,), (0.0,), (0.0,))
        found = kmax_of(case)
        self.assertEqual((found.state, found.kmax, found.below_one), ("no_swell", None, False))
        self.assertLessEqual(abs(found.slack_m3 - 60000.0), REL * 60000.0)
        self.assertEqual(found.deficit_m3, 0.0)

    def test_what_does_not_fit_even_with_k_zero_has_no_maximum_k(self) -> None:
        """Lo suelto, más S y R, ya pasa de la capacidad: ni con K = 0 cabe; sin K máximo (no un K negativo) y con el déficit."""
        case = dd.BalanceCase(("P1",), (dd.SterileUnit("u1", (30000.0,), 1.2), dd.SterileUnit("u2", (150000.0,), None, loose=True)), (dd.Destination("D1", 1, (100000.0,), 0, 0),),
                              (0.0,), (0.0,), (0.0,))
        found = kmax_of(case)
        self.assertEqual((found.state, found.kmax, found.below_one), ("never_fits", None, False))
        self.assertLessEqual(abs(found.deficit_m3 - 86000.0), REL * 86000.0)
        self.assertIsNone(found.finding())

    def test_without_any_open_destination_nothing_swollen_fits(self) -> None:
        """Sin ningún destino abierto no cabe nada de lo esponjado: el K máximo es 0 (menor que 1, se dice) y todo el estéril (1.200) es déficit; sin capacidad no hay porcentajes."""
        case = dd.BalanceCase(("P1",), (dd.SterileUnit("u1", (1000.0,), 1.2),), (dd.Destination("D1", 1, (5000.0,), 0, 0),), (0.0,), (0.0,), (0.0,))
        found = place_module.max_admissible_k(bp.terms_of(case), bp.capacities_of(case), [], "P1")
        self.assertEqual((found.state, found.kmax, found.below_one), ("bounded", 0.0, True))
        self.assertEqual((found.capacity_m3, found.slack_m3, found.slack_pct, found.deficit_pct), (0.0, 0.0, None, None))
        self.assertLessEqual(abs(found.deficit_m3 - 1200.0), 1e-9)


class InputsTest(unittest.TestCase):
    """Lo que no vale es un error del programa y nunca se supone nada; las entradas solo se leen."""

    def test_a_period_without_k_up_to_the_asked_period_cannot_be_calculated(self) -> None:
        """RF-031-10: sin K de una unidad no hay esponjado ni, por tanto, K máximo: ``ValueError`` con el periodo; nunca se supone un K."""
        case = dd.ce031_03_without_k()
        with self.assertRaisesRegex(ValueError, "P1|esponjado"):
            kmax_of(case, 0)

    def test_a_missing_k_after_the_asked_period_does_not_matter(self) -> None:
        """El K máximo hasta P1 no mira lo que pase después: con la unidad sin K solo en P2, el de P1 sale y el de P2 es un error del programa (RF-031-10)."""
        terms = model.Terms((model.PeriodTerms("P1", (model.UnitTerm("u1", 100000.0, 1.2, 120000.0),)), model.PeriodTerms("P2", (model.UnitTerm("u1", 80000.0, None, None),))))
        capacities = [model.DumpCapacity("DMP-001", "D1", 1, capacity_m3=200000.0)]
        openings = [model.Opening("P1", "DMP-001"), model.Opening("P2", "DMP-001")]
        found = place_module.max_admissible_k(terms, capacities, openings, "P1")
        self.assertEqual(found.state, "bounded")
        self.assertLessEqual(abs(found.kmax - 2.0), K_TOLERANCE)
        with self.assertRaisesRegex(ValueError, "P2"):
            place_module.max_admissible_k(terms, capacities, openings, "P2")

    def test_an_unknown_period_is_a_program_error(self) -> None:
        case = dd.ce031_03()
        with self.assertRaisesRegex(ValueError, "P9"):
            place_module.max_admissible_k(bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case), "P9")

    def test_the_inputs_are_not_modified_and_the_result_is_repeatable(self) -> None:
        case = dd.ce031_03()
        terms, capacities, openings = bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)
        first = place_module.max_admissible_k(terms, capacities, openings, "P2")
        self.assertEqual(place_module.max_admissible_k(terms, capacities, openings, "P2"), first)
        self.assertEqual((terms, capacities, openings), (bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)))

    def test_the_order_in_which_the_destinations_come_does_not_matter(self) -> None:
        case = dd.ce031_03()
        shuffled = place_module.max_admissible_k(bp.terms_of(case), list(reversed(bp.capacities_of(case))), list(reversed(bp.openings_of(case))), "P2")
        self.assertEqual(shuffled, kmax_of(case, 1))

    def test_the_wrong_types_are_rejected(self) -> None:
        case = dd.ce031_03()
        with self.assertRaises(TypeError):
            place_module.max_admissible_k(list(bp.terms_of(case).periods), bp.capacities_of(case), bp.openings_of(case), "P2")
        with self.assertRaises(TypeError):
            place_module.max_admissible_k(bp.terms_of(case), ["DMP-001"], bp.openings_of(case), "P2")

    def test_a_repeated_priority_is_a_program_error(self) -> None:
        case = dd.ce031_03()
        capacities = [model.DumpCapacity("DMP-001", "D1", 1, capacity_m3=1.0), model.DumpCapacity("DMP-002", "D2", 1, capacity_m3=1.0)]
        with self.assertRaisesRegex(ValueError, "prioridad"):
            place_module.max_admissible_k(bp.terms_of(case), capacities, bp.openings_of(case), "P2")

    def test_the_number_of_evaluations_is_about_forty(self) -> None:
        """A10: «≈ 40 evaluaciones»: la línea de base más la bisección hasta 10⁻⁹ de K; nunca más de 60."""
        found = kmax_of(dd.ce031_03(), 1)
        self.assertTrue(20 <= found.evaluations <= 60, found.evaluations)


class ByPeriodTest(unittest.TestCase):
    """El K máximo de todos los periodos de una vez (lo que da la tabla de T15)."""

    def test_it_gives_one_result_per_period_in_order_and_each_one_is_the_single_calculation(self) -> None:
        case = dd.ce031_04()
        every = place_module.max_admissible_k_by_period(bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case))
        self.assertEqual([item.period for item in every], list(case.periods))
        self.assertEqual(list(every), [kmax_of(case, index) for index in range(3)])

    def test_the_maximum_k_of_a_later_period_can_be_above_or_below_the_previous_one(self) -> None:
        """No es monótono en el periodo (cada periodo suma estéril y capacidad): 3,2 · 1,0667 · 2,0 en CE-031-04."""
        every = place_module.max_admissible_k_by_period(bp.terms_of(dd.ce031_04()), bp.capacities_of(dd.ce031_04()), bp.openings_of(dd.ce031_04()))
        self.assertGreater(every[0].kmax, every[1].kmax)
        self.assertLess(every[1].kmax, every[2].kmax)


class ShownKMaxTest(unittest.TestCase):
    """RF-031-12, RF-031-15, UI-07 (T48; decisión de Samuel del 30/11/2026): el K máximo admisible **se escribe truncado a la baja** a dos decimales, para que nunca se lea como «el K con el que todavía cabe»
    uno con el que no cabe. Solo cambia cómo se escribe: ni la cifra, ni la tabla, ni el CSV."""

    def shown(self, value: float, language: str = "es") -> str:
        return model.k_text(value).shown(language)

    def one(self, capacity: float, insitu: float = 100000.0) -> Any:
        """Un periodo, una unidad de K 1,2 y un destino: el K máximo exacto es ``capacity / insitu``."""
        return dd.BalanceCase(("P1",), (dd.SterileUnit("u1", (insitu,), 1.2),), (dd.Destination("D1", 1, (capacity,), 0, 0),), (0.0,), (0.0,), (0.0,))

    def test_it_is_truncated_down_to_two_decimals_and_never_rounded_up(self) -> None:
        for value, spanish, english in ((1.0593, "1,05", "1.05"), (1.1785214, "1,17", "1.17"), (1.066666666418314, "1,06", "1.06"), (1.0599, "1,05", "1.05"),
                                        (1.0599999, "1,05", "1.05"), (2.3166666664183, "2,31", "2.31"), (0.9972, "0,99", "0.99"), (0.005, "0,00", "0.00")):
            with self.subTest(valor=value):
                self.assertEqual((self.shown(value), self.shown(value, "en")), (spanish, english))

    def test_a_value_exact_to_two_decimals_is_written_as_it_is_also_with_the_floating_point_error(self) -> None:
        """1,06 y 1,0599999999999998 se leen «1,06»; la tolerancia es del orden de la resolución de la bisección (relativa), no de la centésima."""
        for value, expected in ((1.06, "1,06"), (1.0599999999999998, "1,06"), (1.17, "1,17"), (1.1500000000000001, "1,15"), (0.29, "0,29"), (0.57, "0,57"), (1.0, "1,00"), (0.0, "0,00"),
                                (2.0, "2,00"), (3.2, "3,20")):
            with self.subTest(valor=value):
                self.assertEqual(self.shown(value), expected)

    def test_a_maximum_k_below_one_is_never_written_as_one(self) -> None:
        """«menor que 1» y «1,00» no pueden salir a la vez: por debajo de 1 se escribe como mucho 0,99."""
        for value in (0.999999, 1.0 - 1e-12, 0.9999999999999999):
            with self.subTest(valor=value):
                self.assertEqual(self.shown(value), "0,99")

    def test_the_bisection_of_an_exact_maximum_k_is_written_exactly(self) -> None:
        """La bisección se queda hasta 10⁻⁹ (relativo) **por debajo** del K exacto: 1,06, 3,20, 4,07 y 7,42 no se leen una centésima menos."""
        for capacity, expected in ((106000.0, "1,06"), (117000.0, "1,17"), (320000.0, "3,20"), (407000.0, "4,07"), (742000.0, "7,42")):
            with self.subTest(capacidad=capacity):
                found = kmax_of(self.one(capacity))
                self.assertEqual(self.shown(found.kmax), expected)
        self.assertEqual(self.shown(kmax_of(self.one(1308641.02, 123456.7)).kmax), "10,60")
        self.assertEqual(self.shown(kmax_of(dd.ce031_04(), 0).kmax), "3,20")

    def test_the_figure_does_not_change(self) -> None:
        for value in (1.0593, 1.1785214, 1.0599999999999998, 0.9972):
            with self.subTest(valor=value):
                self.assertEqual(float(model.k_text(value)), value)

    def test_the_declared_k_keeps_its_format(self) -> None:
        """El K vigente y los declarados no cambian: dos decimales y los suyos si tiene más, redondeados como antes."""
        for value, expected in ((1.35, "1,35"), (1.0, "1,00"), (1.225, "1,225"), (1.0593, "1,0593"), (1.06999, "1,06999")):
            with self.subTest(valor=value):
                self.assertEqual(model.k_text(value, declared=True).shown("es"), expected)

    def test_the_sentence_and_the_warning_below_one_truncate_it(self) -> None:
        found = kmax_of(self.one(105930.0))
        self.assertIn("1,05 (con el que todavía cabe)", found.limit().shown("es"))
        self.assertIn("1.05 (with which it still fits)", found.limit().shown("en"))
        below = kmax_of(self.one(99960.0)).finding("Primero")
        self.assertIn("es 0,99, menor que 1", below.text("es"))
        self.assertIn("is 0.99, less than 1", below.text("en"))
        self.assertLessEqual(abs(below.value - 0.9996), K_TOLERANCE, "la cifra del hallazgo es la calculada")

    def test_the_deficit_warning_and_the_slack_note_of_the_table_truncate_it(self) -> None:
        """CE-031-04: en P2 el K máximo es 160.000/150.000 = 1,0667 («1,06», no «1,07»); con 105.930 m³ de capacidad y un K vigente de 1,00 el plan cabe y la nota dice «1,05»; la tabla guarda la cifra entera."""
        case = dd.ce031_04()
        table = place_module.balance(bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case))
        (warning,) = [item for item in table.findings if item.code == "res.balance_deficit"]
        self.assertIn("1,06 (", warning.text("es"))
        self.assertNotIn("1,07", warning.text("es"))
        self.assertIn("1.06 (", warning.text("en"))
        self.assertLessEqual(abs(table.row("P2").kmax - 160000.0 / 150000.0), K_TOLERANCE)
        fits = self.one(105930.0)
        table = place_module.balance(bp.terms_of(fits, 1.0), bp.capacities_of(fits), bp.openings_of(fits))
        (note,) = [item for item in table.findings if item.code == "res.balance_slack"]
        self.assertIn("K máximo admisible: 1,05.", note.text("es"))
        self.assertIn("maximum admissible K: 1.05.", note.text("en"))
        self.assertLessEqual(abs(table.row("P1").kmax - 1.0593), K_TOLERANCE)

    def test_the_message_of_the_operation_truncates_it_and_the_csv_keeps_the_whole_figure(self) -> None:
        """El resumen (el mensaje de la operación) lo escribe truncado; la tabla y el CSV, la cifra entera, como estaban."""
        case = dd.ce031_04()
        export = ex.export_of(case)
        _head, sections = ex.read(balance_export.csv_bytes(export))
        columns, rows = sections[balance_export.SECTION_BALANCE]
        (line,) = [item for item in rows if item[0] == "P2" and item[1] == "no"]
        written = line[columns.index("K máximo admisible")]
        (row,) = [item for item in export.rows if (item.period, item.cumulative, item.dump, item.unit, item.quantity) == ("p2", False, None, None, "kmax")]
        self.assertEqual(ex.number(written), row.value, "el float64 entero, ni truncado ni redondeado")
        self.assertGreater(len(written), 10, written)
        summary = prep.outcome_of(case).summary("es")
        self.assertIn("1,06 (", summary)
        self.assertNotIn("1,07", summary)


class ScaleTest(unittest.TestCase):
    """RNF-031-03: un balance de 10 destinos × 20 periodos (10 unidades) y el K máximo de todos los periodos, ≤ 2 s."""

    def test_ten_destinations_by_twenty_periods_and_all_the_maximum_k_in_two_seconds(self) -> None:
        """RNF-031-03: la colocación y el K máximo de cada uno de los 20 periodos (≈ 40 evaluaciones cada uno) sobre el caso a escala (``scale_balance_case``) tardan ≤ 2 s."""
        case = dd.scale_balance_case()
        self.assertEqual((len(case.destinations), len(case.periods), len(case.units)), (10, 20, 10))
        terms, capacities, openings = bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)
        began = time.perf_counter()
        place_module.place(terms, capacities, openings)
        every = place_module.max_admissible_k_by_period(terms, capacities, openings)
        spent = time.perf_counter() - began
        self.assertEqual(len(every), 20)
        self.assertLessEqual(spent, 2.0, f"{spent:.3f} s")
        for index, item in enumerate(every):
            if item.state == "bounded" and index % 5 == 0:
                self.assertLessEqual(abs(item.kmax - dd.hand_kmax(case, index)), K_TOLERANCE)


if __name__ == "__main__":
    unittest.main()
