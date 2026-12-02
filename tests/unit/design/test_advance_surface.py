# SPDX-License-Identifier: GPL-3.0-or-later
"""La superficie del frente de un avance (spec 022, T12; RF-022-11; CE-022-03; plan 022 A8, H-1, §2.1; S-1).

Contra los oráculos **independientes** de ``tests.support.plan_data`` (la escalera a mano por tramos, la profundidad, la
integración exacta de la capa horizontal): ninguno llama a ``bench_cut``. Todo sintético y con mallas pequeñas.

Cubre: la coordenada ``s`` por azimut (cero en la línea de arranque, positiva hacia el azimut, la rotación de la malla);
la escalera rígida (a ≤ 10⁻⁹ m del oráculo, con la cresta en ``u = 0``, las bermas a ``z₀ + n·h`` y ninguna pendiente
por encima de tan α); la cota de referencia; ``E = máx(final, mín(partida, escalera))`` celda a celda en una ladera
plana y en una capa horizontal, delante de ``d`` la partida, nunca por encima de la partida ni por debajo de la final y
``V(d)`` no decreciente; y que el módulo solo habla de arrays y números (``reserves`` lo llamará sin importar nada
más de ``design``).
"""

from __future__ import annotations

import ast
import math
import unittest

import numpy as np

from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR

surface = import_geoblender("design.advance_surface")

PROFILE = pdata.FRONT_PROFILE
H = PROFILE.h_m
TAN = math.tan(math.radians(PROFILE.face_deg))
B = PROFILE.berm_m
Z0 = PROFILE.anchor_m
TOL = 1e-9


def stair(u: np.ndarray, z_ref: float) -> np.ndarray:
    return surface.stair(u, H, TAN, B, Z0, z_ref)


def grid_centres(nx: int, ny: int, step: float, x0: float = 600000.0, y0: float = 4400000.0
                 ) -> tuple[np.ndarray, np.ndarray]:
    """Centros de celda absolutos (UTM, float64): ``yy`` crece con la fila."""
    xs = x0 + (np.arange(nx) + 0.5) * step
    ys = y0 + (np.arange(ny) + 0.5) * step
    return np.meshgrid(xs, ys)


def by_hand_excavation(ground: np.ndarray, floor: np.ndarray, d: float, s: np.ndarray, z_ref: float) -> np.ndarray:
    """``E`` celda a celda con la escalera a mano (un bucle de Python por celda)."""
    found = np.empty(ground.shape)
    for index in np.ndindex(found.shape):
        t = pdata.stair_by_hand(d - float(s[index]), PROFILE, z_ref)
        found[index] = max(float(floor[index]), min(float(ground[index]), t))
    return found


class CoordinateTest(unittest.TestCase):
    """``s``: 0 en la línea de arranque, positiva hacia el azimut de avance (desde el norte, sentido horario)."""

    def test_cardinal_azimuths(self) -> None:
        xx, yy = grid_centres(7, 5, 2.0)
        line = np.array([[600003.0, 4400002.0], [600003.0, 4400010.0]])
        north = surface.coordinate_azimuth(xx, yy, line, 0.0)
        east = surface.coordinate_azimuth(xx, yy, line, 90.0)
        south = surface.coordinate_azimuth(xx, yy, line, 180.0)
        west = surface.coordinate_azimuth(xx, yy, line, 270.0)
        np.testing.assert_allclose(north, yy - 4400002.0, atol=TOL, rtol=0)
        np.testing.assert_allclose(east, xx - 600003.0, atol=TOL, rtol=0)
        np.testing.assert_allclose(south, -(yy - 4400002.0), atol=TOL, rtol=0)
        np.testing.assert_allclose(west, -(xx - 600003.0), atol=TOL, rtol=0)

    def test_oblique_azimuth_against_the_formula_by_hand(self) -> None:
        xx, yy = grid_centres(9, 6, 3.0)
        x0, y0 = 600010.5, 4400007.25
        theta = math.radians(40.0)
        found = surface.coordinate_azimuth(xx, yy, np.array([x0, y0]), 40.0)
        for index in np.ndindex(xx.shape):
            by_hand = (float(xx[index]) - x0) * math.sin(theta) + (float(yy[index]) - y0) * math.cos(theta)
            self.assertAlmostEqual(float(found[index]), by_hand, delta=TOL)

    def test_zero_on_the_start_line_and_positive_ahead(self) -> None:
        # una línea de arranque perpendicular al azimut 40°: s = 0 en todos sus puntos
        theta = math.radians(40.0)
        origin = np.array([600100.0, 4400100.0])
        along = np.array([math.cos(theta), -math.sin(theta)])  # perpendicular a (sin θ, cos θ)
        line = np.array([origin - 50.0 * along, origin + 50.0 * along])
        on_line = origin + np.linspace(-50.0, 50.0, 11)[:, None] * along
        s_on = surface.coordinate_azimuth(on_line[:, 0], on_line[:, 1], line, 40.0)
        np.testing.assert_allclose(s_on, 0.0, atol=TOL)
        ahead = origin + 25.0 * np.array([math.sin(theta), math.cos(theta)])
        self.assertAlmostEqual(float(surface.coordinate_azimuth(ahead[0], ahead[1], line, 40.0)), 25.0, delta=TOL)
        behind = origin - 7.0 * np.array([math.sin(theta), math.cos(theta)])
        self.assertAlmostEqual(float(surface.coordinate_azimuth(behind[0], behind[1], line, 40.0)), -7.0, delta=TOL)

    def test_a_point_or_a_line_the_first_vertex_is_the_reference(self) -> None:
        xx, yy = grid_centres(4, 4, 5.0)
        as_point = surface.coordinate_azimuth(xx, yy, np.array([600004.0, 4400003.0]), 25.0)
        as_line = surface.coordinate_azimuth(xx, yy, [(600004.0, 4400003.0), (600090.0, 4400050.0)], 25.0)
        np.testing.assert_array_equal(as_point, as_line)

    def test_rotating_the_grid_gives_the_same_coordinate(self) -> None:
        # un frente a 40° es el de 0° con la malla girada 40° en sentido horario alrededor del arranque
        theta = math.radians(40.0)
        xx, yy = grid_centres(30, 20, 2.0, x0=-30.0, y0=-20.0)  # locales
        rx = xx * math.cos(theta) + yy * math.sin(theta)
        ry = -xx * math.sin(theta) + yy * math.cos(theta)
        straight = surface.coordinate_azimuth(xx, yy, np.array([0.0, 0.0]), 0.0)
        turned = surface.coordinate_azimuth(rx, ry, np.array([0.0, 0.0]), 40.0)
        np.testing.assert_allclose(turned, straight, atol=TOL, rtol=0)

    def test_absolute_coordinates_keep_their_precision(self) -> None:
        # con nortes de 4,4 Mm el float32 redondea a 0,5 m: aquí se resta en float64 antes de proyectar
        xx = np.array([[600000.123456789]])
        yy = np.array([[4400000.456789012]])
        found = surface.coordinate_azimuth(xx, yy, np.array([600000.0, 4400000.0]), 0.0)
        self.assertEqual(found.dtype, np.float64)
        self.assertAlmostEqual(float(found[0, 0]), 0.456789012, delta=1e-7)

    def test_inputs_are_not_modified_and_the_result_is_new(self) -> None:
        xx, yy = grid_centres(5, 5, 1.0)
        line = np.array([[600001.0, 4400001.0], [600003.0, 4400003.0]])
        for array in (xx, yy, line):
            array.setflags(write=False)
        found = surface.coordinate_azimuth(xx, yy, line, 33.0)
        self.assertFalse(np.shares_memory(found, xx))
        self.assertFalse(np.shares_memory(found, yy))
        self.assertTrue(found.flags.writeable)

    def test_rejects_bad_data(self) -> None:
        xx, yy = grid_centres(3, 3, 1.0)
        line = np.array([600000.0, 4400000.0])
        with self.assertRaises(ValueError):
            surface.coordinate_azimuth(xx, yy[:2], line, 0.0)
        for bad in (math.nan, math.inf):
            with self.assertRaises(ValueError):
                surface.coordinate_azimuth(xx, yy, line, bad)
        with self.assertRaises(ValueError):
            surface.coordinate_azimuth(xx, yy, np.array([math.nan, 1.0]), 0.0)
        with self.assertRaises(ValueError):
            surface.coordinate_azimuth(xx, yy, np.zeros((0, 2)), 0.0)
        with self.assertRaises(ValueError):
            surface.coordinate_azimuth(xx, yy, np.zeros((3,)), 0.0)


class ReferenceLevelTest(unittest.TestCase):
    """La cota de referencia: el ancla ``z₀ + n·h`` inmediatamente por encima (o igual) del máximo de la partida."""

    def test_against_the_hand_formula(self) -> None:
        for ground in (1040.0, 1040.0001, 1046.5, 1048.9, 1049.0, 1100.0, 1150.5, 1031.0, 1039.9):
            with self.subTest(ground=ground):
                found = surface.reference_level(Z0, H, ground)
                self.assertEqual(found, pdata.reference_level_by_hand(PROFILE, ground))
                self.assertGreaterEqual(found, ground)
                self.assertLess(found - ground, H)
                self.assertAlmostEqual((found - Z0) / H, round((found - Z0) / H), delta=1e-12)

    def test_an_anchor_level_is_its_own_reference(self) -> None:
        self.assertEqual(surface.reference_level(Z0, H, Z0 + 3 * H), Z0 + 3 * H)

    def test_rejects_bad_data(self) -> None:
        for args in ((Z0, 0.0, 1100.0), (Z0, -1.0, 1100.0), (Z0, H, math.nan), (math.nan, H, 1100.0),
                     (Z0, math.inf, 1100.0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                surface.reference_level(*args)


class StairTest(unittest.TestCase):
    """La escalera rígida: ``bench_cut`` del plano de talud general ``z_ref − máx(u + B, 0)·h/a`` (A8, H-1)."""

    Z_REF = Z0 + 12 * H  # 1112

    def test_against_the_hand_oracle(self) -> None:
        u = np.concatenate([np.linspace(-30.0, 0.0, 31), np.linspace(0.0, 90.0, 901), [5.9115, 2.4, 9.0, 100.0]])
        found = stair(u, self.Z_REF)
        for value, z in zip(u, found):
            self.assertAlmostEqual(float(z), pdata.stair_by_hand(float(value), PROFILE, self.Z_REF), delta=TOL,
                                   msg=f"u = {value}")

    def test_crest_at_zero_and_flat_in_front(self) -> None:
        # delante de la cresta (u ≤ 0) la escalera es la cota de referencia; en u = 0 empieza la cara
        found = stair(np.array([-1e5, -50.0, -B, -1.0, 0.0]), self.Z_REF)
        np.testing.assert_allclose(found, self.Z_REF, atol=TOL, rtol=0)
        self.assertAlmostEqual(float(stair(np.array([PROFILE.foot_m]), self.Z_REF)[0]), self.Z_REF - H, delta=TOL)
        self.assertAlmostEqual(float(stair(np.array([1.0]), self.Z_REF)[0]), self.Z_REF - TAN, delta=TOL)

    def test_the_berms_are_at_anchor_levels(self) -> None:
        # el centro de cada berma (u = j·a + foot + B/2) está a z₀ + n·h y la cara termina en la berma
        for j in range(8):
            u = j * PROFILE.run_m + PROFILE.foot_m + B / 2.0
            z = float(stair(np.array([u]), self.Z_REF)[0])
            self.assertAlmostEqual(z, self.Z_REF - (j + 1) * H, delta=TOL)
            self.assertAlmostEqual((z - Z0) / H, round((z - Z0) / H), delta=1e-9 / H)
            # y toda la berma es plana
            edge = float(stair(np.array([j * PROFILE.run_m + PROFILE.foot_m + 0.01]), self.Z_REF)[0])
            self.assertAlmostEqual(edge, z, delta=TOL)

    def test_no_slope_above_tan_face_and_never_rising(self) -> None:
        step = 0.01
        u = np.arange(-20.0, 120.0, step)
        found = stair(u, self.Z_REF)
        slope = np.diff(found) / step
        self.assertLessEqual(float(np.max(-slope)), TAN + 1e-9)
        self.assertLessEqual(float(np.max(slope)), 1e-12, "la escalera no sube nunca al crecer u")

    def test_a_different_anchor_level_moves_the_whole_stair(self) -> None:
        up = stair(np.array([0.0, 5.0, 20.0]), self.Z_REF + H)
        down = stair(np.array([0.0, 5.0, 20.0]), self.Z_REF)
        np.testing.assert_allclose(up - down, H, atol=TOL, rtol=0)

    def test_a_reference_off_the_anchor_levels_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            stair(np.array([0.0]), self.Z_REF + 0.5)

    def test_nan_stays_nan_and_the_input_is_not_modified(self) -> None:
        u = np.array([1.0, math.nan, 30.0])
        u.setflags(write=False)
        found = stair(u, self.Z_REF)
        self.assertTrue(math.isnan(found[1]))
        self.assertFalse(np.isnan(found[[0, 2]]).any())
        self.assertFalse(np.shares_memory(found, u))
        self.assertEqual(found.dtype, np.float64)

    def test_rejects_bad_profiles(self) -> None:
        u = np.array([1.0])
        for args in ((0.0, TAN, B, Z0, self.Z_REF), (H, 0.0, B, Z0, self.Z_REF), (H, TAN, -1.0, Z0, self.Z_REF),
                     (H, TAN, B, math.nan, self.Z_REF), (H, TAN, B, Z0, math.nan)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                surface.stair(u, *args)


class ExcavationTest(unittest.TestCase):
    """``E = máx(final, mín(partida, escalera))``; ``NaN`` donde falta un dato."""

    def test_formula_and_bounds(self) -> None:
        start = np.array([100.0, 100.0, 100.0, 100.0, 100.0])
        final = np.array([80.0, 80.0, 80.0, 80.0, 80.0])
        tread = np.array([120.0, 100.0, 90.0, 80.0, 60.0])
        found = surface.excavation(start, final, tread)
        np.testing.assert_array_equal(found, [100.0, 100.0, 90.0, 80.0, 80.0])

    def test_nan_in_any_input_is_no_data_and_is_documented(self) -> None:
        start = np.array([100.0, math.nan, 100.0, 100.0])
        final = np.array([80.0, 80.0, math.nan, 80.0])
        tread = np.array([90.0, 90.0, 90.0, math.nan])
        found = surface.excavation(start, final, tread)
        self.assertEqual(found[0], 90.0)
        self.assertTrue(np.isnan(found[1:]).all())

    def test_inputs_are_not_modified_and_the_result_is_new(self) -> None:
        start = np.full((3, 3), 100.0)
        final = np.full((3, 3), 80.0)
        tread = np.full((3, 3), 90.0)
        for array in (start, final, tread):
            array.setflags(write=False)
        found = surface.excavation(start, final, tread)
        for array in (start, final, tread):
            self.assertFalse(np.shares_memory(found, array))
        self.assertEqual(found.dtype, np.float64)
        self.assertTrue(found.flags.writeable)

    def test_shape_mismatch_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            surface.excavation(np.zeros((3, 3)), np.zeros((3, 4)), np.zeros((3, 3)))


class SlopeFace:
    """Una ladera plana (CE-022-03, RF-022-11): terreno ``z = z₁ − 0,08·(x − x₀) + 0,03·(y − y₀)`` y final a 1.070 m."""

    def __init__(self, nx: int = 60, ny: int = 40, step: float = 2.0) -> None:
        self.xx, self.yy = grid_centres(nx, ny, step)
        self.x0, self.y0 = float(self.xx[0, 0] - step / 2.0), float(self.yy[0, 0] - step / 2.0)
        self.ground = 1140.0 - 0.08 * (self.xx - self.x0) + 0.03 * (self.yy - self.y0)
        self.floor = np.full(self.ground.shape, 1070.0)
        self.z_ref = surface.reference_level(Z0, H, float(self.ground.max()))
        self.line = np.array([self.x0, self.y0])


class ExcavationAgainstTheHandTest(unittest.TestCase):
    """RF-022-11: ``E`` celda a celda contra el oráculo independiente, a ≤ 10⁻⁹ m, en una ladera plana."""

    def excavate(self, slope: SlopeFace, azimuth: float, d: float) -> tuple[np.ndarray, np.ndarray]:
        s = surface.coordinate_azimuth(slope.xx, slope.yy, slope.line, azimuth)
        tread = stair(d - s, slope.z_ref)
        return surface.excavation(slope.ground, slope.floor, tread), s

    def test_flat_slope_cell_by_cell(self) -> None:
        slope = SlopeFace()
        for azimuth in (90.0, 0.0, 40.0):
            for d in (-5.0, 12.0, 47.3, 90.0, 200.0):
                with self.subTest(azimuth=azimuth, d=d):
                    found, s = self.excavate(slope, azimuth, d)
                    expected = by_hand_excavation(slope.ground, slope.floor, d, s, slope.z_ref)
                    np.testing.assert_allclose(found, expected, atol=TOL, rtol=0)

    def test_in_front_of_d_the_start_is_kept(self) -> None:
        slope = SlopeFace()
        found, s = self.excavate(slope, 90.0, 47.3)
        ahead = s > 47.3
        self.assertTrue(ahead.any() and (~ahead).any())
        np.testing.assert_array_equal(found[ahead], slope.ground[ahead])
        # y alguna celda de atrás sí se ha excavado
        self.assertTrue((found[~ahead] < slope.ground[~ahead]).any())

    def test_never_above_the_start_nor_below_the_final(self) -> None:
        slope = SlopeFace()
        rng = np.random.default_rng(22)
        slope.ground = slope.ground + rng.normal(0.0, 2.0, slope.ground.shape)
        slope.floor = np.minimum(slope.floor - rng.uniform(0.0, 5.0, slope.floor.shape), slope.ground)
        slope.z_ref = surface.reference_level(Z0, H, float(slope.ground.max()))
        for azimuth in (0.0, 90.0, 217.0):
            for d in (0.0, 20.0, 60.0, 150.0):
                found, _ = self.excavate(slope, azimuth, d)
                self.assertTrue(bool(np.all(found <= slope.ground)))
                self.assertTrue(bool(np.all(found >= slope.floor)))

    def test_the_berms_are_at_anchor_levels_in_the_excavation(self) -> None:
        # donde el terreno es mucho más alto que la escalera y la final más baja, E es la escalera: las bermas planas
        # (celdas cuyo vecino de al lado tiene la misma cota) están a z₀ + n·h
        slope = SlopeFace(nx=120, ny=4, step=0.5)
        slope.ground = np.full(slope.ground.shape, slope.z_ref + 5.0)
        slope.floor = np.full(slope.ground.shape, Z0 - 6 * H)
        found, _ = self.excavate(slope, 90.0, 70.0)
        row = found[1]
        flat = np.abs(np.diff(row)) < 1e-12
        levels = (row[:-1][flat] - Z0) / H
        shelf = levels[row[:-1][flat] < slope.z_ref - 1e-6]
        self.assertGreater(len(shelf), 20)
        np.testing.assert_allclose(shelf, np.round(shelf), atol=1e-9 / H, rtol=0)

    def test_slopes_of_the_excavation_never_pass_tan_face(self) -> None:
        # el terreno es llano: la inclinación de E entre celdas vecinas del eje del azimut es la de la escalera
        slope = SlopeFace(nx=240, ny=4, step=0.25)
        slope.ground = np.full(slope.ground.shape, slope.z_ref + 3.0)
        slope.floor = np.full(slope.ground.shape, Z0 - 8 * H)
        found, _ = self.excavate(slope, 90.0, 40.0)
        gradient = np.abs(np.diff(found[1])) / 0.25
        self.assertLessEqual(float(gradient.max()), TAN + 1e-9)

    def test_volume_never_decreases_with_d(self) -> None:
        for rugged in (False, True):
            slope = SlopeFace()
            if rugged:
                rng = np.random.default_rng(5)
                slope.ground = slope.ground + rng.normal(0.0, 3.0, slope.ground.shape)
                slope.z_ref = surface.reference_level(Z0, H, float(slope.ground.max()))
            for azimuth in (90.0, 0.0, 140.0):
                s = surface.coordinate_azimuth(slope.xx, slope.yy, slope.line, azimuth)
                previous = -1.0
                for d in np.arange(-10.0, 260.0, 3.7):
                    e = surface.excavation(slope.ground, slope.floor, stair(d - s, slope.z_ref))
                    volume = float(np.sum(slope.ground - e)) * 4.0
                    self.assertGreaterEqual(volume, previous - 1e-9, msg=f"d = {d}")
                    previous = volume
                self.assertGreater(previous, 0.0)


class HorizontalLayerTest(unittest.TestCase):
    """CE-022-03: la capa horizontal reproduce la integración exacta (celda a celda y en volumen, < 0,2 %)."""

    GROUND, FLOOR = 1100.0, 1050.0

    def setUp(self) -> None:
        self.step = 0.5
        self.xx, self.yy = grid_centres(200, 6, self.step)  # 100 m a lo largo de x
        self.x0 = float(self.xx[0, 0] - self.step / 2.0)
        self.y0 = float(self.yy[0, 0] - self.step / 2.0)
        self.line = np.array([self.x0, self.y0])
        self.ground = np.full(self.xx.shape, self.GROUND)
        self.floor = np.full(self.xx.shape, self.FLOOR)
        self.z_ref = surface.reference_level(Z0, H, self.GROUND)

    def test_depth_cell_by_cell_and_volume_per_width(self) -> None:
        s = surface.coordinate_azimuth(self.xx, self.yy, self.line, 90.0)
        for d in (30.0, 60.0, 85.0, 99.9):
            with self.subTest(d=d):
                e = surface.excavation(self.ground, self.floor, stair(d - s, self.z_ref))
                for column in range(0, 200, 7):
                    depth = pdata.depth_by_hand(d - float(s[0, column]), PROFILE, self.z_ref, self.GROUND, self.FLOOR)
                    self.assertAlmostEqual(self.GROUND - float(e[0, column]), depth, delta=TOL)
                per_width = float(np.sum(self.ground[0] - e[0])) * self.step
                exact = pdata.flat_volume_per_width_by_hand(PROFILE, self.z_ref, self.GROUND, self.FLOOR,
                                                            d - 100.0, d - 0.0)
                self.assertGreater(exact, 0.0)
                self.assertLess(abs(per_width - exact) / exact, 0.002)


class ObliqueInvarianceTest(unittest.TestCase):
    """Un frente a 40° da el mismo volumen que a 0° girando la malla (dominio ancho)."""

    def test_same_volume_rotating_the_grid(self) -> None:
        theta = math.radians(40.0)
        ground_level, floor_level = 1100.0, 1030.0
        z_ref = surface.reference_level(Z0, H, ground_level)
        xx, yy = grid_centres(160, 160, 1.0, x0=-80.0, y0=-80.0)  # locales alrededor del arranque
        rx = xx * math.cos(theta) + yy * math.sin(theta)
        ry = -xx * math.sin(theta) + yy * math.cos(theta)
        ground = np.full(xx.shape, ground_level)
        floor = np.full(xx.shape, floor_level)
        origin = np.array([0.0, 0.0])
        for d in (10.0, 33.3, 70.0):
            s0 = surface.coordinate_azimuth(xx, yy, origin, 0.0)
            s40 = surface.coordinate_azimuth(rx, ry, origin, 40.0)
            e0 = surface.excavation(ground, floor, stair(d - s0, z_ref))
            e40 = surface.excavation(ground, floor, stair(d - s40, z_ref))
            v0 = float(np.sum(ground - e0))
            v40 = float(np.sum(ground - e40))
            self.assertGreater(v0, 0.0)
            self.assertAlmostEqual(v40, v0, delta=1e-6 * v0)
            np.testing.assert_allclose(e40, e0, atol=TOL, rtol=0)


class DaylightTest(unittest.TestCase):
    """T58, RF-022-14: ``stair_daylight`` es la ``u`` a la que la escalera sale del terreno (el borde de un área avanzada), contra la escalera a mano de ``plan_data`` por bisección."""

    Z_REF = pdata.reference_level_by_hand(PROFILE, 1100.0)

    def by_hand(self, ground: float) -> float:
        """El mayor ``u`` con la escalera a mano ``≥ ground`` (por bisección sobre ``stair_by_hand``: sin el código que se prueba)."""
        low, high = 0.0, 400.0
        for _ in range(100):
            middle = 0.5 * (low + high)
            if pdata.stair_by_hand(middle, PROFILE, self.Z_REF) >= ground:
                low = middle
            else:
                high = middle
        return 0.5 * (low + high)

    def daylight(self, ground: np.ndarray) -> np.ndarray:
        return surface.stair_daylight(ground, H, TAN, B, self.Z_REF)

    def test_it_matches_the_stair_by_hand_on_the_faces_and_the_berms(self) -> None:
        """A ≤ 10⁻⁹ m de la bisección sobre la escalera a mano, para terrenos entre la cota de referencia y 60 m por debajo (caras y bermas: ``ground`` en una cota de berma da el final de la berma)."""
        levels = np.concatenate([np.linspace(self.Z_REF, self.Z_REF - 60.0, 49), self.Z_REF - H * np.arange(0, 5)])  # incluye las cotas de berma
        found = self.daylight(levels)
        for ground, value in zip(levels, found, strict=True):
            self.assertAlmostEqual(float(value), self.by_hand(float(ground)), delta=1e-9, msg=f"terreno a {ground!r}")

    def test_the_stair_leaves_the_ground_exactly_there(self) -> None:
        """La escalera vale la cota del terreno en ``u`` (o más: una berma) y baja de ella justo después: ``stair(u) ≥ terreno > stair(u + ε)``; con el terreno a la cota de referencia o por encima, ``u = 0``."""
        for ground in (1100.5, 1096.0, 1090.7, 1082.4, Z0 + 9.0 * 8):
            u = float(self.daylight(np.array([ground]))[0])
            self.assertGreaterEqual(float(stair(np.array([u]), self.Z_REF)[0]), ground - 1e-9)
            self.assertLess(float(stair(np.array([u + 1e-6]), self.Z_REF)[0]), ground)
        self.assertEqual(self.daylight(np.array([self.Z_REF, self.Z_REF + 3.0])).tolist(), [0.0, 0.0])

    def test_a_flat_ground_10_m_under_the_reference_is_10_over_tan_alpha_back(self) -> None:
        """Con el terreno 8 m por debajo de la cota de referencia (en la primera cara de 9 m), la escalera lo corta a 8 / tan 75° = 2,144 m de la cresta."""
        self.assertAlmostEqual(float(self.daylight(np.array([self.Z_REF - 8.0]))[0]), 8.0 / TAN, delta=1e-12)

    def test_nan_stays_nan_and_the_shape_is_kept(self) -> None:
        ground = np.array([[1100.0, np.nan], [1095.0, 1090.0]])
        found = self.daylight(ground)
        self.assertEqual(found.shape, ground.shape)
        self.assertTrue(np.isnan(found[0, 1]) and np.isfinite(found.ravel()[[0, 2, 3]]).all())

    def test_a_bad_profile_is_rejected(self) -> None:
        for args in ((0.0, TAN, B), (H, 0.0, B), (H, TAN, -1.0), (H, float("nan"), B)):
            with self.assertRaises(ValueError):
                surface.stair_daylight(np.array([1100.0]), *args, self.Z_REF)


class InterfaceTest(unittest.TestCase):
    """``reserves`` llama a este módulo sin importar nada más de ``design``: solo arrays y números."""

    def test_public_functions_and_all(self) -> None:
        self.assertEqual(sorted(surface.__all__),
                         ["Composition", "Layer", "MdtNote", "compose_mdt", "compose_mdt_steps", "coordinate_azimuth", "excavation", "reference_level", "restore", "restored_cells", "stair", "stair_daylight"])
        for name in surface.__all__:
            self.assertTrue(callable(getattr(surface, name)))

    def test_imports_nothing_of_the_project_but_benching(self) -> None:
        tree = ast.parse((EXTENSION_DIR / "design" / "advance_surface.py").read_text(encoding="utf-8"))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported.append(("." * node.level) + (node.module or "") + ":" + ",".join(a.name for a in node.names))
            elif isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
        for text in imported:
            self.assertNotIn("reserves", text)
            self.assertNotIn("BenchProfile", text)
            self.assertNotIn("bpy", text)
        local = [text for text in imported if text.startswith(".")]
        self.assertEqual(local, [".benching:bench_cut"])


if __name__ == "__main__":
    unittest.main()
