# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura del MDT de un avance con el proyecto (spec 028, T24; HU-028-3; RF-028-16, RF-028-17; plan 028 §5.4 A9; D-16), como prueba
de **hito** (``check.py --completo``; preparar el proyecto tarda más de 1 s): el «verde» tiene el recorte en ``test_advance_breaklines.py``.

Sobre el proyecto del hito H1 de los perfiles (``tests.support.profile_h1_project``: la corta de la 018 en V01 y dos avances de la 022, A1 y A2, cuyo
frente sale de la superficie de la corta):

- **La herencia** (:class:`AdvanceBreaklinesTest`): el MDT de cada avance sabe de qué superficie sale su frente (la entrada ``final_f1`` de la
  operación que lo escribió) y su área avanzada (la fila del frente y el periodo de ``res_pad_``); sus roturas son **las de la corta** —las
  que guarda ``des.breaklines`` de su superficie— **recortadas con esa área**: con su tipo, su cota (bit a bit), su altura y su banco, cada
  vértice de la corta que está dentro, bit a bit, y ninguno fuera.
- **Sin herencia trazable** (RF-028-17): un segundo plan cuyo frente sale de una superficie llana sin escalonado propio (aunque en V01 hay una
  corta, que no es suya) se rechaza con su motivo, sin escribir nada; lo que no es el MDT de un avance es un error del programa.
"""

from __future__ import annotations

import tempfile
import unittest
from typing import Any, ClassVar

import numpy as np

from tests.support import pit_data as pd
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.profile_h1_project import BY, PARTITION, PRODUCTION_T, REASON, START_LINE, TERRAIN, H1ProjectCase
from tests.support.provenance_contract import registered
from tests.unit.design.test_breaklines_filters import register_filter_params
from tests.unit.reserves.test_advance_breaklines import inside_or_on, near

advance_breaklines = import_geoblender("reserves.advance_breaklines")
advance_layer = import_geoblender("reserves.advance_layer")
advance_run = import_geoblender("reserves.advance_run")
advance_store = import_geoblender("reserves.advance_store")
breaklines = import_geoblender("design.breaklines")
design_provenance = import_geoblender("design.provenance")
gis = import_geoblender("gis")
messages = import_geoblender("reserves.messages")
model = import_geoblender("reserves.plan_model")
plan_store = import_geoblender("reserves.plan_store")
tonnage_op = import_geoblender("reserves.advance_tonnage_op")

FLAT_PLAN = "h1b"
FLAT_FINAL = "h1_llano_bajo"
FLAT_Z_M = pd.TOP_Z_M - 8.0
"""Una superficie final llana 8 m por debajo del terreno, sin escalonado registrado (inventada)."""


class AdvanceBreaklinesTest(H1ProjectCase):
    """D-16, A9: las roturas del MDT de un avance, heredadas de la corta y recortadas con su área avanzada."""

    pit_lines: ClassVar[tuple[Any, ...]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        register_filter_params(cls)
        cls.enterClassContext(registered(*design_provenance.breakline_operation_defs({design_provenance.BREAKLINES: breaklines.recompute_breaklines})))
        cls.clock.advance(minutes=1)
        breaklines.save_breaklines(cls.project, cls.pit_surface, version=cls.v1.uid, name="Rotura de la corta")
        cls.pit_lines = breaklines.read_breaklines(cls.project, "Rotura de la corta", version_uid=cls.v1.uid)
        cls.clock.advance(minutes=1)
        cls.create_flat_plan()

    @classmethod
    def create_flat_plan(cls) -> None:
        """Un segundo plan con un periodo cuyo frente sale de una superficie llana (sin corta suya, sin rejilla de bermas, sin cantera)."""
        fx.write_grids(cls.project, [(FLAT_FINAL, gis.Raster(cls.grid, np.full(cls.grid.shape, FLAT_Z_M), pd.CRS, pd.VERTICAL))], message="Final llana")
        cls.clock.advance(minutes=1)
        period = model.Period("a1", "A1", "years", years=1.0)
        front = model.Front("f1", "F1", ("Corta",), "azimuth", 90.0, None, pd.EXPL.code, f"gis_dtm_{FLAT_FINAL}", START_LINE, {"a1": 100.0})
        plan = model.Plan(FLAT_PLAN, "Avance a la llana", start_date="2027-01-01", production_t=PRODUCTION_T, turn_radius_m=7.5, periods=(period,), fronts=(front,))
        plan_store.edit_plan(cls.project, plan, plan_store.Declaration(source="Valores sintéticos de prueba", decided_by=BY, reason=REASON, source_kind="document",
                                                                      kind="HIPÓTESIS", version=cls.v1.code))
        cls.clock.advance(minutes=1)
        prepared = advance_store.prepare_advances(cls.project, advance_store.AdvanceRequest(plan=FLAT_PLAN, partition=PARTITION, start=TERRAIN), version=cls.v1.code)
        with tempfile.TemporaryDirectory(prefix="gb-h1b-") as scratch:
            calculation = advance_run.advance_calculate(prepared, directory=scratch)
            cls.clock.advance(minutes=1)
            for _step in tonnage_op.create_with_tonnage_steps(cls.project, calculation, decided_by=BY):
                pass
        cls.clock.advance(minutes=1)

    def contour_rings(self, period: str) -> list[np.ndarray]:
        with self.project.read() as conn:
            rows = advance_layer.read_contour_layer(conn, "res_pad_h1_v01")
        return [ring for row in rows if (row.front, row.period) == ("f1", period) for ring in row.lines]

    def operation_count(self) -> int:
        with self.project.read() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM gb_operation").fetchone()[0])

    def test_a_the_trace_says_where_the_front_comes_from(self) -> None:
        """D-16, RF-028-16: el MDT de A1 sale del frente F1, cuya superficie de partida es la de la corta (``final_f1`` de su operación), con
        el área avanzada de la fila de F1 y A1 de ``res_pad_h1``."""
        trace = advance_breaklines.advance_trace(self.project, self.v1, self.advance_surfaces[0])
        self.assertEqual((trace.mdt, trace.plan, trace.period, trace.contours), ("res_mdt_h1_a1", "h1", "a1", "res_pad_h1"))
        self.assertEqual(trace.cell_m, self.grid.dx)  # T37: el lado de las celdas del MDT (la tolerancia del recorte, su mitad)
        (front,) = trace.fronts
        self.assertEqual((front.front, front.surface), ("f1", self.pit_surface))
        self.assertEqual([ring.tobytes() for ring in front.rings], [ring.tobytes() for ring in self.contour_rings("a1")])

    def test_b_the_lines_are_those_of_the_pit_inside_the_advanced_area(self) -> None:
        """D-16, RF-028-16: las roturas de A1 y de A2 son las de la corta (las de ``des.breaklines`` de su superficie, con los filtros de D-5)
        recortadas con su área: cada una con el tipo, la cota (bit a bit, todos sus vértices), la altura y el banco de una de la corta, cada
        vértice de la corta que está dentro del área, bit a bit, y ningún vértice fuera (T37: a más de media celda de su borde); A2 (más área)
        tiene más longitud que A1. T37, RF-028-19: **sin astillas** (en la T24, A1 dio 65 trozos de 10 roturas y A2, 67): uno por rotura que
        entra en el área, ninguno por debajo de la longitud mínima de la versión ni con menos de dos vértices."""
        lengths = []
        for mdt, period in zip(self.advance_surfaces, ("a1", "a2"), strict=True):
            with self.subTest(avance=period):
                rings = self.contour_rings(period)
                found = advance_breaklines.advance_breaklines(self.project, self.v1, mdt)
                self.assertTrue(found.lines)
                fields = {(line.kind, line.level_m, line.bench_height_m, line.bench) for line in self.pit_lines}
                kept = np.concatenate([line.xyz for line in found.lines])
                self.assertTrue(bool(np.all(near(kept, rings, self.grid.dx / 2.0))))
                entering = [line for line in self.pit_lines if bool(np.any(inside_or_on(line.xyz, rings)))]
                self.assertEqual(len(found.lines), len(entering))
                least = breaklines.filters_in(self.project, self.v1).min_length_m
                self.assertTrue(all(line.length_m >= least and len(line.xyz) >= 2 for line in found.lines))
                for line in found.lines:
                    self.assertIn((line.kind, line.level_m, line.bench_height_m, line.bench), fields)
                    if line.level_m is not None:
                        self.assertTrue(bool(np.all(line.xyz[:, 2] == line.level_m)))
                rows = {row.tobytes() for row in kept}
                inside = [row for line in self.pit_lines for row in line.xyz[inside_or_on(line.xyz, rings)]]
                self.assertTrue(inside)
                self.assertTrue(all(row.tobytes() in rows for row in inside))
                self.assertLess(sum(line.length_m for line in found.lines), sum(line.length_m for line in self.pit_lines))
                lengths.append(sum(line.length_m for line in found.lines))
        self.assertLess(lengths[0], lengths[1])

    def test_c_without_a_traceable_inheritance_it_is_rejected(self) -> None:
        """RF-028-17, D-16: el MDT del plan cuyo frente sale de la superficie llana (sin corta suya, sin rejilla de bermas ni cantera; la corta de
        V01 no es suya) se rechaza con ``res.advance_breaklines_no_benching``, que nombra el MDT y la superficie de la que sale, sin escribir
        nada; ``des.breaklines`` de esa superficie, en cambio, sumaría la corta de la versión."""
        before = self.operation_count()
        with self.assertRaises(messages.ResError) as caught:
            advance_breaklines.advance_breaklines(self.project, self.v1, f"res_mdt_{FLAT_PLAN}_a1")
        self.assertEqual(caught.exception.code, "res.advance_breaklines_no_benching")
        self.assertIn(f"res_mdt_{FLAT_PLAN}_a1", caught.exception.text)
        self.assertIn(f"gis_dtm_{FLAT_FINAL}", caught.exception.text)
        self.assertIn(self.pit_surface, caught.exception.text)
        self.assertEqual(self.operation_count(), before)
        self.assertIsNone(breaklines.own_benching_settings(self.project, self.v1, f"gis_dtm_{FLAT_FINAL}"))
        self.assertEqual(breaklines.own_benching_settings(self.project, self.v1, self.pit_surface)["sources"], ["pit"])

    def test_d_what_is_not_the_mdt_of_an_advance_is_a_program_error(self) -> None:
        """La superficie de la corta, el terreno o un nombre que no está no son el MDT de un avance: ``ValueError``."""
        for name in (self.pit_surface, TERRAIN, "res_mdt_h1_a9"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                advance_breaklines.advance_trace(self.project, self.v1, name)


if __name__ == "__main__":
    unittest.main()
