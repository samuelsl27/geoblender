# SPDX-License-Identifier: GPL-3.0-or-later
"""La distancia del frente de un avance (spec 022, T13; RF-022-10, RF-022-14, RF-022-16; plan 022 A8, A9 bis, H-10, P-5, §2.1).

Contra oráculos **independientes**: un Dijkstra con diccionarios y una regla de paso geométrica (el segmento con un pelo de
ancho no sale del dominio), sobre mallas pequeñas y aleatorias; el rodeo de un muro con un hueco y el de un pasillo en U, a
mano; la distancia euclídea en un dominio convexo (el error medido de los 8 y los 16 vecinos, P-5); y la distancia con signo
a un contorno, contra la distancia de la celda a las aristas del contorno a fuerza bruta.

Cubre: la distancia por el recinto (``geodesic_steps``: no sale del dominio, NaN fuera de él o si no llega, semillas dentro,
determinismo bit a bit, cancelar a mitad no deja nada, ningún paso pasa de 0,05 s, las entradas intactas); la distancia con
signo (``signed_distance_steps``: positiva dentro, negativa fuera, a media celda de la exacta); y que ``u = d − s`` da lo mismo
con ``s`` por el recinto que con ``s`` por azimut cuando el recinto no estorba (``advance_surface``).
"""

from __future__ import annotations

import ast
import heapq
import math
import statistics
import time
import unittest
from collections.abc import Iterable

import numpy as np

from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR

distance = import_geoblender("design.advance_distance")
grids = import_geoblender("design.grids")
surface = import_geoblender("design.advance_surface")

TOL = 1e-9
STEP_LIMIT_S = 0.05
SQRT2 = math.sqrt(2.0)
SQRT5 = math.sqrt(5.0)

EIGHT = [(0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]
KNIGHT = [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)]


# --- Los oráculos --------------------------------------------------------------------------------------------------------------


def hand_cells(d_row: int, d_col: int) -> set[tuple[int, int]]:
    """Las celdas que toca el segmento de centro a centro ``(0, 0) → (d_row, d_col)`` con un pelo de 1 µm de ancho a cada lado
    (la celda ``(i, j)`` es el cuadrado de lado 1 centrado en ``(i, j)``): una diagonal toca sus dos celdas de los lados y un
    paso de caballo, las dos que atraviesa."""
    found: set[tuple[int, int]] = set()
    length = math.hypot(d_row, d_col)
    perp_row, perp_col = -d_col / length, d_row / length
    for i in range(2001):
        t = i / 2000.0
        for side in (-1.0, 0.0, 1.0):
            row = t * d_row + side * 1e-6 * perp_row
            col = t * d_col + side * 1e-6 * perp_col
            found.add((math.floor(row + 0.5), math.floor(col + 0.5)))
    return found


def hand_geodesic(domain: np.ndarray, seeds: Iterable[tuple[int, int]], cell: float, neighbors: int) -> np.ndarray:
    """La distancia más corta por el recinto con un Dijkstra de diccionarios (un bucle de Python por nodo), NaN donde no llega."""
    moves = EIGHT + (KNIGHT if neighbors == 16 else [])
    touched = {move: hand_cells(*move) for move in moves}
    rows, cols = domain.shape
    best: dict[tuple[int, int], float] = {}
    heap: list[tuple[float, int, int]] = []
    for row, col in seeds:
        best[(row, col)] = 0.0
        heap.append((0.0, row, col))
    heapq.heapify(heap)
    done: set[tuple[int, int]] = set()
    while heap:
        reached, row, col = heapq.heappop(heap)
        if (row, col) in done:
            continue
        done.add((row, col))
        for move in moves:
            if not all(0 <= row + i < rows and 0 <= col + j < cols and domain[row + i, col + j] for i, j in touched[move]):
                continue
            target = (row + move[0], col + move[1])
            cost = reached + math.hypot(*move) * cell
            if cost < best.get(target, math.inf):
                best[target] = cost
                heapq.heappush(heap, (cost, *target))
    found = np.full(domain.shape, np.nan)
    for (row, col), value in best.items():
        found[row, col] = value
    return found


def euclid_from_point(shape: tuple[int, int], row: int, col: int, cell: float) -> np.ndarray:
    ii, jj = np.indices(shape)
    return np.hypot(ii - row, jj - col) * cell


def run_steps(steps) -> tuple[object, list[float]]:
    """El resultado del último paso y lo que tardó cada paso (s)."""
    times: list[float] = []
    last = None
    before = time.perf_counter()
    for last in steps:
        now = time.perf_counter()
        times.append(now - before)
        before = now
    assert last is not None
    return last.result, times


def point_segment(point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    ab = (b[0] - a[0], b[1] - a[1])
    ap = (point[0] - a[0], point[1] - a[1])
    length2 = ab[0] ** 2 + ab[1] ** 2
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, (ap[0] * ab[0] + ap[1] * ab[1]) / length2))
    return math.hypot(point[0] - a[0] - t * ab[0], point[1] - a[1] - t * ab[1])


def hand_signed_distance(inside: np.ndarray, cell: float) -> np.ndarray:
    """La distancia con signo de cada centro de celda a las aristas del contorno de la máscara (a fuerza bruta), en m."""
    rows, cols = inside.shape
    padded = np.zeros((rows + 2, cols + 2), dtype=bool)
    padded[1:-1, 1:-1] = inside
    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for i in range(rows + 1):
        for j in range(cols + 1):
            # la arista horizontal entre las celdas (i - 1, j) y (i, j); la vertical entre (i, j - 1) y (i, j)
            if padded[i, j + 1] != padded[i + 1, j + 1] and j < cols:
                edges.append(((i - 0.5, j - 0.5), (i - 0.5, j + 0.5)))
            if padded[i + 1, j] != padded[i + 1, j + 1] and i < rows:
                edges.append(((i - 0.5, j - 0.5), (i + 0.5, j - 0.5)))
    found = np.empty(inside.shape)
    for i in range(rows):
        for j in range(cols):
            nearest = min(point_segment((float(i), float(j)), a, b) for a, b in edges)
            found[i, j] = (nearest if inside[i, j] else -nearest) * cell
    return found


def longest(times: list[float]) -> float:
    return max(times)


# --- La distancia por el recinto -----------------------------------------------------------------------------------------------


class AgainstTheOracleTest(unittest.TestCase):
    """RF-022-10: contra el Dijkstra a mano, celda a celda, en dominios aleatorios (con 8 y con 16 vecinos)."""

    def test_random_domains(self) -> None:
        for neighbors in (8, 16):
            for seed in range(12):
                with self.subTest(neighbors=neighbors, seed=seed):
                    rng = np.random.default_rng(seed)
                    domain = rng.random((14, 17)) < 0.8
                    cells = np.argwhere(domain)
                    picked = cells[rng.choice(len(cells), size=2, replace=False)]
                    seeds = [(int(r), int(c)) for r, c in picked]
                    found = distance.geodesic(domain, np.array(seeds), 2.5, neighbors=neighbors)
                    expected = hand_geodesic(domain, seeds, 2.5, neighbors)
                    np.testing.assert_allclose(found, expected, atol=TOL, rtol=0, equal_nan=True)

    def test_a_seed_mask_and_the_seed_cells_are_the_same(self) -> None:
        rng = np.random.default_rng(5)
        domain = rng.random((12, 12)) < 0.85
        cells = np.argwhere(domain)[:4]
        mask = np.zeros(domain.shape, dtype=bool)
        mask[cells[:, 0], cells[:, 1]] = True
        by_mask = distance.geodesic(domain, mask, 1.0)
        by_cells = distance.geodesic(domain, cells[::-1], 1.0)
        self.assertEqual(by_mask.tobytes(), by_cells.tobytes())

    def test_reaches_exactly_the_four_connected_component(self) -> None:
        """Ningún paso sale del dominio ni cuela por una esquina: lo alcanzado es la componente 4-conexa de las semillas."""
        for seed in range(8):
            with self.subTest(seed=seed):
                rng = np.random.default_rng(100 + seed)
                domain = rng.random((30, 30)) < 0.6
                start = np.argwhere(domain)[0]
                found = distance.geodesic(domain, np.array([start]), 1.0)
                labels = grids.label_components(domain).grid
                component = labels == labels[start[0], start[1]]
                np.testing.assert_array_equal(np.isfinite(found), component)
                self.assertTrue(np.isnan(found[~domain]).all())

    def test_the_cells_a_step_touches(self) -> None:
        self.assertEqual(hand_cells(1, 1), {(0, 0), (0, 1), (1, 0), (1, 1)})
        self.assertEqual(hand_cells(1, 2), {(0, 0), (0, 1), (1, 1), (1, 2)})
        self.assertEqual(hand_cells(0, 1), {(0, 0), (0, 1)})


class ObstacleByHandTest(unittest.TestCase):
    """RF-022-10: el rodeo de un obstáculo, a mano."""

    def u_corridor(self) -> tuple[np.ndarray, list[tuple[int, int]]]:
        """Un pasillo en U de una celda de ancho: baja por la columna 0, cruza por la fila 6 y sube por la columna 4."""
        domain = np.zeros((7, 5), dtype=bool)
        domain[:, 0] = True
        domain[6, :] = True
        domain[:, 4] = True
        path = [(r, 0) for r in range(7)] + [(6, c) for c in range(1, 5)] + [(r, 4) for r in range(5, -1, -1)]
        return domain, path

    def test_u_corridor_follows_the_corridor(self) -> None:
        domain, path = self.u_corridor()
        for neighbors in (8, 16):
            with self.subTest(neighbors=neighbors):
                found = distance.geodesic(domain, np.array([[0, 0]]), 2.0, neighbors=neighbors)
                for steps, cell in enumerate(path):
                    self.assertAlmostEqual(found[cell], 2.0 * steps, delta=TOL)
                # el extremo de arriba de la rama derecha está a 4 celdas en línea recta pero a 16 por el pasillo
                self.assertAlmostEqual(found[0, 4], 2.0 * 16, delta=TOL)
                self.assertTrue(np.isnan(found[~domain]).all())

    def wall_with_a_gap(self) -> np.ndarray:
        """Cinco filas por siete columnas; un muro en la columna 3, de las filas 0 a 3: el hueco es la fila 4."""
        domain = np.ones((5, 7), dtype=bool)
        domain[0:4, 3] = False
        return domain

    def test_wall_with_a_gap_8_neighbours(self) -> None:
        found = distance.geodesic(self.wall_with_a_gap(), np.array([[0, 0]]), 2.0, neighbors=8)
        # a (4, 3): dos diagonales, dos pasos verticales y uno horizontal por el hueco (la última diagonal rozaría el muro)
        self.assertAlmostEqual(found[4, 3], 2.0 * (2 * SQRT2 + 3.0), delta=TOL)
        # al otro lado: el mismo camino más tres columnas en diagonal hacia la fila 1 y rectas hasta la (0, 6)
        expected = hand_geodesic(self.wall_with_a_gap(), [(0, 0)], 2.0, 8)
        np.testing.assert_allclose(found, expected, atol=TOL, rtol=0, equal_nan=True)
        self.assertGreater(found[0, 4], 2.0 * 4.0)  # mucho más que los 4 pasos en línea recta

    def test_wall_with_a_gap_16_neighbours(self) -> None:
        found = distance.geodesic(self.wall_with_a_gap(), np.array([[0, 0]]), 2.0, neighbors=16)
        # dos pasos de caballo (2, 1) y uno horizontal a (4, 3)
        self.assertAlmostEqual(found[4, 3], 2.0 * (2 * SQRT5 + 1.0), delta=TOL)
        expected = hand_geodesic(self.wall_with_a_gap(), [(0, 0)], 2.0, 16)
        np.testing.assert_allclose(found, expected, atol=TOL, rtol=0, equal_nan=True)

    def test_a_wall_only_diagonal_does_not_let_a_step_through(self) -> None:
        domain = np.ones((6, 6), dtype=bool)
        for k in range(6):
            domain[k, k] = False  # una diagonal de muro: ningún paso cruza entre dos celdas de muro que se tocan
        found = distance.geodesic(domain, np.array([[5, 0]]), 1.0)
        self.assertTrue(np.isnan(found[0, 1]))  # el otro lado de la diagonal
        self.assertTrue(np.isnan(found[0, 5]))
        self.assertTrue(np.isfinite(found[5, 4]))


class DisconnectedTest(unittest.TestCase):
    """RF-022-10: lo que no llega o no es dominio, NaN."""

    def test_unreachable_cells_are_nan(self) -> None:
        domain = np.ones((6, 9), dtype=bool)
        domain[:, 4] = False  # dos mitades
        found = distance.geodesic(domain, np.array([[2, 0]]), 3.0)
        self.assertTrue(np.isnan(found[:, 4:]).all())
        self.assertTrue(np.isfinite(found[:, :4]).all())
        self.assertEqual(found[2, 0], 0.0)

    def test_the_seeds_are_zero_and_the_outside_is_nan(self) -> None:
        domain = np.zeros((5, 8), dtype=bool)
        domain[1:4, 1:7] = True
        seeds = np.zeros(domain.shape, dtype=bool)
        seeds[1:4, 1] = True  # una línea de arranque
        found = distance.geodesic(domain, seeds, 5.0)
        self.assertTrue((found[seeds] == 0.0).all())
        self.assertTrue(np.isnan(found[~domain]).all())
        self.assertEqual(found[2, 6], 25.0)
        self.assertEqual(found.dtype, np.float64)


class RejectionsTest(unittest.TestCase):
    """Las entradas incoherentes se rechazan al llamar, con un mensaje que dice qué y dónde."""

    def setUp(self) -> None:
        self.domain = np.ones((6, 6), dtype=bool)
        self.domain[:, 3] = False

    def test_a_seed_outside_the_domain(self) -> None:
        with self.assertRaisesRegex(ValueError, r"fuera del dominio.*\(2, 3\)"):
            distance.geodesic_steps(self.domain, np.array([[0, 0], [2, 3]]), 1.0)
        mask = np.zeros(self.domain.shape, dtype=bool)
        mask[4, 3] = True
        with self.assertRaisesRegex(ValueError, r"fuera del dominio.*\(4, 3\)"):
            distance.geodesic_steps(self.domain, mask, 1.0)

    def test_a_seed_off_the_grid(self) -> None:
        with self.assertRaisesRegex(ValueError, "fuera de la rejilla"):
            distance.geodesic_steps(self.domain, np.array([[0, 9]]), 1.0)
        with self.assertRaisesRegex(ValueError, "fuera de la rejilla"):
            distance.geodesic_steps(self.domain, np.array([[-1, 0]]), 1.0)

    def test_no_seeds(self) -> None:
        with self.assertRaisesRegex(ValueError, "sin semillas"):
            distance.geodesic_steps(self.domain, np.zeros((0, 2), dtype=np.int64), 1.0)
        with self.assertRaisesRegex(ValueError, "sin semillas"):
            distance.geodesic_steps(self.domain, np.zeros(self.domain.shape, dtype=bool), 1.0)

    def test_bad_arguments(self) -> None:
        seeds = np.array([[0, 0]])
        for bad in (0.0, -1.0, math.nan, math.inf):
            with self.assertRaisesRegex(ValueError, "lado de la celda"):
                distance.geodesic_steps(self.domain, seeds, bad)
        with self.assertRaisesRegex(ValueError, "vecinos"):
            distance.geodesic_steps(self.domain, seeds, 1.0, neighbors=4)
        with self.assertRaisesRegex(ValueError, "2 dimensiones"):
            distance.geodesic_steps(np.ones(5, dtype=bool), seeds, 1.0)
        with self.assertRaisesRegex(ValueError, "semillas"):
            distance.geodesic_steps(self.domain, np.ones((3, 3), dtype=bool), 1.0)  # una máscara de otra forma
        with self.assertRaisesRegex(ValueError, "semillas"):
            distance.geodesic_steps(self.domain, np.array([[0.5, 0.5]]), 1.0)  # celdas que no son enteras


class SteppedTest(unittest.TestCase):
    """RF-022-10, plan §9: por pasos, cancelable, determinista y sin tocar las entradas."""

    def domain(self) -> tuple[np.ndarray, np.ndarray]:
        rng = np.random.default_rng(3)
        domain = rng.random((120, 160)) < 0.93
        seeds = np.zeros(domain.shape, dtype=bool)
        seeds[:, 0] = True
        domain[:, 0] = True
        return domain, seeds

    def test_bit_for_bit_and_inputs_untouched(self) -> None:
        domain, seeds = self.domain()
        before = (domain.copy(), seeds.copy())
        first = distance.geodesic(domain, seeds, 1.5)
        second = distance.geodesic(domain, seeds, 1.5)
        self.assertEqual(first.tobytes(), second.tobytes())
        self.assertTrue(np.array_equal(domain, before[0]) and np.array_equal(seeds, before[1]))
        self.assertTrue(domain.flags.writeable and seeds.flags.writeable)
        self.assertTrue(first.flags.writeable)
        for neighbors in (8, 16):
            one = distance.geodesic(domain, seeds, 1.5, neighbors=neighbors)
            two = distance.geodesic(domain, seeds, 1.5, neighbors=neighbors)
            self.assertEqual(one.tobytes(), two.tobytes())

    def test_closing_half_way_leaves_nothing(self) -> None:
        domain, seeds = self.domain()
        reference = distance.geodesic(domain, seeds, 1.5)
        before = (domain.copy(), seeds.copy())
        steps = distance.geodesic_steps(domain, seeds, 1.5, budget_s=0.001)  # un presupuesto corto: muchos pasos
        taken = 0
        for _progress in steps:
            taken += 1
            if taken == 3:
                break
        steps.close()
        self.assertEqual(taken, 3)
        self.assertTrue(np.array_equal(domain, before[0]) and np.array_equal(seeds, before[1]))
        again = distance.geodesic(domain, seeds, 1.5)  # la siguiente pasada es entera
        self.assertEqual(again.tobytes(), reference.tobytes())

    def test_a_small_budget_gives_more_steps_and_the_same_result(self) -> None:
        domain, seeds = self.domain()
        normal, normal_times = run_steps(distance.geodesic_steps(domain, seeds, 1.5))
        tight, tight_times = run_steps(distance.geodesic_steps(domain, seeds, 1.5, budget_s=0.002))
        self.assertEqual(normal.tobytes(), tight.tobytes())
        self.assertGreater(len(tight_times), len(normal_times))

    def test_progress_is_reported_and_the_last_step_carries_the_result(self) -> None:
        domain, seeds = self.domain()
        seen = list(distance.geodesic_steps(domain, seeds, 1.5))
        self.assertGreater(len(seen), 1)
        self.assertTrue(all(step.result is None for step in seen[:-1]))
        self.assertIsInstance(seen[-1].result, np.ndarray)
        self.assertEqual(seen[-1].result.shape, domain.shape)

    def test_every_step_is_at_most_50_ms(self) -> None:
        domain, seeds = self.domain()
        for neighbors in (8, 16):
            _found, times = run_steps(distance.geodesic_steps(domain, seeds, 1.5, neighbors=neighbors))
            self.assertLessEqual(longest(times), STEP_LIMIT_S, f"{neighbors} vecinos: {longest(times):.4f} s")


class AgainstEuclideanTest(unittest.TestCase):
    """P-5: el error de la distancia por el recinto frente a la euclídea en un dominio convexo, con 8 y con 16 vecinos.

    El campo ``s`` es el que define el frente (se calibra sobre él), así que el error solo cambia el aspecto del contorno. Un
    camino por pasos nunca es más corto que la recta; el tope de cada vecindad es el del plano continuo: el octil, 8,24 %
    (medido, 8,239 %), y con los pasos de caballo, ``2·sen 13,28° / sen 26,57° − 1`` = 2,75 % (medido,
    2,749 %), con un margen mínimo. Medido en la T13 (161 × 161 celdas, celdas a ≥ 12 del arranque): 8 vecinos, máximo 8,239 %
    y p99 8,238 %; 16 vecinos, máximo 2,749 % y p99 2,747 %."""

    CAPS = {8: 0.0825, 16: 0.0276}

    def relative_errors(self, neighbors: int) -> np.ndarray:
        shape = (161, 161)
        found = distance.geodesic(np.ones(shape, dtype=bool), np.array([[80, 80]]), 1.0, neighbors=neighbors)
        reference = euclid_from_point(shape, 80, 80, 1.0)
        far = reference >= 12.0  # las primeras celdas tienen el error de la rejilla, no el de la vecindad
        return (found[far] - reference[far]) / reference[far]

    def test_error_bounds(self) -> None:
        errors = {n: self.relative_errors(n) for n in (8, 16)}
        for neighbors, found in errors.items():
            with self.subTest(neighbors=neighbors):
                self.assertGreaterEqual(float(found.min()), -1e-12)  # nunca más corta que la recta
                self.assertLessEqual(float(found.max()), self.CAPS[neighbors])
        # los pasos de caballo mejoran mucho el error: el máximo baja a menos de la mitad y el p99, también
        self.assertLess(float(errors[16].max()), 0.5 * float(errors[8].max()))
        self.assertLess(float(np.percentile(errors[16], 99)), 0.5 * float(np.percentile(errors[8], 99)))

    def test_the_octile_maximum_is_reached(self) -> None:
        """8 vecinos: la desviación máxima es la teórica del octil (8,2 %, a 22,5°): el tope de arriba no es holgado."""
        self.assertGreater(float(self.relative_errors(8).max()), 0.075)

    def test_a_line_of_seeds_is_exact_along_its_normal(self) -> None:
        """Desde una línea de arranque, la distancia en perpendicular es exacta con cualquier vecindad: es la recta."""
        domain = np.ones((40, 60), dtype=bool)
        seeds = np.zeros(domain.shape, dtype=bool)
        seeds[:, 0] = True
        for neighbors in (8, 16):
            found = distance.geodesic(domain, seeds, 2.0, neighbors=neighbors)
            np.testing.assert_allclose(found, np.broadcast_to(2.0 * np.arange(60), domain.shape), atol=TOL, rtol=0)


class FrontPositionTest(unittest.TestCase):
    """RF-022-10 y RF-022-11 (cómo se usa): ``u = d − s`` con ``s`` por el recinto da la misma excavación que con ``s`` por azimut
    cuando el recinto no estorba (una línea de arranque perpendicular al azimut)."""

    def test_same_excavation_as_by_azimuth(self) -> None:
        profile = pdata.FRONT_PROFILE
        tan_face = math.tan(math.radians(profile.face_deg))
        ground = np.full((30, 90), 1100.0)
        floor = np.full(ground.shape, 1030.0)
        z_ref = surface.reference_level(profile.anchor_m, profile.h_m, 1100.0)
        xs = 600000.0 + (np.arange(90) + 0.5) * 2.0
        ys = 4400000.0 + (np.arange(30) + 0.5) * 2.0
        xx, yy = np.meshgrid(xs, ys)
        by_azimuth = surface.coordinate_azimuth(xx, yy, np.array([[xs[0], ys[0]], [xs[0], ys[-1]]]), 90.0)
        seeds = np.zeros(ground.shape, dtype=bool)
        seeds[:, 0] = True
        for neighbors in (8, 16):
            by_domain = distance.geodesic(np.ones(ground.shape, dtype=bool), seeds, 2.0, neighbors=neighbors)
            np.testing.assert_allclose(by_domain, by_azimuth, atol=TOL, rtol=0)
            for d in (7.0, 40.5, 120.0):
                tread_a = surface.stair(d - by_azimuth, profile.h_m, tan_face, profile.berm_m, profile.anchor_m, z_ref)
                tread_d = surface.stair(d - by_domain, profile.h_m, tan_face, profile.berm_m, profile.anchor_m, z_ref)
                np.testing.assert_allclose(surface.excavation(ground, floor, tread_d),
                                           surface.excavation(ground, floor, tread_a), atol=TOL, rtol=0)


# --- La distancia con signo ----------------------------------------------------------------------------------------------------


class SignedDistanceSquareTest(unittest.TestCase):
    """RF-022-14 (H-10): la distancia con signo al contorno del área avanzada, positiva dentro y negativa fuera."""

    def square(self) -> np.ndarray:
        inside = np.zeros((20, 20), dtype=bool)
        inside[6:14, 6:14] = True  # un cuadrado de 8 × 8 celdas
        return inside

    def test_sign_and_values_inside_are_exact(self) -> None:
        inside = self.square()
        found = distance.signed_distance(inside, 2.0)
        rows, cols = np.indices(inside.shape)
        depth = np.minimum.reduce([rows - 6, 13 - rows, cols - 6, 13 - cols])  # celdas hasta el borde, dentro
        self.assertTrue((found[inside] > 0).all())
        np.testing.assert_allclose(found[inside], (depth[inside] + 0.5) * 2.0, atol=TOL, rtol=0)
        self.assertAlmostEqual(float(found[6, 6]), 1.0, delta=TOL)  # la celda de la esquina, a media celda del borde

    def test_sign_and_values_outside_are_within_half_a_cell(self) -> None:
        inside = self.square()
        found = distance.signed_distance(inside, 2.0)
        self.assertTrue((found[~inside] < 0).all())
        rows, cols = np.indices(inside.shape)
        gap_r = np.maximum(np.maximum(6 - rows, rows - 13), 0) - 0.5
        gap_c = np.maximum(np.maximum(6 - cols, cols - 13), 0) - 0.5
        true = -np.hypot(np.maximum(gap_r, 0.0), np.maximum(gap_c, 0.0)) * 2.0
        # justo fuera de un lado (la fila 5, columnas 6 a 13), a media celda del borde: exacto
        self.assertAlmostEqual(float(found[5, 9]), -1.0, delta=TOL)
        self.assertAlmostEqual(float(found[9, 14]), -1.0, delta=TOL)
        self.assertLessEqual(float(np.abs(found[~inside] - true[~inside]).max()), 0.5 * 2.0 + TOL)

    def test_against_the_true_distance_to_the_boundary(self) -> None:
        """A media celda de la distancia exacta al contorno, en un cuadrado, una L y un cuadrado con un hueco."""
        shapes = {"cuadrado": self.square()}
        ell = np.zeros((16, 18), dtype=bool)
        ell[2:13, 3:7] = True
        ell[9:13, 3:16] = True
        shapes["L"] = ell
        ring = np.zeros((18, 18), dtype=bool)
        ring[3:15, 3:15] = True
        ring[7:11, 7:11] = False
        shapes["con hueco"] = ring
        for name, inside in shapes.items():
            with self.subTest(forma=name):
                found = distance.signed_distance(inside, 3.0)
                true = hand_signed_distance(inside, 3.0)
                np.testing.assert_array_equal(np.sign(found), np.sign(true))
                self.assertLessEqual(float(np.abs(found - true).max()), 0.5 * 3.0 + TOL)

    def test_degenerate_regions(self) -> None:
        everything = distance.signed_distance(np.ones((5, 6), dtype=bool), 2.0)
        self.assertTrue(np.isposinf(everything).all())
        nothing = distance.signed_distance(np.zeros((5, 6), dtype=bool), 2.0)
        self.assertTrue(np.isneginf(nothing).all())

    def test_rejections(self) -> None:
        for bad in (0.0, -2.0, math.nan, math.inf):
            with self.assertRaisesRegex(ValueError, "lado de la celda"):
                distance.signed_distance_steps(self.square(), bad)
        with self.assertRaisesRegex(ValueError, "2 dimensiones"):
            distance.signed_distance_steps(np.ones(8, dtype=bool), 1.0)

    def test_the_stair_is_measured_from_the_contour(self) -> None:
        """Cómo se usa (H-10): ``u`` es la distancia con signo: la cresta, en el contorno, y la escalera baja hacia dentro."""
        profile = pdata.FRONT_PROFILE
        tan_face = math.tan(math.radians(profile.face_deg))
        z_ref = surface.reference_level(profile.anchor_m, profile.h_m, 1100.0)
        found = distance.signed_distance(self.square(), 2.0)
        tread = surface.stair(found, profile.h_m, tan_face, profile.berm_m, profile.anchor_m, z_ref)
        self.assertTrue((tread[~self.square()] == z_ref).all())  # delante de la cresta, la cota de referencia
        self.assertLess(float(tread[10, 10]), z_ref)  # y detrás, más bajo


class SignedDistanceSteppedTest(unittest.TestCase):
    """RF-022-14 y plan §5.3: por pasos, determinista, cancelable y sin tocar la entrada."""

    def mask(self) -> np.ndarray:
        rng = np.random.default_rng(11)
        inside = np.zeros((300, 400), dtype=bool)
        for _ in range(30):
            r, c = int(rng.integers(0, 260)), int(rng.integers(0, 350))
            inside[r:r + int(rng.integers(10, 40)), c:c + int(rng.integers(10, 50))] = True
        return inside

    def test_deterministic_and_untouched(self) -> None:
        inside = self.mask()
        before = inside.copy()
        one = distance.signed_distance(inside, 1.0)
        two = distance.signed_distance(inside, 1.0)
        self.assertEqual(one.tobytes(), two.tobytes())
        self.assertTrue(np.array_equal(inside, before))
        self.assertEqual(one.dtype, np.float64)

    def test_closing_half_way_leaves_nothing(self) -> None:
        inside = self.mask()
        reference = distance.signed_distance(inside, 1.0)
        steps = distance.signed_distance_steps(inside, 1.0)
        next(steps)
        steps.close()
        self.assertEqual(distance.signed_distance(inside, 1.0).tobytes(), reference.tobytes())

    def test_every_step_is_at_most_50_ms(self) -> None:
        found, times = run_steps(distance.signed_distance_steps(self.mask(), 1.0))
        self.assertIsInstance(found, np.ndarray)
        self.assertLessEqual(longest(times), STEP_LIMIT_S, f"{longest(times):.4f} s")


class CostTest(unittest.TestCase):
    """RNF-022-01 y plan §9: el coste de un frente con 400.000 celdas (se anota para la T45)."""

    REPEATS = 5
    MEDIAN_LIMIT_S = 0.1
    CALL_LIMIT_S = 0.2

    def test_400_000_cells(self) -> None:
        """RNF-022-05: cada llamada, ≤ 0,2 s. El paso más largo de una medida es un máximo de ``perf_counter`` y, con carga ajena, un solo pico (0,055 a 0,072 s medidos)
        tumbaba el techo de 0,05 s de las pruebas de los pasos: aquí se **repite 5 veces** y vale la **mediana** de los máximos (≤ 0,1 s) y, de todos, el techo de la spec (0,2 s)."""
        domain = np.ones((500, 800), dtype=bool)
        domain[100:400:2, 300] = False  # un muro con huecos que obliga a rodear
        seeds = np.zeros(domain.shape, dtype=bool)
        seeds[:, 0] = True
        longest_geodesic: list[float] = []
        longest_signed: list[float] = []
        for _ in range(self.REPEATS):
            started = time.perf_counter()
            found, times = run_steps(distance.geodesic_steps(domain, seeds, 1.0))
            elapsed = time.perf_counter() - started
            self.assertEqual(int(np.isfinite(found).sum()), int(domain.sum()))
            self.assertLess(elapsed, 20.0, f"{elapsed:.2f} s")  # holgado: carga ajena; la medición está en la verificación
            longest_geodesic.append(longest(times))
            signed, signed_times = run_steps(distance.signed_distance_steps(domain, 1.0))
            self.assertEqual(signed.shape, domain.shape)
            longest_signed.append(longest(signed_times))
        for name, found_times in (("la distancia por el recinto", longest_geodesic), ("la distancia con signo", longest_signed)):
            self.assertLessEqual(statistics.median(found_times), self.MEDIAN_LIMIT_S, f"{name}: mediana de los pasos más largos, {statistics.median(found_times):.4f} s")
            self.assertLessEqual(max(found_times), self.CALL_LIMIT_S, f"{name}: el paso más largo, {max(found_times):.4f} s")


class SignedDistanceEdgeTest(unittest.TestCase):
    """T58, RF-022-14: ``signed_distance_edge_steps`` da la misma distancia con signo y, dentro del área, el valor de la celda de fuera más próxima (la cota del terreno donde acaba el área)."""

    def case(self) -> tuple[np.ndarray, np.ndarray]:
        rng = np.random.default_rng(5)
        inside = np.zeros((24, 31), dtype=bool)
        for _ in range(4):
            r, c = int(rng.integers(0, 14)), int(rng.integers(0, 20))
            inside[r:r + int(rng.integers(4, 10)), c:c + int(rng.integers(4, 12))] = True
        rows, cols = np.indices(inside.shape)
        ground = 1000.0 + 0.37 * rows + 0.011 * cols * cols  # valores distintos: el desempate no interviene
        return inside, ground

    def test_the_distance_is_the_one_of_the_plain_function_and_the_edge_is_the_nearest_outside_value(self) -> None:
        """La distancia es **la misma** que la de ``signed_distance`` (bit a bit); el valor del borde de cada celda de dentro es el de la celda de fuera más próxima, a fuerza bruta (a igual
        distancia, el menor); fuera del área, ``NaN``."""
        inside, ground = self.case()
        found, edge = run_steps(distance.signed_distance_edge_steps(inside, ground, 0.5))[0]
        self.assertEqual(found.tobytes(), distance.signed_distance(inside, 0.5).tobytes())
        outside = np.argwhere(~inside)
        for row, col in np.argwhere(inside):
            squared = (outside[:, 0] - row) ** 2 + (outside[:, 1] - col) ** 2
            nearest = outside[squared == squared.min()]
            self.assertEqual(float(edge[row, col]), float(ground[nearest[:, 0], nearest[:, 1]].min()))
        self.assertTrue(np.isnan(edge[~inside]).all())

    def test_without_a_contour_the_edge_is_nan_everywhere(self) -> None:
        """Un área que ocupa toda la rejilla o ninguna celda no tiene borde: ``±inf`` en la distancia y ``NaN`` en el valor."""
        ground = np.full((6, 7), 1100.0)
        for inside in (np.ones((6, 7), dtype=bool), np.zeros((6, 7), dtype=bool)):
            found, edge = run_steps(distance.signed_distance_edge_steps(inside, ground, 1.0))[0]
            self.assertTrue(np.isinf(found).all() and np.isnan(edge).all())

    def test_a_value_that_is_not_finite_outside_or_another_shape_is_rejected(self) -> None:
        """Los valores de las celdas de fuera han de ser finitos y de la forma de la máscara (``ValueError``); lo de dentro no se lee."""
        inside, ground = self.case()
        with self.assertRaises(ValueError):
            distance.signed_distance_edge_steps(inside, ground[:, :-1], 1.0)
        bad = ground.copy()
        bad[~inside] = np.nan
        with self.assertRaises(ValueError):
            run_steps(distance.signed_distance_edge_steps(inside, bad, 1.0))
        fine = ground.copy()
        fine[inside] = np.nan  # solo se leen las de fuera
        run_steps(distance.signed_distance_edge_steps(inside, fine, 1.0))

    def test_deterministic_and_untouched(self) -> None:
        inside, ground = self.case()
        before = (inside.copy(), ground.copy())
        one = run_steps(distance.signed_distance_edge_steps(inside, ground, 1.0))[0]
        two = run_steps(distance.signed_distance_edge_steps(inside, ground, 1.0))[0]
        self.assertTrue(all(a.tobytes() == b.tobytes() for a, b in zip(one, two, strict=True)))
        self.assertTrue(np.array_equal(inside, before[0]) and np.array_equal(ground, before[1]))


class InterfaceTest(unittest.TestCase):
    """``reserves`` llama a este módulo sin importar nada más de ``design``: solo arrays y números."""

    def test_public_functions_and_all(self) -> None:
        self.assertEqual(sorted(distance.__all__),
                         ["NEIGHBORS", "geodesic", "geodesic_steps", "signed_distance", "signed_distance_edge_steps", "signed_distance_steps"])
        self.assertIn(distance.NEIGHBORS, (8, 16))

    def test_imports_nothing_that_reserves_or_blender_would_need(self) -> None:
        tree = ast.parse((EXTENSION_DIR / "design" / "advance_distance.py").read_text(encoding="utf-8"))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported.append(("." * node.level) + (node.module or "") + ":" + ",".join(a.name for a in node.names))
            elif isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
        for text in imported:
            self.assertNotIn("reserves", text)
            self.assertNotIn("bpy", text)
            self.assertNotIn("BenchProfile", text)


if __name__ == "__main__":
    unittest.main()
