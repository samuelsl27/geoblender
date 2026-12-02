# SPDX-License-Identifier: GPL-3.0-or-later
"""Las fases y los avances en la escena y sus fichas (spec 022, T37; HU-022-5; RF-022-30; ADR-0032, ADR-0033, ADR-0034; plan 022 §5.5; UI-07, UI-08, UI-11, UI-25, UI-26, UI-29, UI-31, UI-36).

- **Los tipos** ``PHASE`` y ``ADVANCE`` están en ``OBJECT_KINDS``, en el catálogo de aspecto (color predefinido de la paleta de los planes, con 3:1 sobre los dos temas, UI-30 y UI-31) y en las ramas de la vista;
  sus cargadores (``bl.scene.phase_views``: ``res_phs_`` y ``res_pad_``) los da ``views.loader_for`` y se quitan al deshabilitar (registro simétrico).
- **Cargar en la vista** crea **un objeto por fase** y **uno por contorno de avance** (frente y periodo), en alambre, en **coordenadas locales** al GeoOrigin con matriz identidad (la ida y vuelta a
  ±8 km del origen, ≤ 0,5 mm: ADR-0005), con el color de su orden **y** su nombre a la vista (color y rótulo, nunca solo color), regenerables.
- **Regenerar la vista no pierde el aspecto**: lo guardado en el proyecto (ADR-0033) vuelve a los objetos nuevos; lo que nadie guardó queda como lo pone el cargador.
- **La ficha** de «Elemento activo» de una fase y de un avance (``bl.ui.plan_card``, por ``view_panels.register_object_lines``) enseña lo guardado, sin calcular, con el lugar de «Ir a» de cada
  hallazgo y sin claves internas.
- **Los nombres y las cifras** (T57; H3-1 y H3-7; UI-07, UI-08): los objetos de la vista, la lista de «Cargar en la vista…», el título de la ficha y sus entradas dicen el nombre que dio la persona
  («Fases de la cantera», «Plan de la cantera») y nunca ``phs_01`` ni ``pl01``; la ficha de **una** fase lista solo **sus** cifras, con el formato de su magnitud (nada de «343,370646041247 m»); la
  leyenda de la vista previa dice la superficie y la partición con su nombre; y el campo de la producción lleva el separador de miles.

- **La vista 3D de las fases y los avances** (T60; H3-4 y H3-5; UI-25, UI-28, UI-30, UI-31): se dibujan con **su color** (el alambre de Blender de la vista sólida es negro del tema: lo dibuja encima la superposición
  de ``bl.draw.look``), cada objeto lleva su **rótulo en un punto de dentro de su geometría** (nunca en el origen de la escena, donde coinciden todos) y se pinta sobre un fondo oscuro con 4,5:1 en los dos
  temas, «Cargar en la vista…» **encuadra** lo cargado y ofrece **el MDT y la excavación de cada avance** (con el nombre que dio la persona).

El proyecto se escribe con las funciones del dominio (``reserves.store.ResultWriter``: una partición de tres fases lejos del origen y los contornos de un plan de dos periodos), no con el cálculo
(que prueban las unitarias con proyecto): aquí se prueba lo de ``bpy``. Se ejecuta con ``tools/run_blender_tests.py``.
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
from tests.support import ui_strings as us
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.trees import remove_tree

REASON = "Prueba de las fases y los avances en la vista"
WEST, SOUTH, SIZE_M = 700_000.0, 4_400_000.0, 400.0
PHASES = (("A", 1, True, 8000.0, 8000.0), ("B", 2, True, -8000.0, -8000.0), ("C", 3, False, 8000.0, -8000.0))
"""Fase, orden, si cuenta y dónde está respecto al origen (m): a ±8 km, donde un float32 pierde casi medio milímetro."""
PHASE_CODE = "phs_01"
PLAN_CODE = "pl01"
PARTITION_NAME = "Fases de la cantera"
PLAN_NAME = "Plan de la cantera"
PERIMETER_M = 343.370646041247
"""Un perímetro como lo calcula el cálculo, con 12 decimales: el formato de la ficha lo deja en «343,37 m»."""
POSITION_M = 27.44084052812602
"""La posición de un frente, con 14 decimales (H3-7)."""
CONTOURS = (("f1", "Frente oeste", "a1", "Año 1", False), ("f1", "Frente oeste", "a2", "Año 2", True))
TOLERANCE_MM = 0.5


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class PlanViewsTest(unittest.TestCase):
    """La extensión habilitada una vez, un proyecto con V01 activa y sus fases y avances escritos."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t37-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("views", "bl.scene.views"), ("appearance", "bl.scene.appearance"),
                             ("phase_views", "bl.scene.phase_views"), ("view_panels", "bl.ui.view_panels"), ("plan_card", "bl.ui.plan_card"), ("i18n", "core.i18n"),
                             ("georef", "core.georef"), ("catalog", "core.appearance.catalog"), ("operations", "core.provenance.operations"), ("figures", "core.provenance.figures"),
                             ("provenance", "reserves.provenance"), ("res_table", "reserves.table"), ("res_plan_format", "reserves.plan_format"), ("res_store", "reserves.store"), ("phases_layer", "reserves.phases_layer"),
                             ("advance_layer", "reserves.advance_layer"), ("props_core", "bl.props.core"), ("style", "bl.draw.style"), ("look", "bl.draw.look"),
                             ("scene_labels", "bl.draw.scene_labels"), ("contrast", "core.appearance.contrast"), ("plan_labels", "reserves.plan_labels"), ("registry", "core.datasets.registry"),
                             ("live", "core.provenance.view"), ("advance_figures", "reserves.advance_figures"), ("gis_raster", "gis.raster"), ("gis_grid", "gis.grid"), ("gis_store", "gis.store"),
                             ("gis_writer", "gis.geotiff.writer"), ("plan_model", "reserves.plan_model"), ("plan_store", "reserves.plan_store")):
            setattr(cls, name, _module(module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(WEST, SOUTH, WEST + SIZE_M, SOUTH + SIZE_M), grid_step_m=2.0))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = _module("core.versions.store").create_version(conn, cls.project, feature="avances", title="Avances", reason=REASON)
        cls.project.refresh_header()
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        cls.srs = int(cls.project.record.crs_epsg)
        cls.write_partition()
        cls.write_plan()
        cls.plan_store.edit_plan(cls.project, cls.plan_model.Plan(code=PLAN_CODE, name=PLAN_NAME, periods=tuple(cls.plan_model.Period(code=period, name=name) for _f, _fn, period, name, _x in CONTOURS),
                                                                  fronts=(cls.plan_model.Front(code="f1", name="Frente oeste", domain=("A",), shares={"a1": 100.0, "a2": 100.0}),)),
                                  cls.plan_store.Declaration("Valores de prueba", "Samuel (IMGA)", "Plan de prueba de la vista", "document", "ADOPTADO"))  # la estructura del plan (res_plan…): de ahí salen los nombres de sus periodos

    # --- El proyecto -----------------------------------------------------------------------------------------------

    @classmethod
    def square(cls, shift_x: float, shift_y: float, side: float = 100.0) -> np.ndarray:
        """Un anillo cerrado y antihorario de ``side`` m de lado a ``shift`` del origen del proyecto (absolutas float64)."""
        origin = cls.project.origin
        x, y = float(origin.x0) + shift_x, float(origin.y0) + shift_y
        return np.array([[x, y], [x + side, y], [x + side, y + side], [x, y + side], [x, y]], dtype=np.float64)

    @classmethod
    def write_partition(cls) -> None:
        rows = tuple(cls.phases_layer.PhaseLayerRow(name, order, "explotación", counts, False, 1, 4, 10_000.0, PERIMETER_M, None, None, ((cls.square(x, y),),))
                     for name, order, counts, x, y in PHASES)
        findings = (cls.phases_layer.FindingRow("res.phase_sliver", "warning", "A", "", 12.5, 1.5, "Una astilla de 12,5 m² en la fase «A»", (float(cls.project.origin.x0) + 8010.0,
                                                                                                                                            float(cls.project.origin.y0) + 8010.0)),)
        handle = cls.operations.begin_operation(cls.project, cls.provenance.PHASES, settings={"code": PHASE_CODE, "name": PARTITION_NAME, "mode": "repair"}, executor="blender",
                                                version=cls.v01.uid)
        specs = []
        for row in rows:
            scope = {"phase": row.name, "partition": PHASE_CODE}
            specs += [cls.figures.FigureSpec("res.phase_area_m2", row.area_m2, "m2", scope=scope), cls.figures.FigureSpec("res.phase_perimeter_m", row.perimeter_m, "m", scope=scope),
                      cls.figures.FigureSpec("res.phase_vertices", float(row.vertices), "-", scope=scope)]
        with cls.res_store.ResultWriter(cls.project, handle) as out:
            out.layer(cls.provenance.PHASE_LAYER, PHASE_CODE, lambda conn, table: cls.phases_layer.write_phase_layer(conn, table, rows, srs_id=cls.srs, label="V01"))
            out.layer(cls.provenance.PHASE_FINDINGS, PHASE_CODE, lambda conn, table: cls.phases_layer.write_finding_layer(conn, table, findings, srs_id=cls.srs, label="V01"))
            out.commit(figures=tuple(specs), message="Fases de prueba")

    @classmethod
    def write_plan(cls) -> None:
        import datetime

        contours = []
        for index, (front, front_name, period, period_name, fixed) in enumerate(CONTOURS):
            ring = cls.square(-8000.0 + 200.0 * index, 8000.0)
            contours.append(cls.advance_layer.ContourRow(front, front_name, period, period_name, datetime.date(2027 + index, 1, 1), datetime.date(2028 + index, 1, 1), 1.0, 20.0 + index,
                                                         99_000.0, 100_000.0, -1.0, "t", fixed, ((ring,),)))
        findings = (cls.advance_layer.FindingRow("res.advance_wall", "warning", "a2", "f1", None, 10.0, None, 14.5, "Avance «Año 2»: una pared de 87,0° de inclinación",
                                                 (float(cls.project.origin.x0) - 7990.0, float(cls.project.origin.y0) + 8010.0)),)
        handle = cls.operations.begin_operation(cls.project, cls.provenance.ADVANCES, settings={"code": PLAN_CODE, "name": PLAN_NAME}, executor="blender", version=cls.v01.uid)
        with cls.res_store.ResultWriter(cls.project, handle) as out:
            out.layer(cls.provenance.ADVANCE_CONTOURS, PLAN_CODE, lambda conn, table: cls.advance_layer.write_contour_layer(conn, table, contours, srs_id=cls.srs, label="V01"))
            out.layer(cls.provenance.ADVANCE_FINDINGS, PLAN_CODE, lambda conn, table: cls.advance_layer.write_finding_layer(conn, table, findings, srs_id=cls.srs, label="V01"))
            figures = tuple(cls.figures.FigureSpec("res.advance_position_m", POSITION_M + index, "m", scope={"plan": PLAN_CODE, "advance": period, "front": front})
                            for index, (front, _front_name, period, _period_name, _fixed) in enumerate(CONTOURS))
            cls.write_grids(out)
            out.commit(figures=figures, message="Avances de prueba")

    @classmethod
    def write_grids(cls, out: Any) -> None:
        """La excavación y el MDT de cada periodo del plan (``res_exc_`` y ``res_mdt_``), como los deja «Crear avances»: una rejilla del proyecto de 200 × 200 celdas de 2 m, la excavación con ``NaN``
        fuera de su ventana, y adoptadas por la operación (su temporal, fuera del proyecto)."""
        record = cls.project.record
        grid = cls.gis_grid.project_grid(record.window, float(record.grid_step_m))
        crs, vertical = cls.gis_store.project_references(cls.project)
        temporary = cls.folder / "temporales"
        temporary.mkdir(exist_ok=True)
        for index, (_front, _front_name, period, _period_name, _fixed) in enumerate(CONTOURS):
            surface = np.full(grid.shape, 1000.0 - 5.0 * index)
            window = np.full(grid.shape, np.nan)
            window[:100, :100] = surface[:100, :100] - 10.0
            for family, values in ((cls.provenance.ADVANCE_SURFACE, surface), (cls.provenance.ADVANCE_EXCAVATION, window)):
                final = temporary / f"{family}_{period}.tif"
                steps = cls.advance_figures.write_surface_steps(cls.gis_raster.Raster(grid, values, crs, vertical), final, cls.gis_writer.temporary_path(final))
                while True:
                    try:
                        next(steps)
                    except StopIteration as done:
                        digest = done.value
                        break
                out.adopt_grid(family, f"{PLAN_CODE}_{period}", cls.gis_writer.temporary_path(final), digest)

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.unload)

    def unload(self) -> None:
        self.views.unload_datasets([record.uid for record in self.records().values()])

    def records(self) -> dict[str, Any]:
        registry = _module("core.datasets.registry")
        with self.project.read() as conn:
            return {name: registry.get(conn, name, version_uid=self.v01.uid) for name in (f"res_phs_{PHASE_CODE}", f"res_pad_{PLAN_CODE}")}

    def load(self, name: str) -> tuple[Any, ...]:
        record = self.records()[name]
        outcome = self.views.load_datasets(bpy.context, self.project, [record.uid])
        self.assertEqual(outcome.errors, ())
        return outcome.objects

    def phase_objects(self) -> dict[str, Any]:
        return {obj["geoblender_phase"]: obj for obj in self.load(f"res_phs_{PHASE_CODE}")}

    def advance_objects(self) -> dict[tuple[str, str], Any]:
        return {(obj["geoblender_front"], obj["geoblender_period"]): obj for obj in self.load(f"res_pad_{PLAN_CODE}")}

    # --- Los tipos ------------------------------------------------------------------------------------------------

    def test_a_the_kinds_are_in_object_kinds_the_appearance_catalog_and_the_branches(self) -> None:
        """RF-022-30, UI-31: ``PHASE`` y ``ADVANCE`` son tipos de objeto, tienen predefinido (un color de la paleta de los planes) y propiedades de aspecto (rótulo, color, visibilidad y
        grosor de línea: son aristas, sin transparencia), colección de su versión y aplicadores."""
        kinds = {item[0] for item in self.props_core.OBJECT_KINDS}
        self.assertLessEqual({"PHASE", "ADVANCE"}, kinds)
        self.assertEqual(sorted(kind for kind in kinds if kind != "NONE"), sorted(self.catalog.KINDS))
        for kind in ("PHASE", "ADVANCE"):
            self.assertEqual(self.catalog.allowed(kind), ("label", "color", "visible", "line_width"))
            self.assertIn(self.catalog.defaults_for(kind).get("color"), self.catalog.PLAN_PALETTE)
            self.assertIn(kind, self.views.BRANCHES)
            self.assertEqual(self.appearance.offered(kind), self.catalog.allowed(kind))
            self.assertIn(kind, self.style.LINE_KINDS, "el grosor de línea guardado se dibuja sobre sus aristas")

    def test_b_the_loaders_are_registered_and_leave_when_the_extension_is_disabled(self) -> None:
        """RF-022-30, registro simétrico: ``res_phs_`` y ``res_pad_`` tienen cargador (``PHASE`` y ``ADVANCE``); quitarlos y ponerlos otra vez es idempotente y no deja el de otro."""
        self.assertEqual(self.views.loader_for(f"res_phs_{PHASE_CODE}").kind, "PHASE")
        self.assertEqual(self.views.loader_for(f"res_pad_{PLAN_CODE}").kind, "ADVANCE")
        self.phase_views.unregister()
        self.addCleanup(self.phase_views.register)
        self.assertIsNone(self.views.loader_for(f"res_phs_{PHASE_CODE}"))
        self.assertIsNone(self.views.loader_for(f"res_pad_{PLAN_CODE}"))
        self.phase_views.unregister()  # idempotente
        self.phase_views.register()
        self.phase_views.register()
        self.assertEqual(self.views.loader_for(f"res_phs_{PHASE_CODE}").kind, "PHASE")
        self.assertEqual(self.views.loader_for(f"res_pad_{PLAN_CODE}").kind, "ADVANCE")

    # --- La carga ---------------------------------------------------------------------------------------------------

    def test_c_loading_the_partition_makes_one_wire_object_per_phase_in_local_coordinates(self) -> None:
        """RF-022-30, ADR-0005, UI-31: cargar la partición crea un objeto ``PHASE`` por fase (con su nombre a la vista y su color por orden), en alambre, con matriz identidad y los vértices en locales: la
        ida y vuelta a absolutas, **a ±8 km del origen**, no pierde más de 0,5 mm."""
        found = self.phase_objects()
        self.assertEqual(set(found), {"A", "B", "C"})
        origin = self.project.origin
        worst = 0.0
        for name, order, _counts, x, y in PHASES:
            obj = found[name]
            self.assertEqual(obj.geoblender.kind, "PHASE")
            self.assertEqual(obj.display_type, "WIRE")
            self.assertFalse(obj.show_name, "el rótulo lo dibuja la superposición, dentro de la fase (T60): el nombre de Blender se apilaría en el origen")
            self.assertEqual(obj["geoblender_label"], name, "color y rótulo (UI-31)")
            self.assertIn(name, obj.name)
            self.assertTrue(np.array_equal(np.array(obj.matrix_world), np.eye(4)), "matriz identidad: nunca el origen en location")
            expected = self.catalog.PLAN_PALETTE[(order - 1) % len(self.catalog.PLAN_PALETTE)]
            color = tuple(round(component * 255) for component in obj.color[:3])
            self.assertEqual("#%02X%02X%02X" % color, expected, "el color de su orden")
            local = np.array([tuple(v.co) for v in obj.data.vertices], dtype=np.float64)
            self.assertEqual(len(local), 4)
            world = self.georef.local_to_world(local.astype(np.float32), origin)
            ring = self.square(x, y)[:-1]
            for point in ring:  # cada vértice de la geometría guardada vuelve a su sitio
                worst = max(worst, float(np.abs(world[:, :2] - point).max(axis=1).min()) * 1000.0)
        self.assertLessEqual(worst, TOLERANCE_MM, f"ida y vuelta a ±8 km: {worst:.3f} mm")
        self.assertGreater(worst, 0.0 - 1e-9)

    def test_d_loading_the_plan_makes_one_object_per_contour_with_its_front_and_its_period(self) -> None:
        """RF-022-30, UI-31: cada contorno de ``res_pad_`` es un objeto ``ADVANCE`` (frente y periodo en sus propiedades), con el color de su periodo y su nombre a la vista; local, regenerable."""
        found = self.advance_objects()
        self.assertEqual(set(found), {("f1", "a1"), ("f1", "a2")})
        palette = self.catalog.PLAN_PALETTE
        origin = self.project.origin
        colors = []
        for (front, period), obj in found.items():
            self.assertEqual(obj.geoblender.kind, "ADVANCE")
            self.assertEqual(obj.display_type, "WIRE")
            self.assertFalse(obj.show_name)
            self.assertIn("geoblender_label", obj.keys(), "color y rótulo (UI-31)")
            self.assertTrue(np.array_equal(np.array(obj.matrix_world), np.eye(4)))
            colors.append("#%02X%02X%02X" % tuple(round(c * 255) for c in obj.color[:3]))
            world = self.georef.local_to_world(np.array([tuple(v.co) for v in obj.data.vertices], dtype=np.float32), origin)
            index = 0 if period == "a1" else 1
            ring = self.square(-8000.0 + 200.0 * index, 8000.0)[:-1]
            for point in ring:
                self.assertLessEqual(float(np.abs(world[:, :2] - point).max(axis=1).min()) * 1000.0, TOLERANCE_MM)
        self.assertEqual(colors, [palette[0], palette[1]], "un color por periodo, en su orden")

    def test_e_regenerating_the_view_keeps_the_saved_appearance(self) -> None:
        """RF-022-30, ADR-0033, RF-010-11: lo que una persona cambió y se guardó en el proyecto vuelve a los objetos al regenerar la vista (borrar y cargar de nuevo); lo que nadie guardó queda con el color
        de su orden."""
        found = self.phase_objects()
        before = {name: tuple(obj.color) for name, obj in found.items()}
        found["A"].geoblender.look.color = (0.2, 0.4, 0.6)
        found["A"].geoblender.look.line_width = 3.0
        self.assertGreaterEqual(self.appearance.flush(self.project), 1, "se escribe en el proyecto (gb_appearance)")
        again = self.phase_objects()
        look = self.appearance.read(again["A"]).as_dict()
        self.assertEqual(look["color"], "#336699")
        self.assertEqual(look["line_width"], "3")
        for obj in again.values():  # lo guardado es del dato: lo ven las fases de la partición
            self.assertEqual("#%02X%02X%02X" % tuple(round(c * 255) for c in obj.color[:3]), "#336699")
        self.assertEqual(sorted(before), sorted(again))
        with self.project.write_transaction() as conn:
            conn.execute("DELETE FROM gb_appearance")
        again = self.phase_objects()
        self.assertEqual({name: tuple(round(c, 4) for c in obj.color) for name, obj in again.items()}, {name: tuple(round(c, 4) for c in color) for name, color in before.items()},
                         "sin nada guardado, el color de cada fase es el de su orden")

    # --- La vista 3D (T60; H3-4 y H3-5) ---------------------------------------------------------------------------------

    @staticmethod
    def inside(point: tuple[float, float], rings: list[np.ndarray]) -> bool:
        """Si ``point`` está dentro de lo que cercan ``rings`` (par e impar), con un rayo vertical (otra implementación que la de ``plan_labels``)."""
        x, y = point
        crossings = 0
        for each in rings:
            for (x1, y1), (x2, y2) in zip(each, np.roll(each, -1, axis=0), strict=True):
                if ((x1 <= x < x2) or (x2 <= x < x1)) and y1 + (x - x1) / (x2 - x1) * (y2 - y1) > y:
                    crossings += 1
        return crossings % 2 == 1

    @staticmethod
    def local_ring(obj: Any) -> np.ndarray:
        return np.array([tuple(vertex.co)[:2] for vertex in obj.data.vertices], dtype=np.float64)

    def test_q_phases_and_advances_are_drawn_with_their_own_colour_over_the_black_wire_of_the_solid_view(self) -> None:
        """RF-022-30, UI-25, UI-30, UI-31 (H3-4): en la vista sólida Blender dibuja las aristas de un objeto de alambre con el color del tema (negro: ilegible sobre el gris del fondo) y no con el del
        objeto; por eso **cada fase y cada avance** tiene un trazo propio de ``bl.draw.look`` (grosor 2,5 px por el tamaño de píxel, el color de su orden, **delante de lo demás** porque están a la cota
        del GeoOrigin, bajo el terreno) sin que nadie guarde un grosor; y ese color tiene 3:1 sobre el fondo del tema oscuro y del claro. Lo que no es de este plan no cambia."""
        objects = [*self.phase_objects().values(), *self.advance_objects().values()]
        self.style.invalidate()
        drawn = {stroke.obj.name: (stroke, color) for stroke, color in self.look._colored(bpy.context, None)}  # noqa: SLF001
        self.assertEqual({obj.name for obj in objects}, set(drawn), "un trazo propio por fase y por avance")
        pixel = float(bpy.context.preferences.system.pixel_size)
        theme = bpy.context.preferences.themes[0].view_3d
        for obj in objects:
            stroke, color = drawn[obj.name]
            self.assertEqual((stroke.primitive, stroke.size_px, stroke.own_color, stroke.in_front), ("LINES", 2.5 * pixel, True, True), obj.name)
            self.assertEqual(tuple(round(c, 4) for c in color[:3]), tuple(round(c, 4) for c in obj.color[:3]), "el color del objeto, no el del tema")
            self.assertNotEqual(tuple(round(c, 4) for c in color[:3]), tuple(round(float(c), 4) for c in theme.wire[:3]), "no el negro del tema")
            shown = "#%02X%02X%02X" % tuple(round(c * 255) for c in color[:3])
            self.assertIn(shown, self.catalog.PLAN_PALETTE)
            for name, background in self.contrast.THEME_BACKGROUNDS.items():
                self.assertTrue(self.contrast.passes(shown, background, self.contrast.GRAPHIC_MIN), f"{obj.name}: {shown} sobre el tema {name}")
        other = bpy.data.objects.new("otro", bpy.data.meshes.new("otro"))
        other.geoblender.kind = "BREAKLINES"
        self.addCleanup(bpy.data.objects.remove, other)
        self.assertEqual(self.style.plan([other], pixel_size=1.0), [], "lo demás sigue sin trazo propio si nadie guardó un grosor")
        objects[0].geoblender.look.line_width = 5.0
        self.assertEqual(self.style.plan([objects[0]], pixel_size=2.0)[0].size_px, 10.0, "un grosor guardado manda")

    def test_r_each_object_is_labelled_inside_its_own_geometry_and_not_at_the_origin(self) -> None:
        """RF-022-30, UI-28, UI-31 (H3-4): Blender escribe el nombre de un objeto en su origen, y todos los de la vista están en el origen de la escena (matriz identidad: nunca el origen en ``location``);
        por eso el rótulo (el nombre de la fase; el periodo y el frente de un avance) es **de la superposición**, en un **punto de dentro de la geometría rotulada** que anota el cargador en locales
        (``geoblender_label_at``) y no sale ``show_name``. Cada fase y cada avance tiene el suyo, distinto, y cae dentro de su anillo."""
        seen = set()
        for name, obj in self.phase_objects().items():
            with self.subTest(phase=name):
                self.assertFalse(obj.show_name, "el nombre de Blender se apilaría en el origen")
                self.assertEqual(obj["geoblender_label"], name)
                at = tuple(obj["geoblender_label_at"])
                self.assertEqual(len(at), 3)
                self.assertTrue(self.inside(at[:2], [self.local_ring(obj)]), f"{at} no está dentro de la fase")
                self.assertNotEqual(at[:2], (0.0, 0.0), "no en el origen de la escena")
                seen.add(at)
        periods, fronts = {item[2]: item[3] for item in CONTOURS}, {item[0]: item[1] for item in CONTOURS}
        for (front, period), obj in self.advance_objects().items():
            with self.subTest(advance=(front, period)):
                self.assertFalse(obj.show_name)
                self.assertEqual(obj["geoblender_label"], f"{periods[period]} · {fronts[front]}")
                at = tuple(obj["geoblender_label_at"])
                self.assertTrue(self.inside(at[:2], [self.local_ring(obj)]))
                seen.add(at)
        self.assertEqual(len(seen), 5, "ninguno cae sobre otro")

    def test_r2_the_overlay_draws_each_label_on_a_dark_backing_that_reads_on_both_themes(self) -> None:
        """RF-022-30, UI-30, UI-31 (H3-4): ``scene_labels.label_items`` pone, en la posición de pantalla de cada objeto, un fondo oscuro, un cuadro con su color y su texto blanco; los dos rótulos
        que caerían uno sobre otro no se solapan (se salta uno); y el texto blanco sobre el fondo, mezclado con el del tema oscuro, el claro y el blanco, tiene 4,5:1."""
        labelled = [*self.phase_objects().values(), *self.advance_objects().values()]
        entries = [self.scene_labels.SceneLabel(obj["geoblender_label"], tuple(obj["geoblender_label_at"]), tuple(obj.color)) for obj in labelled]
        size = (1920.0, 1001.0)
        matrix = np.array([[1 / 8100.0, 0, 0, 0], [0, 1 / 8100.0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 1.0]])  # vista cenital ortográfica sobre ±8,1 km
        measure = lambda text: 7.0 * len(text)  # noqa: E731
        for entry in entries:  # cada uno, solo: su fondo, su cuadro de color y su texto
            backing, swatch, text = self.scene_labels.label_items([entry], matrix, size, 1.0, measure)
            self.assertEqual((backing.color, text.text, text.color), (self.scene_labels.BACKDROP, entry.text, self.scene_labels.TEXT_COLOR))
            self.assertEqual(swatch.color[:3], tuple(entry.color[:3]), "el color de su objeto")
            self.assertLessEqual(backing.x0, swatch.x0)
            self.assertLessEqual(text.x, backing.x1)
        items = self.scene_labels.label_items(entries, matrix, size, 1.0, measure)
        texts = [item.text for item in items if hasattr(item, "text")]
        self.assertGreaterEqual(len(texts), 3)
        self.assertLessEqual(set(texts), {entry.text for entry in entries})
        backings = [item for item in items if hasattr(item, "x0") and item.color == self.scene_labels.BACKDROP]
        self.assertEqual(len(backings), len(texts))
        for index, one in enumerate(backings):
            for other in backings[index + 1:]:
                self.assertFalse(one.x0 < other.x1 and other.x0 < one.x1 and one.y0 < other.y1 and other.y0 < one.y1, "ningún rótulo tapa a otro")
        crowded = [self.scene_labels.SceneLabel("Uno", (0.0, 0.0, 0.0), (1.0, 1.0, 1.0, 1.0)), self.scene_labels.SceneLabel("Dos", (0.5, 0.0, 0.0), (1.0, 1.0, 1.0, 1.0))]
        shown = self.scene_labels.label_items(crowded, matrix, size, 1.0, measure)
        self.assertEqual([item.text for item in shown if hasattr(item, "text")], ["Uno", "Dos"], "el que caería sobre otro se desplaza, no se salta (M-6)")
        backs = [item for item in shown if hasattr(item, "x0") and item.color == self.scene_labels.BACKDROP]
        self.assertFalse(backs[0].x0 < backs[1].x1 and backs[1].x0 < backs[0].x1 and backs[0].y0 < backs[1].y1 and backs[1].y0 < backs[0].y1, "y no se tapan")
        centre_y = [(box.y0 + box.y1) / 2.0 for box in backs]
        self.assertGreater(abs(centre_y[0] - centre_y[1]), 10.0, "el segundo está más arriba o más abajo que el primero")
        pile = [self.scene_labels.SceneLabel(name, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0, 1.0)) for name in ("Resto", "A1 · F2", "A1 · F1")]  # el H3: los tres en el centro
        drawn = [item.text for item in self.scene_labels.label_items(pile, matrix, size, 1.0, measure) if hasattr(item, "text")]
        self.assertEqual(drawn, ["Resto", "A1 · F2", "A1 · F1"], "ninguno de los tres desaparece")
        red, green, blue, alpha = self.scene_labels.BACKDROP
        for background in (*self.contrast.THEME_BACKGROUNDS.values(), "#FFFFFF"):
            base = [int(background[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
            mixed = "#%02X%02X%02X" % tuple(round((alpha * top + (1.0 - alpha) * low) * 255) for top, low in zip((red, green, blue), base, strict=True))
            self.assertTrue(self.contrast.passes("#FFFFFF", mixed, self.contrast.TEXT_MIN), f"texto blanco sobre {mixed} (fondo {background})")
        self.assertEqual(tuple(self.scene_labels.TEXT_COLOR), (1.0, 1.0, 1.0, 1.0))

    def mdt_records(self) -> dict[str, Any]:
        with self.project.read() as conn:
            return {name: self.registry.get(conn, name, version_uid=self.v01.uid) for period in ("a1", "a2") for name in (f"res_mdt_{PLAN_CODE}_{period}", f"res_exc_{PLAN_CODE}_{period}")}

    def unload_surfaces(self) -> None:
        self.views.unload_datasets([record.uid for record in self.mdt_records().values()])

    def operations_count(self) -> int:
        with self.project.read() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM gb_operation").fetchone()[0])

    def test_s_the_mdt_and_the_excavation_of_each_advance_are_in_the_load_list_with_their_names(self) -> None:
        """RF-022-17, RF-022-30, UI-04, UI-08 (H3-5): «Cargar en la vista…» lista **el MDT y la excavación de cada periodo** del plan (``res_mdt_`` y ``res_exc_``: el producto de HU-022-3), con el
        nombre que dio la persona al periodo y al plan («Superficie MDT de «Año 1» de «Plan de la cantera» · V01 [VIGENTE]») y nunca el código; son del mismo tipo que las superficies del diseño."""
        records = self.mdt_records()
        self.assertEqual(len(records), 4)
        live = {record.name for record in self.live.live_datasets(self.project)}
        shown = []
        for name, record in records.items():
            self.assertIsNotNone(record, name)
            self.assertIn(name, live)
            loader = self.views.loader_for(name)
            self.assertIsNotNone(loader, f"«{name}» no tiene cargador: no sale en la lista")
            self.assertEqual(loader.kind, "DESIGN")
            label = self.views.dialog_label(self.project, loader, record)
            shown.append(label)
            self.assertIn(PLAN_NAME, label)
            self.assertIn("V01", label)
            self.assertEqual(self.keys_in(label), [], label)
        for period_name in ("Año 1", "Año 2"):
            self.assertEqual(len([label for label in shown if f"«{period_name}»" in label]), 2, f"el MDT y la excavación de «{period_name}»")
        self.assertEqual(len(set(shown)), 4, "cada uno se distingue por su nombre")
        self.assertEqual(len([label for label in shown if label.startswith("Superficie MDT de")]), 2, shown)
        self.assertEqual(len([label for label in shown if label.startswith("Superficie Excavación de")]), 2, shown)
        self.i18n.set_language("en")
        english = self.views.dialog_label(self.project, self.views.loader_for(f"res_mdt_{PLAN_CODE}_a1"), records[f"res_mdt_{PLAN_CODE}_a1"])
        self.assertIn("MDT of «Año 1» of «Plan de la cantera»", english)

    def test_s2_loading_an_advance_mdt_puts_its_surface_in_the_view(self) -> None:
        """RF-022-17, HU-022-3 (H3-5): cargar el MDT y la excavación de un avance crea su superficie (un objeto ``DESIGN`` con un vértice por celda con dato: 200 × 200 el MDT y 100 × 100 la excavación,
        ``NaN`` fuera de su ventana), en locales y con matriz identidad y con el nombre que dio la persona; cargar no escribe nada en el proyecto."""
        records = self.mdt_records()
        before = self.operations_count()
        self.addCleanup(self.unload_surfaces)
        outcome = self.views.load_datasets(bpy.context, self.project, [records[f"res_mdt_{PLAN_CODE}_a1"].uid, records[f"res_exc_{PLAN_CODE}_a1"].uid])
        self.assertEqual(outcome.errors, ())
        self.assertEqual(len(outcome.objects), 2)
        for obj in outcome.objects:
            self.assertEqual(obj.geoblender.kind, "DESIGN")
            self.assertTrue(np.array_equal(np.array(obj.matrix_world), np.eye(4)))
            self.assertIn(PLAN_NAME, obj.name)
            self.assertEqual(self.keys_in(obj.name), [], obj.name)
        self.assertEqual(sorted(len(obj.data.vertices) for obj in outcome.objects), [10_000, 40_000])
        self.assertEqual(self.operations_count(), before, "cargar no escribe")

    def test_t_loading_plan_data_frames_what_was_loaded_and_loading_other_data_does_not(self) -> None:
        """RF-022-30, UI-12 (H3-4): tras «Cargar en la vista…» de fases, avances, MDT o excavaciones, la Vista 3D **encuadra lo cargado** (``bl.ui.views.frame_box`` con la caja local de los objetos
        cargados) para que no queden fuera de la vista; lo que no es del plan (una topografía) **no cambia la vista**: el cargador lo declara y no se encuadra por todo."""
        import mathutils

        views_ui = _module("bl.ui.views")
        target = object()
        everything = {**self.records(), **self.mdt_records()}
        for name in (f"res_phs_{PHASE_CODE}", f"res_pad_{PLAN_CODE}", f"res_mdt_{PLAN_CODE}_a1"):
            record = everything[name]
            self.addCleanup(self.unload_surfaces)
            self.addCleanup(self.unload)
            with mock.patch.object(views_ui, "target_view3d", return_value=target), mock.patch.object(views_ui, "frame_box") as frame:
                self.assertEqual(bpy.ops.geoblender.core_load_into_view("EXEC_DEFAULT", datasets=record.uid), {"FINISHED"})
            with self.subTest(dataset=name):
                self.assertEqual(frame.call_count, 1)
                given_target, _context, box = frame.call_args.args
                self.assertIs(given_target, target)
                objects = [obj for obj in bpy.data.objects if obj.geoblender.dataset_uid == record.uid]
                self.assertTrue(objects)
                corners = np.array([tuple(obj.matrix_world @ mathutils.Vector(corner))[:2] for obj in objects for corner in obj.bound_box])
                np.testing.assert_allclose(box[:2], corners.min(axis=0), atol=1e-3)
                np.testing.assert_allclose(box[2:], corners.max(axis=0), atol=1e-3)
                self.assertTrue(box[2] > box[0] and box[3] > box[1], "una caja con superficie")
            self.views.unload_datasets([record.uid])
        self.assertFalse(self.views.framing_names(["gis_dtm_topografia", "des_srf_diseno"]), "una topografía o un diseño no encuadran")
        self.assertTrue(self.views.framing_names([f"res_pad_{PLAN_CODE}"]))
        with mock.patch.object(views_ui, "target_view3d", return_value=None), mock.patch.object(views_ui, "frame_box") as frame:
            self.assertEqual(bpy.ops.geoblender.core_load_into_view("EXEC_DEFAULT", datasets=everything[f"res_phs_{PHASE_CODE}"].uid), {"FINISHED"})
        self.assertEqual(frame.call_count, 0, "sin Vista 3D, no hay nada que encuadrar y no es un error")

    def test_t2_the_status_bar_names_what_was_loaded_as_the_person_named_it(self) -> None:
        """RF-022-30, UI-08, UI-34 (M-1, resto de H3-1): «Cargado en la vista: res_phs_phs_001 · V01» y «res_mdt_pl01_a4 · V01, res_pad_pl01 · V01» eran claves internas; el informe de la orden y los avisos
        de la barra de estado nombran lo cargado con el **nombre que dio la persona** («Partición Fases de la cantera · V01», «Avance Plan de la cantera · V01», «Superficie MDT de «Año 1» de «Plan de
        la cantera» · V01») y nunca la clave del dato, en los dos idiomas; lo que no es del plan se nombra como siempre."""
        views_ui, notices = _module("bl.ui.views"), _module("bl.ui.notices")
        self.addCleanup(notices.clear, "project")
        self.addCleanup(self.unload_surfaces)
        everything = {**self.records(), **self.mdt_records()}
        wanted = {f"res_phs_{PHASE_CODE}": {"es": f"Partición {PARTITION_NAME} · V01", "en": f"Partition {PARTITION_NAME} · V01"},
                  f"res_pad_{PLAN_CODE}": {"es": f"Avance {PLAN_NAME} · V01", "en": f"Advance {PLAN_NAME} · V01"},
                  f"res_mdt_{PLAN_CODE}_a1": {"es": f"Superficie MDT de «Año 1» de «{PLAN_NAME}» · V01", "en": f"Surface MDT of «Año 1» of «{PLAN_NAME}» · V01"}}
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for name, labels in wanted.items():
                self.views.unload_datasets([record.uid for record in everything.values() if record is not None])
                notices.clear("project")
                with mock.patch.object(views_ui, "target_view3d", return_value=None):
                    self.assertEqual(bpy.ops.geoblender.core_load_into_view("EXEC_DEFAULT", datasets=everything[name].uid), {"FINISHED"})
                said = notices.latest_text()
                with self.subTest(language=language, dataset=name):
                    self.assertIn(labels[language], said)
                    self.assertEqual(self.keys_in(said), [], said)
                    self.assertNotIn(name, said, "la clave del dato, nunca")
        outcome = self.views.load_datasets(bpy.context, self.project, [everything[f"res_phs_{PHASE_CODE}"].uid, everything[f"res_pad_{PLAN_CODE}"].uid])
        self.assertEqual(outcome.labels, (f"Partition {PARTITION_NAME} · V01", f"Advance {PLAN_NAME} · V01"), "el orden de lo cargado")

    # --- La ficha ---------------------------------------------------------------------------------------------------

    def card_of(self, obj: Any) -> list[Any]:
        """La ficha leída del proyecto con ``obj`` activo (``view_panels.read_card``: dibujar nunca lee el proyecto), sus filas."""
        bpy.context.view_layer.objects.active = obj
        self.assertTrue(self.view_panels.read_card(bpy.context))
        return list(bpy.context.window_manager.geoblender_view_panels.card)

    def test_f_the_card_of_a_phase_shows_what_is_stored_without_calculating(self) -> None:
        """RF-022-30, UI-26, UI-31: la ficha de «Elemento activo» de una fase dice su nombre, su orden, su papel, si cuenta, su área y su perímetro **guardados**, sus cifras con [CAL] y las marcas, la
        partición con su nombre y su versión y su hallazgo con el lugar de «Ir a»; con el cálculo y los lectores de superficies rotos, sale igual."""
        found = self.phase_objects()
        volumes, reader = _module("reserves.volumes"), _module("gis.geotiff.reader")
        with mock.patch.object(volumes, "volume_steps", side_effect=AssertionError("la ficha no calcula")), mock.patch.object(reader, "read_geotiff", side_effect=AssertionError("ni abre superficies")):
            rows = self.card_of(found["A"])
        texts = [row.text for row in rows]
        self.assertTrue(any("«A»" in text and "orden 1" in text for text in texts), texts)
        self.assertTrue(any("Cuenta para la producción" in text for text in texts))
        area, perimeter = self.res_plan_format.quantity_text(10_000.0, "m2"), self.res_table.quantity_text(PERIMETER_M, "m")
        self.assertTrue(any(area in text and "1,00 ha" in text and perimeter in text for text in texts), "área y perímetro como los guardó la capa")
        self.assertTrue(any(PARTITION_NAME in text and "V01" in text for text in texts), "la partición con su nombre y su versión")
        self.assertTrue(any(row.kind == "figure" and row.text.startswith("[CAL]") and area in row.text for row in rows), "cada cifra con su tipo")
        place = [row for row in rows if row.kind == "place"]
        self.assertEqual(len(place), 1)
        self.assertTrue(place[0].alert)
        x, y, radius = (float(part) for part in place[0].uid.split(";"))
        self.assertAlmostEqual(x, float(self.project.origin.x0) + 8010.0, places=6)
        self.assertAlmostEqual(y, float(self.project.origin.y0) + 8010.0, places=6)
        self.assertGreater(radius, 0.0)
        self.assertTrue(any("«C»" in row.text for row in self.card_of(found["C"])) and any("No cuenta para la producción" in row.text for row in self.card_of(found["C"])))
        for row in self.plan_card.phase_lines(self.project, found["A"]):  # las líneas de este módulo (las de la operación son las de siempre)
            self.assertEqual(us.violations(row.text), [], row.text)

    def test_g_the_card_of_an_advance_shows_its_period_position_and_state_as_stored(self) -> None:
        """RF-022-30, UI-25, UI-26: la ficha de un avance dice el periodo y el frente, las fechas y los años, la posición, lo alcanzado, el objetivo y la diferencia, **si el contorno está fijado** y los
        hallazgos del avance con su «Ir a»; sin las tablas del plan no inventa cifras y lo dice."""
        found = self.advance_objects()
        first = [row.text for row in self.card_of(found[("f1", "a1")])]
        second = [row.text for row in self.card_of(found[("f1", "a2")])]
        self.assertTrue(any("«Año 1»" in text and "«Frente oeste»" in text for text in first), first)
        self.assertTrue(any("2027-01-01" in text and "2028-01-01" in text and "1,00 año" in text for text in first))
        quantity = self.res_table.quantity_text
        self.assertTrue(any(quantity(20.0, "m") in text and quantity(99_000.0, "t") in text and quantity(100_000.0, "t") in text and quantity(-1.0, "%") in text for text in first), first)
        self.assertTrue(any("calculado" in text.lower() for text in first) and not any("fijado" in text.lower() for text in first))
        self.assertTrue(any("fijado a mano" in text.lower() for text in second), "el avance fijado lo dice")
        self.assertTrue(any("Sin cifras" in text or "sin cifras" in text.lower() for text in first), "sin las tablas del plan no inventa cifras")
        rows = self.card_of(found[("f1", "a2")])
        place = [row for row in rows if row.kind == "place"]
        self.assertEqual(len(place), 1, "la pared del Año 2, con su «Ir a»")
        self.assertFalse([row for row in self.card_of(found[("f1", "a1")]) if row.kind == "place"], "el hallazgo es del Año 2")
        for row in self.plan_card.advance_lines(self.project, found[("f1", "a2")]):
            self.assertEqual(us.violations(row.text), [], row.text)

    def test_h_the_card_providers_are_installed_and_removed_symmetrically(self) -> None:
        """RF-022-30, registro simétrico: ``install`` pone las líneas de ``PHASE`` y de ``ADVANCE`` en la ficha y ``uninstall`` las quita, sin duplicar con otra llamada."""
        self.assertIn("PHASE", self.view_panels._OBJECT_LINES)
        self.assertIn("ADVANCE", self.view_panels._OBJECT_LINES)
        self.plan_card.uninstall()
        self.addCleanup(self.plan_card.install)
        self.assertNotIn("PHASE", self.view_panels._OBJECT_LINES)
        self.assertNotIn("ADVANCE", self.view_panels._OBJECT_LINES)
        self.plan_card.uninstall()
        self.plan_card.install()
        self.plan_card.install()
        self.assertIs(self.view_panels._OBJECT_LINES["PHASE"], self.plan_card.phase_lines)
        self.assertIs(self.view_panels._OBJECT_LINES["ADVANCE"], self.plan_card.advance_lines)

    def test_i_the_place_of_a_finding_is_drawn_with_its_go_to_button(self) -> None:
        """RF-022-30, UI-09: la fila con lugar de la ficha se dibuja con su texto y, debajo, el botón «Ir a» de la 012 con las coordenadas absolutas como texto."""
        card = _module("bl.ui.card")
        fake = _module("bl.ui.view_panels")  # noqa: F841 - solo para dejar claro de dónde salen las filas
        rows = [self.view_panels.CardLine("place", "Una pared", alert=True, uid="700000.5;4400000.25;12.0")]
        collected: list[tuple[str, Any]] = []

        class Layout:
            def __getattr__(self, name: str) -> Any:
                def call(*args: Any, **keywords: Any) -> Any:
                    collected.append((name, keywords))
                    return Layout()
                return call

        card._draw_rows(Layout(), rows, SimpleNamespaceObject(), 300.0)  # noqa: SLF001
        self.assertTrue(any(name == "operator" and keywords.get("text") == self.i18n.tr("Go to") for name, keywords in collected), collected)


    # --- Los nombres y las cifras (T57; H3-1 y H3-7) ----------------------------------------------------------------

    def keys_in(self, text: str) -> list[str]:
        """Las claves internas y las cifras con más decimales que los de su formato que se ven en ``text`` (vacío: ninguna)."""
        return [*us.r50_violations(text), *us.EXCESS_DECIMALS.findall(text)]

    def test_j_the_objects_of_the_view_are_named_as_the_person_named_them(self) -> None:
        """RF-022-30, UI-08 (H3-1): los objetos de la partición se llaman «Partición Fases de la cantera · V01 [VIGENTE] · A» (M-1: el tipo ya no repite el nombre) y los del plan, «Avance Plan de la cantera · V01 [VIGENTE] · Año 1 · Frente
        oeste»: el nombre que dio la persona, nunca ``phs_01`` ni ``pl01`` (el Outliner, el título de la vista y la etiqueta salen de este nombre)."""
        for obj in self.phase_objects().values():
            self.assertIn(PARTITION_NAME, obj.name)
            self.assertNotIn(f"Fase {PARTITION_NAME}", obj.name, "el tipo no repite el nombre de la partición (M-1)")
            self.assertTrue(obj.name.startswith(f"Partición {PARTITION_NAME} · V01"), obj.name)
            self.assertEqual(self.keys_in(obj.name), [], obj.name)
        for obj in self.advance_objects().values():
            self.assertIn(PLAN_NAME, obj.name)
            self.assertEqual(self.keys_in(obj.name), [], obj.name)

    def test_k_the_load_list_names_each_dataset_as_the_person_named_it(self) -> None:
        """RF-022-30, UI-08 (H3-1): la lista de «Cargar en la vista…» (``views.dialog_label``) dice «Partición Fases de la cantera · V01 [VIGENTE]» y «Avance Plan de la cantera · V01 [VIGENTE]», como sus
        objetos, y no «Fase phs_01»."""
        for name, wanted in ((f"res_phs_{PHASE_CODE}", PARTITION_NAME), (f"res_pad_{PLAN_CODE}", PLAN_NAME)):
            record = self.records()[name]
            label = self.views.dialog_label(self.project, self.views.loader_for(name), record)
            with self.subTest(dataset=name):
                self.assertIn(wanted, label)
                self.assertIn("V01", label)
                self.assertEqual(self.keys_in(label), [], label)
                self.assertNotIn(f"Fase {wanted}", label, "una sola cosa, sin repetir (M-1: «Fase Fases 1»)")
        partition = self.views.dialog_label(self.project, self.views.loader_for(f"res_phs_{PHASE_CODE}"), self.records()[f"res_phs_{PHASE_CODE}"])
        self.assertEqual(partition, f"Partición {PARTITION_NAME} · V01 [VIGENTE]", "es la partición, no una fase")
        self.i18n.set_language("en")
        english = self.views.dialog_label(self.project, self.views.loader_for(f"res_phs_{PHASE_CODE}"), self.records()[f"res_phs_{PHASE_CODE}"])
        self.assertEqual(english, f"Partition {PARTITION_NAME} · V01 [CURRENT]")

    def test_k_b_a_title_that_already_starts_with_the_type_does_not_repeat_it(self) -> None:
        """RF-022-30, UI-08 (H3-N8): una partición que se llama «Partición 1» (el nombre por defecto) no sale como «Partición Partición 1» en la lista de «Cargar en la vista…» ni en el informe de la orden:
        el tipo no se repite cuando el título ya empieza con él; un nombre que no lo lleva, como siempre; en los dos idiomas."""
        loader = self.views.loader_for(f"res_phs_{PHASE_CODE}")
        record = self.records()[f"res_phs_{PHASE_CODE}"]
        for language, typed, plain, state in (("es", "Partición", "Partición 1", "VIGENTE"), ("en", "Partition", "Partition 1", "CURRENT")):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                self.assertEqual(self.views.view_name(loader, record, stale=False, title=plain, version="V01"), f"{plain} · V01 [{state}]")
                self.assertEqual(self.views.view_name(loader, record, stale=False, title="Fases de la cantera", version="V01"), f"{typed} Fases de la cantera · V01 [{state}]")
                self.assertEqual(self.views.view_name(loader, record, stale=False, title=typed, version="V01"), f"{typed} · V01 [{state}]", "el título que es el propio tipo, una vez")
                self.assertEqual(self.views.loaded_label(loader, record, plain, "V01"), f"{plain} · V01")
                self.assertEqual(self.views.loaded_label(loader, record, "Fases de la cantera", "V01"), f"{typed} Fases de la cantera · V01")
        self.i18n.set_language("es")

    def test_l_the_card_of_a_phase_is_titled_by_its_partition_and_lists_only_its_own_figures(self) -> None:
        """RF-022-30, UI-07, UI-08, UI-29 (H3-1, H3-7): la ficha de una fase se titula con el nombre de la partición, no «Phs 01»; lista **sus** tres cifras (área, perímetro, vértices) y no las de las otras
        fases de su partición; el perímetro sale con el formato de su magnitud («343,37 m», no «343,370646041247 m»); y ninguna línea lleva una clave interna."""
        found = self.phase_objects()
        quantity = self.res_table.quantity_text
        for name in ("A", "B", "C"):
            rows = self.card_of(found[name])
            texts = [row.text for row in rows]
            with self.subTest(phase=name):
                self.assertEqual(texts[0], PARTITION_NAME, "el título de la ficha")
                for text in texts:
                    self.assertEqual(self.keys_in(text), [], text)
                figures = [row.text for row in rows if row.kind == "figure"]
                self.assertEqual(len(figures), 3, figures)
                self.assertTrue(any(quantity(PERIMETER_M, "m") in text for text in figures), figures)
                self.assertFalse([text for text in texts if "343,3706" in text], "el perímetro, sin los decimales de más")

    def test_m_the_card_of_an_advance_is_titled_by_its_plan_and_shows_no_unformatted_figure(self) -> None:
        """RF-022-30, UI-07, UI-08 (H3-1, H3-7): la ficha de un avance se titula con el nombre del plan, no «Pl01»; la posición del frente («27,44 m») no sale con 14 decimales ni con el código del plan
        y el frente («· pl01, a1, f1») de las cifras de toda su operación."""
        for key, obj in self.advance_objects().items():
            rows = self.card_of(obj)
            with self.subTest(advance=key):
                self.assertEqual(rows[0].text, PLAN_NAME)
                for row in rows:
                    self.assertEqual(self.keys_in(row.text), [], row.text)
                self.assertFalse([row for row in rows if row.kind == "figure" and "Posición del frente al final del periodo ·" in row.text], "ni las cifras de toda la operación")

    def test_n_the_selection_figures_list_only_the_figures_of_the_selected_phase(self) -> None:
        """RF-022-30, UI-07, UI-08, UI-29 (H3-7): «Cifras de la selección» de una fase da sus tres cifras con su formato y sin claves, no las de todas las fases con sus decimales."""
        found = self.phase_objects()
        for obj in bpy.context.view_layer.objects:
            obj.select_set(False)
        found["A"].select_set(True)
        bpy.context.view_layer.objects.active = found["A"]
        self.addCleanup(found["A"].select_set, False)
        self.view_panels.fill_selection_figures(bpy.context)
        rows = list(bpy.context.window_manager.geoblender_view_panels.selection)
        self.assertEqual(len([row for row in rows if row.kind == "figure"]), 3, [row.text for row in rows])
        for row in rows:
            self.assertEqual(self.keys_in(row.text), [], row.text)
            self.assertNotIn("No selected object", row.text)

    def test_o_the_preview_legend_names_the_partition_and_the_surface_as_the_person_wrote_them(self) -> None:
        """RF-022-19, UI-08 (H3-1): la leyenda de la vista previa de las fases dice «Vista previa de «Fases nuevas» · V01» y «Sobre la superficie «Partida»», no ``phs_001`` ni ``gis_dtm_partida``; sin
        nombre escrito, «Partición 1»; en los dos idiomas."""
        from types import SimpleNamespace

        draw_plan, preview = _module("bl.draw.plan"), _module("reserves.plan_preview")
        request = SimpleNamespace(version_code="V01")
        ground = _module("bl.draw.constraints").Surface("gis_dtm_partida", None, "des_psf_pista_del_avance_1")  # solo lee el nombre: la rejilla no se toca
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for name, wanted in (("Fases nuevas", "Fases nuevas"), ("", "Partición 1" if language == "es" else "Partition 1")):
                found = preview.PhasesPreview("rules", "phs_001", (), None, (), (), (), False, name)
                texts = [row.text for row in draw_plan._phases_legend(request, found, ground, set())] + [text for text, _alert in draw_plan._phases_summary(request, found)]
                with self.subTest(language=language, name=name):
                    self.assertTrue(any(wanted in text for text in texts), texts)
                    for text in texts:
                        self.assertEqual(self.keys_in(text), [], text)
            if language == "es":
                found = preview.PhasesPreview("rules", "phs_001", (), None, (), (), (), False, "Fases nuevas")
                texts = [row.text for row in draw_plan._phases_legend(request, found, ground, set())]
                self.assertIn("Sobre la superficie «Partida»", texts)
                self.assertIn("No se pudo leer la superficie de partida «Pista del avance 1»: se usa la rejilla más reciente", texts)

    def test_p_the_production_field_is_written_with_the_thousands_separator_the_panel_uses(self) -> None:
        """RF-022-08, UI-07 (H3-7): el campo de la producción se escribe «100 000» (como «100 000 t/año» del panel) y se vuelve a leer igual; los demás números del diálogo, sin separador de miles."""
        edit, des = _module("bl.ops.res_plan_edit"), _module("bl.ops.des")
        shown = edit._plain(100_000.0, thousands=True)
        self.assertEqual(shown.replace(chr(0x202F), " "), "100 000")
        self.assertEqual(des.typed_number(shown, "Producción", thousands=True), 100_000.0)
        self.assertEqual(edit._plain(1234.5, thousands=True).replace(chr(0x202F), " "), "1 234,5")
        self.assertEqual(edit._plain(365.25), "365,25")
        self.assertEqual(edit._plain(100_000.0), "100000", "sin ``thousands`` sigue como se tecleaba")
        self.i18n.set_language("en")
        self.assertEqual(edit._plain(100_000.0, thousands=True), "100,000")
        self.assertEqual(des.typed_number("100,000", "Production", thousands=True), 100_000.0)


class SimpleNamespaceObject:
    """Un objeto sin ``geoblender`` (las filas con lugar no lo leen)."""


if __name__ == "__main__":
    unittest.main()
