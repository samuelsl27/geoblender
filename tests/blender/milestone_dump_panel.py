# SPDX-License-Identifier: GPL-3.0-or-later
"""El panel «Rellenos y escombreras» en Blender, con un proyecto (spec 031, T30; HU-031-2, HU-031-3; RF-031-13, RF-031-15, RF-031-22; RF-008-26, RF-009-24; plan 031 §5.3.3 y §5.5; UI-01, UI-04, UI-13,
UI-15, UI-18, UI-20, UI-25, UI-29, UI-31; comprobación manual en la T38).

El panel (``bl.ui.dump_panels``) enseña los destinos de la versión activa, los periodos del plan del balance elegido y el estado de su balance, **leídos de lo guardado**; sus botones lanzan un diálogo corto
por fila (``bl.ops.res_balance`` y ``bl.ops.des_dump``) que guarda con ``res.edit_balance``. Lo que no necesita el proyecto (las clases, el dibujo, las alturas, las etiquetas) está en ``test_dump_panel``,
en el «verde».

El proyecto es el del hito H2 de los destinos (``milestone_dump_h2.py``: 400 × 400 m con celdas de 2 m, el perfil ``PERFIL_DUMP``, las capas de perímetros, los terrenos y las máscaras de la 012). Las
pruebas, en el orden de sus letras sobre el mismo estado:

- (a) el gestor sin destinos ni planes: la vista vacía y nada escrito; con dos destinos creados, la lista en el orden de su prioridad, con su tipo, su capacidad **calculada** y su estado (UI-31);
- (b) **añadir, editar y quitar**: un plan, dos periodos (cada uno con su cubicación por unidades como fuente, de una lista), los destinos abiertos en cada uno, los excedentes de uno (con su tipo HIPÓTESIS, su
  decisor y su motivo como parámetro de la versión) y el rechazo de lo que no vale (sin escribir nada); **cada cambio deja una operación** ``res.edit_balance`` (RF-031-15);
- (c) con el balance creado, la caja «Balance» dice su estado, la holgura y el K máximo; **cada cambio del plan (una apertura, un periodo quitado) lo deja obsoleto con su causa** (RF-031-13, RF-008-26, UI-25)
  y lo dice el panel; lo congelado no cambia;
- (d) **«Quitar» un destino con dependientes dice lo que se apoyaba en él** (UI-20): el segundo destino parte de la superficie del primero; nada se descarta hasta confirmar;
- (e) el panel con lo leído de verdad cabe bajo las barras a las tres escalas y no enseña ninguna clave interna; leer no escribe nada (RNF-001-03).

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import unittest
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_dump_h2 as h2
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support.fake_layout import FakeLayout, operator_self

PLAN, PERIOD, OPENING, ADJUSTMENT, USE, REMOVE = (f"res_{name}" for name in (
    "edit_balance_plan", "edit_balance_period", "edit_balance_opening", "edit_balance_adjustment", "edit_balance_use", "remove_balance_item"))
NAME_A, NAME_B = "Escombrera A", "Escombrera B"
PLAN_NAME = "Plan del ensayo"
CUBICATION_1, CUBICATION_2 = "Cubicación enero", "Cubicación febrero"
VOLUMES_1, VOLUMES_2 = {"u1": 1000.0, "u2": 500.0}, {"u1": 800.0, "u2": 0.0}
REASON = "Excedente declarado en el ensayo del panel"
EDIT_BALANCE = "res.edit_balance"
SECTIONS = ("show_fills_dumps", "show_fills_periods", "show_fills_balance")


class DumpPanelOpsTest(unittest.TestCase):
    """El proyecto del hito H2 de los destinos con la extensión habilitada, para toda la clase."""

    @classmethod
    def setUpClass(cls) -> None:
        h2.DumpH2Test.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        cls.commands = h2._module("bl.ui.commands")
        cls.panels = h2._module("bl.ui.dump_panels")
        cls.des_panels = h2._module("bl.ui.des_panels")
        cls.labels = h2._module("bl.ui.labels")
        cls.res_balance = h2._module("bl.ops.res_balance")
        cls.des_dump = h2._module("bl.ops.des_dump")
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        cls.made = {}

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        patcher = mock.patch.object(self.des_dump, "_call_panel", return_value={"FINISHED"})  # ``wm.call_panel`` no se puede en ``blender -b``
        self.opened = patcher.start()
        self.addCleanup(patcher.stop)

    # --- Ayudas -------------------------------------------------------------------------------

    def view(self) -> Any:
        return self.panels.fills_view()

    def refresh(self) -> None:
        self.panels.refresh_fills(self.project)

    def op(self, order: str, /, **values: Any) -> set[str]:
        return set(getattr(bpy.ops.geoblender, order)("EXEC_DEFAULT", **values))

    def edits(self) -> int:
        """Cuántas operaciones ``res.edit_balance`` terminadas hay en el proyecto."""
        return int(self.rows("SELECT COUNT(*) FROM gb_operation WHERE op_type = ? AND status = 'done'", EDIT_BALANCE)[0][0])

    def form(self, **values: Any) -> dict[str, Any]:
        """Lo pedido en el diálogo de «Escombrera por tongadas…»: el perímetro cuadrado de 200 m sobre el terreno llano, el perfil de los valores de prueba, sin derrame y a su capacidad máxima."""
        return {"name": NAME_A, "kind": "exterior", "layer": h2.D1_LAYER, "name_field": "nombre", "profile": h2.PROFILE, "priority": 1, "start": self.terrain["llano_a"], "spill": "0",
                "closing": "capacity", "metric": "exact", "in_steps": False, **values}

    def make_dump(self, **values: Any) -> None:
        """Crea un destino con la orden de verdad (calcular y crear, desde un guion)."""
        self.panels_refresh_choices()
        assert self.op("des_design_waste_dump", **self.form(**values)) == {"FINISHED"}
        assert self.op("des_design_waste_dump", confirm=True, in_steps=False) == {"FINISHED"}

    @classmethod
    def panels_refresh_choices(cls) -> None:
        cls.des_panels.refresh_choices(cls.project)
        cls.des_panels.refresh_platform_choices(cls.project)
        cls.dump_panels_choices()

    @classmethod
    def dump_panels_choices(cls) -> None:
        cls.panels.refresh_choices(cls.project)

    def drawn(self, *, popover: bool = False, **sections: bool) -> FakeLayout:
        shown = self.view()
        for name, value in sections.items():
            setattr(shown, name, value)
        layout = FakeLayout()
        self.panels.GEOBLENDER_PT_des_fills.draw(SimpleNamespace(layout=layout, is_popover=popover), SimpleNamespace(region=None))
        return layout

    def rows_of(self, collection: Any) -> list[tuple[str, str]]:
        return [(row.code, row.name) for row in collection]

    # --- a: los destinos ----------------------------------------------------------------------

    def test_a_the_manager_reads_the_dumps_in_priority_order_with_their_capacity_and_state_and_writes_nothing(self) -> None:
        """RF-031-22, RF-031-19, UI-31, RNF-001-03 (T30): sin destinos ni planes, «Gestor de rellenos…» (sin ventana) deja la vista vacía y **no escribe nada**; con dos destinos creados con la orden de verdad
        (el segundo parte de la superficie del primero), la lista sale **en el orden de su prioridad**, con el nombre de la persona, su tipo, su prioridad, su capacidad CALCULADA (la de su curva) y su estado
        con texto («Al día»); ninguna clave interna sale a la vista."""
        before = self.state()
        self.assertEqual(self.op("des_edit_fills"), {"FINISHED"})
        self.opened.assert_called_once_with(self.panels.FILLS_PANEL)
        shown = self.view()
        self.assertEqual((len(shown.fills_dumps), len(shown.fills_plans), len(shown.fills_periods)), (0, 0, 0))
        self.assertEqual(self.state(), before, "leer no escribe nada")
        self.make_dump(name=NAME_A, priority=2)  # la de la prioridad 2 se crea primero: la lista la ordena por prioridad
        self.make_dump(name=NAME_B, layer=h2.D2_LAYER, start="entity:DMP-001", priority=1)
        self.assertEqual(self.op("des_edit_fills"), {"FINISHED"})
        self.assertEqual(self.rows_of(shown.fills_dumps), [("DMP-002", NAME_B), ("DMP-001", NAME_A)], "en el orden de la prioridad: 1 se rellena primero")
        first = shown.fills_dumps[0]
        self.assertTrue(first.detail.startswith("Escombrera exterior · prioridad 1 (1 se rellena primero) · Capacidad "), first.detail)
        lines = str(first.info).splitlines()
        self.assertEqual((len(lines), lines[-1]), (3, "Al día"))
        self.assertFalse(first.alert)
        for row in shown.fills_dumps:
            self.assertNotIn("DMP-", row.name + row.detail + row.info, "UI-08: nunca un código")
        self.assertEqual([code for code, _name in self.panels.fills_choices().dumps], ["DMP-002", "DMP-001"])
        self.made["dumps"] = ("DMP-001", "DMP-002")
        self.assertEqual(self.done_operations("des.dump"), 2)

    def done_operations(self, op_type: str) -> int:
        return int(self.rows("SELECT COUNT(*) FROM gb_operation WHERE op_type = ? AND status = 'done'", op_type)[0][0])

    # --- b: añadir, editar y quitar -----------------------------------------------------------

    def test_b_adding_editing_and_removing_a_plan_its_periods_openings_and_surplus_leaves_one_operation_each_and_what_is_wrong_writes_nothing(self) -> None:
        """RF-031-15, RF-031-13, RF-009-24, RF-008-01, UI-04, UI-18, UI-21 (T30): se crea un plan, se añaden dos periodos (cada uno con una cubicación por unidades **elegida de una lista**), se abren los
        destinos en cada uno, se declaran los excedentes de uno (**HIPÓTESIS**, con su decisor y su motivo, como parámetro de la versión) y se renombra el plan: **cada cambio deja una operación**
        ``res.edit_balance`` y el panel enseña lo guardado; un nombre vacío o repetido, una fuente que no existe, una entidad sin elegir o un excedente negativo se rechazan **sin escribir nada**."""
        self.write_column()
        self.write_cubication(CUBICATION_1, VOLUMES_1)
        self.write_cubication(CUBICATION_2, VOLUMES_2)
        before = self.edits()
        self.assertEqual(self.op(PLAN, name=PLAN_NAME), {"FINISHED"})
        self.assertEqual(self.edits(), before + 1)
        shown = self.view()
        self.assertEqual([row.name for row in shown.fills_plans], [PLAN_NAME])
        code = shown.fills_plan_code
        self.assertEqual(code, "plan_del_ensayo")
        self.made["plan"] = code
        self.assertEqual(self.panels.fills_choices().cubications, [CUBICATION_1, CUBICATION_2], "la lista de fuentes, de lo que hay en la versión")
        sources = self.res_balance.source_items(SimpleNamespace(source_kind="UNITS"), None)
        self.assertEqual([item[0] for item in sources], ["—", CUBICATION_1, CUBICATION_2])
        self.assertEqual(self.res_balance.source_items(SimpleNamespace(source_kind="ADVANCES"), None)[0][2], "No hay ningún plan de avances en esta versión: calcule antes los avances")
        self.assertEqual(self.op(PERIOD, name="Enero", source_kind="UNITS", source=CUBICATION_1), {"FINISHED"})
        self.assertEqual(self.op(PERIOD, name="Febrero", source_kind="UNITS", source=CUBICATION_2), {"FINISHED"})
        self.assertEqual(self.edits(), before + 3)
        self.assertEqual(self.rows_of(shown.fills_periods), [("enero", "Enero"), ("febrero", "Febrero")])
        self.assertIn("Estéril de la cubicación «Cubicación enero»", str(shown.fills_periods[0].info))
        self.assertEqual(shown.fills_periods[0].detail, "0 destinos abiertos")
        both = [{"name": NAME_B, "code": "DMP-002", "chosen": True}, {"name": NAME_A, "code": "DMP-001", "chosen": True}]
        self.assertEqual(self.op(OPENING, code="enero", dumps=both), {"FINISHED"})
        self.assertEqual(self.op(OPENING, code="febrero", dumps=[{"name": NAME_A, "code": "DMP-001", "chosen": True}, {"name": NAME_B, "code": "DMP-002", "chosen": False}]), {"FINISHED"})
        self.assertEqual(self.edits(), before + 5)
        self.assertEqual([row.detail for row in shown.fills_periods], ["2 destinos abiertos", "1 destino abierto"])
        self.assertIn("Abiertos: «Escombrera B», «Escombrera A»", str(shown.fills_periods[0].info))
        self.assertEqual(self.op(ADJUSTMENT, code="enero", declare=True, surplus="5.000", reexcavation="", kind="ASSUMPTION", decided_by="Samuel (IMGA)", reason=REASON), {"FINISHED"})
        self.assertEqual(self.edits(), before + 6)
        key = f"res.balance.{code}.adj.enero.surplus_m3"
        record = self.core_params.ParameterStore(self.project).get(key, version=self.v01.uid)
        self.assertEqual((record.value, str(record.kind), record.decided_by), (5000.0, "HIPÓTESIS", "Samuel (IMGA)"), "un parámetro de la versión con su tipo y su decisor")
        history = self.rows("SELECT reason FROM gb_parameter_event WHERE parameter_uid = ? ORDER BY rowid", record.uid) if self.rows(
            "SELECT name FROM sqlite_master WHERE name = 'gb_parameter_event'") else []
        self.assertTrue(not history or any(REASON in str(row[0]) for row in history))
        self.assertIn("Excedentes 5 000 m³ · re-excavación sin declarar", str(shown.fills_periods[0].info).replace(self.i18n.THIN_SPACE, " ").replace(" ", " "))
        self.assertTrue(shown.fills_periods[0].alert, "una cifra declarada sin valor va en alerta (UI-31)")
        self.assertEqual(self.op(PLAN, code=code, name="Plan del ensayo 2026"), {"FINISHED"})
        self.assertEqual(self.edits(), before + 7)
        self.assertEqual([row.name for row in shown.fills_plans], ["Plan del ensayo 2026"])
        self.assertEqual(shown.fills_plan_code, code, "el código no cambia nunca")

        written = self.state()
        for name, values in ((PLAN, {"name": "  "}), (PERIOD, {"name": "Marzo", "source_kind": "UNITS", "source": "Cubicación que no existe"}),
                             (PERIOD, {"name": " "}), (USE, {"entity": "—"}), (ADJUSTMENT, {"code": "enero", "declare": True, "surplus": "-5", "reexcavation": ""}),
                             (ADJUSTMENT, {"code": "enero", "declare": True, "surplus": "mucho", "reexcavation": ""}), (OPENING, {"code": "no_existe", "dumps": both})):
            with self.subTest(orden=name, valores=values), self.assertRaises((RuntimeError, TypeError)):
                self.op(name, **values)
            self.assertEqual(self.state(), written, f"{name}: lo que no vale no escribe nada")
        self.assertEqual(self.edits(), before + 7)
        for name, values in ((PERIOD, {"code": "enero", "name": "Enero", "source_kind": "UNITS", "source": CUBICATION_1}), (PLAN, {"code": code, "name": "Plan del ensayo 2026"})):
            self.assertEqual(self.op(name, **values), {"CANCELLED"}, f"{name}: sin cambios no hay operación")
        self.assertEqual(self.edits(), before + 7)
        self.assertEqual(self.state(), written, "ni nada más")

    # --- c: el balance obsoleto con su causa -----------------------------------------------------

    def create_balance(self) -> str:
        """El balance del plan, como lo deja «Crear balance» (el dominio): calculado sobre las curvas de los destinos y las dos cubicaciones; el uid de su operación."""
        code = self.made["plan"]
        prepared = self.balance_store.prepare_balance(self.project, self.balance_store.BalanceRequest(code), version=self.v01.uid)
        calculation = self.balance_store.balance_calculate(prepared)
        return str(self.balance_store.create_balance(self.project, calculation, decided_by=h2.PERSON).operation_uid)

    def test_c_the_balance_box_says_the_state_and_every_change_of_the_plan_leaves_the_balance_stale_with_its_cause(self) -> None:
        """RF-031-13, RF-008-26, RF-031-12, UI-25, UI-31 (T30): con el balance creado, la caja «Balance» dice **que está al día**, la holgura (el estéril cabe) y el K máximo admisible; cambiar la apertura de
        un destino en un periodo (y, después, quitar el periodo) **deja el balance obsoleto con su causa** (``dataset_changed`` de las aperturas, de los periodos) y la caja lo dice en alerta con esa causa; nada
        de lo anterior se descarta y lo congelado no cambia."""
        self.assertEqual(self.op("des_edit_fills"), {"FINISHED"})
        shown = self.view()
        self.assertEqual([line.name for line in shown.fills_balance], ["Ningún balance del plan «Plan del ensayo 2026» en esta versión: «Balance de tierras…» reparte adónde va el estéril"])
        uid = self.create_balance()
        self.refresh()
        lines = [(line.name, bool(line.alert)) for line in shown.fills_balance]
        self.assertEqual(lines[0][0], "Balance de tierras «Plan del ensayo 2026»")
        self.assertEqual(lines[1], ("Al día", False))
        self.assertTrue(lines[2][0].startswith("Holgura del balance: ") and not lines[2][1], lines[2])
        self.assertTrue(lines[3][0].startswith("K máximo admisible: ") and lines[3][0].endswith(" (con el que todavía cabe)"), lines[3])
        self.assertEqual(self.stale_causes(uid), set())
        before = self.edits()
        self.assertEqual(self.op(OPENING, code="febrero", dumps=[{"name": NAME_A, "code": "DMP-001", "chosen": False}, {"name": NAME_B, "code": "DMP-002", "chosen": True}]), {"FINISHED"})
        self.assertEqual(self.edits(), before + 1, "una operación por cambio")
        self.assertIn(("dataset_changed", self.plan_store.OPEN_TABLE), self.stale_causes(uid), "el balance, obsoleto con su causa")
        stale = [(line.name, bool(line.alert)) for line in shown.fills_balance]
        self.assertEqual(stale[1], ("Obsoleto: cambió «destinos abiertos del plan del balance»", True), "la causa, con el nombre de lo que cambió y no el de su tabla (UI-08)")
        self.assertEqual(self.states(), {"DMP-001": self.entities.EntityState.CURRENT, "DMP-002": self.entities.EntityState.CURRENT}, "los destinos no cambian: su curva es la misma")
        layout = self.drawn(show_fills_balance=True)
        self.assertTrue([item for item in layout.items if item.kind == "label" and self.alerted(item) and item.text.startswith("Obsoleto: ")], "el panel lo dice en alerta")
        self.assertEqual(self.op(REMOVE, kind="PERIOD", code="febrero"), {"FINISHED"})
        self.assertEqual(self.edits(), before + 2)
        self.assertEqual(self.rows_of(shown.fills_periods), [("enero", "Enero")])
        self.assertIn(("dataset_changed", self.plan_store.PERIOD_TABLE), self.stale_causes(uid))
        self.assertEqual(self.states(), {"DMP-001": self.entities.EntityState.CURRENT, "DMP-002": self.entities.EntityState.CURRENT})
        self.assertIsNone(self.dump_discarded(), "nada de lo anterior descarta un destino")

    @staticmethod
    def alerted(item: Any) -> bool:
        """Si el texto sale en alerta: su columna de líneas en alerta (en Blender, lo que se dibuja dentro la hereda)."""
        return bool(item.alert or (item.layout is not None and item.layout.parent is not None and item.layout.parent.alert))

    def states(self) -> dict[str, Any]:
        return {entry.record.code: entry.record.state for entry in self.entities.registry(self.project, self.v01.uid)}

    def dump_discarded(self) -> str | None:
        found = [code for code, state in self.states().items() if str(state) == "discarded"]
        return found[0] if found else None

    # --- d: quitar un destino con dependientes --------------------------------------------------

    def test_d_removing_a_dump_that_something_rests_on_says_what_rested_on_it_and_discards_nothing_until_confirmed(self) -> None:
        """UI-15, UI-20, UI-29 (T30): «Quitar» un destino es **descartarlo** (``des_entity_discard``) y su ventana dice, **antes**, lo que se apoya en él (el segundo destino parte de su superficie) y que queda
        «apoyo retirado»; sin confirmar con el motivo no se descarta nada; el botón de la fila lleva el código del destino elegido."""
        self.refresh()
        shown = self.view()
        layout = self.drawn(show_fills_dumps=True, **{"show_fills_periods": False})
        remove = [item for item in layout.items if item.kind == "operator" and item.target == "geoblender.des_entity_discard"][0]
        first = shown.fills_dumps[shown.fills_dump_index]
        self.assertEqual((remove.properties.entity, remove.icon, remove.text), (first.code, "TRASH", "Quitar"))
        cls = self.commands.registered_class("geoblender.des_entity_discard")
        fake = operator_self(cls, entity="DMP-001", reason="", in_steps=False, _plan=None)
        fake._plan = self.des_ops.GEOBLENDER_OT_des_entity_discard._read_plan(fake)
        self.assertEqual({row.entity for row in fake._plan.dependents}, {"DMP-002"})
        cls.draw(fake, bpy.context)
        texts = " ".join(fake.layout.texts())
        self.assertIn("Escombrera B", texts, "dice lo que se apoyaba en él")
        self.assertIn("Quedan como «apoyo retirado»", texts)
        self.assertIn("Motivo", fake.layout.texts())
        self.assertEqual(self.states(), {"DMP-001": self.entities.EntityState.CURRENT, "DMP-002": self.entities.EntityState.CURRENT}, "sin confirmar no se descarta nada")
        edit = self.commands.registered_class("geoblender.des_edit_dump")
        with self.assertRaises(RuntimeError) as gone:  # una orden que se queja con un error de informe sale de ``bpy.ops`` como excepción
            bpy.ops.geoblender.des_edit_dump("EXEC_DEFAULT", code="DMP-999", parameter="priority")
        self.assertIn("Ese destino ya no está en la versión activa", str(gone.exception))
        self.assertIsNotNone(edit)
        with mock.patch.object(self.des_dump, "_change_parameter", return_value={"RUNNING_MODAL"}) as opened:
            fake = operator_self(edit, code="DMP-001", parameter="spill_m", report=lambda kind, text: None, _dump_name=lambda: "Escombrera A")
            self.assertEqual(self.des_dump.GEOBLENDER_OT_des_edit_dump.execute(fake, SimpleNamespace(window=object())), {"RUNNING_MODAL"})
            opened.assert_called_once_with("des.dump.dmp_001.spill_m")
        self.assertEqual(self.states(), {"DMP-001": self.entities.EntityState.CURRENT, "DMP-002": self.entities.EntityState.CURRENT})

    # --- e: cabe y no enseña claves ------------------------------------------------------------

    TOPBAR_PX, STATUSBAR_PX = 60, 25

    def panel_tall(self, layout: FakeLayout) -> int:
        lines: dict[int, int] = {}
        for item in layout.items:
            if item.kind == "operator" and item.layout is not None and item.layout.kind == "row":
                parent = item.layout
                while parent.parent is not None and parent.parent.kind == "row":
                    parent = parent.parent
                lines[id(parent)] = lines.get(id(parent), 0) + 1
        same_line = sum(count - 1 for count in lines.values()) * dh.BUTTON_PX
        return dh.height(layout) - dh.CHROME_PX - same_line + sum(int(item.options.get("rows", 0)) * dh.FIELD_PX for item in layout.of_kind("template_list"))

    def test_e_the_panel_with_what_was_really_read_fits_under_the_bars_at_the_three_scales_and_shows_no_internal_key(self) -> None:
        """UI-01, UI-08, UI-28 (T30; la medida real es del H3, T38): el panel con lo que se leyó del proyecto (dos destinos, un plan, un periodo y el balance obsoleto) cabe bajo las barras a 1,0, 1,25 y
        1,5556 en español y en inglés con cada sección abierta sola, y ningún texto deja ver una clave interna ni un código; lo leído es de la versión activa."""
        self.refresh()
        for language in ("es", "en"):
            self.i18n.set_language(language)
            self.refresh()
            for opened in SECTIONS:
                for scale in dh.SCALES:
                    with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                        layout = self.drawn(popover=True, **{opened: True})
                    room = dh.WINDOW_PX / scale - (self.TOPBAR_PX + self.STATUSBAR_PX)
                    with self.subTest(idioma=language, seccion=opened, escala=scale):
                        self.assertLessEqual(self.panel_tall(layout), room, f"{self.panel_tall(layout)} px de {room:.0f}")
                        for text in layout.texts():
                            for forbidden in ("DMP-", "res.balance", "des.dump", "res_balplan", "des_dcc"):
                                self.assertNotIn(forbidden, text, f"UI-08: «{text}»")
        self.i18n.set_language("es")
        self.refresh()
        self.assertEqual(self.view().fills_version, self.v01.uid)


for _name, _value in vars(h2.DumpH2Test).items():  # el proyecto y las ayudas del hito H2, sin sus pruebas (que no se repiten)
    if not _name.startswith(("test_", "__")) and _name not in vars(DumpPanelOpsTest) and _name not in ("setUp", "_abc_impl"):
        setattr(DumpPanelOpsTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
