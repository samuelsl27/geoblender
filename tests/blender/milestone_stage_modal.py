# SPDX-License-Identifier: GPL-3.0-or-later
"""«Estado de los destinos…» ▸ «Calcular estados» y «Crear estado» **por el modal de verdad**, con un proyecto (spec 031, T43; hallazgo H3-1 de la verificación; RF-031-17, RF-031-23; HU-031-3; UI-09, UI-14).

En el H3 con el ratón, «Calcular estados» mostraba «'StageOutcome' object has no attribute 'name'»: el modal tomaba **el primer** paso con resultado (el del cálculo, un ``StageOutcome``) y no el ``StageCalculation``
que se cede después. Las pruebas de la T31 (``milestone_balance_dialogs``) calculaban por el camino «de golpe» (``in_steps=False``, ``_drain`` toma el último) o paraban el modal con Esc a mitad: no lo vieron.

Aquí el cálculo y la creación **van por el modal** (``in_steps=True``: la orden devuelve ``RUNNING_MODAL`` y se le dan eventos del temporizador, uno cada vez, hasta que acaba, como hace la interfaz), sobre el
proyecto del hito H2 de los destinos (``milestone_dump_h2``: 400 × 400 m con celdas de 2 m, el perfil ``PERFIL_DUMP``, las máscaras de la 012) con una escombrera y la columna de materiales, y dos planes del
balance (**3 y 9 periodos**, de una escombrera abierta en todos: 3 y 9 estados). Para cada uno:

- **calcular** por el modal termina (``FINISHED``) **sin ningún error en el informe**, deja el cálculo abierto con su resumen y **nada en el proyecto**, y su resultado es **idéntico al del camino «de golpe»**
  (las filas, los hallazgos, las cifras y las notas del ``StageOutcome``);
- **crear** por el modal registra ``des.dump_stage`` con **la misma tabla** (y una rejilla por estado) que el camino «de golpe».

Desde la T54, además, **«Crear estado» y «Crear balance» pulsados en el pie de su ventana, en el orden de Blender** (el ``cancel()`` de la ventana antes del primer paso del modal): registran lo suyo (el estado, con sus capas)
y Esc no deja nada.

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_balance_dialogs as balance_dialogs
from tests.blender import milestone_dump_h2 as h2
from tests.support import step_modals
from tests.support.fake_layout import operator_self

BALANCE, STAGE = balance_dialogs.BALANCE, balance_dialogs.STAGE
NAME_A, FIRST, SWELL = h2.NAME_A, h2.FIRST, h2.SWELL
COUNTS = (3, 9)
PERIODS = tuple(f"p{index}" for index in range(1, 10))
SHOWN = {period: f"Periodo {period[1:]}" for period in PERIODS}
SOURCES = {period: f"Cubicación {period}" for period in PERIODS}
PLANS = {3: "plan_tres", 9: "plan_nueve"}


class StageModalTest(unittest.TestCase):
    """El proyecto del hito H2 y las ayudas de la T31 (``milestone_balance_dialogs``), sin sus pruebas, con una escombrera y los dos planes."""

    @classmethod
    def setUpClass(cls) -> None:
        balance_dialogs.BalanceDialogOpsTest.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        cls.dumped = False

    # --- Ayudas -----------------------------------------------------------------------------------

    def prepare(self) -> None:
        """Una escombrera (al volumen de su capacidad), la columna de materiales, nueve cubicaciones que juntas ocupan la mitad de su capacidad y los dos planes con su balance creado."""
        if type(self).dumped:
            return
        type(self).dumped = True
        self.make_dump(name=NAME_A, priority=1)
        capacity = self.capacity_of(FIRST)
        self.write_column()
        per_period = 0.5 * capacity / len(PERIODS)
        for period in PERIODS:
            self.write_cubication(SOURCES[period], {"u1": round(per_period / SWELL["u1"], 1), "u2": 0.0})
        for count, code in PLANS.items():
            periods = PERIODS[:count]
            self.make_plan(code, periods, tuple((period, FIRST) for period in periods), SHOWN, SOURCES)
        self.panels.refresh_fills(self.project)
        for code in PLANS.values():  # los dos planes declarados antes de calcular ningún balance: declarar otro plan deja obsoleto el anterior
            self.assertEqual(self.op(BALANCE, plan=code, in_steps=False), {"FINISHED"})
            self.assertEqual(self.op(BALANCE, confirm=True, in_steps=False), {"FINISHED"})
        self.panels.refresh_fills(self.project)
        self.panels.refresh_balances(self.project)

    def through_the_modal(self, **values: Any) -> tuple[set[str], list[str], int]:
        """La orden de estados **por el modal**: ``RUNNING_MODAL`` y un evento del temporizador cada vez hasta que acaba. Devuelve cómo acabó, lo que informó y cuántos eventos dio; la ventana de crear
        (``_ask_confirmation``) no se abre: se cuenta."""
        with mock.patch.object(self.des_dump, "_ask_confirmation") as ask:
            self.assertEqual(self.op(STAGE, in_steps=True, **values), {"RUNNING_MODAL"})
            modal = self.running("GEOBLENDER_OT_des_stage_dumps")
            modal.STEP_BUDGET_S = step_modals.ONE_STEP_S  # un paso por evento
            state, events = step_modals.drive(modal, bpy.context)
        self.asked = ask.call_count
        return state, list(modal.report_log), events

    def outcome_of(self, code: str) -> Any:
        """El resultado del cálculo **de golpe** del plan ``code``, y el cálculo descartado (nada queda abierto ni escrito)."""
        self.assertEqual(self.op(STAGE, name="De golpe", balance=code, period="ALL", dump="ALL", in_steps=False), {"FINISHED"})
        held = self.des_dump.stage_calculation()
        self.assertIsNotNone(held)
        outcome = held.calculation.outcome
        self.assertEqual(self.op(STAGE, discard=True), {"FINISHED"})
        return outcome

    def same_outcome(self, left: Any, right: Any) -> None:
        for field in ("rows", "findings", "figures", "notices"):
            self.assertEqual(getattr(left, field), getattr(right, field), f"{field}: el modal da lo mismo que el camino «de golpe»")
        self.assertEqual(self.stage_store.stage_table_rows(left), self.stage_store.stage_table_rows(right))
        self.assertEqual(len(left.grids), len(right.grids))

    # --- a: calcular y crear por el modal, con 3 y con 9 estados ----------------------------------

    def test_a_calculating_and_creating_the_states_through_the_modal_gives_the_same_as_the_whole_at_once_with_3_and_9_states(self) -> None:
        """RF-031-17, RF-031-23, UI-09, UI-14 (T43; H3-1): con 3 y con 9 estados, «Calcular estados» **por el modal** acaba (``FINISHED``) sin error en el informe, con el cálculo abierto, su resumen, la ventana
        de crear pedida una vez y **nada escrito**; su ``StageOutcome`` es idéntico al del camino «de golpe»; «Crear estado» por el modal registra ``des.dump_stage`` con **la tabla idéntica** a la del camino «de golpe» y una rejilla por estado, y
        suelta el cálculo."""
        self.prepare()
        for count, code in PLANS.items():
            with self.subTest(estados=count):
                whole = self.outcome_of(code)
                self.assertEqual(len([row for row in whole.rows if row.done]), count)
                database = self.database()  # tras el primer cálculo: compilar las máscaras que quedaron obsoletas es una operación propia, y ya está hecha

                state, log, events = self.through_the_modal(name=f"Por pasos {count}", balance=code, period="ALL", dump="ALL")
                self.assertEqual(state, {"FINISHED"}, log)
                self.assertGreater(events, count)
                self.assertFalse([text for text in log if "StageOutcome" in text or "attribute" in text or "Error" in text], log)
                self.assertEqual(self.asked, 1, "la ventana de crear se pide una vez")
                held = self.des_dump.stage_calculation()
                self.assertIsNotNone(held, "el cálculo queda abierto")
                self.assertEqual((held.name, held.version), (f"Por pasos {count}", "V01"))
                self.assertEqual(self.database(), database, "calcular por el modal no escribe nada")
                self.assertEqual(self.des_dump._STAGE_SUMMARY.title, f"Estado «Por pasos {count}» en V01")
                self.same_outcome(held.calculation.outcome, whole)

                digest = self.digest()
                state, log, _events = self.through_the_modal(confirm=True)
                self.assertEqual(state, {"FINISHED"}, log)
                self.assertIsNone(self.des_dump.stage_calculation(), "creado: el cálculo y su resumen se sueltan")
                uid = self.current_of(self.dprov.DUMP_STAGE, name=f"Por pasos {count}")
                self.assertEqual(self.stage_names(uid), [f"des_dst_dmp_001_{period}" for period in PERIODS[:count]])
                registered = [(row["dump"], row["period"], row["volume_m3"]) for row in self.stage_rows(uid) if not row["finding"]]
                self.assertEqual(registered, [(row.dump, row.period, row.volume_m3) for row in whole.rows], "la tabla registrada es la del camino «de golpe»")
                for name in self.stage_names(uid):
                    self.assertEqual(len(self.rows("SELECT 1 FROM gb_dataset WHERE name = ? AND status = 'current'", name)), 1, name)
                self.assertNotEqual(self.digest(), digest)
                type(self).made[f"stage_{count}"] = uid

    def test_b_the_modal_stopped_with_esc_before_its_result_leaves_nothing(self) -> None:
        """RF-031-23, UI-16 (T43): con el modal de verdad, Esc a mitad del cálculo (antes del resultado) no deja nada, y el cálculo entero después sigue valiendo (la reparación no cambia lo de Esc)."""
        self.prepare()
        before, digest = self.database(), self.digest()
        with mock.patch.object(self.des_dump, "_ask_confirmation"):
            self.assertEqual(self.op(STAGE, name="Con Esc", balance=PLANS[9], period="ALL", dump="ALL", in_steps=True), {"RUNNING_MODAL"})
        modal = self.running("GEOBLENDER_OT_des_stage_dumps")
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        state, _events = step_modals.drive(modal, bpy.context, stop_after=6)
        self.assertEqual(state, {"RUNNING_MODAL"})
        self.assertEqual(modal.modal(bpy.context, SimpleNamespace(type="ESC", value="PRESS")), {"CANCELLED"})
        self.assertIn("Cálculo cancelado: no queda nada a medias", modal.report_log)
        self.assertIsNone(self.des_dump.stage_calculation())
        self.assertEqual((self.database(), self.digest()), (before, digest), "Esc a mitad no deja nada, ni un temporal")

    def test_c_the_balance_modal_also_ends_with_its_calculation_when_driven_event_by_event(self) -> None:
        """RF-031-15, RF-031-23, UI-14 (T43; el mismo patrón, revisado): «Calcular balance» **por el modal** acaba (``FINISHED``) con el ``BalanceCalculation`` abierto y sin error en el informe (el cálculo
        del balance envuelve su resultado en el mismo paso: ``balance_store._wrapped``); lo suelta «Descartar el cálculo» y no queda nada escrito."""
        self.prepare()
        before = self.database()
        with mock.patch.object(self.res_plan, "_ask_confirmation") as ask:
            self.assertEqual(self.op(BALANCE, plan=PLANS[9], in_steps=True), {"RUNNING_MODAL"})
            modal = self.running("GEOBLENDER_OT_res_compute_balance")
            modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
            state, events = step_modals.drive(modal, bpy.context)
        self.assertEqual(state, {"FINISHED"}, modal.report_log)
        self.assertGreater(events, 1)
        self.assertEqual(ask.call_count, 1)
        held = self.res_balance.calculation()
        self.assertIsNotNone(held)
        self.assertEqual(self.database(), before, "calcular no escribe nada")
        self.assertEqual(self.op(BALANCE, discard=True), {"FINISHED"})
        self.assertIsNone(self.res_balance.calculation())


    # --- d: «Crear» desde el pie de la ventana, en el orden de Blender (T54) -------------------------

    def press_create(self, order: str, **window: Any) -> Any:
        """**La secuencia de Blender** al pulsar el botón de aceptar del pie (``test_stage_footer_create``; ``docs/trampas.md``): la orden con ``confirm`` e ``in_steps``, en otra instancia, lanza su modal y, antes de
        ningún evento del temporizador, Blender llama a ``cancel()`` de la instancia de la ventana. Devuelve el modal, que da un paso por evento."""
        cls = self.commands.registered_class(f"geoblender.{order}")
        self.assertEqual(self.op(order, confirm=True, in_steps=True), {"RUNNING_MODAL"})
        modal = self.running(f"GEOBLENDER_OT_{order}")
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        cls.cancel(operator_self(cls, confirm=True, discard=False, in_steps=False, report=lambda _kind, _text: None, **window), bpy.context)
        return modal

    def calculate_by_the_modal(self, order: str, **values: Any) -> None:
        owner = self.des_dump if order == STAGE else self.res_plan
        with mock.patch.object(owner, "_ask_confirmation"):
            self.assertEqual(self.op(order, in_steps=True, **values), {"RUNNING_MODAL"})
            modal = self.running(f"GEOBLENDER_OT_{order}")
            modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
            state, _events = step_modals.drive(modal, bpy.context)
        self.assertEqual(state, {"FINISHED"}, modal.report_log)

    def temporaries(self) -> list[str]:
        return sorted(path.name for path in Path(self.project.root).rglob("*.tmp*"))

    def current_layers(self) -> list[str]:
        return [str(uid) for (uid,) in self.rows("SELECT uid FROM gb_operation WHERE op_type = 'des.dump_layer' AND status = 'done' AND superseded_by IS NULL")]

    def test_d_create_from_the_footer_registers_the_state_and_its_layers_in_the_order_blender_calls_and_escape_leaves_nothing(self) -> None:
        """RF-031-17, RF-031-20, RF-031-23, UI-14, UI-16, UI-19 (T54), con el proyecto: «Crear estado» pulsado en el pie (Blender cierra la ventana y llama a su ``cancel()`` antes del primer paso) registra
        ``des.dump_stage`` con **la tabla idéntica** a la del camino «de golpe», sus rejillas y las capas de los destinos (T50), sin errores ni temporales; antes de eso, Esc recién pulsado y Esc a mitad de la
        creación no registran nada y dejan el proyecto **byte a byte** como estaba."""
        self.prepare()
        whole = self.outcome_of(PLANS[3])
        before, digest = self.database(), self.digest()
        for events in (0, 1, 2):  # antes del primer paso y con la tabla y el registro por hacer (al tercero se confirma y siguen las capas)
            with self.subTest(esc_tras=events):
                self.calculate_by_the_modal(STAGE, name="Pie con Esc", balance=PLANS[3], period="ALL", dump="ALL")
                modal = self.press_create(STAGE)
                if events:
                    self.assertEqual(step_modals.drive(modal, bpy.context, stop_after=events)[0], {"RUNNING_MODAL"}, modal.report_log)
                self.assertEqual(modal.modal(bpy.context, SimpleNamespace(type="ESC", value="PRESS")), {"CANCELLED"})
                self.assertIsNone(self.des_dump.stage_calculation())
                self.assertEqual((self.database(), self.digest(), self.temporaries()), (before, digest, []), "Esc no deja nada, ni un temporal")
        self.calculate_by_the_modal(STAGE, name="Desde el pie", balance=PLANS[3], period="ALL", dump="ALL")
        modal = self.press_create(STAGE)
        state, _events = step_modals.drive(modal, bpy.context)
        self.assertEqual(state, {"FINISHED"}, modal.report_log)
        self.assertFalse([text for text in modal.report_log if "descart" in text], modal.report_log)
        uid = self.current_of(self.dprov.DUMP_STAGE, name="Desde el pie")
        self.assertEqual(self.stage_names(uid), [f"des_dst_dmp_001_{period}" for period in PERIODS[:3]])
        registered = [(row["dump"], row["period"], row["volume_m3"]) for row in self.stage_rows(uid) if not row["finding"]]
        self.assertEqual(registered, [(row.dump, row.period, row.volume_m3) for row in whole.rows], "la tabla registrada es la del camino «de golpe»")
        (layers,) = self.current_layers()
        written = [tuple(row) for row in self.rows("SELECT name, locator FROM gb_dataset WHERE operation_uid = ? AND status = 'current' ORDER BY name", layers)]
        self.assertEqual(written, [("des_dfl", "des_dfl_v01"), ("des_dsl", "des_dsl_v01")])
        self.assertIsNone(self.des_dump.stage_calculation())
        self.assertEqual(self.temporaries(), [])

    def test_e_create_balance_from_the_footer_registers_it_in_the_order_blender_calls(self) -> None:
        """RF-031-15, RF-031-23, UI-14 (T54), con el proyecto: «Crear balance» pulsado en el pie, con el ``cancel()`` de la ventana antes del primer paso, registra ``res.balance`` sin decir que se haya descartado;
        Esc recién pulsado no registra nada."""
        self.prepare()
        periods = PERIODS[:2]
        self.make_plan("plan_pie", periods, tuple((period, FIRST) for period in periods), SHOWN, SOURCES)
        self.panels.refresh_fills(self.project)
        self.calculate_by_the_modal(BALANCE, plan="plan_pie")
        before, operations = self.database(), self.balance_operations()
        modal = self.press_create(BALANCE, plan="plan_pie")
        self.assertEqual(modal.modal(bpy.context, SimpleNamespace(type="ESC", value="PRESS")), {"CANCELLED"})
        self.assertEqual((self.database(), self.res_balance.calculation()), (before, None))
        self.calculate_by_the_modal(BALANCE, plan="plan_pie")
        modal = self.press_create(BALANCE, plan="plan_pie")
        state, _events = step_modals.drive(modal, bpy.context)
        self.assertEqual(state, {"FINISHED"}, modal.report_log)
        self.assertFalse([text for text in modal.report_log if "descartado: no se ha escrito" in text], modal.report_log)
        self.assertEqual(self.balance_operations(), operations + 1)
        self.assertIsNone(self.res_balance.calculation())


for _name, _value in vars(balance_dialogs.BalanceDialogOpsTest).items():  # lo de la T31 (las ayudas y el proyecto), sin sus pruebas
    if not _name.startswith(("test_", "__")) and _name not in vars(StageModalTest) and _name != "_abc_impl":
        setattr(StageModalTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
