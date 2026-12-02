# SPDX-License-Identifier: GPL-3.0-or-later
"""«Avances por periodo…» y «Exportar el plan…» (spec 022, T43; HU-022-2, HU-022-4, HU-022-5; RF-022-12, RF-022-13, RF-022-14, RF-022-15, RF-022-20, RF-022-27, RF-022-28, RF-022-29; plan 022 §5.3.2, §5.3.3 y
§5.5; UI-01, UI-10, UI-11, UI-12, UI-14, UI-15, UI-16, UI-18, UI-24, UI-28, UI-34; comprobación manual en la T50).

Sobre un proyecto real (``blender -b``) con V01 activa: la ventana de 400 × 400 m con celdas de 2 m, la partición ``av01`` (las fases A, B y C), la columna de ocho unidades de ``plan_data``, la partida
a 1.100 m, la final a 1.020 m, la restaurada a 1.050 m, un relleno y una escombrera, las líneas de arranque y cuatro planes guardados (``pl01`` dos periodos y dos frentes al 50 / 50; ``pl02`` con una
producción que ningún frente alcanza; ``pl03`` y ``pl04`` para lo que pasa tras crear los avances):

- (a) las dos órdenes son reales (clase, estado de R-50 entregado, ya ninguna provisional); (b) el diálogo ofrece el plan, la partición y las superficies **en listas** con el nombre de la persona, propone, dice el
  tipo de cada cifra por defecto y **el coste antes de calcular** (UI-03, UI-04, UI-24);
- (c) **«Calcular» deja un resumen coherente con el cálculo de dominio y nada escrito**: mismas posiciones y cifras; el aviso de capacidad con su déficit sale **antes de crear** y no lo impide (RF-022-12, 20);
- (d) **Esc a mitad, en cada etapa, deja el proyecto idéntico** y sin temporales (RF-022-29, UI-16, UI-11); (e) un frente que agota su dominio da «no creable» con su causa y el botón dice por qué (RF-022-13);
- (f) el cálculo a medias se ve, se retoma y se descarta sin pérdida, la vista previa sigue lo calculado y el diálogo y la ventana de crear caben a las tres escalas (UI-01, UI-12, UI-14, UI-20, UI-28);
- (g) cancelar la creación no deja nada; (h) **«Crear avances»** escribe ``res.advances`` y ``res.advance_tonnage`` con cifras CALCULADO; (i) Esc tras confirmar los avances y (j) un fallo de las toneladas
  dejan los avances hechos y dicen que faltan las toneladas con su causa; (k) «Exportar el plan…» escribe el CSV de T36 y no escribe sobre una entrada ni sobre un fichero que existe sin confirmar;
  (l) todos los textos por el catálogo, sin claves internas; (z) desactivar Geoblender con el cálculo abierto lo quita todo;
- (j_b a j_d, T54, A-8) **«Volver a pedir las toneladas…»**: las toneladas que faltaron tras un fallo se piden de nuevo desde un guion y por pasos con Esc sin tocar la geometría de los avances; el diálogo dice lo que
  hace antes de hacerlo y el aviso de «faltan las toneladas» dice dónde pedirlas.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import dataclasses
import glob
import hashlib
import importlib
import os
import re
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.blender import milestone_plan_h2 as h2
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support import plan_data as pdata
from tests.support import step_modals
from tests.support import ui_strings as us
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import FakeLayout, operator_self
from tests.support.trees import remove_tree

REASON = "Prueba de «Avances por periodo…»"
LAYERS_TYPE = "gis.test_plan_advances_op"
ADVANCES, EXPORT = "geoblender.res_compute_advances", "geoblender.res_export_plan_csv"
ASK = "geoblender.res_ask_advance_tonnage"
ESCAPE = SimpleNamespace(type="ESC", value="PRESS")
SCALES = dh.SCALES
NONE = "—"
HIDDEN = ("confirm", "in_steps", "preview", "discard", "show_advanced")
VISIBLE = {"plan", "partition", "start", "restored", "contours", "start_field"}
THIN = chr(0x202F)


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _temporaries() -> set[str]:
    """Las carpetas temporales que deja un cálculo de los avances (``gb-adv-…``) en la carpeta temporal de la prueba (``tempfile.tempdir``, que la clase pone aparte)."""
    return set(glob.glob(os.path.join(tempfile.gettempdir(), "gb-adv-*")))


def _plain(text: str) -> str:
    """El texto con el espacio fino de los miles como un espacio normal (para compararlo)."""
    return text.replace(THIN, " ")


class AdvancesOpTest(unittest.TestCase):
    """La extensión habilitada una vez y el proyecto de los avances, para toda la clase (las pruebas, en el orden de sus letras)."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        folder = Path(tempfile.mkdtemp(prefix="gb-t43-"))
        cls.addClassCleanup(remove_tree, folder)
        cls.folder = folder
        (folder / "proyectos").mkdir()
        (folder / "temporal").mkdir()
        cls.addClassCleanup(setattr, tempfile, "tempdir", tempfile.tempdir)
        tempfile.tempdir = str(folder / "temporal")  # los temporales del cálculo, en una carpeta propia: otras pruebas (en paralelo) usan la del sistema
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("commands", "bl.ui.commands"), ("res_plan", "bl.ops.res_plan"),
                             ("i18n", "core.i18n"), ("operations", "core.provenance.operations"), ("plan", "bl.draw.plan"), ("gis_store", "gis.store"), ("gis_vector", "gis.vector"),
                             ("gis_raster", "gis.raster"), ("gis_grid", "gis.grid"), ("datasets", "core.datasets"), ("builtin", "core.content.builtin"), ("core_params", "core.params"),
                             ("labels", "bl.ui.labels"), ("plan_panels", "bl.ui.plan_panels"), ("versions_store", "core.versions.store"), ("phases_store", "reserves.phases_store"),
                             ("plan_model", "reserves.plan_model"), ("plan_store", "reserves.plan_store"), ("advance_store", "reserves.advance_store"), ("advance_run", "reserves.advance_run"),
                             ("advance_export", "reserves.advance_export"), ("tonnage_op", "reserves.advance_tonnage_op"), ("materials", "reserves.materials"),
                             ("surfaces", "reserves.surfaces"), ("params", "reserves.params"), ("provenance", "reserves.provenance"), ("res_store", "reserves.store"),
                             ("plan_state", "reserves.plan_state"), ("messages", "reserves.messages"), ("res_ops", "bl.ops")):
            setattr(cls, name, _module(module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(h2.WEST, h2.SOUTH, h2.WEST + h2.SIZE_M, h2.SOUTH + h2.SIZE_M), grid_step_m=h2.STEP_M))
        cls.project = core_project.create_project(folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = cls.versions_store.create_version(conn, cls.project, feature="avances", title="Avances", reason=REASON)
            cls.v02, _revision = cls.versions_store.create_version(conn, cls.project, feature="otra", title="Otra", reason=REASON)
        cls.project.refresh_header()
        contract = _module("core.provenance.contract")
        contract.register_operation(contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(contract.unregister_operation, LAYERS_TYPE)
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        cls.write_surfaces()
        cls.write_layers()
        cls.declare_values()
        cls.set_active(cls.v01)
        request = cls.phases_store.PhasesRequest(code="av01", layer="gis_fea_av_fases", enclosure_layer="gis_fea_av_recinto", mode="repair", area_field="nota", **h2.FIELDS)
        cls.phases_store.create_phases(cls.project, cls.phases_store.calculate(cls.phases_store.prepare_phases(cls.project, request, version=cls.v01.code)))
        cls.plans = {"pl01": cls.make_plan("pl01"), "pl02": cls.make_plan("pl02", production=1.0e9), "pl03": cls.make_plan("pl03"), "pl04": cls.make_plan("pl04")}
        for plan in cls.plans.values():  # guardar un plan reescribe las cuatro tablas del plan: todos antes de crear los avances de ninguno
            cls.plan_store.edit_plan(cls.project, plan, cls.declaration)

    # --- El proyecto -----------------------------------------------------------------------------------------------

    @staticmethod
    def set_active(version: Any) -> None:
        assert bpy.ops.geoblender.core_set_active_version(version_uid="" if version is None else version.uid) == {"FINISHED"}

    @classmethod
    def write_grid(cls, name: str, values: np.ndarray) -> str:
        record = cls.project.record
        grid = cls.gis_grid.project_grid(record.window, float(record.grid_step_m))
        crs, vertical = cls.gis_store.project_references(cls.project)
        handle = cls.operations.begin_operation(cls.project, _module("gis.provenance").RESAMPLE, settings={"nombre": name}, executor="blender")
        library, library_version = _module("gis.crs").crs_library()
        with cls.gis_store.ResultWriter(cls.project, handle) as out:
            out.raster(name, cls.gis_raster.Raster(grid, values, crs, vertical))
            records = out.commit(software={library: library_version}, message=REASON)
        return str(records[0].name)

    @classmethod
    def write_surfaces(cls) -> None:
        ground, floor = h2.flat(h2.GROUND), h2.flat(h2.FLOOR)
        cls.grids: dict[str, str] = {}
        found: dict[str, np.ndarray] = {"partida": ground, "final": floor, "restaurada_media": h2.flat(h2.RESTORED), "relleno": h2.block((20.0, 20.0, 60.0, 60.0), 1105.0),
                                        "escombrera": h2.block((260.0, 20.0, 300.0, 60.0), 1110.0)}
        for item, base in zip(pdata.COLUMN, pdata.column_bases(ground, floor), strict=True):
            if base is not None:
                found[f"base_{item.code}"] = base
        for label, values in found.items():
            cls.grids[label] = cls.write_grid(label, values)

    @classmethod
    def write_layer(cls, name: str, kind: str, entities: tuple[Any, ...], columns: tuple[tuple[str, str], ...], rows: tuple[tuple[Any, ...], ...]) -> None:
        vector, datasets, builtin = cls.gis_vector, cls.datasets, cls.builtin
        srs = int(cls.project.record.crs_epsg)
        fields = tuple(vector.FieldColumn(field, field.lower(), sql) for field, sql in columns)
        values = {item.column: tuple(row[index] for row in rows) for index, item in enumerate(fields)}
        found = vector.FeatureLayer(kind, tuple(range(1, len(entities) + 1)), entities, fields, values)
        table_rows = cls.gis_store.feature_rows(found, srs)
        names = ", ".join(f'"{item.column}" {item.sql_type}' for item in fields)
        marks = ", ".join("?" for _ in range(len(fields) + 2))
        handle = cls.operations.begin_operation(cls.project, LAYERS_TYPE, settings={"name": name}, executor="blender")
        with cls.project.write_transaction() as conn:
            conn.execute(f'CREATE TABLE "{name}" (fid INTEGER PRIMARY KEY NOT NULL, geom {found.geometry_type}, {names})')
            conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'features', ?, '', ?)", (name, name, srs))
            conn.execute("INSERT INTO gpkg_geometry_columns (table_name, column_name, geometry_type_name, srs_id, z, m) VALUES (?, 'geom', ?, ?, 0, 0)", (name, found.geometry_type, srs))
            conn.executemany(f'INSERT INTO "{name}" VALUES ({marks})', table_rows)
            handle.complete(conn, outputs=(datasets.DatasetSpec(name, "gis", "vector", datasets.Store.GPKG, name, reader=builtin.GPKG_LAYER.id, role="features", crs_epsg=srs,
                                                                input_uid=None, immutable=False),), message=REASON)

    @classmethod
    def write_layers(cls) -> None:
        phases = ((("A", 10.0, 110.0), 1, 1), (("B", 110.0, 210.0), 2, 1), (("C", 210.0, 310.0), 3, 0))
        cls.write_layer("gis_fea_av_fases", "polygon", tuple(h2.rect_entity(x_lo, 10.0, x_hi, 110.0) for (_n, x_lo, x_hi), _o, _c in phases), h2.PHASE_COLUMNS,
                        tuple((name, order, "explotación", counts, 0, (x_hi - x_lo) * 100.0) for (name, x_lo, x_hi), order, counts in phases))
        cls.write_layer("gis_fea_av_recinto", "polygon", (h2.rect_entity(10.0, 10.0, 310.0, 110.0),), (("nombre", "TEXT"),), (("Recinto",),))
        cls.write_layer("gis_fea_av_arranques", "line", (h2.line_entity((10.0, 10.0), (10.0, 110.0)), h2.line_entity((110.0, 10.0), (110.0, 110.0))), h2.FRONT_COLUMNS,
                        (("f1", "oeste de A"), ("f2", "oeste de B")))

    @classmethod
    def declare_values(cls) -> None:
        units = []
        last = len(pdata.COLUMN) - 1
        for number, item in enumerate(pdata.COLUMN):
            base = None if number == last else cls.surfaces.SurfaceRef(dataset=cls.grids[f"base_{item.code}"], label=f"Base {item.code}")
            units.append(cls.materials.Unit(item.code, item.code.upper(), "natural", "useful" if item.useful else "waste", "in_situ", base))
        handle = cls.operations.begin_operation(cls.project, cls.provenance.EDIT_MATERIALS, settings={"units": len(units)}, executor="blender")
        cls.res_store.save_materials(cls.project, handle, cls.materials.MaterialColumn(tuple(units)))
        parameters = cls.core_params.ParameterStore(cls.project)
        with cls.project.write_transaction() as conn:
            for item in pdata.COLUMN:
                parameters.create(conn, cls.params.density_key(item.code), item.density_t_m3, kind="HIPÓTESIS", **h2.BY_HAND, reason=REASON)
                parameters.create(conn, cls.params.swell_key(item.code), item.swell, kind="HIPÓTESIS", **h2.BY_HAND, reason=REASON, version=cls.v01.code)
            for value, number in h2.PROFILE_VALUES.items():
                parameters.create(conn, f"des.bench.{h2.PROFILE}.{value}", number, kind="HIPÓTESIS", **h2.BY_HAND, reason=REASON, version=cls.v01.code)
        cls.declaration = cls.plan_store.Declaration(source=h2.SOURCE, decided_by=h2.PERSON, reason=REASON, source_kind="document", kind="HIPÓTESIS", version=cls.v01.code)

    @classmethod
    def make_plan(cls, code: str, *, production: float = h2.PRODUCTION_T) -> Any:
        """Un plan de dos periodos de un año, dos frentes por azimut 90° al 50 %, un relleno en A1 y una escombrera en A2 y la restauración a 5 m y 45°."""
        pm = cls.plan_model
        periods = tuple(pm.Period(f"a{number}", f"A{number}", "years", years=1.0) for number in (1, 2))
        shares = {period.code: 50.0 for period in periods}
        fronts = tuple(pm.Front(front, front.upper(), (phase,), "azimuth", 90.0, None, h2.PROFILE, cls.grids["final"], "gis_fea_av_arranques", shares)
                       for front, phase in (("f1", "A"), ("f2", "B")))
        fills = (pm.Fill("relleno_a1", "Relleno del hueco", "fill", "a1", cls.grids["relleno"]), pm.Fill("escombrera_a2", "Escombrera", "dump", "a2", cls.grids["escombrera"]))
        return pm.Plan(code, f"Plan {code}", start_date="2027-01-01", production_t=production, restore_lag_m=5.0, restore_angle_deg=45.0, turn_radius_m=7.5, periods=periods, fronts=fronts,
                       fills=fills)

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        patched = mock.patch.object(self.res_plan, "_ask_confirmation")  # la ventana de crear se pide; en blender -b no se abre
        self.asked = patched.start()
        self.addCleanup(patched.stop)
        self.addCleanup(self.clean)

    def clean(self) -> None:
        for modal in [op for op in bpy.context.window.modal_operators if getattr(op, "_steps", None) is not None]:
            modal._stop(bpy.context)
        self.res_plan.discard_calculation()
        if self.plan.enabled():
            self.plan.disable()

    # --- Ayudas ----------------------------------------------------------------------------------------------------

    @property
    def advances_module(self) -> Any:
        return _module("bl.ops.res_plan_advances")

    def cls_of(self, idname: str) -> Any:
        return self.commands.registered_class(idname)

    def digest(self) -> str:
        """La huella de **toda** la carpeta del proyecto: idéntica antes y después de lo que no escribe nada."""
        digest = hashlib.sha256()
        base = Path(self.project.root)
        for path in sorted(item for item in base.rglob("*") if item.is_file() and not item.name.endswith(("-wal", "-shm", "-journal"))):
            digest.update(path.relative_to(base).as_posix().encode("utf-8"))
            digest.update(path.read_bytes())
        return digest.hexdigest()

    def rows(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    def state(self) -> tuple[Any, ...]:
        """Todo lo que crear escribiría: los recuentos de operaciones, parámetros, cifras y datos, las tablas del GeoPackage y la huella de la carpeta."""
        counts = tuple(self.rows(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_operation_io", "gb_parameter", "gb_figure", "gb_dataset"))
        return counts, tuple(sorted(row[0] for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'"))), self.digest()

    def advance_codes(self, version: Any = None) -> tuple[str, ...]:
        with self.project.read() as conn:
            return self.plan_state.advance_codes(conn, (version or self.v01).uid)

    def form(self, plan: str = "pl01", **values: Any) -> dict[str, Any]:
        return {"plan": plan, "partition": "av01", "start": self.grids["partida"], "restored": self.grids["restaurada_media"], "contours": NONE, "start_field": "frente", "in_steps": False,
                **values}

    def calculate(self, plan: str = "pl01", **values: Any) -> Any:
        found = bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", **self.form(plan, **values))
        self.assertEqual(found, {"FINISHED"})
        held = self.res_plan.calculation()
        self.assertIsNotNone(held)
        return held

    def create(self, **values: Any) -> set[str]:
        return bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", confirm=True, in_steps=False, **values)

    def fake(self, idname: str = ADVANCES, **values: Any) -> Any:
        """El operador de mentira con las propiedades del diálogo en su valor por defecto y lo que se dé."""
        shown = {"plan": "pl01", "partition": "av01", "start": self.grids["partida"], "restored": self.grids["restaurada_media"], "contours": NONE, "start_field": "frente", "confirm": False,
                 "in_steps": False, "preview": False, "discard": False, "show_advanced": False}
        properties = values.pop("properties", SimpleNamespace(is_property_set=lambda name: False))
        report = values.pop("report", lambda kind, text: None)
        return operator_self(self.cls_of(idname), report=report, properties=properties, **{**shown, **values})

    def running(self) -> Any:
        cls = self.cls_of(ADVANCES)
        found = [op for op in bpy.context.window.modal_operators if isinstance(op, cls) and getattr(op, "_steps", None) is not None]
        self.assertEqual(len(found), 1, "la orden no está en marcha")
        return found[0]

    def start(self, **values: Any) -> Any:
        """Lanza «Calcular» como lo hace la interfaz (en el modal, con un paso por evento) sin abrir la ventana de crear; el modal en marcha."""
        self.assertEqual(bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", **self.form(**{"in_steps": True, **values})), {"RUNNING_MODAL"})
        modal = self.running()
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        return modal

    def start_creating(self) -> Any:
        """Lanza «Crear avances» como lo hace la interfaz (en el modal, un paso por evento); el modal en marcha."""
        self.assertEqual(bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", confirm=True, in_steps=True), {"RUNNING_MODAL"})
        modal = self.running()
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        return modal

    def events(self, modal: Any, stop: Any = None, limit: int = 40_000) -> set[str]:
        """Los eventos del temporizador de ``modal`` hasta que acaba o hasta que ``stop(modal)`` lo dice (entonces, sigue en marcha)."""
        for _ in range(limit):
            if stop is not None and stop(modal):
                return {"RUNNING_MODAL"}
            found = modal.modal(bpy.context, step_modals.TIMER)
            if found != {"RUNNING_MODAL"}:
                return found
        self.fail("el modal no acaba")

    @staticmethod
    def phase_of(modal: Any) -> str:
        return str(modal.progress_log[-1][1]) if modal.progress_log else ""

    def texts(self) -> list[str]:
        return [_plain(line.text) for line in self.plan_panels.shown()[1]]

    def drawn(self, **values: Any) -> FakeLayout:
        fake = self.fake(**values)
        self.cls_of(ADVANCES).draw(fake, bpy.context)
        return fake.layout

    # --- a: las órdenes ---------------------------------------------------------------------------------------------

    def test_a_the_two_orders_are_real_classes_and_no_order_of_r50_is_provisional_any_more(self) -> None:
        """RF-022-28, UI-13: «Avances por periodo…» y «Exportar el plan…» son clases reales de ``bl.ops.res_plan_advances`` (con su ``bl_idname``), registradas, ya no provisionales, con la
        entrada R-50 entregada; las ocho órdenes de R-50 son reales; «Avances por periodo…» se puede lanzar con el plan y la partición."""
        advances = self.advances_module
        cat = self.commands.catalog()
        self.assertTrue(cat.entries["R-50"].delivered)
        for idname, cls in ((ADVANCES, advances.GEOBLENDER_OT_res_compute_advances), (EXPORT, advances.GEOBLENDER_OT_res_export_plan_csv)):
            with self.subTest(orden=idname):
                self.assertIs(self.cls_of(idname), cls)
                self.assertFalse(self.commands.is_provisional(cls))
                self.assertIn(cls, advances.classes)
                self.assertIn(cls, self.res_ops.classes)
                self.assertEqual(cls.bl_idname, idname)
        self.assertEqual(len(advances.classes), 3, "«Avances por periodo…», «Volver a pedir las toneladas…» (T54) y «Exportar el plan…»")
        for idname in self.res_plan.COMMANDS:
            self.assertFalse(self.commands.is_provisional(self.cls_of(idname)), idname)
        self.assertTrue(self.cls_of(ADVANCES).poll(bpy.context))
        self.assertEqual(self.res_plan.reason_of(ADVANCES), "")

    # --- b: el diálogo ----------------------------------------------------------------------------------------------

    def test_b_the_dialog_offers_lists_proposes_and_says_the_type_of_each_default_and_the_cost(self) -> None:
        """RF-022-12, UI-03, UI-04, UI-24: invocar abre el diálogo (título de la orden, «Calcular») con el plan, la partición, la partida y la restaurada **en listas con el nombre de la persona**
        (no su clave), la capa de contornos (opcional) y el campo del frente de las capas de arranque; propone (el primer plan, la última partición, «partida» y «restaurada_media»); lo dado no
        cambia; y el diálogo dice **el tipo de cada cifra por defecto** y **el coste antes de calcular**."""
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        cls = self.cls_of(ADVANCES)
        proposal = self.fake(plan="", partition="", start="", restored="", contours="", start_field="")
        self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"})
        self.assertEqual(dialog.call_args.kwargs["title"], "Avances por periodo…")
        self.assertEqual(dialog.call_args.kwargs["confirm_text"], "Calcular")
        self.assertEqual(dialog.call_args.kwargs["width"], self.res_plan.DIALOG_WIDTH)
        self.assertTrue(proposal.in_steps)
        self.assertEqual((proposal.plan, proposal.partition), ("pl01", "av01"))
        self.assertEqual((proposal.start, proposal.restored, proposal.start_field), (self.grids["partida"], self.grids["restaurada_media"], "frente"))
        self.assertEqual(proposal.contours, NONE, "los contornos fijados, opcionales: sin elegir")
        mod = self.advances_module
        plans = {identifier: label for identifier, label, _about in mod.plan_items(proposal, None)}
        self.assertEqual(plans, {code: f"Plan {code}" for code in self.plans}, "los planes con el nombre de la persona")
        self.assertEqual([item[:2] for item in mod.partition_items(proposal, None)], [("av01", "av01")])
        surfaces = {label for _identifier, label, _about in mod.start_items(proposal, None)}
        self.assertIn("partida", surfaces)
        self.assertIn("restaurada_media", surfaces)
        self.assertFalse([label for label in surfaces if label.startswith(("gis_", "res_"))], "ninguna clave de familia a la vista")
        restored = [identifier for identifier, _label, _about in mod.restored_items(proposal, None)]
        self.assertEqual(restored[0], NONE, "la restaurada es opcional: «—» primero")
        self.assertIn(self.grids["restaurada_media"], restored)
        self.assertEqual([identifier for identifier, _label, _about in mod.contour_items(proposal, None)][0], NONE)
        fields = {identifier for identifier, _label, _about in mod.start_field_items(proposal, None)}
        self.assertEqual(fields, {NONE, "frente", "nota"}, "los campos de texto de las capas de arranque del plan")
        given = self.fake(plan="pl02", properties=SimpleNamespace(is_property_set=lambda name: name == "plan"))
        cls.invoke(given, context, None)
        self.assertEqual(given.plan, "pl02", "lo dado no cambia")
        texts = [_plain(text) for text in self.drawn().texts()]
        self.assertTrue(any("Tolerancia de calibración" in text and "[ADO]" in text and "sin confirmar" in text for text in texts), texts)
        joined = " ".join(texts)
        self.assertRegex(joined, r"Calculando los avances sobre una rejilla de 40 000 celdas con 2 periodos y 2 frentes: (menos de 1|unos \d+,\d) s", "el coste, antes de calcular")
        self.assertEqual(joined.count("Calculando los avances sobre una rejilla"), 1)

    def test_b2_the_cost_is_said_in_seconds_from_the_cells_the_periods_and_the_fronts(self) -> None:
        """RF-022-29, UI-24, UI-10: ``cost_text`` dice cuántas celdas, periodos y frentes y **cuántos segundos** (coma decimal; «menos de 1 s» si no llega), crece con las celdas, los periodos y los
        frentes (lo medido en la T45 para RNF-022-02 y 03) y sale por el catálogo, en español y en inglés."""
        mod = self.advances_module
        small = _plain(mod.cost_text(40_000, 2, 2))
        self.assertTrue(small.startswith("Calculando los avances sobre una rejilla de 40 000 celdas con 2 periodos y 2 frentes: "), small)
        big = _plain(mod.cost_text(3_155_600, 4, 2))
        self.assertRegex(big, r"3 155 600 celdas con 4 periodos y 2 frentes: unos \d+,\d s$")
        seconds = float(big.rsplit("unos ", 1)[1].split(" s")[0].replace(",", "."))
        self.assertLessEqual(seconds, 30.0, "T45: lo medido del 4 × 2 sin proyecto (20,5 s de punta a punta, con una rejilla de varios millones de celdas) y su cota de RNF-022-02 (60 s)")
        self.assertGreater(seconds, 15.0, "T45: la estimación no se queda por debajo de lo medido (20,5 s)")
        fewer = float(_plain(mod.cost_text(3_155_600, 4, 1)).rsplit("unos ", 1)[1].split(" s")[0].replace(",", "."))
        self.assertLess(fewer, seconds, "menos frentes, menos tiempo")
        with mock.patch.object(mod, "SECONDS_PER_CELL_FRONT", 0.0), mock.patch.object(mod, "SECONDS_PER_CELL_PERIOD", 0.0):
            self.assertTrue(mod.cost_text(40_000, 2, 2).endswith("menos de 1 s"))
        self.i18n.set_language("en")
        self.assertRegex(mod.cost_text(3_155_600, 4, 2), r"^Calculating the advances on a grid of 3,155,600 cells with 4 periods and 2 fronts: about \d+\.\d s$")

    # --- b3 a b5: la partición propuesta, el aviso previo y la barra de estado (T62; M-4, M-5) -------------------------------

    def two_partitions(self) -> Any:
        """Dos particiones de mentira en la lista del diálogo —la vieja sin la fase «A» que pide el frente F1 de los planes, y la nueva con A, B y C— y qué objeto de fase está activo (la de la vieja)."""
        mod = self.advances_module
        mod.refresh_choices(self.project)
        info = self.plan_state.PartitionInfo
        found = (info("av00", "Fases viejas", "res_phs_av00", "uid-av00", "res_phs_av00"), info("av01", "Fases nuevas", "res_phs_av01", "uid-av01", "res_phs_av01"))
        mod._CHOICES.partitions = [(item.code, item.name, "Partición") for item in found]  # noqa: SLF001
        mod._CHOICES.phase_names = {"av00": ("B", "C"), "av01": ("A", "B", "C")}  # noqa: SLF001
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(self.res_plan, "_partitions", return_value=found))
        stack.enter_context(mock.patch.object(self.res_plan, "_active_partition", return_value="res_phs_av00"))
        self.addCleanup(mod.forget_choices)
        return found

    def test_b3_the_proposed_partition_is_the_newest_that_has_the_phases_the_plan_asks_for(self) -> None:
        """RF-022-10, RF-022-13, UI-03 (M-4, H3-10): con dos particiones y el objeto de una fase de la **vieja** activo, «Avances por periodo…» propone la **más reciente que tiene las fases** que pide el
        plan (A de F1 y B de F2) y no la vieja, que no tiene la A («El frente «F1» toma la fase «A», que la partición…» al calcular); si la vieja las tiene, la activa se respeta; lo dado no cambia."""
        self.two_partitions()
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        cls = self.cls_of(ADVANCES)
        mod = self.advances_module
        with mock.patch.object(mod, "refresh_choices"):  # las listas de mentira se quedan
            proposal = self.fake(plan="", partition="", start="", restored="", contours="", start_field="")
            cls.invoke(proposal, context, None)
            self.assertEqual(proposal.partition, "av01", "la más reciente que tiene A y B")
            mod._CHOICES.phase_names = {"av00": ("A", "B"), "av01": ("A", "B", "C")}  # noqa: SLF001
            sound = self.fake(plan="", partition="", start="", restored="", contours="", start_field="")
            cls.invoke(sound, context, None)
            self.assertEqual(sound.partition, "av00", "la del objeto activo, si sirve")
            given = self.fake(partition="av00", properties=SimpleNamespace(is_property_set=lambda name: name == "partition"))
            cls.invoke(given, context, None)
            self.assertEqual(given.partition, "av00", "lo dado no cambia")

    def test_b4_the_dialog_warns_before_calculating_when_the_partition_lacks_a_phase_of_a_front(self) -> None:
        """RF-022-10, RF-022-13, UI-09, UI-13 (M-4): con la partición vieja elegida, el diálogo dice **antes de «Calcular»**, una vez, qué fase de qué frente le falta (con los nombres de la persona, no
        claves) y qué hacer; con la que las tiene todas, no dice nada; en los dos idiomas y sin claves internas."""
        self.two_partitions()
        for language, expected in (("es", ("Faltan en la partición «Fases viejas»", "«A» (frente «F1»)", "Elija otra partición")), ("en", ("Missing in the partition «Fases viejas»", "«A» (front «F1»)", "Choose another partition"))):
            self.i18n.set_language(language)
            warned = [text for text in self.drawn(partition="av00").texts() if "«Fases viejas»" in text]
            with self.subTest(language=language):
                self.assertEqual(len(warned), 1, warned)
                for part in expected:
                    self.assertIn(part, warned[0])
                self.assertEqual(us.violations(warned[0]), [], warned[0])
                self.assertNotIn("«B»", warned[0], "B sí la tiene")
                quiet = [text for text in self.drawn(partition="av01").texts() if "Faltan" in text or "Missing in" in text]
                self.assertEqual(quiet, [], "la que las tiene todas no avisa")

    def test_b6_a_plan_without_the_restoration_is_rejected_once_with_the_names_and_the_place_and_never_with_a_key(self) -> None:
        """RF-022-08, RF-022-16, D-7, UI-08, UI-09, UI-13 (T68, hallazgo E-2): «Vista previa» y «Calcular» de un plan que no declara la restauración dicen **una sola vez** todo lo que falta con el
        nombre del valor y dónde se escribe («Planificación ▸ Plan de avances… ▸ Producción y restauración ▸ Restauración…»), en los dos idiomas, **sin la clave** (``res.plan.….restore_lag_m``), y no
        escriben nada."""
        plan = dataclasses.replace(self.plans["pl01"], restore_lag_m=None, restore_angle_deg=None)
        before = self.state()
        for language, labels in (("es", ("Retraso de la restauración progresiva", "Ángulo de transición de la restauración", "Planificación ▸ Plan de avances… ▸ Producción y restauración ▸ Restauración…")),
                                 ("en", ("Lag of the progressive restoration", "Transition angle of the restoration", "Planning ▸ Advances plan… ▸ Production and restoration ▸ Restoration…"))):
            self.i18n.set_language(language)
            for extra in ({"preview": True}, {}):
                with self.subTest(idioma=language, orden=extra), mock.patch.object(self.advance_store, "read_plan", return_value=plan):
                    with self.assertRaises(RuntimeError) as caught:
                        bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", **self.form("pl01", **extra))
                    text = _plain(str(caught.exception))
                    for needed in labels:
                        self.assertIn(needed, text)
                    for key in ("res.plan", "restore_lag_m", "restore_angle_deg"):
                        self.assertNotIn(key, text)
                    self.assertEqual(text.count(labels[0]), 1, "una vez, no uno por intento")
        self.i18n.set_language("es")
        self.assertIsNone(self.res_plan.calculation())
        self.assertEqual(self.state(), before)

    def test_b7_a_front_whose_code_the_start_layer_does_not_have_says_the_value_the_field_must_have_and_the_values_it_has(self) -> None:
        """RF-022-10, UI-08, UI-09, UI-13 (T68, hallazgo E-3): con un frente recién creado («Frente 1», código «frente_1») y la capa de arranque cuyo campo «frente» vale «f1» y «f2», «Avances por
        periodo…» dice el **valor que debe tener el campo** (el código del frente; también vale su nombre), los valores de la capa y qué hacer (escribirlo en la capa o ponerle al frente el nombre de la
        capa), con el nombre de la capa sin su prefijo, en los dos idiomas y **sin claves**; el mensaje antiguo («elíjale un elemento de la capa») ya no sale."""
        base = self.plans["pl01"]
        plan = dataclasses.replace(base, fronts=(dataclasses.replace(base.fronts[0], code="frente_1", name="Frente 1"), base.fronts[1]))
        for language, needed in (("es", ("«av_arranques»", "«frente»", "«frente_1»", "«Frente 1»", "«f1», «f2»", "Planificación ▸ Plan de avances… ▸ Frentes ▸ Editar…")),
                                 ("en", ("«av_arranques»", "«frente»", "«frente_1»", "«Frente 1»", "«f1», «f2»", "Planning ▸ Advances plan… ▸ Fronts ▸ Edit…"))):
            self.i18n.set_language(language)
            with self.subTest(idioma=language), mock.patch.object(self.advance_store, "read_plan", return_value=plan):
                with self.assertRaises(RuntimeError) as caught:
                    bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", **self.form("pl01", preview=True))
                text = _plain(str(caught.exception))
                for item in needed:
                    self.assertIn(item, text)
                for key in ("gis_fea_", "res.plan", "Elíjale", "Choose a feature"):
                    self.assertNotIn(key, text)
        self.i18n.set_language("es")

    def test_b8_the_surface_lists_of_the_dialog_do_not_offer_a_grid_of_codes(self) -> None:
        """RF-022-11, UI-04 (T68, hallazgo E-4): las listas «Superficie de partida» y «Superficie restaurada» del diálogo no ofrecen la rejilla de máscara de códigos (``gis_msk_…``), y sí las demás."""
        offered = [SimpleNamespace(name="gis_msk_v01", revision=None), SimpleNamespace(name=self.grids["partida"], revision=None), SimpleNamespace(name=self.grids["final"], revision=None)]
        with mock.patch.object(_module("reserves.surfaces"), "surface_choices", return_value=tuple(offered)):
            self.advances_module.refresh_choices(self.ps.current())
        try:
            for items in (self.advances_module.start_items, self.advances_module.restored_items):
                names = [item[0] for item in items(None, None)]
                self.assertNotIn("gis_msk_v01", names)
                self.assertIn(self.grids["partida"], names)
        finally:
            self.advances_module.forget_choices()

    def test_b5_cancelling_the_create_window_or_the_dialog_clears_the_status_bar(self) -> None:
        """RF-022-29, UI-11, UI-16 (M-5): el resumen que deja «Calcular» en los avisos de la barra de estado se quita al cancelar la ventana de crear y al cancelar el diálogo."""
        notices = _module("bl.ui.notices")
        self.addCleanup(notices.clear, "project")
        notices.clear("project")
        self.calculate()
        self.assertNotEqual(notices.latest_text(), "", "el cálculo deja su aviso")
        self.cls_of(ADVANCES).cancel(self.fake(confirm=True), bpy.context)
        self.assertEqual(notices.latest_text(), "", "cancelar la ventana de crear lo quita")
        notices.post("info", "Mostrando la vista previa de los avances")
        self.cls_of(ADVANCES).cancel(self.fake(confirm=False), bpy.context)
        self.assertEqual(notices.latest_text(), "", "cancelar el diálogo, también")

    # --- c: calcular ------------------------------------------------------------------------------------------------

    def test_c_calculating_leaves_a_summary_equal_to_the_domain_and_writes_nothing(self) -> None:
        """RF-022-12, RF-022-15, RF-022-20, RF-022-29, UI-12, UI-18: «Calcular» deja el cálculo abierto con su resumen y **no escribe nada** (la huella de la carpeta es la de antes; sus temporales,
        fuera del proyecto); el resumen dice, por periodo y frente, la posición, lo alcanzado, el objetivo y la diferencia con **las mismas cifras que el cálculo de dominio**, las fechas de fin y
        los años, lo restaurado, **el aviso de capacidad con su déficit ANTES de crear** (que no impide crear), los hallazgos con su avance y lugar y la diferencia de los momentos."""
        before = self.state()
        held = self.calculate()
        self.assertEqual(self.state(), before, "calcular no escribe nada")
        calc = held.calculation
        self.assertTrue(calc.creatable)
        self.assertEqual((held.mode, held.code), ("advances", "pl01"))
        self.assertTrue(calc.folder is not None and calc.folder.exists(), "los temporales son del cálculo, fuera del proyecto")
        self.assertFalse(str(calc.folder).startswith(str(self.project.root)))
        request = self.advance_store.AdvanceRequest("pl01", "av01", self.grids["partida"], self.grids["restaurada_media"], "frente")
        again = self.advance_run.advance_calculate(self.advance_store.prepare_advances(self.project, request, version=self.v01.code))
        self.addCleanup(again.discard)
        self.assertEqual([(item.front, item.period, item.position_m, item.reached, item.target) for item in calc.outcome.results],
                         [(item.front, item.period, item.position_m, item.reached, item.target) for item in again.outcome.results], "mismas posiciones y cifras que el dominio")
        title, _lines = self.plan_panels.shown()
        self.assertEqual(title, "Avances «Plan pl01» en V01")
        texts = self.texts()
        fmt = self.i18n.format_number
        for item in calc.outcome.results:
            row = next(text for text in texts if text.startswith(f"«{item.period.upper()}» · «{item.front.upper()}»"))
            self.assertIn(_plain(f"posición {fmt(item.position_m, 2)} m"), row)
            self.assertIn(_plain(f"{fmt(item.reached, 0)} t de {fmt(item.target, 0)} t"), row, "lo alcanzado de su objetivo")
            self.assertRegex(row, r"\((\+|−)[\d ]+ t, (\+|−)[\d,]+ %\)", "la diferencia en t y en %")
        for date in calc.outcome.dates:
            self.assertTrue(any(date.end.isoformat() in text and _plain(f"{fmt(date.years, 2)} años") in text for text in texts), (date.end, texts))
        self.assertTrue(any("restaurado " in text for text in texts), "lo restaurado y las áreas")
        deficits = [item for item in calc.findings if item.code in ("res.advance_capacity_deficit", "res.advance_no_capacity")]
        self.assertTrue(deficits, "el plan de la prueba tiene una escombrera que no cabe")
        worst = max(deficits, key=lambda item: item.volume_m3)
        report = [_plain(line.text) for line in self.plan_panels.advances_summary(calc, version="V01", all_lines=True)]
        for item in deficits:
            wanted = _plain(f"«{item.values['period']}»: déficit de {fmt(item.values['value'], 1)} m³ de estéril esponjado")
            self.assertTrue(any(wanted in text for text in report), (wanted, report))
            self.assertEqual(any(wanted in text for text in texts), item is worst, "el resumen del diálogo da el de mayor déficit; el informe, todos")
        self.assertEqual(self.plan_panels.MAX_CAPACITY_LINES, 1)
        self.assertTrue(any(text.startswith("… y ") and "avisos y hallazgos más en el informe" in text for text in texts), texts)
        self.assertFalse([text for text in texts if re.search(r"\d,\d{4,}", text)], "ninguna cifra con los decimales de más (UI-07)")
        self.assertTrue(any("Σ avances" in text and "cubicación directa" in text for text in texts), "la diferencia de los momentos")
        self.assertTrue(texts[-1].startswith("Todavía no se ha escrito nada: «Crear avances» escribe "), texts[-1])
        for text in texts:
            self.assertEqual(us.violations(text), [], text)
        self.assertEqual(self.res_plan.confirm_text(held), "Crear avances", "el aviso de capacidad no impide crear")

    def test_c2_calculating_says_the_cost_first_and_a_rejected_request_writes_nothing(self) -> None:
        """RF-022-13, UI-09, UI-24: antes de calcular, la orden dice **el coste** en el informe (antes del resumen); lo que no vale —sin plan, sin partición, sin superficie de partida— lo dice con el
        campo (nunca una clave) y no deja cálculo abierto ni nada escrito."""
        before = self.state()
        modal = self.start()
        self.assertEqual(self.events(modal), {"FINISHED"})
        log = [_plain(text) for text in modal.report_log]
        cost = [index for index, text in enumerate(log) if text.startswith("Calculando los avances sobre una rejilla de 40 000 celdas con 2 periodos y 2 frentes")]
        summary = [index for index, text in enumerate(log) if text.startswith("Avances «Plan pl01»")]
        self.assertTrue(cost and summary and cost[0] < summary[0], log[:4])
        self.asked.assert_called_once()
        self.assertEqual(self.asked.call_args.args[1], ADVANCES, "al acabar, pide la ventana de crear")
        self.res_plan.discard_calculation()
        cls, mod = self.cls_of(ADVANCES), self.advances_module
        for changes, text in (({"plan": NONE}, "Elija el plan de avances"), ({"partition": NONE}, "Elija la partición de fases"), ({"start": NONE}, "Elija la superficie de partida")):
            with self.subTest(cambios=changes):
                with self.assertRaises(mod.AdvancesFormError) as caught:
                    cls._request(self.fake(**changes))
                self.assertIn(text, str(caught.exception))
                self.assertEqual(us.violations(str(caught.exception)), [])
        self.assertIsNone(self.res_plan.calculation())
        self.assertEqual(self.state(), before)

    # --- d: Esc ---------------------------------------------------------------------------------------------------------

    def test_d_esc_midway_in_every_stage_leaves_the_project_identical_and_no_temporaries(self) -> None:
        """RF-022-29, UI-10, UI-11, UI-16: Esc a mitad del cálculo, **en cada etapa** (leer lo preparado, calibrar, escribir y cubicar las excavaciones, pesar, componer el MDT de cada periodo,
        comprobar, comparar con la directa), deja el proyecto idéntico (la huella de la carpeta y los recuentos), **sin ningún temporal**, sin cálculo abierto, sin resumen y sin vista previa, y dice
        que no queda nada a medias; el avance sale en la barra de estado con el periodo y el frente y «Esc: cancelar»."""
        before, leftovers = self.state(), _temporaries()
        stages: list[str] = []
        modal = self.start()
        for _ in range(40_000):
            found = modal.modal(bpy.context, step_modals.TIMER)
            phase = self.phase_of(modal)
            if phase and (not stages or stages[-1] != phase):
                stages.append(phase)
            if found != {"RUNNING_MODAL"}:
                break
        self.res_plan.discard_calculation()
        self.assertEqual((self.state(), _temporaries()), (before, leftovers))
        distinct = [phase for phase in dict.fromkeys(stages) if phase != "advance_done"]  # la última lleva el resultado: no hay nada que cancelar después
        for wanted in ("advances_prepare", "advance_calibrate", "advance_figures", "advance_tonnage", "advance_mdt", "advance_checks", "advance_moments"):
            self.assertIn(wanted, distinct, f"el cálculo pasa por la etapa {wanted}: {distinct}")
        for phase in distinct:
            with self.subTest(etapa=phase):
                modal = self.start()
                self.assertEqual(self.events(modal, stop=lambda running, wanted=phase: self.phase_of(running) == wanted), {"RUNNING_MODAL"}, "se llegó a la etapa")
                self.assertEqual(self.phase_of(modal), phase)
                self.assertRegex(modal._status_text(self.res_plan.Progress(phase, 40, 100, "Calibrando el frente «F1» en el periodo «A2»…")), r"Esc: cancelar$")
                self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
                self.assertIn("Cálculo cancelado: no queda nada a medias", modal.report_log)
                self.assertIsNone(modal._steps)
                self.assertIsNone(self.res_plan.calculation())
                self.assertEqual(self.plan_panels.shown(), ("", ()))
                self.assertEqual(self.plan_panels.pending(), "")
                self.assertFalse(self.plan.enabled())
                self.assertEqual(self.state(), before, f"Esc en {phase} no deja nada en el proyecto")
                self.assertEqual(_temporaries(), leftovers, f"Esc en {phase} no deja ningún temporal")
        modal = self.start()
        progress = self.res_plan.Progress("advance_calibrate", 40, 100, "Calibrando el frente «F1» en el periodo «A2»…")
        self.assertEqual(modal._status_text(progress), "Calculando los avances… 40 % · «F1» · «A2» · Esc: cancelar", "el progreso por periodo y frente")
        self.assertEqual(modal._status_text(self.res_plan.Progress("advances_prepare", 3, 100, "")), "Leyendo el plan, las fases y las superficies… · Esc: cancelar")
        self.i18n.set_language("en")
        self.assertEqual(modal._status_text(progress), "Calculating the advances… 40 % · «F1» · «A2» · Esc: cancel")
        self.assertEqual(modal._status_text(self.res_plan.Progress("advances_prepare", 3, 100, "")), "Reading the plan, the phases and the surfaces… · Esc: cancel")
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertEqual((self.state(), _temporaries()), (before, leftovers))

    # --- e: lo que no se puede crear ---------------------------------------------------------------------------------

    def test_e_a_front_that_runs_out_of_its_domain_is_not_creatable_with_its_cause_and_the_button_says_why(self) -> None:
        """RF-022-13, UI-09, UI-19: con una producción que el dominio no da, el cálculo termina **sin poder crear**: el resumen dice el frente, el periodo, lo alcanzable, el objetivo y la causa; el
        botón de la ventana dice **por qué** (verbo y objeto) y pulsarlo no escribe nada ni reparte la diferencia en otro periodo."""
        before = self.state()
        held = self.calculate("pl02")
        self.assertFalse(held.calculation.creatable)
        self.assertIsNotNone(held.calculation.reason)
        texts = self.texts()
        cause = _plain(held.calculation.reason_text("es"))
        self.assertTrue(any(cause in text for text in texts), (cause, texts))
        self.assertTrue(any(text.startswith("No se pueden crear los avances: ") for text in texts), texts)
        self.assertTrue(texts[-1].startswith("No se ha escrito nada"), texts[-1])
        self.assertTrue(self.res_plan.confirm_text(held).startswith("No se puede crear: "), self.res_plan.confirm_text(held))
        with self.assertRaises(RuntimeError) as caught:
            self.create()
        self.assertIn("no se pueden crear", str(caught.exception))
        self.assertIsNone(self.res_plan.calculation(), "no creable: el cálculo se suelta")
        self.assertEqual(self.state(), before)
        self.i18n.set_language("en")
        held = self.calculate("pl02")
        self.assertTrue(self.res_plan.confirm_text(held).startswith("Cannot create: "))

    # --- f: a medias, la vista previa y que cabe ---------------------------------------------------------------------

    def test_f_the_half_done_state_is_seen_resumed_or_discarded_and_the_preview_follows_it(self) -> None:
        """RF-022-14, UI-12, UI-14, UI-20, UI-11: con «Calcular» hecho y «Crear» pendiente, **el estado se ve** (el panel del plan lo dice con «Retomar el cálculo» y «Descartar el cálculo», aparte y con su
        icono y texto), el resumen persiste mientras la ventana está abierta, **retomar** abre la ventana de crear sin perder nada y **descartar** lo suelta todo (resumen, temporales, vista
        previa) sin tocar el proyecto; la vista previa se activa antes de calcular sin escribir, pasa a llevar lo calculado y se quita al descartar."""
        before, leftovers = self.state(), _temporaries()
        self.assertEqual(bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", preview=True, **self.form()), {"FINISHED"})
        self.assertTrue(self.plan.enabled())
        asked = self.plan.ask()
        self.assertEqual((asked.kind, asked.calculation), ("advances", None))
        self.assertEqual(self.state(), before, "la vista previa no escribe")
        held = self.calculate()
        self.assertIs(self.plan.ask().calculation, held.calculation, "tras calcular, la vista previa lleva lo calculado")
        self.assertIn("Plan pl01", self.plan_panels.pending())
        layout = FakeLayout()
        self.plan_panels.draw_plan(layout, SimpleNamespace(region=SimpleNamespace(width=300)))
        buttons = {item.text: item for item in layout.items if item.kind == "operator" and item.target == ADVANCES}
        self.assertEqual(set(buttons), {"Retomar el cálculo", "Descartar el cálculo"}, "el estado a medias se ve en el panel del plan")
        self.assertEqual(buttons["Descartar el cálculo"].icon, "TRASH")
        self.assertTrue(buttons["Descartar el cálculo"].properties.discard)
        self.assertTrue(buttons["Retomar el cálculo"].properties.confirm)
        self.assertEqual(self.res_plan.confirm_text(held), "Crear avances")
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        self.assertEqual(self.cls_of(ADVANCES).invoke(self.fake(confirm=True), context, None), {"RUNNING_MODAL"})
        self.assertEqual((dialog.call_args.kwargs["title"], dialog.call_args.kwargs["confirm_text"]), (held.title, "Crear avances"))
        self.assertIs(self.res_plan.calculation(), held, "retomar no pierde el cálculo")
        self.assertIn("Descartar el cálculo", self.drawn(confirm=True).texts(), "la ventana de crear lo ofrece aparte del botón principal")
        folder = held.calculation.folder
        self.assertEqual(bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", discard=True), {"FINISHED"})
        self.assertIsNone(self.res_plan.calculation())
        self.assertEqual((self.plan_panels.shown(), self.plan_panels.pending()), (("", ()), ""))
        self.assertFalse(self.plan.enabled(), "descartar quita la vista previa")
        self.assertFalse(folder.exists(), "ni los temporales")
        self.assertEqual((self.state(), _temporaries()), (before, leftovers))
        self.assertEqual(bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", discard=True), {"FINISHED"}, "descartar lo que no hay no falla")

    def test_f2_the_dialog_and_the_create_window_fit_at_three_scales_and_no_label_is_cut(self) -> None:
        """UI-01, UI-02, UI-26, UI-28, UI-34: el diálogo y la ventana de crear, dibujados con el modelo de alturas compartido, miden menos de 1001 px a 1,0, 1,25 y 1,5556 **plegados** y con lo avanzado
        desplegado, con ≤ 7 campos por cuadro; ninguna etiqueta se corta (``label_px`` ≤ el ancho) a las tres escalas, en español y en inglés; lo avanzado, plegado por defecto."""
        width = self.res_plan.DIALOG_WIDTH
        held = self.calculate()
        for advanced in (False, True):
            with self.subTest(avanzado=advanced):
                shown = self.drawn(show_advanced=advanced)
                self.assertEqual(dh.misfits(dh.height(shown), width), [], f"el diálogo: {dh.height(shown)} px")
                boxes: dict[int, int] = {}
                for item in shown.items:
                    if item.kind == "prop" and item.layout is not None:
                        boxes[id(item.layout)] = boxes.get(id(item.layout), 0) + 1
                self.assertLessEqual(max(boxes.values()), 7)
        confirm = self.drawn(confirm=True)
        self.assertEqual(dh.misfits(dh.height(confirm), width), [], f"la ventana de crear: {dh.height(confirm)} px")
        self.assertNotIn("Capa de contornos fijados", self.drawn().texts(), "lo avanzado, plegado")
        self.assertIn("Capa de contornos fijados", self.drawn(show_advanced=True).texts())
        limit = self.labels.dialog_width(width)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            self.plan_panels.show(held.title, self.plan_panels.advances_summary(held.calculation, version="V01"))
            for scale in SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    layouts = [self.drawn(show_advanced=True), self.drawn(confirm=True)]
                for layout in layouts:
                    for item in layout.items:
                        if item.kind != "label" or not item.text:
                            continue
                        with self.subTest(idioma=language, escala=scale, texto=item.text[:50]):
                            self.assertLessEqual(self.labels.label_px(item.text, icon=item.icon != "NONE", scale=scale), limit)
        self.i18n.set_language("es")
        self.plan_panels.show(held.title, self.plan_panels.advances_summary(held.calculation, version="V01"))
        for text in (*self.drawn(show_advanced=True).texts(), *self.drawn(confirm=True).texts()):
            self.assertEqual(us.violations(text), [], text)

    # --- g: cancelar crear ---------------------------------------------------------------------------------------------

    def test_g_cancelling_the_creation_midway_or_closing_the_window_leaves_nothing(self) -> None:
        """RF-022-29, UI-11, UI-15, UI-16: Esc **a mitad de crear los avances** (antes de la transacción y en ella), Cancelar la ventana de crear y cerrar el proyecto no dejan nada (huella idéntica,
        recuentos y temporales), sin cálculo, resumen ni vista previa; el progreso de crear sale con «Esc: cancelar» y Esc dice que no se ha creado nada."""
        before, leftovers = self.state(), _temporaries()
        for events in (1, 4):
            with self.subTest(eventos=events):
                self.calculate()
                modal = self.start_creating()
                for _ in range(events):
                    self.assertEqual(modal.modal(bpy.context, step_modals.TIMER), {"RUNNING_MODAL"})
                self.assertRegex(modal._status_text(self.res_plan.Progress("advances_create", 3, 7, "")), r"^Creando los avances… 42 % · Esc: cancelar$")
                self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
                self.assertTrue(any("no se han creado" in text for text in modal.report_log), modal.report_log)
                self.assertIsNone(self.res_plan.calculation())
                self.assertEqual(self.plan_panels.shown(), ("", ()))
                self.assertEqual((self.state(), _temporaries()), (before, leftovers))
        self.calculate()
        self.cls_of(ADVANCES).cancel(operator_self(self.cls_of(ADVANCES), confirm=True, in_steps=False), bpy.context)
        self.assertIsNone(self.res_plan.calculation(), "cancelar la ventana de crear suelta el cálculo")
        self.assertEqual((self.state(), _temporaries()), (before, leftovers))
        self.calculate()
        self.res_plan.project_changed(None)
        self.assertIsNone(self.res_plan.calculation(), "cambiar de proyecto suelta el cálculo")
        self.assertEqual((self.plan_panels.shown(), self.plan_panels.pending(), _temporaries()), (("", ()), "", leftovers))

    # --- h: crear --------------------------------------------------------------------------------------------------------

    def test_h_creating_writes_the_advances_and_the_tonnage_with_calculated_figures(self) -> None:
        """RF-022-12, RF-022-15, RF-022-20, RF-022-25, UI-18, UI-19: «Crear avances» (con el aviso de capacidad a la vista) escribe en **una** transacción ``res.advances`` (las excavaciones y los MDT
        de cada avance, los contornos, la tabla y la capa propuesta) y, encadenada, ``res.advance_tonnage``; sus cifras son CALCULADO con el código del plan; consta en la procedencia; el cálculo, el
        resumen y los temporales desaparecen; crear otra vez dice que no hay cálculo abierto; los avances de un plan se crean una vez por versión."""
        held = self.calculate()
        self.assertTrue([item for item in held.calculation.findings if item.code == "res.advance_capacity_deficit"], "el aviso de capacidad estaba a la vista antes de crear")
        calc, folder = held.calculation, held.calculation.folder
        counts = self.state()[0]
        self.assertEqual(self.create(), {"FINISHED"})
        operations = dict(self.rows("SELECT op_type, status FROM gb_operation WHERE op_type IN ('res.advances', 'res.advance_tonnage')"))
        self.assertEqual(operations, {"res.advances": "done", "res.advance_tonnage": "done"})
        names = {name for (name,) in self.rows("SELECT name FROM gb_dataset WHERE name LIKE '%pl01%'")}
        for wanted in ("res_exc_pl01_a1", "res_exc_pl01_a2", "res_mdt_pl01_a1", "res_mdt_pl01_a2", "res_pad_pl01", "res_adv_pl01", "res_apx_pl01", "res_atn_pl01"):
            self.assertIn(wanted, names)
        kinds = {kind for (kind,) in self.rows("SELECT DISTINCT kind FROM gb_figure WHERE scope LIKE '%pl01%'")}
        self.assertEqual(kinds, {"CALCULADO"})
        self.assertGreater(self.state()[0][3], counts[3], "las cifras del plan")
        self.assertEqual(self.advance_codes(), ("pl01",))
        self.assertIsNone(self.res_plan.calculation())
        self.assertEqual((self.plan_panels.shown(), self.plan_panels.pending()), (("", ()), ""))
        self.assertFalse(folder.exists(), "los temporales de calcular ya no están")
        self.assertEqual(len(calc.outcome.results), 4)
        with self.assertRaises(RuntimeError) as caught:
            self.create()
        self.assertIn("No hay un cálculo abierto: calcule antes", str(caught.exception))
        self.calculate()
        with self.assertRaises(RuntimeError) as caught:
            self.create()
        self.assertIn("ya tiene los avances del plan", str(caught.exception))
        self.assertIsNone(self.res_plan.calculation())

    def test_h2_creating_says_where_to_load_the_contours_and_the_surfaces_of_the_advances(self) -> None:
        """RF-022-17, RF-022-30, UI-09, UI-13, UI-23 (H3-5): al acabar «Crear avances» no sale nada en la vista (los avances se escriben, no se cargan) y la persona no sabe que hay que cargarlos:
        el informe de la orden dice, **una vez** y con su camino en los menús, que los contornos y el MDT de cada avance se cargan con «Proyecto ▸ … ▸ Cargar en la vista…» (el camino lo da el
        catálogo, no un texto escrito a mano), en los dos idiomas y sin ninguna clave interna; no abre ninguna ventana ni carga nada por su cuenta (UI-18)."""
        for language, wanted in (("es", "Cargar en la vista…"), ("en", "Load into the view…")):
            self.i18n.set_language(language)
            log: list[str] = []
            fake = self.fake(ADVANCES, report=lambda kind, text: log.append(text))
            fake._name = "Plan de prueba"
            plan = SimpleNamespace(periods=(1, 2, 3), fronts=(1, 2))
            chained = SimpleNamespace(created=SimpleNamespace(name="Plan de prueba", calculation=SimpleNamespace(prepared=SimpleNamespace(plan=plan))), tonnage=None, failure=None)
            before = len(bpy.data.objects)
            self.cls_of(ADVANCES)._registered(fake, chained)
            hints = [text for text in log if wanted in text]
            with self.subTest(language=language):
                self.assertEqual(len(hints), 1, log)
                self.assertIn(self.res_plan._where("geoblender.core_load_into_view"), hints[0])
                self.assertEqual(us.violations(hints[0]), [], hints[0])
                self.assertEqual(len(bpy.data.objects), before, "no carga nada por su cuenta")
                if language == "es":
                    self.assertIn("contornos", hints[0])
                    self.assertIn("MDT", hints[0])
        self.i18n.set_language("es")

    # --- i, j: las toneladas ---------------------------------------------------------------------------------------------

    def test_i_esc_after_the_advances_are_confirmed_leaves_them_and_says_the_tonnage_is_missing(self) -> None:
        """RF-022-20, RF-022-29, UI-11, UI-15: Esc mientras se pesan las toneladas encadenadas deja los avances **ya creados** (no se deshacen) y dice que **faltan las toneladas**; los
        indicadores de la procedencia se ponen al día y no queda cálculo, resumen ni temporales."""
        leftovers = _temporaries()
        self.calculate("pl03")
        modal = self.start_creating()
        self.assertEqual(self.events(modal, stop=lambda running: self.phase_of(running) == "advance_tonnage"), {"RUNNING_MODAL"})
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertTrue(any("faltan las toneladas" in text for text in modal.report_log), modal.report_log)
        self.assertEqual(self.advance_codes(), ("pl01", "pl03"), "los avances quedan hechos")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_dataset WHERE name = 'res_atn_pl03' AND status IN ('current', 'live', 'done')")[0][0], 0, "sin toneladas")
        self.assertIsNone(self.res_plan.calculation())
        self.assertEqual(self.plan_panels.shown(), ("", ()))
        self.assertEqual(_temporaries(), leftovers)

    def test_j_a_failure_of_only_the_tonnage_leaves_the_advances_and_says_why_the_tonnage_is_missing(self) -> None:
        """RF-022-13, RF-022-20, UI-09, UI-11: si solo falla la operación encadenada de las toneladas, los avances quedan hechos y el aviso dice **que faltan las toneladas y su causa**
        (``ChainedAdvances.failure``), sin clave interna y en los avisos de la sesión (que caducan); el cálculo se suelta."""
        self.calculate("pl04")
        self.ps.take_notices()
        error = self.messages.ResError("res.materials_missing", obj="Columna de materiales", field="units", value=0)

        def failing(*_args: Any, **_kwargs: Any) -> Any:
            raise error
            yield  # un generador: falla al pesar, no al llamar

        with mock.patch.object(self.tonnage_op, "chain_tonnage_steps", failing):
            self.assertEqual(self.create(), {"FINISHED"})
        self.assertEqual(self.advance_codes()[-1], "pl04", "los avances quedan hechos")
        notices = self.ps.take_notices()
        warning = next(text for text in notices if "faltan las toneladas" in text)
        self.assertIn("«Plan pl04»", warning)
        self.assertIn("columna de materiales", warning)
        self.assertEqual(us.violations(warning), [], warning)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_dataset WHERE name = 'res_atn_pl04' AND status IN ('current', 'live', 'done')")[0][0], 0)
        self.assertIsNone(self.res_plan.calculation())

    # --- j_b a j_d: volver a pedir las toneladas (T54, A-8) --------------------------------------------------------------------

    def live_tonnage(self, code: str) -> int:
        return int(self.rows("SELECT COUNT(*) FROM gb_dataset WHERE name = ? AND status IN ('current', 'live', 'done')", f"res_atn_{code}")[0][0])

    def operations_of(self, op_type: str) -> list[tuple[str, str]]:
        return [(uid, status) for uid, status in self.rows("SELECT uid, status FROM gb_operation WHERE op_type = ? ORDER BY rowid", op_type)]

    def test_j_b_asking_again_gives_the_tonnage_that_was_missing_without_touching_the_advances(self) -> None:
        """RF-022-20, RF-022-25, UI-13, UI-18 (A-8): con los avances de ``pl04`` hechos y sin toneladas (el fallo de la prueba anterior), «Volver a pedir las toneladas…» desde un guion las deja: una operación
        ``res.advance_tonnage`` nueva con su tabla ``res_atn_pl04`` y sus cifras CALCULADO; **ninguna operación de los avances** se hace ni se toca y la tabla de los avances es la misma; el estado
        de la orden (RF-022-28) está activo con los avances creados."""
        self.assertEqual(self.advance_codes()[-1], "pl04")
        self.assertEqual(self.live_tonnage("pl04"), 0, "faltan las toneladas")
        self.assertEqual(self.res_plan.reason_of(ASK), "")
        self.assertTrue(self.cls_of(ASK).poll(bpy.context))
        advances, tonnage = self.operations_of(self.provenance.ADVANCES), self.operations_of(self.provenance.ADVANCE_TONNAGE)
        table = self.rows("SELECT uid, content_sha256 FROM gb_dataset WHERE name = 'res_adv_pl04'")
        self.assertEqual(bpy.ops.geoblender.res_ask_advance_tonnage("EXEC_DEFAULT", plan="pl04", in_steps=False), {"FINISHED"})
        self.assertEqual(self.live_tonnage("pl04"), 1)
        self.assertEqual(self.operations_of(self.provenance.ADVANCES), advances, "los avances no se rehacen")
        after = self.operations_of(self.provenance.ADVANCE_TONNAGE)
        self.assertEqual(len(after), len(tonnage) + 1)
        self.assertEqual(after[-1][1], "done")
        self.assertEqual(self.rows("SELECT uid, content_sha256 FROM gb_dataset WHERE name = 'res_adv_pl04'"), table, "la tabla de los avances no cambia")
        kinds = {kind for (kind,) in self.rows("SELECT DISTINCT kind FROM gb_figure WHERE scope LIKE '%pl04%' AND key LIKE 'res.waste_swollen%'")}
        self.assertEqual(kinds, {"CALCULADO"})

    def test_j_c_closing_the_steps_with_esc_leaves_the_tonnage_as_it_was_and_says_so(self) -> None:
        """RF-022-29, RF-011-25, UI-10, UI-11, UI-16 (A-8): lanzada como lo hace la interfaz (en el modal, un paso por evento) con el avance en la barra de estado, Esc a mitad deja las toneladas
        que había **como estaban** (la tabla, las cifras y la operación hecha vigente) y dice que se canceló; la operación de Esc queda «cancelada» sin salidas."""
        self.assertEqual(self.live_tonnage("pl04"), 1)
        table = self.rows("SELECT uid, content_sha256 FROM gb_dataset WHERE name = 'res_atn_pl04'")
        figures = self.rows("SELECT COUNT(*) FROM gb_figure")[0][0]
        before = self.operations_of(self.provenance.ADVANCE_TONNAGE)
        self.assertEqual(bpy.ops.geoblender.res_ask_advance_tonnage("EXEC_DEFAULT", plan="pl04", in_steps=True), {"RUNNING_MODAL"})
        cls = self.cls_of(ASK)
        (modal,) = [op for op in bpy.context.window.modal_operators if isinstance(op, cls) and getattr(op, "_steps", None) is not None]
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        for _ in range(6):
            self.assertEqual(modal.modal(bpy.context, step_modals.TIMER), {"RUNNING_MODAL"})
        self.assertTrue(modal.progress_log, "avanza con progreso")
        self.assertIn("Pidiendo las toneladas… ", modal._status_text(SimpleNamespace(done=30, total=100)))
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertIn("Cancelado: no queda nada a medias y las toneladas del plan están como estaban", modal.report_log)
        self.assertEqual(self.rows("SELECT uid, content_sha256 FROM gb_dataset WHERE name = 'res_atn_pl04'"), table)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_figure")[0][0], figures)
        after = self.operations_of(self.provenance.ADVANCE_TONNAGE)
        self.assertEqual(after[: len(before)], before, "las operaciones de antes no cambian")
        self.assertEqual([status for _uid, status in after[len(before):]], ["cancelled"])
        self.assertEqual(self.live_tonnage("pl04"), 1)

    def test_j_d_the_dialog_says_what_it_does_before_doing_it_and_the_missing_tonnage_notice_says_where_to_ask(self) -> None:
        """RF-022-20, UI-13, UI-18, UI-19, UI-34 (A-8): invocar abre un diálogo corto (título de la orden, «Pedir las toneladas», el plan en una lista con el nombre de la persona) que **dice antes de
        hacerlo** que se pesa de nuevo y sustituye a lo que tiene el plan y que los avances y su geometría no se tocan, en los dos idiomas y sin claves internas; propone el plan elegido; y el aviso de
        «faltan las toneladas» dice **dónde pedirlas** con el camino del menú."""
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        cls = self.cls_of(ASK)
        for language, title, confirm, said, path in (
                ("es", "Volver a pedir las toneladas…", "Pedir las toneladas", "avances y su geometría no se tocan", "Planificación ▸ Avance y producción ▸ Volver a pedir las toneladas…"),
                ("en", "Ask for the tonnage again…", "Ask for the tonnage", "advances and their geometry are not touched", "Scheduling ▸ Advance and production ▸ Ask for the tonnage again…")):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                proposal = self.fake(ASK, plan=NONE)
                self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"})
                self.assertEqual((dialog.call_args.kwargs["title"], dialog.call_args.kwargs["confirm_text"], dialog.call_args.kwargs["width"]), (title, confirm, self.res_plan.DIALOG_WIDTH))
                self.assertIn(proposal.plan, [code for code, _name, _about in self.advances_module.export_plan_items(None, None) if code != NONE], "propone un plan con avances creados")
                layout = self.fake(ASK)
                cls.draw(layout, bpy.context)
                shown = " ".join(layout.layout.texts())
                self.assertIn(said, _plain(shown))
                self.assertEqual(us.violations(shown), [], shown)
                self.assertEqual([item.target for item in layout.layout.of_kind("prop")], ["plan"])
                warning = self.advances_module.res_plan._where(ASK)
                self.assertEqual(warning, path)
        self.i18n.set_language("es")
        told: list[str] = []
        error = self.messages.ResError("res.materials_missing", obj="Columna de materiales", field="units", value=0)
        modal = self.fake(ADVANCES, report=lambda kind, text: None)
        with mock.patch.object(self.advances_module.project_session, "notify", told.append):
            modal._tonnage_missing("Plan pl05", "V01", self.session.error_text(error))
        self.assertTrue(told and "faltan las toneladas" in told[0], told)
        self.assertIn("Planificación ▸ Avance y producción ▸ Volver a pedir las toneladas…", told[0])
        self.assertEqual(us.violations(told[0]), [], told[0])

    # --- k: exportar el plan ----------------------------------------------------------------------------------------------

    def test_k_exporting_the_plan_writes_the_csv_of_t36_and_never_over_an_input_or_an_existing_file(self) -> None:
        """RF-022-27, UI-09, UI-15, UI-18: «Exportar el plan…» escribe el CSV de T36 (el mismo que ``write_plan_csv`` sobre ``plan_export``, salvo la fecha de la exportación) **sin escribir nada en el
        proyecto**; rechaza un fichero que no es «.csv», uno **dentro del proyecto fuera de ``exports/``** (una entrada) y uno que existe sin «Sustituir» (el fichero no cambia), con su nombre; con
        «Sustituir» lo reemplaza; desde la interfaz, el fichero que existe abre la ventana de confirmar; el diálogo propone ``exports/<plan>_<revisión>.csv``."""
        target = Path(self.folder) / "salidas"
        target.mkdir(exist_ok=True)
        csv_file = target / "plan.csv"
        before = self.state()
        self.assertEqual(bpy.ops.geoblender.res_export_plan_csv("EXEC_DEFAULT", plan="pl01", filepath=str(csv_file)), {"FINISHED"})
        self.assertEqual(self.state(), before, "exportar no es una operación: nada se escribe en el proyecto")
        export = self.advance_export.plan_export(self.project, "pl01", version=self.v01.uid)
        wanted = self.advance_export.csv_bytes(export).decode("utf-8-sig").splitlines()
        found = csv_file.read_bytes().decode("utf-8-sig").splitlines()
        self.assertEqual(csv_file.read_bytes()[:3], b"\xef\xbb\xbf")
        self.assertEqual([line for line in found if not line.startswith("Fecha de la exportación")], [line for line in wanted if not line.startswith("Fecha de la exportación")])
        self.assertEqual(found[0], "Plan de avances;Plan pl01;pl01")
        bytes_before = csv_file.read_bytes()
        with self.assertRaises(RuntimeError) as caught:
            bpy.ops.geoblender.res_export_plan_csv("EXEC_DEFAULT", plan="pl01", filepath=str(csv_file))
        self.assertIn("plan.csv", str(caught.exception))
        self.assertEqual(csv_file.read_bytes(), bytes_before, "un fichero que existe no se sustituye sin «Sustituir»")
        self.assertEqual(bpy.ops.geoblender.res_export_plan_csv("EXEC_DEFAULT", plan="pl01", filepath=str(csv_file), overwrite=True), {"FINISHED"})
        for refused in (target / "plan.txt", Path(self.project.root) / "plan.csv"):
            with self.subTest(destino=refused.name):
                with self.assertRaises(RuntimeError):
                    bpy.ops.geoblender.res_export_plan_csv("EXEC_DEFAULT", plan="pl01", filepath=str(refused))
                self.assertFalse(refused.exists())
                self.assertEqual(self.state(), before)
        entry = next(path for path in Path(self.project.root).rglob("*.tif") if path.is_file())
        entry_before = entry.read_bytes()
        with self.assertRaises(RuntimeError):
            bpy.ops.geoblender.res_export_plan_csv("EXEC_DEFAULT", plan="pl01", filepath=str(entry), overwrite=True)
        self.assertEqual(entry.read_bytes(), entry_before, "una entrada del proyecto no se toca")
        asked: list[dict[str, Any]] = []
        with mock.patch.object(self.res_plan, "_invoke_later", lambda idname, _window, **values: asked.append({"idname": idname, **values})):
            self.assertEqual(bpy.ops.geoblender.res_export_plan_csv("EXEC_DEFAULT", plan="pl01", filepath=str(csv_file), interactive=True), {"CANCELLED"})
        self.assertEqual([item["idname"] for item in asked], [EXPORT], "el fichero que existe abre la ventana de confirmar")
        self.assertTrue(asked[0]["confirm"])
        select = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(fileselect_add=select))
        proposal = operator_self(self.cls_of(EXPORT), report=lambda kind, text: None, plan="", filepath="", overwrite=False, confirm=False, interactive=False,
                                 properties=SimpleNamespace(is_property_set=lambda name: False))
        self.assertEqual(self.cls_of(EXPORT).invoke(proposal, context, None), {"RUNNING_MODAL"})
        select.assert_called_once()
        self.assertEqual((proposal.plan, Path(proposal.filepath).parent, Path(proposal.filepath).name), ("pl01", Path(self.project.root) / "exports", export.default_name))

    def test_k2_exporting_works_in_read_only_and_from_a_superseded_version_and_says_why_it_cannot(self) -> None:
        """RF-022-27, RF-022-28, UI-13: «Exportar el plan…» **no es una operación**: se puede lanzar con el proyecto en solo lectura (el CSV, fuera del proyecto); sin ningún plan con los avances
        creados en la versión activa, su ``poll`` y su descripción dicen por qué y qué hacer (sin clave interna); «Avances por periodo…» en solo lectura, no."""
        target = Path(self.folder) / "salidas"
        target.mkdir(exist_ok=True)
        cls = self.cls_of(EXPORT)
        self.assertTrue(cls.poll(bpy.context))
        with mock.patch.object(self.project, "_status", self.project.status):
            self.project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
            self.assertEqual(self.res_plan.reason_of(EXPORT), "")
            self.assertTrue(cls.poll(bpy.context), "en solo lectura se puede exportar")
            self.assertEqual(bpy.ops.geoblender.res_export_plan_csv("EXEC_DEFAULT", plan="pl01", filepath=str(target / "solo_lectura.csv")), {"FINISHED"})
            reason = self.res_plan.reason_of(ADVANCES)
            self.assertTrue(reason.startswith("Proyecto en solo lectura: "), reason)
            with mock.patch.object(self.cls_of(ADVANCES), "poll_message_set") as said:
                self.assertFalse(self.cls_of(ADVANCES).poll(bpy.context))
            said.assert_called_once_with(reason)
        self.set_active(self.v02)
        self.addCleanup(self.set_active, self.v01)
        reason = self.res_plan.reason_of(EXPORT)
        self.assertEqual(reason, "No hay avances creados en esta versión: Planificación ▸ Avance y producción ▸ Avances por periodo…")
        with mock.patch.object(cls, "poll_message_set") as said:
            self.assertFalse(cls.poll(bpy.context))
        said.assert_called_once_with(reason)
        self.assertTrue(cls.description(bpy.context, mock.Mock(spec=[])).endswith(reason))
        self.assertEqual(us.violations(reason), [], reason)

    def test_k3_exporting_an_obsolete_plan_warns_with_its_cause_before_writing_and_in_the_status_and_still_exports(self) -> None:
        """RF-022-27, RF-022-25, UI-09, UI-11, UI-13, UI-18, UI-34, DIFF-022i: con el plan **al día**, exportar no avisa de nada (un solo informe: «exportado a …») y el selector no dice nada; cuando
        cambia un K y el plan queda **obsoleto**, el selector de ficheros dice **antes de escribir** «El plan «…» está obsoleto: cambió <lo que cambió>; el CSV lleva las cifras vigentes de la última
        vez que se calcularon» (en los dos idiomas, con el nombre del parámetro y no su clave); la orden lo avisa **antes de escribir** y **en la barra de estado** (el último informe, un aviso);
        exporta igualmente, sin escribir nada en el proyecto, y el CSV lleva la fila «Estado del plan; Obsoleto; <causa>»."""
        target = Path(self.folder) / "salidas"
        target.mkdir(exist_ok=True)
        cls = self.cls_of(EXPORT)
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(fileselect_add=mock.Mock(return_value={"RUNNING_MODAL"})))

        def run(name: str) -> tuple[list[tuple[str, str]], str, list[list[tuple[str, str]]], str]:
            """Invoca (el selector de ficheros), dibuja su panel y ejecuta: los informes, el panel como texto, los informes que había **al escribir** y el CSV."""
            said: list[tuple[str, str]] = []
            fake = operator_self(cls, report=lambda kind, text: said.append((next(iter(kind)), text)), plan="", filepath="", overwrite=True, confirm=False, interactive=False,
                                 properties=SimpleNamespace(is_property_set=lambda prop: False))
            self.assertEqual(cls.invoke(fake, context, None), {"RUNNING_MODAL"})
            fake.filepath = str(target / name)
            cls.draw(fake, context)
            panel = _plain(" ".join(fake.layout.texts()))
            written: list[list[tuple[str, str]]] = []
            real = self.advance_export.write_plan_csv

            def spy(*args: Any, **keywords: Any) -> Path:
                written.append(list(said))  # lo dicho cuando ya va a escribir
                return real(*args, **keywords)

            before = self.state()
            with mock.patch.object(self.advance_export, "write_plan_csv", spy):
                self.assertEqual(cls.execute(fake, context), {"FINISHED"})
            self.assertEqual(self.state(), before, "exportar no escribe nada en el proyecto, tampoco con el plan obsoleto")
            return said, panel, written, (target / name).read_bytes().decode("utf-8-sig")

        said, panel, written, data = run("al_dia.csv")
        self.assertEqual([kind for kind, _text in said], ["INFO"], "al día: solo «exportado»")
        self.assertNotIn("obsoleto", panel)
        self.assertEqual(written, [[]], "al día no se dijo nada antes de escribir")
        self.assertNotIn("Estado del plan;", data)
        unit = next(item for item in pdata.COLUMN if not item.useful)
        key = self.params.swell_key(unit.code)
        with self.project.write_transaction() as conn:
            self.core_params.ParameterStore(self.project).change(conn, key, value=unit.swell + 0.2, reason="Se cambia un valor del plan", version=self.v01.code, **h2.BY_HAND)
        label = {language: _module("core.params.model").parameter_label(key, language) for language in ("es", "en")}
        for language, lead, tail in (("es", "El plan «Plan pl01» está obsoleto: cambió ", "; el CSV lleva las cifras vigentes de la última vez que se calcularon"),
                                     ("en", "The plan «Plan pl01» is out of date: ", "; the CSV carries the figures of the last time they were calculated")):
            self.i18n.set_language(language)
            self.addCleanup(self.i18n.set_language, "es")
            with self.subTest(idioma=language):
                said, panel, written, data = run(f"obsoleto {language}.csv")
                warnings = [text for kind, text in said if kind == "WARNING"]
                self.assertTrue(warnings, said)
                notice = warnings[0]
                self.assertTrue(notice.startswith(lead) and notice.endswith(tail), notice)
                self.assertIn(label[language], notice)
                self.assertNotIn(key, notice)
                self.assertEqual(us.violations(notice), [], notice)
                self.assertIn(notice, panel, "el selector de ficheros lo dice antes de escribir")
                self.assertIn(notice, [text for _kind, text in written[0]], "lo avisa antes de escribir")
                self.assertEqual(said[-1][0], "WARNING", "el estado (el último informe) dice que se exportó y que está obsoleto")
                self.assertIn(f"obsoleto {language}.csv", said[-1][1])
                self.assertEqual(us.violations(said[-1][1]), [], said[-1][1])
                spanish_cause = _module("reserves.advance_export").stale_cause(self.project, "pl01", version=self.v01.uid)
                self.assertIn(f"Estado del plan;Obsoleto;{spanish_cause}", data, "el CSV (siempre en español) lleva su fila de estado")
        self.i18n.set_language("es")

    # --- l: propiedades y textos ----------------------------------------------------------------------------------------

    def test_l_the_properties_are_translated_hidden_ones_have_no_label_and_the_buttons_say_verb_and_object(self) -> None:
        """UI-19, UI-34, UI-08: cada propiedad visible del diálogo tiene nombre y descripción en español (por el catálogo); las que pone quien lanza la orden no se ven; los botones llevan verbo y objeto
        («Calcular», «Crear avances», «Vista previa», «Descartar el cálculo») y, en inglés, los mismos; los de exportar, nombre y descripción."""
        for idname, visible in ((ADVANCES, VISIBLE), (EXPORT, {"plan", "overwrite"})):
            properties = {prop.identifier: prop for prop in getattr(bpy.ops.geoblender, idname.split(".")[1]).get_rna_type().properties if prop.identifier != "rna_type"}
            for prop, found in properties.items():
                if found.is_hidden or prop in ("confirm", "in_steps", "preview", "discard", "interactive", "filter_glob", "check_existing"):
                    continue
                with self.subTest(orden=idname, propiedad=prop):
                    self.assertIn(prop, {*visible, "show_advanced", "filepath"})
                    self.assertTrue(found.name and found.description)
                    self.assertNotEqual(found.name, found.description)
        properties = {prop.identifier: prop for prop in bpy.ops.geoblender.res_compute_advances.get_rna_type().properties if prop.identifier != "rna_type"}
        self.assertEqual(set(properties) - set(HIDDEN), VISIBLE)
        for prop in ("confirm", "in_steps", "preview", "discard"):
            self.assertTrue(properties[prop].is_hidden, prop)
        held = self.calculate()
        self.assertEqual(self.res_plan.confirm_text(held), "Crear avances")
        self.assertIn("Vista previa", self.drawn().texts())
        self.i18n.set_language("en")
        self.assertEqual(self.res_plan.confirm_text(held), "Create advances")
        self.assertIn("Preview", self.drawn().texts())
        self.assertIn("Discard the calculation", self.drawn(confirm=True).texts())

    # --- z: desactivar Geoblender -----------------------------------------------------------------------------------------

    def test_z_deactivating_geoblender_with_a_calculation_open_removes_everything_and_activating_registers_again(self) -> None:
        """Principio 8, UI-11, UI-17: desactivar Geoblender con el cálculo abierto y la vista previa activa deja el cálculo, el resumen, los temporales y la vista previa quitados y la huella de Blender
        como estaba; activarlo otra vez registra de nuevo las dos órdenes (simétrico)."""
        held = self.calculate()
        folder = held.calculation.folder
        self.assertEqual(bpy.ops.geoblender.res_compute_advances("EXEC_DEFAULT", preview=True, **self.form()), {"FINISHED"})
        self.assertTrue(self.plan.enabled())
        res_plan, plan_panels = self.res_plan, self.plan_panels
        blender_ext.release()
        self.assertFalse(self.plan.enabled())
        self.assertIsNone(res_plan.calculation())
        self.assertEqual((plan_panels.shown(), plan_panels.pending()), (("", ()), ""))
        self.assertFalse(folder.exists(), "los temporales se borran")
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])
        blender_ext.enable()
        for idname in (ADVANCES, EXPORT):
            self.assertFalse(self.commands.is_provisional(self.cls_of(idname)))


if __name__ == "__main__":
    unittest.main()
