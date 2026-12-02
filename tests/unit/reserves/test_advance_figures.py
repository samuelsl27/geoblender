# SPDX-License-Identifier: GPL-3.0-or-later
"""Cubicar cada avance con la 011 (spec 022, T22; HU-022-5; RF-022-22; plan 022 §5.4 A11, §5.7 P-11 y P-12, §2.1; ADR-0034; CE-022-05, parte «Σ avances = directa»).

Sobre la capa horizontal homogénea de ``tests.support.advance_case`` con **dos frentes** al 50/50 (las fases A, de 30 × 100 m, y B, de 30 × 100 m), una tercera fase C entre las dos
que **ningún frente excava** (celdas de 0,5 m, UTM, ocho unidades en t, cuatro periodos). El oráculo es la propia 011, llamada **sin** el envoltorio: ``volumes.volume_steps`` con las
mismas superficies que la prueba escribe por su cuenta (partida, ``E[k − 1]`` y ``E[k]`` en toda la rejilla con ``NaN`` fuera de la ventana):

- **Σ avances = directa** (CE-022-05): la suma de los avances, fase por fase, banco por banco y unidad por unidad, es la cubicación directa de la partida a la última excavación a ≤ 10⁻⁹
  relativo (m³ y toneladas): el desmonte entre excavaciones es aditivo (ADR-0034);
- **cada reparto cuadra con su total** (fases, bancos, unidades, frentes, y las toneladas con lo útil y lo estéril) a ≤ 10⁻⁹ relativo;
- la tabla de cada avance es la de una ``volume_steps`` independiente entre las mismas dos superficies, bit a bit; lleva las columnas ``avance`` y ``frente`` (P-11: la fase pertenece a lo
  sumo a un frente; la que no tiene, «—») **sin** añadir una dimensión al ``Row`` de la 011;
- una fase en más de un frente se rechaza nombrando la fase y los frentes; una celda de la ventana sin dato no cuenta;
- por pasos de ≤ 0,05 s y cancelable: cerrar a mitad borra los temporales y al terminar quedan solo las excavaciones, con su hash (que es el de su lector); determinista bit a bit; las
  entradas no cambian.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import time
import unittest
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import plan_data as pdata
from tests.support import res_fixtures as fx
from tests.support.core_fixtures import project_tmp
from tests.support.package import import_geoblender
from tests.support.timing import least_of

figures = import_geoblender("reserves.advance_figures")
tonnage_module = import_geoblender("reserves.advance_tonnage")
fronts = import_geoblender("reserves.advance_fronts")
model = import_geoblender("reserves.plan_model")
volumes = import_geoblender("reserves.volumes")
surfaces = import_geoblender("reserves.surfaces")
polygons = import_geoblender("reserves.polygons")
slices = import_geoblender("reserves.slices")
table = import_geoblender("reserves.table")
res_messages = import_geoblender("reserves.messages")
gis = import_geoblender("gis")
writer = import_geoblender("gis.geotiff.writer")
gis_reader = import_geoblender("gis.geotiff.reader")
gis_content = import_geoblender("gis.content")
datasets_model = import_geoblender("core.datasets.model")
readers = import_geoblender("core.content.readers")

REL = 1e-9
ADDITIVE_TONNAGE = ("volume_m3", "in_situ_m3", "swell_m3", "mass_t", "total_t", "useful_m3", "waste_m3", "useful_t", "waste_t")
PERIODS = ("a1", "a2", "a3", "a4")


def bits(values: np.ndarray) -> bytes:
    return np.ascontiguousarray(values, dtype=np.float64).tobytes()


def key_of(row: Any) -> tuple[Any, ...]:
    return (row.domain, row.bench_z0, row.bench_z1, row.unit, row.component, row.quantity)


def close(test: unittest.TestCase, found: float, wanted: float, *, floor: float = 1.0, what: str = "") -> None:
    """``found`` es ``wanted`` con error relativo ≤ 10⁻⁹ (con un suelo de ``floor`` en el denominador: lo que vale menos de un m³ se mide en m³)."""
    test.assertLessEqual(abs(found - wanted), REL * max(abs(wanted), floor), f"{what}: {found!r} frente a {wanted!r}")


def make_case() -> Any:
    """Dos frentes al 50/50 (A y B) y la fase C, de nadie, entre las dos."""
    specs = [case_data.FrontSpec("f1", (case_data.rect_phase("A", 10.0, 40.0),), 50.0), case_data.FrontSpec("f2", (case_data.rect_phase("B", 70.0, 100.0),), 50.0)]
    case = case_data.make_multi_case(specs, production=100000.0)
    middle = model.PhaseDomain("C", (polygons.Polygon(3, "C", (case_data.absolute(pdata.rect_ring(40.0, 10.0, 70.0, 110.0)),)),), True)
    return dataclasses.replace(case.job, phases=(*case.job.phases, middle))


def full(job: Any, calibration: Any, index: int) -> np.ndarray:
    """La excavación del periodo ``index`` en toda la rejilla, con ``NaN`` fuera de la ventana (armada aquí, sin el código que se prueba)."""
    found = np.full(job.grid.shape, np.nan)
    rows, cols = calibration.window
    found[rows, cols] = calibration.excavations[index]
    return found


def write(path: Path, grid: Any, values: np.ndarray) -> Any:
    writer.write_geotiff(gis.Raster(grid, values, fx.CRS, fx.VERTICAL), path, profile="project")
    return surfaces.grid_source(path, name=path.stem, crs=fx.CRS, vertical=fx.VERTICAL)


def domain_layer(job: Any) -> Any:
    """Las fases como dominios, armadas aquí a mano (una capa, un polígono por parte)."""
    parts = []
    for phase in job.phases:
        for polygon in phase.polygons:
            parts.append(polygons.Polygon(len(parts) + 1, phase.name, tuple(polygon.rings)))
    return volumes.DomainLayer("fases", "fase", tuple(parts))


def oracle_request(job: Any, name: str, start: str, final: str) -> Any:
    profile = job.fronts[0].profile
    return volumes.VolumeRequest(name, surfaces.SurfaceRef(dataset=start), surfaces.SurfaceRef(dataset=final), domains=domain_layer(job),
                                 slices=slices.Slices(profile.height_m, profile.anchor_m, None), column=job.column,
                                 min_thickness_m=job.min_thickness_m, presence_m=job.presence_m)


def drain(steps: Iterable[Any]) -> Any:
    last = None
    for last in steps:
        pass
    return last.result


class _Cubicated(unittest.TestCase):
    """El caso calibrado y cubicado una vez por clase, con el oráculo de la 011 aparte."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = cls.enterClassContext(project_tmp("gb-022-t22-"))
        cls.job = make_case()
        cls.calibration = fronts.calibrate_plan(cls.job)
        cls.out = cls.folder / "out"
        cls.out.mkdir()
        cls.result = figures.cubicate(cls.job, cls.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(cls.out))
        # T25 (P-12): las toneladas ya no las da la cubicación sino ``advance_tonnage``, desde las mismas filas de volumen
        cls.weighed = tonnage_module.advance_tonnage(tonnage_module.volume_rows(cls.result), cls.job.column, cls.job.params, (), plan=cls.job.plan.code)
        cls.oracle_dir = cls.folder / "oracle"
        cls.oracle_dir.mkdir()
        grid = cls.job.grid
        start = write(cls.oracle_dir / "partida.tif", grid, np.asarray(cls.job.start))
        cls.excavated = [write(cls.oracle_dir / f"e{index}.tif", grid, full(cls.job, cls.calibration, index)) for index in range(4)]
        cls.bases = {f"base_{code}": write(cls.oracle_dir / f"base_{code}.tif", grid, np.asarray(values)) for code, values in cls.job.bases.items()}
        cls.oracle_start = start

    @classmethod
    def oracle_sources(cls, index: int) -> dict[str, Any]:
        """Las fuentes de la cubicación del periodo ``index`` (``E[index − 1]`` → ``E[index]``)."""
        before = cls.oracle_start if index == 0 else cls.excavated[index - 1]
        return {volumes.START: before, volumes.FINAL: cls.excavated[index], **cls.bases}

    @classmethod
    def oracle(cls, index: int) -> Any:
        """La 011 llamada sin el envoltorio entre las dos superficies del periodo ``index``."""
        request = oracle_request(cls.job, f"p_{PERIODS[index]}", "antes", "despues")
        return drain(volumes.volume_steps(request, cls.oracle_sources(index)))

    @classmethod
    def direct(cls) -> Any:
        """La cubicación directa: de la partida a la última excavación."""
        request = oracle_request(cls.job, "directa", "partida", "ultima")
        return drain(volumes.volume_steps(request, {volumes.START: cls.oracle_start, volumes.FINAL: cls.excavated[3], **cls.bases}))


class SumOfAdvancesTest(_Cubicated):
    """CE-022-05: Σ avances = directa a ≤ 10⁻⁹, por fase, por banco y por unidad (RF-022-22; ADR-0034)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.directa = cls.direct()
        cls.directa_tonnage = volumes.tonnage_outputs(cls.directa.rows, cls.job.column, cls.job.params, name="directa")

    def sums(self, rows_of: Any, quantities: Iterable[str]) -> dict[tuple[Any, ...], list[float]]:
        found: dict[tuple[Any, ...], list[float]] = defaultdict(list)
        wanted = set(quantities)
        for item in self.result.tables:
            for entry in rows_of(item):
                if entry.row.quantity in wanted and entry.row.value is not None:
                    found[key_of(entry.row)].append(entry.row.value)
        return found

    def check_against(self, found: dict[tuple[Any, ...], list[float]], rows: Iterable[Any], quantities: Iterable[str]) -> int:
        wanted = set(quantities)
        found = {key: values for key, values in found.items() if key[-1] in wanted}
        count = 0
        seen = set()
        for item in rows:
            if item.quantity not in wanted or item.value is None:
                continue
            seen.add(key_of(item))
            close(self, math.fsum(found.get(key_of(item), [])), item.value, what=str(key_of(item)))
            count += 1
        extra = [key for key in found if key not in seen and abs(math.fsum(found[key])) > 1e-9]
        self.assertEqual(extra, [], "lo que suman los avances y la directa no tiene")
        return count

    def test_the_volumes_by_phase_bench_and_unit_add_up_to_the_direct_cubication(self) -> None:
        """RF-022-22 (CE-022-05): desmonte, terraplén, neto y m³ por unidad (en cada fase, cada banco y cada cruce de los tres) de los avances suman la cubicación directa."""
        found = self.sums(lambda item: item.rows, ("cut_m3", "fill_m3", "net_m3", "volume_m3"))
        count = self.check_against(found, self.directa.rows, ("cut_m3", "fill_m3", "net_m3", "volume_m3"))
        self.assertGreater(count, 200)  # fases × bancos × unidades, no solo los totales
        domains = {item.domain for item in self.directa.rows}
        self.assertEqual(domains, {"*", "A", "B", "C", ""})

    def test_the_tonnes_add_up_to_the_direct_tonnage_by_phase_bench_and_unit(self) -> None:
        """RF-022-22 (CE-022-05): el esponjado, las toneladas, lo útil y lo estéril de los avances suman los de la 011 sobre la directa."""
        found = self.sums(lambda item: self.weighed.table(item.advance).tonnage_rows, ADDITIVE_TONNAGE)
        count = self.check_against(found, self.directa_tonnage.rows, ADDITIVE_TONNAGE)
        self.assertGreater(count, 200)
        self.assertGreater(self.directa_tonnage.result.total.total_t, 1.0e5)

    def test_the_cumulative_tables_are_the_direct_cubication_at_the_last_period(self) -> None:
        """RF-022-22: el acumulado del último periodo, volúmenes y toneladas, es la cubicación directa."""
        last = self.result.cumulative(PERIODS[-1])
        self.assertTrue(last.cumulative)
        self.check_against({key_of(item.row): [item.row.value] for item in last.rows if item.row.value is not None}, self.directa.rows, ("cut_m3", "fill_m3", "net_m3", "volume_m3"))
        self.check_against({key_of(item.row): [item.row.value] for item in self.weighed.until(PERIODS[-1]).tonnage_rows if item.row.value is not None}, self.directa_tonnage.rows, ADDITIVE_TONNAGE)
        partial = self.result.cumulative(PERIODS[1])
        total = self.result.table(PERIODS[0]).total("cut_m3") + self.result.table(PERIODS[1]).total("cut_m3")
        close(self, partial.total("cut_m3"), total)

    def test_every_period_removes_something_in_a_and_b_and_nothing_in_c(self) -> None:
        """Lo que se suma no es vacuo: cada avance excava en A y en B y, como ningún frente excava C, ahí no hay movimiento."""
        for item in self.result.tables:
            with self.subTest(advance=item.advance):
                by_phase = item.by_phase("cut_m3")
                self.assertGreater(by_phase["A"], 10000.0)
                self.assertGreater(by_phase["B"], 10000.0)
                self.assertEqual(by_phase["C"], 0.0)

    def test_the_011_with_a_threshold_is_not_additive_but_the_sum_never_exceeds_the_direct(self) -> None:
        """ADR-0034: el desmonte entre excavaciones es aditivo con espesor mínimo 0; con un umbral mayor, cada avance descarta lo que se mueve menos que él y la suma **no** supera a la directa
        (T24 da esa diferencia como el aviso de los momentos; aquí no se ajusta nada)."""
        job = dataclasses.replace(self.job, min_thickness_m=0.5)
        found = figures.cubicate(job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.out, stem="umbral"))
        try:
            request = oracle_request(job, "directa_umbral", "partida", "ultima")
            direct = drain(volumes.volume_steps(request, {volumes.START: self.oracle_start, volumes.FINAL: self.excavated[3], **self.bases}))
            total = math.fsum(item.total("cut_m3") for item in found.tables)
            self.assertLessEqual(total, direct.cut_m3 * (1.0 + REL))
            self.assertGreater(total, 0.99 * direct.cut_m3)
        finally:
            for grid in found.grids:
                grid.path.unlink(missing_ok=True)


class SplitsTest(_Cubicated):
    """RF-022-22: cada reparto de cada avance cuadra con su total a ≤ 10⁻⁹."""

    def rows(self, item: Any, quantity: str, *, domain: Any = table.ANY, bench: Any = table.ANY, unit: Any = table.ANY) -> list[Any]:
        return [entry.row for entry in item.rows if all(((domain is table.ANY or entry.row.domain == domain), (bench is table.ANY or entry.row.bench == bench),
                                                         (unit is table.ANY or entry.row.unit == unit), entry.row.quantity == quantity, entry.row.component is None))]

    def test_phases_benches_units_and_fronts_add_up_to_the_total(self) -> None:
        for item in self.result.tables:
            total = self.rows(item, "cut_m3", domain="*", bench=None)[0].value
            self.assertGreater(total, 10000.0)
            with self.subTest(advance=item.advance, split="fases"):
                phases = [row.value for row in self.rows(item, "cut_m3", bench=None, unit=None) if row.domain != "*"]
                self.assertEqual(len(phases), 4)  # A, B, C y «fuera de los dominios»
                close(self, math.fsum(phases), total)
            with self.subTest(advance=item.advance, split="bancos"):
                benches = [row.value for row in self.rows(item, "cut_m3", domain="*") if row.bench is not None]
                self.assertGreater(len(benches), 3)
                close(self, math.fsum(benches), total)
            with self.subTest(advance=item.advance, split="unidades"):
                units = [row.value for row in self.rows(item, "volume_m3", domain="*", bench=None) if row.unit is not None]
                self.assertEqual(len(units), len(pdata.COLUMN))
                close(self, math.fsum(units), total)
            with self.subTest(advance=item.advance, split="frentes"):
                by_front = item.by_front("cut_m3")
                self.assertEqual(set(by_front), {"f1", "f2", figures.NO_FRONT})
                close(self, math.fsum(by_front.values()), total)
                close(self, by_front["f1"], item.by_phase("cut_m3")["A"])
                close(self, by_front["f2"], item.by_phase("cut_m3")["B"])
                close(self, by_front[figures.NO_FRONT], item.by_phase("cut_m3")["C"] + item.by_phase("cut_m3")[""])

    def test_every_phase_splits_into_benches_and_units(self) -> None:
        """Fase × banco × unidad: los bancos de cada unidad de cada fase suman la unidad de la fase y las unidades de cada fase suman la fase."""
        for item in self.result.tables:
            for domain in ("A", "B"):
                with self.subTest(advance=item.advance, phase=domain):
                    whole = self.rows(item, "cut_m3", domain=domain, bench=None, unit=None)[0].value
                    units = {row.unit: row.value for row in self.rows(item, "volume_m3", domain=domain, bench=None) if row.unit is not None}
                    close(self, math.fsum(units.values()), whole)
                    for unit, value in units.items():
                        benches = [row.value for row in self.rows(item, "volume_m3", domain=domain, unit=unit) if row.bench is not None]
                        close(self, math.fsum(benches), value, what=unit)
                    cut_benches = [row.value for row in self.rows(item, "cut_m3", domain=domain) if row.bench is not None]
                    close(self, math.fsum(cut_benches), whole)

    def test_the_tonnes_add_up_with_the_useful_and_the_waste(self) -> None:
        for item in self.weighed.periods:
            with self.subTest(advance=item.advance):
                masses = [entry.row.value for entry in item.tonnage_rows if entry.row.quantity == "mass_t" and entry.row.domain == "*" and entry.row.bench is None and entry.row.unit is not None]
                total = next(entry.row.value for entry in item.tonnage_rows if entry.row.quantity == "total_t" and entry.row.domain == "*" and entry.row.bench is None)
                useful = next(entry.row.value for entry in item.tonnage_rows if entry.row.quantity == "useful_t" and entry.row.domain == "*" and entry.row.bench is None)
                waste = next(entry.row.value for entry in item.tonnage_rows if entry.row.quantity == "waste_t" and entry.row.domain == "*" and entry.row.bench is None)
                close(self, math.fsum(masses), total)
                close(self, useful + waste, total)
                for domain in ("A", "B"):
                    phase = [entry.row.value for entry in item.tonnage_rows if entry.row.quantity == "mass_t" and entry.row.domain == domain and entry.row.bench is None and entry.row.unit is not None]
                    phase_total = next(entry.row.value for entry in item.tonnage_rows if entry.row.quantity == "total_t" and entry.row.domain == domain and entry.row.bench is None)
                    close(self, math.fsum(phase), phase_total, what=domain)


class OracleTest(_Cubicated):
    """La tabla de cada avance es la de la 011 entre las mismas dos superficies (RF-022-22; P-11)."""

    def test_each_table_is_an_independent_volume_steps_between_the_same_two_surfaces(self) -> None:
        for index, period in enumerate(PERIODS):
            with self.subTest(advance=period):
                item = self.result.table(period)
                expected = self.oracle(index)
                self.assertEqual(tuple(entry.row for entry in item.rows), expected.rows)
                self.assertEqual(item.volume.domains, expected.domains)
                self.assertEqual(float(item.volume.kernel.cut_m3[0]), float(expected.kernel.cut_m3[0]))
                expected_tonnage = volumes.tonnage_outputs(expected.rows, self.job.column, self.job.params, name="x")
                self.assertEqual(tuple(entry.row for entry in self.weighed.table(period).tonnage_rows), expected_tonnage.rows)

    def test_the_011_row_has_no_new_dimension(self) -> None:
        """P-11: el ``Row`` de la 011 y sus columnas siguen siendo las de siempre; el avance y el frente son del envoltorio."""
        self.assertEqual(table.COLUMN_NAMES, ("domain", "bench_z0", "bench_z1", "unit", "component", "quantity", "value", "unit_code", "note"))
        self.assertEqual([item.name for item in dataclasses.fields(table.Row)], list(table.COLUMN_NAMES))
        self.assertEqual(figures.ADVANCE_COLUMN_NAMES, ("advance", "front", *table.COLUMN_NAMES))
        sample = self.result.table("a1").rows[0]
        self.assertIsInstance(sample.row, table.Row)
        self.assertEqual(sample.values(), (sample.advance, sample.front, *sample.row.values()))
        self.assertEqual(figures.AdvanceRow.from_values(sample.values()), sample)

    def test_the_advance_and_front_columns(self) -> None:
        """P-11: el avance es el periodo; el frente, el de la fase (A → f1, B → f2); la fase sin frente (C) y «fuera de los dominios», «—»; el total, «*»."""
        for period in PERIODS:
            item = self.result.table(period)
            self.assertEqual({entry.advance for entry in item.rows} | {entry.advance for entry in self.weighed.table(period).tonnage_rows}, {period})
            fronts_of = {}
            for entry in item.rows:
                fronts_of.setdefault(entry.row.domain, set()).add(entry.front)
            self.assertEqual(fronts_of, {"*": {"*"}, "A": {"f1"}, "B": {"f2"}, "C": {"—"}, "": {"—"}})
            self.assertEqual(figures.NO_FRONT, "—")
            self.assertEqual(figures.ALL_FRONTS, "*")


class RejectionTest(unittest.TestCase):
    """Una fase en más de un frente se rechaza (P-11, H-8) y lo que no se puede cubicar se dice antes de empezar (RF-022-22)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = cls.enterClassContext(project_tmp("gb-022-t22-r-"))
        cls.job = make_case()
        cls.calibration = fronts.calibrate_plan(cls.job)

    def run_steps(self, job: Any, **kwargs: Any) -> Any:
        return figures.cubicate_steps(job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.folder), **kwargs)

    def test_a_phase_in_two_fronts_is_rejected_naming_the_phase_and_the_fronts(self) -> None:
        """RF-022-22 (P-11): la fase A en f1 y en f2 es ``res.advance_domains_overlap`` con la fase y los dos frentes, al llamar y sin escribir nada."""
        plan = self.job.plan
        second = dataclasses.replace(plan.fronts[1], domain=("B", "A"))
        job = dataclasses.replace(self.job, plan=dataclasses.replace(plan, fronts=(plan.fronts[0], second)))
        with self.assertRaises(res_messages.ResError) as caught:
            self.run_steps(job)
        error = caught.exception
        self.assertEqual(error.code, "res.advance_domains_overlap")
        for text in (error.text, res_messages.render(error.code, language="en", **error.values)):
            for name in ("A", plan.fronts[0].shown, second.shown):
                self.assertIn(f"«{name}»", text)
        self.assertEqual(list(self.folder.iterdir()), [])
        with self.assertRaises(res_messages.ResError):
            figures.phase_fronts(job.plan)

    def test_phase_fronts_maps_each_phase_to_its_front(self) -> None:
        self.assertEqual(figures.phase_fronts(self.job.plan), {"A": "f1", "B": "f2"})

    def test_a_calibration_of_another_plan_and_a_wrong_type_are_program_errors(self) -> None:
        with self.assertRaises(TypeError):
            figures.cubicate_steps("job", self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.folder))
        other = dataclasses.replace(self.calibration, plan="otro")
        with self.assertRaises(ValueError):
            figures.cubicate_steps(self.job, other, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.folder))

    def test_profiles_that_do_not_share_bench_height_and_anchor_need_explicit_slices(self) -> None:
        """Un solo cálculo por avance usa unas rodajas: con perfiles de otra altura, quien llama las da (``slices``); si no, error del programa."""
        profile = self.job.fronts[1].profile
        other = dataclasses.replace(profile, height_m=profile.height_m + 3.0)
        job = dataclasses.replace(self.job, fronts=(self.job.fronts[0], dataclasses.replace(self.job.fronts[1], profile=other)))
        with self.assertRaises(ValueError):
            self.run_steps(job)
        steps = self.run_steps(job, slices=slices.Slices(profile.height_m, profile.anchor_m, None))
        steps.close()
        self.assertEqual(list(self.folder.iterdir()), [])


class NoDataTest(_Cubicated):
    """Una celda de la ventana sin dato no cuenta (el kernel la deja en el área sin dato)."""

    def test_a_cell_block_without_data_in_the_window_does_not_count(self) -> None:
        """RF-022-22 (§2.1): 10 × 10 celdas de A sin dato en todas las excavaciones quitan de cada avance su desmonte, y suman su área al área sin dato."""
        job, calibration = self.job, self.calibration
        rows, cols = calibration.window
        block = (slice(150, 160), slice(60, 70))  # filas del norte al sur y columnas: dentro de A (x de 30 a 35 m, y de 40 a 45 m)
        copies = []
        for excavation in calibration.excavations:
            changed = excavation.copy()
            changed[block[0].start - rows.start:block[0].stop - rows.start, block[1].start - cols.start:block[1].stop - cols.start] = np.nan
            changed.flags.writeable = False
            copies.append(changed)
        holed = dataclasses.replace(calibration, excavations=tuple(copies))
        folder = self.out.parent / "huecos"
        folder.mkdir()
        found = figures.cubicate(job, holed, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(folder))
        cell = case_data.CELL_M2
        start = np.asarray(job.start)
        for index, item in enumerate(found.tables):
            with self.subTest(advance=item.advance):
                before = full(job, calibration, index)
                before_start = start if index == 0 else full(job, calibration, index - 1)
                lost = float(np.nansum((before_start[block] - before[block]))) * cell
                self.assertGreater(lost, 0.0)
                base = self.result.table(item.advance)
                close(self, item.total("cut_m3"), base.total("cut_m3") - lost, what="desmonte")
                nodata = [entry.row.value for entry in item.rows if entry.row.quantity == "nodata_area_m2" and entry.row.domain == "*"][0]
                nodata_base = [entry.row.value for entry in base.rows if entry.row.quantity == "nodata_area_m2" and entry.row.domain == "*"][0]
                self.assertAlmostEqual(nodata - nodata_base, 100 * cell, places=6)


class TemporariesTest(_Cubicated):
    """Por pasos y cancelable; los temporales; el hash; determinismo y entradas intactas (RF-022-22, RF-022-29, RNF-022-05)."""

    def listing(self, folder: Path) -> list[str]:
        return sorted(path.name for path in folder.iterdir())

    def test_at_the_end_only_the_excavations_remain_with_the_hash_of_their_reader(self) -> None:
        """Las superficies de partida y de las bases son de quien cubica y se borran; las excavaciones, escritas en toda la rejilla con ``NaN`` fuera de la ventana, son de quien recibe el
        resultado (T31 las guarda) con el hash de contenido que da su lector."""
        names = self.listing(self.out)
        self.assertEqual(names, sorted(f"adv_excavation_{period}.tif.tmp" for period in PERIODS))
        self.assertEqual([grid.role for grid in self.result.grids], ["excavation"] * 4)
        self.assertEqual([grid.period for grid in self.result.grids], list(PERIODS))
        for index, grid in enumerate(self.result.grids):
            with self.subTest(period=grid.period):
                self.assertTrue(grid.path.is_file())
                request = gis_content.GEOTIFF.request(gis_content.GEOTIFF.kinds[0], datasets_model.DATASET_DECLARATIONS, {"main": grid.path})
                self.assertEqual(grid.digest, readers.read_content(gis_content.GEOTIFF, request))
                written = gis_reader.read_geotiff(grid.path).values
                self.assertEqual(written.tobytes(), full(self.job, self.calibration, index).tobytes())  # NaN fuera de la ventana y bit a bit dentro
                self.assertTrue(np.isnan(written[0, 0]))

    def test_closing_midway_deletes_every_temporary(self) -> None:
        """RF-022-29: cerrar a mitad (Esc) borra los temporales, también las excavaciones ya escritas, y la pasada siguiente es entera y da lo mismo."""
        tiny = 1e-4  # un paso por unidad de trabajo: hay dónde cerrar
        probe = self.folder / "cuenta"
        probe.mkdir()
        total = sum(1 for _ in figures.cubicate_steps(self.job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(probe), budget_s=tiny))
        for grid in probe.iterdir():
            grid.unlink()
        self.assertGreater(total, 60)
        for stop_after in (1, 5, total // 4, total // 2, total - 2):
            with self.subTest(steps=stop_after):
                folder = self.folder / f"cancel{stop_after}"
                folder.mkdir()
                steps = figures.cubicate_steps(self.job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(folder), budget_s=tiny)
                taken = 0
                for _ in steps:
                    taken += 1
                    if taken == stop_after:
                        break
                self.assertEqual(taken, stop_after)
                steps.close()
                self.assertEqual(list(folder.iterdir()), [])
        again = figures.cubicate(self.job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.folder / "cancel1"))
        for grid in again.grids:
            grid.path.unlink()
        self.assertEqual([entry.row for entry in again.table("a2").rows], [entry.row for entry in self.result.table("a2").rows])

    def test_a_failure_midway_deletes_every_temporary_too(self) -> None:
        """Un fallo en un paso (aquí, una banda de otra rejilla) deja la carpeta vacía."""
        folder = self.folder / "fallo"
        folder.mkdir()
        other = gis.Grid(west=1.0, north=2.0, dx=1.0, dy=1.0, ncols=5, nrows=5)
        odd = write(folder / "otra.tif", other, np.zeros(other.shape))
        steps = figures.cubicate_steps(self.job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(folder),
                                       sources={volumes.START: odd})
        with self.assertRaises(res_messages.ResError):
            for _ in steps:
                pass
        self.assertEqual([path.name for path in folder.iterdir()], ["otra.tif"])

    def test_the_sources_already_on_disk_are_used_and_not_deleted(self) -> None:
        """Con las fuentes de la partida y de las bases en el proyecto (``sources``), no se escribe otra copia: el resultado es el mismo y los ficheros del proyecto quedan."""
        folder = self.folder / "propias"
        folder.mkdir()
        given = {volumes.START: self.oracle_start, **self.bases}
        found = figures.cubicate(self.job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(folder), sources=given)
        self.assertEqual(self.listing(folder), sorted(f"adv_excavation_{period}.tif.tmp" for period in PERIODS))
        for period in PERIODS:
            self.assertEqual([entry.row for entry in found.table(period).rows], [entry.row for entry in self.result.table(period).rows])
        for source in given.values():
            self.assertTrue(source.path.is_file())

    def test_every_step_is_within_the_budget(self) -> None:
        """RNF-022-05: ningún paso pasa de 0,05 s (con margen de 4× por carga ajena) en la rejilla de 57.600 celdas. El techo no cambia: con carga ajena a ratos se vuelve a medir (hasta 5
        veces, ``tests.support.timing.least_of``) y basta una medida tranquila; si ninguna cabe, falla."""
        seen: dict[str, Any] = {}

        def measure() -> float:
            folder = self.folder / f"plazo{len(seen.setdefault('runs', []))}"
            folder.mkdir()
            longest, units, last = 0.0, 0, None
            steps = figures.cubicate_steps(self.job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(folder))  # el presupuesto por defecto: 0,05 s
            tick = time.perf_counter()
            for last in steps:
                now = time.perf_counter()
                longest, tick, units = max(longest, now - tick), time.perf_counter(), units + 1
            seen["runs"].append((longest, units))
            seen["last"] = last
            for grid in last.result.grids:
                grid.path.unlink()
            return longest

        longest = least_of(measure, 0.2, max_attempts=5)
        units = seen["runs"][-1][1]
        self.assertLessEqual(longest, 0.2, f"el paso más largo tardó {longest:.3f} s ({units} pasos; medidas: {[round(item[0], 3) for item in seen['runs']]})")
        self.assertIsInstance(seen["last"].result, figures.AdvanceFigures)
        self.assertGreaterEqual(units, 3)

    def test_two_runs_give_the_same_bits(self) -> None:
        """Determinismo: las mismas entradas dan las mismas tablas y los mismos bytes en las excavaciones escritas."""
        folder = self.folder / "otra"
        folder.mkdir()
        again = figures.cubicate(self.job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(folder))
        for period in PERIODS:
            self.assertEqual(again.table(period).rows, self.result.table(period).rows)
        for first, second in zip(self.result.grids, again.grids, strict=True):
            self.assertEqual(first.digest, second.digest)
            self.assertEqual(hashlib.sha256(first.path.read_bytes()).hexdigest(), hashlib.sha256(second.path.read_bytes()).hexdigest())

    def test_no_input_changes(self) -> None:
        """Ni el trabajo (partida, finales, bases) ni la calibración (excavaciones) cambian."""
        def digest() -> str:
            sha = hashlib.sha256()
            for array in (self.job.start, *[item.final for item in self.job.fronts], *self.job.bases.values(), *self.calibration.excavations):
                sha.update(bits(array))
            return sha.hexdigest()
        before = digest()
        folder = self.folder / "intactas"
        folder.mkdir()
        found = figures.cubicate(self.job, self.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(folder))
        self.assertEqual(digest(), before)
        self.assertFalse(self.job.start.flags.writeable)
        for grid in found.grids:
            grid.path.unlink()

    def test_a_plan_with_nothing_to_dig_has_no_tables(self) -> None:
        """Sin ventana (ningún frente tiene qué excavar) no hay avances que cubicar: ni tablas ni ficheros."""
        empty = dataclasses.replace(self.calibration, window=None, excavations=())
        folder = self.folder / "vacio"
        folder.mkdir()
        found = figures.cubicate(self.job, empty, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(folder))
        self.assertEqual((found.tables, found.grids), ((), ()))
        self.assertEqual(list(folder.iterdir()), [])


class InterfaceTest(unittest.TestCase):
    def test_the_public_names(self) -> None:
        for name in ("ADVANCE_COLUMNS", "ADVANCE_COLUMN_NAMES", "ALL_FRONTS", "NO_FRONT", "AdvanceFigures", "AdvanceRow", "AdvanceTable", "cubicate", "cubicate_steps", "phase_fronts",
                     "phase_layer", "bench_slices", "temporary_paths", "write_surface_steps"):
            with self.subTest(name=name):
                self.assertIn(name, figures.__all__)
                self.assertTrue(hasattr(figures, name))

    def test_the_phase_layer_has_one_polygon_per_part_with_the_phase_name(self) -> None:
        job = make_case()
        layer = figures.phase_layer(job)
        self.assertEqual([item.value for item in layer.polygons], ["A", "B", "C"])
        self.assertEqual(layer.field, "fase")

    def test_the_slices_are_the_height_and_anchor_of_the_profile(self) -> None:
        job = make_case()
        found = figures.bench_slices(job)
        self.assertEqual((found.height_m, found.anchor_m), (case_data.PROFILE.h_m, case_data.PROFILE.anchor_m))


if __name__ == "__main__":
    unittest.main()
