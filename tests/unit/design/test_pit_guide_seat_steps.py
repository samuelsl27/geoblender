# SPDX-License-Identifier: GPL-3.0-or-later
"""El asiento por pasos y la cara general vectorizada (spec 032, T34; RNF-032-01 y RNF-032-04; RF-032-04; plan 032 §5.3.2).

``pit_guide_axis.seat_steps`` es el asiento de ``seat`` **por pasos** (cede el hilo por iteración y por bloques de estaciones) y ``seat`` lo agota:
el resultado es **el mismo, bit a bit**, que el del asiento de antes de partirlo (las huellas de :data:`BEFORE`, tomadas con el código de antes). La cara
general mide cada punto contra los tramos candidatos de su celda **de una vez para todos los puntos** (``_Ring.measure``), con el mismo orden de los
tramos y los mismos empates que la medida celda a celda de antes (:func:`reference_measure`, aquí): las mismas distancias y el mismo dentro o fuera,
bit a bit.

Una corta inventada: el fondo rectangular de 200 × 120 m a 400 m (en un UTM inventado, 4,4 Mm al norte) y sus pies a 12,32 m por banco (10 m,
62°, berma 7 m), anillos de esquinas redondeadas con un arco de 5 cm; una guía en zig-zag por la pared sur con una revuelta. Valores de prueba.
"""

from __future__ import annotations

import hashlib
import math
import unittest

import numpy as np

from tests.support.package import import_geoblender

pit_guide = import_geoblender("design.pit_guide")
axis_mod = import_geoblender("design.pit_guide_axis")

ORIGIN = np.array([700_000.0, 4_400_000.0])
HALF = (100.0, 60.0)
HEIGHT_M, FACE_DEG, BERM_M = 10.0, 62.0, 7.0
ADVANCE_M = HEIGHT_M / math.tan(math.radians(FACE_DEG)) + BERM_M
ARC_M = 0.05
BENCHES = 6
NAME, CODE = "RAMPA_GUIA", "rampa_guia"


def rounded(offset: float) -> np.ndarray:
    """El rectángulo del fondo desplazado ``offset`` m (antihorario, absoluto), con sus esquinas en arcos de flecha :data:`ARC_M`."""
    a, b = HALF
    if offset == 0.0:
        return np.array([(-a, -b), (a, -b), (a, b), (-a, b)]) + ORIGIN
    step = 2.0 * math.acos(1.0 - ARC_M / offset)
    count = max(2, math.ceil((math.pi / 2) / step) + 1)
    points = []
    for (cx, cy), begin in (((a, -b), -math.pi / 2), ((a, b), 0.0), ((-a, b), math.pi / 2), ((-a, -b), math.pi)):
        for t in np.linspace(begin, begin + math.pi / 2, count):
            points.append((cx + offset * math.cos(t), cy + offset * math.sin(t)))
    return np.asarray(points) + ORIGIN


def face() -> object:
    """La cara general de los pies de :data:`BENCHES` bancos."""
    return axis_mod.general_face([(400.0 + 10.0 * k, rounded(k * ADVANCE_M)) for k in range(BENCHES + 1)])


def guide(points: object, top: float = 450.0) -> object:
    found = np.asarray(points, dtype=np.float64) + ORIGIN
    found.flags.writeable = False
    return pit_guide.Guide(NAME, 1, found, tuple(range(1, len(found) + 1)), 400.0, float(top), CODE)


ZIGZAG = ((-80.0, -64.5), (80.0, -86.5), (-80.0, -108.5))
"""Dos tramos por la pared sur con una revuelta en el vértice 2 (locales)."""


def seat_of(mode: str, steps: bool = False) -> object:
    kwargs = {"gradient_pct": 10.0, "deviation_m": 30.0, "margin_m": 0.5, "half_width_m": 4.0, "mode": mode, "station_m": 5.0, "switchbacks": (2,)}
    if not steps:
        return axis_mod.seat(guide(ZIGZAG), face(), **kwargs)
    work = axis_mod.seat_steps(guide(ZIGZAG), face(), budget_s=0.0, **kwargs)
    calls = 0
    while True:
        try:
            next(work)
            calls += 1
        except StopIteration as done:
            return done.value, calls


def fingerprint(seat: object) -> str:
    """La huella del asiento: los bytes de sus arrays, sus vueltas y sus lados de la roca."""
    digest = hashlib.sha256()
    for name in ("sigma", "guide", "normal", "contour", "edge", "axis", "offset", "s", "z"):
        digest.update(np.ascontiguousarray(getattr(seat, name), dtype=np.float64).tobytes())
    digest.update(repr((seat.iterations, seat.rock, seat.mode, seat.rocks)).encode())
    return digest.hexdigest()


BEFORE = {"widen": "66e86b07f587e340aade912c9ae9ac79c1fcf2aee746bd3669ea01e268d936fe",
          "inside": "ef779c492373874265e7771031bbe5b455916e126be7dac83f5e726e49a3605b"}
"""Las huellas del asiento de antes de partirlo en pasos (tomadas con ese código)."""

_HALF_DIAGONAL_M = axis_mod.FACE_CELL_M * math.sqrt(2.0) / 2.0


def _nearest(ring: object, points: np.ndarray, edges: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """La medida de antes de unos puntos contra unos tramos (la de ``_Ring._nearest`` del código de antes)."""
    start, step, length2 = ring.start[edges], ring.step[edges], ring.length2[edges]
    rel = points[:, None, :] - start[None, :, :]
    u = np.clip((rel[..., 0] * step[:, 0] + rel[..., 1] * step[:, 1]) / length2, 0.0, 1.0)
    gap = np.hypot(rel[..., 0] - u * step[:, 0], rel[..., 1] - u * step[:, 1])
    best = np.argmin(gap, axis=1)
    pick = np.arange(len(points))
    k, at = edges[best], u[pick, best]
    side = ring.orient * (ring.step[k, 0] * (points[:, 1] - ring.start[k, 1]) - ring.step[k, 1] * (points[:, 0] - ring.start[k, 0]))
    vertex = np.where(at >= 1.0, (k + 1) % len(ring.start), k)
    corner = (at <= 0.0) | (at >= 1.0)
    turn = ring.turn[vertex]
    inside = np.where(corner & (turn != 0.0), turn < 0.0, side > 0.0)
    return gap[pick, best], inside


def reference_measure(ring: object, points: np.ndarray, keys: np.ndarray, *, distance: bool) -> tuple[np.ndarray, np.ndarray]:
    """La medida de antes, celda a celda (el oráculo de la vectorizada)."""
    out = np.full(len(points), np.nan)
    inside = np.zeros(len(points), dtype=bool)
    everything = np.arange(len(ring.start))
    for key in {tuple(item) for item in keys.tolist()}:
        mine = np.flatnonzero((keys[:, 0] == key[0]) & (keys[:, 1] == key[1]))
        centre = (np.array(key, dtype=np.float64) + 0.5) * axis_mod.FACE_CELL_M
        (far,), (centre_inside,) = _nearest(ring, centre[None, :], everything)
        rel = centre - ring.start
        u = np.clip((rel[:, 0] * ring.step[:, 0] + rel[:, 1] * ring.step[:, 1]) / ring.length2, 0.0, 1.0)
        gap = np.hypot(rel[:, 0] - u * ring.step[:, 0], rel[:, 1] - u * ring.step[:, 1])
        near = everything[gap <= far + 2.0 * _HALF_DIAGONAL_M + 1e-9]
        if not distance and far > _HALF_DIAGONAL_M:
            inside[mine] = centre_inside
            continue
        out[mine], inside[mine] = _nearest(ring, points[mine], near)
    return out, inside


class MeasureTest(unittest.TestCase):
    """RNF-032-04: la medida vectorizada de la cara general, bit a bit la de antes."""

    def test_same_distances_and_sides_bit_by_bit(self) -> None:
        """RF-032-04: con miles de puntos al azar alrededor de anillos con arcos, vértices entrantes y tramos colineales, y con puntos justo en
        los vértices y en las celdas que una medida anterior ya indexó, las distancias y el dentro o fuera son los de la medida celda a celda."""
        rng = np.random.default_rng(32)
        notch = np.array([(0.0, 0.0), (40.0, 0.0), (40.0, 30.0), (20.0, 10.0), (0.0, 30.0)])
        straight = np.array([(0.0, 0.0), (10.0, 0.0), (20.0, 0.0), (20.0, 20.0), (0.0, 20.0)])
        for name, local in (("arcos", rounded(30.0) - ORIGIN), ("entrante", notch), ("colineal", straight)):
            ring = axis_mod._Ring(np.asarray(local, dtype=np.float64))  # noqa: SLF001 - la pieza que se prueba
            low, high = local.min(axis=0) - 25.0, local.max(axis=0) + 25.0
            for distance in (False, True):
                for batch in range(3):
                    points = rng.uniform(low, high, size=(4000, 2))
                    points[:len(ring.start)] = ring.start
                    keys = np.floor(points / axis_mod.FACE_CELL_M).astype(np.int64)
                    with self.subTest(anillo=name, distancia=distance, tanda=batch):
                        got = ring.measure(points, keys, distance=distance)
                        want = reference_measure(ring, points, keys, distance=distance)
                        np.testing.assert_array_equal(got[1], want[1])
                        if distance:
                            np.testing.assert_array_equal(got[0], want[0])
                        else:
                            far = np.isfinite(want[0])
                            np.testing.assert_array_equal(got[0][far], want[0][far])


class SeatStepsTest(unittest.TestCase):
    """RNF-032-04: el asiento por pasos, bit a bit el de antes."""

    def test_the_same_seat_bit_by_bit(self) -> None:
        """RF-032-04: en «ampliar» y en «dentro», con una revuelta, ``seat`` y ``seat_steps`` agotado dan el asiento de antes de partirlo, bit a bit;
        ``seat_steps`` cede el hilo más de una vez (por vuelta y por bloques de estaciones)."""
        for mode in ("widen", "inside"):
            with self.subTest(modo=mode):
                self.assertEqual(fingerprint(seat_of(mode)), BEFORE[mode])
                stepped, calls = seat_of(mode, steps=True)
                self.assertEqual(fingerprint(stepped), BEFORE[mode])
                self.assertGreater(calls, 3)


if __name__ == "__main__":
    unittest.main()
