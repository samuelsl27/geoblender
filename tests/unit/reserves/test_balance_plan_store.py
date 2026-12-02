# SPDX-License-Identifier: GPL-3.0-or-later
"""Las tablas de estructura del plan del balance y su operación de proyecto ``res.edit_balance`` (spec 031, T04; HU-031-2, HU-031-3; RF-031-09, 15; plan 031 §5.1, §5.2.2, §5.2.3 y §2.1; ADR-0027,
ADR-0035; RF-008-01, RF-009-24).

Con el proyecto de ``tests.support.res_fixtures``: alta, edición, reordenación y borrado con el **código inmutable** de cada periodo (la mecánica de ``res.edit_plan`` de la 022); los excedentes y la
re-excavación, parámetros **de la versión** con su historial; lo que se rechaza no escribe nada (ni una operación fallida); lo que falla dentro de la transacción la deshace entera; deshacer una edición
con otra que devuelve lo de antes; la operación no lee ningún parámetro y declara sus cinco tablas. ``res.edit_balance`` es del proyecto y a mano: no se repite sola ni se reproduce, así que
«reproducir» es **leer lo guardado** y ver el mismo plan.
"""

from __future__ import annotations

import json
import unittest
from typing import Any

from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender

model = import_geoblender("reserves.balance_model")
store = import_geoblender("reserves.balance_plan_store")
params = import_geoblender("reserves.params")
core_params = import_geoblender("core.params")
errors = import_geoblender("core.errors")
plan_store = import_geoblender("reserves.plan_store")

ParamError = core_params.ParamError


def make_plan(code: str = "plan_a", name: str = "Plan A", **changes: Any) -> Any:
    """Un plan del balance de prueba: tres periodos (dos por cubicación por unidades y el tercero del plan de avances), los destinos abiertos como en CE-031-03, excedentes y re-excavación
    declarados en dos periodos y los usos de dos entidades (una con periodo y otra sin él)."""
    periods = (model.Period("p1", "Primero", "Cubicación 1"), model.Period("p2", "Segundo", "Cubicación 2"), model.Period("p3", "Tercero", "Plan 022", "advances"))
    openings = (model.Opening("p1", "DMP-001"), model.Opening("p2", "DMP-001"), model.Opening("p2", "DMP-002"), model.Opening("p3", "DMP-002"))
    adjustments = (model.Adjustment("p2", 4000.0, 1500.5), model.Adjustment("p3", None, 250.0))
    uses = (model.FillUse("PLT-001", "p1"), model.FillUse("BUT-001"))
    base: dict[str, Any] = dict(periods=periods, openings=openings, adjustments=adjustments, uses=uses)
    base.update(changes)
    return model.BalancePlan(code, name, **base)


class StoreTest(fx.ResProjectCase):
    """``res.edit_balance`` con proyecto: alta, edición y borrado con el código inmutable; los valores, parámetros de la versión con su historial."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        core_params.register_families(params.BALANCE_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "res")
        cls.declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by="Samuel (IMGA)", reason="Prueba del plan del balance", source_kind="document", kind="HIPÓTESIS",
                                                 version=cls.v1.code)

    # --- Ayudas ----------------------------------------------------------------------------------------------------------------

    def edit(self, plan: Any, declaration: Any = "default") -> Any:
        self.clock.advance(minutes=1)
        return store.edit_balance(self.project, plan, self.declaration if declaration == "default" else declaration)

    def read(self, code: str, version: Any = "default") -> Any:
        return store.read_balance(self.project, code, version=self.v1.code if version == "default" else version)

    def exists(self, table: str) -> bool:
        return bool(self.query("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", table))

    def rows(self, table: str, code: str) -> list[tuple[Any, ...]]:
        """Las filas de ``table`` del plan ``code``, en su orden, sin la ``fid``: ``(posición, …el resto)``."""
        if not self.exists(table):
            return []
        if table == "res_balplan":
            return self.query("SELECT code, name, created_by, created_at, fid FROM res_balplan WHERE code = ?", code)
        columns = {"res_balplan_period": "position, code, name, source, kind", "res_balplan_open": "position, period, dump", "res_balplan_adj": "position, period",
                   "res_balplan_use": "position, entity, period"}[table]
        return self.query(f"SELECT {columns} FROM {table} WHERE plan = ? ORDER BY position", code)

    def operations(self) -> int:
        return self.query("SELECT COUNT(*) FROM gb_operation WHERE op_type = 'res.edit_balance'")[0][0]

    def parameters(self, code: str, scope: str | None = None) -> dict[str, tuple[Any, ...]]:
        marks = "" if scope is None else f" AND p.scope = '{scope}'"
        return {key: (None if value is None else json.loads(value), scope_uid, rev) for key, value, scope_uid, rev in self.query(
            f"SELECT p.key, p.value, p.scope_uid, p.rev FROM gb_parameter AS p WHERE p.key LIKE ?{marks}", f"res.balance.{code}.%")}

    def snapshot(self, code: str) -> tuple[Any, ...]:
        return (self.operations(), self.query("SELECT COUNT(*) FROM gb_parameter")[0][0], *(self.rows(table, code) for table in store.TABLES))

    def assertNothingWritten(self, label: str, code: str, run: Any, kind: type[Exception] = errors.GeoblenderError) -> None:  # noqa: N802
        """Ni una operación (ni fallida), ni un parámetro, ni una fila: ``run()`` lanza ``kind`` antes de escribir."""
        before = self.snapshot(code)
        with self.subTest(label), self.assertRaises(kind):
            run()
        self.assertEqual(before, self.snapshot(code), label)

    # --- Alta ------------------------------------------------------------------------------------------------------------------

    def test_create_a_balance_plan(self) -> None:
        """RF-031-15, RF-031-09, RF-009-24: guardar un plan nuevo crea las cinco tablas (de atributos, con su papel) y las filas con su código, su nombre, su fuente y su orden; los excedentes y la
        re-excavación son **parámetros de la versión** (HIPÓTESIS, con su origen, su decisor y su motivo en el historial), ninguno del proyecto, y ``None`` no se escribe; la operación es de proyecto,
        queda hecha y declara las cinco tablas; el plan vuelve a leerse igual."""
        plan = make_plan("alta", "Alta")
        done = self.edit(plan)
        self.assertEqual((done.created, done.plan), (True, plan))
        self.assertEqual(sorted(done.written), sorted(key for key, value in plan.values().items() if value is not None))
        self.assertEqual(len(done.written), 3)
        self.assertEqual(self.rows("res_balplan", "alta")[0][:3], ("alta", "Alta", self.project.session.user_host))
        self.assertEqual(self.rows("res_balplan_period", "alta"), [(1, "p1", "Primero", "Cubicación 1", "units"), (2, "p2", "Segundo", "Cubicación 2", "units"), (3, "p3", "Tercero", "Plan 022", "advances")])
        self.assertEqual(self.rows("res_balplan_open", "alta"), [(1, "p1", "DMP-001"), (2, "p2", "DMP-001"), (3, "p2", "DMP-002"), (4, "p3", "DMP-002")])
        self.assertEqual(self.rows("res_balplan_adj", "alta"), [(1, "p2"), (2, "p3")])
        self.assertEqual(self.rows("res_balplan_use", "alta"), [(1, "PLT-001", "p1"), (2, "BUT-001", "")])
        self.assertEqual(store.TABLES, ("res_balplan", "res_balplan_period", "res_balplan_open", "res_balplan_adj", "res_balplan_use"))
        for table in store.TABLES:
            kind = self.query("SELECT data_type FROM gpkg_contents WHERE table_name = ?", table)
            self.assertEqual(kind, [("attributes",)], table)
            record = self.record(table)
            self.assertIsNotNone(record, table)
            self.assertEqual((record.qgis_editable, record.live), (False, True))
        (row,) = self.query("SELECT status FROM gb_operation WHERE uid = ?", done.operation_uid)
        self.assertEqual(row[0], "done")
        roles = self.query("SELECT role FROM gb_operation_io WHERE operation_uid = ? AND direction = 'out'", done.operation_uid)
        self.assertEqual(sorted(role for (role,) in roles), sorted(store.ROLES.values()))
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_dataset WHERE operation_uid = ?", done.operation_uid)[0][0], 5)
        stored = self.parameters("alta")
        self.assertEqual(set(stored), set(done.written))
        self.assertEqual(stored["res.balance.alta.adj.p2.surplus_m3"][0], 4000.0)
        self.assertNotIn("res.balance.alta.adj.p3.surplus_m3", stored)  # sin declarar: sin clave
        self.assertEqual({scope_uid for _v, scope_uid, _r in stored.values()}, {self.v1.uid})
        self.assertEqual(self.parameters("alta", "project"), {})
        (entry,) = self.query("SELECT h.action, h.kind, h.source, h.decided_by, h.reason FROM gb_parameter_history AS h JOIN gb_parameter AS p ON p.uid = h.parameter_uid "
                              "WHERE p.key = 'res.balance.alta.adj.p2.surplus_m3'")
        self.assertEqual(entry, ("create", "HIPÓTESIS", "Valores sintéticos de prueba", "Samuel (IMGA)", "Prueba del plan del balance"))
        self.assertEqual(self.read("alta"), plan)
        self.assertIsNone(self.read("zzz"))
        with self.project.read() as conn:
            self.assertIn("alta", [item.code for item in store.read_balances(conn)])

    def test_a_plan_with_nothing_declared_needs_no_declaration(self) -> None:
        """RF-031-15: un plan con su estructura y **ningún valor declarado** (ajustes en ``None``) no escribe parámetros y no pide declaración; uno con valores sí la pide."""
        plan = make_plan("sinvalores", "Sin valores", adjustments=(model.Adjustment("p2"),))
        done = self.edit(plan, None)
        self.assertEqual((done.created, done.written), (True, ()))
        self.assertEqual(self.parameters("sinvalores"), {})
        self.assertEqual(self.read("sinvalores"), plan)
        self.assertNothingWritten("valores sin declaración", "sinvalores", lambda: self.edit(plan.with_adjustment(model.Adjustment("p2", 5.0)), None), ValueError)

    def test_values_in_the_project_scope_need_no_version(self) -> None:
        """RF-009-24: sin versión en la declaración, los valores son los del proyecto y se leen sin versión; la clave no tiene fila de versión."""
        plan = make_plan("global", "Global")
        declaration = plan_store.Declaration("Valores de prueba", "Samuel (IMGA)", "Plan del proyecto", "document", "ADOPTADO")
        self.edit(plan, declaration)
        self.assertEqual({scope_uid for _v, scope_uid, _r in self.parameters("global").values()}, {""})
        self.assertEqual(self.read("global", None), plan)
        self.assertEqual(self.read("global"), plan)  # la versión sin valor propio lee el del proyecto

    # --- Edición ---------------------------------------------------------------------------------------------------------------

    def test_edit_keeps_the_codes_and_renames_and_reorders(self) -> None:
        """RF-031-15, D-18 (como ``res.edit_plan``): renombrar el plan o un periodo **no cambia su código** ni su fila (la misma ``fid``, quién la creó y cuándo); un periodo nuevo recibe su código del
        nombre; reordenar actualiza ``position`` y no el código; un valor cambiado es un ``change`` con su motivo (la revisión sube) y uno igual no se vuelve a escribir."""
        plan = make_plan("edicion", "Edición")
        self.edit(plan)
        before = self.rows("res_balplan", "edicion")[0]
        fids = dict(self.query("SELECT code, fid FROM res_balplan_period WHERE plan = 'edicion'"))
        revs = {key: rev for key, (_v, _s, rev) in self.parameters("edicion").items()}
        edited = plan.renamed("Edición nueva").with_period(plan.period("p1").renamed("Mes 1")).with_period(model.Period(plan.new_code("Cuarto"), "Cuarto", "Cubicación 4"))
        edited = edited.with_adjustment(model.Adjustment("p2", 4000.0, 2000.0)).with_opening("p3", "DMP-001")
        done = self.edit(edited)
        self.assertFalse(done.created)
        after = self.rows("res_balplan", "edicion")[0]
        self.assertEqual((after[0], after[1], after[2], after[3], after[4]), ("edicion", "Edición nueva", before[2], before[3], before[4]))
        now = dict(self.query("SELECT code, fid FROM res_balplan_period WHERE plan = 'edicion'"))
        self.assertEqual({code: fid for code, fid in now.items() if code != "cuarto"}, fids)  # las filas de siempre, las mismas
        self.assertGreater(now["cuarto"], max(fids.values()))
        self.assertEqual(self.rows("res_balplan_period", "edicion")[0], (1, "p1", "Mes 1", "Cubicación 1", "units"))
        self.assertEqual(self.read("edicion"), edited)
        changed = {key for key, (_v, _s, rev) in self.parameters("edicion").items() if revs.get(key, 0) != rev}
        self.assertEqual(changed, {"res.balance.edicion.adj.p2.reexcavation_m3"})
        self.assertEqual(set(done.written), changed)
        self.assertEqual(self.parameters("edicion")["res.balance.edicion.adj.p2.reexcavation_m3"][2], 2)
        (entry,) = self.query("SELECT h.action, h.reason FROM gb_parameter_history AS h JOIN gb_parameter AS p ON p.uid = h.parameter_uid "
                              "WHERE p.key = 'res.balance.edicion.adj.p2.reexcavation_m3' AND h.rev = 2")
        self.assertEqual(entry, ("change", "Prueba del plan del balance"))
        reordered = edited.__class__(**{**{name: getattr(edited, name) for name in ("code", "name", "openings", "adjustments", "uses")}, "periods": (edited.periods[1], edited.periods[0], *edited.periods[2:])})
        self.edit(reordered)
        self.assertEqual([row[:2] for row in self.rows("res_balplan_period", "edicion")][:2], [(1, "p2"), (2, "p1")])
        self.assertEqual({code: fid for code, fid in self.query("SELECT code, fid FROM res_balplan_period WHERE plan = 'edicion'") if code != "cuarto"}, fids)
        self.assertEqual(self.read("edicion"), reordered)

    def test_remove_elements_and_reuse_a_code_without_inheriting(self) -> None:
        """RF-031-15, D-18: quitar un periodo borra su fila y, **con él**, sus aperturas y su fila de ajustes (los usos que se le asignaban quedan sin periodo); sus parámetros quedan en el historial;
        **volver a crear un código no hereda lo del anterior**: lo que el periodo nuevo no declara se vacía (``change`` a ``None``)."""
        plan = make_plan("borrado", "Borrado")
        self.edit(plan)
        fewer = plan.without_period("p2")
        self.edit(fewer)
        self.assertEqual([row[1] for row in self.rows("res_balplan_period", "borrado")], ["p1", "p3"])
        self.assertEqual([row[1:] for row in self.rows("res_balplan_open", "borrado")], [("p1", "DMP-001"), ("p3", "DMP-002")])
        self.assertEqual([row[1] for row in self.rows("res_balplan_adj", "borrado")], ["p3"])
        self.assertEqual(self.read("borrado"), fewer)
        self.assertEqual(self.parameters("borrado")["res.balance.borrado.adj.p2.surplus_m3"][0], 4000.0)  # el parámetro del borrado queda
        again = fewer.with_period(model.Period("p2", "Otro", "Cubicación nueva")).with_adjustment(model.Adjustment("p2", None, 99.0))
        self.edit(again)
        reread = self.read("borrado")
        self.assertEqual(reread.adjustment("p2"), model.Adjustment("p2", None, 99.0))
        self.assertEqual(reread, again)
        self.assertIsNone(self.parameters("borrado")["res.balance.borrado.adj.p2.surplus_m3"][0])  # vaciado, no heredado
        self.assertEqual(self.parameters("borrado")["res.balance.borrado.adj.p2.reexcavation_m3"][0], 99.0)
        released = plan.without_period("p1")
        self.assertEqual(released.use("PLT-001").period, "")
        self.edit(released)
        self.assertEqual(self.query("SELECT entity, period FROM res_balplan_use WHERE plan = 'borrado' ORDER BY position"), [("PLT-001", ""), ("BUT-001", "")])

    def test_an_edit_can_be_undone_with_another_that_gives_back_the_old_plan(self) -> None:
        """RF-031-15 (deshacer la edición): volver a guardar el plan de antes deja la estructura y los valores como estaban (los valores como ``change`` con su motivo: la revisión sube y el historial
        lo cuenta) y lo guardado se lee igual que el original; no se repite sola ni se reproduce: ``res.edit_balance`` es del proyecto y a mano."""
        plan = make_plan("deshacer", "Deshacer")
        self.edit(plan)
        self.edit(plan.with_adjustment(model.Adjustment("p2", 9999.0, 1500.5)).with_opening("p1", "DMP-002"))
        self.assertEqual(self.parameters("deshacer")["res.balance.deshacer.adj.p2.surplus_m3"][0], 9999.0)
        self.edit(plan)
        self.assertEqual(self.read("deshacer"), plan)
        self.assertEqual(self.parameters("deshacer")["res.balance.deshacer.adj.p2.surplus_m3"][:1], (4000.0,))
        self.assertEqual(self.parameters("deshacer")["res.balance.deshacer.adj.p2.surplus_m3"][2], 3)
        self.assertEqual([row[1:] for row in self.rows("res_balplan_open", "deshacer")], [("p1", "DMP-001"), ("p2", "DMP-001"), ("p2", "DMP-002"), ("p3", "DMP-002")])
        provenance = import_geoblender("reserves.provenance")
        self.assertNotIn("res.edit_balance", provenance.REPRODUCIBLE)

    def test_delete_a_plan_keeps_its_parameters(self) -> None:
        """RF-031-15: borrar un plan quita sus filas de las cinco tablas (una operación ``res.edit_balance``) y no toca sus parámetros ni lo de otros planes."""
        keep = make_plan("queda", "Queda")
        gone = make_plan("se_va", "Se va")
        self.edit(keep)
        self.edit(gone)
        count = len(self.parameters("se_va"))
        done = store.delete_balance(self.project, "se_va")
        self.assertEqual((done.plan, done.created, done.written), (None, False, ()))
        for table in store.TABLES:
            self.assertEqual(self.query(f"SELECT COUNT(*) FROM {table} WHERE code = 'se_va'" if table == "res_balplan" else f"SELECT COUNT(*) FROM {table} WHERE plan = 'se_va'"), [(0,)])
        self.assertIsNone(self.read("se_va"))
        self.assertEqual(len(self.parameters("se_va")), count)
        self.assertEqual(self.read("queda"), keep)
        with self.assertRaises(ValueError):
            store.delete_balance(self.project, "se_va")

    # --- Rechazos --------------------------------------------------------------------------------------------------------------

    def test_rejections_write_nothing(self) -> None:
        """RF-031-15, RF-031-09: una estructura inválida (apertura en un periodo que no existe, nombre vacío o repetido, un destino que no lo es), un excedente negativo, un nombre de plan ya usado y la
        edición que no cambia nada **no registran ni una operación fallida**, ni un parámetro, ni una fila."""
        plan = make_plan("rechazo", "Rechazo")
        self.edit(plan)
        self.edit(make_plan("otro", "Otro", openings=(), adjustments=(), uses=()))
        code = "rechazo"
        cases = {
            "apertura": lambda: self.edit(plan.with_opening("p9", "DMP-001")),
            "no es un destino": lambda: self.edit(plan.with_opening("p1", "PLT-001")),
            "nombre vacío": lambda: self.edit(plan.with_period(plan.period("p1").renamed(" "))),
            "nombre repetido": lambda: self.edit(plan.with_period(plan.period("p1").renamed("segundo"))),
            "nombre del plan": lambda: self.edit(plan.renamed("OTRO")),
            "excedente negativo": lambda: self.edit(plan.with_adjustment(model.Adjustment("p2", -1.0, 1500.5)), ),
        }
        for label, run in cases.items():
            self.assertNothingWritten(label, code, run, errors.GeoblenderError if label != "excedente negativo" else ParamError)
        with self.assertRaises(model.BalancePlanError) as caught:
            self.edit(plan.renamed("OTRO"))
        self.assertEqual([item.code for item in caught.exception.problems], ["res.plan_name_repeated"])
        self.assertEqual(caught.exception.code, "res.balplan_invalid")
        self.assertNothingWritten("sin cambios", code, lambda: self.edit(plan), ValueError)
        self.assertNothingWritten("sin declaración", code, lambda: self.edit(plan.with_adjustment(model.Adjustment("p2", 4000.0, 7.0)), None), ValueError)
        self.assertEqual(self.read(code), plan)

    def test_a_value_that_fails_inside_the_transaction_leaves_nothing(self) -> None:
        """RF-008-01: lo que falla dentro de la transacción (un origen en blanco, que ``ParameterStore`` rechaza) la deshace entera —ni tablas, ni filas, ni parámetros— y deja la operación «fallida»
        con su motivo."""
        plan = make_plan("falla", "Falla")
        blank = plan_store.Declaration(source=" ", decided_by="Samuel (IMGA)", reason="Prueba", source_kind="document", kind="HIPÓTESIS", version=self.v1.code)
        ops = self.operations()
        with self.assertRaises(ParamError):
            self.edit(plan, blank)
        self.assertEqual(self.operations(), ops + 1)
        (status, reason) = self.query("SELECT status, status_reason FROM gb_operation WHERE op_type = 'res.edit_balance' ORDER BY started_at DESC, uid DESC LIMIT 1")[0]
        self.assertEqual(status, "failed")
        self.assertTrue(reason)
        self.assertEqual(self.rows("res_balplan", "falla"), [])
        self.assertEqual(self.rows("res_balplan_open", "falla"), [])
        self.assertEqual(self.parameters("falla"), {})
        self.assertIsNone(self.read("falla"))

    def test_an_unknown_version_is_rejected(self) -> None:
        """RF-009-04: una versión que no existe se rechaza antes de registrar nada."""
        unknown = plan_store.Declaration("x", "y", "z", "document", "HIPÓTESIS", "V99")
        ops = self.operations()
        with self.assertRaises(errors.GeoblenderError):
            self.edit(make_plan("version", "Versión"), unknown)
        self.assertEqual(self.operations(), ops)

    def test_the_operation_reads_no_parameter_and_declares_its_five_tables(self) -> None:
        """Trampa de plan 022 §2.1 (``begin_operation`` crea la fila «sin confirmar» de lo que lee): ``res.edit_balance`` no lee parámetros —solo los escribe en su transacción—; declara como salida
        sus cinco tablas y ninguna entrada."""
        done = self.edit(make_plan("trampa", "Trampa"))
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation_param WHERE operation_uid = ?", done.operation_uid), [(0,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_parameter WHERE scope = 'project' AND key LIKE 'res.balance.%'"), [(0,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation_io WHERE operation_uid = ? AND direction = 'in'", done.operation_uid), [(0,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation_io WHERE operation_uid = ? AND direction = 'out'", done.operation_uid), [(5,)])
        self.assertEqual(set(store.ROLES.values()), {"balplan", "balplan_periods", "balplan_openings", "balplan_adjustments", "balplan_uses"})
        self.assertEqual(len(store.dataset_specs()), 5)
        self.assertEqual({spec.role for spec in store.dataset_specs()}, set(store.ROLES.values()))


if __name__ == "__main__":
    unittest.main()
