# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que el dominio lee del proyecto para la ficha de un destino del estéril, sin Blender (spec 031, T26; HU-031-1, HU-031-2; RF-031-19, RF-031-20, RF-031-08, RF-031-18; RF-015-25; plan 031 §5.5).

La ficha (``bl.ui.dump_card``) solo escribe los textos traducidos; **todo lo que enseña se lee de lo guardado** de la operación vigente del destino, con ``design.dump_card``
(``tests/blender/test_dump_views.py`` prueba los textos y ``tests/blender/milestone_dump_h2.py``, con proyecto, la ficha de los destinos reales). Aquí, con una base en memoria:

- (a) ``read_dump_facts`` da las cifras del informe (``des_prp_``: las del catálogo de cifras del destino y la capacidad por periodo de un relleno de hueco), los hallazgos con su lugar y
  los avisos y notas guardados; ``None`` sin informe (no inventa cifras).
- (b) el texto de cada hallazgo sale en español y en inglés **con los valores guardados**, sin llaves sin sustituir y sin la clave interna de un parámetro (UI-08).
- (c) un hallazgo de un código que ya no es del catálogo no sale; las zonas que quitan capacidad y las depresiones se separan para la causa de RF-031-08.
"""

from __future__ import annotations

import json
import re
import sqlite3
import unittest

from tests.support.package import import_geoblender

core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
dump_card = import_geoblender("design.dump_card")
provenance = import_geoblender("design.provenance")

OPERATION = "op1"
KEY = re.compile(r"\b(?:des|res|gis|core)\.[a-z_]+(?:\.[A-Za-z0-9_-]+)*\b")


def _project() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE gb_dataset (uid TEXT, name TEXT, locator TEXT, status TEXT)")
    conn.execute("CREATE TABLE gb_operation_io (fid INTEGER PRIMARY KEY, operation_uid TEXT, direction TEXT, item_kind TEXT, item_uid TEXT, role TEXT)")
    return conn


def _table(conn: sqlite3.Connection, name: str, role: str, columns: str, rows: list[tuple[object, ...]]) -> None:
    conn.execute(f'CREATE TABLE "{name}" (fid INTEGER PRIMARY KEY, {columns})')
    marks = ", ".join("?" for _ in rows[0]) if rows else "?"
    names = ", ".join(part.split()[0] for part in columns.split(","))
    conn.executemany(f'INSERT INTO "{name}" ({names}) VALUES ({marks})', rows)
    conn.execute("INSERT INTO gb_dataset VALUES (?, ?, ?, 'current')", (name, name, name))
    conn.execute("INSERT INTO gb_operation_io (operation_uid, direction, item_kind, item_uid, role) VALUES (?, 'out', 'dataset', ?, ?)", (OPERATION, name, role))


def _report(conn: sqlite3.Connection, *, hole: bool = False) -> None:
    rows: list[tuple[object, ...]] = [
        ("volume_m3", 676125.8, "m3", None), ("area_m2", 40000.0, "m2", None), ("height_max_m", 31.5, "m", None), ("benches", 4.0, "-", None), ("crown_m", 1031.5, "m", None),
        ("lost_area_m2", 1744.0, "m2", None), ("lost_m3", 5200.5, "m3", None), ("depressions", 2.0, "-", None), ("depression_m3", 39164.0, "m3", None), ("unknown_figure", 7.0, "-", None)]
    if hole:
        rows += [("capacity_m3", 0.0, "m3", "feb"), ("capacity_m3", 82000.0, "m3", "ene")]
    else:
        rows.append(("capacity_m3", 700000.0, "m3", None))
    rows += [("note", None, None, json.dumps({"code": "des.dump_hole_capacity_end", "values": {"dump": "Relleno"}}, sort_keys=True)),
             ("note", None, None, json.dumps({"code": "no_such_code_of_the_catalogue", "values": {}}))]
    _table(conn, "des_prp_dmp_001", provenance.ENTITY_REPORT_ROLE, "quantity TEXT, value REAL, unit_code TEXT, note TEXT", rows)


FINDINGS_COLUMNS = "code TEXT, period TEXT, value REAL, limit_value REAL, area_m2 REAL, volume_m3 REAL, x REAL, y REAL, detail TEXT"


def _findings(conn: sqlite3.Connection) -> None:
    _table(conn, "des_dfn_dmp_001_v01", provenance.DUMP_FINDINGS_ROLE, FINDINGS_COLUMNS, [
        ("des.dump_lost_zone", "", 1744.0, None, 1744.0, 5200.5, 700130.5, 4400300.5,
         json.dumps({"dump": "Escombrera B", "zone": "Huerta", "value": 1744.0, "place": "700130.5, 4400300.5", "alone": 9000.0, "marginal": 5200.5})),
        ("des.dump_depression", "", 27334.0, None, 1600.0, 27334.0, 700150.0, 4400310.0,
         json.dumps({"dump": "Escombrera B", "value": 27334.0, "area": 1600.0, "spill_level": 1007.55, "place": "700150.0, 4400310.0"})),
        ("des.dump_cap_unset", "", None, None, None, None, None, None,
         json.dumps({"dump": "Escombrera B", "field": "des.dump.dmp_002.max_area_m2"})),
        ("des.dump_no_such_finding", "", None, None, None, None, 1.0, 2.0, "{}")])


class DumpFactsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        core_params.register_families(design_params.DUMP_FAMILIES)  # lo que registra bl: el nombre de un tope sale de la definición de su parámetro
        cls.addClassCleanup(core_params.unregister_families, "des")

    def test_a_the_facts_are_read_from_what_the_operation_stored(self) -> None:
        """RF-031-19, RF-031-20, RF-015-25 (a): las cifras del informe (solo las del catálogo de cifras del destino), los hallazgos con su lugar, los avisos y notas guardados (el de un código que
        ya no es del catálogo no sale) y nada si la operación no escribió informe."""
        conn = _project()
        self.assertIsNone(dump_card.read_dump_facts(conn, OPERATION), "sin informe no se inventan cifras")
        _report(conn)
        _findings(conn)
        found = dump_card.read_dump_facts(conn, OPERATION)
        self.assertIsNotNone(found)
        self.assertEqual(found.figures["volume_m3"], 676125.8)
        self.assertEqual(found.figures["capacity_m3"], 700000.0)
        self.assertEqual((found.figures["benches"], found.figures["lost_m3"], found.figures["depression_m3"]), (4.0, 5200.5, 39164.0))
        self.assertNotIn("unknown_figure", found.figures)
        self.assertEqual(found.capacities, ())
        self.assertEqual([notice.code for notice in found.notices], ["des.dump_hole_capacity_end"])
        self.assertEqual([item.code for item in found.findings], ["des.dump_lost_zone", "des.dump_depression", "des.dump_cap_unset"],
                         "en el orden del cálculo; el hallazgo de un código que ya no es del dominio no sale")
        first = found.findings[0]
        self.assertEqual((first.place, first.area_m2, first.volume_m3), ((700130.5, 4400300.5), 1744.0, 5200.5))
        self.assertIsNone(found.findings[2].place, "un tope sin declarar no es de un sitio")

    def test_a2_a_hole_gives_its_capacity_by_period(self) -> None:
        """RF-031-18, RF-031-19 (a): en un relleno de hueco la capacidad es **una por periodo**, en el orden en que se registraron, y no hay una cifra de capacidad sin periodo."""
        conn = _project()
        _report(conn, hole=True)
        found = dump_card.read_dump_facts(conn, OPERATION)
        self.assertEqual(found.capacities, (("feb", 0.0), ("ene", 82000.0)))
        self.assertNotIn("capacity_m3", found.figures)

    def test_b_each_finding_is_written_with_its_stored_values_and_no_key(self) -> None:
        """RF-031-08, RF-031-07, RF-015-25 (b): el texto de cada hallazgo sale en español y en inglés con **los valores guardados** (destino, zona, volumen, cota de desborde), sin llaves sin
        sustituir y, **UI-08**, sin la clave interna del parámetro de un tope sin declarar: dice su nombre."""
        conn = _project()
        _report(conn)
        _findings(conn)
        found = dump_card.read_dump_facts(conn, OPERATION)
        for language in ("es", "en"):
            for item in found.findings:
                text = item.text(language)
                with self.subTest(language=language, code=item.code):
                    self.assertNotIn("{", text)
                    self.assertNotIn("}", text)
                    self.assertIsNone(KEY.search(text), f"una clave interna a la vista: {text}")
                    self.assertIn("Escombrera B", text)
        depression = found.findings[1].text("es")  # UI-07: un formato por magnitud (miles con espacio fino, m² y m³ enteros, la cota al centímetro, el lugar como x e y)
        for needed in ("27 334 m³", "1 600 m²", "cota de desborde 1 007,55 m", "x = 700 150 m, y = 4 400 310 m"):
            self.assertIn(needed, depression)
        english = found.findings[1].text("en")
        for needed in ("27,334 m³", "1,600 m²", "spill level of 1,007.55 m", "x = 700,150 m, y = 4,400,310 m"):
            self.assertIn(needed, english)
        self.assertIn("Huerta", found.findings[0].text("es"))
        self.assertIn("tope del área", found.findings[2].text("es").lower(), "el tope sin declarar se nombra por lo que es")
        self.assertIn("cap on the area", found.findings[2].text("en").lower())

    def test_c_the_zones_and_the_depressions_are_told_apart_for_the_cause(self) -> None:
        """RF-031-08, RF-031-07 (c): las zonas que quitan capacidad (con su nombre) y las depresiones salen aparte: con ambas, la ficha puede decir que la zona rodeada de relleno es la causa
        probable de la charca (hallazgo 2 del H2)."""
        conn = _project()
        _report(conn)
        _findings(conn)
        found = dump_card.read_dump_facts(conn, OPERATION)
        self.assertEqual(found.zones, ("Huerta",))
        self.assertEqual([item.code for item in found.depressions], ["des.dump_depression"])
        self.assertTrue(found.zone_cause)
        clean = _project()
        _report(clean)
        self.assertFalse(dump_card.read_dump_facts(clean, OPERATION).zone_cause, "sin hallazgos no hay causa que decir")


if __name__ == "__main__":
    unittest.main()
