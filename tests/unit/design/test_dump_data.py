# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de prueba de las escombreras y los rellenos (spec 031, T01; plan 031 §7.1; CE-031-01, 02 y 05; RF-031-03, 04, 05, 07, 08 y 18).

Recorre ``tests.support.dump_data`` antes de que lo use ninguna prueba de la 031, con cuentas hechas aquí **de otra manera** que en el módulo (las fórmulas de la
docstring a mano, la suma de los troncos de pirámide con un bucle propio, la fuerza bruta de la 013, ``fractions``), no con el código que genera los datos ni con
el que se probará (``design.dump_*``, que aún no existe). Todo es sintético (ningún dato de cliente) y rápido (mallas de ≤ 120 × 120).

Cubre: RF-031-03 y 04 (la pirámide escalonada del cuadrado de 200 m con h = 9 m, α = 34° y B = 5 m, con su volumen analítico y su curva de capacidad;
CE-031-01), RF-031-05 (los volúmenes de los anclas, de donde cuelga el cierre; CE-031-02), RF-031-07 (la balsa «sin relleno» y el intocable dentro del
perímetro; CE-031-05), RF-031-08 (la vaguada cerrada con su volumen y su cota de desborde, y el apoyo con su propia depresión; CE-031-05) y RF-031-18 (el hueco
con la excavación por periodos).
"""

from __future__ import annotations

import math
import random
import unittest

import numpy as np

from tests.support import design_oracles as oracles
from tests.support import constraints_data
from tests.support import dump_data as dd

TAN_FACE = math.tan(math.radians(34.0))
FOOT = 9.0 / TAN_FACE  # la huella de una cara: h / tan α
RUN = FOOT + 5.0  # el avance de un banco: a = h / tan α + B
SIDE = 200.0


def hand_frusta(benches: int) -> float:
    """El volumen de ``benches`` bancos completos del cuadrado de 200 m, **a mano**: el tronco de pirámide de cada cara (de ``(L − 2·(k·a + B))²`` a
    ``(L − 2·(k + 1)·a)²`` en ``h`` metros), ``h/3·(A₁ + A₂ + √(A₁·A₂))``, y nada más (la berma de cada banco queda a nivel de su piso)."""
    total = 0.0
    for k in range(benches):
        a1 = (SIDE - 2.0 * (k * RUN + 5.0)) ** 2
        a2 = (SIDE - 2.0 * (k + 1) * RUN) ** 2
        total += 9.0 / 3.0 * (a1 + a2 + math.sqrt(a1 * a2))
    return total


def hand_apex(benches: int) -> float:
    """La pirámide que cierra la coronación a pie de la cima: sobre el último piso (``benches`` bancos completos), la cara sube hasta el centro del cuadrado."""
    base_half = SIDE / 2.0 - (benches * RUN + 5.0)
    return (2.0 * base_half) ** 2 * (base_half * TAN_FACE) / 3.0


class GeometryTest(unittest.TestCase):
    """RF-031-01: el terreno llano, el perímetro y la ventana de las pruebas."""

    def test_flat_terrain_and_window(self) -> None:
        z = dd.flat_terrain()
        self.assertGreaterEqual(min(z.shape), 100)
        self.assertEqual(z.dtype, np.float64)
        self.assertTrue((z == 1000.0).all())
        self.assertIsNot(z, dd.flat_terrain(), "un array nuevo cada vez")
        # la ventana, mayor que el perímetro más el derrame más 3 celdas por lado
        for spill in (0.0, 6.0, 12.0):
            need = dd.window_cells_needed(SIDE, spill, dd.CELL_M)
            self.assertEqual(need, math.ceil((SIDE + 2 * spill) / 2.0) + 6)
            self.assertLessEqual(need, min(z.shape))

    def test_perimeter_is_a_200_m_square_of_10000_cells(self) -> None:
        self.assertAlmostEqual(oracles_area(dd.PERIMETER.ring()), 40000.0, delta=1e-9)
        mask = dd.rect_mask(dd.PERIMETER, 120, 120, 2.0)
        self.assertEqual(int(mask.sum()), 10000)  # 100 × 100 celdas de 2 m: el centro de la celda dentro (D-16)
        rows, cols = np.nonzero(mask)
        self.assertEqual((rows.min(), rows.max(), cols.min(), cols.max()), (10, 109, 10, 109))

    def test_the_profile_of_the_test_values(self) -> None:
        p = dd.PROFILE
        self.assertEqual((p.h_m, p.face_deg, p.berm_m, p.anchor_m), (9.0, 34.0, 5.0, 1000.0))
        self.assertAlmostEqual(p.foot_m, FOOT, delta=1e-12)
        self.assertAlmostEqual(p.run_m, RUN, delta=1e-12)
        self.assertAlmostEqual(p.general_tan, 9.0 / RUN, delta=1e-12)
        self.assertAlmostEqual(FOOT, 13.3430487166147, delta=1e-9)


def oracles_area(ring: np.ndarray) -> float:
    x, y = ring[:, 0], ring[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


class ProfileTest(unittest.TestCase):
    """RF-031-03: el perfil de un destino en relleno (berma primero, anclado a z₀ + k·h) por nudos, contra la fórmula del RF-013-23 en racionales."""

    def test_aligned_profile_has_the_berm_first(self) -> None:
        f = dd.profile_height
        self.assertEqual(f(0.0), 1000.0)
        self.assertEqual(f(5.0), 1000.0)  # la berma del pie, a nivel del apoyo
        self.assertAlmostEqual(f(5.0 + FOOT), 1009.0, delta=1e-9)  # la cara sube h
        self.assertAlmostEqual(f(RUN), 1009.0, delta=1e-9)
        self.assertAlmostEqual(f(RUN + 5.0), 1009.0, delta=1e-9)  # la berma del banco siguiente
        self.assertAlmostEqual(f(RUN + 5.0 + FOOT / 2.0), 1013.5, delta=1e-9)  # la mitad de la segunda cara
        self.assertAlmostEqual(f(3.0 * RUN), 1027.0, delta=1e-9)
        slope = (f(5.0 + FOOT / 2.0 + 1e-3) - f(5.0 + FOOT / 2.0)) / 1e-3
        self.assertAlmostEqual(slope, TAN_FACE, delta=1e-9)

    def test_profile_equals_the_exact_bench_fill_formula(self) -> None:
        rng = random.Random(20261129)
        for anchor in (1000.0, 1003.0, 996.5):  # alineado con el terreno y desplazado
            profile = dd.DumpProfile(9.0, 34.0, 5.0, anchor)
            for _ in range(300):
                d = rng.uniform(0.0, 120.0)
                envelope = 1000.0 + d * profile.general_tan
                expected = float(oracles.hand_stairs(envelope, 9.0, TAN_FACE, 5.0, anchor, fill=True))
                self.assertAlmostEqual(dd.profile_height(d, profile), expected, delta=1e-9, msg=f"d={d} anclaje={anchor}")


class PyramidTest(unittest.TestCase):
    """CE-031-01: el cuadrado de 200 m sobre terreno llano, con h = 9 m, α = 34° y B = 5 m (valores de prueba): el volumen analítico de sus bancos."""

    def test_closed_form_frusta_and_the_exact_integral_agree(self) -> None:
        for benches in range(1, 6):
            hand = hand_frusta(benches)
            crown = 1000.0 + 9.0 * benches
            self.assertAlmostEqual(dd.frusta_volume(SIDE, dd.PROFILE, crown) / hand, 1.0, delta=1e-9)
            self.assertAlmostEqual(dd.analytic_volume(SIDE, dd.PROFILE, crown) / hand, 1.0, delta=1e-9)

    def test_the_peak_is_a_pyramid_over_the_last_floor(self) -> None:
        # a 5 bancos el piso queda a 6,6 m de lado; la cara siguiente llega al centro a 2,22 m más
        full = hand_frusta(5) + hand_apex(5)
        self.assertAlmostEqual(dd.analytic_volume(SIDE, dd.PROFILE, None) / full, 1.0, delta=1e-9)
        self.assertAlmostEqual(dd.frusta_volume(SIDE, dd.PROFILE, None) / full, 1.0, delta=1e-9)
        self.assertAlmostEqual(dd.analytic_volume(SIDE, dd.PROFILE, 1100.0) / full, 1.0, delta=1e-9, msg="una coronación sobre la cima no corta nada")
        apex_m = 5.0 * 9.0 + (SIDE / 2.0 - (5.0 * RUN + 5.0)) * TAN_FACE
        self.assertAlmostEqual(apex_m, 47.22, delta=0.01)

    def test_a_crown_in_the_middle_of_a_face(self) -> None:
        # coronación a 3 bancos y 4 m: el cuarto banco subido 4 m por su cara (de lado L − 2·(3·a + B) a L − 2·(3·a + B + 4/tan α))
        side1 = SIDE - 2.0 * (3.0 * RUN + 5.0)
        side2 = SIDE - 2.0 * (3.0 * RUN + 5.0 + 4.0 / TAN_FACE)
        hand = hand_frusta(3) + 4.0 / 3.0 * (side1**2 + side2**2 + side1 * side2)
        self.assertAlmostEqual(dd.frusta_volume(SIDE, dd.PROFILE, 1031.0) / hand, 1.0, delta=1e-9)
        self.assertAlmostEqual(dd.analytic_volume(SIDE, dd.PROFILE, 1031.0) / hand, 1.0, delta=1e-9)

    def test_a_pyramid_over_flat_ground(self) -> None:
        # bancos de 5 cm sin berma: la escalera tiende a la pirámide de base 200 m y cima (L/2)·tan α: V = L²·H/3
        fine = dd.DumpProfile(0.05, 34.0, 0.0, 1000.0)
        pyramid = SIDE**2 * (SIDE / 2.0 * TAN_FACE) / 3.0
        self.assertAlmostEqual(dd.analytic_volume(SIDE, fine, None) / pyramid, 1.0, delta=2e-3)

    def test_the_spill_widens_the_footprint(self) -> None:
        # con derrame r el pie está r metros fuera: el volumen es el de un recinto de L + 2·r más el perfil entre medias; sin derrame, el de siempre
        base = dd.analytic_volume(SIDE, dd.PROFILE, 1027.0)
        wide = dd.analytic_volume(SIDE, dd.PROFILE, 1027.0, spill_m=6.0)
        self.assertGreater(wide, base)
        # con r = a·n y L' = L − 2·r, el perfil de L con derrame r (esquinas redondeadas aparte) coincide con el cuadrado de lado L en el piso de n bancos
        flat_top = dd.analytic_volume(SIDE, dd.PROFILE, 1000.0, spill_m=6.0)
        self.assertEqual(flat_top, 0.0)

    def test_cell_sum_converges_to_the_analytic_volume(self) -> None:
        exact = dd.analytic_volume(SIDE, dd.PROFILE, 1027.0)
        coarse = dd.cell_sum_volume(dd.PROFILE, 1027.0, cell_m=2.0, rows=120, cols=120)
        fine = dd.cell_sum_volume(dd.PROFILE, 1027.0, cell_m=1.0, rows=240, cols=240, rect=dd.PERIMETER)
        self.assertLess(abs(coarse / exact - 1.0), 2e-3, "celdas de 2 m: la suma de las celdas, a ≤ 0,2 % del volumen analítico")
        self.assertLess(abs(fine / exact - 1.0), abs(coarse / exact - 1.0) + 1e-12, "con celdas de 1 m, más cerca")
        self.assertLess(abs(fine / exact - 1.0), 1e-3)

    def test_the_foot_offset_of_the_seeds_is_not_free(self) -> None:
        # las semillas del pie son los centros de las celdas de fuera: el primer pie de la rejilla queda media celda más adentro que en el continuo.
        # El oráculo lo permite (foot_offset_m) y esta prueba deja dicho cuánto pesa: a 2 m, más de 0,1 % del volumen (la trampa de T06)
        exact = dd.cell_sum_volume(dd.PROFILE, 1027.0, cell_m=2.0, rows=120, cols=120)
        shifted = dd.cell_sum_volume(dd.PROFILE, 1027.0, cell_m=2.0, rows=120, cols=120, foot_offset_m=1.0)
        self.assertGreater(abs(shifted / exact - 1.0), 1e-3)


class CapacityCurveTest(unittest.TestCase):
    """RF-031-04: la curva de capacidad por ancla del cuadrado de 200 m."""

    def test_the_curve_runs_from_the_first_anchor_with_volume_to_the_peak(self) -> None:
        curve = dd.capacity_curve(SIDE, dd.PROFILE)
        self.assertEqual([row.crown_m for row in curve], [1009.0, 1018.0, 1027.0, 1036.0, 1045.0, 1054.0])
        for row, benches in zip(curve[:5], range(1, 6)):
            self.assertAlmostEqual(row.volume_m3 / hand_frusta(benches), 1.0, delta=1e-9)
            self.assertAlmostEqual(row.height_max_m, 9.0 * benches, delta=1e-9)
        peak = curve[-1]
        self.assertAlmostEqual(peak.volume_m3 / (hand_frusta(5) + hand_apex(5)), 1.0, delta=1e-9)
        self.assertAlmostEqual(peak.height_max_m, 47.22, delta=0.01, msg="la cima, 2,22 m sobre el último piso")
        self.assertTrue(all(b.volume_m3 > a.volume_m3 for a, b in zip(curve, curve[1:])), "estrictamente creciente hasta «no cabe otro banco»")

    def test_a_maximum_crown_that_is_not_an_anchor_adds_a_last_point(self) -> None:
        curve = dd.capacity_curve(SIDE, dd.PROFILE, max_crown_m=1032.0)  # H-10
        self.assertEqual([row.crown_m for row in curve], [1009.0, 1018.0, 1027.0, 1032.0])
        self.assertAlmostEqual(curve[-1].volume_m3, dd.analytic_volume(SIDE, dd.PROFILE, 1032.0), delta=1e-6)
        on_anchor = dd.capacity_curve(SIDE, dd.PROFILE, max_crown_m=1027.0)
        self.assertEqual([row.crown_m for row in on_anchor], [1009.0, 1018.0, 1027.0], "un ancla no añade punto")

    def test_a_crown_below_the_first_anchor_has_no_curve(self) -> None:
        self.assertEqual(dd.capacity_curve(SIDE, dd.PROFILE, max_crown_m=1000.0), [])


class ZonesTest(unittest.TestCase):
    """RF-031-07 y CE-031-05 (la mitad): una balsa «sin relleno» y un intocable dentro del perímetro quedan con 0 m³; la capacidad que quitan."""

    def test_zone_rectangles_and_areas_by_hand(self) -> None:
        by_code = {zone.code: zone for zone in dd.ZONES}
        self.assertEqual(set(by_code), {"huerta", "intocable", "intocable_lejano"})
        self.assertEqual(by_code["huerta"].kind, "no_fill")
        self.assertEqual(by_code["intocable"].kind, "untouchable")
        self.assertEqual((by_code["huerta"].rect.width, by_code["huerta"].rect.height), (30.0, 40.0))
        for zone in dd.ZONES:
            self.assertTrue(dd.PERIMETER.x0 < zone.rect.x0 and zone.rect.x1 < dd.PERIMETER.x1, "dentro del perímetro")
            self.assertTrue(dd.PERIMETER.y0 < zone.rect.y0 and zone.rect.y1 < dd.PERIMETER.y1)
        self.assertEqual(dd.zone_area_inside(by_code["huerta"]), 1200.0)  # 15 × 20 celdas de 4 m²
        self.assertEqual(dd.zone_area_inside(by_code["intocable"]), 400.0)
        self.assertEqual(dd.zone_area_inside(by_code["intocable_lejano"]), 400.0)

    def test_the_cells_of_the_zones_get_no_fill(self) -> None:
        surface, ground = dd.cell_sum_surface(dd.PROFILE, 1027.0, zones=dd.ZONES)
        mask = np.zeros(surface.shape, bool)
        for zone in dd.ZONES:
            mask |= dd.rect_mask(zone.rect, *surface.shape, dd.CELL_M)
        self.assertTrue((surface[mask] == ground[mask]).all(), "0 m³ dentro de las zonas")
        self.assertTrue((surface >= ground).all())
        outside_perimeter = ~dd.rect_mask(dd.PERIMETER, *surface.shape, dd.CELL_M)
        self.assertTrue((surface[outside_perimeter] == ground[outside_perimeter]).all(), "nada fuera del perímetro")
        self.assertGreater(float((surface - ground)[~mask & ~outside_perimeter].min()), -1e-12)

    def test_lost_capacity_alone_and_marginal_do_not_add_up(self) -> None:
        free = dd.cell_sum_volume(dd.PROFILE, 1027.0)
        total_lost = free - dd.cell_sum_volume(dd.PROFILE, 1027.0, zones=dd.ZONES)
        self.assertGreater(total_lost, 0.0)
        alone = {zone.code: dd.lost_alone(zone, dd.PROFILE, 1027.0) for zone in dd.ZONES}
        marginal = {zone.code: dd.lost_marginal(zone, dd.PROFILE, 1027.0) for zone in dd.ZONES}
        for code in alone:
            self.assertGreater(alone[code], 0.0)
            self.assertLessEqual(marginal[code], alone[code] + 1e-9, "la marginal no pasa de la que pierde sola")
            self.assertLessEqual(marginal[code], total_lost + 1e-9)
        # la balsa y el intocable vecino (6 m de por medio) se tapan el uno al otro: no suman (H-14)
        self.assertGreater(alone["huerta"] + alone["intocable"] + alone["intocable_lejano"], total_lost)
        self.assertLess(marginal["huerta"] + marginal["intocable"] + marginal["intocable_lejano"], total_lost)

    def test_every_zone_loses_at_least_what_its_own_cells_would_have_held(self) -> None:
        # dentro de la zona no hay relleno: la pérdida es, como mínimo, lo que esas celdas tendrían sin zonas (la altura libre por su área); y la envolvente
        # de la zona quita además lo que la rodea, así que la pérdida es mayor
        free, ground = dd.cell_sum_surface(dd.PROFILE, 1027.0)
        for zone in dd.ZONES:
            cells = dd.rect_mask(zone.rect, *free.shape, dd.CELL_M)
            own = float((free - ground)[cells].sum()) * 4.0
            self.assertGreater(own, 0.0)
            lost = dd.lost_alone(zone, dd.PROFILE, 1027.0)
            self.assertGreater(lost, own)
            self.assertLess(lost, float((free - ground).sum()) * 4.0, "y menos que todo el volumen libre")


class ValleyTest(unittest.TestCase):
    """RF-031-08 y CE-031-05 (la otra mitad): una vaguada cerrada con su volumen y su cota de desborde a mano; el apoyo con su propia depresión."""

    def setUp(self) -> None:
        self.case = dd.valley()

    def test_the_support_drains_and_has_only_its_own_pit(self) -> None:
        z = self.case.z
        self.assertEqual(z.dtype, np.float64)
        self.assertFalse(np.isnan(z).any())
        # fuera de la fosa, cada celda (menos la fila del sur, que desagua) tiene un vecino de 4 estrictamente más bajo o, en la meseta de 1.020, uno igual:
        # el valle y las laderas bajan hacia el sur sin charcas; la fosa es la única
        pit = self.case.pit_cells
        rows, cols = z.shape
        stuck = []
        for r in range(rows - 1):
            for c in range(cols):
                if pit[r, c]:
                    continue
                neighbours = [z[r + 1, c]] + ([z[r, c - 1]] if c > 0 else []) + ([z[r, c + 1]] if c < cols - 1 else []) + ([z[r - 1, c]] if r > 0 else [])
                if not any(n < z[r, c] for n in neighbours) and z[r, c] != 1020.0:
                    stuck.append((r, c))
        self.assertEqual(stuck, [], "sin celdas sin salida fuera de la meseta y de la fosa")
        self.assertEqual(int(pit.sum()), 9)
        self.assertAlmostEqual(self.case.pit_volume_m3, 9 * 25.0 * 2.0, delta=1e-9)  # 3 × 3 celdas de 25 m² a 2 m de profundidad
        self.assertEqual(self.case.pit_spill_m, 1020.0)

    def test_the_dam_closes_the_valley_at_the_crest(self) -> None:
        s, z = self.case.s, self.case.z
        self.assertAlmostEqual(self.case.crest_m, 1008.0, delta=0)
        dam = self.case.dam_rows
        self.assertEqual((dam.start, dam.stop), (58, 60))
        self.assertTrue((s[dam, :] >= self.case.crest_m).all())
        # la presa solo sube lo que está por debajo de la cresta y no toca nada más
        raised = s != z
        self.assertTrue(raised[dam, :].any())
        self.assertTrue(raised.sum() == raised[dam, :].sum())
        self.assertTrue((s[~raised] == z[~raised]).all())
        self.assertTrue((s >= z).all())

    def test_the_pond_volume_and_spill_level_by_hand(self) -> None:
        # continuo: eje z = 1000 + 0,04·y, laderas 0,2·|x − 200|; la presa llega a y = 110 y la cresta está a 1008; el estanque llega hasta y = 200:
        # V = ∫(D − z_eje(y))² / m dy = (D − z_eje(110))³ / (3·m·s) = 3,6³ / (3·0,2·0,04) = 1.944 m³
        depth = 1008.0 - (1000.0 + 0.04 * 110.0)
        continuum = depth**3 / (3.0 * 0.2 * 0.04)
        self.assertAlmostEqual(continuum, 1944.0, delta=1e-9)
        self.assertAlmostEqual(self.case.pond_continuum_m3, continuum, delta=1e-9)
        self.assertEqual(self.case.crest_m, 1008.0)
        # a celdas de 5 m: Σ (D − z)·A en las celdas de aguas arriba de la presa por debajo de la cresta, con un bucle propio
        z = self.case.z
        total = 0.0
        for r in range(0, 58):
            for c in range(z.shape[1]):
                if z[r, c] < 1008.0:
                    total += (1008.0 - z[r, c]) * 25.0
        self.assertAlmostEqual(self.case.pond_cell_m3, total, delta=1e-9)
        self.assertLess(abs(total / continuum - 1.0), 0.04, "la suma de celdas de 5 m, a ≤ 4 % del continuo")
        self.assertTrue(self.case.pond_cells.sum() > 0)
        self.assertTrue((self.case.pond_cells[58:, :] == False).all())  # noqa: E712 (ni la presa ni lo de aguas abajo)

    def test_the_nodata_rows_do_not_change_the_pond(self) -> None:
        with_nodata = dd.valley(nodata_rows=2)
        self.assertTrue(np.isnan(with_nodata.z[-2:, :]).all())
        self.assertTrue(np.isnan(with_nodata.s[-2:, :]).all())
        self.assertFalse(np.isnan(with_nodata.z[:-2, :]).any())
        self.assertEqual(with_nodata.pond_cell_m3, self.case.pond_cell_m3)


class HoleTest(unittest.TestCase):
    """RF-031-18: un hueco con la excavación por periodos y su relleno al final de cada uno (oráculo: la euclídea por fuerza bruta de la 013 y ``fractions``)."""

    def setUp(self) -> None:
        self.case = dd.hole()

    def test_the_supports_deepen_by_periods(self) -> None:
        case = self.case
        self.assertEqual(len(case.supports), 3)
        west = (slice(10, 50), slice(10, 30))  # x ∈ [20, 60), y ∈ [20, 100]
        east = (slice(10, 50), slice(30, 50))  # x ∈ [60, 100)
        for z in case.supports:
            self.assertEqual(z.dtype, np.float64)
            self.assertEqual(z.shape, (60, 60))
        self.assertTrue((case.supports[0][west] == 980.0).all())
        self.assertTrue((case.supports[0][east] == 995.0).all())
        self.assertTrue((case.supports[1][east] == 988.0).all())
        self.assertTrue((case.supports[2][west] == 980.0).all() and (case.supports[2][east] == 980.0).all())
        outside = ~dd.rect_mask(case.hole, 60, 60, 2.0)
        for z in case.supports:
            self.assertTrue((z[outside] == 1000.0).all(), "fuera del hueco, el terreno")
        self.assertTrue((case.final == case.supports[2]).all())

    def test_restricted_cells_are_where_the_excavation_continues(self) -> None:
        case = self.case
        for index, expected_east in ((0, True), (1, True), (2, False)):
            restricted = dd.hole_restricted(case, case.supports[index])
            east_cells = int(restricted[10:50, 30:50].sum())
            west_cells = int(restricted[10:50, 10:30].sum())
            self.assertEqual(west_cells, 0)
            self.assertEqual(east_cells, 40 * 20 if expected_east else 0)

    def test_capacity_before_the_excavation_is_zero_and_after_it_is_the_prism(self) -> None:
        case = self.case
        before = dd.hole_capacity_by_hand(case, dd.flat_terrain(60, 60))
        self.assertEqual(before.volume_m3, 0.0)
        last = dd.hole_capacity_by_hand(case, case.supports[2])
        # sin celdas restringidas la coronación es plana: (997 − 980) m por los 80 × 80 m del hueco
        self.assertAlmostEqual(last.volume_m3, (997.0 - 980.0) * 80.0 * 80.0, delta=1e-6)
        self.assertEqual(last.volume_m3, 108800.0)

    def test_capacity_by_period_never_fills_where_the_excavation_continues(self) -> None:
        case = self.case
        volumes = []
        for index in range(3):
            result = dd.hole_capacity_by_hand(case, case.supports[index])
            volumes.append(result.volume_m3)
            z = case.supports[index]
            self.assertTrue((result.surface[result.restricted] == z[result.restricted]).all(), "ni un metro donde la excavación sigue")
            self.assertTrue((result.surface >= z).all())
            self.assertTrue((result.surface <= max(case.crown_m, 1000.0) + 1e-9).all())
            outside = ~dd.rect_mask(case.hole, 60, 60, 2.0)
            self.assertTrue((result.surface[outside] == z[outside]).all(), "nada fuera del perímetro del hueco")
            # lejos de lo restringido y del borde (más de 8 m), la coronación entera: 997
            deep = result.surface[16:44, 14:20]  # x ∈ [28, 40), y ∈ [32, 88): al menos 8 m del borde del hueco y 20 m de la otra mitad
            self.assertTrue((deep == 997.0).all(), f"periodo {index + 1}")
        west_prism = (997.0 - 980.0) * 40.0 * 80.0
        self.assertEqual(volumes[2], 108800.0, "acabada la excavación, el prisma entero")
        self.assertLess(volumes[0], west_prism)
        self.assertGreater(volumes[0], 0.95 * west_prism, "lo restringido solo quita una franja pegada a la mitad que sigue")
        self.assertGreater(volumes[0], 0.0)
        # HALLAZGO (T11): con las celdas restringidas como semillas a la cota de su apoyo (plan A7), la capacidad de un periodo **no es no decreciente**: en el segundo la
        # mitad este, aún sin acabar, está más honda (988 m frente a 995 m) y su envolvente deja menos relleno pegado a ella que en el primero
        self.assertLess(volumes[1], volumes[0], f"capacidad del segundo periodo por debajo de la del primero: {volumes}")
        self.assertLess(volumes[1], 0.9 * volumes[0])

    def test_the_inputs_do_not_change(self) -> None:
        case = self.case
        before = [dd.sha256_of(z) for z in case.supports]
        dd.hole_capacity_by_hand(case, case.supports[0])
        self.assertEqual([dd.sha256_of(z) for z in case.supports], before)


class ScaleTest(unittest.TestCase):
    """RNF-031-01: los generadores a escala de la T33 (3,2 M celdas, un destino de 50 ha, 20 periodos de un hueco) sin tenerlos en el disco."""

    def test_the_scale_grid_and_the_50_ha_dump(self) -> None:
        self.assertEqual((dd.SCALE_ROWS, dd.SCALE_COLS), (constraints_data.ROWS, constraints_data.COLS))
        self.assertAlmostEqual(dd.SCALE_ROWS * dd.SCALE_COLS / 1e6, 3.1556, places=4)
        self.assertEqual(dd.SCALE_DUMP.area, 500000.0)
        self.assertLessEqual(dd.SCALE_DUMP.x1 + 3 * dd.SCALE_CELL_M, dd.SCALE_COLS * dd.SCALE_CELL_M, "la ventana (perímetro más 3 celdas) cabe")
        self.assertGreaterEqual(dd.SCALE_DUMP.x0 - 3 * dd.SCALE_CELL_M, 0.0)
        z = dd.scale_terrain()
        self.assertEqual(z.shape, (dd.SCALE_ROWS, dd.SCALE_COLS))
        self.assertEqual(z.dtype, np.float64)
        self.assertTrue((z == dd.GROUND_M).all())

    def test_the_hole_supports_are_generated_one_at_a_time(self) -> None:
        supports = dd.scale_hole_supports(periods=20)
        first = next(supports)
        second = next(supports)
        self.assertEqual(first.shape, (dd.SCALE_ROWS, dd.SCALE_COLS))
        self.assertIsNot(first, second)
        pit = dd.rect_mask(dd.SCALE_HOLE, dd.SCALE_ROWS, dd.SCALE_COLS, dd.SCALE_CELL_M)
        self.assertTrue((first[~pit] == dd.GROUND_M).all())
        self.assertLess(float(first[pit].max()), dd.GROUND_M)
        self.assertLess(float(second[pit].max()), float(first[pit].max()), "cada periodo, más hondo")
        self.assertEqual(len(list(dd.scale_hole_supports(periods=20))), 20)

    def test_hash_of_an_array_is_stable_and_sensitive(self) -> None:
        a = dd.flat_terrain()
        self.assertEqual(dd.sha256_of(a), dd.sha256_of(dd.flat_terrain()))
        self.assertEqual(len(dd.sha256_of(a)), 64)
        b = dd.flat_terrain()
        b[3, 4] += 1e-9
        self.assertNotEqual(dd.sha256_of(a), dd.sha256_of(b))
        self.assertNotEqual(dd.sha256_of(a), dd.sha256_of(a.reshape(240, 60)), "la forma cuenta")


if __name__ == "__main__":
    unittest.main()
