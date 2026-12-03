# SPDX-License-Identifier: GPL-3.0-or-later
"""La corta con una rampa por guía, en el proyecto (spec 032, T14; HU-032-1; RF-032-02, RF-032-21, RF-032-25; RF-015-16, RF-015-29; plan 032 §5.2 y
§5.3.2).

Un proyecto propio (160 × 160 m en celdas de 2 m, V01) con un terreno llano a 430 m, una capa con el fondo cuadrado de 40 m a 400 m, una capa de líneas con la
guía por la pared este, el perfil de banco (10 m, 60°, 5 m, ancla 400 m), un perfil de pista de 8 m de sección y la rampa por guía (de 401 a 405 m al 10 %,
«ampliar»): la corta de ``tests/unit/design/test_pit_guide_store.py`` pasada por el proyecto (``design.steps.pit_run``, «Crear», «Recalcular lo obsoleto»). Los
valores son **de prueba**. Las pruebas, en el orden de sus letras sobre el mismo estado.

- RF-032-02 (a): la corta se crea con la rampa: su eje y su banda en ``des_prl_`` (con los dos semianchos), la capa de la guía como **entrada** (papel de las
  capas de la corta) y los valores de la rampa entre los parámetros que lee la operación.
- RF-032-21, RF-015-16 (b): rehacer la guía (como al editarla en QGIS) deja la corta obsoleta **con su causa** (la capa); «Recalcular lo obsoleto» la repite y
  da **lo mismo que una corta nueva** con esos datos: la superficie, bit a bit, y el eje y la banda, a ≤ 10⁻⁹ m.
- RF-032-21 (c): cambiar un valor de la rampa (el margen) la deja obsoleta con su causa (el parámetro).
- RF-032-25, RF-015-29 (d): cerrar el cálculo (Esc) en el paso «Insertando las rampas por guía…» no deja nada en el proyecto.
- RF-032-23 (e; spec 032, T18): lo que sigue a la orden de cortas pone en la capa de QGIS de la versión (``des_pit_v01``) el eje de la rampa por guía y, a
  continuación, **el anillo de su banda** (cerrado, a 4 m del eje), con su rampa; ``des_prl_`` dice el tramo con nombre de cada estación (ninguno en esta guía).

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import tempfile
import unittest
import uuid
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.trees import remove_tree

PERSON = "Samuel (IMGA)"
REASON = "Prueba de la rampa por guía en la corta"
SOURCE = "Valores de las pruebas (spec 032, solo pruebas)"
LAYERS_TYPE = "gis.test_layers_032"
CENTER = (700000.0, 4400000.0)
HALF_M, STEP_M = 80.0, 2.0
FLOORS, GUIDES = "gis_fea_fondos_guia", "gis_fea_guias"
GUIDE_A = ((27.0, -20.0), (27.0, 24.0))
GUIDE_B = ((25.5, -19.0), (28.0, 21.6))
STEP = "Insertando las rampas por guía…"
CODE = "PIT-001"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def absolute(points: Any) -> np.ndarray:
    return np.asarray(points, dtype=np.float64).reshape(-1, 2) + np.asarray(CENTER)


class GuideProject:
    """La extensión habilitada una vez y un proyecto con la corta de la rampa por guía para toda la clase (se pone **antes** de ``unittest.TestCase``; lo usa también
    ``milestone_des_pit_guide_ui.py``, spec 032, T16)."""

    first: ClassVar[str]
    ramp: ClassVar[str]
    road: ClassVar[str]

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-g14-"))
        cls.addClassCleanup(remove_tree, folder)
        (folder / "proyectos").mkdir()
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.steps = _module("design.steps")
        cls.entities = _module("design.entities")
        cls.pit_model = _module("design.pit_model")
        cls.road_model = _module("design.road_model")
        cls.pit_store = _module("design.pit_store")
        cls.dprov = _module("design.provenance")
        cls.params = _module("design.params")
        cls.recompute = _module("core.provenance.recompute")
        cls.gis_store = _module("gis.store")
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(CENTER[0] - HALF_M, CENTER[1] - HALF_M, CENTER[0] + HALF_M, CENTER[1] + HALF_M),
                                                                  grid_step_m=STEP_M))
        cls.project = core_project.create_project(folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        store = _module("core.versions.store")
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = store.create_version(conn, cls.project, feature="guia", title="Guía", reason=REASON)
        cls.project.refresh_header()
        contract = _module("core.provenance.contract")
        contract.register_operation(contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(contract.unregister_operation, LAYERS_TYPE)
        cls.declare_limit()
        flat = np.full((int(2 * HALF_M / STEP_M),) * 2, 430.0)
        cls.terrains = {name: cls.write_grid(f"terreno {label}", flat) for name, label in (("Corta guía", "guia"), ("Corta gemela", "gemela"),
                                                                                            ("Corta de Esc", "esc"))}
        """De cada superficie parte una sola entidad: cada corta, su terreno (llanos e iguales)."""
        floor = absolute(((-20.0, -20.0), (20.0, -20.0), (20.0, 20.0), (-20.0, 20.0)))
        cls.write_layer(FLOORS, "polygon", ((np.vstack([floor, floor[:1]]),),), "Fondo", {"cota_m": ("DOUBLE", 400.0)})
        cls.write_layer(GUIDES, "line", ((absolute(GUIDE_A),),), "Guía este", {})
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        by_hand = {"source": SOURCE, "decided_by": PERSON, "reason": REASON}
        profiles, road_profiles, pit_ramp_def = _module("design.profiles"), _module("design.road_profiles"), _module("design.pit_ramp_def")
        cls.bench = profiles.edit_bench_profiles(cls.project, (profiles.ProfileEdit(name="BANCO GUIA", values={
            "height_m": 10.0, "face_deg": 60.0, "berm_m": 5.0, "anchor_m": 400.0}),), profiles.ProfileDeclaration(**by_hand)).created[0]
        cls.road = road = road_profiles.edit_road_profiles(cls.project, (road_profiles.ProfileEdit(name="PISTA RAMPA", values={
            "vehicle_width_m": 2.0, "lane_factor": 3.0, "shoulder_m": 0.5, "berm_m": 1.5, "max_gradient_pct": 12.0, "station_step_m": 5.0,
            "max_mean_gradient_pct": 10.0, "curve_radius_m": 30.0, "min_radius_m": 15.0, "cut_angle_deg": 53.0, "fill_angle_deg": 31.0, "reach_m": 48.0,
            "class": "Pista de transporte"}),), road_profiles.ProfileDeclaration(**by_hand)).created[0]
        cls.ramp = pit_ramp_def.edit_pit_ramps(cls.project, (pit_ramp_def.RampEdit(name="RAMPA ESTE", values={
            "type": "guide", "gradient_pct": 10.0, "road_profile": road, "guide": {"layer": GUIDES, "feature": "Guía este"},
            "levels": {"start": 401.0, "top": 405.0}, "deviation_m": 5.0, "margin_m": 0.5, "mode": "widen", "hump_m": 0.0}),),
                                               pit_ramp_def.Declaration(**by_hand)).created[0]
        assert bpy.ops.geoblender.gis_compile_constraints() == {"FINISHED"}
        cls.masks = _module("gis.masks.access").load_masks(cls.project, cls.v01.uid)
        cls.first = cls.create("Corta guía")

    # --- El proyecto ---------------------------------------------------------------------------------------------------------

    @classmethod
    def declare_limit(cls) -> None:
        """El límite legal: un cuadrado de 150 m alrededor de la corta (la ventana menos 5 m a cada lado)."""
        m, cstore, cprov = _module("core.constraints.model"), _module("core.constraints.store"), _module("core.constraints.provenance")
        ring = absolute(((-75.0, -75.0), (75.0, -75.0), (75.0, 75.0), (-75.0, 75.0), (-75.0, -75.0)))
        row = m.Constraint(uid=uuid.uuid4().hex, code="", name="Concesión", ctype=m.ConstraintType.LEGAL_LIMIT, kind=m.GeometryKind.POLYGON, parts=((ring,),),
                           priority=0, reason=REASON, decided_by=PERSON, decided_on=date(2026, 12, 3), decision_uid=None, intention_uid=None, source_input=None,
                           source_fid=None, layer=cstore.layer_of(m.GeometryKind.POLYGON), fid=0)
        declaration = cprov.ParamDeclaration(values={m.ConstraintParam.BUFFER_IN: 0.0, m.ConstraintParam.BUFFER_OUT: 0.0, m.ConstraintParam.ACTIVE: True},
                                             source="Criterio de la prueba", decided_by=PERSON, reason=REASON)
        cprov.edit_constraints(cls.project, [row], params=declaration, srs_id=cls.project.record.crs_epsg)
        operations = _module("core.provenance.operations")
        sector = m.Sector(f"sector1{'0' * 26}", "sector_1", "Sector único", (ring,))
        handle = operations.begin_operation(cls.project, "core.edit_constraints", settings={"count": 0}, executor="blender")
        with cls.project.write_transaction() as conn:
            cstore.write_sectors(conn, (sector,), srs_id=cls.project.record.crs_epsg)
            handle.complete(conn, outputs=cstore.dataset_specs(crs_epsg=cls.project.record.crs_epsg), message="Sector de prueba")
        with cls.project.read() as conn:
            (sector,) = cstore.read_sectors(conn)
        handle = operations.begin_operation(cls.project, "core.edit_constraints", settings={"count": 0}, executor="blender")
        record = m.SearchRecord(uuid.uuid4().hex, handle.uid, sector.code, cstore.sector_sha256(sector), 25.0, PERSON, "2026-12-03T10:00:00Z")
        with cls.project.write_transaction() as conn:
            cstore.append_search(conn, record, ())
            handle.complete(conn, outputs=cstore.dataset_specs(crs_epsg=cls.project.record.crs_epsg), message="Búsqueda de prueba")

    @classmethod
    def write_grid(cls, name: str, values: np.ndarray) -> str:
        record = cls.project.record
        grid = _module("gis.grid").project_grid(record.window, float(record.grid_step_m))
        crs, vertical = cls.gis_store.project_references(cls.project)
        handle = _module("core.provenance.operations").begin_operation(cls.project, _module("gis.provenance").RESAMPLE, settings={"nombre": name},
                                                                       executor="blender")
        library, library_version = _module("gis.crs").crs_library()
        with cls.gis_store.ResultWriter(cls.project, handle) as out:
            out.raster(name, _module("gis.raster").Raster(grid, values, crs, vertical))
            records = out.commit(software={library: library_version}, message=REASON)
        return str(records[0].name)

    @classmethod
    def write_layer(cls, name: str, kind: str, entity: tuple[Any, ...], label: str, fields: dict[str, tuple[str, Any]], *, again: bool = False) -> None:
        """La capa ``gis_fea_…`` ``name`` con una entidad ``entity`` llamada ``label`` (como la deja la 006); ``again``: rehecha con contenido nuevo (como al editarla en QGIS)."""
        vector, datasets, builtin = _module("gis.vector"), _module("core.datasets"), _module("core.content.builtin")
        srs = int(cls.project.record.crs_epsg)
        columns = (vector.FieldColumn("nombre", "nombre", "TEXT"), *(vector.FieldColumn(field, field, sql) for field, (sql, _value) in fields.items()))
        values = {"nombre": (label,), **{field: (value,) for field, (_sql, value) in fields.items()}}
        layer = vector.FeatureLayer(kind, (1,), (entity,), columns, values)
        rows = cls.gis_store.feature_rows(layer, srs)
        marks = ", ".join("?" for _ in range(len(columns) + 2))
        handle = _module("core.provenance.operations").begin_operation(cls.project, LAYERS_TYPE, settings={"name": name}, executor="blender")
        with cls.project.write_transaction() as conn:
            if again:
                conn.execute(f'DELETE FROM "{name}"')
            else:
                names = ", ".join(f'"{column.column}" {column.sql_type}' for column in columns)
                conn.execute(f'CREATE TABLE "{name}" (fid INTEGER PRIMARY KEY NOT NULL, geom {layer.geometry_type}, {names})')
                conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'features', ?, '', ?)", (name, name, srs))
                conn.execute("INSERT INTO gpkg_geometry_columns (table_name, column_name, geometry_type_name, srs_id, z, m) VALUES (?, 'geom', ?, ?, 0, 0)",
                             (name, layer.geometry_type, srs))
            conn.executemany(f'INSERT INTO "{name}" VALUES ({marks})', rows)
            handle.complete(conn, outputs=(datasets.DatasetSpec(name, "gis", "vector", datasets.Store.GPKG, name, reader=builtin.GPKG_LAYER.id, role="features",
                                                                crs_epsg=srs, input_uid=None, immutable=False),), message="Capa de prueba de la rampa por guía")

    @classmethod
    def request(cls, name: str) -> Any:
        return cls.pit_model.PitRequest(name, cls.road_model.LayerFields(FLOORS, "nombre"), "up", cls.terrains[name], level_field="cota_m", profile=cls.bench,
                                        arc_tol_m=0.05, simplify_m=0.05, ramps=(cls.ramp,))

    @classmethod
    def calculate(cls, name: str) -> Any:
        found = None
        for step in cls.steps.pit_run(cls.project, cls.request(name), version=cls.v01.uid, masks=cls.masks):
            found = step.result if step.result is not None else found
        assert found is not None
        return found

    @classmethod
    def create(cls, name: str) -> str:
        return str(cls.calculate(name).create(decided_by=PERSON).handle.uid)

    def run_recompute(self) -> None:
        """«Recalcular lo obsoleto» con lo que registra la extensión (cada recálculo, en la cola de ``des``: en ``blender -b`` la mueve ``des_tick``)."""
        des_ops = _module("bl.ops.des")
        work = self.recompute.recompute_steps(self.project)
        for _ in range(20_000):
            try:
                next(work)
            except StopIteration:
                break
            des_ops.des_tick()
        else:
            self.fail("el recálculo no acaba")
        self.assertEqual(des_ops.pending_runs(), [])

    def rows(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    def current(self, code: str = CODE) -> str:
        entry = self.entities.registry(self.project, self.v01.uid).get(code)
        assert entry is not None and entry.operation_uid is not None, code
        return str(entry.operation_uid)

    def output(self, uid: str, role: str) -> tuple[str, str]:
        """El nombre y el hash de contenido del dato de papel ``role`` que escribió la operación ``uid``."""
        ((name, sha),) = self.rows("SELECT d.locator, d.content_sha256 FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
                                   "WHERE io.operation_uid = ? AND io.direction = 'out' AND io.role = ?", uid, role)
        return str(name), str(sha)

    def ramp_rows(self, uid: str) -> np.ndarray:
        table, _sha = self.output(uid, self.dprov.PIT_RAMPS_ROLE)
        return np.array(self.rows(f'SELECT x, y, level_m, half_width_m, left_m, right_m FROM "{table}" ORDER BY ramp, station'), dtype=np.float64)

    def stale(self, uid: str) -> list[tuple[Any, ...]]:
        return self.rows("SELECT cause_kind, subject_uid FROM gb_stale WHERE item_kind = 'operation' AND item_uid = ?", uid)

    def snapshot(self) -> tuple[Any, ...]:
        found = []
        for table in ("gb_operation", "gb_dataset", "gb_parameter", "gb_figure"):
            found.append(self.rows(f"SELECT count(*) FROM {table}")[0][0])
        files = sorted(str(path.relative_to(self.project.root)) for path in Path(self.project.root).rglob("*")
                       if path.is_file() and not path.name.endswith(("-journal", "-wal", "-shm")))
        return (*found, tuple(files))


class PitGuideProjectTest(GuideProject, unittest.TestCase):
    """La corta con una rampa por guía, en el proyecto de :class:`GuideProject`."""

    def test_a_the_pit_is_created_with_the_guided_ramp(self) -> None:
        """RF-032-02: la corta lleva la rampa: su eje y su banda en ``des_prl_`` (con los dos semianchos, 4 m), la capa de la guía como entrada y los valores de la
        rampa entre los parámetros que lee la operación."""
        rows = self.ramp_rows(self.first)
        self.assertGreater(len(rows), 5)
        np.testing.assert_allclose(rows[:, 3:], 4.0, atol=1e-12)
        self.assertAlmostEqual(float(rows[0, 2]), 401.0, delta=1e-9)
        inputs = self.rows("SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in'",
                           self.first)
        self.assertIn((GUIDES, self.dprov.ENTITY_LAYER_ROLE), inputs)
        read = {str(row[0]) for row in self.rows("SELECT key FROM gb_operation_param WHERE operation_uid = ?", self.first)}
        for name in ("type", "gradient_pct", "road_profile", "guide", "levels", "deviation_m", "margin_m", "mode", "hump_m"):
            self.assertIn(self.params.pitramp_key(self.ramp, name), read)
        for name in ("sense", "start", "transition_m", "landings", "turnouts", "switchbacks", "kv_m"):
            self.assertNotIn(self.params.pitramp_key(self.ramp, name), read)

    def test_b_a_new_guide_makes_it_stale_and_recomputing_gives_a_new_pit(self) -> None:
        """RF-032-21, RF-015-16: rehacer la guía deja la corta obsoleta con su causa; recalcular da lo que una corta nueva con la guía nueva (la superficie bit a bit, el eje y
        la banda a ≤ 10⁻⁹ m) y no lo de antes."""
        old = self.current()
        before = self.ramp_rows(old)
        self.write_layer(GUIDES, "line", ((absolute(GUIDE_B),),), "Guía este", {}, again=True)
        causes = self.stale(old)
        self.assertTrue(causes, "la guía cambió y la corta no quedó obsoleta")
        (guide_uid,) = self.rows("SELECT uid FROM gb_dataset WHERE name = ?", GUIDES)[0]
        self.assertIn(guide_uid, [subject for _kind, subject in causes])
        self.run_recompute()
        made = self.current()
        self.assertNotEqual(made, old)
        self.assertEqual(self.stale(made), [])
        twin = self.create("Corta gemela")
        self.assertEqual(self.output(made, self.dprov.ENTITY_SURFACE_ROLE)[1], self.output(twin, self.dprov.ENTITY_SURFACE_ROLE)[1])
        again, fresh = self.ramp_rows(made), self.ramp_rows(twin)
        self.assertEqual(again.shape, fresh.shape)
        self.assertLessEqual(float(np.max(np.abs(again - fresh))), 1e-9)
        self.assertGreater(float(np.max(np.abs(again[:3, :2] - before[:3, :2]))), 0.1)

    def test_c_a_changed_value_makes_it_stale(self) -> None:
        """RF-032-21: cambiar el margen de la rampa deja la corta obsoleta con el parámetro como causa."""
        old = self.current()
        key = self.params.pitramp_key(self.ramp, "margin_m")
        with self.project.write_transaction() as conn:
            _module("core.params").ParameterStore(self.project).change(conn, key, value=0.75, source=SOURCE, source_kind="person", decided_by=PERSON,
                                                                        reason="Se cambia el margen de la rampa", version=self.v01.uid)
        self.assertIn("parameter_changed", [kind for kind, _subject in self.stale(old)])

    def test_d_escape_leaves_nothing(self) -> None:
        """RF-032-25, RF-015-29: cerrar el cálculo en el paso de las rampas por guía no deja nada en el proyecto."""
        before = self.snapshot()
        work = self.steps.pit_run(self.project, self.request("Corta de Esc"), version=self.v01.uid, masks=self.masks)
        seen = False
        for step in work:
            if step.message == STEP:
                seen = True
                break
        work.close()
        self.assertTrue(seen)
        self.assertEqual(self.snapshot(), before)

    def test_e_the_version_layer_has_the_band_of_the_guided_ramp(self) -> None:
        """RF-032-23: tras lo que sigue a la orden de cortas, ``des_pit_v01`` lleva de la corta vigente el eje de la rampa por guía y su banda (un anillo cerrado con la cota de
        la rasante, a 4 m del eje), con la rampa; sin revueltas ni rellanos en esta guía, ``des_prl_`` no nombra ningún tramo."""
        for _step in _module("design.entity_store").after_entity_change(self.project, self.v01.uid):
            pass
        found = self.rows('SELECT kind, ramp, geom FROM "des_pit_v01" WHERE code = ? AND length(ramp) > 0 ORDER BY fid', CODE)
        self.assertEqual([(kind, ramp) for kind, ramp, _geom in found], [("ramp", self.ramp), ("band", self.ramp)])
        wkb = _module("core.gpkg.wkb")
        axis = np.asarray(wkb.decode_geometry(bytes(found[0][2]), external=True).coords, dtype=np.float64).reshape(-1, 3)
        ring = np.asarray(wkb.decode_geometry(bytes(found[1][2]), external=True).coords, dtype=np.float64).reshape(-1, 3)
        self.assertEqual(ring[0].tolist(), ring[-1].tolist())
        gap = np.min(np.hypot(*(ring[:, None, :2] - axis[None, :, :2]).transpose(2, 0, 1)), axis=1)
        np.testing.assert_allclose(gap, 4.0, atol=0.05)
        table, _sha = self.output(self.current(), self.dprov.PIT_RAMPS_ROLE)
        self.assertEqual(self.rows(f'SELECT DISTINCT stretch FROM "{table}"'), [(None,)])


if __name__ == "__main__":
    unittest.main()
