# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura desde la rejilla de bermas de un escalonado calculado de verdad (spec 028, T17; HU-028-3; RF-028-16, RF-028-17;
plan 028 §5.4 A6), como prueba de **hito** (``check.py --completo``; tarda más de 1 s): el «verde» tiene las suyas, con rejillas
sintéticas, en ``test_breaklines_berms.py``.

Sobre el proyecto del diseño de la 013 (``tests.support.design_fixtures``: el sitio llano a 650 m), el hoyo de ``test_store`` (envolvente
ascendente desde 630 m en el sector 1, con la pendiente de cada sector) escalonado en corte con dos perfiles (``banco_explotacion``, de
8 m, y ``otro_7_50_5``, de 7 m, en el sector 2) **anclados a 630,4 m** (inventado: ninguna cota de berma es un múltiplo de 5). En orden:

- **a** (RF-028-16, A6): ``des.breaklines`` de la superficie del escalonado (``des_srf_``) escribe ``des_dbk_`` igual bit a bit a
  ``from_berm_grid`` sobre su ``des_brm_`` y la propia superficie, con los filtros de D-5 (T20, RF-028-19); cada cabeza y cada pie, a una cota de la tabla ``des_bmt_`` (y ninguna a
  menos de 1 mm de un múltiplo de 5), con la altura de banco de uno de los dos perfiles;
- **b**: la operación consume la superficie (``surface``) y la rejilla de cotas de berma (``berms``), con la fuente ``berms`` y sin cortas;
- **c** (RF-028-17): pedir las roturas del terreno de partida (o de la envolvente, que no tiene bermas) se rechaza diciendo por qué y qué
  superficie de la versión tiene escalonado (la del escalonado), sin escribir nada; en V02, sin ninguna, lo dice;
- **d** (RF-009-05): repetirla da los mismos bytes.

**La cantera de la 014** (T36; ``QuarryBreaklinesTest``; **CE-028-04 con una cantera calculada por la 014**): sobre el proyecto de la
cantera (``tests.support.quarry_fixtures``, rejilla gruesa de 2 m), una cantera calculada y creada con ``des.quarry``, que no guarda
``des_brm_``: la final con ``BANCO_FINAL`` (6 m) y ``BANCO_EXPLOTACION`` (8 m) en el sector 2, los dos **anclados a 158,3 m**, y la
explotación con ``BANCO_EXPLOTACION`` anclada «al fondo de cada muro» de una capa de fondos a **158,3 y 202,9 m** (todo inventado: ninguna
cota de berma es un múltiplo de 5). Sus roturas salen de la rejilla de cotas de berma **calculada al vuelo** con el perfil y las anclas que
registró la operación de la cantera:

- **a** (RF-028-16, CE-028-04): de la final, la rejilla calculada al vuelo es la que midió la propia cantera (bit a bit) y ``des_dbk_``, las
  roturas de ``from_berm_grid`` sobre ella con los filtros de D-5 (T20); cabezas y pies con todos sus vértices a la cota de su berma, una ``158,3 + k·h`` de uno de sus
  dos perfiles, y ninguno a menos de 1 mm de un múltiplo de 5;
- **b** (RF-028-16, CE-028-04): de la explotación, a las cotas de sus dos fondos más ``k · 8 m`` (las anclas «al fondo de cada muro», de la
  capa de fondos que leyó la cantera), con las dos familias;
- **c**: las entradas: la superficie, la de partida, la capa de fondos (la explotación) y los sectores, sin rejilla de bermas;
- **d** (RF-028-17): el terreno, sin escalonado registrado, se sigue rechazando y nombra las dos superficies de la cantera.
"""

from __future__ import annotations

import json
import unittest
from typing import Any, ClassVar

import numpy as np

from tests.support import constraints_fixtures as cfx
from tests.support import design_fixtures as dfx
from tests.support import quarry_fixtures as qfx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design import test_quarry_store as tqs
from tests.unit.design import test_store as ts

breaklines = import_geoblender("design.breaklines")
core_params = import_geoblender("core.params")
design_params = import_geoblender("design.params")
messages = import_geoblender("design.messages")
model = import_geoblender("design.model")
provenance = import_geoblender("design.provenance")
res_provenance = import_geoblender("reserves.provenance")
steps = import_geoblender("design.steps")
store = import_geoblender("design.store")
access = import_geoblender("gis.masks.access")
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
        core_params.register_definitions((*design_params.DEFINITIONS, *design_params.BREAKLINE_DEFINITIONS))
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
        wanted = breaklines.filter_breaklines(breaklines.from_berm_grid(berm, surface), breaklines.SOURCE_BERMS, breaklines.BreaklineFilters(),
                                              berms=berm, surface=surface)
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
        self.assertEqual(settings, {"name": NAME, "surface": SURFACE, "sources": ["berms"], "pits": [], "roads": []})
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



QUARRY_ANCHOR_M = 158.3
"""El ancla de los dos perfiles de la cantera (inventada; ni ella ni ninguna cota de berma es un múltiplo de 5)."""
FLOOR_LEVELS = (158.3, 202.9)
"""Las cotas de los dos fondos de la capa de la cantera (inventadas), en las cajas de ``quarry_fixtures.FLOORS``."""
T36_FLOORS = "gis_fea_fondos_t36"
QUARRY = "Cantera T36"
FINAL = provenance.dataset_name(provenance.FINAL_GRID, QUARRY)
EXPLOITATION = provenance.dataset_name(provenance.EXPLOITATION_GRID, QUARRY)
EXPL, REST = qfx.EXPLOITATION_PROFILE, qfx.FINAL_PROFILE


def quarry_request() -> Any:
    """La cantera de la T36: la final con ``BANCO_FINAL`` y ``BANCO_EXPLOTACION`` en el sector 2, ancladas a su perfil; la explotación con
    ``BANCO_EXPLOTACION`` «al fondo de cada muro» de :data:`T36_FLOORS`; las dos con «coronación y zonas a sostener»."""
    return model.QuarryRequest(
        name=QUARRY, start=qfx.START_DATASET, final=model.QuarrySide(REST.code, {"sector_2": EXPL.code}),
        exploitation=model.QuarrySide(EXPL.code, anchor="nearest_floor"), floors=model.LayerField(T36_FLOORS, "cota"))


def hand_levels(anchor: float, height: float) -> np.ndarray:
    """Las cotas ``anchor + n·h`` del terreno de la cantera, a mano (de 100 a 400 m)."""
    first, last = np.ceil((100.0 - anchor) / height), np.floor((400.0 - anchor) / height)
    return anchor + np.arange(first, last + 1.0) * height


def near(level: float, levels: np.ndarray) -> bool:
    return bool(np.min(np.abs(levels - level)) <= 1e-3)


class QuarryBreaklinesTest(qfx.QuarryProjectCase):
    """T36 (RF-028-16, RF-028-17; CE-028-04 con una cantera calculada por la 014): véase el módulo. **En orden**."""

    STEP_M = qfx.COARSE_STEP_M
    calculation: ClassVar[Any]
    final: ClassVar[Any]
    exploitation: ClassVar[Any]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        core_params.register_definitions((*design_params.DEFINITIONS, *design_params.BREAKLINE_DEFINITIONS))
        core_params.register_definitions(design_params.QUARRY_DEFINITIONS)
        cls.addClassCleanup(core_params.unregister_definitions, "des")
        core_params.register_families(design_params.FAMILIES)
        cls.addClassCleanup(core_params.unregister_families, "des")
        core_params.register_definitions(res_provenance.VERIFY_DEFINITIONS)
        cls.addClassCleanup(core_params.unregister_definitions, "res")
        cls.enterClassContext(registered(*tqs.definitions()))
        cls.enterClassContext(registered(*provenance.breakline_operation_defs({provenance.BREAKLINES: breaklines.recompute_breaklines})))
        for profile in (EXPL, REST):
            for param in ("height_m", "face_deg", "berm_m", "anchor_m", "mesh_factor"):
                value = QUARRY_ANCHOR_M if param == "anchor_m" else getattr(profile, param)
                tqs.declare(cls.project, cls.clock, design_params.bench_key(profile.code, param), value)
        floors = tuple(((cfx.rectangle(*item.box),),) for item in qfx.FLOORS)
        qfx.write_feature_layer(cls.project, cls.clock, qfx.LayerData(
            T36_FLOORS, "polygon", floors, tuple(f"Fondo {level}" for level in FLOOR_LEVELS), {"cota": FLOOR_LEVELS}))
        masks = access.load_masks(cls.project, cls.v1.uid)
        cls.clock.advance(minutes=1)
        cls.calculation = tqs.drive(steps.quarry_run(cls.project, quarry_request(), version=cls.v1.uid, masks=masks)).result
        cls.calculation.create()
        cls.clock.advance(minutes=1)
        cls.final = breaklines.save_breaklines(cls.project, FINAL, version=cls.v1.uid, name="Rotura final")
        cls.clock.advance(minutes=1)
        cls.exploitation = breaklines.save_breaklines(cls.project, EXPLOITATION, version=cls.v1.uid, name="Rotura explotacion")

    def stored(self, records: Any) -> tuple[Any, ...]:
        (record,) = records
        with self.project.read() as conn:
            return breaklines.read_breaklines_table(conn, record.locator)

    def check_levels(self, lines: tuple[Any, ...], families: tuple[np.ndarray, ...]) -> None:
        """CE-028-04: cabezas y pies con todos sus vértices a su cota, cada una de una de ``families`` (±1 mm), ninguno a menos de 1 mm de
        un múltiplo de 5; hay cabezas y pies, y de cada familia."""
        self.assertGreater(len(lines), 4)
        self.assertEqual({line.kind for line in lines}, {"crest", "toe"})
        for line in lines:
            with self.subTest(kind=line.kind, level=line.level_m):
                self.assertTrue(bool(np.all(line.xyz[:, 2] == line.level_m)))
                self.assertTrue(any(near(line.level_m, levels) for levels in families))
                remainder = np.abs(line.xyz[:, 2] - 5.0 * np.round(line.xyz[:, 2] / 5.0))
                self.assertGreater(float(remainder.min()), 1e-3)
        for levels in families:
            self.assertTrue(any(near(line.level_m, levels) for line in lines))

    def test_a_the_final_has_the_berms_the_quarry_measured(self) -> None:
        """RF-028-16, CE-028-04: la superficie final es la de su lado (la regla «final primero» no la cambia) y su rejilla de cotas de berma
        calculada al vuelo, la que midió la cantera al calcularla, bit a bit; ``des_dbk_`` lleva las roturas de ``from_berm_grid`` sobre
        ella, a ``158,3 + k·6`` (sector 1) o ``158,3 + k·8`` m (sector 2)."""
        outcome = self.calculation.outcome
        surface = surfaces.read_surface(self.project, FINAL, version_uid=self.v1.uid)
        self.assertEqual(surface.values.tobytes(), np.asarray(outcome.final.grid, dtype=np.float64).tobytes())
        benching = breaklines.quarry_benching_of(self.project, self.v1, FINAL)
        self.assertIsNotNone(benching)
        grid = breaklines.quarry_berm_grid(self.project, self.v1, benching)
        self.assertTrue(np.array_equal(grid.values, outcome.final.design.berms.grid, equal_nan=True))
        stored = self.stored(self.final)
        wanted = breaklines.filter_breaklines(breaklines.from_berm_grid(grid, surface), breaklines.SOURCE_BERMS, breaklines.BreaklineFilters(),
                                              berms=grid, surface=surface).lines
        self.assertEqual([(line.kind, line.level_m, line.bench_height_m, line.bench, line.xyz.tobytes()) for line in stored],
                         [(line.kind, line.level_m, line.bench_height_m, line.bench, line.xyz.tobytes()) for line in wanted])
        self.check_levels(stored, (hand_levels(QUARRY_ANCHOR_M, REST.height_m), hand_levels(QUARRY_ANCHOR_M, EXPL.height_m)))

    def test_b_the_exploitation_is_anchored_to_the_floors_it_read(self) -> None:
        """RF-028-16, RF-014-11, CE-028-04: las roturas de la explotación salen a las cotas de sus dos fondos más ``k · 8 m``, las dos familias
        (las anclas «al fondo de cada muro» de la capa de fondos que registró la cantera)."""
        self.check_levels(self.stored(self.exploitation), tuple(hand_levels(level, EXPL.height_m) for level in FLOOR_LEVELS))

    def test_c_the_operation_consumes_what_defines_the_benching(self) -> None:
        """RF-028-16, RF-008-24: cada operación consume la superficie, la de partida y los sectores (y la explotación, su capa de fondos),
        sin rejilla de bermas, con la fuente ``berms``; ninguna superficie de la cantera tiene ``des_brm_``."""
        rows = self.query("SELECT uid, settings FROM gb_operation WHERE op_type = ? AND status = 'done' ORDER BY fid", provenance.BREAKLINES)
        self.assertEqual(len(rows), 2)
        expected = ([(FINAL, "surface"), (qfx.START_DATASET, "start_surface"), ("core_sector", "sectors")],
                    [(EXPLOITATION, "surface"), (qfx.START_DATASET, "start_surface"), (T36_FLOORS, "floors_layer"), ("core_sector", "sectors")])
        for (uid, settings), wanted in zip(rows, expected, strict=True):
            with self.subTest(surface=wanted[0][0]):
                found = [(name, role) for name, role in self.query(
                    "SELECT d.name, io.role FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE "
                    "io.operation_uid = ? AND io.direction = 'in' AND io.item_kind = 'dataset' ORDER BY io.fid", uid)]
                self.assertEqual(found, wanted)
                self.assertEqual(json.loads(settings)["sources"], ["berms"])
                self.assertIsNone(breaklines.berm_grid_of(self.project, self.v1, wanted[0][0]))

    def test_d_a_surface_without_registered_benching_is_still_rejected(self) -> None:
        """RF-028-17: el terreno de partida (y la envolvente de la explotación) se rechazan sin escribir nada, nombrando las dos superficies
        de la cantera, que sí tienen escalonado registrado."""
        self.assertEqual(breaklines.benched_surfaces(self.project, self.v1), (EXPLOITATION, FINAL))
        count = self.query("SELECT COUNT(*) FROM gb_operation")
        for surface in (qfx.START_DATASET, provenance.dataset_name(provenance.EXPLOITATION_ENVELOPE_GRID, QUARRY)):
            with self.subTest(surface=surface):
                self.assertIsNone(breaklines.quarry_benching_of(self.project, self.v1, surface))
                with self.assertRaises(messages.DesignError) as caught:
                    breaklines.save_breaklines(self.project, surface, version=self.v1.uid, name="Sin bancos")
                self.assertEqual(caught.exception.code, "des.breaklines_no_benching")
                self.assertIn(FINAL, caught.exception.text)
                self.assertIn(EXPLOITATION, caught.exception.text)
        self.assertEqual(self.query("SELECT COUNT(*) FROM gb_operation"), count)


if __name__ == "__main__":
    unittest.main()
