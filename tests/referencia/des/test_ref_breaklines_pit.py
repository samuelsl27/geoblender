# SPDX-License-Identifier: GPL-3.0-or-later
"""Caso de referencia de las líneas de rotura de una corta (spec 028, T16; RF-028-16; **CE-028-04, la parte de la corta**;
plan 028 §5.4 A5).

La corta sintética (inventada) de ``tests/unit/design/test_breaklines_pit.py``: cuatro bancos cuadrados de 7,3 m con el pie del primero
a **287,4 m** (pies a 287,4; 294,7; 302,0 y 309,3 m, crestas 7,3 m más arriba: ninguna cota es un múltiplo de 5) y una rampa recta en la
cara del primer banco al 9,5 %, de 10,5 m de ancho, del pie a la cresta. Es la forma de lo que deja la 018 (pies y crestas a la cota de su
banco, la rampa pegada al pie con la rasante en el eje).

- **CE-028-04 (corta)**: las roturas de cabeza y de pie salen **a la cota real de su berma** (±1 mm; aquí, bit a bit) y **ninguna está a
  un múltiplo de 5** donde no hay berma; la rampa sale **de cota variable** —sus dos bordes, con la Z de la rasante— y con su pendiente,
  sin forzarla a la cota de una berma.

**Con los filtros de D-5** (T20, RF-028-19; :class:`FilteredPitBreaklinesReferenceTest`): lo mismo, simplificado con 0,35 m (las
polilíneas son exactas: no se miden contra la rejilla) y sin descartar nada (ninguna rotura de la corta es más corta que 6 m).

La parte de la rejilla de bermas de CE-028-04 (la cantera de la 014, con bermas a 1 287,4 m) es de la T17.
"""

from __future__ import annotations

import unittest

import numpy as np

from tests.support.package import import_geoblender
from tests.unit.design import test_breaklines_pit as cases

breaklines = import_geoblender("design.breaklines")

TOLERANCE_M = 1e-3
"""CE-028-04: la cota de cada rotura de cabeza y de pie, a ±1 mm de la de su berma."""


class PitBreaklinesReferenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.found = breaklines.from_pit(cases.pit_rows(), [cases.ramp_sides()])
        cls.berms = {round(level, 9) for bench in range(cases.BENCHES) for level in cases.levels(bench)}

    def test_ce_028_04_crests_and_toes_at_the_real_level_of_their_berm(self) -> None:
        """CE-028-04: cada cabeza y cada pie, a la cota de su berma (287,4 + k·7,3 m) a ±1 mm en todos sus vértices, con la altura del
        banco (7,3 m) y su número."""
        fixed = [line for line in self.found.lines if line.kind in ("toe", "crest")]
        self.assertEqual(len(fixed), 2 * cases.BENCHES)
        for line in fixed:
            foot, crest = cases.levels(line.bench)
            wanted = foot if line.kind == "toe" else crest
            with self.subTest(kind=line.kind, bench=line.bench):
                self.assertLessEqual(abs(line.level_m - wanted), TOLERANCE_M)
                self.assertLessEqual(float(np.max(np.abs(line.xyz[:, 2] - wanted))), TOLERANCE_M)
                self.assertAlmostEqual(line.bench_height_m, cases.HEIGHT_M, delta=TOLERANCE_M)
        wanted_levels = [round(level, 9) for bench in range(cases.BENCHES) for level in cases.levels(bench)]
        self.assertEqual(sorted(round(line.level_m, 9) for line in fixed), sorted(wanted_levels))

    def test_ce_028_04_no_breakline_at_a_multiple_of_5_without_a_berm(self) -> None:
        """CE-028-04: ninguna rotura de cota fija cae en un múltiplo de 5 (no hay ninguna berma en uno) y todas las
        cotas son las de las bermas; ningún vértice de cabeza o de pie está a menos de 1 mm de un múltiplo de 5."""
        for line in self.found.lines:
            if line.level_m is None:
                continue
            with self.subTest(kind=line.kind, bench=line.bench):
                self.assertIn(round(line.level_m, 9), self.berms)
                remainder = np.abs(line.xyz[:, 2] - 5.0 * np.round(line.xyz[:, 2] / 5.0))
                self.assertGreater(float(remainder.min()), TOLERANCE_M)

    def test_ce_028_04_the_ramp_is_of_variable_level_with_its_grade(self) -> None:
        """CE-028-04 y RF-028-16: la rampa da su pie y su cabeza de rampa **sin cota** (``level_m`` vacío), con la Z de la rasante (de la
        berma de abajo a la de arriba, pasando por cotas que no son de ninguna berma) y su pendiente, 9,5 %."""
        ramps = [line for line in self.found.lines if line.kind.startswith("ramp_")]
        self.assertEqual(sorted(line.kind for line in ramps), ["ramp_crest", "ramp_toe"])
        foot, crest = cases.levels(0)
        for line in ramps:
            with self.subTest(kind=line.kind):
                self.assertIsNone(line.level_m)
                self.assertAlmostEqual(line.gradient_pct, cases.GRADIENT_PCT, delta=1e-6)
                self.assertEqual(float(line.xyz[0, 2]), foot)
                self.assertAlmostEqual(float(line.xyz[-1, 2]), crest, delta=1e-9)
                inside = line.xyz[1:-1, 2]
                self.assertTrue(bool(np.all((inside > foot) & (inside < crest))))
        self.assertEqual(dict(self.found.discarded), {})


class FilteredPitBreaklinesReferenceTest(PitBreaklinesReferenceTest):
    """CE-028-04 con los filtros de D-5 (T20; RF-028-19): las mismas comprobaciones sobre lo que guarda ``des.breaklines``."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.raw = cls.found
        cls.found = breaklines.filter_breaklines(cls.raw, breaklines.SOURCE_PIT, breaklines.BreaklineFilters())

    def test_the_filters_only_simplify(self) -> None:
        """RF-028-19: ninguna rotura de la corta se descarta; cada una conserva un subconjunto de sus vértices, con sus extremos."""
        self.assertEqual(len(self.found.lines), len(self.raw.lines))
        for got, want in zip(self.found.lines, self.raw.lines, strict=True):
            with self.subTest(kind=got.kind, bench=got.bench):
                self.assertLessEqual({tuple(point) for point in got.xyz.tolist()}, {tuple(point) for point in want.xyz.tolist()})
                self.assertEqual((got.xyz[0].tolist(), got.xyz[-1].tolist()), (want.xyz[0].tolist(), want.xyz[-1].tolist()))


if __name__ == "__main__":
    unittest.main()
