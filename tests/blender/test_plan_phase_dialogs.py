# SPDX-License-Identifier: GPL-3.0-or-later
"""Los diálogos «Definir fases…», «Comprobar fases…» y «Reparar fases…» (spec 022, T40; HU-022-1; RF-022-01 a RF-022-05, RF-022-28, RF-022-29; plan 022 §5.3.3 y §5.5; UI-01, UI-02, UI-03, UI-04,
UI-09, UI-12, UI-16, UI-18, UI-19, UI-28, UI-34; comprobación manual en la T50).

Sobre un proyecto real (``blender -b``) con V01 activa, un recinto de 200 m × 200 m, las cinco marcas de CE-022-01 y la capa dibujada de CE-022-02 (``tests.support.plan_data``):

- (a) las tres órdenes son reales (clase, ``bl_idname``, estado de R-50 entregado) y ya ninguna de R-50 es provisional (T43); (b) invocar abre el diálogo con las listas del proyecto (UI-04) y propone;
- (c) **«Calcular» deja un resumen y nada escrito** (la huella de la carpeta es idéntica; UI-18); (d) **«Crear fases»** escribe la partición, sus reglas con su tipo y consta en la procedencia; Esc a mitad,
  Cancelar y lo rechazado no dejan nada (RF-022-29, UI-16); (e) la vista previa (T38) sigue al diálogo, no escribe y se quita al cancelar, con Esc y al crear;
- (f) **«Comprobar fases…»** da el hueco de 4,5 m², el solape de 2,5 m² y el área desfasada de CE-022-02 sin cambiar la capa; (g) **«Reparar fases…»** da la partición nueva con lo que gana y pierde cada fase;
- (h) las que escriben, desactivadas con su motivo (solo lectura, versión no editable); «Comprobar fases…» no escribe y sigue activa en solo lectura y con la versión no editable (T56, DIFF-022f); (i) cada diálogo cabe en 1920 × 1001 a 1,0, 1,25 y 1,5556 y ninguna etiqueta se corta, en español y en inglés (UI-01, UI-28);
- (j) todos los textos por el catálogo, sin claves internas, los decimales como texto; (z) desactivar Geoblender con el cálculo y la vista previa abiertos lo quita todo.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy
import numpy as np

from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support import plan_data as pdata
from tests.support import step_modals
from tests.support import ui_strings as us
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import FakeLayout, draw, operator_self
from tests.support.trees import remove_tree

REASON = "Prueba de los diálogos de las fases"
WEST, SOUTH, SIZE_M = 700_000.0, 4_400_000.0, 400.0
SHIFT = (100.0, 100.0)
LAYERS_TYPE = "gis.test_plan_phase_dialogs"
ENCLOSURE, MARKS, DRAWN = "gis_fea_recinto", "gis_fea_marcas", "gis_fea_dibujada"
DEFINE, CHECK, REPAIR = "geoblender.res_define_phases", "geoblender.res_check_phases", "geoblender.res_repair_phases"
THREE = (DEFINE, CHECK, REPAIR)
OTHERS = ("geoblender.res_compute_advances", "geoblender.res_export_plan_csv")  # «Plan de avances…» (T42) y estas dos (T43) ya son reales
ESCAPE = SimpleNamespace(type="ESC", value="PRESS")
COLUMNS = (("nombre", "TEXT"), ("orden", "INTEGER"), ("papel", "TEXT"), ("cuenta", "INTEGER"), ("resto", "INTEGER"))
RULES = {"dilation": "10", "extension": "10", "min_width": "5", "min_area": "100", "simplify": "2"}
FIELDS = {"name_field": "nombre", "order_field": "orden", "role_field": "papel", "counts_field": "cuenta", "rest_field": "resto"}
DECIMALS = ("dilation", "extension", "min_width", "min_area", "simplify", "step")
HIDDEN = ("confirm", "in_steps", "preview", "show_advanced")
SCALES = dh.SCALES


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _absolute(local: np.ndarray) -> np.ndarray:
    return np.asarray(local, dtype=np.float64) + (WEST + SHIFT[0], SOUTH + SHIFT[1])


def _closed(ring: np.ndarray) -> np.ndarray:
    return np.vstack([ring, ring[:1]])


def _polygon(local: np.ndarray) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((_closed(_absolute(local)),),)


class PhaseDialogsTest(unittest.TestCase):
    """La extensión habilitada una vez y un proyecto con V01 activa, V02 superada y las tres capas."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t40-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("commands", "bl.ui.commands"), ("res_plan", "bl.ops.res_plan"), ("res_ops", "bl.ops"),
                             ("i18n", "core.i18n"), ("operations", "core.provenance.operations"), ("plan", "bl.draw.plan"), ("gis_vector", "gis.vector"), ("datasets", "core.datasets"),
                             ("builtin", "core.content.builtin"), ("contract", "core.provenance.contract"), ("labels", "bl.ui.labels"), ("plan_panels", "bl.ui.plan_panels"),
                             ("phases_store", "reserves.phases_store"), ("phases_layer", "reserves.phases_layer"), ("scene_versions", "bl.scene.versions"), ("switcher", "bl.ui.switcher")):
            setattr(cls, name, _module(name=module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(WEST, SOUTH, WEST + SIZE_M, SOUTH + SIZE_M), grid_step_m=2.0))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        store = _module("core.versions.store")
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = store.create_version(conn, cls.project, feature="fases", title="Fases", reason=REASON)
            cls.v02, _revision = store.create_version(conn, cls.project, feature="traida", title="Traída", reason=REASON)
        cls.project.refresh_header()
        cls.contract.register_operation(cls.contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(cls.contract.unregister_operation, LAYERS_TYPE)
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        cls.enclosure_ring = pdata.enclosure_200()
        cls.write_layer(ENCLOSURE, ((_polygon(cls.enclosure_ring)),), (("nombre", "TEXT"),), (("Recinto",),))
        marks = [(mark.name, mark.order, mark.role, int(mark.counts), int(mark.rest), mark.parts[0]) for mark in pdata.marks_five() if mark.kind == "polygon"]
        marks.append(("Resto", 5, "restauración", 1, 1, pdata.rect_ring(90.0, 90.0, 110.0, 110.0)))
        cls.write_layer(MARKS, tuple(_polygon(item[5]) for item in marks), COLUMNS, tuple(item[:5] for item in marks))
        drawn = pdata.drawn_layer()
        cls.write_layer(DRAWN, tuple(_polygon(phase.ring) for phase in drawn.phases), (*COLUMNS[:1], ("nota", "DOUBLE")), tuple((phase.name, phase.area_field_m2) for phase in drawn.phases))
        cls.set_active(cls.v01)

    @staticmethod
    def set_active(version: Any) -> None:
        assert bpy.ops.geoblender.core_set_active_version(version_uid="" if version is None else version.uid) == {"FINISHED"}

    @classmethod
    def write_layer(cls, name: str, entities: tuple[Any, ...], columns: tuple[tuple[str, str], ...], rows: tuple[tuple[Any, ...], ...]) -> None:
        """Una capa de entidades del proyecto (``gis_fea_…``) de polígonos, como la deja la 006."""
        srs = int(cls.project.record.crs_epsg)
        found_columns = tuple(cls.gis_vector.FieldColumn(field, field.lower(), sql_type) for field, sql_type in columns)
        values = {column.column: tuple(row[index] for row in rows) for index, column in enumerate(found_columns)}
        found = cls.gis_vector.FeatureLayer("polygon", tuple(range(1, len(entities) + 1)), tuple(entities), found_columns, values)
        gis_store = _module("gis.store")
        feature_rows = gis_store.feature_rows(found, srs)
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

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.res_plan.forget_typed()  # lo tecleado en otra prueba no se recuerda en esta (T62, M-3)
        self.addCleanup(self.clean)

    def clean(self) -> None:
        self.res_plan.forget_typed()
        self.res_plan.discard_calculation()
        if self.plan.enabled():
            self.plan.disable()

    # --- Ayudas --------------------------------------------------------------------------------

    def cls_of(self, idname: str) -> Any:
        return self.commands.registered_class(idname)

    def digest(self) -> str:
        """La huella de **toda** la carpeta del proyecto: idéntica antes y después de lo que no escribe nada."""
        import hashlib

        digest = hashlib.sha256()
        for path in sorted(item for item in (self.folder / "proyectos").rglob("*") if item.is_file()):
            digest.update(path.relative_to(self.folder).as_posix().encode("utf-8"))
            digest.update(path.read_bytes())
        return digest.hexdigest()

    def counts(self) -> tuple[int, ...]:
        with self.project.read() as conn:
            return tuple(int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in ("gb_operation", "gb_parameter", "gb_figure", "gb_dataset"))

    def table_digest(self, table: str) -> str:
        import hashlib

        digest = hashlib.sha256()
        with self.project.read() as conn:
            for row in conn.execute(f'SELECT * FROM "{table}" ORDER BY fid'):
                digest.update(repr(tuple(bytes(item) if isinstance(item, (bytes, memoryview)) else item for item in row)).encode("utf-8"))
        return digest.hexdigest()

    def form(self, **values: Any) -> dict[str, Any]:
        return {"name": "Fases de la prueba", "layer": MARKS, **FIELDS, "enclosure": ENCLOSURE, **RULES, "in_steps": False, **values}

    def check_form(self, **values: Any) -> dict[str, Any]:
        return {"layer": DRAWN, "name_field": "nombre", "area_field": "nota", "enclosure": ENCLOSURE, "in_steps": False, **values}

    def repair_form(self, **values: Any) -> dict[str, Any]:
        return {"name": "Reparadas", "layer": DRAWN, "name_field": "nombre", "enclosure": ENCLOSURE, "dilation": "10", "extension": "10", "min_width": "5", "min_area": "100", "in_steps": False,
                **values}

    def calculate(self, idname: str, form: dict[str, Any]) -> Any:
        found = getattr(bpy.ops.geoblender, idname.split(".")[1])("EXEC_DEFAULT", **form)
        self.assertEqual(found, {"FINISHED"})
        held = self.res_plan.calculation()
        self.assertIsNotNone(held)
        return held

    def create(self, idname: str, **values: Any) -> set[str]:
        return getattr(bpy.ops.geoblender, idname.split(".")[1])("EXEC_DEFAULT", confirm=True, in_steps=False, **values)

    def fake(self, idname: str, **values: Any) -> Any:
        """El operador de mentira con las propiedades del diálogo en su valor por defecto y lo que se dé."""
        cls = self.cls_of(idname)
        shown = {"name": "Fases", "layer": MARKS, "name_field": "nombre", "order_field": "—", "role_field": "—", "counts_field": "—", "rest_field": "—", "area_field": "—", "enclosure": "LIMITS",
                 "dilation": "", "extension": "", "min_width": "", "min_area": "", "simplify": "", "step": "", "confirm": False, "in_steps": False, "preview": False, "show_advanced": False}
        properties = values.pop("properties", SimpleNamespace(is_property_set=lambda name: False))
        report = values.pop("report", lambda kind, text: None)
        return operator_self(cls, report=report, properties=properties, **{**shown, **values})

    def running(self, idname: str) -> Any:
        cls = self.cls_of(idname)
        found = [op for op in bpy.context.window.modal_operators if isinstance(op, cls) and getattr(op, "_steps", None) is not None]
        self.assertEqual(len(found), 1, f"{idname} no está en marcha")
        return found[0]

    # --- a: las órdenes --------------------------------------------------------------------------

    def test_a_the_three_orders_are_real_and_none_of_the_other_five_is_provisional_any_more(self) -> None:
        """RF-022-28, UI-13: «Definir fases…», «Comprobar fases…» y «Reparar fases…» son clases reales (no provisionales) de ``bl.ops.res_plan`` con su ``bl_idname`` y la entrada R-50 está
        entregada; las otras cinco (T41 a T43) también son reales y ninguna es ya provisional; las tres se pueden lanzar con V01 activa y el proyecto en escritura."""
        cat = self.commands.catalog()
        self.assertTrue(cat.entries["R-50"].delivered)
        for idname in THREE:
            with self.subTest(orden=idname):
                cls = self.cls_of(idname)
                self.assertFalse(self.commands.is_provisional(cls))
                self.assertIn(cls, self.res_plan.classes)
                self.assertEqual(cls.bl_idname, idname)
                self.assertTrue(self.commands.is_available(idname))
                self.assertEqual(self.commands.not_applicable(bpy.context, cat.commands[idname]), "")
                self.assertTrue(cls.poll(bpy.context))
        for idname in OTHERS:
            with self.subTest(real=idname):
                self.assertFalse(self.commands.is_provisional(self.cls_of(idname)))
        self.assertEqual(len(self.res_plan.classes), 5, "las tres de las fases (T40) y las de los vértices y la cubicación por fase (T41)")

    # --- b: el diálogo --------------------------------------------------------------------------

    def test_b_invoking_opens_the_dialog_with_the_layers_of_the_project_and_proposes(self) -> None:
        """RF-022-01, UI-03, UI-04: invocar abre el diálogo (título de la orden, «Calcular») con **las capas del proyecto en listas** y su nombre (no su clave), los campos de la capa elegida
        y una propuesta (el nombre «Fases 1», la primera capa, el campo «nombre»); los campos opcionales sin elegir; el recinto, el perímetro ∩ el límite por defecto; el de comprobar y reparar
        ofrecen solo capas de polígonos; lo que dio quien la lanza no cambia."""
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        cls = self.cls_of(DEFINE)
        proposal = self.fake(DEFINE, name="", layer="", name_field="—", enclosure="")
        self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"})
        self.assertEqual(dialog.call_args.kwargs["title"], "Definir fases…")
        self.assertEqual(dialog.call_args.kwargs["confirm_text"], "Calcular")
        self.assertEqual(dialog.call_args.kwargs["width"], self.res_plan.DIALOG_WIDTH)
        self.assertTrue(proposal.in_steps)
        self.assertEqual((proposal.name, proposal.layer, proposal.name_field), ("Fases 1", DRAWN, "nombre"), "la primera capa por orden y su campo «nombre»")
        self.assertEqual(proposal.enclosure, self.res_plan.LIMITS, "sin recinto elegido, el perímetro ∩ el límite")
        plan = self.res_plan
        items = {identifier: label for identifier, label, _about in plan.layer_items(proposal, None)}
        self.assertEqual(items, {DRAWN: "dibujada", ENCLOSURE: "recinto", MARKS: "marcas"}, "las capas con su nombre, sin el prefijo de su familia")
        fields = {identifier for identifier, _label, _about in plan._fields_of("name_field")(self.fake(DEFINE, layer=MARKS), None)}
        self.assertEqual(fields, {"—", "nombre", "papel"}, "el campo del nombre: los de texto de la capa")
        enclosures = [identifier for identifier, _label, _about in plan.enclosure_items(proposal, None)]
        self.assertEqual(enclosures[0], self.res_plan.LIMITS)
        self.assertEqual(set(enclosures[1:]), {DRAWN, ENCLOSURE, MARKS})
        given = self.fake(DEFINE, name="Mías", layer=MARKS, properties=SimpleNamespace(is_property_set=lambda name: name in ("name", "layer")))
        cls.invoke(given, context, None)
        self.assertEqual((given.name, given.layer), ("Mías", MARKS), "lo dado no cambia")
        for idname in (CHECK, REPAIR):
            with self.subTest(orden=idname):
                other = self.cls_of(idname)
                self.assertTrue(other.POLYGONS_ONLY)
                listed = {identifier for identifier, _label, _about in plan.layer_items(self.fake(idname), None)}
                self.assertEqual(listed, {DRAWN, ENCLOSURE, MARKS})

    def test_b2_invoking_without_a_project_version_or_with_a_refusal_says_why_and_opens_nothing(self) -> None:
        """RF-022-28, UI-13, UI-09: con la versión activa superada, «Definir fases…» no abre el diálogo: lo dice (con la versión y qué hacer); sin versión activa, abre la ventana que pide
        una (RF-009-05); en ningún caso escribe."""
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        said: list[str] = []
        cls = self.cls_of(DEFINE)
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE gb_version SET status = 'VIGENTE' WHERE uid = ?", (self.v02.uid,))
            conn.execute("UPDATE gb_version SET status = 'SUPERADO', reason_closed = ? WHERE uid = ?", (REASON, self.v02.uid))
        before = self.digest()
        self.set_active(self.v02)
        self.addCleanup(self.set_active, self.v01)
        refused = self.fake(DEFINE, report=lambda kind, text: said.append(text))
        self.assertEqual(cls.invoke(refused, context, None), {"CANCELLED"})
        self.assertEqual(said, ["V02 está en estado SUPERADO: cree una versión nueva a partir de ella"])
        dialog.assert_not_called()
        self.set_active(self.v01)
        self.assertEqual(self.digest(), before, "rechazar no escribe nada")

    # --- c: calcular ----------------------------------------------------------------------------

    def test_c_calculating_leaves_a_summary_and_writes_nothing(self) -> None:
        """RF-022-01, RF-022-02, UI-03, UI-12, UI-18: «Calcular» deja el cálculo abierto con su resumen (el número de fases, el área del recinto y la suma, y cada fase con su área, su perímetro
        y sus vértices, en el formato único de cada magnitud) y **no escribe nada**: la huella de toda la carpeta del proyecto, y los recuentos de operaciones, parámetros, cifras y datos, son
        los de antes; las reglas tecleadas, con su tipo, quedan en el cálculo (HIPÓTESIS) y no en el proyecto."""
        before, counts = self.digest(), self.counts()
        held = self.calculate(DEFINE, self.form())
        self.assertEqual((self.digest(), self.counts()), (before, counts))
        calculation = held.calculation
        self.assertTrue(calculation.creatable)
        self.assertEqual(len(calculation.phases), 5)
        self.assertLessEqual(abs(calculation.area_m2 - 40000.0) / 40000.0, 1e-9)
        for name in ("dilation_m", "extension_m", "min_width_m", "min_area_m2", "simplify_m"):
            found = calculation.prepared.values[f"res.phases.{held.code}.{name}"]
            self.assertEqual((found.kind, found.origin), ("HIPÓTESIS", "dialog"), name)
        title, lines = self.plan_panels.shown()
        texts = [line.text for line in lines]
        self.assertEqual(title, "Fases «Fases de la prueba» en V01")
        self.assertEqual(texts[0], "5 fases en un recinto de 40 000,00 m²: suman 40 000,00 m²", "el formato único de la magnitud: coma decimal y miles con espacio fino")
        self.assertEqual(len([text for text in texts if text.startswith("«")]), self.plan_panels.MAX_PHASE_LINES)
        self.assertTrue(texts[-1].startswith("Todavía no se ha escrito nada: «Crear fases» escribe 5 fases y sus vértices en V01"), texts[-1])
        self.assertTrue(any(" m²) · perímetro " in text or "ha) · perímetro " in text for text in texts))
        for text in texts:
            self.assertEqual(us.violations(text), [], text)

    def test_c1_the_cost_is_said_before_calculating(self) -> None:
        """RF-022-29, UI-24, UI-10: antes de calcular, la orden dice **el coste** (la malla en que se reparte y cuánto tarda, en s): el recinto de 200 m × 200 m con celdas de 2 m son 10.000
        celdas, «menos de 1 s»; con una malla mayor, los segundos, con coma decimal; solo las reglas de la malla lo tienen (reparar y comprobar son vectoriales); y el texto sale por el catálogo."""
        held = self.calculate(DEFINE, self.form())
        prepared = held.calculation.prepared
        self.assertEqual(self.res_plan.cost_text(prepared), "Calculando sobre una malla de 10 000 celdas: menos de 1 s")
        with mock.patch.object(self.res_plan, "SECONDS_PER_CELL", 1.0e-3):
            self.assertEqual(self.res_plan.cost_text(prepared), "Calculando sobre una malla de 10 000 celdas: unos 10,0 s")
        self.i18n.set_language("en")
        self.assertEqual(self.res_plan.cost_text(prepared), "Calculating on a mesh of 10,000 cells: less than 1 s")
        repaired = self.calculate(REPAIR, self.repair_form()).calculation.prepared
        self.assertIsNone(self.res_plan.cost_text(repaired), "reparar es vectorial: sin malla, sin coste de malla")

    def test_c2_calculating_again_replaces_the_open_calculation_and_a_rejection_writes_nothing(self) -> None:
        """RF-022-01, RF-022-02, UI-09, UI-18: calcular otra vez cambia el cálculo abierto (no se acumulan); lo rechazado —una regla sin escribir, el nombre sin escribir, una capa sin campo— lo
        dice con el campo (con el nombre del diálogo, no la clave del parámetro) y no deja cálculo abierto ni nada escrito."""
        self.calculate(DEFINE, self.form(name="Una"))
        second = self.calculate(DEFINE, self.form(name="Dos"))
        self.assertEqual(second.name, "Dos")
        before, counts = self.digest(), self.counts()
        for changes, texts in (({"dilation": ""}, ("Dilatación de las marcas (m)", "no tiene valor", "Reglas")), ({"name": " "}, ("Escriba el nombre de las fases",)),
                               ({"name_field": "—"}, ("Elija el campo del nombre",)), ({"extension": "-3"}, ("Extensión hasta el límite (m)", "-3")),
                               ({"min_area": "mucho"}, ("«mucho» no es un número", "Área mínima (m²)"))):
            with self.subTest(cambios=changes):
                self.res_plan.discard_calculation()
                with self.assertRaises(RuntimeError) as caught:
                    bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", **self.form(**changes))
                for text in texts:
                    self.assertIn(text, str(caught.exception))
                self.assertNotIn("res.phases", str(caught.exception), "ninguna clave interna")
                self.assertIsNone(self.res_plan.calculation())
                self.assertEqual((self.digest(), self.counts()), (before, counts))

    # --- d: crear -------------------------------------------------------------------------------

    def test_d_creating_writes_the_partition_with_its_rules_and_closes_the_calculation(self) -> None:
        """RF-022-01, RF-022-02, RF-022-25, UI-18, UI-19: «Crear fases» escribe en **una** operación ``res.phases`` de V01 las tres capas, las cifras y las reglas tecleadas como filas de la
        versión con su tipo (HIPÓTESIS); consta en la procedencia y en el diario de Ctrl+Z; el cálculo se cierra (otro «Crear» dice que no hay cálculo abierto); la capa de marcas no cambia."""
        marks_before = self.table_digest(MARKS)
        held = self.calculate(DEFINE, self.form(name="Fases creadas"))
        code = held.code
        counts = self.counts()
        self.assertEqual(self.create(DEFINE), {"FINISHED"})
        operations, parameters, figures, datasets = self.counts()
        self.assertEqual(operations, counts[0] + 1)
        self.assertGreaterEqual(datasets, counts[3] + 2)
        with self.project.read() as conn:
            op = conn.execute("SELECT op_type, status FROM gb_operation ORDER BY rowid DESC LIMIT 1").fetchone()
            rules = {key: (float(value), kind) for key, value, kind in conn.execute("SELECT key, value, kind FROM gb_parameter WHERE scope = 'version' AND scope_uid = ? AND key LIKE ?",
                                                                                      (self.v01.uid, f"res.phases.{code}.%"))}
            names = {name for (name,) in conn.execute("SELECT name FROM gb_dataset WHERE name LIKE ?", (f"res_ph%_{code}%",))}
        self.assertEqual(tuple(op), ("res.phases", "done"))
        self.assertEqual(rules[f"res.phases.{code}.dilation_m"], (10.0, "HIPÓTESIS"))
        self.assertEqual(rules[f"res.phases.{code}.simplify_m"], (2.0, "HIPÓTESIS"))
        self.assertGreaterEqual(figures, 10)
        self.assertIn(f"res_phs_{code}", names)
        self.assertEqual(self.table_digest(MARKS), marks_before, "la capa de marcas no se modifica")
        self.assertIsNone(self.res_plan.calculation())
        self.assertEqual(self.plan_panels.shown(), ("", ()), "el resumen se vacía al crear")
        with self.assertRaises(RuntimeError) as caught:
            self.create(DEFINE)
        self.assertIn("No hay un cálculo abierto: calcule antes", str(caught.exception))

    def test_d3_creating_says_where_to_load_the_phases(self) -> None:
        """RF-022-30, UI-09, UI-13, UI-18, UI-23 (H3-5): tras «Crear fases» la vista queda como estaba (las fases se escriben, no se cargan) y el informe lo dice, **una vez**, con el camino de «Cargar en la
        vista…» que da el catálogo, en los dos idiomas y sin claves internas; no carga nada por su cuenta."""
        for language, wanted in (("es", "Cargar en la vista…"), ("en", "Load into the view…")):
            self.i18n.set_language(language)
            log: list[str] = []
            fake = self.fake(DEFINE, report=lambda kind, text: log.append(text))
            created = SimpleNamespace(name="Fases creadas", calculation=SimpleNamespace(phases=(1, 2, 3), area_m2=40_000.0))
            before = len(bpy.data.objects)
            self.cls_of(DEFINE)._registered(fake, created)
            hints = [text for text in log if wanted in text]
            with self.subTest(language=language):
                self.assertEqual(len(hints), 1, log)
                self.assertIn(self.res_plan._where("geoblender.core_load_into_view"), hints[0])
                self.assertEqual(us.violations(hints[0]), [], hints[0])
                self.assertEqual(len(bpy.data.objects), before, "no carga nada por su cuenta")
        self.i18n.set_language("es")

    def test_d2_a_partition_that_cannot_be_created_says_why_and_writes_nothing(self) -> None:
        """RF-022-03, UI-09, UI-19: con una astilla o lo no asignado (sin fase «resto» y con una dilatación corta) la partición no es creable: «Calcular» lo dice con sus hallazgos y su lugar,
        el botón de crear dice por qué no (verbo y objeto) y pulsarlo no escribe nada."""
        before, counts = self.digest(), self.counts()
        held = self.calculate(DEFINE, self.form(name="Sin resto", rest_field="—", dilation="1", extension="0"))
        self.assertFalse(held.calculation.creatable)
        self.assertTrue(any(finding.blocking for finding in held.calculation.findings))
        texts = [line.text for line in self.plan_panels.shown()[1]]
        self.assertTrue(any(line.startswith("No se puede crear la partición: ") for line in texts), texts)
        self.assertTrue(any(" en torno a " in line for line in texts), "con su lugar")
        self.assertEqual(self.res_plan.confirm_text(held), "No se puede crear: " + str(sum(1 for item in held.calculation.findings if item.blocking)) + " hallazgos")
        with self.assertRaises(RuntimeError) as caught:
            self.create(DEFINE)
        self.assertIn("No se puede crear la partición", str(caught.exception))
        self.assertEqual((self.digest(), self.counts()), (before, counts))

    # --- e: Esc, cancelar, la vista previa ---------------------------------------------------------

    def test_e_esc_midway_and_cancelling_leave_everything_as_it_was(self) -> None:
        """RF-022-29, UI-10, UI-16, UI-11: Esc **a mitad del cálculo**, Esc **a mitad de crear**, Cancelar la ventana de crear y cerrar el proyecto no dejan nada (huella idéntica y recuentos),
        sin cálculo abierto, sin resumen y sin vista previa; el progreso sale en la barra de estado con «Esc: cancelar» y Esc dice que no queda nada a medias."""
        before, counts = self.digest(), self.counts()
        with mock.patch.object(self.res_plan, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", **self.form(name="Esc", in_steps=True)), {"RUNNING_MODAL"})
        modal = self.running(DEFINE)
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        for _ in range(3):
            self.assertEqual(modal.modal(bpy.context, step_modals.TIMER), {"RUNNING_MODAL"})
        self.assertRegex(modal._status_text(self.res_plan.Progress("phases_assign", 40, 100, "")), r"^Calculando las fases… 40 % · Esc: cancelar$")
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertIn("Cálculo cancelado: no queda nada a medias", modal.report_log)
        self.assertIsNone(modal._steps)
        self.assertIsNone(self.res_plan.calculation())
        self.assertFalse(self.plan.enabled())
        self.assertEqual((self.digest(), self.counts()), (before, counts))

        self.calculate(DEFINE, self.form(name="Cancelada"))
        self.cls_of(DEFINE).cancel(operator_self(self.cls_of(DEFINE), confirm=True, in_steps=False), bpy.context)
        self.assertIsNone(self.res_plan.calculation())
        self.assertEqual(self.plan_panels.shown(), ("", ()))
        self.assertEqual((self.digest(), self.counts()), (before, counts))

        self.calculate(DEFINE, self.form(name="Esc al crear"))
        with mock.patch.object(self.res_plan, "_ask_confirmation"):
            self.assertEqual(bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", confirm=True, in_steps=True), {"RUNNING_MODAL"})
        modal = self.running(DEFINE)
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        for _ in range(2):
            self.assertEqual(modal.modal(bpy.context, step_modals.TIMER), {"RUNNING_MODAL"})
        self.assertRegex(modal._status_text(self.res_plan.Progress("phases_create", 3, 6, "")), r"^Guardando las fases… 50 % · Esc: cancelar$")
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        self.assertTrue(any("no se han creado" in text for text in modal.report_log), modal.report_log)
        self.assertIsNone(self.res_plan.calculation())
        self.assertEqual((self.digest(), self.counts()), (before, counts))

    def test_e2_the_preview_follows_the_dialog_writes_nothing_and_goes_away(self) -> None:
        """RF-022-19, UI-12, UI-11, UI-16, UI-18: «Vista previa» (la misma orden con ``preview``) activa la de **las fases** (T38: el recinto y las marcas) sin calcular ni escribir; se puede ver
        **antes de dar las reglas**; tras calcular le da lo calculado; se quita al cancelar, con Esc y al crear; un diálogo a medias no la activa."""
        before, counts = self.digest(), self.counts()
        self.assertEqual(bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", preview=True, **self.form(dilation="", extension="", min_width="", min_area="", simplify="")), {"FINISHED"})
        self.assertTrue(self.plan.enabled())
        asked = self.plan.ask()
        self.assertEqual((asked.kind, len(asked.phases.job.marks), asked.calculation), ("phases", 5, None))
        self.assertEqual((self.digest(), self.counts()), (before, counts))
        self.calculate(DEFINE, self.form())
        self.assertIsNotNone(self.plan.ask().calculation, "tras calcular, la vista previa lleva lo calculado")
        self.cls_of(DEFINE).cancel(operator_self(self.cls_of(DEFINE), confirm=True, in_steps=False), bpy.context)
        self.assertFalse(self.plan.enabled(), "cancelar la ventana de crear la quita")
        with self.assertRaises(RuntimeError):
            bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", preview=True, **self.form(name=" "))
        self.assertFalse(self.plan.enabled(), "un diálogo a medias no la activa")
        self.assertEqual(bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", preview=True, **self.form()), {"FINISHED"})
        self.calculate(DEFINE, self.form())
        self.assertEqual(self.create(DEFINE), {"FINISHED"})
        self.assertFalse(self.plan.enabled(), "crear la quita: las fases ya existen")
        self.assertEqual(bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", preview=True, **self.form()), {"FINISHED"})
        self.assertIn(self.plan.disable, self.switcher.blender_hooks(), "conmutar a la interfaz de Blender la quita (T38)")
        self.plan.disable()
        self.assertFalse(self.plan.enabled())

    # --- e3 a e5: lo tecleado se recuerda y cancelar limpia la barra de estado (T62; M-3, M-5) ------------------

    def reopened(self, idname: str) -> Any:
        """El diálogo de ``idname`` abierto de nuevo, sin nada dado por quien lo lanza (Blender **no** recuerda los campos: ``SKIP_SAVE``): el operador de mentira con lo que dejó ``invoke``."""
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        fresh = self.fake(idname, name="", layer="", name_field="—", order_field="—", role_field="—", counts_field="—", rest_field="—", area_field="—", enclosure="", dilation="", extension="",
                          min_width="", min_area="", simplify="", step="")
        self.assertEqual(self.cls_of(idname).invoke(fresh, context, None), {"RUNNING_MODAL"})
        return fresh

    def test_e3_a_dialog_reopened_after_a_result_remembers_what_was_typed(self) -> None:
        """RF-022-01, RF-022-02, UI-03, UI-14, UI-16 (M-3): tras un resultado con hallazgos, «Cancel» cierra la ventana de crear y, al volver a abrir «Definir fases…», **la capa de marcas, los cinco
        campos, el recinto, las reglas y el nombre** son los de antes (en el H3 había que rehacer unos 20 pasos); sin guardar nada en el proyecto (huella idéntica). Es de la sesión: una orden
        no recuerda lo de otra, cambiar de proyecto lo olvida y crear la partición **también** (se empieza de la propuesta: otro nombre, sin reglas)."""
        before, counts = self.digest(), self.counts()
        self.calculate(DEFINE, self.form(name="Mis fases"))
        self.cls_of(DEFINE).cancel(operator_self(self.cls_of(DEFINE), confirm=True, in_steps=False), bpy.context)
        self.assertIsNone(self.res_plan.calculation())
        again = self.reopened(DEFINE)
        wanted = {"name": "Mis fases", "layer": MARKS, **FIELDS, "enclosure": ENCLOSURE, **RULES}
        self.assertEqual({prop: getattr(again, prop) for prop in wanted}, wanted)
        self.assertEqual((self.digest(), self.counts()), (before, counts), "recordar no escribe en el proyecto")
        other = self.reopened(REPAIR)
        self.assertNotEqual(other.name, "Mis fases", "una orden no recuerda lo de otra")
        self.assertEqual((other.dilation, other.extension), ("", ""))
        self.res_plan.project_changed(None)
        forgotten = self.reopened(DEFINE)
        self.assertEqual((forgotten.dilation, forgotten.layer), ("", DRAWN), "cambiar de proyecto lo olvida")
        self.assertRegex(forgotten.name, r"^Fases \d+$", "la propuesta, no «Mis fases»")
        self.calculate(DEFINE, self.form(name="Mis fases"))
        self.assertEqual(self.create(DEFINE), {"FINISHED"})
        created = self.reopened(DEFINE)
        self.assertEqual((created.dilation, created.extension, created.min_width, created.min_area), ("", "", "", ""), "crear la partición lo olvida")
        self.assertNotEqual(created.name, "Mis fases")

    def test_e4_what_is_remembered_is_only_used_if_it_is_still_offered_and_never_over_what_the_caller_gave(self) -> None:
        """RF-022-01, UI-04 (M-3): lo recordado se aplica solo si **sigue ofreciéndose** (una capa que ya no está, un campo que ya no tiene la capa: se vuelve a la propuesta) y **nunca** sobre lo que da
        quien lanza la orden (la comprobación pasa a la reparación con su capa y su recinto)."""
        self.calculate(DEFINE, self.form(name="Mis fases"))
        self.cls_of(DEFINE).cancel(operator_self(self.cls_of(DEFINE), confirm=True, in_steps=False), bpy.context)
        self.res_plan._LAST[DEFINE]["layer"] = "gis_fea_borrada"  # noqa: SLF001
        self.res_plan._LAST[DEFINE]["order_field"] = "campo_que_ya_no_esta"  # noqa: SLF001
        stale = self.reopened(DEFINE)
        self.assertEqual(stale.layer, DRAWN, "la capa que ya no está: la propuesta")
        self.assertEqual(stale.order_field, "—", "un campo que la capa no tiene: sin elegir")
        self.assertEqual((stale.name, stale.dilation), ("Mis fases", "10"), "lo que sigue valiendo se mantiene")
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        given = self.fake(DEFINE, name="De quien lanza", layer=MARKS, name_field="nombre", dilation="3", properties=SimpleNamespace(is_property_set=lambda name: name in ("name", "layer", "dilation")))
        self.cls_of(DEFINE).invoke(given, context, None)
        self.assertEqual((given.name, given.layer, given.dilation), ("De quien lanza", MARKS, "3"), "lo dado no cambia")

    def test_e5_cancelling_a_dialog_clears_the_message_its_calculation_left_in_the_status_bar(self) -> None:
        """RF-022-29, UI-11, UI-16 (M-5): el aviso de «Todavía no se ha escrito nada: «Crear fases» escribe…» que deja el cálculo se quedaba en la barra de estado tras «Cancel»; ahora se quita al cancelar
        la ventana de crear y al cancelar el diálogo (con o sin vista previa)."""
        notices = _module("bl.ui.notices")
        self.addCleanup(notices.clear, "project")
        notices.clear("project")
        self.calculate(DEFINE, self.form())
        self.assertIn("Todavía no se ha escrito nada", notices.latest_text(), "el cálculo deja su aviso en la barra de estado")
        self.cls_of(DEFINE).cancel(operator_self(self.cls_of(DEFINE), confirm=True, in_steps=False), bpy.context)
        self.assertEqual(notices.latest_text(), "", "cancelar lo quita")
        notices.post("info", "Mostrando la vista previa de las fases")
        self.cls_of(DEFINE).cancel(operator_self(self.cls_of(DEFINE), confirm=False, in_steps=False), bpy.context)
        self.assertEqual(notices.latest_text(), "", "cancelar el diálogo, también")

    # --- f: comprobar ---------------------------------------------------------------------------

    def test_f_checking_gives_the_hole_the_overlap_and_the_stale_area_without_changing_the_layer(self) -> None:
        """RF-022-04, CE-022-02, UI-09, UI-18: «Comprobar fases…» sobre la capa dibujada da el **hueco de 4,5 m²**, el **solape de 2,5 m²** (a ±0,01 m²), el área desfasada de B y su lugar, en
        el resumen del propio diálogo, **sin escribir** (huella idéntica) ni cambiar la capa (hash de sus filas); no pide versión editable para leer y su ventana de resultado ofrece **«Reparar en una
        partición nueva»**."""
        before, counts, layer = self.digest(), self.counts(), self.table_digest(DRAWN)
        held = self.calculate(CHECK, self.check_form())
        found = {finding.code: finding for finding in held.calculation.findings}
        self.assertEqual(set(found), {"res.phase_gap", "res.phase_overlap", "res.phase_area_stale"})
        self.assertAlmostEqual(found["res.phase_gap"].area_m2, pdata.HOLE_M2, delta=0.01)
        self.assertAlmostEqual(found["res.phase_overlap"].area_m2, pdata.OVERLAP_M2, delta=0.01)
        self.assertIsNotNone(found["res.phase_gap"].place)
        self.assertEqual((self.digest(), self.counts(), self.table_digest(DRAWN)), (before, counts, layer))
        title, lines = self.plan_panels.shown()
        texts = [line.text for line in lines]
        self.assertEqual(texts[0], "3 hallazgos en 4 fases de «dibujada»")
        self.assertTrue(any(text.startswith("Hueco de 4,50 m²") for text in texts), texts)
        self.assertTrue(any(text.startswith("Solape de 2,50 m²") for text in texts), texts)
        self.assertEqual(texts[-1], "No se ha escrito ni cambiado nada: la capa «dibujada» queda como estaba")
        self.assertEqual(self.res_plan.confirm_text(held), "Reparar en una partición nueva")
        self.assertEqual(self.create(CHECK), {"FINISHED"}, "el botón de la ventana de la comprobación no crea nada: pasa a la reparación")
        self.assertIsNone(self.res_plan.calculation())
        self.assertEqual((self.digest(), self.counts(), self.table_digest(DRAWN)), (before, counts, layer))

    def test_f2_a_layer_without_findings_offers_to_close_the_check(self) -> None:
        """RF-022-04, UI-19: con la capa dibujada sin defectos y sin campo de área, la comprobación da 0 hallazgos y el botón de la ventana de resultado cierra la comprobación (no ofrece reparar
        lo que no hay)."""
        clean = pdata.drawn_layer(defects=False)
        self.write_layer("gis_fea_limpia", tuple(_polygon(phase.ring) for phase in clean.phases), COLUMNS[:1], tuple((phase.name,) for phase in clean.phases))
        self.res_plan.refresh_choices(self.project)  # lo que hace ``invoke``: las listas, leídas de nuevo
        held = self.calculate(CHECK, self.check_form(layer="gis_fea_limpia", area_field="—"))
        self.assertEqual(held.calculation.findings, ())
        self.assertEqual(self.res_plan.confirm_text(held), "Cerrar la comprobación")

    # --- g: reparar ----------------------------------------------------------------------------

    def test_g_repairing_gives_the_new_partition_with_what_each_phase_gains_or_loses(self) -> None:
        """RF-022-05, UI-18: «Reparar fases…» calcula la partición nueva de la capa dibujada sin escribir; en el resumen, lo que gana cada fase (A +4,50 m²) y pierde (D −2,50 m²); «Crear
        fases» la escribe (modo ``repair``, una operación nueva) y la capa dibujada no cambia."""
        layer, before, counts = self.table_digest(DRAWN), self.digest(), self.counts()
        held = self.calculate(REPAIR, self.repair_form())
        self.assertEqual((self.digest(), self.counts()), (before, counts))
        gains = {line.name: line.gain_m2 for line in held.calculation.phases}
        self.assertAlmostEqual(gains["A"], pdata.HOLE_M2, delta=0.01)
        self.assertAlmostEqual(gains["D"], -pdata.OVERLAP_M2, delta=0.01)
        texts = [line.text for line in self.plan_panels.shown()[1]]
        self.assertTrue(any(text.startswith("«A» · ") and " gana " in text for text in texts), texts)
        self.assertTrue(any(text.startswith("«D» · ") and " pierde " in text for text in texts), texts)
        self.assertEqual(self.create(REPAIR), {"FINISHED"})
        self.assertEqual(self.counts()[0], counts[0] + 1)
        with self.project.read() as conn:
            settings = conn.execute("SELECT settings FROM gb_operation WHERE op_type = 'res.phases' ORDER BY rowid DESC LIMIT 1").fetchone()[0]
        self.assertIn('"mode":"repair"', settings)
        self.assertEqual(self.table_digest(DRAWN), layer, "la capa de entrada no se modifica")

    def test_g3_a_script_that_repairs_gets_the_label_of_the_rule_and_never_its_key(self) -> None:
        """RF-022-02, RF-022-05, UI-08, UI-09, UI-34 (A-8): «Reparar fases…» lanzada desde un guion (sin diálogo) que se rechaza por una regla que cambió (``res.phase_param_changed``) o que falta
        (``res.phase_param_missing``) dice **el rótulo del campo** del diálogo («Ancho mínimo (m)»), en el idioma de Geoblender, nunca la clave ``res.phases.…`` del parámetro; y no escribe nada."""
        before, counts = self.digest(), self.counts()
        key = "res.phases.phs_001.min_width_m"
        errors = {
            "res.phase_param_changed": self.res_plan.ResError("res.phase_param_changed", obj="Regla «res.phases.phs_001.min_width_m»", field="valor", value=key, was=5.0, now=6.0),
            "res.phase_param_missing": self.res_plan.ResError("res.phase_param_missing", obj="Partición de fases «phs_001»", field="min_width_m", value=key, partition="phs_001"),
        }
        for language, label in (("es", "Ancho mínimo (m)"), ("en", "Minimum width (m)")):
            self.i18n.set_language(language)
            for code, error in errors.items():
                with self.subTest(idioma=language, codigo=code), mock.patch.object(self.phases_store, "calculate_steps", side_effect=error):
                    with self.assertRaises(RuntimeError) as caught:
                        bpy.ops.geoblender.res_repair_phases("EXEC_DEFAULT", **self.repair_form())
                    text = str(caught.exception)
                    self.assertIn(label, text)
                    self.assertNotIn("res.phases", text)
                    self.assertNotIn("phs_001", text)
                    self.assertEqual(us.violations(text), [], text)
        self.assertEqual((self.digest(), self.counts()), (before, counts))

    def test_g2_the_check_hands_over_to_the_repair_with_the_same_layer_and_enclosure(self) -> None:
        """RF-022-05, UI-19: «Reparar en una partición nueva» (el botón de crear de la ventana de la comprobación) abre «Reparar fases…» con la **misma capa, campo y recinto**; no escribe nada."""
        held = self.calculate(CHECK, self.check_form())
        before, counts = self.digest(), self.counts()
        opened: list[tuple[str, dict[str, Any]]] = []
        with mock.patch.object(self.res_plan, "_invoke_later", lambda idname, _window, **values: opened.append((idname, values))):
            self.assertEqual(bpy.ops.geoblender.res_check_phases("EXEC_DEFAULT", confirm=True, in_steps=True), {"FINISHED"})
        self.assertEqual(len(opened), 1)
        idname, values = opened[0]
        self.assertEqual(idname, REPAIR)
        self.assertEqual({key: values[key] for key in ("layer", "name_field", "enclosure")}, {"layer": DRAWN, "name_field": "nombre", "enclosure": ENCLOSURE})
        self.assertIsNone(self.res_plan.calculation(), "el cálculo de la comprobación se suelta")
        self.assertEqual((self.digest(), self.counts()), (before, counts))
        self.assertIsNotNone(held)

    # --- h: el estado ----------------------------------------------------------------------------

    def test_h_a_disabled_order_says_why_in_its_poll_and_its_description(self) -> None:
        """RF-022-28, UI-13, DIFF-022f: con el proyecto en solo lectura, las dos que **escriben** («Definir fases…» y «Reparar fases…») se desactivan con su motivo en el ``poll``
        (``poll_message_set``) y en la descripción emergente; «Comprobar fases…» **no escribe nunca** y sigue activa (como D-29 de la 011); al volver a escritura, se pueden las tres."""
        project = self.project
        for idname in THREE:
            self.assertTrue(self.cls_of(idname).poll(bpy.context))
        with mock.patch.object(project, "_status", project.status):
            project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
            reason = self.session.write_unavailable()
            self.assertTrue(reason.startswith("Proyecto en solo lectura: "))
            for idname in (DEFINE, REPAIR):
                with self.subTest(orden=idname, causa="solo lectura"):
                    cls = self.cls_of(idname)
                    with mock.patch.object(cls, "poll_message_set") as said:
                        self.assertFalse(cls.poll(bpy.context))
                    said.assert_called_once_with(reason)
                    self.assertTrue(cls.description(bpy.context, mock.Mock(spec=[])).endswith(reason))
            with self.subTest(orden=CHECK, causa="solo lectura"):
                cls = self.cls_of(CHECK)
                self.assertEqual(self.res_plan.reason_of(CHECK), "")
                self.assertTrue(cls.poll(bpy.context), "comprobar no escribe: se puede con el proyecto en solo lectura")
                self.assertFalse(cls.description(bpy.context, mock.Mock(spec=[])).endswith(reason))
        for idname in THREE:
            self.assertTrue(self.cls_of(idname).poll(bpy.context), "al volver a escritura, se puede")

    def test_h2_the_check_works_in_read_only_and_from_a_superseded_version_and_writes_nothing(self) -> None:
        """RF-022-04, RF-022-28, UI-13, UI-18, DIFF-022f: con el proyecto en solo lectura o con la versión activa SUPERADO, «Comprobar fases…» calcula y da sus hallazgos (el hueco y el solape) sin
        escribir nada (la huella de la carpeta, los recuentos y la capa, idénticos); como no puede reparar, su botón cierra la comprobación y, al pulsarlo, **no abre «Reparar fases…»**: dice por qué
        (UI-13)."""
        project = self.project
        with self.project.write_transaction() as conn:  # V02 SUPERADO (puede que otra prueba ya la haya superado)
            if conn.execute("SELECT status FROM gb_version WHERE uid = ?", (self.v02.uid,)).fetchone()[0] != "SUPERADO":
                conn.execute("UPDATE gb_version SET status = 'VIGENTE' WHERE uid = ?", (self.v02.uid,))
                conn.execute("UPDATE gb_version SET status = 'SUPERADO', reason_closed = ? WHERE uid = ?", (REASON, self.v02.uid))
        layer = self.table_digest(DRAWN)
        for cause in ("solo lectura", "versión no editable"):
            with self.subTest(causa=cause), mock.patch.object(project, "_status", project.status):
                self.res_plan.discard_calculation()
                if cause == "solo lectura":
                    self.set_active(self.v01)
                    project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
                else:
                    self.set_active(self.v02)
                self.addCleanup(self.set_active, self.v01)
                why = self.res_plan._edit_reason()
                self.assertTrue(why, "las que escriben dicen por qué no")
                self.assertEqual(self.res_plan.reason_of(CHECK), "")
                before, counts = self.digest(), self.counts()
                held = self.calculate(CHECK, self.check_form())
                self.assertEqual((self.digest(), self.counts(), self.table_digest(DRAWN)), (before, counts, layer), "comprobar no escribe nada")
                codes = {item.code for item in held.calculation.findings}
                self.assertTrue({"res.phase_gap", "res.phase_overlap"} <= codes, codes)
                self.assertEqual(self.res_plan.confirm_text(held), "Cerrar la comprobación", "sin poder reparar, no ofrece repararlo")
                said: list[str] = []
                opened: list[str] = []
                context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace())
                with mock.patch.object(self.res_plan, "_invoke_later", lambda idname, _window, **values: opened.append(idname)):
                    done = self.cls_of(CHECK).execute(self.fake(CHECK, confirm=True, in_steps=True, report=lambda kind, text: said.append(text)), context)
                self.assertEqual(done, {"FINISHED"})
                self.assertEqual(opened, [], "no abre «Reparar fases…»: no se puede escribir")
                self.assertIn(why, said, "lo dice, con su causa")
                self.assertIsNone(self.res_plan.calculation(), "el cálculo de la comprobación se suelta")
                self.assertEqual((self.digest(), self.counts(), self.table_digest(DRAWN)), (before, counts, layer))
        self.set_active(self.v01)

    # --- i: el diálogo cabe ---------------------------------------------------------------------

    def drawn(self, idname: str, **values: Any) -> FakeLayout:
        cls = self.cls_of(idname)
        fake = self.fake(idname, **values)
        cls.draw(fake, bpy.context)
        return fake.layout

    def test_i_every_dialog_fits_1920_by_1001_at_three_scales_folded_and_unfolded(self) -> None:
        """RF-022-01, UI-01, UI-02: cada diálogo, dibujado con el modelo de alturas compartido, mide menos de 1001 px a 1,0, 1,25 y 1,5556 **plegado** y **con lo avanzado desplegado**, con
        ≤ 7 campos por cuadro; lo avanzado (el paso de la malla y la simplificación; en comprobar, el área y el ancho mínimos) va plegado por defecto y se enseña si ya tiene valor."""
        width = self.res_plan.DIALOG_WIDTH
        for idname in THREE:
            for advanced in (False, True):
                with self.subTest(orden=idname, avanzado=advanced):
                    shown = self.drawn(idname, show_advanced=advanced)
                    tall = dh.height(shown)
                    self.assertEqual(dh.misfits(tall, width), [], f"{idname}: {tall} px")
                    boxes: dict[int, int] = {}
                    for item in shown.items:
                        if item.kind == "prop" and item.layout is not None:
                            boxes[id(item.layout)] = boxes.get(id(item.layout), 0) + 1
                    self.assertLessEqual(max(boxes.values()), 7)
        folded = self.drawn(DEFINE).texts()
        self.assertNotIn("Simplificación de las fronteras (m)", folded)
        self.assertIn("Simplificación de las fronteras (m)", self.drawn(DEFINE, show_advanced=True).texts())
        self.assertIn("Simplificación de las fronteras (m)", self.drawn(DEFINE, simplify="2").texts(), "no se esconde lo escrito")
        self.assertNotIn("Paso de la malla (m)", folded)

    def test_i2_the_dialog_says_the_type_of_each_rule_once_and_the_enclosure_default(self) -> None:
        """RF-022-02, UI-03, UI-09: las reglas se dicen **con su tipo**, una vez bajo el cuadro (HIPÓTESIS: sin valor por defecto, lo elige usted); el paso de la malla, ADOPTADO «algoritmo»,
        con lo que pasa si se deja vacío; el recinto dice qué es por defecto; todas las reglas están en m o m²."""
        texts = self.drawn(DEFINE, show_advanced=True).texts()
        self.assertEqual([text for text in texts if text.startswith("HIPÓTESIS: ")], ["HIPÓTESIS: sin valor por defecto, lo elige usted"])
        self.assertTrue(any(text.startswith("ADOPTADO") and "rejilla" in text for text in texts), texts)
        for heading in ("Dilatación de las marcas (m)", "Extensión hasta el límite (m)", "Ancho mínimo (m)", "Área mínima (m²)", "Reglas"):
            self.assertIn(heading, texts)

    def test_i3_no_label_is_cut_at_any_scale_in_spanish_or_english(self) -> None:
        """UI-28, UI-34: ninguna etiqueta de ningún diálogo ni de su ventana de resultado se corta (``label_px`` ≤ ancho del diálogo) a 1,0, 1,25 y 1,5556, en español y en inglés; cada texto pasa por el
        catálogo (en español no sale ningún ``msgid`` en inglés) y ninguno es una clave interna (UI-08)."""
        width = self.labels.dialog_width(self.res_plan.DIALOG_WIDTH)
        self.calculate(CHECK, self.check_form())
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for scale in SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    layouts = [self.drawn(idname, show_advanced=True) for idname in THREE]
                    summary = FakeLayout()
                    self.plan_panels.draw_summary(summary, self.res_plan.DIALOG_WIDTH)
                    layouts.append(summary)
                for layout in layouts:
                    for item in layout.items:
                        if item.kind != "label" or not item.text:
                            continue
                        with self.subTest(idioma=language, escala=scale, texto=item.text[:50]):
                            self.assertLessEqual(self.labels.label_px(item.text, icon=item.icon != "NONE", scale=scale), width)
        self.i18n.set_language("es")
        for idname in THREE:
            for text in self.drawn(idname, show_advanced=True).texts():
                self.assertEqual(us.violations(text), [], text)

    # --- j: las propiedades y los textos ---------------------------------------------------------

    def test_j_the_properties_are_translated_decimals_are_text_and_hidden_ones_have_no_label(self) -> None:
        """RF-022-02, UI-34, UI-19: cada propiedad visible tiene nombre y descripción en español (por el catálogo); los valores decimales de las reglas son ``StringProperty`` (regla 4: nunca
        float32); las que pone quien lanza la orden (``confirm``, ``in_steps``, ``preview``) no se ven; los botones llevan verbo y objeto (UI-19: «Crear fases», «Calcular», «Vista previa»)."""
        for idname in THREE:
            properties = {prop.identifier: prop for prop in getattr(bpy.ops.geoblender, idname.split(".")[1]).get_rna_type().properties if prop.identifier != "rna_type"}
            self.assertEqual(set(properties) - set(HIDDEN), {"name", "layer", "name_field", "order_field", "role_field", "counts_field", "rest_field", "area_field", "enclosure", *DECIMALS})
            for prop, found in properties.items():
                if prop in HIDDEN and prop != "show_advanced":
                    self.assertTrue(found.is_hidden, prop)
                    continue
                with self.subTest(orden=idname, propiedad=prop):
                    self.assertTrue(found.name and found.description)
                    self.assertNotEqual(found.name, found.description)
            for prop in DECIMALS:
                self.assertEqual(properties[prop].type, "STRING", prop)
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        self.cls_of(DEFINE).invoke(self.fake(DEFINE), context, None)
        self.assertEqual(dialog.call_args.kwargs["confirm_text"], "Calcular")
        held = self.calculate(DEFINE, self.form())
        self.assertEqual(self.res_plan.confirm_text(held), "Crear fases")
        self.assertIn("Vista previa", self.drawn(DEFINE).texts())
        self.i18n.set_language("en")
        self.assertEqual(self.res_plan.confirm_text(held), "Create phases")
        self.assertIn("Preview", self.drawn(DEFINE).texts())

    def test_j2_the_summary_and_the_reports_are_complete_in_the_report_and_cut_in_the_dialog(self) -> None:
        """UI-01, UI-09, UI-12: el resumen del diálogo cuenta las primeras 5 fases y dice cuántas más hay; el informe de la orden (la barra de estado) lleva el resumen **entero**; los
        hallazgos se dicen una vez, con su fase, su área y su lugar."""
        held = self.calculate(DEFINE, self.form(name="Todas"))
        full = self.plan_panels.phases_summary(held.calculation, version="V01", layer="marcas", all_lines=True)
        cut = self.plan_panels.phases_summary(held.calculation, version="V01", layer="marcas")
        self.assertEqual(len([line for line in full if line.text.startswith("«")]), 5)
        self.assertLessEqual(len(cut), len(full))
        with mock.patch.object(self.plan_panels, "MAX_PHASE_LINES", 2):
            short = self.plan_panels.phases_summary(held.calculation, version="V01", layer="marcas")
        self.assertIn("… y 3 fases más en el informe", [line.text for line in short])

    # --- z: desactivar Geoblender -----------------------------------------------------------------

    def test_z_deactivating_geoblender_with_a_calculation_and_a_preview_open_removes_both(self) -> None:
        """Principio 8, UI-11, UI-17: desactivar Geoblender con el cálculo abierto y la vista previa activa deja el cálculo, el resumen y la vista previa quitados, y activarlo otra vez
        registra las tres órdenes de nuevo (simétrico)."""
        self.calculate(DEFINE, self.form())
        self.assertEqual(bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", preview=True, **self.form()), {"FINISHED"})
        self.assertTrue(self.plan.enabled())
        res_plan = self.res_plan
        blender_ext.release()
        self.assertFalse(self.plan.enabled())
        self.assertIsNone(res_plan.calculation())
        self.assertEqual(self.plan_panels.shown(), ("", ()))
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])
        blender_ext.enable()
        self.assertFalse(self.commands.is_provisional(self.cls_of(DEFINE)))


if __name__ == "__main__":
    unittest.main()
