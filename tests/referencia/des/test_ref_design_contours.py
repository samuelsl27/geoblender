# SPDX-License-Identifier: GPL-3.0-or-later
"""Caso de referencia de las curvas de diseño (spec 028, T14; RF-028-15; CE-028-05; D-4; plan 028 §5.4 A4).

Una corta escalonada sintética (inventada) en una rejilla de 1 m: fondo a 270 m, cuatro bermas llanas de 8 m a 280, 290, 300 y
310 m y coronación a 320 m, con caras de 10 m de alto en 4 m. Sus zonas llanas llevan una ondulación de medio milímetro alrededor de
su cota redonda, como una superficie calculada o importada, que nunca es plana al bit. Reglas inventadas: curvas cada 1 m, maestras
cada 5 m, simplificación de 0,2 m y longitud mínima de 2,5 m.

- **CE-028-05**: con el desfase del diseño (−0,25 m, D-4), la longitud de las maestras que cae sobre una zona llana (dentro de un
  cuadro de cuatro nodos llanos) es ≤ 0,5 % de la de todas; sin desfase (el de la 006), la curva trazada a la cota justa deambula por
  la berma y esa parte es claramente mayor.
- Cada maestra tiene Z = su cota nominal bit a bit, y los vértices de las demás están sobre la superficie a ≤ 1 mm (RF-006-18).
"""

from __future__ import annotations

import unittest

import numpy as np

from tests.support.package import import_geoblender
from tests.unit.design import test_design_contours as cases

design_contours = import_geoblender("design.design_contours")
gis_raster = import_geoblender("gis.raster")

RULES = {"interval_m": 1.0, "index_every_m": 5.0, "simplify_m": 0.2, "min_length_m": 2.5}
RIPPLE_M = 5e-4


class DesignContoursReferenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raster, cls.flat = cases.stepped_pit(ripple_m=RIPPLE_M)
        cls.offset = design_contours.design_contours(cls.raster, **RULES)
        cls.plain = design_contours.design_contours(cls.raster, index_offset_m=0.0, **RULES)

    def test_ce_028_05_index_lines_off_the_berms(self) -> None:
        """CE-028-05 (RF-028-15, D-4): con el desfase, ≤ 0,5 % de la longitud de las maestras sobre las zonas llanas; sin él, más del
        5 %, diez veces el umbral."""
        on_flat, total = cases.flat_share(self.offset, self.flat)
        plain_flat, plain_total = cases.flat_share(self.plain, self.flat)
        self.assertGreater(total, 1000.0)
        self.assertLessEqual(on_flat / total, 0.005)
        self.assertGreater(plain_flat / plain_total, 0.05)
        levels = sorted({line.elevation for line in self.offset if line.is_index})
        self.assertEqual(levels, [275.0, 280.0, 285.0, 290.0, 295.0, 300.0, 305.0, 310.0, 315.0, 320.0])

    def test_index_at_their_level_and_the_others_on_the_surface(self) -> None:
        """RF-028-15, RF-006-18: cada maestra, con Z = su cota nominal bit a bit; cada vértice de las demás, sobre la superficie
        interpolada a ≤ 1 mm."""
        for line in self.offset:
            with self.subTest(elevation=line.elevation, index=line.is_index):
                self.assertTrue(np.all(line.xyz[:, 2] == line.elevation))
                if not line.is_index:
                    found = gis_raster.sample(self.raster, line.xyz[:, :2])
                    self.assertLessEqual(float(np.max(np.abs(found - line.elevation))), 1e-3)


if __name__ == "__main__":
    unittest.main()
