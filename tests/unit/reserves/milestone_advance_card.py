# SPDX-License-Identifier: GPL-3.0-or-later
"""La ficha de una fase y de un avance: lo guardado, sin calcular (spec 022, T37; HU-022-5; RF-022-30; UI-07, UI-08, UI-25, UI-31; plan 022 §5.5; ADR-0034).

Sobre el proyecto de la cantera de ``milestone_advance_tonnage_op`` (rejilla de 2 m, V01 con su partición ``av01`` de tres fases —la C no cuenta—, un plan de 4 periodos × 2 frentes con sus avances y sus toneladas
encadenadas). La ficha (``reserves.advance_card``) **lee y presenta**: ni recalcula una cifra ni abre una superficie. Lo que se comprueba:

- **De una fase**: su nombre, su orden, su papel, si cuenta para la producción o es el resto, el área y el perímetro de **su geometría** y sus vértices, **tal como están guardados** (la columna de
  ``res_phs_`` y las cifras de la base de datos, no un cálculo), cada cifra con su **tipo** y sus **marcas**, la partición y su versión, si está al día o **obsoleta con su causa**, y sus hallazgos con
  el lugar al que lleva «Ir a».
- **De un avance**: el periodo y su orden, las fechas y los años, la posición del frente, lo alcanzado, el objetivo y la diferencia, si el contorno está **fijado**, las cifras por material, por banco y
  por fase (las áreas a dos estados) y las toneladas (estéril × K, capacidad y déficit) con su tipo y sus marcas, **su MDT con las pistas que se le hayan grabado**, el estado con su causa y los hallazgos.
- **Sin calcular y sin claves a la vista**: la ficha no importa nada del cálculo, no falla con el cálculo y las superficies desactivados y ninguna línea lleva una clave interna (UI-08).

**Paso «hito» (T63; B-2, DIFF-022g; plan 022 §7.4, errata del 28/11/2026):** esta prueba con proyecto era ``test_advance_card.py`` y pasó a ``milestone_advance_card.py``: el «verde» (``tools/check.py``) no la descubre y la ejecuta el paso «hito» de ``--completo`` (la publicación lo pide siempre), para que el coste de la 022 en el «verde» no pase de ≈ +15 s. Se conservan todas sus pruebas y las citas de sus requisitos. Lo que no necesita proyecto (PureRenderTest y MessagesTest (sin proyecto)) se quedó en ``test_advance_card.py``, en el «verde».
"""

from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests.support import res_fixtures as fx
from tests.support import ui_strings as us
from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_tonnage_op as op

advance_card = import_geoblender("reserves.advance_card")
advance_layer = import_geoblender("reserves.advance_layer")
advance_run = import_geoblender("reserves.advance_run")
phases_layer = import_geoblender("reserves.phases_layer")
provenance = import_geoblender("reserves.provenance")
res_table = import_geoblender("reserves.table")
plan_format = import_geoblender("reserves.plan_format")
i18n = import_geoblender("core.i18n")
core_units = import_geoblender("core.units")

HYPOTHESIS = "depende de una hipótesis"
UNCONFIRMED = "depende de un valor sin confirmar"
PERIODS = ("a1", "a2", "a3", "a4")


def texts(entries: Any, kind: str | None = None) -> list[str]:
    return [entry.text for entry in entries if kind is None or entry.kind == kind]


def contains(entries: Any, wanted: str, kind: str | None = None) -> bool:
    return any(wanted in text for text in texts(entries, kind))


def figure_text(value: float, unit: str) -> str:
    """El valor de una cifra con la presentación de UI-07 (``reserves.table``), como lo lee la persona."""
    if unit == "-":
        return i18n.format_number(value, 0)
    return plan_format.quantity_text(value, unit)


class CardCase(op.TonnageCase):
    """Un plan con sus avances y sus toneladas, creado una vez, y las ayudas de leer lo registrado."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.enterClassContext(fx.content_readers())
        probe = cls.blank()
        cls.plan = probe.plan_of()
        cls.keep = op.create_tests.steps.tempfile.TemporaryDirectory(prefix="gbc-")
        cls.addClassCleanup(cls.keep.cleanup)
        calculation = advance_run.advance_calculate(probe.prepare(cls.plan, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name) / "a")
        cls.clock.advance(minutes=1)
        cls.chain = op.drain(op.tonnage_op.create_with_tonnage_steps(cls.project, calculation))
        cls.code = cls.plan.code

    def phase_card(self, name: str) -> Any:
        record = self.dataset("res_phs_av01")
        with self.project.read() as conn:
            return advance_card.phase_card(self.project, conn, record, name)

    def advance_card(self, period: str, front: str) -> Any:
        record = self.dataset(f"res_pad_{self.code}")
        with self.project.read() as conn:
            return advance_card.advance_card(self.project, conn, record, period, front)

    def contours(self) -> Any:
        record = self.dataset(f"res_pad_{self.code}")
        with self.project.read() as conn:
            return advance_layer.read_contour_layer(conn, record.locator)

    def layer_rows(self) -> Any:
        record = self.dataset("res_phs_av01")
        with self.project.read() as conn:
            return phases_layer.read_phase_layer(conn, record.locator)

    def stored_figures(self, uid: str) -> list[tuple[str, float, str, str, dict[str, Any]]]:
        return self.figures_of(uid)


class PhaseCardTest(CardCase):
    """RF-022-30: la ficha de una fase enseña lo guardado, con su tipo y sus marcas."""

    def test_a_the_card_of_a_phase_shows_what_the_layer_and_the_database_store(self) -> None:
        """RF-022-30, RF-022-07, UI-07: el nombre, el orden, el papel, el área y el perímetro de **su geometría** y los vértices son los de la capa guardada (``res_phs_``), formateados con un formato por
        magnitud (m², ha, m, coma decimal), y la partición y su versión se dicen con su nombre."""
        rows = self.layer_rows()
        self.assertEqual({row.name for row in rows}, {"A", "B", "C"})
        for row in rows:
            with self.subTest(phase=row.name):
                found = self.phase_card(row.name)
                self.assertTrue(contains(found, f"«{row.name}»", "field"))
                self.assertTrue(contains(found, f"{row.order}", "field"))
                self.assertTrue(contains(found, row.role, "field"))
                self.assertTrue(contains(found, plan_format.quantity_text(row.area_m2, "m2"), "field"), "el área de la geometría, de la capa")
                self.assertTrue(contains(found, f"{i18n.format_number(row.area_m2 / 10_000.0, 2)} ha", "field"), "y en hectáreas, con dos decimales")
                self.assertTrue(contains(found, res_table.quantity_text(row.perimeter_m, "m"), "field"), "el perímetro de la geometría")
                self.assertTrue(contains(found, i18n.format_number(row.vertices, 0), "field"), "los vértices")
                self.assertTrue(contains(found, "V01", "field"), "la versión de la partición")

    def test_b_a_phase_says_whether_it_counts_for_the_production_or_is_the_rest(self) -> None:
        """RF-022-30, UI-21: «cuenta para la producción» y «es el resto» se dicen con texto, no solo con un color."""
        by_name = {row.name: row for row in self.layer_rows()}
        self.assertTrue(by_name["A"].counts and not by_name["C"].counts)
        counts, no_counts = i18n.tr("Counts for the production"), i18n.tr("Does not count for the production")
        self.assertTrue(contains(self.phase_card("A"), counts, "field") and not contains(self.phase_card("A"), no_counts, "field"))
        self.assertTrue(contains(self.phase_card("C"), no_counts, "field") and not contains(self.phase_card("C"), counts, "field"))
        for row in by_name.values():
            self.assertEqual(contains(self.phase_card(row.name), i18n.tr("It is the rest of the enclosure"), "field"), row.rest)

    def test_c_the_figures_are_the_stored_ones_with_their_type_and_their_marks(self) -> None:
        """RF-022-30, RF-008-31, UI-03: cada cifra de la fase es una cifra **guardada** de la operación de la partición (ámbito de la fase), con su valor tal cual (formateado, nunca recalculado), su insignia
        de tipo [CAL] y, debajo, sus marcas de hoy («depende de una hipótesis»: las reglas de las fases lo son)."""
        record = self.dataset("res_phs_av01")
        stored = [(key, value, unit, kind) for key, value, unit, kind, scope in self.stored_figures(record.operation_uid) if scope.get("phase") == "A"]
        self.assertLessEqual({"res.phase_area_m2", "res.phase_perimeter_m", "res.phase_vertices"}, {key for key, *_rest in stored})
        found = self.phase_card("A")
        lines = texts(found, "figure")
        self.assertEqual(len(lines), len(stored))
        for key, value, unit, kind in stored:
            with self.subTest(key=key):
                self.assertEqual(kind, "CALCULADO")
                shown = [line for line in lines if figure_text(value, unit) in line]
                self.assertTrue(shown, f"{figure_text(value, unit)} en {lines}")
                self.assertTrue(all(line.startswith(i18n.tr("[CAL]")) for line in shown))
        marks = texts(found, "marks")
        self.assertTrue(marks, "las cifras de una partición dependen de las reglas, que son hipótesis")
        self.assertTrue(all(HYPOTHESIS in text for text in marks))

    def test_d_a_phase_without_findings_says_so(self) -> None:
        """RF-022-30: sin hallazgos de esa fase, la ficha lo dice (no calla)."""
        found = self.phase_card("A")
        self.assertTrue(contains(found, i18n.tr("No findings of this phase"), "none"))
        self.assertEqual([entry for entry in found if entry.kind == "place"], [])

    def test_e_a_phase_the_partition_does_not_have_is_said(self) -> None:
        found = self.phase_card("Z")
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].alert)
        self.assertIn("«Z»", found[0].text)

    def test_f_no_line_carries_an_internal_key(self) -> None:
        """UI-08: ni códigos de mensaje, ni nombres estables, ni marcadores sin rellenar."""
        for name in ("A", "B", "C"):
            for entry in self.phase_card(name):
                self.assertEqual(us.violations(entry.text), [], entry.text)


class AdvanceCardTest(CardCase):
    """RF-022-30: la ficha de un avance enseña lo guardado: periodo, fechas, posición, alcanzado, objetivo y diferencia, cifras con su tipo y sus marcas, su MDT."""

    def test_a_the_advance_shows_its_period_dates_position_reached_target_and_difference_as_stored(self) -> None:
        """RF-022-30, RF-022-12, UI-07: del contorno guardado (``res_pad_``): el periodo y su orden, las fechas de inicio y fin (AAAA-MM-DD), los años con dos decimales, la posición del frente (m), lo
        alcanzado y el objetivo (en la magnitud del plan) y la diferencia (%), con el formato de cada magnitud."""
        rows = self.contours()
        self.assertEqual({(row.front, row.period) for row in rows}, {(front, period) for front in ("f1", "f2") for period in PERIODS})
        for order, period in enumerate(PERIODS, start=1):
            for row in (item for item in rows if item.period == period):
                with self.subTest(front=row.front, period=period):
                    found = self.advance_card(period, row.front)
                    self.assertTrue(contains(found, row.period_name, "field"))
                    self.assertTrue(contains(found, f"{order}", "field"), "su orden")
                    self.assertTrue(contains(found, row.start_date.isoformat(), "field") and contains(found, row.end_date.isoformat(), "field"))
                    self.assertTrue(contains(found, f"{i18n.format_number(row.years, 2)} {core_units.symbol('yr')}", "field"))
                    self.assertTrue(contains(found, res_table.quantity_text(row.position_m, "m"), "field"))
                    self.assertTrue(contains(found, res_table.quantity_text(row.reached, row.magnitude), "field"))
                    self.assertTrue(contains(found, res_table.quantity_text(row.target, row.magnitude), "field"))
                    self.assertTrue(contains(found, res_table.quantity_text(row.diff_pct, "%"), "field"))
                    self.assertTrue(contains(found, row.front_name, "field"))

    def test_b_a_calculated_contour_says_it_is_not_fixed(self) -> None:
        """RF-022-30, RF-022-14: si el contorno no se fijó, la ficha dice que está calculado (el estado, con texto)."""
        for row in self.contours():
            self.assertFalse(row.fixed)
            found = self.advance_card(row.period, row.front)
            self.assertTrue(contains(found, i18n.tr("Contour: calculated by Geoblender"), "field"))
            self.assertFalse(contains(found, i18n.tr("Contour: fixed by hand"), "field"))

    def test_c_the_figures_of_the_advance_are_the_stored_ones_with_type_and_marks(self) -> None:
        """RF-022-30, RF-008-31, UI-03: las cifras del avance (la posición, las toneladas, el estéril × K, la capacidad y el déficit) son las guardadas, cada una con su insignia [CAL] y las marcas de su
        operación («depende de una hipótesis», «depende de un valor sin confirmar»), una vez por apartado."""
        chain = self.chain
        stored = {(key, json.dumps(scope, sort_keys=True)): (value, unit) for uid in (chain.created.operation_uid, chain.tonnage.operation_uid)
                  for key, value, unit, _kind, scope in self.stored_figures(uid)}
        found = self.advance_card("a2", "f1")
        lines = texts(found, "figure")
        self.assertTrue(lines)
        self.assertTrue(all(line.startswith(i18n.tr("[CAL]")) for line in lines))
        (position, unit) = next(v for (key, scope), v in stored.items() if key == "res.advance_position_m" and json.loads(scope).get("advance") == "a2" and json.loads(scope).get("front") == "f1")
        self.assertTrue([line for line in lines if figure_text(position, unit) in line])
        (deficit, unit) = next(v for (key, scope), v in stored.items() if key == "res.deficit_m3" and json.loads(scope).get("advance") == "a2")
        self.assertTrue([line for line in lines if figure_text(deficit, unit) in line], "el déficit de capacidad, guardado")
        marks = texts(found, "marks")
        self.assertGreaterEqual(len(marks), 1)
        self.assertTrue(all(HYPOTHESIS in text and UNCONFIRMED in text for text in marks), marks)
        by_material = [entry for entry in found if entry.kind == "heading" and i18n.tr("By material") in entry.text]
        by_bench = [entry for entry in found if entry.kind == "heading" and i18n.tr("By bench") in entry.text]
        self.assertTrue(by_material and by_bench, "cifras por material y por banco")
        self.assertTrue(contains(found, i18n.tr("Areas at two states"), "heading"), "las áreas a dos estados por fase")
        self.assertTrue(contains(found, "A", "figure"))

    def test_d_the_mdt_of_the_advance_says_it_has_no_tracks(self) -> None:
        """RF-022-30, RF-022-17: sin pistas grabadas, el MDT del avance es el propio MDT, y lo dice."""
        found = self.advance_card("a1", "f1")
        self.assertTrue(contains(found, i18n.tr("MDT of the advance: it has no tracks or platforms on it"), "field"))

    def test_e_an_advance_without_findings_says_so_and_the_findings_it_has_lead_to_their_place(self) -> None:
        """RF-022-30: los hallazgos del avance (``res_afn_``) salen en alerta con el lugar de su «Ir a»; sin ninguno, lo dice."""
        record = self.dataset(f"res_afn_{self.code}")
        with self.project.read() as conn:
            stored = advance_layer.read_finding_layer(conn, record.locator)
        self.assertTrue(stored, "el plan de prueba tiene paredes en las líneas de arranque")
        wall = next(item for item in stored if item.place is not None and item.advance)
        found = self.advance_card(wall.advance, wall.front or "f1")
        places = [entry for entry in found if entry.kind == "place"]
        self.assertTrue(places)
        self.assertTrue(all(entry.alert and entry.place is not None for entry in places))
        self.assertIn((wall.place[0], wall.place[1]), {(entry.place[0], entry.place[1]) for entry in places})

    def test_g_the_findings_of_the_card_are_in_the_language_of_geoblender_and_not_the_stored_spanish_text(self) -> None:
        """RF-022-30, UI-34 (T53, A-2): la ficha enseña cada hallazgo con su tipo, de quién es y lo que mide en el idioma de Geoblender (el texto guardado en ``res_afn_`` es solo español: es la capa para
        QGIS): en inglés, «Wall · …» y ninguna palabra del texto guardado; en español, el tipo en español."""
        record = self.dataset(f"res_afn_{self.code}")
        with self.project.read() as conn:
            stored = advance_layer.read_finding_layer(conn, record.locator)
        wall = next(item for item in stored if item.place is not None and item.advance)
        self.addCleanup(i18n.set_language, i18n.language())
        i18n.set_language("en")
        shown = [entry for entry in self.advance_card(wall.advance, wall.front or "f1") if entry.kind == "place"]
        self.assertTrue(shown)
        self.assertTrue(any(entry.text.startswith("Wall · ") for entry in shown), [entry.text for entry in shown])
        for entry in shown:
            self.assertNotIn(wall.text, entry.text)
            self.assertEqual(us.violations(entry.text), [], entry.text)
        i18n.set_language("es")
        shown = [entry for entry in self.advance_card(wall.advance, wall.front or "f1") if entry.kind == "place"]
        self.assertTrue(any(entry.text.startswith("Pared · ") for entry in shown), [entry.text for entry in shown])

    def test_f_no_line_carries_an_internal_key(self) -> None:
        """UI-08: ni códigos de mensaje, ni nombres estables, ni marcadores sin rellenar."""
        for row in self.contours():
            for entry in self.advance_card(row.period, row.front):
                self.assertEqual(us.violations(entry.text), [], entry.text)


class NoCalculationTest(CardCase):
    """RF-022-30: la ficha nunca calcula ni abre superficies."""

    def test_a_the_card_does_not_call_the_calculation_or_open_the_surfaces(self) -> None:
        """RF-022-30: con ``volume_steps``, la calibración, el cálculo de los avances y el lector de GeoTIFF **rotos**, las dos fichas salen igual."""
        volumes = import_geoblender("reserves.volumes")
        calibrate = import_geoblender("reserves.advance_calibrate")
        reader = import_geoblender("gis.geotiff.reader")
        surfaces = import_geoblender("reserves.surfaces")
        boom = AssertionError("la ficha no calcula ni abre superficies")
        patches = [mock.patch.object(volumes, "volume_steps", side_effect=boom), mock.patch.object(advance_run, "advance_calculate", side_effect=boom),
                   mock.patch.object(advance_run, "advance_calculate_steps", side_effect=boom), mock.patch.object(reader, "read_geotiff", side_effect=boom),
                   mock.patch.object(surfaces, "read_surface", side_effect=boom, create=True)]
        patches += [mock.patch.object(calibrate, name, side_effect=boom) for name in dir(calibrate) if name.startswith(("calibrate", "advance_calibrate"))
                    and callable(getattr(calibrate, name))]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.assertTrue(self.phase_card("A"))
        self.assertTrue(self.advance_card("a1", "f1"))

    def test_b_the_module_imports_nothing_of_the_calculation(self) -> None:
        """RF-022-30, plan 022 §5.1: ``advance_card`` solo lee (el dominio de lectura); no importa la calibración, la composición, las cifras por avance, ``volumes``, los lectores de rejillas ni ``bl``."""
        tree = ast.parse((EXTENSION_DIR / "reserves" / "advance_card.py").read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported.add("." * node.level + (node.module or ""))
                imported.update(f"{'.' * node.level}{node.module or ''}.{alias.name}" for alias in node.names)
            elif isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
        forbidden = ("advance_calibrate", "advance_compose", "advance_figures", "advance_run", "advance_create", "advance_store", "volumes", "geotiff", "design.advance_surface", "bpy", "..bl")
        bad = sorted(name for name in imported if any(part in name for part in forbidden))
        self.assertEqual(bad, [])


class StaleCardTest(CardCase):
    """RF-022-30, UI-25: una fase obsoleta por el cambio de una regla lo dice con su causa."""

    def test_z_a_phase_made_stale_by_a_rule_says_so_and_why(self) -> None:
        """RF-022-30, RF-022-25: tras cambiar una regla de la partición (``res.phases.av01.min_area_m2``), la ficha de cada fase dice «obsoleta» con la causa de la 008 (el parámetro), en alerta; antes
        de cambiarla, está al día."""
        before = self.phase_card("A")
        self.assertTrue(contains(before, i18n.tr("Up to date"), "field"))
        self.assertFalse([entry for entry in before if entry.alert and "Obsoleto" in entry.text])
        core_params = import_geoblender("core.params")
        key = "res.phases.av01.min_area_m2"
        current = core_params.ParameterStore(self.project).get(key, version=self.v1.uid)
        self.assertIsNotNone(current, "la partición de la prueba declara esa regla en V01")
        self.change_parameter(key, 5.0 if current.value is None else float(current.value) * 2 + 1)
        after = self.phase_card("A")
        stale = [entry for entry in after if entry.alert and "Obsoleto" in entry.text]
        self.assertEqual(len(stale), 1, texts(after))
        self.assertFalse(contains(after, i18n.tr("Up to date"), "field"))
        self.assertTrue(stale[0].text.count(":") >= 1)


if __name__ == "__main__":
    unittest.main()
