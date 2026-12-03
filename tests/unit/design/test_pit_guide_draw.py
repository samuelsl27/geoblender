# SPDX-License-Identifier: GPL-3.0-or-later
"""La guía dibujada en la vista, antes de guardarla (spec 032, T17; HU-032-1; RF-032-24, D-9; plan 032 S-3; UI-09).

Lo puro de ``design.pit_guide_draw``: lo que se comprueba antes de escribir nada (el nombre, dos vértices distintos, que no se corte, las
revueltas en vértices interiores) con su rechazo en los dos idiomas, y la capa de una sola línea que se guarda (como una importada: su número,
su nombre y sus revueltas). Guardarla en un proyecto (la operación ``des.draw_pit_guide`` y la capa ``gis_fea_``), en
``tests/blender/test_des_pit_guide_draw.py``. Los valores son de prueba, inventados.
"""

from __future__ import annotations

import unittest

import numpy as np

from tests.support.package import import_geoblender

draw = import_geoblender("design.pit_guide_draw")
messages = import_geoblender("design.messages")
provenance = import_geoblender("design.provenance")

BASE = np.array((500000.0, 4100000.0))
GUIDE = BASE + np.array(((0.0, 0.0), (40.0, 0.0), (40.0, 30.0), (0.0, 30.0)))


class CheckDrawnGuideTest(unittest.TestCase):
    def rejected(self, *args: object) -> object:
        with self.assertRaises(messages.DesignError) as caught:
            draw.check_drawn_guide(*args)
        return caught.exception

    def test_a_good_guide_gives_its_points_in_plan(self) -> None:
        """RF-032-24: una guía de cuatro vértices con una revuelta en el 3 vale; da sus puntos en planta (las Z de la superficie no cuentan)."""
        with_z = np.column_stack([GUIDE, np.full(len(GUIDE), 412.5)])
        found = draw.check_drawn_guide("GUÍA RAMPA ESTE", with_z, (3,))
        self.assertEqual(found.shape, (4, 2))
        self.assertTrue(np.array_equal(found, GUIDE))
        self.assertEqual(found.dtype, np.float64)

    def test_b_what_does_not_hold_is_rejected_with_its_cause(self) -> None:
        """UI-09: sin letras ni cifras en el nombre, con menos de dos vértices distintos, cortándose a sí misma o con una revuelta en el primero o en
        el último vértice: el rechazo dice la guía, lo que falla y qué hacer, en los dos idiomas."""
        cases = {
            "des.pit_guide_draw_name": ("  -- ", GUIDE, ()),
            "des.pit_guide_draw_short": ("Guía", np.vstack([GUIDE[:1], GUIDE[:1] + 0.0005]), ()),
            "des.pit_guide_draw_crosses": ("Guía", np.vstack([GUIDE, BASE + np.array((20.0, -10.0))]), ()),
            "des.pit_guide_draw_switchback": ("Guía", GUIDE, (4,)),
        }
        for code, args in cases.items():
            with self.subTest(code=code):
                error = self.rejected(*args)
                self.assertEqual(error.code, code)
                self.assertNotIn("?", error.text)
                self.assertTrue(error.text_in("en"))
                self.assertNotIn("{", error.text_in("en"))
        self.assertEqual(self.rejected("Guía", GUIDE, (1,)).code, "des.pit_guide_draw_switchback")
        self.assertIn("x = 500015 m, y = 4100000 m", self.rejected("Guía", np.vstack([GUIDE, BASE + np.array((20.0, -10.0))])).text)
        self.assertIn("del 2 al 3", self.rejected("Guía", GUIDE, (4,)).text)

    def test_c_the_layer_of_one_line(self) -> None:
        """RF-032-24: la capa que se guarda es de una sola línea, número 1, con su nombre en «nombre» (como una importada: la corta la elige por
        él) y los números de sus revueltas en «revueltas»."""
        layer = draw.drawn_layer("GUÍA RAMPA ESTE", GUIDE, (3, 2, 3))
        self.assertEqual((layer.kind, layer.fids, len(layer.parts[0])), ("line", (1,), 1))
        self.assertTrue(np.array_equal(layer.parts[0][0][0], GUIDE))
        self.assertEqual(layer.values[draw.NAME_COLUMN], ("GUÍA RAMPA ESTE",))
        self.assertEqual(layer.values[draw.SWITCHBACKS_COLUMN], ("2 3",))
        self.assertEqual(draw.switchback_text(()), "")

    def test_d_the_operation_is_of_the_project_and_in_its_list(self) -> None:
        """S-3: la operación ``des.draw_pit_guide`` es de proyecto, sin repetición, la lanza «Guardar la guía dibujada…» y está en la lista
        cerrada de las operaciones de proyecto de la corta."""
        found = {item.op_type: item for item in provenance.PIT_PROJECT_OPERATIONS}
        item = found["des.draw_pit_guide"]
        self.assertEqual((item.scope, item.recompute, item.reproduce, item.repeatable), ("project", None, None, False))
        self.assertEqual(item.commands, ("geoblender.des_save_pit_guide",))
        self.assertEqual(draw.DRAW_PIT_GUIDE, provenance.DRAW_PIT_GUIDE)


if __name__ == "__main__":
    unittest.main()
