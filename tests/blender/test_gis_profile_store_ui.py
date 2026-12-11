# SPDX-License-Identifier: GPL-3.0-or-later
"""Guardar y abrir un perfil, y su ficha (spec 028, T11; HU-028-1; RF-028-05, RF-028-06, RF-028-09; plan 028 §5.2 y §5.5; D-7 con la
DIFF-028c; UI-13, UI-14, UI-18, UI-36; ADR-0032).

Un proyecto propio (200 × 200 m en celdas de 2 m) con una superficie del proyecto, ``gis_dtm_suelo``, y la versión V01 con otra suya,
``des_srf_diseno``; dos planos inventados. Como en ``test_gis_profile_tool.py``, en ``blender -b`` se sustituyen solo el rayo de la vista,
la disposición «Diseño y perfil», su segunda área y el diálogo que abre Intro (``gis_profile.open_save_dialog``); lo demás es de verdad
(la herramienta, «Guardar perfil», el almacén de ``gis.profile_store``, la procedencia y el proyecto). Los valores son **de prueba**.

- RF-028-05, D-7 (a): Intro con una traza válida abre «Guardar perfil» sin escribir; guardarlo con un nombre lo deja **en el proyecto**
  (``gis.profile``) con las cotas del alzado bit a bit; la herramienta pasa a enseñar el perfil guardado (ya no provisional, UI-14).
- RF-028-05, DIFF-028c (b): con una superficie de V01, en la versión (``gis.profile_version``, tablas ``_v01``); el diálogo lo dice antes
  (UI-18).
- RF-028-06, RF-028-09, UI-36 (c): un perfil guardado se abre en el alzado; si cambió una superficie, **obsoleto con su causa** y con lo
  guardado (no se recalcula solo); su ficha dice el nombre, las superficies con su versión y su estado, el paso, la longitud y el obsoleto, y
  lleva el botón que lo abre; la traza se carga en la vista como objeto ``PROFILE``. «Recalcular lo obsoleto» (los tipos que registra ``bl``)
  lo rehace con la superficie nueva.
- UI-13 (d): con la versión activa no editable, guardar uno de la versión está en gris con su causa; uno del proyecto, no.
- UI-15, UI-20, UI-34 (f; T35): «Guardar perfil» lleva los botones de Geoblender («Guardar» y «Cancelar»); con el nombre de un perfil
  guardado en el mismo sitio dice qué se pierde y pide marcar «Sustituir lo guardado» (sin marcar, «Guardar» en gris y la orden se niega
  sin escribir); marcada, lo sustituye.
- RF-028-09, D-9, UI-32 (g; T40): ``V`` recorre la exageración vertical (H = V, ×2, ×5, ×10) en la herramienta y en un perfil abierto; la
  barra de estado la dice; con ×5, lo guardado y su CSV son los del perfil sin exagerar.
- UI-13 (e): con el proyecto en solo lectura, guardar está en gris con su causa, Intro lo dice sin abrir nada y la herramienta sigue.
- UI-03, UI-13, UI-21 (h; T44, hallazgos 4 y 8 del H3): este proyecto no tiene capas de líneas, así que «Serie de perfiles…» sale en gris
  con su motivo en su ``poll`` y en el menú, en español y en inglés, en vez de dar un error al pulsarla; «Guardar perfil» propone el primer
  nombre libre donde se guardará («Perfil 2» con «Perfil 1» guardado en el proyecto, «Perfil 1» en V01), sin el aviso de sustituir.
- RF-028-12, UI-21 (i; T45, hallazgo 5 del H3): en «Exportar perfiles…», elegir otro perfil o una serie cambia el fichero propuesto al
  nombre de lo elegido (``serie_norte_v01.csv``, con la regla del de un perfil); el fichero escrito a mano (o elegido con el explorador) no
  se toca, y la serie se exporta con su nombre.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

import bpy
import numpy as np

from tests.blender.test_ui_dialogs import _defaults
from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import FakeLayout, draw, operator_self
from tests.support.trees import remove_tree

CENTER = (523000.0, 4387000.0)
HALF_M, STEP_M = 100.0, 2.0
SURFACE_OP = "core.test_profile_store_ui"
VERSION_OP = "core.test_profile_store_ui_version"
GROUND, DESIGN = "gis_dtm_suelo", "des_srf_diseno"
SERIES = "geoblender.gis_create_profile_series"
EXPORT = "geoblender.gis_export_profiles"
TOPOGRAPHY = "GEOBLENDER_MT_ui_topography"
NO_LINES = {"es": "No hay capas de líneas en el proyecto: importe una en Topografía",
            "en": "There are no layers of lines in the project: import one in Topography"}
"""El motivo de «Serie de perfiles…» en gris sin capas de líneas (T44): el mismo texto que el error que daba al pulsarla."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def ground(x: Any, y: Any, level: float = 410.0) -> Any:
    return level + 0.12 * (np.asarray(x) - CENTER[0]) - 0.05 * (np.asarray(y) - CENTER[1])


def design(x: Any, y: Any) -> Any:
    return 395.0 + 0.02 * (np.asarray(x) - CENTER[0]) + 0.03 * (np.asarray(y) - CENTER[1])


def press(kind: str, *, at: tuple[float, float] | None = None, value: str = "PRESS") -> SimpleNamespace:
    return SimpleNamespace(type=kind, value=value, mouse_x=0, mouse_y=0, at=at)


class FakeRows(list):
    def add(self) -> SimpleNamespace:
        row = SimpleNamespace(name="", label="", detail="", use=False)
        self.append(row)
        return row


class ProfileStoreUiTest(unittest.TestCase):
    """La extensión habilitada y un proyecto con V01 para toda la clase."""

    origin: ClassVar[np.ndarray]

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-p11-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.tool = _module("bl.ops.gis_profile")
        cls.drawn = _module("bl.draw.profile")
        cls.store = _module("gis.profile_store")
        cls.contract = _module("core.provenance.contract")
        cls.i18n = _module("core.i18n")
        cls.scene_versions = _module("bl.scene.versions")
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(CENTER[0] - HALF_M, CENTER[1] - HALF_M, CENTER[0] + HALF_M,
                                                                          CENTER[1] + HALF_M), grid_step_m=STEP_M))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.root = Path(cls.project.root)
        for op_type, scope in ((SURFACE_OP, "project"), (VERSION_OP, "version")):
            cls.contract.register_operation(cls.contract.OperationDef(op_type, "1.0", "core", "Surfaces of the tests", False, scope=scope))
            cls.addClassCleanup(cls.contract.unregister_operation, op_type)
        with cls.project.write_transaction() as conn:
            cls.v1, _revision = _module("core.versions.store").create_version(conn, cls.project, feature="perfiles", title="Perfiles",
                                                                             reason="Prueba de la 028")
        cls.project.refresh_header()
        grid = _module("gis.grid").project_grid(cls.project.record.window, STEP_M)
        cls.x, cls.y = grid.centers()
        cls.write_surface(GROUND, ground(cls.x, cls.y))
        cls.write_surface(DESIGN, design(cls.x, cls.y), version=cls.v1)
        cls.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        georef = _module("bl.scene.georef").project_georeference()
        cls.origin = np.array(georef.origin, dtype=np.float64)

    @classmethod
    def attach(cls, project: Any) -> None:
        cls.project = project
        cls.ps.attach(project)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break

    @classmethod
    def write_surface(cls, name: str, values: np.ndarray, *, version: Any = None) -> None:
        """Escribe (o sustituye) la rejilla ``name`` con una operación de prueba del proyecto o de ``version``."""
        gis_store, datasets = _module("gis.store"), _module("core.datasets.model")
        grid = _module("gis.grid").project_grid(cls.project.record.window, STEP_M)
        crs, vertical = gis_store.project_references(cls.project)
        locator = f"rasters/{name}.tif"
        if version is not None:
            locator = _module("core.versions.model").version_locator(locator, version.code)
        _module("gis.geotiff.writer").write_geotiff(_module("gis.raster").Raster(grid, values, crs, vertical),
                                                    Path(cls.project.root, *locator.split("/")), profile="project")
        spec = datasets.DatasetSpec(name, "gis" if version is None else "des", "raster", datasets.Store.RASTERS, locator,
                                    reader=_module("gis.content").GEOTIFF.id, role="surface", crs_epsg=crs.epsg)
        handle = _module("core.provenance.operations").begin_operation(
            cls.project, SURFACE_OP if version is None else VERSION_OP, settings={"name": name}, executor="blender",
            version=None if version is None else version.uid)
        with cls.project.write_transaction() as conn:
            handle.complete(conn, outputs=[spec])

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.status: list[Any] = []
        self.workspace = SimpleNamespace(name="Geoblender · Diseño y perfil", status_text_set=self.status.append)
        self.context = SimpleNamespace(scene=bpy.context.scene, evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get, workspace=self.workspace,
                                       window=None, window_manager=SimpleNamespace(modal_handler_add=lambda op: None))
        self.area = SimpleNamespace(as_pointer=lambda: 90911, tag_redraw=lambda: None, type="VIEW_3D", regions=())
        self.dialogs: list[Any] = []
        patches = (
            mock.patch.object(self.tool, "view_ray", side_effect=self.ray),
            mock.patch.object(self.tool, "pick_tolerance_m", return_value=5.0),
            mock.patch.object(self.tool, "open_layout", return_value=(self.workspace.name, "Principal")),
            mock.patch.object(self.tool, "elevation_area", return_value=self.area),
            mock.patch.object(self.tool, "restore_layout"),
            mock.patch.object(self.tool, "open_save_dialog", side_effect=lambda context: self.dialogs.append(context)),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.tool.close_all)
        self.addCleanup(lambda: self.scene_versions.set_active(bpy.context, type(self).project, None, remember=False))
        self.reports: list[tuple[str, str]] = []

    def ray(self, _context: Any, event: Any, _skip: int = 0) -> Any:
        if event.at is None:
            return None
        x, y = (np.asarray(event.at, dtype=np.float64) + np.asarray(CENTER) - self.origin[:2]).tolist()
        return (x, y, 2000.0 - self.origin[2]), (0.0, 0.0, -1.0)

    def report(self, kind: set[str], text: str) -> None:
        self.reports.append((next(iter(kind)), text))

    def start(self, *names: str) -> Any:
        """La herramienta abierta con las superficies ``names`` marcadas."""
        cls = self.tool.GEOBLENDER_OT_gis_draw_profile
        tool = operator_self(cls, report=self.report, bl_idname=cls.bl_idname, **_defaults(cls))
        tool.surfaces = FakeRows()
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(
            modal_handler_add=lambda op: None, invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})
        self.assertEqual(tool.invoke(context, None), {"RUNNING_MODAL"})
        datasets = {surface.uid: surface.name for surface in tool._offered}  # la lista da el nombre para una persona (T33)
        for row in tool.surfaces:
            row.use = datasets[row.name] in names
        self.assertEqual(tool.execute(self.context), {"RUNNING_MODAL"})
        return tool

    def click(self, tool: Any, *points: tuple[float, float]) -> None:
        for at in points:
            self.assertEqual(tool.modal(self.context, press("LEFTMOUSE", at=at)), {"RUNNING_MODAL"})

    def saver(self, name: str) -> Any:
        cls = self.tool.GEOBLENDER_OT_gis_save_profile
        return operator_self(cls, report=self.report, bl_idname=cls.bl_idname, **{**_defaults(cls), "profile_name": name})

    def opener(self, name: str, version_uid: str = "") -> Any:
        cls = self.tool.GEOBLENDER_OT_gis_open_profile
        return operator_self(cls, report=self.report, bl_idname=cls.bl_idname,
                             **{**_defaults(cls), "profile_name": name, "version_uid": version_uid})

    def tables(self) -> set[str]:
        with self.project.read() as conn:
            return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE name LIKE 'gis_prf_%'")}

    # --- (a) Guardar en el proyecto ----------------------------------------------------------------------------------------------------------

    def test_a_save_in_the_project(self) -> None:
        """RF-028-05, D-7, UI-14, UI-18: Intro abre «Guardar perfil» sin escribir; guardarlo con un nombre lo deja en el proyecto
        (``gis.profile``, sin sufijo) con las cotas del alzado bit a bit; la herramienta enseña ya el perfil guardado, no el provisional.
        Las dos operaciones están registradas por ``bl`` con su recálculo."""
        for op_type in ("gis.profile", "gis.profile_version"):
            definition = self.contract.OPERATIONS[op_type]
            self.assertTrue(callable(definition.recompute))
        tool = self.start(GROUND)
        self.click(tool, (-70.0, -60.0), (40.0, -60.0), (40.0, 50.0))
        provisional = tool._profile
        self.assertEqual(tool.modal(self.context, press("RET")), {"RUNNING_MODAL"})
        self.assertEqual(len(self.dialogs), 1)
        self.assertEqual(self.tables(), set())
        self.assertIsNone(self.tool.save_unavailable())
        saver = self.saver("Perfil norte")
        self.tool.GEOBLENDER_OT_gis_save_profile.draw(saver, self.context)
        self.assertIn("Se guarda en el proyecto", " ".join(saver.layout.texts()))
        self.assertEqual(saver.execute(self.context), {"FINISHED"}, self.reports)
        stored = self.store.read_profile(self.project, "Perfil norte")
        self.assertEqual((stored.op_type, stored.version_uid), ("gis.profile", ""))
        self.assertEqual(stored.sections[0].profile.z.tobytes(), provisional.z.tobytes())
        self.assertEqual(self.tables(), {"gis_prf_perfil_norte_trace", "gis_prf_perfil_norte_st", "gis_prf_perfil_norte_srf"})
        shown = self.drawn.shown()
        self.assertEqual(shown.z.tobytes(), provisional.z.tobytes())
        self.assertIn("Perfil norte", self.drawn._STATE.note)
        self.assertNotIn("sin guardar", self.drawn._STATE.note)
        self.assertNotIn("sin guardar", self.status[-1])
        self.assertTrue(self.tool.TRACE.active)
        self.assertEqual(tool.modal(self.context, press("LEFTMOUSE", at=(0.0, 0.0))), {"PASS_THROUGH"})  # lo guardado no se edita
        self.assertEqual(tool.modal(self.context, press("ESC")), {"CANCELLED"})
        self.assertIsNone(self.drawn.shown())

    # --- (b) Guardar en la versión ------------------------------------------------------------------------------------------------------------

    def test_b_save_in_the_version(self) -> None:
        """RF-028-05, DIFF-028c, UI-18: con una superficie de V01 (la activa), el diálogo dice que se guarda en V01 y el perfil vive en ella
        (``gis.profile_version``, tablas ``_v01``)."""
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        tool = self.start(GROUND, DESIGN)
        self.click(tool, (-50.0, 0.0), (60.0, 10.0))
        tool.modal(self.context, press("RET"))
        self.assertEqual(len(self.dialogs), 1)
        saver = self.saver("Sección diseño")
        self.tool.GEOBLENDER_OT_gis_save_profile.draw(saver, self.context)
        self.assertIn("Se guarda en la versión V01", " ".join(saver.layout.texts()))
        self.assertEqual(saver.execute(self.context), {"FINISHED"}, self.reports)
        stored = self.store.read_profile(self.project, "Sección diseño", version_uid=self.v1.uid)
        self.assertEqual((stored.op_type, stored.version_uid), ("gis.profile_version", self.v1.uid))
        self.assertEqual([record.locator for record in stored.records],
                         ["gis_prf_seccion_diseno_trace_v01", "gis_prf_seccion_diseno_st_v01", "gis_prf_seccion_diseno_srf_v01"])
        self.assertEqual({item.ref: (item.surface, item.version_uid) for item in stored.surfaces},
                         {GROUND: ("Suelo", ""), DESIGN: ("Diseno", self.v1.uid)})  # con su nombre para una persona (T33)

    # --- (c) Abrir uno obsoleto, su ficha y recalcular ----------------------------------------------------------------------------------------

    def test_c_open_a_stale_profile_its_card_and_recompute(self) -> None:
        """RF-028-06, RF-028-09, UI-36: un perfil guardado del proyecto, abierto tras cambiar su superficie, sale en el alzado con lo
        guardado y «Obsoleto» con su causa (no se recalcula solo); su ficha dice el nombre, la superficie con su versión y su estado, el paso,
        la longitud y el obsoleto, con el botón que lo abre; su traza se carga como objeto ``PROFILE``. «Recalcular lo obsoleto» lo rehace
        con la superficie nueva y la ficha deja de decir obsoleto."""
        trace = np.array([[CENTER[0] - 80.0, CENTER[1]], [CENTER[0] + 80.0, CENTER[1] + 20.0]])
        surfaces = [self.store.SurfaceInput(GROUND, GROUND)]
        saved = self.store.save_profile(self.project, "Perfil viejo", surfaces, step_m=4.0, trace=trace)
        self.write_surface(GROUND, ground(self.x, self.y, level=420.0))
        self.assertTrue(self.store.profile_causes(self.project, "Perfil viejo"))
        opener = self.opener("Perfil viejo")
        self.assertEqual(opener.execute(self.context), {"RUNNING_MODAL"}, self.reports)
        shown = self.drawn.shown()
        self.assertEqual(shown.z.tobytes(), saved.sections[0].profile.z.tobytes())  # lo guardado, sin recalcular
        self.assertIn("Obsoleto", self.drawn._STATE.note)
        self.assertIn(GROUND, self.status[-1])
        self.assertEqual(self.store.read_profile(self.project, "Perfil viejo").operation_uid, saved.operation_uid)

        card = _module("bl.ui.profile_card")
        record = saved.records[0]
        obj = SimpleNamespace(geoblender=SimpleNamespace(dataset_uid=record.uid, kind="PROFILE"), name="traza")
        texts = [line.text for line in card.profile_lines(self.project, obj)]
        joined = "\n".join(texts)
        for expected in ("«Perfil viejo»", "del proyecto", f"«{GROUND}»", "vigente", "4,00 m", "Obsoleto"):
            self.assertIn(expected, joined)
        length = float(np.hypot(*np.diff(trace, axis=0)[0]))
        self.assertIn(_module("core.magnitudes").format("length", length), joined)
        opens = [line for line in card.profile_lines(self.project, obj) if line.kind == card.ROW_OPEN]
        self.assertEqual([line.uid for line in opens], ["Perfil viejo;"])

        views = _module("bl.scene.views")
        loader = views.loader_for(record.name)
        self.assertEqual(loader.kind, "PROFILE")
        parts = loader.load(views.ViewRequest(self.project, record, "Perfil viejo"))
        try:
            self.assertEqual(len(parts.objects), 1)
            self.assertEqual(len(parts.objects[0].data.vertices), 2)
        finally:
            for item in parts.objects:
                bpy.data.meshes.remove(item.data)

        steps = list(_module("core.provenance.recompute").recompute_steps(self.project))
        self.assertEqual({str(result.status) for result in steps[-1].result.results}, {"done"})
        self.assertEqual(self.store.profile_causes(self.project, "Perfil viejo"), frozenset())
        again = self.store.read_profile(self.project, "Perfil viejo")
        section = again.sections[0].profile
        self.assertLessEqual(float(np.max(np.abs(section.z[0] - ground(section.stations.x, section.stations.y, level=420.0)))), 1e-9)
        self.assertNotIn("Obsoleto", "\n".join(line.text for line in card.profile_lines(self.project, obj)
                                               if line.kind != card.ROW_OPEN))

    # --- (d) La versión no editable --------------------------------------------------------------------------------------------------------

    def test_d_a_version_that_cannot_be_edited(self) -> None:
        """UI-13: con la versión activa no editable, guardar un perfil con una superficie suya está en gris con su causa e Intro lo dice
        sin abrir nada (la herramienta sigue); uno solo con superficies del proyecto se guarda en el proyecto y sí se puede."""
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        cause = "V01 está en estado SUPERADO: cree una versión nueva a partir de ella"
        with mock.patch.object(self.scene_versions, "not_editable_text", return_value=cause):
            tool = self.start(GROUND, DESIGN)
            self.click(tool, (-50.0, 0.0), (60.0, 10.0))
            self.assertEqual(self.tool.save_unavailable(), cause)
            commands = _module("bl.ui.commands")
            self.assertEqual(commands.not_applicable(None, SimpleNamespace(idname="geoblender.gis_draw_profile")), "")  # dibujar sí
            self.assertFalse(bpy.ops.geoblender.gis_save_profile.poll())
            self.assertEqual(tool.modal(self.context, press("RET")), {"RUNNING_MODAL"})
            self.assertEqual(self.dialogs, [])
            self.assertIn(cause, self.status[-1])
            self.click(tool, (70.0, 40.0))
            self.assertEqual(len(tool._points), 3)
            tool.modal(self.context, press("ESC"))
            tool = self.start(GROUND)
            self.click(tool, (-50.0, 0.0), (60.0, 10.0))
            self.assertIsNone(self.tool.save_unavailable())

    # --- (e) El proyecto en solo lectura -------------------------------------------------------------------------------------------------------

    def test_e_read_only_project(self) -> None:
        """UI-13: con el proyecto en solo lectura, la herramienta funciona, guardar está en gris con su causa, Intro lo dice sin abrir el
        diálogo ni escribir nada y la herramienta sigue (otro clic añade un vértice)."""
        paths, core_project = _module("core.paths"), _module("core.project")
        root = self.root
        self.ps.close()
        read_only = paths.ReadOnlyDirs.from_sources(str(self.folder / "proyectos"), [])
        opened = core_project.open_project(root, self.ps.session(), self.ps.userdata(), read_only=read_only).project
        self.attach(opened)

        def writable() -> None:
            self.ps.close()
            type(self).attach(core_project.open_project(root, self.ps.session(), self.ps.userdata()).project)

        self.addCleanup(writable)
        self.assertFalse(opened.writable)
        before = self.tables()
        tool = self.start(GROUND)
        self.click(tool, (-50.0, 0.0), (60.0, 10.0))
        reason = self.tool.save_unavailable()
        self.assertTrue(reason and reason.startswith("Proyecto en solo lectura"), reason)
        self.assertFalse(bpy.ops.geoblender.gis_save_profile.poll())
        self.assertEqual(tool.modal(self.context, press("RET")), {"RUNNING_MODAL"})
        self.assertEqual(self.dialogs, [])
        self.assertIn("solo lectura", self.status[-1])
        self.click(tool, (70.0, 40.0))
        self.assertEqual(len(tool._points), 3)
        self.assertIsNotNone(self.drawn.shown())
        self.assertEqual(self.tables(), before)


    # --- (f) Sustituir un perfil guardado (T35) -----------------------------------------------------------------------------------------

    def test_f_replacing_a_saved_profile_is_confirmed(self) -> None:
        """UI-15, UI-20, UI-21, UI-34 (T35; H1, hallazgo 3): el diálogo de «Guardar perfil» lleva «Guardar» y «Cancelar» de Geoblender, y
        «Guardar» guarda desde otra instancia con el nombre escrito (``EXEC_DEFAULT``, como lanzada desde la interfaz). Con el nombre de un
        perfil ya guardado en el mismo sitio, dice qué se pierde (su traza y sus cotas) y lleva aparte la casilla «Sustituir lo guardado», sin
        marcar; sin ella, «Guardar» va en gris y la orden se niega sin escribir nada; con ella, lo sustituye por el perfil nuevo."""
        tool = self.start(GROUND)
        self.click(tool, (-70.0, -60.0), (40.0, -60.0))
        tool.modal(self.context, press("RET"))
        saver = self.saver("Perfil doble")
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})
        self.assertEqual(saver.invoke(context, None), {"RUNNING_MODAL"})
        saver.layout = FakeLayout()
        self.tool.GEOBLENDER_OT_gis_save_profile.draw(saver, self.context)
        (footer,) = saver.layout.of_kind("template_popup_confirm")
        self.assertEqual((footer.target, footer.text, footer.options.get("cancel_text"), footer.operator_context),
                         (self.tool.SAVE_PROFILE, "Guardar", "Cancelar", "EXEC_DEFAULT"))
        self.assertEqual((footer.properties.profile_name, footer.properties.from_dialog), ("Perfil doble", True))
        self.assertEqual([item for item in saver.layout.items if item.target == "replace"], [])
        self.assertEqual(saver.execute(self.context), {"FINISHED"}, self.reports)
        first = self.store.read_profile(self.project, "Perfil doble")
        tool.modal(self.context, press("ESC"))

        tool = self.start(GROUND)
        self.click(tool, (-50.0, 30.0), (60.0, 40.0), (70.0, -20.0))
        tool.modal(self.context, press("RET"))
        saver = self.saver("Perfil doble")
        self.assertEqual(saver.invoke(context, None), {"RUNNING_MODAL"})
        saver.layout = FakeLayout()
        self.tool.GEOBLENDER_OT_gis_save_profile.draw(saver, self.context)
        self.assertIn("El perfil «Perfil doble» ya está guardado en el proyecto", " ".join(saver.layout.texts()))
        (box,) = [item for item in saver.layout.items if item.target == "replace"]  # lo que se pierde, en la casilla (T40)
        self.assertEqual((box.text, box.properties), ("Sustituir lo guardado: se pierden su traza y sus cotas", False))
        (blocked,) = [item for item in saver.layout.of_kind("operator") if item.target == self.tool.SAVE_PROFILE]
        self.assertEqual((blocked.text, blocked.enabled), ("Guardar", False))
        self.assertEqual(saver.execute(self.context), {"CANCELLED"})
        self.assertIn("«Sustituir lo guardado»", self.reports[-1][1])
        self.assertEqual(self.store.read_profile(self.project, "Perfil doble").operation_uid, first.operation_uid)
        saver.replace = True
        self.assertEqual(saver.execute(self.context), {"FINISHED"}, self.reports)
        again = self.store.read_profile(self.project, "Perfil doble")
        self.assertNotEqual(again.operation_uid, first.operation_uid)
        self.assertEqual(len(again.sections[0].trace), 3)

    # --- (g) La exageración vertical, a la vista (T40) ---------------------------------------------------------------------------------

    def test_g_the_exaggeration_is_chosen_with_v_and_never_saved(self) -> None:
        """RF-028-09, D-9, UI-32 (T40; sale de la verificación única): la herramienta se abre con H = V y ``V`` recorre H = V, ×2, ×5, ×10,
        «ajustada» (T42) y vuelta a H = V; la barra de estado dice la tecla y la elegida, y el alzado la aplica y la rotula. Con ×5, guardar deja las cotas del
        perfil provisional bit a bit y sus filas del CSV iguales que las del perfil sin exagerar, y nada de la exageración en los ajustes de
        la operación. Un perfil guardado se abre con H = V y ``V`` también lo cambia (solo la vista)."""
        tool = self.start(GROUND)
        self.click(tool, (-70.0, -60.0), (40.0, -60.0), (40.0, 50.0))
        self.assertEqual(self.drawn._STATE.exaggeration, 1.0)
        self.assertIn("V: exageración (H = V)", self.status[-1])
        seen = []
        for _ in range(5):
            self.assertEqual(tool.modal(self.context, press("V")), {"RUNNING_MODAL"})
            seen.append(self.drawn._STATE.exaggeration)
            if seen[-1] is None:  # «ajustada» (T42)
                self.assertIn("V: exageración (ajustada)", self.status[-1])
        self.assertEqual(seen, [2.0, 5.0, 10.0, None, 1.0])
        self.assertIn("V: exageración (H = V)", self.status[-1])
        tool.modal(self.context, press("V"))
        tool.modal(self.context, press("V"))
        self.assertEqual(self.drawn._STATE.exaggeration, 5.0)
        self.assertIn("V: exageración (×5,0)", self.status[-1])
        self.assertEqual(len(tool._points), 3)  # V no toca la traza
        provisional = tool._profile
        tool.modal(self.context, press("RET"))
        saver = self.saver("Perfil exagerado")
        self.assertEqual(saver.execute(self.context), {"FINISHED"}, self.reports)
        self.assertEqual(self.drawn._STATE.exaggeration, 5.0)  # la vista sigue como estaba
        stored = self.store.read_profile(self.project, "Perfil exagerado")
        self.assertEqual(stored.sections[0].profile.z.tobytes(), provisional.z.tobytes())
        self.assertEqual(stored.sections[0].profile.stations.s.tobytes(), provisional.stations.s.tobytes())
        self.assertFalse([key for key in stored.settings if "exag" in key.lower()], stored.settings)
        plain = SimpleNamespace(sections=(SimpleNamespace(name=stored.sections[0].name, profile=provisional),), surfaces=())
        self.assertEqual(self.store.profile_csv_rows(stored), self.store.profile_csv_rows(plain))
        self.assertEqual(tool.modal(self.context, press("ESC")), {"CANCELLED"})

        opener = self.opener("Perfil exagerado")
        self.assertEqual(opener.execute(self.context), {"RUNNING_MODAL"}, self.reports)
        self.assertEqual(self.drawn._STATE.exaggeration, 1.0)
        self.assertIn("V: exageración (H = V)", self.status[-1])
        self.assertEqual(opener.modal(self.context, press("V")), {"RUNNING_MODAL"})
        self.assertEqual(self.drawn._STATE.exaggeration, 2.0)
        self.assertEqual(opener.modal(self.context, press("LEFTMOUSE", at=(0.0, 0.0))), {"PASS_THROUGH"})  # sigue sin editarse
        opener.modal(self.context, press("ESC"))


    # --- (h) Sin capas de líneas y el nombre libre (T44) ------------------------------------------------------------------------------

    def test_h_without_layers_of_lines_the_series_is_grey_and_the_proposed_name_is_free(self) -> None:
        """UI-03, UI-13, UI-21 (T44; hallazgos 4 y 8 del H3): sin capas de líneas en el proyecto, «Serie de perfiles…» no se puede lanzar y
        lo dice (``poll_message_set``, que Blender enseña en su descripción emergente) y el menú Topografía la dibuja en gris, en español y
        en inglés; el error al pulsarla queda solo para lo que no se ve desde el menú. «Guardar perfil» abre con el primer nombre libre donde
        se guardará: con «Perfil 1» guardado en el proyecto, «Perfil 2» y sin el aviso de sustituir; con una superficie de V01, «Perfil 1»
        (en V01 no hay ninguno); en inglés, «Profile 2» con «Profile 1» guardado."""
        series = self.tool.GEOBLENDER_OT_gis_create_profile_series
        commands = _module("bl.ui.commands")

        def polled() -> tuple[bool, list[str]]:
            messages: list[str] = []
            with mock.patch.object(series, "poll_message_set", classmethod(lambda _cls, text: messages.append(text)), create=True):
                return bool(series.poll(bpy.context)), messages

        for language in ("es", "en"):
            with self.subTest(idioma=language):
                self.i18n.set_language(language)
                self.assertEqual(polled(), (False, [NO_LINES[language]]))
                self.assertEqual(commands.not_applicable(None, commands.catalog().commands[SERIES]), NO_LINES[language])
                shown = draw(getattr(bpy.types, TOPOGRAPHY), bpy.context)
                (item,) = [item for item in shown.items if item.target == SERIES]
                self.assertFalse(item.enabled)
        self.i18n.set_language("es")
        with mock.patch.object(self.session, "write_unavailable", return_value="Proyecto en solo lectura: prueba"):
            self.assertEqual(polled(), (False, ["Proyecto en solo lectura: prueba"]))  # lo de siempre, antes

        trace = np.array([[CENTER[0] - 50.0, CENTER[1] - 20.0], [CENTER[0] + 40.0, CENTER[1] + 25.0]])
        self.store.save_profile(self.project, "Perfil 1", [self.store.SurfaceInput(GROUND, GROUND)], step_m=5.0, trace=trace)
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})

        def proposed(*names: str) -> tuple[str, str]:
            tool = self.start(*names)
            self.click(tool, (-60.0, -40.0), (50.0, 30.0))
            tool.modal(self.context, press("RET"))
            saver = self.saver("")
            self.assertEqual(saver.invoke(context, None), {"RUNNING_MODAL"})
            saver.layout = FakeLayout()
            self.tool.GEOBLENDER_OT_gis_save_profile.draw(saver, self.context)
            tool.modal(self.context, press("ESC"))
            return saver.profile_name, " ".join(saver.layout.texts())

        name, texts = proposed(GROUND)
        self.assertEqual(name, "Perfil 2")
        self.assertNotIn("ya está guardado", texts)
        self.assertIn("Se guarda en el proyecto", texts)
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        name, texts = proposed(GROUND, DESIGN)
        self.assertEqual(name, "Perfil 1")
        self.assertIn("Se guarda en la versión V01", texts)
        self.scene_versions.set_active(bpy.context, self.project, None, remember=False)
        self.i18n.set_language("en")
        self.store.save_profile(self.project, "Profile 1", [self.store.SurfaceInput(GROUND, GROUND)], step_m=5.0, trace=trace)
        self.assertEqual(proposed(GROUND)[0], "Profile 2")


    def test_i_the_proposed_file_follows_what_is_chosen_unless_typed_by_hand(self) -> None:
        """RF-028-12, UI-21 (T45; hallazgo 5 del H3): «Exportar perfiles…» abre con el fichero de lo primero de la lista; al elegir un perfil
        o una serie, el fichero propuesto pasa a su nombre, con la misma regla (``exports/<nombre>_<versión>.csv``), y el recuento con él;
        la serie se exporta con el suyo. Un fichero escrito a mano (o elegido con el explorador) no cambia al elegir otra cosa; vaciado,
        vuelve a proponerse."""
        from tests.support import profile_csv

        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        trace = np.array([[CENTER[0] - 60.0, CENTER[1] - 10.0], [CENTER[0] + 50.0, CENTER[1] + 35.0]])
        self.store.save_profile(self.project, "Perfil norte", [self.store.SurfaceInput(DESIGN, DESIGN)], step_m=5.0, trace=trace,
                                version=self.v1.uid)
        axis = np.array([[CENTER[0] - 70.0, CENTER[1]], [CENTER[0] + 70.0, CENTER[1]]])
        series = self.store.save_series(self.project, "Serie norte", [self.store.SurfaceInput(DESIGN, DESIGN)], step_m=4.0, start_m=0.0,
                                        spacing_m=20.0, left_m=15.0, right_m=15.0, axis=axis, version=self.v1.uid)
        cls = self.tool.GEOBLENDER_OT_gis_export_profiles
        exporter = operator_self(cls, report=self.report, bl_idname=cls.bl_idname, **_defaults(cls))
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})
        self.assertEqual(exporter.invoke(context, None), {"RUNNING_MODAL"}, self.reports)
        keywords = cls.__annotations__["choice"].keywords
        items = keywords["items"](exporter, self.context)
        exports = self.root / "exports"

        def choose(label: str) -> str:
            """Elige ``label`` en la lista como lo hace Blender: pone el valor y llama a su ``update``."""
            exporter.choice = next(identifier for identifier, shown, _about in items if shown == label)
            follow = keywords.get("update")
            if follow is not None:
                follow(exporter, self.context)
            return exporter.filepath

        first = Path(exporter.filepath)
        self.assertEqual(first.parent, exports)
        self.assertEqual(choose("Perfil norte (V01)"), str(exports / "perfil_norte_v01.csv"))
        self.assertEqual(choose("Serie norte (V01)"), str(exports / "serie_norte_v01.csv"))
        exporter.layout = FakeLayout()
        cls.draw(exporter, self.context)
        self.assertIn(f"Se exportarán {len(series.sections)} perfiles", exporter.layout.texts())
        self.assertEqual(choose("Perfil norte (V01)"), str(exports / "perfil_norte_v01.csv"))

        typed = str(self.folder / "mi_entrega.csv")  # escrito a mano o elegido con el explorador
        exporter.filepath = typed
        self.assertEqual(choose("Serie norte (V01)"), typed)
        self.assertEqual(choose("Perfil norte (V01)"), typed)
        exporter.filepath = ""
        self.assertEqual(choose("Serie norte (V01)"), str(exports / "serie_norte_v01.csv"))

        self.assertEqual(exporter.execute(self.context), {"FINISHED"}, self.reports)
        parsed = profile_csv.parse((exports / "serie_norte_v01.csv").read_bytes())
        self.assertEqual(len(parsed.sections), len(series.sections))
        self.assertFalse(Path(typed).exists())

if __name__ == "__main__":
    unittest.main()
