# SPDX-License-Identifier: GPL-3.0-or-later
"""El hallazgo de un destino que pisa el corte de un periodo posterior del plan de la 022, con proyecto (spec 031, T23; HU-031-3; RF-031-24; RF-031-17, RF-031-19; D-4; HT-3; plan 031 §5.4 A13 y H-16;
P-15: lo que monta un proyecto no entra en el «verde»; paso «hito» de ``check.py --completo``).

Sobre el proyecto de los destinos de ``milestone_balance_create`` (dos escombreras exteriores encadenadas, un relleno de hueco, el balance creado) con la excavación de un periodo posterior **escrita
como una rejilla del proyecto** (``res_exc_`` en la 022; aquí, una rejilla de terreno rebajada en un bloque de celdas bajo la primera escombrera):

- el destino que cubre en ``feb`` esas celdas da su aviso con el destino, el periodo, **el periodo que corta**, el **área** (m²: las celdas del bloque por su área), el **volumen** (m³: lo que sube el
  relleno ahí, sumado aparte) y el **lugar**, **como fila de ``des_dsr_`` con la columna «hallazgo»** (HT-3) y en el resumen de la operación; las cifras de los estados no cambian por él;
- **sin excavaciones** (sin plan de la 022 en la versión) no hay hallazgo, y con ellas, lo que pisa no declara ninguna restricción ni cambia la excavación (hash de la rejilla, ninguna entrada
  ``supported_on``);
- las excavaciones son **entradas** de la operación (con su papel de superficie): cambiarlas deja obsoleto el estado.
"""

from __future__ import annotations

import json
import unittest
from typing import Any, ClassVar

import numpy as np

from tests.support import pit_data as pd
from tests.support import res_fixtures
from tests.support.package import import_geoblender
from tests.unit.design.milestone_dump_stage import StageCase
from tests.unit.design.milestone_dump_steps import FLAT, GRID
from tests.unit.reserves.milestone_balance_create import FIRST

dump_stage_store = import_geoblender("design.dump_stage_store")
gis = import_geoblender("gis")

EXCAVATION = "excavacion_posterior"
E_M = 0.02
"""El espesor mínimo de la 012 (``res.verify.min_thickness_m``)."""
CUT_DEPTH_M = 5.0
CUT_HALF = 3
"""El bloque que corta la excavación posterior: ``2·CUT_HALF`` celdas de lado, centrado en la celda donde más sube la primera escombrera en ``feb``."""


def collecting(found: dict[tuple[str, str], tuple[Any, np.ndarray]]) -> Any:
    def sink(dump: str, period: str, window: Any, surface: np.ndarray) -> Any:
        found[(dump, period)] = (window, np.array(surface, copy=True))
        return None
        yield

    return sink


class FindingProjectTest(StageCase):
    """RF-031-24: el aviso de un destino que pisa lo que corta la excavación de un periodo posterior, con proyecto. **En orden** (``test_a`` en adelante)."""

    block: ClassVar[tuple[slice, slice]]
    states: ClassVar[dict[tuple[str, str], tuple[Any, np.ndarray]]]
    excavation: ClassVar[np.ndarray]
    outcome: ClassVar[Any]
    prepared: ClassVar[Any]
    ground: ClassVar[np.ndarray]
    excavation_hash: ClassVar[str]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        first = cls.helper.prepared_stage(cls.helper.asked(dumps=(FIRST,), periods=("feb", "ene")))
        cls.states = {}
        dump_stage_store.compute_stage(first.job, sink=collecting(cls.states))  # sin escribir: solo para saber dónde sube el relleno y poner el corte ahí
        window, surface = cls.states[(FIRST, "feb")]
        cls.ground = np.array(first.job.dumps[0].support, copy=True)
        rise = surface - cls.ground[window]
        row, col = np.unravel_index(int(np.argmax(rise)), rise.shape)
        r0, c0 = window[0].start + int(row), window[1].start + int(col)
        cls.block = (slice(r0 - CUT_HALF, r0 + CUT_HALF), slice(c0 - CUT_HALF, c0 + CUT_HALF))
        cls.excavation = np.array(cls.ground, copy=True)
        cls.excavation[cls.block] -= CUT_DEPTH_M
        cls.clock.advance(minutes=1)
        res_fixtures.write_grids(cls.project, [(EXCAVATION, gis.Raster(GRID, cls.excavation, pd.CRS, pd.VERTICAL))], message="Una excavación posterior que corta bajo la primera escombrera")
        cls.excavation_hash = str(cls.helper.query("SELECT content_sha256 FROM gb_dataset WHERE name = ? AND status = 'current'", pd.dataset_of(EXCAVATION))[0][0])
        cls.clock.advance(minutes=1)
        asked = cls.helper.asked(name="Estado con la excavación de ene", dumps=(FIRST,), periods=("feb", "ene"), excavations=(("ene", pd.dataset_of(EXCAVATION)),))
        cls.prepared, cls.outcome, _stored = cls.helper.make_stage(asked)

    def test_a_the_dump_that_covers_what_the_next_period_cuts_gives_its_area_its_volume_and_its_place(self) -> None:
        """RF-031-24: el estado de ``feb`` de la primera escombrera cubre el bloque que corta la excavación de ``ene``: **un** aviso con el destino, el periodo, el periodo que corta, el área (las celdas
        del bloque por su área), el volumen (lo que sube el relleno ahí, sumado aparte) y el lugar (dentro del bloque); ``ene`` no tiene periodo posterior con excavación."""
        found = [item for item in self.outcome.findings]
        self.assertEqual([(item.code, item.dump, item.period, item.values["later"]) for item in found], [("des.dump_stage_over_cut", FIRST, "feb", "ene")])
        window, surface = self.states[(FIRST, "feb")]
        rise = (surface - self.ground[window])
        local = (slice(self.block[0].start - window[0].start, self.block[0].stop - window[0].start), slice(self.block[1].start - window[1].start, self.block[1].stop - window[1].start))
        covered = rise[local] > E_M
        cell = self.prepared.job.grid.cell_area
        item = found[0]
        self.assertAlmostEqual(item.area_m2, float(np.count_nonzero(covered)) * cell, places=6)
        self.assertAlmostEqual(item.volume_m3, float(rise[local][covered].sum()) * cell, delta=1e-6 * item.volume_m3)
        grid = self.prepared.job.grid
        x, y = item.place
        self.assertTrue(grid.west + self.block[1].start * grid.dx <= x <= grid.west + self.block[1].stop * grid.dx)
        self.assertTrue(grid.north - self.block[0].stop * grid.dy <= y <= grid.north - self.block[0].start * grid.dy)
        for language in ("es", "en"):
            self.assertNotIn("{", item.text(language))

    def test_b_it_is_a_row_of_the_table_with_the_finding_column_and_in_the_summary_and_the_figures_do_not_change(self) -> None:
        """HT-3, RF-031-24: el hallazgo es **una fila de ``des_dsr_``** con la columna ``finding`` (su código), el periodo que corta, el área y el volumen que pisa y su lugar, y el resumen de la operación lo
        dice; los estados (una fila por periodo) y sus cifras son los mismos con o sin excavaciones."""
        uid = self.helper.current_stage()
        rows = self.helper.stage_rows(uid)
        findings = [row for row in rows if row["finding"]]
        self.assertEqual([(row["dump"], row["period"], row["finding"], row["later"]) for row in findings], [(FIRST, "feb", "des.dump_stage_over_cut", "ene")])
        self.assertAlmostEqual(findings[0]["area_m2"], self.outcome.findings[0].area_m2)
        self.assertIsNotNone(findings[0]["x"])
        self.assertEqual(json.loads(findings[0]["detail"])["later"], "ene")
        self.assertEqual([(row["dump"], row["period"]) for row in rows if not row["finding"]], [(FIRST, "feb"), (FIRST, "ene")])
        message = str(self.query("SELECT message FROM gb_operation WHERE uid = ?", uid)[0][0])
        self.assertIn("avisos de destinos que pisan una excavación posterior", message)
        plain = dump_stage_store.compute_stage(self.helper.prepared_stage(self.helper.asked(dumps=(FIRST,), periods=("feb", "ene"), name="Estado sin la excavación")).job)
        self.assertEqual([(item.key, dict(item.scope), item.value) for item in plain.figures], [(item.key, dict(item.scope), item.value) for item in self.outcome.figures])

    def test_c_the_excavation_is_an_input_and_nothing_is_declared_or_changed(self) -> None:
        """RF-031-24, D-4: la excavación es **una entrada** de la operación (con su papel de superficie), no se declara ninguna restricción ni se anota ningún «se apoya en» y la rejilla de la excavación
        no cambia (hash)."""
        uid = self.helper.current_stage()
        self.assertIn((pd.dataset_of(EXCAVATION), "surface"), self.inputs(uid))
        self.assertFalse(self.query("SELECT 1 FROM gb_operation_io WHERE operation_uid = ? AND role IN ('supported_on', 'support_footprint')", uid))
        self.assertFalse(self.query("SELECT 1 FROM gb_operation WHERE op_type = 'des.declare_constraints'"))
        self.assertEqual(self.query("SELECT content_sha256 FROM gb_dataset WHERE name = ? AND status = 'current'", pd.dataset_of(EXCAVATION)), [(self.excavation_hash,)])

    def test_d_changing_the_excavation_leaves_the_state_stale_and_recomputing_gives_the_new_finding(self) -> None:
        """RF-031-13, RF-008-26: otra excavación (un bloque más hondo no cambia lo que pisa; uno que ya no corta, sí) deja obsoleto el estado; recalcular **lee la excavación de hoy**: con la rejilla sin corte
        el hallazgo desaparece."""
        uid = self.helper.current_stage()
        self.clock.advance(minutes=1)
        res_fixtures.write_grids(self.project, [(EXCAVATION, gis.Raster(GRID, self.ground, pd.CRS, pd.VERTICAL))], message="La excavación ya no corta bajo la escombrera")
        self.assertTrue(self.stale_causes(uid))
        self.assertEqual(self.recompute_plan(), [("des.dump_stage",)])
        self.clock.advance(minutes=1)
        (made,) = self.recompute_all()
        self.assertEqual(self.supersedes(made), [(uid, "done")])
        self.assertEqual([row for row in self.helper.stage_rows(made) if row["finding"]], [])
        self.assertEqual(self.recompute_plan(), [])


class NoPlanTest(StageCase):
    """RF-031-24: sin plan de la 022 en la versión (sin excavaciones) no hay nada que comprobar."""

    def test_a_without_excavations_there_is_no_finding_at_all(self) -> None:
        """RF-031-24: el estado de todos los destinos y periodos, sin excavaciones, no da ningún hallazgo ni fila de hallazgo, y su resumen no habla de ellos."""
        _prepared, outcome, _stored = self.make_stage()
        self.assertEqual(outcome.findings, ())
        uid = self.current_stage()
        self.assertEqual([row for row in self.stage_rows(uid) if row["finding"]], [])
        self.assertNotIn("pisan una excavación", str(self.query("SELECT message FROM gb_operation WHERE uid = ?", uid)[0][0]))


if __name__ == "__main__":
    unittest.main()
