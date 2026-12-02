# SPDX-License-Identifier: GPL-3.0-or-later
"""Recalcular y reproducir los avances: la obsolescencia con su causa, «Recalcular lo obsoleto», el contorno fijado a mano, congelar y reproducir bit a bit (spec 022, T32; HU-022-2 y HU-022-3; RF-022-09, 14 y 25;
CE-022-04; RF-008-24 y RF-008-26; RF-009-05, RF-009-07 y RF-009-11; plan 022 §2.1, §5.2.3 y §5.3.2; ADR-0034; ADR-0013, ADR-0025, ADR-0026).

Sobre el proyecto de la cantera de ``milestone_advance_create`` (rejilla de 2 m, V01 con su partición de fases, el plan de 4 periodos × 2 frentes 50/50 con relleno, escombrera y restauración) y con
``res.advances`` registrado con su función **real** de recalcular (``reserves.store.recompute_run``, la que registra ``bl``) y de reproducir (``reserves.reproduce``). Lo que se comprueba:

- **CE-022-04 con proyecto** (:class:`RecomputeTest`): cambiar la producción, la duración de un periodo, una superficie de entrada, una densidad o la columna de materiales deja obsoletos
  las fechas, los avances, las superficies y las cifras **con su causa**; «Recalcular lo obsoleto» los repite sustituyendo a la operación anterior **con el mismo código** y las mismas capas, con lo que da
  hoy el cálculo desde cero, y **lo congelado no cambia**; cambiar un K **no** la deja obsoleta (P-8: solo lo hará ``res.advance_tonnage``, T33); un recálculo que ya no se puede crear no toca la anterior.
- **El contorno fijado a mano sobre la propia capa propuesta** (:class:`FixTest`, RF-022-14): lo que decide la tarea (véase ``reserves.advance_recompute``) es que **recalcular** toma como fijados los
  contornos de ``res_apx_`` cuya geometría ya no es la que escribió la operación; ese avance da su diferencia con el objetivo, el contorno no se mueve y los posteriores se recalibran. Da lo mismo que
  usar esa geometría como capa de contornos fijados de otro plan (el camino de la T31), y el contorno se conserva en recálculos posteriores.
- **Congelar y reproducir bit a bit** (:class:`FreezeTest`): reproducir V01.r1 sin proyecto da el mismo hash de cada rejilla y de cada capa y las mismas cifras (dos planes en una versión no se pisan las cifras
  al congelar) y lo congelado no cambia cuando la producción o una superficie cambian después; con contornos fijados (de una capa y a mano) también.
- **Lo puro** (:class:`PureTest`): los avances fijados a mano en los ajustes de la operación son JSON exacto; los tipos que aún no tienen comportamiento son solo los de la T33.

**Paso «hito» (T63; B-2, DIFF-022g; plan 022 §7.4, errata del 28/11/2026):** esta prueba con proyecto era ``test_advance_reproduce.py`` y pasó a ``milestone_advance_reproduce.py``: el «verde» (``tools/check.py``) no la descubre y la ejecuta el paso «hito» de ``--completo`` (la publicación lo pide siempre), para que el coste de la 022 en el «verde» no pase de ≈ +15 s. Se conservan todas sus pruebas y las citas de sus requisitos. Lo que no necesita proyecto (PureTest (sin proyecto)) se quedó en ``test_advance_reproduce.py``, en el «verde».
"""

from __future__ import annotations

import dataclasses
import json
import sqlite3
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import phases_project as pp
from tests.support import plan_data as pdata
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.versions_fixtures import change_counter, files
from tests.unit.gis.masks.test_declared_blocked import core_operations_registered
from tests.unit.reserves import milestone_advance_create as create_tests
from tests.unit.reserves import milestone_advance_prepare as prep

advance_create = import_geoblender("reserves.advance_create")
advance_recompute = import_geoblender("reserves.advance_recompute")
advance_run = import_geoblender("reserves.advance_run")
advance_store = import_geoblender("reserves.advance_store")
materials = import_geoblender("reserves.materials")
messages = import_geoblender("reserves.messages")
model = import_geoblender("reserves.plan_model")
params = import_geoblender("reserves.params")
polygons_mod = import_geoblender("reserves.polygons")
provenance = import_geoblender("reserves.provenance")
res_reproduce = import_geoblender("reserves.reproduce")
res_store = import_geoblender("reserves.store")
core_params = import_geoblender("core.params")
core_ops = import_geoblender("core.provenance.operations")
core_recompute = import_geoblender("core.provenance.recompute")
dataset_registry = import_geoblender("core.datasets.registry")
external = import_geoblender("core.datasets.external")
figures_mod = import_geoblender("core.provenance.figures")
freeze = import_geoblender("core.versions.freeze")
gwkb = import_geoblender("core.gpkg.wkb")
reproduce = import_geoblender("core.versions.reproduce")
stale = import_geoblender("core.provenance.stale")

PARAMETER = "parameter_changed"
DATASET = "dataset_changed"
PERIODS = ("a1", "a2", "a3", "a4")
FRONTS = ("f1", "f2")


def drain(steps: Iterator[Any]) -> Any:
    """Los pasos de ``steps`` hasta el final: lo último que llevó un ``Progress`` en ``result``."""
    found = None
    for step in steps:
        found = step.result if step.result is not None else found
    return found


def recompute_function(request: Any) -> Any:
    """La función de recálculo de ``res.advances`` que registra ``bl``: ``reserves.store.recompute_run`` con sus pasos avanzados hasta el final."""
    handle, steps = res_store.recompute_run(request)
    drain(steps)
    return handle


def figures_dict(calculation: Any) -> dict[tuple[str, str], float]:
    """Las cifras de ``calculation`` como las guarda el proyecto: (clave, ámbito en JSON) → valor."""
    return {(item.key, figures_mod.scope_json(item.scope)): item.value for item in advance_create.plan_figures(calculation)}


class AdvancesCase(create_tests.CreateCase):
    """El proyecto de ``milestone_advance_create`` con ``res.advances`` registrado con su recálculo y su reproducción reales y las ayudas de las historias. Cada prueba crea sus planes, con su código y sus valores,
    y **deja el proyecto sin nada obsoleto** (las pruebas de una clase comparten el proyecto)."""

    @classmethod
    def recompute_functions(cls) -> Any:
        return {provenance.ADVANCES: recompute_function}

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(core_operations_registered())

    def setUp(self) -> None:
        super().setUp()
        self.assertEqual(self.stale_operations(), set(), "cada prueba parte de un proyecto sin nada obsoleto")

    # --- Ayudas ----------------------------------------------------------------------------------------------------------------

    plans: dict[str, Any] = {}
    """Los planes de la clase, **todos guardados antes de crear los avances de ninguno**: guardar un plan reescribe las cuatro tablas ``res_plan*`` (de todos los planes del proyecto) y dejaría obsoletos
    los avances que ya los consumieron."""

    @classmethod
    def store_plans(cls, *labels: str) -> None:
        probe = cls.blank()
        cls.plans = {label: probe.plan_of() for label in labels}

    def made(self, label: str) -> tuple[Any, Any]:
        """Los avances del plan ``label`` (de :meth:`store_plans`) creados en V01: el plan y lo creado."""
        plan = self.plans[label]
        return plan, self.create(self.calculate(plan, folder=self.folder(f"made_{label}")))

    def stale_operations(self) -> set[str]:
        """Las operaciones obsoletas **sin sustituir** (la caché ``gb_stale`` de la 008 también lista las ya sustituidas) y que se pueden repetir: no cuenta la anotación de una edición hecha fuera de Geoblender
        (``core.external_edit_version``: una operación a mano, no repetible, que queda para revisar cuando cambia lo que leía la que escribió lo editado)."""
        return {uid for (uid,) in self.rows("SELECT s.item_uid FROM gb_stale AS s JOIN gb_operation AS o ON o.uid = s.item_uid WHERE s.item_kind = 'operation' AND o.superseded_by IS NULL "
                                           "AND o.op_type NOT LIKE 'core.external_edit%'")}

    def stale_outputs(self, uid: str) -> set[str]:
        """Los nombres de los datos que escribió la operación ``uid`` y están obsoletos."""
        return {name for (name,) in self.rows(
            "SELECT d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid JOIN gb_stale AS s ON s.item_uid = d.uid AND s.item_kind = 'dataset' "
            "WHERE io.operation_uid = ? AND io.direction = 'out'", uid)}

    def request_for(self, uid: str) -> Any:
        """Lo que recibe ``bl`` para recalcular la operación ``uid``: su tipo, sus ajustes y su versión."""
        ((op_type, settings),) = self.rows("SELECT op_type, settings FROM gb_operation WHERE uid = ?", uid)
        return core_recompute.RecomputeRequest(self.project, uid, op_type, json.loads(settings), (), (), version=self.v1.uid)

    def recompute_all(self) -> list[str]:
        """«Recalcular lo obsoleto» de V01 (de la 008): las operaciones nuevas, en orden; ninguna unidad falla."""
        self.clock.advance(minutes=1)
        outcome = drain(core_recompute.recompute_steps(self.project))
        self.assertEqual([result.status for result in outcome.results], [core_recompute.UnitStatus.DONE] * len(outcome.results), [result.reason for result in outcome.results])
        return [str(uid) for result in outcome.results for uid in result.operations]

    def recompute_by_hand(self, uid: str) -> str:
        """Repite la operación ``uid`` a mano (``recompute_run``, lo que hace «Recalcular» sobre un plan): el uid de la nueva."""
        self.clock.advance(minutes=1)
        return str(recompute_function(self.request_for(uid)).uid)

    def operation(self, uid: str) -> dict[str, Any]:
        (row,) = self.rows("SELECT op_type, status, settings, revision_uid, supersedes_uid, superseded_by FROM gb_operation WHERE uid = ?", uid)
        return {"op_type": row[0], "status": row[1], "settings": json.loads(row[2]), "revision_uid": row[3], "supersedes_uid": row[4], "superseded_by": row[5]}

    def figures_by_key(self, uid: str) -> dict[tuple[str, str], float]:
        return {(key, scope): value for key, scope, value in self.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", uid)}

    def results_of(self, uid: str) -> dict[tuple[str, str], dict[str, Any]]:
        """Por frente y periodo, lo que anotó la operación: posición, lo alcanzado, el objetivo y la diferencia."""
        found: dict[tuple[str, str], dict[str, Any]] = {}
        for key, value, _unit, _kind, scope in self.figures_of(uid):
            if key.startswith("res.advance_") and "front" in scope:
                found.setdefault((scope["front"], scope["advance"]), {})[key.removeprefix("res.advance_")] = value
        return found

    def oracle(self, plan: Any, label: str, **changes: Any) -> tuple[Any, dict[tuple[str, str], float]]:
        """Lo que da hoy, desde cero, el cálculo del plan (sin pasar por el recálculo): el cálculo (sus temporales ya borrados) y sus cifras."""
        calculation = advance_run.advance_calculate(self.prepare(plan, restored=prep.dataset("restaurada_media"), **changes), directory=self.folder(f"oracle_{label}"))
        found = figures_dict(calculation)
        calculation.discard()
        return calculation, found


class RecomputeTest(AdvancesCase):
    """RF-022-09, RF-022-25, CE-022-04, RF-008-24, RF-008-26: lo que deja obsoletos unos avances y lo que repite «Recalcular lo obsoleto»."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.store_plans("production", "years", "swell", "same", "failing")

    def test_changing_the_production_leaves_dates_advances_surfaces_and_figures_stale_with_its_cause_and_recomputing_repeats_them(self) -> None:
        """RF-022-09, RF-022-25, CE-022-04 con proyecto: cambiar la producción deja obsoletos **las fechas, los avances, las superficies y las cifras** con **su causa** (el parámetro) y es lo único
        que «Recalcular lo obsoleto» repite: una operación ``res.advances`` nueva en la revisión abierta de la versión que sustituye a la anterior **con el mismo código** y los mismos ajustes, **las mismas
        capas y superficies** (los mismos nombres) con el contenido de hoy —bit a bit el del cálculo desde cero— y las cifras de hoy; los objetivos y lo alcanzado cambian como corresponde; no escribe ningún
        parámetro y la operación sustituida conserva sus cifras."""
        plan, created = self.made("production")
        old = created.operation_uid
        key = params.plan_key(plan.code, "production_t")
        before = (self.figures_by_key(old), self.outputs(old), self.operation(old)["settings"])
        self.assertEqual(self.stale_causes(old), set())
        self.change_parameter(key, 150000.0)
        self.assertEqual(self.stale_causes(old), {(PARAMETER, key)})
        self.assertEqual(self.stale_operations(), {old})
        self.assertEqual({name for name, _role in self.outputs(old)}, self.stale_outputs(old), "todas las superficies, tablas y capas del plan quedan obsoletas con la operación")
        with self.project.read() as conn:
            self.assertIn("obsoleto", str(stale.item_text(conn, "operation", old)).lower())
        self.assertEqual(self.recompute_plan(), [("res.advances",)])
        wanted_calculation, wanted = self.oracle(plan, "prod")
        parameters = self.rows("SELECT key, scope, scope_uid, rev FROM gb_parameter ORDER BY rowid")
        (new,) = self.recompute_all()
        state = self.operation(new)
        self.assertEqual((state["op_type"], state["status"], state["supersedes_uid"]), ("res.advances", "done", old))
        self.assertEqual(state["revision_uid"], self.operation(old)["revision_uid"])
        self.assertEqual(self.operation(old)["superseded_by"], new)
        self.assertEqual({name: value for name, value in state["settings"].items() if name != "sha256"}, {name: value for name, value in before[2].items() if name != "sha256"})
        self.assertEqual(sorted(self.outputs(new)), sorted(self.outputs(old)), "las mismas capas y superficies, el mismo código")
        self.assertEqual(self.figures_by_key(new), wanted)
        for item in wanted_calculation.outcome.grids:
            family = "exc" if item.role == "excavation" else "mdt"
            self.assertEqual(self.dataset(f"res_{family}_{plan.code}_{item.period}").content_sha256, item.digest.content_sha256, f"{family} {item.period}, bit a bit")
        for period in PERIODS:
            self.assertNotEqual(self.figures_by_key(new)[("res.advance_target_t", figures_mod.scope_json({"plan": plan.code, "front": "f1", "advance": period}))],
                                before[0][("res.advance_target_t", figures_mod.scope_json({"plan": plan.code, "front": "f1", "advance": period}))])
        self.assertEqual(self.rows("SELECT key, scope, scope_uid, rev FROM gb_parameter ORDER BY rowid"), parameters, "recalcular no escribe ni cambia ningún parámetro")
        self.assertEqual(self.stale_operations(), set())
        self.assertEqual(self.figures_by_key(old), before[0], "las cifras de la operación sustituida no cambian")

    def test_changing_the_duration_of_a_period_moves_the_dates(self) -> None:
        """RF-022-09, RF-022-25, CE-022-04: cambiar la duración de un periodo (de 1 a 1,5 años) deja obsoletos los avances con su causa y recalcular da las **fechas** de hoy (la de fin del periodo y de los que le
        siguen, y los años) y las posiciones del cálculo desde cero."""
        plan, created = self.made("years")
        old = created.operation_uid
        key = params.period_key(plan.code, "a2", "years")
        was = self.figures_by_key(old)
        end_a2 = ("res.advance_end_date", figures_mod.scope_json({"plan": plan.code, "advance": "a2"}))
        self.change_parameter(key, 1.5)
        self.assertEqual(self.stale_causes(old), {(PARAMETER, key)})
        _calculation, wanted = self.oracle(plan, "years")
        (new,) = self.recompute_all()
        now = self.figures_by_key(new)
        self.assertEqual(now, wanted)
        self.assertNotEqual(now[end_a2], was[end_a2])
        self.assertAlmostEqual(now[end_a2] - was[end_a2], 0.5 * 365.25, delta=1.0, msg="la fecha de fin es un día entero")
        self.assertEqual(now[("res.advance_years", figures_mod.scope_json({"plan": plan.code, "advance": "a2"}))], 1.5)
        self.change_parameter(key, 1.0)
        self.recompute_all()

    def test_changing_a_swell_factor_does_not_leave_the_advances_stale(self) -> None:
        """RF-022-25, ADR-0034 §4, P-8: cambiar un K **no** deja obsoleta la operación de los avances (ni la repite «Recalcular lo obsoleto»): ninguna de sus claves es un K y su geometría, su calibración y
        sus superficies no dependen de él; solo lo hará ``res.advance_tonnage`` (T33)."""
        plan, created = self.made("swell")
        uid = created.operation_uid
        key = params.swell_key(pdata.COLUMN[0].code)
        read = {name for (name,) in self.rows("SELECT key FROM gb_operation_param WHERE operation_uid = ?", uid)}
        self.assertNotIn(key, read)
        self.assertFalse([name for name in read if name.endswith(".swell")])
        self.change_parameter(key, pdata.COLUMN[0].swell + 0.2)
        self.addCleanup(self.change_parameter, key, pdata.COLUMN[0].swell)
        self.assertEqual(self.stale_causes(uid), set())
        self.assertEqual(self.stale_operations(), set())
        self.assertEqual(self.recompute_plan(), [])

    def test_recomputing_without_changing_anything_gives_the_same_tables_and_grids(self) -> None:
        """RF-022-25, RF-015-02: repetir la operación **a mano** (``recompute_run``) sin haber cambiado nada es una operación nueva que sustituye a la anterior con los mismos ajustes, las mismas entradas, **las
        mismas superficies y tablas bit a bit** y las mismas cifras; sin contornos fijados a mano (la capa propuesta no se editó) no anota ninguno."""
        plan, created = self.made("same")
        old = created.operation_uid
        before = (self.figures_by_key(old), [(name, self.dataset(name).content_sha256) for name, _role in self.outputs(old)], self.inputs(old), self.operation(old)["settings"])
        new = self.recompute_by_hand(old)
        self.assertNotEqual(new, old)
        self.assertEqual((self.operation(new)["supersedes_uid"], self.operation(new)["status"]), (old, "done"))
        self.assertEqual(self.figures_by_key(new), before[0])
        self.assertEqual([(name, self.dataset(name).content_sha256) for name, _role in self.outputs(new)], before[1])
        self.assertEqual(self.inputs(new), before[2])
        wanted, found = (dict(item, sha256={key: value for key, value in item["sha256"].items() if key != "plan"}) for item in (before[3], self.operation(new)["settings"]))
        self.assertEqual(found, wanted, "los mismos ajustes y el mismo hash de lo leído, salvo el del plan: al crear los avances aún no tenía las filas de los valores por defecto que escribe «Crear»")
        self.assertNotIn("fixed", self.operation(new)["settings"])
        self.assertEqual(self.stale_operations(), set())

    def test_a_recompute_that_can_no_longer_be_created_is_rejected_and_leaves_the_previous_one(self) -> None:
        """RF-022-13, RF-022-25: con una producción que ya no cabe (5 Mt/año: un frente agota su dominio) recalcular se rechaza con ``res.advance_not_creatable`` **sin tocar** la operación anterior (sigue hecha y sin
        sustituir, con sus superficies intactas) y la nueva queda «fallida» sin salidas; con la producción de antes todo vuelve a estar al día."""
        plan, created = self.made("failing")
        old = created.operation_uid
        key = params.plan_key(plan.code, "production_t")
        hashes = {name: self.dataset(name).content_sha256 for name, _role in self.outputs(old)}
        self.change_parameter(key, 5.0e6)
        with self.assertRaises(messages.ResError) as caught:
            recompute_function(self.request_for(old))
        self.assertEqual(caught.exception.code, "res.advance_not_creatable")
        self.assertEqual(self.operation(old)["status"], "done")
        self.assertIsNone(self.operation(old)["superseded_by"])
        self.assertEqual({name: self.dataset(name).content_sha256 for name, _role in self.outputs(old)}, hashes)
        failed = [uid for (uid,) in self.rows("SELECT uid FROM gb_operation WHERE supersedes_uid = ? AND status = 'failed'", old)]
        self.assertEqual(len(failed), 1)
        self.assertEqual(self.outputs(failed[0]), [])
        self.change_parameter(key, 100000.0)
        self.assertEqual(self.stale_operations(), set(), "con el valor de antes, la operación vuelve a estar al día")

    def test_no_type_of_the_022_is_left_without_behavior(self) -> None:
        """RF-022-25 (la trampa de las listas cerradas): ``res.advances`` ya no está entre los tipos **sin comportamiento** y, con T33, tampoco ``res.advance_tonnage``: la lista queda vacía y recalcular o
        reproducir el de las toneladas ya no dice «aún no» (lo rechaza por sus ajustes, antes de tocar el proyecto)."""
        self.assertEqual(sorted(set(provenance.WITHOUT_BEHAVIOR) & {"res.phases", "res.advances", "res.advance_tonnage"}), [])  # ninguno de la 022 (``res.balance``, de la 031, lo fue de la T02 a la T22)
        with self.assertRaises(ValueError) as caught:
            res_store.recompute_run(core_recompute.RecomputeRequest(self.project, "uid-1", provenance.ADVANCE_TONNAGE, {}, (), (), version=self.v1.uid))
        self.assertIn(provenance.ADVANCE_TONNAGE, str(caught.exception))
        with self.assertRaises(ValueError):
            res_reproduce.reproduce_advance_tonnage(reproduce.ReproduceRequest(provenance.ADVANCES, {}, (), {}, Path("trabajo"), None))  # type: ignore[arg-type]


class EveryInputTest(AdvancesCase):
    """RF-022-25, ADR-0034 §6: una superficie de entrada, una densidad y la columna de materiales dejan obsoletos los avances con su causa y recalcular los repite. Un solo plan (cada cambio es del proyecto y
    se repetiría en todos)."""

    def test_a_surface_a_density_and_the_column_leave_the_advances_stale_and_recomputing_repeats_them(self) -> None:
        """RF-022-25, CE-022-04: cambiar la superficie de partida (otro contenido), una densidad (de las que mueven las toneladas de la calibración) y la columna de materiales (una unidad con otro nombre) deja
        obsoletos los avances con su causa —el dato o el parámetro que cambió— y «Recalcular lo obsoleto» los repite con lo de hoy, cada vez con las cifras del cálculo desde cero."""
        self.store_plans("only")
        plan, created = self.made("only")
        uid = created.operation_uid
        steps = []
        start = prep.dataset("partida")
        steps.append(("la superficie de partida", (DATASET, start), lambda: fx.write_grids(self.project, [("partida", self.raster(np.full(self.grid.shape, 1101.0)))], message="Partida a 1.101 m")))

        def density() -> None:
            self.clock.advance(minutes=1)
            with self.project.write_transaction() as conn:
                core_params.ParameterStore(self.project).change(conn, params.density_key(pdata.COLUMN[-1].code), value=pdata.COLUMN[-1].density_t_m3 + 0.05, reason="Se cambia una densidad")

        steps.append(("una densidad", (PARAMETER, params.density_key(pdata.COLUMN[-1].code)), density))

        def column() -> None:
            with self.project.read() as conn:
                record = dataset_registry.get(conn, provenance.MATERIALS)
                found = materials.read_column(conn, record.locator)
            units = list(found.units)
            units[0] = dataclasses.replace(units[0], name=units[0].name + " (revisada)")
            self.clock.advance(minutes=1)
            handle = core_ops.begin_operation(self.project, provenance.EDIT_MATERIALS, settings={"units": len(units)}, executor="blender")
            res_store.save_materials(self.project, handle, materials.MaterialColumn(tuple(units)))

        steps.append(("la columna de materiales", (DATASET, provenance.MATERIALS), column))
        for label, cause, change in steps:
            with self.subTest(cambio=label):
                self.clock.advance(minutes=1)
                change()
                type(self).snapshot()
                self.assertIn(cause, self.stale_causes(uid), label)
                _calculation, wanted = self.oracle(plan, label.replace(" ", "_"))
                (uid_new,) = self.recompute_all()
                self.assertEqual(self.operation(uid_new)["supersedes_uid"], uid)
                self.assertEqual(self.figures_by_key(uid_new), wanted)
                self.assertEqual(self.stale_operations(), set())
                uid = uid_new


class FixTest(AdvancesCase):
    """RF-022-14, CE-022-04: el contorno de un avance corregido a mano sobre la capa propuesta de su propio plan. **En orden** (``test_a`` a ``test_d``): cada una parte de lo que dejó la anterior."""

    plan: Any
    first: str
    edited: dict[str, Any]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls.blank()
        cls.plan = probe.plan_of()
        cls.keep = create_tests.steps.tempfile.TemporaryDirectory(prefix="gbx-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.clock.advance(minutes=1)
        cls.first = advance_create.create_advances(cls.project, advance_run.advance_calculate(probe.prepare(cls.plan, restored=prep.dataset("restaurada_media")),
                                                                                              directory=Path(cls.keep.name) / "first")).operation_uid
        cls.layer = advance_create.declared.dataset_name("apx", cls.plan.code)
        cls.edited = {}

    def apx_rows(self) -> dict[tuple[str, str], tuple[int, Any]]:
        """(frente, periodo) → (fid, geometría decodificada) de la capa propuesta de V01."""
        return {(front, period): (fid, gwkb.decode_geometry(bytes(blob))) for fid, front, period, blob in self.rows(f'SELECT fid, frente, periodo, geom FROM "{self.layer}_v01" ORDER BY fid')}

    def edit_in_qgis(self, fid: int, polygons: list[list[np.ndarray]], moment: str) -> None:
        """Una edición de la geometría de la capa propuesta hecha **fuera de Geoblender** (QGIS: su propia conexión y su ``last_change``) y la comprobación de los datos que la ve."""
        table = f"{self.layer}_v01"
        blob = gwkb.encode_geometry("MULTIPOLYGON", polygons, 25830, False)
        conn = sqlite3.connect(self.project.database_path, isolation_level=None)
        try:
            conn.execute(f'UPDATE "{table}" SET geom = ? WHERE fid = ?', (blob, fid))
            conn.execute("UPDATE gpkg_contents SET last_change = ? WHERE table_name = ?", (moment, table))
        finally:
            conn.close()
        drain(external.external_check_steps(self.project))

    def test_a_editing_the_geometry_does_not_block_the_layer_and_recomputing_fixes_that_advance(self) -> None:
        """RF-022-14, CE-022-04, P-10: acortar a mano el contorno del avance A3 del frente F1 en la capa propuesta **no la bloquea** (queda vigente y editable); al **recalcular**, ese avance queda **fijado en
        el polígono que se edita**, da su diferencia con el objetivo (negativa: se acortó), **no se mueve** su contorno, **los posteriores se recalibran** para que el acumulado vuelva a su objetivo (F1 excava en
        el periodo A4 además lo que faltó en A3 y acaba en el mismo frente, dentro de la tolerancia) y el otro frente, F2, no cambia; los ajustes de la nueva operación **guardan el polígono fijado** (JSON exacto)."""
        rows = self.apx_rows()
        fid, found = rows[("f1", "a3")]
        was = self.results_of(self.first)
        xs = np.concatenate([np.asarray(ring)[:, 0] for polygon in found.coords for ring in polygon])
        west = float(xs.min())
        shrunk = [[np.column_stack([west + (np.asarray(ring)[:, 0] - west) * 0.7, np.asarray(ring)[:, 1]]) for ring in polygon] for polygon in found.coords]
        type(self).edited = {"fid": fid, "polygons": shrunk}
        self.edit_in_qgis(fid, shrunk, "2031-01-01T00:00:01.000Z")
        after = self.record(self.layer, self.v1)
        self.assertEqual(after.status.value, "current")
        self.assertTrue(after.qgis_editable)
        self.assertEqual(self.stale_operations(), set(), "editar lo que escribió la operación no la deja obsoleta: se repite al recalcular (RF-022-14)")
        new = self.recompute_by_hand(self.first)
        type(self).second = new
        state = self.operation(new)
        self.assertEqual((state["status"], state["supersedes_uid"]), ("done", self.first))
        now = self.results_of(new)
        self.assertLess(now[("f1", "a3")]["diff_pct"], -5.0)
        self.assertLess(now[("f1", "a3")]["reached_t"], was[("f1", "a3")]["reached_t"])
        noise_t = self.plan.effective_tolerance_pct / 100.0 * was[("f1", "a1")]["target_t"]  # la tolerancia de calibración, en toneladas de un periodo
        dug = {label: found[("f1", "a4")]["reached_t"] - found[("f1", "a3")]["reached_t"] for label, found in (("was", was), ("now", now))}
        shortfall = was[("f1", "a3")]["reached_t"] - now[("f1", "a3")]["reached_t"]
        self.assertGreater(dug["now"] - dug["was"], 10.0 * noise_t, "el avance posterior excava además lo que faltó, muy por encima del ruido de la calibración")
        self.assertAlmostEqual(dug["now"] - dug["was"], shortfall, delta=2.0 * noise_t)
        self.assertAlmostEqual(now[("f1", "a4")]["position_m"], was[("f1", "a4")]["position_m"], delta=0.1, msg="al mismo acumulado, el mismo frente (lo fijado queda dentro de su escalera)")
        self.assertLessEqual(abs(now[("f1", "a4")]["diff_pct"]), self.plan.effective_tolerance_pct + 1e-9)
        for period in PERIODS:
            self.assertEqual(now[("f2", period)], was[("f2", period)], "el otro frente no cambia")
        self.assertEqual({key for key in now if key[0] == "f1" and now[key]["diff_pct"] != was[key]["diff_pct"]} >= {("f1", "a3")}, True)
        fixed = state["settings"]["fixed"]
        self.assertEqual([(item["front"], item["period"]) for item in fixed], [("f1", "a3")])
        saved = [[np.asarray(ring, dtype=np.float64) for ring in polygon] for polygon in fixed[0]["polygons"]]
        wanted = [[np.asarray(ring)[:-1] if np.array_equal(np.asarray(ring)[0], np.asarray(ring)[-1]) else np.asarray(ring) for ring in polygon] for polygon in shrunk]
        self.assertEqual(len(saved), len(wanted))
        for got, expected in zip(saved, wanted, strict=True):
            for ring_got, ring_expected in zip(got, expected, strict=True):
                np.testing.assert_array_equal(ring_got, ring_expected)

    def test_b_it_gives_the_same_as_using_that_geometry_as_the_fixed_contours_layer_of_another_plan(self) -> None:
        """RF-022-14, CE-022-04: lo que da recalcular con el contorno editado es **lo mismo** que preparar el plan con esa geometría como capa de contornos fijados (el camino de la T31): las mismas
        posiciones, lo alcanzado, el objetivo y qué avance está fijado, bit a bit."""
        fixed = self.operation(self.second)["settings"]["fixed"][0]
        rings = tuple(tuple(np.vstack([np.asarray(ring, dtype=np.float64), np.asarray(ring, dtype=np.float64)[:1]]) for ring in polygon) for polygon in fixed["polygons"])
        layer = pp.Layer("gis_fea_av_fijos", "polygon", (rings,), prep.CONTOUR_COLUMNS, (("f1", "a3", "a mano"),))
        pp.write_layer(self.project, self.clock, layer)
        type(self).snapshot()
        other = self.prepare(self.plan, restored=prep.dataset("restaurada_media"), contours="gis_fea_av_fijos")
        calculation = advance_run.advance_calculate(other, directory=self.folder("fix_layer"))
        calculation.discard()
        got = self.results_of(self.second)
        for item in calculation.outcome.results:
            self.assertEqual(got[(item.front, item.period)]["position_m"], item.position_m, (item.front, item.period))
            self.assertEqual(got[(item.front, item.period)]["reached_t"], item.reached)
            self.assertEqual(got[(item.front, item.period)]["target_t"], item.target)
        self.assertEqual({(item.front, item.period) for item in calculation.outcome.results if item.fixed}, {("f1", "a3")})

    def test_c_the_fixed_contour_is_kept_by_later_recomputes_and_the_proposal_layer_is_the_new_result(self) -> None:
        """RF-022-14, RF-022-25: el contorno fijado **se conserva** en los recálculos siguientes (cambiar la producción lo recalibra todo salvo lo fijado: los ajustes siguen guardando el mismo polígono y el
        avance sigue fijado), y la capa propuesta que deja la operación nueva es **su** resultado (ya no es la edición: no vuelve a fijar nada que no se haya vuelto a editar)."""
        key = params.plan_key(self.plan.code, "production_t")
        fixed_before = self.operation(self.second)["settings"]["fixed"]
        self.change_parameter(key, 120000.0)
        self.assertEqual(self.stale_causes(self.second), {(PARAMETER, key)})
        (third,) = self.recompute_all()
        state = self.operation(third)
        self.assertEqual(state["settings"]["fixed"], fixed_before)
        got = self.results_of(third)
        self.assertEqual(got[("f1", "a3")]["position_m"], self.results_of(self.second)[("f1", "a3")]["position_m"], "el contorno fijado no se mueve")
        self.assertLessEqual(abs(got[("f1", "a4")]["diff_pct"]), self.plan.effective_tolerance_pct + 1e-9)
        edited = [key for key, (_fid, geometry) in self.apx_rows().items() if key == ("f1", "a3")]
        self.assertEqual(edited, [("f1", "a3")])
        type(self).third = third

    def test_d_freezing_and_reproducing_keeps_the_fixed_contour(self) -> None:
        """RF-022-14, RF-022-25, RF-009-11: congelar la revisión con un avance fijado a mano y reproducirla **sin proyecto** da el mismo hash de cada rejilla y de cada capa y las mismas cifras: el polígono
        fijado viaja en los ajustes de la operación congelada."""
        case: Any = self
        self.clock.advance(minutes=1)
        revision = str(drain(freeze.freeze_steps(self.project, self.v1.uid, reason="Entrega con un contorno fijado")).frozen.uid)
        report = drain(reproduce.reproduce_steps(self.project, revision))
        case.assertEqual(report.not_reproducible, ())
        mine = [check for check in report.outputs if check.operation_uid == self.third]
        case.assertEqual(len(mine), 12)
        case.assertTrue(all(check.same for check in mine), [(check.role, check.name) for check in mine if not check.same])
        case.assertTrue(report.matches)


class FreezeTest(AdvancesCase):
    """RF-022-25, RF-009-05, RF-009-07, RF-009-11, CE-022-04: congelar V01.r1 con **dos planes** (el segundo con una capa de contornos fijados) y reproducirla sin proyecto. **En orden**."""

    first: Any
    second: Any
    revision: str

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.content_readers())
        probe = cls.blank()
        cls.plan_one = probe.plan_of()
        cls.plan_two = probe.store(probe.derived(cls.plan_one, "Con contorno fijado"))
        cls.keep = create_tests.steps.tempfile.TemporaryDirectory(prefix="gbf-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.clock.advance(minutes=1)
        cls.first = advance_create.create_advances(cls.project, advance_run.advance_calculate(probe.prepare(cls.plan_one, restored=prep.dataset("restaurada_media")),
                                                                                              directory=Path(cls.keep.name) / "a"))
        cls.clock.advance(minutes=1)
        cls.second = advance_create.create_advances(cls.project, advance_run.advance_calculate(
            probe.prepare(cls.plan_two, restored=prep.dataset("restaurada_media"), contours="gis_fea_av_contornos"), directory=Path(cls.keep.name) / "b"))
        cls.original = {uid: {(key, scope): value for key, scope, value in cls.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ?", uid)}
                        for uid in (cls.first.operation_uid, cls.second.operation_uid)}
        cls.clock.advance(minutes=1)
        cls.revision = str(drain(freeze.freeze_steps(cls.project, cls.v1.uid, reason="Entrega de dos planes de avances")).frozen.uid)
        cls.clock.advance(minutes=1)

    def reproduce_frozen(self) -> Any:
        return drain(reproduce.reproduce_steps(self.project, self.revision))

    def assert_reproduced(self, report: Any) -> None:
        """Lo congelado de cada plan se reprodujo: sus doce salidas con el mismo hash y sus cifras **bit a bit**, y nada «no reproducible»."""
        case: Any = self
        case.assertEqual(report.not_reproducible, ())
        for uid, original in self.original.items():
            mine = [check for check in report.outputs if check.operation_uid == uid]
            case.assertEqual(sorted(check.role for check in mine), sorted(["advance_excavation"] * 4 + ["advance_surface"] * 4 + ["advance_contours", "advances", "advance_findings", "advance_proposal"]))
            case.assertTrue(all(check.same for check in mine), [(check.role, check.name) for check in mine if not check.same])
            found = {(check.key, figures_mod.scope_json(check.scope)): check.reproduced for check in report.figures if check.operation_uid == uid}
            case.assertEqual(found, original, "las cifras de cada plan, bit a bit")
        case.assertTrue(all(check.tolerance == provenance.FIGURE_TOLERANCE for check in report.figures))
        case.assertTrue(report.matches)

    def test_a_reproducing_the_frozen_revision_gives_the_same_grids_tables_and_figures_without_writing(self) -> None:
        """RF-022-25, RF-009-11, RF-009-07, CE-022-04: reproducir V01.r1 **sin proyecto** —con el plan, la partición, las superficies, la capa de contornos fijados, las capas de arranque, la columna y los
        parámetros congelados— da de **cada plan** el **mismo hash** de sus ocho rejillas, de sus contornos, su tabla, sus hallazgos y su capa propuesta, y **las mismas cifras bit a bit** dentro de la
        tolerancia del tipo (10⁻⁹ relativo); **dos planes de una versión no se pisan las cifras** (el código del plan está en su ámbito); no escribe nada en el proyecto."""
        case: Any = self
        before = (files(case.root, skip=(), skip_dirs=("cache",)), change_counter(case.root), case.rows("SELECT uid, status FROM gb_operation ORDER BY rowid"))
        report = self.reproduce_frozen()
        case.assertEqual((files(case.root, skip=(), skip_dirs=("cache",)), change_counter(case.root), case.rows("SELECT uid, status FROM gb_operation ORDER BY rowid")), before)
        self.assert_reproduced(report)
        case.assertTrue(any(item.fixed for item in self.second.calculation.outcome.results), "el segundo plan tiene un avance fijado por su capa")
        case.assertLessEqual(set(self.original), {check.operation_uid for check in report.figures}, "las cifras de los dos planes")

    def test_b_what_is_frozen_does_not_change_when_the_production_or_a_surface_change_later(self) -> None:
        """RF-022-25, RF-009-07, CE-022-04: congelada V01.r1, cambiar la producción de un plan y una superficie de entrada las deja obsoletas **en la revisión abierta**, «Recalcular lo obsoleto» las rehace en
        V01.r2 con el mismo código y **lo congelado no cambia**: las cifras de las operaciones de V01.r1 son las mismas filas y reproducirlas da otra vez lo mismo bit a bit, aunque lo vivo ya tenga el contenido nuevo."""
        case: Any = self
        before = {uid: case.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ? ORDER BY key, scope", uid) for uid in self.original}
        old_hash = {name: case.dataset(name).content_sha256 for name, _role in case.outputs(self.first.operation_uid)}
        case.change_parameter(params.plan_key(self.plan_one.code, "production_t"), 130000.0)
        fx.write_grids(self.project, [("restaurada_media", self.raster(np.full(self.grid.shape, 1049.0)))], message="Restaurada a 1.049 m")
        type(self).snapshot()
        case.assertEqual(case.stale_causes(self.first.operation_uid), {(PARAMETER, params.plan_key(self.plan_one.code, "production_t")), (DATASET, prep.dataset("restaurada_media"))})
        news = case.recompute_all()
        case.assertEqual(len(news), 2)
        for uid in news:
            state = case.operation(uid)
            case.assertEqual(state["status"], "done")
            case.assertNotEqual(state["revision_uid"], case.operation(state["supersedes_uid"])["revision_uid"], "las operaciones nuevas son de la revisión abierta, no de la congelada")
        for uid, rows in before.items():
            case.assertEqual(case.rows("SELECT key, scope, value FROM gb_figure WHERE operation_uid = ? ORDER BY key, scope", uid), rows, "las cifras de lo congelado no cambian")
        case.assertNotEqual({name: case.dataset(name).content_sha256 for name, _role in case.outputs(news[0])}, old_hash, "lo vivo sí tiene el contenido nuevo")
        self.assert_reproduced(self.reproduce_frozen())
        case.assertEqual(case.stale_operations(), set())

    def test_c_reproducing_refuses_what_is_not_an_advances_operation(self) -> None:
        """RF-009-11: la función de reproducir de ``res.advances`` solo reproduce una ``ReproduceRequest`` de su tipo (``TypeError``, ``ValueError``): ya no dice «aún no»."""
        case: Any = self
        with case.assertRaises(TypeError):
            res_reproduce.reproduce_advances("petición")
        with case.assertRaises(ValueError):
            res_reproduce.reproduce_advances(reproduce.ReproduceRequest("res.volume", {}, (), {}, ".", None))  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
