# SPDX-License-Identifier: GPL-3.0-or-later
"""Crear las fases: la operación, sus capas del GeoPackage, sus cifras y sus parámetros, en una sola transacción (spec 022, T27; HU-022-1; RF-022-01, RF-022-07, RF-022-25;
plan 022 §2.1, §5.1, §5.2.2, §5.2.3 y §5.3.2; ADR-0034; ADR-0013, ADR-0025, ADR-0026).

Sobre el proyecto de la cantera de ``tests.support.quarry_fixtures`` (rejilla de 2 m, V01 con sus máscaras compiladas y V02 sin compilar) con las capas de ``tests.support.phases_project`` y los datos de
``tests.support.plan_data`` (las cinco marcas de CE-022-01 en un recinto de 200 m × 200 m, 40.000 m²). Lo que se comprueba: la operación ``res.phases`` y sus cifras CALCULADO con ámbito de fase; las
tres capas de salida (``res_phs_``, ``res_pvx_`` y ``res_pfn_``) con la geometría correcta, el área y el perímetro **de la geometría**, georreferenciadas en el CRS del proyecto y no editables a mano; el
código inmutable de la partición, correlativo por versión; **los parámetros se escriben antes de abrir la operación y en la misma transacción** (la trampa de §2.1); y que cancelar, no poder crear o
cambiar un parámetro no deja nada. La capa de la partición la lee la cubicación de la 011 sin cambios (``store.load_domain_layer``).
"""

from __future__ import annotations

import json
import math
import unittest
from typing import Any
from unittest import mock

import numpy as np

from tests.support import phases_project as pp
from tests.support import plan_data as pdata
from tests.support import quarry_fixtures as qfx
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered

store = import_geoblender("reserves.phases_store")
model = import_geoblender("reserves.phases_model")
vector = import_geoblender("reserves.phases_vector")
layer_mod = import_geoblender("reserves.phases_layer")
params = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
res_store = import_geoblender("reserves.store")
volumes = import_geoblender("reserves.volumes")
surfaces = import_geoblender("reserves.surfaces")
polygons = import_geoblender("reserves.polygons")
messages = import_geoblender("reserves.messages")
core_params = import_geoblender("core.params")
versions_store = import_geoblender("core.versions.store")
versions_model = import_geoblender("core.versions.model")
wkb = import_geoblender("core.gpkg.wkb")

SHIFT = (100.0, 100.0)
COLUMNS = (("nombre", "TEXT"), ("orden", "INTEGER"), ("papel", "TEXT"), ("cuenta", "INTEGER"), ("resto", "INTEGER"), ("nota", "DOUBLE"))
RULES = {"dilation_m": 10.0, "extension_m": 10.0, "min_width_m": 5.0, "min_area_m2": 100.0, "simplify_m": 2.0}
FIELDS = {"name_field": "nombre", "order_field": "orden", "role_field": "papel", "counts_field": "cuenta", "rest_field": "resto"}
ENCLOSURE_M2 = 40000.0


def polygon_entity(local: np.ndarray) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((pp.closed(pp.absolute(local, SHIFT)),),)


def five_polygons() -> list[tuple[Any, ...]]:
    """Las cinco marcas de CE-022-01 como polígonos: cuatro cuadrados de 60 m en las esquinas y un cuadrado de 20 m central con el papel «resto»."""
    items = [(polygon_entity(mark.parts[0]), mark.name, mark.order, mark.role, int(mark.counts), int(mark.rest), 0.5) for mark in pdata.marks_five() if mark.kind == "polygon"]
    items.append((polygon_entity(pdata.rect_ring(90.0, 90.0, 110.0, 110.0)), "Resto", 5, "restauración", 1, 1, 0.5))
    return items


def marks_layer(name: str, items: list[tuple[Any, ...]]) -> Any:
    return pp.Layer(name, "polygon", tuple(item[0] for item in items), COLUMNS, tuple(tuple(item[1:]) for item in items))


def request_of(code: str, **changes: Any) -> Any:
    base: dict[str, Any] = dict(code=code, layer="gis_fea_marcas_f", enclosure_layer="gis_fea_recinto_f", **FIELDS)
    base.update(changes)
    return store.PhasesRequest(**base)


def area_of(polygons: Any) -> tuple[float, float]:
    """El área y el perímetro de unos polígonos (lo leído de un GeoPackage: anillos cerrados), calculados aquí con la lazada y a mano, no con el código que se prueba."""
    area, length = 0.0, 0.0
    for rings in polygons:
        for ring in rings:
            ring = np.asarray(ring, dtype=np.float64)
            rel = ring - ring[0]
            area += 0.5 * float(np.sum(rel[:-1, 0] * rel[1:, 1] - rel[1:, 0] * rel[:-1, 1]))
            length += float(np.sum(np.hypot(*np.diff(ring, axis=0).T)))
    return area, length


class CreateTest(qfx.QuarryProjectCase):
    """Calcular y crear con el proyecto de la cantera: lo que se escribe, lo que se rechaza y lo que no deja nada."""

    STEP_M = qfx.COARSE_STEP_M
    ENCLOSURE = "gis_fea_recinto_f"
    MARKS = "gis_fea_marcas_f"
    DRAWN = "gis_fea_dibujada_f"
    serial = 0

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.res_registered())
        core_params.register_definitions(params.PLAN_DEFINITIONS)
        core_params.register_families(params.PLAN_FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "res")
        cls.enterClassContext(registered_figures())
        pp.write_layer(cls.project, cls.clock, pp.Layer(cls.ENCLOSURE, "polygon", (polygon_entity(pdata.enclosure_200()),), (("nombre", "TEXT"),), (("Recinto",),)))
        pp.write_layer(cls.project, cls.clock, marks_layer(cls.MARKS, five_polygons()))
        drawn = pdata.drawn_layer()
        pp.write_layer(cls.project, cls.clock, marks_layer(cls.DRAWN, [
            (polygon_entity(phase.ring), phase.name, number, "explotación", 1, 0, phase.area_field_m2) for number, phase in enumerate(drawn.phases, start=1)]))

    # --- Ayudas ----------------------------------------------------------------------------------------------------------------

    @classmethod
    def declare_rules(cls, code: str, values: dict[str, float], version: Any = None) -> None:
        target = cls.v1 if version is None else version
        parameters = core_params.ParameterStore(cls.project)
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            for name, value in values.items():
                parameters.create(conn, params.phase_key(code, name), value, kind="HIPÓTESIS", **fx.PARAMS_BY_HAND, reason="Prueba de las fases", version=target.code)

    def code(self) -> str:
        """Un código de partición nuevo en cada llamada (las pruebas comparten el proyecto), con sus reglas declaradas en V01."""
        type(self).serial += 1
        code = f"t{self.serial:02d}"
        self.declare_rules(code, RULES)
        return code

    def calculate(self, code: str, *, version: Any = None, **changes: Any) -> Any:
        target = self.v1 if version is None else version
        prepared = store.prepare_phases(self.project, request_of(code, **changes), version=target.code)
        return store.calculate(prepared)

    def create(self, calculation: Any, **kwargs: Any) -> Any:
        self.clock.advance(minutes=1)
        return store.create_phases(self.project, calculation, **kwargs)

    def made(self, **changes: Any) -> tuple[str, Any, Any]:
        """Una partición creada en V01: su código, el cálculo y lo creado."""
        code = self.code()
        calculation = self.calculate(code, **changes)
        return code, calculation, self.create(calculation)

    def state(self) -> tuple[Any, ...]:
        """Todo lo que una creación escribiría: filas de operaciones, parámetros, cifras y datos, las tablas del GeoPackage y los ficheros de la carpeta del proyecto."""
        counts = tuple(self.query(f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("gb_operation", "gb_operation_io", "gb_operation_param", "gb_parameter", "gb_figure", "gb_dataset"))
        tables = tuple(sorted(row[0] for row in self.query("SELECT name FROM sqlite_master WHERE type = 'table'")))
        files = tuple(sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*") if path.is_file()))
        return counts, tables, files

    def operation(self, uid: str) -> dict[str, Any]:
        (row,) = self.query("SELECT op_type, status, settings, message, revision_uid FROM gb_operation WHERE uid = ?", uid)
        return {"op_type": row[0], "status": row[1], "settings": json.loads(row[2]), "message": row[3], "revision_uid": row[4]}

    def figures_of(self, uid: str) -> list[tuple[Any, ...]]:
        return [(key, value, unit, kind, json.loads(scope) if scope else {}) for key, value, unit, kind, scope in self.query(
            "SELECT key, value, unit, kind, scope FROM gb_figure WHERE operation_uid = ? ORDER BY rowid", uid)]

    def read_rows(self, table: str, columns: str) -> list[tuple[Any, ...]]:
        return self.query(f'SELECT {columns} FROM "{table}" ORDER BY fid')

    def geometry(self, table: str) -> list[Any]:
        """Las geometrías decodificadas de ``table``, por ``fid``."""
        return [wkb.decode_geometry(bytes(blob)) for (blob,) in self.query(f'SELECT geom FROM "{table}" ORDER BY fid')]

    # --- La operación y sus cifras ---------------------------------------------------------------------------------------------

    def test_creating_registers_the_operation_with_its_inputs_and_settings(self) -> None:
        """RF-022-25, RF-022-01: «Crear» deja una operación ``res.phases`` hecha en la revisión abierta de la versión, con sus ajustes (el código inmutable, el nombre, el modo, la capa de marcas y
        sus campos, el recinto, los hashes de lo leído y los cinco datos de cada fase: nombre, orden, papel, «cuenta» y «es el resto») y con la capa de marcas y el recinto como entradas, cada una
        con su papel; los ajustes no llevan ninguna ruta."""
        code, calculation, created = self.made()
        found = self.operation(created.operation_uid)
        self.assertEqual((found["op_type"], found["status"]), ("res.phases", "done"))
        self.assertTrue(found["revision_uid"])
        settings = found["settings"]
        self.assertEqual((settings["code"], settings["name"], settings["mode"], settings["layer"], settings["enclosure"]), (code, code, "rules", self.MARKS, self.ENCLOSURE))
        self.assertEqual(settings["fields"], {key: value for key, value in FIELDS.items()} | {"area_field": None})
        self.assertEqual(settings["sha256"], dict(calculation.prepared.sha256))
        self.assertEqual([(item["name"], item["order"], item["role"], item["counts"], item["rest"]) for item in settings["phases"]],
                         [(line.name, line.order, line.role, line.counts, line.rest) for line in calculation.phases])
        self.assertNotIn("\\", json.dumps(settings, ensure_ascii=False))
        self.assertNotIn(":/", json.dumps(settings, ensure_ascii=False))
        consumed = {str(role): name for role, name in self.query(
            "SELECT io.role, d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in'", created.operation_uid)}
        self.assertEqual(consumed, {"marks": self.MARKS, "enclosure": self.ENCLOSURE})
        self.assertIn(code, found["message"])

    def test_the_figures_are_calculated_with_their_type_and_phase_scope(self) -> None:
        """RF-022-25, RF-022-07, RF-008-30: las cifras salen CALCULADO con su unidad y el ámbito de la fase (``res.phase_area_m2``, ``res.phase_perimeter_m``, ``res.phase_vertices``), la del recinto
        entero (``res.phases_area_m2``) y la ganancia por fase de la simplificación (``res.phases_gain_m2``, cuya suma es 0); todas de la geometría, con el valor del resumen."""
        _code, calculation, created = self.made()
        found = self.figures_of(created.operation_uid)
        self.assertEqual({item[3] for item in found}, {"CALCULADO"})
        by_key: dict[str, dict[str, float]] = {}
        for key, value, unit, _kind, scope in found:
            by_key.setdefault(key, {})[scope.get("phase", "")] = value
            self.assertEqual(unit, {"res.phase_area_m2": "m2", "res.phase_perimeter_m": "m", "res.phase_vertices": "-", "res.phases_area_m2": "m2", "res.phases_gain_m2": "m2"}[key])
        self.assertEqual(set(by_key), {"res.phase_area_m2", "res.phase_perimeter_m", "res.phase_vertices", "res.phases_area_m2", "res.phases_gain_m2"})
        for line in calculation.phases:
            self.assertEqual(by_key["res.phase_area_m2"][line.name], line.area_m2)
            self.assertEqual(by_key["res.phase_perimeter_m"][line.name], line.perimeter_m)
            self.assertEqual(by_key["res.phase_vertices"][line.name], float(line.vertices))
            self.assertEqual(by_key["res.phases_gain_m2"][line.name], line.gain_m2)
        self.assertEqual(by_key["res.phases_area_m2"], {"": calculation.enclosure_area_m2})
        self.assertLessEqual(abs(sum(by_key["res.phase_area_m2"].values()) - ENCLOSURE_M2) / ENCLOSURE_M2, 1e-9)
        self.assertAlmostEqual(math.fsum(by_key["res.phases_gain_m2"].values()), 0.0, delta=1e-9)
        self.assertEqual([item.key for item in created.figures], [item[0] for item in found])

    def test_every_figure_carries_the_partition_code_in_its_scope(self) -> None:
        """RF-022-25 (hallazgo de la T28): el ámbito de **cada** cifra de la partición lleva su código (``{"partition": código}``, también el del recinto entero, que no tenía ámbito, y la ganancia),
        como ``cubication`` en la 011: sin él, dos particiones de una versión se pisan las cifras al congelar la revisión (una cifra vigente es la última de su clave y su ámbito)."""
        code, _calculation, created = self.made()
        found = self.figures_of(created.operation_uid)
        self.assertEqual({item[0] for item in found}, {"res.phase_area_m2", "res.phase_perimeter_m", "res.phase_vertices", "res.phases_area_m2", "res.phases_gain_m2"})
        for key, _value, _unit, _kind, scope in found:
            self.assertEqual(scope.get("partition"), code, key)
            self.assertEqual(set(scope), {"partition"} if key == "res.phases_area_m2" else {"partition", "phase"}, key)

    def test_without_simplifying_there_is_no_gain_figure(self) -> None:
        """RF-022-06, RF-022-25: sin ``simplify_m`` no se simplifica y no hay cifra de ganancia (``res.phases_gain_m2`` solo con la simplificación o la reparación)."""
        code = f"s{self.serial + 1:02d}"
        type(self).serial += 1
        self.declare_rules(code, {name: value for name, value in RULES.items() if name != "simplify_m"})
        created = self.create(self.calculate(code))
        keys = {item[0] for item in self.figures_of(created.operation_uid)}
        self.assertNotIn("res.phases_gain_m2", keys)
        self.assertIn("res.phase_area_m2", keys)

    def test_repair_also_creates_with_the_gain_of_each_phase(self) -> None:
        """RF-022-05, RF-022-25, CE-022-02: el modo ``repair`` también crea (una partición nueva de la capa dibujada: A +4,50 m², D −2,50 m²), con la capa dibujada como entrada con su papel y
        la ganancia por fase como cifra; la capa dibujada no cambia."""
        before = pp.table_digest(self.project, self.DRAWN)
        code = self.code()
        calculation = self.calculate(code, layer=self.DRAWN, mode="repair", area_field="nota")
        created = self.create(calculation)
        self.assertEqual(self.operation(created.operation_uid)["settings"]["mode"], "repair")
        gains = {scope["phase"]: value for key, value, _unit, _kind, scope in self.figures_of(created.operation_uid) if key == "res.phases_gain_m2"}
        self.assertAlmostEqual(gains["A"], pdata.HOLE_M2, delta=0.01)
        self.assertAlmostEqual(gains["D"], -pdata.OVERLAP_M2, delta=0.01)
        consumed = {str(role): name for role, name in self.query(
            "SELECT io.role, d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in'", created.operation_uid)}
        self.assertEqual(consumed, {"drawn": self.DRAWN, "enclosure": self.ENCLOSURE})
        self.assertEqual(pp.table_digest(self.project, self.DRAWN), before)

    def test_the_default_enclosure_consumes_the_compiled_masks(self) -> None:
        """RF-022-25, ADR-0028: con el recinto por defecto (el perímetro de actuación ∩ el límite legal de la 012) la operación consume las máscaras compiladas de la versión (sus datos, con su
        papel) en lugar de una capa de recinto; si cambian, la partición queda obsoleta."""
        code = self.code()
        prepared = store.prepare_phases(self.project, request_of(code, enclosure_layer=None), version=self.v1.code)
        created = self.create(store.calculate(prepared))
        self.assertEqual(self.operation(created.operation_uid)["settings"]["enclosure"], "limits")
        consumed = {name for (name,) in self.query(
            "SELECT d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'in'", created.operation_uid)}
        self.assertIn(self.MARKS, consumed)
        self.assertTrue(any(name.startswith("gis_msk") for name in consumed), consumed)  # las máscaras compiladas (gis_mskg…)
        self.assertNotIn(self.ENCLOSURE, consumed)

    # --- Las tres capas -----------------------------------------------------------------------------------------------------

    def test_the_three_layers_are_vector_outputs_in_the_project_crs_and_not_editable(self) -> None:
        """RF-008-56 (spec 022 §4.6): las salidas son las capas ``res_phs_<código>_<vNN>``, ``res_pvx_<código>_<vNN>`` (y ``res_pfn_`` si hay hallazgos) del GeoPackage del proyecto, con su papel
        (``phases``, ``phase_vertices``), de tipo vector, georreferenciadas en el CRS del proyecto (EPSG:25830) en ``gpkg_geometry_columns`` y en su dato, y no editables a mano."""
        code, _calculation, created = self.made()
        records = {record.name: record for record in created.records}
        self.assertEqual(set(records), {f"res_phs_{code}", f"res_pvx_{code}"})
        self.assertEqual({name: (record.kind, record.role if hasattr(record, "role") else None) for name, record in records.items()}["res_phs_" + code][0], "vector")
        for name, family, geometry in ((f"res_phs_{code}", "phases", "MULTIPOLYGON"), (f"res_pvx_{code}", "phase_vertices", "POINT")):
            record = records[name]
            self.assertEqual((record.crs_epsg, record.qgis_editable, record.locator), (25830, False, f"{name}_v01"))
            (row,) = self.query("SELECT geometry_type_name, srs_id, z FROM gpkg_geometry_columns WHERE table_name = ?", record.locator)
            self.assertEqual(tuple(row), (geometry, 25830, 0))
            (contents,) = self.query("SELECT data_type, srs_id, description FROM gpkg_contents WHERE table_name = ?", record.locator)
            self.assertEqual((contents[0], contents[1]), ("features", 25830))
            self.assertIn("no editable", contents[2])
            roles = self.query("SELECT d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' AND io.role = ?",
                               created.operation_uid, family)
            self.assertEqual([row[0] for row in roles], [name])

    def test_the_phase_layer_has_the_geometry_and_its_area_and_perimeter_from_it(self) -> None:
        """RF-022-07, RF-022-01: la capa de fases lleva un polígono por fase con su nombre, su orden, su papel, «cuenta», «es el resto» y el **área y el perímetro de su geometría**
        (los de la lazada de los anillos guardados, a ≤ 10⁻⁹ relativo: nunca de un atributo); la suma de las áreas es la del recinto (≤ 10⁻⁹) y la geometría es float64 absoluta."""
        code, calculation, _created = self.made()
        table = f"res_phs_{code}_v01"
        rows = self.read_rows(table, "name, phase_order, role, counts, is_rest, parts, vertices, area_m2, perimeter_m, gain_m2, gain_pct")
        self.assertEqual([row[0] for row in rows], [line.name for line in calculation.phases])
        total = 0.0
        for row, geometry, line in zip(rows, self.geometry(table), calculation.phases, strict=True):
            self.assertEqual((row[1], row[2], bool(row[3]), bool(row[4]), row[5], row[6]), (line.order, line.role, line.counts, line.rest, line.parts, line.vertices))
            self.assertEqual(geometry.geometry_type, "MULTIPOLYGON")
            self.assertEqual(geometry.srs_id, 25830)
            self.assertFalse(geometry.has_z)
            self.assertEqual(len(geometry.coords), line.parts)
            area, perimeter = area_of(geometry.coords)
            self.assertLessEqual(abs(row[7] - area), 1e-9 * max(1.0, abs(area)), line.name)
            self.assertLessEqual(abs(row[8] - perimeter), 1e-9 * max(1.0, perimeter), line.name)
            self.assertEqual((row[7], row[8]), (line.area_m2, line.perimeter_m))
            self.assertIsNotNone(row[9])
            self.assertTrue(all(np.asarray(ring).dtype == np.float64 for rings in geometry.coords for ring in rings))
            self.assertTrue(float(np.min([np.min(ring[:, 0]) for rings in geometry.coords for ring in rings])) > 1.0e5)  # absolutas, no locales
            total += area
        self.assertLessEqual(abs(total - ENCLOSURE_M2) / ENCLOSURE_M2, 1e-9)

    def test_the_vertex_layer_numbers_a_shared_vertex_once(self) -> None:
        """RF-022-07: la capa de vértices lleva un punto por vértice de cada fase con su fase, su parte, su anillo, su secuencia, su **número global** y sus X e Y absolutas float64 (los
        de la geometría); el vértice que comparten varias fases lleva **un solo número** (y las mismas coordenadas) y las filas son las de la tabla de vértices del resumen."""
        code, calculation, _created = self.made()
        table = f"res_pvx_{code}_v01"
        rows = self.read_rows(table, "phase, part, ring, sequence, number, x_m, y_m")
        self.assertEqual(len(rows), len(calculation.rows))
        self.assertEqual([(r[0], r[1], r[2], r[3], r[4], r[5], r[6]) for r in rows], [(v.phase, v.part, v.ring, v.sequence, v.number, v.x, v.y) for v in calculation.rows])
        points = self.geometry(table)
        for row, point in zip(rows, points, strict=True):
            self.assertEqual((point.geometry_type, point.srs_id), ("POINT", 25830))
            self.assertEqual((float(point.coords[0]), float(point.coords[1])), (row[5], row[6]))
        by_number: dict[int, set[tuple[float, float]]] = {}
        phases_of: dict[int, set[str]] = {}
        for row in rows:
            by_number.setdefault(row[4], set()).add((row[5], row[6]))
            phases_of.setdefault(row[4], set()).add(row[0])
        self.assertTrue(all(len(coords) == 1 for coords in by_number.values()))
        shared = [number for number, names in phases_of.items() if len(names) > 1]
        self.assertGreater(len(shared), 0)
        self.assertLess(len(by_number), len(rows))
        self.assertEqual(sorted(by_number), list(range(1, len(by_number) + 1)))

    def test_the_findings_layer_is_written_only_when_there_are_findings(self) -> None:
        """RF-022-03, UI-09: la capa de hallazgos (``res_pfn_``) se escribe solo si los hay: con una marca fuera del recinto (un aviso, que no impide crear) lleva su código, su
        gravedad, su fase, su texto y su lugar; sin hallazgos no hay capa."""
        code, calculation, created = self.made()
        self.assertEqual([finding.code for finding in calculation.findings], [])
        self.assertNotIn(f"res_pfn_{code}", {record.name for record in created.records})
        items = five_polygons() + [(polygon_entity(pdata.rect_ring(1000.0, 1000.0, 1040.0, 1040.0)), "Lejos", 6, "acopio", 1, 0, 0.0)]
        self.declare_rules("con_aviso", RULES)
        pp.write_layer(self.project, self.clock, marks_layer("gis_fea_marcas_aviso", items))
        calculation = self.calculate("con_aviso", layer="gis_fea_marcas_aviso")
        self.assertTrue(calculation.creatable)
        self.assertIn("res.phase_mark_outside", [finding.code for finding in calculation.findings])
        created = self.create(calculation)
        names = {record.name: record for record in created.records}
        self.assertIn("res_pfn_con_aviso", names)
        rows = self.read_rows("res_pfn_con_aviso_v01", "code, severity, phase, text")
        self.assertEqual([row[0] for row in rows], [finding.code for finding in calculation.findings])
        self.assertTrue(all(row[1] == "warning" for row in rows))
        self.assertIn("Lejos", rows[0][3])
        self.assertEqual(names["res_pfn_con_aviso"].crs_epsg, 25830)

    # --- El código, los parámetros y la transacción ---------------------------------------------------------------------------

    def test_the_partition_code_is_correlative_per_version_and_immutable(self) -> None:
        """RF-022-25, RF-009-24 y plan 022 §5.2.2: el código de la partición es correlativo por versión (``phs_001``, ``phs_002``…), lo da :func:`next_phases_code` antes de declarar las reglas,
        no se reutiliza (crear con un código que ya tiene una partición viva se rechaza con ``res.phase_code_taken`` sin escribir nada) y cada versión cuenta aparte."""
        with self.project.write_transaction() as conn:
            fresh, _revision = versions_store.create_version(conn, self.project, feature="codigos", title="Códigos", reason="Prueba de los códigos")
        self.assertEqual(store.next_phases_code(self.project, fresh.code), "phs_001")
        self.declare_rules("phs_001", RULES, fresh)
        created = self.create(self.calculate("phs_001", version=fresh))
        self.assertEqual(store.next_phases_code(self.project, fresh.code), "phs_002")
        self.assertEqual(store.next_phases_code(self.project, fresh.uid), "phs_002")
        self.assertEqual(self.operation(created.operation_uid)["settings"]["code"], "phs_001")
        self.assertEqual(created.code, "phs_001")
        self.assertEqual({record.name for record in created.records}, {"res_phs_phs_001", "res_pvx_phs_001"})
        # otra versión cuenta aparte
        other = store.next_phases_code(self.project, self.v2.code)
        self.assertEqual(other, "phs_001")
        # el código no se reutiliza
        calculation = self.calculate("phs_001", version=fresh)
        before = self.state()
        with self.assertRaises(messages.ResError) as caught:
            self.create(calculation)
        self.assertEqual(caught.exception.code, "res.phase_code_taken")
        self.assertIn("phs_001", caught.exception.text)
        self.assertEqual(self.state(), before)

    def test_the_rule_parameters_are_written_before_opening_the_operation_in_the_same_transaction(self) -> None:
        """RF-022-25, plan 022 §2.1, ADR-0027 (la trampa de ``begin_operation``): una partición creada en V02 escribe **antes de abrir la operación** las filas de sus reglas como parámetros **de V02**
        (también las que no tenían fila: el paso de la malla, ADOPTADO «algoritmo»), así que la operación las lee **de la versión** y confirmadas, y V01 no gana ninguna fila de versión; todo en la
        misma transacción (un fallo posterior no deja ni las filas de V02)."""
        code = "en_v02"
        self.declare_rules(code, RULES, self.v2)
        calculation = self.calculate(code, version=self.v2)
        keys = [params.phase_key(code, name) for name in ("dilation_m", "extension_m", "min_width_m", "min_area_m2", "simplify_m", "step_m")]
        before_rows = self.query("SELECT COUNT(*) FROM gb_parameter WHERE key LIKE ? AND scope = 'version'", f"res.phases.{code}.%")[0][0]
        self.assertEqual(before_rows, 5)  # las cinco declaradas; step_m no tiene fila
        created = self.create(calculation)
        read = {row[0]: row[1:] for row in self.query("SELECT key, scope, unconfirmed, value FROM gb_operation_param WHERE operation_uid = ?", created.operation_uid)}
        self.assertEqual(set(keys) - set(read), set(), "la operación anota las seis reglas")
        for key in keys:
            self.assertEqual((read[key][0], read[key][1]), ("version", 0), key)
        self.assertEqual(json.loads(read[params.phase_key(code, "step_m")][2]), 2.0)
        self.assertEqual(json.loads(read[params.phase_key(code, "dilation_m")][2]), 10.0)
        versions = {uid for (uid,) in self.query("SELECT DISTINCT scope_uid FROM gb_parameter WHERE key LIKE ? AND scope = 'version'", f"res.phases.{code}.%")}
        self.assertEqual(versions, {self.v2.uid})
        (step,) = self.query("SELECT kind, source_kind FROM gb_parameter WHERE key = ? AND scope = 'version'", params.phase_key(code, "step_m"))
        self.assertEqual(tuple(step), ("ADOPTADO", "algorithm"))
        # nada de la partición de V02 se ve en V01 (ni sus filas de versión ni sus datos)
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_parameter WHERE key LIKE ? AND scope = 'version' AND scope_uid = ?", f"res.phases.{code}.%", self.v1.uid)[0][0], 0)
        self.assertIsNone(self.record(f"res_phs_{code}", self.v1))
        self.assertIsNotNone(self.record(f"res_phs_{code}", self.v2))

    def test_a_rule_without_a_value_is_tracked_as_an_empty_version_row(self) -> None:
        """RF-022-25: una regla sin valor (``simplify_m``, que es opcional) también se escribe como fila **vacía** de la versión antes de abrir la operación (si no, la operación crearía una
        fila de proyecto vacía «sin confirmar»), para que ponerle valor después deje obsoleta la partición."""
        code = f"v{self.serial + 1:02d}"
        type(self).serial += 1
        self.declare_rules(code, {name: value for name, value in RULES.items() if name != "simplify_m"})
        created = self.create(self.calculate(code))
        row = self.query("SELECT scope, value FROM gb_operation_param WHERE operation_uid = ? AND key = ?", created.operation_uid, params.phase_key(code, "simplify_m"))
        self.assertEqual([(scope, value) for scope, value in row], [("version", None)])

    def test_a_parameter_changed_between_calculate_and_create_is_rejected_with_a_clear_error(self) -> None:
        """RF-022-25, RF-008-02: si una regla cambia entre «Calcular» y «Crear» se rechaza con ``res.phase_param_changed`` nombrando la regla (su clave) y los dos valores, sin escribir nada: lo
        creado ha de ser lo calculado."""
        code = self.code()
        calculation = self.calculate(code)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, params.phase_key(code, "dilation_m"), value=12.0, reason="Cambio entre calcular y crear", version=self.v1.code)
        before = self.state()
        with self.assertRaises(messages.ResError) as caught:
            self.create(calculation)
        error = caught.exception
        self.assertEqual(error.code, "res.phase_param_changed")
        self.assertIn(params.phase_key(code, "dilation_m"), error.text)
        self.assertIn("10", error.text)
        self.assertIn("12", error.text)
        self.assertEqual(self.state(), before)

    def test_a_marks_layer_changed_between_calculate_and_create_is_rejected(self) -> None:
        """RF-022-25: si la capa de marcas cambia entre «Calcular» y «Crear» se rechaza con ``res.phase_input_changed`` nombrando la capa, sin escribir nada (la partición no corresponde a lo
        calculado)."""
        code = self.code()
        pp.write_layer(self.project, self.clock, marks_layer("gis_fea_marcas_cambia", five_polygons()))
        calculation = self.calculate(code, layer="gis_fea_marcas_cambia")
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            conn.execute('UPDATE "gis_fea_marcas_cambia" SET nombre = nombre || "x" WHERE fid = 1')
            conn.execute("UPDATE gb_dataset SET content_sha256 = ? WHERE name = ?", ("0" * 64, "gis_fea_marcas_cambia"))
        before = self.state()
        with self.assertRaises(messages.ResError) as caught:
            self.create(calculation)
        self.assertEqual(caught.exception.code, "res.phase_input_changed")
        self.assertIn("gis_fea_marcas_cambia", caught.exception.text)
        self.assertEqual(self.state(), before)

    # --- Lo que no se crea -----------------------------------------------------------------------------------------------------

    def test_a_partition_that_cannot_be_created_is_rejected_and_nothing_is_written(self) -> None:
        """RF-022-01, RF-022-03: crear una partición que no es ``creatable`` (lo no asignado sin fase «resto», una astilla…) se rechaza con ``res.phase_not_creatable`` nombrando cuántos hallazgos
        impiden crearla; no se escribe nada: ni una operación, ni una fila, ni una capa."""
        items = [item for item in five_polygons() if item[1] != "Resto"]
        pp.write_layer(self.project, self.clock, marks_layer("gis_fea_marcas_sin_resto", items))
        code = f"n{self.serial + 1:02d}"
        type(self).serial += 1
        self.declare_rules(code, {**RULES, "dilation_m": 0.0, "extension_m": 0.0})
        calculation = self.calculate(code, layer="gis_fea_marcas_sin_resto")
        self.assertFalse(calculation.creatable)
        before = self.state()
        with self.assertRaises(messages.ResError) as caught:
            self.create(calculation)
        self.assertEqual(caught.exception.code, "res.phase_not_creatable")
        self.assertIn(code, caught.exception.text)
        self.assertEqual(self.state(), before)

    def test_checking_a_layer_never_creates(self) -> None:
        """RF-022-04: el resultado de comprobar una capa dibujada (modo ``check``) no es una partición y no se crea: se rechaza igual, sin escribir nada."""
        calculation = self.calculate(self.code(), layer=self.DRAWN, mode="check", area_field="nota")
        before = self.state()
        with self.assertRaises(messages.ResError) as caught:
            self.create(calculation)
        self.assertEqual(caught.exception.code, "res.phase_not_creatable")
        self.assertEqual(self.state(), before)

    def test_a_version_that_is_no_longer_editable_is_rejected_and_nothing_is_written(self) -> None:
        """RF-009-04, RF-009-21: si la versión deja de ser editable entre «Calcular» y «Crear» (se descarta), se rechaza con ``core.version_not_editable`` sin escribir nada: ni la operación, ni las
        filas de sus reglas, ni las capas."""
        with self.project.write_transaction() as conn:
            version, _revision = versions_store.create_version(conn, self.project, feature="descarte", title="Descarte", reason="Prueba del descarte")
        self.declare_rules("descartada", RULES, version)
        calculation = self.calculate("descartada", version=version)
        with self.project.write_transaction() as conn:
            versions_store.set_status(conn, self.project, version.uid, "DESCARTADO", reason="No sirve")
        before = self.state()
        with self.assertRaises(versions_model.VersionError) as caught:
            self.create(calculation)
        self.assertEqual(caught.exception.code, "core.version_not_editable")
        self.assertEqual(self.state(), before)

    # --- Cancelar ------------------------------------------------------------------------------------------------------------

    def _steps(self, calculation: Any, *, close_at: int | None) -> list[Any]:
        """Los pasos de crear ``calculation`` antes de la transacción, cerrando el generador tras ``close_at`` (``None``: tras el último paso anterior a la transacción, sin confirmar)."""
        steps = store.create_phases_steps(self.project, calculation)
        seen: list[Any] = []
        while close_at is None or len(seen) < close_at:
            item = next(steps)
            seen.append(item)
            if item.done == item.total - 1:  # el último antes de la transacción: el que sigue la confirma
                break
        steps.close()
        return seen

    def test_closing_at_every_step_leaves_nothing_and_the_next_pass_is_whole(self) -> None:
        """RF-022-29: cerrar el generador en cada uno de los pasos de preparar las capas (antes de la transacción) deja idéntico el proyecto; la pasada siguiente, entera, crea la partición."""
        code = self.code()
        calculation = self.calculate(code)
        before = self.state()
        counted = self._steps(calculation, close_at=None)
        self.assertGreaterEqual(len(counted), 3)
        for stop in range(len(counted) + 1):
            with self.subTest(stop=stop):
                self._steps(calculation, close_at=stop)
                self.assertEqual(self.state(), before)
        created = self.create(calculation)
        self.assertEqual(self.operation(created.operation_uid)["status"], "done")

    def test_failing_while_writing_leaves_nothing(self) -> None:
        """RF-022-29, RF-011-25, plan 022 §2.1: si Esc o un fallo llega **durante la escritura** (en la transacción, con la operación ya abierta, las filas de las reglas y la primera capa
        escritas) no queda nada: ni la operación, ni las filas de las reglas, ni las tablas, ni ningún fichero; y la pasada siguiente, sin fallo, crea la partición."""
        for failure in (GeneratorExit(), RuntimeError("el disco falló")):
            code = self.code()
            calculation = self.calculate(code)
            before = self.state()
            with self.subTest(failure=type(failure).__name__):
                with mock.patch.object(layer_mod, "write_vertex_layer", side_effect=failure), self.assertRaises(type(failure)):
                    self.create(calculation)
                self.assertEqual(self.state(), before)
                self.assertEqual(self.query("SELECT COUNT(*) FROM gb_parameter WHERE key LIKE ? AND scope = 'version'", f"res.phases.{code}.%")[0][0], 5)
                created = self.create(calculation)
                self.assertEqual(self.operation(created.operation_uid)["status"], "done")

    # --- Lo que no cambia y lo que se repite ---------------------------------------------------------------------------------

    def test_the_marks_layer_and_the_enclosure_do_not_change(self) -> None:
        """RF-022-01, principio 7: crear la partición no cambia la capa de marcas ni la del recinto (el hash de sus filas) ni sus datos."""
        before = {name: pp.table_digest(self.project, name) for name in (self.MARKS, self.ENCLOSURE)}
        hashes = {record.name: record.content_sha256 for record in (self.record(self.MARKS), self.record(self.ENCLOSURE))}
        self.made()
        self.assertEqual({name: pp.table_digest(self.project, name) for name in before}, before)
        self.assertEqual({record.name: record.content_sha256 for record in (self.record(self.MARKS), self.record(self.ENCLOSURE))}, hashes)

    def test_the_same_inputs_give_the_same_tables(self) -> None:
        """RF-022-01, RNF-022-04: las mismas entradas dan las mismas tablas (las filas y las geometrías, bit a bit) en dos particiones con códigos distintos (los códigos de las reglas se declaran
        igual)."""
        first, _c1, _x = self.made()
        second, _c2, _y = self.made()
        for family, columns in (("phs", "name, phase_order, role, counts, is_rest, parts, vertices, area_m2, perimeter_m, gain_m2, gain_pct, hex(geom)"),
                                ("pvx", "phase, part, ring, sequence, number, x_m, y_m, hex(geom)")):
            self.assertEqual(self.read_rows(f"res_{family}_{first}_v01", columns), self.read_rows(f"res_{family}_{second}_v01", columns), family)

    # --- La cubicación de la 011 lee la partición ----------------------------------------------------------------------------

    def test_the_cubication_of_the_011_reads_the_partition_as_domains(self) -> None:
        """RF-022-01, RF-011-07 (T41): ``load_domain_layer`` y ``read_domain_layer`` admiten la familia ``phs`` (un polígono por parte de cada fase con el valor de su campo de nombre, los anillos
        bit a bit) y ``volume_steps`` de la 011 cubica por fase con ella, sin cambios en la 011: da lo mismo que con los polígonos de la partición en memoria (bit a bit) y la suma de las fases es el desmonte del recinto entero."""
        code, calculation, created = self.made()
        record = next(item for item in created.records if item.name == f"res_phs_{code}")
        layer = res_store.load_domain_layer(self.project, record.name, "name", version_uid=self.v1.uid)
        by_uid = res_store.load_domain_layer(self.project, record.uid, "name")
        self.assertEqual([(item.fid, item.value) for item in by_uid.polygons], [(item.fid, item.value) for item in layer.polygons])
        with self.assertRaises(Exception) as caught:  # por su nombre y sin la versión, no se encuentra: es un dato de versión
            res_store.load_domain_layer(self.project, record.name, "name")
        self.assertEqual(getattr(caught.exception, "code", None), "gis.dataset_unknown")
        self.assertEqual((layer.layer, layer.field), (record.name, "name"))
        self.assertEqual([item.value for item in layer.polygons], [line.name for line in calculation.phases])
        with self.project.read() as conn:
            again = res_store.read_domain_layer(conn, record.locator, record.name, "name")
        self.assertEqual([(item.fid, item.value) for item in again.polygons], [(item.fid, item.value) for item in layer.polygons])
        for left, right in zip(layer.polygons, again.polygons, strict=True):
            self.assertTrue(all(np.array_equal(a, b) for a, b in zip(left.rings, right.rings, strict=True)))
        with self.assertRaises(ValueError):
            res_store.load_domain_layer(self.project, record.name, "no_existe", version_uid=self.v1.uid)
        with self.assertRaises(ValueError):
            res_store.load_domain_layer(self.project, f"res_pvx_{code}", "phase", version_uid=self.v1.uid)  # los vértices no son dominios
        surface = surfaces.SurfaceRef(dataset=qfx.START_DATASET)
        top = surfaces.SurfaceRef(elevation=400.0)  # por encima de todo el terreno: se corta todo, en cada celda 400 − cota
        request = volumes.VolumeRequest("Por fases", top, surface, domains=layer)
        sources = res_store.project_sources(self.project, request, version_uid=self.v1.uid)
        result = list(volumes.volume_steps(request, sources))[-1].result
        cut = {item.scope.get("domain"): item.value for item in result.figures if item.key == "res.cut_m3" and item.scope.get("domain")}
        self.assertEqual(sorted(cut), sorted(line.name for line in calculation.phases))
        # la misma cubicación con los polígonos de la partición en memoria (sin pasar por el proyecto): bit a bit
        direct = volumes.DomainLayer(record.name, "name", tuple(polygons.Polygon(number, row.name, row.polygons[0]) for number, row in enumerate(
            phases_rows(calculation), start=1)))
        direct_result = list(volumes.volume_steps(volumes.VolumeRequest("Por fases", top, surface, domains=direct), sources))[-1].result
        again = {item.scope.get("domain"): item.value for item in direct_result.figures if item.key == "res.cut_m3" and item.scope.get("domain")}
        self.assertEqual(cut, again)
        # y la suma de las fases es la del recinto entero
        whole = volumes.VolumeRequest("Recinto", top, surface, scope=(polygons.Polygon(1, "", (pp.closed(pp.absolute(pdata.enclosure_200(), SHIFT)),)),))
        total = list(volumes.volume_steps(whole, res_store.project_sources(self.project, whole, version_uid=self.v1.uid)))[-1].result
        enclosure_cut = next(item.value for item in total.figures if item.key == "res.cut_m3" and not item.scope.get("domain"))
        self.assertGreater(enclosure_cut, 0.0)
        self.assertLessEqual(abs(math.fsum(cut.values()) - enclosure_cut) / enclosure_cut, 1e-6)


def phases_rows(calculation: Any) -> tuple[Any, ...]:
    """Las filas de la capa de fases de ``calculation`` (sin pasar por el proyecto)."""
    return layer_mod.phase_layer_rows(calculation.partition, gains=True)


def registered_figures() -> Any:
    """Las cifras nuevas de la spec 022 (``bl`` las registra junto a las de la 011), mientras dure la clase."""
    return registered(*provenance.PLAN_FIGURES)


if __name__ == "__main__":
    unittest.main()
