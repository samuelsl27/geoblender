# SPDX-License-Identifier: GPL-3.0-or-later
"""La colocación sin solapes de los nombres de la vista previa de una pista (spec 017, T50; hallazgo H3-3 del H3; HU-017-1; RF-017-26, RF-015-26).

``design.label_layout.place_labels`` es una función **pura** (sin ``bpy``, sin ``blf``): recibe los sitios (px) y los anchos de los nombres, la altura del texto y el rango de cada uno, y dice
**cuáles se dibujan**: se ponen primero los de más rango (los que no tienen rango, siempre) y se salta el que cae a menos de una altura de texto de otro ya puesto (su caja se solapa con la de
aquel). Las pruebas, con posiciones hechas a mano, en el orden de sus letras:

- (a) el origen y su primer tramo a unos 3 m (a 520 m de la cámara, unos píxeles): se dibuja el origen y se salta el tramo; igual el destino y el último; los tramos de 1 m entre sí;
- (b) un solo nombre se dibuja siempre; los que están a una altura de texto o más (o a un lado del otro) se dibujan todos;
- (c) entre iguales gana el primero; el de más rango gana aunque esté después, y el tramo más empinado sobrevive a los de su alrededor;
- (d) los que no tienen rango no se saltan nunca (como los nombres de lo que se apoya en la pista y los de las demás vistas previas) y los demás los esquivan;
- (e) lo que no es de la función (listas de distinto largo, una altura que no es positiva) es un error del programa.
"""

from __future__ import annotations

import unittest

from tests.support.package import import_geoblender

label_layout = import_geoblender("design.label_layout")
place_labels = label_layout.place_labels

HEIGHT = 12.0
"""La altura del texto de la prueba (px)."""
WIDTH = 150.0
"""El ancho de un nombre de la prueba (px)."""


class PlaceLabelsTest(unittest.TestCase):
    """``place_labels`` con casos a mano."""

    def test_a_what_falls_on_another_is_skipped_the_origin_and_the_destination_first(self) -> None:
        """RF-017-26 (H3-3): el origen y su primer tramo a 3 m —a 520 m de distancia, 2 px de por medio— se solapan: se dibuja el origen y se salta el tramo; el destino y el último, igual; tres tramos de
        1 m entre sí (1 px), uno solo; y los nombres lejanos se dibujan todos: origen, destino y un tramo del medio."""
        origin, first, middle, last, destination = (100.0, 300.0), (101.0, 301.5), (400.0, 300.0), (698.0, 299.0), (700.0, 300.0)
        points = [origin, first, middle, last, destination]
        ranks = [2, 0, 0, 0, 2]
        self.assertEqual(place_labels(points, [WIDTH] * 5, HEIGHT, ranks), [0, 2, 4])
        tiny = [(500.0, 100.0), (501.0, 100.0), (502.0, 100.5), (503.0, 99.5)]
        self.assertEqual(place_labels(tiny, [WIDTH] * 4, HEIGHT, [0] * 4), [0], "tramos de 1 m: se dibuja uno")

    def test_b_a_single_label_and_the_ones_a_text_height_apart_or_side_by_side_are_all_drawn(self) -> None:
        """RF-017-26 (H3-3): un solo nombre (un solo tramo) se dibuja; dos a una altura de texto de distancia (sin tocarse) o más, también; y dos en la misma línea pero uno a la derecha del otro (sin
        que se solapen sus cajas), también; sin ninguno, nada."""
        self.assertEqual(place_labels([(10.0, 10.0)], [WIDTH], HEIGHT, [0]), [0])
        self.assertEqual(place_labels([], [], HEIGHT, []), [])
        self.assertEqual(place_labels([(10.0, 10.0), (12.0, 10.0 + HEIGHT)], [WIDTH] * 2, HEIGHT, [0, 0]), [0, 1], "a justo una altura: no se tocan")
        self.assertEqual(place_labels([(10.0, 10.0), (12.0, 10.0 + HEIGHT - 0.5)], [WIDTH] * 2, HEIGHT, [0, 0]), [0], "a menos de una altura: se solapan")
        self.assertEqual(place_labels([(10.0, 10.0), (10.0 + WIDTH, 10.0)], [WIDTH] * 2, HEIGHT, [0, 0]), [0, 1], "uno a continuación del otro")
        self.assertEqual(place_labels([(10.0, 10.0), (10.0 + WIDTH - 1.0, 10.0)], [WIDTH] * 2, HEIGHT, [0, 0]), [0], "uno monta sobre el otro")
        self.assertEqual(place_labels([(10.0, 10.0), (500.0, 10.0), (10.0, 400.0)], [WIDTH] * 3, HEIGHT, [0, 0, 0]), [0, 1, 2])

    def test_c_the_first_wins_among_equals_the_higher_rank_wins_and_the_steepest_survives(self) -> None:
        """RF-017-26 (H3-3): entre dos de igual rango se dibuja el primero; el de más rango gana aunque esté después (el origen sobre el tramo que lo tapaba); y entre seis tramos que se tapan
        entre sí, el más empinado (rango 1) es el que queda, con el origen y el destino (rango 2) aparte; el resultado sale en el orden de los nombres."""
        self.assertEqual(place_labels([(10.0, 10.0), (11.0, 10.0)], [WIDTH] * 2, HEIGHT, [0, 0]), [0])
        self.assertEqual(place_labels([(10.0, 10.0), (11.0, 10.0)], [WIDTH] * 2, HEIGHT, [0, 1]), [1])
        stretches = [(300.0 + index, 200.0) for index in range(6)]
        points = [(100.0, 500.0), *stretches, (900.0, 500.0)]
        ranks = [2, 0, 0, 1, 0, 0, 0, 2]
        self.assertEqual(place_labels(points, [WIDTH] * 8, HEIGHT, ranks), [0, 3, 7])

    def test_d_a_label_without_rank_is_never_skipped_and_the_others_avoid_it(self) -> None:
        """RF-017-26, RF-015-26 (H3-3): el nombre sin rango (``None``: lo de las demás vistas previas y lo que se apoya en la pista) se dibuja siempre, aunque se solape con otro sin rango, y los que
        tienen rango se saltan si caen sobre él; sin ningún rango, todos se dibujan."""
        points = [(10.0, 10.0), (11.0, 10.0), (12.0, 10.0)]
        self.assertEqual(place_labels(points, [WIDTH] * 3, HEIGHT, [None, None, None]), [0, 1, 2])
        self.assertEqual(place_labels(points, [WIDTH] * 3, HEIGHT, [0, None, 1]), [1], "los de rango esquivan al que no lo tiene")
        self.assertEqual(place_labels(points, [WIDTH] * 3, HEIGHT, [5, None, 7]), [1])
        self.assertEqual(place_labels(points, [WIDTH] * 3, HEIGHT), [0, 1, 2], "sin rangos: todos")

    def test_e_what_the_function_does_not_take_is_an_error_of_the_program(self) -> None:
        """Una altura que no es positiva o listas de distinto largo no son de la función: ``ValueError``."""
        for bad in ({"points": [(0.0, 0.0)], "widths": [1.0, 2.0], "height": HEIGHT, "ranks": [0]},
                    {"points": [(0.0, 0.0)], "widths": [1.0], "height": HEIGHT, "ranks": [0, 1]},
                    {"points": [(0.0, 0.0)], "widths": [1.0], "height": 0.0, "ranks": [0]},
                    {"points": [(0.0, 0.0)], "widths": [1.0], "height": float("nan"), "ranks": [0]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                place_labels(**bad)


class SpreadLabelsTest(unittest.TestCase):
    """``spread_labels`` (spec 022, T62; M-6): lo que cae sobre otro se **desplaza** hasta un sitio libre, no se salta."""

    def test_f_a_label_that_falls_on_another_moves_down_to_a_free_place_instead_of_being_skipped(self) -> None:
        """RF-022-30 (M-6): «Resto» y «A1 · F2» caían en el mismo sitio del centro y uno tapaba al otro: el segundo se coloca una altura de texto más abajo, el primero no se mueve; ninguna
        caja se solapa con otra."""
        points = [(300.0, 300.0), (300.0, 300.0), (305.0, 301.0)]
        found = label_layout.spread_labels(points, [WIDTH] * 3, HEIGHT)
        self.assertEqual([item[0] for item in found], [0, 1, 2], "se dibujan todos")
        self.assertEqual((found[0][1], found[0][2]), (300.0, 300.0), "el primero no se mueve")
        boxes = [(x, y, x + WIDTH, y + HEIGHT) for _index, x, y in found]
        for index, one in enumerate(boxes):
            for other in boxes[index + 1:]:
                self.assertFalse(one[0] < other[2] and other[0] < one[2] and one[1] < other[3] and other[1] < one[3], f"{one} tapa a {other}")

    def test_g_what_does_not_collide_stays_where_it_is_and_the_displacement_is_bounded(self) -> None:
        """RF-022-30 (M-6): los que no se solapan se quedan en su sitio; el desplazamiento tiene un tope (``steps`` alturas): con más amontonados que sitios, el que no cabe se salta (y los demás se leen)."""
        far = [(0.0, 0.0), (400.0, 0.0), (0.0, 100.0)]
        self.assertEqual(label_layout.spread_labels(far, [WIDTH] * 3, HEIGHT), [(0, 0.0, 0.0), (1, 400.0, 0.0), (2, 0.0, 100.0)])
        crowd = [(50.0, 50.0)] * 20
        found = label_layout.spread_labels(crowd, [WIDTH] * 20, HEIGHT, steps=3)
        self.assertLessEqual(len(found), 7, "como mucho el sitio y tres a cada lado")
        self.assertGreater(len(found), 1)
        for _index, _x, y in found:
            self.assertLessEqual(abs(y - 50.0), 3 * HEIGHT + 1e-9, "no se aleja más del tope")

    def test_h_the_labels_without_rank_stay_and_the_others_move_around_them(self) -> None:
        """RF-022-30 (M-6): como en ``place_labels``, lo que no tiene rango (``None``) no se mueve nunca y los demás lo esquivan; el rango manda sobre el orden."""
        points = [(10.0, 10.0), (10.0, 10.0), (10.0, 10.0)]
        found = label_layout.spread_labels(points, [WIDTH] * 3, HEIGHT, [0, None, 5])
        moved = {index: (x, y) for index, x, y in found}
        self.assertEqual(moved[1], (10.0, 10.0), "sin rango: no se mueve")
        self.assertEqual(moved[2][0], 10.0)
        self.assertEqual(abs(moved[2][1] - 10.0), HEIGHT, "el de más rango, el primero en moverse: una altura")
        self.assertNotEqual(moved[0], moved[2])

    def test_i_what_the_function_does_not_take_is_an_error_of_the_program(self) -> None:
        """Listas de distinto largo, una altura que no es positiva o unos pasos que no son un entero de 0 o más: ``ValueError``."""
        for bad in ({"points": [(0.0, 0.0)], "widths": [1.0, 2.0], "height": HEIGHT},
                    {"points": [(0.0, 0.0)], "widths": [1.0], "height": 0.0},
                    {"points": [(0.0, 0.0)], "widths": [1.0], "height": HEIGHT, "steps": -1},
                    {"points": [(0.0, 0.0)], "widths": [1.0], "height": HEIGHT, "steps": 1.5}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                label_layout.spread_labels(**bad)


if __name__ == "__main__":
    unittest.main()
