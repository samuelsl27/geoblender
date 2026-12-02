# SPDX-License-Identifier: GPL-3.0-or-later
"""Los hallazgos geométricos del cálculo de los avances, lo que no necesita proyecto (spec 022, T30; RF-022-18, RF-022-19 y RF-022-21): cada tipo de ``design.advance_check`` pasa a su ``AdvanceFinding`` con su avance, su frente y su lugar.

Las clases con proyecto (``CalculateTest``, ``CloseTest`` y ``RejectionTest``; ≈ 10 s) pasaron al paso «hito» en la T63 (B-2, DIFF-022g; plan 022 §7.4): están en ``milestone_advance_steps.py``, que ``tools/check.py --completo`` ejecuta."""

from __future__ import annotations

import unittest
from typing import Any

from tests.support.package import import_geoblender

advance_run = import_geoblender("reserves.advance_run")
check_mod = import_geoblender("design.advance_check")
model = import_geoblender("reserves.plan_model")


class FindingTest(unittest.TestCase):
    """Los hallazgos geométricos de ``design.advance_check`` como ``AdvanceFinding`` con su avance, su frente y su lugar."""

    PERIOD = model.Period("a2", "A2", "years", years=1.0)

    @staticmethod
    def found(kind: str, **changes: Any) -> Any:
        base: dict[str, Any] = dict(kind=kind, cells=3, cell=(4, 5), box=(4, 7, 5, 8), local=(11.0, -9.0), centroid=(11.5, -9.5), place=(500011.0, 4399991.0), area_m2=12.0)
        base.update(changes)
        return check_mod.CheckFinding(**base)

    def test_each_kind_becomes_its_advance_finding_with_the_markers_of_its_text(self) -> None:
        """RF-022-18, 19, 21: cada uno de los seis tipos (excavación fuera de lugar, MDT que sube, pared, berma estrecha, banco sin berma comunicada y curva sobre relleno) pasa a su aviso ``res.advance_*``
        con el periodo, el frente, el lugar en absolutas, el área, la longitud, el volumen y la diferencia máxima que tenga y los marcadores de su texto, que se lee en español y en inglés."""
        cases = {
            "dig_outside": (self.found("dig_outside", volume_m3=30.0, max_diff_m=2.5), "res.advance_dig_outside"),
            "mdt_rises": (self.found("mdt_rises", volume_m3=7.0, max_diff_m=0.5), "res.advance_mdt_rises"),
            "wall": (self.found("wall", value=80.0, limit=73.0, length_m=6.0), "res.advance_wall"),
            "berm_narrow": (self.found("berm_narrow", value=2.0, limit=3.5, level_m=1004.0, length_m=20.0), "res.advance_berm_narrow"),
            "bench_unreached": (self.found("bench_unreached", level_m=1050.0, bench=-4), "res.advance_bench_no_access"),
            "curve_on_fill": (self.found("curve_on_fill", value=6.0, limit=7.5, length_m=15.0, road=1, curve=2), "res.advance_turn_on_fill"),
        }
        for kind, (item, code) in cases.items():
            with self.subTest(kind=kind):
                found = advance_run.advance_finding(item, self.PERIOD, "f1", face_tolerance_deg=1.0)
                self.assertEqual((found.code, found.period, found.front, found.place, found.area_m2), (code, "a2", "f1", (500011.0, 4399991.0), 12.0))
                self.assertEqual(found.severity, "warning")
                self.assertIn("A2", found.text("es"))
                self.assertIn("A2", found.text("en"))
        wall = advance_run.advance_finding(cases["wall"][0], self.PERIOD, "", face_tolerance_deg=1.0)
        self.assertEqual(wall.front, "")
        self.assertIn("72", str(wall.values["face"]))
        self.assertEqual(advance_run.advance_finding(cases["dig_outside"][0], self.PERIOD, "f1", face_tolerance_deg=1.0).volume_m3, 30.0)
        self.assertEqual(advance_run.advance_finding(cases["dig_outside"][0], self.PERIOD, "f1", face_tolerance_deg=1.0).max_diff_m, 2.5)
        self.assertEqual(advance_run.advance_finding(cases["curve_on_fill"][0], self.PERIOD, "f1", face_tolerance_deg=1.0).length_m, 15.0)


if __name__ == "__main__":
    unittest.main()
