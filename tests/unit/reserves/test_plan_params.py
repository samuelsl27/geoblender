# SPDX-License-Identifier: GPL-3.0-or-later
"""Los parámetros, los mensajes y las cifras de las fases y los avances (spec 022, T03; HU-022-5; RF-022-02, 08, 09, 12, 16, 21 y 25; plan 022 §5.2.2 y §5.2.3; ADR-0027; D-4 a D-7 y D-19).

``reserves.params`` declara, **aparte** de los tres del proyecto de la 011 y de las cinco familias de su columna de materiales (como ``design.params`` con ``QUARRY_*``),
el umbral de informe de la partición (``res.phases.report_tol_m2``, del proyecto) y 26 familias de versión por elemento: ``res.phases.{c}.…`` (las reglas), ``res.plan.{p}.…``,
``res.plan.{p}.per.{i}.…``, ``res.plan.{p}.front.{f}.…`` y ``res.plan.{p}.share.{f}.{i}``. **Sin valor por defecto** (D-6, D-7) salvo 0,01 m², 0,5 %, 365,25 días y la
magnitud ``t`` (D-4). ``reserves.messages`` añade los ``res.phase_*`` y ``res.advance_*`` y ``reserves.provenance`` las veinte cifras nuevas (``PLAN_FIGURES``).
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
figures = import_geoblender("core.provenance.figures")
contract = import_geoblender("core.provenance.contract")
errors = import_geoblender("core.errors")
units = import_geoblender("core.units")
i18n = import_geoblender("core.i18n")

ParamError = core_params.ParamError
SPANISH_LETTERS = frozenset("áéíóúüñÁÉÍÓÚÜÑ¿¡")
REPORT_TOL = "res.phases.report_tol_m2"
INF = None  # sin tope

# Plan 022 §5.2.2: patrón → (unidad, tipo de valor, mínimo, máximo, mínimo excluido, máximo excluido, valor por defecto, tipo, origen, opciones, RF).
_HYP = ("HIPÓTESIS", "person")
_ADOPTED = ("ADOPTADO", "algorithm")
EXPECTED: dict[str, tuple] = {
    "res.phases.{c}.dilation_m": ("m", "float", 0.0, INF, False, False, None, *_HYP, (), ("RF-022-02",)),
    "res.phases.{c}.extension_m": ("m", "float", 0.0, INF, False, False, None, *_HYP, (), ("RF-022-02",)),
    "res.phases.{c}.min_width_m": ("m", "float", 0.0, INF, True, False, None, *_HYP, (), ("RF-022-02", "RF-022-03")),
    "res.phases.{c}.min_area_m2": ("m2", "float", 0.0, INF, True, False, None, *_HYP, (), ("RF-022-02", "RF-022-03")),
    "res.phases.{c}.simplify_m": ("m", "float", 0.0, INF, True, False, None, *_HYP, (), ("RF-022-06",)),
    "res.phases.{c}.step_m": ("m", "float", 0.0, INF, True, False, None, *_ADOPTED, (), ("RF-022-01",)),
    "res.plan.{p}.start_date": ("-", "text", None, INF, False, False, None, *_HYP, (), ("RF-022-08", "RF-022-09")),
    "res.plan.{p}.production_t": ("t/yr", "float", 0.0, INF, True, False, None, *_HYP, (), ("RF-022-08", "RF-022-09")),
    "res.plan.{p}.production_m3": ("m3/yr", "float", 0.0, INF, True, False, None, *_HYP, (), ("RF-022-08", "RF-022-09")),
    "res.plan.{p}.magnitude": ("-", "text", None, INF, False, False, "t", *_ADOPTED, ("t", "m3"), ("RF-022-08", "RF-022-12")),
    "res.plan.{p}.days_per_year": ("d", "float", 0.0, INF, True, False, 365.25, *_ADOPTED, (), ("RF-022-09",)),
    "res.plan.{p}.tolerance_pct": ("%", "float", 0.0, 100.0, True, False, 0.5, *_ADOPTED, (), ("RF-022-12",)),
    "res.plan.{p}.restore_lag_m": ("m", "float", 0.0, INF, False, False, None, *_HYP, (), ("RF-022-16",)),
    "res.plan.{p}.restore_angle_deg": ("deg", "float", 0.0, 90.0, True, True, None, *_HYP, (), ("RF-022-16",)),
    "res.plan.{p}.turn_radius_m": ("m", "float", 0.0, INF, True, False, None, *_HYP, (), ("RF-022-21",)),
    "res.plan.{p}.per.{i}.mode": ("-", "text", None, INF, False, False, None, *_HYP, ("years", "target", "rest"), ("RF-022-08",)),
    "res.plan.{p}.per.{i}.years": ("yr", "float", 0.0, INF, True, False, None, *_HYP, (), ("RF-022-08", "RF-022-09")),
    "res.plan.{p}.per.{i}.target_t": ("t", "float", 0.0, INF, True, False, None, *_HYP, (), ("RF-022-08", "RF-022-09")),
    "res.plan.{p}.per.{i}.target_m3": ("m3", "float", 0.0, INF, True, False, None, *_HYP, (), ("RF-022-08", "RF-022-09")),
    "res.plan.{p}.front.{f}.azimuth_deg": ("deg", "float", 0.0, 360.0, False, True, None, *_HYP, (), ("RF-022-10", "RF-022-11")),
    "res.plan.{p}.front.{f}.z_ref_m": ("m", "float", -1000.0, 10000.0, False, False, None, "ADOPTADO", "person", (), ("RF-022-11",)),
    "res.plan.{p}.front.{f}.profile": ("-", "text", None, INF, False, False, None, *_HYP, (), ("RF-022-10",)),
    "res.plan.{p}.front.{f}.final": ("-", "text", None, INF, False, False, None, *_HYP, (), ("RF-022-11",)),
    "res.plan.{p}.front.{f}.start": ("-", "text", None, INF, False, False, None, *_HYP, (), ("RF-022-10",)),
    "res.plan.{p}.front.{f}.mode": ("-", "text", None, INF, False, False, None, *_HYP, ("azimuth", "distance"), ("RF-022-10",)),
    "res.plan.{p}.share.{f}.{i}": ("%", "float", 0.0, 100.0, False, False, None, *_HYP, (), ("RF-022-10",)),
    # Spec 032, T31 (RF-032-22 con la DIFF-022j): las rampas por guía de un frente en un periodo, por sus códigos
    "res.plan.{p}.ramps.{f}.{i}": ("-", "text", None, INF, False, False, None, *_HYP, (), ("RF-022-11", "RF-032-22")),
}
WITH_DEFAULT = {"res.plan.{p}.magnitude": "t", "res.plan.{p}.days_per_year": 365.25, "res.plan.{p}.tolerance_pct": 0.5}
"""Los únicos con valor por defecto, ADOPTADO «sin confirmar» (D-4, D-5 y D-19). Los demás, ninguno: ni siquiera ``step_m``, que sin valor es «el paso de la rejilla del proyecto»."""


def _family(pattern: str):
    return next(family for family in params.PLAN_FAMILIES if family.pattern == pattern)


class ReportToleranceTest(unittest.TestCase):
    def test_the_threshold_of_the_report(self) -> None:
        """RF-022-04, RF-008-01 (D-6): ``res.phases.report_tol_m2`` es del proyecto, 0,01 m² ADOPTADO «sin confirmar» de origen ``algorithm``; sale aparte de los tres de
        la 011 (``DEFINITIONS`` no cambia) y está en ``PLAN_DEFINITIONS`` y ``PLAN_PARAMS``."""
        self.assertEqual(params.REPORT_TOLERANCE, REPORT_TOL)
        self.assertEqual([definition.key for definition in params.PLAN_DEFINITIONS], [REPORT_TOL])
        self.assertEqual(list(params.PLAN_PARAMS), [REPORT_TOL])
        self.assertNotIn(REPORT_TOL, params.PARAMS)
        self.assertEqual(len(params.DEFINITIONS), 3)
        defn = params.PLAN_PARAMS[REPORT_TOL]
        self.assertIsInstance(defn, core_params.ParamDef)
        self.assertEqual((defn.module, defn.value_type, defn.unit, defn.default, defn.kind, defn.source_kind, defn.scope),
                         ("res", "float", "m2", 0.01, "ADOPTADO", "algorithm", "project"))
        self.assertIs(type(defn.default), float)
        self.assertEqual((defn.minimum, defn.maximum, defn.min_exclusive), (0.0, None, True))
        self.assertEqual(defn.requirements, ("RF-022-04",))
        self.assertIn("D-6", defn.source)
        self.assertFalse(defn.allow_empty)
        self.assertIs(params.param(REPORT_TOL), defn)
        self.assertEqual(params.default(REPORT_TOL), 0.01)
        self.assertEqual(defn.check(0.01), 0.01)
        for outside in (0.0, -0.01):
            with self.assertRaises(ParamError) as caught:
                defn.check(outside)
            self.assertEqual((caught.exception.code, caught.exception.field), ("core.param_out_of_range", REPORT_TOL))
        self.assertEqual(core_params.parse_value(defn, "0,02 m2"), 0.02)


class FamiliesTest(unittest.TestCase):
    def test_the_families_of_the_plan_in_their_order(self) -> None:
        """RF-022-02, 08, 09, 12, 16, 21 (plan 022 §5.2.2, ADR-0027): las 26 familias, en su orden y sin repetir, de ``res``, aparte de las 5 de la 011, y la 27.ª, la de las rampas por
        guía de un avance (spec 032, T31); ninguna solapa con otra ni con las de la columna de materiales."""
        self.assertEqual([family.pattern for family in params.PLAN_FAMILIES], list(EXPECTED))
        self.assertEqual(len(EXPECTED), 27)
        self.assertEqual(len(params.FAMILIES), 5)
        everything = (*params.FAMILIES, *params.PLAN_FAMILIES)
        for family in params.PLAN_FAMILIES:
            self.assertIsInstance(family, core_params.ParamFamily)
            self.assertEqual(family.module, "res")
        for one in everything:
            for other in everything:
                if one is not other:
                    self.assertFalse(one.overlaps(other), (one.pattern, other.pattern))

    def test_unit_type_range_scope_origin_and_requirements(self) -> None:
        """RF-022-02, 08, 09, 12, 16, 21 (D-4 a D-7, D-19): cada plantilla dice su unidad del catálogo, su tipo de valor, su rango (los rangos del plan: producción, años, objetivo
        y días del año > 0; reparto en [0; 100]; dilatación y extensión ≥ 0; ancho, área y simplificación > 0; el ángulo en (0; 90); el retraso ≥ 0), su tipo y su origen, es **de
        versión**, lleva los RF y su procedencia, y admite «sin valor» salvo en la que lo trae por defecto."""
        for pattern, (unit, value_type, low, high, low_excluded, _high_excluded, default, kind, origin, choices, rfs) in EXPECTED.items():
            template = _family(pattern).template
            with self.subTest(pattern=pattern):
                self.assertEqual((template.value_type, template.unit), (value_type, unit))
                self.assertIn(unit, units.UNITS)
                self.assertEqual((template.minimum, template.maximum), (low, high))
                self.assertIs(template.min_exclusive, low_excluded)
                self.assertEqual((template.kind, template.source_kind), (kind, origin))
                self.assertEqual(template.choices, choices)
                self.assertEqual(template.scope, "version")
                self.assertEqual(template.requirements, rfs)
                self.assertTrue(template.source.strip(), "sin procedencia")
                self.assertEqual(template.default, default)
                self.assertEqual(template.allow_empty, default is None)

    def test_no_default_but_the_three_adopted_ones(self) -> None:
        """RF-022-08, 09, 12 (D-4, D-5, D-6, D-7, D-19; principio 2): **ningún** valor por defecto salvo la magnitud ``t``, los 365,25 días del año y el 0,5 % de la tolerancia
        (ADOPTADO «sin confirmar», de origen ``algorithm``); el paso de la malla (``step_m``) tampoco lo tiene: sin valor es el de la rejilla del proyecto y lo resuelve el
        dominio. Producción, reglas de fases, retraso, ángulo, radio, azimut, repartos y periodos: sin valor (HIPÓTESIS hasta que una persona los declara)."""
        defaults = {family.pattern: family.template.default for family in params.PLAN_FAMILIES
                    if family.template.default is not None}
        self.assertEqual(defaults, WITH_DEFAULT)
        self.assertIs(type(defaults["res.plan.{p}.days_per_year"]), float)
        for family in params.PLAN_FAMILIES:
            template = family.template
            with self.subTest(pattern=family.pattern):
                if family.pattern in WITH_DEFAULT:
                    self.assertEqual((template.kind, template.source_kind), ("ADOPTADO", "algorithm"))
                    self.assertIn("sin confirmar", template.source)
                else:
                    self.assertIsNone(template.default)
                    self.assertIsNone(template.check(None))

    def test_ranges_are_validated(self) -> None:
        """RF-022-08, 09, 10, 12, 16, 21 (RF-008-03): ``check`` acepta los extremos incluidos y rechaza lo de fuera con ``core.param_out_of_range`` (con la clave y el rango);
        ``check_value`` rechaza además el **extremo excluido** que ``ParamDef`` no sabe excluir: el ángulo de transición de 90° y el azimut de 360°."""
        for pattern, (_u, value_type, low, high, low_excluded, high_excluded, _d, _k, _o, _c, _r) in EXPECTED.items():
            if value_type != "float":
                continue
            template = _family(pattern).template
            key = pattern.replace("{", "").replace("}", "")
            with self.subTest(pattern=pattern):
                if not low_excluded:
                    self.assertEqual(template.check(low), low)
                    self.assertEqual(params.check_value(key, low), low)
                if high is not None and not high_excluded:
                    self.assertEqual(template.check(high), high)
                if high is not None:
                    self.assertEqual(params.check_value(key, high - 1e-9), high - 1e-9)
                outside = [low if low_excluded else low - 1e-9]
                if high is not None:
                    outside.append(high + 1e-9)
                    if high_excluded:
                        outside.append(high)
                for value in outside:
                    with self.assertRaises(ParamError) as caught:
                        params.check_value(key, value)
                    self.assertEqual((caught.exception.code, caught.exception.field), ("core.param_out_of_range", key))
                    self.assertIn(f"«{key}»", str(caught.exception))
                for wrong, code in ((True, "core.param_not_number"), ("0,5", "core.param_not_number"), (math.nan, "core.param_not_number"),
                                    (math.inf, "core.param_not_number")):
                    with self.assertRaises(ParamError) as caught:
                        params.check_value(key, wrong)
                    self.assertEqual(caught.exception.code, code)
        self.assertEqual(_family("res.plan.{p}.restore_angle_deg").template.check(90.0), 90.0)  # ParamDef no excluye el máximo
        with self.assertRaises(ParamError) as caught:
            params.check_value("res.plan.p1.restore_angle_deg", 90.0)
        self.assertEqual(str(caught.exception), "Parámetro «res.plan.p1.restore_angle_deg»: 90 está fuera de su rango (0; 90) °.")
        self.assertEqual(params.check_value("res.plan.p1.restore_angle_deg", 45), 45.0)
        self.assertEqual(params.check_value("res.plan.p1.front.f1.azimuth_deg", 0), 0.0)
        self.assertEqual(params.check_value("res.plan.p1.share.f1.p2", 50), 50.0)
        with self.assertRaises(ParamError):
            params.check_value("res.plan.p1.share.f1.p2", 100.01)
        with self.assertRaises(ParamError):
            params.check_value("res.plan.p1.production_t", 0)  # producción cero (§8 de la spec)
        with self.assertRaises(ParamError):
            params.check_value("res.plan.p1.production_t", -5)
        with self.assertRaises(ParamError):
            params.check_value("res.plan.p1.production_m3", 0)
        with self.assertRaises(ParamError):
            params.check_value("res.plan.p1.days_per_year", 0)
        self.assertEqual(params.check_value("res.plan.p1.days_per_year", 365.25), 365.25)
        self.assertEqual(params.check_value("res.plan.p1.tolerance_pct", 0.5), 0.5)
        self.assertEqual(params.check_value("res.phases.c1.dilation_m", 0), 0.0)
        with self.assertRaises(ParamError):
            params.check_value("res.phases.c1.min_area_m2", 0)
        with self.assertRaises(KeyError):
            params.check_value("res.plan.p1.nonsense", 1.0)

    def test_choices_of_the_text_values(self) -> None:
        """RF-022-08, 10 (D-4): la magnitud es ``t`` o ``m3``, el modo de un periodo es ``years``, ``target`` o ``rest`` y el de un frente, ``azimuth`` o ``distance``; otro
        texto se rechaza con ``core.param_not_choice``."""
        for pattern, wrong in (("res.plan.{p}.magnitude", "kg"), ("res.plan.{p}.per.{i}.mode", "duration"), ("res.plan.{p}.front.{f}.mode", "euclid")):
            template = _family(pattern).template
            with self.subTest(pattern=pattern):
                with self.assertRaises(ParamError) as caught:
                    template.check(wrong)
                self.assertEqual(caught.exception.code, "core.param_not_choice")
                for choice in template.choices:
                    self.assertEqual(template.check(choice), choice)

    def test_keys_of_every_element(self) -> None:
        """RF-022-02, 08, 10 (D-18, ADR-0027): la clave de cada valor lleva el código inmutable de la partición, del plan, del periodo y del frente, casa con su familia y con
        ninguna otra; un código que no es ``[a-z][a-z0-9_]*``, o un valor que no es de la familia, es un error del programa."""
        keys = {
            params.phase_key("fases_1", "dilation_m"): "res.phases.{c}.dilation_m",
            params.phase_key("fases_1", params.PhaseParam.STEP): "res.phases.{c}.step_m",
            params.plan_key("cantera", "production_t"): "res.plan.{p}.production_t",
            params.plan_key("cantera", params.PlanParam.PRODUCTION_M3): "res.plan.{p}.production_m3",
            params.plan_key("cantera", params.PlanParam.RESTORE_ANGLE): "res.plan.{p}.restore_angle_deg",
            params.period_key("cantera", "a1", "years"): "res.plan.{p}.per.{i}.years",
            params.period_key("cantera", "a2", params.PeriodParam.TARGET_T): "res.plan.{p}.per.{i}.target_t",
            params.period_key("cantera", "a2", "target_m3"): "res.plan.{p}.per.{i}.target_m3",
            params.front_key("cantera", "oeste", "azimuth_deg"): "res.plan.{p}.front.{f}.azimuth_deg",
            params.front_key("cantera", "oeste", params.FrontParam.Z_REF): "res.plan.{p}.front.{f}.z_ref_m",
            params.share_key("cantera", "oeste", "a1"): "res.plan.{p}.share.{f}.{i}",
        }
        self.assertEqual(list(keys), [
            "res.phases.fases_1.dilation_m", "res.phases.fases_1.step_m", "res.plan.cantera.production_t", "res.plan.cantera.production_m3",
            "res.plan.cantera.restore_angle_deg", "res.plan.cantera.per.a1.years", "res.plan.cantera.per.a2.target_t", "res.plan.cantera.per.a2.target_m3", "res.plan.cantera.front.oeste.azimuth_deg", "res.plan.cantera.front.oeste.z_ref_m",
            "res.plan.cantera.share.oeste.a1"])
        for key, pattern in keys.items():
            with self.subTest(key=key):
                matching = [family.pattern for family in (*params.FAMILIES, *params.PLAN_FAMILIES) if family.match(key) is not None]
                self.assertEqual(matching, [pattern])
        for wrong in ("Plan", "1plan", "", "plan útil", "a.b"):
            with self.subTest(code=wrong), self.assertRaises(ValueError):
                params.plan_key(wrong, "production_t")
        with self.assertRaises(ValueError):
            params.period_key("cantera", "Primero", "years")
        with self.assertRaises(ValueError):
            params.share_key("cantera", "oeste", "1")
        with self.assertRaises(ValueError):
            params.phase_key("fases_1", "production_t")  # un valor del plan, no de las reglas
        with self.assertRaises(ValueError):
            params.plan_key("cantera", "production")  # sin la magnitud: ya no existe
        with self.assertRaises(ValueError):
            params.front_key("cantera", "oeste", "years")
        self.assertEqual(params.default(REPORT_TOL), 0.01)

    def test_labels_with_their_spanish(self) -> None:
        """RF-008-06 (principio 10): cada plantilla y la del umbral llevan su etiqueta: un ``msgid`` en inglés, distinto en cada una y de las de la 011, sin marcadores, con su
        español en ``core/i18n/messages.toml``."""
        table = i18n.load_messages()
        labels = [family.template.label_msgid for family in params.PLAN_FAMILIES] + [params.PLAN_DEFINITIONS[0].label_msgid]
        before = [definition.label_msgid for definition in params.DEFINITIONS] + [family.template.label_msgid for family in params.FAMILIES]
        self.assertEqual(len(set(labels)), len(labels), "etiquetas repetidas")
        self.assertEqual(set(labels) & set(before), set())
        for label in labels:
            with self.subTest(label=label):
                self.assertIsInstance(label, str)
                self.assertEqual(set(label) & SPANISH_LETTERS, set(), "msgid en inglés")
                self.assertEqual(i18n.placeholders(label), set())
                self.assertIn(label, table)
                self.assertNotEqual(table[label], label)
        self.assertEqual(i18n.untranslated(labels), [])

    def test_registration_without_trace(self) -> None:
        """RF-008-01, RF-008-06 (ADR-0027): ``core.params`` registra las 5 + 26 familias y el umbral junto a las tres definiciones de la 011 sin solaparse y los quita con
        ``unregister_*("res")`` sin dejar rastro; registrada, la clave concreta tiene su definición y su nombre visible lleva los códigos («… · cantera · a1»)."""
        before_families, before_definitions = dict(core_params.FAMILIES), dict(core_params.DEFINITIONS)
        self.addCleanup(core_params.unregister_families, "res")
        self.addCleanup(core_params.unregister_definitions, "res")
        core_params.register_definitions((*params.DEFINITIONS, *params.PLAN_DEFINITIONS))
        core_params.register_families((*params.FAMILIES, *params.PLAN_FAMILIES))
        key = params.period_key("cantera", "a1", "years")
        found = core_params.definition(key)
        self.assertEqual((found.key, found.unit, found.default), (key, "yr", None))
        self.assertEqual(core_params.definition(params.plan_key("cantera", "days_per_year")).default, 365.25)
        self.assertEqual(core_params.definition(params.plan_key("cantera", "magnitude")).default, "t")
        self.assertIs(core_params.DEFINITIONS[REPORT_TOL], params.PLAN_PARAMS[REPORT_TOL])
        self.assertEqual(core_params.parameter_label(key), "Duración del periodo · cantera · a1")
        self.assertEqual(core_params.unregister_families("res"), 5 + 27)
        self.assertEqual(core_params.unregister_definitions("res"), 4)
        self.assertEqual(dict(core_params.FAMILIES), before_families)
        self.assertEqual(dict(core_params.DEFINITIONS), before_definitions)


# --- Los mensajes -----------------------------------------------------------------------------------------------------------------------------------------------------------

PHASE_CODES: dict[str, str] = {
    "res.phase_mark_outside": "warning", "res.phase_mark_empty": "warning", "res.phase_unassigned": "error", "res.phase_rest_many": "error",
    "res.phase_sliver": "error", "res.phase_gap": "warning", "res.phase_overlap": "warning", "res.phase_outside_enclosure": "warning",
    "res.phase_invalid": "warning", "res.phase_area_stale": "warning", "res.phase_vanishes": "error", "res.phase_simplify_crossing": "error",
    "res.phase_crs_mismatch": "error", "res.phase_field_missing": "error", "res.phase_rule_coordinate": "error", "res.phase_param_missing": "error", "res.phase_rule_in_version": "error", "res.phase_rule_in_project": "error",
    "res.phase_name_duplicate": "error",
    # T26: lo que se lee de las capas de las fases
    "res.phase_layer_empty": "error", "res.phase_layer_kind": "error", "res.phase_enclosure_missing": "error", "res.phase_mark_invalid": "error", "res.phase_mark_multipart": "error",
    # T27: crear las fases
    "res.phase_not_creatable": "error", "res.phase_code_taken": "error", "res.phase_param_changed": "error", "res.phase_input_changed": "error",
}
NAMED_VALUES = frozenset({"res.advance_param_missing"})
"""Los mensajes que dicen **los nombres** de lo que falta (``{names}``, compuestos por ``reserves.plan_lacking``) y no ``{value}``: el valor del error (la primera clave) es para el registro y no sale en el
texto (UI-08; T68, E-2)."""
ADVANCE_CODES: dict[str, str] = {
    "res.advance_share_sum": "error", "res.advance_rest_negative": "error", "res.advance_domains_overlap": "error", "res.advance_domain_exhausted": "error",
    "res.advance_jump": "error", "res.advance_density_missing": "error", "res.advance_column_missing": "error", "res.advance_loose_useful": "error",
    "res.advance_param_missing": "error", "res.advance_start_missing": "error", "res.advance_fixed_clipped": "warning", "res.advance_capacity_deficit": "warning",
    "res.advance_no_capacity": "warning", "res.advance_no_restored": "warning", "res.advance_stages_diff": "warning", "res.advance_dig_outside": "warning",
    "res.advance_mdt_rises": "warning", "res.advance_wall": "warning", "res.advance_berm_narrow": "warning", "res.advance_bench_no_access": "warning",
    "res.advance_turn_on_fill": "warning", "res.advance_berm_unchecked": "warning",
    # T29: preparar los avances con proyecto
    "res.advance_plan_unknown": "error", "res.advance_plan_empty": "error", "res.advance_partition_missing": "error", "res.advance_phase_unknown": "error",
    "res.advance_crs_mismatch": "error", "res.advance_start_invalid": "error", "res.advance_start_outside": "error", "res.advance_domain_unreachable": "warning",
    "res.advance_profile_mismatch": "error", "res.advance_contour_invalid": "error",
    # T31: crear los avances
    "res.advance_not_creatable": "error", "res.advance_code_taken": "error", "res.advance_param_changed": "error", "res.advance_input_changed": "error",
    # T54: volver a pedir las toneladas de unos avances ya creados
    "res.advance_not_created": "error",
    # T35: exportar el MDT de un avance
    "res.advance_grid_unknown": "error",
    # T68 (E-3): el valor que debe tener el campo «frente» de la capa de arranque
    "res.advance_start_value": "error",
    # Spec 032, T31: la rampa por guía de un avance que lo saca de la tolerancia
    "res.advance_ramp_off_target": "warning",
    # Spec 032, T32: los hallazgos de la rampa por guía de un avance y quitarla de él
    "res.advance_ramp_fill": "warning", "res.advance_ramp_berm_narrow": "warning", "res.advance_ramp_not_held": "error",
    "res.advance_breaklines_no_benching": "error",  # spec 028, T24 (RF-028-17, D-16)
}


class MessagesTest(unittest.TestCase):
    def test_codes_and_severity(self) -> None:
        """RF-022-01 a 06, 10, 12, 13, 14, 16, 18 a 21, 24 (UI-09; principio 10): cada rechazo, aviso y hallazgo del plan 022 tiene su código ``res.phase_*`` o ``res.advance_*`` con
        su gravedad, y el catálogo no tiene ningún otro con esos prefijos (nada sin traducir ni sin probar)."""
        wanted = {**PHASE_CODES, **ADVANCE_CODES}
        found = {message.code: message.severity for message in messages.CATALOG if message.code.startswith(("res.phase_", "res.advance_"))}
        self.assertEqual(found, wanted)
        for code, severity in wanted.items():
            self.assertEqual(messages.MESSAGES[code].severity, severity)

    def test_both_languages_with_the_same_placeholders(self) -> None:
        """Principio 10, UI-09 (objeto, campo, valor y salida): cada mensaje tiene su ``msgid`` en inglés (sin letras del español) y su español, con los mismos marcadores con nombre
        en inglés; **todos** llevan ``{value}`` (el valor que se rechaza o se avisa); un rechazo dice además qué hacer (más de una oración o dos puntos); ninguno enseña un
        marcador sin sustituir, ``nan`` ni ``inf`` con valores finitos."""
        for code in (*PHASE_CODES, *ADVANCE_CODES):
            message = messages.MESSAGES[code]
            with self.subTest(code=code):
                self.assertTrue(message.msgid.strip() and message.es.strip())
                self.assertNotEqual(message.msgid, message.es)
                self.assertEqual(set(message.msgid) & SPANISH_LETTERS, set(), "msgid en inglés")
                self.assertEqual(i18n.placeholders(message.msgid), i18n.placeholders(message.es))
                if code not in NAMED_VALUES:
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
                if message.severity == "error":
                    self.assertTrue(re.search(r"[:;] |\. [A-ZÁÉÍÓÚ]", message.es), "un rechazo dice qué hacer")

    def test_errors_carry_object_field_and_value(self) -> None:
        """UI-09, RF-022-03, 10, 13 (principio 10): ``ResError`` con un ``res.phase_*`` o ``res.advance_*`` lleva el código, el objeto, el campo, el valor y los valores en JSON,
        y el texto en español nombra el periodo y la suma (repartos que no suman 100 %), la fase y el área de la astilla, y el frente, lo alcanzable y el objetivo."""
        error = messages.ResError("res.advance_share_sum", obj="Plan «Cantera»", field="res.plan.cantera.share.oeste.a2", value=99.5, period="A2")
        self.assertIsInstance(error, errors.GeoblenderError)
        self.assertEqual((error.code, error.obj, error.field, error.value), ("res.advance_share_sum", "Plan «Cantera»", "res.plan.cantera.share.oeste.a2", 99.5))
        self.assertIn("«A2»", error.text)
        self.assertIn("99,5 %", error.text)
        self.assertEqual(error.values, {"value": 99.5, "period": "A2"})
        sliver = messages.ResError("res.phase_sliver", obj="Fases «F»", field="Fase 3", value=0.05, phase="Fase 3", width=1.2, place="(500 000; 4 400 000)")
        self.assertIn("«Fase 3»", sliver.text)
        self.assertIn("0,05 m²", sliver.text)
        self.assertIn("1,2 m", sliver.text)
        exhausted = messages.ResError("res.advance_domain_exhausted", obj="Frente «Oeste»", field="objetivo", value=1387000.0, front="Oeste", period="A3",
                                      reachable=1200000.0, unit="t")
        for needed in ("«Oeste»", "«A3»", "1200000", "1387000"):
            self.assertIn(needed, exhausted.text)
        with self.assertRaises(ValueError):  # un aviso no se lanza
            messages.ResError("res.advance_capacity_deficit", obj="Plan", field="capacidad", value=1.0)
        with self.assertRaises(ValueError):
            messages.ResError("res.phase_gap", obj="Fases", field="hueco", value=1.0)

    def test_the_missing_value_messages_show_the_key_they_are_given(self) -> None:
        """RF-022-02, RF-022-08, UI-09 (arreglo de T26/T03; T68, E-2): ``ResError`` pasa la clave en ``value`` y el nombre del campo en ``field``, pero solo ``value`` es un marcador del texto
        (``field`` no lo rellena): ``res.phase_param_missing`` dice la **clave** en ambos idiomas y no «?»; ``res.advance_param_missing`` (T68) **no** dice la clave (UI-08): dice los **nombres** que
        le da ``reserves.plan_lacking`` en ambos idiomas y no «?»."""
        key = "res.phases.phs_001.dilation_m"
        phase = messages.ResError("res.phase_param_missing", obj="Partición de fases «phs_001»", field="dilation_m", value=key, partition="phs_001")
        for language in ("es", "en"):
            text = messages.render(phase.code, language=language, **phase.values)
            self.assertIn(key, text)
            self.assertNotIn("?", text)
        self.assertIn(key, phase.text)
        self.assertNotIn("?", phase.text)
        lacking = import_geoblender("reserves.plan_lacking")
        model = import_geoblender("reserves.plan_model")
        core_params.register_definitions((*params.DEFINITIONS, *params.PLAN_DEFINITIONS))
        core_params.register_families((*params.FAMILIES, *params.PLAN_FAMILIES))
        self.addCleanup(core_params.unregister_families, "res")
        self.addCleanup(core_params.unregister_definitions, "res")
        plan = lacking.lacking_error(model.Plan("cantera", "Cantera"), ("res.plan.cantera.production_t",))
        for language, shown in (("es", "Producción anual del plan, en toneladas"), ("en", "Yearly production of the plan, in tonnes")):
            text = messages.render(plan.code, language=language, **plan.values)
            self.assertIn(shown, text)
            self.assertNotIn("res.plan", text)
            self.assertNotIn("?", text)
        self.assertNotIn("res.plan", plan.text)

    def test_the_example_of_a_deficit(self) -> None:
        """RF-022-20 (CE-022-06): el aviso de capacidad dice el periodo, el estéril esponjado, la capacidad y el déficit en m³, y no es un error: no impide crear el plan."""
        text = messages.render("res.advance_capacity_deficit", period="A2", waste=900000.0, capacity=750000.0, value=150000.0)
        for needed in ("«A2»", "150000", "750000", "900000", "m³"):
            self.assertIn(needed, text)
        self.assertEqual(messages.MESSAGES["res.advance_capacity_deficit"].severity, "warning")


class FiguresTest(unittest.TestCase):
    NEW = {
        "res.phase_area_m2": ("m2", False), "res.phase_perimeter_m": ("m", False), "res.phase_vertices": ("-", False), "res.phases_area_m2": ("m2", False),
        "res.phases_gain_m2": ("m2", True), "res.advance_position_m": ("m", False), "res.advance_reached_t": ("t", False), "res.advance_reached_m3": ("m3", False),
        "res.advance_target_t": ("t", False), "res.advance_target_m3": ("m3", False),
        "res.advance_diff_pct": ("%", True), "res.advance_end_date": ("d", False), "res.advance_years": ("yr", False), "res.affected_m2": ("m2", False),
        "res.restored_m2": ("m2", False), "res.unaffected_m2": ("m2", False), "res.advance_net_m3": ("m3", True), "res.waste_swollen_m3": ("m3", False),
        "res.capacity_m3": ("m3", False), "res.deficit_m3": ("m3", False),
    }

    def test_the_figures_of_the_plan(self) -> None:
        """RF-022-09, 12, 20, 22, 23, 25 (plan 022 §5.2.3; principio 2): las veinte cifras nuevas, en su orden y de ``res``, cada una con su unidad del catálogo y su
        etiqueta en inglés con su español; las que admiten negativos son las diferencias, la ganancia o pérdida de área y el neto del MDT; las ya existentes que se reutilizan con
        ámbito de avance (la tabla de la 011, ``res.unit_t``…) no se duplican."""
        self.assertEqual([figure.key for figure in provenance.PLAN_FIGURES], list(self.NEW))
        table = i18n.load_messages()
        existing = {figure.key for figure in provenance.FIGURES}
        for figure in provenance.PLAN_FIGURES:
            unit, negative = self.NEW[figure.key]
            with self.subTest(key=figure.key):
                self.assertIsInstance(figure, contract.FigureDef)
                self.assertEqual((figure.module, figure.unit, figure.allow_negative), ("res", unit, negative))
                self.assertNotIn(figure.key, existing)
                self.assertEqual(set(figure.label_msgid) & SPANISH_LETTERS, set(), "msgid en inglés")
                self.assertIn(figure.label_msgid, table)
                self.assertNotEqual(table[figure.label_msgid], figure.label_msgid)
        labels = [figure.label_msgid for figure in (*provenance.FIGURES, *provenance.VERIFY_FIGURES, *provenance.PLAN_FIGURES)]
        self.assertEqual(len(labels), len(set(labels)), "etiquetas repetidas")
        for reused in ("res.unit_t", "res.unit_swell_m3", "res.useful_t", "res.waste_ratio_m3", "res.waste_ratio_t", "res.stages_diff_pct", "res.cut_m3"):
            self.assertIn(reused, existing)

    def test_advance_figures_never_hold_nan_or_infinity(self) -> None:
        """RF-022-12, 25 (principio 2): una cifra ``res.advance_*`` con NaN o infinito se rechaza al registrarla (``core.figure_nan``, ``core.figure_infinite``): ninguna
        cifra de avance puede quedar guardada así, y una cifra que no admite negativos tampoco los admite."""
        for figure in provenance.PLAN_FIGURES:
            if not figure.key.startswith("res.advance_"):
                continue
            with self.subTest(key=figure.key):
                for value, code in ((math.nan, "core.figure_nan"), (math.inf, "core.figure_infinite"), (-math.inf, "core.figure_infinite")):
                    with self.assertRaises(errors.GeoblenderError) as caught:
                        figures._value(value, figure, {"key": figure.key})
                    self.assertEqual(caught.exception.code, code)
                self.assertEqual(figures._value(1.5, figure, {"key": figure.key}), 1.5)
                if not figure.allow_negative:
                    with self.assertRaises(errors.GeoblenderError) as caught:
                        figures._value(-1.0, figure, {"key": figure.key})
                    self.assertEqual(caught.exception.code, "core.figure_negative")


if __name__ == "__main__":
    unittest.main()
