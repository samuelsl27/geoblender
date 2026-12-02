# SPDX-License-Identifier: GPL-3.0-or-later
"""La definición de una rampa **por guía** sobre un proyecto, como prueba de **hito** (spec 032, T02; HU-032-1; RF-032-01, RF-032-02 y, de
RF-032-03, lo que no necesita geometría; DIFF-018q; plan 032 §5.2).

Lo que monta un proyecto del diseño (≈ 1 s) no entra en el «verde» (lección de la 018): lo puro está en ``test_pit_guide_def``. Aquí, con
la operación ``des.edit_pit_ramps`` de la 018: la rampa por guía **se crea** (sus valores de lista, en texto JSON canónico), **se lee** (de
los parámetros, con ``check_ramp`` y ``guide_values``), **se edita** (se completa con sus rellanos y sus revueltas en una versión y se
renombra sin tocar el código) y **se rechaza** con su campo y su valor sin dejar nada. Valores de prueba, inventados.
"""

from __future__ import annotations

import json
from typing import Any

from tests.support.package import import_geoblender
from tests.unit.design.milestone_pit_rose_ramp_operation import _Case, declaration
from tests.unit.design.test_pit_guide_def import FULL, guide
from tests.unit.design.test_pit_ramp_def import PD

params = import_geoblender("design.params")
pit_ramp_def = import_geoblender("design.pit_ramp_def")


class GuideRampOperationTest(_Case):
    def stored(self, code: str, version: Any = None) -> dict[str, Any]:
        """Los valores que tiene la rampa ``code`` en el ámbito (la versión y, si no, el proyecto), por último segmento de la clave."""
        found: dict[str, Any] = {}
        for param in params.PitRampParam:
            record = None
            if version is not None:
                record = self.value(params.pitramp_key(code, param), version=version)
            if record is None or record.value is None:
                record = self.value(params.pitramp_key(code, param))
            found[param.value] = None if record is None else record.value
        return found

    def read(self, code: str, name: str, version: Any = None) -> Any:
        return pit_ramp_def.check_ramp(name, code, self.stored(code, version), max_gradient_pct=PD, road_profile_name="PISTA_PRINCIPAL")

    def test_a_guide_ramp_is_created_and_read(self) -> None:
        """RF-032-01, RF-032-02, DIFF-018q: la rampa por guía es una fila de ``des_pit_ramp`` con su código y sus valores como parámetros
        con su origen y decisor; los de lista, en su texto canónico; leída, es la que se pidió."""
        made = self.ramp("GUIA CREADA", guide(**FULL))
        self.assertEqual(made.created, ("guia_creada",))
        record = self.value(params.pitramp_key("guia_creada", "levels"))
        self.assertEqual((record.value, record.kind, record.decided_by), ('{"start":400.0,"top":440.0}', "ADOPTADO", "Samuel (IMGA)"))
        self.assertIsNone(self.value(params.pitramp_key("guia_creada", "sense")))
        found = self.read("guia_creada", "GUIA CREADA")
        self.assertEqual(found, pit_ramp_def.check_ramp("GUIA CREADA", "guia_creada", guide(**FULL), max_gradient_pct=PD,
                                                        road_profile_name="PISTA_PRINCIPAL"))
        values = pit_ramp_def.guide_values(found)
        self.assertEqual((values.guide.layer, values.levels.top, values.switchbacks.vertices), ("guias_rampa", 440.0, (3, 5)))

    def test_a_guide_ramp_is_completed_in_a_version_and_renamed(self) -> None:
        """RF-032-01, RF-009-24: una rampa por guía sin rellanos ni revueltas los recibe en una versión, sin tocar los del proyecto; renombrarla
        no cambia su código ni sus valores."""
        self.ramp("GUIA A COMPLETAR", guide())
        self.tick()
        done = pit_ramp_def.edit_pit_ramps(self.project, [pit_ramp_def.RampEdit(
            code="guia_a_completar", values={"landings": json.dumps(FULL["landings"]), "switchbacks": FULL["switchbacks"]})],
            declaration(version=self.v1.code))
        self.assertEqual(done.completed, ("guia_a_completar",))
        self.assertIsNone(self.value(params.pitramp_key("guia_a_completar", "landings")), "el proyecto no los tiene")
        in_version = pit_ramp_def.guide_values(self.read("guia_a_completar", "GUIA A COMPLETAR", self.v1.code))
        self.assertEqual((len(in_version.landings), in_version.final_landing.width_m, in_version.switchbacks.inner_radius_m), (2, 12.5, 6.5))
        in_project = pit_ramp_def.guide_values(self.read("guia_a_completar", "GUIA A COMPLETAR"))
        self.assertEqual((in_project.landings, in_project.switchbacks), ((), None))
        before = self.state()["params"]
        self.tick()
        renamed = pit_ramp_def.edit_pit_ramps(self.project, [pit_ramp_def.RampEdit(name="GUIA RENOMBRADA", code="guia_a_completar")])
        self.assertEqual(renamed.renamed, ("guia_a_completar",))
        self.assertEqual(self.state()["params"], before)

    def test_the_rejections_leave_nothing(self) -> None:
        """RF-032-01, RF-032-03, UI-09: sin la guía, con una forma que no vale, con la tope por debajo de la de arranque (al crear y al
        completar un rellano que no cabe en las cotas) o con g > pd, se rechaza con su código y su campo y **no deja nada**."""
        self.ramp("GUIA BASE", guide())
        cases = [
            ("des.pit_ramp_value_missing", "des.pitramp.guia_sin_guia.guide", lambda: self.ramp("GUIA SIN GUIA", guide(guide=None))),
            ("des.pit_ramp_value_form", "des.pitramp.guia_mala.guide", lambda: self.ramp("GUIA MALA", guide(guide="capa 3"))),
            ("des.pit_guide_levels_order", "des.pitramp.guia_al_reves.levels",
             lambda: self.ramp("GUIA AL REVES", guide(levels={"start": 440.0, "top": 400.0}))),
            ("des.pit_ramp_gradient_over", "des.pitramp.guia_empinada.gradient_pct",
             lambda: self.ramp("GUIA EMPINADA", guide(gradient_pct=PD + 1.0))),
            ("des.pit_ramp_value_form", "des.pitramp.guia_base.landings", lambda: pit_ramp_def.edit_pit_ramps(
                self.project, [pit_ramp_def.RampEdit(code="guia_base", values={"landings": {"intermediate": [{"level": 460.0, "length": 20.0}]}})],
                declaration(version=self.v2.code))),
        ]
        for code, field, call in cases:
            with self.subTest(code=code, field=field):
                error = self.reject(call)
                self.assertEqual((error.code, error.field), (code, field))
