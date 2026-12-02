# SPDX-License-Identifier: GPL-3.0-or-later
"""El diálogo de «Escombrera por tongadas…» sin proyecto (spec 031, T29; HU-031-1; RF-031-01, RF-031-02, RF-031-06, RF-031-22; plan 031 §5.3.3 y §5.5; UI-01 a UI-04, UI-06 a UI-09, UI-15, UI-19, UI-21, UI-24, UI-28).

Lo que no necesita un proyecto (el que lo necesita —calcular, crear, Esc, la vista previa— está en ``milestone_dump_dialog``, paso «hito», P-15):

- **La clase y sus propiedades** (a): la orden es real, del catálogo, de ``des.dump``, con la puerta de la procedencia, los pasos con Esc y el ``poll`` de la 028; todas sus propiedades tienen **nombre y
  descripción**, ninguna con una clave interna a la vista; los decimales son texto (regla 4); la prioridad, un entero; lo oculto no tiene nombre; el cierre por defecto es la **capacidad máxima** (lo reversible,
  UI-21) y «Avanzado» parte plegado.
- **Cabe en la ventana** (b): el diálogo plegado mide menos de 1001 px a las tres escalas efectivas (modelo de ``tests/support/dialog_height.py``, UI-01) —también el de un relleno de hueco y el cierre a un volumen— y,
  desplegado, a 1,0 y a 1,25; ninguna etiqueta se corta a 1,0, 1,25 y 1,5556 ni en español ni en inglés (``label_px``, UI-28), y el idioma conmutado cambia el diálogo entero (UI-34).
- **Lo pedido** (c): lo escrito es la ``DumpRequest`` que arma el dominio, con coma o con punto decimal; lo que falta o no es un número se rechaza con su campo y lo tecleado (UI-09), sin escribir nada.
- **El resumen** (d): las cifras con **un formato por magnitud** (UI-07), cada hallazgo en ámbar y **sin ninguna clave interna** (UI-08: un tope sin declarar dice el nombre del parámetro), el tope superado con su cifra y
  su tope (UI-15), el recorte a las filas del diálogo (UI-01) y el coste en segundos dicho antes (UI-24).
- **Lo que comparten las vistas previas** (e): al activarse la de diseño se quita la de los destinos (comparten el resumen y la esquina de la leyenda).

Se ejecuta con ``tools/run_blender_tests.py`` (sin pantalla: se dibuja en un diseño falso).
"""

import importlib
import sys
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender.test_ui_labels_cut import SCALES, cut_labels
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support.blender_ext import module_name
from tests.support.fake_layout import draw, operator_self

DESIGN = "geoblender.des_design_waste_dump"
HIDDEN = ("confirm", "in_steps", "preview", "confirm_caps", "show_more")
PROPERTIES = frozenset({
    "name", "kind", "layer", "name_pick", "name_field", "group", "profile", "priority", "start", "spill", "closing", "target_volume", "periods", "max_crown", "max_area", "max_volume", "min_crest",
    "sinks", "metric", "cap_reason"})
STRINGS = ("name", "name_field", "group", "spill", "target_volume", "periods", "max_crown", "max_area", "max_volume", "min_crest", "cap_reason")
"""Las propiedades de texto: los decimales (regla 4: nada de float32), los nombres y la lista de los apoyos de cada periodo."""
FORBIDDEN = ("des.dump", "geoblender.", "des_", "_m3", "_m2", "DMP-", "msgid", "spill_m", "max_crown_m", "target_volume_m3")
"""Lo que nunca sale en un texto visible (UI-08): ni un identificador, ni una clave de parámetro, ni un código."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class DumpDialogTest(unittest.TestCase):
    """La extensión habilitada una vez, sin proyecto abierto."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.commands = _module("bl.ui.commands")
        cls.i18n = _module("core.i18n")
        cls.labels = _module("bl.ui.labels")
        cls.panels = _module("bl.ui.dump_panels")
        cls.des_panels = _module("bl.ui.des_panels")
        cls.des_dump = _module("bl.ops.des_dump")
        cls.des_ops = _module("bl.ops.des")
        cls.model = _module("design.dump_model")
        cls.store = _module("design.dump_store")
        cls.session = _module("bl.ops.core_provenance")

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    @property
    def cls(self) -> Any:
        return self.commands.registered_class(DESIGN)

    def fake(self, **values: Any) -> Any:
        """El operador de mentira con todas las propiedades del diálogo en su valor de partida y lo que se dé."""
        shown: dict[str, Any] = {
            "name": "Escombrera 1", "kind": "exterior", "layer": "gis_fea_perimetros", "name_pick": "none", "name_field": "", "group": "", "profile": "perfil_dump", "priority": 1,
            "start": "gis_dtm_terreno", "spill": "", "closing": "capacity", "target_volume": "", "periods": "", "max_crown": "", "max_area": "", "max_volume": "", "min_crest": "",
            "sinks": "none", "metric": "exact", "cap_reason": "", "confirm": False, "in_steps": False, "preview": False, "confirm_caps": False, "show_more": False}
        return operator_self(self.cls, report=lambda kind, text: None, properties=SimpleNamespace(is_property_set=lambda name: False), **{**shown, **values})

    # --- a: la clase y sus propiedades ----------------------------------------------------------

    def test_a_the_order_is_real_and_its_properties_speak_the_language_of_the_person(self) -> None:
        """UI-06, UI-08, UI-21 (T29): «Escombrera por tongadas…» es una orden real de ``des.dump`` (la puerta de la procedencia, los pasos con Esc, el ``poll`` con su motivo, las vistas previas que
        quita al cancelar); sus propiedades tienen nombre y descripción y ninguna deja ver una clave interna; los decimales son texto y la prioridad un entero; lo oculto no tiene nombre; el cierre parte en
        «capacidad máxima» y «Avanzado» plegado."""
        cls = self.cls
        self.assertIsNotNone(cls)
        self.assertFalse(self.commands.is_provisional(cls))
        self.assertIn(cls, self.des_dump.classes)
        self.assertTrue(issubclass(cls, self.session.ProvenanceAwareOperator))
        self.assertTrue(issubclass(cls, self.des_dump.StatefulCommand))
        for base in ("_StepsModal",):
            self.assertTrue(issubclass(cls, getattr(_module("bl.ops.core"), base)), base)
        for base in ("_ChainsEntityLayer", "_CreatesInSteps", "_CalculateAndCreate"):
            self.assertTrue(issubclass(cls, getattr(self.des_ops, base)), base)
        self.assertTrue(issubclass(cls, self.des_dump._ClearsDumpPreview))
        self.assertEqual((cls.bl_idname, cls.provenance_op_type, cls.bl_options, cls.COMMAND), (DESIGN, "des.dump", {"REGISTER"}, DESIGN))
        self.assertEqual(cls.STEP_BUDGET_S, 0.05)
        self.assertIn(DESIGN, _module("design.provenance").OPERATION_TYPES_BY_NAME["des.dump"].commands)
        command = self.commands.catalog().commands[DESIGN]
        self.assertEqual((command.label_es, command.module, command.kind), ("Escombrera por tongadas…", "des", "operator"))
        annotated = {name for name in cls.__annotations__ if name not in HIDDEN}
        self.assertEqual(annotated, PROPERTIES)
        for prop in sorted(PROPERTIES):
            with self.subTest(propiedad=prop):
                keywords = cls.__annotations__[prop].keywords
                self.assertTrue(keywords["name"] and keywords["description"])
                for text in (keywords["name"], keywords["description"]):
                    for forbidden in FORBIDDEN:
                        self.assertNotIn(forbidden, text, f"UI-08: «{text}»")
        for prop in HIDDEN:
            keywords = cls.__annotations__[prop].keywords
            if prop == "show_more":  # se ve («Avanzado») y tiene su tooltip
                self.assertEqual(keywords["name"], "Avanzado")  # registrada ya en español
                self.assertTrue(keywords["description"])
                self.assertFalse(keywords["default"])
                continue
            self.assertNotIn("name", keywords, prop)
        for prop in STRINGS:
            self.assertIs(cls.__annotations__[prop].function, bpy.props.StringProperty, prop)
        self.assertIs(cls.__annotations__["priority"].function, bpy.props.IntProperty)
        self.assertEqual(cls.__annotations__["priority"].keywords["min"], 1)
        self.assertEqual(cls.__annotations__["closing"].keywords["default"], "capacity", "UI-21: lo preseleccionado es lo reversible")
        self.assertEqual(cls.__annotations__["kind"].keywords["default"], "exterior")
        for items in (self.des_dump.DESIGN_KIND_ITEMS, self.des_dump.DESIGN_CLOSING_ITEMS, self.des_dump.DESIGN_METRIC_ITEMS):
            for _identifier, label, about in items:
                for forbidden in FORBIDDEN:
                    self.assertNotIn(forbidden, label + about)

    # --- b: cabe en la ventana y ninguna etiqueta se corta ---------------------------------------

    def test_b_the_dialog_fits_the_window_at_the_three_scales_and_folds_what_is_rarely_touched(self) -> None:
        """UI-01, UI-02 (T29; la comprobación en pantalla es del H3): el diálogo plegado mide menos de 1001 px a 1,0, 1,25 y 1,5556 —la escombrera, el relleno de hueco y el cierre a un volumen—; **lo avanzado va
        plegado** (el grupo, la cota máxima, los topes, la distancia, los sumideros y la métrica) y se enseña si ya tiene un valor; desplegado cabe a 1,0 y a 1,25; los botones de «Calcular» y «Cancelar» son los de
        Blender, fuera del modelo (100 px)."""
        folded_texts = ("Grupo de polígonos", "Tope del área (m²)", "Tope del volumen (m³)", "Distancia a la cresta (m)", "Sumideros", "Métrica de distancia")
        for label, values in (("escombrera", {}), ("hueco", {"kind": "hole"}), ("a un volumen", {"closing": "volume"}), ("hueco a un volumen", {"kind": "hole", "closing": "volume"})):
            with self.subTest(diálogo=label):
                shown = draw(self.cls, bpy.context, **{**self.fake().__dict__, **values})
                self.assertEqual(dh.misfits(dh.height(shown)), [], f"{dh.height(shown)} px")
                texts = shown.texts()
                for hidden in folded_texts:
                    self.assertNotIn(hidden, texts)
                self.assertIn("Avanzado", texts)
                self.assertTrue([item for item in shown.items if item.target == "show_more"])
        opened = draw(self.cls, bpy.context, **{**self.fake().__dict__, "show_more": True})
        for shown_text in folded_texts:
            self.assertIn(shown_text, opened.texts())
        self.assertLessEqual(dh.height(opened) * 1.25, dh.WINDOW_PX, f"desplegado: {dh.height(opened)} px")
        for field, value in (("group", "Norte"), ("max_area", "1000"), ("min_crest", "8"), ("sinks", "gis_fea_balsa"), ("metric", "chamfer5"), ("max_crown", "1020")):
            with self.subTest(campo=field):
                held = draw(self.cls, bpy.context, **{**self.fake().__dict__, field: value})
                self.assertIn("Grupo de polígonos" if field != "max_crown" else "Cota máxima de coronación (m)", held.texts(), "lo escrito en un campo plegado se enseña")

    def test_c_no_label_is_cut_at_the_three_scales_in_the_two_languages(self) -> None:
        """UI-28, UI-34 (T29): ninguna etiqueta del diálogo se corta con «…» a 1,0, 1,25 y 1,5556 (``label_px`` frente al ancho del diálogo, a cada escala) en español y en inglés; con el idioma conmutado el
        diálogo cambia entero y sin mezclas (ni «Cancel» ni un rótulo en inglés en español)."""
        width = self.labels.dialog_width(self.des_dump.DIALOG_WIDTH)
        seen: dict[str, list[str]] = {}
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for values in ({}, {"kind": "hole", "closing": "volume", "show_more": True}):
                for scale in SCALES:
                    with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                        shown = draw(self.cls, bpy.context, **{**self.fake().__dict__, **values})
                    self.assertEqual(cut_labels(shown, width, self.labels.label_px, (scale,)), [], (language, scale))
                seen.setdefault(language, []).extend(shown.texts())
        for text in ("Capa de perímetros", "Derrame admitido (m)", "Prioridad (1 se rellena primero)", "Superficie de apoyo", "Vista previa", "Cierre"):
            self.assertIn(text, seen["es"])
            self.assertNotIn(text, seen["en"])
        for text in ("Perimeter layer", "Admitted spill (m)", "Priority (1 is filled first)", "Support surface", "Preview", "Closing"):
            self.assertIn(text, seen["en"])
            self.assertNotIn(text, seen["es"])
        for language, texts in seen.items():
            for text in texts:
                for forbidden in FORBIDDEN:
                    self.assertNotIn(forbidden, text, f"UI-08 ({language}): «{text}»")

    def test_d_the_dialog_says_the_hypotheses_once_and_the_cost_before_calculating(self) -> None:
        """UI-03, UI-09, UI-24 (T29): el derrame, los topes y la distancia a la cresta son HIPÓTESIS sin valor por defecto y el diálogo lo dice **una vez**; el coste en segundos de calcular, antes de empezar; y
        «Vista previa» es **un botón** de la misma orden con ``preview`` (UI-12), no una casilla."""
        self.panels._CHOICES.cost = "El cálculo tarda unos 11 s con la rejilla de este proyecto (3 155 600 celdas); Esc lo cancela"
        self.addCleanup(setattr, self.panels._CHOICES, "cost", "")
        shown = draw(self.cls, bpy.context, **self.fake().__dict__)
        texts = shown.texts()
        hypothesis = [text for text in texts if "hipótesis sin valor por defecto" in text]
        self.assertEqual(len(hypothesis), 1, texts)
        self.assertTrue([text for text in texts if "El cálculo tarda unos 11 s" in text])
        preview = [item for item in shown.items if item.kind == "operator" and item.target == DESIGN]
        self.assertEqual(len(preview), 1)
        self.assertEqual(preview[0].text, "Vista previa")
        self.assertTrue(preview[0].properties.preview)
        self.assertTrue(preview[0].properties.in_steps, "lo que se prepara va por pasos, con su avance y Esc (RF-031-23)")
        self.assertEqual(preview[0].operator_context, "EXEC_DEFAULT")
        self.assertEqual(preview[0].properties.name, "Escombrera 1", "la vista previa lleva todo lo pedido")

    def test_e_the_confirmation_names_the_button_with_verb_and_object_and_asks_the_reason_only_for_a_cap(self) -> None:
        """UI-15, UI-19 (T29): la ventana de crear dice «Crear destino» (o «Crear destino con N avisos»); con un tope superado, «Confirmar y crear destino» y pide **el motivo** (la única pregunta además de descartar);
        sin tope, no hay campo de motivo."""
        cls = self.cls
        held = SimpleNamespace(needs_cap_confirmation=False, warnings=lambda: ())
        self.assertEqual(cls._confirm_text(self.fake(), held), "Crear destino")
        self.assertEqual(cls._confirm_text(self.fake(), SimpleNamespace(needs_cap_confirmation=False, warnings=lambda: ("a",))), "Crear destino con 1 aviso")
        self.assertEqual(cls._confirm_text(self.fake(), SimpleNamespace(needs_cap_confirmation=False, warnings=lambda: ("a", "b", "c"))), "Crear destino con 3 avisos")
        self.assertEqual(cls._confirm_text(self.fake(), SimpleNamespace(needs_cap_confirmation=True, warnings=lambda: ("a",))), "Confirmar y crear destino")
        self.i18n.set_language("en")
        self.assertEqual(cls._confirm_text(self.fake(), SimpleNamespace(needs_cap_confirmation=True, warnings=lambda: ())), "Confirm and create dump")
        self.i18n.set_language("es")
        plain = draw(cls, bpy.context, **{**self.fake().__dict__, "confirm": True})
        self.assertFalse([item for item in plain.items if item.target == "cap_reason"])
        asked = draw(cls, bpy.context, **{**self.fake().__dict__, "confirm": True, "confirm_caps": True})
        self.assertEqual([item.text for item in asked.items if item.target == "cap_reason"], ["Motivo de la confirmación"])

    # --- c: lo pedido -------------------------------------------------------------------------------

    def test_f_the_request_of_the_dialog(self) -> None:
        """RF-031-01, RF-031-02 (T29): lo pedido en el diálogo es la ``DumpRequest`` que arma el dominio, sin calcular ni escribir nada: el nombre sin espacios, el derrame y los topes con coma o con punto (y con el
        punto de miles en m² y m³), la cota máxima, la distancia a la cresta, los sumideros y, en un hueco, los apoyos de cada periodo; lo que no se pide es ``None`` (D-6 a D-8: sin valor por defecto)."""
        cls = self.cls
        asked = cls._request(self.fake(name=" Escombrera norte ", spill="12,5", closing="volume", target_volume="1.500.000", max_crown="1.020,5".replace(".", ""), max_area="250.000", max_volume="3000000",
                                       min_crest="6.5", sinks="gis_fea_balsa", group="Norte", name_pick="nombre", priority=3, metric="chamfer5"))
        self.assertIsInstance(asked, self.store.DumpRequest)
        self.assertEqual((asked.name, asked.layer, asked.kind, asked.profile, asked.priority, asked.spill_m, asked.closing, asked.metric),
                         ("Escombrera norte", "gis_fea_perimetros", "exterior", "perfil_dump", 3, 12.5, "volume", "chamfer5"))
        self.assertEqual((asked.start, asked.group, asked.name_field, asked.sinks), ("gis_dtm_terreno", "Norte", "nombre", "gis_fea_balsa"))
        self.assertEqual((asked.target_volume_m3, asked.max_crown_m, asked.max_area_m2, asked.max_volume_m3, asked.min_crest_distance_m), (1_500_000.0, 1020.5, 250_000.0, 3_000_000.0, 6.5))
        plain = cls._request(self.fake(spill="0", target_volume="999", sinks="none", name_pick="none"))
        self.assertEqual((plain.max_crown_m, plain.max_area_m2, plain.max_volume_m3, plain.min_crest_distance_m, plain.sinks, plain.group, plain.name_field, plain.support, plain.period_supports),
                         (None, None, None, None, None, None, None, None, ()), "lo que no se pide es None: lo resuelve el dominio")
        self.assertIsNone(plain.target_volume_m3, "el volumen solo cuenta con el cierre a un volumen")
        self.assertEqual(plain.spill_m, 0.0)

    def test_g_what_is_missing_or_is_not_a_number_is_refused_with_its_field_and_what_was_typed(self) -> None:
        """RF-031-02, UI-09 (T29): sin nombre, sin capa, sin perfil, sin superficie de apoyo o sin derrame, o con un número que no lo es, el diálogo se niega **diciendo el campo y lo tecleado** y no escribe nada;
        el derrame **no tiene valor por defecto** (D-6: vacío no es 0)."""
        form_error = self.des_ops.ProfileFormError
        for changes, text in (({"name": "  "}, "Escriba el nombre del destino"), ({"layer": "none"}, "Elija la capa de perímetros del destino"), ({"profile": "none"}, "Elija el perfil de banco del destino"),
                              ({"start": "none"}, "Elija la superficie de apoyo del destino"), ({"spill": ""}, "Escriba el derrame admitido en metros"),
                              ({"spill": "abc"}, "«abc» no es un número (campo «Derrame admitido (m)»)"), ({"spill": "0", "max_area": "mucho"}, "«mucho» no es un número (campo «Tope del área (m²)»)"),
                              ({"spill": "0", "closing": "volume", "target_volume": "1,5,3"}, "no es un número")):
            with self.subTest(cambios=changes):
                with self.assertRaises(form_error) as caught:
                    self.cls._request(self.fake(**{"spill": "5", **changes}))
                self.assertIn(text, str(caught.exception))
        with mock.patch.object(self.des_dump, "_surface_ids", return_value={"excavación feb": "gis_dtm_feb", "gis_dtm_ene": "gis_dtm_ene"}):
            held = self.cls._request(self.fake(spill="0", kind="hole", periods="feb=Excavación feb; ene = gis_dtm_ene", max_crown="1010"))
            self.assertEqual(held.period_supports, (("feb", "gis_dtm_feb"), ("ene", "gis_dtm_ene")))
            for periods, text in (("feb", "periodo=superficie"), ("feb=Otra", "«Otra» no es una superficie del proyecto")):
                with self.assertRaises(form_error) as caught:
                    self.cls._request(self.fake(spill="0", kind="hole", periods=periods))
                self.assertIn(text, str(caught.exception))
            self.assertEqual(self.cls._request(self.fake(spill="0", kind="exterior", periods="feb=lo que sea")).period_supports, (), "un destino exterior no tiene apoyos por periodo")

    # --- d: el resumen -----------------------------------------------------------------------------

    def summary_of(self, findings: tuple[Any, ...] = (), notices: tuple[Any, ...] = ()) -> Any:
        """Un resumen de ``DumpSummary`` con cifras de ejemplo y esos hallazgos, como lo deja «Calcular»: lo que recibe ``summary_lines``."""
        summary = self.store.DumpSummary("Escombrera norte", "DMP-001", "V01", "exterior", "perfil_dump", (), 1_234_567.4, 98_765.2, 31.0, 4, 1_500_000.0, 1031.0, tuple(findings), (), ())
        return SimpleNamespace(name="Escombrera norte", summary=summary, outcome=SimpleNamespace(notices=tuple(notices)))

    def test_h_the_summary_writes_one_format_per_magnitude_and_no_internal_key(self) -> None:
        """RF-031-19, UI-07, UI-08, UI-09 (T29): el resumen dice el destino, su tipo y sus bancos; el volumen y el área sin decimales y con miles; la altura y la cota con dos; la capacidad; y cada hallazgo **en ámbar**
        y con el formato de la ficha, sin una clave interna: un tope sin declarar dice **el nombre** del parámetro, y el tope superado, la cifra y el tope; en los dos idiomas."""
        model = self.model
        cap = model.DumpFinding("des.dump_cap_area", "DMP-001", place=(700_100.0, 4_400_100.0), value=98_765.2, limit=50_000.0, area_m2=98_765.2,
                                values={"dump": "Escombrera norte", "value": 98765.2, "limit": 50000.0, "place": "700100.0, 4400100.0"})
        unset = model.DumpFinding("des.dump_cap_unset", "DMP-001", values={"dump": "Escombrera norte", "field": "des.dump.dmp_001.max_volume_m3"})
        calc = self.summary_of((cap, unset))
        thin = self.i18n.THIN_SPACE
        lines = self.panels.summary_lines(calc)
        head = lines[:3]
        self.assertEqual([alert for _text, alert in head], [False, False, False])
        self.assertEqual(head[0][0], "Destino «Escombrera norte» · Escombrera exterior · perfil «perfil_dump»: 4 bancos")
        self.assertEqual(head[1][0], f"Relleno de 1{thin}234{thin}567 m³ en 98{thin}765 m² · hasta 31,00 m de altura")
        self.assertEqual(head[2][0], f"Capacidad de 1{thin}500{thin}000 m³ · coronación a 1{thin}031,00 m")
        alerts = [text for text, alert in lines[3:] if alert]
        self.assertEqual(len(alerts), 2, lines)
        self.assertIn(f"98{thin}765", alerts[0])
        self.assertIn(f"50{thin}000", alerts[0])
        self.assertIn("sin confirmación no se crea", alerts[0])
        self.assertIn("«Tope del volumen que mueve el destino»", alerts[1], "el nombre del parámetro, no su clave")
        for text, _alert in lines:
            for forbidden in ("des.dump", "max_volume_m3", "{", "}"):
                self.assertNotIn(forbidden, text)
        self.i18n.set_language("en")
        english = self.panels.summary_lines(calc)
        self.assertEqual(english[0][0], "Dump «Escombrera norte» · Exterior waste dump · profile «perfil_dump»: 4 benches")
        self.assertEqual(english[1][0], "Fill 1,234,567 m³ in 98,765 m² · up to 31.00 m high")
        self.assertIn("98,765", english[3][0])
        self.assertNotIn("des.dump.dmp_001", english[4][0])

    def test_i_the_summary_in_the_dialog_is_cut_to_the_rows_that_fit_and_the_report_keeps_all(self) -> None:
        """UI-01, UI-09 (T29): con muchos hallazgos el resumen **del diálogo** se recorta a ``SUMMARY_ROWS`` filas (las cifras siempre; después las alertas y, si caben, las notas; una línea dice cuántas faltan:
        «Crear destino» y «Cancelar» a la vista a las tres escalas) y el del informe de la orden los lleva todos."""
        model, des_panels = self.model, self.des_panels
        many = tuple(model.DumpFinding("des.dump_depression", "DMP-001", place=(700_000.0 + index, 4_400_000.0), area_m2=100.0 + index, volume_m3=500.0 + index, value=500.0 + index,
                                       values={"dump": "Escombrera norte", "value": 500.0 + index, "area": 100.0 + index, "spill_level": 1001.5, "place": f"{700000 + index}.0, 4400000.0"})
                     for index in range(30))
        calc = self.summary_of(many)
        full = self.panels.summary_lines(calc)
        cut = self.panels.summary_lines(calc, dialog=True)
        self.assertEqual(len(full), 3 + 30)
        rows = sum(des_panels._dialog_rows(text, alert) for text, alert in cut)
        self.assertLessEqual(rows, self.panels.SUMMARY_ROWS + 2, f"{rows} filas")
        self.assertEqual(cut[:3], full[:3], "las cifras, siempre")
        self.assertIn("líneas más del resumen", cut[-1][0])
        self.assertFalse(cut[-1][1])
        calm = self.summary_of(many[:2])
        self.assertEqual(self.panels.summary_lines(calm, dialog=True), self.panels.summary_lines(calm), "dentro del tope, el mismo")

    def test_j_the_cost_is_said_in_seconds_before_calculating(self) -> None:
        """UI-24, UI-10 (T29): lo que cuesta calcular se dice **antes de empezar** y en segundos, según las celdas de la rejilla del proyecto (una de 3,2 M celdas, unos 11 s; una pequeña, «menos de
        1 s»), con Esc dicho; sin proyecto, nada."""
        def project(size: float, step: float) -> Any:
            window = SimpleNamespace(xmin=700_000.0, ymin=4_400_000.0, xmax=700_000.0 + size, ymax=4_400_000.0 + size)
            return SimpleNamespace(record=SimpleNamespace(window=window, grid_step_m=step))

        thin = self.i18n.THIN_SPACE
        self.assertEqual(self.panels.cost_text(SimpleNamespace(record=None)), "")
        big = self.panels.cost_text(project(1790.0, 1.0))
        self.assertEqual(big, f"El cálculo tarda unos 11 s con la rejilla de este proyecto (3{thin}204{thin}100 celdas); Esc lo cancela")
        small = self.panels.cost_text(project(400.0, 2.0))
        self.assertEqual(small, "El cálculo tarda menos de 1 s con la rejilla de este proyecto; Esc lo cancela")
        self.i18n.set_language("en")
        self.assertEqual(self.panels.cost_text(project(400.0, 2.0)), "Computing takes less than 1 s on the grid of this project; Esc cancels it")
        self.assertEqual(self.panels.cost_text(project(1790.0, 1.0)), "Computing takes about 11 s on the grid of this project (3,204,100 cells); Esc cancels it")

    def test_k_without_a_project_the_lists_say_why_they_are_empty(self) -> None:
        """UI-13, UI-04 (T29): sin proyecto, las listas del diálogo no están vacías y dicen por qué («No hay capas de polígonos en el proyecto», «No hay perfiles de banco…»), con la opción «ninguna» de los sumideros;
        nunca un campo en blanco que haya que teclear."""
        self.panels._fixed()
        self.assertEqual([item[0] for item in self.panels.layer_items(None, None)], ["none"])
        self.assertIn("polígonos", self.panels.layer_items(None, None)[0][2])
        self.assertEqual([item[0] for item in self.panels.profile_items(None, None)], ["none"])
        self.assertEqual([item[0] for item in self.panels.sink_items(None, None)], ["none"])
        self.assertEqual([item[0] for item in self.panels.field_items(SimpleNamespace(layer="otra"), None)], ["none"])

    # --- e: las vistas previas ----------------------------------------------------------------------

    def test_l_enabling_the_design_preview_removes_the_dump_preview(self) -> None:
        """RF-031-21, UI-11, UI-12 (T27, hallazgo de la T27; T29): las vistas previas comparten el resumen y la esquina de la leyenda, así que al activarse **la de diseño** se quita la de los destinos (y la de una
        entidad y la del plan ya lo hacían al revés)."""
        design_draw = _module("bl.draw.design")
        key = f"{design_draw.__package__}.dump"
        fake = mock.Mock()
        with mock.patch.dict(sys.modules, {key: fake}):
            design_draw._entity_off()
        fake.disable.assert_called_once_with()
        with mock.patch.dict(sys.modules, {key: None}):  # no importada: nada que quitar
            design_draw._entity_off()

    def test_m_cancelling_and_escape_remove_the_dump_preview(self) -> None:
        """RF-031-21, UI-16 (T29): cancelar la orden (su diálogo o su ventana de crear) quita la vista previa de los destinos y descarta lo calculado; Esc a mitad del cálculo la quita también
        (``_ClearsDumpPreview`` va antes de ``_StepsModal`` en las bases); sin la vista previa importada, no se importa."""
        cls = self.cls
        calls: list[str] = []
        loaded = SimpleNamespace(disable=lambda: calls.append("off"))
        draw_key = f"{_module('bl.ops').__name__.rsplit('.', 1)[0]}.draw.dump"
        with mock.patch.dict(sys.modules, {draw_key: loaded}), mock.patch.object(self.des_ops, "discard_calculation") as discard:
            cls.cancel(self.fake(confirm=True), bpy.context)
        self.assertEqual(calls, ["off"])
        discard.assert_called_once_with()
        order = cls.__mro__
        self.assertLess(order.index(self.des_dump._ClearsDumpPreview), order.index(_module("bl.ops.core")._StepsModal))
        self.assertIn("_stop", vars(self.des_dump._ClearsDumpPreview))
        with mock.patch.dict(sys.modules, {draw_key: None}):
            self.des_dump._dump_preview_off()  # no importada: nada que quitar, y no la importa
        self.assertEqual(calls, ["off"])

    def test_n_the_dialog_and_the_preview_button_say_that_the_first_gesture_on_the_view_closes_the_preview(self) -> None:
        """RF-031-21, UI-09, UI-12, UI-16 (T45; H3-4): la vista previa dura lo que dure el diálogo y **Blender cierra un diálogo modal con el primer gesto sobre la vista** (la rueda, arrastrar el gizmo: Blender llama
        a ``cancel`` igual que con «Cancelar», y no hay forma de distinguirlos: ``docs/trampas.md``). Lo honesto: el diálogo **lo dice** (una frase junto al botón, partida al ancho del diálogo, en los dos idiomas) y el
        tooltip de **el botón de la vista previa** (no el de la orden sin ``preview``) también; y con eso sigue cabiendo y sin etiquetas cortadas a las tres escalas."""
        cls, width = self.cls, self.labels.dialog_width(self.des_dump.DIALOG_WIDTH)
        for language, phrase in (("es", "primer gesto sobre la vista"), ("en", "first gesture on the view")):
            self.i18n.set_language(language)
            for scale in SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    shown = draw(cls, bpy.context, **self.fake().__dict__)
                self.assertIn(phrase, " ".join(shown.texts()), (language, scale))
                self.assertEqual(cut_labels(shown, width, self.labels.label_px, (scale,)), [], (language, scale))
                self.assertEqual(dh.misfits(dh.height(shown)), [], f"{language} {scale}: {dh.height(shown)} px")
            self.assertIn(phrase, cls.description(bpy.context, SimpleNamespace(preview=True)))
            self.assertNotIn(phrase, cls.description(bpy.context, SimpleNamespace(preview=False)), "el tooltip de la orden no habla de la vista previa")


if __name__ == "__main__":
    unittest.main()
