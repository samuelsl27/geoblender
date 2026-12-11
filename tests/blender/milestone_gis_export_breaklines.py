# SPDX-License-Identifier: GPL-3.0-or-later
"""«Curvas y líneas de rotura del diseño…» en Blender (spec 028, T23; HU-028-3; RF-028-20, RF-028-23, RF-028-24, RF-028-17; plan 028 §5.5;
UI-04, UI-13, UI-21, UI-24).

Un proyecto propio (32 × 12 m en celdas de 1 m) con V01 y, escritas por **una** operación de prueba, una superficie en terrazas inventada
(``des_srf_bancos``: bermas a 731,4; 739,4 y 747,4 m) con su rejilla de cotas de berma, y otra sin escalonado (``des_srf_llano``), como en
``milestone_des_breaklines_job``. Lo demás es de verdad: la orden, los trabajos de las curvas y de las roturas por el monitor, la procedencia
y el GeoPackage. Es un hito (la clase tarda más de 1 s: el proyecto y los trabajos).

- RF-028-23, UI-13 (a): R-61 está **entregada** y la orden es la clase real, disponible en Exportar ▸ Terreno y SIG; sin versión activa,
  en gris con su causa.
- UI-04, UI-13, UI-21, UI-24 (b): el diálogo ofrece las superficies de V01 por su nombre para una persona, los tipos (los bordes sin
  marcar), el DXF en gris con «Disponible con la spec 023», lo avanzado plegado y, **antes de exportar**, lo que se calculará y lo que
  tardará; con la superficie sin escalonado, la cabeza, el pie y las rampas en gris con el porqué de RF-028-17. Sin nada calculado no
  promete capas que pueden salir vacías: «Se exportarán hasta 6 capas; las vacías no se escriben» (T46, hallazgo 7 del H3).
- RF-028-24, RF-028-20 (c): sin nada calculado, «Exportar» lanza los dos trabajos y, **al terminar**, el hilo de Blender escribe el
  GeoPackage en ``exports/``: una capa por tipo con las líneas guardadas **bit a bit**; el proyecto solo gana las dos operaciones del cálculo.
- RF-028-20, UI-24 (ca; T46, hallazgo 7 del H3): con todo al día y la superficie sin rampas ni plataformas, el diálogo cuenta solo las capas
  que tendrán líneas, sin «hasta», y dice cuáles no se escribirán; el mensaje final, un aviso, nombra las vacías.
- RF-028-20 (d): con todo al día, exporta en el acto, sin operación nueva; un fichero que existe no se sustituye sin pedirlo.
- RF-028-24 (e): si un cálculo se cancela, no se exporta nada y se dice por qué.
- UI-03, UI-21 (f; T46, como la T45): el fichero propuesto sigue a la superficie elegida; uno escrito a mano no se toca y, vaciado, se vuelve
  a proponer.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import dataclasses
import importlib
import re
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

import bpy
import numpy as np

from tests.blender.milestone_des_breaklines_job import BERMS, COLS, FLAT, NORTH, ROWS, STEP_M, SURFACE, WEST, _Gate, terraces
from tests.blender.test_ui_dialogs import _defaults
from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import FakeLayout, operator_self
from tests.support.trees import remove_tree

VERSION_OP = "core.test_export_breaklines"
EXPORT = "geoblender.gis_export_breaklines"
EXPORT_MENU = "GEOBLENDER_MT_io_export"
JOB_WAIT_S = 60.0


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class ExportBreaklinesTest(unittest.TestCase):
    """La extensión habilitada y el proyecto con V01, la superficie en terrazas, su rejilla de bermas y la llana. **En orden** (c antes que d)."""

    project: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t23-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.jobs_ops = _module("bl.ops.jobs")
        cls.op_module = _module("bl.ops.gis_breaklines")
        cls.commands = _module("bl.ui.commands")
        cls.i18n = _module("core.i18n")
        cls.scene_versions = _module("bl.scene.versions")
        cls.catalog = _module("jobs.catalog")
        cls.breaklines = _module("design.breaklines")
        cls.design_contours = _module("design.design_contours")
        cls.provenance = _module("design.provenance")
        contract = _module("core.provenance.contract")
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(
            window=(WEST, NORTH - ROWS * STEP_M, WEST + COLS * STEP_M, NORTH), grid_step_m=STEP_M))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        contract.register_operation(contract.OperationDef(VERSION_OP, "1.0", "core", "Surfaces of the tests", False, scope="version"))
        cls.addClassCleanup(contract.unregister_operation, VERSION_OP)
        with cls.project.write_transaction() as conn:
            cls.v1, _revision = _module("core.versions.store").create_version(conn, cls.project, feature="roturas", title="Roturas",
                                                                             reason="Prueba de la 028")
        cls.project.refresh_header()
        cls.write_grids(SURFACE, *terraces())
        cls.write_grids(FLAT, np.full((ROWS, COLS), 735.0), None)
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        cls.root = Path(cls.project.root)

    @classmethod
    def write_grids(cls, name: str, surface: np.ndarray, berms: np.ndarray | None) -> None:
        gis_store, datasets = _module("gis.store"), _module("core.datasets.model")
        grid = _module("gis.grid").Grid(WEST, NORTH, STEP_M, STEP_M, COLS, ROWS)
        crs, vertical = gis_store.project_references(cls.project)
        specs = []
        for dataset, values, role in ((name, surface, "surface"),
                                      (BERMS, berms, cls.provenance.FAMILIES_BY_CODE[cls.provenance.BERMS_GRID].role)):
            if values is None:
                continue
            locator = _module("core.versions.model").version_locator(f"rasters/{dataset}.tif", cls.v1.code)
            _module("gis.geotiff.writer").write_geotiff(_module("gis.raster").Raster(grid, values, crs, vertical),
                                                        Path(cls.project.root, *locator.split("/")), profile="project")
            specs.append(datasets.DatasetSpec(dataset, "des", "raster", datasets.Store.RASTERS, locator,
                                              reader=_module("gis.content").GEOTIFF.id, role=role, crs_epsg=crs.epsg))
        handle = _module("core.provenance.operations").begin_operation(cls.project, VERSION_OP, settings={"name": name},
                                                                         executor="blender", version=cls.v1.uid)
        with cls.project.write_transaction() as conn:
            handle.complete(conn, outputs=specs)

    def setUp(self) -> None:
        self.addCleanup(self.jobs_ops.MONITOR.stop)
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        self.addCleanup(lambda: self.scene_versions.set_active(bpy.context, type(self).project, None, remember=False))
        self.reports: list[tuple[str, str]] = []
        self.dialogs: list[dict[str, Any]] = []
        self.context = SimpleNamespace(scene=bpy.context.scene, window=None, window_manager=SimpleNamespace(
            invoke_props_dialog=lambda op, **options: self.dialogs.append(options) or {"RUNNING_MODAL"}))

    # --- Ayudas -------------------------------------------------------------------------------

    def report(self, kind: set[str], text: str) -> None:
        self.reports.append((next(iter(kind)), text))

    def fake(self, **values: Any) -> Any:
        cls = self.commands.registered_class(EXPORT)
        return operator_self(cls, **{**_defaults(cls), "report": self.report, "bl_idname": cls.bl_idname, **values})

    def opened(self, surface: str = SURFACE, **values: Any) -> Any:
        fake = self.fake()
        self.assertEqual(fake._cls.invoke(fake, self.context, None), {"RUNNING_MODAL"}, self.reports)
        fake.surface = surface
        for name, value in values.items():
            setattr(fake, name, value)
        return fake

    def drawn(self, fake: Any) -> FakeLayout:
        fake.layout = FakeLayout()
        fake._cls.draw(fake, self.context)
        return fake.layout

    def settle(self) -> None:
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

    def notices(self) -> list[str]:
        return list(self.ps._STATE.notices)  # noqa: SLF001

    # --- Pruebas ------------------------------------------------------------------------------

    def test_a_r61_is_delivered_and_greyed_without_a_version(self) -> None:
        """RF-028-23, UI-13: R-61 entregada; la orden es la clase real (no provisional), disponible, en Exportar ▸ Terreno y SIG; sin versión
        activa, en gris con su causa."""
        catalog = self.commands.catalog()
        self.assertTrue(catalog.entries["R-61"].delivered)
        cls = self.commands.registered_class(EXPORT)
        self.assertIs(cls, self.op_module.GEOBLENDER_OT_gis_export_breaklines)
        self.assertFalse(self.commands.is_provisional(cls))
        self.assertTrue(self.commands.is_available(EXPORT))
        self.assertEqual(cls.bl_label, self.commands.text(catalog.commands[EXPORT].label))
        self.assertIn(EXPORT, [item.key for group in catalog.menus[EXPORT_MENU].groups for item in group.items])
        self.assertTrue(cls.poll(bpy.context))
        self.scene_versions.set_active(bpy.context, self.project, None, remember=False)
        with mock.patch.object(cls, "poll_message_set") as told:
            self.assertFalse(cls.poll(bpy.context))
        self.assertIn("No hay versión activa", told.call_args.args[0])

    def test_b_the_dialog_lists_kinds_greys_the_dxf_and_tells_the_cost(self) -> None:
        """UI-04, UI-13, UI-21, UI-24, RF-028-17: la lista de superficies por su nombre; los bordes sin marcar; el DXF en gris; lo avanzado,
        plegado; lo que se calculará y lo que tardará; sin escalonado, la cabeza, el pie y las rampas en gris con su porqué."""
        fake = self.opened()
        items = fake._cls.__annotations__["surface"].keywords["items"](fake, self.context)
        self.assertEqual(sorted(identifier for identifier, _label, _about in items), sorted([FLAT, SURFACE]))
        self.assertFalse(any(label.startswith("des_") for _identifier, label, _about in items), items)
        self.assertEqual((fake.edge_cut, fake.edge_fill, fake.crest, fake.platform), (False, False, True, True))
        self.assertEqual(Path(fake.filepath).parent, self.root / "exports")
        layout = self.drawn(fake)
        texts = " ".join(layout.texts())
        self.assertIn("DXF: disponible con la spec 023", texts)
        dxf = [item for item in layout.items if item.kind == "prop_enum" and "DXF" in str(item.options) + item.text + str(item.target)]
        self.assertTrue(dxf and not any(item.enabled for item in dxf))
        self.assertIn("Antes de exportar se calcularán en segundo plano las curvas (no están calculadas) y las líneas de rotura", texts)
        self.assertIn("Se exportarán hasta 6 capas; las vacías no se escriben", texts)  # T46: sin calcular, no se sabe cuáles tendrán líneas
        self.assertNotIn("Se exportarán 6 capas", texts)
        self.assertNotIn("Recalcular aunque esté al día", texts)  # plegado
        flat = self.opened(FLAT)
        layout = self.drawn(flat)
        crest = [item for item in layout.items if item.kind == "prop" and "crest" in str(item.target) + str(item.options) + item.text]
        self.assertTrue(crest and not any(item.enabled for item in crest), [vars(item) for item in layout.items if item.kind == "prop"])
        self.assertIn("no tiene escalonado registrado", " ".join(layout.texts()))

    def test_c_what_is_missing_is_computed_then_exported_bit_for_bit(self) -> None:
        """RF-028-24, RF-028-20: sin nada calculado, la orden lanza las curvas y las roturas; al terminar, el GeoPackage en ``exports/`` con
        una capa por tipo con líneas y las coordenadas guardadas bit a bit; el proyecto solo gana las dos operaciones del cálculo."""
        before = self.rows("SELECT count(*) FROM gb_operation")[0][0]
        fake = self.opened()
        target = Path(fake.filepath)
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        self.assertIn("se exportarán", self.reports[-1][1])
        self.assertEqual(len(self.op_module.pending_exports()), 1)
        self.assertFalse(target.exists())
        self.settle()
        self.assertEqual(self.op_module.pending_exports(), ())
        self.assertTrue(target.exists(), self.notices())
        self.assertIn("exportadas", self.notices()[-1])
        self.assertEqual(self.rows("SELECT op_type, status FROM gb_operation ORDER BY rowid")[before:],
                         [("des.design_contours", "done"), ("des.breaklines", "done")])
        conn = sqlite3.connect(target)
        self.addCleanup(conn.close)
        tables = {name: z for name, z in conn.execute("SELECT table_name, z FROM gpkg_geometry_columns")}
        self.assertIn("rotura_cabeza", tables)
        self.assertIn("curvas_1m", tables)
        self.assertEqual(set(tables.values()), {1})
        wkb = _module("core.gpkg.wkb")
        written = sorted(wkb.decode_geometry(bytes(blob)).coords.tobytes() for table in tables if table.startswith("rotura_")
                         for (blob,) in conn.execute(f'SELECT geom FROM "{table}"'))
        stored = sorted(line.xyz.tobytes() for line in self.breaklines.read_breaklines(self.project, SURFACE, version_uid=self.v1.uid)
                        if line.kind in ("crest", "toe", "ramp_crest", "ramp_toe", "platform"))
        self.assertEqual(written, stored)
        self.assertEqual(len(conn.execute("SELECT * FROM layer_styles").fetchall()), len(tables))

    def test_ca_up_to_date_counts_only_the_layers_with_lines_and_names_the_empty_ones(self) -> None:
        """RF-028-20, UI-24 (T46, hallazgo 7 del H3): con todo al día y la superficie en terrazas (sin rampas ni plataformas), el diálogo
        cuenta solo las capas que tendrán líneas (sin «hasta») y dice que las rampas y las plataformas no se escribirán; al exportar, el
        mensaje es un aviso que nombra las capas vacías, y el fichero trae tantas capas como dijo el diálogo."""
        target = self.root / "exports" / "sin_rampas.gpkg"
        fake = self.opened(filepath=str(target))
        texts = " ".join(self.drawn(fake).texts())
        self.assertNotIn("hasta", texts)
        self.assertNotIn("Antes de exportar", texts)  # al día: nada que calcular
        counted = re.search(r"Se exportarán (\d+) capas", texts)
        self.assertIsNotNone(counted, texts)
        self.assertIn("Sin líneas, no se escribirán: bordes de rampa, contornos de plataforma", texts)
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        kind, told = self.reports[-1]
        self.assertEqual(kind, "WARNING", told)
        self.assertIn("sin líneas, no se han escrito: ROTURA_RAMPA, ROTURA_BORDE_PLATAFORMA", told)
        conn = sqlite3.connect(target)
        self.addCleanup(conn.close)
        tables = {name for (name,) in conn.execute("SELECT table_name FROM gpkg_geometry_columns")}
        self.assertFalse(tables & {"rotura_rampa", "rotura_borde_plataforma"}, tables)
        self.assertEqual(len(tables), int(counted.group(1)))
        self.assertIn(f"{len(tables)} de 6 capas", told)

    def test_d_up_to_date_exports_at_once_and_does_not_replace_unasked(self) -> None:
        """RF-028-20: con todo al día, exporta en el acto sin operación nueva; sobre el fichero que ya existe, sin «Sustituir», se rechaza."""
        before = self.rows("SELECT count(*) FROM gb_operation")[0][0]
        target = self.root / "exports" / "al_dia.gpkg"
        fake = self.opened(filepath=str(target))
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        self.assertTrue(target.exists())
        self.assertIn("exportadas", self.reports[-1][1])
        self.assertEqual(self.rows("SELECT count(*) FROM gb_operation")[0][0], before)
        stamp = target.stat().st_mtime_ns
        again = self.opened(filepath=str(target))
        self.assertEqual(again._cls.execute(again, self.context), {"CANCELLED"})
        self.assertEqual(target.stat().st_mtime_ns, stamp)
        dxf = self.opened(filepath=str(self.root / "exports" / "x.gpkg"), file_format="DXF")
        self.assertEqual(dxf._cls.execute(dxf, self.context), {"CANCELLED"})
        self.assertIn("spec 023", self.reports[-1][1])

    def test_e_a_cancelled_computation_exports_nothing(self) -> None:
        """RF-028-24: con «Recalcular aunque esté al día» y el trabajo de las roturas cancelado a mitad, no se exporta nada y se dice por qué."""
        target = self.root / "exports" / "cancelada.gpkg"
        fake = self.opened(filepath=str(target), recompute=True, contours=False, index_contours=False)
        gate = _Gate(self.catalog.WORKERS["des_breaklines"])
        with mock.patch.dict(self.catalog._REGISTRY, {"des_breaklines": gate.info}):  # noqa: SLF001
            try:
                self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
                deadline = time.monotonic() + JOB_WAIT_S
                while not gate.reached.wait(0.002):
                    self.jobs_ops.tick()
                    if time.monotonic() > deadline:
                        self.fail("el trabajo no llega a la mitad")
                (job,) = [snapshot for snapshot in self.jobs_ops.MONITOR.runner.snapshots() if snapshot.active]
                self.assertTrue(self.jobs_ops.MONITOR.runner.cancel(job.job_uid))
            finally:
                gate.release.set()
            self.settle()
        self.assertFalse(target.exists())
        self.assertEqual(self.op_module.pending_exports(), ())
        self.assertIn("no se han exportado", self.notices()[-1])

    def test_f_the_proposed_file_follows_the_surface(self) -> None:
        """UI-03, UI-21 (T46, como la T45 en «Exportar perfiles…»): al elegir otra superficie, el fichero propuesto pasa al suyo; uno escrito a
        mano no se toca al elegir otra; vaciado, se vuelve a proponer. La prueba elige con el ``update`` registrado en la propiedad."""
        fake = self.fake()
        self.assertEqual(fake._cls.invoke(fake, self.context, None), {"RUNNING_MODAL"}, self.reports)
        first = str(fake.surface)
        other = FLAT if first != FLAT else SURFACE
        proposed = {name: str(self.op_module.export_target(self.project, name)) for name in (first, other)}
        self.assertNotEqual(proposed[first], proposed[other])
        self.assertEqual(fake.filepath, proposed[first])
        update = fake._cls.__annotations__["surface"].keywords["update"]
        fake.surface = other
        update(fake, self.context)
        self.assertEqual(fake.filepath, proposed[other])
        self.assertEqual(Path(fake.filepath).parent, self.root / "exports")
        typed = str(self.root / "exports" / "escrito_a_mano.gpkg")
        fake.filepath = typed
        fake.surface = first
        update(fake, self.context)
        self.assertEqual(fake.filepath, typed)
        fake.filepath = ""
        update(fake, self.context)
        self.assertEqual(fake.filepath, proposed[first])


A1_LABEL = "MDT de «A1» de «Avance hacia la corta»"
BENCH_TABLES = ("rotura_cabeza", "rotura_pie")


class AdvanceExportTest(unittest.TestCase):
    """T37 (RF-028-16, RF-028-17, RF-028-19, RF-028-20; D-16): la orden con el **MDT de un avance**, sobre el proyecto del H1 de los perfiles
    (``tests.support.profile_h1_project``: la corta de la 018 en V01 y dos avances de la 022 cuyo frente sale de su superficie), construido con
    la otra copia del paquete y abierto por la extensión con V01 activa. **En orden** (b antes que c).

    - (a) la lista ofrece el MDT de A1 por su nombre para una persona, con la cabeza y el pie disponibles (su frente hereda el escalonado de
      la corta);
    - (b) exportarlo da **las roturas de** ``reserves.advance_breaklines`` (las de la corta recortadas con el área avanzada de A1), no las de
      ``des.breaklines`` del MDT (la corta entera): cada vértice dentro del área o a no más de media celda de su borde, ninguna por debajo de
      la longitud mínima, como mucho una por rotura de la corta, bit a bit; la capa dice de dónde salen; siguen las curvas;
    - (c) sin herencia trazable (RF-028-17), la cabeza, el pie y las rampas en gris con el rechazo, y se exportan las curvas.
    """

    built: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        from tests.support import profile_h1_project as h1  # la otra copia del paquete: solo para construirlo

        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-t37-"))
        cls.addClassCleanup(remove_tree, folder)
        cls.built = h1.build(folder)
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.jobs_ops = _module("bl.ops.jobs")
        cls.op_module = _module("bl.ops.gis_breaklines")
        cls.commands = _module("bl.ui.commands")
        cls.i18n = _module("core.i18n")
        cls.scene_versions = _module("bl.scene.versions")
        cls.breaklines = _module("design.breaklines")
        cls.advance = _module("reserves.advance_breaklines")
        cls.project = _module("core.project.open").open_project(cls.built.root, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.read() as conn:
            cls.v1 = _module("core.versions.read").version(conn, cls.built.versions[0])
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        cls.root = Path(cls.project.root)
        cls.mdt = cls.built.advances[0]

    setUp = ExportBreaklinesTest.setUp
    report = ExportBreaklinesTest.report
    fake = ExportBreaklinesTest.fake
    opened = ExportBreaklinesTest.opened
    drawn = ExportBreaklinesTest.drawn
    settle = ExportBreaklinesTest.settle
    rows = ExportBreaklinesTest.rows
    notices = ExportBreaklinesTest.notices

    def advanced_rings(self) -> list[np.ndarray]:
        trace = self.advance.advance_trace(self.project, self.v1, self.mdt)
        return [ring for front in trace.fronts for ring in front.rings]

    def test_a_the_list_offers_the_advance_with_its_benching(self) -> None:
        """UI-04, D-16: el MDT de A1 está en la lista por su nombre para una persona; elegido, la cabeza y el pie no están en gris."""
        fake = self.opened(self.mdt)
        items = fake._cls.__annotations__["surface"].keywords["items"](fake, self.context)
        self.assertIn((self.mdt, A1_LABEL), [(identifier, label) for identifier, label, _about in items])
        layout = self.drawn(fake)
        crest = [item for item in layout.items if item.kind == "prop" and "crest" in str(item.target) + str(item.options) + item.text]
        self.assertTrue(crest and all(item.enabled for item in crest))
        self.assertNotIn("escalonado registrado", " ".join(layout.texts()))

    def test_b_the_advance_exports_its_clipped_lines_without_splinters(self) -> None:
        """RF-028-16, RF-028-19, RF-028-20, D-16: exportar A1 da las roturas de ``advance_breaklines`` bit a bit (no las de la corta entera),
        todas dentro del área avanzada (a no más de media celda de su borde), ninguna por debajo de la longitud mínima, como mucho una por
        rotura de la corta; la capa nombra la superficie de la que salen y la capa del área; y las curvas del MDT también salen."""
        fake = self.opened(self.mdt)
        target = Path(fake.filepath)
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        self.settle()
        self.assertTrue(target.exists(), self.notices())
        self.assertIn("recortadas con el área avanzada", self.notices()[-1])
        conn = sqlite3.connect(target)
        self.addCleanup(conn.close)
        tables = {name for (name,) in conn.execute("SELECT table_name FROM gpkg_geometry_columns")}
        self.assertTrue({"curvas_1m", *BENCH_TABLES} <= tables, tables)
        wkb = _module("core.gpkg.wkb")
        written = [wkb.decode_geometry(bytes(blob)).coords.reshape(-1, 3) for table in BENCH_TABLES
                   for (blob,) in conn.execute(f'SELECT geom FROM "{table}"')]
        expected = self.advance.advance_breaklines(self.project, self.v1, self.mdt)
        self.assertEqual(sorted(line.tobytes() for line in written),
                         sorted(line.xyz.tobytes() for line in expected.lines if line.kind in ("crest", "toe")))
        pit = self.breaklines.compute_breaklines(self.project, self.v1, self.breaklines.own_benching_settings(self.project, self.v1, self.built.pit))
        self.assertLessEqual(len(written), len(pit.lines))
        self.assertFalse({line.xyz.tobytes() for line in pit.lines} & {line.tobytes() for line in written})  # ninguna entera: la corta sale del área
        least = self.breaklines.filters_in(self.project, self.v1).min_length_m
        rings = self.advanced_rings()
        from tests.unit.reserves.test_advance_breaklines import near

        for line in written:
            self.assertGreaterEqual(float(np.hypot(*np.diff(line[:, :2], axis=0).T).sum()), least)
            self.assertTrue(bool(np.all(near(line, rings, 1.0))))
        descriptions = dict(conn.execute("SELECT table_name, description FROM gpkg_contents").fetchall())
        self.assertIn(self.built.pit, descriptions["rotura_cabeza"])
        self.assertIn("res_pad_h1", descriptions["rotura_cabeza"])
        self.assertEqual(conn.execute('SELECT DISTINCT surface FROM "rotura_cabeza"').fetchall(), [(A1_LABEL,)])

    def test_c_without_a_traceable_inheritance_only_contours_and_edges(self) -> None:
        """RF-028-17: si el frente no hereda escalonado, la cabeza, el pie y las rampas en gris con el rechazo, y se exportan las curvas."""
        refusal = _module("reserves.messages").ResError(
            "res.advance_breaklines_no_benching", obj="x", field="superficie", value=self.mdt, version="V01", surfaces="gis_dtm_llano",
            names="ninguna", names_en="none")
        target = self.root / "exports" / "sin_herencia.gpkg"
        with mock.patch.object(self.advance, "advance_refusal", return_value=refusal):
            fake = self.opened(self.mdt, filepath=str(target))
            layout = self.drawn(fake)
            crest = [item for item in layout.items if item.kind == "prop" and "crest" in str(item.target) + str(item.options) + item.text]
            self.assertTrue(crest and not any(item.enabled for item in crest))
            self.assertIn("no tienen escalonado registrado propio", " ".join(layout.texts()))
            self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
            self.settle()
        self.assertTrue(target.exists(), self.notices())
        conn = sqlite3.connect(target)
        self.addCleanup(conn.close)
        tables = {name for (name,) in conn.execute("SELECT table_name FROM gpkg_geometry_columns")}
        self.assertIn("curvas_1m", tables)
        self.assertFalse(tables & {*BENCH_TABLES, "rotura_rampa"}, tables)


if __name__ == "__main__":
    unittest.main()
