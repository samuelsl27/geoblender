# SPDX-License-Identifier: GPL-3.0-or-later
"""El grafo de arcos y la simplificación con topología (spec 022, T08; HU-022-1; RF-022-06; plan 022 §5.4 A3 y A4 y §2.1; CE-022-01).

Simplificar el anillo de cada fase por separado desincroniza los vértices comunes (huecos y solapes). Aquí cada frontera común se simplifica **una vez**. Los oráculos son
independientes del código: las áreas de la geometría con la fórmula de la lazada (``test_phases_vector``), los huecos y los solapes con ``gis.polygons.overlay`` y ``overlaps``, y las
distancias entre vértices y fronteras a fuerza bruta.

Casos: el grafo de tres franjas (arcos interiores y de borde, cada arco una vez en sus dos fases); simplificar a 2 m sigue sin huecos ni solapes y con Σ áreas = el recinto a ≤ 10⁻⁹; **ningún
vértice común se desincroniza**; ningún vértice quitado queda a más de la tolerancia de la frontera y ninguno nuevo aparece; el borde exterior no cambia; una fase que desaparecería, rechazo con la
fase y la tolerancia; un cruce se resuelve dividiendo la tolerancia por 2; **una batería aleatoria de 100 particiones**; determinismo, entradas intactas y cancelar; y las 20 fases sobre 40 ha.

**Paso «hito» (T63; B-2, DIFF-022g; plan 022 §7.4):** las clases pesadas (``RuggedBoundariesTest``, ``RandomBatteryTest`` y ``TwentyPhasesTest``, ≈ 9 s) pasaron a ``milestone_phases_topology.py``, que ejecuta el paso «hito» de ``tools/check.py --completo``; lo demás se queda en el «verde».
"""

from __future__ import annotations

import math
import unittest
from collections import Counter
from typing import Any
from unittest import mock

import numpy as np

from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.unit.reserves import test_phases_vector as vt

model = import_geoblender("reserves.phases_model")
topo = import_geoblender("reserves.phases_topology")
vector = import_geoblender("reserves.phases_vector")
messages = import_geoblender("reserves.messages")
geometry = import_geoblender("gis.polygons")
polygons = import_geoblender("reserves.polygons")

SHIFT = vt.SHIFT
BASE = SHIFT.astype(np.float64)


# --- Los ayudantes -------------------------------------------------------------------------------------------------------------------------


def labels_partition(labels: np.ndarray, *, step: float = 1.0) -> tuple[Any, Any]:
    """La partición (T07) de un campo de etiquetas a mano y su recinto (la caja de la malla)."""
    parts = vt.box_enclosure((0.0, 0.0, labels.shape[1] * step, labels.shape[0] * step))
    got, _ = vt.run(vt.by_hand(labels, step=step), parts)
    return got, parts


def hand_partition(shapes: dict[str, list[list[list[tuple[float, float]]]]]) -> Any:
    """Una partición a mano: nombre → polígonos → anillos (el primero, el exterior antihorario; los demás, huecos horarios), en locales."""
    phases = []
    for number, (name, polys) in enumerate(shapes.items(), start=1):
        absolute = tuple(tuple(np.array(ring, dtype=np.float64) + BASE for ring in rings) for rings in polys)
        area, perimeter = vector.phase_metrics(absolute)
        phases.append(model.Phase(model.PhaseSpec(name, number), absolute, area, perimeter))
    return model.Partition(tuple(phases), 1.0)


def problem_counts(partition: Any, *, cross: bool = True) -> Counter[tuple[str, str, str]]:
    """Los problemas de los polígonos de la partición como (fase, problema, otra fase): de todos juntos (con los solapes entre fases) o, sin ``cross``, de cada fase por separado."""
    if not cross:
        return Counter((phase.name, p.problem, "") for phase in partition.phases for p in geometry.problems(list(phase.polygons)))
    flat = vt.every_polygon(partition)
    owner = [phase.name for phase in partition.phases for _ in phase.polygons]
    return Counter((owner[p.index], p.problem, owner[p.other] if p.other is not None else "") for p in geometry.problems(flat))


def covering_count(partition: Any, samples: np.ndarray) -> np.ndarray:
    """A cada punto de ``samples``, en cuántas fases está (par-impar de un rayo hacia +X, a mano): 1 en todos si no hay huecos ni solapes."""
    total = np.zeros(len(samples), dtype=np.int64)
    for phase in partition.phases:
        inside = np.zeros(len(samples), dtype=bool)
        for rings in phase.polygons:
            for ring in rings:
                a, b = ring, np.roll(ring, -1, axis=0)
                for k in range(len(a)):
                    spans = (a[k, 1] > samples[:, 1]) != (b[k, 1] > samples[:, 1])
                    with np.errstate(divide="ignore", invalid="ignore"):
                        x = a[k, 0] + (samples[:, 1] - a[k, 1]) * (b[k, 0] - a[k, 0]) / (b[k, 1] - a[k, 1])
                    inside ^= spans & (samples[:, 0] < x)
        total += inside
    return total


def boundary_distance(points: np.ndarray, phase: Any) -> np.ndarray:
    """A fuerza bruta, la distancia de cada punto a la frontera (todos los anillos) de ``phase``."""
    starts = np.concatenate([ring for rings in phase.polygons for ring in rings])
    ends = np.concatenate([np.roll(ring, -1, axis=0) for rings in phase.polygons for ring in rings])
    direction = ends - starts
    length2 = (direction * direction).sum(axis=1)
    best = np.full(len(points), np.inf)
    chunk = max(1, 2_000_000 // max(1, len(starts)))
    for low in range(0, len(points), chunk):
        rel = points[low:low + chunk, None, :] - starts[None, :, :]
        t = np.clip((rel * direction[None]).sum(axis=2) / np.where(length2 > 0, length2, 1.0)[None], 0.0, 1.0)
        offset = rel - t[:, :, None] * direction[None]
        best[low:low + chunk] = np.sqrt((offset * offset).sum(axis=2)).min(axis=1)
    return best


def vertex_set(phase: Any) -> set[tuple[float, float]]:
    return {(x, y) for rings in phase.polygons for ring in rings for x, y in ring.tolist()}


def on_box(points: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    x0, y0, x1, y1 = box
    x, y = points[:, 0] - X0, points[:, 1] - Y0
    return (np.abs(x - x0) < 1e-9) | (np.abs(x - x1) < 1e-9) | (np.abs(y - y0) < 1e-9) | (np.abs(y - y1) < 1e-9)


X0, Y0 = vt.X0, vt.Y0


def assert_simplified(case: unittest.TestCase, before: Any, after: Any, parts: Any, tolerance: float, *, expected_area: float | None = None, sample: int = 1, gaps: bool = True) -> None:
    """Lo que debe cumplir toda simplificación: Σ áreas = el recinto, 0 huecos y 0 solapes, vértices comunes sincronizados, los problemas no empeoran, ningún vértice quitado a más de
    ``tolerance`` de la frontera nueva y ningún vértice nuevo."""
    total_before = math.fsum(vt.phase_area(phase) for phase in before.phases)
    total_after = math.fsum(vt.phase_area(phase) for phase in after.phases)
    case.assertAlmostEqual(total_after / total_before, 1.0, delta=1e-9)
    if expected_area is not None:
        case.assertAlmostEqual(total_after / expected_area, 1.0, delta=1e-9)
    # ``overlay`` se equivoca con los pinzamientos (dos celdas en diagonal): el hueco que ya daba antes no cuenta; el que importa lo dice Σ áreas = el recinto con 0 solapes y nada fuera.
    if gaps:
        case.assertLessEqual(vt.gap_area(after, parts), vt.gap_area(before, parts) + 1e-6, "hueco")
    if gaps:
        case.assertLessEqual(vt.outside_area(after, parts), 1e-6, "fuera del recinto")
    else:  # el recinto de la batería es una caja: nada fuera de ella
        corners = np.concatenate([ring for part in parts for ring in part.rings])
        low, high = corners.min(axis=0), corners.max(axis=0)
        # sin huecos ni solapes, a puntos generales (ni en una frontera ni en un nodo): cada uno, en exactamente una fase
        rng = np.random.default_rng(5)
        samples = low + (high - low) * rng.random((400, 2))
        counts = covering_count(after, samples)
        case.assertTrue(bool((counts == 1).all()), f"{int((counts != 1).sum())} puntos de 400 no están en una sola fase (huecos o solapes)")
        for phase in after.phases:
            for rings in phase.polygons:
                for ring in rings:
                    case.assertTrue(bool(((ring >= low - 1e-9) & (ring <= high + 1e-9)).all()), "fuera del recinto")
    if gaps:
        case.assertLessEqual(vt.overlap_area(after), 1e-6, "solape")
    vt.assert_welded(case, after)
    worse = problem_counts(after, cross=gaps) - problem_counts(before, cross=gaps)
    case.assertEqual(dict(worse), {}, f"problemas nuevos: {worse}")
    for old, new in zip(before.phases, after.phases, strict=True):
        case.assertEqual(old.name, new.name)
        case.assertLessEqual(vertex_set(new), vertex_set(old), f"«{old.name}» tiene un vértice que no era suyo")
        if new.polygons:
            case.assertAlmostEqual(new.area_m2, vt.phase_area(new), delta=1e-9 * max(1.0, abs(new.area_m2)))
        if old.polygons and new.polygons:
            points = np.array(sorted(vertex_set(old)))[::sample]
            far = float(boundary_distance(points, new).max())
            case.assertLessEqual(far, tolerance + 1e-9, f"un vértice de «{old.name}» queda a {far} m de su frontera nueva")


def digest_of(partition: Any) -> str:
    return vt.digest(partition)


def three_stripes() -> tuple[Any, Any]:
    labels = np.zeros((6, 12), dtype=np.int32)
    labels[:, :4], labels[:, 4:8], labels[:, 8:] = 1, 2, 3
    return labels_partition(labels)


# --- El grafo -----------------------------------------------------------------------------------------------------------------------------


class TopologyTest(unittest.TestCase):
    """A3: los arcos entre nodos, cada uno una vez y en sus dos fases."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.partition, cls.parts = three_stripes()
        cls.topology = topo.build_topology(cls.partition, cls.parts)

    def test_two_interior_arcs_and_four_arcs_against_the_edge(self) -> None:
        arcs = self.topology.arcs
        self.assertEqual(len(arcs), 6)
        self.assertEqual(sorted(arc.pair for arc in arcs if not arc.boundary), [(0, 1), (1, 2)])
        self.assertEqual(sorted(arc.pair for arc in arcs if arc.boundary), [(0, -1), (1, -1), (1, -1), (2, -1)])
        self.assertFalse(any(arc.ring for arc in arcs))

    def test_the_arc_between_two_phases_is_one_arc_walked_in_opposite_senses(self) -> None:
        legs = {(path.phase, leg.arc): leg.reverse for path in self.topology.rings for leg in path.legs}
        interior = [k for k, arc in enumerate(self.topology.arcs) if arc.pair == (0, 1)]
        self.assertEqual(len(interior), 1)
        self.assertEqual((legs[(0, interior[0])], legs[(1, interior[0])]), (False, True))

    def test_every_ring_is_rebuilt_from_its_arcs(self) -> None:
        for path in self.topology.rings:
            pieces = [(self.topology.arcs[leg.arc].points[::-1] if leg.reverse else self.topology.arcs[leg.arc].points)[:-1] for leg in path.legs]
            ring = np.concatenate(pieces)
            original = self.partition.phases[path.phase].polygons[path.polygon][path.ring]
            self.assertEqual({tuple(p) for p in ring.tolist()}, {tuple(p) for p in original.tolist()})
            self.assertAlmostEqual(abs(vt.ring_area(ring)), abs(vt.ring_area(original)), delta=1e-9)

    def test_the_arcs_are_read_only_float64_and_end_in_nodes(self) -> None:
        for arc in self.topology.arcs:
            self.assertEqual(arc.points.dtype, np.float64)
            self.assertFalse(arc.points.flags.writeable)
            self.assertFalse(arc.nodes.flags.writeable)
        self.assertEqual(self.topology.loose_edges, 0)

    def test_an_island_is_a_closed_ring_arc_shared_by_both_phases(self) -> None:
        labels = np.ones((9, 9), dtype=np.int32)
        labels[3:6, 3:6] = 2
        got, parts = labels_partition(labels)
        built = topo.build_topology(got, parts)
        rings = [arc for arc in built.arcs if arc.ring and not arc.boundary]
        self.assertEqual(len(rings), 1)
        self.assertEqual(sum(1 for arc in built.arcs if arc.ring and arc.boundary), 1)  # el borde de la fase que rodea, sin ningún nodo
        self.assertEqual(rings[0].pair, (0, 1))
        self.assertTrue(np.array_equal(rings[0].points[0], rings[0].points[-1]))
        paths = [(path.phase, path.ring, path.legs) for path in built.rings]
        self.assertEqual(sorted((phase, ring) for phase, ring, _ in paths), [(0, 0), (0, 1), (1, 0)])
        self.assertEqual({legs[0].arc for _, _, legs in paths if len(legs) == 1 and legs[0].arc == built.arcs.index(rings[0])}, {built.arcs.index(rings[0])})

    def test_a_gap_or_an_overlap_between_phases_is_an_error(self) -> None:
        gap = hand_partition({"A": [[[(0, 0), (40, 0), (40, 50), (0, 50)]]], "C": [[[(60, 0), (100, 0), (100, 50), (60, 50)]]]})
        parts = vt.box_enclosure((0.0, 0.0, 100.0, 50.0))
        with self.assertRaises(ValueError) as caught:
            topo.build_topology(gap, parts)
        self.assertIn("hueco o un solape", str(caught.exception))
        overlap = hand_partition({"A": [[[(0, 0), (60, 0), (60, 50), (0, 50)]]], "C": [[[(40, 0), (100, 0), (100, 50), (40, 50)]]]})
        with self.assertRaises(ValueError):
            topo.build_topology(overlap, parts)
        topo.build_topology(gap)  # sin recinto no se puede saber qué es el borde

    def test_a_gap_the_partition_already_warns_of_is_kept_as_it_is(self) -> None:
        shapes = {"A": [[[(0, 0), (40, 0), (40, 50), (0, 50)]]], "C": [[[(60, 0), (100, 0), (100, 50), (60, 50)]]]}
        warned = hand_partition(shapes)
        warned = model.Partition(warned.phases, 1.0, findings=(model.PhaseFinding("res.phase_gap", place=(50.0, 25.0), area_m2=1000.0,
                                                                                   values={"value": "1000", "place": "50, 25", "phases": "A, C"}),))
        built = topo.build_topology(warned, vt.box_enclosure((0.0, 0.0, 100.0, 50.0)))
        self.assertGreater(built.loose_edges, 0)
        after = topo.simplify(built, 2.0)
        for old, new in zip(warned.phases, after.phases, strict=True):
            self.assertEqual(vertex_set(old), vertex_set(new))

    def test_equal_directed_edges_are_an_overlap(self) -> None:
        twice = hand_partition({"A": [[[(0, 0), (10, 0), (10, 10), (0, 10)]]], "B": [[[(0, 0), (10, 0), (10, 10), (0, 10)]]]})
        with self.assertRaises(ValueError):
            topo.build_topology(twice)


# --- Simplificar --------------------------------------------------------------------------------------------------------------------------


class SimplifyTest(unittest.TestCase):
    def test_the_bump_of_one_metre_is_removed_and_the_area_goes_to_the_neighbour(self) -> None:
        labels = np.ones((12, 12), dtype=np.int32)
        labels[:, 6:] = 2
        labels[5, 6] = 1  # una cuña de 1 m² de la fase 1 en la 2
        got, parts = labels_partition(labels)
        after = topo.simplify(topo.build_topology(got, parts), 2.0)
        assert_simplified(self, got, after, parts, 2.0, expected_area=144.0)
        counts = [sum(len(ring) for rings in phase.polygons for ring in rings) for phase in after.phases]
        self.assertEqual(counts, [4, 4])  # dos rectángulos
        self.assertEqual([round(g.gain_m2, 9) for g in after.gains], [-1.0, 1.0])
        self.assertEqual([g.phase for g in after.gains], ["F1", "F2"])
        self.assertAlmostEqual(after.gains[0].gain_pct, -100.0 / 73.0, delta=1e-9)  # 1 m² de 73
        self.assertAlmostEqual(after.gains[0].before_m2, 73.0, delta=1e-9)
        self.assertAlmostEqual(after.gains[1].after_m2, 72.0, delta=1e-9)

    def test_the_gains_of_all_the_phases_add_up_to_zero(self) -> None:
        got, parts = labels_partition(self_staircase())
        after = topo.simplify(topo.build_topology(got, parts), 2.0)
        assert_simplified(self, got, after, parts, 2.0, expected_area=30.0 * 40.0)
        self.assertAlmostEqual(math.fsum(g.gain_m2 for g in after.gains), 0.0, delta=1e-9)
        self.assertLess(sum(len(ring) for phase in after.phases for rings in phase.polygons for ring in rings),
                        sum(len(ring) for phase in got.phases for rings in phase.polygons for ring in rings))

    def test_a_tiny_tolerance_keeps_the_geometry(self) -> None:
        got, parts = labels_partition(self_staircase())
        after = topo.simplify(topo.build_topology(got, parts), 1e-6)
        for old, new in zip(got.phases, after.phases, strict=True):
            self.assertEqual(vertex_set(old), vertex_set(new))
            self.assertAlmostEqual(old.area_m2, new.area_m2, delta=1e-9)
        self.assertEqual([g.gain_m2 for g in after.gains], [0.0] * len(after.gains))

    def test_the_edge_of_the_enclosure_does_not_change(self) -> None:
        box = (0.0, 0.0, 40.0, 30.0)
        got, parts = labels_partition(self_staircase())
        after = topo.simplify(topo.build_topology(got, parts), 2.0)
        for old, new in zip(got.phases, after.phases, strict=True):
            old_edge = {p for p in vertex_set(old) if bool(on_box(np.array([p]), box)[0])}
            new_edge = {p for p in vertex_set(new) if bool(on_box(np.array([p]), box)[0])}
            self.assertEqual(old_edge, new_edge, old.name)
        corners = {(X0 + x, Y0 + y) for x, y in ((0.0, 0.0), (40.0, 0.0), (40.0, 30.0), (0.0, 30.0))}
        self.assertLessEqual(corners, set().union(*(vertex_set(phase) for phase in after.phases)))

    def test_a_jagged_edge_of_the_enclosure_keeps_every_vertex_of_the_enclosure(self) -> None:
        zigzag = [(0, 0), (100, 0), (100, 50), (0, 50), (0.8, 40), (0, 30), (0.8, 20), (0, 10)]
        parts = (polygons.Polygon(1, "recinto", (np.array(zigzag, dtype=np.float64) + BASE,)),)
        two = hand_partition({
            "A": [[[(0, 0), (50, 0), (50, 50), (0, 50), (0.8, 40), (0, 30), (0.8, 20), (0, 10)]]],
            "B": [[[(50, 0), (100, 0), (100, 50), (50, 50)]]],
        })
        built = topo.build_topology(two, parts)
        self.assertEqual(sorted(arc.pair for arc in built.arcs), [(0, -1), (0, 1), (1, -1)])
        after = topo.simplify(built, 2.0)
        self.assertEqual(vertex_set(after.phases[0]), vertex_set(two.phases[0]))  # el zigzag, que cabe en la tolerancia, se queda entero
        for phase in after.phases:
            self.assertEqual(vt.phase_area(phase), vt.phase_area(two.phases[phase.spec.order - 1]))
        enclosure_vertices = {(x + X0, y + Y0) for x, y in zigzag}
        self.assertLessEqual(enclosure_vertices, set().union(*(vertex_set(phase) for phase in after.phases)))

    def test_a_phase_that_would_vanish_is_rejected_with_the_phase_and_the_tolerance(self) -> None:
        lens = hand_partition({
            "A": [[[(0, 0), (50, 0), (49.5, 10), (49.5, 20), (49.5, 30), (49.5, 40), (50, 50), (0, 50)]]],
            "B": [[[(50, 0), (50.5, 10), (50.5, 20), (50.5, 30), (50.5, 40), (50, 50), (49.5, 40), (49.5, 30), (49.5, 20), (49.5, 10)]]],
            "C": [[[(50, 0), (100, 0), (100, 50), (50, 50), (50.5, 40), (50.5, 30), (50.5, 20), (50.5, 10)]]],
        })
        parts = vt.box_enclosure((0.0, 0.0, 100.0, 50.0))
        built = topo.build_topology(lens, parts)
        with self.assertRaises(messages.ResError) as caught:
            topo.simplify(built, 2.0)
        self.assertEqual(caught.exception.args[0].count("«B»"), 1)
        self.assertEqual(caught.exception.values["phase"], "B")
        self.assertEqual(caught.exception.values["value"], 2.0)
        self.assertIn("2", caught.exception.text)
        self.assertEqual(caught.exception.msgid, messages.MESSAGES["res.phase_vanishes"].msgid)
        # con una tolerancia menor que su ancho, la fase se queda
        kept = topo.simplify(built, 0.4)
        self.assertEqual(len(kept.phases), 3)
        self.assertGreater(kept.phases[1].area_m2, 0.0)
        assert_simplified(self, lens, kept, parts, 0.4, expected_area=5000.0)

    def test_a_crossing_is_solved_by_halving_the_tolerance_of_the_arcs_involved(self) -> None:
        """La cuña X (0,9 m) se quita a 1 m y deja el islote C, que estaba debajo de ella, encima: se divide por 2 la tolerancia de X (y de C) y se rehace."""
        bump = [(0, 0), (25, 0.45), (50, 0.9), (75, 0.45), (100, 0)]
        shapes = {
            "A": [[[*bump, (100, 50), (0, 50)]]],
            "B": [[[(0, -50), (100, -50), (100, 0), *bump[::-1][1:], ], [(40, 0.1), (40, 0.5), (60, 0.5), (60, 0.1)]]],
            "C": [[[(40, 0.1), (60, 0.1), (60, 0.5), (40, 0.5)]]],
        }
        pocket = hand_partition(shapes)
        parts = vt.box_enclosure((0.0, -50.0, 100.0, 50.0))
        built = topo.build_topology(pocket, parts)
        steps = list(topo.simplify_steps(built, 1.0))
        done = steps[-1].result
        self.assertIsInstance(done, topo.Simplified)
        self.assertGreaterEqual(int(done.halvings.max()), 1)
        self.assertGreaterEqual(done.rounds, 2)
        self.assertLessEqual(int(done.halvings.max()), topo.MAX_HALVINGS)
        assert_simplified(self, pocket, done.partition, parts, 1.0, expected_area=10000.0)
        hole = done.partition.phases[1].polygons[0][1]
        self.assertGreater(float(hole[:, 1].min() - Y0), -1.0)

    def test_a_crossing_that_halving_cannot_solve_is_rejected_with_the_phase_and_the_tolerance(self) -> None:
        bump = [(0, 0), (25, 0.45), (50, 0.9), (75, 0.45), (100, 0)]
        pocket = hand_partition({
            "A": [[[*bump, (100, 50), (0, 50)]]],
            "B": [[[(0, -50), (100, -50), (100, 0), *bump[::-1][1:]], [(40, 0.1), (40, 0.5), (60, 0.5), (60, 0.1)]]],
            "C": [[[(40, 0.1), (60, 0.1), (60, 0.5), (40, 0.5)]]],
        })
        built = topo.build_topology(pocket, vt.box_enclosure((0.0, -50.0, 100.0, 50.0)))
        with mock.patch.object(topo, "MAX_HALVINGS", 0), self.assertRaises(messages.ResError) as caught:
            topo.simplify(built, 1.0)
        self.assertEqual(caught.exception.msgid, messages.MESSAGES["res.phase_simplify_crossing"].msgid)
        self.assertIn(caught.exception.values["phase"], {"A", "B", "C"})
        self.assertEqual(caught.exception.values["value"], 1.0)
        self.assertIn("«" + caught.exception.values["phase"] + "»", caught.exception.text)

    def test_a_tolerance_that_is_not_positive_is_refused(self) -> None:
        built = topo.build_topology(*three_stripes()[:1])
        for bad in (0.0, -1.0, math.nan, math.inf):
            with self.assertRaises(ValueError):
                topo.simplify_steps(built, bad)
        with self.assertRaises(TypeError):
            topo.simplify_steps(built, "2")  # type: ignore[arg-type]


def self_staircase() -> np.ndarray:
    """30 × 40 celdas con una frontera en escalera de 45° entre dos fases (celda a celda)."""
    rows, cols = 30, 40
    col = np.arange(cols)[None, :]
    row = np.arange(rows)[:, None]
    return np.where(col < 5 + row, 1, 2).astype(np.int32)


class FiveMarksTest(unittest.TestCase):
    """CE-022-01: las cinco marcas de 200 × 200 m, simplificadas a 2 m, siguen con Σ áreas = el recinto, 0 huecos, 0 solapes y 0 problemas."""

    def test_the_five_marks_simplified_to_two_metres(self) -> None:
        """RF-022-06, CE-022-01: las cinco marcas simplificadas a 2 m siguen con Σ áreas = el recinto, sin huecos ni solapes y con los vértices comunes sincronizados."""
        box = (0.0, 0.0, 200.0, 200.0)
        parts = vt.box_enclosure(box)
        job = vt.job_of(vt.from_data(pdata.marks_five()), box=box, dilation=10.0, extension=10.0, width=5.0, area=100.0)
        before, _ = vt.run(vt.assign(job), parts)
        after = topo.simplify(topo.build_topology(before, parts), 2.0)
        vt.check_partition(self, after, parts, pdata.ENCLOSURE_SIDE_M**2)
        assert_simplified(self, before, after, parts, 2.0, expected_area=pdata.ENCLOSURE_SIDE_M**2)
        self.assertEqual([phase.name for phase in after.phases], [phase.name for phase in before.phases])
        self.assertAlmostEqual(math.fsum(g.gain_m2 for g in after.gains), 0.0, delta=1e-9)


def _result(steps: Any) -> Any:
    last = None
    for last in steps:
        pass
    return last.result


# --- Determinismo, entradas y cancelar ---------------------------------------------------------------------------------------------------


class SafetyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.partition, cls.parts = labels_partition(self_staircase())
        cls.before = digest_of(cls.partition)

    def test_the_result_is_bit_for_bit_deterministic(self) -> None:
        first = topo.simplify(topo.build_topology(self.partition, self.parts), 2.0)
        second = topo.simplify(topo.build_topology(self.partition, self.parts), 2.0)
        self.assertEqual(digest_of(first), digest_of(second))
        self.assertEqual([g.gain_m2 for g in first.gains], [g.gain_m2 for g in second.gains])

    def test_the_inputs_are_not_modified(self) -> None:
        built = topo.build_topology(self.partition, self.parts)
        arcs = [arc.points.tobytes() for arc in built.arcs]
        topo.simplify(built, 2.0)
        self.assertEqual(digest_of(self.partition), self.before)
        self.assertEqual([arc.points.tobytes() for arc in built.arcs], arcs)
        for phase in self.partition.phases:
            for rings in phase.polygons:
                for ring in rings:
                    self.assertFalse(ring.flags.writeable)

    def test_closing_the_steps_halfway_leaves_nothing(self) -> None:
        built = topo.build_topology(self.partition, self.parts)
        steps = topo.simplify_steps(built, 2.0, budget_s=1e-6)
        next(steps)
        next(steps)
        steps.close()
        again = topo.simplify(built, 2.0)
        self.assertEqual(digest_of(self.partition), self.before)
        self.assertEqual(digest_of(again), digest_of(topo.simplify(topo.build_topology(self.partition, self.parts), 2.0)))
        topology_steps = topo.topology_steps(self.partition, self.parts, budget_s=1e-6)
        next(topology_steps)
        topology_steps.close()
        self.assertEqual(digest_of(self.partition), self.before)

    def test_one_unit_per_step_gives_the_same_result(self) -> None:
        built = topo.build_topology(self.partition, self.parts)
        slow = _result(topo.simplify_steps(built, 2.0, budget_s=1e-6)).partition
        quick = _result(topo.simplify_steps(built, 2.0)).partition
        self.assertEqual(digest_of(slow), digest_of(quick))

    def test_the_last_step_carries_the_result_and_the_steps_count_up(self) -> None:
        built = topo.build_topology(self.partition, self.parts)
        steps = list(topo.simplify_steps(built, 2.0, budget_s=1e-6))
        self.assertGreaterEqual(len(steps), 3)
        self.assertEqual([step.done for step in steps], sorted(step.done for step in steps))
        self.assertIsNone(steps[0].result)
        self.assertIsInstance(steps[-1].result, topo.Simplified)

    def test_a_partition_without_geometry_has_no_arcs(self) -> None:
        empty = model.Partition((model.Phase(model.PhaseSpec("A", 1)),), 1.0)
        built = topo.build_topology(empty)
        self.assertEqual((built.arcs, built.rings), ((), ()))


if __name__ == "__main__":
    unittest.main()
