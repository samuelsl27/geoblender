# SPDX-License-Identifier: GPL-3.0-or-later
"""El estado por periodo de los destinos con proyecto, la cascada con un K y reproducirlo (spec 031, T23; HU-031-3; RF-031-17, RF-031-18, RF-031-13; RF-022-15; RF-008-26; RF-009-11; RF-015-16, 29;
plan 031 §5.2.3 y §5.3.2; H-19, P-4; P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

Sobre el proyecto de los destinos de ``milestone_balance_create`` (dos escombreras exteriores encadenadas, un relleno de hueco de dos periodos, la columna con sus K, tres cubicaciones por unidades y un
balance de tierras creado), con ``des.dump_stage`` registrado con su función **real** de recalcular y de reproducir. Lo puro (el cierre sobre el apoyo, ``NaN`` fuera de la ventana, el hueco, el hallazgo y
la tabla del balance) está en ``test_dump_stage``:

- **Crear** (:class:`StageTest`, en orden): los estados de **todos** los destinos y periodos del balance contra la cuenta a mano de ``dump_data`` (el volumen acumulado = Σ colocado, ≤ la capacidad), en
  la rejilla del proyecto con ``NaN`` fuera de la ventana de cada destino, cada uno con su papel y su nombre (``des_dst_<DMP>_<p>_<vNN>``), la tabla ``des_dsr_`` y las cifras con su ámbito; **ninguna
  entrada cambia** (hash de los datos y operaciones de los destinos y del balance); **cambiar un K deja obsoletos el balance y sus estados y no los destinos** y «Recalcular lo obsoleto» rehace **el balance
  primero**; cambiar una cubicación mueve los estados; cambiar el derrame de un destino rehace el destino, el balance y el estado **en ese orden**.
- **Preparar y cancelar** (:class:`PrepareTest`): preparar no escribe nada y rechaza con su causa (un balance que no existe, un destino o un periodo que el balance no da); cerrar los pasos a mitad no
  deja nada (ni la operación ni los temporales).
- **Reproducir** (:class:`StageReproduceTest`, RF-009-11): ``V01.r1`` congelada con los destinos, el balance y los estados se reproduce **sin proyecto** con el mismo hash de cada rejilla y de la tabla y las
  mismas cifras, sin escribir nada.
"""

from __future__ import annotations

import json
import unittest
from typing import Any, ClassVar

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.support.versions_fixtures import change_counter, files
from tests.unit.design import milestone_dump_recompute as base
from tests.unit.design.milestone_dump_recompute import finish_steps
from tests.unit.reserves import milestone_balance_create as mbc
from tests.unit.reserves import milestone_balance_recompute as mbr
from tests.unit.reserves.milestone_balance_create import CODE, FIRST, HOLE_DUMP, PERIODS, SECOND, USER

balance_store = import_geoblender("reserves.balance_store")
core_params = import_geoblender("core.params")
design_provenance = import_geoblender("design.provenance")
design_reproduce = import_geoblender("design.reproduce")
dump_stage_store = import_geoblender("design.dump_stage_store")
freeze = import_geoblender("core.versions.freeze")
messages = import_geoblender("design.messages")
provenance = import_geoblender("reserves.provenance")
recompute_mod = import_geoblender("core.provenance.recompute")
reproduce_mod = import_geoblender("core.versions.reproduce")
store = import_geoblender("design.store")
surfaces = import_geoblender("design.surfaces")

STAGE = "Estado del plan A"
DUMPS = (FIRST, SECOND, HOLE_DUMP)
D_OF = {FIRST: 0, SECOND: 1, HOLE_DUMP: 2}
"""El índice de cada destino en el balance a mano de ``BalanceCase.hand`` (D1, D2, D3)."""
TOLERANCE = 1e-3
"""D-9: el volumen de un estado a ≤ 0,1 % del que le colocó el balance."""
OPEN_FROM = {FIRST: 0, SECOND: 1, HOLE_DUMP: 0}
"""El primer periodo (índice) en que el balance da fila a cada destino (antes de abrirse no hay fila)."""


def stage_function(request_: Any) -> Any:
    """Lo que registra ``bl`` como función de recálculo y de reproducción de ``des.dump_stage``: lleva los pasos del recálculo hasta el final."""
    if isinstance(request_, recompute_mod.RecomputeRequest):
        handle, work = store.recompute_run(request_)
        finish_steps(work)
        return handle
    return design_reproduce.reproduce_dump_stage(request_)


def read_state(project: Any, name: str, version_uid: str) -> np.ndarray:
    """Las cotas de la rejilla ``name`` del proyecto (con sus ``NaN``)."""
    work = surfaces.read_surface_steps(project, name, version_uid=version_uid)
    while True:
        try:
            next(work)
        except StopIteration as done:
            return np.asarray(done.value.values)


class StageCase(mbr.RecomputeCase):
    """Lo de ``RecomputeCase`` con ``des.dump_stage`` registrado con su función real y un balance creado."""

    swell: ClassVar[dict[str, float]]
    balance_name: ClassVar[str]
    helper: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(registered(design_provenance.operation_def(design_provenance.DUMP_STAGE, stage_function, stage_function), *design_provenance.DUMP_STAGE_FIGURES))
        cls.swell = dict(mbc.SWELL)
        balance_store.create_balance(cls.project, cls.calculated(cls), decided_by=USER)
        cls.balance_name = provenance.dataset_name(provenance.BALANCE_TABLE, CODE)
        cls.clock.advance(minutes=1)
        cls.helper = cls(next(name for name in dir(cls) if name.startswith("test_")))  # los métodos de ayuda de la clase, con ``self`` de verdad (los ``setUpClass`` no tienen instancia)

    # --- Lo que se mira ---------------------------------------------------------------------------------------------------------------

    def asked(self, **changes: Any) -> Any:
        return dump_stage_store.StageRequest(**{"name": STAGE, "balance": self.balance_name, **changes})

    def prepared_stage(self, asked: Any = None, **options: Any) -> Any:
        return dump_stage_store.prepare_stage(self.project, self.asked() if asked is None else asked, version=self.v1.uid, **options)

    def make_stage(self, asked: Any = None) -> tuple[Any, Any, Any]:
        """Prepara, calcula y crea los estados de ``asked`` (todos, por defecto): lo preparado, su resultado y lo guardado."""
        self.clock.advance(minutes=1)
        prepared = self.prepared_stage(asked)
        outcome, stored = dump_stage_store.create_stage(self.project, prepared)
        return prepared, outcome, stored

    def current_stage(self) -> str:
        found = [uid for (uid,) in self.query("SELECT uid FROM gb_operation WHERE op_type = 'des.dump_stage' AND status = 'done' AND superseded_by IS NULL ORDER BY rowid")]
        self.assertEqual(len(found), 1, found)
        return str(found[0])

    def stage_grids(self, uid: str) -> list[tuple[str, str]]:
        """Los datos con papel ``dump_stage`` que escribió la operación ``uid`` (nombre, hash), en su orden."""
        return [(str(name), str(sha)) for name, sha in self.query(
            "SELECT d.name, d.content_sha256 FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' AND io.role = 'dump_stage' ORDER BY io.fid", uid)]

    def stage_rows(self, uid: str) -> list[dict[str, Any]]:
        (name,) = [str(row[0]) for row in self.query(
            "SELECT d.name FROM gb_operation_io io JOIN gb_dataset d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' AND io.role = 'dump_stage_table'", uid)]
        record = self.record(name, self.v1)
        columns = [column.name for column in store.columns_of("des.dump_stage", "dsr")]
        with self.project.read() as conn:
            return [dict(zip(columns, row, strict=True)) for row in conn.execute(f'SELECT {", ".join(columns)} FROM "{record.locator}" ORDER BY fid')]

    def untouched(self) -> dict[str, Any]:
        """Lo que no es de los estados y no debe cambiar al pedirlos: los datos vigentes de los destinos, el balance y las cubicaciones (nombre y hash) y las operaciones que los hicieron."""
        return {"datasets": self.query("SELECT name, content_sha256 FROM gb_dataset WHERE status = 'current' AND name NOT LIKE 'des_dst_%' AND name NOT LIKE 'des_dsr_%' ORDER BY name"),
                "operations": self.query("SELECT uid, status, superseded_by FROM gb_operation WHERE op_type != 'des.dump_stage' ORDER BY rowid")}

    def hand_cumulative(self) -> dict[tuple[str, str], float]:
        """El volumen acumulado de cada destino al final de cada periodo **a mano** (``dump_data.hand_place`` con las capacidades de las curvas, los K y las cubicaciones de hoy): lo que da fila al balance."""
        balance = dd.hand_place(self.hand_with(self.swell))
        found: dict[tuple[str, str], float] = {}
        for code in DUMPS:
            running = 0.0
            for index, period in enumerate(PERIODS):
                running += balance.periods[index].placed_m3[D_OF[code]]
                if index >= OPEN_FROM[code]:
                    found[(code, period)] = running
        return found

    def support_of(self, prepared: Any, code: str, period: str) -> np.ndarray:
        """El apoyo del destino ``code`` en ``period`` de lo preparado: el suyo, o el del último periodo de un hueco a ese periodo."""
        job = next(item for item in prepared.job.dumps if item.code == code)
        if not job.spec.is_hole:
            return job.support
        found = [item for item in job.periods if PERIODS.index(item) <= PERIODS.index(period)]
        return job.hole_support(found[-1]).surface


class StageTest(StageCase):
    """RF-031-17, RF-031-18, RF-031-13, RF-008-26, RF-015-16: crear los estados, la cascada con un K y recalcular. **En orden** (``test_a`` en adelante)."""

    prepared: ClassVar[Any]
    outcome: ClassVar[Any]
    stored: ClassVar[Any]
    before: ClassVar[dict[str, Any]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.before = cls.helper.untouched()
        cls.prepared, cls.outcome, cls.stored = cls.helper.make_stage()

    def test_a_every_state_holds_the_accumulated_volume_of_the_balance_on_the_grid_of_the_project_with_nan_outside_its_window(self) -> None:
        """RF-031-17, RF-031-18, P-4, T-3 del plan 022: un estado por destino y periodo con volumen (los que el balance abre): el volumen que le colocó el balance —**contra la cuenta a mano**—, a ≤ 0,1 %
        y ≤ su capacidad, en la rejilla del proyecto (la forma de la rejilla, float64) con ``NaN`` fuera de la ventana del destino y finita dentro; el que no tiene nada colocado, sin superficie."""
        wanted = self.hand_cumulative()
        done = {(row.dump, row.period) for row in self.outcome.rows if row.done}
        self.assertEqual(done, {key for key, volume in wanted.items() if volume > 0.0})
        self.assertGreaterEqual(len(done), 6)
        for (code, period), volume in wanted.items():
            with self.subTest(dump=code, period=period):
                self.assertAlmostEqual(self.outcome.row(code, period).volume_m3, volume, delta=1e-6 * max(volume, 1.0))
                if volume <= 0.0:
                    continue
                state = read_state(self.project, f"des_dst_{code.lower().replace('-', '_')}_{period}", self.v1.uid)
                self.assertEqual((state.shape, state.dtype), (self.prepared.job.grid.shape, np.float64))
                support = self.support_of(self.prepared, code, period)
                inside = np.isfinite(state)
                self.assertTrue(inside.any() and not inside.all(), "con NaN fuera de la ventana")
                found = float(np.nansum(state - support)) * self.prepared.job.grid.cell_area
                self.assertLessEqual(abs(found - volume), TOLERANCE * volume)
                capacity = self.hand_capacity(code, period)
                self.assertLessEqual(found, capacity * (1.0 + TOLERANCE))

    def hand_capacity(self, code: str, period: str) -> float:
        """La capacidad del destino en el periodo, de su curva: la suya; la de un hueco, la de su último periodo con apoyo hasta él."""
        capacity = self.capacity[code]
        if not isinstance(capacity, dict):
            return float(capacity)
        return float(capacity[[item for item in capacity if PERIODS.index(item) <= PERIODS.index(period)][-1]])

    def test_b_each_state_is_registered_with_its_role_its_name_the_table_and_the_figures_of_its_scope(self) -> None:
        """RF-031-17, RF-031-19: cada rejilla con papel ``dump_stage`` y el nombre ``des_dst_<DMP>_<p>``, **la tabla** ``des_dsr_<nombre>`` con una fila por estado, y las cuatro cifras de cada estado con
        el ámbito ``{dump, period}``; la operación consume la tabla del balance **por su papel** (``balance``) y, de cada destino, sus capas, apoyos y parámetros; sus ajustes, sin rutas."""
        uid = self.current_stage()
        done = sorted((row.dump, row.period) for row in self.outcome.rows if row.done)
        names = [f"des_dst_{code.lower().replace('-', '_')}_{period}" for code, period in sorted(done)]
        self.assertEqual(sorted(name for name, _sha in self.stage_grids(uid)), sorted(names))
        rows = self.stage_rows(uid)
        self.assertEqual(sorted((row["dump"], row["period"]) for row in rows if not row["finding"]), sorted((row.dump, row.period) for row in self.outcome.rows))
        self.assertIn((self.balance_name, "balance"), self.inputs(uid))
        keys = {key for (key,) in self.query("SELECT key FROM gb_operation_param WHERE operation_uid = ?", uid)}
        self.assertTrue({"des.dump.dmp_001.spill_m", "des.dump.dmp_002.spill_m", "des.dump.dmp_003.spill_m"} <= keys)
        figures = self.query("SELECT key, scope FROM gb_figure WHERE operation_uid = ?", uid)
        self.assertEqual(len(figures), 4 * len(done))
        self.assertEqual({json.dumps(json.loads(scope), sort_keys=True) for _key, scope in figures}, {json.dumps({"dump": code, "period": period}, sort_keys=True) for code, period in done})
        settings = json.loads(str(self.query("SELECT settings FROM gb_operation WHERE uid = ?", uid)[0][0]))
        self.assertEqual((settings["name"], settings["balance"], [item["code"] for item in settings["dumps"]]), (STAGE, self.balance_name, list(DUMPS)))
        self.assertNotIn(str(self.root), json.dumps(settings))

    def test_c_asking_for_the_states_changes_no_input(self) -> None:
        """Principio 7, RF-031-17: pedir los estados no modifica ningún dato vigente de los destinos, del balance ni de las cubicaciones (hash), ni las operaciones que los hicieron, y no declara nada (D-4)."""
        self.assertEqual(self.untouched(), self.before)
        self.assertFalse(self.query("SELECT 1 FROM gb_operation_io WHERE operation_uid = ? AND role IN ('supported_on', 'support_footprint')", self.current_stage()))

    def test_d_recomputing_without_changing_anything_gives_the_same_bits_and_the_balance_is_not_stale(self) -> None:
        """RF-008-26, RF-015-16: «Recalcular» los estados sin cambiar nada es una operación nueva que sustituye a la anterior con **los mismos datos bit a bit** y las mismas cifras, y no deja obsoleto nada."""
        old = self.current_stage()
        before = (self.stage_grids(old), self.stage_rows(old), sorted(self.query("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", old)))
        self.clock.advance(minutes=1)
        handle, work = store.recompute_run(self.request_for(old))
        finish_steps(work)
        new = str(handle.uid)
        self.assertEqual(self.supersedes(new), [(old, "done")])
        self.assertEqual(self.current_stage(), new)
        self.assertEqual([sha for _name, sha in self.stage_grids(new)], [sha for _name, sha in before[0]])
        self.assertEqual(self.stage_rows(new), before[1])
        self.assertEqual(sorted(self.query("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", new)), before[2])
        self.assertEqual((self.graph_stale(), self.recompute_plan()), ([], []))
        self.assertEqual(self.untouched(), self.before)

    def graph_stale(self) -> list[str]:
        return [uid for (uid,) in self.query("SELECT uid FROM gb_operation WHERE status = 'done' AND superseded_by IS NULL") if self.stale_causes(uid)]

    def test_e_a_k_leaves_the_balance_and_its_states_stale_and_not_the_dumps_and_the_balance_is_remade_first(self) -> None:
        """RF-031-13, RF-008-26, RF-015-16, H-19: cambiar un K deja obsoleto el balance **y con él el estado** (lo consume por su papel) y **no la operación de ningún destino**; «Recalcular lo obsoleto»
        rehace **el balance primero** y el estado después, con lo que da el balance de hoy; la curva de cada destino no cambia de contenido."""
        stage_before, balance_before = self.current_stage(), self.current_balance()
        dumps = self.dump_operations()
        curves = {name: self.record(name, self.v1).content_sha256 for name in ("des_dcc_dmp_001", "des_dcc_dmp_002", "des_dcc_dmp_003")}
        self.change_k("u2", 1.36, reason="Se ajusta el K de la unidad 2")
        self.swell["u2"] = 1.36
        self.assertEqual(self.stale_causes(balance_before), {("parameter_changed", mbr.params_module.swell_key("u2"))})
        self.assertTrue(self.stale_causes(stage_before), "el estado lee el balance: queda obsoleto con él")
        for uid, _status, _superseded in dumps:
            self.assertEqual(self.stale_causes(uid), set(), "ninguna operación de un destino lee un K")
        self.assertEqual(self.recompute_plan(), [(provenance.BALANCE,), (design_provenance.DUMP_STAGE,)])
        self.clock.advance(minutes=1)
        made = self.recompute_all()
        kinds = [str(self.query("SELECT op_type FROM gb_operation WHERE uid = ?", uid)[0][0]) for uid in made]
        self.assertEqual(kinds, [provenance.BALANCE, design_provenance.DUMP_STAGE], "el balance primero")
        self.assertEqual((self.supersedes(made[0]), self.supersedes(made[1])), ([(balance_before, "done")], [(stage_before, "done")]))
        self.assertEqual((self.graph_stale(), self.recompute_plan()), ([], []))
        self.assertEqual(self.dump_operations(), dumps, "la operación de ningún destino cambia")
        self.assertEqual({name: self.record(name, self.v1).content_sha256 for name in curves}, curves)
        wanted = self.hand_cumulative()
        found = {(row["dump"], row["period"]): row["volume_m3"] for row in self.stage_rows(made[1]) if not row["finding"]}
        for key, volume in wanted.items():
            self.assertAlmostEqual(found[key], volume, delta=1e-6 * max(volume, 1.0))

    def test_f_a_cubication_moves_the_states_and_the_new_ones_follow_the_new_balance(self) -> None:
        """RF-031-13, RF-031-17: otra cubicación de ``feb`` (menos estéril) deja obsoleto el balance y el estado; recalcular da los volúmenes del balance de hoy **contra la cuenta a mano** y cambia el
        estado de ``feb`` (otra rejilla)."""
        old = self.current_stage()
        before = dict(self.stage_grids(old))
        self.rewrite_cubication("feb", {"u1": 20000.0, "u2": 0.0}, recompute=False)
        self.assertTrue(self.stale_causes(old))
        self.clock.advance(minutes=1)
        made = self.recompute_all()
        self.assertEqual(len(made), 2)
        new = self.current_stage()
        wanted = self.hand_cumulative()
        found = {(row["dump"], row["period"]): row["volume_m3"] for row in self.stage_rows(new) if not row["finding"]}
        for key, volume in wanted.items():
            self.assertAlmostEqual(found[key], volume, delta=1e-6 * max(volume, 1.0))
        after = dict(self.stage_grids(new))
        self.assertNotEqual(after["des_dst_dmp_001_feb"], before["des_dst_dmp_001_feb"], "otro volumen acumulado, otra rejilla")
        self.assertEqual((self.graph_stale(), self.recompute_plan()), ([], []))

    def test_g_a_changed_dump_remakes_the_dump_the_balance_and_the_states_in_that_order(self) -> None:
        """RF-031-13, RF-008-26: cambiar el derrame del segundo destino deja obsoletos él, el balance (su curva) y el estado (sus parámetros y el balance); se rehacen **en ese orden**, una vez cada uno,
        con la curva nueva, y el estado vuelve a dar los volúmenes del balance de hoy."""
        old = self.current_stage()
        self.change_dump(SECOND, "spill_m", 4.0)
        self.assertTrue(self.stale_causes(old))
        self.clock.advance(minutes=1)
        made = self.recompute_all()
        kinds = [str(self.query("SELECT op_type FROM gb_operation WHERE uid = ?", uid)[0][0]) for uid in made]
        self.assertEqual(kinds, [design_provenance.DUMP, provenance.BALANCE, design_provenance.DUMP_STAGE])
        self.assertEqual((self.graph_stale(), self.recompute_plan()), ([], []))
        self.assertEqual(self.supersedes(made[2]), [(old, "done")])
        rows = {(row["dump"], row["period"]): row for row in self.stage_rows(self.current_stage()) if not row["finding"]}
        table = self.rows_of(self.current_balance())
        for (code, period), row in rows.items():
            placed = [item.value for item in table if (item.period, item.cumulative, item.dump, item.quantity) == (period, False, code, "cumulative_m3")]
            self.assertEqual([row["volume_m3"]], placed, "el estado lee el balance vigente")


class PrepareTest(StageCase):
    """RF-031-17, RF-031-23: preparar no escribe nada y rechaza con su causa; cerrar los pasos a mitad no deja nada."""

    def test_a_preparing_writes_nothing_and_arms_the_job_from_the_balance_and_the_dumps(self) -> None:
        """RF-031-17, P-2: preparar lee el balance (por el nombre de sus columnas) y los destinos **como los prepararía su recálculo** y no escribe nada (contador de cambios, operaciones, datos, parámetros y ficheros)."""
        before = (self.state(), self.disk())
        found = self.prepared_stage()
        self.assertEqual((self.state(), self.disk()), before)
        self.assertEqual([item.code for item in found.job.dumps], list(DUMPS))
        self.assertEqual(found.periods, PERIODS)
        self.assertEqual(len(found.job.rows), sum(len(PERIODS) - OPEN_FROM[code] for code in DUMPS))
        uses = [(use.item, use.role) for use in found.start.inputs]
        self.assertEqual(uses[0], (self.balance_name, "balance"))
        self.assertEqual(len(uses), len(set(uses)))
        self.assertEqual(found.job.excavations, ())

    def test_b_it_refuses_with_its_cause_and_writes_nothing(self) -> None:
        """RF-031-17: un balance que no existe, un destino o un periodo pedidos que el balance no da, y un destino que no está, se rechazan con su causa en los dos idiomas y sin escribir nada."""
        cases = (("el balance que no existe", self.asked(balance="res_bal_no_existe"), "des.dump_stage_balance_missing"),
                 ("un periodo que no es del balance", self.asked(periods=("dic",)), "des.dump_stage_balance_missing"),
                 ("un destino que el balance no da", self.asked(dumps=("DMP-009",)), "des.dump_stage_balance_missing"))
        for what, asked, code in cases:
            with self.subTest(what):
                before = (self.state(), self.disk())
                with self.assertRaises(messages.DesignError) as caught:
                    self.prepared_stage(asked)
                self.assertEqual(caught.exception.code, code)
                for language in ("es", "en"):
                    self.assertNotIn("{", caught.exception.text_in(language))
                self.assertEqual((self.state(), self.disk()), before)

    def test_c_a_request_for_some_dumps_and_periods_gives_only_those(self) -> None:
        """RF-031-17: pedir un destino y un periodo da solo ese estado (y su fila); lo demás del balance no entra."""
        _prepared, outcome, _stored = self.make_stage(self.asked(dumps=(FIRST,), periods=("ene",)))
        self.assertEqual([(row.dump, row.period) for row in outcome.rows], [(FIRST, "ene")])
        self.assertEqual(len(self.stage_grids(self.current_stage())), 1)

    def test_d_a_name_already_used_is_refused_before_anything_is_written(self) -> None:
        """RF-013-17: otro estado con el mismo nombre se rechaza al crear el escritor (``des.operation_name_repeated``), sin dejar nada."""
        before = (self.state(), self.disk())
        with self.assertRaises(messages.DesignError) as caught:
            dump_stage_store.stage_writer(self.project, self.prepared_stage())
        self.assertEqual(caught.exception.code, "des.operation_name_repeated")
        self.assertEqual((self.state(), self.disk()), before)

    def test_e_closing_the_steps_halfway_leaves_nothing(self) -> None:
        """RF-031-23, RF-015-29: cerrar el cálculo a mitad (con la primera rejilla ya en su temporal) o el «Crear» antes de registrar no deja ni la operación, ni un dato, ni un fichero."""
        self.make_stage(self.asked(name="Estado de la prueba de cancelar", dumps=(FIRST,), periods=("feb",)))
        before = (self.state(), self.disk())
        self.clock.advance(minutes=1)
        prepared = self.prepared_stage(self.asked(name="Otro estado", dumps=(SECOND,), periods=("ene", "mar")))
        with dump_stage_store.stage_writer(self.project, prepared) as writer:
            work = dump_stage_store.calculate_stage_steps(self.project, writer, prepared, budget_s=0.0)
            for _ in range(500):
                next(work)
                if self.disk() != before[1]:
                    break
            self.assertNotEqual(self.disk(), before[1], "la primera rejilla ya está en su temporal")
            work.close()
        self.assertEqual((self.state(), self.disk()), before, "nada queda de un cálculo cancelado")
        with dump_stage_store.stage_writer(self.project, prepared) as writer:
            outcome = finish_steps(dump_stage_store.calculate_stage_steps(self.project, writer, prepared))
            self.assertTrue(outcome.grids and all(item.path.exists() for item in outcome.grids), "calcular deja las rejillas en su temporal")
            work = dump_stage_store.create_stage_steps(self.project, writer, prepared, outcome, budget_s=0.0)
            next(work)
            work.close()
        self.assertEqual((self.state(), self.disk()), before, "tampoco queda nada de un «Crear» cancelado")


class StageReproduceTest(StageCase):
    """RF-009-11, RF-031-17: los destinos, el balance y los estados de V01 congelados en ``V01.r1`` y reproducidos **sin proyecto**."""

    revision: ClassVar[str]
    stage_uid: ClassVar[str]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.helper.make_stage()
        cls.stage_uid = cls.helper.current_stage()
        cls.clock.advance(minutes=1)
        cls.revision = str(finish_steps(freeze.freeze_steps(cls.project, cls.v1.uid, reason="Entrega de los estados")).frozen.uid)
        cls.clock.advance(minutes=1)

    def test_a_reproducing_the_frozen_revision_gives_the_same_grids_the_same_table_and_the_same_figures_without_writing(self) -> None:
        """RF-009-11, RF-031-17: reproducir ``V01.r1`` —sin proyecto, desde la tabla del balance, las capas, las superficies, las máscaras y los parámetros congelados— da de cada estado **el mismo hash** de su
        rejilla y de la tabla y las mismas cifras, sin escribir nada (ni ficheros ni el contador de cambios)."""
        before = (files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root))
        report = finish_steps(reproduce_mod.reproduce_steps(self.project, self.revision))
        self.assertEqual((files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root)), before, "reproducir no escribe en el proyecto")
        mine = [check for check in report.outputs if check.operation_uid == self.stage_uid]
        grids = len(self.stage_grids(self.stage_uid))
        self.assertEqual([check.role for check in mine], ["dump_stage"] * grids + ["dump_stage_table"])
        self.assertTrue(all(check.same for check in mine), [check for check in mine if not check.same])
        found = [check for check in report.figures if check.operation_uid == self.stage_uid]
        self.assertEqual(len(found), len(self.query("SELECT key FROM gb_figure WHERE operation_uid = ?", self.stage_uid)))
        self.assertTrue(found and all(check.same for check in found), [check for check in found if not check.same])
        self.assertNotIn(self.stage_uid, [note.operation_uid for note in report.not_reproducible])


if __name__ == "__main__":
    unittest.main()
