# SPDX-License-Identifier: GPL-3.0-or-later
"""Los falsos huecos de los pinzamientos al comprobar y reparar una capa de fases (spec 022, T10; HU-022-1; RF-022-04 y RF-022-05; plan 022 §5.4 A6; CE-022-02).

Es la clase pesada de ``test_phases_check`` (``FalseGapsTest``, ≈ 10 s: la batería de 100 particiones aleatorias de la T08) y pasó al paso «hito» en la T63 (B-2, DIFF-022g; plan 022 §7.4, errata del 28/11/2026): el
«verde» (``tools/check.py``) no la descubre y la ejecuta el paso «hito» de ``--completo`` (la publicación lo pide siempre). Los ayudantes y las demás pruebas de comprobar y reparar (CE-022-02) se quedan en
``test_phases_check``, en el «verde»: aquí se importan de ahí. Se conservan todas las pruebas y las citas de sus requisitos.
"""

from __future__ import annotations

import unittest
from typing import Any

import numpy as np

from tests.support.package import import_geoblender
from tests.unit.reserves import milestone_phases_topology as battery
from tests.unit.reserves import test_phases_check as base
from tests.unit.reserves import test_phases_topology as tt
from tests.unit.reserves import test_phases_vector as vt

check_mod = import_geoblender("reserves.phases_check")
model = import_geoblender("reserves.phases_model")
geometry = import_geoblender("gis.polygons")


def valid_battery() -> list[tuple[int, Any, Any]]:
    """Las particiones de la batería de T08 (campos de etiquetas aleatorios por el vectorizado de T07) cuyas fases son válidas para ``gis.polygons.problems`` (T07, hallazgo 4)."""
    out = []
    for seed in range(100):
        labels, _ = battery.RandomBatteryTest.field(1000 + seed)
        got, parts = tt.labels_partition(labels)
        if any(finding.code == "res.phase_invalid" for finding in got.findings):
            continue
        out.append((seed, got, parts))
    return out


class FalseGapsTest(unittest.TestCase):
    """Los pinzamientos (celdas en diagonal) dan en ``overlay`` huecos que no lo son (T08, hallazgo 6): no salen."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = valid_battery()

    def test_the_raw_overlay_does_give_false_holes_on_this_battery(self) -> None:
        """Documenta la trampa: sin el contraste, el ``overlay`` da huecos de hasta decenas de m² en particiones exactas."""
        origin = (float(np.floor(base.SHIFT[0])), float(np.floor(base.SHIFT[1])))
        raw = []
        for seed, got, parts in self.cases:
            region = geometry.overlay([p.rings for p in parts], vt.every_polygon(got), "difference", origin=origin)
            if region.area_m2 > 1e-6:
                raw.append((seed, region.area_m2))
        self.assertGreaterEqual(len(raw), 1, "la batería ya no provoca ningún falso hueco: la prueba de abajo no demuestra nada")

    def test_no_false_hole_overlap_or_other_finding_comes_out_of_an_exact_partition(self) -> None:
        self.assertGreaterEqual(len(self.cases), 60)
        for seed, got, parts in self.cases:
            with self.subTest(seed=seed):
                layer = [check_mod.DrawnPhase(item.spec, item.polygons) for item in got.phases if item.polygons]
                self.assertEqual(check_mod.check(layer, parts, tol_m2=base.TOL), ())

    def test_repair_of_those_partitions_keeps_their_geometry_and_leaves_no_gap(self) -> None:
        for seed, got, parts in self.cases[:40]:
            with self.subTest(seed=seed):
                layer = [check_mod.DrawnPhase(item.spec, item.polygons) for item in got.phases if item.polygons]
                fixed = check_mod.repair(layer, parts, model.PhaseRules())
                expected = float(sum(vt.phase_area(item) for item in got.phases))
                base.assert_clean_partition(self, fixed, parts, expected)
                for old, new in zip([item for item in got.phases if item.polygons], fixed.phases, strict=True):
                    self.assertTrue(base.vertices(old) <= base.vertices(new), f"«{old.name}» pierde vértices dibujados")
                    self.assertAlmostEqual(vt.phase_area(old), vt.phase_area(new), delta=1e-9 * max(1.0, vt.phase_area(old)))

    def test_a_diagonal_pinch_of_two_by_two_squares(self) -> None:
        layer = [base.phase("A", 1, [[base.rect(0, 0, 10, 10)], [base.rect(10, 10, 20, 20)]]), base.phase("B", 2, [[base.rect(10, 0, 20, 10)], [base.rect(0, 10, 10, 20)]])]
        self.assertEqual(check_mod.check(layer, base.enclosure((0, 0, 20, 20)), tol_m2=base.TOL), ())
        fixed = check_mod.repair(layer, base.enclosure((0, 0, 20, 20)), model.PhaseRules())
        base.assert_clean_partition(self, fixed, base.enclosure((0, 0, 20, 20)), 400.0)


if __name__ == "__main__":
    unittest.main()
