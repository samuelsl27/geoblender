# SPDX-License-Identifier: GPL-3.0-or-later
"""El aviso de «no cabe» en el resumen de «Calcular avances» de la 022, sin proyecto (spec 031, T39; HU-031-3; RF-031-16; plan 031 §5.4 A11 y A12 y §5.5; UI-01, UI-07, UI-08, UI-25; hallazgo A-1 de la
verificación única).

«Calcular avances» (``bl/ops/res_plan_advances.py``) deja un resumen sin escribir nada; con el aviso de los destinos de la 031 **sale en él**, antes de crear: una línea en alerta —la del balance, con su
periodo, el déficit acumulado, los destinos llenos y el K máximo— que **no impide crear** y que **no cambia nada de la 022**. Con objetos de mentira para la parte del proyecto (la de verdad, en
``milestone_balance_advance_warning``), aquí:

- (a) el aviso es una línea **en alerta** con el nombre del balance, el periodo y el déficit, en español y en inglés, **sin claves internas** (UI-08);
- (b) **sin destinos, o con un plan que cabe, el resumen es el de antes** (la 022 queda idéntica, tanto el del diálogo como el del informe);
- (c) el diálogo cuenta **un solo aviso** de los destinos (UI-01: la ventana de crear cabe en 1920 × 1001 a 1,5556) y dice cuántos más lleva el informe, que los lleva **todos**;
- (d) lo que no se pudo comprobar se dice con su causa, en alerta, y no es un error;
- (e) la orden **lee los destinos al calcular, por pasos, y solo si se puede crear**: lo que da el dominio pasa tal cual, el cálculo lleva los avisos, Esc cierra la lectura y un fallo del aviso no rompe
  el cálculo de la 022 (RF-022-12).

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import dataclasses
import importlib
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy  # noqa: F401 - el módulo se ejecuta dentro de Blender

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.fake_layout import operator_self

ADVANCES = "geoblender.res_compute_advances"
THIN = chr(0x202F)
FORBIDDEN = ("res.balance", "res.advance", "DMP-", "res_", "_m3", "balplan", "geoblender.")


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _plain(text: str) -> str:
    return text.replace(THIN, " ").replace(chr(0xA0), " ")


class _Steps:
    """Los pasos de mentira del dominio: unos ``Progress`` y el último con el resultado; anota si se cerraron."""

    def __init__(self, progress: Any, items: list[Any]) -> None:
        self._items = iter(items)
        self.closed = False
        self._progress = progress

    def __iter__(self) -> "_Steps":
        return self

    def __next__(self) -> Any:
        return next(self._items)

    def close(self) -> None:
        self.closed = True


class DumpsSummaryTest(unittest.TestCase):
    """RF-031-16: el resumen de «Calcular avances» lleva el aviso de los destinos, sin cambiar nada cuando no hay nada que avisar."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        for name, module in (("panels", "bl.ui.plan_panels"), ("i18n", "core.i18n"), ("commands", "bl.ui.commands"), ("advance_run", "reserves.advance_run"),
                             ("warning", "reserves.balance_advance_warning"), ("model", "reserves.balance_model"), ("messages", "reserves.messages"), ("model_project", "core.project.model"),
                             ("ops_module", "bl.ops.res_plan_advances")):
            setattr(cls, name, _module(module))

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    # --- Lo que se construye ---------------------------------------------------------------------------------------

    def calculation(self, *dumps: Any, **extra: Any) -> Any:
        """Un cálculo de la 022 de mentira que se puede crear y no trae avisos propios, con los ``dumps`` que se den (sin el campo, si no se da ninguno ni ``dumps=...``)."""
        plan = SimpleNamespace(code="pl01", shown="Plan uno", periods=(), fronts=())
        values: dict[str, Any] = dict(prepared=SimpleNamespace(plan=plan, warnings=()), creatable=True, outcome=SimpleNamespace(magnitude="t", dates=(), results=()), areas=None, findings=(),
                                      moments=None)
        if dumps or extra.pop("with_field", False):
            values["dumps"] = tuple(dumps)
        values.update(extra)
        return SimpleNamespace(**values)

    def deficit(self, period: str, value: float, name: str = "Segundo") -> Any:
        return self.model.BalanceFinding("res.balance_deficit", period, values={"period": name, "value": self.messages.Fixed(value, 1), "dumps": "Escombrera norte", "limit": "K máximo 1,0667"})

    def warning_of(self, *findings: Any, name: str = "Plan B", problem: Any = None) -> Any:
        return self.warning.AdvanceBalanceWarning("plan_b", name, tuple(findings), problem)

    def lines(self, calculation: Any, *, all_lines: bool = False) -> list[Any]:
        return list(self.panels.advances_summary(calculation, version="V01", all_lines=all_lines))

    # --- (a) ------------------------------------------------------------------------------------------------------

    def test_a_the_early_warning_is_an_alert_line_with_the_balance_the_period_and_the_deficit(self) -> None:
        """RF-031-16: el resumen lleva el aviso en alerta, con el balance, el periodo y el déficit, **antes de crear** y sin claves internas, en los dos idiomas."""
        calc = self.calculation(self.warning_of(self.deficit("a2", 20000.0)))
        for language in ("es", "en"):
            self.i18n.set_language(language)
            found = [line for line in self.lines(calc) if "Plan B" in line.text]
            self.assertEqual(len(found), 1, language)
            self.assertTrue(found[0].alert, "un aviso: en alerta")
            text = _plain(found[0].text)
            self.assertIn("Segundo", text)
            self.assertIn("20 000,0" if language == "es" else "20,000.0", text)
            self.assertIn("Escombrera norte", text)
            self.assertNotIn("{", text)
            for forbidden in FORBIDDEN:
                self.assertNotIn(forbidden, text)

    def test_a2_the_line_goes_in_the_report_as_a_warning_and_the_summary_still_ends_as_before(self) -> None:
        calc = self.calculation(self.warning_of(self.deficit("a2", 20000.0)))
        report = self.lines(calc, all_lines=True)
        self.assertTrue([line for line in report if "Plan B" in line.text and line.alert])
        self.assertIn("«Crear avances»", report[-1].text, "lo último, lo de siempre")

    # --- (b) ------------------------------------------------------------------------------------------------------

    def test_b_without_dumps_or_with_a_plan_that_fits_the_summary_is_the_one_of_before(self) -> None:
        """Ni destinos ni un balance que cabe cambian una línea: ni en el diálogo ni en el informe (la 022, idéntica); un cálculo anterior sin el campo también."""
        plain = self.calculation()
        for all_lines in (False, True):
            before = self.lines(plain, all_lines=all_lines)
            self.assertEqual(self.lines(self.calculation(with_field=True), all_lines=all_lines), before)
            self.assertEqual(self.lines(self.calculation(self.warning_of(name="Plan B"), self.warning_of(name="Plan C")), all_lines=all_lines), before, "que cabe: no dice nada")

    # --- (c) ------------------------------------------------------------------------------------------------------

    def test_c_the_dialog_counts_one_warning_of_the_dumps_and_the_report_all_of_them(self) -> None:
        """UI-01: la ventana de crear cabe en 1920 × 1001 a 1,5556 con **un** aviso de los destinos; los demás, «… y N avisos más en el informe» (se suman a los de la 022)."""
        calc = self.calculation(self.warning_of(self.deficit("a2", 20000.0), self.deficit("a3", 5000.0, "Tercero"), name="Plan B"),
                                self.warning_of(self.deficit("a2", 1.0), name="Plan C"))
        dialog = self.lines(calc)
        mine = [line for line in dialog if line.alert and ("Plan B" in line.text or "Plan C" in line.text)]
        self.assertEqual(len(mine), 1, "un solo aviso de los destinos en el diálogo")
        self.assertIn("Plan B", mine[0].text, "el primero: el del periodo en que antes no cabe")
        self.assertIn("Segundo", mine[0].text)
        more = [line for line in dialog if "2" in line.text and ("informe" in line.text) and "avisos" in line.text]
        self.assertTrue(more, "dice cuántos más lleva el informe")
        report = self.lines(calc, all_lines=True)
        self.assertEqual(len([line for line in report if line.alert and ("Plan B" in line.text or "Plan C" in line.text)]), 3, "el informe, todos")

    # --- (d) ------------------------------------------------------------------------------------------------------

    def test_d_what_could_not_be_checked_is_said_with_its_cause_and_is_not_an_error(self) -> None:
        cause = self.messages.ResError("res.balance_curve_missing", obj="Balance «Plan B»", field="destino", value="Escombrera norte", balance="Plan B", dump="Escombrera norte")
        calc = self.calculation(self.warning_of(name="Plan B", problem=cause))
        found = [line for line in self.lines(calc) if "Plan B" in line.text]
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].alert)
        self.assertIn("Escombrera norte", found[0].text)
        self.assertNotIn("res.balance_curve_missing", found[0].text)
        self.i18n.set_language("en")
        self.assertIn("could not be checked", [line for line in self.lines(calc) if "Plan B" in line.text][0].text)

    # --- (e) ------------------------------------------------------------------------------------------------------

    def operator(self, **values: Any) -> Any:
        return operator_self(self.commands.registered_class(ADVANCES), **values)

    def real_calculation(self, **changes: Any) -> Any:
        """Un ``AdvanceCalculation`` de verdad (lo que da el dominio) con lo mínimo de mentira: se puede crear."""
        values: dict[str, Any] = dict(prepared=SimpleNamespace(code="pl01", version=SimpleNamespace(uid="uid-v01")), outcome=SimpleNamespace(findings=()), figures=SimpleNamespace(name="cifras"))
        values.update(changes)
        return self.advance_run.AdvanceCalculation(**values)

    def run_steps(self, calculation: Any, found: Any, *, project: Any = "proyecto") -> tuple[list[Any], Any]:
        """Los pasos de ``_with_dumps`` sobre los del dominio (dos pasos y el del resultado) con ``advance_balance_steps`` de mentira que da ``found``; los pasos y lo que se pidió."""
        calls: list[dict[str, Any]] = []
        progress = self.model_project.Progress

        def checking(received: Any, **kwargs: Any) -> Any:
            calls.append({"project": received, **kwargs})
            yield None
            yield None
            return found

        domain = _Steps(progress, [progress("advance_tonnage", 40, 100, "uno"), progress("advance_done", 100, 100, "Avances calculados", result=calculation)])
        with mock.patch.object(self.warning, "advance_balance_steps", checking):
            steps = list(self.commands.registered_class(ADVANCES)._with_dumps(self.operator(), project, domain))
        return steps, (calls, domain)

    def test_e_the_order_reads_the_dumps_when_calculating_by_steps_and_only_if_it_can_be_created(self) -> None:
        calc = self.real_calculation()
        wanted = (self.warning_of(self.deficit("a2", 3.0)),)
        steps, (calls, domain) = self.run_steps(calc, wanted)
        self.assertEqual([item.message for item in steps[:1]], ["uno"], "lo que da el dominio pasa tal cual")
        self.assertGreaterEqual(len(steps), 4, "la lectura de los destinos, por pasos")
        last = steps[-1]
        self.assertEqual((last.done, last.total), (100, 100))
        self.assertEqual(last.result.dumps, wanted)
        self.assertIs(last.result.prepared, calc.prepared)
        self.assertEqual(calls, [{"project": "proyecto", "version": "uid-v01", "code": "pl01", "figures": calc.figures}])
        self.assertTrue(domain.closed, "los pasos del dominio se cierran")
        self.assertTrue(all(item.result is None for item in steps[:-1]))
        for item in dataclasses.fields(calc):
            if item.name != "dumps":
                self.assertIs(getattr(last.result, item.name), getattr(calc, item.name), f"«{item.name}»: el resto del cálculo, tal cual")

    def test_e2_a_calculation_that_cannot_be_created_or_without_project_reads_nothing(self) -> None:
        blocked = self.real_calculation(outcome=None, reason=self.messages.ResError("res.advance_not_creatable", obj="Plan «Plan uno»", field="avances", value="x", plan="Plan uno"))
        steps, (calls, _domain) = self.run_steps(blocked, ())
        self.assertEqual(calls, [])
        self.assertIs(steps[-1].result, blocked)
        steps, (calls, _domain) = self.run_steps(self.real_calculation(), (), project=None)
        self.assertEqual(calls, [])
        self.assertEqual(steps[-1].result.dumps, ())

    def test_e3_closing_the_steps_closes_the_domain_ones(self) -> None:
        """Esc a mitad: se cierran los pasos del dominio (sus temporales se borran, RF-022-29), también cuando está en la lectura de los destinos."""
        progress = self.model_project.Progress
        with tempfile.TemporaryDirectory() as folder:
            temporary = Path(folder) / "gb-adv-excavacion.tif"
            temporary.write_bytes(b"x")
            domain = _Steps(progress, [progress("advance_tonnage", 40, 100, "uno"),
                                       progress("advance_done", 100, 100, "Avances calculados", result=self.real_calculation(temporaries=(temporary,)))])

            def checking(received: Any, **kwargs: Any) -> Any:
                yield None
                return ()

            with mock.patch.object(self.warning, "advance_balance_steps", checking):
                steps = self.commands.registered_class(ADVANCES)._with_dumps(self.operator(), "proyecto", domain)
                next(steps)
                next(steps)  # dentro de la lectura de los destinos, con el cálculo ya hecho
                self.assertTrue(temporary.exists(), "el cálculo está hecho: sus temporales existen")
                steps.close()
            self.assertTrue(domain.closed)
            self.assertFalse(temporary.exists(), "Esc con el cálculo hecho y sin entregar borra sus temporales (RF-022-29)")

    def test_e4_a_failure_of_the_notice_does_not_break_the_calculation_of_the_022(self) -> None:
        """Un fallo al leer los destinos (el proyecto, una consulta) no es un fallo de los avances: el cálculo llega sin avisos y se dice en el registro."""
        calc = self.real_calculation()

        def failing(received: Any, **kwargs: Any) -> Any:
            yield None
            raise self.messages.ResError("res.balance_curve_missing", obj="Balance «x»", field="destino", value="y", balance="x", dump="y")

        progress = self.model_project.Progress
        domain = _Steps(progress, [progress("advance_done", 100, 100, "Avances calculados", result=calc)])
        with mock.patch.object(self.warning, "advance_balance_steps", failing):
            steps = list(self.commands.registered_class(ADVANCES)._with_dumps(self.operator(), "proyecto", domain))
        self.assertEqual(steps[-1].result.dumps, ())
        self.assertEqual(steps[-1].result.prepared, calc.prepared)


if __name__ == "__main__":
    unittest.main()
