# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura de una corta calculada de verdad (spec 028, T16; HU-028-3; RF-028-16; plan 028 §5.2 y §5.4 A5), como prueba de
**hito** (``check.py --completo``; tarda más de 1 s): el «verde» tiene las suyas, con filas sintéticas, en ``test_breaklines_pit.py``.

- **El motor de la 018** (:class:`EngineSpiralTest`): la corta circular con su rampa en espiral de ``test_pit_bench_ramp`` con el fondo a
  **287,4 m** y el terreno a 327,4 m (inventados: ninguna berma en un múltiplo de 5). Cada pie y cada cresta salen a la cota de su banco
  bit a bit, con su altura (8 m); la rampa da sus dos bordes, de cota variable, a su semiancho del eje, con la pared (``ramp_toe``) **fuera**
  de la corta y el lado de la corta (``ramp_crest``) dentro en todas sus estaciones, y la pendiente de la rampa (≈ 8 %).
- **La operación** (:class:`BreaklinesOperationTest`, sobre el proyecto de las cortas de ``milestone_pit_layer``): ``des.breaklines`` de la
  superficie de la corta escribe ``des_dbk_<superficie>_v01`` (líneas con Z) con la superficie, las polilíneas y las rampas de la corta como
  entradas, y sus filas son las de ``from_pit`` sobre la capa ``des_pit_v01`` **bit a bit**, con los filtros de D-5 (T20); repetirla da
  los mismos bytes.
- **Los filtros en la procedencia** (T20; RF-028-19): la operación lee los seis umbrales ``des.breaklines.*`` (HIPÓTESIS, «sin
  confirmar»); cambiar uno en la versión la deja obsoleta y recalcularla usa el valor nuevo.
"""

from __future__ import annotations

import dataclasses
import json
import unittest
from typing import Any, ClassVar

import numpy as np

from tests.support import pit_data as pd
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design import test_pit_bench_ramp as ramp_cases
from tests.unit.design import test_pit_bench_up as up
from tests.unit.design.milestone_pit_create import BY, NAME
from tests.unit.design.milestone_pit_layer import PIT_TABLE, LayerCase
from tests.unit.design.milestone_pit_prepare_checks import CODE, request
from tests.unit.design.test_breaklines_filters import register_filter_params

breaklines = import_geoblender("design.breaklines")
core_params = import_geoblender("core.params")
recompute_mod = import_geoblender("core.provenance.recompute")
stale = import_geoblender("core.provenance.stale")
pit_bench = import_geoblender("design.pit_bench")
pit_layer = import_geoblender("design.pit_layer")
provenance = import_geoblender("design.provenance")

FLOOR_M = 287.4
"""El fondo de la corta del motor (inventado; ninguna berma de 8 m sobre él cae en un múltiplo de 5)."""
TOP_M = FLOOR_M + 40.0


def engine_rows(found: Any) -> tuple[list[Any], list[Any]]:
    """Las filas de la capa (como ``pit_layer.pit_layer_rows``) y el ancho de las rampas de lo que da el motor de la 018."""
    rows = []
    for ordinal, line in enumerate(found.polylines, start=1):
        rows.append(pit_layer.PitLayerRow(CODE, "Corta", "current", line.bench, str(line.kind), line.vertices, ordinal=ordinal, z_m=line.z_m,
                                          length_m=line.length_m, closed=bool(line.closed)))
    sides = []
    for checked in found.ramps:
        path = checked.path
        rows.append(pit_layer.PitLayerRow(CODE, "Corta", "current", path.bench, "ramp", path.axis, ordinal=len(rows) + 1, ramp=path.code,
                                          length_m=1.0))
        sides.append(breaklines.RampSides(CODE, path.code, path.bench, path.half_width_m, path.half_width_m))
    return rows, sides


class EngineSpiralTest(unittest.TestCase):
    """RF-028-16, A5, CE-028-04 (con el motor): la corta en espiral de la 018 con el fondo a 287,4 m."""

    found: ClassVar[Any]
    lines: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        job = ramp_cases.spiral_job(sources=(up.fondo(level=FLOOR_M),))
        cls.found = pit_bench.ascend(dataclasses.replace(job, start=pd.flat_terrain(pd.GRID, TOP_M), profile=up.profile(anchor_m=FLOOR_M)))
        rows, sides = engine_rows(cls.found)
        cls.lines = breaklines.from_pit(rows, sides)

    def test_crests_and_toes_at_the_level_of_their_bench(self) -> None:
        """CE-028-04 y A5: cada pie a 287,4 + 8·k y cada cresta 8 m más arriba, en todos sus vértices bit a bit, con la altura del banco."""
        fixed = [line for line in self.lines.lines if line.kind in ("toe", "crest")]
        self.assertEqual(len(fixed), len(self.found.polylines))
        for line in fixed:
            wanted = FLOOR_M + 8.0 * (line.bench + (1 if line.kind == "crest" else 0))
            with self.subTest(kind=line.kind, bench=line.bench):
                self.assertAlmostEqual(line.level_m, wanted, delta=1e-9)
                self.assertTrue(bool(np.all(line.xyz[:, 2] == line.level_m)))
                self.assertAlmostEqual(line.bench_height_m, 8.0, delta=1e-9)
                remainder = np.abs(line.level_m - 5.0 * round(line.level_m / 5.0))
                self.assertGreater(remainder, 1e-3)

    def test_the_spiral_ramp_has_its_wall_outside_and_its_grade(self) -> None:
        """RF-028-16, A5: el borde de la pared (``ramp_toe``) está más lejos del centro de la corta que el del lado de la corta
        (``ramp_crest``) en todas las estaciones, a un ancho de distancia; los dos, de cota variable con la Z del eje y la pendiente de la
        rampa (la del eje es el 8 % de su definición: el borde de fuera, más largo en la espiral, sale con menos y el de dentro con más)."""
        (toe,) = [line for line in self.lines.lines if line.kind == "ramp_toe"]
        (crest,) = [line for line in self.lines.lines if line.kind == "ramp_crest"]
        center = pd.absolute([pd.CENTER])[0, :2]
        axis = self.found.ramps[0].path.axis
        for line in (toe, crest):
            self.assertIsNone(line.level_m)
            self.assertEqual(sorted(set(line.xyz[:, 2].tolist())), sorted(set(axis[:, 2].tolist())))
            self.assertGreater(line.gradient_pct, 6.0)
            self.assertLess(line.gradient_pct, 10.0)
        self.assertLess(toe.gradient_pct, 8.0)  # el borde de fuera es más largo en la espiral: menos pendiente que el eje
        self.assertGreater(crest.gradient_pct, 8.0)  # y el de dentro, más corto: más
        if len(toe.xyz) == len(crest.xyz):
            far = np.hypot(*(toe.xyz[:, :2] - center).T) - np.hypot(*(crest.xyz[:, :2] - center).T)
            self.assertGreater(float(far.min()), 0.0)
        else:
            self.assertGreater(float(np.median(np.hypot(*(toe.xyz[:, :2] - center).T))), float(np.median(np.hypot(*(crest.xyz[:, :2] - center).T))))
        self.assertEqual(dict(self.lines.discarded), {})


class BreaklinesOperationTest(LayerCase):
    """RF-028-16, RF-008-56: ``des.breaklines`` de la superficie de una corta calculada, con el proyecto. **En orden**."""

    first: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        register_filter_params(cls)
        cls.enterClassContext(registered(*provenance.breakline_operation_defs({provenance.BREAKLINES: breaklines.recompute_breaklines})))
        cls.clock.advance(minutes=1)
        cls.uid(cls, cls.calculate(cls, request()).create(decided_by=BY))
        cls.after_chain()
        cls.clock.advance(minutes=1)
        cls.surface = provenance.dataset_name(provenance.ENTITY_SURFACE_GRID, NAME)
        cls.first = breaklines.save_breaklines(cls.project, cls.surface, version=cls.v1.uid, name="Rotura corta")

    def operations(self) -> list[tuple[str, str, Any]]:
        return self.query("SELECT uid, status, superseded_by FROM gb_operation WHERE op_type = ? ORDER BY fid", provenance.BREAKLINES)

    def test_a_the_layer_has_the_lines_of_the_pit_layer_bit_for_bit(self) -> None:
        """RF-028-16, A5, RF-028-19: la tabla ``des_dbk_rotura_corta_v01`` tiene las roturas de ``from_pit`` sobre las filas de
        ``des_pit_v01`` (con el ancho de las rampas de la corta), filtradas con los umbrales de D-5, bit a bit: un pie y una cresta por
        polilínea (ninguna más corta que 6 m), a la cota de su banco."""
        (record,) = self.first
        self.assertEqual((record.name, record.locator), ("des_dbk_rotura_corta", "des_dbk_rotura_corta_v01"))
        with self.project.read() as conn:
            rows = pit_layer.read_pit_layer(conn, PIT_TABLE)
            stored = breaklines.read_breaklines_table(conn, record.locator)
        wanted = breaklines.filter_breaklines(breaklines.from_pit(rows), breaklines.SOURCE_PIT, breaklines.BreaklineFilters())
        self.assertEqual(len(stored), len(rows))
        self.assertEqual([(line.kind, line.level_m, line.bench_height_m, line.bench, line.xyz.tobytes()) for line in stored],
                         [(line.kind, line.level_m, line.bench_height_m, line.bench, line.xyz.tobytes()) for line in wanted.lines])
        for line, row in zip(stored, rows, strict=True):
            self.assertEqual(line.level_m, row.z_m)
        self.assertEqual(breaklines.read_breaklines(self.project, "Rotura corta", version_uid=self.v1.uid)[0].xyz.tobytes(), stored[0].xyz.tobytes())

    def test_b_the_operation_consumes_the_surface_and_the_lines_of_the_pit(self) -> None:
        """RF-028-16, RF-008-56: la operación es de la versión, está hecha, consume la superficie (``surface``), las polilíneas y las rampas
        de la corta con sus papeles, lleva en sus ajustes la fuente y la corta, y su dato no es editable a mano."""
        ((uid, status, _replaced),) = self.operations()
        self.assertEqual(status, "done")
        self.assertEqual(sorted(self.inputs(uid)), sorted([(self.surface, "surface"), (provenance.dataset_name("pbl", NAME), "pit_polylines"),
                                                           (provenance.dataset_name("prl", NAME), "pit_ramps")]))
        self.assertEqual(self.settings_of(uid), {"name": "Rotura corta", "surface": self.surface, "sources": ["pit"], "pits": [CODE], "roads": []})
        self.assertEqual(self.query("SELECT qgis_editable FROM gb_dataset WHERE name = 'des_dbk_rotura_corta' AND status = 'current'"), [(0,)])

    def test_c_repeating_it_gives_the_same_rows_and_one_current_datum(self) -> None:
        """RF-009-05: repetirla con el mismo nombre da las mismas filas (los mismos bytes, con los ``fid`` desde 1) y un solo dato vigente."""
        before = self.query('SELECT * FROM "des_dbk_rotura_corta_v01" ORDER BY fid')
        self.clock.advance(minutes=1)
        breaklines.save_breaklines(self.project, self.surface, version=self.v1.uid, name="Rotura corta")
        self.assertEqual(self.query('SELECT * FROM "des_dbk_rotura_corta_v01" ORDER BY fid'), before)
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_dataset WHERE name = 'des_dbk_rotura_corta' AND status = 'current'"), [(1,)])

    def test_d_an_unknown_pit_is_rejected_without_writing(self) -> None:
        """Una corta que no está calculada y viva en la versión se rechaza sin escribir nada."""
        count = len(self.operations())
        with self.assertRaises(ValueError):
            breaklines.save_breaklines(self.project, self.surface, version=self.v1.uid, name="Otra", pits=["PIT-099"])
        self.assertEqual(len(self.operations()), count)

    def test_e_the_filters_are_parameters_of_the_operation(self) -> None:
        """RF-028-19, D-5, RF-008-26: la operación vigente lee los seis umbrales (HIPÓTESIS, «sin confirmar», con los valores de D-5);
        cambiar la longitud mínima en V01 la deja obsoleta por ese parámetro, y recalcularla lo usa: con 10 km no queda ninguna rotura y
        todas se cuentan por cortas."""
        uid, status, _replaced = self.operations()[-1]  # la de repetirla (test_c), la que escribió la tabla vigente
        self.assertEqual(status, "done")
        used = {key: (value, bool(unconfirmed)) for key, value, unconfirmed in self.query(
            "SELECT key, value, unconfirmed FROM gb_operation_param WHERE operation_uid = ? ORDER BY key", uid)}
        defaults = breaklines.BreaklineFilters().params()
        self.assertEqual({key: (float(value), unconfirmed) for key, (value, unconfirmed) in used.items()},
                         {key: (float(value), True) for key, value in defaults.items()})
        before = len(breaklines.read_breaklines(self.project, "Rotura corta", version_uid=self.v1.uid))
        self.assertGreater(before, 0)
        self.clock.advance(minutes=1)
        with self.project.write_transaction() as conn:
            core_params.ParameterStore(self.project).change(conn, "des.breaklines.min_length_m", value=10000.0, source="prueba de la T20",
                                                            source_kind="person", decided_by=BY, reason="Se cambia un filtro de las roturas",
                                                            version=self.v1.uid)
        with self.project.read() as conn:
            causes = stale.item_causes(conn, "operation", uid)
        self.assertTrue(causes)
        ((op_type, settings),) = self.query("SELECT op_type, settings FROM gb_operation WHERE uid = ?", uid)
        uses = tuple(item for item in breaklines.breakline_request(self.project, self.surface, version=self.v1.uid, name="Rotura corta")[2])
        self.clock.advance(minutes=1)
        handle = breaklines.recompute_breaklines(recompute_mod.RecomputeRequest(
            self.project, uid, op_type, json.loads(settings), uses, breaklines.FILTER_PARAMS, version=self.v1.uid))
        self.assertEqual(breaklines.filters_of(handle).min_length_m, 10000.0)
        self.assertEqual(breaklines.read_breaklines(self.project, "Rotura corta", version_uid=self.v1.uid), ())
        ((message,),) = self.query("SELECT message FROM gb_operation WHERE uid = ?", handle.uid)
        self.assertIn(f"descartadas {before}", message)
        self.assertIn(f"{before} por {breaklines.discard_text('too_short')}", message)


if __name__ == "__main__":
    unittest.main()
