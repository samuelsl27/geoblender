# SPDX-License-Identifier: GPL-3.0-or-later
"""«Escombrera por tongadas…» en Blender, con un proyecto (spec 031, T29; HU-031-1; RF-031-01, RF-031-02, RF-031-06, RF-031-21, RF-031-22, RF-031-23; RF-015-02, RF-015-03, RF-015-29; plan 031 §5.3.3 y §5.5;
UI-12, UI-14, UI-15, UI-16, UI-18, UI-19, UI-24; comprobación manual en la T38).

:class:`GEOBLENDER_OT_des_design_waste_dump` (``geoblender.des_design_waste_dump``, de ``bl/ops/des_dump.py``) calcula con ``design.steps.dump_run`` la operación ``des.dump`` de la versión activa y, al confirmar, la
crea. Su diálogo pide el nombre, el tipo, la capa de perímetros, el perfil, la prioridad, la superficie de apoyo, el derrame y el cierre, y pliega en «Avanzado» lo que casi nunca se toca. Calcular, Crear, Cancelar y Esc
son los de las demás órdenes (``_CalculateAndCreate``): **nada se registra hasta «Crear»**. Con un tope superado no se crea sin la confirmación expresa y su motivo (RF-031-06). Lo que no necesita el proyecto
(propiedades, alturas, etiquetas, resumen, coste) está en ``test_dump_dialog``, en el «verde».

El proyecto es el del hito H2 de los destinos (``milestone_dump_h2.py``: 400 × 400 m con celdas de 2 m, el perfil ``PERFIL_DUMP``, las capas de perímetros, los terrenos y las máscaras de la 012). Las pruebas, en el
orden de sus letras sobre el mismo estado:

- (a) la orden en marcha: el diálogo propone el nombre, la capa, el perfil, la partida y la prioridad que sigue, y dice el coste antes de calcular (UI-03, UI-24);
- (b) Calcular deja el cálculo abierto con su resumen y **nada en el proyecto**; Crear registra ``des.dump``, encadena la capa de entidades y no toca la capa de perímetros (RF-015-03, RF-031-01, RF-031-20);
- (c) un tope de área superado no se crea sin la confirmación expresa ni sin su motivo (con la cifra y el tope), y con ambos se crea y queda en los ajustes con quién, cuándo y por qué (RF-031-06, UI-15);
- (d) Esc a mitad, Cancelar la confirmación y lo que se rechaza (el perímetro que se corta, la prioridad repetida, el nombre repetido…) no dejan nada y dicen la capa, el destino, el campo y el valor (RF-031-02, RF-031-23, UI-16);
- (e) «Vista previa» (por pasos, sin escribir), su paso a lo calculado y su final al cancelar (RF-031-21, UI-12);
- (f) «Crear» por pasos desde la interfaz quita la vista previa en cuanto lo guardado llega (RF-031-23);
- (g) un relleno de hueco con los apoyos de cada periodo se calcula y se crea (RF-031-18);
- (z) desactivar Geoblender descarta el cálculo abierto y la vista previa y quita la orden (principio 8).

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_dump_h2 as h2
from tests.blender import test_platform_ops as platform_ops
from tests.support import blender_ext, dialog_height, step_modals
from tests.support.fake_layout import draw, operator_self

DESIGN = "geoblender.des_design_waste_dump"
DESIGN_CLASS = "GEOBLENDER_OT_des_design_waste_dump"
DUMP_TYPE = "des.dump"
ESCAPE = SimpleNamespace(type="ESC", value="PRESS")
PERSON = h2.PERSON
REASON = "El perímetro es el del proyecto de explotación"
NAME_A, NAME_B, NAME_C = "Escombrera A", "Escombrera B", "Escombrera C"
LAYER_C, LAYER_Z = "gis_fea_dlg_c", "gis_fea_dlg_z"
BOX_C, BOX_Z = (310.0, 160.0, 380.0, 240.0), (310.0, 260.0, 380.0, 330.0)
"""Las capas de perímetros de esta prueba (disjuntas de las del hito H2, de los demás destinos y del hueco: dos perímetros no se cruzan, RF-031-02)."""


class DumpDialogOpsTest(unittest.TestCase):
    """El proyecto del hito H2 de los destinos con la extensión habilitada, para toda la clase."""

    @classmethod
    def setUpClass(cls) -> None:
        h2.DumpH2Test.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        cls.commands = h2._module("bl.ui.commands")
        cls.panels = h2._module("bl.ui.des_panels")
        cls.dump_panels = h2._module("bl.ui.dump_panels")
        cls.des_dump = h2._module("bl.ops.des_dump")
        cls.core_ops = h2._module("bl.ops.core")
        for layer, label, box in ((LAYER_C, NAME_C, BOX_C), (LAYER_Z, "Al apagar", BOX_Z)):
            cls.write_layer(layer, "polygon", (h2.box_entity(box),), (("nombre", "TEXT"),), ((label,),))
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        cls.refresh()

    @classmethod
    def refresh(cls) -> None:
        """Las listas del diálogo, leídas de nuevo del proyecto (lo que hace ``invoke``)."""
        cls.panels.refresh_choices(cls.project)
        cls.panels.refresh_platform_choices(cls.project)
        cls.dump_panels.refresh_choices(cls.project)

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    # --- Ayudas -------------------------------------------------------------------------------

    @property
    def order(self) -> Any:
        return self.commands.registered_class(DESIGN)

    @property
    def preview(self) -> Any:
        return self.des_dump._dump_preview()

    def form(self, **values: Any) -> dict[str, Any]:
        """Lo pedido en el diálogo para la primera escombrera: el perímetro cuadrado de 200 m sobre el terreno llano, el perfil de los valores de prueba, sin derrame y a su capacidad máxima."""
        return {"name": NAME_A, "kind": "exterior", "layer": h2.D1_LAYER, "name_field": "nombre", "profile": h2.PROFILE, "priority": 1, "start": self.terrain["llano_a"], "spill": "0",
                "closing": "capacity", "metric": "exact", "in_steps": False, **values}

    def calculate_dump(self, form: dict[str, Any]) -> Any:
        """«Calcular» desde un guion: el cálculo abierto de la sesión."""
        self.assertEqual(bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", **form), {"FINISHED"})
        held = self.des_ops.calculation()
        self.assertIsNotNone(held)
        return held

    def create_dump(self, **values: Any) -> set[str]:
        """«Crear» el cálculo abierto desde un guion (la confirmación)."""
        return bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", confirm=True, in_steps=False, **values)

    def fake(self, **values: Any) -> Any:
        """El operador de mentira con todas las propiedades del diálogo en su valor de partida y lo que se dé."""
        shown: dict[str, Any] = {"name": "Escombrera", "kind": "exterior", "layer": h2.D1_LAYER, "name_pick": "none", "name_field": "", "group": "", "profile": h2.PROFILE, "priority": 1,
                                 "start": self.terrain["llano_a"], "spill": "", "closing": "capacity", "target_volume": "", "periods": "", "max_crown": "", "max_area": "", "max_volume": "",
                                 "min_crest": "", "sinks": "none", "metric": "exact", "cap_reason": "", "confirm": False, "in_steps": False, "preview": False, "confirm_caps": False,
                                 "show_more": False}
        properties = values.pop("properties", SimpleNamespace(is_property_set=lambda name: False))
        return operator_self(self.order, report=lambda kind, text: None, properties=properties, **{**shown, **values})

    def running(self) -> Any:
        found = [op for op in bpy.context.window.modal_operators if isinstance(op, self.order) and getattr(op, "_steps", None) is not None]
        self.assertEqual(len(found), 1, f"{DESIGN} no está en marcha")
        return found[0]

    def summary(self) -> list[tuple[str, bool]]:
        return [(line.name, bool(line.alert)) for line in self.panels.view().summary]

    def done_operations(self, op_type: str = DUMP_TYPE) -> int:
        return int(self.rows("SELECT COUNT(*) FROM gb_operation WHERE op_type = ? AND status = 'done'", op_type)[0][0])

    # --- a: la orden en marcha ---------------------------------------------------------------

    def test_a_the_dialog_proposes_what_it_can_deduce_and_says_the_cost_before_calculating(self) -> None:
        """UI-03, UI-04, UI-24 (T29): «Escombrera por tongadas…» propone, de lo que hay en el proyecto, un nombre que no repite el de ninguna entidad, la primera capa de polígonos, el primer perfil, la
        partida (el terreno, sin otra cadena) y la prioridad 1; el derrame y los topes **quedan vacíos** (no hay valor por defecto); el título es el del menú, el botón «Calcular destino» y el coste en segundos, dicho
        antes; y el diálogo plegado cabe a las tres escalas con las listas de este proyecto."""
        self.refresh()
        cls = self.order
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=platform_ops.window(), selected_objects=(), window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        proposal = self.fake(name="", layer="", profile="none", start="", priority=1, spill="")
        self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"})
        self.assertEqual(dialog.call_args.kwargs["title"], "Escombrera por tongadas…")
        self.assertEqual(dialog.call_args.kwargs["confirm_text"], "Calcular destino")
        self.assertTrue(proposal.in_steps)
        offered = [identifier for identifier, _label, _about in self.panels.platform_start_items(None, None)]
        self.assertEqual(proposal.name, "Destino del estéril 1")
        self.assertEqual(proposal.layer, LAYER_C, "la primera capa de polígonos, por nombre")
        self.assertEqual(proposal.profile, h2.PROFILE)
        self.assertIn(proposal.start, offered)
        self.assertFalse(proposal.start.startswith("entity:"), "sin entidades, el terreno")
        self.assertEqual(proposal.priority, 1)
        self.assertEqual((proposal.spill, proposal.max_area, proposal.max_volume, proposal.min_crest, proposal.max_crown), ("", "", "", "", ""), "ninguna cifra minera se propone")
        self.assertTrue(self.dump_panels.current_cost().startswith("El cálculo tarda "), self.dump_panels.current_cost())
        given = self.fake(name="Mía", layer=h2.D2_LAYER, priority=7, properties=SimpleNamespace(is_property_set=lambda name: name in ("layer", "priority")))
        cls.invoke(given, context, None)
        self.assertEqual((given.name, given.layer, given.priority), ("Mía", h2.D2_LAYER, 7), "lo dado no cambia")
        shown = draw(cls, bpy.context, **{**proposal.__dict__, "spill": ""})
        self.assertEqual(dialog_height.misfits(dialog_height.height(shown)), [], f"{dialog_height.height(shown)} px")
        self.assertIn("Capa de perímetros", shown.texts())
        self.assertTrue([text for text in shown.texts() if text.startswith("El cálculo tarda")], "el coste, a la vista antes de calcular")

    # --- b: calcular y crear ------------------------------------------------------------------

    def test_b_calculate_writes_nothing_and_create_registers_the_dump_with_its_layer_of_entities(self) -> None:
        """RF-015-03, RF-031-01, RF-031-19, RF-031-20, UI-18 (T29): Calcular desde un guion deja el cálculo abierto con su resumen (el destino, su tipo, el volumen, el área, la altura, los bancos y la capacidad) y
        **nada en el proyecto**; en inglés, el título y las cifras cambian enteros. Crear registra ``des.dump`` en V01 con sus cinco datos, la prioridad como parámetro y la fila de la capa de entidades; la capa de
        perímetros no se toca y el destino no declara ninguna restricción."""
        self.refresh()
        before, layer = self.state(), self.rows(f'SELECT * FROM "{h2.D1_LAYER}" ORDER BY fid')
        held = self.calculate_dump(self.form())
        self.assertEqual((held.op_type, held.name, held.version, held.entity.code), (DUMP_TYPE, NAME_A, "V01", h2.FIRST))
        self.assertEqual(self.state(), before, "calcular no registra nada ni deja un temporal")
        view = self.panels.view()
        self.assertEqual(view.summary_title, "Destino «Escombrera A» en V01")
        summary = self.summary()
        self.assertTrue(summary[0][0].startswith("Destino «Escombrera A» · Escombrera exterior · perfil «PERFIL_DUMP»: "), summary[0])
        self.assertIn(" bancos", summary[0][0])
        self.assertTrue(summary[1][0].startswith("Relleno de "), summary[1])
        self.assertTrue(summary[2][0].startswith("Capacidad de "), summary[2])
        self.assertAlmostEqual(held.summary.capacity_m3, held.outcome.curve[-1].volume_m3)
        self.assertFalse(held.needs_cap_confirmation)
        count = len(held.warnings())
        self.assertEqual(self.order._confirm_text(self.fake(), held), "Crear destino" if not count else ("Crear destino con 1 aviso" if count == 1 else f"Crear destino con {count} avisos"))
        self.i18n.set_language("en")
        self.panels.show_summary(held)
        self.assertEqual(view.summary_title, "Dump «Escombrera A» in V01")
        self.assertTrue(self.summary()[0][0].startswith("Dump «Escombrera A» · Exterior waste dump · profile «PERFIL_DUMP»"), self.summary()[0])
        self.assertTrue(self.summary()[1][0].startswith("Fill "), self.summary()[1])
        self.i18n.set_language("es")
        self.panels.show_summary(held)
        volume = held.summary.volume_m3

        self.assertEqual(self.create_dump(), {"FINISHED"})
        self.assertIsNone(self.des_ops.calculation())
        self.assertEqual(view.summary_title, "")
        ((uid, status),) = self.rows("SELECT uid, status FROM gb_operation WHERE op_type = ?", DUMP_TYPE)
        self.assertEqual(status, "done")
        self.assertEqual([row[0] for row in self.outputs(uid)], [self.dprov.dataset_name(family, name) for family, name in (
            (self.dprov.ENTITY_SURFACE_GRID, NAME_A), (self.dprov.ENTITY_TABLE, NAME_A), (self.dprov.DUMP_CAPACITY_TABLE, "dmp_001"), (self.dprov.DUMP_FINDINGS_TABLE, "dmp_001"),
            (self.dprov.ENTITY_REPORT_TABLE, NAME_A))])
        figures = self.figures_of(uid)
        self.assertAlmostEqual(figures[("des.dump_volume_m3", self.figures_mod.scope_json({"dump": h2.FIRST}))], volume)
        self.assertEqual(self.core_params.ParameterStore(self.project).get(self.dump_key(h2.FIRST, "priority"), version=self.v01.uid).value, 1)
        self.assertEqual(self.states(), {h2.FIRST: self.entities.EntityState.CURRENT})
        self.assertIn("DMP-001", repr(self.rows('SELECT * FROM "des_enl_v01"')), "la capa de entidades tiene la fila del destino")
        self.assertEqual(self.rows(f'SELECT * FROM "{h2.D1_LAYER}" ORDER BY fid'), layer, "la capa de perímetros no se toca")

    def states(self) -> dict[str, Any]:
        return {entry.record.code: entry.record.state for entry in self.entities.registry(self.project, self.v01.uid)}

    # --- c: un tope superado -----------------------------------------------------------------

    def test_c_a_cap_that_is_passed_is_not_created_without_the_express_confirmation_and_its_reason(self) -> None:
        """RF-031-06, UI-15, UI-19 (T29): una escombrera con un tope de área de 1.000 m² que el perímetro pasa calcula, y su resumen lo dice **en ámbar con la cifra y el tope**; «Crear» se llama «Confirmar y crear
        destino»; no se crea sin la confirmación expresa ni, confirmada, sin su motivo (el cálculo sigue abierto y no hay nada escrito); con ambos se crea y la confirmación queda en los ajustes con su motivo,
        quién y cuándo."""
        self.refresh()
        held = self.calculate_dump(self.form(name=NAME_B, layer=h2.D2_LAYER, start="entity:DMP-001", priority=2, max_area="1000"))
        self.assertTrue(held.needs_cap_confirmation)
        alerts = [text for text, alert in self.summary() if alert and "supera su tope" in text]
        self.assertTrue(alerts, self.summary())
        self.assertIn("1 000 m²", alerts[0].replace(self.i18n.THIN_SPACE, " "))
        self.assertEqual(self.order._confirm_text(self.fake(), held), "Confirmar y crear destino")
        before = self.state()
        for values, text in (({}, "Confírmelo de forma expresa, con su motivo, para crear el destino"), ({"confirm_caps": True}, "Escriba el motivo de aceptar lo que pasa del tope"),
                             ({"confirm_caps": True, "cap_reason": "  "}, "Escriba el motivo de aceptar lo que pasa del tope")):
            with self.subTest(values=values):
                with self.assertRaises(RuntimeError) as caught:  # una orden que se queja con un error de informe sale de ``bpy.ops`` como excepción
                    self.create_dump(**values)
                self.assertIn(text, str(caught.exception))
                self.assertIsNotNone(self.des_ops.calculation(), "el cálculo sigue abierto")
                self.assertEqual(self.state(), before)
        self.assertEqual(self.create_dump(confirm_caps=True, cap_reason=REASON), {"FINISHED"})
        ((settings,),) = self.rows("SELECT settings FROM gb_operation WHERE op_type = ? AND status = 'done' ORDER BY fid DESC LIMIT 1", DUMP_TYPE)
        (confirmed,) = json.loads(settings)["caps_confirmed"]
        self.assertEqual((confirmed["dump"], confirmed["cap"], confirmed["reason"], confirmed["decided_by"]), (h2.SECOND, "area_m2", REASON, self.project.session.user_host))
        self.assertGreater(confirmed["value"], 1000.0)
        self.assertEqual(self.done_operations(), 2)

    # --- d: Esc, cancelar y lo rechazado -------------------------------------------------------

    def test_d_esc_cancel_and_what_is_refused_leave_nothing(self) -> None:
        """RF-031-23, RF-031-02, RF-015-29, UI-16, UI-09 (T29): Esc **a mitad** del cálculo, Cancelar la confirmación y lo que se rechaza —el perímetro que se corta, la prioridad repetida, el nombre repetido, el
        derrame sin escribir, un perfil que falta— no dejan nada (0 escrituras); cada rechazo dice el destino, el campo y el valor; Esc dice que no queda nada a medias."""
        self.refresh()
        free = lambda **values: {**self.form(name="Libre", start="entity:DMP-002", layer=LAYER_C, priority=3), **values}  # noqa: E731 - de cada superficie parte una sola entidad
        before = self.state()
        with mock.patch.object(self.des_ops, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", **free(name="Esc", in_steps=True)), {"RUNNING_MODAL"})
        modal = self.running()
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S  # un paso por evento
        for _ in range(3):
            self.assertEqual(modal.modal(bpy.context, step_modals.TIMER), {"RUNNING_MODAL"})
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertIn("Cálculo cancelado: no queda nada a medias", modal.report_log)
        self.assertIsNone(modal._steps)
        self.assertIsNone(self.des_ops.calculation())
        self.assertEqual(self.state(), before)

        self.calculate_dump(free(name="Cancelada"))
        self.order.cancel(operator_self(self.order, confirm=True, in_steps=False), bpy.context)
        self.assertIsNone(self.des_ops.calculation())
        self.assertEqual(self.state(), before)

        for changes, texts in (({"name": " "}, ("Escriba el nombre del destino",)),
                               ({"name": NAME_A}, (f"El nombre «{NAME_A}» ya lo tiene la entidad «{NAME_A}» en V01",)),
                               ({"priority": 1}, ("los destinos «Libre» y «Escombrera A» tienen la misma prioridad", "= 1")),
                               ({"layer": h2.BOWTIE_LAYER, "name": "Lazo"}, (f"Capa «{h2.BOWTIE_LAYER.removeprefix('gis_fea_')}», destino «Lazo»", "se corta a sí mismo")),
                               ({"spill": ""}, ("Escriba el derrame admitido en metros",)),
                               ({"spill": "abc"}, ("«abc» no es un número",))):
            with self.subTest(cambios=changes):
                with self.assertRaises(RuntimeError) as caught:
                    bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", **free(**changes))
                for text in texts:
                    self.assertIn(text, str(caught.exception))
                self.assertNotIn("des.dump", str(caught.exception).replace("des.dump_", ""), "UI-08: ninguna clave interna")
                self.assertIsNone(self.des_ops.calculation())
                self.assertEqual(self.state(), before)

    # --- e: la vista previa ---------------------------------------------------------------------

    def test_e_the_preview_is_prepared_in_steps_follows_the_calculation_and_goes_away(self) -> None:
        """RF-031-21, RF-031-23, UI-12, UI-16, UI-18 (T29): el botón «Vista previa» (la misma orden con ``preview``) **prepara por pasos, sin escribir ni calcular**, y activa la vista previa de **ese** destino con
        lo pedido (el perímetro con su prioridad); tras calcular, le da lo calculado; se quita al cancelar el diálogo y con Esc; un diálogo a medias (un número que no lo es) no activa nada."""
        preview = self.preview
        self.addCleanup(preview.disable)
        self.refresh()
        before = self.state()
        form = self.form(name=NAME_C, layer=LAYER_C, start=self.terrain["llano_ciclo"], priority=3)
        self.assertEqual(bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", preview=True, **form), {"FINISHED"})
        self.assertTrue(preview.enabled())
        (job,) = preview.current().jobs
        self.assertEqual((job.spec.name, job.spec.priority, preview.current().outcomes), (NAME_C, 3, {}))
        self.assertEqual(self.state(), before, "la vista previa no escribe")
        held = self.calculate_dump(form)
        self.assertTrue(preview.enabled())
        self.assertIs(preview.current().outcomes[held.entity.code], held.outcome, "tras calcular, la vista previa es la de lo calculado")
        self.order.cancel(operator_self(self.order, confirm=True, in_steps=False), bpy.context)
        self.assertFalse(preview.enabled(), "cancelar la ventana de crear la quita")
        self.assertEqual(self.state(), before)
        with mock.patch.object(self.des_ops, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", preview=True, **{**form, "in_steps": True}), {"RUNNING_MODAL"})
            modal = self.running()
            self.assertEqual(modal._status_text(SimpleNamespace(done=1, total=4)), "Preparando la vista previa del destino… 25 % · Esc: cancelar")
            self.assertEqual(step_modals.drive(modal, bpy.context)[0], {"FINISHED"})
        self.assertTrue(preview.enabled(), "preparada por pasos desde la interfaz")
        preview.disable()
        with mock.patch.object(self.des_ops, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", preview=True, **{**form, "in_steps": True}), {"RUNNING_MODAL"})
        modal = self.running()
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        self.assertEqual(modal.modal(bpy.context, step_modals.TIMER), {"RUNNING_MODAL"})
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertIn("Vista previa cancelada: no se ha escrito nada", modal.report_log)
        self.assertFalse(preview.enabled(), "Esc la quita")
        self.assertEqual(self.state(), before)
        with self.assertRaises(RuntimeError):
            bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", preview=True, **{**form, "spill": "abc"})
        self.assertFalse(preview.enabled(), "un diálogo a medias no activa nada")

    # --- f: crear por pasos y la vista previa -----------------------------------------------------

    def test_f_creating_by_steps_from_the_interface_removes_the_preview(self) -> None:
        """RF-031-23, RF-031-21 (la vía real de la interfaz: ``_CreatesInSteps._creation_steps`` → ``_after_registered``): «Crear» **por pasos**, con ventana, deja el destino, pone al día la capa de entidades y
        quita la vista previa en cuanto lo guardado llega; antes, con el cálculo abierto, sigue encendida."""
        preview = self.preview
        self.addCleanup(preview.disable)
        self.refresh()
        form = self.form(name=NAME_C, layer=LAYER_C, start=self.terrain["llano_ciclo"], priority=3)
        self.assertEqual(bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", preview=True, **form), {"FINISHED"})
        self.assertTrue(preview.enabled())
        with mock.patch.object(self.des_ops, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", **{**form, "in_steps": True}), {"RUNNING_MODAL"})
            self.assertEqual(step_modals.drive(self.running(), bpy.context)[0], {"FINISHED"})
            self.assertTrue(preview.enabled(), "calculada y sin crear, la vista previa sigue")
            self.assertIsNotNone(self.des_ops.calculation())
            self.assertEqual(bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", confirm=True, in_steps=True), {"RUNNING_MODAL"})
            self.assertEqual(step_modals.drive(self.running(), bpy.context)[0], {"FINISHED"})
        self.assertFalse(preview.enabled(), "se quita al crear el destino por pasos")
        self.assertIn(NAME_C, [entry.record.name for entry in self.entities.registry(self.project, self.v01.uid)])
        self.assertEqual(self.done_operations(), 3)
        self.assertIn("DMP-003", repr(self.rows('SELECT * FROM "des_enl_v01"')))

    # --- g: un relleno de hueco ---------------------------------------------------------------------

    def test_g_a_pit_fill_is_calculated_and_created_with_the_supports_of_each_period(self) -> None:
        """RF-031-18, RF-031-01, RF-031-02, UI-04 (T29): un relleno de hueco pide la cota máxima y los apoyos de cada periodo (que se teclean por su nombre o su identificador, en el orden de los periodos); se
        calcula y se crea con la capacidad de cada periodo —cero antes de excavar— y sus apoyos como parámetros; sin ellos, el dominio lo rechaza con su campo."""
        self.refresh()
        periods = f"feb={self.terrain['hueco_feb']}; ene={self.terrain['hueco_ene']}"
        form = self.form(name="Relleno del hueco", kind="hole", layer=h2.HOLE_LAYER, start=self.terrain["llano_c"], priority=4, max_crown=str(int(h2.GROUND)), periods=periods)
        with self.assertRaises(RuntimeError) as caught:
            bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", **{**form, "periods": ""})
        self.assertIn("Relleno del hueco", str(caught.exception))
        self.assertIsNone(self.des_ops.calculation())
        held = self.calculate_dump(form)
        self.assertEqual(held.summary.kind, "hole")
        self.assertTrue(self.summary()[0][0].startswith("Destino «Relleno del hueco» · Relleno de hueco"), self.summary()[0])
        self.assertEqual(self.create_dump(), {"FINISHED"})
        self.assertEqual(self.done_operations(), 4)
        feb, ene = (self.dump_model.capacity_of(held.outcome.curve, period) for period in ("feb", "ene"))
        self.assertEqual(feb, 0.0, "antes de excavar, nada")
        self.assertGreater(ene, 0.0)
        parameters = self.core_params.ParameterStore(self.project)
        self.assertEqual(parameters.get(self.dump_key("DMP-004", "support.feb"), version=self.v01.uid).value, self.terrain["hueco_feb"])
        self.assertEqual(self.settings_of(self.operation_uid("DMP-004"))["periods"], ["feb", "ene"])

    # --- z: desactivar --------------------------------------------------------------------------------

    def test_z_disabling_geoblender_removes_the_command_the_open_calculation_and_the_preview(self) -> None:
        """Principio 8, D-14 de la 013, RF-031-21: con un cálculo abierto y la vista previa activa, desactivar Geoblender los descarta (ni un temporal ni la vista previa) y quita la orden."""
        self.refresh()
        preview = self.preview
        form = self.form(name="Al apagar", layer=LAYER_Z, start=self.terrain["llano_p"], priority=5)
        self.assertEqual(bpy.ops.geoblender.des_design_waste_dump("EXEC_DEFAULT", **form, preview=True), {"FINISHED"})
        self.calculate_dump(form)
        self.assertTrue(preview.enabled())
        blender_ext.release()
        self.assertIsNone(getattr(bpy.types, DESIGN_CLASS, None))
        self.assertFalse(preview.enabled())
        self.assertEqual([path.name for path in Path(self.project.root).rglob("*") if ".tmp" in path.name], [], "ni un temporal")


for _name, _value in vars(h2.DumpH2Test).items():  # el proyecto y las ayudas del hito H2, sin sus pruebas (que no se repiten)
    if not _name.startswith(("test_", "__")) and _name not in vars(DumpDialogOpsTest) and _name not in ("setUp", "_abc_impl"):
        setattr(DumpDialogOpsTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
