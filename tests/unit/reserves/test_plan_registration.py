# SPDX-License-Identifier: GPL-3.0-or-later
"""Los tipos de operación, las familias de datos y los papeles de las fases y los avances, **sin comportamiento** (spec 022, T02; HU-022-5; RF-022-25; plan 022 §2.1, §5.2.3, §7.1 y §8;
ADR-0034; ADR-0025 §2).

La spec 022 añade a ``res`` cuatro tipos de operación (``res.phases``, ``res.edit_plan``, ``res.advances`` y ``res.advance_tonnage``) y diez familias de datos. **Las listas
cerradas por tipo de operación** (``reserves.provenance.OPERATION_TYPES``, ``VERSION_TYPES``, ``REPRODUCIBLE``, ``FAMILIES``; ``reserves.store.RECOMPUTED``;
``reserves.reproduce.REPRODUCE``; en ``bl/ops/res.py``, ``RECOMPUTE`` y ``REPRODUCE``) son la trampa de las specs 011 a 018: un tipo nuevo que cae en la cadena por defecto de
``recompute_run`` (la de la cubicación) o al que le falta su función. Esta tarea los declara **antes** que su comportamiento (T04, T26 a T33): se registran, se desregistran sin
dejar rastro, y recalcularlos o reproducirlos dice con claridad que aún no se hace, sin tocar el proyecto.

Además, el riesgo de §8 del plan: **una pista de la 017 parte por su nombre del MDT de un avance** (``res_mdt_<n>_<k>``, papel ``advance_surface``), sin ninguna entidad nueva
(ADR-0034): :class:`RoadFromAnMdtTest`.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from tests.support import res_fixtures as fx
from tests.support import road_data as rd
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.support.versions_fixtures import change_counter, files
from tests.unit.design.test_road_prepare import GRID, PrepareCase, request

provenance = import_geoblender("reserves.provenance")
store = import_geoblender("reserves.store")
res_reproduce = import_geoblender("reserves.reproduce")
contract = import_geoblender("core.provenance.contract")
datasets_model = import_geoblender("core.datasets.model")
operations = import_geoblender("core.provenance.operations")
recompute = import_geoblender("core.provenance.recompute")
reproduce = import_geoblender("core.versions.reproduce")
figures = import_geoblender("core.provenance.figures")
freeze = import_geoblender("core.versions.freeze")
road_provenance = import_geoblender("design.provenance")

PLAN_OPERATIONS = ("res.phases", "res.edit_plan", "res.advances", "res.advance_tonnage")
"""Los cuatro tipos nuevos, en el orden de §5.2.3 del plan."""
OLD_OPERATIONS = ("res.volume", "res.tonnage", "res.difference", "res.stages", "res.edit_materials")
BALANCE_OPERATIONS = ("res.balance", "res.edit_balance")
"""Los dos de la spec 031 (T02: ``test_balance_registration``), detrás de los de la 022."""
VERSION_PLAN = ("res.phases", "res.advances", "res.advance_tonnage")
"""Los tres nuevos que son de la versión, se repiten solos y se reproducen (``res.edit_plan`` es del proyecto, como ``res.edit_materials``)."""
WITHOUT_BEHAVIOR: tuple[str, ...] = ()
"""Los que aún no tienen comportamiento: ninguno (``res.phases`` (T28), ``res.advances`` (T32) y ``res.advance_tonnage`` (T33) de la 022 y ``res.balance`` de la 031 (T22) ya se recalculan y se reproducen)."""
FAMILIES = {  # código: (tipo de dato, almacén, papel de salida, extensión, la produce)
    "phs": ("vector", "gpkg", "phases", "", "res.phases"),
    "pvx": ("vector", "gpkg", "phase_vertices", "", "res.phases"),
    "pfn": ("vector", "gpkg", "phase_findings", "", "res.phases"),
    "exc": ("raster", "rasters", "advance_excavation", ".tif", "res.advances"),
    "mdt": ("raster", "rasters", "advance_surface", ".tif", "res.advances"),
    "pad": ("vector", "gpkg", "advance_contours", "", "res.advances"),
    "adv": ("table", "gpkg", "advances", "", "res.advances"),
    "afn": ("vector", "gpkg", "advance_findings", "", "res.advances"),
    "apx": ("vector", "gpkg", "advance_proposal", "", "res.advances"),
    "atn": ("table", "gpkg", "advance_tonnage", "", "res.advance_tonnage"),
    "arl": ("vector", "gpkg", "advance_ramps", "", "res.advances"),
}
"""Las diez familias nuevas (plan 022 §5.2.3) y, de la spec 032 (T32), las líneas de las rampas por guía de los avances (``arl``). ``apx`` (la capa propuesta de P-10) es la única editable a mano
en QGIS."""


def never(request: Any) -> Any:
    raise AssertionError("esta prueba no recalcula ni reproduce con la función de bl")


def _last(steps: Any) -> Any:
    """El resultado del último paso de ``steps``."""
    result = None
    for step in steps:
        if step.result is not None:
            result = step.result
    return result


class PlanTypesTest(unittest.TestCase):
    """Los cuatro tipos, las diez familias y las listas cerradas (sin proyecto)."""

    def test_the_four_types_are_declared_after_the_five_of_the_cubication(self) -> None:
        """RF-022-25 (plan 022 §5.2.3): ``res.phases``, ``res.edit_plan``, ``res.advances`` y ``res.advance_tonnage``, versión 1.0, detrás de los cinco de la 011 (que no cambian de
        sitio); los tres de la versión se repiten solos y ``res.edit_plan``, del proyecto, no (como ``res.edit_materials``); lo que produce cada uno son las familias de §5.2.3, y
        cada nombre visible es un ``msgid`` en inglés."""
        found = tuple(declared.op_type for declared in provenance.OPERATION_TYPES)
        self.assertEqual(found, (*OLD_OPERATIONS, *PLAN_OPERATIONS, *BALANCE_OPERATIONS))
        self.assertEqual((provenance.PHASES, provenance.EDIT_PLAN, provenance.ADVANCES, provenance.ADVANCE_TONNAGE), PLAN_OPERATIONS)
        expected = {
            "res.phases": ("version", True, ("phs", "pvx", "pfn")),
            "res.edit_plan": ("project", False, ()),
            "res.advances": ("version", True, ("exc", "mdt", "pad", "adv", "afn", "apx", "arl")),
            "res.advance_tonnage": ("version", True, ("atn",)),
        }
        for op_type, (scope, repeats, outputs) in expected.items():
            with self.subTest(operation=op_type):
                declared = provenance.OPERATION_TYPES_BY_NAME[op_type]
                self.assertEqual((declared.scope, declared.repeatable, declared.outputs), (scope, repeats, outputs))
                self.assertTrue(declared.label_msgid.isascii() and declared.label_msgid[0].isupper())
                definition = declared.definition(never, never) if repeats else declared.definition()
                self.assertEqual((definition.version, definition.module, definition.scope, definition.repeatable), ("1.0", "res", scope, repeats))
                self.assertEqual(definition.figure_tolerance, provenance.FIGURE_TOLERANCE if repeats else None)

    def test_the_closed_lists_hold_the_three_version_types_and_not_the_edit(self) -> None:
        """RF-022-25 (plan 022 §2.1: las listas cerradas por tipo de operación): ``VERSION_TYPES``, ``REPRODUCIBLE``, ``RECOMPUTED`` y ``REPRODUCE`` llevan los tres tipos de la
        versión, en este orden y detrás de los cuatro de la 011, y no ``res.edit_plan``; las funciones de ``operation_defs`` son justo las de ``REPRODUCIBLE`` (si falta una de las
        nuevas, ``ValueError``: no hay un tipo que caiga en la cadena por defecto)."""
        old = OLD_OPERATIONS[:4]
        self.assertEqual(provenance.VERSION_TYPES, (*old, *VERSION_PLAN, "res.balance"))
        self.assertEqual(provenance.REPRODUCIBLE, (*old, *VERSION_PLAN, "res.balance"))
        self.assertEqual(store.RECOMPUTED, (*old, *VERSION_PLAN, "res.balance"))
        self.assertEqual(set(res_reproduce.REPRODUCE), set(provenance.REPRODUCIBLE))
        for listed in (provenance.VERSION_TYPES, provenance.REPRODUCIBLE, store.RECOMPUTED, tuple(res_reproduce.REPRODUCE)):
            self.assertNotIn("res.edit_plan", listed)
            self.assertNotIn("res.edit_materials", listed)
        functions = {op_type: never for op_type in provenance.REPRODUCIBLE}
        again = dict(res_reproduce.REPRODUCE)
        built = provenance.operation_defs(functions, again)
        self.assertEqual([definition.op_type for definition in built], [declared.op_type for declared in provenance.OPERATION_TYPES])
        for missing in VERSION_PLAN:
            with self.subTest(sin=missing):
                with self.assertRaises(ValueError):
                    provenance.operation_defs({op_type: fn for op_type, fn in functions.items() if op_type != missing}, again)
                with self.assertRaises(ValueError):
                    provenance.operation_defs(functions, {op_type: fn for op_type, fn in again.items() if op_type != missing})

    def test_the_ten_families_and_their_roles(self) -> None:
        """RF-022-25 (plan 022 §5.2.3): las diez familias nuevas (``phs``, ``pvx``, ``pfn``, ``exc``, ``mdt``, ``pad``, ``adv``, ``afn``, ``apx``, ``atn``) con su tipo de dato, su
        almacén, su papel de salida y su extensión; las produce justo el tipo que dice §5.2.3 y ninguna otra; el nombre de cada una empieza por ``res_<código>_`` y ninguno es el
        comienzo de otro; los papeles no se repiten (ni con los de la 011 ni con los de ``des``); **solo la propuesta (``apx``) es editable a mano en QGIS**."""
        by_code = provenance.FAMILIES_BY_CODE
        old_codes = {"vol", "ton", "stg", "dif"}
        self.assertEqual(set(by_code), old_codes | set(FAMILIES) | {"bal"})  # ``bal``: la del balance de la 031 (T02)
        stores = {"gpkg": datasets_model.Store.GPKG, "rasters": datasets_model.Store.RASTERS}
        produced: dict[str, list[str]] = {}
        for declared in provenance.OPERATION_TYPES:
            for code in declared.outputs:
                produced.setdefault(code, []).append(declared.op_type)
        for code, (kind, store_name, role, extension, producer) in FAMILIES.items():
            with self.subTest(familia=code):
                family = by_code[code]
                self.assertEqual((family.kind, family.store, family.role, family.extension), (kind, stores[store_name], role, extension))
                self.assertEqual(family.prefix, f"res_{code}_")
                self.assertTrue(family.label and family.label[0].isupper())
                self.assertEqual(produced[code], [producer])
                spec = provenance.dataset_spec(code, "Oeste", "V01", crs_epsg=25830)
                self.assertEqual((spec.module, spec.kind, spec.store, spec.role, spec.reader), ("res", kind, stores[store_name], role, family.reader))
                self.assertEqual(spec.qgis_editable, code == "apx")
        prefixes = [family.prefix for family in by_code.values()]
        self.assertEqual(len(set(prefixes)), len(prefixes))
        self.assertFalse([one for one in prefixes for other in prefixes if one != other and other.startswith(one)])
        roles = [family.role for family in by_code.values()]
        self.assertEqual(len(set(roles)), len(roles))
        design_roles = {family.role for family in road_provenance.FAMILIES_BY_CODE.values()}
        self.assertFalse(set(roles) & design_roles)
        self.assertEqual(sorted(code for code in FAMILIES if len(produced[code]) != 1), [])

    def test_the_names_and_the_locators_of_the_new_data(self) -> None:
        """RF-022-25 (plan 022 §5.2.3; D-34 de la 009): el MDT de un avance es ``rasters/res_mdt_<n>_<k>_<vNN>.tif`` y la partición, la tabla ``res_phs_<n>_<vNN>``; el nombre
        es el de la operación en ASCII y en minúsculas (el mismo nombre, el mismo dato); una familia que no es de ``res`` o un nombre sin letras, rechazados."""
        self.assertEqual(provenance.dataset_name("mdt", "Oeste 2_3"), "res_mdt_oeste_2_3")
        self.assertEqual(provenance.dataset_locator("mdt", "Oeste 2_3", "V01"), "rasters/res_mdt_oeste_2_3_v01.tif")
        self.assertEqual(provenance.dataset_locator("exc", "Plan A_1", "V12"), "rasters/res_exc_plan_a_1_v12.tif")
        self.assertEqual(provenance.dataset_locator("phs", "Fases Á", "V03"), "res_phs_fases_a_v03")
        self.assertEqual(provenance.dataset_locator("apx", "Plan", "V03"), "res_apx_plan_v03")
        with self.assertRaises(ValueError):
            provenance.dataset_name("des", "x")

    def test_registering_and_unregistering_leaves_no_trace(self) -> None:
        """RF-022-25, ADR-0025 §2: registrar los tipos de ``res`` (con las funciones de recálculo y de reproducción por tipo) pone los cuatro nuevos en el contrato de la 008 con
        su versión, su ámbito y la tolerancia de sus cifras; al salir, el registro es **exactamente** el de antes (dos veces: ninguna huella)."""
        before = dict(contract.OPERATIONS)
        for _ in range(2):
            built = provenance.operation_defs({op_type: never for op_type in provenance.REPRODUCIBLE}, dict(res_reproduce.REPRODUCE))
            with registered(*built):
                for op_type in PLAN_OPERATIONS:
                    definition = contract.OPERATIONS[op_type]
                    self.assertEqual((definition.module, definition.version), ("res", "1.0"))
                    self.assertEqual(definition.scope, "version" if op_type in VERSION_PLAN else "project")
                    self.assertEqual(callable(definition.reproduce), op_type in VERSION_PLAN)
                self.assertEqual(len(contract.OPERATIONS), len(before) + len(built))
            self.assertEqual(contract.OPERATIONS, before)

    def test_recompute_run_does_not_take_the_new_types_for_a_cubication(self) -> None:
        """RF-022-25 (la trampa de las specs 011 a 018): ``recompute_run`` de cada tipo nuevo de la versión (``res.phases``, ``res.advances`` y, con la T33, ``res.advance_tonnage``) lo delega en **su**
        recálculo, **antes** de empezar nada ni mirar el proyecto —no cae en la cadena de la cubicación, que leería la columna de materiales y empezaría una operación ``res.volume``—: con unos ajustes que no
        son los suyos dice el tipo; ya no queda ningún tipo **sin comportamiento** (``WITHOUT_BEHAVIOR`` vacío) y ``res.edit_plan``, que no se repite, sigue siendo ``ValueError``."""
        self.assertEqual(provenance.WITHOUT_BEHAVIOR, WITHOUT_BEHAVIOR)
        for op_type in VERSION_PLAN:
            with self.subTest(operation=op_type):
                asked = recompute.RecomputeRequest(SimpleNamespace(), "uid-1", op_type, {}, (), (), version="uid-v")  # un proyecto que no se puede tocar
                with self.assertRaises(ValueError) as caught:
                    store.recompute_run(asked)
                self.assertNotIn("cubicación", str(caught.exception))
                self.assertTrue(op_type in str(caught.exception) or "ajustes" in str(caught.exception), str(caught.exception))
        with self.assertRaises(ValueError):
            store.recompute_run(recompute.RecomputeRequest(SimpleNamespace(), "uid-1", "res.edit_plan", {}, (), ()))

    def test_the_reproduction_of_the_new_types_refuses_what_is_not_theirs(self) -> None:
        """RF-022-25: la función de reproducir de cada tipo nuevo de la versión (todas con comportamiento: ninguna dice «aún no») rechaza con ``ValueError`` la petición de otro tipo."""
        other = reproduce.ReproduceRequest("res.volume", {}, (), {}, Path("trabajo"), None)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            res_reproduce.REPRODUCE["res.phases"](other)
        with self.assertRaises(ValueError):
            res_reproduce.REPRODUCE["res.advances"](other)
        with self.assertRaises(ValueError):
            res_reproduce.REPRODUCE["res.advance_tonnage"](other)


class ReproduceWithoutBehaviorTest(fx.ResProjectCase):
    """Reproducir una operación que no se puede reproducir **no deja rastro** (RF-022-25): ya no hay tipos sin comportamiento (T33), pero una ``res.advance_tonnage`` con unos ajustes que no son los
    suyos (sin el código del plan) sigue siendo «no reproducible» con su motivo."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.clock.advance(minutes=1)
        handle = operations.begin_operation(cls.project, provenance.ADVANCE_TONNAGE, settings={"name": "Toneladas de prueba"}, executor="blender", version=cls.v1.uid)
        with cls.project.write_transaction() as conn:
            handle.complete(conn, figures=[figures.FigureSpec("res.cut_m3", 12.0, "m3")], message="Operación de prueba, sin comportamiento")
        cls.uid = handle.uid

    def test_freezing_and_reproducing_an_operation_that_cannot_be_reproduced_leaves_no_trace(self) -> None:
        """RF-022-25 (RF-009-11): congelada V01.r1 con una ``res.advance_tonnage`` de prueba **sin los ajustes de su tipo** (los tipos están registrados con su función de reproducir), reproducirla da el
        informe «no reproducible» con el motivo (le falta el código del plan), no cambia el proyecto (ni su contador de cambios ni sus ficheros) y no registra ninguna operación más."""
        self.clock.advance(minutes=1)
        outcome = _last(freeze.freeze_steps(self.project, self.v1.uid, reason="Prueba de la 022"))
        self.assertIsNotNone(outcome.frozen)
        first = str(outcome.frozen.uid)
        operations_before = self.query("SELECT uid, status FROM gb_operation ORDER BY rowid")
        before = (files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root))
        report = _last(reproduce.reproduce_steps(self.project, first))
        self.assertEqual((files(self.root, skip=(), skip_dirs=("cache",)), change_counter(self.root)), before)
        self.assertEqual(self.query("SELECT uid, status FROM gb_operation ORDER BY rowid"), operations_before)
        self.assertEqual([(note.operation_uid, note.op_type, note.why) for note in report.not_reproducible], [(self.uid, provenance.ADVANCE_TONNAGE, reproduce.Why.FAILED)])
        self.assertIn("code", str(report.not_reproducible[0].reason))
        self.assertFalse(report.matches)


class RoadFromAnMdtTest(PrepareCase):
    """Una pista de la 017 parte por su nombre del MDT de un avance (riesgo de §8 del plan 022; RF-022-17, ADR-0034)."""

    mdt: str
    values: np.ndarray

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(registered(provenance.operation_def(provenance.ADVANCES, never, never)))
        cls.mdt = provenance.dataset_name("mdt", "oeste_1")
        cls.values = rd.ramp_terrain(GRID) + 1.0  # distinto de la rampa del proyecto: se lee **el MDT**
        writer = import_geoblender("gis.geotiff.writer")
        spec = provenance.dataset_spec("mdt", "oeste_1", cls.v1.code, crs_epsg=int(cls.project.record.crs_epsg))
        cls.clock.advance(minutes=1)
        handle = operations.begin_operation(cls.project, provenance.ADVANCES, settings={"name": "oeste"}, executor="blender", version=cls.v1.uid)
        final = Path(cls.project.root, *spec.locator.split("/"))
        temporary = writer.temporary_path(final)
        handle.claim_paths(final, temporary)
        final.parent.mkdir(parents=True, exist_ok=True)
        writer.write_geotiff(rd.raster_of(cls.values, GRID), final, profile="project", temporary=temporary)
        with cls.project.write_transaction() as conn:
            handle.complete(conn, outputs=(spec,), message="MDT de prueba de un avance")

    def test_the_mdt_is_a_surface_of_the_version_with_its_role(self) -> None:
        """RF-022-25, ADR-0034: el MDT escrito es un dato de ``res`` de la versión, una rejilla con el papel ``advance_surface``, y lo escribió una operación ``res.advances``."""
        (row,) = self.query("SELECT d.module, d.kind, io.role, o.op_type FROM gb_dataset AS d JOIN gb_operation_io AS io ON io.item_uid = d.uid AND io.direction = 'out' "
                            "JOIN gb_operation AS o ON o.uid = io.operation_uid WHERE d.name = ?", self.mdt)
        self.assertEqual(tuple(row), ("res", "raster", "advance_surface", "res.advances"))

    def test_a_road_starts_from_an_mdt_by_its_name(self) -> None:
        """RF-022-17 (plan 022 §8; ADR-0034): una pista de la 017 con ``start = res_mdt_oeste_1`` se prepara sobre ese MDT sin ninguna entidad nueva: lee **su** superficie bit a
        bit, la anota como entrada con el papel de la superficie de partida de las pistas y la preparación no escribe nada; la partida no hace falta que sea un dato de ``des``."""
        before = self.state()
        prepared = self.prepare(request(surface=self.mdt))
        self.assertEqual(self.state(), before)
        self.assertEqual((prepared.start_surface, prepared.version.uid), (self.mdt, self.v1.uid))
        np.testing.assert_array_equal(prepared.job.start, self.values)
        self.assertFalse(np.array_equal(prepared.job.start, rd.ramp_terrain(GRID)))
        used = {(use.item, str(use.role)) for use in prepared.start.inputs}
        self.assertIn((self.mdt, road_provenance.SURFACE_ROLE), used)


if __name__ == "__main__":
    unittest.main()
