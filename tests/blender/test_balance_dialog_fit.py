# SPDX-License-Identifier: GPL-3.0-or-later
"""Las ventanas del balance de tierras caben y se cierran, sin proyecto (spec 031, T44; hallazgos H3-2, H3-3, H3-8 y H3-9 de la verificación; RF-031-13, RF-031-15, RF-031-19; UI-01, UI-14, UI-16, UI-28).

Lo que vio el H3 en pantalla, una prueba por hallazgo (el ancho real de una etiqueta solo se ve en pantalla: lo confirma el H3 repetido):

- **«Quitar» un periodo o un plan** (a, H3-2): la confirmación era **una sola línea** de ≈ 1.280 px a 1,0 que, a 1,5556, se cortaba por la derecha y dejaba «Cancel» fuera de la ventana. Ahora es un diálogo
  (``invoke_props_dialog``) cuyo ``draw`` parte la frase al ancho de la ventana (``bl.ui.labels``): ninguna etiqueta pasa del ancho a 1,0, 1,25 y 1,5556, en español y en inglés, y mide menos de 1001 px.
- **«Balance de tierras…» con 20 periodos** (b, H3-3): el diálogo listaba una línea por periodo y a 1,25 y a 1,5556 el título, el selector del plan y los botones salían de la ventana. Ahora enseña una línea de
  cabecera y, como mucho, 8 periodos con «… y N periodos más»; con 20 periodos mide menos de 1001 px a las tres escalas, con y sin el aviso de que el plan ya tiene su balance.
- **«Descartar el cálculo»** (c, H3-8): el botón de la ventana de crear era un operador corriente y la ventana **seguía abierta**, vacía. Ahora es el botón de cancelar del diálogo (``template_popup_confirm``,
  ``docs/trampas.md`` §5: los dos botones cierran el diálogo y el de cancelar llama a ``cancel``): cierra la ventana, suelta el cálculo y lo dice.
- **«Exportar el balance…»** (d, H3-9): el selector de ficheros cortaba el rótulo del plan («Balance de t…») en su columna de opciones; el rótulo cabe.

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
from tests.support.fake_layout import FakeLayout, draw, operator_self

BALANCE, REMOVE, EXPORT = "geoblender.res_compute_balance", "geoblender.res_remove_balance_item", "geoblender.res_export_balance_csv"
PLAN, PLAN_NAME = "plan_a", "Plan del balance 2026-2028"
EXPORT_COLUMN_PX = 80.0
"""Lo que cabe de un rótulo en el selector de ficheros: el H3 vio cortado «Balance de t…» (13 caracteres) en la columna de opciones de ≈ 160 px del selector de Blender (el rótulo lleva la mitad)."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class BalanceDialogFitTest(unittest.TestCase):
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
        cls.res_balance = _module("bl.ops.res_balance")

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.res_balance.discard_calculation)
        self.addCleanup(self.res_balance._DIALOG.clear)

    def cls(self, idname: str) -> Any:
        return self.commands.registered_class(idname)

    def at(self, scale: float) -> Any:
        """Dentro del bloque, la escala efectiva de la interfaz es ``scale`` (lo que parte las líneas)."""
        return mock.patch.object(self.labels.compat, "ui_scale", return_value=scale)

    # --- a: «Quitar» un periodo o un plan (H3-2) ----------------------------------------------------

    def removal(self, kind: str) -> tuple[Any, Any]:
        """La orden de quitar ``kind`` lanzada desde el panel (``invoke``) con un gestor de ventanas de mentira: el operador y el gestor."""
        manager = SimpleNamespace(invoke_props_dialog=mock.Mock(return_value={"RUNNING_MODAL"}), invoke_confirm=mock.Mock(return_value={"RUNNING_MODAL"}))
        fake = operator_self(self.cls(REMOVE), kind=kind, code="2026", report=lambda level, text: None, _preflight=lambda context: ("proyecto", "versión"),
                             _name=lambda project, version: "Periodo de la ampliación de la escombrera norte, 2026-2027" if kind == "PERIOD" else "Plan del balance de la ampliación",
                             _plan=lambda project, version: SimpleNamespace(code="plan_a", opened_in=lambda code: ["DMP-001", "DMP-002", "DMP-003"]),
                             _balanced=lambda project, code: True)
        result = self.cls(REMOVE).invoke(fake, SimpleNamespace(window=None, window_manager=manager), None)
        self.assertEqual(result, {"RUNNING_MODAL"})
        return fake, manager

    def test_a_removing_a_period_or_a_plan_asks_in_a_dialog_whose_lines_fit_the_window_at_the_three_scales(self) -> None:
        """RF-031-13, UI-01, UI-15, UI-16, UI-20, UI-28 (T44; H3-2): «Quitar» un periodo o un plan **no** es ya la confirmación de una línea de Blender (``invoke_confirm``, que a 1,5556 se cortaba y dejaba
        «Cancel» fuera): es un diálogo (``invoke_props_dialog``, con «Quitar» y el cancelar de siempre) cuyo ``draw`` parte lo que se pierde en líneas que caben en el ancho de la ventana, a 1,0, 1,25 y 1,5556,
        en español y en inglés; la frase lleva lo que se pierde y que Ctrl+Z no lo deshace, y el diálogo mide menos de 1001 px."""
        width = self.labels.dialog_width(self.res_balance.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for kind in ("PLAN", "PERIOD"):
                for scale in SCALES:
                    with self.subTest(idioma=language, que=kind, escala=scale), self.at(scale):
                        fake, manager = self.removal(kind)
                        manager.invoke_confirm.assert_not_called()
                        manager.invoke_props_dialog.assert_called_once()
                        self.assertEqual(manager.invoke_props_dialog.call_args.kwargs["confirm_text"], self.i18n.tr("Remove"))
                        self.assertEqual(manager.invoke_props_dialog.call_args.kwargs["width"], self.res_balance.DIALOG_WIDTH)
                        self.cls(REMOVE).draw(fake, bpy.context)
                        layout = fake.layout
                        self.assertGreater(len(layout.of_kind("label")), 1, "partida en varias líneas, no una sola")
                        self.assertEqual(cut_labels(layout, width, self.labels.label_px, (scale,)), [], "ninguna línea pasa del ancho del diálogo")
                        self.assertTrue(dh.fit(dh.height(layout), self.res_balance.DIALOG_WIDTH, scale).fits, f"{dh.height(layout)} px")
                        shown = " ".join(layout.texts())
                        self.assertIn("Ctrl+Z", shown)
                        self.assertIn("Periodo de la ampliación" if kind == "PERIOD" else "Plan del balance de la ampliación", shown)

    # --- b: «Balance de tierras…» con muchos periodos (H3-3) -----------------------------------------

    def seed(self, periods: int, *, note: bool = False) -> None:
        """Lo que leyó el diálogo (sembrado a mano; nada se lee al dibujar): ``periods`` periodos de nombre largo, su coste y, si ``note``, el aviso de que el plan ya tiene su balance."""
        lines = []
        for index in range(1, periods + 1):
            period = SimpleNamespace(source=f"Cubicación por unidades de la ampliación, periodo {index:02d}", is_advances=False, shown=f"Periodo {index:02d}")
            lines.append((self.res_balance._period_line(period, 2 if index % 3 else 1), False))
        self.res_balance._DIALOG.lines = {PLAN: lines}
        self.res_balance._DIALOG.notes = {}
        if note:
            self.res_balance._DIALOG.notes = {PLAN: self.i18n.tr("The plan «{plan}» already has its balance in {version}: «Recompute the stale results» redoes it with today's values", plan=PLAN_NAME, version="V01")}
        self.res_balance._DIALOG.cost = self.res_balance.cost_text()
        found = self.panels.fills_choices()
        self.addCleanup(setattr, found, "plans", found.plans)
        found.plans = [(PLAN, PLAN_NAME)]

    def drawn(self, **values: Any) -> FakeLayout:
        return draw(self.cls(BALANCE), bpy.context, **{"plan": PLAN, "confirm": False, "in_steps": False, "discard": False, **values})

    def test_b_the_balance_dialog_with_twenty_periods_fits_the_window_at_the_three_scales(self) -> None:
        """RF-031-15, UI-01, UI-28 (T44; H3-3): con **20 periodos** (el proyecto de escala), con y sin el aviso de que el plan ya tiene su balance, el diálogo de «Balance de tierras…» mide menos de 1001 px
        a 1,0, 1,25 y 1,5556 (modelo de alturas compartido: el título, el selector del plan, el coste y los botones caben sin girar la rueda), en español y en inglés, y ninguna etiqueta se corta."""
        width = self.labels.dialog_width(self.res_balance.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for note in (False, True):
                self.seed(20, note=note)
                for scale in SCALES:
                    with self.subTest(idioma=language, aviso=note, escala=scale), self.at(scale):
                        shown = self.drawn()
                        fit = dh.fit(dh.height(shown), self.res_balance.DIALOG_WIDTH, scale)
                        self.assertTrue(fit.fits, f"{fit.height_px} px × {scale} = {fit.height_px * scale:.0f} px de {dh.WINDOW_PX}")
                        self.assertEqual(cut_labels(shown, width, self.labels.label_px, (scale,)), [])

    def test_b2_the_periods_are_summed_up_with_a_header_eight_at_most_and_how_many_more(self) -> None:
        """RF-031-15, UI-01, UI-09 (T44; H3-3): con muchos periodos, **una línea de cabecera y, como mucho, 8 periodos** con «… y N periodos más» (una sola vez; «… y 1 periodo más» en singular); con 8 o menos,
        todos y sin esa línea; ninguna línea de un periodo se repite."""
        for language, more, one in (("es", "… y 12 periodos más", "… y 1 periodo más"), ("en", "… and 12 more periods", "… and 1 more period")):
            self.i18n.set_language(language)
            self.seed(20)
            texts = " ".join(self.drawn().texts())
            self.assertEqual(texts.count(more), 1, (language, texts))
            self.assertEqual(texts.count("«Periodo "), 8, texts)
            self.assertIn("«Periodo 08»", texts)
            self.assertNotIn("«Periodo 09»", texts)
            self.seed(9)
            self.assertIn(one, " ".join(self.drawn().texts()))
            for count in (8, 3):
                self.seed(count)
                shown = self.drawn().texts()
                self.assertEqual(" ".join(shown).count("«Periodo "), count)
                self.assertFalse([text for text in shown if text.startswith("… ")], "todos, y sin la línea de los que faltan")
        self.assertEqual(self.res_balance.PERIODS_SHOWN, 8)

    # --- c: «Descartar el cálculo» cierra la ventana (H3-8) ---------------------------------------------

    def held(self, *, exists: bool = False) -> Any:
        """Un cálculo abierto de la sesión (en memoria; nada escrito) con su resumen."""
        discarded: list[bool] = []
        calculation = SimpleNamespace(discard=lambda: discarded.append(True))
        held = self.res_balance._Held(calculation, PLAN_NAME, PLAN, "V01", None, "Balance «Plan del balance 2026-2028» en V01", 2, exists)
        self.res_balance._HELD[:] = [held]
        self.res_balance._SUMMARY.title = held.title
        self.res_balance._SUMMARY.summary = [("Balance «Plan del balance 2026-2028»: 3 periodos y 2 destinos", False), ("El periodo «Marzo» no cabe: faltan 12 000 m³", True)]
        return held

    def test_c_discard_the_calculation_is_the_button_that_closes_the_window_and_lets_go_of_the_calculation(self) -> None:
        """RF-031-15, UI-14, UI-16, UI-20 (T44; H3-8): en la ventana de crear, «Descartar el cálculo» **cierra la ventana**: es el botón de cancelar del diálogo (``template_popup_confirm``; trampas §5: los
        dos botones cierran el diálogo y el de cancelar llama a ``cancel``), no un operador corriente que dejaba la ventana abierta y vacía; el botón de crear sigue a su lado con su verbo y su objeto y con lo
        que lleva (``confirm``, ``in_steps``); cerrar la ventana (el botón, Esc) suelta el cálculo y su resumen y **lo dice**; y desde un guion ``discard=True`` sigue descartando."""
        for language, discard, create in (("es", "Descartar el cálculo", "Crear balance con 2 avisos"), ("en", "Discard the calculation", "Create balance with 2 warnings")):
            self.i18n.set_language(language)
            held = self.held()
            shown = self.drawn(confirm=True)
            self.assertEqual([item for item in shown.items if item.kind == "operator"], [], "ningún botón que deje la ventana abierta")
            (footer,) = shown.of_kind("template_popup_confirm")
            self.assertEqual((footer.target, footer.text, footer.options["cancel_text"]), (BALANCE, create, discard))
            self.assertIn("El periodo «Marzo» no cabe: faltan 12 000 m³", shown.texts())
            self.assertEqual(footer.properties.__dict__, {"confirm": True, "in_steps": True}, "«Crear» lanza lo mismo que el botón de antes: crear por pasos")
            reports: list[tuple[set[str], str]] = []
            closing = operator_self(self.cls(BALANCE), confirm=True, discard=False, in_steps=True, report=lambda level, text: reports.append((level, text)))
            self.cls(BALANCE).cancel(closing, bpy.context)
            self.assertIsNone(self.res_balance.calculation(), "cerrar la ventana suelta el cálculo")
            self.assertEqual(self.res_balance._SUMMARY.summary, [])
            self.assertEqual(reports, [({"INFO"}, self.i18n.tr("Calculation discarded: nothing has been written in the project"))])
            self.assertIsNotNone(held)
        self.held()
        script = operator_self(self.cls(BALANCE), confirm=False, discard=True, in_steps=False, report=lambda level, text: None)
        self.assertEqual(self.cls(BALANCE).execute(script, bpy.context), {"FINISHED"})
        self.assertIsNone(self.res_balance.calculation())

    def test_c2_when_the_plan_already_has_its_balance_the_window_says_why_it_cannot_create_and_still_closes_with_discard(self) -> None:
        """RF-031-15, UI-13, UI-16 (T44; H3-8): si el plan ya tiene su balance en la versión, la ventana dice **por qué no se puede crear** (en alerta, partido al ancho) y solo deja el botón que cierra la
        ventana y descarta el cálculo (sin botón de aceptar); sin cálculo abierto, dice que no lo hay y deja el mismo botón."""
        self.held(exists=True)
        shown = self.drawn(confirm=True)
        self.assertEqual([item for item in shown.items if item.kind == "operator"], [])
        self.assertIn("No se puede crear: el plan ya tiene su balance", shown.texts())
        (footer,) = shown.of_kind("template_popup_confirm")
        self.assertEqual((footer.target, footer.options["cancel_text"]), ("", "Descartar el cálculo"), "sin botón de aceptar: solo el que cierra")
        self.res_balance.discard_calculation()
        empty = self.drawn(confirm=True)
        self.assertIn("No hay un cálculo abierto: calcule antes", empty.texts())
        self.assertEqual(empty.of_kind("template_popup_confirm")[0].options["cancel_text"], "Descartar el cálculo")

    # --- d: el selector de ficheros de «Exportar el balance…» (H3-9) ---------------------------------------

    def test_d_the_labels_of_the_export_file_selector_fit_the_column_of_options(self) -> None:
        """RF-031-19, UI-28 (T44; H3-9): los rótulos que «Exportar el balance…» dibuja en el selector de ficheros («Balance», «Sustituir») caben en la columna de opciones a 1,0, 1,25 y 1,5556, en español y en
        inglés: el H3 vio cortado «Balance de t…» (el rótulo era «Balance de tierras»)."""
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for scale in SCALES:
                with self.subTest(idioma=language, escala=scale):
                    shown = draw(self.cls(EXPORT), bpy.context, plan=PLAN, overwrite=False)
                    props = {item.target: item.text for item in shown.of_kind("prop")}
                    self.assertEqual(sorted(props), ["overwrite", "plan"])
                    for name, text in props.items():
                        self.assertTrue(text, name)
                        self.assertLessEqual(self.labels.label_px(text, scale=scale), EXPORT_COLUMN_PX, f"«{text}»: {self.labels.label_px(text, scale=scale):.0f} px")
        self.i18n.set_language("es")
        self.assertEqual({item.target: item.text for item in draw(self.cls(EXPORT), bpy.context, plan=PLAN, overwrite=False).of_kind("prop")}, {"plan": "Balance", "overwrite": "Sustituir"})


if __name__ == "__main__":
    unittest.main()
