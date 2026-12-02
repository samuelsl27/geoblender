# SPDX-License-Identifier: GPL-3.0-or-later
"""Los periodos por su nombre en lo que ``reserves`` enseña del balance, sin proyecto (spec 031, T51; hallazgo H3R-4 de ``verificacion.md`` §10.3, «y en cualquier otro sitio de la 031»; RF-031-13,
RF-031-18; UI-08).

Buscando los demás sitios de la 031 que escribían un periodo por su código salieron tres: la causa de obsolescencia de un balance tras cambiar sus excedentes (la etiqueta del parámetro de la 008 lleva los
códigos del plan y del periodo), el rechazo de un relleno de hueco sin la capacidad de un periodo en que el plan lo abre y el detalle de una fuente sin el avance de un periodo. Lo guardado no cambia: solo cómo se
escribe. Ningún cálculo ni cifra cambia.
"""

from __future__ import annotations

import sqlite3
import unittest

from tests.support.package import import_geoblender

balance_plan_store = import_geoblender("reserves.balance_plan_store")
cause_text = import_geoblender("reserves.cause_text")
messages = import_geoblender("reserves.messages")
store = import_geoblender("reserves.balance_store")

SURPLUS = "Excedentes de las compensaciones en el periodo"
CAUSE = f"cambió {SURPLUS} · plan_a · ene"


def plan_conn() -> sqlite3.Connection:
    """Las tablas del plan del balance que escribe ``reserves`` con el plan «Plan A» (``ene`` «Enero», ``feb`` sin nombre), en memoria."""
    conn = sqlite3.connect(":memory:")
    for table in (balance_plan_store.BALPLAN_TABLE, balance_plan_store.PERIOD_TABLE):
        conn.execute(balance_plan_store._DDL[table])  # noqa: SLF001 - el esquema que se escribe en el proyecto
    conn.execute("INSERT INTO res_balplan (uid, code, name, created_by, created_at) VALUES ('u', 'plan_a', 'Plan A', 'x', '2026-01-01')")
    conn.executemany("INSERT INTO res_balplan_period (plan, position, code, name, source, kind) VALUES ('plan_a', ?, ?, ?, '', 'units')", ((1, "ene", "Enero"), (2, "feb", " ")))
    return conn


class CauseTest(unittest.TestCase):
    """RF-031-13, UI-08 (H3R-4): la causa de obsolescencia que nombra un ajuste de un periodo dice el plan y el periodo por su nombre."""

    def test_the_cause_of_a_changed_surplus_names_the_plan_and_the_period(self) -> None:
        """RF-031-13, UI-08 (T51; H3R-4): «… · plan_a · ene» se lee «… · Plan A · Enero» (un periodo sin nombre, por su código); uno que ningún plan tiene queda como estaba, y **solo** los dos ajustes del balance:
        el rótulo de otra familia con los mismos códigos (un periodo de la 022) no se toca (T41)."""
        conn = plan_conn()
        self.addCleanup(conn.close)
        found = cause_text.periods_of(conn, CAUSE)
        self.assertEqual(cause_text.readable_cause(CAUSE, "es", periods=found), f"cambió {SURPLUS} · Plan A · Enero")
        english = "Internal re-excavation in the period · plan_a · ene"
        self.assertEqual(cause_text.readable_cause(english, "en", periods=cause_text.periods_of(conn, english)), "Internal re-excavation in the period · Plan A · Enero")
        for other in (f"cambió {SURPLUS} · plan_a · abril", f"cambió {SURPLUS} · plan_b · ene", "cambió Objetivo del periodo · plan_a · ene"):
            self.assertEqual(cause_text.readable_cause(other, "es", periods=cause_text.periods_of(conn, other)), other)
        unnamed = f"cambió {SURPLUS} · plan_a · feb"
        self.assertEqual(cause_text.readable_cause(unnamed, "es", periods=cause_text.periods_of(conn, unnamed)), f"cambió {SURPLUS} · Plan A · feb")

    def test_without_the_tables_of_the_plan_the_cause_stays(self) -> None:
        """RF-031-13 (T51; H3R-4): un proyecto sin balance no falla: no hay nada que nombrar."""
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        self.assertEqual(cause_text.periods_of(conn, CAUSE), {})


class HoleCapacityTest(unittest.TestCase):
    """RF-031-18, UI-08 (H3R-4): el rechazo de un hueco sin la capacidad de un periodo nombra el periodo."""

    def test_the_missing_capacity_is_named_by_the_period(self) -> None:
        """RF-031-18, UI-08 (T51; H3R-4): «no tiene la capacidad del periodo «Marzo»», no «p3»; sin nombres, el código."""
        rows = ((1000.0, 0.0, 0.0, 0.0, 0, "p1"), (1010.0, 80.0, 20.0, 10.0, 1, "p2"))
        with self.assertRaises(messages.ResError) as caught:
            store.curve_capacity("plan_a", "DMP-003", "Hueco", 3, rows, ("p1", "p2", "p3"), names={"p3": "Marzo"})
        for language in ("es", "en"):
            self.assertIn("«Marzo»", caught.exception.text_in(language))
            self.assertNotIn("«p3»", caught.exception.text_in(language))


if __name__ == "__main__":
    unittest.main()
