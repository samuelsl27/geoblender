# SPDX-License-Identifier: GPL-3.0-or-later
"""Los hallazgos de las fases y de los avances para su ventana (spec 022, T44; HU-022-4; RF-022-03, RF-022-04, RF-022-18, RF-022-19, RF-022-21, RF-022-30; UI-07, UI-08, UI-09, UI-13, UI-34).

``reserves.plan_findings`` es el dominio de lectura de «Hallazgos del plan…»: de un hallazgo del dominio (``PhaseFinding``, ``AdvanceFinding``) o de una fila guardada (``res_pfn_``, ``res_afn_``) saca un
**tipo** (un texto, nunca la clave del mensaje), de quién es, su lugar y lo que mide, con **un formato por magnitud**, en el idioma de Geoblender, y arma la lista con sus filtros y su causa de estar vacía.
Sin proyecto: lo que se comprueba, **a mano**, son los textos y los filtros; los lectores del proyecto los prueba ``tests/blender/test_plan_findings.py`` (con proyecto).
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from tests.support import ui_strings as us
from tests.support.package import import_geoblender

findings = import_geoblender("reserves.plan_findings")
phases_model = import_geoblender("reserves.phases_model")
plan_model = import_geoblender("reserves.plan_model")
phases_layer = import_geoblender("reserves.phases_layer")
advance_layer = import_geoblender("reserves.advance_layer")
messages = import_geoblender("reserves.messages")
i18n = import_geoblender("core.i18n")

THIN = chr(0x202F)


def plain(text: str) -> str:
    return text.replace(THIN, " ")


PLACE = (700_011.0, 4_400_109.5)
GAP = phases_model.PhaseFinding("res.phase_gap", phase="A", other="B", place=PLACE, area_m2=5.75, values={"value": "5,75", "place": "x", "phases": "A, B"})
OVERLAP = phases_model.PhaseFinding("res.phase_overlap", phase="A", other="B", place=(700_020.0, 4_400_020.0), area_m2=0.85, values={"phase": "A", "other": "B", "value": "0,85", "place": "x"})
SLIVER = phases_model.PhaseFinding("res.phase_sliver", phase="C", place=(700_030.0, 4_400_030.0), area_m2=12.5, width_m=1.5, values={"phase": "C", "value": "12,5", "width": "1,5", "place": "x"})
UNASSIGNED = phases_model.PhaseFinding("res.phase_unassigned", place=(700_040.0, 4_400_040.0), area_m2=300.0, values={"value": "300", "place": "x"})
WALL = plan_model.AdvanceFinding("res.advance_wall", "a2", "f1", place=PLACE, length_m=10.0, max_diff_m=4.5, values={"advance": "Año 2", "place": "x", "value": "87", "face": "75"})
DEFICIT = plan_model.AdvanceFinding("res.advance_capacity_deficit", "a2", volume_m3=33_538.4, values={"period": "Año 2", "waste": 49_538.4, "capacity": 16_000.0, "value": 33_538.4})
STAGES = plan_model.AdvanceFinding("res.advance_stages_diff", "", values={"phase": "A", "value": "1", "diff": "2", "tolerance": "0,5"})
PERIODS, FRONTS = {"a1": "Año 1", "a2": "Año 2"}, {"f1": "Frente oeste"}


class EntryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(i18n.set_language, i18n.language())
        i18n.set_language("es")

    def test_a_the_type_is_a_text_and_never_the_key_of_the_message(self) -> None:
        """RF-022-04, RF-022-18, RF-022-19, RF-022-21, UI-08: cada tipo de hallazgo se llama con un texto de la persona («Astilla», «Hueco», «Solape», «Área desfasada», «Pared», «Berma estrecha»,
        «Excavación fuera de lugar», «Relleno sin declarar», «Banco sin berma comunicada», «Curva de revuelta sobre relleno»…), ninguno con la clave del mensaje, en español y en inglés; un tipo
        que no está en la tabla se llama «Hallazgo de…»."""
        expected = {"res.phase_sliver": "Astilla", "res.phase_gap": "Hueco", "res.phase_overlap": "Solape", "res.phase_area_stale": "Área desfasada", "res.advance_wall": "Pared",
                    "res.advance_berm_narrow": "Berma estrecha", "res.advance_dig_outside": "Excavación fuera de lugar", "res.advance_mdt_rises": "Relleno sin declarar",
                    "res.advance_bench_no_access": "Banco sin berma comunicada", "res.advance_turn_on_fill": "Curva de revuelta sobre relleno",
                    "res.advance_berm_unchecked": "Berma sin comprobar"}
        for code, text in expected.items():
            with self.subTest(code=code):
                self.assertEqual(findings.type_text(code), text)
        for language in ("es", "en"):
            i18n.set_language(language)
            for code in findings._TYPES:
                with self.subTest(code=code, language=language):
                    shown = findings.type_text(code)
                    self.assertTrue(shown and "res." not in shown and "_" not in shown, shown)
                    self.assertEqual(shown != code, True)
            self.assertEqual(i18n.translate("en", "Sliver"), "Sliver")
        i18n.set_language("es")
        self.assertEqual(findings.type_text("res.phase_algo_nuevo"), "Hallazgo de las fases")
        self.assertEqual(findings.type_text("res.advance_algo_nuevo"), "Hallazgo de los avances")
        self.assertNotEqual(findings.type_text("res.advance_wall"), findings.type_text("res.advance_berm_narrow"))

    def test_b_a_phase_finding_lists_its_type_its_phases_its_place_and_its_magnitudes_with_one_format_each(self) -> None:
        """RF-022-03, RF-022-04, UI-07: el hueco de 5,75 m² entre A y B sale con su tipo, las dos fases, el lugar (X e Y absolutas con dos decimales) y el área con dos decimales y su unidad; la astilla, con su
        área y su ancho; lo que no tiene, no sale."""
        entry = findings.phase_entry(GAP)
        self.assertEqual((entry.scope, entry.kind_text, entry.phase, entry.other, entry.blocking), (findings.SCOPE_PHASES, "Hueco", "A", "B", False))
        self.assertEqual(entry.subject_text, "Fases «A» y «B»")
        self.assertEqual(plain(entry.place_text or ""), "Lugar: X 700 011,00 · Y 4 400 109,50")
        self.assertEqual(plain(" ".join(entry.magnitudes)), "Área 5,75 m²")
        self.assertEqual(entry.short_text, "Hueco · A, B")
        sliver = findings.phase_entry(SLIVER)
        self.assertEqual(plain(" ".join(sliver.magnitudes)), "Área 12,50 m² Ancho 1,50 m")
        self.assertEqual(sliver.subject_text, "Fase «C»")
        self.assertEqual(findings.phase_entry(OVERLAP).magnitudes, ("Área 0,85 m²",))

    def test_c_a_blocking_finding_says_so_with_text_and_one_without_place_says_why(self) -> None:
        """RF-022-03, UI-31, UI-13: lo que impide crear la partición lo dice con texto (no solo con color); un hallazgo sin lugar dice que es de toda la partición y no ofrece «Ir a»."""
        blocked = findings.phase_entry(UNASSIGNED)
        self.assertTrue(blocked.blocking)
        self.assertIn("Impide crear la partición", " ".join(blocked.lines))
        self.assertEqual(blocked.subject_text, "Toda la partición")
        warned = findings.phase_entry(GAP)
        self.assertNotIn("Impide", " ".join(warned.lines))
        nowhere = findings.advance_entry(STAGES, PERIODS, FRONTS)
        self.assertIsNone(nowhere.place)
        self.assertIsNone(nowhere.place_text)
        self.assertIn("No tiene lugar: es de todo el plan", " ".join(nowhere.lines))
        self.assertEqual(nowhere.radius_basis_m2, 0.0)

    def test_d_an_advance_finding_has_the_names_of_the_person_and_its_magnitudes(self) -> None:
        """RF-022-19, RF-022-20, UI-07, UI-08: la pared del Año 2 en el Frente oeste sale con los nombres que dio la persona (no los códigos), su longitud y su diferencia máxima con un formato; el déficit
        de capacidad, sin frente y con su volumen; un nombre que no se conoce sale con su código."""
        wall = findings.advance_entry(WALL, PERIODS, FRONTS)
        self.assertEqual((wall.scope, wall.kind_text, wall.advance, wall.advance_name, wall.front, wall.front_name), (findings.SCOPE_ADVANCES, "Pared", "a2", "Año 2", "f1", "Frente oeste"))
        self.assertEqual(wall.subject_text, "Avance «Año 2» · frente «Frente oeste»")
        self.assertEqual(wall.short_text, "Pared · Año 2 · Frente oeste")
        self.assertEqual(plain(" ".join(wall.magnitudes)), "Longitud 10,00 m Diferencia máxima 4,50 m")
        deficit = findings.advance_entry(DEFICIT, PERIODS, FRONTS)
        self.assertEqual(deficit.subject_text, "Avance «Año 2»")
        self.assertEqual(plain(" ".join(deficit.magnitudes)), "Volumen 33 538,4 m³")
        self.assertEqual(findings.advance_entry(STAGES, PERIODS, FRONTS).subject_text, "Todo el plan")
        unknown = findings.advance_entry(WALL, {}, {})
        self.assertEqual((unknown.advance_name, unknown.front_name), ("a2", "f1"))
        for item in (wall, deficit, unknown):
            self.assertNotIn("res.", item.report_text)

    def test_e_the_radius_of_go_to_comes_from_the_area_or_the_length(self) -> None:
        """RF-022-30: el lugar de «Ir a» lleva su radio por el área del hallazgo o, sin ella, por un cuadrado de su longitud; sin ninguna, el mínimo."""
        self.assertEqual(findings.phase_entry(GAP).radius_basis_m2, 5.75)
        self.assertEqual(findings.advance_entry(WALL, PERIODS, FRONTS).radius_basis_m2, 100.0)
        self.assertEqual(findings.advance_entry(DEFICIT, PERIODS, FRONTS).radius_basis_m2, 0.0)

    def test_f_the_text_follows_the_language_and_a_stored_row_gives_the_same_entry_as_the_calculation(self) -> None:
        """UI-34, RF-022-04: en inglés la lista sale en inglés (el texto guardado está solo en español, no se usa); y una fila guardada (``res_pfn_``, ``res_afn_``) da **la misma entrada** que el hallazgo
        del cálculo del que salió."""
        row = phases_layer.finding_layer_rows((GAP,))[0]
        self.assertEqual(findings.phase_entry(row), findings.phase_entry(GAP))
        advance_row = advance_layer.finding_rows((WALL,))[0]
        self.assertEqual(findings.advance_entry(advance_row, PERIODS, FRONTS), findings.advance_entry(WALL, PERIODS, FRONTS))
        i18n.set_language("en")
        entry = findings.advance_entry(WALL, PERIODS, FRONTS)
        self.assertEqual((entry.kind_text, entry.subject_text), ("Wall", "Advance «Año 2» · front «Frente oeste»"))
        self.assertTrue(plain(" ".join(entry.magnitudes)).startswith("Length 10.00 m"), entry.magnitudes)
        self.assertIn("Place: X 700,011.00", plain(entry.place_text or ""))
        self.assertEqual(findings.phase_entry(GAP).subject_text, "Phases «A» and «B»")


class ListTest(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(i18n.set_language, i18n.language())
        i18n.set_language("es")
        self.listed = findings.FindingList(findings.SCOPE_ADVANCES, "Plan de la cantera", "V01", tuple(findings.advance_entry(item, PERIODS, FRONTS) for item in (WALL, DEFICIT, STAGES)))
        self.phases = findings.FindingList(findings.SCOPE_PHASES, "Fases", "V01", tuple(findings.phase_entry(item) for item in (GAP, OVERLAP, SLIVER)))

    def test_a_the_types_and_the_advances_that_have_findings_are_listed_in_order(self) -> None:
        """RF-022-18, RF-022-19: los tipos y los avances (o las fases) que tienen algún hallazgo salen por el orden en que aparecen, con su nombre, y el filtro lleva el rótulo de lo que filtra."""
        self.assertEqual([text for _code, text in self.listed.kinds], ["Pared", "Déficit de capacidad", "Avances distintos de la cubicación directa"])
        self.assertEqual(self.listed.subjects, (("a2", "Año 2"),), "el hallazgo de todo el plan no es de ningún avance")
        self.assertEqual([key for key, _name in self.phases.subjects], ["A", "B", "C"], "el hueco y el solape son de dos fases cada uno")
        self.assertEqual((self.listed.subject_label, self.phases.subject_label), ("Avance", "Fase"))

    def test_b_filtering_by_type_and_by_advance_or_phase(self) -> None:
        """RF-022-30: filtrar por tipo y por avance o fase deja solo los que cumplen los dos; sin filtro, todos y en su orden."""
        self.assertEqual(len(self.listed.matching()), 3)
        self.assertEqual([item.code for item in self.listed.matching(subject="a2")], ["res.advance_wall", "res.advance_capacity_deficit"])
        self.assertEqual([item.code for item in self.listed.matching(kind="res.advance_wall")], ["res.advance_wall"])
        self.assertEqual(self.listed.matching(kind="res.advance_wall", subject="a1"), ())
        self.assertEqual([item.code for item in self.phases.matching(subject="B")], ["res.phase_gap", "res.phase_overlap"])
        self.assertEqual([item.code for item in self.phases.matching(subject="C")], ["res.phase_sliver"])

    def test_c_an_empty_list_says_why_and_what_to_do(self) -> None:
        """UI-13: sin hallazgos, la lista dice por qué y qué hacer: ninguno en este avance, ninguno con el filtro, un cálculo sin hallazgos, una partición sin ninguno guardado y unos avances sin capa de
        hallazgos (calcúlelos de nuevo); con algo que enseñar, no dice nada."""
        self.assertEqual(self.listed.empty_text(), "")
        self.assertEqual(self.listed.empty_text(subject="a2"), "")
        self.assertEqual(self.listed.empty_text(subject="a1"), "No hay hallazgos en este avance")
        self.assertEqual(self.phases.empty_text(subject="Z"), "No hay hallazgos en esta fase")
        self.assertIn("Ningún hallazgo coincide con el filtro", self.listed.empty_text(kind="res.advance_no_restored"))
        held = findings.FindingList(findings.SCOPE_PHASES, "Comprobación", "", (), held=True, title="Comprobación de «dibujada»")
        self.assertIn("El cálculo abierto no tiene hallazgos", held.empty_text())
        stored = findings.FindingList(findings.SCOPE_PHASES, "Fases de la cantera", "V01", ())
        self.assertIn("«Fases de la cantera» no tiene hallazgos", stored.empty_text())
        missing = findings.FindingList(findings.SCOPE_ADVANCES, "Plan de la cantera", "V01", (), layer=False)
        self.assertIn("No hay hallazgos guardados para «Plan de la cantera»", missing.empty_text())
        self.assertIn("calcule", missing.empty_text())
        for text in (held.empty_text(), stored.empty_text(), missing.empty_text(), self.listed.empty_text(subject="a1")):
            self.assertEqual(us.violations(text), [], text)

    def test_d_where_says_the_origin_and_the_version(self) -> None:
        """UI-25: de dónde son se dice con el nombre de la persona y la versión; el cálculo abierto, con su título."""
        self.assertEqual(self.listed.where, "Plan «Plan de la cantera» · V01")
        self.assertEqual(self.phases.where, "Partición «Fases» · V01")
        held = findings.held_phase_findings((GAP,), title="Comprobación de «dibujada»")
        self.assertEqual(held.where, "Cálculo abierto: Comprobación de «dibujada»")
        self.assertTrue(held.held)
        self.assertEqual(len(held.entries), 1)

    def test_e_the_open_calculation_of_the_advances_takes_the_names_from_its_plan(self) -> None:
        """RF-022-18: la lista de un cálculo de avances abierto toma los nombres de los periodos y de los frentes del plan (``shown``)."""
        plan = SimpleNamespace(shown="Plan de la cantera", periods=(SimpleNamespace(code="a1", shown="Año 1"), SimpleNamespace(code="a2", shown="Año 2")),
                               fronts=(SimpleNamespace(code="f1", shown="Frente oeste"),))
        listed = findings.held_advance_findings((WALL, DEFICIT), plan, title="Plan de la cantera", version="V01")
        self.assertTrue(listed.held)
        self.assertEqual([item.subject_text for item in listed.entries], ["Avance «Año 2» · frente «Frente oeste»", "Avance «Año 2»"])
        self.assertEqual(listed.name, "Plan de la cantera")


class CheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(i18n.set_language, i18n.language())
        i18n.set_language("es")

    def test_a_a_partition_that_adds_up_passes_and_says_so(self) -> None:
        """RF-022-01, RF-022-30, UI-25: tres fases de 10.000 m² en un recinto de 30.000 m² pasan la comprobación (error relativo ≤ 10⁻⁹), con su texto."""
        found = findings.PartitionCheck(3, 30_000.0, 30_000.0 * (1 + 1e-12))
        self.assertTrue(found.ok)
        self.assertIn("Comprobación de la partición superada", plain(found.text))
        self.assertIn("sin huecos ni solapes", found.text)

    def test_b_a_partition_that_does_not_add_up_fails_with_its_cause(self) -> None:
        """RF-022-01, RF-022-04, UI-09, UI-25: si la suma difiere del recinto (un hueco de 5,75 m²), la comprobación falla y dice la diferencia con su signo y su unidad y que hay un hueco o un solape."""
        found = findings.PartitionCheck(3, 30_000.0 - 5.75, 30_000.0)
        self.assertFalse(found.ok)
        text = plain(found.text)
        self.assertIn("Comprobación de la partición no superada", text)
        self.assertIn("diferencia −5,75 m²", text)
        self.assertIn("un hueco o un solape", text)
        over = findings.PartitionCheck(3, 30_000.85, 30_000.0)
        self.assertIn("diferencia +0,85 m²", plain(over.text))

    def test_c_without_the_area_of_the_enclosure_it_cannot_be_checked_and_says_why(self) -> None:
        """UI-13: sin el área del recinto guardada no se puede decir; la ficha lo dice y no aprueba ni suspende."""
        found = findings.PartitionCheck(3, 30_000.0, None)
        self.assertIsNone(found.ok)
        self.assertIsNone(found.difference_m2)
        self.assertIn("no se guardó el área de su recinto", found.text)
        self.assertIsNone(findings.PartitionCheck(0, 0.0, 0.0).ok, "un recinto de área 0 no se compara")

    def test_d_the_texts_have_no_internal_key_in_either_language(self) -> None:
        """UI-08, UI-34: ni el texto de la comprobación ni el de un hallazgo llevan una clave interna, en español y en inglés."""
        for language in ("es", "en"):
            i18n.set_language(language)
            texts = [findings.PartitionCheck(3, 29_994.25, 30_000.0).text, findings.PartitionCheck(3, 30_000.0, 30_000.0).text, findings.PartitionCheck(3, 1.0, None).text]
            for item in (findings.phase_entry(GAP), findings.advance_entry(WALL, PERIODS, FRONTS), findings.advance_entry(STAGES)):
                texts += [*item.lines, item.report_text, item.short_text]
            for text in texts:
                with self.subTest(language=language, text=text):
                    self.assertEqual(us.violations(text), [])
        self.assertEqual(messages.MESSAGES["res.phase_gap"].severity, "warning")


if __name__ == "__main__":
    unittest.main()
