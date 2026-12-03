# SPDX-License-Identifier: GPL-3.0-or-later
"""Los parámetros, los mensajes y las cifras del balance de tierras (spec 031, T03; HU-031-2; RF-031-09, 10, 11, 12, 14, 15, 16 y 19; plan 031 §5.2.2 y §5.2.3; ADR-0027 y ADR-0035; H-21).

``reserves.params`` declara, **aparte** de los de la 011 y de la 022 (como ``PLAN_*``), las dos familias de versión de los ajustes declarados de un periodo del balance
(``res.balance.{b}.adj.{p}.surplus_m3`` y ``…reexcavation_m3``: los excedentes de las compensaciones y la re-excavación interna), **sin valor por defecto** (H-21); el K y los porcentajes **no se
duplican** (D-2: son los de la 011). ``reserves.messages`` añade los ``res.balance_*`` y ``reserves.provenance`` las trece cifras ``res.bal_*`` con su ámbito por código de operación
(``{"balance": código, "period": …}``; el acumulado, con ``until``).
"""

from __future__ import annotations

import math
import re
import unittest

from tests.support.package import import_geoblender

params = import_geoblender("reserves.params")
messages = import_geoblender("reserves.messages")
provenance = import_geoblender("reserves.provenance")
core_params = import_geoblender("core.params")
contract = import_geoblender("core.provenance.contract")
figures = import_geoblender("core.provenance.figures")
errors = import_geoblender("core.errors")
i18n = import_geoblender("core.i18n")

ParamError = core_params.ParamError
SPANISH_LETTERS = frozenset("áéíóúüñÁÉÍÓÚÜÑ¿¡")


class BalanceFamiliesTest(unittest.TestCase):
    """RF-031-09 (H-21): los excedentes y la re-excavación declarados, por balance y por periodo, sin valor por defecto."""

    def test_the_families_in_their_order(self) -> None:
        self.assertEqual([item.pattern for item in params.BALANCE_FAMILIES],
                         ["res.balance.{b}.adj.{p}.surplus_m3", "res.balance.{b}.adj.{p}.reexcavation_m3"])
        self.assertEqual([item.value for item in params.BalanceParam], ["surplus_m3", "reexcavation_m3"])
        for family in params.BALANCE_FAMILIES:
            self.assertEqual(family.module, "res")
            self.assertTrue(family.template.label_msgid)

    def test_unit_type_range_scope_origin_and_requirements(self) -> None:
        """Plan 031 §5.2.2: m³, real ≥ 0 (suman a lo que hay que colocar: el signo es el de la ecuación), de versión, **sin valor por defecto** (H-21: lo declara una persona, con su
        tipo y su origen: HIPÓTESIS hasta entonces), de origen una persona."""
        for family in params.BALANCE_FAMILIES:
            template = family.template
            with self.subTest(pattern=family.pattern):
                self.assertEqual((template.unit, template.value_type, template.scope), ("m3", "float", "version"))
                self.assertIsNone(template.default)
                self.assertEqual((template.minimum, template.maximum, template.min_exclusive), (0.0, None, False))
                self.assertEqual((template.kind, template.source_kind), ("HIPÓTESIS", "person"))
                self.assertTrue(template.allow_empty)
                self.assertEqual(template.requirements, ("RF-031-09",))
                self.assertIn("H-21", template.source)

    def test_the_keys_go_by_the_code_of_the_balance_and_of_the_period(self) -> None:
        key = params.balance_key("plan_a", "p2", "surplus_m3")
        self.assertEqual(key, "res.balance.plan_a.adj.p2.surplus_m3")
        self.assertEqual(params.balance_key("plan_a", "p2", params.BalanceParam.REEXCAVATION), "res.balance.plan_a.adj.p2.reexcavation_m3")
        for item in params.BalanceParam:
            made = params.balance_key("bal_001", "p1", item)
            self.assertEqual([family.pattern for family in params.BALANCE_FAMILIES if family.match(made) is not None],
                             [f"res.balance.{{b}}.adj.{{p}}.{item.value}"])
        for bad in (("Plan", "p1", "surplus_m3"), ("plan_a", "P1", "surplus_m3"), ("plan_a", "1", "surplus_m3"), ("plan_a", "p1", "mode"), ("", "p1", "surplus_m3")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                params.balance_key(*bad)

    def test_no_pattern_overlaps_another_family_of_res(self) -> None:
        other = {family.pattern for family in (*params.FAMILIES, *params.PLAN_FAMILIES)}
        self.assertFalse(other & {family.pattern for family in params.BALANCE_FAMILIES})
        for family in (*params.FAMILIES, *params.PLAN_FAMILIES):
            self.assertIsNone(family.match(params.balance_key("plan_a", "p1", "surplus_m3")), family.pattern)

    def test_ranges_are_validated(self) -> None:
        """RF-031-09: un excedente o una re-excavación es un real finito ≥ 0 (0 vale: nada que compensar); un negativo, NaN o infinito se rechazan con la clave, el valor y el rango; no
        hay máximo; sin valor es ``None`` (no se supone cero: el cálculo dice que no se declaró)."""
        for param in params.BalanceParam:
            key = params.balance_key("plan_a", "p1", param)
            self.assertEqual(params.check_balance_value(key, 0), 0.0)
            self.assertEqual(params.check_balance_value(key, 12345.678), 12345.678)
            self.assertEqual(params.check_balance_value(key, 1e12), 1e12)
            self.assertIsNone(params.check_balance_value(key, None))
            for bad, code in ((-0.001, "core.param_out_of_range"), (-5.0, "core.param_out_of_range"), (math.nan, "core.param_not_number"), (math.inf, "core.param_not_number"),
                              (-math.inf, "core.param_not_number")):
                with self.subTest(key=key, value=bad), self.assertRaises(ParamError) as caught:
                    params.check_balance_value(key, bad)
                self.assertEqual(caught.exception.code, code)
            with self.assertRaises(ParamError):
                params.check_balance_value(key, "12")
        with self.assertRaises(KeyError):
            params.check_balance_value("res.balance.plan_a.adj.p1.otra", 1.0)
        with self.assertRaises(KeyError):
            params.check_balance_value("res.unit.estéril.swell", 1.2)

    def test_the_swell_and_the_percentages_are_not_duplicated(self) -> None:
        """RF-031-12 (D-2): el balance no tiene K ni porcentajes propios: son los de la 011 (``res.unit.{u}.swell`` y ``res.unit.{u}.{c}.percent``) y siguen siendo de ``FAMILIES``."""
        patterns = {family.pattern for family in params.FAMILIES}
        for needed in ("res.unit.{u}.swell", "res.unit.{u}.{c}.swell", "res.unit.{u}.{c}.percent"):
            self.assertIn(needed, patterns)
        for family in params.BALANCE_FAMILIES:
            self.assertNotIn("swell", family.pattern)
            self.assertNotIn("percent", family.pattern)

    def test_labels_with_their_spanish(self) -> None:
        table = i18n.load_messages()
        for family in params.BALANCE_FAMILIES:
            label = family.template.label_msgid
            self.assertEqual(set(label) & SPANISH_LETTERS, set(), "msgid en inglés")
            self.assertIn(label, table)
            self.assertNotEqual(table[label], label)

    def test_registration_without_trace(self) -> None:
        """RF-008-01, RF-008-06 (ADR-0027): ``core.params`` registra las familias del balance junto a las de la 011 y la 022 sin solaparse y las quita sin dejar rastro; registrada, la clave
        concreta tiene su definición y su nombre visible lleva los códigos."""
        before_families, before_definitions = dict(core_params.FAMILIES), dict(core_params.DEFINITIONS)
        self.addCleanup(core_params.unregister_families, "res")
        self.addCleanup(core_params.unregister_definitions, "res")
        core_params.register_definitions((*params.DEFINITIONS, *params.PLAN_DEFINITIONS))
        core_params.register_families((*params.FAMILIES, *params.PLAN_FAMILIES, *params.BALANCE_FAMILIES))
        key = params.balance_key("plan_a", "p2", "surplus_m3")
        found = core_params.definition(key)
        self.assertEqual((found.key, found.unit, found.default), (key, "m3", None))
        self.assertIn("plan_a", core_params.parameter_label(key))
        self.assertEqual(core_params.unregister_families("res"), 5 + 27 + 2)  # la 27.ª de la 022: las rampas por guía de un avance (spec 032, T31)
        self.assertEqual(core_params.unregister_definitions("res"), 4)
        self.assertEqual(dict(core_params.FAMILIES), before_families)
        self.assertEqual(dict(core_params.DEFINITIONS), before_definitions)


# --- Los mensajes -----------------------------------------------------------------------------------------------------------------------------------------------------------

# Plan 031 §5.4 (A8 a A12), RF-031-09 a 16 y UI-09: el código y su gravedad; ninguno más con el prefijo ``res.balance_`` (nada sin traducir ni sin probar).
CODES: dict[str, str] = {
    "res.balance_no_waste_unit": "error", "res.balance_source_missing": "error", "res.balance_no_periods": "error", "res.balance_no_dumps": "error", "res.balance_curve_missing": "error",
    "res.balance_period_unknown": "error", "res.balance_other_fill_unknown": "error", "res.balance_not_creatable": "error", "res.balance_code_taken": "error",
    "res.balance_k_missing": "warning", "res.balance_adjust_missing": "warning", "res.balance_missing_fill": "warning", "res.balance_deficit": "warning",
    "res.balance_stranded": "warning", "res.balance_kmax_below_one": "warning", "res.balance_closed_by_hypothesis": "warning", "res.balance_other_fill_no_period": "warning",
    "res.balance_opened_by_hypothesis": "warning", "res.balance_hypothesis_no_reason": "error",
    "res.balance_slack": "note", "res.balance_k_from_version": "note", "res.balance_k_from_project": "note",
}
# Los que no llevan ``{value}``: lo que dicen es una falta (de una fuente, de un periodo, de un destino) y no un valor rechazado.
NO_VALUE = frozenset({"res.balance_no_waste_unit", "res.balance_source_missing", "res.balance_no_periods", "res.balance_no_dumps", "res.balance_curve_missing", "res.balance_period_unknown",
                      "res.balance_other_fill_unknown", "res.balance_not_creatable", "res.balance_code_taken", "res.balance_adjust_missing", "res.balance_k_from_version", "res.balance_k_from_project"})


class BalanceMessagesTest(unittest.TestCase):
    def test_codes_and_severity(self) -> None:
        found = {message.code: message.severity for message in messages.CATALOG if message.code.startswith("res.balance_")}
        self.assertEqual(found, CODES)
        for code, severity in CODES.items():
            self.assertEqual(messages.MESSAGES[code].severity, severity)

    def test_both_languages_with_the_same_placeholders(self) -> None:
        """Principio 10, UI-09 (objeto, campo, valor y salida): el ``msgid`` en inglés (sin letras del español) y el español, con los mismos marcadores con nombre; el valor es ``{value}``
        salvo en lo que es una falta; un rechazo dice qué hacer; ninguno enseña un marcador sin sustituir, ``nan`` ni ``inf``; **ninguno enseña una clave interna** (UI-08)."""
        for code in CODES:
            message = messages.MESSAGES[code]
            with self.subTest(code=code):
                self.assertTrue(message.msgid.strip() and message.es.strip())
                self.assertNotEqual(message.msgid, message.es)
                self.assertEqual(set(message.msgid) & SPANISH_LETTERS, set(), "msgid en inglés")
                self.assertEqual(i18n.placeholders(message.msgid), i18n.placeholders(message.es))
                if code not in NO_VALUE:
                    self.assertIn("value", i18n.placeholders(message.es))
                for name in i18n.placeholders(message.es):
                    self.assertRegex(name, r"^[a-z][a-z_]*$")
                self.assertEqual(messages.CATALOG_ES[message.msgid], message.es)
                values = {name: 1.5 for name in i18n.placeholders(message.es)}
                for language in ("es", "en"):
                    text = messages.render(code, language=language, **values)
                    self.assertNotIn("{", text)
                    self.assertNotIn("?", text)
                    self.assertIsNone(re.search(r"\b(nan|inf)\b", text, re.IGNORECASE))
                    self.assertNotIn("res.unit.", text)
                    self.assertNotIn("res.balance.", text)
                if message.severity == "error":
                    self.assertTrue(re.search(r"[:;] |\. [A-ZÁÉÍÓÚ]", message.es), "un rechazo dice qué hacer")

    def test_errors_carry_object_field_and_value(self) -> None:
        """UI-09: ``ResError`` con un ``res.balance_*`` lleva el código, el objeto, el campo, el valor y los valores en JSON; el texto nombra el periodo; un aviso no se lanza."""
        error = messages.ResError("res.balance_period_unknown", obj="Balance «A»", field="periodo", value="P9", period="P9", balance="A")
        self.assertIsInstance(error, errors.GeoblenderError)
        self.assertEqual((error.code, error.obj, error.field, error.value), ("res.balance_period_unknown", "Balance «A»", "periodo", "P9"))
        self.assertIn("«P9»", error.text)
        with self.assertRaises(ValueError):
            messages.ResError("res.balance_deficit", obj="Balance", field="déficit", value=1.0)
        with self.assertRaises(ValueError):
            messages.ResError("res.balance_slack", obj="Balance", field="holgura", value=1.0)

    def test_the_missing_swell_says_the_unit_and_the_parameter_and_gives_no_difference(self) -> None:
        """RF-031-10 (como RF-011-17): sin K, el balance sale sin estéril esponjado ni diferencia y el aviso dice la unidad, **el parámetro que falta por su nombre** (no su clave) y el
        volumen in situ que se queda sin esponjar; nunca supone un K."""
        text = messages.render("res.balance_k_missing", unit="Estéril 2", parameter="Esponjado (K) de «Estéril 2»", value=250000.0)
        for needed in ("«Estéril 2»", "Esponjado (K)", "250000", "m³", "sin estéril esponjado", "ni diferencia"):
            self.assertIn(needed, text)
        self.assertIn("no se supone ningún K", text)
        en = messages.render("res.balance_k_missing", language="en", unit="Waste 2", parameter="Swell (K) of «Waste 2»", value=250000.0)
        self.assertIn("without swollen waste", en)
        self.assertEqual(messages.MESSAGES["res.balance_k_missing"].severity, "warning")

    def test_the_deficit_warning_says_the_period_the_deficit_the_full_dumps_and_the_maximum_k(self) -> None:
        """RF-031-16 (CE-031-04; UI-09): el aviso del periodo, dicho una vez: el periodo, el déficit acumulado en m³, los destinos llenos y lo que dice el K máximo admisible de ese periodo (``limit``:
        «con el que todavía cabe» si lo hay y, si no, que no hay y por qué: T16); no es un error: no impide crear."""
        es = messages.render("res.balance_deficit", period="P2", value=20000.0, dumps="D1, D2", limit="K máximo admisible del periodo: 1,07 (con el que todavía cabe)")
        for needed in ("«P2»", "20000", "m³", "D1, D2", "1,07", "con el que todavía cabe"):
            self.assertIn(needed, es)
        en = messages.render("res.balance_deficit", language="en", period="P2", value=20000.0, dumps="D1, D2", limit="Maximum admissible K of the period: 1.07 (with which it still fits)")
        self.assertIn("«P2»", en)
        self.assertIn("1.07", en)
        self.assertEqual(messages.MESSAGES["res.balance_deficit"].severity, "warning")
        self.assertNotIn("{", es + en)
        self.assertNotIn("?", es + en)

    def test_the_closing_hypothesis_says_the_parameter_the_old_value_the_new_one_and_the_effect(self) -> None:
        """RF-031-14 (principio 2): el aviso de que una hipótesis cierra el balance dice el parámetro, el valor anterior, el nuevo y el efecto en m³."""
        es = messages.render("res.balance_closed_by_hypothesis", parameter="Esponjado (K) de «Estéril 1»", previous=1.45, new=1.15, value=12500.0)
        for needed in ("Esponjado (K)", "1,45", "1,15", "12500", "m³", "hipótesis"):
            self.assertIn(needed, es)
        self.assertEqual(messages.MESSAGES["res.balance_closed_by_hypothesis"].severity, "warning")

    def test_the_opening_hypothesis_says_the_same_the_other_way_round(self) -> None:
        """RF-031-14 «o al revés» (T16): el aviso de que una hipótesis abre un déficit dice el parámetro, el valor anterior, el nuevo y el efecto en m³, y que lleva el balance de cierre a déficit."""
        es = messages.render("res.balance_opened_by_hypothesis", parameter="Esponjado (K) de «Estéril 1»", previous=1.15, new=1.45, value=28000.0)
        for needed in ("Esponjado (K)", "1,15", "1,45", "28000", "m³", "hipótesis", "de cierre a déficit"):
            self.assertIn(needed, es)
        en = messages.render("res.balance_opened_by_hypothesis", language="en", parameter="Swell (K) of «Waste 1»", previous=1.15, new=1.45, value=28000.0)
        for needed in ("hypothesis", "Swell (K)", "from closed to deficit"):
            self.assertIn(needed, en)
        self.assertEqual(messages.MESSAGES["res.balance_opened_by_hypothesis"].severity, "warning")

    def test_a_change_that_moves_the_balance_is_not_registered_without_a_reason(self) -> None:
        """RF-031-14 (principio 2): el rechazo del cambio sin motivo dice el parámetro, el valor anterior, el nuevo, el efecto y qué hacer; es un error (se lanza)."""
        error = messages.ResError("res.balance_hypothesis_no_reason", obj="Balance «A»", field="motivo", value=28000.0, parameter="Esponjado (K) de «Estéril 1»", previous=1.45, new=1.15,
                                  effect=messages.Named("lo lleva de déficit a cierre", "takes it from deficit to closed"))
        for needed in ("Esponjado (K)", "1,45", "1,15", "28000", "motivo", "de déficit a cierre", "no se cambia nada"):
            self.assertIn(needed, error.text)
        self.assertIn("reason", error.text_in("en"))
        self.assertEqual(messages.MESSAGES["res.balance_hypothesis_no_reason"].severity, "error")

    def test_the_other_findings(self) -> None:
        """RF-031-09, 11, 12 (H-5, H-6): lo que falta de estéril cuando las demás entidades de relleno piden más de lo disponible no es un déficit de capacidad; la capacidad cerrada sin usar
        se dice aparte; un K máximo menor que 1 se dice (ni sin esponjar cabe) y no se recorta."""
        missing = messages.render("res.balance_missing_fill", period="P1", value=5000.0, fill=45000.0, available=40000.0)
        for needed in ("«P1»", "5000", "45000", "40000", "no es un déficit de capacidad"):
            self.assertIn(needed, missing)
        stranded = messages.render("res.balance_stranded", dump="D1", period="P2", value=110000.0)
        for needed in ("«D1»", "«P2»", "110000", "sin usar"):
            self.assertIn(needed, stranded)
        low = messages.render("res.balance_kmax_below_one", period="P3", value=0.91)
        for needed in ("«P3»", "0,91", "sin esponjar"):
            self.assertIn(needed, low)
        no_period = messages.render("res.balance_other_fill_no_period", entity="Plataforma P1", value=30000.0)
        for needed in ("«Plataforma P1»", "30000", "total del plan"):
            self.assertIn(needed, no_period)
        slack = messages.render("res.balance_slack", value=6000.0, percent=0.8, kmax=1.27)
        for needed in ("6000", "0,8 %", "1,27"):
            self.assertIn(needed, slack)


# --- Las cifras ---------------------------------------------------------------------------------------------------------------------------------------------------------------


class BalanceFiguresTest(unittest.TestCase):
    NEW = {
        "res.bal_waste_insitu_m3": ("m3", False), "res.bal_swollen_m3": ("m3", False), "res.bal_surplus_m3": ("m3", False), "res.bal_reexcavation_m3": ("m3", False),
        "res.bal_other_fill_m3": ("m3", False), "res.bal_placed_m3": ("m3", False), "res.bal_diff_m3": ("m3", True), "res.bal_free_m3": ("m3", False),
        "res.bal_deficit_m3": ("m3", False), "res.bal_slack_m3": ("m3", False), "res.bal_slack_pct": ("%", False), "res.bal_kmax": ("-", False),
        "res.bal_stranded_m3": ("m3", False),
    }

    def test_the_figures_of_the_balance(self) -> None:
        """RF-031-09, 11, 12, 15, 19 (plan 031 §5.2.3; principio 2): las trece cifras, en su orden y de ``res``, cada una con su unidad del catálogo y su etiqueta en inglés con su
        español; la única que admite negativos es la diferencia; el K máximo es adimensional (puede salir menor que 1: no se recorta)."""
        self.assertEqual([figure.key for figure in provenance.BALANCE_FIGURES], list(self.NEW))
        table = i18n.load_messages()
        existing = {figure.key for figure in (*provenance.FIGURES, *provenance.VERIFY_FIGURES, *provenance.PLAN_FIGURES)}
        for figure in provenance.BALANCE_FIGURES:
            unit, negative = self.NEW[figure.key]
            with self.subTest(key=figure.key):
                self.assertIsInstance(figure, contract.FigureDef)
                self.assertEqual((figure.module, figure.unit, figure.allow_negative), ("res", unit, negative))
                self.assertNotIn(figure.key, existing)
                self.assertEqual(set(figure.label_msgid) & SPANISH_LETTERS, set(), "msgid en inglés")
                self.assertIn(figure.label_msgid, table)
                self.assertNotEqual(table[figure.label_msgid], figure.label_msgid)
        labels = [figure.label_msgid for figure in (*provenance.FIGURES, *provenance.VERIFY_FIGURES, *provenance.PLAN_FIGURES, *provenance.BALANCE_FIGURES)]
        self.assertEqual(len(labels), len(set(labels)), "etiquetas repetidas")

    def test_the_scope_is_the_code_of_the_balance_with_the_period_or_until(self) -> None:
        """Plan 031 §2.1 (errata del plan 022): sin el código de la operación en el ámbito, dos balances con el mismo nombre se pisarían al congelar; el ámbito es
        ``{"balance": código, "period": p}``, el acumulado ``{"balance": código, "until": p}`` y lo colocado por destino lleva además ``dump``."""
        self.assertEqual(provenance.balance_figure_scope("plan_a", period="p2"), {"balance": "plan_a", "period": "p2"})
        self.assertEqual(provenance.balance_figure_scope("plan_a", until="p3"), {"balance": "plan_a", "until": "p3"})
        self.assertEqual(provenance.balance_figure_scope("plan_a", period="p2", dump="DMP-001"), {"balance": "plan_a", "period": "p2", "dump": "DMP-001"})
        self.assertEqual(provenance.balance_figure_scope("plan_a"), {"balance": "plan_a"})
        for bad in (dict(code="Plan"), dict(code="plan_a", period="P1"), dict(code="plan_a", until="1"), dict(code="plan_a", dump="D1"), dict(code="plan_a", period="p1", until="p1"),
                    dict(code="")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                provenance.balance_figure_scope(bad.pop("code"), **bad)

    def test_the_builder_gives_the_scope_and_rejects_what_is_not_a_figure(self) -> None:
        """RF-031-19: ``balance_figures`` da las doce cifras de un periodo (o del acumulado) con su ámbito, en el orden de ``BALANCE_FIGURES``; lo colocado por destino lo da
        ``balance_placed_figures``, una por destino, con ``dump`` en el ámbito."""
        keys = [figure.key for figure in provenance.BALANCE_FIGURES if figure.key != "res.bal_placed_m3"]
        values: dict[str, float | None] = {key: 1.0 for key in keys}
        values["res.bal_diff_m3"] = -250.0
        values["res.bal_kmax"] = 0.93  # menor que 1: se da tal cual
        values["res.bal_stranded_m3"] = None  # sin destinos cerrados no hay capacidad cerrada sin usar
        made = provenance.balance_figures("plan_a", values, period="p2")
        self.assertEqual(len(made), len(keys) - 1)
        self.assertEqual(made[0].key, "res.bal_waste_insitu_m3")
        self.assertNotIn("res.bal_placed_m3", [item.key for item in made])
        for item in made:
            self.assertEqual(dict(item.scope), {"balance": "plan_a", "period": "p2"})
            self.assertTrue(math.isfinite(item.value))
        found = {item.key: item for item in made}
        self.assertEqual((found["res.bal_diff_m3"].value, found["res.bal_kmax"].value, found["res.bal_kmax"].unit), (-250.0, 0.93, "-"))
        accumulated = provenance.balance_figures("plan_a", values, until="p2")
        self.assertEqual(dict(accumulated[0].scope), {"balance": "plan_a", "until": "p2"})
        placed = provenance.balance_placed_figures("plan_a", {"DMP-001": 150000.0, "DMP-002": 0.0}, period="p1")
        self.assertEqual([(item.key, item.value, item.unit, dict(item.scope)) for item in placed], [
            ("res.bal_placed_m3", 150000.0, "m3", {"balance": "plan_a", "period": "p1", "dump": "DMP-001"}),
            ("res.bal_placed_m3", 0.0, "m3", {"balance": "plan_a", "period": "p1", "dump": "DMP-002"})])
        until = provenance.balance_placed_figures("plan_a", {"DMP-001": 5.0}, until="p3")
        self.assertEqual(dict(until[0].scope), {"balance": "plan_a", "until": "p3", "dump": "DMP-001"})
        with self.assertRaises(ValueError):
            provenance.balance_figures("plan_a", {**values, "res.bal_otra": 1.0}, period="p2")
        with self.assertRaises(ValueError):
            provenance.balance_figures("plan_a", {**values, "res.bal_placed_m3": 1.0}, period="p2")  # lo colocado es por destino
        with self.assertRaises(ValueError):
            provenance.balance_figures("plan_a", {**values, "res.bal_free_m3": -1.0}, period="p2")
        with self.assertRaises(ValueError):
            provenance.balance_figures("plan_a", values)  # sin periodo ni acumulado, la cifra no tiene a qué referirse
        with self.assertRaises(ValueError):
            provenance.balance_placed_figures("plan_a", {"DMP-001": -1.0}, period="p1")
        with self.assertRaises(ValueError):
            provenance.balance_placed_figures("plan_a", {"D1": 1.0}, period="p1")  # el código de un destino es ``DMP-nnn``
        short = dict(values)
        del short["res.bal_free_m3"]
        with self.assertRaises(ValueError):
            provenance.balance_figures("plan_a", short, period="p2")

    def test_no_figure_holds_nan_or_infinity(self) -> None:
        """RF-031-19 (principio 2): ninguna cifra ``res.bal_*`` se guarda con NaN o infinito (el registro y el constructor los rechazan) y la que no admite negativos, tampoco."""
        values: dict[str, float | None] = {figure.key: 1.0 for figure in provenance.BALANCE_FIGURES if figure.key != "res.bal_placed_m3"}
        for figure in provenance.BALANCE_FIGURES:
            with self.subTest(key=figure.key):
                for value, code in ((math.nan, "core.figure_nan"), (math.inf, "core.figure_infinite"), (-math.inf, "core.figure_infinite")):
                    with self.assertRaises(errors.GeoblenderError) as caught:
                        figures._value(value, figure, {"key": figure.key})
                    self.assertEqual(caught.exception.code, code)
                    with self.assertRaises(ValueError):
                        if figure.key == "res.bal_placed_m3":
                            provenance.balance_placed_figures("plan_a", {"DMP-001": value}, period="p1")
                        else:
                            provenance.balance_figures("plan_a", {**values, figure.key: value}, period="p1")
                self.assertEqual(figures._value(1.5, figure, {"key": figure.key}), 1.5)
                if not figure.allow_negative:
                    with self.assertRaises(errors.GeoblenderError) as caught:
                        figures._value(-1.0, figure, {"key": figure.key})
                    self.assertEqual(caught.exception.code, "core.figure_negative")


if __name__ == "__main__":
    unittest.main()
