# SPDX-License-Identifier: GPL-3.0-or-later
"""Los nombres de las fases, los planes y sus datos en la interfaz, y las cifras de su ficha (spec 022, T57; H3-1 y H3-7; RF-022-03, RF-022-30; UI-07, UI-08).

Sobre el proyecto de la cantera de ``milestone_advance_tonnage_op`` (rejilla de 2 m, V01, un plan de 4 periodos × 2 frentes con sus avances y sus toneladas encadenadas), pero **con una partición que se llama
como la llamó la persona** («Fases de la ampliación», con el código correlativo ``phs_001`` que escribe el programa) y **un plan con un nombre que no es su código** («Ampliación este»): así una clave interna
que se cuele en un texto no se confunde con un nombre que la persona puso a propósito. Lo que se comprueba, en el H3 en pantalla de la 022 (28/11/2026) se vio fallar:

- **Ningún texto de la ficha de una fase ni de un avance lleva una clave interna** (``phs_001``, ``pl01``, ``res_plan``, ``res_phs_…``, ``gis_dtm_…``, ``des_psf_…``, «Phs 001», «Pl01»…), ni sus entradas y
  derivados, ni el título de ningún dato de ``res`` del proyecto (:func:`reserves.plan_names.title`, el lector de títulos de ``core.views.titles``).
- **Los rechazos nombran la partición por su nombre**, no por su código (``res.advance_phase_unknown``, ``res.advance_partition_missing``, ``res.phase_not_creatable``).
- **Un formato por magnitud en la ficha**: ninguna cifra con más decimales que los de su formato (nada de «343,370646041247 m»).
- **La vista previa de las fases** dice el nombre que escribió la persona o «Partición n», nunca el código.
"""

from __future__ import annotations

import dataclasses
import unittest
from contextlib import contextmanager
from typing import Any
from unittest import mock

from tests.support import res_fixtures as fx
from tests.support import ui_strings as us
from tests.support.package import import_geoblender
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_tonnage_op as op

advance_card = import_geoblender("reserves.advance_card")
advance_run = import_geoblender("reserves.advance_run")
messages = import_geoblender("reserves.messages")
phases_store = import_geoblender("reserves.phases_store")
plan_names = import_geoblender("reserves.plan_names")
plan_preview = import_geoblender("reserves.plan_preview")
provenance = import_geoblender("reserves.provenance")
core_card = import_geoblender("core.views.card")
core_titles = import_geoblender("core.views.titles")
i18n = import_geoblender("core.i18n")
versions_read = import_geoblender("core.versions.read")

CODE = "phs_001"
"""El código correlativo que escribe el programa para la primera partición de una versión (``reserves.phases_store.next_phases_code``): nunca se enseña."""
PARTITION = "Fases de la ampliación"
PLAN = "Ampliación este"

leaks = us.r50_violations
EXCESS_DECIMALS = us.EXCESS_DECIMALS


@contextmanager
def titles_installed() -> Any:
    """El lector de títulos de ``res`` puesto, como lo pone ``bl.ui.plan_card`` al habilitar, y quitado al acabar."""
    plan_names.install()
    try:
        yield
    finally:
        plan_names.uninstall()


def named_partition(cls: Any) -> None:
    """La partición de V01 con el código ``phs_001`` y el nombre «Fases de la ampliación» (``prep.PARTITION`` vale ``phs_001`` en las clases de este módulo)."""
    request = phases_store.PhasesRequest(code=CODE, layer="gis_fea_av_fases", name_field="nombre", order_field="orden", role_field="papel", counts_field="cuenta", rest_field="resto",
                                         area_field="nota", enclosure_layer="gis_fea_av_recinto", mode="repair")
    calculation = phases_store.calculate(phases_store.prepare_phases(cls.project, request, version=cls.v1.code))
    phases_store.create_phases(cls.project, calculation, name=PARTITION)
    cls.clock.advance(minutes=1)


class PlainCase(prep.PrepareCase):
    """El proyecto de la cantera con la partición «Fases de la ampliación» y **sin** avances creados: las pruebas guardan planes sin dejar nada obsoleto."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.enterClassContext(mock.patch.object(prep, "PARTITION", CODE))
        super().setUpClass()

    @classmethod
    def create_partition(cls) -> None:
        named_partition(cls)


class LeakDetectorTest(unittest.TestCase):
    """La lista de claves internas ve lo que se vio en el H3 y no se queja de lo que una persona escribe a propósito."""

    def test_a_it_sees_what_the_h3_showed(self) -> None:
        """RF-022-30, UI-08: «phs_001», «Phs 001», «Pl01», «res_plan», «Period» de una tabla ``res_plan_period`` y los nombres estables de las superficies son claves; el nombre de una persona, no."""
        for key in ("Fase phs_001 · V01 [VIGENTE] · F1", "Phs 001", "la partición «phs_001»", "Pl01", "pl01", "res_plan", "res_materials", "gis_dtm_partida", "des_psf_pista_del_avance_1",
                    "Sobre la superficie «gis_dtm_partida»", "res_phs_phs_001", "res.phase_param_missing"):
            with self.subTest(key=key):
                self.assertTrue(leaks(key), key)
        for name in ("Fases de la ampliación", "Ampliación este", "Plan de avances 1", "Partición 1", "Fases 1", "Fase A", "A1 · F1", "Plan 2027", "Periodo 1", "MDT de «A1» de «Ampliación este»"):
            with self.subTest(name=name):
                self.assertEqual(leaks(name), [], name)
        self.assertIsNotNone(EXCESS_DECIMALS.search("Perímetro: 343,370646041247 m"))
        self.assertIsNone(EXCESS_DECIMALS.search("Perímetro: 343,37 m · 1 234,5 m"))


class NamesCase(op.TonnageCase):
    """El proyecto de la ficha con la partición ``phs_001`` llamada «Fases de la ampliación» y el plan llamado «Ampliación este», con sus avances creados."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.enterClassContext(mock.patch.object(prep, "PARTITION", CODE))
        super().setUpClass()
        cls.enterClassContext(fx.content_readers())
        probe = cls.blank()
        cls.plan = probe.store(dataclasses.replace(probe.make_plan(fronts=2, restore_lag_m=5.0), name=PLAN))
        cls.keep = op.create_tests.steps.tempfile.TemporaryDirectory(prefix="gbn-")
        cls.addClassCleanup(cls.keep.cleanup)
        from pathlib import Path

        calculation = advance_run.advance_calculate(probe.prepare(cls.plan, restored=prep.dataset("restaurada_media")), directory=Path(cls.keep.name) / "a")
        cls.clock.advance(minutes=1)
        cls.chain = op.drain(op.tonnage_op.create_with_tonnage_steps(cls.project, calculation))
        cls.code = cls.plan.code

    @classmethod
    def create_partition(cls) -> None:
        named_partition(cls)

    def conn_texts(self, call: Any) -> Any:
        with self.project.read() as conn:
            return call(conn)


class LabelsTest(NamesCase):
    """RF-022-30, UI-08: el nombre de una partición y de un plan es el que les dio la persona; sin él, un rótulo genérico, nunca el código."""

    def test_a_the_partition_and_the_plan_are_called_what_the_person_called_them(self) -> None:
        """RF-022-30, UI-08: ``partition_label`` da el nombre de los ajustes de la operación que escribió la partición y ``plan_label``, el de la tabla del plan."""
        self.assertEqual(self.conn_texts(lambda conn: plan_names.partition_label(conn, CODE, self.v1.uid)), PARTITION)
        self.assertEqual(self.conn_texts(lambda conn: plan_names.plan_label(conn, self.code)), PLAN)

    def test_b_without_a_name_the_label_is_generic_and_never_the_code(self) -> None:
        """RF-022-30, UI-08: una partición o un plan que el proyecto no tiene, o sin nombre propio, se dicen «Partición 7» y «Plan de avances 7»: el número, no la clave."""
        self.assertEqual(self.conn_texts(lambda conn: plan_names.partition_label(conn, "phs_007", self.v1.uid)), "Partición 7")
        self.assertEqual(self.conn_texts(lambda conn: plan_names.plan_label(conn, "pl77")), "Plan de avances 77")
        self.assertEqual(plan_names.partition_fallback("phs_003"), "Partición 3")
        self.assertEqual(plan_names.partition_fallback("sin_numero"), "Partición")
        self.i18n_en()
        self.assertEqual(self.conn_texts(lambda conn: plan_names.partition_label(conn, "phs_007", self.v1.uid)), "Partition 7")
        self.assertEqual(plan_names.plan_fallback("pl02"), "Advances plan 2")

    def test_c_the_mdt_of_each_advance_is_listed_with_the_name_of_its_period_and_its_plan(self) -> None:
        """RF-022-17, UI-04, UI-08: ``advance_surfaces`` enumera, solo leyendo, **el MDT de cada avance vigente de la versión** (``res_mdt_<plan>_<periodo>``), en el orden de los periodos, cada uno con el nombre
        que le dan el periodo y el plan de la persona («MDT de «A1» de «Ampliación este»»), nunca su clave; sin versión o en una versión sin avances, ninguno; en inglés, también."""
        listed = self.conn_texts(lambda conn: plan_names.advance_surfaces(conn, self.v1.uid))
        self.assertEqual([name for name, _label in listed], [f"res_mdt_{self.code}_a{number}" for number in range(1, 5)])
        self.assertEqual([label for _name, label in listed], [f"MDT de «A{number}» de «{PLAN}»" for number in range(1, 5)])
        self.assertEqual([leaks(label) for _name, label in listed], [[]] * 4)
        self.assertEqual(self.conn_texts(lambda conn: plan_names.advance_surfaces(conn, "")), ())
        self.assertEqual(self.conn_texts(lambda conn: plan_names.advance_surfaces(conn, self.v2.uid)), ())
        self.i18n_en()
        english = self.conn_texts(lambda conn: plan_names.advance_surfaces(conn, self.v1.uid))
        self.assertEqual(english[0][1], f"MDT of «A1» of «{PLAN}»")

    def i18n_en(self) -> None:
        self.addCleanup(i18n.set_language, i18n.language())
        i18n.set_language("en")


class TitlesTest(NamesCase):
    """RF-022-30, UI-08: el título de **cada** dato de ``res`` del proyecto es legible, en los dos idiomas, y la ficha lo lleva en su nombre, sus entradas y sus derivados."""

    def titles(self) -> dict[str, str]:
        with self.project.read() as conn:
            rows = conn.execute("SELECT uid, name FROM gb_dataset WHERE name LIKE 'res!_%' ESCAPE '!' ORDER BY name").fetchall()
            owners = versions_read.dataset_versions(conn, [uid for uid, _name in rows])
            return {name: core_card.dataset_title(self.project, conn, owners.get(uid, ""), name) for uid, name in rows}

    def test_a_every_dataset_of_res_has_a_title_without_internal_keys(self) -> None:
        """RF-022-30, UI-08: con el lector puesto, el título de cada dato vivo de ``res`` (la partición, sus vértices, el plan, sus contornos, sus tablas, el MDT y la excavación de cada periodo, las tablas del
        plan y la columna de materiales) no lleva ninguna clave interna, en español y en inglés; sin el lector, ya no sería el caso (es lo que se vio en el H3)."""
        for language in ("es", "en"):
            i18n.set_language(language)
            self.addCleanup(i18n.set_language, "es")
            with titles_installed():
                found = self.titles()
            self.assertGreaterEqual(len(found), 12, "la partición, el plan y sus datos")
            for name, shown in found.items():
                with self.subTest(language=language, dataset=name):
                    self.assertEqual(leaks(shown), [], f"«{shown}» es el título de «{name}»")
        i18n.set_language("es")

    def test_b_the_titles_say_the_names_the_person_wrote(self) -> None:
        """RF-022-30, UI-08: la capa de fases se llama «Fases de la ampliación», los contornos de los avances «Ampliación este», el MDT de un periodo «MDT de «A1» de «Ampliación este»», y las tablas del
        plan y la columna, con un nombre de tabla en español."""
        with titles_installed():
            found = self.titles()
        self.assertEqual(found[f"res_phs_{CODE}"], PARTITION)
        self.assertEqual(found[f"res_pvx_{CODE}"], f"Vértices de «{PARTITION}»")
        self.assertEqual(found[f"res_pad_{self.code}"], PLAN)
        self.assertEqual(found[f"res_mdt_{self.code}_a1"], f"MDT de «A1» de «{PLAN}»")
        self.assertEqual(found[f"res_exc_{self.code}_a2"], f"Excavación de «A2» de «{PLAN}»")
        self.assertEqual(found[f"res_adv_{self.code}"], f"Cubicación de los avances de «{PLAN}»")
        self.assertEqual(found["res_plan"], "Planes de avances")
        self.assertEqual(found["res_plan_period"], "Periodos de los planes de avances")
        self.assertEqual(found["res_plan_front"], "Frentes de los planes de avances")
        self.assertEqual(found["res_plan_fill"], "Rellenos y escombreras de los planes de avances")
        self.assertEqual(found["res_materials"], "Columna de materiales")

    def test_c_the_card_of_a_dataset_carries_its_title_its_inputs_and_its_derived_data(self) -> None:
        """RF-022-30, UI-08: ``item_card`` de la capa de fases y de los contornos de los avances da su ``title`` y el de cada entrada y derivado; ninguno lleva una clave interna."""
        with titles_installed():
            for name, wanted in ((f"res_phs_{CODE}", PARTITION), (f"res_pad_{self.code}", PLAN)):
                record = self.dataset(name)
                found = core_card.item_card(self.project, record.uid)
                self.assertEqual(found.title, wanted)
                links = [*found.upstream, *found.downstream]
                self.assertTrue(links, "tiene entradas o derivados")
                for link in links:
                    shown = link.title or core_card.readable_name(link.name)
                    with self.subTest(dataset=name, link=link.name):
                        self.assertEqual(leaks(shown), [], f"«{shown}» es «{link.name}»")
            figures = core_card.dataset_figures(self.project, [self.dataset(f"res_phs_{CODE}").uid], marks=False)
            self.assertEqual([item.title for item in figures], [PARTITION])

    def test_e_without_the_reader_the_card_shows_the_readable_name_of_the_key(self) -> None:
        """RF-022-30, UI-08 (control): sin el lector de títulos, la ficha dice «Phs 001» y «Pl02», que es lo que vio el H3; la prueba lo ve (el rojo de la tarea)."""
        shown = core_card.item_card(self.project, self.dataset(f"res_phs_{CODE}").uid).title or core_card.readable_name(f"res_phs_{CODE}")
        self.assertEqual(shown, "Phs 001")
        self.assertTrue(leaks(shown))

    def test_d_a_failing_reader_does_not_take_the_card_down(self) -> None:
        """RF-022-30: un lector de títulos que falla (un ``ValueError``) deja el nombre legible de siempre."""
        def failing(_project: Any, _conn: Any, _version: str, _name: str) -> str:
            raise ValueError("no sé")

        core_titles.register_title_reader("res_", failing)
        self.addCleanup(core_titles.unregister_title_reader, "res_", failing)
        found = core_card.item_card(self.project, self.dataset(f"res_pad_{self.code}").uid)
        self.assertEqual(found.title, core_card.readable_name(f"res_pad_{self.code}"))
        self.assertEqual(core_card.dataset_title(self.project, None, "", f"res_pad_{self.code}"), core_card.readable_name(f"res_pad_{self.code}"))


class CardTest(NamesCase):
    """RF-022-30, UI-07, UI-08: la ficha de una fase y la de un avance, sin claves y con un formato por magnitud."""

    def cards(self) -> list[tuple[str, Any]]:
        found = []
        with self.project.read() as conn:
            record = self.dataset(f"res_phs_{CODE}")
            for phase in ("A", "B", "C"):
                found.append((f"fase {phase}", advance_card.phase_card(self.project, conn, record, phase)))
            record = self.dataset(f"res_pad_{self.code}")
            for period in ("a1", "a2", "a3", "a4"):
                for front in ("f1", "f2"):
                    found.append((f"avance {period} {front}", advance_card.advance_card(self.project, conn, record, period, front)))
        return found

    def test_a_no_line_of_a_phase_or_an_advance_has_an_internal_key_or_too_many_decimals(self) -> None:
        """RF-022-30, UI-07, UI-08: ninguna línea de la ficha de las tres fases y de los ocho avances lleva una clave interna, ni una cifra con más decimales que los de su formato, en español y en inglés."""
        for language in ("es", "en"):
            i18n.set_language(language)
            self.addCleanup(i18n.set_language, "es")
            for label, entries in self.cards():
                for entry in entries:
                    with self.subTest(language=language, card=label, line=entry.text):
                        self.assertEqual(leaks(entry.text), [])
                        if language == "es":
                            self.assertIsNone(EXCESS_DECIMALS.search(entry.text), entry.text)
        i18n.set_language("es")

    def test_b_the_card_names_the_partition_and_the_plan_as_the_person_did(self) -> None:
        """RF-022-30, UI-08: la ficha de una fase dice la partición por su nombre y la de un avance, el plan por el suyo."""
        phase = [entry.text for entry in self.cards()[0][1]]
        self.assertTrue(any(f"«{PARTITION}»" in text for text in phase), phase)
        advance = [entry.text for entry in self.cards()[3][1]]
        self.assertTrue(any(f"«{PLAN}»" in text for text in advance), advance)


class MessagesTest(PlainCase):
    """RF-022-03, RF-022-10, UI-08, UI-09: los rechazos dicen la partición por su nombre."""

    def test_a_a_front_with_a_phase_the_partition_does_not_have_names_the_partition(self) -> None:
        """RF-022-10, UI-08: «El frente «F2» toma la fase «Z», que la partición «Fases de la ampliación» no tiene»: el nombre, no ``phs_001``, en los dos idiomas."""
        plan = self.store(self.make_plan(fronts=2))
        with self.project.write_transaction() as conn:
            conn.execute("UPDATE res_plan_front SET domain = ? WHERE plan = ? AND code = 'f2'", ('["B", "Z"]', plan.code))
        type(self).snapshot()
        error = self.reject(plan, "res.advance_phase_unknown")
        for language in ("es", "en"):
            text = error.text_in(language)
            with self.subTest(language=language):
                self.assertIn(f"«{PARTITION}»", text)
                self.assertNotIn(CODE, text)
                self.assertEqual(leaks(text), [])

    def test_b_a_partition_the_version_does_not_have_is_named_generically(self) -> None:
        """RF-022-10, UI-08: una partición que la versión no tiene se dice «Partición 99», no con su código."""
        plan = self.store(self.make_plan())
        error = self.reject(plan, "res.advance_partition_missing", partition="phs_099")
        self.assertEqual(error.value, "Partición 99")
        self.assertNotIn("phs_099", error.text)
        self.assertEqual(leaks(error.text), [])

    def test_c_a_partition_that_cannot_be_created_is_named_as_the_person_named_it(self) -> None:
        """RF-022-03, UI-08: ``res.phase_not_creatable`` nombra la partición con el nombre que se le pidió al crearla, no con su código."""
        request = phases_store.PhasesRequest(code="phs_002", layer="gis_fea_av_fases", name_field="nombre", mode="check")
        calculation = phases_store.calculate(phases_store.prepare_phases(self.project, request, version=self.v1.code))
        with self.assertRaises(messages.ResError) as caught:
            phases_store.create_phases(self.project, calculation, name="Fases de prueba")
        self.assertEqual(caught.exception.code, "res.phase_not_creatable")
        self.assertIn("«Fases de prueba»", caught.exception.text)
        self.assertNotIn("phs_002", caught.exception.text)


class PreviewTest(PlainCase):
    """RF-022-19, UI-08: la vista previa de las fases dice la partición por el nombre que escribió la persona."""

    def preview(self, **keywords: Any) -> Any:
        request = phases_store.PhasesRequest(code="phs_002", layer="gis_fea_av_fases", name_field="nombre", order_field="orden", role_field="papel", counts_field="cuenta", rest_field="resto",
                                             area_field="nota", enclosure_layer="gis_fea_av_recinto", mode="repair")
        return plan_preview.phases_preview(phases_store.prepare_phases(self.project, request, version=self.v1.code), **keywords)

    def test_a_the_preview_carries_the_name_and_never_shows_the_code(self) -> None:
        """RF-022-19, UI-08: ``PhasesPreview.shown`` es el nombre del diálogo y, sin él, «Partición 2» (el número del código ``phs_002``)."""
        self.assertEqual(self.preview(name="Fases nuevas").shown, "Fases nuevas")
        self.assertEqual(self.preview(name="  ").shown, "Partición 2")
        self.assertEqual(self.preview().shown, "Partición 2")


if __name__ == "__main__":
    unittest.main()
