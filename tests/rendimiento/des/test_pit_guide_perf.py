# SPDX-License-Identifier: GPL-3.0-or-later
"""Rendimiento de la rampa de la corta por guía (spec 032, T23 y T34; RNF-032-01 a 04; plan 032 §7.3, ``tests/rendimiento/des``), con la forma de
``test_pit_perf.py`` de la 018.

Se ejecuta con ``tools/check.py --rendimiento``, nunca en el «verde»: el Python de Blender (su numpy 2.3.4), en el PC de referencia y en disco local.
Cada cifra se imprime en una línea ``RNF-032-nn: …`` con el equipo (``tools/check.py`` las recoge) y se compara con su presupuesto, **sin
relajarlo**. Mediana de 5 (de 3, el volumen esperado).

**Datos** (``tests/support/pit_guide_perf.py``, sintéticos e inventados): la corta ascendente de **12 bancos** sobre **2,3 M celdas** de 1 m con una
rampa por guía de **≈ 1,3 km de eje, 2 revueltas y 3 rellanos** («ampliar», 10 %); y el volumen esperado de la spec (§7): **60 bancos sobre 2.810.652
celdas con 4 rampas, ≈ 5,4 km de eje y 8 revueltas**.

- RNF-032-01 (:meth:`GuideTest.test_a_ramp`): «Calcular» (``pit_store.compute_steps``) con la rampa, ≤ 10 s más que la misma corta sin ella.
- RNF-032-02 (:meth:`GuideTest.test_b_moved_vertex`): recalcular tras mover un vértice de la guía, ≤ el tiempo de RNF-032-01 (la corta sin rampa más
  10 s): «Calcular» no guarda nada de una pasada a otra, así que recalcular es calcular con la guía nueva.
- RNF-032-03, la parte del dominio (:meth:`GuideTest.test_c_preview_data`): los datos de la vista previa de la guía antes de calcular
  (``pit_guide_preview.guides_before``) y los del eje tras calcular (``guides_after``), ≤ 0,4 s cada uno (lo de Blender, en
  ``tests/rendimiento/blender/perf_pit_guide.py``).
- RNF-032-04 (:meth:`GuideTest.test_d_every_call`): cada llamada del hilo de «Calcular» con la rampa (cada ``next`` con el presupuesto de la interfaz,
  0,05 s), en CPU del proceso, ≤ 0,2 s (con el margen del 25 % por la carga ajena de RNF-018-06 y su aviso), y Esc ≤ 2 s (la llamada más larga, en
  pared, más cerrar el generador a mitad de la inserción de la rampa). La T34 partió en pasos el asiento y las cifras de la rampa para que quepa.
- El volumen esperado (:class:`VolumeTest`; spec §7, el riesgo del plan §8): lo que añaden las 4 rampas, dicho frente a RNF-032-01 (que es de una
  rampa de 1 km: no se exige al total), y cada llamada **de las rampas** ≤ 0,2 s (con el margen); las de la corta de la 018 a esta escala son su
  límite conocido de RNF-018-06 (DIFF-018i) y solo se dicen.
"""

from __future__ import annotations

import statistics
import time
import unittest
from collections.abc import Callable, Iterator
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
road_profiles = import_geoblender("design.road_profiles")

RAMP_BUDGET_S = 10.0  # RNF-032-01 y 02
PREVIEW_BUDGET_S = 0.4  # RNF-032-03 (UI-10)
CALL_BUDGET_S = 0.2  # RNF-032-04, como RNF-018-06
CALL_MARGIN = 1.25  # el margen del 25 % por la carga ajena (Samuel, 23/11/2026, RNF-017-04 y RNF-018-06)
ESC_BUDGET_S = 2.0  # RNF-032-04
RUNS = 5
HEAVY_RUNS = 3
MACHINE = gis_perf.MACHINE
number = gis_perf.number
count = gis_perf.count
COMMON = {provenance.TOLERANCE_FACE: 1.0}
GUIDE_PHASES = (pit_guide_store.PHASE, pit_guide_store.INSERT_PHASE)


def ms(value: float) -> str:
    return number(value * 1000, 0)


def compute(job: Any) -> Any:
    """Los pasos de «Calcular» de ``job`` con el presupuesto de la interfaz."""
    return pit_store.compute_steps(job, (slice(0, job.grid.nrows), slice(0, job.grid.ncols)), COMMON, crs=pd.CRS, vertical=pd.VERTICAL,
                                   budget_s=pp.STEP_BUDGET_S)


def median_of(make: Callable[[], Any], runs: int = RUNS) -> tuple[list[float], list[Any]]:
    """``runs`` ejecuciones de ``make()``: los tiempos de pared y lo que dio cada una."""
    times, found = [], []
    for _ in range(runs):
        value, wall = pp.timed(make)
        times.append(wall)
        found.append(value)
    return times, found


def calls(job: Any) -> Iterator[tuple[float, str, str]]:
    """Cada llamada de «Calcular» de ``job``: su CPU del proceso, el paso tras el que llega y el que da (``(fase) texto``; el último, «el final»)."""
    work = compute(job)
    before = "(inicio)"
    while True:
        cpu = time.process_time()
        try:
            step = next(work)
        except StopIteration:
            yield time.process_time() - cpu, before, "el final"
            return
        now = f"({step.phase}) {step.message}"
        yield time.process_time() - cpu, before, now
        before = now


def of_guides(before: str, after: str) -> bool:
    """Si una llamada (entre los pasos ``before`` y ``after``) es de las rampas por guía: la que da uno de sus pasos o la que sigue al último."""
    return any(text.startswith(f"({phase})") for text in (before, after) for phase in GUIDE_PHASES)


def where(found: list[tuple[float, str, str]], top: int = 3) -> str:
    return "; ".join(f"{ms(cpu)} ms tras «{before}» hasta «{after}»" for cpu, before, after in sorted(found, reverse=True)[:top])


class CallCase(unittest.TestCase):
    def check_call(self, longest: float, what: str) -> None:
        if CALL_BUDGET_S < longest <= CALL_BUDGET_S * CALL_MARGIN:
            gis_perf.report(f"RNF-032-04: AVISO, {what}: una llamada pasa de {ms(CALL_BUDGET_S)} ms ({ms(longest)} ms de CPU) pero cabe en el margen del "
                            "25 % por carga ajena")
        self.assertLessEqual(longest, CALL_BUDGET_S * CALL_MARGIN, f"{what}: una llamada del hilo pasa de 0,25 s de CPU")


class GuideTest(CallCase):
    """RNF-032-01 a 04 con la corta de 12 bancos sobre 2,3 M celdas y la rampa por guía de ≈ 1,3 km."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.plain_times, _ = median_of(lambda: pp.drive(compute(gp.plain_job())))

    def ramp_line(self, what: str, times: list[float], driven: Any) -> float:
        outcome = driven.result
        (guided,) = outcome.extra[pit_store.GUIDE_RAMPS]
        extra = statistics.median(times) - statistics.median(self.plain_times)
        gis_perf.report(
            f"{what} (eje de {number(guided.axis.length_m, 1)} m, {len(guided.axis.turns)} revueltas, {len(guided.band.levels.landings)} rellanos; "
            f"corta de {gp.RNF.benches} bancos sobre {count(gp.RNF.cells)} celdas; {MACHINE}): con la rampa {gis_perf.median_line(times)}; sin ella "
            f"{gis_perf.median_line(self.plain_times)}; la rampa añade {number(extra, 2)} s; presupuesto {number(RAMP_BUDGET_S, 0)} s")
        self.assertEqual((len(guided.axis.turns), len(guided.band.levels.landings)), (2, 3))
        self.assertGreaterEqual(guided.axis.length_m, 1000.0)
        return extra

    def test_a_ramp(self) -> None:
        """RNF-032-01: la rampa por guía de 1 km con 2 revueltas y 3 rellanos en la corta de 12 bancos y 2,3 M celdas, ≤ 10 s más que la corta sin
        rampa (mediana de 5)."""
        self.assertEqual(float(road_profiles.derived(gp.road()).half_width_m), gp.HALF_WIDTH_M)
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
        driven = [pp.drive(compute(gp.job())) for _ in range(RUNS)]
        longest = max(item.longest_cpu_s for item in driven)
        esc = max(item.longest_s for item in driven) + max(self.close_s() for _ in range(RUNS))
        gis_perf.report(f"RNF-032-04: «Calcular» con la rampa por guía ({driven[-1].count} llamadas; {MACHINE}): la llamada más larga {ms(longest)} ms de CPU "
                        f"(presupuesto {ms(CALL_BUDGET_S)} ms); las más largas: {where(list(calls(gp.job())))}; Esc en el paso de las rampas {ms(esc)} ms "
                        f"(presupuesto {ms(ESC_BUDGET_S)} ms)")
        self.assertLessEqual(esc, ESC_BUDGET_S)
        self.check_call(longest, "«Calcular» con la rampa por guía")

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


class VolumeTest(CallCase):
    """El volumen esperado de la spec (§7): 60 bancos sobre 2.810.652 celdas con 4 rampas por guía, ≈ 5,4 km de eje y 8 revueltas."""

    def test_a_four_ramps(self) -> None:
        """Spec §7 y plan §8: lo que añaden las 4 rampas (mediana de 3), dicho frente a RNF-032-01, y cada llamada de las rampas ≤ 0,2 s de CPU (con
        el margen del 25 %)."""
        plain, _ = median_of(lambda: pp.drive(compute(gp.plain_job(gp.VOLUME))), HEAVY_RUNS)
        times, driven = median_of(lambda: pp.drive(compute(gp.job(gp.VOLUME, gp.VOLUME_RAMPS))), HEAVY_RUNS)
        ramps = driven[-1].result.extra[pit_store.GUIDE_RAMPS]
        length = sum(item.axis.length_m for item in ramps)
        turns = sum(len(item.axis.turns) for item in ramps)
        extra = statistics.median(times) - statistics.median(plain)
        found = list(calls(gp.job(gp.VOLUME, gp.VOLUME_RAMPS)))
        guides = [item for item in found if of_guides(item[1], item[2])]
        others = [item for item in found if not of_guides(item[1], item[2])]
        longest = max(cpu for cpu, _before, _after in guides)
        gis_perf.report(
            f"RNF-032-01 (el volumen esperado, spec §7; {len(ramps)} rampas, {number(length, 0)} m de eje, {turns} revueltas; corta de {gp.VOLUME.benches} "
            f"bancos sobre {count(gp.VOLUME.cells)} celdas de {number(gp.VOLUME.dx, 1)} m; {MACHINE}): con las rampas {gis_perf.median_line(times)}; sin "
            f"ellas {gis_perf.median_line(plain)}; las rampas añaden {number(extra, 2)} s ({number(extra / len(ramps), 2)} s por rampa de "
            f"{number(length / len(ramps), 0)} m; RNF-032-01 pide ≤ {number(RAMP_BUDGET_S, 0)} s a una rampa de 1 km: no se exige al total)")
        gis_perf.report(f"RNF-032-04 (el volumen esperado): la llamada más larga de las rampas {ms(longest)} ms de CPU (presupuesto {ms(CALL_BUDGET_S)} ms): "
                        f"{where(guides)}; las de la corta de la 018 a esta escala (su límite conocido de RNF-018-06, solo se dice): {where(others)}")
        self.assertEqual((len(ramps), turns), (4, 8))
        self.check_call(longest, "las rampas por guía del volumen esperado")


if __name__ == "__main__":
    unittest.main()
