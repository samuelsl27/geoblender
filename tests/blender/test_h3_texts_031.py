# SPDX-License-Identifier: GPL-3.0-or-later
"""Nombres, formatos y avisos de las ventanas de los destinos y del balance, sin proyecto (spec 031, T46; hallazgos H3-6, H3-7, H3-10 a H3-16, H3-19 y H3-21 del H3 en pantalla; RF-031-08, RF-031-12, RF-031-13,
RF-031-14, RF-031-16, RF-031-19, RF-031-20, RF-031-21, RF-031-22; UI-06 a UI-09, UI-13, UI-25, UI-31, UI-34, UI-37).

Una prueba (o un grupo) por hallazgo de ``verificacion.md`` §8.2. Lo que solo se ve con pantalla (el ancho real, el tooltip que compone Blender, la barra de estado) queda para el H3 repetido; lo que necesita un
proyecto (la ficha y el objeto de un destino de verdad, la lista de apoyos de un proyecto con estados) está en ``milestone_h3_texts_031`` (paso «hito»). H3-17 («Cancel») y H3-18 (el informe que se come el
primer clic) son de Blender; H3-20 depende de una decisión pendiente (B-1): no se tocan.

Se ejecuta con ``tools/run_blender_tests.py`` (sin pantalla: se dibuja en un diseño falso).
"""

import importlib
import re
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.fake_layout import FakeLayout, draw, operator_self

BALANCE = "geoblender.res_compute_balance"
STAGE = "geoblender.des_stage_dumps"
CLOSE = "geoblender.des_close_dump_to_balance"
DESIGN = "geoblender.des_design_waste_dump"
SLOPE = "geoblender.des_fill_slope"
FIVE = ("geoblender.des_edit_fills", DESIGN, BALANCE, STAGE, CLOSE)
PLAN, PLAN_NAME = "plan_a", "Plan A"
DUMP_A, DUMP_B = ("DMP-001", "Escombrera A"), ("DMP-002", "Escombrera B")
CODES = re.compile(r"[A-Z]{3}-\d{3}|\bdes_[a-z]{2,5}_|\bgis_[a-z]{2,5}_|\bres_[a-z]{2,5}_|plan_a|plan_tres")
"""Lo que nunca sale en un texto visible (UI-08): un código de entidad, el nombre estable de un dato o el código de un plan."""
SHORT = 100
"""Los caracteres de un resumen corto de la barra de estado: lo que la barra enseña sin cortarlo por el medio (a 1920 px, H3-15)."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def effective_alert(layout: FakeLayout | None) -> bool:
    """La alerta con que Blender dibujaría lo de ``layout``: una columna hija hereda la de su madre (el *layout* falso solo anota la de la propia)."""
    while layout is not None:
        if layout.alert:
            return True
        layout = layout.parent
    return False


class H3TextsTest(unittest.TestCase):
    """La extensión habilitada una vez, sin proyecto abierto."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        for name, module in (("commands", "bl.ui.commands"), ("drawing", "bl.ui.drawing"), ("i18n", "core.i18n"), ("panels", "bl.ui.dump_panels"), ("des_panels", "bl.ui.des_panels"),
                             ("dump_card_ui", "bl.ui.dump_card"), ("provenance_ui", "bl.ui.provenance"), ("des_dump", "bl.ops.des_dump"), ("res_balance", "bl.ops.res_balance"),
                             ("res_ops", "bl.ops.res"), ("des_ops", "bl.ops.des"), ("session", "bl.ops.core_provenance"), ("entity_views", "bl.scene.entity_views"), ("dump_draw", "bl.draw.dump"),
                             ("balance_store", "reserves.balance_store"), ("balance_place", "reserves.balance_place"), ("balance_model", "reserves.balance_model"),
                             ("balance_card", "reserves.balance_card"), ("res_messages", "reserves.messages"), ("design_messages", "design.messages"), ("entities", "design.entities"),
                             ("titles", "core.views.titles"), ("card", "core.views.card"), ("core_catalog", "core.catalog")):
            setattr(cls, name, _module(module))
        cls.views = _module("bl.scene.views")

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def cls(self, idname: str) -> Any:
        return self.commands.registered_class(idname)

    def thin(self) -> str:
        return self.i18n.THIN_SPACE

    # --- H3-6: ni códigos ni claves a la vista ----------------------------------------------------

    def test_h3_06a_the_summary_of_a_dump_does_not_show_its_code(self) -> None:
        """RF-031-19, UI-08 (T46; H3-6): el resumen de «Calcular» un destino dice su nombre y su tipo, **sin el código** («(DMP-001)»), en español y en inglés."""
        summary = SimpleNamespace(code="DMP-001", profile="", benches=4, kind="exterior", volume_m3=1000.0, area_m2=500.0, height_max_m=10.0, capacity_m3=None, crown_m=None, findings=())
        for language in ("es", "en"):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                text = self.panels.head_lines(SimpleNamespace(name="Escombrera norte", summary=summary))[0][0]
                self.assertIn("«Escombrera norte»", text)
                self.assertNotRegex(text, CODES)

    def test_h3_06b_the_head_of_the_balance_does_not_show_the_code_of_the_plan(self) -> None:
        """RF-031-15, RF-031-16, UI-08 (T46; H3-6): la cabecera del resumen de un balance (y con ella el mensaje de la operación) dice el nombre del plan, **sin su código** («(plan_a)»)."""
        outcome = SimpleNamespace(name="Plan A", code="plan_a", periods=("ene", "mar"), dumps=2, table=SimpleNamespace(rows=()))
        for language in ("es", "en"):
            text = self.balance_store.BalanceOutcome.head(outcome, language)
            with self.subTest(idioma=language):
                self.assertIn("Balance «Plan A»: ", text)
                self.assertNotRegex(text, CODES)

    def test_h3_06c_the_list_of_support_surfaces_of_a_dump_shows_names_and_never_codes_or_data_keys(self) -> None:
        """RF-031-01, UI-04, UI-08 (T46; H3-6): en «Superficie de apoyo» cada entidad sale por su tipo y su nombre, sin «(DMP-003)»; el estado de un destino, por el destino y el periodo, y una topografía, por su
        nombre y no por ``gis_dtm_…``; el valor de cada fila no cambia (es su identificador) y la lista del diálogo es la de la orden; lo que se teclea en los apoyos por periodo admite el nombre que se lee."""
        seeded = [("entity:DMP-003", "Destino del estéril «Relleno del hueco» (DMP-003)", "a"), ("entity:PLT-001", "Plataforma «Carga» (PLT-001)", "b"),
                  ("des_dst_dmp_001_ene", "des_dst_dmp_001_ene", "c"), ("gis_dtm_h2_llano_a", "gis_dtm_h2_llano_a", "d"), ("res_mdt_plan_a1", "MDT de «A1» de «Plan de la cantera»", "e")]
        labels = {"entity:DMP-003": "Destino del estéril «Relleno del hueco»", "des_dst_dmp_001_ene": "Estado de «Escombrera A» al final de «Enero»"}
        found = self.panels.readable_starts(seeded, labels)
        self.assertEqual([item[0] for item in found], [item[0] for item in seeded], "los identificadores no cambian")
        shown = [item[1] for item in found]
        self.assertEqual(shown[0], "Destino del estéril «Relleno del hueco»")
        self.assertEqual(shown[1], "Plataforma «Carga»", "sin la etiqueta leída, la de antes sin el código")
        self.assertEqual(shown[2], "Estado de «Escombrera A» al final de «Enero»")
        self.assertEqual(shown[3], "H2 llano a")
        self.assertEqual(shown[4], "MDT de «A1» de «Plan de la cantera»")
        for text in shown:
            self.assertNotRegex(text, CODES)
        self.assertIs(self.cls(DESIGN).__annotations__["start"].keywords["items"], self.panels.start_items)
        with mock.patch.object(self.des_panels, "platform_start_items", return_value=seeded), mock.patch.dict(self.panels.start_labels(), labels, clear=True):
            self.assertEqual([item[1] for item in self.panels.start_items(None, None)], shown)
            ids = self.des_dump._surface_ids()
        self.assertEqual(ids["estado de «escombrera a» al final de «enero»"], "des_dst_dmp_001_ene", "el nombre que se lee se puede teclear")
        self.assertEqual(ids["des_dst_dmp_001_ene"], "des_dst_dmp_001_ene", "y el identificador sigue valiendo")

    def test_h3_06d_the_card_and_the_object_of_a_dump_are_titled_with_the_name_given_to_it(self) -> None:
        """RF-031-20, UI-06, UI-08, UI-36 (T46; H3-6): la ficha y los objetos de un destino llevan **el nombre que se le dio** («Escombrera A», no «Escombrera a» ni «escombrera_a»): la tabla de la entidad declara su
        nombre propio a la vista y a ``core.views.titles``; el de otra entidad (una plataforma) no cambia; desactivar Geoblender lo quita."""
        entries = [SimpleNamespace(record=SimpleNamespace(code="DMP-001", name="Escombrera A", kind=self.entities.EntityKind.DUMP)),
                   SimpleNamespace(record=SimpleNamespace(code="PLT-001", name="Carga norte", kind=self.entities.EntityKind.PLATFORM))]
        loader = self.views.loaders()[self.entity_views.PREFIX]
        self.assertIsNotNone(loader.own_title, "la tabla de una entidad declara su nombre propio")
        with mock.patch.object(self.entities, "registry", return_value=entries):
            self.assertEqual(loader.own_title(object(), object(), "v1", "des_epr_escombrera_a"), "Escombrera A")
            self.assertEqual(loader.own_title(object(), object(), "v1", "des_epr_carga_norte"), "", "otra entidad queda como estaba")
            self.assertEqual(loader.own_title(object(), object(), "v1", "des_epr_nada"), "")
            self.assertEqual(self.card.dataset_title(object(), object(), "v1", "des_epr_escombrera_a"), "Escombrera A")
            self.assertEqual(self.card.dataset_title(object(), object(), "v1", "des_epr_carga_norte"), "Carga norte", "como antes: el nombre legible")
        self.assertIs(self.titles.readers().get(self.entity_views.PREFIX), self.entity_views.own_title)
        self.entity_views.unregister()
        try:
            self.assertNotIn(self.entity_views.PREFIX, self.titles.readers())
        finally:
            self.entity_views.register()

    def test_h3_06e_the_other_fills_list_shows_each_entity_by_its_name_without_its_code(self) -> None:
        """RF-031-09, UI-04, UI-08 (T46; H3-6): en «Relleno de otra entidad» cada entidad sale por su nombre, sin «(PLT-001)»; el valor de cada fila sigue siendo su código."""
        choices = self.panels.fills_choices()
        self.addCleanup(setattr, choices, "others", list(choices.others))
        choices.others = [("PLT-001", "Plataforma de carga", "platform"), ("BTR-001", "Contrafuerte norte", "buttress")]
        found = self.res_balance.entity_items(None, None)[1:]
        self.assertEqual([item[0] for item in found], ["PLT-001", "BTR-001"])
        self.assertEqual([item[1] for item in found], ["Plataforma de carga", "Contrafuerte norte"])

    # --- H3-7: el rechazo del solape --------------------------------------------------------------

    def test_h3_07_the_overlap_rejection_names_the_layer_of_the_person_once_and_groups_the_thousands(self) -> None:
        """RF-031-02, UI-07, UI-08, UI-09 (T46; H3-7): el rechazo de dos perímetros que se solapan dice **la capa como se llama en el diálogo** («h2_d1»), el área con su separador de miles («28 000 m²»), los dos
        destinos y el rótulo del campo **una sola vez** (no «Capa «gis_fea_h2_d1»: … («Capa de la que sale el destino»)»); en español y en inglés."""
        error = self.design_messages.DesignError("des.dump_overlap", obj="Destino «Escombrera A»", field="des.dump.dmp_001.layer", value=28000.0, layer="gis_fea_h2_d1", dump="Escombrera A",
                                                 other="Escombrera C")
        for language, label, area in (("es", "Capa de la que sale el destino", f"28{self.thin()}000 m²"), ("en", "Layer the dump comes from", "28,000 m²")):
            self.i18n.set_language(language)
            text = self.des_ops.design_error_text(error)
            with self.subTest(idioma=language):
                self.assertIn(area, text)
                self.assertIn("«h2_d1»", text)
                self.assertNotRegex(text, CODES)
                self.assertNotIn("(«", text, "el rótulo del campo no se repite entre paréntesis")
                self.assertEqual(text.count(label), 1, text)
                self.assertEqual(len(re.findall(r"\b(?:Capa|Layer)\b", text)), 1, f"«Capa» se dice una vez: {text}")
                for needed in ("Escombrera A", "Escombrera C", "QGIS"):
                    self.assertIn(needed, text)
        self.i18n.set_language("es")
        small = self.design_messages.DesignError("des.dump_overlap", obj="x", field="des.dump.dmp_001.layer", value=0.4, layer="gis_fea_h2_d1", dump="A", other="C")
        self.assertIn("0,40 m²", self.des_ops.design_error_text(small), "un solape pequeño no se escribe como 0 m²")

    # --- H3-10: «Cerrar destino» sin nada que cerrar ---------------------------------------------

    def seed_balance(self, *, stale: str = "") -> None:
        found = self.panels.BalanceChoice(PLAN, PLAN_NAME, "res_bal_plan_a", stale, (("ene", "Enero"),),
                                          (self.panels.PlacedDump(DUMP_A[0], DUMP_A[1], 1, 700_000.0, 700_000.0), self.panels.PlacedDump(DUMP_B[0], DUMP_B[1], 2, 500_000.0, 123_456.78)))
        self.panels._BALANCES.items = [found]
        self.addCleanup(setattr, self.panels._BALANCES, "items", [])

    def close_drawn(self, dump: str) -> FakeLayout:
        return draw(self.cls(CLOSE), bpy.context, balance=PLAN, dump=dump, decided_by="Samuel", reason="")

    def test_h3_10_close_dump_is_disabled_with_its_reason_when_there_is_nothing_to_close(self) -> None:
        """RF-031-05, RF-031-22, UI-13, UI-16, UI-19 (T46; H3-10): si el balance llena el destino (o está obsoleto), «Cerrar destino» **sale desactivado con su motivo** y la ventana solo deja cerrarla
        («Cancelar»); con un destino que sí se puede cerrar, los dos botones son los de siempre de Blender."""
        self.seed_balance()
        full = self.close_drawn(DUMP_A[0])
        buttons = [item for item in full.of_kind("operator") if item.target == CLOSE]
        self.assertEqual(len(buttons), 1, "«Cerrar destino» dibujado (desactivado)")
        (button,) = buttons
        self.assertEqual((button.text, button.enabled), ("Cerrar destino", False))
        self.assertTrue([item for item in full.items if item.kind == "label" and item.alert and "hasta su capacidad" in item.text], full.texts())
        (footer,) = full.of_kind("template_popup_confirm")
        self.assertEqual((footer.target, footer.options["cancel_text"]), ("", "Cancelar"), "solo el botón que cierra")
        partial = self.close_drawn(DUMP_B[0])
        self.assertEqual(partial.of_kind("template_popup_confirm"), [], "con algo que cerrar, los botones de siempre")
        self.assertEqual([item for item in partial.of_kind("operator") if item.target == CLOSE], [])
        self.seed_balance(stale="cambió Esponjamiento K · u1")
        stale = self.close_drawn(DUMP_B[0])
        self.assertEqual([item.enabled for item in stale.of_kind("operator") if item.target == CLOSE], [False], "un balance obsoleto no sirve para cerrar")
        self.assertEqual(len(stale.of_kind("template_popup_confirm")), 1)

    # --- H3-11: la insignia del menú ---------------------------------------------------------------

    def test_h3_11_the_balance_command_carries_the_warning_badge_when_its_balance_is_out_of_date(self) -> None:
        """RF-031-13, RF-008-61, UI-25, UI-31 (T46; H3-11): con el balance obsoleto, «Balance de tierras…» lleva en el menú la insignia ⚠ (además de su causa en la descripción); las demás órdenes con resultados
        obsoletos no cambian (sin insignia: la de la entrada cambiada sigue siendo la única suya); sin balance obsoleto, nada."""
        report = SimpleNamespace(counts=SimpleNamespace(inputs_changed=0, obsolete=2),
                                 items=[SimpleNamespace(op_type="res.balance", text="Obsoleto: cambió Esponjamiento K · u1"), SimpleNamespace(op_type="res.volume", text="Obsoleto: cambió Corta")])
        states = self.provenance_ui._command_states(None, report, "es")
        self.assertEqual(states[BALANCE].badge, self.provenance_ui.INPUT_BADGE)
        self.assertIn("cambió Esponjamiento K · u1", states[BALANCE].note)
        self.assertEqual(states["geoblender.res_compute_volume_between_surfaces"].badge, "", "las demás, como siempre (RF-008-61)")
        _target, shown = self.drawing._with_state(FakeLayout(), "Balance de tierras…", states[BALANCE], False)
        self.assertEqual(shown, "⚠ Balance de tierras…")
        empty = self.provenance_ui._command_states(None, SimpleNamespace(counts=SimpleNamespace(inputs_changed=0, obsolete=0), items=[]), "es")
        self.assertNotIn(BALANCE, empty)

    # --- H3-12: el mismo formato del K ------------------------------------------------------------

    def test_h3_12_the_maximum_admissible_k_is_written_with_the_same_decimals_in_the_window_the_panel_and_the_card(self) -> None:
        """RF-031-12, RF-031-15, RF-031-16, UI-07 (T46; H3-12; T48): el K máximo admisible se escribe **con dos decimales** (el formato del K del plan 031 §5.5) y **truncado a la baja** (decisión de Samuel del
        30/11/2026: 1,0593 se lee «1,05», nunca como «el K con el que todavía cabe» uno con el que no cabe) en el aviso de la ventana del balance, en el panel y en la ficha, en los dos idiomas; la cifra no
        cambia; un K máximo menor que 1 nunca se escribe «1,00»."""
        kmax = self.balance_place.KMax("mar", "bounded", 1.0593, 100.0, 0.0, 10.0, 3)
        self.assertIn("1,05 (", kmax.limit().shown("es"))
        self.assertNotIn("1,0593", kmax.limit().shown("es"))
        self.assertIn("1.05 (", kmax.limit().shown("en"))
        self.assertAlmostEqual(kmax.kmax, 1.0593, msg="la cifra no cambia: solo cómo se escribe")
        below = self.balance_place.KMax("mar", "bounded", 0.9972, 100.0, 0.0, 10.0, 3).finding("Marzo")
        self.assertNotIn("1,00", below.text("es"))
        self.assertIn("es 0,99, menor que 1", below.text("es"))
        for language, expected in (("es", "1,05 ("), ("en", "1.05 (")):
            self.i18n.set_language(language)
            with self.subTest(sitio="panel y ficha", idioma=language):
                plain = self.panels._balance_lines(SimpleNamespace(name="Plan A", stale_cause="", deficit_m3=10.0, slack_m3=None, slack_pct=None, k_max=1.0593, hypotheses=()), "Plan A", True)
                self.assertIn(expected, " ".join(text for text, _alert in plain))
                found = SimpleNamespace(code="plan_a", name="Plan A", stale_cause="", priority=1, capacity_m3=100.0, placed_m3=100.0, free_m3=0.0, deficit_m3=10.0, k_max=1.0593, hypotheses=())
                with mock.patch.object(self.balance_card, "read_dump_balances", return_value=(found,)):
                    card = self.dump_card_ui.balance_lines(None, None, SimpleNamespace(uid="v1"), "DMP-001")
                self.assertIn(expected, " ".join(line.text for line in card))

    def test_h3_12c_the_window_the_legend_and_the_warning_of_the_advances_truncate_the_maximum_k(self) -> None:
        """RF-031-15, RF-031-16, RF-031-21, UI-07 (T48): también **la ventana del balance** (y con ella su informe), **la leyenda de la vista previa** y **el aviso al «Calcular avances»** de la 022 escriben el K
        máximo truncado a la baja (1,1785214 se lee «1,17» y 1,0593, «1,05»), en español y en inglés."""
        advance_panels = _module("bl.ui.plan_panels")

        def finding(value: float) -> Any:
            limit = self.balance_place.KMax("mar", "bounded", value, 100.0, 0.0, 10.0, 3).limit()
            return self.balance_model.BalanceFinding(self.balance_model.FindingCode.DEFICIT, "mar", value=10.0,
                                                     values={"period": "Marzo", "value": self.res_messages.Fixed(10.0, 1), "dumps": "Escombrera A", "limit": limit})

        for value, spanish in ((1.0593, "1,05"), (1.1785214, "1,17"), (1.0599999999999998, "1,06")):
            for language, expected in (("es", spanish), ("en", spanish.replace(",", "."))):
                self.i18n.set_language(language)
                outcome = SimpleNamespace(findings=(finding(value),), hypotheses=(), head=lambda language="es": "Balance «Plan A».")
                with self.subTest(sitio="ventana", valor=value, idioma=language):
                    window = " ".join(text for text, _alert in self.res_balance.summary_lines(SimpleNamespace(outcome=outcome)))
                    self.assertIn(f"{expected} (", window)
                with self.subTest(sitio="leyenda", valor=value, idioma=language):
                    item = SimpleNamespace(name="Marzo", placed_m3=100.0, fits=False, deficit_m3=10.0, kmax=value)
                    self.assertRegex(self.dump_draw._period_row(item).text, rf"(?:K máximo|maximum K) {re.escape(expected)}$")
                with self.subTest(sitio="Calcular avances", valor=value, idioma=language):
                    dumps = SimpleNamespace(dumps=(SimpleNamespace(name="Plan B", findings=(finding(value),), problem=None),))
                    self.assertIn(f"{expected} (", " ".join(line.text for line in advance_panels.dump_lines(dumps)))
        self.i18n.set_language("es")

    def hypothesis(self, previous: float, new: float, key: str = "res.unit.u1.swell") -> Any:
        return self.balance_model.HypothesisFinding(self.res_messages.Named("Esponjado (K) de «Estéril 1»", "Swell (K) of «Waste 1»"), previous, new, 28_888.5, "closed", key)

    def test_h3_12b_the_k_warning_writes_the_previous_and_the_new_k_with_the_same_decimals(self) -> None:
        """RF-031-14, UI-07 (T46; H3-12): el aviso de la hipótesis dice «pasa de 1,35 a 1,00» (no «a 1»), en la ventana del K, en el resumen del balance y en el rechazo sin motivo (en los dos idiomas); un K
        declarado con más decimales no los pierde; un porcentaje se escribe como antes."""
        for language, previous, new in (("es", "1,35", "1,00"), ("en", "1.35", "1.00")):
            self.i18n.set_language(language)
            finding = self.hypothesis(1.35, 1.0)
            with self.subTest(idioma=language):
                warning = self.res_ops.notice_text("Plan A", finding, language)
                said = finding.finding().text(language)
                guard = _module("reserves.balance_guard")
                with self.assertRaises(self.res_messages.ResError) as caught:
                    guard.require_reason((finding,), "")
                for text in (warning, said, caught.exception.text_in(language)):
                    self.assertRegex(text, rf"{re.escape(previous)}\D")
                    self.assertRegex(text, rf"{re.escape(new)}(?!\d)", text)
        self.i18n.set_language("es")
        self.assertIn("1,225", self.res_ops.notice_text("Plan A", self.hypothesis(1.225, 1.2), "es"), "un K declarado no pierde decimales")
        self.assertIn("1,20", self.res_ops.notice_text("Plan A", self.hypothesis(1.225, 1.2), "es"))
        percent = self.hypothesis(40.0, 60.0, "res.unit.u1.c1.percent")
        self.assertIn("40 %", self.res_ops.notice_text("Plan A", percent, "es"))

    # --- H3-13: singular y el título una vez --------------------------------------------------------

    def test_h3_13a_the_preview_says_one_perimeter_in_the_singular(self) -> None:
        """RF-031-21, UI-06, UI-09 (T46; H3-13): con un solo perímetro (una restricción, una depresión), el resumen de la vista previa dice «1 perímetro», no «1 perímetros»; con dos, el plural."""
        request = SimpleNamespace(version_code="V01")
        one = SimpleNamespace(dumps=(object(),), lost=(object(),), depressions_total=1)
        two = SimpleNamespace(dumps=(object(), object()), lost=(object(), object()), depressions_total=2)
        for language, singular, plural in (("es", ("1 perímetro con su prioridad", "1 restricción le quita", "1 depresión cerrada"), ("2 perímetros", "2 restricciones", "2 depresiones")),
                                           ("en", ("1 perimeter with its priority", "1 restriction takes", "1 closed depression:"), ("2 perimeters", "2 restrictions", "2 closed depressions"))):
            self.i18n.set_language(language)
            said = " ".join(text for text, _alert in self.dump_draw._summary(request, self.dump_draw.Shown(one, None)))
            many = " ".join(text for text, _alert in self.dump_draw._summary(request, self.dump_draw.Shown(two, None)))
            with self.subTest(idioma=language):
                for needed in singular:
                    self.assertIn(needed, said)
                self.assertNotRegex(said, r"\b1 (?:perímetros|perimeters|restricciones|restrictions)\b|\b1 (?:depresiones|closed depressions)\b")
                for needed in plural:
                    self.assertIn(needed, many)

    def test_h3_13b_the_create_windows_do_not_repeat_their_title(self) -> None:
        """UI-06, UI-09 (T46; H3-13): las ventanas de crear el balance, los estados y el destino llevan su título **una sola vez** (el de la ventana): el cuerpo no lo repite como primera línea."""
        held = SimpleNamespace(title="Balance «Plan A» en V01", summary=[("Balance «Plan A»: 2 periodos y 2 destinos", False)])
        stage = SimpleNamespace(title="Estado «De Plan A» en V01", summary=[("Estado «De Plan A»: 2 superficies", False)])
        view = SimpleNamespace(summary_title="Destino «Escombrera A» en V01", summary=[SimpleNamespace(name="Relleno 1 m³", alert=False)])
        windows = ((BALANCE, self.res_balance, "_SUMMARY", held, held.title, held.summary[0][0], {}), (STAGE, self.des_dump, "_STAGE_SUMMARY", stage, stage.title, stage.summary[0][0], {}),
                   (DESIGN, self.des_panels, "view", mock.Mock(return_value=view), view.summary_title, "Relleno 1 m³", {"confirm_caps": False}))
        for idname, module, attribute, value, title, line, extra in windows:
            with self.subTest(ventana=idname), mock.patch.object(module, attribute, value):
                texts = draw(self.cls(idname), bpy.context, confirm=True, **extra).texts()
                self.assertNotIn(title, texts)
                self.assertIn(line, texts)

    # --- H3-14: los tooltips de las listas ----------------------------------------------------------

    def test_h3_14_the_lists_of_the_panel_have_a_named_tooltip_and_never_the_property_name(self) -> None:
        """RF-031-22, UI-08, UI-34 (T46; H3-14): las listas de destinos y de periodos del panel tienen nombre y descripción (no ``fills_dump_index``) y la fila enseña en el tooltip **lo suyo** (el texto de la fila, no
        «Select List Item.» de Blender, que ``item_dyntip_propname`` sustituye)."""
        properties = bpy.context.window_manager.geoblender_res_panels.bl_rna.properties
        for name in ("fills_dump_index", "fills_period_index", "fills_plan_index"):
            with self.subTest(propiedad=name):
                self.assertNotEqual(properties[name].name, name)
                self.assertNotIn("_index", properties[name].name)
                self.assertTrue(properties[name].description)
        rows = [SimpleNamespace(name="Fila", info="Dato", code="x", alert=False, lacking="")]
        shown = SimpleNamespace(fills_dumps=rows, fills_periods=rows, fills_plans=rows, fills_dump_index=0, fills_period_index=0, fills_plan_index=0, show_fills_dumps=True,
                                show_fills_periods=True)
        layout = FakeLayout()
        self.panels._draw_dumps(layout, shown, 300.0, editable=True)
        self.panels._draw_periods(layout, shown, 300.0, editable=True)
        lists = layout.of_kind("template_list")
        self.assertEqual(len(lists), 3)
        for item in lists:
            self.assertEqual(item.options.get("item_dyntip_propname"), "info")

    # --- H3-15: la barra de estado -------------------------------------------------------------

    def finished(self, cls_idname: str, found: Any, **extra: Any) -> list[tuple[set[str], str]]:
        """Lo que informa ``_finished`` de la orden, en su orden (la barra de estado enseña lo último)."""
        said: list[tuple[set[str], str]] = []
        fake = operator_self(self.cls(cls_idname), report=lambda kind, text: said.append((set(kind), text)), report_log=[], in_steps=False, _project=object(), **extra)
        self.cls(cls_idname)._finished(fake, SimpleNamespace(window=None), found)
        return said

    def long_finding(self, period: str) -> Any:
        values = {"period": period, "value": self.res_messages.Fixed(123456.0, 1), "dumps": "Escombrera A", "kmax": 1.06,
                  "limit": "K máximo admisible del periodo: 1,06 (con el que todavía cabe)"}
        return self.balance_model.BalanceFinding(self.balance_model.FindingCode.DEFICIT, period, value=1.0, values=values)

    def test_h3_15_the_status_bar_gets_a_short_summary_after_the_long_warnings_and_the_report_keeps_them_all(self) -> None:
        """RF-031-16, RF-031-23, UI-11, UI-28 (T46; H3-15): al calcular el balance, los estados o un destino con avisos largos, **lo último que se informa** (lo que enseña la barra de estado) es un resumen corto
        con cuántos avisos hay y dónde leerlos; el informe conserva cada aviso entero (una vez) y la ventana también; sin avisos, no se añade nada."""
        long_warning = "Destino «Escombrera A», periodo «Marzo»: cubre 576 m² que corta la excavación del periodo «Abril», con 1 200 m³, en torno a x = 700 100 m, y = 4 400 100 m; revise."
        with self.subTest(orden=BALANCE):
            self.addCleanup(self.res_balance.discard_calculation)
            findings = (self.long_finding("Enero"), self.long_finding("Marzo"))
            outcome = SimpleNamespace(findings=findings, hypotheses=(), head=lambda language="es": "Balance «Plan A»: 2 periodos y 2 destinos.")
            found = SimpleNamespace(outcome=outcome, findings=findings, prepared=SimpleNamespace(plan=SimpleNamespace(shown="Plan A"), version=SimpleNamespace(uid="v1"), code="plan_a"))
            with mock.patch.object(self.cls(BALANCE), "_exists", return_value=False):
                said = self.finished(BALANCE, found, _mode="calculate")
            self.assertEqual(len([text for _kind, text in said if "no cabe" in text]), 2, "cada aviso entero, una vez")
            self.assertEqual(said[-1], ({"WARNING"}, "Balance calculado con 2 avisos: léalos enteros en la ventana"))
            self.assertLessEqual(len(said[-1][1]), SHORT)
            quiet = SimpleNamespace(outcome=SimpleNamespace(findings=(), hypotheses=(), head=outcome.head), findings=(), prepared=found.prepared)
            with mock.patch.object(self.cls(BALANCE), "_exists", return_value=False):
                self.assertEqual(len(self.finished(BALANCE, quiet, _mode="calculate")), 2, "sin avisos, el título y la cabecera: nada más")
        with self.subTest(orden=STAGE):
            self.addCleanup(self.des_dump.discard_stage)
            stage = SimpleNamespace(name="De Plan A", version="V01", discard=lambda: None)
            with mock.patch.object(self.des_dump, "stage_summary_lines", return_value=[("Estado «De Plan A»", False), (long_warning, True)]):
                said = self.finished(STAGE, stage, balance=PLAN, _mode="calculate")
            self.assertIn(({"WARNING"}, long_warning), said)
            self.assertEqual(said[-1], ({"WARNING"}, "Estado calculado con 1 aviso: léalo entero en la ventana"))
        opened = SimpleNamespace(warnings=lambda: (long_warning, long_warning), entity=None, outcome=None, needs_cap_confirmation=False)
        for language, expected in (("es", "Destino calculado con 2 avisos: léalos enteros en la ventana"), ("en", "Dump calculated with 2 warnings: read them whole in the window")):
            self.i18n.set_language(language)
            with self.subTest(orden=DESIGN, idioma=language):
                with mock.patch.object(self.des_dump._ChainsEntityLayer, "_finished", return_value={"FINISHED"}), mock.patch.object(self.des_dump, "_dump_preview_loaded", return_value=None):
                    said = self.finished(DESIGN, opened, _previewing=False, _chain=False)
                self.assertEqual(said, [({"WARNING"}, expected)])

    # --- H3-16: el motivo de la orden desactivada, una vez -------------------------------------

    def test_h3_16_the_reason_of_a_disabled_order_is_given_once_by_blender_and_not_repeated_in_its_description(self) -> None:
        """RF-031-22, UI-09, UI-13 (T46; H3-16): sin proyecto, las órdenes de la 031 dan su motivo **por el ``poll``** (Blender lo enseña en el tooltip como «Disabled: …») y la descripción **no lo repite**
        en otra línea; las del plan del balance, igual."""
        reason = self.des_dump.reason_of(DESIGN)
        self.assertTrue(reason)
        for idname in (*FIVE, "geoblender.res_edit_balance_plan", "geoblender.res_edit_balance_period", "geoblender.des_edit_dump"):
            cls = self.cls(idname)
            with self.subTest(orden=idname):
                with mock.patch.object(cls, "poll_message_set") as said:
                    self.assertFalse(cls.poll(bpy.context))
                said.assert_called_once()
                self.assertTrue(said.call_args.args[0])
                about = cls.description(bpy.context, SimpleNamespace(preview=False))
                self.assertTrue(about)
                self.assertNotIn(said.call_args.args[0], about)

    # --- H3-19: «Disponible en R-39» del relleno mínimo -----------------------------------------

    def test_h3_19_the_minimum_fill_says_it_is_planned_without_naming_a_spec(self) -> None:
        """RF-003-07, UI-37 (T46; H3-19): «Relleno mínimo de un talud…» sigue diciendo «Disponible en R-39 · …» (el texto de RF-003-07: su entrada es la del roadmap) y añade que está **previsto** y aún sin spec (el
        roadmap deja abierto si una spec posterior de R-39 o R-42: no se inventa un número); las demás órdenes sin entregar, como siempre."""
        cat = self.commands.catalog()
        command = cat.commands[SLOPE]
        for language, lead, word in (("es", "Disponible en R-39 · ", "Previsto"), ("en", "Available in R-39 · ", "Planned")):
            text = self.core_catalog.unavailable_text(cat, command, language)
            with self.subTest(idioma=language):
                self.assertTrue(text.startswith(lead), text)
                self.assertIn(word, text)
                tail = text[text.index(word):]
                self.assertNotRegex(tail, r"R-\d|\b0\d\d\b", "sin inventar quién lo hará")
        others = [item for item in cat.commands.values() if item.entry == "R-43"]
        self.assertTrue(others)
        self.assertNotIn("Previsto", self.core_catalog.unavailable_text(cat, others[0], "es"))

    # --- H3-21: la línea que falta, resaltada ----------------------------------------------------

    def test_h3_21_the_line_that_is_missing_in_an_incomplete_period_is_highlighted_with_text_and_icon(self) -> None:
        """RF-031-15, UI-25, UI-31 (T46; H3-21): de un periodo «incompleto», la línea que falta (la fuente sin elegir, un excedente o una re-excavación sin declarar) sale **en alerta y con su icono**; las demás,
        no; la de un destino obsoleto o sin calcular, su línea de estado."""
        period = SimpleNamespace(code="ene", shown="Enero", source="", is_advances=False)
        full = SimpleNamespace(code="mar", shown="Marzo", source="Cubicación marzo", is_advances=False)
        adjustments = {"ene": SimpleNamespace(surplus_m3=100.0, reexcavation_m3=None), "mar": SimpleNamespace(surplus_m3=0.0, reexcavation_m3=0.0)}
        plan = SimpleNamespace(periods=(period, full), opened_in=lambda code: (), adjustment=lambda code: adjustments[code], uses=())
        rows = self.panels._period_rows(plan, {})
        self.assertEqual(len(rows[0]), 6, "la fila dice cuáles de sus líneas faltan")
        missing = {rows[0][3].splitlines()[int(index)] for index in rows[0][5].split(",")}
        self.assertEqual(len(missing), 2, rows[0])
        self.assertTrue(any("fuente" in text for text in missing), missing)
        self.assertTrue(any("re-excavación sin declarar" in text for text in missing), missing)
        self.assertEqual((rows[0][4], rows[1][4], rows[1][5]), (True, False, ""), "un periodo completo no resalta nada")
        chosen = SimpleNamespace(name="Enero", info=rows[0][3], alert=True, lacking=rows[0][5])
        layout = FakeLayout()
        self.panels._draw_chosen(layout, chosen, 2000.0)
        drawn = {item.text: (effective_alert(item.layout), item.icon) for item in layout.of_kind("label")}
        for text in rows[0][3].splitlines():
            with self.subTest(linea=text):
                self.assertEqual(drawn[text], (True, "ERROR") if text in missing else (False, "NONE"))


if __name__ == "__main__":
    unittest.main()
