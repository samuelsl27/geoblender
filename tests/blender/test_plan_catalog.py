# SPDX-License-Identifier: GPL-3.0-or-later
"""El catálogo y el menú de las fases y los avances (spec 022, T39; HU-022-5; RF-022-28; D-1, H-6; plan 022 §5.3.3 y §5.5; UI-06, UI-08, UI-13, UI-34, UI-37).

- **Qué hay**: las ocho órdenes de R-50 («Definir fases…», «Comprobar fases…», «Reparar fases…», «Vértices replanteables de las fases…», «Cubicar por fase y banco», «Plan de avances…», «Avances por
  periodo…» y «Exportar el plan…») están en el catálogo y en el menú Planificación **en el orden de BS §8.10**; las tres de las fases tienen su clase real desde la T40 (``test_plan_phase_dialogs``), la de los vértices y la de la cubicación por fase desde la T41
  (``test_plan_vertices_op``), «Plan de avances…» desde la T42 (``test_plan_panel``) y las dos últimas desde la T43 (``test_plan_advances_op``): **ninguna de las ocho es ya provisional**.
- **El estado** (RF-022-28, UI-13; ``bl.ops.res_plan``): la comprobación de cada una (``commands.register_check``) dice **por qué** no se puede, en el idioma de Geoblender y con el mismo orden de causas
  que RF-011-26: sin proyecto, en solo lectura, con la versión activa no editable, y lo propio de cada una: sin fases en la versión («No hay fases en esta versión: Planificación ▸ Fases ▸ Definir fases…»), sin
  un plan («No hay un plan de avances: Planificación ▸ Plan de avances…»), sin capas que comprobar o sin versión activa. «Comprobar fases…» (desde la T56), «Vértices replanteables de las fases…» (desde la T41) y «Exportar el plan…» no escriben: se pueden usar en solo lectura y con la
  versión no editable. Sin una causa, la comprobación da "" (la orden se puede lanzar).
- **Registro simétrico**: ``res_plan.unregister()`` quita las comprobaciones y ``register()`` las pone, sin repetirse ni pisar la de otro.

Un proyecto para toda la clase (V01 activa y V02), sin ninguna capa, partición ni plan al principio: las pruebas se ejecutan en el orden de sus letras y cada una deja lo que la siguiente necesita. Se
ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import draw
from tests.support.trees import remove_tree

REASON = "Prueba del catálogo de las fases y los avances"
WEST, SOUTH, SIZE_M = 700_000.0, 4_400_000.0, 400.0
PHASE_CODE = "phs_001"
LAYERS_TYPE = "gis.test_plan_catalog"
DEFINE, CHECK, REPAIR = "geoblender.res_define_phases", "geoblender.res_check_phases", "geoblender.res_repair_phases"
VERTICES, VOLUMES = "geoblender.res_report_phase_vertices", "geoblender.res_compute_phase_volumes"
STAGES, ADVANCES, EXPORT = "geoblender.res_edit_stages", "geoblender.res_compute_advances", "geoblender.res_export_plan_csv"
ASK = "geoblender.res_ask_advance_tonnage"
CARRY = "geoblender.res_carry_roads"
SEVEN = (DEFINE, CHECK, REPAIR, VERTICES, STAGES, ADVANCES, VOLUMES)
"""Las siete de RF-022-28: activas con el proyecto en escritura y la versión activa editable."""
EIGHT = (*SEVEN, EXPORT)
TEN = (*EIGHT, CARRY, ASK)
"""Las ocho de la T39 a la T43, «Traer las pistas al avance siguiente…» (T65, RF-022-31) y, desde la T54 (A-8), «Volver a pedir las toneladas…»."""
PROVISIONAL: tuple[str, ...] = ()
"""Las que aún cubre su provisional: ninguna desde la T43 (las tres de las fases, T40; los vértices y la cubicación por fase, T41; «Plan de avances…», T42; las dos últimas, T43)."""
SCHEDULING = "GEOBLENDER_MT_ui_scheduling"
MENU_ORDER = (DEFINE, CHECK, REPAIR, "geoblender.res_create_phases_from_shells", VERTICES, VOLUMES, "geoblender.res_edit_production", STAGES, ADVANCES, CARRY,
              "geoblender.res_remove_advance_ramp", ASK, EXPORT,
              "geoblender.res_animate_phases")
"""Las órdenes de R-50, R-49, R-51 y R-54 del menú, en el orden de BS §8.10."""
NO_PROJECT = "Abra un proyecto"
NOT_EDITABLE = "V02 está en estado SUPERADO: cree una versión nueva a partir de ella"
NO_PHASES = "No hay fases en esta versión: Planificación ▸ Fases ▸ Definir fases…"
NO_PLAN = "No hay un plan de avances: Planificación ▸ Avance y producción ▸ Plan de avances…"
NO_SURFACES = "No hay superficies en el proyecto: Topografía ▸ Importar ▸ MDT ráster…"
NO_ADVANCES = "No hay avances creados en esta versión: Planificación ▸ Avance y producción ▸ Avances por periodo…"
NO_LAYERS = "No hay capas vectoriales en el proyecto: Topografía ▸ Importar ▸ Capas vectoriales…"
NO_VERSION = "Elija antes la versión activa: Proyecto ▸ Versiones ▸ Versión activa"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class PlanCatalogNoProjectTest(unittest.TestCase):
    """La extensión habilitada, sin ningún proyecto abierto."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.commands = _module("bl.ui.commands")
        cls.i18n = _module("core.i18n")

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def test_without_a_project_every_order_says_to_open_one(self) -> None:
        """RF-022-28, UI-13: sin proyecto abierto, las ocho órdenes están desactivadas con «Abra un proyecto» (también «Comprobar fases…» y «Exportar el plan…»: no hay nada que leer), y en inglés,
        «Open a project»."""
        cat = self.commands.catalog()
        for idname in TEN:
            with self.subTest(orden=idname):
                self.assertEqual(self.commands.not_applicable(bpy.context, cat.commands[idname]), NO_PROJECT)
        self.i18n.set_language("en")
        self.assertEqual(self.commands.not_applicable(bpy.context, cat.commands[STAGES]), "Open a project")

    def test_the_other_commands_of_the_menu_have_no_state_check_of_the_022(self) -> None:
        """RF-022-28: la 022 solo comprueba sus ocho órdenes: «Animar la evolución» (R-54), las conchas (R-49) y la producción (R-51) siguen sin comprobación propia."""
        for idname in ("geoblender.res_animate_phases", "geoblender.res_create_phases_from_shells", "geoblender.res_edit_production"):
            self.assertIsNone(self.commands.check_of(idname), idname)


class PlanCatalogStateTest(unittest.TestCase):
    """La extensión habilitada una vez y un proyecto con V01 activa y V02; sin capas, partición ni plan al principio."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t39-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("commands", "bl.ui.commands"), ("res_plan", "bl.ops.res_plan"),
                             ("res_ops", "bl.ops"), ("provisional", "bl.ui.provisional"), ("i18n", "core.i18n"), ("operations", "core.provenance.operations"),
                             ("provenance", "reserves.provenance"), ("res_store", "reserves.store"), ("phases_layer", "reserves.phases_layer"),
                             ("plan_model", "reserves.plan_model"), ("plan_store", "reserves.plan_store"), ("gis_vector", "gis.vector"), ("gis_store", "gis.store"), ("gis_raster", "gis.raster"), ("gis_grid", "gis.grid"),
                             ("datasets", "core.datasets"), ("builtin", "core.content.builtin"), ("contract", "core.provenance.contract")):
            setattr(cls, name, _module(module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(WEST, SOUTH, WEST + SIZE_M, SOUTH + SIZE_M), grid_step_m=2.0))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        store = _module("core.versions.store")
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = store.create_version(conn, cls.project, feature="avances", title="Avances", reason=REASON)
            cls.v02, _revision = store.create_version(conn, cls.project, feature="traida", title="Traída", reason=REASON)
        cls.project.refresh_header()
        cls.contract.register_operation(cls.contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(cls.contract.unregister_operation, LAYERS_TYPE)
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        cls.set_active(cls.v01)

    # --- El proyecto -----------------------------------------------------------------------------------------------

    @staticmethod
    def set_active(version: Any) -> None:
        assert bpy.ops.geoblender.core_set_active_version(version_uid="" if version is None else version.uid) == {"FINISHED"}

    @classmethod
    def square(cls) -> np.ndarray:
        origin = cls.project.origin
        x, y = float(origin.x0) + 10.0, float(origin.y0) + 10.0
        return np.array([[x, y], [x + 100.0, y], [x + 100.0, y + 100.0], [x, y + 100.0], [x, y]], dtype=np.float64)

    @classmethod
    def write_feature_layer(cls, name: str) -> None:
        """Una capa de entidades del proyecto (``gis_fea_…``) con un polígono, como la deja la 006."""
        srs = int(cls.project.record.crs_epsg)
        fields = (cls.gis_vector.FieldColumn("nombre", "nombre", "TEXT"),)
        found = cls.gis_vector.FeatureLayer("polygon", (1,), (((cls.square(),),),), fields, {"nombre": ("A",)})
        rows = cls.gis_store.feature_rows(found, srs)
        handle = cls.operations.begin_operation(cls.project, LAYERS_TYPE, settings={"name": name}, executor="blender")
        with cls.project.write_transaction() as conn:
            conn.execute(f'CREATE TABLE "{name}" (fid INTEGER PRIMARY KEY NOT NULL, geom {found.geometry_type}, "nombre" TEXT)')
            conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'features', ?, '', ?)", (name, name, srs))
            conn.execute("INSERT INTO gpkg_geometry_columns (table_name, column_name, geometry_type_name, srs_id, z, m) VALUES (?, 'geom', ?, ?, 0, 0)", (name, found.geometry_type, srs))
            conn.executemany(f'INSERT INTO "{name}" VALUES (?, ?, ?)', rows)
            handle.complete(conn, outputs=(cls.datasets.DatasetSpec(name, "gis", "vector", cls.datasets.Store.GPKG, name, reader=cls.builtin.GPKG_LAYER.id, role="features", crs_epsg=srs,
                                                                    input_uid=None, immutable=False),), message=REASON)

    @classmethod
    def write_partition(cls) -> None:
        """Una partición de una fase en V01, como la deja «Crear fases» (la capa ``res_phs_…`` de la versión)."""
        row = cls.phases_layer.PhaseLayerRow("A", 1, "explotación", True, False, 1, 4, 10_000.0, 400.0, None, None, ((cls.square(),),))
        handle = cls.operations.begin_operation(cls.project, cls.provenance.PHASES, settings={"code": PHASE_CODE, "name": "Fases de prueba", "mode": "rules"}, executor="blender",
                                                version=cls.v01.uid)
        with cls.res_store.ResultWriter(cls.project, handle) as out:
            out.layer(cls.provenance.PHASE_LAYER, PHASE_CODE, lambda conn, table: cls.phases_layer.write_phase_layer(conn, table, (row,), srs_id=int(cls.project.record.crs_epsg), label="V01"))
            out.commit(message="Fases de prueba")

    @classmethod
    def write_plan(cls) -> None:
        """Un plan de avances del proyecto: un periodo de un año y un frente sobre la fase A con todo el reparto (declarado en el ámbito del proyecto)."""
        model = cls.plan_model
        plan = model.Plan("pl01", "Plan de prueba", periods=(model.Period("a1", "Año 1", "years", years=1.0),),
                          fronts=(model.Front("f1", "Frente", ("A",), "azimuth", 90.0, None, None, None, None, {"a1": 100.0}),))
        declaration = cls.plan_store.Declaration(source="Valores sintéticos de prueba", decided_by="Samuel (IMGA)", reason=REASON, source_kind="document", kind="HIPÓTESIS")
        cls.plan_store.edit_plan(cls.project, plan, declaration)

    @classmethod
    def write_surface(cls, name: str) -> None:
        """Una rejilla del proyecto (la superficie de partida), como la deja la 006."""
        record = cls.project.record
        grid = cls.gis_grid.project_grid(record.window, float(record.grid_step_m))
        crs, vertical = cls.gis_store.project_references(cls.project)
        handle = cls.operations.begin_operation(cls.project, _module("gis.provenance").RESAMPLE, settings={"nombre": name}, executor="blender")
        library, library_version = _module("gis.crs").crs_library()
        with cls.gis_store.ResultWriter(cls.project, handle) as out:
            out.raster(name, cls.gis_raster.Raster(grid, np.full(grid.shape, 1100.0), crs, vertical))
            out.commit(software={library: library_version}, message=REASON)

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def reasons(self, *idnames: str) -> dict[str, str]:
        """Lo que dice la comprobación de cada orden ahora (los comandos del catálogo)."""
        cat = self.commands.catalog()
        return {idname: self.commands.not_applicable(bpy.context, cat.commands[idname]) for idname in idnames}

    def assertReasons(self, expected: dict[str, str], *, rest: str | None = None) -> None:  # noqa: N802
        """Lo de ``expected`` y, de las demás órdenes de las ocho, ``rest`` (si no es ``None``)."""
        found = self.reasons(*EIGHT)
        for idname in EIGHT:
            wanted = expected.get(idname, rest)
            if wanted is not None:
                with self.subTest(orden=idname):
                    self.assertEqual(found[idname], wanted)

    # --- Lo que hay ---------------------------------------------------------------------------------------------------

    def test_a_the_eight_orders_are_real_and_none_is_provisional_any_more(self) -> None:
        """RF-022-28, UI-13, UI-37: las ocho órdenes de R-50 tienen su clase real (las tres de las fases, T40; los vértices y la cubicación por fase, T41; «Plan de avances…», T42; «Avances por
        periodo…» y «Exportar el plan…», T43): **ninguna es provisional**, todas están disponibles (la entrada está entregada) y cada una tiene su comprobación de estado."""
        for idname in TEN:
            with self.subTest(orden=idname):
                cls = self.commands.registered_class(idname)
                self.assertIsNotNone(self.commands.check_of(idname))
                self.assertFalse(self.commands.is_provisional(cls))
                self.assertTrue(self.commands.is_available(idname))
        self.assertEqual({cls.bl_idname for cls in self.res_plan.classes}, {DEFINE, CHECK, REPAIR, VERTICES, VOLUMES}, "las de ``res_plan``; las otras, en ``res_plan_edit`` y ``res_plan_advances``")

    def test_b_the_scheduling_menu_draws_them_in_the_order_of_bs_and_disabled(self) -> None:
        """RF-022-28 (BS §8.10, UI-13): el menú Planificación dibuja las órdenes de las fases y los avances en el orden de BS §8.10, con su rótulo en español, y las dos de R-50 que aún no tienen
        clase real desactivadas (provisionales); en inglés, con los rótulos en inglés (UI-34); ningún texto es una clave interna (UI-08)."""
        cat = self.commands.catalog()
        for language in ("es", "en"):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                layout = draw(bpy.types.GEOBLENDER_MT_ui_scheduling, bpy.context)
                shown = [item for item in layout.of_kind("operator") if item.target in MENU_ORDER]
                self.assertEqual([item.target for item in shown], list(MENU_ORDER))
                for item in shown:
                    command = cat.commands[item.target]
                    self.assertEqual(item.text, command.label_es if language == "es" else command.label)
                    self.assertNotIn("res_", item.text)
                    self.assertNotIn("geoblender.", item.text)
                    if item.target in PROVISIONAL:
                        self.assertFalse(item.enabled, f"{item.target}: provisional, desactivada")

    # --- El estado ----------------------------------------------------------------------------------------------------

    def test_d_without_an_active_version_the_ones_that_read_phases_ask_for_one(self) -> None:
        """RF-022-28, RF-011-20 (UI-13): sin versión activa, las que escriben en una versión («Definir fases…», «Reparar fases…») siguen activas (al lanzarlas piden elegir o crear una, como las de
        la cubicación) y «Plan de avances…» también (el plan es del proyecto); «Vértices replanteables…» y «Cubicar por fase y banco» piden antes la versión activa; «Avances por periodo…», antes un
        plan; «Comprobar fases…», antes una capa; y «Exportar el plan…», un plan."""
        self.set_active(None)
        self.addCleanup(self.set_active, self.v01)
        self.assertReasons({DEFINE: "", REPAIR: "", STAGES: "", CHECK: NO_LAYERS, VERTICES: NO_VERSION, VOLUMES: NO_VERSION, ADVANCES: NO_PLAN, EXPORT: NO_PLAN})

    def test_e_with_an_editable_version_and_nothing_else_each_one_says_what_is_missing(self) -> None:
        """RF-022-28, UI-13: con V01 activa (editable) y el proyecto en escritura, sin capas, partición ni plan: «Definir fases…», «Reparar fases…» y «Plan de avances…» activas ("");
        «Comprobar fases…» dice que no hay capas («Topografía ▸ Importar ▸ Capas vectoriales…»); «Vértices replanteables…» y «Cubicar por fase y banco», «No hay fases en esta versión: Planificación ▸ Fases ▸
        Definir fases…»; y «Avances por periodo…» y «Exportar el plan…», «No hay un plan de avances: Planificación ▸ Avance y producción ▸ Plan de avances…»."""
        self.set_active(self.v01)
        self.assertReasons({DEFINE: "", REPAIR: "", STAGES: "", CHECK: NO_LAYERS, VERTICES: NO_PHASES, VOLUMES: NO_PHASES, ADVANCES: NO_PLAN, EXPORT: NO_PLAN})
        self.i18n.set_language("en")
        self.assertReasons({VERTICES: "No phases in this version: Scheduling ▸ Phases ▸ Define phases…", ADVANCES: "There is no advances plan: Scheduling ▸ Advance and production ▸ Advances plan…",
                            CHECK: "There are no vector layers in the project: Topography ▸ Import ▸ Vector layers…"}, rest=None)

    def test_f_a_vector_layer_lets_the_check_run(self) -> None:
        """RF-022-28, UI-13: con una capa de entidades importada (``gis_fea_…``), «Comprobar fases…» está activa; lo demás no cambia."""
        self.write_feature_layer("gis_fea_fases")
        self.assertReasons({DEFINE: "", REPAIR: "", STAGES: "", CHECK: "", VERTICES: NO_PHASES, VOLUMES: NO_PHASES, ADVANCES: NO_PLAN, EXPORT: NO_PLAN})

    def test_g_a_partition_of_the_active_version_enables_vertices_and_volumes(self) -> None:
        """RF-022-28, UI-13: con una partición en fases en V01, «Vértices replanteables…» y «Cubicar por fase y banco» están activas; «Avances por periodo…» sigue pidiendo un plan."""
        self.write_partition()
        self.assertReasons({DEFINE: "", REPAIR: "", STAGES: "", CHECK: "", VERTICES: "", VOLUMES: "", ADVANCES: NO_PLAN, EXPORT: NO_PLAN})

    def test_h_a_plan_enables_the_advances_and_the_export(self) -> None:
        """RF-022-28, UI-13: con un plan de avances en el proyecto y la partición de V01, «Avances por periodo…» pide además **una superficie de la que partir** («No hay superficies en el proyecto: …»;
        T43) y, con una, está activa; «Exportar el plan…» pide **unos avances creados en la versión activa** (sin ellos no hay qué exportar) y dice qué hacer; las demás dan "" (se pueden lanzar)."""
        self.write_plan()
        self.assertReasons({ADVANCES: NO_SURFACES, EXPORT: NO_ADVANCES}, rest="")
        self.write_surface("gis_dtm_partida")
        self.assertReasons({EXPORT: NO_ADVANCES}, rest="")

    def test_i_the_partition_is_of_a_version_so_another_version_has_none(self) -> None:
        """RF-022-28, UI-13 (RF-022-01: la partición es de una versión): con V02 activa (sin partición), «Vértices replanteables…», «Cubicar por fase y banco» y «Avances por periodo…» (que
        necesita una partición aunque haya plan) dicen «No hay fases en esta versión»; las demás siguen activas; al volver a V01, todo se puede."""
        self.set_active(self.v02)
        self.addCleanup(self.set_active, self.v01)
        self.assertReasons({VERTICES: NO_PHASES, VOLUMES: NO_PHASES, ADVANCES: NO_PHASES, EXPORT: NO_ADVANCES}, rest="")
        self.set_active(self.v01)
        self.assertReasons({EXPORT: NO_ADVANCES}, rest="")

    def test_j_a_read_only_project_disables_the_ones_that_write_but_not_the_ones_that_only_read_or_export(self) -> None:
        """RF-022-28, UI-13, D-29 de la 011, DIFF-022f: con el proyecto en solo lectura, las órdenes de RF-022-28 que escriben («Definir fases…», «Reparar fases…», «Plan de avances…», «Avances por
        periodo…» y «Cubicar por fase y banco») están desactivadas con «Proyecto en solo lectura: …» (el mismo texto que las de la cubicación); las tres que solo leen o exportan («Comprobar fases…»,
        «Vértices replanteables de las fases…» y «Exportar el plan…») siguen activas (cada una con lo suyo: una capa, una partición y unos avances) y el menú las dibuja activas, en los dos
        idiomas; al volver a escritura, todo se puede."""
        project = self.project
        readers = {CHECK: "", VERTICES: "", EXPORT: NO_ADVANCES}
        with mock.patch.object(project, "_status", project.status):
            project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
            reason = self.session.write_unavailable()
            self.assertTrue(reason.startswith("Proyecto en solo lectura: "), reason)
            self.assertReasons(readers, rest=reason)
            self.assertEqual(self.reasons(ASK, CARRY), {ASK: reason, CARRY: reason})
            for language in ("es", "en"):
                self.i18n.set_language(language)
                shown = {item.target: item.enabled for item in draw(bpy.types.GEOBLENDER_MT_ui_scheduling, bpy.context).of_kind("operator") if item.target in TEN}
                with self.subTest(idioma=language):
                    self.assertTrue(shown[CHECK] and shown[VERTICES], shown)
                    self.assertFalse(any(shown[idname] for idname in (DEFINE, REPAIR, STAGES, ADVANCES, VOLUMES, CARRY, ASK)), shown)
            self.i18n.set_language("en")
            self.assertEqual(self.reasons(DEFINE)[DEFINE], self.session.write_unavailable())
            self.assertEqual(self.reasons(CHECK), {CHECK: ""})
            self.i18n.set_language("es")
        self.assertReasons({EXPORT: NO_ADVANCES}, rest="")

    def test_k_a_version_that_is_not_editable_disables_the_ones_that_write_with_its_cause(self) -> None:
        """RF-022-28, UI-13, RF-009-21, DIFF-022f: con la versión activa SUPERADO («V02 está en estado SUPERADO: cree una versión nueva a partir de ella»), las órdenes de RF-022-28 que escriben se
        desactivan con ese texto (la causa manda sobre «No hay fases»); «Comprobar fases…» y «Exportar el plan…» siguen activas y «Vértices replanteables de las fases…» también (V02 no tiene
        partición y lo dice); con V01, todo se puede."""
        with self.project.write_transaction() as conn:  # V02 VIGENTE y después SUPERADO
            conn.execute("UPDATE gb_version SET status = 'VIGENTE' WHERE uid = ?", (self.v02.uid,))
            conn.execute("UPDATE gb_version SET status = 'SUPERADO', reason_closed = ? WHERE uid = ?", (REASON, self.v02.uid))
        self.set_active(self.v02)
        self.addCleanup(self.set_active, self.v01)
        self.assertReasons({EXPORT: NO_ADVANCES, VERTICES: NO_PHASES, CHECK: ""}, rest=NOT_EDITABLE)
        self.set_active(self.v01)
        self.assertReasons({EXPORT: NO_ADVANCES}, rest="")

    def test_k_b_asking_the_tonnage_again_needs_a_writable_project_an_editable_version_and_created_advances(self) -> None:
        """RF-022-28, UI-13, A-8: «Volver a pedir las toneladas…» **escribe** (una operación de versión que sustituye a la anterior): pide el proyecto en escritura, la versión activa editable y **unos
        avances creados en ella**, y cada causa se dice con su texto («No hay avances creados en esta versión: Planificación ▸ Avance y producción ▸ Avances por periodo…»); no pide un plan ni una
        superficie; con los avances creados (aquí, lo que lee el estado) y V01 activa, está activa; en inglés, con el camino en inglés."""
        self.set_active(self.v01)
        self.assertEqual(self.reasons(ASK), {ASK: NO_ADVANCES})
        with mock.patch.object(self.res_plan.plan_state, "has_advances", return_value=True):
            self.assertEqual(self.reasons(ASK), {ASK: ""})
            self.assertTrue(self.commands.registered_class(ASK).poll(bpy.context))
            self.i18n.set_language("en")
            self.assertEqual(self.reasons(ASK), {ASK: ""})
            self.i18n.set_language("es")
            self.set_active(None)
            self.addCleanup(self.set_active, self.v01)
            self.assertEqual(self.reasons(ASK), {ASK: NO_VERSION})
            self.set_active(self.v02)  # SUPERADO desde test_k
            self.assertEqual(self.reasons(ASK), {ASK: NOT_EDITABLE})
            self.set_active(self.v01)
            project = self.project
            with mock.patch.object(project, "_status", project.status):
                project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
                self.assertTrue(self.reasons(ASK)[ASK].startswith("Proyecto en solo lectura: "), self.reasons(ASK))
        self.i18n.set_language("en")
        self.assertEqual(self.reasons(ASK), {ASK: "No advances have been created in this version: Scheduling ▸ Advance and production ▸ Advances by period…"})

    def test_k_c_bringing_the_roads_needs_a_writable_project_an_editable_version_and_created_advances(self) -> None:
        """RF-022-31, RF-022-28, UI-13 (T65): «Traer las pistas al avance siguiente…» **escribe** (crea pistas y las calcula en la versión): pide el proyecto en escritura, la versión activa editable y
        **unos avances creados en ella** (de ahí salen el MDT de cada periodo), y cada causa se dice con su texto; con avances y V01 activa, está activa; **en solo lectura y con la versión no
        editable está desactivada con su motivo**, en los dos idiomas y con el camino del menú."""
        self.set_active(self.v01)
        self.assertEqual(self.reasons(CARRY), {CARRY: NO_ADVANCES})
        with mock.patch.object(self.res_plan.plan_state, "has_advances", return_value=True):
            self.assertEqual(self.reasons(CARRY), {CARRY: ""})
            self.assertTrue(self.commands.registered_class(CARRY).poll(bpy.context))
            self.i18n.set_language("en")
            self.assertEqual(self.reasons(CARRY), {CARRY: ""})
            self.i18n.set_language("es")
            self.set_active(None)
            self.addCleanup(self.set_active, self.v01)
            self.assertEqual(self.reasons(CARRY), {CARRY: NO_VERSION})
            self.set_active(self.v02)  # SUPERADO desde test_k
            self.assertEqual(self.reasons(CARRY), {CARRY: NOT_EDITABLE})
            self.set_active(self.v01)
            project = self.project
            with mock.patch.object(project, "_status", project.status):
                project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
                reason = self.reasons(CARRY)[CARRY]
                self.assertTrue(reason.startswith("Proyecto en solo lectura: "), reason)
                self.assertFalse(self.commands.registered_class(CARRY).poll(bpy.context))
        self.i18n.set_language("en")
        self.assertEqual(self.reasons(CARRY), {CARRY: "No advances have been created in this version: Scheduling ▸ Advance and production ▸ Advances by period…"})

    # --- El registro --------------------------------------------------------------------------------------------------

    def test_l_the_checks_are_registered_and_removed_symmetrically(self) -> None:
        """RF-022-28 (registro simétrico, ``geoblender/AGENTS.md``): ``res_plan.unregister()`` quita las ocho comprobaciones y ``register()`` las vuelve a poner; repetir cualquiera de las dos no
        cambia nada; y no pisa ni quita la comprobación que otro puso a la orden."""
        self.addCleanup(self.res_plan.register)
        self.res_plan.unregister()
        self.res_plan.unregister()
        for idname in TEN:
            self.assertIsNone(self.commands.check_of(idname), idname)
        self.assertEqual(self.reasons(*TEN), {idname: "" for idname in TEN}, "sin comprobación, nada que decir (lo demás lo dice su poll)")
        self.res_plan.register()
        self.res_plan.register()
        found = {idname: self.commands.check_of(idname) for idname in TEN}
        self.assertTrue(all(found.values()))
        self.res_plan.unregister()
        other = mock.Mock(return_value="otro")
        self.commands.register_check(STAGES, other)
        self.addCleanup(self.commands.unregister_check, STAGES)
        self.res_plan.register()
        self.assertIs(self.commands.check_of(STAGES), other, "la de otro no se pisa")
        self.res_plan.unregister()
        self.assertIs(self.commands.check_of(STAGES), other, "ni se quita")

    def test_m_the_module_is_part_of_the_operators_package(self) -> None:
        """RF-022-28 (registro de ``bl.ops``): ``bl.ops.res_plan`` está en el paquete de operadores (sus ``classes`` se suman a las de ``bl.ops`` y su ``register``/``unregister`` los llama el del
        paquete)."""
        import inspect

        self.assertIs(self.res_ops.res_plan, self.res_plan)
        source = inspect.getsource(self.res_ops)
        self.assertIn("res_plan.register()", source)
        self.assertIn("res_plan.unregister()", source)
        self.assertIn("res_plan.classes", source)
