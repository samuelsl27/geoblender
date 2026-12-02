# SPDX-License-Identifier: GPL-3.0-or-later
"""Las capas de hallazgos y de estados de los destinos para QGIS, sin proyecto (spec 031, T25; HU-031-1, HU-031-2; RF-031-08, 17, 20, 24; RF-008-56; plan 031 §5.1 y §5.2.3; UI-31): de las tablas
``des_dfn_`` y ``des_dsr_`` a **una capa de puntos** (``des_dfl_<vNN>``: un hallazgo con lugar por fila, con su clase, su texto en español y su cifra) y **una tabla** (``des_dsl_<vNN>``: el estado de cada
destino y periodo). Su esquema, su escritura entera y determinista, su lectura y su estilo por defecto con **todos los campos de solo lectura** y una regla con rótulo por clase (el color no va solo).
Con QGIS 4.2 real: ``tests/referencia/des/test_ref_dump_qgis.py``."""

from __future__ import annotations

import json
import sqlite3
import unittest
from typing import Any
from xml.etree import ElementTree

from tests.support import constraints_fixtures as cfx
from tests.support.package import import_geoblender

base = import_geoblender("core.gpkg.base")
dump_card = import_geoblender("design.dump_card")
dump_layer = import_geoblender("design.dump_layer")
provenance = import_geoblender("design.provenance")
dump_model = import_geoblender("design.dump_model")
entity_layer = import_geoblender("design.entity_layer")
store = import_geoblender("design.store")

CRS = 25830
TABLE = "des_dfl_v01"
STATES = "des_dsl_v01"
DEPRESSION_DETAIL = json.dumps({"dump": "Escombrera norte", "value": 199.9, "area": 120.0, "spill_level": 1008.0, "place": "725 010; 4 400 020"}, sort_keys=True)
CAP_DETAIL = json.dumps({"dump": "Escombrera norte", "value": 52000.0, "limit": 1000.0, "place": "725 000; 4 400 000"}, sort_keys=True)
FINDINGS = (  # code, period, value, limit_value, area_m2, volume_m3, x, y, detail
    ("des.dump_depression", "", 199.9, None, 120.0, 199.9, 725010.25, 4400020.5, DEPRESSION_DETAIL),
    ("des.dump_cap_area", "", 52000.0, 1000.0, 52000.0, None, 725000.0, 4400000.0, CAP_DETAIL),
    ("des.dump_cap_unset", "", None, None, None, None, None, None, json.dumps({"dump": "Escombrera norte", "field": "max_area_m2"})),
)
STAGES = (  # dump, period, volume_m3, surface_m3, anchor_m, shift_m, area_m2, height_max_m, crown_m, finding, later, x, y, detail
    ("DMP-001", "p1", 1000.0, 999.5, 1010.0, 0.0, 400.0, 10.0, 1010.0, "", "", None, None, ""),
    ("DMP-002", "p1", None, None, None, None, None, None, None, "", "", None, None, ""),
    ("DMP-001", "p2", 2000.0, 1999.0, 1020.0, 1.5, 600.0, 20.0, 1020.0, "", "", None, None, ""),
    ("DMP-001", "p1", 1000.0, 999.5, None, None, 576.0, None, None, "des.dump_stage_over_cut", "p2", 725030.0, 4400040.0,
     json.dumps({"dump": "Escombrera norte", "period": "p1", "later": "p2", "value": 576.0, "volume": 1152.0, "place": "725 030; 4 400 040"}, sort_keys=True)),
)


def conn_with_base() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    base.create_base(conn, cfx.CRS)
    return conn


class RowsTest(unittest.TestCase):
    """RF-031-08, RF-031-24: de las filas de las tablas a las de la capa."""

    def test_a_a_finding_with_a_place_is_a_point_with_its_class_and_its_text_in_spanish(self) -> None:
        """Una depresión creada y un tope superado salen con su clase, su cifra, el área, el volumen y su texto en español con los valores de su ``detail``; el tope sin declarar (sin lugar) no sale y se cuenta."""
        rows, unplaced = dump_layer.finding_rows("DMP-001", FINDINGS)
        self.assertEqual(unplaced, 1)
        self.assertEqual([(item.kind, item.code, item.x, item.y) for item in rows],
                         [("depression", "des.dump_depression", 725010.25, 4400020.5), ("cap", "des.dump_cap_area", 725000.0, 4400000.0)])
        depression, cap = rows
        self.assertEqual((depression.value, depression.area_m2, depression.volume_m3, depression.limit_value), (199.9, 120.0, 199.9, None))
        self.assertEqual((cap.value, cap.limit_value), (52000.0, 1000.0))
        self.assertIn("depresión cerrada", depression.text)
        self.assertIn("Escombrera norte", depression.text)
        self.assertNotIn("{", depression.text)
        self.assertIn("supera su tope", cap.text)
        english = dump_layer.finding_rows("DMP-001", FINDINGS, language="en")[0]
        self.assertIn("closed depression", english[0].text)

    def test_b_an_unknown_code_is_other_and_a_bad_row_is_a_program_error(self) -> None:
        rows, _unplaced = dump_layer.finding_rows("DMP-001", [("des.dump_crest_default", "", None, None, None, None, 1.0, 2.0, "")])
        self.assertEqual(rows[0].kind, "other")
        self.assertEqual(rows[0].text.count("{"), 0)
        with self.assertRaises(ValueError):
            dump_layer.finding_rows("DMP-001", [("des.dump_depression", "")])
        with self.assertRaises(ValueError):
            dump_layer.finding_rows("dmp-1", FINDINGS)

    def test_c_the_states_and_the_findings_of_the_state_table_go_apart(self) -> None:
        """RF-031-17, RF-031-24: las filas de ``des_dsr_`` sin hallazgo son estados (una por destino y periodo, con ``None`` en el destino sin nada colocado) y las de hallazgo, puntos de la clase «Pisa un corte
        posterior» con su periodo y el posterior."""
        states, findings, unplaced = dump_layer.stage_rows(STAGES)
        self.assertEqual((len(states), len(findings), unplaced), (3, 1, 0))
        self.assertEqual([(item.dump, item.period) for item in states], [("DMP-001", "p1"), ("DMP-002", "p1"), ("DMP-001", "p2")])
        self.assertEqual((states[1].volume_m3, states[1].crown_m), (None, None))
        self.assertEqual((states[2].shift_m, states[2].height_max_m), (1.5, 20.0))
        (cut,) = findings
        self.assertEqual((cut.kind, cut.period, cut.later, cut.area_m2, cut.volume_m3, cut.x, cut.y), ("overlap", "p1", "p2", 576.0, 1000.0, 725030.0, 4400040.0))
        self.assertIn("p2", cut.text)

    def test_d_the_columns_are_the_ones_of_the_tables_of_the_dump(self) -> None:
        """Las columnas de la capa son las de la tabla de hallazgos con la clase y el texto; las de los estados, las de ``des_dsr_`` sin las del hallazgo **y el nombre del estado** (T50); cada una con su título
        en español."""
        findings = [column.name for column in store.DUMP_FINDING_COLUMNS]
        self.assertTrue({"period", "value", "limit_value", "area_m2", "volume_m3"} <= set(dump_layer.FINDINGS_COLUMN_NAMES))
        self.assertTrue({"code", "period", "value", "limit_value", "area_m2", "volume_m3"} <= set(findings))
        states = {column.name for column in store.DUMP_STAGE_COLUMNS}
        self.assertEqual(set(dump_layer.STATES_COLUMN_NAMES) - states, {"stage"})
        self.assertEqual(set(dump_layer.FINDINGS_COLUMN_TITLES), set(dump_layer.FINDINGS_COLUMN_NAMES))
        self.assertEqual(set(dump_layer.STATES_COLUMN_TITLES), set(dump_layer.STATES_COLUMN_NAMES))
        self.assertEqual((dump_layer.findings_layer_table("V01"), dump_layer.states_table("V12")), (TABLE, "des_dsl_v12"))
        with self.assertRaises(ValueError):
            dump_layer.findings_layer_table("1")

    def test_e_a_row_of_the_layer_checks_its_values(self) -> None:
        with self.assertRaises(ValueError):
            dump_layer.FindingRow("DMP-001", "nope", "des.dump_depression", "texto", 1.0, 2.0)
        with self.assertRaises(ValueError):
            dump_layer.FindingRow("DMP-001", "cap", "des.dump_cap_area", "texto", float("nan"), 2.0)
        with self.assertRaises(TypeError):
            dump_layer.FindingRow("DMP-001", "cap", "des.dump_cap_area", "texto", 1.0, 2.0, value="3")
        with self.assertRaises(ValueError):
            dump_layer.StateRow("DMP-001", "")
        with self.assertRaises(ValueError):
            dump_layer.StateRow("PLT-001", "p1")


class TableTest(unittest.TestCase):
    """RF-008-56: la capa y la tabla son salidas: se escriben enteras, deterministas y se leen como se escribieron."""

    def setUp(self) -> None:
        self.conn = conn_with_base()
        self.addCleanup(self.conn.close)
        self.rows = dump_layer.finding_rows("DMP-001", FINDINGS)[0]

    def dump(self, table: str = TABLE) -> list[tuple[Any, ...]]:
        return self.conn.execute(f'SELECT * FROM "{table}" ORDER BY fid').fetchall()

    def test_a_the_layer_is_registered_as_points_in_the_project_crs_with_its_titles(self) -> None:
        """La capa es ``POINT`` 2D en el CRS del proyecto, está en ``gpkg_contents`` y ``gpkg_geometry_columns`` y sus columnas llevan su título en español."""
        self.assertEqual(dump_layer.write_findings_layer(self.conn, TABLE, self.rows, srs_id=CRS), (1, 2))
        self.assertEqual(self.conn.execute("SELECT data_type, srs_id FROM gpkg_contents WHERE table_name = ?", (TABLE,)).fetchone(), ("features", CRS))
        self.assertEqual(self.conn.execute("SELECT geometry_type_name, z FROM gpkg_geometry_columns WHERE table_name = ?", (TABLE,)).fetchone(), ("POINT", 0))
        columns = [row[1] for row in self.conn.execute(f'PRAGMA table_info("{TABLE}")')]
        self.assertEqual(columns, ["fid", "geom", *dump_layer.FINDINGS_COLUMN_NAMES])
        titles = dict(self.conn.execute("SELECT column_name, title FROM gpkg_data_columns WHERE table_name = ?", (TABLE,)).fetchall())
        self.assertEqual(titles, dict(dump_layer.FINDINGS_COLUMN_TITLES))

    def test_b_writing_rewrites_it_whole_and_the_same_rows_give_the_same_bytes_in_any_order(self) -> None:
        """La capa se **sustituye entera** (lo que ya no está, desaparece; ``fid`` desde 1) y las mismas filas en otro orden dan los mismos bytes."""
        dump_layer.write_findings_layer(self.conn, TABLE, self.rows, srs_id=CRS)
        first = self.dump()
        dump_layer.write_findings_layer(self.conn, TABLE, tuple(reversed(self.rows)))
        self.assertEqual(self.dump(), first)
        dump_layer.write_findings_layer(self.conn, TABLE, self.rows[:1])
        self.assertEqual([row[0] for row in self.dump()], [1])
        dump_layer.write_findings_layer(self.conn, TABLE, ())
        self.assertEqual(self.dump(), [])

    def test_c_it_reads_back_what_was_written_with_absolute_float64_coordinates(self) -> None:
        dump_layer.write_findings_layer(self.conn, TABLE, self.rows, srs_id=CRS)
        found = dump_layer.read_findings_layer(self.conn, TABLE)
        self.assertEqual([(item.kind, item.code, item.x, item.y, item.value, item.limit_value, item.text, item.layer, item.fid) for item in found],
                         [(item.kind, item.code, item.x, item.y, item.value, item.limit_value, item.text, TABLE, number) for number, item in
                          enumerate(sorted(self.rows, key=lambda row: (row.dump, row.kind, row.code, row.period, row.later, row.x, row.y)), start=1)])
        self.assertEqual(dump_layer.read_findings_layer(self.conn, "des_dfl_v77"), ())

    def test_d_the_wrong_table_or_crs_is_a_program_error_and_writes_nothing(self) -> None:
        with self.assertRaises(ValueError):
            dump_layer.write_findings_layer(self.conn, TABLE, self.rows)  # no existe y falta el CRS
        with self.assertRaises(ValueError):
            dump_layer.write_findings_layer(self.conn, "Mala Tabla", self.rows, srs_id=CRS)
        with self.assertRaises(TypeError):
            dump_layer.write_findings_layer(self.conn, TABLE, ["no"], srs_id=CRS)  # type: ignore[list-item]
        self.assertIsNone(self.conn.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (TABLE,)).fetchone())
        dump_layer.write_findings_layer(self.conn, TABLE, self.rows, srs_id=CRS)
        with self.assertRaises(ValueError):
            dump_layer.write_findings_layer(self.conn, TABLE, self.rows, srs_id=4326)

    def test_e_the_states_table_has_no_geometry_and_is_written_whole(self) -> None:
        """La tabla de estados es de atributos (sin geometría), con los títulos en español, escrita entera y leída igual."""
        states, _findings, _unplaced = dump_layer.stage_rows(STAGES)
        self.assertEqual(dump_layer.write_states_table(self.conn, STATES, states), (1, 2, 3))
        self.assertEqual(self.conn.execute("SELECT data_type FROM gpkg_contents WHERE table_name = ?", (STATES,)).fetchone(), ("attributes",))
        first = self.dump(STATES)
        dump_layer.write_states_table(self.conn, STATES, states)
        self.assertEqual(self.dump(STATES), first)
        self.assertEqual(dump_layer.read_states_table(self.conn, STATES), tuple(dump_layer.StateRow(*[getattr(item, name) for name in ("dump", "period", *dump_layer.STATES_COLUMN_NAMES[2:])], fid=number)
                                                                               for number, item in enumerate(states, start=1)))
        titles = dict(self.conn.execute("SELECT column_name, title FROM gpkg_data_columns WHERE table_name = ?", (STATES,)).fetchall())
        self.assertEqual(titles, dict(dump_layer.STATES_COLUMN_TITLES))
        with self.assertRaises(TypeError):
            dump_layer.write_states_table(self.conn, STATES, [object()])  # type: ignore[list-item]


class StyleTest(unittest.TestCase):
    """RF-008-56, UI-31: el estilo de la capa de hallazgos."""

    def setUp(self) -> None:
        self.conn = conn_with_base()
        self.addCleanup(self.conn.close)
        dump_layer.write_findings_layer(self.conn, TABLE, dump_layer.finding_rows("DMP-001", FINDINGS)[0], srs_id=CRS)
        self.style = dump_layer.findings_style(self.conn, TABLE)
        self.root = ElementTree.fromstring(self.style.qml.split("\n", 1)[1])

    def test_a_it_is_a_rule_renderer_with_a_label_and_a_colour_per_class(self) -> None:
        """UI-31: una regla por clase y «otro hallazgo», con su rótulo (el color no va solo) y un color distinto cada una; el nombre del estilo cabe en los 30 caracteres de QGIS."""
        self.assertLessEqual(len(self.style.name), 30)
        rules = self.root.findall("./renderer-v2/rules/rule")
        self.assertEqual([rule.get("label") for rule in rules], [label for label, _rgb in dump_layer.FINDING_KINDS.values()] + ["Otro hallazgo"])
        self.assertEqual(len({rule.get("key") for rule in rules}), len(rules))
        colours = {tuple(option.get("value") for option in symbol.iter("Option") if option.get("name") == "color") for symbol in self.root.findall("./renderer-v2/symbols/symbol")}
        self.assertEqual(len(colours), len(rules))
        self.assertEqual(self.root.find("./labeling/settings/text-style").get("fieldName"), "dump")  # type: ignore[union-attr]

    def test_b_every_field_of_the_layer_is_read_only_and_the_note_says_it_is_not_edited_by_hand(self) -> None:
        """RF-008-56: todos los campos que la tabla tiene (``fid`` y las columnas, sin la geometría) llevan ``editable="0"`` y la nota de la capa dice que no se edita a mano."""
        fields = [field.get("name") for field in self.root.findall("./editable/field")]
        self.assertEqual(fields, ["fid", *dump_layer.FINDINGS_COLUMN_NAMES])
        self.assertTrue(all(field.get("editable") == "0" for field in self.root.findall("./editable/field")))
        self.assertIn("no se edita a mano", self.root.find("userNotes").get("value"))  # type: ignore[union-attr]

    def test_c_a_table_that_is_not_the_layer_has_no_style(self) -> None:
        with self.assertRaises(ValueError):
            dump_layer.findings_style(self.conn, "des_dfl_v77")
        entity_layer.write_entity_layer(self.conn, "des_enl_v01", [], srs_id=CRS)
        with self.assertRaises(ValueError):
            dump_layer.findings_style(self.conn, "des_enl_v01")


class MagnitudeTest(unittest.TestCase):
    """UI-07 (T50; hallazgo A-5): los textos de la capa llevan el formato por magnitud de la ficha."""

    def test_a_the_texts_of_the_layer_are_the_ones_of_the_card_with_thousands_and_one_format_per_magnitude(self) -> None:
        """RF-031-08, RF-031-20, UI-07: el texto de cada hallazgo de la capa es el de la ficha (``FindingFact.text``): los metros cúbicos y cuadrados enteros y con separador de miles (52 000 m², no 52000.0), el
        lugar «x = … m, y = … m» y la cota de desborde al centímetro; también el de «pisa un corte posterior» de un estado."""
        rows, _unplaced = dump_layer.finding_rows("DMP-001", FINDINGS)
        _states, cuts, _lost = dump_layer.stage_rows(STAGES)
        by_code = {item.code: item for item in (*rows, *cuts)}
        self.assertIn("52 000 m²", by_code["des.dump_cap_area"].text)
        self.assertNotIn("52000", by_code["des.dump_cap_area"].text)
        self.assertIn("1 008,00", by_code["des.dump_depression"].text)
        self.assertIn("1 152 m³", by_code["des.dump_stage_over_cut"].text)
        for code, period, value, limit, area, volume, x, y, detail in FINDINGS[:2]:
            fact = dump_card.FindingFact(code, period, value, limit, area, volume, (x, y), json.loads(detail))
            self.assertEqual(by_code[code].text, fact.text("es"))
        english = dump_layer.finding_rows("DMP-001", FINDINGS, language="en")[0]
        self.assertIn("52,000 m²", {item.code: item.text for item in english}["des.dump_cap_area"])


class StageNameTest(unittest.TestCase):
    """RF-031-17 (T50): una versión puede tener varios estados (cada uno con su nombre): la capa dice de cuál es cada fila."""

    def test_a_each_row_of_the_states_and_of_its_findings_says_which_state_it_comes_from(self) -> None:
        """RF-031-17, RF-031-24: las filas de estado y las de «pisa un corte posterior» llevan el nombre del estado (``stage``; vacío en un hallazgo de un destino), en una columna con su título en español, y la tabla y la
        capa lo guardan y lo leen."""
        states, cuts, _lost = dump_layer.stage_rows(STAGES, stage="Estado A")
        self.assertEqual({item.stage for item in (*states, *cuts)}, {"Estado A"})
        self.assertEqual({item.stage for item in dump_layer.finding_rows("DMP-001", FINDINGS)[0]}, {""})
        self.assertIn("stage", dump_layer.STATES_COLUMN_NAMES)
        self.assertIn("stage", dump_layer.FINDINGS_COLUMN_NAMES)
        self.assertEqual(dump_layer.STATES_COLUMN_TITLES["stage"], "Nombre del estado")
        conn = conn_with_base()
        self.addCleanup(conn.close)
        dump_layer.write_states_table(conn, STATES, states)
        dump_layer.write_findings_layer(conn, TABLE, cuts, srs_id=CRS)
        self.assertEqual([item.stage for item in dump_layer.read_states_table(conn, STATES)], ["Estado A"] * 3)
        self.assertEqual([item.stage for item in dump_layer.read_findings_layer(conn, TABLE)], ["Estado A"])


class StatesStyleTest(unittest.TestCase):
    """RF-008-56 (T50): la tabla de estados abre en QGIS de solo lectura."""

    def test_a_every_field_of_the_states_table_is_read_only_and_the_note_says_it_is_not_edited_by_hand(self) -> None:
        """RF-008-56, RF-031-20: el estilo de la tabla de estados da **todos** sus campos de solo lectura y una nota que dice que no se edita a mano; una tabla que no es la de estados no lo tiene."""
        conn = conn_with_base()
        self.addCleanup(conn.close)
        dump_layer.write_states_table(conn, STATES, dump_layer.stage_rows(STAGES)[0])
        style = dump_layer.states_style(conn, STATES)
        self.assertLessEqual(len(style.name), 30)
        root = ElementTree.fromstring(style.qml.split("\n", 1)[1])
        fields = [field.get("name") for field in root.findall("./editable/field")]
        self.assertEqual(fields, ["fid", *dump_layer.STATES_COLUMN_NAMES])
        self.assertTrue(all(field.get("editable") == "0" for field in root.findall("./editable/field")))
        self.assertIn("no se edita a mano", root.find("userNotes").get("value"))  # type: ignore[union-attr]
        with self.assertRaises(ValueError):
            dump_layer.states_style(conn, "des_dsl_v77")


class OperationTest(unittest.TestCase):
    """RF-031-17, RF-031-20, RF-008-62 (T50; B-1, opción B): la operación de versión que escribe las dos capas."""

    def test_a_the_operation_of_the_layers_follows_the_pattern_of_the_layers_of_the_pits(self) -> None:
        """RF-008-62, RF-031-20, RF-015-27: ``des.dump_layer`` es de la versión, escribe las dos familias (la capa de puntos ``des_dfl_`` y la tabla ``des_dsl_``, **una por versión** y no editables a mano), la repite «Recalcular lo
        obsoleto» reuniendo ella lo vigente y **no se reproduce** (como ``des.pit_layer``); no es una entidad ni deja una superficie."""
        by_name = {declared.op_type: declared for declared in provenance.DUMP_OPERATION_TYPES}
        self.assertEqual(provenance.DUMP_LAYER, "des.dump_layer")
        self.assertIn(provenance.DUMP_LAYER, by_name)
        layer = by_name[provenance.DUMP_LAYER]
        self.assertEqual((layer.outputs, layer.scope, layer.reproducible, layer.drops_discarded, layer.figures), (("dfl", "dsl"), "version", False, True, ()))
        self.assertIn(provenance.DUMP_LAYER, store.RECOMPUTED)
        self.assertIn(provenance.DUMP_LAYER, store._NO_REST_TYPES)  # noqa: SLF001
        self.assertNotIn(provenance.DUMP_LAYER, provenance.ENTITY_OP_NAMES)
        self.assertNotIn(provenance.DUMP_LAYER, provenance.DUMP_REPRODUCIBLE)
        for code, kind, name in (("dfl", "vector", "des_dfl"), ("dsl", "table", "des_dsl")):
            family = provenance.FAMILIES_BY_CODE[code]
            self.assertEqual((family.kind, family.named, family.qgis_editable), (kind, False, False), code)
            self.assertEqual((provenance.dataset_name(code), provenance.dataset_locator(code, "", "V01")), (name, f"{name}_v01"))
        self.assertEqual((provenance.dataset_name("dfl"), provenance.dataset_name("dsl")), (dump_layer.FINDINGS_LAYER, dump_layer.STATES_LAYER))


class CodesTest(unittest.TestCase):
    """Cada hallazgo con lugar de ``dump_model`` tiene su clase."""

    def test_every_finding_code_with_a_place_has_a_class_or_is_other(self) -> None:
        placed = {dump_model.FindingCode.DEPRESSION, dump_model.FindingCode.LOST_ZONE, dump_model.FindingCode.LOST_ZONES_CAPPED, dump_model.FindingCode.CAP_AREA, dump_model.FindingCode.CAP_VOLUME,
                  dump_model.FindingCode.OUTSIDE_FILL, dump_model.FindingCode.STAGE_OVER_CUT, dump_model.FindingCode.SPILL_OVERLAP}
        for code in placed:
            self.assertIn(dump_layer._KIND_OF[code.value], dump_layer.FINDING_KINDS)
        self.assertEqual(set(dump_layer._KIND_OF.values()), set(dump_layer.FINDING_KINDS))


if __name__ == "__main__":
    unittest.main()
