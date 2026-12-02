# SPDX-License-Identifier: GPL-3.0-or-later
"""Descartar un destino avisa de lo que lo usa, en Blender y con un proyecto (spec 031, T40; hallazgo A-2 de la verificación; RF-031-22 —«Quitar» un destino—; UI-08, UI-15, UI-20; comprobación manual en la T38).

«Quitar» un destino es descartarlo (``des_entity_discard``): ``_read_plan`` lee, además de lo que se le apoya (``entities.dependents``), **los balances de tierras vigentes que leen su curva**
(``reserves.balance_card.read_dump_balances``) y **los planes del balance que lo abren** (``reserves.balance_plan_store``), y la ventana los dice **antes de pedir el motivo**, con el nombre de la
persona. Lo que no necesita el proyecto (el dibujo y las alturas de la ventana, la lectura con lo leído sustituido) está en ``test_dump_discard_warning``, en el «verde».

El proyecto es el del hito H2 de los destinos (``milestone_dump_h2.py``), con las ayudas del panel de rellenos (``milestone_dump_panel.py``). Las pruebas, en el orden de sus letras sobre el mismo estado:

- (a) **sin plan ni balance**: la ventana de un destino es la de siempre (lo que se le apoya y el motivo), sin una línea más, y leer no escribe nada;
- (b) **con un plan del balance que abre los destinos y su balance creado**: la ventana dice el balance que lee la curva del destino y el plan que lo abre, **con los periodos en que lo abre**, antes del motivo,
  y lo que se le apoya sigue donde estaba; cada destino dice **sus** periodos; ninguna clave interna sale a la vista; leer no escribe nada;
- (c) **confirmar sigue haciendo lo de siempre**: descartar con el motivo descarta el destino, sin borrar nada, y la orden no dice más que antes.

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import unittest
from types import SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_dump_h2 as h2
from tests.blender import milestone_dump_panel as panel
from tests.support import blender_ext
from tests.support.fake_layout import operator_self

DISCARD = "geoblender.des_entity_discard"
FORBIDDEN = ("res.balance", "des.dump", "res_balplan", "des_dcc", "_m3", "DMP-", "msgid")
WHY = "El destino ya no se usa: la propiedad lo cede a la ampliación"


class DumpDiscardWarningTest(unittest.TestCase):
    """El proyecto del hito H2 de los destinos con la extensión habilitada, para toda la clase."""

    @classmethod
    def setUpClass(cls) -> None:
        h2.DumpH2Test.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        for name, module in (("commands", "bl.ui.commands"), ("panels", "bl.ui.dump_panels"), ("des_panels", "bl.ui.des_panels"), ("labels", "bl.ui.labels"), ("res_balance", "bl.ops.res_balance"),
                             ("des_dump", "bl.ops.des_dump")):
            setattr(cls, name, h2._module(module))
        assert bpy.ops.geoblender.core_set_active_version(version_uid=cls.v01.uid) == {"FINISHED"}
        cls.made = {}

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")
        patcher = mock.patch.object(self.des_dump, "_call_panel", return_value={"FINISHED"})  # ``wm.call_panel`` no se puede en ``blender -b``
        patcher.start()
        self.addCleanup(patcher.stop)

    # --- Ayudas -------------------------------------------------------------------------------

    def dialog(self, code: str) -> tuple[Any, list[str]]:
        """Lo que hace ``invoke`` antes de abrir la ventana (``_read_plan``) con un ``self`` simulado, y los textos que la ventana dibuja."""
        cls = self.commands.registered_class(DISCARD)
        fake = operator_self(cls, entity=code, reason="", in_steps=False, _plan=None, _uses=None)
        fake._plan = self.des_ops.GEOBLENDER_OT_des_entity_discard._read_plan(fake)
        cls.draw(fake, bpy.context)
        return fake, fake.layout.texts()

    def plain_texts(self, code: str) -> list[str]:
        """Los textos de la ventana de ``code`` sin lo que lo usa (lo de siempre)."""
        cls = self.commands.registered_class(DISCARD)
        fake = operator_self(cls, entity=code, reason="", in_steps=False, _plan=None, _uses=None)
        fake._plan = self.entity_store.discard_plan(self.project, self.v01.uid, code)
        cls.draw(fake, bpy.context)
        return fake.layout.texts()

    def states(self) -> dict[str, Any]:
        return {entry.record.code: str(entry.record.state) for entry in self.entities.registry(self.project, self.v01.uid)}

    # --- a: sin plan ni balance -----------------------------------------------------------------

    def test_a_without_a_plan_or_a_balance_the_window_of_a_dump_says_nothing_new_and_reading_writes_nothing(self) -> None:
        """UI-20 (T40): con dos destinos (el segundo parte de la superficie del primero) y **ningún plan del balance ni balance**, la ventana de descartar el primero dice lo que se le apoya y pide el motivo;
        ninguna línea de balances ni de planes (``_uses`` vacío) y **leer no escribe nada**."""
        self.panels_refresh_choices()
        self.make_dump(name=panel.NAME_A, priority=2)
        self.make_dump(name=panel.NAME_B, layer=h2.D2_LAYER, start="entity:DMP-001", priority=1)
        before = self.state()
        fake, texts = self.dialog("DMP-001")
        self.assertEqual({row.entity for row in fake._plan.dependents}, {"DMP-002"})
        self.assertFalse(fake._uses, "ningún balance ni plan lo usa")
        joined = " ".join(texts)
        self.assertIn(panel.NAME_B, joined, "lo que se le apoya, como siempre")
        self.assertNotIn("balance", joined.lower(), "y nada del balance")
        self.assertEqual(texts[-1], "Motivo")
        self.assertEqual(self.state(), before, "leer no escribe nada")
        self.made["plain"] = texts

    # --- b: con plan y balance -----------------------------------------------------------------

    def test_b_with_a_plan_that_opens_the_dumps_and_its_balance_the_window_says_the_balance_and_the_plan_with_their_periods_before_the_reason(self) -> None:
        """UI-08, UI-20 (T40; A-2): con el plan del balance (dos periodos: el primero abre los dos destinos, el segundo solo el primero) y su balance creado, la ventana de descartar el **primer** destino dice
        el balance que lee su curva y el plan que lo abre con los **dos** periodos; la del segundo, con **uno**; todo **antes** del motivo, con los nombres de la persona y sin claves internas; lo que se le
        apoya sigue en su sitio y leer no escribe nada."""
        self.write_column()
        self.write_cubication(panel.CUBICATION_1, panel.VOLUMES_1)
        self.write_cubication(panel.CUBICATION_2, panel.VOLUMES_2)
        assert self.op(panel.PLAN, name=panel.PLAN_NAME) == {"FINISHED"}
        code = self.view().fills_plan_code
        self.made["plan"] = code
        assert self.op(panel.PERIOD, name="Enero", source_kind="UNITS", source=panel.CUBICATION_1) == {"FINISHED"}
        assert self.op(panel.PERIOD, name="Febrero", source_kind="UNITS", source=panel.CUBICATION_2) == {"FINISHED"}
        both = [{"name": panel.NAME_B, "code": "DMP-002", "chosen": True}, {"name": panel.NAME_A, "code": "DMP-001", "chosen": True}]
        assert self.op(panel.OPENING, code="enero", dumps=both) == {"FINISHED"}
        assert self.op(panel.OPENING, code="febrero", dumps=[{"name": panel.NAME_A, "code": "DMP-001", "chosen": True}, {"name": panel.NAME_B, "code": "DMP-002", "chosen": False}]) == {"FINISHED"}
        self.create_balance()
        before = self.state()
        first, texts = self.dialog("DMP-001")
        joined = " ".join(texts)
        self.assertEqual(first._uses.balances, (panel.PLAN_NAME,))
        self.assertEqual(first._uses.plans, ((panel.PLAN_NAME, ("Enero", "Febrero")),))
        self.assertEqual({row.entity for row in first._plan.dependents}, {"DMP-002"}, "lo que se le apoya, como siempre")
        self.assertIn(panel.NAME_B, joined)
        self.assertEqual(texts[-1], "Motivo")
        for name in (panel.PLAN_NAME, "Enero", "Febrero"):
            self.assertIn(name, joined)
        self.assertLess(joined.index("Febrero"), joined.index("Motivo"), "antes de pedir el motivo")
        own = [text for text in texts if text not in self.plain_texts("DMP-001")]  # lo que añade esta tarea (la primera línea, de la 015, lleva el código de la entidad)
        self.assertTrue(own)
        for text in own:
            for forbidden in FORBIDDEN:
                self.assertNotIn(forbidden, text, f"UI-08: «{text}»")
        second, _texts = self.dialog("DMP-002")
        self.assertEqual(second._uses.plans, ((panel.PLAN_NAME, ("Enero",)),), "cada destino dice sus periodos")
        self.assertEqual(second._uses.balances, (panel.PLAN_NAME,))
        self.assertEqual(self.state(), before, "leer no escribe nada")

    # --- c: confirmar -----------------------------------------------------------------------------

    def test_c_confirming_still_discards_the_dump_with_its_reason_and_deletes_nothing(self) -> None:
        """UI-15, UI-20 (T40): aceptar la ventana (con el motivo) descarta el destino como antes: nada se borra, el estado pasa a descartado y el segundo destino (que partía de él) queda como «apoyo retirado»;
        el aviso no cambia lo que la orden escribe."""
        datasets = self.rows("SELECT COUNT(*) FROM gb_dataset")[0][0]
        self.assertEqual(self.op("des_entity_discard", entity="DMP-002", reason=WHY, in_steps=False), {"FINISHED"})
        self.assertEqual(self.states()["DMP-002"], "discarded")
        self.assertEqual(self.states()["DMP-001"], "current")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM gb_dataset")[0][0], datasets, "nada se borra")


for _name, _value in vars(panel.DumpPanelOpsTest).items():  # las ayudas del panel de rellenos (crear un destino, una orden, un balance…), sin sus pruebas (que no se repiten)
    if not _name.startswith(("test_", "__")) and _name not in vars(DumpDiscardWarningTest) and _name not in ("setUpClass", "setUp", "_abc_impl", "TOPBAR_PX", "STATUSBAR_PX"):
        setattr(DumpDiscardWarningTest, _name, _value)
for _name, _value in vars(h2.DumpH2Test).items():  # y las del hito H2 (el proyecto, sus tablas y lo que lee)
    if not _name.startswith(("test_", "__")) and _name not in vars(DumpDiscardWarningTest) and _name not in ("setUp", "setUpClass", "_abc_impl"):
        setattr(DumpDiscardWarningTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
