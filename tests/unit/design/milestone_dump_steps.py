# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar y calcular el destino del estéril sobre el proyecto, como prueba de **hito** (spec 031, T18; HU-031-1; RF-031-01, 02, 06, 07, 18 y 23; RF-015-04, 06, 07 y 08; plan 031 §5.2.1, §5.3.2 y
§5.4 A1; P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

Sobre el proyecto de las cortas (``tests.support.pit_data``: la cantera de la 015, en la gruesa de 2 m, con el terreno llano de :data:`~tests.support.pit_data.TOP_Z_M`, las máscaras de V01 —el perímetro de actuación, el límite legal, la
torre intocable de 8 m— y los perfiles de banco de la 013) con las capas de perímetros de cada caso: ``design.dump_store`` **lee y comprueba antes de calcular y no escribe nada** (el contador de cambios
de la base, las operaciones, los datos, los parámetros y los ficheros no se mueven; tampoco al cerrar a mitad), anota lo que consumirá la operación **con las máscaras** (``MaskSet.uses()``), rechaza
con la capa, el destino, el campo y el valor lo que no vale (también con otros destinos de la versión: nombre, solape, prioridad repetida y partida ocupada) y **calcula** el destino por pasos de
≤ 0,2 s sin un ``bpy`` en el camino. Lo puro (el ensamblado, los grupos de polígonos, las zonas, el cálculo) está en ``test_dump_prepare``.
"""

from __future__ import annotations

import sys
import time
import unittest
from typing import Any, ClassVar

import numpy as np

from tests.support import design_fixtures as dfx
from tests.support import pit_data as pd
from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures
from tests.support import stockpile_data as sdata
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.support.versions_fixtures import change_counter

access = import_geoblender("gis.masks.access")
core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
dump_store = import_geoblender("design.dump_store")
entity_store = import_geoblender("design.entity_store")
messages = import_geoblender("design.messages")
provenance = import_geoblender("design.provenance")
res_provenance = import_geoblender("reserves.provenance")

DesignError = messages.DesignError
GRID = qfx.grid_of(qfx.COARSE_STEP_M)
FLAT = pd.dataset_of("corta_llano")
LOW = pd.dataset_of("corta_limite")
EXPL = "banco_explotacion"
DUMPS = "gis_fea_destinos"
LINES = "gis_fea_destinos_lineas"
GROUPS = "gis_fea_destinos_grupos"
SINKS = "gis_fea_sumideros"
USER = "Samuel (IMGA)"
CODE = "DMP-001"
KEY = "des.dump.dmp_001."
BY_HAND = {"source": "Perfil de prueba", "source_kind": "person", "decided_by": USER}
STEP_BUDGET_S = 0.2


def never(request: Any) -> Any:
    raise AssertionError("las pruebas del hito no recalculan ni reproducen")


def ring(points: Any) -> np.ndarray:
    return pd.absolute(points, GRID)


def square(half: float, center: tuple[float, float] = pd.CENTER) -> np.ndarray:
    return pd.rect_ring(2 * half, 2 * half, center)


def layer(name: str, groups: Any, names: Any, kind: str = "polygon", **fields: Any) -> Any:
    """Una capa con una geometría por grupo de anillos locales."""
    return sdata.FieldsLayer(name, kind, tuple((tuple(ring(item) for item in group),) for group in groups), tuple(names), {key: tuple(value) for key, value in fields.items()})


def request(name: str = "Escombrera norte", **changes: Any) -> Any:
    base: dict[str, Any] = dict(layer=DUMPS, kind="exterior", profile=EXPL, priority=1, spill_m=0.0, closing="capacity", metric="exact", start=FLAT)
    base.update(changes)
    return dump_store.DumpRequest(name, **base)


class DumpPrepareCase(pd.PitProjectCase):
    """Una copia por clase del proyecto de las cortas con las capas de perímetros de cada caso, los perfiles de la 013 y las máscaras de V01 cargadas."""

    masks_v1: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        core_params.register_definitions((*design_params.DEFINITIONS, *design_params.QUARRY_DEFINITIONS))
        cls.addClassCleanup(core_params.unregister_definitions, "des")
        core_params.register_definitions(res_provenance.VERIFY_DEFINITIONS)
        cls.addClassCleanup(core_params.unregister_definitions, "res")
        for families in (design_params.FAMILIES, design_params.ENTITY_FAMILIES, design_params.DUMP_FAMILIES, design_params.DUMP_PERIOD_FAMILIES):
            core_params.register_families(families)
        cls.addClassCleanup(core_params.unregister_families, "des")
        cls.enterClassContext(registered(provenance.operation_def(provenance.DUMP, never, never)))
        cls.write_profiles()
        cls.masks_v1 = access.load_masks(cls.project, cls.v1.uid)
        bowtie = [(150.0, 150.0), (250.0, 250.0), (250.0, 150.0), (150.0, 250.0)]
        for item in (
                layer(DUMPS, [[square(40)], [square(20, (100.0, 100.0))], [square(40, (300.0, 120.0))], [bowtie], [square(40, (4000.0, 4000.0))], [square(30, (210.0, 210.0))]],
                      ["Escombrera norte", "Escombrera sur", "Escombrera de la torre", "Lazo", "Fuera", "Solapa"]),
                layer(GROUPS, [[square(40)], [square(20, (100.0, 100.0))], [square(20, (330.0, 260.0))]], ["Norte", "Sur", "Norte"], zona=["A", "B", "A"]),
                layer(SINKS, [[(260.0, 200.0)], [(4000.0, 200.0)]], ["Salida", "Lejos"], kind="point"),
        ):
            sdata.write_layer(cls.project, cls.clock, item)
        sdata.write_layer(cls.project, cls.clock, sdata.FieldsLayer(LINES, "line", ((((ring([(0.0, 0.0), (10.0, 10.0)])),),),), ("L",), {}))
        cls.clock.advance(minutes=1)

    @classmethod
    def write_profiles(cls) -> None:
        """Los cinco valores de ``BANCO_EXPLOTACION`` (8 m, 65°, 7 m y ancla de 158 m) en el proyecto, con su origen."""
        parameters = core_params.ParameterStore(cls.project)
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            for param, value in (("height_m", dfx.BANCO_EXPLOTACION.height_m), ("face_deg", dfx.BANCO_EXPLOTACION.face_deg), ("berm_m", dfx.BANCO_EXPLOTACION.berm_m), ("anchor_m", dfx.BANCO_EXPLOTACION.anchor_m),
                                 ("mesh_factor", 1.0)):
                parameters.create(conn, design_params.bench_key(dfx.BANCO_EXPLOTACION.code, param), value, kind="ADOPTADO" if param == "mesh_factor" else "HIPÓTESIS", reason="Perfil de la prueba", **BY_HAND)
        cls.clock.advance(minutes=1)

    def state(self) -> dict[str, Any]:
        """Todo lo que podría escribir la preparación y el cálculo: el contador de cambios de la base y, aparte, lo que se vería: operaciones, datos, parámetros y ficheros."""
        return {"counter": change_counter(self.root),
                "operations": self.query("SELECT uid, status FROM gb_operation ORDER BY rowid"),
                "datasets": self.query("SELECT uid, status, content_sha256 FROM gb_dataset ORDER BY rowid"),
                "parameters": self.query("SELECT key, scope_uid, value FROM gb_parameter ORDER BY rowid")}

    def prepare(self, asked: Any, **options: Any) -> Any:
        return dump_store.prepare_dump(self.project, asked, version=self.v1.uid, masks=options.pop("masks", self.masks_v1), **options)

    def units(self, asked: Any, **options: Any) -> Any:
        work = dump_store.prepare_dump_units(self.project, asked, self.v1, options.pop("masks", self.masks_v1), **options)
        while True:
            try:
                next(work)
            except StopIteration as stop:
                return stop.value

    def refused(self, asked: Any, expected: str, **options: Any) -> Any:
        """``asked`` se rechaza con ``expected`` y **no escribe nada**; el texto no deja ningún marcador sin llenar en ningún idioma."""
        before = self.state()
        with self.assertRaises(DesignError) as caught:
            self.prepare(asked, **options)
        self.assertEqual(caught.exception.code, expected)
        self.assertEqual(self.state(), before, "el rechazo ha escrito algo")
        for language in ("es", "en"):
            self.assertNotIn("{", caught.exception.text_in(language))
        return caught.exception


class PrepareTest(DumpPrepareCase):
    """RF-031-01, RF-015-03, RF-015-06: preparar lo lee todo, anota lo que consumirá y **no escribe nada**."""

    def test_it_prepares_the_job_and_writes_nothing(self) -> None:
        """RF-031-01, RF-015-03: el destino de la capa de perímetros sobre el terreno llano, con su código, su apoyo, su perfil, su ventana y el hash de su geometría; ni una fila, un dato, un parámetro ni
        un fichero cambian."""
        before = self.state()
        found = self.prepare(request())
        self.assertEqual(self.state(), before)
        self.assertEqual((found.code, found.group, found.layer, found.start_surface, found.start_ref, found.existing), (CODE, "Escombrera norte", DUMPS, FLAT, FLAT, False))
        job = found.job
        self.assertEqual((job.spec.code, job.spec.name, job.spec.kind, job.spec.priority, job.profile.code), (CODE, "Escombrera norte", "exterior", 1, EXPL))
        self.assertEqual((job.profile.height_m, job.profile.face_deg, job.profile.berm_m, job.profile.anchor_m), (8.0, 65.0, 7.0, 158.0))
        self.assertTrue(np.array_equal(job.support, pd.flat_terrain(GRID)))
        self.assertEqual(job.grid, GRID)
        self.assertEqual(found.min_thickness_m, 0.02, "el espesor mínimo de la 012 (ADOPTADO)")
        rows, cols = found.window
        self.assertTrue(rows.start < rows.stop <= GRID.nrows and cols.start < cols.stop <= GRID.ncols)
        self.assertEqual(list(found.sources_sha256), ["Escombrera norte"])
        parts = dump_store.perimeter_parts(self.read_layer(DUMPS), (0,))
        self.assertEqual(found.sources_sha256["Escombrera norte"], dump_store.perimeter_sha256(parts))
        self.assertEqual({row.key for row in found.rows}, {KEY + key for key in ("name", "kind", "layer", "start", "priority", "profile", "spill_m", "closing", "metric")})
        self.assertTrue(all(row.source_kind == "person" for row in found.rows))
        self.assertEqual(found.period_rows, ())

    def test_the_operation_consumes_the_layer_the_surface_the_masks_and_the_parameters(self) -> None:
        """RF-031-01, RF-015-06, T09 (hallazgo 1): las entradas son la capa, la superficie de partida y **las máscaras de la 012** (``MaskSet.uses()``, registradas como entrada); los parámetros que
        lee son los del destino, los cinco de su perfil y el espesor mínimo; los ajustes dicen el nombre, el código y el grupo."""
        found = self.prepare(request())
        start = found.start
        self.assertEqual(start.op_type, "des.dump")
        self.assertEqual([(use.item, use.role) for use in start.inputs[:2]], [(DUMPS, provenance.ENTITY_LAYER_ROLE), (FLAT, provenance.SURFACE_ROLE)])
        uses = self.masks_v1.uses()
        self.assertGreaterEqual(len(uses), 1)
        for use in uses:
            self.assertIn(use, start.inputs)
        self.assertEqual(len(start.inputs), len(set(start.inputs)))
        self.assertEqual(dict(start.settings), {"name": "Escombrera norte", "code": CODE, "fields": {"name_field": None, "group": "Escombrera norte"}})
        for wanted in ("kind", "layer", "start", "priority", "profile", "spill_m", "closing", "metric"):
            self.assertIn(KEY + wanted, start.params)
        for absent in ("max_crown_m", "target_volume_m3", "max_area_m2", "max_volume_m3", "min_crest_distance_m", "sinks", "support", "name"):
            self.assertNotIn(KEY + absent, start.params)
        for param in design_params.BenchParam:
            self.assertIn(design_params.bench_key(EXPL, param), start.params)
        self.assertIn("res.verify.min_thickness_m", start.params)
        self.assertEqual(len(start.params), len(set(start.params)))
        self.assertTrue(set(start.seen), "el hash de lo que consume cuando se preparó")
        self.assertFalse(any(key.startswith("des.dump.") and key.endswith((".protect", ".guard_m")) for key in start.params), "un destino no declara restricciones (D-4)")

    def test_the_optional_values_enter_the_inputs_and_the_parameters_only_if_they_have_value(self) -> None:
        found = self.prepare(request(max_crown_m=211.0, max_area_m2=9.0e4, sinks=SINKS, closing="volume", target_volume_m3=1.0e5, min_crest_distance_m=7.0))
        for wanted in ("max_crown_m", "target_volume_m3", "max_area_m2", "min_crest_distance_m", "sinks"):
            self.assertIn(KEY + wanted, found.start.params)
        self.assertNotIn(KEY + "max_volume_m3", found.start.params)
        self.assertIn((SINKS, provenance.ENTITY_LAYER_ROLE), [(use.item, use.role) for use in found.start.inputs])
        self.assertEqual(int(np.count_nonzero(dump_store.cells_of_parts(found.job.sinks, GRID))), 1, "el punto de la rejilla es una celda y el de fuera no es ninguna")

    def test_a_group_of_polygons_is_one_destination(self) -> None:
        """RF-031-01: dos polígonos de la capa con el mismo nombre son un solo destino (un grupo), con el hash de cada uno; el otro grupo, otro destino."""
        both = self.prepare(request("Norte", layer=GROUPS))
        self.assertEqual(both.group, "Norte")
        self.assertEqual(len(both.job.perimeters), 2)
        self.assertEqual(list(both.sources_sha256), ["Norte/1", "Norte/2"])
        alone = self.prepare(request("Un destino", layer=GROUPS, group="Sur"))
        self.assertEqual((alone.group, len(alone.job.perimeters)), ("Sur", 1))
        by_field = self.prepare(request("Un destino", layer=GROUPS, group="A", name_field="zona"))
        self.assertEqual((by_field.group, len(by_field.job.perimeters)), ("A", 2))
        self.assertEqual(dict(by_field.start.settings)["fields"], {"name_field": "zona", "group": "A"})
        error = self.refused(request("Otro", layer=GROUPS), "des.dumpprep_group_unknown")
        self.assertEqual((error.field, error.value, error.values["groups"]), (KEY + "layer", "Otro", "Norte, Sur"))

    def test_the_untouchable_of_the_012_inside_the_perimeter_is_left_empty_and_measured(self) -> None:
        """RF-031-07: la torre intocable de V01 (8 m de resguardo) dentro del perímetro queda sin relleno y sale como lo que le quita al destino (los intocables, la máscara única)."""
        found = self.prepare(request("Escombrera de la torre"))
        job = found.job
        self.assertTrue(job.untouchable.any())
        self.assertEqual([zone.code for zone in job.zones], [])
        outcome = dump_store.compute(job)
        self.assertEqual([item.zone for item in outcome.lost], [dump_store.UNTOUCHABLE_CODE])
        self.assertGreater(outcome.lost[0].area_m2, 0.0)
        rise = outcome.surface - job.support[outcome.window]
        self.assertEqual(float(rise[job.untouchable[outcome.window]].max()), 0.0)
        self.assertGreater(float(rise.max()), 0.0)

    def test_closing_the_preparation_midway_leaves_nothing(self) -> None:
        """RF-031-23: cerrar a mitad no escribe nada ni deja nada; el mismo trabajo, preparado entero después, sale igual."""
        before = self.state()
        work = dump_store.prepare_dump_units(self.project, request(), self.v1, self.masks_v1)
        next(work)
        next(work)
        work.close()
        self.assertEqual(self.state(), before)
        self.assertEqual(self.prepare(request()).code, CODE)


class RefusalTest(DumpPrepareCase):
    """RF-031-02: lo que no vale se rechaza con la capa, el destino, el campo y el valor, **antes de calcular y sin escribir nada**."""

    def quartet(self, error: Any, *, layer: str, dump: str, field: str) -> None:
        self.assertEqual((error.values["layer"], error.values["dump"], error.field), (layer, dump, field))
        self.assertIn(layer, error.text)
        self.assertIn(dump, error.text)

    def test_a_layer_that_is_not_of_polygons(self) -> None:
        error = self.refused(request("Una línea", layer=LINES), "des.dumpprep_layer_kind")
        self.quartet(error, layer=LINES, dump="Una línea", field=KEY + "layer")
        self.assertEqual(error.value, "líneas")
        error = self.refused(request(sinks=LINES), "des.dumpprep_layer_kind")
        self.assertEqual((error.field, error.values["layer"]), (KEY + "sinks", LINES))

    def test_a_perimeter_that_cuts_itself_and_one_outside_the_grid(self) -> None:
        error = self.refused(request("Lazo"), "des.dump_perimeter_cut")
        self.quartet(error, layer=DUMPS, dump="Lazo", field=KEY + "layer")
        error = self.refused(request("Fuera"), "des.dump_perimeter_outside")
        self.quartet(error, layer=DUMPS, dump="Fuera", field=KEY + "layer")

    def test_a_profile_that_the_project_does_not_have(self) -> None:
        error = self.refused(request(profile="no_existe"), "des.dump_profile_incomplete")
        self.quartet(error, layer=DUMPS, dump="Escombrera norte", field="des.bench.no_existe.height_m")

    def test_a_support_with_the_grid_of_another_project_is_refused_before_reading_a_cell(self) -> None:
        with self.assertRaises(Exception) as caught:
            self.prepare(request(start="gis_dtm_no_existe"))
        self.assertIn("no_existe", str(caught.exception))

    def test_a_layer_in_another_crs_is_refused(self) -> None:
        """RF-031-02 y §7: la tabla de la capa declara otro SRS que el del proyecto: se rechaza con la capa, el destino, el campo, el SRS que tiene y el del proyecto, sin reproyectar."""
        table = self.query("SELECT locator FROM gb_dataset WHERE name = ?", GROUPS)[0][0]
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE gpkg_geometry_columns SET srs_id = 4326 WHERE table_name = ?", (table,))
        self.addCleanup(self.restore_srs, table)
        error = self.refused(request("Norte", layer=GROUPS), "des.dump_crs_mismatch")
        self.quartet(error, layer=GROUPS, dump="Norte", field=KEY + "layer")
        self.assertEqual((error.value, error.values["project"]), (4326, int(self.project.record.crs_epsg)))

    def restore_srs(self, table: str) -> None:
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE gpkg_geometry_columns SET srs_id = ? WHERE table_name = ?", (int(self.project.record.crs_epsg), table))


class ChainTest(DumpPrepareCase):
    """RF-015-01, RF-015-04 y RF-031-02 con **otro destino en la versión**: el nombre es único, de cada superficie parte una entidad, los perímetros no se solapan y la prioridad no se repite."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        existing = dump_store.prepare_dump(cls.project, request(), version=cls.v1.uid, masks=cls.masks_v1)
        cls.clock.advance(minutes=1)
        entity_store.set_entity_params(cls.project, existing.rows, version=cls.v1.uid, decided_by=USER)
        cls.clock.advance(minutes=1)

    def test_the_name_is_unique_in_the_version(self) -> None:
        error = self.refused(request("escombrera norte", start=LOW, priority=2), "des.entity_name_repeated")
        self.assertEqual(error.values["other"], "Escombrera norte")

    def test_a_surface_that_another_entity_already_starts_from(self) -> None:
        error = self.refused(request("Escombrera sur", priority=2), "des.entity_start_taken")
        self.assertEqual((error.field, error.value, error.values["other"]), ("des.dump.dmp_002.start", FLAT, "Escombrera norte"))

    def test_the_next_dump_is_the_next_code_and_does_not_clash_when_it_is_disjoint(self) -> None:
        found = self.prepare(request("Escombrera sur", start=LOW, priority=2))
        self.assertEqual(found.code, "DMP-002")
        again = self.prepare(request(), code=CODE)
        self.assertEqual((again.code, again.existing), (CODE, True), "la misma entidad preparada otra vez no choca consigo misma")

    def test_a_perimeter_that_overlaps_another_dump(self) -> None:
        error = self.refused(request("Solapa", start=LOW, priority=2), "des.dump_overlap")
        self.assertEqual((error.values["layer"], error.field), (DUMPS, "des.dump.dmp_001.layer"))
        self.assertEqual({error.values["dump"], error.values["other"]}, {"Escombrera norte", "Solapa"})
        self.assertGreater(float(error.value), 0.0)

    def test_a_priority_that_another_dump_already_has(self) -> None:
        error = self.refused(request("Escombrera sur", start=LOW, priority=1), "des.dump_priority_repeated")
        self.assertEqual((error.field, error.value, error.values["other"]), ("des.dump.dmp_002.priority", 1, "Escombrera norte"))

    def test_the_second_dump_of_the_chain_rests_on_the_first_one(self) -> None:
        """RF-015-04: ``entity:DMP-001`` sin calcular no es una superficie que leer: se rechaza con la clave de su campo (la cadena la crea T19)."""
        error = self.refused(request("Escombrera sur", start="entity:DMP-001", priority=2), "des.entity_start_unknown")
        self.assertEqual((error.field, error.value), ("des.dump.dmp_002.start", "entity:DMP-001"))


class HoleTest(DumpPrepareCase):
    """RF-031-18 y D-11: los apoyos de cada periodo de un hueco, por su nombre."""

    def test_the_period_supports_are_read_by_name_and_listed_as_inputs(self) -> None:
        found = self.prepare(request("Relleno del hueco", group="Escombrera norte", kind="hole", max_crown_m=161.5, period_supports=(("p1", FLAT), ("p2", LOW))))
        self.assertEqual(found.job.periods, ("p1", "p2"))
        self.assertEqual(float(found.job.hole_support("p2").surface[100, 100]), 100.0)
        self.assertEqual(found.period_rows, ((KEY + "support.p1", "p1", FLAT), (KEY + "support.p2", "p2", LOW)))
        for period in ("p1", "p2"):
            self.assertIn(KEY + f"support.{period}", found.start.params)
        self.assertIn((LOW, provenance.SURFACE_ROLE), [(use.item, use.role) for use in found.start.inputs])
        outcome = dump_store.compute(found.job)
        capacity = {period: next(point.volume_m3 for point in outcome.curve if point.period == period and True) for period in ("p1", "p2")}
        self.assertEqual(capacity["p1"], 0.0, "todo el hueco sigue excavándose: nada que rellenar en el primer periodo")
        self.assertEqual([item.key for item in outcome.figures if item.key == "des.dump_capacity_m3"], ["des.dump_capacity_m3"] * 2)

    def test_a_hole_without_a_maximum_crown_or_without_periods_is_refused(self) -> None:
        error = self.refused(request("Relleno del hueco", group="Escombrera norte", kind="hole", period_supports=(("p1", FLAT),)), "des.dump_crown_missing")
        self.assertEqual(error.field, KEY + "max_crown_m")
        error = self.refused(request("Relleno del hueco", group="Escombrera norte", kind="hole", max_crown_m=161.5), "des.dump_hole_support_missing")
        self.assertEqual(error.values["dump"], "Relleno del hueco")

    def test_a_support_surface_that_is_not_there_is_refused(self) -> None:
        with self.assertRaises(Exception) as caught:
            self.prepare(request("Relleno del hueco", group="Escombrera norte", kind="hole", max_crown_m=161.5, period_supports=(("p1", "gis_dtm_no_existe"),)))
        self.assertIn("no_existe", str(caught.exception))


class SupportKeyTest(DumpPrepareCase):
    """T03, hallazgo 2: la clave de cinco segmentos del apoyo de un periodo, vigilada antes de escribirla."""

    def test_the_key_of_a_period_is_checked_before_it_is_written(self) -> None:
        """T03, hallazgo 2: ``des.dump.{e}.support.{p}`` lo ve :func:`check_support_change`: el destino es un relleno de hueco y el valor, una superficie de la versión."""
        existing = self.prepare(request("Relleno del hueco", group="Escombrera norte", kind="hole", max_crown_m=161.5, period_supports=(("p1", FLAT), ("p2", LOW))))
        entity_store.set_entity_params(self.project, existing.rows, version=self.v1.uid, decided_by=USER)
        key = KEY + "support.p1"
        self.assertIsNone(dump_store.check_support_change(self.project, key, LOW, version=self.v1.uid))
        with self.assertRaises(Exception) as caught:
            dump_store.check_support_change(self.project, key, "gis_dtm_no_existe_nunca", version=self.v1.uid)
        self.assertIn("no_existe_nunca", str(caught.exception))
        with self.assertRaises(DesignError):
            dump_store.check_support_change(self.project, key, " ", version=self.v1.uid)
        with self.assertRaises(ValueError):
            dump_store.check_support_change(self.project, KEY + "priority", 1, version=self.v1.uid)
        with self.assertRaises(DesignError):
            dump_store.check_support_change(self.project, "des.dump.dmp_009.support.p1", LOW, version=self.v1.uid)


class ComputeTest(DumpPrepareCase):
    """RF-031-03, 04, 08, 23 y RNF-031-05: calcular un destino del proyecto da curva, hallazgos y resumen **sin tocar el proyecto**, por pasos de ≤ 0,2 s y sin un ``bpy`` en el camino."""

    def test_it_calculates_without_touching_the_project(self) -> None:
        found = self.prepare(request(max_area_m2=1000.0))
        before = self.state()
        steps = dump_store.compute_steps(found.job)
        longest, last, count = 0.0, None, 0
        while True:
            began = time.perf_counter()
            try:
                last = next(steps)
            except StopIteration:
                break
            longest = max(longest, time.perf_counter() - began)
            count += 1
        self.assertEqual(self.state(), before, "calcular no escribe nada (RF-031-23)")
        self.assertLess(longest, STEP_BUDGET_S)
        self.assertGreater(count, 3)
        outcome = last.result
        self.assertGreater(outcome.capacity_m3, 0.0)
        self.assertEqual(outcome.code, CODE)
        self.assertEqual([item.code for item in outcome.to_confirm], ["des.dump_cap_area"], "un tope superado pide la confirmación y no se crea sin ella")
        self.assertTrue(np.array_equal(found.job.support, pd.flat_terrain(GRID)), "el apoyo no cambia")
        self.assertNotIn("bpy", sys.modules)

    def test_closing_the_calculation_midway_leaves_the_project_as_it_was(self) -> None:
        found = self.prepare(request())
        before = self.state()
        steps = dump_store.compute_steps(found.job)
        for _ in range(3):
            next(steps)
        steps.close()
        self.assertEqual(self.state(), before)

    def test_a_declared_sink_is_read_from_its_layer(self) -> None:
        found = self.prepare(request(sinks=SINKS))
        outcome = dump_store.compute(found.job)
        self.assertEqual(outcome.depressions, ())


if __name__ == "__main__":
    unittest.main()
