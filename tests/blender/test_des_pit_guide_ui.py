# SPDX-License-Identifier: GPL-3.0-or-later
"""El diálogo y el menú de la rampa por guía (spec 032, T16; HU-032-1; RF-032-24, RF-032-25, RF-032-01; plan 032 §5.3.3 y §5.5; UI-01, UI-02, UI-04, UI-09, UI-10, UI-13, UI-21,
UI-28, UI-36).

Sin proyecto (lo barato, en el «verde»; lo que escribe en un proyecto, en ``milestone_des_pit_guide_ui.py``):

- RF-032-24 (a): «Rampa por guía…» (``geoblender.des_pit_guide_ramp``) es una orden real de su entrada del catálogo, con su rótulo; «Rampa…» gana el tipo «Por guía»; las
  propiedades nuevas tienen nombre y descripción y los decimales son texto (regla 4: nada de float32); sin proyecto, sale desactivada con su causa (UI-13).
- RF-032-24, UI-01, UI-02, UI-04, UI-21 (b): el diálogo pide arriba la corta, la guía (capa de una lista y línea), las cotas de arranque y tope, la pendiente, el perfil de pista
  y el modo (≤ 7 campos en su grupo), con las listas **sin valor preseleccionado**; el desvío, el margen, el caballón, Kv, los rellanos, los apartaderos, las revueltas y el tipo y la
  procedencia, **plegados**; se abre un grupo cada vez.
- UI-01 (c): el diálogo cabe en 1920 × 1001 a 1,0, 1,25 y 1,5556 (el modelo de alturas de ``tests/support/dialog_height.py``) cerrado y con cada grupo abierto, también con la
  fila del ámbito («¿Para el proyecto o solo para V01?»).
- UI-28 (d): ningún texto del diálogo se corta a las tres escalas, en español y en inglés: las etiquetas a todo el ancho y los nombres de los campos en su columna (el 40 % del ancho).
- RF-032-01, UI-09 (e): lo tecleado pasa al dominio con su forma (rellanos por cota o por abscisa, el final, apartaderos, revueltas) y lo que no la tiene se rechaza con el campo,
  lo tecleado y la forma.
- RF-032-25, UI-10 (f): la barra de estado dice la rampa por guía que se inserta, cuál de cuántas y su avance, con «Esc: cancelar».
- RF-032-24, UI-36 (g): la ficha de una corta lleva el botón «Añadir rampa por guía…» con su código; «Elemento activo» no lo enseña como texto.
- RF-032-22 (spec 032, T31) (h): «Rampa por guía…» añade la rampa a una corta **o a un avance de un plan**: la misma lista («Corta o avance»), con las cortas y detrás los avances
  (sin ninguna fila más: con una, a 1,5556 ya no cabía, 645 px × 1,5556 > 1.001); el avance elegido se lee del plan y la rampa se añade a la clave de sus rampas.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender.test_ui_dialogs import _defaults
from tests.blender.test_ui_labels_cut import cut_labels
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support.blender_ext import module_name
from tests.support.fake_layout import FakeLayout, operator_self

GUIDE_RAMP = "geoblender.des_pit_guide_ramp"
SAVE_RAMP = "geoblender.des_save_pit_ramp"
SCOPE_PX = dh.LABEL_PX + 2 * dh.FIELD_PX + dh.BOX_PX
"""La fila del ámbito que el diálogo añade con una versión activa (una etiqueta y los dos botones en su fila), que sin proyecto no se dibuja."""
SPLIT = 0.4
"""La parte del ancho que Blender deja a los nombres de los campos con ``use_property_split``."""
MAIN = ("guide_layer", "guide_feature", "levels", "gradient", "road_profile", "guide_mode")
"""Los campos del grupo de arriba, en su orden."""
FOLDED = {"show_seat": ("deviation", "margin", "hump", "kv"), "show_stops": ("landings", "final_landing", "turnouts", "switchbacks", "switchback_values"),
          "show_source": ("kind", "source", "source_kind", "decided_by", "reason")}
"""Cada grupo plegado y sus campos."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class PitGuideDialogTest(unittest.TestCase):
    """La extensión habilitada una vez, sin proyecto."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.des_pit = _module("bl.ops.des_pit")
        cls.des_panels = _module("bl.ui.des_panels")
        cls.pit_panels = _module("bl.ui.pit_panels")
        cls.labels = _module("bl.ui.labels")
        cls.commands = _module("bl.ui.commands")
        cls.i18n = _module("core.i18n")
        cls.store = _module("design.pit_guide_store")
        cls.insert = _module("design.pit_guide_insert")
        cls.model = _module("core.project.model")
        cls.cls = cls.des_pit.GEOBLENDER_OT_des_pit_guide_ramp

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def fake(self, cls: type | None = None, **values: Any) -> Any:
        cls = cls or self.cls
        return operator_self(cls, report=lambda kind, message: None, properties=SimpleNamespace(is_property_set=lambda name: False), bl_idname=cls.bl_idname,
                             **{**_defaults(cls), **values})

    def drawn(self, cls: type | None = None, **values: Any) -> FakeLayout:
        cls = cls or self.cls
        shown = self.fake(cls, **values)
        cls.draw(shown, bpy.context)
        return shown.layout

    @staticmethod
    def props(layout: FakeLayout) -> list[str]:
        return [item.target for item in layout.items if item.kind == "prop"]

    # --- (a) La orden -------------------------------------------------------------------------------------------------------------------

    def test_a_the_order_and_the_ramp_type(self) -> None:
        """RF-032-24: la orden real de su entrada del catálogo, con su rótulo; el tipo «Por guía» en «Rampa…»; nombre y descripción en cada propiedad y los decimales en texto;
        sin proyecto, desactivada con su causa (UI-13)."""
        self.assertEqual(self.cls.bl_idname, GUIDE_RAMP)
        self.assertIs(getattr(bpy.types, "GEOBLENDER_OT_des_pit_guide_ramp", None), self.cls)
        command = self.commands.catalog().commands[GUIDE_RAMP]
        self.assertEqual((command.entry, command.label, command.label_es), ("032", "Guided ramp…", "Rampa por guía…"))
        self.assertIn("guide", [item[0] for item in self.des_pit.RAMP_TYPE_ITEMS])
        decimals = ("gradient", "levels", "deviation", "margin", "hump", "kv", "final_landing", "switchback_values")
        for cls in (self.cls, self.des_pit.GEOBLENDER_OT_des_save_pit_ramp):
            rna = getattr(bpy.ops.geoblender, cls.bl_idname.split(".")[1]).get_rna_type()
            for prop in rna.properties:
                if prop.identifier == "rna_type":
                    continue
                with self.subTest(orden=cls.bl_idname, propiedad=prop.identifier):
                    self.assertTrue(prop.name and prop.description)
                    self.assertNotEqual(prop.type, "FLOAT")
            for name in (*MAIN, *FOLDED["show_seat"], *FOLDED["show_stops"]):
                self.assertIn(name, rna.properties.keys(), name)
            for name in decimals:
                self.assertEqual(rna.properties[name].type, "STRING", name)
        self.assertIn("pit_pick", bpy.ops.geoblender.des_pit_guide_ramp.get_rna_type().properties.keys())

        self.assertFalse(bpy.ops.geoblender.des_pit_guide_ramp.poll())
        for cls in (self.cls, self.des_pit.GEOBLENDER_OT_des_save_pit_ramp):  # principio 10: todo texto de las dos órdenes tiene su español
            texts = {cls.__doc__.strip()}
            for klass in cls.__mro__:
                for deferred in vars(klass).get("__annotations__", {}).values():
                    keywords = getattr(deferred, "keywords", {})
                    texts |= {keywords.get("name", ""), keywords.get("description", "")}
                    items = keywords.get("items")
                    if isinstance(items, (list, tuple)):
                        texts |= {text for item in items for text in item[1:3]}
            table = self.i18n.load_messages()  # registrar las traduce en su sitio: cada texto es un msgid traducido o ya su español
            spanish = set(table.values())
            self.assertEqual([text for text in sorted(texts - {""}) if not (table.get(text) or text in spanish)], [], cls.bl_idname)

    # --- (b) El diálogo -----------------------------------------------------------------------------------------------------------------

    def test_b_the_main_group_and_the_folded_ones(self) -> None:
        """RF-032-24, UI-01, UI-02, UI-04, UI-21: arriba la corta y el grupo de la guía (≤ 7 campos), con las listas sin valor preseleccionado; lo demás, plegado; se abre un grupo
        cada vez; en «Rampa…», con el tipo «Por guía», el mismo diálogo con el tipo y sin la corta."""
        layout = self.drawn()
        shown = self.props(layout)
        self.assertEqual(shown[:2], ["name", "pit_pick"])
        self.assertEqual([name for name in shown if name in MAIN], list(MAIN))
        box = next(item.layout for item in layout.items if item.target == "guide_layer")
        self.assertLessEqual(len([item for item in layout.items if item.kind == "prop" and item.layout is box]), 7)
        self.assertEqual([name for name in shown if name.startswith("show_")], list(FOLDED))
        for fields in FOLDED.values():
            self.assertFalse(set(fields) & set(shown), fields)
        self.assertNotIn("ramp_type", shown)
        for name in ("guide_mode", "ramp_type"):
            self.assertEqual(_defaults(self.cls)[name], "NONE", name)  # UI-21: nada preseleccionado
        for fold, fields in FOLDED.items():
            with self.subTest(grupo=fold):
                opened = self.props(self.drawn(**{fold: True}))
                self.assertTrue(set(fields) <= set(opened), fields)
        values = SimpleNamespace(show_seat=True, show_stops=False, show_source=True)
        self.des_pit._fold_one("show_stops")(SimpleNamespace(**{**vars(values), "show_stops": True}), None)  # abrir uno no falla aunque estén cerrados
        opened = SimpleNamespace(show_seat=True, show_stops=True, show_source=True)
        self.des_pit._fold_one("show_stops")(opened, None)
        self.assertEqual((opened.show_seat, opened.show_stops, opened.show_source), (False, True, False))
        save = self.props(self.drawn(self.des_pit.GEOBLENDER_OT_des_save_pit_ramp, ramp_type="guide"))
        self.assertIn("ramp_type", save)
        self.assertNotIn("pit_pick", save)
        self.assertEqual([name for name in save if name in MAIN], list(MAIN))
        spiral = self.props(self.drawn(self.des_pit.GEOBLENDER_OT_des_save_pit_ramp))
        self.assertIn("sense", spiral)
        self.assertNotIn("guide_layer", spiral)

    # --- (c) Cabe en la ventana ---------------------------------------------------------------------------------------------------------

    def states(self) -> list[tuple[str, dict[str, Any]]]:
        found: list[tuple[str, dict[str, Any]]] = [("cerrado", {})]
        found += [(fold, {fold: True}) for fold in FOLDED]
        return found

    def test_c_it_fits_the_window_at_the_three_scales(self) -> None:
        """UI-01: cerrado y con cada grupo abierto (uno cada vez), con la fila del ámbito y el botón «Dibujar la guía en la vista…» (T17, en el sitio que dejó
        esta tarea; desde la T38, un botón de ``template_popup_confirm``, que el modelo no cuenta solo: se le suma un botón con la fila 1,2 veces más alta) y el pie
        de la orden («Guardar» y «Cancelar», el de la ventana: en ``CHROME_PX``), el diálogo cabe en 1920 × 1001 a 1,0, 1,25 y 1,5556."""
        for cls in (self.cls, self.des_pit.GEOBLENDER_OT_des_save_pit_ramp):
            for state, values in self.states():
                with self.subTest(orden=cls.bl_idname, estado=state):
                    extra = {"ramp_type": "guide"} if cls is not self.cls else {}
                    shown = self.drawn(cls, **values, **extra)
                    self.assertEqual([item.target for item in shown.items if item.kind == "operator"], [])
                    confirms = [item.target for item in shown.items if item.kind == "template_popup_confirm"]
                    self.assertEqual(confirms, ["geoblender.des_draw_pit_guide", cls.bl_idname])
                    tall = dh.height(shown) + SCOPE_PX + round(1.2 * dh.BUTTON_PX)
                    self.assertEqual(dh.misfits(tall, self.des_pit.DIALOG_WIDTH), [], f"{tall} px")

    # --- (d) Ningún texto cortado -------------------------------------------------------------------------------------------------------

    def test_d_no_text_is_cut(self) -> None:
        """UI-28: a las tres escalas y en los dos idiomas, ninguna etiqueta pasa del ancho del diálogo ni ningún nombre de campo de su columna (con ``use_property_split``); las
        filas que pliegan, a todo el ancho."""
        width = self.labels.dialog_width(self.des_pit.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for state, values in self.states():
                with self.subTest(idioma=language, estado=state):
                    layout = self.drawn(**values)
                    self.assertEqual(cut_labels(layout, width, self.labels.label_px), [])
                    split = FakeLayout([item for item in layout.items if item.kind == "prop" and item.property_split and item.text])
                    for item in split.items:
                        item.kind = "label"
                    self.assertEqual(cut_labels(split, width * SPLIT, self.labels.label_px), [])
                    full = FakeLayout([item for item in layout.items if item.kind == "prop" and not item.property_split and item.text])
                    for item in full.items:
                        item.kind = "label"
                    self.assertEqual(cut_labels(full, width, self.labels.label_px), [])

    # --- (e) Lo tecleado ----------------------------------------------------------------------------------------------------------------

    def test_e_what_is_typed_goes_to_the_domain(self) -> None:
        """RF-032-01: la guía, las cotas, el modo, los rellanos (por cota y por abscisa, y el final), los apartaderos y las revueltas, como los pide el dominio, que los acepta
        (``check_pitramp_value``); lo vacío no se da (el dominio dice lo que falta)."""
        params = _module("design.params")
        typed = self.fake(ramp_type="guide", gradient="10", road_profile="NONE", guide_layer="gis_fea_guias", guide_feature="Guía este", levels="401,5 405", guide_mode="widen", deviation="5", margin="0,5", hump="0", kv="", landings="403 20; @150 12,5",
                          final_landing="25 12,5", turnouts="404 15 4", switchbacks="4, 7", switchback_values="6,5 3 0")
        values = self.cls._guide_values(typed)
        p = params.PitRampParam
        self.assertEqual(values[p.TYPE], "guide")
        self.assertEqual(values[p.GUIDE], {"layer": "gis_fea_guias", "feature": "Guía este"})
        self.assertEqual(values[p.LEVELS], {"start": 401.5, "top": 405.0})
        self.assertEqual(values[p.LANDINGS], {"intermediate": [{"level": 403.0, "length": 20.0}, {"station": 150.0, "length": 12.5}], "final": {"length": 25.0, "width": 12.5}})
        self.assertEqual(values[p.TURNOUTS], [{"level": 404.0, "length": 15.0, "width": 4.0}])
        self.assertEqual(values[p.SWITCHBACKS], {"vertices": [4, 7], "inner_radius": 6.5, "widening": 3.0, "gradient_pct": 0.0})
        self.assertEqual((values[p.MODE], values[p.DEVIATION], values[p.MARGIN], values[p.HUMP]), ("widen", 5.0, 0.5, 0.0))
        self.assertNotIn(p.KV, values)
        self.assertNotIn(p.ROAD_PROFILE, values)
        for param in (p.GUIDE, p.LEVELS, p.LANDINGS, p.TURNOUTS, p.SWITCHBACKS):
            params.check_pitramp_value("RAMPA", "q", param, values[param])
        for word in ("fondo", "Floor"):
            floor = self.cls._guide_values(self.fake(ramp_type="guide", levels=f"{word} 440"))
            self.assertEqual(floor[p.LEVELS], {"start": "floor", "top": 440.0})
        self.assertEqual(set(self.cls._guide_values(self.fake(ramp_type="guide"))), {p.TYPE})

    def test_e2_what_has_no_form_is_refused_with_the_field(self) -> None:
        """UI-09: lo que no tiene su forma se rechaza nombrando el campo, lo tecleado y la forma; la guía sin su capa o sin su línea, un arranque que no es una cota ni el fondo y la
        revuelta sin sus vértices o sin sus medidas, con lo que falta."""
        form_error = _module("bl.ops.des").ProfileFormError
        cases = {"landings": ({"landings": "403"}, "Rellanos intermedios", "403"), "turnouts": ({"turnouts": "@150 15"}, "Apartaderos", "@150 15"),
                 "final": ({"final_landing": "25"}, "Rellano final (m)", "25"), "vertices": ({"switchbacks": "4 x"}, "Vértices de revuelta", "4 x"),
                 "number": ({"landings": "403 veinte"}, "Rellanos intermedios", "veinte"),
                 "levels": ({"levels": "440"}, "Cotas de arranque y tope (m)", "440")}
        for case, (values, field, shown) in cases.items():
            with self.subTest(caso=case), self.assertRaises(form_error) as caught:
                self.cls._guide_values(self.fake(ramp_type="guide", **values))
            self.assertIn(field, str(caught.exception))
            self.assertIn(shown, str(caught.exception))
        for values in ({"guide_layer": "gis_fea_guias"}, {"guide_feature": "Guía este"}, {"levels": "cresta 405"}, {"switchbacks": "4"}, {"switchback_values": "6,5 3 0"}):
            with self.subTest(valores=values), self.assertRaises(form_error):
                self.cls._guide_values(self.fake(ramp_type="guide", **values))

    # --- (f) El avance ------------------------------------------------------------------------------------------------------------------

    def test_f_the_status_bar_says_the_ramp_and_its_progress(self) -> None:
        """RF-032-25, UI-10: en las fases de las rampas por guía la barra dice la rampa que se inserta, cuál de cuántas y el avance de su inserción, con «Esc: cancelar»; en las
        demás, el texto de la corta; las fases son las del dominio."""
        self.assertEqual(set(self.des_pit._GUIDE_PHASES), {self.store.PHASE, self.store.INSERT_PHASE})
        self.assertEqual(self.store.INSERT_PHASE, self.insert._PHASE)
        progress = self.model.Progress
        operator = SimpleNamespace(_chain=False, _creating=False)
        status = self.des_pit.GEOBLENDER_OT_des_create_pit._status_text
        self.assertEqual(status(operator, progress("pit_compute", 1, 6, "")), "Calculando la corta… 16 % · Esc: cancelar")
        first = status(operator, progress(self.store.PHASE, 1, 2, self.store.RAMP_STEP.format(name="RAMPA ESTE")))
        self.assertEqual(first, "Insertando la rampa por guía «RAMPA ESTE» (2 de 2)… 0 % · Esc: cancelar")
        status(operator, progress(self.store.PHASE, 0, 1, "Asentada la rampa por guía «RAMPA ESTE»"))
        self.assertEqual(status(operator, progress(self.store.INSERT_PHASE, 3, 8, "Insertando la rampa por guía…")),
                         "Insertando la rampa por guía «RAMPA ESTE» (2 de 2)… 37 % · Esc: cancelar")
        self.assertIsNone(self.store.ramp_of(progress(self.store.PHASE, 2, 2, "Rampas por guía insertadas")))
        self.assertEqual(self.store.ramp_of(progress(self.store.PHASE, 0, 3, self.store.RAMP_STEP.format(name="R «1»"))), (1, 3, "R «1»"))

    # --- (g) La ficha de la corta ---------------------------------------------------------------------------------------------------------

    def test_g_the_pit_card_has_the_button(self) -> None:
        """RF-032-24, UI-36: la ficha de una corta lleva «Añadir rampa por guía…» como botón con el código de la corta (la barra N lo dibuja con la orden; «Elemento activo», que solo
        tiene texto, no lo enseña)."""
        pit_card = _module("design.pit_card")
        facts = SimpleNamespace(figures={}, stop=None, benches=(), ramps=(), notices=(), findings=())
        entry = SimpleNamespace(operation_uid="op", record=SimpleNamespace(code="PIT-002", kind="pit"))
        with mock.patch.object(pit_card, "read_pit_facts", return_value=facts):
            lines = self.pit_panels.pit_card_lines(None, None, None, entry, {})
        buttons = [line for line in lines if line.kind == self.des_panels.ROW_GUIDE_RAMP]
        self.assertEqual([(line.text, line.uid) for line in buttons], [("Añadir rampa por guía…", "PIT-002")])
        self.assertIn(self.des_panels.ROW_GUIDE_RAMP, self.des_panels._BUTTON_ROWS)
        with mock.patch.object(self.des_panels, "entity_lines", return_value=SimpleNamespace(lines=tuple(lines))):
            shown = self.des_panels.entity_object_lines(None, SimpleNamespace(geoblender=SimpleNamespace(dataset_uid="x")))
        self.assertNotIn(self.des_panels.ROW_GUIDE_RAMP, [line.kind for line in shown])

    # --- (h) El destino «Avance de un plan» (spec 032, T31) ---------------------------------------------------------------------------------------

    def test_h_the_ramp_goes_to_the_advance_of_a_plan(self) -> None:
        """RF-032-22, RF-032-02 (spec 032, T31): el avance elegido (``plan|frente|periodo``) se lee del plan con los valores de la versión activa y su clave es la de sus rampas; uno que
        el plan no tiene es un rechazo con su causa. Añadir la rampa escribe en esa clave de la versión los códigos que tenía y el nuevo, en su orden, tras las reglas de cambiar un
        parámetro, y lo anuncia (los avances quedan obsoletos con esa causa); si ya la tenía, no escribe nada."""
        res_model, plan_store = _module("reserves.plan_model"), _module("reserves.plan_store")
        core_provenance = _module("bl.ops.core_provenance")
        choices = self.des_pit._CHOICES
        self.addCleanup(setattr, choices, "pits", list(choices.pits))
        self.addCleanup(setattr, choices, "advances", list(choices.advances))
        choices.pits = [("PIT-001", "CORTA (PIT-001)", "Pit of the active version")]
        choices.advances = [(self.des_pit.ADVANCE_PREFIX + "cantera|f1|a1", "Avance: Cantera · F1 · A1", "Front of a plan of advances in one of its periods")]
        self.assertEqual([item[0] for item in self.des_pit.guide_target_items(None, None)], ["PIT-001", "advance|cantera|f1|a1"])
        self.assertEqual(self.cls.__annotations__["pit_pick"].keywords["items"], self.des_pit.guide_target_items)
        choices.pits, choices.advances = [(self.des_pit._NONE, "—", "")], []
        self.assertEqual([item[0] for item in self.des_pit.guide_target_items(None, None)], [self.des_pit._NONE])
        front = res_model.Front("f1", "F1", ("A",), "azimuth", 90.0, None, "p", "final", "arranque", {"a1": 100.0})
        plan = res_model.Plan("cantera", "Cantera", periods=(res_model.Period("a1", "A1", "years", years=1.0),), fronts=(front,))
        version = SimpleNamespace(uid="uid-v01", code="V01")
        with mock.patch.object(plan_store, "read_plan", return_value=plan):
            found = self.des_pit._guide_advance(None, version, "cantera|f1|a1")
            with self.assertRaises(ValueError):
                self.des_pit._guide_advance(None, version, "cantera|f9|a1")
        self.assertEqual((found.key, found.name), ("res.plan.cantera.ramps.f1.a1", "Cantera · F1 · A1"))
        store = mock.MagicMock()
        store.get.return_value = SimpleNamespace(value="rampa_a")
        project = mock.MagicMock()
        project.session.user_host = "persona@equipo"
        dialog = SimpleNamespace(decided_by="", source="", reason="")
        with mock.patch.object(self.des_pit, "ParameterStore", return_value=store), mock.patch.object(core_provenance, "check_parameter_change") as check,                 mock.patch.object(core_provenance, "parameter_changed") as changed, mock.patch.object(self.des_pit.undo_watch, "record"),                 mock.patch.object(self.des_pit.ui_provenance, "refresh", return_value=False):
            text = self.des_pit._add_ramp_to_advance(project, version, found, "rampa_b", "Rampa B", dialog)
            check.assert_called_once_with(project, found.key, "rampa_a, rampa_b", "uid-v01")
            store.change.assert_called_once()
            self.assertEqual((store.change.call_args.args[1], store.change.call_args.kwargs["value"], store.change.call_args.kwargs["version"]),
                             (found.key, "rampa_a, rampa_b", "uid-v01"))
            changed.assert_called_once_with(project, found.key, "uid-v01")
            self.assertIn("Cantera · F1 · A1", text)
            self.assertIn("«Rampa B»", text)  # T38: por su nombre, no por su código
            self.assertNotIn("rampa_b", text)
            self.assertIn("«Rampa B»", store.change.call_args.kwargs["reason"])
            again = self.des_pit._add_ramp_to_advance(project, version, found, "rampa_a", "Rampa A", dialog)
            self.assertEqual(store.change.call_count, 1)
            self.assertIn("ya tiene", again)
            self.assertIn("«Rampa A»", again)

    # --- (i) Ningún rechazo enseña una clave interna (T38) ----------------------------------------------------------------------------------

    def test_i_no_refusal_shows_an_internal_key(self) -> None:
        """UI-08, UI-09 (spec 032, T38; fallo 2 del H3: «des.pitramp.rampa_sur.deviation_m» = 30 m): recorre **todos** los mensajes ``des.pit_guide_*`` y
        ``des.preview_pit_guide_*`` del catálogo, con el campo de cada uno de los dieciocho valores de una rampa, en español y en inglés, por los tres caminos por
        los que la interfaz enseña un error del diseño (``des.design_error_text``, ``core_provenance.error_text`` y el de la vista previa): ninguno lleva
        ``des.pitramp.``; el campo sale con su nombre en el diálogo («Desvío máximo (m)»)."""
        messages = _module("design.messages")
        params = _module("design.params")
        des_ops = _module("bl.ops.des")
        core_provenance = _module("bl.ops.core_provenance")
        draw_design = _module("bl.draw.design")
        placeholders = self.i18n.placeholders
        codes = [message for message in messages.CATALOG if message.code.startswith(("des.pit_guide_", "des.preview_pit_guide_"))]
        self.assertGreaterEqual(len(codes), 40)
        shown = 0
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for message in codes:
                names = set(placeholders(message.msgid)) - {"field", "value"}
                for param in params.PitRampParam:
                    key = params.pitramp_key("rampa_sur", param)
                    values = {name: 1.5 for name in names}
                    with self.subTest(idioma=language, codigo=message.code, campo=param.value):
                        if message.severity != "error":
                            texts = [messages.render(message.code, language=language, **{name: 1.5 for name in placeholders(message.msgid)})]
                        else:
                            exc = messages.DesignError(message.code, obj="Rampa «Rampa sur»", field=key, value=30.0, **values)
                            texts = [des_ops.design_error_text(exc), core_provenance.error_text(exc), draw_design._error_text(exc)]
                            if "field" in placeholders(message.msgid) and param is params.PitRampParam.DEVIATION:
                                label = {"es": "«Desvío máximo (m)»", "en": "«Maximum deviation (m)»"}[language]
                                self.assertTrue(all(label in text for text in texts), (label, texts))
                        for text in texts:
                            self.assertNotIn("des.pitramp.", text)
                            shown += 1
        self.assertGreater(shown, 2000)
        self.i18n.set_language("es")
        exc = messages.DesignError("des.pit_guide_deviation", obj="Rampa «Rampa sur»", field=params.pitramp_key("rampa_sur", params.PitRampParam.DEVIATION),
                                   value=30.0, profile="Rampa sur", station=7, sigma=1.0, x=1.0, y=1.0, z=1.0, needed=31.25)
        self.assertIn("Rampa «Rampa sur»: «Desvío máximo (m)» = 30 m", des_ops.design_error_text(exc))
        self.assertEqual(set(self.des_panels.PITRAMP_FIELD_MSGIDS), {param.value for param in params.PitRampParam})
        attributes = {  # cada nombre, el de su campo en el diálogo (o el de su grupo de campos)"ramp_type": "type", "sense": "sense", "start": "start", "gradient": "gradient_pct", "road_profile": "road_profile", "transition": "transition_m",
                      "turn_radius": "turn_radius_m", "min_platform": "min_platform_m", "levels": "levels", "deviation": "deviation_m", "margin": "margin_m",
                      "guide_mode": "mode", "hump": "hump_m", "kv": "kv_m", "turnouts": "turnouts"}
        for attribute, value in attributes.items():
            self.assertEqual(self.i18n.translate("es", self.des_panels.PITRAMP_FIELD_MSGIDS[value]), self.des_pit.ramp_field_label(attribute), attribute)
        for param in (params.PitRampParam.GUIDE, params.PitRampParam.LANDINGS, params.PitRampParam.SWITCHBACKS):
            self.assertEqual(self.i18n.translate("es", self.des_panels.PITRAMP_FIELD_MSGIDS[param.value]), self.pit_panels.guide_param_label(param), param)

    # --- (j) El aviso de añadir la rampa a una corta la nombra por su nombre (T38) --------------------------------------------------------

    def test_j_adding_the_ramp_to_a_pit_names_it(self) -> None:
        """RF-032-02 (spec 032, T38; fallo 3 del H3): el aviso de añadir la rampa a una corta, el de que ya la tenía y el motivo que queda en su historial la nombran
        por su **nombre** («Rampa sur»), no por su código («rampa_sur»)."""
        core_params, entity_store = _module("core.params"), _module("design.entity_store")
        core_provenance = _module("bl.ops.core_provenance")
        pit = self.des_pit._GuidePit("pit_001", "Corta norte", "des.pit.pit_001.ramps")
        version = SimpleNamespace(uid="uid-v01", code="V01")
        project = mock.MagicMock()
        project.session.user_host = "persona@equipo"
        dialog = SimpleNamespace(decided_by="", source="", reason="")
        store = mock.MagicMock()
        store.get.return_value = None
        with mock.patch.object(core_params, "ParameterStore", return_value=store), mock.patch.object(entity_store, "set_entity_params") as written, \
                mock.patch.object(core_provenance, "check_parameter_change"), mock.patch.object(core_provenance, "parameter_changed"), \
                mock.patch.object(self.des_pit, "_pit_state", return_value="stale"), \
                mock.patch.object(self.des_pit.undo_watch, "record"), mock.patch.object(self.des_pit.ui_provenance, "refresh", return_value=False):
            text = self.des_pit._add_ramp_to_pit(project, version, pit, "rampa_sur", "Rampa sur", dialog)
            store.get.return_value = SimpleNamespace(value="rampa_sur")
            again = self.des_pit._add_ramp_to_pit(project, version, pit, "rampa_sur", "Rampa sur", dialog)
        self.assertEqual(text, "La rampa por guía «Rampa sur» se ha añadido a la corta «Corta norte»: la corta queda obsoleta hasta «Recalcular lo obsoleto»")
        self.assertEqual(again, "La corta «Corta norte» ya tiene la rampa «Rampa sur»")
        (row,) = written.call_args.args[1]
        self.assertEqual(row.reason, "Rampa por guía «Rampa sur» añadida a la corta «Corta norte»")

    # --- (k) El aviso dice lo que pasó de verdad: una corta o unos avances de un proyecto anterior no quedan obsoletos ------------------------------------

    def test_k_the_notice_does_not_promise_what_the_recompute_will_not_do(self) -> None:
        """RF-032-02 (el aviso de un proyecto anterior a la 032): si la corta (o los avances) se calculó antes de leer sus rampas y no queda obsoleta, el aviso no promete «Recalcular lo obsoleto»
        —que responde «No hay nada que recalcular»—: dice que sigue al día y que no lleva la rampa; sin calcular, que la llevará al calcularla; obsoleta, lo de siempre."""
        core_params, entity_store = _module("core.params"), _module("design.entity_store")
        core_provenance = _module("bl.ops.core_provenance")
        advance_ramps = _module("reserves.advance_ramps")
        pit = self.des_pit._GuidePit("pit_001", "Corta norte", "des.pit.pit_001.ramps")
        advance = self.des_pit._GuideAdvance("plan_a", "f1", "a1", "Plan A · Frente 1 · Periodo 1", "res.plan.plan_a.ramps.f1.a1")
        version = SimpleNamespace(uid="uid-v01", code="V01")
        project = mock.MagicMock()
        project.session.user_host = "persona@equipo"
        dialog = SimpleNamespace(decided_by="", source="", reason="")
        store = mock.MagicMock()
        store.get.return_value = None
        expected_pit = {
            "current": "La rampa por guía «Rampa sur» se ha añadido a la corta «Corta norte», pero la corta se calculó antes de leer sus rampas y sigue al día: «Recalcular lo obsoleto» no la "
                       "rehace, así que no lleva la rampa",
            "uncalculated": "La rampa por guía «Rampa sur» se ha añadido a la corta «Corta norte»: la corta la llevará cuando se calcule",
            "stale": "La rampa por guía «Rampa sur» se ha añadido a la corta «Corta norte»: la corta queda obsoleta hasta «Recalcular lo obsoleto»",
            None: "La rampa por guía «Rampa sur» se ha añadido a la corta «Corta norte»: la corta queda obsoleta hasta «Recalcular lo obsoleto»",
        }
        expected_advance = {
            "current": "La rampa por guía «Rampa sur» se añade al avance «Plan A · Frente 1 · Periodo 1», pero sus avances se calcularon antes de leer sus rampas y siguen al día: «Recalcular lo "
                       "obsoleto» no los rehace, así que no llevan la rampa",
            None: "La rampa por guía «Rampa sur» se añade al avance «Plan A · Frente 1 · Periodo 1»: los avances la llevarán cuando se creen",
            "stale": "La rampa por guía «Rampa sur» se añade al avance «Plan A · Frente 1 · Periodo 1»: sus avances quedan obsoletos hasta «Recalcular lo obsoleto»",
        }
        with mock.patch.object(core_params, "ParameterStore", return_value=store), mock.patch.object(self.des_pit, "ParameterStore", return_value=store), \
                mock.patch.object(entity_store, "set_entity_params"), mock.patch.object(core_provenance, "check_parameter_change"), mock.patch.object(core_provenance, "parameter_changed"), \
                mock.patch.object(self.des_pit.undo_watch, "record"), mock.patch.object(self.des_pit.ui_provenance, "refresh", return_value=False):
            for state, text in expected_pit.items():
                store.get.return_value = None
                with self.subTest(corta=state), mock.patch.object(self.des_pit, "_pit_state", return_value=state):
                    self.assertEqual(self.des_pit._add_ramp_to_pit(project, version, pit, "rampa_sur", "Rampa sur", dialog), text)
            for state, text in expected_advance.items():
                store.get.return_value = None
                with self.subTest(avance=state), mock.patch.object(advance_ramps, "advances_state", return_value=state):
                    self.assertEqual(self.des_pit._add_ramp_to_advance(project, version, advance, "rampa_sur", "Rampa sur", dialog), text)


if __name__ == "__main__":
    unittest.main()
