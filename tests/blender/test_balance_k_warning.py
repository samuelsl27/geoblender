# SPDX-License-Identifier: GPL-3.0-or-later
"""El aviso de la hipótesis que cierra el balance en los diálogos del K y de los porcentajes de la 011, **sin proyecto** (spec 031, T32; HU-031-2; RF-031-14; plan 031 §5.4 A12 (B), P-13, H-22; UI-01, UI-08, UI-09,
UI-15, UI-25, UI-28).

Lo que no necesita un proyecto (lo que sí —un balance de verdad, el valor que no cambia hasta confirmar con motivo, el historial— está en ``milestone_balance_k_warning``, paso «hito», P-15). Aquí, con lo que lee el
proyecto sustituido por **hallazgos de mentira** (``HypothesisFinding``, el tipo del dominio):

- **El gancho** (a): ``core_provenance`` tiene un registro de avisos por prefijo de clave (``register_parameter_notice``) y la 011 registra el suyo para ``res.unit.`` al habilitarse y lo quita al deshabilitarse; una
  clave que no es un K ni un porcentaje (una densidad, la de otro módulo) no pregunta nada ni lee el proyecto.
- **El texto** (b): el aviso dice **el balance, el parámetro por su nombre, el valor anterior, el nuevo, el efecto en m³ y hacia dónde lo lleva**, en español y en inglés, con un formato por magnitud (K con dos
  decimales, porcentajes con su unidad, m³ con un decimal), sin ninguna clave interna (UI-08) y **sin ternarios** (un mensaje por sentido: cierra y abre).
- **Los tres diálogos** (c): el del K («Cambiar parámetro…» de la 008, el de «K…»), «Aplicar a todas» y «Porcentajes…» enseñan el aviso **antes de aceptar**, en alerta y sobre el motivo; sin hallazgos no enseñan
  nada; el cálculo no se repite en cada redibujado (UI-14); cada uno **cabe** a 1,0, 1,25 y 1,5556 y ninguna etiqueta se corta en los dos idiomas (UI-01, UI-28).
- **El motivo** (d): el aviso exige un motivo (``reserves.balance_guard.require_reason``) y lo dice con el parámetro, el valor anterior, el nuevo y el efecto.

Se ejecuta con ``tools/run_blender_tests.py`` (sin pantalla: se dibuja en un diseño falso).
"""

import contextlib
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

K_KEY, PERCENT_KEY = "res.unit.u1.swell", "res.unit.capa.arcilla.percent"
APPLY, PERCENTAGES, SET_PARAMETER = "geoblender.res_apply_swell", "geoblender.res_set_percentages", "geoblender.core_set_parameter"
FORBIDDEN = ("res.unit", "res.balance", "res_", "_m3", "swell", "geoblender.", "msgid", "{", "?")
"""Lo que nunca sale en un texto visible (UI-08): ni una clave de parámetro, ni un código, ni un marcador sin sustituir."""
WIDTH = 520
"""El ancho del diálogo del K, de «Aplicar a todas» y de «Porcentajes…» (``SET_PARAMETER_WIDTH``)."""
PARAMETER = {"key": K_KEY, "value": "1,10", "unit": "", "kind": "HIPOTESIS", "source": "", "source_kind": "DOCUMENT", "decided_by": "Samuel", "decided_at": "", "reason": "", "from_figure_uid": "",
             "scope": "PROJECT"}
SWELL = {"unit": "u1", "component": "", "scope": "PROJECT", "reason": "", "_shown": "1,10"}
SHARES = {"unit": "capa", "kind": "ADOPTADO", "source": "", "source_kind": "DOCUMENT", "decided_by": "Samuel", "reason": "", "scope": "PROJECT", "_shown": "Capa útil"}


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _values() -> list[Any]:
    return [SimpleNamespace(code="caliza", name="Caliza", value="40"), SimpleNamespace(code="arcilla", name="Arcilla", value="60")]


class KWarningTest(unittest.TestCase):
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
        cls.res_ops = _module("bl.ops.res")
        cls.core_ops = _module("bl.ops.core_provenance")
        cls.versions = _module("bl.scene.versions")
        cls.balance_model = _module("reserves.balance_model")
        cls.res_messages = _module("reserves.messages")

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def closing(self) -> Any:
        """Un K que **cierra** el balance: de 1,40 a 1,10, 28 000 m³."""
        named = self.res_messages.Named("Esponjado (K) de «Estéril 1»", "Swell (K) of «Waste 1»")
        return self.balance_model.HypothesisFinding(named, 1.40, 1.10, 28000.0, "closed", K_KEY)

    def opening(self) -> Any:
        """Un porcentaje que **abre** un déficit: de 40 a 60 %, −12 000 m³."""
        named = self.res_messages.Named("Porcentaje de «Capa útil ▸ Arcilla»", "Share of «Capa útil ▸ Arcilla»")
        return self.balance_model.HypothesisFinding(named, 40.0, 60.0, -12000.0, "opened", PERCENT_KEY)

    def with_findings(self, *findings: Any) -> Any:
        """Un proyecto de mentira, la versión activa V01 y, de lo que el balance «Plan A» dice de los cambios, los hallazgos de mentira (ninguno: ningún balance cambia); devuelve la lectura sustituida, para
        contar las veces que se llama."""
        project = SimpleNamespace(closed=False, writable=True)
        found = mock.Mock(return_value=(("Plan A", tuple(findings)),) if findings else ())
        for patcher in (mock.patch.object(self.core_ops.SESSION, "_project", project), mock.patch.object(self.versions, "active", return_value=SimpleNamespace(uid="v1", code="V01")),
                        mock.patch.object(self.core_ops, "scope_choice", return_value=None), mock.patch.object(self.res_ops, "scope_choice", return_value=None),
                        mock.patch.object(self.res_ops, "balance_hypotheses", found)):
            patcher.start()
            self.addCleanup(patcher.stop)
        return found

    def cls(self, idname: str) -> Any:
        return self.commands.registered_class(idname)

    def alerts(self, shown: FakeLayout) -> list[str]:
        """Las etiquetas en alerta del diálogo dibujado (donde sale el aviso)."""
        return [item.text for item in shown.items if item.kind == "label" and item.alert and item.text]

    # --- a: el gancho -----------------------------------------------------------------------------

    def test_a_the_units_register_their_notice_in_the_parameter_dialog_and_deactivating_removes_it(self) -> None:
        """RF-031-14 (T32): la 011 registra en «Cambiar parámetro…» un aviso para ``res.unit.`` al habilitarse y lo quita al deshabilitarse (Geoblender deja Blender como estaba); una clave de otro módulo o una
        densidad **no pregunta nada ni lee el proyecto**."""
        notices = self.core_ops._PARAMETER_NOTICES  # noqa: SLF001
        self.assertIn("res.unit.", notices)
        self.assertIs(notices["res.unit."], self.res_ops._parameter_notice)  # noqa: SLF001
        unread = SimpleNamespace(read=mock.Mock(side_effect=AssertionError("no debe leer el proyecto")))
        for key in ("res.unit.u1.density", "res.unit.capa.arcilla.density", "des.dump.dmp_001.priority", "res.min_thickness_m"):
            with self.subTest(clave=key), mock.patch.object(self.versions, "active", return_value=SimpleNamespace(uid="v1", code="V01")):  # con versión activa: si preguntara, leería
                self.assertIsNone(self.core_ops.parameter_notice(unread, key, 1.2, None))
        self.addCleanup(blender_ext.enable)  # las demás pruebas de la clase, habilitada
        blender_ext.disable()
        self.assertNotIn("res.unit.", notices, "deshabilitar quita el aviso del K")

    def test_a2_a_change_that_closes_no_balance_has_no_notice(self) -> None:
        """Sin ningún balance que el cambio cierre o abra, no hay aviso (ni un ``ParameterNotice`` vacío): ``parameter_notice`` da ``None``; sin nada que cambiar, ni se mira."""
        found = self.with_findings()
        self.assertIsNone(self.core_ops.parameter_notice(SimpleNamespace(), K_KEY, 1.10, None))
        self.assertIsNone(self.res_ops.hypothesis_notice(SimpleNamespace(), {K_KEY: 1.10}, to_version=True))
        calls = found.call_count
        self.assertIsNone(self.res_ops.hypothesis_notice(SimpleNamespace(), {}, to_version=True))
        self.assertEqual(found.call_count, calls, "sin nada que cambiar, no se lee el balance")

    # --- b: el texto ------------------------------------------------------------------------------

    def test_b_the_notice_says_the_balance_the_parameter_the_old_value_the_new_one_and_the_effect_in_both_languages(self) -> None:
        """RF-031-14, UI-07, UI-08, UI-09 (T32): el aviso de un K que cierra el balance dice **el balance, el parámetro por su nombre, 1,40, 1,10, 28 000,0 m³ y que lo lleva de déficit a cierre**; el de un
        porcentaje que lo abre, 40 % y 60 %, 12 000,0 m³ (el valor absoluto) y de cierre a déficit; en español y en inglés, con un formato por magnitud y sin ninguna clave interna."""
        self.with_findings(self.closing())
        for language in ("es", "en"):
            self.i18n.set_language(language)
            amount = self.i18n.format_number(28000.0, 1)
            notice = self.core_ops.parameter_notice(SimpleNamespace(), K_KEY, 1.10, None)
            self.assertIsNotNone(notice)
            self.assertEqual(len(notice.lines), 1, "un aviso por hallazgo, una vez (UI-09)")
            text = notice.lines[0]
            es = language == "es"
            with self.subTest(idioma=language, sentido="cierra"):
                for needed in ("Estéril 1" if es else "Waste 1", "Plan A", "1,40" if es else "1.40", "1,10" if es else "1.10", amount, "m³"):
                    self.assertIn(needed, text)
                self.assertIn("Una hipótesis cerraría" if es else "A hypothesis would close", text)
                self.assertIn("de déficit a cierre" if es else "from deficit to closed", text)
                for forbidden in FORBIDDEN:
                    self.assertNotIn(forbidden, text, f"UI-08: «{text}»")
        self.with_findings(self.opening())
        for language in ("es", "en"):
            self.i18n.set_language(language)
            amount = self.i18n.format_number(12000.0, 1)
            text = self.res_ops.hypothesis_notice(SimpleNamespace(), {PERCENT_KEY: 60.0}, to_version=False).lines[0]
            es = language == "es"
            with self.subTest(idioma=language, sentido="abre"):
                for needed in ("40 %", "60 %", amount):
                    self.assertIn(needed, text)
                self.assertNotIn("-" + amount, text, "el efecto, en valor absoluto: el sentido lo dice el texto")
                self.assertIn("abriría un déficit" if es else "would open a deficit", text)
                self.assertIn("de cierre a déficit" if es else "from closed to deficit", text)
                for forbidden in FORBIDDEN:
                    self.assertNotIn(forbidden, text, f"UI-08: «{text}»")

    def test_b2_each_direction_has_its_own_message_and_the_catalog_translates_both(self) -> None:
        """UI-06 (T32): el aviso tiene **un mensaje por sentido** (cierra y abre; ni ternarios ni una frase armada con trozos) y los dos están traducidos en el catálogo propio: el inglés no deja el español."""
        self.i18n.set_language("es")
        closing = self.res_ops.notice_text("Plan A", self.closing(), "es")
        opening = self.res_ops.notice_text("Plan A", self.opening(), "es")
        self.assertNotEqual(closing.split(":")[0], opening.split(":")[0])
        self.i18n.set_language("en")
        for finding in (self.closing(), self.opening()):
            text = self.res_ops.notice_text("Plan A", finding, "en")
            self.assertNotIn("hipótesis", text)
            self.assertNotIn("Escriba", text)

    # --- c: los tres diálogos ---------------------------------------------------------------------

    def test_c_the_parameter_dialog_shows_the_notice_before_accepting_in_alert_and_not_when_nothing_closes(self) -> None:
        """RF-031-14, UI-15, UI-25 (T32): «Cambiar parámetro…» del K (el de «K…»), con un balance que el valor cierra, enseña el aviso **antes de aceptar**, en alerta y **sobre el motivo**; sin balance que
        cierre, el diálogo es el de siempre (ni una etiqueta de más); el cálculo no se repite en cada redibujado (UI-14)."""
        cls = self.cls(SET_PARAMETER)
        self.with_findings()
        quiet = draw(cls, bpy.context, **PARAMETER)
        self.assertEqual(self.alerts(quiet), [], "sin hipótesis, nada en alerta")
        found = self.with_findings(self.closing())
        owner = operator_self(cls, **PARAMETER)
        cls.draw(owner, bpy.context)
        shown = owner.layout
        alerts = " ".join(self.alerts(shown))
        self.assertIn("1,40", alerts)
        self.assertIn("1,10", alerts)
        reason = [index for index, item in enumerate(shown.items) if item.kind == "prop" and item.target == "reason"]
        first_alert = [index for index, item in enumerate(shown.items) if item.alert and item.kind == "label"]
        self.assertEqual(len(reason), 1)
        self.assertLess(first_alert[0], reason[0], "el aviso va antes del motivo: se lee antes de aceptar")
        self.assertGreater(len(shown.texts()), len(quiet.texts()))
        calls = found.call_count
        self.assertEqual(calls, 1)
        owner.layout = FakeLayout()
        cls.draw(owner, bpy.context)
        cls.draw(owner, bpy.context)
        self.assertEqual(found.call_count, calls, "el mismo valor y ámbito no vuelve a leer el balance (UI-14)")
        owner.value = "1,15"
        cls.draw(owner, bpy.context)
        self.assertEqual(found.call_count, calls + 1, "otro valor, otra lectura")
        owner.value = ""
        owner.layout = FakeLayout()
        cls.draw(owner, bpy.context)
        self.assertEqual(self.alerts(owner.layout), [], "sin valor tecleado no hay nada que avisar")

    def test_c2_apply_to_all_shows_the_notice_of_the_k_it_gives_every_unit(self) -> None:
        """RF-031-14, UI-15 (T32): «Aplicar a todas» enseña el aviso del K que dará a todas las unidades antes de aceptar, en alerta y sobre el motivo; sin hallazgos, nada."""
        cls = self.cls(APPLY)
        proposal = {K_KEY: 1.10, "res.unit.u2.swell": 1.10}
        with mock.patch.object(cls, "_proposal", return_value=proposal):
            self.with_findings()
            self.assertEqual(self.alerts(draw(cls, bpy.context, **SWELL)), [])
            found = self.with_findings(self.closing())
            shown = draw(cls, bpy.context, **SWELL)
        self.assertEqual(found.call_args.args[2], proposal, "se mira lo que se aplicaría a todas")
        self.assertIn("28", " ".join(self.alerts(shown)))
        reason = [index for index, item in enumerate(shown.items) if item.kind == "prop" and item.target == "reason"]
        self.assertLess([index for index, item in enumerate(shown.items) if item.alert][0], reason[0])

    def test_c3_the_percentages_dialog_shows_the_notice_of_the_shares_it_would_declare(self) -> None:
        """RF-031-14, UI-15 (T32): «Porcentajes…» enseña el aviso (un porcentaje que abre un déficit, con 40 % y 60 %) antes de aceptar; sin hallazgos, nada; con lo tecleado incompleto o que no suma 100 no se
        mira el balance (la orden lo rechazará con su texto)."""
        cls = self.cls(PERCENTAGES)
        base = {**SHARES, "values": _values()}
        with mock.patch.object(cls, "_proposal", return_value={"res.unit.capa.caliza.percent": 40.0, PERCENT_KEY: 60.0}):
            self.with_findings()
            self.assertEqual(self.alerts(draw(cls, bpy.context, **base)), [])
            self.with_findings(self.opening())
            alerts = " ".join(self.alerts(draw(cls, bpy.context, **base)))
        self.assertIn("40 %", alerts)
        self.assertIn("60 %", alerts)
        with mock.patch.object(cls, "_proposal", return_value={}):
            found = self.with_findings(self.opening())
            self.assertEqual(self.alerts(draw(cls, bpy.context, **base)), [], "sin una propuesta completa no hay aviso")
            self.assertEqual(found.call_count, 0, "ni se mira el balance")

    def test_c4_the_three_dialogs_with_the_notice_fit_the_window_and_cut_no_label_in_either_language(self) -> None:
        """UI-01, UI-28 (T32): con el aviso (largo, con un nombre de unidad largo) los tres diálogos miden menos de 1001 px a 1,0, 1,25 y 1,5556 (modelo de ``tests/support/dialog_height.py``) y **ninguna
        etiqueta se corta** a ninguna escala ni en español ni en inglés."""
        named = self.res_messages.Named("Esponjado (K) de «Estéril de la cantera norte, frente de explotación del banco 1040»", "Swell (K) of «Waste of the north quarry, mining face of bench 1040»")
        finding = self.balance_model.HypothesisFinding(named, 1.40, 1.10, 3470000.0, "closed", K_KEY)
        cases = ((SET_PARAMETER, PARAMETER, None), (APPLY, SWELL, {K_KEY: 1.10}), (PERCENTAGES, {**SHARES, "values": _values()}, {PERCENT_KEY: 60.0}))
        for language in ("es", "en"):
            self.i18n.set_language(language)
            self.with_findings(finding)
            for idname, values, proposal in cases:
                cls = self.cls(idname)
                patch = mock.patch.object(cls, "_proposal", return_value=proposal) if proposal is not None else contextlib.nullcontext()
                for scale in SCALES:
                    typed = {**values, "value": "1,10" if language == "es" else "1.10"} if idname == SET_PARAMETER else values  # el decimal del idioma
                    with mock.patch.object(self.labels.compat, "ui_scale", return_value=scale), patch:
                        shown = draw(cls, bpy.context, **typed)
                    with self.subTest(idioma=language, orden=idname, escala=scale):
                        self.assertTrue(self.alerts(shown), "el aviso está")
                        self.assertEqual(dh.misfits(dh.height(shown), scales=(scale,)), [], f"{dh.height(shown)} px")
                        self.assertEqual(cut_labels(shown, self.labels.dialog_width(WIDTH), self.labels.label_px, (scale,)), [])

    # --- d: el motivo -----------------------------------------------------------------------------

    def test_d_the_notice_asks_for_a_reason_and_says_the_parameter_the_values_and_the_effect(self) -> None:
        """RF-031-14, H-22 (T32): el aviso **exige un motivo**: sin él (vacío o en blanco), ``require_reason`` lanza el error del dominio con el parámetro, el valor anterior, el nuevo y el efecto, y con motivo
        pasa; un aviso que solo informa (sin comprobación del motivo) no pide nada."""
        self.with_findings(self.closing())
        notice = self.core_ops.parameter_notice(SimpleNamespace(), K_KEY, 1.10, None)
        for blank in ("", "   "):
            with self.subTest(motivo=repr(blank)):
                with self.assertRaises(self.res_messages.ResError) as caught:
                    notice.require_reason(blank)
                text = self.core_ops.error_text(caught.exception)
                self.assertIn("no se registra sin un motivo", text)
                for needed in ("Estéril 1", "1,40", "1,10", self.i18n.format_number(28000.0, 1)):
                    self.assertIn(needed, text)
        notice.require_reason("Se ha medido el esponjado con el ensayo de la campaña de otoño")
        informative = self.core_ops.ParameterNotice(("solo un texto",))
        self.assertIsNone(informative.check_reason)
        informative.require_reason("")


if __name__ == "__main__":
    unittest.main()
