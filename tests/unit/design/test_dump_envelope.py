# SPDX-License-Identifier: GPL-3.0-or-later
"""La envolvente ascendente única del destino y la superficie de una coronación (spec 031, T06; HU-031-1; RF-031-03; CE-031-01; plan 031 §5.4 A2, P-5 y P-7).

Sin proyecto y con mallas de ≤ 120 × 120 celdas (``tests.support.dump_data``). Los oráculos son de **otra manera** que el código: la escalera por nudos y la suma celda a celda de ``dump_data`` (la
profundidad de cada centro de celda al rectángulo, sin envolvente ni ``bench_fill``), el volumen analítico de los troncos de pirámide y la integral exacta. El hallazgo 1 de la T01 (la media celda del pie con
las semillas en los centros de las celdas: +2,7 % a 2 m) se prueba **resuelto**: la envolvente se mide desde el borde del pie y no desde el centro de la celda de semilla.

Cubre: RF-031-03 (la superficie como un escalonado en relleno por bancos ascendentes anclados a ``z₀ + k·h``, con la cara de α y la berma de B, sin salir del perímetro más el derrame ni del relleno admitido y con un
corte frente al apoyo < 1 m³) y CE-031-01 (el volumen analítico de los bancos a ≤ 0,1 % con celdas de ≤ 2 m, con la métrica euclídea exacta; el *chamfer* 5×5, ±1,4 % de distancia: RF-013-12).
"""

from __future__ import annotations

import hashlib
import math
import unittest
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender

domain = import_geoblender("design.dump_domain")
surface_mod = import_geoblender("design.dump_surface")
design_model = import_geoblender("design.model")
grid_mod = import_geoblender("gis.grid")

ABS = np.array([500000.0, 4400000.0])
"""El origen absoluto de los datos locales de ``dump_data`` (un norte de 4,4 Mm: un float32 lo redondearía a 0,5 m)."""
TAN_FACE = dd.PROFILE.tan_face
TOLERANCE_CE = 1e-3
"""CE-031-01: el volumen analítico a ≤ 0,1 %."""


def make_grid(cell: float = dd.CELL_M) -> Any:
    n = round(dd.FLAT_ROWS * dd.CELL_M / cell)
    return grid_mod.Grid(ABS[0], ABS[1] + n * cell, cell, cell, n, n)


def make_profile(code: str = "expl") -> Any:
    return design_model.BenchProfile(code, "PERFIL_ESCOMBRERA", dd.PROFILE.h_m, dd.PROFILE.face_deg, dd.PROFILE.berm_m, dd.PROFILE.anchor_m)


def parts_of(rect: dd.Rect) -> tuple[tuple[np.ndarray, ...], ...]:
    return ((rect.ring() + ABS,),)


def cells_of(grid: Any, support: np.ndarray, *, spill_m: float = 0.0, zones: tuple[dd.Zone, ...] = (), data: np.ndarray | None = None) -> Any:
    """Las celdas del destino de 200 m con sus zonas «sin relleno» ya quitadas del relleno admitido (lo que hace ``allowed_cells``)."""
    allowed = np.ones(grid.shape, dtype=bool)
    for zone in zones:
        allowed &= ~dd.rect_mask(zone.rect, grid.nrows, grid.ncols, grid.dx)
    with_data = np.isfinite(support) if data is None else data
    return domain.dump_cells(parts_of(dd.PERIMETER), grid, spill_m=spill_m, fill_allowed=allowed, data=with_data)


class Scene:
    """Un destino de prueba: la rejilla, el apoyo, las celdas y la envolvente (calculada una vez)."""

    def __init__(self, *, cell: float = dd.CELL_M, spill_m: float = 0.0, metric: str = "exact", ground_m: float = dd.GROUND_M, zones: tuple[dd.Zone, ...] = (),
                 support: np.ndarray | None = None) -> None:
        self.grid = make_grid(cell)
        self.cell = cell
        self.support = np.full(self.grid.shape, ground_m) if support is None else support
        self.ground_m = ground_m
        self.spill_m = spill_m
        self.zones = zones
        self.cells = cells_of(self.grid, self.support, spill_m=spill_m, zones=zones)
        self.profile = make_profile()
        self.envelope = surface_mod.compute_envelope(self.cells, self.support, self.profile, metric)

    def surface(self, crown_m: float | None = None) -> np.ndarray:
        """La superficie de la **rejilla entera** (el apoyo fuera de la ventana)."""
        return surface_mod.compose(self.envelope, self.support, crown_m)

    def volume(self, crown_m: float | None = None) -> float:
        fill, cut = surface_mod.fill_cut_m3(self.envelope, crown_m)
        assert cut == 0.0
        return fill

    def inside(self) -> np.ndarray:
        """``M`` en la rejilla entera (donde se puede rellenar)."""
        whole = np.zeros(self.grid.shape, dtype=bool)
        whole[self.cells.window] = self.cells.fill
        return whole


def digest(array: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


class AnalyticVolumeTest(unittest.TestCase):
    """CE-031-01 y RF-031-03: el volumen de los bancos es el analítico a ≤ 0,1 % con celdas de 2 m (y de 1 m) y la métrica exacta."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.two = Scene(cell=2.0)
        cls.one = Scene(cell=1.0)

    def close(self, found: float, wanted: float, rel: float = TOLERANCE_CE) -> None:
        self.assertLessEqual(abs(found / wanted - 1.0), rel, f"{found} frente a {wanted}: {(found / wanted - 1.0) * 100:+.4f} %")

    def test_the_square_of_200_m_gives_the_analytic_volume_of_its_benches(self) -> None:
        """CE-031-01: h = 9 m, α = 34°, B = 5 m, terreno llano, sin coronación (la cima): 603.879,05 m³ a ≤ 0,1 % con celdas de 2 m y de 1 m."""
        wanted = dd.frusta_volume(200.0, dd.PROFILE, None)
        self.assertAlmostEqual(wanted, 603879.05, delta=0.01)
        self.close(self.two.volume(None), wanted)
        self.close(self.one.volume(None), wanted)

    def test_each_crown_of_the_capacity_curve_gives_its_analytic_volume(self) -> None:
        """CE-031-01: con la coronación en cada ancla (1.009 a 1.045 m), el volumen es el de la forma cerrada y el de la integral exacta, a ≤ 0,1 %."""
        for crown in (1009.0, 1018.0, 1027.0, 1036.0, 1045.0):
            with self.subTest(crown=crown):
                closed = dd.frusta_volume(200.0, dd.PROFILE, crown)
                self.assertAlmostEqual(dd.analytic_volume(200.0, dd.PROFILE, crown), closed, delta=1e-6 * closed)
                self.close(self.two.volume(crown), closed)
                self.close(self.one.volume(crown), closed)

    def test_the_foot_is_measured_from_its_edge_not_from_the_centre_of_the_seed_cell(self) -> None:
        """Hallazgo 1 de la T01: con las semillas en los centros de las celdas de fuera, el pie se iba media celda hacia dentro y el volumen subía de más a 2 m; medida la envolvente desde el borde, la
        superficie es **celda a celda** la del oráculo (la escalera por nudos sobre la distancia del centro de cada celda al perímetro), no solo su volumen."""
        oracle, ground = dd.cell_sum_surface(dd.PROFILE, None)
        found = self.two.surface(None)
        inside = self.two.inside()
        self.assertTrue(inside.any())
        self.assertLess(float(np.abs(found - oracle).max()), 1e-9)
        self.assertTrue(np.array_equal(found[~inside], ground[~inside]))
        self.assertGreater(abs(self.two.envelope.shift_m), 0.0)
        self.assertAlmostEqual(self.two.envelope.shift_m, 0.5 * self.two.profile.general_tan * 2.0, places=12)

    def test_the_foot_berm_is_at_the_level_of_the_support(self) -> None:
        """RF-031-03 (plan 013 A8, berma primero): las celdas a menos de B = 5 m del pie (con celdas de 1 m, los centros a 0,5, 2,5 y 4,5 m) quedan **a la cota del apoyo**; la de 6,5 m sube por la cara."""
        found = self.one.surface(None)
        row = dd.FLAT_ROWS  # y = 120 m: en medio del lado oeste, a 100 m del borde: la fila de las caras limpias
        col_of = lambda x: int(x // 1.0)  # noqa: E731 - la columna del centro a x metros del oeste
        for depth in (0.5, 2.5, 4.5):
            self.assertEqual(found[row, col_of(dd.PERIMETER.x0 + depth)], dd.GROUND_M, depth)
        self.assertGreater(found[row, col_of(dd.PERIMETER.x0 + 6.5)], dd.GROUND_M)

    def test_no_cell_is_cut_and_the_support_outside_the_destination_is_unchanged(self) -> None:
        """RF-031-03: ``S ≥ z`` en toda celda, el corte frente al apoyo es < 1 m³ (0 por construcción) y fuera de ``M`` la superficie es el apoyo **bit a bit**."""
        for crown in (None, 1027.0):
            found = self.two.surface(crown)
            self.assertTrue(np.all(found >= self.two.support))
            fill, cut = surface_mod.fill_cut_m3(self.two.envelope, crown)
            self.assertLess(cut, 1.0)
            self.assertGreater(fill, 0.0)
            outside = ~self.two.inside()
            self.assertTrue(np.array_equal(found[outside], self.two.support[outside]))

    def test_the_slope_of_a_face_is_not_above_tan_alpha(self) -> None:
        """RF-031-03: la inclinación entre celdas vecinas (8 vecinas) no pasa de ``tan α`` con la métrica exacta (la función es 1-Lipschitz con esa pendiente)."""
        for crown in (None, 1027.0):
            found = self.two.surface(crown)
            for shift, run in (((0, 1), 2.0), ((1, 0), 2.0), ((1, 1), 2.0 * math.sqrt(2.0)), ((1, -1), 2.0 * math.sqrt(2.0))):
                a = found[: found.shape[0] - shift[0], max(0, -shift[1]): found.shape[1] - max(0, shift[1])]
                b = found[shift[0]:, max(0, shift[1]): found.shape[1] - max(0, -shift[1])]
                self.assertLessEqual(float(np.abs(a - b).max()) / run, TAN_FACE + 1e-9, (crown, shift))

    def test_the_berms_are_anchored_to_z0_plus_k_h(self) -> None:
        """Ninguna berma se mueve para cerrar un volumen. Con un terreno que **no** está en el ancla (1.002,2 m) las bermas siguen en 1.009, 1.018… m: la superficie es la del
        oráculo por nudos con ese terreno, celda a celda."""
        scene = Scene(ground_m=1002.2)
        oracle, _ = dd.cell_sum_surface(dd.PROFILE, None, ground_m=1002.2)
        found = scene.surface(None)
        self.assertLess(float(np.abs(found - oracle).max()), 1e-9)
        levels = (found[scene.inside()] - dd.PROFILE.anchor_m) / dd.PROFILE.h_m
        on_anchor = np.unique(np.round(found[scene.inside()][np.abs(levels - np.round(levels)) < 1e-12], 9))
        self.assertTrue({1009.0, 1018.0, 1027.0}.issubset(set(on_anchor.tolist())), on_anchor)


class SpillAndRestrictionsTest(unittest.TestCase):
    """RF-031-01 y 07 con la envolvente: el derrame desplaza el pie; la balsa y el intocable dentro del perímetro son semillas del pie y se quedan con 0 m³."""

    def test_the_spill_moves_the_foot_out_and_keeps_the_analytic_volume(self) -> None:
        """Con un derrame de 6 y de 12 m (alineados a la celda) el volumen es el de la integral exacta con derrame, a ≤ 0,1 %."""
        for spill in (6.0, 12.0):
            with self.subTest(spill=spill):
                scene = Scene(spill_m=spill)
                for crown in (None, 1027.0):
                    wanted = dd.analytic_volume(200.0, dd.PROFILE, crown, spill_m=spill)
                    self.assertLessEqual(abs(scene.volume(crown) / wanted - 1.0), TOLERANCE_CE, (spill, crown))

    def test_the_pond_and_the_untouchable_inside_the_perimeter_stay_at_zero(self) -> None:
        """CE-031-05 (la mitad de las restricciones): en las celdas de la balsa y de los dos intocables la superficie es el apoyo (0 m³) y a su alrededor la envolvente sube desde ellos; el volumen
        coincide con el de la suma celda a celda del oráculo a ≤ 0,5 % (en una esquina convexa de una zona el pie dista del centro de la semilla más que media celda: 0,3 m como mucho)."""
        scene = Scene(zones=dd.ZONES)
        found = scene.surface(None)
        for zone in dd.ZONES:
            mask = dd.rect_mask(zone.rect, scene.grid.nrows, scene.grid.ncols, scene.cell)
            self.assertTrue(np.array_equal(found[mask], scene.support[mask]), zone.code)
        wanted = dd.cell_sum_volume(dd.PROFILE, None, zones=dd.ZONES)
        self.assertLessEqual(abs(scene.volume(None) / wanted - 1.0), 5e-3)
        free, _ = dd.cell_sum_surface(dd.PROFILE, None)
        self.assertLess(scene.volume(None), dd.cell_sum_volume(dd.PROFILE, None))
        self.assertGreater(float((free - found).max()), 1.0)


class MetricTest(unittest.TestCase):
    """P-7: la métrica es un parámetro y cambia las cifras; el *chamfer* 5×5 se queda a ±1,4 % de distancia (RF-013-12) y por eso CE-031-01 se prueba con la exacta."""

    def test_chamfer_is_within_its_distance_error_of_the_exact_volume(self) -> None:
        exact, chamfer = Scene(metric="exact"), Scene(metric="chamfer5")
        wanted = dd.frusta_volume(200.0, dd.PROFILE, None)
        error = chamfer.volume(None) / wanted - 1.0
        self.assertLess(abs(error), 0.02)
        self.assertGreater(abs(error), TOLERANCE_CE, "el chamfer no es el de la exacta: cambia las cifras y se registra (P-7)")
        self.assertLessEqual(abs(exact.volume(None) / wanted - 1.0), TOLERANCE_CE)
        self.assertEqual(chamfer.envelope.metric, "chamfer5")

    def test_an_unknown_metric_is_a_programming_error(self) -> None:
        grid = make_grid()
        support = np.full(grid.shape, dd.GROUND_M)
        with self.assertRaises(ValueError):
            surface_mod.compute_envelope(cells_of(grid, support), support, make_profile(), "manhattan")


class SlopingSupportTest(unittest.TestCase):
    """Un apoyo con pendiente: la envolvente baja de las semillas; donde el terreno es más empinado que el talud general, la superficie es el apoyo y no se corta nada (RF-031-03)."""

    def test_a_steep_support_is_never_cut(self) -> None:
        grid = make_grid()
        x = (np.arange(grid.ncols) + 0.5) * grid.dx
        # 11,3° hasta x = 120 m y 42° desde allí (0,2 + 0,7): el segundo tramo es más empinado que el talud general (26,1°)
        support = np.broadcast_to(1000.0 + 0.2 * x[None, :] + 0.7 * np.maximum(x[None, :] - 120.0, 0.0), grid.shape).copy()
        scene = Scene(support=support, ground_m=1000.0)
        for crown in (None, 1100.0):
            found = scene.surface(crown)
            self.assertTrue(np.all(found >= support))
            fill, cut = surface_mod.fill_cut_m3(scene.envelope, crown)
            self.assertEqual(cut, 0.0)
            self.assertGreaterEqual(fill, 0.0)
        self.assertGreater(surface_mod.fill_cut_m3(scene.envelope, None)[0], 0.0, "en el tramo suave el cono de las semillas queda sobre el terreno")
        covered = scene.cells.fill & (scene.envelope.stairs < scene.cells.crop(support))
        self.assertTrue(covered.any(), "debe haber celdas donde la escalera queda bajo el terreno: ahí la superficie es el apoyo")
        below = scene.surface(None)[scene.cells.window][covered]
        self.assertTrue(np.array_equal(below, scene.cells.crop(support)[covered]))


class StepsAndInputsTest(unittest.TestCase):
    """Por pasos, sin tocar las entradas y determinista (principios 7 y 9; ADR-0005)."""

    def setUp(self) -> None:
        self.grid = make_grid()
        self.support = np.full(self.grid.shape, dd.GROUND_M)
        self.cells = cells_of(self.grid, self.support)
        self.profile = make_profile()

    def test_the_steps_end_with_the_envelope_and_can_be_closed_midway(self) -> None:
        steps = list(surface_mod.envelope_steps(self.cells, self.support, self.profile, "exact", budget_s=0.0))
        self.assertGreater(len(steps), 2)
        self.assertEqual({step.phase for step in steps}, {"envelope"})
        self.assertIsNotNone(steps[-1].result)
        self.assertTrue(all(step.result is None for step in steps[:-1]))
        generator = surface_mod.envelope_steps(self.cells, self.support, self.profile, "exact", budget_s=0.0)
        next(generator)
        generator.close()  # cerrar a mitad no deja nada ni lanza

    def test_the_inputs_are_not_modified_and_the_result_is_deterministic(self) -> None:
        before = digest(self.support)
        first = surface_mod.compute_envelope(self.cells, self.support, self.profile, "exact")
        second = surface_mod.compute_envelope(self.cells, self.support, self.profile, "exact")
        self.assertEqual(digest(self.support), before)
        self.assertEqual(digest(first.envelope), digest(second.envelope))
        self.assertEqual(digest(first.stairs), digest(second.stairs))
        self.assertEqual(digest(surface_mod.compose(first, self.support, 1027.0)), digest(surface_mod.compose(second, self.support, 1027.0)))
        self.assertEqual(digest(self.support), before)
        for array in (first.envelope, first.stairs):
            self.assertFalse(array.flags.writeable)
        self.assertIsNot(surface_mod.compose(first, self.support, None), self.support)

    def test_a_window_without_seeds_is_a_programming_error(self) -> None:
        """Sin semillas del pie (todo con dato es relleno) no hay envolvente: ``ValueError`` y no un ``inf`` en la superficie."""
        everything = domain.dump_cells(parts_of(dd.Rect(0.0, 0.0, 240.0, 240.0)), self.grid, spill_m=0.0, fill_allowed=np.ones(self.grid.shape, dtype=bool), data=np.ones(self.grid.shape, dtype=bool))
        self.assertFalse(everything.seeds.any())
        with self.assertRaises(ValueError):
            surface_mod.compute_envelope(everything, self.support, self.profile, "exact")

    def test_the_support_must_be_the_whole_grid(self) -> None:
        with self.assertRaises(ValueError):
            surface_mod.compute_envelope(self.cells, self.support[:-1], self.profile, "exact")


if __name__ == "__main__":
    unittest.main()
