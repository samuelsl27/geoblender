# SPDX-License-Identifier: GPL-3.0-or-later
"""La serie, la exportación y «Abrir perfil…» en la interfaz, y Topografía ▸ Perfiles entregado (spec 028, T12; HU-028-2; RF-028-07,
RF-028-08, RF-028-12, RF-028-23; plan 028 §5.3 y §5.5; UI-01, UI-02, UI-04, UI-13, UI-19, UI-21, UI-24, UI-28).

Un proyecto propio (200 × 200 m en celdas de 2 m) con una superficie del proyecto, ``gis_dtm_suelo``, la versión V01 con otra suya,
``des_srf_diseno``, una de nombre largo y la máscara de las restricciones de la 012 (``gis_msk``, que no es una superficie de cotas), y una
capa de líneas, ``gis_fea_ejes_serie``, con un eje recto de 160 m y otro en codo; todo inventado. En
``blender -b`` se sustituyen solo la disposición «Diseño y perfil» y su segunda área (como en ``test_gis_profile_store_ui.py``); lo demás
es de verdad (las órdenes, el almacén de ``gis.profile_store``, la procedencia y el proyecto).

- RF-028-23 (a): la entrada R-31 está **entregada**; «Perfil de superficies», «Abrir perfil…», «Serie de perfiles…» y «Exportar
  perfiles…» son clases reales de R-31 con el rótulo y la descripción del catálogo, y Topografía ▸ Perfiles las dibuja en su orden,
  activas y sin «Disponible en …»; «Exportar perfiles…» también en Exportar ▸ Terreno y SIG.
- RF-028-07, RF-028-08, UI-01, UI-02, UI-04, UI-24 (b): el diálogo de la serie ofrece el eje (capa y línea), las superficies y los
  números, con lo avanzado plegado; **antes de crear** dice cuántos perfiles saldrán y avisa de los cruces con sus PK.
- RF-028-07 (c): «Crear la serie» la guarda en el proyecto, desde el eje de la capa (una entrada más), con un transversal cada paso y el
  longitudinal; con una superficie de V01, en V01.
- RF-028-08 (d): el paso mayor que el eje y los semianchos nulos se rechazan con su valor, sin escribir nada; los cruces se avisan y no se
  recorta ninguno.
- RF-028-12, UI-13 (e): «Exportar perfiles…» lista lo guardado y escribe el CSV de la T07 en ``exports/`` sin cambiar el proyecto; no
  sustituye un fichero sin confirmarlo; el DXF sale en gris con «Disponible con la spec 023» y, pedido desde un guion, se rechaza.
- RF-028-09 (f): «Abrir perfil…» lista los perfiles guardados del proyecto y de la versión activa y **cada perfil de una serie** por su
  PK, y abre el elegido en el alzado.
- RF-028-23, UI-13 (g): con el proyecto en solo lectura o la versión superada, «Serie de perfiles…» está en gris con su causa;
  exportar y abrir siguen activas; sin proyecto, todas dicen por qué.
- UI-01, UI-28 (h): los tres diálogos caben a 1,0, 1,25 y 1,5556 y ninguna etiqueta ni casilla se corta (tampoco el nombre largo de una
  superficie de la serie), en español y en inglés; los textos nuevos están traducidos.
- UI-34 (k; T35): los botones de la serie, la exportación, «Abrir perfil…» y la confirmación de sustituir el fichero son los de
  Geoblender («Cancelar», no el «Cancel» de Blender) y el de aceptar lanza la orden con lo escrito.
- UI-15, UI-20, UI-24 (l; T35): crear una serie con el nombre de una guardada pide sustituirla, diciendo qué se pierde, con la casilla
  aparte y sin marcar; sin ella, «Crear la serie» en gris y, desde un guion, rechazada sin escribir; al crearla, su primer perfil se abre en
  el alzado.
- UI-34 (m; T35): los recuentos en singular y en plural («1 par de transversales se corta», «Serie de 1 perfil»).
- UI-03, UI-21 (n; T44, hallazgo 8 del H3): el diálogo propone el primer nombre libre donde se guardará la serie: con «Serie 1»
  guardada en V01, «Serie 2» y sin el aviso de sustituir; sin versión activa (se guarda en el proyecto), «Serie 1»; en inglés, «Series 2».
  Con una capa de líneas, la orden está activa (sin ella, en gris: ``test_gis_profile_store_ui.py``, h).
- RF-028-02, UI-04, UI-06/08 (i; T33): la lista de la serie da el nombre para una persona de cada superficie (nunca la clave interna), sin
  la máscara; con V01 activa, marcadas de partida las de V01 y el terreno (el único MDT del proyecto).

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
from tests.support import blender_ext, profile_csv
from tests.support import dialog_height as dh
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import FakeLayout, Item, draw, operator_self
from tests.support.trees import remove_tree

CENTER = (523000.0, 4387000.0)
HALF_M, STEP_M = 100.0, 2.0
SURFACE_OP = "core.test_profile_menus"
VERSION_OP = "core.test_profile_menus_version"
LAYERS_OP = "gis.test_profile_menus_layers"
GROUND, DESIGN = "gis_dtm_suelo", "des_srf_diseno"
LONG = "des_srf_superficie_final_restaurada_de_la_ampliacion_norte_con_los_rellenos_de_la_segunda_fase"
MASK = "gis_msk"
LABELS = {GROUND: "Suelo", DESIGN: "Diseno", LONG: "Superficie final restaurada de la ampliacion norte con los rellenos de la segunda fase"}
"""El nombre para una persona de cada superficie (el legible de su dato; T33)."""
INTERNAL = ("gis_", "des_", "res_")
AXES = "gis_fea_ejes_serie"
STRAIGHT = ((-80.0, -20.0), (80.0, -20.0))
"""El eje recto: 160 m hacia el este."""
ELBOW = ((-60.0, -60.0), (0.0, -60.0), (0.0, 40.0))
"""El eje en codo: con transversales de 30 m cada 10 m, los de los PK 50 y 70 se cortan junto al codo."""
TOPOGRAPHY = "GEOBLENDER_MT_ui_topography"
DRAW, OPEN, SERIES, EXPORT = ("geoblender.gis_draw_profile", "geoblender.gis_open_saved_profile",
                              "geoblender.gis_create_profile_series", "geoblender.gis_export_profiles")
AREA = "geoblender.gis_profile_area"
"""«Área entre dos superficies del perfil…» (T40): en gris con su motivo sin un perfil en el alzado."""
MENU_ORDERS = (DRAW, OPEN, AREA, SERIES, EXPORT)
LABELS_ES = {DRAW: "Perfil de superficies", OPEN: "Abrir perfil…", AREA: "Área entre dos superficies del perfil…", SERIES: "Serie de perfiles…",
             EXPORT: "Exportar perfiles…"}
READ_ONLY = "Proyecto en solo lectura: prueba"
NOT_EDITABLE = "V01 está en estado SUPERADO: cree una versión nueva a partir de ella"
SCALES = dh.SCALES


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def ground(x: Any, y: Any) -> Any:
    return 410.0 + 0.12 * (np.asarray(x) - CENTER[0]) - 0.05 * (np.asarray(y) - CENTER[1])


def design(x: Any, y: Any) -> Any:
    return 395.0 + 0.02 * (np.asarray(x) - CENTER[0]) + 0.03 * (np.asarray(y) - CENTER[1])


class FakeRows(list):
    def add(self) -> SimpleNamespace:
        row = SimpleNamespace(name="", label="", detail="", use=False)
        self.append(row)
        return row

    def clear(self) -> None:
        del self[:]


class ProfileMenusTest(unittest.TestCase):
    """La extensión habilitada y un proyecto con V01 y una capa de ejes para toda la clase."""

    origin: ClassVar[np.ndarray]

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-p12-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        cls.ps = _module("bl.scene.project_session")
        cls.session = _module("bl.ops.core_provenance")
        cls.tool = _module("bl.ops.gis_profile")
        cls.drawn = _module("bl.draw.profile")
        cls.store = _module("gis.profile_store")
        cls.commands = _module("bl.ui.commands")
        cls.labels = _module("bl.ui.labels")
        cls.i18n = _module("core.i18n")
        cls.scene_versions = _module("bl.scene.versions")
        contract = _module("core.provenance.contract")
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(CENTER[0] - HALF_M, CENTER[1] - HALF_M, CENTER[0] + HALF_M,
                                                                          CENTER[1] + HALF_M), grid_step_m=STEP_M))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.root = Path(cls.project.root)
        for op_type, scope, module in ((SURFACE_OP, "project", "core"), (VERSION_OP, "version", "core"), (LAYERS_OP, "project", "gis")):
            contract.register_operation(contract.OperationDef(op_type, "1.0", module, "Data of the tests", False, scope=scope))
            cls.addClassCleanup(contract.unregister_operation, op_type)
        with cls.project.write_transaction() as conn:
            cls.v1, _revision = _module("core.versions.store").create_version(conn, cls.project, feature="perfiles", title="Perfiles",
                                                                             reason="Prueba de la 028")
        cls.project.refresh_header()
        grid = _module("gis.grid").project_grid(cls.project.record.window, STEP_M)
        x, y = grid.centers()
        cls.write_surface(GROUND, ground(x, y))
        cls.write_surface(DESIGN, design(x, y), version=cls.v1)
        cls.write_surface(LONG, design(x, y) - 1.0, version=cls.v1)
        cls.write_surface(MASK, np.ones_like(x), version=cls.v1)
        cls.write_axes()
        cls.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)

    @classmethod
    def attach(cls, project: Any) -> None:
        cls.project = project
        cls.ps.attach(project)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break

    @classmethod
    def write_surface(cls, name: str, values: np.ndarray, *, version: Any = None) -> None:
        gis_store, datasets = _module("gis.store"), _module("core.datasets.model")
        grid = _module("gis.grid").project_grid(cls.project.record.window, STEP_M)
        crs, vertical = gis_store.project_references(cls.project)
        locator = f"rasters/{name}.tif"
        if version is not None:
            locator = _module("core.versions.model").version_locator(locator, version.code)
        _module("gis.geotiff.writer").write_geotiff(_module("gis.raster").Raster(grid, values, crs, vertical),
                                                    Path(cls.project.root, *locator.split("/")), profile="project")
        spec = datasets.DatasetSpec(name, name.partition("_")[0], "raster", datasets.Store.RASTERS, locator,
                                    reader=_module("gis.content").GEOTIFF.id, role="surface", crs_epsg=crs.epsg)
        handle = _module("core.provenance.operations").begin_operation(
            cls.project, SURFACE_OP if version is None else VERSION_OP, settings={"name": name}, executor="blender",
            version=None if version is None else version.uid)
        with cls.project.write_transaction() as conn:
            handle.complete(conn, outputs=[spec])

    @classmethod
    def write_axes(cls) -> None:
        """La capa ``gis_fea_ejes_serie`` con dos líneas, «Eje recto» (fid 1) y «Eje en codo» (fid 2), como la deja la 006."""
        vector, datasets, builtin = _module("gis.vector"), _module("core.datasets"), _module("core.content.builtin")
        srs = int(cls.project.record.crs_epsg)
        columns = (vector.FieldColumn("nombre", "nombre", "TEXT"),)
        lines = [np.asarray(axis, dtype=np.float64) + np.asarray(CENTER) for axis in (STRAIGHT, ELBOW)]
        layer = vector.FeatureLayer("line", (1, 2), tuple(((line,),) for line in lines), columns, {"nombre": ("Eje recto", "Eje en codo")})
        rows = _module("gis.store").feature_rows(layer, srs)
        handle = _module("core.provenance.operations").begin_operation(cls.project, LAYERS_OP, settings={"name": AXES}, executor="blender")
        with cls.project.write_transaction() as conn:
            conn.execute(f'CREATE TABLE "{AXES}" (fid INTEGER PRIMARY KEY NOT NULL, geom {layer.geometry_type}, "nombre" TEXT)')
            conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'features', ?, '', ?)",
                         (AXES, AXES, srs))
            conn.execute("INSERT INTO gpkg_geometry_columns (table_name, column_name, geometry_type_name, srs_id, z, m) VALUES (?, 'geom', ?, ?, 0, 0)",
                         (AXES, layer.geometry_type, srs))
            conn.executemany(f'INSERT INTO "{AXES}" VALUES (?, ?, ?)', rows)
            handle.complete(conn, outputs=(datasets.DatasetSpec(AXES, "gis", "vector", datasets.Store.GPKG, AXES, reader=builtin.GPKG_LAYER.id,
                                                                role="features", crs_epsg=srs, input_uid=None, immutable=False),),
                            message="Capa de ejes de prueba")

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.status: list[Any] = []
        self.workspace = SimpleNamespace(name="Geoblender · Diseño y perfil", status_text_set=self.status.append)
        self.dialogs: list[dict[str, Any]] = []
        self.context = SimpleNamespace(scene=bpy.context.scene, evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get, workspace=self.workspace,
                                       window=None, window_manager=SimpleNamespace(
                                           modal_handler_add=lambda op: None,
                                           invoke_props_dialog=lambda op, **options: self.dialogs.append(options) or {"RUNNING_MODAL"}))
        self.area = SimpleNamespace(as_pointer=lambda: 90912, tag_redraw=lambda: None, type="VIEW_3D", regions=())
        for patcher in (mock.patch.object(self.tool, "open_layout", return_value=(self.workspace.name, "Principal")),
                        mock.patch.object(self.tool, "elevation_area", return_value=self.area),
                        mock.patch.object(self.tool, "restore_layout")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.tool.close_all)
        self.addCleanup(self.tool.CHOSEN.clear)
        self.addCleanup(lambda: self.scene_versions.set_active(bpy.context, type(self).project, None, remember=False))
        self.reports: list[tuple[str, str]] = []

    def report(self, kind: set[str], text: str) -> None:
        self.reports.append((next(iter(kind)), text))

    def errors(self) -> str:
        return " ".join(text for kind, text in self.reports if kind == "ERROR")

    def fake(self, idname: str, **values: Any) -> Any:
        cls = self.commands.registered_class(idname)
        attributes = {**_defaults(cls), "report": self.report, "bl_idname": cls.bl_idname, **values}
        if "surfaces" in attributes:
            attributes["surfaces"] = FakeRows()
        return operator_self(cls, **attributes)

    def series(self, **values: Any) -> Any:
        """«Serie de perfiles…» con su diálogo abierto (``invoke``) y ``values`` puestos después; marcadas, las superficies de ``use``."""
        use = values.pop("use", (GROUND,))
        fake = self.fake(SERIES)
        self.assertEqual(fake._cls.invoke(fake, self.context, None), {"RUNNING_MODAL"}, self.reports)
        for row in fake.surfaces:
            row.use = row.label in {LABELS[name] for name in use}
        for name, value in values.items():
            setattr(fake, name, value)
        return fake

    def drawn_layout(self, fake: Any) -> FakeLayout:
        fake.layout = FakeLayout()
        fake._cls.draw(fake, self.context)
        return fake.layout

    def footer_drawn(self, fake: Any) -> FakeLayout:
        """Lo dibujado por ``fake`` con un *layout* cuyo ``template_popup_confirm`` devuelve unas propiedades con su lista de superficies
        (como las de la orden que lanza el botón; T35)."""
        layout = FakeLayout()

        def confirm(*args: Any, text: str = "", icon: str = "NONE", **options: Any) -> SimpleNamespace:
            properties = SimpleNamespace(surfaces=FakeRows())
            layout._add(Item("template_popup_confirm", text, icon, args[0] if args else "", properties, options))
            return properties

        layout.template_popup_confirm = confirm  # type: ignore[method-assign]
        fake.layout = layout
        fake._cls.draw(fake, self.context)
        return layout

    def tables(self) -> set[str]:
        with self.project.read() as conn:
            return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE name LIKE 'gis_prf_%'")}

    def counts(self) -> tuple[int, int]:
        with self.project.read() as conn:
            return (conn.execute("SELECT COUNT(*) FROM gb_operation").fetchone()[0], conn.execute("SELECT COUNT(*) FROM gb_dataset").fetchone()[0])

    def line_id(self, fake: Any, name: str) -> str:
        items = fake._cls.__annotations__["axis_line"].keywords["items"](fake, self.context)
        return next(identifier for identifier, label, _about in items if label == name)

    # --- (a) El catálogo y el menú -----------------------------------------------------------------------------------------------

    def test_a_r31_is_delivered_and_the_profiles_group_draws_four_real_orders(self) -> None:
        """RF-028-23, UI-13: R-31 está entregada; las cuatro órdenes de Topografía ▸ Perfiles son clases reales (no provisionales) de R-31,
        con el rótulo en español, la descripción del catálogo (su ``__doc__``) y disponibles; el menú las dibuja en su orden, activas y sin
        «Disponible en …»; «Exportar perfiles…» está también en Exportar ▸ Terreno y SIG."""
        catalog = self.commands.catalog()
        self.assertTrue(catalog.entries["R-31"].delivered)
        for idname in MENU_ORDERS:
            with self.subTest(orden=idname):
                cls = self.commands.registered_class(idname)
                command = catalog.commands[idname]
                self.assertIsNotNone(cls)
                self.assertFalse(self.commands.is_provisional(cls))
                self.assertEqual((command.entry, command.module, command.home, command.label_es), ("R-31", "gis", TOPOGRAPHY, LABELS_ES[idname]))
                self.assertEqual(cls.bl_label, command.label_es)
                if idname != DRAW:  # la herramienta (T09) lleva en su ayuda también sus teclas
                    self.assertEqual(cls.__doc__.strip(), command.description)
                self.assertTrue(self.commands.is_available(idname))
        shown = draw(getattr(bpy.types, TOPOGRAPHY), bpy.context)
        start = next(index for index, item in enumerate(shown.items) if item.kind == "label" and item.text == "Perfiles")
        group = [item for item in shown.items[start + 1:] if item.kind in ("operator", "menu", "label")]
        group = group[:next((n for n, item in enumerate(group) if item.kind == "label"), len(group))]
        self.assertEqual([item.target for item in group], list(MENU_ORDERS))
        self.assertEqual([item.text for item in group], [LABELS_ES[idname] for idname in MENU_ORDERS])
        self.assertTrue(all(item.enabled for item in group))
        self.assertFalse(bpy.ops.geoblender.gis_profile_area.poll())  # T40: Blender la pone en gris, con su motivo, sin un perfil en el alzado
        self.assertFalse([item.text for item in shown.items if item.text.startswith("Disponible en")])
        self.assertIn(EXPORT, [item.key for menu in catalog.menus.values() for group in menu.groups for item in group.items
                               if item.cross and menu.id != TOPOGRAPHY])

    # --- (b) El diálogo de la serie ----------------------------------------------------------------------------------------------

    def test_b_the_series_dialog_offers_lists_folds_the_advanced_and_counts_before_creating(self) -> None:
        """RF-028-07, RF-028-08, UI-01, UI-02, UI-04, UI-24: el eje se elige de listas (la capa por su nombre sin prefijo y la línea por el
        suyo), las superficies de una lista con el terreno propuesto; el paso de muestreo va plegado; antes de crear, el diálogo dice
        cuántos perfiles saldrán y, con el eje en codo, avisa de los PK que se cortan."""
        fake = self.series(axis_line="", start_m="0", spacing_m="10", left_m="20", right_m="20")
        self.assertEqual(len(self.dialogs), 1)
        layers = fake._cls.__annotations__["axis_layer"].keywords["items"](fake, self.context)
        self.assertEqual([(identifier, label) for identifier, label, _ in layers], [(AXES, "ejes_serie")])
        lines = fake._cls.__annotations__["axis_line"].keywords["items"](fake, self.context)
        self.assertEqual([label for _identifier, label, _ in lines], ["Eje recto", "Eje en codo"])
        self.assertEqual([(row.label, row.use) for row in fake.surfaces], [(LABELS[GROUND], True)], "sin versión activa, las del proyecto")
        fake.axis_line = self.line_id(fake, "Eje recto")
        texts = self.drawn_layout(fake).texts()
        self.assertIn("Se crearán 17 perfiles transversales", texts)
        self.assertNotIn("Paso de muestreo (m)", texts)
        fake.longitudinal = True
        fake.show_advanced = True
        texts = self.drawn_layout(fake).texts()
        self.assertIn("Se crearán 17 perfiles transversales y el longitudinal", texts)
        self.assertIn("Paso de muestreo (m)", texts)
        self.assertIn("Se guarda en el proyecto", texts)
        fake.axis_line = self.line_id(fake, "Eje en codo")
        fake.left_m, fake.right_m = "30", "30"
        layout = self.drawn_layout(fake)
        (warning,) = [item for item in layout.items if item.target == "show_crossings"]
        self.assertEqual(warning.text, "13 pares de transversales se cortan, de P-0+030 a P-0+090")  # T35: en una línea, plegable
        self.assertTrue(warning.alert)
        self.assertNotIn("se recorta", " ".join(layout.texts()))
        fake.show_crossings = True
        texts = " ".join(self.drawn_layout(fake).texts())
        self.assertIn("no se recorta ni se mueve ninguno", texts)
        self.assertIn("P-0+050 / P-0+070", texts)
        self.assertEqual(self.tables(), set(), "el diálogo no escribe nada")

    # --- (c) Crear la serie ------------------------------------------------------------------------------------------------------

    def test_c_create_the_series_in_the_project_and_in_the_version(self) -> None:
        """RF-028-07, RF-028-05: «Crear la serie» guarda la serie desde el eje de la capa (un transversal cada 10 m, del PK 0 al 160, más
        el longitudinal) en el proyecto, con el paso de la rejilla más fina como paso de muestreo y la capa como entrada; con una superficie
        de V01 activa, la serie vive en V01."""
        fake = self.series(series_name="Serie recta", start_m="0", spacing_m="10", left_m="20", right_m="25", longitudinal=True)
        fake.axis_line = self.line_id(fake, "Eje recto")
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        stored = self.store.read_profile(self.project, "Serie recta")
        self.assertEqual((stored.kind, stored.op_type, stored.version_uid), ("series", "gis.profile", ""))
        self.assertEqual([section.name for section in stored.sections][:3], ["P-0+000", "P-0+010", "P-0+020"])
        self.assertEqual(len(stored.sections), 18)
        self.assertEqual(stored.sections[-1].name, "Longitudinal")
        self.assertEqual((stored.settings["trace_feature"], stored.settings["step_m"], stored.settings["left_m"], stored.settings["right_m"]),
                         (1, STEP_M, 20.0, 25.0))
        self.assertIn("18", " ".join(text for _kind, text in self.reports))
        with self.project.read() as conn:
            roles = {row[0] for row in conn.execute("SELECT role FROM gb_operation_io WHERE operation_uid = ? AND direction = 'in'", (stored.operation_uid,))}
        self.assertIn("trace", roles)

        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        fake = self.series(series_name="Serie diseño", start_m="5", spacing_m="50", left_m="10", right_m="10", use=(GROUND, DESIGN))
        fake.axis_line = self.line_id(fake, "Eje recto")
        self.assertIn("Se guarda en la versión V01", " ".join(self.drawn_layout(fake).texts()))
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        stored = self.store.read_profile(self.project, "Serie diseño", version_uid=self.v1.uid)
        self.assertEqual((stored.op_type, [section.name for section in stored.sections]),
                         ("gis.profile_version", ["P-0+005", "P-0+055", "P-0+105", "P-0+155"]))

    # --- (d) Rechazos y cruces ---------------------------------------------------------------------------------------------------

    def test_d_rejections_write_nothing_and_crossings_are_warned_not_trimmed(self) -> None:
        """RF-028-08, UI-09: el paso mayor que el eje (500 m frente a 160 m) y los dos semianchos nulos se rechazan con su valor y no
        escriben nada; un número mal escrito, con su campo; con el eje en codo y semianchos de 30 m la serie se crea entera, con el aviso
        de los PK que se cortan y sin recortar ni mover ninguno."""
        before = (self.tables(), self.counts())
        for values, expected in (({"spacing_m": "500"}, "500"), ({"left_m": "0", "right_m": "0"}, "semianchos"),
                                 ({"spacing_m": "diez"}, "diez")):
            self.reports.clear()
            fake = self.series(**{"series_name": "Rechazada", "start_m": "0", "spacing_m": "10", "left_m": "20", "right_m": "20", **values})
            fake.axis_line = self.line_id(fake, "Eje recto")
            with self.subTest(valores=values):
                self.assertEqual(fake._cls.execute(fake, self.context), {"CANCELLED"})
                self.assertIn(expected, self.errors())
                self.assertEqual((self.tables(), self.counts()), before)
        self.reports.clear()
        fake = self.series(series_name="Serie codo", start_m="0", spacing_m="10", left_m="30", right_m="30")
        fake.axis_line = self.line_id(fake, "Eje en codo")
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        warnings = " ".join(text for kind, text in self.reports if kind == "WARNING")
        self.assertIn("P-0+050 / P-0+070", warnings)
        stored = self.store.read_profile(self.project, "Serie codo")
        self.assertEqual(len(stored.sections), 17)
        for section in stored.sections:
            self.assertAlmostEqual(float(np.hypot(*np.diff(section.trace, axis=0)[0])), 60.0, places=9)

    # --- (e) Exportar ------------------------------------------------------------------------------------------------------------

    def test_e_export_lists_the_saved_writes_the_csv_and_greys_the_dxf(self) -> None:
        """RF-028-12, UI-13, UI-24: la lista ofrece lo guardado; el diálogo dice cuántos perfiles saldrán y lleva el DXF en gris con
        «Disponible con la spec 023»; «Exportar» escribe el CSV de la T07 en ``exports/`` (reabierto, las cotas bit a bit) sin cambiar el
        proyecto; sobre el mismo fichero no sustituye sin confirmarlo (desde la interfaz, lo pregunta); el DXF pedido desde un guion se
        rechaza."""
        trace = np.array([[CENTER[0] - 50.0, CENTER[1] + 10.0], [CENTER[0] + 50.0, CENTER[1] + 30.0]])
        saved = self.store.save_profile(self.project, "Perfil suelto", [self.store.SurfaceInput(GROUND, GROUND)], step_m=5.0, trace=trace)
        fake = self.fake(EXPORT)
        self.assertEqual(fake._cls.invoke(fake, self.context, None), {"RUNNING_MODAL"}, self.reports)
        items = fake._cls.__annotations__["choice"].keywords["items"](fake, self.context)
        labels = [label for _identifier, label, _about in items]
        self.assertIn("Perfil suelto", labels)
        fake.choice = next(identifier for identifier, label, _about in items if label == "Perfil suelto")
        layout = self.drawn_layout(fake)
        self.assertIn("Se exportará 1 perfil", layout.texts())
        dxf = [item for item in layout.items if item.kind == "prop_enum" and "DXF" in str(item.options) + item.text + str(item.target)]
        self.assertTrue(dxf and not any(item.enabled for item in dxf), [vars(item) for item in layout.items if item.kind == "prop_enum"])
        self.assertIn("DXF: disponible con la spec 023", layout.texts())
        target = Path(fake.filepath)
        self.assertEqual(target.parent, self.root / "exports")
        before = self.counts()
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        parsed = profile_csv.parse(target.read_bytes())
        self.assertEqual(parsed.sections[0].arrays()[3].tobytes(), saved.sections[0].profile.z.tobytes())
        self.assertEqual(self.counts(), before)
        stamp = target.stat().st_mtime_ns
        self.reports.clear()
        again = self.fake(EXPORT, choice=fake.choice, filepath=str(target))
        self.assertEqual(again._cls.execute(again, self.context), {"CANCELLED"})
        self.assertIn(target.name, self.errors())
        self.assertEqual(target.stat().st_mtime_ns, stamp)
        asked = self.fake(EXPORT, choice=fake.choice, filepath=str(target), interactive=True)
        with mock.patch.object(self.tool, "_invoke_later") as later:
            self.assertEqual(asked._cls.execute(asked, SimpleNamespace(**{**vars(self.context), "window": object()})), {"CANCELLED"})
        later.assert_called_once()
        self.assertTrue(later.call_args.kwargs["confirm"])
        self.reports.clear()
        scripted = self.fake(EXPORT, profile_name="Perfil suelto", file_format="DXF", filepath=str(self.root / "exports" / "perfil.dxf"))
        self.assertEqual(scripted._cls.execute(scripted, self.context), {"CANCELLED"})
        self.assertIn("spec 023", self.errors())
        self.assertFalse((self.root / "exports" / "perfil.dxf").exists())

    # --- (f) Abrir perfil… -------------------------------------------------------------------------------------------------------

    def test_f_open_lists_each_profile_of_a_series_and_opens_the_chosen_one(self) -> None:
        """RF-028-09, UI-04: «Abrir perfil…» lista los perfiles del proyecto y de la versión activa y cada perfil de una serie por su PK;
        el elegido se abre en el alzado con lo guardado."""
        axis = np.asarray(STRAIGHT, dtype=np.float64) + np.asarray(CENTER)
        self.store.save_series(self.project, "Serie abrir", [self.store.SurfaceInput(GROUND, GROUND)], step_m=4.0, start_m=0.0,
                               spacing_m=40.0, left_m=15.0, right_m=15.0, axis=axis)
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        self.store.save_profile(self.project, "Perfil de V01", [self.store.SurfaceInput(DESIGN, DESIGN)], step_m=4.0,
                                trace=axis, version=self.v1.uid)
        fake = self.fake(OPEN)
        self.assertEqual(fake._cls.invoke(fake, self.context, None), {"RUNNING_MODAL"}, self.reports)
        items = fake._cls.__annotations__["choice"].keywords["items"](fake, self.context)
        labels = [label for _identifier, label, _about in items]
        for expected in ("Serie abrir · P-0+000", "Serie abrir · P-0+040", "Serie abrir · P-0+160", "Perfil de V01 (V01)"):
            self.assertIn(expected, labels)
        fake.choice = next(identifier for identifier, label, _about in items if label == "Serie abrir · P-0+080")
        self.assertEqual(fake._cls.execute(fake, self.context), {"RUNNING_MODAL"}, self.reports)
        stored = self.store.read_profile(self.project, "Serie abrir")
        self.assertEqual(self.drawn.shown().z.tobytes(), stored.sections[2].profile.z.tobytes())
        self.assertIn("Serie abrir", self.drawn._STATE.note)
        self.assertIn("P-0+080", self.drawn._STATE.note)

    # --- (g) Activas o en gris -----------------------------------------------------------------------------------------------------

    def test_g_series_is_grey_with_its_cause_and_export_and_open_stay_active(self) -> None:
        """RF-028-23, UI-13: «Serie de perfiles…» (escribe) está en gris con su causa con el proyecto en solo lectura y con la versión
        superada; «Exportar perfiles…» y «Abrir perfil…» siguen activas; sin proyecto, todas dicen por qué."""
        series, export, opener = (self.commands.registered_class(idname) for idname in (SERIES, EXPORT, OPEN))

        def polled(cls: type) -> tuple[bool, list[str]]:
            messages: list[str] = []
            with mock.patch.object(cls, "poll_message_set", classmethod(lambda _cls, text: messages.append(text)), create=True):
                return bool(cls.poll(bpy.context)), messages

        for cls in (series, export, opener):
            self.assertEqual(polled(cls), (True, []), cls.bl_idname)
        with mock.patch.object(self.session, "write_unavailable", return_value=READ_ONLY):
            self.assertEqual(polled(series), (False, [READ_ONLY]))
            self.assertEqual(polled(export), (True, []))
            self.assertEqual(polled(opener), (True, []))
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        with mock.patch.object(self.scene_versions, "not_editable_text", return_value=NOT_EDITABLE):
            self.assertEqual(polled(series), (False, [NOT_EDITABLE]))
            self.assertEqual(polled(export), (True, []))
            self.assertEqual(polled(opener), (True, []))
            self.assertEqual(self.commands.not_applicable(None, self.commands.catalog().commands[SERIES]), NOT_EDITABLE)
        with mock.patch.object(self.ps, "current", return_value=None), mock.patch.object(self.session, "write_unavailable", return_value="Abra un proyecto"):
            for cls in (series, export, opener):
                found, messages = polled(cls)
                self.assertFalse(found, cls.bl_idname)
                self.assertTrue(messages and messages[0], cls.bl_idname)

    # --- (h) Caben y no se cortan --------------------------------------------------------------------------------------------------

    def test_h_the_dialogs_fit_and_no_label_is_cut_in_spanish_or_english(self) -> None:
        """UI-01, UI-28, UI-34: los tres diálogos, con lo avanzado desplegado, caben en 1920 × 1001 a 1,0, 1,25 y 1,5556 y ninguna de sus
        etiquetas se corta (``label_px`` ≤ el ancho del diálogo), en español y en inglés; los textos nuevos están traducidos."""
        axis = np.asarray(STRAIGHT, dtype=np.float64) + np.asarray(CENTER)
        self.store.save_series(self.project, "Serie medida", [self.store.SurfaceInput(GROUND, GROUND)], step_m=4.0, start_m=0.0,
                               spacing_m=40.0, left_m=15.0, right_m=15.0, axis=axis)
        width = self.labels.dialog_width(self.tool.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            series = self.series(start_m="0", spacing_m="10", left_m="30", right_m="30", show_advanced=True, longitudinal=True)
            series.axis_line = self.line_id(series, "Eje en codo")
            exporter, opener = self.fake(EXPORT), self.fake(OPEN)
            for fake in (exporter, opener):
                fake._cls.invoke(fake, self.context, None)
            layouts = {"serie": self.drawn_layout(series), "exportar": self.drawn_layout(exporter), "abrir": self.drawn_layout(opener)}
            for name, layout in layouts.items():
                self.assertEqual(dh.misfits(dh.height(layout), self.tool.DIALOG_WIDTH), [], f"{name}: {dh.height(layout)} px")
            for scale in SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    layouts = {"serie": self.drawn_layout(series), "exportar": self.drawn_layout(exporter), "abrir": self.drawn_layout(opener)}
                for name, layout in layouts.items():
                    for item in layout.items:
                        checkbox = item.kind == "prop" and item.target == "use"
                        if (item.kind != "label" and not checkbox) or not item.text:
                            continue
                        with self.subTest(idioma=language, escala=scale, diálogo=name, texto=item.text[:50]):
                            self.assertLessEqual(self.labels.label_px(item.text, icon=checkbox or item.icon != "NONE", scale=scale), width)
        self.i18n.set_language("es")
        series_props = self.commands.registered_class(SERIES).__annotations__
        self.assertEqual((series_props["start_m"].keywords["name"], series_props["left_m"].keywords["name"]),
                         ("Abscisa inicial (m)", "Semiancho a la izquierda (m)"), "las propiedades, traducidas al registrar")
        for idname in MENU_ORDERS:
            command = self.commands.catalog().commands[idname]
            self.assertTrue(command.label_es and command.description_es, idname)


    # --- (i) Los nombres y lo marcado de partida (T33) -----------------------------------------------------------------------------

    def test_i_the_list_names_people_read_without_the_mask_and_proposes_the_version_and_the_terrain(self) -> None:
        """RF-028-02, UI-04, UI-06/08 (T33): con V01 activa, la lista de la serie (y la de la herramienta) da el nombre para una persona de
        cada superficie, nunca la clave interna, y no ofrece la máscara de la 012; marcadas de partida, las de V01 y el terreno (el único MDT
        del proyecto); su versión y su estado, en la etiqueta de su grupo, no en la casilla."""
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        fake = self.fake(SERIES)
        self.assertEqual(fake._cls.invoke(fake, self.context, None), {"RUNNING_MODAL"}, self.reports)
        self.assertEqual({(row.label, row.use) for row in fake.surfaces}, {(LABELS[GROUND], True), (LABELS[DESIGN], True), (LABELS[LONG], True)})
        layout = self.drawn_layout(fake)
        checkboxes = [item.text for item in layout.items if item.kind == "prop" and item.target == "use"]
        texts = layout.texts()
        self.assertFalse([text for text in texts if text.startswith(INTERNAL) or MASK in text], texts)
        self.assertIn("V01 · vigente", texts)
        self.assertFalse([text for text in checkboxes if "vigente" in text or "V01" in text], checkboxes)
        tool = self.fake(DRAW)
        self.assertEqual(tool._cls.invoke(tool, self.context, None), {"RUNNING_MODAL"}, self.reports)
        self.assertEqual({row.label for row in tool.surfaces}, set(LABELS.values()))

    def test_j_a_long_name_is_never_cut_and_the_unmarked_ones_fold(self) -> None:
        """UI-01, UI-28 (T33): en la serie, el nombre largo de una superficie sale entero (partido en dos líneas alineadas con su casilla) a 1,0,
        1,25 y 1,5556, en español y en inglés, con su versión y su estado en la etiqueta del grupo; lo que no estaba marcado al abrir el diálogo
        va en «Otras superficies (n)», plegada."""
        width = self.labels.dialog_width(self.tool.DIALOG_WIDTH)
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            series = self.series(start_m="0", spacing_m="10", left_m="20", right_m="20")
            series.axis_line = self.line_id(series, "Eje recto")
            self.assertIn(LABELS[LONG], [row.label for row in series.surfaces])
            for scale in SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    layout = self.drawn_layout(series)
                texts = [item for item in layout.items if item.text and (item.kind == "label" or (item.kind == "prop" and item.target == "use"))]
                for item in texts:
                    with self.subTest(idioma=language, escala=scale, texto=item.text[:50]):
                        self.assertLessEqual(self.labels.label_px(item.text, icon=item.kind == "prop" or item.icon != "NONE", scale=scale), width)
                self.assertIn(LABELS[LONG], " ".join(item.text for item in texts))
        self.i18n.set_language("es")
        self.reports.clear()
        fake = self.fake(SERIES)
        self.tool.CHOSEN.clear()
        self.tool.CHOSEN[(str(self.project.uid), self.v1.uid)] = tuple(row.uid for row in self.tool.offered_surfaces(self.project, self.v1.uid)
                                                                       if row.name == DESIGN)
        self.assertEqual(fake._cls.invoke(fake, self.context, None), {"RUNNING_MODAL"}, self.reports)
        texts = self.drawn_layout(fake).texts()
        self.assertIn("Otras superficies (2)", texts)
        self.assertNotIn(LABELS[GROUND], texts)
        fake.show_other_surfaces = True
        self.assertIn(LABELS[GROUND], self.drawn_layout(fake).texts())


    # --- (k) Los botones de los diálogos (T35) -------------------------------------------------------------------------------------

    def test_k_the_buttons_of_the_dialogs_are_geoblender_s(self) -> None:
        """UI-34 (T35; H1, hallazgo 3): la serie, la exportación y «Abrir perfil…» llevan los botones de Geoblender
        (``template_popup_confirm``): el suyo y «Cancelar», nunca el «Cancel» de Blender con la interfaz en español; el de aceptar lanza
        **otra instancia** de la orden (``EXEC_DEFAULT``) con lo escrito. La confirmación de sustituir el fichero exportado, igual: un
        diálogo de Geoblender con «Sustituir» y «Cancelar» que exporta sustituyendo."""
        axis = np.asarray(STRAIGHT, dtype=np.float64) + np.asarray(CENTER)
        self.store.save_series(self.project, "Serie botones", [self.store.SurfaceInput(GROUND, GROUND)], step_m=4.0, start_m=0.0,
                               spacing_m=40.0, left_m=15.0, right_m=15.0, axis=axis)
        tr = self.i18n.tr
        for language, cancel in (("es", "Cancelar"), ("en", "Cancel")):
            self.i18n.set_language(language)
            series = self.series(series_name="Serie nueva", start_m="0", spacing_m="10", left_m="20", right_m="25", longitudinal=True)
            series.axis_line = self.line_id(series, "Eje recto")
            exporter, opener = self.fake(EXPORT), self.fake(OPEN)
            for fake in (exporter, opener):
                self.assertEqual(fake._cls.invoke(fake, self.context, None), {"RUNNING_MODAL"}, self.reports)
            exporter.interactive = True
            for fake, idname, confirm in ((series, SERIES, "Create the series"), (exporter, EXPORT, "Export the profiles"),
                                          (opener, OPEN, "Open the profile")):
                layout = self.footer_drawn(fake)
                (footer,) = layout.of_kind("template_popup_confirm")
                with self.subTest(idioma=language, orden=idname):
                    self.assertEqual((footer.target, footer.text, footer.options.get("cancel_text"), footer.operator_context),
                                     (idname, tr(confirm), cancel, "EXEC_DEFAULT"))
                    self.assertFalse(footer.options.get("translate", True))
                    shown = [item.text for item in layout.items] + [str(item.options.get("cancel_text", "")) for item in layout.items]
                    if language == "es":
                        self.assertNotIn("Cancel", shown)
            passed = layout.of_kind("template_popup_confirm")[0].properties
            self.assertEqual(passed.choice, opener.choice)
        self.i18n.set_language("es")
        footer = self.footer_drawn(series).of_kind("template_popup_confirm")[0].properties
        self.assertEqual((footer.series_name, footer.axis_layer, footer.axis_line, footer.start_m, footer.spacing_m, footer.left_m, footer.right_m,
                          footer.longitudinal, footer.from_dialog),
                         ("Serie nueva", series.axis_layer, series.axis_line, "0", "10", "20", "25", True, True))
        self.assertEqual([(row.name, row.use) for row in footer.surfaces], [(row.name, row.use) for row in series.surfaces])
        footer = self.footer_drawn(exporter).of_kind("template_popup_confirm")[0].properties
        self.assertEqual((footer.choice, footer.filepath, footer.file_format, footer.interactive), (exporter.choice, exporter.filepath, "CSV", True))

        target = self.root / "exports" / "serie_botones.csv"
        asked = self.fake(EXPORT, confirm=True, profile_name="Serie botones", filepath=str(target))
        count = len(self.dialogs)
        self.assertEqual(asked._cls.invoke(asked, self.context, None), {"RUNNING_MODAL"}, self.reports)
        self.assertEqual(len(self.dialogs), count + 1)
        self.assertEqual(self.dialogs[-1]["title"], "Sustituir el fichero")
        layout = self.footer_drawn(asked)
        self.assertIn("«serie_botones.csv»", " ".join(layout.texts()))
        (footer,) = layout.of_kind("template_popup_confirm")
        self.assertEqual((footer.target, footer.text, footer.options.get("cancel_text"), footer.operator_context),
                         (EXPORT, "Sustituir", "Cancelar", "EXEC_DEFAULT"))
        passed = footer.properties
        self.assertEqual((passed.profile_name, passed.filepath, passed.overwrite, passed.interactive, passed.confirm),
                         ("Serie botones", str(target), True, True, False))

    # --- (l) Sustituir una serie guardada y abrir la nueva (T35) ---------------------------------------------------------------------

    def test_l_replacing_a_saved_series_is_confirmed_and_its_first_profile_opens(self) -> None:
        """UI-15, UI-20, UI-21, UI-24 (T35; H1, hallazgo 3): con el nombre de una serie guardada en el mismo sitio, el diálogo dice qué se
        pierde (sus 5 perfiles) y lleva la casilla «Sustituir lo guardado» aparte, sin marcar; sin ella, «Crear la serie» va en gris (solo
        «Cancelar» cierra) y la orden, lanzada igual (un guion), se niega sin escribir nada. Con ella, la crea y su primer perfil se abre en el
        alzado («Abrir en el alzado», en cuanto acaba la orden)."""
        axis = np.asarray(STRAIGHT, dtype=np.float64) + np.asarray(CENTER)
        self.store.save_series(self.project, "Serie repetida", [self.store.SurfaceInput(GROUND, GROUND)], step_m=4.0, start_m=0.0,
                               spacing_m=40.0, left_m=15.0, right_m=15.0, axis=axis)
        before = (self.tables(), self.counts())
        fake = self.series(series_name="Serie repetida", start_m="0", spacing_m="80", left_m="20", right_m="20")
        fake.axis_line = self.line_id(fake, "Eje recto")
        layout = self.footer_drawn(fake)
        self.assertIn("La serie «Serie repetida» ya está guardada en el proyecto", " ".join(layout.texts()))
        (box,) = [item for item in layout.items if item.target == "replace"]  # lo que se pierde, en la casilla (T40)
        self.assertEqual((box.text, box.properties), ("Sustituir lo guardado: se pierden sus 5 perfiles", False))
        (blocked,) = [item for item in layout.of_kind("operator") if item.target == SERIES]
        self.assertEqual((blocked.text, blocked.enabled), ("Crear la serie", False))
        (footer,) = layout.of_kind("template_popup_confirm")
        self.assertEqual((footer.target, footer.options.get("cancel_text")), ("", "Cancelar"))
        self.assertEqual(fake._cls.execute(fake, self.context), {"CANCELLED"})
        self.assertIn("«Sustituir lo guardado»", self.errors())
        self.assertEqual((self.tables(), self.counts()), before)
        self.assertEqual(len(self.store.read_profile(self.project, "Serie repetida").sections), 5)

        fake.replace = True
        layout = self.footer_drawn(fake)
        self.assertEqual([item for item in layout.of_kind("operator") if item.target == SERIES], [])
        (footer,) = layout.of_kind("template_popup_confirm")
        self.assertEqual((footer.target, footer.properties.replace), (SERIES, True))
        window = object()
        with mock.patch.object(self.tool, "_invoke_later") as later:
            self.assertEqual(fake._cls.execute(fake, SimpleNamespace(**{**vars(self.context), "window": window})), {"FINISHED"}, self.reports)
        stored = self.store.read_profile(self.project, "Serie repetida")
        self.assertEqual([section.name for section in stored.sections], ["P-0+000", "P-0+080", "P-0+160"])
        later.assert_called_once_with(self.tool.OPEN_PROFILE, window, profile_name="Serie repetida", version_uid="",
                                      section=stored.sections[0].index)

    # --- (m) Singular y plural (T35) -------------------------------------------------------------------------------------------------

    def test_m_counts_in_singular_and_plural(self) -> None:
        """UI-34 (T35; H1, hallazgo 3): «1 par de transversales se corta» frente a «2 pares… se cortan»; «1 vértice»; una serie de un solo
        perfil, «Serie de 1 perfil» en las listas, «1 perfil» en su ficha y en el mensaje de crearla, y «Se creará 1 perfil transversal y el
        longitudinal»."""
        self.assertEqual(self.tool.crossings_text(((50.0, 70.0),)), "1 par de transversales se corta: P-0+050 y P-0+070")
        self.assertEqual(self.tool.crossings_text(((30.0, 50.0), (50.0, 70.0))), "2 pares de transversales se cortan, de P-0+030 a P-0+070")
        self.assertIn("1 vértice,", self.tool.status_text(1, None))
        self.assertIn("2 vértices,", self.tool.status_text(2, 10.0))
        fake = self.series(series_name="Serie de uno", start_m="20", spacing_m="150", left_m="20", right_m="20", longitudinal=True)
        fake.axis_line = self.line_id(fake, "Eje recto")
        self.assertIn("Se creará 1 perfil transversal y el longitudinal", self.drawn_layout(fake).texts())
        fake.longitudinal = False
        self.assertIn("Se creará 1 perfil transversal", self.drawn_layout(fake).texts())
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        self.assertIn("1 perfil a lo largo de «Eje recto»", " ".join(text for _kind, text in self.reports))
        self.tool.refresh_saved(self.project, "")
        about = [about for _identifier, label, about in self.tool._CHOICES.profiles if label == "Serie de uno"]
        self.assertEqual(about, ["Serie de 1 perfil · Del proyecto"])
        stored = self.store.read_profile(self.project, "Serie de uno")
        card = _module("bl.ui.profile_card")
        obj = SimpleNamespace(geoblender=SimpleNamespace(dataset_uid=stored.records[0].uid, kind="PROFILE"), name="traza")
        self.assertIn("1 perfil", [line.text for line in card.profile_lines(self.project, obj)])


    # --- (n) El nombre libre por defecto (T44) --------------------------------------------------------------------------------------

    def test_n_the_proposed_name_is_the_first_free_one_where_it_is_saved(self) -> None:
        """UI-03, UI-21 (T44; hallazgo 8 del H3): con V01 activa (lo propuesto se guarda en V01), el diálogo abre con «Serie 1» y sin aviso;
        creada, el siguiente abre con «Serie 2», sin el aviso de sustituir y con «Crear la serie» activa; sin versión activa (al proyecto,
        donde no hay ninguna «Serie 1»), con «Serie 1»; en inglés, con «Series 1» creada en V01, «Series 2». Con la capa de ejes, la orden
        está activa."""
        series = self.commands.registered_class(SERIES)
        self.assertTrue(series.poll(bpy.context))
        self.assertEqual(self.commands.not_applicable(None, self.commands.catalog().commands[SERIES]), "")
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        saved = {item.name for item in self.store.list_profiles(self.project, self.v1.uid)}
        self.assertNotIn("Serie 1", saved)

        def opened(**values: Any) -> Any:
            fake = self.series(use=(GROUND, DESIGN), start_m="0", spacing_m="80", left_m="20", right_m="20", **values)
            fake.axis_line = self.line_id(fake, "Eje recto")
            return fake

        fake = opened()
        self.assertEqual(fake.series_name, "Serie 1")
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        self.assertEqual(self.store.read_profile(self.project, "Serie 1", version_uid=self.v1.uid).version_uid, self.v1.uid)
        fake = opened()
        self.assertEqual(fake.series_name, "Serie 2")
        layout = self.footer_drawn(fake)
        texts = " ".join(layout.texts())
        self.assertNotIn("ya está guardada", texts)
        self.assertIn("Se guarda en la versión V01", texts)
        self.assertEqual([item for item in layout.items if item.target == "replace"], [])
        self.assertEqual([item for item in layout.of_kind("operator") if item.target == SERIES], [])  # sin el botón en gris
        self.scene_versions.set_active(bpy.context, self.project, None, remember=False)
        self.assertEqual(self.series().series_name, "Serie 1")
        self.scene_versions.set_active(bpy.context, self.project, self.v1.uid, remember=False)
        self.i18n.set_language("en")
        fake = opened(series_name="Series 1")
        self.assertEqual(fake._cls.execute(fake, self.context), {"FINISHED"}, self.reports)
        self.assertEqual(opened().series_name, "Series 2")


if __name__ == "__main__":
    unittest.main()
