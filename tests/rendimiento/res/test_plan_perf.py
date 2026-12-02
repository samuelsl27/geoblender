# SPDX-License-Identifier: GPL-3.0-or-later
"""Rendimiento de las fases y los avances (spec 022, T45; RNF-022-01, RNF-022-02, RNF-022-03, RNF-022-05 y RNF-022-06; plan 022 §7.3, ``tests/rendimiento/res``), con la forma de
``test_res_perf.py`` (011) y de ``test_pit_perf.py`` (018): los guiones de medida de ``plan.md`` §7.3 (que vivían en el *scratchpad* de la sesión del plan) y las medidas de las tareas T08 a
T30 convertidos en pruebas.

Se ejecuta con ``tools/check.py --rendimiento``, nunca en el «verde»: el Python de Blender (su numpy 2.3.4), en el PC de referencia de la spec 001 §5. Cada cifra se imprime en una línea
``RNF-022-nn: …`` con el equipo y el intérprete (``tools/check.py`` las recoge) y se compara con su presupuesto, **sin relajarlo**. Mediana de 5 la medida de las fases (RNF-022-01, spec 022
§5); **de 3** las del plan de avances, que cuestan decenas de segundos (``HEAVY_RUNS``).

**Datos** (``tests/support/plan_perf.py``, que no versiona ninguno): un recinto de 40 ha con celdas de 1 m (800 × 500 m, 400.000 celdas) con sus 20 fases, y una partición a mano de 20 fases con
≈ 32.000 vértices (bordes ondulados compartidos); y un plan de dos frentes (50/50) sobre la rejilla de 1.960 × 1.610 celdas de 1 m (3,2 M, la de ``res_perf``) con ocho unidades, 30 bancos (la
escalera rígida de 12 m sobre una capa de 80 m), un relleno, una escombrera y la restauración, **sin proyecto**: lo que cuesta el motor de la T30 (``advance_run.advance_calculate_steps``),
llevado como el temporizador del modal (``tests.support.plan_perf.drive``). Con proyecto, :class:`ProjectTest` monta el de la cantera de ``milestone_advance_prepare`` en una rejilla de esa misma
medida (las trece superficies, la columna de ocho unidades y los valores, escritos como un proyecto real) y mide preparar, calcular y crear.

- RNF-022-01 (:class:`PhasesTest`): definir las 20 fases con sus reglas, el vectorizado, la simplificación y los vértices, **y** simplificar y numerar una partición de ≈ 32.000 vértices (el
  tamaño de la spec: ≤ 50.000): ≤ 5 s en total (la suma de las dos medianas).
- RNF-022-02 (:class:`RunTest`): calibrar 4 periodos × 2 frentes con 8 unidades y 30 bancos sobre 3,2 M celdas, de punta a punta (calibrar, escribir y cubicar las excavaciones, las toneladas
  y la capacidad, componer, escribir y comprobar los MDT, las áreas y los momentos): ≤ 60 s en disco local; el progreso cada ≤ 1 s (la llamada más larga) y Esc a la mitad: la llamada más
  larga más cerrar los pasos ≤ 2 s, sin dejar nada. En ``Z:`` (:class:`NetworkTest`, con ``GEOBLENDER_NET_TEST_DIR``): ≤ 120 s.
- RNF-022-03 (:class:`RunTest`): componer el MDT de un avance, escribirlo, medir sus áreas y comprobarlo: ≤ 10 s por avance; lo que ocupa en disco cada avance (su excavación y su MDT):
  ≤ 25 MiB, con un terreno real y con **ruido a toda la precisión de un float64** (el peor caso: no comprime).
- RNF-022-05 (:class:`RunTest`): cada llamada del hilo de Blender mientras se calcula (cada ``next`` del generador con el presupuesto de la interfaz, 0,05 s), en tiempo de pared: ≤ 0,2 s; vale la
  **mejor** de las pasadas (la carga ajena solo empeora una medida, nunca la mejora) y se anotan todas. Sin margen: el del 25 % que Samuel aceptó para RNF-017-04 y RNF-018-06 no es de esta spec.
- RNF-022-06 (:class:`RunTest`, ``test_z_memory``): el pico de memoria adicional de ese cálculo (``tracemalloc``, con la de numpy, en una pasada **aparte**) ≤ 1,5 GB.

Lo que va a Blender (la tabla de 18.000 filas de RNF-022-04 y lo que cuesta la interfaz) es de ``tests/rendimiento/blender/perf_plan.py``.

**Además se anotan, sin presupuesto propio** (las pide el plan): el evaluador del kernel y la distancia por el recinto con 3,2 M celdas, la distancia con signo y los pesos de las fases
(:class:`PiecesTest`), y con proyecto preparar, calcular y crear los avances de 4 y de 8 periodos (:class:`ProjectTest`).
"""

from __future__ import annotations

import gc
import statistics
import tempfile
import time
import unittest
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import constraints_project as cp
from tests.support import gis_perf, network
from tests.support import plan_data as pdata
from tests.support import plan_perf as pp
from tests.support import quarry_fixtures as qfx
from tests.support.core_fixtures import FakeClock, make_settings, project_tmp
from tests.support.package import import_geoblender
from tests.support.resources import requires
from tests.unit.reserves import milestone_advance_create as create_tests
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import test_phases_vector as vt

advance_run = import_geoblender("reserves.advance_run")
calibrate = import_geoblender("reserves.advance_calibrate")
distance = import_geoblender("design.advance_distance")
figures = import_geoblender("reserves.advance_figures")
gis = import_geoblender("gis")
core_create = import_geoblender("core.project.create")
userdata_mod = import_geoblender("core.userdata")
versions_store = import_geoblender("core.versions.store")

PHASES_BUDGET_S = 5.0  # RNF-022-01
LOCAL_BUDGET_S = 60.0  # RNF-022-02, en disco local
NET_BUDGET_S = 120.0  # RNF-022-02, en Z:
PROGRESS_GAP_S = 1.0  # RNF-022-02: progreso cada ≤ 1 s
CANCEL_BUDGET_S = 2.0  # RNF-022-02: cancelación efectiva en ≤ 2 s
ADVANCE_BUDGET_S = 10.0  # RNF-022-03: componer el MDT de un avance y sus comprobaciones
DISK_BUDGET_BYTES = 25 * pp.MIB  # RNF-022-03
CALL_BUDGET_S = 0.2  # RNF-022-05: cada llamada del hilo de Blender
MEMORY_BUDGET_BYTES = int(1.5 * 1024**3)  # RNF-022-06
VERTICES_LIMIT = 50_000  # RNF-022-01
RUNS = 5  # spec 022 §5: mediana de 5
HEAVY_RUNS = 3
CANCEL_AT = 0.5  # Esc con el cálculo a la mitad
ADVANCE_PHASES = ("advance_compose", "advance_mdt", "advance_areas", "advance_checks")
"""Las fases del cálculo que son «el MDT de un avance y sus comprobaciones» (RNF-022-03)."""
MACHINE = gis_perf.MACHINE
number = gis_perf.number
count = gis_perf.count
report = gis_perf.report


def ms(value: float) -> str:
    return number(value * 1000.0, 0)


def median_of(runs: int, make: Callable[[], Any]) -> tuple[list[float], Any]:
    """``runs`` ejecuciones de ``make()`` (con la basura recogida antes de cada una): sus tiempos y el resultado de la última."""
    times: list[float] = []
    last = None
    for _ in range(runs):
        gc.collect()
        started = time.perf_counter()
        last = make()
        times.append(time.perf_counter() - started)
    return times, last


def line(times: list[float]) -> str:
    return f"mediana {number(statistics.median(times))} s de {len(times)} (mín. {number(min(times))}, máx. {number(max(times))})"


def seconds_of(run: pp.Driven, phases: tuple[str, ...]) -> float:
    """Lo que tardaron en pared las fases ``phases`` de una pasada."""
    found = run.by_phase()
    return sum(found.get(name, 0.0) for name in phases)


# --- RNF-022-01: las fases -----------------------------------------------------------------------------------------------------------------------


class PhasesTest(unittest.TestCase):
    """RNF-022-01: 20 fases con sus reglas, simplificadas y con sus vértices."""

    def test_twenty_phases_with_their_rules_simplified_and_numbered(self) -> None:
        """RNF-022-01, RF-022-01, RF-022-06, RF-022-07: definir 20 fases sobre 40 ha (las reglas de la malla de 1 m, el vectorizado, la simplificación a 2 m con topología y los vértices numerados)
        y simplificar y numerar una partición de 20 fases de ≈ 32.000 vértices (≤ 50.000), ≤ 5 s en total (la suma de las dos medianas de 5); Σ áreas = el recinto a ≤ 10⁻⁹ y los vértices que
        salen, ≤ 50.000."""
        case = pp.phases_case()
        times, last = median_of(RUNS, lambda: pp.run_phases(case))
        vt.check_partition(self, last.simplified, case.parts, pdata.ENCLOSURE_40HA_M2)
        partition, enclosure = pp.wavy_partition()
        before = sum(len(ring) for phase in partition.phases for polygon in phase.polygons for ring in polygon)

        def wavy() -> Any:
            return pp.vector.number_vertices(pp.topology.simplify(pp.topology.build_topology(partition, enclosure), pp.SIMPLIFY_M))

        wavy_times, numbered = median_of(RUNS, wavy)
        after = sum(len(phase.vertices) for phase in numbered.phases)
        self.assertEqual(len(numbered.phases), pp.PHASES)
        self.assertLessEqual(before, VERTICES_LIMIT)
        self.assertLessEqual(last.vertices, VERTICES_LIMIT)
        total = statistics.median(times) + statistics.median(wavy_times)
        parts = ", ".join(f"{name} {number(value)} s" for name, value in last.seconds.items())
        report(f"RNF-022-01: 20 fases sobre 40 ha (reglas con celdas de 1 m, vectorizado, simplificación a 2 m y {count(last.vertices)} vértices numerados: {parts}): {line(times)}; "
               f"una partición de 20 fases de {count(before)} vértices (grafo de arcos, simplificación a 2 m: {count(after)} vértices, y numeración): {line(wavy_times)}; en total "
               f"{number(total)} s (presupuesto {number(PHASES_BUDGET_S, 0)} s; {MACHINE})")
        self.assertLessEqual(total, PHASES_BUDGET_S)


# --- RNF-022-02, 03, 05 y 06: el plan de avances ---------------------------------------------------------------------------------------------


class PlanRuns:
    """La mezcla de las pruebas de un plan de 4 periodos × 2 frentes sobre 3,2 M celdas sin proyecto, preparado una vez por clase en ``cls.folder`` (la subclase dice dónde)."""

    WHERE = "en disco local"
    BUDGET_S = LOCAL_BUDGET_S
    prepared: Any
    folder: Path
    serial = 0

    @classmethod
    def make_folder(cls, stack: ExitStack) -> Path:
        return Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="gbp-")))

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        cls.folder = cls.make_folder(stack)
        cls.prepared = pp.synthetic_prepared(cls.folder)

    def calculate(self, **options: Any) -> pp.Driven:
        """Un cálculo entero (o hasta cerrarlo) con una carpeta de temporales nueva dentro de la de la clase."""
        type(self).serial += 1
        gc.collect()
        return pp.drive(advance_run.advance_calculate_steps(self.prepared, directory=self.folder / f"run{self.serial}"), **options)

    def leftovers(self) -> list[str]:
        """Los ficheros que quedan en las carpetas de cálculo (la partida de lo preparado está aparte, en la carpeta de la clase)."""
        return sorted(str(path.relative_to(self.folder)) for path in self.folder.glob("run*/**/*") if path.is_file())

    def test_calculate_four_periods_by_two_fronts(self) -> None:
        """RNF-022-02, RNF-022-03, RNF-022-05, RF-022-12 a 24, RF-022-29: calcular de punta a punta 4 periodos × 2 frentes (8 unidades y 30 bancos) sobre 3,2 M celdas: ≤ 60 s en disco local
        (≤ 120 s en ``Z:``; mediana de 3), el progreso cada ≤ 1 s, cada llamada del hilo de Blender ≤ 0,2 s (la mejor de las pasadas), componer, escribir y comprobar el MDT de un avance ≤ 10 s y
        cada avance (su excavación y su MDT) ≤ 25 MiB en disco. Anotado: el tiempo total, por fase y la llamada más larga."""
        runs: list[pp.Driven] = []
        sizes: list[dict[str, int]] = []
        for _ in range(HEAVY_RUNS):
            done = self.calculate()
            result = done.result
            self.assertIsInstance(result, advance_run.AdvanceCalculation)
            self.assertTrue(result.creatable)
            per_period: dict[str, int] = {}
            for item in result.outcome.grids:
                per_period[item.period] = per_period.get(item.period, 0) + item.path.stat().st_size
            sizes.append(per_period)
            result.discard()
            runs.append(done)
        totals = [run.wall_s for run in runs]
        longest = [run.longest_s for run in runs]
        advance = [seconds_of(run, ADVANCE_PHASES) / 4.0 for run in runs]
        by_phase = ", ".join(f"{name.removeprefix('advance_')} {number(value, 1)} s" for name, value in runs[-1].by_phase().items())
        slow = max(runs, key=lambda run: run.longest_s).longest_in()
        biggest = max(max(per.values()) for per in sizes)
        report(f"RNF-022-02: calcular 4 periodos × 2 frentes (8 unidades, 30 bancos, {count(pp.CELLS)} celdas) {self.WHERE}: {line(totals)} (presupuesto {number(self.BUDGET_S, 0)} s; "
               f"{len(runs[-1].calls)} llamadas; por fase, la última: {by_phase}); el progreso, como mucho cada {number(max(longest))} s (presupuesto {number(PROGRESS_GAP_S, 0)} s); {MACHINE}")
        report(f"RNF-022-05: cada llamada del hilo de Blender al calcular el plan {self.WHERE}: la más larga de cada pasada " + ", ".join(f"{ms(value)} ms" for value in longest)
               + " (en CPU del proceso: " + ", ".join(f"{ms(run.longest_cpu_s)} ms" for run in runs) + f"; la peor, «{slow[2][:60]}» de la fase «{slow[1].removeprefix('advance_')}»); vale la mejor, "
               f"{ms(min(longest))} ms (presupuesto {ms(CALL_BUDGET_S)} ms)")
        report(f"RNF-022-03: componer, escribir y comprobar el MDT de un avance (con sus áreas) {self.WHERE}: {line(advance)} por periodo (presupuesto {number(ADVANCE_BUDGET_S, 0)} s); en disco, "
               f"cada avance (su excavación y su MDT, con los datos del caso, que comprimen) ocupa como mucho {number(biggest / pp.MIB, 1)} MiB (presupuesto 25 MiB)")
        self.assertLessEqual(statistics.median(totals), self.BUDGET_S)
        self.assertLessEqual(max(longest), PROGRESS_GAP_S)
        self.assertLessEqual(max(advance), ADVANCE_BUDGET_S)
        self.assertLessEqual(biggest, DISK_BUDGET_BYTES)
        self.assertLessEqual(min(longest), CALL_BUDGET_S, f"la mejor de las pasadas pasa de {CALL_BUDGET_S} s: {slow}")

    def test_escape_half_way_leaves_nothing_and_stops_in_two_seconds(self) -> None:
        """RNF-022-02, RF-022-29: Esc con el cálculo a la mitad (cerrar los pasos) tarda, la llamada más larga más cerrar, ≤ 2 s y no deja ningún temporal ni nada en la carpeta de cálculo."""
        whole = self.calculate()
        whole.result.discard()
        half = max(1, int(len(whole.calls) * CANCEL_AT))
        times = []
        for _ in range(HEAVY_RUNS):
            done = self.calculate(stop_after=half)
            self.assertIsNone(done.result)
            times.append(done.longest_s + max(done.wall_s - sum(done.calls), 0.0))
            self.assertEqual(self.leftovers(), [], "un cálculo cancelado deja ficheros")
        report(f"RNF-022-02: Esc a la mitad del cálculo ({half} de {len(whole.calls)} llamadas) {self.WHERE}: la llamada más larga más cerrar los pasos, " + ", ".join(f"{number(value)} s" for value in times)
               + f" (presupuesto {number(CANCEL_BUDGET_S, 0)} s); no queda ningún fichero")
        self.assertLessEqual(max(times), CANCEL_BUDGET_S)


class RunTest(PlanRuns, unittest.TestCase):
    """RNF-022-02, 03, 05 y 06 en disco local."""

    def test_disk_of_an_advance_with_real_terrain_and_with_noise(self) -> None:
        """RNF-022-03: lo que ocupa en disco un avance (su MDT de la rejilla entera y su excavación en la ventana de la spec: el recinto de 40 ha) con un terreno real (colinas, ondulado y ruido de
        5 cm) y con ruido a toda la precisión de un float64 (el peor caso: no comprime), ≤ 25 MiB; la excavación sobre la rejilla entera se anota aparte."""
        with tempfile.TemporaryDirectory(prefix="gbd-") as base:
            folder = Path(base)
            real = pp.disk_bytes(pp.terrain_values(), folder)
            noisy = pp.disk_bytes(pp.noise_values(), folder)
            window_real = pp.disk_bytes(pp.terrain_values(500, 800), folder)
            window_noisy = pp.disk_bytes(pp.noise_values(500, 800), folder)
        worst = max(real + window_real, noisy + window_noisy)
        report(f"RNF-022-03: en disco, un MDT de la rejilla entera ({count(pp.CELLS)} celdas) ocupa {number(real / pp.MIB, 1)} MiB con un terreno real y {number(noisy / pp.MIB, 1)} MiB con ruido a toda la "
               f"precisión; su excavación en la ventana del recinto de 40 ha, {number(window_real / pp.MIB, 1)} y {number(window_noisy / pp.MIB, 1)} MiB: {number(worst / pp.MIB, 1)} MiB por avance en el "
               f"peor caso (presupuesto 25 MiB); con la excavación también sobre la rejilla entera (un frente que la cubra toda), {number((noisy + noisy) / pp.MIB, 1)} MiB: sale de la spec (recinto de 40 ha)")
        self.assertLessEqual(worst, DISK_BUDGET_BYTES)

    def test_z_memory(self) -> None:
        """RNF-022-06: el pico de memoria adicional de calcular 4 periodos × 2 frentes sobre 3,2 M celdas (``tracemalloc``, con la de numpy, en una pasada **aparte**: multiplica el tiempo) ≤ 1,5 GB,
        sobre lo ya preparado."""
        peak = gis_perf.peak_bytes(lambda: self.calculate().result.discard())
        report(f"RNF-022-06: pico de memoria adicional (tracemalloc, con la de numpy) de calcular 4 periodos × 2 frentes sobre {count(pp.CELLS)} celdas: {number(peak / 1e6, 0)} MB "
               f"(presupuesto {number(MEMORY_BUDGET_BYTES / 1e6, 0)} MB)")
        self.assertLessEqual(peak, MEMORY_BUDGET_BYTES)


@requires(network.NET, network.NET_HINT)
class NetworkTest(PlanRuns, unittest.TestCase):
    """RNF-022-02, 03 y 05 con los temporales y la partida en la carpeta de pruebas de la red (``GEOBLENDER_NET_TEST_DIR``, una subcarpeta propia que se borra al terminar)."""

    WHERE = "en Z:"
    BUDGET_S = NET_BUDGET_S

    @classmethod
    def make_folder(cls, stack: ExitStack) -> Path:
        return Path(stack.enter_context(network.net_tmp("gb-022-")))


# --- Las piezas del plan a escala ---------------------------------------------------------------------------------------------------------------


class PiecesTest(unittest.TestCase):
    """Lo que cuestan, con 3,2 M celdas, las piezas del motor (sin presupuesto propio: las pide el plan y las usa RNF-022-02)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        folder = cls.enterClassContext(tempfile.TemporaryDirectory(prefix="gbp-"))
        cls.prepared = pp.synthetic_prepared(Path(folder))
        cls.job = cls.prepared.job

    def test_the_kernel_the_distance_the_weights_and_the_signed_distance(self) -> None:
        """RNF-022-02, RNF-022-05, RF-022-10, RF-022-12, RF-022-14, RF-022-20: con 3,2 M celdas, preparar el evaluador del kernel de un frente y evaluarlo (≤ 0,4 s por evaluación, P-7), la distancia
        por el recinto de un frente (P-5), la distancia con signo de un contorno fijado y los pesos de las fases (una vez por plan), cada llamada de los pasos ≤ 0,2 s."""
        notes = []
        prepare = pp.drive(calibrate.KernelEvaluator.prepare_steps(self.job, "f1"))
        evaluator = prepare.result
        evaluations = {}
        for position in (evaluator.upper_m * 0.1, evaluator.upper_m * 0.5, evaluator.upper_m):
            seconds = []
            for _ in range(RUNS):
                started = time.perf_counter()
                steps = evaluator.evaluate_steps(position)
                try:
                    while True:
                        next(steps)
                except StopIteration:
                    pass
                seconds.append(time.perf_counter() - started)
            evaluations[position] = min(seconds)
        rows, cols = evaluator.window
        notes.append(f"preparar el evaluador de un frente (ventana de {rows.stop - rows.start} × {cols.stop - cols.start} celdas) {number(prepare.wall_s)} s en {len(prepare.calls)} llamadas, la más larga "
                     f"{ms(prepare.longest_s)} ms; cada evaluación " + ", ".join(f"{ms(value)} ms" for value in evaluations.values()))
        domain = np.ones((pp.ROWS, pp.COLS), dtype=bool)
        domain[400:1300:2, 800] = False
        seeds = np.zeros(domain.shape, dtype=bool)
        seeds[:, 0] = True
        geodesic = pp.drive(distance.geodesic_steps(domain, seeds, 1.0))
        notes.append(f"distancia por el recinto (16 vecinos, un muro con huecos que obliga a rodear) {number(geodesic.wall_s)} s, la llamada más larga {ms(geodesic.longest_s)} ms")
        inside = np.zeros((pp.ROWS, pp.COLS), dtype=bool)
        inside[300:1300, 200:1500] = True
        signed = pp.drive(distance.signed_distance_steps(inside, 1.0))
        notes.append(f"distancia con signo de un contorno fijado {number(signed.wall_s)} s, la llamada más larga {ms(signed.longest_s)} ms")
        weights = pp.drive(figures.phase_weights_steps(self.job))
        notes.append(f"pesos de las fases (una vez por plan) {number(weights.wall_s)} s, la llamada más larga {ms(weights.longest_s)} ms")
        report(f"RNF-022-02: con {count(pp.CELLS)} celdas: " + "; ".join(notes) + f"; {MACHINE}")
        self.assertLessEqual(max(evaluations.values()), 0.4)
        for name, run in (("preparar", prepare), ("distancia", geodesic), ("distancia con signo", signed), ("pesos", weights)):
            with self.subTest(pieza=name):
                self.assertLessEqual(run.longest_s, CALL_BUDGET_S, run.longest_in())


# --- Con proyecto ------------------------------------------------------------------------------------------------------------------------------


class ProjectTest(create_tests.CreateCase):
    """Preparar, calcular y crear los avances con un proyecto real de la rejilla de la spec (1.960 × 1.610 celdas de 1 m): el de la cantera de ``milestone_advance_prepare`` con sus trece superficies
    (la partida, la final, la restaurada, el relleno, la escombrera, la restaurada media y las siete bases de la columna de ocho unidades) escritas como rejillas del proyecto, sus fases A, B y C
    dibujadas y la partición creada; las fases miden 100 × 100 m (las ventanas de los frentes, pequeñas): lo que se mide aquí es lo que cuesta **el proyecto** (leer y comprobar las superficies,
    escribir los MDT y las excavaciones, la operación y sus tablas) a esa escala."""

    @classmethod
    def setUpClass(cls) -> None:
        super(cp.ConstraintsProjectCase, cls).setUpClass()  # el de unittest: se salta el proyecto de la cantera de 400 × 400 m
        cls.enterClassContext(cp.constraints_registered())
        folder = cls.enterClassContext(project_tmp("gb-022-perf-"))
        (folder / "proyectos").mkdir()
        cls.clock = FakeClock()
        west, south = qfx.BASE
        north = south + qfx.SIZE * qfx.STEP_M
        settings = make_settings(window=(west, north - pp.ROWS, west + pp.COLS, north), grid_step_m=1.0)
        cls.project = core_create.create_project(folder / "proyectos", settings, cp.SESSION, userdata_mod.UserData(folder / "u"), clock=cls.clock).project
        cls.addClassCleanup(cls.project.close)
        cls.root = Path(cls.project.root)
        cls.clock.advance(minutes=1)
        with cls.project.write_transaction() as conn:
            cls.v1, _revision = versions_store.create_version(conn, cls.project, feature="cantera", title="Cantera", reason="Spec 022, T45")
        cls.project.refresh_header()
        cls.grid = gis.Grid(west, north, 1.0, 1.0, pp.COLS, pp.ROWS)
        started = time.perf_counter()
        cls.populate()
        cls.built_s = time.perf_counter() - started

    def run_case(self, label: str, plan: Any, runs: int) -> tuple[list[float], list[pp.Driven], float]:
        """Preparar ``runs`` veces (no escribe nada), calcular otras tantas y crear con el último cálculo: los tiempos de preparar, los cálculos y lo que costó crear (s)."""
        restored = prep.dataset("restaurada_media")
        prepare_times = []
        prepared = None
        for _ in range(runs):
            gc.collect()
            started = time.perf_counter()
            prepared = self.prepare(plan, restored=restored)
            prepare_times.append(time.perf_counter() - started)
        calculations = []
        for index in range(runs):
            gc.collect()
            calculations.append(pp.drive(advance_run.advance_calculate_steps(prepared, directory=self.folder(f"{label}{index}"))))
        for done in calculations[:-1]:
            done.result.discard()
        result = calculations[-1].result
        self.assertTrue(result.creatable)
        gc.collect()
        started = time.perf_counter()
        created = self.create(result)
        create_s = time.perf_counter() - started
        self.assertTrue(created)
        return prepare_times, calculations, create_s

    def test_prepare_calculate_and_create_four_and_eight_periods(self) -> None:
        """RNF-022-02, RNF-022-05, RF-022-12 a 15, RF-022-25, RF-022-29: con un proyecto de 3,2 M celdas, preparar, calcular (mediana de 3) y crear los avances del plan de 4 periodos × 2 frentes:
        calcular y crear en ≤ 60 s en total y cada llamada del hilo de Blender al calcular ≤ 0,2 s (la mejor de las pasadas); y de uno de 8 periodos (sin presupuesto propio: una pasada)."""
        notes = []
        four = self.plan_of()
        prepare_times, calculations, create_s = self.run_case("p4_", four, HEAVY_RUNS)
        totals = [done.wall_s for done in calculations]
        longest = [done.longest_s for done in calculations]
        by_phase = ", ".join(f"{name.removeprefix('advance_')} {number(value, 1)} s" for name, value in calculations[-1].by_phase().items())
        notes.append(f"4 periodos × 2 frentes: preparar {line(prepare_times)}; calcular {line(totals)} ({len(calculations[-1].calls)} llamadas; por fase, la última: {by_phase}); crear {number(create_s)} s; "
                     f"calcular y crear {number(statistics.median(totals) + create_s)} s (presupuesto {number(LOCAL_BUDGET_S, 0)} s); la llamada más larga al calcular, "
                     + ", ".join(f"{ms(value)} ms" for value in longest))
        periods = tuple(prep.model.Period(f"a{n}", f"A{n}", "years", years=1.0) for n in range(1, 9))
        eight = self.plan_of(periods=periods, production_t=prep.PRODUCTION_T / 2.0)
        prepare_eight, calculation_eight, create_eight = self.run_case("p8_", eight, 1)
        notes.append(f"8 periodos × 2 frentes: preparar {number(prepare_eight[0])} s; calcular {number(calculation_eight[0].wall_s)} s ({len(calculation_eight[0].calls)} llamadas, la más larga "
                     f"{ms(calculation_eight[0].longest_s)} ms); crear {number(create_eight)} s")
        report(f"RNF-022-02: con un proyecto de {count(pp.CELLS)} celdas (se construyó en {number(self.built_s, 1)} s): " + "; ".join(notes) + f"; {MACHINE}")
        report("RNF-022-05: cada llamada del hilo de Blender al calcular con proyecto: la más larga de cada pasada de 4 periodos " + ", ".join(f"{ms(value)} ms" for value in longest)
               + f"; de 8 periodos, {ms(calculation_eight[0].longest_s)} ms (presupuesto {ms(CALL_BUDGET_S)} ms)")
        self.assertLessEqual(statistics.median(totals) + create_s, LOCAL_BUDGET_S)
        self.assertLessEqual(min(longest), CALL_BUDGET_S)
        self.assertLessEqual(calculation_eight[0].longest_s, CALL_BUDGET_S * 1.5)


if __name__ == "__main__":
    unittest.main()
