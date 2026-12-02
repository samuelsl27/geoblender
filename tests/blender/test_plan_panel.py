# SPDX-License-Identifier: GPL-3.0-or-later
"""El panel «Plan de avances» y los diálogos cortos de cada fila (spec 022, T42; HU-022-2; RF-022-08, RF-022-10, RF-022-15, RF-022-28; plan 022 §5.3.3 y §5.5; D-4 a D-7, D-15, D-19; UI-01, UI-02, UI-03, UI-04,
UI-07, UI-08, UI-09, UI-13, UI-15, UI-18, UI-19, UI-21, UI-28, UI-29, UI-34; comprobación manual en la T50).

Sobre un proyecto real (``blender -b``) con V01 activa, una partición de cinco fases (``tests.support.plan_data``), dos rejillas de 2 m, una capa de líneas de arranque y un perfil de banco:

- (a) «Plan de avances…» y las seis órdenes internas son clases reales (no provisionales) de ``bl.ops.res_plan_edit``; el panel (la barra N, pestaña «Planificación») está registrado;
- (b) **desde las órdenes internas** se crea un plan con tres periodos (por duración, por objetivo y «el resto»), dos frentes al 50 / 50 y un relleno y una escombrera, y **lo guardado es lo que lee
  ``plan_store.read_plan``**; (c) un reparto que no suma 100 % se rechaza **con el periodo y la suma** y no escribe nada; (d) dos frentes con una fase en común, también; (e) **cada cifra lleva su tipo** (HIPÓTESIS o
  ADOPTADO «sin confirmar») y los valores por defecto son solo los de D-5 y D-19; (f) el año y la tolerancia están **plegados**;
- (g) con la versión no editable, **las listas se ven** y «Añadir», «Editar…» y «Quitar» salen desactivados con su motivo; (h) cada diálogo tiene ≤ 7 campos y cabe a 1,0, 1,25 y 1,5556; (i) ninguna etiqueta se corta
  y ninguna clave interna sale a la vista, en español y en inglés; (j) las propiedades se traducen y los decimales son texto; (k) quitar pregunta y dice lo que se pierde; cancelar no escribe;
- (l) el panel **no lee el proyecto al dibujar**; (m) cada valor es un parámetro con su origen y su historial; (n) el catálogo; (z) registro simétrico.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import datetime
import hashlib
import importlib
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.blender.test_ui_dialogs import _defaults, find_dialogs
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support import plan_data as pdata
from tests.support import ui_strings as us
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import FakeLayout, draw, operator_self
from tests.support.trees import remove_tree

REASON = "Prueba del panel del plan de avances"
WEST, SOUTH, SIZE_M = 700_000.0, 4_400_000.0, 400.0
SHIFT = (100.0, 100.0)
LAYERS_TYPE = "gis.test_plan_panel"
ENCLOSURE, MARKS, STARTS, POINTS = "gis_fea_recinto", "gis_fea_marcas", "gis_fea_arranque", "gis_fea_puntos"
START, FINAL = "gis_dtm_inicial", "gis_dtm_final"
COLUMNS = (("nombre", "TEXT"), ("orden", "INTEGER"), ("papel", "TEXT"), ("cuenta", "INTEGER"), ("resto", "INTEGER"))
RULES = {"dilation": "10", "extension": "10", "min_width": "5", "min_area": "100"}
FIELDS = {"name_field": "nombre", "order_field": "orden", "role_field": "papel", "counts_field": "cuenta", "rest_field": "resto"}
STAGES = "geoblender.res_edit_stages"
PLAN, PERIOD, FRONT, FILL = "res_edit_plan_plan", "res_edit_plan_period", "res_edit_plan_front", "res_edit_plan_fill"
PRODUCTION, REMOVE = "res_edit_plan_production", "res_remove_plan_item"
INTERNAL = tuple(f"geoblender.{name}" for name in (PLAN, PERIOD, FRONT, FILL, PRODUCTION, REMOVE))
BENCH = "BANCO 12"
SCALES = dh.SCALES
DIALOG_CLASSES = ("res_edit_plan_plan", "res_edit_plan_period", "res_edit_plan_front", "res_edit_plan_fill", "res_edit_plan_production")


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _absolute(local: np.ndarray) -> np.ndarray:
    return np.asarray(local, dtype=np.float64) + (WEST + SHIFT[0], SOUTH + SHIFT[1])


class Collection(list):
    """Una colección de propiedades de mentira: una lista con ``add`` y ``clear``, como las de Blender."""

    def add(self) -> SimpleNamespace:
        self.append(SimpleNamespace(name="", value="", chosen=False))
        return self[-1]


def _polygon(local: np.ndarray) -> tuple[tuple[np.ndarray, ...], ...]:
    absolute = _absolute(local)
    return ((np.vstack([absolute, absolute[:1]]),),)


class PlanPanelTest(unittest.TestCase):
    """La extensión habilitada una vez y un proyecto con V01 activa (una partición de cinco fases) y V02 (para dejarla superada)."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t42-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("commands", "bl.ui.commands"), ("res_plan", "bl.ops.res_plan"),
                             ("edit", "bl.ops.res_plan_edit"), ("i18n", "core.i18n"), ("operations", "core.provenance.operations"), ("gis_vector", "gis.vector"), ("datasets", "core.datasets"),
                             ("builtin", "core.content.builtin"), ("contract", "core.provenance.contract"), ("labels", "bl.ui.labels"), ("panels", "bl.ui.plan_panels"),
                             ("plan_state", "reserves.plan_state"), ("plan_store", "reserves.plan_store"), ("profiles", "design.profiles"), ("scene_versions", "bl.scene.versions"),
                             ("params", "core.params"), ("res_params", "reserves.params"), ("res_provenance", "reserves.provenance"), ("catalog_search", "core.catalog.search")):
            setattr(cls, name, _module(name=module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(WEST, SOUTH, WEST + SIZE_M, SOUTH + SIZE_M), grid_step_m=2.0))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        store = _module("core.versions.store")
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = store.create_version(conn, cls.project, feature="plan", title="Plan", reason=REASON)
            cls.v02, _revision = store.create_version(conn, cls.project, feature="otro", title="Otro", reason=REASON)
        cls.project.refresh_header()
        cls.contract.register_operation(cls.contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(cls.contract.unregister_operation, LAYERS_TYPE)
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        cls.write_layer(ENCLOSURE, "polygon", (_polygon(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("Recinto",),))
        marks = [(mark.name, mark.order, mark.role, int(mark.counts), int(mark.rest), mark.parts[0]) for mark in pdata.marks_five() if mark.kind == "polygon"]
        marks.append(("Resto", 5, "restauración", 1, 1, pdata.rect_ring(90.0, 90.0, 110.0, 110.0)))
        cls.write_layer(MARKS, "polygon", tuple(_polygon(item[5]) for item in marks), COLUMNS, tuple(item[:5] for item in marks))
        line = ((_absolute(np.array([[0.0, 100.0], [0.0, 160.0]])),),)
        cls.write_layer(STARTS, "line", (line,), (("nombre", "TEXT"),), (("Arranque oeste",),))
        point = ((np.array([_absolute(np.array([[10.0, 10.0]]))[0]]),),)
        cls.write_layer(POINTS, "point", (point,), (("nombre", "TEXT"),), (("Punto de arranque",),))
        cls.write_surfaces()
        by_hand = {"source": "Prueba", "decided_by": "Prueba", "reason": REASON}
        cls.profiles.edit_bench_profiles(cls.project, (cls.profiles.ProfileEdit(name=BENCH, values={"height_m": 12.0, "face_deg": 72.0, "berm_m": 5.0, "anchor_m": 100.0}),),
                                         cls.profiles.ProfileDeclaration(**by_hand))
        cls.set_active(cls.v01)
        assert bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", name="Fases", layer=MARKS, **FIELDS, enclosure=ENCLOSURE, **RULES, in_steps=False) == {"FINISHED"}
        assert bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", confirm=True, in_steps=False) == {"FINISHED"}
        cls.counter = 0

    @staticmethod
    def set_active(version: Any) -> None:
        assert bpy.ops.geoblender.core_set_active_version(version_uid="" if version is None else version.uid) == {"FINISHED"}

    @classmethod
    def write_layer(cls, name: str, kind: str, entities: tuple[Any, ...], columns: tuple[tuple[str, str], ...], rows: tuple[tuple[Any, ...], ...]) -> None:
        """Una capa de entidades del proyecto (``gis_fea_…``), como la deja la 006."""
        srs = int(cls.project.record.crs_epsg)
        found_columns = tuple(cls.gis_vector.FieldColumn(field, field.lower(), sql_type) for field, sql_type in columns)
        values = {column.column: tuple(row[index] for row in rows) for index, column in enumerate(found_columns)}
        found = cls.gis_vector.FeatureLayer(kind, tuple(range(1, len(entities) + 1)), tuple(entities), found_columns, values)
        feature_rows = _module("gis.store").feature_rows(found, srs)
        names = ", ".join(f'"{column.column}" {column.sql_type}' for column in found_columns)
        marks = ", ".join("?" for _ in range(len(found_columns) + 2))
        handle = cls.operations.begin_operation(cls.project, LAYERS_TYPE, settings={"name": name}, executor="blender")
        with cls.project.write_transaction() as conn:
            conn.execute(f'CREATE TABLE "{name}" (fid INTEGER PRIMARY KEY NOT NULL, geom {found.geometry_type}, {names})')
            conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'features', ?, '', ?)", (name, name, srs))
            conn.execute("INSERT INTO gpkg_geometry_columns (table_name, column_name, geometry_type_name, srs_id, z, m) VALUES (?, 'geom', ?, ?, 0, 0)", (name, found.geometry_type, srs))
            conn.executemany(f'INSERT INTO "{name}" VALUES ({marks})', feature_rows)
            handle.complete(conn, outputs=(cls.datasets.DatasetSpec(name, "gis", "vector", cls.datasets.Store.GPKG, name, reader=cls.builtin.GPKG_LAYER.id, role="features", crs_epsg=srs,
                                                                    input_uid=None, immutable=False),), message=REASON)

    @classmethod
    def write_surfaces(cls) -> None:
        """Dos rejillas de 2 m que cubren el recinto: la de partida y la final."""
        gis_store = _module("gis.store")
        grid_module, raster_module = _module("gis.grid"), _module("gis.raster")
        crs, vertical = gis_store.project_references(cls.project)
        cells = 100
        grid = grid_module.Grid(WEST + SHIFT[0], SOUTH + SHIFT[1] + 200.0, 2.0, 2.0, cells, cells)
        start = 130.0 + 0.05 * np.mgrid[0:cells, 0:cells][1].astype(np.float64)
        handle = cls.operations.begin_operation(cls.project, _module("gis.provenance").RESAMPLE, settings={"nombre": "Superficies"}, executor="blender")
        library, library_version = _module("gis.crs").crs_library()
        with gis_store.ResultWriter(cls.project, handle) as out:
            out.raster("Inicial", raster_module.Raster(grid, start, crs, vertical))
            out.raster("Final", raster_module.Raster(grid, np.full((cells, cells), 100.0), crs, vertical))
            out.commit(software={library: library_version}, message=REASON)

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.reset_origin)
        self.reset_origin()
        patched = mock.patch.object(self.edit, "_call_panel", return_value={"FINISHED"})  # en blender -b, wm.call_panel se cae
        self.opened = patched.start()
        self.addCleanup(patched.stop)

    def reset_origin(self) -> None:
        shown = self.panels.plan_view()
        if shown is not None:
            shown.origin_kind, shown.origin_source, shown.origin_by, shown.origin_reason = "ASSUMPTION", "", "", ""
            shown.show_plan_advanced = False

    # --- Ayudas --------------------------------------------------------------------------------

    def cls_of(self, idname: str) -> Any:
        return self.commands.registered_class(idname if "." in idname else f"geoblender.{idname}")

    def op(self, order: str, /, **values: Any) -> set[str]:
        return getattr(bpy.ops.geoblender, order)("EXEC_DEFAULT", **values)

    def view(self) -> Any:
        return self.panels.plan_view()

    def digest(self) -> str:
        """La huella de las tablas del plan, de los parámetros y de las operaciones: idéntica antes y después de lo que no escribe nada."""
        digest = hashlib.sha256()
        with self.project.read() as conn:
            for table in (*self.plan_store.TABLES, "gb_parameter", "gb_operation"):
                if conn.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone() is None:
                    continue
                for row in conn.execute(f'SELECT * FROM "{table}" ORDER BY 1'):
                    digest.update(repr(tuple(bytes(item) if isinstance(item, (bytes, memoryview)) else item for item in row)).encode("utf-8"))
        return digest.hexdigest()

    def stored(self, code: str | None = None) -> Any:
        return self.plan_store.read_plan(self.project, code or self.view().plan_code, version=self.v01.uid)

    def phases(self) -> list[str]:
        self.panels.refresh_plan(self.project)
        return list(self.panels.choices().phases)

    def new_plan(self, name: str | None = None) -> str:
        """Un plan nuevo con «Plan nuevo…» y elegido en el panel; su código."""
        type(self).counter += 1
        name = name or f"Plan {self.counter}"
        self.assertEqual(self.op(PLAN, name=name), {"FINISHED"})
        return str(self.view().plan_code)

    @staticmethod
    def thin(text: str) -> str:
        """El texto con el espacio fino de los miles como un espacio normal (para compararlo)."""
        return text.replace(chr(0x202F), " ")

    def edit_operations(self) -> int:
        with self.project.read() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM gb_operation WHERE op_type = ?", (self.res_provenance.EDIT_PLAN,)).fetchone()[0])

    def rows(self, collection: str) -> dict[str, Any]:
        return {item.name: item for item in getattr(self.view(), collection)}

    def full_plan(self) -> tuple[str, dict[str, str]]:
        """El plan de la prueba (b): producción y restauración, tres periodos, dos frentes al 50 / 50, un relleno y una escombrera; (código del plan, código de cada periodo por nombre)."""
        code = self.new_plan(f"Plan oeste {self.counter + 1}")
        self.assertEqual(self.op(PRODUCTION, part="PRODUCTION", start_date="2027-01-01", magnitude="T", production="100000"), {"FINISHED"})
        self.assertEqual(self.op(PRODUCTION, part="RESTORATION", lag="50", angle="45", radius="7,5"), {"FINISHED"})
        for name, mode, value in (("1-2", "YEARS", "2"), ("3-5", "TARGET", "250000"), ("Resto", "REST", "")):
            self.assertEqual(self.op(PERIOD, name=name, mode=mode, value=value), {"FINISHED"}, name)
        phases = self.phases()
        self.assertGreaterEqual(len(phases), 5)
        start, profile = STARTS, self.profile_code()
        rows = [{"name": phases[0], "chosen": True}, {"name": phases[1], "chosen": True}]
        self.assertEqual(self.op(FRONT, name="Oeste", domain=rows, mode="AZIMUTH", azimuth="270", start=start, profile=profile, final=FINAL), {"FINISHED"})
        rows = [{"name": phases[2], "chosen": True}, {"name": phases[3], "chosen": True}]
        self.assertEqual(self.op(FRONT, name="Sur", domain=rows, mode="AZIMUTH", azimuth="180,5", start=start, profile=profile, final=FINAL), {"FINISHED"})
        periods = {item.name: item.code for item in self.view().plan_periods}
        for name, mode, value in (("1-2", "YEARS", "2"), ("3-5", "TARGET", "250000"), ("Resto", "REST", "")):
            shares = [{"name": "Oeste", "value": "50"}, {"name": "Sur", "value": "50"}]
            self.assertEqual(self.op(PERIOD, code=periods[name], name=name, mode=mode, value=value, shares=shares), {"FINISHED"}, name)
        self.assertEqual(self.op(FILL, name="Relleno 1", kind="FILL", period=periods["1-2"], surface=FINAL), {"FINISHED"})
        self.assertEqual(self.op(FILL, name="Escombrera 1", kind="DUMP", period=periods["3-5"], surface=FINAL), {"FINISHED"})
        return code, periods

    def profile_code(self) -> str:
        with self.project.read() as conn:
            return next(code for code, name in self.profiles.profile_names(conn).items() if name == BENCH)

    # --- a: las órdenes y el panel ------------------------------------------------------------------

    def test_a_the_stages_order_and_the_six_internal_ones_are_real_classes_and_the_panel_is_registered(self) -> None:
        """RF-022-28: «Plan de avances…» y las seis órdenes internas son clases reales (no provisionales) de ``bl.ops.res_plan`` con su ``bl_idname``; las internas no tienen entrada de menú; el panel está
        registrado en la barra N, pestaña «Planificación»; «Avances por periodo…» y «Exportar el plan…» ya son clases reales de ``bl.ops.res_plan_advances`` (T43)."""
        cat = self.commands.catalog()
        for idname in (STAGES, *INTERNAL):
            with self.subTest(orden=idname):
                cls = self.cls_of(idname)
                self.assertFalse(self.commands.is_provisional(cls))
                self.assertIn(cls, self.edit.classes)
                self.assertEqual(cls.bl_idname, idname)
                self.assertTrue(cls.poll(bpy.context))
        for idname in INTERNAL:
            self.assertEqual(cat.commands[idname].kind, "internal", idname)
        for idname in ("geoblender.res_compute_advances", "geoblender.res_export_plan_csv"):
            self.assertFalse(self.commands.is_provisional(self.cls_of(idname)), idname)
        self.assertEqual(len(self.edit.classes), 7, "«Plan de avances…» y las seis del plan (T42)")
        self.assertEqual(len(self.res_plan.classes), 5, "las cinco de las fases y los vértices (T40, T41): no cambian")
        panel = getattr(bpy.types, self.panels.PLAN_PANEL)
        self.assertTrue(panel.is_registered)
        self.assertEqual((panel.bl_space_type, panel.bl_region_type, panel.bl_category, panel.bl_label), ("VIEW_3D", "UI", "Planificación", "Plan de avances"))
        self.assertTrue(self.commands.is_available(STAGES))

    # --- b: crear un plan desde las órdenes internas -------------------------------------------------

    def test_b_a_plan_with_three_periods_two_fronts_and_a_fill_and_a_dump_is_saved_as_the_domain_reads_it(self) -> None:
        """RF-022-08, RF-022-10, RF-022-15: creado desde las órdenes internas (tres periodos «por duración», «por objetivo» y «el resto», dos frentes al 50 / 50, un relleno y una escombrera), lo guardado es lo
        que lee ``plan_store.read_plan``: la fecha, la producción, la restauración, cada periodo con su modo, cada frente con su dominio, su modo, su azimut, su capa, su perfil y su superficie, los repartos, y
        el relleno y la escombrera; y el panel enseña los mismos nombres."""
        code, periods = self.full_plan()
        plan = self.stored(code)
        self.assertEqual((plan.start_date, plan.production_t, plan.production_m3, plan.magnitude), ("2027-01-01", 100000.0, None, None), "la magnitud por defecto no se escribe")
        self.assertEqual((plan.restore_lag_m, plan.restore_angle_deg, plan.turn_radius_m), (50.0, 45.0, 7.5))
        self.assertEqual([(item.name, item.mode, item.years, item.target_t) for item in plan.periods],
                         [("1-2", "years", 2.0, None), ("3-5", "target", None, 250000.0), ("Resto", "rest", None, None)])
        oeste, sur = plan.fronts
        phases = self.phases()
        self.assertEqual((oeste.name, oeste.domain, oeste.mode, oeste.azimuth_deg, oeste.start, oeste.final), ("Oeste", tuple(phases[:2]), "azimuth", 270.0, STARTS, FINAL))
        self.assertEqual((sur.name, sur.domain, sur.azimuth_deg, oeste.profile, sur.profile), ("Sur", tuple(phases[2:4]), 180.5, self.profile_code(), self.profile_code()))
        for period in periods.values():
            self.assertEqual((oeste.shares[period], sur.shares[period]), (50.0, 50.0))
        self.assertEqual([(item.name, item.kind, item.period, item.surface) for item in plan.fills],
                         [("Relleno 1", "fill", periods["1-2"], FINAL), ("Escombrera 1", "dump", periods["3-5"], FINAL)])
        plan.validate()
        shown = self.view()
        self.assertEqual((shown.plan_code, [item.name for item in shown.plans if item.code == code][0].startswith("Plan oeste")), (code, True))
        self.assertEqual(list(self.rows("plan_periods")), ["1-2", "3-5", "Resto"])
        self.assertEqual(list(self.rows("plan_fronts")), ["Oeste", "Sur"])
        self.assertEqual(list(self.rows("plan_fills")), ["Relleno 1", "Escombrera 1"])
        self.assertIn("Por duración", self.rows("plan_periods")["1-2"].detail)
        self.assertIn("Por objetivo", self.rows("plan_periods")["3-5"].detail)
        self.assertIn("El resto", self.rows("plan_periods")["Resto"].detail)
        end = pdata.end_date_by_hand(datetime.date(2027, 1, 1), 2.0, 365.25)
        self.assertIn(f"hasta el {end.isoformat()}", self.rows("plan_periods")["1-2"].detail, "la fecha de fin, CALCULADA con los 365,25 días del año: 2 años desde el 2027-01-01")
        self.assertIn("Por azimut: 270,00°", self.rows("plan_fronts")["Oeste"].detail)
        self.assertIn("Relleno · 1-2", self.rows("plan_fills")["Relleno 1"].detail)
        self.assertIn("Escombrera · 3-5", self.rows("plan_fills")["Escombrera 1"].detail)

    def test_b2_an_order_without_a_window_reads_the_plan_and_writes_nothing_and_a_dialog_cancelled_writes_nothing(self) -> None:
        """RF-022-28, UI-16, UI-18: «Plan de avances…» lee el plan en la vista y **no escribe nada**; abrir cada diálogo y cancelarlo (sin ejecutar) deja las tablas, los parámetros y las operaciones como
        estaban; cada diálogo dice el motivo si no se puede (versión no editable) y no se abre."""
        self.full_plan()
        before = self.digest()
        self.assertEqual(self.op("res_edit_stages"), {"FINISHED"})
        self.opened.assert_called_once_with(self.panels.PLAN_PANEL)
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog, invoke_confirm=dialog))
        said: list[str] = []
        for name in DIALOG_CLASSES:
            with self.subTest(dialogo=name):
                cls = self.cls_of(name)
                self.assertEqual(cls.invoke(self.fake(name, report=lambda kind, text: said.append(text)), context, None), {"RUNNING_MODAL"}, said)
        self.assertEqual(dialog.call_count, len(DIALOG_CLASSES))
        self.assertEqual(self.digest(), before, "abrir un diálogo y cancelarlo no escribe nada")

    # --- c y d: lo que el dominio rechaza ------------------------------------------------------------

    def refuse(self, order: str, /, **values: Any) -> str:
        """Lo que dice una orden que se rechaza (desde un guion, ``bpy.ops`` lanza ``RuntimeError`` con el informe de error)."""
        with self.assertRaises(RuntimeError) as caught:
            self.op(order, **values)
        return str(caught.exception)

    def small_plan(self) -> str:
        """Un plan con un periodo «por duración» y un frente (con el 100 % del periodo): para añadirle otro periodo sin su reparto."""
        code = self.new_plan(f"Pequeño {self.counter + 1}")
        self.assertEqual(self.op(PRODUCTION, part="PRODUCTION", start_date="2027-01-01", magnitude="T", production="1000"), {"FINISHED"})
        self.assertEqual(self.op(PERIOD, name="A1", mode="YEARS", value="1"), {"FINISHED"})
        rows = [{"name": self.phases()[0], "chosen": True}]
        self.assertEqual(self.op(FRONT, name="Único", domain=rows, mode="DISTANCE", start=STARTS, profile=self.profile_code(), final=FINAL), {"FINISHED"})
        self.assertEqual(self.stored(code).fronts[0].shares, {self.stored(code).periods[0].code: 100.0}, "el único reparto que mantiene la suma")
        return code

    def test_c_shares_that_do_not_add_up_to_100_are_rejected_with_the_period_and_the_sum_and_nothing_is_written(self) -> None:
        """RF-022-10: el reparto de un periodo que no suma 100 % (60 + 60, 50 + 40) se rechaza nombrando **el periodo y la suma** y no escribe nada (las tablas, los parámetros y las operaciones, como estaban);
        un periodo nuevo con frentes, sin su reparto, también (suma 0); el texto dice qué hacer, sin la clave del parámetro, en español y en inglés."""
        _code, periods = self.full_plan()
        before = self.digest()
        for first, second, total in (("60", "60", "120"), ("50", "40", "90")):
            with self.subTest(reparto=(first, second)):
                text = self.refuse(PERIOD, code=periods["1-2"], name="1-2", mode="YEARS", value="2", shares=[{"name": "Oeste", "value": first}, {"name": "Sur", "value": second}])
                self.assertIn("«1-2»", text)
                self.assertIn(f"{total} %", text)
                self.assertIn("Corríjalos", text)
                self.assertEqual(us.violations(text.removeprefix("Error: ")), [], text)
                self.assertEqual(self.digest(), before)
        self.i18n.set_language("en")
        text = self.refuse(PERIOD, code=periods["1-2"], name="1-2", mode="YEARS", value="2", shares=[{"name": "Oeste", "value": "60"}, {"name": "Sur", "value": "60"}])
        self.assertIn("«1-2»", text)
        self.assertIn("120 %", text)
        self.i18n.set_language("es")
        self.assertEqual(self.digest(), before)
        self.small_plan()
        before = self.digest()
        text = self.refuse(PERIOD, name="A2", mode="YEARS", value="3")
        self.assertIn("«A2»", text)
        self.assertIn("suman 0 %", text)
        self.assertIn("99,99 %", self.refuse(PERIOD, name="A2", mode="YEARS", value="3", shares=[{"name": "Único", "value": "99,99"}]))
        self.assertEqual(self.digest(), before, "un periodo nuevo sin su reparto suma 0 %")
        self.assertEqual(self.op(PERIOD, name="A2", mode="YEARS", value="3", shares=[{"name": "Único", "value": "100"}]), {"FINISHED"})

    def test_d_overlapping_front_domains_are_rejected_with_both_fronts_and_the_phase_and_nothing_is_written(self) -> None:
        """RF-022-10: un frente con una fase que ya es de otro se rechaza nombrando los dos frentes y la fase, y no escribe nada."""
        self.full_plan()
        before = self.digest()
        phases = self.phases()
        reports: list[str] = []
        build = self.fake(FRONT, name="Norte", domain=[SimpleNamespace(name=phases[0], chosen=True), SimpleNamespace(name=phases[4], chosen=True)], mode="AZIMUTH", azimuth="0",
                          start=STARTS, profile=self.profile_code(), final=FINAL, report=lambda kind, text: reports.append(text))
        self.assertEqual(self.cls_of(FRONT).execute(build, bpy.context), {"CANCELLED"})
        self.assertEqual(self.digest(), before)
        self.assertEqual(len(reports), 1, reports)
        self.assertIn(f"«{phases[0]}»", reports[0])
        self.assertIn("«Oeste»", reports[0])
        self.assertIn("«Norte»", reports[0])

    def test_d2_a_front_needs_a_domain_a_name_and_a_period_needs_a_name_and_a_fill_a_class(self) -> None:
        """UI-09: lo que falta en un diálogo se dice con su campo y qué hacer, sin escribir nada."""
        self.full_plan()
        before = self.digest()
        reports: list[str] = []
        say = lambda kind, text: reports.append(text)  # noqa: E731
        self.assertEqual(self.cls_of(FRONT).execute(self.fake(FRONT, name="Este", domain=[SimpleNamespace(name="F1", chosen=False)], report=say), bpy.context), {"CANCELLED"})
        self.assertEqual(self.cls_of(PERIOD).execute(self.fake(PERIOD, name="  ", report=say), bpy.context), {"CANCELLED"})
        self.assertEqual(self.cls_of(FILL).execute(self.fake(FILL, name="Relleno 9", kind="—", report=say), bpy.context), {"CANCELLED"})
        self.assertEqual(reports, ["Elija al menos una fase para el dominio del frente", "Escriba el nombre del periodo", "Elija la clase: un relleno del hueco o una escombrera"])
        self.assertEqual(self.digest(), before)

    def test_d3_a_front_dialog_without_a_partition_says_so_before_saving_and_with_phases_it_does_not(self) -> None:
        """RF-022-10, UI-13, UI-16, UI-19 (A-8): con la lista de fases vacía (la versión no tiene partición) el diálogo del frente lo dice **antes** de «Guardar», con su causa y dónde definirlas (el
        camino del menú, no una clave), como aviso, en español y en inglés; con fases, no sale; y guardar sin ninguna se rechaza con la misma causa y no escribe nada."""
        self.full_plan()
        where = {"es": "Planificación ▸ Fases ▸ Definir fases…", "en": "Scheduling ▸ Phases ▸ Define phases…"}
        for language, cause in (("es", "No hay fases en esta versión"), ("en", "There are no phases in this version")):
            self.i18n.set_language(language)
            empty = self.drawn_dialog(FRONT, domain=[], mode="AZIMUTH")
            warned = [item for item in empty.items if item.kind == "label" and item.alert]
            text = " ".join(item.text for item in warned)
            with self.subTest(idioma=language):
                self.assertIn(cause, text)
                self.assertIn(where[language], text)
                self.assertEqual(us.violations(text), [], text)
                full = self.drawn_dialog(FRONT, mode="AZIMUTH")
                self.assertNotIn(cause, " ".join(full.texts()), "con fases, ningún aviso")
        self.i18n.set_language("es")
        before = self.digest()
        reports: list[str] = []
        build = self.fake(FRONT, name="Este", domain=[], mode="AZIMUTH", azimuth="0", report=lambda kind, text: reports.append(text))
        self.assertEqual(self.cls_of(FRONT).execute(build, bpy.context), {"CANCELLED"})
        self.assertEqual(len(reports), 1, reports)
        self.assertIn("No hay fases en esta versión", reports[0])
        self.assertIn("Planificación ▸ Fases ▸ Definir fases…", reports[0])
        self.assertEqual(self.digest(), before)

    # --- T68: lo que dejó atascada a una persona en el ensayo de CE-022-09 (E-1, E-2, E-3, E-4) ----------------

    FRONT_LAYER = "gis_fea_arranque_ff"

    def front_layer(self) -> str:
        """Una capa de líneas de arranque con el campo «frente» (valores «f1» y «f2», como la del ensayo); se escribe una vez para toda la clase."""
        if not getattr(type(self), "front_layer_written", False):
            line_one = ((_absolute(np.array([[0.0, 100.0], [0.0, 160.0]])),),)
            line_two = ((_absolute(np.array([[40.0, 100.0], [40.0, 160.0]])),),)
            type(self).write_layer(self.FRONT_LAYER, "line", (line_one, line_two), (("frente", "TEXT"), ("nota", "TEXT")), (("f1", "oeste de A"), ("f2", "oeste de B")))
            type(self).front_layer_written = True
        return self.FRONT_LAYER

    def test_d4_the_front_dialog_shows_the_code_of_the_front_and_warns_before_calculating_that_the_start_layer_does_not_have_it(self) -> None:
        """RF-022-10, UI-03, UI-09, UI-13 (T68, hallazgo E-3): el diálogo del frente **enseña su código** («Código: frente_1»: el valor que debe tener el campo «frente» de la capa de arranque; nace del
        nombre y no cambia) y, al elegir una capa cuyo campo «frente» no tiene ni el código ni el nombre, **avisa una vez** con el valor que busca y los que la capa tiene (antes de calcular); con el
        nombre «f1» o el código ya escrito en la capa, no avisa; una capa sin campo «frente» no avisa; en español y en inglés, sin claves (el código es un dato que se teclea, no una clave interna)."""
        layer = self.front_layer()
        self.new_plan("Código del frente")
        self.panels.refresh_plan(self.project)
        for language, code, warning in (("es", "Código: frente_1", "Ningún elemento de la capa «arranque_ff»"), ("en", "Code: frente_1", "No feature of the layer «arranque_ff»")):
            self.i18n.set_language(language)
            drawn = self.drawn_dialog(FRONT, name="Frente 1", start=layer, mode="AZIMUTH")
            text = " ".join(drawn.texts())
            with self.subTest(idioma=language):
                self.assertIn(code, text)
                self.assertEqual(text.count(warning), 1, "el aviso, una vez (UI-09)")
                alerts = " ".join(item.text for item in drawn.items if item.kind == "label" and item.alert)
                for needed in ("«frente»", "«frente_1»", "«Frente 1»", "«f1»", "«f2»"):
                    self.assertIn(needed, alerts)
                self.assertNotIn("gis_fea_", text)
        self.i18n.set_language("es")
        for name in ("f1", "F2"):
            self.assertNotIn("Ningún elemento", " ".join(self.drawn_dialog(FRONT, name=name, start=layer, mode="AZIMUTH").texts()), f"con el nombre «{name}» la capa lo encuentra")
        self.assertNotIn("Ningún elemento", " ".join(self.drawn_dialog(FRONT, name="Frente 1", start=STARTS, mode="AZIMUTH").texts()), "una capa sin campo «frente» es de un solo frente")
        self.assertNotIn("Ningún elemento", " ".join(self.drawn_dialog(FRONT, name="Frente 1", start="—", mode="AZIMUTH").texts()), "sin capa elegida no hay qué avisar")
        self.assertIn("Código: oeste", " ".join(self.drawn_dialog(FRONT, code="oeste", name="Frente del oeste", start=layer, mode="AZIMUTH").texts()), "un frente que ya existe enseña el suyo, que no cambia con el nombre")

    def test_d5_the_front_row_of_the_panel_shows_its_code(self) -> None:
        """RF-022-10, UI-03 (T68, hallazgo E-3): la ficha de cada frente del panel dice su código («Código: oeste»), en español y en inglés."""
        self.full_plan()
        self.assertIn("Código: oeste", self.rows("plan_fronts")["Oeste"].info)
        self.i18n.set_language("en")
        self.panels.refresh_plan(self.project)
        self.assertIn("Code: oeste", self.rows("plan_fronts")["Oeste"].info)

    def test_d5b_a_front_dialog_without_bench_profiles_says_where_to_create_them(self) -> None:
        """RF-022-10, UI-13, UI-34 (T68, hallazgo E-1): el diálogo del frente **sin ningún perfil de banco** dice, visible y no solo en el tooltip, «No hay perfiles de banco: créelos en Diseño ▸
        Perfiles de banco…» (en los dos idiomas); con perfiles, no sale."""
        self.new_plan("Sin perfiles")
        choices = self.panels.choices()

        def drawn(*, without: bool) -> FakeLayout:
            fake = self.fake(FRONT, mode="AZIMUTH")  # (leer las fases vuelve a leer las listas: los perfiles se vacían después)
            choices.profiles = [("—", "—", "no hay")] if without else choices.profiles
            self.cls_of(FRONT).draw(fake, bpy.context)
            return fake.layout

        for language, said in (("es", "No hay perfiles de banco: créelos en Diseño ▸ Perfiles de banco…"), ("en", "There are no bench profiles: create them in Design ▸ Bench profiles…")):
            self.i18n.set_language(language)
            layout = drawn(without=True)
            warned = " ".join(item.text for item in layout.items if item.kind == "label" and item.alert)
            with self.subTest(idioma=language):
                self.assertIn(said, warned)
                self.assertEqual(us.violations(warned), [], warned)
        self.i18n.set_language("es")
        self.panels.refresh_plan(self.project)
        self.assertNotIn("No hay perfiles de banco", " ".join(drawn(without=False).texts()), "con perfiles, ningún aviso")

    def test_d6_the_panel_counts_and_names_what_is_missing_to_calculate_including_the_restoration(self) -> None:
        """RF-022-08, RF-022-16, D-7, UI-08, UI-09 (T68, hallazgo E-2): el aviso del panel cuenta y **nombra** lo que falta de verdad para calcular (los rótulos de la caja «Producción y restauración»:
        la fecha y la producción) y, en otro aviso, lo que se necesita **además con una superficie restaurada** (el retraso y el ángulo: antes no se contaban); el radio de revuelta no se cuenta
        (sin él se calcula). Con todo declarado, ningún aviso de faltas, y el aviso de lo que falta se dice **una vez** y sin claves."""
        self.new_plan("Plan sin nada")
        notes = [self.thin(item.name) for item in self.view().plan_notes]
        missing = [text for text in notes if text.startswith("Para calcular los avances faltan")]
        self.assertEqual(len(missing), 1, notes)
        self.assertIn("faltan 2 valores", missing[0])
        for needed in ("Fecha de inicio del plan", "Producción anual del plan, en toneladas"):
            self.assertIn(needed, missing[0])
        self.assertNotIn("Retraso", missing[0], "la restauración es otro aviso: sin superficie restaurada no se pide")
        restoration = [text for text in notes if text.startswith("Con una superficie restaurada")]
        self.assertEqual(len(restoration), 1, notes)
        for needed in ("Retraso de la restauración progresiva", "Ángulo de transición de la restauración", "Producción y restauración ▸ Restauración…"):
            self.assertIn(needed, restoration[0])
        self.assertNotIn("Radio de revuelta", restoration[0], "el radio de revuelta no hace falta para calcular")
        for text in (missing[0], restoration[0]):
            self.assertEqual(us.violations(text), [], text)
        self.i18n.set_language("en")
        self.panels.refresh_plan(self.project)
        english = " ".join(self.thin(item.name) for item in self.view().plan_notes)
        self.assertIn("there are still 2 values", english)
        self.assertIn("Lag of the progressive restoration", english)
        self.i18n.set_language("es")
        self.full_plan()
        notes = [self.thin(item.name) for item in self.view().plan_notes]
        self.assertEqual([text for text in notes if text.startswith(("Para calcular los avances falta", "Con una superficie restaurada"))], [], "un plan completo no avisa de faltas")

    def test_d7_the_surface_lists_of_the_plan_do_not_offer_a_grid_of_codes(self) -> None:
        """RF-022-11, UI-04 (T68, hallazgo E-4): las listas de superficie final y de relleno o escombrera del plan **no ofrecen** la rejilla de máscara de códigos de las restricciones (``gis_msk_…``:
        1 dentro, bits; no es una superficie de cotas), y sí las demás rejillas."""
        offered = [SimpleNamespace(name="gis_msk_v01", revision=None), SimpleNamespace(name=FINAL, revision=None), SimpleNamespace(name=START, revision=None)]
        with mock.patch.object(_module("reserves.surfaces"), "surface_choices", return_value=tuple(offered)):
            self.panels.refresh_plan(self.project)
        names = [item[0] for item in self.panels.choices().surfaces]
        self.assertEqual(names, [FINAL, START])
        self.panels.refresh_plan(self.project)

    # --- e y f: el tipo de cada cifra ------------------------------------------------------------------

    def test_e_every_figure_has_its_type_and_the_only_defaults_are_the_ones_of_the_spec(self) -> None:
        """RF-008-01, UI-03, UI-21: cada cifra del panel lleva su tipo a la vista: lo escrito, HIPÓTESIS (el valor por defecto del origen es el seguro) con su unidad y el formato de su magnitud; la magnitud, el año de
        cálculo y la tolerancia, ADOPTADOS «sin confirmar» (D-4, D-5, D-19: ninguna otra cifra tiene valor por defecto); el aviso se dice **una vez** (UI-09)."""
        code, _periods = self.full_plan()
        lines = [self.thin(item.name) for item in self.view().plan_values]
        by_label = {line.split(":")[0]: line for line in lines}
        self.assertEqual(len(lines), 6)
        self.assertIn("2027-01-01 [HIP]", by_label["Fecha de inicio del plan"])
        self.assertIn("100 000 t/año [HIP]", by_label["Producción anual del plan, en toneladas"])
        self.assertIn("50 m [HIP]", by_label["Retraso de la restauración progresiva"])
        self.assertIn("45 ° [HIP]", by_label["Ángulo de transición de la restauración"])
        self.assertIn("7,5 m [HIP]", by_label["Radio de revuelta de las pistas"])
        self.assertTrue(any(line.endswith("t [ADO] sin confirmar") for line in lines), lines)
        advanced = [item.name for item in self.view().plan_advanced_values]
        self.assertEqual(len(advanced), 2)
        self.assertTrue(any("365,25 d [ADO] sin confirmar" in line for line in advanced), advanced)
        self.assertTrue(any("0,5 % [ADO] sin confirmar" in line for line in advanced), advanced)
        notes = [item.name for item in self.view().plan_notes]
        self.assertEqual(len([text for text in notes if text.startswith("Cada cifra enseña su tipo")]), 1, "el aviso, una vez")
        # lo que no se ha escrito no tiene valor por defecto: solo lo declarado entra en el proyecto
        store = self.params.ParameterStore(self.project)
        with self.project.read() as conn:
            self.assertIsNone(store.get(self.res_params.plan_key(code, "production_m3"), version=self.v01.uid, conn=conn))
            self.assertIsNone(store.get(self.res_params.plan_key(code, "days_per_year"), version=self.v01.uid, conn=conn))
            self.assertIsNone(store.get(self.res_params.plan_key(code, "tolerance_pct"), version=self.v01.uid, conn=conn))
            self.assertIsNone(store.get(self.res_params.plan_key(code, "magnitude"), version=self.v01.uid, conn=conn))
        plan = self.stored(code)
        self.assertEqual((plan.effective_magnitude, plan.effective_days_per_year, plan.effective_tolerance_pct), ("t", 365.25, 0.5))
        # un plan nuevo, sin nada: cada cifra sin valor se dice HIPÓTESIS; ninguna lleva un valor que empuje
        self.new_plan("Vacío")
        empty = {item.name.split(":")[0]: item.name for item in self.view().plan_values}
        for label in ("Fecha de inicio del plan", "Producción anual del plan, en toneladas", "Retraso de la restauración progresiva"):
            self.assertIn("sin valor [HIP]", empty[label], label)

    def test_e2_what_is_written_is_a_parameter_of_the_active_version_with_its_origin_and_history(self) -> None:
        """RF-008-01, RF-009-24, UI-29: cada valor escrito es un parámetro de **la versión activa** (no del proyecto) con su tipo, su origen y su motivo; el origen sale de la caja «Origen de los valores» del panel
        (un solo sitio): por defecto HIPÓTESIS decidida por quien escribe; con «Adoptado» y una fuente, ADOPTADO con ella; cambiar un valor es un ``change`` con su historial."""
        code = self.new_plan("Origen")
        shown = self.view()
        shown.origin_kind, shown.origin_source, shown.origin_by, shown.origin_reason = "ADOPTED", "Contrato 2026", "Propiedad", "Plan de explotación"
        edits = self.edit_operations()
        self.assertEqual(self.op(PRODUCTION, part="PRODUCTION", start_date="2027-03-01", magnitude="T", production="80000"), {"FINISHED"})
        self.assertEqual(self.edit_operations(), edits + 1, "cada edición es una operación res.edit_plan")
        store = self.params.ParameterStore(self.project)
        key = self.res_params.plan_key(code, "production_t")
        with self.project.read() as conn:
            own = store.get(key, version=self.v01.uid, conn=conn)
            self.assertIsNone(store.get(key, conn=conn), "no es del proyecto")
        self.assertEqual((own.value, str(own.kind), own.decided_by, own.source), (80000.0, "ADOPTADO", "Propiedad", "Contrato 2026"))
        self.assertIn("80 000 t/año [ADO]", self.thin(" ".join(item.name for item in self.view().plan_values)))
        shown.origin_kind = "ASSUMPTION"
        self.assertEqual(self.op(PRODUCTION, part="PRODUCTION", start_date="2027-03-01", magnitude="T", production="90000"), {"FINISHED"})
        with self.project.read() as conn:
            own = store.get(key, version=self.v01.uid, conn=conn)
        self.assertEqual((own.value, str(own.kind)), (90000.0, "HIPÓTESIS"))
        self.assertGreaterEqual(own.rev, 2, "un cambio con su historial")

    def test_f_the_year_and_the_tolerance_are_folded_and_the_dialog_keeps_them_folded_unless_they_have_a_value(self) -> None:
        """UI-02: el año de cálculo y la tolerancia de calibración están **plegados** en el panel (sus líneas no se dibujan) y en el diálogo de la producción (no se ven sus campos hasta desplegar o hasta que
        tienen valor); la cota de referencia del frente, plegada en su diálogo."""
        self.full_plan()
        shown = self.view()
        shown.show_plan_figures = True  # lo avanzado está en la sección de las cifras (T59)
        shown.show_plan_advanced = False
        folded = " ".join(self.drawn_panel().texts())
        self.assertNotIn("365,25", folded)
        self.assertNotIn("Tolerancia", folded)
        shown.show_plan_advanced = True
        unfolded = " ".join(self.drawn_panel().texts())
        self.assertIn("365,25 d [ADO] sin confirmar", unfolded)
        self.assertIn("0,5 % [ADO] sin confirmar", unfolded)
        production = self.drawn_dialog(PRODUCTION, part="PRODUCTION").texts()
        self.assertNotIn("Días por año", production)
        self.assertNotIn("Tolerancia de calibración (%)", production)
        self.assertIn("Días por año", self.drawn_dialog(PRODUCTION, part="PRODUCTION", show_advanced=True).texts())
        self.assertIn("Días por año", self.drawn_dialog(PRODUCTION, part="PRODUCTION", days="360").texts(), "no se esconde lo escrito")
        self.assertNotIn("Cota de referencia (m)", self.drawn_dialog(FRONT).texts())
        self.assertIn("Cota de referencia (m)", self.drawn_dialog(FRONT, show_advanced=True).texts())

    def test_f2_the_default_year_and_tolerance_are_not_written_unless_the_person_types_them(self) -> None:
        """D-5, D-19, UI-21: guardar la producción con el año y la tolerancia vacíos no escribe ninguno (siguen ADOPTADOS «sin confirmar»); con valor, se escriben con su tipo."""
        code = self.new_plan("Año")
        self.assertEqual(self.op(PRODUCTION, part="PRODUCTION", start_date="2027-01-01", magnitude="T", production="1000", days="", tolerance=""), {"FINISHED"})
        self.assertEqual((self.stored(code).days_per_year, self.stored(code).tolerance_pct), (None, None))
        self.assertEqual(self.op(PRODUCTION, part="PRODUCTION", start_date="2027-01-01", magnitude="T", production="1000", days="365", tolerance="1,5"), {"FINISHED"})
        plan = self.stored(code)
        self.assertEqual((plan.days_per_year, plan.tolerance_pct), (365.0, 1.5))
        self.assertTrue(any("365 d [HIP]" in item.name for item in self.view().plan_advanced_values))

    # --- g: la versión no editable -------------------------------------------------------------------

    def test_g_with_a_version_that_cannot_be_edited_the_lists_show_and_the_buttons_are_disabled_with_the_reason(self) -> None:
        """RF-022-28, UI-13: con la versión activa SUPERADO, el panel enseña los planes y sus listas, y «Añadir», «Editar…», «Quitar» y los botones de la producción salen **desactivados** con su motivo, una vez;
        los diálogos no se abren y dicen el motivo."""
        self.full_plan()
        self.panels.refresh_plan(self.project)
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE gb_version SET status = 'VIGENTE' WHERE uid = ?", (self.v02.uid,))
            conn.execute("UPDATE gb_version SET status = 'SUPERADO', reason_closed = ? WHERE uid = ?", (REASON, self.v02.uid))
        self.set_active(self.v02)
        self.addCleanup(self.set_active, self.v01)
        self.panels.refresh_plan(self.project)
        reason = "V02 está en estado SUPERADO: cree una versión nueva a partir de ella"
        layouts = self.drawn_sections()
        for layout in layouts:
            self.assertEqual(" ".join(layout.texts()).count("SUPERADO"), 1, "el motivo, una vez")
            self.assertIn(reason, " ".join(layout.texts()))
            buttons = [item for item in layout.items if item.kind == "operator"]
            self.assertGreaterEqual(len(buttons), 5)
            for item in buttons:
                self.assertFalse(item.enabled, item.text)
        self.assertEqual([len(layout.of_kind("template_list")) for layout in layouts], [2, 2, 2, 1], "las listas se ven aunque no se puedan editar")
        self.assertEqual(sum(1 for layout in layouts for item in layout.items if item.kind == "operator"), 6 * 3 + 5)
        for name in DIALOG_CLASSES:
            cls = self.cls_of(name)
            with self.subTest(dialogo=name), mock.patch.object(cls, "poll_message_set") as told:
                self.assertFalse(cls.poll(bpy.context))
                told.assert_called_once_with(reason)
        said: list[str] = []
        self.assertEqual(self.cls_of(PERIOD).invoke(self.fake(PERIOD, report=lambda kind, text: said.append(text)), SimpleNamespace(window=None), None), {"CANCELLED"})
        self.assertEqual(said, [reason])

    def test_g2_the_enabled_panel_has_every_list_and_every_button_and_the_buttons_open_the_dialog_of_their_row(self) -> None:
        """RF-022-08, RF-022-10, RF-022-15, UI-04, UI-29: con la versión editable, el panel tiene las tres listas con sus filas, «Añadir», «Editar…» y «Quitar» activos, cada «Editar…» con el código de **su
        fila** y la caja «Producción y restauración» con sus dos botones; el nombre de lo que se ve es el de la persona, nunca su código."""
        code, periods = self.full_plan()
        layouts = self.drawn_sections()
        self.assertEqual([[item.options.get("rows") for item in layout.of_kind("template_list")] for layout in layouts], [[self.panels.PLAN_ROWS] * 2] * 3 + [[self.panels.PLAN_ROWS]],
                         "los planes y, de cada sección, su lista (la de las cifras no tiene)")
        edits: dict[str, list[Any]] = {}
        for index, layout in enumerate(layouts):
            for item in layout.items:
                if item.kind != "operator" or not item.target.startswith("geoblender.res_"):
                    continue
                if index and (item.target == f"geoblender.{PLAN}" or (item.target == f"geoblender.{REMOVE}" and item.properties.kind == "PLAN")):
                    continue  # la caja de los planes sale en cada sección: se cuenta una vez
                edits.setdefault(item.target, []).append(item)
        for idname, expected in ((f"geoblender.{PERIOD}", 2), (f"geoblender.{FRONT}", 2), (f"geoblender.{FILL}", 2), (f"geoblender.{PLAN}", 2), (f"geoblender.{PRODUCTION}", 2),
                                 (f"geoblender.{REMOVE}", 4)):
            self.assertEqual(len(edits[idname]), expected, idname)
            for item in edits[idname]:
                self.assertTrue(item.enabled, f"{idname}: {item.text}")
        shown = self.view()
        shown.period_index = 1
        periods_open = self.drawn_sections()[0]
        change = [item for item in periods_open.items if item.target == f"geoblender.{PERIOD}" and item.text == "Editar…"][0]
        self.assertEqual(change.properties.code, periods["3-5"])
        remove = [item for item in periods_open.items if item.target == f"geoblender.{REMOVE}" and item.properties.kind == "PERIOD"][0]
        self.assertEqual((remove.properties.code, remove.icon), (periods["3-5"], "TRASH"), "lo destructivo, con su icono y su texto")
        self.assertEqual([item.properties.part for item in edits[f"geoblender.{PRODUCTION}"]], ["PRODUCTION", "RESTORATION"])
        self.assertEqual(code, shown.plan_code)

    # --- h e i: caben y no se cortan -------------------------------------------------------------------

    def drawn_dialog(self, order: str, /, **values: Any) -> FakeLayout:
        cls = self.cls_of(order)
        fake = self.fake(order, **values)
        cls.draw(fake, bpy.context)
        return fake.layout

    def drawn_panel(self, *, popover: bool = False) -> FakeLayout:
        layout = FakeLayout()
        owner = SimpleNamespace(layout=layout, is_popover=popover)
        self.panels.GEOBLENDER_PT_res_plan.draw(owner, SimpleNamespace(region=None))
        return layout

    def drawn_sections(self, *, popover: bool = False) -> list[FakeLayout]:
        """El panel una vez con cada sección abierta (periodos, frentes, rellenos y cifras); al acabar, el panel como se abre (la de los periodos)."""
        shown = self.view()
        found = []
        for name in self.SECTIONS:
            setattr(shown, name, True)
            found.append(self.drawn_panel(popover=popover))
        shown.show_plan_periods = True
        return found

    def fake(self, order: str, /, **values: Any) -> Any:
        """El operador de mentira con las propiedades del diálogo en su valor por defecto y lo que se dé."""
        cls = self.cls_of(order)
        phases = Collection(SimpleNamespace(name=phase, chosen=index < 2, value="") for index, phase in enumerate(self.phases()))
        shown = {"code": "", "name": "Nombre", "mode": "—", "value": "", "shares": Collection([SimpleNamespace(name="Oeste", value="50", chosen=False), SimpleNamespace(name="Sur", value="50", chosen=False)]), "domain": phases,
                 "domain_index": 0, "azimuth": "", "start": "—", "profile": "—", "final": "—", "z_ref": "", "show_advanced": False, "kind": "—", "period": "—", "surface": "—",
                 "part": "PRODUCTION", "start_date": "", "magnitude": "T", "production": "", "days": "", "tolerance": "", "lag": "", "angle": "", "radius": "", "_magnitude": "t", "_code": "plan"}
        properties = values.pop("properties", SimpleNamespace(is_property_set=lambda prop: False))
        report = values.pop("report", lambda kind, text: None)
        for prop in ("shares", "domain"):
            if prop in values:
                values[prop] = Collection(values[prop])
        return operator_self(cls, report=report, properties=properties, **{**shown, **values})

    def tall(self, layout: FakeLayout) -> int:
        """La altura del diálogo con el modelo compartido más las filas de cada lista (``template_list``: el modelo no las cuenta)."""
        return dh.height(layout) + sum(int(item.options.get("rows", 0)) * dh.FIELD_PX for item in layout.of_kind("template_list"))

    def fields_per_box(self, layout: FakeLayout) -> dict[int, int]:
        boxes: dict[int, int] = {}
        for item in layout.items:
            if item.kind in ("prop", "template_list") and item.layout is not None and item.target != "show_advanced":  # el pliegue no es un campo
                boxes[id(item.layout)] = boxes.get(id(item.layout), 0) + 1
        return boxes

    def all_dialogs(self, *, advanced: bool = False) -> list[tuple[str, FakeLayout]]:
        extra = {"show_advanced": advanced}
        return [(name + suffix, self.drawn_dialog(name, **extra, **values)) for name, suffix, values in (
            (PLAN, "", {}), (PERIOD, " (por duración)", {"mode": "YEARS"}), (PERIOD, " (por objetivo)", {"mode": "TARGET"}), (FRONT, " (azimut)", {"mode": "AZIMUTH"}),
            (FRONT, " (sin fases)", {"mode": "AZIMUTH", "domain": []}), (FRONT, " (distancia)", {"mode": "DISTANCE"}), (FILL, "", {}), (PRODUCTION, " (producción)", {"part": "PRODUCTION"}), (PRODUCTION, " (restauración)", {"part": "RESTORATION"}))]

    def test_h_every_dialog_has_at_most_seven_fields_and_fits_1920_by_1001_at_the_three_scales(self) -> None:
        """UI-01, UI-02: cada diálogo (por modo y plegado o desplegado), con el modelo de alturas compartido más las filas de sus listas, mide menos de 1001 px a 1,0, 1,25 y 1,5556; tiene ≤ 7 campos **por
        diálogo** plegado y ≤ 7 por cuadro desplegado; el reparto del periodo tiene una fila por frente."""
        self.full_plan()
        width = self.edit.DIALOG_WIDTH
        for advanced in (False, True):
            for name, layout in self.all_dialogs(advanced=advanced):
                with self.subTest(dialogo=name, avanzado=advanced):
                    self.assertEqual(dh.misfits(self.tall(layout), width), [], f"{name}: {self.tall(layout)} px")
                    self.assertLessEqual(max(self.fields_per_box(layout).values()), 7)
                    if not advanced:
                        self.assertLessEqual(sum(self.fields_per_box(layout).values()), 7, "plegado: como mucho 7 campos en el diálogo")
        shares = self.drawn_dialog(PERIOD, mode="YEARS")
        self.assertEqual([item.target for item in shares.of_kind("prop")], ["name", "mode", "value", "value", "value"], "el nombre, el modo, la duración y un reparto por frente")

    def test_h2_the_panel_fits_the_sidebar_and_its_window_at_the_three_scales(self) -> None:
        """UI-01, UI-28: las filas de botones del panel caben en el ancho de la barra N a 1,0, 1,25 y 1,5556 (cada botón, con su texto, en su parte de la fila), en español y en inglés."""
        self.full_plan()
        width = self.labels.sidebar_width(SimpleNamespace(region=None))
        for language in ("es", "en"):
            self.i18n.set_language(language)
            self.panels.refresh_plan(self.project)
            for scale in SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    layouts = self.drawn_sections()
                rows: dict[int, list[Any]] = {}
                for item in (item for layout in layouts for item in layout.items):
                    if item.kind == "operator":
                        rows.setdefault(id(item.layout), []).append(item)
                for buttons in rows.values():
                    share = len(buttons) if buttons[0].layout.kind == "row" else 1  # en una fila se reparten el ancho; en una columna, cada uno tiene el entero
                    for item in buttons:
                        with self.subTest(idioma=language, escala=scale, boton=item.text):
                            self.assertLessEqual(self.labels.label_px(item.text, icon=item.icon != "NONE", scale=scale), width / share)

    TOPBAR_PX, STATUSBAR_PX = 60, 25
    """Lo que tapan, a escala 1,0, la barra superior (sus dos filas) y la de estado: la ventana del plan no debe llegar a ellas (H3-2). Es una **estimación** del modelo: la medida real, en pantalla (T61)."""
    SECTIONS = ("show_plan_periods", "show_plan_fronts", "show_plan_fills", "show_plan_figures")

    def window_room(self, scale: float) -> float:
        """La altura, en px a escala 1,0, de la ventana del panel a la escala efectiva ``scale``: la ventana de 1001 px menos la barra superior y la de estado."""
        return dh.WINDOW_PX / scale - (self.TOPBAR_PX + self.STATUSBAR_PX)

    @staticmethod
    def _line_of(layout: FakeLayout) -> int:
        """La fila (la más alta de las filas anidadas) en que está un botón: los botones de una misma línea miden lo que uno solo."""
        while layout.parent is not None and layout.parent.kind == "row":
            layout = layout.parent
        return id(layout)

    def panel_tall(self, layout: FakeLayout) -> int:
        """Lo que mide la ventana del panel (sin diálogo: ni título ni botones de confirmar): el modelo de alturas compartido (``tests/support/dialog_height.py``), más las filas de cada lista, **y contando una
        sola vez los botones de una misma fila** («Añadir», «Editar…» y «Quitar» miden 30 px, no 90: el modelo cuenta cada botón como una fila de un diálogo)."""
        lines: dict[int, int] = {}
        for item in layout.items:
            if item.kind == "operator" and item.layout is not None and item.layout.kind == "row":
                lines[self._line_of(item.layout)] = lines.get(self._line_of(item.layout), 0) + 1
        same_line = sum(count - 1 for count in lines.values()) * dh.BUTTON_PX
        return dh.height(layout) - dh.CHROME_PX - same_line + sum(int(item.options.get("rows", 0)) * dh.FIELD_PX for item in layout.of_kind("template_list"))

    def drawn_window(self, scale: float, **open_sections: bool) -> FakeLayout:
        """La ventana del panel a la escala ``scale`` (las etiquetas se parten con ella), con las secciones que se pidan abiertas (las demás, como están)."""
        shown = self.view()
        for name, value in open_sections.items():
            setattr(shown, name, value)
        with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
            return self.drawn_panel(popover=True)

    def test_o_the_window_of_the_plan_fits_under_the_bars_at_the_three_scales(self) -> None:
        """H3-2, UI-01, UI-35: la ventana «Plan de avances» (con un plan de tres periodos, dos frentes y dos rellenos, **como se abre**) **no llega a la barra superior ni a la de estado** a 1,0, 1,25 y 1,5556, en
        español y en inglés: se vio de ≈ 985 px y obligaba a girar la rueda a «Rellenos y escombreras» y a «Producción y restauración»."""
        self.full_plan()
        for language in ("es", "en"):
            self.i18n.set_language(language)
            self.panels.refresh_plan(self.project)
            for scale in SCALES:
                tall = self.panel_tall(self.drawn_window(scale))
                with self.subTest(idioma=language, escala=scale):
                    self.assertLessEqual(tall, self.window_room(scale), f"{tall} px de {self.window_room(scale):.0f}")

    def test_o2_the_lists_and_the_figures_are_sections_of_which_only_one_is_open_and_each_one_alone_fits(self) -> None:
        """H3-2, UI-01, UI-02, UI-05, UI-31: los periodos, los frentes, los rellenos y las cifras son **secciones plegables** (cabecera de Blender con su flecha, cuántas filas tiene y «incompleto» dicho con
        texto si le falta algo) y **abrir una cierra las otras**; por defecto, la de los periodos abierta; cada sección, abierta sola, cabe a las tres escalas y en los dos idiomas; cerrarla no abre otra."""
        self.full_plan()
        shown = self.view()
        self.assertEqual({name: getattr(shown, name) for name in self.SECTIONS}, {"show_plan_periods": True, "show_plan_fronts": False, "show_plan_fills": False, "show_plan_figures": False})
        for opened in self.SECTIONS:
            setattr(shown, opened, True)
            self.assertEqual([name for name in self.SECTIONS if getattr(shown, name)], [opened], "abrir una sección cierra las demás")
        setattr(shown, self.SECTIONS[-1], False)
        self.assertEqual([name for name in self.SECTIONS if getattr(shown, name)], [], "cerrar la abierta no abre otra")
        for language in ("es", "en"):
            self.i18n.set_language(language)
            self.panels.refresh_plan(self.project)
            for opened in self.SECTIONS:
                for scale in SCALES:
                    layout = self.drawn_window(scale, **{opened: True})
                    headers = [item for item in layout.items if item.kind == "prop" and item.target in self.SECTIONS]
                    with self.subTest(idioma=language, seccion=opened, escala=scale):
                        self.assertEqual([item.target for item in headers], list(self.SECTIONS), "las cuatro cabeceras, siempre")
                        self.assertEqual([item.icon for item in headers], ["TRIA_DOWN" if name == opened else "TRIA_RIGHT" for name in self.SECTIONS])
                        tall = self.panel_tall(layout)
                        self.assertLessEqual(tall, self.window_room(scale), f"{tall} px de {self.window_room(scale):.0f}")
        self.i18n.set_language("es")
        self.panels.refresh_plan(self.project)
        texts = self.drawn_window(1.0, show_plan_periods=True).texts()
        self.assertIn("Periodos (3)", texts)
        self.assertIn("Frentes (2)", texts)
        self.assertIn("Rellenos y escombreras (2)", texts)
        shown.plan_fronts[0].alert = True  # a un frente le falta algo: la cabecera lo dice con texto, no solo con el color
        incomplete = self.drawn_window(1.0, show_plan_periods=True)
        self.assertIn("Frentes (2) · incompleto", incomplete.texts())
        self.assertTrue(any(item.alert for item in incomplete.items if item.target == "show_plan_fronts"))


    def refused(self, order: str, /, **values: Any) -> str:
        """Lo que dice Blender si **no acepta** un valor del enumerado (``TypeError`` con la lista que sí vale); ``""`` si lo acepta (la orden puede luego negarse por otra cosa: es un ``RuntimeError``)."""
        try:
            self.op(order, **values)
        except TypeError as exc:
            return str(exc)
        except RuntimeError:
            return ""
        return ""

    def test_p_the_lists_of_layers_and_fields_offer_only_what_each_one_accepts(self) -> None:
        """H3-8, UI-04: las listas de **Blender de verdad** (el *items* de cada propiedad se evalúa con el ``self`` real, que no ve los atributos de la clase: el ``POLYGONS_ONLY`` de «Comprobar fases…» no
        llegaba) ofrecen solo lo que vale: «Comprobar fases…» y «Reparar fases…» **solo capas de polígonos** (se vieron `av_punto`, `av_arranques` y `h2_pistas`); «Definir fases…», marcas de cualquier
        geometría; el campo de prioridad, **solo numéricos**; el de «cuenta» y el de «es el resto», numéricos (0 o 1); el del nombre y el del papel, de texto. Lo que no se ofrece no se acepta
        (``TypeError`` con la lista que sí vale)."""
        values = {"name": "Prueba", "name_field": "nombre", "in_steps": False}
        for order in ("res_check_phases", "res_repair_phases"):
            for layer in (POINTS, STARTS):
                with self.subTest(orden=order, capa=layer):
                    said = self.refused(order, layer=layer, **values)
                    self.assertIn("not found in", said, f"se aceptó la capa «{layer}», que no es de polígonos")
                    offered = said.split("not found in")[-1]
                    self.assertIn(MARKS.removeprefix("gis_fea_"), offered, "la lista que sí vale: las capas de polígonos")
                    self.assertNotIn(POINTS.removeprefix("gis_fea_"), offered)
                    self.assertNotIn(STARTS.removeprefix("gis_fea_"), offered)
            with self.subTest(orden=order, capa=MARKS):
                self.assertEqual(self.refused(order, layer=MARKS, **values), "", "una capa de polígonos sí se acepta")
        for layer in (POINTS, STARTS, MARKS):
            with self.subTest(orden="res_define_phases", capa=layer):
                self.assertEqual(self.refused("res_define_phases", layer=layer, **values), "", "las marcas pueden ser puntos, líneas o polígonos")
        for prop, rejected, accepted in (("order_field", "papel", "orden"), ("counts_field", "papel", "cuenta"), ("rest_field", "papel", "resto"), ("name_field", "orden", "nombre"),
                                         ("role_field", "orden", "papel")):
            with self.subTest(campo=prop):
                self.assertIn("not found in", self.refused("res_define_phases", layer=MARKS, **{**values, prop: rejected}), f"se aceptó «{rejected}» en {prop}")
                self.assertEqual(self.refused("res_define_phases", layer=MARKS, **{**values, prop: accepted}), "")

    LABEL_COLUMN_PX = 185.0
    """Lo más que mide, con la letra del diálogo (11 pt), el nombre de un campo para verse entero en un diálogo de 520 px con ``use_property_split`` (la columna de etiquetas): el mismo criterio que la 017
    (``test_road_sidebar.LABEL_COLUMN_PX``); las del H3-6 medían más y Blender las cortó con «…»."""

    def drawn_with_defaults(self, cls: type, **attributes: Any) -> FakeLayout | None:
        """El diálogo de ``cls`` dibujado con los valores por defecto de sus propiedades (y ``attributes``); ``None`` si no se puede dibujar."""
        found = {**_defaults(cls), **attributes}
        fake = operator_self(cls, report=lambda kind, text: None, properties=SimpleNamespace(is_property_set=lambda prop: False), bl_idname=cls.bl_idname, **found)
        try:
            cls.draw(fake, bpy.context)
        except Exception:  # noqa: BLE001  (algún diálogo necesita lo que lee al abrirse)
            return None
        return fake.layout

    def test_q_the_field_names_of_the_dialogs_of_r50_fit_their_column_and_the_cubication_lines_are_split(self) -> None:
        """H3-6, UI-28: el nombre de cada campo de «Definir fases…», «Comprobar fases…», «Reparar fases…», «Avances por periodo…» (lo avanzado, desplegado) y de los diálogos del plan **cabe en su columna**
        (``LABEL_COLUMN_PX``) a 1,0, 1,25 y 1,5556 y en español y en inglés: se cortaron «Campo «cuenta para la producció…» y «Campo del frent…pas de arranque». Y la línea del espesor mínimo (con su tipo y dónde se
        cambia) de «Cubicar por fase y banco» y de las demás cubicaciones **se parte** al ancho del diálogo: se cortó («Espesor mínimo: 0 m [ADO] sin confirm…»)."""
        modules = tuple(f".{name}" for name in ("res_plan", "res_plan_advances", "res_plan_edit"))
        classes = [cls for cls, _module, _text in find_dialogs() if cls.__module__.endswith(modules)]
        self.assertTrue({"GEOBLENDER_OT_res_define_phases", "GEOBLENDER_OT_res_check_phases", "GEOBLENDER_OT_res_repair_phases", "GEOBLENDER_OT_res_compute_advances"} <= {cls.__name__ for cls in classes})
        drawn = 0
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for cls in classes:
                layout = self.drawn_with_defaults(cls, show_advanced=True)
                if layout is None:
                    continue
                drawn += 1
                for item in layout.items:
                    if item.kind != "prop" or not item.text or not item.property_split:
                        continue
                    for scale in SCALES:
                        with self.subTest(idioma=language, orden=cls.__name__, campo=item.text, escala=scale):
                            self.assertLessEqual(self.labels.text_px(item.text, scale), self.LABEL_COLUMN_PX, f"«{item.text}» se cortaría con «…»")
        self.assertGreaterEqual(drawn, 8, "casi ningún diálogo se dibujó: la medida no ve nada")
        res_ops = _module("bl.ops.res")
        width = self.labels.dialog_width(res_ops.DIALOG_WIDTH)
        self.set_active(self.v01)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            thickness = res_ops.thickness_text(self.project)
            for cls in (res_ops.GEOBLENDER_OT_res_compute_volume_breakdown, res_ops.GEOBLENDER_OT_res_compute_volume_between_surfaces, res_ops.GEOBLENDER_OT_res_compute_surface_difference,
                        res_ops.GEOBLENDER_OT_res_verify_constraints):
                text = res_ops.verify_thickness_text(self.project) if cls is res_ops.GEOBLENDER_OT_res_verify_constraints else thickness
                for scale in SCALES:
                    with self.subTest(idioma=language, orden=cls.__name__, escala=scale), mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                        layout = self.drawn_with_defaults(cls, _thickness=text)
                        self.assertIsNotNone(layout, cls.__name__)
                        shown = " ".join(item.text for item in layout.items if item.kind == "label")
                        self.assertIn(text.split(" (")[0], shown)
                        for item in layout.items:
                            if item.kind == "label" and item.text:
                                self.assertLessEqual(self.labels.label_px(item.text, icon=item.icon != "NONE", scale=scale), width, f"«{item.text}» se cortaría con «…»")

    def test_i_no_label_is_cut_and_no_internal_key_is_shown_in_spanish_or_english(self) -> None:
        """UI-28, UI-08, UI-34: ninguna etiqueta del panel ni de los diálogos se corta (``label_px`` ≤ el ancho de su zona) a 1,0, 1,25 y 1,5556 en español y en inglés; ningún texto es una clave interna, un
        código o un ``msgid`` sin traducir (en español)."""
        self.full_plan()
        dialog_width = self.labels.dialog_width(self.edit.DIALOG_WIDTH)
        panel_width = self.labels.sidebar_width(SimpleNamespace(region=None))
        window_width = self.labels.dialog_width(self.panels.PLAN_WIDTH_PX)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            self.panels.refresh_plan(self.project)
            for scale in SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    zones = [*((layout, panel_width) for layout in self.drawn_sections()), *((layout, window_width) for layout in self.drawn_sections(popover=True)), *((layout, dialog_width) for _name, layout in self.all_dialogs(advanced=True))]
                for layout, width in zones:
                    for item in layout.items:
                        if item.kind != "label" or not item.text:
                            continue
                        with self.subTest(idioma=language, escala=scale, texto=item.text[:50]):
                            self.assertLessEqual(self.labels.label_px(item.text, icon=item.icon != "NONE", scale=scale), width)
        self.i18n.set_language("es")
        self.panels.refresh_plan(self.project)
        translations = self.i18n.catalog_translations() if hasattr(self.i18n, "catalog_translations") else None
        shown = [*(text for layout in self.drawn_sections() for text in layout.texts()), *(text for layout in self.drawn_sections(popover=True) for text in layout.texts()), *(text for _name, layout in self.all_dialogs(advanced=True) for text in layout.texts()),
                 *(row.detail for name in ("plan_periods", "plan_fronts", "plan_fills") for row in getattr(self.view(), name)),
                 *(line for name in ("plan_periods", "plan_fronts", "plan_fills") for row in getattr(self.view(), name) for line in row.info.splitlines())]
        for text in shown:
            self.assertEqual(us.violations(text, translations), [], text)

    # --- j: las propiedades ---------------------------------------------------------------------------

    def test_j_the_properties_are_translated_decimals_are_text_and_hidden_ones_have_no_label(self) -> None:
        """UI-34, UI-19, regla 4 de AGENTS.md: cada propiedad visible tiene nombre y descripción en español (por el catálogo); los decimales son ``StringProperty`` (nunca ``FloatProperty``); las que pone quien
        lanza la orden están ocultas; los botones llevan verbo y objeto («Guardar», «Quitar»)."""
        decimals = {PERIOD: ("value",), FRONT: ("azimuth", "z_ref"), PRODUCTION: ("production", "days", "tolerance", "lag", "angle", "radius")}
        hidden = {"code", "show_advanced", "domain_index", "part", "kind"}
        for name in DIALOG_CLASSES + (REMOVE,):
            properties = {prop.identifier: prop for prop in getattr(bpy.ops.geoblender, name).get_rna_type().properties if prop.identifier != "rna_type"}
            for identifier, prop in properties.items():
                if identifier in hidden or identifier in ("shares", "domain"):
                    continue
                with self.subTest(orden=name, propiedad=identifier):
                    self.assertTrue(prop.name and prop.description)
                    self.assertNotEqual(prop.name, prop.description)
                    self.assertFalse(prop.is_hidden)
            for identifier in decimals.get(name, ()):
                self.assertEqual(properties[identifier].type, "STRING", identifier)
        for panel_property in ("plan_index", "show_plan_advanced", "show_plan_origin", "origin_kind", "origin_source", "origin_by", "origin_reason"):
            found = self.view().bl_rna.properties[panel_property]
            self.assertTrue(found.name and found.description, panel_property)
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog, invoke_confirm=dialog))
        self.full_plan()
        self.assertEqual(self.cls_of(PERIOD).invoke(self.fake(PERIOD), context, None), {"RUNNING_MODAL"})
        self.assertEqual((dialog.call_args.kwargs["confirm_text"], dialog.call_args.kwargs["title"]), ("Guardar", "Periodo"))
        self.i18n.set_language("en")
        self.assertEqual(self.cls_of(PERIOD).invoke(self.fake(PERIOD), context, None), {"RUNNING_MODAL"})
        self.assertEqual((dialog.call_args.kwargs["confirm_text"], dialog.call_args.kwargs["title"]), ("Save", "Period"))

    # --- k: quitar ---------------------------------------------------------------------------------------

    def test_k_removing_asks_what_is_lost_and_a_front_that_breaks_the_shares_is_rejected(self) -> None:
        """UI-15, UI-20, RF-022-10: quitar abre una confirmación que dice **lo que se pierde** y que no se puede deshacer con Ctrl+Z, y no escribe hasta confirmarla; quitar un periodo se lleva sus repartos y sus
        rellenos; quitar un frente que deja a los demás sin sumar 100 % se rechaza con el periodo y la suma; quitar un plan borra sus filas."""
        code, periods = self.full_plan()
        before = self.digest()
        confirm = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=confirm, invoke_confirm=confirm))
        remove = self.cls_of(REMOVE)
        self.assertEqual(remove.invoke(self.fake(REMOVE, kind="PERIOD", code=periods["3-5"]), context, SimpleNamespace()), {"RUNNING_MODAL"})
        message = confirm.call_args.kwargs["message"]
        self.assertIn("«3-5»", message)
        self.assertIn("repartos", message)
        self.assertIn("rellenos y escombreras", message)
        self.assertIn("No se puede deshacer con Ctrl+Z", message)
        self.assertEqual(confirm.call_args.kwargs["confirm_text"], "Quitar")
        self.assertEqual(self.digest(), before, "preguntar no escribe")
        oeste = next(item for item in self.stored().fronts if item.name == "Oeste")
        text = self.refuse(REMOVE, kind="FRONT", code=oeste.code)
        self.assertIn("«1-2»", text, "los demás frentes dejarían de sumar 100 %: el periodo y la suma")
        self.assertIn("50 %", text)
        self.assertEqual(self.digest(), before)
        self.assertEqual(self.op(REMOVE, kind="PERIOD", code=periods["3-5"]), {"FINISHED"})
        plan = self.stored(code)
        self.assertEqual([item.name for item in plan.periods], ["1-2", "Resto"])
        self.assertEqual([item.name for item in plan.fills], ["Relleno 1"], "la escombrera del periodo se fue con él")
        for front in plan.fronts:
            self.assertNotIn(periods["3-5"], front.shares)
        self.assertEqual(self.op(REMOVE, kind="FILL", code=plan.fills[0].code), {"FINISHED"})
        self.assertEqual(self.op(REMOVE, kind="PLAN", code=code), {"FINISHED"})
        with self.project.read() as conn:
            self.assertNotIn(code, [item.code for item in self.plan_store.read_plans(conn)])
        self.assertNotEqual(self.view().plan_code, code)

    # --- l: no se lee al dibujar ------------------------------------------------------------------------

    def test_l_the_panel_reads_what_was_read_and_never_the_project_when_it_is_drawn(self) -> None:
        """UI-10, patrón de la 010: dibujar el panel no lee el proyecto (ni tablas ni parámetros): lo enseña de lo ya leído; si lo leído es viejo (otra versión, otro idioma), lo pide con un temporizador y dice
        «Leyendo el plan de avances…»."""
        self.full_plan()
        self.panels.refresh_plan(self.project)
        with mock.patch.object(type(self.project), "read", side_effect=AssertionError("dibujar no lee el proyecto")):
            texts = self.drawn_panel().texts()
            self.assertIn("Periodos (3)", texts)
            self.assertIn("Producción y restauración", texts)
        self.i18n.set_language("en")
        with mock.patch.object(self.panels.bpy.app.timers, "register") as timer:
            stale = self.drawn_panel().texts()
        self.assertIn("Reading the advances plan…", " ".join(stale))
        timer.assert_called_once()
        self.i18n.set_language("es")
        self.panels.refresh_plan(self.project)

    def test_l2_the_panel_without_a_project_or_without_a_plan_says_why(self) -> None:
        """UI-13: sin plan, el panel dice cómo crear el primero (el botón «Plan nuevo…» activo); la barra N solo se ve con un proyecto abierto."""
        self.panels.refresh_plan(self.project)
        for code in [item.code for item in self.view().plans]:
            self.assertEqual(self.op(REMOVE, kind="PLAN", code=code), {"FINISHED"})
        texts = self.drawn_panel().texts()
        self.assertIn("No hay un plan de avances: cree el primero con «Plan nuevo…»", " ".join(texts))
        self.assertIn("Plan nuevo…", texts)
        self.assertNotIn("Periodos", texts, "sin plan, sin sus listas")
        self.assertTrue(self.panels.GEOBLENDER_PT_res_plan.poll(bpy.context))

    # --- n: el catálogo -----------------------------------------------------------------------------------

    def test_n_the_catalog_has_the_internal_orders_with_their_texts_and_no_menu_entry(self) -> None:
        """UI-37, UI-06: las seis internas están en el catálogo (``kind = internal``, sin entrada de menú) con su etiqueta y su descripción en los dos idiomas; el título de cada diálogo es la etiqueta del
        catálogo; «Plan de avances…» sigue en el menú Planificación con su camino."""
        cat = self.commands.catalog()
        for idname in INTERNAL:
            with self.subTest(orden=idname):
                command = cat.commands[idname]
                self.assertEqual(command.kind, "internal")
                self.assertTrue(command.label and command.description)
                self.assertEqual(self.commands.text(command.label), self.cls_of(idname).bl_label)
                self.assertNotEqual(self.commands.text(command.description), command.description, "la descripción, traducida")
        self.assertEqual(self.catalog_search.path_text(cat, STAGES, "es"), "Planificación ▸ Avance y producción ▸ Plan de avances…")

    # --- z: registro simétrico ----------------------------------------------------------------------------

    def test_z_deactivating_geoblender_removes_the_panel_and_the_view_and_activating_it_registers_them_again(self) -> None:
        """Principio 8, UI-17: desactivar Geoblender deja Blender como estaba (el panel, la lista y las órdenes quitados, la huella de Blender igual) y activarlo otra vez lo registra todo de nuevo (simétrico)."""
        self.full_plan()
        self.assertIsNotNone(getattr(bpy.types, self.panels.PLAN_PANEL, None))
        blender_ext.release()
        self.assertIsNone(getattr(bpy.types, "GEOBLENDER_PT_res_plan", None))
        self.assertIsNone(getattr(bpy.types, "GEOBLENDER_OT_res_edit_plan_period", None))
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])
        blender_ext.enable()
        self.assertFalse(self.commands.is_provisional(self.cls_of(STAGES)))
        for idname in INTERNAL:
            self.assertIsNotNone(self.cls_of(idname), idname)
        self.assertTrue(getattr(bpy.types, "GEOBLENDER_PT_res_plan").is_registered)


if __name__ == "__main__":
    unittest.main()
