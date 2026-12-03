# SPDX-License-Identifier: GPL-3.0-or-later
"""La accesibilidad por la rampa por guía en dos avances (spec 032, T22; CE-032-07; HU-032-5; RF-032-22 con la DIFF-022j, RF-017-24), como prueba de **hito**:
``check.py --completo`` la ejecuta (crea y recalcula unos avances con proyecto).

Sobre el proyecto de la cantera de ``milestone_advance_create`` (rejilla de 2 m, dos frentes 50/50 por azimut 90°, el perfil 9/3,5/75°, sin rellenos ni restauración: el MDT de un avance
es su excavación) con la **final a 1.091 m** (la partida, plana a 1.100 m): el frente F1 excava un fondo a 1.091 m y una cara de un banco y medio (1.100 → 1.094 → 1.091 m) hasta la
**coronación**, la partida sin excavar entre su cresta y el frente F2. Un plan de dos avances lleva en F1/A1 una rampa por guía del fondo a la coronación (``levels``: del fondo a
1.100 m), en «ampliar», con un rellano de arranque a la cota del fondo y el caballón rebajado; se **trae** a F1/A2 con «Traer las pistas al avance siguiente…» (spec 032, T21) y el
desplazamiento de su guía a la cara de A2 (T33), **sin mover la guía a mano**, y se recalcula. La accesibilidad es la de la 017 (``steps.access_run``: lo alcanzable desde una entrada
por celdas transitables de pendiente ≤ 14 % y 4 m de ancho, los umbrales de sus pruebas) sobre el MDT de cada avance (``res_mdt_``), con la entrada en el fondo.

- **Sin rampa** (``test_a``), la accesibilidad no sale del fondo en ninguno de los dos avances: las caras y las paredes del frente no se pueden subir.
- **Con la rampa en A1** (``test_b``), su banda va a su rasante en el MDT de A1 y la accesibilidad llega del fondo a la coronación **por ella** (la banda es alcanzable); en A2, con la
  rampa **sin traer**, no llega: el frente siguió avanzando y se llevó la rampa de A1.
- **Traída y recalculada** (``test_c``), la de A2 va a su rasante en el MDT de A2 y la accesibilidad llega del fondo a la coronación por ella **en los dos avances** (CE-032-07).

Valores de prueba inventados (HIPÓTESIS): una pista de 3 m de vehículo con factor 3, arcén de 0,5 m y caballón de 2,5 m (sección de 12 m: con celdas de 2 m, las del borde de la banda
ven las caras y no son transitables; quedan tres o más de 4 m), pendiente máxima del 12 %; la rampa al 12 % con un rellano de arranque de 10 m, desvío máximo de 10 m (la guía va por lo
excavado y la rampa, en «ampliar», entra en la roca hasta la coronación), margen de 0,5 m y caballón rebajado a 6 m.
"""

from __future__ import annotations

import dataclasses
import tempfile
import unittest
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import phases_project as pp
from tests.support import plan_data as pdata
from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered
from tests.unit.design.milestone_road_profiles_operation import declaration as road_declaration
from tests.unit.design.milestone_road_profiles_operation import new as new_road_profile
from tests.unit.design.test_access_operation import request as access_request
from tests.unit.design.test_platform_operation import finish
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_reproduce as reproduce_tests
from tests.unit.reserves import milestone_advance_road as road_case

advance_carry = import_geoblender("reserves.advance_carry")
advance_carry_guide = import_geoblender("reserves.advance_carry_guide")
advance_create = import_geoblender("reserves.advance_create")
advance_run = import_geoblender("reserves.advance_run")
plan_store = import_geoblender("reserves.plan_store")
road_carry = import_geoblender("design.road_carry")
design_params = import_geoblender("design.params")
design_provenance = import_geoblender("design.provenance")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
pit_rose = import_geoblender("design.pit_rose")
road_profiles = import_geoblender("design.road_profiles")
steps = import_geoblender("design.steps")
core_params = import_geoblender("core.params")
gis_reader = import_geoblender("gis.geotiff.reader")
masks_access = import_geoblender("gis.masks.access")

GROUND = 1100.0
"""La partida plana (m): la coronación."""
FLOOR = 1091.0
"""La final plana (m): el fondo del frente."""
PRODUCTION_T = 73000.0
"""La producción del plan (t/año): con la final a 1.091 m, F1 queda a ≈ 25 m de su arranque en A1 y avanza ≈ 22 m en A2."""
GUIDES = "gis_fea_av_guias_acceso"
ENTRIES = "gis_fea_av_entrada_fondo"
ROAD = "PISTA ANCHA"
RAMP = "RAMPA DEL FONDO"
ENTRY = (14.0, 60.0)
"""La entrada de la accesibilidad (m locales): en el fondo de F1, junto a su arranque (x = 10 m), en los dos avances."""
CROWN = (100.0, 60.0)
"""Un punto de la coronación (m locales): la partida sin excavar de F1, entre su cresta y el frente F2 (que arranca en x = 110 m)."""
GUIDE_Y = (15.0, 105.0)
"""Las y locales (m) de los extremos de la guía, norte-sur por la cara de F1 (el dominio va de y = 10 a 110 m)."""
GUIDE_BEHIND_CREST_M = 1.0
"""Lo que la guía queda detrás (al oeste) del ancla de la cara de F1 en A1 (m): sobre lo excavado."""


def ramp_values(feature: str) -> dict[str, Any]:
    """Los valores de la rampa del fondo a la coronación por la línea ``feature`` de :data:`GUIDES`."""
    return {"type": "guide", "gradient_pct": 12.0, "road_profile": "pista_ancha", "guide": {"layer": GUIDES, "feature": feature},
            "levels": {"start": "floor", "top": GROUND}, "landings": {"intermediate": [{"station": 0.0, "length": 10.0}], "final": None},
            "deviation_m": 10.0, "margin_m": 0.5, "mode": "widen", "hump_m": 6.0}


class _AccessCase(reproduce_tests.AdvancesCase):
    """El proyecto de los avances con la final a 1.091 m, el perfil de pista ancho, la capa de la entrada en el fondo y lo de la accesibilidad de la 017 registrado (lo hace ``bl``)."""

    @classmethod
    def write_surfaces(cls) -> None:
        """La partida a 1.100 m y la final a 1.091 m, planas, y las bases de las unidades entre las dos (la columna de ``plan_data``)."""
        ground, floor = np.full(cls.grid.shape, GROUND), np.full(cls.grid.shape, FLOOR)
        found: dict[str, np.ndarray] = {"partida": ground, "final": floor}
        for item, base in zip(pdata.COLUMN, pdata.column_bases(ground, floor), strict=True):
            if base is not None:
                found[f"base_{item.code}"] = base
        fx.write_grids(cls.project, [(label, cls.raster(values)) for label, values in found.items()], message="Superficies del frente de un banco y medio")
        cls.clock.advance(minutes=1)

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.keep = tempfile.TemporaryDirectory(prefix="gbk-")
        cls.addClassCleanup(cls.keep.cleanup)
        core_params.register_families((*design_params.ROAD_PROFILE_FAMILIES, *design_params.PITRAMP_FAMILIES, *design_params.ACCESS_FAMILIES))
        cls.enterClassContext(registered(*road_profiles.OPERATIONS, *pit_ramp_def.OPERATIONS, *design_provenance.PIT_GUIDE_FIGURES,
                                         design_provenance.operation_def(design_provenance.ROAD_ACCESS, road_case.never, road_case.never), *design_provenance.ACCESS_FIGURES))
        cls.masks_v1 = masks_access.load_masks(cls.project, cls.v1.uid)
        cls.clock.advance(minutes=1)
        road_profiles.edit_road_profiles(cls.project, (new_road_profile(ROAD, vehicle_width_m=3.0, lane_factor=3.0, shoulder_m=0.5, berm_m=2.5, max_gradient_pct=12.0,
                                                          station_step_m=5.0, curve_radius_m=30.0, min_radius_m=15.0),),
                                         road_declaration())
        pp.write_layer(cls.project, cls.clock, pp.Layer(ENTRIES, "point", (prep.point_entity(*ENTRY),), (("nombre", "TEXT"),), (("Entrada del fondo",),)))
        cls.clock.advance(minutes=1)
        cls.snapshot()

    def access(self, surface: str, label: str) -> Any:
        """Lo alcanzable desde la entrada del fondo sobre la superficie ``surface`` con la accesibilidad de la 017 («Calcular», sin crear: nada se escribe)."""
        self.clock.advance(minutes=1)
        calculation = finish(steps.access_run(self.project, access_request(f"Accesibilidad {label}", layer=ENTRIES, surface=surface, name_field="nombre"),
                                              version=self.v1.uid, masks=self.masks_v1))
        return calculation.outcome

    def cell(self, point: tuple[float, float]) -> tuple[int, int]:
        """La fila y la columna de la celda del punto local ``point``."""
        x, y = prep.local([point])[0]
        return int((self.grid.north - y) // self.grid.dy), int((x - self.grid.west) // self.grid.dx)

    def stored(self, name: str) -> np.ndarray:
        return gis_reader.read_geotiff(self.root / self.dataset(name).locator).values


class AccessByGuideRampTest(_AccessCase):
    """CE-032-07 (RF-032-22, RF-022-31 con la DIFF-022j, RF-017-24): la rampa por guía del primer avance, grabada en su MDT, traída al segundo y recalculada; la accesibilidad de la 017
    llega del fondo a la coronación por ella en los dos. **En orden** (``test_a`` a ``test_c``)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls.blank()
        periods = tuple(prep.model.Period(f"a{number}", f"A{number}", "years", years=1.0) for number in (1, 2))
        cls.plain = probe.store(probe.make_plan(fronts=2, fills=False, restore_lag_m=None, restore_angle_deg=None, periods=periods, production_t=PRODUCTION_T))
        calculation = advance_run.advance_calculate(probe.prepare(cls.plain, restored=None), directory=Path(cls.keep.name) / "posiciones")
        cls.position = {(item.front, item.period): item.position_m for item in calculation.outcome.results}
        calculation.discard()
        x = prep.ac.DOMAIN_X0 + cls.position[("f1", "a1")] - GUIDE_BEHIND_CREST_M
        pp.write_layer(cls.project, cls.clock, pp.Layer(GUIDES, "line", (prep.line_entity(*((x, y) for y in GUIDE_Y)),), (("nombre", "TEXT"),), (("guía del fondo",),)))
        cls.clock.advance(minutes=1)
        pit_ramp_def.edit_pit_ramps(cls.project, [pit_ramp_def.RampEdit(name=RAMP, values=ramp_values("guía del fondo"))],
                                    pit_rose.Declaration(source="Rampa de prueba", decided_by="Samuel (IMGA)", reason="Spec 032, T22"))
        cls.snapshot()
        cls.plan = probe.store(probe.derived(cls.plain, "Con rampa", fronts=(dataclasses.replace(cls.plain.front("f1"), ramps={"a1": ("rampa_del_fondo",)}),
                                                                             *cls.plain.fronts[1:])))
        cls.created_plain = probe.made(cls.plain, "sin_rampa")
        cls.created = probe.made(cls.plan, "con_rampa")
        cls.uid = cls.created.operation_uid

    def made(self, plan: Any, label: str) -> Any:
        self.clock.advance(minutes=1)
        prepared = self.prepare(plan, restored=None)
        return advance_create.create_advances(self.project, advance_run.advance_calculate(prepared, directory=Path(self.keep.name) / label))

    def assert_reaches(self, plan: Any, period: str, reaches: bool) -> Any:
        """La accesibilidad de la 017 sobre el MDT de ``period`` de ``plan``: desde el fondo (1.091 m) llega a la coronación (1.100 m) si ``reaches``; si no, no sale del fondo."""
        outcome = self.access(f"res_mdt_{plan.code}_{period}", f"{plan.code} {period}")
        crown = outcome.reachable[self.cell(CROWN)]
        self.assertEqual(outcome.z_min_m, FLOOR, "la entrada está en el fondo")
        if reaches:
            self.assertTrue(crown, f"{period}: la accesibilidad llega a la coronación")
            self.assertEqual(outcome.z_max_m, GROUND)
        else:
            self.assertFalse(crown, f"{period}: la accesibilidad no llega a la coronación")
            self.assertEqual(outcome.z_max_m, FLOOR, f"{period}: no sale del fondo")
        return outcome

    def ramp_cells(self, plan: Any, label: str) -> dict[tuple[str, str], Any]:
        """Las celdas de la banda de cada rampa del plan (por avance y código), las del cálculo de hoy desde cero (sus temporales, borrados)."""
        now = plan_store.read_plan(self.project, plan.code, version=self.v1.uid)
        calculation = advance_run.advance_calculate(self.prepare(now, restored=None), directory=self.folder(label))
        found = {(item.period, item.code): item.ramp.cells for item in calculation.calibration.ramps}
        calculation.discard()
        return found

    def assert_band_in(self, plan: Any, period: str, cells: Any, outcome: Any) -> None:
        """Cada celda de la banda a su rasante en el MDT de ``period`` (≤ 10⁻⁹ m) y la banda, alcanzable: la accesibilidad llega **por ella**."""
        inside = np.asarray(cells.inside, dtype=bool)
        self.assertGreater(int(inside.sum()), 100)
        stored = self.stored(f"res_mdt_{plan.code}_{period}")[cells.rows, cells.cols]
        np.testing.assert_allclose(stored[inside], np.asarray(cells.level, dtype=np.float64)[inside], rtol=0.0, atol=1e-9)
        reached = outcome.reachable[cells.rows, cells.cols][inside]
        level = np.asarray(cells.level, dtype=np.float64)[inside]
        for low, high in ((FLOOR, FLOOR + 1.0), (GROUND - 1.0, GROUND)):
            self.assertTrue(bool(reached[(level >= low) & (level <= high)].any()), f"{period}: se alcanza la banda entre {low} y {high} m")

    def test_a_without_the_ramp_the_floor_does_not_reach_the_crown(self) -> None:
        """CE-032-07 (lo que la rampa cambia): sin rampa, la accesibilidad desde el fondo no sale de él en ninguno de los dos avances (la cara de 75° y las paredes del frente)."""
        for period in ("a1", "a2"):
            with self.subTest(avance=period):
                self.assert_reaches(self.plain, period, reaches=False)

    def test_b_the_ramp_of_the_first_advance_reaches_the_crown_and_without_bringing_it_the_second_does_not(self) -> None:
        """CE-032-07, RF-032-22: la rampa de F1/A1 va a su rasante en el MDT de A1 y la accesibilidad llega por ella del fondo a la coronación; en A2, sin traerla, no llega (el frente
        avanzó más de lo que la rampa entró en la roca)."""
        self.assertGreater(self.position[("f1", "a2")] - self.position[("f1", "a1")], 10.0, "el frente avanza más que el desvío de la rampa")
        cells = self.ramp_cells(self.plan, "oracle_b")
        self.assertEqual(set(cells), {("a1", "rampa_del_fondo")})
        outcome = self.assert_reaches(self.plan, "a1", reaches=True)
        self.assert_band_in(self.plan, "a1", cells[("a1", "rampa_del_fondo")], outcome)
        self.assert_reaches(self.plan, "a2", reaches=False)

    def test_c_brought_to_the_second_advance_and_recomputed_it_reaches_the_crown_in_both(self) -> None:
        """CE-032-07 (*Hecho cuando* de la T22), RF-022-31 con la DIFF-022j, RF-032-22: «Traer las pistas al avance siguiente…» trae la rampa de F1/A1 a F1/A2 (una rampa nueva, con su guía
        copiada y movida a la cara de A2 por ``reserves.advance_carry_guide``: nadie la mueve a mano); recalcular los avances la graba en el MDT de A2 y la accesibilidad de la 017 llega del
        fondo a la coronación por la rampa **en los dos avances**."""
        pair = advance_carry.carry_pair(self.project, self.plan.code, "a1", version=self.v1.uid)
        self.clock.advance(minutes=1)
        carried = road_carry.carry_ramps(self.project, self.v1.uid, pair.ramps, label=pair.next_name, source_label=pair.period_name, decided_by="Samuel (IMGA)",
                                         move=advance_carry_guide.guide_mover(self.project, self.v1.uid, pair))
        type(self).snapshot()
        (item,) = carried.ramps
        self.assertIn("des.carry_guide_moved", [notice.code for notice in carried.notices])
        self.recompute_by_hand(self.uid)
        self.assertEqual(self.stale_operations(), set())
        cells = self.ramp_cells(self.plan, "oracle_c")
        self.assertEqual(set(cells), {("a1", "rampa_del_fondo"), ("a2", item.code)})
        for period, code in (("a1", "rampa_del_fondo"), ("a2", item.code)):
            with self.subTest(avance=period):
                outcome = self.assert_reaches(self.plan, period, reaches=True)
                self.assert_band_in(self.plan, period, cells[(period, code)], outcome)


if __name__ == "__main__":
    unittest.main()
