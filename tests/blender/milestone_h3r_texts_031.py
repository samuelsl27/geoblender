# SPDX-License-Identifier: GPL-3.0-or-later
"""El periodo por su nombre y «Quitar» sin balance, **con un proyecto** (spec 031, T51; hallazgos H3R-4 y H3R-5 de ``verificacion.md`` §10.3; RF-031-13, RF-031-17, RF-031-22; UI-08, UI-09).

Lo que no se ve sin proyecto (``test_h3r_texts_031``): sobre el proyecto del hito H2 de los destinos (``milestone_dump_h2``), con dos escombreras, la columna de materiales, una cubicación que cabe de sobra en
la primera y un plan de un periodo («Febrero», de código ``feb``) con las dos abiertas, las órdenes de verdad:

- (a) «Quitar» el periodo y el plan **antes de crear el balance** no dicen que un balance queda obsoleto; **con el balance creado**, sí;
- (b) «Estado de los destinos…» de la segunda escombrera, en la que el balance no coloca nada, dice «no tiene nada colocado hasta el periodo «Febrero»» (en pantalla salía «feb») y el nombre del periodo se
  lee del proyecto por la operación del balance.

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import unittest
from types import SimpleNamespace
from unittest import mock

from tests.blender import milestone_balance_dialogs as balance_dialogs
from tests.blender import milestone_dump_h2 as h2
from tests.support.fake_layout import operator_self

BALANCE, STAGE = balance_dialogs.BALANCE, balance_dialogs.STAGE
NAME_A, NAME_B, FIRST, SECOND, SWELL = h2.NAME_A, h2.NAME_B, h2.FIRST, h2.SECOND, h2.SWELL
PLAN, PERIOD, SHOWN, SOURCE = "plan_textos", "feb", "Febrero", "Cubicación de febrero"
STALE = "queda obsoleto"


class H3PeriodNamesTest(unittest.TestCase):
    """El proyecto del hito H2 y las ayudas de la T31 (``milestone_balance_dialogs``), sin sus pruebas."""

    @classmethod
    def setUpClass(cls) -> None:
        balance_dialogs.BalanceDialogOpsTest.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        cls.prepared = False

    def prepare(self) -> None:
        """Dos escombreras, la columna de materiales, una cubicación y un plan de un periodo con las dos abiertas (sin balance todavía)."""
        if type(self).prepared:
            return
        type(self).prepared = True
        self.make_dump(name=NAME_A, priority=1)
        self.make_dump(name=NAME_B, layer=h2.D2_LAYER, start="entity:DMP-001", priority=2)
        self.write_column()
        self.write_cubication(SOURCE, {"u1": round(0.5 * self.capacity_of(FIRST) / SWELL["u1"], 1), "u2": 0.0})
        self.make_plan(PLAN, (PERIOD,), ((PERIOD, FIRST), (PERIOD, SECOND)), {PERIOD: SHOWN}, {PERIOD: SOURCE})
        self.panels.refresh_fills(self.project)

    def removal(self, kind: str, code: str) -> str:
        """Lo que dice la ventana de «Quitar» (``invoke`` de la orden con el proyecto de verdad; el gestor de ventanas, de mentira)."""
        command = self.commands.registered_class("geoblender.res_remove_balance_item")
        manager = SimpleNamespace(invoke_props_dialog=mock.Mock(return_value={"RUNNING_MODAL"}))
        fake = operator_self(command, kind=kind, code=code, plan=PLAN, report=lambda level, said: self.fail(said), _preflight=lambda context: (self.project, self.v01))
        self.assertEqual(command.invoke(fake, SimpleNamespace(window=None, window_manager=manager), None), {"RUNNING_MODAL"})
        return str(fake._text)

    def test_a_removing_says_that_a_balance_is_left_out_of_date_only_when_there_is_one(self) -> None:
        """RF-031-13, UI-09 (T51; H3R-5): sin balance, ni el periodo ni el plan lo mencionan; creado el balance, los dos."""
        self.prepare()
        for kind, code in (("PERIOD", PERIOD), ("PLAN", PLAN)):
            with self.subTest(que=kind, balance=False):
                self.assertNotIn(STALE, self.removal(kind, code))
        self.assertEqual(self.op(BALANCE, plan=PLAN, in_steps=False), {"FINISHED"})
        self.assertEqual(self.op(BALANCE, confirm=True, in_steps=False), {"FINISHED"})
        self.panels.refresh_fills(self.project)
        for kind, code in (("PERIOD", PERIOD), ("PLAN", PLAN)):
            with self.subTest(que=kind, balance=True):
                self.assertIn(STALE, self.removal(kind, code))

    def test_b_the_states_name_the_period_in_which_nothing_is_placed(self) -> None:
        """RF-031-17, UI-08, UI-09 (T51; H3R-4): «Estado de los destinos…» dice «no tiene nada colocado hasta el periodo «Febrero»», no «feb»."""
        self.prepare()
        if self.des_dump.close_info(PLAN, SECOND) is None:
            self.assertEqual(self.op(BALANCE, plan=PLAN, in_steps=False), {"FINISHED"})
            self.assertEqual(self.op(BALANCE, confirm=True, in_steps=False), {"FINISHED"})
            self.panels.refresh_fills(self.project)
        self.assertEqual(self.op(STAGE, name="Estado de febrero", balance=PLAN, period="ALL", dump="ALL", in_steps=False), {"FINISHED"})
        self.addCleanup(self.des_dump.discard_stage)
        held = self.des_dump.stage_calculation()
        text = " ".join(line for line, _alert in self.des_dump._STAGE_SUMMARY.summary)
        self.assertIn(f"«{NAME_B}» no tiene nada colocado hasta el periodo «{SHOWN}»", text)
        self.assertNotIn(f"«{PERIOD}»", text)
        self.assertEqual(dict(held.calculation.prepared.job.period_names), {PERIOD: SHOWN})


for _name, _value in vars(balance_dialogs.BalanceDialogOpsTest).items():  # lo de la T31 (las ayudas y el proyecto), sin sus pruebas
    if not _name.startswith(("test_", "__")) and _name not in vars(H3PeriodNamesTest) and _name != "_abc_impl":
        setattr(H3PeriodNamesTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
