# SPDX-License-Identifier: GPL-3.0-or-later
"""Las capas de QGIS de los hallazgos y de los estados de los destinos **escritas por una operación**, con el proyecto (spec 031, T50; HU-031-1, HU-031-3; RF-031-17, RF-031-20; RF-008-26, RF-008-62,
RF-015-27; UI-07; decisión B-1 de Samuel del 30/11/2026; P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

``des.dump_layer`` es la operación de la versión que escribe ``des_dfl_<vNN>`` y ``des_dsl_<vNN>`` (opción B de ``verificacion.md`` §5), como ``des.pit_layer`` las de las cortas: la encadena lo que sigue a cada
orden de entidades (``entity_store.after_entity_change``) y, tras «Crear estado», ``dump_layer.dump_layer_after_steps``; «Recalcular lo obsoleto» la rehace por el grafo y, al terminar,
``entity_store.layers_sync_steps`` la pone al día si no dice lo que dicen las tablas.

- :class:`FindingLayerTest`: dos destinos encadenados (el primero con un tope de área confirmado): las dos capas quedan **registradas** con sus filas, las de la ficha de cada destino con sus textos con
  separador de miles; la capa de entidades no cambia; cambiar el tope y recalcular deja las capas al día sin las filas de lo que ya no existe; descartar un destino **retira sus filas**.
- :class:`StatesLayerTest`: sobre el balance de los destinos, «Crear estado» y la capa de estados contra la tabla ``des_dsr_``; un K que cambia **qué** estados hay y un destino cambiado se asientan con
  «Recalcular lo obsoleto» sin nada obsoleto.
- :class:`CycleLayerTest`: con el plan de la 022 declarando los estados (el ciclo de la T23b) y las capas escritas, un destino y un K se asientan igual.
"""

from __future__ import annotations

import unittest
from typing import Any, ClassVar
from unittest import mock

from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design import milestone_dump_recompute as base
from tests.unit.design import milestone_dump_stage as mds
from tests.unit.design import test_platform_operation as pop
from tests.unit.design.milestone_dump_create import CreateCase
from tests.unit.design.milestone_dump_recompute import DUMPS_B, SOUTH, finish_steps
from tests.unit.design.milestone_dump_steps import CODE, USER, DumpPrepareCase, request
from tests.unit.reserves import milestone_balance_cycle022 as cycle

dataset_registry = import_geoblender("core.datasets.registry")
dump_card = import_geoblender("design.dump_card")
dump_layer = import_geoblender("design.dump_layer")
dump_store = import_geoblender("design.dump_store")
entities = import_geoblender("design.entities")
entity_store = import_geoblender("design.entity_store")
provenance = import_geoblender("design.provenance")
recompute_mod = import_geoblender("core.provenance.recompute")
store = import_geoblender("design.store")

FINDINGS, STATES = "des_dfl_v01", "des_dsl_v01"
ENTITY_LAYER = "des_enl_v01"
SECOND = "DMP-002"
CAP_REASON = "El perímetro es el del proyecto"


def recompute_chain(request_: Any) -> Any:
    """La función de recalcular de las operaciones de la cadena de las entidades y de ``des.dump_layer``, como las registra ``bl``: lleva los pasos hasta el final."""
    handle, work = store.recompute_run(request_)
    finish_steps(work)
    return handle


_REAL_DEFINITIONS = pop.real_definitions


def chain_definitions() -> tuple[Any, ...]:
    """Las definiciones de las entidades de ``test_platform_operation`` con **la declaración de restricciones** también real: lo que sigue a una orden de entidades la escribe y «Recalcular lo obsoleto» la rehace."""
    found = []
    for item in _REAL_DEFINITIONS():
        if getattr(item, "op_type", "") == provenance.DECLARE_CONSTRAINTS:
            item = provenance.operation_def(provenance.DECLARE_CONSTRAINTS, recompute_chain, pop.prep.never)
        found.append(item)
    return tuple(found)


class _Layers:
    """Lo que se mira de las capas (sobre una clase con proyecto de los destinos)."""

    @classmethod
    def register_layers(cls) -> None:
        cls.enterClassContext(registered(provenance.operation_def(provenance.DUMP_LAYER, recompute_chain)))  # type: ignore[attr-defined]

    def chain(self) -> Any:
        """Lo que ``bl`` encadena tras una orden de entidades: el ``EntityChain``."""
        self.clock.advance(minutes=1)  # type: ignore[attr-defined]
        return finish_steps(entity_store.after_entity_change(self.project, self.v1.uid))  # type: ignore[attr-defined]

    def after_stage(self) -> Any:
        """Lo que ``bl`` encadena tras «Crear estado»."""
        self.clock.advance(minutes=1)  # type: ignore[attr-defined]
        return finish_steps(dump_layer.dump_layer_after_steps(self.project, self.v1.uid))  # type: ignore[attr-defined]

    def settle(self) -> None:
        """«Recalcular lo obsoleto» como el botón: las pasadas del grafo y, al terminar, las capas atrasadas (``bl._layers_after_recompute``). Todo queda hecho."""
        self.clock.advance(minutes=1)  # type: ignore[attr-defined]
        outcome = finish_steps(recompute_mod.recompute_settled_steps(self.project))  # type: ignore[attr-defined]
        self.assertEqual([result.status for result in outcome.results], [recompute_mod.UnitStatus.DONE] * len(outcome.results), list(outcome.results))  # type: ignore[attr-defined]
        self.assertFalse(outcome.limit_reached)  # type: ignore[attr-defined]
        self.clock.advance(minutes=1)  # type: ignore[attr-defined]
        for _step in entity_store.layers_sync_steps(self.project):  # type: ignore[attr-defined]
            pass

    def settled(self) -> None:
        """Nada obsoleto: ninguna operación vigente, el plan vacío y las capas al día (el estado del grafo y lo que dicen)."""
        stale = [uid for (uid,) in self.query("SELECT uid FROM gb_operation WHERE status = 'done' AND superseded_by IS NULL") if self.stale_causes(uid)]  # type: ignore[attr-defined]
        self.assertEqual((stale, self.recompute_plan()), ([], []))  # type: ignore[attr-defined]
        with self.project.read() as conn:  # type: ignore[attr-defined]
            self.assertFalse(dump_layer.dump_layer_pending(self.project, conn, self.v1.uid))  # type: ignore[attr-defined]

    def layer_findings(self) -> tuple[Any, ...]:
        with self.project.read() as conn:  # type: ignore[attr-defined]
            return dump_layer.read_findings_layer(conn, FINDINGS)  # type: ignore[no-any-return]

    def layer_states(self) -> tuple[Any, ...]:
        with self.project.read() as conn:  # type: ignore[attr-defined]
            return dump_layer.read_states_table(conn, STATES)  # type: ignore[no-any-return]

    def shown_findings(self) -> list[tuple[str, str, float, float, str, str]]:
        return sorted((item.dump, item.code, item.x, item.y, item.text, item.stage) for item in self.layer_findings())

    def card_findings(self, *codes: str) -> list[tuple[str, str, float, float, str, str]]:
        """Los hallazgos **con lugar** que dice la ficha de cada destino ``codes`` (lo guardado de su operación vigente)."""
        found = []
        for code in codes:
            entry = entities.registry(self.project, self.v1.uid).get(code)  # type: ignore[attr-defined]
            assert entry is not None and entry.operation_uid is not None, code
            with self.project.read() as conn:  # type: ignore[attr-defined]
                facts = dump_card.read_dump_facts(conn, entry.operation_uid)
            assert facts is not None
            found.extend((code, item.code, item.place[0], item.place[1], item.text("es"), "") for item in facts.findings if item.place is not None)
        return sorted(found)

    def layer_writer(self) -> str:
        """El uid de la operación que escribió las dos capas **vigentes** y registradas."""
        writers = set()
        with self.project.read() as conn:  # type: ignore[attr-defined]
            for name, locator in (("des_dfl", FINDINGS), ("des_dsl", STATES)):
                record = dataset_registry.get(conn, name, version_uid=self.v1.uid)  # type: ignore[attr-defined]
                self.assertIsNotNone(record, name)  # type: ignore[attr-defined]
                self.assertEqual((record.locator, str(record.status)), (locator, "current"), name)  # type: ignore[attr-defined]
                writers.add(str(record.operation_uid))
        (uid,) = writers
        ((op_type, status, superseded),) = self.query("SELECT op_type, status, superseded_by FROM gb_operation WHERE uid = ?", uid)  # type: ignore[attr-defined]
        self.assertEqual((op_type, status, superseded), (provenance.DUMP_LAYER, "done", None))  # type: ignore[attr-defined]
        return uid

    def content_of(self, name: str) -> str:
        with self.project.read() as conn:  # type: ignore[attr-defined]
            record = dataset_registry.get(conn, name, version_uid=self.v1.uid)  # type: ignore[attr-defined]
        return str(record.content_sha256)


class FindingLayerTest(_Layers, base.DumpRecomputeCase):
    """RF-031-20, RF-008-62, RF-015-27: la capa de hallazgos de dos destinos encadenados, el primero con un tope de área superado y confirmado. **En orden** (``test_a`` a ``test_c``)."""

    first_chain: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        patcher = mock.patch.object(pop, "real_definitions", chain_definitions)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        super().setUpClass()
        cls.register_layers()
        asked = request(max_area_m2=1000.0)
        first = DumpPrepareCase.prepare(cls, asked)
        confirmations = dump_store.confirm_caps(dump_store.pending_confirmations(dump_store.compute(first.job), first.job), decided_by=USER, reason=CAP_REASON, decided_on="2026-11-29T10:00:00Z")
        prepared = DumpPrepareCase.prepare(cls, asked, confirmations=confirmations)
        cls.clock.advance(minutes=1)
        outcome = dump_store.compute(prepared.job)
        with store.DesignWriter(cls.project, provenance.DUMP, asked.name, version=cls.v1.uid) as writer:
            dump_store.create_dump(cls.project, writer, prepared, outcome, decided_by=USER)
        helper = cls("test_a_creating_the_dumps_writes_the_two_layers_registered_with_the_findings_of_the_cards")
        helper.chain()
        cls.clock.advance(minutes=1)
        cls.make(cls, request(SOUTH, layer=DUMPS_B, start="entity:DMP-001", priority=2))
        cls.first_chain = helper.chain()

    def test_a_creating_the_dumps_writes_the_two_layers_registered_with_the_findings_of_the_cards(self) -> None:
        """RF-031-20, RF-008-62: tras crear los destinos, ``des_dfl_v01`` y ``des_dsl_v01`` son datos **registrados** de una operación ``des.dump_layer``; la capa de hallazgos tiene **los hallazgos con lugar de la
        ficha** de cada destino, con sus textos y separador de miles (UI-07); sin estados, la tabla está vacía; lo que sigue dice los dos destinos y ningún fallo; ninguna tabla ``des_`` queda sin registrar."""
        self.layer_writer()
        self.assertEqual((self.first_chain.dump_layer, self.first_chain.dump_layer_failure), (2, None))
        shown = self.shown_findings()
        self.assertEqual(shown, self.card_findings(CODE, SECOND))
        cap = [row for row in shown if row[1] == "des.dump_cap_area"]
        self.assertEqual([row[0] for row in cap], [CODE])
        self.assertIn(" ", cap[0][4], "el área, con separador de miles")
        self.assertEqual(self.layer_states(), ())
        registered_tables = {str(name) for (name,) in self.query("SELECT locator FROM gb_dataset WHERE store = 'gpkg' AND status = 'current'")}
        tables = {str(name) for (name,) in self.query("SELECT table_name FROM gpkg_contents WHERE table_name LIKE 'des\\_%' ESCAPE '\\'")}
        self.assertEqual(sorted(tables - registered_tables - {"des_bench_profile", "des_road_profile", "des_pit_rose", "des_pit_ramp"}), [])
        self.settled()

    def test_b_the_layer_alone_does_not_touch_the_entity_layer_and_a_changed_cap_removes_what_is_gone(self) -> None:
        """RF-008-26, RF-031-20: repetir solo las capas de los destinos no cambia ``des_enl_v01`` ni su operación; subir el tope de área deja obsoletos el destino y las capas, «Recalcular lo obsoleto» los rehace
        sin nada obsoleto y la capa **ya no tiene** el tope superado (lo que deja de existir se retira)."""
        before = (self.content_of("des_enl"), self.query("SELECT uid FROM gb_operation WHERE op_type = 'des.entity_layer' AND superseded_by IS NULL"))
        self.clock.advance(minutes=1)
        for _step in dump_layer.dump_layer_steps(self.project, self.v1.uid):
            pass
        self.assertEqual((self.content_of("des_enl"), self.query("SELECT uid FROM gb_operation WHERE op_type = 'des.entity_layer' AND superseded_by IS NULL")), before)
        writer = self.layer_writer()
        self.change("des.dump.dmp_001.max_area_m2", 1.0e7)
        self.chain()
        self.assertTrue(self.stale_causes(self.layer_writer()), "las capas cuelgan de los hallazgos del destino que cambió")
        self.settle()
        self.assertNotEqual(self.layer_writer(), writer)
        self.assertNotIn("des.dump_cap_area", [row[1] for row in self.shown_findings()])
        self.assertEqual(self.shown_findings(), self.card_findings(CODE, SECOND))
        self.settled()
        count = len(self.query("SELECT uid FROM gb_operation"))
        for _step in entity_store.layers_sync_steps(self.project):
            pass
        self.assertEqual(len(self.query("SELECT uid FROM gb_operation")), count, "con las capas al día no se escribe nada")

    def test_c_discarding_a_dump_removes_its_rows(self) -> None:
        """RF-031-20, RF-015-27: descartar un destino y lo que sigue a la orden **retiran sus filas** de la capa (las del que queda siguen)."""
        self.change("des.dump.dmp_001.max_area_m2", 1000.0)
        self.settle()
        self.clock.advance(minutes=1)
        entity_store.discard_entity(self.project, self.v1.uid, SECOND, reason="No se hace la escombrera sur", decided_by=USER)
        chain = self.chain()
        self.assertEqual((chain.dump_layer, chain.dump_layer_failure), (1, None))
        self.assertEqual(self.shown_findings(), self.card_findings(CODE))
        self.assertEqual({row[0] for row in self.shown_findings()}, {CODE})
        with self.project.read() as conn:
            self.assertFalse(dump_layer.dump_layer_pending(self.project, conn, self.v1.uid))
        self.clock.advance(minutes=1)
        entity_store.discard_entity(self.project, self.v1.uid, CODE, reason="No se hace ninguna escombrera", decided_by=USER)
        chain = self.chain()
        self.assertEqual((chain.dump_layer, chain.dump_layer_failure), (0, None), "sin ningún destino, las capas quedan vacías")
        self.assertEqual((self.layer_findings(), self.layer_states()), ((), ()))
        self.layer_writer()
        with self.project.read() as conn:
            self.assertFalse(dump_layer.dump_layer_pending(self.project, conn, self.v1.uid))


class StatesLayerTest(_Layers, mds.StageCase):
    """RF-031-17, RF-031-20: la capa de estados sobre el balance de dos escombreras encadenadas y un relleno de hueco. **En orden** (``test_a`` a ``test_c``)."""

    @classmethod
    def setUpClass(cls) -> None:
        patcher = mock.patch.object(pop, "real_definitions", chain_definitions)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        super().setUpClass()
        cls.register_layers()
        cls.helper.chain()
        cls.clock.advance(minutes=1)
        cls.helper.make_stage()

    def stage_state_rows(self) -> list[tuple[Any, ...]]:
        """Las filas de estado (sin las de hallazgo) de la tabla del estado vigente, como las dice la capa."""
        return [(row["dump"], row["period"], row["volume_m3"], row["surface_m3"], row["crown_m"], mds.STAGE) for row in self.stage_rows(self.current_stage()) if not row["finding"]]

    def shown_states(self) -> list[tuple[Any, ...]]:
        return [(item.dump, item.period, item.volume_m3, item.surface_m3, item.crown_m, item.stage) for item in self.layer_states()]

    def test_a_after_creating_the_states_the_table_says_the_same_as_the_stage(self) -> None:
        """RF-031-17, RF-031-20, RF-008-62: tras «Crear estado» y lo que ``bl`` encadena, ``des_dsl_v01`` está registrada con **las filas de estado de la tabla** ``des_dsr_`` y el nombre del estado; la capa de
        entidades no cambia; nada obsoleto."""
        entity_layer = self.content_of("des_enl")
        found = self.after_stage()
        self.assertIsNone(found.failure)
        self.layer_writer()
        self.assertEqual(self.shown_states(), self.stage_state_rows())
        self.assertTrue(self.shown_states())
        self.assertEqual(self.content_of("des_enl"), entity_layer)
        self.settled()

    def test_b_a_k_that_changes_which_states_exist_is_settled_and_the_table_follows_the_new_state(self) -> None:
        """RF-031-13, RF-031-17, RF-008-26: con el K de ``u1`` a 1,0 (el que cambia qué (destino, periodo) tiene volumen, H3-5), «Recalcular lo obsoleto» rehace el balance, el estado y las capas y **no queda nada
        obsoleto**; la tabla dice lo del estado nuevo."""
        old = self.layer_writer()
        self.change_k("u1", 1.0, reason="Se ajusta el K de la unidad 1")
        self.assertTrue(self.stale_causes(old), "las capas cuelgan del estado y este del balance")
        self.settle()
        self.assertNotEqual(self.layer_writer(), old)
        self.assertEqual(self.shown_states(), self.stage_state_rows())
        self.settled()

    def test_c_a_changed_dump_is_settled_and_the_layers_follow(self) -> None:
        """RF-031-13, RF-031-20, RF-008-26: cambiar el derrame de un destino (como «Cambiar parámetro…», con lo que sigue a la orden de entidades) y «Recalcular lo obsoleto» no deja nada obsoleto y las capas dicen
        lo de las operaciones nuevas."""
        self.change_dump(mds.FIRST, "spill_m", 4.0)
        self.chain()
        self.settle()
        self.assertEqual(self.shown_states(), self.stage_state_rows())
        self.assertEqual(self.shown_findings(), self.card_findings(*mds.DUMPS))
        self.settled()


class CycleLayerTest(_Layers, cycle.CycleCase):
    """RF-031-13, RF-031-17, RF-022-15, H-19: el ciclo con la 022 (T23b) con las capas escritas. **En orden**."""

    @classmethod
    def setUpClass(cls) -> None:
        patcher = mock.patch.object(pop, "real_definitions", chain_definitions)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        super().setUpClass()
        cls.register_layers()
        cls.helper.chain()
        cls.clock.advance(minutes=1)
        cls.helper.make_stage(cls.helper.asked(name="Estados del hueco", excavations=tuple((period, cycle.excavation_name(period)) for period in cycle.SPAN)))
        names = tuple(name for name, _sha in cls.helper.stage_grids(cls.helper.current_stage()))
        cls.clock.advance(minutes=1)
        cls.plan_022 = str(cycle.write_plan_022(cls.project, cls.v1.uid, cls.grid, fills=names, supersedes=cls.plan_022).uid)
        cls.helper.after_stage()

    def test_a_with_the_layers_written_the_cycle_settles_after_a_dump_and_after_a_k(self) -> None:
        """RF-031-13, RF-022-15, RF-008-26: las capas son una hoja del grafo (nada lee sus datos): con el plan de la 022 declarando los estados, cambiar el derrame del destino y después un K se asientan con
        «Recalcular lo obsoleto» sin nada obsoleto y las capas al día."""
        self.layer_writer()
        self.settled()
        self.change_dump(cycle.HOLE_CODE, "spill_m", 4.0)
        self.chain()
        self.settle()
        self.settled()
        self.change_k("u2", 1.36, reason="Se ajusta el K de la unidad 2")
        self.settle()
        self.settled()
        self.assertEqual({item.stage for item in self.layer_states()}, {"Estados del hueco"})


if __name__ == "__main__":
    unittest.main()
