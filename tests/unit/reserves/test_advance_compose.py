# SPDX-License-Identifier: GPL-3.0-or-later
"""La composición del MDT de cada avance (spec 022, T16; HU-022-3; RF-022-15; plan 022 A10, §2.1, §5.3.2; ADR-0034; CE-022-05, parte sin proyecto).

Sobre la capa horizontal homogénea de ``tests.support.advance_case`` (dominio de 100 × 100 m, celdas de 0,5 m, UTM, un frente por azimut y cuatro periodos de 100.000 m³) y
con la excavación **calibrada** de cada periodo (T14 y T15):

- el MDT de cada periodo: la partida, la excavación calibrada (en m³, el neto es ``−k × 100.000`` m³ dentro de la tolerancia), el relleno del hueco y la escombrera declarados
  para ese periodo (``máx`` donde tienen dato) y, preparada, la restauración; cada paso, anotado con su área y su volumen **analíticos** (una escombrera de 8 × 25 m a 10 m
  de altura: 200 m² y 2.000 m³);
- fuera de la ventana de los frentes y de las huellas, el MDT es la partida **bit a bit**, y sale en **toda** la rejilla;
- ninguna superficie de entrada cambia (hash); mismas entradas, mismos bits; cerrar a mitad no deja nada; pasos de ≤ 0,05 s también con una rejilla de 3,2 millones de celdas;
- las superficies declaradas se leen de la misma rejilla (``read_declared``): otra rejilla se rechaza nombrándola, y una cota constante vale.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import time
import unittest
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import res_fixtures as fx
from tests.support.core_fixtures import project_tmp
from tests.support.package import import_geoblender
from tests.support.timing import least_of

compose = import_geoblender("reserves.advance_compose")
fronts = import_geoblender("reserves.advance_fronts")
model = import_geoblender("reserves.plan_model")
surface = import_geoblender("design.advance_surface")
surfaces = import_geoblender("reserves.surfaces")
res_messages = import_geoblender("reserves.messages")
gis = import_geoblender("gis")
writer = import_geoblender("gis.geotiff.writer")

CELL = case_data.CELL_M2
PRODUCTION = 100000.0
STEPS = ("start", "excavation", "fill", "dump", "restoration")
FILL_LEVEL = 1060.0


def bits(values: np.ndarray) -> bytes:
    return np.ascontiguousarray(values, dtype=np.float64).tobytes()


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(bits(array))
    return sha.hexdigest()


def declared(mask: np.ndarray, level: float) -> np.ndarray:
    """Una superficie declarada: ``level`` en las celdas de ``mask`` y ``NaN`` fuera (su huella)."""
    return np.where(mask, level, np.nan)


def base_case() -> Any:
    return case_data.make_case(magnitude="m3", production=PRODUCTION, tolerance_pct=0.01)


def with_fills(case: Any, fills: tuple[tuple[Any, np.ndarray], ...]) -> Any:
    """El trabajo del caso con los rellenos ``(Fill, superficie)`` declarados."""
    plan = dataclasses.replace(case.job.plan, fills=tuple(fill for fill, _values in fills))
    return dataclasses.replace(case.job, plan=plan, fills=tuple(model.FillInput(fill.code, values) for fill, values in fills))


class _Calibrated(unittest.TestCase):
    """El caso calibrado una vez por clase."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = base_case()
        cls.calibration = fronts.calibrate_plan(cls.case.job)

    def excavation_of(self, index: int) -> np.ndarray:
        """La excavación calibrada del periodo ``index`` en toda la rejilla (``NaN`` fuera de la ventana), como la lee el MDT."""
        rows, cols = self.calibration.window
        full = np.full(self.case.job.grid.shape, np.nan)
        full[rows, cols] = self.calibration.excavations[index]
        return full


class PeriodMdtTest(_Calibrated):
    """El MDT de cada periodo con la excavación calibrada (RF-022-15)."""

    def test_without_fills_the_mdt_is_the_excavation_over_the_start(self) -> None:
        """RF-022-15: sin rellenos declarados, el MDT de cada periodo es la excavación sobre la partida (en la ventana) y la partida bit a bit **fuera de ella**, en toda la
        rejilla; el neto es el volumen excavado: ``−k × 100.000`` m³ dentro de la tolerancia de la calibración (0,01 % del periodo por acumulado) y es el paso de la excavación."""
        result = compose.compose(self.case.job, self.calibration)
        start = self.case.job.start
        rows, cols = self.calibration.window
        self.assertEqual(len(result.periods), 4)
        for index, period in enumerate(result.periods):
            self.assertEqual(period.period, f"a{index + 1}")
            self.assertEqual(period.mdt.shape, start.shape)
            self.assertTrue(np.array_equal(period.mdt[rows, cols], self.calibration.excavations[index]))
            outside = np.ones(start.shape, dtype=bool)
            outside[rows, cols] = False
            self.assertEqual(bits(period.mdt[outside]), bits(start[outside]))
            self.assertAlmostEqual(period.net_m3, -PRODUCTION * (index + 1), delta=0.0001 * PRODUCTION * (index + 1) + 1.0)
            by_step = {step.step: step for step in period.steps}
            self.assertEqual(tuple(step.step for step in period.steps), STEPS)
            self.assertAlmostEqual(by_step["excavation"].volume_m3, period.net_m3, delta=1e-6)
            self.assertEqual(by_step["start"].area_m2, start.size * CELL)
            self.assertEqual(by_step["start"].volume_m3, 0.0)
            for name in ("fill", "dump", "restoration"):
                self.assertEqual((by_step[name].area_m2, by_step[name].volume_m3), (0.0, 0.0))
            excavated = self.calibration.excavations[index] < start[rows, cols]
            self.assertEqual(by_step["excavation"].area_m2, float(np.count_nonzero(excavated)) * CELL)

    def test_the_excavation_grows_from_one_period_to_the_next(self) -> None:
        """RF-022-15: el MDT de un periodo nunca está por encima del de antes (sin rellenos): la excavación es acumulada."""
        result = compose.compose(self.case.job, self.calibration)
        for before, after in zip(result.periods, result.periods[1:], strict=False):
            self.assertTrue(np.all(after.mdt <= before.mdt))
            self.assertLess(after.net_m3, before.net_m3)

    def test_the_declared_fill_and_dump_have_their_analytic_area_and_volume(self) -> None:
        """RF-022-15, CE-022-05: con un relleno plano a 1.060 m sobre el dominio y una escombrera de 8 × 25 m a 10 m de altura (1.110 m) fuera de él y de la ventana de los frentes, declarados para el
        último periodo, el paso de la escombrera da **200 m² y 2.000 m³** (la cuenta a mano) y el del relleno, lo que sube desde la excavación hasta 1.060 m allí donde ésta es
        más baja (cuenta aparte, celda a celda, sobre la excavación calibrada); los otros periodos no cambian; cada paso suma al neto."""
        case = self.case
        domain = case_data.inside_rect(10.0, 110.0, 10.0, 110.0)
        block = case_data.inside_rect(112.0, 120.0, 20.0, 45.0)
        self.assertEqual(int(block.sum()) * CELL, 200.0)
        fill = model.Fill("r1", "Relleno del hueco", "fill", "a4", "Relleno plano")
        dump = model.Fill("e1", "Escombrera norte", "dump", "a4", "Escombrera")
        job = with_fills(case, ((fill, declared(domain, FILL_LEVEL)), (dump, declared(block, case_data.GROUND + 10.0))))
        result = compose.compose(job, self.calibration)
        plain = compose.compose(case.job, self.calibration)
        last = result.periods[3]
        by_step = {step.step: step for step in last.steps}
        self.assertEqual(by_step["dump"].area_m2, 200.0)
        self.assertAlmostEqual(by_step["dump"].volume_m3, 2000.0, delta=1e-6)
        excavation = self.excavation_of(3)
        low = domain & (excavation < FILL_LEVEL)
        self.assertGreater(int(low.sum()), 1000)
        self.assertEqual(by_step["fill"].area_m2, float(np.count_nonzero(low)) * CELL)
        self.assertAlmostEqual(by_step["fill"].volume_m3, float(np.sum(FILL_LEVEL - excavation[low])) * CELL, delta=1e-6)
        self.assertEqual(by_step["excavation"].volume_m3, {step.step: step for step in plain.periods[3].steps}["excavation"].volume_m3)
        direct = float(np.sum(last.mdt - case.job.start)) * CELL
        self.assertAlmostEqual(last.net_m3, direct, delta=1e-6)
        self.assertAlmostEqual(math.fsum(step.volume_m3 for step in last.steps), direct, delta=1e-6)
        for index in range(3):  # los periodos anteriores, como sin rellenos
            self.assertEqual(bits(result.periods[index].mdt), bits(plain.periods[index].mdt))
            self.assertEqual(result.periods[index].steps, plain.periods[index].steps)
        self.assertTrue(np.all(last.mdt[block] == case_data.GROUND + 10.0))
        inside_fill = domain & (excavation < FILL_LEVEL)
        self.assertTrue(np.all(last.mdt[inside_fill] == FILL_LEVEL))
        untouched = ~(domain | block)
        self.assertEqual(bits(last.mdt[untouched]), bits(case.job.start[untouched]))  # fuera del dominio y de la escombrera, la partida

    def test_a_fill_declared_for_a_period_is_only_in_that_period(self) -> None:
        """RF-022-15 (D-3): lo que se declara **para un periodo** compone el MDT de ese periodo y no pasa al siguiente por sí solo: la superficie declarada es la forma
        completa al final del periodo, y quien quiere que siga la declara también en el siguiente."""
        block = case_data.inside_rect(112.0, 120.0, 20.0, 45.0)
        dump = model.Fill("e1", "Escombrera", "dump", "a2", "Escombrera")
        result = compose.compose(with_fills(self.case, ((dump, declared(block, case_data.GROUND + 10.0)),)), self.calibration)
        self.assertEqual({step.step: step for step in result.periods[1].steps}["dump"].area_m2, 200.0)
        for index in (0, 2, 3):
            self.assertEqual({step.step: step for step in result.periods[index].steps}["dump"].area_m2, 0.0)
            self.assertTrue(np.all(result.periods[index].mdt[block] == case_data.GROUND))

    def test_a_fill_below_the_excavation_or_without_data_changes_nothing(self) -> None:
        """RF-022-15: un relleno por debajo de la excavación (1.010 m, bajo la final) no cambia nada y otro **sin dato** (``NaN``), tampoco."""
        domain = case_data.inside_rect(10.0, 110.0, 10.0, 110.0)
        below = model.Fill("r1", "Bajo", "fill", "a4", "Bajo")
        nothing = model.Fill("r2", "Nada", "fill", "a3", "Nada")
        job = with_fills(self.case, ((below, declared(domain, 1010.0)), (nothing, np.full(self.case.job.grid.shape, np.nan))))
        result = compose.compose(job, self.calibration)
        plain = compose.compose(self.case.job, self.calibration)
        for mine, theirs in zip(result.periods, plain.periods, strict=True):
            self.assertEqual(bits(mine.mdt), bits(theirs.mdt))
            self.assertEqual(mine.steps, theirs.steps)

    def test_the_restoration_is_prepared_as_a_step(self) -> None:
        """RF-022-16 (preparada para T17): una capa de restauración por periodo se pone la última, con ``máx``, y se anota en su paso."""
        rows, cols = self.calibration.window
        values = np.full((rows.stop - rows.start, cols.stop - cols.start), 1030.0)
        layer = surface.Layer("restoration", "Restaurada", values, rows, cols)
        result = compose.compose(self.case.job, self.calibration, restored={"a4": layer})
        plain = compose.compose(self.case.job, self.calibration)
        step = {item.step: item for item in result.periods[3].steps}["restoration"]
        low = self.excavation_of(3)[rows, cols] < 1030.0
        self.assertEqual(step.area_m2, float(np.count_nonzero(low)) * CELL)
        self.assertAlmostEqual(step.volume_m3, float(np.sum(1030.0 - self.calibration.excavations[3][low])) * CELL, delta=1e-6)
        self.assertEqual(bits(result.periods[2].mdt), bits(plain.periods[2].mdt))
        self.assertEqual({item.step: item for item in result.periods[2].steps}["restoration"].area_m2, 0.0)

    def test_a_restoration_layer_of_a_period_that_does_not_exist_is_rejected(self) -> None:
        layer = surface.Layer("restoration", "Restaurada", np.full((2, 2), 1030.0), slice(0, 2), slice(0, 2))
        with self.assertRaises(ValueError):
            compose.compose(self.case.job, self.calibration, restored={"a9": layer})
        with self.assertRaises(ValueError):
            compose.compose(self.case.job, self.calibration, restored={"a1": surface.Layer("fill", "x", np.full((2, 2), 1030.0), slice(0, 2), slice(0, 2))})


class RobustnessTest(_Calibrated):
    """Entradas intactas, determinismo, pasos y cancelación."""

    def job(self) -> Any:
        domain = case_data.inside_rect(10.0, 110.0, 10.0, 110.0)
        block = case_data.inside_rect(112.0, 120.0, 20.0, 45.0)
        fill = model.Fill("r1", "Relleno", "fill", "a4", "Relleno plano")
        dump = model.Fill("e1", "Escombrera", "dump", "a4", "Escombrera")
        return with_fills(self.case, ((fill, declared(domain, FILL_LEVEL)), (dump, declared(block, case_data.GROUND + 10.0))))

    def inputs(self, job: Any) -> str:
        return digest(job.start, *(item.surface for item in job.fills), *self.calibration.excavations)

    def test_no_input_changes_and_the_result_does_not_share_memory(self) -> None:
        """RF-022-15: ninguna superficie de entrada cambia (la partida, las declaradas y las excavaciones de la calibración: hash) y los MDT son arrays nuevos de solo lectura."""
        job = self.job()
        before = self.inputs(job)
        result = compose.compose(job, self.calibration)
        self.assertEqual(self.inputs(job), before)
        for period in result.periods:
            self.assertFalse(period.mdt.flags.writeable)
            self.assertFalse(np.shares_memory(period.mdt, job.start))
            for item in job.fills:
                self.assertFalse(np.shares_memory(period.mdt, item.surface))

    def test_the_same_inputs_give_the_same_bits(self) -> None:
        """RF-022-15: determinismo bit a bit: los MDT y las cifras de dos pasadas son idénticos."""
        job = self.job()
        first = compose.compose(job, self.calibration)
        second = compose.compose(job, self.calibration)
        self.assertEqual([bits(period.mdt) for period in first.periods], [bits(period.mdt) for period in second.periods])
        self.assertEqual([period.steps for period in first.periods], [period.steps for period in second.periods])
        self.assertEqual([period.net_m3 for period in first.periods], [period.net_m3 for period in second.periods])

    def test_closing_the_generator_midway_leaves_nothing(self) -> None:
        """RF-022-15, §5.3.2: cerrar a mitad no deja nada (ni escribe ni cambia una entrada) y la siguiente pasada es entera y da lo mismo."""
        job = self.job()
        before = self.inputs(job)
        steps = compose.compose_steps(job, self.calibration, budget_s=1e-9)  # una unidad por paso
        for _ in range(6):
            progress = next(steps)
            self.assertIsNone(progress.result)
        steps.close()
        self.assertEqual(self.inputs(job), before)
        self.assertEqual([bits(period.mdt) for period in compose.compose(job, self.calibration).periods],
                         [bits(period.mdt) for period in compose.compose(job, self.calibration).periods])

    def test_the_sink_takes_each_mdt_and_the_result_keeps_none(self) -> None:
        """RF-022-15, RNF-022-03: con un destino (``sink``), cada MDT se entrega al terminar su periodo (en orden, uno detrás de otro) y el resultado no los guarda (los MDT
        de muchos periodos no caben en memoria): lo demás, igual."""
        job = self.job()
        taken: list[tuple[str, bytes]] = []
        result = compose.compose(job, self.calibration, sink=lambda item: taken.append((item.period, bits(item.mdt))))
        kept = compose.compose(job, self.calibration)
        self.assertEqual([code for code, _data in taken], ["a1", "a2", "a3", "a4"])
        self.assertEqual([data for _code, data in taken], [bits(period.mdt) for period in kept.periods])
        self.assertTrue(all(period.mdt is None for period in result.periods))
        self.assertEqual([period.steps for period in result.periods], [period.steps for period in kept.periods])
        self.assertEqual(result.steps, tuple(step for period in kept.periods for step in period.steps))

    def test_the_calibration_and_the_job_must_be_of_the_same_plan(self) -> None:
        other = dataclasses.replace(self.case.job, plan=dataclasses.replace(self.case.job.plan, code="otro", name="Otro"))
        with self.assertRaises(ValueError):
            compose.compose(other, self.calibration)
        with self.assertRaises(TypeError):
            compose.compose(self.case.job, "no")  # type: ignore[arg-type]

    def test_the_progress_carries_the_result_in_the_last_step(self) -> None:
        job = self.job()
        last = None
        count = 0
        for last in compose.compose_steps(job, self.calibration, budget_s=1e-9):
            count += 1
        self.assertIsNotNone(last)
        self.assertIsInstance(last.result, compose.PlanMdt)
        self.assertGreater(count, 4)


class CostTest(unittest.TestCase):
    """Pasos de ≤ 0,05 s también con la rejilla del producto (RNF-022-03, §5.3.2)."""

    def test_each_step_of_a_3_2_million_cell_grid_is_short(self) -> None:
        """§5.3.2, RNF-022-03: con 1.610 × 1.960 celdas (3,2 millones), una ventana de 800 × 500 (400.000), un relleno de la rejilla entera con huella de 200.000 celdas y
        una escombrera, **cada unidad de trabajo** tarda ≤ 0,05 s y el total, lo medido (se anota)."""
        rng = np.random.default_rng(16)
        start = 1100.0 + rng.normal(0.0, 1.0, (1610, 1960))
        excavation = np.minimum(start[600:1100, 400:1200], 1050.0)
        fill_values = np.full(start.shape, np.nan)
        fill_values[700:1000, 500:1000] = 1070.0
        dump_values = np.full(start.shape, np.nan)
        dump_values[1300:1500, 1300:1500] = 1120.0
        layers = (surface.Layer("excavation", "Excavación", excavation, slice(600, 1100), slice(400, 1200)),
                  surface.Layer("fill", "Relleno", fill_values), surface.Layer("dump", "Escombrera", dump_values))
        runs: list[tuple[float, int, float]] = []
        found: list[Any] = []

        def measure() -> float:
            steps = surface.compose_mdt_steps(start, layers, cell_m2=1.0)
            longest, units, began = 0.0, 0, time.perf_counter()
            try:
                while True:
                    tick = time.perf_counter()
                    next(steps)
                    longest = max(longest, time.perf_counter() - tick)
                    units += 1
            except StopIteration as stop:
                found[:] = [stop.value]
            runs.append((longest, units, time.perf_counter() - began))
            return longest

        longest = least_of(measure, 0.05, max_attempts=5)  # el techo no cambia: con carga ajena a ratos se mide otra vez
        (result,) = found
        self.assertLessEqual(longest, 0.05, f"la unidad más larga tardó {longest:.3f} s (medidas: {[(round(a, 3), b, round(c, 2)) for a, b, c in runs]})")
        self.assertEqual(result.mdt.shape, start.shape)
        self.assertEqual(tuple(item.step for item in result.notes), STEPS)


# --- Leer las superficies declaradas ------------------------------------------------------------------------------------------------


GRID = gis.Grid(west=452_000.0, north=4_618_160.0, dx=2.0, dy=2.0, ncols=48, nrows=80)


def write_tif(path: Any, values: np.ndarray, grid: Any = GRID) -> Any:
    writer.write_geotiff(gis.Raster(grid, values, fx.CRS, fx.VERTICAL), path, profile="project")
    return surfaces.grid_source(path, name=path.stem, crs=fx.CRS, vertical=fx.VERTICAL)


class ReadDeclaredTest(unittest.TestCase):
    """Las superficies declaradas son de la misma rejilla (RF-022-15, RF-011-03)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = cls.enterClassContext(project_tmp("gb-022-t16-"))
        rows, cols = np.indices(GRID.shape, dtype=np.float64)
        cls.start_values = 600.0 + 0.01 * cols + 0.03 * rows
        cls.start = write_tif(cls.folder / "partida.tif", cls.start_values)
        cls.fill_values = cls.start_values + 5.0
        cls.fill_values[:10, :] = np.nan
        cls.fill = write_tif(cls.folder / "relleno.tif", cls.fill_values)

    def test_a_declared_surface_of_the_same_grid_is_read_as_it_is(self) -> None:
        """RF-022-15: una superficie declarada de la misma rejilla se lee **tal como está** (sin remuestrear; ``NaN`` sin dato), entera, de solo lectura."""
        found = compose.read_declared(self.fill, self.start, GRID)
        self.assertEqual(bits(found), bits(self.fill_values))
        self.assertFalse(found.flags.writeable)
        self.assertEqual(found.shape, GRID.shape)

    def test_a_constant_elevation_is_a_surface_over_the_whole_grid(self) -> None:
        """RF-022-15 (como la 011, RF-011-02): una cota constante vale y es esa cota en toda la rejilla."""
        constant = surfaces.constant_source(650.0, name="Cota 650", crs=fx.CRS, vertical=fx.VERTICAL)
        found = compose.read_declared(constant, self.start, GRID)
        self.assertTrue(np.all(found == 650.0))
        self.assertEqual(found.shape, GRID.shape)

    def test_another_grid_is_rejected_naming_the_surface(self) -> None:
        """RF-022-15, RF-011-03: una superficie declarada de otra rejilla (otro paso, otra esquina) se rechaza nombrándola, con la diferencia y la orden que la lleva a la
        rejilla del proyecto: ni se remuestrea ni se lee."""
        fine = dataclasses.replace(GRID, dx=1.0, dy=1.0, ncols=96, nrows=160)
        moved = dataclasses.replace(GRID, west=GRID.west + 2.0)
        for name, grid in (("fino", fine), ("movido", moved)):
            source = write_tif(self.folder / f"{name}.tif", np.full(grid.shape, 620.0), grid)
            with self.subTest(name), self.assertRaises(res_messages.ResError) as caught:
                compose.read_declared(source, self.start, GRID)
            self.assertEqual(caught.exception.code, "res.surfaces_mismatch")
            self.assertIn(name, caught.exception.text)

    def test_reading_goes_by_bands_and_can_be_closed(self) -> None:
        """§5.3.2: la lectura es un generador de pasos (una banda por paso) cancelable: cerrarlo a mitad no deja nada y el fichero queda cerrado."""
        steps = compose.read_declared_steps(self.fill, self.start, GRID)
        next(steps)
        steps.close()
        finished = compose.read_declared_steps(self.fill, self.start, GRID)
        units = 0
        try:
            while True:
                next(finished)
                units += 1
        except StopIteration as stop:
            found = stop.value
        self.assertGreaterEqual(units, 1)
        self.assertEqual(bits(found), bits(self.fill_values))


if __name__ == "__main__":
    unittest.main()
