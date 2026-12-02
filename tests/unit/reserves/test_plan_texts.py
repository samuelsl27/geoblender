# SPDX-License-Identifier: GPL-3.0-or-later
"""Textos, idiomas y formatos de las fases y los avances (spec 022, T53; RF-022-03, RF-022-04, RF-022-05, RF-022-22, RF-022-30; hallazgos A-2, A-4 y A-6 de la verificación; UI-07, UI-08, UI-09, UI-34).

Sin proyecto (lo de Blender, en ``tests/blender/test_plan_texts.py``; la ficha con proyecto, en ``milestone_advance_card.py``):

- **A-2 · «?» en los mensajes.** ``ResError(field=…)`` pasa el campo como argumento del error, no como marcador del texto: un mensaje con ``{field}`` salía con «?» (``res.phase_mark_invalid``,
  ``res.advance_contour_invalid``). Un mensaje de «falta un valor» dice la clave en los dos idiomas.
- **A-2 · lo tecleado que choca con lo guardado** es un ``ResError`` con su código (se muestra en el idioma de Geoblender), no un ``ValueError`` con el texto solo en español.
- **A-2 · los hallazgos guardados** (``res_pfn_``, ``res_afn_``) llevan su texto solo en español (es la capa para QGIS): la ficha enseña **el hallazgo con el tipo, de quién es y lo que mide** en el idioma
  de Geoblender, como la ventana de hallazgos.
- **A-4 · un formato por magnitud.** m² con dos decimales y m³ con uno (``core.magnitudes``, UI-07) en todo R-50, también en el texto del dominio del déficit de capacidad (que salía con los decimales de
  la cifra exacta).
- **A-6 · la ficha genérica** de una cifra de las fases no enseña el código de la partición (UI-08).
- **A-4 · «250.000»**: lo tecleado en una magnitud grande admite el punto de miles en español.
"""

from __future__ import annotations

import re
import unittest
from types import SimpleNamespace

from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered

messages = import_geoblender("reserves.messages")
phases_model = import_geoblender("reserves.phases_model")
phases_store = import_geoblender("reserves.phases_store")
params = import_geoblender("reserves.params")
plan_model = import_geoblender("reserves.plan_model")
plan_findings = import_geoblender("reserves.plan_findings")
plan_format = import_geoblender("reserves.plan_format")
advance_figures = import_geoblender("reserves.advance_figures")
provenance = import_geoblender("reserves.provenance")
figures = import_geoblender("core.provenance.figures")
params_model = import_geoblender("core.params.model")
magnitudes = import_geoblender("core.magnitudes")
i18n = import_geoblender("core.i18n")

THIN = chr(0x202F)


def plain(text: str) -> str:
    return text.replace(THIN, " ")


class _Language(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(i18n.set_language, i18n.language())
        i18n.set_language("es")


class FieldMarkerTest(_Language):
    """A-2: ``{field}`` se rellena con el campo del error, en los dos idiomas, y nunca sale «?»."""

    def test_a_every_error_whose_text_has_a_field_marker_shows_the_field(self) -> None:
        """RF-022-01, RF-022-10, UI-09, UI-34: ``ResError(code, obj, field=…)`` con un mensaje que lleva ``{field}`` (la entidad de una capa de marcas que no vale, el contorno fijado que no es de un
        frente) dice el campo en español y en inglés, también al mostrarlo de nuevo desde ``values`` (como hace la interfaz con el idioma de Geoblender)."""
        checked = 0
        for message in messages.CATALOG:
            placeholders = i18n.placeholders(message.es)
            if message.severity != "error" or "field" not in placeholders:
                continue
            others = {name: "x" for name in placeholders if name not in ("field", "value")}
            error = messages.ResError(message.code, obj="Objeto", field="el-campo", value="el-valor", **others)
            checked += 1
            with self.subTest(code=message.code):
                self.assertIn("el-campo", error.text)
                self.assertNotIn("?", error.text)
                for language in ("es", "en"):
                    shown = messages.render(message.code, language=language, **error.values)
                    self.assertIn("el-campo", shown)
                    self.assertNotIn("?", shown)
        self.assertGreaterEqual(checked, 2, "res.phase_mark_invalid y res.advance_contour_invalid, al menos")

    def test_b_the_field_given_by_the_caller_in_the_values_wins_and_a_message_without_the_marker_keeps_its_values(self) -> None:
        """Compatibilidad: un mensaje sin ``{field}`` no gana el campo en sus ``values`` (la prueba de T26 compara el diccionario entero) y un ``field=`` explícito en los valores no se pisa."""
        error = messages.ResError("res.advance_share_sum", obj="Plan «Cantera»", field="res.plan.cantera.share.oeste.a2", value=99.5, period="A2")
        self.assertEqual(error.values, {"value": 99.5, "period": "A2"})

    def test_c_a_missing_value_says_the_key_in_both_languages_when_it_comes_from_the_rules(self) -> None:
        """RF-022-02, RF-022-03, UI-09: la regla que falta, por el camino real (``PhaseRules.require``), sale con la clave de su parámetro y sin «?» en español y en inglés."""
        with self.assertRaises(messages.ResError) as raised:
            phases_model.PhaseRules(dilation_m=1.0).require("phs_001", "dilation_m", "extension_m")
        error = raised.exception
        key = params.phase_key("phs_001", "extension_m")
        for language in ("es", "en"):
            shown = messages.render(error.code, language=language, **error.values)
            self.assertIn(key, shown)
            self.assertNotIn("?", shown)
        self.assertIn("The rule", messages.render(error.code, language="en", **error.values))
        self.assertIn("La regla", error.text)


class TypedRuleConflictTest(_Language):
    """A-2: una regla tecleada distinta de la guardada se rechaza con un error de Geoblender que se puede mostrar en los dos idiomas."""

    def conflict(self, origin: str, *, stored: float = 12.0, wanted: float = 10.0) -> object:
        key = params.phase_key("phs_001", "dilation_m")
        values = {key: phases_store.RuleValue(key, stored, "m", "HIPÓTESIS", origin)}
        with self.assertRaises(messages.ResError) as raised:
            phases_store._apply_typed(values, "phs_001", {"dilation_m": wanted})
        return raised.exception

    def test_a_a_typed_value_different_from_the_one_of_the_version_is_a_res_error_with_both_values(self) -> None:
        """RF-022-02, UI-09, UI-34: ``res.phase_rule_in_version`` dice la regla, lo guardado, lo escrito y la salida, en español y en inglés (las cifras con la coma o el punto del idioma)."""
        error = self.conflict("version", stored=12.5, wanted=10.0)
        self.assertEqual(error.code, "res.phase_rule_in_version")
        key = params.phase_key("phs_001", "dilation_m")
        es = messages.render(error.code, language="es", **error.values)
        en = messages.render(error.code, language="en", **error.values)
        self.assertEqual(es, error.text)
        for text in (es, en):
            self.assertIn(key, text)
            self.assertNotIn("?", text)
            self.assertNotIn("{", text)
        self.assertIn("12,5", es)
        self.assertIn("12.5", en)
        self.assertIn("versión", es)
        self.assertIn("Parámetros", es)
        self.assertIn("version", en)
        self.assertIn("Parameters", en)
        self.assertEqual(re.findall(r"[ÁÉÍÓÚáéíóúñ]", en), [], "el inglés no lleva letras del español")

    def test_b_the_one_of_the_project_has_its_own_message_and_the_same_value_is_accepted(self) -> None:
        """RF-022-02: una regla del proyecto dice «el proyecto»; el mismo valor que el guardado no es un conflicto."""
        error = self.conflict("project")
        self.assertEqual(error.code, "res.phase_rule_in_project")
        self.assertIn("proyecto", error.text)
        self.assertIn("project", messages.render(error.code, language="en", **error.values))
        key = params.phase_key("phs_001", "dilation_m")
        values = {key: phases_store.RuleValue(key, 12.0, "m", "HIPÓTESIS", "version")}
        phases_store._apply_typed(values, "phs_001", {"dilation_m": 12.0})
        self.assertEqual(values[key].origin, "version")


class FindingTextTest(_Language):
    """A-2: la ficha enseña el hallazgo guardado en el idioma de Geoblender (tipo, de quién es y lo que mide), no el texto guardado, que es solo español."""

    GAP = phases_model.PhaseFinding("res.phase_gap", phase="A", other="B", place=(700_011.0, 4_400_109.5), area_m2=5.75, values={"value": "5,75", "place": "x", "phases": "A, B"})
    WALL = plan_model.AdvanceFinding("res.advance_wall", "a2", "f1", place=(700_011.0, 4_400_109.5), length_m=10.0, max_diff_m=4.5, values={"advance": "Año 2", "place": "x", "value": "87", "face": "75"})

    def test_a_the_card_text_is_the_type_the_owner_and_the_magnitudes_in_each_language(self) -> None:
        """RF-022-04, RF-022-30, UI-07, UI-34: «Hueco · A, B · Área 5,75 m²» y «Gap · A, B · Area 5.75 m²»; la pared del avance, con los nombres de la persona, su longitud y su diferencia."""
        gap = plan_findings.phase_entry(self.GAP)
        wall = plan_findings.advance_entry(self.WALL, {"a2": "Año 2"}, {"f1": "Frente oeste"})
        self.assertEqual(plain(gap.card_text), "Hueco · A, B · Área 5,75 m²")
        self.assertEqual(plain(wall.card_text), "Pared · Año 2 · Frente oeste · Longitud 10,00 m · Diferencia máxima 4,50 m")
        i18n.set_language("en")
        self.assertEqual(gap.card_text, "Gap · A, B · Area 5.75 m²")
        self.assertEqual(wall.card_text, "Wall · Año 2 · Frente oeste · Length 10.00 m · Maximum difference 4.50 m")
        for entry in (gap, wall):
            self.assertNotIn("res.", entry.card_text)


class FormatTest(_Language):
    """A-4: un formato por magnitud en todo R-50."""

    def test_a_area_has_two_decimals_and_volume_one_with_their_unit(self) -> None:
        """RF-022-22, UI-07: ``plan_format.quantity_text`` escribe los m² con dos decimales y los m³ con uno (``core.magnitudes``), las toneladas y las relaciones con los de la 011 y un valor pequeño no
        se pierde («0,85 m²», no «1 m²»)."""
        self.assertEqual(plain(plan_format.quantity_text(6.35, "m2")), "6,35 m²")
        self.assertEqual(plain(plan_format.quantity_text(0.85, "m2")), "0,85 m²")
        self.assertEqual(plain(plan_format.quantity_text(340_700.05, "m2")), "340 700,05 m²")
        self.assertEqual(plain(plan_format.quantity_text(33_538.4, "m3")), "33 538,4 m³")
        self.assertEqual(plain(plan_format.quantity_text(6_208_945.84, "m3")), "6 208 945,8 m³")
        self.assertEqual(plain(plan_format.quantity_text(1_234.6, "t")), "1 235 t")
        self.assertEqual(plan_format.quantity_text(1.5712, "m3/m3").replace(THIN, " "), "1,57 m³/m³")
        i18n.set_language("en")
        self.assertEqual(plan_format.quantity_text(33_538.4, "m3"), "33,538.4 m³")
        self.assertEqual(plan_format.quantity_text(6.35, "m2"), "6.35 m²")

    def test_b_it_is_the_one_of_core_magnitudes_for_areas_and_volumes(self) -> None:
        """UI-07: el formato de R-50 para m² y m³ es el de ``core.magnitudes`` (el de los campos y las etiquetas de la interfaz), no uno propio de la 022."""
        for value in (0.0, 0.85, 1234.5678, -987654.321):
            for language in ("es", "en"):
                i18n.set_language(language)
                with self.subTest(value=value, language=language):
                    self.assertEqual(plan_format.quantity_text(value, "m2"), magnitudes.format("area", value))
                    self.assertEqual(plan_format.quantity_text(value, "m3"), magnitudes.format("volume", value))

    def test_c_the_findings_use_it_too(self) -> None:
        """RF-022-04, RF-022-20, UI-07: el área y el volumen de un hallazgo y la comprobación de la partición salen con el mismo formato (la ventana de hallazgos y la ficha dicen igual)."""
        deficit = plan_model.AdvanceFinding("res.advance_capacity_deficit", "a2", volume_m3=33_538.44, values={"period": "Año 2", "waste": 49_538.4, "capacity": 16_000.0, "value": 33_538.4})
        entry = plan_findings.advance_entry(deficit, {"a2": "Año 2"}, {})
        self.assertEqual(plain(" ".join(entry.magnitudes)), "Volumen 33 538,4 m³")
        check = plan_findings.PartitionCheck(3, 30_000.0, 30_000.5)
        self.assertIn("30 000,00 m²", plain(check.text))

    def test_d_the_capacity_deficit_of_the_domain_has_no_extra_decimals(self) -> None:
        """RF-022-20, UI-07: el texto de ``res.advance_capacity_deficit`` (el del dominio: la ficha, el CSV y la ventana) escribe los m³ con su formato, no con los decimales de la cifra exacta
        (``49538.123456789``), en español y en inglés; ``res.advance_no_capacity``, igual."""
        capacity = SimpleNamespace(period="a2", cum_waste_swollen_m3=49_538.123456789, capacity_m3=16_000.0, declared=True, deficit_m3=33_538.123456789)
        finding = advance_figures._finding(capacity, "Año 2")
        self.assertEqual(plain(finding.text("es")), "En el periodo «Año 2» el estéril esponjado, 49 538,1 m³, pasa de la capacidad del relleno y de la escombrera, 16 000,0 m³: déficit de 33 538,1 m³. El plan se puede crear igualmente.")
        self.assertEqual(finding.text("en"), "In the period «Año 2» the swollen waste, 49,538.1 m³, passes the capacity of the fill and the dump, 16,000.0 m³: deficit of 33,538.1 m³. The plan can still be created.")
        self.assertAlmostEqual(float(finding.values["value"]), 33_538.123456789, places=6, msg="el dato no se redondea: solo su presentación")
        nothing = advance_figures._finding(SimpleNamespace(period="a2", cum_waste_swollen_m3=1_000.04, capacity_m3=0.0, declared=False, deficit_m3=1_000.04), "Año 2")
        self.assertIn("1 000,0 m³", plain(nothing.text("es")))

    def test_e_the_volume_of_a_geometric_finding_has_one_decimal(self) -> None:
        """RF-022-18, UI-07: el volumen de «relleno sin declarar» sale con el formato del volumen (un decimal) y el área con el suyo (dos), en el idioma pedido y no en el que había al calcular."""
        advance_run = import_geoblender("reserves.advance_run")
        item = SimpleNamespace(kind="mdt_rises", place=(700_000.0, 4_400_000.0), area_m2=12.345, volume_m3=6.789, max_diff_m=0.5, length_m=None)
        period = SimpleNamespace(code="a1", shown="Año 1")
        found = advance_run.advance_finding(item, period, "f1", face_tolerance_deg=1.0)
        self.assertIn("12,35 m²", plain(found.text("es")))
        self.assertIn("6,8 m³", plain(found.text("es")))
        self.assertIn("12.35 m²", found.text("en"))
        self.assertIn("6.8 m³", found.text("en"))


class GenericCardTest(_Language):
    """A-6: la ficha genérica no enseña el código de la partición."""

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(registered(*provenance.PLAN_FIGURES))  # lo que registra la extensión al habilitarse

    def record(self, key: str, scope: dict[str, str]) -> object:
        return figures.FigureRecord("uid", key, "Área de la fase", 340_700.05, "m2", params_model.ParamKind.CALCULADO, "op", None, None, scope, "k", "2026-11-28T10:00:00+00:00")

    def test_a_the_partition_code_is_not_part_of_the_text_of_a_figure_of_the_phases(self) -> None:
        """RF-022-30, UI-08: «Área de la fase · F1 = 340 700,05 m²», sin «phs_01», en español y en inglés; lo que se guarda (el ámbito con el código, A-3) no cambia."""
        scope = {"phase": "F1", "partition": "phs_01"}
        record = self.record("res.phase_area_m2", scope)
        for language in ("es", "en"):
            text = record.text(language=language)
            with self.subTest(language=language):
                self.assertNotIn("phs_01", text)
                self.assertIn("F1", text)
        self.assertEqual(plain(record.text(language="en")), "Area of the phase · F1 = 340,700.05 m²")
        self.assertEqual(dict(record.scope), scope)
        self.assertEqual(record.scope_json, '{"partition":"phs_01","phase":"F1"}')

    def test_b_the_area_of_the_whole_partition_and_the_figures_of_other_modules_are_not_touched(self) -> None:
        """RF-022-30: sin fase, la cifra del recinto no enseña ningún ámbito; una cifra de otro módulo, con su ámbito, sigue como era."""
        whole = self.record("res.phases_area_m2", {"partition": "phs_01"})
        self.assertNotIn("phs_01", whole.text(language="es"))
        self.assertNotIn("·", whole.text(language="es"))
        other = self.record("res.cut_m3", {"cubication": "Corta A"})
        self.assertIn("Corta A", other.text(language="es"))

    def test_c_every_figure_of_the_phases_declares_the_scope_it_hides(self) -> None:
        """RF-022-25, UI-08: las cifras de las fases (``res.phase_*`` y ``res.phases_*``) declaran ``partition`` entre las claves de ámbito que no se enseñan."""
        phase_keys = [item.key for item in provenance.PLAN_FIGURES if item.key.startswith(("res.phase_", "res.phases_"))]
        self.assertGreaterEqual(len(phase_keys), 5)
        for item in provenance.PLAN_FIGURES:
            if item.key in phase_keys:
                with self.subTest(key=item.key):
                    self.assertIn("partition", item.hidden_scope)


class TypedNumberTest(_Language):
    """A-4: «250.000» y las magnitudes grandes tecleadas."""

    def read(self, text: str, language: str = "es", *, thousands: bool = True) -> float:
        i18n.set_language(language)
        return magnitudes.parse_typed(text, thousands=thousands)

    def test_a_spanish_thousands_point_and_decimal_comma(self) -> None:
        """RF-022-08, UI-07 (ley de Postel): «250.000» son doscientos cincuenta mil, «1.234.567» un millón y pico, «1.234,5» mil doscientos treinta y cuatro y medio, «250,5» doscientos cincuenta y medio."""
        cases = {"250.000": 250_000.0, "1.234.567": 1_234_567.0, "1.234,5": 1_234.5, "250,5": 250.5, "250": 250.0, "250 000": 250_000.0, "1 234,5": 1_234.5, "  12.500  ": 12_500.0,
                 "-1.500": -1_500.0, "+1.500": 1_500.0, "0,125": 0.125, "250,000": 250.0}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.read(text), expected)

    def test_b_a_dot_that_cannot_be_a_group_is_a_decimal_point(self) -> None:
        """UI-07: con una sola coma o un punto que no agrupa de tres, se lee como la persona lo escribió: «250.5» y «1.25» son decimales, «0.125» y «0.500» también (no hay grupo con cero delante),
        «1234.567» (cuatro cifras antes del punto) también."""
        cases = {"250.5": 250.5, "1.25": 1.25, "0.125": 0.125, "0.500": 0.5, "1234.567": 1234.567, "12.3456": 12.3456, "1.5": 1.5}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.read(text), expected)

    def test_c_both_marks_the_last_one_is_the_decimal_and_the_other_groups_by_three(self) -> None:
        """UI-07: con los dos signos, el último es el decimal y el otro agrupa de tres: «1.234,56» y «1,234.56» son 1234,56; «12.34,5» o «1,2345.6» no, y se rechazan."""
        self.assertEqual(self.read("1.234,56"), 1_234.56)
        self.assertEqual(self.read("1,234.56"), 1_234.56)
        for bad in ("12.34,5", "1,2345.6", "1.234.5", "1..234", "1.234,5,6", "1,5,6", ".", ",", "1.2.3", "abc", "1e5x", "12.", "--1"):
            with self.subTest(text=bad), self.assertRaises(ValueError):
                self.read(bad)

    def test_d_english_mirrors_it(self) -> None:
        """UI-34: con Geoblender en inglés, el punto es el decimal y la coma agrupa: «250,000» son 250 000, «1,234.5» son 1234,5 y «250.000» son 250."""
        self.assertEqual(self.read("250,000", "en"), 250_000.0)
        self.assertEqual(self.read("1,234.5", "en"), 1_234.5)
        self.assertEqual(self.read("250.000", "en"), 250.0)
        self.assertEqual(self.read("1,5", "en"), 1.5)

    def test_e_without_thousands_it_is_what_it_was(self) -> None:
        """Compatibilidad con el diseño (013): sin ``thousands``, coma o punto decimal y nada más («250.000» sigue siendo 250: sus campos no admiten miles)."""
        self.assertEqual(self.read("250.000", thousands=False), 250.0)
        self.assertEqual(self.read("1,5", thousands=False), 1.5)
        with self.assertRaises(ValueError):
            self.read("1.234,5", thousands=False)

    def test_f_a_wrong_text_says_why(self) -> None:
        """UI-09: el rechazo es un ``ValueError`` con el texto tal cual y dice si el fallo es la agrupación («12.34,5») o que no es un número («abc»)."""
        with self.assertRaises(ValueError) as grouping:
            self.read("12.34,5")
        self.assertIn("grouping", str(grouping.exception))
        with self.assertRaises(ValueError) as number:
            self.read("abc")
        self.assertIn("number", str(number.exception))


if __name__ == "__main__":
    unittest.main()
