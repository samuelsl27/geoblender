# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de prueba de las fases y los avances (spec 022, T01; plan 022 §5.1, §7.1 y §7.3; CE-022-01 a 06).

Recorre ``tests.support.plan_data`` antes de que la usen las pruebas de la 022, con cuentas hechas aquí otra vez de otra
manera (fórmula de la lazada, integración exacta a trozos, un bucle de Python por celda, fuerza bruta), no con el código
que genera los datos. Todo es sintético (ningún dato de cliente) y rápido (mallas de ≤ 800 × 500).

Cubre: RF-022-01 y 04 (las marcas, la capa con un hueco de 4,5 m², un solape de 2,5 m² y el área vieja; CE-022-01 y
02), RF-022-08 y 09 (el calendario a mano), RF-022-11 (la escalera y la excavación a mano; CE-022-03) y RF-022-22 (la
columna de ocho unidades).
"""

from __future__ import annotations

import datetime
import math
import unittest

import numpy as np

from tests.support import design_oracles as oracles
from tests.support import plan_data as pdata


def shoelace(points: np.ndarray) -> float:
    """El área con signo de un anillo (fórmula de la lazada)."""
    x, y = points[:, 0], points[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


class EnclosureTest(unittest.TestCase):
    """RF-022-01: los recintos de prueba."""

    def test_enclosure_areas_and_orientation(self) -> None:
        small = pdata.enclosure_200()
        large = pdata.enclosure_40ha()
        self.assertAlmostEqual(shoelace(small), 40000.0, delta=1e-9)
        self.assertAlmostEqual(shoelace(large), 400000.0, delta=1e-9)
        self.assertEqual(pdata.ENCLOSURE_40HA_M2, 400000.0)
        self.assertGreater(shoelace(small), 0.0, "antihorario")
        self.assertEqual(small.dtype, np.float64)


class MarksTest(unittest.TestCase):
    """RF-022-01 y 02: las marcas."""

    def test_five_marks(self) -> None:
        marks = pdata.marks_five()
        self.assertEqual(len(marks), 5)
        self.assertEqual([m.order for m in marks], [1, 2, 3, 4, 5])
        self.assertEqual(len({m.name for m in marks}), 5)
        self.assertEqual([m.rest for m in marks], [False, False, False, False, True])
        for mark in marks:
            for part in mark.parts:
                self.assertTrue(((part >= 0.0) & (part <= 200.0)).all(), "dentro del recinto")

    def test_mixed_marks_have_the_three_kinds(self) -> None:
        kinds = [m.kind for m in pdata.marks_mixed()]
        self.assertEqual(sorted(kinds), ["line", "point", "polygon"])
        by_kind = {m.kind: m for m in pdata.marks_mixed()}
        self.assertEqual(by_kind["point"].parts[0].shape, (1, 2))
        self.assertGreaterEqual(by_kind["line"].parts[0].shape[0], 2)

    def test_twenty_marks_are_disjoint_and_inside(self) -> None:
        marks = pdata.marks_twenty()
        self.assertEqual(len(marks), 20)
        boxes = [(m.parts[0][:, 0].min(), m.parts[0][:, 1].min(), m.parts[0][:, 0].max(), m.parts[0][:, 1].max())
                 for m in marks]
        for i, a in enumerate(boxes):
            self.assertGreaterEqual(a[0], 0.0)
            self.assertLessEqual(a[2], 800.0)
            self.assertGreaterEqual(a[1], 0.0)
            self.assertLessEqual(a[3], 500.0)
            for b in boxes[i + 1:]:
                disjoint = a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
                self.assertTrue(disjoint)


class DrawnLayerTest(unittest.TestCase):
    """RF-022-04: la capa con un hueco de 4,5 m², un solape de 2,5 m² y un área vieja (CE-022-02)."""

    def test_hole_overlap_and_stale_area(self) -> None:
        layer = pdata.drawn_layer()
        self.assertEqual(pdata.HOLE_M2, 4.5)
        self.assertEqual(pdata.OVERLAP_M2, 2.5)
        areas = [abs(shoelace(p.ring)) for p in layer.phases]
        self.assertAlmostEqual(sum(areas), 40000.0 - 4.5 + 2.5, delta=1e-9)
        stale = [p.name for p, a in zip(layer.phases, areas) if abs(p.area_field_m2 - a) > 0.01]
        self.assertEqual(stale, [pdata.STALE_PHASE])
        # el solape y el hueco, a mano, por rectángulos
        c = next(p for p in layer.phases if p.name == "C")
        d = next(p for p in layer.phases if p.name == "D")
        overlap = _rect_overlap(_bbox_of_tab(c.ring), _bbox(d.ring))
        self.assertAlmostEqual(overlap, 2.5, delta=1e-9)

    def test_clean_layer_has_no_defects(self) -> None:
        layer = pdata.drawn_layer(defects=False)
        areas = [abs(shoelace(p.ring)) for p in layer.phases]
        self.assertAlmostEqual(sum(areas), 40000.0, delta=1e-9)
        for phase, area in zip(layer.phases, areas):
            self.assertAlmostEqual(phase.area_field_m2, area, delta=1e-9)


def _bbox(ring: np.ndarray) -> tuple[float, float, float, float]:
    return (float(ring[:, 0].min()), float(ring[:, 1].min()), float(ring[:, 0].max()), float(ring[:, 1].max()))


def _bbox_of_tab(ring: np.ndarray) -> tuple[float, float, float, float]:
    """La lengüeta de C que entra en D: los vértices con x > 100 (la lengüeta es un rectángulo)."""
    part = ring[ring[:, 0] > 100.0]
    return (100.0, float(part[:, 1].min()), float(part[:, 0].max()), float(part[:, 1].max()))


def _rect_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(w, 0.0) * max(h, 0.0)


class HandMorphologyTest(unittest.TestCase):
    """Los oráculos de fuerza bruta de las reglas de las fases (T05 y T06)."""

    def test_dilate_one_cell_by_three(self) -> None:
        mask = np.zeros((15, 15), bool)
        mask[7, 7] = True
        out = pdata.hand_dilate(mask, 3.0)
        self.assertEqual(int(out.sum()), 29, "las celdas con dx² + dy² ≤ 9")
        self.assertTrue(out[7, 10] and not out[7, 11] and not out[10, 10])

    def test_erode_block(self) -> None:
        mask = np.zeros((15, 15), bool)
        mask[4:11, 4:11] = True
        out = pdata.hand_erode(mask, 2.0)
        self.assertEqual(int(out.sum()), 9, "el disco de radio 2 cabe en un bloque de 7 × 7 en 3 × 3 centros")

    def test_nearest_label_and_components(self) -> None:
        labels = np.zeros((9, 9), int)
        labels[4, 1] = 1
        labels[4, 7] = 2
        out = pdata.hand_nearest_label(labels)
        self.assertEqual(out[4, 3], 1)
        self.assertEqual(out[4, 5], 2)
        self.assertEqual(out[0, 4], 1, "empate: la de menor valor")
        blocks = np.zeros((6, 6), bool)
        blocks[0:2, 0:2] = True
        blocks[3:5, 3:5] = True
        blocks[2, 2] = True  # solo toca en diagonal: otra componente (4-conexa)
        sizes = sorted(pdata.hand_components(blocks))
        self.assertEqual(sizes, [1, 4, 4])


class StairTest(unittest.TestCase):
    """RF-022-11: la escalera rígida y la excavación a mano (A8 del plan)."""

    profile = pdata.FRONT_PROFILE

    def test_profile_values(self) -> None:
        p = self.profile
        self.assertEqual((p.h_m, p.face_deg, p.berm_m, p.anchor_m), (9.0, 75.0, 3.5, 1004.0))
        self.assertAlmostEqual(p.run_m, 9.0 / math.tan(math.radians(75.0)) + 3.5, delta=1e-12)
        self.assertAlmostEqual(p.general_tan, 9.0 / p.run_m, delta=1e-12)

    def test_reference_level(self) -> None:
        self.assertEqual(pdata.reference_level_by_hand(self.profile, 1300.0), 1301.0)
        self.assertEqual(pdata.reference_level_by_hand(self.profile, 1301.0), 1301.0)
        self.assertEqual(pdata.reference_level_by_hand(self.profile, 1301.5), 1310.0)

    def test_knots_and_crest_at_zero(self) -> None:
        p, z_ref = self.profile, 1301.0
        self.assertEqual(pdata.stair_by_hand(0.0, p, z_ref), z_ref)
        self.assertEqual(pdata.stair_by_hand(-50.0, p, z_ref), z_ref)
        foot = p.h_m / math.tan(math.radians(p.face_deg))
        self.assertAlmostEqual(pdata.stair_by_hand(foot, p, z_ref), z_ref - 9.0, delta=1e-9)
        self.assertAlmostEqual(pdata.stair_by_hand(foot + 3.5, p, z_ref), z_ref - 9.0, delta=1e-9, msg="la berma")
        self.assertAlmostEqual(pdata.stair_by_hand(p.run_m + foot, p, z_ref), z_ref - 18.0, delta=1e-9)
        self.assertAlmostEqual(pdata.stair_by_hand(0.5 * foot, p, z_ref), z_ref - 4.5, delta=1e-9)

    def test_matches_the_013_stair_of_the_general_plane(self) -> None:
        """La escalera es ``bench_cut`` (``hand_stairs``) del plano de talud general desplazado ``B``: S(u) = z_ref −
        máx(u + B, 0)·h/a."""
        p, z_ref = self.profile, 1301.0
        tan = math.tan(math.radians(p.face_deg))
        for u in (-20.0, -3.5, 0.0, 1.0, 2.4, 3.5, 5.9, 9.0, 25.0, 60.0):
            plane = z_ref - max(u + p.berm_m, 0.0) * p.general_tan
            expected = float(oracles.hand_stairs(plane, p.h_m, tan, p.berm_m, p.anchor_m))
            self.assertAlmostEqual(pdata.stair_by_hand(u, p, z_ref), expected, delta=1e-9, msg=f"u = {u}")

    def test_slope_never_exceeds_the_face(self) -> None:
        p, z_ref = self.profile, 1301.0
        tan = math.tan(math.radians(p.face_deg))
        us = np.linspace(-10.0, 120.0, 2601)
        zs = np.array([pdata.stair_by_hand(float(u), p, z_ref) for u in us])
        slopes = np.abs(np.diff(zs) / np.diff(us))
        self.assertLessEqual(float(slopes.max()), tan + 1e-9)
        self.assertTrue((np.diff(zs) <= 1e-12).all(), "no decrece con u")

    def test_flat_volume_cells_against_exact(self) -> None:
        """CE-022-03: una capa horizontal con un frente por azimut: el volumen por metro de ancho, celda a celda y por
        integración exacta del perfil."""
        p, z_ref = self.profile, 1301.0
        ground, floor = 1300.0, 1210.0
        length, d = 300.0, 150.0
        s = np.arange(300) + 0.5
        cells = sum(pdata.depth_by_hand(d - float(x), p, z_ref, ground, floor) for x in s)
        exact = pdata.flat_volume_per_width_by_hand(p, z_ref, ground, floor, d - length, d)
        self.assertGreater(exact, 0.0)
        self.assertLess(abs(cells - exact) / exact, 2e-3)
        # crece con d (V no decreciente) y no pasa de la profundidad total por la longitud
        earlier = pdata.flat_volume_per_width_by_hand(p, z_ref, ground, floor, d - length - 10.0, d - 10.0)
        self.assertLess(earlier, exact)
        self.assertLessEqual(exact, (ground - floor) * length)


class ColumnTest(unittest.TestCase):
    """RF-022-22: la columna de ocho unidades."""

    def test_column_tonnes(self) -> None:
        column = pdata.COLUMN
        self.assertEqual(len(column), 8)
        self.assertTrue(any(u.useful for u in column) and not all(u.useful for u in column))
        depth = 90.0
        tonnes = pdata.useful_tonnes_by_hand(depth)
        expected = sum(depth / 8.0 * u.density_t_m3 for u in column if u.useful)
        self.assertAlmostEqual(tonnes, expected, delta=1e-9)
        waste = pdata.waste_swollen_by_hand(depth)
        self.assertAlmostEqual(waste, sum(depth / 8.0 * u.swell for u in column if not u.useful), delta=1e-9)

    def test_bases_split_the_column_equally(self) -> None:
        start = np.full((3, 3), 1300.0)
        final = np.full((3, 3), 1210.0)
        bases = pdata.column_bases(start, final)
        self.assertEqual(len(bases), 8)
        self.assertIsNone(bases[-1])
        np.testing.assert_allclose(bases[0], 1300.0 - 90.0 / 8.0, atol=1e-12)
        np.testing.assert_allclose(bases[6], 1300.0 - 7 * 90.0 / 8.0, atol=1e-12)


class PlanHelpersTest(unittest.TestCase):
    """RF-022-08 y 09: el calendario a mano (el año de 365,25 días, S-3; redondeo al día, la mitad hacia arriba)."""

    def test_end_dates_by_hand(self) -> None:
        start = datetime.date(2027, 1, 1)
        self.assertEqual(pdata.end_date_by_hand(start, 1.0, 365.25), datetime.date(2028, 1, 1))
        self.assertEqual(pdata.end_date_by_hand(start, 2.0, 365.25), datetime.date(2029, 1, 1))  # 730,5 → 731
        self.assertEqual(pdata.end_date_by_hand(start, 0.5, 365.25), datetime.date(2027, 7, 3))  # 182,625 → 183

    def test_four_periods_proportional_to_time(self) -> None:
        plan = pdata.four_periods_proportional()
        self.assertEqual([p.years for p in plan.periods], [1.0, 1.0, 1.0, 1.0])
        self.assertEqual(plan.production_t_year, 100000.0)
        self.assertEqual(plan.cumulative_targets(), [100000.0, 200000.0, 300000.0, 400000.0])

    def test_two_fronts_5050(self) -> None:
        shares = pdata.two_fronts_5050()
        self.assertEqual([f.share_pct for f in shares], [50.0, 50.0])
        plan = pdata.four_periods_proportional()
        self.assertEqual(plan.cumulative_targets_of(shares[0]), [50000.0, 100000.0, 150000.0, 200000.0])


if __name__ == "__main__":
    unittest.main()
