# SPDX-License-Identifier: GPL-3.0-or-later
"""Los cuatro textos del H3 repetido en pantalla, sin proyecto (spec 031, T51; hallazgos H3R-4 a H3R-7 de ``verificacion.md`` §10.3; decisión de Samuel del 30/11/2026, «Arreglar 4»; RF-031-02, RF-031-13,
RF-031-17, RF-031-18, RF-031-22, RF-031-24; UI-06, UI-08, UI-09).

- **H3R-4:** un periodo se nombra **por el nombre que le dio la persona**, no por su código: el resumen de los estados (también el aviso de lo que pisa un corte posterior) y la capacidad por periodo de la ficha
  de un relleno de hueco. La nota «no tiene nada colocado» la escribe ``design`` (``tests/unit/design/test_h3r_texts_031.py``); con un proyecto de verdad, ``milestone_h3r_texts_031``.
- **H3R-5:** «Quitar» dice «1 destino abierto» en singular y, si el plan no tiene ningún balance, **no** dice que un balance ya creado queda obsoleto.
- **H3R-6:** el rechazo por solape enseña las capas de los dos destinos como la persona las llama.
- **H3R-7:** el coste anunciado de los estados («unos 9 s» para 9) era varias veces el real (≈ 2 s con 6 y con 9). Es una **estimación** (HIPÓTESIS): una parte fija y lo medido por estado (T33, ≈ 0,08 s).

Ningún cálculo ni cifra cambia. Se ejecuta con ``tools/run_blender_tests.py`` (sin pantalla: se dibuja en un diseño falso).
"""

import contextlib
import importlib
import sqlite3
import unittest
from collections.abc import Iterator
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import mock

import bpy

from tests.support import blender_ext
from tests.support.blender_ext import module_name
from tests.support.fake_layout import draw, operator_self

STAGE = "geoblender.des_stage_dumps"
REMOVE = "geoblender.res_remove_balance_item"
PLAN = "plan_a"


def _module(name: str) -> ModuleType:
    return importlib.import_module(f"{module_name()}.{name}")


class H3RepeatedTextsTest(unittest.TestCase):
    """La extensión habilitada una vez, sin proyecto abierto."""

    @classmethod
    def setUpClass(cls) -> None:
        blender_ext.release()
        blender_ext.enable()
        cls.addClassCleanup(blender_ext.release)
        cls.addClassCleanup(blender_ext.load_file)
        for name, module in (("commands", "bl.ui.commands"), ("i18n", "core.i18n"), ("panels", "bl.ui.dump_panels"), ("dump_card_ui", "bl.ui.dump_card"), ("des_dump", "bl.ops.des_dump"),
                             ("des_ops", "bl.ops.des"), ("res_balance", "bl.ops.res_balance"), ("dump_model", "design.dump_model"), ("dump_domain", "design.dump_domain"),
                             ("design_card", "design.dump_card"), ("design_messages", "design.messages"), ("balance_card", "reserves.balance_card"),
                             ("balance_plan_store", "reserves.balance_plan_store"), ("res_provenance", "reserves.provenance"), ("grid", "gis.grid")):
            setattr(cls, name, _module(module))

    def setUp(self) -> None:
        if not blender_ext.is_enabled():
            blender_ext.enable()
        self.addCleanup(self.i18n.set_language, self.i18n.language())
        self.i18n.set_language("es")

    def cls(self, idname: str) -> Any:
        return self.commands.registered_class(idname)

    def plan_conn(self) -> sqlite3.Connection:
        """Las tablas del plan del balance que escribe ``reserves`` (plan «Plan A»: «Enero» y «Febrero», con ``DMP-003`` abierto en «Febrero») y la de los datos, en memoria."""
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        for table in (self.balance_plan_store.BALPLAN_TABLE, self.balance_plan_store.PERIOD_TABLE, self.balance_plan_store.OPEN_TABLE):
            conn.execute(self.balance_plan_store._DDL[table])  # noqa: SLF001 - el esquema que se escribe en el proyecto
        conn.execute("INSERT INTO res_balplan (uid, code, name, created_by, created_at) VALUES ('u', ?, 'Plan A', 'x', '2026-01-01')", (PLAN,))
        conn.executemany("INSERT INTO res_balplan_period (plan, position, code, name, source, kind) VALUES (?, ?, ?, ?, '', 'units')", ((PLAN, 1, "ene", "Enero"), (PLAN, 2, "feb", "Febrero")))
        conn.execute("INSERT INTO res_balplan_open (plan, position, period, dump) VALUES (?, 1, 'feb', 'DMP-003')", (PLAN,))
        conn.execute("CREATE TABLE gb_dataset (name TEXT, status TEXT)")
        return conn

    # --- H3R-4: el periodo por su nombre -----------------------------------------------------------

    def test_h3r_4a_the_summary_of_the_states_names_the_periods_of_what_covers_a_later_cut(self) -> None:
        """RF-031-17, RF-031-24, UI-08 (T51; H3R-4): el aviso del resumen de los estados que pisa el corte de un periodo posterior dice «Febrero» y «Marzo», no «feb» ni «mar», en español y en inglés."""
        finding = self.dump_model.DumpFinding("des.dump_stage_over_cut", "DMP-001", period="feb", place=(725030.0, 4400040.0), area_m2=576.0, volume_m3=1152.0, value=576.0,
                                              values={"dump": "Escombrera A", "period": "feb", "later": "mar", "value": 576.0, "volume": 1152.0, "place": "725 030; 4 400 040"})
        outcome = self.dump_model.StageOutcome((self.dump_model.StageRow("DMP-001", "feb", 10.0),), findings=(finding,))
        found = SimpleNamespace(name="Estado", outcome=outcome, prepared=SimpleNamespace(job=SimpleNamespace(period_names={"feb": "Febrero", "mar": "Marzo"})))
        for language in ("es", "en"):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                text = " ".join(line for line, _alert in self.des_dump.stage_summary_lines(found))
                self.assertIn("«Febrero»", text)
                self.assertIn("«Marzo»", text)
                self.assertNotRegex(text, r"«(feb|mar)»")

    def test_h3r_4b_the_card_of_a_pit_fill_names_each_period_of_its_capacity(self) -> None:
        """RF-031-18, RF-031-20, UI-08 (T51; H3R-4): la capacidad por periodo de la ficha de un relleno de hueco dice «Periodo «Febrero»»; el periodo que ningún plan que abra el destino nombra queda por su código."""
        facts = SimpleNamespace(figures={"volume_m3": 10.0}, capacities=(("ene", 0.0), ("feb", 53440.0), ("abr", 60000.0)), findings=(), notices=(), zone_cause=False, zones=())
        conn = self.plan_conn()
        entry = SimpleNamespace(operation_uid="op", record=SimpleNamespace(code="DMP-003", name="Relleno del hueco"))
        with mock.patch.object(self.design_card, "read_dump_facts", return_value=facts), mock.patch.object(self.balance_card, "read_dump_balances", return_value=()):
            for language, word in (("es", "Periodo"), ("en", "Period")):
                self.i18n.set_language(language)
                with self.subTest(idioma=language):
                    lines = [line.text for line in self.dump_card_ui.dump_card_lines(None, conn, SimpleNamespace(uid="v", code="V01"), entry, {})]
                    for name in ("Enero", "Febrero", "abr"):
                        self.assertTrue([text for text in lines if text.startswith(f"{word} «{name}»: ")], (name, lines))
                    self.assertFalse([text for text in lines if "«ene»" in text or "«feb»" in text], lines)

    # --- H3R-5: «Quitar» ---------------------------------------------------------------------------

    def removal_text(self, kind: str, *, opened: int = 1, balance: bool = False) -> str:
        """Lo que dice la ventana de «Quitar» (``invoke`` con un gestor de ventanas de mentira) de un plan con o sin balance en el proyecto y ``opened`` destinos abiertos en el periodo."""
        conn = self.plan_conn()
        if balance:
            conn.execute("INSERT INTO gb_dataset (name, status) VALUES (?, 'current')", (self.res_provenance.dataset_name(self.res_provenance.BALANCE_TABLE, PLAN),))
        conn.execute("INSERT INTO gb_dataset (name, status) VALUES (?, 'superseded')", (self.res_provenance.dataset_name(self.res_provenance.BALANCE_TABLE, PLAN),))

        @contextlib.contextmanager
        def read() -> Iterator[sqlite3.Connection]:
            yield conn

        project = SimpleNamespace(read=read)
        manager = SimpleNamespace(invoke_props_dialog=mock.Mock(return_value={"RUNNING_MODAL"}))
        fake = operator_self(self.cls(REMOVE), kind=kind, code="feb" if kind == "PERIOD" else PLAN, plan=PLAN, report=lambda level, said: self.fail(said),
                             _preflight=lambda context: (project, "versión"), _name=lambda given, version: "Febrero" if kind == "PERIOD" else "Plan A",
                             _plan=lambda given, version: SimpleNamespace(code=PLAN, opened_in=lambda code: ["DMP-001", "DMP-002", "DMP-003"][:opened]))
        self.assertEqual(self.cls(REMOVE).invoke(fake, SimpleNamespace(window=None, window_manager=manager), None), {"RUNNING_MODAL"})
        return str(fake._text)

    def test_h3r_5a_removing_a_period_says_one_open_dump_in_the_singular(self) -> None:
        """RF-031-22, UI-06, UI-09 (T51; H3R-5): «1 destino abierto», no «Sus 1 destinos abiertos»; con varios, en plural; sin ninguno, no cuenta destinos."""
        for language, one, many, none in (("es", "1 destino abierto,", "Sus 3 destinos abiertos", "destinos abiertos"), ("en", "1 open dump,", "Its 3 open dumps", "open dumps")):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                singular = self.removal_text("PERIOD", opened=1)
                self.assertIn(one, singular)
                self.assertNotRegex(singular, r"\b1 destinos|\b1 open dumps|Sus 1\b")
                self.assertIn(many, self.removal_text("PERIOD", opened=3))
                empty = self.removal_text("PERIOD", opened=0)
                self.assertNotRegex(empty, r"\b0 ")
                self.assertIn("Febrero", empty)

    def test_h3r_5b_without_a_balance_nothing_says_that_one_is_left_out_of_date(self) -> None:
        """RF-031-13, UI-09 (T51; H3R-5): quitar un plan o un periodo **sin balance** (ni uno sustituido cuenta) no dice que «el balance ya creado queda obsoleto»; con balance, sí; en los dos casos dice que no se
        deshace con Ctrl+Z."""
        for language, stale, undo in (("es", "queda obsoleto", "Ctrl+Z"), ("en", "out of date", "Ctrl+Z")):
            self.i18n.set_language(language)
            for kind in ("PLAN", "PERIOD"):
                with self.subTest(idioma=language, que=kind):
                    without = self.removal_text(kind, balance=False)
                    self.assertNotIn(stale, without)
                    self.assertIn(undo, without)
                    with_one = self.removal_text(kind, balance=True)
                    self.assertIn(stale, with_one)
                    self.assertIn(undo, with_one)

    # --- H3R-6: las capas del solape ---------------------------------------------------------------

    def test_h3r_6_the_overlap_rejection_shows_the_layers_of_both_dumps_as_the_person_calls_them(self) -> None:
        """RF-031-02, UI-08, UI-09 (T51; H3R-6): dos perímetros de dos capas que se solapan 28 000 m²: el mensaje dice la capa de cada destino sin el comienzo del nombre de su dato y el área con sus miles."""
        grid = self.grid.Grid(500000.0, 4400400.0, 2.0, 2.0, 200, 200)

        def entry(code: str, name: str, layer: str, priority: int, west: float) -> tuple[Any, Any]:
            spec = self.dump_model.DumpSpec(code, name=name, kind="exterior", layer=layer, priority=priority, profile="expl", spill_m=0.0, closing="capacity", metric="exact")
            ring = [(500000.0 + west, 4400000.0), (500000.0 + west + 200.0, 4400000.0), (500000.0 + west + 200.0, 4400200.0), (500000.0 + west, 4400200.0)]
            import numpy as np

            return spec, ((np.array(ring),),)

        with self.assertRaises(self.design_messages.DesignError) as caught:
            self.dump_domain.check_set([entry("DMP-001", "Escombrera A", "gis_fea_h2_d1", 1, 0.0), entry("DMP-002", "Escombrera C", "gis_fea_h2_d3", 2, 60.0)], grid)
        for language, word, area in (("es", "capa", f"28{self.i18n.THIN_SPACE}000 m²"), ("en", "layer", "28,000 m²")):
            self.i18n.set_language(language)
            with self.subTest(idioma=language):
                text = self.des_ops.design_error_text(caught.exception)
                self.assertIn(f"«Escombrera A» ({word} «h2_d1»)", text)
                self.assertIn(f"«Escombrera C» ({word} «h2_d3»)", text)
                self.assertIn(area, text)
                self.assertNotIn("gis_fea", text)
                self.assertNotRegex(text, r"DMP-|dmp_")

    # --- H3R-7: el coste anunciado de los estados --------------------------------------------------

    def seed_balance(self, dumps: int, periods: int) -> None:
        choice = self.panels.BalanceChoice(PLAN, "Plan A", "res_bal_plan_a", "", tuple((f"p{index}", f"Periodo {index}") for index in range(periods)),
                                           tuple(self.panels.PlacedDump(f"DMP-{index:03}", f"Escombrera {index}", index, 1000.0, 500.0) for index in range(1, dumps + 1)))
        self.panels._BALANCES.items = [choice]
        self.addCleanup(setattr, self.panels._BALANCES, "items", [])

    def cost_said(self) -> str:
        shown = draw(self.cls(STAGE), bpy.context, name="Estado", balance=PLAN, period="ALL", dump="ALL", confirm=False)
        return " ".join(shown.texts())

    def test_h3r_7_the_announced_cost_of_the_states_is_close_to_what_was_measured(self) -> None:
        """RF-031-17, UI-24, UI-09 (T51; H3R-7): 6 y 9 estados anuncian «unos 2 s» (medido ≈ 2 s; antes, 6 y 9 s), 190, unos 17 s (la parte fija y 0,08 s por estado, T33) y uno solo, en singular."""
        for dumps, periods, count, seconds in ((3, 2, 6, 2), (3, 3, 9, 2), (10, 19, 190, 17)):
            self.seed_balance(dumps, periods)
            for language, wanted in (("es", f"Calcular {count} estados tarda unos {seconds} s; Esc lo cancela"), ("en", f"Computing {count} states takes about {seconds} s; Esc cancels it")):
                self.i18n.set_language(language)
                with self.subTest(idioma=language, estados=count):
                    self.assertIn(wanted, self.cost_said())
        self.seed_balance(1, 1)
        for language, wanted in (("es", "Calcular 1 estado tarda unos 2 s; Esc lo cancela"), ("en", "Computing 1 state takes about 2 s; Esc cancels it")):
            self.i18n.set_language(language)
            with self.subTest(idioma=language, estados=1):
                self.assertIn(wanted, self.cost_said())


if __name__ == "__main__":
    unittest.main()
