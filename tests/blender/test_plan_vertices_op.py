# SPDX-License-Identifier: GPL-3.0-or-later
"""«Vértices replanteables de las fases…» y «Cubicar por fase y banco» (spec 022, T41; HU-022-1, HU-022-5; RF-022-07, RF-022-28; D-10, D-29, P-13; plan 022 §5.3.3 y §5.5; UI-01, UI-07, UI-08,
UI-09, UI-13, UI-18, UI-19, UI-28, UI-34; comprobación manual en la T50).

Sobre un proyecto real (``blender -b``) con V01 activa, dos particiones creadas por «Definir fases…» (``tests.support.plan_data``: el recinto de 200 m × 200 m y las cinco marcas de CE-022-01) y dos
rejillas de 2 m que cubren el recinto:

- (a) las dos órdenes son clases reales (no provisionales) y entran en ``res_plan.classes``; (b) el diálogo de los vértices ofrece **las particiones de la versión por su nombre**, propone la última
  (o la del objeto ``PHASE`` activo), los decimales «2» (``StringProperty``, D-10) y un destino en ``exports/``;
- (c) **el CSV** (BOM, «;», CRLF, coma decimal; T09) lleva los vértices y las áreas **iguales a los guardados** (``res_pvx_`` y ``res_phs_``) con el mismo número para el vértice común, a los decimales
  pedidos, y la cabecera del proyecto, la versión y la partición; (d) **no escribe nada en el proyecto** (la huella de la carpeta), funciona con el proyecto en **solo lectura** y con la **versión no
  editable** (D-29: es una exportación);
- (e) el destino se comprueba antes de escribir: extensión, dentro del proyecto solo en ``exports/``, un fichero que existe solo con «Sustituir» (desde la interfaz, se pregunta) y los decimales
  fuera de rango, con su campo y su valor (UI-09); (f) **la tabla en el diálogo** (vértices numerados por fase con X e Y, el área y el perímetro de lo guardado, el formato único de cada magnitud, UI-07);
- (g) «Cubicar por fase y banco» **abre «Por unidad, fase y banco…» de la 011** con la última partición y su campo de nombre ya puestos (sin código de cálculo nuevo) y la cubicación reparte con las fases:
  las cifras por fase son las de ``volume_steps`` con la misma capa; (h) las dos desactivadas con su motivo (sin partición; la de cubicar, también en solo lectura y con la versión no editable);
- (i) cada diálogo cabe en 1920 × 1001 a 1,0, 1,25 y 1,5556 y ninguna etiqueta se corta, en español y en inglés (UI-01, UI-28); (j) los textos por el catálogo, sin claves internas; (z) registro
  simétrico.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import csv
import importlib
import io
import re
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
from tests.support import ui_strings as us
from tests.support.blender_ext import module_name
from tests.support.core_fixtures import settings_values
from tests.support.fake_layout import FakeLayout, operator_self
from tests.support.trees import remove_tree

REASON = "Prueba de los vértices y la cubicación de las fases"
WEST, SOUTH, SIZE_M = 700_000.0, 4_400_000.0, 400.0
SHIFT = (100.0, 100.0)
LAYERS_TYPE = "gis.test_plan_vertices_op"
ENCLOSURE, MARKS = "gis_fea_recinto", "gis_fea_marcas"
DEFINE = "geoblender.res_define_phases"
VERTICES, VOLUMES = "geoblender.res_report_phase_vertices", "geoblender.res_compute_phase_volumes"
BREAKDOWN = "geoblender.res_compute_volume_breakdown"
REAL = ("geoblender.res_compute_advances", "geoblender.res_export_plan_csv")  # «Plan de avances…» (T42) y estas dos (T43) ya son reales
COLUMNS = (("nombre", "TEXT"), ("orden", "INTEGER"), ("papel", "TEXT"), ("cuenta", "INTEGER"), ("resto", "INTEGER"))
RULES = {"dilation": "10", "extension": "10", "min_width": "5", "min_area": "100"}
FIELDS = {"name_field": "nombre", "order_field": "orden", "role_field": "papel", "counts_field": "cuenta", "rest_field": "resto"}
FIRST, SECOND = "Fases de la mina", "Fases revisadas"
START, FINAL = "gis_dtm_inicial", "gis_dtm_final"
BOM = b"\xef\xbb\xbf"
THIN = " "


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _absolute(local: np.ndarray) -> np.ndarray:
    return np.asarray(local, dtype=np.float64) + (WEST + SHIFT[0], SOUTH + SHIFT[1])


def _polygon(local: np.ndarray) -> tuple[tuple[np.ndarray, ...], ...]:
    absolute = _absolute(local)
    return ((np.vstack([absolute, absolute[:1]]),),)


def _comma(value: float, decimals: int) -> str:
    """Un número como lo escribe el CSV de Excel en español: a ``decimals`` decimales con coma, sin separador de miles."""
    return f"{value:.{decimals}f}".replace(".", ",")


class PlanVerticesTest(unittest.TestCase):
    """La extensión habilitada una vez y un proyecto con V01 activa (dos particiones), V02 (sin ninguna) y V03 (con una, que una prueba deja superada)."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.folder = Path(tempfile.mkdtemp(prefix="gb-t41-"))
        cls.addClassCleanup(remove_tree, cls.folder)
        (cls.folder / "proyectos").mkdir()
        (cls.folder / "salida").mkdir()
        for name, module in (("ps", "bl.scene.project_session"), ("session", "bl.ops.core_provenance"), ("commands", "bl.ui.commands"), ("res_plan", "bl.ops.res_plan"), ("res_ops", "bl.ops.res"),
                             ("i18n", "core.i18n"), ("operations", "core.provenance.operations"), ("gis_vector", "gis.vector"), ("datasets", "core.datasets"), ("builtin", "core.content.builtin"),
                             ("contract", "core.provenance.contract"), ("labels", "bl.ui.labels"), ("plan_panels", "bl.ui.plan_panels"), ("phases_layer", "reserves.phases_layer"),
                             ("plan_state", "reserves.plan_state"), ("panels", "bl.ui.res_panels"), ("res_store", "reserves.store"), ("volumes", "reserves.volumes"),
                             ("res_surfaces", "reserves.surfaces"), ("provenance", "reserves.provenance")):
            setattr(cls, name, _module(name=module))
        core_project = _module("core.project")
        settings = core_project.ProjectSettings(**settings_values(window=(WEST, SOUTH, WEST + SIZE_M, SOUTH + SIZE_M), grid_step_m=2.0))
        cls.project = core_project.create_project(cls.folder / "proyectos", settings, cls.ps.session(), cls.ps.userdata()).project
        cls.addClassCleanup(cls.project.close)
        store = _module("core.versions.store")
        with cls.project.write_transaction() as conn:
            cls.v01, _revision = store.create_version(conn, cls.project, feature="fases", title="Fases", reason=REASON)
            cls.v02, _revision = store.create_version(conn, cls.project, feature="traida", title="Traída", reason=REASON)
            cls.v03, _revision = store.create_version(conn, cls.project, feature="cierre", title="Cierre", reason=REASON)
        cls.project.refresh_header()
        cls.contract.register_operation(cls.contract.OperationDef(LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False))
        cls.addClassCleanup(cls.contract.unregister_operation, LAYERS_TYPE)
        cls.ps.attach(cls.project)
        cls.addClassCleanup(cls.ps.close)
        for _ in range(2000):  # la comprobación de apertura (sin temporizadores en blender -b)
            if cls.session.check_tick() is None:
                break
        cls.write_layer(ENCLOSURE, (_polygon(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("Recinto",),))
        marks = [(mark.name, mark.order, mark.role, int(mark.counts), int(mark.rest), mark.parts[0]) for mark in pdata.marks_five() if mark.kind == "polygon"]
        marks.append(("Resto", 5, "restauración", 1, 1, pdata.rect_ring(90.0, 90.0, 110.0, 110.0)))
        cls.write_layer(MARKS, tuple(_polygon(item[5]) for item in marks), COLUMNS, tuple(item[:5] for item in marks))
        cls.write_surfaces()
        cls.set_active(cls.v01)
        cls.first = cls.make_partition(FIRST, simplify="2")
        cls.second = cls.make_partition(SECOND)
        cls.set_active(cls.v03)
        cls.third = cls.make_partition("Fases del cierre")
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
        """Dos rejillas de 2 m que cubren el recinto: la de partida, con una pendiente suave sobre 130 m, y la final, llana a 100 m (se corta todo, más a un lado que a otro)."""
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

    @classmethod
    def make_partition(cls, name: str, **rules: str) -> str:
        """«Definir fases…» con las cinco marcas y «Crear fases» con el nombre ``name`` en la versión activa; el nombre del dato de la partición creada."""
        form = {"name": name, "layer": MARKS, **FIELDS, "enclosure": ENCLOSURE, **RULES, "simplify": "", **rules, "in_steps": False}
        assert bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", **form) == {"FINISHED"}
        assert bpy.ops.geoblender.res_define_phases("EXEC_DEFAULT", confirm=True, in_steps=False) == {"FINISHED"}
        with cls.project.read() as conn:
            found = cls.plan_state.partitions(conn, cls.active_uid())
        return found[-1].dataset

    @classmethod
    def active_uid(cls) -> str:
        return str(_module("bl.scene.versions").active_version() or "")

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.clean)
        self.panels.forget_choices()

    def clean(self) -> None:
        self.res_plan.discard_calculation()
        self.panels.forget_choices()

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

    def rows(self, sql: str, *args: Any) -> list[tuple[Any, ...]]:
        with self.project.read() as conn:
            return conn.execute(sql, args).fetchall()

    def dataset(self, name: str) -> Any:
        with self.project.read() as conn:
            return _module("core.datasets").registry.get(conn, name, version_uid=self.v01.uid)

    def fake(self, **values: Any) -> Any:
        """El operador de mentira de los vértices con las propiedades del diálogo en su valor por defecto y lo que se dé."""
        shown = {"partition": "", "decimals": "", "filepath": "", "overwrite": False, "confirm": False, "interactive": False}
        properties = values.pop("properties", SimpleNamespace(is_property_set=lambda name: False))
        report = values.pop("report", lambda kind, text: None)
        return operator_self(self.cls_of(VERTICES), report=report, properties=properties, **{**shown, **values})

    def context(self, *, window: bool = True, active: Any = None, **managers: Any) -> Any:
        manager = SimpleNamespace(invoke_props_dialog=mock.Mock(return_value={"RUNNING_MODAL"}), invoke_confirm=mock.Mock(return_value={"RUNNING_MODAL"}), **managers)
        return SimpleNamespace(window=bpy.context.window_manager.windows[0] if window else None, window_manager=manager, active_object=active)

    def export(self, name: str = "vertices.csv", **values: Any) -> tuple[Path, set[str]]:
        target = self.folder / "salida" / name
        found = bpy.ops.geoblender.res_report_phase_vertices("EXEC_DEFAULT", **{"partition": self.second, "decimals": "2", "filepath": str(target), **values})
        return target, found

    @staticmethod
    def parse(path: Path) -> list[list[str]]:
        data = path.read_bytes()
        assert data.startswith(BOM)
        assert b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")
        return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), delimiter=";"))

    def saved(self, dataset: str) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
        """Lo guardado de la partición ``dataset``: las filas de ``res_phs_`` y las de ``res_pvx_`` (del proyecto)."""
        record = self.dataset(dataset)
        vertex = self.dataset(dataset.replace("res_phs_", "res_pvx_"))
        with self.project.read() as conn:
            return self.phases_layer.read_phase_layer(conn, record.locator), self.phases_layer.read_vertex_layer(conn, vertex.locator)

    # --- a: las órdenes --------------------------------------------------------------------------

    def test_a_both_orders_are_real_and_none_of_r50_is_provisional_any_more(self) -> None:
        """RF-022-28, UI-13: «Vértices replanteables de las fases…» y «Cubicar por fase y banco» son clases reales (no provisionales) de ``bl.ops.res_plan`` y entran en ``classes`` (ahora cinco);
        las otras (T42 y T43) también son reales y ninguna es ya provisional; con una partición en la versión activa, las dos se pueden lanzar."""
        cat = self.commands.catalog()
        for idname in (VERTICES, VOLUMES):
            with self.subTest(orden=idname):
                cls = self.cls_of(idname)
                self.assertFalse(self.commands.is_provisional(cls))
                self.assertIn(cls, self.res_plan.classes)
                self.assertEqual(cls.bl_idname, idname)
                self.assertTrue(self.commands.is_available(idname))
                self.assertEqual(self.commands.not_applicable(bpy.context, cat.commands[idname]), "")
                self.assertTrue(cls.poll(bpy.context))
        for idname in REAL:
            self.assertFalse(self.commands.is_provisional(self.cls_of(idname)), idname)
        self.assertEqual(len(self.res_plan.classes), 5)

    # --- b: el diálogo --------------------------------------------------------------------------

    def test_b_the_dialog_offers_the_partitions_by_name_and_proposes_the_last_with_two_decimals(self) -> None:
        """RF-022-07, D-10, UI-03, UI-04, UI-07: el diálogo ofrece **las particiones de la versión activa por su nombre** (no su clave; la de otra versión, no), propone la última, **2 decimales** (un
        texto: regla 4) y un destino en ``exports/`` del proyecto con el nombre de la partición y la versión; lo que dio quien la lanza no cambia; el botón dice verbo y objeto (UI-19)."""
        cls = self.cls_of(VERTICES)
        context = self.context()
        proposal = self.fake()
        self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"})
        call = context.window_manager.invoke_props_dialog.call_args
        self.assertEqual(call.kwargs["title"], "Vértices replanteables de las fases…")
        self.assertEqual(call.kwargs["confirm_text"], "Exportar vértices a CSV")
        self.assertEqual(call.kwargs["width"], self.res_plan.DIALOG_WIDTH)
        self.assertEqual((proposal.partition, proposal.decimals), (self.second, "2"))
        self.assertTrue(proposal.interactive)
        target = Path(proposal.filepath)
        self.assertEqual((target.parent.name, target.suffix), ("exports", ".csv"), proposal.filepath)
        self.assertEqual(target.parent.parent.resolve(), Path(self.project.root).resolve())
        self.assertIn("V01", target.name)
        items = [(identifier, label) for identifier, label, _about in self.res_plan.partition_items(proposal, None)]
        self.assertEqual(items, [(self.first, FIRST), (self.second, SECOND)], "las dos de V01, por su nombre; la de V03 no")
        given = self.fake(partition=self.first, decimals="3", filepath="mia.csv", properties=SimpleNamespace(is_property_set=lambda name: name in ("partition", "decimals", "filepath")))
        cls.invoke(given, self.context(), None)
        self.assertEqual((given.partition, given.decimals, given.filepath), (self.first, "3", "mia.csv"), "lo dado no cambia")
        # desde un objeto PHASE activo de la primera partición, esa es la propuesta
        record = self.dataset(self.first)
        active = SimpleNamespace(geoblender=SimpleNamespace(kind="PHASE", dataset_uid=record.uid))
        chosen = self.fake()
        cls.invoke(chosen, self.context(active=active), None)
        self.assertEqual(chosen.partition, self.first, "la partición del objeto PHASE activo")
        other = self.fake()
        cls.invoke(other, self.context(active=SimpleNamespace(geoblender=SimpleNamespace(kind="DTM", dataset_uid=record.uid))), None)
        self.assertEqual(other.partition, self.second, "otro tipo de objeto: la última")

    # --- c: el CSV --------------------------------------------------------------------------------

    def test_c_the_csv_has_the_saved_vertices_and_areas_with_the_same_number_for_the_common_vertex(self) -> None:
        """RF-022-07, D-10, UI-07: el CSV (BOM, «;», CRLF, coma decimal; T09) lleva **los vértices y las áreas de lo guardado** (``res_pvx_`` y ``res_phs_`` de la partición) a 2 decimales, con el
        mismo número para el vértice que comparten varias fases y la cabecera del proyecto, la versión y la partición; y es el de ``vertex_csv_rows`` de T09 sobre la partición leída del proyecto."""
        target, found = self.export()
        self.assertEqual(found, {"FINISHED"})
        rows = self.parse(target)
        header_end = rows.index(list(self.phases_layer.TABLE_HEADER))
        header = rows[:header_end - 1]
        self.assertEqual(rows[header_end - 1], [], "una fila vacía entre la cabecera y la tabla")
        self.assertEqual({line[0]: line[1] for line in header}["Proyecto"], self.project.name)
        self.assertEqual({line[0]: line[1] for line in header}["Versión"], "V01")
        self.assertTrue({line[0]: line[1] for line in header}["Partición"].startswith(SECOND), header)
        phases, vertices = self.saved(self.second)
        body = rows[header_end + 1:]
        shown = [line for line in body if line[1] == "Vértice"]
        self.assertEqual(len(shown), len(vertices))
        for line, saved in zip(shown, vertices, strict=True):
            self.assertEqual((line[0], int(line[2]), int(line[4]), int(line[5])), (saved.phase, saved.part, saved.sequence, saved.number))
            self.assertEqual((line[6], line[7]), (_comma(saved.x, 2), _comma(saved.y, 2)), "X e Y de lo guardado, a 2 decimales (D-10)")
            self.assertRegex(line[6], r"^\d+,\d{2}$")
        summaries = {line[0]: line for line in body if line[1] == "Resumen"}
        self.assertEqual(sorted(summaries), sorted(row.name for row in phases))
        for row in phases:
            line = summaries[row.name]
            self.assertEqual((line[8], line[10]), (_comma(row.area_m2, 2), _comma(row.perimeter_m, 2)), "el área y el perímetro de la geometría guardada")
            self.assertEqual(line[9], _comma(row.area_m2 / 10_000.0, 4))
        by_number: dict[int, set[tuple[str, str]]] = {}
        owners: dict[int, set[str]] = {}
        for line in shown:
            by_number.setdefault(int(line[5]), set()).add((line[6], line[7]))
            owners.setdefault(int(line[5]), set()).add(line[0])
        self.assertTrue(any(len(phases_of) > 1 for phases_of in owners.values()), "hay vértices que comparten varias fases")
        self.assertTrue(all(len(coords) == 1 for coords in by_number.values()), "el mismo número, las mismas coordenadas")
        with self.project.read() as conn:
            partition = self.phases_layer.read_partition(conn, self.dataset(self.second).locator)
        expected = self.phases_layer.vertex_csv_rows(partition, decimals=2, header=self.phases_layer.vertex_csv_header(
            project=self.project.name, version="V01", partition=SECOND, code="phs_002", crs=f"EPSG:{self.project.record.crs_epsg}", decimals=2))
        self.assertEqual(target.read_bytes(), self.phases_layer.vertex_csv_bytes(expected))
        self.assertEqual(len({line[6] for line in shown}) > 1, True)

    def test_c2_the_decimals_are_the_ones_asked_and_a_bad_value_says_its_field(self) -> None:
        """D-10, UI-07, UI-09: con «3» decimales, X, Y, el área y el perímetro salen a 3 (las hectáreas, a 5); «2,0» y «2.0» se aceptan; un valor que no es un entero de 0 a 6 se rechaza **sin
        escribir** diciendo el campo del diálogo y el valor tecleado (nunca la clave de la propiedad)."""
        target, found = self.export("tres.csv", decimals="3")
        self.assertEqual(found, {"FINISHED"})
        shown = [line for line in self.parse(target) if len(line) > 8 and line[1] == "Vértice"]
        self.assertTrue(shown and all(re.fullmatch(r"\d+,\d{3}", line[6]) and re.fullmatch(r"\d+,\d{3}", line[7]) for line in shown))
        summary = next(line for line in self.parse(target) if len(line) > 8 and line[1] == "Resumen")
        self.assertRegex(summary[9], r"^\d+,\d{5}$")
        for text in ("2,0", " 2.0 "):
            with self.subTest(texto=text):
                again, found = self.export("otra.csv", decimals=text)
                self.assertEqual(found, {"FINISHED"})
                self.assertRegex(next(line for line in self.parse(again) if len(line) > 8 and line[1] == "Vértice")[6], r"^\d+,\d{2}$")
                again.unlink()
        for text in ("7", "-1", "dos", "2,5", ""):
            with self.subTest(rechazado=text):
                said: list[str] = []
                target_bad = self.folder / "salida" / "mala.csv"
                fake = self.fake(partition=self.second, decimals=text, filepath=str(target_bad), report=lambda kind, message, _sink=said: _sink.append(message))
                self.assertEqual(self.cls_of(VERTICES).execute(fake, bpy.context), {"CANCELLED"})
                self.assertFalse(target_bad.exists())
                self.assertEqual(len(said), 1)
                self.assertIn("Decimales", said[0])
                self.assertIn(f"«{text}»", said[0])
                self.assertEqual(us.violations(said[0]), [], said[0])

    # --- d: no escribe, solo lectura, versión no editable -------------------------------------------

    def test_d_exporting_writes_nothing_in_the_project(self) -> None:
        """RF-022-07, UI-18, D-29: exportar **no es una operación**: la huella de toda la carpeta del proyecto y los recuentos de operaciones, parámetros, cifras y datos son los de antes; el
        diálogo y la tabla que enseña tampoco escriben."""
        counts = lambda: tuple(self.rows(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_parameter", "gb_figure", "gb_dataset"))  # noqa: E731
        before, numbers = self.digest(), counts()
        context = self.context()
        fake = self.fake()
        self.cls_of(VERTICES).invoke(fake, context, None)
        self.cls_of(VERTICES).draw(fake, context)
        target, found = self.export("nada.csv")
        self.assertEqual(found, {"FINISHED"})
        self.assertTrue(target.exists())
        self.assertEqual((self.digest(), counts()), (before, numbers))

    def test_d2_it_works_with_a_read_only_project(self) -> None:
        """RF-022-07, D-29, UI-13: con el proyecto en **solo lectura** la orden sigue activa (es una exportación) y escribe el CSV fuera de él; la de cubicar, que escribe, queda desactivada con
        «Proyecto en solo lectura: …»."""
        project = self.project
        with mock.patch.object(project, "_status", project.status):
            project.set_read_only(_module("core.project").ReadOnlyCode.REQUESTED, "prueba")
            reason = self.session.write_unavailable()
            self.assertTrue(reason.startswith("Proyecto en solo lectura: "), reason)
            self.assertEqual(self.res_plan.reason_of(VERTICES), "")
            self.assertTrue(self.cls_of(VERTICES).poll(bpy.context))
            self.assertEqual(self.res_plan.reason_of(VOLUMES), reason)
            with mock.patch.object(self.cls_of(VOLUMES), "poll_message_set") as said:
                self.assertFalse(self.cls_of(VOLUMES).poll(bpy.context))
            said.assert_called_once_with(reason)
            before = self.digest()
            target, found = self.export("lectura.csv")
            self.assertEqual(found, {"FINISHED"})
            self.assertTrue(target.exists())
            self.assertEqual(self.digest(), before)
            context = self.context()
            fake = self.fake()
            self.assertEqual(self.cls_of(VERTICES).invoke(fake, context, None), {"RUNNING_MODAL"})
            self.assertEqual(Path(fake.filepath).parent, Path.home(), "en solo lectura no se puede escribir dentro del proyecto: la carpeta personal")
        self.assertEqual(self.res_plan.reason_of(VOLUMES), "")

    def test_d3_it_works_with_a_version_that_is_not_editable(self) -> None:
        """RF-022-07, D-29, UI-13: con la versión activa SUPERADO la orden de los vértices sigue activa y exporta su partición; «Cubicar por fase y banco» dice «V03 está en estado SUPERADO: …»."""
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE gb_version SET status = 'VIGENTE' WHERE uid = ?", (self.v03.uid,))
            conn.execute("UPDATE gb_version SET status = 'SUPERADO', reason_closed = ? WHERE uid = ?", (REASON, self.v03.uid))
        self.set_active(self.v03)
        self.addCleanup(self.set_active, self.v01)
        self.panels.forget_choices()
        self.assertEqual(self.res_plan.reason_of(VERTICES), "")
        self.assertEqual(self.res_plan.reason_of(VOLUMES), "V03 está en estado SUPERADO: cree una versión nueva a partir de ella")
        target, found = self.export("superada.csv", partition=self.third)
        self.assertEqual(found, {"FINISHED"})
        self.assertTrue(any(line[1] == "Vértice" for line in self.parse(target) if len(line) > 8))

    # --- e: el destino ------------------------------------------------------------------------------

    def test_e_the_destination_is_checked_before_writing_anything(self) -> None:
        """RF-022-07, D-29, UI-09: el destino se comprueba **antes de calcular**: una extensión que no es «.csv», dentro del proyecto fuera de ``exports/`` y un fichero que existe sin «Sustituir»
        se rechazan con el nombre del fichero y **sin tocar nada**; con «Sustituir» se sustituye; desde la interfaz, un fichero que existe pregunta antes (ventana de confirmar con lo pedido)."""
        cls = self.cls_of(VERTICES)

        def refused(path: Path, **values: Any) -> list[str]:
            said: list[str] = []
            fake = self.fake(partition=self.second, decimals="2", filepath=str(path), report=lambda kind, message, _sink=said: _sink.append(message), **values)
            self.assertEqual(cls.execute(fake, bpy.context), {"CANCELLED"})
            return said

        wrong = self.folder / "salida" / "vertices.txt"
        said = refused(wrong)
        self.assertFalse(wrong.exists())
        self.assertIn("vertices.txt", said[0])
        inside = Path(self.project.root) / "vertices.csv"
        said = refused(inside)
        self.assertFalse(inside.exists())
        self.assertIn("vertices.csv", said[0])
        existing = self.folder / "salida" / "existe.csv"
        existing.write_bytes(b"mio")
        said = refused(existing)
        self.assertEqual(existing.read_bytes(), b"mio", "lo que existe no se toca")
        self.assertIn("existe.csv", said[0])
        for text in said:
            self.assertEqual(us.violations(text), [], text)
        asked = mock.Mock()
        interactive = self.fake(partition=self.second, decimals="2", filepath=str(existing), interactive=True)
        with mock.patch.object(self.res_plan, "_invoke_later", asked):
            self.assertEqual(cls.execute(interactive, self.context()), {"CANCELLED"})
        asked.assert_called_once()
        self.assertEqual(asked.call_args.args[0], VERTICES)
        self.assertEqual(asked.call_args.kwargs, {"confirm": True, "partition": self.second, "decimals": "2", "filepath": str(existing)})
        self.assertEqual(existing.read_bytes(), b"mio")
        target, found = self.export("existe.csv", overwrite=True)
        self.assertEqual((found, target.read_bytes().startswith(BOM)), ({"FINISHED"}, True))
        confirmation = self.context()
        confirming = self.fake(confirm=True, filepath=str(existing), partition=self.second, decimals="2")
        self.assertEqual(cls.invoke(confirming, confirmation, None), {"RUNNING_MODAL"})
        self.assertTrue(confirming.overwrite)
        self.assertEqual(confirmation.window_manager.invoke_confirm.call_args.kwargs["title"], "Sustituir el fichero")
        self.assertIn("Ya existe «existe.csv»: ¿sustituirlo?", confirmation.window_manager.invoke_confirm.call_args.kwargs["message"])

    # --- f: la tabla en el diálogo ------------------------------------------------------------------

    def test_f_the_dialog_shows_the_table_with_the_saved_numbers_in_the_single_format(self) -> None:
        """RF-022-07, UI-07, UI-12, UI-18: el diálogo enseña **la tabla** de la partición elegida: cada fase con su área (m², ha), su perímetro y sus vértices, y los primeros vértices numerados con X
        e Y a los decimales pedidos (coma decimal y miles con espacio fino), **de lo guardado**; dice cuántos más hay en el CSV y que no se escribe nada en el proyecto; al cambiar los decimales
        cambian las coordenadas."""
        phases, vertices = self.saved(self.second)
        context = self.context()
        fake = self.fake(partition=self.second, decimals="2", filepath="x.csv")
        self.cls_of(VERTICES).draw(fake, context)
        layout = fake.layout
        self.assertEqual([item.target for item in layout.of_kind("prop")], ["partition", "decimals", "filepath"])
        texts = layout.texts()
        first = vertices[0]
        number = self.i18n.format_number
        self.assertIn(f"Vértice {first.number} · «{first.phase}» · X {number(first.x, 2)} · Y {number(first.y, 2)}", texts)
        row = phases[0]
        self.assertTrue(any(text.startswith(f"«{row.name}» · {number(row.area_m2, 2)} m² ({number(row.area_m2 / 10_000.0, 2)} ha) · perímetro {number(row.perimeter_m, 2)} m · {row.vertices} vértices")
                            for text in texts), texts)
        self.assertTrue(any(text.startswith("… y ") and text.endswith(" vértices más en el CSV") for text in texts), texts)
        self.assertTrue(any("No se escribe nada en el proyecto" in text for text in texts), texts)
        self.assertTrue(any(THIN in text for text in texts), "los miles, con espacio fino")
        three = self.fake(partition=self.second, decimals="3", filepath="x.csv")
        self.cls_of(VERTICES).draw(three, context)
        self.assertIn(f"Vértice {first.number} · «{first.phase}» · X {number(first.x, 3)} · Y {number(first.y, 3)}", three.layout.texts())
        for text in texts:
            self.assertEqual(us.violations(text), [], text)

    # --- g: cubicar -----------------------------------------------------------------------------------

    def test_g_the_cubication_opens_the_011_with_the_last_partition_and_its_name_field(self) -> None:
        """RF-022-28, P-13, UI-04: «Cubicar por fase y banco» **no tiene diálogo propio**: abre «Por unidad, fase y banco…» de la 011 con la **última partición** de la versión como capa de dominios y
        su campo de nombre de fase como campo (sin código de cálculo nuevo); con un objeto ``PHASE`` activo, la de ese objeto; la lista de capas de dominios de la 011 ofrece las particiones con su
        nombre y, de cada una, su campo."""
        cls = self.cls_of(VOLUMES)
        opened = mock.Mock(return_value={"FINISHED"})
        with mock.patch.object(self.res_plan, "open_breakdown", opened):
            self.assertEqual(cls.invoke(operator_self(cls, report=lambda kind, text: None), self.context(), None), {"FINISHED"})
            opened.assert_called_once_with(domains_layer=self.second, domains_field="name")
            opened.reset_mock()
            active = SimpleNamespace(geoblender=SimpleNamespace(kind="PHASE", dataset_uid=self.dataset(self.first).uid))
            cls.invoke(operator_self(cls, report=lambda kind, text: None), self.context(active=active), None)
            opened.assert_called_once_with(domains_layer=self.first, domains_field="name")
        # la lista de la 011 leída antes de que existieran las particiones (simulada) se vuelve a leer al lanzar la orden: si no, la capa no se podría poner en su diálogo
        self.panels.refresh_choices(self.project, self.v01.uid)
        self.panels._CHOICES.domains[:] = self.panels._CHOICES.domains[:1]
        self.assertEqual([item[0] for item in self.panels.domain_items(None, None)], ["NONE"])
        with mock.patch.object(self.res_plan, "open_breakdown", opened):
            cls.invoke(operator_self(cls, report=lambda kind, text: None), self.context(), None)
        listed = {identifier: label for identifier, label, _about in self.panels.domain_items(None, None)}
        self.assertEqual(listed[self.first], FIRST)
        self.assertEqual(listed[self.second], SECOND)
        self.assertNotIn("Fases del cierre", listed.values(), "la de otra versión no (su dato se llama igual: el código es por versión)")
        fields = [item[:2] for item in self.panels.field_items(SimpleNamespace(domains_layer=self.second), None)]
        self.assertEqual(fields, [("name", "Fase")])

    def test_g2_the_cubication_by_phase_gives_what_volume_steps_gives_with_the_same_layer(self) -> None:
        """RF-022-28, RF-011-07, P-13: lanzar la orden de la 011 con lo que abre «Cubicar por fase y banco» (la última partición y su campo) cubica **repartiendo con las fases**: el desmonte de cada
        fase es el de ``volume_steps`` con la misma capa (``load_domain_layer`` de T27) y la suma de las fases es el desmonte del recinto; la partición queda como entrada ``domains`` de la operación."""
        values = {"name": "Por fases", "start": START, "final": FINAL, "domains_layer": self.second, "domains_field": "name", "difference_grid": False}
        with mock.patch.object(self.res_ops, "_call_panel", return_value={"FINISHED"}):
            self.assertEqual(bpy.ops.geoblender.res_compute_volume_breakdown("EXEC_DEFAULT", **values), {"FINISHED"})
        ((uid,),) = self.rows("SELECT uid FROM gb_operation WHERE op_type = 'res.volume' AND settings LIKE '%Por fases%'")
        roles = sorted(role for (role,) in self.rows("SELECT role FROM gb_operation_io WHERE operation_uid = ? AND direction = 'in'", uid))
        self.assertEqual(roles, ["domains", "final", "start"])
        scope_json = _module("core.provenance.figures").scope_json
        layer = self.res_store.load_domain_layer(self.project, self.second, "name", version_uid=self.v01.uid)
        request = self.volumes.VolumeRequest("referencia", self.res_surfaces.SurfaceRef(dataset=START), self.res_surfaces.SurfaceRef(dataset=FINAL), domains=layer)
        sources = self.res_store.project_sources(self.project, request, version_uid=self.v01.uid)
        result = list(self.volumes.volume_steps(request, sources))[-1].result
        expected = {item.scope["domain"]: item.value for item in result.figures if item.key == "res.cut_m3" and item.scope.get("domain")}
        phases, _vertices = self.saved(self.second)
        self.assertEqual(sorted(expected), sorted(row.name for row in phases))
        for name, value in expected.items():
            with self.subTest(fase=name):
                found = dict(self.rows("SELECT key, value FROM gb_figure WHERE operation_uid = ? AND scope = ?", uid, scope_json({"cubication": "Por fases", "domain": name})))
                self.assertGreater(value, 0.0)
                self.assertAlmostEqual(found["res.cut_m3"], value, delta=1e-6)
        whole = dict(self.rows("SELECT key, value FROM gb_figure WHERE operation_uid = ? AND scope = ?", uid, scope_json({"cubication": "Por fases"})))
        self.assertAlmostEqual(sum(expected.values()), whole["res.cut_m3"], delta=whole["res.cut_m3"] * 1e-6)

    # --- h: el estado ---------------------------------------------------------------------------------

    def test_h_without_a_partition_both_are_disabled_with_their_cause_and_what_to_do(self) -> None:
        """RF-022-28, UI-13: con V02 activa (sin partición), las dos dicen «No hay fases en esta versión: Planificación ▸ Fases ▸ Definir fases…» en su ``poll`` y en su descripción; en inglés,
        lo mismo en inglés; la orden de cubicar, lanzada a la fuerza, no abre nada y lo dice."""
        self.set_active(self.v02)
        self.addCleanup(self.set_active, self.v01)
        self.panels.forget_choices()
        reason = "No hay fases en esta versión: Planificación ▸ Fases ▸ Definir fases…"
        for idname in (VERTICES, VOLUMES):
            with self.subTest(orden=idname):
                cls = self.cls_of(idname)
                with mock.patch.object(cls, "poll_message_set") as said:
                    self.assertFalse(cls.poll(bpy.context))
                said.assert_called_once_with(reason)
                self.assertTrue(cls.description(bpy.context, mock.Mock(spec=[])).endswith(reason))
        opened = mock.Mock()
        reports: list[str] = []
        with mock.patch.object(self.res_plan, "open_breakdown", opened):
            fake = operator_self(self.cls_of(VOLUMES), report=lambda kind, text: reports.append(text))
            self.assertEqual(self.cls_of(VOLUMES).invoke(fake, self.context(), None), {"CANCELLED"})
        opened.assert_not_called()
        self.assertEqual(reports, [reason])
        said_vertices: list[str] = []
        fake = self.fake(report=lambda kind, text: said_vertices.append(text))
        self.assertEqual(self.cls_of(VERTICES).invoke(fake, self.context(), None), {"CANCELLED"})
        self.assertEqual(said_vertices, [reason])
        self.i18n.set_language("en")
        self.assertEqual(self.res_plan.reason_of(VERTICES), "No phases in this version: Scheduling ▸ Phases ▸ Define phases…")

    # --- i: caben y no se cortan ---------------------------------------------------------------------

    def drawn(self, **values: Any) -> FakeLayout:
        fake = self.fake(partition=self.second, decimals="2", filepath=str(self.folder / "salida" / "una.csv"), **values)
        self.cls_of(VERTICES).draw(fake, bpy.context)
        return fake.layout

    def test_i_the_dialog_fits_1920_by_1001_at_three_scales_and_no_label_is_cut(self) -> None:
        """RF-022-07, UI-01, UI-28, UI-34: el diálogo, dibujado con el modelo de alturas compartido, mide menos de 1001 px a 1,0, 1,25 y 1,5556 con ≤ 7 campos; ninguna etiqueta se corta
        (``label_px`` ≤ ancho del diálogo) a las tres escalas, en español y en inglés."""
        width = self.res_plan.DIALOG_WIDTH
        shown = self.drawn()
        tall = dh.height(shown)
        self.assertEqual(dh.misfits(tall, width), [], f"{tall} px")
        self.assertLessEqual(len(shown.of_kind("prop")), 7)
        limit = self.labels.dialog_width(width)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for scale in dh.SCALES:
                with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    layout = self.drawn()
                for item in layout.items:
                    if item.kind != "label" or not item.text:
                        continue
                    with self.subTest(idioma=language, escala=scale, texto=item.text[:50]):
                        self.assertLessEqual(self.labels.label_px(item.text, icon=item.icon != "NONE", scale=scale), limit)
            self.assertEqual(dh.misfits(dh.height(self.drawn()), width), [], language)

    # --- j: textos y propiedades ---------------------------------------------------------------------

    def test_j_the_properties_are_translated_decimals_are_text_and_no_key_is_shown(self) -> None:
        """RF-022-07, UI-08, UI-19, UI-34: cada propiedad visible tiene nombre y descripción (por el catálogo); los decimales y el destino son ``StringProperty`` (regla 4); lo que pone quien lanza
        la orden no se ve; los textos del diálogo, de la tabla y de los mensajes no llevan ninguna clave interna, en español y en inglés."""
        properties = {prop.identifier: prop for prop in bpy.ops.geoblender.res_report_phase_vertices.get_rna_type().properties if prop.identifier != "rna_type"}
        self.assertEqual(set(properties) - {"confirm", "interactive", "filter_glob", "check_existing"}, {"partition", "decimals", "filepath", "overwrite"})
        for prop in ("decimals", "filepath"):
            self.assertEqual(properties[prop].type, "STRING", prop)
        for prop in ("confirm", "interactive"):
            self.assertTrue(properties[prop].is_hidden, prop)
        for prop in ("partition", "decimals", "overwrite"):
            self.assertTrue(properties[prop].name and properties[prop].description and properties[prop].name != properties[prop].description, prop)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for text in self.drawn().texts():
                with self.subTest(idioma=language, texto=text[:40]):
                    self.assertEqual(us.violations(text), [], text)

    # --- z: el registro ------------------------------------------------------------------------------

    def test_z_deactivating_geoblender_and_activating_it_again_registers_both_orders_again(self) -> None:
        """Principio 8, UI-17: desactivar Geoblender no deja nada de estas órdenes (la huella de Blender no cambia) y activarlo otra vez las registra de nuevo como clases reales (simétrico)."""
        blender_ext.release()
        self.assertEqual(blender_ext.fingerprint_diff(blender_ext.session_baseline(), blender_ext.state_fingerprint()), [])
        blender_ext.enable()
        for idname in (VERTICES, VOLUMES):
            self.assertFalse(self.commands.is_provisional(self.cls_of(idname)), idname)


if __name__ == "__main__":
    unittest.main()
