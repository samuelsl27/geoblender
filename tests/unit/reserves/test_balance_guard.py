# SPDX-License-Identifier: GPL-3.0-or-later
"""La hipótesis que cierra el balance (spec 031, T16; HU-031-2; RF-031-14; plan 031 §5.4 A12, P-13, H-22; ADR-0035; principio 2).

``reserves.balance_guard.closing_effect`` mira dos balances (lo que cada uno leyó: un ``BalanceJob``) y los valores de la 011 (K y porcentajes) con que se calculó cada uno: **si el déficit total pasa de
> 0 a 0 (o al revés) y algún K o porcentaje que el balance consumió cambió**, da un ``HypothesisFinding`` por cada parámetro con **su nombre, el valor anterior, el nuevo y el efecto en m³** (la diferencia
de lo que no cabe al evaluar la colocación de A9 con el valor viejo y con el nuevo); un cambio que no cierra ni abre no avisa. ``require_reason`` es la otra mitad de RF-031-14: **el cambio no se registra
sin un motivo**. Las cuentas son a mano con un caso inventado (280.000 m³ de capacidad, 220.000 m³ in situ: con K = 1,40 sobran 28.000 m³; con K = 1,10 caben con 38.000 de holgura) y con
``tests.support.dump_data.hand_place``.

- un K que pasa de 1,40 a 1,10 **cierra** el balance (déficit 28.000 → 0): el hallazgo con el parámetro por su nombre, 1,40, 1,10 y 28.000 m³; de 1,10 a 1,40 lo **abre** (-28.000);
- lo que no cierra ni abre (sigue habiendo déficit, sigue cabiendo, nada cambia) no avisa; el K que justo cabe cuenta como cierre;
- un porcentaje de la 011 que baja el estéril de una compuesta cierra el balance, y el aviso nombra el componente; un parámetro que el balance no consume no avisa;
- ``require_reason``: sin motivo (o en blanco) un cambio que cierra o abre el balance **se rechaza** con el parámetro, el valor anterior, el nuevo y el efecto, y con motivo pasa;
- 40 casos aleatorios: el cierre o la apertura que dice ``closing_effect`` es el de ``hand_place``; mismas entradas, mismos bits; ninguna entrada cambia.
"""

from __future__ import annotations

import dataclasses
import math
import re
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.reserves import test_balance_place as bp
from tests.unit.reserves import test_balance_terms as bt

guard = import_geoblender("reserves.balance_guard")
model = import_geoblender("reserves.balance_model")
messages = import_geoblender("reserves.messages")
params_module = import_geoblender("reserves.params")
core_params = import_geoblender("core.params")

REL = 1e-9
AMOUNT_ES = messages.Fixed(28000.0, 1).shown("es")
AMOUNT_EN = messages.Fixed(28000.0, 1).shown("en")
K_KEY = params_module.swell_key("u1")


def close(test: unittest.TestCase, found: float, expected: float, rel: float = REL) -> None:
    test.assertLessEqual(abs(found - expected), rel * max(abs(expected), 1.0), f"{found!r} no es {expected!r}")


def closing_case(k: float | None) -> Any:
    """Una unidad estéril (220.000 m³ in situ en dos periodos) y un destino de 280.000 m³ abierto en los dos: con K = 1,40 hay 308.000 esponjados (sobran 28.000) y con K = 1,10, 242.000 (caben)."""
    zeros = (0.0, 0.0)
    return dd.BalanceCase(("P1", "P2"), (dd.SterileUnit("u1", (120000.0, 100000.0), k),), (dd.Destination("D1", 1, (280000.0, 280000.0), 0, 1),), zeros, zeros, zeros)


def job_of(case: Any, params: dict[str, Any] | None = None) -> Any:
    """Lo que lee el cálculo de un caso de ``dump_data``: el plan (periodos, aperturas y ajustes), los volúmenes, la columna, los K, lo que colocan las demás entidades y la capacidad de cada destino."""
    inputs = bt.case_inputs(case)
    plan = model.BalancePlan("plan_a", "Plan A", tuple(model.Period(name, name) for name in case.periods), tuple(bp.openings_of(case)), tuple(inputs["adjustments"]))
    return model.BalanceJob(plan, tuple(inputs["volumes"]), inputs["column"], inputs["params"] if params is None else params, {}, tuple(bt.others_of(case)), tuple(bp.capacities_of(case)))


def hand_deficit(case: Any) -> float:
    """El déficit total a mano: el arrastre al final del último periodo de ``hand_place``."""
    return dd.hand_place(case).periods[-1].carry_m3


def scaled(case: Any, factor: float) -> Any:
    """El caso con el K de cada unidad no suelta multiplicado por ``factor``."""
    return dataclasses.replace(case, units=tuple(u if u.loose or u.swell is None else dataclasses.replace(u, swell=u.swell * factor) for u in case.units))


class ClosingTest(unittest.TestCase):
    """RF-031-14: un K que cambia y hace pasar el balance de déficit a cierre (o al revés) se avisa con el valor anterior, el nuevo y el efecto."""

    def test_a_k_that_closes_the_balance_says_the_parameter_the_old_value_the_new_one_and_the_effect(self) -> None:
        """El caso inventado: K de 1,40 a 1,10. Con 1,40 sobran 308.000 − 200.000 = 28.000 m³; con 1,10 caben (242.000). El efecto es lo que deja de sobrar, contra el cálculo a mano."""
        found = guard.closing_effect(job_of(closing_case(1.40)), job_of(closing_case(1.10)))
        self.assertEqual(len(found), 1)
        item = found[0]
        self.assertIsInstance(item, model.HypothesisFinding)
        self.assertEqual((item.direction, item.key, item.previous, item.new), ("closed", K_KEY, 1.40, 1.10))
        self.assertEqual(item.parameter, "Esponjado (K) de «u1»")
        expected = hand_deficit(closing_case(1.40)) - hand_deficit(closing_case(1.10))
        close(self, expected, 28000.0)
        close(self, item.effect_m3, expected)

    def test_its_finding_is_the_warning_of_the_catalog_in_both_languages_without_internal_keys(self) -> None:
        """El hallazgo es ``res.balance_closed_by_hypothesis``: el parámetro **por su nombre** (nunca su clave), 1,40, 1,10 y los 28.000 m³ en español y en inglés."""
        item = guard.closing_effect(job_of(closing_case(1.40)), job_of(closing_case(1.10)))[0]
        finding = item.finding()
        self.assertEqual((finding.code, finding.severity), ("res.balance_closed_by_hypothesis", "warning"))
        es, en = finding.text("es"), finding.text("en")
        for needed in ("hipótesis", "Esponjado (K) de «u1»", "1,40", "1,10", AMOUNT_ES, "m³", "de déficit a cierre"):
            self.assertIn(needed, es)
        for needed in ("hypothesis", "Swell (K) of «u1»", "1.40", "1.10", AMOUNT_EN, "from deficit to closed"):
            self.assertIn(needed, en)
        for text in (es, en):
            self.assertNotIn("res.unit", text)
            self.assertNotIn("?", text)
            self.assertNotIn("{", text)

    def test_a_k_that_opens_a_deficit_is_the_other_way_round(self) -> None:
        """RF-031-14 «o al revés»: de 1,10 a 1,40 el balance pasa de cierre a déficit; el efecto es el mismo con el signo cambiado (−28.000) y el catálogo lo dice."""
        found = guard.closing_effect(job_of(closing_case(1.10)), job_of(closing_case(1.40)))
        self.assertEqual(len(found), 1)
        item = found[0]
        self.assertEqual((item.direction, item.previous, item.new), ("opened", 1.10, 1.40))
        close(self, item.effect_m3, -28000.0)
        finding = item.finding()
        self.assertEqual((finding.code, finding.severity), ("res.balance_opened_by_hypothesis", "warning"))
        close(self, finding.value, -28000.0)
        es, en = finding.text("es"), finding.text("en")
        for needed in ("hipótesis", "Esponjado (K) de «u1»", "1,10", "1,40", AMOUNT_ES, "de cierre a déficit"):
            self.assertIn(needed, es)
        self.assertNotIn("-" + AMOUNT_ES, es)
        for needed in ("hypothesis", "Swell (K) of «u1»", "from closed to deficit"):
            self.assertIn(needed, en)

    def test_before_accepting_a_change_the_dialog_gives_the_same_finding(self) -> None:
        """(B) de A12: con el balance vigente y los valores que propondría el diálogo (``params_before`` y ``params_after``) el aviso es el mismo que al recalcular."""
        job = job_of(closing_case(1.40))
        proposed = {**job.params, K_KEY: 1.10}
        by_dialog = guard.closing_effect(job, job, job.params, proposed)
        self.assertEqual(by_dialog, guard.closing_effect(job_of(closing_case(1.40)), job_of(closing_case(1.10))))
        self.assertEqual(len(by_dialog), 1)
        self.assertEqual(guard.closing_effect(job, job, job.params, dict(job.params)), ())

    def test_what_does_not_close_or_open_the_balance_is_not_warned(self) -> None:
        """Sigue habiendo déficit (1,40 a 1,55), sigue cabiendo (1,10 a 1,15), no cambia nada o cambia solo un parámetro que nadie consume: ningún aviso."""
        cases = ((1.40, 1.55), (1.55, 1.40), (1.10, 1.15), (1.15, 1.15))
        for before, after in cases:
            with self.subTest(before=before, after=after):
                self.assertEqual(guard.closing_effect(job_of(closing_case(before)), job_of(closing_case(after))), ())

    def test_the_k_that_fits_exactly_closes_it(self) -> None:
        """K = 280.000/220.000: cabe justo (el arrastre es 0 a ≤ 10⁻⁹ m³) y cuenta como cierre; con 10⁻⁶ más ya no."""
        exact = 280000.0 / 220000.0
        found = guard.closing_effect(job_of(closing_case(1.40)), job_of(closing_case(exact)))
        self.assertEqual([item.direction for item in found], ["closed"])
        self.assertEqual(guard.closing_effect(job_of(closing_case(1.40)), job_of(closing_case(exact + 1e-6))), ())
        rounded_up = math.nextafter(exact, 2.0)  # el redondeo de la suma deja ~10⁻¹¹ m³ de arrastre: sigue siendo «cabe»
        self.assertGreater(hand_deficit(closing_case(rounded_up)), 0.0)
        self.assertEqual([item.direction for item in guard.closing_effect(job_of(closing_case(1.40)), job_of(closing_case(rounded_up)))], ["closed"])

    def test_the_effect_is_the_difference_of_the_placement_with_the_old_value_and_with_the_new_one(self) -> None:
        """El efecto es ``déficit(valor viejo) − déficit(valor nuevo)`` de la colocación de A9 (con lo demás igual): con otra entidad que coloca 5.000, un excedente de 3.000 y un destino que se cierra."""
        zeros = (0.0, 0.0)
        case = dd.BalanceCase(("P1", "P2"), (dd.SterileUnit("u1", (100000.0, 80000.0), 1.40),),
                              (dd.Destination("D1", 1, (120000.0, 120000.0), 0, 0), dd.Destination("D2", 2, (90000.0, 90000.0), 0, 1)), (3000.0, 0.0), zeros, (0.0, 5000.0))
        before, after = case, dataclasses.replace(case, units=(dd.SterileUnit("u1", (100000.0, 80000.0), 1.10),))
        found = guard.closing_effect(job_of(before), job_of(after))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].direction, "closed")
        close(self, found[0].effect_m3, hand_deficit(before) - hand_deficit(after))
        self.assertGreater(hand_deficit(before), 1000.0)
        self.assertEqual(hand_deficit(after), 0.0)

    def test_each_changed_k_is_a_finding_of_its_own_with_its_own_effect(self) -> None:
        """CE-031-03 con los dos K a la baja: u1 de 1,35 a 1,20 y u2 de 1,50 a 1,35. Un hallazgo por cada K, con su efecto (el de volver a su valor viejo con el otro ya nuevo), contra ``hand_place``."""
        base = dd.ce031_03()
        shrunk = dataclasses.replace(base, destinations=(dd.Destination("D1", 1, (170000.0, 170000.0), 0, 1), dd.Destination("D2", 2, (180000.0, 180000.0), 0, 1)))
        old = dataclasses.replace(shrunk, units=(dd.SterileUnit("u1", (100000.0, 80000.0), 1.35), dd.SterileUnit("u2", (50000.0, 40000.0), 1.50)))
        new = dataclasses.replace(shrunk, units=(dd.SterileUnit("u1", (100000.0, 80000.0), 1.20), dd.SterileUnit("u2", (50000.0, 40000.0), 1.35)))
        self.assertGreater(hand_deficit(old), 0.0)
        self.assertEqual(hand_deficit(new), 0.0)
        found = guard.closing_effect(job_of(old), job_of(new))
        self.assertEqual([item.key for item in found], [params_module.swell_key("u1"), params_module.swell_key("u2")])
        self.assertEqual([item.parameter for item in found], ["Esponjado (K) de «u1»", "Esponjado (K) de «u2»"])
        only_u1 = dataclasses.replace(new, units=(dd.SterileUnit("u1", (100000.0, 80000.0), 1.35), new.units[1]))
        only_u2 = dataclasses.replace(new, units=(new.units[0], dd.SterileUnit("u2", (50000.0, 40000.0), 1.50)))
        close(self, found[0].effect_m3, hand_deficit(only_u1) - hand_deficit(new))
        close(self, found[1].effect_m3, hand_deficit(only_u2) - hand_deficit(new))
        self.assertTrue(all(item.direction == "closed" for item in found))

    def test_a_change_that_leaves_the_other_k_alone_names_only_the_one_that_moved(self) -> None:
        """Solo cambia el K de u2: el hallazgo es el de u2; el de u1, igual, no se nombra."""
        base = dd.ce031_03()
        shrunk = dataclasses.replace(base, destinations=(dd.Destination("D1", 1, (170000.0, 170000.0), 0, 1), dd.Destination("D2", 2, (180000.0, 180000.0), 0, 1)))
        old = dataclasses.replace(shrunk, units=(dd.SterileUnit("u1", (100000.0, 80000.0), 1.10), dd.SterileUnit("u2", (50000.0, 40000.0), 2.00)))
        new = dataclasses.replace(shrunk, units=(dd.SterileUnit("u1", (100000.0, 80000.0), 1.10), dd.SterileUnit("u2", (50000.0, 40000.0), 1.35)))
        found = guard.closing_effect(job_of(old), job_of(new))
        self.assertEqual([item.key for item in found], [params_module.swell_key("u2")])

    def test_a_parameter_the_balance_does_not_consume_is_not_a_hypothesis(self) -> None:
        """Una densidad, el K de una unidad sin volumen en el balance o un valor que no es un K ni un porcentaje de la 011 cambian y el balance sigue igual: ni cierra ni avisa; con un cierre por el K, solo el K."""
        job = job_of(closing_case(1.40))
        noisy_before = {**job.params, params_module.density_key("u1"): 2.5, params_module.swell_key("u9"): 1.1, "res.stages_tolerance_pct": 1.0}
        noisy_after = {**job.params, params_module.density_key("u1"): 2.7, params_module.swell_key("u9"): 1.9, "res.stages_tolerance_pct": 5.0}
        self.assertEqual(guard.closing_effect(job, job, noisy_before, noisy_after), ())
        found = guard.closing_effect(job, job, noisy_before, {**noisy_after, K_KEY: 1.10})
        self.assertEqual([item.key for item in found], [K_KEY])

    def test_resolved_parameters_of_the_011_are_read_by_their_value(self) -> None:
        """Los valores de la 008 llegan como ``ResolvedParam`` (los que anota una operación): el guardián lee su valor; un número y un ``ResolvedParam`` iguales no son un cambio."""
        def resolved(value: float) -> Any:
            return core_params.ResolvedParam(parameter_uid="p", key=K_KEY, scope="version", scope_uid="", rev=1, value=value, value_json=str(value), unit="-", kind="HIPÓTESIS", unconfirmed=False,
                                             value_sha256="0" * 64)

        job = job_of(closing_case(1.40))
        found = guard.closing_effect(job, job, {K_KEY: resolved(1.40)}, {K_KEY: resolved(1.10)})
        self.assertEqual([(item.previous, item.new, item.direction) for item in found], [(1.40, 1.10, "closed")])
        self.assertEqual(guard.closing_effect(job, job, {K_KEY: resolved(1.40)}, {K_KEY: 1.40}), ())

    def test_without_a_k_there_is_nothing_to_compare(self) -> None:
        """Si a un lado le falta el K de una unidad con volumen, el balance no tiene esponjado ni déficit que comparar (RF-031-10): no se supone nada y no se avisa."""
        job = job_of(closing_case(1.40))
        self.assertEqual(guard.closing_effect(job, job, {}, {K_KEY: 1.10}), ())
        self.assertEqual(guard.closing_effect(job, job, {K_KEY: 1.40}, {}), ())
        self.assertEqual(guard.closing_effect(job, job, {K_KEY: None}, {K_KEY: 1.10}), ())

    def test_a_plan_without_periods_has_nothing_to_compare(self) -> None:
        job = job_of(closing_case(1.40))
        empty = dataclasses.replace(job, plan=dataclasses.replace(job.plan, periods=(), openings=(), adjustments=()), volumes=())
        self.assertEqual(guard.closing_effect(empty, empty, {K_KEY: 1.40}, {K_KEY: 1.10}), ())

    def test_the_inputs_do_not_change_and_the_same_inputs_give_the_same_result(self) -> None:
        job_a, job_b = job_of(closing_case(1.40)), job_of(closing_case(1.10))
        snapshot = (repr(job_a), repr(job_b), dict(job_a.params), dict(job_b.params))
        first = guard.closing_effect(job_a, job_b)
        second = guard.closing_effect(job_a, job_b)
        self.assertEqual(first, second)
        self.assertEqual(repr(first), repr(second))
        self.assertEqual((repr(job_a), repr(job_b), dict(job_a.params), dict(job_b.params)), snapshot)

    def test_the_wrong_types_are_a_program_error(self) -> None:
        job = job_of(closing_case(1.40))
        for args in (("x", job), (job, None), (job, job, [1], {}), (job, job, {}, "x")):
            with self.subTest(args=args), self.assertRaises(TypeError):
                guard.closing_effect(*args)


class PercentTest(unittest.TestCase):
    """RF-031-14: un porcentaje de la 011 que cambia el estéril de una compuesta también es una hipótesis."""

    def jobs(self, before: float, after: float) -> tuple[Any, Any]:
        """100.000 m³ por periodo de la compuesta «Capa útil» (caliza útil y arcilla estéril, K = 1,25) y un destino de 120.000 m³: con el 40 % de arcilla, 80.000 in situ = 100.000 esponjados caben; con
        el 60 %, 120.000 in situ = 150.000 esponjados: sobran 30.000."""
        column = bt.make_column()

        def job(clay: float) -> Any:
            found = bt.plain_params(**{params_module.percent_key("capa", "caliza"): 100.0 - clay, params_module.percent_key("capa", "arcilla"): clay, params_module.swell_key("capa", "arcilla"): 1.25})
            plan = model.BalancePlan("plan_a", "Plan A", (model.Period("P1", "P1"), model.Period("P2", "P2")), (model.Opening("P1", "DMP-001"), model.Opening("P2", "DMP-001")))
            volumes = (model.PeriodVolumes("P1", {"capa": 100000.0}), model.PeriodVolumes("P2", {"capa": 100000.0}))
            return model.BalanceJob(plan, volumes, column, found, {}, (), (model.DumpCapacity("DMP-001", "D1", 1, capacity_m3=120000.0),))

        return job(before), job(after)

    def test_a_percentage_that_closes_the_balance_names_the_component_and_the_effect(self) -> None:
        """La arcilla baja del 60 al 40 % (y la caliza sube del 40 al 60): sobraban 30.000 m³ y ya caben; el aviso nombra el componente de la unidad, sin clave y con el efecto a mano."""
        previous, current = self.jobs(60.0, 40.0)
        found = guard.closing_effect(previous, current)
        self.assertEqual([item.key for item in found], [params_module.percent_key("capa", "arcilla")])
        item = found[0]
        self.assertEqual((item.direction, item.previous, item.new), ("closed", 60.0, 40.0))
        close(self, item.effect_m3, 2 * 100000.0 * 0.6 * 1.25 - 120000.0)
        self.assertEqual(item.parameter, "Porcentaje de «Capa útil ▸ Arcilla»")
        text = item.finding().text("en")
        self.assertIn("Share of «Capa útil ▸ Arcilla»", text)
        self.assertNotIn("res.unit", text)
        self.assertEqual(item.finding().text("es").count("Porcentaje"), 1)

    def test_a_percentage_that_opens_it_is_the_other_way_round(self) -> None:
        previous, current = self.jobs(40.0, 60.0)
        found = guard.closing_effect(previous, current)
        self.assertEqual([(item.direction, item.key) for item in found], [("opened", params_module.percent_key("capa", "arcilla"))])
        close(self, found[0].effect_m3, -(2 * 100000.0 * 0.6 * 1.25 - 120000.0))

    def test_a_percentage_that_does_not_move_the_balance_across_zero_is_not_warned(self) -> None:
        previous, current = self.jobs(60.0, 55.0)
        self.assertEqual(guard.closing_effect(previous, current), ())


class NamesTest(unittest.TestCase):
    """UI-08: el parámetro de una hipótesis se nombra por la unidad y el componente de la columna, nunca por su clave."""

    def test_the_names_of_the_k_and_the_percentages(self) -> None:
        column = bt.make_column()
        cases = (
            (params_module.swell_key("u1"), "Esponjado (K) de «Estéril 1»", "Swell (K) of «Estéril 1»"),
            (params_module.swell_key("capa", "arcilla"), "Esponjado (K) de «Capa útil ▸ Arcilla»", "Swell (K) of «Capa útil ▸ Arcilla»"),
            (params_module.percent_key("capa", "arcilla"), "Porcentaje de «Capa útil ▸ Arcilla»", "Share of «Capa útil ▸ Arcilla»"),
            (params_module.swell_key("fuera"), "Esponjado (K) de «fuera»", "Swell (K) of «fuera»"),
        )
        for key, spanish, english in cases:
            with self.subTest(key=key):
                name = guard.parameter_name(key, column)
                self.assertEqual((str(name), name.shown("en")), (spanish, english))

    def test_what_is_not_a_hypothesis_of_the_011_has_no_name(self) -> None:
        column = bt.make_column()
        for key in (params_module.density_key("u1"), "res.stages_tolerance_pct", "res.balance.plan_a.adj.p1.surplus_m3", "nada"):
            with self.subTest(key=key):
                self.assertFalse(guard.is_hypothesis_key(key))
                with self.assertRaises(ValueError):
                    guard.parameter_name(key, column)
        for key in (params_module.swell_key("u1"), params_module.swell_key("capa", "arcilla"), params_module.percent_key("capa", "caliza")):
            self.assertTrue(guard.is_hypothesis_key(key))


class ReasonTest(unittest.TestCase):
    """RF-031-14: el cambio que cierra (o abre) el balance NO se registra sin un motivo (principio 2)."""

    def setUp(self) -> None:
        self.found = guard.closing_effect(job_of(closing_case(1.40)), job_of(closing_case(1.10)))

    def test_without_a_reason_the_change_is_refused_with_the_value_the_new_one_and_the_effect(self) -> None:
        """Sin motivo, en blanco o ``None``: ``res.balance_hypothesis_no_reason`` con el parámetro, el valor anterior, el nuevo y el efecto, y dice qué hacer."""
        for reason in (None, "", "   ", "\n\t"):
            with self.subTest(reason=reason), self.assertRaises(messages.ResError) as raised:
                guard.require_reason(self.found, reason)
            error = raised.exception
            self.assertEqual(error.code, "res.balance_hypothesis_no_reason")
            for needed in ("Esponjado (K) de «u1»", "1,40", "1,10", AMOUNT_ES, "motivo", "no se cambia nada"):
                self.assertIn(needed, error.text)
            en = error.text_in("en")
            for needed in ("Swell (K) of «u1»", "1.40", "1.10", AMOUNT_EN, "reason", "nothing is changed"):
                self.assertIn(needed, en)
            self.assertNotIn("res.unit", error.text)

    def test_with_a_reason_it_passes_and_what_does_not_close_needs_none(self) -> None:
        self.assertIsNone(guard.require_reason(self.found, "Ensayo de esponjamiento de septiembre"))
        self.assertIsNone(guard.require_reason((), None))
        self.assertIsNone(guard.require_reason((), ""))

    def test_an_opening_hypothesis_needs_a_reason_too(self) -> None:
        opened = guard.closing_effect(job_of(closing_case(1.10)), job_of(closing_case(1.40)))
        with self.assertRaises(messages.ResError) as raised:
            guard.require_reason(opened, "")
        self.assertIn("de cierre a déficit", raised.exception.text)
        self.assertIsNone(guard.require_reason(opened, "Nueva campaña de ensayos"))

    def test_the_first_finding_is_the_one_the_refusal_names(self) -> None:
        """Con varios parámetros, el rechazo nombra el de mayor efecto (en valor absoluto)."""
        base = dd.ce031_03()
        shrunk = dataclasses.replace(base, destinations=(dd.Destination("D1", 1, (170000.0, 170000.0), 0, 1), dd.Destination("D2", 2, (180000.0, 180000.0), 0, 1)))
        old = dataclasses.replace(shrunk, units=(dd.SterileUnit("u1", (100000.0, 80000.0), 1.35), dd.SterileUnit("u2", (50000.0, 40000.0), 1.50)))
        new = dataclasses.replace(shrunk, units=(dd.SterileUnit("u1", (100000.0, 80000.0), 1.20), dd.SterileUnit("u2", (50000.0, 40000.0), 1.35)))
        found = guard.closing_effect(job_of(old), job_of(new))
        biggest = max(found, key=lambda item: abs(item.effect_m3))
        with self.assertRaises(messages.ResError) as raised:
            guard.require_reason(found, "")
        self.assertIn(biggest.parameter, raised.exception.text)

    def test_the_types_are_checked(self) -> None:
        with self.assertRaises(TypeError):
            guard.require_reason(["x"], "motivo")
        with self.assertRaises(TypeError):
            guard.require_reason(self.found, 5)


class RandomCasesTest(unittest.TestCase):
    """40 casos aleatorios (con destinos que se cierran, excedentes, re-excavación y otras entidades): lo que dice ``closing_effect`` es lo que dice ``hand_place``."""

    def test_the_transitions_are_those_of_the_hand_calculation(self) -> None:
        seen = {"closed": 0, "opened": 0, "none": 0}
        for seed in range(40):
            case = dd.random_case(seed, 3, 6, 3)
            for factor in (0.7, 1.4):
                changed = scaled(case, factor)
                for first, second in ((case, changed), (changed, case)):  # en un sentido y en el otro
                    with self.subTest(seed=seed, factor=factor, swapped=first is changed):
                        before, after = hand_deficit(first), hand_deficit(second)
                        found = guard.closing_effect(job_of(first), job_of(second))
                        if before > 1e-9 and after <= 1e-9:
                            expected = "closed"
                        elif before <= 1e-9 and after > 1e-9:
                            expected = "opened"
                        else:
                            expected = "none"
                        seen[expected] += 1
                        if expected == "none":
                            self.assertEqual(found, ())
                            continue
                        self.assertTrue(found)
                        self.assertTrue(all(item.direction == expected for item in found))
                        for item in found:
                            self.assertTrue(item.key.endswith(".swell"))
                            self.assertNotEqual(item.previous, item.new)
        self.assertGreater(seen["closed"], 0)
        self.assertGreater(seen["opened"], 0)

    def test_the_effect_of_a_single_k_is_the_hand_difference(self) -> None:
        """Con una sola unidad con K, el efecto es ``déficit(viejo) − déficit(nuevo)`` de ``hand_place``, con cierres, excedentes y demás entidades."""
        checked = 0
        for seed in range(200):
            case = dd.random_case(seed, 1, 5, 3)
            if case.units[0].loose:
                continue
            for factor in (0.6, 1.5):
                changed = scaled(case, factor)
                before, after = hand_deficit(case), hand_deficit(changed)
                found = guard.closing_effect(job_of(case), job_of(changed))
                if (before > 1e-9) == (after > 1e-9):
                    self.assertEqual(found, ())
                    continue
                self.assertEqual(len(found), 1)
                close(self, found[0].effect_m3, before - after)
                checked += 1
        self.assertGreaterEqual(checked, 10)


class SourceTest(unittest.TestCase):
    """El módulo es dominio puro de ``reserves`` (P-2, ADR-0035): no importa nada de ``design``, ``bl`` ni ``bpy``."""

    def test_the_module_imports_nothing_of_design_or_blender(self) -> None:
        import pathlib

        source = pathlib.Path(guard.__file__).read_text(encoding="utf-8")
        imports = re.findall(r"^\s*(?:from|import)\s+([\w.]+)", source, re.MULTILINE)
        for name in imports:
            self.assertNotIn(name.split(".")[0], {"bpy", "bmesh", "gpu", "mathutils", "numpy", "design", "bl"}, name)
        self.assertEqual([name for name in re.findall(r"^\s*from\s+(\.\.?[\w.]*)\s+import", source, re.MULTILINE) if "design" in name or name.startswith("..bl")], [])


if __name__ == "__main__":
    unittest.main()
