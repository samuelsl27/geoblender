# SPDX-License-Identifier: GPL-3.0-or-later
"""Los bordes de una superficie de diseño (spec 028, T19; HU-028-3; RF-028-17, RF-028-18; plan 028 §5.4 A8).

``design.breaklines.edges(design, terrain, platforms)`` da las líneas de cota variable donde la superficie de diseño se separa del terreno
del que parte y el contorno de cada plataforma:

- *marching squares* sobre la diferencia diseño − terreno con una **tolerancia de 1 mm**: el límite de lo que baja (más de 1 mm por debajo
  del terreno) es ``edge_cut`` y el de lo que sube, ``edge_fill``; cada vértice, a medio camino entre una celda que se mueve y una que no
  (a ≤ media celda del borde verdadero), con **la Z del diseño** en ese punto; el borde de excavación es el contorno entero de la zona de
  desmonte y el de relleno, el de la de terraplén: el tramo en que una toca a la otra (donde el diseño corta el terreno) sale **en los dos**,
  con los mismos vértices (T39);
- cada anillo del contorno de una plataforma (las huellas de la capa de entidades de la 015) es un ``platform`` con la Z del diseño en sus
  vértices; un tramo fuera de la superficie no se dibuja y se cuenta (``platform_outside``);
- todas de cota variable (sin ``level_m``), sin banco y con su longitud en planta.

Sin proyecto: superficies sintéticas inventadas en coordenadas absolutas. La operación con un proyecto (el terreno de partida de una
superficie de una plataforma de la 015 y la capa de entidades) está en ``milestone_breaklines_edges.py`` (hito).
"""

from __future__ import annotations

import math
import unittest
from typing import Any

import numpy as np

from tests.support import design_fixtures as dfx
from tests.support.package import import_geoblender

breaklines = import_geoblender("design.breaklines")
provenance = import_geoblender("design.provenance")
raster_mod = import_geoblender("gis.raster")

X0, Y0 = 431_270.0, 4_512_930.0
"""La esquina suroeste de la rejilla de los casos (absolutas, inventadas)."""
CELLS = 100
CUT_CENTRE, CUT_R, CUT_DEPTH = (30.4, 40.7), 12.3, 2.0
"""La excavación: un hoyo de paredes verticales, 2 m por debajo del terreno, en un círculo de 12,3 m de radio (locales; inventados)."""
FILL_CENTRE, FILL_R, FILL_LIFT = (70.2, 62.9), 9.6, 1.5
"""El relleno: un montón de paredes verticales, 1,5 m por encima del terreno, en un círculo de 9,6 m de radio (inventados)."""
NOISE_M = 0.0004
"""Lo que el diseño se aparta del terreno fuera de la excavación y del relleno: por debajo de la tolerancia de 1 mm, no es un borde."""
PLANE_EDGE_X = 50.3
"""Donde el plano de diseño menos inclinado corta el terreno (local): x = 50,3 m."""


def terrain_z(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """El terreno inclinado: sube un 10 % hacia el este y un 5 % hacia el norte (x e y absolutas)."""
    return 300.0 + 0.10 * (x - X0) + 0.05 * (y - Y0)


def grid() -> Any:
    return dfx.grid_from(CELLS, CELLS, 1.0, west=X0, south=Y0)


def surfaces(design: Any) -> tuple[Any, Any]:
    """El diseño (``design``: una función de los centros absolutos y del terreno en ellos) y el terreno como ``Raster`` de la rejilla."""
    found = grid()
    x, y = found.centers()
    ground = terrain_z(x, y)
    return dfx.raster(found, np.asarray(design(x, y, ground), dtype=np.float64)), dfx.raster(found, ground)


def inside(x: np.ndarray, y: np.ndarray, centre: tuple[float, float], radius: float) -> np.ndarray:
    return np.hypot(x - (X0 + centre[0]), y - (Y0 + centre[1])) < radius


def cut_and_fill(x: np.ndarray, y: np.ndarray, ground: np.ndarray) -> np.ndarray:
    """La excavación y el relleno sobre el terreno inclinado, y el resto a menos de 1 mm de él."""
    found = ground + NOISE_M * np.where((np.arange(x.size).reshape(x.shape) % 2) == 0, 1.0, -1.0)
    found = np.where(inside(x, y, CUT_CENTRE, CUT_R), ground - CUT_DEPTH, found)
    return np.where(inside(x, y, FILL_CENTRE, FILL_R), ground + FILL_LIFT, found)


def distance_to_circle(xy: np.ndarray, centre: tuple[float, float], radius: float) -> np.ndarray:
    return np.abs(np.hypot(xy[:, 0] - (X0 + centre[0]), xy[:, 1] - (Y0 + centre[1])) - radius)


def plan_length(xyz: np.ndarray) -> float:
    return float(np.hypot(*np.diff(xyz[:, :2], axis=0).T).sum())


class EdgesTest(unittest.TestCase):
    def test_a_cut_and_a_fill_on_an_inclined_terrain(self) -> None:
        """RF-028-18, A8: una excavación y un relleno de forma conocida (dos círculos) sobre el terreno inclinado dan un anillo cada uno,
        ``edge_cut`` y ``edge_fill``, con todos sus vértices a ≤ media celda del círculo, la Z del diseño en cada vértice (la bilineal de
        la rejilla), sin cota, sin banco y con su longitud en planta (la de un círculo, algo más larga por los escalones); lo que se aparta
        menos de 1 mm no es un borde."""
        design, terrain = surfaces(cut_and_fill)
        found = breaklines.edges(design, terrain)
        self.assertEqual([line.kind for line in found.lines], ["edge_cut", "edge_fill"])
        self.assertEqual(dict(found.discarded), {})
        for line, (centre, radius) in zip(found.lines, ((CUT_CENTRE, CUT_R), (FILL_CENTRE, FILL_R)), strict=True):
            with self.subTest(kind=line.kind):
                self.assertTrue(np.array_equal(line.xyz[0], line.xyz[-1]), "un anillo cerrado")
                self.assertLessEqual(float(distance_to_circle(line.xyz, centre, radius).max()), 0.5)
                np.testing.assert_allclose(line.xyz[:, 2], raster_mod.sample(design, line.xyz[:, :2]), rtol=0.0, atol=1e-9)
                self.assertEqual((line.level_m, line.bench_height_m, line.bench, line.gradient_pct), (None, None, None, None))
                self.assertEqual(line.length_m, plan_length(line.xyz))
                self.assertGreater(line.length_m, 2.0 * math.pi * radius)
                self.assertLess(line.length_m, 1.1 * 2.0 * math.pi * radius)

    def test_b_a_sloped_design_that_meets_the_terrain(self) -> None:
        """A8: un plano de diseño menos inclinado que el terreno lo corta en x = 50,3 m: el borde de excavación es una línea abierta de
        borde a borde de la rejilla con todos sus vértices a ≤ media celda de ella y la Z del diseño."""
        design, terrain = surfaces(lambda x, y, ground: np.minimum(ground, 300.0 + 0.10 * PLANE_EDGE_X + 0.02 * (x - X0 - PLANE_EDGE_X)
                                                                     + 0.05 * (y - Y0)))
        found = breaklines.edges(design, terrain)
        (line,) = found.lines
        self.assertEqual(line.kind, "edge_cut")
        self.assertFalse(np.array_equal(line.xyz[0], line.xyz[-1]))
        self.assertLessEqual(float(np.abs(line.xyz[:, 0] - (X0 + PLANE_EDGE_X)).max()), 0.5)
        self.assertEqual(len(line.xyz), CELLS)
        np.testing.assert_allclose(line.xyz[:, 2], raster_mod.sample(design, line.xyz[:, :2]), rtol=0.0, atol=1e-9)
        self.assertAlmostEqual(line.length_m, CELLS - 1.0, places=9)

    def test_c_the_way_from_cut_to_fill_is_in_both_edges(self) -> None:
        """RF-028-18, A8 (T39): una explanada horizontal a 304,03 m sobre el terreno inclinado (40 × 20 m) es de terraplén al oeste de
        x = 40,3 m (donde el diseño corta el terreno) y de desmonte al este. Cada zona da **un anillo cerrado** (``edge_cut`` y ``edge_fill``):
        su contorno entero, también el tramo en que toca a la otra, que sale en los dos con los mismos vértices, a ≤ media celda de la recta
        x = 40,3 m y con la Z del diseño; su longitud cuenta en los dos, y nada se descarta."""
        crossing = 40.3

        def platform(x: np.ndarray, y: np.ndarray, ground: np.ndarray) -> np.ndarray:
            box = (x > X0 + 20.0) & (x < X0 + 60.0) & (y > Y0 + 30.0) & (y < Y0 + 50.0)
            return np.where(box, 300.0 + 0.10 * crossing + 0.05 * (y - Y0), ground)

        design, terrain = surfaces(platform)
        found = breaklines.edges(design, terrain)
        self.assertEqual([line.kind for line in found.lines], ["edge_cut", "edge_fill"])
        self.assertEqual(dict(found.discarded), {})
        cut, fill = found.lines
        shared = {row.tobytes() for row in cut.xyz[:, :2]} & {row.tobytes() for row in fill.xyz[:, :2]}
        self.assertEqual(len(shared), 20, "el tramo de paso: un vértice por fila de celdas de la explanada")
        for line, (west, east) in ((cut, (crossing, 60.0)), (fill, (20.0, crossing))):
            with self.subTest(kind=line.kind):
                self.assertTrue(np.array_equal(line.xyz[0], line.xyz[-1]), "un anillo cerrado")
                np.testing.assert_allclose(line.xyz[:, 2], raster_mod.sample(design, line.xyz[:, :2]), rtol=0.0, atol=1e-9)
                self.assertEqual((line.level_m, line.bench_height_m, line.bench, line.gradient_pct), (None, None, None, None))
                self.assertAlmostEqual(line.length_m, plan_length(line.xyz), places=9)
                local = line.xyz[:, :2] - (X0, Y0)
                self.assertGreaterEqual(float(local[:, 0].min()), west - 0.5)
                self.assertLessEqual(float(local[:, 0].max()), east + 0.5)
                on_way = np.array([row.tobytes() in shared for row in line.xyz[:, :2]])
                self.assertLessEqual(float(np.abs(local[on_way, 0] - crossing).max()), 0.5)
                self.assertLessEqual(float(local[on_way, 1].min()), 31.0)
                self.assertGreaterEqual(float(local[on_way, 1].max()), 49.0)
                steps = np.hypot(*np.diff(line.xyz[:, :2], axis=0).T)
                way_length = float(steps[on_way[:-1] & on_way[1:]].sum())
                self.assertGreaterEqual(way_length, 19.0 - 1e-9, "el tramo de paso cuenta en la longitud de cada borde")
                width = (east - west)
                self.assertGreater(line.length_m, 2.0 * (width + 20.0) - 4.0)
                self.assertLess(line.length_m, 2.0 * (width + 20.0) + 2.0)

    def test_d_the_outline_of_a_platform(self) -> None:
        """RF-028-18: cada anillo de la huella de una plataforma (como los de la capa de entidades de la 015: un anillo cerrado por los
        bordes de las celdas) es un ``platform`` con la Z del diseño en cada vértice y su perímetro; un hueco de la huella, otro; un anillo
        que se sale de la superficie se corta y el tramo de fuera se cuenta."""
        design, _terrain = surfaces(cut_and_fill)
        outer = np.array([(10.0, 10.0), (25.0, 10.0), (25.0, 18.0), (10.0, 18.0), (10.0, 10.0)]) + (X0, Y0)
        hole = np.array([(14.0, 12.0), (14.0, 15.0), (17.0, 15.0), (17.0, 12.0), (14.0, 12.0)]) + (X0, Y0)
        found = breaklines.edges(design, None, (outer, hole))
        self.assertEqual([line.kind for line in found.lines], ["platform", "platform"])
        self.assertEqual(dict(found.discarded), {})
        for line, ring, perimeter in zip(found.lines, (outer, hole), (46.0, 12.0), strict=True):
            self.assertEqual(line.xyz[:, :2].tobytes(), ring.tobytes())
            np.testing.assert_allclose(line.xyz[:, 2], raster_mod.sample(design, ring), rtol=0.0, atol=1e-9)
            self.assertEqual(line.length_m, perimeter)
            self.assertEqual((line.level_m, line.bench), (None, None))
        beyond = np.array([(90.0, 20.0), (110.0, 20.0), (110.0, 30.0), (90.0, 30.0), (90.0, 20.0)]) + (X0, Y0)
        cut = breaklines.edges(design, None, (beyond,))
        (line,) = cut.lines
        self.assertEqual(dict(cut.discarded), {"platform_outside": 1})
        self.assertTrue(bool(np.all(line.xyz[:, 0] <= X0 + CELLS)))
        self.assertTrue(bool(np.all(np.isfinite(line.xyz[:, 2]))))

    def test_e_both_together_and_the_errors(self) -> None:
        """A8: con el terreno y las plataformas, primero los bordes y después los contornos; sin nada, nada. Un terreno de otra rejilla, o
        algo que no es un ``Raster`` o un anillo, es un error del programa. Las entradas no se modifican."""
        design, terrain = surfaces(cut_and_fill)
        before = (design.values.tobytes(), terrain.values.tobytes())
        ring = np.array([(10.0, 10.0), (25.0, 10.0), (25.0, 18.0), (10.0, 18.0), (10.0, 10.0)]) + (X0, Y0)
        found = breaklines.edges(design, terrain, (ring,))
        self.assertEqual([line.kind for line in found.lines], ["edge_cut", "edge_fill", "platform"])
        self.assertEqual((design.values.tobytes(), terrain.values.tobytes()), before)
        self.assertEqual(breaklines.edges(design).lines, ())
        other = dfx.raster(dfx.grid_from(CELLS, CELLS, 2.0, west=X0, south=Y0), np.zeros((CELLS, CELLS)))
        with self.assertRaises(ValueError):
            breaklines.edges(design, other)
        with self.assertRaises(TypeError):
            breaklines.edges(design.values, terrain)
        with self.assertRaises(ValueError):
            breaklines.edges(design, None, (np.zeros((2, 2)),))


class SourceTest(unittest.TestCase):
    def test_the_sources_of_the_edges(self) -> None:
        """Plan §5.3: los bordes y las plataformas son la cuarta y la quinta fuente, con sus motivos de descarte y su texto; las entradas
        llevan el terreno de partida (``start_surface``) y la capa de entidades (``entity_map``); el cálculo sin el proyecto las suma en su
        orden."""
        self.assertEqual(breaklines.SOURCES, ("pit", "berms", "roads", "edges", "platforms"))
        reasons = {"edges_without_terrain", "edge_point", "platform_discarded", "platform_outside", "platforms_not_live"}
        self.assertLessEqual(reasons, set(breaklines.DISCARD_REASONS))
        for reason in reasons:
            self.assertTrue(breaklines.discard_text(reason))
        self.assertNotIn("edge_cut_fill", breaklines.DISCARD_REASONS, "el paso de desmonte a terraplén es un borde de las dos zonas (T39)")
        uses = breaklines.breakline_inputs("des_psf_carga", terrain="gis_dtm_terreno", entity_layer="des_enl")
        self.assertEqual([(use.item, use.role) for use in uses],
                         [("des_psf_carga", provenance.SURFACE_ROLE), ("gis_dtm_terreno", breaklines.START_SURFACE_ROLE),
                          ("des_enl", provenance.ENTITY_MAP_ROLE)])
        design, terrain = surfaces(cut_and_fill)
        ring = np.array([(10.0, 10.0), (25.0, 10.0), (25.0, 18.0), (10.0, 18.0), (10.0, 10.0)]) + (X0, Y0)
        sources = breaklines.BreaklineSources(("edges", "platforms"), terrain="gis_dtm_terreno", platforms=(ring,))
        self.assertTrue(sources.needs_surface)
        found = breaklines.breaklines_from(sources, design, None, terrain)
        expected = breaklines.edges(design, terrain, (ring,))
        self.assertEqual([(line.kind, line.xyz.tobytes()) for line in found.lines], [(line.kind, line.xyz.tobytes()) for line in expected.lines])
        with self.assertRaises(ValueError):
            breaklines.breaklines_from(sources, design)


if __name__ == "__main__":
    unittest.main()
