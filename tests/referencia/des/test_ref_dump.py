# SPDX-License-Identifier: GPL-3.0-or-later
"""Caso de referencia del destino del estéril (spec 031, T06; HU-031-1; RF-031-03; CE-031-01; plan 031 §5.4 A2, §7.1).

**CE-031-01** · una escombrera en un **perímetro cuadrado de 200 m** sobre terreno llano, con h = 9 m, α = 34° y B = 5 m (**valores de prueba, HIPÓTESIS**: ninguno es un valor por defecto del producto; el ancla
del perfil, en el terreno):

- el **volumen de sus bancos** es el analítico —la forma cerrada de los troncos de pirámide ``h/3·(A₁ + A₂ + √(A₁·A₂))`` por banco y la pirámide de la cima— **a ≤ 0,1 %** con celdas de ≤ 2 m: la cima (sin
  coronación) da 603.879,05 m³ y cada coronación en un ancla, 1.009 a 1.045 m, el de la curva de ``tests.support.dump_data.capacity_curve`` (281.403,22 · 458.263,89 · 554.807,67 · 595.260,21 ·
  603.847,17 m³); a 2 m el error medido es de **+0,001 %** y a 1 m de **+0,006 %**;
- la métrica es la **euclídea exacta** (P-7, ADR-0014 §3): con ella el volumen es el analítico; el *chamfer* 5×5 (±1,4 % de distancia, RF-013-12) da **−1,5 %** en la cima y **−1,0 %** a 1.027 m, y no es
  el de CE-031-01 (se registra como parámetro de la operación);
- el **pie** se mide desde el borde del perímetro y no desde el centro de la celda de semilla (hallazgo 1 de la T01): sin esa corrección el volumen salía de más, por encima de la tolerancia; con ella, la
  superficie es celda a celda la del oráculo por nudos;
- **ninguna celda cortada** frente al apoyo (< 1 m³) y la inclinación de una cara no pasa de α.

**CE-031-02** (spec 031, T08; RF-031-05; plan 031 §5.4 A4) · pedido un volumen V al mismo destino, la superficie lo contiene **a ≤ 0,1 %**, con el último banco parcial **solo en el interior** (hacia dentro de
su posición natural, a no menos de la distancia mínima a la cresta del talud exterior, por defecto la berma B): el volumen del banco desplazado δ es, **en forma cerrada**,
``V(c_l; L) + V(c_u; L − 2δ) − V(c_l; L − 2δ)`` (la integral exacta de ``dump_data.analytic_volume`` con un cuadrado de lado menor para el banco que se desplaza) y el δ del cierre queda a menos de
0,5 m del analítico del volumen pedido.

**CE-031-05, la mitad de las zonas** (spec 031, T09; RF-031-07; plan 031 §5.4 A5) · la balsa «sin relleno» (30 × 40 m) y dos intocables (20 × 20 m) dentro del mismo perímetro de 200 m quedan con **0 m³**, quitan
1.200 + 400 + 400 m² de perímetro y la capacidad que se pierde es la de la suma celda a celda por nudos (253.388,42 m³ con la coronación en 1.027 m, a ≤ 0,5 % de la capacidad); y una zona que cubre **todo** el perímetro
quita **toda** la capacidad, la forma cerrada de los troncos de pirámide (603.879,05 m³ en la cima, a ≤ 0,1 %), con celdas de 2 m y de 1 m.
"""

from __future__ import annotations

import unittest
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender

domain = import_geoblender("design.dump_domain")
surface_mod = import_geoblender("design.dump_surface")
design_model = import_geoblender("design.model")
domain_model = import_geoblender("design.dump_model")
grid_mod = import_geoblender("gis.grid")

ABS = np.array([500000.0, 4400000.0])
TOLERANCE = 1e-3
CROWNS = (1009.0, 1018.0, 1027.0, 1036.0, 1045.0)


def analytic_partial(lower: float, upper: float, shift_m: float) -> float:
    """El volumen exacto (m³) del cuadrado de 200 m con el banco parcial entre las coronaciones ``lower`` y ``upper`` desplazado ``δ`` hacia dentro: ``V(c_l; L) + V(c_u; L − 2δ) − V(c_l; L − 2δ)``."""
    inner = dd.PERIMETER_SIDE_M - 2.0 * shift_m
    return dd.analytic_volume(dd.PERIMETER_SIDE_M, dd.PROFILE, lower) + dd.analytic_volume(inner, dd.PROFILE, upper) - dd.analytic_volume(inner, dd.PROFILE, lower)


def envelope_of(cell: float, metric: str) -> tuple[Any, np.ndarray]:
    n = round(dd.FLAT_ROWS * dd.CELL_M / cell)
    grid = grid_mod.Grid(ABS[0], ABS[1] + n * cell, cell, cell, n, n)
    support = np.full(grid.shape, dd.GROUND_M)
    cells = domain.dump_cells(((dd.PERIMETER.ring() + ABS,),), grid, spill_m=0.0, fill_allowed=np.ones(grid.shape, dtype=bool), data=np.ones(grid.shape, dtype=bool))
    profile = design_model.BenchProfile("expl", "PERFIL_ESCOMBRERA", dd.PROFILE.h_m, dd.PROFILE.face_deg, dd.PROFILE.berm_m, dd.PROFILE.anchor_m)
    return surface_mod.compute_envelope(cells, support, profile, metric), support


class SquareDumpReferenceTest(unittest.TestCase):
    """CE-031-01: el volumen analítico de los bancos del cuadrado de 200 m a ≤ 0,1 % con celdas de 2 m y de 1 m."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.found = {cell: envelope_of(cell, "exact")[0] for cell in (2.0, 1.0)}

    def volume(self, cell: float, crown: float | None) -> float:
        fill, cut = surface_mod.fill_cut_m3(self.found[cell], crown)
        self.assertLess(cut, 1.0)
        return fill

    def test_the_apex_volume_is_the_closed_form(self) -> None:
        """La cima (sin coronación): 603.879,05 m³, la forma cerrada de los troncos de pirámide, a ≤ 0,1 % (medido: +0,001 % a 2 m y +0,006 % a 1 m)."""
        wanted = dd.frusta_volume(200.0, dd.PROFILE, None)
        self.assertAlmostEqual(wanted, 603879.05, delta=0.01)
        for cell in (2.0, 1.0):
            with self.subTest(cell=cell):
                self.assertLessEqual(abs(self.volume(cell, None) / wanted - 1.0), TOLERANCE)

    def test_every_crown_of_the_capacity_curve_is_the_analytic_volume(self) -> None:
        """Cada punto de la curva de capacidad (coronación en 1.009 … 1.045 m) es el volumen analítico de ``dump_data.capacity_curve`` a ≤ 0,1 %."""
        curve = {row.crown_m: row.volume_m3 for row in dd.capacity_curve(200.0, dd.PROFILE)}
        self.assertEqual(sorted(curve)[:5], list(CROWNS))
        for cell in (2.0, 1.0):
            for crown in CROWNS:
                with self.subTest(cell=cell, crown=crown):
                    self.assertLessEqual(abs(self.volume(cell, crown) / curve[crown] - 1.0), TOLERANCE)

    def test_the_chamfer_metric_is_not_the_reference_metric(self) -> None:
        """P-7: el *chamfer* 5×5 se queda a ±1,4 % de distancia (RF-013-12): ≈ −1,5 % de volumen en la cima, fuera de CE-031-01 y dentro de lo que dice la 013."""
        chamfer, _ = envelope_of(2.0, "chamfer5")
        fill, _ = surface_mod.fill_cut_m3(chamfer, None)
        error = fill / dd.frusta_volume(200.0, dd.PROFILE, None) - 1.0
        self.assertGreater(abs(error), TOLERANCE)
        self.assertLess(abs(error), 0.02)


class RequestedVolumeReferenceTest(unittest.TestCase):
    """CE-031-02: el volumen pedido a ≤ 0,1 % con celdas de 2 m y de 1 m, el banco parcial solo en el interior y el desplazamiento del analítico."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.found = {}
        for cell in (2.0, 1.0):
            envelope, _support = envelope_of(cell, "exact")
            curve = surface_mod.compute_capacity_curve(envelope, max_crown_m=None, min_thickness_m=0.02)
            cls.found[cell] = (envelope, curve)

    def close(self, cell: float, volume: float) -> Any:
        envelope, curve = self.found[cell]
        return surface_mod.compute_closing(envelope, curve, volume, min_thickness_m=0.02, min_crest_distance_m=dd.PROFILE.berm_m, tolerance=TOLERANCE)

    def test_the_requested_volume_is_contained_within_a_tenth_of_a_percent(self) -> None:
        """350.000 m³ (entre 1.009 y 1.018 m), 500.000 (entre 1.018 y 1.027), 570.000 (entre 1.027 y 1.036) y 160.000 (bajo el primer ancla): a ≤ 0,1 % de V con celdas de 2 m y de 1 m."""
        for cell in (2.0, 1.0):
            for volume in (160000.0, 350000.0, 500000.0, 570000.0):
                with self.subTest(cell=cell, volume=volume):
                    found = self.close(cell, volume)
                    self.assertLessEqual(abs(found.volume_m3 / volume - 1.0), TOLERANCE)
                    self.assertLessEqual(found.evaluations, 14)

    def test_the_partial_bench_is_inside_and_its_shift_is_the_analytic_one(self) -> None:
        """Con el volumen del analítico (forma cerrada) del banco desplazado: δ ≥ 0 (solo hacia dentro), el volumen del cierre es el de la forma cerrada con su δ a ≤ 0,1 % y el δ está a menos de 0,5 m."""
        curve = {row.crown_m: row.volume_m3 for row in dd.capacity_curve(200.0, dd.PROFILE)}
        for cell in (2.0, 1.0):
            for lower, upper, volume in ((1009.0, 1018.0, 350000.0), (1018.0, 1027.0, 500000.0), (1027.0, 1036.0, 570000.0)):
                with self.subTest(cell=cell, volume=volume):
                    self.assertLess(curve[lower], volume)
                    self.assertLess(volume, curve[upper])
                    found = self.close(cell, volume)
                    self.assertGreater(found.shift_m, 0.0)
                    self.assertEqual((found.anchor_m, found.crown_m), (lower, upper))
                    self.assertLessEqual(abs(found.volume_m3 / analytic_partial(lower, upper, found.shift_m) - 1.0), TOLERANCE)
                    low, high = 0.0, 80.0
                    for _ in range(80):
                        mid = 0.5 * (low + high)
                        low, high = (mid, high) if analytic_partial(lower, upper, mid) > volume else (low, mid)
                    self.assertLessEqual(abs(found.shift_m - 0.5 * (low + high)), 0.5)
                    envelope = self.found[cell][0]
                    below, above = surface_mod.surface(envelope, lower), surface_mod.surface(envelope, upper)
                    self.assertTrue(bool((found.surface >= below).all()))
                    self.assertTrue(bool((found.surface <= above).all()))


def lost_job(cell: float, zones: tuple[dd.Zone, ...], crown_m: float | None) -> Any:
    """El destino de 200 m con las zonas ``zones`` como zonas «sin relleno» de la 012 y la coronación máxima ``crown_m``, sobre terreno llano con celdas de ``cell`` metros."""
    n = round(dd.FLAT_ROWS * dd.CELL_M / cell)
    grid = grid_mod.Grid(ABS[0], ABS[1] + n * cell, cell, cell, n, n)
    spec = domain_model.DumpSpec("DMP-001", name="Escombrera de referencia", kind="exterior", layer="perimetros", priority=1, profile="expl", spill_m=0.0, closing="capacity", metric="exact",
                                 max_crown_m=crown_m)
    profile = design_model.BenchProfile("expl", "PERFIL_ESCOMBRERA", dd.PROFILE.h_m, dd.PROFILE.face_deg, dd.PROFILE.berm_m, dd.PROFILE.anchor_m)
    return domain_model.DumpJob(spec=spec, grid=grid, support=np.full(grid.shape, dd.GROUND_M), profile=profile, perimeters=((dd.PERIMETER.ring() + ABS,),), fill_allowed=np.ones(grid.shape, dtype=bool),
                                untouchable=np.zeros(grid.shape, dtype=bool), zones=tuple(domain_model.RestrictionZone(zone.code, dd.rect_mask(zone.rect, n, n, cell)) for zone in zones), min_thickness_m=0.02)


class LostCapacityReferenceTest(unittest.TestCase):
    """CE-031-05 (la mitad de las zonas) y RF-031-07: la capacidad que quitan las zonas y los 0 m³ de su interior."""

    def test_the_balsa_and_the_untouchables_take_the_oracle_capacity_and_get_nothing(self) -> None:
        """La pérdida total a 1.027 m es la del oráculo celda a celda (≤ 0,5 % de la capacidad), sus áreas son 1.200, 400 y 400 m² y ninguna de sus celdas recibe relleno."""
        job = lost_job(2.0, dd.ZONES, 1027.0)
        found = surface_mod.compute_lost_capacity(job)
        wanted = dd.cell_sum_volume(dd.PROFILE, 1027.0) - dd.cell_sum_volume(dd.PROFILE, 1027.0, zones=dd.ZONES)
        self.assertAlmostEqual(wanted, 253388.42, delta=1.0)
        self.assertLessEqual(abs(found.lost_m3 - wanted), 5e-3 * found.unrestricted_m3)
        self.assertEqual([item.area_m2 for item in found.zones], [1200.0, 400.0, 400.0])
        cells = domain.cells_of(job)
        envelope = surface_mod.compute_envelope(cells, job.support, job.profile, "exact")
        filled = surface_mod.surface(envelope, 1027.0) - envelope.ground
        for zone in dd.ZONES:
            self.assertEqual(float(filled[dd.rect_mask(zone.rect, dd.FLAT_ROWS, dd.FLAT_COLS, dd.CELL_M)[cells.window]].sum()), 0.0)

    def test_a_zone_that_covers_the_perimeter_takes_the_whole_closed_form_capacity(self) -> None:
        """Una zona de 200 × 200 m no deja relleno: pierde toda la capacidad, 603.879,05 m³ (los troncos de pirámide), a ≤ 0,1 % con celdas de 2 m y de 1 m."""
        for cell in (2.0, 1.0):
            with self.subTest(cell=cell):
                found = surface_mod.compute_lost_capacity(lost_job(cell, (dd.Zone("todo", "no_fill", dd.PERIMETER),), None))
                self.assertEqual(found.restricted_m3, 0.0)
                self.assertEqual(found.lost_area_m2, dd.PERIMETER_SIDE_M**2)
                self.assertLessEqual(abs(found.lost_m3 / dd.frusta_volume(200.0, dd.PROFILE, None) - 1.0), TOLERANCE)


if __name__ == "__main__":
    unittest.main()
