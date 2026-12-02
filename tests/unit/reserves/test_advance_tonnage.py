# SPDX-License-Identifier: GPL-3.0-or-later
"""Las toneladas, el esponjado, el estéril × K, la capacidad y el déficit y las relaciones de un plan de avances (spec 022, T25; HU-022-5; RF-022-20, RF-022-22; plan 022 §5.2.3, §5.4 A11 y A12,
§5.7 P-8 y P-12; ADR-0034; CE-022-05, CE-022-06).

``res.advance_tonnage`` (el cálculo; la operación llega en la T33) parte de **los volúmenes in situ** de cada avance (las filas de ``res.advances``, sin K) y de la columna de materiales con sus
densidades y sus K (versión → proyecto, como la 011). Lo que se prueba:

- **contra la 011**: para los mismos volúmenes, el peso y el esponjado son los de ``tonnage.tonnage`` y ``table.tonnage_rows`` **bit a bit** (cualquier fila), y a mano (volumen × densidad, volumen × K);
- **cambiar un K cambia solo esto** (ADR-0034, P-8): los volúmenes de los avances, el hash de las excavaciones y la posición de cada frente (la calibración) no cambian; el esponjado, el estéril × K y el
  déficit, sí; las toneladas no (la densidad no cambia);
- **la separación**: ``cubicate`` ya no calcula toneladas ni guarda parámetros (las tablas de los avances no tienen K);
- el acumulado es la suma de los periodos; la relación estéril/útil a mano con la columna de ``plan_data`` (m³/m³ y t/t; sin material útil, «sin material útil»);
- una unidad compuesta (componentes y porcentajes) y una suelta sin esponjar otra vez; la falta de una densidad o de un K da el volumen sin toneladas (o sin esponjar) y el aviso de la 011, nunca un valor;
- la capacidad y el déficit son los de ``capacity_report`` (una sola función) y el aviso no impide nada;
- las cifras salen CALCULADO con ámbito de avance (y fase, unidad y componente) y las claves del plan; determinista bit a bit; las entradas no cambian; por pasos y cancelable.
"""

from __future__ import annotations

import dataclasses
import math
import time
import unittest
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from tests.support import advance_case as case_data
from tests.support import plan_data as pdata
from tests.support import res_fixtures as fx
from tests.support.core_fixtures import project_tmp
from tests.support.package import import_geoblender
from tests.support.timing import least_of

core_params = import_geoblender("core.params")
figures = import_geoblender("reserves.advance_figures")
tonnage_module = import_geoblender("reserves.advance_tonnage")
fronts = import_geoblender("reserves.advance_fronts")
model = import_geoblender("reserves.plan_model")
polygons = import_geoblender("reserves.polygons")
materials = import_geoblender("reserves.materials")
params_module = import_geoblender("reserves.params")
provenance = import_geoblender("reserves.provenance")
surfaces = import_geoblender("reserves.surfaces")
table = import_geoblender("reserves.table")
tonnage = import_geoblender("reserves.tonnage")

REL = 1e-9
PERIODS = ("a1", "a2", "a3", "a4")
USEFUL = [item for item in pdata.COLUMN if item.useful]
WASTE = [item for item in pdata.COLUMN if not item.useful]


def close(test: unittest.TestCase, found: float, wanted: float, *, floor: float = 1.0, what: str = "") -> None:
    test.assertLessEqual(abs(found - wanted), REL * max(abs(wanted), floor), f"{what}: {found!r} frente a {wanted!r}")


def make_job() -> Any:
    """Dos frentes al 50/50 (A y B) con la fase C, de nadie, entre las dos (como la T22)."""
    specs = [case_data.FrontSpec("f1", (case_data.rect_phase("A", 10.0, 40.0),), 50.0), case_data.FrontSpec("f2", (case_data.rect_phase("B", 70.0, 100.0),), 50.0)]
    case = case_data.make_multi_case(specs, production=100000.0)
    middle = model.PhaseDomain("C", (polygons.Polygon(3, "C", (case_data.absolute(pdata.rect_ring(40.0, 10.0, 70.0, 110.0)),)),), True)
    return dataclasses.replace(case.job, phases=(*case.job.phases, middle))


def volume_row(period: str, value: float, *, unit: str, domain: str = "*", front: str | None = None, bench: Any = None, component: str | None = None) -> Any:
    """Una fila ``volume_m3`` de un avance, como las que guarda ``res.advances`` (sin K ni densidad)."""
    label = front if front is not None else ("*" if domain == "*" else "—")
    return figures.AdvanceRow(period, label, table.row("volume_m3", value, domain=domain, unit=unit, bench=bench, component=component))


def key_of(row: Any) -> tuple[Any, ...]:
    return (row.domain, row.bench_z0, row.bench_z1, row.unit, row.component, row.quantity)


def find(item: Any, quantity: str, *, domain: str = "*", bench: Any = None, unit: str | None = None, component: str | None = None) -> Any:
    """La fila ``quantity`` de la tabla ``item`` (su fila de la 011 o la extra de la 022); ``None`` si no está."""
    low, high = (None, None) if bench is None else bench
    for entry in item.rows:
        row = entry.row
        if (row.quantity, row.domain, row.bench_z0, row.bench_z1, row.unit, row.component) == (quantity, domain, low, high, unit, component):
            return row
    return None


def by_hand_rows(period: str, volumes: dict[str, float], *, phases: Sequence[str] = ("A",)) -> list[Any]:
    """Las filas de volumen de un periodo: el total «*» y cada fase de ``phases`` (frente ``f1``) con los m³ por unidad de ``volumes``."""
    rows = [volume_row(period, value, unit=code) for code, value in volumes.items()]
    for phase in phases:
        rows += [volume_row(period, value, unit=code, domain=phase, front="f1") for code, value in volumes.items()]
    return rows


def hand_params(**kwargs: Any) -> dict[str, float]:
    return case_data.make_params(**kwargs)


def hand_column() -> Any:
    return case_data.make_column()


class _Shared:
    """El caso calibrado y cubicado de punta a punta (dos veces: con los K de ``plan_data`` y con todos un 20 % mayores), **una vez por módulo** (calibrar y cubicar cuestan segundos)."""

    folder: Any
    job: Any
    calibration: Any
    cubic: Any
    job_k: Any
    calibration_k: Any
    cubic_k: Any
    volumes: Any
    found: Any


SHARED = _Shared()
_CLEANUP: list[Any] = []


def setUpModule() -> None:
    manager = project_tmp("gb-022-t25-")
    SHARED.folder = manager.__enter__()
    _CLEANUP.append(manager)
    SHARED.job = make_job()
    SHARED.calibration = fronts.calibrate_plan(SHARED.job)
    out = SHARED.folder / "uno"
    out.mkdir()
    SHARED.cubic = figures.cubicate(SHARED.job, SHARED.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(out))
    SHARED.job_k = dataclasses.replace(SHARED.job, params=case_data.make_params(swell_factor=1.2))
    SHARED.calibration_k = fronts.calibrate_plan(SHARED.job_k)
    out_k = SHARED.folder / "dos"
    out_k.mkdir()
    SHARED.cubic_k = figures.cubicate(SHARED.job_k, SHARED.calibration_k, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(out_k))
    SHARED.volumes = tonnage_module.volume_rows(SHARED.cubic)
    SHARED.found = tonnage_module.advance_tonnage(SHARED.volumes, SHARED.job.column, SHARED.job.params, (), plan=SHARED.job.plan.code)


def tearDownModule() -> None:
    while _CLEANUP:
        _CLEANUP.pop().__exit__(None, None, None)


class _Pipeline(unittest.TestCase):
    """Los casos que usan el caso compartido."""

    @classmethod
    def setUpClass(cls) -> None:
        for name in ("folder", "job", "calibration", "cubic", "job_k", "calibration_k", "cubic_k", "volumes", "found"):
            setattr(cls, name, getattr(SHARED, name))

    def plain_rows(self, period: str) -> list[Any]:
        return [entry.row for entry in self.cubic.table(period).rows]


class Against011Test(_Pipeline):
    """RF-022-22: el peso y el esponjado de cada avance son los de la 011 para los mismos volúmenes, bit a bit."""

    def test_every_row_of_the_tonnage_is_the_011_bit_by_bit(self) -> None:
        """RF-022-22 (CE-022-05): ``tonnage.tonnage`` y ``table.tonnage_rows`` de los m³ por unidad de cada avance son las filas de ``res.advance_tonnage``, todas y en su orden."""
        count = 0
        for period in PERIODS:
            with self.subTest(advance=period):
                expected = table.tonnage_rows(tonnage.tonnage(table.unit_volumes(self.plain_rows(period)), self.job.column, self.job.params))
                found = tuple(entry.row for entry in self.found.table(period).tonnage_rows)
                self.assertEqual(found, expected)
                self.assertEqual(self.found.table(period).outputs.rows, expected)
                count += len(found)
        self.assertGreater(count, 400)  # fases × bancos × unidades, no solo los totales

    def test_the_tonnes_and_the_swelling_are_the_volume_times_the_density_and_the_k(self) -> None:
        """RF-022-22: a mano, cada unidad pesa volumen × densidad y se esponja volumen × K (una multiplicación: los mismos bits), en cada fase, banco y avance."""
        density = {item.code: item.density_t_m3 for item in pdata.COLUMN}
        swell = {item.code: item.swell for item in pdata.COLUMN}
        checked = 0
        for period in PERIODS:
            item = self.found.table(period)
            volume = {key_of(row)[:4]: row.value for row in self.plain_rows(period) if row.quantity == "volume_m3" and row.unit is not None and row.component is None}
            for entry in item.tonnage_rows:
                row = entry.row
                if row.unit is None or row.component is not None or row.quantity not in ("mass_t", "swell_m3"):
                    continue
                wanted = volume[(row.domain, row.bench_z0, row.bench_z1, row.unit)] * (density if row.quantity == "mass_t" else swell)[row.unit]
                self.assertEqual(row.value, wanted, f"{period} {key_of(row)}")
                checked += 1
        self.assertGreater(checked, 400)

    def test_the_useful_the_waste_and_the_ratios_are_the_011(self) -> None:
        """RF-022-22: lo útil y lo estéril (m³ in situ y t) y las relaciones estéril/útil (m³/m³ y t/t) de cada avance salen de las toneladas de la 011."""
        for period in PERIODS:
            with self.subTest(advance=period):
                item = self.found.table(period)
                total = item.outputs.result.total
                for quantity, wanted in (("useful_t", total.useful_t), ("waste_t", total.waste_t), ("useful_m3", total.useful_m3), ("waste_m3", total.waste_m3),
                                         ("waste_ratio_m3", total.ratio_m3.value), ("waste_ratio_t", total.ratio_t.value), ("total_t", total.total_t)):
                    self.assertEqual(find(item, quantity).value, wanted, quantity)
                close(self, total.ratio_t.value, total.waste_t / total.useful_t)
                close(self, total.ratio_m3.value, total.waste_m3 / total.useful_m3)
                for entry in item.rows:
                    self.assertEqual(entry.advance, period)
                    self.assertIn(entry.front, {"*", "f1", "f2", "—"})

    def test_the_front_of_each_row_is_the_one_of_its_phase(self) -> None:
        """RF-022-22 (P-11): las filas por fase llevan el frente de la fase (A → f1, B → f2, C y «fuera de los dominios», «—») y el total, «*»."""
        item = self.found.table("a1")
        seen: dict[str, set[str]] = defaultdict(set)
        for entry in item.rows:
            seen[entry.row.domain].add(entry.front)
        self.assertEqual(dict(seen), {"*": {"*"}, "A": {"f1"}, "B": {"f2"}, "C": {"—"}, "": {"—"}})


class ChangingAKTest(_Pipeline):
    """RF-022-22, ADR-0034, P-8: cambiar un K cambia solo ``res.advance_tonnage``; no las posiciones, ni los volúmenes, ni las excavaciones."""

    def test_the_calibration_the_volumes_and_the_excavations_do_not_depend_on_k(self) -> None:
        """P-8 y P-12: con todos los K un 20 % mayores, la posición de cada frente (calibración) y cada fila de volumen de cada avance son las mismas bit a bit, y el hash de cada excavación."""
        for period in PERIODS:
            for front in ("f1", "f2"):
                self.assertEqual(self.calibration_k.result(front, period).position_m, self.calibration.result(front, period).position_m, f"{front} {period}")
                self.assertEqual(self.calibration_k.result(front, period).reached, self.calibration.result(front, period).reached)
            self.assertEqual(self.cubic_k.table(period).rows, self.cubic.table(period).rows)
        for first, second in zip(self.cubic.grids, self.cubic_k.grids, strict=True):
            self.assertEqual(first.digest, second.digest)

    def test_only_the_swelling_the_waste_times_k_and_the_deficit_change(self) -> None:
        """ADR-0034: con los mismos volúmenes y otro K, las toneladas, lo útil y lo estéril in situ son idénticos; el esponjado de cada unidad, el estéril × K y el déficit crecen un 20 %."""
        other = tonnage_module.advance_tonnage(tonnage_module.volume_rows(self.cubic_k), self.job.column, self.job_k.params, (), plan="p")
        for period in PERIODS:
            first, second = self.found.table(period), other.table(period)
            for quantity in ("mass_t", "total_t", "useful_t", "waste_t", "useful_m3", "waste_m3", "volume_m3", "in_situ_m3", "waste_ratio_t", "waste_ratio_m3"):
                self.assertEqual([entry.row for entry in first.rows if entry.row.quantity == quantity], [entry.row for entry in second.rows if entry.row.quantity == quantity], quantity)
            swollen = [(entry.row, found.row) for entry, found in zip(first.rows, second.rows, strict=True) if entry.row.quantity in ("swell_m3", "waste_swollen_m3")]
            self.assertGreater(len(swollen), 40)
            for was, now in swollen:
                self.assertEqual(key_of(was), key_of(now))
                close(self, now.value, was.value * 1.2, floor=1e-12, what=str(key_of(was)))
            self.assertGreater(second.waste_swollen_m3, first.waste_swollen_m3)
            self.assertEqual(second.outputs.result.total.waste_t, first.outputs.result.total.waste_t)

    def test_the_same_volumes_with_another_k_need_no_new_cubication(self) -> None:
        """ADR-0034: ``advance_tonnage`` toma solo las filas de volumen: con las mismas filas y los K de la otra versión da lo mismo que cubicar de nuevo con ellos."""
        again = tonnage_module.advance_tonnage(self.volumes, self.job.column, self.job_k.params, (), plan="p")
        other = tonnage_module.advance_tonnage(tonnage_module.volume_rows(self.cubic_k), self.job.column, self.job_k.params, (), plan="p")
        self.assertEqual(again.rows(), other.rows())


class SeparationTest(unittest.TestCase):
    """P-12: ``cubicate`` da volúmenes; las toneladas y el esponjado son de ``advance_tonnage``."""

    def test_the_tables_of_the_advances_have_no_tonnes_and_no_parameters(self) -> None:
        """RF-022-22 (P-12, ADR-0034): ni ``AdvanceTable`` ni ``AdvanceFigures`` llevan toneladas ni parámetros (la densidad y el K): el reparto por volumen no los usa."""
        self.assertEqual([item.name for item in dataclasses.fields(figures.AdvanceTable)], ["advance", "rows", "volume", "warnings", "cumulative"])
        self.assertNotIn("params", [item.name for item in dataclasses.fields(figures.AdvanceFigures)])

    def test_the_cumulative_volumes_are_the_sum_of_the_advances(self) -> None:
        """RF-022-22: ``cumulate`` suma (``math.fsum``) lo aditivo de los periodos hasta el elegido, sin toneladas."""
        rows = [by_hand_rows("p1", {"u1": 10.0}), by_hand_rows("p2", {"u1": 5.5})]
        total = figures.cumulate(rows, "p2")
        self.assertEqual({entry.advance for entry in total}, {"p2"})
        self.assertEqual({entry.row.value for entry in total if entry.row.domain == "*"}, {15.5})


class CumulativeTest(_Pipeline):
    """RF-022-22: el acumulado es la suma de los periodos."""

    def test_the_cumulative_is_the_011_on_the_summed_volumes(self) -> None:
        """RF-022-22: el acumulado hasta cada periodo son las toneladas de la 011 sobre la suma (``math.fsum``) de los volúmenes de los periodos, bit a bit; el del último, la directa (T22)."""
        for index, period in enumerate(PERIODS):
            with self.subTest(until=period):
                sums: dict[tuple[Any, ...], list[float]] = defaultdict(list)
                template: dict[tuple[Any, ...], Any] = {}
                for before in PERIODS[:index + 1]:
                    for row in self.plain_rows(before):
                        if row.quantity == "volume_m3" and row.unit is not None and row.component is None and row.value is not None:
                            sums[key_of(row)].append(row.value)
                            template.setdefault(key_of(row), row)
                summed = [dataclasses.replace(template[key], value=math.fsum(values), note=None) for key, values in sums.items()]
                expected = table.tonnage_rows(tonnage.tonnage(table.unit_volumes(summed), self.job.column, self.job.params))
                found = tuple(entry.row for entry in self.found.until(period).tonnage_rows)
                self.assertEqual(len(found), len(expected))
                # las sumas son exactas (``math.fsum``), así que el orden de las filas no cambia ningún bit: se compara por clave
                self.assertTrue({key_of(row): row for row in found} == {key_of(row): row for row in expected}, "el acumulado no es la 011 sobre los volúmenes sumados")

    def test_the_cumulative_amounts_are_the_sum_of_the_periods(self) -> None:
        """RF-022-22: toneladas, esponjado, estéril × K, lo útil y lo estéril acumulados suman los de los periodos (≤ 10⁻⁹ relativo), en cada fila."""
        checked = 0
        kinds = ("mass_t", "swell_m3", "volume_m3", "useful_t", "waste_t", "useful_m3", "waste_m3", "total_t")
        index_of = {period: {key_of(entry.row): entry.row.value for entry in self.found.table(period).tonnage_rows if entry.row.quantity in kinds} for period in PERIODS}
        for index, period in enumerate(PERIODS):
            until = self.found.until(period)
            for entry in until.tonnage_rows:
                row = entry.row
                if row.value is None or row.quantity not in kinds:
                    continue
                parts = [index_of[before].get(key_of(row)) or 0.0 for before in PERIODS[:index + 1]]
                close(self, row.value, math.fsum(parts), what=f"{period} {key_of(row)}")
                checked += 1
            wanted = math.fsum(self.found.table(before).waste_swollen_m3 for before in PERIODS[:index + 1])
            close(self, until.waste_swollen_m3, wanted)
        self.assertGreater(checked, 1000)

    def test_the_cumulative_rows_are_marked_and_the_periodic_ones_are_not(self) -> None:
        """RF-022-22: las filas de un acumulado llevan el avance marcado (``cumulative_label``), para que ``res_atn_`` guarde las dos cosas sin confundirlas."""
        self.assertEqual(tonnage_module.cumulative_label("a2"), "Σa2")
        for entry in self.found.until("a2").rows:
            self.assertEqual(entry.advance, "Σa2")
        for entry in self.found.table("a2").rows:
            self.assertEqual(entry.advance, "a2")
        every = self.found.rows()
        self.assertEqual({entry.advance for entry in every}, {*PERIODS, *(f"Σ{code}" for code in PERIODS)})
        self.assertTrue(self.found.until("a4").cumulative and not self.found.table("a4").cumulative)

    def test_the_capacity_report_is_the_one_function(self) -> None:
        """RF-022-20: lo que se guarda es lo que da ``capacity_report`` para el mismo estéril (por periodo y acumulado)."""
        waste = {period: {item.code: next(row.value for row in self.plain_rows(period) if row.quantity == "volume_m3" and row.domain == "*" and row.bench is None and row.unit == item.code)
                          for item in WASTE} for period in PERIODS}
        useful = {period: {item.code: next(row.value for row in self.plain_rows(period) if row.quantity == "volume_m3" and row.domain == "*" and row.bench is None and row.unit == item.code)
                           for item in USEFUL} for period in PERIODS}
        report = figures.capacity_report(waste, self.job.column, self.job.params, (), useful_in_situ_by_unit=useful)
        for period in PERIODS:
            mine, theirs = self.found.capacity.period(period), report.period(period)
            self.assertEqual(mine, theirs)
            self.assertEqual(self.found.table(period).waste_swollen_m3, theirs.waste_swollen_m3)
            self.assertEqual(find(self.found.table(period), "waste_swollen_m3").value, theirs.waste_swollen_m3)
            self.assertEqual(find(self.found.table(period), "capacity_m3").value, 0.0)
            self.assertEqual(find(self.found.table(period), "deficit_m3").value, theirs.deficit_m3)
            self.assertEqual(self.found.until(period).waste_swollen_m3, theirs.cum_waste_swollen_m3)
        self.assertEqual(self.found.findings, report.findings)
        self.assertEqual({item.code for item in self.found.findings}, {"res.advance_no_capacity"})


class HandTest(unittest.TestCase):
    """RF-022-20, RF-022-22: la relación estéril/útil, el estéril × K y el acumulado con la columna de ocho unidades de ``plan_data``, a mano."""

    AREA = 10000.0

    @classmethod
    def setUpClass(cls) -> None:
        cls.column = hand_column()
        cls.params = hand_params()
        each = cls.AREA * 40.0 / len(pdata.COLUMN)  # 40 m de columna, un octavo cada unidad
        cls.volumes = {
            "p1": by_hand_rows("p1", {item.code: each for item in pdata.COLUMN}),
            "p2": by_hand_rows("p2", {item.code: 10000.0 for item in WASTE}),  # solo estéril: sin material útil
        }
        cls.found = tonnage_module.advance_tonnage(cls.volumes, cls.column, cls.params, ())
        cls.each = each

    def test_the_ratios_of_a_period_are_the_hand_ones(self) -> None:
        """RF-022-22: con un octavo de la columna por unidad, útil y estéril son 6 y 2 octavos: relación 1/3 en m³/m³ in situ y estéril t / útil t en t/t, a mano (≤ 10⁻⁹)."""
        item = self.found.table("p1")
        useful_t = sum(self.each * unit.density_t_m3 for unit in USEFUL)
        waste_t = sum(self.each * unit.density_t_m3 for unit in WASTE)
        close(self, find(item, "useful_t").value, useful_t)
        close(self, find(item, "waste_t").value, waste_t)
        close(self, find(item, "useful_m3").value, 6 * self.each)
        close(self, find(item, "waste_m3").value, 2 * self.each)
        close(self, find(item, "waste_ratio_m3").value, 2 / 6)
        close(self, find(item, "waste_ratio_t").value, waste_t / useful_t)
        for phase in ("A",):
            close(self, find(item, "waste_ratio_m3", domain=phase).value, 2 / 6)
            close(self, find(item, "waste_ratio_t", domain=phase).value, waste_t / useful_t)

    def test_the_swollen_waste_is_the_hand_one(self) -> None:
        """RF-022-20: el estéril × K de un periodo es el espesor de cada unidad estéril por su K (127.500 m³ con 10.000 m² a 40 m, T18), en el total y en la fase."""
        item = self.found.table("p1")
        wanted = self.AREA * pdata.waste_swollen_by_hand(40.0)
        self.assertEqual(wanted, 127500.0)
        close(self, item.waste_swollen_m3, wanted)
        close(self, find(item, "waste_swollen_m3").value, wanted)
        close(self, find(item, "waste_swollen_m3", domain="A").value, wanted)
        close(self, math.fsum(find(item, "swell_m3", unit=unit.code).value for unit in WASTE), wanted)

    def test_a_period_without_useful_material_has_no_ratio_and_the_cumulative_has(self) -> None:
        """RF-022-22: sin material útil no hay relación («sin material útil», nunca un número); el acumulado con el periodo anterior sí: 120.000 m³ de estéril sobre 300.000 de útil = 0,4, y 153.000 m³ esponjados."""
        item = self.found.table("p2")
        for quantity in ("waste_ratio_m3", "waste_ratio_t"):
            row = find(item, quantity)
            self.assertIsNone(row.value)
            self.assertEqual(row.notes, (tonnage.NO_USEFUL,))
        until = self.found.until("p2")
        close(self, find(until, "waste_ratio_m3").value, (2 * self.each + 20000.0) / (6 * self.each))
        close(self, until.waste_swollen_m3, 127500.0 + 10000.0 * 1.25 + 10000.0 * 1.30)

    def test_no_figure_is_not_a_number(self) -> None:
        """RF-022-22: ninguna fila ni cifra es NaN ni infinita (lo que no se puede dar es ``None`` con su nota)."""
        for item in self.found.rows():
            self.assertTrue(item.row.value is None or math.isfinite(item.row.value))
        for spec in self.found.figures():
            self.assertTrue(math.isfinite(spec.value), spec)


class CompoundAndLooseTest(unittest.TestCase):
    """RF-022-22: una unidad compuesta se reparte por sus porcentajes y una suelta no se esponja otra vez."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.column = materials.MaterialColumn((
            materials.Unit("acopio", "Acopio", "anthropic", "waste", "loose", surfaces.SurfaceRef(dataset="base_acopio"), surfaces.SurfaceRef(dataset="espesor_acopio")),
            materials.Unit("techo", "Techo", "natural", "waste", "in_situ", surfaces.SurfaceRef(dataset="base_techo")),
            materials.Unit("mezcla", "Mezcla", "compound", None, "in_situ", surfaces.SurfaceRef(dataset="base_mezcla"),
                           components=(materials.Component("caliza", "Caliza", "useful"), materials.Component("arcilla", "Arcilla", "waste"))),
            materials.Unit("muro", "Muro", "natural", "waste", "in_situ"),
        ))
        key = params_module
        cls.params = {key.density_key("techo"): 2.0, key.swell_key("techo"): 1.25, key.density_key("acopio"): 1.5, key.swell_key("acopio"): 1.5,
                      key.density_key("mezcla", "caliza"): 2.6, key.swell_key("mezcla", "caliza"): 1.6, key.density_key("mezcla", "arcilla"): 2.0,
                      key.swell_key("mezcla", "arcilla"): 1.3, key.percent_key("mezcla", "caliza"): 70.0, key.percent_key("mezcla", "arcilla"): 30.0,
                      key.density_key("muro"): 2.1, key.swell_key("muro"): 1.4}
        cls.volumes = {"p1": by_hand_rows("p1", {"techo": 500.0, "mezcla": 1000.0, "acopio": 800.0})}
        cls.found = tonnage_module.advance_tonnage(cls.volumes, cls.column, cls.params, ())
        cls.item = cls.found.table("p1")

    def test_the_compound_is_split_by_its_percentages(self) -> None:
        """RF-022-22 (RF-011-15): 1.000 m³ de la mezcla son 700 de caliza (útil) y 300 de arcilla (estéril), cada uno con su densidad y su K; la mezcla pesa lo que sus componentes."""
        close(self, find(self.item, "volume_m3", unit="mezcla", component="caliza").value, 700.0)
        close(self, find(self.item, "volume_m3", unit="mezcla", component="arcilla").value, 300.0)
        close(self, find(self.item, "mass_t", unit="mezcla", component="caliza").value, 700.0 * 2.6)
        close(self, find(self.item, "mass_t", unit="mezcla", component="arcilla").value, 300.0 * 2.0)
        close(self, find(self.item, "swell_m3", unit="mezcla", component="arcilla").value, 300.0 * 1.3)
        close(self, find(self.item, "mass_t", unit="mezcla").value, 700.0 * 2.6 + 300.0 * 2.0)
        close(self, find(self.item, "useful_m3").value, 700.0)

    def test_the_loose_unit_is_not_swollen_twice(self) -> None:
        """RF-022-20, RF-022-22: los 800 m³ sueltos del acopio ya están esponjados (800 m³ y 800 / 1,5 in situ) y pesan 800 × ρ / K; el estéril × K suma lo suelto tal cual."""
        self.assertIsNone(find(self.item, "swell_m3", unit="acopio"))
        close(self, find(self.item, "in_situ_m3", unit="acopio").value, 800.0 / 1.5)
        close(self, find(self.item, "mass_t", unit="acopio").value, 800.0 * 1.5 / 1.5)
        wanted = 500.0 * 1.25 + 300.0 * 1.3 + 800.0
        close(self, self.item.waste_swollen_m3, wanted)
        close(self, find(self.item, "waste_swollen_m3").value, wanted)
        close(self, find(self.item, "waste_ratio_m3").value, (500.0 + 300.0 + 800.0 / 1.5) / 700.0)

    def test_the_compound_gives_its_components_to_the_figures(self) -> None:
        """RF-022-22: las cifras de la mezcla salen por componente (ámbito de avance, unidad y componente)."""
        scopes = [spec.scope for spec in self.found.figures() if spec.key == "res.unit_t" and spec.scope.get("component") == "caliza" and "advance" in spec.scope]
        self.assertEqual(scopes, [{"advance": "p1", "unit": "mezcla", "component": "caliza"}])

    def test_percentages_that_do_not_add_up_are_rejected_by_the_011(self) -> None:
        """RF-022-22: unos porcentajes que no suman 100 son el rechazo de la 011 (``res.percent_sum``), no un cálculo."""
        bad = {**self.params, params_module.percent_key("mezcla", "arcilla"): 20.0}
        with self.assertRaises(Exception) as raised:
            tonnage_module.advance_tonnage(self.volumes, self.column, bad, ())
        self.assertEqual(getattr(raised.exception, "code", None), "res.percent_sum")


class MissingParametersTest(unittest.TestCase):
    """RF-022-22 (RF-011-17): sin densidad o sin K no se inventa nada: volumen sin toneladas (o sin esponjar) y el aviso de la 011."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.column = hand_column()
        full = hand_params()
        cls.no_density = {key: value for key, value in full.items() if key != params_module.density_key("u3")}
        cls.no_swell = {key: value for key, value in full.items() if key != params_module.swell_key("u5")}
        cls.volumes = {"p1": by_hand_rows("p1", {item.code: 5000.0 for item in pdata.COLUMN})}

    def test_a_unit_without_density_has_volume_and_no_tonnes(self) -> None:
        """RF-022-22: la unidad sin densidad conserva su volumen, no tiene toneladas (nota «sin densidad»), el total de toneladas no se da y el aviso de la 011 nombra la clave."""
        found = tonnage_module.advance_tonnage(self.volumes, self.column, self.no_density, ())
        item = found.table("p1")
        self.assertEqual(find(item, "volume_m3", unit="u3").value, 5000.0)
        row = find(item, "mass_t", unit="u3")
        self.assertIsNone(row.value)
        self.assertIn(tonnage.NO_DENSITY, row.notes)
        self.assertIsNone(find(item, "total_t").value)
        notices = [(notice.code, notice.values["value"]) for notice in found.warnings]
        self.assertIn(("res.density_missing", params_module.density_key("u3")), notices)
        self.assertEqual(find(item, "swell_m3", unit="u3").value, 5000.0 * 1.2)  # lo que sí tiene (su K) sigue

    def test_a_waste_unit_without_k_is_not_swollen_and_says_so(self) -> None:
        """RF-022-20 (T18): sin el K de u5 su estéril sale sin esponjar (nunca un K supuesto), la fila lo dice (nota «sin K») y el aviso nombra la clave del K; sus toneladas siguen."""
        found = tonnage_module.advance_tonnage(self.volumes, self.column, self.no_swell, ())
        item = found.table("p1")
        self.assertIsNone(find(item, "swell_m3", unit="u5").value)
        self.assertIn(tonnage.NO_SWELL, find(item, "swell_m3", unit="u5").notes)
        self.assertEqual(find(item, "mass_t", unit="u5").value, 5000.0 * 1.9)
        close(self, item.waste_swollen_m3, 5000.0 * 1.25 + 5000.0)
        self.assertIn(tonnage.NO_SWELL, find(item, "waste_swollen_m3").notes)
        notices = [(notice.code, notice.values["value"]) for notice in found.warnings]
        self.assertIn(("res.density_missing", params_module.swell_key("u5")), notices)
        self.assertEqual(len(notices), len(set(notices)))  # sin repetir

    def test_nothing_missing_nothing_warned(self) -> None:
        """RF-022-22: con todos los parámetros no hay ningún aviso ni nota."""
        found = tonnage_module.advance_tonnage(self.volumes, self.column, hand_params(), ())
        self.assertEqual(found.warnings, ())
        self.assertNotIn(tonnage.NO_SWELL, find(found.table("p1"), "waste_swollen_m3").notes)


class CapacityTest(unittest.TestCase):
    """RF-022-20: la capacidad y el déficit por periodo son los de ``capacity_report``; el aviso no impide nada."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.column = hand_column()
        cls.params = hand_params()
        cls.each = 100000.0
        cls.periods = ("p1", "p2", "p3")
        cls.volumes = {period: by_hand_rows(period, {"u2": cls.each, "u5": cls.each, "u1": 50000.0}) for period in cls.periods}
        cls.fills = (figures.FillCapacity("d2", "Escombrera 2", "dump", "p2", 400000.0), figures.FillCapacity("d3", "Escombrera 3", "dump", "p3", 700000.0),
                     figures.FillCapacity("r3", "Relleno 3", "fill", "p3", 0.0))
        cls.found = tonnage_module.advance_tonnage(cls.volumes, cls.column, cls.params, cls.fills, plan="p", period_names={"p1": "Año 1", "p2": "Año 2", "p3": "Año 3"})

    def test_the_capacity_the_deficit_and_the_warnings_are_the_capacity_report(self) -> None:
        """RF-022-20 (CE-022-06): el déficit de cada periodo es ``máx(0, esponjado acumulado − capacidad)`` y es el de ``capacity_report`` llamada aparte con el mismo estéril: 0, 110.000 y 65.000 m³."""
        waste = {period: {"u2": self.each, "u5": self.each} for period in self.periods}
        useful = {period: {"u1": 50000.0} for period in self.periods}
        report = figures.capacity_report(waste, self.column, self.params, self.fills, useful_in_situ_by_unit=useful, period_names={"p1": "Año 1", "p2": "Año 2", "p3": "Año 3"})
        swollen = self.each * 1.25 + self.each * 1.30
        for number, period in enumerate(self.periods, start=1):
            mine = self.found.capacity.period(period)
            self.assertEqual(mine, report.period(period))
            close(self, mine.cum_waste_swollen_m3, number * swollen)
            self.assertEqual(find(self.found.table(period), "capacity_m3").value, mine.capacity_m3)
            self.assertEqual(find(self.found.table(period), "deficit_m3").value, mine.deficit_m3)
        close(self, self.found.capacity.period("p1").deficit_m3, 255000.0)
        close(self, self.found.capacity.period("p2").deficit_m3, 2 * swollen - 400000.0)
        close(self, self.found.capacity.period("p3").deficit_m3, 3 * swollen - 700000.0)
        self.assertEqual(self.found.findings, report.findings)
        self.assertEqual([item.code for item in self.found.findings], ["res.advance_no_capacity", "res.advance_capacity_deficit", "res.advance_capacity_deficit"])
        self.assertEqual(self.found.capacity.period("p3").capacity_m3, 700000.0)

    def test_the_warning_does_not_stop_the_calculation(self) -> None:
        """RF-022-20: con déficit se calcula todo igual (toneladas, esponjado, relaciones): el aviso es un hallazgo, no un error."""
        for period in self.periods:
            item = self.found.table(period)
            self.assertGreater(find(item, "total_t").value, 0.0)
            self.assertGreater(find(item, "deficit_m3").value, 0.0)

    def test_without_waste_there_is_no_warning(self) -> None:
        """RF-022-20: sin estéril no hay aviso (capacidad 0 y déficit 0)."""
        found = tonnage_module.advance_tonnage({"p1": by_hand_rows("p1", {"u1": 100.0})}, self.column, self.params, ())
        self.assertEqual(found.findings, ())
        self.assertEqual(find(found.table("p1"), "deficit_m3").value, 0.0)


class FiguresTest(unittest.TestCase):
    """RF-022-20, RF-022-22: las cifras salen CALCULADO con ámbito de avance y las claves de la operación."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.column = hand_column()
        cls.params = hand_params()
        cls.volumes = {"p1": by_hand_rows("p1", {item.code: 5000.0 for item in pdata.COLUMN}), "p2": by_hand_rows("p2", {item.code: 2000.0 for item in pdata.COLUMN})}
        cls.fills = (figures.FillCapacity("d1", "Escombrera", "dump", "p1", 1000.0),)
        cls.found = tonnage_module.advance_tonnage(cls.volumes, cls.column, cls.params, cls.fills)
        cls.specs = cls.found.figures()

    def test_the_keys_and_the_units_are_the_registered_ones(self) -> None:
        """RF-022-22: cada cifra tiene la clave y la unidad de su ``FigureDef`` (``FIGURES`` y ``PLAN_FIGURES``), es CALCULADO y finita."""
        defs = {item.key: item for item in (*provenance.FIGURES, *provenance.PLAN_FIGURES)}
        for spec in self.specs:
            self.assertIn(spec.key, defs)
            self.assertEqual(spec.unit, defs[spec.key].unit, spec.key)
            self.assertEqual(spec.kind, core_params.ParamKind.CALCULADO)
            self.assertTrue(math.isfinite(spec.value))
        keys = {spec.key for spec in self.specs}
        for wanted in ("res.unit_t", "res.unit_swell_m3", "res.useful_t", "res.waste_swollen_m3", "res.capacity_m3", "res.deficit_m3", "res.waste_ratio_m3", "res.waste_ratio_t"):
            self.assertIn(wanted, keys)

    def test_the_scope_is_the_advance_and_then_the_phase_the_unit_and_the_component(self) -> None:
        """RF-022-22: el ámbito es el avance (``advance``; el acumulado, ``until``) y, según la cifra, la fase (``phase``), la unidad y el componente; ninguna lleva la cubicación de la 011."""
        for spec in self.specs:
            self.assertNotIn("cubication", spec.scope)
            self.assertNotIn("domain", spec.scope)
            self.assertTrue(("advance" in spec.scope) != ("until" in spec.scope), spec)
        phases = {spec.scope["phase"] for spec in self.specs if "phase" in spec.scope}
        self.assertEqual(phases, {"A"})
        units = [spec for spec in self.specs if spec.key == "res.unit_t" and spec.scope.get("advance") == "p1"]
        self.assertEqual({spec.scope["unit"] for spec in units}, {item.code for item in pdata.COLUMN})

    def test_the_figures_are_the_numbers_of_the_rows(self) -> None:
        """RF-022-22: una sola cifra: la de cada total sale del mismo número que su fila (el esponjado del estéril, la capacidad, el déficit y las relaciones)."""
        for period in ("p1", "p2"):
            item = self.found.table(period)
            for key, quantity in (("res.waste_swollen_m3", "waste_swollen_m3"), ("res.capacity_m3", "capacity_m3"), ("res.deficit_m3", "deficit_m3"),
                                  ("res.waste_ratio_m3", "waste_ratio_m3"), ("res.waste_ratio_t", "waste_ratio_t"), ("res.useful_t", "useful_t")):
                specs = [spec.value for spec in self.specs if spec.key == key and spec.scope == {"advance": period}]
                self.assertEqual(specs, [find(item, quantity).value], key)
        until = [spec.value for spec in self.specs if spec.key == "res.waste_swollen_m3" and spec.scope == {"until": "p2"}]
        self.assertEqual(until, [self.found.until("p2").waste_swollen_m3])

    def test_the_figures_are_deterministic(self) -> None:
        """RF-022-22: mismas entradas, mismas cifras y mismas filas, bit a bit."""
        again = tonnage_module.advance_tonnage(self.volumes, self.column, self.params, self.fills)
        self.assertEqual(again.figures(), self.specs)
        self.assertEqual(again.rows(), self.found.rows())
        self.assertEqual(again.warnings, self.found.warnings)


class StepsAndInputsTest(unittest.TestCase):
    """RF-022-22: por pasos y cancelable; las entradas no cambian; los rechazos nombran lo que falla."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.column = hand_column()
        cls.params = hand_params()
        cls.volumes = {f"p{number}": by_hand_rows(f"p{number}", {item.code: 1000.0 * number for item in pdata.COLUMN}, phases=("A", "B")) for number in range(1, 6)}

    def test_the_steps_are_short_and_the_last_has_the_result(self) -> None:
        """RF-022-22: pasos de ≤ 0,2 s (RNF-022-05) y el último lleva el resultado, el mismo que el de una vez."""
        self.assertGreater(len(list(tonnage_module.advance_tonnage_steps(self.volumes, self.column, self.params, (), budget_s=1e-9))), 20)  # con un presupuesto mínimo, un paso por unidad
        kept: list[Any] = []

        def measure() -> float:
            last = None
            count, longest, tick = 0, 0.0, time.perf_counter()
            for last in tonnage_module.advance_tonnage_steps(self.volumes, self.column, self.params, ()):
                now = time.perf_counter()
                longest, tick, count = max(longest, now - tick), now, count + 1
            kept[:] = [last, count]
            return longest

        self.assertLessEqual(least_of(measure, 0.2, max_attempts=5), 0.2)  # el techo no cambia: con carga ajena a ratos se mide otra vez
        last, count = kept
        self.assertGreaterEqual(count, 1)
        assert last is not None
        self.assertIsInstance(last.result, tonnage_module.AdvanceTonnage)
        self.assertEqual(last.result.rows(), tonnage_module.advance_tonnage(self.volumes, self.column, self.params, ()).rows())

    def test_closing_in_the_middle_leaves_nothing_and_the_next_pass_is_whole(self) -> None:
        """RF-022-22 (RF-022-29): cerrar el generador tras 1, 2 y 3 pasos no deja nada (no se escribe nada) y la pasada siguiente es entera y da lo mismo."""
        whole = tonnage_module.advance_tonnage(self.volumes, self.column, self.params, ())
        for stop in (1, 2, 3):
            steps = tonnage_module.advance_tonnage_steps(self.volumes, self.column, self.params, (), budget_s=1e-9)
            for _ in range(stop):
                next(steps)
            steps.close()
            self.assertEqual(tonnage_module.advance_tonnage(self.volumes, self.column, self.params, ()).rows(), whole.rows())

    def test_no_input_changes(self) -> None:
        """RF-022-22: ni las filas de volumen, ni los parámetros, ni la columna, ni las capacidades cambian."""
        volumes = {period: tuple(rows) for period, rows in self.volumes.items()}
        params = dict(self.params)
        column = self.column
        fills = (figures.FillCapacity("d1", "E", "dump", "p2", 5.0),)
        tonnage_module.advance_tonnage(self.volumes, column, self.params, fills)
        self.assertEqual({period: tuple(rows) for period, rows in self.volumes.items()}, volumes)
        self.assertEqual(self.params, params)
        self.assertIs(self.column, column)
        self.assertEqual(fills, (figures.FillCapacity("d1", "E", "dump", "p2", 5.0),))

    def test_rejections_name_what_fails(self) -> None:
        """RF-022-22: una unidad que no es de la columna, una fila de otro avance, algo que no es una fila, un relleno de un periodo que no hay y un presupuesto no válido son errores del programa."""
        with self.assertRaises(ValueError):
            tonnage_module.advance_tonnage({"p1": [volume_row("p1", 1.0, unit="zzz")]}, self.column, self.params, ())
        with self.assertRaises(ValueError):
            tonnage_module.advance_tonnage({"p1": [volume_row("p2", 1.0, unit="u1")]}, self.column, self.params, ())
        with self.assertRaises(TypeError):
            tonnage_module.advance_tonnage({"p1": ["no soy una fila"]}, self.column, self.params, ())
        with self.assertRaises(ValueError):
            tonnage_module.advance_tonnage({"p1": [volume_row("p1", 1.0, unit="u1")]}, self.column, self.params, (figures.FillCapacity("d", "D", "dump", "p9", 1.0),))
        with self.assertRaises(ValueError):
            tonnage_module.advance_tonnage_steps(self.volumes, self.column, self.params, (), budget_s=0.0)

    def test_a_plan_without_periods_has_nothing(self) -> None:
        """RF-022-22: sin periodos (ningún frente tiene qué excavar), ni filas, ni cifras, ni avisos."""
        found = tonnage_module.advance_tonnage({}, self.column, self.params, ())
        self.assertEqual((found.periods, found.cumulative_tables, found.rows(), found.figures(), found.warnings, found.findings), ((), (), (), (), (), ()))


if __name__ == "__main__":
    unittest.main()
