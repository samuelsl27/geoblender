# SPDX-License-Identifier: GPL-3.0-or-later
"""Colocar el estéril por prioridad con arrastre (spec 031, T13; HU-031-2, HU-031-3; RF-031-11, 19; plan 031 §5.4 A9, H-6, H-8; ADR-0035; S-3).

``reserves.balance_place.place`` coloca, por periodo y en los destinos **abiertos** en él por prioridad creciente (1 se rellena primero, sin regla de empate), lo disponible más el arrastre
menos lo que colocan las demás entidades, llenando cada destino hasta su capacidad libre antes del siguiente; lo que sobra es el arrastre y **el déficit** (el acumulado); si las demás entidades
piden más de lo que hay, **falta** material (no es un déficit de capacidad). Da por destino y periodo lo colocado, la capacidad libre y la capacidad por prioridad, y la capacidad **cerrada sin
usar** de un destino que ya no está abierto aparte (H-6). Las cuentas son a mano con los casos de ``tests.support.dump_data`` (CE-031-03 y CE-031-04 y sus variantes) y cruzadas con ``hand_place``.

- CE-031-03: P1 190.000 a colocar (D1 150.000, D2 40.000) y P2 154.000 (D1 lleno; D2 154.000 de sus 160.000 libres); sin déficit;
- nunca más que la capacidad: cada destino, cada periodo y en total, también con 40 casos aleatorios con cierres;
- un destino que se cierra con espacio libre da su capacidad cerrada sin usar (110.000 en el caso con D1 de 300.000 abierto solo en P1), aparte del déficit;
- sin cierres anticipados el déficit es la comparación literal de RF-031-16 (CE-031-04: 20.000 en P2, que absorbe D3 al abrir en P3);
- el estéril que no cabe en ningún destino es déficit y no se coloca fuera; lo que piden de más las demás entidades es «falta», no déficit.
"""

from __future__ import annotations

import dataclasses
import math
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender

place_module = import_geoblender("reserves.balance_place")
terms_module = import_geoblender("reserves.balance_terms")
model = import_geoblender("reserves.balance_model")

REL = 1e-9


def dump_code(case: Any, name: str) -> str:
    """El código ``DMP-00n`` de un destino de un caso (``D1`` → ``DMP-001``)."""
    return f"DMP-{int(name[1:]):03d}"


def terms_of(case: Any, k: float | None = None) -> Any:
    """Los ``Terms`` de un caso de ``dump_data`` sin pasar por ``terms()``: por periodo, V·K de cada unidad no suelta (``k`` los sustituye a todos), las sueltas tal cual, S, R y O (una plataforma)."""
    periods = []
    for index, name in enumerate(case.periods):
        units = []
        for unit in case.units:
            volume = unit.in_situ_m3[index]
            if unit.loose:
                units.append(model.UnitTerm(unit.code, volume, None, volume, True))
                continue
            swell = k if k is not None else unit.swell
            units.append(model.UnitTerm(unit.code, volume, swell, None if swell is None else volume * swell))
        others = (model.OtherFill(f"PLT-{index + 1:03d}", case.other_fills_m3[index], name, "des.plat_fill_m3"),) if case.other_fills_m3[index] > 0.0 else ()
        periods.append(model.PeriodTerms(name, tuple(units), case.surplus_m3[index], case.re_excavation_m3[index], others))
    return model.Terms(tuple(periods))


def capacities_of(case: Any) -> list[Any]:
    return [model.DumpCapacity(dump_code(case, d.code), d.code, d.priority, capacity_m3=d.capacity_m3[0]) for d in case.destinations]


def openings_of(case: Any) -> list[Any]:
    return [model.Opening(name, dump_code(case, d.code)) for d in case.destinations for index, name in enumerate(case.periods) if d.is_open(index)]


def run(case: Any) -> Any:
    return place_module.place(terms_of(case), capacities_of(case), openings_of(case))


def close(test: unittest.TestCase, found: float, expected: float, rel: float = REL) -> None:
    test.assertLessEqual(abs(found - expected), rel * max(abs(expected), 1.0), f"{found!r} no es {expected!r}")


class Ce031Test(unittest.TestCase):
    """CE-031-03 (RF-031-11): dos destinos con prioridad, a mano."""

    def setUp(self) -> None:
        self.case = dd.ce031_03()
        self.found = run(self.case)

    def test_the_first_period_fills_the_first_priority_before_the_second(self) -> None:
        """P1: 187.500 + S 10.000 = 197.500 − O 7.500 = 190.000 a colocar: D1 (prioridad 1) se llena con 150.000 y D2 recibe los 40.000 que sobran; sin arrastre."""
        p1 = self.found.period("P1")
        close(self, p1.available_m3, 197500.0)
        close(self, p1.other_fill_m3, 7500.0)
        close(self, p1.to_place_m3, 190000.0)
        close(self, p1.placed_m3, 190000.0)
        self.assertEqual((p1.carry_in_m3, p1.carry_out_m3, p1.missing_m3), (0.0, 0.0, 0.0))
        d1, d2 = p1.dumps
        self.assertEqual((d1.dump, d2.dump, d1.priority, d2.priority), ("DMP-001", "DMP-002", 1, 2))
        close(self, d1.placed_m3, 150000.0)
        close(self, d2.placed_m3, 40000.0)

    def test_the_second_period_finds_the_first_priority_full(self) -> None:
        """P2: 150.000 + R 4.000 = 154.000: D1 no tiene libre y D2 recibe los 154.000 de sus 160.000 libres (6.000 de holgura)."""
        p2 = self.found.period("P2")
        close(self, p2.to_place_m3, 154000.0)
        d1, d2 = p2.dumps
        close(self, d1.free_before_m3, 0.0)
        close(self, d1.placed_m3, 0.0)
        close(self, d2.free_before_m3, 160000.0)
        close(self, d2.placed_m3, 154000.0)
        close(self, d2.free_after_m3, 6000.0)
        close(self, d2.cumulative_m3, 194000.0)
        self.assertEqual(p2.carry_out_m3, 0.0)

    def test_the_free_capacity_and_the_capacity_by_priority_of_each_destination(self) -> None:
        """RF-031-11: lo colocado, la capacidad libre al final y la capacidad por prioridad de cada destino (D1 150.000 y D2 200.000, en su orden)."""
        for code, free in (("P1", (0.0, 160000.0)), ("P2", (0.0, 6000.0))):
            period = self.found.period(code)
            for item, expected in zip(period.dumps, free, strict=True):
                close(self, item.free_after_m3, expected)
            by_priority = place_module.capacity_by_priority(period)
            self.assertEqual([(item.priority, item.dump, item.capacity_m3) for item in by_priority], [(1, "DMP-001", 150000.0), (2, "DMP-002", 200000.0)])
            self.assertEqual([item.free_m3 for item in by_priority], [item.free_after_m3 for item in period.dumps])

    def test_the_full_destinations_are_listed_and_nothing_is_stranded(self) -> None:
        """D1 se llena en P1 y sigue lleno en P2; D2 tiene holgura; ningún destino se cierra antes del final: nada cerrado sin usar."""
        self.assertEqual(self.found.period("P1").full, ("DMP-001",))
        self.assertEqual(self.found.period("P2").full, ("DMP-001",))
        self.assertEqual((self.found.stranded, self.found.stranded_m3), ((), 0.0))

    def test_the_placement_follows_the_hand_balance_of_the_case(self) -> None:
        hand = dd.hand_place(self.case)
        for index, name in enumerate(self.case.periods):
            period = self.found.period(name)
            for item, expected in zip(period.dumps, hand.periods[index].placed_m3, strict=True):
                close(self, item.placed_m3, expected)
            close(self, period.carry_out_m3, hand.periods[index].carry_m3)

    def test_the_equation_of_the_terms_closes_with_the_placement(self) -> None:
        """RF-031-19: ``Disponible + arrastre = Colocado + O + arrastre − falta`` (la ecuación de T12) con lo colocado de cada periodo, a ≤ 10⁻⁹."""
        terms = terms_of(self.case)
        for term in terms.periods:
            period = self.found.period(term.period)
            residual = terms_module.equation_residual(term, period.placed_m3, period.carry_in_m3, period.carry_out_m3, period.missing_m3)
            self.assertLessEqual(abs(residual), REL * max(1.0, term.available_m3))


class NeverMoreThanCapacityTest(unittest.TestCase):
    """RF-031-11: nunca más de la capacidad; lo que sobra, déficit; también con cierres y con 40 casos aleatorios."""

    def test_forty_random_cases_match_the_hand_balance_and_never_exceed_a_capacity(self) -> None:
        for seed in range(40):
            case = dd.random_case(seed, 1 + seed % 6, 3 + seed % 5, 2 + seed % 4)
            hand = dd.hand_place(case)
            found = run(case)
            capacity = {dump_code(case, d.code): d.capacity_m3[0] for d in case.destinations}
            cumulative = dict.fromkeys(capacity, 0.0)
            carry = 0.0
            for index, name in enumerate(case.periods):
                with self.subTest(seed=seed, period=name):
                    period = found.period(name)
                    expected = hand.periods[index]
                    close(self, period.to_place_m3, expected.to_place_m3)
                    close(self, period.missing_m3, expected.shortage_m3)
                    close(self, period.carry_out_m3, expected.carry_m3)
                    self.assertEqual(period.carry_in_m3, carry)
                    opened = [d for d in case.destinations if d.is_open(index)]
                    self.assertEqual([item.dump for item in period.dumps], [dump_code(case, d.code) for d in sorted(opened, key=lambda d: d.priority)])
                    for item in period.dumps:
                        position = next(i for i, d in enumerate(case.destinations) if dump_code(case, d.code) == item.dump)
                        close(self, item.placed_m3, expected.placed_m3[position])
                        close(self, item.free_after_m3, expected.free_end_m3[position])
                        self.assertLessEqual(item.placed_m3, item.free_before_m3 + 1e-9)
                        cumulative[item.dump] += item.placed_m3
                        self.assertLessEqual(cumulative[item.dump], capacity[item.dump] * (1.0 + REL))
                        close(self, item.cumulative_m3, cumulative[item.dump])
                    self.assertEqual(set(period.full), {dump_code(case, code) for code in expected.full_destinations})
                    carry = period.carry_out_m3
            close(self, found.stranded_m3, hand.stranded_m3)

    def test_what_does_not_fit_in_any_destination_is_deficit_and_nothing_goes_elsewhere(self) -> None:
        """Estéril esponjado 500.000 m³ con un solo destino de 100.000: se colocan 100.000 y los 400.000 son el déficit; ningún otro lugar recibe nada."""
        case = dd.BalanceCase(("P1",), (dd.SterileUnit("u1", (500000.0,), 1.0),), (dd.Destination("D1", 1, (100000.0,), 0, 0),), (0.0,), (0.0,), (0.0,))
        found = run(case)
        period = found.period("P1")
        self.assertEqual(period.placed_m3, 100000.0)
        self.assertEqual(period.carry_out_m3, 400000.0)
        self.assertEqual(period.dumps[0].placed_m3, 100000.0)
        self.assertEqual((period.dumps[0].free_after_m3, period.full), (0.0, ("DMP-001",)))

    def test_with_no_destination_open_everything_is_carried(self) -> None:
        """Un periodo sin ningún destino abierto no coloca nada: lo que hay que colocar es el arrastre, y lo recoge el periodo en que abre un destino."""
        case = dd.ce031_04()
        found = place_module.place(terms_of(case), capacities_of(case), [model.Opening("P3", "DMP-003")])
        p1, p2, p3 = (found.period(name) for name in ("P1", "P2", "P3"))
        self.assertEqual((p1.dumps, p1.placed_m3, p1.full), ((), 0.0, ()))
        close(self, p1.carry_out_m3, 60000.0)
        close(self, p2.to_place_m3, 180000.0)
        close(self, p2.carry_out_m3, 180000.0)
        close(self, p3.to_place_m3, 216000.0)
        close(self, p3.placed_m3, 200000.0)  # D3 (200.000) se llena y no se coloca más
        close(self, p3.carry_out_m3, 16000.0)

    def test_the_placement_does_not_change_its_inputs_and_is_repeatable(self) -> None:
        case = dd.ce031_03()
        terms, capacities, openings = terms_of(case), capacities_of(case), openings_of(case)
        first = place_module.place(terms, capacities, openings)
        self.assertEqual(place_module.place(terms, capacities, openings), first)
        self.assertEqual((terms, capacities, openings), (terms_of(case), capacities_of(case), openings_of(case)))

    def test_the_order_in_which_the_destinations_come_does_not_matter(self) -> None:
        """La prioridad manda, no el orden en que llegan los destinos ni las aperturas."""
        case = dd.ce031_03()
        shuffled = place_module.place(terms_of(case), list(reversed(capacities_of(case))), list(reversed(openings_of(case))))
        self.assertEqual(shuffled, run(case))


class StrandedTest(unittest.TestCase):
    """H-6, S-3: la capacidad cerrada sin usar va aparte; no es déficit."""

    def test_a_destination_that_closes_with_free_space_gives_its_stranded_capacity(self) -> None:
        """CE-031-03 con D1 de 300.000 abierto solo en P1: P1 coloca 190.000 en D1 y le quedan **110.000 sin usar** al cerrar; P2 solo cuenta con D2 (154.000 de 200.000)."""
        case = dd.ce031_03_closed_d1()
        found = run(case)
        self.assertEqual(len(found.stranded), 1)
        item = found.stranded[0]
        self.assertEqual((item.dump, item.period), ("DMP-001", "P1"))
        close(self, item.volume_m3, 110000.0)
        close(self, found.stranded_m3, 110000.0)
        self.assertEqual([d.dump for d in found.period("P2").dumps], ["DMP-002"])
        close(self, found.period("P2").placed_m3, 154000.0)
        self.assertEqual(found.period("P2").carry_out_m3, 0.0)
        close(self, found.stranded_m3, dd.hand_place(case).stranded_m3)

    def test_a_closed_destination_with_space_makes_the_deficit_bigger_than_the_literal_comparison(self) -> None:
        """Con D1 cerrado tras P1 y 110.000 libres, lo que no cabe en D2 es déficit aunque la comparación con la capacidad acumulada de los abiertos hasta él lo diera por cubierto (H-6)."""
        case = dataclasses.replace(
            dd.ce031_03_closed_d1(),
            units=(dd.SterileUnit("u1", (100000.0, 200000.0), 1.0),),
            destinations=(dd.Destination("D1", 1, (300000.0, 300000.0), 0, 0), dd.Destination("D2", 2, (60000.0, 60000.0), 0, 1)),
            surplus_m3=(0.0, 0.0), re_excavation_m3=(0.0, 0.0), other_fills_m3=(0.0, 0.0))
        found = run(case)
        close(self, found.period("P1").placed_m3, 100000.0)
        close(self, found.period("P2").carry_out_m3, 140000.0)  # 200.000 − los 60.000 de D2: los 200.000 libres de D1 ya no cuentan
        close(self, found.stranded_m3, 200000.0)
        self.assertLess(dd.hand_literal_deficit(case, 1), 1.0)  # la comparación literal (300.000 + 60.000 de capacidad) da 0

    def test_an_open_destination_with_free_space_at_the_last_period_is_not_stranded(self) -> None:
        """Estar abierto en el último periodo no es cerrar: la holgura es holgura."""
        self.assertEqual(run(dd.ce031_03()).stranded, ())

    def test_a_destination_open_in_the_gap_between_two_openings_keeps_its_free_space(self) -> None:
        """Abierto en P1, cerrado en P2 y abierto en P3: lo que le queda tras P1 lo usa P3 y no queda cerrado sin usar; en P2 no recibe nada."""
        case = dd.BalanceCase(("P1", "P2", "P3"), (dd.SterileUnit("u1", (1000.0, 1000.0, 5000.0), 1.0),), (dd.Destination("D1", 1, (6000.0,) * 3, 0, 2),),
                              (0.0,) * 3, (0.0,) * 3, (0.0,) * 3)
        openings = [model.Opening("P1", "DMP-001"), model.Opening("P3", "DMP-001")]
        found = place_module.place(terms_of(case), capacities_of(case), openings)
        self.assertEqual([found.period(name).dumps for name in ("P2",)], [()])
        self.assertEqual(found.period("P2").carry_out_m3, 1000.0)
        close(self, found.period("P3").placed_m3, 5000.0)
        close(self, found.period("P3").carry_out_m3, 1000.0)
        self.assertEqual(found.stranded, ())


class Ce031FourTest(unittest.TestCase):
    """CE-031-04 (RF-031-11, 16): tres periodos; el segundo no cabe; el tercero lo absorbe un destino que abre."""

    def setUp(self) -> None:
        self.case = dd.ce031_04()
        self.found = run(self.case)

    def test_the_second_period_leaves_20000_as_the_carry_and_the_third_absorbs_it(self) -> None:
        """P1: 60.000 a D1 (le quedan 40.000). P2: 120.000: D1 40.000 y D2 60.000; sobran 20.000 (el déficit acumulado) con D1 y D2 llenos. P3: 36.000 + 20.000 a D3, que abre; sin arrastre."""
        p1, p2, p3 = (self.found.period(name) for name in ("P1", "P2", "P3"))
        close(self, p1.placed_m3, 60000.0)
        close(self, p1.dump("DMP-001").free_after_m3, 40000.0)
        self.assertEqual((p1.carry_out_m3, p1.full), (0.0, ()))
        close(self, p2.to_place_m3, 120000.0)
        close(self, p2.dump("DMP-001").placed_m3, 40000.0)
        close(self, p2.dump("DMP-002").placed_m3, 60000.0)
        close(self, p2.carry_out_m3, 20000.0)
        self.assertEqual(p2.full, ("DMP-001", "DMP-002"))
        close(self, p3.carry_in_m3, 20000.0)
        close(self, p3.to_place_m3, 56000.0)
        close(self, p3.dump("DMP-003").placed_m3, 56000.0)
        close(self, p3.dump("DMP-003").free_after_m3, 144000.0)
        self.assertEqual(p3.carry_out_m3, 0.0)

    def test_without_early_closures_the_carry_is_the_literal_comparison_of_rf_031_16(self) -> None:
        """Sin cierres anticipados el arrastre de cada periodo coincide con «estéril acumulado − capacidad acumulada de los abiertos hasta él» (0 de suelo)."""
        for index, name in enumerate(self.case.periods):
            close(self, self.found.period(name).carry_out_m3, dd.hand_literal_deficit(self.case, index))

    def test_random_cases_without_closures_match_the_literal_comparison(self) -> None:
        """40 casos aleatorios **sin cierres**: el arrastre de cada periodo es la comparación literal."""
        for seed in range(40):
            case = dd.random_case(seed, 1 + seed % 4, 3 + seed % 5, 2 + seed % 3, closures=False)
            found = run(case)
            for index, name in enumerate(case.periods):
                with self.subTest(seed=seed, period=name):
                    if found.period(name).missing_m3 == 0.0 and all(found.period(q).missing_m3 == 0.0 for q in case.periods[:index]):
                        close(self, found.period(name).carry_out_m3, dd.hand_literal_deficit(case, index))


class MissingFillTest(unittest.TestCase):
    """RF-031-09, 11: lo que piden de más las demás entidades es «falta», no un déficit de capacidad."""

    def test_the_other_fills_asking_for_more_than_there_is_is_what_is_missing(self) -> None:
        """Disponible 1.000 y las demás entidades piden 3.000: hay que colocar 0, **faltan 2.000** y el arrastre es 0 (no hay déficit)."""
        case = dd.BalanceCase(("P1",), (dd.SterileUnit("u1", (1000.0,), 1.0),), (dd.Destination("D1", 1, (5000.0,), 0, 0),), (0.0,), (0.0,), (3000.0,))
        period = run(case).period("P1")
        self.assertEqual((period.to_place_m3, period.placed_m3, period.carry_out_m3, period.missing_m3), (0.0, 0.0, 0.0, 2000.0))
        self.assertEqual(period.dumps[0].placed_m3, 0.0)

    def test_the_carry_in_helps_to_cover_the_other_fills(self) -> None:
        """P1 deja 500 de arrastre (no hay destino abierto); en P2 el disponible 100 + 500 − O 400 = 200 a colocar, sin falta."""
        case = dd.BalanceCase(("P1", "P2"), (dd.SterileUnit("u1", (500.0, 100.0), 1.0),), (dd.Destination("D1", 1, (5000.0, 5000.0), 1, 1),), (0.0, 0.0), (0.0, 0.0), (0.0, 400.0))
        found = run(case)
        self.assertEqual(found.period("P1").carry_out_m3, 500.0)
        p2 = found.period("P2")
        self.assertEqual((p2.to_place_m3, p2.missing_m3, p2.carry_out_m3, p2.placed_m3), (200.0, 0.0, 0.0, 200.0))

    def test_the_other_fills_without_a_period_do_not_enter_the_placement(self) -> None:
        """Lo que coloca una entidad sin periodo cuenta solo en el total del plan: no resta de ningún periodo."""
        case = dd.ce031_03()
        plain = terms_of(case)
        extra = model.Terms(plain.periods, (model.OtherFill("PLT-009", 99999.0, "", "des.plat_fill_m3"),))
        self.assertEqual(place_module.place(extra, capacities_of(case), openings_of(case)), place_module.place(plain, capacities_of(case), openings_of(case)))


class HoleTest(unittest.TestCase):
    """RF-031-18 con RF-031-11: la capacidad de un hueco es la del periodo; la libre antes es ``máx(0, capacidad − colocado antes)``."""

    def terms(self, available: list[float]) -> Any:
        return model.Terms(tuple(model.PeriodTerms(f"P{i + 1}", (model.UnitTerm("u1", value, 1.0, value),)) for i, value in enumerate(available)))

    def test_the_capacity_of_a_hole_grows_with_the_excavation(self) -> None:
        """Capacidad 100 · 300 · 400 al final de P1 · P2 · P3 y 250 disponibles por periodo: P1 coloca 100 (150 de arrastre), P2 coloca 200 (libre 300 − 100) con 200 de arrastre y P3 coloca 100 (libre 400 − 300) y deja 350 de déficit."""
        hole = model.DumpCapacity("DMP-001", "Hueco", 1, by_period={"P1": 100.0, "P2": 300.0, "P3": 400.0})
        found = place_module.place(self.terms([250.0] * 3), [hole], [model.Opening(f"P{i}", "DMP-001") for i in (1, 2, 3)])
        p1, p2, p3 = (found.period(f"P{i}") for i in (1, 2, 3))
        self.assertEqual((p1.placed_m3, p1.carry_out_m3, p1.dumps[0].capacity_m3, p1.dumps[0].free_before_m3), (100.0, 150.0, 100.0, 100.0))
        self.assertEqual((p2.dumps[0].free_before_m3, p2.placed_m3, p2.carry_out_m3), (200.0, 200.0, 200.0))
        self.assertEqual((p3.dumps[0].free_before_m3, p3.placed_m3, p3.carry_out_m3), (100.0, 100.0, 350.0))

    def test_a_capacity_that_drops_between_periods_leaves_no_free_space(self) -> None:
        """Si la capacidad baja de un periodo a otro (apoyo distinto) la libre antes es 0, nunca negativa, y no se coloca nada más."""
        hole = model.DumpCapacity("DMP-001", "Hueco", 1, by_period={"P1": 100.0, "P2": 50.0})
        found = place_module.place(self.terms([100.0, 30.0]), [hole], [model.Opening("P1", "DMP-001"), model.Opening("P2", "DMP-001")])
        p2 = found.period("P2")
        self.assertEqual((p2.dumps[0].free_before_m3, p2.dumps[0].placed_m3, p2.carry_out_m3, p2.dumps[0].free_after_m3), (0.0, 0.0, 30.0, 0.0))

    def test_a_hole_without_the_capacity_of_a_period_in_which_it_is_open_is_a_program_error(self) -> None:
        hole = model.DumpCapacity("DMP-001", "Hueco", 1, by_period={"P1": 100.0})
        with self.assertRaisesRegex(ValueError, "DMP-001.*P2"):
            place_module.place(self.terms([10.0, 10.0]), [hole], [model.Opening("P1", "DMP-001"), model.Opening("P2", "DMP-001")])


class InputsTest(unittest.TestCase):
    """Lo que no vale es un error del programa (la preparación rechazó antes con su causa) y nunca se supone nada."""

    def test_a_period_without_k_cannot_be_placed(self) -> None:
        """RF-031-10: sin K no hay esponjado ni, por tanto, colocación: ``ValueError`` con el periodo (T15 no llama a ``place`` con un periodo sin esponjado)."""
        case = dd.ce031_03_without_k()
        with self.assertRaisesRegex(ValueError, "P1.*P2|sin esponjado"):
            run(case)

    def test_no_rule_for_a_tie_a_repeated_priority_is_rejected(self) -> None:
        """H-8: no hay regla de empate: dos destinos con la misma prioridad son un error del programa."""
        case = dd.ce031_03()
        capacities = [model.DumpCapacity("DMP-001", "D1", 1, capacity_m3=1.0), model.DumpCapacity("DMP-002", "D2", 1, capacity_m3=1.0)]
        with self.assertRaisesRegex(ValueError, "prioridad"):
            place_module.place(terms_of(case), capacities, openings_of(case))

    def test_an_opening_of_an_unknown_dump_or_period_is_a_program_error(self) -> None:
        case = dd.ce031_03()
        with self.assertRaisesRegex(ValueError, "DMP-009"):
            place_module.place(terms_of(case), capacities_of(case), [model.Opening("P1", "DMP-009")])
        with self.assertRaisesRegex(ValueError, "P9"):
            place_module.place(terms_of(case), capacities_of(case), [model.Opening("P9", "DMP-001")])

    def test_a_repeated_capacity_or_opening_is_a_program_error(self) -> None:
        case = dd.ce031_03()
        capacities = capacities_of(case)
        with self.assertRaisesRegex(ValueError, "DMP-001"):
            place_module.place(terms_of(case), [*capacities, capacities[0]], openings_of(case))
        openings = openings_of(case)
        with self.assertRaisesRegex(ValueError, "abre"):
            place_module.place(terms_of(case), capacities, [*openings, openings[0]])

    def test_the_wrong_types_are_rejected(self) -> None:
        case = dd.ce031_03()
        with self.assertRaises(TypeError):
            place_module.place(terms_of(case), ["DMP-001"], openings_of(case))
        with self.assertRaises(TypeError):
            place_module.place(terms_of(case), capacities_of(case), [("P1", "DMP-001")])
        with self.assertRaises(TypeError):
            place_module.place(list(terms_of(case).periods), capacities_of(case), openings_of(case))

    def test_the_result_is_the_model_of_t04(self) -> None:
        found = run(dd.ce031_03())
        self.assertIsInstance(found, model.Placement)
        self.assertTrue(all(isinstance(item, model.PeriodPlacement) for item in found.periods))
        self.assertEqual([item.period for item in found.periods], ["P1", "P2"])
        self.assertTrue(math.isfinite(found.stranded_m3))


if __name__ == "__main__":
    unittest.main()
