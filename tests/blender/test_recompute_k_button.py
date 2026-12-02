# SPDX-License-Identifier: GPL-3.0-or-later
"""«Recalcular lo obsoleto» **por el botón de verdad** tras cambiar un K, con los estados de los destinos (spec 031, T45; hallazgo H3-5 de la verificación; RF-031-13, RF-031-17; H-19, T23b; UI-09, UI-25).

En el H3 con el ratón, tras cambiar el K de una unidad (el balance y los estados obsoletos), una pasada de «Recalcular lo obsoleto» dejaba **9 → 2**: la segunda decía «No hay nada que recalcular» y la barra de
estado seguía en «! 2 obsoletos». El hito H2 lo asienta con ``recompute_settled_steps`` y no lo veía: su K (el de ``u2``) no cambia **qué** (destino, periodo) tiene volumen colocado. Con el de ``u1`` sí: el estado
rehecho ya no escribe dos de los estados que escribía el anterior, y **los datos que escribió una operación sustituida y la nueva ya no escribe siguen vigentes** (``docs/trampas.md``; la T13 de la 016 lo
resolvió para los acopios con ``retire_vanished``): quedaban obsoletos (con la causa del estado viejo) y sin operación vigente que los rehiciera.

El proyecto es el del hito H2 de los destinos (``milestone_dump_h2``, hasta el estado por periodo y con ``V01.r1`` congelada: tres destinos, un plan del balance de tres periodos y sus estados); el K se cambia con la orden de la 008
(``geoblender.core_set_parameter``) y se recalcula con **la orden real** (``geoblender.core_recompute_stale``, el modal movido a mano con los temporizadores de ``des`` y ``res``), no con ``settle()``.
"""

import unittest
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_dump_h2 as h2
from tests.support import blender_ext

TIMER = type("TimerEvent", (), {"type": "TIMER", "value": "NOTHING"})()
HISTORY = ("test_a", "test_b", "test_c", "test_d", "test_e", "test_f", "test_g", "test_h")
_H2_TESTS: dict[str, Any] = {}
REASON = "Se ajusta el esponjado de la unidad 1 con el ensayo de campo"
NOTHING = "No hay nada que recalcular"
STAGE_ROLE = "dump_stage"


class RecomputeKButtonTest(unittest.TestCase):
    """El proyecto del hito H2 de los destinos hasta la revisión congelada con sus estados, para toda la clase (las pruebas, en el orden de sus letras)."""

    @classmethod
    def setUpClass(cls) -> None:
        h2.DumpH2Test.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        cls.session = h2._module("bl.ops.core_provenance")
        cls.stale = h2._module("core.provenance.stale")
        helper = cls("test_a_the_k_that_changes_which_states_exist_is_settled_by_the_button")
        for key in HISTORY:
            _H2_TESTS[key](helper)

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    # --- Ayudas -----------------------------------------------------------------------------------

    def press(self) -> Any:
        """«Recalcular lo obsoleto»: la orden real (``core_recompute_stale``), con el modal movido a mano. Devuelve la orden (su informe y su resultado)."""
        with mock.patch.object(self.des_ops, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.core_recompute_stale("EXEC_DEFAULT"), {"RUNNING_MODAL"})
            found = [op for op in bpy.context.window.modal_operators
                     if isinstance(op, self.session.GEOBLENDER_OT_core_recompute_stale) and getattr(op, "_steps", None) is not None]
            op = found[0]
            for _ in range(5000):
                state = op.modal(bpy.context, TIMER)
                self.res_ops.res_tick()
                self.des_ops.des_tick()
                if state != {"RUNNING_MODAL"}:
                    self.assertEqual((self.res_ops.pending_runs(), self.des_ops.pending_runs()), ([], []))
                    return op
        self.fail("«Recalcular lo obsoleto» no termina")

    def obsolete(self) -> int:
        """El «! n obsoletos» de la barra de estado."""
        return int(self.stale.counts(self.project).obsolete)

    def current_states(self) -> list[str]:
        """Los estados vigentes del proyecto (los datos ``des_dst_…``)."""
        return [str(name) for (name,) in self.rows("SELECT name FROM gb_dataset WHERE name LIKE 'des_dst_%' AND status = 'current' ORDER BY name")]

    def states_of(self, uid: str) -> list[str]:
        """Los estados que escribió la operación ``uid``."""
        return [str(name) for (name,) in self.rows("SELECT d.name FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' "
                                                   "AND io.role = ? ORDER BY d.name", uid, STAGE_ROLE)]

    # --- a: el K que cambia qué estados hay -------------------------------------------------------

    def test_a_the_k_that_changes_which_states_exist_is_settled_by_the_button(self) -> None:
        """RF-031-13, RF-031-17, UI-09, UI-25 (T45; H3-5): con el K de ``u1`` cambiado por la orden de la 008 (el balance y **todos** los estados obsoletos), **una** pulsación de «Recalcular lo obsoleto» (la orden
        real) deja todo vigente: ninguna operación y ningún dato obsoleto («! 0 obsoletos»), los estados vigentes son **los que escribe el estado nuevo** (los que ya no tienen volumen colocado pasan a sustituidos) y
        la segunda pulsación dice «No hay nada que recalcular» con la barra a cero. Los estados retirados quedan como historia y **lo congelado no cambia** y se reproduce (RF-031-13, RF-009-11)."""
        before = self.states_of(self.current_stage())
        self.assertGreaterEqual(len(before), 6, "el estado por periodo del hito tiene sus estados")
        self.assertEqual(sorted(self.current_states()), sorted(before))
        self.assertEqual(bpy.ops.geoblender.core_set_parameter(key=self.swell_key("u1"), value="1,0", reason=REASON), {"FINISHED"})
        self.assertGreater(self.obsolete(), len(before), "el balance y los estados quedan obsoletos")
        first = self.press()
        self.assertIn("Operaciones recalculadas: 2", first.report_log)
        after = self.states_of(self.current_stage())
        self.assertNotEqual(after, before, "el K de u1 cambia qué (destino, periodo) tiene volumen: el estado nuevo no escribe alguno de los viejos")
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []), "ninguna operación vigente queda obsoleta")
        self.assertEqual(self.current_states(), after, "los estados vigentes son los que escribe el estado nuevo: los demás pasan a sustituidos")
        self.assertEqual(self.obsolete(), 0, "la barra de estado no dice «! n obsoletos»")
        second = self.press()
        self.assertEqual(second.report_log, [NOTHING])
        self.assertEqual(self.obsolete(), 0)
        for name in sorted(set(before) - set(after)):  # lo retirado se conserva como historia
            self.assertEqual({status for (status,) in self.rows("SELECT status FROM gb_dataset WHERE name = ?", name)}, {"superseded"}, name)
        self.assertEqual(self.frozen_snapshot(self.made["r1"]), self.made["r1_snapshot"], "lo congelado no cambia (RF-031-13)")
        self.assert_reproduced(self.made["r1"], self.ROLES)
        print(f"T45: tras el K de u1, una pulsación deja todo vigente ({len(before)} estados antes, {len(after)} después)")


for _name, _value in vars(h2.DumpH2Test).items():
    if _name.startswith("__") or _name == "_abc_impl" or _name in vars(RecomputeKButtonTest):
        continue
    if _name.startswith("test_"):
        _H2_TESTS["_".join(_name.split("_", 2)[:2])] = _value
    else:
        setattr(RecomputeKButtonTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
