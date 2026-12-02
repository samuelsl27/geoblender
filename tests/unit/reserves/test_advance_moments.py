# SPDX-License-Identifier: GPL-3.0-or-later
"""Los momentos de un plan de avances: Σ avances contra la cubicación directa de cada fase (spec 022, T24; HU-022-5; RF-022-24, RF-011-19; plan 022 §5.4 A14; ADR-0034; CE-022-05).

Sobre la capa horizontal homogénea de ``tests.support.advance_case`` con dos frentes al 50/50 (las fases A y B) y una fase C de nadie entre las dos (celdas de 0,5 m, UTM, ocho unidades en t,
cuatro periodos). El oráculo es la propia 011 llamada **sin** el envoltorio (``volumes.volume_steps`` de la partida a la última excavación, escritas por la prueba):

- con espesor mínimo 0, **Σ avances = directa** (≤ 10⁻⁹ relativo) en el total y en cada fase, sin aviso; la fase sin avances (C) tiene diferencia 0;
- con espesor mínimo > 0, el umbral de la 011 se aplica por avance y la suma queda por debajo de la directa: la comparación **muestra esa diferencia real** (m³ y %), avisa si pasa de la tolerancia
  y **no ajusta ninguna cifra** (las filas de entrada, intactas; diferencia = suma − directa exacta; la directa, la del oráculo);
- un error sembrado en la directa de una fase sale en esa fase y solo en ella; una tolerancia mayor, sin aviso; otra columna de materiales, el aviso heredado de la 011;
- un plan de más de :data:`~reserves.stages.MAX_STAGES` periodos se compara agrupando periodos consecutivos (la suma y la diferencia no cambian);
- por pasos y cancelable (cerrar a mitad no deja nada), determinista bit a bit, con las entradas intactas.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import time
import unittest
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
fronts = import_geoblender("reserves.advance_fronts")
model = import_geoblender("reserves.plan_model")
volumes = import_geoblender("reserves.volumes")
surfaces = import_geoblender("reserves.surfaces")
polygons = import_geoblender("reserves.polygons")
slices = import_geoblender("reserves.slices")
stages = import_geoblender("reserves.stages")
table = import_geoblender("reserves.table")
gis = import_geoblender("gis")
writer = import_geoblender("gis.geotiff.writer")

REL = 1e-9
STEP_CEILING_S = 0.2
PHASES = ("A", "B", "C", "")


def make_case(*, years: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0)) -> Any:
    """Dos frentes al 50/50 (A y B) y la fase C, de nadie, entre las dos."""
    specs = [case_data.FrontSpec("f1", (case_data.rect_phase("A", 10.0, 40.0),), 50.0), case_data.FrontSpec("f2", (case_data.rect_phase("B", 70.0, 100.0),), 50.0)]
    case = case_data.make_multi_case(specs, years=years, production=100000.0)
    middle = model.PhaseDomain("C", (polygons.Polygon(3, "C", (case_data.absolute(pdata.rect_ring(40.0, 10.0, 70.0, 110.0)),)),), True)
    return dataclasses.replace(case.job, phases=(*case.job.phases, middle))


def full(job: Any, calibration: Any, index: int) -> np.ndarray:
    found = np.full(job.grid.shape, np.nan)
    rows, cols = calibration.window
    found[rows, cols] = calibration.excavations[index]
    return found


def write(path: Path, grid: Any, values: np.ndarray) -> Any:
    writer.write_geotiff(gis.Raster(grid, values, fx.CRS, fx.VERTICAL), path, profile="project")
    return surfaces.grid_source(path, name=path.stem, crs=fx.CRS, vertical=fx.VERTICAL)


def drain(steps: Iterable[Any]) -> Any:
    last = None
    for last in steps:
        pass
    return last.result


def oracle_direct(job: Any, calibration: Any, folder: Path) -> Any:
    """La 011 sin el envoltorio: de la partida a la última excavación, con las fases como dominios, las rodajas del perfil y la columna (armado aquí, sin el código que se prueba)."""
    folder.mkdir(exist_ok=True)
    grid = job.grid
    start = write(folder / "partida.tif", grid, np.asarray(job.start))
    last = write(folder / "ultima.tif", grid, full(job, calibration, len(calibration.excavations) - 1))
    bases = {f"base_{code}": write(folder / f"base_{code}.tif", grid, np.asarray(values)) for code, values in job.bases.items()}
    parts = []
    for phase in job.phases:
        for polygon in phase.polygons:
            parts.append(polygons.Polygon(len(parts) + 1, phase.name, tuple(polygon.rings)))
    profile = job.fronts[0].profile
    request = volumes.VolumeRequest("directa", surfaces.SurfaceRef(dataset="partida"), surfaces.SurfaceRef(dataset="ultima"), domains=volumes.DomainLayer("fases", "fase", tuple(parts)),
                                    slices=slices.Slices(profile.height_m, profile.anchor_m, None), column=job.column, min_thickness_m=job.min_thickness_m, presence_m=job.presence_m)
    return drain(volumes.volume_steps(request, {volumes.START: start, volumes.FINAL: last, **bases}))


def oracle_value(rows: Iterable[Any], domain: str, quantity: str, unit: str | None = None) -> float:
    for item in rows:
        if item.domain == domain and item.bench is None and item.component is None and item.unit == unit and item.quantity == quantity and item.value is not None:
            return float(item.value)
    raise KeyError((domain, quantity, unit))


def snapshot(result: Any) -> str:
    """Un resumen de lo que no debe cambiar: cada fila de cada avance, en orden."""
    digest = hashlib.sha256()
    for item in result.tables:
        for entry in item.rows:
            digest.update(repr(entry.values()).encode())
    return digest.hexdigest()


def close(test: unittest.TestCase, found: float, wanted: float, *, what: str = "") -> None:
    test.assertLessEqual(abs(found - wanted), REL * max(abs(wanted), 1.0), f"{what}: {found!r} frente a {wanted!r}")


class _Moments(unittest.TestCase):
    """El caso calibrado, cubicado y comparado una vez por clase, con el oráculo de la 011 aparte."""

    MIN_THICKNESS = 0.0
    TOLERANCE = 0.5

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = cls.enterClassContext(project_tmp("gb-022-t24-"))
        base = make_case()
        cls.calibration = fronts.calibrate_plan(base)
        cls.job = dataclasses.replace(base, min_thickness_m=cls.MIN_THICKNESS)
        cls.out = cls.folder / "out"
        cls.out.mkdir()
        cls.result = figures.cubicate(cls.job, cls.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(cls.out))
        cls.oracle = oracle_direct(cls.job, cls.calibration, cls.folder / "oracle")
        cls.mom_dir = cls.folder / "mom"
        cls.mom_dir.mkdir()
        cls.moments = cls.run_moments(cls.TOLERANCE)

    @classmethod
    def run_moments(cls, tolerance: float) -> Any:
        return figures.moments(cls.job, cls.result, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(cls.mom_dir, stem="mom"), tolerance_pct=tolerance)


class NoThresholdTest(_Moments):
    """RF-022-24, RF-011-19 (CE-022-05): con espesor mínimo 0 la suma de los avances es la cubicación directa, en el total y en cada fase."""

    def test_the_sum_of_the_advances_is_the_direct_cubication_in_the_total_and_in_every_phase(self) -> None:
        """RF-022-24: desmonte, terraplén y m³ de cada unidad: Σ avances = directa a ≤ 10⁻⁹ relativo, sin aviso; la directa es la de la 011 sin envoltorio, bit a bit."""
        self.assertEqual(self.moments.warnings, ())
        shown = {item.phase for item in self.moments.phases}
        self.assertEqual(shown, set(PHASES))
        checked = 0
        for item in (self.moments.total, *self.moments.phases):
            domain = item.phase
            for comparison in item.result.comparisons:
                with self.subTest(phase=domain, quantity=comparison.quantity, unit=comparison.unit):
                    wanted = oracle_value(self.oracle.rows, domain, comparison.quantity, comparison.unit)
                    self.assertEqual(comparison.direct_m3, wanted, "la directa es la de la 011, sin tocar")
                    close(self, comparison.sum_m3, wanted)
                    self.assertLessEqual(abs(comparison.diff_m3), REL * max(abs(wanted), 1.0))
                    self.assertFalse(comparison.over)
                    checked += 1
        self.assertGreater(checked, 4 * 2 * 3)  # cinco comparaciones como mínimo por fase y por el total: desmonte, terraplén y las unidades

    def test_the_phase_without_advances_has_a_zero_difference(self) -> None:
        """RF-022-24: la fase C (de nadie) no se mueve: su suma, su directa y su diferencia son 0 y su % también; nada que avisar."""
        found = self.moments.phase("C")
        cut = found.result.comparison(stages.CUT)
        self.assertEqual((cut.sum_m3, cut.direct_m3, cut.diff_m3, cut.diff_pct), (0.0, 0.0, 0.0, 0.0))
        self.assertFalse(any(item.over for item in found.result.comparisons))

    def test_the_moments_are_the_advances_and_the_sum_is_exactly_theirs(self) -> None:
        """RF-022-24: cada avance es un momento (a1 a a4, con su desmonte tal cual en la fase) y la suma de la comparación es la ``math.fsum`` de los avances, sin ajustar."""
        self.assertEqual(self.moments.groups, (("a1",), ("a2",), ("a3",), ("a4",)))
        self.assertEqual(self.moments.total.result.moments, ("a1", "a2", "a3", "a4"))
        for phase in ("A", "B"):
            comparison = self.moments.phase(phase).result.comparison(stages.CUT)
            by_advance = tuple(item.by_phase("cut_m3")[phase] for item in self.result.tables)
            self.assertEqual(comparison.moments, by_advance)
            self.assertEqual(comparison.sum_m3, math.fsum(by_advance))
            self.assertGreater(comparison.sum_m3, 1.0e4)
        total = self.moments.total.result.comparison(stages.CUT)
        self.assertEqual(total.moments, tuple(item.total("cut_m3") for item in self.result.tables))

    def test_the_figures_are_finite_calculated_and_scoped_by_phase(self) -> None:
        """RF-022-24, RF-011-22: las cifras de la comparación son las de ``stages`` con el ámbito de la fase en cada una (y el total sin él); finitas."""
        found = self.moments.figures()
        self.assertTrue(found)
        for spec in found:
            self.assertTrue(math.isfinite(spec.value), spec)
            self.assertIn(spec.key, {"res.stages_sum_m3", "res.stages_diff_m3", "res.stages_diff_pct"})
        phases = {spec.scope.get("phase") for spec in found}
        self.assertEqual(phases, {None, "A", "B", "C", ""})

    def test_it_is_deterministic_bit_for_bit(self) -> None:
        """RF-022-24: dos pasadas dan las mismas comparaciones, filas y avisos, bit a bit."""
        again = self.run_moments(self.TOLERANCE)
        for first, second in zip((self.moments.total, *self.moments.phases), (again.total, *again.phases), strict=True):
            self.assertEqual(first.phase, second.phase)
            self.assertEqual(first.result.comparisons, second.result.comparisons)
            self.assertEqual(first.result.rows, second.result.rows)
        self.assertEqual(self.moments.warnings, again.warnings)
        self.assertEqual(self.moments.groups, again.groups)

    def test_the_inputs_do_not_change_and_nothing_is_left_behind(self) -> None:
        """RF-022-24: ni las tablas de los avances, ni el trabajo, ni las excavaciones cambian; la partida y las bases escritas para la directa se borran; el trabajo vuelve a calibrar igual."""
        before = (snapshot(self.result), np.asarray(self.job.start).tobytes(), [(item.path, item.path.read_bytes()) for item in self.result.grids])
        self.run_moments(self.TOLERANCE)
        self.assertEqual(snapshot(self.result), before[0])
        self.assertEqual(np.asarray(self.job.start).tobytes(), before[1])
        self.assertEqual([(item.path, item.path.read_bytes()) for item in self.result.grids], before[2])
        self.assertEqual(sorted(self.mom_dir.iterdir()), [])

    def test_the_steps_are_short_and_cancelling_leaves_nothing(self) -> None:
        """RF-022-24: ningún paso pasa de 0,2 s con 57.600 celdas; cerrar el generador a mitad (en cualquier paso) borra la partida y las bases y deja las excavaciones; la pasada siguiente es entera."""
        def start() -> Any:
            return figures.moments_steps(self.job, self.result, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.mom_dir, stem="mom"), tolerance_pct=self.TOLERANCE)

        counts: list[int] = []

        def measure() -> float:
            longest = 0.0
            count = 0
            steps = start()
            while True:
                begin = time.perf_counter()
                try:
                    item = next(steps)
                except StopIteration:
                    break
                longest = max(longest, time.perf_counter() - begin)
                count += 1
                if item.result is not None:
                    break
            counts.append(count)
            return longest

        longest = least_of(measure, STEP_CEILING_S, max_attempts=5)  # el techo no cambia: con carga ajena a ratos se mide otra vez
        count = min(counts)  # el generador trocea por tiempo: con carga ajena el número de pasos cambia entre pasadas, así que el más corto
        self.assertGreater(count, 3)
        self.assertLess(longest, STEP_CEILING_S)
        for stop in sorted({1, 2, count // 2, count - 2}):
            with self.subTest(stop=stop):
                steps = start()
                for _ in range(stop):
                    try:
                        next(steps)
                    except StopIteration:  # una pasada con menos pasos que la medida: acabó antes de la parada, que es igual de válida
                        break
                steps.close()
                self.assertEqual(sorted(self.mom_dir.iterdir()), [])
                self.assertTrue(all(item.path.is_file() for item in self.result.grids), "las excavaciones no son de esta función")
        again = drain(start())
        self.assertEqual(again.total.result.comparisons, self.moments.total.result.comparisons)

    def test_the_same_phases_slices_and_column_are_used(self) -> None:
        """RF-022-24: la directa lleva las mismas fases, rodajas y columna que los avances: el resultado recuerda las rodajas, y con otra columna el aviso heredado de la 011 salta (una vez)."""
        self.assertEqual(self.result.slices, figures.bench_slices(self.job))
        direct = tuple(self.oracle.rows)
        same = figures.compare_moments(self.result, direct, tolerance_pct=self.TOLERANCE, phases=("A", "B", "C"), materials="x", direct_materials="x")
        self.assertEqual(same.warnings, ())
        other = figures.compare_moments(self.result, direct, tolerance_pct=self.TOLERANCE, phases=("A", "B", "C"), materials="x", direct_materials="y")
        notices = [item for item in other.warnings if item.code == "res.stages_materials_differ"]
        self.assertEqual(len(notices), 4)  # uno por avance (un momento con otra columna que la directa), no uno por fase
        self.assertEqual(sorted(item.values["name"] for item in notices), ["a1", "a2", "a3", "a4"])


class SeededErrorTest(_Moments):
    """RF-022-24: un error sembrado en la directa de una fase sale en esa fase, con su diferencia en m³ y en %, y el aviso salta; con una tolerancia mayor, no."""

    def seeded(self, tolerance: float, factor: float = 1.03) -> Any:
        direct = tuple(dataclasses.replace(item, value=None if item.value is None else item.value * factor) if item.domain == "A" else item for item in self.oracle.rows)
        return figures.compare_moments(self.result, direct, tolerance_pct=tolerance, phases=("A", "B", "C"))

    def test_the_seeded_difference_shows_in_its_phase_in_m3_and_in_percent_and_warns(self) -> None:
        """RF-022-24: la directa de A al 103 %: A da suma − directa = −(3/103)·directa en m³ y en % y avisa; B y C, no; la diferencia es la exacta (suma − directa) y las filas de entrada no cambian."""
        before = snapshot(self.result)
        found = self.seeded(0.5)
        cut = found.phase("A").result.comparison(stages.CUT)
        direct = 1.03 * oracle_value(self.oracle.rows, "A", "cut_m3")
        self.assertEqual(cut.direct_m3, direct)
        self.assertEqual(cut.diff_m3, cut.sum_m3 - cut.direct_m3)
        self.assertEqual(cut.diff_pct, 100.0 * cut.diff_m3 / cut.direct_m3)
        self.assertLess(cut.diff_m3, -1000.0)
        self.assertAlmostEqual(cut.diff_pct, -100.0 * 0.03 / 1.03, places=6)
        self.assertTrue(cut.over)
        quantities = [item.values["quantity"] for item in found.warnings if item.code == "res.stages_mismatch" and "«A»" in str(item.values["direct"])]
        self.assertIn("Desmonte", quantities)
        self.assertFalse(any(item.over for item in found.phase("B").result.comparisons))
        self.assertFalse(any(item.over for item in found.phase("C").result.comparisons))
        self.assertEqual(snapshot(self.result), before, "ninguna cifra de los avances se ajusta para cerrar la diferencia")

    def test_a_larger_tolerance_does_not_warn(self) -> None:
        """RF-022-24: con una tolerancia mayor que la diferencia (3 % → 5 %) no hay aviso aunque la diferencia siga saliendo."""
        found = self.seeded(5.0)
        self.assertEqual(found.warnings, ())
        self.assertLess(found.phase("A").result.comparison(stages.CUT).diff_pct, -2.0)


class ThresholdTest(_Moments):
    """RF-022-24 (hallazgo de T22): con espesor mínimo > 0 el umbral de la 011 se aplica por avance y Σ avances ≤ directa; la comparación muestra esa diferencia real sin ajustarla."""

    MIN_THICKNESS = 2.0
    TOLERANCE = 1e-9  # casi cualquier diferencia pasa de ella: el aviso es lo que se mira

    def test_the_difference_is_real_below_the_direct_and_nothing_is_adjusted(self) -> None:
        """RF-022-24: con e = 2 m la suma queda por debajo de la directa en el total y la diferencia sale en m³ y en %: directa = la de la 011 sin envoltorio; diferencia = suma − directa exacta; las filas de entrada, intactas."""
        before = snapshot(self.result)
        cut = self.moments.total.result.comparison(stages.CUT)
        direct = oracle_value(self.oracle.rows, "*", "cut_m3")
        self.assertEqual(cut.direct_m3, direct)
        self.assertEqual(cut.sum_m3, math.fsum(item.total("cut_m3") for item in self.result.tables))
        self.assertEqual(cut.diff_m3, cut.sum_m3 - direct)
        self.assertLessEqual(cut.sum_m3, direct)
        self.assertLess(cut.diff_m3, -1.0, "el umbral descarta algo: la diferencia existe")
        self.assertEqual(cut.diff_pct, 100.0 * cut.diff_m3 / direct)
        self.assertGreater(cut.diff_pct, -5.0)  # unos pocos %: lo que el umbral descarta de cada avance
        self.assertEqual(snapshot(self.result), before)

    def test_the_warning_jumps_only_over_the_tolerance(self) -> None:
        """RF-022-24: el aviso ``res.stages_mismatch`` salta si |%| pasa de la tolerancia del proyecto (``res.stages_tolerance_pct``) y no salta con una tolerancia mayor que la diferencia más grande."""
        self.assertTrue(any(item.code == "res.stages_mismatch" for item in self.moments.warnings))
        percents = [abs(item.diff_pct) for found in (self.moments.total, *self.moments.phases) for item in found.result.comparisons if item.diff_pct is not None]
        loose = self.run_moments(min(100.0, 1.01 * max(percents)))
        self.assertEqual([item for item in loose.warnings if item.code == "res.stages_mismatch"], [])
        # la tolerancia no cambia ninguna cifra: solo si se avisa
        self.assertEqual(loose.total.result.comparisons, tuple(dataclasses.replace(item, over=False) for item in self.moments.total.result.comparisons))


class ManyPeriodsTest(unittest.TestCase):
    """RF-022-24: un plan de más de 10 periodos (MAX_STAGES de la 011) se compara agrupando periodos consecutivos: sin error, y la suma y la diferencia son las mismas."""

    def synthetic(self, count: int) -> tuple[Any, tuple[Any, ...]]:
        """``count`` avances sintéticos (fases A y B y «fuera», dos unidades) y la directa que es su suma exacta."""
        def row(domain: str, quantity: str, value: float, unit: str | None = None) -> Any:
            return table.Row(domain, None, None, unit, None, quantity, value, "m3")

        tables = []
        sums: dict[tuple[str, str, str | None], list[float]] = {}
        for number in range(1, count + 1):
            rows = []
            for domain, scale in (("A", 1.0), ("B", 2.0), ("", 0.0)):
                values = {("cut_m3", None): 1000.5 * number * scale, ("fill_m3", None): 10.25 * number * scale, ("volume_m3", "u1"): 600.25 * number * scale, ("volume_m3", "u2"): 400.25 * number * scale}
                for (quantity, unit), value in values.items():
                    rows.append(figures.AdvanceRow(f"a{number}", "f1", row(domain, quantity, value, unit)))
                    sums.setdefault((domain, quantity, unit), []).append(value)
            for quantity, unit in (("cut_m3", None), ("fill_m3", None), ("volume_m3", "u1"), ("volume_m3", "u2")):
                total = math.fsum(sums[(domain, quantity, unit)][-1] for domain in ("A", "B", ""))
                rows.append(figures.AdvanceRow(f"a{number}", "*", row("*", quantity, total, unit)))
                sums.setdefault(("*", quantity, unit), []).append(total)
            tables.append(figures.AdvanceTable(f"a{number}", tuple(rows)))
        direct = tuple(row(domain, quantity, math.fsum(values), unit) for (domain, quantity, unit), values in sums.items())
        return figures.AdvanceFigures("p", tuple(tables)), direct

    def test_twelve_periods_are_compared_in_groups_of_consecutive_periods(self) -> None:
        """RF-022-24: 12 periodos → 6 momentos de 2 periodos seguidos (de 1 a 10: uno por periodo); la suma y la directa son las mismas que sin agrupar, y la diferencia, 0."""
        for count, groups in ((3, 3), (10, 10), (11, 6), (12, 6), (25, 9)):
            with self.subTest(periods=count):
                found, direct = self.synthetic(count)
                result = figures.compare_moments(found, direct, tolerance_pct=0.5, phases=("A", "B"))
                self.assertEqual(len(result.groups), groups)
                self.assertTrue(len(result.groups) <= stages.MAX_STAGES)
                self.assertEqual([code for group in result.groups for code in group], [f"a{number}" for number in range(1, count + 1)], "todos los periodos, en orden, una vez")
                self.assertEqual(result.total.result.moments, tuple(f"{group[0]}–{group[-1]}" if len(group) > 1 else group[0] for group in result.groups))
                cut = result.phase("A").result.comparison(stages.CUT)
                self.assertEqual(cut.sum_m3, math.fsum(1000.5 * number for number in range(1, count + 1)))
                self.assertEqual(cut.diff_m3, 0.0)
                self.assertEqual(result.warnings, ())

    def test_grouping_does_not_hide_a_difference(self) -> None:
        """RF-022-24: la diferencia con 12 periodos agrupados es la misma que la de un solo momento con todos (la suma no depende de cómo se agrupe): directa al 101 % → −100/101 %."""
        found, direct = self.synthetic(12)
        seeded = tuple(dataclasses.replace(item, value=item.value * 1.01) if item.domain == "A" and item.value is not None else item for item in direct)
        result = figures.compare_moments(found, seeded, tolerance_pct=0.5, phases=("A", "B"))
        cut = result.phase("A").result.comparison(stages.CUT)
        self.assertAlmostEqual(cut.diff_pct, -100.0 / 101.0, places=9)
        self.assertEqual(cut.sum_m3, math.fsum(1000.5 * number for number in range(1, 13)))
        self.assertEqual(cut.direct_m3, next(item.value for item in seeded if item.domain == "A" and item.quantity == "cut_m3"))
        self.assertTrue(cut.over)
        self.assertTrue([item for item in result.warnings if item.code == "res.stages_mismatch"])
        self.assertEqual(len(result.phase("A").result.moments), 6)


class EndToEndManyPeriodsTest(unittest.TestCase):
    """RF-022-24: un plan real de 12 periodos (de 3 meses) se cubica y se compara de punta a punta sin error, en tramos, y Σ avances = directa."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = cls.enterClassContext(project_tmp("gb-022-t24b-"))
        cls.job = make_case(years=(0.25,) * 12)
        cls.calibration = fronts.calibrate_plan(cls.job)
        cls.out = cls.folder / "out"
        cls.out.mkdir()
        cls.result = figures.cubicate(cls.job, cls.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(cls.out))
        cls.mom_dir = cls.folder / "mom"
        cls.mom_dir.mkdir()

    def test_a_twelve_period_plan_is_compared_without_error(self) -> None:
        """RF-022-24: 12 periodos reales → 6 momentos; Σ avances = directa (≤ 10⁻⁹) en el total y en A y B; sin aviso."""
        self.assertEqual(len(self.result.tables), 12)
        found = figures.moments(self.job, self.result, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.mom_dir, stem="mom"), tolerance_pct=0.5)
        self.assertEqual(len(found.groups), 6)
        self.assertEqual(found.warnings, ())
        oracle = oracle_direct(self.job, self.calibration, self.folder / "oracle")
        for item in (found.total, found.phase("A"), found.phase("B"), found.phase("C")):
            cut = item.result.comparison(stages.CUT)
            self.assertEqual(cut.direct_m3, oracle_value(oracle.rows, item.phase, "cut_m3"))
            close(self, cut.sum_m3, cut.direct_m3)
        self.assertGreater(found.phase("A").result.comparison(stages.CUT).sum_m3, 1.0e4)
        self.assertEqual(sorted(self.mom_dir.iterdir()), [])


class RejectionsTest(unittest.TestCase):
    """RF-022-24: lo que no es de este plan o no es una tolerancia válida es un error del programa, al llamar y sin escribir nada."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = cls.enterClassContext(project_tmp("gb-022-t24c-"))
        cls.job = make_case()
        cls.calibration = fronts.calibrate_plan(cls.job)
        cls.out = cls.folder / "out"
        cls.out.mkdir()
        cls.result = figures.cubicate(cls.job, cls.calibration, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(cls.out))
        cls.mom_dir = cls.folder / "mom"
        cls.mom_dir.mkdir()

    def call(self, job: Any = None, result: Any = None, tolerance: Any = 0.5) -> Any:
        return figures.moments_steps(job or self.job, result or self.result, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.mom_dir, stem="mom"), tolerance_pct=tolerance)

    def test_bad_tolerances_and_foreign_inputs_are_rejected_before_writing(self) -> None:
        """RF-022-24: tolerancia fuera de (0; 100] o no numérica, cifras de otro plan o de otro tipo, y un plan sin excavaciones escritas, se rechazan al llamar; no queda nada escrito."""
        for tolerance in (0.0, -1.0, 100.5, float("nan"), True, "1"):
            with self.subTest(tolerance=tolerance), self.assertRaises(ValueError):
                self.call(tolerance=tolerance)
        with self.assertRaises(ValueError):
            self.call(result=dataclasses.replace(self.result, plan="otro"))
        with self.assertRaises(ValueError):
            self.call(result=dataclasses.replace(self.result, grids=self.result.grids[:-1]))
        with self.assertRaises(TypeError):
            self.call(result="no")
        with self.assertRaises(TypeError):
            figures.moments_steps("no", self.result, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.mom_dir), tolerance_pct=0.5)
        self.assertEqual(sorted(self.mom_dir.iterdir()), [])

    def test_a_plan_with_nothing_to_excavate_has_nothing_to_compare(self) -> None:
        """RF-022-24: sin tablas (ningún frente tiene qué excavar) no hay comparación ni fichero: un resultado vacío, no un error."""
        empty = figures.AdvanceFigures(self.job.plan.code, ())
        found = figures.moments(self.job, empty, crs=fx.CRS, vertical=fx.VERTICAL, grid_paths=figures.temporary_paths(self.mom_dir, stem="mom"), tolerance_pct=0.5)
        self.assertIsNone(found.total)
        self.assertEqual((found.phases, found.warnings, found.groups, found.figures()), ((), (), (), ()))
        self.assertEqual(sorted(self.mom_dir.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
