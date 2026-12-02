# SPDX-License-Identifier: GPL-3.0-or-later
"""La operación de las toneladas de los avances, lo que no necesita proyecto (spec 022, T33; RF-022-20, RF-022-22 y RF-022-25): las filas de la cubicación por periodo, un caso con 150.000 m³ de déficit, que ya no queda ningún tipo sin comportamiento y las declaraciones de procedencia.

Las clases con proyecto (``FlowTest``, ``TwoPlansTest``, ``CancelTest`` y ``AskAgainTest``; ≈ 17 s) pasaron al paso «hito» en la T63 (B-2, DIFF-022g; plan 022 §7.4): están en ``milestone_advance_tonnage_op.py``, que ``tools/check.py --completo`` ejecuta."""

from __future__ import annotations

import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from tests.support.package import import_geoblender
from tests.unit.reserves import milestone_advance_reproduce as base
from tests.unit.reserves import test_advance_tonnage as tt

advance_figures = import_geoblender("reserves.advance_figures")
advance_tonnage = import_geoblender("reserves.advance_tonnage")
tonnage_op = import_geoblender("reserves.advance_tonnage_op")
provenance = import_geoblender("reserves.provenance")
res_reproduce = import_geoblender("reserves.reproduce")
res_store = import_geoblender("reserves.store")
core_ops = import_geoblender("core.provenance.operations")
core_recompute = import_geoblender("core.provenance.recompute")
figures_mod = import_geoblender("core.provenance.figures")
reproduce = import_geoblender("core.versions.reproduce")


def drain(steps: Iterator[Any]) -> Any:
    """Los pasos de ``steps`` hasta el final: lo último que llevó un ``Progress`` en ``result``."""
    return base.drain(steps)


class PureTest(unittest.TestCase):
    """RF-022-20, RF-022-22, RF-022-25: lo que no necesita proyecto."""

    def test_the_rows_of_the_cubication_are_picked_out_of_the_table_of_the_advances_by_period(self) -> None:
        """RF-022-22, P-11: de las filas de ``res_adv_`` (la cubicación de la 011, las áreas «a dos estados» y los pasos del MDT, por avance) la operación solo pesa **las de la cubicación**, por periodo y en
        el orden del plan; las áreas y los pasos del MDT no entran, y una fila de un periodo que el plan no tiene es un error del programa."""
        cubic = tt.by_hand_rows("a1", {"u1": 10.0})
        later = tt.by_hand_rows("a2", {"u1": 20.0})
        row = tt.table.Row
        area = advance_figures.AdvanceRow("a1", "*", row("*", None, None, None, None, "affected_m2", 5.0, "m2"))
        step = advance_figures.AdvanceRow("a1", "*", row("*", None, None, None, None, "mdt_net_m3", 5.0, "m3", note="net"))
        found = tonnage_op.volumes_by_period([*cubic, area, step, *later], ["a1", "a2", "a3"])
        self.assertEqual(list(found), ["a1", "a2", "a3"])
        self.assertEqual(found["a1"], tuple(cubic))
        self.assertEqual(found["a2"], tuple(later))
        self.assertEqual(found["a3"], ())
        with self.assertRaises(ValueError):
            tonnage_op.volumes_by_period(tt.by_hand_rows("a9", {"u1": 1.0}), ["a1"])

    def test_150_000_cubic_metres_of_deficit_in_two_periods_through_the_operation(self) -> None:
        """RF-022-20: tres periodos con 510.000 m³ de estéril esponjado cada uno (a mano) y las escombreras de la prueba de la T18 dan, por el cálculo que comparten «Calcular» y la operación
        (``weigh_steps``), un déficit de **150.000 m³** en el segundo y el tercero, con su aviso en cada uno y la capacidad y el déficit en la tabla; el cálculo termina (**no impide crear**)."""
        periods = {"a1": "Año 1", "a2": "Año 2", "a3": "Año 3"}
        rows = [entry for code in periods for entry in tt.by_hand_rows(code, {"u2": 200000.0, "u5": 200000.0})]
        per_period = 200000.0 * 1.25 + 200000.0 * 1.30
        self.assertEqual(per_period, 510000.0)
        wanted = {"a1": 600000.0, "a2": 2 * per_period - 150000.0, "a3": 3 * per_period - 150000.0}
        fills = tuple(advance_figures.FillCapacity(f"e{code}", f"Escombrera {code}", "dump", code, value) for code, value in wanted.items())
        result = drain(tonnage_op.weigh_steps("pl", periods, rows, tt.hand_column(), tt.hand_params(), fills))
        self.assertEqual([(item.period, item.code) for item in result.findings], [("a2", "res.advance_capacity_deficit"), ("a3", "res.advance_capacity_deficit")])
        for item in result.findings:
            tt.close(self, item.values["value"], 150000.0)
        self.assertEqual(result.capacity.period("a1").deficit_m3, 0.0)
        for code in ("a2", "a3"):
            tt.close(self, tt.find(result.table(code), "deficit_m3").value, 150000.0)
            tt.close(self, tt.find(result.table(code), "capacity_m3").value, wanted[code])
        expected = advance_tonnage.advance_tonnage(tonnage_op.volumes_by_period(rows, list(periods)), tt.hand_column(), tt.hand_params(), fills, plan="pl", period_names=periods)
        self.assertEqual(result.rows(), expected.rows())
        self.assertEqual(tonnage_op.tonnage_figures(result, "pl"), tuple(
            figures_mod.FigureSpec(item.key, item.value, item.unit, scope={"plan": "pl", **item.scope}) for item in expected.figures()))

    def test_every_type_of_the_022_has_now_its_behavior(self) -> None:
        """RF-022-25 (la trampa de las listas cerradas): ya no queda ningún tipo **sin comportamiento** (``WITHOUT_BEHAVIOR`` vacío): ``res.advance_tonnage`` está en ``RECOMPUTED`` y su recálculo y su
        reproducción ya no dicen «aún no»; ``recompute_run`` lo delega en ``advance_tonnage_op`` y rechaza lo que no es suyo."""
        self.assertEqual(sorted(set(provenance.WITHOUT_BEHAVIOR) & {"res.phases", "res.advances", "res.advance_tonnage"}), [])  # ninguno de la 022 (``res.balance``, de la 031, lo fue de la T02 a la T22)
        self.assertIn(provenance.ADVANCE_TONNAGE, res_store.RECOMPUTED)
        self.assertIn(provenance.ADVANCE_TONNAGE, res_reproduce.REPRODUCE)
        with self.assertRaises(TypeError):
            tonnage_op.recompute_advance_tonnage("petición")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            tonnage_op.recompute_advance_tonnage(core_recompute.RecomputeRequest(None, "uid-1", provenance.ADVANCES, {}, (), (), version="v"))  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            tonnage_op.recompute_advance_tonnage(core_recompute.RecomputeRequest(None, "uid-1", provenance.ADVANCE_TONNAGE, {"code": "pl"}, (), ()))  # type: ignore[arg-type]
        for bad in ("petición", reproduce.ReproduceRequest("res.volume", {}, (), {}, Path("trabajo"), None)):
            with self.assertRaises((TypeError, ValueError)):
                res_reproduce.reproduce_advance_tonnage(bad)  # type: ignore[arg-type]

    def test_the_provenance_declarations_of_the_tonnage(self) -> None:
        """RF-022-25: lo que anota la operación (``provenance.advance_tonnage_inputs``): la tabla de los avances, las del plan, la partida y cada superficie declarada con su papel y la columna; sin
        declaradas no hace falta la partida; los ajustes llevan el código, el nombre y la partida; ``ValueError`` si hay declaradas sin partida."""
        plan_tables = (core_ops.Use("res_plan", "plan"),)
        found = provenance.advance_tonnage_inputs(advances="res_adv_pl", plan_tables=plan_tables, start="gis_dtm_partida", fills={"r1": "gis_dtm_relleno", "e2": "gis_dtm_escombrera"})
        self.assertEqual([(use.item, use.role) for use in found], [("res_adv_pl", "advances"), ("res_plan", "plan"), ("gis_dtm_partida", "start"), ("gis_dtm_relleno", "fill_r1"),
                                                                    ("gis_dtm_escombrera", "fill_e2"), ("res_materials", "materials")])
        bare = provenance.advance_tonnage_inputs(advances="res_adv_pl", plan_tables=plan_tables, start=None, fills={})
        self.assertEqual([use.role for use in bare], ["advances", "plan", "materials"])
        with self.assertRaises(ValueError):
            provenance.advance_tonnage_inputs(advances="res_adv_pl", plan_tables=plan_tables, start=None, fills={"r1": "x"})
        self.assertEqual(provenance.advance_tonnage_settings(code="pl", name="Plan", start="gis_dtm_partida"), {"code": "pl", "name": "Plan", "start": "gis_dtm_partida"})


if __name__ == "__main__":
    unittest.main()
