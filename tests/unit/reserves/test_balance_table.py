# SPDX-License-Identifier: GPL-3.0-or-later
"""El balance por periodo y acumulado, y el aviso temprano (spec 031, T15; HU-031-3; RF-031-15, 16, 19; CE-031-04; plan 031 §5.4 A11, H-3, H-6, P-11; ADR-0035).

``reserves.balance_place.balance`` da la ``BalanceTable`` de un plan: por periodo **y acumulado** hasta él, los términos de A8 (in situ, esponjado, excedentes, re-excavación y lo que colocan las demás
entidades), lo colocado, la capacidad libre al final, la diferencia, el déficit, la holgura y el K máximo admisible; lo colocado por destino y periodo; la capacidad cerrada sin usar; y los hallazgos,
con **el aviso de déficit en cuanto el arrastre de un periodo es > 0** (el periodo, el déficit acumulado, los destinos llenos y el K máximo de ese periodo), sin esperar al final y sin impedir crear.
Las cuentas son a mano con los casos de ``tests.support.dump_data`` (CE-031-03 y CE-031-04) y cruzadas con ``hand_place`` y ``hand_kmax``.

- CE-031-04: tres periodos, el segundo no cabe: el aviso sale en el segundo, con el déficit acumulado exacto (20.000 m³, D1 y D2 llenos, K máximo 1,0667); el tercero lo absorbe (D3 abre) y el acumulado lo dice;
- sin K de una unidad con volumen, la tabla sale **sin esponjado ni diferencia** (ni déficit ni K máximo) y no se coloca nada: nunca se supone un K;
- el K máximo menor que 1 y el que no existe (ni con K = 0 cabe) se dicen; lo que piden de más las demás entidades es «falta», no déficit; la capacidad cerrada sin usar, aparte;
- los periodos declarados y los del plan de la 022 dan **la misma tabla** (una sola tabla de salida, P-11); mismas entradas, mismos bits; ninguna entrada cambia.
"""

from __future__ import annotations

import dataclasses
import time
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.reserves import test_balance_place as bp
from tests.unit.reserves import test_balance_terms as bt

place_module = import_geoblender("reserves.balance_place")
terms_module = import_geoblender("reserves.balance_terms")
model = import_geoblender("reserves.balance_model")
messages = import_geoblender("reserves.messages")

REL = 1e-9
K_TOLERANCE = 1e-6


def close(test: unittest.TestCase, found: float | None, expected: float, rel: float = REL) -> None:
    test.assertIsNotNone(found)
    test.assertLessEqual(abs(found - expected), rel * max(abs(expected), 1.0), f"{found!r} no es {expected!r}")


def table_of(case: Any, k: float | None = None, names: dict[str, str] | None = None) -> Any:
    return place_module.balance(bp.terms_of(case, k), bp.capacities_of(case), bp.openings_of(case), period_names=names)


def codes(table: Any, code: str) -> list[Any]:
    return [item for item in table.findings if item.code == code]


def single(periods: int, volumes: tuple[float, ...], swell: float | None, capacity: float, *, loose: bool = False, other: tuple[float, ...] | None = None) -> Any:
    """Un caso con una unidad y un destino (D1) abierto en todos los periodos."""
    names = tuple(f"P{index + 1}" for index in range(periods))
    zeros = (0.0,) * periods
    return dd.BalanceCase(names, (dd.SterileUnit("u1", volumes, swell, loose),), (dd.Destination("D1", 1, (capacity,) * periods, 0, periods - 1),), zeros, zeros, other or zeros)


class Ce031FourTest(unittest.TestCase):
    """CE-031-04: tres periodos, el segundo no cabe; el aviso sale en el segundo con el déficit acumulado exacto."""

    def setUp(self) -> None:
        self.case = dd.ce031_04()
        self.table = table_of(self.case, names={"P1": "Año 1", "P2": "Año 2", "P3": "Año 3"})

    def test_the_warning_comes_in_the_second_period_with_the_exact_accumulated_deficit(self) -> None:
        """RF-031-16: un solo aviso de déficit, en P2: 20.000 m³ (120.000 esponjados y solo caben 40.000 en D1 y 60.000 en D2), con D1 y D2 llenos y el K máximo del periodo (160.000/150.000)."""
        found = codes(self.table, "res.balance_deficit")
        self.assertEqual(len(found), 1)
        warning = found[0]
        self.assertEqual(warning.period, "P2")
        self.assertEqual(warning.severity, "warning")
        close(self, warning.value, 20000.0)
        close(self, warning.values["value"], 20000.0)
        self.assertEqual(warning.values["period"], "Año 2")
        self.assertEqual(warning.values["dumps"], "D1, D2")
        self.assertLessEqual(abs(warning.values["kmax"] - 160000.0 / 150000.0), K_TOLERANCE)

    def test_the_deficit_is_the_literal_comparison_of_the_requirement(self) -> None:
        """Sin cierres anticipados el déficit acumulado es la comparación literal de RF-031-16: el estéril esponjado acumulado menos la capacidad acumulada de los destinos abiertos hasta el periodo."""
        for index, name in enumerate(self.case.periods):
            close(self, self.table.row(name, cumulative=True).deficit_m3, dd.hand_literal_deficit(self.case, index))

    def test_the_next_period_fits_and_the_accumulated_row_says_so(self) -> None:
        """P3 abre D3 (200.000): 36.000 + 20.000 de arrastre = 56.000 a D3, que abre; el déficit acumulado vuelve a 0 y le quedan 144.000; no hay aviso en P3."""
        p3, accumulated = self.table.row("P3"), self.table.row("P3", cumulative=True)
        close(self, p3.placed_m3, 56000.0)
        close(self, p3.free_m3, 144000.0)
        self.assertEqual((p3.deficit_m3, accumulated.deficit_m3), (0.0, 0.0))
        self.assertEqual([item.period for item in codes(self.table, "res.balance_deficit")], ["P2"])

    def test_the_period_and_the_accumulated_rows_of_each_period(self) -> None:
        """RF-031-15: in situ 50.000 · 100.000 · 30.000 (esponjado × 1,2); lo colocado 60.000 · 100.000 · 56.000 y el déficit del periodo 0 · 20.000 · 0 y acumulado 0 · 20.000 · 0."""
        expected = (("P1", 50000.0, 60000.0, 60000.0, 0.0, 0.0), ("P2", 100000.0, 120000.0, 100000.0, 20000.0, 20000.0), ("P3", 30000.0, 36000.0, 56000.0, 0.0, 0.0))
        for code, insitu, swollen, placed, deficit, accumulated in expected:
            row = self.table.row(code)
            close(self, row.insitu_m3, insitu)
            close(self, row.swollen_m3, swollen)
            close(self, row.placed_m3, placed)
            close(self, row.deficit_m3, deficit)
            close(self, self.table.row(code, cumulative=True).deficit_m3, accumulated)

    def test_the_free_capacity_at_the_end_of_each_period(self) -> None:
        """P1: D1 40.000 y D2 60.000 libres; P2: 0 (D1 y D2 llenos); P3: D3 144.000."""
        for code, free in (("P1", 100000.0), ("P2", 0.0), ("P3", 144000.0)):
            close(self, self.table.row(code).free_m3, free)

    def test_the_maximum_k_of_each_period(self) -> None:
        """A mano: 160.000/50.000 = 3,2 · 160.000/150.000 = 1,0667 · 360.000/180.000 = 2 (no es monótono en el periodo); en las dos filas."""
        for code, kmax in (("P1", 3.2), ("P2", 160000.0 / 150000.0), ("P3", 2.0)):
            for cumulative in (False, True):
                self.assertLessEqual(abs(self.table.row(code, cumulative=cumulative).kmax - kmax), K_TOLERANCE)

    def test_the_equation_of_the_table_closes(self) -> None:
        """La diferencia del periodo (disponible − colocado) es el cambio del arrastre: 0 · +20.000 · −20.000; la acumulada es el arrastre al final del periodo (0 · 20.000 · 0)."""
        for code, diff, accumulated in (("P1", 0.0, 0.0), ("P2", 20000.0, 20000.0), ("P3", -20000.0, 0.0)):
            close(self, self.table.row(code).diff_m3, diff)
            close(self, self.table.row(code, cumulative=True).diff_m3, accumulated)

    def test_the_slack_note_is_given_once_at_the_end_of_the_plan(self) -> None:
        """Con el K vigente el plan cabe al final con 144.000 m³ de holgura (40 % de los 360.000): una nota, no un aviso."""
        notes = codes(self.table, "res.balance_slack")
        self.assertEqual([(item.period, item.severity) for item in notes], [("P3", "note")])
        close(self, notes[0].values["value"], 144000.0)
        close(self, notes[0].values["percent"], 40.0)

    def test_nothing_is_stranded_and_the_destinations_are_listed_by_period(self) -> None:
        """Ningún destino se cierra antes del final; lo colocado por destino y periodo es el de ``place`` (D1 60.000 en P1, 40.000 en P2 y 0 en P3)."""
        self.assertEqual((self.table.stranded, self.table.stranded_m3, codes(self.table, "res.balance_stranded")), ((), 0.0, []))
        for dump, period, placed in (("DMP-001", "P1", 60000.0), ("DMP-001", "P2", 40000.0), ("DMP-002", "P2", 60000.0), ("DMP-003", "P3", 56000.0)):
            close(self, self.table.placement(dump, period).placed_m3, placed)
        self.assertEqual(len(self.table.placements), 7)  # D1 y D2 en los tres periodos y D3, solo en P3

    def test_the_rows_come_in_pairs_period_then_accumulated(self) -> None:
        self.assertEqual([item.key for item in self.table.rows], [(code, flag) for code in ("P1", "P2", "P3") for flag in (False, True)])

    def test_the_warning_is_written_in_both_languages_without_keys(self) -> None:
        """UI-08: ni una clave en el texto; con el nombre del periodo y los destinos, y el K con la marca decimal del idioma."""
        warning = codes(self.table, "res.balance_deficit")[0]
        spanish, english = warning.text("es"), warning.text("en")
        self.assertIn("Año 2", spanish)
        self.assertIn("D1, D2", spanish)
        self.assertIn("1,06", spanish)  # T48: el K máximo, truncado a la baja (1,0667)
        self.assertIn("1.06", english)
        for text in (spanish, english):
            self.assertNotIn("{", text)
            self.assertNotIn("res.", text)


class Ce031ThreeTest(unittest.TestCase):
    """CE-031-03 en la tabla: los términos, lo colocado, la capacidad libre y el K máximo por periodo y acumulados."""

    def setUp(self) -> None:
        self.table = table_of(dd.ce031_03())

    def test_the_period_rows(self) -> None:
        """RF-031-15: P1 150.000 in situ, S 10.000, O 7.500, esponjado 187.500, colocado 190.000, libre 160.000; P2 120.000, R 4.000, 150.000, colocado 154.000, libre 6.000; diferencias 0."""
        p1, p2 = self.table.row("P1"), self.table.row("P2")
        for found, expected in ((p1.insitu_m3, 150000.0), (p1.surplus_m3, 10000.0), (p1.reexcavation_m3, 0.0), (p1.other_fill_m3, 7500.0), (p1.swollen_m3, 187500.0), (p1.placed_m3, 190000.0),
                                (p1.free_m3, 160000.0), (p1.diff_m3, 0.0), (p2.insitu_m3, 120000.0), (p2.surplus_m3, 0.0), (p2.reexcavation_m3, 4000.0), (p2.other_fill_m3, 0.0),
                                (p2.swollen_m3, 150000.0), (p2.placed_m3, 154000.0), (p2.free_m3, 6000.0), (p2.diff_m3, 0.0)):
            close(self, found, expected)
        self.assertEqual((p1.deficit_m3, p2.deficit_m3), (0.0, 0.0))

    def test_the_accumulated_row(self) -> None:
        """Hasta P2: 270.000 in situ, S 10.000, R 4.000, O 7.500, esponjado 337.500, colocado 344.000, libre 6.000, diferencia 0, sin déficit."""
        row = self.table.row("P2", cumulative=True)
        for found, expected in ((row.insitu_m3, 270000.0), (row.surplus_m3, 10000.0), (row.reexcavation_m3, 4000.0), (row.other_fill_m3, 7500.0), (row.swollen_m3, 337500.0),
                                (row.placed_m3, 344000.0), (row.free_m3, 6000.0), (row.diff_m3, 0.0), (row.deficit_m3, 0.0)):
            close(self, found, expected)

    def test_the_slack_and_the_maximum_k(self) -> None:
        """Holgura con el K vigente: 160.000 m³ (45,714 % de los 350.000) en P1 y 6.000 (1,714 %) en P2; K máximo 2,316667 y 1,272222, a ≤ 10⁻⁶."""
        for code, slack, pct, kmax in (("P1", 160000.0, 100.0 * 160000.0 / 350000.0, 347500.0 / 150000.0), ("P2", 6000.0, 100.0 * 6000.0 / 350000.0, 343500.0 / 270000.0)):
            row = self.table.row(code)
            close(self, row.slack_m3, slack)
            close(self, row.slack_pct, pct)
            self.assertLessEqual(abs(row.kmax - kmax), K_TOLERANCE)

    def test_no_warning_when_it_fits_only_the_slack_note(self) -> None:
        """Sin déficit no hay aviso: solo la nota de la holgura de todo el plan (6.000 m³ al final, con el K máximo del último periodo)."""
        self.assertEqual([item for item in self.table.findings if item.severity == "warning"], [])
        notes = codes(self.table, "res.balance_slack")
        self.assertEqual(len(notes), 1)
        close(self, notes[0].values["value"], 6000.0)

    def test_the_names_of_the_periods_default_to_their_codes(self) -> None:
        self.assertEqual(codes(table_of(dd.ce031_04()), "res.balance_deficit")[0].values["period"], "P2")


class ClosedDestinationTest(unittest.TestCase):
    """Un destino que se cierra con capacidad libre: aparte, cerrada sin usar (H-6); y el déficit con cierres es el arrastre, no la comparación literal."""

    def setUp(self) -> None:
        self.case = dd.ce031_03_closed_d1()
        self.table = table_of(self.case)

    def test_the_closed_capacity_is_listed_apart_and_warned(self) -> None:
        """D1 (300.000) cierra tras P1 con 110.000 sin usar: un ``Stranded`` y su aviso, con el destino y el periodo."""
        self.assertEqual([(item.dump, item.period) for item in self.table.stranded], [("DMP-001", "P1")])
        close(self, self.table.stranded_m3, 110000.0)
        found = codes(self.table, "res.balance_stranded")
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0].period, found[0].dump), ("P1", "DMP-001"))
        close(self, found[0].values["value"], 110000.0)
        self.assertEqual(found[0].values["dump"], "D1")

    def test_the_free_capacity_of_the_accumulated_row_includes_what_closed_unused(self) -> None:
        """La libre del periodo es la de los destinos abiertos en él (46.000 en D2 en P2); la acumulada suma la cerrada sin usar de D1 (110.000)."""
        close(self, self.table.row("P2").free_m3, 46000.0)
        close(self, self.table.row("P2", cumulative=True).free_m3, 156000.0)
        close(self, self.table.row("P1").free_m3, 310000.0)
        close(self, self.table.row("P1", cumulative=True).free_m3, 310000.0)

    def test_the_slack_is_that_of_the_usable_capacity(self) -> None:
        """La holgura (y el K máximo) cuentan los destinos abiertos en el periodo: 46.000 m³ (el 23 % de los 200.000 de D2); K máximo 196.000/120.000."""
        row = self.table.row("P2")
        close(self, row.slack_m3, 46000.0)
        close(self, row.slack_pct, 23.0)
        self.assertLessEqual(abs(row.kmax - 196000.0 / 120000.0), K_TOLERANCE)


class WithoutKTest(unittest.TestCase):
    """RF-031-10: sin K de una unidad con volumen, la tabla sale sin esponjado ni diferencia; nunca se supone un K."""

    def setUp(self) -> None:
        self.case = dd.ce031_03_without_k()
        self.table = table_of(self.case)

    def test_the_rows_have_no_swollen_no_difference_no_deficit_no_kmax(self) -> None:
        for row in self.table.rows:
            self.assertIsNone(row.swollen_m3)
            self.assertIsNone(row.diff_m3)
            self.assertIsNone(row.deficit_m3)
            self.assertIsNone(row.slack_m3)
            self.assertIsNone(row.slack_pct)
            self.assertIsNone(row.kmax)
        close(self, self.table.row("P1").insitu_m3, 150000.0)
        close(self, self.table.row("P1").surplus_m3, 10000.0)
        close(self, self.table.row("P2", cumulative=True).insitu_m3, 270000.0)

    def test_nothing_is_placed_and_no_finding_is_made_up(self) -> None:
        """Sin K no se coloca: ni lo colocado por destino ni cerrado sin usar ni aviso de déficit (el aviso de K que falta es de ``terms``)."""
        self.assertEqual((self.table.placements, self.table.stranded, self.table.findings), ((), (), ()))
        for row in self.table.rows:
            self.assertEqual(row.placed_m3, 0.0)

    def test_the_period_that_has_its_k_keeps_its_swollen_waste(self) -> None:
        """Si solo falta el K en un periodo (u2 sin volumen en P1, y sin K), el esponjado de P1 sale y el de P2, no; la acumulada de P2 tampoco (una unidad sin volumen no necesita K, 011)."""
        case = dataclasses.replace(self.case, units=(self.case.units[0], dataclasses.replace(self.case.units[1], in_situ_m3=(0.0, 40000.0))))
        inputs = bt.case_inputs(case)
        result = terms_module.terms(inputs["periods"], inputs["volumes"], inputs["column"], inputs["params"], adjustments=inputs["adjustments"])
        table = place_module.balance(result.terms, bp.capacities_of(case), bp.openings_of(case))
        close(self, table.row("P1").swollen_m3, 100000.0 * 1.2)
        self.assertIsNone(table.row("P2").swollen_m3)
        self.assertIsNone(table.row("P2", cumulative=True).swollen_m3)
        self.assertIsNone(table.row("P1").deficit_m3)


class DeficitVariantsTest(unittest.TestCase):
    """El aviso en sus casos: K máximo menor que 1, sin K máximo, destinos llenos, y lo que piden de más las demás entidades (falta, no déficit)."""

    def test_a_maximum_k_below_one_is_warned_with_the_deficit(self) -> None:
        """100.000 m³ in situ (K 1,2) en un destino de 90.000: déficit 30.000; K máximo 0,9 < 1: los dos avisos."""
        table = table_of(single(1, (100000.0,), 1.2, 90000.0))
        warning = codes(table, "res.balance_deficit")[0]
        close(self, warning.value, 30000.0)
        close(self, warning.values["kmax"], 0.9)
        below = codes(table, "res.balance_kmax_below_one")
        self.assertEqual(len(below), 1)
        close(self, below[0].values["value"], 0.9)
        close(self, table.row("P1").kmax, 0.9)

    def test_when_nothing_fits_at_all_there_is_no_maximum_k_and_it_is_said(self) -> None:
        """Estéril suelto de 100.000 m³ en 60.000: ni con K = 0 cabe; el aviso no inventa un K (dice «ninguno») y la fila no tiene K máximo (``None``: no «falta un K»)."""
        table = table_of(single(1, (100000.0,), None, 60000.0, loose=True))
        warning = codes(table, "res.balance_deficit")[0]
        close(self, warning.value, 40000.0)
        self.assertEqual(warning.text("es").count("ninguno"), 1)
        self.assertIn("none", warning.text("en"))
        self.assertIsNone(table.row("P1").kmax)
        close(self, table.row("P1").deficit_m3, 40000.0)
        self.assertEqual(codes(table, "res.balance_kmax_below_one"), [])

    def test_the_limit_sentence_of_the_deficit_warning_depends_on_whether_there_is_a_maximum_k(self) -> None:
        """T16 (hallazgo de la T15): con K máximo, «con el que todavía cabe»; sin él, que no lo hay y por qué (ni con K = 0 cabe), **sin** «con el que todavía cabe», que se leía «ninguno (con el que
        todavía cabe)»; ni «ninguno» ni «none» repetidos; en los dos idiomas y sin claves."""
        bounded = codes(table_of(single(1, (100000.0,), 1.2, 90000.0)), "res.balance_deficit")[0]
        es, en = bounded.text("es"), bounded.text("en")
        for needed in ("K máximo admisible del periodo: 0,9", "con el que todavía cabe"):
            self.assertIn(needed, es)
        for needed in ("Maximum admissible K of the period: 0.9", "with which it still fits"):
            self.assertIn(needed, en)
        close(self, bounded.values["kmax"], 0.9)
        never = codes(table_of(single(1, (100000.0,), None, 60000.0, loose=True)), "res.balance_deficit")[0]
        es, en = never.text("es"), never.text("en")
        self.assertNotIn("con el que todavía cabe", es)
        self.assertNotIn("with which it still fits", en)
        for needed in ("ninguno", "K = 0", "lo suelto"):
            self.assertIn(needed, es)
        for needed in ("none", "K = 0", "loose"):
            self.assertIn(needed, en)
        for text in (es, en):
            self.assertNotIn("?", text)
            self.assertNotIn("{", text)

    def test_the_limit_sentence_of_a_period_with_nothing_to_swell_says_so(self) -> None:
        """Sin estéril in situ que esponjar ningún K cambia el resultado: la frase lo dice y no inventa un K (``KMax.limit``)."""
        found = place_module.KMax("P1", "no_swell", None, 100.0, 0.0, 5.0, 1)
        self.assertIn("ninguno", str(found.limit()))
        self.assertIn("no in-situ waste", found.limit().shown("en"))
        self.assertNotIn("con el que todavía cabe", str(found.limit()))

    def test_the_deficit_is_given_again_while_it_persists_and_grows(self) -> None:
        """Dos periodos que no caben (60.000 y 50.000 esponjados en 50.000): 10.000 en P1 y 60.000 acumulados en P2; un aviso por periodo con su déficit acumulado."""
        table = table_of(single(2, (50000.0, 50000.0), 1.2, 50000.0))
        found = codes(table, "res.balance_deficit")
        self.assertEqual([item.period for item in found], ["P1", "P2"])
        close(self, found[0].value, 10000.0)
        close(self, found[1].value, 70000.0)
        close(self, table.row("P2").deficit_m3, 60000.0)
        close(self, table.row("P2", cumulative=True).deficit_m3, 70000.0)

    def test_a_hole_not_yet_dug_is_not_named_among_the_full_destinations(self) -> None:
        """Un hueco con capacidad 0 en P1 cuenta como lleno para ``place``, pero no se nombra: solo D1; sin ningún destino con capacidad, «ninguno»."""
        case = single(1, (100000.0,), 1.2, 50000.0)
        capacities = [model.DumpCapacity("DMP-001", "D1", 1, capacity_m3=50000.0), model.DumpCapacity("DMP-002", "Hueco", 2, by_period={"P1": 0.0})]
        openings = [model.Opening("P1", "DMP-001"), model.Opening("P1", "DMP-002")]
        table = place_module.balance(bp.terms_of(case), capacities, openings)
        self.assertEqual(codes(table, "res.balance_deficit")[0].values["dumps"], "D1")
        only_hole = place_module.balance(bp.terms_of(case), capacities[1:], openings[1:])
        self.assertEqual(codes(only_hole, "res.balance_deficit")[0].values["dumps"], "ninguno")

    def test_with_no_destination_open_the_whole_waste_is_deficit(self) -> None:
        """Sin ningún destino abierto: el déficit es todo el esponjado, ``ninguno`` lleno y sin K máximo útil (0: nada esponjado cabe, < 1)."""
        case = single(1, (100000.0,), 1.2, 50000.0)
        table = place_module.balance(bp.terms_of(case), [model.DumpCapacity("DMP-001", "D1", 1, capacity_m3=50000.0)], [])
        found = codes(table, "res.balance_deficit")[0]
        close(self, found.value, 120000.0)
        self.assertEqual(found.values["dumps"], "ninguno")
        close(self, table.row("P1").kmax, 0.0)

    def test_what_the_other_entities_ask_for_beyond_the_waste_is_missing_not_a_deficit(self) -> None:
        """Las demás entidades piden 10.000 y solo hay 6.000: faltan 4.000 (``res.balance_missing_fill``); no hay déficit de capacidad ni aviso de déficit."""
        table = table_of(single(1, (5000.0,), 1.2, 100000.0, other=(10000.0,)))
        found = codes(table, "res.balance_missing_fill")
        self.assertEqual(len(found), 1)
        close(self, found[0].values["value"], 4000.0)
        close(self, found[0].values["fill"], 10000.0)
        close(self, found[0].values["available"], 6000.0)
        self.assertEqual(codes(table, "res.balance_deficit"), [])
        self.assertEqual(table.row("P1").deficit_m3, 0.0)
        close(self, table.row("P1").diff_m3, -4000.0)

    def test_a_warning_never_stops_the_table(self) -> None:
        """El aviso no es un error: la tabla se entrega completa con el déficit (no impide crear)."""
        table = table_of(dd.ce031_04())
        self.assertEqual(len(table.rows), 6)
        self.assertTrue(all(item.severity in ("warning", "note") for item in table.findings))


class AgainstTheHandBalanceTest(unittest.TestCase):
    """40 casos aleatorios (con cierres) contra ``hand_place`` y ``hand_kmax``: cada fila, a ≤ 10⁻⁹."""

    def test_rows_follow_the_hand_balance(self) -> None:
        for seed in range(40):
            with self.subTest(seed=seed):
                case = dd.random_case(seed, 5, 6, 4)
                hand = dd.hand_place(case)
                table = table_of(case)
                for index, name in enumerate(case.periods):
                    period, accumulated = table.row(name), table.row(name, cumulative=True)
                    expected = hand.periods[index]
                    close(self, period.swollen_m3, expected.swollen_m3 + expected.loose_m3)
                    close(self, period.placed_m3, sum(expected.placed_m3))
                    close(self, period.free_m3, sum(expected.free_end_m3))
                    close(self, accumulated.deficit_m3, expected.carry_m3)
                    close(self, period.deficit_m3, max(0.0, expected.carry_m3 - (hand.periods[index - 1].carry_m3 if index else 0.0)))
                    close(self, period.diff_m3, expected.difference_m3)
                    close(self, accumulated.placed_m3, sum(sum(item.placed_m3) for item in hand.periods[: index + 1]))
                    close(self, accumulated.swollen_m3, sum(item.swollen_m3 + item.loose_m3 for item in hand.periods[: index + 1]))
                    close(self, accumulated.diff_m3, sum(item.difference_m3 for item in hand.periods[: index + 1]))
                close(self, table.stranded_m3, hand.stranded_m3)
                deficits = [item for item in codes(table, "res.balance_deficit")]
                self.assertEqual([item.period for item in deficits], [name for index, name in enumerate(case.periods) if hand.periods[index].carry_m3 > 1e-9])

    def test_the_maximum_k_of_each_period_is_the_hand_bisection(self) -> None:
        for seed in range(10):
            with self.subTest(seed=seed):
                case = dd.random_case(seed, 4, 5, 3)
                table = table_of(case)
                for index, name in enumerate(case.periods):
                    expected = dd.hand_kmax(case, index)
                    found = table.row(name).kmax
                    if expected != expected or expected == float("inf"):  # no hay K máximo (nan: ni con K = 0 cabe; inf: nada que esponjar)
                        self.assertIsNone(found)
                    else:
                        self.assertLessEqual(abs(found - expected), K_TOLERANCE * max(1.0, expected))
                    self.assertEqual(table.row(name, cumulative=True).kmax, found)


class OneTableTest(unittest.TestCase):
    """P-11: los periodos declarados por la persona y los del plan de la 022 dan la misma tabla; mismas entradas, mismos bits; ninguna entrada cambia."""

    def build(self, kind: str, source: str) -> Any:
        case = dd.ce031_04()
        plan = model.BalancePlan("b", "Balance", tuple(model.Period(name, name, source, kind) for name in case.periods))
        inputs = bt.case_inputs(case)
        result = terms_module.terms([item.code for item in plan.periods], **{key: value for key, value in inputs.items() if key != "periods"})
        return place_module.balance(result.terms, bp.capacities_of(case), bp.openings_of(case), period_names={item.code: item.shown for item in plan.periods})

    def test_declared_periods_and_the_plan_of_the_022_give_the_same_table(self) -> None:
        declared, from_plan = self.build("units", "cubicacion"), self.build("advances", "plan_avances")
        self.assertEqual(declared, from_plan)
        self.assertEqual(len(codes(declared, "res.balance_deficit")), 1)

    def test_same_inputs_same_bits(self) -> None:
        self.assertEqual(table_of(dd.ce031_04()), table_of(dd.ce031_04()))
        self.assertEqual(repr(table_of(dd.ce031_03())), repr(table_of(dd.ce031_03())))

    def test_no_input_changes(self) -> None:
        case = dd.ce031_04()
        terms, capacities, openings = bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)
        before = repr((terms, capacities, openings))
        place_module.balance(terms, capacities, openings, period_names={"P1": "Uno"})
        self.assertEqual(repr((terms, capacities, openings)), before)

    def test_the_order_of_the_destinations_and_openings_does_not_matter(self) -> None:
        case = dd.ce031_04()
        terms, capacities, openings = bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)
        self.assertEqual(place_module.balance(terms, capacities, openings), place_module.balance(terms, list(reversed(capacities)), list(reversed(openings))))


class ErrorsTest(unittest.TestCase):
    """Errores del programa, como los de ``place``."""

    def test_a_repeated_priority_and_an_unknown_opening_are_errors(self) -> None:
        case = dd.ce031_03()
        terms, capacities, openings = bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)
        repeated = [model.DumpCapacity(item.dump, item.name, 1, capacity_m3=item.capacity_m3) for item in capacities]
        with self.assertRaises(ValueError):
            place_module.balance(terms, repeated, openings)
        with self.assertRaises(ValueError):
            place_module.balance(terms, capacities, [*openings, model.Opening("P9", "DMP-001")])

    def test_wrong_types(self) -> None:
        case = dd.ce031_03()
        with self.assertRaises(TypeError):
            place_module.balance("terms", bp.capacities_of(case), bp.openings_of(case))
        with self.assertRaises(TypeError):
            place_module.balance(bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case), period_names=["P1"])

    def test_a_plan_without_periods_gives_an_empty_table(self) -> None:
        table = place_module.balance(model.Terms(()), [], [])
        self.assertEqual((table.rows, table.placements, table.stranded, table.findings), ((), (), (), ()))


class ScaleTest(unittest.TestCase):
    """RNF-031-03: el balance de 10 destinos × 20 periodos × 10 unidades, con su tabla y el K máximo de cada periodo, en ≤ 2 s."""

    def test_the_table_of_10_by_20_is_given_in_two_seconds(self) -> None:
        case = dd.scale_balance_case()
        terms, capacities, openings = bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)
        started = time.perf_counter()
        table = place_module.balance(terms, capacities, openings)
        elapsed = time.perf_counter() - started
        self.assertEqual(len(table.rows), 40)
        self.assertLessEqual(elapsed, 2.0, f"la tabla de 10 × 20 tardó {elapsed:.3f} s")


if __name__ == "__main__":
    unittest.main()
