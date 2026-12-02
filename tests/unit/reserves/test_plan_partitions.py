# SPDX-License-Identifier: GPL-3.0-or-later
"""Las particiones en fases de una versión (spec 022, T41; HU-022-1, HU-022-5; RF-022-07, RF-022-28; P-13; UI-04).

``reserves.plan_state.partitions`` lee, solo leyendo, las particiones vivas de una versión (un dato ``res_phs_<código>`` suyo) con su código, su nombre (el que le dio la persona, de los ajustes de la
operación que la creó; sin él, el código), el nombre de su dato, su uid y su tabla, **por código** (la última, la de mayor código, va al final): lo que ofrecen «Vértices replanteables de las fases…» y
«Cubicar por fase y banco» (el dato por su nombre, como capa de dominios de la 011).
"""

from __future__ import annotations

import json
import sqlite3
import unittest

from tests.support.package import import_geoblender

plan_state = import_geoblender("reserves.plan_state")

V01, V02 = "uid-v01", "uid-v02"


def database(case: unittest.TestCase, *, versions: bool = True) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    case.addCleanup(conn.close)
    scope = ", version_uid TEXT NOT NULL DEFAULT ''" if versions else ""
    conn.execute(f"CREATE TABLE gb_dataset (uid TEXT PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL, locator TEXT NOT NULL DEFAULT '', operation_uid TEXT NOT NULL DEFAULT ''{scope})")
    conn.execute("CREATE TABLE gb_operation (uid TEXT PRIMARY KEY, settings TEXT NOT NULL)")
    return conn


def add(conn: sqlite3.Connection, name: str, *, version: str = V01, status: str = "current", title: str | None = None) -> None:
    operation = f"op-{name}-{version}"
    if title is not None:
        conn.execute("INSERT INTO gb_operation (uid, settings) VALUES (?, ?)", (operation, json.dumps({"code": name.removeprefix("res_phs_"), "name": title})))
    columns = ["uid", "name", "status", "locator", "operation_uid"] + (["version_uid"] if "version_uid" in {row[1] for row in conn.execute("PRAGMA table_info(gb_dataset)")} else [])
    values = [f"uid-{name}-{version}", name, status, f"{name}_v01", operation if title is not None else ""] + ([version] if len(columns) == 6 else [])
    conn.execute(f"INSERT INTO gb_dataset ({', '.join(columns)}) VALUES ({', '.join('?' for _ in values)})", values)


class PartitionsTest(unittest.TestCase):
    def test_the_live_partitions_of_the_version_by_code_with_the_name_the_person_gave(self) -> None:
        """RF-022-28, UI-04: las particiones vivas de la versión, **por código** (la última al final), con su nombre (de los ajustes de la operación), su código, el nombre de su dato, su uid y su
        tabla; sin los vértices ni los hallazgos, ni las de otra versión, ni las descartadas o sustituidas."""
        conn = database(self)
        add(conn, "res_phs_phs_002", title="Revisadas")
        add(conn, "res_phs_phs_001", title="De la mina")
        add(conn, "res_pvx_phs_001", title="De la mina")
        add(conn, "res_pfn_phs_001")
        add(conn, "res_phs_phs_003", version=V02, title="De otra versión")
        add(conn, "res_phs_phs_004", status="discarded", title="Descartada")
        add(conn, "res_phs_phs_005", status="superseded", title="Sustituida")
        found = plan_state.partitions(conn, V01)
        self.assertEqual([(item.code, item.name, item.dataset, item.uid, item.locator) for item in found],
                         [("phs_001", "De la mina", "res_phs_phs_001", f"uid-res_phs_phs_001-{V01}", "res_phs_phs_001_v01"),
                          ("phs_002", "Revisadas", "res_phs_phs_002", f"uid-res_phs_phs_002-{V01}", "res_phs_phs_002_v01")])
        self.assertEqual([item.code for item in plan_state.partitions(conn, V02)], ["phs_003"])

    def test_without_the_operation_settings_the_name_is_the_code_and_without_a_version_there_is_none(self) -> None:
        """RF-022-28: una partición sin ajustes legibles (la operación no está, o no lleva nombre) se llama como su código; sin versión (``""``), no hay particiones; en un proyecto del esquema 2 o
        sin tabla de datos, ninguna y sin fallar."""
        conn = database(self)
        add(conn, "res_phs_phs_001")
        conn.execute("INSERT INTO gb_operation (uid, settings) VALUES ('op-x', 'no es json')")
        add(conn, "res_phs_phs_002", title="")
        conn.execute("UPDATE gb_dataset SET operation_uid = 'op-x' WHERE name = 'res_phs_phs_002'")
        self.assertEqual([(item.code, item.name) for item in plan_state.partitions(conn, V01)], [("phs_001", "phs_001"), ("phs_002", "phs_002")])
        self.assertEqual(plan_state.partitions(conn, ""), ())
        old = database(self, versions=False)
        add(old, "res_phs_phs_001")
        self.assertEqual(plan_state.partitions(old, V01), ())
        empty = sqlite3.connect(":memory:")
        self.addCleanup(empty.close)
        self.assertEqual(plan_state.partitions(empty, V01), ())

    def test_the_prefix_is_not_a_pattern(self) -> None:
        """RF-022-28: ``res_phs_`` se compara tal cual: ``resXphsX…`` no es una partición."""
        conn = database(self)
        add(conn, "resXphsXphs_001")
        self.assertEqual(plan_state.partitions(conn, V01), ())


if __name__ == "__main__":
    unittest.main()
