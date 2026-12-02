# SPDX-License-Identifier: GPL-3.0-or-later
"""El caballón de la rampa por guía (spec 032, T11; HU-032-2; RF-032-12; plan 032 §5.4 A8).

En la franja de ancho ``d`` (``hump_m``) del lado del hueco del borde de la banda, lo que queda por encima de la rasante (la del punto más
próximo de ese borde) baja a ella y su volumen sale aparte. **Sobre bandas dadas**: una banda recta y horizontal a 405 m (de 8 m, de
``x`` = 10 a 60 m) en una cara plana de 60° que sube hacia la roca, con el borde del lado del hueco a ``m`` = 2 m de la curva de nivel de
405 m, hacia la roca (el margen). En «ampliar», la envolvente de la banda sube desde ese borde con α y la cara de la corta baja hacia el
hueco desde él: entre los dos queda **un caballón colgado** de sección triangular, de ``m`` de base y ``m·tan α/2`` de altura, que el
caballón rebaja (``L·m²·tan α/4`` m³ si ``d ≥ m``; ``L·d²·tan α/2`` si ``d ≤ m/2``). El borde de la banda, las cotas de berma y la mitad
de ``m`` caen en bordes de celda, de modo que la cuadratura de punto medio de las celdas es exacta: el volumen es **el analítico** (a 10⁻⁹
relativo). En «dentro», un cordón de 1 m sobre la rasante junto al borde del hueco (que la inserción deja como está) baja entero.

El lado del hueco de cada tramo de la banda lo da ``pit_guide_axis.band_of`` (``GuideBand.hollow``) y su borde, ``band_cells``
(``BandCells.hollow``): el contrario del de la roca en los tramos (``Seat.rocks``) y, en una revuelta, la parte de sus bordes que mira al
hueco de los dos tramos que une (el exterior al empezar, el interior al acabar: nunca la cara de la roca del tramo de encima). Valores de
prueba, inventados.
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender
from tests.unit.design.test_pit_guide_band import HALF, SwitchbackCase, WallCase

insert = import_geoblender("design.pit_guide_insert")
axis_mod = import_geoblender("design.pit_guide_axis")
grid_mod = import_geoblender("gis.grid")

H, TAN, B, ANCHOR = hand.HEIGHT_M, hand.TAN_FACE, hand.BERM_M, hand.FLOOR_Z_M
Z = 405.0
"""La rasante de la banda (m): a media altura del primer banco (el caballón no llega a la berma de 410 m)."""
X0, X1 = 10.0, 60.0
"""Los extremos de la banda (m): ``L`` = 50 m."""
LENGTH = X1 - X0
EDGE_Y = 3.0
"""El borde de la banda del lado del hueco (m; la roca, al norte): un borde de celda."""
MARGIN = 2.0
"""Del borde de la banda a la curva de nivel de la rasante, hacia el hueco (m): la base del caballón."""
WIDTH = hand.WIDTH_M
REL = 1e-9


def make_grid(dx: float) -> object:
    """De ``x`` = 0 a 70 m y de ``y`` = −20 a 20 m: los bordes de la banda y de los cordones caen en bordes de celda."""
    return grid_mod.Grid(0.0, 20.0, dx, dx, int(round(70.0 / dx)), int(round(40.0 / dx)))


def points_of(grid: object) -> np.ndarray:
    xx, yy = grid.centers()
    return np.stack([xx, yy], axis=-1)


def band_case(grid: object, *, flip: bool = False, inside: bool = False) -> tuple[np.ndarray, np.ndarray, list, list]:
    """``(superficie, cotas de la banda, borde con su cota, lado del hueco de cada lado del borde)``. La roca al norte (con ``flip``, todo
    reflejado en ``y``: la roca al sur). En «ampliar», la banda va de ``EDGE_Y`` a ``EDGE_Y + W`` y la curva de nivel de la rasante está a
    ``MARGIN`` hacia el hueco; en «dentro», el borde de la roca en la curva de nivel (margen 0), la banda hacia el hueco y un cordón de 1 m
    a ``Z + 1`` junto a su borde del hueco."""
    points = points_of(grid)
    x, y = points[..., 0], points[..., 1]
    sign = -1.0 if flip else 1.0
    yy = sign * y
    if inside:
        contour, low, high = EDGE_Y, EDGE_Y - WIDTH, EDGE_Y
    else:
        contour, low, high = EDGE_Y - MARGIN, EDGE_Y, EDGE_Y + WIDTH
    surface = Z + TAN * (yy - contour)
    if inside:
        ridge = (x > X0) & (x < X1) & (yy > low - 1.0) & (yy < low)
        surface = np.where(ridge, Z + 1.0, surface)
    levels = np.where((x > X0) & (x < X1) & (yy > low) & (yy < high), Z, np.nan)
    ring = np.array([[X0, sign * high, Z], [X1, sign * high, Z], [X1, sign * low, Z], [X0, sign * low, Z]])
    hollow = np.array([False, False, True, False])  # el lado de abajo (``low``) es el del hueco
    return surface, levels, [ring], [hollow]


def run(surface: np.ndarray, grid: object, levels: np.ndarray, rings: list, hollow: list, **kwargs: object) -> object:
    options = {"mode": "widen", "height_m": H, "tan_face": TAN, "berm_m": B, "anchor_m": ANCHOR, "rings": rings, "hollow": hollow}
    options.update(kwargs)
    return insert.insert(surface, grid, levels, rows=slice(0, grid.nrows), cols=slice(0, grid.ncols), **options)


class WidenHumpTest(unittest.TestCase):
    """RF-032-12 en «ampliar»: el caballón colgado entre el borde de la banda y la curva de nivel de su rasante."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = {}
        for dx in (0.5, 0.25):
            grid = make_grid(dx)
            surface, levels, rings, hollow = band_case(grid)
            bare = run(surface, grid, levels, rings, hollow)
            cls.cases[dx] = (grid, surface, levels, rings, hollow, bare)

    def strip(self, grid: object, distance: float) -> tuple[np.ndarray, np.ndarray]:
        """``(máscara de la franja, distancia al borde del hueco)``: las celdas a ``d`` como mucho del borde, del lado del hueco, a lo
        largo de la banda (sin sus extremos)."""
        points = points_of(grid)
        depth = EDGE_Y - points[..., 1]
        along = (points[..., 0] > X0) & (points[..., 0] < X1)
        return along & (depth > 0.0) & (depth <= distance), depth

    def test_the_hanging_hump_before_it_is_lowered(self) -> None:
        """RF-032-12: sin caballón (``hump_m`` = 0, por defecto), la inserción deja entre el borde de la banda y la curva de nivel de su
        rasante la cresta de ``tan α·mín(δ, m − δ)`` sobre la rasante (``δ``, la distancia al borde), exacta en cada celda."""
        for dx, (grid, _surface, _levels, _rings, _hollow, bare) in self.cases.items():
            strip, depth = self.strip(grid, MARGIN)
            expected = Z + TAN * np.minimum(depth, MARGIN - depth)
            with self.subTest(celda=dx):
                self.assertLess(float(np.max(np.abs(bare.surface[strip] - expected[strip]))), 1e-9)
                self.assertAlmostEqual(float(bare.surface[strip].max()), Z + TAN * (MARGIN / 2 - dx / 2), delta=1e-9)
                self.assertEqual(bare.hump_m3, 0.0)
                self.assertFalse(bare.hump.any())

    def test_lowered_to_the_grade_with_the_analytic_volume(self) -> None:
        """RF-032-12: con ``d`` = 3 m (≥ ``m``), todo el caballón baja a la rasante y su volumen es el analítico, ``L·m²·tan α/4`` = 50·√3
        m³, a 10⁻⁹; las celdas que bajan son las de ``hump``, de donde bajan las da ``hump_top`` y su volumen es la suma de lo que bajan."""
        for dx, (grid, surface, levels, rings, hollow, bare) in self.cases.items():
            found = run(surface, grid, levels, rings, hollow, hump_m=3.0)
            strip, depth = self.strip(grid, 3.0)
            high = strip & (depth < MARGIN)
            rows, cols = found.rows, found.cols
            with self.subTest(celda=dx):
                self.assertAlmostEqual(found.hump_m3, LENGTH * MARGIN ** 2 * TAN / 4.0, delta=REL * found.hump_m3)
                self.assertAlmostEqual(found.hump_m3, 50.0 * math.sqrt(3.0), delta=1e-9)
                self.assertTrue(np.all(found.surface[high] == Z))
                self.assertTrue(np.array_equal(found.hump, high[rows, cols]))
                top = found.hump_top
                self.assertTrue(np.array_equal(top[found.hump], bare.surface[rows, cols][found.hump]))
                self.assertTrue(bool(np.all(np.isnan(top[~found.hump]))))
                lowered = float(np.sum(bare.surface - found.surface)) * grid.cell_area
                self.assertAlmostEqual(lowered, found.hump_m3, delta=1e-9)

    def test_only_within_the_distance(self) -> None:
        """RF-032-12: con ``d`` = 0,5 m (≤ ``m/2``) solo baja lo que está a menos de ``d`` del borde: ``L·d²·tan α/2`` m³ (analítico, a
        10⁻⁹); lo de más allá sigue como lo deja la inserción."""
        for dx, (grid, surface, levels, rings, hollow, bare) in self.cases.items():
            found = run(surface, grid, levels, rings, hollow, hump_m=0.5)
            strip, _depth = self.strip(grid, 0.5)
            with self.subTest(celda=dx):
                self.assertAlmostEqual(found.hump_m3, LENGTH * 0.25 * TAN / 2.0, delta=REL * found.hump_m3)
                self.assertTrue(np.all(found.surface[strip] == Z))
                self.assertTrue(np.array_equal(found.surface[~strip], bare.surface[~strip]))

    def test_nothing_else_changes(self) -> None:
        """RF-032-12, RF-032-09: el caballón solo baja celdas de la franja del lado del hueco: la cara de la roca (también a menos de ``d``
        del borde de encima), los extremos de la banda (más allá de sus esquinas), la banda y el desmonte de más de la inserción salen como
        sin caballón, bit a bit; nada sube."""
        grid, surface, levels, rings, hollow, bare = self.cases[0.5]
        found = run(surface, grid, levels, rings, hollow, hump_m=3.0)
        strip, _depth = self.strip(grid, 3.0)
        self.assertTrue(np.array_equal(found.surface[~strip], bare.surface[~strip]))
        self.assertTrue(bool(np.all(found.surface <= bare.surface)))
        for name in ("band", "cut", "fill", "left"):
            self.assertTrue(np.array_equal(getattr(found, name), getattr(bare, name)), name)
        points = points_of(grid)
        rock = (points[..., 1] > EDGE_Y + WIDTH) & (points[..., 1] < EDGE_Y + WIDTH + 3.0) & (points[..., 0] > X0) & (points[..., 0] < X1)
        self.assertTrue(bool(np.all(bare.surface[rock] > Z)))

    def test_the_mirror(self) -> None:
        """RF-032-12: con la roca al sur (todo reflejado en ``y``), el mismo caballón y el mismo volumen: el lado del hueco es el del borde,
        no un rumbo fijo."""
        grid = make_grid(0.5)
        surface, levels, rings, hollow = band_case(grid)
        found = run(surface, grid, levels, rings, hollow, hump_m=3.0)
        surface_f, levels_f, rings_f, hollow_f = band_case(grid, flip=True)
        mirror = run(surface_f, grid, levels_f, rings_f, hollow_f, hump_m=3.0)
        self.assertAlmostEqual(mirror.hump_m3, found.hump_m3, delta=REL * found.hump_m3)
        self.assertLess(float(np.max(np.abs(mirror.surface - found.surface[::-1]))), 1e-9)

    def test_by_steps(self) -> None:
        """RF-032-12: por pasos, igual que de una vez."""
        grid, surface, levels, rings, hollow, _bare = self.cases[0.5]
        steps = list(insert.insert_steps(surface, grid, levels, rows=slice(0, grid.nrows), cols=slice(0, grid.ncols), mode="widen",
                                         height_m=H, tan_face=TAN, berm_m=B, anchor_m=ANCHOR, rings=rings, hollow=hollow, hump_m=3.0,
                                         budget_s=0.0))
        whole = run(surface, grid, levels, rings, hollow, hump_m=3.0)
        self.assertTrue(np.array_equal(steps[-1].result.surface, whole.surface))
        self.assertEqual(steps[-1].result.hump_m3, whole.hump_m3)
        for name in ("hump", "hump_top"):
            self.assertFalse(getattr(whole, name).flags.writeable)


class InsideHumpTest(unittest.TestCase):
    """RF-032-12 en «dentro»: un cordón de 1 m sobre la rasante junto al borde del hueco."""

    def test_the_ridge_is_lowered_and_the_volume_left_does_not_change(self) -> None:
        """RF-032-12, RF-032-11: el cordón de 1 × 1 m a lo largo de la banda (que la inserción «dentro» deja como está: no baja nada) baja a
        la rasante con ``L·1·1`` = 50 m³ (analítico, a 10⁻⁹); lo que se deja y las demás celdas, como sin caballón."""
        grid = make_grid(0.5)
        surface, levels, rings, hollow = band_case(grid, inside=True)
        terrain = np.full(surface.shape, 1e6)
        bare = run(surface, grid, levels, rings, hollow, mode="inside", terrain=terrain)
        found = run(surface, grid, levels, rings, hollow, mode="inside", terrain=terrain, hump_m=2.0)
        self.assertAlmostEqual(found.hump_m3, LENGTH * 1.0 * 1.0, delta=REL * LENGTH)
        self.assertEqual(found.left_m3, bare.left_m3)
        self.assertGreater(bare.left_m3, 0.0)
        ridge = surface == Z + 1.0
        self.assertTrue(np.all(bare.surface[ridge] == Z + 1.0))
        self.assertTrue(np.all(found.surface[ridge] == Z))
        self.assertTrue(np.array_equal(found.surface[~ridge], bare.surface[~ridge]))


class HollowEdgeTest(unittest.TestCase):
    """A8: el lado del hueco de la banda (``GuideBand.hollow``) y de su borde (``BandCells.hollow``)."""

    def test_the_opposite_of_the_rock_in_a_stretch(self) -> None:
        """RF-032-12: en la rampa de un tramo (la roca al norte, a la izquierda de la guía hacia el este), el lado del hueco es la derecha
        en cada tramo de la banda entre dos estaciones de longitud no nula, y ninguno en los de longitud nula (los cambios de ancho)."""
        case = WallCase()
        band = case.band()
        self.assertEqual(tuple(case.seat.rocks), ("left",))
        hollow = np.asarray(band.hollow)
        self.assertEqual(hollow.shape, (len(band.stations) - 1, 2))
        self.assertFalse(hollow.flags.writeable)
        real = np.diff(np.asarray(band.stations)) > 1e-9
        self.assertTrue(np.array_equal(hollow[:, 1], real))
        self.assertFalse(hollow[:, 0].any())

    def test_the_edge_on_the_hollow_side(self) -> None:
        """RF-032-12: ``band_cells`` marca en el borde de la banda (``rings``) los lados del borde del hueco: los que están a ``W/2`` del eje
        hacia la derecha; ni el de la roca ni los extremos."""
        band = WallCase().band()
        cells = axis_mod.band_cells(band, grid_mod.Grid(-5.0, 30.0, 0.5, 0.5, 290, 60))
        (edges,), (flags,) = cells.rings, cells.hollow
        self.assertEqual(flags.shape, (len(edges),))
        self.assertFalse(flags.flags.writeable)
        axis = np.asarray(band.points)
        middle = (edges[:, :2] + np.roll(edges[:, :2], -1, axis=0)) / 2.0
        nearest = np.argmin(np.hypot(middle[:, None, 0] - axis[None, :, 0], middle[:, None, 1] - axis[None, :, 1]), axis=1)
        heading = np.gradient(axis, axis=0)[nearest]
        rel = middle - axis[nearest]
        right = (heading[:, 0] * rel[:, 1] - heading[:, 1] * rel[:, 0]) / np.hypot(*heading.T) < -HALF / 2
        self.assertTrue(np.array_equal(flags, right))
        self.assertGreater(int(flags.sum()), 10)

    def test_in_a_switchback(self) -> None:
        """RF-032-12, RF-032-13: en una revuelta a la izquierda con la roca a la izquierda al subir (a la derecha al bajar), el hueco es la
        derecha en el tramo de llegada y la izquierda en el de salida; en el arco, el borde exterior al empezar (el que sigue al del tramo
        de llegada) y el interior al acabar (el que sigue al de salida), nunca los dos a la vez: la cara de la roca del final del arco no es
        del hueco."""
        case = SwitchbackCase()
        band = axis_mod.band_of(case.axis, half_width_m=HALF, rocks=("left", "right"))
        hollow = np.asarray(band.hollow)
        stations = np.asarray(band.stations)
        middle = (stations[:-1] + stations[1:]) / 2.0
        (turn,) = case.axis.turns
        real = np.diff(stations) > 1e-9
        before = real & (middle < turn.start_m)
        after = real & (middle > turn.end_m)
        arc = np.nonzero(real & (middle > turn.start_m) & (middle < turn.end_m))[0]
        self.assertTrue(np.all(hollow[before] == [False, True]))
        self.assertTrue(np.all(hollow[after] == [True, False]))
        self.assertGreater(len(arc), 100)
        self.assertTrue(np.array_equal(hollow[arc[0]], [False, True]))
        self.assertTrue(np.array_equal(hollow[arc[-1]], [True, False]))
        self.assertFalse(bool(np.any(hollow.all(axis=1))))


class InputsTest(unittest.TestCase):
    """Lo que se rechaza."""

    def test_rejects(self) -> None:
        """RF-032-12: una distancia del caballón que no es un número finito no negativo, o un caballón sin el borde de la banda y su lado
        del hueco (uno por anillo, de su largo), son errores del programa."""
        grid = make_grid(1.0)
        surface, levels, rings, hollow = band_case(grid)
        cases = [
            {"hump_m": -1.0},
            {"hump_m": math.nan},
            {"hump_m": 2.0, "hollow": ()},
            {"hump_m": 2.0, "rings": (), "hollow": ()},
            {"hump_m": 2.0, "hollow": [np.array([True, False])]},
            {"hump_m": 0.0, "hollow": [hollow[0], hollow[0]]},
        ]
        for extra in cases:
            options = {"mode": "widen", "height_m": H, "tan_face": TAN, "berm_m": B, "anchor_m": ANCHOR, "rings": rings, "hollow": hollow}
            options.update(extra)
            with self.subTest(caso={k: (v if np.isscalar(v) else "…") for k, v in extra.items()}), self.assertRaises(ValueError):
                insert.insert_steps(surface, grid, levels, rows=slice(0, grid.nrows), cols=slice(0, grid.ncols), **options)


if __name__ == "__main__":
    unittest.main()
