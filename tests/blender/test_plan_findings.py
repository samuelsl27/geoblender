# SPDX-License-Identifier: GPL-3.0-or-later
"""La ventana de hallazgos de las fases y de los avances con «Ir a» y la comprobación de la partición en la ficha (spec 022, T44; HU-022-4; RF-022-03, RF-022-04, RF-022-18, RF-022-19, RF-022-21,
RF-022-30; plan 022 §5.5; UI-01, UI-07, UI-08, UI-09, UI-11, UI-13, UI-16, UI-17, UI-18, UI-25, UI-28, UI-31, UI-34, UI-36; comprobación manual en la T50).

Sobre un proyecto real (``blender -b``) con V01 activa y lo guardado escrito con las funciones del dominio (como la T37: ``reserves.store.ResultWriter``; los hallazgos **sembrados** son los de
``phases_check`` y ``advance_run``: un hueco, un solape, una astilla y un área desfasada, y una pared, una berma estrecha, un déficit de capacidad y un aviso sin lugar) lejos del origen (± 8 km, donde un
float32 pierde casi medio milímetro):

- (a) ``geoblender.res_show_plan_findings`` («Hallazgos del plan…») es una clase real, **interna** (sin entrada de menú) y solo pide un proyecto abierto (vale en solo lectura: no escribe);
- (b) la ventana **lista lo guardado** (``res_pfn_`` y ``res_afn_``) con su tipo —un texto—, la fase o el avance y el frente con el nombre de la persona, el lugar y lo que mide, **igual que el cálculo del dominio**
  del que salió; y la de un cálculo abierto en memoria (la comprobación no escribe nunca) da lo mismo; (c) filtros por tipo y por avance o fase; (d) un aviso, **escrito una vez**; sin cálculo ni hallazgos,
  el estado vacío con su causa y qué hacer;
- (e) **«Ir a» sitúa la vista** en el lugar de cada hallazgo (a ± 8 km del origen, ≤ 0,5 mm) y sin Vista 3D se dice; (f) **no escribe ni corrige nada** (la huella de la carpeta y de cada capa es la de antes);
- (g) la ficha de la fase enseña **la comprobación de la partición** con su estado y su causa (suma de áreas = recinto) y la de la fase y del avance enlazan la ventana desde su línea de hallazgos; el resumen de
  un cálculo y el panel del plan, también; (h) todos los textos por el catálogo, sin claves internas, a las tres escalas, en español y en inglés; (z) registro simétrico.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import hashlib
import importlib
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support import ui_strings as us
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import FakeLayout, operator_self
from tests.support.trees import remove_tree

REASON = "Prueba de la ventana de hallazgos del plan"
WEST, SOUTH, SIZE_M = 700_000.0, 4_400_000.0, 400.0
SHOW = "geoblender.res_show_plan_findings"
GO_TO = "geoblender.core_go_to_place"
PARTITIONS = {"phs_01": "Fases de la cantera", "phs_02": "Fases con un hueco"}
PLAN_CODE = "pl01"
TOLERANCE_MM = 0.5
THIN = chr(0x202F)


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def plain(text: str) -> str:
    return text.replace(THIN, " ")


def window() -> bpy.types.Window:
    return bpy.context.window_manager.windows[0]


def view3d_areas() -> list[bpy.types.Area]:
    return [area for area in window().screen.areas if area.type == "VIEW_3D"]


def main_region(area: bpy.types.Area) -> bpy.types.Region:
    return next(region for region in area.regions if region.type == "WINDOW")


@contextmanager
def in_view(area: bpy.types.Area) -> Any:
    """El contexto de una Vista 3D (como un botón de una ventana lanzado desde ella)."""
    with bpy.context.temp_override(window=window(), area=area, region=main_region(area)):
        yield


class PlanFindingsTest(unittest.TestCase):
    """La extensión habilitada una vez, un proyecto con V01 activa y sus particiones, su plan y sus hallazgos escritos (las pruebas, en el orden de sus letras)."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t44-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("commands", "bl.ui.commands"), ("res_plan", "bl.ops.res_plan"),
                             ("res_findings", "bl.ops.res_plan_findings"), ("plan_findings", "bl.ui.plan_findings"), ("plan_panels", "bl.ui.plan_panels"), ("plan_card", "bl.ui.plan_card"),
                             ("card", "bl.ui.card"), ("view_panels", "bl.ui.view_panels"), ("phase_views", "bl.scene.phase_views"), ("constraint_panels", "bl.ui.constraint_panels"),
                             ("labels", "bl.ui.labels"), ("ui_views", "bl.ui.views"), ("i18n", "core.i18n"), ("georef", "core.georef"), ("operations", "core.provenance.operations"),
                             ("figures", "core.provenance.figures"), ("provenance", "reserves.provenance"), ("res_store", "reserves.store"), ("phases_layer", "reserves.phases_layer"),
                             ("advance_layer", "reserves.advance_layer"), ("phases_model", "reserves.phases_model"), ("plan_model", "reserves.plan_model"),
                             ("domain", "reserves.plan_findings"), ("advance_card", "reserves.advance_card"), ("datasets", "core.datasets.registry"), ("catalog_search", "core.catalog.search")):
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
        origin = cls.project.origin
        cls.x0, cls.y0 = float(origin.x0), float(origin.y0)
        cls.seed()
        cls.write_partition("phs_01", PARTITIONS["phs_01"], enclosure=30_000.0, findings=cls.phase_findings)
        cls.write_partition("phs_02", PARTITIONS["phs_02"], enclosure=30_005.75, findings=())
        cls.write_plan()

    # --- Lo sembrado -------------------------------------------------------------------------------------------------

    @classmethod
    def at(cls, east: float, north: float) -> tuple[float, float]:
        return cls.x0 + east, cls.y0 + north

    @classmethod
    def seed(cls) -> None:
        """Los hallazgos como los dejan las comprobaciones del dominio (``PhaseFinding`` y ``AdvanceFinding``), lejos del origen."""
        pf, af = cls.phases_model.PhaseFinding, cls.plan_model.AdvanceFinding
        cls.phase_findings = (
            pf("res.phase_gap", phase="A", other="B", place=cls.at(8010.0, 8010.0), area_m2=5.75, values={"value": "5,75", "place": "x", "phases": "A, B"}),
            pf("res.phase_overlap", phase="A", other="B", place=cls.at(8020.0, 8020.0), area_m2=0.85, values={"phase": "A", "other": "B", "value": "0,85", "place": "x"}),
            pf("res.phase_sliver", phase="C", place=cls.at(-8000.0, -8010.0), area_m2=12.5, width_m=1.5, values={"phase": "C", "value": "12,5", "width": "1,5", "place": "x"}),
            pf("res.phase_area_stale", phase="B", place=cls.at(-7990.0, -7990.0), area_m2=10_000.0, values={"field": "nota", "phase": "B", "value": "9 000", "actual": "10 000", "tolerance": "0,01"}),
        )
        cls.advance_findings = (
            af("res.advance_wall", "a2", "f1", place=cls.at(-7990.0, 8010.0), length_m=10.0, max_diff_m=4.5, values={"advance": "Año 2", "place": "x", "value": "87,0", "face": "75,0"}),
            af("res.advance_berm_narrow", "a1", "f1", place=cls.at(-8005.0, 8005.0), length_m=25.0, values={"advance": "Año 1", "place": "x", "value": "3", "berm": "5", "elevation": "1 040"}),
            af("res.advance_capacity_deficit", "a2", volume_m3=33_538.4, values={"period": "Año 2", "waste": 49_538.4, "capacity": 16_000.0, "value": 33_538.4}),
            af("res.advance_stages_diff", "", values={"phase": "A", "value": "1", "diff": "2", "tolerance": "0,5"}),
        )

    @classmethod
    def square(cls, shift_x: float, shift_y: float, side: float = 100.0) -> np.ndarray:
        x, y = cls.x0 + shift_x, cls.y0 + shift_y
        return np.array([[x, y], [x + side, y], [x + side, y + side], [x, y + side], [x, y]], dtype=np.float64)

    @classmethod
    def write_partition(cls, code: str, name: str, *, enclosure: float, findings: tuple[Any, ...]) -> None:
        rows = tuple(cls.phases_layer.PhaseLayerRow(phase, order, "explotación", True, False, 1, 4, 10_000.0, 400.0, None, None, ((cls.square(x, y),),))
                     for phase, order, x, y in (("A", 1, 8000.0, 8000.0), ("B", 2, -8000.0, -8000.0), ("C", 3, 8000.0, -8000.0)))
        handle = cls.operations.begin_operation(cls.project, cls.provenance.PHASES, settings={"code": code, "name": name, "mode": "rules"}, executor="blender", version=cls.v01.uid)
        specs = [cls.figures.FigureSpec("res.phases_area_m2", enclosure, "m2", scope={"partition": code})]
        for row in rows:
            scope = {"phase": row.name, "partition": code}
            specs += [cls.figures.FigureSpec("res.phase_area_m2", row.area_m2, "m2", scope=scope), cls.figures.FigureSpec("res.phase_perimeter_m", row.perimeter_m, "m", scope=scope),
                      cls.figures.FigureSpec("res.phase_vertices", float(row.vertices), "-", scope=scope)]
        layer_rows = cls.phases_layer.finding_layer_rows(findings)
        with cls.res_store.ResultWriter(cls.project, handle) as out:
            out.layer(cls.provenance.PHASE_LAYER, code, lambda conn, table: cls.phases_layer.write_phase_layer(conn, table, rows, srs_id=cls.srs, label=f"V01 {code}"))
            out.layer(cls.provenance.PHASE_FINDINGS, code, lambda conn, table: cls.phases_layer.write_finding_layer(conn, table, layer_rows, srs_id=cls.srs, label=f"V01 {code}"))
            out.commit(figures=tuple(specs), message="Fases de prueba")

    @classmethod
    def write_plan(cls) -> None:
        import datetime

        contours = []
        for index, (front, front_name, period, period_name, fixed) in enumerate((("f1", "Frente oeste", "a1", "Año 1", False), ("f1", "Frente oeste", "a2", "Año 2", False))):
            contours.append(cls.advance_layer.ContourRow(front, front_name, period, period_name, datetime.date(2027 + index, 1, 1), datetime.date(2028 + index, 1, 1), 1.0, 20.0 + index,
                                                         99_000.0, 100_000.0, -1.0, "t", fixed, ((cls.square(-8000.0 + 200.0 * index, 8000.0),),)))
        rows = cls.advance_layer.finding_rows(cls.advance_findings)
        handle = cls.operations.begin_operation(cls.project, cls.provenance.ADVANCES, settings={"code": PLAN_CODE, "name": "Plan de la cantera"}, executor="blender", version=cls.v01.uid)
        with cls.res_store.ResultWriter(cls.project, handle) as out:
            out.layer(cls.provenance.ADVANCE_CONTOURS, PLAN_CODE, lambda conn, table: cls.advance_layer.write_contour_layer(conn, table, contours, srs_id=cls.srs, label="V01"))
            out.layer(cls.provenance.ADVANCE_FINDINGS, PLAN_CODE, lambda conn, table: cls.advance_layer.write_finding_layer(conn, table, rows, srs_id=cls.srs, label="V01"))
            out.commit(message="Avances de prueba")

    # --- Ayudas ------------------------------------------------------------------------------------------------------

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.plan_findings.clear)
        self.addCleanup(self.res_plan.discard_calculation)

    def digest(self) -> str:
        """La huella de **toda** la carpeta del proyecto: idéntica antes y después de lo que no escribe nada."""
        digest = hashlib.sha256()
        for path in sorted(item for item in (self.folder / "proyectos").rglob("*") if item.is_file()):
            digest.update(path.relative_to(self.folder).as_posix().encode("utf-8"))
            digest.update(path.read_bytes())
        return digest.hexdigest()

    def cls_of(self) -> Any:
        return self.commands.registered_class(SHOW)

    def fake(self, **values: Any) -> Any:
        shown = {"source": "phases", "code": "", "version": "", "subject": "", "kind": "", "in_dialog": False, "report": lambda kinds, text: None}
        return operator_self(self.cls_of(), **{**shown, **values})

    def invoke(self, **values: Any) -> Any:
        """Invoca la orden con un diálogo de mentira y devuelve el operador (la ventana queda abierta en ``plan_findings``)."""
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=window(), window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        operator = self.fake(**values)
        self.assertEqual(self.cls_of().invoke(operator, context, None), {"RUNNING_MODAL"})
        operator.dialog = dialog
        return operator

    def locator(self, name: str) -> str:
        """La tabla del proyecto de un dato de la versión V01 (el nombre del dato no es el de su tabla)."""
        with self.project.read() as conn:
            return str(self.datasets.get(conn, name, version_uid=self.v01.uid).locator)

    def rows(self) -> list[Any]:
        return list(self.plan_findings.view().finding_rows)

    def drawn(self, width: int = 520) -> FakeLayout:
        layout = FakeLayout()
        self.plan_findings.draw(layout, width)
        return layout

    def held(self, mode: str) -> Any:
        if mode == "advances":
            plan = SimpleNamespace(shown="Plan de la cantera", periods=(SimpleNamespace(code="a1", shown="Año 1"), SimpleNamespace(code="a2", shown="Año 2")),
                                   fronts=(SimpleNamespace(code="f1", shown="Frente oeste"),))
            calculation = SimpleNamespace(findings=self.advance_findings, prepared=SimpleNamespace(plan=plan), creatable=True)
        else:
            calculation = SimpleNamespace(findings=self.phase_findings, prepared=SimpleNamespace(mode=mode), creatable=True)
        title = "Comprobación de «dibujada»" if mode == "check" else "Plan de la cantera"
        held = self.res_plan._Held(calculation, mode, "", "comprobacion", "V01", title, self.project, {})  # noqa: SLF001
        self.res_plan.hold_calculation(held)
        return held

    # --- a: la orden -------------------------------------------------------------------------------------------------

    def test_a_the_order_is_a_real_internal_class_without_a_menu_entry_and_only_needs_an_open_project(self) -> None:
        """RF-022-30, UI-13: ``geoblender.res_show_plan_findings`` es una clase real (``bl.ops.res_plan_findings``), **interna** del catálogo (sin entrada de menú) con su etiqueta y su descripción en los dos
        idiomas; solo pide un proyecto abierto (no escribe: vale en solo lectura) y, sin él, dice por qué."""
        cls = self.cls_of()
        self.assertIn(cls, self.res_findings.classes)
        self.assertFalse(self.commands.is_provisional(cls))
        command = self.commands.catalog().commands[SHOW]
        self.assertEqual((command.kind, command.entry), ("internal", "R-50"))
        self.assertEqual(self.commands.text(command.label), cls.bl_label)
        self.assertEqual(self.commands.text(command.label), "Hallazgos del plan…")
        self.assertNotEqual(self.commands.text(command.description), command.description, "la descripción, traducida")
        self.i18n.set_language("en")
        self.assertEqual(self.commands.text(command.label), "Plan findings…")
        self.i18n.set_language("es")
        self.assertEqual(self.catalog_search.path_text(self.commands.catalog(), SHOW, "es"), "Hallazgos del plan…", "sin entrada de menú: el camino es solo su nombre")
        self.assertTrue(cls.poll(bpy.context))
        with mock.patch.object(self.res_findings.project_session, "current", return_value=None), mock.patch.object(cls, "poll_message_set", create=True) as why:
            self.assertFalse(cls.poll(bpy.context))
        self.assertIn("proyecto", why.call_args.args[0].lower())
        with mock.patch.object(self.session, "write_unavailable", side_effect=AssertionError("no escribe: no mira si se puede escribir")):
            self.assertTrue(cls.poll(bpy.context))

    # --- b: lo guardado y lo abierto ---------------------------------------------------------------------------------

    def test_b_the_window_lists_what_the_partition_stores_with_type_phases_place_and_magnitudes(self) -> None:
        """RF-022-03, RF-022-04, UI-07, UI-08: la ventana de la partición guardada lista cada hallazgo de ``res_pfn_`` con su tipo (un texto), las fases, el lugar (X e Y absolutas, a ± 8 km del origen) y
        el área o el ancho con su formato, **igual que el cálculo del dominio** del que salió."""
        self.invoke(source="phases", code="phs_01")
        listing = self.plan_findings.listing()
        self.assertEqual(listing.where, "Partición «Fases de la cantera» · V01")
        self.assertEqual(listing.entries, tuple(self.domain.phase_entry(item) for item in self.phase_findings), "lo guardado es lo que dio el cálculo")
        rows = self.rows()
        self.assertEqual([row.name for row in rows], ["Hueco · A, B", "Solape · A, B", "Astilla · C", "Área desfasada · B"])
        gap = [line for line in rows[0].info.splitlines()]
        self.assertEqual(gap[0], "Hueco")
        self.assertEqual(gap[1], "Fases «A» y «B»")
        self.assertEqual(plain(gap[2]), f"Lugar: X {plain(self.i18n.format_number(self.x0 + 8010.0, 2))} · Y {plain(self.i18n.format_number(self.y0 + 8010.0, 2))}")
        self.assertEqual(plain(gap[3]), "Área 5,75 m²")
        self.assertEqual(plain(rows[2].info.splitlines()[3]), "Área 12,50 m² · Ancho 1,50 m")
        with self.project.read() as conn:
            stored = self.phases_layer.read_finding_layer(conn, self.locator("res_pfn_phs_01"))
        self.assertEqual(len(stored), len(rows))
        for row in rows:
            self.assertEqual(us.violations(row.name), [], row.name)
            for line in row.info.splitlines():
                self.assertEqual(us.violations(line), [], line)

    def test_c_the_window_of_the_plan_lists_its_advances_with_the_names_of_the_person(self) -> None:
        """RF-022-18, RF-022-19, RF-022-21: la ventana de un plan guardado (``res_afn_``) lista la pared, la berma estrecha, el déficit y el aviso sin lugar con el nombre del avance y del frente que dio la
        persona (el del contorno), la longitud, el volumen y la diferencia máxima; igual que el cálculo del dominio."""
        self.invoke(source="advances", code=PLAN_CODE)
        listing = self.plan_findings.listing()
        self.assertEqual(listing.where, "Plan «Plan de la cantera» · V01")
        periods, fronts = {"a1": "Año 1", "a2": "Año 2"}, {"f1": "Frente oeste"}
        self.assertEqual(listing.entries, tuple(self.domain.advance_entry(item, periods, fronts) for item in self.advance_findings))
        rows = self.rows()
        self.assertEqual([row.name for row in rows], ["Pared · Año 2 · Frente oeste", "Berma estrecha · Año 1 · Frente oeste", "Déficit de capacidad · Año 2", "Avances distintos de la cubicación directa"])
        self.assertEqual(plain(rows[0].info.splitlines()[3]), "Longitud 10,00 m · Diferencia máxima 4,50 m")
        self.assertEqual(plain(rows[2].info.splitlines()[3]), "Volumen 33 538,4 m³")
        self.assertEqual(rows[2].code, "", "el déficit no tiene lugar: sin «Ir a»")
        self.assertIn("No tiene lugar: es de todo el plan", rows[3].info)
        self.assertTrue(all(row.code for row in rows[:2]))

    def test_d_the_open_calculation_gives_the_same_findings_and_the_check_never_writes_them(self) -> None:
        """RF-022-04, RF-022-18: la ventana de un cálculo abierto en memoria —«Comprobar fases…» no escribe nunca— da lo mismo que lo guardado de su cálculo; la de unos avances sin crear usa los
        nombres de su plan; sin cálculo abierto lo dice."""
        before = self.digest()
        self.held("check")
        self.invoke(source="held")
        listing = self.plan_findings.listing()
        self.assertTrue(listing.held)
        self.assertEqual(listing.where, "Cálculo abierto: Comprobación de «dibujada»")
        self.assertEqual(listing.entries, tuple(self.domain.phase_entry(item) for item in self.phase_findings))
        self.plan_findings.clear()
        self.res_plan.discard_calculation()
        self.held("advances")
        self.invoke(source="held")
        names = [row.name for row in self.rows()]
        self.assertEqual(names[0], "Pared · Año 2 · Frente oeste")
        self.assertEqual(self.digest(), before, "ni abrirla escribe en el proyecto")
        self.plan_findings.clear()
        self.res_plan.discard_calculation()
        reports: list[tuple[Any, str]] = []
        operator = self.fake(source="held", report=lambda kinds, text: reports.append((kinds, text)))
        context = SimpleNamespace(window=window(), window_manager=SimpleNamespace(invoke_props_dialog=mock.Mock()))
        self.assertEqual(self.cls_of().invoke(operator, context, None), {"CANCELLED"})
        self.assertEqual(reports[0][0], {"ERROR"})
        self.assertIn("No hay un cálculo abierto", reports[0][1])
        self.assertIsNone(self.plan_findings.listing())

    def test_e_an_unknown_partition_or_plan_is_refused_with_its_object_its_value_and_what_to_do(self) -> None:
        """UI-09, UI-13: una partición o un plan que no están en la versión, o sin versión activa, se rechazan con el objeto, el valor y qué hacer; ninguna ventana se abre."""
        reports: list[str] = []
        context = SimpleNamespace(window=window(), window_manager=SimpleNamespace(invoke_props_dialog=mock.Mock()))
        for values, wanted in (({"source": "phases", "code": "phs_99"}, "«Fases de la cantera», «Fases con un hueco»"), ({"source": "advances", "code": "nada"}, "«Plan de la cantera»"),
                               ({"source": "otra"}, "«otra»")):
            with self.subTest(values=values):
                reports.clear()
                operator = self.fake(report=lambda kinds, text: reports.append(text), **values)
                self.assertEqual(self.cls_of().invoke(operator, context, None), {"CANCELLED"})
                self.assertIn(wanted, reports[0], "los nombres de lo que hay, no el código que se pidió")
                self.assertNotIn("phs_99", reports[0])
                self.assertEqual(us.violations(reports[0]), [], reports[0])
                self.assertIsNone(self.plan_findings.listing())

    # --- c: filtros -------------------------------------------------------------------------------------------------

    def test_f_the_window_filters_by_type_and_by_advance_or_phase_without_reading_the_project(self) -> None:
        """RF-022-30: se filtra por tipo y por avance (o por fase); cambiar un filtro vuelve a filtrar lo leído, sin leer el proyecto; los filtros ofrecen solo lo que hay con su nombre y un «cualquiera»;
        un filtro que no deja nada lo dice."""
        self.invoke(source="advances", code=PLAN_CODE)
        view = self.plan_findings.view()
        kinds = [item[1] for item in self.plan_findings.kind_items(view, None)]
        self.assertEqual(kinds, ["Cualquier tipo", "Pared", "Berma estrecha", "Déficit de capacidad", "Avances distintos de la cubicación directa"])
        subjects = [item[1] for item in self.plan_findings.subject_items(view, None)]
        self.assertEqual(subjects, ["Cualquier avance", "Año 2", "Año 1"])
        with mock.patch.object(self.project, "read", side_effect=AssertionError("filtrar no lee el proyecto")):
            view.finding_subject = "a2"
            self.assertEqual([row.name for row in self.rows()], ["Pared · Año 2 · Frente oeste", "Déficit de capacidad · Año 2"])
            view.finding_kind = "res.advance_wall"
            self.assertEqual([row.name for row in self.rows()], ["Pared · Año 2 · Frente oeste"])
            view.finding_subject = "a1"
            self.assertEqual(self.rows(), [])
            self.assertIn("Ningún hallazgo coincide con el filtro", plain(" ".join(self.drawn().texts())))
            view.finding_kind, view.finding_subject = "ANY", "ANY"
            self.assertEqual(len(self.rows()), 4)
        self.invoke(source="phases", code="phs_01", subject="B")
        self.assertEqual([row.name for row in self.rows()], ["Hueco · A, B", "Solape · A, B", "Área desfasada · B"], "abierta desde la ficha de la fase B: filtrada por ella")
        self.assertEqual(self.plan_findings.view().finding_subject, "B")
        self.assertEqual([item[1] for item in self.plan_findings.subject_items(self.plan_findings.view(), None)], ["Cualquier fase", "A", "B", "C"])

    # --- d: el dibujo ------------------------------------------------------------------------------------------------

    def test_g_the_warning_is_written_once_and_the_origin_and_the_count_are_in_view(self) -> None:
        """UI-09, UI-23, UI-25: el aviso de que un hallazgo no corrige nada se escribe **una vez**, no por hallazgo; de dónde son (el nombre de la partición o del plan y la versión) y cuántos se ven de cuántos
        están a la vista; los filtros llevan su rótulo; la lista es una lista (no un texto por hallazgo)."""
        self.invoke(source="phases", code="phs_01")
        layout = self.drawn()
        texts = [plain(text) for text in layout.texts()]
        warning = [text for text in texts if "no corrige nada" in text]
        self.assertEqual(len(warning), 1, texts)
        self.assertIn("Partición «Fases de la cantera» · V01", texts)
        self.assertTrue(any(text.startswith("4 de 4 hallazgos") for text in texts), texts)
        self.assertEqual([item.target for item in layout.of_kind("prop")], ["finding_kind", "finding_subject"])
        self.assertEqual([item.text for item in layout.of_kind("prop")], ["Tipo", "Fase"])
        self.assertEqual(len(layout.of_kind("template_list")), 1)
        self.assertEqual(layout.of_kind("template_list")[0].target, self.plan_panels.ITEMS_LIST)
        for count in range(0, 4):  # cuantos más hallazgos, el mismo aviso: una vez
            self.plan_findings.view().finding_index = count
            self.assertEqual(len([text for text in self.drawn().texts() if "no corrige nada" in text]), 1)
        self.invoke(source="advances", code=PLAN_CODE)
        self.assertEqual([item.text for item in self.drawn().of_kind("prop")], ["Tipo", "Avance"])

    def test_h_each_row_with_a_place_has_its_go_to_button_with_the_place_as_text_and_one_without_says_why(self) -> None:
        """RF-022-30, RF-022-04, ADR-0005: el hallazgo elegido enseña todo lo suyo y su botón «Ir a» (``core_go_to_place``) con las coordenadas absolutas como **texto** (nunca un float32) y el radio de
        su área o su longitud; uno sin lugar no ofrece «Ir a» y dice que es de todo el plan; el botón va en su propia fila."""
        self.invoke(source="advances", code=PLAN_CODE)
        view = self.plan_findings.view()
        wall = self.domain.advance_entry(self.advance_findings[0], {"a1": "Año 1", "a2": "Año 2"}, {"f1": "Frente oeste"})
        view.finding_index = 0
        layout = self.drawn()
        (button,) = [item for item in layout.of_kind("operator") if item.target == GO_TO]
        place = self.constraint_panels.place_of(wall.place[0], wall.place[1], wall.radius_basis_m2)
        self.assertEqual((button.properties.x, button.properties.y, button.properties.radius), place)
        self.assertTrue(all(isinstance(value, str) for value in place))
        self.assertEqual(float(button.properties.x), self.x0 - 7990.0)
        self.assertEqual(float(button.properties.radius), 25.0, "el radio mínimo de «Ir a»: 1,5 × la longitud de 10 m no llega a él")
        self.assertEqual([item.kind for item in layout.items if item.layout is button.layout], ["operator"], "«Ir a» en su propia fila")
        self.assertEqual(button.text, "Ir a")
        view.finding_index = 2
        layout = self.drawn()
        self.assertEqual([item for item in layout.of_kind("operator") if item.target == GO_TO], [])
        self.assertIn("No tiene lugar: es de todo el plan", " ".join(layout.texts()).replace("  ", " "))
        view.finding_index = 3
        self.assertEqual([item for item in self.drawn().of_kind("operator") if item.target == GO_TO], [])

    def test_i_without_a_3d_view_the_window_says_so_instead_of_offering_a_dead_button(self) -> None:
        """UI-13, UI-09: sin Vista 3D en la ventana, la ventana lo dice **una vez** (el botón «Ir a» sale desactivado con su motivo, el del ``poll`` de la orden) en vez de dejar la vista vacía."""
        self.invoke(source="phases", code="phs_01")
        self.plan_findings.view().finding_index = 0
        with mock.patch.object(self.ui_views, "target_view3d", return_value=None):
            layout = self.drawn()
            texts = [plain(text) for text in layout.texts()]
            self.assertEqual(len([text for text in texts if "no hay ninguna vista 3d" in text.lower()]), 1, texts)
        with mock.patch.object(self.ui_views, "target_view3d", return_value=object()):
            self.assertFalse([text for text in self.drawn().texts() if "Vista 3D" in text])

    def test_j_go_to_frames_the_view_on_the_place_of_the_finding_far_from_the_origin(self) -> None:
        """RF-022-30, ADR-0005: el botón «Ir a» de cada hallazgo, ejecutado, sitúa la Vista 3D en su lugar: la ubicación de la vista es el lugar local (absoluto − GeoOrigin, en float64) con un error ≤ 0,5 mm
        a ± 8 km del origen, y sin Vista 3D la orden lo dice."""
        self.invoke(source="phases", code="phs_01")
        view = self.plan_findings.view()
        area = view3d_areas()[0]
        rv3d = area.spaces.active.region_3d
        for index, entry in enumerate(self.plan_findings.listing().entries):
            with self.subTest(finding=entry.short_text):
                view.finding_index = index
                (button,) = [item for item in self.drawn().of_kind("operator") if item.target == GO_TO]
                rv3d.view_location = (0.0, 0.0, 0.0)
                with in_view(area):
                    self.assertEqual(bpy.ops.geoblender.core_go_to_place(x=button.properties.x, y=button.properties.y, radius=button.properties.radius), {"FINISHED"})
                self.assertLessEqual(abs(rv3d.view_location.x - (entry.place[0] - self.x0)) * 1000.0, TOLERANCE_MM)
                self.assertLessEqual(abs(rv3d.view_location.y - (entry.place[1] - self.y0)) * 1000.0, TOLERANCE_MM)
        for each in view3d_areas():
            each.type = "OUTLINER"
            self.addCleanup(setattr, each, "type", "VIEW_3D")
        with self.assertRaisesRegex(RuntimeError, "Vista 3D"):
            bpy.ops.geoblender.core_go_to_place(x=button.properties.x, y=button.properties.y, radius=button.properties.radius)

    def test_k_empty_states_say_the_cause_and_what_to_do(self) -> None:
        """UI-13: una partición sin hallazgos, unos avances sin capa de hallazgos, un cálculo sin ninguno y un filtro que no deja nada dicen **por qué** y qué hacer; con la lista vacía no hay lista ni «Ir a»."""
        self.invoke(source="phases", code="phs_02")
        layout = self.drawn()
        texts = [plain(text) for text in layout.texts()]
        self.assertTrue(any("«Fases con un hueco» no tiene hallazgos" in text for text in texts), texts)
        self.assertEqual(self.rows(), [])
        self.assertEqual(layout.of_kind("template_list"), [])
        self.assertEqual([item for item in layout.of_kind("operator") if item.target == GO_TO], [])
        self.plan_findings.clear()
        self.res_plan.hold_calculation(self.res_plan._Held(SimpleNamespace(findings=(), prepared=SimpleNamespace(mode="check")), "check", "", "comprobacion", "V01", "Comprobación de «x»",  # noqa: SLF001
                                                           self.project, {}))
        self.invoke(source="held")
        self.assertTrue(any("El cálculo abierto no tiene hallazgos" in plain(text) for text in self.drawn().texts()))
        self.plan_findings.clear()
        self.assertTrue(any("No hay hallazgos que enseñar" in plain(text) for text in self.drawn().texts()), "sin ventana abierta, también dice qué hacer")

    # --- e: no escribe ni corrige ------------------------------------------------------------------------------------

    def test_l_it_writes_and_corrects_nothing_neither_opening_filtering_nor_going_to_nor_closing(self) -> None:
        """§4.4, UI-18, RF-022-04: abrir la ventana, filtrar, ir a un lugar, cerrar y listarla desde un guion (con el informe entero) **no cambian nada**: la huella de la carpeta del proyecto y el contenido
        de cada capa de hallazgos, de fases y de contornos son los de antes; el informe lleva un aviso por hallazgo, sin claves."""
        tables = tuple(self.locator(name) for name in ("res_pfn_phs_01", "res_phs_phs_01", "res_phs_phs_02", "res_afn_pl01", "res_pad_pl01"))

        def tables_digest() -> str:
            digest = hashlib.sha256()
            with self.project.read() as conn:
                for table in tables:
                    for row in conn.execute(f'SELECT * FROM "{table}" ORDER BY fid'):
                        digest.update(repr(tuple(bytes(item) if isinstance(item, (bytes, memoryview)) else item for item in row)).encode("utf-8"))
            return digest.hexdigest()

        folder, layers = self.digest(), tables_digest()
        for source, code in (("phases", "phs_01"), ("advances", PLAN_CODE)):
            self.invoke(source=source, code=code)
            view = self.plan_findings.view()
            view.finding_kind = "ANY"
            view.finding_index = 1
            self.drawn()
            self.cls_of().cancel(self.fake(in_dialog=True), bpy.context)
            self.assertIsNone(self.plan_findings.listing(), "cerrarla la suelta")
        reports: list[tuple[Any, str]] = []
        operator = self.fake(source="phases", code="phs_01", report=lambda kinds, text: reports.append((kinds, text)))
        self.assertEqual(self.cls_of().execute(operator, bpy.context), {"FINISHED"})
        self.assertEqual(reports[0][0], {"INFO"})
        self.assertEqual([kinds for kinds, _text in reports[1:]], [{"WARNING"}] * 4)
        for _kinds, text in reports:
            self.assertEqual(us.violations(text), [], text)
        self.assertIn("Hueco", reports[1][1])
        self.assertIsNone(self.plan_findings.listing(), "sin ventana, el informe no deja lo leído en memoria")
        self.assertEqual(self.digest(), folder)
        self.assertEqual(tables_digest(), layers, "ningún hallazgo corrigió nada")

    def test_m_closing_the_window_or_the_project_drops_what_was_read(self) -> None:
        """UI-11, UI-16: cerrar la ventana (el botón o Esc) y cambiar de proyecto sueltan lo leído y vacían la lista; el botón de la ventana se llama «Cerrar los hallazgos» y no hace nada más."""
        operator = self.invoke(source="phases", code="phs_01")
        self.assertEqual(operator.dialog.call_args.kwargs["confirm_text"], "Cerrar los hallazgos")
        self.assertEqual(operator.dialog.call_args.kwargs["title"], "Hallazgos del plan…")
        self.assertEqual(operator.dialog.call_args.kwargs["width"], self.res_plan.DIALOG_WIDTH)
        self.assertEqual(len(self.rows()), 4)
        self.assertEqual(self.cls_of().execute(operator, bpy.context), {"FINISHED"})
        self.assertIsNone(self.plan_findings.listing())
        self.assertEqual(self.rows(), [])
        self.invoke(source="phases", code="phs_01")
        self.plan_findings.project_changed(None)
        self.assertIsNone(self.plan_findings.listing())
        self.assertEqual(self.rows(), [])

    # --- f: la ficha, el resumen y el panel --------------------------------------------------------------------------

    def phase_record(self, code: str) -> Any:
        with self.project.read() as conn:
            return self.datasets.get(conn, f"res_phs_{code}", version_uid=self.v01.uid)

    def test_n_the_card_of_a_phase_shows_the_check_of_the_partition_with_its_state_and_its_cause(self) -> None:
        """RF-022-01, RF-022-30, UI-25, UI-31: la ficha de la fase enseña la **comprobación de la partición** (suma de las áreas de las fases = área del recinto, sin huecos ni solapes) de lo guardado: superada
        con su texto y, si la suma no es la del recinto, no superada con la diferencia y su causa y en alerta; el estado va con texto, no solo con color; y sin calcular."""
        volumes = _module("reserves.volumes")
        with mock.patch.object(volumes, "volume_steps", side_effect=AssertionError("la ficha no calcula")):
            good = self.phase_card_of("phs_01", "A")
            bad = self.phase_card_of("phs_02", "A")
        passed = [entry for entry in good if entry.kind == "field" and "Comprobación de la partición" in entry.text]
        self.assertEqual(len(passed), 1)
        self.assertTrue(passed[0].text.startswith("Comprobación de la partición superada"))
        self.assertFalse(passed[0].alert)
        self.assertIn("sin huecos ni solapes", passed[0].text)
        self.assertEqual(plain(passed[0].text).count("30 000,00 m²"), 2, "la suma y el recinto")
        failed = [entry for entry in bad if entry.kind == "field" and "Comprobación de la partición" in entry.text]
        self.assertEqual(len(failed), 1)
        self.assertTrue(failed[0].text.startswith("Comprobación de la partición no superada"))
        self.assertTrue(failed[0].alert, "en alerta, con su texto")
        self.assertIn("diferencia −5,75 m²", plain(failed[0].text))
        self.assertIn("un hueco o un solape", failed[0].text)
        texts = [entry.text for entry in good]
        self.assertLess(texts.index(passed[0].text), texts.index("Cifras de la fase"), "con el estado, antes de las cifras")
        for entry in (*good, *bad):
            if "Comprobación" in entry.text:
                self.assertEqual(us.violations(entry.text), [], entry.text)

    def phase_card_of(self, code: str, phase: str) -> Any:
        record = self.phase_record(code)
        with self.project.read() as conn:
            return self.advance_card.phase_card(self.project, conn, record, phase)

    def test_o_the_cards_of_a_phase_and_of_an_advance_link_the_window_from_their_findings_line(self) -> None:
        """RF-022-30: la ficha de una fase con hallazgos y la de un avance con ellos llevan, tras sus hallazgos, un enlace «Mostrar los hallazgos…» que abre la ventana filtrada por esa fase o ese avance
        (partición o plan, versión y fase o periodo); sin hallazgos, ningún enlace; la ficha lo dibuja como un botón de la orden."""
        phase_a = self.phase_card_of("phs_01", "A")
        links = [entry for entry in phase_a if entry.kind == "findings"]
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0].text, "Mostrar los hallazgos…")
        self.assertEqual(links[0].scope, ("phases", "phs_01", self.v01.uid, "A"))
        self.assertEqual([entry for entry in self.phase_card_of("phs_02", "A") if entry.kind == "findings"], [], "sin hallazgos, sin enlace")
        self.assertEqual([entry for entry in self.phase_card_of("phs_01", "C") if entry.kind == "findings"][0].scope[3], "C")
        record = self.advance_record()
        with self.project.read() as conn:
            advance = self.advance_card.advance_card(self.project, conn, record, "a2", "f1")
            first = self.advance_card.advance_card(self.project, conn, record, "a1", "f1")
        (link,) = [entry for entry in advance if entry.kind == "findings"]
        self.assertEqual(link.scope, ("advances", PLAN_CODE, self.v01.uid, "a2"))
        self.assertEqual(len([entry for entry in first if entry.kind == "findings"]), 1, "el Año 1 tiene la berma estrecha")
        obj = SimpleNamespace(get=lambda key, default=None: {self.phase_views.PHASE_PROPERTY: "A"}.get(key, default), geoblender=SimpleNamespace(dataset_uid=self.phase_record("phs_01").uid))
        lines = self.plan_card.phase_lines(self.project, obj)
        (shown,) = [line for line in lines if line.kind == self.card.ROW_FINDINGS]
        self.assertEqual(shown.uid, f"phases;phs_01;{self.v01.uid};A")
        layout = FakeLayout()
        self.card._draw_rows(layout, [shown], SimpleNamespace(), 300.0)  # noqa: SLF001
        (button,) = [item for item in layout.of_kind("operator") if item.target == SHOW]
        self.assertEqual((button.properties.source, button.properties.code, button.properties.version, button.properties.subject), ("phases", "phs_01", self.v01.uid, "A"))
        self.assertEqual(button.text, "Mostrar los hallazgos…")

    def advance_record(self) -> Any:
        with self.project.read() as conn:
            return self.datasets.get(conn, f"res_pad_{PLAN_CODE}", version_uid=self.v01.uid)

    def test_p_the_summary_of_a_calculation_and_the_plan_panel_offer_the_window(self) -> None:
        """RF-022-04, RF-022-18, UI-13: el resumen de un cálculo (la ventana de crear de las fases y de los avances) dibuja un botón «Mostrar los hallazgos…» **solo si hay hallazgos** (con el cálculo abierto
        como origen); el panel del plan lo ofrece para los avances creados, con cuántos hallazgos hay, y no lo ofrece si el plan aún no tiene avances."""
        self.plan_panels.show("Comprobación", (self.plan_panels.SummaryLine("Un hueco"),), findings=1)
        self.addCleanup(self.plan_panels.clear)
        layout = FakeLayout()
        self.plan_panels.draw_summary(layout, 520)
        (button,) = [item for item in layout.of_kind("operator") if item.target == SHOW]
        self.assertEqual(button.properties.source, "held")
        self.assertEqual(button.text, "Mostrar los hallazgos…")
        self.plan_panels.show("Comprobación", (self.plan_panels.SummaryLine("Nada"),), findings=0)
        layout = FakeLayout()
        self.plan_panels.draw_summary(layout, 520)
        self.assertEqual([item for item in layout.of_kind("operator") if item.target == SHOW], [])
        with self.project.read() as conn:
            self.assertEqual(self.domain.count_advance_findings(conn, PLAN_CODE, self.v01.uid), 4)
            self.assertIsNone(self.domain.count_advance_findings(conn, "otro", self.v01.uid), "un plan sin avances creados")
        layout = FakeLayout()
        self.plan_panels.draw_findings_link(layout, 300.0, PLAN_CODE, 4)
        (button,) = [item for item in layout.of_kind("operator") if item.target == SHOW]
        self.assertEqual((button.properties.source, button.properties.code), ("advances", PLAN_CODE))
        self.assertTrue(any("4 hallazgos" in plain(text) for text in layout.texts()), layout.texts())
        layout = FakeLayout()
        self.plan_panels.draw_findings_link(layout, 300.0, PLAN_CODE, None)
        self.assertEqual(layout.items, [])

    # --- g: textos, escalas ------------------------------------------------------------------------------------------

    def test_q_the_window_fits_at_the_three_scales_and_no_label_is_cut_nor_shows_a_key_in_either_language(self) -> None:
        """UI-01, UI-28, UI-08, UI-34: la ventana cabe en 1920 × 1001 a 1,0, 1,25 y 1,5556 con el modelo de alturas (la lista y el detalle incluidos) y ninguna etiqueta pasa del ancho del diálogo
        (``label_px``) con el hallazgo elegido más largo, en español y en inglés; ningún texto es una clave interna ni queda sin traducir."""
        translations = self.i18n.catalog_translations() if hasattr(self.i18n, "catalog_translations") else None
        width = self.labels.dialog_width(self.res_plan.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for source, code in (("phases", "phs_01"), ("advances", PLAN_CODE)):
                self.invoke(source=source, code=code)
                for index in range(len(self.rows())):
                    self.plan_findings.view().finding_index = index
                    for scale in dh.SCALES:
                        with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                            layout = self.drawn()
                        height = dh.height(layout) + 5 * dh.LABEL_PX  # la lista de cinco filas
                        self.assertEqual(dh.misfits(height, self.res_plan.DIALOG_WIDTH), [], f"{language} {source} {index}: {height}")
                        for item in layout.items:
                            if item.kind == "label" and item.text:
                                self.assertLessEqual(self.labels.label_px(item.text, icon=item.icon != "NONE", scale=scale), width, f"{language} {scale} {item.text}")
                    for item in layout.items:
                        if item.kind == "label" and item.text:
                            self.assertEqual(us.violations(item.text, translations if language == "es" else None, language=language), [], item.text)
        self.i18n.set_language("es")

    def test_r_the_properties_and_the_texts_are_translated_and_hidden_ones_have_no_label(self) -> None:
        """UI-34, UI-37: las propiedades de la orden son de texto (las coordenadas nunca son ``FloatProperty``) y ocultas, sin rótulo; la descripción de la orden sale del catálogo y se traduce."""
        cls = self.cls_of()
        found = {prop.identifier: prop for prop in bpy.ops.geoblender.res_show_plan_findings.get_rna_type().properties if prop.identifier != "rna_type"}
        self.assertEqual(set(found), {"source", "code", "version", "subject", "kind", "in_dialog"})
        for prop in found.values():
            self.assertNotEqual(prop.type, "FLOAT", prop.identifier)
            self.assertTrue(prop.is_hidden, prop.identifier)
        command = self.commands.catalog().commands[SHOW]
        self.assertEqual(cls.description(bpy.context, SimpleNamespace()), command.description, "Blender traduce la descripción: es el msgid en inglés del catálogo")
        self.assertIn("hallazgos", self.commands.text(command.description).lower())

    def test_s_the_window_opened_from_another_window_goes_against_the_right_edge_and_the_cursor_comes_back(self) -> None:
        """H3-2, UI-01: abierta desde el resumen de un cálculo o desde el panel del plan, la ventana de hallazgos **no tapa la que ya estaba**: Blender centra el diálogo en el cursor, así que se pone el
        cursor para que se abra **contra el borde derecho** de la ventana de Blender (entera dentro de ella a 1,0, 1,25 y 1,5556) y se devuelve a donde estaba al abrirse; abierta desde la ficha de una
        fase o desde un guion (sin evento), no se mueve nada."""
        self.addCleanup(self.res_plan.discard_calculation)
        self.addCleanup(self.plan_findings.clear)
        for scale in (1.0, 1.25, 1.5556):
            x, y = self.plan_findings.side_position((1920, 1001), self.res_plan.DIALOG_WIDTH, scale)
            half = self.res_plan.DIALOG_WIDTH * scale / 2
            with self.subTest(escala=scale):
                self.assertLessEqual(x + half, 1920 - self.plan_findings.SIDE_MARGIN_PX * scale + 1, "entera dentro de la ventana, contra el borde derecho")
                self.assertGreaterEqual(x - half, 0)
                self.assertEqual(y, 500)
        self.assertEqual(self.plan_findings.side_position((300, 200), 520, 1.0)[0], 260, "una ventana más estrecha que el diálogo: lo que se pueda (el centro)")
        event = SimpleNamespace(mouse_x=300, mouse_y=700)
        for source, moved in (("held", True), ("advances", True), ("phases", False)):
            warp = mock.Mock()
            dialog = mock.Mock(return_value={"RUNNING_MODAL"})
            shown = SimpleNamespace(width=1920, height=1001, cursor_warp=warp)
            context = SimpleNamespace(window=shown, window_manager=SimpleNamespace(invoke_props_dialog=dialog))
            if source == "held":
                self.held("rules")
            operator = self.fake(source=source, code=PLAN_CODE if source == "advances" else "phs_01")
            with self.subTest(origen=source), mock.patch.object(self.res_findings.compat, "ui_scale", return_value=1.25):
                self.assertEqual(self.cls_of().invoke(operator, context, event), {"RUNNING_MODAL"})
                if moved:
                    self.assertEqual([call.args for call in warp.call_args_list], [self.plan_findings.side_position((1920, 1001), self.res_plan.DIALOG_WIDTH, 1.25), (300, 700)])
                else:
                    warp.assert_not_called()
                dialog.assert_called_once()
        without = mock.Mock()
        context = SimpleNamespace(window=SimpleNamespace(width=1920, height=1001, cursor_warp=without), window_manager=SimpleNamespace(invoke_props_dialog=mock.Mock(return_value={"RUNNING_MODAL"})))
        self.held("rules")
        self.assertEqual(self.cls_of().invoke(self.fake(source="held"), context, None), {"RUNNING_MODAL"})
        without.assert_not_called()

    # --- z: registro simétrico ---------------------------------------------------------------------------------------

    def test_z_deactivating_geoblender_closes_the_window_and_removes_the_order_and_activating_it_registers_it_again(self) -> None:
        """Principio 8, UI-17: desactivar Geoblender con la ventana abierta suelta lo leído, quita la orden y las propiedades y deja la huella de Blender como estaba; activarlo otra vez lo registra todo."""
        self.invoke(source="phases", code="phs_01")
        self.assertIsNotNone(getattr(bpy.types, "GEOBLENDER_OT_res_show_plan_findings", None))
        blender_ext.release()
        self.assertIsNone(getattr(bpy.types, "GEOBLENDER_OT_res_show_plan_findings", None))
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])
        blender_ext.enable()
        self.assertIsNotNone(getattr(bpy.types, "GEOBLENDER_OT_res_show_plan_findings", None))
        self.assertFalse(self.commands.is_provisional(self.cls_of()))


if __name__ == "__main__":
    unittest.main()
