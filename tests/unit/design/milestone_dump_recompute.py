# SPDX-License-Identifier: GPL-3.0-or-later
"""Recalcular y reproducir el destino del estéril, la cascada y la cadena, con el proyecto (spec 031, T20; HU-031-1; RF-031-01, 13 y 18; RF-015-02, 15, 16 y 17; RF-008-26; RF-009-11; ADR-0030; plan 031
§5.2.3 y §5.3.2; P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

Sobre el proyecto de las cortas (rejilla de 2 m, terreno llano de ``pit_data.TOP_Z_M``, las máscaras de V01 y los perfiles de banco de la 013) con tres capas de perímetros (una por destino, para que cambiar la geometría de
una **no** toque las demás); lo puro (la petición que repite el recálculo, la comprobación de los parámetros anotados, el trabajo de lo congelado) está en ``test_dump_recompute``:

- **Recalcular** (:class:`RecomputeTest`, en orden): repetir el primer destino sin cambiar nada da una operación nueva que sustituye a la anterior con los mismos datos bit a bit y las mismas cifras, **sin que
  el siguiente de la cadena quede obsoleto**; **cambiar la geometría del perímetro del segundo** lo deja obsoleto con su causa y **no al primero**; la del primero deja obsoletos **los dos** (el segundo, en
  cascada) y «Recalcular lo obsoleto» los rehace **en orden** con la geometría nueva (el hash de su huella lo dice); **un parámetro** hace lo mismo; un parámetro que cambia entre prepararlo y empezar se
  rechaza (``des.input_changed``); cerrar los pasos a mitad deja la operación vigente donde estaba.
- **El nombre** (:class:`NameTest`): la fila del proyecto de ``des.dump.{e}.name`` existe (la crea «Crear») y un nombre repetido se rechaza.
- **Descartar** (:class:`DiscardTest`, ADR-0030): descartar el primer destino deja al segundo, que parte de su superficie, en «apoyo retirado», sin operaciones nuevas, y «Recalcular lo obsoleto» no lo
  recalcula; **dar por bueno** un apoyo declarado que es la entidad descartada se rechaza (se rehace sobre otra superficie).
- **Reproducir** (:class:`DumpReproduceTest`, RF-009-11): ``V01.r1`` congelada con los dos destinos exteriores y un relleno de hueco de dos periodos (declarados en el orden contrario al alfabético) se
  reproduce **sin proyecto** con el mismo hash de cada dato y la misma cifra, sin escribir nada.
"""

from __future__ import annotations

import json
import sqlite3
import unittest
from typing import Any, ClassVar
from unittest import mock

import numpy as np

from tests.support import pit_data as pd
from tests.support import res_fixtures
from tests.support import stockpile_data as sdata
from tests.support.package import import_geoblender
from tests.support.versions_fixtures import change_counter, files
from tests.unit.design import milestone_dump_steps as base
from tests.unit.design.milestone_dump_create import NAME, CreateCase
from tests.unit.design.milestone_dump_steps import CODE, DUMPS, FLAT, GRID, KEY, LOW, USER, layer, request, square
from tests.unit.gis.masks.test_declared_blocked import core_operations_registered

core_params = import_geoblender("core.params")
design_reproduce = import_geoblender("design.reproduce")
dump_store = import_geoblender("design.dump_store")
entities = import_geoblender("design.entities")
entity_store = import_geoblender("design.entity_store")
external = import_geoblender("core.datasets.external")
freeze = import_geoblender("core.versions.freeze")
gis = import_geoblender("gis")
gstore = import_geoblender("gis.store")
messages = import_geoblender("design.messages")
provenance = import_geoblender("design.provenance")
recompute_mod = import_geoblender("core.provenance.recompute")
reproduce_mod = import_geoblender("core.versions.reproduce")
store = import_geoblender("design.store")
vector = import_geoblender("gis.vector")

State = entities.EntityState
DesignError = messages.DesignError
SOUTH, HOLE = "Escombrera sur", "Relleno del hueco"
DUMPS_B, DUMPS_C = "gis_fea_destinos_b", "gis_fea_destinos_c"
FLAT_B, FLAT_C = pd.dataset_of("corta_llano_b"), pd.dataset_of("corta_llano_c")
SECOND = "DMP-002"
ROLES_OF_A_DUMP = ("entity_surface", "entity", "dump_capacity", "dump_findings", "entity_report")
WHY = "El destino se rehace con otra geometría"
MOVE_M = 10.0
"""Lo que se desplaza hacia el este el perímetro del primer destino al editarlo fuera de Geoblender."""


def finish_steps(work: Any) -> Any:
    found = None
    for step in work:
        found = step.result if step.result is not None else found
    return found


def recompute_function(request_: Any) -> Any:
    """Lo que registra ``bl`` como función de recálculo de ``des.dump``: lleva los pasos hasta el final."""
    handle, work = store.recompute_run(request_)
    finish_steps(work)
    return handle


def real(request_: Any) -> Any:
    """La función de recalcular **y** de reproducir de ``des.dump`` de estas pruebas (``DumpPrepareCase`` registra una sola para las dos)."""
    if isinstance(request_, recompute_mod.RecomputeRequest):
        return recompute_function(request_)
    return design_reproduce.reproduce_dump(request_)


class DumpRecomputeCase(CreateCase):
    """Lo de ``CreateCase`` con ``des.dump`` registrado con sus funciones **reales** de recalcular y reproducir, una capa de perímetros por destino y dos terrenos llanos más."""

    @classmethod
    def setUpClass(cls) -> None:
        patcher = mock.patch.object(base, "never", real)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        super().setUpClass()
        cls.enterClassContext(core_operations_registered())  # la comprobación de los datos registra la edición externa
        for item in (layer(DUMPS_B, [[square(20, (100.0, 100.0))]], [SOUTH]), layer(DUMPS_C, [[square(30, (300.0, 300.0))]], [HOLE])):
            sdata.write_layer(cls.project, cls.clock, item)
        cls.clock.advance(minutes=1)
        res_fixtures.write_grids(cls.project, [(label, gis.Raster(GRID, pd.flat_terrain(GRID), pd.CRS, pd.VERTICAL)) for label in ("corta_llano_b", "corta_llano_c")],
                                 message="Otros terrenos llanos, iguales al de partida: de cada superficie parte una sola entidad")
        cls.clock.advance(minutes=1)

    def current(self, code: str) -> str:
        entry = entities.registry(self.project, self.v1.uid).get(code)
        assert entry is not None and entry.operation_uid is not None, code
        return str(entry.operation_uid)

    def states(self) -> dict[str, Any]:
        return {entry.record.code: entry.record.state for entry in entities.registry(self.project, self.v1.uid)}

    def request_for(self, uid: str) -> Any:
        ((op_type, settings),) = self.query("SELECT op_type, settings FROM gb_operation WHERE uid = ?", uid)
        return recompute_mod.RecomputeRequest(self.project, uid, op_type, json.loads(settings), (), (), version=self.v1.uid)

    def change(self, key: str, value: Any) -> None:
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, key, value=value, source="prueba de recalcular (T20)", source_kind="person", decided_by=USER,
                                                            reason="Se cambia un parámetro del destino", version=self.v1.uid)

    def recompute_all(self) -> list[str]:
        outcome = finish_steps(recompute_mod.recompute_steps(self.project))
        self.assertEqual([result.status for result in outcome.results], [recompute_mod.UnitStatus.DONE] * len(outcome.results))
        return [str(uid) for result in outcome.results for uid in result.operations]

    def supersedes(self, uid: str) -> list[tuple[Any, ...]]:
        return self.query("SELECT supersedes_uid, status FROM gb_operation WHERE uid = ?", uid)

    def hashes_of(self, uid: str) -> list[str]:
        return [str(row[0]) for row in self.query(
            "SELECT d.content_sha256 FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' "
            "AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]

    def settings_of(self, uid: str) -> str:
        return str(self.query("SELECT settings FROM gb_operation WHERE uid = ?", uid)[0][0])

    def footprint_hash(self, name: str) -> str:
        """El hash de la geometría de origen que anota la huella (``des_epr_``) del destino ``name``."""
        (row,) = self.table(name, provenance.ENTITY_TABLE)
        return str(row[7])

    def edit_outside(self, table: str, ring: np.ndarray, *, moment: str) -> None:
        """Mueve el único polígono (``fid`` 1) de ``table`` a ``ring`` (local, ``(n, 2)``) **fuera de Geoblender** (QGIS: su propia conexión y su ``last_change``) y comprueba los datos que lo ven."""
        srs = int(self.project.record.crs_epsg)
        edited = vector.FeatureLayer("polygon", (1,), (((base.ring(ring),),),), (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": ("x",)})
        (row,) = gstore.feature_rows(edited, srs)
        conn = sqlite3.connect(self.project.database_path, isolation_level=None)
        try:
            conn.execute(f'UPDATE "{table}" SET geom = ? WHERE fid = 1', (row[1],))
            conn.execute("UPDATE gpkg_contents SET last_change = ? WHERE table_name = ?", (moment, table))
        finally:
            conn.close()
        finish_steps(external.external_check_steps(self.project))

    def accept_edit(self, table: str) -> None:
        """La persona acepta con su motivo la edición externa de ``table`` (QGIS la dejó **bloqueada**, RF-008-56): vuelve a vigente y lo que la consume sigue obsoleto por el cambio de su contenido."""
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            external.accept_edit(conn, self.project, table, "Se acepta el perímetro editado en QGIS")

    def make_dump(self, asked: Any) -> str:
        """Prepara, calcula y crea ``asked`` en V01 (``self`` es la clase en los ``setUpClass``): el uid de su operación."""
        return str(CreateCase.make(self, asked)[2].handle.uid)


class RecomputeTest(DumpRecomputeCase):
    """RF-031-01, RF-015-02, RF-015-16, RF-008-26, RF-031-13: recalcular el destino y los que le siguen. **En orden** (``test_a`` a ``test_f``)."""

    first: ClassVar[str]
    second: ClassVar[str]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.clock.advance(minutes=1)
        cls.first = cls.make_dump(cls, request())
        cls.clock.advance(minutes=1)
        cls.second = cls.make_dump(cls, request(SOUTH, layer=DUMPS_B, start="entity:DMP-001", priority=2))

    def test_a_recomputing_without_changing_anything_gives_the_same_and_leaves_the_next_one_alone(self) -> None:
        """RF-015-02, RF-015-16: «Recalcular» ``DMP-001`` sin cambiar nada es una operación nueva que sustituye a la anterior, con los mismos ajustes, entradas, **datos bit a bit** y cifras; no escribe otra
        vez los parámetros, es la vigente y está al día; el destino siguiente de la cadena **no** queda obsoleto (su entrada no cambió)."""
        old = self.current(CODE)
        parameters = self.query("SELECT key, value, rev, decided_by FROM gb_parameter WHERE key LIKE 'des.dump.%' ORDER BY key, scope")
        before = (self.outputs(old), self.inputs(old), self.figures_of(old), self.settings_of(old), self.hashes_of(old))
        self.clock.advance(minutes=1)
        handle, work = store.recompute_run(self.request_for(old))
        stored = finish_steps(work)
        new = str(handle.uid)
        self.assertEqual(self.supersedes(new), [(old, "done")])
        self.assertEqual((str(stored.handle.uid), self.current(CODE)), (new, new))
        self.assertEqual([row[0] for row in self.outputs(new)], [row[0] for row in before[0]])
        self.assertEqual(self.hashes_of(new), before[4], "lo recalculado es igual bit a bit")
        self.assertEqual(self.figures_of(new), before[2])
        self.assertEqual(set(self.inputs(new)), set(before[1]))
        self.assertEqual(self.settings_of(new), before[3])
        self.assertEqual(self.query("SELECT key, value, rev, decided_by FROM gb_parameter WHERE key LIKE 'des.dump.%' ORDER BY key, scope"), parameters,
                         "un recálculo no escribe otra vez los parámetros de la entidad")
        self.assertEqual(self.stale_causes(new), set())
        self.assertEqual(self.stale_causes(self.current(SECOND)), set(), "lo que sigue en la cadena no cambió: su entrada es la misma")
        self.assertEqual(self.query("SELECT op_type FROM gb_operation WHERE uid = ?", new), [(provenance.DUMP,)])

    def test_b_the_geometry_of_the_second_perimeter_makes_only_the_second_dump_stale(self) -> None:
        """RF-031-01, RF-031-13, RF-015-16: mover el perímetro de ``DMP-002`` (su geometría, en QGIS) lo deja obsoleto **con su causa** y **no al anterior** de la cadena; «Recalcular lo obsoleto» lo rehace
        sin tocar al primero, y el hash de su huella es el de la geometría nueva."""
        first, second = self.current(CODE), self.current(SECOND)
        before = self.footprint_hash(SOUTH)
        self.edit_outside(DUMPS_B, square(20, (100.0 + MOVE_M, 100.0)), moment="2031-01-01T00:00:01.000Z")
        self.assertEqual(self.stale_causes(second), {("dataset_changed", DUMPS_B), ("dataset_blocked", DUMPS_B)}, "QGIS bloquea la capa hasta que la persona acepta la edición")
        self.accept_edit(DUMPS_B)
        self.assertEqual(self.stale_causes(second), {("dataset_changed", DUMPS_B)})
        self.assertEqual(self.stale_causes(first), set(), "el anterior de la cadena no cambia")
        self.assertEqual(self.recompute_plan(), [(provenance.DUMP,)])
        self.clock.advance(minutes=1)
        (made,) = self.recompute_all()
        self.assertEqual(self.supersedes(made), [(second, "done")])
        self.assertEqual((self.current(CODE), self.current(SECOND)), (first, made))
        self.assertEqual((self.stale_causes(made), self.recompute_plan()), (set(), []))
        parts = dump_store.perimeter_parts(self.read_layer(DUMPS_B), (0,))
        self.assertEqual(self.footprint_hash(SOUTH), dump_store._sources_digest({SOUTH: dump_store.perimeter_sha256(parts)}))  # noqa: SLF001
        self.assertNotEqual(self.footprint_hash(SOUTH), before, "la geometría nueva cambia el hash de la huella")

    def test_c_the_geometry_of_the_first_perimeter_makes_both_stale_and_they_are_recomputed_in_order(self) -> None:
        """RF-031-13, RF-015-16, RF-008-26: mover el perímetro de ``DMP-001`` lo deja obsoleto y **deja obsoleto al que le sigue** (parte de su superficie), con su causa; «Recalcular lo obsoleto» los repite
        **en el orden de la cadena** y el segundo lee la superficie **nueva** del primero (queda al día)."""
        first, second = self.current(CODE), self.current(SECOND)
        surface_before = self.hashes(provenance.dataset_name(provenance.ENTITY_SURFACE_GRID, NAME))
        self.edit_outside(DUMPS, square(40, (pd.CENTER[0] + MOVE_M, pd.CENTER[1])), moment="2031-01-01T00:00:02.000Z")
        self.accept_edit(DUMPS)
        self.assertIn(("dataset_changed", DUMPS), self.stale_causes(first))
        self.assertTrue(self.stale_causes(second), "el segundo parte de la superficie del primero: obsoleto en cascada")
        self.assertEqual([found.record.state for found in entities.registry(self.project, self.v1.uid)], [State.STALE, State.STALE])
        self.assertEqual(self.recompute_plan(), [(provenance.DUMP,), (provenance.DUMP,)])
        self.clock.advance(minutes=1)
        made = self.recompute_all()
        self.assertEqual([self.supersedes(uid) for uid in made], [[(first, "done")], [(second, "done")]], "en el orden de la cadena")
        self.assertEqual([self.stale_causes(uid) for uid in made], [set(), set()])
        self.assertEqual((self.current(CODE), self.current(SECOND)), (made[0], made[1]))
        self.assertEqual(self.recompute_plan(), [])
        self.assertNotEqual(self.hashes(provenance.dataset_name(provenance.ENTITY_SURFACE_GRID, NAME)), surface_before, "la superficie del primero cambió con su perímetro")
        self.assertEqual({entry.record.code: entry.record.state for entry in entities.registry(self.project, self.v1.uid)}, {CODE: State.CURRENT, SECOND: State.CURRENT})

    def test_d_a_changed_parameter_makes_the_dump_and_the_next_one_stale_and_recomputing_reads_it(self) -> None:
        """RF-031-13, RF-015-16, RF-015-02: cambiar un parámetro del destino (el derrame) lo deja obsoleto **con su causa** y al siguiente de la cadena en cascada; recalcular **lee el valor nuevo** de la
        entidad (no el que anotó la operación anterior) y da lo que da crearlo de nuevo."""
        old = self.current(CODE)
        old_surface = self.hashes_of(old)[0]
        self.change(KEY + "spill_m", 4.0)
        self.assertIn(("parameter_changed", KEY + "spill_m"), self.stale_causes(old))
        self.assertTrue(self.stale_causes(self.current(SECOND)))
        self.clock.advance(minutes=1)
        made = self.recompute_all()
        self.assertEqual(len(made), 2)
        self.assertEqual(self.stale_causes(made[0]), set())
        values = dump_store.dump_parameters(self.project, self.v1, CODE)
        self.assertEqual(values["spill_m"], 4.0)
        asked = dump_store.dump_request(json.loads(self.settings_of(made[0])), values)
        self.assertEqual(asked.spill_m, 4.0)
        twin = dump_store.compute(dump_store.prepare_dump(self.project, asked, version=self.v1.uid, masks=self.masks_v1, code=CODE, supersedes=made[0]).job)
        wanted = {(figure.key, json.dumps(dict(figure.scope), sort_keys=True)): figure.value for figure in twin.figures}
        self.assertEqual({(key, json.dumps(scope, sort_keys=True)): value for key, value, scope in self.figures_of(made[0])}, wanted)
        self.assertNotEqual(self.hashes_of(made[0])[0], old_surface, "el derrame nuevo cambió el resultado")
        self.assertEqual(self.recompute_plan(), [])

    def test_e_a_parameter_that_changes_while_starting_is_refused_and_nothing_is_left(self) -> None:
        """RF-013-17, D-14: un parámetro que cambia entre prepararlo y empezar la operación se rechaza al avanzar con ``des.input_changed`` y la operación que sustituye sigue vigente."""
        old = self.current(CODE)
        asked = dump_store.dump_request(json.loads(self.settings_of(old)), dump_store.dump_parameters(self.project, self.v1, CODE))
        prepared = dump_store.prepare_dump(self.project, asked, version=self.v1.uid, masks=self.masks_v1, code=CODE, supersedes=old)
        self.change(KEY + "spill_m", 3.0)
        self.clock.advance(minutes=1)
        handle = prepared.start.begin(self.project)
        work = dump_store._dump_run(self.project, handle, prepared, 0.2)  # noqa: SLF001
        with self.assertRaises(DesignError) as caught:
            finish_steps(work)
        self.assertEqual((caught.exception.code, caught.exception.value), ("des.input_changed", KEY + "spill_m"))
        self.assertEqual(self.current(CODE), old)
        self.assertNotIn(self.query("SELECT status FROM gb_operation WHERE uid = ?", str(handle.uid))[0][0], ("running", "done"))

    def test_f_closing_the_steps_halfway_leaves_the_current_operation_where_it_was(self) -> None:
        """RF-015-29 (Esc): cerrar los pasos de recalcular a mitad deja la operación vigente y sus datos como estaban y la nueva, no empezada como vigente."""
        self.recompute_all()  # lo que dejó la anterior (el derrame cambiado dos veces) al día
        old = self.current(CODE)
        hashes = self.hashes_of(old)
        self.clock.advance(minutes=1)
        handle, work = store.recompute_run(self.request_for(old))
        next(work)
        next(work)
        work.close()
        self.assertEqual((self.current(CODE), self.hashes_of(old)), (old, hashes))
        self.assertNotIn(self.query("SELECT status FROM gb_operation WHERE uid = ?", str(handle.uid))[0][0], ("running", "done"))


class NameTest(DumpRecomputeCase):
    """RF-015-08, RF-015-01: «Cambiar parámetro…» de un destino puede renombrarlo (la fila del proyecto del nombre existe) y rechaza un nombre repetido."""

    def test_the_name_row_of_the_project_exists_and_a_repeated_name_is_refused(self) -> None:
        self.make_dump(request())
        self.clock.advance(minutes=1)
        self.make_dump(request(SOUTH, layer=DUMPS_B, start="entity:DMP-001", priority=2))
        key = KEY + "name"
        self.assertIsNotNone(core_params.ParameterStore(self.project).get(key), "«Cambiar parámetro…» pide la fila del proyecto del nombre")
        self.assertIsNotNone(core_params.ParameterStore(self.project).get("des.dump.dmp_002.name"))
        with self.assertRaises(DesignError) as caught:
            entity_store.check_parameter_change(self.project, "des.dump.dmp_002.name", NAME, version=self.v1.uid)
        self.assertEqual(caught.exception.code, "des.entity_name_repeated")
        with self.assertRaises(DesignError) as caught:
            entity_store.check_parameter_change(self.project, key, "", version=self.v1.uid)
        self.assertEqual(caught.exception.code, "des.entity_param_missing")


class DiscardTest(DumpRecomputeCase):
    """RF-015-17, ADR-0030, RF-009-12: descartar un destino deja al que parte de su superficie en «apoyo retirado»; «Recalcular lo obsoleto» no lo recalcula. **En orden** (``test_a`` y ``test_b``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.clock.advance(minutes=1)
        cls.make(cls, request())
        cls.clock.advance(minutes=1)
        cls.make(cls, request(SOUTH, layer=DUMPS_B, start=FLAT_B, support="entity:DMP-001", priority=2))

    def test_a_discarding_the_first_dump_leaves_the_second_in_support_removed(self) -> None:
        """RF-015-17, ADR-0030: descartado ``DMP-001``, ``DMP-002`` (que lo declara como su apoyo) queda en «apoyo retirado»; no hay ninguna operación nueva, nada se borra y su estado lo dice el registro."""
        second = self.current(SECOND)
        operations = self.query("SELECT uid, status FROM gb_operation ORDER BY fid")
        self.clock.advance(minutes=1)
        entity_store.discard_entity(self.project, self.v1.uid, CODE, reason=WHY, decided_by=USER)
        self.assertEqual(self.states(), {CODE: State.DISCARDED, SECOND: State.SUPPORT_REMOVED})
        self.assertEqual([(row.name, row.op_type) for row in entities.retired_supports(self.project, self.v1.uid)], [(SOUTH, provenance.DUMP)])
        self.assertEqual(self.query("SELECT uid, status FROM gb_operation ORDER BY fid"), operations)
        self.assertEqual(self.current(SECOND), second)
        self.assertEqual(self.recompute_plan(), [(provenance.DUMP,)])
        self.clock.advance(minutes=1)
        first = finish_steps(recompute_mod.recompute_steps(self.project)).results[0]
        self.assertEqual((first.status, first.code), (recompute_mod.UnitStatus.REFUSED, "core.recompute_no_successor_release"), "«Recalcular lo obsoleto» no recalcula lo que perdió su apoyo")
        self.assertEqual(self.query("SELECT uid, status FROM gb_operation ORDER BY fid"), operations, "ninguna operación nueva")

    def test_b_a_declared_support_that_is_the_discarded_dump_cannot_be_given_as_good(self) -> None:
        """RF-015-17: dar por bueno el segundo sin su apoyo se rechaza (``des.entity_release_support_param``): lo declaró como su superficie de apoyo; se rehace sobre otra o se descarta. No escribe nada."""
        before = self.query("SELECT uid, status FROM gb_operation ORDER BY fid")
        with self.assertRaises(DesignError) as caught:
            entity_store.release_support(self.project, self.v1.uid, SECOND, CODE, reason="Se da por bueno", decided_by=USER)
        self.assertEqual(caught.exception.code, "des.entity_release_support_param")
        self.assertEqual(self.query("SELECT uid, status FROM gb_operation ORDER BY fid"), before)


class DumpReproduceTest(DumpRecomputeCase):
    """RF-009-11, RF-031-01, RF-031-18: los destinos de V01 congelados en ``V01.r1`` y reproducidos **sin proyecto**: dos exteriores encadenados, uno sobre un sumidero, y un relleno de hueco de dos periodos."""

    revision: ClassVar[str]
    dumps: ClassVar[dict[str, str]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.dumps = {}
        sdata.write_layer(cls.project, cls.clock, layer(base.SINKS + "_r", [[(260.0, 200.0)]], ["Salida"], kind="point"))
        cls.clock.advance(minutes=1)
        for code, asked in (
                ("DMP-001", request(sinks=base.SINKS + "_r", max_crown_m=211.0)),
                ("DMP-002", request(SOUTH, layer=DUMPS_B, start="entity:DMP-001", priority=2, closing="volume", target_volume_m3=4000.0)),
                ("DMP-003", request(HOLE, layer=DUMPS_C, kind="hole", start=FLAT_C, priority=3, max_crown_m=161.5, period_supports=(("feb", FLAT), ("ene", LOW))))):
            cls.clock.advance(minutes=1)
            cls.dumps[code] = cls.make_dump(cls, asked)
        cls.clock.advance(minutes=1)
        cls.revision = str(finish_steps(freeze.freeze_steps(cls.project, cls.v1.uid, reason="Entrega de la prueba")).frozen.uid)
        cls.clock.advance(minutes=1)

    def test_a_reproducing_the_frozen_revision_gives_the_same_without_writing(self) -> None:
        """RF-009-11, RF-031-01: reproducir ``V01.r1`` —sin proyecto, desde las capas, las superficies, las máscaras y los parámetros congelados— da de cada destino el **mismo hash** de sus cinco datos y
        **las mismas cifras** (también la capacidad de cada periodo de un hueco), sin escribir nada en el proyecto (ni ficheros ni el contador de cambios de la base)."""
        before = (files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root))
        report = finish_steps(reproduce_mod.reproduce_steps(self.project, self.revision))
        self.assertEqual((files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root)), before, "reproducir no escribe en el proyecto")
        for code, uid in self.dumps.items():
            with self.subTest(dump=code):
                mine = [check for check in report.outputs if check.operation_uid == uid]
                self.assertEqual([check.role for check in mine], list(ROLES_OF_A_DUMP))
                self.assertTrue(all(check.same for check in mine), [check for check in mine if not check.same])
                found = [check for check in report.figures if check.operation_uid == uid]
                self.assertEqual(len(found), len(self.figures_of(uid)))
                self.assertTrue(found and all(check.same for check in found), [check for check in found if not check.same])
                self.assertNotIn(uid, [note.operation_uid for note in report.not_reproducible])
        capacity = [scope for key, _value, scope in self.figures_of(self.dumps["DMP-003"]) if key == "des.dump_capacity_m3"]
        self.assertEqual(capacity, [{"dump": "DMP-003", "period": "feb"}, {"dump": "DMP-003", "period": "ene"}], "la capacidad de cada periodo, en el orden declarado")

    def test_b_the_periods_of_the_hole_keep_the_order_they_were_declared_in(self) -> None:
        """RF-031-18: el relleno de hueco anota sus periodos en los ajustes, en el orden declarado (el último, la excavación final): ``feb`` y después ``ene``."""
        self.assertEqual(json.loads(self.settings_of(self.dumps["DMP-003"]))["periods"], ["feb", "ene"])


if __name__ == "__main__":
    unittest.main()
