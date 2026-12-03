# SPDX-License-Identifier: GPL-3.0-or-later
"""«Rampa por guía…» sobre un proyecto, como prueba de **hito** (spec 032, T16; HU-032-1; RF-032-02, RF-032-24, RF-015-16; plan 032 §5.3.3 y §5.5; UI-09, UI-13).

El proyecto de ``test_des_pit_guide.py`` (:class:`~tests.blender.test_des_pit_guide.GuideProject`: la corta «Corta guía» con su rampa por guía): crearlo lleva unos
segundos, así que va al paso «hito» de ``tools/check.py --completo`` (las pruebas del diálogo sin proyecto están en ``test_des_pit_guide_ui.py``). Los valores son
**de prueba**. Las pruebas, en el orden de sus letras sobre el mismo estado.

- RF-032-24, UI-13 (a): con el proyecto en escritura y la versión activa, la orden está disponible; la lista de cortas del diálogo ofrece la corta y la de capas, la de la guía.
- RF-032-02, RF-015-16 (b): «Rampa por guía…» crea la rampa por guía con sus valores (los de lista en su texto canónico) y **la añade a la corta**: su código entra en las
  rampas de la corta, que queda **obsoleta con esa causa** (el parámetro); la ventana de las rampas la enseña con sus valores como se leen, sin el texto JSON (UI-08).
- UI-09 (c): una corta que no es de la versión, o un valor tecleado sin su forma, se rechaza con su causa y **no escribe nada**.

Se ejecuta con ``tools/run_blender_tests.py --patron "milestone_*.py"`` (paso «hito»).
"""

import unittest
from typing import Any

import bpy

from tests.blender import test_des_pit_guide as base

PERSON, SOURCE, REASON = base.PERSON, base.SOURCE, "Prueba del diálogo de la rampa por guía"


class PitGuideDialogProjectTest(base.GuideProject, unittest.TestCase):
    """«Rampa por guía…» sobre la corta de la rampa por guía."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.des_pit = base._module("bl.ops.des_pit")
        cls.des_panels = base._module("bl.ui.des_panels")
        cls.store = base._module("core.params").ParameterStore(cls.project)
        cls.des_pit.refresh_ramp_choices(cls.project)

    def counts(self) -> tuple[int, ...]:
        return tuple(int(self.rows(f"SELECT count(*) FROM {table}")[0][0]) for table in ("gb_operation", "gb_parameter", "des_pit_ramp"))

    def run_order(self, **values: Any) -> set[str]:
        given = {"name": "RAMPA OESTE", "gradient": "10", "road_profile": self.road, "guide_layer": base.GUIDES, "guide_feature": "Guía este", "levels": "401 404",
                 "guide_mode": "widen", "deviation": "5", "margin": "0,5", "hump": "0", "landings": "@20 5", "kind": "ADOPTADO", "source": SOURCE, "source_kind": "DOCUMENT",
                 "decided_by": PERSON, "reason": REASON, "scope": "PROJECT", **values}
        return bpy.ops.geoblender.des_pit_guide_ramp(**given)

    def test_a_the_order_and_its_lists(self) -> None:
        """RF-032-24, UI-13: disponible con el proyecto en escritura y la versión activa; la corta y la capa de la guía, en sus listas (UI-04)."""
        self.assertTrue(bpy.ops.geoblender.des_pit_guide_ramp.poll())
        self.des_pit.refresh_pit_list(self.project)
        self.assertIn(base.CODE, [item[0] for item in self.des_pit.pit_pick_items(None, None)])
        self.assertIn(base.GUIDES, [item[0] for item in self.des_pit.guide_layer_items(None, None)])

    def test_b_it_creates_the_ramp_and_adds_it_to_the_pit(self) -> None:
        """RF-032-02, RF-015-16: la rampa, con sus valores; la corta la lleva en sus rampas y queda obsoleta por ese parámetro; la ventana enseña sus valores como se leen."""
        params = base._module("design.params")
        current = self.current()
        self.assertEqual(self.stale(current), [])
        self.assertEqual(self.run_order(pit=base.CODE), {"FINISHED"})
        ((code,),) = self.rows("SELECT code FROM des_pit_ramp WHERE name = ?", "RAMPA OESTE")
        key = params.pitramp_key(code, params.PitRampParam.LANDINGS)
        self.assertEqual(self.store.get(key).value, '{"intermediate":[{"station":20.0,"length":5.0}],"final":null}')
        self.assertEqual(self.store.get(params.pitramp_key(code, params.PitRampParam.TYPE)).value, "guide")
        held = self.store.get(params.entity_key(base.CODE, params.PitParam.RAMPS), version=self.v01.uid).value
        self.assertEqual(sorted(part.strip() for part in held.split(",")), sorted((self.ramp, code)))
        self.assertIn("parameter_changed", [kind for kind, _subject in self.stale(current)])
        self.assertEqual(self.run_order(pit=base.CODE, name="RAMPA OESTE 2"), {"FINISHED"})  # otra más: la corta lleva las tres
        held = self.store.get(params.entity_key(base.CODE, params.PitParam.RAMPS), version=self.v01.uid).value
        self.assertEqual(len(held.split(",")), 3)
        view = bpy.context.window_manager.geoblender_design
        shown = next(item for item in view.pit_ramps if item.code == code)
        texts = [line.text for line in shown.parameters]
        self.assertFalse([text for text in texts if "{" in text], texts)
        self.assertIn("por guía", shown.summary)

    def test_c_what_is_not_valid_writes_nothing(self) -> None:
        """UI-09: una corta que no es de la versión y un valor sin su forma se rechazan con su causa y no escriben nada."""
        before = self.counts()
        with self.assertRaises(RuntimeError) as caught:
            self.run_order(pit="PIT-999", name="RAMPA X")
        self.assertIn("no es una corta", str(caught.exception))
        with self.assertRaises(RuntimeError) as caught:
            self.run_order(pit=base.CODE, name="RAMPA Y", landings="403")
        self.assertIn("no tiene la forma", str(caught.exception))
        self.assertEqual(self.counts(), before)


if __name__ == "__main__":
    unittest.main()
