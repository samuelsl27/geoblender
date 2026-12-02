# SPDX-License-Identifier: GPL-3.0-or-later
"""HITO H1 del balance de tierras (spec 031, T17; HU-031-2 y HU-031-3; RF-031-09 a 12, 14 a 16, 18 y 19; CE-031-03 y CE-031-04; plan 031 §7.1, §7.3 y §7.5).

El balance **sin Blender y sin proyecto**, de punta a punta y con las mismas piezas que usarán ``res.balance`` y los diálogos del K (T21, T22 y T32), sin atajos de prueba: los términos con **el motor de la
011** (``balance_terms.terms``, A8: el estéril in situ por unidad, su K, el esponjado, los excedentes, la re-excavación y lo que colocan las demás entidades), la colocación por prioridad con arrastre (A9),
el K máximo admisible (A10), la tabla por periodo y acumulada con su aviso temprano (A11) y la hipótesis que cierra el balance (A12). Si la colocación o el aviso fallaran, todo lo del proyecto y de la interfaz
sería indistinguible de un fallo de la orden (``tasks.md``, H1). Los datos, los de ``tests.support.dump_data``; los números a mano, los de la spec y los del oráculo independiente ``hand_place``
(la 011 y la T04 lo dan; los hitos no repiten sus oráculos, los usan).

- **CE-031-03** (RF-031-09 a 12 y 19; T12 a T14): dos unidades estériles con K distintos (1,20 y 1,35) y dos destinos con prioridad dan los términos del balance (187.500 + 10.000 = 197.500 y 150.000 + 4.000 =
  154.000 m³ disponibles), lo colocado y la capacidad libre de cada destino y el K máximo admisible (2,316667 y 1,272222) iguales al cálculo a mano (≤ 10⁻⁹ relativo; K a ≤ 10⁻⁶), con una unidad suelta y
  con un destino que se cierra; con el K máximo en todas las unidades el estéril cabe justo.
- **CE-031-04** (RF-031-15 y 16; T15): tres periodos en los que el segundo no cabe: el aviso sale **en el segundo** (no al final), con el déficit acumulado exacto (20.000 m³), los destinos llenos y el K máximo
  del periodo (1,0667); el tercero vuelve a caber y la tabla trae una sola fila por periodo y acumulada.
- **RF-031-10** (T12): una unidad estéril con volumen y sin K da el balance sin esponjado ni diferencia, con la unidad y el parámetro que faltan; nunca se supone un K.
- **RF-031-14** (T16): un caso inventado (K = 1,40 frente a 1,10 con un destino de 280.000 m³): la hipótesis que cierra (o abre) el balance se avisa con el valor anterior, el nuevo y el efecto
  (28.000 m³) **por los dos caminos** (al recalcular y antes de aceptar el cambio), y sin motivo no se acepta.
- **RF-031-11, 18 y 19** (T13): la capacidad de un destino es un **dato** que el balance lee por su papel: la de una escombrera exterior calculada de verdad por el dominio (``des.dump``) y la de un relleno de hueco por
  periodo (A7) se colocan igual que el cálculo a mano, sin que el balance importe geometría.
- **La determinación y las entradas**: mismas entradas, mismas tablas; el orden en que se dan los destinos no cambia nada (decide la prioridad) y ninguna entrada cambia.
- **Las cifras de §7.3** (RNF-031-03), anotadas en el informe de salida: el balance de 10 destinos × 20 periodos y el K máximo de cada periodo, con el presupuesto de la spec (≤ 2 s).

**Lo que este hito no cubre** (y qué tarea lo cubre): los requisitos 13, 17 y 20 a 24 de la spec (la operación ``res.balance``, la cascada del K, el estado por periodo, las capas, la vista y la interfaz: T18 a
T32); los periodos que salen del plan de avances de la 022 y las demás entidades de relleno **de un proyecto** (T21 y T22); los bancos privados (CE-031-06 y CE-031-07: T35 y T36) y el ensayo con
personas (CE-031-08: T38); el destino (``milestone_dump_h1.py``).

Paso «hito» (P-15): el balance a escala y las clases con la geometría del destino pasan de 1 s en conjunto; el «verde» (``tools/check.py``) no lo descubre y lo ejecuta el paso «hito» de ``--completo``.
"""

from __future__ import annotations

import dataclasses
import math
import random
import sys
import time
import unittest
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design import test_dump_domain as td
from tests.unit.design import test_dump_hole as hole_tests
from tests.unit.reserves import test_balance_guard as bg
from tests.unit.reserves import test_balance_place as bp
from tests.unit.reserves import test_balance_terms as bt

balance_model = import_geoblender("reserves.balance_model")
guard = import_geoblender("reserves.balance_guard")
place_module = import_geoblender("reserves.balance_place")
terms_module = import_geoblender("reserves.balance_terms")
dump_domain = import_geoblender("design.dump_domain")
dump_hole = import_geoblender("design.dump_hole")
dump_model = import_geoblender("design.dump_model")
dump_surface = import_geoblender("design.dump_surface")

REPORT: list[str] = []
"""Las cifras medidas, para el informe de salida."""
REL = 1e-9
K_TOLERANCE = 1e-6
BUDGET_BALANCE_S = 2.0
"""RNF-031-03: el balance de 10 destinos × 20 periodos con el K máximo de cada periodo, ≤ 2 s."""
KMAX_P1 = 347500.0 / 150000.0
KMAX_P2 = 343500.0 / 270000.0
KMAX_P2_WITH_D1_CLOSED = 196000.0 / 120000.0
KMAX_P2_WITH_LOOSE = (350000.0 - 15000.0 - 10000.0 - 4000.0 + 7500.0) / 270000.0


def tearDownModule() -> None:
    """El informe corto del H1 (a la salida de errores)."""
    print("\nINFORME H1 DEL BALANCE (T17):\n  " + "\n  ".join(REPORT), file=sys.stderr)


def close(test: unittest.TestCase, found: float | None, expected: float, rel: float = REL) -> None:
    test.assertIsNotNone(found)
    test.assertLessEqual(abs(found - expected), rel * max(abs(expected), 1.0), f"{found!r} no es {expected!r}")


def balance_of(case: Any, *, names: dict[str, str] | None = None) -> tuple[Any, Any]:
    """Los términos con el motor de la 011 (``balance_terms.terms``) y la tabla del balance con ellos: lo que hará ``res.balance``."""
    found = bt.run_case(case)
    return found, place_module.balance(found.terms, bp.capacities_of(case), bp.openings_of(case), period_names=names)


def kmax_of(case: Any, period: str, k: float | None = None) -> Any:
    return place_module.max_admissible_k(bp.terms_of(case, k), bp.capacities_of(case), bp.openings_of(case), period)


# --- CE-031-03 ---------------------------------------------------------------------------------------------------------------------------------


class Ce03Test(unittest.TestCase):
    """CE-031-03: los términos del balance (con el motor de la 011), lo colocado, la capacidad libre y el K máximo admisible, iguales al cálculo a mano."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.ce031_03()
        cls.found, cls.table = balance_of(cls.case)
        cls.hand = dd.hand_place(cls.case)

    def test_the_terms_with_the_engine_of_the_011_are_the_hand_terms(self) -> None:
        """RF-031-09, CE-031-03: por unidad V·K (100.000·1,20 + 50.000·1,35 = 187.500 y 80.000·1,20 + 40.000·1,35 = 150.000), con los excedentes S = 10.000 y la re-excavación R = 4.000: 197.500 y 154.000
        disponibles y lo que colocan las demás entidades (7.500 y 0), a ≤ 10⁻⁹ relativo; sin parámetros que falten ni avisos."""
        p1, p2 = self.found.terms.periods
        for found, expected in ((p1.swollen_m3, 187500.0), (p1.available_m3, 197500.0), (p1.other_fill_m3, 7500.0), (p2.swollen_m3, 150000.0), (p2.available_m3, 154000.0), (p2.other_fill_m3, 0.0)):
            close(self, found, expected)
        self.assertEqual([(unit.unit, unit.k) for unit in p1.units], [("u1", 1.2), ("u2", 1.35)])
        self.assertEqual((self.found.missing, self.found.findings), ((), ()))
        for period, hand in zip(self.found.terms.periods, self.hand.periods, strict=True):
            close(self, period.available_m3, hand.available_m3)

    def test_what_is_placed_in_each_destination_and_what_is_left_free_is_the_hand_placement(self) -> None:
        """RF-031-11, RF-031-19, CE-031-03: P1 coloca 190.000 (D1 150.000 y D2 40.000; libres 0 y 160.000) y P2 154.000 (D1 0 y D2 154.000; libres 0 y 6.000), sin arrastre; ninguna fila de la tabla
        es de un destino que no esté abierto y ningún destino recibe más que su capacidad."""
        for dump, period, placed, free in (("DMP-001", "P1", 150000.0, 0.0), ("DMP-002", "P1", 40000.0, 160000.0), ("DMP-001", "P2", 0.0, 0.0), ("DMP-002", "P2", 154000.0, 6000.0)):
            row = self.table.placement(dump, period)
            close(self, row.placed_m3, placed)
            close(self, row.free_after_m3, free)
        for dump, capacity in (("DMP-001", 150000.0), ("DMP-002", 200000.0)):
            self.assertLessEqual(max(item.cumulative_m3 for item in self.table.placements if item.dump == dump), capacity)
        for index, hand in enumerate(self.hand.periods):
            for position, code in enumerate(("DMP-001", "DMP-002")):
                close(self, self.table.placement(code, hand.name).placed_m3, hand.placed_m3[position])
            close(self, self.table.row(hand.name).placed_m3, math.fsum(hand.placed_m3))
            self.assertEqual(self.table.row(hand.name).deficit_m3, 0.0, index)

    def test_the_equation_closes_to_1e_9_relative_in_every_row(self) -> None:
        """RF-031-09, CE-031-03: la diferencia (disponible − colocado) es 0 en las filas de cada periodo y acumuladas, y la ecuación de los términos cuadra con la colocación a ≤ 10⁻⁹ relativo."""
        placed = bp.run(self.case)
        for term in self.found.terms.periods:
            for cumulative in (False, True):
                close(self, self.table.row(term.period, cumulative=cumulative).diff_m3, 0.0)
            period = placed.period(term.period)
            residual = terms_module.equation_residual(term, period.placed_m3, period.carry_in_m3, period.carry_out_m3, period.missing_m3)
            self.assertLessEqual(abs(residual), REL * term.available_m3)

    def test_the_maximum_k_is_the_hand_closed_form_and_with_it_the_waste_fits_exactly(self) -> None:
        """RF-031-12, CE-031-03: el K máximo admisible de P1 (347.500/150.000) y de P2 (343.500/270.000) es el del cálculo a mano a ≤ 10⁻⁶ en la tabla y en la función; la holgura con los K vigentes es
        160.000 y 6.000 m³ (45,714 y 1,714 % de los 350.000) y con el K máximo en todas las unidades el estéril cabe justo (sin déficit y con ≤ 10⁻³ m³ de holgura)."""
        for code, expected in (("P1", KMAX_P1), ("P2", KMAX_P2)):
            self.assertLessEqual(abs(self.table.row(code).kmax - expected), K_TOLERANCE)
            self.assertLessEqual(abs(kmax_of(self.case, code).kmax - expected), K_TOLERANCE)
        close(self, kmax_of(self.case, "P1").slack_m3, 160000.0)
        close(self, kmax_of(self.case, "P2").slack_m3, 6000.0)
        close(self, kmax_of(self.case, "P2").slack_pct, 100.0 * 6000.0 / 350000.0)
        fits = kmax_of(self.case, "P2", kmax_of(self.case, "P2").kmax)
        self.assertEqual(fits.deficit_m3, 0.0)
        self.assertLessEqual(fits.slack_m3, 1e-3)

    def test_a_loose_unit_and_a_closed_destination_change_the_maximum_k_as_the_hand_says(self) -> None:
        """RF-031-12, CE-031-03: una unidad suelta (no se esponja) resta su volumen de la capacidad ((350.000 − 15.000 − 10.000 − 4.000 + 7.500)/270.000) y un destino cerrado tras P1 deja de contar en
        P2 ((200.000 − 4.000)/120.000, no los 1,8278 de la forma cerrada con los dos destinos); la capacidad cerrada sin usar (110.000 m³) se da aparte."""
        self.assertLessEqual(abs(kmax_of(dd.ce031_03_with_loose(), "P2").kmax - KMAX_P2_WITH_LOOSE), K_TOLERANCE)
        closed = dd.ce031_03_closed_d1()
        self.assertLessEqual(abs(kmax_of(closed, "P2").kmax - KMAX_P2_WITH_D1_CLOSED), K_TOLERANCE)
        self.assertLessEqual(abs(kmax_of(closed, "P1").kmax - 497500.0 / 150000.0), K_TOLERANCE)
        close(self, bp.run(closed).stranded_m3, 110000.0)
        close(self, place_module.balance(bp.terms_of(closed), bp.capacities_of(closed), bp.openings_of(closed)).stranded_m3, 110000.0)

    def test_random_cases_agree_with_the_independent_hand_oracle(self) -> None:
        """RF-031-09, RF-031-11, RF-031-12: 30 casos aleatorios con semilla (dos a cuatro unidades, hasta seis periodos y cuatro destinos con aperturas y cierres, y unidades sueltas) dan lo colocado, el
        arrastre y el K máximo del oráculo ``hand_place`` y ``hand_kmax`` (independiente del módulo) a ≤ 10⁻⁹ relativo y a ≤ 10⁻⁶ de K."""
        generator = random.Random(dd.SCALE_BALANCE_SEED)
        for index in range(30):
            case = dd.random_case(generator.randrange(10**6), generator.randint(2, 4), generator.randint(2, 6), generator.randint(2, 4))
            with self.subTest(case=index):
                hand, found = dd.hand_place(case), bp.run(case)
                for hand_period, period in zip(hand.periods, found.periods, strict=True):
                    close(self, period.placed_m3, math.fsum(hand_period.placed_m3))
                    close(self, period.carry_out_m3, hand_period.carry_m3)
                close(self, found.stranded_m3, hand.stranded_m3)
                for position, name in enumerate(case.periods):
                    expected = dd.hand_kmax(case, position)
                    result = kmax_of(case, name)
                    if result.state == "bounded":
                        self.assertLessEqual(abs(result.kmax - expected), K_TOLERANCE, name)


class MissingKTest(unittest.TestCase):
    """RF-031-10: una unidad estéril con volumen y sin K da el balance sin esponjado ni diferencia, con la unidad y el parámetro que faltan; nunca se supone un K."""

    def test_the_balance_comes_without_swollen_waste_or_difference_and_says_what_is_missing(self) -> None:
        """RF-031-10, CE-031-03: sin el K de u2 (90.000 m³ de estéril) el balance no da estéril esponjado ni diferencia ni K máximo (``None``, nunca un valor supuesto), el aviso trae la unidad, el parámetro
        (**por su nombre**, nunca su clave) y el volumen, y no hay ningún destino colocado a ciegas."""
        found, table = balance_of(dd.ce031_03_without_k())
        self.assertEqual([(item.unit, item.key) for item in found.missing], [("u2", "res.unit.u2.swell")])
        warning = found.findings[0]
        self.assertEqual((warning.code, warning.severity), ("res.balance_k_missing", "warning"))
        text = warning.text("es")
        for needed in ("«u2»", "Esponjado (K) de «u2»", "no se supone ningún K"):
            self.assertIn(needed, text)
        self.assertNotIn("res.unit", text)
        for row in table.rows:
            self.assertEqual((row.swollen_m3, row.diff_m3, row.deficit_m3, row.kmax), (None, None, None, None))
        self.assertTrue(all(unit.k is None for unit in found.terms.periods[0].units if unit.unit == "u2"))


# --- CE-031-04 ---------------------------------------------------------------------------------------------------------------------------------


class Ce04Test(unittest.TestCase):
    """CE-031-04: tres periodos, el segundo no cabe: el aviso sale en el segundo con el déficit acumulado exacto."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.ce031_04()
        cls.found, cls.table = balance_of(cls.case, names={"P1": "Año 1", "P2": "Año 2", "P3": "Año 3"})
        cls.hand = dd.hand_place(cls.case)

    def warnings(self) -> list[Any]:
        return [item for item in self.table.findings if item.code == "res.balance_deficit"]

    def test_the_warning_comes_in_the_second_period_and_not_at_the_end(self) -> None:
        """RF-031-16, CE-031-04: un solo aviso de déficit, en P2 (no esperó al final del plan), con 20.000 m³ (120.000 esponjados frente a 40.000 en D1 y 60.000 en D2), D1 y D2 llenos y el K máximo del
        periodo (160.000/150.000 = 1,0667, menor que el K vigente 1,2); el periodo que el aviso nombra es el de la primera fila con déficit del cálculo a mano."""
        found = self.warnings()
        self.assertEqual([item.period for item in found], ["P2"])
        warning = found[0]
        close(self, warning.value, 20000.0)
        self.assertEqual((warning.values["period"], warning.values["dumps"], warning.severity), ("Año 2", "D1, D2", "warning"))
        self.assertLessEqual(abs(warning.values["kmax"] - 160000.0 / 150000.0), K_TOLERANCE)
        self.assertEqual(self.case.periods[dd.hand_first_deficit_period(self.hand)], "P2")
        for needed in ("Año 2", "D1, D2", "1,06"):  # RF-031-15 (T48): el K máximo se escribe truncado a la baja (1,0667 se lee «1,06»)
            self.assertIn(needed, warning.text("es"))
        self.assertIn("1.06", warning.text("en"))
        for text in (warning.text("es"), warning.text("en")):
            self.assertNotIn("{", text)
            self.assertNotIn("res.", text)

    def test_the_accumulated_deficit_is_the_exact_hand_one_and_the_next_period_fits_again(self) -> None:
        """RF-031-15, RF-031-16, CE-031-04: el déficit acumulado de cada periodo es 0 · 20.000 · 0 (la comparación literal de la spec: esponjado acumulado menos la capacidad acumulada de los destinos abiertos);
        P3 abre D3 y lo absorbe (56.000 colocados, 144.000 libres, K máximo 2) y no vuelve a avisar; la nota de holgura sale una sola vez al final (144.000 m³, 40 %)."""
        for index, (code, deficit) in enumerate((("P1", 0.0), ("P2", 20000.0), ("P3", 0.0))):
            self.assertEqual(self.table.row(code, cumulative=True).deficit_m3, deficit)
            close(self, dd.hand_literal_deficit(self.case, index), deficit if deficit else 0.0)
        p3 = self.table.row("P3")
        close(self, p3.placed_m3, 56000.0)
        close(self, p3.free_m3, 144000.0)
        self.assertLessEqual(abs(p3.kmax - 2.0), K_TOLERANCE)
        notes = [item for item in self.table.findings if item.code == "res.balance_slack"]
        self.assertEqual([(item.period, item.severity) for item in notes], [("P3", "note")])
        close(self, notes[0].values["value"], 144000.0)
        close(self, notes[0].values["percent"], 40.0)

    def test_the_table_has_one_row_per_period_and_accumulated_with_the_hand_numbers(self) -> None:
        """RF-031-15, RF-031-19: una fila por periodo y otra acumulada (la tabla de salida, una sola para los periodos declarados y los del plan, P-11) con el esponjado, lo colocado, la capacidad libre y el
        K máximo del cálculo a mano (60.000 · 120.000 · 36.000; 60.000 · 100.000 · 56.000; 100.000 · 0 · 144.000; 3,2 · 1,0667 · 2)."""
        self.assertEqual([item.key for item in self.table.rows], [(code, flag) for code in ("P1", "P2", "P3") for flag in (False, True)])
        for code, swollen, placed, free, kmax in (("P1", 60000.0, 60000.0, 100000.0, 3.2), ("P2", 120000.0, 100000.0, 0.0, 160000.0 / 150000.0), ("P3", 36000.0, 56000.0, 144000.0, 2.0)):
            row = self.table.row(code)
            close(self, row.swollen_m3, swollen)
            close(self, row.placed_m3, placed)
            close(self, row.free_m3, free)
            self.assertLessEqual(abs(row.kmax - kmax), K_TOLERANCE)
        for hand, period in zip(self.hand.periods, ("P1", "P2", "P3"), strict=True):
            close(self, self.table.row(period).free_m3, math.fsum(hand.free_end_m3))
            close(self, self.table.row(period).placed_m3, math.fsum(hand.placed_m3))


# --- RF-031-14 -----------------------------------------------------------------------------------------------------------------------------------


class HypothesisTest(unittest.TestCase):
    """RF-031-14: una hipótesis que cierra (o abre) el balance se avisa con el valor anterior, el nuevo y el efecto, y no se acepta sin motivo (principio 2)."""

    def test_a_k_that_closes_the_balance_is_warned_with_both_values_and_the_effect(self) -> None:
        """RF-031-14: K de 1,40 a 1,10 con un destino de 280.000 m³ (308.000 esponjados frente a 242.000): sobran 28.000 m³ y con 1,10 caben; el aviso trae el parámetro por su nombre, 1,40, 1,10 y los 28.000
        m³ de efecto (a mano), en los dos idiomas y sin claves; **el mismo aviso** al recalcular (A) y antes de aceptar el cambio en el diálogo (B)."""
        before, after = bg.job_of(bg.closing_case(1.40)), bg.job_of(bg.closing_case(1.10))
        (found,) = guard.closing_effect(before, after)
        self.assertEqual((found.direction, found.previous, found.new, found.key), ("closed", 1.40, 1.10, bg.K_KEY))
        close(self, found.effect_m3, 308000.0 - 280000.0)
        close(self, found.effect_m3, bg.hand_deficit(bg.closing_case(1.40)) - bg.hand_deficit(bg.closing_case(1.10)))
        finding = found.finding()
        self.assertEqual((finding.code, finding.severity), ("res.balance_closed_by_hypothesis", "warning"))
        es, en = finding.text("es"), finding.text("en")
        for needed in ("Esponjado (K) de «u1»", "1,40", "1,10", bg.AMOUNT_ES, "de déficit a cierre"):
            self.assertIn(needed, es)
        for needed in ("Swell (K) of «u1»", "1.40", "1.10", bg.AMOUNT_EN):
            self.assertIn(needed, en)
        proposed = {**before.params, bg.K_KEY: 1.10}
        self.assertEqual(guard.closing_effect(before, before, before.params, proposed), (found,), "(B): el diálogo da el mismo aviso con el balance vigente")
        REPORT.append(f"RF-031-14: K 1,40 → 1,10 cierra el balance con un efecto de {found.effect_m3:,.1f} m³ (a mano, 28.000)")

    def test_the_opposite_way_opens_a_deficit_and_what_does_not_cross_zero_is_not_warned(self) -> None:
        """RF-031-14 «o al revés»: de 1,10 a 1,40 el balance pasa de cierre a déficit con el mismo efecto y signo −; lo que no cruza el 0 (de 1,40 a 1,55, de 1,10 a 1,15) o no cambia nada no avisa."""
        (found,) = guard.closing_effect(bg.job_of(bg.closing_case(1.10)), bg.job_of(bg.closing_case(1.40)))
        self.assertEqual(found.direction, "opened")
        close(self, found.effect_m3, -28000.0)
        self.assertEqual(found.finding().code, "res.balance_opened_by_hypothesis")
        for before, after in ((1.40, 1.55), (1.10, 1.15), (1.15, 1.15)):
            self.assertEqual(guard.closing_effect(bg.job_of(bg.closing_case(before)), bg.job_of(bg.closing_case(after))), (), (before, after))

    def test_a_change_that_closes_the_balance_is_not_accepted_without_a_reason(self) -> None:
        """RF-031-14, principio 2: sin motivo (``None``, vacío o en blanco) el cambio que cierra o abre se rechaza **sin escribir nada**, con el parámetro, los dos valores y el efecto; con motivo se
        acepta, y un cambio sin aviso no pide ninguno."""
        found = guard.closing_effect(bg.job_of(bg.closing_case(1.40)), bg.job_of(bg.closing_case(1.10)))
        for reason in (None, "", "   "):
            with self.assertRaises(Exception) as caught:
                guard.require_reason(found, reason, balance="Plan A")
            self.assertEqual(getattr(caught.exception, "code", ""), "res.balance_hypothesis_no_reason", reason)
            text = str(caught.exception)
            for needed in ("1,40", "1,10"):
                self.assertIn(needed, text)
        self.assertIsNone(guard.require_reason(found, "Dato de la propiedad, acta del 12/11", balance="Plan A"))
        self.assertIsNone(guard.require_reason((), None))


# --- RF-031-11, 18 y 19: la capacidad es un dato ----------------------------------------------------------------------------------------------------


def exterior_capacity() -> float:
    """La capacidad (m³) de una escombrera exterior de 80 × 80 m sobre terreno llano calculada **de verdad** con las piezas de ``des.dump`` (celdas, envolvente exacta y curva de capacidad)."""
    grid = hole_tests.make_grid()
    shape = grid.shape
    job = dump_model.DumpJob(spec=td.make_spec(metric="exact"), grid=grid, support=dd.flat_terrain(hole_tests.ROWS, hole_tests.COLS), profile=td.make_profile(),
                             perimeters=hole_tests.PERIMETERS, fill_allowed=np.ones(shape, dtype=bool), untouchable=np.zeros(shape, dtype=bool), min_thickness_m=hole_tests.E_M)
    envelope = dump_surface.compute_envelope(dump_domain.cells_of(job), job.support, job.profile, "exact")
    return dump_model.capacity_of(dump_surface.compute_capacity_curve(envelope, max_crown_m=None, min_thickness_m=hole_tests.E_M))


class DumpCapacityAsDataTest(unittest.TestCase):
    """RF-031-11, RF-031-18, RF-031-19: el balance lee la capacidad de cada destino por su papel (un número o uno por periodo) y coloca como el cálculo a mano."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.exterior = exterior_capacity()
        job = hole_tests.job_of((dd.flat_terrain(hole_tests.ROWS, hole_tests.COLS), *dd.hole().supports), ("P0", "P1", "P2", "P3"))
        cls.hole = dump_hole.compute_hole(job)
        cls.hole_capacity = {item.period: item.capacity_m3 for item in cls.hole.periods}
        in_situ = tuple(round(cls.exterior * factor / 1.2, -2) for factor in (0.2, 1.5, 2.0, 2.5))
        destinations = (dd.Destination("D1", 1, (cls.exterior,) * 4, 0, 3), dd.Destination("D2", 2, tuple(cls.hole_capacity[code] for code in ("P0", "P1", "P2", "P3")), 0, 3))
        cls.case = dd.BalanceCase(("P0", "P1", "P2", "P3"), (dd.SterileUnit("u1", in_situ, 1.2),), destinations, (0.0,) * 4, (0.0,) * 4, (0.0,) * 4)
        cls.capacities = [balance_model.DumpCapacity("DMP-001", "Escombrera exterior", 1, capacity_m3=cls.exterior),
                          balance_model.DumpCapacity("DMP-002", "Relleno del hueco", 2, by_period=cls.hole_capacity)]

    def test_the_capacities_come_from_the_dump_geometry_and_are_plausible(self) -> None:
        """RF-031-18, RF-031-19: la capacidad de la escombrera exterior (la curva de la cadena del destino) y la del relleno de hueco por periodo (0 antes de excavar; P1, P2 y P3 del cálculo a mano; el prisma
        al acabar) son las que lee el balance, sin que el balance importe geometría (la prueba de arquitectura lo guarda)."""
        self.assertGreater(self.exterior, 0.0)
        self.assertEqual(self.hole_capacity["P0"], 0.0)
        self.assertAlmostEqual(self.hole_capacity["P3"], 17.0 * 80.0 * 80.0, delta=1e-6)
        self.assertLess(self.hole_capacity["P2"], self.hole_capacity["P1"])
        self.assertTrue(self.capacities[1].is_hole and not self.capacities[0].is_hole)

    def test_the_placement_is_the_hand_placement_with_those_capacities(self) -> None:
        """RF-031-11, RF-031-18: con la escombrera y el hueco, lo colocado por destino y periodo, el arrastre (el déficit) y la capacidad libre (y el déficit acumulado de cada periodo) son los de ``hand_place`` (oráculo independiente) a ≤ 10⁻⁹
        relativo: capacidad 0 en el periodo antes de excavar, el hueco que pierde capacidad de P1 a P2 no recibe más, y **nada se coloca fuera de los destinos** (lo que no cabe es déficit)."""
        terms = bp.terms_of(self.case)
        placed = place_module.place(terms, self.capacities, bp.openings_of(self.case))
        hand = dd.hand_place(self.case)
        for hand_period, period in zip(hand.periods, placed.periods, strict=True):
            for position, code in enumerate(("DMP-001", "DMP-002")):
                close(self, next(item for item in period.dumps if item.dump == code).placed_m3, hand_period.placed_m3[position])
            close(self, period.carry_out_m3, hand_period.carry_m3)
        self.assertGreater(max(item.carry_m3 for item in hand.periods), 0.0, "el caso tiene déficit")
        self.assertEqual(next(item for item in placed.period("P0").dumps if item.dump == "DMP-002").placed_m3, 0.0)
        for code, capacity in (("DMP-001", self.exterior), ("DMP-002", max(self.hole_capacity.values()))):
            self.assertLessEqual(math.fsum(item.placed_m3 for period in placed.periods for item in period.dumps if item.dump == code), capacity * (1.0 + REL))
        table = place_module.balance(terms, self.capacities, bp.openings_of(self.case))
        for period, hand_period in zip(("P0", "P1", "P2", "P3"), hand.periods, strict=True):
            close(self, table.row(period, cumulative=True).deficit_m3, hand_period.carry_m3)
            close(self, table.row(period, cumulative=True).diff_m3, hand_period.carry_m3)
        REPORT.append(f"RF-031-18: la escombrera de 80 m cabe {self.exterior:,.0f} m³ y el hueco {self.hole_capacity['P1']:,.0f} · {self.hole_capacity['P2']:,.0f} · {self.hole_capacity['P3']:,.0f} m³; déficit por periodo "
                      + " · ".join(f"{item.carry_m3:,.0f}" for item in hand.periods))


# --- La determinación, el orden y las entradas ------------------------------------------------------------------------------------------------------


class DeterminismTest(unittest.TestCase):
    """Mismas entradas, mismas tablas; el orden de los destinos no cambia nada; ninguna entrada cambia."""

    def test_the_same_inputs_give_the_same_tables_and_the_order_of_the_destinations_does_not_matter(self) -> None:
        """RF-031-11, RF-031-15: dos balances con las mismas entradas son iguales (valor a valor) y dar los destinos y las aperturas en otro orden da la misma tabla: decide la prioridad, no el orden en que
        se leen; ni las entradas (términos, capacidades y aperturas) cambian."""
        case = dd.ce031_04()
        terms, capacities, openings = bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)
        before = (repr(terms), repr(capacities), repr(openings))
        first = place_module.balance(terms, capacities, openings)
        second = place_module.balance(terms, capacities, openings)
        self.assertEqual(first, second)
        self.assertEqual(place_module.balance(terms, list(reversed(capacities)), list(reversed(openings))), first)
        self.assertEqual((repr(terms), repr(capacities), repr(openings)), before)
        self.assertEqual(place_module.max_admissible_k_by_period(terms, capacities, openings), place_module.max_admissible_k_by_period(terms, list(reversed(capacities)), openings))

    def test_the_terms_and_the_guard_leave_their_inputs_alone(self) -> None:
        """RF-031-09, RF-031-14: ``terms`` no modifica los volúmenes, la columna, los parámetros ni los ajustes que lee y ``closing_effect`` no modifica los trabajos que compara (el repr de cada uno
        antes y después es el mismo)."""
        case = dd.ce031_03()
        inputs = bt.case_inputs(case)
        before = repr(inputs)
        bt.run_case(case)
        self.assertEqual(repr(inputs), before)
        old, new = bg.job_of(bg.closing_case(1.40)), bg.job_of(bg.closing_case(1.10))
        snapshot = (repr(old.params), repr(new.params), repr(old.capacities))
        guard.closing_effect(old, new)
        self.assertEqual((repr(old.params), repr(new.params), repr(old.capacities)), snapshot)


# --- Las cifras de §7.3 ------------------------------------------------------------------------------------------------------------------------------


class MeasuresTest(unittest.TestCase):
    """Las cifras de ``plan.md`` §7.3 con las piezas reales: se anotan en el informe y se comparan con el presupuesto de la spec (RNF-031-03); el rendimiento de verdad, con su A/B, es de la T33."""

    def test_the_balance_of_ten_destinations_by_twenty_periods_with_the_maximum_k_of_each_period(self) -> None:
        """RF-031-15, RF-031-12, RNF-031-03: la tabla de 10 destinos × 20 periodos (10 unidades) y el K máximo de cada periodo (≈ 40 evaluaciones por periodo) en ≤ 2 s (plan: ≪ 1 s), con los K máximos
        acotados contra el cálculo a mano (cada cinco periodos)."""
        case = dd.scale_balance_case()
        self.assertEqual((len(case.destinations), len(case.periods), len(case.units)), (10, 20, 10))
        terms, capacities, openings = bp.terms_of(case), bp.capacities_of(case), bp.openings_of(case)
        began = time.perf_counter()
        table = place_module.balance(terms, capacities, openings)
        table_s = time.perf_counter() - began
        every = place_module.max_admissible_k_by_period(terms, capacities, openings)
        total_s = time.perf_counter() - began
        self.assertEqual(len(table.rows), 40)
        self.assertEqual(len(every), 20)
        self.assertLessEqual(total_s, BUDGET_BALANCE_S, f"RNF-031-03: {total_s:.3f} s")
        for index, item in enumerate(every):
            if item.state == "bounded" and index % 5 == 0:
                self.assertLessEqual(abs(item.kmax - dd.hand_kmax(case, index)), K_TOLERANCE)
        REPORT.append(f"§7.3 balance de 10 destinos × 20 periodos: la tabla {table_s * 1000:.0f} ms y con el K máximo de cada periodo {total_s * 1000:.0f} ms (≤ 2 s)")


if __name__ == "__main__":
    unittest.main()
