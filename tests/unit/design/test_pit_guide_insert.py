# SPDX-License-Identifier: GPL-3.0-or-later
"""La inserción de la rampa por guía (spec 032, T09 y T10; HU-032-2; RF-032-09, RF-032-10, RF-032-11; CE-032-05; plan 032 §5.4 A6 y A7).

**Sobre bandas dadas**: la banda de las pruebas de «ampliar» es la del eje asentado **a mano** (``tests/support/pit_guide_hand.py``:
``seat`` y ``axis_pieces``) sobre una pared recta de dos bancos (10 m, 60°, berma de 5 m; fondo a 400 m, berma a 410 m, terreno a 420 m),
con la rasante al 10 % de 405 a 413 m: cruza la cota de la berma de 410 m a 50 m de eje y el asiento salta la berma. Sus celdas son las de
centro dentro de las piezas, con la cota de la pieza (la menor donde se solapan). Comparaciones con el oráculo:

- **Celda a celda, exacta** (≤ 10⁻⁹ m, sin el anillo): la superficie del motor es ``mín(S, máx(C, D))`` con ``C`` el **mínimo de los
  escalones de la 013** (``hand.stair``) que arrancan en cada celda de la banda a su cota y ``D`` la cara de ``α`` que baja desde cada una,
  por fuerza bruta sobre todas las celdas de la banda.
- **Con la inserción continua del oráculo** dentro de un banco (``hand.inserted`` sobre la pared de un banco, el caso del rellano de
  CE-032-03): sin el anillo, la cara del motor arranca en el centro de la celda de la banda más próxima y el desmonte de más se queda corto
  1,4 a 3,3 %; **con el anillo** (el borde de las piezas con su cota, ``rings``), a ≤ 0,1 %.
- **«Dentro»** (CE-032-05): la rampa de 400 a 408 m en la pared de un banco, sobre material que se deja: nada baja, el volumen que se deja
  es el de a mano (``hand.ce05_volumes_m3``) a ≤ 0,1 % y la superficie es el espejo exacto de «ampliar»; nada sube del terreno de partida.

La comparación de CE-032-01 sobre la corta de seis bancos está en ``tests/referencia/des/test_ref_pit_guide.py``.
"""

from __future__ import annotations

import math
import unittest
from fractions import Fraction

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.pit_guide_cells import band_levels, components, eroded, neighbour_tangents, steepest
from tests.support.package import import_geoblender

insert = import_geoblender("design.pit_guide_insert")
benching = import_geoblender("design.benching")
grid_mod = import_geoblender("gis.grid")

H, TAN, B, ANCHOR = hand.HEIGHT_M, hand.TAN_FACE, hand.BERM_M, hand.FLOOR_Z_M
WALL = hand.StraightWall(benches=2)
GRADE = hand.Grade(Fraction(405), Fraction(413), hand.GRADIENT)
GUIDE = ((0.0, 8.0), (100.0, 8.0))
TOL = 1e-9


def wall_seat() -> hand.Seat:
    """El eje asentado a mano en la pared de dos bancos (guía hacia el este, roca al norte), «ampliar», margen 0,5 m, W = 8 m."""
    return hand.seat(GUIDE, WALL.surface, GRADE, deviation_m=15.0, rock="left")


def make_grid(dx: float, west: float = -30.0, north: float = 50.0, width: float = 170.0, height: float = 80.0) -> object:
    return grid_mod.Grid(west, north, dx, dx, int(round(width / dx)), int(round(height / dx)))


def points_of(grid: object) -> np.ndarray:
    xx, yy = grid.centers()
    return np.stack([xx, yy], axis=-1)


def rings_of(pieces: list) -> list[np.ndarray]:
    """El borde de cada pieza de a mano con su cota (``(k, 3)``): el de ``BandCells.rings`` para las bandas dadas."""
    return [np.column_stack([piece.ring, piece.level(piece.ring)]) for piece in pieces]


def run(surface: np.ndarray, grid: object, levels: np.ndarray, **kwargs: object) -> object:
    options = {"mode": "widen", "height_m": H, "tan_face": TAN, "berm_m": B, "anchor_m": ANCHOR}
    options.update(kwargs)
    return insert.insert(surface, grid, levels, rows=slice(0, grid.nrows), cols=slice(0, grid.ncols), **options)


def brute_force(surface: np.ndarray, points: np.ndarray, levels: np.ndarray) -> np.ndarray:
    """``mín(S, máx(C, D))`` fuera de la banda y la cota en ella, con ``C`` el menor de los escalones de corte (``hand.stair``) que arrancan
    en cada celda de la banda a su cota (``z_k`` la berma de debajo: la cara sube desde la celda) y ``D`` el mayor ``z − tan α·d``."""
    band = np.isfinite(levels)
    seeds, zs = points[band], levels[band]
    below = ANCHOR + np.floor((zs - ANCHOR) / H) * H
    flat = points.reshape(-1, 2)
    stairs = np.full(len(flat), np.inf)
    faces = np.full(len(flat), -np.inf)
    for start in range(0, len(seeds), 64):
        q, z, k = seeds[start:start + 64], zs[start:start + 64], below[start:start + 64]
        d = np.hypot(flat[:, None, 0] - q[None, :, 0], flat[:, None, 1] - q[None, :, 1])
        steps = hand.stair(d + (z - k)[None, :] / TAN, z0=0.0, benches=1000) + k[None, :]
        stairs = np.minimum(stairs, steps.min(axis=1))
        faces = np.maximum(faces, (z[None, :] - TAN * d).max(axis=1))
    outside = np.minimum(surface.reshape(-1), np.maximum(stairs, faces)).reshape(surface.shape)
    return np.where(band, levels, outside)


class SeedTest(unittest.TestCase):
    """N-2: la siembra es el inverso del escalón en corte."""

    def test_the_stair_of_the_seed_is_the_grade(self) -> None:
        """RF-032-09, N-2: ``bench_cut(E) = z`` en toda cota de rasante (también en las de las bermas y entre ellas), mientras que sembrar
        ``z`` dejaría en el borde de la banda un escalón de hasta ``h·B·tan α/(h + B·tan α)`` (4,64 m con el perfil de las pruebas)."""
        z = np.linspace(395.0, 437.0, 4201)
        seeds = insert.seed_levels(z, height_m=H, tan_face=TAN, berm_m=B, anchor_m=ANCHOR)
        back = benching.bench_cut(seeds, H, TAN, B, ANCHOR)
        self.assertLess(float(np.max(np.abs(back - z))), 1e-9)
        step = benching.bench_cut(z, H, TAN, B, ANCHOR) - z
        self.assertAlmostEqual(float(step.max()), H * B * TAN / (H + B * TAN), delta=0.01)

    def test_a_grade_on_a_berm_level_is_of_that_berm(self) -> None:
        """RF-032-10, N-2: una rasante a la cota de una berma (o a menos de 10⁻⁹ m por debajo, por redondeo) siembra esa cota: la cara de
        encima arranca en el borde de la banda; y entre dos bermas, ``z_k + (z − z_k)·h/(a·tan α)``."""
        found = insert.seed_levels(np.array([410.0, 410.0 - 1e-10, 420.0, 415.0, np.nan]), height_m=H, tan_face=TAN, berm_m=B,
                                   anchor_m=ANCHOR)
        self.assertEqual(found[0], 410.0)
        self.assertAlmostEqual(float(found[1]), 410.0, delta=1e-9)
        self.assertEqual(found[2], 420.0)
        self.assertAlmostEqual(float(found[3]), 410.0 + 5.0 * H / (H + B * TAN), delta=1e-12)
        self.assertTrue(math.isnan(found[4]))

    def test_the_inside_seed_is_the_inverse_of_the_fill_stair(self) -> None:
        """RF-032-11: en «dentro», ``bench_fill(E) = z`` en toda cota de rasante, con ``E = z_k − (z_k − z)·h/(a·tan α)`` (``z_k`` la berma
        de encima) y ``E = z`` a la cota de una berma (o a menos de 10⁻⁹ m por encima): desde el borde de la banda la cara baja con α."""
        z = np.linspace(395.0, 437.0, 4201)
        seeds = insert.seed_levels(z, height_m=H, tan_face=TAN, berm_m=B, anchor_m=ANCHOR, mode="inside")
        self.assertLess(float(np.max(np.abs(benching.bench_fill(seeds, H, TAN, B, ANCHOR) - z))), 1e-9)
        found = insert.seed_levels(np.array([410.0, 410.0 + 1e-10, 405.0]), height_m=H, tan_face=TAN, berm_m=B, anchor_m=ANCHOR,
                                   mode="inside")
        self.assertEqual(found[0], 410.0)
        self.assertAlmostEqual(float(found[1]), 410.0, delta=1e-9)
        self.assertAlmostEqual(float(found[2]), 410.0 - 5.0 * H / (H + B * TAN), delta=1e-12)
        with self.assertRaises(ValueError):
            insert.seed_levels(z, height_m=H, tan_face=TAN, berm_m=B, anchor_m=ANCHOR, mode="sideways")

    def test_reach(self) -> None:
        """RF-032-09: el alcance es ``(S_máx − E_mín)·a/h`` y 0 si la superficie no pasa de la semilla."""
        self.assertAlmostEqual(insert.reach_m(420.0, 405.0, height_m=H, tan_face=TAN, berm_m=B), 15.0 * hand.RUN_M / H, delta=1e-12)
        self.assertEqual(insert.reach_m(400.0, 405.0, height_m=H, tan_face=TAN, berm_m=B), 0.0)


class WidenAcrossABermTest(unittest.TestCase):
    """La banda dada que cruza la berma de 410 m en la pared de dos bancos, en celdas de 1 m (la fuerza bruta) y de 0,5 m."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.seat = wall_seat()
        cls.pieces = hand.axis_pieces(cls.seat.axis, cls.seat.z)
        cls.cases = {}
        for dx in (1.0, 0.5):
            grid = make_grid(dx)
            points = points_of(grid)
            surface = WALL.surface(points)
            levels = band_levels(cls.pieces, points)
            cls.cases[dx] = (grid, points, surface, levels, run(surface, grid, levels))

    def test_the_band_crosses_the_berm(self) -> None:
        """RF-032-10: la banda dada sube de 405 a 413 m (cruza la cota de la berma de 410 m) y el asiento salta la berma."""
        self.assertEqual((float(self.seat.z[0]), float(self.seat.z[-1])), (405.0, 413.0))
        crossing = int(np.nonzero(self.seat.z >= 410.0)[0][0])
        self.assertGreater(float(self.seat.axis[crossing, 1] - self.seat.axis[crossing - 1, 1]), B)

    def test_equals_the_stairs_from_each_band_cell(self) -> None:
        """RF-032-09, RF-032-10: en celdas de 1 m, la superficie del motor es, celda a celda y a ≤ 10⁻⁹ m, la del oráculo por fuerza bruta:
        el menor de los escalones de corte que arrancan en cada celda de la banda a su cota, sin bajar de la cara de α desde la banda ni
        subir de la superficie; y la banda, a su rasante."""
        grid, points, surface, levels, found = self.cases[1.0]
        expected = brute_force(surface, points, levels)
        self.assertLess(float(np.max(np.abs(found.surface - expected))), TOL)
        self.assertGreater(int(np.count_nonzero(found.surface < surface - 1.0)), 1000)

    def test_band_at_its_grade_and_nothing_filled_outside(self) -> None:
        """RF-032-09: las celdas de la banda quedan a su rasante y fuera de ella nada sube (``S' ≤ S``); las de desmonte de más son las que
        bajan fuera de la banda y las de terraplén, las de la banda por encima de ``S``."""
        grid, _points, surface, levels, found = self.cases[0.5]
        band = np.isfinite(levels)
        rows, cols = found.rows, found.cols
        self.assertTrue(np.array_equal(found.band, band[rows, cols]))
        self.assertTrue(np.array_equal(found.surface[band], levels[band]))
        self.assertTrue(bool(np.all(found.surface[~band] <= surface[~band])))
        here, base = found.surface[rows, cols], surface[rows, cols]
        self.assertTrue(np.array_equal(found.cut, ~found.band & (here < base)))
        self.assertTrue(np.array_equal(found.fill, found.band & (here > base)))
        self.assertGreater(int(found.cut.sum()), 0)

    def test_no_face_steeper_than_alpha(self) -> None:
        """RF-032-09, CE-032-01: entre dos celdas vecinas de las que cambian, la pendiente no pasa de ``tan α`` (salvo redondeo); con la
        cara que baja desde la banda (``D``), tampoco donde la berma de las celdas de debajo pasa junto a las de encima."""
        for dx, (_grid, _points, surface, _levels, found) in self.cases.items():
            worst = steepest(found.surface, dx, found.surface != surface)
            with self.subTest(celda=dx):
                self.assertLessEqual(worst, TAN * (1.0 + 1e-12))
                self.assertGreater(worst, TAN * (1.0 - 1e-9))

    def test_no_step_at_the_band_edge(self) -> None:
        """RF-032-09, N-2: del borde de la banda hacia fuera, la cara sube con α como mucho: ninguna celda de fuera pasa de la de la banda
        vecina más ``tan α`` por su distancia (sembrar la rasante dejaría un escalón de hasta ``B·tan α``)."""
        for dx, (_grid, _points, _surface, levels, found) in self.cases.items():
            band = np.isfinite(levels)
            worst = 0.0
            for slope, first, second in neighbour_tangents(found.surface, dx):
                edge = band[first] != band[second]
                worst = max(worst, float(np.max(np.where(edge, slope, 0.0))))
            with self.subTest(celda=dx):
                self.assertLessEqual(worst, TAN * (1.0 + 1e-12))

    def test_the_bench_above_retreats_the_band_width(self) -> None:
        """RF-032-09: donde la banda va por la cara del primer banco (cota de 406 a 409 m), el pie del banco de encima (el comienzo de su
        cara, por encima de 410 m) retrocede ``W + margen`` = 8,5 m hacia la roca, a ≤ una celda: de ``h/tan α + B`` a ``h/tan α + B +
        8,5`` m del pie de la pared."""
        grid, points, surface, _levels, found = self.cases[0.5]
        x = points[0, :, 0]
        y = points[:, 0, 1]
        crossing = float(np.interp(410.0, self.seat.z, self.seat.axis[:, 0]))
        start = float(np.interp(406.0, self.seat.z, self.seat.axis[:, 0]))
        for col in np.nonzero((x > start + 5.0) & (x < crossing - 10.0))[0]:
            column, base = found.surface[:, col], surface[:, col]
            foot_before = float(np.max(y[(base <= 410.0 + 1e-9) & (y > 0.0)]))
            foot_after = float(np.max(y[(column <= 410.0 + 1e-9) & (y > 0.0)]))
            with self.subTest(x=float(x[col])):
                self.assertAlmostEqual(foot_before, H / TAN + B, delta=grid.dx)
                self.assertAlmostEqual(foot_after - foot_before, hand.WIDTH_M + hand.MARGIN_M, delta=grid.dx)

    def test_the_berm_joins_the_ramp_at_its_level(self) -> None:
        """RF-032-10, CE-032-01: la berma de 410 m entronca con la rampa a su cota y sigue entera: con las celdas de la banda a esa cota (a
        menos de ``g·dx·√2``: el entronque, que cruza la banda), las de la berma fuera de la banda son una sola pieza; la berma retranqueada
        del lado de la roca (antes del cruce) y la de la pared del lado del hueco (después) tocan el entronque y llegan a él **con su ancho**:
        quitándoles un círculo de ``B/2 − dx`` de radio, cada una sigue siendo una pieza y queda a menos de ``B/2 + dx`` del entronque."""
        grid, points, _surface, levels, found = self.cases[0.5]
        band = np.isfinite(levels)
        berm = (np.abs(found.surface - 410.0) <= 1e-9) & ~band
        joint = band & (np.abs(levels - 410.0) <= float(hand.GRADIENT) * grid.dx * math.sqrt(2.0))
        self.assertGreater(int(joint.sum()), 0)
        whole = components(berm | joint)
        self.assertGreater(int(np.count_nonzero(berm & (whole == whole[tuple(np.argwhere(joint)[0])]))), 0.995 * int(berm.sum()))
        labels = components(berm)
        sizes = np.bincount(labels.ravel())[1:]
        pieces = [labels == number + 1 for number in np.nonzero(sizes > 0.01 * sizes.sum())[0]]
        self.assertEqual(len(pieces), 2)
        joints = points[joint]
        for piece in pieces:
            core = eroded(piece, (B / 2 - grid.dx) / grid.dx)
            near = points[core]
            gap = float(np.min(np.hypot(near[:, None, 0] - joints[None, :, 0], near[:, None, 1] - joints[None, :, 1])))
            with self.subTest(lado=float(near[:, 1].mean())):
                self.assertEqual(int(components(core).max()), 1)
                self.assertLess(gap, B / 2 + grid.dx)

    def test_outside_the_window_bit_for_bit(self) -> None:
        """RF-032-09: la ventana es la caja de la banda ampliada el alcance (``(S_máx − E_mín)·a/h``) y una celda; fuera de ella la superficie
        sale bit a bit como entró, y dentro solo cambia lo que está a menos del alcance de la banda."""
        grid, points, surface, levels, found = self.cases[0.5]
        band = np.isfinite(levels)
        seed_min = float(insert.seed_levels(levels[band], height_m=H, tan_face=TAN, berm_m=B, anchor_m=ANCHOR).min())
        self.assertAlmostEqual(found.reach_m, (420.0 - seed_min) * hand.RUN_M / H, delta=1e-9)
        outside = np.ones(surface.shape, dtype=bool)
        outside[found.rows, found.cols] = False
        self.assertTrue(outside.any())
        self.assertTrue(np.array_equal(found.surface[outside], surface[outside]))
        changed = np.argwhere(found.surface != surface)
        seeds = points[band]
        for row, col in changed[::97]:
            self.assertLess(float(np.min(np.hypot(*(seeds - points[row, col]).T))), found.reach_m)


class WidenInABenchTest(unittest.TestCase):
    """Dentro de un banco, frente a la inserción continua del oráculo (``hand.inserted``): el rellano de CE-032-03 en la pared de un banco."""

    @staticmethod
    def measured(dx: float, *, ring: bool) -> tuple[float, float]:
        """``(mayor diferencia de cota con la de a mano, desmonte de más del motor / el de a mano − 1)`` en celdas de ``dx``."""
        case = hand.ce03_turnout()
        wall = hand.CE03_BENCH_WALL
        grid = make_grid(dx, west=-20.0, north=40.0, width=150.0, height=60.0)
        points = points_of(grid)
        surface = wall.surface(points)
        found = run(surface, grid, band_levels(case.plain, points), rings=rings_of(case.plain) if ring else ())
        expected = hand.inserted(points, case.plain, wall.surface, mode="widen", terrain_z=wall.terrain_z)
        return (float(np.max(np.abs(found.surface - expected))),
                float(np.sum(surface - found.surface)) / float(np.sum(surface - expected)) - 1.0)

    def test_close_to_the_continuous_insertion(self) -> None:
        """RF-032-09, CE-032-03: **sin el anillo**, con la banda del rellano (sin el apartadero), la diferencia de cada celda con la de a mano
        no pasa de ``tan α·√2·dx`` (la cara del motor arranca en el centro de la celda de la banda, no en el borde del polígono), en celdas de
        0,5 y 0,25 m, y el desmonte de más se queda corto, por eso mismo, del orden de media celda por la altura de la pared: medido, un 3,3 %
        con 0,5 m y un 1,4 % con 0,25 m."""
        shortfall = {}
        for dx in (0.5, 0.25):
            worst, shortfall[dx] = self.measured(dx, ring=False)
            with self.subTest(celda=dx):
                self.assertLess(worst, TAN * math.sqrt(2.0) * dx)
        self.assertAlmostEqual(shortfall[0.5], -0.033, delta=0.002)
        self.assertAlmostEqual(shortfall[0.25], -0.014, delta=0.002)

    def test_the_ring_brings_the_cut_to_a_tenth_of_a_percent(self) -> None:
        """RF-032-09, CE-032-03: **con el anillo** (las celdas de fuera de la banda a ``RING_CELLS`` celdas de su borde, con su valor exacto),
        el desmonte de más del motor es el de la inserción continua a ≤ 0,1 % en celdas de 1, 0,5 y 0,25 m (medido: −0,019, −0,012 y
        −0,005 %) y la cota de cada celda, a menos de ``0,15·tan α·dx`` de la de a mano (medido: 0,089, 0,094 y 0,136 veces ``tan α·dx``;
        lo que queda es la envolvente entre centros de celda y las celdas de la banda junto a sus extremos, de centro dentro)."""
        self.assertEqual(insert.RING_CELLS, 2.0)
        for dx in (1.0, 0.5, 0.25):
            worst, error = self.measured(dx, ring=True)
            with self.subTest(celda=dx):
                self.assertLess(abs(error), 1e-3)
                self.assertLess(worst, 0.15 * TAN * dx)


class InsideTest(unittest.TestCase):
    """«Dentro» (A7, CE-032-05): la rampa de 400 a 408 m al 10 % en la pared de un banco (terreno a 410 m), sin margen, del lado del hueco de
    la curva de nivel de su rasante (``hand.ce05_pieces``), con el anillo."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pieces, _window = hand.ce05_pieces(margin_m=0.0)
        cls.wall = hand.CE03_BENCH_WALL
        _cut, cls.left_by_hand = hand.ce05_volumes_m3(0.1, margin_m=0.0)
        cls.cases = {}
        for dx in (1.0, 0.5, 0.25):
            grid = make_grid(dx, west=-30.0, north=20.0, width=150.0, height=50.0)
            points = points_of(grid)
            surface = cls.wall.surface(points)
            levels = band_levels(cls.pieces, points)
            terrain = np.full(surface.shape, cls.wall.terrain_z)
            found = run(surface, grid, levels, mode="inside", rings=rings_of(cls.pieces), terrain=terrain)
            cls.cases[dx] = (grid, points, surface, levels, terrain, found)

    def test_nothing_is_cut(self) -> None:
        """RF-032-11, CE-032-05: la corta con la rampa «dentro» no excava fuera de la corta sin rampa: 0 m³ (ninguna celda baja, tampoco en
        la banda, cuyo borde de la roca está en la curva de nivel de su rasante), muy por debajo de la tolerancia de media celda."""
        for dx, (grid, _points, surface, _levels, _terrain, found) in self.cases.items():
            with self.subTest(celda=dx):
                self.assertEqual(float(np.sum(np.maximum(surface - found.surface, 0.0))) * grid.cell_area, 0.0)
                self.assertFalse(found.cut.any())

    def test_the_volume_left_is_the_analytic_one(self) -> None:
        """RF-032-11, CE-032-05: el volumen que se deja (``left_m3``: la banda y lo que la sostiene, sobre la corta sin rampa) es el de a mano,
        2.696,1 m³ (la cara trasladada ``W`` hacia el hueco y el cono de su extremo), a ≤ 0,1 % en celdas de 1, 0,5 y 0,25 m (medido: −0,043,
        −0,019 y −0,007 %); es la suma de ``S' − S`` en las celdas que suben, que son las de ``left``."""
        self.assertAlmostEqual(self.left_by_hand, 2696.1, delta=0.05)
        for dx, (grid, _points, surface, _levels, _terrain, found) in self.cases.items():
            with self.subTest(celda=dx):
                self.assertLess(abs(found.left_m3 / self.left_by_hand - 1.0), 1e-3)
                rows, cols = found.rows, found.cols
                rise = found.surface[rows, cols] - surface[rows, cols]
                self.assertTrue(np.array_equal(found.left, rise > 0.0))
                self.assertAlmostEqual(found.left_m3, float(np.sum(rise[found.left])) * grid.cell_area, delta=1e-6)

    def test_close_to_the_continuous_insertion(self) -> None:
        """RF-032-11: la cota de cada celda está a menos de ``0,15·tan α·dx`` de la de a mano (``hand.inserted`` «dentro»: ``máx(S, mín(T, cono
        de α que baja desde la banda))``) y la banda, a su rasante."""
        for dx, (_grid, points, _surface, levels, _terrain, found) in self.cases.items():
            expected = hand.inserted(points, self.pieces, self.wall.surface, mode="inside", terrain_z=self.wall.terrain_z)
            band = np.isfinite(levels)
            with self.subTest(celda=dx):
                self.assertLess(float(np.max(np.abs(found.surface - expected))), 0.15 * TAN * dx)
                self.assertTrue(np.array_equal(found.surface[band], levels[band]))

    def test_no_face_steeper_than_alpha(self) -> None:
        """RF-032-11, RF-032-09: lo que se deja baja desde el borde de la banda con α como mucho (``bench_fill``, berma primero desde abajo)."""
        for dx, (_grid, _points, surface, _levels, _terrain, found) in self.cases.items():
            with self.subTest(celda=dx):
                self.assertLessEqual(steepest(found.surface, dx, found.surface != surface), TAN * (1.0 + 1e-12))

    def test_the_mirror_of_widen(self) -> None:
        """A7: «dentro» es, bit a bit, «ampliar» con las cotas cambiadas de signo (``bench_fill(S, …, z₀) = −bench_cut(−S, …, −z₀)``) en una
        pared de **dos** bancos con la banda que cruza la cota de su berma, mientras el terreno no la limite."""
        grid = make_grid(0.5)
        points = points_of(grid)
        surface = WALL.surface(points)
        pieces = hand.axis_pieces(np.array([[0.0, -12.0], [100.0, -8.0]]), np.array([404.0, 416.0]))
        levels = band_levels(pieces, points)
        rings = rings_of(pieces)
        found = run(surface, grid, levels, mode="inside", rings=rings, terrain=np.full(surface.shape, 1e6))
        flipped = [np.column_stack([ring[:, :2], -ring[:, 2]]) for ring in rings]
        mirror = run(-surface, grid, -levels, rings=flipped, anchor_m=-ANCHOR)
        self.assertTrue(np.array_equal(found.surface, -mirror.surface))
        self.assertTrue(bool(np.all(found.surface >= surface)))
        self.assertGreater(int(found.left.sum()), 0)

    def test_never_above_the_starting_terrain(self) -> None:
        """RF-032-11: nada sube del terreno de partida y, fuera de la huella de la corta (donde la superficie **es** el terreno), nada
        cambia: con el terreno a 406 m sobre la corta (``T = máx(S, 406)``), lo que se deja fuera de la banda llega a 406 m como mucho y las
        celdas con ``S = T`` salen como entraron; donde el terreno no tiene dato (junto a la banda, donde con él sube), la superficie no sube."""
        grid, points, surface, levels, _terrain, before = self.cases[0.5]
        terrain = np.maximum(surface, 406.0)
        unknown = (points[..., 0] > 40.0) & (points[..., 0] < 50.0) & (points[..., 1] > -7.0) & (points[..., 1] < -6.0)
        terrain[unknown] = np.nan
        found = run(surface, grid, levels, mode="inside", rings=rings_of(self.pieces), terrain=terrain)
        band = np.isfinite(levels)
        outside = ~band & np.isfinite(terrain)
        self.assertTrue(bool(np.all(found.surface[outside] <= terrain[outside])))
        self.assertGreater(int(np.count_nonzero(found.surface[outside] == 406.0)), 50)
        rim = ~band & (surface == terrain)
        self.assertTrue(np.array_equal(found.surface[rim], surface[rim]))
        self.assertTrue(bool(np.all(before.surface[unknown] > surface[unknown])))
        self.assertTrue(np.array_equal(found.surface[unknown], surface[unknown]))
        self.assertLess(found.left_m3, before.left_m3)


class InputsTest(unittest.TestCase):
    """Lo que no cambia y lo que se rechaza."""

    def setUp(self) -> None:
        self.grid = make_grid(1.0, west=-10.0, north=30.0, width=60.0, height=40.0)
        points = points_of(self.grid)
        self.surface = WALL.surface(points)
        self.levels = band_levels(hand.axis_pieces(np.array([[0.0, 9.0], [30.0, 9.0]]), np.array([405.0, 408.0])), points)

    def test_inputs_untouched_and_results_read_only(self) -> None:
        """RF-032-09: ni la superficie ni las cotas cambian; el resultado es nuevo y de solo lectura."""
        surface, levels = self.surface.copy(), self.levels.copy()
        found = run(self.surface, self.grid, self.levels)
        self.assertTrue(np.array_equal(self.surface, surface))
        self.assertTrue(np.array_equal(self.levels, levels, equal_nan=True))
        self.assertFalse(np.shares_memory(found.surface, self.surface))
        for name in ("surface", "band", "cut", "fill", "left"):
            self.assertFalse(getattr(found, name).flags.writeable)
        self.assertEqual((found.left_m3, int(found.left.sum())), (0.0, 0))

    def test_no_data_stays_no_data(self) -> None:
        """RF-032-09: una celda sin dato (``NaN``) sigue sin dato, también en la banda."""
        surface = self.surface.copy()
        band = np.argwhere(np.isfinite(self.levels))[0]
        surface[tuple(band)] = np.nan
        surface[5, 5] = np.nan
        found = run(surface, self.grid, self.levels)
        self.assertTrue(math.isnan(found.surface[tuple(band)]))
        self.assertTrue(math.isnan(found.surface[5, 5]))
        self.assertEqual(int(np.count_nonzero(np.isnan(found.surface))), 2)

    def test_levels_in_a_window_of_the_grid(self) -> None:
        """RF-032-09: las cotas de la banda en una ventana de la rejilla (la de ``band_cells``) dan lo mismo que en la rejilla entera; sin
        banda, la superficie no cambia."""
        whole = run(self.surface, self.grid, self.levels)
        rows, cols = slice(15, 35), slice(5, 45)
        part = insert.insert(self.surface, self.grid, self.levels[rows, cols], rows=rows, cols=cols, mode="widen", height_m=H,
                             tan_face=TAN, berm_m=B, anchor_m=ANCHOR)
        self.assertTrue(np.array_equal(part.surface, whole.surface))
        empty = run(self.surface, self.grid, np.full(self.surface.shape, np.nan))
        self.assertTrue(np.array_equal(empty.surface, self.surface))
        self.assertEqual(empty.band.size, 0)

    def test_by_steps(self) -> None:
        """RF-032-09: por pasos (fase «pit_guide_insert»), el último con el resultado, igual que de una vez."""
        steps = list(insert.insert_steps(self.surface, self.grid, self.levels, rows=slice(0, self.grid.nrows), cols=slice(0, self.grid.ncols),
                                         mode="widen", height_m=H, tan_face=TAN, berm_m=B, anchor_m=ANCHOR, budget_s=0.0))
        self.assertGreater(len(steps), 3)
        self.assertEqual({step.phase for step in steps}, {"pit_guide_insert"})
        self.assertTrue(all(step.result is None for step in steps[:-1]))
        self.assertTrue(np.array_equal(steps[-1].result.surface, run(self.surface, self.grid, self.levels).surface))

    def test_rejects(self) -> None:
        """RF-032-09, RF-032-11: un modo desconocido, unas cotas que no casan con su ventana, celdas no cuadradas, un perfil sin sentido,
        «dentro» sin terreno (o con uno de otra forma) o un borde que no es ``(k, 3)`` finito con ``k ≥ 2`` son errores del programa."""
        whole = (slice(0, self.grid.nrows), slice(0, self.grid.ncols))
        cases = [
            ({"mode": "sideways"}, self.levels, whole),
            ({}, self.levels[:-1], whole),
            ({"berm_m": -1.0}, self.levels, whole),
            ({"height_m": 0.0}, self.levels, whole),
            ({"anchor_m": math.nan}, self.levels, whole),
            ({"mode": "inside"}, self.levels, whole),
            ({"mode": "inside", "terrain": self.surface[:-1]}, self.levels, whole),
            ({"rings": [np.zeros((1, 3))]}, self.levels, whole),
            ({"rings": [np.zeros((4, 2))]}, self.levels, whole),
            ({"rings": [np.array([[0.0, 0.0, math.nan], [1.0, 0.0, 400.0]])]}, self.levels, whole),
        ]
        for extra, levels, (rows, cols) in cases:
            options = {"mode": "widen", "height_m": H, "tan_face": TAN, "berm_m": B, "anchor_m": ANCHOR}
            options.update(extra)
            with self.subTest(caso=extra or levels.shape), self.assertRaises(ValueError):
                insert.insert_steps(self.surface, self.grid, levels, rows=rows, cols=cols, **options)
        skewed = grid_mod.Grid(-10.0, 30.0, 1.0, 2.0, self.grid.ncols, self.grid.nrows)
        with self.assertRaises(ValueError):
            insert.insert_steps(self.surface, skewed, self.levels, rows=whole[0], cols=whole[1], mode="widen", height_m=H, tan_face=TAN,
                                berm_m=B, anchor_m=ANCHOR)


if __name__ == "__main__":
    unittest.main()
