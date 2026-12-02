# SPDX-License-Identifier: GPL-3.0-or-later
"""CE-022-05: las cifras de cada avance contra el cálculo a mano y contra la calibración (spec 022, T22; RF-022-22; plan 022 A9, A11, §2.1 «Calibrar no es cubicar»; ADR-0034).

Un yacimiento sintético en capa horizontal homogénea (suelo a 1.100 m, final a 1.020 m, ocho unidades de 10 m, seis útiles), un dominio de 100 × 100 m en UTM (celdas de 0,5 m), un frente
por azimut 90° con el perfil 9/3,5/75/60 y cuatro periodos de un año. La cuenta a mano es la de ``tests.support.plan_data`` (la escalera, la profundidad ``depth_by_hand``) integrada a lo
largo del azimut con una cuadratura de 1 cm: el código que se prueba no interviene.

- **La cubicación de un avance es la calibración** (nunca dos fórmulas para lo mismo): el desmonte de cada avance en la fase es lo que la calibración dice haber excavado de más
  (``alcanzado[k] − alcanzado[k − 1]``) con error relativo ≤ 10⁻⁹, en m³ y en toneladas útiles; los dos usan el kernel de la 011 con los mismos pesos de celda;
- **contra el cálculo a mano**: el desmonte acumulado de cada unidad en la posición calibrada de cada periodo es la integral de la profundidad a mano, con error relativo ≤ 0,3 % (celdas de
  0,5 m frente a la integral continua; medido: ≤ 0,18 %) y el total acumulado, ≤ 10⁻⁴ (medido: ≤ 2,3 × 10⁻⁵);
- **Σ avances = directa** a ≤ 10⁻⁹ también aquí, y la 011 no cambia: su tabla sigue teniendo las nueve columnas de siempre.
"""

from __future__ import annotations

import math
import unittest
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import plan_data as pdata
from tests.support import res_fixtures as fx
from tests.support.core_fixtures import project_tmp
from tests.support.package import import_geoblender

figures = import_geoblender("reserves.advance_figures")
tonnage_module = import_geoblender("reserves.advance_tonnage")
fronts = import_geoblender("reserves.advance_fronts")
volumes = import_geoblender("reserves.volumes")
surfaces = import_geoblender("reserves.surfaces")
polygons = import_geoblender("reserves.polygons")
slices = import_geoblender("reserves.slices")
table = import_geoblender("reserves.table")
gis = import_geoblender("gis")
writer = import_geoblender("gis.geotiff.writer")

REL = 1e-9
HAND_TOLERANCE = 0.003
"""Error relativo de cada unidad del acumulado frente a la integral a mano (celdas de 0,5 m frente a la integral continua; medido: ≤ 0,18 %, en la unidad más pequeña, de 5.000 m³)."""
TOTAL_TOLERANCE = 1e-4
"""Error relativo del total acumulado (medido: ≤ 2,3 × 10⁻⁵: el error de las celdas se compensa entre unidades)."""
THICKNESS_M = (case_data.GROUND - case_data.FLOOR) / len(pdata.COLUMN)


def hand_unit_cut(unit: int, position_m: float, *, length_m: float = case_data.LENGTH_M, width_m: float = case_data.WIDTH_M) -> float:
    """Los m³ que la excavación con la cresta en ``position_m`` ha cortado de la unidad ``unit`` (10 m de espesor, de arriba abajo): ``ancho × ∫ clip(profundidad(u) − unit × 10, 0, 10) du`` a
    lo largo del dominio (``u = d − s`` de ``d − length`` a ``d``), con trapecios de 1 cm sobre la profundidad a mano de ``plan_data``."""
    u = np.arange(position_m - length_m, position_m + 1e-9, 0.01)
    depth = np.array([pdata.depth_by_hand(float(value), case_data.PROFILE, case_data.Z_REF, case_data.GROUND, case_data.FLOOR) for value in u])
    part = np.clip(depth - unit * THICKNESS_M, 0.0, THICKNESS_M)
    return width_m * float(np.sum(0.5 * (part[1:] + part[:-1]) * 0.01))


def full(job: Any, calibration: Any, index: int) -> np.ndarray:
    found = np.full(job.grid.shape, np.nan)
    rows, cols = calibration.window
    found[rows, cols] = calibration.excavations[index]
    return found


class _Case(unittest.TestCase):
    magnitude = "m3"
    column = False

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = cls.enterClassContext(project_tmp("gb-022-t22-ref-"))
        production = 100000.0
        cls.case = case_data.make_case(magnitude=cls.magnitude, production=production, column=cls.column, density=cls.column, tolerance_pct=0.01)
        cls.job = cls.case.job
        cls.calibration = fronts.calibrate_plan(cls.job)
        cls.found = figures.cubicate(cls.job, cls.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(cls.folder))
        cls.weighed = None if cls.job.column is None else tonnage_module.advance_tonnage(tonnage_module.volume_rows(cls.found), cls.job.column, cls.job.params, ())


class CubicationIsCalibrationInCubicMetresTest(_Case):
    """RF-022-22 (A9, A11): en m³ y sin columna de materiales, lo cubicado de cada avance es lo calibrado."""

    def test_each_advance_cuts_what_the_calibration_says_it_added(self) -> None:
        reached_before = 0.0
        for period in ("a1", "a2", "a3", "a4"):
            with self.subTest(advance=period):
                reached = self.calibration.result("f1", period).reached
                cut = self.found.table(period).by_phase("cut_m3")["A"]
                self.assertLessEqual(abs(cut - (reached - reached_before)), REL * (reached - reached_before))
                self.assertLessEqual(abs(cut - 100000.0), 0.0001 * 100000.0 + 1e-9)  # el objetivo del periodo, dentro de la tolerancia
                reached_before = reached

    def test_the_table_of_a_plan_without_a_column_has_no_units_and_no_tonnes(self) -> None:
        item = self.found.table("a1")
        self.assertEqual({entry.row.quantity for entry in item.rows} & {"mass_t", "swell_m3", "total_t", "useful_t", "waste_t"}, set())  # T25 (P-12): las toneladas no son de la cubicación
        self.assertEqual({entry.row.unit for entry in item.rows}, {None})
        self.assertEqual({entry.front for entry in item.rows if entry.row.domain == "A"}, {"f1"})


class CubicationIsCalibrationInTonnesTest(_Case):
    """RF-022-22: en toneladas útiles, con las ocho unidades de la columna, también."""

    magnitude = "t"
    column = True

    def test_each_advance_has_the_useful_tonnes_the_calibration_reached(self) -> None:
        reached_before = 0.0
        for period in ("a1", "a2", "a3", "a4"):
            with self.subTest(advance=period):
                reached = self.calibration.result("f1", period).reached
                useful = [entry.row.value for entry in self.weighed.table(period).tonnage_rows
                          if entry.row.quantity == "useful_t" and entry.row.domain == "A" and entry.row.bench is None][0]
                self.assertLessEqual(abs(useful - (reached - reached_before)), REL * (reached - reached_before))
                reached_before = reached


class HandCalculationTest(_Case):
    """CE-022-05: el desmonte acumulado de cada unidad es la integral a mano a ≤ 0,3 % (RF-022-22)."""

    magnitude = "t"
    column = True

    def test_the_cumulative_cut_of_each_unit_is_the_hand_integral(self) -> None:
        for period in ("a1", "a2", "a3", "a4"):
            with self.subTest(advance=period):
                position = self.calibration.result("f1", period).position_m
                cumulative = self.found.cumulative(period)
                units = {entry.row.unit: entry.row.value for entry in cumulative.rows
                         if entry.row.quantity == "volume_m3" and entry.row.domain == "A" and entry.row.bench is None and entry.row.unit is not None}
                self.assertEqual(sorted(units), sorted(item.code for item in pdata.COLUMN))
                total_hand = 0.0
                for number, item in enumerate(pdata.COLUMN):
                    hand = hand_unit_cut(number, position)
                    total_hand += hand
                    if hand > 1000.0:
                        self.assertLessEqual(abs(units[item.code] - hand), HAND_TOLERANCE * hand, f"{item.code}: {units[item.code]!r} frente a {hand!r}")
                    else:
                        self.assertLessEqual(abs(units[item.code] - hand), HAND_TOLERANCE * 100000.0)
                self.assertLessEqual(abs(cumulative.total("cut_m3") - total_hand), TOTAL_TOLERANCE * total_hand)

    def test_the_cumulative_tonnes_are_the_densities_times_the_hand_volumes(self) -> None:
        for period in ("a1", "a4"):
            with self.subTest(advance=period):
                position = self.calibration.result("f1", period).position_m
                hand = sum(item.density_t_m3 * hand_unit_cut(number, position) for number, item in enumerate(pdata.COLUMN))
                total = [entry.row.value for entry in self.weighed.until(period).tonnage_rows
                         if entry.row.quantity == "total_t" and entry.row.domain == "A" and entry.row.bench is None][0]
                self.assertLessEqual(abs(total - hand), HAND_TOLERANCE * hand)


class SumEqualsDirectTest(_Case):
    """CE-022-05: Σ avances = directa a ≤ 10⁻⁹ y la 011 sigue igual (RF-022-22)."""

    magnitude = "t"
    column = True

    def test_the_sum_of_the_four_advances_is_the_direct_cubication(self) -> None:
        grid = self.job.grid
        sources = {}
        for name, values in (("partida", self.job.start), ("ultima", full(self.job, self.calibration, 3)), *((f"base_{code}", base) for code, base in self.job.bases.items())):
            path = self.folder / f"{name}.tif"
            writer.write_geotiff(gis.Raster(grid, np.asarray(values), fx.CRS, fx.VERTICAL), path, profile="project")
            sources[name] = surfaces.grid_source(path, name=name, crs=fx.CRS, vertical=fx.VERTICAL)
        profile = self.job.fronts[0].profile
        request = volumes.VolumeRequest("directa", surfaces.SurfaceRef(dataset="partida"), surfaces.SurfaceRef(dataset="ultima"),
                                        domains=volumes.DomainLayer("fases", "fase", (polygons.Polygon(1, "A", tuple(self.job.phases[0].polygons[0].rings)),)),
                                        slices=slices.Slices(profile.height_m, profile.anchor_m, None), column=self.job.column)
        last = None
        for last in volumes.volume_steps(request, {volumes.START: sources["partida"], volumes.FINAL: sources["ultima"], **{key: value for key, value in sources.items() if key.startswith("base_")}}):
            pass
        direct = last.result
        sums: dict[tuple[Any, ...], list[float]] = {}
        for item in self.found.tables:
            for entry in item.rows:
                row = entry.row
                if row.quantity in ("cut_m3", "volume_m3") and row.value is not None:
                    sums.setdefault((row.domain, row.bench_z0, row.bench_z1, row.unit, row.component, row.quantity), []).append(row.value)
        checked = 0
        for row in direct.rows:
            if row.quantity in ("cut_m3", "volume_m3") and row.value is not None:
                found = math.fsum(sums[(row.domain, row.bench_z0, row.bench_z1, row.unit, row.component, row.quantity)])
                self.assertLessEqual(abs(found - row.value), REL * max(abs(row.value), 1.0))
                checked += 1
        self.assertGreater(checked, 100)

    def test_the_011_table_keeps_its_nine_columns(self) -> None:
        self.assertEqual(len(table.COLUMN_NAMES), 9)
        self.assertEqual(figures.ADVANCE_COLUMN_NAMES[2:], table.COLUMN_NAMES)


if __name__ == "__main__":
    unittest.main()
