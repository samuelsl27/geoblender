# SPDX-License-Identifier: GPL-3.0-or-later
"""La herramienta de perfil, con eventos simulados (spec 028, T09 y T10; HU-028-1; RF-028-10, RF-028-11, RF-028-25; plan 028 §5.5, P-1,
P-2 y P-3; UI-04, UI-07, UI-11, UI-14, UI-16, UI-17, UI-18).

Un proyecto propio (200 × 200 m en celdas de 2 m, sin versiones) con dos superficies inventadas —un plano inclinado y otro con un
bloque sin dato— y una capa de líneas con un eje. En ``blender -b`` no hay regiones ni se aplica un cambio de espacio de trabajo: la
prueba sustituye solo **el rayo de la vista** bajo el ratón (``gis_profile.view_ray``), la tolerancia de elegir una línea, la
disposición «Diseño y perfil» (``open_layout``, ``restore_layout``), su segunda área (``elevation_area``), el punto del ratón en ella
(``elevation_point``) y lo que pinta la GPU (``bl.draw.dh_overlay.paint``); lo demás es de verdad (la
lista de superficies, la lectura por ventana, el muestreo, el alzado de ``bl.draw.profile`` y el proyecto). Los valores son **de
prueba**, inventados.

- UI-04 (a): al abrirla, la lista de las superficies con su nombre para una persona (nunca la clave interna) bajo su versión y su
  estado; sin versión activa y con dos MDT del proyecto (el terreno no se distingue), ninguna marcada y el aviso de elegir (T33). Sin
  ninguna elegida, no empieza y lo dice.
- UI-04 (g; T33): la última selección aceptada se recuerda en la sesión: al abrirla otra vez, marcadas las de entonces.
- RF-028-10, P-1, P-2 (b): cada clic añade un vértice y el alzado se actualiza con el perfil muestreado en proceso (la cota del plano
  a ≤ 10⁻⁹ m, el hueco sin unir); las rejillas se leen **por ventana** (menos celdas que la rejilla entera) y se guardan por su hash
  mientras la herramienta está abierta; Retroceso quita el último; la barra de estado dice las teclas y que el perfil es provisional
  (UI-14). El proyecto no cambia.
- RF-028-10 (c): ``L`` toma como traza la línea de una capa bajo el ratón; lejos de toda línea no cambia nada y lo dice.
- RF-028-25, UI-11, UI-16, UI-17 (d): Esc, conmutar a Blender (otro espacio de trabajo o el aviso del conmutador) y cambiar de proyecto
  quitan la traza, el alzado y el texto de la barra, vacían la caché y no escriben nada; con Esc vuelve la disposición de antes.
- RF-028-10, UI-18 (e): Intro con una traza válida no escribe nada (guardar llega con «Guardar perfil»); la orden es la real del
  catálogo, no la provisional.
- UI-34, UI-16 (h; T35): los botones del diálogo de las superficies son los de Geoblender, «Dibujar la traza» y «Cancelar» (no el
  «Cancel» de Blender), y el primero lanza la herramienta con lo marcado; el ``cancel()`` de la ventana, que Blender llama después de
  lanzarla (trampas §5), no la cierra. La barra dice «1 vértice», en singular.
- RF-028-25, UI-16, UI-17 (i; T35): Ctrl+F10 a mitad de la herramienta la cierra y, al volver a Geoblender, la ventana va a la disposición
  de antes, como con Esc (no a «Diseño y perfil»); si la herramienta no la cambió, no se toca.
- RF-028-11, UI-07, UI-11 (f): con el ratón sobre el alzado, la abscisa, X, Y y la cota de cada superficie en ese punto (m con
  dos decimales y coma; el hueco, «sin dato») y su marca en planta sobre la traza; el cursor y su marca **nunca** entran en lo que se
  guardaría o exportaría (el perfil de la herramienta, sus filas de estaciones y el CSV de la T07 no cambian) ni en el alzado construido,
  y se quitan al salir del alzado, al cambiar la traza y al cerrar.
- RF-028-14, UI-07, UI-13, UI-18, UI-28 (j; T40): «Área entre dos superficies del perfil…» (y la tecla ``A``) en gris con su motivo sin perfil
  o con una sola superficie; con dos, el área por encima y por debajo de la primera, bit a bit la de ``gis.profiles.area_between``, en m²
  con coma; sin textos cortados, con la barra de estado entera en 1920 px, y sin escribir nada en el proyecto.
- RF-028-09, UI-02, UI-05 (k; T42): con el alzado a ×10 sin caber en alto, Mayús+rueda y Ctrl+rueda sobre el alzado lo desplazan en
  vertical (la rueda hacia arriba, hacia cotas más altas) sin que pasen a Blender; fuera del alzado, sin modificador o con los dos, la
  rueda sigue siendo de Blender. La barra de estado con «ajustada» cabe en 1920 px. Nada se escribe en el proyecto.
- UI-28 (l; T43, hallazgo 3 del H3): el área del alzado crece hasta su alto mínimo por la escala subiendo el borde con la planta (la
  orden de Blender, sustituida); a 1,0 no se toca; si Blender no lo deja aún, se intenta en el siguiente evento.
- UI-05, UI-11, UI-32 (m; T47, hallazgo 9 del H3): con un perfil de una serie en el alzado, AvPág y RePág pasan al siguiente y al anterior,
  con la exageración elegida y la cota a la que se desplazó; en los extremos no hacen nada y la barra lo dice hasta la siguiente tecla; con
  modificadores, en un perfil suelto y en la herramienta pasan a Blender. Al crear una serie se abre su primer perfil con dato. Con un perfil
  obsoleto, la barra lleva la causa corta (con «…» si hace falta) y termina en «Esc: cerrar»; la causa entera y lo que la rehace, en el rótulo.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import hashlib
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
from tests.support.fake_layout import FakeLayout, Item, operator_self
from tests.support.trees import remove_tree

REASON = "Prueba de la herramienta de perfil"
LAYERS_TYPE = "gis.test_layers_028"
CENTER = (523000.0, 4387000.0)
HALF_M, STEP_M = 100.0, 2.0
AXES = "gis_fea_ejes_perfil"
AXIS = ((-60.0, -50.0), (0.0, -10.0), (50.0, 40.0))
DRAW_PROFILE = "geoblender.gis_draw_profile"
NAMES = ("Suelo perfil", "Techo perfil")
"""Los nombres para una persona de las dos superficies (los de ``gis_dtm_suelo_perfil`` y ``gis_dtm_techo_perfil``; T33)."""
INTERNAL = ("gis_", "des_", "res_")
STATUS_BAR_PX = 1880.0
"""Lo que cabe de un texto de la barra de estado en una ventana de 1920 px, con 20 px de margen a cada lado (T40)."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def plane_a(x: Any, y: Any) -> Any:
    """La primera superficie: un plano inclinado."""
    return 410.0 + 0.12 * (np.asarray(x) - CENTER[0]) - 0.05 * (np.asarray(y) - CENTER[1])


def plane_b(x: Any, y: Any) -> Any:
    """La segunda: otro plano, con un bloque sin dato de 20 m de ancho en X."""
    return 395.0 + 0.02 * (np.asarray(x) - CENTER[0]) + 0.03 * (np.asarray(y) - CENTER[1])


def press(kind: str, *, at: tuple[float, float] | None = None, value: str = "PRESS") -> SimpleNamespace:
    """Un evento simulado: ``at``, el punto relativo al centro, en planta, al que apunta el ratón (lo traduce el rayo sustituido)."""
    return SimpleNamespace(type=kind, value=value, mouse_x=0, mouse_y=0, at=at)


def write_grid(project: Any, name: str, values: np.ndarray) -> str:
    """La rejilla ``values`` del proyecto (su ventana y su paso) como superficie ``name``, con la operación de remuestreo de la 006."""
    gis_store = _module("gis.store")
    record = project.record
    grid = _module("gis.grid").project_grid(record.window, float(record.grid_step_m))
    crs, vertical = gis_store.project_references(project)
    handle = _module("core.provenance.operations").begin_operation(project, _module("gis.provenance").RESAMPLE, settings={"nombre": name},
                                                                   executor="blender")
    library, library_version = _module("gis.crs").crs_library()
    with gis_store.ResultWriter(project, handle) as out:
        out.raster(name, _module("gis.raster").Raster(grid, values, crs, vertical))
        records = out.commit(software={library: library_version}, message=REASON)
    return str(records[0].name)


def footer_layout() -> FakeLayout:
    """Un *layout* simulado cuyo ``template_popup_confirm`` devuelve unas propiedades con su lista de superficies (``surfaces``), como las de
    la orden que lanza el botón."""
    layout = FakeLayout()

    def confirm(*args: Any, text: str = "", icon: str = "NONE", **options: Any) -> SimpleNamespace:
        properties = SimpleNamespace(surfaces=FakeRows())
        layout._add(Item("template_popup_confirm", text, icon, args[0] if args else "", properties, options))
        return properties

    layout.template_popup_confirm = confirm  # type: ignore[method-assign]
    return layout


def measure(text: str) -> float:
    """El ancho de un texto sin ``blf`` (7 px por carácter)."""
    return 7.0 * len(text)


class FakeRows(list):
    """Una colección de Blender simulada (``add`` y ``clear``)."""

    def add(self) -> SimpleNamespace:
        row = SimpleNamespace(name="", label="", detail="", use=False)
        self.append(row)
        return row

    def clear(self) -> None:
        del self[:]


class ProfileToolTest(unittest.TestCase):
    """La extensión habilitada y un proyecto en escritura para toda la clase."""

    origin: ClassVar[np.ndarray]

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-p09-"))
        cls.addClassCleanup(remove_tree, folder)
        (folder / "proyectos").mkdir()
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.tool = _module("bl.ops.gis_profile")
        cls.drawn = _module("bl.draw.profile")
        cls.switcher = _module("bl.ui.switcher")
        cls.gis_store = _module("gis.store")
        cls.i18n = _module("core.i18n")
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(CENTER[0] - HALF_M, CENTER[1] - HALF_M, CENTER[0] + HALF_M,
                                                                          CENTER[1] + HALF_M), grid_step_m=STEP_M))
        cls.project = core_project.create_project(folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        contract = _module("core.provenance.contract")
        contract.register_operation(contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(contract.unregister_operation, LAYERS_TYPE)
        grid = _module("gis.grid").project_grid(cls.project.record.window, STEP_M)
        x, y = grid.centers()
        second = plane_b(x, y)
        second[:, (x[0] >= CENTER[0] + 10.0) & (x[0] < CENTER[0] + 30.0)] = np.nan
        cls.surfaces = (cls.write_grid("suelo perfil", plane_a(x, y)), cls.write_grid("techo perfil", second))
        cls.write_layer()
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        georef = _module("bl.scene.georef").project_georeference()
        cls.origin = np.array(georef.origin, dtype=np.float64)

    @classmethod
    def write_grid(cls, name: str, values: np.ndarray) -> str:
        return write_grid(cls.project, name, values)

    @classmethod
    def write_layer(cls) -> None:
        """La capa ``gis_fea_ejes_perfil`` con una línea, «Eje norte» (como la deja la 006)."""
        vector, datasets, builtin = _module("gis.vector"), _module("core.datasets"), _module("core.content.builtin")
        srs = int(cls.project.record.crs_epsg)
        columns = (vector.FieldColumn("nombre", "nombre", "TEXT"),)
        line = np.asarray(AXIS, dtype=np.float64) + np.asarray(CENTER)
        layer = vector.FeatureLayer("line", (1,), (((line,),),), columns, {"nombre": ("Eje norte",)})
        rows = cls.gis_store.feature_rows(layer, srs)
        handle = _module("core.provenance.operations").begin_operation(cls.project, LAYERS_TYPE, settings={"name": AXES}, executor="blender")
        with cls.project.write_transaction() as conn:
            conn.execute(f'CREATE TABLE "{AXES}" (fid INTEGER PRIMARY KEY NOT NULL, geom {layer.geometry_type}, "nombre" TEXT)')
            conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'features', ?, '', ?)", (AXES, AXES, srs))
            conn.execute("INSERT INTO gpkg_geometry_columns (table_name, column_name, geometry_type_name, srs_id, z, m) VALUES (?, 'geom', ?, ?, 0, 0)",
                         (AXES, layer.geometry_type, srs))
            conn.executemany(f'INSERT INTO "{AXES}" VALUES (?, ?, ?)', rows)
            handle.complete(conn, outputs=(datasets.DatasetSpec(AXES, "gis", "vector", datasets.Store.GPKG, AXES, reader=builtin.GPKG_LAYER.id, role="features",
                                                                crs_epsg=srs, input_uid=None, immutable=False),), message="Capa de prueba del perfil")

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.status: list[Any] = []
        self.workspace = SimpleNamespace(name="Geoblender · Diseño y perfil", status_text_set=self.status.append)
        self.context = SimpleNamespace(scene=bpy.context.scene, evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get, workspace=self.workspace,
                                       window=None, window_manager=SimpleNamespace(modal_handler_add=lambda op: None))
        self.area = SimpleNamespace(as_pointer=lambda: 90909, tag_redraw=lambda: None, type="VIEW_3D", regions=())
        self.restored: list[str] = []
        patches = {
            "view_ray": mock.patch.object(self.tool, "view_ray", side_effect=self.ray),
            "pick_tolerance_m": mock.patch.object(self.tool, "pick_tolerance_m", return_value=5.0),
            "open_layout": mock.patch.object(self.tool, "open_layout", return_value=(self.workspace.name, "Principal")),
            "elevation_area": mock.patch.object(self.tool, "elevation_area", return_value=self.area),
            "restore_layout": mock.patch.object(self.tool, "restore_layout", side_effect=lambda context, name: self.restored.append(name)),
        }
        for patcher in patches.values():
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.tool.close_all)
        self.reports: list[tuple[str, str]] = []

    def ray(self, _context: Any, event: Any, _skip: int = 0) -> Any:
        """El rayo vertical de la vista en planta que pasa por el punto ``event.at`` (relativo al centro, en locales), desde arriba."""
        if event.at is None:
            return None
        x, y = (np.asarray(event.at, dtype=np.float64) + np.asarray(CENTER) - self.origin[:2]).tolist()
        return (x, y, 2000.0 - self.origin[2]), (0.0, 0.0, -1.0)

    def operator(self, **values: Any) -> Any:
        cls = self.tool.GEOBLENDER_OT_gis_draw_profile
        found = operator_self(cls, report=lambda kind, text: self.reports.append((next(iter(kind)), text)), bl_idname=cls.bl_idname,
                              **{**_defaults(cls), **values})
        found.surfaces = FakeRows()
        return found

    def start(self) -> Any:
        """La orden abierta: la lista propuesta (``invoke``, con el diálogo sustituido) y, al aceptarla, el modal (``execute``)."""
        tool = self.operator()
        dialogs: list[Any] = []
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(
            modal_handler_add=lambda op: None, invoke_props_dialog=lambda op, **options: dialogs.append(options) or {"RUNNING_MODAL"})})
        self.assertEqual(tool.invoke(context, None), {"RUNNING_MODAL"})
        self.assertEqual(len(dialogs), 1)
        for row in tool.surfaces:
            row.use = True
        self.assertEqual(tool.execute(self.context), {"RUNNING_MODAL"})
        return tool

    def project_print(self) -> tuple[Any, ...]:
        """Lo que el proyecto tiene: el hash de cada fichero (el GeoPackage incluido) y los registros de la procedencia."""
        files = {}
        for path in sorted(Path(self.project.root).rglob("*")):
            if path.is_file() and not path.name.endswith(("-journal", "-wal", "-shm")):
                files[str(path.relative_to(self.project.root))] = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.project.read() as conn:
            counts = tuple(int(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]) for table in ("gb_operation", "gb_dataset"))
        return (files, counts)

    def click(self, tool: Any, *points: tuple[float, float]) -> None:
        for at in points:
            self.assertEqual(tool.modal(self.context, press("LEFTMOUSE", at=at)), {"RUNNING_MODAL"})

    # --- (a) La lista de superficies ------------------------------------------------------------------------------------------------------

    def test_a_the_list_of_surfaces(self) -> None:
        """UI-04, UI-06/08 (T33): la lista con el nombre para una persona de cada superficie, nunca la clave interna, bajo su versión («Del
        proyecto») y su estado («vigente»), dichos una vez por grupo; sin versión activa y con dos MDT del proyecto el terreno no se distingue:
        ninguna marcada, con el aviso de elegir. Sin ninguna elegida, no empieza y lo dice, sin dibujo ni texto en la barra."""
        tool = self.operator()
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})
        self.assertEqual(tool.invoke(context, None), {"RUNNING_MODAL"})
        self.assertEqual([row.label for row in tool.surfaces], list(NAMES))
        self.assertEqual({row.detail for row in tool.surfaces}, {"Del proyecto · vigente"})
        self.assertFalse(any(row.use for row in tool.surfaces), "el terreno no se distingue: ninguna marcada")
        self.tool.GEOBLENDER_OT_gis_draw_profile.draw(tool, context)
        shown = [item for item in tool.layout.items if item.kind == "prop" and item.target == "use"]
        self.assertEqual([item.text for item in shown], list(NAMES))
        texts = tool.layout.texts()
        self.assertEqual(texts.count("Del proyecto · vigente"), 1, texts)
        self.assertIn("Marque las superficies que quiere dibujar en el perfil", texts)
        self.assertFalse([text for text in texts + [item.text for item in shown] if text.startswith(INTERNAL)])
        for row in tool.surfaces:
            row.use = False
        self.assertEqual(tool.execute(self.context), {"CANCELLED"})
        self.assertIn("al menos una superficie", self.reports[-1][1])
        self.assertFalse(self.tool.TRACE.active)
        self.assertIsNone(self.drawn.shown())

    # --- (b) Los clics, el alzado y la caché ----------------------------------------------------------------------------------------------

    def test_b_each_vertex_updates_the_elevation_from_windows_cached_by_hash(self) -> None:
        """RF-028-10, P-1, P-2, UI-14: cada clic añade un vértice y el alzado (en su área) se actualiza con el perfil muestreado en proceso:
        las cotas del plano a ≤ 10⁻⁹ m en cada estación, el hueco de la segunda sin cota; las rejillas, leídas por ventana y guardadas por
        su hash; Retroceso quita el último. La barra dice que el perfil es provisional y las teclas. Nada cambia en el proyecto."""
        before = self.project_print()
        tool = self.start()
        self.assertTrue(self.tool.TRACE.active)
        self.assertIn("Esc: cancelar", self.status[-1])
        self.assertIn("L:", self.status[-1])
        self.assertIn("sin guardar", self.status[-1])
        self.click(tool, (-70.0, -60.0))
        self.assertIsNone(self.drawn.shown())  # con un vértice no hay perfil
        self.click(tool, (40.0, -60.0))
        first = self.drawn.shown()
        self.assertIsNotNone(first)
        self.assertEqual(first.names, NAMES)
        self.assertAlmostEqual(float(first.stations.s[-1]), 110.0, delta=1e-9)
        self.assertLessEqual(float(np.max(np.abs(first.z[0] - plane_a(first.stations.x, first.stations.y)))), 1e-9)
        self.assertTrue(np.isnan(first.z[1][(first.stations.x > CENTER[0] + 12.0) & (first.stations.x < CENTER[0] + 28.0)]).all())
        self.assertTrue(first.holes[1])
        self.assertEqual(self.drawn._STATE.note, "Perfil provisional (sin guardar)")  # UI-14: en el alzado
        self.click(tool, (40.0, 50.0))
        third = self.drawn.shown()
        self.assertAlmostEqual(float(third.stations.s[-1]), 220.0, delta=1e-9)
        self.assertLessEqual(float(np.max(np.abs(third.z[0] - plane_a(third.stations.x, third.stations.y)))), 1e-9)
        self.assertIn("3 vértices", self.status[-1])
        self.assertIn("220,00 m", self.status[-1])
        cached = self.tool.CACHE.entries()
        self.assertEqual(len(cached), 2)
        full = (HALF_M * 2 / STEP_M) ** 2
        for raster in cached:
            self.assertLess(raster.grid.ncols * raster.grid.nrows, full)  # por ventana, no la rejilla entera
        tool.modal(self.context, press("BACK_SPACE"))
        again = self.drawn.shown()
        self.assertAlmostEqual(float(again.stations.s[-1]), 110.0, delta=1e-9)
        self.assertTrue(np.array_equal(again.z, first.z, equal_nan=True))
        self.assertEqual(tool.modal(self.context, press("MIDDLEMOUSE")), {"PASS_THROUGH"})  # orbitar y encuadrar siguen
        self.assertEqual(tool.modal(self.context, press("LEFTMOUSE", value="RELEASE")), {"PASS_THROUGH"})
        self.assertEqual(len(tool._points), 2)
        tool.modal(self.context, press("BACK_SPACE"))
        self.assertIsNone(self.drawn.shown())  # un vértice: sin perfil
        self.assertEqual(tool.modal(self.context, press("ESC")), {"CANCELLED"})
        self.assertEqual(self.project_print(), before)

    # --- (c) La línea de una capa ---------------------------------------------------------------------------------------------------------

    def test_c_l_takes_the_line_of_a_layer(self) -> None:
        """RF-028-10: ``L`` con el ratón junto a la línea de una capa la toma como traza (sus vértices, su capa y su número); lejos de toda
        línea, nada cambia y lo dice. Un clic después la convierte en una traza dibujada."""
        before = self.project_print()
        tool = self.start()
        self.click(tool, (-90.0, 90.0))
        self.assertEqual(tool.modal(self.context, press("L", at=(80.0, -80.0))), {"RUNNING_MODAL"})
        self.assertIn("ninguna línea", self.status[-1])
        self.assertEqual(len(tool._points), 1)
        self.assertEqual(tool.modal(self.context, press("L", at=(-1.0, -9.0))), {"RUNNING_MODAL"})
        line = np.asarray(AXIS) + np.asarray(CENTER)
        self.assertTrue(np.array_equal(np.array(tool._points), line))
        self.assertEqual(tool._source, (AXES, 1))
        shown = self.drawn.shown()
        length = float(np.sum(np.hypot(*np.diff(line, axis=0).T)))
        self.assertAlmostEqual(float(shown.stations.s[-1]), length, delta=1e-9)
        self.assertIn("Eje norte", self.status[-1])
        self.click(tool, (60.0, 60.0))
        self.assertIsNone(tool._source)
        self.assertEqual(len(tool._points), 4)
        tool.modal(self.context, press("ESC"))
        self.assertEqual(self.project_print(), before)

    # --- (d) Cancelar, conmutar y cambiar de proyecto -------------------------------------------------------------------------------------

    def test_d_cancel_and_switch_leave_nothing(self) -> None:
        """RF-028-25, UI-11, UI-16, UI-17: Esc, otro espacio de trabajo (conmutar con Ctrl+F10), el aviso del conmutador y otro proyecto
        quitan la traza, el alzado y el texto de la barra, vacían la caché (sin memoria retenida) y no escriben nada; con Esc vuelve la
        disposición de antes, y al conmutar no se toca."""
        before = self.project_print()
        for how in ("esc", "switch", "hook", "project"):
            with self.subTest(como=how):
                del self.restored[:]
                tool = self.start()
                self.click(tool, (-50.0, 0.0), (50.0, 10.0))
                self.assertIsNotNone(self.drawn.shown())
                self.assertTrue(self.drawn.drawing())
                self.assertEqual(len(self.tool.CACHE), 2)
                if how == "esc":
                    result = tool.modal(self.context, press("ESC"))
                elif how == "switch":
                    switched = SimpleNamespace(**{**vars(self.context), "workspace": SimpleNamespace(name="Layout", status_text_set=self.status.append)})
                    result = tool.modal(switched, press("MOUSEMOVE"))
                elif how == "hook":
                    for hook in self.switcher.blender_hooks():
                        hook()
                    self.assertFalse(self.drawn.drawing())  # en el acto, sin esperar a otro evento
                    result = tool.modal(self.context, press("MOUSEMOVE"))
                else:
                    with mock.patch.object(self.tool, "current_project", return_value=object()):
                        result = tool.modal(self.context, press("MOUSEMOVE"))
                self.assertEqual(result, {"CANCELLED"})
                self.assertEqual(self.restored, ["Principal"] if how == "esc" else [])
                self.assertFalse(self.tool.TRACE.active)
                self.assertIsNone(self.drawn.shown())
                self.assertFalse(self.drawn.drawing())
                self.assertIsNone(self.status[-1])
                self.assertEqual(len(self.tool.CACHE), 0)
                self.assertEqual(self.switcher.blender_hooks().count(tool._hook), 0)
                self.assertEqual(self.project_print(), before)

    # --- (e) Intro y la orden -------------------------------------------------------------------------------------------------------------

    def test_e_enter_writes_nothing_and_the_order_is_real(self) -> None:
        """RF-028-10, UI-18: Intro con una traza válida no escribe nada en el proyecto (guardar es de «Guardar perfil») y la herramienta sigue;
        con un solo vértice lo dice. La orden es la real del catálogo (no la provisional), con su nombre y disponible con el proyecto abierto."""
        before = self.project_print()
        tool = self.start()
        self.click(tool, (-30.0, 0.0))
        self.assertEqual(tool.modal(self.context, press("RET")), {"RUNNING_MODAL"})
        self.assertIn("dos vértices", self.status[-1])
        self.click(tool, (30.0, 20.0))
        self.assertEqual(tool.modal(self.context, press("RET")), {"RUNNING_MODAL"})
        self.assertIsNotNone(self.drawn.shown())
        self.assertEqual(self.project_print(), before)
        tool.modal(self.context, press("ESC"))
        commands = _module("bl.ui.commands")
        cls = commands.registered_class(DRAW_PROFILE)
        self.assertIs(cls, self.tool.GEOBLENDER_OT_gis_draw_profile)
        self.assertFalse(commands.is_provisional(cls))
        self.assertEqual(cls.bl_label, "Perfil de superficies")  # el texto del catálogo, en el idioma activo
        self.assertTrue(bpy.ops.geoblender.gis_draw_profile.poll())

    # --- (f) El cursor sobre el alzado -----------------------------------------------------------------------------------------------------

    def saved(self, tool: Any) -> tuple[Any, ...]:
        """Lo que la herramienta guardaría y exportaría hoy con su traza: el perfil (sus estaciones, sus cotas y sus huecos), las filas de la
        tabla de estaciones (``gis.profile_store.station_rows``) y el CSV de la T07 (``profile_csv_rows`` y ``profile_csv_bytes``)."""
        store = _module("gis.profile_store")
        profile, trace = tool._profile, np.array(tool._points, dtype=np.float64)
        section = store.Section(0, "Perfil de prueba", None, trace, profile)
        stored = store.StoredProfile("Perfil de prueba", store.KIND_PROFILE, "", "", "", {}, (section,), (), ())
        points = profile.stations
        arrays = tuple(np.array(item, copy=True) for item in (points.s, points.x, points.y, points.vertex, profile.z))
        return (trace.tobytes(), profile.names, profile.holes, tuple(item.tobytes() for item in arrays), store.station_rows([section]),
                store.profile_csv_bytes(store.profile_csv_rows(stored)))

    def painted(self, region: Any) -> tuple[Any, tuple[Any, ...]]:
        """Un redibujo del alzado sin GPU: lo construido y lo que se pintaría."""
        overlay = _module("bl.draw.dh_overlay")
        with mock.patch.object(overlay, "paint") as paint, mock.patch.object(self.drawn, "_measure", measure):
            built = self.drawn.paint_region(self.area, region, scale=1.0)
        self.assertIsNotNone(built)
        return built, tuple(paint.call_args[0][0])

    def hover(self, tool: Any, at: tuple[float, float] | None) -> None:
        with mock.patch.object(self.tool, "elevation_point", return_value=at):
            self.assertEqual(tool.modal(self.context, press("MOUSEMOVE", value="NOTHING")), {"PASS_THROUGH"})

    def test_f_the_cursor_over_the_elevation_is_never_saved(self) -> None:
        """RF-028-11, UI-07, UI-11: con el ratón sobre el alzado, su abscisa, X, Y y la cota de cada superficie en ese punto (m con
        dos decimales y coma; en el hueco, «sin dato») y su marca en planta sobre la traza; lo que se guardaría o exportaría (el perfil, sus
        filas y el CSV) y el alzado construido no cambian con el cursor encima; salir del alzado, cambiar la traza y Esc lo quitan."""
        magnitudes = _module("core.magnitudes")
        georef = _module("core.georef")
        before = self.project_print()
        tool = self.start()
        self.click(tool, (-70.0, -60.0), (40.0, -60.0), (40.0, 50.0))
        profile, saved = tool._profile, self.saved(tool)
        region = SimpleNamespace(type="WINDOW", x=0, y=0, width=1200, height=480)
        self.area.regions = (region,)
        built, items = self.painted(region)
        y = (built.plot[1] + built.plot[3]) / 2.0
        for s, hole in ((50.0, False), (90.0, True)):
            with self.subTest(abscisa=s):
                self.hover(tool, (float(built.mapping.to_px(s, 0.0)[0]), y))
                found = self.drawn.cursor()
                self.assertIsNotNone(found)
                x_abs, y_abs = CENTER[0] - 70.0 + s, CENTER[1] - 60.0
                self.assertAlmostEqual(found.s, s, delta=1e-9)
                self.assertAlmostEqual(found.x, x_abs, delta=1e-9)
                self.assertAlmostEqual(found.y, y_abs, delta=1e-9)
                self.assertAlmostEqual(found.z[0], float(plane_a(x_abs, y_abs)), delta=1e-9)
                if hole:
                    self.assertTrue(np.isnan(found.z[1]))
                else:
                    self.assertAlmostEqual(found.z[1], float(plane_b(x_abs, y_abs)), delta=1e-9)
                again, shown = self.painted(region)
                self.assertIs(again, built)  # el alzado construido no cambia: el cursor va aparte
                self.assertEqual(shown[:len(items)], items)
                texts = [item.text for item in shown[len(items):] if hasattr(item, "text")]
                second = "sin dato" if hole else magnitudes.format("length", float(plane_b(x_abs, y_abs)))
                self.assertEqual(texts, [f"Abscisa {magnitudes.format('length', s)}",
                                         f"X {magnitudes.format('coordinate', x_abs)} · Y {magnitudes.format('coordinate', y_abs)}",
                                         f"{NAMES[0]}: {magnitudes.format('length', float(plane_a(x_abs, y_abs)))}",
                                         f"{NAMES[1]}: {second}"])
                mark = self.tool.TRACE.mark
                self.assertIsNotNone(mark)
                local = georef.world_to_local(np.array([[x_abs, y_abs, float(plane_a(x_abs, y_abs))]]), georef.GeoOrigin(*(int(value) for value in self.origin)))[0]
                self.assertTrue(np.allclose(mark[:2], local[:2], atol=1e-3))
                self.assertIs(tool._profile, profile)
                self.assertEqual(self.saved(tool), saved)  # nada del cursor en lo guardado ni en el CSV
        self.hover(tool, None)  # fuera del alzado
        self.assertIsNone(self.drawn.cursor())
        self.assertIsNone(self.tool.TRACE.mark)
        self.assertEqual(self.painted(region)[1], items)
        self.hover(tool, (float(built.mapping.to_px(50.0, 0.0)[0]), y))
        self.click(tool, (60.0, 60.0))  # otra traza: sin cursor ni marca hasta volver al alzado
        self.assertIsNone(self.drawn.cursor())
        self.assertIsNone(self.tool.TRACE.mark)
        built, _items = self.painted(region)
        self.hover(tool, (float(built.mapping.to_px(20.0, 0.0)[0]), y))
        self.assertIsNotNone(self.drawn.cursor())
        self.assertEqual(tool.modal(self.context, press("ESC")), {"CANCELLED"})
        self.assertIsNone(self.drawn.cursor())
        self.assertIsNone(self.tool.TRACE.mark)
        self.assertEqual(self.project_print(), before)


    # --- (g) La última selección, en la sesión (T33) -------------------------------------------------------------------------------

    def test_g_the_last_choice_is_remembered_in_the_session(self) -> None:
        """UI-04 (T33): lo marcado al aceptar la lista se recuerda en la sesión (por proyecto y versión): al abrir la herramienta otra vez,
        marcadas las de entonces, no las propuestas."""
        self.addCleanup(self.tool.CHOSEN.clear)
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(
            modal_handler_add=lambda op: None, invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})
        tool = self.operator()
        self.assertEqual(tool.invoke(context, None), {"RUNNING_MODAL"})
        for row in tool.surfaces:
            row.use = row.label == NAMES[1]
        self.assertEqual(tool.execute(self.context), {"RUNNING_MODAL"})
        self.assertEqual(tool.modal(self.context, press("ESC")), {"CANCELLED"})
        again = self.operator()
        self.assertEqual(again.invoke(context, None), {"RUNNING_MODAL"})
        self.assertEqual([(row.label, row.use) for row in again.surfaces], [(NAMES[0], False), (NAMES[1], True)])


    # --- (h) Los botones del diálogo (T35) -----------------------------------------------------------------------------------------

    def test_h_the_dialog_buttons_are_geoblender_s_and_the_window_does_not_close_the_tool(self) -> None:
        """UI-34, UI-16 (T35; H1, hallazgo 3): los botones del diálogo de las superficies son los de Geoblender (``template_popup_confirm``):
        «Dibujar la traza» y «Cancelar», no el «Cancel» de Blender; el primero lanza **otra instancia** de la orden sin volver a abrir el
        diálogo (``EXEC_DEFAULT``) con lo marcado y el paso. Esa instancia empieza la herramienta; el ``cancel()`` de la ventana, que Blender
        llama después (``docs/trampas.md`` §5), no la cierra; el de la herramienta, sí. Con un vértice, la barra dice «1 vértice»."""
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})
        for language, confirm, cancel in (("es", "Dibujar la traza", "Cancelar"), ("en", "Draw the trace", "Cancel")):
            self.i18n.set_language(language)
            window = self.operator()
            self.assertEqual(window.invoke(context, None), {"RUNNING_MODAL"})
            for row in window.surfaces:
                row.use = row.label == NAMES[0]
            window.step_m = 3.0
            window.layout = footer_layout()
            self.tool.GEOBLENDER_OT_gis_draw_profile.draw(window, context)
            (footer,) = window.layout.of_kind("template_popup_confirm")
            with self.subTest(idioma=language):
                self.assertEqual((footer.target, footer.text, footer.options.get("cancel_text"), footer.operator_context),
                                 (DRAW_PROFILE, confirm, cancel, "EXEC_DEFAULT"))
                self.assertEqual([(row.name, row.use) for row in footer.properties.surfaces], [(row.name, row.use) for row in window.surfaces])
                self.assertEqual(footer.properties.step_m, 3.0)
        self.i18n.set_language("es")
        started = self.operator(step_m=3.0)
        started.surfaces = footer.properties.surfaces
        self.assertEqual(started.execute(self.context), {"RUNNING_MODAL"})
        window.cancel(self.context)  # Blender cierra la ventana después de lanzar la orden del botón
        self.assertTrue(self.tool.TRACE.active)
        self.assertIs(self.tool.running_tool(), started)
        self.click(started, (-50.0, 0.0))
        self.assertIn("1 vértice,", self.status[-1])
        self.click(started, (50.0, 10.0))
        self.assertEqual(self.drawn.shown().names, NAMES[:1])
        started.cancel(self.context)
        self.assertFalse(self.tool.TRACE.active)
        self.assertIsNone(self.drawn.shown())

    # --- (i) Ctrl+F10 a mitad de la herramienta (T35) -------------------------------------------------------------------------------

    def test_i_ctrl_f10_in_the_middle_returns_later_to_the_previous_layout(self) -> None:
        """RF-028-25, UI-16, UI-17 (T35; H1, hallazgo 3): Ctrl+F10 a mitad de la herramienta la cierra sin tocar la disposición (la ventana
        ya está en Blender) y deja apuntado que, al volver a Geoblender, la ventana va a la disposición de antes, como con Esc, no a «Diseño
        y perfil» (``bl.ui.switcher``: lo que ``toggle`` apuntó antes de avisar). Si la herramienta no cambió la disposición, no se toca."""
        window = SimpleNamespace(as_pointer=lambda: 48151, screen=SimpleNamespace(areas=()))
        self.addCleanup(self.switcher._SESSION.windows.pop, 48151, None)
        context = SimpleNamespace(**{**vars(self.context), "window": window})
        for previous, expected in (("Principal", "Principal"), (None, self.workspace.name)):
            with self.subTest(antes=previous), mock.patch.object(self.tool, "open_layout", return_value=(self.workspace.name, previous)):
                del self.restored[:]
                tool = self.operator()
                tool.invoke(SimpleNamespace(**{**vars(context), "window_manager": SimpleNamespace(
                    invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})}), None)
                for row in tool.surfaces:
                    row.use = True
                self.assertEqual(tool.execute(context), {"RUNNING_MODAL"})
                self.click(tool, (-50.0, 0.0), (50.0, 10.0))
                state = self.switcher.window_state(window)
                state.last_geoblender = self.workspace.name  # lo que apunta ``toggle`` antes de avisar
                for hook in self.switcher.blender_hooks():
                    hook()
                self.assertEqual(state.last_geoblender, expected)
                self.assertEqual(tool.modal(context, press("MOUSEMOVE")), {"CANCELLED"})
                self.assertEqual(self.restored, [])
                self.assertFalse(self.tool.TRACE.active)

    # --- (j) El área entre dos superficies del perfil abierto (T40) ----------------------------------------------------------------

    def area_operator(self, **values: Any) -> Any:
        cls = self.tool.GEOBLENDER_OT_gis_profile_area
        return operator_self(cls, report=lambda kind, text: self.reports.append((next(iter(kind)), text)), bl_idname=cls.bl_idname,
                             **{**_defaults(cls), **values})

    def area_drawn(self, op: Any, context: Any) -> FakeLayout:
        op.layout = FakeLayout()
        self.tool.GEOBLENDER_OT_gis_profile_area.draw(op, context)
        return op.layout

    def test_j_the_area_between_two_surfaces_of_the_open_profile(self) -> None:
        """RF-028-14, UI-07, UI-13, UI-18, UI-28 (T40; sale de la verificación única): «Área entre dos superficies del perfil…» está en gris
        con su motivo sin un perfil abierto y con un perfil de una sola superficie (y ``A`` en la herramienta lo dice en la barra sin abrir
        nada). Con dos, ``A`` abre su ventana: la primera y la segunda superficie, de listas, y el área de la segunda por encima y por debajo
        de la primera, **bit a bit** la de ``gis.profiles.area_between`` (CALCULADO), en m² con dos decimales y coma (``core.magnitudes``);
        cambiar el orden da la del orden nuevo y la misma superficie dos veces lo dice en rojo. Con el hueco de la segunda, dice que esos
        tramos no cuentan. Ninguna etiqueta se corta a 1,0, 1,25 y 1,5556 en español ni en inglés, y la ventana cabe; su botón es
        «Cerrar». Nada se escribe en el proyecto."""
        magnitudes, profiles = _module("core.magnitudes"), _module("gis.profiles")
        labels, dh = _module("bl.ui.labels"), importlib.import_module("tests.support.dialog_height")
        opened: list[Any] = []
        patcher = mock.patch.object(self.tool, "open_area_dialog", side_effect=lambda context: opened.append(context))
        patcher.start()
        self.addCleanup(patcher.stop)
        before = self.project_print()
        no_profile = self.tool.area_unavailable()
        self.assertTrue(no_profile and "perfil" in no_profile, no_profile)
        self.assertFalse(bpy.ops.geoblender.gis_profile_area.poll())

        tool = self.operator()  # una sola superficie
        tool.invoke(SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(
            modal_handler_add=lambda op: None, invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})}), None)
        for row in tool.surfaces:
            row.use = row.label == NAMES[0]
        self.assertEqual(tool.execute(self.context), {"RUNNING_MODAL"})
        self.click(tool, (-60.0, 0.0), (60.0, 10.0))
        single = self.tool.area_unavailable()
        self.assertTrue(single and "una sola superficie" in single, single)
        self.assertFalse(bpy.ops.geoblender.gis_profile_area.poll())
        self.assertNotIn("A: área", self.status[-1])
        self.assertEqual(tool.modal(self.context, press("A")), {"RUNNING_MODAL"})
        self.assertEqual(opened, [])
        self.assertIn(single, self.status[-1])
        tool.modal(self.context, press("ESC"))

        tool = self.start()  # las dos
        self.click(tool, (-60.0, 0.0), (60.0, 10.0))
        self.assertIsNone(self.tool.area_unavailable())
        self.assertTrue(bpy.ops.geoblender.gis_profile_area.poll())
        self.assertIn("A: área entre superficies", self.status[-1])
        self.assertEqual(tool.modal(self.context, press("A")), {"RUNNING_MODAL"})
        self.assertEqual(len(opened), 1)
        profile = tool._profile
        names = profile.names
        context = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})
        op = self.area_operator()
        self.assertEqual(op.invoke(context, None), {"RUNNING_MODAL"})
        self.assertEqual((op.first_surface, op.second_surface), ("0", "1"))
        for first, second in ((0, 1), (1, 0)):
            expected = profiles.area_between(profile, first, second)
            with self.subTest(primera=first, segunda=second):
                op.first_surface, op.second_surface = str(first), str(second)
                result = self.tool.area_result(first, second)
                self.assertEqual((result.above_m2, result.below_m2), expected)  # bit a bit
                texts = " ".join(self.area_drawn(op, context).texts())
                self.assertIn(f"«{names[second]}» por encima de «{names[first]}»: {magnitudes.format('area', expected[0])} [CAL]", texts)
                self.assertIn(f"«{names[second]}» por debajo de «{names[first]}»: {magnitudes.format('area', expected[1])} [CAL]", texts)
                self.assertIn("no se escribe nada en el proyecto", texts)
                self.assertIn("sin dato", texts)  # el hueco de la segunda superficie
        op.first_surface = op.second_surface = "0"
        layout = self.area_drawn(op, context)
        self.assertTrue([item for item in layout.items if item.kind == "label" and item.alert], layout.texts())
        self.assertNotIn("por encima de", " ".join(layout.texts()))
        op.first_surface, op.second_surface = "0", "1"
        (footer,) = self.area_drawn(op, context).of_kind("template_popup_confirm")
        self.assertEqual((footer.target, footer.options.get("cancel_text")), ("", "Cerrar"))
        self.assertEqual(op.execute(self.context), {"FINISHED"}, self.reports)
        expected = profiles.area_between(profile, 0, 1)
        self.assertEqual(self.reports[-1][0], "INFO")
        self.assertIn(magnitudes.format("area", expected[1]), self.reports[-1][1])

        width = labels.dialog_width(self.tool.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for scale in dh.SCALES:
                with mock.patch.object(labels.compat, "ui_scale", return_value=scale):
                    layout = self.area_drawn(op, context)
                with self.subTest(idioma=language, escala=scale):
                    self.assertTrue(dh.fit(dh.height(layout), self.tool.DIALOG_WIDTH, scale).fits, dh.height(layout))
                    for item in layout.items:
                        if item.kind == "label" and item.text:
                            self.assertLessEqual(labels.label_px(item.text, icon=item.icon != "NONE", scale=scale), width, item.text)
                    self.assertFalse([text for text in layout.texts() if text.startswith(INTERNAL)])
            tool.modal(self.context, press("V"))  # la barra de estado con todas sus teclas, la más larga: cabe en 1920 px (UI-28)
            for scale in dh.SCALES:
                with self.subTest(idioma=language, escala=scale, barra=self.status[-1]):
                    self.assertLessEqual(labels.label_px(self.status[-1], scale=scale) * scale, STATUS_BAR_PX)
        self.i18n.set_language("es")
        tool.modal(self.context, press("ESC"))
        self.assertEqual(self.project_print(), before)


    def test_k_the_wheel_moves_the_elevation_up_and_down(self) -> None:
        """RF-028-09, UI-02, UI-05 (T42, hallazgo 2 del H3): con el perfil a ×10 en un alzado bajo (no cabe en alto), Mayús+rueda y
        Ctrl+rueda con el ratón sobre el alzado lo desplazan en vertical (hacia arriba, cotas más altas) y no pasan a Blender; fuera del
        alzado, la rueda sola o con Ctrl y Mayús a la vez (girar la vista en Blender) pasan. La barra de estado con «ajustada» cabe en
        1920 px a las tres escalas en los dos idiomas. Nada se escribe en el proyecto."""
        labels, dh = _module("bl.ui.labels"), importlib.import_module("tests.support.dialog_height")
        before = self.project_print()
        tool = self.start()
        self.click(tool, (-70.0, -60.0), (40.0, -60.0), (40.0, 50.0))
        for _ in range(3):
            tool.modal(self.context, press("V"))
        self.assertEqual(self.drawn._STATE.exaggeration, 10.0)
        region = SimpleNamespace(type="WINDOW", x=0, y=0, width=1200, height=200)
        self.area.regions = (region,)
        first, _items = self.painted(region)
        self.assertIsNotNone(first.scroll)

        def wheel(kind: str, *, outside: bool = False, **keys: bool) -> set[str]:
            event = SimpleNamespace(type=kind, value="PRESS", mouse_x=5000 if outside else 10, mouse_y=10, at=None, **keys)
            return tool.modal(self.context, event)

        self.assertEqual(wheel("WHEELUPMOUSE", ctrl=True), {"RUNNING_MODAL"})
        up, _items = self.painted(region)
        self.assertGreater(up.mapping.zc, first.mapping.zc)
        self.assertEqual(wheel("WHEELDOWNMOUSE", shift=True), {"RUNNING_MODAL"})
        self.assertEqual(wheel("WHEELDOWNMOUSE", shift=True), {"RUNNING_MODAL"})
        down, _items = self.painted(region)
        self.assertLess(down.mapping.zc, first.mapping.zc)
        for kind, keys, outside in (("WHEELUPMOUSE", {"ctrl": True}, True), ("WHEELUPMOUSE", {}, False),
                                    ("WHEELUPMOUSE", {"ctrl": True, "shift": True}, False), ("WHEELUPMOUSE", {"ctrl": True, "alt": True}, False)):
            with self.subTest(rueda=kind, teclas=keys, fuera=outside):
                self.assertEqual(wheel(kind, outside=outside, **keys), {"PASS_THROUGH"})
                self.assertEqual(self.painted(region)[0].mapping.zc, down.mapping.zc)
        self.assertEqual(self.drawn._STATE.exaggeration, 10.0)
        tool.modal(self.context, press("V"))
        self.assertIsNone(self.drawn._STATE.exaggeration)  # «ajustada»
        fitted, _items = self.painted(region)
        self.assertIsNone(fitted.scroll)
        self.assertEqual(wheel("WHEELUPMOUSE", ctrl=True), {"RUNNING_MODAL"})  # sobre el alzado, aunque quepa: no va a la vista oculta
        self.assertEqual(self.painted(region)[0].mapping.zc, fitted.mapping.zc)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            tool._status(self.context)
            for scale in dh.SCALES:
                with self.subTest(idioma=language, escala=scale, barra=self.status[-1]):
                    self.assertIn("(ajustada)" if language == "es" else "(fitted)", self.status[-1])
                    self.assertLessEqual(labels.label_px(self.status[-1], scale=scale) * scale, STATUS_BAR_PX)
        self.i18n.set_language("es")
        tool.modal(self.context, press("ESC"))
        self.assertEqual(self.project_print(), before)

    # --- (l) El alto del alzado crece con la escala (T43) ------------------------------------------------------------------------------

    def test_l_the_elevation_area_grows_with_the_scale(self) -> None:
        """UI-28 (T43, hallazgo 3 del H3): al encontrar el área del alzado, si mide menos que ``bl.draw.profile.area_height`` (un alto mínimo
        por la escala, sin pasar de la mitad de la columna), se sube el borde con la planta de encima (``screen.area_move``, sustituida: en
        ``blender -b`` no hay ventana) lo que falta, por un punto de ese borde; a 1,0 no se toca. Blender solo acepta mover un borde con el
        ratón fuera de toda región: si no lo deja, se vuelve a intentar en el siguiente evento, una vez hecho no se repite y si el borde no
        se encuentra no se insiste. Sin la planta justo encima (otra disposición del usuario), nada."""
        tool, draw = self.tool, self.drawn
        for scale in (1.0, 1.25, 1.5556):
            column = int(1001 - 47 * scale)
            elevation_h = int(0.35 * column)
            elevation = SimpleNamespace(type="VIEW_3D", x=300, y=int(21 * scale), width=1400, height=elevation_h)
            plan = SimpleNamespace(type="VIEW_3D", x=300, y=elevation.y + elevation_h + 2, width=1400, height=column - elevation_h - 2)
            others = (SimpleNamespace(type="OUTLINER", x=1702, y=elevation.y, width=218, height=column),)
            context = SimpleNamespace(window=SimpleNamespace(screen=SimpleNamespace(areas=(plan, elevation, *others))),
                                      preferences=SimpleNamespace(system=SimpleNamespace(ui_scale=scale)))
            moves: list[tuple[Any, ...]] = []

            def move(_context: Any, _window: Any, area: Any, x: int, y: int, delta: int, *, moves: list[tuple[Any, ...]] = moves) -> str:
                moves.append((area, x, y, delta))
                return "FINISHED"

            with self.subTest(escala=scale), mock.patch.object(tool, "_move_edge", side_effect=move):
                self.assertTrue(tool.fit_elevation_area(context, elevation))
                wanted = draw.area_height(elevation_h, plan.height + elevation_h + 2, scale)
                if scale == 1.0:
                    self.assertEqual(moves, [])
                else:
                    self.assertEqual(len(moves), 1)
                    area, x, y, delta = moves[0]
                    self.assertIs(area, elevation)
                    self.assertEqual(delta, wanted - elevation_h)
                    self.assertGreater(delta, 0)
                    self.assertTrue(elevation.x <= x < elevation.x + elevation.width)
                    self.assertTrue(elevation.y + elevation_h - 1 <= y <= plan.y)
                lone = SimpleNamespace(window=SimpleNamespace(screen=SimpleNamespace(areas=(elevation, *others))), preferences=context.preferences)
                self.assertTrue(tool.fit_elevation_area(lone, elevation))  # sin la planta encima: nada
                self.assertEqual(len(moves), 0 if scale == 1.0 else 1)
        for answer, expected in (("POLL", False), ("CANCELLED", True)):
            with self.subTest(respuesta=answer), mock.patch.object(tool, "_move_edge", return_value=answer):
                self.assertEqual(tool.fit_elevation_area(context, elevation), expected)
        self.assertTrue(tool.fit_elevation_area(SimpleNamespace(window=None), elevation))
        # En la herramienta: se intenta al encontrar el área y en cada evento hasta que se hace.
        answers = iter((False, False, True))
        with mock.patch.object(tool, "fit_elevation_area", side_effect=lambda *_args: next(answers)) as fit:
            running = self.start()
            self.assertEqual(fit.call_count, 1)
            for _ in range(4):
                running.modal(self.context, press("MOUSEMOVE", value="NOTHING"))
            self.assertEqual(fit.call_count, 3)
            running.modal(self.context, press("ESC"))

    # --- (m) De un perfil a otro de la serie (T47) ----------------------------------------------------------------------------------

    def opener(self, name: str) -> Any:
        cls = self.tool.GEOBLENDER_OT_gis_open_profile
        return operator_self(cls, report=lambda kind, text: self.reports.append((next(iter(kind)), text)), bl_idname=cls.bl_idname,
                             **{**_defaults(cls), "profile_name": name, "version_uid": "", "section": 0})

    def test_m_page_keys_step_through_the_profiles_of_a_series(self) -> None:
        """UI-05, UI-11, UI-32 (T47, hallazgo 9 del H3): con el primer perfil de una serie de 12 en el alzado, la barra de estado dice
        «RePág/AvPág: perfil anterior/siguiente» y el rótulo, su PK y «1 de 12»; AvPág abre el 2.º y RePág vuelve al 1.º, con la exageración
        elegida y la cota a la que se desplazó el alzado (T42). En el primero, RePág, y en el último, AvPág, no hacen nada y la barra lo dice
        hasta la siguiente tecla (UI-11); la barra más larga cabe en 1920 px a 1,0, 1,25 y 1,5556 en español y en inglés, también obsoleta
        con la causa más larga (seis superficies de nombre largo): acortada con «…», sin lo que la rehace (va con la causa entera en el rótulo
        del alzado) y terminando en «Esc: cerrar» (UI-28). Con Ctrl (cambiar de
        espacio de trabajo en Blender), Mayús o Alt (las secciones de Geoblender), en un perfil suelto y en la herramienta, RePág y AvPág
        pasan a Blender. «Crear la serie» abre su primer perfil **con dato**, no uno «Sin dato» a la entrada del eje; si ninguno tiene,
        el primero, con su aviso. Ninguna tecla escribe en el proyecto."""
        store, labels, dh = _module("gis.profile_store"), _module("bl.ui.labels"), importlib.import_module("tests.support.dialog_height")
        axis = np.asarray(AXIS, dtype=np.float64) + np.asarray(CENTER)
        store.save_series(self.project, "Serie de doce", [store.SurfaceInput(name, name) for name in self.surfaces], step_m=STEP_M,
                          start_m=0.0, spacing_m=12.0, left_m=5.0, right_m=5.0, axis=axis)
        stored = store.read_profile(self.project, "Serie de doce")
        self.assertEqual(len(stored.sections), 12)
        before = self.project_print()

        opener = self.opener("Serie de doce")
        self.assertEqual(opener.execute(self.context), {"RUNNING_MODAL"}, self.reports)
        self.assertIn("RePág/AvPág: perfil anterior/siguiente", self.status[-1])
        self.assertIn("1 de 12", self.status[-1])
        self.assertIn("P-0+000", self.drawn._STATE.note)
        self.assertIn("1 de 12", self.drawn._STATE.note)
        for _ in range(2):
            opener.modal(self.context, press("V"))
        self.assertEqual(self.drawn._STATE.exaggeration, 5.0)
        self.drawn._STATE.centre = 401.5  # la cota a la que se desplazó con la rueda (T42)

        self.assertEqual(opener.modal(self.context, press("PAGE_DOWN")), {"RUNNING_MODAL"})
        self.assertEqual(self.drawn.shown().z.tobytes(), stored.sections[1].profile.z.tobytes())
        self.assertIn("P-0+012", self.drawn._STATE.note)
        self.assertIn("2 de 12", self.drawn._STATE.note)
        self.assertIn("2 de 12", self.status[-1])
        self.assertEqual((self.drawn._STATE.exaggeration, self.drawn._STATE.centre), (5.0, 401.5))
        self.assertEqual(opener.modal(self.context, press("PAGE_UP")), {"RUNNING_MODAL"})
        self.assertEqual(self.drawn.shown().z.tobytes(), stored.sections[0].profile.z.tobytes())
        self.assertIn("1 de 12", self.drawn._STATE.note)

        self.assertEqual(opener.modal(self.context, press("PAGE_UP")), {"RUNNING_MODAL"})  # el primero: nada, y la barra lo dice
        self.assertEqual(self.drawn.shown().z.tobytes(), stored.sections[0].profile.z.tobytes())
        first_notice = "P-0+000 es el primer perfil de la serie"
        self.assertIn(first_notice, self.status[-1])
        self.assertEqual(opener.modal(self.context, press("N")), {"PASS_THROUGH"})  # la siguiente tecla lo quita (UI-11)
        self.assertNotIn(first_notice, self.status[-1])
        for _ in range(11):
            opener.modal(self.context, press("PAGE_DOWN"))
        self.assertEqual(self.drawn.shown().z.tobytes(), stored.sections[11].profile.z.tobytes())
        self.assertIn("12 de 12", self.status[-1])
        self.assertEqual(opener.modal(self.context, press("PAGE_DOWN")), {"RUNNING_MODAL"})  # el último: nada
        self.assertEqual(self.drawn.shown().z.tobytes(), stored.sections[11].profile.z.tobytes())
        self.assertIn(f"{stored.sections[11].name} es el último perfil de la serie", self.status[-1])
        for keys in ({"ctrl": True}, {"shift": True}, {"alt": True}, {"shift": True, "alt": True}):
            event = SimpleNamespace(type="PAGE_UP", value="PRESS", mouse_x=0, mouse_y=0, at=None, **keys)
            with self.subTest(teclas=keys):
                self.assertEqual(opener.modal(self.context, event), {"PASS_THROUGH"})
                self.assertEqual(self.drawn.shown().z.tobytes(), stored.sections[11].profile.z.tobytes())
        opener.modal(self.context, press("ESC"))
        for language in ("es", "en"):  # la barra más larga: el aviso del extremo, el perfil, «ajustada», el área y las teclas de la serie
            self.i18n.set_language(language)
            last = self.opener("Serie de doce")
            last.section = stored.sections[11].index
            self.assertEqual(last.execute(self.context), {"RUNNING_MODAL"}, self.reports)
            for _ in range(4):
                last.modal(self.context, press("V"))
            last.modal(self.context, press("PAGE_DOWN"))
            for scale in dh.SCALES:
                with self.subTest(idioma=language, escala=scale, barra=self.status[-1]):
                    self.assertIn("PgUp/PgDn: previous/next profile" if language == "en" else "RePág/AvPág: perfil anterior/siguiente", self.status[-1])
                    self.assertIn("is the last profile" if language == "en" else "es el último perfil", self.status[-1])
                    self.assertLessEqual(labels.label_px(self.status[-1], scale=scale) * scale, STATUS_BAR_PX)
            # Obsoleto (T47, la regresión): la causa más larga que se puede construir —seis superficies de nombre largo— y el aviso del extremo.
            names = ", ".join(f"«Superficie final restaurada de la fase {index} con los rellenos del frente norte»" for index in range(1, 7))
            cause = f"Obsoleto: cambió {names}" if language == "es" else f"Stale: {names} changed"
            redo = self.tool._recompute_path()
            last.view_saved(self.context, stored, cause, stored.sections[11].index)
            for scale in dh.SCALES:
                with mock.patch.object(labels.compat, "ui_scale", return_value=scale):
                    last.modal(self.context, press("PAGE_DOWN"))
                bar = self.status[-1]
                with self.subTest(idioma=language, escala=scale, barra=bar, obsoleto=True):
                    self.assertLessEqual(labels.label_px(bar, scale=scale) * scale, STATUS_BAR_PX)
                    self.assertTrue(bar.endswith("Esc: close" if language == "en" else "Esc: cerrar"), bar)
                    self.assertIn("Stale" if language == "en" else "Obsoleto", bar)
                    self.assertIn("…", bar)
                    self.assertNotIn(redo, bar)
                    self.assertIn("is the last profile" if language == "en" else "es el último perfil", bar)
            note = self.drawn._STATE.note  # la causa entera y lo que la rehace, en el rótulo del alzado
            self.assertIn(cause, note)
            self.assertIn(redo, note)
            last.modal(self.context, press("ESC"))
        self.i18n.set_language("es")
        self.assertEqual(self.project_print(), before)  # pasar de un perfil a otro no escribe nada

        store.save_profile(self.project, "Perfil suelto", [store.SurfaceInput(self.surfaces[0], self.surfaces[0])], step_m=STEP_M,
                           trace=axis[:2])
        loose = self.opener("Perfil suelto")
        self.assertEqual(loose.execute(self.context), {"RUNNING_MODAL"}, self.reports)
        self.assertNotIn("RePág", self.status[-1])
        self.assertNotIn(" de 1", self.drawn._STATE.note)
        shown = self.drawn.shown()
        self.assertEqual(loose.modal(self.context, press("PAGE_DOWN")), {"PASS_THROUGH"})
        self.assertIs(self.drawn.shown(), shown)
        loose.modal(self.context, press("ESC"))
        tool = self.start()
        self.click(tool, (-60.0, 0.0), (60.0, 10.0))
        self.assertEqual(tool.modal(self.context, press("PAGE_DOWN")), {"PASS_THROUGH"})
        self.assertNotIn("RePág", self.status[-1])
        tool.modal(self.context, press("ESC"))

        # «Crear la serie»: la de «Techo perfil» desde el PK 100, cuyo primer perfil cae en su hueco, abre el segundo, el primero con dato.
        series_cls = self.tool.GEOBLENDER_OT_gis_create_profile_series
        series = operator_self(series_cls, report=lambda kind, text: self.reports.append((next(iter(kind)), text)), bl_idname=series_cls.bl_idname,
                               **_defaults(series_cls))
        series.surfaces = FakeRows()
        dialog = SimpleNamespace(**{**vars(self.context), "window_manager": SimpleNamespace(
            modal_handler_add=lambda op: None, invoke_props_dialog=lambda op, **options: {"RUNNING_MODAL"})})
        self.assertEqual(series.invoke(dialog, None), {"RUNNING_MODAL"}, self.reports)
        for row in series.surfaces:
            row.use = row.label == NAMES[1]
        items = series_cls.__annotations__["axis_line"].keywords["items"](series, dialog)
        series.axis_line = next(identifier for identifier, label, _about in items if label == "Eje norte")
        series.series_name, series.start_m, series.spacing_m, series.left_m, series.right_m = "Serie del hueco", "100", "20", "1", "1"
        window = object()
        with mock.patch.object(self.tool, "_invoke_later") as later:
            self.assertEqual(series.execute(SimpleNamespace(**{**vars(self.context), "window": window})), {"FINISHED"}, self.reports)
        created = store.read_profile(self.project, "Serie del hueco")
        self.assertGreaterEqual(len(created.sections), 2)
        self.assertFalse(np.isfinite(np.asarray(created.sections[0].profile.z)).any())  # «Sin dato»
        self.assertTrue(np.isfinite(np.asarray(created.sections[1].profile.z)).any())
        later.assert_called_once_with(self.tool.OPEN_PROFILE, window, profile_name="Serie del hueco", version_uid="",
                                      section=created.sections[1].index)
        # Si ninguno tiene dato, el primero, con su aviso.
        empty = SimpleNamespace(z=np.full((1, 3), np.nan))
        blank = SimpleNamespace(name="Serie vacía", sections=tuple(SimpleNamespace(index=index, name=f"P-0+0{index}0", profile=empty)
                                                                for index in range(3)))
        self.assertEqual(self.tool.opened_section(blank), (0, "Ninguno de los 3 perfiles de la serie «Serie vacía» tiene cotas: se abre el "
                                                              "primero, P-0+000"))
        self.assertEqual(self.tool.opened_section(created), (created.sections[1].index, ""))


if __name__ == "__main__":
    unittest.main()
