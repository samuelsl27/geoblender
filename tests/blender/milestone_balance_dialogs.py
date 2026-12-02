# SPDX-License-Identifier: GPL-3.0-or-later
"""«Balance de tierras…», «Estado de los destinos…», «Cerrar al volumen del balance…» y «Exportar el balance…» en Blender, con un proyecto (spec 031, T31; HU-031-2, HU-031-3; RF-031-05, RF-031-09, RF-031-11,
RF-031-13 a RF-031-17, RF-031-19, RF-031-22, RF-031-23; HT-9; plan 031 §5.3.3 y §5.5; UI-01, UI-09, UI-10, UI-11, UI-14, UI-15, UI-16, UI-18, UI-24, UI-25; comprobación manual en la T38).

Las órdenes de ``bl/ops/res_balance.py`` y ``bl/ops/des_dump.py`` leen el plan del balance, calculan por pasos con Esc y **no escriben nada hasta «Crear»**; «Cerrar al volumen del balance…» es **la decisión de una
persona** (S-4: un cálculo nunca cambia un parámetro, ADR-0025 §5) y exige su motivo; «Exportar el balance…» escribe el CSV de lo registrado (no es operación). Lo que no necesita el proyecto (las clases, los
textos, las alturas, el resumen) está en ``test_balance_dialogs``, en el «verde».

El proyecto es el del hito H2 de los destinos (``milestone_dump_h2.py``: 400 × 400 m con celdas de 2 m, el perfil ``PERFIL_DUMP``, las capas de perímetros, los terrenos y las máscaras de la 012), con dos
escombreras, la columna de materiales (u1 y u2 estériles), tres cubicaciones por unidades y un plan de tres periodos **en el que el segundo no cabe** (la segunda escombrera se abre en el tercero). Las pruebas, en el
orden de sus letras sobre el mismo estado:

- (a) el diálogo del balance propone el plan, enseña de dónde sale el estéril de cada periodo y lo que cuesta, y no escribe nada (UI-03, UI-24, UI-29);
- (b) «Calcular» deja el cálculo abierto con su resumen y **nada en el proyecto**; el aviso de que no cabe sale **una vez, con su periodo**; «Descartar el cálculo» lo suelta; «Crear balance» registra ``res.balance`` con su tabla;
- (c) Esc a mitad del cálculo y a mitad de crear no dejan nada; crear el de un plan que ya lo tiene se niega con su porqué y no escribe (RF-031-23, UI-13, UI-16);
- (d) «Exportar el balance…» escribe el CSV de lo registrado y **coincide con la tabla**; en solo lectura vale y nunca escribe en una entrada (D-29);
- (e) «Estado de los destinos…» calcula los estados (por periodo, o todos) sin registrar nada, los crea con su tabla y sus rejillas y Esc no deja nada (RF-031-17);
- (f) **«Cerrar al volumen del balance…»** exige el motivo, no cierra el que el balance llena, cambia el cierre y el volumen del destino con su historial y **la superficie** del destino (no el contenido de su curva: el
  balance no queda obsoleto, HT-9), y uno obsoleto no se cierra (S-4, UI-25);
- (g) los diálogos con lo leído de verdad caben a las tres escalas y no enseñan ninguna clave interna (UI-01, UI-08).

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import csv
import json
import math
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_dump_h2 as h2
from tests.blender import test_platform_ops as platform_ops
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support import step_modals
from tests.support.fake_layout import draw, operator_self

BALANCE, STAGE, CLOSE, EXPORT = ("res_compute_balance", "des_stage_dumps", "des_close_dump_to_balance", "res_export_balance_csv")
ESCAPE = SimpleNamespace(type="ESC", value="PRESS")
NAME_A, NAME_B = h2.NAME_A, h2.NAME_B
FIRST, SECOND, CODE = h2.FIRST, h2.SECOND, h2.CODE
PERIODS, SHOWN, SOURCES, SWELL = h2.PERIODS, h2.SHOWN, h2.SOURCES, h2.SWELL
STAGE_NAME = "Estado del ensayo"
REASON = "Se cierra la escombrera al volumen que le coloca el balance del ensayo"
FORBIDDEN = ("res.balance", "des.dump", "res_", "des_", "_m3", "DMP-", "balplan", "target_volume_m3", "geoblender.")


class BalanceDialogOpsTest(unittest.TestCase):
    """El proyecto del hito H2 de los destinos con la extensión habilitada, para toda la clase."""

    @classmethod
    def setUpClass(cls) -> None:
        h2.DumpH2Test.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        cls.commands = h2._module("bl.ui.commands")
        cls.panels = h2._module("bl.ui.dump_panels")
        cls.des_panels = h2._module("bl.ui.des_panels")
        cls.labels = h2._module("bl.ui.labels")
        cls.res_balance = h2._module("bl.ops.res_balance")
        cls.res_plan = h2._module("bl.ops.res_plan")
        cls.des_dump = h2._module("bl.ops.des_dump")
        cls.dump_card = h2._module("design.dump_card")
        cls.balance_export = h2._module("reserves.balance_export")
        cls.balance_card = h2._module("reserves.balance_card")
        cls.gis_provenance = h2._module("gis.provenance")
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        cls.made = {}

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        patcher = mock.patch.object(self.des_dump, "_call_panel", return_value={"FINISHED"})  # ``wm.call_panel`` no se puede en ``blender -b``
        patcher.start()
        self.addCleanup(patcher.stop)

    # --- Ayudas -------------------------------------------------------------------------------

    def op(self, order: str, /, **values: Any) -> set[str]:
        return set(getattr(bpy.ops.geoblender, order)("EXEC_DEFAULT", **values))

    def refused(self, order: str, text: str, **values: Any) -> None:
        """La orden se niega (un error de informe sale de ``bpy.ops`` como excepción) diciendo ``text`` y no escribe nada."""
        before = self.state()
        with self.assertRaises(RuntimeError) as caught:
            self.op(order, **values)
        self.assertIn(text, str(caught.exception))
        self.assertEqual(self.state(), before, f"{order}: lo que se rechaza no escribe nada")

    def form(self, **values: Any) -> dict[str, Any]:
        """Lo pedido en el diálogo de «Escombrera por tongadas…»: el perímetro cuadrado de 200 m sobre el terreno llano, el perfil de los valores de prueba, sin derrame y a su capacidad máxima."""
        return {"name": NAME_A, "kind": "exterior", "layer": h2.D1_LAYER, "name_field": "nombre", "profile": h2.PROFILE, "priority": 1, "start": self.terrain["llano_a"], "spill": "0",
                "closing": "capacity", "metric": "exact", "in_steps": False, **values}

    def make_dump(self, **values: Any) -> None:
        self.des_panels.refresh_choices(self.project)
        self.des_panels.refresh_platform_choices(self.project)
        self.panels.refresh_choices(self.project)
        assert self.op("des_design_waste_dump", **self.form(**values)) == {"FINISHED"}
        assert self.op("des_design_waste_dump", confirm=True, in_steps=False) == {"FINISHED"}

    def capacity_of(self, code: str) -> float:
        """La capacidad CALCULADA de un destino, la de su curva guardada."""
        with self.project.read() as conn:
            facts = self.dump_card.read_dump_facts(conn, self.operation_uid(code))
        assert facts is not None
        return float(facts.figures["capacity_m3"])

    def fake(self, order: str, **values: Any) -> Any:
        cls = self.commands.registered_class(f"geoblender.{order}")
        shown: dict[str, Any] = {
            BALANCE: {"plan": "", "confirm": False, "in_steps": False, "discard": False},
            STAGE: {"name": "", "balance": "", "period": "ALL", "dump": "ALL", "confirm": False, "in_steps": False, "discard": False},
            CLOSE: {"balance": "", "dump": "", "decided_by": "", "reason": ""}}[order]
        self.reports: list[str] = []
        return operator_self(cls, report=lambda kind, text: self.reports.append(text), properties=SimpleNamespace(is_property_set=lambda name: False), **{**shown, **values})

    def running(self, cls_name: str) -> Any:
        found = [op for op in bpy.context.window.modal_operators if type(op).__name__ == cls_name and getattr(op, "_steps", None) is not None]
        self.assertEqual(len(found), 1, f"{cls_name} no está en marcha")
        return found[0]

    def balance_operations(self) -> int:
        return int(self.rows("SELECT COUNT(*) FROM gb_operation WHERE op_type = 'res.balance' AND status = 'done'")[0][0])

    def database(self) -> tuple[Any, ...]:
        """Lo que se vería en el proyecto (operaciones, datos y parámetros), sin los ficheros temporales de un cálculo en curso."""
        return (self.rows("SELECT uid, status FROM gb_operation ORDER BY rowid"), self.rows("SELECT uid, status, content_sha256 FROM gb_dataset ORDER BY rowid"),
                self.rows("SELECT key, scope, value FROM gb_parameter ORDER BY rowid"))

    # --- a: el diálogo del balance ----------------------------------------------------------------

    def test_a_the_balance_dialog_proposes_the_plan_says_where_the_waste_comes_from_and_what_it_costs_and_writes_nothing(self) -> None:
        """RF-031-15, RF-031-22, UI-03, UI-24, UI-29 (T31): con dos escombreras, la columna de materiales, tres cubicaciones y un plan de tres periodos (el segundo no cabe), «Balance de tierras…» propone **el plan**
        (el único), enseña **de dónde sale el estéril de cada periodo** con los destinos abiertos y lo que cuesta calcular, antes de empezar, con el botón «Calcular balance»; no escribe nada al abrirse."""
        self.make_dump(name=NAME_A, priority=1)
        self.make_dump(name=NAME_B, layer=h2.D2_LAYER, start="entity:DMP-001", priority=2)
        capacity_a, capacity_b = self.capacity_of(FIRST), self.capacity_of(SECOND)
        self.assertGreater(capacity_a, 0.0)
        self.assertGreater(capacity_b, 0.0)
        self.write_column()
        k = SWELL["u1"]
        carry = 0.3 * capacity_b
        swollen = {"feb": 0.4 * capacity_a, "ene": 0.6 * capacity_a + carry, "mar": 0.1 * capacity_b}  # en «ene» la primera se llena y quedan 0,3 de la segunda por colocar; en «mar» se abre la segunda
        volumes = {period: {"u1": round(value / k, 1), "u2": 0.0} for period, value in swollen.items()}
        for period in PERIODS:
            self.write_cubication(SOURCES[period], volumes[period])
        openings = tuple((period, FIRST) for period in PERIODS) + (("mar", SECOND),)
        self.make_plan(CODE, PERIODS, openings, SHOWN, SOURCES)
        carry = k * volumes["ene"]["u1"] - (capacity_a - k * volumes["feb"]["u1"])  # el déficit **a mano** con los volúmenes redondeados a 0,1 m³ que se escribieron
        type(self).made.update(capacity=(capacity_a, capacity_b), carry=carry, volumes=volumes, mar_swollen=k * volumes["mar"]["u1"])
        self.panels.refresh_fills(self.project)
        before = self.state()
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=platform_ops.window(), selected_objects=(), window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        proposal = self.fake(BALANCE)
        cls = self.commands.registered_class(f"geoblender.{BALANCE}")
        self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"})
        self.assertEqual(dialog.call_args.kwargs["title"], "Balance de tierras…")
        self.assertEqual(dialog.call_args.kwargs["confirm_text"], "Calcular balance")
        self.assertEqual(proposal.plan, CODE)
        self.assertTrue(proposal.in_steps)
        lines = [text for text, _alert in self.res_balance._DIALOG.lines[CODE]]
        self.assertEqual(len(lines), 3)
        self.assertIn("«Febrero»", lines[0])
        self.assertIn("estéril de la cubicación «Cubicación feb»", lines[0])
        self.assertIn("1 destino abierto", lines[0])
        self.assertIn("2 destinos abiertos", lines[2])
        self.assertTrue(self.res_balance._DIALOG.cost.startswith("Calcular el balance tarda"), self.res_balance._DIALOG.cost)
        self.assertEqual(self.state(), before, "abrir el diálogo no escribe nada")
        self.assertIsNone(self.res_balance.calculation())

    # --- b: calcular, descartar y crear -----------------------------------------------------------

    def calculate(self, **values: Any) -> Any:
        self.assertEqual(self.op(BALANCE, plan=CODE, in_steps=False, **values), {"FINISHED"})
        held = self.res_balance.calculation()
        self.assertIsNotNone(held)
        return held

    def test_b_calculating_leaves_the_calculation_open_and_nothing_written_and_the_warning_is_said_once_with_its_period(self) -> None:
        """RF-031-09, RF-031-11, RF-031-16, RF-031-19, RF-031-22, UI-09, UI-14, UI-18 (T31): «Calcular» deja el cálculo abierto con su resumen y **nada en el proyecto** (ni una operación, un dato o un parámetro);
        el aviso de que el periodo **«Enero» no cabe sale una sola vez, con su periodo y su déficit** (el exacto de la cuenta), y el balance se puede crear igualmente; «Descartar el cálculo» lo suelta sin tocar nada;
        «Crear balance» registra ``res.balance`` con su tabla (la del cálculo), la curva de cada destino por su papel y sin cambiar ninguna entrada ni la operación de ningún destino."""
        before = self.state()
        held = self.calculate()
        self.assertEqual(self.state(), before, "calcular no escribe nada")
        lines = self.res_balance.summary_lines(held.calculation)
        texts = [text for text, _alert in lines]
        self.assertTrue(texts[0].startswith(f"Balance «Plan {CODE}»"), texts[0])
        deficits = [(text, alert) for text, alert in lines if "no cabe" in text]
        self.assertEqual(len(deficits), 1, "el aviso, una sola vez")
        self.assertTrue(deficits[0][1])
        self.assertIn("«Enero»", deficits[0][0])
        carry = self.made["carry"]
        self.assertIn(self.i18n.format_number(carry, 1), deficits[0][0], "el déficit de la cuenta a mano")
        self.assertEqual(len([text for text in texts if "«Febrero»" in text and "no cabe" in text]), 0)
        for text in texts:
            for forbidden in FORBIDDEN:
                self.assertNotIn(forbidden, text, f"UI-08: «{text}»")
        self.assertEqual([item.title for item in [self.res_balance._SUMMARY]], [f"Balance «Plan {CODE}» en V01"])
        self.assertEqual([text for text, _alert in self.res_balance._SUMMARY.summary], texts, "el resumen del diálogo es el del cálculo")
        self.assertEqual(self.res_balance.confirm_text(held), "Crear balance con 1 aviso")
        self.assertEqual(self.op(BALANCE, discard=True), {"FINISHED"})
        self.assertIsNone(self.res_balance.calculation())
        self.assertEqual(self.res_balance._SUMMARY.summary, [], "el resumen se quita con el cálculo (UI-11)")
        self.assertEqual(self.state(), before)

        inputs = {name: self.sha(name) for name in ("des_dcc_dmp_001", "des_dcc_dmp_002")}
        dumps = self.rows("SELECT uid, status, superseded_by FROM gb_operation WHERE op_type = 'des.dump' ORDER BY rowid")
        held = self.calculate()
        rows = held.calculation.rows
        self.assertEqual(self.op(BALANCE, confirm=True, in_steps=False), {"FINISHED"})
        self.assertIsNone(self.res_balance.calculation(), "creado: el cálculo y su resumen se sueltan")
        self.assertEqual(self.balance_operations(), 1)
        uid = self.current_balance()
        self.assertEqual([(name, role) for name, _locator, role in self.outputs(uid)], [(f"res_bal_{CODE}", "balance")])
        self.assertEqual(self.balance_rows(uid), rows, "la tabla registrada es la del cálculo")
        self.assertEqual([name for name, role in self.inputs(uid) if role == "dump_capacity"], ["des_dcc_dmp_001", "des_dcc_dmp_002"])
        self.assertEqual({name: self.sha(name) for name in inputs}, inputs, "ninguna entrada cambia")
        self.assertEqual(self.rows("SELECT uid, status, superseded_by FROM gb_operation WHERE op_type = 'des.dump' ORDER BY rowid"), dumps, "la operación de ningún destino cambia")
        self.assertEqual(self.value(rows, "ene", "deficit_m3", cumulative=True), self.value(self.balance_rows(uid), "ene", "deficit_m3", cumulative=True))
        self.assertAlmostEqual(self.value(rows, "ene", "deficit_m3", cumulative=True), carry, delta=1e-6 * carry)
        self.assertEqual(self.value(rows, "mar", "deficit_m3", cumulative=True), 0.0, "en «mar» se abre la segunda y el déficit desaparece")
        placed = self.value(rows, "mar", "cumulative_m3", dump=SECOND)
        self.assertAlmostEqual(placed, carry + self.made["mar_swollen"], delta=1e-6 * placed)
        self.assertLess(placed, self.made["capacity"][1], "la segunda no se llena: se puede cerrar a ese volumen")
        type(self).made["placed_second"] = placed
        self.panels.refresh_fills(self.project)

    def current_balance(self) -> str:
        return self.current_of(self.rprov.BALANCE, code=CODE)

    # --- c: Esc y el plan que ya tiene balance --------------------------------------------------

    def test_c_esc_halfway_and_a_plan_that_already_has_its_balance_leave_nothing_and_say_why(self) -> None:
        """RF-031-23, UI-13, UI-16 (T31): Esc **a mitad del cálculo** y a mitad de crear no deja nada (ni una operación, un dato o un temporal) y dice que no queda nada a medias; el plan que **ya tiene su balance**
        en la versión se calcula pero «Crear» se niega diciendo que el balance se rehace con «Recalcular lo obsoleto», y no escribe nada; sin plan elegido o sin versión editable, el porqué."""
        before = self.state()
        with mock.patch.object(self.res_plan, "_ask_confirmation"):
            self.assertEqual(self.op(BALANCE, plan=CODE, in_steps=True), {"RUNNING_MODAL"})
        modal = self.running("GEOBLENDER_OT_res_compute_balance")
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S  # un paso por evento
        for _ in range(3):
            self.assertEqual(modal.modal(bpy.context, step_modals.TIMER), {"RUNNING_MODAL"})
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertIn("Cálculo cancelado: no queda nada a medias", modal.report_log)
        self.assertIsNone(modal._steps)
        self.assertIsNone(self.res_balance.calculation())
        self.assertEqual(self.state(), before)

        held = self.calculate()
        self.assertTrue(held.exists, "el plan ya tiene su balance en V01")
        self.assertEqual(self.res_balance.confirm_text(held), "No se puede crear: el plan ya tiene su balance")
        self.refused(BALANCE, "ya tiene su balance", confirm=True, in_steps=False)
        self.assertIsNotNone(self.res_balance.calculation(), "el cálculo sigue abierto hasta descartarlo")
        self.assertEqual(self.op(BALANCE, discard=True), {"FINISHED"})
        self.assertEqual(self.state(), before)

    # --- d: exportar el balance -----------------------------------------------------------------

    def read_csv(self, path: Path) -> list[list[str]]:
        raw = path.read_bytes()
        self.assertEqual(raw[:3], b"\xef\xbb\xbf", "UTF-8 con BOM, para Excel en español")
        return list(csv.reader(raw[3:].decode("utf-8").splitlines(), delimiter=";"))

    def test_d_exporting_the_balance_writes_the_csv_of_what_is_registered_and_it_matches_the_table(self) -> None:
        """RF-031-19, D-29 de la 011 (T31): «Exportar el balance…» escribe el CSV de lo registrado (BOM, «;» y coma decimal) en ``exports/`` y **sus cifras coinciden con la tabla** ``res_bal_`` (lo colocado
        acumulado de cada destino y periodo es el de la tabla, bit a bit); **no es una operación** (nada se escribe en el proyecto), no sustituye un fichero que existe sin «Sustituir», nunca escribe sobre una entrada del
        proyecto y, con el balance obsoleto, exporta avisando con su causa."""
        before = self.database()
        target = Path(self.project.root, self.gis_provenance.EXPORTS_FOLDER, "balance_ensayo.csv")
        self.assertEqual(self.op(EXPORT, plan=CODE, filepath=str(target)), {"FINISHED"})
        self.assertEqual(self.database(), before, "exportar no es una operación: no escribe en el proyecto")
        rows = self.read_csv(target)
        start = next(index for index, row in enumerate(rows) if row[:1] == ["Destinos por periodo"])
        titles = rows[start + 1]
        column = titles.index("Colocado acumulado (m³)")
        table = self.balance_rows(self.current_balance())
        names = {"DMP-001": NAME_A, "DMP-002": NAME_B}
        found = {(row[0], row[1]): row[column] for row in rows[start + 2:] if len(row) > column and row[1] in names}
        wanted = {(SHOWN[item.period], item.dump): item.value for item in table if item.quantity == "cumulative_m3" and not item.cumulative and item.dump is not None}
        self.assertEqual(set(found), set(wanted))
        for key, value in wanted.items():
            self.assertEqual(float(found[key].replace(",", ".")), value, f"{key}: el CSV es la tabla")
        export = self.balance_export.balance_export(self.project, CODE, version=self.v01.uid)
        self.assertEqual([row for row in rows if row[:1] != ["Fecha de la exportación"]], [list(row) for row in self.balance_export.csv_rows(export) if row[:1] != ("Fecha de la exportación",)])
        self.refused_export(target, "Ya existe")
        self.assertEqual(self.op(EXPORT, plan=CODE, filepath=str(target), overwrite=True), {"FINISHED"})
        self.refused_export(Path(self.project.root, "balance_dentro.csv"), "exports")
        with self.assertRaises((RuntimeError, TypeError)):  # un balance que la lista no ofrece
            self.op(EXPORT, plan="no_existe", filepath=str(Path(self.folder, "otro.csv")))
        self.assertFalse(Path(self.folder, "otro.csv").exists())

    def refused_export(self, target: Path, text: str) -> None:
        before = self.database()
        with self.assertRaises(RuntimeError) as caught:
            self.op(EXPORT, plan=CODE, filepath=str(target))
        self.assertIn(text, str(caught.exception))
        self.assertEqual(self.database(), before)

    # --- e: el estado de los destinos -----------------------------------------------------------

    def test_e_the_state_of_the_dumps_is_calculated_without_registering_anything_created_with_its_table_and_esc_leaves_nothing(self) -> None:
        """RF-031-17, RF-031-23, RF-031-22, UI-14, UI-16, UI-18 (T31): «Estado de los destinos…» propone el balance, **todos los periodos y todos los destinos**; «Calcular» deja el cálculo abierto con su resumen y
        **nada registrado** (los temporales, fuera del proyecto en cuanto se descarta); Esc a mitad no deja nada; «Crear estado» registra ``des.dump_stage`` con su tabla y la rejilla de cada estado, con el volumen
        que colocó el balance; pedir un solo periodo y un solo destino da solo los suyos; un nombre repetido se rechaza."""
        self.panels.refresh_fills(self.project)
        self.panels.refresh_balances(self.project)
        self.assertEqual([(item.code, item.name) for item in self.panels.balance_choices().items], [(CODE, f"Plan {CODE}")])
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=platform_ops.window(), selected_objects=(), window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        proposal = self.fake(STAGE)
        cls = self.commands.registered_class(f"geoblender.{STAGE}")
        before_dialog = self.state()
        self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"}, self.reports)
        self.assertEqual((proposal.balance, proposal.period, proposal.dump), (CODE, "ALL", "ALL"))
        self.assertEqual(proposal.name, f"Estado de Plan {CODE}")
        self.assertEqual(dialog.call_args.kwargs["confirm_text"], "Calcular estados")
        self.assertEqual(self.state(), before_dialog)
        self.assertEqual([item[1] for item in self.des_dump.stage_period_items(proposal, None)], ["Todos los periodos", "Febrero", "Enero", "Marzo"])
        self.assertEqual([item[1] for item in self.des_dump.stage_dump_items(proposal, None)], ["Todos los destinos", NAME_A, NAME_B])

        before = self.database()
        digest = self.digest()
        with mock.patch.object(self.des_ops, "_ask_confirmation"):
            self.assertEqual(self.op(STAGE, name=STAGE_NAME, balance=CODE, period="ALL", dump="ALL", in_steps=True), {"RUNNING_MODAL"})
        modal = self.running("GEOBLENDER_OT_des_stage_dumps")
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        for _ in range(4):
            self.assertEqual(modal.modal(bpy.context, step_modals.TIMER), {"RUNNING_MODAL"})
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertIn("Cálculo cancelado: no queda nada a medias", modal.report_log)
        self.assertEqual((self.database(), self.digest()), (before, digest), "Esc a mitad no deja nada, ni un temporal")

        self.assertEqual(self.op(STAGE, name=STAGE_NAME, balance=CODE, period="ALL", dump="ALL", in_steps=False), {"FINISHED"})
        held = self.des_dump.stage_calculation()
        self.assertIsNotNone(held)
        self.assertEqual(self.database(), before, "calcular no registra nada")
        texts = [text for text, _alert in self.des_dump._STAGE_SUMMARY.summary]
        self.assertTrue(texts[0].startswith(f"Estado «{STAGE_NAME}»"), texts[0])
        self.assertEqual(self.des_dump._STAGE_SUMMARY.title, f"Estado «{STAGE_NAME}» en V01")
        self.assertEqual(self.op(STAGE, discard=True), {"FINISHED"})
        self.assertIsNone(self.des_dump.stage_calculation())
        self.assertEqual(self.des_dump._STAGE_SUMMARY.summary, [])
        self.assertEqual((self.database(), self.digest()), (before, digest), "descartar quita los temporales")

        self.assertEqual(self.op(STAGE, name=STAGE_NAME, balance=CODE, period="ALL", dump="ALL", in_steps=False), {"FINISHED"})
        self.assertEqual(self.op(STAGE, confirm=True, in_steps=False), {"FINISHED"})
        self.assertIsNone(self.des_dump.stage_calculation())
        uid = self.current_of(self.dprov.DUMP_STAGE, name=STAGE_NAME)
        names = self.stage_names(uid)
        done = {name for name in names}
        self.assertEqual(done, {f"des_dst_dmp_001_{period}" for period in PERIODS} | {f"des_dst_dmp_002_{period}" for period in ("mar",)}, "la segunda solo tiene estado donde el balance le colocó algo")
        self.assertIn((self.rprov.dataset_name(self.rprov.BALANCE_TABLE, CODE), "balance"), self.inputs(uid))
        table = {(row.period, row.dump): row.value for row in self.balance_rows(self.current_balance()) if row.quantity == "cumulative_m3" and not row.cumulative and row.dump}
        rows = {(row["period"], row["dump"]): row for row in self.stage_rows(uid) if not row["finding"]}
        for key, value in table.items():
            if value > 0.0:
                self.assertAlmostEqual(rows[key]["volume_m3"], value, delta=1e-6 * value, msg=str(key))
        self.refused(STAGE, "ya es el nombre de una operación", name=STAGE_NAME, balance=CODE, period="ALL", dump="ALL", in_steps=False)
        self.assertIsNone(self.des_dump.stage_calculation())
        self.assertEqual(self.op(STAGE, name="Solo marzo", balance=CODE, period="mar", dump=SECOND, in_steps=False), {"FINISHED"})
        self.assertEqual(self.op(STAGE, confirm=True, in_steps=False), {"FINISHED"})
        single = self.stage_names(self.current_of(self.dprov.DUMP_STAGE, name="Solo marzo"))
        self.assertEqual(single, ["des_dst_dmp_002_mar"])
        type(self).made["stage"] = uid

    # --- f: cerrar al volumen del balance ---------------------------------------------------------

    def test_f_closing_a_dump_to_the_volume_of_the_balance_is_the_decision_of_a_person_with_its_reason_and_it_remakes_the_dump_and_not_the_balance(self) -> None:
        """RF-031-05, RF-031-13, HT-9, S-4, ADR-0025 §5, UI-15, UI-25 (T31): «Cerrar al volumen del balance…» **exige el motivo**; se niega con la escombrera que el balance llena hasta su capacidad (ya se cierra
        ahí) y sin cambiar nada; con motivo, **cambia el cierre y el volumen** de la segunda escombrera (parámetros suyos, ADOPTADO, con su decisor, su origen —el balance— y su motivo en el historial); el destino y
        su estado quedan obsoletos, «Recalcular lo obsoleto» los rehace y **la superficie** contiene el volumen a ≤ 0,1 % con el último banco parcial solo en el interior, mientras **la curva de capacidad no cambia
        de contenido y el balance no se rehace ni queda obsoleto** (RF-008-26); un balance obsoleto no se usa para cerrar un destino."""
        placed = self.made["placed_second"]
        target = round(placed, 2)
        self.panels.refresh_balances(self.project)
        form = {"balance": CODE, "dump": SECOND, "decided_by": h2.PERSON}
        self.refused(CLOSE, "Escriba el motivo", reason="  ", **form)
        self.refused(CLOSE, "hasta su capacidad", reason=REASON, **{**form, "dump": FIRST})
        second, balance, stage, curve = self.operation_uid(SECOND), self.current_balance(), self.made["stage"], self.sha("des_dcc_dmp_002")
        key = lambda name: f"des.dump.dmp_002.{name}"  # noqa: E731
        self.assertEqual(self.dump_store.dump_parameters(self.project, self.v01, SECOND)["closing"], "capacity")

        self.assertEqual(self.op(CLOSE, reason=REASON, **form), {"FINISHED"})
        values = self.dump_store.dump_parameters(self.project, self.v01, SECOND)
        self.assertEqual((values["closing"], values["target_volume_m3"]), ("volume", target))
        store = self.core_params.ParameterStore(self.project)
        for name, value in (("closing", "volume"), ("target_volume_m3", target)):
            record = store.get(key(name), version=self.v01.uid)
            self.assertEqual((record.value, str(record.kind), record.decided_by), (value, "ADOPTADO", h2.PERSON), name)
            self.assertIn("Balance", record.source)
            self.assertIn(NAME_B, record.source)
        for name in ("closing", "target_volume_m3"):
            self.assertIn(REASON, [item.reason for item in store.history(key(name), version=self.v01.uid)], f"el motivo consta en el historial de «{name}»")
        self.assertIn(("parameter_changed", key("closing")), self.stale_causes(second))
        self.assertEqual(self.current_balance(), balance, "cerrar un destino no sustituye la operación del balance")
        self.refused(CLOSE, "está obsoleto", reason=REASON, **form)  # el balance hereda la marca del destino hasta que se recalcula: no se cierra otro con una cifra que podría cambiar
        # UI-08 (T41; A-3): la causa del balance nombra el destino por su nombre y no por su código, en la ventana, en la ficha del destino y en el CSV, y la del grafo no cambia
        with self.project.read() as conn:
            shown = {language: self.balance_card.read_version_balances(conn, self.v01.uid, language=language)[0].stale_cause for language in ("es", "en")}
            on_card = self.balance_card.read_dump_balances(conn, self.v01.uid, SECOND, language="es")[0].stale_cause
        in_csv = self.balance_export.stale_cause(self.project, CODE, version=self.v01.uid)
        for text, label in ((shown["es"], "Cierre del destino"), (shown["en"], "Closing of the dump"), (on_card, "Cierre del destino"), (in_csv, "Cierre del destino")):
            self.assertIn(f"{label} · {NAME_B}", text, "el destino, por su nombre")
            self.assertNotIn("dmp_002", text)
            self.assertNotIn("DMP-002", text)
        self.assertIn(("parameter_changed", key("closing")), self.stale_causes(second), "lo que guarda la 008 es lo de siempre")
        made = self.recompute_all()
        self.assertEqual([self.op_type_of(uid) for uid in made][0], self.dprov.DUMP, "el destino, el primero en rehacerse")
        self.assertIn(self.dprov.DUMP_STAGE, [self.op_type_of(uid) for uid in made], "y su estado")
        self.assertEqual(self.sha("des_dcc_dmp_002"), curve, "la curva de capacidad no cambia de contenido")
        self.assertEqual(self.current_balance(), balance, "el balance no se rehace: su curva es la misma (RF-008-26)")
        self.assertEqual((self.stale_report(), self.recompute_plan()), ([], []), "y no queda obsoleto: «Recalcular lo obsoleto» le quita la marca que heredó del destino")
        surface, support = self.dump_surface(NAME_B), self.dump_surface(NAME_A)
        volume = math.fsum((surface - support)[h2.inside(h2.D2_BOX)].tolist()) * h2.CELL_M2
        self.assertLessEqual(abs(volume / target - 1.0), h2.TOLERANCE, f"{(volume / target - 1.0) * 100:+.4f} %")
        self.assertNotEqual(self.current_of(self.dprov.DUMP_STAGE, name=STAGE_NAME), stage, "el estado lee los parámetros del destino: se rehace")

        self.panels.refresh_balances(self.project)
        self.refused(CLOSE, "nada que cambiar", reason=REASON, **form)
        self.assertEqual(self.op("res_edit_balance_opening", code="feb", dumps=[{"name": NAME_A, "code": FIRST, "chosen": True}, {"name": NAME_B, "code": SECOND, "chosen": True}]), {"FINISHED"})
        self.refused(CLOSE, "está obsoleto", reason=REASON, **{**form, "dump": FIRST})
        self.refused(CLOSE, "está obsoleto", reason=REASON, **form)

    # --- g: lo leído de verdad cabe y no enseña claves --------------------------------------------

    def test_g_the_dialogs_with_what_was_really_read_fit_the_three_scales_and_show_no_internal_key(self) -> None:
        """RF-031-22, UI-01, UI-08, UI-28 (T31; la medida real es del H3, T38): los diálogos de las tres órdenes con lo que se leyó del proyecto (el balance, sus periodos y destinos, la cifra colocada) miden menos
        de 1001 px a 1,0, 1,25 y 1,5556 en español y en inglés y ningún texto deja ver una clave interna ni un código; leer no escribe nada."""
        self.panels.refresh_fills(self.project)
        self.panels.refresh_balances(self.project)
        before = self.state()
        for language in ("es", "en"):
            self.i18n.set_language(language)
            self.panels.refresh_fills(self.project)
            self.panels.refresh_balances(self.project)
            self.res_balance.refresh_dialog(self.project)
            for order, values in ((BALANCE, {"plan": CODE}), (STAGE, {"name": STAGE_NAME, "balance": CODE}), (CLOSE, {"balance": CODE, "dump": SECOND, "decided_by": h2.PERSON})):
                cls = self.commands.registered_class(f"geoblender.{order}")
                for scale in dh.SCALES:
                    with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                        shown = draw(cls, bpy.context, **{**self.fake(order).__dict__, **values})
                    with self.subTest(idioma=language, orden=order, escala=scale):
                        self.assertEqual(dh.misfits(dh.height(shown), scales=(scale,)), [], f"{dh.height(shown)} px")
                        for text in shown.texts():
                            for forbidden in FORBIDDEN:
                                self.assertNotIn(forbidden, text, f"UI-08: «{text}»")
        self.assertEqual(self.state(), before, "leer no escribe nada")


for _name, _value in vars(h2.DumpH2Test).items():  # el proyecto y las ayudas del hito H2, sin sus pruebas (que no se repiten)
    if not _name.startswith(("test_", "__")) and _name not in vars(BalanceDialogOpsTest) and _name not in ("setUp", "_abc_impl"):
        setattr(BalanceDialogOpsTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
