# SPDX-License-Identifier: GPL-3.0-or-later
"""Caso de referencia de las líneas de rotura desde la rejilla de bermas (spec 028, T17; RF-028-16; **CE-028-04, la parte de la rejilla
de bermas**; plan 028 §5.4 A6).

**La cantera sintética de la 014** (``tests.support.quarry_fixtures``, inventada): su ladera (``191 + 0,25·y + 0,0625·x``, que sube al
norte y al este) llevada 1 065 m más arriba (de 1 256,2 a 1 383,8 m), en su rejilla de 400 × 400 celdas de 1 m, con su perfil de
explotación (``BANCO_EXPLOTACION``: bancos de 8 m, cara de 65°, berma de 7 m) **anclado en el fondo, a 1 287,4 m**. El hueco: un fondo
rectangular de 80 × 60 m (de (120, 110) a (200, 170) locales) y, fuera de él, el talud general del perfil hasta el terreno, escalonado en
corte con el escalonado de la 013 (``design.benching.bench_cut``); las bermas, medidas en el resultado con ``design.berms`` (RF-013-28),
como las guarda ``des_brm_``. Salen el fondo a **1 287,4 m** y bermas a 1 295,4, 1 303,4, 1 311,4 y 1 319,4 m: **ninguna en un múltiplo
de 5**; la de 1 295,4 m no da la vuelta (al sur, el terreno queda por debajo), así que sus líneas son abiertas.

- **CE-028-04 (rejilla de bermas)**: las roturas de cabeza y de pie salen **a la cota real de su berma** (±1 mm; aquí, bit a bit, la de la
  tabla de bermas) y **ninguna en un múltiplo de 5** donde no hay berma (RF-028-16).
- **Dónde** (a mano, sin el código de las roturas): con ``a = h/tan α + B``, la cabeza de la berma *k* (*k* ≥ 1) está a
  ``(k − 1)·a + h/tan α`` del fondo y su pie, a ``k·a`` (la berma, de ``B`` = 7 m), cada vértice a menos de una celda; o, donde la berma
  acaba contra la ladera (que corta su cota), en la línea en que el terreno pasa por la cota de la berma (a menos de lo que sube la ladera
  en una celda más el espesor mínimo). Esos bordes contra la ladera también son cambios de pendiente (más baja: cabeza; más alta: pie):
  trozos cortos que limpian los filtros de D-5 (T20).
- **La altura de banco**, 8 m (la diferencia con la berma contigua), y el banco, el número de la berma desde el fondo.
- **Con los filtros de D-5** (T20, RF-028-19; :class:`FilteredQuarryBermBreaklinesReferenceTest`): lo mismo sobre lo que guarda
  ``des.breaklines``, y los trozos contra la ladera (de 14°, no es una cara), lejos de las caras, se van: todo vértice que queda está donde
  el cálculo a mano pone la cabeza o el pie, o a no más de 2,5 m de una cara.
"""

from __future__ import annotations

import math
import unittest
from types import SimpleNamespace
from typing import Any, ClassVar

import numpy as np

from tests.support import quarry_fixtures as qfx
from tests.support.package import import_geoblender

benching = import_geoblender("design.benching")
berms = import_geoblender("design.berms")
breaklines = import_geoblender("design.breaklines")
gis = import_geoblender("gis")

TOLERANCE_M = 1e-3
"""CE-028-04: la cota de cada rotura de cabeza y de pie, a ±1 mm de la de su berma."""
SHIFT_M = 1065.0
"""Lo que sube la ladera de la 014 (inventado)."""
FLOOR_M = 1287.4
"""El fondo de la cantera y el ancla del perfil (inventado; no es un múltiplo de 5)."""
FLOOR_BOX = (120.0, 110.0, 200.0, 170.0)
"""El fondo (local: izquierda, abajo, derecha, arriba; m)."""
PROFILE = qfx.EXPLOITATION_PROFILE
MOVED_M = 0.02
"""El espesor mínimo con que una celda tiene movimiento (el de la 012)."""
LEVELS = (1287.4, 1295.4, 1303.4, 1311.4, 1319.4)
"""Las cotas de berma que salen (a mano: el fondo más 8 m por berma hasta el terreno)."""
TERRAIN_BAND_M = float(np.hypot(qfx.TERRAIN_NORTH, qfx.TERRAIN_EAST)) * qfx.STEP_M + MOVED_M
"""Lo que puede distar de la cota de la berma el terreno en un vértice de un borde contra la ladera: lo que sube la ladera en una celda
(0,258 m) más el espesor mínimo."""


def floor_distance(grid: Any) -> np.ndarray:
    """La distancia (m) en planta del centro de cada celda al fondo."""
    x, y = qfx.local_centers(grid)
    left, bottom, right, top = FLOOR_BOX
    return np.hypot(np.maximum(np.maximum(left - x, x - right), 0.0), np.maximum(np.maximum(bottom - y, y - top), 0.0))


def point_distance(xy: np.ndarray) -> np.ndarray:
    """La distancia (m) en planta de puntos absolutos al fondo."""
    x = xy[:, 0] - qfx.BASE[0]
    y = xy[:, 1] - qfx.BASE[1]
    left, bottom, right, top = FLOOR_BOX
    return np.hypot(np.maximum(np.maximum(left - x, x - right), 0.0), np.maximum(np.maximum(bottom - y, y - top), 0.0))


def terrain_at(xy: np.ndarray) -> np.ndarray:
    """El terreno de la cantera (la ladera de la 014 subida, sin el escarpe, que queda lejos) en puntos absolutos, a mano."""
    x = xy[:, 0] - qfx.BASE[0]
    y = xy[:, 1] - qfx.BASE[1]
    return qfx.TERRAIN_Z0 + qfx.TERRAIN_NORTH * y + qfx.TERRAIN_EAST * x + SHIFT_M


def quarry() -> tuple[Any, Any, Any]:
    """La cantera: la rejilla de cotas de berma y la superficie (``Raster``) y las bermas medidas (``design.berms.Berms``)."""
    grid = qfx.GRID
    terrain = qfx.terrain(grid) + SHIFT_M
    tan_face = math.tan(math.radians(PROFILE.face_deg))
    envelope = FLOOR_M + PROFILE.general_tan * floor_distance(grid)
    design = np.minimum(benching.bench_cut(envelope, PROFILE.height_m, tan_face, PROFILE.berm_m, FLOOR_M), terrain)
    steps = berms.berms_steps(design, grid, PROFILE.height_m, FLOOR_M, np.zeros(grid.shape, dtype=np.int64), [berms.BermScope("", PROFILE.code)],
                              moved=terrain - design > MOVED_M)
    measured = list(steps)[-1].result
    return gis.Raster(grid, measured.grid, qfx.CRS, qfx.VERTICAL), gis.Raster(grid, design, qfx.CRS, qfx.VERTICAL), measured


class QuarryBermBreaklinesReferenceTest(unittest.TestCase):
    found: ClassVar[Any]
    measured: ClassVar[Any]
    ALLOWED: ClassVar[frozenset[str]] = frozenset({"berm_edge_point"})
    """Los motivos de descarte que puede haber."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.berm, cls.surface, cls.measured = quarry()
        cls.found = breaklines.from_berm_grid(cls.berm, cls.surface)

    def test_the_quarry_has_its_berms_at_levels_that_are_not_multiples_of_5(self) -> None:
        """El caso: la tabla de bermas de la 013 da el fondo a 1 287,4 m y las bermas de 8 en 8 m, ninguna en un múltiplo de 5."""
        self.assertEqual(tuple(row.level_m for row in self.measured.table), LEVELS)
        self.assertTrue(all(abs(level - 5.0 * round(level / 5.0)) > 0.3 for level in LEVELS))

    def test_ce_028_04_crests_and_toes_at_the_real_level_of_their_berm(self) -> None:
        """CE-028-04: cada cabeza y cada pie, con su cota en la tabla de bermas y **todos** sus vértices a ella (±1 mm; aquí, bit a bit); el
        fondo da solo pies y cada berma de encima, cabezas y pies."""
        fixed = [line for line in self.found.lines if line.kind in ("toe", "crest")]
        self.assertEqual(len(fixed), len(self.found.lines))
        self.assertEqual({(line.level_m, line.kind) for line in fixed},
                         {(LEVELS[0], "toe"), *((level, kind) for level in LEVELS[1:] for kind in ("crest", "toe"))})
        for line in fixed:
            with self.subTest(kind=line.kind, level=line.level_m):
                self.assertIn(line.level_m, LEVELS)
                self.assertLessEqual(float(np.max(np.abs(line.xyz[:, 2] - line.level_m))), TOLERANCE_M)
                self.assertTrue(bool(np.all(line.xyz[:, 2] == line.level_m)))
        self.assertLessEqual(set(self.found.discarded), self.ALLOWED)

    def test_ce_028_04_no_breakline_at_a_multiple_of_5_without_a_berm(self) -> None:
        """CE-028-04 (RF-028-16): ningún vértice de ninguna rotura está a menos de 1 mm de un múltiplo de 5 (no hay ninguna berma en
        uno, aunque el terreno y las caras los cruzan)."""
        for line in self.found.lines:
            with self.subTest(kind=line.kind, level=line.level_m):
                remainder = np.abs(line.xyz[:, 2] - 5.0 * np.round(line.xyz[:, 2] / 5.0))
                self.assertGreater(float(remainder.min()), TOLERANCE_M)

    def on_bench(self, line: Any) -> np.ndarray:
        """Qué vértices de ``line`` están donde el cálculo a mano pone su cabeza o su pie, a menos de una celda."""
        face = PROFILE.height_m / math.tan(math.radians(PROFILE.face_deg))
        k = LEVELS.index(line.level_m)
        wanted = (k - 1) * (face + PROFILE.berm_m) + face if line.kind == "crest" else k * (face + PROFILE.berm_m)
        return np.asarray(np.abs(point_distance(line.xyz[:, :2]) - wanted) <= qfx.STEP_M)

    def main_lines(self) -> dict[tuple[float, str], Any]:
        """La línea más larga de cada cota y tipo: la cabeza o el pie del banco."""
        found: dict[tuple[float, str], Any] = {}
        for line in self.found.lines:
            key = (line.level_m, line.kind)
            if key not in found or line.length_m > found[key].length_m:
                found[key] = line
        return found

    def test_crests_and_toes_are_where_the_hand_calculation_puts_them(self) -> None:
        """A6 (a mano): cada vértice está a menos de una celda de donde el cálculo a mano pone la cabeza de la berma *k*
        (``(k − 1)·a + h/tan α`` del fondo) o su pie (``k·a``; el del fondo, en su borde), o en la línea en que la ladera pasa por la cota de
        la berma; la cabeza y el pie de cada banco (la línea más larga de su cota y tipo) están casi enteros donde el cálculo a mano (≥ 95 %
        de sus vértices), y entre la cabeza y el pie de una berma queda su anchura, 7 m."""
        for line in self.found.lines:
            with self.subTest(kind=line.kind, level=line.level_m):
                on_slope = np.abs(terrain_at(line.xyz[:, :2]) - line.level_m) <= TERRAIN_BAND_M
                self.assertTrue(bool(np.all(self.on_bench(line) | on_slope)))
        for (level, kind), line in self.main_lines().items():
            with self.subTest(main=kind, level=level):
                self.assertGreaterEqual(float(self.on_bench(line).mean()), 0.95)

    def test_bench_height_and_bench(self) -> None:
        """RF-028-16: la altura de banco es la de la berma contigua, 8 m, en la cabeza y el pie de cada banco (el pie de la berma de arriba,
        sin otra encima, no la tiene; un trozo contra la ladera, tampoco si no la encuentra); el banco, el número de su berma desde el fondo
        (el pie de la *k*-ésima, del banco *k*; su cabeza, del *k* − 1)."""
        for line in self.found.lines:
            k = LEVELS.index(line.level_m)
            with self.subTest(kind=line.kind, level=line.level_m):
                self.assertEqual(line.bench, k if line.kind == "toe" else k - 1)
                self.assertIn(line.bench_height_m, (None, PROFILE.height_m))
        for (level, kind), line in self.main_lines().items():
            with self.subTest(main=kind, level=level):
                top = kind == "toe" and level == LEVELS[-1]
                self.assertEqual(line.bench_height_m, None if top else PROFILE.height_m)


def on_bench_length(test: QuarryBermBreaklinesReferenceTest, line: Any) -> float:
    """La longitud (m, en planta) de los tramos de ``line`` con los dos extremos donde el cálculo a mano pone su cabeza o su pie, medida
    sobre la línea con un punto cada décima de celda (T38: sin la escalera de las celdas, la simplificación deja tramos largos, y uno con
    un extremo contra la ladera no debe contar entero como fuera)."""
    pieces = [line.xyz[:1]]
    for start, stop in zip(line.xyz[:-1], line.xyz[1:], strict=True):
        count = max(1, math.ceil(float(np.hypot(*(stop - start)[:2])) / (0.1 * qfx.STEP_M)))
        pieces.append(start + (stop - start) * (np.arange(1, count + 1) / count)[:, None])
    dense = SimpleNamespace(xyz=np.vstack(pieces), level_m=line.level_m, kind=line.kind)
    on = test.on_bench(dense)
    return float((np.hypot(*np.diff(dense.xyz[:, :2], axis=0).T) * (on[:-1] & on[1:])).sum())


class FilteredQuarryBermBreaklinesReferenceTest(QuarryBermBreaklinesReferenceTest):
    """CE-028-04 con los filtros de D-5 (T20; RF-028-19): las mismas comprobaciones sobre lo que guarda ``des.breaklines``."""

    raw: ClassVar[Any]
    ALLOWED = frozenset({"berm_edge_point", "far_from_face", "too_few_vertices", "too_short"})

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.raw = cls.found
        cls.found = breaklines.filter_breaklines(cls.raw, breaklines.SOURCE_BERMS, breaklines.BreaklineFilters(), berms=cls.berm,
                                                 surface=cls.surface)

    def test_crests_and_toes_are_where_the_hand_calculation_puts_them(self) -> None:
        """A6 y RF-028-19: los filtros dejan **una** cabeza y **un** pie por berma (los trozos contra la ladera, lejos de las caras, se
        descartan); cada vértice, donde el cálculo a mano o en la línea en que la ladera pasa por la cota de la berma (en una esquina, a
        menos de 2,5 m de la cara); ≥ 95 % de la longitud de cada una, donde el cálculo a mano, y de lo que había allí sin filtrar no se
        pierde más del 5 %."""
        keys = [(line.level_m, line.kind) for line in self.found.lines]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(set(keys), {(LEVELS[0], "toe"), *((level, kind) for level in LEVELS[1:] for kind in ("crest", "toe"))})
        self.assertTrue(self.found.discarded.get("far_from_face"))
        raw_main: dict[tuple[float, str], Any] = {}
        for line in self.raw.lines:
            key = (line.level_m, line.kind)
            if key not in raw_main or line.length_m > raw_main[key].length_m:
                raw_main[key] = line
        for line in self.found.lines:
            with self.subTest(kind=line.kind, level=line.level_m):
                on_slope = np.abs(terrain_at(line.xyz[:, :2]) - line.level_m) <= TERRAIN_BAND_M
                self.assertTrue(bool(np.all(self.on_bench(line) | on_slope)))
                self.assertGreaterEqual(on_bench_length(self, line), 0.95 * line.length_m)
                self.assertGreaterEqual(on_bench_length(self, line), 0.95 * on_bench_length(self, raw_main[(line.level_m, line.kind)]))


if __name__ == "__main__":
    unittest.main()
