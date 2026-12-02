# SPDX-License-Identifier: GPL-3.0-or-later
"""Dónde y con qué texto se rotulan las fases y los avances en la vista 3D (spec 022, T60; H3-4; RF-022-18, RF-022-19, RF-022-30; UI-28, UI-31).

``reserves.plan_labels`` son dos funciones puras:

- ``interior_point``: un punto **de dentro** de lo rotulado (una fase con sus huecos, el área de un avance), no el centroide: el de una «L», de un anillo y de una fase con un hueco cae fuera. Se comprueba
  contra **otra** implementación independiente (la regla del número de cruces de un rayo vertical) con formas a mano (cuadrado, «L», «U», anillo, dos partes) y con polígonos estrellados aleatorios a
  700 000 / 4 400 000 (coordenadas absolutas de UTM).
- ``bounded``: el texto de un hallazgo en la vista, en una línea y de ``MAX_LABEL_CHARS`` caracteres como mucho (en el H3, una línea de más de 600 px cruzaba la vista).
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from tests.support.package import import_geoblender

plan_labels = import_geoblender("reserves.plan_labels")

WEST, SOUTH = 700_000.0, 4_400_000.0


def ring(*points: tuple[float, float]) -> np.ndarray:
    return np.array([(WEST + x, SOUTH + y) for x, y in points], dtype=np.float64)


def inside(point: tuple[float, float], rings: list[np.ndarray]) -> bool:
    """Si ``point`` está dentro de lo que cercan ``rings`` (par e impar): un rayo **vertical** hacia arriba (otra implementación que la de ``interior_point``, que cruza con rectas horizontales)."""
    x, y = point
    crossings = 0
    for each in rings:
        for (x1, y1), (x2, y2) in zip(each, np.roll(each, -1, axis=0), strict=True):
            if (x1 <= x < x2) or (x2 <= x < x1):
                at = y1 + (x - x1) / (x2 - x1) * (y2 - y1)
                if at > y:
                    crossings += 1
    return crossings % 2 == 1


class InteriorPointTest(unittest.TestCase):
    def check(self, rings: list[np.ndarray]) -> tuple[float, float]:
        point = plan_labels.interior_point(rings)
        self.assertTrue(inside(point, rings), f"{point} no está dentro de lo cercado")
        return point

    def test_a_a_square_gives_its_centre(self) -> None:
        """H3-4: en un cuadrado, el medio; con el anillo abierto o cerrado, lo mismo."""
        square = ring((0, 0), (100, 0), (100, 100), (0, 100))
        point = self.check([square])
        self.assertAlmostEqual(point[0], WEST + 50.0, places=6)
        self.assertAlmostEqual(point[1], SOUTH + 50.0, places=6)
        self.assertEqual(plan_labels.interior_point([np.vstack([square, square[:1]])]), point)

    def test_b_the_centroid_of_an_l_and_of_a_ring_falls_outside_and_the_point_does_not(self) -> None:
        """H3-4: el centroide (la media de los vértices) de una «L» fina y de un anillo con hueco central cae **fuera** de lo rotulado (de ahí los rótulos fuera de su fase); el punto interior, dentro."""
        ell = ring((0, 0), (100, 0), (100, 10), (10, 10), (10, 100), (0, 100))
        mean = ell.mean(axis=0)
        self.assertFalse(inside((float(mean[0]), float(mean[1])), [ell]), "la media de los vértices de la «L» está fuera: el control positivo de la prueba")
        self.check([ell])
        outer = ring((0, 0), (100, 0), (100, 100), (0, 100))
        hole = ring((30, 30), (70, 30), (70, 70), (30, 70))
        centre = (WEST + 50.0, SOUTH + 50.0)
        self.assertFalse(inside(centre, [outer, hole]), "el centro del anillo es el hueco")
        point = self.check([outer, hole])
        self.assertFalse(inside(point, [hole]), "y no cae en el hueco")

    def test_c_a_u_shape_and_two_separate_parts(self) -> None:
        """H3-4: una «U» (el centro de su caja está en la boca) y una fase de dos partes (el centro cae entre las dos): el punto está en una de las partes."""
        shape_u = ring((0, 0), (90, 0), (90, 100), (60, 100), (60, 30), (30, 30), (30, 100), (0, 100))
        self.assertFalse(inside((WEST + 45.0, SOUTH + 60.0), [shape_u]))
        self.check([shape_u])
        left = ring((0, 0), (20, 0), (20, 20), (0, 20))
        right = ring((200, 0), (220, 0), (220, 20), (200, 20))
        self.assertFalse(inside((WEST + 110.0, SOUTH + 10.0), [left, right]))
        self.check([left, right])

    def test_d_the_widest_stretch_is_chosen(self) -> None:
        """H3-4: con una parte ancha y una cola estrecha, el punto cae en la parte ancha (donde cabe un nombre), no en la cola."""
        shape = ring((0, 0), (200, 0), (200, 100), (105, 100), (105, 500), (95, 500), (95, 100), (0, 100))
        point = self.check([shape])
        self.assertLessEqual(point[1] - SOUTH, 100.0, "en el cuerpo de 200 m, no en la cola de 10 m")

    def test_e_random_star_polygons_far_from_the_origin(self) -> None:
        """H3-4: 300 polígonos estrellados (cóncavos, con vértices a 700 000 / 4 400 000), con y sin hueco: el punto interior de cada uno está dentro según el rayo vertical, y es el mismo si se vuelve a pedir."""
        rng = np.random.default_rng(22)
        for case in range(300):
            count = int(rng.integers(5, 40))
            angles = np.sort(rng.uniform(0.0, 2.0 * math.pi, count))
            radii = rng.uniform(5.0, 100.0, count)
            outline = np.column_stack([WEST + 500.0 + radii * np.cos(angles), SOUTH + 500.0 + radii * np.sin(angles)])
            rings = [outline]
            if case % 3 == 0:
                rings.append(np.column_stack([WEST + 500.0 + 2.0 * np.cos(angles[:4]), SOUTH + 500.0 + 2.0 * np.sin(angles[:4])]))
            point = plan_labels.interior_point(rings)
            self.assertTrue(inside(point, rings), f"caso {case}: {point}")
            self.assertEqual(plan_labels.interior_point(rings), point)

    def test_f_what_has_no_surface_or_no_ring_is_an_error(self) -> None:
        """Una lista sin anillos, un anillo de 2 vértices o un anillo plano no tienen punto interior: ``ValueError`` (quien llama usa un vértice)."""
        for bad in ([], [ring((0, 0), (1, 1))], [ring((0, 0), (10, 0), (20, 0))]):
            with self.subTest(bad=len(bad)), self.assertRaises(ValueError):
                plan_labels.interior_point(bad)


class BoundedTest(unittest.TestCase):
    HALLAZGO = "Avance «A1»: una pared en torno a 700 011,00, 4 400 109,00 tiene 87,2° de inclinación, más que la cara de su perfil más la tolerancia"

    def test_a_a_short_text_is_the_same_and_a_long_one_is_cut_with_an_ellipsis(self) -> None:
        """H3-4: lo que cabe no cambia; un hallazgo largo (el del H3) queda en ``MAX_LABEL_CHARS`` caracteres como mucho, acaba en «…» y no corta una palabra por la mitad."""
        self.assertEqual(plan_labels.bounded("Una astilla de 12,5 m²"), "Una astilla de 12,5 m²")
        shown = plan_labels.bounded(self.HALLAZGO)
        self.assertLessEqual(len(shown), plan_labels.MAX_LABEL_CHARS)
        self.assertTrue(shown.endswith("…"))
        self.assertTrue(self.HALLAZGO.startswith(shown[:-1]), shown)
        size = len(shown) - 1
        self.assertFalse(self.HALLAZGO[size - 1].isalnum() and self.HALLAZGO[size].isalnum(), "no corta una palabra por la mitad")

    def test_b_the_limit_is_exact_and_one_line(self) -> None:
        """Un texto de justo el límite no se corta; con uno más, sí; los saltos de línea y los espacios repetidos se vuelven un espacio."""
        exact = "x" * plan_labels.MAX_LABEL_CHARS
        self.assertEqual(plan_labels.bounded(exact), exact)
        cut = plan_labels.bounded(exact + "y")
        self.assertEqual(len(cut), plan_labels.MAX_LABEL_CHARS)
        self.assertTrue(cut.endswith("…"))
        self.assertEqual(plan_labels.bounded("una\nlínea   partida"), "una línea partida")

    def test_c_a_bad_limit_is_a_program_error(self) -> None:
        for limit in (0, 1, -5, 2.5, True, "9"):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                plan_labels.bounded("texto", limit)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
