# SPDX-License-Identifier: GPL-3.0-or-later
"""El trabajo de las curvas de diseño en Blender (spec 028, T15; HU-028-3; RF-028-15, RF-028-24; plan 028 §5.3 «Trabajos»; principio 7).

Un proyecto propio (120 × 100 m en celdas de 2 m) con la versión V01 y su superficie de diseño ``des_srf_plano``, un plano inclinado
inventado (de 296,3 a 333,8 m). Lo demás es de verdad: ``bl.ops.des_contours`` lanza la operación ``des.design_contours`` con su trabajo
``des_design_contours`` (``design.jobs``) por el monitor de los trabajos, y el hilo de Blender escribe lo que deja en ``out/``.

- RF-028-15, RF-028-24 (a): habilitar registra el tipo de trabajo, el tipo de operación (con su recálculo de ``bl``) y el parámetro
  ``des.contours.index_offset_m``; lanzarlo deja la operación «en curso» con su trabajo y, al terminar, ``des_dcn_plano_v01`` con las curvas
  del cálculo directo **bit a bit**, la superficie como entrada, el desfase del diseño consumido (−0,25 m «sin confirmar») y el ejecutor y
  el identificador del trabajo; **el worker no abre la base de datos del proyecto** (ninguna conexión de SQLite desde su hilo) ni recibe
  ninguna ruta suya en la petición.
- RF-028-24, RF-008-19 (b): cancelado a mitad (el trabajo, parado en su primer aviso ≥ 50 %), la operación queda «cancelada» con su motivo y
  **el proyecto como estaba**: ningún dato, tabla ni fichero nuevo.
- RF-008-26 (c): cambiada la superficie, «Recalcular lo obsoleto» (``core.provenance.recompute``) relanza el trabajo y deja las curvas de la
  superficie nueva en una operación que sustituye a la anterior.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import dataclasses
import hashlib
import importlib
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar
from unittest import mock

import numpy as np

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.trees import remove_tree

WEST, NORTH = 512_000.0, 4_301_000.0
COLS, ROWS, STEP_M = 60, 50, 2.0
VERSION_OP = "core.test_design_contours_job"
SURFACE = "des_srf_plano"
WORKER = "des_design_contours"
OP_TYPE = "des.design_contours"
RULES = {"interval_m": 1.0, "index_every_m": 5.0, "simplify_m": 0.0, "min_length_m": 0.0}
JOB_WAIT_S = 60.0
MIDWAY = 0.5
NOT_PROJECT_DATA = ("cache",)
DATABASE_FILES = ("project.gpkg", "project.gpkg-journal", ".lock")


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def plane(level: float = 296.3) -> np.ndarray:
    """Un plano inclinado (inventado) en la rejilla de la prueba: corta las maestras de 300 a 330 m."""
    rows, cols = np.indices((ROWS, COLS), dtype=np.float64)
    return level + 0.41 * cols + 0.27 * rows


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class _Gate:
    """El trabajo parado en su primer aviso de progreso ≥ :data:`MIDWAY` hasta que la prueba lo suelta."""

    def __init__(self, info: Any) -> None:
        self.reached = threading.Event()
        self.release = threading.Event()
        self._real = info.run
        self.info = dataclasses.replace(info, run=self._run)

    def _run(self, ctx: Any) -> Any:
        gate = self

        class Pausing:
            def __getattr__(self, name: str) -> Any:
                return getattr(ctx, name)

            def progress(self, frac: float, msg: str = "") -> None:
                if frac >= MIDWAY and not gate.reached.is_set():
                    gate.reached.set()
                    gate.release.wait(JOB_WAIT_S)
                ctx.progress(frac, msg)

        return self._real(Pausing())


class _Spy:
    """``sqlite3.connect`` con lo que abre cada hilo apuntado (la base de datos que se abre, por hilo)."""

    def __init__(self) -> None:
        self.opened: list[tuple[int, str]] = []
        self._real = sqlite3.connect

    def __call__(self, database: Any, *args: Any, **kwargs: Any) -> Any:
        self.opened.append((threading.get_ident(), str(database)))
        return self._real(database, *args, **kwargs)


class DesignContoursJobTest(unittest.TestCase):
    """La extensión habilitada y un proyecto con V01 y su superficie de diseño para toda la clase."""

    project: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t15-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.jobs_ops = _module("bl.ops.jobs")
        cls.des_contours = _module("bl.ops.des_contours")
        cls.contract = _module("core.provenance.contract")
        cls.catalog = _module("jobs.catalog")
        cls.design_contours = _module("design.design_contours")
        cls.design_jobs = _module("design.jobs")
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(
            window=(WEST, NORTH - ROWS * STEP_M, WEST + COLS * STEP_M, NORTH), grid_step_m=STEP_M))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.contract.register_operation(cls.contract.OperationDef(VERSION_OP, "1.0", "core", "Surfaces of the tests", False,
                                                                  scope="version"))
        cls.addClassCleanup(cls.contract.unregister_operation, VERSION_OP)
        with cls.project.write_transaction() as conn:
            cls.v1, _revision = _module("core.versions.store").create_version(conn, cls.project, feature="curvas", title="Curvas",
                                                                             reason="Prueba de la 028")
        cls.project.refresh_header()
        cls.raster = cls.write_surface(plane())
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break

    @classmethod
    def write_surface(cls, values: np.ndarray) -> Any:
        """Escribe (o sustituye) la superficie de diseño de V01 con una operación de prueba de la versión; devuelve su ``Raster``."""
        gis_store, datasets = _module("gis.store"), _module("core.datasets.model")
        grid = _module("gis.grid").Grid(WEST, NORTH, STEP_M, STEP_M, COLS, ROWS)
        crs, vertical = gis_store.project_references(cls.project)
        raster = _module("gis.raster").Raster(grid, values, crs, vertical)
        locator = _module("core.versions.model").version_locator(f"rasters/{SURFACE}.tif", cls.v1.code)
        _module("gis.geotiff.writer").write_geotiff(raster, Path(cls.project.root, *locator.split("/")), profile="project")
        spec = datasets.DatasetSpec(SURFACE, "des", "raster", datasets.Store.RASTERS, locator,
                                    reader=_module("gis.content").GEOTIFF.id, role="surface", crs_epsg=crs.epsg)
        handle = _module("core.provenance.operations").begin_operation(cls.project, VERSION_OP, settings={"name": SURFACE},
                                                                         executor="blender", version=cls.v1.uid)
        with cls.project.write_transaction() as conn:
            handle.complete(conn, outputs=[spec])
        return raster

    def setUp(self) -> None:
        self.addCleanup(self.jobs_ops.MONITOR.stop)

    # --- Ayudas -------------------------------------------------------------------------------

    def launch(self, name: str) -> tuple[Any, Any]:
        """Lanza las curvas ``name`` de la superficie de V01 con las reglas de la prueba; su operación y su trabajo."""
        return self.des_contours.start_design_contours(self.project, SURFACE, version=self.v1.uid, name=name, **RULES)

    def settle(self) -> None:
        """Avanza a mano el monitor de los trabajos hasta que no queda ninguno en marcha ni pendiente de incorporar."""
        runner = self.jobs_ops.MONITOR.runner
        deadline = time.monotonic() + JOB_WAIT_S
        while time.monotonic() < deadline:
            self.jobs_ops.tick()
            if not any(snapshot.active for snapshot in runner.snapshots()) and not self.session.pending_ingests():
                self.jobs_ops.tick()
                return
            time.sleep(0.002)
        self.fail("el trabajo no termina")

    def rows(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    def operation(self, uid: str) -> tuple[Any, ...]:
        (row,) = self.rows("SELECT op_type, status, status_reason, settings, executor, job_uid, supersedes_uid FROM gb_operation "
                           "WHERE uid = ?", uid)
        return row

    def state(self) -> tuple[Any, ...]:
        """Lo que es del proyecto: sus ficheros (fuera de la caché y de la base de datos) con su sha256, sus datos y sus tablas."""
        root = Path(self.project.root)
        files = {path.relative_to(root).as_posix(): _sha(path) for path in sorted(root.rglob("*"))
                 if path.is_file() and path.relative_to(root).parts[0] not in NOT_PROJECT_DATA and path.name not in DATABASE_FILES}
        return (files, self.rows("SELECT uid, name, locator, content_sha256, status FROM gb_dataset ORDER BY uid"),
                self.rows("SELECT table_name FROM gpkg_contents ORDER BY table_name"))

    def assertSame(self, found: Any, expected: list[Any]) -> None:  # noqa: N802 - unittest
        self.assertGreater(len(expected), 0)
        self.assertEqual(len(found), len(expected))
        for got, want in zip(found, expected, strict=True):
            self.assertEqual((got.elevation, got.is_index, got.closed), (want.elevation, want.is_index, want.closed))
            self.assertEqual(got.xyz.tobytes(), want.xyz.tobytes())

    # --- Pruebas ------------------------------------------------------------------------------

    def test_a_launched_finished_and_written_by_blender(self) -> None:
        """RF-028-15, RF-028-24 (principio 7): lo registrado al habilitar; el trabajo escribe en ``out/`` y el hilo de Blender, el dato
        ``des_dcn_plano_v01`` con su procedencia y las curvas del cálculo directo bit a bit; el worker no abre la base de datos del
        proyecto ni lleva rutas suyas en la petición."""
        info = self.catalog.WORKERS[WORKER]
        self.assertIs(info, self.design_jobs.WORKER_INFOS_BY_NAME[WORKER])
        definition = self.contract.OPERATIONS[OP_TYPE]
        self.assertIs(definition.recompute, self.des_contours.recompute_design_contours)
        self.assertIsNone(definition.reproduce)
        self.assertEqual(definition.scope, "version")
        offset = _module("core.params").DEFINITIONS["des.contours.index_offset_m"]
        self.assertIs(offset, _module("design.params").CONTOUR_PARAMS["des.contours.index_offset_m"])

        spy = _Spy()
        threads: list[int] = []

        def watched(ctx: Any) -> Any:
            threads.append(threading.get_ident())
            return info.run(ctx)

        with (mock.patch.dict(self.catalog._REGISTRY, {WORKER: dataclasses.replace(info, run=watched)}),  # noqa: SLF001
              mock.patch.object(sqlite3, "connect", spy)):
            handle, job = self.launch("Plano")
            self.assertEqual(self.operation(handle.uid)[1], "running")
            request = (Path(job.job_dir.path) / "request.json").read_text("utf-8")
            self.settle()
        root = str(Path(self.project.root))
        for shown in (root, root.replace("\\", "/"), json.dumps(root)[1:-1]):
            self.assertNotIn(shown, request)
        self.assertEqual(len(threads), 1)
        self.assertNotEqual(threads[0], threading.get_ident())
        self.assertEqual([path for ident, path in spy.opened if ident == threads[0]], [])
        op_type, status, reason, settings, executor, job_uid, _ = self.operation(handle.uid)
        self.assertEqual((op_type, status, reason, executor, job_uid), (OP_TYPE, "done", None, "job_thread", job.job_uid))
        self.assertEqual(json.loads(settings), {"name": "Plano", "surface": SURFACE, "base_m": 0.0, **RULES})
        used = self.rows("SELECT key, value, unconfirmed FROM gb_operation_param WHERE operation_uid = ?", handle.uid)
        self.assertEqual(used, [("des.contours.index_offset_m", "-0.25", 1)])
        inputs = self.rows("SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
                           "WHERE io.operation_uid = ? AND io.direction = 'in'", handle.uid)
        self.assertEqual(inputs, [(SURFACE, "surface")])
        (dataset,) = self.rows("SELECT name, locator, operation_uid, content_sha256 FROM gb_dataset WHERE name = 'des_dcn_plano' "
                               "AND status = 'current'")
        self.assertEqual(dataset[:3], ("des_dcn_plano", "des_dcn_plano_v01", handle.uid))
        self.assertTrue(dataset[3])
        expected = self.design_contours.design_contours(self.raster, **RULES)
        self.assertSame(self.design_contours.read_design_contours(self.project, "Plano", version_uid=self.v1.uid), expected)

    def test_b_cancelled_midway_leaves_the_project_as_it_was(self) -> None:
        """RF-028-24, RF-008-19: cancelado en mitad del cálculo, la operación queda «cancelada» con su motivo, ya incorporada, y el
        proyecto, como estaba."""
        before = self.state()
        gate = _Gate(self.catalog.WORKERS[WORKER])
        with mock.patch.dict(self.catalog._REGISTRY, {WORKER: gate.info}):  # noqa: SLF001
            try:
                handle, job = self.launch("Cancelada")
                deadline = time.monotonic() + JOB_WAIT_S
                while not gate.reached.wait(0.002):
                    self.jobs_ops.tick()
                    if time.monotonic() > deadline:
                        self.fail("el trabajo no llega a la mitad")
                self.assertTrue(self.jobs_ops.MONITOR.runner.cancel(job.job_uid))
            finally:
                gate.release.set()
            self.settle()
        _type, status, reason, *_ = self.operation(handle.uid)
        self.assertEqual(status, "cancelled")
        self.assertTrue(reason and "cancel" in reason.lower(), reason)
        self.assertNotIn(handle.uid, self.session.pending_ingests().values())
        self.assertEqual(self.state(), before)
        self.assertEqual(self.rows("SELECT name FROM gb_dataset WHERE name = 'des_dcn_cancelada'"), [])

    def test_c_recompute_relaunches_the_job(self) -> None:
        """RF-008-26: cambiada la superficie, «Recalcular lo obsoleto» relanza el trabajo y deja las curvas de la nueva, bit a bit, en una
        operación hecha por un trabajo que sustituye a la anterior."""
        handle, _job = self.launch("Recalculada")
        self.settle()
        lowered = type(self).write_surface(plane(294.1))
        self.addCleanup(lambda: setattr(type(self), "raster", type(self).write_surface(plane())))
        steps = _module("core.provenance.recompute").recompute_steps(self.project)
        for step in steps:
            self.jobs_ops.tick()
            time.sleep(0.002)
        self.settle()
        self.assertIn("done", [str(unit.status) for unit in step.result.results])
        (new_uid,) = self.rows("SELECT uid FROM gb_operation WHERE supersedes_uid = ?", handle.uid)[0]
        _type, status, _reason, _settings, executor, job_uid, _ = self.operation(new_uid)
        self.assertEqual((status, executor), ("done", "job_thread"))
        self.assertTrue(job_uid)
        self.assertSame(self.design_contours.read_design_contours(self.project, "Recalculada", version_uid=self.v1.uid),
                        self.design_contours.design_contours(lowered, **RULES))


if __name__ == "__main__":
    unittest.main()
