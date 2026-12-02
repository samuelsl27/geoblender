# SPDX-License-Identifier: GPL-3.0-or-later
"""Cuándo una curva de destino obsoleta **solo por su propio ciclo** vale para recalcular el balance (spec 031, T23b; RF-031-13, RF-031-17, RF-022-15; H-19 y T-4 del plan 031).

Con el plan de la 022 declarando los estados como su relleno, el ciclo es destino → curva → balance → estado → plan (la excavación) → destino: lo que hace obsoleto al balance hace obsoleto,
por herencia, al destino que lo alimenta. ``reserves.balance_cycle.settles_with`` dice si la operación que escribió la curva sigue obsoleta **solo** porque cuelga del balance que se recalcula
(sin causa directa propia y con todo lo obsoleto de lo que lee dentro del ciclo): una causa ajena (un parámetro del destino cambiado otra vez, un dato de fuera obsoleto) lo niega.

El proyecto es el sintético de ``test_graph`` (sin Blender): cinco tipos de operación de prueba hacen de destino (``step_a``), balance (``step_b``), estado (``step_c``) y plan de la 022 (``step_d``),
y ``res.edit`` de un dato de fuera del ciclo; el hash de lo que reescribe el plan es el mismo (la excavación no depende de lo declarado).
"""

from __future__ import annotations

from typing import Any

from tests.support.package import import_geoblender
from tests.unit.core.provenance.test_graph import GraphCase

graph_mod = import_geoblender("core.provenance.graph")
cycle = import_geoblender("reserves.balance_cycle")


class CycleProject(GraphCase):
    """P0 escribe la excavación ``res_e``; el destino D1 (parámetro ``res.production``) la lee y escribe la curva ``res_curve``; el balance B1 la lee y escribe ``res_bal``; el estado S1 lee el balance;
    y el plan P1 (que sustituye a P0) lee el estado y **reescribe la misma excavación**: el ciclo está cerrado."""

    def build(self, *, outside: bool = False) -> dict[str, Any]:
        found: dict[str, Any] = {}
        if outside:
            found["x"] = self.run_op("res.edit", {"res_ext": [7.0]}, params=["res.density"])
        found["p0"] = self.run_op("res.step_d", {"res_e": [1.0, 2.0]})
        found["d1"] = self.run_op("res.step_a", {"res_curve": [3.0]}, reads=["res_e", *(["res_ext"] if outside else [])], params=["res.production"])
        found["b1"] = self.run_op("res.step_b", {"res_bal": [4.0]}, reads=["res_curve"])
        found["s1"] = self.run_op("res.step_c", {"res_stage": [5.0]}, reads=["res_bal"])
        found["p1"] = self.run_op("res.step_d", {"res_e": [1.0, 2.0]}, reads=["res_stage"], supersedes=found["p0"].uid)
        return found

    def remake_destination(self, found: dict[str, Any], *, outside: bool = False) -> Any:
        """El destino recalculado (lee la excavación y el valor de hoy): su curva cambia de contenido."""
        return self.run_op("res.step_a", {"res_curve": [3.5]}, reads=["res_e", *(["res_ext"] if outside else [])], params=["res.production"], supersedes=found["d1"].uid)

    def settles(self, writer: Any, balance: Any) -> bool:
        with self.project.read() as conn:
            return bool(cycle.settles_with(conn, writer.uid, balance.uid))


class HangingTest(CycleProject):
    def test_a_the_operations_that_hang_from_the_balance_are_the_balance_and_what_reads_it_down_to_the_destination(self) -> None:
        """El cierre hacia abajo del balance: él, el estado, el plan (que lee el estado) y el destino (que lee la excavación del plan); no la excavación anterior ni lo de fuera."""
        found = self.build(outside=True)
        with self.project.read() as conn:
            graph = graph_mod.load_graph(conn)
        below = cycle.hanging_from(graph, found["b1"].uid)
        self.assertEqual(below, {found[key].uid for key in ("b1", "s1", "p1", "d1")})
        self.assertNotIn(found["p0"].uid, below)
        self.assertNotIn(found["x"].uid, below)


class SettlesTest(CycleProject):
    def test_a_a_destination_stale_only_through_the_cycle_settles(self) -> None:
        """H-19: cambiado el parámetro del destino, el destino rehecho (lee el valor de hoy) sigue obsoleto por lo que hereda del plan, que cuelga del balance; **es el ciclo**."""
        found = self.build()
        self.change("res.production", 150000.0)
        remade = self.remake_destination(found)
        stale = self.stale()
        self.assertIn(remade.uid, stale.operations, "el destino rehecho hereda lo obsoleto del plan por la excavación")
        self.assertTrue(self.settles(remade, found["b1"]))

    def test_b_a_cause_of_its_own_denies_it(self) -> None:
        """Una causa **directa** del destino (el parámetro cambió otra vez después de calcularlo) no es del ciclo: se rechaza."""
        found = self.build()
        self.change("res.production", 150000.0)
        remade = self.remake_destination(found)
        self.change("res.production", 160000.0)
        self.assertFalse(self.settles(remade, found["b1"]))

    def test_c_the_destination_that_was_never_remade_is_denied_for_its_own_parameter(self) -> None:
        """El destino sin rehacer (el parámetro cambió y aún lo lee con el valor viejo) tiene su causa directa: se rechaza."""
        found = self.build()
        self.change("res.production", 150000.0)
        self.assertFalse(self.settles(found["d1"], found["b1"]))

    def test_d_stale_data_from_outside_the_cycle_denies_it(self) -> None:
        """Lo que el destino lee de **fuera del ciclo** y está obsoleto (su productor lo está por otro parámetro) no es del ciclo: se rechaza aunque el resto sí lo sea."""
        found = self.build(outside=True)
        self.change("res.production", 150000.0)
        self.change("res.density", 3.0)
        remade = self.remake_destination(found, outside=True)
        stale = self.stale()
        self.assertIn(found["x"].uid, stale.operations, "el dato de fuera está obsoleto por la densidad")
        self.assertFalse(self.settles(remade, found["b1"]))

    def test_e_a_destination_that_does_not_hang_from_the_balance_is_denied(self) -> None:
        """Sin ciclo (el destino no lee nada que cuelgue del balance), cualquier obsolescencia es ajena: se rechaza."""
        found = self.build()
        self.change("res.production", 150000.0)
        other = self.run_op("res.step_a", {"res_other": [9.0]}, params=["res.production"])
        self.assertNotIn(other.uid, self.stale().operations, "al día: ninguna causa, ni propia ni heredada")
        self.assertFalse(self.settles(other, found["b1"]), "no cuelga del balance: no es de su ciclo")

    def test_f_an_unknown_operation_is_denied(self) -> None:
        found = self.build()
        with self.project.read() as conn:
            self.assertFalse(cycle.settles_with(conn, "no-existe", found["b1"].uid))
            self.assertFalse(cycle.settles_with(conn, found["d1"].uid, "no-existe"))


if __name__ == "__main__":
    import unittest

    unittest.main()
