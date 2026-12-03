# SPDX-License-Identifier: GPL-3.0-or-later
"""«Traer las pistas al avance siguiente…» (spec 022, T65; HU-022-3; RF-022-31, RF-022-17, RF-022-28, RF-022-29; D-20; DIFF-022c; plan 022 S-5; UI-01, UI-04, UI-08, UI-09, UI-10, UI-11, UI-12, UI-13,
UI-16, UI-18, UI-19, UI-24, UI-28, UI-34; comprobación manual en la T61).

Sobre el proyecto real (``blender -b``) de ``test_plan_advances_op`` (que esta clase **hereda sin repetir sus pruebas**: V01 activa, la partición ``av01``, la columna de materiales, las superficies y los
planes ``pl01`` a ``pl04`` de dos periodos y dos frentes), con los avances de ``pl01`` y ``pl03`` creados con la orden de siempre y, en V01, dos pistas por plan **definidas** sobre el MDT de su primer
avance (``res_mdt_<plan>_a1``): una pista y su ramal. Las definiciones no tienen el perfil ni la capa de puntos de la 017, así que **su cálculo se rechaza** (con la causa de la 017): es lo que enseña la
orden cuando una pista «no cabe». Con una pista real de la 017 grabada en el MDT siguiente, la prueba es ``tests/unit/reserves/milestone_advance_road.py`` (``RoadCarryTest``).

- (a) los avances de dos planes creados y las pistas de origen definidas; la orden es real (clase de ``bl.ops.res_plan_carry``, no provisional) y está activa;
- (b) **el diálogo** (UI-18, UI-12): un plan y un periodo **de listas con el nombre de la persona** (UI-04), las pistas que se traerán con una casilla cada una, y **el resumen de lo que se escribirá** antes de
  escribirlo: las pistas nuevas (con su nombre y el MDT del avance siguiente, sin claves internas), que se calculan a continuación con las reglas de las pistas, **lo que cuesta** (UI-24), y **lo que quedará
  obsoleto** (UI-18); en los dos idiomas, cabe a las tres escalas (UI-01, UI-28) y el botón dice «Traer y calcular» (UI-19);
- (c) **«Traer y calcular» desde un guion**: las pistas nuevas se crean en la **misma versión** con la partida del MDT del avance siguiente, **sin tocar las originales ni ningún MDT**, se intenta calcularlas en orden y
  **la que no cabe queda sin calcular con su causa** (y su ramal también, diciendo de cuál depende), cada aviso en el idioma de Geoblender y sin claves internas; (d) pedirlo otra vez, con la superficie ya ocupada,
  **no escribe nada** y dice cuál la ocupa (``des.entity_start_taken``);
- (e) **Esc** (RF-022-29, UI-16, UI-10, UI-11): lanzada como la interfaz (en el modal, un paso por evento), Esc a mitad deja las definiciones y **dice qué quedó sin calcular y cómo calcularlo**, sin
  temporizador, sin texto en la barra de estado y sin modales en marcha;
- (f) el último periodo del plan se rechaza **nombrando el plan y el periodo** y sin escribir nada (RF-022-31); un plan sin avances en la versión, también;
- (g) (spec 032, T21) **las rampas por guía** del frente en ese avance: una casilla por rampa en el diálogo, lo que se hará dicho antes y traerlas desde un guion.

Se ejecuta con ``tools/run_blender_tests.py``.
"""

import importlib
import unittest
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.blender import milestone_plan_h2 as h2
from tests.blender import test_plan_advances_op as advances_op
from tests.support import dialog_height as dh
from tests.support import step_modals
from tests.support import ui_strings as us
from tests.support.blender_ext import module_name
from tests.support.fake_layout import operator_self

CARRY = "geoblender.res_carry_roads"
ESCAPE = SimpleNamespace(type="ESC", value="PRESS")
PERSON = h2.PERSON


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class _Rows(list):
    """La colección ``rows`` de un operador de mentira (``clear`` y ``add``, como una ``CollectionProperty``)."""

    def add(self) -> Any:
        row = SimpleNamespace(name="", label="", selected=True)
        self.append(row)
        return row


class CarryRoadsOpTest(advances_op.AdvancesOpTest):
    """El proyecto de ``AdvancesOpTest`` (su ``setUpClass`` y sus ayudas; **sus pruebas no se repiten**) y la orden de la T65, para toda la clase (las pruebas, en el orden de sus letras)."""

    # --- Ayudas ----------------------------------------------------------------------------------------------------

    def key(self, code: str, param: str) -> str:
        return _module("design.params").entity_key(code, param)

    def define_roads(self, plan: str, first: str, second: str) -> None:
        """Una pista y su ramal, como **definiciones** en V01, sobre el MDT del primer avance de ``plan``."""
        store = self.core_params.ParameterStore(self.project)
        worlds = {first: (f"Pista {plan}", {"mode": "trace", "layer": "gis_fea_av_arranques", "profile": "pista_principal", "start": f"res_mdt_{plan}_a1", "origin": "Entrada",
                                              "destination": "Destino"}),
                  second: (f"Ramal {plan}", {"mode": "trace", "layer": "gis_fea_av_arranques", "profile": "pista_principal", "start": f"entity:{first}", "support": f"entity:{first}",
                                             "origin": f"{first}@100,5", "destination": "Destino del ramal"})}
        with self.project.write_transaction() as conn:
            for code, (name, values) in worlds.items():
                for param, value in {"name": name, **values}.items():
                    store.create(conn, self.key(code, param), value, kind="ADOPTADO", source="Prueba de la T65", source_kind="person", decided_by=PERSON, reason="Prueba de la T65",
                                 version=self.v01.code)

    def entities(self) -> dict[str, Any]:
        return {entry.record.code: entry for entry in _module("design.entities").registry(self.project, self.v01.uid)}

    def parameters_of(self, code: str) -> dict[str, Any]:
        store = self.core_params.ParameterStore(self.project)
        return {param: getattr(store.get(self.key(code, param), version=self.v01.uid), "value", None) for param in ("name", "start", "origin", "layer", "profile", "mode")}

    def carry_fake(self, **values: Any) -> Any:
        """El operador de mentira con el plan y el periodo de «Traer las pistas…» y la colección de las pistas."""
        shown = {"plan": "pl01", "period": "a1", "in_steps": False, "rows": _Rows(), "ramp_rows": _Rows()}
        properties = values.pop("properties", SimpleNamespace(is_property_set=lambda name: False))
        report = values.pop("report", lambda kind, text: None)
        return operator_self(self.cls_of(CARRY), report=report, properties=properties, **{**shown, **values})

    def reports(self) -> list[str]:
        return self.ps.take_notices()

    # --- a: los avances, las pistas y la orden --------------------------------------------------------------------------

    def test_a_the_advances_of_two_plans_and_their_roads_are_ready_and_the_order_is_real(self) -> None:
        """RF-022-31, RF-022-28, UI-13: con los avances de ``pl01`` y de ``pl03`` creados en V01 y una pista y su ramal definidos sobre el MDT del primer avance de cada uno, «Traer las pistas al avance
        siguiente…» es una clase real de ``bl.ops.res_plan_carry`` (con su ``bl_idname``), registrada, no provisional y **activa** (el estado de R-50 no da motivo)."""
        for plan in ("pl01", "pl03"):
            self.calculate(plan)
            self.assertEqual(self.create(), {"FINISHED"})
        self.assertEqual(self.advance_codes()[:1] + self.advance_codes()[-1:], ("pl01", "pl03"))
        self.define_roads("pl01", "RDW-001", "RDW-002")
        self.define_roads("pl03", "RDW-003", "RDW-004")
        cls = self.cls_of(CARRY)
        self.assertEqual(cls.bl_idname, CARRY)
        self.assertEqual(cls.__module__.rsplit(".", 1)[-1], "res_plan_carry")
        self.assertFalse(self.commands.is_provisional(cls))
        self.assertEqual(self.res_plan.reason_of(CARRY), "")
        self.assertTrue(cls.poll(bpy.context))
        self.assertIn(CARRY, self.res_plan.COMMANDS)

    # --- b: el diálogo ---------------------------------------------------------------------------------------------------

    def test_b_the_dialog_says_what_will_be_written_before_writing_it(self) -> None:
        """RF-022-31 («tras mostrar lo que se traerá y lo que quedará obsoleto»), UI-04, UI-08, UI-12, UI-18, UI-19, UI-24, UI-34, UI-01, UI-28: invocar abre un diálogo (título de la orden, botón «Traer y
        calcular») con el plan y el periodo **en listas con el nombre de la persona**, una casilla por pista que parte del MDT del periodo y su ramal, y el **resumen**: las pistas nuevas y el MDT del
        avance siguiente por su nombre, que son copia sin resultados y las originales no cambian, que se calculan a continuación y cuánto tarda cada una, y **que quedarán obsoletas, con el MDT por causa,
        al recalcular el avance siguiente**; en los dos idiomas, sin claves internas, **sin escribir nada** y a las tres escalas."""
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        cls = self.cls_of(CARRY)
        before = self.state()
        for language, title, confirm, fragments in (
                ("es", "Traer las pistas al avance siguiente…", "Traer y calcular",
                 ("Pistas nuevas sobre el MDT de «A2»: «Pista pl01 (A2)», «Ramal pl01 (A2)»", "sin sus resultados; las originales no cambian", "Se calculan a continuación",
                  "15 s por cada 2 millones de celdas", "obsoletas, con el MDT por causa, cuando se recalcule el avance «A2»")),
                ("en", "Bring the roads to the next advance…", "Bring and calculate",
                 ("New roads on the MDT of «A2»: «Pista pl01 (A2)», «Ramal pl01 (A2)»", "without their results; the originals do not change", "They are calculated next",
                  "15 s per 2 million cells", "out of date, with the MDT as the cause, when the advance «A2» is recalculated"))):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                proposal = self.carry_fake(plan="—", period="—")
                self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"})
                self.assertEqual((dialog.call_args.kwargs["title"], dialog.call_args.kwargs["confirm_text"], dialog.call_args.kwargs["width"]), (title, confirm, self.res_plan.DIALOG_WIDTH))
                self.assertEqual((proposal.plan, proposal.period), ("pl01", "a1"), "propone el primer plan con avances y su primer periodo")
                self.assertEqual([(row.name, row.selected) for row in proposal.rows], [("RDW-001", True), ("RDW-002", True)], "las pistas que parten del MDT del periodo y su ramal, marcadas")
                self.assertEqual([row.label for row in proposal.rows], ["Pista pl01", "Ramal pl01"], "con el nombre que dio la persona, sin su código")
                fake = self.carry_fake(rows=proposal.rows)
                cls.draw(fake, bpy.context)
                shown = " ".join(fake.layout.texts())
                for fragment in fragments:
                    self.assertIn(fragment, shown.replace("  ", " "))
                self.assertEqual(us.violations(shown), [], shown)
                self.assertEqual(us.violations(" ".join(row.label for row in proposal.rows)), [])
                for forbidden in ("res_mdt", "res_adv", "des_", "RDW-005"):
                    self.assertNotIn(forbidden, shown)
                props = [item.target for item in fake.layout.of_kind("prop")]
                self.assertEqual(props[:2], ["plan", "period"], "dos listas y, después, una casilla por pista")
                self.assertEqual(props[2:], ["selected", "selected"])
                self.assertEqual(dh.misfits(dh.height(fake.layout), self.res_plan.DIALOG_WIDTH), [], f"el diálogo: {dh.height(fake.layout)} px")
        self.i18n.set_language("es")
        self.assertEqual(self.state(), before, "invocar y dibujar no escriben nada")

    def test_b_b_a_chosen_branch_says_it_brings_the_road_it_leaves_from_and_none_chosen_says_so(self) -> None:
        """RF-022-31 («eligiendo … las pistas»), UI-09, UI-13: con solo el ramal marcado, el resumen dice que **se trae también la pista de la que parte** (sin ella no tendría de dónde partir); sin
        ninguna marcada, dice que hay que elegir al menos una y la orden no se lanza."""
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        cls = self.cls_of(CARRY)
        proposal = self.carry_fake(plan="—", period="—")
        cls.invoke(proposal, context, None)
        proposal.rows[0].selected = False
        fake = self.carry_fake(rows=proposal.rows)
        cls.draw(fake, bpy.context)
        shown = " ".join(fake.layout.texts())
        self.assertIn("«Pista pl01» se trae también", shown)
        self.assertEqual(us.violations(shown), [], shown)
        proposal.rows[1].selected = False
        fake = self.carry_fake(rows=proposal.rows)
        cls.draw(fake, bpy.context)
        self.assertIn("Elija al menos una pista", " ".join(fake.layout.texts()))

    # --- c y d: traer y calcular desde un guion -------------------------------------------------------------------------

    def test_c_bringing_from_a_script_creates_the_roads_in_the_same_version_and_the_one_that_does_not_fit_says_why(self) -> None:
        """RF-022-31 (1) a (3) y último párrafo, D-20, RF-022-17: desde un guion, la orden crea **en V01** una pista nueva por cada una (código y nombre propios) con **el MDT del avance siguiente como partida**
        y el ramal partiendo de la nueva, **sin tocar las originales**, y las calcula en orden: aquí el cálculo se rechaza (las definiciones no tienen el perfil de la 017), así que **quedan sin calcular con
        su causa** —la de la 017, con su nombre— y el ramal, diciendo de cuál depende; cada aviso, sin claves internas y en el idioma de Geoblender; Ctrl+Z no lo deshace (se anota)."""
        before = {code: (entry.record.start, str(entry.record.state), self.parameters_of(code)) for code, entry in self.entities().items()}
        told: list[tuple[set[str], str]] = []
        self.ps.take_notices()
        found = self.cls_of(CARRY).execute(self.carry_fake(plan="pl01", period="a1", report=lambda level, text: told.append((level, text))), bpy.context)
        self.assertEqual(found, {"FINISHED"})
        listed = self.entities()
        self.assertEqual({code: (entry.record.start, str(entry.record.state), self.parameters_of(code)) for code, entry in listed.items() if code in before}, before, "las originales no cambian")
        self.assertEqual(sorted(code for code in listed if code not in before), ["RDW-005", "RDW-006"])
        new, branch = listed["RDW-005"], listed["RDW-006"]
        self.assertEqual((new.record.name, new.record.start, str(new.record.state)), ("Pista pl01 (A2)", "res_mdt_pl01_a2", "uncalculated"))
        self.assertEqual((branch.record.name, branch.record.start, str(branch.record.state)), ("Ramal pl01 (A2)", "entity:RDW-005", "uncalculated"))
        self.assertEqual(self.parameters_of("RDW-006")["origin"], "RDW-005@100,5")
        shown = "\n".join([text for _level, text in told] + self.reports())
        self.assertIn("«Pista pl01 (A2)» queda sin calcular: ", shown)
        self.assertIn("«Ramal pl01 (A2)» queda sin calcular: «Pista pl01 (A2)», de cuya superficie parte, no se pudo calcular.", shown)
        self.assertIn("2 pistas traídas de «MDT del avance A1» a «MDT del avance A2» en V01", shown)
        self.assertIn("Pistas traídas al avance «A2»: 0 calculadas y 2 sin calcular", shown)
        # lo que dice la orden, sin claves; la causa de la primera es el texto de la 017 (aquí, el de las máscaras: el proyecto de la prueba no tiene límite legal) y no es de esta orden
        own = "\n".join(text for _level, text in told if "queda sin calcular: No se pueden" not in text)
        self.assertEqual(us.violations(own), [], own)
        for forbidden in ("res_mdt", "DesignError", "Traceback"):
            self.assertNotIn(forbidden, shown)

    def test_d_asking_again_with_the_surface_taken_writes_nothing_and_says_which_road_has_it(self) -> None:
        """RF-022-31 (si la partida ya la ocupa otra entidad), RF-015-04 (``des.entity_start_taken``), UI-09: la superficie del avance siguiente ya es la partida de la pista nueva; pedir lo mismo otra vez **no
        escribe nada** (la huella de la carpeta, los recuentos y las entidades no cambian), no trae esa pista ni su ramal y **dice cuál la ocupa** por su nombre; el resumen del diálogo lo avisa antes."""
        before = self.state()
        listed = sorted(self.entities())
        told: list[tuple[set[str], str]] = []
        found = self.cls_of(CARRY).execute(self.carry_fake(plan="pl01", period="a1", report=lambda level, text: told.append((level, text))), bpy.context)
        self.assertEqual(found, {"CANCELLED"})
        self.assertEqual(self.state(), before)
        self.assertEqual(sorted(self.entities()), listed)
        shown = "\n".join(text for _level, text in told) + "\n" + "\n".join(self.reports())
        self.assertIn("«Pista pl01»: la superficie", shown)
        self.assertNotIn("res_mdt", shown)
        self.assertIn("«MDT del avance A2» ya es la de partida de «Pista pl01 (A2)»", shown)
        self.assertEqual(us.violations(shown), [], shown)

    # --- e: Esc ----------------------------------------------------------------------------------------------------------

    def test_e_esc_in_the_middle_leaves_the_definitions_and_says_what_is_left_uncalculated(self) -> None:
        """RF-022-31 (cancelar con Esc), RF-022-29, UI-10, UI-11, UI-16: lanzada como la interfaz (en el modal, un paso por evento) con el avance en la barra de estado, **Esc a mitad deja lo que ya estaba
        hecho** (las definiciones, que se escribieron antes) y **dice qué quedó sin calcular y cómo calcularlo**; no queda temporizador, texto en la barra de estado ni modal en marcha."""
        found = bpy.ops.geoblender.res_carry_roads("EXEC_DEFAULT", plan="pl03", period="a1", in_steps=True)
        self.assertEqual(found, {"RUNNING_MODAL"})
        cls = self.cls_of(CARRY)
        (modal,) = [op for op in bpy.context.window.modal_operators if isinstance(op, cls) and getattr(op, "_steps", None) is not None]
        modal.STEP_BUDGET_S = step_modals.ONE_STEP_S
        self.assertEqual(modal.modal(bpy.context, step_modals.TIMER), {"RUNNING_MODAL"})
        self.assertTrue(modal.progress_log, "avanza con progreso")
        self.assertIn("Calculando las pistas… ", modal._status_text(SimpleNamespace(done=30, total=100)))
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"})
        said = " ".join(modal.report_log)
        self.assertIn("Cancelado: lo ya calculado queda hecho", said)
        self.assertIn("Pista pl03 (A2)", said)
        self.assertIn("«Calcular…» del menú Entidad ▾", said)
        self.assertEqual(us.violations(said), [], said)
        listed = self.entities()
        self.assertEqual((str(listed["RDW-007"].record.state), listed["RDW-007"].record.start), ("uncalculated", "res_mdt_pl03_a2"), "las definiciones siguen en la versión")
        self.assertEqual([op for op in bpy.context.window.modal_operators if isinstance(op, cls) and getattr(op, "_steps", None) is not None], [])
        self.assertEqual(self.res_plan.calculation(), None)

    def test_e_z_esc_before_the_first_step_names_the_roads_left_uncalculated_and_never_says_nothing_in_parentheses(self) -> None:
        """RF-022-31 (cancelar con Esc), RF-022-29, UI-09, UI-11, H3-N4: Esc en **el primer evento**, antes de que el cálculo dé su primer paso, deja las definiciones y el mensaje **nombra las pistas que
        quedan sin calcular** —no «(): calcúlelas…» con la lista vacía—; si ya no queda ninguna por calcular (todas hechas), lo dice sin paréntesis vacíos; la orden no deja temporizador ni modal."""
        self.calculate("pl04")
        self.assertEqual(self.create(), {"FINISHED"})
        self.define_roads("pl04", "RDW-011", "RDW-012")
        found = bpy.ops.geoblender.res_carry_roads("EXEC_DEFAULT", plan="pl04", period="a1", in_steps=True)
        self.assertEqual(found, {"RUNNING_MODAL"})
        cls = self.cls_of(CARRY)
        (modal,) = [op for op in bpy.context.window.modal_operators if isinstance(op, cls) and getattr(op, "_steps", None) is not None]
        self.assertEqual(modal.modal(bpy.context, ESCAPE), {"CANCELLED"}, "Esc es el primer evento")
        said = " ".join(modal.report_log)
        self.assertIn("Cancelado: lo ya calculado queda hecho", said)
        self.assertNotIn("()", said)
        self.assertIn("(«Pista pl04 (A2)», «Ramal pl04 (A2)»)", said)
        self.assertEqual(us.violations(said), [], said)
        self.assertEqual([op for op in bpy.context.window.modal_operators if isinstance(op, cls) and getattr(op, "_steps", None) is not None], [])
        done = SimpleNamespace(_outcome=SimpleNamespace(pending=()), _carried=SimpleNamespace(carried=()))
        for language, fragment in (("es", "todas las pistas están ya calculadas"), ("en", "all the roads are already calculated")):
            self.i18n.set_language(language)
            text = cls._cancelled_text(done)
            self.assertIn(fragment, text)
            self.assertNotIn("()", text)
            self.assertEqual(us.violations(text), [], text)
        self.i18n.set_language("es")

    # --- f: lo que se rechaza -----------------------------------------------------------------------------------------------

    def test_f_the_last_period_and_a_plan_without_advances_are_refused_naming_them_and_writing_nothing(self) -> None:
        """RF-022-31 (el último periodo, el plan sin avances), UI-09, UI-13: el último periodo del plan se rechaza **nombrando el plan y el periodo**, y un plan sin avances creados en la versión, nombrando
        el plan; **sin escribir nada** y sin lanzar ningún cálculo; en inglés, también."""
        before = self.state()
        for language, last, missing in (("es", "«A2» es el último periodo del plan «Plan pl01»", "«pl02» no tiene avances creados"),
                                        ("en", "«A2» is the last period of the plan «Plan pl01»", "«pl02» has no advances created")):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                for plan, period, expected in (("pl01", "a2", last), ("pl02", "a1", missing)):
                    told: list[tuple[set[str], str]] = []
                    found = self.cls_of(CARRY).execute(self.carry_fake(plan=plan, period=period, report=lambda level, text: told.append((level, text))), bpy.context)
                    self.assertEqual(found, {"CANCELLED"}, (plan, period))
                    self.assertTrue(any(expected in text for _level, text in told), told)
                self.assertEqual(self.state(), before)
        self.i18n.set_language("es")


    # --- g: las rampas por guía del avance (spec 032, T21) ------------------------------------------------------------------

    def test_g_the_guided_ramps_of_the_advance_are_offered_and_brought_to_the_next_one(self) -> None:
        """Spec 032, T21 (RF-032-22; RF-022-31 con la DIFF-022j), UI-04, UI-08, UI-18, UI-28: con una rampa por guía en el frente F1 del primer avance de ``pl03`` (su definición y la clave del plan,
        escritas en V01), el diálogo ofrece **una casilla por rampa** (con su nombre y su frente) y **dice antes de escribir** qué rampas nuevas salen en el avance siguiente, que copian valores y guía
        (en una capa suya) y que el plan queda obsoleto hasta recalcularlo; cabe a las tres escalas, sin claves internas. Ejecutada desde un guion con solo la rampa marcada, crea la rampa nueva
        («Rampa F1 (A2)», código ``rampa_f1_a2``), su guía copiada y la añade a F1 en A2, y lo dice; no trae ninguna pista."""
        pit_ramp_def, dparams, rparams = _module("design.pit_ramp_def"), _module("design.params"), _module("reserves.params")
        store = self.core_params.ParameterStore(self.project)
        values = {"type": "guide", "gradient_pct": 10.0, "road_profile": "pista_principal", "guide": {"layer": "gis_fea_av_arranques", "feature": "1"},
                  "levels": {"start": 1076.0, "top": 1085.0}, "deviation_m": 5.0, "margin_m": 0.5, "mode": "widen", "hump_m": 0.0}
        key = rparams.ramps_key("pl03", "f1", "a1")
        with self.project.write_transaction() as conn:
            pit_ramp_def.create_table(conn)
            conn.execute(f"INSERT INTO {pit_ramp_def.TABLE} (uid, code, name, created_by, created_at) VALUES (?, ?, ?, ?, ?)", ("uid_rampa_f1", "rampa_f1", "Rampa F1", PERSON,
                                                                                                                              "2027-01-01T00:00:00+00:00"))
            for param, value in values.items():
                checked = dparams.check_pitramp_value("Rampa F1", "rampa_f1", param, value) if isinstance(value, dict) else value
                store.create(conn, dparams.pitramp_key("rampa_f1", param), checked, kind="HIPÓTESIS", source="Prueba de la T21", source_kind="person", decided_by=PERSON, reason="Prueba",
                             version=self.v01.code)
            store.change(conn, key, value="rampa_f1", kind="ADOPTADO", source="Prueba de la T21", source_kind="person", decided_by=PERSON, reason="Prueba", version=self.v01.code)
        dialog = mock.Mock(return_value={"RUNNING_MODAL"})
        context = SimpleNamespace(window=bpy.context.window_manager.windows[0], window_manager=SimpleNamespace(invoke_props_dialog=dialog))
        cls = self.cls_of(CARRY)
        before = self.state()
        proposal = self.carry_fake(plan="pl03", period="a1", properties=SimpleNamespace(is_property_set=lambda name: name in ("plan", "period")))
        self.assertEqual(cls.invoke(proposal, context, None), {"RUNNING_MODAL"})
        self.assertEqual([(row.name, row.label, row.selected) for row in proposal.ramp_rows], [("rampa_f1", "Rampa F1 (frente «F1»)", True)])
        for row in proposal.rows:
            row.selected = False
        fake = self.carry_fake(plan="pl03", period="a1", rows=proposal.rows, ramp_rows=proposal.ramp_rows)
        cls.draw(fake, bpy.context)
        shown = " ".join(fake.layout.texts()).replace("  ", " ")
        for fragment in ("Rampas por guía que se traen", "Rampas por guía nuevas en el mismo frente del avance «A2»: «Rampa F1 (A2)»", "en una capa nueva suya con el nombre de la rampa nueva",
                         "El plan de avances queda obsoleto"):
            self.assertIn(fragment, shown)
        self.assertEqual(us.violations(shown), [], shown)
        for forbidden in ("res.plan", "rampa_f1", "des_pit"):
            self.assertNotIn(forbidden, shown)
        self.assertEqual(dh.misfits(dh.height(fake.layout), self.res_plan.DIALOG_WIDTH), [], f"el diálogo: {dh.height(fake.layout)} px")
        self.assertEqual(self.state(), before, "invocar y dibujar no escriben nada")
        told: list[tuple[set[str], str]] = []
        roads = sorted(self.entities())
        found = cls.execute(self.carry_fake(plan="pl03", period="a1", rows=_Rows(), ramp_rows=proposal.ramp_rows, report=lambda level, text: told.append((level, text))), bpy.context)
        self.assertEqual(found, {"FINISHED"})
        with self.project.read() as conn:
            self.assertEqual(pit_ramp_def.ramp_names(conn).get("rampa_f1_a2"), "Rampa F1 (A2)")
        self.assertEqual(store.get(rparams.ramps_key("pl03", "f1", "a2"), version=self.v01.uid).value, "rampa_f1_a2")
        guide = store.get(dparams.pitramp_key("rampa_f1_a2", "guide"), version=self.v01.uid).value
        self.assertIn("gis_fea_guia_rampa_f1_a2", guide)
        self.assertEqual(sorted(self.entities()), roads, "no trae ninguna pista")
        said = " ".join(text for _level, text in told)
        self.assertIn("1 rampa por guía traída del avance «A1» al «A2»", said)
        self.assertEqual(us.violations(said), [], said)

# Las pruebas que hereda de ``AdvancesOpTest`` se ocultan: aquí solo se quiere su proyecto y sus ayudas.
for _name in [item for item in dir(advances_op.AdvancesOpTest) if item.startswith("test_")]:
    setattr(CarryRoadsOpTest, _name, None)
del _name


if __name__ == "__main__":
    unittest.main()
