# SPDX-License-Identifier: GPL-3.0-or-later
"""Las fases y los avances (spec 022, T39; HU-022-5; RF-022-28; D-1, H-6; plan 022 §5.3.3 y §5.5) en el catálogo de comandos.

- La entrada ``R-50`` (Fases y avances) lleva **las ocho órdenes** de la 022 (y, desde la T54, una novena, «Volver a pedir las toneladas…», A-8): «Definir fases…», «Comprobar fases…» (nueva), «Reparar fases…» (nueva, H-6), «Vértices replanteables de las fases…»,
  «Cubicar por fase y banco», «Plan de avances…» (``res_edit_stages``, que pasa de R-54 a R-50 con D-1 y H-6), «Avances por periodo…» y «Exportar el plan…» (nueva); **entregada desde la T40** (que trae las clases reales de las tres de las fases;
  las otras cinco llegaron con las tareas T41 a T43: desde la T43 ninguna es provisional).
- ``R-54`` se queda con «Animar la evolución» (D-1: lo demás pasó a R-50) y las conchas son de ``R-49`` (plan 022 §5.5).
- El menú Planificación las muestra **en el orden de BS §8.10** y el menú contextual «Fase ▾» lleva también «Comprobar fases…» y «Reparar fases…».
"""

import tomllib
import unittest

from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR

catalog = import_geoblender("core.catalog")

DATA = EXTENSION_DIR / "core" / "catalog" / "data"
HOME = "GEOBLENDER_MT_ui_scheduling"
INTERNAL_COMMANDS = tuple(f"geoblender.{name}" for name in ("res_edit_plan_plan", "res_edit_plan_period", "res_edit_plan_front", "res_edit_plan_fill", "res_edit_plan_production",
                                                            "res_remove_plan_item", "res_show_plan_findings"))
PLAN_COMMANDS = {  # orden → (rótulo en inglés, rótulo en español, acción, frecuencia, en segundo plano)
    "geoblender.res_define_phases": ("Define phases…", "Definir fases…", "H", 2, False),
    "geoblender.res_check_phases": ("Check phases…", "Comprobar fases…", "D", 1, False),
    "geoblender.res_repair_phases": ("Repair phases…", "Reparar fases…", "D", 1, False),
    "geoblender.res_report_phase_vertices": ("Stake-out vertices of the phases…", "Vértices replanteables de las fases…", "D", 1, False),
    "geoblender.res_compute_phase_volumes": ("Volumes by phase and bench", "Cubicar por fase y banco", "A", 2, False),
    "geoblender.res_edit_stages": ("Advances plan…", "Plan de avances…", "P", 2, False),
    "geoblender.res_compute_advances": ("Advances by period…", "Avances por periodo…", "D", 2, True),
    "geoblender.res_carry_roads": ("Bring the roads to the next advance…", "Traer las pistas al avance siguiente…", "D", 1, True),
    "geoblender.res_ask_advance_tonnage": ("Ask for the tonnage again…", "Volver a pedir las toneladas…", "D", 0, True),
    "geoblender.res_export_plan_csv": ("Export the plan…", "Exportar el plan…", "D", 1, False),
}
"""Las órdenes de R-50: sus rótulos, su acción y su frecuencia (BS §8.10)."""
PHASES_GROUP = ("geoblender.res_define_phases", "geoblender.res_check_phases", "geoblender.res_repair_phases", "geoblender.res_create_phases_from_shells",
                "geoblender.res_report_phase_vertices", "geoblender.res_compute_phase_volumes")
"""El grupo «Fases» del menú Planificación, en su orden."""
ADVANCES_GROUP = ("geoblender.res_edit_production", "geoblender.res_edit_stages", "geoblender.res_compute_advances", "geoblender.res_carry_roads",
                  "geoblender.res_remove_advance_ramp", "geoblender.res_ask_advance_tonnage", "geoblender.res_export_plan_csv",
                  "geoblender.res_animate_phases")
"""El grupo «Avance y producción», en su orden (con «Quitar una rampa de un avance…», de la spec 032, T32, tras «Traer las pistas al avance siguiente…»)."""
PHASE_CONTEXT = ("geoblender.res_compute_phase_volumes", "geoblender.res_check_phases", "geoblender.res_repair_phases", "geoblender.res_report_phase_vertices",
                 "geoblender.ui_show_context_panel", "geoblender.res_animate_phases")
"""El menú contextual «Fase ▾», en su orden (PC §3.12)."""


class PlanCatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cat = catalog.load()

    def test_r50_has_the_eight_orders_of_the_022_and_is_delivered_since_t40(self) -> None:
        """RF-022-28, D-1, H-6, A-8: la entrada ``R-50`` lleva exactamente las ocho órdenes de la 022 (las nuevas, «Comprobar fases…», «Reparar fases…» y «Exportar el plan…», entre ellas) y, desde la T54,
        «Volver a pedir las toneladas…» (cuando las toneladas encadenadas fallan o un K las deja obsoletas); sigue con su título
        y **entregada** desde la T40: las ocho tienen ya su clase real (las tres de las fases, T40; las demás, T41 a T43: ninguna provisional)."""
        entry = self.cat.entries["R-50"]
        self.assertEqual((entry.title, entry.title_es), ("Phases and advances", "Fases y avances"))
        self.assertTrue(entry.delivered)
        self.assertEqual(sorted(command.key for command in self.cat.commands.values() if command.entry == "R-50" and command.kind == "operator"), sorted(PLAN_COMMANDS))
        self.assertEqual(sorted(command.key for command in self.cat.commands.values() if command.entry == "R-50" and command.kind == "internal"), sorted(INTERNAL_COMMANDS),
                         "las seis internas del panel «Plan de avances» (T42) y la ventana de hallazgos (T44): sin entrada de menú")
        self.assertEqual(catalog.entry_text(self.cat, "R-50", "es"), "R-50 · Fases y avances")

    def test_each_order_has_its_labels_action_and_description_in_both_languages(self) -> None:
        """RF-022-28, UI-34, UI-37: cada una es de ``res``, con su casa en Planificación, su acción, su frecuencia y su trabajo en segundo plano; su rótulo acaba en «…» si abre un diálogo (y no si
        no lo abre) en los dos idiomas; y su descripción dice qué hace, en español y en inglés, y no se repite."""
        for key, (label, label_es, action, frequency, background) in PLAN_COMMANDS.items():
            with self.subTest(key=key):
                command = self.cat.commands[key]
                self.assertEqual((command.module, command.kind, command.home), ("res", "operator", HOME))
                self.assertEqual((command.label, command.label_es), (label, label_es))
                self.assertEqual((command.action, command.frequency, command.background), (action, frequency, background))
                self.assertEqual(command.label.endswith("…"), command.label_es.endswith("…"))
                self.assertGreater(len(command.description), 30)
                self.assertGreater(len(command.description_es), 30)
                self.assertNotEqual(command.description, command.description_es)
                self.assertNotEqual(command.description_es, command.label_es)

    def test_the_stages_command_moved_from_r54_to_r50_with_its_new_name(self) -> None:
        """RF-022-28, D-1, H-6: ``res_edit_stages`` ya no es «Etapas…» de R-54 sino «Plan de avances…» de R-50 (el editor del plan: periodos, frentes, rellenos, producción y restauración); R-54 se
        queda con «Animar la evolución» y nada más, y las conchas son de R-49 (plan 022 §5.5), con las dos de la 018."""
        stages = self.cat.commands["geoblender.res_edit_stages"]
        self.assertEqual((stages.entry, stages.label_es), ("R-50", "Plan de avances…"))
        for word in ("period", "front", "fill"):
            self.assertIn(word, stages.description.lower())
        operators = [command for command in self.cat.commands.values() if command.kind in ("operator", "internal")]
        self.assertEqual(sorted(command.key for command in operators if command.entry == "R-54"), ["geoblender.res_animate_phases"])
        self.assertEqual(sorted(command.key for command in operators if command.entry == "R-49"),
                         ["geoblender.des_compare_with_shell", "geoblender.des_design_pit_from_shell", "geoblender.res_create_phases_from_shells"])
        self.assertFalse(self.cat.entries["R-49"].delivered)
        self.assertFalse(self.cat.entries["R-54"].delivered)

    def test_the_scheduling_menu_lists_them_in_the_order_of_bs(self) -> None:
        """RF-022-28 (BS §8.10, plan 022 §5.5): el grupo «Fases» lleva Definir, Comprobar, Reparar, las conchas, Vértices y Cubicar, en ese orden; y «Avance y producción», la producción (R-51),
        el plan de avances, los avances por periodo, volver a pedir las toneladas (T54), exportar el plan y animar la evolución."""
        menu = self.cat.menus[HOME]
        groups = {group.label_es: [item.key for item in group.items if item.key is not None] for group in menu.groups}
        self.assertEqual(tuple(groups["Fases"]), PHASES_GROUP)
        self.assertEqual(tuple(groups["Avance y producción"]), ADVANCES_GROUP)
        for key in PLAN_COMMANDS:
            self.assertEqual(sum(1 for group in groups.values() for found in group if found == key), 1, f"{key} sale una vez en el menú")

    def test_the_phase_context_menu_has_the_two_new_orders(self) -> None:
        """RF-022-28 (PC §3.12): el menú contextual «Fase ▾» lleva Cubicar, Comprobar fases…, Reparar fases…, Vértices replanteables…, Orden y periodo… y Animar la evolución, en ese orden, y sus dos
        iconos (Cubicar y Vértices replanteables) no cambian."""
        spec = self.cat.contexts["PHASE"]
        self.assertEqual(spec.id, "GEOBLENDER_MT_res_context_phase")
        self.assertEqual(tuple(item.key for item in spec.items), PHASE_CONTEXT)
        self.assertEqual(tuple(item.key for item in spec.icons), ("geoblender.res_compute_phase_volumes", "geoblender.res_report_phase_vertices"))

    def test_nothing_in_the_data_calls_the_stages_command_etapas(self) -> None:
        """D-1, H-6: «Etapas…» y su descripción de R-54 («restauración diferida por etapa») ya no están en los datos del catálogo (los comentarios no cuentan)."""
        data = {path.name: "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#")) for path in DATA.rglob("*.toml")}
        for text in ('"Etapas…"', "Stages…", "Faces, fills and deferred reclamation by stage"):
            self.assertFalse([name for name, content in data.items() if text in content], text)
        raw = tomllib.loads((DATA / "menus" / "10_scheduling.toml").read_text(encoding="utf-8"))
        keys = [item["key"] for group in raw["menu"][0]["group"] for item in group.get("item", []) if "key" in item]
        self.assertEqual(keys.count("geoblender.res_edit_stages"), 1)


if __name__ == "__main__":
    unittest.main()
