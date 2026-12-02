# SPDX-License-Identifier: GPL-3.0-or-later
"""La ficha de una fase y de un avance, lo que no necesita proyecto (spec 022, T37; RF-022-30; UI-08): el contorno fijado, el estado obsoleto con su causa y las pistas sobre el MDT con datos a mano, y que todo texto de la ficha pasa por el catálogo de idioma con su español y los mismos marcadores.

Las clases con proyecto (``PhaseCardTest``, ``AdvanceCardTest``, ``NoCalculationTest`` y ``StaleCardTest``; ≈ 10 s) pasaron al paso «hito» en la T63 (B-2, DIFF-022g; plan 022 §7.4): están en ``milestone_advance_card.py``, que ``tools/check.py --completo`` ejecuta."""

from __future__ import annotations

import ast
import unittest
from typing import Any

from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR

advance_card = import_geoblender("reserves.advance_card")
i18n = import_geoblender("core.i18n")


def texts(entries: Any, kind: str | None = None) -> list[str]:
    return [entry.text for entry in entries if kind is None or entry.kind == kind]


def contains(entries: Any, wanted: str, kind: str | None = None) -> bool:
    return any(wanted in text for text in texts(entries, kind))


class PureRenderTest(unittest.TestCase):
    """RF-022-30: lo que no sale de la prueba con proyecto, con datos a mano: el contorno fijado, el estado obsoleto con su causa y las pistas sobre el MDT."""

    def advance(self, **changes: Any) -> Any:
        base: dict[str, Any] = dict(plan="pl01", plan_name="Plan de prueba", period="a1", period_name="Año 1", order=1, front="f1", front_name="Frente oeste", start="2027-01-01", end="2028-01-01",
                                    years="1,00 año", position="12,50 m", reached="1.000 t", target="1.010 t", diff="-0,99 %", fixed=False, version="V01", stale=None, tonnage_stale=None,
                                    groups=(), mdt="", mdt_surface="", findings=())
        base.update(changes)
        return advance_card.AdvanceFacts(**base)

    def test_a_a_fixed_contour_says_so(self) -> None:
        """RF-022-30, RF-022-14: el avance fijado a mano lo dice con texto."""
        found = advance_card.advance_entries(self.advance(fixed=True))
        self.assertTrue(contains(found, i18n.tr("Contour: fixed by hand"), "field"))
        self.assertFalse(contains(found, i18n.tr("Contour: calculated by Geoblender"), "field"))

    def test_b_a_stale_advance_says_it_is_and_why(self) -> None:
        """RF-022-30, UI-25: obsoleto, con la causa que da la 008, en alerta."""
        found = advance_card.advance_entries(self.advance(stale="Obsoleto: cambió Producción anual"))
        stale = [entry for entry in found if entry.alert and "Producción anual" in entry.text]
        self.assertEqual(len(stale), 1)
        self.assertTrue(contains(found, i18n.tr("Out of date"), "field") or "Obsoleto" in stale[0].text)

    def test_c_an_mdt_with_tracks_names_the_last_surface_of_the_chain(self) -> None:
        """RF-022-30, RF-022-17: con pistas grabadas, el MDT del avance con pistas es la última superficie de la cadena."""
        found = advance_card.advance_entries(self.advance(mdt="mdt", mdt_surface="Pista del avance 1"))
        self.assertTrue(contains(found, "Pista del avance 1", "field"))
        self.assertFalse(contains(found, i18n.tr("MDT of the advance: it has no tracks or platforms on it"), "field"))

    def test_d_the_card_is_in_both_languages(self) -> None:
        for language in ("es", "en"):
            i18n.set_language(language)
            self.addCleanup(i18n.set_language, "es")
            found = advance_card.advance_entries(self.advance(fixed=True))
            self.assertTrue(all(entry.text for entry in found))


class MessagesTest(unittest.TestCase):
    """UI-08, principio 10: todo texto de la ficha pasa por el catálogo de idioma, con su español y los mismos marcadores."""

    def test_every_msgid_of_the_card_and_of_the_views_is_translated_with_its_placeholders(self) -> None:
        """RF-022-30: cada ``tr("…")`` de ``advance_card`` y de ``bl/scene/phase_views`` y ``bl/ui/plan_card`` tiene su traducción al español con exactamente los mismos marcadores."""
        messages = dict(i18n.load_messages())
        for relative in ("reserves/advance_card.py", "bl/scene/phase_views.py", "bl/ui/plan_card.py", "bl/ui/card.py"):
            tree = ast.parse((EXTENSION_DIR / relative).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args and isinstance(node.args[0], ast.Constant):
                    msgid = str(node.args[0].value)
                    with self.subTest(file=relative, msgid=msgid):
                        self.assertIn(msgid, messages)
                        self.assertEqual(i18n.placeholders(msgid), i18n.placeholders(messages[msgid]))
        for msgid in ("Phase", "Advance", "Scheduling"):  # el nombre generado de sus objetos y su colección
            self.assertIn(msgid, messages)


if __name__ == "__main__":
    unittest.main()
