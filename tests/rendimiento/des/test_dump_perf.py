# SPDX-License-Identifier: GPL-3.0-or-later
"""Rendimiento de las escombreras y los rellenos de hueco (spec 031, T33; RNF-031-01, RNF-031-02, RNF-031-04 y RNF-031-05; plan 031 §7.3, ``tests/rendimiento/des``), con la forma de
``test_stockpiles_perf.py`` (016) y de ``test_pit_perf.py`` (018): los guiones de medida de ``plan.md`` §7.3 (que vivían en el *scratchpad* de la sesión del plan y en las verificaciones de la T08,
T09, T10, T11 y T23) convertidos en pruebas.

Se ejecuta con ``tools/check.py --rendimiento``, nunca en el «verde»: el Python de Blender (su numpy 2.3.4), en el PC de referencia de la spec 001 §5. Cada cifra se imprime en una línea
``RNF-031-nn: …`` con el equipo y el intérprete (``tools/check.py`` las recoge) y se compara con su presupuesto, **sin relajarlo** (mediana de 5, como la spec 031 §5). Los pasos se llevan como el
temporizador del modal (``tests.support.dump_perf.drive``: cada ``next`` con el presupuesto de la interfaz, 0,05 s, es una llamada del hilo de Blender).

**Datos** (``tests/support/dump_perf.py`` y ``dump_data.py``, T01 y T10, que no versionan ninguno): la rejilla de 3,2 M celdas de 1 m (la de ``res_perf``) con un terreno ondulado
(una ladera del 2 %, colinas de ±6 m, un ondulado de ±1,5 m y ruido de 30 cm: ≈ 20 % de las celdas en depresión, el caso malo del *priority-flood*); un destino de **50 ha** (800 × 625 m, la ventana de
631 × 806 = 0,51 M celdas) con un perfil de banco de 4 m, 36° y berma de 5 m y la cota máxima de coronación que da **20 tongadas** (20 puntos en la curva de capacidad); **1 y 10 zonas** «sin
relleno» de 40 × 40 m dentro del perímetro (el tope de zonas medidas es 10); y un relleno de hueco de 12 ha con 20 periodos (``dump_data.scale_hole_supports``).

- RNF-031-01 (:class:`ComputeTest`): la superficie, la curva de capacidad, lo que las restricciones le quitan y las depresiones (todo ``dump_store.compute_steps``, de la validación a las cifras) de un
  destino de 50 ha con 20 tongadas, con 1 y con 10 zonas: ≤ 30 s en disco local; el relleno de hueco de 20 periodos (:class:`HoleTest`). En ``Z:``, con un proyecto de escala en la red,
  :class:`NetworkProjectTest` (≤ 60 s de «Calcular» a «Crear»).
- RNF-031-02 (:class:`ClosingTest`): cerrar el destino a un volumen (la envolvente y la curva ya hechas, el volumen al 55 % de la capacidad): ≤ 15 s.
- RNF-031-04 (:class:`DepressionsTest`): la comprobación de depresiones (las dos pasadas del *priority-flood*, el etiquetado y la medida) sobre 3,2 M celdas: ≤ 10 s.
- RNF-031-05 (cada prueba de arriba y :class:`StageTest`): cada llamada del hilo de Blender del cálculo (cada ``next`` de los pasos), en CPU del proceso con un tic del reloj descontado (la resolución
  del reloj de CPU de Windows es de unos 16 ms; la pared se anota), ≤ 0,2 s; y Esc a mitad (cerrar los pasos con el cálculo a medias), ≤ 2 s y sin dejar nada. Las órdenes reales, dentro de Blender
  (``perf_dump.py``).

**Se anotan, sin presupuesto propio** (la spec no lo da): el pico de memoria de un destino (:meth:`ComputeTest.test_z_memory`), los estados de un destino en 20 periodos (:class:`StageTest`: lo que la T31
estimó en 1 s por estado) y lo que ocupa en disco una cadena de destinos (:class:`DiskTest`).
"""

from __future__ import annotations

import gc
import statistics
import time
import unittest
from collections.abc import Callable
from contextlib import ExitStack
from typing import Any, ClassVar

import numpy as np

from tests.support import dump_data as dd
from tests.support import dump_perf as dp
from tests.support import dump_project_perf as dpp
from tests.support import entity_perf as ep
from tests.support import gis_perf, network
from tests.support.core_fixtures import project_tmp
from tests.support.package import import_geoblender

hydro = import_geoblender("design.hydrology")
surface_mod = import_geoblender("design.dump_surface")
store_mod = import_geoblender("design.dump_store")
domain = import_geoblender("design.dump_domain")
entity_store = import_geoblender("design.entity_store")
stage_mod = import_geoblender("design.dump_stage_store")
dump_provenance = import_geoblender("design.provenance")
design_store = import_geoblender("design.store")

DUMP_BUDGET_S = 30.0  # RNF-031-01, en disco local
DUMP_NETWORK_BUDGET_S = 60.0  # RNF-031-01 en Z:
CLOSING_BUDGET_S = 15.0  # RNF-031-02
DEPRESSIONS_BUDGET_S = 10.0  # RNF-031-04
CALL_BUDGET_S = 0.2  # RNF-031-05: cada llamada del hilo de Blender
CANCEL_BUDGET_S = 2.0  # RNF-031-05: Esc
RUNS = 5  # spec 031 §5: mediana de 5
CLOSING_FRACTION = 0.55  # el volumen del cierre, en fracción de la capacidad de las 20 tongadas
MACHINE = gis_perf.MACHINE
number = gis_perf.number
count = gis_perf.count
report = gis_perf.report
MIB = 1024**2


def ms(value: float) -> str:
    return number(value * 1000.0, 0)


def median_line(times: list[float]) -> str:
    return gis_perf.median_line(times)


class Runs:
    """Las :data:`RUNS` pasadas de unos pasos del dominio llevados como el temporizador del modal (con la basura recogida antes de cada una): el total de cada una, la llamada más larga de todas (CPU y pared) y
    el último resultado."""

    def __init__(self, make: Callable[[], Any], runs: int = RUNS) -> None:
        self.driven: list[dp.Driven] = []
        for _ in range(runs):
            gc.collect()
            self.driven.append(dp.drive(make()))

    @property
    def times(self) -> list[float]:
        return [item.wall_s for item in self.driven]

    @property
    def median(self) -> float:
        return statistics.median(self.times)

    @property
    def result(self) -> Any:
        return self.driven[-1].result

    @property
    def longest_cpu(self) -> float:
        """La llamada más larga de todas las pasadas, en CPU del proceso."""
        return max(item.longest_cpu_s for item in self.driven)

    @property
    def longest_wall(self) -> float:
        return max(item.longest_s for item in self.driven)

    @property
    def best_wall(self) -> float:
        """La llamada más larga de la **mejor** pasada (la carga ajena solo empeora una medida)."""
        return min(item.longest_s for item in self.driven)

    @property
    def calls(self) -> int:
        return len(self.driven[-1].calls)

    def calls_line(self) -> str:
        return (f"{count(self.calls)} llamadas del hilo de Blender, la más larga de las {len(self.driven)} pasadas {ms(self.longest_cpu)} ms de CPU (un tic del reloj, {ms(dp.CLOCK_TICK_S)} ms, "
                f"descontado) y {ms(self.longest_wall)} ms de pared (la mejor pasada, {ms(self.best_wall)} ms)")


def esc_in_the_middle(make: Callable[[], Any]) -> tuple[float, float, int, int]:
    """Esc a la mitad: lleva unos pasos hasta la mitad de sus llamadas (las que dio una pasada completa) y los cierra: la llamada más larga hasta entonces, lo que tardó en cerrar, la mitad y el total."""
    gc.collect()
    total = len(dp.drive(make()).calls)
    steps = make()
    longest = 0.0
    half = total // 2
    for _ in range(half):
        began = time.perf_counter()
        next(steps)
        longest = max(longest, time.perf_counter() - began)
    began = time.perf_counter()
    steps.close()
    closing = time.perf_counter() - began
    return longest, closing, half, total


# --- RNF-031-01 y RNF-031-05: el destino --------------------------------------------------------------------


class ComputeTest(unittest.TestCase):
    """RNF-031-01 y RNF-031-05 con un destino de 50 ha con 20 tongadas sobre 3,2 M celdas: la superficie, la curva de capacidad, lo que quitan las zonas y las depresiones, con 1 y con 10 zonas."""

    def compute(self, zones: int, metric: str = "exact") -> tuple[Runs, Any]:
        job = dp.scale_job(zones, metric=metric)
        return Runs(lambda: store_mod.compute_steps(job)), job

    def check(self, runs: Runs, job: Any, zones: int, metric: str) -> None:
        outcome = runs.result
        self.assertEqual(len(outcome.curve), dp.TONGADAS, "la curva no tiene las 20 tongadas: no mide lo que dice")
        self.assertEqual(len(outcome.lost), min(zones, 10))
        self.assertTrue(outcome.footprint.any())
        way = "con la envolvente euclídea exacta" if metric == "exact" else f"con la envolvente «{metric}»"
        report(f"RNF-031-01: destino de 50 ha con {len(outcome.curve)} tongadas ({count(int(outcome.footprint.sum()))} celdas de huella; capacidad "
               f"{count(round(outcome.curve[-1].volume_m3))} m³) y {zones} zona{'s' if zones != 1 else ''} «sin relleno» {way}, sobre {count(dd.SCALE_ROWS * dd.SCALE_COLS)} celdas de 1 m: "
               f"superficie, curva, capacidad perdida ({len(outcome.lost)} zonas medidas una a una) y depresiones ({len(outcome.depressions)} listadas), de la validación a las "
               f"cifras, disco local, {MACHINE}: {median_line(runs.times)}; presupuesto {number(DUMP_BUDGET_S, 0)} s")
        report(f"RNF-031-05: «Calcular» del destino de 50 ha con {zones} zona{'s' if zones != 1 else ''} ({metric}): {runs.calls_line()}; presupuesto {ms(CALL_BUDGET_S)} ms")
        self.assertLessEqual(runs.median, DUMP_BUDGET_S)
        self.assertLessEqual(runs.longest_cpu - dp.CLOCK_TICK_S, CALL_BUDGET_S)

    def test_a_one_zone(self) -> None:
        """RNF-031-01, RNF-031-05, RF-031-03, RF-031-04, RF-031-07, RF-031-08: un destino de 50 ha con 20 tongadas y **una** zona «sin relleno» sobre 3,2 M celdas, la superficie, la curva de capacidad,
        la capacidad perdida y las depresiones de la validación a las cifras: ≤ 30 s en disco local (mediana de 5); cada llamada del hilo de Blender ≤ 0,2 s de CPU."""
        runs, job = self.compute(1)
        self.check(runs, job, 1, "exact")

    def test_b_ten_zones(self) -> None:
        """RNF-031-01, RNF-031-05, RF-031-07: el mismo destino con **diez** zonas (el tope de zonas medidas una a una: 22 envolventes), ≤ 30 s en disco local (mediana de 5), y cada llamada del hilo de
        Blender ≤ 0,2 s de CPU. Es el caso caro de la spec: el plan estimó ≈ 25 s de los 30."""
        runs, job = self.compute(10)
        self.check(runs, job, 10, "exact")

    def test_c_ten_zones_with_the_chamfer_envelope(self) -> None:
        """RNF-031-01 (se anota, sin presupuesto propio): con la envolvente *chamfer* 5 × 5 (la rápida, ≈ 6 veces menos por envolvente) los mismos diez zonas dan lo que ahorra cambiar de métrica; el
        presupuesto es el de siempre (≤ 30 s)."""
        runs, job = self.compute(10, "chamfer5")
        self.check(runs, job, 10, "chamfer5")

    def test_d_esc_in_the_middle_of_the_calculation(self) -> None:
        """RNF-031-05, RF-031-23: Esc a la mitad del cálculo del destino de 50 ha con 10 zonas (cerrar los pasos con la mitad de las llamadas dadas): la llamada más larga más lo que tarda en cerrar ≤ 2 s,
        y las entradas no cambian (el apoyo, bit a bit)."""
        job = dp.scale_job(10)
        before = dd.sha256_of(job.support)
        longest, closing, half, total = esc_in_the_middle(lambda: store_mod.compute_steps(job))
        self.assertEqual(dd.sha256_of(job.support), before)
        report(f"RNF-031-05: Esc a la mitad del cálculo del destino de 50 ha con 10 zonas ({half} de {total} llamadas; {MACHINE}): la llamada más larga {ms(longest)} ms más {ms(closing)} ms de cerrar "
               f"= {ms(longest + closing)} ms; presupuesto {number(CANCEL_BUDGET_S, 0)} s")
        self.assertLessEqual(longest + closing, CANCEL_BUDGET_S)

    def test_z_memory(self) -> None:
        """RNF-031-01 (se anota, sin presupuesto propio: la spec 031 no da uno): el pico de memoria adicional del cálculo del destino de 50 ha con una zona (``tracemalloc``, con la de numpy, en una pasada
        aparte): hallazgo 4 de la T10, «del orden de 150 MB» (medido entonces con otra rejilla de varios millones de celdas)."""
        job = dp.scale_job(1)
        peak = gis_perf.peak_bytes(lambda: dp.drive(store_mod.compute_steps(job)))
        report(f"RNF-031-01: pico de memoria adicional del cálculo de un destino de 50 ha con una zona sobre {count(dd.SCALE_ROWS * dd.SCALE_COLS)} celdas (tracemalloc, con la de numpy; sin "
               f"presupuesto en la spec; {MACHINE}): {number(peak / MIB, 0)} MiB")
        self.assertGreater(peak, 0)


# --- RNF-031-01: un relleno de hueco ---------------------------------------------------------------------------


class HoleTest(unittest.TestCase):
    """RNF-031-01 (RF-031-18): la capacidad de un relleno de hueco de 12 ha en 20 periodos sobre 3,2 M celdas, **por periodo** (A7)."""

    def test_a_hole_with_twenty_periods(self) -> None:
        """RNF-031-01, RNF-031-05, RF-031-18: la capacidad de cada uno de los 20 periodos de un relleno de hueco de 12 ha (la excavación baja 60 m en 20 periodos: una envolvente y una curva por
        periodo, la superficie del último y las depresiones), de la validación a las cifras, ≤ 30 s (mediana de 5) y cada llamada del hilo de Blender ≤ 0,2 s de CPU."""
        job = dp.scale_hole_job(20)
        runs = Runs(lambda: store_mod.compute_steps(job))
        outcome = runs.result
        capacities = [figure.value for figure in outcome.figures if figure.key == "des.dump_capacity_m3"]
        report(f"RNF-031-01: relleno de hueco de 12 ha con 20 periodos sobre {count(dd.SCALE_ROWS * dd.SCALE_COLS)} celdas (la capacidad de cada periodo, la superficie del último y las "
               f"depresiones; {len(capacities)} cifras de capacidad; disco local; {MACHINE}): {median_line(runs.times)}; presupuesto {number(DUMP_BUDGET_S, 0)} s")
        report(f"RNF-031-05: «Calcular» del relleno de hueco con 20 periodos: {runs.calls_line()}; presupuesto {ms(CALL_BUDGET_S)} ms")
        self.assertEqual(len(capacities), 20, "una capacidad por periodo")
        self.assertTrue(all(earlier < later for earlier, later in zip(capacities[:20], capacities[1:20], strict=False)), "la capacidad crece con el frente de excavación")
        self.assertLessEqual(runs.median, DUMP_BUDGET_S)
        self.assertLessEqual(runs.longest_cpu - dp.CLOCK_TICK_S, CALL_BUDGET_S)


# --- RNF-031-02: el cierre a un volumen ---------------------------------------------------------------------


class ClosingTest(unittest.TestCase):
    """RNF-031-02: cerrar el destino de 50 ha a un volumen (RF-031-05)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = dp.scale_job(0)
        cells = domain.cells_of(cls.job)
        cls.envelope = surface_mod.compute_envelope(cells, cls.job.support, cls.job.profile, "exact")
        cls.curve = surface_mod.compute_capacity_curve(cls.envelope, max_crown_m=cls.job.spec.max_crown_m, min_thickness_m=dp.MIN_DEPTH_M)
        cls.capacity = cls.curve[-1].volume_m3

    def closing(self) -> Any:
        return surface_mod.close_to_volume_steps(self.envelope, self.curve, self.capacity * CLOSING_FRACTION, min_thickness_m=dp.MIN_DEPTH_M, min_crest_distance_m=dp.PROFILE_BERM_M,
                                                 name="Destino de escala")

    def test_closing_to_a_volume_in_fifteen_seconds(self) -> None:
        """RNF-031-02, RNF-031-05, RF-031-05, CE-031-02: cerrar el destino de 50 ha (20 tongadas, 3,2 M celdas, la envolvente y la curva ya hechas) a un volumen del 55 % de su capacidad, a ≤ 0,1 %
        (D-9): ≤ 15 s (mediana de 5), el banco parcial entre las anclas y cada llamada del hilo de Blender ≤ 0,2 s de CPU."""
        runs = Runs(self.closing)
        closed = runs.result
        self.assertLessEqual(abs(closed.error), 1e-3)
        self.assertTrue(closed.partial, "el volumen coincidió con una coronación de la curva: no mide el banco parcial")
        report(f"RNF-031-02: cerrar el destino de 50 ha con {len(self.curve)} tongadas a un volumen de {count(round(closed.requested_m3))} m³ (el {number(CLOSING_FRACTION * 100, 0)} % de la capacidad; "
               f"error {number(closed.error * 100, 4)} %, {closed.evaluations} evaluaciones de V(δ), banco parcial desplazado {number(closed.shift_m, 2)} m; sobre "
               f"{count(dd.SCALE_ROWS * dd.SCALE_COLS)} celdas; {MACHINE}): {median_line(runs.times)}; presupuesto {number(CLOSING_BUDGET_S, 0)} s")
        report(f"RNF-031-05: cerrar el destino a un volumen: {runs.calls_line()}; presupuesto {ms(CALL_BUDGET_S)} ms")
        self.assertLessEqual(runs.median, CLOSING_BUDGET_S)
        self.assertLessEqual(runs.longest_cpu - dp.CLOCK_TICK_S, CALL_BUDGET_S)

    def test_the_whole_destination_closed_to_a_volume_with_one_zone(self) -> None:
        """RNF-031-01, RNF-031-02, RF-031-05: el cálculo **entero** del destino de 50 ha con una zona cerrado a un volumen (la envolvente, la curva, lo perdido, el cierre y las depresiones, de la
        validación a las cifras) ≤ 30 s (mediana de 5): lo que cuesta de «Calcular» a «Crear» la orden con ese cierre."""
        job = dp.scale_job(1, closing="volume", target_m3=self.capacity * CLOSING_FRACTION)
        runs = Runs(lambda: store_mod.compute_steps(job))
        outcome = runs.result
        report(f"RNF-031-01: el destino de 50 ha con una zona **cerrado a un volumen** de {count(round(self.capacity * CLOSING_FRACTION))} m³, entero (envolvente, curva, capacidad perdida, cierre y "
               f"depresiones; {MACHINE}): {median_line(runs.times)}; presupuesto {number(DUMP_BUDGET_S, 0)} s")
        self.assertTrue(outcome.footprint.any())
        self.assertLessEqual(runs.median, DUMP_BUDGET_S)
        self.assertLessEqual(runs.longest_cpu - dp.CLOCK_TICK_S, CALL_BUDGET_S)


# --- RNF-031-04: las depresiones ---------------------------------------------------------------------------


class DepressionsTest(unittest.TestCase):
    """RNF-031-04: la comprobación de depresiones del destino sobre toda la rejilla de 3,2 M celdas (A6)."""

    def test_the_check_of_the_whole_grid_in_ten_seconds(self) -> None:
        """RNF-031-04, RNF-031-05, RF-031-08, CE-031-05: la comprobación de depresiones de un destino de 50 ha sobre 3,2 M celdas (las dos pasadas del *priority-flood*, el etiquetado y la medida de lo
        que crea el montículo) ≤ 10 s (mediana de 5) y cada llamada del hilo de Blender ≤ 0,2 s de CPU."""
        found = [dp.scale_check() for _ in range(RUNS)]
        times = [item.seconds for item in found]
        longest = max(item.longest_step_s for item in found)
        flood = statistics.median(item.flood_s for item in found)
        report(f"RNF-031-04: la comprobación de depresiones de un destino de 50 ha sobre {count(dd.SCALE_ROWS * dd.SCALE_COLS)} celdas de 1 m (dos pasadas del priority-flood, {number(flood, 2)} s "
               f"de mediana, el etiquetado y la medida; {count(found[-1].created)} depresiones creadas; {found[-1].steps} llamadas, la más larga {ms(longest)} ms de pared; disco local; {MACHINE}): "
               f"{median_line(times)}; presupuesto {number(DEPRESSIONS_BUDGET_S, 0)} s")
        self.assertGreater(found[-1].created, 0, "el montículo no crea ninguna depresión: no mide el etiquetado")
        self.assertLessEqual(statistics.median(times), DEPRESSIONS_BUDGET_S)
        self.assertLessEqual(longest, CALL_BUDGET_S * 2)

    def test_reusing_the_level_of_the_support_saves_one_pass(self) -> None:
        """RNF-031-04 (se anota, sin presupuesto propio): con el nivel de llenado del apoyo ya hecho (el apoyo del destino siguiente de una cadena es la superficie del anterior) la comprobación ahorra
        una pasada; el presupuesto es el de siempre (≤ 10 s)."""
        found = [dp.scale_check(reuse_support_level=True) for _ in range(RUNS)]
        times = [item.seconds for item in found]
        report(f"RNF-031-04: la misma comprobación con el nivel de llenado del apoyo ya hecho (una pasada menos): {median_line(times)}; presupuesto {number(DEPRESSIONS_BUDGET_S, 0)} s; {MACHINE}")
        self.assertLessEqual(statistics.median(times), DEPRESSIONS_BUDGET_S)

    def test_the_flood_pass_costs_the_same_per_cell_as_the_plan_measured(self) -> None:
        """RNF-031-04 (se anota): una pasada del *priority-flood* a 250.000 y a 1.000.000 de celdas (el guion del plan §7.3 recreado en la T10: 0,88 y 0,94 µs por celda) y lo que da a 3,2 M celdas
        extrapolado."""
        lines = []
        for rows, cols in ((500, 500), (1000, 1000)):
            got = dp.measure_flood(rows, cols)
            lines.append(f"{count(got.cells)} celdas {number(got.seconds, 3)} s ({number(got.us_per_cell, 3)} µs por celda, {count(got.depressed)} en depresión)")
        extrapolated = got.us_per_cell * dd.SCALE_ROWS * dd.SCALE_COLS / 1e6
        report(f"RNF-031-04: una pasada del priority-flood (heapq, 4 vecinos, por pasos): {'; '.join(lines)}; extrapolada a {count(dd.SCALE_ROWS * dd.SCALE_COLS)} celdas, {number(extrapolated, 2)} s; "
               f"{MACHINE}")
        self.assertLessEqual(extrapolated, DEPRESSIONS_BUDGET_S)


# --- RNF-031-05: los estados ---------------------------------------------------------------------------------


class StageTest(unittest.TestCase):
    """RNF-031-05 (RF-031-17): el estado de un destino de 50 ha al final de cada uno de 20 periodos (A13)."""

    def test_the_state_of_a_dump_in_twenty_periods_one_call_under_two_tenths_of_a_second(self) -> None:
        """RNF-031-05, RF-031-17: el estado de un destino de 50 ha al final de cada uno de 20 periodos (la envolvente una vez y un cierre al volumen acumulado por periodo) sobre 3,2 M celdas: cada
        llamada del hilo de Blender ≤ 0,2 s de CPU y Esc a mitad ≤ 2 s. El total se anota, sin presupuesto (la T31 estimó 1 s por estado, HIPÓTESIS)."""
        job, stage = dp.scale_stage_job(20)
        runs = Runs(lambda: dp.stage_steps(stage), runs=3)
        outcome = runs.result
        self.assertEqual(len(outcome.rows), 20)
        longest, closing, half, total = esc_in_the_middle(lambda: dp.stage_steps(stage))
        report(f"RNF-031-05: el estado de un destino de 50 ha al final de 20 periodos sobre {count(dd.SCALE_ROWS * dd.SCALE_COLS)} celdas ({MACHINE}): total {median_line(runs.times)} "
               f"({number(runs.median / 20, 2)} s por estado; sin presupuesto en la spec); {runs.calls_line()}; presupuesto {ms(CALL_BUDGET_S)} ms; Esc a mitad ({half} de {total} llamadas): "
               f"{ms(longest)} ms + {ms(closing)} ms de cerrar; presupuesto {number(CANCEL_BUDGET_S, 0)} s")
        self.assertLessEqual(runs.longest_cpu - dp.CLOCK_TICK_S, CALL_BUDGET_S)
        self.assertLessEqual(longest + closing, CANCEL_BUDGET_S)
        del job


# --- RNF-031-01 con proyecto: en disco local y en Z: ------------------------------------------------------


class ProjectTest(unittest.TestCase):
    """Un proyecto de escala por clase (3,2 M celdas, V01 con las máscaras al día, las diez zonas «sin relleno» declaradas y la capa de perímetros): «Calcular» y «Crear» el destino de 50 ha con 20
    tongadas como lo hace la orden (``steps.dump_run`` y ``Calculation.create``: leer el apoyo y las máscaras del proyecto, calcular, escribir la superficie entera, los datos, las tablas y las cifras)."""

    BUDGET_S = DUMP_BUDGET_S
    RUNS = RUNS
    WHERE = "con el proyecto en disco local"
    ZONES = 10
    data: ClassVar[Any]
    crown: ClassVar[float]
    counter = 0

    @classmethod
    def make_project(cls) -> Any:
        return cls.enterClassContext(dpp.scale_project(zones=cls.ZONES))

    @classmethod
    def setUpClass(cls) -> None:
        cls.data = cls.make_project()
        cls.crown = dpp.crown_m(zones=cls.ZONES)

    @classmethod
    def fresh(cls, label: str) -> str:
        cls.counter += 1
        return f"{label} {cls.counter}"

    def dump(self, **changes: Any) -> dpp.Made:
        """«Calcular» y «Crear» el destino de 50 ha con un nombre nuevo y lo **descarta** (con lo que encadena la orden: la capa de entidades) para repetir con la misma partida."""
        self.data.clock.advance(minutes=1)
        made = dpp.calculate_and_create(self.data, dpp.dump_request(self.fresh("Destino"), group="Destino de escala", max_crown_m=self.crown, **changes))
        self.data.clock.advance(minutes=1)
        ep.finish(entity_store.discard_entity_steps(self.data.project, self.data.v1.uid, made.calculation.entity.code, reason="Medición de rendimiento"))
        return made

    def test_the_dump_of_50_ha_from_calculate_to_create(self) -> None:
        """RNF-031-01, RNF-031-05, RF-031-01, RF-031-07, RF-031-19, RF-015-29: «Calcular» y «Crear» el destino de 50 ha con 20 tongadas y diez zonas «sin relleno» sobre 3,2 M celdas, con el proyecto
        (disco local, o la carpeta de pruebas de ``Z:`` en :class:`NetworkProjectTest`): leer, calcular, escribir la superficie entera y las tablas, ≤ 30 s en disco local y ≤ 60 s en ``Z:``
        (mediana); cada llamada del hilo de Blender de «Calcular» ≤ 0,2 s de CPU."""
        self.dump()  # calienta la caché de lectura y no cuenta
        found = []
        for _ in range(self.RUNS):
            gc.collect()
            found.append(self.dump())
        last = found[-1]
        times = [item.total_s for item in found]
        worst = max(item.calls.longest_cpu_s for item in found)
        outcome = last.calculation.outcome
        self.assertEqual(len(outcome.curve), dp.TONGADAS, "la curva no tiene las 20 tongadas")
        self.assertEqual(len(outcome.lost), self.ZONES, "no mide las diez zonas")
        report(f"RNF-031-01: destino de 50 ha con {len(outcome.curve)} tongadas y {self.ZONES} zonas «sin relleno» sobre {count(dd.SCALE_ROWS * dd.SCALE_COLS)} celdas de 1 m, de «Calcular» (leer el apoyo "
               f"y las máscaras, calcular) a «Crear» (escribir la superficie entera, los datos, las tablas y las cifras; {self.WHERE}; {MACHINE}): {median_line(times)}; «Calcular» "
               f"{number(statistics.median(item.calculate_s for item in found), 2)} s y «Crear» {number(statistics.median(item.create_s for item in found), 2)} s de mediana; "
               f"{number(last.disk_bytes / MIB, 1)} MiB en disco; presupuesto {number(self.BUDGET_S, 0)} s")
        report(f"RNF-031-05: «Calcular» del destino de 50 ha {self.WHERE}: {last.calls.count} llamadas del hilo de Blender, la más larga de las {len(found)} pasadas {ms(worst)} ms de CPU (un tic del "
               f"reloj, {ms(dp.CLOCK_TICK_S)} ms, descontado) y {ms(max(item.calls.longest_s for item in found))} ms de pared; presupuesto {ms(CALL_BUDGET_S)} ms")
        self.assertLessEqual(statistics.median(times), self.BUDGET_S)
        self.assertLessEqual(worst - dp.CLOCK_TICK_S, CALL_BUDGET_S)


class NetworkProjectTest(ProjectTest):
    """RNF-031-01 con el proyecto en la carpeta de pruebas de la red (``Z:``): ≤ 60 s (``GEOBLENDER_NET_TEST_DIR``, a mano; sin ella, se omite; nunca la de los expedientes de clientes) en una subcarpeta
    temporal propia que se borra al terminar, con los datos de usuario en disco local (como en un puesto). Cada ejecución escribe una superficie de unos 20 MB en la red: mediana de 3."""

    BUDGET_S = DUMP_NETWORK_BUDGET_S
    RUNS = 3
    WHERE = "con el proyecto en la carpeta de pruebas de la red (Z:)"

    @classmethod
    def make_project(cls) -> Any:
        if not network.net_available():
            raise unittest.SkipTest(network.NET_HINT)
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        remote = stack.enter_context(network.net_tmp("gb-031-t33-"))
        local = stack.enter_context(project_tmp("gb-031-u-"))
        return stack.enter_context(dpp.scale_project(folder=remote, userdata=local / "u", zones=cls.ZONES))


# --- El disco: una cadena de destinos y de los estados ------------------------------------------------------


class DiskTest(unittest.TestCase):
    """Lo que ocupa en disco una cadena de destinos y sus estados (se anota, sin presupuesto: la spec 031 no da uno; el de las entidades de la 015 y la 016 es de ≤ 25 MiB por superficie entera)."""

    def test_a_chain_of_dumps_and_the_twenty_states_of_one(self) -> None:
        """RF-031-01, RF-031-17, RF-031-19, RF-015-29 (se anota): el destino de 50 ha y tres de 4 ha que parten de la superficie del anterior (de cada superficie parte una entidad), con lo que crece la
        base del proyecto y lo que pesan los ficheros nuevos de ``rasters/`` de cada uno (la superficie entera de 3,2 M celdas, ``entity_surface``); y las 20 rejillas de estado (la ventana del
        destino con ``NaN`` fuera, en su temporal: P-4 las estimó en 1 a 4 MB) del destino de 50 ha."""
        with dpp.scale_project(zones=0) as data:
            crown = dpp.crown_m()
            made = []
            start = dpp.dperf.START
            groups = ("Destino de escala", *(f"Destino de la cadena {number_}" for number_ in range(1, len(dpp.CHAIN_RECTS) + 1)))
            for index, group in enumerate(groups, start=1):
                data.clock.advance(minutes=1)
                request = dpp.dump_request(group, group=group, max_crown_m=crown if index == 1 else None, start=start, priority=index)
                got = dpp.calculate_and_create(data, request)
                made.append(got)
                start = f"entity:{got.calculation.entity.code}"
            mib_each = [item.disk_bytes / MIB for item in made]
            _job, stage = dp.scale_stage_job(20)
            data.clock.advance(minutes=1)
            with design_store.DesignWriter(data.project, dump_provenance.DUMP_STAGE, "Estados de escala", version=data.v1.uid) as out:
                outcome = dp.drive(stage_mod.stage_steps(stage, sink=stage_mod.writer_sink(data.project, out, dp.scale_grid()))).result
                sizes = [item.path.stat().st_size for item in outcome.grids]
        self.assertEqual(len(made), 4)
        self.assertEqual(len(sizes), 20)
        each = ", ".join(f"{number(value, 1)} MiB" for value in mib_each)
        report(f"RF-031-19 (se anota, sin presupuesto en la spec): una cadena de 4 destinos de {count(dd.SCALE_ROWS * dd.SCALE_COLS)} celdas (el de 50 ha y tres de 4 ha, cada uno parte de la "
               f"superficie del anterior) deja en disco {each} cada uno (la base del proyecto y la superficie entera, {number(sum(mib_each), 1)} MiB en total); los 20 estados del destino de 50 ha, "
               f"{number(sum(sizes) / MIB, 1)} MiB en total ({number(statistics.mean(sizes) / MIB, 2)} MiB cada uno, de {number(min(sizes) / MIB, 2)} a {number(max(sizes) / MIB, 2)}); {MACHINE}")
        self.assertTrue(all(value > 0 for value in mib_each))


if __name__ == "__main__":
    unittest.main()
