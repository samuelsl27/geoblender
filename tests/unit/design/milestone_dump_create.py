# SPDX-License-Identifier: GPL-3.0-or-later
"""«Crear» el destino del estéril con el proyecto: la operación, los datos, la superficie, la huella, las cifras, «se apoya en» y la capa de entidades (spec 031, T19; HU-031-1; RF-031-01, 06, 18, 19 y 20;
RF-015-01, 02, 04, 15 y 25; plan 031 §5.2.3 y §5.3.2; P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

Sobre el proyecto de las cortas (rejilla de 2 m, terreno llano de ``pit_data.TOP_Z_M``, las máscaras de V01 y los perfiles de banco de la 013), con las capas de perímetros de ``milestone_dump_steps``; las filas
puras (huella, curva, hallazgos, informe, ajustes y parámetros) están en ``test_dump_create``:

- **El primer destino** (:class:`CreateDumpTest`): «Crear» deja **una** operación ``des.dump`` hecha en V01 con sus cinco datos y su papel (la superficie, la huella y el informe **por el nombre** de la
  persona; la curva y los hallazgos **por el código** ``DMP-001``), la superficie entera igual al apoyo fuera de lo que mueve, las cifras CALCULADO con el ámbito ``{"dump": código}``, los parámetros con su
  origen, una sola transacción, ninguna entrada modificada y **ninguna restricción declarada** (D-4).
- **La cadena** (:class:`ChainTest`): de cada superficie parte una entidad; el siguiente destino parte de la superficie del anterior.
- **«Se apoya en»** (:class:`SupportsTest`, RF-015-15): un destino sobre una plataforma la anota como entrada (``supported_on``) con lo apoyado, y el marco lista el destino entre lo que se le apoya.
- **La capa de entidades** (:class:`LayerTest`, RF-031-20): ``des_enl_<vNN>`` enseña el destino con su tipo, su prioridad y su capacidad, al día.
- **Un tope superado** (:class:`CapsTest`, RF-031-06) y **un relleno de hueco** (:class:`HoleTest`, RF-031-18) y **lo no creado** (:class:`NothingLeftTest`, RF-015-29).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import numpy as np

from tests.support import pit_data as pd
from tests.support import stockpile_data as sdata
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.support.versions_fixtures import change_counter
from tests.unit.design import test_platform_operation as pop
from tests.unit.design.milestone_dump_steps import CODE, DUMPS, FLAT, GRID, KEY, LOW, USER, DumpPrepareCase, request

core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
dump_store = import_geoblender("design.dump_store")
entities = import_geoblender("design.entities")
entity_layer = import_geoblender("design.entity_layer")
entity_store = import_geoblender("design.entity_store")
messages = import_geoblender("design.messages")
model = import_geoblender("design.model")
provenance = import_geoblender("design.provenance")
steps = import_geoblender("design.steps")
store = import_geoblender("design.store")
surfaces = import_geoblender("design.surfaces")

DesignError = messages.DesignError
State = entities.EntityState
NAME = "Escombrera norte"
FAMILIES = (provenance.ENTITY_SURFACE_GRID, provenance.ENTITY_TABLE, provenance.DUMP_CAPACITY_TABLE, provenance.DUMP_FINDINGS_TABLE, provenance.ENTITY_REPORT_TABLE)
ROLES = ("entity_surface", "entity", "dump_capacity", "dump_findings", "entity_report")
LAYER_TABLE = "des_enl_v01"
PLATFORM, PLATFORM_LAYER = "Plataforma bajo la escombrera", "gis_fea_dump_plataformas"


class CreateCase(DumpPrepareCase):
    """Lo de ``DumpPrepareCase`` con los tipos de las entidades (la plataforma, la capa de entidades) y las cifras del destino registrados."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(registered(*pop.real_definitions(), *provenance.DUMP_FIGURES))

    def make(self, asked: Any, **options: Any) -> tuple[Any, Any, Any]:
        """Prepara, calcula y **crea** ``asked`` en V01: ``(lo preparado, el cálculo, lo guardado)``."""
        prepared = DumpPrepareCase.prepare(self, asked, **options)  # ``self`` es la clase en los ``setUpClass``
        outcome = dump_store.compute(prepared.job)
        self.clock.advance(minutes=1)
        with store.DesignWriter(self.project, provenance.DUMP, asked.name, version=self.v1.uid) as writer:
            stored = dump_store.create_dump(self.project, writer, prepared, outcome, decided_by=USER)
        return prepared, outcome, stored

    def uid(self, stored: Any) -> str:
        return str(stored.handle.uid)

    def outputs(self, uid: str) -> list[tuple[str, str, str]]:
        """Lo que escribió la operación ``uid``: ``(nombre, ubicación, papel)`` de cada dato, en su orden."""
        return [tuple(row) for row in self.query(
            "SELECT d.name, d.locator, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
            "WHERE io.operation_uid = ? AND io.direction = 'out' AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]

    def inputs(self, uid: str) -> list[tuple[str, str]]:
        return [(name, role) for name, role in self.query(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in' "
            "AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]

    def table(self, name: str, family: str) -> list[tuple[Any, ...]]:
        names = [column.name for column in store.columns_of(provenance.DUMP, family)]
        return [tuple(row) for row in self.query(f'SELECT {", ".join(names)} FROM "{provenance.dataset_locator(family, name, "V01")}" ORDER BY fid')]

    def figures_of(self, uid: str) -> list[tuple[str, float, dict[str, Any]]]:
        return [(key, value, json.loads(scope)) for key, scope, value in self.query("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ? ORDER BY fid", uid)]

    def hashes(self, *names: str) -> dict[str, tuple[str, ...]]:
        with self.project.read() as conn:
            return {name: tuple(conn.execute("SELECT content_sha256, status FROM gb_dataset WHERE name = ? AND status = 'current'", (name,)).fetchone()) for name in names}

    def surface(self, name: str) -> np.ndarray:
        work = surfaces.read_surface_steps(self.project, provenance.dataset_name(provenance.ENTITY_SURFACE_GRID, name), version_uid=self.v1.uid)
        while True:
            try:
                next(work)
            except StopIteration as done:
                return np.asarray(done.value.values)

    def layer_rows(self) -> dict[str, Any]:
        self.clock.advance(minutes=1)
        for _step in entity_store.entity_layer_steps(self.project, self.v1.uid):
            pass
        with self.project.read() as conn:
            return {item.code: item for item in entity_layer.read_entity_layer(conn, LAYER_TABLE)}


class CreateDumpTest(CreateCase):
    """RF-031-01, RF-015-01, RF-015-02, D-4: el primer destino, creado una vez en V01. **En orden** (``test_a`` a ``test_g``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.clock.advance(minutes=1)
        cls.inputs_before = cls.hashes(cls, FLAT, DUMPS)
        cls.counter_before = change_counter(cls.root)
        cls.prepared, cls.outcome, cls.stored = cls.make(cls, request())
        cls.counter_after = change_counter(cls.root)

    def test_a_one_done_operation_with_the_five_data_of_a_dump(self) -> None:
        """RF-031-01, RF-015-02: «Crear» deja **una** operación ``des.dump`` hecha en V01 con los cinco datos de su tipo y el papel con que los leen los demás: la superficie, la huella y el informe se llaman
        por el nombre de la persona y **la curva y los hallazgos, por el código** ``DMP-001`` (T18, hallazgo 1)."""
        found = self.outputs(self.uid(self.stored))
        wanted = [provenance.dataset_name(family, CODE if family in (provenance.DUMP_CAPACITY_TABLE, provenance.DUMP_FINDINGS_TABLE) else NAME) for family in FAMILIES]
        self.assertEqual([row[0] for row in found], wanted)
        self.assertEqual([row[2] for row in found], list(ROLES))
        self.assertEqual(found[2][0], "des_dcc_dmp_001")
        self.assertEqual(found[3][1], "des_dfn_dmp_001_v01")
        self.assertTrue((self.root / found[0][1]).is_file())
        self.assertEqual(self.query("SELECT op_type, scope, status FROM gb_operation WHERE uid = ?", self.uid(self.stored)), [(provenance.DUMP, "version", "done")])
        self.assertEqual(len(self.stored.records), 5)

    def test_b_the_data_are_what_was_computed(self) -> None:
        """RF-031-01, RF-031-04, RF-031-08: la superficie guardada es **la entera** (el apoyo con la ventana de trabajo sustituida por el resultado, bit a bit); la huella, la curva, los hallazgos y el
        informe son lo que dicen las funciones puras."""
        job, outcome = self.prepared.job, self.outcome
        np.testing.assert_array_equal(self.surface(NAME), dump_store.whole_surface(job, outcome))
        outside = np.ones(job.grid.shape, dtype=bool)
        outside[outcome.window] = False
        np.testing.assert_array_equal(self.surface(NAME)[outside], job.support[outside])
        (row,) = self.table(NAME, provenance.ENTITY_TABLE)
        self.assertEqual(row, dump_store.dump_entity_rows(job, outcome, layer=DUMPS, start_surface=self.prepared.start_surface, support_surface=None, sources_sha256=self.prepared.sources_sha256)[0])
        self.assertEqual((row[0], row[2], row[5], row[8]), (CODE, "dump", DUMPS, "exterior"))
        self.assertEqual(self.table(CODE, provenance.DUMP_CAPACITY_TABLE), dump_store.dump_capacity_rows(outcome))
        self.assertEqual(self.table(CODE, provenance.DUMP_FINDINGS_TABLE), dump_store.dump_finding_rows(outcome))
        self.assertEqual(self.table(NAME, provenance.ENTITY_REPORT_TABLE), dump_store.dump_report_rows(outcome))
        self.assertGreaterEqual(len(outcome.curve), 2)

    def test_c_the_figures_are_registered_with_the_scope_of_the_dump(self) -> None:
        """RF-031-19: las cifras CALCULADO quedan registradas con el ámbito ``{"dump": código}`` y el valor del cálculo, y ninguna más (no hay nada apoyado)."""
        by_key = {key: (value, scope) for key, value, scope in self.figures_of(self.uid(self.stored))}
        self.assertTrue(self.outcome.figures)
        for figure in self.outcome.figures:
            self.assertEqual(by_key[figure.key], (figure.value, {"dump": CODE}), figure.key)
        self.assertEqual(sorted(set(by_key) - {figure.key for figure in self.outcome.figures}), [])
        self.assertIn("des.dump_volume_m3", by_key)
        self.assertEqual(by_key["des.dump_capacity_m3"][0], self.outcome.capacity_m3)

    def test_d_the_parameters_are_written_with_their_origin_and_the_state_is_current(self) -> None:
        """RF-015-01, RF-015-08, RF-015-25: los parámetros de ``DMP-001`` quedan como filas **de la versión** con su origen y el decisor de quien creó; la entidad es un destino ``al día``."""
        parameters = core_params.ParameterStore(self.project)
        for row in self.prepared.rows:
            record = parameters.get(row.key, version=self.v1.uid)
            self.assertIsNotNone(record, row.key)
            self.assertEqual((record.value, record.decided_by), (row.value, USER), row.key)
        entry = entities.registry(self.project, self.v1.uid).get(CODE)
        self.assertEqual((entry.record.kind, entry.record.state, entry.record.name), (entities.EntityKind.DUMP, State.CURRENT, NAME))
        self.assertEqual(str(entry.operation_uid), self.uid(self.stored))

    def test_e_one_transaction_and_the_inputs_are_not_modified(self) -> None:
        """RF-015-29, RF-031-23, principio 7: «Crear» registra **una** operación en una transacción; la capa de perímetros y la superficie de apoyo no se modifican (su hash y su estado, los de antes)."""
        self.assertEqual(self.counter_after - self.counter_before, 1)
        self.assertEqual(self.hashes(FLAT, DUMPS), self.inputs_before)
        self.assertFalse({row[0] for row in self.outputs(self.uid(self.stored))} & set(self.inputs_before))

    def test_f_the_inputs_are_the_layer_the_start_and_the_masks(self) -> None:
        """RF-031-01, RF-015-06: las entradas son la capa de perímetros (``entity_layer``), la superficie de partida (``surface``) y las máscaras de V01."""
        found = self.inputs(self.uid(self.stored))
        self.assertEqual(found[:2], [(DUMPS, "entity_layer"), (FLAT, "surface")])
        self.assertLessEqual({str(use.role) for use in self.masks_v1.uses()}, {role for _name, role in found})

    def test_g_the_dump_declares_nothing(self) -> None:
        """RF-031-01, D-4, RF-015-12: el destino **no declara restricción alguna**: ninguna operación ``des.declare_constraints`` ni tabla de declaradas, y los ajustes no llevan ``protect``."""
        self.assertEqual(self.query("SELECT count(*) FROM gb_operation WHERE op_type = ?", provenance.DECLARE_CONSTRAINTS), [(0,)])
        self.assertEqual(self.query("SELECT count(*) FROM gb_dataset WHERE name = ?", provenance.dataset_name(provenance.DECLARED_TABLE)), [(0,)])
        ((settings,),) = self.query("SELECT settings FROM gb_operation WHERE uid = ?", self.uid(self.stored))
        self.assertEqual(json.loads(settings), {"name": NAME, "code": CODE, "fields": {"name_field": None, "group": NAME}})


class ChainTest(CreateCase):
    """RF-015-04: de cada superficie parte una entidad y el siguiente destino parte de la superficie del anterior. **En orden** (``test_a`` y ``test_b``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.first = cls.make(cls, request())

    def test_a_a_second_dump_cannot_start_from_the_same_surface(self) -> None:
        error = self.refused(request("Escombrera sur", priority=2), "des.entity_start_taken")
        self.assertEqual((error.field, error.value, error.values["other"]), ("des.dump.dmp_002.start", FLAT, NAME))

    def test_b_the_next_dump_starts_from_the_surface_of_the_first_one(self) -> None:
        """RF-015-04: ``entity:DMP-001`` ya es una superficie que leer (``des_psf_``): la partida del siguiente es **la superficie entera** del primero, bit a bit, y se crea como ``DMP-002``."""
        prepared, _outcome, stored = self.make(request("Escombrera sur", start="entity:DMP-001", priority=2))
        self.assertEqual(prepared.code, "DMP-002")
        np.testing.assert_array_equal(prepared.job.support, dump_store.whole_surface(self.first[0].job, self.first[1]))
        self.assertIn((provenance.dataset_name(provenance.ENTITY_SURFACE_GRID, NAME), "surface"), self.inputs(self.uid(stored)))
        registry = entities.registry(self.project, self.v1.uid)
        self.assertEqual({entry.record.code: entry.record.state for entry in registry}, {CODE: State.CURRENT, "DMP-002": State.CURRENT})
        self.assertEqual([item.code for item in entities.chain_of(registry.records, CODE)], [CODE, "DMP-002"])


class SupportsTest(CreateCase):
    """RF-015-15: un destino sobre una plataforma se apoya en ella; el marco lo anota. **En orden** (``test_a`` y ``test_b``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        line = ((pd.absolute([(160.0, 200.0), (240.0, 200.0)], GRID),),)
        sdata.write_layer(cls.project, cls.clock, sdata.FieldsLayer(PLATFORM_LAYER, "line", (line,), (PLATFORM,), {"ancho": (10.0,), "cota_inicial": (pd.TOP_Z_M + 1.0,), "pendiente": (0.0,)}))
        cls.clock.advance(minutes=1)
        fields = model.PlatformFields(layer=PLATFORM_LAYER, start_level_field="cota_inicial", gradient_field="pendiente", width_field="ancho")
        asked = model.PlatformRequest(PLATFORM, fields, PLATFORM, FLAT, mode="cut_fill", edge_angle_deg=35.0, reach_m=10.0)
        cls.platform = pop.finish(steps.platform_run(cls.project, asked, masks=cls.masks_v1, version=cls.v1.uid)).create(decided_by=USER)
        cls.clock.advance(minutes=1)
        cls.prepared, cls.outcome, cls.stored = cls.make(cls, request("Escombrera sobre la plataforma", group=NAME, start="entity:PLT-001"))

    def test_a_the_dump_notes_the_platform_as_what_it_rests_on(self) -> None:
        """RF-015-15: la operación del destino consume la superficie de la plataforma con el papel ``supported_on`` (y su huella con ``support_footprint``) y registra ``des.supported_m3``."""
        found = self.inputs(self.uid(self.stored))
        platform_surface = provenance.dataset_name(provenance.ENTITY_SURFACE_GRID, PLATFORM)
        self.assertIn((platform_surface, provenance.SUPPORTED_ON_ROLE), found)
        supported = [(scope, value) for key, value, scope in self.figures_of(self.uid(self.stored)) if key == provenance.SUPPORTED_M3]
        self.assertEqual(len(supported), 1)
        self.assertGreater(supported[0][1], 0.0)
        self.assertEqual(supported[0][0]["entity"], "PLT-001")

    def test_b_the_frame_lists_the_dump_among_what_rests_on_the_platform(self) -> None:
        rests = entities.dependencies_of(self.project, self.v1.uid, "DMP-001")
        self.assertIn(("PLT-001", provenance.SUPPORTED_ON_ROLE), [(item.entity, role) for item in rests for role in item.roles])
        found = entities.dependents(self.project, self.v1.uid, "PLT-001")
        self.assertEqual([(item.name, item.op_type) for item in found], [("Escombrera sobre la plataforma", provenance.DUMP)])
        self.assertGreater(found[0].volume_m3, 0.0)
        self.assertEqual(found[0].state, State.CURRENT)


class LayerTest(CreateCase):
    """RF-031-20, RF-015-27: la capa de entidades enseña el destino con su tipo, su prioridad y su capacidad. **En orden** (``test_a`` y ``test_b``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.prepared, cls.outcome, cls.stored = cls.make(cls, request(priority=3))
        cls.rows = cls.layer_rows(cls)

    def test_a_the_row_has_the_type_the_priority_the_capacity_and_the_figures_of_the_type(self) -> None:
        row = self.rows[CODE]
        self.assertEqual((row.kind, row.state, row.name, row.priority), (entities.EntityKind.DUMP, State.CURRENT, NAME, 3))
        self.assertEqual(row.capacity_m3, self.outcome.capacity_m3)
        figures = {figure.key: figure.value for figure in self.outcome.figures}
        self.assertEqual((row.area_m2, row.volume_m3, row.thickness_max_m), (figures["des.dump_area_m2"], figures["des.dump_volume_m3"], figures["des.dump_height_max_m"]))
        self.assertEqual((row.cut_m3, row.fill_m3, row.cutoff_m3), (None, None, None))
        self.assertTrue(row.chain.endswith(NAME))
        self.assertTrue(len(row.parts) >= 1)

    def test_b_the_layer_is_up_to_date_after_creating(self) -> None:
        with self.project.read() as conn:
            self.assertFalse(entity_store.layer_pending(self.project, conn, self.v1.uid))
        (kind,) = {str(item) for item in self.query(f'SELECT DISTINCT kind FROM "{LAYER_TABLE}"')[0]}
        self.assertEqual(kind, "dump")


class CapsTest(CreateCase):
    """RF-031-06: un tope superado no se crea sin la confirmación de una persona; con ella, queda en los ajustes con su motivo, quién y cuándo."""

    def test_a_without_the_confirmation_nothing_is_written_and_with_it_the_settings_say_who_and_why(self) -> None:
        asked = request(max_area_m2=1000.0)
        prepared = self.prepare(asked)
        outcome = dump_store.compute(prepared.job)
        before = self.state()
        with store.DesignWriter(self.project, provenance.DUMP, asked.name, version=self.v1.uid) as writer, self.assertRaises(ValueError) as caught:
            dump_store.create_dump(self.project, writer, prepared, outcome, decided_by=USER)
        self.assertIn("des.dump_cap_area", str(caught.exception))
        self.assertEqual(self.state(), before, "un tope sin confirmar no deja nada")
        confirmations = dump_store.confirm_caps(dump_store.pending_confirmations(outcome, prepared.job), decided_by=USER, reason="El perímetro es el del proyecto", decided_on="2026-11-29T10:00:00Z")
        confirmed = self.prepare(asked, confirmations=confirmations)
        self.clock.advance(minutes=1)
        with store.DesignWriter(self.project, provenance.DUMP, asked.name, version=self.v1.uid) as writer:
            stored = dump_store.create_dump(self.project, writer, confirmed, dump_store.compute(confirmed.job), decided_by=USER)
        ((settings,),) = self.query("SELECT settings FROM gb_operation WHERE uid = ?", self.uid(stored))
        self.assertEqual(dump_store.confirmed_in(json.loads(settings)), confirmations)
        self.assertEqual([item.decided_by for item in dump_store.confirmed_in(json.loads(settings))], [USER])


class HoleTest(CreateCase):
    """RF-031-18, RF-015-08: un relleno de hueco guarda el apoyo de cada periodo como parámetro de la entidad y la capacidad por periodo."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.prepared, cls.outcome, cls.stored = cls.make(cls, request("Relleno del hueco", group=NAME, kind="hole", max_crown_m=161.5, period_supports=(("p1", FLAT), ("p2", LOW))))

    def test_a_the_support_of_each_period_is_a_parameter_of_the_version(self) -> None:
        parameters = core_params.ParameterStore(self.project)
        for key, _period, name in self.prepared.period_rows:
            record = parameters.get(key, version=self.v1.uid)
            self.assertIsNotNone(record, key)
            self.assertEqual((record.value, record.decided_by), (name, USER))
        self.assertEqual([key for key, _p, _n in self.prepared.period_rows], [KEY + "support.p1", KEY + "support.p2"])

    def test_b_the_curve_carries_the_period_and_the_capacity_is_one_figure_per_period(self) -> None:
        rows = self.table(CODE, provenance.DUMP_CAPACITY_TABLE)
        self.assertEqual({row[5] for row in rows}, {"p1", "p2"})
        capacity = [(scope, value) for key, value, scope in self.figures_of(self.uid(self.stored)) if key == "des.dump_capacity_m3"]
        self.assertEqual([scope for scope, _value in capacity], [{"dump": CODE, "period": "p1"}, {"dump": CODE, "period": "p2"}])
        report = [row for row in self.table("Relleno del hueco", provenance.ENTITY_REPORT_TABLE) if row[0] == "capacity_m3"]
        self.assertEqual([row[3] for row in report], ["p1", "p2"])
        (entity,) = self.table("Relleno del hueco", provenance.ENTITY_TABLE)
        self.assertEqual(entity[8], "hole")


class NothingLeftTest(CreateCase):
    """RF-015-29, principio 7: lo que no se crea no deja nada."""

    def test_a_closing_the_steps_halfway_leaves_nothing(self) -> None:
        asked = request()
        prepared = self.prepare(asked)
        outcome = dump_store.compute(prepared.job)
        before = self.state()
        with store.DesignWriter(self.project, provenance.DUMP, asked.name, version=self.v1.uid) as writer:
            work = dump_store.create_dump_steps(self.project, writer, prepared, outcome, decided_by=USER)
            next(work)
            next(work)
            work.close()
        self.assertEqual(self.state(), before)
        self.assertEqual(self.query("SELECT count(*) FROM gb_operation WHERE op_type = ?", provenance.DUMP), [(0,)])

    def test_b_an_input_that_changed_after_calculating_is_refused_and_leaves_nothing(self) -> None:
        """RF-015-02: lo que consume la operación ya no es lo que se leyó al preparar (el hash de un dato cambió): ``des.input_changed`` y nada escrito."""
        asked = request()
        prepared = self.prepare(asked)
        outcome = dump_store.compute(prepared.job)
        stale = dataclasses.replace(prepared, start=dataclasses.replace(prepared.start, seen={uid: "0" * 64 for uid in prepared.start.seen}))
        self.assertTrue(stale.start.seen)
        before = self.state()
        with store.DesignWriter(self.project, provenance.DUMP, asked.name, version=self.v1.uid) as writer, self.assertRaises(DesignError) as caught:
            dump_store.create_dump(self.project, writer, stale, outcome, decided_by=USER)
        self.assertEqual(caught.exception.code, "des.input_changed")
        self.assertEqual(self.state(), before)
