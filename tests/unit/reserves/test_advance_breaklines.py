# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura del MDT de un avance, el recorte (spec 028, T24; HU-028-3; RF-028-16, RF-028-17; plan 028 §5.1 y §5.4 A9; D-16).

``reserves.advance_breaklines.clip_breaklines`` recorta unas roturas con el polígono del área avanzada (sus anillos, con la regla par-impar: un
hueco es un anillo dentro de otro): lo de dentro se queda **con su tipo, su cota, su altura de banco, su banco y su pendiente**, con los
vértices de dentro **bit a bit** y, donde la línea cruza el borde, un vértice en el cruce (en una de cota fija, a su cota exacta); lo de fuera
no está. Un anillo cerrado que entra y sale da una polilínea abierta que empieza y acaba en el borde. Sin proyecto: el proyecto, en
``milestone_advance_breaklines.py`` (hito). Coordenadas y cotas inventadas.

T37 (RF-028-19): con el área **por celdas** de la 022 (su borde en escalera), sin astillas (:class:`SplinterTest`): la tolerancia de media celda
y los filtros de la T20 en los trozos, con los descartes contados por su motivo.
"""

from __future__ import annotations

import unittest
from types import MappingProxyType
from typing import Any

import numpy as np

from tests.support.package import import_geoblender

advance_breaklines = import_geoblender("reserves.advance_breaklines")
advance_layer = import_geoblender("reserves.advance_layer")
breaklines = import_geoblender("design.breaklines")
messages = import_geoblender("reserves.messages")

X0 = 699_850.0
Y0 = 4_399_850.0
LEVEL_M = 287.4
"""Una cota de berma inventada (no es múltiplo de nada)."""


def absolute(points: list[tuple[float, ...]]) -> np.ndarray:
    found = np.array(points, dtype=np.float64)
    found[:, 0] += X0
    found[:, 1] += Y0
    return found


def square_ring(size: float, z: float) -> np.ndarray:
    return absolute([(0.0, 0.0, z), (size, 0.0, z), (size, size, z), (0.0, size, z), (0.0, 0.0, z)])


def box(x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    return absolute([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])


def inside_or_on(points: np.ndarray, rings: list[np.ndarray]) -> np.ndarray:
    """Par-impar con el borde incluido (a 1e-6 m de una arista cuenta como dentro)."""
    px, py = points[:, 0], points[:, 1]
    crossings = np.zeros(len(points), dtype=int)
    near = np.zeros(len(points), dtype=bool)
    for ring in rings:
        a, b = ring[:-1, :2], ring[1:, :2]
        for (x1, y1), (x2, y2) in zip(a, b, strict=True):
            straddle = (y1 > py) != (y2 > py)
            with np.errstate(divide="ignore", invalid="ignore"):
                at = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            crossings += straddle & (px < at)
            dx, dy = x2 - x1, y2 - y1
            t = np.clip(((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy), 0.0, 1.0)
            near |= np.hypot(px - (x1 + t * dx), py - (y1 + t * dy)) <= 1e-6
    return (crossings % 2 == 1) | near


class ClipTest(unittest.TestCase):
    """D-16, A9: recortar con el área avanzada."""

    def test_a_closed_crest_half_inside_keeps_its_level_and_fields(self) -> None:
        """Una cabeza cuadrada de 100 m a 287,4 m con medio cuadrado dentro: una polilínea abierta de (50; 100) a (50; 0) por el lado oeste, todos
        sus vértices a 287,4 m bit a bit, con su tipo, su banco, su altura de banco y 200 m de longitud; los de dentro, los suyos bit a bit."""
        crest = breaklines.Breakline(square_ring(100.0, LEVEL_M), "crest", LEVEL_M, 7.3, 2)
        found = advance_breaklines.clip_breaklines(breaklines.Breaklines((crest,)), [box(-10.0, -10.0, 50.0, 110.0)])
        (line,) = found.lines
        self.assertEqual((line.kind, line.level_m, line.bench_height_m, line.bench, line.gradient_pct), ("crest", LEVEL_M, 7.3, 2, None))
        self.assertEqual(line.xyz.tobytes(), absolute([(50.0, 100.0, LEVEL_M), (0.0, 100.0, LEVEL_M), (0.0, 0.0, LEVEL_M), (50.0, 0.0, LEVEL_M)]).tobytes())
        self.assertTrue(bool(np.all(line.xyz[:, 2] == LEVEL_M)))
        self.assertEqual(line.length_m, 200.0)
        self.assertEqual(dict(found.discarded), {})

    def test_a_line_inside_is_kept_bit_for_bit_and_one_outside_is_dropped(self) -> None:
        """Una rotura entera dentro sale igual (los mismos bytes y campos, la misma longitud); una entera fuera no sale."""
        inside = breaklines.Breakline(absolute([(10.0, 10.0, 300.1), (20.0, 15.0, 300.1), (30.0, 12.0, 300.1)]), "toe", 300.1, 8.0, 1)
        outside = breaklines.Breakline(absolute([(80.0, 10.0, 300.1), (90.0, 15.0, 300.1)]), "toe", 300.1, 8.0, 1)
        found = advance_breaklines.clip_breaklines(breaklines.Breaklines((inside, outside)), [box(0.0, 0.0, 50.0, 50.0)])
        (line,) = found.lines
        self.assertEqual(line.xyz.tobytes(), inside.xyz.tobytes())
        self.assertEqual((line.kind, line.level_m, line.bench_height_m, line.bench, line.length_m), (inside.kind, inside.level_m, 8.0, 1, inside.length_m))

    def test_a_ramp_edge_is_cut_at_the_border_with_its_grade(self) -> None:
        """Un borde de rampa de cota variable que sale del área: los vértices de dentro bit a bit, el del cruce sobre su tramo con la Z
        interpolada, sin cota y con su pendiente."""
        xyz = absolute([(0.0, 5.0, 290.0), (20.0, 5.0, 291.9), (40.0, 5.0, 293.8), (60.0, 5.0, 295.7)])
        ramp = breaklines.Breakline(xyz, "ramp_toe", None, None, None, None, 9.5)
        (line,) = advance_breaklines.clip_breaklines(breaklines.Breaklines((ramp,)), [box(-1.0, 0.0, 30.0, 10.0)]).lines
        self.assertEqual((line.kind, line.level_m, line.gradient_pct), ("ramp_toe", None, 9.5))
        self.assertEqual(line.xyz[:2].tobytes(), xyz[:2].tobytes())
        self.assertEqual(len(line.xyz), 3)
        self.assertEqual(line.xyz[2, 0], X0 + 30.0)
        self.assertAlmostEqual(line.xyz[2, 2], 291.9 + 0.5 * 1.9, delta=1e-9)
        self.assertAlmostEqual(line.length_m, 30.0, delta=1e-9)

    def test_a_hole_splits_a_line_in_two(self) -> None:
        """El área con un hueco (dos anillos, par-impar): una cabeza que lo atraviesa da dos trozos, ninguno con un vértice en el hueco."""
        line = breaklines.Breakline(absolute([(0.0, 50.0, LEVEL_M), (100.0, 50.0, LEVEL_M)]), "crest", LEVEL_M, 8.0, 0)
        rings = [box(-5.0, -5.0, 105.0, 105.0), box(40.0, 40.0, 60.0, 60.0)]
        found = advance_breaklines.clip_breaklines(breaklines.Breaklines((line,)), rings)
        self.assertEqual([piece.xyz.tobytes() for piece in found.lines],
                         [absolute([(0.0, 50.0, LEVEL_M), (40.0, 50.0, LEVEL_M)]).tobytes(), absolute([(60.0, 50.0, LEVEL_M), (100.0, 50.0, LEVEL_M)]).tobytes()])
        for piece in found.lines:
            self.assertTrue(bool(np.all(inside_or_on(piece.xyz, rings))))

    def test_nothing_is_outside_and_every_vertex_inside_is_kept(self) -> None:
        """Una cabeza en zigzag contra un área en L: ningún vértice de lo recortado fuera del área (ni a más de 1 µm de su borde), y cada vértice
        de la rotura que está dentro sale bit a bit."""
        rng = np.random.default_rng(28)
        xy = np.cumsum(rng.uniform(-3.0, 7.0, size=(80, 2)), axis=0)
        xyz = absolute([(float(x), float(y), LEVEL_M) for x, y in xy])
        line = breaklines.Breakline(xyz, "toe", LEVEL_M, 8.0, 3)
        ring = absolute([(0.0, 0.0), (150.0, 0.0), (150.0, 60.0), (60.0, 60.0), (60.0, 250.0), (0.0, 250.0), (0.0, 0.0)])
        found = advance_breaklines.clip_breaklines(breaklines.Breaklines((line,)), [ring])
        self.assertTrue(found.lines)
        kept = np.concatenate([piece.xyz for piece in found.lines])
        self.assertTrue(bool(np.all(inside_or_on(kept, [ring]))))
        self.assertTrue(bool(np.all(kept[:, 2] == LEVEL_M)))
        inside = xyz[inside_or_on(xyz, [ring])]
        rows = {row.tobytes() for row in kept}
        self.assertTrue(all(row.tobytes() in rows for row in inside))

    def test_what_the_source_discarded_is_still_counted(self) -> None:
        """Lo que la superficie de partida descartó (con su motivo) sigue contado."""
        found = advance_breaklines.clip_breaklines(breaklines.Breaklines((), MappingProxyType({"too_short": 2})), [box(0.0, 0.0, 1.0, 1.0)])
        self.assertEqual(dict(found.discarded), {"too_short": 2})

    def test_bad_rings_are_a_program_error(self) -> None:
        with self.assertRaises(ValueError):
            advance_breaklines.clip_breaklines(breaklines.Breaklines(), [np.zeros((2, 2))])


CELL_M = 2.0
"""El lado de las celdas del área avanzada del caso de las astillas (inventado)."""
CENTRE = (200.0, 200.0)
CUT_X = 186.0
"""Hasta dónde ha llegado el frente (m locales; avanza hacia el este)."""


def polygon_ring(radius: float, z: float, count: int = 64) -> np.ndarray:
    """Un anillo de ``count`` vértices inscrito en la circunferencia de radio ``radius`` alrededor de :data:`CENTRE`, cerrado, a la cota ``z``."""
    angles = np.linspace(0.0, 2.0 * np.pi, count, endpoint=False) + 0.013
    local = [(CENTRE[0] + radius * np.cos(angle), CENTRE[1] + radius * np.sin(angle), z) for angle in angles]
    return absolute([*local, local[0]])


def cell_area(crest: np.ndarray) -> list[np.ndarray]:
    """El área avanzada **por celdas**, como la escribe la 022 (``reserves.advance_layer.mask_polygons``): las celdas de :data:`CELL_M` cuyo
    centro está dentro de la cabeza ``crest`` (donde la corta baja del terreno) y al oeste de :data:`CUT_X`. Su borde, en escalera, sigue la
    cabeza de cerca por el oeste y la corta en recto por el este."""
    columns = rows = 200
    west, north = X0, Y0 + rows * CELL_M
    xs = west + (np.arange(columns) + 0.5) * CELL_M
    ys = north - (np.arange(rows) + 0.5) * CELL_M
    gx, gy = np.meshgrid(xs, ys)
    centres = np.column_stack([gx.ravel(), gy.ravel()])
    mask = (inside_or_on(centres, [crest[:, :2]]) & (centres[:, 0] < X0 + CUT_X)).reshape(rows, columns)
    (polygon,) = advance_layer.mask_polygons(mask, west=west, north=north, dx=CELL_M, dy=CELL_M)
    return list(polygon)


def near(points: np.ndarray, rings: list[np.ndarray], tolerance: float) -> np.ndarray:
    """Si cada punto está dentro del área o a no más de ``tolerance`` de su borde."""
    found = inside_or_on(points, rings)
    for ring in rings:
        a, b = ring[:-1, :2], ring[1:, :2]
        q = b - a
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.clip(((points[:, None, 0] - a[None, :, 0]) * q[None, :, 0] + (points[:, None, 1] - a[None, :, 1]) * q[None, :, 1])
                        / (q[:, 0] ** 2 + q[:, 1] ** 2)[None, :], 0.0, 1.0)
        gap = np.hypot(points[:, None, 0] - a[None, :, 0] - t * q[None, :, 0], points[:, None, 1] - a[None, :, 1] - t * q[None, :, 1])
        found |= gap.min(axis=1) <= tolerance + 1e-9
    return found


class SplinterTest(unittest.TestCase):
    """T37, RF-028-19, D-16: el recorte con el área **por celdas** no deja astillas. Es el caso de la T24 (A1 del proyecto del H1 dio 65 trozos de
    10 roturas): la cabeza de arriba de la corta **es** el borde del área (la excavación empieza en ella), así que el borde en escalera la cruza
    en cada peldaño; con la tolerancia de media celda, una salida que no se aleja del borde más de eso no la corta, y los trozos pasan los
    filtros de la T20 (longitud y vértices mínimos), con los descartes contados por su motivo."""

    def setUp(self) -> None:
        self.crest = breaklines.Breakline(polygon_ring(96.6, 198.0), "crest", 198.0, 8.0, 5)
        self.toe = breaklines.Breakline(polygon_ring(60.0, 182.0), "toe", 182.0, 8.0, 3)
        self.rings = cell_area(self.crest.xyz)
        self.found = breaklines.Breaklines((self.crest, self.toe))
        self.filters = breaklines.BreaklineFilters()

    def clipped(self) -> Any:
        return advance_breaklines.clip_breaklines(self.found, self.rings, tolerance_m=CELL_M / 2.0, filters=self.filters,
                                                  source=breaklines.SOURCE_PIT)

    def test_the_cell_border_splinters_a_plain_clip(self) -> None:
        """Lo que pasaba (control): sin tolerancia, la cabeza sale en decenas de astillas de menos de la longitud mínima."""
        plain = advance_breaklines.clip_breaklines(self.found, self.rings)
        splinters = [line for line in plain.lines if line.length_m < self.filters.min_length_m]
        self.assertGreater(len(plain.lines), 20)
        self.assertGreater(len(splinters), 10)

    def test_one_piece_per_line_and_none_below_the_minimum_length(self) -> None:
        """La cabeza y el pie, **un trozo cada uno** (el borde del área sigue la cabeza al oeste y la corta en recto por el este), con su tipo,
        su cota, su altura y su banco, ninguno por debajo de la longitud mínima ni de dos vértices."""
        found = self.clipped()
        self.assertEqual([(line.kind, line.level_m, line.bench_height_m, line.bench) for line in found.lines],
                         [("crest", 198.0, 8.0, 5), ("toe", 182.0, 8.0, 3)])
        for line in found.lines:
            self.assertGreaterEqual(line.length_m, self.filters.min_length_m)
            self.assertGreaterEqual(len(line.xyz), 2)
            self.assertTrue(bool(np.all(line.xyz[:, 2] == line.level_m)))

    def test_inside_vertices_are_kept_bit_for_bit_and_nothing_is_far_outside(self) -> None:
        """Los vértices de cada rotura que están dentro del área salen **bit a bit** (nada se mueve), y ningún vértice de lo recortado queda
        fuera del área a más de media celda de su borde; lo que pasa al este del frente (más allá de media celda) no está."""
        found = self.clipped()
        kept = np.concatenate([line.xyz for line in found.lines])
        rows = {row.tobytes() for row in kept}
        for line in (self.crest, self.toe):
            inside = line.xyz[inside_or_on(line.xyz, self.rings)]
            self.assertTrue(len(inside))
            self.assertTrue(all(row.tobytes() in rows for row in inside))
        self.assertTrue(bool(np.all(near(kept, self.rings, CELL_M / 2.0))))
        self.assertTrue(bool(np.all(kept[:, 0] <= X0 + CUT_X + 1e-9)))

    def test_a_short_piece_is_discarded_and_counted_with_its_reason(self) -> None:
        """RF-028-19: un pie que solo entra 1 m en el área da un trozo de menos de la longitud mínima: no sale y se cuenta (``too_short``),
        junto a lo que ya traía descartado la fuente; con la fuente de la rejilla de bermas, un trozo de dos vértices se cuenta por sus vértices
        (``too_few_vertices``)."""
        grazing = breaklines.Breakline(absolute([(CUT_X - 1.0, 150.0, 170.0), (CUT_X + 30.0, 150.0, 170.0)]), "toe", 170.0, 8.0, 2)
        source = breaklines.Breaklines((grazing,), MappingProxyType({"far_from_face": 1}))
        found = advance_breaklines.clip_breaklines(source, self.rings, tolerance_m=CELL_M / 2.0, filters=self.filters, source=breaklines.SOURCE_PIT)
        self.assertEqual((found.lines, dict(found.discarded)), ((), {"far_from_face": 1, "too_short": 1}))
        crossing = breaklines.Breakline(absolute([(150.0, 150.0, 170.0), (CUT_X + 30.0, 150.0, 170.0)]), "toe", 170.0, 8.0, 2)
        berms = advance_breaklines.clip_breaklines(breaklines.Breaklines((crossing,)), self.rings, tolerance_m=CELL_M / 2.0, filters=self.filters,
                                                   source=breaklines.SOURCE_BERMS)
        self.assertEqual((berms.lines, dict(berms.discarded)), ((), {"too_few_vertices": 1}))
        pit = advance_breaklines.clip_breaklines(breaklines.Breaklines((crossing,)), self.rings, tolerance_m=CELL_M / 2.0, filters=self.filters,
                                                 source=breaklines.SOURCE_PIT)
        self.assertEqual(len(pit.lines), 1)
        self.assertEqual(dict(pit.discarded), {})


class RejectionTextTest(unittest.TestCase):
    """RF-028-17: sin herencia trazable, el rechazo dice por qué, de qué superficies salen los frentes y cuáles tienen escalonado, en los dos idiomas."""

    def test_the_rejection_in_both_languages(self) -> None:
        error = messages.ResError("res.advance_breaklines_no_benching", obj="Líneas de rotura «res_mdt_p1_a1»", field="superficie", value="res_mdt_p1_a1",
                                  version="V01", surfaces="gis_dtm_llano", names="des_psf_corta", names_en="des_psf_corta")
        self.assertIn("res_mdt_p1_a1", error.text)
        self.assertIn("gis_dtm_llano", error.text)
        self.assertIn("nunca se deducen de las curvas", error.text)
        self.assertIn("never deduced from the contours", error.text_in("en"))
        none = messages.ResError("res.advance_breaklines_no_benching", obj="x", field="superficie", value="res_mdt_p1_a1", version="V01",
                                 surfaces="—", names="ninguna", names_en="none")
        self.assertIn("escalonado registrado: ninguna", none.text)
        self.assertIn("registered benching: none", none.text_in("en"))


if __name__ == "__main__":
    unittest.main()
