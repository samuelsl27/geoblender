# SPDX-License-Identifier: GPL-3.0-or-later
"""El ciclo con la 022: un relleno de hueco lee la excavación de cada periodo y el plan de la 022 lee el destino como su relleno declarado, y el balance lee la curva del hueco (spec 031, T22; HU-031-2;
RF-031-13; RF-008-26; H-19 y T-4 del plan 031; plan 031 §2.1; P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

**El ciclo.** Un relleno de hueco (``des.dump``) toma como apoyo de cada periodo la excavación de ese periodo (``res_exc_<plan>_<periodo>``, que escribe ``res.advances``); el balance lee la curva del hueco;
el **estado por periodo** (``des.dump_stage``, T23) lee el balance, el apoyo del hueco y las excavaciones, y el plan de la 022 **declara los estados** (``des_dst_``) como su relleno (RF-022-15: la forma completa
al final del periodo): ``res.advances`` → excavación → ``des.dump`` → curva → ``res.balance`` → ``des.dump_stage`` → estados → ``res.advances``. Un cambio del destino deja obsoletos el destino, el balance, el
estado y el plan de la 022 (lee los estados nuevos); el plan **no cambia lo que escribió** (la excavación no depende de lo declarado: su contenido es el mismo al recalcular), así que **ni el destino ni el
estado vuelven a quedar obsoletos y la marca se quita**: «Recalcular lo obsoleto» (con varias pasadas) acaba con el plan vacío y ninguna operación obsoleta sin salida.

**Lo que es de la prueba.** El plan de la 022 es aquí una operación ``res.advances`` **hecha a mano** sobre la rejilla de este proyecto (la de las cortas: 2 m), con las excavaciones de cada periodo y su
función de recálculo, no el cálculo de avances de la 022 (que necesita su propia rejilla y sus frentes): lo que se prueba es el grafo del ciclo y el recálculo del balance y de los estados dentro de él.

**Hallazgo de la T23 y su arreglo (T23b).** Con los estados declarados el ciclo es de cuatro operaciones y, tal como salió la T21, **no se asentaba solo**: el balance se rehusaba a recalcularse porque la curva
que lee es de un destino que vuelve a quedar obsoleto por herencia, por la causa del propio balance. La T23b relaja la regla de la curva **solo al recalcular y solo por el ciclo propio**
(``reserves.balance_cycle.settles_with``): ``test_b`` (un derrame) y ``test_c`` (un K) prueban que «Recalcular lo obsoleto» lo asienta y ``test_d`` que una causa ajena sigue rechazándose. La salida de la T23
(quitar lo que el plan declara, recalcular y volver a declarar) **ya no hace falta** y su prueba se retiró: ``test_a`` sigue probando que declarar el relleno no deja nada obsoleto.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, ClassVar

import numpy as np

from tests.support import pit_data as pd
from tests.support.package import import_geoblender
from tests.unit.design import milestone_dump_stage as mds
from tests.unit.design.milestone_dump_recompute import FLAT_C, HOLE, finish_steps
from tests.unit.design.milestone_dump_steps import FLAT, GRID, LOW, request
from tests.unit.reserves import milestone_balance_create as mbc
from tests.unit.reserves.milestone_balance_create import CODE
from tests.unit.design.milestone_dump_create import CreateCase

advance_figures = import_geoblender("reserves.advance_figures")
balance_plan_store = import_geoblender("reserves.balance_plan_store")
balance_store = import_geoblender("reserves.balance_store")
core_ops = import_geoblender("core.provenance.operations")
design_provenance = import_geoblender("design.provenance")
dump_model = import_geoblender("design.dump_model")
gis = import_geoblender("gis")
gis_writer = import_geoblender("gis.geotiff.writer")
model = import_geoblender("reserves.balance_model")
provenance = import_geoblender("reserves.provenance")
recompute_mod = import_geoblender("core.provenance.recompute")
res_messages = import_geoblender("reserves.messages")
res_store = import_geoblender("reserves.store")
table_module = import_geoblender("reserves.table")

PLAN_022 = "plan_022"
HOLE_CODE = "DMP-001"
SPAN = ("feb", "ene")
ARRAYS: dict[str, np.ndarray] = {}
"""Lo que escribe el plan de la 022 de cada periodo (la excavación: la superficie del terreno de ese periodo)."""
TEMPORARY: dict[str, Path] = {}


def read_terrain(project: Any, name: str, version_uid: str) -> np.ndarray:
    """Las cotas de la rejilla ``name`` del proyecto."""
    work = import_geoblender("design.surfaces").read_surface_steps(project, name, version_uid=version_uid)
    while True:
        try:
            next(work)
        except StopIteration as done:
            return np.asarray(done.value.values)


def excavation_name(period: str) -> str:
    return provenance.dataset_name(provenance.ADVANCE_EXCAVATION, f"{PLAN_022}_{period}")


def write_plan_022(project: Any, version_uid: str, grid: Any, *, fills: tuple[str, ...], supersedes: str | None) -> Any:
    """La operación ``res.advances`` de prueba: escribe la excavación de cada periodo (``res_exc_``, siempre **los mismos valores**) y **consume los estados** ``fills`` (las superficies ``des_dst_`` de
    ``des.dump_stage``) como su relleno declarado (``fill_relleno``, RF-022-15)."""
    inputs = tuple(core_ops.Use(name, provenance.advance_fill_role("relleno")) for name in fills)
    handle = core_ops.begin_operation(project, provenance.ADVANCES, settings={"code": PLAN_022, "name": "Plan de avances", "fill": list(fills)}, inputs=inputs, executor="blender", version=version_uid,
                                      supersedes=supersedes)
    crs, vertical = pd.CRS, pd.VERTICAL
    with res_store.ResultWriter(project, handle) as out:
        for period in SPAN:
            final = TEMPORARY["dir"] / f"exc_{period}_{handle.uid}.tif"
            work = advance_figures.write_surface_steps(gis.Raster(grid, ARRAYS[period], crs, vertical), final, gis_writer.temporary_path(final))
            while True:
                try:
                    next(work)
                except StopIteration as done:
                    digest = done.value
                    break
            out.adopt_grid(provenance.ADVANCE_EXCAVATION, f"{PLAN_022}_{period}", gis_writer.temporary_path(final), digest)
        out.commit(message="Excavaciones de prueba del plan de la 022")
    return handle


def recompute_plan_022(request_: Any) -> Any:
    """La función de recálculo de ``res.advances`` de la prueba: lo mismo que escribió, con los estados que declaraban sus ajustes que **siguen vigentes**."""
    project = request_.project
    wanted = tuple(request_.settings.get("fill") or ())
    with project.read() as conn:
        found = tuple(name for name in wanted if conn.execute("SELECT 1 FROM gb_dataset WHERE name = ? AND status = 'current'", (name,)).fetchone())
    return write_plan_022(project, request_.version, GRID, fills=found, supersedes=request_.operation_uid)


class CycleCase(mds.StageCase):
    """El proyecto de los destinos con **un relleno de hueco** cuyos apoyos son las excavaciones de un plan de la 022, un balance sobre él y, en ``CycleTest``, sus estados declarados como relleno del plan."""

    grid: ClassVar[Any]
    hole: ClassVar[Any]
    plan_022: ClassVar[str]

    @classmethod
    def res_functions(cls) -> Any:
        return {"res.balance": mds.mbr.recompute_balance, "res.advances": recompute_plan_022}

    @classmethod
    def make_dumps(cls) -> None:
        """El plan de la 022 (sin relleno declarado todavía) y el relleno de hueco sobre sus excavaciones; el ciclo se cierra después, cuando hay estados que declarar (``CycleTest``)."""
        cls.grid = GRID
        directory = Path(tempfile.mkdtemp(prefix="gb-cy-"))
        TEMPORARY["dir"] = directory
        cls.addClassCleanup(lambda: [path.unlink(missing_ok=True) for path in directory.glob("*")])
        ARRAYS["feb"], ARRAYS["ene"] = read_terrain(cls.project, FLAT, cls.v1.uid), read_terrain(cls.project, LOW, cls.v1.uid)
        cls.clock.advance(minutes=1)
        cls.plan_022 = str(write_plan_022(cls.project, cls.v1.uid, cls.grid, fills=(), supersedes=None).uid)
        cls.clock.advance(minutes=1)
        asked = request(HOLE, layer=mbc.base.DUMPS_C, kind="hole", start=FLAT_C, priority=1, max_crown_m=161.5,
                        period_supports=tuple((period, excavation_name(period)) for period in SPAN))
        cls.hole = CreateCase.make(cls, asked)
        cls.dumps = {HOLE_CODE: cls.hole}
        cls.capacity = {HOLE_CODE: {period: dump_model.capacity_of(cls.hole[1].curve, period) for period in SPAN}}

    @classmethod
    def write_cubications(cls) -> None:
        """Dos cubicaciones que caben en el hueco al final del plan (en ``feb`` aún no tiene capacidad: déficit, que se arrastra)."""
        cls.volumes = {"feb": {"u1": 1000.0, "u2": 0.0}, "ene": {"u1": 10000.0, "u2": 5000.0}}
        for period in SPAN:
            cls.clock.advance(minutes=1)
            handle = core_ops.begin_operation(cls.project, provenance.VOLUME, settings={"name": mbc.SOURCES[period], "units": True}, executor="blender", version=cls.v1.uid)
            with res_store.ResultWriter(cls.project, handle) as out:
                out.table(provenance.VOLUMES, mbc.SOURCES[period], mbc.period_rows(cls.volumes[period]))
                out.commit(message=f"Cubicación sintética de {period}")

    @classmethod
    def make_plan(cls, code: str = CODE, kind: str = "units") -> Any:
        periods = tuple(model.Period(period, mbc.SHOWN[period], mbc.SOURCES[period], kind) for period in SPAN)
        plan = model.BalancePlan(code, "Plan A", periods, tuple(model.Opening(period, HOLE_CODE) for period in SPAN))
        cls.clock.advance(minutes=1)
        balance_plan_store.edit_balance(cls.project, plan, None)
        return plan

    def graph_stale(self) -> list[str]:
        """Las operaciones **vigentes** (hechas y sin sustituir) obsoletas: el plan de «Recalcular lo obsoleto» las ve."""
        return [uid for (uid,) in self.query("SELECT uid FROM gb_operation WHERE status = 'done' AND superseded_by IS NULL") if self.stale_causes(uid)]

    def current_of(self, op_type: str) -> str:
        (found,) = [uid for (uid,) in self.query("SELECT uid FROM gb_operation WHERE op_type = ? AND status = 'done' AND superseded_by IS NULL", op_type)]
        return str(found)


class CycleTest(CycleCase):
    """RF-031-13, RF-008-26, H-19: el ciclo se asienta. **En orden** (``test_a`` en adelante)."""

    stage_names: ClassVar[tuple[str, ...]]

    @classmethod
    def setUpClass(cls) -> None:
        """Con el balance ya creado (``StageCase``): **los estados** del hueco (con las excavaciones del plan, RF-031-24) y, después, el plan de la 022 declarándolos como su relleno: la edición que cierra el ciclo."""
        super().setUpClass()
        cls.helper.make_stage(cls.helper.asked(name="Estados del hueco", excavations=tuple((period, excavation_name(period)) for period in SPAN)))
        cls.stage_names = tuple(name for name, _sha in cls.helper.stage_grids(cls.helper.current_stage()))
        cls.clock.advance(minutes=1)
        cls.plan_022 = str(write_plan_022(cls.project, cls.v1.uid, cls.grid, fills=cls.stage_names, supersedes=cls.plan_022).uid)
        cls.clock.advance(minutes=1)

    def test_a_the_cycle_is_in_the_graph_and_everything_is_up_to_date_when_it_is_closed(self) -> None:
        """H-19, RF-022-15: el plan de la 022 consume **los estados** del hueco (``des_dst_``) como su relleno declarado, el estado lee el balance y las excavaciones que escribe el plan, y el destino lee
        lo que el plan escribió; **cerrar el ciclo (declarar el relleno) no deja nada obsoleto**: la excavación que reescribe el plan es la misma (ni el destino ni el estado dependen de lo declarado)."""
        self.assertTrue(self.stage_names, "el hueco tiene algún estado con volumen")
        for name in self.stage_names:
            self.assertIn((name, provenance.advance_fill_role("relleno")), self.inputs(self.plan_022))
        dump = self.current_of(design_provenance.DUMP)
        self.assertEqual({name for name, role in self.inputs(dump) if role == design_provenance.SURFACE_ROLE and name.startswith("res_exc_")}, {excavation_name(period) for period in SPAN})
        stage = self.current_of(design_provenance.DUMP_STAGE)
        self.assertIn((self.balance_name, "balance"), self.inputs(stage))
        self.assertTrue({excavation_name(period) for period in SPAN} <= {name for name, _role in self.inputs(stage)})
        self.assertEqual((self.graph_stale(), self.recompute_plan()), ([], []))

    def settle(self) -> Any:
        """«Recalcular lo obsoleto» de una vez (varias pasadas, con tope): lo que pulsa la persona."""
        self.clock.advance(minutes=1)
        return finish_steps(recompute_mod.recompute_settled_steps(self.project))

    def excavations(self) -> dict[str, str]:
        """El hash de la excavación de cada periodo que escribe el plan de la 022."""
        return {period: self.record(excavation_name(period), self.v1).content_sha256 for period in SPAN}

    def test_b_with_the_states_declared_a_changed_dump_settles_by_itself(self) -> None:
        """**T23b (H-19, T-4; RF-031-13, RF-031-17, RF-022-15, RF-008-26).** Con los estados **declarados** por el plan de la 022 el ciclo es de cuatro operaciones (destino → balance → estado → plan →
        destino por la excavación): cambiar el derrame del destino deja obsoletos el destino, el balance, el estado y el plan, y «Recalcular lo obsoleto» (varias pasadas, con tope) **lo asienta solo**:
        el destino primero, el balance con la curva del destino rehecho (obsoleta solo por su propio ciclo), el estado y el plan; la excavación que reescribe el plan es la misma (la marca se quita) y
        no queda nada obsoleto. (Antes de la T23b el balance se rehusaba con ``res.balance_curve_missing`` y el ciclo quedaba obsoleto sin salida: lo caracterizaba esta prueba.)"""
        stage_before = self.current_of(design_provenance.DUMP_STAGE)
        dump_before, plan_before, balance_before = (self.current_of(op) for op in (design_provenance.DUMP, provenance.ADVANCES, provenance.BALANCE))
        excavations = self.excavations()
        self.change_dump(HOLE_CODE, "spill_m", 4.0)
        self.assertTrue(self.stale_causes(dump_before))
        self.assertTrue(self.stale_causes(balance_before), "el balance lee la curva del destino")
        self.assertTrue(self.stale_causes(stage_before), "el estado lee el balance y los parámetros del destino")
        self.assertEqual(self.recompute_plan(), [(design_provenance.DUMP,), (provenance.BALANCE,), (design_provenance.DUMP_STAGE,), (provenance.ADVANCES,)])
        outcome = self.settle()
        self.assertEqual([(result.unit.op_types, result.status) for result in outcome.results],
                         [((design_provenance.DUMP,), recompute_mod.UnitStatus.DONE), ((provenance.BALANCE,), recompute_mod.UnitStatus.DONE),
                          ((design_provenance.DUMP_STAGE,), recompute_mod.UnitStatus.DONE), ((provenance.ADVANCES,), recompute_mod.UnitStatus.DONE)], "en el orden del ciclo")
        self.assertFalse(outcome.limit_reached)
        self.assertEqual((self.graph_stale(), self.recompute_plan()), ([], []), "todo vigente: el ciclo se asienta")
        for before, op in ((dump_before, design_provenance.DUMP), (balance_before, provenance.BALANCE), (stage_before, design_provenance.DUMP_STAGE), (plan_before, provenance.ADVANCES)):
            self.assertNotEqual(self.current_of(op), before, f"{op} se rehízo")
        self.assertEqual(self.excavations(), excavations, "la excavación no cambia: la marca se quita")
        names = tuple(name for name, _sha in self.helper.stage_grids(self.current_of(design_provenance.DUMP_STAGE)))
        self.assertEqual(names, self.stage_names, "los mismos estados, con la curva y el balance nuevos")
        for name in names:
            self.assertIn((name, provenance.advance_fill_role("relleno")), self.inputs(self.current_of(provenance.ADVANCES)), "el plan sigue declarando los estados")
        rows = self.rows_of(self.current_of(provenance.BALANCE))
        found = [row.value for row in rows if (row.period, row.cumulative, row.dump, row.unit, row.quantity) == ("ene", False, HOLE_CODE, None, "capacity_m3")]
        self.assertEqual(found, [self.capacity_of_curve()], "el balance lee la curva nueva del hueco")

    def test_c_with_the_states_declared_a_changed_k_settles_by_itself(self) -> None:
        """**T23b.** Lo que el hallazgo de la T23 decía de «incluso con un simple K»: cambiar un K deja obsoletos el balance, el estado y el plan (y, por herencia, el destino) y «Recalcular lo obsoleto»
        lo asienta: no queda nada obsoleto con los estados declarados y la excavación no cambia."""
        balance_before = self.current_of(provenance.BALANCE)
        excavations = self.excavations()
        self.change_k("u2", 1.36, reason="Se ajusta el K de la unidad 2")
        self.assertTrue(self.stale_causes(balance_before))
        outcome = self.settle()
        self.assertTrue(outcome.results)
        self.assertEqual([result.status for result in outcome.results], [recompute_mod.UnitStatus.DONE] * len(outcome.results), [result for result in outcome.results])
        self.assertFalse(outcome.limit_reached)
        self.assertEqual((self.graph_stale(), self.recompute_plan()), ([], []))
        self.assertNotEqual(self.current_of(provenance.BALANCE), balance_before)
        self.assertEqual(self.excavations(), excavations)

    def prepare(self, *, settling: str | None) -> Any:
        return balance_store.prepare_balance(self.project, balance_store.BalanceRequest(CODE), version=self.v1.uid, settling=settling)

    def test_d_a_stale_curve_by_a_cause_of_its_own_is_still_refused_and_one_by_the_cycle_only_when_recomputing(self) -> None:
        """**T23b.** La relajación es solo del ciclo propio y solo al recalcular: el destino con **su** parámetro cambiado (causa directa, ajena al balance) sigue rehusándose con
        ``res.balance_curve_missing`` también al recalcular el balance; el destino rehecho, obsoleto solo por su ciclo, vale al recalcular y **no** al crear."""
        balance = self.current_of(provenance.BALANCE)
        self.change_dump(HOLE_CODE, "spill_m", 5.0)
        for settling in (balance, None):
            with self.assertRaises(res_messages.ResError) as caught:
                self.prepare(settling=settling)
            self.assertEqual(caught.exception.code, "res.balance_curve_missing")
        self.clock.advance(minutes=1)
        dump_before = self.current_of(design_provenance.DUMP)
        finish_steps(recompute_mod.recompute_steps(self.project, cancelled=lambda: self.current_of(design_provenance.DUMP) != dump_before))
        self.assertTrue(self.stale_causes(self.current_of(design_provenance.DUMP)), "el destino rehecho hereda lo obsoleto del plan, que cuelga del balance")
        self.assertEqual(self.prepare(settling=balance).code, CODE)
        with self.assertRaises(res_messages.ResError) as caught:
            self.prepare(settling=None)
        self.assertEqual(caught.exception.code, "res.balance_curve_missing", "al crear, una curva obsoleta se rechaza siempre")
        self.settle()
        self.assertEqual((self.graph_stale(), self.recompute_plan()), ([], []))

    def capacity_of_curve(self) -> float:
        record = self.record("des_dcc_dmp_001", self.v1)
        with self.project.read() as conn:
            rows = conn.execute(f'SELECT volume_m3, period FROM "{record.locator}" ORDER BY fid').fetchall()
        return max(float(volume) for volume, period in rows if period == "ene")


if __name__ == "__main__":
    import unittest

    unittest.main()
