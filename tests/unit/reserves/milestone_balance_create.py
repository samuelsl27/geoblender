# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar, calcular por pasos y **crear** el balance de tierras con proyecto, de punta a punta sobre las curvas de destinos creados (spec 031, T21; HU-031-2, HU-031-3; RF-031-09, 10, 11, 12, 13, 15, 16, 19, 23;
CE-031-03 y CE-031-04; plan 031 §5.2.3, §5.3.2 y §7.1; P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

Sobre el proyecto de las cortas de ``milestone_dump_recompute`` (rejilla de 2 m, terreno llano, las máscaras de V01 y los perfiles de banco) con **tres destinos de verdad** —dos escombreras exteriores
encadenadas (prioridad 1 y 2) y un relleno de hueco de dos periodos (prioridad 3)—, la columna de materiales con sus K (u1 1,20 y u2 1,35), tres cubicaciones por unidades (una por periodo, con las filas de la 011) y
el plan del balance con sus periodos, los destinos abiertos en cada uno y unos excedentes declarados. Las capacidades salen **de las curvas que dejaron los destinos** (no de números a mano) y la
cuenta a mano es la de ``tests.support.dump_data`` (``hand_place`` y ``hand_kmax``, con esas capacidades como datos). Lo puro (las lecturas, el cálculo, las filas, las cifras) está en ``test_balance_prepare``.

- **Preparar** (:class:`PrepareTest`): lee el plan, la columna, las tres cubicaciones, las curvas de los tres destinos **por su papel**, sus prioridades y los K, y arma el ``BalanceJob``; **no escribe nada** (el contador de
  cambios de la base, las operaciones, los datos, los parámetros y los ficheros no se mueven; tampoco al cerrar a mitad); rechaza con su causa sin escribir (el plan que no existe, una fuente que falta, un destino sin
  curva, un hueco sin la capacidad de un periodo en que el plan lo abre, un plan sin periodos o sin destinos).
- **Calcular** (:class:`CalculateTest`): por pasos, sin escribir; lo colocado por destino y periodo, el déficit, el K máximo y el aviso (en el periodo en que no cabe, con su déficit exacto) son los del cálculo a mano;
  el hueco da su capacidad por periodo y, ya cerrado, conserva su última capacidad y libre.
- **Cancelar** (:class:`CancelTest`): cerrar los pasos de crear en cualquiera de ellos no deja **nada** (RF-031-23).
- **Crear** (:class:`CreateTest`): una operación ``res.balance`` en V01 con sus entradas (cada dato con su papel, las tres curvas con ``dump_capacity``), sus parámetros (los K, los ajustes declarados y la prioridad de
  cada destino; ninguna densidad), sus ajustes sin rutas y su tabla ``res_bal_<código>`` con las mismas filas que el cálculo; las cifras CALCULADO con el código del balance en su ámbito; **ninguna entrada ni destino
  cambia**; un segundo balance del mismo plan se rechaza (``res.balance_code_taken``); un plan de avances de la 022 da **la misma tabla** que unas cubicaciones declaradas (P-11); y un destino obsoleto ya no vale.
- **A escala** (:class:`ScaleTest`, RNF-031-03, RNF-031-05): 10 destinos × 20 periodos × 10 unidades, sin proyecto; el tiempo del cálculo y que ningún paso pasa de 0,2 s.
"""

from __future__ import annotations

import dataclasses
import json
import time
import unittest
from typing import Any, ClassVar

from tests.support import dump_data as dd
from tests.support import pit_data as pd
from tests.support import res_fixtures as fx
from tests.support import stockpile_data as sdata
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.support.versions_fixtures import change_counter, files
from tests.unit.design import milestone_dump_recompute as base
from tests.unit.design.milestone_dump_create import CreateCase
from tests.unit.design import test_platform_operation as pop
from tests.unit.design.milestone_dump_steps import FLAT, GRID, LOW, request
from tests.unit.reserves import test_balance_place as bp
from tests.unit.reserves import test_balance_terms as bt

balance_plan_store = import_geoblender("reserves.balance_plan_store")
balance_store = import_geoblender("reserves.balance_store")
model = import_geoblender("reserves.balance_model")
messages = import_geoblender("reserves.messages")
params_module = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
plan_store = import_geoblender("reserves.plan_store")
advance_figures = import_geoblender("reserves.advance_figures")
res_store = import_geoblender("reserves.store")
table_module = import_geoblender("reserves.table")
core_params = import_geoblender("core.params")
core_ops = import_geoblender("core.provenance.operations")
design_model = import_geoblender("design.model")
design_steps = import_geoblender("design.steps")
dump_model = import_geoblender("design.dump_model")
gis = import_geoblender("gis")
dump_store = import_geoblender("design.dump_store")
design_provenance = import_geoblender("design.provenance")
figures_mod = import_geoblender("core.provenance.figures")
versions_store = import_geoblender("core.versions.store")

CODE = "plan_a"
PERIODS = ("feb", "ene", "mar")
SHOWN = {"feb": "Febrero", "ene": "Enero", "mar": "Marzo"}
SOURCES = {"feb": "Cubicación feb", "ene": "Cubicación ene", "mar": "Cubicación mar"}
SWELL = {"u1": 1.20, "u2": 1.35}
USER = base.USER
FIRST, SECOND, HOLE_DUMP = "DMP-001", "DMP-002", "DMP-003"
HOLE_NAME, SOUTH, NORTH = base.HOLE, base.SOUTH, "Escombrera norte"
SURPLUS_M3 = 5000.0


def period_rows(volumes: dict[str, float]) -> list[Any]:
    """Las filas de ``res_vol_`` de una cubicación por unidades con los m³ in situ de cada unidad (la fila del total «*» de cada una) y un útil, que no entra en el balance."""
    found = [table_module.row("volume_m3", volume, unit=unit) for unit, volume in volumes.items()]
    found.append(table_module.row("volume_m3", 99999.0, unit="fin"))
    return found


class BalanceCase(base.DumpRecomputeCase):
    """El proyecto de los destinos con ``res`` registrado, la columna y sus K, las tres cubicaciones, el plan del balance y las capacidades que dejaron los tres destinos."""

    dumps: ClassVar[dict[str, Any]]
    capacity: ClassVar[dict[str, Any]]
    case: ClassVar[Any]
    plan: ClassVar[Any]
    volumes: ClassVar[dict[str, dict[str, float]]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.res_registered(cls.res_functions()))
        core_params.register_families(params_module.BALANCE_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "res")
        cls.enterClassContext(registered(*provenance.BALANCE_FIGURES))
        cls.make_dumps()
        cls.write_column()
        cls.write_cubications()
        cls.plan = cls.make_plan()
        cls.clock.advance(minutes=1)

    @classmethod
    def res_functions(cls) -> Any:
        """Las funciones de recalcular de ``res`` que registra la clase (por tipo; ninguna por defecto: las de verdad son de ``bl``); la T22 registra la del balance."""
        return None

    # --- Los destinos --------------------------------------------------------------------------------------------------------------

    @classmethod
    def make_dumps(cls) -> None:
        """DMP-001 (prioridad 1) y DMP-002 (2), exteriores encadenados, y DMP-003 (3), un relleno de hueco de dos periodos (``feb`` y ``ene``)."""
        cls.dumps = {}
        for code, asked in (
                (FIRST, request(NORTH, max_crown_m=211.0)),
                (SECOND, request(SOUTH, layer=base.DUMPS_B, start="entity:DMP-001", priority=2)),
                (HOLE_DUMP, request(HOLE_NAME, layer=base.DUMPS_C, kind="hole", start=base.FLAT_C, priority=3, max_crown_m=161.5, period_supports=(("feb", FLAT), ("ene", LOW))))):
            cls.clock.advance(minutes=1)
            cls.dumps[code] = CreateCase.make(cls, asked)
        cls.capacity = {FIRST: cls.dumps[FIRST][1].capacity_m3, SECOND: cls.dumps[SECOND][1].capacity_m3,
                        HOLE_DUMP: {period: dump_model.capacity_of(cls.dumps[HOLE_DUMP][1].curve, period) for period in ("feb", "ene")}}

    # --- Las cubicaciones, la columna y el plan -------------------------------------------------------------------------------------

    @classmethod
    def write_column(cls) -> None:
        """La columna de materiales (u1 y u2 estériles, ``fin`` útil), con los K como parámetros del proyecto, guardada con ``res.edit_materials``."""
        column = bt.case_column(dd.ce031_03())
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            store = core_params.ParameterStore(cls.project)
            for unit, swell in SWELL.items():
                store.create(conn, params_module.swell_key(unit), swell, kind="HIPÓTESIS", reason="Prueba del balance", **fx.PARAMS_BY_HAND)
        handle = core_ops.begin_operation(cls.project, provenance.EDIT_MATERIALS, settings={"units": len(column.units)}, executor="blender")
        res_store.save_materials(cls.project, handle, column)

    @classmethod
    def write_cubications(cls) -> None:
        """Una cubicación por unidades por periodo (``res_vol_<nombre>``) con volúmenes que sobrepasan la capacidad de los destinos en ``ene`` (y solo ahí)."""
        first, second = cls.capacity[FIRST], cls.capacity[SECOND]
        hole = cls.capacity[HOLE_DUMP]
        swollen_u1 = 1.20
        feb = 0.4 * first / swollen_u1  # cabe en D1 (el hueco aún no tiene nada) y deja sitio
        ene_available = (first - 0.4 * first) + second + hole["ene"] - 0.0
        ene = 1.15 * ene_available / 1.30  # con K entre 1,2 y 1,35: un 15 % más de lo que cabe, con el hueco ya abierto
        mar = 0.05 * (first + second) / 1.30
        share = {"feb": (feb, 0.0), "ene": (0.6 * ene, 0.4 * ene), "mar": (0.5 * mar, 0.5 * mar)}
        cls.volumes = {period: {"u1": round(u1, 1), "u2": round(u2, 1)} for period, (u1, u2) in share.items()}
        cls.volumes["feb"] = {"u1": round(feb, 1), "u2": 0.0}
        for period in PERIODS:
            cls.clock.advance(minutes=1)
            handle = core_ops.begin_operation(cls.project, provenance.VOLUME, settings={"name": SOURCES[period], "units": True}, executor="blender", version=cls.v1.uid)
            with res_store.ResultWriter(cls.project, handle) as out:
                out.table(provenance.VOLUMES, SOURCES[period], period_rows(cls.volumes[period]))
                out.commit(message=f"Cubicación sintética de {period}")

    @classmethod
    def make_plan(cls, code: str = CODE, kind: str = "units") -> Any:
        """El plan del balance: tres periodos, DMP-001 abierto en los tres, DMP-002 desde ``ene`` y DMP-003 (el hueco) en ``feb`` y ``ene``; ``ene`` declara 5.000 m³ de excedentes y su re-excavación sin valor."""
        periods = tuple(model.Period(period, SHOWN[period], SOURCES[period] if kind == "units" else "Plan de avances", kind) for period in PERIODS)
        openings = (model.Opening("feb", FIRST), model.Opening("ene", FIRST), model.Opening("mar", FIRST), model.Opening("ene", SECOND), model.Opening("mar", SECOND),
                    model.Opening("feb", HOLE_DUMP), model.Opening("ene", HOLE_DUMP))
        plan = model.BalancePlan(code, "Plan A" if code == CODE else f"Plan {code}", periods, openings, (model.Adjustment("ene", SURPLUS_M3, None),))
        declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by=USER, reason="Prueba del balance", source_kind="document", kind="HIPÓTESIS", version=cls.v1.code)
        cls.clock.advance(minutes=1)
        balance_plan_store.edit_balance(cls.project, plan, declaration)
        return plan

    # --- Lo que se mira ---------------------------------------------------------------------------------------------------------------

    def hand(self) -> Any:
        """El balance a mano con las capacidades de las curvas: ``hand_place`` sobre el caso de este proyecto (excedentes de ``ene``)."""
        first, second, hole = self.capacity[FIRST], self.capacity[SECOND], self.capacity[HOLE_DUMP]
        units = tuple(dd.SterileUnit(code, tuple(self.volumes[period].get(code, 0.0) for period in PERIODS), swell) for code, swell in SWELL.items())
        destinations = (dd.Destination("D1", 1, (first,) * 3, 0, 2), dd.Destination("D2", 2, (second,) * 3, 1, 2), dd.Destination("D3", 3, (hole["feb"], hole["ene"], hole["ene"]), 0, 1))
        return dd.BalanceCase(PERIODS, units, destinations, (0.0, SURPLUS_M3, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))

    def prepared(self, code: str = CODE) -> Any:
        return balance_store.prepare_balance(self.project, balance_store.BalanceRequest(code), version=self.v1.uid)

    def calculated(self, code: str = CODE) -> Any:
        return balance_store.balance_calculate(BalanceCase.prepared(self, code))

    def rows_of(self, uid: str) -> tuple[Any, ...]:
        (name,) = [row[0] for row in self.query("SELECT d.name FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out'", uid)]
        record = self.record(name, self.v1)
        with self.project.read() as conn:
            return balance_store.read_balance_rows(conn, record.locator)

    def operations_of(self, op_type: str) -> list[str]:
        return [uid for (uid,) in self.query("SELECT uid FROM gb_operation WHERE op_type = ? ORDER BY rowid", op_type)]

    def disk(self) -> Any:
        return files(self.root, skip=(), skip_dirs=("cache",))

    def refused(self, code: str, expected: str, **where: str) -> Any:
        """Preparar el plan ``code`` se rechaza con ``expected``, **sin escribir nada**, con el texto sin marcadores en los dos idiomas y los nombres de ``where`` en él."""
        before = (self.state(), self.disk())
        with self.assertRaises(messages.ResError) as caught:
            self.prepared(code)
        self.assertEqual(caught.exception.code, expected)
        self.assertEqual((self.state(), self.disk()), before, "el rechazo ha escrito algo")
        for language in ("es", "en"):
            text = caught.exception.text_in(language)
            self.assertNotIn("{", text)
            for item in where.values():
                self.assertIn(item, text)
        return caught.exception


class PrepareTest(BalanceCase):
    """RF-031-09, RF-031-15, RF-031-23, P-2: preparar lo lee todo, anota lo que consumirá y **no escribe nada**."""

    def test_a_it_prepares_the_job_from_the_curves_the_cubications_and_the_column_and_writes_nothing(self) -> None:
        before = (self.state(), self.disk())
        found = self.prepared()
        self.assertEqual((self.state(), self.disk()), before)
        job = found.job
        self.assertEqual((found.code, found.plan.code, [item.code for item in job.plan.periods]), (CODE, CODE, list(PERIODS)))
        capacities = {item.dump: item for item in job.capacities}
        self.assertEqual(set(capacities), {FIRST, SECOND, HOLE_DUMP})
        self.assertEqual([(capacities[code].priority, capacities[code].name) for code in (FIRST, SECOND, HOLE_DUMP)], [(1, NORTH), (2, SOUTH), (3, HOLE_NAME)])
        self.assertEqual(capacities[FIRST].capacity_m3, self.capacity[FIRST], "la capacidad de la curva del destino, no otra cuenta")
        self.assertEqual(capacities[SECOND].capacity_m3, self.capacity[SECOND])
        self.assertEqual(dict(capacities[HOLE_DUMP].by_period), self.capacity[HOLE_DUMP])
        self.assertTrue(capacities[HOLE_DUMP].is_hole)
        self.assertEqual({item.period: dict(item.units) for item in job.volumes}, {period: self.volumes[period] for period in PERIODS}, "el útil no entra")
        self.assertEqual({key: item.scope for key, item in job.params.items()}, {params_module.swell_key("u1"): "project", params_module.swell_key("u2"): "project"})
        self.assertEqual(dict(job.k_origin), {params_module.swell_key("u1"): "project", params_module.swell_key("u2"): "project"})
        self.assertEqual(job.others, ())
        self.assertEqual(dict(found.dumps), {FIRST: NORTH, SECOND: SOUTH, HOLE_DUMP: HOLE_NAME})
        self.assertEqual(found.version.uid, self.v1.uid)

    def test_b_what_the_operation_will_consume_and_read(self) -> None:
        """RF-031-13: cada dato con su papel —las tablas del plan, las tres cubicaciones, **las tres curvas con ``dump_capacity``** y la columna—, los parámetros (los K, los ajustes del plan, también el declarado
        sin valor, y la prioridad de cada destino; ninguna densidad) y el hash de cada dato leído."""
        found = self.prepared()
        roles = [(use.item, use.role) for use in found.inputs]
        for table, role in balance_plan_store.ROLES.items():
            self.assertIn((table, role), roles)
        for period in PERIODS:
            self.assertIn((provenance.dataset_name(provenance.VOLUMES, SOURCES[period]), balance_store.balance_volumes_role("units", SOURCES[period])), roles)
        curves = [item for item, role in roles if role == design_provenance.DUMP_CAPACITY_ROLE]
        self.assertEqual(curves, ["des_dcc_dmp_001", "des_dcc_dmp_002", "des_dcc_dmp_003"])
        self.assertEqual(roles[-1], (provenance.MATERIALS, provenance.MATERIALS_ROLE))
        self.assertEqual(len(roles), len(set(roles)))
        self.assertEqual(set(found.keys), {params_module.swell_key("u1"), params_module.swell_key("u2"), params_module.balance_key(CODE, "ene", "surplus_m3"),
                                           params_module.balance_key(CODE, "ene", "reexcavation_m3"), *(balance_store.dump_priority_key(code) for code in (FIRST, SECOND, HOLE_DUMP))})
        self.assertFalse([key for key in found.keys if key.endswith(".density")])
        self.assertEqual(set(found.seen), {item for item, _role in roles if item != provenance.MATERIALS} | {provenance.MATERIALS})
        self.assertTrue(all(len(value) == 64 for value in found.seen.values()))
        self.assertEqual(found.values[params_module.balance_key(CODE, "ene", "surplus_m3")].value, SURPLUS_M3)
        self.assertIsNone(found.values[params_module.balance_key(CODE, "ene", "reexcavation_m3")], "declarado sin valor: ninguna fila todavía")

    def test_c_closing_the_units_in_the_middle_leaves_nothing(self) -> None:
        before = (self.state(), self.disk())
        work = balance_store.prepare_balance_units(self.project, balance_store.BalanceRequest(CODE), version=self.v1.uid)
        for _ in range(4):
            next(work)
        work.close()
        self.assertEqual((self.state(), self.disk()), before)

    def test_d_what_is_missing_or_does_not_fit_is_refused_with_its_cause_and_writes_nothing(self) -> None:
        """RF-031-10, §8: el plan que no existe; una fuente que falta (la cubicación de un periodo); un destino sin curva; un relleno de hueco sin la capacidad de un periodo en que el plan lo abre; un plan sin
        periodos y otro sin destinos; sin versión editable."""
        error = self.refused("no_existe", "res.balance_not_creatable", plan="no_existe")
        self.assertIn("no_existe", error.text_in("es"))
        periods = tuple(model.Period(period, SHOWN[period], SOURCES[period]) for period in PERIODS)
        declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by=USER, reason="Prueba del balance", source_kind="document", kind="HIPÓTESIS", version=self.v1.code)
        for code, plan, expected, shown in (
                ("sin_fuente", model.BalancePlan("sin_fuente", "Sin fuente", (model.Period("feb", "Febrero", "Una cubicación que no existe"),), (model.Opening("feb", FIRST),)),
                 "res.balance_source_missing", "Una cubicación que no existe"),
                ("sin_curva", model.BalancePlan("sin_curva", "Sin curva", periods, (model.Opening("feb", "DMP-009"),)), "res.balance_curve_missing", "DMP-009"),
                ("hueco_mar", model.BalancePlan("hueco_mar", "Hueco en marzo", periods, (model.Opening("feb", FIRST), model.Opening("mar", HOLE_DUMP))), "res.balance_not_creatable", HOLE_NAME),
                ("sin_periodos", model.BalancePlan("sin_periodos", "Sin periodos"), "res.balance_no_periods", "Sin periodos"),
                ("sin_destinos", model.BalancePlan("sin_destinos", "Sin destinos", periods), "res.balance_no_dumps", "Sin destinos")):
            with self.subTest(code):
                self.clock.advance(minutes=1)
                balance_plan_store.edit_balance(self.project, plan, declaration)
                self.refused(code, expected, name=shown)

    def test_e_a_version_that_is_not_editable_is_refused(self) -> None:
        with self.assertRaises(Exception) as caught:
            balance_store.prepare_balance(self.project, balance_store.BalanceRequest(CODE), version=None)
        self.assertEqual(caught.exception.code, "core.version_required")  # type: ignore[attr-defined]

    def test_f_a_column_without_waste_is_refused(self) -> None:
        """``res.balance_no_waste_unit``: la columna sin ninguna unidad estéril; nada se escribe."""
        from tests.support.package import import_geoblender as imp

        materials = imp("reserves.materials")
        saved = bt.case_column(dd.ce031_03())
        self.clock.advance(minutes=1)
        handle = core_ops.begin_operation(self.project, provenance.EDIT_MATERIALS, settings={"units": 1}, executor="blender")
        res_store.save_materials(self.project, handle, materials.MaterialColumn((materials.Unit("fin", "Fin", "natural", "useful", "in_situ", None),)))
        try:
            self.refused(CODE, "res.balance_no_waste_unit")
        finally:
            self.clock.advance(minutes=1)
            handle = core_ops.begin_operation(self.project, provenance.EDIT_MATERIALS, settings={"units": len(saved.units)}, executor="blender")
            res_store.save_materials(self.project, handle, saved)


class CalculateTest(BalanceCase):
    """RF-031-09, 11, 12, 15, 16, CE-031-03 y 04 con proyecto: el balance sobre las curvas de los destinos creados, por pasos y sin escribir."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.prepared_balance = BalanceCase.prepared(cls, CODE)
        cls.steps = list(balance_store.balance_calculate_steps(cls.prepared_balance))
        cls.calculation = cls.steps[-1].result
        cls.hand_case = cls.hand(cls)
        cls.hand_result = dd.hand_place(cls.hand_case)

    def test_a_calculating_writes_nothing_and_reports_the_progress_of_each_period(self) -> None:
        """RF-031-23, RNF-031-05: «Calcular» no escribe nada; avanza por pasos y nombra los periodos; el último paso lleva el cálculo."""
        before = (self.state(), self.disk())
        steps = list(balance_store.balance_calculate_steps(self.prepared_balance))
        self.assertEqual((self.state(), self.disk()), before)
        self.assertEqual(steps[-1].result.rows, self.calculation.rows)
        self.assertIsInstance(self.calculation, balance_store.BalanceCalculation)
        self.assertGreater(len(self.steps), len(PERIODS))
        done = [step.done for step in self.steps]
        self.assertEqual(done, sorted(done))
        text = " ".join(step.message for step in self.steps)
        for period in PERIODS:
            self.assertIn(SHOWN[period], text)

    def test_b_what_each_dump_got_each_period_is_the_hand_balance_with_the_capacities_of_the_curves(self) -> None:
        """CE-031-03 con proyecto: lo colocado por destino y periodo y la capacidad libre al final son los de ``hand_place`` con la capacidad de la curva de cada destino."""
        rows = self.calculation.rows
        names = {"D1": FIRST, "D2": SECOND, "D3": HOLE_DUMP}
        for index, mine in enumerate(self.hand_result.periods):
            period = PERIODS[index]
            for position, destination in enumerate(self.hand_case.destinations):
                if not destination.is_open(index) and destination.closes < index:
                    continue
                if destination.opens > index:
                    continue
                found = [row for row in rows if (row.period, row.cumulative, row.dump, row.quantity) == (period, False, names[destination.code], "placed_m3")]
                (row,) = found
                self.assertAlmostEqual(row.value, mine.placed_m3[position], delta=1e-6 * max(abs(mine.placed_m3[position]), 1.0), msg=f"{period} {destination.code}")
            (diff,) = [row for row in rows if (row.period, row.cumulative, row.dump, row.unit, row.quantity) == (period, False, None, None, "diff_m3")]
            self.assertAlmostEqual(diff.value, mine.difference_m3, delta=1e-6 * max(abs(mine.available_m3), 1.0))

    def test_c_the_period_that_does_not_fit_is_warned_at_calculating_with_the_exact_deficit(self) -> None:
        """CE-031-04 con proyecto: ``ene`` no cabe (un 15 % de más) y el aviso sale **al calcular**, en ``ene``, con el déficit exacto del cálculo a mano y el K máximo menor que el vigente; el resumen lo lleva."""
        carry = [item.carry_m3 for item in self.hand_result.periods]
        self.assertGreater(carry[1], 0.0)
        found = [item for item in self.calculation.findings if item.code == "res.balance_deficit"]
        self.assertEqual(found[0].period, "ene")
        self.assertAlmostEqual(found[0].value, carry[1], delta=1e-6 * carry[1])
        kmax = dd.hand_kmax(self.hand_case, 1)
        rows = self.calculation.rows
        (row,) = [item for item in rows if (item.period, item.cumulative, item.dump, item.unit, item.quantity) == ("ene", True, None, None, "kmax")]
        self.assertAlmostEqual(row.value, kmax, delta=1e-6)
        self.assertLess(row.value, 1.30)
        self.assertIn(found[0].text("es"), self.calculation.summary("es"))

    def test_d_the_hole_has_its_capacity_by_period_and_keeps_the_last_one_when_closed(self) -> None:
        """RF-031-18: el hueco da su capacidad de cada periodo (la de su curva, al final del periodo) y, ya cerrado en ``mar``, su última capacidad y libre; lo cerrado sin usar, aparte."""
        rows = self.calculation.rows

        def value(period: str, quantity: str) -> float:
            (row,) = [item for item in rows if (item.period, item.cumulative, item.dump, item.unit, item.quantity) == (period, False, HOLE_DUMP, None, quantity)]
            return row.value

        self.assertEqual((value("feb", "capacity_m3"), value("ene", "capacity_m3")), (self.capacity[HOLE_DUMP]["feb"], self.capacity[HOLE_DUMP]["ene"]))
        self.assertEqual(value("mar", "capacity_m3"), self.capacity[HOLE_DUMP]["ene"])
        self.assertEqual(value("mar", "placed_m3"), 0.0)
        self.assertEqual(value("mar", "free_after_m3"), value("ene", "free_after_m3"))
        expected = dd.hand_place(self.hand_case).stranded_m3
        self.assertAlmostEqual(self.calculation.outcome.table.stranded_m3, expected, delta=1e-6 * max(expected, 1.0))

    def test_e_the_table_and_the_figures_have_what_the_balance_says(self) -> None:
        found = {(item.key, tuple(sorted(item.scope.items()))): item.value for item in self.calculation.figures}
        for item in self.calculation.figures:
            self.assertEqual(item.scope["balance"], CODE)
        first = self.hand_result.periods[0]
        self.assertAlmostEqual(found[("res.bal_swollen_m3", (("balance", CODE), ("period", "feb")))], first.swollen_m3, delta=1e-6)
        self.assertAlmostEqual(found[("res.bal_placed_m3", (("balance", CODE), ("dump", FIRST), ("period", "feb")))], first.placed_m3[0], delta=1e-6)

    def test_f_the_declared_without_value_adjustment_warns_and_does_not_count(self) -> None:
        """H-21: ``ene`` declara sus ajustes y no la re-excavación: no cuenta y lo dice (``res.balance_adjust_missing``); los excedentes sí suman al estéril del periodo."""
        missing = [item for item in self.calculation.findings if item.code == "res.balance_adjust_missing"]
        self.assertEqual([item.period for item in missing], ["ene"])
        (row,) = [item for item in self.calculation.rows if (item.period, item.cumulative, item.dump, item.unit, item.quantity) == ("ene", False, None, None, "surplus_m3")]
        self.assertEqual(row.value, SURPLUS_M3)

    def test_g_the_k_notes_say_where_the_k_comes_from(self) -> None:
        notes = [item for item in self.calculation.findings if item.code == "res.balance_k_from_project"]
        self.assertEqual(len(notes), 2)


class CancelTest(BalanceCase):
    """RF-031-23, RF-015-29, principio 7: cerrar los pasos de crear en cualquiera de ellos no deja **nada**."""

    def test_closing_the_creation_at_each_step_leaves_nothing(self) -> None:
        calculation = self.calculated()
        before = (self.state(), self.disk(), self.query("SELECT COUNT(*) FROM gb_figure"))
        total = balance_store.CREATE_STEPS
        for stop in range(total):
            with self.subTest(stop=stop):
                steps = balance_store.create_balance_steps(self.project, calculation, decided_by=USER)
                for _ in range(stop + 1):
                    next(steps)
                steps.close()
                self.assertEqual((self.state(), self.disk(), self.query("SELECT COUNT(*) FROM gb_figure")), before)
        self.assertEqual(self.operations_of(provenance.BALANCE), [])

    def test_a_dataset_that_changed_since_calculating_is_refused_and_leaves_nothing(self) -> None:
        """El hash de un dato leído al preparar no es el que anota la operación al empezar (otra persona cambió la columna entre «Calcular» y «Crear»): ``res.balance_not_creatable`` con el dato y **nada** escrito."""
        prepared = self.prepared()
        forged = dataclasses.replace(prepared, seen={**prepared.seen, provenance.MATERIALS: "0" * 64})
        calculation = balance_store.BalanceCalculation(forged, balance_store.calculate(forged.job))
        before = (self.state(), self.disk())
        with self.assertRaises(messages.ResError) as caught:
            balance_store.create_balance(self.project, calculation, decided_by=USER)
        self.assertEqual(caught.exception.code, "res.balance_not_creatable")
        self.assertIn(provenance.MATERIALS, caught.exception.text_in("es"))
        self.assertEqual((self.state(), self.disk()), before)

    def test_a_failure_in_the_transaction_leaves_nothing(self) -> None:
        """Lo leído cambió entre «Calcular» y «Crear»: ``res.balance_not_creatable`` y **nada** escrito (ni la operación ni los valores del plan)."""
        calculation = self.calculated()
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, params_module.swell_key("u1"), value=1.21, source="prueba", source_kind="person", decided_by=USER,
                                                            reason="Cambia un K entre calcular y crear")
        before = (self.state(), self.disk())
        with self.assertRaises(messages.ResError) as caught:
            balance_store.create_balance(self.project, calculation, decided_by=USER)
        self.assertEqual(caught.exception.code, "res.balance_not_creatable")
        self.assertEqual((self.state(), self.disk()), before)
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, params_module.swell_key("u1"), value=1.20, source="prueba", source_kind="person", decided_by=USER,
                                                            reason="Se deja como estaba")


class CreateTest(BalanceCase):
    """RF-031-09, 13, 19, 23, P-10, P-11: crear el balance en V01, **en orden** (``test_a`` a ``test_h``)."""

    stored: ClassVar[Any]
    calculation: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.calculation = cls.calculated(cls)
        cls.inputs_before = {name: record.content_sha256 for name in (*(provenance.dataset_name(provenance.VOLUMES, SOURCES[p]) for p in PERIODS), "des_dcc_dmp_001", "des_dcc_dmp_002", "des_dcc_dmp_003")
                             for record in [cls.record(cls, name, cls.v1)]}
        cls.dump_operations = cls.query(cls, "SELECT uid, status, superseded_by FROM gb_operation WHERE op_type = 'des.dump' ORDER BY rowid")
        cls.counter_before = change_counter(cls.root)
        cls.clock.advance(minutes=1)
        cls.stored = balance_store.create_balance(cls.project, cls.calculation, decided_by=USER)
        cls.counter_after = change_counter(cls.root)
        cls.uid = cls.stored.operation_uid

    def test_a_one_done_operation_in_one_transaction_with_its_table(self) -> None:
        """RF-031-23: «Crear» deja **una** operación ``res.balance`` hecha en V01 y **una** transacción; su única salida es ``res_bal_<código>`` (papel ``balance``); el mensaje lleva el aviso."""
        self.assertEqual(self.operations_of(provenance.BALANCE), [self.uid])
        self.assertEqual(self.counter_after - self.counter_before, 1)
        self.assertEqual(self.query("SELECT op_type, scope, status, supersedes_uid FROM gb_operation WHERE uid = ?", self.uid), [(provenance.BALANCE, "version", "done", None)])
        self.assertEqual([(name, role) for name, _locator, role in self.outputs(self.uid)], [("res_bal_plan_a", "balance")])
        self.assertEqual(self.outputs(self.uid)[0][1], "res_bal_plan_a_v01")
        self.assertEqual([record.name for record in self.stored.records], ["res_bal_plan_a"])
        self.assertIn("res.balance_deficit", [item.code for item in self.stored.findings])
        self.assertEqual(self.stored.message, self.calculation.summary("es"))
        ((message,),) = self.query("SELECT message FROM gb_operation WHERE uid = ?", self.uid)
        self.assertEqual(message, self.stored.message)

    def test_b_the_table_is_what_was_calculated_row_by_row(self) -> None:
        found = self.rows_of(self.uid)
        self.assertEqual(found, self.calculation.rows)
        self.assertGreater(len(found), 50)
        hashes = self.hashes_of(self.uid)
        self.assertEqual(len(hashes), 1)

    def test_c_the_inputs_each_with_its_role_and_the_hash_of_what_was_calculated(self) -> None:
        """RF-031-13: la operación consume las tablas del plan, las tres cubicaciones, **las tres curvas con ``dump_capacity``** y la columna, cada una con su papel y el hash que se leyó al preparar."""
        roles = self.inputs(self.uid)
        self.assertEqual({role for _name, role in roles}, {use.role for use in self.calculation.prepared.inputs})
        self.assertEqual([name for name, role in roles if role == "dump_capacity"], ["des_dcc_dmp_001", "des_dcc_dmp_002", "des_dcc_dmp_003"])
        consumed = {name: sha for name, sha in self.query("SELECT d.name, io.content_sha256 FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in'", self.uid)}
        for name, sha in self.calculation.prepared.seen.items():
            self.assertEqual(consumed[name], sha, name)

    def test_d_the_parameters_are_the_k_the_adjustments_and_the_priorities_and_the_settings_have_no_paths(self) -> None:
        """RF-031-12, D-2: la operación lee los K, el ajuste declarado de ``ene`` (también el que no tiene valor, **como fila de la versión**, sin valor) y la prioridad de cada destino; ni una densidad; sus ajustes dicen el
        código, el nombre y los destinos."""
        read = {key: (scope, unconfirmed) for key, scope, unconfirmed in self.query("SELECT key, scope, unconfirmed FROM gb_operation_param WHERE operation_uid = ?", self.uid)}
        self.assertEqual(set(read), set(self.calculation.prepared.keys))
        self.assertEqual(read[params_module.balance_key(CODE, "ene", "surplus_m3")], ("version", 0))
        self.assertEqual(read[params_module.balance_key(CODE, "ene", "reexcavation_m3")][0], "version", "se escribió vacío en la versión antes de abrir la operación")
        self.assertEqual(self.query("SELECT value FROM gb_parameter WHERE key = ? AND scope = 'version'", params_module.balance_key(CODE, "ene", "reexcavation_m3")), [(None,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_parameter WHERE key LIKE 'res.balance.%' AND scope = 'project' AND unconfirmed = 0"), [(0,)])
        ((settings,),) = self.query("SELECT settings FROM gb_operation WHERE uid = ?", self.uid)
        found = json.loads(settings)
        self.assertEqual((found["code"], found["name"], found["others"], found["dumps"]), (CODE, "Plan A", [], {FIRST: NORTH, SECOND: SOUTH, HOLE_DUMP: HOLE_NAME}))
        self.assertNotIn("/", settings)

    def test_e_the_figures_are_calculated_with_the_code_of_the_balance_in_their_scope(self) -> None:
        """RF-031-19: las cifras CALCULADO son las del cálculo, todas con ``{"balance": código}``, el periodo o ``until`` y, lo colocado, el destino; ninguna se pisa con otra del mismo plan."""
        stored = {(key, figures_mod.scope_json(scope)): value for key, value, scope in self.figures_of(self.uid)}
        wanted = {(item.key, figures_mod.scope_json(item.scope)): item.value for item in self.calculation.figures}
        self.assertEqual(stored, wanted)
        self.assertEqual({row[0] for row in self.query("SELECT DISTINCT kind FROM gb_figure WHERE operation_uid = ?", self.uid)}, {"CALCULADO"})
        self.assertTrue(stored)
        scopes = {json.loads(scope) for _key, scope in stored} if False else [json.loads(scope) for _key, scope in stored]
        self.assertTrue(all(scope["balance"] == CODE for scope in scopes))
        self.assertTrue({scope.get("dump") for scope in scopes} >= {FIRST, SECOND, HOLE_DUMP})

    def test_f_no_input_and_no_dump_changed(self) -> None:
        """Principio 7: el balance no cambia ninguna entrada ni toca la operación de ningún destino (su curva no cambia de contenido)."""
        after = {name: record.content_sha256 for name in self.inputs_before for record in [self.record(name, self.v1)]}
        self.assertEqual(after, self.inputs_before)
        self.assertEqual(self.query("SELECT uid, status, superseded_by FROM gb_operation WHERE op_type = 'des.dump' ORDER BY rowid"), self.dump_operations)

    def test_g_a_second_balance_of_the_same_plan_is_refused_without_writing(self) -> None:
        """``res.balance_code_taken``: un balance se crea una vez por versión; se recalcula lo obsoleto."""
        again = self.calculated()
        before = (self.state(), self.disk())
        with self.assertRaises(messages.ResError) as caught:
            balance_store.create_balance_steps(self.project, again)
        self.assertEqual(caught.exception.code, "res.balance_code_taken")
        self.assertEqual((self.state(), self.disk()), before)

    def test_h_the_same_volumes_as_a_plan_of_advances_give_the_same_table(self) -> None:
        """P-11: los periodos declarados (cubicaciones por unidades) y los del plan de avances de la 022 (``res_adv_``) dan **la misma tabla**: un balance con las mismas cifras como plan de avances (una tabla
        ``res_adv_`` con el periodo de código igual) tiene las mismas filas que el declarado."""
        rows = []
        for period in PERIODS:
            for unit, volume in self.volumes[period].items():
                rows.append(advance_figures.AdvanceRow(period, advance_figures.ALL_FRONTS, table_module.row("volume_m3", volume, unit=unit)))
            rows.append(advance_figures.AdvanceRow(period, advance_figures.ALL_FRONTS, table_module.row("volume_m3", 99999.0, unit="fin")))
        self.clock.advance(minutes=1)
        handle = core_ops.begin_operation(self.project, provenance.ADVANCES, settings={"code": "plan_022", "name": "Plan de avances"}, executor="blender", version=self.v1.uid)
        with res_store.ResultWriter(self.project, handle) as out:
            work = out.advance_table_steps("Plan de avances", rows)
            while True:
                try:
                    next(work)
                except StopIteration:
                    break
            out.commit(message="Avances sintéticos de la prueba")
        self.make_plan("plan_b", "advances")
        advances = balance_store.balance_calculate(self.prepared("plan_b"))
        declared = self.calculation
        strip = lambda found: [dataclasses.replace(row) for row in found]  # noqa: E731
        self.assertEqual(strip(advances.rows), strip(declared.rows))
        self.assertEqual([(item.key, item.value) for item in advances.figures], [(item.key, item.value) for item in declared.figures])
        inputs = {role for _name, role in self.inputs_of_prepared(advances)}
        self.assertIn(balance_store.balance_volumes_role("advances", "Plan de avances"), inputs)

    def inputs_of_prepared(self, calculation: Any) -> list[tuple[str, str]]:
        return [(use.item, use.role) for use in calculation.prepared.inputs]


class OthersTest(BalanceCase):
    """RF-031-09, H-5: lo que colocan las demás entidades de relleno (una plataforma de la 015) resta del estéril antes de los destinos, en el periodo que dice el plan; **en orden** (``test_a`` a ``test_e``)."""

    platform: ClassVar[Any]
    fills: ClassVar[dict[str, float]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        fx.write_grids(cls.project, [("corta_llano_d", gis.Raster(GRID, pd.flat_terrain(GRID), pd.CRS, pd.VERTICAL))], message="Otro terreno llano para la plataforma")
        cls.clock.advance(minutes=1)
        line = ((pd.absolute([(160.0, 200.0), (240.0, 200.0)], GRID),),)
        sdata.write_layer(cls.project, cls.clock, sdata.FieldsLayer("gis_fea_balance_plataformas", "line", (line,), ("Plataforma del balance",),
                                                                      {"ancho": (10.0,), "cota_inicial": (pd.TOP_Z_M + 1.0,), "pendiente": (0.0,)}))
        cls.clock.advance(minutes=1)
        fields = design_model.PlatformFields(layer="gis_fea_balance_plataformas", start_level_field="cota_inicial", gradient_field="pendiente", width_field="ancho")
        asked = design_model.PlatformRequest("Plataforma del balance", fields, "Plataforma del balance", pd.dataset_of("corta_llano_d"), mode="cut_fill", edge_angle_deg=35.0, reach_m=10.0)
        cls.platform = pop.finish(design_steps.platform_run(cls.project, asked, masks=cls.masks_v1, version=cls.v1.uid)).create(decided_by=USER)
        cls.clock.advance(minutes=1)
        with cls.project.read() as conn:
            cls.fills = {str(key): float(value) for key, value in conn.execute("SELECT f.key, f.value FROM gb_figure AS f JOIN gb_operation AS o ON o.uid = f.operation_uid WHERE o.op_type = 'des.platform' "
                                                                              "AND f.key IN ('des.plat_fill_m3', 'des.edge_fill_m3') AND f.value IS NOT NULL")}

    def with_use(self, code: str, period: str) -> Any:
        plan = dataclasses.replace(self.make_plan(code), uses=(model.FillUse("PLT-001", period),))
        declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by=USER, reason="Prueba del balance", source_kind="document", kind="HIPÓTESIS", version=self.v1.code)
        self.clock.advance(minutes=1)
        balance_plan_store.edit_balance(self.project, plan, declaration)
        return plan

    def test_a_the_platform_fill_is_read_by_entity_and_figure(self) -> None:
        self.assertTrue(self.fills and sum(self.fills.values()) > 0.0, "la plataforma rellena algo")
        self.with_use("plan_c", "ene")
        found = self.prepared("plan_c")
        self.assertEqual({(item.entity, item.figure): item.volume_m3 for item in found.job.others}, {("PLT-001", key): value for key, value in self.fills.items()})
        self.assertEqual({item.period for item in found.job.others}, {"ene"})
        self.assertEqual(sorted(sorted(dict(item).items()) for item in found.fills), sorted(sorted({"entity": "PLT-001", "figure": key, "volume_m3": value}.items()) for key, value in self.fills.items()))
        self.assertIn(("fill_plt_001", design_provenance.dataset_name(design_provenance.ENTITY_SURFACE_GRID, "Plataforma del balance")), [(use.role, use.item) for use in found.inputs])

    def test_b_it_subtracts_from_the_waste_of_its_period_before_the_dumps(self) -> None:
        """A9: ``a colocar = disponible + arrastre − O``: en ``ene`` los destinos reciben lo de la plataforma menos; la diferencia del periodo sigue cuadrando; es lo de ``hand_place`` con O."""
        calculation = self.calculated("plan_c")
        wanted = sum(self.fills.values())
        rows = calculation.rows
        (other,) = [row for row in rows if (row.period, row.cumulative, row.dump, row.unit, row.quantity) == ("ene", False, None, None, "other_fill_m3")]
        self.assertAlmostEqual(other.value, wanted, delta=1e-6)
        case = dataclasses.replace(self.hand(), other_fills_m3=(0.0, wanted, 0.0))
        mine = dd.hand_place(case)
        (placed,) = [row for row in rows if (row.period, row.cumulative, row.dump, row.unit, row.quantity) == ("ene", False, None, None, "placed_m3")]
        self.assertAlmostEqual(placed.value, sum(mine.periods[1].placed_m3), delta=1e-6 * max(sum(mine.periods[1].placed_m3), 1.0))
        (diff,) = [row for row in rows if (row.period, row.cumulative, row.dump, row.unit, row.quantity) == ("ene", False, None, None, "diff_m3")]
        self.assertAlmostEqual(diff.value, mine.periods[1].difference_m3, delta=1e-6 * max(abs(mine.periods[1].available_m3), 1.0))

    def test_c_without_a_period_it_counts_only_in_the_total_of_the_plan_and_says_so(self) -> None:
        self.with_use("plan_d", "")
        calculation = self.calculated("plan_d")
        self.assertIn("res.balance_other_fill_no_period", [item.code for item in calculation.findings])
        self.assertEqual([row.value for row in calculation.rows if row.quantity == "other_fill_m3" and row.dump is None and row.unit is None], [0.0] * 6)

    def test_d_the_balance_records_what_the_entities_placed_as_data_and_consumes_their_surface(self) -> None:
        calculation = self.calculated("plan_c")
        self.clock.advance(minutes=1)
        stored = balance_store.create_balance(self.project, calculation, decided_by=USER)
        ((settings,),) = self.query("SELECT settings FROM gb_operation WHERE uid = ?", stored.operation_uid)
        found = json.loads(settings)
        self.assertEqual(sorted(found["others"], key=lambda item: item["figure"]), sorted(({"entity": "PLT-001", "figure": key, "volume_m3": value} for key, value in self.fills.items()), key=lambda item: item["figure"]))
        self.assertIn("fill_plt_001", [role for _name, role in self.inputs(stored.operation_uid)])

    def test_e_a_use_of_an_entity_without_a_fill_is_refused(self) -> None:
        """``res.balance_other_fill_unknown``: un uso de una entidad que no rellena nada (``PLT-009``) se rechaza con la entidad; nada se escribe."""
        plan = dataclasses.replace(self.make_plan("plan_e"), uses=(model.FillUse("PLT-009", "ene"),))
        declaration = plan_store.Declaration(source="Valores sintéticos de prueba", decided_by=USER, reason="Prueba del balance", source_kind="document", kind="HIPÓTESIS", version=self.v1.code)
        self.clock.advance(minutes=1)
        balance_plan_store.edit_balance(self.project, plan, declaration)
        self.refused("plan_e", "res.balance_other_fill_unknown", entity="PLT-009")


class ObsoleteTest(BalanceCase):
    """Un destino obsoleto no tiene una curva al día: ``res.balance_curve_missing`` con su nombre (RF-031-13; «Calcule o recalcule el destino y repita»)."""

    def test_an_out_of_date_dump_is_refused(self) -> None:
        self.change(f"des.dump.{SECOND.lower().replace('-', '_')}.spill_m", 5.0)
        self.refused(CODE, "res.balance_curve_missing", dump=SOUTH)


class ScaleTest(unittest.TestCase):
    """RNF-031-03 y RNF-031-05: 10 destinos × 20 periodos × 10 unidades sin proyecto; el cálculo entero en ≤ 2 s y ningún paso pasa de 0,2 s (la prueba pesada, al «hito»: P-15)."""

    def test_the_balance_of_ten_dumps_by_twenty_periods_has_its_budget(self) -> None:
        from tests.unit.reserves.test_balance_prepare import job_of

        job = job_of(dd.scale_balance_case())
        longest, started = 0.0, time.perf_counter()
        steps = balance_store.calculate_steps(job)
        last = None
        while True:
            begin = time.perf_counter()
            try:
                last = next(steps)
            except StopIteration:
                break
            longest = max(longest, time.perf_counter() - begin)
        total = time.perf_counter() - started
        self.assertIsInstance(last.result, balance_store.BalanceOutcome)
        self.assertLessEqual(total, 2.0, f"el cálculo de 10 × 20 tardó {total:.2f} s")
        self.assertLessEqual(longest, 0.2, f"un paso tardó {longest:.3f} s")
        self.assertEqual(len(last.result.table.rows), 40)


if __name__ == "__main__":
    unittest.main()
