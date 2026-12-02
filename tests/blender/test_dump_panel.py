# SPDX-License-Identifier: GPL-3.0-or-later
"""El panel «Rellenos y escombreras» y los diálogos cortos de cada fila, sin proyecto (spec 031, T30; HU-031-2, HU-031-3; RF-031-13, RF-031-22; plan 031 §5.3.3 y §5.5; UI-01, UI-04, UI-05, UI-07, UI-08, UI-13,
UI-15, UI-20, UI-28, UI-29, UI-31, UI-34).

Lo que no necesita un proyecto (lo que lo necesita —leer los destinos y los periodos, añadir, editar y quitar de verdad, el balance obsoleto con su causa, quitar un destino con lo que se apoya en él— está en
``milestone_dump_panel``, paso «hito», P-15): el panel se dibuja de lo ya leído en la vista, que aquí se pone a mano.

- (a) **Las clases**: «Gestor de rellenos…» es real (abre el panel, ya no dice «aún no está»); las siete internas del panel (los seis diálogos del plan del balance y «Editar…» de un destino) son clases reales, del
  catálogo (``kind = internal``, sin entrada de menú, con su etiqueta y su descripción en los dos idiomas) y piden lo mismo que «Balance de tierras…» (el ``poll`` con su motivo, UI-13); el panel está registrado.
- (b) **El panel** (UI-04, UI-05, UI-29): tres secciones plegables con su cabecera de Blender (cuántas filas tiene y «incompleto» dicho con texto, UI-31), **una sola abierta**; cada lista con «Añadir», «Editar…» y
  «Quitar» con el código de **su fila**; quitar un destino es descartarlo (UI-20: con su icono y su texto, aparte); el nombre que se ve es el de la persona, nunca su código (UI-08).
- (c) **Con la versión no editable** las listas se ven y todos los botones salen desactivados con su motivo, **una vez** (UI-13).
- (d) **Cabe** (UI-01, UI-28): la ventana del panel no llega a las barras a 1,0, 1,25 y 1,5556 con ninguna sección abierta, y cada botón cabe en su parte de la fila, en español y en inglés; ninguna etiqueta se corta.
- (e) **Los diálogos** (UI-01): ≤ 7 campos, caben a las tres escalas, ninguna etiqueta se corta, sin claves internas; sus propiedades tienen nombre y descripción y los decimales son texto (regla 4).
- (f) **El panel no lee el proyecto al dibujar** (pide leerlo con un temporizador); sin proyecto, lo dice; desactivar Geoblender lo quita todo y activarlo lo registra de nuevo (principio 8).

RF-031-22 sigue en ``PENDING`` del guardián de cobertura hasta que la T31 cierre las órdenes que aún no tienen su ventana («Balance de tierras…», «Estado de los destinos…» y «Cerrar al volumen del
balance…»): por eso los métodos de esta prueba **no lo citan**.

Se ejecuta con ``tools/run_blender_tests.py`` (sin pantalla: se dibuja en un diseño falso).
"""

import importlib
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender.test_ui_labels_cut import SCALES, cut_labels
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support.blender_ext import module_name
from tests.support.fake_layout import FakeLayout, draw, operator_self

FILLS = "geoblender.des_edit_fills"
EDIT_DUMP = "geoblender.des_edit_dump"
DESIGN = "geoblender.des_design_waste_dump"
DISCARD = "geoblender.des_entity_discard"
BALANCE = "geoblender.res_compute_balance"
PLAN, PERIOD, OPENING, ADJUSTMENT, USE, REMOVE = (f"geoblender.res_{name}" for name in (
    "edit_balance_plan", "edit_balance_period", "edit_balance_opening", "edit_balance_adjustment", "edit_balance_use", "remove_balance_item"))
RES_INTERNAL = (PLAN, PERIOD, OPENING, ADJUSTMENT, USE, REMOVE)
INTERNAL = (EDIT_DUMP, *RES_INTERNAL)
DIALOGS = (EDIT_DUMP, PLAN, PERIOD, OPENING, ADJUSTMENT, USE)
"""Las órdenes internas con diálogo de campos (la de quitar es una confirmación de Blender)."""
SECTIONS = ("show_fills_dumps", "show_fills_periods", "show_fills_balance")
FORBIDDEN = ("res.balance", "des.dump", "geoblender.", "res_balplan", "des_dcc", "_m3", "DMP-", "msgid", "res_edit_balance")
"""Lo que nunca sale en un texto visible (UI-08): ni un identificador, ni una clave de parámetro, ni un código (en las listas, el código va en el valor y no se enseña)."""
REASON = "V02 está en estado SUPERADO: cree una versión nueva a partir de ella"
DUMPS = (("DMP-001", "Escombrera de la zona norte, ampliación de 2027", "Escombrera exterior · prioridad 1 (1 se rellena primero) · Capacidad de 603 879 m³",
          "Escombrera exterior · prioridad 1 (1 se rellena primero)\nCapacidad de 603 879 m³\nAl día", False),
         ("DMP-002", "Relleno del hueco oeste", "Relleno de hueco · prioridad 2 (1 se rellena primero) · Capacidad de 120 400 m³",
          "Relleno de hueco · prioridad 2 (1 se rellena primero)\nCapacidad de 120 400 m³\nObsoleto: cambió el derrame admitido de «Escombrera de la zona norte, ampliación de 2027»", True),
         ("DMP-003", "Escombrera sur", "Escombrera exterior · prioridad 3 (1 se rellena primero) · Sin capacidad todavía: no está calculado", "Escombrera exterior · prioridad 3\nNo calculado", True))
PERIODS = (("2026", "Periodo 2026", "2 destinos abiertos", "2 destinos abiertos\nEstéril de la cubicación «Cubicación 2026»\nAbiertos: «Escombrera sur»", False),
           ("2027", "Periodo 2027", "1 destino abierto · con excedentes", "1 destino abierto\nEstéril de la cubicación «Cubicación 2027»\nExcedentes sin declarar", True),
           ("2028", "Periodo 2028", "0 destinos abiertos", "0 destinos abiertos\nLa fuente del estéril aún no está elegida", True))
PLANS = (("plan_a", "Plan del balance 2026-2028", "3 periodos"), ("plan_b", "Plan alternativo", "1 periodo"))
BALANCE_LINES = (("Balance de tierras «Plan del balance 2026-2028»", False), ("Obsoleto: cambió el esponjado (K) de «Estéril de la zona norte»", True),
                 ("Déficit del balance: 12 000 m³ (el estéril no cabe en los destinos)", True), ("K máximo admisible: 1,19 (con el que todavía cabe)", False))


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class Collection(list):
    """Una colección de propiedades de mentira: una lista con ``add`` y ``clear``, como las de Blender."""

    def add(self) -> SimpleNamespace:
        self.append(SimpleNamespace(name="", value="", chosen=False, code=""))
        return self[-1]


class DumpPanelTest(unittest.TestCase):
    """La extensión habilitada una vez, sin proyecto abierto: el panel se dibuja de lo que se pone en su vista."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        for name, module in (("commands", "bl.ui.commands"), ("i18n", "core.i18n"), ("labels", "bl.ui.labels"), ("panels", "bl.ui.dump_panels"), ("des_dump", "bl.ops.des_dump"),
                             ("res_balance", "bl.ops.res_balance"), ("ps", "bl.scene.project_session"), ("catalog_search", "core.catalog.search"), ("core_ops", "bl.ops.core")):
            setattr(cls, name, _module(module))

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.panels.forget_fills)

    # --- La vista ------------------------------------------------------------------------------

    def view(self) -> Any:
        shown = self.panels.fills_view()
        self.assertIsNotNone(shown, "la vista de los paneles de res")
        return shown

    def fill(self, *, reason: str = "", alerts: bool = True) -> Any:
        """Pone en la vista lo que habría leído el panel (tres destinos, dos planes del balance, tres periodos y el balance) y lo da por leído para el proyecto de mentira."""
        shown = self.view()
        for collection, rows in ((shown.fills_dumps, DUMPS), (shown.fills_periods, PERIODS)):
            collection.clear()
            for code, name, detail, info, alert in rows:
                item = collection.add()
                item.name, item.code, item.detail, item.info, item.alert = name, code, detail, info, alert and alerts
        shown.fills_plans.clear()
        for code, name, detail in PLANS:
            item = shown.fills_plans.add()
            item.name, item.code, item.detail = name, code, detail
        shown.fills_balance.clear()
        for text, alert in BALANCE_LINES:
            line = shown.fills_balance.add()
            line.name, line.alert = text, alert
        shown.fills_plan_code, shown.fills_dump_index, shown.fills_period_index = "plan_a", 0, 0
        shown.show_fills_dumps, shown.show_fills_periods, shown.show_fills_balance = True, False, False
        self.project = SimpleNamespace(uid="proyecto-de-prueba")
        self.ready(reason)
        return shown

    def ready(self, reason: str = "") -> None:
        """Lo leído es de este proyecto, sin versión activa y en el idioma de ahora: el panel no pide leerlo de nuevo."""
        self.panels._FILLS.key = (self.project.uid, "", self.i18n.language())
        self.panels._FILLS.reason = reason

    def drawn(self, *, popover: bool = False, **sections: bool) -> FakeLayout:
        """El panel una vez, con las secciones pedidas (las demás, como están)."""
        shown = self.view()
        for name, value in sections.items():
            setattr(shown, name, value)
        layout = FakeLayout()
        owner = SimpleNamespace(layout=layout, is_popover=popover)
        with mock.patch.object(self.panels.project_session, "current", return_value=self.project):
            self.panels.GEOBLENDER_PT_des_fills.draw(owner, SimpleNamespace(region=None))
        return layout

    def sections(self) -> list[FakeLayout]:
        """El panel una vez con cada sección abierta; al acabar, como se abre (la de los destinos)."""
        found = []
        for name in SECTIONS:
            found.append(self.drawn(**{name: True}))
        self.view().show_fills_dumps = True
        return found

    @staticmethod
    def alerted(item: Any) -> bool:
        """Si el texto sale en alerta: su columna de líneas en alerta (en Blender, lo que se dibuja dentro la hereda)."""
        return bool(item.alert or (item.layout is not None and item.layout.parent is not None and item.layout.parent.alert))

    def buttons(self, layout: FakeLayout) -> list[Any]:
        return [item for item in layout.items if item.kind == "operator"]

    # --- a: las clases --------------------------------------------------------------------------

    def test_a_the_manager_opens_the_panel_and_the_internal_orders_are_real_classes_of_the_catalog(self) -> None:
        """UI-06, UI-13, UI-37 (T30): «Gestor de rellenos…» es real y ya no dice «aún no está»: lee y abre el panel; las siete órdenes internas (los seis diálogos del plan del balance y «Editar…»
        un destino) son clases reales de ``bl.ops``, del catálogo como internas (sin entrada de menú, con su etiqueta y su descripción en los dos idiomas, y el título de cada diálogo es la etiqueta del catálogo)
        y piden lo mismo que «Balance de tierras…»; el panel y sus listas están registrados en la pestaña de la planificación."""
        cat = self.commands.catalog()
        manager = self.commands.registered_class(FILLS)
        self.assertFalse(self.commands.is_provisional(manager))
        self.assertIn("execute", manager.__dict__, "tiene cuerpo propio: ya no es la que dice «aún no está»")
        for idname in INTERNAL:
            with self.subTest(orden=idname):
                cls = self.commands.registered_class(idname)
                self.assertIsNotNone(cls)
                self.assertFalse(self.commands.is_provisional(cls))
                self.assertIn(cls, (*self.des_dump.classes, *self.res_balance.classes))
                self.assertIn("INTERNAL", cls.bl_options)
                command = cat.commands[idname]
                self.assertEqual((command.kind, command.entry, command.home), ("internal", "031", ""))
                self.assertTrue(command.label and command.description)
                self.assertEqual(self.commands.text(command.label), cls.bl_label)
                self.assertNotEqual(self.commands.text(command.description), command.description, "la descripción, traducida")
                self.assertTrue(command.label_es and command.label_es != command.label)
        self.assertEqual(self.catalog_search.path_text(cat, FILLS, "es"), "Restauración ▸ Rellenos y escombreras ▸ Gestor de rellenos…")
        for idname in (*RES_INTERNAL, EDIT_DUMP):
            cls = self.commands.registered_class(idname)
            with self.subTest(poll=idname), mock.patch.object(cls, "poll_message_set") as told:
                self.assertFalse(cls.poll(bpy.context), "sin proyecto no se puede")
                told.assert_called_once_with("Abra un proyecto")
        self.assertEqual(self.res_balance.reason_of(PERIOD), self.res_balance.reason_of(BALANCE), "una interna pide lo mismo que «Balance de tierras…»")
        with self.assertRaises(KeyError):
            self.res_balance.reason_of("geoblender.res_nada")
        self.assertIsNotNone(getattr(bpy.types, self.panels.FILLS_PANEL, None), "el panel está registrado")
        panel = bpy.types.GEOBLENDER_PT_des_fills
        self.assertEqual((panel.bl_category, panel.bl_label, panel.bl_space_type, panel.bl_region_type), ("Planificación", "Rellenos y escombreras", "VIEW_3D", "UI"))
        for name in (self.panels.FILLS_LIST, self.panels.FILLS_PICKS):
            self.assertIsNotNone(getattr(bpy.types, name, None), name)
        self.assertFalse(panel.poll(bpy.context), "sin proyecto no hay panel")

    def test_a2_the_manager_without_a_window_reads_nothing_it_cannot_and_a_dump_dialog_needs_a_project(self) -> None:
        """(T30): «Gestor de rellenos…» sin proyecto abierto no se puede lanzar y lo dice; el diálogo de un destino sin proyecto tampoco, y ninguno escribe nada (no hay dónde)."""
        said: list[str] = []
        cls = self.commands.registered_class(EDIT_DUMP)
        fake = operator_self(cls, report=lambda kind, text: said.append(text), code="DMP-001", parameter="priority")
        self.assertEqual(cls.invoke(fake, SimpleNamespace(window=None), None), {"CANCELLED"})
        self.assertEqual(said, ["Abra un proyecto"])
        for idname in RES_INTERNAL[:-1]:
            said.clear()
            order = self.commands.registered_class(idname)
            fake = operator_self(order, report=lambda kind, text: said.append(text), code="", kind="PERIOD", dumps=Collection(), dumps_index=0)
            self.assertEqual(order.invoke(fake, SimpleNamespace(window=None), None), {"CANCELLED"}, idname)
            self.assertEqual(said, ["Abra un proyecto"], idname)

    # --- b: el panel ----------------------------------------------------------------------------

    def test_b_three_folding_sections_of_which_only_one_is_open_with_their_rows_and_what_is_missing_said_in_text(self) -> None:
        """UI-04, UI-05, UI-08, UI-31 (T30): el panel tiene tres secciones plegables (destinos, periodos y balance) con cabecera de Blender, su flecha, cuántas filas tiene y «incompleto» **dicho con texto** si a
        alguna le falta algo (y el color, además); **abrir una cierra las otras**; cerrarla no abre otra; por defecto, la de los destinos; las listas enseñan el nombre de la persona y nunca un código."""
        shown = self.fill()
        self.assertEqual({name: getattr(shown, name) for name in SECTIONS}, {"show_fills_dumps": True, "show_fills_periods": False, "show_fills_balance": False})
        for opened in SECTIONS:
            setattr(shown, opened, True)
            self.assertEqual([name for name in SECTIONS if getattr(shown, name)], [opened], "abrir una sección cierra las demás")
        setattr(shown, SECTIONS[-1], False)
        self.assertEqual([name for name in SECTIONS if getattr(shown, name)], [], "cerrar la abierta no abre otra")
        layout = self.drawn(show_fills_dumps=True)
        headers = [item for item in layout.items if item.kind == "prop" and item.target in SECTIONS]
        self.assertEqual([item.target for item in headers], list(SECTIONS), "las tres cabeceras, siempre")
        self.assertEqual([item.icon for item in headers], ["TRIA_DOWN", "TRIA_RIGHT", "TRIA_RIGHT"])
        self.assertEqual([item.text for item in headers], ["Destinos del estéril (3) · incompleto", "Periodos (3) · incompleto", "Balance"])
        self.assertTrue(headers[0].alert and headers[1].alert and not headers[2].alert, "el color, además del texto")
        self.fill(alerts=False)
        complete = self.drawn(show_fills_dumps=True)
        self.assertEqual([item.text for item in complete.items if item.kind == "prop" and item.target in SECTIONS][:2], ["Destinos del estéril (3)", "Periodos (3)"])
        for layout in self.sections():
            texts = " ".join(layout.texts())
            for forbidden in FORBIDDEN:
                self.assertNotIn(forbidden, texts, f"UI-08: {forbidden}")

    def test_b2_each_list_has_add_edit_and_remove_with_the_code_of_its_row_and_removing_a_dump_is_discarding_it(self) -> None:
        """UI-20, UI-29 (T30): los destinos tienen «Añadir» (el diálogo de crear un destino), «Editar…» (qué valor cambiar) y «Quitar» (**descartar**: lo destructivo, aparte, con su icono y su
        texto; ``des_entity_discard`` dice lo que se apoya en él y pide el motivo); los planes y los periodos tienen los suyos con el código **de la fila elegida**; la sección de los periodos tiene los diálogos
        de los destinos abiertos y de los excedentes del periodo elegido y el de lo que colocan las demás entidades."""
        shown = self.fill()
        dumps = self.drawn(show_fills_dumps=True)
        self.assertEqual([item.options.get("rows") for item in dumps.of_kind("template_list")], [self.panels.FILLS_ROWS])
        by_text = {item.text: item for item in self.buttons(dumps)}
        self.assertEqual(sorted(by_text), ["Añadir", "Editar…", "Quitar"])
        self.assertEqual((by_text["Añadir"].target, by_text["Editar…"].target, by_text["Quitar"].target), (DESIGN, EDIT_DUMP, DISCARD))
        self.assertEqual((by_text["Editar…"].properties.code, by_text["Quitar"].properties.entity), ("DMP-001", "DMP-001"))
        self.assertEqual((by_text["Quitar"].icon, by_text["Editar…"].icon, by_text["Añadir"].icon), ("TRASH", "GREASEPENCIL", "ADD"), "lo destructivo, con su icono")
        self.assertTrue(all(item.enabled for item in by_text.values()))
        shown.fills_dump_index = 1
        second = {item.text: item for item in self.buttons(self.drawn(show_fills_dumps=True))}
        self.assertEqual((second["Editar…"].properties.code, second["Quitar"].properties.entity), ("DMP-002", "DMP-002"), "la fila elegida")
        detail = " ".join(self.drawn(show_fills_dumps=True).texts())
        self.assertIn("Relleno del hueco oeste", detail)
        self.assertIn("Obsoleto: cambió el derrame admitido", detail, "el estado de la fila elegida, con su causa y con texto (UI-31)")
        periods = self.drawn(show_fills_periods=True)
        self.assertEqual([item.options.get("rows") for item in periods.of_kind("template_list")], [self.panels.FILLS_ROWS] * 2, "los planes y los periodos")
        found = {(item.target, item.text): item for item in self.buttons(periods)}
        self.assertEqual([(item.target, item.text) for item in self.buttons(periods)], [
            (PLAN, "Plan nuevo…"), (PLAN, "Renombrar…"), (REMOVE, "Quitar"), (PERIOD, "Añadir"), (PERIOD, "Editar…"), (REMOVE, "Quitar"), (OPENING, "Destinos abiertos…"),
            (ADJUSTMENT, "Excedentes…"), (USE, "Otros rellenos…")])
        self.assertEqual(found[(PLAN, "Renombrar…")].properties.code, "plan_a")
        removes = [item for item in self.buttons(periods) if item.target == REMOVE]
        self.assertEqual([(item.properties.kind, item.properties.code, item.icon) for item in removes], [("PLAN", "plan_a", "TRASH"), ("PERIOD", "2026", "TRASH")])
        shown.fills_period_index = 1
        again = {(item.target, item.text): item for item in self.buttons(self.drawn(show_fills_periods=True))}
        for key in ((PERIOD, "Editar…"), (OPENING, "Destinos abiertos…"), (ADJUSTMENT, "Excedentes…")):
            self.assertEqual(again[key].properties.code, "2027", key)
        self.assertTrue(all(item.enabled for item in again.values()))
        balance = self.drawn(show_fills_balance=True)
        self.assertEqual([(item.target, item.text) for item in self.buttons(balance)], [(BALANCE, "Balance de tierras…"), ("geoblender.res_export_balance_csv", "Exportar el balance…")],
                         "el balance y, aparte, su CSV (T31)")
        texts = balance.texts()
        for line in ("Obsoleto: cambió el esponjado (K) de «Estéril de la zona norte»", "Déficit del balance: 12 000 m³ (el estéril no cabe en los destinos)",
                     "K máximo admisible: 1,19 (con el que todavía cabe)"):
            self.assertIn(line, " ".join(texts), "el texto, partido en líneas que caben")
        self.assertTrue([item for item in balance.items if item.kind == "label" and self.alerted(item) and item.text.startswith("Déficit")], "el déficit, en alerta")

    def test_b3_the_lists_without_rows_say_what_to_do_and_a_balance_without_plan_says_so(self) -> None:
        """UI-13, UI-21 (T30): sin destinos, sin plan del balance o sin periodos el panel lo dice y dice qué hacer; «Editar…» y «Quitar» salen desactivados sin fila elegida; sin plan, la sección de los periodos
        solo tiene «Nuevo plan…» y el balance dice cómo crear el primero."""
        shown = self.fill()
        for collection in (shown.fills_dumps, shown.fills_periods, shown.fills_plans, shown.fills_balance):
            collection.clear()
        shown.fills_plan_code = ""
        dumps = self.drawn(show_fills_dumps=True)
        self.assertIn("Ningún destino todavía: «Añadir» crea el primero por tongadas dentro de un perímetro", " ".join(dumps.texts()))
        self.assertEqual([item.enabled for item in self.buttons(dumps)], [True, False, False], "sin fila elegida, solo «Añadir»")
        self.assertEqual(self.drawn(show_fills_dumps=True).texts().count("Destinos del estéril (0)"), 1)
        periods = self.drawn(show_fills_periods=True)
        self.assertIn("No hay ningún plan del balance: cree el primero con «Plan nuevo…»", " ".join(periods.texts()))
        self.assertEqual([(item.target, item.enabled) for item in self.buttons(periods)], [(PLAN, True), (PLAN, False), (REMOVE, False)])
        from_plan = self.panels._balance_lines(None, "", False)
        self.assertEqual(from_plan, [("No hay ningún plan del balance: cree el primero con «Plan nuevo…» en los periodos", False)])
        self.assertEqual(self.panels._balance_lines(None, "Plan A", True), [("Ningún balance del plan «Plan A» en esta versión: «Balance de tierras…» reparte adónde va el estéril", False)])
        shown.fills_plans.add().name = "Plan A"
        shown.fills_plans[0].code = "plan_a"
        shown.fills_plan_code = "plan_a"
        empty = self.drawn(show_fills_periods=True)
        self.assertIn("Aún no hay periodos: añádalos del primero al último", " ".join(empty.texts()))

    def test_c_with_a_version_that_cannot_be_edited_the_lists_show_and_every_button_is_disabled_with_the_reason_once(self) -> None:
        """UI-13 (T30): con la versión activa SUPERADO (o solo lectura), el panel enseña los destinos, los periodos y el balance y **todos los botones salen desactivados** con su motivo, **una vez**;
        los diálogos no se abren y dicen el motivo."""
        self.fill(reason=REASON)
        layouts = self.sections()
        for layout in layouts:
            self.assertEqual(" ".join(layout.texts()).count("SUPERADO"), 1, "el motivo, una vez")
            self.assertIn(REASON, " ".join(layout.texts()))
            for item in self.buttons(layout):
                if item.target == "geoblender.res_export_balance_csv":  # T31: el CSV de lo registrado no es una operación: vale en solo lectura y con la versión no editable (D-29 de la 011)
                    self.assertTrue(item.enabled, item.text)
                    continue
                self.assertFalse(item.enabled, item.text)
        self.assertEqual([len(layout.of_kind("template_list")) for layout in layouts], [1, 2, 0], "las listas se ven aunque no se puedan editar")
        self.assertEqual([len(self.buttons(layout)) for layout in layouts], [3, 9, 2])

    # --- d: cabe y no se corta -----------------------------------------------------------------------

    TOPBAR_PX, STATUSBAR_PX = 60, 25
    """Lo que tapan, a escala 1,0, la barra superior (sus dos filas) y la de estado: la ventana del panel no debe llegar a ellas (H3-2, como el plan de avances). Es una **estimación** del modelo; la medida
    real, en pantalla (T38)."""

    def window_room(self, scale: float) -> float:
        """La altura, en px a escala 1,0, de la ventana del panel a la escala efectiva ``scale``: la ventana de 1001 px menos la barra superior y la de estado."""
        return dh.WINDOW_PX / scale - (self.TOPBAR_PX + self.STATUSBAR_PX)

    @staticmethod
    def _line_of(layout: FakeLayout) -> int:
        while layout.parent is not None and layout.parent.kind == "row":
            layout = layout.parent
        return id(layout)

    def panel_tall(self, layout: FakeLayout) -> int:
        """Lo que mide la ventana del panel (sin diálogo): el modelo de alturas compartido más las filas de cada lista, **contando una sola vez los botones de una misma fila**."""
        lines: dict[int, int] = {}
        for item in layout.items:
            if item.kind == "operator" and item.layout is not None and item.layout.kind == "row":
                lines[self._line_of(item.layout)] = lines.get(self._line_of(item.layout), 0) + 1
        same_line = sum(count - 1 for count in lines.values()) * dh.BUTTON_PX
        return dh.height(layout) - dh.CHROME_PX - same_line + sum(int(item.options.get("rows", 0)) * dh.FIELD_PX for item in layout.of_kind("template_list"))

    def test_d_the_window_of_the_panel_fits_under_the_bars_at_the_three_scales_with_each_section_open_in_both_languages(self) -> None:
        """UI-01, UI-28 (T30; la medida real es del H3, T38): la ventana del panel —con tres destinos, dos planes, tres periodos y el balance— **no llega a la barra superior ni a la de estado** a 1,0, 1,25 y
        1,5556, en español y en inglés, con cada sección abierta sola; cada botón, con su texto, cabe en su parte de la fila de la barra N a las tres escalas; ninguna etiqueta se corta."""
        width = self.labels.sidebar_width(SimpleNamespace(region=None))
        window = self.labels.dialog_width(self.panels.FILLS_WIDTH_PX)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            self.fill()
            for opened in SECTIONS:
                for scale in SCALES:
                    with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                        layout = self.drawn(popover=True, **{opened: True})
                        side = self.drawn(**{opened: True})
                    tall = self.panel_tall(layout)
                    with self.subTest(idioma=language, seccion=opened, escala=scale):
                        self.assertLessEqual(tall, self.window_room(scale), f"{tall} px de {self.window_room(scale):.0f}")
                        self.assertEqual(cut_labels(layout, window, self.labels.label_px, (scale,)), [])
                        self.assertEqual(cut_labels(side, width, self.labels.label_px, (scale,)), [])
                        rows: dict[int, list[Any]] = {}
                        for item in self.buttons(side):
                            rows.setdefault(id(item.layout), []).append(item)
                        for buttons in rows.values():
                            share = len(buttons) if buttons[0].layout.kind == "row" else 1  # en una fila se reparten el ancho; en una columna, cada uno tiene el entero
                            for item in buttons:
                                self.assertLessEqual(self.labels.label_px(item.text, icon=item.icon != "NONE", scale=scale), width / share, item.text)

    # --- e: los diálogos ----------------------------------------------------------------------------------

    def cls_of(self, idname: str) -> Any:
        return self.commands.registered_class(idname)

    def fake(self, idname: str, /, **values: Any) -> Any:
        """El operador de mentira con las propiedades del diálogo en su valor de partida y lo que se dé."""
        shown: dict[str, Any] = {
            "code": "", "name": "Nombre", "source_kind": "UNITS", "source": "—", "dumps": Collection([SimpleNamespace(name="Escombrera A", code="DMP-001", chosen=True),
                                                                                                    SimpleNamespace(name="Relleno del hueco", code="DMP-002", chosen=False)]),
            "dumps_index": 0, "declare": True, "surplus": "", "reexcavation": "", "kind": "ASSUMPTION", "decided_by": "", "reason": "", "entity": "—", "counts": True, "period": "—",
            "parameter": "priority"}
        properties = values.pop("properties", SimpleNamespace(is_property_set=lambda prop: False))
        if "dumps" in values:
            values["dumps"] = Collection(values["dumps"])
        return operator_self(self.cls_of(idname), report=lambda kind, text: None, properties=properties, **{**shown, **values}, _dump_name=lambda: "Escombrera A")

    def drawn_dialog(self, idname: str, /, **values: Any) -> FakeLayout:
        cls = self.cls_of(idname)
        fake = self.fake(idname, **values)
        cls.draw(fake, bpy.context)
        return fake.layout

    def tall(self, layout: FakeLayout) -> int:
        """La altura del diálogo con el modelo compartido más las filas de cada lista (``template_list``: el modelo no las cuenta)."""
        return dh.height(layout) + sum(int(item.options.get("rows", 0)) * dh.FIELD_PX for item in layout.of_kind("template_list"))

    def fields_per_box(self, layout: FakeLayout) -> dict[int, int]:
        boxes: dict[int, int] = {}
        for item in layout.items:
            if item.kind in ("prop", "template_list") and item.layout is not None:
                boxes[id(item.layout)] = boxes.get(id(item.layout), 0) + 1
        return boxes

    def all_dialogs(self) -> list[tuple[str, FakeLayout]]:
        return [(name + suffix, self.drawn_dialog(name, **values)) for name, suffix, values in (
            (EDIT_DUMP, "", {}), (PLAN, "", {}), (PERIOD, " (cubicación)", {}), (PERIOD, " (avances)", {"source_kind": "ADVANCES"}), (OPENING, "", {}), (OPENING, " (sin destinos)", {"dumps": []}),
            (ADJUSTMENT, "", {}), (ADJUSTMENT, " (quitar)", {"declare": False}), (USE, "", {}), (USE, " (sin periodo)", {"counts": False}))]

    def test_e_every_dialog_has_at_most_seven_fields_fits_1920_by_1001_and_cuts_no_label_in_both_languages(self) -> None:
        """UI-01, UI-28, UI-34, UI-08 (T30): cada diálogo (con sus variantes) tiene ≤ 7 campos, mide menos de 1001 px a 1,0, 1,25 y 1,5556 (modelo de alturas compartido más las filas de su lista), no corta
        ninguna etiqueta en español ni en inglés y no deja ver ninguna clave interna; el de los excedentes, que lleva el tipo, quién decide y el motivo, tiene seis."""
        width = self.labels.dialog_width(self.res_balance.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for name, layout in self.all_dialogs():
                with self.subTest(idioma=language, dialogo=name):
                    self.assertEqual(dh.misfits(self.tall(layout), self.res_balance.DIALOG_WIDTH), [], f"{name}: {self.tall(layout)} px")
                    self.assertLessEqual(sum(self.fields_per_box(layout).values()), 7, "como mucho 7 campos en el diálogo")
                    for scale in SCALES:
                        with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                            again = self.drawn_dialog(name.split(" ")[0], **dict(self._values_of(name)))
                        self.assertEqual(cut_labels(again, width, self.labels.label_px, (scale,)), [], (language, scale))
                    for text in layout.texts():
                        for forbidden in FORBIDDEN:
                            self.assertNotIn(forbidden, text, f"UI-08 ({language}): «{text}»")
        adjustment = self.drawn_dialog(ADJUSTMENT)
        self.assertEqual([item.target for item in adjustment.of_kind("prop")], ["declare", "surplus", "reexcavation", "kind", "decided_by", "reason"])
        removed = self.drawn_dialog(ADJUSTMENT, declare=False)
        self.assertEqual([item.target for item in removed.of_kind("prop")], ["declare"], "sin declarar, no pide más")

    @staticmethod
    def _values_of(label: str) -> dict[str, Any]:
        """Las variantes de :meth:`all_dialogs` por su rótulo."""
        return {"(avances)": {"source_kind": "ADVANCES"}, "(sin destinos)": {"dumps": []}, "(quitar)": {"declare": False}, "(sin periodo)": {"counts": False}}.get(label.partition(" ")[2], {})

    def test_e2_the_properties_are_translated_decimals_are_text_and_the_adjustment_is_an_assumption_by_default(self) -> None:
        """UI-03, UI-21, regla 4 (T30): todas las propiedades de los diálogos tienen descripción y las que se ven, nombre y ninguna clave interna; **los decimales son texto** (``StringProperty``: nada de
        float32); el tipo de los excedentes parte en **HIPÓTESIS** (lo seguro) y no tienen valor por defecto (H-21); «Declarar excedentes» parte marcada y los periodos nuevos, sin fuente elegida."""
        for idname in DIALOGS:
            cls = self.cls_of(idname)
            for prop, definition in cls.__annotations__.items():
                keywords = definition.keywords
                if definition.function is bpy.props.CollectionProperty or "HIDDEN" in keywords.get("options", set()):
                    continue  # lo oculto lo pone quien lanza el diálogo; las listas son de su ventana
                with self.subTest(orden=idname, propiedad=prop):
                    self.assertTrue(keywords.get("description"), "descripción")
                    self.assertTrue(keywords.get("name"), "nombre")
                    for text in (keywords.get("name", ""), keywords.get("description", "")):
                        for forbidden in FORBIDDEN:
                            self.assertNotIn(forbidden, text, f"UI-08: «{text}»")
        adjustment = self.cls_of(ADJUSTMENT).__annotations__
        for prop in ("surplus", "reexcavation"):
            self.assertIs(adjustment[prop].function, bpy.props.StringProperty, prop)
            self.assertNotIn("default", adjustment[prop].keywords, "ningún valor por defecto (H-21)")
        self.assertEqual((adjustment["kind"].keywords["default"], adjustment["declare"].keywords["default"]), ("ASSUMPTION", True))
        self.assertEqual([item[0] for item in self.res_balance.DECLARED_KIND_ITEMS], ["ASSUMPTION", "ADOPTED"])
        self.assertEqual(self.cls_of(PERIOD).__annotations__["source_kind"].keywords["default"], "UNITS")
        for idname in (PLAN, PERIOD, EDIT_DUMP):
            self.assertIs(self.cls_of(idname).__annotations__["name" if idname != EDIT_DUMP else "parameter"].function, bpy.props.StringProperty if idname != EDIT_DUMP else bpy.props.EnumProperty)

    def test_e3_the_dialog_of_a_dump_offers_the_values_of_the_dump_and_opens_the_parameter_window_of_the_008(self) -> None:
        """UI-29, UI-04, RF-031-13 (T30): «Editar…» de un destino ofrece **sus valores** (la prioridad, el derrame, el cierre, el volumen, la cota máxima, los dos topes y la distancia a la cresta) por su
        nombre y, al aceptar, abre el «Cambiar…» de la 008 del parámetro elegido (``core_set_parameter`` de su clave): ahí se declaran su tipo, su origen y su motivo; no escribe por sí misma."""
        items = [item[0] for item in self.des_dump.EDIT_DUMP_PARAMETERS]
        self.assertEqual(items, ["priority", "spill_m", "closing", "target_volume_m3", "max_crown_m", "max_area_m2", "max_volume_m3", "min_crest_distance_m"])
        design_params = _module("design.params")
        for name in items:
            self.assertIsNotNone(_module("core.params").definition(design_params.entity_key("DMP-001", name)), name)
        labels = [self.i18n.translate("es", item[1]) for item in self.des_dump.EDIT_DUMP_PARAMETERS]
        self.assertEqual(labels[:3], ["Prioridad", "Derrame admitido (m)", "Cierre"])
        shown = self.drawn_dialog(EDIT_DUMP)
        self.assertEqual([item.target for item in shown.of_kind("prop")], ["parameter"])
        self.assertIn("Destino «Escombrera A»", shown.texts())
        with mock.patch.object(self.des_dump, "_change_parameter", return_value={"RUNNING_MODAL"}) as opened, mock.patch.object(self.des_dump, "edit_reason", return_value=""):
            fake = self.fake(EDIT_DUMP, code="DMP-001", parameter="spill_m")
            self.assertEqual(self.cls_of(EDIT_DUMP).execute(fake, SimpleNamespace(window=object())), {"RUNNING_MODAL"})
            opened.assert_called_once_with("des.dump.dmp_001.spill_m")
            opened.reset_mock()
            self.assertEqual(self.cls_of(EDIT_DUMP).execute(fake, SimpleNamespace(window=None)), {"FINISHED"}, "desde un guion sin ventana no se abre nada")
            opened.assert_not_called()

    # --- f: sin leer el proyecto al dibujar ----------------------------------------------------------------

    def test_f_the_panel_never_reads_the_project_when_it_is_drawn_and_without_a_project_it_says_so(self) -> None:
        """RNF-001-03, UI-13 (T30): dibujar el panel **no lee el proyecto** (un proyecto cuya lectura falla no lo rompe: enseña lo ya leído) y, si lo leído es viejo (otra versión, otro idioma), **pide leerlo**
        con un temporizador y lo dice («Leyendo…»); sin proyecto abierto, lo dice."""
        self.fill()
        reads = mock.Mock(side_effect=AssertionError("el panel no lee el proyecto al dibujar"))
        self.project.read = reads
        layout = self.drawn(show_fills_dumps=True)
        reads.assert_not_called()
        self.assertTrue(layout.of_kind("template_list"))
        self.panels._FILLS.key = ("otro", "", "es")
        with mock.patch.object(self.panels.bpy.app.timers, "register") as timer, mock.patch.object(self.panels.bpy.app.timers, "is_registered", return_value=False):
            old = self.drawn()
        timer.assert_called_once()
        reads.assert_not_called()
        self.assertEqual(" ".join(old.texts()), "Leyendo los destinos y el balance…")
        self.panels._FILLS.pending = False
        nothing = FakeLayout()
        with mock.patch.object(self.panels.project_session, "current", return_value=None):
            self.panels.GEOBLENDER_PT_des_fills.draw(SimpleNamespace(layout=nothing, is_popover=False), SimpleNamespace(region=None))
        self.assertEqual(" ".join(nothing.texts()), "No hay ningún proyecto abierto")

    def test_z_deactivating_geoblender_removes_the_panel_and_its_view_and_activating_it_registers_them_again(self) -> None:
        """Principio 8, UI-17 (T30): desactivar Geoblender quita el panel, sus listas y las órdenes internas y deja Blender como estaba (la huella de Blender igual, la vista sin la propiedad); activarlo otra
        vez lo registra todo de nuevo (simétrico)."""
        self.fill()
        for idname in INTERNAL:
            self.assertIsNotNone(self.commands.registered_class(idname), idname)
        blender_ext.release()
        for name in ("GEOBLENDER_PT_des_fills", "GEOBLENDER_UL_des_fills", "GEOBLENDER_UL_des_fill_picks", "GEOBLENDER_PG_des_fill_pick", "GEOBLENDER_OT_des_edit_dump", "GEOBLENDER_OT_res_edit_balance_period",
                     "GEOBLENDER_OT_res_remove_balance_item"):
            self.assertIsNone(getattr(bpy.types, name, None), name)
        self.assertFalse(hasattr(bpy.context.window_manager, "geoblender_res_panels"))
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])
        blender_ext.enable()
        self.assertTrue(getattr(bpy.types, "GEOBLENDER_PT_des_fills").is_registered)
        for idname in INTERNAL:
            self.assertIsNotNone(self.cls_of(idname), idname)
        self.assertEqual(len(bpy.context.window_manager.geoblender_res_panels.fills_dumps), 0, "la vista, vacía otra vez")


if __name__ == "__main__":
    unittest.main()
