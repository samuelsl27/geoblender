# SPDX-License-Identifier: GPL-3.0-or-later
"""Textos, idiomas y formatos de las fases y los avances en la interfaz (spec 022, T53; RF-022-03, RF-022-04, RF-022-05, RF-022-08, RF-022-22; hallazgos A-2, A-4 y A-6; UI-07, UI-08, UI-09, UI-34).

Con la extensión habilitada en ``blender -b`` (sin proyecto; lo que no necesita uno está en ``tests/unit/reserves/test_plan_texts.py``):

- (a) un ``ResError`` (el rechazo de una regla tecleada que ya vale otra cosa) se muestra **en el idioma de Geoblender** con ``error_text`` (antes, el texto en español siempre);
- (b) el diálogo de las fases lo dice con **el rótulo del campo** («Dilatación de las marcas (m)»), nunca con la clave del parámetro (UI-08), en español y en inglés;
- (c) ``typed_number`` lee «250.000» como 250 000 en una magnitud grande y sigue leyendo 250 en los campos de diseño; un agrupado que no es de tres se rechaza **diciendo por qué**;
- (d) el área mínima del diálogo admite el punto de miles;
- (e) el panel y el aviso de capacidad escriben los m² con dos decimales y los m³ con uno, en los dos idiomas.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import unittest
from types import ModuleType, SimpleNamespace

from tests.support import blender_ext
from tests.support import ui_strings as us
from tests.support.blender_ext import module_name

THIN = chr(0x202F)


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class PlanTextsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        for name, module in (("des", "bl.ops.des"), ("session", "bl.ops.core_provenance"), ("res_plan", "bl.ops.res_plan"), ("panels", "bl.ui.plan_panels"), ("messages", "reserves.messages"),
                             ("i18n", "core.i18n"), ("figures", "reserves.advance_figures")):
            setattr(cls, name, _module(module))

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def conflict(self) -> Exception:
        return self.messages.ResError("res.phase_rule_in_version", obj="Partición de fases «phs_001»", field="dilation_m", value="res.phases.phs_001.dilation_m", stored=12.5, wanted=10.0,
                                      unit="m")

    def test_a_a_res_error_is_shown_in_the_language_of_geoblender(self) -> None:
        """RF-022-02, UI-34: ``error_text`` de un ``ResError`` da el texto en el idioma activo (con las cifras a la manera de cada idioma), no siempre el español."""
        error = self.conflict()
        self.assertIn("ya vale 12,5 m", self.session.error_text(error))
        self.i18n.set_language("en")
        shown = self.session.error_text(error)
        self.assertIn("is already 12.5 m", shown)
        self.assertIn("Parameters", shown)
        self.assertNotIn("Parámetros", shown)

    def test_b_the_dialog_says_the_label_of_the_field_and_never_the_key(self) -> None:
        """RF-022-02, UI-08, UI-09: «Definir fases…» sustituye la clave del parámetro por el rótulo del campo del diálogo y dice lo guardado, lo escrito y la salida, en los dos idiomas."""
        dialog = self.res_plan.GEOBLENDER_OT_res_define_phases
        for language, label, wanted in (("es", "Dilatación de las marcas (m)", "ha escrito 10 m"), ("en", "Dilation of the marks (m)", "you wrote 10 m")):
            self.i18n.set_language(language)
            text = dialog._error_text(SimpleNamespace(), self.conflict())
            with self.subTest(language=language):
                self.assertIn(label, text)
                self.assertIn(wanted, text)
                self.assertNotIn("res.phases", text)
                self.assertEqual(us.violations(text), [], text)

    def test_c_typed_number_reads_thousands_where_the_field_says_so(self) -> None:
        """RF-022-08, UI-07, UI-09: «250.000» son 250 000 con ``thousands``, «1.234,5» mil doscientos treinta y cuatro y medio, y sin él se lee como siempre (250); «12.34,5» se rechaza diciendo
        que los miles no agrupan de tres, y «abc», que no es un número, con el campo y lo tecleado."""
        typed = self.des.typed_number
        self.assertEqual(typed("250.000", "Producción", thousands=True), 250_000.0)
        self.assertEqual(typed("1.234,5", "Producción", thousands=True), 1_234.5)
        self.assertEqual(typed(" 250 000 ", "Producción", thousands=True), 250_000.0)
        self.assertEqual(typed("250.000", "Altura"), 250.0, "los campos de diseño no admiten miles: como siempre")
        self.assertIsNone(typed("  ", "Producción", thousands=True))
        with self.assertRaises(self.des.ProfileFormError) as grouping:
            typed("12.34,5", "Producción", thousands=True)
        self.assertIn("12.34,5", str(grouping.exception))
        self.assertIn("Producción", str(grouping.exception))
        self.assertIn("grupos de tres cifras", str(grouping.exception))
        with self.assertRaises(self.des.ProfileFormError) as number:
            typed("abc", "Producción", thousands=True)
        self.assertIn("no es un número", str(number.exception))

    def test_d_the_minimum_area_of_the_dialog_takes_the_thousands_point_and_the_others_do_not(self) -> None:
        """RF-022-02, RF-022-08: «1.000» en el área mínima son 1000 m²; la dilatación sigue leyendo coma o punto decimal («2.5» son 2,5)."""
        rules = self.res_plan.RULES
        values = {prop: "" for prop, _param, _label in rules}
        values.update(dilation="2.5", min_area="1.000")
        fake = SimpleNamespace(MAIN_RULES=("dilation_m", "min_area_m2"), ADVANCED_RULES=(), **values)
        found = self.res_plan._PhasesCommand._typed_rules(fake)
        self.assertEqual(found, {"dilation_m": 2.5, "min_area_m2": 1000.0})

    def test_e_the_panel_and_the_capacity_warning_write_areas_with_two_decimals_and_volumes_with_one(self) -> None:
        """RF-022-20, RF-022-22, UI-07: ``plan_panels.quantity`` y el aviso corto de capacidad usan el formato único de R-50 (m² con dos decimales, m³ con uno), en los dos idiomas."""
        finding = self.figures._finding(SimpleNamespace(period="a2", cum_waste_swollen_m3=49_538.123456789, capacity_m3=16_000.0, declared=True, deficit_m3=33_538.123456789), "Año 2")
        self.assertEqual(self.panels.quantity(2.8, "m2").replace(THIN, " "), "2,80 m²")
        self.assertEqual(self.panels.capacity_text(finding).replace(THIN, " "), "«Año 2»: déficit de 33 538,1 m³ de estéril esponjado (49 538,1 m³ frente a una capacidad de 16 000,0 m³)")
        self.i18n.set_language("en")
        self.assertEqual(self.panels.quantity(2.8, "m2"), "2.80 m²")
        self.assertEqual(self.panels.capacity_text(finding), "«Año 2»: deficit of 33,538.1 m³ of swollen waste (49,538.1 m³ against a capacity of 16,000.0 m³)")


if __name__ == "__main__":
    unittest.main()
