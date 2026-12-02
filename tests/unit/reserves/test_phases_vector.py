# SPDX-License-Identifier: GPL-3.0-or-later
"""Vectorizar y recortar al recinto (spec 022, T07; HU-022-1; RF-022-01; plan 022 §5.4 A2 y §2.1; CE-022-01).

De las etiquetas por celda de las reglas (T05 y T06) a los polígonos de las fases, **a coordenadas absolutas de UTM (float64)**: el contorno de cada etiqueta por las aristas de la
malla (los nodos son esquinas de celda), los anillos con huecos (exterior antihorario, huecos horarios) y el recorte exacto con el recinto (``gis.polygons.overlay``). Los
oráculos son independientes del código: el área de una fase, de su geometría con la fórmula de la lazada en locales; el área de una fase en una malla a mano, el número de celdas
por el área de la celda; los solapes y los huecos, ``gis.polygons.overlaps`` y la diferencia del recinto con la unión de las fases.

Casos: **Σ áreas = área del recinto a ≤ 10⁻⁹ relativo**, 0 huecos y 0 solapes con 5 marcas y con 20 sobre 40 ha; el vértice común a tres fases es **uno** (el mismo punto exacto) también
en un recinto girado; un recinto que no es convexo (en L) y con una isla; una fase con un hueco interior (una isla de otra fase) y una fase de varias partes; el determinismo bit a bit;
cerrar el generador a mitad no deja nada; las entradas no cambian; una asignación que no se puede crear no se vectoriza; y la parte del recinto que ninguna celda cubre es un hueco que se avisa.
"""

from __future__ import annotations

import hashlib
import math
import time
import unittest
from typing import Any

import numpy as np

from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.unit.reserves import test_phases_rules as base

model = import_geoblender("reserves.phases_model")
rules = import_geoblender("reserves.phases_rules")
vector = import_geoblender("reserves.phases_vector")
polygons = import_geoblender("reserves.polygons")
geometry = import_geoblender("gis.polygons")
gis_grid = import_geoblender("gis.grid")

X0, Y0 = base.X0, base.Y0
SHIFT = np.array([X0, Y0])
TOLERANCE_REL = 1e-9
"""Σ áreas de las fases frente al área del recinto, relativo."""


# --- Los oráculos y los ayudantes ---------------------------------------------------------------------------------------------------------


def ring_area(ring: np.ndarray) -> float:
    """El área con signo de un anillo (la lazada, respecto a su primer vértice: float64 con coordenadas de UTM), con ``math.fsum``."""
    rel = np.asarray(ring, dtype=np.float64) - ring[0]
    x, y = rel[:, 0], rel[:, 1]
    return 0.5 * math.fsum((x * np.roll(y, -1) - np.roll(x, -1) * y).tolist())


def polygon_area(rings: Any) -> float:
    """El área de un polígono: la suma con signo de sus anillos (el exterior antihorario, los huecos horarios)."""
    return math.fsum(ring_area(ring) for ring in rings)


def phase_area(phase: Any) -> float:
    return math.fsum(polygon_area(rings) for rings in phase.polygons)


def every_polygon(partition: Any) -> list[tuple[Any, ...]]:
    return [rings for phase in partition.phases for rings in phase.polygons]


def gap_area(partition: Any, parts: Any) -> float:
    """El área del recinto que no cubre ninguna fase (el recinto menos la unión de las fases)."""
    region = geometry.overlay([p.rings for p in parts], every_polygon(partition), "difference", origin=(X0, Y0))
    return float(region.area_m2)


def outside_area(partition: Any, parts: Any) -> float:
    """El área de las fases que se sale del recinto."""
    region = geometry.overlay(every_polygon(partition), [p.rings for p in parts], "difference", origin=(X0, Y0))
    return float(region.area_m2)


def overlap_area(partition: Any) -> float:
    return math.fsum(found.area_m2 for found in geometry.overlaps(every_polygon(partition)))


def digest(partition: Any) -> str:
    h = hashlib.sha256()
    for phase in partition.phases:
        h.update(phase.name.encode())
        for rings in phase.polygons:
            for ring in rings:
                h.update(np.ascontiguousarray(ring).tobytes())
        h.update(np.float64([phase.area_m2, phase.perimeter_m]).tobytes())
    return h.hexdigest()


def vertices_of(partition: Any) -> dict[tuple[float, float], set[str]]:
    """Cada vértice (X, Y absolutas) y las fases que lo tocan."""
    found: dict[tuple[float, float], set[str]] = {}
    for phase in partition.phases:
        for rings in phase.polygons:
            for ring in rings:
                for x, y in ring.tolist():
                    found.setdefault((x, y), set()).add(phase.name)
    return found


def assert_welded(case: unittest.TestCase, partition: Any, tolerance: float = 1e-6) -> None:
    """Dos vértices de dos fases a ≤ ``tolerance`` son **el mismo punto exacto**: ninguna frontera común se desincroniza."""
    points = sorted(vertices_of(partition))
    arr = np.array(points)
    for k, (x, y) in enumerate(points):
        near = np.flatnonzero((np.abs(arr[:, 0] - x) <= tolerance) & (np.abs(arr[:, 1] - y) <= tolerance))
        case.assertEqual(len(near), 1, f"el vértice {(x, y)} tiene una copia a ≤ {tolerance} m que no es idéntica: {arr[near].tolist()}")


def spec_of(name: str, order: int, **flags: Any) -> Any:
    return model.PhaseSpec(name, order, **flags)


def grid_of(nrows: int, ncols: int, *, step: float = 1.0) -> Any:
    """Una malla de prueba: a UTM (float64), alineada con el paso, de ``nrows × ncols`` celdas, la fila 0 al norte."""
    return gis_grid.Grid(X0, Y0 + nrows * step, step, step, ncols, nrows)


def by_hand(labels: np.ndarray, *, names: tuple[str, ...] | None = None, step: float = 1.0) -> Any:
    """Una asignación a mano: ``labels`` (0 ninguna, ``k`` la fase ``k``) con el recinto de todas las celdas etiquetadas."""
    count = int(labels.max())
    specs = tuple(spec_of(names[k] if names else f"F{k + 1}", k + 1) for k in range(count))
    grid = grid_of(*labels.shape, step=step)
    return model.Assignment(grid, labels.astype(np.int32), labels > 0, specs, step)


def box_enclosure(box: tuple[float, float, float, float]) -> tuple[Any, ...]:
    return base.enclosure(box)


def job_of(marks: list[Any], *, box: tuple[float, float, float, float], step: float = 1.0, dilation: float = 0.0, extension: float = 0.0,
           width: float = 1.0, area: float = 1.0, parts: tuple[Any, ...] | None = None) -> Any:
    reglas = model.PhaseRules(dilation_m=dilation, extension_m=extension, min_width_m=width, min_area_m2=area, simplify_m=2.0, step_m=step)
    return model.PhasesJob("prueba", "Marcas", parts if parts is not None else box_enclosure(box), tuple(marks), reglas, step)


def assign(job: Any) -> Any:
    steps = list(rules.assign_steps(job))
    got = steps[-1].result
    assert isinstance(got, model.Assignment)
    return got


def run(assignment: Any, parts: Any, *, budget_s: float = 0.05) -> tuple[Any, list[Any]]:
    """Todos los pasos de ``vectorize_steps`` y la ``Partition`` del último."""
    steps = list(vector.vectorize_steps(assignment, parts, budget_s=budget_s))
    result = steps[-1].result
    assert isinstance(result, model.Partition)
    return result, steps


def rect_mark(name: str, order: int, box: tuple[float, float, float, float], **flags: Any) -> Any:
    return model.PhaseMark(name, order, kind="polygon", parts=(pdata.rect_ring(*box) + SHIFT,), **flags)


def from_data(marks: tuple[Any, ...]) -> list[Any]:
    """Las marcas de ``plan_data`` (locales) como ``PhaseMark`` a coordenadas absolutas."""
    return [model.PhaseMark(m.name, m.order, m.role, m.counts, m.rest, m.kind, tuple(part + SHIFT for part in m.parts)) for m in marks]


def check_partition(case: unittest.TestCase, partition: Any, parts: Any, expected_area: float) -> None:
    """Σ áreas = el recinto a ≤ 10⁻⁹, 0 huecos y 0 solapes, ninguna parte fuera del recinto y cada fase limpia (``problems`` vacío)."""
    total = math.fsum(phase_area(phase) for phase in partition.phases)
    case.assertAlmostEqual(total / expected_area, 1.0, delta=TOLERANCE_REL)
    case.assertAlmostEqual(partition.area_m2 / expected_area, 1.0, delta=TOLERANCE_REL)
    case.assertEqual(gap_area(partition, parts) <= 1e-6, True, f"el recinto tiene huecos: {gap_area(partition, parts)} m²")
    case.assertEqual(outside_area(partition, parts) <= 1e-6, True, f"las fases se salen del recinto: {outside_area(partition, parts)} m²")
    case.assertEqual(overlap_area(partition) <= 1e-6, True, "dos fases se solapan")
    for phase in partition.phases:
        case.assertEqual(geometry.problems(list(phase.polygons)), (), phase.name)
        case.assertAlmostEqual(phase.area_m2, phase_area(phase), delta=1e-9 * max(1.0, abs(phase.area_m2)))
        for rings in phase.polygons:
            case.assertGreater(ring_area(rings[0]), 0.0, "el exterior es antihorario")
            for hole in rings[1:]:
                case.assertLess(ring_area(hole), 0.0, "un hueco es horario")
            for ring in rings:
                case.assertEqual(ring.dtype, np.float64)
                case.assertFalse(ring.flags.writeable)


# --- Σ áreas = recinto -----------------------------------------------------------------------------------------------------------------------


class FiveMarksTest(unittest.TestCase):
    """CE-022-01: cuatro cuadrados de 60 m y un punto central con el papel «resto» en 200 × 200 m (40.000 m²)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.parts = box_enclosure((0.0, 0.0, 200.0, 200.0))
        cls.job = job_of(from_data(pdata.marks_five()), box=(0.0, 0.0, 200.0, 200.0), dilation=10.0, extension=10.0, width=5.0, area=100.0)
        cls.assignment = assign(cls.job)
        cls.partition, cls.steps = run(cls.assignment, cls.parts)

    def test_the_areas_add_up_to_the_enclosure_with_no_gaps_or_overlaps(self) -> None:
        check_partition(self, self.partition, self.parts, pdata.ENCLOSURE_SIDE_M**2)

    def test_the_phases_are_those_of_the_assignment_in_priority_order(self) -> None:
        self.assertEqual([phase.name for phase in self.partition.phases], ["F1", "F2", "F3", "F4", "Resto"])
        self.assertEqual([phase.spec for phase in self.partition.phases], list(self.assignment.specs))
        self.assertEqual(self.partition.step_m, 1.0)

    def test_the_rest_phase_has_the_interior_cross_and_the_corners_are_the_squares_grown(self) -> None:
        by_name = {phase.name: phase for phase in self.partition.phases}
        for name in ("F1", "F2", "F3", "F4"):
            self.assertEqual(len(by_name[name].polygons), 1)
            self.assertEqual(len(by_name[name].polygons[0]), 1, "sin huecos")
        self.assertAlmostEqual(by_name["F1"].area_m2, by_name["F2"].area_m2, delta=1e-9)  # simétricas
        self.assertAlmostEqual(by_name["F1"].area_m2, by_name["F4"].area_m2, delta=1e-9)

    def test_area_and_perimeter_come_from_the_geometry(self) -> None:
        for phase in self.partition.phases:
            perimeter = math.fsum(float(np.hypot(*(np.roll(ring, -1, axis=0) - ring).T).sum()) for rings in phase.polygons for ring in rings)
            self.assertAlmostEqual(phase.perimeter_m, perimeter, delta=1e-9 * perimeter)
            self.assertAlmostEqual(phase.area_m2, phase_area(phase), delta=1e-9 * phase.area_m2)

    def test_a_vertex_shared_by_two_phases_is_the_same_exact_point(self) -> None:
        assert_welded(self, self.partition)

    def test_the_steps_are_short_and_the_last_carries_the_partition(self) -> None:
        self.assertGreaterEqual(len(self.steps), 2)
        self.assertEqual([step.done for step in self.steps], sorted(step.done for step in self.steps))
        self.assertIsNone(self.steps[0].result)
        self.assertIsInstance(self.steps[-1].result, model.Partition)

    def test_the_result_is_bit_for_bit_deterministic(self) -> None:
        again, _ = run(assign(self.job), self.parts)
        self.assertEqual(digest(self.partition), digest(again))
        permuted = job_of(from_data(pdata.marks_five())[::-1], box=(0.0, 0.0, 200.0, 200.0), dilation=10.0, extension=10.0, width=5.0, area=100.0)
        other, _ = run(assign(permuted), self.parts)
        self.assertEqual(digest(self.partition), digest(other))


class TwentyMarksTest(unittest.TestCase):
    """RNF-022-01: 20 fases sobre las 40 ha (800 × 500 m; 407.836 celdas de ventana)."""

    @classmethod
    def setUpClass(cls) -> None:
        box = (0.0, 0.0, *pdata.ENCLOSURE_40HA_SIZE_M)
        cls.parts = box_enclosure(box)
        job = job_of(from_data(pdata.marks_twenty()), box=box, dilation=20.0, extension=5.0, width=12.0, area=600.0)
        cls.assignment = assign(job)
        started = time.perf_counter()
        cls.partition, cls.steps = run(cls.assignment, cls.parts)
        cls.seconds = time.perf_counter() - started

    def test_the_areas_add_up_to_the_enclosure_with_no_gaps_or_overlaps(self) -> None:
        check_partition(self, self.partition, self.parts, pdata.ENCLOSURE_40HA_M2)
        self.assertEqual(len(self.partition.phases), 20)

    def test_a_vertex_shared_by_two_phases_is_the_same_exact_point(self) -> None:
        assert_welded(self, self.partition)

    def test_it_is_fast_and_in_short_steps(self) -> None:
        print(f"\n[T07] vectorizado de 20 fases sobre 40 ha: {self.seconds:.3f} s en {len(self.steps)} pasos")
        self.assertLess(self.seconds, 5.0)  # RNF-022-01 con la simplificación; el vectorizado, 2 s en el PC de referencia

    def test_every_step_is_short(self) -> None:
        slowest = 0.0
        last = time.perf_counter()
        for _ in vector.vectorize_steps(self.assignment, self.parts):
            now = time.perf_counter()
            slowest = max(slowest, now - last)
            last = time.perf_counter()
        print(f"[T07] el paso más largo del vectorizado: {slowest * 1000:.0f} ms")
        self.assertLess(slowest, 0.25)


# --- Vértices comunes y el recinto girado -----------------------------------------------------------------------------------------------------


class SharedVertexTest(unittest.TestCase):
    """«Un nodo común a tres etiquetas es un solo punto por construcción» (A2) y la frontera que corta el recinto, en los dos lados, el mismo punto."""

    def test_the_vertex_common_to_three_phases_is_one_exact_point(self) -> None:
        marks = [rect_mark("A", 1, (0, 0, 10, 20)), rect_mark("B", 2, (10, 10, 20, 20)), rect_mark("C", 3, (10, 0, 20, 10))]
        box = (0.0, 0.0, 20.0, 20.0)
        got, _ = run(assign(job_of(marks, box=box)), box_enclosure(box))
        check_partition(self, got, box_enclosure(box), 400.0)
        common = (X0 + 10.0, Y0 + 10.0)
        found = vertices_of(got)
        self.assertEqual(found[common], {"A", "B", "C"})
        near = [p for p in found if abs(p[0] - common[0]) < 1e-6 and abs(p[1] - common[1]) < 1e-6]
        self.assertEqual(near, [common])
        for phase in got.phases:
            self.assertEqual(sum(1 for rings in phase.polygons for ring in rings for p in ring.tolist() if tuple(p) == common), 1)

    def test_straight_runs_keep_only_the_nodes_other_phases_need(self) -> None:
        marks = [rect_mark("A", 1, (0, 0, 10, 20)), rect_mark("B", 2, (10, 10, 20, 20)), rect_mark("C", 3, (10, 0, 20, 10))]
        box = (0.0, 0.0, 20.0, 20.0)
        got, _ = run(assign(job_of(marks, box=box)), box_enclosure(box))
        counts = {phase.name: sum(len(ring) for rings in phase.polygons for ring in rings) for phase in got.phases}
        self.assertEqual(counts, {"A": 5, "B": 4, "C": 4})  # A: sus cuatro esquinas y el vértice de B con C; B y C, un rectángulo

    def test_a_rotated_enclosure_gives_shared_crossings_with_the_same_bits(self) -> None:
        theta = math.radians(30.0)
        c, s = math.cos(theta), math.sin(theta)
        corners = np.array([[-8.0, -6.0], [8.0, -6.0], [8.0, 6.0], [-8.0, 6.0]]) @ np.array([[c, s], [-s, c]]) + np.array([20.0, 20.0])
        parts = (polygons.Polygon(1, "recinto", (corners + SHIFT,)),)
        marks = [rect_mark("A", 1, (0, 0, 14.3, 40)), rect_mark("B", 2, (14.3, 19.7, 40, 40)), rect_mark("C", 3, (14.3, 0, 40, 19.7))]
        reglas = model.PhaseRules(dilation_m=0.0, extension_m=0.0, min_width_m=1.0, min_area_m2=1.0, simplify_m=2.0, step_m=0.5)
        job = model.PhasesJob("prueba", "Marcas", parts, tuple(marks), reglas, 0.5)
        got, _ = run(assign(job), parts)
        check_partition(self, got, parts, 16.0 * 12.0)
        assert_welded(self, got)
        self.assertEqual(vertices_of(got) != {}, True)

    def test_a_rotated_enclosure_with_the_extension_and_diagonal_borders(self) -> None:
        theta = math.radians(20.0)
        c, s = math.cos(theta), math.sin(theta)
        corners = np.array([[-45.0, -30.0], [45.0, -30.0], [45.0, 30.0], [-45.0, 30.0]]) @ np.array([[c, s], [-s, c]]) + np.array([60.0, 50.0])
        parts = (polygons.Polygon(1, "recinto", (corners + SHIFT,)),)
        marks = [rect_mark("A", 1, (30, 30, 50, 45)), rect_mark("B", 2, (70, 30, 90, 45)), rect_mark("C", 3, (50, 60, 70, 75))]
        reglas = model.PhaseRules(dilation_m=0.0, extension_m=50.0, min_width_m=1.0, min_area_m2=1.0, simplify_m=2.0, step_m=1.0)
        job = model.PhasesJob("prueba", "Marcas", parts, tuple(marks), reglas, 1.0)
        got, _ = run(assign(job), parts)
        check_partition(self, got, parts, 90.0 * 60.0)
        assert_welded(self, got)


# --- Recintos que no son un rectángulo -------------------------------------------------------------------------------------------------------


class EnclosureShapesTest(unittest.TestCase):
    def test_an_l_shaped_enclosure_is_not_convex_and_is_covered_exactly(self) -> None:
        ell = np.array([[0, 0], [20, 0], [20, 10], [10, 10], [10, 20], [0, 20]], dtype=float)
        parts = (polygons.Polygon(1, "recinto", (ell + SHIFT,)),)
        marks = [rect_mark("A", 1, (1, 1, 9, 19)), rect_mark("B", 2, (11, 1, 19, 9))]
        job = job_of(marks, box=(0, 0, 20, 20), parts=parts, extension=20.0, step=0.5)
        got, _ = run(assign(job), parts)
        check_partition(self, got, parts, 300.0)
        self.assertEqual(sum(len(phase.polygons) for phase in got.phases), 2)

    def test_the_outer_edge_is_exactly_the_enclosure_even_when_it_cuts_the_cells(self) -> None:
        ell = np.array([[0.3, 0.2], [19.8, 0.2], [19.8, 9.7], [10.3, 9.7], [10.3, 19.9], [0.3, 19.9]], dtype=float)
        parts = (polygons.Polygon(1, "recinto", (ell + SHIFT,)),)
        marks = [rect_mark("A", 1, (1, 1, 9, 19)), rect_mark("B", 2, (11, 1, 19, 9))]
        job = job_of(marks, box=(0, 0, 20, 20), parts=parts, extension=20.0)
        got, _ = run(assign(job), parts)
        expected = ring_area(ell + SHIFT)
        check_partition(self, got, parts, expected)
        corner = (X0 + 10.3, Y0 + 9.7)
        self.assertIn(corner, vertices_of(got))  # el vértice reflejo del recinto es un vértice de la fase

    def test_an_enclosure_with_an_island_has_a_hole_in_the_phases(self) -> None:
        outer = pdata.rect_ring(0, 0, 30, 30) + SHIFT
        island = pdata.rect_ring(12, 12, 18, 18)[::-1] + SHIFT
        parts = (polygons.Polygon(1, "recinto", (outer, island)),)
        marks = [rect_mark("A", 1, (2, 2, 14, 28)), rect_mark("B", 2, (16, 2, 28, 28))]
        job = job_of(marks, box=(0, 0, 30, 30), parts=parts, extension=30.0)
        got, _ = run(assign(job), parts)
        check_partition(self, got, parts, 900.0 - 36.0)
        # la isla (12 a 18) parte la frontera de A y la de B: cada una la rodea con una muesca, sin hueco
        self.assertEqual([len(rings) for phase in got.phases for rings in phase.polygons], [1, 1])
        self.assertEqual(outside_area(got, parts) <= 1e-6, True)

    def test_an_island_of_the_enclosure_inside_one_phase_is_a_hole_of_that_phase(self) -> None:
        outer = pdata.rect_ring(0, 0, 30, 30) + SHIFT
        island = pdata.rect_ring(12, 12, 18, 18)[::-1] + SHIFT
        parts = (polygons.Polygon(1, "recinto", (outer, island)),)
        marks = [rect_mark("A", 1, (1, 1, 29, 29))]
        job = job_of(marks, box=(0, 0, 30, 30), parts=parts, extension=10.0)
        got, _ = run(assign(job), parts)
        check_partition(self, got, parts, 900.0 - 36.0)
        (phase,) = got.phases
        self.assertEqual([len(rings) for rings in phase.polygons], [2])
        self.assertAlmostEqual(abs(ring_area(phase.polygons[0][1])), 36.0, delta=1e-9)

    def test_two_polygons_of_the_enclosure_give_phases_in_both(self) -> None:
        parts = (polygons.Polygon(1, "norte", (pdata.rect_ring(0, 0, 10, 10) + SHIFT,)), polygons.Polygon(2, "sur", (pdata.rect_ring(20, 0, 30, 10) + SHIFT,)))
        marks = [rect_mark("A", 1, (1, 1, 9, 9)), rect_mark("B", 2, (21, 1, 29, 9))]
        job = job_of(marks, box=(0, 0, 30, 10), parts=parts, extension=5.0)
        got, _ = run(assign(job), parts)
        check_partition(self, got, parts, 200.0)
        self.assertEqual([len(phase.polygons) for phase in got.phases], [1, 1])


# --- Huecos interiores y varias partes --------------------------------------------------------------------------------------------------------


class ShapesOfPhasesTest(unittest.TestCase):
    def test_a_phase_with_an_island_of_another_phase_has_an_interior_hole(self) -> None:
        box = (0.0, 0.0, 30.0, 30.0)
        outer = pdata.rect_ring(1, 1, 29, 29) + SHIFT
        hole = pdata.rect_ring(10, 10, 20, 20)[::-1] + SHIFT
        marks = [model.PhaseMark("Anillo", 1, kind="polygon", parts=(outer, hole)), rect_mark("Isla", 2, (10, 10, 20, 20))]
        got, _ = run(assign(job_of(marks, box=box, extension=5.0)), box_enclosure(box))
        check_partition(self, got, box_enclosure(box), 900.0)
        ring_phase, island = got.phases
        self.assertEqual([len(rings) for rings in ring_phase.polygons], [2])
        self.assertAlmostEqual(ring_phase.area_m2, 900.0 - 100.0, delta=1e-9)
        self.assertAlmostEqual(island.area_m2, 100.0, delta=1e-9)
        self.assertAlmostEqual(abs(ring_area(ring_phase.polygons[0][1])), 100.0, delta=1e-9)
        # el hueco de una y el contorno de la otra son los mismos vértices, en sentido contrario
        hole_ring, island_ring = ring_phase.polygons[0][1], island.polygons[0][0]
        self.assertEqual(sorted(map(tuple, hole_ring.tolist())), sorted(map(tuple, island_ring.tolist())))

    def test_a_phase_with_several_parts_keeps_every_part(self) -> None:
        labels = np.zeros((10, 14), dtype=np.int32)
        labels[1:4, 1:5] = 1
        labels[6:9, 8:13] = 1  # dos partes de F1 separadas
        labels[labels == 0] = 2
        got, _ = run(by_hand(labels), box_enclosure((0, 0, 14, 10)))
        f1, f2 = got.phases
        self.assertEqual(len(f1.polygons), 2)
        self.assertAlmostEqual(f1.area_m2, 12.0 + 15.0, delta=1e-9)
        self.assertAlmostEqual(f1.area_m2 + f2.area_m2, 140.0, delta=1e-9)
        self.assertEqual(len(f2.polygons), 1)
        self.assertEqual(len(f2.polygons[0]), 3)  # el exterior y los dos huecos (las partes de F1)

    def test_pieces_that_touch_at_a_corner_are_two_polygons_of_the_same_phase(self) -> None:
        labels = np.full((6, 6), 2, dtype=np.int32)
        labels[1:3, 1:3] = 1
        labels[3:5, 3:5] = 1  # dos cuadrados de F1 que solo se tocan en un vértice
        got, _ = run(by_hand(labels), box_enclosure((0, 0, 6, 6)))
        f1, f2 = got.phases
        self.assertEqual([len(rings) for rings in f1.polygons], [1, 1])
        self.assertAlmostEqual(f1.area_m2, 8.0, delta=1e-9)
        self.assertEqual(geometry.problems(list(f1.polygons)), ())

    def test_a_hole_that_touches_its_phase_at_a_corner_is_warned_as_not_valid(self) -> None:
        """Un hueco que toca el exterior en un vértice (celdas en diagonal) no es un polígono válido para ``gis.polygons``: se avisa (``res.phase_invalid``), no se calla."""
        labels = np.full((7, 7), 1, dtype=np.int32)
        labels[3, 3] = 2  # el hueco
        labels[4:, 4:] = 3  # su esquina inferior derecha toca el vértice (4, 4)
        got, _ = run(by_hand(labels), box_enclosure((0, 0, 7, 7)))
        total = math.fsum(phase.area_m2 for phase in got.phases)
        self.assertAlmostEqual(total, 49.0, delta=1e-9)
        self.assertEqual([finding.code for finding in got.findings], ["res.phase_invalid"])
        self.assertEqual(got.findings[0].phase, "F1")
        self.assertFalse(got.findings[0].blocking)

    def test_random_label_fields_have_the_area_of_their_cells(self) -> None:
        """Oráculo de celdas: cada fase mide sus celdas por el área de la celda y Σ = el recinto, con campos de etiquetas aleatorios en bloques (pinzamientos incluidos)."""
        rng = np.random.default_rng(20261127)
        for case in range(12):
            blocks = rng.integers(1, 5, size=(6, 8))
            labels = np.kron(blocks, np.ones((3, 3), dtype=np.int32)).astype(np.int32)
            labels = np.where(rng.random(labels.shape) < 0.04, rng.integers(1, 5, size=labels.shape), labels).astype(np.int32)
            assignment = by_hand(labels, step=1.0)
            parts = box_enclosure((0, 0, labels.shape[1], labels.shape[0]))
            got, _ = run(assignment, parts)
            with self.subTest(case=case):
                counts = np.bincount(labels.ravel(), minlength=5)[1:]
                for phase, cells in zip(got.phases, counts, strict=True):
                    self.assertAlmostEqual(phase.area_m2, float(cells), delta=1e-9)
                self.assertAlmostEqual(got.area_m2, float(labels.size), delta=1e-9)
                self.assertLessEqual(gap_area(got, parts), 1e-6)
                self.assertLessEqual(overlap_area(got), 1e-6)

    def test_cells_of_two_metres_scale_the_area(self) -> None:
        labels = np.ones((4, 5), dtype=np.int32)
        labels[:, 3:] = 2
        got, _ = run(by_hand(labels, step=2.0), box_enclosure((0, 0, 10, 8)))
        self.assertAlmostEqual(got.phases[0].area_m2, 4 * 3 * 4.0, delta=1e-9)
        self.assertAlmostEqual(got.phases[1].area_m2, 4 * 2 * 4.0, delta=1e-9)
        self.assertAlmostEqual(got.phases[0].perimeter_m, 2 * (6.0 + 8.0), delta=1e-9)


# --- Lo que el recinto no cubre, cancelar y las entradas ---------------------------------------------------------------------------------------


class RejectionsAndSafetyTest(unittest.TestCase):
    @staticmethod
    def make() -> tuple[Any, Any]:
        box = (0.0, 0.0, 30.0, 30.0)
        marks = [rect_mark("A", 1, (2, 2, 14, 28)), rect_mark("B", 2, (16, 2, 28, 28)), base.rest()]
        job = job_of(marks, box=box, extension=5.0)
        return assign(job), box_enclosure(box)

    def test_an_assignment_that_cannot_be_created_is_not_vectorized(self) -> None:
        box = (0.0, 0.0, 30.0, 30.0)
        job = job_of([rect_mark("A", 1, (2, 2, 14, 28))], box=box)  # sin «resto» queda lo no asignado
        assignment = assign(job)
        self.assertFalse(assignment.creatable)
        with self.assertRaises(ValueError):
            vector.vectorize_steps(assignment, box_enclosure(box))

    def test_the_part_of_the_enclosure_no_cell_covers_is_a_gap_that_is_warned(self) -> None:
        big = polygons.Polygon(1, "recinto", (pdata.rect_ring(0, 0, 20, 20) + SHIFT,))
        speck = polygons.Polygon(2, "mota", (pdata.rect_ring(40, 8, 40.4, 8.4) + SHIFT,))  # 0,16 m² a más de tres celdas de cualquier etiqueta
        parts = (big, speck)
        job = job_of([rect_mark("A", 1, (2, 2, 18, 18))], box=(0, 0, 41, 20), parts=parts, extension=5.0)
        got, _ = run(assign(job), parts)
        gaps = [finding for finding in got.findings if finding.code == "res.phase_gap"]
        self.assertEqual(len(gaps), 1)
        self.assertAlmostEqual(gaps[0].area_m2 or 0.0, 0.16, delta=1e-9)
        self.assertFalse(gaps[0].blocking)
        place = gaps[0].place
        assert place is not None
        self.assertAlmostEqual(place[0], X0 + 40.2, delta=1e-9)
        self.assertAlmostEqual(place[1], Y0 + 8.2, delta=1e-9)
        self.assertAlmostEqual(got.area_m2, 400.0, delta=1e-9)

    def test_closing_the_generator_midway_leaves_nothing_and_the_next_run_is_whole(self) -> None:
        assignment, parts = self.make()
        before = (digest_labels(assignment), [ring.copy() for part in parts for ring in part.rings])
        steps = vector.vectorize_steps(assignment, parts, budget_s=1e-9)  # una unidad por paso
        for _ in range(3):
            next(steps)
        steps.close()
        after = (digest_labels(assignment), [ring.copy() for part in parts for ring in part.rings])
        self.assertEqual(before[0], after[0])
        for a, b in zip(before[1], after[1], strict=True):
            np.testing.assert_array_equal(a, b)
        whole, _ = run(assignment, parts)
        again, _ = run(assignment, parts)
        self.assertEqual(digest(whole), digest(again))

    def test_a_single_unit_per_step_gives_the_same_partition(self) -> None:
        assignment, parts = self.make()
        slow, steps = run(assignment, parts, budget_s=1e-9)
        fast, few = run(assignment, parts)
        self.assertGreater(len(steps), len(few))
        self.assertEqual(digest(slow), digest(fast))

    def test_the_inputs_are_not_modified(self) -> None:
        assignment, parts = self.make()
        labels = assignment.labels.copy()
        inside = assignment.enclosure.copy()
        rings = [ring.copy() for part in parts for ring in part.rings]
        run(assignment, parts)
        np.testing.assert_array_equal(assignment.labels, labels)
        np.testing.assert_array_equal(assignment.enclosure, inside)
        for ring, kept in zip((ring for part in parts for ring in part.rings), rings, strict=True):
            np.testing.assert_array_equal(ring, kept)

    def test_the_vectorize_helper_gives_the_same_as_the_steps(self) -> None:
        assignment, parts = self.make()
        self.assertEqual(digest(vector.vectorize(assignment, parts)), digest(run(assignment, parts)[0]))

    def test_the_rules_and_the_step_travel_in_the_partition(self) -> None:
        assignment, parts = self.make()
        reglas = model.PhaseRules(dilation_m=0.0, extension_m=5.0, min_width_m=1.0, min_area_m2=1.0, simplify_m=2.0, step_m=1.0)
        got = vector.vectorize(assignment, parts, rules=reglas)
        self.assertEqual(got.rules, reglas)
        self.assertEqual(got.step_m, 1.0)


def digest_labels(assignment: Any) -> str:
    return hashlib.sha256(np.ascontiguousarray(assignment.labels).tobytes()).hexdigest()


if __name__ == "__main__":
    unittest.main()
