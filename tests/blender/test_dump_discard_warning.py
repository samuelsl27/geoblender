# SPDX-License-Identifier: GPL-3.0-or-later
"""Descartar un destino avisa de lo que lo usa, sin proyecto (spec 031, T40; hallazgo A-2 de la verificación; UI-08, UI-20, UI-01, UI-28, UI-34; plan 031 §5.3.3).

«Quitar» un destino es **descartarlo** (``des_entity_discard``): su ventana dice, además de las entidades que se le apoyan (``entities.dependents``, las de la 015), **los balances de tierras que leen su
curva** (``reserves.balance_card.read_dump_balances``) y **los planes del balance que lo abren** (``reserves.balance_plan_store``), con el nombre que les dio la persona (nunca su código) y **antes** de pedir el
motivo. Sin nada de eso, no avisa de nada nuevo. Lo que necesita un proyecto de verdad (leer los balances y los planes guardados) está en ``milestone_dump_discard_warning`` (paso «hito»); aquí, lo que lee
se sustituye por lo que habría leído y se mira lo que la ventana dice y lo que cuesta.

- (a) **``_dump_uses``** reúne los balances vigentes que incluyen el destino y, de los planes del balance, **solo los que lo abren** (con los periodos que lo abren, por su nombre); sin ninguno, no hay nada.
- (b) **La ventana** dice los balances y los planes antes del motivo, partidos en líneas que caben, sin claves internas (UI-08) y en los dos idiomas (UI-34); sin lo que lo usa, es la de siempre.
- (c) **Sin lo que lo usa**, la ventana es la de siempre, hasta la altura.
- (d) **Cabe** (UI-01, UI-28): con varios balances y planes, la ventana no pasa de la altura de la pantalla a 1,0, 1,25 y 1,5556 según el modelo de alturas, y ninguna etiqueta se corta.

Se ejecuta con ``tools/run_blender_tests.py`` (sin pantalla: se dibuja en un diseño falso).
"""

import contextlib
import importlib
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

from tests.blender.test_ui_labels_cut import SCALES, cut_labels
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support.blender_ext import module_name
from tests.support.fake_layout import operator_self

DISCARD = "geoblender.des_entity_discard"
FORBIDDEN = ("res.balance", "des.dump", "geoblender.", "res_balplan", "des_dcc", "_m3", "DMP-", "msgid")
"""Lo que nunca sale en un texto visible (UI-08): ni un identificador, ni una clave de parámetro, ni un código de destino."""
BALANCE_NAMES = ("Balance de la ampliación norte 2027", "Balance alternativo")
PLAN_ROWS = (("plan_a", "Plan de la ampliación norte 2027", (("2026", "Periodo 2026"), ("2027", "Periodo 2027"))), ("plan_b", "Plan alternativo", (("2028", "Periodo 2028"),)),
             ("plan_c", "Plan que no lo abre", ()))


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


def _dump_plan(dependents: tuple[Any, ...] = ()) -> SimpleNamespace:
    """Lo que ``design.entity_store.discard_plan`` da de un destino (el tipo de la entidad es el de un destino)."""
    return SimpleNamespace(code="DMP-001", name="Escombrera de la zona norte", kind="dump", state="current", calculated=True, dependents=dependents, lines=lambda language="es": ())


def _stored(code: str, name: str) -> SimpleNamespace:
    return SimpleNamespace(code=code, name=name)


def _balance_plan(code: str, name: str, openings: tuple[tuple[str, str], ...]) -> SimpleNamespace:
    """Un plan del balance de mentira: sus periodos y cuáles abren el destino (``opened_in``, como el del dominio)."""
    return SimpleNamespace(code=code, shown=name, periods=tuple(SimpleNamespace(code=item[0], shown=item[1]) for item in openings),
                           opened_in=lambda period, kept=openings: ("DMP-001",) if any(item[0] == period for item in kept) else ())


class DumpDiscardWarningTest(unittest.TestCase):
    """La extensión habilitada una vez, sin proyecto abierto: la ventana se dibuja de lo que se pone en ella."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        for name, module in (("des", "bl.ops.des"), ("i18n", "core.i18n"), ("commands", "bl.ui.commands"), ("labels", "bl.ui.labels"), ("card", "reserves.balance_card"), ("plan_store", "reserves.balance_plan_store")):
            setattr(cls, name, _module(module))

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    # --- Ayudas -------------------------------------------------------------------------------

    def read(self, *, balances: tuple[str, ...] = BALANCE_NAMES, plans: tuple[Any, ...] = PLAN_ROWS) -> tuple[Any, mock.Mock]:
        """``_dump_uses`` con lo que el proyecto de mentira diría: los balances vigentes del destino y los planes del balance; da lo que reunió y el proyecto (para ver cómo lo leyó)."""
        project = mock.Mock()
        project.read = mock.Mock(side_effect=lambda: contextlib.nullcontext("conn"))
        found = [SimpleNamespace(name=name) for name in balances]
        kept = {code: _balance_plan(code, name, openings) for code, name, openings in plans}
        with (mock.patch.object(self.card, "read_dump_balances", return_value=found) as dumped,
              mock.patch.object(self.plan_store, "read_balances", return_value=tuple(_stored(code, name) for code, name, _openings in plans)),
              mock.patch.object(self.plan_store, "read_balance", side_effect=lambda _project, code, **_kw: kept[code])):
            uses = self.des._dump_uses(project, "uid-v01", "DMP-001")
        dumped.assert_called_once()
        self.assertEqual(dumped.call_args.args[1:3], ("uid-v01", "DMP-001"), "los balances de la versión activa que incluyen ese destino")
        return uses, project

    def drawn(self, uses: Any, *, dependents: tuple[Any, ...] = ()) -> list[str]:
        """Los textos que dibuja la ventana de descartar con lo que se le apoya y lo que lo usa."""
        cls = self.commands.registered_class(DISCARD)
        fake = operator_self(cls, entity="DMP-001", reason="", in_steps=False, _plan=_dump_plan(dependents), _uses=uses)
        cls.draw(fake, SimpleNamespace())
        return list(fake.layout.texts())

    def height(self, uses: Any) -> int:
        cls = self.commands.registered_class(DISCARD)
        fake = operator_self(cls, entity="DMP-001", reason="", in_steps=False, _plan=_dump_plan(), _uses=uses)
        cls.draw(fake, SimpleNamespace())
        return dh.height(fake.layout)

    # --- a: lo que lo usa ---------------------------------------------------------------------

    def test_a_the_uses_of_a_dump_are_the_balances_that_read_its_curve_and_only_the_plans_that_open_it(self) -> None:
        """UI-20 (T40; A-2): ``_dump_uses`` reúne, por su **nombre**, los balances vigentes de la versión que incluyen el destino y, de los planes del balance, **solo los que lo abren**, con los
        periodos que lo abren (también por su nombre); un plan que no lo abre no sale; sin balances ni planes, nada (``DumpUses`` vacío, falso)."""
        uses, project = self.read()
        self.assertEqual(uses.balances, BALANCE_NAMES)
        self.assertEqual(uses.plans, (("Plan de la ampliación norte 2027", ("Periodo 2026", "Periodo 2027")), ("Plan alternativo", ("Periodo 2028",))))
        self.assertTrue(uses)
        project.read.assert_called()
        nothing, _project = self.read(balances=(), plans=(("plan_c", "Plan que no lo abre", ()),))
        self.assertEqual((nothing.balances, nothing.plans), ((), ()))
        self.assertFalse(nothing)
        empty, _project = self.read(balances=(), plans=())
        self.assertFalse(empty)

    # --- b: la ventana -------------------------------------------------------------------------

    def test_b_the_window_says_the_balances_and_the_plans_before_the_reason_with_their_names_and_no_internal_key(self) -> None:
        """UI-08, UI-20, UI-34 (T40; A-2): la ventana de descartar un destino dice, **antes del motivo**, los balances que leen su curva y los planes que lo abren (con sus periodos), con el nombre de
        persona; ningún código ni clave interna; en inglés, lo mismo. Sin lo que lo usa, los textos son los de siempre (nada nuevo)."""
        uses, _project = self.read()
        before = self.drawn(self.des.DumpUses())
        self.assertNotIn("Plan alternativo", " ".join(before))
        shown = self.drawn(uses)
        text = " ".join(shown)
        for name in (*BALANCE_NAMES, "Plan de la ampliación norte 2027", "Periodo 2026", "Periodo 2027", "Plan alternativo", "Periodo 2028"):
            self.assertIn(name, text)
        self.assertNotIn("Plan que no lo abre", text)
        self.assertEqual(shown[-1], "Motivo", "el motivo, lo último")
        self.assertLess(text.index("Balance alternativo"), text.index("Motivo"))
        for forbidden in FORBIDDEN:
            self.assertNotIn(forbidden, text.replace("DMP-001", ""), forbidden)
        self.assertEqual([item for item in shown if item in before], before, "lo de siempre sigue y en su orden")
        self.i18n.set_language("en")
        english = " ".join(self.drawn(uses))
        self.assertIn("Balance alternativo", english)
        self.assertNotIn("Motivo", english)
        self.assertNotIn("balances de tierras", english)

    def test_c_without_uses_the_window_is_the_one_of_always(self) -> None:
        """UI-20 (T40): sin balances ni planes (o sin leerlos: una entidad que no es un destino), ni una línea más que antes."""
        self.assertEqual(self.drawn(self.des.DumpUses()), self.drawn(None))
        self.assertEqual(self.height(self.des.DumpUses()), self.height(None))

    # --- d: cabe -------------------------------------------------------------------------------

    def test_d_the_window_with_several_balances_and_plans_fits_at_the_three_scales_and_no_label_is_cut(self) -> None:
        """UI-01, UI-28 (T40): con tres balances y tres planes de varios periodos (la lista se parte en líneas que caben), la ventana no pasa de 1001 px a 1,0, 1,25 y 1,5556 según el modelo de
        alturas y ninguna etiqueta se corta; la altura medida **en pantalla** es del H3 (T38)."""
        many = tuple((f"plan_{index}", f"Plan del balance de la escombrera número {index}", tuple((f"p{n}", f"Periodo del año 20{n:02d}") for n in range(1, 5))) for index in range(3))
        uses, _project = self.read(balances=("Balance uno", "Balance dos", "Balance tres"), plans=many)
        self.assertEqual(len(uses.plans), 3)
        width = self.labels.dialog_width(self.des.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for scale in SCALES:
                with self.subTest(idioma=language, escala=scale), mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    cls = self.commands.registered_class(DISCARD)
                    fake = operator_self(cls, entity="DMP-001", reason="", in_steps=False, _plan=_dump_plan(), _uses=uses)
                    cls.draw(fake, SimpleNamespace())
                    tall = dh.height(fake.layout)
                    self.assertLessEqual(tall * scale, dh.WINDOW_PX, f"{tall} px a {scale}")
                    own = operator_self(cls, entity="DMP-001", reason="", in_steps=False, _plan=_dump_plan(), _uses=None)
                    cls.draw(own, SimpleNamespace())
                    cut = [text for text in cut_labels(fake.layout, width, self.labels.label_px, (scale,)) if text not in own.layout.texts()]  # la primera línea, de la 015, no es de esta tarea
                    self.assertEqual(cut, [])

    # --- e: la primera línea de un destino (hallazgo 1 de la T40) ------------------------------------

    def test_e_the_first_line_of_the_window_of_a_dump_has_its_name_and_no_code_and_fits_at_the_three_scales(self) -> None:
        """UI-08, UI-28 (T41; hallazgo 1 de la T40): la primera línea de la ventana de descartar **un destino** (en la 015 llevaba el código, «(DMP-001)», y era una sola etiqueta de unos 110 caracteres, cortada a 520 px)
        lleva **solo su nombre** y se parte en líneas que caben, a 1,0, 1,25 y 1,5556 y en español y en inglés, **sin filtrar nada** (ya no hay etiqueta que se corte); la de las demás entidades es la de siempre."""
        width = self.labels.dialog_width(self.des.DIALOG_WIDTH)
        wanted = {"es": "«Escombrera de la zona norte» se descartará: queda en el proyecto como registro y no se borra nada",
                  "en": "«Escombrera de la zona norte» will be discarded: it stays in the project as a record and nothing is deleted"}
        cls = self.commands.registered_class(DISCARD)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            for scale in SCALES:
                with self.subTest(idioma=language, escala=scale), mock.patch.object(self.labels.compat, "ui_scale", return_value=scale):
                    fake = operator_self(cls, entity="DMP-001", reason="", in_steps=False, _plan=_dump_plan(), _uses=None)
                    cls.draw(fake, SimpleNamespace())
                    texts = list(fake.layout.texts())
                    self.assertTrue(" ".join(texts).startswith(wanted[language]), texts[:3])
                    self.assertNotIn("DMP-001", " ".join(texts), "UI-08: el nombre que dio la persona, no el código")
                    self.assertEqual(cut_labels(fake.layout, width, self.labels.label_px, (scale,)), [], "ninguna etiqueta cortada")
        self.i18n.set_language("es")
        other = _dump_plan()
        other.code, other.name, other.kind = "PLT-001", "Carga", "platform"
        fake = operator_self(cls, entity="PLT-001", reason="", in_steps=False, _plan=other, _uses=None)
        cls.draw(fake, SimpleNamespace())
        self.assertEqual(list(fake.layout.texts())[0], "«Carga» (PLT-001) se descartará: queda en el proyecto como registro y no se borra nada", "las demás entidades, como siempre")

    def test_f_the_first_line_is_wrapped_in_more_than_one_label_for_a_dump(self) -> None:
        """UI-28 (T41): la línea de un destino son **varias etiquetas** (partida con el ayudante de etiquetas al ancho de la ventana), no una de 110 caracteres."""
        cls = self.commands.registered_class(DISCARD)
        fake = operator_self(cls, entity="DMP-001", reason="", in_steps=False, _plan=_dump_plan(), _uses=None)
        cls.draw(fake, SimpleNamespace())
        texts = list(fake.layout.texts())
        self.assertTrue(texts[0].startswith("«Escombrera de la zona norte»"))
        self.assertLess(len(texts[0]), 90, "ya no es una sola etiqueta con toda la frase")
        self.assertGreater(len([text for text in texts[:4] if "descartar" in text or "registro" in text or "borra" in text]), 1, "la frase ocupa varias etiquetas")

if __name__ == "__main__":
    unittest.main()
