# SPDX-License-Identifier: GPL-3.0-or-later
"""Rendimiento de la rampa de la corta por guía (spec 032, T23; RNF-032-01 a 04; plan 032 §7.3, ``tests/rendimiento/des``), con la forma de
``test_pit_perf.py`` de la 018.

Se ejecuta con ``tools/check.py --rendimiento``, nunca en el «verde»: el Python de Blender (su numpy 2.3.4), en el PC de referencia y en disco local.
Cada cifra se imprime en una línea ``RNF-032-nn: …`` con el equipo (``tools/check.py`` las recoge) y se compara con su presupuesto, **sin
relajarlo**. Mediana de 5.

**Datos** (``tests/support/pit_guide_perf.py``, sintéticos e inventados): la corta ascendente de **12 bancos** sobre **2,3 M celdas** de 1 m con una
rampa por guía de **≈ 1,1 km de eje, 2 revueltas y 3 rellanos** («ampliar», 10 %).

- RNF-032-01 (:meth:`GuideTest.test_a_ramp`): «Calcular» (``pit_store.compute_steps``) con la rampa, ≤ 10 s más que la misma corta sin ella.
- RNF-032-02 (:meth:`GuideTest.test_b_moved_vertex`): recalcular tras mover un vértice de la guía, ≤ el tiempo de RNF-032-01 (la corta sin rampa más
  10 s): «Calcular» no guarda nada de una pasada a otra, así que recalcular es calcular con la guía nueva.
- RNF-032-03, la parte del dominio (:meth:`GuideTest.test_c_preview_data`): los datos de la vista previa de la guía antes de calcular
  (``pit_guide_preview.guides_before``) y los del eje tras calcular (``guides_after``), ≤ 0,4 s cada uno.
- RNF-032-04 (:meth:`GuideTest.test_d_every_call`): cada llamada del hilo de «Calcular» con la rampa (cada ``next`` con el presupuesto de la interfaz,
  0,05 s), en CPU del proceso, ≤ 0,2 s (con el margen del 25 % por la carga ajena de RNF-018-06 y su aviso), y Esc ≤ 2 s (la llamada más larga, en
  pared, más cerrar el generador a mitad de la inserción de la rampa). La T34 partió en pasos el asiento y las cifras de la rampa para que quepa.
"""

from __future__ import annotations

import statistics
import time
import unittest
from collections.abc import Callable
from typing import Any

from tests.support import gis_perf
from tests.support import pit_data as pd
from tests.support import pit_guide_perf as gp
from tests.support import pit_perf as pp
from tests.support.package import import_geoblender

pit_guide_preview = import_geoblender("design.pit_guide_preview")
pit_guide_store = import_geoblender("design.pit_guide_store")
pit_store = import_geoblender("design.pit_store")
provenance = import_geoblender("design.provenance")

RAMP_BUDGET_S = 10.0  # RNF-032-01 y 02
PREVIEW_BUDGET_S = 0.4  # RNF-032-03 (UI-10)
CALL_BUDGET_S = 0.2  # RNF-032-04, como RNF-018-06
CALL_MARGIN = 1.25  # el margen del 25 % por la carga ajena (Samuel, 23/11/2026, RNF-017-04 y RNF-018-06)
ESC_BUDGET_S = 2.0  # RNF-032-04
RUNS = 5
MACHINE = gis_perf.MACHINE
number = gis_perf.number
count = gis_perf.count
COMMON = {provenance.TOLERANCE_FACE: 1.0}


def ms(value: float) -> str:
    return number(value * 1000, 0)


def compute(job: Any) -> Any:
    """Los pasos de «Calcular» de ``job`` con el presupuesto de la interfaz."""
    return pit_store.compute_steps(job, (slice(0, job.grid.nrows), slice(0, job.grid.ncols)), COMMON, crs=pd.CRS, vertical=pd.VERTICAL,
                                   budget_s=pp.STEP_BUDGET_S)


def median_of(make: Callable[[], Any]) -> tuple[list[float], list[Any]]:
    """:data:`RUNS` ejecuciones de ``make()``: los tiempos de pared y lo que dio cada una."""
    times, found = [], []
    for _ in range(RUNS):
        value, wall = pp.timed(make)
        times.append(wall)
        found.append(value)
    return times, found


def slowest_calls(job: Any, top: int = 3) -> list[tuple[float, str]]:
    """Las ``top`` llamadas más largas (CPU del proceso) de «Calcular» de ``job``, con el paso tras el que llegan y el que dan (dónde se va el tiempo)."""
    work = compute(job)
    found: list[tuple[float, str]] = []
    before = "inicio"
    while True:
        cpu = time.process_time()
        try:
            step = next(work)
        except StopIteration:
            found.append((time.process_time() - cpu, f"tras «{before}» hasta el final"))
            break
        found.append((time.process_time() - cpu, f"tras «{before}» hasta «{step.message}»"))
        before = step.message
    return sorted(found, reverse=True)[:top]


class GuideTest(unittest.TestCase):
    """RNF-032-01 a 04 con la corta de 12 bancos sobre 2,3 M celdas y la rampa por guía de ≈ 1,1 km."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.plain_times, _ = median_of(lambda: pp.drive(compute(gp.job(guided=False))))

    def ramp_line(self, what: str, times: list[float], driven: Any) -> float:
        outcome = driven.result
        (guided,) = outcome.extra[pit_store.GUIDE_RAMPS]
        extra = statistics.median(times) - statistics.median(self.plain_times)
        gis_perf.report(
            f"{what} (eje de {number(guided.axis.length_m, 1)} m, {len(guided.axis.turns)} revueltas, {len(guided.band.levels.landings)} rellanos; "
            f"corta de {gp.BENCHES} bancos sobre {count(gp.NCOLS * gp.NROWS)} celdas; {MACHINE}): con la rampa {gis_perf.median_line(times)}; sin ella "
            f"{gis_perf.median_line(self.plain_times)}; la rampa añade {number(extra, 2)} s; presupuesto {number(RAMP_BUDGET_S, 0)} s")
        self.assertEqual(len(guided.axis.turns), 2)
        self.assertGreaterEqual(guided.axis.length_m, 1000.0)
        return extra

    def test_a_ramp(self) -> None:
        """RNF-032-01: la rampa por guía de 1 km con 2 revueltas y 3 rellanos en la corta de 12 bancos y 2,3 M celdas, ≤ 10 s más que la corta sin
        rampa (mediana de 5)."""
        times, driven = median_of(lambda: pp.drive(compute(gp.job())))
        self.assertLessEqual(self.ramp_line("RNF-032-01: la rampa por guía", times, driven[-1]), RAMP_BUDGET_S)

    def test_b_moved_vertex(self) -> None:
        """RNF-032-02: recalcular tras mover un vértice de la guía (el de la segunda revuelta, 1,5 m hacia la roca), ≤ el tiempo de RNF-032-01 (mediana
        de 5)."""
        times, driven = median_of(lambda: pp.drive(compute(gp.moved_job())))
        self.assertLessEqual(self.ramp_line("RNF-032-02: recalcular con un vértice de la guía movido", times, driven[-1]), RAMP_BUDGET_S)

    def test_c_preview_data(self) -> None:
        """RNF-032-03 (la parte del dominio): los datos de la vista previa de la guía antes de calcular y los del eje tras calcular, ≤ 0,4 s cada uno
        (mediana de 5)."""
        job = gp.job()
        outcome = pp.drive(compute(job)).result
        before, _ = median_of(lambda: pit_guide_preview.guides_before(job))
        after, found = median_of(lambda: pit_guide_preview.guides_after(outcome, job))
        gis_perf.report(f"RNF-032-03: los datos de la vista previa de la guía antes de calcular {gis_perf.median_line(before)}; los del eje, la banda y lo "
                        f"retranqueado tras calcular ({len(found[-1])} rampa) {gis_perf.median_line(after)} ({MACHINE}); presupuesto "
                        f"{ms(PREVIEW_BUDGET_S)} ms")
        self.assertLessEqual(statistics.median(before), PREVIEW_BUDGET_S)
        self.assertLessEqual(statistics.median(after), PREVIEW_BUDGET_S)

    def test_d_every_call(self) -> None:
        """RNF-032-04: cada llamada del hilo de «Calcular» con la rampa ≤ 0,2 s de CPU (la peor de 5, con el margen del 25 % y su aviso) y Esc ≤ 2 s
        en el paso de las rampas por guía."""
        driven: list[Any] = []
        for _ in range(RUNS):
            driven.append(pp.drive(compute(gp.job())))
        longest = max(item.longest_cpu_s for item in driven)
        esc = max(item.longest_s for item in driven) + max(self.close_s() for _ in range(RUNS))
        where = "; ".join(f"{ms(cpu)} ms {text}" for cpu, text in slowest_calls(gp.job()))
        gis_perf.report(f"RNF-032-04: «Calcular» con la rampa por guía ({driven[-1].count} llamadas; {MACHINE}): la llamada más larga {ms(longest)} ms de CPU "
                        f"(presupuesto {ms(CALL_BUDGET_S)} ms); las más largas: {where}; Esc en el paso de las rampas {ms(esc)} ms (presupuesto "
                        f"{ms(ESC_BUDGET_S)} ms)")
        if CALL_BUDGET_S < longest <= CALL_BUDGET_S * CALL_MARGIN:
            gis_perf.report(f"RNF-032-04: AVISO, una llamada pasa de {ms(CALL_BUDGET_S)} ms ({ms(longest)} ms de CPU) pero cabe en el margen del 25 % "
                            "por carga ajena")
        self.assertLessEqual(esc, ESC_BUDGET_S)
        self.assertLessEqual(longest, CALL_BUDGET_S * CALL_MARGIN, "una llamada del hilo de «Calcular» con la rampa por guía pasa de 0,25 s de CPU")

    @staticmethod
    def close_s() -> float:
        """Lo que tarda en cerrarse «Calcular» (Esc) a mitad de la inserción de la rampa por guía; Esc llega al acabar la llamada en curso, así
        que lo que tarda en responder es esto más la llamada más larga."""
        work = compute(gp.job())
        seen = 0
        while seen < 3:
            seen += next(work).phase == pit_guide_store.INSERT_PHASE
        began = time.perf_counter()
        work.close()
        return time.perf_counter() - began


if __name__ == "__main__":
    unittest.main()
