# SPDX-License-Identifier: GPL-3.0-or-later
"""Las capas de QGIS de los hallazgos y de los estados **por las órdenes de verdad** (spec 031, T50; HU-031-1, HU-031-3; RF-031-17, RF-031-20, RF-031-13, RF-008-62; UI-09, UI-14; decisión B-1 de Samuel del
30/11/2026).

Sobre el proyecto del hito H2 de los destinos (``milestone_dump_h2``, hasta el estado por periodo y con ``V01.r1`` congelada):

- «Estado de los destinos…» ▸ «Crear estado» **por el modal** escribe, además de los estados, la operación ``des.dump_layer`` con ``des_dfl_v01`` y ``des_dsl_v01``: la tabla dice las filas de estado de **todos** los
  estados vigentes, con su nombre;
- tras cambiar el K de ``u1`` con la orden de la 008, **una** pulsación de «Recalcular lo obsoleto» (la orden real) deja todo vigente, las capas incluidas, y la tabla dice lo de los estados rehechos;
- «Quitar» un destino (``des_entity_discard``) **retira sus filas** de las dos capas.

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import unittest
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_dump_h2 as h2
from tests.blender import test_recompute_k_button as button
from tests.support import blender_ext, step_modals

STAGE = "geoblender.des_stage_dumps"
DISCARD = "geoblender.des_entity_discard"
BY_HAND = "Estado por la orden"
WHY = "El destino ya no se usa: la propiedad lo cede a la ampliación"
FINDINGS, STATES = "des_dfl_v01", "des_dsl_v01"


class DumpLayersOpsTest(unittest.TestCase):
    """El proyecto del hito H2 de los destinos hasta la revisión congelada con sus estados, para toda la clase (las pruebas, en el orden de sus letras)."""

    @classmethod
    def setUpClass(cls) -> None:
        h2.DumpH2Test.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        cls.session = h2._module("bl.ops.core_provenance")
        cls.stale = h2._module("core.provenance.stale")
        cls.des_dump = h2._module("bl.ops.des_dump")
        cls.dump_layer = h2._module("design.dump_layer")
        cls.panels = h2._module("bl.ui.dump_panels")
        helper = cls("test_a_creating_the_states_by_the_order_writes_the_two_layers")
        for key in button.HISTORY:
            button._H2_TESTS[key](helper)
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    # --- Ayudas -----------------------------------------------------------------------------------

    press = button.RecomputeKButtonTest.press
    obsolete = button.RecomputeKButtonTest.obsolete

    def live_stage_rows(self) -> list[tuple[Any, ...]]:
        """Las filas de estado de las tablas ``des_dsr_`` de **todos** los estados vigentes, de los destinos que no están descartados, con el nombre de cada estado."""
        alive = {entry.record.code for entry in self.entities.registry(self.project, self.v01.uid) if str(entry.record.state) != "discarded"}
        found = []
        for (uid, settings) in self.rows("SELECT uid, settings FROM gb_operation WHERE op_type = ? AND status = 'done' AND superseded_by IS NULL ORDER BY rowid", self.dprov.DUMP_STAGE):
            name = __import__("json").loads(settings)["name"]
            tables = self.rows("SELECT d.locator FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid JOIN gb_revision r ON r.uid = (SELECT revision_uid FROM gb_operation WHERE uid = io.operation_uid) "
                               "WHERE io.operation_uid = ? AND io.direction = 'out' AND io.role = ? AND r.version_uid = ?", uid, self.dprov.DUMP_STAGE_TABLE_ROLE, self.v01.uid)
            for (table,) in tables:
                found.extend((name, dump, period, volume) for dump, period, volume in self.rows(f'SELECT dump, period, volume_m3 FROM "{table}" WHERE finding = \'\' ORDER BY fid') if dump in alive)
        return sorted(found, key=repr)

    def layer_states(self) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return sorted(((item.stage, item.dump, item.period, item.volume_m3) for item in self.dump_layer.read_states_table(conn, STATES)), key=repr)

    def layer_dumps(self) -> set[str]:
        with self.project.read() as conn:
            return {item.dump for item in self.dump_layer.read_findings_layer(conn, FINDINGS)} | {item.dump for item in self.dump_layer.read_states_table(conn, STATES)}

    def layer_writer(self) -> str:
        found = {str(uid) for (uid,) in self.rows("SELECT operation_uid FROM gb_dataset WHERE name IN ('des_dfl', 'des_dsl') AND version_uid = ? AND status = 'current'", self.v01.uid)}
        self.assertEqual(len(found), 1, found)
        (uid,) = found
        self.assertEqual(self.rows("SELECT op_type, status, superseded_by FROM gb_operation WHERE uid = ?", uid), [(self.dprov.DUMP_LAYER, "done", None)])
        return uid

    def assert_settled(self) -> None:
        self.assertEqual((self.stale_report(), self.recompute_plan(), self.obsolete()), ([], [], 0))

    # --- a: «Crear estado» por la orden ------------------------------------------------------------

    def test_a_creating_the_states_by_the_order_writes_the_two_layers(self) -> None:
        """RF-031-17, RF-031-20, RF-008-62, UI-09, UI-14: «Calcular estados» y «Crear estado» **por el modal** dejan el estado creado y, en el mismo modal, las capas al día: ``des_dfl_v01`` y ``des_dsl_v01``
        registradas por ``des.dump_layer``, con las filas de estado de los **dos** estados vigentes (el del hito y el nuevo), cada una con su nombre; ningún error en el informe."""
        if not hasattr(self, "balance_code"):
            type(self).balance_code = self.rows("SELECT settings FROM gb_operation WHERE op_type = 'res.balance' AND status = 'done' AND superseded_by IS NULL ORDER BY rowid")[0][0]
        code = __import__("json").loads(self.balance_code)["code"]
        self.panels.refresh_fills(self.project)
        self.panels.refresh_balances(self.project)
        logs: list[list[str]] = []
        for confirm in (False, True):
            values: dict[str, Any] = {"confirm": True} if confirm else {"name": BY_HAND, "balance": code, "period": "ALL", "dump": "ALL"}
            with mock.patch.object(self.des_dump, "_ask_confirmation"):
                self.assertEqual(bpy.ops.geoblender.des_stage_dumps("EXEC_DEFAULT", in_steps=True, **values), {"RUNNING_MODAL"})
                found = [op for op in bpy.context.window.modal_operators if isinstance(op, self.des_dump.GEOBLENDER_OT_des_stage_dumps) and getattr(op, "_steps", None) is not None]
                state, _events = step_modals.drive(found[0], bpy.context)
            self.assertEqual(state, {"FINISHED"}, found[0].report_log)
            logs.append(list(found[0].report_log))
        self.assertFalse([text for text in logs[1] if "Error" in text or "no se pudieron" in text.casefold()], logs[1])
        self.assertIn(f"Estado «{BY_HAND}» creado en V01", logs[1])
        self.layer_writer()
        shown = self.layer_states()
        self.assertEqual(shown, self.live_stage_rows())
        self.assertIn(BY_HAND, {row[0] for row in shown})
        self.assertGreaterEqual(len({row[0] for row in shown}), 2)

    # --- b: el botón tras un K --------------------------------------------------------------------

    def test_b_the_button_settles_the_layers_after_a_k(self) -> None:
        """RF-031-13, RF-031-17, RF-008-26, UI-09 (como la T45): con el K de ``u1`` cambiado por la orden de la 008, **una** pulsación de «Recalcular lo obsoleto» deja todo vigente, las capas incluidas; la tabla dice
        lo de los estados rehechos y la segunda pulsación, «No hay nada que recalcular»."""
        old = self.layer_writer()
        self.assertEqual(bpy.ops.geoblender.core_set_parameter(key=self.swell_key("u1"), value="1,0", reason=button.REASON), {"FINISHED"})
        self.press()
        self.assert_settled()
        self.assertNotEqual(self.layer_writer(), old)
        self.assertEqual(self.layer_states(), self.live_stage_rows())
        self.assertEqual(self.press().report_log, [button.NOTHING])

    # --- c: Esc con el estado ya creado ---------------------------------------------------------------

    def test_c_esc_while_the_layers_are_written_keeps_the_state_and_says_so(self) -> None:
        """RF-031-17, RF-031-23, UI-16 (T50): Esc **después** de crear el estado, mientras se escriben las capas, deja el estado creado y las capas como estaban, y lo dice; no queda ninguna operación en curso. La
        creación siguiente las pone al día."""
        self.panels.refresh_fills(self.project)
        self.panels.refresh_balances(self.project)
        code = __import__("json").loads(self.rows("SELECT settings FROM gb_operation WHERE op_type = 'res.balance' AND status = 'done' AND superseded_by IS NULL ORDER BY rowid")[0][0])["code"]
        with mock.patch.object(self.des_dump, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.des_stage_dumps("EXEC_DEFAULT", in_steps=False, name="Estado con Esc", balance=code, period="ALL", dump="ALL"), {"FINISHED"})
        writer = self.layer_writer()
        self.assertEqual(bpy.ops.geoblender.des_stage_dumps("EXEC_DEFAULT", in_steps=True, confirm=True), {"RUNNING_MODAL"})
        (modal,) = [op for op in bpy.context.window.modal_operators if isinstance(op, self.des_dump.GEOBLENDER_OT_des_stage_dumps) and getattr(op, "_steps", None) is not None]
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        for _event in range(5000):
            if modal._mode == "layers":
                break
            self.assertEqual(modal.modal(bpy.context, button.TIMER), {"RUNNING_MODAL"})
        self.assertEqual(modal._mode, "layers")
        self.assertEqual(modal.modal(bpy.context, type("EscEvent", (), {"type": "ESC", "value": "PRESS"})()), {"CANCELLED"})
        self.assertIn("El estado está creado; las capas de los destinos para QGIS no se han puesto al día", modal.report_log[-1])
        self.current_of(self.dprov.DUMP_STAGE, name="Estado con Esc")
        self.assertEqual(self.layer_writer(), writer, "las capas siguen como estaban")
        self.assertEqual(self.rows("SELECT uid FROM gb_operation WHERE status = 'running'"), [])
        with self.project.read() as conn:
            self.assertTrue(self.dump_layer.dump_layer_pending(self.project, conn, self.v01.uid), "quedan marcadas como atrasadas")
        for _step in self.dump_layer.dump_layer_sync_steps(self.project, self.v01.uid):
            pass
        self.assertEqual(self.layer_states(), self.live_stage_rows())

    # --- d: descartar -------------------------------------------------------------------------------

    def test_d_removing_a_dump_by_the_order_removes_its_rows_from_the_layers(self) -> None:
        """RF-031-20, RF-015-27: «Quitar» un destino del que no parte ninguno retira sus filas de las dos capas; las de los demás siguen."""
        before = self.layer_dumps()
        free = [code for code in sorted(before) if not self.entity_store.discard_plan(self.project, self.v01.uid, code).dependents]
        self.assertTrue(free, before)
        code = free[-1]
        self.assertEqual(bpy.ops.geoblender.des_entity_discard(entity=code, reason=WHY, in_steps=False), {"FINISHED"})
        after = self.layer_dumps()
        self.assertNotIn(code, after)
        self.assertEqual(after, before - {code})
        self.assertEqual(self.layer_states(), self.live_stage_rows())


for _name, _value in vars(h2.DumpH2Test).items():
    if _name.startswith("__") or _name == "_abc_impl" or _name in vars(DumpLayersOpsTest):
        continue
    if not _name.startswith("test_"):
        setattr(DumpLayersOpsTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
