# SPDX-License-Identifier: GPL-3.0-or-later
"""Los parámetros, las cifras y los mensajes del destino del estéril (spec 031, T03; HU-031-1; RF-031-01, 02, 06 y 19; plan 031 §5.2.2 y §5.2.3; ADR-0027 y ADR-0035; D-6, D-7, D-8).

El destino (``dump``, ``DMP-001``: con cadena, sin ``protect`` ni ``guard_m``) tiene su familia ``des.dump.{e}.<valor>`` y, para un relleno de hueco, **por periodo** el apoyo
(``des.dump.{e}.support.{p}``). **Sin valor por defecto** de ninguna cifra minera (D-6, D-7): el único valor que se enseña sin que lo declare una persona es la distancia mínima del último
banco parcial a la cresta (D-8: la berma ``B`` del perfil, HIPÓTESIS «sin confirmar»), que **no es un número por defecto** sino «si falta, la berma del perfil» y se enseña así (H-12).
``design.provenance`` añade las catorce cifras CALCULADO (``des.dump_*`` y ``des.stage_*``) con el código del destino en su ámbito y ``design.messages`` los ``des.dump_*``.
"""

from __future__ import annotations

import math
import re
import unittest

from tests.support.package import import_geoblender

params = import_geoblender("design.params")
provenance = import_geoblender("design.provenance")
messages = import_geoblender("design.messages")
core_params = import_geoblender("core.params")
contract = import_geoblender("core.provenance.contract")
i18n = import_geoblender("core.i18n")

SPANISH_LETTERS = frozenset("áéíóúüñÁÉÍÓÚÜÑ¿¡")
LAYER = "Perímetros"


def check(param: str, value: object, **options: object) -> object:
    return params.check_entity_param("Escombrera", "DMP-001", param, value, layer=LAYER, **options)  # type: ignore[arg-type]


class DumpValuesTest(unittest.TestCase):
    """RF-031-01, 02, 06 (D-6, D-7, D-8): los valores del destino, sus rangos y lo que no tiene valor por defecto."""

    def test_the_values_are_the_ones_of_the_plan_in_order(self) -> None:
        """Plan 031 §5.2.2: los comunes, el origen (tipo y capa), la prioridad, el perfil, el derrame, el cierre, la métrica, la cota máxima, el volumen objetivo, los topes, la
        distancia mínima a la cresta y la capa de sumideros; sin ``protect`` ni ``guard_m`` (el destino no declara: D-4)."""
        self.assertEqual([item.value for item in params.DumpParam], [
            "name", "kind", "layer", "start", "support", "supports", "priority", "profile", "spill_m", "closing", "metric", "max_crown_m", "target_volume_m3",
            "max_area_m2", "max_volume_m3", "min_crest_distance_m", "sinks", "discarded", "reason"])
        self.assertEqual(len(params.DUMP_FAMILIES), 19)
        self.assertEqual(params.DUMP_ENTITY.names, tuple(item.value for item in params.DumpParam))
        for name in ("protect", "guard_m"):
            self.assertNotIn(name, params.DUMP_ENTITY.names)
        for family in params.DUMP_FAMILIES:
            self.assertTrue(family.pattern.startswith("des.dump.{e}."))
            self.assertTrue(family.template.label_msgid)
            self.assertEqual(family.template.scope, "version")

    def test_no_value_has_a_default_but_the_discarded_flag(self) -> None:
        """RF-031-01, 02, 06 (D-6, D-7, D-8; plan 031 §5.2.2): **ningún valor por defecto** salvo ``discarded`` (falso); la distancia mínima a la cresta tampoco lleva un número: es
        HIPÓTESIS opcional que, si falta, toma la berma del perfil; el derrame, los topes y la cota máxima son HIPÓTESIS sin valor."""
        found = {item.pattern.rsplit(".", 1)[1]: item.template for item in params.DUMP_FAMILIES}
        self.assertEqual({name: t.default for name, t in found.items() if t.default is not None}, {"discarded": False})
        for name in ("priority", "profile", "spill_m", "closing", "metric", "max_crown_m", "target_volume_m3", "max_area_m2", "max_volume_m3", "min_crest_distance_m", "sinks", "kind", "layer"):
            self.assertIsNone(found[name].default, name)
        for name in ("spill_m", "max_area_m2", "max_volume_m3", "min_crest_distance_m"):
            self.assertEqual(found[name].kind, "HIPÓTESIS", name)
        for name in ("priority", "profile", "closing", "metric", "max_crown_m", "target_volume_m3"):
            self.assertEqual(found[name].kind, "ADOPTADO", name)
        self.assertIn("D-8", found["min_crest_distance_m"].source)
        self.assertIn("berma", found["min_crest_distance_m"].source)
        self.assertEqual(params.DUMP_ENTITY.template("closing").choices, ("capacity", "volume"))
        self.assertEqual(params.DUMP_ENTITY.template("metric").choices, ("exact", "chamfer5"))
        self.assertEqual(params.DUMP_ENTITY.template("kind").choices, ("exterior", "hole"))

    def test_what_is_required_and_what_is_optional(self) -> None:
        """RF-031-01, 02, 06, H-9: el tipo, la capa, la prioridad, el perfil, el derrame, el cierre y la métrica son obligatorios (sin valor se rechaza nombrando la clave); la cota
        máxima (obligatoria solo en un hueco, la pide quien valida con ``required=True``), el volumen objetivo, los topes, la distancia a la cresta y los sumideros, opcionales."""
        for name in ("max_crown_m", "target_volume_m3", "max_area_m2", "max_volume_m3", "min_crest_distance_m", "sinks", "support", "supports", "reason"):
            self.assertIn(name, params.DUMP_ENTITY.optional, name)
        for name in ("name", "kind", "layer", "start", "priority", "profile", "spill_m", "closing", "metric"):
            self.assertNotIn(name, params.DUMP_ENTITY.optional, name)
        for name in ("priority", "profile", "spill_m", "closing", "metric"):
            with self.assertRaises(messages.DesignError) as caught:
                check(name, None)
            self.assertEqual(caught.exception.code, "des.entity_param_missing")
            self.assertEqual(caught.exception.field, f"des.dump.dmp_001.{name}")
        self.assertIsNone(check("max_area_m2", None))
        self.assertIsNone(check("max_volume_m3", None))
        self.assertIsNone(check("min_crest_distance_m", None))
        with self.assertRaises(messages.DesignError) as caught:  # un hueco exige la cota máxima (H-9)
            check("max_crown_m", None, required=True)
        self.assertEqual(caught.exception.code, "des.entity_param_missing")

    def test_the_ranges(self) -> None:
        """RF-031-01, 02, 06 (plan 031 §5.2.2): la prioridad es un entero ≥ 1; el derrame ≥ 0; los topes y el volumen objetivo > 0; la distancia a la cresta > 0; la cota máxima sin
        tope aquí (la acota el terreno ± 1.000 m, que solo conoce el cálculo); NaN y el infinito se rechazan con la clave y el valor."""
        self.assertEqual(check("priority", 1), 1)
        self.assertEqual(check("priority", 12), 12)
        self.assertEqual(check("spill_m", 0), 0.0)
        self.assertEqual(check("spill_m", 12.5), 12.5)
        self.assertEqual(check("max_area_m2", 500000), 500000.0)
        self.assertEqual(check("max_volume_m3", 1e9), 1e9)
        self.assertEqual(check("target_volume_m3", 3.5), 3.5)
        self.assertEqual(check("min_crest_distance_m", 6), 6.0)
        self.assertEqual(check("max_crown_m", -12.5), -12.5)
        self.assertEqual(check("max_crown_m", 1234.5), 1234.5)
        for param, value in (("priority", 0), ("priority", -3), ("spill_m", -0.01), ("max_area_m2", 0), ("max_area_m2", -1.0), ("max_volume_m3", 0.0), ("target_volume_m3", 0),
                             ("target_volume_m3", -5.0), ("min_crest_distance_m", 0), ("spill_m", float("nan")), ("max_crown_m", float("inf")), ("max_crown_m", float("-inf")),
                             ("max_volume_m3", float("nan"))):
            with self.subTest(param=param, value=value), self.assertRaises(messages.DesignError) as caught:
                check(param, value)
            self.assertEqual(caught.exception.code, "des.entity_param_range")
            self.assertEqual(caught.exception.field, f"des.dump.dmp_001.{param}")
        for param, value in (("priority", 1.5), ("priority", 2.0), ("priority", True), ("spill_m", "12"), ("kind", 1)):
            with self.subTest(param=param, value=value), self.assertRaises(TypeError):
                check(param, value)
        for param, value in (("closing", "area"), ("metric", "manhattan"), ("kind", "interior")):
            with self.subTest(param=param, value=value), self.assertRaises(messages.DesignError) as caught:
                check(param, value)
            self.assertEqual(caught.exception.code, "des.entity_param_choice")
        self.assertEqual(check("closing", "volume"), "volume")
        self.assertEqual(check("metric", "chamfer5"), "chamfer5")

    def test_the_keys_go_by_the_code_of_the_dump(self) -> None:
        """RF-031-01 (ADR-0027; plan 031 §2.1): la clave de cada valor lleva el código ``DMP-nnn``, no el nombre de la persona: dos destinos que solo se distinguen por mayúsculas o
        tildes no se pisan; cada clave casa con una sola familia."""
        self.assertEqual(params.entity_key("DMP-001", "priority"), "des.dump.dmp_001.priority")
        self.assertEqual(params.entity_key("DMP-012", "min_crest_distance_m"), "des.dump.dmp_012.min_crest_distance_m")
        self.assertEqual(params.parse_entity_key("des.dump.dmp_001.max_crown_m"), ("DMP-001", "dump", "max_crown_m"))
        for item in params.DumpParam:
            key = params.entity_key("DMP-001", item)
            matching = [family.pattern for family in (*params.DUMP_FAMILIES, *params.DUMP_PERIOD_FAMILIES) if family.match(key) is not None]
            self.assertEqual(matching, [f"des.dump.{{e}}.{item.value}"], key)

    def test_the_minimum_distance_to_the_crest_is_the_berm_when_it_is_missing(self) -> None:
        """RF-031-05, D-8, H-12: sin valor, la distancia mínima del último banco parcial a la cresta es la berma ``B`` del perfil y **se enseña así** (HIPÓTESIS «sin confirmar»); con
        valor, el suyo; la berma y el valor, números positivos."""
        self.assertEqual(params.min_crest_distance(None, 6.0), (6.0, True))
        self.assertEqual(params.min_crest_distance(8.5, 6.0), (8.5, False))
        self.assertEqual(params.min_crest_distance(None, 10), (10.0, True))
        for value, berm in ((None, 0.0), (None, -1.0), (0.0, 6.0), (-2.0, 6.0), (float("nan"), 6.0), (None, float("nan"))):
            with self.subTest(value=value, berm=berm), self.assertRaises(ValueError):
                params.min_crest_distance(value, berm)


class DumpPeriodSupportTest(unittest.TestCase):
    """RF-031-18, D-11: el apoyo de un relleno de hueco **por periodo** (``des.dump.{e}.support.{p}``), por su nombre."""

    def test_the_family_and_the_key(self) -> None:
        self.assertEqual([item.pattern for item in params.DUMP_PERIOD_FAMILIES], ["des.dump.{e}.support.{p}"])
        family = params.DUMP_PERIOD_FAMILIES[0]
        self.assertEqual((family.template.value_type, family.template.default, family.template.scope), ("text", None, "version"))
        self.assertEqual(family.module, "des")
        key = params.dump_support_key("DMP-001", "p1")
        self.assertEqual(key, "des.dump.dmp_001.support.p1")
        self.assertIsNotNone(family.match(key))
        self.assertIsNone(family.match("des.dump.dmp_001.support"))
        self.assertIsNone(params.parse_entity_key(key))  # no es el valor de una entidad: la familia es de otra forma
        for bad in (("PLT-001", "p1"), ("PIT-001", "p1"), ("DMP-001", "P1"), ("DMP-001", ""), ("DMP-001", "1")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                params.dump_support_key(*bad)

    def test_no_pattern_is_repeated_among_the_families_of_des(self) -> None:
        found = [family.pattern for family in (*params.DUMP_FAMILIES, *params.DUMP_PERIOD_FAMILIES)]
        self.assertEqual((len(found), len(set(found))), (20, 20))
        other = {family.pattern for family in (*params.FAMILIES, *params.ENTITY_FAMILIES, *params.SUPPORTED_FAMILIES, *params.ROAD_FAMILIES, *params.ACCESS_FAMILIES, *params.PIT_FAMILIES,
                                                *params.PIT_SECTOR_FAMILIES, *params.ROAD_PROFILE_FAMILIES)}
        self.assertFalse(other & set(found))

    def test_registration_leaves_no_trace(self) -> None:
        """Principio 8: registrar y quitar las familias del destino deja ``core.params`` como estaba."""
        before = dict(core_params.FAMILIES)
        self.addCleanup(core_params.unregister_families, "des")
        core_params.register_families((*params.DUMP_FAMILIES, *params.DUMP_PERIOD_FAMILIES))
        found = core_params.definition(params.dump_support_key("DMP-001", "p1"))
        self.assertEqual((found.value_type, found.default), ("text", None))
        self.assertEqual(core_params.definition(params.entity_key("DMP-001", "priority")).minimum, 1)
        self.assertEqual(core_params.unregister_families("des"), 20)
        self.assertEqual(dict(core_params.FAMILIES), before)


class DumpLevelAndPriorityChecksTest(unittest.TestCase):
    """RF-031-02, RF-015-08: la cota máxima dentro de las del terreno ± 1.000 m y la prioridad distinta en la versión, con la capa, el destino, el campo y el valor."""

    def test_the_maximum_crown_is_within_the_terrain_plus_or_minus_one_thousand_metres(self) -> None:
        params.check_crown_level("Perímetros", "Escombrera", "DMP-001", 1500.0, low=1000.0, high=1100.0)  # dentro de [0; 2100]
        params.check_crown_level("Perímetros", "Escombrera", "DMP-001", 2100.0, low=1000.0, high=1100.0)  # en el borde
        params.check_crown_level("Perímetros", "Escombrera", "DMP-001", None, low=1000.0, high=1100.0)  # sin cota (opcional): nada que comprobar
        for value in (2100.5, -0.5, 9000.0):
            with self.subTest(value=value), self.assertRaises(messages.DesignError) as caught:
                params.check_crown_level("Perímetros", "Escombrera", "DMP-001", value, low=1000.0, high=1100.0)
            error = caught.exception
            self.assertEqual((error.code, error.field, error.value), ("des.dump_crown_range", "des.dump.dmp_001.max_crown_m", value))
            for needed in ("«Perímetros»", "«Escombrera»", "1.000"):
                self.assertIn(needed, error.text)
        with self.assertRaises(ValueError):
            params.check_crown_level("Perímetros", "Escombrera", "DMP-001", 1.0, low=1100.0, high=1000.0)
        with self.assertRaises(ValueError):
            params.check_crown_level("Perímetros", "Escombrera", "PLT-001", 1.0, low=1000.0, high=1100.0)

    def test_two_dumps_do_not_share_a_priority(self) -> None:
        """RF-031-02, H-8: no hay regla de empate; un repetido se rechaza nombrando la capa, los dos destinos, el campo y el valor; sin repetidos, nada."""
        params.check_priorities("Perímetros", [("DMP-001", "Norte", 1), ("DMP-002", "Sur", 2), ("DMP-003", "Este", 5)])
        params.check_priorities("Perímetros", [])
        with self.assertRaises(messages.DesignError) as caught:
            params.check_priorities("Perímetros", [("DMP-001", "Norte", 1), ("DMP-002", "Sur", 2), ("DMP-003", "Este", 2)])
        error = caught.exception
        self.assertEqual((error.code, error.field, error.value), ("des.dump_priority_repeated", "des.dump.dmp_003.priority", 2))
        for needed in ("«Perímetros»", "«Sur»", "«Este»", "1 se rellena primero"):
            self.assertIn(needed, error.text)
        for bad in (0, -1):
            with self.subTest(bad=bad), self.assertRaises(messages.DesignError) as caught:
                params.check_priorities("Perímetros", [("DMP-001", "A", bad)])
            self.assertEqual(caught.exception.code, "des.entity_param_range")
        for bad in (1.5, True, 2.0):
            with self.subTest(bad=bad), self.assertRaises(TypeError):
                params.check_priorities("Perímetros", [("DMP-001", "A", bad)])


class DumpFiguresTest(unittest.TestCase):
    """RF-031-19: las catorce cifras CALCULADO del destino y de su estado por periodo (plan 031 §5.2.3), con ``{"dump": código}`` en su ámbito."""

    DUMP = {
        "des.dump_volume_m3": ("m3", False), "des.dump_area_m2": ("m2", False), "des.dump_height_max_m": ("m", False), "des.dump_benches": ("-", False),
        "des.dump_capacity_m3": ("m3", False), "des.dump_crown_m": ("m", True), "des.dump_lost_area_m2": ("m2", False), "des.dump_lost_m3": ("m3", False),
        "des.dump_depressions": ("-", False), "des.dump_depression_m3": ("m3", False),
    }
    STAGE = {"des.stage_volume_m3": ("m3", False), "des.stage_area_m2": ("m2", False), "des.stage_height_max_m": ("m", False), "des.stage_crown_m": ("m", True)}

    def test_the_figures_in_their_order_with_their_unit_and_label(self) -> None:
        self.assertEqual([figure.key for figure in provenance.DUMP_FIGURES], list(self.DUMP))
        self.assertEqual([figure.key for figure in provenance.DUMP_STAGE_FIGURES], list(self.STAGE))
        table = i18n.load_messages()
        existing = {figure.key for figure in (*provenance.FIGURES, *provenance.QUARRY_FIGURES, *provenance.ENTITY_FIGURES, *provenance.SUPPORTED_FIGURES, *provenance.ROAD_FIGURES,
                                              *provenance.ACCESS_FIGURES, *provenance.PIT_FIGURES)}
        for figure in (*provenance.DUMP_FIGURES, *provenance.DUMP_STAGE_FIGURES):
            unit, negative = {**self.DUMP, **self.STAGE}[figure.key]
            with self.subTest(key=figure.key):
                self.assertIsInstance(figure, contract.FigureDef)
                self.assertEqual((figure.module, figure.unit, figure.allow_negative), ("des", unit, negative))
                self.assertNotIn(figure.key, existing)
                self.assertEqual(set(figure.label_msgid) & SPANISH_LETTERS, set(), "msgid en inglés")
                self.assertIn(figure.label_msgid, table)
                self.assertNotEqual(table[figure.label_msgid], figure.label_msgid)
        labels = [figure.label_msgid for figure in (*provenance.DUMP_FIGURES, *provenance.DUMP_STAGE_FIGURES, *provenance.PIT_FIGURES, *provenance.ENTITY_FIGURES)]
        self.assertEqual(len(labels), len(set(labels)), "etiquetas repetidas")

    def test_the_operation_types_declare_their_figures(self) -> None:
        by_name = provenance.OPERATION_TYPES_BY_NAME
        self.assertEqual([figure.key for figure in by_name["des.dump"].figures if figure.key.startswith("des.dump_")], list(self.DUMP))
        self.assertEqual([figure.key for figure in by_name["des.dump_stage"].figures], list(self.STAGE))

    def test_the_builder_gives_the_scope_of_the_dump_by_its_code(self) -> None:
        """Plan 031 §2.1 (errata del plan 022): sin el código del destino en el ámbito, dos destinos con el mismo nombre se pisarían al congelar; el ámbito es ``{"dump": código}``."""
        values: dict[str, float | None] = {figure.key: 1.0 for figure in provenance.DUMP_FIGURES}
        values["des.dump_benches"] = 12
        values["des.dump_depressions"] = 0
        values["des.dump_crown_m"] = -5.0
        values["des.dump_lost_m3"] = None  # sin restricciones dentro del perímetro no hay pérdida
        made = provenance.dump_figures("DMP-001", values)
        self.assertEqual(len(made), len(provenance.DUMP_FIGURES) - 1)
        self.assertEqual(made[0].key, "des.dump_volume_m3")
        for item in made:
            self.assertEqual(dict(item.scope), {"dump": "DMP-001"})
            self.assertTrue(math.isfinite(item.value))
        self.assertEqual({item.key: item.value for item in made}["des.dump_crown_m"], -5.0)
        self.assertEqual({item.key: item.unit for item in made}["des.dump_benches"], "-")
        self.assertEqual(provenance.dump_figure_scope("DMP-002"), {"dump": "DMP-002"})
        self.assertEqual(provenance.dump_figure_scope("DMP-002", period="p3"), {"dump": "DMP-002", "period": "p3"})
        with self.assertRaises(ValueError):
            provenance.dump_figures("DMP-001", {**values, "des.dump_otra": 1.0})
        with self.assertRaises(ValueError):
            provenance.dump_figures("DMP-001", {**values, "des.dump_volume_m3": -1.0})
        with self.assertRaises(ValueError):
            provenance.dump_figures("PLT-001", values)
        with self.assertRaises(ValueError):
            provenance.dump_figures("DMP-001", {**values, "des.dump_benches": 1.5})
        short = dict(values)
        del short["des.dump_area_m2"]
        with self.assertRaises(ValueError):
            provenance.dump_figures("DMP-001", short)
        with self.assertRaises(ValueError):
            provenance.dump_figure_scope("dmp-001")

    def test_the_capacity_of_a_hole_carries_its_period(self) -> None:
        """RF-031-18, RF-031-19: la capacidad de un relleno de hueco es una cifra por periodo (``{"dump": código, "period": p}``), al final del periodo (H-7)."""
        made = provenance.dump_capacity_figures("DMP-003", {"p1": 0.0, "p2": 53760.0, "p3": 108800.0})
        self.assertEqual([(item.key, item.value, dict(item.scope)) for item in made], [
            ("des.dump_capacity_m3", 0.0, {"dump": "DMP-003", "period": "p1"}), ("des.dump_capacity_m3", 53760.0, {"dump": "DMP-003", "period": "p2"}),
            ("des.dump_capacity_m3", 108800.0, {"dump": "DMP-003", "period": "p3"})])
        with self.assertRaises(ValueError):
            provenance.dump_capacity_figures("DMP-003", {"p1": -1.0})
        with self.assertRaises(ValueError):
            provenance.dump_capacity_figures("DMP-003", {"P1": 1.0})

    def test_the_stage_figures_carry_the_dump_and_the_period(self) -> None:
        """RF-031-17, RF-031-19: el estado de un destino al final de un periodo, ``{"dump": código, "period": p}``; la cota de coronación admite negativos y las demás no."""
        values: dict[str, float | None] = {"des.stage_volume_m3": 1234.5, "des.stage_area_m2": 800.0, "des.stage_height_max_m": 12.0, "des.stage_crown_m": -2.5}
        made = provenance.dump_stage_figures("DMP-001", "p2", values)
        self.assertEqual([item.key for item in made], list(self.STAGE))
        for item in made:
            self.assertEqual(dict(item.scope), {"dump": "DMP-001", "period": "p2"})
        with self.assertRaises(ValueError):
            provenance.dump_stage_figures("DMP-001", "p2", {**values, "des.stage_volume_m3": -1.0})
        with self.assertRaises(ValueError):
            provenance.dump_stage_figures("DMP-001", "P2", values)

    def test_no_figure_holds_nan_or_infinity(self) -> None:
        """RF-031-19 (principio 2): ninguna cifra del destino ni del estado se guarda con NaN o infinito (los constructores los rechazan) y las que no admiten negativos, tampoco."""
        values: dict[str, float | None] = {figure.key: 1.0 for figure in provenance.DUMP_FIGURES}
        for key in values:
            for bad in (math.nan, math.inf, -math.inf):
                with self.subTest(key=key, value=bad), self.assertRaises(ValueError):
                    provenance.dump_figures("DMP-001", {**values, key: bad})
        stage: dict[str, float | None] = {figure.key: 1.0 for figure in provenance.DUMP_STAGE_FIGURES}
        for key in stage:
            for bad in (math.nan, math.inf):
                with self.subTest(key=key, value=bad), self.assertRaises(ValueError):
                    provenance.dump_stage_figures("DMP-001", "p1", {**stage, key: bad})


# Plan 031 §5.4 (A1 a A13), RF-031-02, 05, 06, 07, 08, 18, 23, 24 y UI-09: el código y su gravedad; ninguno más con el prefijo ``des.dump_`` (nada sin traducir ni sin probar).
CODES: dict[str, str] = {
    "des.dump_declared_reason": "note", "des.dump_support_removed": "note",
    "des.dump_perimeter_cut": "error", "des.dump_perimeter_empty": "error", "des.dump_perimeter_outside": "error", "des.dump_overlap": "error", "des.dump_overlap_layers": "error", "des.dump_profile_incomplete": "error",
    "des.dump_priority_repeated": "error", "des.dump_crown_below_support": "error", "des.dump_crown_missing": "error", "des.dump_crown_range": "error",
    "des.dump_closing_target": "error", "des.dump_support_tin": "error", "des.dump_crs_mismatch": "error", "des.dump_hole_support_missing": "error",
    "des.dump_close_over_capacity": "error", "des.dump_close_dead_zone": "error", "des.dump_close_no_convergence": "error", "des.dump_stage_over_capacity": "error",
    "des.dump_stage_balance_missing": "error",
    "des.dump_spill_overlap": "warning", "des.dump_cap_area": "warning", "des.dump_cap_volume": "warning", "des.dump_outside_fill": "warning", "des.dump_cap_unset": "warning",
    "des.dump_crest_default": "warning", "des.dump_lost_zone": "warning", "des.dump_lost_zones_capped": "warning", "des.dump_depression": "warning",
    "des.dump_stage_over_cut": "warning",
    "des.dump_hole_capacity_end": "note", "des.dump_stage_empty": "note",
}
# Los que no llevan ``{value}``: lo que avisan es otra cosa que un valor rechazado (un destino sin nada, una nota de ficha).
NO_VALUE = {"des.dump_declared_reason", "des.dump_support_removed", "des.dump_hole_capacity_end", "des.dump_stage_empty", "des.dump_stage_balance_missing", "des.dump_hole_support_missing",
            "des.dump_spill_overlap", "des.dump_cap_unset"}


class DumpMessagesTest(unittest.TestCase):
    """RF-031-02, 05, 06, 07, 08, 18, 24 (UI-09; principio 10): cada rechazo, aviso y hallazgo del destino, en los dos idiomas y con los marcadores que dice."""

    def test_codes_and_severity(self) -> None:
        found = {message.code: message.severity for message in messages.CATALOG if message.code.startswith("des.dump_")}
        self.assertEqual(found, CODES)
        for code, severity in CODES.items():
            self.assertEqual(messages.MESSAGES[code].severity, severity)

    def test_both_languages_with_the_same_placeholders(self) -> None:
        """Principio 10, UI-09 (objeto, campo, valor y salida): el ``msgid`` en inglés (sin letras del español) y el español, con los mismos marcadores con nombre; el valor que se
        rechaza o se avisa es ``{value}``; un rechazo dice qué hacer (otra oración o dos puntos); ninguno enseña un marcador sin sustituir, ``nan`` ni ``inf`` con valores finitos."""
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
                if message.severity == "error":
                    self.assertTrue(re.search(r"[:;] |\. [A-ZÁÉÍÓÚ]", message.es), "un rechazo dice qué hacer")

    def test_the_rejections_of_rf_031_02_name_the_layer_the_dump_the_field_and_the_value(self) -> None:
        """RF-031-02 (como RF-015-08): perímetro que se corta, sin área o sin celdas, fuera de la rejilla, dos destinos que se solapan, perfil incompleto, prioridad repetida, cota
        máxima por debajo del apoyo y un hueco sin cota máxima: el texto en español nombra la capa, el destino, el campo y el valor."""
        for code in ("des.dump_perimeter_cut", "des.dump_perimeter_empty", "des.dump_perimeter_outside", "des.dump_overlap", "des.dump_overlap_layers", "des.dump_profile_incomplete",
                     "des.dump_priority_repeated", "des.dump_crown_below_support", "des.dump_crown_missing", "des.dump_crown_range"):
            names = i18n.placeholders(messages.MESSAGES[code].es)
            with self.subTest(code=code):
                self.assertLessEqual({"layer", "dump", "field", "value"}, names)
        error = messages.DesignError("des.dump_overlap", obj="Destino «Norte»", field="perímetro", value=1250.5, layer="Perímetros", dump="Norte", other="Sur")
        self.assertEqual((error.code, error.obj, error.field, error.value), ("des.dump_overlap", "Destino «Norte»", "perímetro", 1250.5))
        for needed in ("«Perímetros»", "«Norte»", "«Sur»", "1250,5 m²"):
            self.assertIn(needed, error.text)
        with self.assertRaises(ValueError):  # un aviso no se lanza
            messages.DesignError("des.dump_cap_area", obj="Destino", field="área", value=1.0)

    def test_the_caps_name_the_dump_the_figure_the_cap_and_the_place(self) -> None:
        """RF-031-06 (D-7): el aviso de un tope superado dice el destino, la cifra, el tope y el lugar, y que sin confirmación no se crea; el tope que falta se dice."""
        for code in ("des.dump_cap_area", "des.dump_cap_volume", "des.dump_outside_fill"):
            self.assertLessEqual({"dump", "value", "limit", "place"}, i18n.placeholders(messages.MESSAGES[code].es), code)
        text = messages.render("des.dump_cap_area", dump="Norte", value=612000.0, limit=500000.0, place="(500 100; 4 400 200)")
        for needed in ("«Norte»", "612000", "500000", "m²", "(500 100; 4 400 200)", "confirm"):
            self.assertIn(needed, text if needed != "confirm" else messages.render("des.dump_cap_area", language="en", dump="N", value=1, limit=1, place="p"))
        self.assertIn("no se comprueba", messages.render("des.dump_cap_unset", dump="Norte", field="tope de área"))

    def test_the_closing_rejections_say_the_nearest_reachable_volumes(self) -> None:
        """RF-031-05 (H-11, D-9): un volumen mayor que la capacidad se rechaza con la capacidad; en la «zona muerta» (distancia mínima mayor que la berma) se rechaza con **los dos
        volúmenes alcanzables más próximos** y no se elige ninguno."""
        over = messages.render("des.dump_close_over_capacity", dump="Norte", value=900000.0, capacity=603879.1)
        for needed in ("«Norte»", "900000", "603879,1", "m³"):
            self.assertIn(needed, over)
        dead = messages.render("des.dump_close_dead_zone", dump="Norte", value=500000.0, lower=480000.0, upper=520000.0, distance=9.0, berm=5.0)
        for needed in ("«Norte»", "500000", "480000", "520000", "9", "5 m"):
            self.assertIn(needed, dead)
        self.assertIn("no elige", dead.lower())

    def test_the_findings_give_their_area_volume_and_place(self) -> None:
        """RF-031-07, 08, 24: una depresión creada dice su área, su volumen, su cota de desborde y su lugar; la capacidad perdida por una zona, su área y su capacidad total y marginal; el
        destino que pisa el corte de un periodo posterior, el periodo, el área, el volumen y el lugar."""
        depression = messages.render("des.dump_depression", dump="Norte", value=1944.0, area=540.0, spill_level=1008.0, place="(500 100; 4 400 200)")
        for needed in ("«Norte»", "1944", "540", "1008", "(500 100; 4 400 200)", "m³", "m²"):
            self.assertIn(needed, depression)
        lost = messages.render("des.dump_lost_zone", dump="Norte", zone="Huerta", value=1200.0, alone=168294.0, marginal=56093.0, place="(500 100; 4 400 200)")
        for needed in ("«Norte»", "«Huerta»", "1200", "168294", "56093"):
            self.assertIn(needed, lost)
        cut = messages.render("des.dump_stage_over_cut", dump="Norte", period="P2", later="P3", value=3400.0, volume=9100.0, place="(500 100; 4 400 200)")
        for needed in ("«Norte»", "«P2»", "«P3»", "3400", "9100"):
            self.assertIn(needed, cut)
        self.assertEqual(messages.MESSAGES["des.dump_stage_over_cut"].severity, "warning")

    def test_the_default_distance_is_said_as_unconfirmed(self) -> None:
        """RF-031-05, D-8, H-12 (UI-03): sin valor, la distancia mínima a la cresta es la berma del perfil y el aviso la enseña como «sin confirmar»."""
        es = messages.render("des.dump_crest_default", dump="Norte", value=6.0)
        en = messages.render("des.dump_crest_default", language="en", dump="Norte", value=6.0)
        self.assertIn("sin confirmar", es)
        self.assertIn("berma", es)
        self.assertIn("unconfirmed", en)

    def test_the_hole_note_says_when_the_capacity_counts(self) -> None:
        """RF-031-18 (H-7): la capacidad de un hueco cuenta al final del periodo."""
        self.assertIn("al final del periodo", messages.render("des.dump_hole_capacity_end", dump="Hueco"))
        self.assertIn("end of the period", messages.render("des.dump_hole_capacity_end", language="en", dump="Hueco"))


if __name__ == "__main__":
    unittest.main()
