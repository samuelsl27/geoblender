# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que el dominio lee del balance de tierras para la ficha de un destino, sin Blender ni proyecto real (spec 031, T26; HU-031-2; RF-031-13, RF-031-14, RF-031-19; RF-015-25; UI-25; plan 031 §5.5).

La ficha de un destino (``bl.ui.dump_card``) enseña **su sitio en el balance**: lo colocado, su capacidad y lo libre, el déficit o la holgura, el K máximo admisible, **«obsoleto» con su causa** y la
**hipótesis que cierra el balance** (UI-25: donde se mira, no tras un submenú). ``reserves.balance_card`` lo lee de lo guardado, con una base en memoria (las pruebas con proyecto, en el H2:
``tests/blender/milestone_dump_h2.py``):

- (a) el balance de la versión que incluye el destino sale con su nombre, su causa de obsolescencia (la que da quien llama: aquí una de prueba), lo que se colocó en el destino y su sitio en el
  balance; uno que no lo incluye, o de otra versión, o ya sustituido, no sale.
- (b) la hipótesis que cerró (o abrió) el balance al recalcularlo sale **de lo que guardó la operación** con su motivo, su tipo y quién lo decidió, tal como lo escribió el cálculo.
- (c) sin K el balance no tiene déficit ni K máximo: salen vacíos (no se supone ningún K).

Y, de la T30 (el panel «Rellenos y escombreras»; RF-031-13; UI-25), lo que dice la caja «Balance» **de un plan** (``read_plan_balance``):

- (d) el balance vigente del plan en la versión sale con su nombre, su causa de obsolescencia, el déficit o la holgura y el K máximo **acumulados** al último periodo y su hipótesis; sin balance del plan, de
  otra versión o ya sustituido, ``None``; sin K, el déficit y el K máximo salen vacíos.
"""

from __future__ import annotations

import json
import sqlite3
import unittest

from tests.support.package import import_geoblender

balance_card = import_geoblender("reserves.balance_card")
balance_model = import_geoblender("reserves.balance_model")
balance_store = import_geoblender("reserves.balance_store")
messages = import_geoblender("reserves.messages")

VERSION = "ver-1"
DUMP = "DMP-001"
OPERATION = "op-bal"


def _project(*, message: str = "", dumps: dict[str, str] | None = None, version: str = VERSION, status: str = "current") -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE gb_operation (uid TEXT, settings TEXT, message TEXT)")
    conn.execute("CREATE TABLE gb_dataset (fid INTEGER PRIMARY KEY, uid TEXT, name TEXT, locator TEXT, status TEXT, version_uid TEXT, operation_uid TEXT)")
    settings = json.dumps({"code": "plan_a", "name": "Plan A", "sha256": {}, "others": [], "dumps": {DUMP: "Escombrera A"} if dumps is None else dumps})
    conn.execute("INSERT INTO gb_operation VALUES (?, ?, ?)", (OPERATION, settings, message))
    conn.execute("INSERT INTO gb_dataset (uid, name, locator, status, version_uid, operation_uid) VALUES ('d1', 'res_bal_plan_a', 'res_bal_plan_a_v01', ?, ?, ?)", (status, version, OPERATION))
    conn.execute('CREATE TABLE "res_bal_plan_a_v01" (fid INTEGER PRIMARY KEY, period TEXT, cumulative INTEGER, dump TEXT, unit TEXT, quantity TEXT, value REAL, unit_code TEXT, note TEXT)')
    rows = [
        ("ene", 0, None, None, "deficit_m3", 0.0, "m3", None), ("ene", 0, DUMP, None, "capacity_m3", 700000.0, "m3", None), ("ene", 0, DUMP, None, "placed_m3", 300000.0, "m3", None),
        ("ene", 0, DUMP, None, "free_after_m3", 400000.0, "m3", None), ("ene", 0, DUMP, None, "cumulative_m3", 300000.0, "m3", None), ("ene", 0, DUMP, None, "priority", 1.0, "-", None),
        ("ene", 1, None, None, "deficit_m3", 0.0, "m3", None), ("ene", 1, None, None, "kmax", 1.31, "-", None),
        ("mar", 0, None, None, "deficit_m3", 12000.5, "m3", None), ("mar", 0, DUMP, None, "capacity_m3", 700000.0, "m3", None), ("mar", 0, DUMP, None, "placed_m3", 400000.0, "m3", None),
        ("mar", 0, DUMP, None, "free_after_m3", 0.0, "m3", None), ("mar", 0, DUMP, None, "cumulative_m3", 700000.0, "m3", None), ("mar", 0, DUMP, None, "priority", 1.0, "-", None),
        ("mar", 1, None, None, "deficit_m3", 12000.5, "m3", None), ("mar", 1, None, None, "kmax", 1.19, "-", None)]
    conn.executemany('INSERT INTO "res_bal_plan_a_v01" (period, cumulative, dump, unit, quantity, value, unit_code, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)', rows)
    return conn


def _cause(_conn: sqlite3.Connection, _operation: str, language: str) -> str:
    return "" if language == "none" else "cambió un K" if language == "es" else "a K changed"


def _hypothesis(direction: str = "closed", reason: str | None = "Ensayo de campo de 2026", who: str = "Samuel (IMGA)") -> str:
    """El mensaje de una operación que cerró el balance por una hipótesis, **escrito por el propio cálculo** (``balance_store``): el resumen y el motivo del cambio."""
    finding = balance_model.HypothesisFinding(messages.Named("Esponjado (K) de «Estéril 1»", "Swell (K) of «Waste 1»"), 1.35, 1.2, 69121.2, direction, "res.k.u1")
    change = balance_store.HypothesisChange(finding, "ADOPTADO", reason, who)
    head = "Balance «Plan A» (plan_a): 2 periodos y 1 destinos; estéril esponjado 700.000 m³, colocado 700.000 m³."
    return " ".join([head, finding.finding("mar").text("es"), change.text("es")])


class DumpBalanceTest(unittest.TestCase):
    def test_a_the_balance_of_the_version_with_the_dump_gives_its_place_in_it(self) -> None:
        """RF-031-19, RF-031-13 (a): del balance vigente de la versión que incluye el destino salen su nombre, su causa de obsolescencia (en el idioma pedido), lo que se colocó en el destino, su
        capacidad, lo libre al final y el déficit y el K máximo **acumulados** del último periodo; uno que no incluye el destino, de otra versión o sustituido no sale."""
        conn = _project()
        found = balance_card.read_dump_balances(conn, VERSION, DUMP, language="es", cause_of=_cause)
        self.assertEqual(len(found), 1)
        item = found[0]
        self.assertEqual((item.code, item.name, item.operation_uid, item.stale_cause), ("plan_a", "Plan A", OPERATION, "cambió un K"))
        self.assertEqual((item.capacity_m3, item.placed_m3, item.free_m3, item.priority), (700000.0, 700000.0, 0.0, 1))
        self.assertEqual((item.deficit_m3, item.k_max), (12000.5, 1.19))
        self.assertEqual(balance_card.read_dump_balances(conn, VERSION, DUMP, language="en", cause_of=_cause)[0].stale_cause, "a K changed")
        self.assertEqual(balance_card.read_dump_balances(conn, VERSION, DUMP, language="none", cause_of=_cause)[0].stale_cause, "", "al día: sin causa")
        self.assertEqual(balance_card.read_dump_balances(conn, VERSION, "DMP-009", language="es", cause_of=_cause), (), "un destino que el balance no incluye")
        self.assertEqual(balance_card.read_dump_balances(conn, "otra", DUMP, language="es", cause_of=_cause), (), "otra versión")
        self.assertEqual(balance_card.read_dump_balances(_project(status="superseded"), VERSION, DUMP, language="es", cause_of=_cause), (), "un dato sustituido no es el vigente")

    def test_b_the_hypothesis_is_what_the_calculation_recorded(self) -> None:
        """RF-031-14, UI-25 (b): la hipótesis que cerró el balance sale **con el texto que escribió el cálculo** (parámetro por su nombre, valor anterior, nuevo y efecto) y **su motivo, su tipo y
        quién la decidió**; una hipótesis que lo abre, también; sin ella, nada; un cambio confirmado sin motivo dice que consta sin motivo."""
        closed = balance_card.read_dump_balances(_project(message=_hypothesis()), VERSION, DUMP, language="es", cause_of=_cause)[0]
        self.assertEqual(len(closed.hypotheses), 2, "el aviso y el motivo del cambio")
        self.assertTrue(closed.hypotheses[0].startswith("Una hipótesis está cerrando el balance"))
        self.assertIn("Esponjado (K) de «Estéril 1»", closed.hypotheses[0])
        self.assertIn("121,2 m³", closed.hypotheses[0])
        self.assertEqual(closed.hypotheses[1], "Motivo del cambio de «Esponjado (K) de «Estéril 1»»: Ensayo de campo de 2026 (ADOPTADO, Samuel (IMGA)).")
        opened = balance_card.read_dump_balances(_project(message=_hypothesis("opened", None)), VERSION, DUMP, language="es", cause_of=_cause)[0]
        self.assertTrue(opened.hypotheses[0].startswith("Una hipótesis está abriendo un déficit"))
        self.assertIn("consta sin motivo anotado", opened.hypotheses[1])
        self.assertEqual(balance_card.read_dump_balances(_project(message="Balance «Plan A» (plan_a): 2 periodos."), VERSION, DUMP, language="es", cause_of=_cause)[0].hypotheses, ())

    def test_c_without_a_k_there_is_no_deficit_and_no_maximum_k(self) -> None:
        """RF-031-10 (c): si el balance no tiene déficit ni K máximo (sin K de una unidad, las filas van vacías), salen vacíos: nunca se supone un valor."""
        conn = _project()
        conn.execute("UPDATE \"res_bal_plan_a_v01\" SET value = NULL, note = 'res.balance_k_missing' WHERE quantity IN ('deficit_m3', 'kmax')")
        item = balance_card.read_dump_balances(conn, VERSION, DUMP, language="es", cause_of=_cause)[0]
        self.assertEqual((item.deficit_m3, item.k_max), (None, None))
        self.assertEqual(item.placed_m3, 700000.0)


class PlanBalanceTest(unittest.TestCase):
    def test_d_the_balance_of_a_plan_gives_its_state_its_deficit_or_slack_and_its_maximum_k(self) -> None:
        """RF-031-13, RF-031-19, UI-25 (d, T30): del balance vigente del plan en la versión salen su nombre, su causa de obsolescencia (en el idioma pedido), el déficit y el K máximo acumulados del último
        periodo y, con la holgura de un balance que cabe, su cifra y su porcentaje; el de otro plan, el de otra versión y uno sustituido no salen (``None``); sin K, el déficit y el K máximo salen vacíos."""
        conn = _project()
        found = balance_card.read_plan_balance(conn, VERSION, "plan_a", language="es", cause_of=_cause)
        assert found is not None
        self.assertEqual((found.code, found.name, found.operation_uid, found.stale_cause), ("plan_a", "Plan A", OPERATION, "cambió un K"))
        self.assertEqual((found.deficit_m3, found.k_max, found.slack_m3, found.slack_pct, found.hypotheses), (12000.5, 1.19, None, None, ()))
        self.assertEqual(balance_card.read_plan_balance(conn, VERSION, "plan_a", language="en", cause_of=_cause).stale_cause, "a K changed")  # type: ignore[union-attr]
        self.assertEqual(balance_card.read_plan_balance(conn, VERSION, "plan_a", language="none", cause_of=_cause).stale_cause, "", "al día: sin causa")  # type: ignore[union-attr]
        self.assertIsNone(balance_card.read_plan_balance(conn, VERSION, "plan_b", language="es", cause_of=_cause), "un plan sin balance")
        self.assertIsNone(balance_card.read_plan_balance(conn, "otra", "plan_a", language="es", cause_of=_cause), "otra versión")
        self.assertIsNone(balance_card.read_plan_balance(_project(status="superseded"), VERSION, "plan_a", language="es", cause_of=_cause), "un dato sustituido no es el vigente")
        conn.execute("UPDATE \"res_bal_plan_a_v01\" SET value = 0.0 WHERE quantity = 'deficit_m3'")
        conn.executemany('INSERT INTO "res_bal_plan_a_v01" (period, cumulative, dump, unit, quantity, value, unit_code, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                         [("mar", 1, None, None, "slack_m3", 25000.0, "m3", None), ("mar", 1, None, None, "slack_pct", 3.5, "%", None)])
        fits = balance_card.read_plan_balance(conn, VERSION, "plan_a", language="es", cause_of=_cause)
        assert fits is not None
        self.assertEqual((fits.deficit_m3, fits.slack_m3, fits.slack_pct, fits.k_max), (0.0, 25000.0, 3.5, 1.19))

    def test_e_the_hypothesis_and_the_missing_k_of_a_plan_balance(self) -> None:
        """RF-031-10, RF-031-14, UI-25 (e, T30): la hipótesis que cerró el balance sale con el texto que escribió el cálculo; sin K, el déficit y el K máximo salen vacíos (nunca se supone un valor)."""
        found = balance_card.read_plan_balance(_project(message=_hypothesis()), VERSION, "plan_a", language="es", cause_of=_cause)
        assert found is not None
        self.assertEqual(len(found.hypotheses), 2, "el aviso y el motivo del cambio")
        conn = _project()
        conn.execute("UPDATE \"res_bal_plan_a_v01\" SET value = NULL, note = 'res.balance_k_missing' WHERE quantity IN ('deficit_m3', 'kmax')")
        item = balance_card.read_plan_balance(conn, VERSION, "plan_a", language="es", cause_of=_cause)
        assert item is not None
        self.assertEqual((item.deficit_m3, item.k_max), (None, None))


class ReadableCauseTest(unittest.TestCase):
    def test_f_the_internal_data_of_a_cause_are_named_for_a_person(self) -> None:
        """UI-08, UI-25 (f, T30): la causa de obsolescencia del balance nombra **lo que cambió por su nombre de persona**: las tablas del plan del balance, la curva de un destino (sin su código), una cubicación y
        un plan de avances, en los dos idiomas; el nombre de un parámetro (que ya sale leído) y lo que no reconoce quedan tal cual, y nunca sale ``res_balplan`` ni ``des_dcc``."""
        cases = {"cambió «res_balplan_open»": ("cambió «destinos abiertos del plan del balance»", "cambió «open dumps of the balance plan»"),
                 "cambió «res_balplan_period» y «res_balplan_adj»": ("cambió «periodos del plan del balance» y «excedentes del plan del balance»", "cambió «periods of the balance plan» y «surplus of the balance plan»"),
                 "cambió «des_dcc_dmp_001»": ("cambió «capacidad de un destino»", "cambió «capacity of a dump»"),
                 "cambió «res_vol_cubicacion_enero»": ("cambió «cubicación cubicacion enero»", "cambió «cubication cubicacion enero»"),
                 "cambió «res_adv_plan_a»": ("cambió «avances plan a»", "cambió «advances plan a»"),
                 "cambió Esponjado (K) de «Estéril 1»": ("cambió Esponjado (K) de «Estéril 1»", "cambió Esponjado (K) de «Estéril 1»"),
                 "cambió «otro_dato_raro»": ("cambió «otro_dato_raro»", "cambió «otro_dato_raro»")}
        for text, (es, en) in cases.items():
            with self.subTest(text=text):
                self.assertEqual(balance_card.readable_cause(text, "es"), es)
                self.assertEqual(balance_card.readable_cause(text, "en"), en)
        for language in ("es", "en"):
            found = balance_card.readable_cause("cambió «res_balplan_open» y «des_dcc_dmp_002»", language)
            self.assertNotIn("res_balplan", found)
            self.assertNotIn("des_dcc", found)


class VersionBalancesTest(unittest.TestCase):
    def test_g_the_balances_of_a_version_give_their_periods_their_dumps_and_what_each_placed(self) -> None:
        """RF-031-17, RF-031-19, RF-031-22, UI-04, UI-25 (g, T31): de los balances vigentes de la versión salen, para los diálogos «Estado de los destinos…» y «Cerrar al volumen del balance…», su código, su nombre, el nombre de su
        tabla, la causa de que esté obsoleto, sus periodos en su orden y cada destino con su prioridad, su capacidad y **lo colocado hasta el último periodo**; uno de otra versión o sustituido no sale."""
        conn = _project()
        found = balance_card.read_version_balances(conn, VERSION, language="es", cause_of=_cause)
        self.assertEqual(len(found), 1)
        item = found[0]
        self.assertEqual((item.code, item.name, item.table, item.operation_uid, item.stale_cause), ("plan_a", "Plan A", "res_bal_plan_a", OPERATION, "cambió un K"))
        self.assertEqual(item.periods, ("ene", "mar"))
        (dump,) = item.dumps
        self.assertEqual((dump.code, dump.name, dump.priority, dump.capacity_m3, dump.placed_m3), (DUMP, "Escombrera A", 1, 700000.0, 700000.0))
        self.assertEqual(balance_card.read_version_balances(conn, VERSION, language="none", cause_of=_cause)[0].stale_cause, "", "al día: sin causa")
        self.assertEqual(balance_card.read_version_balances(conn, "otra", language="es", cause_of=_cause), ())
        self.assertEqual(balance_card.read_version_balances(_project(status="superseded"), VERSION, language="es", cause_of=_cause), (), "un dato sustituido no es el vigente")
        sinless = _project()
        sinless.execute("UPDATE \"res_bal_plan_a_v01\" SET value = NULL, note = 'res.balance_k_missing' WHERE quantity = 'cumulative_m3'")
        self.assertIsNone(balance_card.read_version_balances(sinless, VERSION, language="es", cause_of=_cause)[0].dumps[0].placed_m3, "sin K no hay volumen colocado: no se supone ninguno")


if __name__ == "__main__":
    unittest.main()
