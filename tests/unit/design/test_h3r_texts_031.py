# SPDX-License-Identifier: GPL-3.0-or-later
"""Los textos del H3 repetido que escribe ``design``, sin proyecto (spec 031, T51; hallazgos H3R-4 y H3R-6 de ``verificacion.md`` §10.3; RF-031-02, RF-031-17, RF-031-18, RF-031-24; UI-08, UI-09).

- **H3R-4:** el estado de los destinos nombraba el periodo **por su código** («… no tiene nada colocado hasta el periodo «feb» …»). El trabajo del estado lleva ahora el nombre que la persona dio a cada periodo
  (``StageJob.period_names``) y con él salen la nota, el avance y el rechazo; lo **guardado** de un hallazgo (el periodo y el posterior de ``des_dsr_``) sigue siendo el código y su texto se escribe con el nombre al
  leerlo. Los nombres se leen de las tablas del plan del balance por los ajustes de la operación del balance (un contrato entre los dos paquetes: ``design`` no importa ``reserves``).
- **H3R-6:** el rechazo de dos perímetros que se solapan nombraba **solo la capa del destino que ya existía** y pedía corregirla; ahora nombra las capas de los dos destinos y, si son la misma, una sola vez.

Ningún cálculo ni cifra cambia. Lo de ``bl`` está en ``tests/blender/test_h3r_texts_031.py``.
"""

from __future__ import annotations

import json
import sqlite3
import unittest
from typing import Any

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design import test_dump_domain as td
from tests.unit.design import test_dump_layer as tl
from tests.unit.design import test_dump_stage as ts

domain = import_geoblender("design.dump_domain")
model = import_geoblender("design.dump_model")
messages = import_geoblender("design.messages")
dump_card = import_geoblender("design.dump_card")
dump_layer = import_geoblender("design.dump_layer")
stage_mod = import_geoblender("design.dump_stage_store")
balance_plan_store = import_geoblender("reserves.balance_plan_store")

NAMES = {"p1": "Enero", "p2": "Febrero", "p3": "Marzo"}
CODE_RE = r"«p[123]»"


class PeriodNamesOfTheStageTest(unittest.TestCase):
    """RF-031-17, RF-031-24, UI-08 (H3R-4): lo que el estado de los destinos dice de un periodo lleva su nombre."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = ts.exterior_job()

    def stage_job(self, volumes: dict[str, float]) -> Any:
        return model.StageJob((self.job,), ts.rows_of("DMP-001", volumes), tuple(volumes), period_names=NAMES)

    def test_the_note_of_nothing_placed_and_the_progress_name_the_periods(self) -> None:
        """RF-031-17, UI-08, UI-09 (T51; H3R-4): la nota de un destino sin nada colocado y cada paso del avance dicen «Enero» y «Febrero», no «p1» ni «p2»; las filas siguen con el código."""
        job = self.stage_job({"p1": 0.0, "p2": 50_000.0})
        said: list[str] = []
        work = stage_mod.stage_steps(job, sink=ts.collecting({}))
        for step in work:
            said.append(step.message)
            outcome = step.result
        (note,) = outcome.notices
        for language in ("es", "en"):
            self.assertIn("«Enero»", note.text(language))
            self.assertNotRegex(note.text(language), CODE_RE)
        text = " ".join(said)
        self.assertIn("«Febrero»", text)
        self.assertNotRegex(text, CODE_RE)
        self.assertEqual([row.period for row in outcome.rows], ["p1", "p2"], "lo guardado sigue siendo el código")

    def test_a_volume_over_the_capacity_is_refused_by_the_name_of_the_period(self) -> None:
        """RF-031-17, UI-08, UI-09 (T51; H3R-4): el rechazo de un volumen que pasa de la capacidad nombra el periodo."""
        capacity = ts.store_mod.compute(self.job).capacity_m3
        with self.assertRaises(messages.DesignError) as caught:
            stage_mod.compute_stage(self.stage_job({"p2": capacity * 1.01}))
        for language in ("es", "en"):
            self.assertIn("«Febrero»", caught.exception.text_in(language))
            self.assertNotRegex(caught.exception.text_in(language), CODE_RE)

    def test_without_names_the_job_says_the_code(self) -> None:
        """RF-031-17 (T51; H3R-4): sin nombres (una reproducción de lo congelado) se dice el código, como hasta ahora."""
        job = model.StageJob((self.job,), ts.rows_of("DMP-001", {"p1": 0.0}), ("p1",))
        self.assertIn("«p1»", stage_mod.compute_stage(job).notices[0].text("es"))

    def test_the_text_of_a_stored_cut_names_both_periods_and_the_layer_keeps_their_codes_in_its_columns(self) -> None:
        """RF-031-24, RF-031-20, UI-08 (T51; H3R-4): el texto del hallazgo que pisa un corte posterior (el resumen y la capa de QGIS) dice los nombres de los dos periodos; las columnas ``period`` y ``later``
        guardan los códigos."""
        _states, cuts, _lost = dump_layer.stage_rows(tl.STAGES, periods=NAMES)
        (cut,) = cuts
        self.assertEqual((cut.period, cut.later), ("p1", "p2"))
        self.assertIn("«Enero»", cut.text)
        self.assertIn("«Febrero»", cut.text)
        self.assertNotRegex(cut.text, CODE_RE)
        fact = dump_card.FindingFact("des.dump_stage_over_cut", "p1", None, None, 576.0, 1152.0, (725030.0, 4400040.0),
                                     {"dump": "Escombrera norte", "period": "p1", "later": "p2", "value": 576.0, "volume": 1152.0, "place": "x"})
        for language in ("es", "en"):
            text = fact.text(language, periods=NAMES)
            self.assertIn("«Enero»", text)
            self.assertIn("«Febrero»", text)
        self.assertIn("«p1»", fact.text("es"), "sin nombres, el código")


class PeriodNamesReaderTest(unittest.TestCase):
    """RF-031-17, UI-08 (H3R-4): los nombres de los periodos se leen de las tablas del plan del balance, por los ajustes de la operación del balance (el contrato con ``reserves``)."""

    def setUp(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE gb_operation (uid TEXT, settings TEXT)")
        self.conn.execute("INSERT INTO gb_operation VALUES ('op', ?)", (json.dumps({"code": "plan_a", "name": "Plan A"}),))

    def plan_table(self) -> None:
        self.conn.execute(balance_plan_store._DDL[balance_plan_store.PERIOD_TABLE])  # noqa: SLF001 - el esquema que escribe ``reserves``: si cambia, el lector lo ve aquí
        rows = (("plan_a", 1, "ene", "Enero"), ("plan_a", 2, "feb", "  "), ("otro", 1, "ene", "Año 1"))
        self.conn.executemany(f"INSERT INTO {balance_plan_store.PERIOD_TABLE} (plan, position, code, name, source, kind) VALUES (?, ?, ?, ?, '', 'units')", rows)

    def test_it_gives_the_names_of_the_periods_of_that_plan(self) -> None:
        """RF-031-17, UI-08 (T51; H3R-4): los del plan de la operación; un periodo sin nombre no entra (se dirá su código)."""
        self.plan_table()
        self.assertEqual(stage_mod.balance_period_names(self.conn, "op"), {"ene": "Enero"})

    def test_without_a_table_or_an_operation_it_gives_none(self) -> None:
        """RF-031-17 (T51; H3R-4): sin las tablas del plan, sin la operación o sin sus ajustes, ninguno: nada falla por un nombre."""
        self.assertEqual(stage_mod.balance_period_names(self.conn, "op"), {})
        self.assertEqual(stage_mod.balance_period_names(self.conn, "otra"), {})
        self.assertEqual(stage_mod.balance_period_names(self.conn, None), {})


class OverlapLayersTest(unittest.TestCase):
    """RF-031-02, UI-09 (H3R-6): el rechazo del solape nombra las capas de los dos destinos."""

    def rejected(self, second_layer: str) -> Any:
        first, second = dd.Rect(20.0, 20.0, 100.0, 100.0), dd.Rect(80.0, 20.0, 160.0, 100.0)
        entries = [(td.make_spec("DMP-001", name="Norte", priority=1, layer="perimetros_norte"), td.parts_of(first)),
                   (td.make_spec("DMP-002", name="Sur", priority=2, layer=second_layer), td.parts_of(second))]
        with self.assertRaises(messages.DesignError) as caught:
            domain.check_set(entries, td.make_grid())
        return caught.exception

    def test_two_different_layers_are_both_named_with_their_dump(self) -> None:
        """RF-031-02, UI-09 (T51; H3R-6): la capa del destino que ya existía y la elegida para el nuevo, cada una junto a su destino, con el mismo área de siempre."""
        error = self.rejected("perimetros_sur")
        self.assertAlmostEqual(error.value, 1600.0, places=3)
        for language, layer in (("es", "capa"), ("en", "layer")):
            text = error.text_in(language)
            with self.subTest(idioma=language):
                self.assertIn(f"«Norte» ({layer} «perimetros_norte»)", text)
                self.assertIn(f"«Sur» ({layer} «perimetros_sur»)", text)
                self.assertIn("QGIS", text)
                self.assertNotIn("{", text)

    def test_the_same_layer_is_named_once(self) -> None:
        """RF-031-02, UI-09 (T51; H3R-6): si los dos destinos salen de la misma capa, se nombra una sola vez y el rechazo es el de siempre."""
        error = self.rejected("perimetros_norte")
        self.assertEqual(error.code, "des.dump_overlap")
        for language in ("es", "en"):
            self.assertEqual(error.text_in(language).count("«perimetros_norte»"), 1)


if __name__ == "__main__":
    unittest.main()
