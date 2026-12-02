# SPDX-License-Identifier: GPL-3.0-or-later
"""La capacidad que las restricciones le quitan a un destino del estéril (spec 031, T09; HU-031-1, HU-031-4; RF-031-07; CE-031-05; plan 031 §5.4 A5 y H-14).

Sin proyecto y con mallas de 120 × 120 celdas de 2 m (``tests.support.dump_data``). Los oráculos son de **otra manera** que el código: la suma celda a celda por nudos de ``dump_data``
(``cell_sum_volume`` con las zonas que cada caso deja; ``lost_alone`` y ``lost_marginal``), la forma cerrada de los troncos de pirámide para la capacidad sin restricciones y el área de cada zona
dentro del perímetro por su rectángulo (``zone_area_inside``). La zona de 1.200 m² (la balsa «sin relleno») y los dos intocables de 400 m² están dentro del perímetro de 200 m; la coronación máxima
es 1.027 m, donde el oráculo da una pérdida total de 253.388 m³.

La lectura de «quitando solo esa restricción» (hallazgo 3 de la T01): las dos del modelo, nombradas —``alone_m3`` («si fuera la única») y ``marginal_m3`` («además de las demás»)— **y ninguna suma**
(H-14); la que lleva el aviso en primer lugar es la marginal, la del plan («quitando solo esa restricción» a todas las demás).

Cubre: RF-031-07 (ni un metro cúbico en un intocable, en una zona «sin relleno» ni fuera del relleno admitido; el área de perímetro que cada zona quita, en m², y la capacidad que se pierde, en m³,
con su lugar) y CE-031-05 (la balsa «sin relleno» y el intocable dentro del perímetro quedan con 0 m³).
"""

from __future__ import annotations

import hashlib
import math
import unittest
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design.test_dump_domain import ABS, make_grid, make_job, make_profile, make_spec, zone_mask

surface_mod = import_geoblender("design.dump_surface")
domain = import_geoblender("design.dump_domain")
model = import_geoblender("design.dump_model")

CROWN_M = 1027.0
"""La coronación máxima de los oráculos de ``dump_data`` (253.388 m³ de pérdida total)."""
E_M = 0.02
"""El espesor mínimo de la 012 (``res.verify.min_thickness_m``, 0,02 m, ADOPTADO)."""
REL = 0.02
"""La tolerancia relativa de **la pérdida** frente a la suma celda a celda por nudos: el pie de una esquina convexa de una zona queda algo más de media celda del centro de la semilla (decisión (a)
de la T06: ≤ 0,3 % del volumen de cada destino, que en una resta de dos destinos parecidos es una fracción pequeña de lo que se pierde)."""


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


def job_of(zones: tuple[dd.Zone, ...] = dd.ZONES, *, crown_m: float | None = CROWN_M, spill_m: float = 0.0, metric: str = "exact", **changes: Any) -> Any:
    """Un destino de 200 m con las zonas dadas como zonas de la 012 (cada una con su código) y la coronación máxima ``crown_m``."""
    spec = make_spec(max_crown_m=crown_m, spill_m=spill_m, metric=metric)
    job = make_job(spec, zones=[(zone.code, zone_mask(zone.rect)) for zone in zones], **changes)
    return model.DumpJob(spec=job.spec, grid=job.grid, support=job.support, profile=job.profile, perimeters=job.perimeters, fill_allowed=job.fill_allowed, untouchable=job.untouchable, zones=job.zones,
                         min_thickness_m=E_M)


def es(value: float) -> str:
    """Una cifra de un aviso como la escribe el mensaje en español: redondeada a milésimas y con coma decimal."""
    return str(round(value, 3)).replace(".", ",")


def lost_of(job: Any, **options: Any) -> Any:
    return surface_mod.compute_lost_capacity(job, **options)


def by_code(result: Any) -> dict[str, Any]:
    return {item.zone: item for item in result.zones}


def oracle_volume(crown_m: float | None, zones: tuple[dd.Zone, ...], **options: Any) -> float:
    return dd.cell_sum_volume(dd.PROFILE, crown_m, zones=zones, **options)


class ZeroInTheZonesTest(unittest.TestCase):
    """CE-031-05 (la mitad de las restricciones) y RF-031-07: la balsa «sin relleno» y los intocables dentro del perímetro quedan con **0 m³**."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = job_of()
        cls.cells = domain.cells_of(cls.job)
        cls.profile = make_profile()
        cls.envelope = surface_mod.compute_envelope(cls.cells, cls.job.support, cls.profile, "exact")

    def zone_cells(self, rect: dd.Rect) -> np.ndarray:
        return zone_mask(rect)[self.cells.window]

    def test_the_cells_of_the_zones_get_no_fill_at_any_crown(self) -> None:
        """Ni la balsa ni ninguno de los dos intocables reciben un metro cúbico, con la cima y con cada coronación de la curva: 0 m³, no «poco»."""
        for crown in (None, 1009.0, 1018.0, CROWN_M):
            surface = surface_mod.surface(self.envelope, crown)
            for zone in dd.ZONES:
                with self.subTest(crown=crown, zone=zone.code):
                    inside = self.zone_cells(zone.rect)
                    self.assertTrue(inside.any())
                    self.assertEqual(float((surface[inside] - self.envelope.ground[inside]).sum()), 0.0)

    def test_the_cells_where_the_zones_forbid_fill_are_seeds_of_the_foot_at_the_level_of_the_support(self) -> None:
        """Las 500 celdas de las zonas dentro del perímetro son semillas del pie, a la cota del apoyo (A1): de ahí sube el talud hacia las zonas."""
        forbidden = np.zeros(self.cells.shape, dtype=bool)
        for zone in dd.ZONES:
            forbidden |= zone_mask(zone.rect)
        self.assertEqual(int((self.cells.seeds & forbidden[self.cells.window]).sum()), 500)
        self.assertFalse((self.cells.fill & forbidden[self.cells.window]).any())

    def test_the_untouchables_and_what_is_outside_the_admitted_fill_get_no_fill_either(self) -> None:
        """Los intocables (la máscara de la 012) y lo que está fuera del relleno admitido también quedan con 0 m³: se miden con sus cuatro cifras igual que una zona."""
        untouchable = zone_mask(dd.ZONES[1].rect) | zone_mask(dd.ZONES[2].rect)
        outside = zone_mask(dd.Rect(20.0, 180.0, 220.0, 220.0))  # una franja de 40 m en el borde norte del perímetro
        job = job_of((dd.ZONES[0],), untouchable=untouchable, fill_allowed=~outside)
        cells = domain.cells_of(job)
        envelope = surface_mod.compute_envelope(cells, job.support, make_profile(), "exact")
        surface = surface_mod.surface(envelope, CROWN_M)
        for mask in (untouchable, outside, zone_mask(dd.ZONES[0].rect)):
            window = mask[cells.window]
            self.assertEqual(float((surface[window] - envelope.ground[window]).sum()), 0.0)


class LostCapacityOracleTest(unittest.TestCase):
    """RF-031-07: el área y la capacidad de cada zona frente al cálculo a mano (la suma celda a celda por nudos y la forma cerrada)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = job_of()
        cls.found = lost_of(cls.job)
        cls.zones = by_code(cls.found)

    def close(self, found: float, wanted: float, rel: float = REL) -> None:
        self.assertLessEqual(abs(found - wanted), rel * abs(wanted), f"{found} frente a {wanted}: {(found / wanted - 1.0) * 100:+.3f} %")

    def test_the_three_zones_are_measured_in_the_order_they_are_declared(self) -> None:
        self.assertEqual([item.zone for item in self.found.zones], ["huerta", "intocable", "intocable_lejano"])
        self.assertTrue(all(isinstance(item, model.LostByZone) for item in self.found.zones))
        self.assertEqual(self.found.zone_count, 3)
        self.assertFalse(self.found.capped)

    def test_the_area_each_zone_takes_from_the_perimeter_is_its_cells_inside_it(self) -> None:
        """La balsa, 30 × 40 m = 1.200 m²; cada intocable, 20 × 20 m = 400 m² (sus celdas con el centro dentro del perímetro); y la unión, 2.000 m²."""
        for zone in dd.ZONES:
            with self.subTest(zone=zone.code):
                self.assertEqual(self.zones[zone.code].area_m2, dd.zone_area_inside(zone))
        self.assertEqual([self.zones[code].area_m2 for code in ("huerta", "intocable", "intocable_lejano")], [1200.0, 400.0, 400.0])
        self.assertEqual(self.found.lost_area_m2, 2000.0)

    def test_the_capacity_without_restrictions_is_the_closed_form_and_with_them_the_cell_sum(self) -> None:
        """Sin restricciones, la capacidad a 1.027 m es la forma cerrada de los troncos de pirámide (a ≤ 0,1 %); con las tres, la suma celda a celda por nudos."""
        self.close(self.found.unrestricted_m3, dd.frusta_volume(200.0, dd.PROFILE, CROWN_M), 1e-3)
        self.close(self.found.restricted_m3, oracle_volume(CROWN_M, dd.ZONES), 5e-3)
        self.assertEqual(self.found.lost_m3, self.found.unrestricted_m3 - self.found.restricted_m3)

    def test_the_total_loss_is_the_unrestricted_curve_minus_the_restricted_one(self) -> None:
        """La pérdida total, 253.388 m³ a 1.027 m (el oráculo celda a celda de la T01)."""
        wanted = oracle_volume(CROWN_M, ()) - oracle_volume(CROWN_M, dd.ZONES)
        self.assertAlmostEqual(wanted, 253388.42, delta=1.0)
        self.close(self.found.lost_m3, wanted)

    def test_what_a_zone_takes_if_it_were_the_only_one_is_the_oracle(self) -> None:
        for zone in dd.ZONES:
            with self.subTest(zone=zone.code):
                self.close(self.zones[zone.code].alone_m3, dd.lost_alone(zone, dd.PROFILE, CROWN_M))

    def test_what_a_zone_takes_on_top_of_the_others_is_the_oracle(self) -> None:
        for zone in dd.ZONES:
            with self.subTest(zone=zone.code):
                self.close(self.zones[zone.code].marginal_m3, dd.lost_marginal(zone, dd.PROFILE, CROWN_M))

    def test_the_figures_of_different_zones_do_not_add_up_in_either_reading(self) -> None:
        """H-14: la balsa y el intocable vecino (a 6 m) comparten cono. Ni lo que cada una quita **sola** (suma 384.316 m³ frente a 253.388) ni lo que quita **de más** (135.147 m³) suman el total."""
        alone = sum(item.alone_m3 for item in self.found.zones)
        marginal = sum(item.marginal_m3 for item in self.found.zones)
        self.assertGreater(alone, 1.2 * self.found.lost_m3)
        self.assertLess(marginal, 0.8 * self.found.lost_m3)
        for item in self.found.zones:
            self.assertGreaterEqual(item.alone_m3, item.marginal_m3)
            self.assertLess(item.alone_m3, self.found.lost_m3 * 1.0001)
            self.assertLess(item.marginal_m3, self.found.lost_m3 * 1.0001)

    def test_the_place_of_a_zone_is_one_of_its_cells_and_its_centroid_the_centre_of_them(self) -> None:
        """El lugar es la celda de la zona más cercana a su centroide (absoluta, float64, norte de 4,4 Mm) y el centroide, el centro de sus celdas: el de la balsa, (75; 130) m locales."""
        balsa = self.zones["huerta"]
        self.assertEqual(balsa.centroid, (ABS[0] + 75.0, ABS[1] + 130.0))
        self.assertEqual(balsa.place, (ABS[0] + 75.0, ABS[1] + 131.0))  # el centro de celda a 1 m al norte del centroide, el primero en el orden de las filas
        for item, zone in zip(self.found.zones, dd.ZONES):
            x, y = item.place[0] - ABS[0], item.place[1] - ABS[1]
            self.assertTrue(zone.rect.x0 < x < zone.rect.x1 and zone.rect.y0 < y < zone.rect.y1, zone.code)
        self.assertEqual(self.zones["intocable_lejano"].centroid, (ABS[0] + 160.0, ABS[1] + 70.0))

    def test_each_zone_has_its_finding_with_both_readings(self) -> None:
        """Un aviso por zona (``des.dump_lost_zone``) con el destino, la zona, el área, el lugar y las dos pérdidas, y que dice que no suman; sin avisar del tope (hay 3 zonas)."""
        self.assertEqual([item.code for item in self.found.findings], ["des.dump_lost_zone"] * 3)
        first = self.found.findings[0]
        self.assertEqual(first.dump, "DMP-001")
        self.assertEqual(first.area_m2, 1200.0)
        self.assertEqual(first.place, self.zones["huerta"].place)
        self.assertEqual(first.volume_m3, self.zones["huerta"].marginal_m3)
        text = first.text("es")
        for part in ("Escombrera norte", "huerta", "1200", "si fuera la única", "además de las otras", "no suman"):
            self.assertIn(part, text)
        self.assertIn(es(self.zones["huerta"].alone_m3), text)
        self.assertIn(es(self.zones["huerta"].marginal_m3), text)


class WithoutAMaximumCrownTest(unittest.TestCase):
    """A5: «a la misma coronación máxima»: sin cota máxima, la capacidad de cada destino es la de su cima (la curva más corta con restricciones: la cima baja)."""

    def test_the_capacity_is_the_last_volume_of_each_curve(self) -> None:
        """Sin restricciones, la cima (603.879,05 m³, forma cerrada); con ellas, la suma celda a celda en su cima; la pérdida es la diferencia de las dos capacidades."""
        found = lost_of(job_of(crown_m=None))
        self.assertAlmostEqual(found.unrestricted_m3, dd.frusta_volume(200.0, dd.PROFILE, None), delta=1e-3 * found.unrestricted_m3)
        wanted = oracle_volume(None, ()) - oracle_volume(None, dd.ZONES)
        self.assertAlmostEqual(found.lost_m3, wanted, delta=0.02 * wanted)
        self.assertGreater(found.lost_m3, 0.0)
        self.assertLess(found.restricted_m3, found.unrestricted_m3)

    def test_the_curve_that_is_already_calculated_is_not_recalculated(self) -> None:
        """Con la curva del propio destino (la de las zonas, ya calculada por quien llama) el resultado es el mismo y cuesta dos envolventes menos: sin restricciones y la de cada zona, no la de todas."""
        job = job_of(crown_m=CROWN_M)
        cells = domain.cells_of(job)
        envelope = surface_mod.compute_envelope(cells, job.support, make_profile(), "exact")
        curve = surface_mod.compute_capacity_curve(envelope, max_crown_m=CROWN_M, min_thickness_m=E_M)
        again, plain = lost_of(job, curve=curve), lost_of(job)
        self.assertEqual(again.evaluations, 1 + 2 * 3)
        self.assertEqual(plain.evaluations, 2 + 2 * 3)
        self.assertEqual(again.lost_m3, plain.lost_m3)
        self.assertEqual([(i.alone_m3, i.marginal_m3) for i in again.zones], [(i.alone_m3, i.marginal_m3) for i in plain.zones])


class FewZonesTest(unittest.TestCase):
    """Los casos pequeños: sin zonas, una sola, una que cubre todo el perímetro, una que solo cae en el derrame y una fuera de todo."""

    def test_without_restrictions_nothing_is_lost(self) -> None:
        found = lost_of(job_of(()))
        self.assertEqual((found.lost_m3, found.lost_area_m2, found.zones, found.findings, found.zone_count), (0.0, 0.0, (), (), 0))
        self.assertEqual(found.unrestricted_m3, found.restricted_m3)
        self.assertGreater(found.restricted_m3, 0.0)
        self.assertEqual(found.evaluations, 1)

    def test_with_one_zone_the_two_readings_and_the_total_are_the_same_number(self) -> None:
        """Con una sola zona, lo que quita sola, lo que quita de más y el total son lo mismo, y no cuesta más envolventes que las dos del total."""
        found = lost_of(job_of((dd.ZONES[0],)))
        (item,) = found.zones
        self.assertEqual((item.alone_m3, item.marginal_m3), (found.lost_m3, found.lost_m3))
        self.assertEqual(item.area_m2, 1200.0)
        self.assertEqual(found.evaluations, 2)
        self.assertAlmostEqual(found.lost_m3, dd.lost_alone(dd.ZONES[0], dd.PROFILE, CROWN_M), delta=REL * found.lost_m3)

    def test_a_zone_that_covers_the_whole_perimeter_takes_the_whole_capacity(self) -> None:
        """Cálculo a mano: una zona que cubre todo el perímetro (40.000 m²) no deja relleno: la capacidad queda en 0 m³ y se pierde toda, 603.879,05 m³ en la cima (la forma cerrada)."""
        whole = dd.Zone("todo", "no_fill", dd.PERIMETER)
        found = lost_of(job_of((whole,), crown_m=None))
        (item,) = found.zones
        self.assertEqual(found.restricted_m3, 0.0)
        self.assertEqual(item.area_m2, 40000.0)
        self.assertEqual(found.lost_area_m2, 40000.0)
        self.assertAlmostEqual(found.lost_m3, 603879.05, delta=1e-3 * 603879.05)
        self.assertEqual(found.lost_m3, found.unrestricted_m3)

    def test_a_zone_only_in_the_spill_takes_no_perimeter_but_does_take_capacity(self) -> None:
        """Una zona en la franja del derrame (derrame 12 m), fuera del perímetro: no le quita área de perímetro (0 m²) pero sí capacidad, y su lugar está en el derrame."""
        zone = dd.Zone("charca", "no_fill", dd.Rect(224.0, 100.0, 232.0, 140.0))
        job = job_of((zone,), spill_m=12.0)
        found = lost_of(job)
        (item,) = found.zones
        self.assertEqual((item.area_m2, found.lost_area_m2), (0.0, 0.0))
        self.assertGreater(item.marginal_m3, 0.0)
        # una zona fina y pequeña: el pie de sus esquinas convexas (decisión (a) de la T06) pesa más en su pérdida; se exige ≤ 0,3 % del volumen del destino, la cota de esa decisión
        self.assertAlmostEqual(item.marginal_m3, dd.lost_alone(zone, dd.PROFILE, CROWN_M, spill_m=12.0), delta=0.003 * found.unrestricted_m3)
        self.assertTrue(zone.rect.x0 < item.place[0] - ABS[0] < zone.rect.x1 and zone.rect.y0 < item.place[1] - ABS[1] < zone.rect.y1)

    def test_a_zone_that_does_not_reach_the_spill_is_not_a_restriction_of_this_dump(self) -> None:
        """Una zona lejos del perímetro y de su derrame no le quita nada: no sale, ni cuesta una envolvente."""
        far = dd.Zone("lejana", "no_fill", dd.Rect(230.0, 20.0, 236.0, 30.0))
        found = lost_of(job_of((far,)))
        self.assertEqual((found.zones, found.zone_count, found.lost_m3, found.evaluations), ((), 0, 0.0, 1))

    def test_a_zone_partly_outside_the_perimeter_only_counts_what_is_inside(self) -> None:
        """Una zona de 40 × 40 m con la mitad dentro del perímetro (x de 200 a 240 m): quita 20 × 40 = 800 m² de perímetro."""
        edge = dd.Zone("borde", "no_fill", dd.Rect(200.0, 100.0, 240.0, 140.0))
        (item,) = lost_of(job_of((edge,))).zones
        self.assertEqual(item.area_m2, dd.zone_area_inside(edge))
        self.assertEqual(item.area_m2, 800.0)


class ZoneKindsTest(unittest.TestCase):
    """Las tres clases de restricción de la 012: la zona «sin relleno» (con su código), los intocables (una máscara) y lo que queda fuera del relleno admitido."""

    def test_the_untouchables_and_the_outside_of_the_admitted_fill_are_zones_with_their_own_code(self) -> None:
        """Los intocables dan una zona ``intocables`` (400 + 400 m²) y lo que queda fuera del relleno admitido, otra ``fuera_relleno_admitido``: cada una con las mismas cifras que si fuera una zona."""
        outside_rect = dd.Rect(20.0, 180.0, 220.0, 220.0)
        untouchable = zone_mask(dd.ZONES[1].rect) | zone_mask(dd.ZONES[2].rect)
        job = job_of((dd.ZONES[0],), untouchable=untouchable, fill_allowed=~zone_mask(outside_rect))
        found = lost_of(job)
        self.assertEqual([item.zone for item in found.zones], ["huerta", surface_mod.UNTOUCHABLE_ZONE, surface_mod.OUTSIDE_FILL_ZONE])
        zones = by_code(found)
        self.assertEqual(zones[surface_mod.UNTOUCHABLE_ZONE].area_m2, 800.0)
        self.assertEqual(zones[surface_mod.OUTSIDE_FILL_ZONE].area_m2, 8000.0)
        balsa = dd.ZONES[0]
        outside = dd.Zone("fuera", "no_fill", outside_rect)
        as_zones = (balsa, dd.ZONES[1], dd.ZONES[2], outside)
        wanted_total = oracle_volume(CROWN_M, ()) - oracle_volume(CROWN_M, as_zones)
        self.assertAlmostEqual(found.lost_m3, wanted_total, delta=REL * wanted_total)
        others = (balsa, outside)
        wanted_marginal = oracle_volume(CROWN_M, others) - oracle_volume(CROWN_M, as_zones)
        self.assertAlmostEqual(zones[surface_mod.UNTOUCHABLE_ZONE].marginal_m3, wanted_marginal, delta=REL * wanted_marginal)
        wanted_alone = oracle_volume(CROWN_M, ()) - oracle_volume(CROWN_M, (dd.ZONES[1], dd.ZONES[2]))
        self.assertAlmostEqual(zones[surface_mod.UNTOUCHABLE_ZONE].alone_m3, wanted_alone, delta=REL * wanted_alone)

    def test_a_restriction_without_cells_in_the_dump_is_not_reported(self) -> None:
        """Con todo el relleno admitido y sin intocables no hay ni ``intocables`` ni ``fuera_relleno_admitido``."""
        self.assertEqual(lost_of(job_of(())).zones, ())


class CapOfTenZonesTest(unittest.TestCase):
    """Un tope de 10 zonas medidas una a una por destino: con más, la pérdida total las incluye todas y se miden y avisan las 10 mayores."""

    @staticmethod
    def many(count: int) -> tuple[dd.Zone, ...]:
        """``count`` zonas «sin relleno» en fila, separadas 10 m, cada una más grande que la anterior: la de índice ``i`` mide 6 × ``2·(i + 1)`` m (``12·(i + 1)`` m² de perímetro)."""
        zones = []
        for i in range(count):
            x0 = 30.0 + 16.0 * i
            zones.append(dd.Zone(f"z{i:02d}", "no_fill", dd.Rect(x0, 100.0, x0 + 6.0, 100.0 + 2.0 * (i + 1))))
        return tuple(zones)

    def test_only_the_ten_largest_are_measured_and_the_total_includes_all(self) -> None:
        zones = self.many(12)
        found = lost_of(job_of(zones))
        self.assertEqual((found.zone_count, len(found.zones), found.capped), (12, 10, True))
        self.assertEqual([item.zone for item in found.zones], [f"z{i:02d}" for i in range(2, 12)], "las 10 de más área (las 2 menores, fuera), en el orden en que se declararon")
        self.assertEqual(found.evaluations, 2 + 2 * 10)
        areas = {item.zone: item.area_m2 for item in found.zones}
        self.assertEqual(areas["z11"], dd.zone_area_inside(zones[11]))
        whole = oracle_volume(CROWN_M, ()) - oracle_volume(CROWN_M, zones)
        self.assertAlmostEqual(found.lost_m3, whole, delta=REL * whole)
        self.assertEqual(found.lost_area_m2, sum(dd.zone_area_inside(zone) for zone in zones))

    def test_the_cap_is_warned_once_with_the_count_the_limit_and_the_total(self) -> None:
        found = lost_of(job_of(self.many(12)))
        capped = [item for item in found.findings if item.code == "des.dump_lost_zones_capped"]
        self.assertEqual(len(capped), 1)
        self.assertEqual(len([item for item in found.findings if item.code == "des.dump_lost_zone"]), 10)
        self.assertEqual((capped[0].value, capped[0].limit), (12.0, 10.0))
        text = capped[0].text("es")
        self.assertIn("12 zonas", text)
        self.assertIn("las 10 mayores", text)
        self.assertIn(es(found.lost_m3), text)

    def test_ten_zones_or_fewer_are_all_measured_without_a_warning(self) -> None:
        found = lost_of(job_of(self.many(10)))
        self.assertEqual((found.zone_count, len(found.zones), found.capped), (10, 10, False))
        self.assertFalse([item for item in found.findings if item.code == "des.dump_lost_zones_capped"])

    def test_the_limit_can_be_lowered(self) -> None:
        found = lost_of(job_of(self.many(5)), max_zones=2)
        self.assertEqual((found.zone_count, [item.zone for item in found.zones], found.capped), (5, ["z03", "z04"], True))
        self.assertEqual(found.evaluations, 2 + 2 * 2)


class DeterminismAndStepsTest(unittest.TestCase):
    """Los pasos, la cancelación y que ninguna entrada cambie."""

    def test_the_inputs_do_not_change_and_the_same_inputs_give_the_same_bits(self) -> None:
        job = job_of()
        before = digest(job.support, job.fill_allowed, job.untouchable, *(zone.mask for zone in job.zones))
        first, second = lost_of(job), lost_of(job)
        self.assertEqual(digest(job.support, job.fill_allowed, job.untouchable, *(zone.mask for zone in job.zones)), before)
        self.assertEqual(first.zones, second.zones)
        self.assertEqual((first.lost_m3, first.restricted_m3, first.unrestricted_m3), (second.lost_m3, second.restricted_m3, second.unrestricted_m3))

    def test_the_calculation_goes_in_steps_and_the_last_one_carries_the_result(self) -> None:
        steps = list(surface_mod.lost_capacity_steps(job_of(), budget_s=0.0))
        self.assertGreater(len(steps), 5)
        self.assertEqual({step.phase for step in steps}, {"lost"})
        self.assertIsInstance(steps[-1].result, surface_mod.LostCapacity)
        self.assertTrue(all(step.result is None for step in steps[:-1]))

    def test_closing_the_generator_halfway_leaves_nothing_and_raises_nothing(self) -> None:
        steps = surface_mod.lost_capacity_steps(job_of(), budget_s=0.0)
        next(steps)
        next(steps)
        steps.close()

    def test_a_result_is_made_of_plain_finite_numbers(self) -> None:
        found = lost_of(job_of())
        for value in (found.lost_m3, found.lost_area_m2, found.restricted_m3, found.unrestricted_m3):
            self.assertTrue(isinstance(value, float) and math.isfinite(value))
        self.assertTrue(all(math.isfinite(v) for item in found.zones for v in (item.area_m2, item.alone_m3, item.marginal_m3, *item.place, *item.centroid)))


class ProgrammingErrorsTest(unittest.TestCase):
    """Un trabajo que no es uno, un tope que no es posible o un destino sin semillas del pie sin restricciones son errores del programa: la preparación rechaza antes."""

    def test_the_wrong_types_are_refused(self) -> None:
        with self.assertRaises(TypeError):
            surface_mod.lost_capacity_steps("DMP-001")
        with self.assertRaises(TypeError):
            surface_mod.lost_capacity_steps(job_of(), curve=[1.0])

    def test_the_limit_is_a_positive_integer(self) -> None:
        for bad in (0, -1):
            with self.assertRaises(ValueError):
                surface_mod.lost_capacity_steps(job_of(), max_zones=bad)
        with self.assertRaises(TypeError):
            surface_mod.lost_capacity_steps(job_of(), max_zones=2.5)

    def test_a_dump_with_no_foot_seeds_without_the_restrictions_cannot_be_compared(self) -> None:
        """Si sin restricciones no hay ningún pie (el perímetro ocupa todo el dato), no hay capacidad sin restricciones que restar: ``ValueError`` con el destino."""
        grid = make_grid()
        support = np.full(grid.shape, np.nan)
        inside = zone_mask(dd.PERIMETER)
        support[inside] = dd.GROUND_M
        job = job_of((dd.ZONES[0],), support=support)
        with self.assertRaisesRegex(ValueError, "DMP-001"):
            lost_of(job)


if __name__ == "__main__":
    unittest.main()
