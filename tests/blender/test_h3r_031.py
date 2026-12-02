# SPDX-License-Identifier: GPL-3.0-or-later
"""Los tres fallos del H3 repetido en pantalla, sin proyecto (spec 031, T49; hallazgos H3R-1, H3R-2 y H3R-3 de ``verificacion.md`` §10.3; RF-031-05, RF-031-15, RF-031-17, RF-031-22; UI-08, UI-13, UI-14,
UI-16, UI-28).

- **H3R-1:** en «Estado de los destinos…», «Descartar el cálculo» de la ventana de crear era un operador corriente: la ventana **seguía abierta** sin resumen y con «Crear estado» activo. Ahora lleva el mismo pie
  que la del balance (T44): es el botón de cancelar del diálogo (``template_popup_confirm``, ``docs/trampas.md`` §5), cierra la ventana, suelta el cálculo y lo dice; «Crear estado» sigue creando por pasos.
- **H3R-2:** en «Cerrar al volumen del balance…», con un destino en el que el balance coloca 0 m³ (o menos de lo que se puede declarar: el volumen objetivo se redondea a 0,01 m³), «Cerrar destino» seguía activo y
  al pulsarlo salía la clave del parámetro. Ahora sale **desactivado con su motivo** y ningún camino (tampoco un guion) llega a escribir el parámetro. Con un proyecto de verdad, en ``milestone_h3r_031``.
- **H3R-3:** con «Cerrar destino» desactivado, el botón de cancelar se cortaba («Canc…»). La causa está en cómo coloca Blender los botones (código de la rama 5.2): ``row()``, ``column()``, ``split()`` y cada
  orden fijan la **disposición actual** del bloque (``block_layout_set_current``), cada botón nuevo entra en ella (``def_but``) y el pie ``template_popup_confirm`` **con un solo botón no parte el ancho**: «Cancelar»
  caía en la fila desactivada de «Cerrar destino», con el ancho de un icono. :class:`BlockLayout` modela esa regla.

El ancho real y que Blender cierre la ventana solo se ven con pantalla. Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender.test_ui_labels_cut import SCALES
from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.fake_layout import FakeLayout, Item, operator_self

STAGE = "geoblender.des_stage_dumps"
CLOSE = "geoblender.des_close_dump_to_balance"
PLAN, PLAN_NAME = "plan_a", "Plan A"
FULL, PARTIAL, EMPTY, TINY, LEAST = (("DMP-001", "Escombrera A"), ("DMP-002", "Escombrera B"), ("DMP-003", "Escombrera C"), ("DMP-004", "Escombrera D"), ("DMP-005", "Escombrera E"))
FORBIDDEN = ("des.dump", "target_volume_m3", "closing", "dmp_0", "DMP-", "res_", "_m3", "fuera de su rango", "outside its range")
"""Lo que nunca sale en un texto visible de estas ventanas (UI-08)."""
BUTTON_PADDING_PX = 16.0
"""El aire de un botón a los lados de su texto."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class BlockLayout(FakeLayout):
    """Un :class:`FakeLayout` que además lleva la **disposición actual** del bloque, como Blender 5.2: la fijan ``row``, ``column``, ``box``, ``split`` y lo que se dibuja con una orden, una etiqueta o una
    propiedad; el botón de cancelar de un ``template_popup_confirm`` **sin orden** (un solo botón, sin ``split``) entra en la que haya entonces y no en la que se le pidió."""

    current: Any = None  # el de la raíz

    def _child(self, **options: Any) -> "BlockLayout":
        child = BlockLayout(self.items, parent=self)
        child.use_property_split = self.use_property_split
        child.use_property_decorate = self.use_property_decorate
        self._root.current = child
        return child

    def _used(self) -> None:
        self._root.current = self

    def label(self, **options: Any) -> None:
        self._used()
        super().label(**options)

    def operator(self, operator: str, **options: Any) -> SimpleNamespace:
        self._used()
        return super().operator(operator, **options)

    def prop(self, data: Any, property: str, **options: Any) -> None:
        self._used()
        super().prop(data, property, **options)

    def template_popup_confirm(self, operator: str, *, text: str = "", cancel_text: str = "", translate: bool = True, **options: Any) -> Any:
        receiving = (self._root.current or self) if not operator else self.split(factor=0.5)
        properties = SimpleNamespace() if operator else None
        item = Item("template_popup_confirm", text, "NONE", operator, properties, {"cancel_text": cancel_text, "translate": translate, **options})
        receiving._add(item)
        return properties


class H3RepeatedTest(unittest.TestCase):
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
        cls.des_dump = _module("bl.ops.des_dump")
        cls.res_plan = _module("bl.ops.res_plan")
        cls.dump_store = _module("design.dump_store")

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.des_dump.discard_stage)

    def cls(self, idname: str) -> Any:
        return self.commands.registered_class(idname)

    def drawn(self, idname: str, **values: Any) -> BlockLayout:
        fake = operator_self(self.cls(idname), **values)
        fake.layout = BlockLayout()
        self.cls(idname).draw(fake, bpy.context)
        return fake.layout

    # --- H3R-1: el pie de la ventana de crear los estados ------------------------------------------

    def held(self, discarded: list[bool], *, warnings: int = 1) -> Any:
        """Un cálculo de estados abierto de la sesión (en memoria; nada escrito) con su resumen."""
        calculation = SimpleNamespace(discard=lambda: discarded.append(True), create_steps=mock.Mock(return_value=iter(())))
        held = self.des_dump._StageHeld(calculation, "Estado de Plan A", "V01", None, "Estado «Estado de Plan A» en V01", warnings)
        self.des_dump._STAGE_HELD[:] = [held]
        self.des_dump._STAGE_SUMMARY.title = held.title
        self.des_dump._STAGE_SUMMARY.summary = [("Estado «Estado de Plan A»: 3 superficies de 1 destinos en 3 periodos", False), ("«Relleno del hueco» no tiene nada colocado hasta el periodo «Enero»", True)]
        return held

    def confirm_window(self) -> BlockLayout:
        return self.drawn(STAGE, name="Estado de Plan A", balance=PLAN, period="ALL", dump="ALL", confirm=True, in_steps=False, discard=False)

    def test_h3r_1a_discard_the_calculation_of_the_states_is_the_button_that_closes_the_window_and_lets_go_of_the_calculation(self) -> None:
        """RF-031-17, UI-14, UI-16, UI-19, UI-20 (T49; H3R-1): en la ventana de crear de «Estado de los destinos…», «Descartar el cálculo» **es el botón de cancelar del diálogo** (``template_popup_confirm``,
        como en la del balance, T44), no un operador corriente que dejaba la ventana abierta y sin resumen con «Crear estado» activo; «Crear estado» va en el mismo pie, ejecuta la orden con ``confirm`` e
        ``in_steps`` sin volver a abrir la ventana; cerrarla (el botón, Esc) suelta el cálculo con sus temporales y su resumen y **lo dice**; desde un guion, ``discard=True`` sigue descartando."""
        for language, discard, create, said in (("es", "Descartar el cálculo", "Crear estado con 1 aviso", "Cálculo descartado: no se ha escrito nada en el proyecto"),
                                                ("en", "Discard the calculation", "Create state with 1 warning", "Calculation discarded: nothing has been written in the project")):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                discarded: list[bool] = []
                self.held(discarded)
                shown = self.confirm_window()
                self.assertEqual([item for item in shown.items if item.kind == "operator"], [], "ningún botón que deje la ventana abierta")
                (footer,) = shown.of_kind("template_popup_confirm")
                self.assertEqual((footer.target, footer.text, footer.options["cancel_text"]), (STAGE, create, discard))
                self.assertEqual(footer.operator_context, "EXEC_DEFAULT", "«Crear estado» ejecuta sin abrir otra vez la ventana")
                self.assertEqual(footer.properties.__dict__, {"confirm": True, "in_steps": True}, "crea por pasos")
                self.assertIn("«Relleno del hueco» no tiene nada colocado", " ".join(shown.texts()), "el resumen, encima")
                reports: list[tuple[set[str], str]] = []
                closing = operator_self(self.cls(STAGE), confirm=True, discard=False, in_steps=True, report=lambda level, text: reports.append((level, text)))
                with mock.patch.object(self.res_plan, "clear_notices") as cleared:
                    self.cls(STAGE).cancel(closing, bpy.context)
                self.assertIsNone(self.des_dump.stage_calculation(), "cerrar la ventana suelta el cálculo")
                self.assertEqual(discarded, [True], "y borra sus temporales")
                self.assertEqual(self.des_dump._STAGE_SUMMARY.summary, [])
                self.assertEqual(reports, [({"INFO"}, said)])
                cleared.assert_called_once()
        discarded = []
        self.held(discarded)
        script = operator_self(self.cls(STAGE), confirm=False, discard=True, in_steps=False, report=lambda level, text: None)
        self.assertEqual(self.cls(STAGE).execute(script, bpy.context), {"FINISHED"})
        self.assertEqual((self.des_dump.stage_calculation(), discarded), (None, [True]))

    def test_h3r_1b_without_an_open_calculation_the_window_of_the_states_says_so_and_only_closes_and_create_goes_by_steps(self) -> None:
        """RF-031-17, RF-031-23, UI-13, UI-16 (T49; H3R-1): sin un cálculo abierto, la ventana dice que no lo hay y solo deja el botón que la cierra (sin «Crear estado»); lo que lanza el pie
        (``confirm``, ``in_steps``, con ventana) crea **por pasos** en el modal, con 0,05 s por paso, sin soltar antes el cálculo."""
        empty = self.confirm_window()
        self.assertIn("No hay un cálculo abierto: calcule antes", empty.texts())
        (footer,) = empty.of_kind("template_popup_confirm")
        self.assertEqual((footer.target, footer.options["cancel_text"]), ("", "Descartar el cálculo"), "sin botón de aceptar: solo el que cierra")
        discarded: list[bool] = []
        held = self.held(discarded, warnings=0)
        (footer,) = self.confirm_window().of_kind("template_popup_confirm")
        self.assertEqual(footer.text, "Crear estado")
        started: list[Any] = []
        launched = operator_self(self.cls(STAGE), discard=False, report=lambda level, text: None, _start=lambda context, steps: started.append(steps), **footer.properties.__dict__)
        self.assertEqual(self.cls(STAGE).execute(launched, SimpleNamespace(window=object())), {"RUNNING_MODAL"})
        held.calculation.create_steps.assert_called_once_with(budget_s=0.05)
        self.assertEqual((len(started), discarded), (1, []))
        self.assertIs(self.des_dump.stage_calculation(), held)

    # --- H3R-2: nada colocado en el destino --------------------------------------------------------

    def seed_balance(self) -> None:
        placed = self.panels.PlacedDump
        found = self.panels.BalanceChoice(PLAN, PLAN_NAME, "res_bal_plan_a", "", (("ene", "Enero"),),
                                          (placed(FULL[0], FULL[1], 1, 700_000.0, 700_000.0), placed(PARTIAL[0], PARTIAL[1], 2, 500_000.0, 123_456.78), placed(EMPTY[0], EMPTY[1], 3, 500_000.0, 0.0),
                                           placed(TINY[0], TINY[1], 4, 500_000.0, 0.004), placed(LEAST[0], LEAST[1], 5, 500_000.0, 0.01)))
        self.panels._BALANCES.items = [found]
        self.addCleanup(setattr, self.panels._BALANCES, "items", [])

    def close_window(self, dump: str) -> BlockLayout:
        return self.drawn(CLOSE, balance=PLAN, dump=dump, decided_by="Samuel", reason="Ensayo de campo")

    def test_h3r_2a_close_dump_is_disabled_with_its_reason_when_the_balance_places_nothing_that_can_be_declared(self) -> None:
        """RF-031-05, RF-031-22, UI-08, UI-09, UI-13 (T49; H3R-2): con un destino en el que el balance coloca **0 m³**, o menos de lo que se puede declarar como volumen objetivo (se redondea a 0,01 m³),
        «Cerrar destino» sale **desactivado con el motivo en palabras de persona** (el destino por su nombre, la cifra y qué hacer), en los dos idiomas y sin ninguna clave; desde 0,01 m³ se puede cerrar."""
        self.seed_balance()
        for language, said, button_text, cancel in (("es", "no hay ningún volumen al que cerrar el destino", "Cerrar destino", "Cancelar"), ("en", "there is no volume to close the dump at", "Close dump", "Cancel")):
            self.i18n.set_language(language)
            for code, name in (EMPTY, TINY):
                with self.subTest(idioma=language, destino=name):
                    shown = self.close_window(code)
                    buttons = [item for item in shown.of_kind("operator") if item.target == CLOSE]
                    self.assertEqual([(item.text, item.enabled) for item in buttons], [(button_text, False)], "dibujado y desactivado")
                    alerted = " ".join(item.text for item in shown.items if item.kind == "label" and item.alert)
                    self.assertIn(said, alerted)
                    self.assertIn(f"«{name}»", alerted)
                    self.assertIn(f"{self.i18n.format_number(0.0, 2)} m³", alerted)
                    (footer,) = shown.of_kind("template_popup_confirm")
                    self.assertEqual((footer.target, footer.options["cancel_text"]), ("", cancel), "solo el botón que cierra")
                    everything = " ".join(shown.texts())
                    for forbidden in FORBIDDEN:
                        self.assertNotIn(forbidden, everything)
        self.i18n.set_language("es")
        for code, _name in (PARTIAL, LEAST):
            with self.subTest(se_puede=code):
                shown = self.close_window(code)
                self.assertEqual(shown.of_kind("template_popup_confirm"), [], "con algo que cerrar, los botones de siempre")
                self.assertEqual([item for item in shown.of_kind("operator") if item.target == CLOSE], [])

    def test_h3r_2b_from_a_script_closing_a_dump_with_nothing_placed_is_refused_by_its_name_and_never_reaches_the_parameter(self) -> None:
        """RF-031-05, RF-031-22, UI-08, UI-09 (T49; H3R-2): desde un guion (``EXEC``), con el motivo escrito, un destino en el que el balance no coloca nada que se pueda declarar **se rechaza nombrando el
        destino** y no llega a escribir ningún parámetro (de ahí salía «Parámetro «des.dump.dmp_002.target_volume_m3»: 0 está fuera de su rango»)."""
        self.seed_balance()
        for code, name in (EMPTY, TINY):
            with self.subTest(destino=name):
                reports: list[tuple[set[str], str]] = []
                write = mock.Mock(return_value="escrito")
                fake = operator_self(self.cls(CLOSE), balance=PLAN, dump=code, decided_by="Samuel", reason="Ensayo de campo", report=lambda level, text: reports.append((level, text)), _write=write)
                with mock.patch.object(self.des_dump, "edit_reason", return_value=""), mock.patch.object(self.des_dump, "SESSION", SimpleNamespace(project=object())), \
                        mock.patch.object(self.des_dump.scene_versions, "active", return_value=SimpleNamespace(uid="v1")), mock.patch.object(self.panels, "refresh_balances"), \
                        mock.patch.object(self.dump_store, "dump_parameters", return_value={}):
                    result = self.cls(CLOSE).execute(fake, bpy.context)
                write.assert_not_called()
                self.assertEqual(result, {"CANCELLED"})
                ((level, text),) = reports
                self.assertEqual(level, {"ERROR"})
                self.assertIn(f"«{name}»", text)
                self.assertIn("no hay ningún volumen al que cerrar el destino", text)
                for forbidden in FORBIDDEN:
                    self.assertNotIn(forbidden, text)

    # --- H3R-3: el botón de cancelar se lee entero ---------------------------------------------------

    def share(self, layout: FakeLayout) -> float:
        """La parte del ancho del diálogo que tiene ``layout``: la de cada ``split`` que lo contiene."""
        found, node = 1.0, layout
        while node.parent is not None:
            if node.parent.kind == "split":
                found *= node.parent.factor or 0.5
            node = node.parent
        return found

    def test_h3r_3_with_close_dump_disabled_the_cancel_button_has_its_own_half_of_the_window_and_is_enabled(self) -> None:
        """RF-031-22, UI-13, UI-16, UI-28 (T49; H3R-3): con «Cerrar destino» desactivado, el botón de cancelar **no cae en su fila**: tiene la suya, activada, en la otra mitad del ancho, y «Cancelar» cabe
        entero a 1,0, 1,25 y 1,5556, en español y en inglés (en pantalla se leía «Canc…»: el pie de un solo botón no parte el ancho y entra en la última disposición creada)."""
        self.seed_balance()
        width = self.labels.dialog_width(self.des_dump.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for code, name in (FULL, EMPTY):
                with self.subTest(idioma=language, destino=name):
                    shown = self.close_window(code)
                    (footer,) = shown.of_kind("template_popup_confirm")
                    slot = footer.layout
                    shared = [item.text for item in shown.items if item.layout is slot and item is not footer]
                    self.assertEqual(shared, [], "«Cancelar» comparte su fila")
                    self.assertTrue(footer.enabled, "«Cancelar» no hereda la fila desactivada")
                    (button,) = [item for item in shown.of_kind("operator") if item.target == CLOSE]
                    self.assertFalse(button.enabled)
                    self.assertAlmostEqual(self.share(slot), 0.5)
                    self.assertAlmostEqual(self.share(button.layout), 0.5)
                    for scale in SCALES:
                        for text in (footer.options["cancel_text"], button.text):
                            self.assertLessEqual(self.labels.label_px(text, scale=scale) + BUTTON_PADDING_PX, width * 0.5, f"«{text}» a {scale}")  # como `label_px`: px a escala 1,0


if __name__ == "__main__":
    unittest.main()
