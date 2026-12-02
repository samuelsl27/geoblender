# SPDX-License-Identifier: GPL-3.0-or-later
"""«Balance de tierras…», «Estado de los destinos…», «Cerrar al volumen del balance…» y «Exportar el balance…» sin proyecto (spec 031, T31; HU-031-2, HU-031-3; RF-031-09, RF-031-11, RF-031-15 a RF-031-17, RF-031-19,
RF-031-22, RF-031-23; plan 031 §5.3.3 y §5.5; UI-01, UI-03, UI-09, UI-10, UI-11, UI-14, UI-15, UI-19, UI-24, UI-25, UI-28).

Lo que no necesita un proyecto (lo que sí —calcular, crear, Esc, cerrar un destino, el CSV— está en ``milestone_balance_dialogs``, paso «hito», P-15):

- **Las clases y sus propiedades** (a): las cuatro órdenes son reales, del catálogo, con su ``poll`` y su motivo (RF-031-22); las que escriben llevan la puerta de la procedencia y las que calculan, los pasos con
  Esc (RF-031-23); todas las propiedades tienen **nombre y descripción** y ninguna deja ver una clave interna; el motivo de cerrar un destino y quién decide son texto; lo oculto no tiene nombre.
- **Cabe en la ventana** (b): cada diálogo mide menos de 1001 px a las tres escalas efectivas (modelo de ``tests/support/dialog_height.py``, UI-01) y ninguna etiqueta se corta a 1,0, 1,25 y 1,5556 ni en
  español ni en inglés (``label_px``, UI-28); el idioma conmutado cambia el diálogo entero (UI-34).
- **El resumen del balance** (c): cada aviso sale **una vez, con su periodo** (UI-09), el de que no cabe en alerta y sin ninguna clave interna (UI-08); la hipótesis que cerró el balance, con su motivo.
- **Los botones con verbo y objeto** (d): «Crear balance», «Crear estado» y «Cerrar destino» (UI-19), con los avisos que lleva y, si no se puede crear, **por qué** (UI-13).
- **Cerrar un destino al volumen del balance** (e): el volumen que propone el balance se enseña **CALCULADO** y con su unidad, el motivo es obligatorio y se dice que es una decisión suya (S-4, UI-15, UI-21).

Se ejecuta con ``tools/run_blender_tests.py`` (sin pantalla: se dibuja en un diseño falso).
"""

import importlib
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender.test_ui_labels_cut import SCALES, cut_labels
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support.blender_ext import module_name
from tests.support.fake_layout import draw, operator_self

BALANCE, STAGE, CLOSE, EXPORT = ("geoblender.res_compute_balance", "geoblender.des_stage_dumps", "geoblender.des_close_dump_to_balance", "geoblender.res_export_balance_csv")
HIDDEN = {BALANCE: ("confirm", "in_steps", "discard"), STAGE: ("confirm", "in_steps", "discard"), CLOSE: (), EXPORT: ("filter_glob", "check_existing", "confirm", "interactive")}
PROPERTIES = {BALANCE: {"plan"}, STAGE: {"name", "balance", "period", "dump"}, CLOSE: {"balance", "dump", "decided_by", "reason"}, EXPORT: {"plan", "filepath", "overwrite"}}
FORBIDDEN = ("res.balance", "des.dump", "geoblender.", "res_", "des_", "_m3", "DMP-", "msgid", "balplan", "target_volume_m3", "closing")
"""Lo que nunca sale en un texto visible (UI-08): ni un identificador, ni una clave de parámetro, ni un código."""
PLAN, PLAN_NAME = "plan_a", "Plan A"
DUMP_A, DUMP_B = ("DMP-001", "Escombrera A"), ("DMP-002", "Escombrera B")


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class BalanceDialogsTest(unittest.TestCase):
    """La extensión habilitada una vez, sin proyecto abierto."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        cls.commands = _module("bl.ui.commands")
        cls.i18n = _module("core.i18n")
        cls.labels = _module("bl.ui.labels")
        cls.panels = _module("bl.ui.dump_panels")
        cls.des_dump = _module("bl.ops.des_dump")
        cls.res_balance = _module("bl.ops.res_balance")
        cls.core_ops = _module("bl.ops.core")
        cls.session = _module("bl.ops.core_provenance")
        cls.balance_model = _module("reserves.balance_model")
        cls.res_provenance = _module("reserves.provenance")
        cls.design_provenance = _module("design.provenance")

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.seed()

    def seed(self) -> None:
        """Lo que leyó el proyecto para los diálogos, sembrado a mano (nada se lee al dibujar): un balance de dos periodos y dos destinos, y las líneas de su plan."""
        found = self.panels.BalanceChoice(PLAN, PLAN_NAME, "res_bal_plan_a", "", (("ene", "Enero"), ("mar", "Marzo")),
                                          (self.panels.PlacedDump(DUMP_A[0], DUMP_A[1], 1, 700_000.0, 700_000.0), self.panels.PlacedDump(DUMP_B[0], DUMP_B[1], 2, 500_000.0, 123_456.78)))
        self.panels._BALANCES.items = [found]
        self.addCleanup(setattr, self.panels._BALANCES, "items", [])
        self.panels.fills_choices().plans = [(PLAN, PLAN_NAME)]
        self.addCleanup(setattr, self.panels.fills_choices(), "plans", [])
        self.res_balance._DIALOG.lines = {PLAN: [(f"«Enero»: estéril de la cubicación «Cubicación enero» · 2 destinos abiertos", False), (f"«Marzo»: estéril de la cubicación «Cubicación marzo» · 1 destino abierto", False)]}
        self.res_balance._DIALOG.notes = {}
        self.res_balance._DIALOG.cost = "Calcular el balance tarda menos de 1 s: solo coloca volúmenes ya calculados; Esc lo cancela"
        self.addCleanup(self.res_balance._DIALOG.clear)

    def cls(self, idname: str) -> Any:
        return self.commands.registered_class(idname)

    def fake(self, idname: str, **values: Any) -> Any:
        """El operador de mentira con todas las propiedades del diálogo en su valor de partida y lo que se dé."""
        shown: dict[str, dict[str, Any]] = {
            BALANCE: {"plan": PLAN, "confirm": False, "in_steps": False, "discard": False},
            STAGE: {"name": "Estado de Plan A", "balance": PLAN, "period": "ALL", "dump": "ALL", "confirm": False, "in_steps": False, "discard": False},
            CLOSE: {"balance": PLAN, "dump": DUMP_B[0], "decided_by": "Samuel (IMGA)", "reason": ""},
            EXPORT: {"plan": PLAN, "filepath": "", "overwrite": False, "confirm": False, "interactive": False}}
        return operator_self(self.cls(idname), report=lambda kind, text: None, properties=SimpleNamespace(is_property_set=lambda name: False), **{**shown[idname], **values})

    # --- a: las clases y sus propiedades ----------------------------------------------------------

    def test_a_the_four_orders_are_real_and_their_properties_speak_the_language_of_the_person(self) -> None:
        """RF-031-22, RF-031-23, UI-06, UI-08, UI-13 (T31): «Balance de tierras…», «Estado de los destinos…», «Cerrar al volumen del balance…» y «Exportar el balance…» son órdenes **reales** (ya no dicen «aún no está
        disponible»): las tres que escriben llevan la puerta de la procedencia y el ``poll`` con su motivo, las que calculan los pasos con Esc y el balance declara su orden en su tipo de operación; todas las propiedades
        tienen nombre y descripción y ninguna deja ver una clave interna; el motivo y quién decide son texto; lo oculto no tiene nombre."""
        for idname in (BALANCE, STAGE, CLOSE, EXPORT):
            cls = self.cls(idname)
            self.assertIsNotNone(cls, idname)
            self.assertFalse(self.commands.is_provisional(cls), idname)
            annotated = {name for name in cls.__annotations__ if name not in HIDDEN[idname]}
            self.assertEqual(annotated, PROPERTIES[idname], idname)
            for prop in sorted(PROPERTIES[idname]):
                keywords = cls.__annotations__[prop].keywords
                with self.subTest(orden=idname, propiedad=prop):
                    self.assertTrue(keywords.get("name") and (keywords.get("description") or prop in ("filepath",)), prop)
                    for text in (keywords.get("name", ""), keywords.get("description", "")):
                        for forbidden in FORBIDDEN:
                            self.assertNotIn(forbidden, text, f"UI-08: «{text}»")
            for prop in HIDDEN[idname]:
                self.assertNotIn("name", cls.__annotations__[prop].keywords, f"{idname}: {prop} es de quien lo lanza")
        for idname in (BALANCE, STAGE, CLOSE):
            cls = self.cls(idname)
            self.assertTrue(issubclass(cls, self.des_dump.StatefulCommand), idname)
        for idname in (BALANCE, STAGE):
            cls = self.cls(idname)
            self.assertTrue(issubclass(cls, self.session.ProvenanceAwareOperator), idname)
            self.assertTrue(issubclass(cls, self.core_ops._StepsModal), idname)
            self.assertEqual(cls.STEP_BUDGET_S, 0.05, "cada paso, ≤ 0,05 s (RNF-031-05)")
        self.assertEqual((self.cls(BALANCE).provenance_op_type, self.cls(STAGE).provenance_op_type), ("res.balance", "des.dump_stage"))
        self.assertIn(BALANCE, self.res_provenance.OPERATION_TYPES_BY_NAME["res.balance"].commands, "el menú muestra su «⚠ obsoleto» con la causa (UI-25)")
        self.assertIn(STAGE, self.design_provenance.OPERATION_TYPES_BY_NAME["des.dump_stage"].commands)
        for idname in (BALANCE, STAGE, CLOSE, EXPORT):
            self.assertIn(self.cls(idname), (*self.res_balance.classes, *self.des_dump.classes), idname)
        for prop in ("decided_by", "reason", "name"):
            owner = CLOSE if prop != "name" else STAGE
            self.assertIs(self.cls(owner).__annotations__[prop].function, bpy.props.StringProperty, prop)
        command = self.commands.catalog().commands[EXPORT]
        self.assertEqual((command.module, command.kind, command.label_es), ("res", "internal", "Exportar el balance…"), "no es operación: no está en el menú")
        for idname in (BALANCE, STAGE, CLOSE):
            self.assertEqual(self.commands.catalog().commands[idname].kind, "operator")

    def test_a2_a_dump_or_balance_command_that_cannot_run_says_why_and_the_export_needs_only_a_project(self) -> None:
        """RF-031-22, UI-13 (T31): sin proyecto abierto las tres órdenes que escriben dicen «Abra un proyecto» (``poll`` y descripción) y siguen sin escribir; «Exportar el balance…» **no escribe en el proyecto** (D-29 de
        la 011): vale con el proyecto en solo lectura y sin versión editable, y sin proyecto dice por qué."""
        for idname in (BALANCE, STAGE, CLOSE):
            self.assertIn("proyecto", self.des_dump.reason_of(idname) if idname in self.des_dump.COMMANDS else self.res_balance.reason_of(idname), idname)
        self.assertEqual(self.res_balance.export_reason(), "No hay ningún proyecto abierto: abra uno para exportar su balance")
        self.i18n.set_language("en")
        self.assertEqual(self.res_balance.export_reason(), "No project is open: open one to export its balance")

    # --- b: cabe en la ventana y ninguna etiqueta se corta ---------------------------------------

    def drawn(self, idname: str, **values: Any) -> Any:
        return draw(self.cls(idname), bpy.context, **{**self.fake(idname).__dict__, **values})

    def test_b_each_dialog_fits_the_window_at_the_three_scales_and_no_label_is_cut(self) -> None:
        """UI-01, UI-28, UI-34 (T31; la comprobación en pantalla es del H3): el diálogo de cada orden —y la ventana de crear el balance y el estado— mide menos de 1001 px a 1,0, 1,25 y 1,5556 y ninguna etiqueta se
        corta con «…» a ninguna escala, en español y en inglés; con el idioma conmutado el diálogo cambia entero y sin mezclas."""
        width = self.labels.dialog_width(self.res_balance.DIALOG_WIDTH)
        held = SimpleNamespace(summary=[(f"Línea {index}: una frase corta del resumen del balance", index == 3) for index in range(8)], title="Balance «Plan A» en V01")
        seen: dict[str, list[str]] = {}
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for idname, values in ((BALANCE, {}), (STAGE, {}), (CLOSE, {}), (CLOSE, {"reason": "El ensayo de campo de 2026 da un K de 1,2"}), (BALANCE, {"confirm": True}), (STAGE, {"confirm": True})):
                with self.subTest(idioma=language, orden=idname, valores=values):
                    with mock.patch.object(self.res_balance, "_SUMMARY", held), mock.patch.object(self.des_dump, "_STAGE_SUMMARY", held):
                        shown = self.drawn(idname, **values)
                        self.assertEqual(dh.misfits(dh.height(shown)), [], f"{dh.height(shown)} px")
                        for scale in SCALES:
                            with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                                again = self.drawn(idname, **values)
                            self.assertEqual(cut_labels(again, width, self.labels.label_px, (scale,)), [], (language, idname, scale))
                    seen.setdefault(language, []).extend(shown.texts())
        for text in ("Plan del balance", "Destino del estéril", "Motivo"):
            self.assertIn(text, seen["es"])
            self.assertNotIn(text, seen["en"])
        for text in ("Balance plan", "Waste dump", "Reason"):
            self.assertIn(text, seen["en"])
            self.assertNotIn(text, seen["es"])
        for language, texts in seen.items():
            for text in texts:
                for forbidden in FORBIDDEN:
                    self.assertNotIn(forbidden, text, f"UI-08 ({language}): «{text}»")

    def test_b2_the_balance_dialog_says_where_the_waste_comes_from_the_cost_and_that_an_existing_balance_is_recalculated(self) -> None:
        """RF-031-15, UI-03, UI-13, UI-24, UI-29 (T31): el diálogo del balance enseña **de dónde sale el estéril de cada periodo** (leído, no editable: cada dato se edita en un solo sitio, el panel), lo que cuesta
        calcular, **antes de empezar**, y, si el plan ya tiene su balance en la versión, que «Recalcular lo obsoleto» lo rehace; la ventana de crear trae el resumen y «Descartar el cálculo» **aparte**, como botón de cancelar del diálogo (UI-20; T44)."""
        shown = self.drawn(BALANCE)
        texts = shown.texts()
        self.assertIn("«Enero»: estéril de la cubicación «Cubicación enero» · 2 destinos abiertos", texts)
        self.assertTrue([text for text in texts if text.startswith("Calcular el balance tarda menos de 1 s")], texts)
        self.assertTrue([item for item in shown.items if item.target == "plan"])
        self.assertFalse([text for text in texts if "ya tiene su balance" in text])
        self.assertEqual([item[:2] for item in self.res_balance.plan_items(None, None)], [(PLAN, PLAN_NAME)])
        self.panels.fills_choices().plans = []
        none = self.res_balance.plan_items(None, None)
        self.assertEqual([item[0] for item in none], ["—"], "sin plan, «—» con su porqué (UI-13)")
        self.assertTrue(none[0][2].startswith("No hay ningún plan del balance: cree el primero con «Plan nuevo…»"), none[0][2])
        self.res_balance._DIALOG.notes = {PLAN: "El plan «Plan A» ya tiene su balance en V01: «Recalcular lo obsoleto» lo rehace con lo de hoy"}
        again = self.drawn(BALANCE)
        notes = [text for text in again.texts() if "ya tiene su balance" in text]
        self.assertEqual(len(notes), 1, "se dice una vez (UI-09)")
        held = SimpleNamespace(summary=[("Balance «Plan A»: 2 periodos y 2 destinos", False), ("El periodo «Marzo» no cabe", True)], title="Balance «Plan A» en V01")
        with mock.patch.object(self.res_balance, "_SUMMARY", held):
            confirm = self.drawn(BALANCE, confirm=True)
        self.assertIn("Balance «Plan A»: 2 periodos y 2 destinos", confirm.texts())
        # T44 (H3-8): «Descartar el cálculo» es el botón de cancelar del diálogo (``template_popup_confirm``), **aparte** del de crear, y por eso cierra la ventana; un operador corriente la dejaba abierta y vacía
        self.assertEqual([item for item in confirm.items if item.kind == "operator"], [])
        (footer,) = confirm.of_kind("template_popup_confirm")
        self.assertEqual(footer.options["cancel_text"], "Descartar el cálculo")
        self.assertIsNone(next((item for item in confirm.items if item.target == "plan"), None), "la ventana de crear no pide el plan otra vez")

    # --- c: el resumen --------------------------------------------------------------------------

    def finding(self, period: str, shown: str, value: float) -> Any:
        values = {"period": shown, "value": value, "dumps": "Escombrera A", "kmax": 1.1, "limit": "K máximo admisible del periodo: 1,1000 (con el que todavía cabe)"}
        return self.balance_model.BalanceFinding(self.balance_model.FindingCode.DEFICIT, period, value=value, values=values)

    def calculation(self, findings: tuple[Any, ...], hypotheses: tuple[Any, ...] = ()) -> Any:
        outcome = SimpleNamespace(findings=findings, hypotheses=hypotheses, head=lambda language="es": "Balance «Plan A» (plan_a): 2 periodos y 2 destinos; estéril esponjado 900.000 m³, colocado 800.000 m³.")
        return SimpleNamespace(outcome=outcome)

    def test_c_the_summary_says_each_warning_once_with_its_period_and_never_an_internal_key(self) -> None:
        """RF-031-16, UI-08, UI-09 (T31): el resumen de «Calcular» da la cabecera y **cada aviso una sola vez, con su periodo y su déficit** (el de que no cabe, en alerta; las notas, no), en el idioma de Geoblender y sin
        ninguna clave interna; el aviso de un periodo no se repite en la cabecera."""
        found = self.calculation((self.finding("ene", "Enero", 100_000.0), self.finding("mar", "Marzo", 60_000.0)))
        lines = self.res_balance.summary_lines(found)
        texts = [text for text, _alert in lines]
        self.assertTrue(texts[0].startswith("Balance «Plan A»"), texts[0])
        warnings = [(text, alert) for text, alert in lines[1:]]
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all(alert for _text, alert in warnings), "el que no cabe, en alerta")
        self.assertIn("Enero", warnings[0][0])
        self.assertIn("Marzo", warnings[1][0])
        self.assertEqual(len([text for text in texts if "Enero" in text]), 1, "una vez")
        self.assertNotIn("Enero", texts[0])
        for text in texts:
            for forbidden in ("res.balance", "_m3", "FindingCode"):
                self.assertNotIn(forbidden, text)
        self.i18n.set_language("en")
        english = self.res_balance.summary_lines(self.calculation((self.finding("ene", "Enero", 100_000.0),)))
        self.assertTrue(english[1][0].startswith("In the period"), english[1][0])
        self.assertEqual(len(english), 2)
        note = self.balance_model.BalanceFinding(self.balance_model.NoteCode.SLACK, "mar", value=10_000.0, values={"value": 10_000.0, "percent": 1.0})
        with_note = self.res_balance.summary_lines(self.calculation((note,)))
        self.assertEqual([alert for _text, alert in with_note[1:]], [False], "una nota no es una alerta")

    def test_c2_the_hypothesis_that_closed_the_balance_is_said_with_its_reason(self) -> None:
        """RF-031-14, UI-25 (T31): si el cálculo (un recálculo) dice que una hipótesis cerró el balance, el resumen lo dice **en alerta, con su motivo**, tal como lo dio el cálculo (valor anterior, nuevo y efecto)."""
        change = SimpleNamespace(finding=SimpleNamespace(finding=lambda period="": SimpleNamespace(text=lambda language="es": "Una hipótesis cierra el balance: K de 1,35 a 1,20 (efecto 69.121 m³)")),
                                 text=lambda language="es": "Motivo del cambio de «Esponjado (K) de «Estéril 1»»: ensayo de campo (ADOPTADO, Samuel).")
        lines = self.res_balance.summary_lines(self.calculation((), (change,)))
        self.assertEqual(lines[1:], [("Motivo del cambio de «Esponjado (K) de «Estéril 1»»: ensayo de campo (ADOPTADO, Samuel).", True)])

    # --- d: los botones con verbo y objeto ---------------------------------------------------------

    def test_d_the_buttons_name_a_verb_and_an_object_and_say_why_the_balance_cannot_be_created(self) -> None:
        """UI-13, UI-19 (T31): «Crear balance» (o «con N avisos»), «Crear estado» (o «con N avisos») y «Cerrar destino»: verbo y objeto, nunca «Aceptar»; si el plan ya tiene su balance en la versión, el botón dice
        **por qué no se puede crear** (el balance se rehace con «Recalcular lo obsoleto»)."""
        cls = self.cls(BALANCE)
        self.assertEqual(self.res_balance.confirm_text(SimpleNamespace(warnings=0, exists=False)), "Crear balance")
        self.assertEqual(self.res_balance.confirm_text(SimpleNamespace(warnings=1, exists=False)), "Crear balance con 1 aviso")
        self.assertEqual(self.res_balance.confirm_text(SimpleNamespace(warnings=3, exists=False)), "Crear balance con 3 avisos")
        self.assertEqual(self.res_balance.confirm_text(SimpleNamespace(warnings=3, exists=True)), "No se puede crear: el plan ya tiene su balance")
        self.assertEqual(self.des_dump.stage_confirm_text(0), "Crear estado")
        self.assertEqual(self.des_dump.stage_confirm_text(2), "Crear estado con 2 avisos")
        self.i18n.set_language("en")
        self.assertEqual(self.res_balance.confirm_text(SimpleNamespace(warnings=1, exists=False)), "Create balance with 1 warning")
        self.assertEqual(self.res_balance.confirm_text(SimpleNamespace(warnings=0, exists=True)), "Cannot create: the plan already has its balance")
        self.assertEqual(self.des_dump.stage_confirm_text(1), "Create state with 1 warning")
        self.assertIsNotNone(cls)

    # --- e: cerrar al volumen del balance -------------------------------------------------------

    def test_e_closing_a_dump_shows_the_volume_the_balance_places_as_calculated_and_asks_for_the_reason(self) -> None:
        """RF-031-05, RF-031-22, UI-03, UI-15, UI-19, UI-21 (T31; S-4: una decisión de una persona): el diálogo enseña el volumen que el balance coloca en el destino elegido **como cifra CALCULADO**, con su unidad y
        un solo formato, junto a su capacidad; dice que es **una decisión suya** que se anota con su motivo, y pide quién decide y el motivo (obligatorio); el botón es «Cerrar destino» y lo que se escribe no
        se hace hasta pulsarlo."""
        shown = self.drawn(CLOSE)
        texts = shown.texts()
        placed = f"{self.i18n.format_number(123_456.78, 2)} m³"
        self.assertTrue([text for text in texts if placed in text], (placed, texts))
        calculated = [text for text in texts if "[CAL]" in text or "CALCULADO" in text]
        self.assertEqual(len(calculated), 1, "la cifra, dicha como CALCULADO una vez")
        self.assertTrue([text for text in texts if "decisión suya" in text], "es una decisión de una persona (ADR-0025 §5)")
        for prop in ("balance", "dump", "decided_by", "reason"):
            self.assertTrue([item for item in shown.items if item.target == prop], prop)
        self.assertEqual(self.des_dump.close_confirm_text(), "Cerrar destino")
        self.assertEqual(self.des_dump.close_reason_text(self.fake(CLOSE, reason="  ")), "Escriba el motivo de cerrar «Escombrera B» al volumen del balance: se anota con quién lo decide")
        self.assertEqual(self.des_dump.close_reason_text(self.fake(CLOSE, reason="Ensayo de campo")), "")
        info = self.des_dump.close_info(PLAN, DUMP_B[0])
        self.assertEqual((info.placed_m3, info.capacity_m3, info.name), (123_456.78, 500_000.0, "Escombrera B"))
        self.assertIsNone(self.des_dump.close_info(PLAN, "DMP-999"))
        full = self.des_dump.close_info(PLAN, DUMP_A[0])
        self.assertEqual(self.des_dump.close_full_text(full), f"El balance llena «Escombrera A» hasta su capacidad ({self.i18n.format_number(700_000, 0)} m³): ya se cierra a su capacidad máxima y no hay nada que cerrar a un volumen")


if __name__ == "__main__":
    unittest.main()
