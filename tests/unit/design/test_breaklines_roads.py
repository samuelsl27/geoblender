# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura de las pistas (spec 028, T18; HU-028-3; RF-028-16; plan 028 §5.4 A7 y §5.8, 2).

``design.breaklines.from_roads`` toma las pistas de la 017 como las da su capa de ejes (``design.road_layer.RoadLayerRow``: el eje por
estaciones con **la rasante en la Z** y la anchura de su calzada, ``width_m``) y la superficie de las roturas:

- cada pista da sus **dos bordes**, el eje desplazado en planta ± ``width_m``/2 (perpendicular a su dirección, como la banda de una
  rampa de la 032) con **la Z de la rasante en cada estación**, de cota variable y con su pendiente (%);
- cada vértice de un borde es ``ramp_toe`` (el pie del talud que sube: la superficie, una celda más allá del borde, está por encima de la
  rasante) o ``ramp_crest`` (la cabeza del que baja: por debajo); una pista que pasa de desmonte a terraplén da en ese borde un trozo de
  cada tipo; donde la superficie no se separa de la rasante (o no tiene dato) no hay rotura, y se cuenta;
- donde el desplazamiento **se cruza a sí mismo** (radios menores que la mitad de la anchura), el tramo se recorta en el cruce y se cuenta
  (``road_edge_crossed``).

Sin proyecto: pistas y superficies sintéticas (inventadas) en coordenadas absolutas.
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
road_layer = import_geoblender("design.road_layer")

X0, Y0 = 642_310.0, 4_398_150.0
"""La esquina suroeste de la rejilla de las pruebas (absolutas, inventadas)."""
CELLS = 120
WIDTH_M = 10.5
HALF_M = WIDTH_M / 2.0
GRADE = 0.05
TIGHT_R_M = 2.0
"""El radio de la curva cerrada: menor que la mitad de la anchura (5,25 m)."""


def surface(values: Any) -> Any:
    """``values`` (una función de los centros ``(x, y)`` absolutos, o un número) como superficie de :data:`CELLS` × :data:`CELLS` celdas de
    1 m con su esquina suroeste en (``X0``, ``Y0``)."""
    grid = dfx.grid_from(CELLS, CELLS, 1.0, west=X0, south=Y0)
    x, y = grid.centers()
    found = values(x, y) if callable(values) else np.full(grid.shape, float(values))
    return dfx.raster(grid, np.asarray(found, dtype=np.float64))


def road(points: Any, *, width: float | None = WIDTH_M, code: str = "RDW-001") -> Any:
    return road_layer.RoadLayerRow(code=code, name=f"Pista {code}", class_name="", state="current", profile="", points=points,
                                   width_m=width)


def straight() -> np.ndarray:
    """Una pista recta hacia el este a lo largo de la ladera, al 5 % (estaciones cada 2 m)."""
    x = X0 + np.arange(20.0, 101.0, 2.0)
    return np.column_stack([x, np.full(len(x), Y0 + 60.0), 512.3 + GRADE * (x - (X0 + 20.0))])


def hillside(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """La ladera que sube hacia el norte (30 %) y, como la pista, hacia el este (5 %)."""
    return 512.3 + GRADE * (x - (X0 + 20.0)) + 0.3 * (y - (Y0 + 60.0))


def tight_bend() -> np.ndarray:
    """Una pista que va al este, gira a la izquierda 90° con un radio de 2 m y sigue al norte, subiendo al 8 % (inventada)."""
    east = [(X0 + x, Y0 + 30.0) for x in np.arange(20.0, 60.0, 2.0)]
    arc = [(X0 + 60.0 + TIGHT_R_M * math.cos(a), Y0 + 32.0 + TIGHT_R_M * math.sin(a)) for a in np.radians(np.arange(-90.0, 1.0, 15.0))]
    north = [(X0 + 62.0, Y0 + y) for y in np.arange(34.0, 81.0, 2.0)]
    xy = np.array([*east, *arc, *north], dtype=np.float64)
    chain = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])
    return np.column_stack([xy, 400.0 + 0.08 * chain])


def left_edge(axis: np.ndarray, rows: slice) -> np.ndarray:
    """El borde izquierdo de las estaciones ``rows`` de un eje recto hacia el este (+y) o hacia el norte (−x)."""
    part = axis[rows]
    heading = np.diff(part[:, :2], axis=0)[0]
    heading = heading / np.hypot(*heading)
    return np.column_stack([part[:, :2] + HALF_M * np.array([-heading[1], heading[0]]), part[:, 2]])


def crossings(xy: np.ndarray) -> int:
    """Cuántos pares de tramos no contiguos de la polilínea ``xy`` se cortan."""
    found = 0
    for i in range(len(xy) - 1):
        for j in range(i + 2, len(xy) - 1):
            a0, a1, b0, b1 = xy[i], xy[i + 1], xy[j], xy[j + 1]
            r, s, q = a1 - a0, b1 - b0, b0 - a0
            denom = r[0] * s[1] - r[1] * s[0]
            if denom == 0.0:
                continue
            t = (q[0] * s[1] - q[1] * s[0]) / denom
            u = (q[0] * r[1] - q[1] * r[0]) / denom
            found += 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0
    return found


class StraightRoadTest(unittest.TestCase):
    def test_the_two_edges_at_half_the_width_with_the_gradient_of_the_axis(self) -> None:
        """RF-028-16, A7: una pista recta a media ladera da su pie (el borde del lado que sube, a la izquierda del eje hacia el este) y su
        cabeza (el del que baja), cada uno con un vértice por estación a ±5,25 m del eje en planta, **la Z de la rasante bit a bit**, sin
        cota ni banco, con la pendiente del eje (5 %) y la longitud del eje; nada descartado."""
        axis = straight()
        found = breaklines.from_roads([road(axis)], surface(hillside))
        self.assertEqual(dict(found.discarded), {})
        self.assertEqual([line.kind for line in found.lines], ["ramp_toe", "ramp_crest"])
        toe, crest = found.lines
        for line, side in ((toe, 1.0), (crest, -1.0)):
            np.testing.assert_allclose(line.xyz[:, 0], axis[:, 0], rtol=0.0, atol=1e-9)
            np.testing.assert_allclose(line.xyz[:, 1], axis[:, 1] + side * HALF_M, rtol=0.0, atol=1e-9)
            self.assertEqual(line.xyz[:, 2].tobytes(), axis[:, 2].tobytes())
            self.assertIsNone(line.level_m)
            self.assertIsNone(line.bench)
            self.assertAlmostEqual(line.gradient_pct, 100.0 * GRADE, delta=1e-9)
            self.assertAlmostEqual(line.length_m, 80.0, delta=1e-9)

    def test_from_cut_to_fill_each_edge_gives_a_crest_and_then_a_toe(self) -> None:
        """A7: una pista llana (500 m) sobre una ladera que sube al norte y al este pasa de terraplén a desmonte: cada borde da su cabeza
        (donde la superficie queda por debajo) y después su pie (por encima), a la cota de la rasante y sin huecos más que el tramo del
        cambio."""
        x = X0 + np.arange(10.0, 111.0, 2.0)
        axis = np.column_stack([x, np.full(len(x), Y0 + 60.0), np.full(len(x), 500.0)])
        found = breaklines.from_roads([road(axis)], surface(lambda cx, cy: 500.0 + 0.3 * (cy - (Y0 + 60.0)) + 0.2 * (cx - (X0 + 60.0))))
        self.assertEqual(dict(found.discarded), {})
        self.assertEqual([line.kind for line in found.lines], ["ramp_crest", "ramp_toe", "ramp_crest", "ramp_toe"])
        for first, second in (found.lines[:2], found.lines[2:]):
            self.assertEqual(len(first.xyz) + len(second.xyz), len(axis))
            self.assertLess(first.xyz[-1, 0], second.xyz[0, 0])
            self.assertTrue(bool(np.all(first.xyz[:, 2] == 500.0)) and bool(np.all(second.xyz[:, 2] == 500.0)))
            self.assertEqual((first.gradient_pct, second.gradient_pct), (0.0, 0.0))
        self.assertLess(found.lines[1].xyz[0, 0], found.lines[3].xyz[0, 0])  # el lado de arriba pasa antes a desmonte

    def test_what_cannot_be_drawn_is_counted(self) -> None:
        """Plan §5.3: una pista sin anchura (``road_without_width``) o sin dos estaciones distintas (``road_degenerate``) no da bordes; un
        borde que no se separa de la superficie o queda fuera de ella no da rotura (``road_side_unknown``, uno por tramo)."""
        axis = straight()
        level = np.column_stack([axis[:, :2], np.full(len(axis), 500.0)])
        found = breaklines.from_roads([road(axis, width=None), road(np.repeat(axis[:1], 2, axis=0), code="RDW-002"),
                                       road(level, code="RDW-003")], surface(500.0))
        self.assertEqual(found.lines, ())
        self.assertEqual(dict(found.discarded), {"road_degenerate": 1, "road_side_unknown": 2, "road_without_width": 1})
        away = axis + np.array([1_000.0, 0.0, 0.0])
        self.assertEqual(dict(breaklines.from_roads([road(away)], surface(hillside)).discarded), {"road_side_unknown": 2})

    def test_errors_and_the_inputs_are_not_modified(self) -> None:
        """Errores del programa: algo que no es una fila de la capa de ejes o una superficie que no es un ``Raster`` (``TypeError``); las
        entradas no se modifican."""
        axis = straight()
        row, raster = road(axis), surface(hillside)
        before = (row.points.tobytes(), raster.values.tobytes())
        with self.assertRaises(TypeError):
            breaklines.from_roads([axis], raster)
        with self.assertRaises(TypeError):
            breaklines.from_roads([row], raster.values)
        breaklines.from_roads([row], raster)
        self.assertEqual((row.points.tobytes(), raster.values.tobytes()), before)


class TightBendTest(unittest.TestCase):
    def test_the_inner_edge_is_trimmed_where_it_crosses_itself_and_counted(self) -> None:
        """Plan §5.8, 2: en una curva de 2 m de radio (menos que la mitad de la anchura) el borde de dentro se cruzaría a sí mismo; se
        recorta en el cruce de sus dos rectas (a 5,25 m de cada una), con la Z de la rasante del tramo de antes interpolada, y se cuenta
        (``road_edge_crossed``). El de fuera sale entero. En una zanja (la superficie, por encima de todo), los dos son pies."""
        axis = tight_bend()
        found = breaklines.from_roads([road(axis)], surface(600.0))
        self.assertEqual(dict(found.discarded), {"road_edge_crossed": 1})
        self.assertEqual([line.kind for line in found.lines], ["ramp_toe", "ramp_toe"])
        inner, outer = found.lines
        north = 20 + 7  # la recta del este son las estaciones 0 a 19 (x de 20 a 58 m), la curva, 20 a 26, y la del norte empieza en y = 34 m
        corner = np.array([X0 + 62.0 - HALF_M, Y0 + 30.0 + HALF_M])
        t = (corner[0] - axis[18, 0]) / (axis[19, 0] - axis[18, 0])
        expected = np.vstack([left_edge(axis, slice(0, 19)),
                              [[*corner, axis[18, 2] + t * (axis[19, 2] - axis[18, 2])]],
                              left_edge(axis, slice(north + 1, None))])
        self.assertEqual(inner.xyz.shape, expected.shape)
        np.testing.assert_allclose(inner.xyz, expected, rtol=0.0, atol=1e-9)
        self.assertEqual(crossings(inner.xyz[:, :2]), 0)
        self.assertEqual(len(outer.xyz), len(axis))
        self.assertEqual(outer.xyz[:, 2].tobytes(), axis[:, 2].tobytes())
        self.assertEqual(crossings(outer.xyz[:, :2]), 0)
        self.assertGreater(outer.length_m, inner.length_m)


class SourceTest(unittest.TestCase):
    def test_the_source_of_the_roads(self) -> None:
        """Plan §5.3: las pistas son la tercera fuente (tras la corta y las bermas) con sus motivos de descarte y su texto; los ajustes
        llevan sus pistas por código (ordenadas; una que no es una pista o está dos veces no vale) y las entradas, el eje por estaciones de
        cada una (``des_rdx_``, papel ``road_axis``)."""
        self.assertEqual(breaklines.SOURCES[:3], ("pit", "berms", "roads"))  # los bordes, detrás (T19)
        reasons = {"road_without_width", "road_degenerate", "road_edge_crossed", "road_edge_point", "road_side_unknown", "road_not_live"}
        self.assertLessEqual(reasons, set(breaklines.DISCARD_REASONS))
        for reason in reasons:
            self.assertTrue(breaklines.discard_text(reason))
        settings = breaklines.breakline_settings("Pistas", "des_srf_pistas", sources=["roads"], roads=["RDW-002", "RDW-001"])
        self.assertEqual(settings, {"name": "Pistas", "surface": "des_srf_pistas", "sources": ["roads"], "pits": [],
                                    "roads": ["RDW-001", "RDW-002"]})
        for wrong in ({"roads": ["PIT-001"]}, {"roads": ["RDW-001", "RDW-001"]}):
            with self.subTest(**wrong), self.assertRaises(ValueError):
                breaklines.breakline_settings("Pistas", "des_srf_pistas", sources=["roads"], **wrong)
        uses = breaklines.breakline_inputs("des_srf_pistas", roads=["Pista norte"])
        self.assertEqual([(use.item, use.role) for use in uses],
                         [("des_srf_pistas", provenance.SURFACE_ROLE),
                          (provenance.dataset_name(provenance.ROAD_AXIS_TABLE, "Pista norte"), provenance.ROAD_AXIS_ROLE)])


if __name__ == "__main__":
    unittest.main()
