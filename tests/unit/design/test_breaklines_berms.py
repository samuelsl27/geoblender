# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura desde la rejilla de cotas de berma (spec 028, T17; HU-028-3; RF-028-16, RF-028-17; plan 028 §5.4 A6).

``design.breaklines.from_berm_grid`` toma la rejilla de cotas de berma de la 013 (``des_brm_``: la cota real en las celdas de berma,
``NaN`` fuera; RF-013-28) y la superficie de la que se midió (``des_srf_``), y por cada **región conexa** de celdas de berma a una misma
cota real *zb* traza su borde con *marching squares* sobre la indicadora de la región:

- donde la celda de fuera es **más baja**, el borde es la **cabeza** del banco de debajo (``crest``); donde es **más alta**, el **pie** del
  banco de encima (``toe``); donde no se sabe (sin dato, fuera de la rejilla), no hay rotura;
- todos sus vértices, **a Z = zb**, la cota real de la berma, nunca una supuesta en un múltiplo de nada (RF-028-16);
- la **altura de banco**, la diferencia con la berma contigua: la primera celda de berma de otra cota que se encuentra cruzando la cara
  desde cada vértice (hacia abajo la cabeza, hacia arriba el pie); la de la línea, la mediana baja de sus vértices; sin berma contigua,
  ninguna;
- el **banco**, por el orden de las cotas de berma de la rejilla desde abajo, contando desde 0: el pie a la cota *i*-ésima es del banco *i*
  y la cabeza, del *i* − 1 (la de la berma más baja, de ninguno).

Sin proyecto: los casos son rejillas sintéticas inventadas en coordenadas absolutas. La operación con un proyecto y un escalonado de la
013 calculado de verdad, y el rechazo de RF-028-17, están en ``milestone_breaklines_berms.py`` (hito: tarda más de 1 s); CE-028-04 con la
cantera sintética de la 014, en ``tests/referencia/des/test_ref_breaklines_berms.py``.
"""

from __future__ import annotations

import math
import unittest
from typing import Any

import numpy as np

from tests.support import design_fixtures as dfx
from tests.support.package import import_geoblender

breaklines = import_geoblender("design.breaklines")
gis = import_geoblender("gis")
messages = import_geoblender("design.messages")
model = import_geoblender("design.model")
provenance = import_geoblender("design.provenance")

X0, Y0 = 702_310.0, 4_398_640.0
"""La esquina suroeste de las rejillas de los casos (absolutas, inventadas)."""
NAN = float("nan")


def rasters(berm: np.ndarray, surface: np.ndarray, step: float = 1.0) -> tuple[Any, Any]:
    """La rejilla de bermas ``berm`` y la superficie ``surface`` (fila 0 al norte) como ``Raster`` de la misma rejilla con su esquina
    suroeste en (``X0``, ``Y0``)."""
    grid = dfx.grid_from(surface.shape[0], surface.shape[1], step, west=X0, south=Y0)
    return dfx.raster(grid, np.asarray(berm, dtype=np.float64)), dfx.raster(grid, np.asarray(surface, dtype=np.float64))


TERRACE_PROFILE = (1287.4,) * 8 + (1290.0, 1292.7) + (1295.4,) * 8 + (1300.0, 1300.0) + (1303.4,) * 6 + (1305.0, 1306.0, 1307.0, 1308.0)
"""Las cotas de cada columna de las terrazas (de oeste a este): una berma a 1 287,4 m (columnas 0 a 7), una cara (una de sus celdas a
1 290 m, un múltiplo de 5), una berma a 1 295,4 m (10 a 17), dos celdas llanas a 1 300 m que no son berma, una berma a 1 303,4 m (20 a 25)
y el terreno que sigue subiendo hasta el borde."""
TERRACE_BERMS = {1287.4: (0, 8), 1295.4: (10, 18), 1303.4: (20, 26)}
"""Las bermas de las terrazas: su cota → sus columnas ``[primera, última + 1)``."""
TERRACE_ROWS = 12


def terraces() -> tuple[Any, Any]:
    """Tres bermas en terrazas de oeste a este, de 12 filas (inventadas): la rejilla de bermas y la superficie."""
    surface = np.tile(np.array(TERRACE_PROFILE, dtype=np.float64), (TERRACE_ROWS, 1))
    berm = np.full(surface.shape, NAN)
    for level, (first, stop) in TERRACE_BERMS.items():
        berm[:, first:stop] = level
    return rasters(berm, surface)


def by_level(found: Any) -> dict[tuple[float, str], Any]:
    lines = {(line.level_m, line.kind): line for line in found.lines}
    assert len(lines) == len(found.lines), "dos líneas de la misma cota y tipo"
    return lines


class FromBermGridTest(unittest.TestCase):
    def test_crests_and_toes_of_terraces_at_the_level_of_their_berm(self) -> None:
        """RF-028-16, A6: en las terrazas, la berma de abajo da su pie (el borde hacia la cara que sube), la del medio su cabeza (hacia la
        cara que baja) y su pie, y la de arriba su cabeza y su pie (hacia el terreno). Cada línea va por el borde entre la última celda de
        su berma y la primera de fuera, a lo largo de toda la rejilla (un vértice por fila), con **todos** sus vértices a la cota de la
        berma; los bordes contra el exterior de la rejilla no son roturas."""
        found = breaklines.from_berm_grid(*terraces())
        lines = by_level(found)
        self.assertEqual(sorted(lines), [(1287.4, "toe"), (1295.4, "crest"), (1295.4, "toe"), (1303.4, "crest"), (1303.4, "toe")])
        edges = {(1287.4, "toe"): 8.0, (1295.4, "crest"): 10.0, (1295.4, "toe"): 18.0, (1303.4, "crest"): 20.0, (1303.4, "toe"): 26.0}
        rows_y = Y0 + TERRACE_ROWS - 0.5 - np.arange(TERRACE_ROWS)
        for key, x in edges.items():
            line = lines[key]
            with self.subTest(level=key[0], kind=key[1]):
                self.assertTrue(bool(np.all(line.xyz[:, 0] == X0 + x)))
                self.assertEqual(sorted(line.xyz[:, 1].tolist()), sorted(rows_y.tolist()))
                self.assertTrue(bool(np.all(line.xyz[:, 2] == key[0])))
                self.assertAlmostEqual(line.length_m, TERRACE_ROWS - 1.0, delta=1e-9)
        self.assertEqual(dict(found.discarded), {})

    def test_no_line_where_there_is_no_berm_even_at_a_multiple_of_5(self) -> None:
        """RF-028-16: la celda de cara a 1 290 m y las dos llanas a 1 300 m (múltiplos de 5, pero sin berma) no dan ninguna
        rotura; las cotas de las líneas son solo las de las bermas."""
        found = breaklines.from_berm_grid(*terraces())
        self.assertEqual({line.level_m for line in found.lines}, set(TERRACE_BERMS))
        for line in found.lines:
            remainder = np.abs(line.xyz[:, 2] - 5.0 * np.round(line.xyz[:, 2] / 5.0))
            self.assertGreater(float(remainder.min()), 1e-3)

    def test_the_bench_height_is_the_difference_with_the_contiguous_berm(self) -> None:
        """RF-028-16, A6: la altura de banco es la diferencia con la berma contigua que se encuentra cruzando la cara (8 m entre las tres
        bermas, también a través de las celdas llanas a 1 300 m); el pie de la berma de arriba, sin berma encima, no tiene altura. El banco
        cuenta las cotas de berma desde abajo: el pie de la *i*-ésima es del banco *i* y su cabeza, del *i* − 1."""
        lines = by_level(breaklines.from_berm_grid(*terraces()))
        expected = {(1287.4, "toe"): (8.0, 0), (1295.4, "crest"): (8.0, 0), (1295.4, "toe"): (8.0, 1), (1303.4, "crest"): (8.0, 1),
                    (1303.4, "toe"): (None, 2)}
        self.assertEqual({key: (line.bench_height_m, line.bench) for key, line in lines.items()}, expected)
        for line in lines.values():
            self.assertIsNone(line.gradient_pct)

    def test_a_closed_floor_gives_a_closed_toe(self) -> None:
        """RF-028-16, A6: un fondo de 3 × 3 celdas rodeado de celdas más altas da **un** pie cerrado (su primer vértice repetido al final)
        con un vértice por cada borde entre una celda de dentro y una de fuera; la berma de abajo no tiene cabeza, ni berma encima: sin
        altura y del banco 0. Sin la escalera de las celdas (T38), sus esquinas se redondean: ningún vértice a más de media diagonal de celda
        de su punto medio y más corto que el contorno por los puntos medios (4 · 2 m más 4 esquinas de √0,5 m), pero no menos que sus
        tramos rectos (8 m)."""
        surface = np.full((9, 9), 1290.3)
        surface[3:6, 3:6] = 1287.4
        berm = np.where(surface == 1287.4, 1287.4, NAN)
        found = breaklines.from_berm_grid(*rasters(berm, surface))
        (line,) = found.lines
        self.assertEqual((line.kind, line.level_m, line.bench_height_m, line.bench), ("toe", 1287.4, None, 0))
        self.assertEqual(line.xyz[0].tolist(), line.xyz[-1].tolist())
        self.assertEqual(len(line.xyz), 13)
        self.assertLess(line.length_m, 8.0 + 4.0 * np.sqrt(0.5))
        self.assertGreater(line.length_m, 8.0)
        self.assertTrue(bool(np.all(line.xyz[:, 2] == 1287.4)))
        middles = np.array([(3.0, y) for y in (3.5, 4.5, 5.5)] + [(6.0, y) for y in (3.5, 4.5, 5.5)] + [(x, 3.0) for x in (3.5, 4.5, 5.5)]
                           + [(x, 6.0) for x in (3.5, 4.5, 5.5)])
        xy = line.xyz[:, :2] - (X0, Y0)
        gap = np.hypot(xy[:, None, 0] - middles[None, :, 0], xy[:, None, 1] - middles[None, :, 1]).min(axis=1)
        self.assertLessEqual(float(gap.max()), 0.5 * math.sqrt(2.0))

    def test_two_berms_side_by_side_and_two_regions_at_one_level(self) -> None:
        """A6: dos bermas pegadas a distinta cota (sin cara entre ellas) dan el pie de la de abajo y la cabeza de la de arriba en el mismo
        borde, con la altura entre las dos (7,3 m); dos regiones sueltas a la misma cota dan cada una sus líneas."""
        surface = np.full((6, 12), 1280.1)
        surface[:, 4:8] = 1294.7
        surface[:, 0:4] = 1287.4
        surface[:, 9:12] = 1287.4
        surface[:, 8] = 1290.9
        berm = np.where(np.isin(surface, (1287.4, 1294.7)), surface, NAN)
        found = breaklines.from_berm_grid(*rasters(berm, surface))
        summary = sorted((line.level_m, line.kind, float(line.xyz[0, 0] - X0), line.bench_height_m) for line in found.lines)
        self.assertEqual(summary, [(1287.4, "toe", 4.0, 7.3), (1287.4, "toe", 9.0, 7.3), (1294.7, "crest", 4.0, 7.3), (1294.7, "crest", 8.0, 7.3)])

    def test_a_lone_point_is_counted_and_not_drawn(self) -> None:
        """A6, plan §5.3: un borde de berma de un solo vértice (una berma de dos celdas con una sola vecina más baja y el resto sin dato) no
        se puede dibujar: se cuenta con su motivo, ``berm_edge_point``."""
        surface = np.full((5, 6), NAN)
        surface[2, 2:4] = 1287.4
        surface[2, 4] = 1280.0
        berm = np.where(surface == 1287.4, 1287.4, NAN)
        found = breaklines.from_berm_grid(*rasters(berm, surface))
        self.assertEqual(found.lines, ())
        self.assertEqual(dict(found.discarded), {"berm_edge_point": 1})
        self.assertEqual(breaklines.discard_text("berm_edge_point"), "borde de berma de un solo punto")

    def test_without_berms_there_is_nothing(self) -> None:
        """Una rejilla de bermas sin ninguna berma no da nada (ni descarta nada)."""
        surface = np.full((4, 4), 1287.4)
        found = breaklines.from_berm_grid(*rasters(np.full((4, 4), NAN), surface))
        self.assertEqual((found.lines, dict(found.discarded)), ((), {}))

    def test_what_is_not_a_berm_grid_of_that_surface_is_a_program_error(self) -> None:
        """Errores del programa: algo que no es un ``Raster`` (``TypeError``), dos rejillas distintas, o una berma donde la superficie no
        tiene esa cota (``ValueError``: no es la rejilla de bermas de esa superficie)."""
        berm, surface = terraces()
        with self.assertRaises(TypeError):
            breaklines.from_berm_grid(berm.values, surface)
        other = dfx.raster(dfx.grid_from(TERRACE_ROWS, len(TERRACE_PROFILE), 2.0, west=X0, south=Y0), surface.values)
        with self.assertRaises(ValueError):
            breaklines.from_berm_grid(berm, other)
        lifted = dfx.raster(surface.grid, surface.values + 0.5)
        with self.assertRaises(ValueError):
            breaklines.from_berm_grid(berm, lifted)

    def test_the_inputs_are_not_modified(self) -> None:
        berm, surface = terraces()
        before = (berm.values.tobytes(), surface.values.tobytes())
        breaklines.from_berm_grid(berm, surface)
        self.assertEqual((berm.values.tobytes(), surface.values.tobytes()), before)


SLOPED_LEVEL = 1295.4
"""La cota de la berma del medio de los bancos oblicuos (inventada): una berma a 1 287,4 m debajo y otra a 1 303,4 m encima."""
SLOPED_HEIGHT = 8.0
SLOPED_FACE = math.tan(math.radians(65.0))
"""La pendiente de las caras de los bancos oblicuos (65°, en m/m)."""
SLOPED_WIDTH = 10.0
"""La anchura de la berma del medio (m)."""


def benches(distance: np.ndarray) -> np.ndarray:
    """La cota de tres bermas escalonadas en función de ``distance`` (m, en planta; positiva hacia donde baja): la del medio a
    :data:`SLOPED_LEVEL` entre −:data:`SLOPED_WIDTH` y 0, una cara de 65° a cada lado y las bermas de 8 m más abajo y más arriba."""
    return np.where(distance > 0.0, np.maximum(SLOPED_LEVEL - SLOPED_HEIGHT, SLOPED_LEVEL - SLOPED_FACE * distance),
                    np.where(distance < -SLOPED_WIDTH, np.minimum(SLOPED_LEVEL + SLOPED_HEIGHT, SLOPED_LEVEL + SLOPED_FACE * (-SLOPED_WIDTH - distance)),
                             SLOPED_LEVEL))


def analytic_offsets() -> dict[tuple[float, str], float]:
    """Dónde están de verdad, en la distancia de :func:`benches`, la cabeza y el pie de cada berma: (cota, tipo) → distancia."""
    run = SLOPED_HEIGHT / SLOPED_FACE
    return {(SLOPED_LEVEL - SLOPED_HEIGHT, "toe"): run, (SLOPED_LEVEL, "crest"): 0.0, (SLOPED_LEVEL, "toe"): -SLOPED_WIDTH,
            (SLOPED_LEVEL + SLOPED_HEIGHT, "crest"): -SLOPED_WIDTH - run}


def sloped_rasters(distance_of: Any, size: int) -> tuple[Any, Any]:
    """La rejilla de bermas (las celdas exactamente a una de las tres cotas) y la superficie de :func:`benches` en ``size`` × ``size`` celdas
    de 1 m, con ``distance_of(x, y)`` (x, y desde la esquina suroeste) la distancia de cada centro."""
    grid = dfx.grid_from(size, size, 1.0, west=X0, south=Y0)
    x, y = dfx.centers(grid)
    surface = benches(distance_of(x, y))
    levels = (SLOPED_LEVEL - SLOPED_HEIGHT, SLOPED_LEVEL, SLOPED_LEVEL + SLOPED_HEIGHT)
    return dfx.raster(grid, np.where(np.isin(surface, levels), surface, NAN)), dfx.raster(grid, surface)


STRAIGHT_SIZE = 90
STRAIGHT_ANGLE = math.radians(30.0)
"""El rumbo del borde recto de las bermas: 30° desde el este."""
STRAIGHT_NORMAL = (-math.sin(STRAIGHT_ANGLE), math.cos(STRAIGHT_ANGLE))


def straight_distance(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """La distancia a la recta a 30° por el centro de la rejilla de los bancos rectos, positiva hacia el norte."""
    half = STRAIGHT_SIZE / 2.0
    return (x - half) * STRAIGHT_NORMAL[0] + (y - half) * STRAIGHT_NORMAL[1]


CIRCLE_SIZE = 130
CIRCLE_RADIUS = 40.0
CIRCLE_CENTER = (65.3, 64.8)
"""El centro de los bancos circulares (desde la esquina suroeste; fuera de un centro o una esquina de celda)."""


def circle_distance(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """La distancia al círculo de 40 m de radio de los bancos circulares, positiva hacia dentro (el fondo está en el centro)."""
    return CIRCLE_RADIUS - np.hypot(x - CIRCLE_CENTER[0], y - CIRCLE_CENTER[1])


class WithoutCellTeethTest(unittest.TestCase):
    """T38 (RF-028-16; CE-028-06): las cabezas y los pies de la rejilla de bermas **sin los dientes de las celdas**. Un borde oblicuo trazado
    sobre la indicadora de las celdas sigue su escalera: se aparta de la recta hasta ≈ 0,43 celdas y sale ≈ 5–7 % más largo que la línea
    real. Con una berma de borde recto a 30° y otra circular de 40 m de radio en celdas de 1 m (inventadas), con caras de 65°: la longitud
    de cada cabeza y cada pie, como mucho un 1 % más que la analítica; cada vértice, a no más de media celda de ella y de media diagonal de
    celda del borde entre una celda de su berma y una de fuera; Z = la cota de la berma bit a bit."""

    def check(self, found: Any, offset_of: Any, analytic_length: Any) -> None:
        wanted = analytic_offsets()
        keys = [(line.level_m, line.kind) for line in found.lines]
        self.assertEqual(sorted(keys), sorted(wanted))  # una línea por cabeza y por pie, y nada más
        lines = dict(zip(keys, found.lines, strict=True))
        for key, line in sorted(lines.items()):
            with self.subTest(level=key[0], kind=key[1]):
                xy = line.xyz[:, :2] - (X0, Y0)
                self.assertTrue(bool(np.all(line.xyz[:, 2] == key[0])))
                self.assertLessEqual(float(np.abs(offset_of(xy[:, 0], xy[:, 1]) - wanted[key]).max()), 0.5)
                ratio = line.length_m / analytic_length(xy, wanted[key])
                self.assertLessEqual(ratio, 1.01)
                self.assertGreaterEqual(ratio, 0.99)

    def check_reach(self, found: Any, berms: Any) -> None:
        """Ningún vértice a más de media diagonal de celda del borde de celdas de su berma (de donde lo pone el trazado por celdas)."""
        values = berms.values
        level_of = np.where(np.isfinite(values), values, -1.0)
        x, y = dfx.centers(berms.grid)
        for line in found.lines:
            here = level_of == line.level_m
            middles = []
            for axis in (0, 1):
                inside = here[:, :-1] & ~here[:, 1:] | ~here[:, :-1] & here[:, 1:] if axis == 1 else here[:-1, :] & ~here[1:, :] | ~here[:-1, :] & here[1:, :]
                cx = (x[:, :-1] + x[:, 1:]) / 2.0 if axis == 1 else (x[:-1, :] + x[1:, :]) / 2.0
                cy = (y[:, :-1] + y[:, 1:]) / 2.0 if axis == 1 else (y[:-1, :] + y[1:, :]) / 2.0
                middles.append(np.column_stack([cx[inside], cy[inside]]))
            edge = np.concatenate(middles)
            xy = line.xyz[:, :2] - (X0, Y0)
            gap = np.hypot(xy[:, None, 0] - edge[None, :, 0], xy[:, None, 1] - edge[None, :, 1]).min(axis=1)
            self.assertLessEqual(float(gap.max()), 0.5 * math.sqrt(2.0) + 1e-9)

    def test_a_straight_berm_edge_at_30_degrees(self) -> None:
        """RF-028-16: la berma de borde recto a 30°: sus cabezas y pies de borde a borde de la rejilla, con la longitud de la recta entre
        sus extremos (hoy, +7,4 %)."""
        berms, surface = sloped_rasters(straight_distance, STRAIGHT_SIZE)
        found = breaklines.from_berm_grid(berms, surface)

        def length(xy: np.ndarray, _offset: float) -> float:
            along = xy[:, 0] * math.cos(STRAIGHT_ANGLE) + xy[:, 1] * math.sin(STRAIGHT_ANGLE)
            return float(along.max() - along.min())

        self.check(found, straight_distance, length)
        self.check_reach(found, berms)

    def test_a_circular_berm_of_40_m(self) -> None:
        """RF-028-16: el fondo circular: la cabeza de la berma del medio es el círculo de 40 m de radio, cerrado, y las demás, los círculos
        concéntricos a su distancia (hoy, +5,5 %)."""
        berms, surface = sloped_rasters(circle_distance, CIRCLE_SIZE)
        found = breaklines.from_berm_grid(berms, surface)
        for line in found.lines:
            self.assertEqual(line.xyz[0].tolist(), line.xyz[-1].tolist())
        self.check(found, circle_distance, lambda _xy, offset: 2.0 * math.pi * (CIRCLE_RADIUS - offset))
        self.check_reach(found, berms)


START_BAND = slice(20, 26)
"""Las columnas de la berma de arriba de las terrazas (1 303,4 m), que en :func:`terrace_design` **no se mueven**: la partida ya estaba
ahí."""
MOVED_M = 0.02
"""El espesor mínimo con que una celda tiene movimiento (el de la 012)."""


def terrace_design() -> tuple[Any, np.ndarray]:
    """Las terrazas como la superficie de un escalonado calculado (sin su rejilla de bermas) y su partida: 2 m por encima en todas las
    celdas salvo las de la berma de arriba (:data:`START_BAND`), donde ya estaba."""
    _berm, surface = terraces()
    start = surface.values + 2.0
    start[:, START_BAND] = surface.values[:, START_BAND]
    return surface, start


def hand_berm_grid(surface: Any, levels: dict[float, tuple[int, int]], rows: slice = slice(None)) -> Any:
    """La rejilla de cotas de berma hecha a mano: la cota de la superficie en las columnas de ``levels`` (en sus filas ``rows``), ``NaN``
    fuera."""
    berm = np.full(surface.values.shape, NAN)
    for first, stop in levels.values():
        berm[rows, first:stop] = surface.values[rows, first:stop]
    return dfx.raster(surface.grid, berm)


class ProfileBermGridTest(unittest.TestCase):
    """T36 (RF-028-16): la rejilla de cotas de berma de una superficie escalonada **calculada al vuelo** con el perfil y el ancla
    registrados (``profile_berm_grid``, con ``design.berms.berms_steps`` de la 013, RF-013-28): la de una cantera de la 014, que no guarda
    ``des_brm_``."""

    def test_the_berms_of_the_profile_with_movement_and_nothing_else(self) -> None:
        """RF-028-16, RF-013-28: con bancos de 8 m anclados a 1 287,4 m, las bermas son las celdas planas a 1 287,4 y 1 295,4 m que se
        mueven; la de 1 303,4 m está a una cota de anclaje pero no se mueve (la partida ya estaba ahí: no es una berma del diseño) y las dos
        celdas llanas a 1 300 m no están a una cota de anclaje: ninguna de las dos es berma. Sus roturas son las de esa rejilla hecha a
        mano, bit a bit."""
        surface, start = terrace_design()
        found = breaklines.profile_berm_grid(surface, start, 8.0, 1287.4, MOVED_M)
        wanted = hand_berm_grid(surface, {1287.4: (0, 8), 1295.4: (10, 18)})
        self.assertTrue(found.grid.same_geometry(surface.grid))
        self.assertTrue(np.array_equal(found.values, wanted.values, equal_nan=True))
        lines = breaklines.from_berm_grid(found, surface)
        self.assertEqual([(line.kind, line.level_m, line.xyz.tobytes()) for line in lines.lines],
                         [(line.kind, line.level_m, line.xyz.tobytes()) for line in breaklines.from_berm_grid(wanted, surface).lines])
        self.assertEqual({line.level_m for line in lines.lines}, {1287.4, 1295.4})

    def test_the_profile_and_the_anchor_cell_by_cell(self) -> None:
        """RF-013-28 (el perfil de cada sector y la rejilla de anclas): con la altura y el ancla como mapas por celda, las filas del sur
        ancladas a 1 287,9 m no tienen bermas a 1 287,4 ni a 1 295,4 m; las del norte, sí."""
        surface, start = terrace_design()
        anchor = np.full(surface.values.shape, 1287.4)
        anchor[6:, :] = 1287.9
        found = breaklines.profile_berm_grid(surface, start, np.full(surface.values.shape, 8.0), anchor, MOVED_M)
        wanted = hand_berm_grid(surface, {1287.4: (0, 8), 1295.4: (10, 18)}, slice(0, 6))
        self.assertTrue(np.array_equal(found.values, wanted.values, equal_nan=True))

    def test_errors_and_the_inputs_are_not_modified(self) -> None:
        """Errores del programa: una superficie que no es un ``Raster`` (``TypeError``) o una partida de otra forma (``ValueError``); las
        entradas no se modifican."""
        surface, start = terrace_design()
        before = (surface.values.tobytes(), start.tobytes())
        breaklines.profile_berm_grid(surface, start, 8.0, 1287.4, MOVED_M)
        self.assertEqual((surface.values.tobytes(), start.tobytes()), before)
        with self.assertRaises(TypeError):
            breaklines.profile_berm_grid(surface.values, start, 8.0, 1287.4, MOVED_M)
        with self.assertRaises(ValueError):
            breaklines.profile_berm_grid(surface, start[:, :-1], 8.0, 1287.4, MOVED_M)


class DeclarationsTest(unittest.TestCase):
    def test_the_source_of_the_berms(self) -> None:
        """Plan §5.3 (T17): la fuente de las bermas va detrás de la de la corta; los ajustes la aceptan, y las entradas llevan la rejilla de
        cotas de berma con su papel (el de su familia, ``berms``)."""
        self.assertEqual(breaklines.SOURCES[:2], ("pit", "berms"))  # las pistas, detrás (T18)
        self.assertEqual(breaklines.SOURCE_BERMS, "berms")
        settings = breaklines.breakline_settings("Bancos", "des_srf_bancos", sources=["berms"])
        self.assertEqual(settings, {"name": "Bancos", "surface": "des_srf_bancos", "sources": ["berms"], "pits": [], "roads": []})
        both = breaklines.breakline_settings("Bancos", "des_srf_bancos", sources=["berms", "pit"], pits=["PIT-001"])
        self.assertEqual(both["sources"], ["pit", "berms"])
        uses = breaklines.breakline_inputs("des_srf_bancos", berms="des_brm_bancos")
        self.assertEqual([(use.item, use.role, use.frozen) for use in uses],
                         [("des_srf_bancos", "surface", None), ("des_brm_bancos", provenance.FAMILIES_BY_CODE[provenance.BERMS_GRID].role, None)])
        self.assertEqual(breaklines.discard_text("berms_not_live"), "rejilla de cotas de berma descartada o sin calcular")

    def test_what_defines_the_benching_of_a_quarry(self) -> None:
        """T36 (RF-028-16, RF-008-24): de una superficie de una cantera de la 014, las roturas consumen además lo que define su escalonado
        y que leen al vuelo: la superficie de partida (``start_surface``: qué celdas se mueven), la rejilla de anclas del lado con el ancla
        en rejilla (``anchors``), los fondos y los corredores del lado anclado «al fondo de cada muro» y la tabla de los sectores si está
        registrada (el perfil de cada celda); el perfil y el ancla anotados van en la propia superficie (si cambian, la cantera se
        recalcula y la superficie cambia)."""
        request = model.QuarryRequest(
            name="Cantera Q", start="gis_dtm_partida", final=model.QuarrySide("p1", anchor="grid", anchor_grid="gis_dtm_anclas"),
            exploitation=model.QuarrySide("p2", {"sector_2": "p1"}, anchor="nearest_floor"),
            floors=model.LayerField("gis_fea_fondos", "cota"),
            corridors=model.CorridorFields("gis_fea_corredores", "ancho", level_field="cota"))
        values = {"res.verify.min_thickness_m": 0.02}
        final = breaklines.QuarryBenching("des_fin_cantera_q", request, model.Surface.FINAL, values)
        exploitation = breaklines.QuarryBenching("des_exp_cantera_q", request, model.Surface.EXPLOITATION, values)
        self.assertEqual([(use.item, use.role) for use in final.uses()],
                         [("gis_dtm_partida", "start_surface"), ("gis_dtm_anclas", "anchors")])
        self.assertEqual([(use.item, use.role) for use in exploitation.uses(("core_sector", "core_untouchable_search"))],
                         [("gis_dtm_partida", "start_surface"), ("gis_fea_fondos", "floors_layer"), ("gis_fea_corredores", "corridors_layer"),
                          ("core_sector", "sectors")])
        uses = breaklines.breakline_inputs("des_fin_cantera_q", benching=final.uses())
        self.assertEqual([(use.item, use.role) for use in uses],
                         [("des_fin_cantera_q", "surface"), ("gis_dtm_partida", "start_surface"), ("gis_dtm_anclas", "anchors")])

    def test_the_rejection_without_registered_benching(self) -> None:
        """RF-028-17: el rechazo dice por qué (sin escalonado registrado: ni rejilla de cotas de berma ni corta), que nunca se deducen bermas
        de las curvas, qué superficies de la versión lo tienen y que sus curvas y sus bordes sí se pueden pedir; en los dos idiomas."""
        message = messages.MESSAGES["des.breaklines_no_benching"]
        self.assertEqual(message.severity, "error")
        error = messages.DesignError("des.breaklines_no_benching", obj="Líneas de rotura «Terreno»", field="superficie", value="gis_dtm_terreno",
                                     version="V01", others="des_srf_bancos", others_en="des_srf_bancos")
        for piece in ("gis_dtm_terreno", "V01", "des_srf_bancos", "curvas", "bordes", "escalonado registrado"):
            self.assertIn(piece, error.text)
        none = messages.DesignError("des.breaklines_no_benching", obj="Líneas de rotura «Terreno»", field="superficie", value="gis_dtm_terreno",
                                    version="V01", others="ninguna", others_en="none")
        self.assertIn("ninguna", none.text)
        self.assertIn("none", none.text_in("en"))
        self.assertNotIn("ninguna", none.text_in("en"))


if __name__ == "__main__":
    unittest.main()
