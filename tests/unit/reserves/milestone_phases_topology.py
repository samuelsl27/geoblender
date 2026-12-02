# SPDX-License-Identifier: GPL-3.0-or-later
"""Las fronteras irregulares, la batería aleatoria y las 20 fases sobre 40 ha de la simplificación con topología (spec 022, T08; HU-022-1; RF-022-06; RNF-022-01; plan 022 §5.4 A3 y A4; CE-022-01).

Son las clases pesadas de ``test_phases_topology`` (≈ 9 s: rejillas de 400.000 celdas, 100 particiones aleatorias y las 20 fases sobre 40 ha) y pasaron al paso «hito» en la T63 (B-2, DIFF-022g; plan 022 §7.4,
errata del 28/11/2026): el «verde» (``tools/check.py``) no las descubre y las ejecuta el paso «hito» de ``--completo`` (la publicación lo pide siempre). Los ayudantes y el resto de las pruebas del grafo
y la simplificación (tres franjas, a 2 m sin huecos ni solapes, las cinco marcas, determinismo, entradas y cancelar) se quedan en ``test_phases_topology``, en el «verde»: aquí se importan de ahí.
Se conservan todas las pruebas y las citas de sus requisitos.
"""

from __future__ import annotations

import time
import unittest
from collections import Counter
from typing import Any

import numpy as np

from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.unit.reserves import test_phases_topology as base
from tests.unit.reserves import test_phases_vector as vt

messages = import_geoblender("reserves.messages")
topo = import_geoblender("reserves.phases_topology")


def _result(steps: Any) -> Any:
    last = None
    for last in steps:
        pass
    return last.result


class RuggedBoundariesTest(unittest.TestCase):
    """Fronteras irregulares (20 fases por la celda más próxima a puntos con el plano deformado, 500 × 800 celdas): la simplificación a 2 m las deja sin huecos ni solapes."""

    def test_twenty_rugged_phases(self) -> None:
        rng = np.random.default_rng(7)
        rows, cols = 500, 800
        seeds = rng.random((20, 2)) * [cols, rows]
        yy, xx = np.mgrid[0:rows, 0:cols] + 0.5
        warp = [np.kron(rng.normal(0.0, 3.0, (rows // 6 + 1, cols // 6 + 1)), np.ones((6, 6)))[:rows, :cols] for _ in range(2)]
        labels = (((xx + warp[0])[..., None] - seeds[:, 0]) ** 2 + ((yy + warp[1])[..., None] - seeds[:, 1]) ** 2).argmin(axis=2).astype(np.int32) + 1
        before, parts = base.labels_partition(labels)
        started = time.perf_counter()
        built = topo.build_topology(before, parts)
        done = _result(topo.simplify_steps(built, 2.0))
        seconds = time.perf_counter() - started
        vertices = [sum(len(ring) for phase in partition.phases for rings in phase.polygons for ring in rings) for partition in (before, done.partition)]
        print(f"\n[T08] 20 fases de fronteras irregulares (400.000 celdas): grafo y simplificación {seconds:.3f} s, {len(built.arcs)} arcos, vértices {vertices[0]} → {vertices[1]}, "
              f"rondas {done.rounds}, arcos con la tolerancia dividida {int((done.halvings > 0).sum())}")
        self.assertLess(vertices[1], vertices[0])
        self.assertLess(seconds, 5.0)
        base.assert_simplified(self, before, done.partition, parts, 2.0, expected_area=float(labels.size), sample=7, gaps=False)


# --- La batería aleatoria ----------------------------------------------------------------------------------------------------------------


class RandomBatteryTest(unittest.TestCase):
    """100 particiones (campos de etiquetas aleatorios pasados por el vectorizado de T07 con semillas fijas): cada una se simplifica y cumple todo, o se rechaza con claridad."""

    @staticmethod
    def field(seed: int) -> tuple[np.ndarray, float]:
        rng = np.random.default_rng(seed)
        rows, cols = int(rng.integers(7, 11)), int(rng.integers(8, 14))
        count = int(rng.integers(2, 6))
        block = int(rng.integers(2, 5))
        blocks = rng.integers(1, count + 1, size=(-(-rows // block), -(-cols // block)))
        labels = np.kron(blocks, np.ones((block, block), dtype=np.int32))[:rows, :cols]
        noise = rng.random(labels.shape) < float(rng.choice([0.04, 0.08, 0.15]))
        labels = np.where(noise, rng.integers(1, count + 1, size=labels.shape), labels).astype(np.int32)
        return labels, float(rng.choice([0.6, 1.0, 1.5, 2.5]))

    def test_every_partition_is_simplified_correctly_or_rejected_cleanly(self) -> None:
        simplified = rejected = halved = 0
        reasons: Counter[str] = Counter()
        for seed in range(100):
            labels, tolerance = self.field(1000 + seed)
            got, parts = base.labels_partition(labels)
            built = topo.build_topology(got, parts)
            with self.subTest(seed=seed, tolerance=tolerance):
                try:
                    done = _result(topo.simplify_steps(built, tolerance))
                except messages.ResError as error:
                    rejected += 1
                    reasons[error.values["phase"] and error.msgid[:30]] += 1
                    self.assertIn(error.msgid, {messages.MESSAGES["res.phase_vanishes"].msgid, messages.MESSAGES["res.phase_simplify_crossing"].msgid})
                    self.assertEqual(error.values["value"], tolerance)
                    self.assertTrue(error.values["phase"])
                    continue
                simplified += 1
                halved += int(done.halvings.max(initial=0) > 0)
                base.assert_simplified(self, got, done.partition, parts, tolerance, expected_area=float(labels.size), gaps=False)
                counts = np.bincount(labels.ravel(), minlength=len(got.phases) + 1)[1:]
                self.assertEqual(len(done.partition.phases), len(counts))
        print(f"\n[T08] batería de 100 particiones: {simplified} simplificadas ({halved} dividiendo la tolerancia), {rejected} rechazadas {dict(reasons)}")
        self.assertEqual(simplified + rejected, 100)
        self.assertGreaterEqual(simplified, 60)
        self.assertGreaterEqual(halved, 1, "la batería no provoca ningún cruce que se resuelva dividiendo la tolerancia")


# --- Las 20 fases sobre 40 ha ----------------------------------------------------------------------------------------------------------


class TwentyPhasesTest(unittest.TestCase):
    """RNF-022-01: el grafo y la simplificación a 2 m de 20 fases sobre 40 ha."""

    @classmethod
    def setUpClass(cls) -> None:
        box = (0.0, 0.0, *pdata.ENCLOSURE_40HA_SIZE_M)
        cls.parts = vt.box_enclosure(box)
        job = vt.job_of(vt.from_data(pdata.marks_twenty()), box=box, dilation=20.0, extension=5.0, width=12.0, area=600.0)
        started = time.perf_counter()
        cls.partition, _ = vt.run(vt.assign(job), cls.parts)
        cls.vectorized = time.perf_counter() - started
        started = time.perf_counter()
        cls.topology = topo.build_topology(cls.partition, cls.parts)
        cls.built = time.perf_counter() - started
        cls.times: list[float] = []
        last = time.perf_counter()
        began = last
        cls.done = None
        for step in topo.simplify_steps(cls.topology, 2.0):
            now = time.perf_counter()
            cls.times.append(now - last)
            last = time.perf_counter()
            cls.done = step.result
        cls.simplified = time.perf_counter() - began

    def test_it_is_still_a_partition_with_no_gaps_or_overlaps_and_the_same_area(self) -> None:
        self.assertIsInstance(self.done, topo.Simplified)
        base.assert_simplified(self, self.partition, self.done.partition, self.parts, 2.0, expected_area=pdata.ENCLOSURE_40HA_M2, sample=9)
        self.assertEqual(len(self.done.partition.phases), 20)

    def test_it_is_fast_and_in_short_steps(self) -> None:
        total = self.vectorized + self.built + self.simplified
        vertices_before = sum(len(ring) for phase in self.partition.phases for rings in phase.polygons for ring in rings)
        vertices_after = sum(len(ring) for phase in self.done.partition.phases for rings in phase.polygons for ring in rings)
        print(f"\n[T08] 20 fases sobre 40 ha, 2 m: reglas y vectorizado {self.vectorized:.3f} s, grafo {self.built:.3f} s ({len(self.topology.arcs)} arcos), "
              f"simplificación {self.simplified:.3f} s en {len(self.times)} pasos (el más largo, {max(self.times) * 1000:.0f} ms), "
              f"vértices {vertices_before} → {vertices_after}, rondas {self.done.rounds}, arcos con la tolerancia dividida {int((self.done.halvings > 0).sum())}")
        self.assertLess(self.built + self.simplified, 5.0)  # RNF-022-01: reglas + vectorizado + simplificación + vértices ≤ 5 s
        self.assertLess(total, 5.0)
        self.assertLess(max(self.times), 0.25)


if __name__ == "__main__":
    unittest.main()
