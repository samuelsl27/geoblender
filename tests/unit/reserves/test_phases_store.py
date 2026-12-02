# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar y calcular por pasos las fases con proyecto, sin escribir nada (spec 022, T26; HU-022-1; RF-022-01 a 05 y RF-022-29; plan 022 §2.1, §5.2.1, §5.2.2, §5.3.2 y §5.4; ADR-0034).

Dos niveles: ``ReadTest`` (sin proyecto: cómo se lee una capa de entidades como marcas o como fases dibujadas —los campos que elige la persona, las entidades de varias partes, los valores que no valen— y sus
hashes de contenido) y ``StoreTest`` (con el proyecto de la cantera de ``tests.support.quarry_fixtures``, con sus restricciones y sus máscaras compiladas: el recinto, los parámetros resueltos con su tipo,
todos los rechazos con objeto, campo y valor, el cálculo por pasos y el modo comprobar y reparar). Los datos, los de ``tests.support.plan_data`` (las cinco marcas y la capa dibujada de CE-022-01 y 02), escritos
como capas del GeoPackage del proyecto con ``tests.support.phases_project``. **Nada se escribe en el proyecto**: la huella de toda su carpeta es la misma antes y después.
"""

from __future__ import annotations

import math
import time
import unittest
from typing import Any

import numpy as np

from tests.support import constraints_fixtures as cfx
from tests.support import phases_project as pp
from tests.support import plan_data as pdata
from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender

store = import_geoblender("reserves.phases_store")
model = import_geoblender("reserves.phases_model")
rules = import_geoblender("reserves.phases_rules")
vector = import_geoblender("reserves.phases_vector")
layer_mod = import_geoblender("reserves.phases_layer")
polygons = import_geoblender("reserves.polygons")
params = import_geoblender("reserves.params")
messages = import_geoblender("reserves.messages")
core_params = import_geoblender("core.params")
gis_vector = import_geoblender("gis.vector")
versions_error = import_geoblender("core.versions.model")
masks_access = import_geoblender("gis.masks.access")

SHIFT = (100.0, 100.0)
"""Dónde cae el recinto de 200 m de ``plan_data`` en la cantera (local): de (100, 100) a (300, 300), dentro de su perímetro."""
COLUMNS = (("nombre", "TEXT"), ("orden", "INTEGER"), ("papel", "TEXT"), ("cuenta", "INTEGER"), ("resto", "INTEGER"), ("nota", "DOUBLE"))
"""Los campos de una capa de marcas de prueba (el último no es un dato de la operación)."""
RULES = {"dilation_m": 10.0, "extension_m": 10.0, "min_width_m": 5.0, "min_area_m2": 100.0, "simplify_m": 2.0}
"""Las reglas de prueba (HIPÓTESIS; ninguna es un valor del producto)."""
FIELDS = {"name_field": "nombre", "order_field": "orden", "role_field": "papel", "counts_field": "cuenta", "rest_field": "resto"}


def ring_of(local: np.ndarray) -> np.ndarray:
    """El anillo local de ``plan_data`` como anillo absoluto cerrado en la cantera."""
    return pp.closed(pp.absolute(local, SHIFT))


def polygon_entity(local: np.ndarray) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((ring_of(local),),)


def five_polygons() -> list[tuple[Any, ...]]:
    """Las cinco marcas de CE-022-01 como polígonos: cuatro cuadrados de 60 m en las esquinas y un cuadrado de 20 m central con el papel «resto» (una capa solo tiene una clase de geometría)."""
    items = [(polygon_entity(mark.parts[0]), mark.name, mark.order, mark.role, int(mark.counts), int(mark.rest), 0.5) for mark in pdata.marks_five() if mark.kind == "polygon"]
    items.append((polygon_entity(pdata.rect_ring(90.0, 90.0, 110.0, 110.0)), "Resto", 5, "restauración", 1, 1, 0.5))
    return items


def marks_layer(name: str, kind: str, items: list[tuple[Any, ...]], columns: tuple[tuple[str, str], ...] = COLUMNS) -> Any:
    """Una capa de marcas con ``items`` (geometría de la entidad, y el valor de cada campo)."""
    return pp.Layer(name, kind, tuple(item[0] for item in items), columns, tuple(tuple(item[1:]) for item in items))


def feature_layer(kind: str, entities: list[Any], rows: list[tuple[Any, ...]], columns: tuple[tuple[str, str], ...] = COLUMNS) -> Any:
    """Una ``FeatureLayer`` de ``gis.vector`` en memoria (sin proyecto), con los campos en minúscula como columna."""
    cols = tuple(gis_vector.FieldColumn(name, name.lower(), sql) for name, sql in columns)
    values = {col.column: tuple(row[index] for row in rows) for index, col in enumerate(cols)}
    return gis_vector.FeatureLayer(kind, tuple(range(1, len(entities) + 1)), tuple(entities), cols, values)


def request_of(**changes: Any) -> Any:
    base = dict(code="fases", layer="gis_fea_marcas_f", **FIELDS)
    base.update(changes)
    return store.PhasesRequest(**base)


# --- Sin proyecto ----------------------------------------------------------------------------------------------------------------------


class ReadTest(unittest.TestCase):
    """Una capa de entidades como marcas o como fases dibujadas, sin proyecto."""

    def squares(self) -> Any:
        return feature_layer("polygon", [polygon_entity(pdata.rect_ring(10.0, 10.0, 70.0, 70.0)), polygon_entity(pdata.rect_ring(130.0, 10.0, 190.0, 70.0))],
                             [("Norte", 2, "explotación", 1, 0, 9.0), ("Sur", 1, "acopio", 0, 1, 8.0)])

    def test_the_fields_the_person_chooses_are_the_name_order_role_count_and_rest(self) -> None:
        """RF-022-01, RF-022-02: cada entidad de la capa es una marca con el nombre, el orden, el papel, «cuenta» y «es el resto» de los campos que elige la persona; el anillo cerrado
        de un GeoPackage se lee abierto, con las coordenadas absolutas float64 tal cual; la marca de «resto» y la que no cuenta salen marcadas."""
        marks = store.marks_of(self.squares(), request_of(), name="Marcas")
        self.assertEqual([(m.name, m.order, m.role, m.counts, m.rest, m.kind) for m in marks],
                         [("Norte", 2, "explotación", True, False, "polygon"), ("Sur", 1, "acopio", False, True, "polygon")])
        ring = marks[0].parts[0]
        self.assertEqual(ring.shape, (4, 2))
        self.assertTrue(np.array_equal(ring, pp.absolute(pdata.rect_ring(10.0, 10.0, 70.0, 70.0), SHIFT)))
        self.assertEqual(ring.dtype, np.float64)
        self.assertFalse(ring.flags.writeable)

    def test_without_the_optional_fields_the_marks_take_the_position_as_order(self) -> None:
        """RF-022-01, RF-022-02: sin campo de orden el orden es la posición de la entidad en la capa (1, 2…), sin papel el texto es vacío, todas cuentan y ninguna es el resto: nada se supone
        que la persona no haya dicho."""
        marks = store.marks_of(self.squares(), store.PhasesRequest("fases", "Marcas", "nombre"), name="Marcas")
        self.assertEqual([(m.name, m.order, m.role, m.counts, m.rest) for m in marks], [("Norte", 1, "", True, False), ("Sur", 2, "", True, False)])

    def test_a_missing_field_is_rejected_naming_the_layer_and_the_field(self) -> None:
        """RF-022-01, RF-022-29: si la capa no tiene el campo que se eligió (el de nombre, el de orden, el de papel, el de «cuenta» o el de «es el resto») se rechaza con
        ``res.phase_field_missing`` con la capa y el campo; sin escribir nada."""
        for field in FIELDS:
            with self.subTest(field=field), self.assertRaises(messages.ResError) as caught:
                store.marks_of(self.squares(), request_of(**{field: "no_existe"}), name="Capa X")
            error = caught.exception
            self.assertEqual(error.code, "res.phase_field_missing")
            self.assertIn("Capa X", error.text)
            self.assertIn("no_existe", error.text)
            self.assertEqual(error.values["value"], "no_existe")
            self.assertEqual(error.field, field.removesuffix("_field"))

    def test_values_that_are_not_usable_are_rejected_naming_the_mark(self) -> None:
        """RF-022-01: un nombre en blanco, un orden sin valor o que no es un entero y un valor de «cuenta» que no se entiende se rechazan con ``res.phase_mark_invalid`` nombrando la entidad
        (su número), el campo y el valor."""
        square = polygon_entity(pdata.rect_ring(10.0, 10.0, 70.0, 70.0))
        cases = {
            "nombre": [(square, "  ", 1, "", 1, 0, 0.0)],
            "orden": [(square, "A", None, "", 1, 0, 0.0)],
            "orden_real": [(square, "A", 1.5, "", 1, 0, 0.0)],
            "cuenta": [(square, "A", 1, "", 7, 0, 0.0)],
        }
        for label, rows in cases.items():
            with self.subTest(label), self.assertRaises(messages.ResError) as caught:
                store.marks_of(feature_layer("polygon", [rows[0][0]], [rows[0][1:]]), request_of(), name="Marcas")
            self.assertEqual(caught.exception.code, "res.phase_mark_invalid")
            self.assertIn("1", caught.exception.text)
            self.assertIn("Marcas", caught.exception.text)

    def test_a_polygon_with_several_parts_is_rejected_and_points_and_lines_are_not(self) -> None:
        """RF-022-01, §8 de la spec (decisión de T26): **un polígono de marca es un solo polígono** (T05), así que una entidad de polígonos de **varias partes** se rechaza con
        ``res.phase_mark_multipart`` nombrando su número y cuántas partes tiene (se parte en una entidad por polígono y con su nombre); un punto de varias partes (un multipunto) y una línea de varias
        partes son **una** marca con todas sus partes."""
        two = (polygon_entity(pdata.rect_ring(10.0, 10.0, 70.0, 70.0))[0][0], polygon_entity(pdata.rect_ring(130.0, 10.0, 190.0, 70.0))[0][0])
        layer = feature_layer("polygon", [((two[0],), (two[1],))], [("Dos partes", 1, "", 1, 0, 0.0)])
        with self.assertRaises(messages.ResError) as caught:
            store.marks_of(layer, request_of(), name="Marcas")
        self.assertEqual(caught.exception.code, "res.phase_mark_multipart")
        self.assertIn("2", caught.exception.text)
        points = feature_layer("point", [((pp.absolute([(10.0, 10.0)], SHIFT),), (pp.absolute([(30.0, 40.0)], SHIFT),))], [("Puntos", 1, "", 1, 0, 0.0)])
        (marked,) = store.marks_of(points, request_of(), name="Puntos")
        self.assertEqual((marked.kind, len(marked.parts), marked.parts[0].shape), ("point", 2, (1, 2)))
        lines = feature_layer("line", [((pp.absolute([(0.0, 0.0), (50.0, 0.0)], SHIFT),), (pp.absolute([(0.0, 20.0), (50.0, 30.0), (80.0, 30.0)], SHIFT),))],
                              [("Líneas", 1, "", 1, 0, 0.0)])
        (traced,) = store.marks_of(lines, request_of(), name="Líneas")
        self.assertEqual((traced.kind, [part.shape for part in traced.parts]), ("line", [(2, 2), (3, 2)]))

    def test_an_empty_layer_is_rejected(self) -> None:
        """RF-022-01, §8: una capa de marcas sin ninguna entidad se rechaza con ``res.phase_layer_empty`` nombrando la capa (no hay nada que repartir)."""
        with self.assertRaises(messages.ResError) as caught:
            store.marks_of(feature_layer("polygon", [], []), request_of(), name="Vacía")
        self.assertEqual(caught.exception.code, "res.phase_layer_empty")
        self.assertIn("Vacía", caught.exception.text)

    def test_the_hash_of_the_marks_follows_the_geometry_and_the_five_data_fields_only(self) -> None:
        """RF-022-01 y plan 022 §5.2.1: el hash de las marcas cambia con la geometría y con el nombre, el orden, el papel, «cuenta» y «es el resto» (son datos de la operación) y **no** con
        otro campo ni con el orden de las filas de la capa; es el mismo para los mismos datos."""
        first = store.marks_of(self.squares(), request_of(), name="M")
        digest = store.marks_sha256(first)
        self.assertEqual(len(digest), 64)
        self.assertEqual(store.marks_sha256(store.marks_of(self.squares(), request_of(), name="M")), digest)
        self.assertEqual(store.marks_sha256(first[::-1]), digest)
        other_note = feature_layer("polygon", [polygon_entity(pdata.rect_ring(10.0, 10.0, 70.0, 70.0)), polygon_entity(pdata.rect_ring(130.0, 10.0, 190.0, 70.0))],
                                   [("Norte", 2, "explotación", 1, 0, 99.0), ("Sur", 1, "acopio", 0, 1, 77.0)])
        self.assertEqual(store.marks_sha256(store.marks_of(other_note, request_of(), name="M")), digest)
        for label, rows, shape in (
            ("nombre", [("Nórte", 2, "explotación", 1, 0, 9.0), ("Sur", 1, "acopio", 0, 1, 8.0)], (10.0, 70.0)),
            ("orden", [("Norte", 3, "explotación", 1, 0, 9.0), ("Sur", 1, "acopio", 0, 1, 8.0)], (10.0, 70.0)),
            ("papel", [("Norte", 2, "restauración", 1, 0, 9.0), ("Sur", 1, "acopio", 0, 1, 8.0)], (10.0, 70.0)),
            ("cuenta", [("Norte", 2, "explotación", 0, 0, 9.0), ("Sur", 1, "acopio", 0, 1, 8.0)], (10.0, 70.0)),
            ("resto", [("Norte", 2, "explotación", 1, 1, 9.0), ("Sur", 1, "acopio", 0, 1, 8.0)], (10.0, 70.0)),
            ("geometría", [("Norte", 2, "explotación", 1, 0, 9.0), ("Sur", 1, "acopio", 0, 1, 8.0)], (10.0, 70.1)),
        ):
            changed = feature_layer("polygon", [polygon_entity(pdata.rect_ring(10.0, 10.0, shape[1], 70.0)), polygon_entity(pdata.rect_ring(130.0, 10.0, 190.0, 70.0))], rows)
            with self.subTest(label):
                self.assertNotEqual(store.marks_sha256(store.marks_of(changed, request_of(), name="M")), digest)

    def test_a_drawn_layer_is_read_as_phases_with_several_parts_and_the_area_field(self) -> None:
        """RF-022-04, RF-022-05: una capa de fases dibujada son polígonos con su nombre (y, si lo trae, el campo de área, que es el valor tal como está en la capa): una fase de varias partes
        se admite (todas son suyas); una capa que no es de polígonos o sin entidades se rechaza con ``res.phase_layer_kind`` o ``res.phase_layer_empty``."""
        drawn = pdata.drawn_layer()
        entities = [polygon_entity(phase.ring) for phase in drawn.phases]
        entities[0] = (*entities[0], (ring_of(pdata.rect_ring(150.0, 150.0, 160.0, 160.0)),))
        rows = [(phase.name, number, "explotación", 1, 0, phase.area_field_m2) for number, phase in enumerate(drawn.phases, start=1)]
        layer = feature_layer("polygon", entities, rows)
        found = store.drawn_of(layer, request_of(mode="check", area_field="nota"), name="Dibujada")
        self.assertEqual([phase.name for phase in found], ["A", "B", "C", "D"])
        self.assertEqual([len(phase.polygons) for phase in found], [2, 1, 1, 1])
        self.assertEqual(found[1].area_field_m2, pdata.STALE_AREA_M2)
        self.assertEqual(found[0].spec.order, 1)
        self.assertIsNone(store.drawn_of(layer, request_of(mode="check"), name="Dibujada")[1].area_field_m2)
        for bad in (feature_layer("point", [((pp.absolute([(1.0, 1.0)], SHIFT),),)], [("P", 1, "", 1, 0, 0.0)]), feature_layer("polygon", [], [])):
            with self.subTest(kind=bad.kind), self.assertRaises(messages.ResError) as caught:
                store.drawn_of(bad, request_of(mode="check"), name="Dibujada")
            self.assertEqual(caught.exception.code, "res.phase_layer_kind" if bad.kind == "point" else "res.phase_layer_empty")


# --- Con proyecto ----------------------------------------------------------------------------------------------------------------------


class StoreTest(qfx.QuarryProjectCase):
    """Preparar y calcular con el proyecto de la cantera (rejilla de 2 m, V01 con sus máscaras compiladas y V02 sin compilar): lo que se lee, lo que se rechaza y el cálculo por pasos sin escribir."""

    STEP_M = qfx.COARSE_STEP_M
    ENCLOSURE = "gis_fea_recinto_f"
    MARKS = "gis_fea_marcas_f"
    DRAWN = "gis_fea_dibujada_f"

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.res_registered())
        core_params.register_definitions(params.PLAN_DEFINITIONS)
        core_params.register_families(params.PLAN_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "res")
        cls.declare_rules("fases", RULES)
        pp.write_layer(cls.project, cls.clock, pp.Layer(cls.ENCLOSURE, "polygon", (polygon_entity(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("Recinto",),)))
        pp.write_layer(cls.project, cls.clock, marks_layer(cls.MARKS, "polygon", five_polygons()))
        drawn = pdata.drawn_layer()
        pp.write_layer(cls.project, cls.clock, marks_layer(cls.DRAWN, "polygon", [
            (polygon_entity(phase.ring), phase.name, number, "explotación", 1, 0, phase.area_field_m2) for number, phase in enumerate(drawn.phases, start=1)]))
        cls.snapshot()

    @classmethod
    def snapshot(cls) -> None:
        """La huella de la carpeta del proyecto **ahora**: lo que ``assertUntouched`` compara (cada prueba parte de la de ``setUp`` y la renueva tras lo que ella misma escribe)."""
        cls.base = pp.project_digest(cls.root)

    def write(self, layer: Any, **kwargs: Any) -> None:
        pp.write_layer(self.project, self.clock, layer, **kwargs)
        self.snapshot()

    @classmethod
    def declare_rules(cls, code: str, values: dict[str, float], version: Any = None) -> None:
        target = cls.v1 if version is None else version
        parameters = core_params.ParameterStore(cls.project)
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            for name, value in values.items():
                parameters.create(conn, params.phase_key(code, name), value, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de las fases", version=target.code)
        cls.snapshot()

    # --- Ayudas ----------------------------------------------------------------------------------------------------------------

    def prepare(self, **changes: Any) -> Any:
        base: dict[str, Any] = dict(enclosure_layer=self.ENCLOSURE)
        base.update(changes)
        return store.prepare_phases(self.project, request_of(**base), version=self.v1.code)

    def run_all(self, prepared: Any, budget_s: float = 0.05) -> tuple[Any, list[Any]]:
        steps = list(store.calculate_steps(prepared, budget_s=budget_s))
        result = steps[-1].result
        self.assertIsInstance(result, store.PhasesCalculation)
        return result, steps

    def operations(self) -> int:
        return self.query("SELECT COUNT(*) FROM gb_operation")[0][0]

    def assertUntouched(self) -> None:  # noqa: N802
        """Ni una operación, ni un parámetro, ni una fila, ni un fichero: la huella de toda la carpeta del proyecto es la de antes."""
        self.assertEqual(pp.project_digest(self.root), self.base)

    # --- Lo que se lee ---------------------------------------------------------------------------------------------------------

    def test_prepare_reads_the_marks_the_enclosure_and_the_rules_with_their_type(self) -> None:
        """RF-022-01, RF-022-02, RF-009-24: preparar lee del proyecto la capa de marcas con los campos elegidos, el recinto (un polígono que se elige), las reglas de la versión **resueltas con su tipo,
        su unidad y su ámbito** (HIPÓTESIS de la versión) y el paso de la rejilla del proyecto, que es el de la malla si ``step_m`` no tiene valor (ADOPTADO, «algoritmo»); sin escribir nada."""
        prepared = self.prepare()
        self.assertEqual(prepared.job.code, "fases")
        self.assertEqual(prepared.job.layer, self.MARKS)
        self.assertEqual([(m.name, m.order, m.counts, m.rest, m.kind) for m in prepared.job.ordered],
                         [("F1", 1, True, False, "polygon"), ("F2", 2, True, False, "polygon"), ("F3", 3, True, False, "polygon"), ("F4", 4, True, False, "polygon"),
                          ("Resto", 5, True, True, "polygon")])
        self.assertEqual(prepared.step_m, 2.0)
        self.assertEqual(prepared.job.step_m, 2.0)
        self.assertEqual(prepared.rules, model.PhaseRules(dilation_m=10.0, extension_m=10.0, min_width_m=5.0, min_area_m2=100.0, simplify_m=2.0, step_m=2.0))
        for name, value in RULES.items():
            found = prepared.values[params.phase_key("fases", name)]
            self.assertEqual((found.value, found.kind, found.origin), (value, "HIPÓTESIS", "version"))
        step = prepared.values[params.phase_key("fases", "step_m")]
        self.assertEqual((step.value, step.kind, step.origin, step.unit), (2.0, "ADOPTADO", "algorithm", "m"))
        self.assertEqual(prepared.values[params.REPORT_TOLERANCE].value, 0.01)
        self.assertEqual(prepared.tolerance_m2, 0.01)
        self.assertEqual(len(prepared.enclosure), 1)
        self.assertEqual(polygons.Polygon, type(prepared.enclosure[0]))
        self.assertEqual(prepared.enclosure_source, self.ENCLOSURE)
        self.assertEqual(prepared.version.code, self.v1.code)
        self.assertEqual(prepared.crs_epsg, 25830)
        self.assertUntouched()

    def test_prepare_registers_the_content_hash_of_the_marks_and_the_enclosure(self) -> None:
        """RF-022-01 y plan 022 §5.2.1: los datos de entrada llevan su hash de contenido (las marcas y el recinto, para la operación de la T27): son los de las marcas y del recinto leídos, y
        los mismos si se vuelve a preparar."""
        prepared = self.prepare()
        again = self.prepare()
        self.assertEqual(prepared.sha256, again.sha256)
        self.assertEqual(set(prepared.sha256), {"marks", "enclosure"})
        self.assertEqual(prepared.sha256["marks"], store.marks_sha256(prepared.job.marks))
        self.assertEqual(prepared.sha256["enclosure"], store.enclosure_sha256(prepared.enclosure))
        self.assertNotEqual(prepared.sha256["marks"], prepared.sha256["enclosure"])

    def test_a_step_with_a_value_wins_over_the_grid_of_the_project(self) -> None:
        """RF-022-01, P-4: si ``res.phases.{c}.step_m`` tiene valor (en la versión) la malla usa ese; si no, el paso de la rejilla del proyecto; el valor se guarda con su ámbito."""
        self.declare_rules("fases_paso", {**RULES, "step_m": 4.0})
        prepared = self.prepare(code="fases_paso")
        self.assertEqual((prepared.step_m, prepared.job.step_m, prepared.rules.step_m), (4.0, 4.0, 4.0))
        found = prepared.values[params.phase_key("fases_paso", "step_m")]
        self.assertEqual((found.value, found.origin), (4.0, "version"))
        self.assertEqual(self.prepare().step_m, 2.0)

    def test_the_report_threshold_is_a_project_value_with_its_default(self) -> None:
        """RF-022-04, D-6: el umbral de informe es el del proyecto (0,01 m², ADOPTADO «sin confirmar»); sin valor en el proyecto se lee el de la definición, sin crear ninguna fila."""
        prepared = self.prepare()
        found = prepared.values[params.REPORT_TOLERANCE]
        self.assertEqual((found.value, found.kind, found.origin, found.unit), (0.01, "ADOPTADO", "default", "m2"))
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_parameter WHERE key = ?", params.REPORT_TOLERANCE)[0][0], 0)

    # --- Lo que se rechaza -----------------------------------------------------------------------------------------------------

    def test_a_rule_without_a_value_is_rejected_naming_its_key(self) -> None:
        """RF-022-02, D-6: una regla sin valor (no hay valor por defecto) se rechaza con ``res.phase_param_missing`` con la **clave** de la regla y el código de la partición, antes de
        calcular y sin escribir nada: sin ninguna, y con todas menos el área mínima."""
        self.declare_rules("sin_area", {name: value for name, value in RULES.items() if name != "min_area_m2"})
        for code, key in (("sin_nada", "dilation_m"), ("sin_area", "min_area_m2")):
            with self.subTest(code=code), self.assertRaises(messages.ResError) as caught:
                self.prepare(code=code)
            self.assertEqual(caught.exception.code, "res.phase_param_missing")
            self.assertIn(params.phase_key(code, key), caught.exception.text)
            self.assertEqual(caught.exception.values["value"], params.phase_key(code, key))
        self.assertUntouched()

    def test_a_layer_in_another_crs_is_rejected_naming_it(self) -> None:
        """RF-022-01, principio 6: una capa de marcas o un recinto cuyo CRS no es el del proyecto se rechazan con ``res.phase_crs_mismatch`` **nombrando la capa** y los dos CRS: nunca un
        supuesto silencioso."""
        marks = [(polygon_entity(pdata.rect_ring(10.0, 10.0, 70.0, 70.0)), "A", 1, "", 1, 1, 0.0)]
        self.write(marks_layer("gis_fea_marcas_ajena", "polygon", marks), declared_epsg=25829)
        self.write(pp.Layer("gis_fea_recinto_ajeno", "polygon", (polygon_entity(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("R",),)),
                       declared_epsg=4326)
        before = pp.project_digest(self.root)
        with self.assertRaises(messages.ResError) as caught:
            self.prepare(layer="gis_fea_marcas_ajena")
        self.assertEqual(caught.exception.code, "res.phase_crs_mismatch")
        self.assertIn("gis_fea_marcas_ajena", caught.exception.text)
        self.assertIn("25829", caught.exception.text)
        self.assertIn("25830", caught.exception.text)
        with self.assertRaises(messages.ResError) as caught:
            self.prepare(enclosure_layer="gis_fea_recinto_ajeno")
        self.assertEqual(caught.exception.code, "res.phase_crs_mismatch")
        self.assertIn("gis_fea_recinto_ajeno", caught.exception.text)
        self.assertIn("4326", caught.exception.text)
        self.assertEqual(pp.project_digest(self.root), before)

    def test_layer_problems_are_rejected_before_calculating(self) -> None:
        """RF-022-01, RF-022-03: una capa vacía, sin el campo de nombre, con dos fases del mismo nombre o con más de una «resto» se rechazan antes de calcular, cada una con su código
        (``res.phase_layer_empty``, ``res.phase_field_missing``, ``res.phase_name_duplicate``, ``res.phase_rest_many``), la capa y el valor, y sin escribir nada."""
        square = polygon_entity(pdata.rect_ring(10.0, 10.0, 70.0, 70.0))
        other = polygon_entity(pdata.rect_ring(130.0, 10.0, 190.0, 70.0))
        self.write(marks_layer("gis_fea_marcas_vacia", "polygon", []))
        self.write(marks_layer("gis_fea_marcas_iguales", "polygon", [(square, "A", 1, "", 1, 0, 0.0), (other, "A", 2, "", 1, 0, 0.0)]))
        self.write(marks_layer("gis_fea_marcas_dos_resto", "polygon", [(square, "A", 1, "", 1, 1, 0.0), (other, "B", 2, "", 1, 1, 0.0)]))
        before = pp.project_digest(self.root)
        for layer, changes, code, text in (
            ("gis_fea_marcas_vacia", {}, "res.phase_layer_empty", "gis_fea_marcas_vacia"),
            (self.MARKS, {"name_field": "no_existe"}, "res.phase_field_missing", "no_existe"),
            ("gis_fea_marcas_iguales", {}, "res.phase_name_duplicate", "A"),
            ("gis_fea_marcas_dos_resto", {}, "res.phase_rest_many", "A, B"),
        ):
            with self.subTest(code=code), self.assertRaises(messages.ResError) as caught:
                self.prepare(layer=layer, **changes)
            self.assertEqual(caught.exception.code, code)
            self.assertIn(text, caught.exception.text)
        self.assertEqual(pp.project_digest(self.root), before)

    def test_a_missing_layer_and_a_missing_version_are_rejected(self) -> None:
        """RF-022-01, RF-009-21: una capa que el proyecto no tiene se rechaza (``gis.dataset_unknown``, con su nombre); sin versión, ``core.version_required`` (crear fases es de una versión
        editable); una versión que no existe, ``core.version_unknown``; sin escribir nada."""
        for call, kind, code in (
            (lambda: self.prepare(layer="gis_fea_no_esta"), Exception, "gis.dataset_unknown"),
            (lambda: store.prepare_phases(self.project, request_of(enclosure_layer=self.ENCLOSURE), version=None), versions_error.VersionError, "core.version_required"),
            (lambda: store.prepare_phases(self.project, request_of(enclosure_layer=self.ENCLOSURE), version="no_hay"), versions_error.VersionError, "core.version_unknown"),
        ):
            with self.subTest(code=code), self.assertRaises(kind) as caught:
                call()
            self.assertEqual(getattr(caught.exception, "code", None), code)
        self.assertUntouched()

    # --- El recinto de la 012 --------------------------------------------------------------------------------------------------

    def test_the_default_enclosure_is_the_action_perimeter_inside_the_legal_limit(self) -> None:
        """RF-022-01, ADR-0028, plan 022 §5.2.1: sin elegir un polígono, el recinto es el **perímetro de actuación ∩ el límite legal** compilados en la versión (de (40, 60) a (360, 340) de
        la cantera: 320 × 280 = 89.600 m²), con su hash; V02, sin máscaras compiladas, se rechaza con la orden de compilar (``core.constraint_masks_missing``)."""
        prepared = store.prepare_phases(self.project, request_of(), version=self.v1.code)
        self.assertEqual(prepared.enclosure_source, "limits")
        area = math.fsum(vector.phase_metrics([part.rings])[0] for part in prepared.enclosure)
        self.assertAlmostEqual(area, 89600.0, delta=1e-6)
        low = np.min([ring.min(axis=0) for part in prepared.enclosure for ring in part.rings], axis=0) - np.asarray(cfx.BASE)
        high = np.max([ring.max(axis=0) for part in prepared.enclosure for ring in part.rings], axis=0) - np.asarray(cfx.BASE)
        self.assertEqual((low.tolist(), high.tolist()), ([40.0, 60.0], [360.0, 340.0]))
        self.assertEqual(prepared.sha256["enclosure"], store.enclosure_sha256(prepared.enclosure))
        with self.assertRaises(Exception) as caught:
            store.prepare_phases(self.project, request_of(), version=self.v2.code)
        self.assertEqual(getattr(caught.exception, "code", None), "core.constraint_masks_missing")
        self.assertUntouched()

    # --- Calcular por pasos ----------------------------------------------------------------------------------------------------

    def test_five_marks_of_the_project_give_the_same_partition_as_without_a_project(self) -> None:
        """RF-022-01, CE-022-01: las cinco marcas de la capa del proyecto dan la misma partición que ``phases_*`` sin proyecto con las mismas marcas y reglas (mismas áreas, bit a bit), con
        Σ áreas = recinto (≤ 10⁻⁹), ningún hallazgo que sea un error y ``creatable``; el resumen lleva el número de fases, sus áreas, perímetros y vértices; sin escribir nada."""
        calc, steps = self.run_all(self.prepare())
        self.assertTrue(calc.creatable)
        self.assertEqual([line.name for line in calc.phases], ["F1", "F2", "F3", "F4", "Resto"])
        direct = self.direct_partition()
        self.assertEqual([phase.name for phase in direct.phases], [line.name for line in calc.phases])
        for line, phase in zip(calc.phases, direct.phases, strict=True):
            self.assertEqual(line.area_m2, vector.phase_metrics(phase.polygons)[0], line.name)
        enclosure_area = 40000.0
        self.assertLessEqual(abs(calc.area_m2 - enclosure_area) / enclosure_area, 1e-9)
        self.assertLessEqual(abs(calc.enclosure_area_m2 - enclosure_area) / enclosure_area, 1e-12)
        self.assertEqual(sum(line.vertices for line in calc.phases), len(calc.rows))
        self.assertTrue(all(line.perimeter_m > 0.0 and line.vertices >= 4 for line in calc.phases))
        self.assertFalse(any(finding.blocking for finding in calc.findings))
        self.assertGreater(len(steps), 3)
        self.assertEqual(steps[-1].done, steps[-1].total)
        self.assertEqual([step.done for step in steps], sorted(step.done for step in steps))
        self.assertUntouched()

    def direct_partition(self) -> Any:
        """La partición de las mismas marcas sin proyecto: sus arrays abiertos de ``plan_data`` con el desplazamiento, el recinto como polígono y las reglas con el paso de la malla del proyecto."""
        marks = [model.PhaseMark(name, order, role, True, rest, "polygon", (pp.absolute(ring, SHIFT),))
                 for name, order, role, rest, ring in (
                     [(mark.name, mark.order, mark.role, False, mark.parts[0]) for mark in pdata.marks_five() if mark.kind == "polygon"]
                     + [("Resto", 5, "restauración", True, pdata.rect_ring(90.0, 90.0, 110.0, 110.0))])]
        enclosure = (polygons.Polygon(1, "", (pp.absolute(pdata.enclosure_200(), SHIFT),)),)
        rule_set = model.PhaseRules(**RULES, step_m=2.0)
        job = model.PhasesJob("fases", "Marcas", enclosure, tuple(marks), rule_set, 2.0)
        assignment = list(rules.assign_steps(job))[-1].result
        partition = list(vector.vectorize_steps(assignment, enclosure, rules=rule_set))[-1].result
        from_topology = import_geoblender("reserves.phases_topology")
        topology = list(from_topology.topology_steps(partition, enclosure))[-1].result
        return list(from_topology.simplify_steps(topology, RULES["simplify_m"]))[-1].result.partition

    def test_simplification_is_applied_only_with_a_value_and_reports_the_area_it_changes(self) -> None:
        """RF-022-06, RF-022-01: con ``simplify_m`` el resumen da el área que gana o pierde cada fase (m² y %: la suma, 0), los vértices bajan y la partición sigue sin huecos ni solapes; sin
        ``simplify_m`` no se simplifica (sin informe de ganancias) y los vértices son los del vectorizado."""
        calc, _steps = self.run_all(self.prepare())
        self.assertTrue(calc.simplified)
        self.assertTrue(all(line.gain_m2 is not None and line.gain_pct is not None for line in calc.phases))
        self.assertAlmostEqual(math.fsum(line.gain_m2 for line in calc.phases), 0.0, delta=1e-9)
        self.declare_rules("sin_simplificar", {name: value for name, value in RULES.items() if name != "simplify_m"})
        plain, _ = self.run_all(self.prepare(code="sin_simplificar"))
        self.assertFalse(plain.simplified)
        self.assertTrue(all(line.gain_m2 is None for line in plain.phases))
        self.assertLessEqual(sum(line.vertices for line in calc.phases), sum(line.vertices for line in plain.phases))
        self.assertLessEqual(abs(plain.area_m2 - 40000.0) / 40000.0, 1e-9)

    def test_what_is_not_assigned_without_a_rest_phase_is_a_finding_and_nothing_is_created(self) -> None:
        """RF-022-01, RF-022-03: sin ninguna fase «resto» lo no asignado es un hallazgo ``res.phase_unassigned`` (área y lugar), **no hay partición** (``creatable`` es falso, ``partition``
        es ``None``) y el resumen lo lista; con un aviso de marca fuera del recinto además, nombrándola."""
        items = [item for item in five_polygons() if item[1] != "Resto"]
        far = polygon_entity(pdata.rect_ring(1000.0, 1000.0, 1040.0, 1040.0))
        items.append((far, "Lejos", 6, "acopio", 1, 0, 0.0))
        self.write(marks_layer("gis_fea_marcas_sin_resto", "polygon", items))
        self.declare_rules("sin_resto", {**RULES, "dilation_m": 0.0, "extension_m": 0.0})
        calc, _steps = self.run_all(self.prepare(layer="gis_fea_marcas_sin_resto", code="sin_resto"))
        codes = [finding.code for finding in calc.findings]
        self.assertIn("res.phase_unassigned", codes)
        self.assertIn("res.phase_mark_outside", codes)
        self.assertFalse(calc.creatable)
        self.assertIsNone(calc.partition)
        outside = next(finding for finding in calc.findings if finding.code == "res.phase_mark_outside")
        self.assertIn("Lejos", outside.text())
        self.assertIn("gis_fea_marcas_sin_resto", outside.text())
        self.assertTrue(any("Lejos" in text for text in calc.warnings()))
        self.assertTrue(calc.warnings("en"))
        self.assertUntouched()

    def test_the_marks_layer_is_not_changed(self) -> None:
        """RF-022-01 y principio 7: la capa de marcas, la del recinto y la de fases dibujadas no cambian (el hash de sus filas, antes y después de preparar y calcular), y las entradas leídas
        son copias de solo lectura."""
        before = {name: pp.table_digest(self.project, name) for name in (self.MARKS, self.ENCLOSURE, self.DRAWN)}
        prepared = self.prepare()
        self.run_all(prepared)
        self.run_all(self.prepare(layer=self.DRAWN, mode="repair"))
        self.assertEqual({name: pp.table_digest(self.project, name) for name in before}, before)
        self.assertTrue(all(not part.flags.writeable for mark in prepared.job.marks for part in mark.parts))
        self.assertUntouched()

    def test_closing_the_steps_halfway_leaves_nothing_in_the_project(self) -> None:
        """RF-022-29, RF-011-25: cerrar el generador de pasos a mitad (Esc) no deja nada en el proyecto —ni una operación, ni una fila, ni un parámetro, ni un fichero—: la huella de la carpeta
        es la misma tras cerrar en el primer paso, a mitad y casi al final, y la pasada siguiente es entera y da lo mismo."""
        prepared = self.prepare()
        total = len(list(store.calculate_steps(prepared, budget_s=1e-6)))
        self.assertGreater(total, 6)
        full, _ = self.run_all(prepared)
        operations = self.operations()
        for stop in (1, total // 2, total - 1):
            with self.subTest(stop=stop):
                steps = store.calculate_steps(prepared, budget_s=1e-6)
                for _ in range(stop):
                    next(steps)
                steps.close()
                self.assertUntouched()
                self.assertEqual(self.operations(), operations)
        again, _ = self.run_all(prepared)
        self.assertEqual([line.area_m2 for line in again.phases], [line.area_m2 for line in full.phases])

    def test_the_calculation_is_deterministic_bit_by_bit(self) -> None:
        """RF-022-01, RNF-022-04: dos cálculos con las mismas entradas dan las mismas áreas, perímetros, vértices (con su número y sus X e Y) y hallazgos, bit a bit."""
        first, _ = self.run_all(self.prepare())
        second, _ = self.run_all(self.prepare())
        self.assertEqual([(line.name, line.area_m2, line.perimeter_m, line.vertices, line.gain_m2) for line in first.phases],
                         [(line.name, line.area_m2, line.perimeter_m, line.vertices, line.gain_m2) for line in second.phases])
        self.assertEqual(first.rows, second.rows)
        self.assertEqual([finding.code for finding in first.findings], [finding.code for finding in second.findings])

    def test_the_summary_says_how_many_phases_and_their_areas(self) -> None:
        """RF-022-01, RF-022-07, UI-09: el resumen en español (y en inglés) dice el número de fases, el área del recinto y, por fase, su área en m² y ha, su perímetro y sus vértices; las cifras
        salen de la geometría."""
        calc, _ = self.run_all(self.prepare())
        lines = calc.lines()
        self.assertTrue(any("5" in line for line in lines[:1]), lines)
        for line in calc.phases:
            self.assertTrue(any(line.name in text for text in lines), line.name)
        self.assertEqual(len(calc.lines("en")), len(lines))
        self.assertNotEqual(calc.lines("en"), lines)

    # --- Comprobar y reparar una capa dibujada --------------------------------------------------------------------------------

    def test_checking_a_drawn_layer_gives_the_findings_of_ce_022_02_without_writing(self) -> None:
        """RF-022-04, CE-022-02: comprobar la capa dibujada del proyecto da el hueco de 4,5 m², el solape de 2,5 m² y el campo de área viejo (±0,01 m², con su lugar y sus fases) y nada más;
        no hace falta una versión editable (ni versión), no cambia la capa ni escribe nada."""
        before = pp.table_digest(self.project, self.DRAWN)
        for version in (self.v1.code, None):
            prepared = store.prepare_phases(self.project, request_of(layer=self.DRAWN, mode="check", area_field="nota", enclosure_layer=self.ENCLOSURE), version=version)
            self.assertEqual(prepared.job, None)
            self.assertEqual(len(prepared.drawn), 4)
            calc, _ = self.run_all(prepared)
            self.assertFalse(calc.creatable)
            self.assertIsNone(calc.partition)
            by_code = {finding.code: finding for finding in calc.findings}
            self.assertEqual(sorted(by_code), ["res.phase_area_stale", "res.phase_gap", "res.phase_overlap"])
            self.assertAlmostEqual(by_code["res.phase_gap"].area_m2, pdata.HOLE_M2, delta=0.01)
            self.assertAlmostEqual(by_code["res.phase_overlap"].area_m2, pdata.OVERLAP_M2, delta=0.01)
            self.assertEqual(by_code["res.phase_area_stale"].phase, "B")
            self.assertEqual({by_code["res.phase_overlap"].phase, by_code["res.phase_overlap"].other}, {"C", "D"})
            self.assertEqual(len(calc.findings), 3)
        self.assertEqual(pp.table_digest(self.project, self.DRAWN), before)
        self.assertUntouched()

    def test_repairing_a_drawn_layer_gives_a_new_partition_with_the_area_each_phase_gains(self) -> None:
        """RF-022-05, CE-022-02: reparar la capa dibujada del proyecto da una partición **nueva** sin el hueco ni el solape (Σ áreas = recinto, ≤ 10⁻⁹), con el informe del área que gana o pierde
        cada fase (A +4,50 m², D −2,50 m²) y los vértices numerados, sin simplificar la geometría dibujada; la capa de entrada no cambia ni se escribe nada; sí exige una versión editable."""
        before = pp.table_digest(self.project, self.DRAWN)
        calc, _ = self.run_all(self.prepare(layer=self.DRAWN, mode="repair", area_field="nota"))
        self.assertTrue(calc.creatable)
        self.assertFalse(calc.simplified)
        self.assertLessEqual(abs(calc.area_m2 - 40000.0) / 40000.0, 1e-9)
        gains = {line.name: line.gain_m2 for line in calc.phases}
        self.assertAlmostEqual(gains["A"], pdata.HOLE_M2, delta=0.01)
        self.assertAlmostEqual(gains["D"], -pdata.OVERLAP_M2, delta=0.01)
        self.assertAlmostEqual(gains["B"], 0.0, delta=1e-9)
        self.assertTrue(all(line.vertices >= 4 for line in calc.phases))
        self.assertEqual(calc.partition.step_m, None)
        self.assertEqual(pp.table_digest(self.project, self.DRAWN), before)
        with self.assertRaises(versions_error.VersionError) as caught:
            store.prepare_phases(self.project, request_of(layer=self.DRAWN, mode="repair", enclosure_layer=self.ENCLOSURE), version=None)
        self.assertEqual(caught.exception.code, "core.version_required")
        self.assertUntouched()

    # --- Rendimiento ---------------------------------------------------------------------------------------------------------

    def test_twenty_phases_over_forty_hectares_prepare_and_calculate_in_a_few_seconds_in_short_steps(self) -> None:
        """RF-022-29, RNF-022-01: preparar y calcular 20 fases sobre 40 ha con proyecto (malla de 2 m) cabe en **5 s** y cada paso en **0,2 s**: la barra de estado y Esc responden."""
        local = pdata.marks_twenty()
        items = [(polygon_entity_at(mark.parts[0]), mark.name, mark.order, mark.role, 1, 0, 0.0) for mark in local]
        self.write(marks_layer("gis_fea_marcas_20", "polygon", items))
        self.write(pp.Layer("gis_fea_recinto_40ha", "polygon", (polygon_entity_at(pdata.enclosure_40ha()),), (("nombre", "TEXT"),), (("R",),)))
        self.declare_rules("veinte", {"dilation_m": 20.0, "extension_m": 5.0, "min_width_m": 12.0, "min_area_m2": 600.0, "simplify_m": 2.0})
        started = time.perf_counter()
        prepared = store.prepare_phases(self.project, request_of(layer="gis_fea_marcas_20", code="veinte", enclosure_layer="gis_fea_recinto_40ha"), version=self.v1.code)
        prepare_s = time.perf_counter() - started
        stamps = [time.perf_counter()]
        steps = []
        for step in store.calculate_steps(prepared):
            now = time.perf_counter()
            stamps.append(now)
            steps.append(step)
        calc = steps[-1].result
        calculate_s = stamps[-1] - stamps[0]
        longest = max(b - a for a, b in zip(stamps, stamps[1:], strict=False))
        self.assertTrue(calc.creatable)
        self.assertEqual(len(calc.phases), 20)
        self.assertLessEqual(abs(calc.area_m2 - pdata.ENCLOSURE_40HA_M2) / pdata.ENCLOSURE_40HA_M2, 1e-9)
        self.assertLessEqual(prepare_s + calculate_s, 5.0, f"preparar {prepare_s:.2f} s y calcular {calculate_s:.2f} s")
        self.assertLessEqual(longest, 0.2, f"el paso más largo, {longest:.3f} s")
        print(f"\n[T26] 20 fases, 40 ha, malla de 2 m: preparar {prepare_s:.2f} s, calcular {calculate_s:.2f} s en {len(steps)} pasos (el más largo, {longest * 1000:.0f} ms)")


def polygon_entity_at(local: np.ndarray) -> tuple[tuple[np.ndarray, ...], ...]:
    """El anillo local de ``plan_data`` como entidad de la cantera **sin desplazar** (el recinto de 40 ha parte de su esquina)."""
    return ((pp.closed(pp.absolute(local)),),)


if __name__ == "__main__":
    unittest.main()
