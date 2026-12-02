# SPDX-License-Identifier: GPL-3.0-or-later
"""La causa de obsolescencia del plan de avances, con un proyecto y sin claves internas (spec 031, T41; hallazgo A-3 de la verificación; RF-031-13; RF-022-27; UI-08).

Con los avances y las toneladas de un plan creados de verdad (el caso de ``milestone_advance_export``), **cambiar el plan** (otro nombre: se escribe su tabla ``res_plan``) deja obsoletos los avances y las
toneladas con la causa de la 008 «cambió «res_plan»». Lo que enseña quien la muestra —la fila «Estado del plan» del CSV, el aviso al exportar y la ficha de los avances— la dice **por lo que es** («plan de
avances»), no con el nombre de la tabla; lo que guarda la 008 (la causa del grafo) no cambia, y al recalcular desaparece.

Se ejecuta con el paso «hito» de ``tools/check.py --completo`` (el proyecto con los avances tarda más de 1 s).
"""

from __future__ import annotations

import dataclasses

from tests.support.package import import_geoblender
from tests.unit.reserves import milestone_advance_export as base

advance_card = import_geoblender("reserves.advance_card")
advance_export = import_geoblender("reserves.advance_export")
stale = import_geoblender("core.provenance.stale")


class PlanCauseTest(base.ExportCase):
    """RF-031-13, RF-022-27, UI-08: la causa de un plan de avances obsoleto, sin claves de tablas. **Al final** (cambia el proyecto y lo deja como estaba)."""

    def test_z_the_cause_of_an_advances_plan_names_what_changed_and_not_its_table(self) -> None:
        """RF-031-13, RF-022-27, UI-08 (T41; A-3): con el plan cambiado, la causa que dice la fila del CSV y el aviso («cambió …») nombra los datos del plan por lo que son, en español y en inglés, sin ninguna
        clave de tabla (``res_``), igual que la ficha de los avances; la causa **del grafo** (lo que guarda la 008) sigue nombrando la tabla, y al recalcular desaparece."""
        self.blank().store(dataclasses.replace(self.plan_one, name="Plan renombrado"))
        try:
            advances, _tonnage = self.uids()
            with self.project.read() as conn:
                raw = stale.item_text(conn, stale.OPERATION, advances, language="es") or ""
                card = advance_card._stale(conn, advances) or ""  # noqa: SLF001
            self.assertIn("res_plan", raw, "lo que guarda y dice la 008 es lo de siempre")
            spanish = advance_export.stale_cause(self.project, self.code, version=self.v1.code)
            english = advance_export.stale_cause(self.project, self.code, version=self.v1.code, language="en")
            self.assertIn("plan de avances", spanish)
            self.assertIn("advances plan", english)
            for text in (spanish, english, card):
                self.assertNotIn("res_", text)
            self.assertTrue(card.startswith("Obsoleto: cambió "), card)
        finally:
            self.recompute_all()
        self.assertEqual(advance_export.stale_cause(self.project, self.code, version=self.v1.code), "", "al recalcular, desaparece")
