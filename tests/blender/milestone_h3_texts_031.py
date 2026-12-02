# SPDX-License-Identifier: GPL-3.0-or-later
"""Los nombres y la insignia de los destinos y del balance **con un proyecto** (spec 031, T46; hallazgos H3-6 y H3-11 del H3 en pantalla; RF-031-13, RF-031-17, RF-031-20, RF-031-22; UI-04, UI-06, UI-08,
UI-25, UI-36).

Lo que no se ve sin proyecto (``test_h3_texts_031``): sobre el proyecto del hito H2 de los destinos (``milestone_dump_h2``: 400 × 400 m con celdas de 2 m, el perfil ``PERFIL_DUMP``, las máscaras de la 012), con
una escombrera, la columna de materiales, un plan del balance de un periodo con su balance y su estado por periodo:

- (a) **la ficha, el objeto y la lista de «Cargar en la vista…»** del destino llevan el nombre que se le dio («Escombrera A»), no el de su dato (``escombrera_a``);
- (b) **la lista de «Superficie de apoyo»** de «Escombrera por tongadas…» no enseña ningún código ni clave: el destino por su tipo y su nombre y su estado por el destino y el periodo;
- (c) con **un K cambiado** (el balance obsoleto), «Balance de tierras…» lleva en el menú la insignia ⚠ y su causa.

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import re
import unittest

import bpy

from tests.blender import milestone_balance_dialogs as balance_dialogs
from tests.blender import milestone_dump_h2 as h2

BALANCE, STAGE = balance_dialogs.BALANCE, balance_dialogs.STAGE
NAME_A, FIRST, SWELL, REASON = h2.NAME_A, h2.FIRST, h2.SWELL, balance_dialogs.REASON
PLAN, PERIOD, SHOWN, SOURCE = "plan_nombres", "ene", "Enero", "Cubicación de enero"
CODES = re.compile(r"[A-Z]{3}-\d{3}|\bdes_[a-z]{2,5}_|\bgis_[a-z]{2,5}_|\bres_[a-z]{2,5}_|dmp_\d|escombrera_a")


class H3NamesTest(unittest.TestCase):
    """El proyecto del hito H2 y las ayudas de la T31 (``milestone_balance_dialogs``), sin sus pruebas."""

    @classmethod
    def setUpClass(cls) -> None:
        balance_dialogs.BalanceDialogOpsTest.setUpClass.__func__(cls)  # type: ignore[attr-defined]
        cls.prepared = False

    def prepare(self) -> None:
        """Una escombrera, la columna de materiales, una cubicación, un plan de un periodo con su balance creado y su estado creado."""
        if type(self).prepared:
            return
        type(self).prepared = True
        self.make_dump(name=NAME_A, priority=1)
        self.write_column()
        self.write_cubication(SOURCE, {"u1": round(0.5 * self.capacity_of(FIRST) / SWELL["u1"], 1), "u2": 0.0})
        self.make_plan(PLAN, (PERIOD,), ((PERIOD, FIRST),), {PERIOD: SHOWN}, {PERIOD: SOURCE})
        self.panels.refresh_fills(self.project)
        self.assertEqual(self.op(BALANCE, plan=PLAN, in_steps=False), {"FINISHED"})
        self.assertEqual(self.op(BALANCE, confirm=True, in_steps=False), {"FINISHED"})
        self.panels.refresh_fills(self.project)
        self.assertEqual(self.op(STAGE, name="Estado de enero", balance=PLAN, period="ALL", dump="ALL", in_steps=False), {"FINISHED"})
        self.assertEqual(self.op(STAGE, confirm=True, in_steps=False), {"FINISHED"})

    def dump_table(self) -> str:
        ((uid,),) = self.rows("SELECT uid FROM gb_dataset WHERE name = 'des_epr_escombrera_a' AND status = 'current'")
        return str(uid)

    def test_a_the_card_the_object_and_the_load_list_of_a_dump_carry_the_name_given_to_it(self) -> None:
        """RF-031-20, UI-06, UI-08, UI-36 (T46; H3-6): de un destino de verdad, la ficha de «Elemento activo», el objeto cargado en la vista y su fila de «Cargar en la vista…» dicen «Escombrera A»."""
        self.prepare()
        uid = self.dump_table()
        card = h2._module("core.views.card")
        self.assertEqual(card.item_card(self.project, uid).title, NAME_A)
        views = h2._module("bl.scene.views")
        loader = views.loader_for("des_epr_escombrera_a")
        with self.project.read() as conn:
            record = h2._module("core.datasets.registry").get(conn, "des_epr_escombrera_a", version_uid=self.v01.uid)
        listed = views.dialog_label(self.project, loader, record)
        self.assertIn(NAME_A, listed)
        self.assertNotRegex(listed, CODES)
        outcome = views.load_datasets(bpy.context, self.project, [uid])
        self.assertFalse(outcome.errors, outcome.errors)
        self.addCleanup(views.unload_datasets, [uid])
        (obj,) = outcome.objects
        self.assertIn(NAME_A, obj.name)
        self.assertNotRegex(obj.name, CODES)
        self.assertNotRegex(" ".join(outcome.labels), CODES)

    def test_b_the_support_list_of_a_new_dump_shows_the_dumps_and_their_states_by_name(self) -> None:
        """RF-031-01, RF-031-17, UI-04, UI-08 (T46; H3-6): tras crear el estado, la lista de «Superficie de apoyo» ofrece el destino como «… «Escombrera A»» y su estado como «Estado de «Escombrera A» al final
        de «Enero»», sin ningún código ni nombre de dato."""
        self.prepare()
        self.des_panels.refresh_choices(self.project)
        self.des_panels.refresh_platform_choices(self.project)
        self.panels.refresh_choices(self.project)
        found = {identifier: label for identifier, label, _about in self.panels.start_items(None, None)}
        self.assertEqual(found["entity:DMP-001"], f"Destino del estéril «{NAME_A}»")
        self.assertEqual(found["des_dst_dmp_001_ene"], f"Estado de «{NAME_A}» al final de «{SHOWN}»")
        for identifier, label in found.items():
            with self.subTest(fila=identifier):
                self.assertNotRegex(label, CODES)

    def test_c_the_balance_order_carries_the_badge_once_a_k_leaves_its_balance_out_of_date(self) -> None:
        """RF-031-13, UI-25, UI-31 (T46; H3-11): con el balance al día, la orden no lleva insignia; cambiado el K de ``u1`` por la orden de la 008, «Balance de tierras…» lleva la insignia ⚠ y su causa."""
        self.prepare()
        provenance_ui = h2._module("bl.ui.provenance")
        idname = f"geoblender.{BALANCE}"
        provenance_ui.refresh(force=True)
        state = self.commands.command_state(bpy.context, idname)
        self.assertTrue(state is None or not state.badge, state)
        self.assertEqual(bpy.ops.geoblender.core_set_parameter(key=self.swell_key("u1"), value="1,0", reason=REASON), {"FINISHED"})
        provenance_ui.refresh(force=True)
        state = self.commands.command_state(bpy.context, idname)
        self.assertIsNotNone(state)
        self.assertEqual(state.badge, provenance_ui.INPUT_BADGE)
        self.assertIn("Obsoleto", state.note)


for _name, _value in vars(balance_dialogs.BalanceDialogOpsTest).items():  # lo de la T31 (las ayudas y el proyecto), sin sus pruebas
    if not _name.startswith(("test_", "__")) and _name not in vars(H3NamesTest) and _name != "_abc_impl":
        setattr(H3NamesTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
