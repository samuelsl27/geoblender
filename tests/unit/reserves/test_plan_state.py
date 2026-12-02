# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que mira el menú Planificación del proyecto (spec 022, T39; HU-022-5; RF-022-28; UI-13; plan 022 §5.5).

``reserves.plan_state`` contesta, solo leyendo, tres preguntas de las que depende que una orden de las fases y los avances esté activa: si la versión tiene una partición en fases
(``has_phases``: un dato vivo ``res_phs_…`` de **esa** versión), si el proyecto tiene un plan de avances (``has_plan``: alguna fila de ``res_plan``) y si tiene capas de entidades que
comprobar como fases (``has_feature_layers``: un dato vivo ``gis_fea_…``). Con una tabla que falta (un proyecto sin plan, un esquema antiguo sin versiones) responde que no, no que falla.
"""

from __future__ import annotations

import sqlite3
import unittest

from tests.support.package import import_geoblender

plan_state = import_geoblender("reserves.plan_state")

V01, V02 = "uid-v01", "uid-v02"


def database(case: unittest.TestCase, *, versions: bool = True) -> sqlite3.Connection:
    """Un proyecto de mentira con solo las columnas que lee ``plan_state`` (``gb_dataset``; con ``versions`` falso, la del esquema 2, sin ``version_uid``)."""
    conn = sqlite3.connect(":memory:")
    case.addCleanup(conn.close)
    scope = ", version_uid TEXT NOT NULL DEFAULT ''" if versions else ""
    conn.execute(f"CREATE TABLE gb_dataset (uid TEXT PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL{scope})")
    return conn


def add(conn: sqlite3.Connection, name: str, *, version: str = "", status: str = "current") -> None:
    columns = "uid, name, status" + (", version_uid" if "version_uid" in {row[1] for row in conn.execute("PRAGMA table_info(gb_dataset)")} else "")
    values = (f"uid-{name}-{version}-{status}", name, status) + ((version,) if columns.endswith("version_uid") else ())
    conn.execute(f"INSERT INTO gb_dataset ({columns}) VALUES ({', '.join('?' for _ in values)})", values)


class PlanStateTest(unittest.TestCase):
    def test_has_phases_looks_for_a_live_partition_of_that_version(self) -> None:
        """RF-022-28 (UI-13): ``has_phases`` es cierto si la versión tiene un dato vivo ``res_phs_…`` (una partición); falso sin ninguno, con el de **otra** versión, con uno descartado o
        sustituido, y con los vértices y los hallazgos de una partición (``res_pvx_…``, ``res_pfn_…``), que no son la partición."""
        conn = database(self)
        self.assertFalse(plan_state.has_phases(conn, V01))
        add(conn, "res_pvx_phs_001", version=V01)
        add(conn, "res_pfn_phs_001", version=V01)
        add(conn, "res_phs_phs_002", version=V02)
        add(conn, "res_phs_phs_003", version=V01, status="discarded")
        add(conn, "res_phs_phs_004", version=V01, status="superseded")
        self.assertFalse(plan_state.has_phases(conn, V01))
        self.assertTrue(plan_state.has_phases(conn, V02))
        add(conn, "res_phs_phs_001", version=V01)
        self.assertTrue(plan_state.has_phases(conn, V01))
        self.assertFalse(plan_state.has_phases(conn, ""), "la partición es de una versión, no del proyecto")

    def test_the_prefix_is_not_a_pattern(self) -> None:
        """RF-022-28: el prefijo ``res_phs_`` se compara tal cual (el ``_`` no es un comodín): ``resXphsX…`` no es una partición."""
        conn = database(self)
        add(conn, "resXphsXphs_001", version=V01)
        add(conn, "res_phsXphs_001", version=V01)
        self.assertFalse(plan_state.has_phases(conn, V01))

    def test_has_feature_layers_counts_only_live_vector_layers_of_the_project(self) -> None:
        """RF-022-28 (UI-13): ``has_feature_layers`` es cierto con un dato vivo ``gis_fea_…`` (una capa de entidades importada, la que se comprueba como fases) y falso sin ninguno o con solo
        descartados u otras familias (``gis_dom_…``, ``res_phs_…``)."""
        conn = database(self)
        self.assertFalse(plan_state.has_feature_layers(conn))
        add(conn, "gis_dom_dominios")
        add(conn, "res_phs_phs_001", version=V01)
        add(conn, "gis_fea_vieja", status="discarded")
        self.assertFalse(plan_state.has_feature_layers(conn))
        add(conn, "gis_fea_fases")
        self.assertTrue(plan_state.has_feature_layers(conn))

    def test_has_plan_needs_a_row_in_the_plan_table(self) -> None:
        """RF-022-28 (UI-13): ``has_plan`` es falso sin la tabla de planes (un proyecto que nunca tuvo uno) y con la tabla vacía, y cierto con una fila (un plan del proyecto)."""
        conn = database(self)
        self.assertFalse(plan_state.has_plan(conn))
        conn.execute("CREATE TABLE res_plan (fid INTEGER PRIMARY KEY, uid TEXT, code TEXT, name TEXT, created_by TEXT, created_at TEXT)")
        self.assertFalse(plan_state.has_plan(conn))
        conn.execute("INSERT INTO res_plan (uid, code, name, created_by, created_at) VALUES ('u', 'pl01', 'Plan', 'p', 't')")
        self.assertTrue(plan_state.has_plan(conn))

    def test_a_project_of_schema_2_without_versions_has_no_phases_and_does_not_fail(self) -> None:
        """RF-022-28: en un proyecto del esquema 2 (sin versiones: ``gb_dataset`` sin ``version_uid``) no hay particiones de una versión: ``has_phases`` es falso, no un error; y sin la tabla de
        datos, tampoco falla ninguna de las tres."""
        conn = database(self, versions=False)
        add(conn, "res_phs_phs_001")
        self.assertFalse(plan_state.has_phases(conn, V01))
        self.assertFalse(plan_state.has_feature_layers(database(self, versions=False)))
        empty = sqlite3.connect(":memory:")
        self.addCleanup(empty.close)
        self.assertEqual((plan_state.has_phases(empty, V01), plan_state.has_feature_layers(empty), plan_state.has_plan(empty)), (False, False, False))

    def test_advance_codes_are_the_plans_with_a_live_advances_table_in_that_version(self) -> None:
        """RF-022-27, RF-022-28 (T43; UI-13): ``advance_codes`` da los códigos de los planes cuya tabla ``res_adv_…`` está **viva en esa versión** (los avances creados: lo que ``Exportar el plan…``
        puede exportar), por orden; no cuenta las toneladas (``res_atn_…``), la capa propuesta (``res_apx_…``), las de otra versión ni las descartadas o sustituidas; sin versión, ninguno;
        ``has_advances`` es cierto si hay alguno."""
        conn = database(self)
        self.assertEqual(plan_state.advance_codes(conn, V01), ())
        self.assertFalse(plan_state.has_advances(conn, V01))
        add(conn, "res_atn_pl01", version=V01)
        add(conn, "res_apx_pl01", version=V01)
        add(conn, "res_adv_pl03", version=V02)
        add(conn, "res_adv_pl04", version=V01, status="discarded")
        add(conn, "res_adv_pl05", version=V01, status="superseded")
        self.assertEqual(plan_state.advance_codes(conn, V01), ())
        self.assertFalse(plan_state.has_advances(conn, V01))
        add(conn, "res_adv_pl02", version=V01)
        add(conn, "res_adv_pl01", version=V01)
        self.assertEqual(plan_state.advance_codes(conn, V01), ("pl01", "pl02"))
        self.assertTrue(plan_state.has_advances(conn, V01))
        self.assertEqual(plan_state.advance_codes(conn, V02), ("pl03",))
        self.assertEqual(plan_state.advance_codes(conn, ""), (), "los avances son de una versión")
        self.assertFalse(plan_state.has_advances(conn, ""))

    def test_advance_codes_do_not_fail_without_the_table_or_in_schema_2(self) -> None:
        """RF-022-28 (UI-13): sin la tabla de datos o en un proyecto del esquema 2 (sin versiones), ``advance_codes`` y ``has_advances`` dicen que no hay, no fallan."""
        empty = sqlite3.connect(":memory:")
        self.addCleanup(empty.close)
        self.assertEqual((plan_state.advance_codes(empty, V01), plan_state.has_advances(empty, V01)), ((), False))
        old = database(self, versions=False)
        add(old, "res_adv_pl01")
        self.assertEqual((plan_state.advance_codes(old, V01), plan_state.has_advances(old, V01)), ((), False))

    def test_has_surfaces_looks_for_a_live_grid_of_the_project_or_of_the_version_that_is_not_a_result_of_res(self) -> None:
        """RF-022-28 (T43; UI-13): ``has_surfaces`` es cierto si hay una rejilla viva del proyecto o de **esa** versión que no es un resultado de ``res`` (las superficies que ofrece la cubicación: lo que
        «Avances por periodo…» necesita como partida); falso sin ninguna, con las de otra versión, descartadas, vectoriales o de ``res`` (excavaciones, MDT, diferencias), y sin la tabla de datos; en el
        esquema 2 (sin versiones), las del proyecto."""
        conn = database(self)
        conn.execute("ALTER TABLE gb_dataset ADD COLUMN kind TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE gb_dataset ADD COLUMN module TEXT NOT NULL DEFAULT ''")

        def grid(name: str, *, kind: str = "raster", module: str = "gis", version: str = "", status: str = "current") -> None:
            conn.execute("INSERT INTO gb_dataset (uid, name, status, version_uid, kind, module) VALUES (?, ?, ?, ?, ?, ?)", (f"uid-{name}", name, status, version, kind, module))

        self.assertFalse(plan_state.has_surfaces(conn, V01))
        grid("gis_fea_capa", kind="vector")
        grid("res_exc_pl01_a1", module="res", version=V01)
        grid("gis_dtm_otra", version=V02)
        grid("gis_dtm_vieja", status="discarded")
        self.assertFalse(plan_state.has_surfaces(conn, V01))
        grid("gis_dtm_partida")
        self.assertTrue(plan_state.has_surfaces(conn, V01), "una del proyecto")
        self.assertTrue(plan_state.has_surfaces(conn, ""), "sin versión, las del proyecto")
        other = database(self)
        other.execute("ALTER TABLE gb_dataset ADD COLUMN kind TEXT NOT NULL DEFAULT ''")
        other.execute("ALTER TABLE gb_dataset ADD COLUMN module TEXT NOT NULL DEFAULT ''")
        other.execute("INSERT INTO gb_dataset (uid, name, status, version_uid, kind, module) VALUES ('u', 'gis_dtm_mia', 'current', ?, 'raster', 'gis')", (V02,))
        self.assertFalse(plan_state.has_surfaces(other, V01))
        self.assertTrue(plan_state.has_surfaces(other, V02), "la de esa versión")
        empty = sqlite3.connect(":memory:")
        self.addCleanup(empty.close)
        self.assertFalse(plan_state.has_surfaces(empty, V01))
        old = database(self, versions=False)
        old.execute("ALTER TABLE gb_dataset ADD COLUMN kind TEXT NOT NULL DEFAULT ''")
        old.execute("ALTER TABLE gb_dataset ADD COLUMN module TEXT NOT NULL DEFAULT ''")
        old.execute("INSERT INTO gb_dataset (uid, name, status, kind, module) VALUES ('u', 'gis_dtm_vieja', 'current', 'raster', 'gis')")
        self.assertTrue(plan_state.has_surfaces(old, V01), "el esquema 2: las del proyecto")


class PartitionChoiceTest(unittest.TestCase):
    """Qué partición propone «Avances por periodo…» y qué le falta a la elegida (spec 022, T62; M-4; RF-022-10, RF-022-13; UI-03, UI-09)."""

    OLD = ("phs_001", ("B", "C"))
    NEW = ("phs_002", ("A", "B", "C"))

    def test_a_the_newest_partition_that_has_every_phase_the_plan_asks_for_is_proposed(self) -> None:
        """RF-022-10, UI-03 (M-4): con dos particiones, la propuesta es la **más reciente** y, si el plan pide fases que no todas tienen, la más reciente **que las tiene todas**; si ninguna las tiene
        todas, la más reciente (el aviso del diálogo dice qué falta)."""
        suggest = plan_state.suggest_partition
        self.assertEqual(suggest([self.OLD, self.NEW], ["A", "B"]), "phs_002")
        self.assertEqual(suggest([self.NEW, ("phs_003", ("C",))], ["A", "C"]), "phs_002", "la más reciente que las tiene todas, aunque haya una posterior")
        self.assertEqual(suggest([self.OLD, ("phs_003", ("C",))], ["A"]), "phs_003", "ninguna las tiene: la más reciente")
        self.assertEqual(suggest([self.OLD, self.NEW], []), "phs_002", "sin fases pedidas: la más reciente")
        self.assertIsNone(suggest([], ["A"]), "sin particiones, ninguna")

    def test_b_the_partition_of_the_active_phase_object_wins_only_when_it_serves_the_plan(self) -> None:
        """RF-022-10, UI-03 (M-4): la partición del objeto ``PHASE`` activo de la vista (lo que la persona está mirando) manda si tiene todas las fases del plan —como hasta ahora—, pero **no** si no las
        tiene: el H3 proponía la más antigua porque su objeto estaba activo, y el plan pedía una fase que ella no tenía."""
        suggest = plan_state.suggest_partition
        self.assertEqual(suggest([self.OLD, self.NEW], ["B"], active="phs_001"), "phs_001", "sirve: se respeta")
        self.assertEqual(suggest([self.OLD, self.NEW], ["A"], active="phs_001"), "phs_002", "no sirve: la más reciente que sí")
        self.assertEqual(suggest([self.OLD, self.NEW], [], active="phs_001"), "phs_001", "sin fases pedidas, la activa")
        self.assertEqual(suggest([self.OLD, self.NEW], ["A"], active="phs_999"), "phs_002", "una activa que no es candidata no cuenta")

    def test_c_the_phases_a_partition_lacks_are_listed_by_front_in_order_without_repeats(self) -> None:
        """RF-022-10, RF-022-13, UI-09 (M-4): ``missing_phases`` da, por frente y en el orden del plan, cada fase de su dominio que la partición no tiene; ninguna repetida; vacío si las tiene todas."""
        found = plan_state.missing_phases([("Frente oeste", ["A", "B"]), ("Frente este", ["B", "D", "A"])], ["B", "C"])
        self.assertEqual(found, (("Frente oeste", "A"), ("Frente este", "D"), ("Frente este", "A")))
        self.assertEqual(plan_state.missing_phases([("F1", ["A", "A"])], []), (("F1", "A"),), "una fase repetida en el dominio, una vez")
        self.assertEqual(plan_state.missing_phases([("F1", ["A"])], ["A"]), ())
        self.assertEqual(plan_state.missing_phases([], ["A"]), ())


class PhaseNamesTest(unittest.TestCase):
    """Los nombres de las fases de una partición, leídos sin su geometría (T62; M-4)."""

    def test_the_names_of_the_phases_of_a_partition_table_are_read_in_order(self) -> None:
        """RF-022-10 (M-4): ``phases_layer.read_phase_names`` da el nombre de cada fila de la tabla ``res_phs_…`` en el orden de su ``fid``, sin leer su geometría; ninguno si la tabla no existe; y
        rechaza un nombre de tabla que no es de una partición (nunca se arma SQL con él)."""
        phases_layer = import_geoblender("reserves.phases_layer")
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        self.assertEqual(phases_layer.read_phase_names(conn, "res_phs_phs_001"), ())
        conn.execute('CREATE TABLE "res_phs_phs_001" (fid INTEGER PRIMARY KEY, geom BLOB, name TEXT)')
        conn.executemany('INSERT INTO "res_phs_phs_001" (name) VALUES (?)', [("B",), ("A",), ("Resto",)])
        self.assertEqual(phases_layer.read_phase_names(conn, "res_phs_phs_001"), ("B", "A", "Resto"))
        with self.assertRaises(ValueError):
            phases_layer.read_phase_names(conn, 'res_phs_x"; DROP TABLE gb_dataset; --')


if __name__ == "__main__":
    unittest.main()
