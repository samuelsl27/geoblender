# SPDX-License-Identifier: GPL-3.0-or-later
"""«Quitar una rampa de un avance…» (spec 032, T32; HU-032-5; RF-032-21, RF-032-22; UI-04, UI-08, UI-13, UI-18, UI-19, UI-28, UI-34).

Sin proyecto (lo que escribe en uno lo prueba ``tests/unit/reserves/test_advance_guide_store.py`` con ``reserves.advance_ramps``):

- (a) la orden real de la entrada ``032`` del catálogo, en Planificación tras «Traer las pistas al avance siguiente…», con su rótulo; cada propiedad con nombre y descripción y todo texto con su
  español; sin proyecto, desactivada con su causa (UI-13);
- (b) el diálogo enseña la rampa de una lista con los nombres de la persona («RAMPA · Plan · Frente · Periodo», nunca una clave), quién lo decide, la fuente y el motivo, y el resumen de lo que se
  escribirá (la rampa y el avance, que no se borran la definición ni la guía, que los avances quedan obsoletos); cabe en 1920 × 1001 a las tres escalas y ningún texto se corta, en los dos idiomas;
- (c) ejecutarla pasa las reglas del cambio de un parámetro con el valor sin la rampa, la quita con la fuente, el decisor y el motivo (por defecto, la persona de la sesión y qué rampa se quitó) y
  hace lo que sigue a cambiar un parámetro (los avances del plan quedan obsoletos con su clave); si el dominio lo rechaza, lo dice y no sigue.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender.test_ui_dialogs import _defaults
from tests.blender.test_ui_labels_cut import cut_labels
from tests.support import blender_ext
from tests.support import dialog_height as dh
from tests.support.blender_ext import module_name
from tests.support.fake_layout import FakeLayout, operator_self

REMOVE = "geoblender.res_remove_advance_ramp"
SPLIT = 0.4
"""La parte del ancho que Blender deja a los nombres de los campos con ``use_property_split``."""


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class RemoveAdvanceRampTest(unittest.TestCase):
    """La extensión habilitada una vez, sin proyecto."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.ops = _module("bl.ops.res_plan_ramp")
        cls.res_plan = _module("bl.ops.res_plan")
        cls.labels = _module("bl.ui.labels")
        cls.commands = _module("bl.ui.commands")
        cls.i18n = _module("core.i18n")
        cls.domain = _module("reserves.advance_ramps")
        cls.errors = _module("reserves.messages")
        cls.cls = cls.ops.GEOBLENDER_OT_res_remove_advance_ramp

    def setUp(self) -> None:
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        self.addCleanup(self.ops.forget_ramps)
        self.ref = self.domain.AdvanceRampRef("cantera", "Cantera", "f1", "Frente norte", "a1", "Año 1", "rampa_este", "res.plan.cantera.ramps.f1.a1")
        self.ops.forget_ramps()
        self.ops._RAMPS.refs[self.ops.ident(self.ref)] = self.ref
        self.ops._RAMPS.names[self.ops.ident(self.ref)] = "RAMPA ESTE"
        self.ops._RAMPS.items.append((self.ops.ident(self.ref), "RAMPA ESTE · Cantera · Frente norte · Año 1", "La rampa"))
        self.ops._RAMPS.key = ("fijo",)  # type: ignore[assignment]

    def fake(self, **values: Any) -> Any:
        reports: list[tuple[str, str]] = []
        found = operator_self(self.cls, report=lambda kind, message: reports.append((sorted(kind)[0], message)), properties=SimpleNamespace(is_property_set=lambda name: False),
                              bl_idname=self.cls.bl_idname, **{**_defaults(self.cls), "ramp": self.ops.ident(self.ref), **values})
        found.reports = reports
        return found

    def drawn(self, **values: Any) -> FakeLayout:
        shown = self.fake(**values)
        self.cls.draw(shown, bpy.context)
        return shown.layout

    def test_a_the_order(self) -> None:
        """RF-032-22, UI-13, UI-34: la orden real de la entrada ``032``, de ``res``, en Planificación tras «Traer las pistas al avance siguiente…», con su rótulo en los dos idiomas;
        cada propiedad con nombre y descripción; todo texto con su español; sin proyecto, desactivada con su causa."""
        self.assertIs(getattr(bpy.types, "GEOBLENDER_OT_res_remove_advance_ramp", None), self.cls)
        catalog = self.commands.catalog()
        command = catalog.commands[REMOVE]
        self.assertEqual((command.entry, command.module, command.label, command.label_es), ("032", "res", "Remove a ramp from an advance…", "Quitar una rampa de un avance…"))
        menu = catalog.menus[command.home]
        keys = [item.key for group in menu.groups for item in group.items if item.key is not None]
        self.assertEqual(keys[keys.index("geoblender.res_carry_roads") + 1], REMOVE)
        rna = bpy.ops.geoblender.res_remove_advance_ramp.get_rna_type()
        for prop in rna.properties:
            if prop.identifier != "rna_type":
                with self.subTest(propiedad=prop.identifier):
                    self.assertTrue(prop.name and prop.description)
        self.assertFalse(bpy.ops.geoblender.res_remove_advance_ramp.poll())
        self.assertTrue(self.res_plan.reason_of(REMOVE))
        texts = {self.cls.__doc__.strip()}
        for deferred in vars(self.cls).get("__annotations__", {}).values():
            keywords = getattr(deferred, "keywords", {})
            texts |= {keywords.get("name", ""), keywords.get("description", "")}
        texts |= {text for line in (self.ops.ramp_items(None, None),) for item in line for text in item[2:3]}
        table = self.i18n.load_messages()
        spanish = set(table.values())
        self.assertEqual([text for text in sorted(texts - {""}) if not (table.get(text) or text in spanish)], [])

    def test_b_the_dialog_says_what_it_writes_fits_and_cuts_nothing(self) -> None:
        """UI-04, UI-08, UI-18, UI-01, UI-28: la rampa de una lista, quién lo decide, la fuente y el motivo, y el resumen con la rampa y el avance por su nombre (ninguna clave), lo que
        no se borra y lo que queda obsoleto; cabe a 1,0, 1,25 y 1,5556 y ningún texto se corta, en español y en inglés."""
        layout = self.drawn()
        self.assertEqual([item.target for item in layout.items if item.kind == "prop"], ["ramp", "decided_by", "source", "reason"])
        text = " ".join(item.text for item in layout.items if item.kind == "label")
        for part in ("RAMPA ESTE", "Cantera · Frente norte · Año 1", "No se borran su definición ni su guía", "quedan obsoletos"):
            self.assertIn(part, text)
        self.assertNotIn("res.plan.", text)
        self.assertNotIn("rampa_este", text)
        self.assertEqual(dh.misfits(dh.height(layout), self.ops.DIALOG_WIDTH), [])
        width = self.labels.dialog_width(self.ops.DIALOG_WIDTH)
        for language in ("es", "en"):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                layout = self.drawn()
                self.assertEqual(cut_labels(layout, width, self.labels.label_px), [])
                split = FakeLayout([item for item in layout.items if item.kind == "prop" and item.text])
                for item in split.items:
                    item.kind = "label"
                self.assertEqual(cut_labels(split, width * SPLIT, self.labels.label_px), [])

    def test_c_running_it_removes_the_ramp_with_who_and_why(self) -> None:
        """RF-032-21, RF-032-22, RF-015-16: con las reglas del cambio de un parámetro (el valor sin la rampa), la quita con la persona de la sesión y el motivo que dice qué rampa (vacíos en el
        diálogo) y hace lo que sigue a cambiar el valor (los avances del plan, obsoletos con su clave); un rechazo del dominio se dice y no sigue."""
        project = mock.MagicMock()
        project.session.user_host = "persona@equipo"
        store = mock.MagicMock()
        store.get.return_value = SimpleNamespace(value="rampa_oeste, rampa_este")
        patches = (mock.patch.object(self.ops, "SESSION", SimpleNamespace(project=project)), mock.patch.object(self.ops.scene_versions, "active_version", return_value="uid-v01"),
                   mock.patch.object(self.res_plan, "reason_of", return_value=""), mock.patch.object(self.ops, "_ensure_ramps"),
                   mock.patch.object(self.ops, "ParameterStore", return_value=store), mock.patch.object(self.ops.undo_watch, "record"),
                   mock.patch.object(self.ops.ui_provenance, "refresh", return_value=False))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        with mock.patch.object(self.ops, "check_parameter_change") as check, mock.patch.object(self.ops, "parameter_changed") as changed, \
                mock.patch.object(self.domain, "remove_advance_ramp", return_value="rampa_oeste") as remove:
            shown = self.fake()
            self.assertEqual(self.cls.execute(shown, bpy.context), {"FINISHED"})
            check.assert_called_once_with(project, self.ref.key, "rampa_oeste", "uid-v01")
            remove.assert_called_once()
            self.assertIs(remove.call_args.args[1], self.ref)
            kwargs = remove.call_args.kwargs
            self.assertEqual((kwargs["version_uid"], kwargs["decided_by"], kwargs["source"]), ("uid-v01", "persona@equipo", "persona@equipo"))
            self.assertIn("RAMPA ESTE", kwargs["reason"])
            changed.assert_called_once_with(project, self.ref.key, "uid-v01")
            self.assertIn("RAMPA ESTE", shown.reports[-1][1])
        self.setUp()
        refused = self.errors.ResError("res.advance_ramp_not_held", obj="Avance", field="rampas", value="rampa_este", advance=self.ref.advance_name)
        with mock.patch.object(self.ops, "check_parameter_change"), mock.patch.object(self.ops, "parameter_changed") as changed, \
                mock.patch.object(self.domain, "remove_advance_ramp", side_effect=refused):
            shown = self.fake(decided_by="Directora", reason="La rampa pasa al avance siguiente")
            self.assertEqual(self.cls.execute(shown, bpy.context), {"CANCELLED"})
            changed.assert_not_called()
            self.assertEqual(shown.reports[-1][0], "ERROR")
            self.assertIn("ya no tiene la rampa", shown.reports[-1][1])


if __name__ == "__main__":
    unittest.main()
