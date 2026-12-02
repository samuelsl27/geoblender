# SPDX-License-Identifier: GPL-3.0-or-later
"""«Crear» el destino del estéril, **sin proyecto** (spec 031, T19; HU-031-1; RF-031-01, 06, 19 y 20; RF-015-02 y 15; plan 031 §5.2.3 y §5.3.2; HT-1 y los hallazgos de la T18 para la T19).

Lo que ``design.dump_store`` arma de un cálculo para escribirlo —**las filas** de las cuatro tablas del destino (la huella ``des_epr_``, la curva ``des_dcc_``, los hallazgos ``des_dfn_`` y el informe
``des_prp_``), la confirmación de los topes en los ajustes y los parámetros de un hueco— y lo que cambia para que **la capa de entidades** (``des_enl_``) lo enseñe con su tipo, su prioridad y su capacidad
(``design.dump_layer``, ``design.entity_layer``). Con las mallas de ``tests.support.dump_data``. Crear sobre el proyecto (la operación, los datos, la superficie, las cifras, «se apoya en» y la capa)
es del hito ``milestone_dump_create``.
"""

from __future__ import annotations

import dataclasses
import json
import sqlite3
import unittest
from typing import Any

import numpy as np

from tests.support import constraints_fixtures as cfx
from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design import test_dump_domain as td
from tests.unit.design import test_dump_prepare as prep

base = import_geoblender("core.gpkg.base")
design_store = import_geoblender("design.store")
dump_layer = import_geoblender("design.dump_layer")
dump_store = import_geoblender("design.dump_store")
entities = import_geoblender("design.entities")
entity_layer = import_geoblender("design.entity_layer")
entity_store = import_geoblender("design.entity_store")
model = import_geoblender("design.dump_model")
provenance = import_geoblender("design.provenance")

CODE = prep.CODE
KEY = prep.KEY
TABLE = "des_enl_v01"


def sources(prepared: Any) -> dict[str, str]:
    return {name: f"hash-{index}" for index, name in enumerate(prepared.hashes)}


class RowsCase(unittest.TestCase):
    """El destino exterior del cuadrado de 200 m calculado una vez, con un tope de área superado (un hallazgo que pide confirmación) y la nota del derrame cortado."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.assembled = prep.assemble(prep.request(max_area_m2=1000.0, spill_m=30.0), layer=prep.make_layer([prep.square("Escombrera norte", dd.Rect(20.0, 20.0, 100.0, 100.0))]))
        cls.job = cls.assembled.job
        cls.outcome, _longest, _count, _seen = prep.drive(dump_store.compute_steps(cls.job))
        cls.hashes = dict(cls.assembled.hashes)


class EntityRowTest(RowsCase):
    """RF-031-01, RF-015-01: la fila de ``des_epr_`` del destino: sus atributos, el hash de su perímetro y su huella en tramos."""

    def test_a_one_row_with_the_attributes_of_the_entity_and_its_footprint_in_runs(self) -> None:
        """RF-031-01, RF-015-01: **una** fila de las columnas de ``ENTITY_COLUMNS``: el código, el nombre, el tipo ``dump``, los datos de su partida y de su apoyo, la capa, el modo (``exterior``), las celdas de
        la huella, la ventana de trabajo y **la huella** en tramos de fila (las celdas con relleno); sin eje."""
        found = dump_store.dump_entity_rows(self.job, self.outcome, layer=prep.LAYER, start_surface="des_psf_x", support_surface=None, sources_sha256=self.hashes)
        self.assertEqual(len(found), 1)
        row = dict(zip((column.name for column in design_store.ENTITY_COLUMNS), found[0], strict=True))
        self.assertEqual((row["code"], row["name"], row["kind"], row["layer"], row["mode"], row["start_surface"], row["support_surface"], row["source_fid"]),
                         (CODE, "Escombrera norte", "dump", prep.LAYER, "exterior", "des_psf_x", None, 0))
        self.assertEqual((row["cells"], row["axis_principal"], row["axis"]), (int(np.count_nonzero(self.outcome.footprint)), 0, "[]"))
        runs = json.loads(row["footprint"])
        self.assertEqual(sum(last - first for _line, first, last in runs), row["cells"], "los tramos suman las celdas de la huella")
        rows, cols = self.outcome.window
        self.assertEqual(json.loads(row["bounds"]), [rows.start, rows.stop, cols.start, cols.stop])
        self.assertTrue(all(rows.start <= line < rows.stop and cols.start <= first < last <= cols.stop for line, first, last in runs))

    def test_b_the_hash_of_the_geometry_follows_the_perimeter_and_not_the_name_or_the_order(self) -> None:
        """RF-031-01: el hash de la fila resume el de cada polígono del perímetro **por nombre** (cambia con la geometría de uno y no con su orden de llegada)."""
        make = lambda hashes: dump_store.dump_entity_rows(self.job, self.outcome, layer=prep.LAYER, start_surface="s", support_surface=None, sources_sha256=hashes)[0][7]  # noqa: E731
        first = make({"a": "1", "b": "2"})
        self.assertEqual(first, make({"b": "2", "a": "1"}))
        self.assertNotEqual(first, make({"a": "1", "b": "3"}))
        self.assertNotEqual(first, make({"a": "1"}))

    def test_c_it_is_the_same_every_time_it_is_made(self) -> None:
        a = dump_store.dump_entity_rows(self.job, self.outcome, layer=prep.LAYER, start_surface="s", support_surface="t", sources_sha256=self.hashes)
        b = dump_store.dump_entity_rows(self.job, self.outcome, layer=prep.LAYER, start_surface="s", support_surface="t", sources_sha256=self.hashes)
        self.assertEqual(a, b)


class CapacityRowsTest(RowsCase):
    """RF-031-04, RF-031-18: la curva ``des_dcc_``: una fila por punto, con su periodo en un hueco."""

    def test_a_one_row_per_point_in_the_order_of_the_curve(self) -> None:
        found = dump_store.dump_capacity_rows(self.outcome)
        self.assertEqual(len(found), len(self.outcome.curve))
        names = [column.name for column in design_store.DUMP_CAPACITY_COLUMNS]
        self.assertEqual(names, ["level_m", "volume_m3", "area_m2", "height_max_m", "benches", "period"])
        for row, point in zip(found, self.outcome.curve, strict=True):
            self.assertEqual(row, (point.level_m, point.volume_m3, point.area_m2, point.height_max_m, point.benches, ""))
        self.assertEqual(found[-1][1], self.outcome.capacity_m3)

    def test_b_the_period_of_a_hole_goes_with_each_point(self) -> None:
        case = prep.HoleComputeTest
        case.setUpClass()
        rows = dump_store.dump_capacity_rows(case.outcome)
        self.assertEqual({row[5] for row in rows}, {"p1", "p2", "p3"})
        self.assertEqual([row[5] for row in rows], [point.period for point in case.outcome.curve])


class FindingRowsTest(RowsCase):
    """RF-031-06, 07, 08: los hallazgos ``des_dfn_``: una fila por hallazgo, con su lugar y los valores de su texto (para repetirlo y para que lo lea QGIS)."""

    def test_a_one_row_per_finding_with_the_figure_the_cap_the_place_and_the_values_of_the_text(self) -> None:
        found = dump_store.dump_finding_rows(self.outcome)
        self.assertEqual(len(found), len(self.outcome.findings))
        self.assertIn("des.dump_cap_area", [row[0] for row in found])
        names = [column.name for column in design_store.DUMP_FINDING_COLUMNS]
        self.assertEqual(names, ["code", "period", "value", "limit_value", "area_m2", "volume_m3", "x", "y", "detail"])
        for row, item in zip(found, self.outcome.findings, strict=True):
            self.assertEqual((row[0], row[1], row[2], row[3], row[4], row[5]), (item.code, item.period, item.value, item.limit, item.area_m2, item.volume_m3))
            self.assertEqual((row[6], row[7]) if item.place is not None else (None, None), (None, None) if item.place is None else tuple(item.place))
            self.assertEqual(json.loads(row[8]), json.loads(json.dumps(dict(item.values), sort_keys=True)))

    def test_b_the_text_can_be_made_again_from_the_row(self) -> None:
        """Los ``values`` de la fila dan el mismo texto del hallazgo (en los dos idiomas): lo que la reproducción y la capa de hallazgos necesitan (T20, T25)."""
        for row, item in zip(dump_store.dump_finding_rows(self.outcome), self.outcome.findings, strict=True):
            again = model.DumpFinding(row[0], CODE, period=row[1], value=row[2], limit=row[3], values=json.loads(row[8]))
            for language in ("es", "en"):
                self.assertEqual(again.text(language), item.text(language))


class ReportRowsTest(RowsCase):
    """RF-031-19, RF-015-02: el informe ``des_prp_``: las cifras (con su unidad) y los avisos y notas, sin depender del proyecto."""

    def test_a_the_figures_first_with_their_unit_then_the_notices(self) -> None:
        found = dump_store.dump_report_rows(self.outcome)
        figures = [row for row in found if row[0] not in ("warning", "note")]
        self.assertEqual([row[0] for row in figures], [item.key.removeprefix("des.dump_") for item in self.outcome.figures])
        for row, item in zip(figures, self.outcome.figures, strict=True):
            self.assertEqual((row[1], row[2]), (item.value, item.unit))
        notices = [row for row in found if row[0] in ("warning", "note")]
        self.assertEqual(len(notices), len(self.outcome.notices))
        self.assertIn("des.dumpprep_spill_clipped", notices[0][3])
        self.assertEqual(found[: len(figures)], figures)

    def test_b_the_capacity_of_a_hole_names_its_period(self) -> None:
        case = prep.HoleComputeTest
        case.setUpClass()
        found = [row for row in dump_store.dump_report_rows(case.outcome) if row[0] == "capacity_m3"]
        self.assertEqual([row[3] for row in found], ["p1", "p2", "p3"])


class ConfirmationTest(RowsCase):
    """RF-031-06: lo que la persona confirmó de un tope va a los ajustes de la operación (quién, cuándo y motivo) y se lee de ellos."""

    def test_a_the_confirmations_make_the_round_trip_through_the_settings(self) -> None:
        pending = dump_store.pending_confirmations(self.outcome, self.job)
        self.assertEqual([item.code for item in pending], ["des.dump_cap_area"])
        confirmations = dump_store.confirm_caps(pending, decided_by="Samuel (IMGA)", reason="El perímetro es el del proyecto", decided_on="2026-11-29T10:00:00Z")
        text = json.dumps(dump_store.confirmed_settings(confirmations))
        self.assertEqual(dump_store.confirmed_in({dump_store.CAPS_CONFIRMED: json.loads(text)}), confirmations)
        self.assertEqual(dump_store.confirmed_in({}), ())

    def test_b_a_dump_over_a_cap_is_not_created_without_the_confirmation(self) -> None:
        """RF-031-06: sin la confirmación **no se crea** (``ValueError``: la orden la pide antes, con la cifra), y con ella sí; lo comprueba antes de tocar nada."""
        with self.assertRaises(ValueError) as caught:
            dump_store.check_confirmed(self.outcome, ())
        self.assertIn("des.dump_cap_area", str(caught.exception))


class ParameterRowsTest(unittest.TestCase):
    """RF-031-18, RF-015-08: los parámetros de la entidad: los de siempre y, en un hueco, el apoyo de cada periodo (clave de cinco segmentos)."""

    def test_a_the_support_of_a_period_is_a_row_of_the_entity_adopted_by_the_person(self) -> None:
        row = entity_store.EntityParamRow("des.dump.dmp_001.support.p1", "support", "Excavación 1", "diálogo", "person", "Elegido")
        self.assertEqual(entity_store._row_kind(row), "ADOPTADO")
        for bad in ("des.dump.dmp_001.support.P1", "des.platform.plt_001.support.p1", "des.dump.dmp_001.other.p1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                entity_store._row_kind(dataclasses.replace(row, key=bad))

    def test_b_the_rows_of_a_hole_carry_the_period_supports_after_the_values(self) -> None:
        asked = prep.request(kind="hole", name="Relleno", max_crown_m=dd.HOLE_CROWN_M)
        values = prep.values_of(asked)
        rows = dump_store.dump_param_rows(asked, CODE, values, (("des.dump.dmp_001.support.p1", "p1", "Excavación 1"), ("des.dump.dmp_001.support.p2", "p2", "Excavación 2")))
        keys = [row.key for row in rows]
        self.assertEqual(keys[-2:], ["des.dump.dmp_001.support.p1", "des.dump.dmp_001.support.p2"])
        self.assertEqual([row.value for row in rows[-2:]], ["Excavación 1", "Excavación 2"])
        self.assertTrue(all(row.source_kind == "person" for row in rows))
        self.assertEqual(keys[:-2], [row.key for row in dump_store._rows(asked, CODE, values)])


class LayerSourceTest(unittest.TestCase):
    """RF-031-20: la capa de entidades enseña el tipo, la prioridad y la capacidad del destino, y las cifras de su tipo."""

    def test_a_the_figures_of_the_layer_of_a_dump(self) -> None:
        columns = dict(entity_store.LAYER_FIGURES["dump"])
        self.assertEqual(columns, {"area_m2": "des.dump_area_m2", "volume_m3": "des.dump_volume_m3", "thickness_max_m": "des.dump_height_max_m"})
        for key in columns.values():
            self.assertIn(key, {figure.key for figure in provenance.DUMP_FIGURES})

    def test_b_the_capacity_of_a_hole_is_the_one_of_its_last_period(self) -> None:
        rows = [('{"dump": "DMP-001", "period": "p1"}', 10.0), ('{"dump": "DMP-001", "period": "p2"}', 25.0), ('{"dump": "DMP-001", "period": "p3"}', 40.0)]
        self.assertEqual(dump_layer.layer_capacity(rows), 40.0)
        self.assertEqual(dump_layer.layer_capacity([('{"dump": "DMP-001"}', 7.5)]), 7.5)
        self.assertIsNone(dump_layer.layer_capacity([]))

    def test_c_the_rows_of_the_layer_carry_priority_and_capacity(self) -> None:
        grid = td.make_grid()
        source = entity_store.LayerSource(code=CODE, name="Escombrera norte", calc_name="Escombrera norte", kind=entities.EntityKind.DUMP, state=entities.EntityState.CURRENT, start="Terreno",
                                          runs=tuple((r, 10, 15) for r in range(10, 15)), supports="", chain="Terreno → Escombrera norte",
                                          figures={"des.dump_area_m2": 100.0, "des.dump_volume_m3": 500.0, "des.dump_height_max_m": 12.0}, priority=2, capacity_m3=900.0)
        work = entity_store.entity_layer_rows_steps([source], grid)
        rows = None
        while True:
            try:
                next(work)
            except StopIteration as done:
                rows = done.value
                break
        (row,) = rows
        self.assertEqual((row.kind, row.priority, row.capacity_m3, row.area_m2, row.volume_m3, row.thickness_max_m), (entities.EntityKind.DUMP, 2, 900.0, 100.0, 500.0, 12.0))


class LayerTableTest(unittest.TestCase):
    """RF-031-20, RF-015-27: la tabla ``des_enl_<vNN>`` con las columnas nuevas; la de una versión anterior se completa y se lee sin ellas."""

    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        base.create_base(self.conn, cfx.CRS)

    @staticmethod
    def square() -> tuple[tuple[np.ndarray, ...], ...]:
        ring = np.array([[725_000.0, 4_400_000.0], [725_010.0, 4_400_000.0], [725_010.0, 4_400_010.0], [725_000.0, 4_400_010.0], [725_000.0, 4_400_000.0]], dtype=np.float64)
        return ((ring,),)

    def row(self, code: str, kind: str, **changes: Any) -> Any:
        values: dict[str, Any] = {"code": code, "name": code, "kind": kind, "state": "current", "start": None, "supports": "", "chain": "", "parts": self.square()}
        return entity_layer.EntityLayerRow(**{**values, **changes})

    def test_a_the_columns_end_with_the_priority_and_the_capacity(self) -> None:
        self.assertEqual(entity_layer.EXTRA_COLUMNS, ("priority", "capacity_m3"))
        self.assertEqual(entity_layer.COLUMN_NAMES, ("code", "name", "kind", "state", "start", "supports", "chain", *entity_layer.FIGURE_COLUMNS, *entity_layer.EXTRA_COLUMNS))
        self.assertEqual(set(entity_layer.COLUMN_TITLES), set(entity_layer.COLUMN_NAMES))
        self.assertEqual(entity_layer.COLUMN_TITLES["priority"], "Prioridad")
        self.assertEqual(entity_layer.COLUMN_TITLES["capacity_m3"], "Capacidad (m³)")

    def test_b_write_and_read_keep_the_priority_as_an_integer_and_the_capacity(self) -> None:
        entity_layer.write_entity_layer(self.conn, TABLE, [self.row("DMP-001", "dump", priority=2, capacity_m3=900.5, volume_m3=300.0), self.row("PLT-001", "platform", area_m2=10.0)], srs_id=25830)
        found = {item.code: item for item in entity_layer.read_entity_layer(self.conn, TABLE)}
        self.assertEqual((found["DMP-001"].priority, found["DMP-001"].capacity_m3, found["DMP-001"].volume_m3), (2, 900.5, 300.0))
        self.assertIsInstance(found["DMP-001"].priority, int)
        self.assertEqual((found["PLT-001"].priority, found["PLT-001"].capacity_m3), (None, None))
        self.assertEqual(self.conn.execute(f'SELECT typeof(priority) FROM "{TABLE}" WHERE code = ?', ("DMP-001",)).fetchone(), ("integer",))

    def test_c_a_priority_is_an_integer_from_one(self) -> None:
        for bad in (0, -1, 1.5, True, "2"):
            with self.subTest(priority=bad), self.assertRaises((TypeError, ValueError)):
                self.row("DMP-001", "dump", priority=bad)
        with self.assertRaises(ValueError):
            self.row("DMP-001", "dump", capacity_m3=float("nan"))

    def test_d_a_layer_written_before_is_completed_and_read_without_them(self) -> None:
        old = tuple(column for column in entity_layer.COLUMNS if column.name not in entity_layer.EXTRA_COLUMNS)
        base.create_feature_table(self.conn, TABLE, "MULTIPOLYGON", 25830, False, old, "Entidades de diseño V01", "anterior")
        base.set_column_titles(self.conn, TABLE, {column.name: entity_layer.COLUMN_TITLES[column.name] for column in old})
        blob = entity_layer.encode_geometry("MULTIPOLYGON", [list(part) for part in self.square()], 25830, False)
        self.conn.execute(f'INSERT INTO "{TABLE}" (geom, code, name, kind, state, start, supports, chain) VALUES (?, \'PLT-001\', \'Carga\', \'platform\', \'current\', NULL, \'\', \'\')', (blob,))
        (before,) = entity_layer.read_entity_layer(self.conn, TABLE)
        self.assertEqual((before.code, before.priority, before.capacity_m3), ("PLT-001", None, None))
        entity_layer.write_entity_layer(self.conn, TABLE, [self.row("DMP-001", "dump", priority=1, capacity_m3=5.0)])
        columns = [str(item[1]) for item in self.conn.execute(f'PRAGMA table_info("{TABLE}")')]
        self.assertEqual(columns, ["fid", "geom", *entity_layer.COLUMN_NAMES])
        titles = dict(self.conn.execute("SELECT column_name, title FROM gpkg_data_columns WHERE table_name = ?", (TABLE,)).fetchall())
        self.assertEqual(titles, dict(entity_layer.COLUMN_TITLES))


if __name__ == "__main__":
    unittest.main()
