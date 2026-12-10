# SPDX-License-Identifier: GPL-3.0-or-later
"""Las curvas de diseño en un proyecto (spec 028, T14; RF-028-15; plan 028 §5.2; D-4).

Una clase con su proyecto (unos 0,5 s: va en el «verde»). Lo que no necesita proyecto está en ``test_design_contours.py``.

- **RF-028-15**: guardar las curvas de una superficie en la versión activa escribe ``des_dcn_<nombre>_<vNN>`` como dato de la
  operación ``des.design_contours`` (de versión), con la superficie como entrada ``Use`` (papel ``surface``) y los parámetros que no
  se teclean consumidos —el desfase del diseño, −0,25 m «sin confirmar» (D-4)—; leerlas da las del cálculo directo **bit a bit**. Lo
  tecleado va en los ajustes y no se consume.
- **RF-008-26**: cuando cambia la superficie, «Recalcular lo obsoleto» las repite con la nueva; sin versión, se rechaza sin escribir.

Datos inventados: la corta escalonada sintética de ``test_design_contours`` en una rejilla de 1 m, del proyecto y de V01.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any, ClassVar

from tests.support.core_fixtures import FakeClock, make_session, make_settings, project_tmp
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design import test_design_contours as cases

design_contours = import_geoblender("design.design_contours")
design_params = import_geoblender("design.params")
provenance = import_geoblender("design.provenance")
gis_params = import_geoblender("gis.params")
gis_content = import_geoblender("gis.content")
gis_raster = import_geoblender("gis.raster")
writer = import_geoblender("gis.geotiff.writer")
core_params = import_geoblender("core.params")
contract = import_geoblender("core.provenance.contract")
operations = import_geoblender("core.provenance.operations")
recompute = import_geoblender("core.provenance.recompute")
readers = import_geoblender("core.content.readers")
builtin = import_geoblender("core.content.builtin")
datasets = import_geoblender("core.datasets.model")
registry = import_geoblender("core.datasets.registry")
versions_store = import_geoblender("core.versions.store")
versions_model = import_geoblender("core.versions.model")
create = import_geoblender("core.project.create")
userdata = import_geoblender("core.userdata")

SESSION = make_session()
SURFACE_OP = contract.OperationDef("core.test_contour_surfaces", "1.0", "core", "Surfaces of the contour tests", False)
VERSION_OP = contract.OperationDef("core.test_contour_version_surfaces", "1.0", "core", "Version surfaces of the contour tests",
                                   False, scope="version")
RULES = {"interval_m": 1.0, "index_every_m": 5.0, "simplify_m": 0.2, "min_length_m": 2.5}
KEYS = ("gis.contours.interval_m", "gis.contours.index_every_m", "des.contours.index_offset_m", "gis.contours.simplify_m",
        "gis.contours.min_length_m")


def _register_params(case: type[unittest.TestCase]) -> None:
    """Registra las definiciones de las curvas de la 006 y la del diseño que falten y las quita al terminar (las de otro se quedan)."""
    for module, definitions in (("gis", gis_params.DEFINITIONS), ("des", design_params.CONTOUR_DEFINITIONS)):
        missing = tuple(item for item in definitions if item.key not in core_params.DEFINITIONS)
        if not missing:
            continue
        core_params.register_definitions(missing)

        def undo(module: str = module, mine: tuple[Any, ...] = missing) -> None:
            ids = {id(item) for item in mine}
            others = [item for item in core_params.DEFINITIONS.values() if item.module == module and id(item) not in ids]
            core_params.unregister_definitions(module)
            if others:
                core_params.register_definitions(others)

        case.addClassCleanup(undo)


class DesignContoursProjectTest(unittest.TestCase):
    """Un proyecto con V01, la superficie ``gis_dtm_corta`` del proyecto y ``des_srf_corta`` de V01."""

    project: ClassVar[Any]
    v1: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        for reader in (*builtin.CONTENT_READERS, *gis_content.CONTENT_READERS):
            if reader.id not in readers.READERS:
                readers.register_reader(reader)
                cls.addClassCleanup(readers.unregister_reader, reader.id)
        _register_params(cls)
        defs = provenance.contour_operation_defs({provenance.DESIGN_CONTOURS: design_contours.recompute_design_contours})
        cls.enterClassContext(registered(SURFACE_OP, VERSION_OP, *defs))
        folder = cls.enterClassContext(project_tmp("gb-028-t14-"))
        (folder / "proyectos").mkdir()
        cls.clock = FakeClock()
        cls.project = create.create_project(folder / "proyectos", make_settings(grid_step_m=1.0), SESSION,
                                            userdata.UserData(folder / "u"), clock=cls.clock).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.write_transaction() as conn:
            cls.v1, _revision = versions_store.create_version(conn, cls.project, feature="curvas", title="Curvas",
                                                              reason="Prueba de la 028")
        cls.project.refresh_header()
        cls.raster, _flat = cases.stepped_pit(ripple_m=5e-4)
        cls.write_surface("gis_dtm_corta", cls.raster)
        cls.write_surface("des_srf_corta", cls.raster, module="des", version=cls.v1)

    @classmethod
    def write_surface(cls, name: str, raster: Any, *, module: str = "gis", version: Any = None) -> None:
        """Escribe (o sustituye) la rejilla ``name`` con una operación de prueba del proyecto o de ``version``."""
        cls.clock.advance(minutes=1)
        locator = f"rasters/{name}.tif" if version is None else versions_model.version_locator(f"rasters/{name}.tif", version.code)
        writer.write_geotiff(raster, Path(cls.project.root, *locator.split("/")), profile="project")
        spec = datasets.DatasetSpec(name, module, "raster", datasets.Store.RASTERS, locator, reader=gis_content.GEOTIFF.id,
                                    role="surface", crs_epsg=cases.CRS.epsg)
        op = SURFACE_OP if version is None else VERSION_OP
        handle = operations.begin_operation(cls.project, op.op_type, settings={"name": name}, executor="blender",
                                            version=None if version is None else version.uid)
        with cls.project.write_transaction() as conn:
            handle.complete(conn, outputs=[spec])

    def assertSame(self, found: tuple[Any, ...], expected: list[Any]) -> None:
        self.assertEqual(len(found), len(expected))
        for got, want in zip(found, expected, strict=True):
            self.assertEqual((got.elevation, got.is_index, got.closed), (want.elevation, want.is_index, want.closed))
            self.assertEqual(got.xyz.tobytes(), want.xyz.tobytes())

    def operation(self, uid: str) -> tuple[dict[str, Any], dict[str, Any], list[tuple[str, str]]]:
        with self.project.read() as conn:
            settings = json.loads(conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (uid,)).fetchone()[0])
            used = {key: (json.loads(value), bool(unconfirmed)) for key, value, unconfirmed in conn.execute(
                "SELECT key, value, unconfirmed FROM gb_operation_param WHERE operation_uid = ?", (uid,))}
            inputs = [(str(name), str(role)) for name, role in conn.execute(
                "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
                "WHERE io.operation_uid = ? AND io.direction = 'in' ORDER BY io.fid", (uid,))]
        return settings, used, inputs

    def test_a_saved_in_the_version_with_its_provenance(self) -> None:
        """RF-028-15 (plan §5.2): las curvas de la superficie de V01 viven en V01 (``des_dcn_corta_v01``), con la superficie como
        entrada y los cinco parámetros consumidos (el desfase del diseño, −0,25 m «sin confirmar»); leídas, las del cálculo directo bit a
        bit. Con el desfase tecleado a 0, va en los ajustes, no se consume y las curvas son las de la 006."""
        (record,) = design_contours.save_design_contours(self.project, "des_srf_corta", version=self.v1.uid, name="Corta", **RULES)
        self.assertEqual((record.name, record.module, record.kind, record.locator, record.crs_epsg),
                         ("des_dcn_corta", "des", "vector", "des_dcn_corta_v01", 25830))
        expected = design_contours.design_contours(self.raster, **RULES)
        self.assertSame(design_contours.read_design_contours(self.project, "Corta", version_uid=self.v1.uid), expected)
        settings, used, inputs = self.operation(record.operation_uid)
        self.assertEqual(settings, {"name": "Corta", "surface": "des_srf_corta", "base_m": 0.0, **RULES})
        self.assertEqual(used, {"des.contours.index_offset_m": (-0.25, True)})
        self.assertEqual(inputs, [("des_srf_corta", "surface")])

        (plain,) = design_contours.save_design_contours(self.project, "gis_dtm_corta", version=self.v1.uid, name="Sin desfase",
                                                        index_offset_m=0.0)
        settings, used, inputs = self.operation(plain.operation_uid)
        self.assertEqual(settings["index_offset_m"], 0.0)
        self.assertEqual(sorted(used), sorted(set(KEYS) - {"des.contours.index_offset_m"}))
        self.assertEqual(inputs, [("gis_dtm_corta", "surface")])
        self.assertSame(design_contours.read_design_contours(self.project, "Sin desfase", version_uid=self.v1.uid),
                        design_contours.design_contours(self.raster, index_offset_m=0.0))

    def test_b_recomputed_when_the_surface_changes(self) -> None:
        """RF-008-26: al cambiar la superficie, «Recalcular lo obsoleto» repite las curvas con la nueva (bit a bit) en una operación nueva;
        sin versión, guardar se rechaza sin escribir nada."""
        (record,) = design_contours.save_design_contours(self.project, "gis_dtm_corta", version=self.v1.uid, name="Cambia", **RULES)
        lowered = gis_raster.Raster(self.raster.grid, self.raster.values - 2.5, self.raster.crs, self.raster.vertical)
        self.write_surface("gis_dtm_corta", lowered)
        outcome = list(recompute.recompute_steps(self.project))[-1].result
        self.assertIn("done", {str(result.status) for result in outcome.results})
        with self.project.read() as conn:
            again = registry.get(conn, "des_dcn_cambia", version_uid=self.v1.uid)
        self.assertNotEqual(again.operation_uid, record.operation_uid)
        self.assertSame(design_contours.read_design_contours(self.project, "Cambia", version_uid=self.v1.uid),
                        design_contours.design_contours(lowered, **RULES))
        with self.project.read() as conn:
            before = conn.execute("SELECT count(*) FROM gb_operation").fetchone()[0]
        with self.assertRaises(Exception):
            design_contours.save_design_contours(self.project, "gis_dtm_corta", version=None, name="Sin versión")  # type: ignore[arg-type]
        with self.project.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM gb_operation").fetchone()[0], before)
            self.assertIsNone(registry.get(conn, "des_dcn_sin_version", version_uid=self.v1.uid))


if __name__ == "__main__":
    unittest.main()
