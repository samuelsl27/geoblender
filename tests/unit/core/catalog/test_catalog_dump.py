# SPDX-License-Identifier: GPL-3.0-or-later
"""Los destinos del estéril y el balance de tierras (spec 031, T28; HU-031-1, HU-031-2; RF-031-22; P-17; plan 031 §5.3.3 y §5.5; UI-06, UI-13, UI-34) en el catálogo de comandos.

- La entrada ``031`` (Destinos del estéril y balance de tierras) lleva **las cinco órdenes** de la spec: «Gestor de rellenos…» (``des_edit_fills``), «Escombrera por tongadas…» (``des_design_waste_dump``),
  «Balance de tierras…» (``res_compute_balance``, que **sustituye** a la provisional ``des_show_earthworks_balance``, P-17), «Estado de los destinos…» (``des_stage_dumps``) y «Cerrar al volumen del
  balance…» (``des_close_dump_to_balance``); está **entregada** (cada una tiene su clase real).
- «Relleno mínimo de un talud…» (``des_fill_slope``) **sigue en R-39 y provisional** (S-2, H-17): ``R-39`` no se entrega.
- Restauración ▸ Rellenos y escombreras las dibuja (y Volumetría ▸ Materiales y balance, por ``ref``, la del balance); ninguna ``des_show_earthworks_balance`` queda en los datos.

RF-031-22 sigue en ``PENDING`` del guardián de cobertura hasta que la T31 cierre las órdenes (la T28 solo catalogó y puso su estado): por eso los métodos de esta prueba **no lo citan**.

**T30:** las órdenes **internas** del panel «Rellenos y escombreras» (los diálogos de cada fila: ``des_edit_dump`` y las seis ``res_edit_balance_*``/``res_remove_balance_item``) entran en la misma entrada
``031`` con ``kind = internal`` (sin entrada de menú: las lanzan los botones del panel), como las del plan de avances en R-50.
"""

import unittest

from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR

catalog = import_geoblender("core.catalog")

DATA = EXTENSION_DIR / "core" / "catalog" / "data"
RECLAMATION = "GEOBLENDER_MT_ui_reclamation"
VOLUMETRICS = "GEOBLENDER_MT_ui_volumetrics"
DUMP_COMMANDS = {  # orden → (módulo, rótulo en inglés, rótulo en español, acción, frecuencia, en segundo plano)
    "geoblender.des_edit_fills": ("des", "Fill manager…", "Gestor de rellenos…", "P", 3, False),
    "geoblender.des_design_waste_dump": ("des", "Waste dump by lifts…", "Escombrera por tongadas…", "D", 2, False),
    "geoblender.res_compute_balance": ("res", "Earthworks balance…", "Balance de tierras…", "P", 3, False),
    "geoblender.des_stage_dumps": ("des", "State of the dumps…", "Estado de los destinos…", "D", 2, False),
    "geoblender.des_close_dump_to_balance": ("des", "Close to the volume of the balance…", "Cerrar al volumen del balance…", "D", 1, False),
}
"""Las órdenes de la 031: su módulo, sus rótulos, su acción y su frecuencia (BS §8.8)."""
INTERNAL_COMMANDS = {  # orden interna → (módulo, rótulo en inglés, rótulo en español)
    "geoblender.des_edit_dump": ("des", "Waste dump", "Destino del estéril"),
    "geoblender.res_edit_balance_plan": ("res", "Balance plan", "Plan del balance"),
    "geoblender.res_edit_balance_period": ("res", "Period", "Periodo"),
    "geoblender.res_edit_balance_opening": ("res", "Open dumps", "Destinos abiertos"),
    "geoblender.res_edit_balance_adjustment": ("res", "Surplus and re-excavation", "Excedentes y re-excavación"),
    "geoblender.res_edit_balance_use": ("res", "Fill of another entity", "Relleno de otra entidad"),
    "geoblender.res_remove_balance_item": ("res", "Remove from the balance plan", "Quitar del plan del balance"),
    "geoblender.res_export_balance_csv": ("res", "Export the balance…", "Exportar el balance…"),  # T31: el CSV de lo registrado; no es operación
}
"""Las órdenes internas del panel «Rellenos y escombreras» (T30): sin entrada de menú."""
RECLAMATION_GROUP = ("geoblender.des_edit_fills", "geoblender.des_fill_slope", "geoblender.des_design_waste_dump", "geoblender.res_compute_balance", "geoblender.des_stage_dumps",
                     "geoblender.des_close_dump_to_balance")
"""El grupo «Rellenos y escombreras» de Restauración, en su orden: «Relleno mínimo de un talud…» sigue donde estaba (S-2)."""


class DumpCatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cat = catalog.load()

    def test_entry_031_has_the_five_orders_and_is_delivered(self) -> None:
        """P-17 (plan 031 §5.5): la entrada ``031`` lleva exactamente las cinco órdenes de la spec, con su título en los dos idiomas, y está **entregada** (cada una tiene su clase real; las provisionales
        son las del resto de R-39)."""
        entry = self.cat.entries["031"]
        self.assertEqual((entry.title, entry.title_es), ("Waste dumps and earthworks balance", "Destinos del estéril y balance de tierras"))
        self.assertTrue(entry.delivered)
        self.assertEqual(sorted(command.key for command in self.cat.commands.values() if command.entry == "031" and command.kind == "operator"), sorted(DUMP_COMMANDS))
        self.assertEqual(sorted(command.key for command in self.cat.commands.values() if command.entry == "031" and command.kind == "internal"), sorted(INTERNAL_COMMANDS))
        self.assertEqual(catalog.entry_text(self.cat, "031", "es"), "031 · Destinos del estéril y balance de tierras")

    def test_each_order_has_its_labels_action_and_description_in_both_languages(self) -> None:
        """UI-34, UI-37 (plan 031 §5.5): cada una es una orden con su casa en Restauración, su módulo, su acción y su frecuencia; su rótulo acaba en «…» (todas abren un diálogo o un panel) en los dos idiomas y su
        descripción dice qué hace, en español y en inglés, sin repetirse."""
        for key, (module, label, label_es, action, frequency, background) in DUMP_COMMANDS.items():
            with self.subTest(key=key):
                command = self.cat.commands[key]
                self.assertEqual((command.module, command.kind, command.home), (module, "operator", RECLAMATION))
                self.assertEqual((command.label, command.label_es), (label, label_es))
                self.assertEqual((command.action, command.frequency, command.background), (action, frequency, background))
                self.assertTrue(command.label.endswith("…") and command.label_es.endswith("…"))
                self.assertGreater(len(command.description), 30)
                self.assertGreater(len(command.description_es), 30)
                self.assertNotEqual(command.description, command.description_es)
                self.assertNotEqual(command.description_es, command.label_es)

    def test_the_internal_orders_of_the_panel_have_no_menu_entry_and_their_labels_in_both_languages(self) -> None:
        """UI-06, UI-37 (T30, plan 031 §5.5): cada orden interna del panel «Rellenos y escombreras» es de la 031 y de su módulo, sin casa en un menú, con su rótulo y su descripción en los dos idiomas (sin
        «…»: es el título de un diálogo corto) y ninguna sale en un menú."""
        listed = {item.key for menu in self.cat.menus.values() for group in menu.groups for item in group.items if item.key is not None}
        for key, (module, label, label_es) in INTERNAL_COMMANDS.items():
            with self.subTest(key=key):
                command = self.cat.commands[key]
                self.assertEqual((command.module, command.kind, command.home, command.entry), (module, "internal", "", "031"))
                self.assertEqual((command.label, command.label_es), (label, label_es))
                self.assertGreater(len(command.description), 30)
                self.assertGreater(len(command.description_es), 30)
                self.assertNotEqual(command.description, command.description_es)
                self.assertNotIn(key, listed, "una orden interna no sale en ningún menú")

    def test_the_slope_fill_stays_provisional_in_r39(self) -> None:
        """S-2, H-17: «Relleno mínimo de un talud…» **sigue en R-39** (sin entregar: provisional, «Disponible en R-39 · …»); ninguna otra orden la usa."""
        self.assertFalse(self.cat.entries["R-39"].delivered)
        self.assertEqual(sorted(command.key for command in self.cat.commands.values() if command.entry == "R-39"), ["geoblender.des_fill_slope"])

    def test_the_balance_replaces_the_provisional_one_in_both_menus(self) -> None:
        """P-17: ``des_show_earthworks_balance`` ya no existe en el catálogo ni en sus datos; ``res_compute_balance`` es la orden de Restauración ▸ Rellenos y escombreras y Volumetría ▸ Materiales y
        balance la nombra por ``ref`` (el comando se define una sola vez, en su casa)."""
        self.assertNotIn("geoblender.des_show_earthworks_balance", self.cat.commands)
        for path in DATA.rglob("*.toml"):
            text = "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))
            self.assertNotIn("des_show_earthworks_balance", text, path.name)
        keys = {group.label_es: [item.key for item in group.items if item.key is not None] for group in self.cat.menus[VOLUMETRICS].groups}
        self.assertEqual(sum(1 for found in keys["Materiales y balance"] if found == "geoblender.res_compute_balance"), 1)
        self.assertEqual(self.cat.commands["geoblender.res_compute_balance"].home, RECLAMATION)

    def test_the_reclamation_menu_lists_the_group_in_order(self) -> None:
        """(plan 031 §5.5): el grupo «Rellenos y escombreras» lleva el gestor, el relleno mínimo (provisional), la escombrera, el balance y, añadidas, el estado de los destinos y el cierre
        al volumen del balance, en ese orden; cada orden sale una vez en el menú."""
        groups = {group.label_es: [item.key for item in group.items if item.key is not None] for group in self.cat.menus[RECLAMATION].groups}
        self.assertEqual(tuple(groups["Rellenos y escombreras"]), RECLAMATION_GROUP)
        for key in DUMP_COMMANDS:
            self.assertEqual(sum(1 for group in groups.values() for found in group if found == key), 1, f"{key} sale una vez en el menú")


if __name__ == "__main__":
    unittest.main()
