# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura desde la rejilla de bermas de un escalonado calculado de verdad (spec 028, T17; HU-028-3; RF-028-16, RF-028-17;
plan 028 §5.4 A6), como prueba de **hito** (``check.py --completo``; tarda más de 1 s): el «verde» tiene las suyas, con rejillas
sintéticas, en ``test_breaklines_berms.py``.

Sobre el proyecto del diseño de la 013 (``tests.support.design_fixtures``: el sitio llano a 650 m), el hoyo de ``test_store`` (envolvente
ascendente desde 630 m en el sector 1, con la pendiente de cada sector) escalonado en corte con dos perfiles (``banco_explotacion``, de
8 m, y ``otro_7_50_5``, de 7 m, en el sector 2) **anclados a 630,4 m** (inventado: ninguna cota de berma es un múltiplo de 5). En orden:

- **a** (RF-028-16, A6): ``des.breaklines`` de la superficie del escalonado (``des_srf_``) escribe ``des_dbk_`` igual bit a bit a
  ``from_berm_grid`` sobre su ``des_brm_`` y la propia superficie; cada cabeza y cada pie, a una cota de la tabla ``des_bmt_`` (y ninguna a
  menos de 1 mm de un múltiplo de 5), con la altura de banco de uno de los dos perfiles;
- **b**: la operación consume la superficie (``surface``) y la rejilla de cotas de berma (``berms``), con la fuente ``berms`` y sin cortas;
- **c** (RF-028-17): pedir las roturas del terreno de partida (o de la envolvente, que no tiene bermas) se rechaza diciendo por qué y qué
  superficie de la versión tiene escalonado (la del escalonado), sin escribir nada; en V02, sin ninguna, lo dice;
- **d** (RF-009-05): repetirla da los mismos bytes.
"""

from __future__ import annotations

import json
import unittest
from typing import Any, ClassVar

import numpy as np

from tests.support import design_fixtures as dfx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design import test_store as ts

breaklines = import_geoblender("design.breaklines")
core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
messages = import_geoblender("design.messages")
provenance = import_geoblender("design.provenance")
res_provenance = import_geoblender("reserves.provenance")
store = import_geoblender("design.store")
surfaces = import_geoblender("design.surfaces")

ANCHOR_M = 630.4
"""El ancla de los dos perfiles (inventada; ni ella ni ninguna cota de berma es un múltiplo de 5)."""
SURFACE = provenance.dataset_name(provenance.DESIGN_GRID, ts.STEPPED)
BERMS = provenance.dataset_name(provenance.BERMS_GRID, ts.STEPPED)
TABLE = provenance.dataset_name(provenance.BERM_TABLE, ts.STEPPED)
NAME = "Rotura hoyo"
LAYER = "des_dbk_rotura_hoyo_v01"


class BermBreaklinesOperationTest(dfx.DesignProjectCase):
    """RF-028-16, RF-028-17: ``des.breaklines`` de la superficie de un escalonado de la 013, con el proyecto. **En orden**."""

    first: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        core_params.register_definitions(design_params.DEFINITIONS)
        cls.addClassCleanup(core_params.unregister_definitions, "des")
        core_params.register_families(design_params.FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "des")
        core_params.register_definitions(res_provenance.VERIFY_DEFINITIONS)
        cls.addClassCleanup(core_params.unregister_definitions, "res")
        cls.enterClassContext(registered(*ts.definitions()))
        cls.enterClassContext(registered(*provenance.breakline_operation_defs({provenance.BREAKLINES: breaklines.recompute_breaklines})))
        ts.declare_profile(cls.project, cls.clock, ts.PROFILE, anchor_m=ANCHOR_M)
        ts.declare_profile(cls.project, cls.clock, ts.OTHER_PROFILE, **{**ts.OTHER_VALUES, "anchor_m": ANCHOR_M})
        with cls.project.write_transaction() as conn:
            core_params.ParameterStore(cls.project).create(conn, ts.SECTOR_SLOPE, 20.0, kind="HIPÓTESIS", reason="Talud del sector 2",
                                                           version=cls.v1.code, **ts.BY_HAND)
        cls.clock.advance(minutes=1)
        ts.finish(store.run_envelope(cls.project, ts.pool_request(), version=cls.v1.uid))
        cls.clock.advance(minutes=1)
        ts.finish(store.run_design(cls.project, ts.stepped_request(), ts.SURFACE, version=cls.v1.uid))
        cls.clock.advance(minutes=1)
        cls.first = breaklines.save_breaklines(cls.project, SURFACE, version=cls.v1.uid, name=NAME)

    def operations(self) -> list[tuple[Any, ...]]:
        return self.query("SELECT uid, status FROM gb_operation WHERE op_type = ? ORDER BY fid", provenance.BREAKLINES)

    def inputs(self, uid: str) -> list[tuple[str, str]]:
        return [(name, role) for name, role in self.query(
            "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? "
            "AND io.direction = 'in' AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]

    def test_a_the_layer_has_the_lines_of_the_berm_grid_bit_for_bit(self) -> None:
        """RF-028-16, A6, CE-028-04: ``des_dbk_rotura_hoyo_v01`` tiene las roturas de ``from_berm_grid`` sobre ``des_brm_`` y ``des_srf_`` bit a
        bit; hay cabezas y pies, todos a una cota de la tabla de bermas (en todos sus vértices), ninguno a menos de 1 mm de un múltiplo de 5,
        y con la altura de uno de los dos perfiles (8 o 7 m) si la tienen."""
        (record,) = self.first
        self.assertEqual((record.name, record.locator), ("des_dbk_rotura_hoyo", LAYER))
        berm = surfaces.read_surface(self.project, BERMS, version_uid=self.v1.uid)
        surface = surfaces.read_surface(self.project, SURFACE, version_uid=self.v1.uid)
        wanted = breaklines.from_berm_grid(berm, surface)
        with self.project.read() as conn:
            stored = breaklines.read_breaklines_table(conn, LAYER)
            levels = {float(row[0]) for row in conn.execute(f'SELECT level_m FROM "{TABLE}_v01"')}
        self.assertGreater(len(stored), 4)
        self.assertEqual([(line.kind, line.level_m, line.bench_height_m, line.bench, line.length_m, line.xyz.tobytes()) for line in stored],
                         [(line.kind, line.level_m, line.bench_height_m, line.bench, line.length_m, line.xyz.tobytes()) for line in wanted.lines])
        self.assertEqual({line.kind for line in stored}, {"crest", "toe"})
        for line in stored:
            with self.subTest(kind=line.kind, level=line.level_m):
                self.assertIn(line.level_m, levels)
                self.assertTrue(bool(np.all(line.xyz[:, 2] == line.level_m)))
                self.assertGreater(abs(line.level_m - 5.0 * round(line.level_m / 5.0)), 1e-3)
                self.assertIn(line.bench_height_m, (None, 7.0, 8.0))

    def test_b_the_operation_consumes_the_surface_and_its_berm_grid(self) -> None:
        """RF-028-16, RF-008-56: la operación está hecha, consume la superficie (``surface``) y la rejilla de cotas de berma del mismo
        escalonado (``berms``), lleva la fuente ``berms`` sin cortas, y su dato no es editable a mano."""
        ((uid, status),) = self.operations()
        self.assertEqual(status, "done")
        self.assertEqual(self.inputs(uid), [(SURFACE, "surface"), (BERMS, "berms")])
        settings = dict(json.loads(self.query("SELECT settings FROM gb_operation WHERE uid = ?", uid)[0][0]))
        self.assertEqual(settings, {"name": NAME, "surface": SURFACE, "sources": ["berms"], "pits": []})
        self.assertEqual(self.query("SELECT qgis_editable FROM gb_dataset WHERE name = 'des_dbk_rotura_hoyo' AND status = 'current'"), [(0,)])
        self.assertEqual(breaklines.berm_grid_of(self.project, self.v1, SURFACE), BERMS)
        self.assertEqual(breaklines.benched_surfaces(self.project, self.v1), (SURFACE,))

    def test_c_a_surface_without_registered_benching_is_rejected_without_writing(self) -> None:
        """RF-028-17: el terreno de partida y la envolvente (sin rejilla de bermas, y sin cortas en la versión) se rechazan diciendo por qué
        y que la superficie del escalonado sí lo tiene, sin escribir ninguna operación ni dato; en V02, que no tiene ninguna, lo dice."""
        count = len(self.operations())
        datasets = self.query("SELECT COUNT(*) FROM gb_dataset")
        for surface in (dfx.START_DATASET, ts.POOL_DATASET):
            with self.subTest(surface=surface):
                self.assertIsNone(breaklines.berm_grid_of(self.project, self.v1, surface))
                with self.assertRaises(messages.DesignError) as caught:
                    breaklines.save_breaklines(self.project, surface, version=self.v1.uid, name="Sin bancos")
                self.assertEqual(caught.exception.code, "des.breaklines_no_benching")
                self.assertIn(surface, caught.exception.text)
                self.assertIn(SURFACE, caught.exception.text)
                self.assertIn(SURFACE, caught.exception.text_in("en"))
        with self.assertRaises(messages.DesignError) as caught:
            breaklines.save_breaklines(self.project, dfx.START_DATASET, version=self.v2.uid, name="Sin bancos")
        self.assertIn("ninguna", caught.exception.text)
        self.assertIn("none", caught.exception.text_in("en"))
        self.assertEqual(len(self.operations()), count)
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_dataset"), datasets)

    def test_d_repeating_it_gives_the_same_rows(self) -> None:
        """RF-009-05: repetirla con el mismo nombre da las mismas filas (los mismos bytes) y un solo dato vigente."""
        before = self.query(f'SELECT * FROM "{LAYER}" ORDER BY fid')
        self.clock.advance(minutes=1)
        breaklines.save_breaklines(self.project, SURFACE, version=self.v1.uid, name=NAME)
        self.assertEqual(self.query(f'SELECT * FROM "{LAYER}" ORDER BY fid'), before)
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_dataset WHERE name = 'des_dbk_rotura_hoyo' AND status = 'current'"), [(1,)])


if __name__ == "__main__":
    unittest.main()
