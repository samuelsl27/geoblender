# SPDX-License-Identifier: GPL-3.0-or-later
"""El CSV y los datos de informe del plan, lo que no necesita proyecto (spec 022, T36; RF-022-27): un frente con varias fases suma las de todas y su relación estéril/útil sale de las sumas.

Las clases con proyecto (``ReportDataTest``, ``CsvTest``, ``GuardTest``, ``PlansTest`` y ``StaleTest``; ≈ 18 s) pasaron al paso «hito» en la T63 (B-2, DIFF-022g; plan 022 §7.4): están en ``milestone_advance_export.py``, que ``tools/check.py --completo`` ejecuta."""

from __future__ import annotations

import math
import unittest
from typing import Any

from tests.support.package import import_geoblender

advance_export = import_geoblender("reserves.advance_export")
HYPOTHESIS = "depende de una hipótesis"


class PureTest(unittest.TestCase):
    """RF-022-27 (lo derivado, sin proyecto): un frente con **varias** fases suma las de todas (el proyecto de la cantera tiene una por frente)."""

    def test_p_a_front_with_several_phases_adds_them_all_and_the_ratio_uses_the_sums(self) -> None:
        """RF-022-27: la suma de las fases de un frente es la de **todas** ellas (``math.fsum``), el estéril × K también, la relación estéril/útil del frente es la de sus sumas (m³/m³ y t/t), sin
        material útil no tiene valor y lo dice, y lo derivado lleva las marcas y la procedencia de las toneladas."""
        marks = (HYPOTHESIS,)
        tonnage = advance_export._Source("t-uid", "V01.r1", marks, None)
        advances = advance_export._Source("a-uid", "V01.r1", marks, None)

        def value(key: str, unit: str, number: float, **scope: Any) -> Any:
            return advance_export.ReportValue(key, key, {"plan": "p", "advance": "a1", **scope}, number, unit, "CALCULADO", marks, "t-uid", "V01.r1", "table")

        phases = {"A": (100.0, 30.0, 10.0), "B": (50.0, 5.0, 0.0), "C": (20.0, 0.0, 0.0)}  # (útil m³, estéril m³, estéril × K m³)
        values = []
        for name, (useful, waste, swollen) in phases.items():
            front = "f2" if name == "C" else "f1"
            for key, unit, number in (("res.useful_m3", "m3", useful), ("res.waste_m3", "m3", waste), ("res.useful_t", "t", useful * 2.0), ("res.waste_t", "t", waste * 2.5),
                                      ("res.total_t", "t", useful * 2.0 + waste * 2.5), ("res.waste_swollen_m3", "m3", swollen)):
                values.append(value(key, unit, number, front=front, phase=name))
        layout = [advance_export.PlanPhase(name, "f2" if name == "C" else "f1") for name in phases]
        found = advance_export._derived("p", values, ["a1"], layout, ["f1", "f2"], tonnage, advances)
        by = {(item.key, item.scope["front"]): item for item in found if "front" in item.scope}
        self.assertEqual(by[("res.useful_m3", "f1")].value, 150.0)
        self.assertEqual(by[("res.waste_m3", "f1")].value, 35.0)
        self.assertEqual(by[("res.waste_t", "f1")].value, math.fsum((75.0, 12.5)))
        self.assertEqual(by[("res.total_t", "f1")].value, (200.0 + 75.0) + (100.0 + 12.5))
        self.assertEqual(by[("res.waste_swollen_m3", "f1")].value, 10.0)
        self.assertEqual(by[("res.waste_ratio_m3", "f1")].value, 35.0 / 150.0)
        self.assertEqual(by[("res.waste_ratio_t", "f1")].value, 87.5 / 300.0)
        self.assertEqual(by[("res.useful_m3", "f2")].value, 20.0)
        self.assertEqual(by[("res.waste_ratio_m3", "f2")].value, 0.0)
        for item in by.values():
            self.assertEqual((item.origin, item.marks, item.operation, item.revision, item.kind), ("derived", marks, "t-uid", "V01.r1", "CALCULADO"))
            self.assertIn(advance_export.FRONT_NOTE, item.notes)
        none = advance_export._derived("p", [value(key, unit, 0.0, front="f1", phase="A") for key, unit in (("res.useful_m3", "m3"), ("res.waste_m3", "m3"), ("res.useful_t", "t"),
                                                                                                            ("res.waste_t", "t"), ("res.total_t", "t"), ("res.waste_swollen_m3", "m3"))],
                                       ["a1"], [advance_export.PlanPhase("A", "f1")], ["f1"], tonnage, advances)
        (ratio,) = [item for item in none if item.key == "res.waste_ratio_m3"]
        self.assertIsNone(ratio.value)
        self.assertEqual(ratio.notes, (advance_export.FRONT_NOTE, "res.note_no_useful"))


if __name__ == "__main__":
    unittest.main()
