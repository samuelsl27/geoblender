# SPDX-License-Identifier: GPL-3.0-or-later
"""Recalcular y reproducir las fases: la obsolescencia con su causa, «Recalcular lo obsoleto», congelar y reproducir bit a bit (spec 022, T28; HU-022-1; RF-022-25; RF-009-05, RF-009-07 y
RF-009-11; RF-008-24 y RF-008-26; plan 022 §2.1, §5.2.1, §5.2.3 y §5.3.2; ADR-0034; ADR-0013, ADR-0025, ADR-0026).

Sobre el proyecto de la cantera de ``tests.support.quarry_fixtures`` (rejilla de 2 m, V01 con sus máscaras compiladas) con las capas de ``tests.support.phases_project`` y los datos de
``tests.support.plan_data`` (las cinco marcas de CE-022-01 en un recinto de 200 m × 200 m). ``res.phases`` se registra con su función **real** de recalcular (``reserves.store.recompute_run``, la que
registra ``bl``) y de reproducir (``reserves.reproduce``): lo que se comprueba es que cambiar una regla, la geometría de una marca o el recinto deja la partición obsoleta con su causa, que «Recalcular lo
obsoleto» la repite sustituyendo a la anterior con **el mismo código** (las mismas capas con el contenido nuevo, sin parámetros ni filas de más), y que congelar la revisión conserva lo entregado: la
reproducción, sin proyecto, da bit a bit las mismas tablas y las mismas cifras, aunque la regla o la capa cambien después.

**Lo que la tarea y el plan decían y no se cumple** (``docs/trampas.md`` §6, T14 de la 016 y T14 de la 017): el hash de contenido de una capa (``core.gpkg_layer@1``) cuenta **todas** las columnas, así que
editar en QGIS un campo que no es dato de la operación (la «nota») también deja obsoleta la partición. La consecuencia es segura —al recalcular da **exactamente lo mismo** (los mismos hashes de lo leído,
las mismas tablas y las mismas cifras)— y es lo que se prueba, no que «el campo no la deje obsoleta».
"""

from __future__ import annotations

import dataclasses
import json
import unittest
from collections.abc import Iterator
from unittest import mock
from typing import Any

import numpy as np

from tests.support import phases_project as pp
from tests.support import plan_data as pdata
from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.versions_fixtures import change_counter, files
from tests.unit.reserves.test_phases_create import COLUMNS, RULES, five_polygons, marks_layer, polygon_entity, registered_figures, request_of

phases_store = import_geoblender("reserves.phases_store")
phases_layer = import_geoblender("reserves.phases_layer")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
res_store = import_geoblender("reserves.store")
res_reproduce = import_geoblender("reserves.reproduce")
messages = import_geoblender("reserves.messages")
core_params = import_geoblender("core.params")
core_recompute = import_geoblender("core.provenance.recompute")
figures_mod = import_geoblender("core.provenance.figures")
freeze = import_geoblender("core.versions.freeze")
reproduce = import_geoblender("core.versions.reproduce")
versions_read = import_geoblender("core.versions.read")

PARAMETER = "parameter_changed"
DATASET = "dataset_changed"
SHIFT = (100.0, 100.0)
TABLES = ("phs", "pvx", "pfn")


def drain(steps: Iterator[Any]) -> Any:
    """Los pasos de ``steps`` hasta el final: lo último que llevó un ``Progress`` en ``result``."""
    found = None
    for step in steps:
        found = step.result if step.result is not None else found
    return found


def recompute_function(request: Any) -> Any:
    """La función de recálculo de ``res.phases`` que registra ``bl``: ``reserves.store.recompute_run`` con sus pasos avanzados hasta el final."""
    handle, steps = res_store.recompute_run(request)
    drain(steps)
    return handle


class PhasesCase(qfx.QuarryProjectCase):
    """El proyecto de la cantera con ``res.phases`` registrado con su recálculo y su reproducción reales y las ayudas de las historias. Cada prueba crea sus particiones, con su código y sus capas, y
    **deja el proyecto sin nada obsoleto** (las pruebas de una clase comparten el proyecto)."""

    STEP_M = qfx.COARSE_STEP_M
    ENCLOSURE = "gis_fea_recinto_r"
    MARKS = "gis_fea_marcas_r"
    DRAWN = "gis_fea_dibujada_r"
    serial = 0
    layers: dict[str, Any] = {}
    """Las capas que la clase escribió, por nombre (:meth:`edit_layer` las rehace)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.res_registered({provenance.PHASES: recompute_function}))
        core_params.register_definitions(params.PLAN_DEFINITIONS)
        core_params.register_families(params.PLAN_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "res")
        cls.enterClassContext(registered_figures())
        cls.place(pp.Layer(cls.ENCLOSURE, "polygon", (polygon_entity(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("Recinto",),)))
        cls.place(marks_layer(cls.MARKS, five_polygons()))
        drawn = pdata.drawn_layer()
        cls.place(marks_layer(cls.DRAWN, [
            (polygon_entity(phase.ring), phase.name, number, "explotación", 1, 0, phase.area_field_m2) for number, phase in enumerate(drawn.phases, start=1)]))

    def setUp(self) -> None:
        self.assertEqual(self.stale_operations(), set(), "cada prueba parte de un proyecto sin nada obsoleto")

    # --- Ayudas ----------------------------------------------------------------------------------------------------------------

    @classmethod
    def place(cls, layer: Any) -> None:
        """Escribe la capa ``layer`` en el proyecto y la recuerda por su nombre (:meth:`edit_layer` la rehace)."""
        pp.write_layer(cls.project, cls.clock, layer)
        PhasesCase.layers[layer.name] = layer

    @classmethod
    def declare_rules(cls, code: str, values: dict[str, float]) -> None:
        parameters = core_params.ParameterStore(cls.project)
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            for name, value in values.items():
                parameters.create(conn, params.phase_key(code, name), value, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de las fases", version=cls.v1.code)

    def new_code(self, rules: dict[str, float] | None = None) -> str:
        type(self).serial += 1
        code = f"r{self.serial:02d}"
        self.declare_rules(code, RULES if rules is None else rules)
        return code

    def new_layers(self, label: str) -> tuple[str, str]:
        """Una capa de marcas y un recinto propios de la prueba (las pruebas editan las suyas): sus nombres."""
        marks, enclosure = f"gis_fea_marcas_{label}", f"gis_fea_recinto_{label}"
        self.place(pp.Layer(enclosure, "polygon", (polygon_entity(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("Recinto",),)))
        self.place(marks_layer(marks, five_polygons()))
        return marks, enclosure

    def made(self, *, code: str | None = None, rules: dict[str, float] | None = None, **changes: Any) -> tuple[str, Any, Any]:
        """Una partición creada en V01: su código, el cálculo y lo creado (por defecto con el recinto y las marcas de la clase)."""
        found = code or self.new_code(rules)
        prepared = phases_store.prepare_phases(self.project, request_of(found, layer=changes.pop("layer", self.MARKS), enclosure_layer=changes.pop("enclosure_layer", self.ENCLOSURE), **changes),
                                               version=self.v1.code)
        calculation = phases_store.calculate(prepared)
        self.clock.advance(minutes=1)
        return found, calculation, phases_store.create_phases(self.project, calculation)

    def change_rule(self, code: str, name: str, value: float | None) -> None:
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, params.phase_key(code, name), value=value, reason="Se cambia una regla de la partición", version=self.v1.code)

    def edit_layer(self, name: str, *, move: tuple[int, float, float] | None = None, set_value: tuple[int, str, Any] | None = None) -> None:
        """Lo que le pasa a una capa de entradas cuando se acepta un cambio suyo: su contenido se escribe de nuevo con otro hash (:func:`~tests.support.phases_project.rewrite_layer`). ``move``:
        (posición de la entidad, dx, dy) mueve su geometría; ``set_value``: (posición, columna, valor) cambia un campo."""
        layer = self.layers[name]
        entities, rows = list(layer.entities), [list(row) for row in layer.rows]
        if move is not None:
            index, dx, dy = move
            entities[index] = tuple(tuple(np.asarray(ring, dtype=np.float64) + np.array([dx, dy]) for ring in part) for part in entities[index])
        if set_value is not None:
            index, column, value = set_value
            rows[index][[field for field, _sql in layer.columns].index(column)] = value
        changed = dataclasses.replace(layer, entities=tuple(entities), rows=tuple(tuple(row) for row in rows))
        self.layers[name] = changed
        pp.rewrite_layer(self.project, self.clock, changed)

    def request_for(self, uid: str) -> Any:
        """Lo que recibe ``bl`` para recalcular la operación ``uid``: su tipo, sus ajustes y su versión."""
        ((op_type, settings),) = self.query("SELECT op_type, settings FROM gb_operation WHERE uid = ?", uid)
        return core_recompute.RecomputeRequest(self.project, uid, op_type, json.loads(settings), (), (), version=self.v1.uid)

    def stale_operations(self) -> set[str]:
        """Las operaciones obsoletas **sin sustituir** (la caché ``gb_stale`` de la 008 también lista las ya sustituidas)."""
        return {uid for (uid,) in self.query("SELECT s.item_uid FROM gb_stale AS s JOIN gb_operation AS o ON o.uid = s.item_uid WHERE s.item_kind = 'operation' AND o.superseded_by IS NULL")}

    def recompute_all(self) -> list[str]:
        """«Recalcular lo obsoleto» de V01 (de la 008): las operaciones nuevas, en orden; ninguna unidad falla."""
        self.clock.advance(minutes=1)
        outcome = drain(core_recompute.recompute_steps(self.project))
        self.assertEqual([result.status for result in outcome.results], [core_recompute.UnitStatus.DONE] * len(outcome.results), [result.reason for result in outcome.results])
        return [str(uid) for result in outcome.results for uid in result.operations]

    def operation(self, uid: str) -> dict[str, Any]:
        (row,) = self.query("SELECT op_type, status, settings, revision_uid, supersedes_uid, superseded_by FROM gb_operation WHERE uid = ?", uid)
        return {"op_type": row[0], "status": row[1], "settings": json.loads(row[2]), "revision_uid": row[3], "supersedes_uid": row[4], "superseded_by": row[5]}

    def figures_of(self, uid: str) -> dict[tuple[str, str], float]:
        return {(key, scope): value for key, scope, value in self.query("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", uid)}

    def outputs_of(self, uid: str) -> dict[str, tuple[str, str]]:
        """Papel → (nombre, hash) de lo que escribió la operación."""
        return {str(role): (str(name), str(sha)) for role, name, sha in self.query(
            "SELECT io.role, d.name, io.content_sha256 FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out'", uid)}

    def inputs_of(self, uid: str) -> dict[str, str]:
        return {str(role): str(name) for role, name in self.query(
            "SELECT io.role, d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in'", uid)}

    def tables(self, code: str) -> dict[str, tuple[Any, ...]]:
        """Las filas de las capas de la partición ``code`` en V01 (las que tiene)."""
        found: dict[str, tuple[Any, ...]] = {}
        for family in TABLES:
            table = f"res_{family}_{code}_v01"
            if self.query("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", table):
                found[family] = tuple(tuple(bytes(item) if isinstance(item, (bytes, memoryview)) else item for item in row) for row in self.query(f'SELECT * FROM "{table}" ORDER BY fid'))
        return found

    def causes(self, uid: str) -> set[tuple[str, str]]:
        return self.stale_causes(uid)

    def expected(self, code: str, **changes: Any) -> Any:
        """El cálculo que haría hoy, desde cero, la partición ``code`` (sin pasar por el recálculo): el oráculo de lo que repite «Recalcular lo obsoleto»."""
        return phases_store.calculate(phases_store.prepare_phases(self.project, request_of(code, **{"layer": self.MARKS, "enclosure_layer": self.ENCLOSURE, **changes}), version=self.v1.code))


def figures_dict(calculation: Any) -> dict[tuple[str, str], float]:
    """Las cifras de ``calculation`` como las guarda el proyecto: (clave, ámbito en JSON) → valor."""
    return {(item.key, figures_mod.scope_json(item.scope)): item.value for item in phases_store.phase_figures(calculation)}


class RecomputeTest(PhasesCase):
    """RF-022-25, RF-008-24, RF-008-26, RF-009-24: lo que deja obsoleta una partición y lo que repite «Recalcular lo obsoleto»."""

    def test_changing_a_rule_leaves_it_stale_with_its_cause_and_recomputing_repeats_it(self) -> None:
        """RF-022-25, RF-022-02, RF-008-24, RF-008-26: cambiar una regla de la partición (la dilatación) la deja obsoleta con **su causa** (el parámetro) y es lo único que «Recalcular lo obsoleto»
        repite: una operación ``res.phases`` nueva en la revisión abierta de la versión que sustituye a la anterior, con **el mismo código** y los mismos ajustes, las **mismas capas** con el contenido de
        hoy (las cifras y las filas del cálculo desde cero con la regla nueva) y la regla nueva leída de la versión; no escribe ninguna fila de parámetro ni de dato de más y la anterior no cambia."""
        code, _calculation, created = self.made()
        old = created.operation_uid
        key = params.phase_key(code, "dilation_m")
        before = (self.figures_of(old), self.outputs_of(old), self.tables(code), self.operation(old)["settings"])
        self.assertEqual(self.causes(old), set())
        self.change_rule(code, "dilation_m", 25.0)
        self.assertEqual(self.causes(old), {(PARAMETER, key)})
        self.assertEqual(self.stale_operations(), {old})
        self.assertEqual(self.recompute_plan(), [("res.phases",)])
        wanted = self.expected(code, layer=self.MARKS, enclosure_layer=self.ENCLOSURE)
        parameters = self.query("SELECT key, scope, scope_uid, rev FROM gb_parameter ORDER BY rowid")
        (new,) = self.recompute_all()
        state = self.operation(new)
        self.assertEqual((state["op_type"], state["status"], state["supersedes_uid"]), ("res.phases", "done", old))
        self.assertEqual(state["revision_uid"], self.operation(old)["revision_uid"])
        self.assertEqual(self.operation(old)["superseded_by"], new)
        self.assertEqual(state["settings"]["code"], code)
        self.assertEqual({name: value for name, value in state["settings"].items() if name != "phases"}, {name: value for name, value in before[3].items() if name != "phases"})
        self.assertEqual(self.outputs_of(new).keys(), self.outputs_of(old).keys())
        self.assertEqual({name for name, _sha in self.outputs_of(new).values()}, {name for name, _sha in self.outputs_of(old).values()}, "las mismas capas, el mismo código")
        self.assertEqual(self.figures_of(new), figures_dict(wanted))
        self.assertEqual(self.inputs_of(new), self.inputs_of(old))
        read = {str(k): v for k, v in self.query("SELECT p.key, g.value FROM gb_operation_param AS p JOIN gb_parameter AS g ON g.uid = p.parameter_uid WHERE p.operation_uid = ?", new)}
        self.assertEqual(json.loads(read[key]), 25.0)
        self.assertEqual(self.query("SELECT key, scope, scope_uid, rev FROM gb_parameter ORDER BY rowid"), parameters, "recalcular no escribe ni cambia ningún parámetro")
        self.assertEqual(self.stale_operations(), set())
        self.assertEqual(self.figures_of(old), before[0], "las cifras de la operación sustituida no cambian")
        rows = self.query(f'SELECT name, area_m2, perimeter_m, vertices FROM "res_phs_{code}_v01" ORDER BY fid')
        self.assertEqual([tuple(row) for row in rows], [(line.name, line.area_m2, line.perimeter_m, line.vertices) for line in wanted.phases if line.parts])
        for family in ("phs", "pvx"):
            self.assertEqual(self.query(f"SELECT COUNT(*) FROM gb_dataset WHERE name = 'res_{family}_{code}' AND status IN ('current', 'stale')")[0][0], 1)

    def test_changing_the_geometry_of_a_mark_leaves_it_stale_and_recomputing_uses_the_new_one(self) -> None:
        """RF-022-25, RF-022-01, P-3 de la 015: mover (aceptando un cambio de la capa original) la **geometría** de una marca deja obsoleta la partición con su causa (la capa de marcas, por su nombre); recalcular la repite con las
        marcas de hoy (el hash de lo leído en los ajustes cambia, las cifras son las del cálculo desde cero) y sustituye a la anterior con el mismo código."""
        marks, enclosure = self.new_layers("geom")
        code, _calculation, created = self.made(layer=marks, enclosure_layer=enclosure)
        old = created.operation_uid
        self.edit_layer(marks, move=(0, 0.0, 6.0))
        self.assertEqual(self.causes(old), {(DATASET, marks)})
        wanted = self.expected(code, layer=marks, enclosure_layer=enclosure)
        self.assertNotEqual(figures_dict(wanted), self.figures_of(old))
        (new,) = self.recompute_all()
        state, was = self.operation(new), self.operation(old)
        self.assertEqual((state["status"], state["supersedes_uid"], state["settings"]["code"]), ("done", old, code))
        self.assertNotEqual(state["settings"]["sha256"]["marks"], was["settings"]["sha256"]["marks"])
        self.assertEqual(state["settings"]["sha256"]["enclosure"], was["settings"]["sha256"]["enclosure"])
        self.assertEqual(self.figures_of(new), figures_dict(wanted))
        self.assertEqual(self.stale_operations(), set())

    def test_changing_the_enclosure_leaves_it_stale_and_recomputing_uses_the_new_one(self) -> None:
        """RF-022-25, RF-022-01, ADR-0028: mover el recinto (la capa de polígonos que se eligió) deja obsoleta la partición con su causa y recalcular la repite con el recinto de hoy (el hash del
        recinto de los ajustes cambia y las cifras son las del cálculo desde cero)."""
        marks, enclosure = self.new_layers("encl")
        code, _calculation, created = self.made(layer=marks, enclosure_layer=enclosure)
        old = created.operation_uid
        self.edit_layer(enclosure, move=(0, 4.0, 0.0))
        self.assertEqual(self.causes(old), {(DATASET, enclosure)})
        wanted = self.expected(code, layer=marks, enclosure_layer=enclosure)
        (new,) = self.recompute_all()
        state, was = self.operation(new), self.operation(old)
        self.assertNotEqual(state["settings"]["sha256"]["enclosure"], was["settings"]["sha256"]["enclosure"])
        self.assertEqual(self.figures_of(new), figures_dict(wanted))
        self.assertEqual(self.stale_operations(), set())

    def test_changing_a_field_that_is_not_data_leaves_it_stale_but_recomputing_gives_the_same(self) -> None:
        """RF-022-25, P-3 de la 015, ``docs/trampas.md`` §6 (**lo que la tarea decía y no se cumple**): cambiar la «nota», un campo que no es dato de la operación, **también** deja obsoleta la
        partición (el hash de contenido de la capa cuenta todas las columnas); recalcular la repite y da **exactamente lo mismo**: el mismo hash de lo leído (``marks_sha256`` no cuenta la nota), las
        mismas cifras y las mismas filas de las tres capas, bit a bit. Cambiar el **papel**, que sí es dato de la operación, sí cambia el hash de lo leído y la capa."""
        marks, enclosure = self.new_layers("campo")
        code, _calculation, created = self.made(layer=marks, enclosure_layer=enclosure)
        old = created.operation_uid
        before = (self.figures_of(old), self.tables(code), self.operation(old)["settings"])
        self.edit_layer(marks, set_value=(1, "nota", 9.5))
        self.assertEqual(self.causes(old), {(DATASET, marks)})
        (same,) = self.recompute_all()
        self.assertEqual(self.figures_of(same), before[0])
        self.assertEqual(self.tables(code), before[1])
        self.assertEqual(self.operation(same)["settings"], before[2])
        self.edit_layer(marks, set_value=(1, "papel", "acopio"))
        self.assertEqual(self.causes(same), {(DATASET, marks)})
        (changed,) = self.recompute_all()
        settings = self.operation(changed)["settings"]
        self.assertNotEqual(settings["sha256"]["marks"], before[2]["sha256"]["marks"])
        self.assertIn("acopio", [item["role"] for item in settings["phases"]])
        self.assertIn("acopio", [row[0] for row in self.query(f'SELECT role FROM "res_phs_{code}_v01"')])

    def test_a_rule_without_a_value_that_gets_one_leaves_it_stale_and_recomputing_simplifies(self) -> None:
        """RF-022-25, RF-022-02 (T27): una partición creada **sin** la simplificación (``simplify_m`` sin valor, una fila vacía de la versión) queda obsoleta cuando se le pone valor —con su causa— y
        recalcular la repite **simplificando**: aparecen las ganancias por fase (``res.phases_gain_m2``) que la anterior no tenía."""
        rules = {name: value for name, value in RULES.items() if name != "simplify_m"}
        code, _calculation, created = self.made(rules=rules)
        old = created.operation_uid
        self.assertNotIn("res.phases_gain_m2", {key for key, _scope in self.figures_of(old)})
        self.change_rule(code, "simplify_m", 2.0)
        self.assertEqual(self.causes(old), {(PARAMETER, params.phase_key(code, "simplify_m"))})
        (new,) = self.recompute_all()
        self.assertIn("res.phases_gain_m2", {key for key, _scope in self.figures_of(new)})
        self.assertEqual(self.figures_of(new), figures_dict(self.expected(code, layer=self.MARKS, enclosure_layer=self.ENCLOSURE)))

    def test_a_partition_created_with_repair_is_recomputed_too(self) -> None:
        """RF-022-25, RF-022-05: una partición del modo ``repair`` (la capa dibujada) también se recalcula: mover una fase dibujada la deja obsoleta con su causa y recalcular la repite en
        ``repair`` con el mismo código, las ganancias por fase del cálculo desde cero y la capa dibujada intacta."""
        drawn = "gis_fea_dibujada_rep"
        spec = pdata.drawn_layer()
        self.place(marks_layer(drawn, [(polygon_entity(phase.ring), phase.name, number, "explotación", 1, 0, phase.area_field_m2)
                                                                      for number, phase in enumerate(spec.phases, start=1)]))
        code, _calculation, created = self.made(layer=drawn, mode="repair", area_field="nota")
        old = created.operation_uid
        self.edit_layer(drawn, move=(1, 0.0, -0.2))
        self.assertEqual(self.causes(old), {(DATASET, drawn)})
        digest = pp.table_digest(self.project, drawn)
        wanted = self.expected(code, layer=drawn, mode="repair", area_field="nota")
        (new,) = self.recompute_all()
        state = self.operation(new)
        self.assertEqual((state["settings"]["mode"], state["settings"]["code"], state["supersedes_uid"]), ("repair", code, old))
        self.assertEqual(self.figures_of(new), figures_dict(wanted))
        self.assertEqual(pp.table_digest(self.project, drawn), digest)
        self.assertEqual(self.inputs_of(new)["drawn"], drawn)

    def test_a_rule_that_loses_its_value_is_rejected_before_starting_anything(self) -> None:
        """RF-022-25, RF-022-02: si una regla obligatoria ya no tiene valor, recalcular se rechaza **al llamar** con ``res.phase_param_missing`` (con la clave) sin empezar ninguna operación ni
        escribir nada; la partición sigue obsoleta, con la operación anterior intacta."""
        code, _calculation, created = self.made()
        old = created.operation_uid
        self.change_rule(code, "min_area_m2", None)
        before = (self.query("SELECT uid, status FROM gb_operation ORDER BY rowid"), change_counter(self.root), files(self.root, skip=(), skip_dirs=("cache",)))
        with self.assertRaises(messages.ResError) as caught:
            res_store.recompute_run(self.request_for(old))
        self.assertEqual(caught.exception.code, "res.phase_param_missing")
        self.assertIn(params.phase_key(code, "min_area_m2"), caught.exception.text)
        self.assertEqual((self.query("SELECT uid, status FROM gb_operation ORDER BY rowid"), change_counter(self.root), files(self.root, skip=(), skip_dirs=("cache",))), before)
        self.change_rule(code, "min_area_m2", 100.0)
        self.recompute_all()
        self.assertEqual(self.stale_operations(), set())

    def test_recomputing_without_changing_anything_gives_the_same_tables_and_figures(self) -> None:
        """RF-022-25, RF-015-02: repetir la operación **a mano** (``recompute_run``) sin haber cambiado nada es una operación nueva que sustituye a la anterior con los mismos ajustes y **las mismas
        tablas y cifras bit a bit**, con las mismas entradas y los mismos parámetros leídos."""
        code, _calculation, created = self.made()
        old = created.operation_uid
        before = (self.figures_of(old), self.tables(code), self.inputs_of(old))
        self.clock.advance(minutes=1)
        new = recompute_function(self.request_for(old)).uid
        self.assertNotEqual(new, old)
        self.assertEqual((self.operation(new)["supersedes_uid"], self.operation(new)["status"]), (old, "done"))
        self.assertEqual((self.figures_of(new), self.tables(code), self.inputs_of(new)), before)
        self.assertEqual(self.operation(new)["settings"], self.operation(old)["settings"])
        self.assertEqual(self.stale_operations(), set())

    def test_no_type_of_the_022_is_left_without_behavior(self) -> None:
        """RF-022-25 (la trampa de las listas cerradas): ``res.phases`` (T28), ``res.advances`` (T32) y ``res.advance_tonnage`` (T33) ya no están entre los tipos **sin comportamiento**: la lista queda
        vacía y ningún tipo de la 022 dice «aún no» al recalcular."""
        self.assertEqual(sorted(set(provenance.WITHOUT_BEHAVIOR) & {"res.phases", "res.advances", "res.advance_tonnage"}), [])  # ninguno de la 022 (``res.balance``, de la 031, lo fue de la T02 a la T22)
        for op_type in (provenance.PHASES, provenance.ADVANCES, provenance.ADVANCE_TONNAGE):
            with self.subTest(operation=op_type), self.assertRaises(ValueError):
                res_store.recompute_run(core_recompute.RecomputeRequest(self.project, "uid-1", op_type, {}, (), (), version=self.v1.uid))


class FreezeLayerTest(PhasesCase):
    """RF-022-25, RF-009-05, RF-009-07, RF-009-11, RF-008-24: congelar V01.r1 con **una** partición (la que da ``CHANGES``) y reproducirla sin proyecto; lo mismo con la capa de marcas y el recinto
    elegido (esta clase: ``CHANGES`` vacío), con el recinto de las máscaras de la 012, con una capa dibujada reparada y con hallazgos (las clases que la heredan, con otro ``CHANGES``).

    Una partición por clase y por versión (``FreezeThreePartitionsTest`` prueba tres en una misma versión): una cifra vigente es la última de su clave y su ámbito en la versión
    (``core.provenance.lineage.figures_in``) y el ámbito de las cifras de las fases lleva el código de la partición (ajuste previo de la T29, hallazgo de la T28)."""

    CHANGES: dict[str, Any] = {}
    OUTSIDE = False
    """Con una marca más **fuera del recinto**: se avisa y se ignora (T27), así que la partición lleva su capa de hallazgos."""
    revision: str
    uid: str
    code: str
    original: dict[tuple[str, str], float]
    digest: dict[str, tuple[Any, ...]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        label = cls.__name__.lower()
        cls.marks, cls.enclosure, cls.drawn = f"gis_fea_marcas_{label}", f"gis_fea_recinto_{label}", f"gis_fea_dibujada_{label}"
        cls.place(pp.Layer(cls.enclosure, "polygon", (polygon_entity(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("Recinto",),)))
        items = five_polygons()
        if cls.OUTSIDE:
            items.append((polygon_entity(pdata.rect_ring(500.0, 500.0, 520.0, 520.0)), "Fuera", 6, "", 1, 0, 0.5))
        cls.place(marks_layer(cls.marks, items))
        drawn = pdata.drawn_layer()
        cls.place(marks_layer(cls.drawn, [(polygon_entity(phase.ring), phase.name, number, "explotación", 1, 0, phase.area_field_m2)
                                          for number, phase in enumerate(drawn.phases, start=1)]))
        changes = {"layer": cls.marks, "enclosure_layer": cls.enclosure, **{key: (cls.drawn if value == "{drawn}" else value) for key, value in cls.CHANGES.items()}}
        cls.serial += 1
        cls.code = f"f{cls.serial:02d}"
        cls.declare_rules(cls.code, RULES)
        calculation = phases_store.calculate(phases_store.prepare_phases(cls.project, request_of(cls.code, **changes), version=cls.v1.code))
        cls.clock.advance(minutes=1)
        created = phases_store.create_phases(cls.project, calculation)
        cls.uid = created.operation_uid
        with cls.project.read() as conn:
            cls.original = {(key, scope): value for key, scope, value in conn.execute("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", (cls.uid,))}
        cls.digest = cls.read_tables(cls.code)
        cls.clock.advance(minutes=1)
        cls.revision = str(drain(freeze.freeze_steps(cls.project, cls.v1.uid, reason="Entrega de las fases")).frozen.uid)
        cls.clock.advance(minutes=1)

    @classmethod
    def read_tables(cls, code: str) -> dict[str, tuple[Any, ...]]:
        found: dict[str, tuple[Any, ...]] = {}
        with cls.project.read() as conn:
            for family in TABLES:
                table = f"res_{family}_{code}_v01"
                if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone():
                    found[family] = tuple(tuple(bytes(item) if isinstance(item, (bytes, memoryview)) else item for item in row) for row in conn.execute(f'SELECT * FROM "{table}" ORDER BY fid'))
        return found

    def reproduce_frozen(self) -> Any:
        return drain(reproduce.reproduce_steps(self.project, self.revision))

    def assert_reproduced(self, report: Any) -> None:
        """Lo congelado de la partición se reprodujo: sus capas con el mismo hash y sus cifras **bit a bit**, y nada «no reproducible»."""
        test = self
        test.assertEqual(report.not_reproducible, ())
        mine = [check for check in report.outputs if check.operation_uid == self.uid]
        test.assertTrue({"phases", "phase_vertices"} <= {check.role for check in mine}, [check.role for check in mine])
        test.assertTrue(all(check.same for check in mine), [(check.role, check.same) for check in mine])
        found = {(check.key, figures_mod.scope_json(check.scope)): check.reproduced for check in report.figures if check.operation_uid == self.uid}
        test.assertEqual(found, self.original, "las cifras, bit a bit")
        test.assertTrue(all(check.tolerance == provenance.FIGURE_TOLERANCE for check in report.figures))
        test.assertTrue(report.matches)

    def test_a_reproducing_the_frozen_revision_gives_the_same_tables_and_figures_without_writing(self) -> None:
        """RF-022-25, RF-009-11, RF-009-07 (CE-022-01): reproducir V01.r1 **sin proyecto** —con la capa de marcas o la dibujada, el recinto (la capa elegida o la geometría compilada de las máscaras de
        la 012) y las seis reglas congeladas— da de la partición el **mismo hash** de sus capas (fases, vértices y, si las hay, hallazgos) y **las mismas cifras bit a bit** dentro de la tolerancia del
        tipo (10⁻⁹ relativo), sin escribir nada en el proyecto (ni ficheros ni el contador de cambios ni las operaciones)."""
        case: Any = self
        before = (files(case.root, skip=(), skip_dirs=("cache",)), change_counter(case.root), case.query("SELECT uid, status FROM gb_operation ORDER BY rowid"))
        report = self.reproduce_frozen()
        case.assertEqual((files(case.root, skip=(), skip_dirs=("cache",)), change_counter(case.root), case.query("SELECT uid, status FROM gb_operation ORDER BY rowid")), before)
        self.assert_reproduced(report)

    def test_b_what_is_frozen_does_not_change_when_the_rule_or_the_layer_change_later(self) -> None:
        """RF-022-25, RF-009-07, RF-008-24: congelada V01.r1, cambiar una regla y la geometría de una marca (o de una fase dibujada) deja obsoleta la partición **en la revisión abierta** con las dos
        causas, «Recalcular lo obsoleto» la rehace en V01.r2 con el mismo código y **lo congelado no cambia**: las cifras de la operación de V01.r1 son las mismas filas, y reproducirla da otra vez
        lo mismo bit a bit, aunque la capa viva ya tenga el contenido nuevo."""
        case: Any = self
        before = case.query("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ? ORDER BY key, scope", self.uid)
        layer = self.drawn if self.CHANGES.get("mode") == "repair" else self.marks
        case.change_rule(self.code, "dilation_m", 25.0)
        case.edit_layer(layer, move=(0, 0.0, 5.0))
        case.assertEqual(case.stale_causes(self.uid), {(PARAMETER, params.phase_key(self.code, "dilation_m")), (DATASET, layer)})
        (new,) = case.recompute_all()
        state = case.operation(new)
        case.assertEqual((state["status"], state["supersedes_uid"], state["settings"]["code"]), ("done", self.uid, self.code))
        case.assertNotEqual(state["revision_uid"], case.operation(self.uid)["revision_uid"], "la operación nueva es de la revisión abierta, no de la congelada")
        case.assertEqual(case.query("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ? ORDER BY key, scope", self.uid), before, "las cifras de lo congelado no cambian")
        case.assertNotEqual(self.read_tables(self.code), self.digest, "la capa viva sí tiene el contenido nuevo")
        self.assert_reproduced(self.reproduce_frozen())
        case.assertEqual(case.stale_operations(), set())

    def test_c_reproducing_refuses_what_is_not_a_phases_operation(self) -> None:
        """RF-009-11: la función de reproducir de ``res.phases`` solo reproduce una ``ReproduceRequest`` de su tipo (``TypeError``, ``ValueError``): ya no dice «aún no»."""
        case: Any = self
        with case.assertRaises(TypeError):
            res_reproduce.reproduce_phases("petición")
        with case.assertRaises(ValueError):
            res_reproduce.reproduce_phases(reproduce.ReproduceRequest("res.volume", {}, (), {}, ".", None))  # type: ignore[arg-type]


class FreezeThreePartitionsTest(PhasesCase):
    """RF-022-25, RF-009-07, RF-009-11 (ajuste previo de la T29, hallazgo de la T28): **tres particiones en una misma versión** —con fases de igual nombre— conservan cada una sus cifras al
    congelar la revisión y al reproducirla, porque el ámbito de las cifras lleva el código de la partición."""

    def test_the_figures_of_three_partitions_of_a_version_are_frozen_and_reproduced_each(self) -> None:
        """Tres particiones en V01 (las mismas marcas, con otro código y otro recinto cada una), congelar V01 y reproducir: **cada** operación recupera todas sus cifras, bit a bit, y la revisión
        conserva las de las tres (antes solo las de la última: una cifra vigente es la última de su clave y su ámbito)."""
        marks, enclosure = self.new_layers("tres")
        made = [self.made(layer=marks, enclosure_layer=enclosure) for _ in range(3)]
        uids = [created.operation_uid for _code, _calculation, created in made]
        self.assertEqual(len(set(uids)), 3)
        original = {uid: {(key, scope): value for key, scope, value in self.query("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", uid)} for uid in uids}
        self.assertTrue(all(original.values()))
        self.clock.advance(minutes=1)
        revision = str(drain(freeze.freeze_steps(self.project, self.v1.uid, reason="Entrega de tres particiones")).frozen.uid)
        report = drain(reproduce.reproduce_steps(self.project, revision))
        self.assertEqual(report.not_reproducible, ())
        for uid in uids:
            found = {(check.key, figures_mod.scope_json(check.scope)): check.reproduced for check in report.figures if check.operation_uid == uid}
            self.assertEqual(found, original[uid], "las cifras de cada partición, bit a bit")
        self.assertTrue(report.matches)


class FreezeTwoPartitionsTest(PhasesCase):
    """RF-022-25, RF-009-07, RF-009-11 (T52, hallazgo A-3 de la verificación única): **dos particiones de una misma versión con fases del mismo nombre y de distinta geometría** no se pisan las
    cifras: cada una conserva las suyas en lo vigente, en lo congelado y al reproducirlo (la de ``FreezeThreePartitionsTest`` usa las mismas marcas y, por tanto, las mismas cifras)."""

    def test_two_partitions_with_phases_of_the_same_name_do_not_overwrite_each_others_figures(self) -> None:
        """Dos particiones en V01 con las **mismas** cinco fases (nombres) y la geometría de una marca movida en la segunda, de modo que las áreas de las fases difieren: las cifras vigentes de la
        versión son las de las dos (cada una en su ámbito ``{"partition": código, "phase": nombre}``), la revisión congelada las conserva, reproducirla da **cada** cifra bit a bit en su partición y
        recalcular una de las dos después de congelar no toca la otra."""
        marks_a, enclosure_a = self.new_layers("dos_a")
        marks_b, enclosure_b = self.new_layers("dos_b")
        self.edit_layer(marks_b, move=(0, 0.0, 6.0))
        (code_a, calc_a, made_a), (code_b, calc_b, made_b) = (self.made(layer=marks_a, enclosure_layer=enclosure_a), self.made(layer=marks_b, enclosure_layer=enclosure_b))
        self.assertNotEqual(code_a, code_b)
        names = {line.name for line in calc_a.phases}
        self.assertEqual(names, {line.name for line in calc_b.phases}, "las mismas fases en las dos particiones")
        area_a, area_b = ({line.name: line.area_m2 for line in calc.phases} for calc in (calc_a, calc_b))
        self.assertNotEqual(area_a, area_b, "la geometría movida cambia el área de alguna fase")
        original = {uid: self.figures_of(uid) for uid in (made_a.operation_uid, made_b.operation_uid)}
        self.assertEqual(original[made_a.operation_uid], figures_dict(calc_a))
        self.assertEqual(original[made_b.operation_uid], figures_dict(calc_b))
        self.assertTrue(set(original[made_a.operation_uid]).isdisjoint(original[made_b.operation_uid]), "ningún (clave, ámbito) se comparte entre las dos particiones")

        def by_partition(records: Any) -> dict[tuple[str, str, str], float]:
            return {(record.key, str(record.scope.get("partition")), str(record.scope.get("phase", ""))): record.value for record in records if record.key == "res.phase_area_m2"}

        wanted = {("res.phase_area_m2", code, name): value for code, areas in ((code_a, area_a), (code_b, area_b)) for name, value in areas.items()}
        with self.project.read() as conn:
            self.assertEqual(by_partition(versions_read.version_figures(conn, self.v1.uid, frozen=False)), wanted, "lo vigente de la versión: las de las dos particiones")
        self.clock.advance(minutes=1)
        revision = str(drain(freeze.freeze_steps(self.project, self.v1.uid, reason="Entrega de dos particiones")).frozen.uid)
        with self.project.read() as conn:
            self.assertEqual(by_partition(versions_read.version_figures(conn, self.v1.uid)), wanted, "lo congelado: las de las dos particiones")
        report = drain(reproduce.reproduce_steps(self.project, revision))
        self.assertEqual(report.not_reproducible, ())
        for uid, figures in original.items():
            found = {(check.key, figures_mod.scope_json(check.scope)): check.reproduced for check in report.figures if check.operation_uid == uid}
            self.assertEqual(found, figures, "las cifras de cada partición, bit a bit")
        self.assertTrue(report.matches)
        self.edit_layer(marks_b, move=(1, 6.0, 0.0))
        (new_b,) = self.recompute_all()
        self.assertEqual(self.figures_of(made_a.operation_uid), original[made_a.operation_uid], "la otra partición no cambia")
        self.assertNotEqual(self.figures_of(new_b), original[made_b.operation_uid])
        with self.project.read() as conn:
            self.assertEqual(by_partition(versions_read.version_figures(conn, self.v1.uid)), wanted, "lo congelado no cambia con lo recalculado")


class FreezeOldScopeTest(PhasesCase):
    """RF-022-25, RF-009-11 (T52): lo congelado con el ámbito anterior a la T29 (sin el código de la partición); su propia clase porque deja una operación de ese ámbito en la versión."""

    def test_a_revision_frozen_with_the_scope_without_partition_is_reported_as_not_matching(self) -> None:
        """RF-022-25, RF-009-11: lo congelado antes de T29 (cifras de fase **sin** el código de la partición en su ámbito; lo congelado es inmutable y no se reescribe) no se reproduce en silencio: la
        reproducción da cada una de esas cifras como distinta, con su causa (no hay cifra con ese ámbito), y ``matches`` es falso; las capas de la partición sí se reproducen con el mismo hash."""
        real = phases_store.phase_figures

        def without_partition(calculation: Any) -> Any:
            return tuple(dataclasses.replace(spec, scope={name: value for name, value in spec.scope.items() if name != "partition"}) for spec in real(calculation))

        marks, enclosure = self.new_layers("antigua")
        with mock.patch.object(phases_store, "phase_figures", without_partition):
            _code, _calculation, made = self.made(layer=marks, enclosure_layer=enclosure)
        self.clock.advance(minutes=1)
        revision = str(drain(freeze.freeze_steps(self.project, self.v1.uid, reason="Entrega con el ámbito anterior")).frozen.uid)
        report = drain(reproduce.reproduce_steps(self.project, revision))
        mine = [check for check in report.figures if check.operation_uid == made.operation_uid]
        self.assertTrue(mine)
        self.assertTrue(all(not check.same and check.reproduced is None for check in mine), "ninguna cifra del ámbito anterior se da por reproducida")
        self.assertTrue(all("partition" not in check.scope for check in mine))
        self.assertTrue(all(check.same for check in report.outputs if check.operation_uid == made.operation_uid), "las capas sí se reproducen")
        self.assertFalse(report.matches)


class FreezeLimitsTest(FreezeLayerTest):
    """Las marcas y el recinto por defecto: el perímetro de actuación ∩ el límite legal compilados de la 012 (la geometría compilada es una entrada congelada, papel ``limits``)."""

    CHANGES = {"enclosure_layer": None}

    def test_d_the_compiled_limits_are_a_frozen_input_with_their_role(self) -> None:
        """RF-022-25, ADR-0028: la operación consume, además de las tres máscaras de la 012, el dato de los polígonos compilados con su papel (``limits``): es lo que se congela y de lo que se
        reproduce el recinto (las máscaras no llevan la geometría)."""
        consumed = self.inputs_of(self.uid)
        self.assertEqual(consumed[provenance.PHASES_LIMITS_ROLE], "gis_mskg")
        self.assertEqual(consumed[provenance.PHASES_MARKS_ROLE], self.marks)


class FreezeFindingsTest(FreezeLayerTest):
    """Una partición con hallazgos (una marca fuera del recinto, que se avisa y se ignora): su tercera capa, ``res_pfn_``, también se recalcula y se reproduce."""

    OUTSIDE = True

    def test_d_the_findings_layer_is_written_recomputed_and_reproduced(self) -> None:
        """RF-022-25, RF-022-03, RF-009-11: la partición lleva su capa de hallazgos (papel ``phase_findings``) y reproducir V01.r1 la da con el mismo hash, como las otras dos."""
        self.assertEqual(self.outputs_of(self.uid).keys(), {"phases", "phase_vertices", "phase_findings"})
        report = self.reproduce_frozen()
        self.assertEqual({check.role: check.same for check in report.outputs if check.operation_uid == self.uid}, {"phases": True, "phase_vertices": True, "phase_findings": True})
        self.assertIn("pfn", self.read_tables(self.code))


class FreezeRepairTest(FreezeLayerTest):
    """Una capa dibujada reparada (modo ``repair``)."""

    CHANGES = {"layer": "{drawn}", "mode": "repair", "area_field": "nota"}


if __name__ == "__main__":
    unittest.main()
