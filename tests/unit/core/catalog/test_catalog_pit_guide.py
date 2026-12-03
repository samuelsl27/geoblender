# SPDX-License-Identifier: GPL-3.0-or-later
"""La rampa de la corta por guía (spec 032, T16; HU-032-1; RF-032-24; plan 032 §5.3.3 y §5.5; UI-06, UI-34, UI-37) en el catálogo de comandos.

- La entrada ``032`` (Rampa de la corta por guía) tiene su título en los dos idiomas y **entrega** su orden de menú: «Rampa por guía…»
  (``des_pit_guide_ramp``), con su clase real.
- «Rampa por guía…» va en Diseño ▸ Corta por bancos **justo después de «Rampa…»** (la ventana de las definiciones de rampa de la 018, que
  gana el tipo «Por guía»): es de ``des``, abre un diálogo (acción ``D``) y su rótulo acaba en «…» en los dos idiomas.
- Las seis órdenes de la 018 siguen en su orden y siguen siendo de la ``018``: la de la 032 solo se intercala.
"""

import unittest

from tests.support.package import import_geoblender

catalog = import_geoblender("core.catalog")

PIT_MENU = "GEOBLENDER_MT_des_pit"
GUIDE_RAMP = "geoblender.des_pit_guide_ramp"
TITLE_032 = ("Pit ramp by guide", "Rampa de la corta por guía")
PIT_ORDERS = ("geoblender.des_create_pit", "geoblender.des_expand_bench", "geoblender.des_edit_pit_ramp", GUIDE_RAMP, "geoblender.des_edit_pit_rose",
              "geoblender.des_pit_skyline", "geoblender.des_pit_surface", "geoblender.des_design_pit_from_shell", "geoblender.des_compare_with_shell")
"""Las órdenes del submenú «Corta por bancos», en su orden: las seis de la 018 con «Rampa por guía…» tras «Rampa…», y las dos de R-49."""


class PitGuideCatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cat = catalog.load()

    def test_entry_032_delivers_its_order(self) -> None:
        """RF-032-24: la entrada ``032`` tiene el título de la spec en los dos idiomas, está entregada y lleva **una** orden de menú, «Rampa por guía…», y las dos
        internas de dibujar la guía en la vista (T17): «Dibujar la guía en la vista…» (el botón del diálogo) y «Guardar la guía dibujada…»; y (T32) «Quitar una rampa de un
        avance…», en Planificación."""
        entry = self.cat.entries["032"]
        self.assertEqual((entry.title, entry.title_es), TITLE_032)
        self.assertTrue(entry.delivered)
        self.assertEqual(catalog.entry_text(self.cat, "032", "es"), f"032 · {TITLE_032[1]}")
        found = {command.key: command.kind for command in self.cat.commands.values() if command.entry == "032"}
        self.assertEqual(found, {GUIDE_RAMP: "operator", "geoblender.des_draw_pit_guide": "internal", "geoblender.des_save_pit_guide": "internal",
                                 "geoblender.res_remove_advance_ramp": "operator"})

    def test_the_order_is_in_the_pit_submenu_after_the_ramps(self) -> None:
        """RF-032-24, UI-06, UI-37: «Rampa por guía…» es de ``des``, abre un diálogo y está en Diseño ▸ Corta por bancos justo después de «Rampa…»; su rótulo acaba en «…» y
        su descripción dice qué hace, en los dos idiomas y sin repetir el rótulo. Las órdenes del submenú, contadas y en su orden."""
        command = self.cat.commands[GUIDE_RAMP]
        self.assertEqual((command.entry, command.module, command.kind, command.home), ("032", "des", "operator", PIT_MENU))
        self.assertEqual((command.label, command.label_es), ("Guided ramp…", "Rampa por guía…"))
        self.assertEqual((command.action, command.frequency, command.background), ("D", 1, False))
        self.assertGreater(len(command.description), 30)
        self.assertGreater(len(command.description_es), 30)
        self.assertNotEqual(command.description, command.description_es)
        self.assertNotEqual(command.description_es, command.label_es)
        menu = self.cat.menus[PIT_MENU]
        keys = [item.key for group in menu.groups for item in group.items if item.key is not None]
        self.assertEqual(keys, list(PIT_ORDERS))
        self.assertEqual(len(keys), 9)

    def test_the_ramp_window_still_belongs_to_018(self) -> None:
        """RF-032-24 (DIFF-018q): «Rampa…» sigue siendo de la ``018``; su descripción ya dice los tres tipos (la espiral, el zigzag y la rampa por guía)."""
        command = self.cat.commands["geoblender.des_edit_pit_ramp"]
        self.assertEqual(command.entry, "018")
        self.assertIn("por guía", command.description_es)
        self.assertIn("guide", command.description)


if __name__ == "__main__":
    unittest.main()
