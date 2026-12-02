# SPDX-License-Identifier: GPL-3.0-or-later
"""El modelo del balance de tierras: ``BalancePlan`` y sus elementos, los términos, la colocación, la tabla y el trabajo (spec 031, T04; HU-031-2, HU-031-3; RF-031-09, 10, 11, 12, 14, 15, 16;
plan 031 §5.1, §5.2.2, §5.3.1 y §5.4 A8 a A12; ADR-0035; HT-1).

Sin proyecto: dataclasses **congeladas** y con tipo; el plan del balance son **dos cosas** (su estructura —periodos, aperturas, excedentes y usos, cada periodo con su código inmutable— y sus valores,
los parámetros ``res.balance.{b}.adj.{p}.*``, **sin valor por defecto**); lo que se rechaza al guardar lo dice ``validate`` con una lista de problemas (``res.balplan_invalid``) o con el rango de la clave
(``ParamError``); los códigos de error, de aviso y de nota son los de ``reserves.messages``; el trabajo (``BalanceJob``) lleva todo lo leído y nada del proyecto.
"""

from __future__ import annotations

import dataclasses
import math
import re
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender

model = import_geoblender("reserves.balance_model")
params = import_geoblender("reserves.params")
messages = import_geoblender("reserves.messages")
materials = import_geoblender("reserves.materials")
core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")

ParamError = core_params.ParamError


def make_plan(code: str = "plan_a", name: str = "Plan A", **changes: Any) -> Any:
    """Un plan del balance de prueba: tres periodos (dos por cubicación por unidades y el último del plan de avances), los destinos D1 y D2 abiertos como en CE-031-03, excedentes en el segundo y
    el uso de una plataforma."""
    periods = (model.Period("p1", "Primero", "Cubicación 1"), model.Period("p2", "Segundo", "Cubicación 2"), model.Period("p3", "Tercero", "Plan 022", "advances"))
    openings = (model.Opening("p1", "DMP-001"), model.Opening("p2", "DMP-001"), model.Opening("p2", "DMP-002"), model.Opening("p3", "DMP-002"))
    adjustments = (model.Adjustment("p2", 4000.0, None),)
    uses = (model.FillUse("PLT-001", "p1"), model.FillUse("BUT-001"))
    base: dict[str, Any] = dict(periods=periods, openings=openings, adjustments=adjustments, uses=uses)
    base.update(changes)
    return model.BalancePlan(code, name, **base)


def problems_of(plan: Any) -> list[str]:
    return [item.code for item in plan.problems()]


class PlanTest(unittest.TestCase):
    """El plan del balance: estructura y valores."""

    def test_a_plan_is_a_frozen_value_with_its_four_kinds_of_element(self) -> None:
        """RF-031-15 (P-11): un plan lleva su código inmutable, su nombre, sus periodos (cada uno con su fuente y su clase), los destinos abiertos en cada uno, los excedentes y la re-excavación declarados y
        los usos de las demás entidades de relleno; sin ningún valor por defecto (todo vacío)."""
        plan = make_plan()
        self.assertEqual((plan.code, plan.name, [item.code for item in plan.periods]), ("plan_a", "Plan A", ["p1", "p2", "p3"]))
        self.assertEqual([item.kind for item in plan.periods], ["units", "units", "advances"])
        self.assertEqual((plan.period("p3").source, plan.period("p3").is_advances, plan.period("p1").is_advances), ("Plan 022", True, False))
        self.assertEqual((plan.opened_in("p2"), plan.opened_in("p3"), plan.opened_in("p9")), (("DMP-001", "DMP-002"), ("DMP-002",), ()))
        self.assertEqual(plan.dumps, ("DMP-001", "DMP-002"))
        self.assertEqual((plan.adjustment("p2").surplus_m3, plan.adjustment("p2").reexcavation_m3, plan.adjustment("p1")), (4000.0, None, None))
        self.assertEqual((plan.use("PLT-001").period, plan.use("BUT-001").period, plan.use("PLT-002")), ("p1", "", None))
        empty = model.BalancePlan("vacio", "Vacío")
        self.assertEqual((empty.periods, empty.openings, empty.adjustments, empty.uses, empty.dumps), ((), (), (), (), ()))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            plan.name = "otro"  # type: ignore[misc]
        with self.assertRaises(KeyError):
            plan.period("p9")
        for element, attr in ((plan.periods[0], "name"), (plan.openings[0], "period"), (plan.adjustments[0], "period"), (plan.uses[0], "entity")):
            with self.assertRaises(dataclasses.FrozenInstanceError):
                setattr(element, attr, "x")

    def test_types_are_checked_when_building(self) -> None:
        """Principio de las specs 018 y 022: un tipo que no es el suyo es ``TypeError`` y una clase de fuente desconocida, ``ValueError``; un código mal escrito **no** se rechaza al construir
        (lo dice ``problems``)."""
        for build, kind in ((lambda: model.Period("p1", 7), TypeError), (lambda: model.Period("p1", "P", "x", "nunca"), ValueError), (lambda: model.Period("p1", "P", 5), TypeError),
                            (lambda: model.Adjustment("p1", "4"), TypeError), (lambda: model.Adjustment("p1", True), TypeError), (lambda: model.Adjustment("p1", float("nan")), ValueError),
                            (lambda: model.FillUse("PLT-001", 3), TypeError), (lambda: model.Opening("p1", None), TypeError), (lambda: model.BalancePlan("a", "A", periods=("p1",)), TypeError),
                            (lambda: model.BalancePlan("a", "A", openings=(("p1", "DMP-001"),)), TypeError), (lambda: model.BalancePlan(1, "A"), TypeError)):
            with self.subTest(), self.assertRaises(kind):
                build()
        self.assertEqual(model.PERIOD_SOURCES, ("units", "advances"))
        self.assertEqual(problems_of(model.BalancePlan("Mal Codigo", "A")), ["res.plan_code_invalid"])

    def test_a_valid_plan_has_no_problems_and_passes_validation(self) -> None:
        """RF-031-15: el plan de prueba (periodos, aperturas, excedentes y usos coherentes) no tiene problemas y ``validate`` no lanza nada; tampoco uno sin periodos ni aperturas (lo dice el cálculo)."""
        plan = make_plan()
        self.assertEqual(plan.problems(), ())
        plan.validate()
        model.BalancePlan("solo", "Solo el nombre").validate()

    def test_what_makes_the_structure_invalid_is_listed_with_its_codes(self) -> None:
        """RF-031-15 (reutiliza los ``res.plan_*`` de los elementos y trae los suyos ``res.balplan_*``): nombre vacío o repetido, código que no vale o repetido, una apertura, un excedente o un uso de un
        periodo que no existe, un destino abierto dos veces en un periodo, un periodo que declara dos veces sus ajustes, una entidad dos veces en los usos y un código que no es de un destino o de una entidad."""
        base = make_plan()
        cases: dict[str, tuple[Any, list[str]]] = {
            "nombre del plan vacío": (base.renamed(" "), ["res.plan_name_empty"]),
            "nombre de un periodo repetido": (base.with_period(model.Period("p4", "primero")), ["res.plan_name_repeated"]),
            "código de periodo repetido": (dataclasses_replace(base, periods=(*base.periods, model.Period("p1", "Otro"))), ["res.plan_code_repeated"]),
            "código de periodo que no vale": (base.with_period(model.Period("Periodo 4", "Cuarto")), ["res.plan_code_invalid"]),
            "apertura en un periodo que no existe": (base.with_opening("p9", "DMP-001"), ["res.balplan_opening_period_unknown"]),
            "destino que no es un destino": (base.with_opening("p1", "PLT-001"), ["res.balplan_dump_code"]),
            "destino abierto dos veces": (dataclasses_replace(base, openings=(*base.openings, model.Opening("p1", "DMP-001"))), ["res.balplan_opening_repeated"]),
            "excedente de un periodo que no existe": (base.with_adjustment(model.Adjustment("p9", 1.0)), ["res.balplan_adjust_period_unknown"]),
            "ajustes de un periodo dos veces": (dataclasses_replace(base, adjustments=(*base.adjustments, model.Adjustment("p2", 1.0))), ["res.balplan_adjust_repeated"]),
            "uso en un periodo que no existe": (base.with_use(model.FillUse("PLT-002", "p9")), ["res.balplan_use_period_unknown"]),
            "entidad dos veces en los usos": (dataclasses_replace(base, uses=(*base.uses, model.FillUse("PLT-001", "p2"))), ["res.balplan_use_repeated"]),
            "entidad que no es un código": (base.with_use(model.FillUse("plataforma uno")), ["res.balplan_entity_code"]),
        }
        for label, (plan, expected) in cases.items():
            with self.subTest(label):
                self.assertEqual(problems_of(plan), expected)
                with self.assertRaises(model.BalancePlanError) as caught:
                    plan.validate()
                self.assertEqual(caught.exception.code, "res.balplan_invalid")
                self.assertEqual([item.code for item in caught.exception.problems], expected)
                self.assertIn("«Plan A»" if label != "nombre del plan vacío" else "«plan_a»", caught.exception.text)

    def test_a_value_outside_its_range_is_rejected_with_the_key(self) -> None:
        """RF-031-09, H-21: un excedente o una re-excavación negativos se rechazan con ``ParamError`` que nombra la clave y el rango (m³ ≥ 0) antes de guardar; ``None`` (sin declarar) vale."""
        plan = make_plan().with_adjustment(model.Adjustment("p1", -5.0, 0.0))
        with self.assertRaises(ParamError) as caught:
            plan.validate()
        self.assertEqual(caught.exception.key, "res.balance.plan_a.adj.p1.surplus_m3")
        make_plan().with_adjustment(model.Adjustment("p1", None, None)).validate()
        make_plan().with_adjustment(model.Adjustment("p1", 0.0, 12.5)).validate()

    def test_cascade_when_a_period_leaves_and_edits_by_code(self) -> None:
        """RF-031-15 (como ``Plan.without_period`` de la 022): quitar un periodo quita **con él** sus aperturas y sus ajustes, y deja las entidades que se le asignaban sin periodo (cuentan solo en el
        total del plan, H-5); renombrar no cambia el código; un periodo nuevo recibe su código del nombre, sin repetir; añadir una apertura que ya está no la repite."""
        plan = make_plan()
        without = plan.without_period("p2")
        self.assertEqual([item.code for item in without.periods], ["p1", "p3"])
        self.assertEqual(without.openings, (model.Opening("p1", "DMP-001"), model.Opening("p3", "DMP-002")))
        self.assertEqual(without.adjustments, ())
        self.assertEqual(plan.without_period("p1").use("PLT-001"), model.FillUse("PLT-001", ""))
        self.assertEqual(without.problems(), ())
        with self.assertRaises(KeyError):
            plan.without_period("p9")
        renamed = plan.with_period(plan.period("p1").renamed("Mes 1"))
        self.assertEqual((renamed.period("p1").name, [item.code for item in renamed.periods]), ("Mes 1", ["p1", "p2", "p3"]))
        self.assertEqual(plan.new_code("Primero"), "primero")
        self.assertEqual(plan.new_code("p1"), "p1_2")
        self.assertEqual(plan.new_code("1-5"), "period_1_5")
        self.assertEqual(plan.with_opening("p1", "DMP-001").openings, plan.openings)
        self.assertEqual(plan.with_opening("p3", "DMP-001").opened_in("p3"), ("DMP-002", "DMP-001"))
        self.assertEqual(plan.without_opening("p2", "DMP-001").opened_in("p2"), ("DMP-002",))
        self.assertEqual(plan.without_opening("p2", "DMP-009"), plan)
        self.assertEqual(plan.without_adjustment("p2").adjustments, ())
        self.assertEqual(plan.without_use("PLT-001").use("PLT-001"), None)
        self.assertEqual(plan.with_use(model.FillUse("PLT-001", "p3")).use("PLT-001").period, "p3")
        self.assertEqual([item.entity for item in plan.with_use(model.FillUse("PLT-001", "p3")).uses], ["PLT-001", "BUT-001"])
        with self.assertRaises(ValueError):
            model.element_code("fill", "x", ())  # type: ignore[call-arg]

    def test_the_values_are_the_parameters_and_come_back_the_same(self) -> None:
        """RF-031-09, ADR-0027: ``values`` da cada excedente y re-excavación de cada periodo que declara ajustes por su clave ``res.balance.{b}.adj.{p}.*`` (``None``: sin declarar) y ``from_values`` los
        vuelve a leer con la estructura guardada; lo que no está queda sin declarar."""
        plan = make_plan().with_adjustment(model.Adjustment("p3", 0.0, 1500.5))
        found = plan.values()
        self.assertEqual(found, {"res.balance.plan_a.adj.p2.surplus_m3": 4000.0, "res.balance.plan_a.adj.p2.reexcavation_m3": None,
                                 "res.balance.plan_a.adj.p3.surplus_m3": 0.0, "res.balance.plan_a.adj.p3.reexcavation_m3": 1500.5})
        for key in found:
            self.assertIn(key, [params.balance_key(plan.code, p, v) for p in ("p2", "p3") for v in params.BalanceParam])
        structure = (tuple((item.code, item.name, item.source, item.kind) for item in plan.periods), tuple((item.period, item.dump) for item in plan.openings),
                     tuple(item.period for item in plan.adjustments), tuple((item.entity, item.period) for item in plan.uses))
        self.assertEqual(model.BalancePlan.from_values(plan.code, plan.name, *structure, found), plan)
        blank = model.BalancePlan.from_values(plan.code, plan.name, *structure, {})
        self.assertEqual([(item.period, item.surplus_m3, item.reexcavation_m3) for item in blank.adjustments], [("p2", None, None), ("p3", None, None)])
        self.assertEqual(model.BalancePlan("sin", "Sin ajustes").values(), {})


def dataclasses_replace(plan: Any, **changes: Any) -> Any:
    """El plan con la estructura cambiada **sin** pasar por los métodos que impiden repetir (para probar que ``problems`` lo ve)."""
    return dataclasses.replace(plan, **changes)


class TermsTest(unittest.TestCase):
    """A8: los términos del balance."""

    def test_the_swollen_volume_is_known_only_when_every_unit_has_its_k(self) -> None:
        """RF-031-09, RF-031-10 (CE-031-03; A8): el periodo suma el in situ y el esponjado de sus unidades y, con lo declarado, lo disponible; **si una unidad no tiene K**, no hay esponjado ni
        disponible (``None``) y se sabe cuál falta: nunca se supone un K; una unidad suelta no se esponja y cuenta tal cual."""
        first = model.UnitTerm("estéril 1", 100000.0, 1.25, 125000.0, k_source="version")
        loose = model.UnitTerm("estéril suelto", 10000.0, None, 10000.0, loose=True)
        term = model.PeriodTerms("p1", (first, loose), 4000.0, 1000.0, (model.OtherFill("PLT-001", 3000.0, "p1", "des.plat_fill_m3"),))
        self.assertEqual((term.insitu_m3, term.swollen_m3, term.other_fill_m3, term.available_m3), (110000.0, 135000.0, 3000.0, 140000.0))
        self.assertEqual(term.missing_units, ())
        missing = model.UnitTerm("estéril 2", 250000.0)
        broken = model.PeriodTerms("p2", (first, missing))
        self.assertEqual((broken.insitu_m3, broken.swollen_m3, broken.available_m3, broken.missing_units), (350000.0, None, None, ("estéril 2",)))
        self.assertTrue(missing.missing and not first.missing and not loose.missing)
        bare = model.PeriodTerms("p3")
        self.assertEqual((bare.insitu_m3, bare.swollen_m3, bare.available_m3, bare.other_fill_m3, bare.adjust_missing), (0.0, 0.0, 0.0, 0.0, ()))

    def test_units_are_checked(self) -> None:
        """RF-031-09: un volumen o un esponjado negativos o no finitos se rechazan; la unidad suelta no lleva K; el origen del K es la versión o el proyecto; los ajustes no declarados se nombran."""
        for build, kind in ((lambda: model.UnitTerm("u", -1.0), ValueError), (lambda: model.UnitTerm("u", 1.0, 1.2, -5.0), ValueError), (lambda: model.UnitTerm("u", float("nan")), ValueError),
                            (lambda: model.UnitTerm("u", 1.0, 1.2, 1.2, loose=True), ValueError), (lambda: model.UnitTerm("u", 1.0, 0.0, 0.0), ValueError),
                            (lambda: model.UnitTerm("u", 1.0, 1.2, 1.2, k_source="nube"), ValueError), (lambda: model.UnitTerm("", 1.0), ValueError), (lambda: model.UnitTerm("u", "1"), TypeError),
                            (lambda: model.OtherFill("PLT-001", -1.0), ValueError), (lambda: model.OtherFill("plataforma", 1.0), ValueError),
                            (lambda: model.PeriodTerms("p1", (), -1.0), ValueError), (lambda: model.PeriodTerms("p1", ("u",)), TypeError)):
            with self.subTest(), self.assertRaises(kind):
                build()
        term = model.PeriodTerms("p2", (), 0.0, 0.0, (), ("surplus_m3",))
        self.assertEqual(term.adjust_missing, ("surplus_m3",))

    def test_terms_find_a_period_and_the_uses_without_period(self) -> None:
        """RF-031-09, H-5: los términos se buscan por periodo (sin repetir) y llevan aparte lo de las entidades sin periodo (cuenta solo en el total del plan)."""
        terms = model.Terms((model.PeriodTerms("p1"), model.PeriodTerms("p2")), (model.OtherFill("BUT-001", 2500.0, "", "des.buttress_fill_m3"),))
        self.assertEqual((terms.period("p2").period, terms.unassigned[0].entity, terms.unassigned_m3), ("p2", "BUT-001", 2500.0))
        with self.assertRaises(KeyError):
            terms.period("p9")
        with self.assertRaises(ValueError):
            model.Terms((model.PeriodTerms("p1"), model.PeriodTerms("p1")))
        with self.assertRaises(ValueError):
            model.Terms((), (model.OtherFill("BUT-001", 2500.0, "p1"),))  # lo asignado a un periodo no va aparte


class PlacementTest(unittest.TestCase):
    """A9 y A11: la colocación y la tabla."""

    def test_a_capacity_is_one_number_or_one_per_period(self) -> None:
        """RF-031-11, RF-031-18 (H-7): la capacidad de un destino exterior es una; la de un hueco, la de cada periodo (0 antes de excavar); se pide por periodo y, sin ella, es un error del programa."""
        outside = model.DumpCapacity("DMP-001", "Norte", 1, 300000.0)
        hole = model.DumpCapacity("DMP-002", "Hueco", 2, None, {"p1": 0.0, "p2": 53760.0})
        self.assertEqual((outside.capacity_at("p1"), outside.is_hole, hole.is_hole, hole.capacity_at("p1"), hole.capacity_at("p2")), (300000.0, False, True, 0.0, 53760.0))
        with self.assertRaises(KeyError):
            hole.capacity_at("p9")
        for build, kind in ((lambda: model.DumpCapacity("DMP-001", "N", 1), ValueError), (lambda: model.DumpCapacity("DMP-001", "N", 1, 5.0, {"p1": 1.0}), ValueError),
                            (lambda: model.DumpCapacity("DMP-001", "N", 1, -5.0), ValueError), (lambda: model.DumpCapacity("DMP-001", "N", 1, None, {"p1": -1.0}), ValueError),
                            (lambda: model.DumpCapacity("PLT-001", "N", 1, 5.0), ValueError), (lambda: model.DumpCapacity("DMP-001", "N", 1.5, 5.0), TypeError),
                            (lambda: model.DumpCapacity("DMP-001", "", 1, 5.0), ValueError)):
            with self.subTest(), self.assertRaises(kind):
                build()

    def test_a_placement_never_puts_more_than_the_capacity_and_what_is_left_is_the_carry(self) -> None:
        """RF-031-11 (A9): lo colocado en un destino y periodo no pasa de su capacidad libre, que se da; lo que sobra es el arrastre; ``faltan_m3`` es otra cosa que el déficit; la capacidad cerrada
        sin usar (``stranded``) va aparte (H-6)."""
        first = model.DumpPlacement("DMP-001", "p1", 1, 150000.0, 150000.0, 150000.0, 0.0, 150000.0)
        second = model.DumpPlacement("DMP-002", "p1", 2, 40000.0, 40000.0, 25000.0, 15000.0, 25000.0)
        period = model.PeriodPlacement("p1", 190000.0, 0.0, 0.0, 190000.0, 175000.0, 15000.0, 0.0, (first, second), ("DMP-001",))
        self.assertEqual((period.dump("DMP-002").free_after_m3, period.carry_out_m3, period.full, period.missing_m3), (15000.0, 15000.0, ("DMP-001",), 0.0))
        stranded = model.Stranded("DMP-002", "p1", 15000.0)
        placement = model.Placement((period,), (stranded,))
        self.assertEqual((placement.period("p1"), placement.stranded_m3), (period, 15000.0))
        for build, kind in ((lambda: model.DumpPlacement("DMP-001", "p1", 1, 300.0, 100.0, 200.0, 0.0, 200.0), ValueError),  # coloca más que la capacidad libre
                            (lambda: model.DumpPlacement("DMP-001", "p1", 1, 100.0, 100.0, 50.0, 60.0, 50.0), ValueError),  # la libre al final no es la de antes menos lo colocado
                            (lambda: model.DumpPlacement("DMP-001", "p1", 1, 100.0, 200.0, 0.0, 200.0, 0.0), ValueError),  # la libre de antes pasa de la capacidad
                            (lambda: model.DumpPlacement("DMP-001", "p1", 1, -1.0, 0.0, 0.0, 0.0, 0.0), ValueError),
                            (lambda: model.PeriodPlacement("p1", 1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, (first, first), ()), ValueError),
                            (lambda: model.PeriodPlacement("p1", 1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, (), ("DMP-009",)), ValueError),
                            (lambda: model.Stranded("DMP-001", "p1", -1.0), ValueError),
                            (lambda: model.Placement((period, period)), ValueError)):
            with self.subTest(), self.assertRaises(kind):
                build()
        with self.assertRaises(KeyError):
            period.dump("DMP-009")
        with self.assertRaises(KeyError):
            placement.period("p9")

    def test_the_table_has_one_row_per_period_and_one_accumulated_and_finds_them(self) -> None:
        """RF-031-15, RF-031-09, RF-031-12 (A11): la tabla lleva, por periodo y acumulado, los términos, lo colocado, la capacidad libre, la diferencia, el déficit o la holgura y el K máximo; **sin K,
        sin esponjado ni diferencia ni déficit ni K máximo** (``None``); se busca por periodo y por acumulado."""
        row = model.BalanceRow("p2", False, 350000.0, 6000.0, 0.0, 0.0, 187500.0, 12000.0, 250000.0, 12500.0, 0.0, 5000.0, 2.5, 2.316667)
        total = dataclasses.replace(row, cumulative=True)
        sinless = model.BalanceRow("p1", False, 100000.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        table = model.BalanceTable((row, total, sinless))
        self.assertIs(table.row("p2"), row)
        self.assertIs(table.row("p2", cumulative=True), total)
        self.assertTrue(all(getattr(sinless, attr) is None for attr in ("swollen_m3", "diff_m3", "deficit_m3", "slack_m3", "slack_pct", "kmax")))
        self.assertEqual((row.kmax, table.findings, table.placements, table.stranded), (2.316667, (), (), ()))
        with self.assertRaises(KeyError):
            table.row("p9")
        with self.assertRaises(KeyError):
            table.row("p1", cumulative=True)
        with self.assertRaises(ValueError):
            model.BalanceTable((row, row))
        with self.assertRaises(ValueError):
            dataclasses.replace(row, deficit_m3=-1.0)
        # el K máximo puede salir menor que 1 (ni sin esponjar cabe): se da tal cual
        self.assertEqual(dataclasses.replace(row, kmax=0.93).kmax, 0.93)
        with self.assertRaises(ValueError):
            dataclasses.replace(row, kmax=float("inf"))
        with self.assertRaises(ValueError):
            dataclasses.replace(row, placed_m3=-1.0)

    def test_the_table_with_its_placements_and_findings(self) -> None:
        """RF-031-11, RF-031-16: la tabla lleva lo colocado por destino y periodo, la capacidad cerrada sin usar y los hallazgos (avisos y notas del balance)."""
        placed = model.DumpPlacement("DMP-001", "p1", 1, 100.0, 100.0, 20.0, 80.0, 20.0)
        finding = model.BalanceFinding(model.FindingCode.DEFICIT, "p2", value=20000.0, values={"period": "Segundo", "value": 20000.0, "dumps": "Norte", "kmax": 1.07})
        note = model.BalanceFinding(model.NoteCode.SLACK, "p1", value=6000.0, values={"value": 6000.0, "percent": 3.2, "kmax": 2.3})
        row = model.BalanceRow("p1", False, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
        table = model.BalanceTable((row,), (placed,), (model.Stranded("DMP-001", "p3", 20.0),), (finding, note))
        self.assertEqual((table.placement("DMP-001", "p1"), table.stranded_m3, [item.severity for item in table.findings]), (placed, 20.0, ["warning", "note"]))
        self.assertIn("Segundo", finding.text())
        self.assertIn("Second", model.BalanceFinding(model.FindingCode.DEFICIT, "p2", values={"period": "Second", "value": 1.0, "dumps": "N", "kmax": 1.0}).text("en"))
        with self.assertRaises(KeyError):
            table.placement("DMP-009", "p1")
        for code in ("res.balance_code_taken", "res.balance_no_dumps", "res.plan_invalid", "des.dump_depression", "nada"):
            with self.subTest(code=code), self.assertRaises(ValueError):
                model.BalanceFinding(code, "p1")

    def test_the_hypothesis_that_closes_the_balance(self) -> None:
        """RF-031-14 (A12): la hipótesis lleva el parámetro (por su nombre, no por su clave), el valor anterior, el nuevo y el efecto en m³ y el sentido (cierra o abre); su hallazgo es
        ``res.balance_closed_by_hypothesis`` con esos cuatro valores y, al revés (T16), ``res.balance_opened_by_hypothesis``; el parámetro conserva su nombre en inglés."""
        found = model.HypothesisFinding("Esponjado (K) de «Estéril 1»", 1.40, 1.10, 12500.0, "closed", key="res.unit.esteril_1.swell")
        self.assertEqual((found.parameter, found.previous, found.new, found.effect_m3, found.direction), ("Esponjado (K) de «Estéril 1»", 1.40, 1.10, 12500.0, "closed"))
        finding = found.finding("p3")
        self.assertEqual((finding.code, finding.period, finding.severity), ("res.balance_closed_by_hypothesis", "p3", "warning"))
        text = finding.text()
        for needed in ("Esponjado (K)", "1,40", "1,10", messages.Fixed(12500.0, 1).shown("es"), "hipótesis", "de déficit a cierre"):
            self.assertIn(needed, text)
        opened = model.HypothesisFinding("Esponjado (K) de «Estéril 1»", 1.10, 1.40, -12500.0, "opened")
        finding = opened.finding("p3")
        self.assertEqual((finding.code, finding.period, finding.severity, finding.value), ("res.balance_opened_by_hypothesis", "p3", "warning", -12500.0))
        self.assertIn("de cierre a déficit", finding.text())
        self.assertNotIn("-", finding.text())
        named = model.HypothesisFinding(messages.Named("Esponjado (K) de «Estéril 1»", "Swell (K) of «Waste 1»"), 1.40, 1.10, 5.0, "closed")
        self.assertIn("Swell (K) of «Waste 1»", named.finding().text("en"))
        self.assertIn("Esponjado (K) de «Estéril 1»", named.finding().text("es"))
        for build in (lambda: model.HypothesisFinding("K", 1.0, 1.1, 5.0, "sideways"), lambda: model.HypothesisFinding("", 1.0, 1.1, 5.0, "closed"),
                      lambda: model.HypothesisFinding("K", 1.0, float("nan"), 5.0, "closed"), lambda: model.HypothesisFinding("K", 1.0, 1.1, float("inf"), "closed")):
            with self.subTest(), self.assertRaises(ValueError):
                build()


class JobTest(unittest.TestCase):
    """``BalanceJob``: todo lo leído y nada del proyecto."""

    def column(self) -> Any:
        return materials.MaterialColumn(())

    def test_a_job_holds_what_was_read_and_nothing_of_the_project(self) -> None:
        """RF-031-09, RF-031-15 (plan 031 §5.3.1; lo que ``AdvanceJob`` a la 022): el plan, el estéril in situ por unidad y periodo, la columna, los parámetros resueltos de la 011 (K y porcentajes), de
        dónde sale cada K, lo colocado por las demás entidades de relleno y la capacidad de cada destino; ninguna ruta, conexión, proyecto ni versión."""
        plan = make_plan()
        job = model.BalanceJob(plan, (model.PeriodVolumes("p1", {"estéril 1": 100000.0}), model.PeriodVolumes("p2", {"estéril 1": 120000.0, "estéril 2": 5000.0})), self.column(),
                               {"res.unit.esteril_1.swell": 1.25}, {"res.unit.esteril_1.swell": "version"}, (model.OtherFill("PLT-001", 3000.0, "p1", "des.plat_fill_m3"),),
                               (model.DumpCapacity("DMP-001", "Norte", 1, 300000.0), model.DumpCapacity("DMP-002", "Hueco", 2, None, {"p1": 0.0, "p2": 10.0, "p3": 20.0})))
        self.assertEqual((job.plan, job.volume("p2").total_m3, job.volume("p3"), job.capacity("DMP-002").is_hole), (plan, 125000.0, None, True))
        self.assertEqual(job.params["res.unit.esteril_1.swell"], 1.25)
        forbidden = {"project", "conn", "path", "version", "operation"}
        self.assertFalse(forbidden & {item.name for item in dataclasses.fields(job)})
        with self.assertRaises(TypeError):
            job.params["x"] = 1  # type: ignore[index]
        with self.assertRaises(TypeError):
            job.volume("p1").units["otra"] = 1.0  # type: ignore[index]
        with self.assertRaises(dataclasses.FrozenInstanceError):
            job.plan = plan  # type: ignore[misc]
        with self.assertRaises(KeyError):
            job.capacity("DMP-009")

    def test_what_does_not_fit_is_a_programming_error(self) -> None:
        """RF-031-15: un periodo con volumen que el plan no tiene, un periodo o un destino repetidos, un volumen negativo, un origen del K que no es la versión ni el proyecto y un tipo que no es el suyo son
        errores del programa (la preparación ya rechazó con su causa)."""
        plan = make_plan()
        column = self.column()
        volumes = (model.PeriodVolumes("p1", {"u": 1.0}),)
        capacity = (model.DumpCapacity("DMP-001", "Norte", 1, 300000.0),)
        cases = [
            ("periodo que el plan no tiene", (plan, (model.PeriodVolumes("p9", {"u": 1.0}),), column, {}, {}, (), capacity), ValueError),
            ("periodo repetido", (plan, volumes + volumes, column, {}, {}, (), capacity), ValueError),
            ("destino repetido", (plan, volumes, column, {}, {}, (), capacity + capacity), ValueError),
            ("origen del K desconocido", (plan, volumes, column, {}, {"res.unit.u.swell": "nube"}, (), capacity), ValueError),
            ("plan que no es un plan", ("plan_a", volumes, column, {}, {}, (), capacity), TypeError),
            ("columna que no es una columna", (plan, volumes, "columna", {}, {}, (), capacity), TypeError),
            ("volumen que no es un volumen", (plan, ({"u": 1.0},), column, {}, {}, (), capacity), TypeError),
            ("otra entidad que no lo es", (plan, volumes, column, {}, {}, ("PLT-001",), capacity), TypeError),
            ("capacidad que no lo es", (plan, volumes, column, {}, {}, (), (300000.0,)), TypeError),
        ]
        for label, args, kind in cases:
            with self.subTest(label), self.assertRaises(kind):
                model.BalanceJob(*args)
        with self.assertRaises(ValueError):
            model.PeriodVolumes("p1", {"u": -1.0})
        with self.assertRaises(ValueError):
            model.PeriodVolumes("p1", {"": 1.0})
        with self.assertRaises(ValueError):
            model.PeriodVolumes(" ", {})


class CodesTest(unittest.TestCase):
    """Los códigos de rechazo, de aviso y de nota son los de ``reserves.messages`` (su valor **es** el código)."""

    def by_severity(self, severity: str) -> set[str]:
        return {code for code, message in messages.MESSAGES.items() if code.startswith("res.balance_") and message.severity == severity}

    def test_the_codes_are_the_messages_of_the_balance_in_the_catalog(self) -> None:
        """RF-031-09 a 16: ``BalanceCode`` son los diez rechazos (error), ``FindingCode`` los nueve avisos y ``NoteCode`` las tres notas de ``res.balance_*`` del catálogo, uno por uno y ninguno más."""
        self.assertEqual({item.value for item in model.BalanceCode}, self.by_severity("error"))
        self.assertEqual({item.value for item in model.FindingCode}, self.by_severity("warning"))
        self.assertEqual({item.value for item in model.NoteCode}, self.by_severity("note"))
        self.assertEqual((len(model.BalanceCode), len(model.FindingCode), len(model.NoteCode)), (10, 9, 3))

    def test_the_messages_of_the_plan_of_the_balance(self) -> None:
        """RF-031-15 (UI-08, UI-09): los ``res.balplan_*`` son el rechazo de la estructura y sus notas; cada uno, con su texto en los dos idiomas con los mismos marcadores y **sin una clave interna**."""
        codes = {code: message.severity for code, message in messages.MESSAGES.items() if code.startswith("res.balplan_")}
        self.assertEqual(codes, {
            "res.balplan_invalid": "error", "res.balplan_opening_period_unknown": "note", "res.balplan_dump_code": "note", "res.balplan_opening_repeated": "note",
            "res.balplan_adjust_period_unknown": "note", "res.balplan_adjust_repeated": "note", "res.balplan_use_period_unknown": "note", "res.balplan_use_repeated": "note",
            "res.balplan_entity_code": "note"})
        i18n = import_geoblender("core.i18n")
        spanish = frozenset("áéíóúüñÁÉÍÓÚÜÑ¿¡")
        for code in codes:
            message = messages.MESSAGES[code]
            with self.subTest(code=code):
                self.assertEqual(set(message.msgid) & spanish, set())
                self.assertNotEqual(message.msgid, message.es)
                self.assertEqual(i18n.placeholders(message.msgid), i18n.placeholders(message.es))
                values = {name: 1.5 for name in i18n.placeholders(message.es)}
                for language in ("es", "en"):
                    text = messages.render(code, language=language, **values)
                    self.assertNotIn("{", text)
                    self.assertNotIn("?", text)
                    self.assertNotIn("res.balance.", text)
                    self.assertIsNone(re.search(r"\b(nan|inf)\b", text, re.IGNORECASE))
                if codes[code] == "error":
                    self.assertTrue(re.search(r"[:;] |\. [A-ZÁÉÍÓÚ]", message.es), "un rechazo dice qué hacer")

    def test_the_invalid_plan_error_lists_every_problem(self) -> None:
        """RF-031-15 (UI-09): ``res.balplan_invalid`` lleva el plan y la lista de problemas en sus dos idiomas; el valor es cuántos problemas hay."""
        plan = make_plan().with_opening("p9", "DMP-001").with_use(model.FillUse("plataforma"))
        with self.assertRaises(model.BalancePlanError) as caught:
            plan.validate()
        error = caught.exception
        self.assertEqual((error.code, error.value, len(error.problems)), ("res.balplan_invalid", 2, 2))
        self.assertIn("«DMP-001»", error.text)
        self.assertIn("«p9»", error.text)
        self.assertIn("is not valid", error.text_in("en"))


class ArchitectureTest(unittest.TestCase):
    """El módulo es de ``reserves`` y no importa nada de ``design`` (P-2; lo comprueba ``test_dump_architecture_031``)."""

    def test_the_dump_code_is_the_one_of_the_design_entity(self) -> None:
        """P-2, ADR-0035: ``reserves`` no importa ``design.params``, así que el prefijo de un destino está escrito aquí; esta prueba lo cruza con el de ``design.params`` (el tipo ``dump``, ``DMP``)."""
        self.assertEqual(design_params.entity_params_of("DMP-001").kind, "dump")
        self.assertTrue(model.is_dump_code("DMP-001") and model.is_dump_code("DMP-1234"))
        for text in ("PLT-001", "dmp-001", "DMP-01", "DMP001", "", "DMP-001 "):
            self.assertFalse(model.is_dump_code(text), text)
        self.assertTrue(model.is_entity_code("PLT-001") and model.is_entity_code("BUT-010") and not model.is_entity_code("P-001"))

    def test_the_module_exports_what_it_defines(self) -> None:
        """HT-1: todo lo que nombran el plan (§5.1 y §5.3.1) y las notas de ``tasks.md`` está en ``__all__`` y es una dataclass inmutable o un enumerado."""
        needed = {"BalancePlan", "Period", "Opening", "Adjustment", "Terms", "Placement", "BalanceTable", "BalanceFinding", "HypothesisFinding", "BalanceJob", "BalanceCode"}
        self.assertLessEqual(needed, set(model.__all__))
        self.assertEqual(len(model.__all__), len(set(model.__all__)))
        for name in model.__all__:
            item = getattr(model, name)
            if dataclasses.is_dataclass(item):
                self.assertTrue(item.__dataclass_params__.frozen, f"{name} es inmutable")  # type: ignore[attr-defined]
        self.assertTrue(math.isfinite(dd.EPS_VOLUME))


if __name__ == "__main__":
    unittest.main()
