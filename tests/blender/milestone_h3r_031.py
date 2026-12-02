# SPDX-License-Identifier: GPL-3.0-or-later
"""«Cerrar al volumen del balance…» con un destino en el que el balance no coloca nada, **con un proyecto** (spec 031, T49; hallazgo H3R-2 de ``verificacion.md`` §10.3; RF-031-05, RF-031-22; UI-08, UI-09).

Lo que no se ve sin proyecto (``test_h3r_031``): sobre el proyecto del hito H2 de los destinos (``milestone_dump_h2``), con dos escombreras, la columna de materiales, una cubicación que cabe de sobra en la
primera y un plan de un periodo con las dos abiertas, el balance coloca **0 m³** en la segunda. Desde un guion (``EXEC``) y con el motivo escrito, cerrarla se rechaza **por su nombre** y no escribe nada; en
pantalla salía «Parámetro «des.dump.dmp_002.target_volume_m3»: 0 está fuera de su rango (0; +∞) m³.».

Se ejecuta con ``tools/run_blender_tests.py`` (paso «hito» de ``tools/check.py --completo``).
"""

import unittest

from tests.blender import milestone_balance_dialogs as balance_dialogs
from tests.blender import milestone_dump_h2 as h2

BALANCE, CLOSE = balance_dialogs.BALANCE, balance_dialogs.CLOSE
NAME_A, NAME_B, FIRST, SECOND, SWELL, REASON, FORBIDDEN = h2.NAME_A, h2.NAME_B, h2.FIRST, h2.SECOND, h2.SWELL, balance_dialogs.REASON, balance_dialogs.FORBIDDEN
PLAN, PERIOD, SHOWN, SOURCE = "plan_sin_colocado", "ene", "Enero", "Cubicación de enero"


class H3NothingPlacedTest(unittest.TestCase):
    """El proyecto del hito H2 y las ayudas de la T31 (``milestone_balance_dialogs``), sin sus pruebas."""

    @classmethod
    def setUpClass(cls) -> None:
        balance_dialogs.BalanceDialogOpsTest.setUpClass.__func__(cls)  # type: ignore[attr-defined]

    def test_a_closing_a_dump_with_nothing_placed_from_a_script_is_refused_by_its_name_and_writes_nothing(self) -> None:
        """RF-031-05, RF-031-22, UI-08, UI-09 (T49; H3R-2): con un balance de verdad que coloca 0 m³ en la segunda escombrera, «Cerrar al volumen del balance…» desde un guion dice que no hay ningún volumen al
        que cerrar **«Escombrera B»** (sin la clave del parámetro ni ningún código) y no escribe nada: ni una operación, un dato o un parámetro."""
        self.make_dump(name=NAME_A, priority=1)
        self.make_dump(name=NAME_B, layer=h2.D2_LAYER, start="entity:DMP-001", priority=2)
        self.write_column()
        self.write_cubication(SOURCE, {"u1": round(0.5 * self.capacity_of(FIRST) / SWELL["u1"], 1), "u2": 0.0})
        self.make_plan(PLAN, (PERIOD,), ((PERIOD, FIRST), (PERIOD, SECOND)), {PERIOD: SHOWN}, {PERIOD: SOURCE})
        self.panels.refresh_fills(self.project)
        self.assertEqual(self.op(BALANCE, plan=PLAN, in_steps=False), {"FINISHED"})
        self.assertEqual(self.op(BALANCE, confirm=True, in_steps=False), {"FINISHED"})
        self.panels.refresh_fills(self.project)
        self.assertEqual(self.des_dump.close_info(PLAN, SECOND).placed_m3, 0.0, "el balance lo coloca todo en la primera")
        before = self.state()
        with self.assertRaises(RuntimeError) as caught:
            self.op(CLOSE, balance=PLAN, dump=SECOND, decided_by="Samuel", reason=REASON)
        text = str(caught.exception)
        self.assertIn(f"«{NAME_B}»", text)
        self.assertIn("no hay ningún volumen al que cerrar el destino", text)
        for forbidden in (*FORBIDDEN, "fuera de su rango", "dmp_00"):
            self.assertNotIn(forbidden, text)
        self.assertEqual(self.state(), before, "lo que se rechaza no escribe nada")


for _name, _value in vars(balance_dialogs.BalanceDialogOpsTest).items():  # lo de la T31 (las ayudas y el proyecto), sin sus pruebas
    if not _name.startswith(("test_", "__")) and _name not in vars(H3NothingPlacedTest) and _name != "_abc_impl":
        setattr(H3NothingPlacedTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
