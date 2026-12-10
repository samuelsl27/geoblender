# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura del MDT de un avance, el recorte (spec 028, T24; HU-028-3; RF-028-16, RF-028-17; plan 028 §5.1 y §5.4 A9; D-16).

``reserves.advance_breaklines.clip_breaklines`` recorta unas roturas con el polígono del área avanzada (sus anillos, con la regla par-impar: un
hueco es un anillo dentro de otro): lo de dentro se queda **con su tipo, su cota, su altura de banco, su banco y su pendiente**, con los
vértices de dentro **bit a bit** y, donde la línea cruza el borde, un vértice en el cruce (en una de cota fija, a su cota exacta); lo de fuera
no está. Un anillo cerrado que entra y sale da una polilínea abierta que empieza y acaba en el borde. Sin proyecto: el proyecto, en
``milestone_advance_breaklines.py`` (hito). Coordenadas y cotas inventadas.
"""

from __future__ import annotations

import unittest
from types import MappingProxyType

import numpy as np

from tests.support.package import import_geoblender

advance_breaklines = import_geoblender("reserves.advance_breaklines")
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
