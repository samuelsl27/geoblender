# SPDX-License-Identifier: GPL-3.0-or-later
"""La capacidad y el déficit de los avances (spec 022, T18; HU-022-4; RF-022-20; plan 022 §5.4 A12, §5.7 P-12; ADR-0034; CE-022-06).

``reserves.advance_figures.capacity_report`` da, **por periodo y acumulado**, el estéril excavado (m³ in situ), su volumen esponjado (× el K de cada unidad estéril de la columna, el mismo
esponjado que la 011: ``reserves.tonnage``), la capacidad del relleno del hueco y de la escombrera declarados para ese periodo (``fill_capacity``: ``Σ peso × máx(0, S − partida)`` en su
huella, ``NaN`` = sin dato) y el déficit ``máx(0, esponjado acumulado − capacidad)``; y avisa (un hallazgo ``warning``, **nunca** un error) antes de componer las topografías. Las cuentas
son **a mano** con los oráculos de ``tests.support.plan_data`` (``waste_swollen_by_hand``, ``COLUMN``): una columna de ocho unidades de igual espesor con dos estériles, u2 (K 1,25) y u5 (K 1,30).

- CE-022-06: una escombrera con X m³ **menos** que el estéril esponjado da el aviso con déficit X m³ (≤ 10⁻⁹ relativo); un caso de ≈ 150.000 m³ de déficit en dos periodos;
- relleno y escombrera suman; sin declarar, capacidad 0 y aviso si hay estéril; con capacidad de sobra, déficit 0 y sin aviso; el acumulado de varios periodos;
- unidad suelta sin doble esponjado; K ausente (el estéril sin esponjar y el aviso de la 011, nunca un K supuesto); superficie con ``NaN`` fuera de la huella; el aviso no impide crear;
- determinismo bit a bit, entradas intactas (hash) y coherencia con ``tonnage`` para los mismos volúmenes.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import unittest
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import plan_data as pdata
from tests.support.package import import_geoblender

figures = import_geoblender("reserves.advance_figures")
compose = import_geoblender("reserves.advance_compose")
fronts = import_geoblender("reserves.advance_fronts")
model = import_geoblender("reserves.plan_model")
materials = import_geoblender("reserves.materials")
tonnage = import_geoblender("reserves.tonnage")
params_mod = import_geoblender("reserves.params")

CELL = case_data.CELL_M2
START = case_data.GROUND
SHAPE = (case_data.make_grid().nrows, case_data.make_grid().ncols)
UNITS = len(pdata.COLUMN)
REL = 1e-9


def column() -> Any:
    return case_data.make_column()


def params(**kwargs: Any) -> dict[str, float]:
    return case_data.make_params(**kwargs)


def waste_volumes(area_m2: float, depth_m: float) -> dict[str, float]:
    """Los m³ in situ de las dos unidades estériles (u2 y u5) de una excavación de ``depth_m`` sobre ``area_m2``: un octavo de la profundidad cada una."""
    return {"u2": area_m2 * depth_m / UNITS, "u5": area_m2 * depth_m / UNITS}


def useful_volumes(area_m2: float, depth_m: float) -> dict[str, float]:
    return {item.code: area_m2 * depth_m / UNITS for item in pdata.COLUMN if item.useful}


def swollen_by_hand(area_m2: float, depth_m: float) -> float:
    return area_m2 * pdata.waste_swollen_by_hand(depth_m)


def declared(rows: slice, cols: slice, height_m: float) -> np.ndarray:
    """Una superficie declarada: ``START + height_m`` en el bloque de celdas y ``NaN`` fuera (su huella)."""
    found = np.full(SHAPE, np.nan)
    found[rows, cols] = START + height_m
    return found


def start_plane() -> np.ndarray:
    return np.full(SHAPE, START)


def capacity_of(surface: np.ndarray) -> float:
    return figures.fill_capacity(surface, start_plane(), CELL)


def fill_cap(code: str, kind: str, period: str, value: float) -> Any:
    return figures.FillCapacity(code, code.upper(), kind, period, value)


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(np.ascontiguousarray(array, dtype=np.float64).tobytes())
    return sha.hexdigest()


def close(test: unittest.TestCase, found: float, expected: float, rel: float = REL) -> None:
    test.assertLessEqual(abs(found - expected), rel * max(abs(expected), 1.0), f"{found!r} no es {expected!r}")


class FillCapacityTest(unittest.TestCase):
    """RF-022-20: la capacidad de una superficie declarada, ``Σ peso × máx(0, S − partida)`` en su huella."""

    def test_a_block_is_cells_times_area_times_height(self) -> None:
        """Un bloque de 100 × 50 celdas de 0,25 m² a 8 m sobre la partida: 5.000 × 0,25 × 8 = 10.000 m³ (a mano)."""
        surface = declared(slice(0, 100), slice(0, 50), 8.0)
        close(self, capacity_of(surface), 5000 * 0.25 * 8.0)

    def test_nan_outside_the_footprint_and_without_start_data_counts_nothing(self) -> None:
        """RF-022-20: la superficie con ``NaN`` es sin dato (fuera de su huella no hay capacidad) y donde la partida no tiene dato tampoco; lo que está por debajo de la partida no resta."""
        surface = declared(slice(0, 10), slice(0, 10), 4.0)
        surface[0:5, 0:10] = START - 3.0  # 50 celdas por debajo de la partida: no restan
        start = start_plane()
        start[5:7, 0:10] = np.nan  # 20 celdas sin partida
        found = figures.fill_capacity(surface, start, CELL)
        close(self, found, (100 - 50 - 20) * CELL * 4.0)

    def test_infinite_values_are_no_data(self) -> None:
        surface = declared(slice(0, 4), slice(0, 4), 2.0)
        surface[0, 0] = np.inf
        close(self, capacity_of(surface), 15 * CELL * 2.0)

    def test_the_exact_cell_fraction_weights_the_capacity(self) -> None:
        """RF-022-20: con la fracción exacta de cada celda dentro de la huella (``polygons.weights``), la capacidad pesa cada celda: la mitad de las celdas a medias, la mitad de la capacidad."""
        surface = declared(slice(0, 10), slice(0, 10), 6.0)
        weights = np.zeros(SHAPE)
        weights[0:10, 0:10] = 0.5
        weights[0, 0] = 1.0
        close(self, figures.fill_capacity(surface, start_plane(), CELL, weights=weights), (99 * 0.5 + 1.0) * CELL * 6.0)
        weights[0:10, 0:10] = 0.0
        self.assertEqual(figures.fill_capacity(surface, start_plane(), CELL, weights=weights), 0.0)

    def test_a_surface_without_data_has_no_capacity(self) -> None:
        self.assertEqual(capacity_of(np.full(SHAPE, np.nan)), 0.0)

    def test_inputs_are_checked(self) -> None:
        """Una entrada que no es del programa: forma distinta, celda sin área o pesos fuera de [0, 1] son errores del programa."""
        surface = declared(slice(0, 3), slice(0, 3), 1.0)
        with self.assertRaises(ValueError):
            figures.fill_capacity(surface[:10], start_plane(), CELL)
        for cell in (0.0, -1.0, float("nan")):
            with self.assertRaises(ValueError):
                figures.fill_capacity(surface, start_plane(), cell)
        for bad in (-0.1, 1.5, np.nan):
            weights = np.ones(SHAPE)
            weights[0, 0] = bad
            with self.assertRaises(ValueError):
                figures.fill_capacity(surface, start_plane(), CELL, weights=weights)
        with self.assertRaises(ValueError):
            figures.fill_capacity(surface, start_plane(), CELL, weights=np.ones((2, 2)))

    def test_inputs_are_not_modified_and_the_result_is_deterministic(self) -> None:
        surface = declared(slice(0, 100), slice(0, 100), 3.3)
        start = start_plane()
        weights = np.full(SHAPE, 0.75)
        before = digest(surface, start, weights)
        first = figures.fill_capacity(surface, start, CELL, weights=weights)
        second = figures.fill_capacity(surface, start, CELL, weights=weights)
        self.assertEqual(first, second)
        self.assertEqual(digest(surface, start, weights), before)

    def test_read_only_inputs_are_fine(self) -> None:
        surface = declared(slice(0, 10), slice(0, 10), 2.0)
        start = start_plane()
        surface.flags.writeable = False
        start.flags.writeable = False
        close(self, figures.fill_capacity(surface, start, CELL), 100 * CELL * 2.0)


class DeficitTest(unittest.TestCase):
    """CE-022-06: el déficit es lo que le falta a la capacidad para el estéril esponjado, con su aviso."""

    def test_a_dump_with_x_cubic_metres_less_gives_the_deficit_x(self) -> None:
        """CE-022-06: 10.000 m² a 40 m de profundidad dan 127.500 m³ de estéril esponjado (a mano: 10.000 × 5 × (1,25 + 1,30)); una escombrera con **X = 17.500 m³ menos** (110.000 m³:
        una superficie de 5.000 m² a 22 m) da el aviso con déficit **17.500 m³** (≤ 10⁻⁹ relativo)."""
        swollen = swollen_by_hand(10000.0, 40.0)
        self.assertEqual(swollen, 127500.0)
        dump = declared(slice(0, 200), slice(0, 100), 22.0)
        self.assertEqual(capacity_of(dump), 110000.0)
        report = figures.capacity_report({"a1": waste_volumes(10000.0, 40.0)}, column(), params(), (fill_cap("e1", "dump", "a1", capacity_of(dump)),))
        item = report.periods[0]
        close(self, item.waste_swollen_m3, swollen)
        close(self, item.capacity_m3, 110000.0)
        close(self, item.deficit_m3, 17500.0)
        self.assertEqual(len(report.findings), 1)
        finding = report.findings[0]
        self.assertEqual((finding.code, finding.period, finding.severity), ("res.advance_capacity_deficit", "a1", "warning"))
        close(self, finding.values["value"], 17500.0)
        close(self, finding.values["waste"], swollen)
        close(self, finding.values["capacity"], 110000.0)
        close(self, finding.volume_m3, 17500.0)
        for language in ("es", "en"):
            text = finding.text(language)
            self.assertNotIn("?", text)
            self.assertIn("a1", text)

    def test_a_deficit_of_150_000_in_two_periods(self) -> None:
        """RF-022-20: tres periodos de 40.000 m² a 40 m (510.000 m³ esponjados cada uno, a mano); la escombrera del A1 sobra, la del A2 y la del A3 se quedan **150.000 m³** cortas del
        acumulado (1.020.000 y 1.530.000 m³): déficit 0, 150.000 y 150.000, y un aviso en cada uno de esos dos periodos."""
        volumes = {f"a{k}": waste_volumes(40000.0, 40.0) for k in (1, 2, 3)}
        per_period = swollen_by_hand(40000.0, 40.0)
        self.assertEqual(per_period, 510000.0)
        wanted = {"a1": 600000.0, "a2": 2 * per_period - 150000.0, "a3": 3 * per_period - 150000.0}
        surfaces = {code: declared(slice(0, 200), slice(0, 100), value / 5000.0) for code, value in wanted.items()}
        fills = tuple(fill_cap(f"e{code}", "dump", code, capacity_of(surface)) for code, surface in surfaces.items())
        report = figures.capacity_report(volumes, column(), params(), fills)
        self.assertEqual([item.period for item in report.periods], ["a1", "a2", "a3"])
        for item, expected in zip(report.periods, (0.0, 150000.0, 150000.0), strict=True):
            if expected:
                close(self, item.deficit_m3, expected)
            else:
                self.assertEqual(item.deficit_m3, 0.0)
        self.assertEqual([item.period for item in report.findings], ["a2", "a3"])
        for finding in report.findings:
            self.assertEqual(finding.code, "res.advance_capacity_deficit")
            close(self, finding.values["value"], 150000.0)
        close(self, report.periods[1].cum_waste_swollen_m3, 2 * per_period)
        close(self, report.periods[2].cum_waste_swollen_m3, 3 * per_period)

    def test_fill_and_dump_add_up(self) -> None:
        """El relleno del hueco y la escombrera declarados para un periodo suman su capacidad (y se dan por clase)."""
        fill = declared(slice(0, 100), slice(0, 100), 4.0)
        dump = declared(slice(120, 160), slice(0, 100), 10.0)
        fill_m3, dump_m3 = capacity_of(fill), capacity_of(dump)
        close(self, fill_m3, 10000 * CELL * 4.0)
        close(self, dump_m3, 4000 * CELL * 10.0)
        report = figures.capacity_report({"a1": waste_volumes(10000.0, 40.0)}, column(), params(),
                                         (fill_cap("r1", "fill", "a1", fill_m3), fill_cap("e1", "dump", "a1", dump_m3)))
        item = report.periods[0]
        close(self, item.capacity_m3, fill_m3 + dump_m3)
        close(self, item.fill_m3, fill_m3)
        close(self, item.dump_m3, dump_m3)
        self.assertTrue(item.declared)
        self.assertEqual([entry.fill for entry in item.fills], ["r1", "e1"])
        close(self, item.deficit_m3, swollen_by_hand(10000.0, 40.0) - fill_m3 - dump_m3)
        close(self, item.balance_m3, -item.deficit_m3)

    def test_without_a_declared_fill_or_dump_the_capacity_is_zero_with_a_warning(self) -> None:
        """Caso límite «Escombrera o relleno sin declarar»: capacidad 0 y, si hay estéril, aviso con el déficit (todo el estéril esponjado)."""
        report = figures.capacity_report({"a1": waste_volumes(10000.0, 40.0)}, column(), params(), ())
        item = report.periods[0]
        self.assertEqual((item.capacity_m3, item.fill_m3, item.dump_m3, item.declared), (0.0, 0.0, 0.0, False))
        close(self, item.deficit_m3, 127500.0)
        self.assertEqual([finding.code for finding in report.findings], ["res.advance_no_capacity"])
        close(self, report.findings[0].values["value"], 127500.0)
        self.assertEqual(report.findings[0].period, "a1")
        self.assertNotIn("?", report.findings[0].text())

    def test_without_waste_and_without_a_declaration_there_is_no_warning(self) -> None:
        report = figures.capacity_report({"a1": {"u2": 0.0, "u5": 0.0}, "a2": {}}, column(), params(), ())
        self.assertEqual(report.findings, ())
        for item in report.periods:
            self.assertEqual((item.waste_swollen_m3, item.capacity_m3, item.deficit_m3), (0.0, 0.0, 0.0))

    def test_more_capacity_than_waste_has_no_deficit_and_no_warning(self) -> None:
        """Capacidad > estéril esponjado: déficit 0, sin aviso, y la holgura es positiva."""
        report = figures.capacity_report({"a1": waste_volumes(10000.0, 40.0)}, column(), params(), (fill_cap("e1", "dump", "a1", 200000.0),))
        item = report.periods[0]
        self.assertEqual(item.deficit_m3, 0.0)
        close(self, item.balance_m3, 200000.0 - 127500.0)
        self.assertEqual(report.findings, ())

    def test_the_cumulative_waste_is_compared_with_the_capacity_declared_for_the_period(self) -> None:
        """A12 (T16: lo declarado para un periodo compone solo su MDT): el estéril esponjado **acumulado** hasta el periodo contra la capacidad de lo declarado **para ese periodo**; un
        periodo sin declarar tras uno declarado tiene capacidad 0 (cada periodo declara la forma completa) y avisa con todo el estéril acumulado."""
        volumes = {"a1": waste_volumes(10000.0, 40.0), "a2": waste_volumes(20000.0, 40.0), "a3": waste_volumes(10000.0, 40.0)}
        s1, s2, s3 = swollen_by_hand(10000.0, 40.0), swollen_by_hand(20000.0, 40.0), swollen_by_hand(10000.0, 40.0)
        fills = (fill_cap("e1", "dump", "a1", 130000.0), fill_cap("e2", "dump", "a2", 100000.0))
        report = figures.capacity_report(volumes, column(), params(), fills)
        a1, a2, a3 = report.periods
        close(self, a1.waste_swollen_m3, s1)
        close(self, a2.waste_swollen_m3, s2)
        close(self, a2.cum_waste_swollen_m3, s1 + s2)
        close(self, a3.cum_waste_swollen_m3, s1 + s2 + s3)
        close(self, a2.cum_waste_in_situ_m3, 2 * 10000 * 40.0 / UNITS + 2 * 20000 * 40.0 / UNITS)
        self.assertEqual(a1.deficit_m3, 0.0)
        close(self, a2.deficit_m3, s1 + s2 - 100000.0)
        self.assertEqual((a3.capacity_m3, a3.declared), (0.0, False))
        close(self, a3.deficit_m3, s1 + s2 + s3)
        self.assertEqual([(finding.code, finding.period) for finding in report.findings], [("res.advance_capacity_deficit", "a2"), ("res.advance_no_capacity", "a3")])
        close(self, report.findings[1].values["value"], s1 + s2 + s3)

    def test_a_declared_fill_with_zero_capacity_still_gives_the_deficit(self) -> None:
        report = figures.capacity_report({"a1": waste_volumes(1000.0, 8.0)}, column(), params(), (fill_cap("e1", "dump", "a1", 0.0),))
        self.assertEqual(report.findings[0].code, "res.advance_capacity_deficit")
        self.assertTrue(report.periods[0].declared)

    def test_period_names_are_shown_in_the_warning(self) -> None:
        report = figures.capacity_report({"a1": waste_volumes(1000.0, 8.0)}, column(), params(), (), period_names={"a1": "Avance 1"})
        self.assertIn("Avance 1", report.findings[0].text())
        self.assertEqual(report.findings[0].period, "a1")

    def test_the_warning_never_prevents_creating(self) -> None:
        """RF-022-20: el aviso es un hallazgo, no un error: no se lanza nada aunque falte mucho, y componer las topografías del plan con ese déficit funciona igual y no cambia con él."""
        case = case_data.make_case(magnitude="m3", production=100000.0, tolerance_pct=0.01)
        calibration = fronts.calibrate_plan(case.job)
        block = np.zeros(SHAPE, dtype=bool)
        block[0:50, 224:240] = True  # 8 × 25 m fuera de la ventana de los frentes
        dump = model.Fill("e1", "Escombrera", "dump", "a4", "Escombrera")
        values = np.where(block, case_data.GROUND + 10.0, np.nan)
        plan = dataclasses.replace(case.job.plan, fills=(dump,))
        job = dataclasses.replace(case.job, plan=plan, fills=(model.FillInput(dump.code, values),))
        capacities = figures.fill_capacities(job)
        self.assertEqual([(item.fill, item.kind, item.period) for item in capacities], [("e1", "dump", "a4")])
        close(self, capacities[0].capacity_m3, 200.0 * 10.0)  # 8 × 25 m a 10 m: la cuenta a mano de la T16
        self.assertEqual(capacities[0].name, "Escombrera")
        report = figures.capacity_report({f"a{k}": waste_volumes(10000.0, 40.0) for k in (1, 2, 3, 4)}, column(), params(), capacities)
        self.assertEqual([item.code for item in report.findings].count("res.advance_no_capacity"), 3)
        self.assertEqual(report.findings[-1].code, "res.advance_capacity_deficit")
        before = digest(job.start, values)
        composed = compose.compose(job, calibration)
        self.assertEqual(len(composed.periods), 4)
        close(self, {step.step: step for step in composed.periods[3].steps}["dump"].volume_m3, 2000.0, 1e-6)
        self.assertEqual(digest(job.start, values), before)
        self.assertEqual(figures.fill_capacities(job), capacities)


class SwellTest(unittest.TestCase):
    """RF-022-20, RF-011-16: el esponjado es el de la 011, por unidad estéril."""

    def test_the_swollen_waste_is_the_volume_times_the_k_of_each_unit(self) -> None:
        """u2 (K 1,25) y u5 (K 1,30): 3.000 y 2.000 m³ in situ dan 3.750 + 2.600 = 6.350 m³ esponjados (a mano)."""
        report = figures.capacity_report({"a1": {"u2": 3000.0, "u5": 2000.0}}, column(), params(), ())
        item = report.periods[0]
        close(self, item.waste_in_situ_m3, 5000.0)
        close(self, item.waste_swollen_m3, 6350.0)
        self.assertEqual(report.missing, ())

    def test_a_loose_unit_is_not_swollen_again(self) -> None:
        """Una unidad suelta (ya esponjada) no se esponja otra vez (``tonnage``): sus m³ son el esponjado y su in situ, ``V/K`` (1.000 / 1,25 = 800 m³); la otra, in situ, sí (1.000 × 1,30)."""
        units = tuple(dataclasses.replace(unit, state="loose") if unit.code == "u2" else unit for unit in column().units)
        loose = materials.MaterialColumn(units)
        report = figures.capacity_report({"a1": {"u2": 1000.0, "u5": 1000.0}}, loose, params(), ())
        item = report.periods[0]
        close(self, item.waste_swollen_m3, 1000.0 + 1300.0)
        close(self, item.waste_in_situ_m3, 800.0 + 1000.0)
        self.assertEqual(report.missing, ())

    def test_a_missing_k_leaves_that_unit_unswollen_with_the_011_warning(self) -> None:
        """Falta de K: el estéril de esa unidad sin esponjar (nunca un K supuesto), sin error, y el aviso de la 011 (``res.density_missing``) con la unidad y la clave del K."""
        without = {key: value for key, value in params().items() if key != params_mod.swell_key("u5")}
        report = figures.capacity_report({"a1": {"u2": 1000.0, "u5": 1000.0}, "a2": {"u2": 0.0, "u5": 500.0}}, column(), without, ())
        first, second = report.periods
        close(self, first.waste_swollen_m3, 1250.0 + 1000.0)
        close(self, first.waste_in_situ_m3, 2000.0)
        close(self, second.waste_swollen_m3, 500.0)
        close(self, second.cum_waste_swollen_m3, 2750.0)
        self.assertEqual([(item.unit, item.key) for item in report.missing], [("u5", params_mod.swell_key("u5"))])
        self.assertIn(params_mod.swell_key("u5"), report.missing[0].text())
        self.assertNotIn("?", report.missing[0].text())

    def test_a_loose_unit_without_k_is_not_swollen_and_has_no_in_situ_figure(self) -> None:
        units = tuple(dataclasses.replace(unit, state="loose") if unit.code == "u2" else unit for unit in column().units)
        without = {key: value for key, value in params().items() if key != params_mod.swell_key("u2")}
        report = figures.capacity_report({"a1": {"u2": 1000.0, "u5": 1000.0}}, materials.MaterialColumn(units), without, ())
        item = report.periods[0]
        close(self, item.waste_swollen_m3, 1000.0 + 1300.0)
        close(self, item.waste_in_situ_m3, 1000.0)  # el de u2 no se puede dar sin su K
        self.assertEqual([entry.unit for entry in report.missing], ["u2"])

    def test_changing_a_k_changes_only_the_swollen_waste_and_the_deficit(self) -> None:
        """P-8, P-12: un K más alto un 10 % esponja un 10 % más y deja el in situ y la capacidad como estaban."""
        volumes = {"a1": waste_volumes(10000.0, 40.0)}
        fills = (fill_cap("e1", "dump", "a1", 120000.0),)
        base = figures.capacity_report(volumes, column(), params(), fills).periods[0]
        more = figures.capacity_report(volumes, column(), params(swell_factor=1.1), fills).periods[0]
        close(self, more.waste_swollen_m3, base.waste_swollen_m3 * 1.1)
        self.assertEqual(more.waste_in_situ_m3, base.waste_in_situ_m3)
        self.assertEqual(more.capacity_m3, base.capacity_m3)
        close(self, more.deficit_m3, 127500.0 * 1.1 - 120000.0)

    def test_it_is_the_same_swelling_as_the_011_for_the_same_volumes(self) -> None:
        """Coherencia con ``tonnage``: para los mismos volúmenes, el esponjado de la columna (la suma de ``swell_m3`` de las filas estériles de la 011) es el del informe, bit a bit."""
        volumes = {"u2": 123456.789, "u5": 98765.4321}
        result = tonnage.tonnage([tonnage.UnitVolume(tonnage.ALL_DOMAINS, None, code, value) for code, value in volumes.items()], column(), params())
        expected = math.fsum(row.swell_m3 for row in result.rows if row.role == "waste")
        report = figures.capacity_report({"a1": volumes}, column(), params(), ())
        self.assertEqual(report.periods[0].waste_swollen_m3, expected)
        self.assertEqual(report.periods[0].waste_in_situ_m3, math.fsum(row.in_situ_m3 for row in result.rows if row.role == "waste"))


class RatioTest(unittest.TestCase):
    """RF-022-20, RF-011-18: la relación estéril/útil por periodo y acumulada, la de la 011."""

    def test_the_ratios_by_period_and_cumulative_are_the_hand_calculation(self) -> None:
        """Con el útil de los seis estratos útiles y el estéril de los dos: m³/m³ in situ, 2/6; t/t, las toneladas por la densidad de cada unidad (a mano); en el acumulado, la misma."""
        volumes = {"a1": waste_volumes(10000.0, 40.0), "a2": waste_volumes(20000.0, 24.0)}
        useful = {"a1": useful_volumes(10000.0, 40.0), "a2": useful_volumes(20000.0, 24.0)}
        report = figures.capacity_report(volumes, column(), params(), (), useful_in_situ_by_unit=useful)
        for item, (area, depth) in zip(report.periods, ((10000.0, 40.0), (20000.0, 24.0)), strict=True):
            waste_t = sum(area * depth / UNITS * unit.density_t_m3 for unit in pdata.COLUMN if not unit.useful)
            useful_t = sum(area * depth / UNITS * unit.density_t_m3 for unit in pdata.COLUMN if unit.useful)
            close(self, item.ratio_m3.value, 2.0 / 6.0)
            close(self, item.ratio_t.value, waste_t / useful_t)
        waste_t = sum(10000 * 40 / UNITS * u.density_t_m3 + 20000 * 24 / UNITS * u.density_t_m3 for u in pdata.COLUMN if not u.useful)
        useful_t = sum(10000 * 40 / UNITS * u.density_t_m3 + 20000 * 24 / UNITS * u.density_t_m3 for u in pdata.COLUMN if u.useful)
        last = report.periods[1]
        close(self, last.cum_ratio_m3.value, 2.0 / 6.0)
        close(self, last.cum_ratio_t.value, waste_t / useful_t)
        first = report.periods[0]
        self.assertEqual(first.cum_ratio_t, first.ratio_t)

    def test_the_ratio_is_the_one_of_the_011(self) -> None:
        volumes = {"a1": waste_volumes(10000.0, 40.0)}
        useful = {"a1": useful_volumes(10000.0, 40.0)}
        report = figures.capacity_report(volumes, column(), params(), (), useful_in_situ_by_unit=useful)
        merged = {**volumes["a1"], **useful["a1"]}
        order = [unit.code for unit in column().units]
        result = tonnage.tonnage([tonnage.UnitVolume(tonnage.ALL_DOMAINS, None, code, merged[code]) for code in order if code in merged], column(), params())
        self.assertEqual(report.periods[0].ratio_m3, result.total.ratio_m3)
        self.assertEqual(report.periods[0].ratio_t, result.total.ratio_t)

    def test_without_useful_material_there_is_no_number(self) -> None:
        """Sin material útil, «sin material útil» (nota de la 011) en lugar de un número; nunca NaN."""
        report = figures.capacity_report({"a1": waste_volumes(1000.0, 8.0)}, column(), params(), ())
        item = report.periods[0]
        self.assertEqual((item.ratio_m3.value, item.ratio_t.value), (None, None))
        self.assertEqual(item.ratio_m3.notes, (tonnage.NO_USEFUL,))

    def test_a_period_without_volumes_has_no_ratio_and_no_error(self) -> None:
        report = figures.capacity_report({"a1": {}}, column(), params(), ())
        self.assertEqual(report.periods[0].ratio_m3.value, None)


class ContractTest(unittest.TestCase):
    """Determinismo, entradas intactas y rechazos."""

    def test_it_is_deterministic_and_does_not_modify_its_inputs(self) -> None:
        volumes = {"a1": waste_volumes(10000.0, 40.0), "a2": waste_volumes(5000.0, 16.0)}
        useful = {"a1": useful_volumes(10000.0, 40.0)}
        resolved = params()
        fills = (fill_cap("e1", "dump", "a1", 100000.0), fill_cap("r1", "fill", "a2", 5000.0))
        snapshot = ({k: dict(v) for k, v in volumes.items()}, dict(useful["a1"]), dict(resolved), fills)
        first = figures.capacity_report(volumes, column(), resolved, fills, useful_in_situ_by_unit=useful)
        second = figures.capacity_report(volumes, column(), resolved, fills, useful_in_situ_by_unit=useful)
        self.assertEqual(first, second)
        self.assertEqual(repr(first), repr(second))
        self.assertEqual(({k: dict(v) for k, v in volumes.items()}, dict(useful["a1"]), dict(resolved), fills), snapshot)

    def test_the_period_order_is_the_one_of_the_input_and_period_is_found_by_code(self) -> None:
        report = figures.capacity_report({"b": waste_volumes(100.0, 8.0), "a": waste_volumes(100.0, 8.0)}, column(), params(), ())
        self.assertEqual([item.period for item in report.periods], ["b", "a"])
        self.assertEqual(report.period("a").period, "a")
        with self.assertRaises(KeyError):
            report.period("z")

    def test_program_errors(self) -> None:
        """Una unidad que no es de la columna, un estéril que es útil (y al revés), un volumen negativo o no finito, un relleno de un periodo que no hay o repetido y una capacidad negativa son errores del programa."""
        good = {"a1": waste_volumes(100.0, 8.0)}
        cases: list[tuple[Any, ...]] = [
            ({"a1": {"nope": 1.0}}, ()),
            ({"a1": {"u1": 1.0}}, ()),  # u1 es útil
            ({"a1": {"u2": -1.0}}, ()),
            ({"a1": {"u2": float("nan")}}, ()),
            ({"a1": {"u2": float("inf")}}, ()),
            (good, (fill_cap("e1", "dump", "zz", 1.0),)),
            (good, (fill_cap("e1", "dump", "a1", 1.0), fill_cap("e1", "dump", "a1", 2.0))),
        ]
        for bad in (-1.0, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                fill_cap("e1", "dump", "a1", bad)
        for volumes, fills in cases:
            with self.assertRaises(ValueError, msg=f"{volumes!r} {fills!r}"):
                figures.capacity_report(volumes, column(), params(), fills)
        with self.assertRaises(ValueError):
            figures.capacity_report(good, column(), params(), (), useful_in_situ_by_unit={"a1": {"u2": 1.0}})  # u2 es estéril
        with self.assertRaises(ValueError):
            figures.capacity_report(good, column(), params(), (), useful_in_situ_by_unit={"a9": {"u1": 1.0}})
        with self.assertRaises(ValueError):
            figures.FillCapacity("e1", "E", "wall", "a1", 1.0)

    def test_the_k_values_of_the_011_are_checked_like_the_011(self) -> None:
        bad = params()
        bad[params_mod.swell_key("u2")] = -1.0
        with self.assertRaises(ValueError):
            figures.capacity_report({"a1": waste_volumes(100.0, 8.0)}, column(), bad, ())


if __name__ == "__main__":
    unittest.main()
