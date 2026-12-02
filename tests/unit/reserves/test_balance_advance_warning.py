# SPDX-License-Identifier: GPL-3.0-or-later
"""El aviso de «no cabe» al proponer los avances de la 022, sin proyecto (spec 031, T39; HU-031-3; RF-031-16; plan 031 §5.4 A11 y A12; hallazgo A-1 de la verificación única).

«Calcular avances» (022) deja en memoria las cifras de cada avance (``AdvanceFigures``: la cubicación de cada periodo, con su estéril in situ por unidad). ``reserves.balance_advance_warning`` las da al
balance de la 031 **como la fuente de los periodos que lee de un plan de avances** (``ProposedVolumes``: lo que leería de ``res_adv_<plan>`` si los avances ya estuvieran creados) y llama a **la misma función de
colocar** (``balance_store.prepare_balance_units`` y ``calculate``: ni una línea de cálculo propia). Aquí, lo que no necesita proyecto; la parte con proyecto y destinos de verdad, en
``milestone_balance_advance_warning`` (CE-031-04 con los avances de la 022).

- **Los volúmenes** (:func:`proposed_volumes`): de cada periodo, la fila del total de cada unidad (todos los dominios, sin banco ni componente, el volumen in situ), las mismas filas que lee
  ``volumes_of_table`` de ``res_adv_`` (**la misma lectura**); lo demás de la tabla (fases, bancos, componentes, áreas, otras magnitudes, filas sin valor) no cuenta.
- **A quién sirven** (:meth:`ProposedVolumes.covers`): solo a los periodos del balance cuya fuente es **un plan de avances** y **de este plan** (el mismo nombre de dato, como lee el balance: un nombre
  con otras mayúsculas o con espacios es el mismo dato); no a una cubicación por unidades, ni a otro plan, ni a un periodo sin fuente.
- **Lo que se dice** (:class:`AdvanceBalanceWarning`): solo los avisos de que un periodo no cabe (``res.balance_deficit``, RF-031-16); lo demás del balance (la holgura, la capacidad cerrada sin usar) no es
  de este aviso.
- **Capas** (RF-031-16, P-2): el módulo es de ``reserves`` y **no importa ``design``** (la lista cerrada ``reserves → design`` no se amplía).
"""

from __future__ import annotations

import ast
import unittest
from typing import Any

from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR
from tests.unit.architecture.test_dump_architecture_031 import balance_problems

model = import_geoblender("reserves.balance_model")
store = import_geoblender("reserves.balance_store")
warning = import_geoblender("reserves.balance_advance_warning")
figures_module = import_geoblender("reserves.advance_figures")
table_module = import_geoblender("reserves.table")

ALL = figures_module.ALL_FRONTS
PLAN = "plan_022"


def volume(period: str, unit: str, value: float | None, **where: Any) -> Any:
    """Una fila de la tabla de un avance con el volumen in situ de ``unit`` (la fila del total de todos los dominios, salvo lo que diga ``where``)."""
    return figures_module.AdvanceRow(period, ALL, table_module.row("volume_m3", value, unit=unit, **where))


def figures_of(*tables: tuple[str, list[Any]]) -> Any:
    return figures_module.AdvanceFigures(PLAN, tuple(figures_module.AdvanceTable(period, tuple(rows)) for period, rows in tables))


class ProposedVolumesTest(unittest.TestCase):
    """RF-031-16: los avances propuestos dan al balance, por periodo, el estéril in situ por unidad, **como lo leería de ``res_adv_``**."""

    def test_the_volumes_are_the_total_row_of_each_unit_of_each_period_in_the_order_of_the_table(self) -> None:
        found = warning.proposed_volumes(PLAN, figures_of(
            ("a1", [volume("a1", "u1", 100.0), volume("a1", "u2", 50.0), volume("a1", "fin", 9.0)]),
            ("a2", [volume("a2", "u2", 70.0), volume("a2", "u1", 30.0)])))
        self.assertEqual(found.source, PLAN)
        self.assertEqual(dict(found.by_period), {"a1": (("u1", 100.0), ("u2", 50.0), ("fin", 9.0)), "a2": (("u2", 70.0), ("u1", 30.0))})

    def test_what_is_not_the_total_of_a_unit_does_not_count(self) -> None:
        """Una fila de una fase, de un banco o de un componente, otra magnitud (el desmonte, las áreas) o sin valor no es el estéril de la unidad: la lectura de ``res_adv_`` tampoco la toma."""
        rows = [volume("a1", "u1", 100.0),
                volume("a1", "u1", 60.0, domain="fase_a"),
                volume("a1", "u1", 40.0, bench=(1000.0, 1012.0)),
                volume("a1", "u1", 25.0, component="c1"),
                volume("a1", "u2", None),
                figures_module.AdvanceRow("a1", ALL, table_module.row("cut_m3", 500.0)),
                figures_module.AdvanceRow("a1", ALL, table_module.row("volume_m3", 12.0))]  # sin unidad: el total de todo, no de una unidad
        found = warning.proposed_volumes(PLAN, figures_of(("a1", rows)))
        self.assertEqual(dict(found.by_period), {"a1": (("u1", 100.0),)})

    def test_a_period_without_rows_of_units_is_a_period_without_volumes(self) -> None:
        found = warning.proposed_volumes(PLAN, figures_of(("a1", []), ("a2", [volume("a2", "u1", 1.0)])))
        self.assertEqual(dict(found.by_period), {"a1": (), "a2": (("u1", 1.0),)})

    def test_the_program_errors_are_refused(self) -> None:
        with self.assertRaises(TypeError):
            warning.proposed_volumes(PLAN, object())
        with self.assertRaises(ValueError):
            warning.proposed_volumes("  ", figures_of(("a1", [])))


class CoversTest(unittest.TestCase):
    """Los periodos del balance a los que sirven los avances propuestos: los de **un plan de avances** de **este** plan."""

    def setUp(self) -> None:
        self.found = warning.proposed_volumes(PLAN, figures_of(("a1", [volume("a1", "u1", 1.0)])))

    def test_a_period_of_advances_whose_source_is_this_plan_is_covered(self) -> None:
        self.assertTrue(self.found.covers(model.Period("a1", "A1", PLAN, "advances")))

    def test_the_same_data_name_is_the_same_plan(self) -> None:
        """Como lee el balance (``res_adv_<nombre>``): otras mayúsculas o un espacio en vez del guion bajo dan el mismo dato."""
        for source in ("Plan 022", "PLAN_022", " plan_022 "):
            self.assertTrue(self.found.covers(model.Period("a1", "A1", source, "advances")), source)

    def test_a_cubication_by_units_another_plan_or_no_source_is_not_covered(self) -> None:
        self.assertFalse(self.found.covers(model.Period("a1", "A1", PLAN, "units")), "una cubicación por unidades del mismo nombre no es el plan de avances")
        self.assertFalse(self.found.covers(model.Period("a1", "A1", "plan_023", "advances")))
        self.assertFalse(self.found.covers(model.Period("a1", "A1", "", "advances")), "sin fuente declarada no se sabe de qué plan es")
        self.assertFalse(self.found.covers(model.Period("a1", "A1", "!!!", "advances")), "un nombre que no da ningún dato no es de este plan")


class WarningTest(unittest.TestCase):
    """:class:`AdvanceBalanceWarning`: lo que dice el balance de unos avances."""

    def test_a_warning_without_findings_or_problem_says_nothing(self) -> None:
        item = warning.AdvanceBalanceWarning("plan_a", "Plan A")
        self.assertFalse(item.says_something)
        self.assertTrue(warning.AdvanceBalanceWarning("plan_a", "Plan A", problem=ValueError("no se pudo")).says_something)
        deficit = model.BalanceFinding("res.balance_deficit", "a2", values={"period": "A2", "value": "5", "dumps": "D1", "limit": "K"})
        self.assertTrue(warning.AdvanceBalanceWarning("plan_a", "Plan A", (deficit,)).says_something)

    def test_only_the_deficit_warning_is_of_this_early_notice(self) -> None:
        slack = model.BalanceFinding("res.balance_slack", "", values={"value": "5", "percent": "1", "limit": "K"})
        with self.assertRaises(ValueError):
            warning.AdvanceBalanceWarning("plan_a", "Plan A", (slack,))


class LayersTest(unittest.TestCase):
    """RF-031-16, P-2: el aviso temprano es de ``reserves`` y no importa la geometría de ``design``; la 022 sigue sin importar el balance."""

    def test_the_module_does_not_import_design(self) -> None:
        source = (EXTENSION_DIR / "reserves" / "balance_advance_warning.py").read_text(encoding="utf-8")
        self.assertEqual(balance_problems(source), [])
        imported = {node.module for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ImportFrom)}
        self.assertFalse({name for name in imported if name and name.startswith("..design.")}, "solo design.provenance, como el balance")


if __name__ == "__main__":
    unittest.main()
