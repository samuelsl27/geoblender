# SPDX-License-Identifier: GPL-3.0-or-later
"""El trabajo de las líneas de rotura en Blender (spec 028, T18; HU-028-3; RF-028-16, RF-028-17, RF-028-24; plan 028 §5.3 «Trabajos»;
principio 7).

Un proyecto propio (32 × 12 m en celdas de 1 m) con la versión V01 y, escritas por **una** operación de prueba, una superficie de diseño en
terrazas inventada (``des_srf_bancos``: bermas a 731,4; 739,4 y 747,4 m, que no son múltiplos de nada) y su rejilla de cotas de berma
(``des_brm_bancos``, como la que deja el escalonado de la 013); otra operación, una superficie sin escalonado (``des_srf_llano``). Lo demás
es de verdad: ``bl.ops.des_breaklines`` lanza la operación ``des.breaklines`` con su trabajo ``des_breaklines`` (``design.jobs``) por el
monitor de los trabajos; **el hilo de Blender lee** lo que usan las fuentes y copia las rejillas a ``in/``, **el trabajo calcula** y **el
hilo de Blender escribe** lo que deja en ``out/``.

- RF-028-16, RF-028-24 (a): habilitar registra el tipo de trabajo y el tipo de operación con su recálculo de ``bl``; lanzarlo deja la
  operación «en curso» con su trabajo y, al terminar, ``des_dbk_bancos_v01`` con las roturas del cálculo directo, con los filtros de D-5
  (T20), **bit a bit**, la
  superficie y la rejilla de bermas como entradas y el ejecutor y el identificador del trabajo; **el worker no abre la base de datos del
  proyecto** ni recibe ninguna ruta suya en la petición.
- RF-028-24, RF-008-19 (b): cancelado a mitad, la operación queda «cancelada» con su motivo y **el proyecto como estaba**.
- RF-008-26 (c): cambiadas la superficie y su rejilla de bermas, «Recalcular lo obsoleto» relanza el trabajo y deja las roturas nuevas en
  una operación que sustituye a la anterior.
- RF-028-17 (d): una superficie sin escalonado registrado (ni cortas ni pistas en la versión) se rechaza sin empezar ninguna operación.
- RF-028-18 (e; T19): con los bordes, el terreno del que parte una superficie de diseño se copia también a ``in/`` y los bordes escritos
  son los del cálculo directo bit a bit.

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

WEST, NORTH = 514_000.0, 4_302_000.0
COLS, ROWS, STEP_M = 32, 12, 1.0
VERSION_OP = "core.test_breaklines_job"
SURFACE, BERMS, FLAT = "des_srf_bancos", "des_brm_bancos", "des_srf_llano"
CUT = "des_srf_corte"
"""Una superficie de diseño con un hoyo en el terreno llano (T19)."""
WORKER = "des_breaklines"
OP_TYPE = "des.breaklines"
PROFILE = (731.4,) * 8 + (734.0, 736.7) + (739.4,) * 8 + (742.0, 742.0) + (747.4,) * 6 + (749.0, 751.0, 753.0, 755.0, 757.0, 759.0)
"""Las cotas de cada columna (de oeste a este; inventadas): bermas a 731,4 m (0 a 7), 739,4 m (10 a 17) y 747,4 m (20 a 25)."""
BERM_COLUMNS = ((0, 8), (10, 18), (20, 26))
JOB_WAIT_S = 60.0
MIDWAY = 0.5
NOT_PROJECT_DATA = ("cache",)
DATABASE_FILES = ("project.gpkg", "project.gpkg-journal", ".lock")


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def terraces(lift: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """La superficie en terrazas (subida ``lift`` m) y su rejilla de cotas de berma (la cota en las bermas, ``NaN`` fuera)."""
    surface = np.tile(np.array(PROFILE, dtype=np.float64) + lift, (ROWS, 1))
    berms = np.full(surface.shape, np.nan)
    for first, stop in BERM_COLUMNS:
        berms[:, first:stop] = surface[:, first:stop]
    return surface, berms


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
    """``sqlite3.connect`` con lo que abre cada hilo apuntado."""

    def __init__(self) -> None:
        self.opened: list[tuple[int, str]] = []
        self._real = sqlite3.connect

    def __call__(self, database: Any, *args: Any, **kwargs: Any) -> Any:
        self.opened.append((threading.get_ident(), str(database)))
        return self._real(database, *args, **kwargs)


class BreaklinesJobTest(unittest.TestCase):
    """La extensión habilitada y un proyecto con V01, su superficie en terrazas y su rejilla de bermas para toda la clase."""

    project: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t18-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.jobs_ops = _module("bl.ops.jobs")
        cls.des_breaklines = _module("bl.ops.des_breaklines")
        cls.contract = _module("core.provenance.contract")
        cls.catalog = _module("jobs.catalog")
        cls.breaklines = _module("design.breaklines")
        cls.design_jobs = _module("design.jobs")
        cls.provenance = _module("design.provenance")
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(
            window=(WEST, NORTH - ROWS * STEP_M, WEST + COLS * STEP_M, NORTH), grid_step_m=STEP_M))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.contract.register_operation(cls.contract.OperationDef(VERSION_OP, "1.0", "core", "Surfaces of the tests", False,
                                                                  scope="version"))
        cls.addClassCleanup(cls.contract.unregister_operation, VERSION_OP)
        with cls.project.write_transaction() as conn:
            cls.v1, _revision = _module("core.versions.store").create_version(conn, cls.project, feature="roturas", title="Roturas",
                                                                             reason="Prueba de la 028")
        cls.project.refresh_header()
        cls.rasters = cls.write_grids(*terraces())
        cls.write_grids(np.full((ROWS, COLS), 735.0), None, name=FLAT)
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break

    @classmethod
    def write_grids(cls, surface: np.ndarray, berms: np.ndarray | None, *, name: str = SURFACE) -> tuple[Any, Any]:
        """Escribe (o sustituye) en V01 la superficie ``name`` y, si se da, su rejilla de cotas de berma, con **una** operación de prueba
        de la versión (como el escalonado de la 013); devuelve sus ``Raster``."""
        gis_store, datasets = _module("gis.store"), _module("core.datasets.model")
        grid = _module("gis.grid").Grid(WEST, NORTH, STEP_M, STEP_M, COLS, ROWS)
        crs, vertical = gis_store.project_references(cls.project)
        found, specs = [], []
        for dataset, values, role in ((name, surface, "surface"),
                                      (BERMS, berms, cls.provenance.FAMILIES_BY_CODE[cls.provenance.BERMS_GRID].role)):
            if values is None:
                found.append(None)
                continue
            raster = _module("gis.raster").Raster(grid, values, crs, vertical)
            locator = _module("core.versions.model").version_locator(f"rasters/{dataset}.tif", cls.v1.code)
            _module("gis.geotiff.writer").write_geotiff(raster, Path(cls.project.root, *locator.split("/")), profile="project")
            specs.append(datasets.DatasetSpec(dataset, "des", "raster", datasets.Store.RASTERS, locator,
                                              reader=_module("gis.content").GEOTIFF.id, role=role, crs_epsg=crs.epsg))
            found.append(raster)
        handle = _module("core.provenance.operations").begin_operation(cls.project, VERSION_OP, settings={"name": name},
                                                                         executor="blender", version=cls.v1.uid)
        with cls.project.write_transaction() as conn:
            handle.complete(conn, outputs=specs)
        return found[0], found[1]

    def setUp(self) -> None:
        self.addCleanup(self.jobs_ops.MONITOR.stop)

    # --- Ayudas -------------------------------------------------------------------------------

    def launch(self, name: str, surface: str = SURFACE) -> tuple[Any, Any]:
        """Lanza las roturas ``name`` de la superficie ``surface`` de V01; su operación y su trabajo."""
        return self.des_breaklines.start_breaklines(self.project, surface, version=self.v1.uid, name=name)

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
        """Lo que es del proyecto: sus ficheros (fuera de la caché y de la base de datos) con su sha256, sus datos, sus operaciones y sus
        tablas."""
        root = Path(self.project.root)
        files = {path.relative_to(root).as_posix(): _sha(path) for path in sorted(root.rglob("*"))
                 if path.is_file() and path.relative_to(root).parts[0] not in NOT_PROJECT_DATA and path.name not in DATABASE_FILES}
        return (files, self.rows("SELECT uid, name, locator, content_sha256, status FROM gb_dataset ORDER BY uid"),
                self.rows("SELECT table_name FROM gpkg_contents ORDER BY table_name"))

    def assertSame(self, found: Any, expected: Any) -> None:  # noqa: N802 - unittest
        self.assertGreater(len(expected.lines), 0)
        self.assertEqual(len(found), len(expected.lines))
        for got, want in zip(found, expected.lines, strict=True):
            self.assertEqual((got.kind, got.level_m, got.bench_height_m, got.bench, got.length_m, got.gradient_pct),
                             (want.kind, want.level_m, want.bench_height_m, want.bench, want.length_m, want.gradient_pct))
            self.assertEqual(got.xyz.tobytes(), want.xyz.tobytes())

    def berm_lines(self, berms: Any, surface: Any) -> Any:
        """Las roturas del cálculo directo de la rejilla de bermas con los filtros de D-5 (T20), como las guarda el trabajo."""
        return self.breaklines.filter_breaklines(self.breaklines.from_berm_grid(berms, surface), self.breaklines.SOURCE_BERMS,
                                                 self.breaklines.BreaklineFilters(), berms=berms, surface=surface)

    # --- Pruebas ------------------------------------------------------------------------------

    def test_a_launched_finished_and_written_by_blender(self) -> None:
        """RF-028-16, RF-028-24 (principio 7): lo registrado al habilitar; el trabajo escribe en ``out/`` y el hilo de Blender, el dato
        ``des_dbk_bancos_v01`` con su procedencia y las roturas del cálculo directo bit a bit, a la cota real de cada berma; el worker no
        abre la base de datos del proyecto ni lleva rutas suyas en la petición."""
        info = self.catalog.WORKERS[WORKER]
        self.assertIs(info, self.design_jobs.WORKER_INFOS_BY_NAME[WORKER])
        definition = self.contract.OPERATIONS[OP_TYPE]
        self.assertIs(definition.recompute, self.des_breaklines.recompute_breaklines)
        self.assertIsNone(definition.reproduce)
        self.assertEqual(definition.scope, "version")

        spy = _Spy()
        threads: list[int] = []

        def watched(ctx: Any) -> Any:
            threads.append(threading.get_ident())
            return info.run(ctx)

        with (mock.patch.dict(self.catalog._REGISTRY, {WORKER: dataclasses.replace(info, run=watched)}),  # noqa: SLF001
              mock.patch.object(sqlite3, "connect", spy)):
            handle, job = self.launch("Bancos")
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
        self.assertEqual(json.loads(settings), {"name": "Bancos", "surface": SURFACE, "sources": ["berms"], "pits": [], "roads": []})
        inputs = self.rows("SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
                           "WHERE io.operation_uid = ? AND io.direction = 'in' ORDER BY d.name", handle.uid)
        self.assertEqual(inputs, [(BERMS, self.provenance.FAMILIES_BY_CODE[self.provenance.BERMS_GRID].role), (SURFACE, "surface")])
        (dataset,) = self.rows("SELECT name, locator, operation_uid, content_sha256 FROM gb_dataset WHERE name = 'des_dbk_bancos' "
                               "AND status = 'current'")
        self.assertEqual(dataset[:3], ("des_dbk_bancos", "des_dbk_bancos_v01", handle.uid))
        self.assertTrue(dataset[3])
        surface, berms = self.rasters
        expected = self.berm_lines(berms, surface)
        found = self.breaklines.read_breaklines(self.project, "Bancos", version_uid=self.v1.uid)
        self.assertSame(found, expected)
        self.assertEqual({line.level_m for line in found}, {731.4, 739.4, 747.4})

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
        self.assertEqual(self.rows("SELECT name FROM gb_dataset WHERE name = 'des_dbk_cancelada'"), [])

    def test_c_recompute_relaunches_the_job(self) -> None:
        """RF-008-26: cambiadas la superficie y su rejilla de bermas, «Recalcular lo obsoleto» relanza el trabajo y deja las roturas de las
        nuevas, bit a bit, en una operación hecha por un trabajo que sustituye a la anterior."""
        handle, _job = self.launch("Recalculada")
        self.settle()
        surface, berms = type(self).write_grids(*terraces(1.3))
        self.addCleanup(lambda: setattr(type(self), "rasters", type(self).write_grids(*terraces())))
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
        self.assertSame(self.breaklines.read_breaklines(self.project, "Recalculada", version_uid=self.v1.uid),
                        self.berm_lines(berms, surface))

    def test_e_the_edges_with_their_terrain_copied_to_the_job(self) -> None:
        """RF-028-18, RF-028-24 (T19): una superficie de diseño (papel ``design_surface``) con un hoyo de 2 m en el terreno llano del que
        parte (la entrada ``surface`` de su operación): con los bordes, el hilo de Blender copia también el terreno a ``in/`` y lo escrito
        son los bordes del cálculo directo bit a bit, con el terreno como entrada ``start_surface``."""
        gis_store, datasets = _module("gis.store"), _module("core.datasets.model")
        grid = _module("gis.grid").Grid(WEST, NORTH, STEP_M, STEP_M, COLS, ROWS)
        crs, vertical = gis_store.project_references(self.project)
        values = np.full((ROWS, COLS), 735.0)
        values[3:8, 4:10] -= 2.0
        design = _module("gis.raster").Raster(grid, values, crs, vertical)
        terrain = _module("gis.raster").Raster(grid, np.full((ROWS, COLS), 735.0), crs, vertical)
        locator = _module("core.versions.model").version_locator(f"rasters/{CUT}.tif", self.v1.code)
        _module("gis.geotiff.writer").write_geotiff(design, Path(self.project.root, *locator.split("/")), profile="project")
        spec = datasets.DatasetSpec(CUT, "des", "raster", datasets.Store.RASTERS, locator, reader=_module("gis.content").GEOTIFF.id,
                                    role=self.provenance.DESIGN_SURFACE_ROLE, crs_epsg=crs.epsg)
        operations = _module("core.provenance.operations")
        made = operations.begin_operation(self.project, VERSION_OP, settings={"name": CUT}, inputs=[operations.Use(FLAT, "surface")],
                                          executor="blender", version=self.v1.uid)
        with self.project.write_transaction() as conn:
            made.complete(conn, outputs=[spec])
        handle, _job = self.des_breaklines.start_breaklines(self.project, CUT, version=self.v1.uid, name="Corte", edges=True)
        self.settle()
        self.assertEqual(self.operation(handle.uid)[1], "done")
        inputs = self.rows("SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
                           "WHERE io.operation_uid = ? AND io.direction = 'in' ORDER BY io.fid", handle.uid)
        self.assertEqual(inputs, [(CUT, "surface"), (FLAT, self.breaklines.START_SURFACE_ROLE)])
        found = self.breaklines.read_breaklines(self.project, "Corte", version_uid=self.v1.uid)
        self.assertSame(found, self.breaklines.filter_breaklines(self.breaklines.edges(design, terrain), self.breaklines.SOURCE_EDGES,
                                                                 self.breaklines.BreaklineFilters()))
        self.assertEqual([line.kind for line in found], ["edge_cut"])

    def test_d_without_benching_it_is_refused_before_starting(self) -> None:
        """RF-028-17: las roturas de una superficie sin escalonado registrado (y sin cortas ni pistas en la versión) se rechazan diciendo
        qué superficie lo tiene, sin empezar ninguna operación ni lanzar ningún trabajo."""
        before = self.rows("SELECT count(*) FROM gb_operation")
        with self.assertRaises(_module("design.messages").DesignError) as caught:
            self.launch("Llano", FLAT)
        self.assertEqual(caught.exception.code, "des.breaklines_no_benching")
        self.assertIn(SURFACE, str(caught.exception))
        self.assertEqual(self.rows("SELECT count(*) FROM gb_operation"), before)


if __name__ == "__main__":
    unittest.main()
