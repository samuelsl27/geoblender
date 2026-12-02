# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar, calcular por pasos y crear el balance de tierras: lo que no necesita proyecto (spec 031, T21; HU-031-2, HU-031-3; RF-031-09, 10, 15, 16, 19, 23; plan 031 §5.2.3, §5.3.2 y §5.4 A8 a A11;
ADR-0035, P-2).

``reserves.balance_store`` junta lo ya hecho (la cubicación por unidades o el plan de avances de cada periodo, la columna de materiales con los K, las curvas de capacidad de los destinos **por su papel**
y lo que colocan las demás entidades de relleno) en un :class:`~reserves.balance_model.BalanceJob`, lo calcula **por pasos** con los términos de A8, la colocación de A9 y la tabla de A11, y da la tabla larga
``res_bal_`` y las cifras ``res.bal_*``. Aquí, sin proyecto (la parte con proyecto, en ``milestone_balance_create``):

- **Las lecturas** (:func:`waste_volumes`, :func:`curve_capacity`): el estéril in situ de las unidades estériles (y compuestas) de una cubicación; la capacidad máxima de una escombrera exterior o la de
  cada periodo de un relleno de hueco, **sin importar la geometría de ``design``** (P-2); lo que falta o no casa se rechaza con su causa y no se calcula nada.
- **El cálculo** (:func:`calculate_steps`): CE-031-03 y CE-031-04 a mano; sin K, la tabla sale **sin esponjado ni diferencia** y con la unidad que falta; los periodos declarados y los del plan de la 022
  dan **la misma tabla**; un destino cerrado conserva su última capacidad y libre; mismas entradas, mismos bits; cerrar los pasos a mitad no deja nada; el avance es por pasos, con progreso por periodo.
- **La tabla y las cifras** (:func:`table_rows`, :func:`balance_figure_specs`): una fila por término, con el ámbito del código de la operación; ninguna cifra sin K es una cifra.
- **Lo que anota la operación** (:func:`balance_inputs`, :func:`balance_params`, :func:`balance_settings`): cada dato con su papel, los K y porcentajes de la 011 (ninguna densidad) y la prioridad de cada
  destino; ajustes en JSON sin rutas.
"""

from __future__ import annotations

import ast
import dataclasses
import json
import math
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR
from tests.unit.architecture.test_dump_architecture_031 import balance_problems
from tests.unit.reserves import test_balance_place as bp
from tests.unit.reserves import test_balance_terms as bt

store = import_geoblender("reserves.balance_store")
model = import_geoblender("reserves.balance_model")
messages = import_geoblender("reserves.messages")
params_module = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
materials = import_geoblender("reserves.materials")
design_params = import_geoblender("design.params")
design_provenance = import_geoblender("design.provenance")
operations = import_geoblender("core.provenance.operations")

REL = 1e-9
CODE = "plan_a"


def lowered(case: Any) -> Any:
    """El mismo caso con los periodos en minúsculas (un código de periodo es ``[a-z][a-z0-9_]*``: lo exige el ámbito de una cifra)."""
    return dataclasses.replace(case, periods=tuple(name.lower() for name in case.periods))


def job_of(case: Any, *, kind: str = "units", k: float | None = None, declared: bool = True) -> Any:
    """El ``BalanceJob`` de un caso de ``dump_data``: un plan con sus periodos (la fuente es el nombre de la cubicación o del plan de avances), los destinos abiertos como dice el caso, los ajustes
    declarados (S y R), lo que colocan las demás entidades ya asignado a su periodo, la columna del caso con los K como números y la capacidad de cada destino."""
    case = lowered(case)
    inputs = bt.case_inputs(case)
    params = dict(inputs["params"])
    if k is not None:
        params = {key: k for key in params}
    periods = tuple(model.Period(code, code.upper(), f"Cubicación {code}" if kind == "units" else "Plan 022", kind) for code in case.periods)
    adjustments = tuple(inputs["adjustments"]) if declared else ()
    plan = model.BalancePlan(CODE, "Plan A", periods, tuple(bp.openings_of(case)), adjustments)
    return model.BalanceJob(plan, tuple(bt.volumes_of(case)), inputs["column"], params, {}, tuple(bt.others_of(case)), tuple(bp.capacities_of(case)))


def finish(work: Any) -> Any:
    last = None
    for last in work:
        pass
    return last.result


def outcome_of(case: Any, **options: Any) -> Any:
    return store.calculate(job_of(case, **options))


def by_key(rows: Any, quantity: str, *, period: str | None = None, cumulative: bool = False, dump: str | None = None, unit: str | None = None) -> list[Any]:
    return [row for row in rows if row.quantity == quantity and (period is None or row.period == period) and row.cumulative == cumulative and row.dump == dump and row.unit == unit]


def value(rows: Any, quantity: str, **where: Any) -> float | None:
    (found,) = by_key(rows, quantity, **where)
    return found.value


def close(test: unittest.TestCase, found: float | None, expected: float, rel: float = REL) -> None:
    test.assertIsNotNone(found)
    test.assertLessEqual(abs(found - expected), rel * max(abs(expected), 1.0), f"{found!r} no es {expected!r}")


class RowsTest(unittest.TestCase):
    """RF-031-19: una fila de ``res_bal_`` es de un periodo (o de lo acumulado hasta él), de un destino o de una unidad si los tiene, con su dato, su valor y su unidad."""

    def test_the_columns_are_the_ones_of_the_long_table(self) -> None:
        self.assertEqual(store.BALANCE_COLUMN_NAMES, ("period", "cumulative", "dump", "unit", "quantity", "value", "unit_code", "note"))
        self.assertEqual(set(store.BALANCE_TITLES), set(store.BALANCE_COLUMN_NAMES))

    def test_a_row_goes_to_its_values_and_back(self) -> None:
        row = store.BalanceTableRow("p1", True, "DMP-001", None, "placed_m3", 12.5, "m3", "res.balance_k_missing")
        self.assertEqual(row.values(), ("p1", 1, "DMP-001", None, "placed_m3", 12.5, "m3", "res.balance_k_missing"))
        self.assertEqual(store.BalanceTableRow.from_values(row.values()), row)
        self.assertEqual(store.BalanceTableRow.from_values(("p1", 0, None, "u1", "k", None, "-", None)).cumulative, False)

    def test_a_value_that_is_not_a_number_or_a_unit_that_does_not_exist_is_a_program_error(self) -> None:
        with self.assertRaises(ValueError):
            store.BalanceTableRow("p1", False, None, None, "placed_m3", math.nan, "m3")
        with self.assertRaises(ValueError):
            store.BalanceTableRow("p1", False, None, None, "placed_m3", math.inf, "m3")
        with self.assertRaises(ValueError):
            store.BalanceTableRow("p1", False, None, None, "placed_m3", 1.0, "bushels")
        with self.assertRaises(ValueError):
            store.BalanceTableRow("", False, None, None, "placed_m3", 1.0, "m3")


class WasteVolumesTest(unittest.TestCase):
    """RF-031-09, §8 de la spec: el estéril in situ de una cubicación por unidades; lo útil no entra; lo que no es de la columna se rechaza."""

    def setUp(self) -> None:
        self.column = bt.make_column()

    def test_only_the_waste_and_the_compound_units_are_kept_in_the_order_of_the_column(self) -> None:
        """Las unidades estériles (u1, u2, el acopio u3 y el muro) y la compuesta (por sus componentes estériles) entran, en el orden de la columna; el útil, no."""
        found = store.waste_volumes(CODE, "Cubicación 1", [("util", 9.0), ("muro", 4.0), ("capa", 30.0), ("u2", 50.0), ("u1", 100.0), ("u3", 7.0)], self.column)
        self.assertEqual(list(found), ["u1", "u2", "u3", "capa", "muro"])
        self.assertEqual(found, {"u1": 100.0, "u2": 50.0, "u3": 7.0, "capa": 30.0, "muro": 4.0})

    def test_a_unit_without_volume_stays(self) -> None:
        self.assertEqual(store.waste_volumes(CODE, "C", [("u1", 0.0)], self.column), {"u1": 0.0})

    def test_a_unit_that_is_not_in_the_column_is_refused_with_the_unit_and_the_source(self) -> None:
        """La cubicación se hizo con otra columna: ``res.balance_not_creatable`` nombrando la unidad y la cubicación; no se supone nada."""
        with self.assertRaises(messages.ResError) as caught:
            store.waste_volumes(CODE, "Cubicación 1", [("u1", 1.0), ("fantasma", 2.0)], self.column)
        self.assertEqual(caught.exception.code, "res.balance_not_creatable")
        for text in (caught.exception.text_in("es"), caught.exception.text_in("en")):
            self.assertIn("fantasma", text)
            self.assertIn("Cubicación 1", text)
            self.assertNotIn("{", text)

    def test_a_column_without_waste_units_is_refused(self) -> None:
        """``res.balance_no_waste_unit``: no hay estéril que colocar; nada se calcula."""
        column = materials.MaterialColumn((materials.Unit("util", "Útil", "natural", "useful", "in_situ", None),))
        with self.assertRaises(messages.ResError) as caught:
            store.require_waste_unit(CODE, column)
        self.assertEqual(caught.exception.code, "res.balance_no_waste_unit")
        store.require_waste_unit(CODE, self.column)

    def test_a_cubication_without_unit_rows_has_no_volumes(self) -> None:
        """Sin ninguna unidad: la cubicación no es por unidades (se rechaza al leer; aquí, vacío)."""
        self.assertEqual(store.waste_volumes(CODE, "C", [], self.column), {})


CURVE = ((1010.0, 100.0, 50.0, 10.0, 1, ""), (1020.0, 250.0, 70.0, 20.0, 2, ""), (1030.0, 400.0, 80.0, 30.0, 3, ""))


class CurveTest(unittest.TestCase):
    """RF-031-04, RF-031-18, P-2: la capacidad de un destino es **un dato**: la máxima de la curva de una escombrera exterior y, en un relleno de hueco, la última de cada periodo (al final del periodo, H-7)."""

    def test_an_exterior_dump_has_the_volume_of_the_last_point_of_its_curve(self) -> None:
        found = store.curve_capacity(CODE, "DMP-001", "Norte", 1, CURVE, ("p1", "p2"))
        self.assertEqual((found.dump, found.name, found.priority, found.capacity_m3, dict(found.by_period)), ("DMP-001", "Norte", 1, 400.0, {}))

    def test_an_exterior_dump_without_points_has_capacity_zero(self) -> None:
        self.assertEqual(store.curve_capacity(CODE, "DMP-001", "Norte", 1, (), ("p1",)).capacity_m3, 0.0)

    def test_a_hole_has_the_last_point_of_each_period_and_zero_before_digging(self) -> None:
        rows = ((1000.0, 0.0, 0.0, 0.0, 0, "p1"), (1010.0, 80.0, 20.0, 10.0, 1, "p2"), (1020.0, 150.0, 30.0, 20.0, 2, "p2"))
        found = store.curve_capacity(CODE, "DMP-003", "Hueco", 3, rows, ("p1", "p2"))
        self.assertEqual((found.capacity_m3, dict(found.by_period)), (None, {"p1": 0.0, "p2": 150.0}))
        self.assertTrue(found.is_hole)

    def test_a_hole_without_the_capacity_of_a_period_in_which_it_is_open_is_refused(self) -> None:
        """El plan lo abre en ``p3`` y su curva no tiene ese periodo: ``res.balance_not_creatable`` con el destino y el periodo."""
        rows = ((1000.0, 0.0, 0.0, 0.0, 0, "p1"), (1010.0, 80.0, 20.0, 10.0, 1, "p2"))
        with self.assertRaises(messages.ResError) as caught:
            store.curve_capacity(CODE, "DMP-003", "Hueco", 3, rows, ("p1", "p2", "p3"))
        self.assertEqual(caught.exception.code, "res.balance_not_creatable")
        for text in (caught.exception.text_in("es"), caught.exception.text_in("en")):
            self.assertIn("Hueco", text)
            self.assertIn("p3", text)

    def test_the_periods_a_hole_is_not_open_in_are_not_needed(self) -> None:
        rows = ((1000.0, 0.0, 0.0, 0.0, 0, "p1"), (1010.0, 80.0, 20.0, 10.0, 1, "p2"))
        self.assertEqual(dict(store.curve_capacity(CODE, "DMP-003", "Hueco", 3, rows, ("p2",)).by_period), {"p1": 0.0, "p2": 80.0}, "se dan todos los periodos de su curva")

    def test_the_curve_is_read_in_the_order_of_its_points_and_a_later_period_wins(self) -> None:
        rows = ((1000.0, 10.0, 0.0, 0.0, 0, "p1"), (1010.0, 30.0, 0.0, 0.0, 0, "p1"), (1020.0, 20.0, 0.0, 0.0, 0, "p1"))
        self.assertEqual(store.curve_capacity(CODE, "DMP-003", "Hueco", 3, rows, ("p1",)).by_period["p1"], 20.0, "la última de la curva, no la mayor")

    def test_it_agrees_with_what_the_dump_gives(self) -> None:
        """P-2: el balance no importa ``design.dump_model``, y da lo mismo que ``capacity_of`` (la última, o la de su periodo) con una curva suya."""
        dump_model = import_geoblender("design.dump_model")
        points = tuple(dump_model.CapacityPoint(row[0], row[1], row[2], row[3], row[4], row[5]) for row in CURVE)
        self.assertEqual(store.curve_capacity(CODE, "DMP-001", "N", 1, CURVE, ("p1",)).capacity_m3, dump_model.capacity_of(points))
        rows = ((1000.0, 0.0, 0.0, 0.0, 0, "p1"), (1010.0, 80.0, 20.0, 10.0, 1, "p2"), (1020.0, 150.0, 30.0, 20.0, 2, "p2"))
        hole = tuple(dump_model.CapacityPoint(*row) for row in rows)
        found = store.curve_capacity(CODE, "DMP-003", "H", 3, rows, ("p1", "p2"))
        for period in ("p1", "p2"):
            self.assertEqual(found.capacity_at(period), dump_model.capacity_of(hole, period))


class Ce031ThreeTest(unittest.TestCase):
    """CE-031-03 (RF-031-09, 11, 12, 19): dos unidades con K distintos y dos destinos con prioridad, a mano."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.ce031_03()
        cls.outcome = outcome_of(cls.case)
        cls.rows = cls.outcome.rows

    def test_the_terms_of_each_period(self) -> None:
        """P1: 100.000·1,20 + 50.000·1,35 = 187.500 esponjado, + S 10.000 = 197.500 disponible, − O 7.500: 190.000 colocados. P2: 150.000 + R 4.000 = 154.000."""
        for period, insitu, swollen, surplus, reexcavation, other, placed in (("p1", 150000.0, 187500.0, 10000.0, 0.0, 7500.0, 190000.0), ("p2", 120000.0, 150000.0, 0.0, 4000.0, 0.0, 154000.0)):
            close(self, value(self.rows, "waste_insitu_m3", period=period), insitu)
            close(self, value(self.rows, "swollen_m3", period=period), swollen)
            close(self, value(self.rows, "surplus_m3", period=period), surplus)
            close(self, value(self.rows, "reexcavation_m3", period=period), reexcavation)
            close(self, value(self.rows, "other_fill_m3", period=period), other)
            close(self, value(self.rows, "placed_m3", period=period), placed)
            close(self, value(self.rows, "diff_m3", period=period), 0.0)

    def test_the_units_of_each_period_with_their_k_and_swollen_volume(self) -> None:
        """RF-031-09: por unidad, su volumen in situ, su K y su volumen esponjado: u1 100.000 × 1,20 = 120.000 y u2 50.000 × 1,35 = 67.500 en P1."""
        close(self, value(self.rows, "insitu_m3", period="p1", unit="u1"), 100000.0)
        close(self, value(self.rows, "k", period="p1", unit="u1"), 1.20)
        close(self, value(self.rows, "swollen_m3", period="p1", unit="u1"), 120000.0)
        close(self, value(self.rows, "swollen_m3", period="p1", unit="u2"), 67500.0)
        close(self, value(self.rows, "k", period="p2", unit="u2"), 1.35)

    def test_what_each_dump_got_with_its_capacity_and_priority(self) -> None:
        """P1: D1 150.000 y D2 40.000; P2: D1 lleno y D2 154.000 de 160.000 libres (6.000 de holgura). Capacidad, libre antes y después, colocado, acumulado y prioridad, por destino y periodo."""
        for dump, period, placed, free_after, cumulative in (("DMP-001", "p1", 150000.0, 0.0, 150000.0), ("DMP-002", "p1", 40000.0, 160000.0, 40000.0), ("DMP-001", "p2", 0.0, 0.0, 150000.0),
                                                              ("DMP-002", "p2", 154000.0, 6000.0, 194000.0)):
            close(self, value(self.rows, "placed_m3", period=period, dump=dump), placed)
            close(self, value(self.rows, "free_after_m3", period=period, dump=dump), free_after)
            close(self, value(self.rows, "cumulative_m3", period=period, dump=dump), cumulative)
        close(self, value(self.rows, "capacity_m3", period="p1", dump="DMP-001"), 150000.0)
        close(self, value(self.rows, "capacity_m3", period="p2", dump="DMP-002"), 200000.0)
        close(self, value(self.rows, "free_before_m3", period="p2", dump="DMP-002"), 160000.0)
        self.assertEqual((value(self.rows, "priority", period="p1", dump="DMP-001"), value(self.rows, "priority", period="p1", dump="DMP-002")), (1.0, 2.0))

    def test_the_free_capacity_the_slack_and_the_maximum_k_of_the_period_and_the_accumulated_row(self) -> None:
        """Libre al final: 160.000 y 6.000; K máximo ``(Cap − S − R + O)/V_in``: 347.500/150.000 = 2,31667 y 343.500/270.000 = 1,27222, en las dos filas."""
        close(self, value(self.rows, "free_m3", period="p1"), 160000.0)
        close(self, value(self.rows, "free_m3", period="p2"), 6000.0)
        for period, kmax in (("p1", 347500.0 / 150000.0), ("p2", 343500.0 / 270000.0)):
            for cumulative in (False, True):
                close(self, value(self.rows, "kmax", period=period, cumulative=cumulative), kmax, 1e-6)
        close(self, value(self.rows, "slack_m3", period="p2"), 6000.0)
        close(self, value(self.rows, "deficit_m3", period="p2", cumulative=True), 0.0)

    def test_the_equation_closes_to_one_part_in_a_billion_with_the_hand_balance(self) -> None:
        """RF-031-09: cada periodo cuadra (diferencia 0) y lo colocado por destino es el de ``hand_place``."""
        hand = dd.hand_place(self.case)
        for period, mine in zip(("p1", "p2"), hand.periods, strict=True):
            for destination, expected in zip(("DMP-001", "DMP-002"), mine.placed_m3, strict=True):
                close(self, value(self.rows, "placed_m3", period=period, dump=destination), expected)
            close(self, value(self.rows, "diff_m3", period=period), mine.difference_m3)

    def test_the_figures_have_the_scope_of_the_balance_and_the_period(self) -> None:
        """RF-031-19: cifras CALCULADO con ``{"balance": código, "period": p}`` y, en lo acumulado, ``until``; lo colocado por destino lleva además el destino; ninguna sin su ámbito."""
        found = {(item.key, tuple(sorted(item.scope.items()))): item.value for item in self.outcome.figures}
        close(self, found[("res.bal_swollen_m3", (("balance", CODE), ("period", "p1")))], 187500.0)
        close(self, found[("res.bal_swollen_m3", (("balance", CODE), ("until", "p2")))], 337500.0)
        close(self, found[("res.bal_placed_m3", (("balance", CODE), ("dump", "DMP-001"), ("period", "p1")))], 150000.0)
        close(self, found[("res.bal_placed_m3", (("balance", CODE), ("dump", "DMP-002"), ("until", "p2")))], 194000.0)
        close(self, found[("res.bal_free_m3", (("balance", CODE), ("period", "p2")))], 6000.0)
        for item in self.outcome.figures:
            self.assertEqual(item.scope["balance"], CODE)
            self.assertIn(item.key, {figure.key for figure in provenance.BALANCE_FIGURES})
            self.assertTrue(math.isfinite(item.value))
            self.assertTrue(("period" in item.scope) != ("until" in item.scope), item.scope)

    def test_no_figure_is_the_stranded_capacity_when_nothing_closes_early(self) -> None:
        self.assertFalse([item for item in self.outcome.figures if item.key == "res.bal_stranded_m3"])
        self.assertEqual(self.outcome.table.stranded, ())

    def test_the_balance_fits_so_there_is_no_deficit_warning_and_the_k_notes_say_where_they_come_from(self) -> None:
        self.assertFalse([item for item in self.outcome.findings if item.code == "res.balance_deficit"])
        self.assertIn("res.balance_slack", [item.code for item in self.outcome.findings])


class Ce031FourTest(unittest.TestCase):
    """CE-031-04 (RF-031-16): tres periodos, el segundo no cabe; el aviso sale **al calcular**, en el segundo, con el déficit acumulado exacto."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.ce031_04()
        cls.outcome = outcome_of(cls.case)

    def test_the_warning_is_in_the_second_period_with_the_exact_deficit(self) -> None:
        found = [item for item in self.outcome.findings if item.code == "res.balance_deficit"]
        self.assertEqual([item.period for item in found], ["p2"])
        close(self, found[0].value, 20000.0)

    def test_the_summary_says_it_once_with_the_period_and_the_deficit(self) -> None:
        """«El aviso de A11 en el resumen al calcular»: el resumen (que enseña «Calcular», sin escribir nada) lleva el aviso de déficit tal cual, con el periodo, los m³ y el K máximo; una sola vez, y sin marcadores."""
        (warning,) = [item for item in self.outcome.findings if item.code == "res.balance_deficit"]
        for language in ("es", "en"):
            text = self.outcome.summary(language)
            self.assertEqual(text.count(warning.text(language)), 1)
            self.assertNotIn("{", text)
        self.assertIn("P2", self.outcome.summary("es"))
        self.assertTrue(self.outcome.summary("es").startswith("Balance «Plan A»: 3 periodos y 3 destinos"))
        self.assertTrue(self.outcome.summary("en").startswith("Balance «Plan A»: 3 periods and 3 dumps"))

    def test_the_accumulated_deficit_of_each_period_is_the_hand_one(self) -> None:
        for period, deficit in (("p1", 0.0), ("p2", 20000.0), ("p3", 0.0)):
            close(self, value(self.outcome.rows, "deficit_m3", period=period, cumulative=True), deficit)
        close(self, value(self.outcome.rows, "kmax", period="p2"), 160000.0 / 150000.0, 1e-6)


class ClosedDumpTest(unittest.TestCase):
    """H-6, S-3: un destino que se cierra con capacidad libre la **conserva** en los periodos siguientes (su última capacidad y libre conocidas) y da su capacidad cerrada sin usar aparte."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.outcome = outcome_of(dd.ce031_03_closed_d1())
        cls.rows = cls.outcome.rows

    def test_the_closed_dump_keeps_listing_its_last_capacity_and_free_space(self) -> None:
        """D1 (300.000, abierto solo en P1) coloca 190.000 y le quedan 110.000: en P2 sigue con 300.000 de capacidad, 110.000 libres, 0 colocados y 190.000 acumulados."""
        close(self, value(self.rows, "placed_m3", period="p1", dump="DMP-001"), 190000.0)
        close(self, value(self.rows, "capacity_m3", period="p2", dump="DMP-001"), 300000.0)
        close(self, value(self.rows, "free_before_m3", period="p2", dump="DMP-001"), 110000.0)
        close(self, value(self.rows, "free_after_m3", period="p2", dump="DMP-001"), 110000.0)
        close(self, value(self.rows, "placed_m3", period="p2", dump="DMP-001"), 0.0)
        close(self, value(self.rows, "cumulative_m3", period="p2", dump="DMP-001"), 190000.0)

    def test_the_stranded_capacity_is_apart_in_the_table_and_in_the_figures(self) -> None:
        close(self, self.outcome.table.stranded_m3, 110000.0)
        close(self, value(self.rows, "stranded_m3", period="p1", dump="DMP-001"), 110000.0)
        found = {(item.key, tuple(sorted(item.scope.items()))): item.value for item in self.outcome.figures if item.key == "res.bal_stranded_m3"}
        close(self, found[("res.bal_stranded_m3", (("balance", CODE), ("period", "p1")))], 110000.0)
        close(self, found[("res.bal_stranded_m3", (("balance", CODE), ("until", "p2")))], 110000.0)
        self.assertNotIn(("res.bal_stranded_m3", (("balance", CODE), ("period", "p2"))), found)
        self.assertIn("res.balance_stranded", [item.code for item in self.outcome.findings])

    def test_a_dump_before_its_first_opening_has_no_rows(self) -> None:
        """D3 de CE-031-04 abre en P3: antes, ninguna fila de ese destino."""
        outcome = outcome_of(dd.ce031_04())
        self.assertEqual(by_key(outcome.rows, "capacity_m3", period="p1", dump="DMP-003"), [])
        self.assertEqual(len(by_key(outcome.rows, "capacity_m3", period="p3", dump="DMP-003")), 1)


class WithoutKTest(unittest.TestCase):
    """RF-031-10: sin K de una unidad con volumen, el balance sale **sin esponjado ni diferencia** (ni déficit ni K máximo), con la unidad y el parámetro que faltan; nunca se supone un K."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.outcome = outcome_of(dd.ce031_03_without_k())
        cls.rows = cls.outcome.rows

    def test_the_k_dependent_values_are_empty_and_say_why(self) -> None:
        for quantity in ("swollen_m3", "diff_m3", "deficit_m3", "kmax", "placed_m3", "free_m3"):
            for period in ("p1", "p2"):
                (row,) = by_key(self.rows, quantity, period=period)
                self.assertIsNone(row.value, quantity)
                self.assertEqual(row.note, "res.balance_k_missing", quantity)
        close(self, value(self.rows, "waste_insitu_m3", period="p1"), 150000.0)
        close(self, value(self.rows, "surplus_m3", period="p1"), 10000.0)

    def test_the_unit_without_k_is_named_and_the_other_one_keeps_its_swollen_volume(self) -> None:
        (row,) = by_key(self.rows, "swollen_m3", period="p1", unit="u2")
        self.assertIsNone(row.value)
        close(self, value(self.rows, "swollen_m3", period="p1", unit="u1"), 120000.0)
        self.assertEqual(by_key(self.rows, "k", period="p1", unit="u2"), [])
        (missing,) = [item for item in self.outcome.findings if item.code == "res.balance_k_missing"]
        self.assertIn("u2", missing.text("es"))

    def test_nothing_is_placed_and_there_is_no_dump_row_with_a_value_and_no_k_figure(self) -> None:
        self.assertEqual(self.outcome.table.placements, ())
        self.assertFalse([item for item in self.outcome.figures if item.key in ("res.bal_swollen_m3", "res.bal_diff_m3", "res.bal_free_m3", "res.bal_deficit_m3", "res.bal_kmax", "res.bal_placed_m3",
                                                                             "res.bal_slack_m3", "res.bal_slack_pct")])
        self.assertTrue([item for item in self.outcome.figures if item.key == "res.bal_waste_insitu_m3"], "lo que no depende de K sí es una cifra")


class SameTableTest(unittest.TestCase):
    """P-11: los periodos declarados y los del plan de avances de la 022 dan **la misma tabla** (una sola tabla de salida)."""

    def test_units_and_advances_give_the_same_rows_and_figures(self) -> None:
        case = dd.ce031_04()
        declared = outcome_of(case, kind="units")
        advances = outcome_of(case, kind="advances")
        self.assertEqual(declared.rows, advances.rows)
        self.assertEqual(declared.figures, advances.figures)

    def test_the_same_inputs_give_the_same_bits(self) -> None:
        job = job_of(dd.ce031_03())
        first, second = store.calculate(job), store.calculate(job)
        self.assertEqual(first.rows, second.rows)
        self.assertEqual(first.figures, second.figures)
        self.assertEqual([item.code for item in first.findings], [item.code for item in second.findings])

    def test_a_random_balance_with_closings_agrees_with_the_hand_one(self) -> None:
        """Cinco casos aleatorios con cierres: lo colocado por destino y periodo de la tabla es el de ``hand_place`` y la ecuación cuadra."""
        for seed in range(5):
            case = dd.random_case(100 + seed, 3, 5, 3)
            hand = dd.hand_place(case)
            rows = outcome_of(case).rows
            for index, mine in enumerate(hand.periods):
                period = case.periods[index].lower()
                for destination, expected in zip(case.destinations, mine.placed_m3, strict=True):
                    code = bp.dump_code(case, destination.code)
                    if destination.opens <= index:
                        close(self, value(rows, "placed_m3", period=period, dump=code), expected)
                close(self, value(rows, "diff_m3", period=period), mine.difference_m3)


class StepsTest(unittest.TestCase):
    """RNF-031-05, RF-031-23: se calcula por pasos, con progreso por periodo, y cerrar los pasos a mitad no deja nada ni hace daño."""

    def test_the_steps_report_the_progress_of_each_period_and_end_with_the_outcome(self) -> None:
        job = job_of(dd.scale_balance_case(4, 6, 3))
        seen = list(store.calculate_steps(job))
        self.assertGreater(len(seen), len(job.plan.periods), "al menos un paso por periodo")
        done = [step.done for step in seen]
        self.assertEqual(done, sorted(done))
        self.assertTrue(all(0 <= step.done <= step.total for step in seen))
        self.assertEqual((seen[-1].done, seen[-1].total), (seen[-1].total, seen[-1].total))
        self.assertTrue(all(step.result is None for step in seen[:-1]))
        self.assertIsInstance(seen[-1].result, store.BalanceOutcome)
        mentioned = " ".join(step.message for step in seen)
        for period in job.plan.periods:
            self.assertIn(period.name, mentioned, "el progreso nombra los periodos")

    def test_closing_the_steps_in_the_middle_leaves_nothing_and_a_new_run_gives_the_same(self) -> None:
        job = job_of(dd.ce031_04())
        steps = store.calculate_steps(job)
        next(steps)
        next(steps)
        steps.close()
        again = store.calculate(job)
        self.assertEqual(again.rows, store.calculate(job).rows)

    def test_the_arguments_are_checked_when_called(self) -> None:
        with self.assertRaises(TypeError):
            store.calculate_steps("no es un trabajo")
        with self.assertRaises(ValueError):
            store.calculate_steps(job_of(dd.ce031_03()), budget_s=0.0)


class KMaxByPeriodTest(unittest.TestCase):
    """RF-031-12, RNF-031-05: el K máximo de cada periodo se puede dar ya calculado a ``balance`` (un periodo por paso) y la tabla es **la misma, bit a bit**, que si lo calcula ella."""

    def test_the_table_with_the_maximum_k_given_period_by_period_is_the_same(self) -> None:
        place_module = import_geoblender("reserves.balance_place")
        job = job_of(dd.ce031_04())
        found = import_geoblender("reserves.balance_terms").terms([item.code for item in job.plan.periods], job.volumes, job.column, job.params, job.others, job.plan.adjustments)
        given = [place_module.max_admissible_k(found.terms, job.capacities, job.plan.openings, item.code) for item in job.plan.periods]
        self.assertEqual(place_module.balance(found.terms, job.capacities, job.plan.openings, kmaxes=given), place_module.balance(found.terms, job.capacities, job.plan.openings))

    def test_a_maximum_k_that_is_not_of_each_period_in_order_is_a_program_error(self) -> None:
        place_module = import_geoblender("reserves.balance_place")
        job = job_of(dd.ce031_04())
        found = import_geoblender("reserves.balance_terms").terms([item.code for item in job.plan.periods], job.volumes, job.column, job.params, job.others, job.plan.adjustments)
        given = [place_module.max_admissible_k(found.terms, job.capacities, job.plan.openings, item.code) for item in job.plan.periods]
        with self.assertRaises(ValueError):
            place_module.balance(found.terms, job.capacities, job.plan.openings, kmaxes=given[:-1])
        with self.assertRaises(ValueError):
            place_module.balance(found.terms, job.capacities, job.plan.openings, kmaxes=given[::-1])


class FiguresTest(unittest.TestCase):
    """RF-031-19: las cifras salen de las filas del balance; lo que no se puede dar no se registra; se rechaza un código de operación que no vale."""

    def test_the_figures_of_a_table_without_any_period_are_empty(self) -> None:
        empty = model.BalanceTable(())
        self.assertEqual(store.balance_figure_specs(CODE, empty, ()), ())

    def test_a_code_that_is_not_a_code_is_a_program_error(self) -> None:
        with self.assertRaises(ValueError):
            store.balance_figure_specs("Plan A", model.BalanceTable(()), ())


class RecordedTest(unittest.TestCase):
    """RF-031-09, plan §5.2.3: lo que consume la operación (cada dato con su papel), los parámetros de la 011 que lee y sus ajustes (la cascada con un K es de T22)."""

    def setUp(self) -> None:
        self.column = bt.make_column()

    def test_the_parameters_are_the_k_and_the_percentages_of_the_waste_and_nothing_of_density(self) -> None:
        """RF-031-12, D-2, P-12: el K de cada unidad estéril y, de una compuesta, el K de sus componentes estériles y el porcentaje de **todos** (suman 100); ni una densidad ni el K de un útil."""
        keys = store.balance_k_params(self.column)
        self.assertEqual(keys, tuple(dict.fromkeys(keys)))
        wanted = {params_module.swell_key(code) for code in ("u1", "u2", "u3", "muro")} | {params_module.swell_key("capa", "arcilla"), params_module.percent_key("capa", "caliza"),
                                                                                         params_module.percent_key("capa", "arcilla")}
        self.assertEqual(set(keys), wanted)
        self.assertFalse([key for key in keys if key.endswith(".density")])
        self.assertNotIn(params_module.swell_key("util"), keys)
        self.assertNotIn(params_module.swell_key("capa", "caliza"), keys, "el K de un componente útil no mueve el estéril")

    def test_the_priority_key_of_a_dump_is_the_one_of_the_dump(self) -> None:
        """P-2: ``reserves`` escribe la clave sin importar ``design.params``; es la misma que la de la entidad."""
        for code in ("DMP-001", "DMP-012", "DMP-100"):
            self.assertEqual(store.dump_priority_key(code), design_params.entity_key(code, design_params.DumpParam.PRIORITY))
        with self.assertRaises(ValueError):
            store.dump_priority_key("PLT-001")

    def test_the_params_of_the_operation_are_the_k_the_adjustments_and_the_priorities(self) -> None:
        plan = model.BalancePlan(CODE, "Plan A", (model.Period("p1", "P1", "C1"), model.Period("p2", "P2", "C2")),
                                 (model.Opening("p1", "DMP-002"), model.Opening("p2", "DMP-001"), model.Opening("p2", "DMP-002")), (model.Adjustment("p2", 5.0, None),))
        found = store.balance_params(self.column, plan)
        self.assertEqual(found[:len(store.balance_k_params(self.column))], store.balance_k_params(self.column))
        self.assertIn(params_module.balance_key(CODE, "p2", "surplus_m3"), found)
        self.assertIn(params_module.balance_key(CODE, "p2", "reexcavation_m3"), found, "declarado sin valor: también se lee")
        self.assertNotIn(params_module.balance_key(CODE, "p1", "surplus_m3"), found)
        self.assertEqual([key for key in found if ".priority" in key], [store.dump_priority_key("DMP-002"), store.dump_priority_key("DMP-001")], "en el orden en que se abren")
        self.assertEqual(found, tuple(dict.fromkeys(found)))

    def test_the_inputs_give_each_dataset_its_role_without_repeating_one(self) -> None:
        tables = (operations.Use("res_balplan", "balplan"), operations.Use("res_balplan_period", "balplan_periods"))
        found = store.balance_inputs(plan_tables=tables, volumes={"volumes_cubicacion_1": "res_vol_cubicacion_1", "advances_plan_022": "res_adv_plan_022"},
                                     curves=("des_dcc_dmp_001", "des_dcc_dmp_002"), fills={"PLT-001": "des_psf_plataforma"})
        self.assertEqual([(use.item, use.role) for use in found], [
            ("res_balplan", "balplan"), ("res_balplan_period", "balplan_periods"), ("res_vol_cubicacion_1", "volumes_cubicacion_1"), ("res_adv_plan_022", "advances_plan_022"),
            ("des_dcc_dmp_001", design_provenance.DUMP_CAPACITY_ROLE), ("des_dcc_dmp_002", design_provenance.DUMP_CAPACITY_ROLE), ("des_psf_plataforma", "fill_plt_001"),
            ("res_materials", "materials")])
        self.assertEqual(len({(use.item, use.role) for use in found}), len(found))

    def test_the_roles_of_the_sources_and_of_the_other_fills(self) -> None:
        """Un rol es ``[a-z][a-z0-9_]*``; la cubicación y el plan de avances de nombres parecidos no comparten rol; dos nombres que dan el mismo dato dan el mismo rol."""
        first = store.balance_volumes_role("units", "Cubicación 1")
        second = store.balance_volumes_role("advances", "Cubicación 1")
        self.assertNotEqual(first, second)
        self.assertEqual(first, store.balance_volumes_role("units", "cubicacion 1"))
        for role in (first, second, store.balance_fill_role("PLT-001")):
            self.assertRegex(role, r"[a-z][a-z0-9_]*")
        operations.Use("x", first)
        self.assertEqual(store.balance_fill_role("BTR-012"), "fill_btr_012")

    def test_the_settings_are_json_without_paths_and_carry_the_other_fills_as_data(self) -> None:
        found = store.balance_settings(code=CODE, name="Plan A", sha256={"plan": "0" * 64}, others=[{"entity": "PLT-001", "figure": "des.plat_fill_m3", "volume_m3": 1234.5}],
                                       dumps={"DMP-001": "Norte"})
        self.assertEqual(json.loads(json.dumps(found)), found)
        self.assertEqual((found["code"], found["name"]), (CODE, "Plan A"))
        self.assertEqual(found["others"], [{"entity": "PLT-001", "figure": "des.plat_fill_m3", "volume_m3": 1234.5}])
        self.assertNotIn("/", json.dumps(found))
        self.assertNotIn("\\\\", json.dumps(found))


class ArchitectureTest(unittest.TestCase):
    """P-2, ADR-0035: ``reserves/balance_store.py`` lee de ``design`` solo las constantes de ``design.provenance`` (la lista cerrada de la 022 no se amplía)."""

    def test_the_module_imports_nothing_of_design_but_provenance(self) -> None:
        path = EXTENSION_DIR / "reserves" / "balance_store.py"
        source = path.read_text(encoding="utf-8")
        self.assertEqual(balance_problems(source), [])
        ast.parse(source)

    def test_it_does_not_import_bl_or_a_library(self) -> None:
        source = (EXTENSION_DIR / "reserves" / "balance_store.py").read_text(encoding="utf-8")
        heads = {alias.name.partition(".")[0] for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Import) for alias in node.names}
        heads |= {(node.module or "").partition(".")[0] for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ImportFrom) and node.level == 0}
        self.assertFalse(heads & {"bpy", "bmesh", "gpu", "mathutils"}, heads)


if __name__ == "__main__":
    unittest.main()
