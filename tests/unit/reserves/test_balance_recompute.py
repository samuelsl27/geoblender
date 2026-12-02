# SPDX-License-Identifier: GPL-3.0-or-later
"""Recalcular y reproducir el balance de tierras, **sin proyecto** (spec 031, T22; HU-031-2; RF-031-13 y RF-031-14; RF-008-26; RF-009-11; plan 031 §5.4 A12, §5.3.2 y §2.1; P-13; ADR-0035).

Lo que se comprueba sin montar un proyecto (lo que lo monta está en ``milestone_balance_recompute``):

- **Qué deja obsoleto el balance** (RF-031-13): el contrato de lo que lee la operación. Un K, un porcentaje, un ajuste del plan o la prioridad de un destino son **parámetros del balance**; el plan, la cubicación o
  el plan de avances de cada periodo, la columna y **la curva de cada destino por su papel** son sus **entradas** (:func:`~reserves.balance_store.balance_inputs`); la operación de un destino no lee ningún K,
  así que cambiar un K deja obsoleto **solo** el balance. Las funciones de recalcular y reproducir de ``res.balance`` ya no están «sin comportamiento» y comprueban su petición antes de tocar nada.
- **La hipótesis al recalcular** (RF-031-14, A12 (A)): de lo que anotó la operación que se sustituye (:func:`~reserves.balance_store.recorded_values`) y de lo que lee la nueva se arma el aviso
  (:func:`~reserves.balance_store.hypotheses_of`) con el parámetro **por su nombre**, el valor anterior, el nuevo y el efecto (el caso inventado de ``test_balance_guard``: 28.000 m³), en los dos sentidos, y se une a los avisos del
  balance (:func:`~reserves.balance_store.with_hypotheses`): lo primero del resumen, con su motivo y su tipo del historial de la 008 (:class:`~reserves.balance_store.HypothesisChange`).
"""

from __future__ import annotations

import dataclasses
import unittest
from types import SimpleNamespace
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.reserves import test_balance_guard as tg
from tests.unit.reserves import test_balance_terms as bt

balance_store = import_geoblender("reserves.balance_store")
model = import_geoblender("reserves.balance_model")
params_module = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
store = import_geoblender("reserves.store")
recompute = import_geoblender("core.provenance.recompute")
reproduce = import_geoblender("core.versions.reproduce")
res_reproduce = import_geoblender("reserves.reproduce")
design_provenance = import_geoblender("design.provenance")

K_KEY = tg.K_KEY


def closing_case(k: float | None) -> Any:
    """El caso inventado de ``test_balance_guard`` con los periodos en minúsculas (el código de un periodo es parte del ámbito de las cifras: ``[a-z][a-z0-9_]*``)."""
    return dataclasses.replace(tg.closing_case(k), periods=("p1", "p2"))


class RoutingTest(unittest.TestCase):
    """RF-031-13, RF-008-26, RF-009-11: ``res.balance`` se recalcula y se reproduce de verdad: ya no está entre los tipos sin comportamiento y sus funciones miran la petición antes de tocar el proyecto."""

    def test_the_balance_is_no_longer_without_behavior(self) -> None:
        """RF-031-13: ``WITHOUT_BEHAVIOR`` vuelve a quedar vacía (la T22 la vacía) y el tipo sigue en ``RECOMPUTED`` y en ``REPRODUCE``."""
        self.assertEqual(provenance.WITHOUT_BEHAVIOR, ())
        self.assertIn("res.balance", store.RECOMPUTED)
        self.assertIn("res.balance", res_reproduce.REPRODUCE)

    def test_recompute_run_hands_the_balance_to_its_own_function_and_checks_the_request_first(self) -> None:
        """RF-031-13: ``recompute_run`` de ``res.balance`` ya no dice «todavía no»: llega a ``balance_store.recompute_balance``, que pide el código del plan en los ajustes (``ValueError``) **antes de mirar el
        proyecto** (aquí, uno que no se puede tocar); otro tipo o una petición que no lo es, también se rechazan."""
        asked = recompute.RecomputeRequest(SimpleNamespace(), "uid-1", "res.balance", {}, (), (), version="uid-v")  # un proyecto que no se puede tocar
        with self.assertRaises(ValueError) as caught:
            store.recompute_run(asked)
        self.assertIn("code", str(caught.exception))
        with self.assertRaises(ValueError):
            balance_store.recompute_balance(recompute.RecomputeRequest(SimpleNamespace(), "u", "res.volume", {"code": "p"}, (), (), version="uid-v"))
        with self.assertRaises(ValueError):
            balance_store.recompute_balance(recompute.RecomputeRequest(SimpleNamespace(), "u", "res.balance", {"code": "p"}, (), ()))  # sin versión
        with self.assertRaises(TypeError):
            balance_store.recompute_balance("no es una petición")  # type: ignore[arg-type]

    def test_reproducing_the_balance_checks_the_request_and_the_settings(self) -> None:
        """RF-009-11: la función de reproducir ``res.balance`` comprueba la petición (``ValueError`` si es de otro tipo o sus ajustes no llevan el código del plan), sin escribir nada."""
        other = reproduce.ReproduceRequest("res.volume", {}, (), {}, "trabajo", None)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            res_reproduce.REPRODUCE["res.balance"](other)
        mine = reproduce.ReproduceRequest("res.balance", {}, (), {}, "trabajo", None)  # type: ignore[arg-type]
        with self.assertRaises(ValueError) as caught:
            res_reproduce.REPRODUCE["res.balance"](mine)
        self.assertIn("code", str(caught.exception))
        with self.assertRaises(TypeError):
            res_reproduce.REPRODUCE["res.balance"]("no es una petición")  # type: ignore[arg-type]

    def test_the_settings_of_the_balance_give_its_code_and_its_name(self) -> None:
        """Los ajustes de ``res.balance`` (``balance_settings``) llevan el código del plan (inmutable) y su nombre; sin nombre vale el código."""
        settings = balance_store.balance_settings(code="plan_a", name="Plan A", sha256={}, others=(), dumps={})
        self.assertEqual(balance_store.settings_of(settings), ("plan_a", "Plan A"))
        self.assertEqual(balance_store.settings_of({"code": "plan_a"}), ("plan_a", "plan_a"))
        for wrong in ({}, {"code": " "}, {"code": 3}, None):
            with self.assertRaises(ValueError):
                balance_store.settings_of(wrong)  # type: ignore[arg-type]


class CascadeContractTest(unittest.TestCase):
    """RF-031-13, RF-015-16, RF-008-26: lo que lee ``res.balance`` —y, por tanto, lo que lo deja obsoleto— frente a lo que lee la operación de un destino."""

    def case(self) -> Any:
        """La columna del caso 031-03 (dos unidades estériles y un útil), el plan con dos destinos y los datos que consumiría."""
        column = bt.case_column(dd.ce031_03())
        plan = model.BalancePlan("plan_a", "Plan A", (model.Period("p1", "P1", "Cubicación 1"),), (model.Opening("p1", "DMP-001"), model.Opening("p1", "DMP-002")),
                                 (model.Adjustment("p1", 5000.0, None),))
        return column, plan

    def test_a_k_a_percentage_an_adjustment_or_a_priority_is_a_parameter_of_the_balance(self) -> None:
        """RF-031-13: los parámetros que lee el balance son los K y porcentajes de lo estéril, los ajustes declarados (también el sin valor) y la prioridad de cada destino abierto; **ninguna densidad**."""
        column, plan = self.case()
        keys = balance_store.balance_params(column, plan)
        for key in balance_store.balance_k_params(column):
            self.assertIn(key, keys)
            self.assertTrue(key.startswith("res.unit."))
        self.assertIn(params_module.balance_key("plan_a", "p1", "surplus_m3"), keys)
        self.assertIn(params_module.balance_key("plan_a", "p1", "reexcavation_m3"), keys)
        self.assertEqual([key for key in keys if key.endswith(".priority")], [balance_store.dump_priority_key("DMP-001"), balance_store.dump_priority_key("DMP-002")])
        self.assertFalse([key for key in keys if key.endswith(".density")])

    def test_a_k_is_not_a_parameter_of_any_dump_so_changing_it_leaves_only_the_balance_stale(self) -> None:
        """RF-031-13: la operación de un destino lee sus parámetros ``des.dump.{e}.*`` (``design.dump_store.dump_params``) y **ninguno es un K ni un porcentaje**; el balance los lee: la causa de un cambio de K
        llega solo al balance. La prioridad sí es de los dos (la del destino, que el balance lee de sus parámetros)."""
        column, plan = self.case()
        dump_store = import_geoblender("design.dump_store")
        dump_model = import_geoblender("design.dump_model")
        guard = import_geoblender("reserves.balance_guard")
        spec = dump_model.DumpSpec("DMP-001", "Escombrera", "exterior", "perimetros", 1, "expl", 0.0, "capacity", "exact")
        read_by_dump = dump_store.dump_params("DMP-001", spec)
        self.assertTrue(read_by_dump and any(key.startswith("des.dump.dmp_001.") for key in read_by_dump))
        self.assertFalse([key for key in read_by_dump if guard.is_hypothesis_key(key) or key.endswith(".density")], "un destino no lee ningún K, porcentaje ni densidad")
        read_by_balance = set(balance_store.balance_params(column, plan))
        k_keys = set(balance_store.balance_k_params(column))
        self.assertTrue(k_keys and k_keys <= read_by_balance)
        self.assertFalse(k_keys & set(read_by_dump))
        self.assertIn(balance_store.dump_priority_key("DMP-001"), read_by_dump)
        self.assertIn(balance_store.dump_priority_key("DMP-001"), read_by_balance)

    def test_the_balance_reads_the_curve_of_each_dump_by_its_role_and_the_plan_the_sources_and_the_column(self) -> None:
        """RF-031-13: las entradas del balance son las tablas del plan, la cubicación o el plan de avances de cada periodo, **la curva de cada destino con el papel ``dump_capacity``** y la columna; los destinos
        no entran por su operación sino por su dato: cambiar la curva (la capacidad) deja obsoleto el balance y, si no cambia de contenido, no."""
        plan_tables = tuple(provenance_use(name, role) for name, role in (("res_balplan", "balplan"), ("res_balplan_period", "balplan_periods")))
        found = balance_store.balance_inputs(plan_tables=plan_tables, volumes={balance_store.balance_volumes_role("units", "Cubicación 1"): "res_vol_cubicacion_1"},
                                             curves=("des_dcc_dmp_001", "des_dcc_dmp_002"), fills={})
        roles = [(use.item, use.role) for use in found]
        self.assertEqual([item for item, role in roles if role == design_provenance.DUMP_CAPACITY_ROLE], ["des_dcc_dmp_001", "des_dcc_dmp_002"])
        self.assertIn(("res_vol_cubicacion_1", "volumes_cubicacion_1"), roles)
        self.assertEqual(roles[-1], (provenance.MATERIALS, provenance.MATERIALS_ROLE))
        self.assertTrue(all(use.item.startswith(("res_", "des_dcc_")) for use in found), "ninguna operación de un destino es una entrada: lo es su dato")


def provenance_use(name: str, role: str) -> Any:
    return import_geoblender("core.provenance.operations").Use(name, role)


class RecordedTest(unittest.TestCase):
    """RF-031-14 (A): lo que anotó la operación que se sustituye."""

    def test_only_the_numeric_k_and_percentages_are_kept(self) -> None:
        """De las filas de ``gb_operation_param`` de la operación anterior (clave y valor en JSON) quedan los K y porcentajes con número; una densidad, un ajuste, un valor vacío o que no es un número, no."""
        rows = [(K_KEY, "1.40"), (params_module.swell_key("u2"), "1.35"), (params_module.percent_key("c1", "arcilla"), "60.0"), (params_module.density_key("u1"), "2.5"),
                (params_module.balance_key("plan_a", "ene", "surplus_m3"), "5000.0"), (params_module.swell_key("u3"), None), (params_module.swell_key("u4"), '"mucho"'),
                (params_module.swell_key("u5"), "true")]
        found = balance_store.recorded_values(rows)
        self.assertEqual(found, {K_KEY: 1.40, params_module.swell_key("u2"): 1.35, params_module.percent_key("c1", "arcilla"): 60.0})


class HypothesisTest(unittest.TestCase):
    """RF-031-14: lo que dice el balance al recalcular cuando un K lo cierra o lo abre (el caso inventado)."""

    def test_a_k_that_closes_the_balance_says_its_name_the_old_value_the_new_one_and_the_effect(self) -> None:
        """RF-031-14: la operación anterior se calculó con K = 1,40 (sobraban 28.000 m³) y la nueva con 1,10 (caben): un hallazgo con el parámetro por su nombre, 1,40, 1,10 y 28.000 m³ (el cálculo a mano)."""
        job = tg.job_of(closing_case(1.10))
        found = balance_store.hypotheses_of(job, {K_KEY: 1.40})
        self.assertEqual(len(found), 1)
        item = found[0]
        self.assertEqual((item.direction, item.key, item.previous, item.new), ("closed", K_KEY, 1.40, 1.10))
        tg.close(self, item.effect_m3, tg.hand_deficit(closing_case(1.40)) - tg.hand_deficit(closing_case(1.10)))
        tg.close(self, item.effect_m3, 28000.0)
        self.assertEqual(item.parameter, "Esponjado (K) de «u1»")

    def test_the_other_way_round_it_opens_the_balance(self) -> None:
        """RF-031-14 «o al revés»: de 1,10 a 1,40 el balance pasa de cierre a déficit; el efecto es −28.000."""
        found = balance_store.hypotheses_of(tg.job_of(closing_case(1.40)), {K_KEY: 1.10})
        self.assertEqual([(item.direction, item.previous, item.new) for item in found], [("opened", 1.10, 1.40)])
        tg.close(self, found[0].effect_m3, -28000.0)

    def test_what_does_not_cross_zero_or_did_not_change_says_nothing(self) -> None:
        """RF-031-14: sin cambio, sin cruzar el 0 (sigue el déficit o sigue cabiendo) o sin valor anterior de un K (la operación anterior no lo leyó), ningún aviso."""
        self.assertEqual(balance_store.hypotheses_of(tg.job_of(closing_case(1.10)), {K_KEY: 1.10}), ())
        self.assertEqual(balance_store.hypotheses_of(tg.job_of(closing_case(1.55)), {K_KEY: 1.40}), ())
        self.assertEqual(balance_store.hypotheses_of(tg.job_of(closing_case(1.10)), {K_KEY: 1.15}), ())
        self.assertEqual(balance_store.hypotheses_of(tg.job_of(closing_case(1.10)), {}), ())

    def test_the_inputs_do_not_change(self) -> None:
        """Ninguna entrada se modifica: el trabajo y lo anotado quedan como estaban (y dos veces da lo mismo)."""
        job = tg.job_of(closing_case(1.10))
        before = dict(job.params)
        recorded = {K_KEY: 1.40}
        first = balance_store.hypotheses_of(job, recorded)
        self.assertEqual((dict(job.params), recorded), (before, {K_KEY: 1.40}))
        self.assertEqual(first, balance_store.hypotheses_of(job, recorded))


class OutcomeTest(unittest.TestCase):
    """RF-031-14 (A): la hipótesis se une a los avisos del balance y va en el resumen, con su motivo y su tipo."""

    def outcome(self, k: float) -> Any:
        return balance_store.calculate(tg.job_of(closing_case(k)))

    def change(self, k_before: float, k_after: float, reason: str | None = "Se adopta el K del ensayo") -> Any:
        (finding,) = balance_store.hypotheses_of(tg.job_of(closing_case(k_after)), {K_KEY: k_before})
        return balance_store.HypothesisChange(finding, "ADOPTADO", reason, "ana@pc")

    def test_the_finding_goes_first_in_the_summary_with_the_reason_and_the_kind_of_the_change(self) -> None:
        """RF-031-14: ``with_hypotheses`` pone **primero** entre los avisos ``res.balance_closed_by_hypothesis`` y el resumen lo dice en los dos idiomas —el parámetro por su nombre, los dos valores, el efecto, el
        motivo del cambio y su tipo—, sin claves internas ni marcadores."""
        outcome = self.outcome(1.10)
        change = self.change(1.40, 1.10)
        found = balance_store.with_hypotheses(outcome, (change,))
        self.assertEqual(found.findings[0].code, "res.balance_closed_by_hypothesis")
        self.assertEqual(found.findings[1:], outcome.findings)
        self.assertEqual((found.rows, found.figures), (outcome.rows, outcome.figures), "la tabla y las cifras no cambian: es un aviso")
        es, en = found.summary("es"), found.summary("en")
        for needed in ("hipótesis", "Esponjado (K) de «u1»", "1,40", "1,10", tg.AMOUNT_ES, "Se adopta el K del ensayo", "ADOPTADO", "ana@pc"):
            self.assertIn(needed, es)
        for needed in ("hypothesis", "Swell (K) of «u1»", "1.40", "1.10", tg.AMOUNT_EN, "Se adopta el K del ensayo", "ADOPTADO"):
            self.assertIn(needed, en)
        for text in (es, en):
            self.assertNotIn("res.unit", text)
            self.assertNotIn("{", text)
            self.assertNotIn("?", text)

    def test_the_opening_is_warned_too_and_without_changes_nothing_changes(self) -> None:
        """RF-031-14: abrir un déficit lo avisa igual (``res.balance_opened_by_hypothesis``); sin cambios, ``with_hypotheses`` devuelve **el mismo** resultado."""
        outcome = self.outcome(1.40)
        found = balance_store.with_hypotheses(outcome, (self.change(1.10, 1.40),))
        self.assertEqual(found.findings[0].code, "res.balance_opened_by_hypothesis")
        self.assertIs(balance_store.with_hypotheses(outcome, ()), outcome)

    def test_a_change_without_a_reason_in_the_history_says_so_in_the_summary(self) -> None:
        """Un valor que se confirmó sin motivo (el historial de la 008 lo admite solo al confirmar) se dice «sin motivo anotado»: nunca se inventa."""
        outcome = self.outcome(1.10)
        change = self.change(1.40, 1.10, None)
        found = balance_store.with_hypotheses(outcome, (change,))
        self.assertIn("sin motivo anotado", found.summary("es"))
        self.assertIn("no reason recorded", found.summary("en"))


if __name__ == "__main__":
    unittest.main()
