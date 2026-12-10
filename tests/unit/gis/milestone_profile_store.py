# SPDX-License-Identifier: GPL-3.0-or-later
"""El almacén de los perfiles en un proyecto (spec 028, T06; RF-028-02, RF-028-05, RF-028-06; plan 028 §5.2 y §5.8, 1; DIFF-028c).

Paso «hito» (``check.py --completo``): cada clase crea su proyecto, que tarda más de 1 s. Lo que no necesita proyecto está en
``test_profile_store.py``.

- **RF-028-05**: guardar un perfil (traza dibujada) o una serie (eje de una capa) escribe sus tres tablas como datos de la operación;
  leerlo da las cotas de un muestreo directo de las mismas superficies **bit a bit**; con solo superficies del proyecto vive en el
  proyecto (``gis.profile``, sin sufijo) y con una de la versión activa, en ella (``gis.profile_version``, tablas ``_v01``; DIFF-028c).
  Sin versión activa, una superficie de una versión se rechaza (``core.version_data_in_project``, D-14 de la 009) sin escribir nada.
- **RF-028-02**: cada superficie, con el nombre de su dato, su versión, su revisión (la abierta de su versión), su estado y su hash.
- **RF-028-06**: cuando cambia una superficie o la capa de la traza, el perfil queda obsoleto con su causa (la obsolescencia común,
  ``stale.item_causes``) y sus tablas no cambian; «Recalcular lo obsoleto» lo repite con lo vigente, y lo recalculado es, bit a bit,
  el muestreo de la superficie nueva (o de la traza nueva); otra vez al día.

Datos inventados: planos inclinados de 2 m en la ventana sintética de ``core_fixtures``.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from typing import Any, ClassVar

import numpy as np

from tests.support.core_fixtures import FakeClock, make_session, make_settings, project_tmp
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered

store = import_geoblender("gis.profile_store")
profiles = import_geoblender("gis.profiles")
gis_raster = import_geoblender("gis.raster")
gis_grid = import_geoblender("gis.grid")
gis_content = import_geoblender("gis.content")
gis_messages = import_geoblender("gis.messages")
writer = import_geoblender("gis.geotiff.writer")
contract = import_geoblender("core.provenance.contract")
operations = import_geoblender("core.provenance.operations")
recompute = import_geoblender("core.provenance.recompute")
readers = import_geoblender("core.content.readers")
builtin = import_geoblender("core.content.builtin")
datasets = import_geoblender("core.datasets.model")
registry = import_geoblender("core.datasets.registry")
gpkg_base = import_geoblender("core.gpkg.base")
wkb = import_geoblender("core.gpkg.wkb")
georef = import_geoblender("core.georef")
versions_read = import_geoblender("core.versions.read")
versions_store = import_geoblender("core.versions.store")
versions_model = import_geoblender("core.versions.model")
create = import_geoblender("core.project.create")
userdata = import_geoblender("core.userdata")

SESSION = make_session()
CATALOG = georef.load_catalog()
CRS = CATALOG.horizontal(25830)
VERTICAL = CATALOG.vertical(5782)
GRID = gis_grid.Grid(699_900.0, 4_400_100.0, 2.0, 2.0, 100, 80)
TRACE = np.array([[699_910.3, 4_399_960.7], [699_990.1, 4_400_010.2], [700_060.9, 4_399_980.4]])
AXIS = np.array([[699_920.0, 4_399_990.0], [700_040.0, 4_400_020.0]])
SURFACE_OP = contract.OperationDef("core.test_profile_surfaces", "1.0", "core", "Surfaces of the profile tests", False)
VERSION_OP = contract.OperationDef("core.test_profile_version_surfaces", "1.0", "core", "Version surfaces of the profile tests",
                                   False, scope="version")
LAYER = "gis_fea_ejes_prueba"
FEATURE = 7


def plane(level: float, *, hole: bool = False) -> Any:
    rows, cols = np.indices(GRID.shape, dtype=np.float64)
    values = level + 0.013 * cols + 0.031 * rows + np.sqrt(2.0) * 1e-3 * rows * cols
    if hole:
        values[30:50, 40:60] = np.nan
    return gis_raster.Raster(GRID, values, CRS, VERTICAL)


class ProfileProjectCase(unittest.TestCase):
    """Un proyecto por clase con V01, los lectores de contenido y los tipos de operación de los perfiles y de las pruebas
    registrados; ``gis_dtm_terreno`` (con un hueco) y ``gis_dtm_vuelo`` del proyecto, ``des_srf_diseno`` de V01 y la capa de ejes
    ``gis_fea_ejes_prueba`` con su línea 7."""

    project: ClassVar[Any]
    v1: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        for reader in (*builtin.CONTENT_READERS, *gis_content.CONTENT_READERS):
            if reader.id not in readers.READERS:
                readers.register_reader(reader)
                cls.addClassCleanup(readers.unregister_reader, reader.id)
        cls.enterClassContext(registered(SURFACE_OP, VERSION_OP, *store.OPERATIONS))
        folder = cls.enterClassContext(project_tmp("gb-028-t06-"))
        (folder / "proyectos").mkdir()
        cls.clock = FakeClock()
        cls.project = create.create_project(folder / "proyectos", make_settings(grid_step_m=2.0), SESSION,
                                            userdata.UserData(folder / "u"), clock=cls.clock).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.write_transaction() as conn:
            cls.v1, _revision = versions_store.create_version(conn, cls.project, feature="perfiles", title="Perfiles",
                                                              reason="Prueba de la 028")
        cls.project.refresh_header()
        cls.write_surface("gis_dtm_terreno", plane(600.0, hole=True))
        cls.write_surface("gis_dtm_vuelo", plane(605.0))
        cls.write_surface("des_srf_diseno", plane(590.0), module="des", version=cls.v1)
        cls.write_layer(AXIS)

    @classmethod
    def write_surface(cls, name: str, raster: Any, *, module: str = "gis", version: Any = None) -> None:
        """Escribe (o sustituye) la rejilla ``name`` con una operación de prueba del proyecto o de ``version``."""
        cls.clock.advance(minutes=1)
        locator = f"rasters/{name}.tif" if version is None else versions_model.version_locator(f"rasters/{name}.tif", version.code)
        writer.write_geotiff(raster, Path(cls.project.root, *locator.split("/")), profile="project")
        spec = datasets.DatasetSpec(name, module, "raster", datasets.Store.RASTERS, locator, reader=gis_content.GEOTIFF.id,
                                    role="surface", crs_epsg=CRS.epsg)
        op = SURFACE_OP if version is None else VERSION_OP
        handle = operations.begin_operation(cls.project, op.op_type, settings={"name": name}, executor="blender",
                                            version=None if version is None else version.uid)
        with cls.project.write_transaction() as conn:
            handle.complete(conn, outputs=[spec])

    @classmethod
    def write_layer(cls, line: np.ndarray) -> None:
        """Escribe (o cambia) la capa de ejes con su línea :data:`FEATURE`."""
        cls.clock.advance(minutes=1)
        spec = datasets.DatasetSpec(LAYER, "gis", "vector", datasets.Store.GPKG, LAYER, reader=builtin.GPKG_LAYER.id,
                                    role="features", crs_epsg=CRS.epsg)
        handle = operations.begin_operation(cls.project, SURFACE_OP.op_type, settings={"name": LAYER}, executor="blender")
        with cls.project.write_transaction() as conn:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (LAYER,)).fetchone() is None:
                gpkg_base.create_feature_table(conn, LAYER, "LINESTRING", CRS.epsg, False,
                                               (gpkg_base.ColumnDef("code", "TEXT"),), "Ejes de prueba")
            conn.execute(f'DELETE FROM "{LAYER}"')
            conn.execute(f'INSERT INTO "{LAYER}" (fid, geom, code) VALUES (?, ?, ?)',
                         (FEATURE, wkb.encode_geometry("LINESTRING", line, CRS.epsg, False), "eje"))
            handle.complete(conn, outputs=[spec])

    def record(self, name: str, version_uid: str = "") -> Any:
        with self.project.read() as conn:
            return registry.get(conn, name, version_uid=version_uid)

    def tables(self) -> set[str]:
        with self.project.read() as conn:
            return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE name LIKE 'gis_prf_%'")}

    def recompute_all(self) -> Any:
        steps = list(recompute.recompute_steps(self.project))
        outcome = steps[-1].result
        self.assertTrue(outcome.results)
        self.assertEqual({str(result.status) for result in outcome.results}, {"done"})
        return outcome

    def assertSampled(self, stored: Any, surfaces: list[tuple[str, Any]], traces: list[np.ndarray], step: float) -> None:
        """Las cotas guardadas son, bit a bit, el muestreo directo de ``surfaces`` en las estaciones de cada traza."""
        self.assertEqual(len(stored.sections), len(traces))
        for section, trace in zip(stored.sections, traces, strict=True):
            expected = profiles.sample_profile(profiles.stations(trace, step), surfaces)
            self.assertEqual(section.trace.tobytes(), np.asarray(trace, dtype=np.float64).tobytes())
            self.assertEqual(section.profile.stations.s.tobytes(), expected.stations.s.tobytes())
            self.assertEqual(section.profile.stations.x.tobytes(), expected.stations.x.tobytes())
            self.assertEqual(section.profile.z.tobytes(), expected.z.tobytes())
            self.assertEqual(section.profile.holes, expected.holes)


class ProjectProfileTest(ProfileProjectCase):
    def test_saved_stale_and_recomputed_on_demand(self) -> None:
        """RF-028-05, RF-028-02, RF-028-06: el perfil de dos superficies del proyecto vive en el proyecto (``gis.profile``,
        ``gis_prf_norte_*`` sin sufijo) aunque haya una versión activa; sus cotas son las del muestreo directo bit a bit, también el
        hueco; cada superficie con su dato, sin versión ni revisión, vigente y con su hash. Al cambiar «Terreno», queda obsoleto con
        su causa y sus tablas no cambian; «Recalcular lo obsoleto» lo repite con la superficie nueva (bit a bit) y vuelve a estar al
        día; guardarlo otra vez con el mismo nombre sustituye su contenido."""
        surfaces = [store.SurfaceInput("Terreno", "gis_dtm_terreno"), store.SurfaceInput("Vuelo", "gis_dtm_vuelo")]
        stored = store.save_profile(self.project, "Norte", surfaces, step_m=3.0, trace=TRACE, version=self.v1.uid)
        self.assertEqual((stored.op_type, stored.version_uid, stored.kind), ("gis.profile", "", "profile"))
        self.assertEqual([record.locator for record in stored.records],
                         ["gis_prf_norte_trace", "gis_prf_norte_st", "gis_prf_norte_srf"])
        self.assertSampled(stored, [("Terreno", plane(600.0, hole=True)), ("Vuelo", plane(605.0))], [TRACE], 3.0)
        self.assertTrue(stored.sections[0].profile.holes[0])
        hashes = [self.record(name).content_sha256 for name in ("gis_dtm_terreno", "gis_dtm_vuelo")]
        self.assertEqual([(item.surface, item.ref, item.version_uid, item.revision, item.status, item.sha256)
                          for item in stored.surfaces],
                         [("Terreno", "gis_dtm_terreno", "", "", "current", hashes[0]),
                          ("Vuelo", "gis_dtm_vuelo", "", "", "current", hashes[1])])
        self.assertEqual(store.profile_causes(self.project, "Norte"), frozenset())

        self.write_surface("gis_dtm_terreno", plane(603.5, hole=True))
        self.assertTrue(store.profile_causes(self.project, "Norte"))
        unchanged = store.read_profile(self.project, "Norte")
        self.assertEqual(unchanged.sections[0].profile.z.tobytes(), stored.sections[0].profile.z.tobytes())

        self.recompute_all()
        again = store.read_profile(self.project, "Norte")
        self.assertNotEqual(again.operation_uid, stored.operation_uid)
        self.assertSampled(again, [("Terreno", plane(603.5, hole=True)), ("Vuelo", plane(605.0))], [TRACE], 3.0)
        self.assertEqual(again.surfaces[0].sha256, self.record("gis_dtm_terreno").content_sha256)
        self.assertEqual(store.profile_causes(self.project, "Norte"), frozenset())

        resaved = store.save_profile(self.project, "Norte", surfaces[1:], step_m=5.0, trace=TRACE[::-1].copy())
        self.assertSampled(resaved, [("Vuelo", plane(605.0))], [TRACE[::-1].copy()], 5.0)
        self.assertEqual(self.tables(), {"gis_prf_norte_trace", "gis_prf_norte_st", "gis_prf_norte_srf"})

    def test_series_from_a_layer_follows_its_axis(self) -> None:
        """RF-028-05, RF-028-06 (RF-028-07): la serie desde el eje de una capa del proyecto guarda cada transversal con su PK y el
        longitudinal; la capa es una entrada, así que al mover su línea la serie queda obsoleta, y al recalcularla se lee la línea
        nueva."""
        surfaces = [store.SurfaceInput("Vuelo", "gis_dtm_vuelo")]
        stored = store.save_series(self.project, "Eje", surfaces, step_m=2.0, start_m=0.0, spacing_m=30.0, left_m=20.0,
                                   right_m=15.0, longitudinal=True, axis_layer=store.TraceLayer(LAYER, FEATURE))
        expected = profiles.series(AXIS, 0.0, 30.0, 20.0, 15.0, longitudinal=True)
        self.assertEqual([section.name for section in stored.sections],
                         [*(item.name for item in expected.profiles), store.LONGITUDINAL_NAME])
        self.assertEqual([section.pk_m for section in stored.sections], [*(item.pk_m for item in expected.profiles), None])
        self.assertSampled(stored, [("Vuelo", plane(605.0))], [*(item.trace for item in expected.profiles), AXIS], 2.0)
        self.assertEqual(store.profile_causes(self.project, "Eje"), frozenset())

        moved = AXIS + np.array([[0.0, 0.0], [5.5, -12.25]])
        self.write_layer(moved)
        self.assertTrue(store.profile_causes(self.project, "Eje"))
        self.recompute_all()
        again = store.read_profile(self.project, "Eje")
        expected = profiles.series(moved, 0.0, 30.0, 20.0, 15.0, longitudinal=True)
        self.assertSampled(again, [("Vuelo", plane(605.0))], [*(item.trace for item in expected.profiles), moved], 2.0)
        self.write_layer(AXIS)
        self.recompute_all()


class VersionProfileTest(ProfileProjectCase):
    def test_lives_in_the_version_of_its_surfaces(self) -> None:
        """RF-028-05, RF-028-02 (D-7, DIFF-028c): con una superficie de V01, el perfil es de V01 (``gis.profile_version``, tablas
        ``gis_prf_corte_*_v01``) y su superficie de versión dice su versión y la revisión abierta; sin versión activa se rechaza
        (``core.version_data_in_project``) y no se escribe ninguna tabla. Al cambiar la superficie de V01 queda obsoleto y se
        recalcula en su versión."""
        surfaces = [store.SurfaceInput("Terreno", "gis_dtm_terreno"), store.SurfaceInput("Diseño", "des_srf_diseno")]
        with self.assertRaises(versions_model.VersionError) as caught:
            store.save_profile(self.project, "Corte", surfaces, step_m=4.0, trace=TRACE)
        self.assertEqual(caught.exception.code, "core.version_data_in_project")
        self.assertEqual(self.tables(), set())

        stored = store.save_profile(self.project, "Corte", surfaces, step_m=4.0, trace=TRACE, version=self.v1.code)
        self.assertEqual((stored.op_type, stored.version_uid), ("gis.profile_version", self.v1.uid))
        self.assertEqual([record.locator for record in stored.records],
                         ["gis_prf_corte_trace_v01", "gis_prf_corte_st_v01", "gis_prf_corte_srf_v01"])
        self.assertSampled(stored, [("Terreno", plane(600.0, hole=True)), ("Diseño", plane(590.0))], [TRACE], 4.0)
        with self.project.read() as conn:
            opened = versions_read.open_revision(conn, self.v1.uid)
        design = self.record("des_srf_diseno", self.v1.uid)
        self.assertEqual([(item.ref, item.version_uid, item.revision, item.status, item.sha256) for item in stored.surfaces],
                         [("gis_dtm_terreno", "", "", "current", self.record("gis_dtm_terreno").content_sha256),
                          ("des_srf_diseno", self.v1.uid, opened.uid, "current", design.content_sha256)])
        with self.assertRaises(gis_messages.GisError) as missing:
            store.read_profile(self.project, "Corte")
        self.assertEqual(missing.exception.code, "gis.profile_unknown")

        self.write_surface("des_srf_diseno", plane(588.0), module="des", version=self.v1)
        self.assertTrue(store.profile_causes(self.project, "Corte", version_uid=self.v1.uid))
        self.recompute_all()
        again = store.read_profile(self.project, "Corte", version_uid=self.v1.uid)
        self.assertEqual(again.op_type, "gis.profile_version")
        self.assertSampled(again, [("Terreno", plane(600.0, hole=True)), ("Diseño", plane(588.0))], [TRACE], 4.0)
        self.assertEqual(store.profile_causes(self.project, "Corte", version_uid=self.v1.uid), frozenset())


if __name__ == "__main__":
    unittest.main()
