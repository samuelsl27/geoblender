# SPDX-License-Identifier: GPL-3.0-or-later
"""«Calcular avances» de la 022 avisa de que un periodo no cabe en los destinos de la 031, de punta a punta en Blender (spec 031, T39; HU-031-3; RF-031-16; CE-031-04; RF-022-12, RF-022-20, RF-022-29; plan 031
§5.4 A11 y A12 y §5.5; hallazgo A-1 de la verificación única; P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

El proyecto es el de «Avances por periodo…» de la 022 (``test_plan_advances_op``: la ventana de 400 × 400 m con celdas de 2 m, la partición ``av01``, la columna de ocho unidades con sus K, el plan ``pl01`` de dos
periodos ``a1`` y ``a2`` de un año y dos frentes), **sin tocar una línea de ella**: se reutiliza el montaje de esa clase tal cual. Encima, **un destino y un plan del balance** (``DMP-001``, una escombrera
exterior con su curva de capacidad por el papel ``dump_capacity``, y un plan del balance cuyos dos periodos leen el estéril **del plan de avances ``pl01``**): «Calcular avances» da **el aviso de «no cabe» en su
resumen**, antes de crear, con el periodo ``a2`` y el déficit acumulado **a mano** (el estéril esponjado de la columna menos la capacidad del destino), sin que los avances existan en el proyecto.

- (a) **sin destinos** (ningún plan del balance) «Calcular» es el de siempre: ni una línea nueva en el resumen ni en el informe, ni el campo del cálculo (``dumps``) con nada (RF-022-12);
- (b) con un destino y un plan del balance **que cabe**, tampoco cambia nada: el mismo resumen, línea a línea (la 022, idéntica);
- (c) con un destino que **no cabe en el segundo avance** (``a2``), el aviso sale en el resumen del diálogo y en el informe, en alerta, con el periodo, el déficit acumulado del cálculo a mano (el 50 % del
  estéril de ``a2``, el primer avance cabe) y el K máximo; **no impide crear**; el balance que cabe no dice nada;
- (d) «Calcular» **no escribe nada** (la huella de la carpeta es la de antes) y por pasos —en el modal, con Esc— tampoco: Esc en la lectura de los destinos deja todo como estaba, sin temporales (RF-022-29);
- (e) **«Crear avances»** con el aviso escribe lo mismo que sin él (el aviso no es un hallazgo del cálculo: no se escribe) y el balance, con los avances creados, da **el mismo aviso** que dio al proponerlos
  (RF-031-16: la misma función de colocar, antes y después).

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``check.py --completo``).
"""

import unittest
from typing import Any

import bpy

from tests.blender import milestone_plan_h2 as h2
from tests.blender import test_plan_advances_op as ops
from tests.support import plan_data as pdata
from tests.support import ui_strings as us

DUMP = "DMP-001"
SMALL = "DMP-002"
NAMES = {DUMP: "Escombrera este", SMALL: "Escombrera sur"}
KEY = "des.dump.{}.priority"
HOLE_COLUMNS = "level_m REAL, volume_m3 REAL, area_m2 REAL, height_max_m REAL, benches INTEGER, period TEXT"
CURVE_TYPE = "des.test_dump_curve"
FORBIDDEN = ("res.balance", "des.dump", "DMP-", "balplan", "res_adv", "geoblender.")


def _borrow(target: type) -> None:
    """Las ayudas y el montaje de ``AdvancesOpTest`` (la clase de la 022, sin sus pruebas) en ``target``: su proyecto, sus planes y sus órdenes, **sin repetir ni cambiar** las pruebas de la 022. No deja
    ningún nombre de la clase en el módulo (el descubridor ejecutaría sus pruebas aquí)."""
    for name, member in vars(ops.AdvancesOpTest).items():
        if name.startswith(("__", "test_")) or name in vars(target):
            continue
        setattr(target, name, member)


class ProposeAdvancesTest(unittest.TestCase):
    """RF-031-16: el aviso de «no cabe» sale al proponer los avances de la 022, con la misma función de colocar que el balance."""

    @classmethod
    def setUpClass(cls) -> None:
        ops.AdvancesOpTest.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        contract = ops._module("core.provenance.contract")
        contract.register_operation(contract.OperationDef(CURVE_TYPE, "1.0", "des", "Dump curve of the tests", False, scope="version"))
        cls.addClassCleanup(contract.unregister_operation, CURVE_TYPE)
        cls.balance_plan_store = ops._module("reserves.balance_plan_store")
        cls.balance_model = ops._module("reserves.balance_model")
        cls.balance_store = ops._module("reserves.balance_store")
        cls.dprov = ops._module("design.provenance")
        cls.all_domains = ops._module("reserves.tonnage").ALL_DOMAINS

    # --- Lo que se monta encima de la 022 ----------------------------------------------------------------------------

    @classmethod
    def make_dump(cls, code: str, capacity_m3: float, priority: int) -> None:
        """Un destino (una escombrera exterior) con su curva de capacidad **por su papel** (``dump_capacity``) y su prioridad, como los lee el balance (P-2): su dato ``des_dcc_<código>`` de V01, una tabla de una
        fila (el último punto de la curva, de ``capacity_m3``) escrita por una operación de V01. Lo que se prueba es lo que lee el balance, no la geometría de ``des``."""
        name = cls.dprov.dataset_name(cls.dprov.DUMP_CAPACITY_TABLE, code)
        table = f"{name}_v01"
        handle = cls.operations.begin_operation(cls.project, CURVE_TYPE, settings={"code": code, "name": NAMES[code]}, executor="blender", version=cls.v01.uid)
        with cls.project.write_transaction() as conn:
            conn.execute(f'CREATE TABLE "{table}" (fid INTEGER PRIMARY KEY NOT NULL, {HOLE_COLUMNS})')
            conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'attributes', ?, '', NULL)", (table, table))
            conn.execute(f'INSERT INTO "{table}" (level_m, volume_m3, area_m2, height_max_m, benches, period) VALUES (?, ?, ?, ?, ?, ?)', (1110.0, capacity_m3, 1000.0, 10.0, 1, ""))
            handle.complete(conn, outputs=(cls.datasets.DatasetSpec(name, "des", "table", cls.datasets.Store.GPKG, table, reader=cls.builtin.GPKG_LAYER.id, role=cls.dprov.DUMP_CAPACITY_ROLE),),
                            message="Curva de capacidad de prueba")
        segment = code.lower().replace("-", "_")
        with cls.project.write_transaction() as conn:
            store = cls.core_params.ParameterStore(cls.project)
            for key, value in ((KEY.format(segment), priority), (f"des.dump.{segment}.name", NAMES[code])):  # el nombre: sin él la entidad del destino no se lee (des.entity_name_missing)
                store.create(conn, key, value, kind="HIPÓTESIS", **h2.BY_HAND, reason=ops.REASON, version=cls.v01.code)

    @classmethod
    def make_balance(cls, code: str, dump: str, source: str = "pl01") -> Any:
        """Un plan del balance cuyos periodos ``a1`` y ``a2`` leen su estéril del plan de avances ``source`` y tienen abierto ``dump``."""
        model = cls.balance_model
        plan = model.BalancePlan(code, f"Balance de la {NAMES[dump].lower()}", tuple(model.Period(period, period.upper(), source, "advances") for period in ("a1", "a2")),
                                 tuple(model.Opening(period, dump) for period in ("a1", "a2")))
        cls.balance_plan_store.edit_balance(cls.project, plan, cls.declaration)
        return plan

    def swollen(self, calc: Any) -> tuple[float, float]:
        """El estéril esponjado de ``a1`` y de ``a2`` **a mano**: el volumen de cada unidad estéril de la cubicación de cada avance por su K (``plan_data.COLUMN``); lo mismo que da la 022."""
        found = []
        for period in ("a1", "a2"):
            volumes = {row.row.unit: row.row.value for row in calc.figures.table(period).rows
                       if row.row.quantity == "volume_m3" and row.row.domain == self.all_domains and row.row.bench_z0 is None and row.row.unit is not None and row.row.component is None}
            found.append(sum(volumes[unit.code] * unit.swell for unit in pdata.COLUMN if not unit.useful))
        return found[0], found[1]

    def summary(self, calc: Any, *, all_lines: bool = False) -> list[tuple[str, bool]]:
        return [(ops._plain(line.text), line.alert) for line in self.plan_panels.advances_summary(calc, version="V01", all_lines=all_lines)]

    # --- (a) sin destinos ---------------------------------------------------------------------------------------------

    def test_a_without_dumps_calculating_is_the_one_of_always(self) -> None:
        """RF-022-12: sin ningún plan del balance, el cálculo no trae nada de los destinos y el resumen es el de la 022; nada se ha escrito."""
        before = self.state()
        calc = self.calculate("pl01").calculation
        self.assertEqual(calc.dumps, ())
        self.assertEqual(self.state(), before, "«Calcular» no escribe nada")
        self.assertFalse([text for text, _alert in self.summary(calc, all_lines=True) if "Balance «" in text])
        type(self).plain = self.summary(calc)
        type(self).plain_report = self.summary(calc, all_lines=True)
        type(self).swollen_hand = self.swollen(calc)
        report = calc.capacity.period("a2")
        self.assertAlmostEqual(self.swollen_hand[0] + self.swollen_hand[1], report.cum_waste_swollen_m3, delta=1e-6 * report.cum_waste_swollen_m3, msg="el estéril esponjado a mano es el de la 022")
        self.assertGreater(self.swollen_hand[0], 0.0)
        self.assertGreater(self.swollen_hand[1], 0.0)

    # --- (b) un balance que cabe -----------------------------------------------------------------------------------

    def test_b_a_balance_that_fits_changes_nothing(self) -> None:
        """Con un destino que da cabida a todo el estéril y su plan del balance, el resumen es **el mismo, línea a línea**; el aviso no es un hallazgo de la 022."""
        self.make_dump(DUMP, 10.0 * sum(self.swollen_hand), 1)
        self.make_balance("bal_a", DUMP)
        calc = self.calculate("pl01").calculation
        self.assertEqual(len(calc.dumps), 1, "el plan del balance se comprobó")
        self.assertFalse(calc.dumps[0].says_something)
        self.assertEqual(self.summary(calc), self.plain)
        self.assertEqual(self.summary(calc, all_lines=True), self.plain_report)

    # --- (c) un destino que no cabe en el segundo avance ----------------------------------------------------------------

    def test_c_a_dump_that_does_not_fit_in_the_second_advance_is_warned_with_the_hand_deficit(self) -> None:
        """CE-031-04 con la 022: ``DMP-002`` da cabida a todo el estéril de ``a1`` y a la mitad del de ``a2``: el aviso sale **en el resumen**, en el periodo ``a2``, con el déficit acumulado a mano (la mitad
        del estéril esponjado de ``a2``) y el K máximo; el balance que cabe no dice nada y el cálculo se puede crear."""
        first, second = self.swollen_hand
        self.make_dump(SMALL, first + 0.5 * second, 2)
        self.make_balance("bal_b", SMALL)
        before = self.state()
        calc = self.calculate("pl01").calculation
        self.assertEqual(self.state(), before, "proponer no escribe nada")
        self.assertTrue(calc.creatable)
        self.assertEqual(self.res_plan.confirm_text(self.res_plan.calculation()), "Crear avances", "el aviso de los destinos no impide crear")
        by_plan = {item.plan: item for item in calc.dumps}
        self.assertEqual(set(by_plan), {"bal_a", "bal_b"})
        self.assertFalse(by_plan["bal_a"].says_something, "el que cabe no avisa")
        (finding,) = by_plan["bal_b"].findings
        self.assertEqual((finding.code, finding.period), ("res.balance_deficit", "a2"))
        self.assertAlmostEqual(finding.value, 0.5 * second, delta=1e-6 * second, msg="el déficit acumulado, a mano")
        # lo que ve la persona: el diálogo cuenta un aviso; el informe, el mismo, en alerta, con el periodo y las cifras
        mine = [(text, alert) for text, alert in self.summary(calc) if "Balance «" in text]
        self.assertEqual(len(mine), 1)
        text, alert = mine[0]
        self.assertTrue(alert)
        self.assertIn("«Balance de la escombrera sur»", text)
        self.assertIn("«A2»", text)
        self.assertIn("K", text)
        deficit = self.messages.Fixed(0.5 * second, 1).shown("es")
        self.assertIn(ops._plain(deficit), text)
        for forbidden in FORBIDDEN:
            self.assertNotIn(forbidden, text)
        self.assertEqual([item for item in self.summary(calc, all_lines=True) if "Balance «" in item[0]], mine)
        self.assertEqual([item for item in self.summary(calc) if "Balance «" not in item[0] and "balance" not in item[0].lower()], [item for item in self.plain if "Balance «" not in item[0]],
                         "lo demás del resumen, el de siempre")

    def test_d_the_report_of_the_order_has_the_warning_and_it_follows_the_rules_of_the_interface(self) -> None:
        """RF-031-16, UI-08: el informe de la orden (cada línea, entera) lleva el aviso de los destinos, una sola vez, y ningún texto rompe las reglas de la interfaz (claves internas, textos cortados…)."""
        modal = self.start()
        self.assertEqual(self.events(modal), {"FINISHED"})
        log = [ops._plain(text) for text in modal.report_log]
        found = [text for text in log if text.startswith("Balance «Balance de la escombrera sur»")]
        self.assertEqual(len(found), 1, log)
        self.assertEqual(us.violations(found[0]), [], found[0])
        self.res_plan.discard_calculation()

    # --- (e) por pasos, con Esc -----------------------------------------------------------------------------------

    def test_e_by_steps_with_esc_in_the_reading_of_the_dumps_leaves_everything_as_it_was(self) -> None:
        """RF-022-29: en el modal, con un paso por evento, el aviso sale igual; y Esc **en la lectura de los destinos** (tras calcular) no deja nada: ni operación, ni dato, ni temporal."""
        before = self.state()
        temporaries = ops._temporaries()
        modal = self.start()
        self.events(modal, stop=lambda running: self.phase_of(running) == self.advances_module.DUMPS_PHASE)
        self.assertEqual(self.phase_of(modal), self.advances_module.DUMPS_PHASE, "la lectura de los destinos es la última etapa del cálculo")
        modal._stop(bpy.context)
        self.assertIsNone(self.res_plan.calculation(), "Esc no deja el cálculo abierto")
        self.assertEqual(self.state(), before)
        self.assertEqual(ops._temporaries(), temporaries, "ni temporales")
        modal = self.start()
        self.assertEqual(self.events(modal), {"FINISHED"})
        held = self.res_plan.calculation()
        (item,) = [entry for entry in held.calculation.dumps if entry.says_something]
        self.assertEqual((item.plan, [finding.period for finding in item.findings]), ("bal_b", ["a2"]))

    # --- (z) crear -------------------------------------------------------------------------------------------------

    def test_z_creating_with_the_warning_writes_the_same_and_the_balance_of_the_created_advances_says_the_same(self) -> None:
        """RF-031-16: el aviso no impide crear ni se escribe (no es un hallazgo del cálculo); y, **con los avances ya creados**, el balance da el mismo aviso que dio al proponerlos."""
        calc = self.calculate("pl01").calculation
        proposed = [(finding.period, finding.value, finding.text("es")) for item in calc.dumps for finding in item.findings]
        self.assertEqual(self.create(), {"FINISHED"})
        self.assertIn("pl01", self.advance_codes())
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_figure WHERE key LIKE 'res.bal_%'")[0][0], 0, "crear los avances no crea el balance ni escribe su aviso")
        prepared = self.balance_store.prepare_balance(self.project, self.balance_store.BalanceRequest("bal_b"), version=self.v01.uid)
        created = [(finding.period, finding.value, finding.text("es")) for finding in self.balance_store.balance_calculate(prepared).findings if finding.code == "res.balance_deficit"]
        self.assertEqual(created, proposed, "lo que dice el balance con los avances creados es lo que dijo al proponerlos")


_borrow(ProposeAdvancesTest)


if __name__ == "__main__":
    unittest.main()
