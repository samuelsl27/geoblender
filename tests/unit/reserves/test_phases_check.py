# SPDX-License-Identifier: GPL-3.0-or-later
"""Comprobar y reparar una capa de fases dibujada (spec 022, T10; HU-022-1; RF-022-04 y RF-022-05; plan 022 §5.4 A6; CE-022-02).

**CE-022-02**: la capa sintética de ``tests.support.plan_data.drawn_layer()`` (cuatro fases A, B, C y D de un recinto de 200 × 200 m a coordenadas de UTM, float64) tiene un hueco de 7 m², un
solape de 2,5 m² y el campo de área de B desfasado (9.998,40 frente a 10.000 m²): :func:`check` da **exactamente** esos tres hallazgos (el hueco y el solape a ±0,01 m², con su lugar y sus fases; el
área vieja con el valor del campo, el de la geometría y la diferencia) y nada más; sin los defectos, nada. **La capa y su hash no cambian.** :func:`repair` da una partición sin ellos, con el informe de
lo que gana o pierde cada fase, que **conserva la geometría dibujada** (los vértices no tocados, con los mismos bits) y que pasa por ``build_topology`` de T08.

Los oráculos son independientes: el muestreo de puntos par-impar a mano (``test_phases_topology.covering_count``) para el área del hueco y del solape, el recuento de celdas, las áreas de la lazada
(``test_phases_vector``) y el ``overlay`` en bruto, que **da huecos falsos con los pinzamientos** (hallazgo de T08): aquí se prueba que no salen.

**Paso «hito» (T63; B-2, DIFF-022g; plan 022 §7.4):** ``FalseGapsTest`` (la batería de 100 particiones, ≈ 10 s) pasó a ``milestone_phases_check.py``, que ejecuta el paso «hito» de ``tools/check.py --completo``; lo demás se queda en el «verde».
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
from tests.unit.reserves import test_phases_topology as tt
from tests.unit.reserves import test_phases_vector as vt

check_mod = import_geoblender("reserves.phases_check")
model = import_geoblender("reserves.phases_model")
polygons = import_geoblender("reserves.polygons")
messages = import_geoblender("reserves.messages")
topo = import_geoblender("reserves.phases_topology")
i18n = import_geoblender("core.i18n")

SHIFT = np.array([500000.0, 4400000.0])
"""El origen absoluto de las coordenadas de prueba (UTM: float64)."""
TOL = 0.01
"""El umbral de informe (``res.phases.report_tol_m2``, D-6)."""


# --- Los ayudantes -------------------------------------------------------------------------------------------------------------------------


def drawn(defects: bool = True, *, shift: np.ndarray = SHIFT, orders: dict[str, int] | None = None) -> list[Any]:
    """La capa de ``plan_data`` como ``DrawnPhase`` a coordenadas absolutas (el orden de cada fase, 1 a 4 si no se dice)."""
    out = []
    for number, phase in enumerate(pdata.drawn_layer(defects=defects).phases, start=1):
        order = number if orders is None else orders[phase.name]
        out.append(check_mod.DrawnPhase(model.PhaseSpec(phase.name, order), ((phase.ring + shift,),), phase.area_field_m2))
    return out


def enclosure(box: tuple[float, float, float, float] = (0.0, 0.0, 200.0, 200.0), *, shift: np.ndarray = SHIFT) -> tuple[Any, ...]:
    return (polygons.Polygon(1, "recinto", (pdata.rect_ring(*box) + shift,)),)


def rect(x0: float, y0: float, x1: float, y1: float, *, shift: np.ndarray = SHIFT) -> np.ndarray:
    return pdata.rect_ring(x0, y0, x1, y1) + shift


def phase(name: str, order: int, rings_list: list[list[np.ndarray]], field: float | None = None, **flags: Any) -> Any:
    return check_mod.DrawnPhase(model.PhaseSpec(name, order, **flags), tuple(tuple(rings) for rings in rings_list), field)


def digest_layer(layer: list[Any]) -> str:
    """La huella de la capa: los nombres, los órdenes, los bytes de cada anillo y el campo de área."""
    h = hashlib.sha256()
    for item in layer:
        h.update(f"{item.name}|{item.spec.order}|{item.area_field_m2!r}".encode())
        for rings in item.polygons:
            for ring in rings:
                h.update(np.ascontiguousarray(ring).tobytes())
    return h.hexdigest()


def digest_partition(partition: Any) -> str:
    h = hashlib.sha256()
    for item in partition.phases:
        h.update(item.name.encode())
        for rings in item.polygons:
            for ring in rings:
                h.update(np.ascontiguousarray(ring).tobytes())
        h.update(np.float64([item.area_m2, item.perimeter_m]).tobytes())
    for gain in partition.gains:
        h.update(gain.phase.encode() + np.float64([gain.before_m2, gain.after_m2]).tobytes())
    return h.hexdigest()


def codes(found: Any) -> list[str]:
    return [item.code for item in found]


def vertices(item: Any) -> set[tuple[float, float]]:
    return {(float(x), float(y)) for rings in item.polygons for ring in rings for x, y in ring.tolist()}


def sampled_area(layer: list[Any], region: tuple[float, float, float, float], *, want: int, step: float = 0.05, comparison: str = "eq") -> float:
    """El área (m²) de los puntos de ``region`` (local) que están en ``want`` fases (0: huecos; 2: solapes), por muestreo par-impar a mano en una malla de ``step`` m: **el oráculo**
    independiente del hueco y del solape."""
    x0, y0, x1, y1 = region
    xs = np.arange(x0 + step / 2, x1, step)
    ys = np.arange(y0 + step / 2, y1, step)
    gx, gy = np.meshgrid(xs, ys)
    samples = np.column_stack([gx.ravel(), gy.ravel()]) + SHIFT
    partition = model.Partition(tuple(model.Phase(item.spec, tuple(tuple(r) for r in item.polygons)) for item in layer), None)
    count = tt.covering_count(partition, samples)
    hits = (count == want) if comparison == "eq" else (count >= want)
    return float(hits.sum()) * step * step


def drain(steps: Any) -> Any:
    last = None
    for last in steps:
        pass
    return last.result


def weld_all(polys: list[list[Any]]) -> list[list[Any]]:
    gen = check_mod.weld(polys)
    while True:
        try:
            next(gen)
        except StopIteration as stop:
            return stop.value


def assert_clean_partition(case: unittest.TestCase, partition: Any, enclosure_: Any, expected_area: float) -> None:
    """Σ áreas = el recinto a ≤ 10⁻⁹, ``build_topology`` sin errores (sin huecos ni solapes, las fronteras comunes emparejadas) y ``check`` sin hallazgos."""
    total = math.fsum(vt.phase_area(item) for item in partition.phases)
    case.assertAlmostEqual(total / expected_area, 1.0, delta=1e-9)
    case.assertAlmostEqual(partition.area_m2 / expected_area, 1.0, delta=1e-9)
    topo.build_topology(partition, enclosure_)  # ValueError si algo queda sin pareja
    again = check_mod.check([check_mod.DrawnPhase(item.spec, item.polygons) for item in partition.phases], enclosure_, tol_m2=1e-6)
    case.assertEqual(again, (), [item.text() for item in again])
    for item in partition.phases:
        case.assertAlmostEqual(item.area_m2, vt.phase_area(item), delta=1e-9 * max(1.0, abs(item.area_m2)))
        for rings in item.polygons:
            case.assertGreater(vt.ring_area(rings[0]), 0.0, "el exterior es antihorario")
            for hole in rings[1:]:
                case.assertLess(vt.ring_area(hole), 0.0, "un hueco es horario")
            for ring in rings:
                case.assertEqual(ring.dtype, np.float64)


# --- CE-022-02: comprobar ----------------------------------------------------------------------------------------------------------------


class Ce022Test(unittest.TestCase):
    """CE-022-02 (RF-022-04): los tres hallazgos de la capa sintética, a ±0,01 m², con su lugar y sus fases, y nada más."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.layer = drawn()
        cls.found = check_mod.check(cls.layer, enclosure(), area_field="area_m2", tol_m2=TOL)

    def test_exactly_the_hole_the_overlap_and_the_stale_area_come_out(self) -> None:
        self.assertEqual(codes(self.found), ["res.phase_overlap", "res.phase_gap", "res.phase_area_stale"])

    def test_the_hole_is_4_5_square_metres_between_A_and_B_where_the_notch_is(self) -> None:
        gap = next(item for item in self.found if item.code == "res.phase_gap")
        self.assertAlmostEqual(gap.area_m2, pdata.HOLE_M2, delta=TOL)
        self.assertAlmostEqual(gap.area_m2, 4.5, delta=TOL)
        x, y = gap.place
        self.assertTrue(98.5 <= x - SHIFT[0] <= 100.0 and 40.0 <= y - SHIFT[1] <= 43.0, gap.place)
        self.assertEqual({gap.phase, gap.other}, {"A", "B"})
        self.assertIn("«A»", str(gap.values["phases"]))
        self.assertIn("«B»", str(gap.values["phases"]))
        self.assertFalse(gap.blocking)

    def test_the_overlap_is_2_5_square_metres_between_C_and_D_where_the_tongue_is(self) -> None:
        over = next(item for item in self.found if item.code == "res.phase_overlap")
        self.assertAlmostEqual(over.area_m2, pdata.OVERLAP_M2, delta=TOL)
        x, y = over.place
        self.assertTrue(100.0 <= x - SHIFT[0] <= 102.5 and 150.0 <= y - SHIFT[1] <= 151.0, over.place)
        self.assertEqual((over.phase, over.other), ("C", "D"), "la primera es la de menor orden")

    def test_the_stale_area_gives_the_field_the_geometry_and_the_difference(self) -> None:
        stale = next(item for item in self.found if item.code == "res.phase_area_stale")
        self.assertEqual(stale.phase, pdata.STALE_PHASE)
        self.assertAlmostEqual(stale.area_m2, 10000.0, delta=1e-6)
        self.assertEqual(stale.values["field"], "area_m2")
        self.assertAlmostEqual(float(stale.values["difference"]), pdata.STALE_AREA_M2 - 10000.0, delta=1e-6)
        self.assertAlmostEqual(float(stale.values["difference"]), -1.6, delta=TOL)
        text = stale.text("es")
        self.assertIn(i18n.format_number(9998.4, 2), text)
        self.assertIn(i18n.format_number(10000.0, 2), text)

    def test_the_areas_agree_with_an_independent_sampling_of_points(self) -> None:
        """Contraste con otra manera: puntos en una malla de 5 cm, par-impar a mano en cada fase."""
        hole = sampled_area(self.layer, (96.0, 38.0, 102.0, 44.0), want=0)
        overlap = sampled_area(self.layer, (99.0, 149.0, 104.0, 152.0), want=2)
        self.assertAlmostEqual(hole, 4.5, delta=0.05)
        self.assertAlmostEqual(overlap, 2.5, delta=0.05)
        gap = next(item for item in self.found if item.code == "res.phase_gap")
        over = next(item for item in self.found if item.code == "res.phase_overlap")
        self.assertAlmostEqual(gap.area_m2, hole, delta=0.05)
        self.assertAlmostEqual(over.area_m2, overlap, delta=0.05)

    def test_the_texts_read_in_spanish_and_in_english(self) -> None:
        for item in self.found:
            for language in ("es", "en"):
                text = item.text(language)
                self.assertTrue(text)
                self.assertNotIn("{", text)
                self.assertNotIn("?", text, "un marcador sin valor se ve como «?»")
        gap = next(item for item in self.found if item.code == "res.phase_gap")
        self.assertIn("4,50 m²", gap.text("es"))
        self.assertTrue(gap.text("en").startswith("Gap of "))

    def test_the_layer_and_its_hash_do_not_change(self) -> None:
        raw = [pdata.drawn_layer().phases[k].ring + SHIFT for k in range(4)]
        before_raw = [ring.copy() for ring in raw]
        layer = [check_mod.DrawnPhase(model.PhaseSpec(name, k), ((ring,),)) for k, (name, ring) in enumerate(zip("ABCD", raw, strict=True), start=1)]
        digest = digest_layer(layer)
        check_mod.check(layer, enclosure(), area_field="area_m2", tol_m2=TOL)
        self.assertEqual(digest_layer(layer), digest)
        for ring, copy in zip(raw, before_raw, strict=True):
            np.testing.assert_array_equal(ring, copy)
        raw[0][0, 0] += 1.0  # lo que la persona haga después con su array no toca la capa
        self.assertEqual(digest_layer(layer), digest)
        for item in layer:
            for rings in item.polygons:
                for ring in rings:
                    self.assertFalse(ring.flags.writeable)

    def test_without_the_defects_nothing_comes_out(self) -> None:
        self.assertEqual(check_mod.check(drawn(False), enclosure(), area_field="area_m2", tol_m2=TOL), ())

    def test_the_same_in_local_coordinates(self) -> None:
        zero = np.zeros(2)
        local = check_mod.check(drawn(shift=zero), enclosure(shift=zero), area_field="area_m2", tol_m2=TOL)
        self.assertEqual(codes(local), codes(self.found))
        for a, b in zip(local, self.found, strict=True):
            self.assertAlmostEqual(a.area_m2 or 0.0, b.area_m2 or 0.0, delta=1e-6)

    def test_the_threshold_decides_what_is_given(self) -> None:
        """Se da lo que pasa del umbral (``> tol_m2``): con 5,0 m² ni el hueco, ni el solape, ni el área vieja; con 2,0, el área vieja (1,60) tampoco."""
        loud = check_mod.check(self.layer, enclosure(), area_field="area_m2", tol_m2=5.0)
        self.assertEqual(codes(loud), [])
        some = check_mod.check(self.layer, enclosure(), area_field="area_m2", tol_m2=2.0)
        self.assertEqual(codes(some), ["res.phase_overlap", "res.phase_gap"])
        self.assertEqual(codes(check_mod.check(self.layer, enclosure(), area_field="area_m2", tol_m2=1e-6)), codes(self.found))

    def test_without_the_area_field_there_is_no_stale_check(self) -> None:
        self.assertEqual(codes(check_mod.check(self.layer, enclosure(), tol_m2=TOL)), ["res.phase_overlap", "res.phase_gap"])

    def test_deterministic_bit_by_bit(self) -> None:
        again = check_mod.check(drawn(), enclosure(), area_field="area_m2", tol_m2=TOL)
        self.assertEqual([(i.code, i.phase, i.other, i.place, i.area_m2, i.width_m, dict(i.values)) for i in again],
                         [(i.code, i.phase, i.other, i.place, i.area_m2, i.width_m, dict(i.values)) for i in self.found])

    def test_the_order_of_the_phases_in_the_layer_does_not_matter(self) -> None:
        shuffled = [drawn()[k] for k in (3, 1, 0, 2)]
        got = check_mod.check(shuffled, enclosure(), area_field="area_m2", tol_m2=TOL)
        self.assertEqual([(i.code, i.phase, i.other, i.place, i.area_m2) for i in got], [(i.code, i.phase, i.other, i.place, i.area_m2) for i in self.found])


# --- Los demás hallazgos -----------------------------------------------------------------------------------------------------------------


class OtherFindingsTest(unittest.TestCase):
    """RF-022-04: polígonos no válidos, lo que sale del recinto y los nombres repetidos."""

    def two(self, second: np.ndarray) -> list[Any]:
        return [phase("A", 1, [[rect(0, 0, 100, 100)]]), phase("B", 2, [[second]])]

    def test_a_bow_tie_is_an_invalid_polygon_and_the_gaps_are_not_searched(self) -> None:
        bow = np.array([[100, 0], [200, 100], [200, 0], [100, 100]], float) + SHIFT
        found = check_mod.check(self.two(bow), enclosure((0, 0, 200, 100)), tol_m2=TOL)
        self.assertEqual(codes(found), ["res.phase_invalid"])
        self.assertEqual(found[0].phase, "B")
        self.assertEqual(found[0].values["value"], "self_intersecting")
        self.assertEqual(found[0].place, (float(bow[0, 0]), float(bow[0, 1])))
        self.assertIn("«B»", found[0].text())

    def test_a_polygon_without_area_is_invalid(self) -> None:
        flat = np.array([[100, 0], [150, 0], [200, 0]], float) + SHIFT
        found = check_mod.check(self.two(flat), enclosure((0, 0, 200, 100)), tol_m2=TOL)
        self.assertEqual([(i.code, i.values["value"]) for i in found], [("res.phase_invalid", "no_area")])

    def test_a_hole_outside_its_polygon_is_invalid(self) -> None:
        outer, hole = rect(100, 0, 200, 100), rect(300, 40, 320, 60)
        layer = [phase("A", 1, [[rect(0, 0, 100, 100)]]), phase("B", 2, [[outer, hole]])]
        found = check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL)
        self.assertEqual([(i.code, i.values["value"]) for i in found], [("res.phase_invalid", "hole_outside")])

    def test_two_polygons_of_the_same_phase_that_overlap_are_invalid(self) -> None:
        layer = [phase("A", 1, [[rect(0, 0, 100, 100)], [rect(50, 0, 150, 100)]]), phase("B", 2, [[rect(150, 0, 200, 100)]])]
        found = check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL)
        self.assertEqual([(i.code, i.phase, i.values["value"]) for i in found], [("res.phase_invalid", "A", "overlap")])

    def test_what_goes_out_of_the_enclosure_comes_out_with_its_area_and_place(self) -> None:
        layer = self.two(rect(100, 0, 230, 100))
        found = check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL)
        self.assertEqual(codes(found), ["res.phase_outside_enclosure"])
        self.assertEqual(found[0].phase, "B")
        self.assertAlmostEqual(found[0].area_m2, 30.0 * 100.0, delta=1e-6)
        self.assertTrue(200.0 <= found[0].place[0] - SHIFT[0] <= 230.0)
        self.assertIn("«B»", found[0].text())

    def test_a_whole_phase_outside_the_enclosure(self) -> None:
        layer = [phase("A", 1, [[rect(0, 0, 200, 100)]]), phase("Fuera", 2, [[rect(300, 0, 340, 50)]])]
        found = check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL)
        self.assertEqual([(i.code, i.phase) for i in found], [("res.phase_outside_enclosure", "Fuera")])
        self.assertAlmostEqual(found[0].area_m2, 40.0 * 50.0, delta=1e-6)

    def test_a_gap_with_the_enclosure_comes_out_with_the_neighbour(self) -> None:
        """Las fases no llegan al borde del recinto: la franja de 10 m entre ellas y el recinto es un hueco con su vecina."""
        layer = [phase("A", 1, [[rect(0, 0, 100, 90)]]), phase("B", 2, [[rect(100, 0, 200, 90)]])]
        found = check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL)
        self.assertEqual(codes(found), ["res.phase_gap"])
        self.assertAlmostEqual(found[0].area_m2, 200.0 * 10.0, delta=1e-6)
        self.assertEqual({found[0].phase, found[0].other}, {"A", "B"})

    def test_two_phases_with_the_same_name_are_refused_before_computing_anything(self) -> None:
        layer = [phase("A", 1, [[rect(0, 0, 100, 100)]]), phase("A", 2, [[rect(100, 0, 200, 100)]])]
        with self.assertRaises(messages.ResError) as raised:
            check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL)
        self.assertEqual(raised.exception.values["value"], "A")

    def test_wrong_inputs_are_a_programming_error(self) -> None:
        with self.assertRaises(ValueError):
            check_mod.check([], enclosure(), tol_m2=TOL)
        with self.assertRaises(ValueError):
            check_mod.check(drawn(), (), tol_m2=TOL)
        with self.assertRaises(ValueError):
            check_mod.check(drawn(), enclosure(), tol_m2=-1.0)
        with self.assertRaises(TypeError):
            check_mod.check([object()], enclosure(), tol_m2=TOL)  # type: ignore[list-item]
        with self.assertRaises(ValueError):
            check_mod.DrawnPhase(model.PhaseSpec("A", 1), ())
        with self.assertRaises(ValueError):
            check_mod.DrawnPhase(model.PhaseSpec("A", 1), (((0.0, 0.0), (1.0, 1.0)),))

    def test_a_closed_ring_and_any_sense_are_read_the_same(self) -> None:
        a = rect(0, 0, 100, 100)
        closed = np.vstack([a[::-1], a[::-1][:1]])
        got = check_mod.check([phase("A", 1, [[closed]]), phase("B", 2, [[rect(100, 0, 200, 100)]])], enclosure((0, 0, 200, 100)), tol_m2=TOL)
        self.assertEqual(got, ())


# --- Las astillas ------------------------------------------------------------------------------------------------------------------------


class SliverCheckTest(unittest.TestCase):
    """RF-022-04: la astilla por área (exacta) o por ancho (la máscara a paso ``g``), solo si las reglas lo traen."""

    def layer(self) -> list[Any]:
        """A: un bloque de 100 × 100 y un cuadrado de 4 m² dentro de un hueco de B; B: lo demás del recinto de 200 × 100 con un hueco de 2 × 2 m."""
        island = rect(150, 50, 152, 52)
        return [phase("A", 1, [[rect(0, 0, 100, 100)], [island]]), phase("B", 2, [[rect(100, 0, 200, 100), rect(150, 50, 152, 52)[::-1]]])]

    def test_a_polygon_smaller_than_the_minimum_area_is_a_sliver_with_its_exact_area(self) -> None:
        rules = model.PhaseRules(min_area_m2=10.0)
        found = check_mod.check(self.layer(), enclosure((0, 0, 200, 100)), tol_m2=TOL, rules=rules)
        self.assertEqual(codes(found), ["res.phase_sliver"])
        self.assertEqual(found[0].phase, "A")
        self.assertEqual(found[0].area_m2, 4.0)
        self.assertTrue(150.0 < found[0].place[0] - SHIFT[0] < 152.0 and 50.0 < found[0].place[1] - SHIFT[1] < 52.0)
        self.assertTrue(found[0].blocking)
        self.assertIn("«A»", found[0].text())
        self.assertGreater(found[0].width_m or 0.0, 0.0)

    def test_the_minimum_area_is_a_strict_limit(self) -> None:
        rules = model.PhaseRules(min_area_m2=4.0)
        self.assertEqual(check_mod.check(self.layer(), enclosure((0, 0, 200, 100)), tol_m2=TOL, rules=rules), ())

    def test_a_strip_narrower_than_the_minimum_width_is_a_sliver_with_its_width(self) -> None:
        layer = [phase("A", 1, [[rect(0, 0, 100, 100)]]), phase("S", 2, [[rect(100, 0, 103, 100)]]), phase("B", 3, [[rect(103, 0, 200, 100)]])]
        rules = model.PhaseRules(min_width_m=5.0, step_m=1.0)
        found = check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL, rules=rules)
        self.assertEqual([(i.code, i.phase) for i in found], [("res.phase_sliver", "S")])
        self.assertAlmostEqual(found[0].area_m2, 300.0, delta=1e-6)
        self.assertAlmostEqual(found[0].width_m, 3.0, delta=1.0)

    def test_a_strip_wider_than_the_minimum_width_is_not_a_sliver(self) -> None:
        layer = [phase("A", 1, [[rect(0, 0, 100, 100)]]), phase("S", 2, [[rect(100, 0, 108, 100)]]), phase("B", 3, [[rect(108, 0, 200, 100)]])]
        rules = model.PhaseRules(min_width_m=5.0, step_m=1.0)
        self.assertEqual(check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL, rules=rules), ())

    def test_without_rules_there_are_no_slivers(self) -> None:
        layer = [phase("A", 1, [[rect(0, 0, 100, 100)]]), phase("S", 2, [[rect(100, 0, 100.5, 100)]]), phase("B", 3, [[rect(100.5, 0, 200, 100)]])]
        self.assertEqual(check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL), ())
        self.assertEqual(check_mod.check(layer, enclosure((0, 0, 200, 100)), tol_m2=TOL, rules=model.PhaseRules()), ())

    def test_a_minimum_width_without_the_grid_step_is_refused_naming_the_rule(self) -> None:
        with self.assertRaises(messages.ResError) as raised:
            check_mod.check(self.layer(), enclosure((0, 0, 200, 100)), tol_m2=TOL, rules=model.PhaseRules(min_width_m=5.0))
        self.assertEqual(raised.exception.field, "step_m")
        self.assertEqual(raised.exception.values["value"], "res.phases.capa.step_m")

    def test_without_a_step_the_width_given_is_the_mean_one(self) -> None:
        found = check_mod.check(self.layer(), enclosure((0, 0, 200, 100)), tol_m2=TOL, rules=model.PhaseRules(min_area_m2=10.0))
        self.assertAlmostEqual(found[0].width_m, 1.0, delta=1e-9)  # 2·4 / 8 m


# --- Reparar -----------------------------------------------------------------------------------------------------------------------------


class RepairCe022Test(unittest.TestCase):
    """CE-022-02 (RF-022-05): la reparación de la capa sintética es una partición nueva sin el hueco ni el solape, con el informe de lo que gana o pierde cada fase."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.layer = drawn()
        cls.digest = digest_layer(cls.layer)
        cls.enclosure = enclosure()
        cls.fixed = check_mod.repair(cls.layer, cls.enclosure, model.PhaseRules())

    def test_the_input_layer_does_not_change(self) -> None:
        self.assertEqual(digest_layer(self.layer), self.digest)
        self.assertEqual(digest_layer(drawn()), self.digest)

    def test_it_is_a_new_partition_with_no_gap_no_overlap_and_the_sum_of_areas_of_the_enclosure(self) -> None:
        """RF-022-05: la reparación es una partición nueva sin huecos ni solapes y con Σ áreas = el recinto."""
        self.assertIsInstance(self.fixed, model.Partition)
        self.assertEqual([item.name for item in self.fixed.phases], ["A", "B", "C", "D"])
        assert_clean_partition(self, self.fixed, self.enclosure, 40000.0)
        self.assertIsNone(self.fixed.step_m)
        self.assertEqual(self.fixed.findings, ())

    def test_the_hole_goes_to_the_neighbour_with_more_common_boundary_and_the_overlap_to_the_lower_order(self) -> None:
        """El hueco es una muesca de A con tres de sus cuatro lados en A (5,5 m frente a 1,5 m de B): es de A; el solape, de C (orden 3 frente a 4)."""
        gains = {gain.phase: gain for gain in self.fixed.gains}
        self.assertAlmostEqual(gains["A"].gain_m2, 4.5, delta=1e-6)
        self.assertAlmostEqual(gains["D"].gain_m2, -2.5, delta=1e-6)
        self.assertAlmostEqual(gains["B"].gain_m2, 0.0, delta=1e-6)
        self.assertAlmostEqual(gains["C"].gain_m2, 0.0, delta=1e-6)
        self.assertAlmostEqual(gains["A"].gain_pct, 100.0 * 4.5 / 9995.5, delta=1e-6)
        self.assertAlmostEqual(gains["D"].gain_pct, -100.0 * 2.5 / 10000.0, delta=1e-6)
        self.assertAlmostEqual(gains["A"].before_m2, 9995.5, delta=1e-6)
        self.assertAlmostEqual(gains["A"].after_m2, 10000.0, delta=1e-6)
        self.assertAlmostEqual(gains["C"].before_m2, 10002.5, delta=1e-6)
        self.assertAlmostEqual(math.fsum(g.gain_m2 for g in self.fixed.gains), 40000.0 - (9995.5 + 10000.0 + 10002.5 + 10000.0), delta=1e-6)
        self.assertAlmostEqual(self.fixed.phases[0].area_m2, 10000.0, delta=1e-6)

    def test_the_drawn_geometry_is_kept_and_only_the_touched_vertices_change(self) -> None:
        """Los vértices no tocados, con los mismos bits (sin cuantizar); el único que se pierde es el de la muesca de A (que ya no lo es) y los nuevos, solo los del hueco y el solape."""
        original = {item.name: {(float(x), float(y)) for rings in item.polygons for ring in rings for x, y in ring.tolist()} for item in self.layer}
        for new in self.fixed.phases:
            lost = original[new.name] - vertices(new)
            added = vertices(new) - original[new.name]
            if new.name == "A":
                self.assertEqual(lost, {(SHIFT[0] + 98.5, SHIFT[1] + 40.0), (SHIFT[0] + 98.5, SHIFT[1] + 43.0)})
                self.assertEqual(added, set())
            elif new.name == "B":  # solo se le insertan los vértices de A que caen en su arista
                self.assertEqual(lost, set())
                self.assertEqual(added, {(SHIFT[0] + 100.0, SHIFT[1] + 40.0), (SHIFT[0] + 100.0, SHIFT[1] + 43.0)} - original["B"])
            elif new.name == "C":
                self.assertEqual((lost, added), (set(), set()))
            else:  # D: la lengüeta de C le quita un trozo
                self.assertEqual(lost, set())
                self.assertEqual(added, {(SHIFT[0] + 102.5, SHIFT[1] + 150.0), (SHIFT[0] + 102.5, SHIFT[1] + 151.0), (SHIFT[0] + 100.0, SHIFT[1] + 150.0),
                                         (SHIFT[0] + 100.0, SHIFT[1] + 151.0)})

    def test_a_check_of_the_repaired_layer_gives_nothing(self) -> None:
        fixed_layer = [check_mod.DrawnPhase(item.spec, item.polygons, item.area_m2) for item in self.fixed.phases]
        self.assertEqual(check_mod.check(fixed_layer, self.enclosure, area_field="area_m2", tol_m2=TOL), ())

    def test_the_numbers_of_the_vertices_can_be_given_afterwards(self) -> None:
        vector = import_geoblender("reserves.phases_vector")
        numbered = vector.number_vertices(self.fixed)
        by_point: dict[tuple[float, float], set[int]] = {}
        for item in numbered.phases:
            for row in item.vertices:
                by_point.setdefault((row.x, row.y), set()).add(row.number)
        self.assertTrue(all(len(numbers) == 1 for numbers in by_point.values()))

    def test_deterministic_bit_by_bit(self) -> None:
        again = check_mod.repair(drawn(), self.enclosure, model.PhaseRules())
        self.assertEqual(digest_partition(again), digest_partition(self.fixed))

    def test_the_areas_of_the_phases_are_those_of_their_geometry(self) -> None:
        for item in self.fixed.phases:
            self.assertAlmostEqual(item.area_m2, vt.phase_area(item), delta=1e-9)
            area, perimeter = import_geoblender("reserves.phases_vector").phase_metrics(item.polygons)
            self.assertEqual((item.area_m2, item.perimeter_m), (area, perimeter))


class RepairRulesTest(unittest.TestCase):
    """RF-022-05 con las reglas de RF-022-02: la prioridad en un solape, la vecina con más frontera en un hueco, los empates fijados y lo que sale del recinto."""

    def test_the_overlap_goes_to_the_phase_of_lower_order_whatever_its_position(self) -> None:
        """Con los órdenes cambiados (D antes que C), la lengüeta es de D y C pierde 2,5 m²."""
        layer = drawn(orders={"A": 1, "B": 2, "C": 4, "D": 3})
        fixed = check_mod.repair(layer, enclosure(), model.PhaseRules())
        gains = {gain.phase: gain for gain in fixed.gains}
        self.assertAlmostEqual(gains["C"].after_m2, 10000.0, delta=1e-6)
        self.assertAlmostEqual(gains["C"].gain_m2, -2.5, delta=1e-6)
        self.assertAlmostEqual(gains["D"].gain_m2, 0.0, delta=1e-6)
        assert_clean_partition(self, fixed, enclosure(), 40000.0)

    def test_a_tie_in_the_order_is_broken_by_name_and_the_result_does_not_depend_on_the_input_order(self) -> None:
        a = drawn(orders={"A": 1, "B": 2, "C": 3, "D": 3})
        first = check_mod.repair(a, enclosure(), model.PhaseRules())
        self.assertAlmostEqual({g.phase: g for g in first.gains}["D"].gain_m2, -2.5, delta=1e-6)  # C antes que D por nombre
        second = check_mod.repair([a[3], a[2], a[1], a[0]], enclosure(), model.PhaseRules())
        self.assertEqual(digest_partition(first), digest_partition(second))

    def test_more_common_boundary_beats_priority(self) -> None:
        """El hueco (la muesca) es de A aunque B tenga el menor orden: A rodea la muesca por tres lados."""
        layer = drawn(orders={"A": 2, "B": 1, "C": 3, "D": 4})
        fixed = check_mod.repair(layer, enclosure(), model.PhaseRules())
        gains = {gain.phase: gain for gain in fixed.gains}
        self.assertAlmostEqual(gains["A"].gain_m2, 4.5, delta=1e-6)
        self.assertAlmostEqual(gains["B"].gain_m2, 0.0, delta=1e-6)

    @staticmethod
    def strip_layer(b_order: int, c_order: int) -> list[Any]:
        """Un hueco de 20 × 10 m entre B (al este) y C (al oeste): cada una le da 10 m de frontera (empate); A ocupa el resto."""
        return [phase("A", 1, [[rect(0, 0, 200, 100)]]), phase("B", b_order, [[rect(100, 100, 190, 200)]]), phase("C", c_order, [[rect(0, 100, 90, 200)]]),
                phase("D", 9, [[rect(190, 100, 200, 200)]]), phase("E", 8, [[rect(90, 100, 100, 110)]]), phase("F", 7, [[rect(90, 130, 100, 200)]])]

    def test_a_tie_of_the_boundary_goes_to_the_lower_order(self) -> None:
        """El hueco es [90, 100] × [110, 130] (200 m²): al oeste, C (20 m); al este, B (20 m); al sur, E (10 m) y al norte, F (10 m). Con la misma frontera gana el menor orden, y con el orden
        cambiado, la otra."""
        enc = enclosure((0, 0, 200, 200))
        found = check_mod.check(self.strip_layer(2, 3), enc, tol_m2=TOL)
        self.assertEqual(codes(found), ["res.phase_gap"])
        self.assertEqual([found[0].phase, found[0].other], ["B", "C"], "las vecinas, por frontera y, a igual frontera, por orden")
        for b_order, c_order, winner, loser in ((2, 3, "B", "C"), (3, 2, "C", "B")):
            with self.subTest(winner=winner):
                fixed = check_mod.repair(self.strip_layer(b_order, c_order), enc, model.PhaseRules())
                gains = {gain.phase: gain for gain in fixed.gains}
                self.assertAlmostEqual(gains[winner].gain_m2, 200.0, delta=1e-6)
                self.assertAlmostEqual(gains[loser].gain_m2, 0.0, delta=1e-6)
                assert_clean_partition(self, fixed, enc, 40000.0)
        same = check_mod.repair(self.strip_layer(2, 2), enc, model.PhaseRules())
        self.assertAlmostEqual({gain.phase: gain for gain in same.gains}["B"].gain_m2, 200.0, delta=1e-6)  # igual orden: por nombre

    def test_what_goes_out_of_the_enclosure_is_cut_and_the_sum_is_the_enclosure(self) -> None:
        layer = [phase("A", 1, [[rect(0, 0, 100, 100)]]), phase("B", 2, [[rect(100, 0, 230, 100)]])]
        fixed = check_mod.repair(layer, enclosure((0, 0, 200, 100)), model.PhaseRules())
        assert_clean_partition(self, fixed, enclosure((0, 0, 200, 100)), 20000.0)
        gains = {gain.phase: gain for gain in fixed.gains}
        self.assertAlmostEqual(gains["B"].gain_m2, -3000.0, delta=1e-6)
        self.assertAlmostEqual(gains["B"].gain_pct, -100.0 * 3000.0 / 13000.0, delta=1e-6)
        self.assertEqual(vertices(fixed.phases[1]), {(SHIFT[0] + x, SHIFT[1] + y) for x, y in ((100, 0), (200, 0), (200, 100), (100, 100))})

    def test_a_phase_inside_another_of_lower_order_vanishes_and_it_is_refused(self) -> None:
        layer = [phase("A", 1, [[rect(0, 0, 200, 100)]]), phase("B", 2, [[rect(50, 20, 80, 60)]])]
        with self.assertRaises(ValueError) as raised:
            check_mod.repair(layer, enclosure((0, 0, 200, 100)), model.PhaseRules())
        self.assertIn("«B»", str(raised.exception))

    def test_a_gap_without_a_neighbour_goes_to_the_rest_phase_or_is_refused(self) -> None:
        """Un recinto de dos polígonos separados: el segundo no tiene ninguna fase vecina."""
        two = (polygons.Polygon(1, "a", (rect(0, 0, 100, 100),)), polygons.Polygon(2, "b", (rect(300, 0, 340, 50),)))
        refused = [phase("A", 1, [[rect(0, 0, 50, 100)]]), phase("B", 2, [[rect(50, 0, 100, 100)]])]
        with self.assertRaises(messages.ResError) as raised:
            check_mod.repair(refused, two, model.PhaseRules())
        self.assertEqual(raised.exception.msgid, messages.MESSAGES["res.phase_unassigned"].msgid)
        self.assertEqual(raised.exception.values["value"], format_2(2000.0))
        rest = [phase("A", 1, [[rect(0, 0, 50, 100)]]), phase("R", 2, [[rect(50, 0, 100, 100)]], rest=True)]
        fixed = check_mod.repair(rest, two, model.PhaseRules())
        gains = {gain.phase: gain for gain in fixed.gains}
        self.assertAlmostEqual(gains["R"].gain_m2, 2000.0, delta=1e-6)
        self.assertEqual(len(fixed.phases[1].polygons), 2)
        topo.build_topology(fixed, two)

    def test_a_polygon_that_is_not_valid_is_refused_naming_the_phase(self) -> None:
        bow = np.array([[100, 0], [200, 100], [200, 0], [100, 100]], float) + SHIFT
        with self.assertRaises(ValueError) as raised:
            check_mod.repair([phase("A", 1, [[rect(0, 0, 100, 100)]]), phase("B", 2, [[bow]])], enclosure((0, 0, 200, 100)), model.PhaseRules())
        self.assertIn("«B»", str(raised.exception))

    def test_the_rules_without_values_repair_gaps_and_overlaps_anyway(self) -> None:
        """Ninguna regla de las seis es obligatoria para reparar huecos y solapes; ``res.phase_param_missing`` solo si hay ``min_width_m`` sin ``step_m``."""
        with self.assertRaises(messages.ResError) as raised:
            check_mod.repair(drawn(), enclosure(), model.PhaseRules(min_width_m=5.0), code="cantera")
        self.assertEqual(raised.exception.values["value"], "res.phases.cantera.step_m")
        self.assertEqual(raised.exception.field, "step_m")
        check_mod.repair(drawn(), enclosure(), model.PhaseRules(min_area_m2=1.0))

    def test_coordinates_not_on_any_grid_are_not_quantised(self) -> None:
        """Una capa con vértices cualquiera (0,123456789…): los que no se tocan salen con los mismos bits."""
        a = np.array([[0.123456789, 0.987654321], [99.987654321, 0.5], [100.0, 100.123456789], [0.0, 100.0]]) + SHIFT
        b = np.array([[99.987654321, 0.5], [200.0, 0.0], [200.0, 100.0], [100.0, 100.123456789]]) + SHIFT
        enc = (polygons.Polygon(1, "recinto", (np.array([[0.123456789, 0.987654321], [99.987654321, 0.5], [200.0, 0.0], [200.0, 100.0], [100.0, 100.123456789], [0.0, 100.0]]) + SHIFT,)),)
        layer = [phase("A", 1, [[a]]), phase("B", 2, [[b]])]
        fixed = check_mod.repair(layer, enc, model.PhaseRules())
        for old, new in zip(layer, fixed.phases, strict=True):
            self.assertTrue(vertices(old) <= vertices(new), f"«{old.name}» pierde vértices")
            self.assertEqual(vertices(old), vertices(new))

    def test_a_vertex_of_a_neighbour_on_an_edge_is_inserted_and_close_vertices_become_one(self) -> None:
        a = rect(0, 0, 100, 100)
        b = np.array([[100.0, 0.0], [200.0, 0.0], [200.0, 100.0], [100.0, 100.0], [100.0, 50.0]]) + SHIFT  # (100, 50) cae en la arista de A
        c = np.array([[100.0004, 100.0003], [200.0, 100.0], [200.0, 200.0], [0.0, 200.0], [0.0, 100.0]]) + SHIFT  # a 0,5 mm de (100, 100)
        got = weld_all([[(a,)], [(b,)], [(c,)]])
        self.assertIn((SHIFT[0] + 100.0, SHIFT[1] + 50.0), {(float(x), float(y)) for x, y in got[0][0][0].tolist()})
        self.assertIn((SHIFT[0] + 100.0, SHIFT[1] + 100.0), {(float(x), float(y)) for x, y in got[2][0][0].tolist()})
        self.assertNotIn((SHIFT[0] + 100.0004, SHIFT[1] + 100.0003), {(float(x), float(y)) for x, y in got[2][0][0].tolist()})
        np.testing.assert_array_equal(a, np.asarray(rect(0, 0, 100, 100)))  # la entrada no cambia

    def test_the_input_of_the_weld_does_not_change(self) -> None:
        a, b = rect(0, 0, 100, 100), np.array([[100.0, 0.0], [200.0, 0.0], [200.0, 100.0], [100.0, 100.0], [100.0, 50.0]]) + SHIFT
        before = (a.copy(), b.copy())
        weld_all([[(a,)], [(b,)]])
        np.testing.assert_array_equal(a, before[0])
        np.testing.assert_array_equal(b, before[1])


def format_2(value: float) -> str:
    return i18n.format_number(value, 2)


class RepairSliversTest(unittest.TestCase):
    """RF-022-05: los restos y astillas con ``min_area_m2`` y ``min_width_m`` (vectores)."""

    def test_a_small_island_goes_to_the_neighbour_that_surrounds_it(self) -> None:
        island = rect(150, 50, 152, 52)
        layer = [phase("A", 1, [[rect(0, 0, 100, 100)], [island]]), phase("B", 2, [[rect(100, 0, 200, 100), rect(150, 50, 152, 52)[::-1]]])]
        enc = enclosure((0, 0, 200, 100))
        plain = check_mod.repair(layer, enc, model.PhaseRules())
        self.assertEqual(len(plain.phases[0].polygons), 2, "sin reglas de área la isla se queda")
        fixed = check_mod.repair(layer, enc, model.PhaseRules(min_area_m2=10.0))
        gains = {gain.phase: gain for gain in fixed.gains}
        self.assertAlmostEqual(gains["A"].gain_m2, -4.0, delta=1e-6)
        self.assertAlmostEqual(gains["B"].gain_m2, 4.0, delta=1e-6)
        self.assertEqual(len(fixed.phases[0].polygons), 1)
        self.assertEqual(len(fixed.phases[1].polygons), 1)
        self.assertEqual(len(fixed.phases[1].polygons[0]), 1, "B ya no tiene el hueco")
        assert_clean_partition(self, fixed, enc, 20000.0)

    def test_a_thin_strip_part_goes_to_the_neighbour_with_more_boundary(self) -> None:
        """A tiene dos partes: el bloque y una tira de 3 m. La tira linda con C al oeste (100 m) y con B al este y al sur (103 m): gana B (más frontera) aunque C tenga el menor orden."""
        a_main, a_strip = rect(0, 0, 100, 100), rect(100, 100, 103, 200)
        b = np.array([[100, 0], [200, 0], [200, 200], [103, 200], [103, 100], [100, 100]], float) + SHIFT
        c = rect(0, 100, 100, 200)
        layer = [phase("A", 1, [[a_main], [a_strip]]), phase("B", 3, [[b]]), phase("C", 2, [[c]])]
        enc = enclosure((0, 0, 200, 200))
        rules = model.PhaseRules(min_width_m=5.0, step_m=1.0)
        self.assertEqual([item.code for item in check_mod.check(layer, enc, tol_m2=TOL, rules=rules)], ["res.phase_sliver"])
        fixed = check_mod.repair(layer, enc, rules)
        gains = {gain.phase: gain for gain in fixed.gains}
        self.assertAlmostEqual(gains["A"].gain_m2, -300.0, delta=1e-6)
        self.assertAlmostEqual(gains["B"].gain_m2, 300.0, delta=1e-6)
        self.assertAlmostEqual(gains["C"].gain_m2, 0.0, delta=1e-6)
        assert_clean_partition(self, fixed, enc, 40000.0)

    def test_a_phase_that_is_only_a_sliver_is_not_lost_it_is_refused(self) -> None:
        """La astilla de una fase que no tiene otra parte no se reparte en silencio; no se crea la partición."""
        layer = [phase("A", 1, [[rect(0, 0, 100, 100)]]), phase("S", 2, [[rect(100, 0, 103, 100)]]), phase("B", 3, [[rect(103, 0, 200, 100)]])]
        with self.assertRaises(messages.ResError) as raised:
            check_mod.repair(layer, enclosure((0, 0, 200, 100)), model.PhaseRules(min_width_m=5.0, step_m=1.0))
        self.assertEqual(raised.exception.msgid, messages.MESSAGES["res.phase_sliver"].msgid)
        self.assertEqual(raised.exception.values["phase"], "S")
        self.assertEqual(raised.exception.values["value"], format_2(300.0))


# --- Pasos, cancelar y rendimiento -------------------------------------------------------------------------------------------------------


class StepsTest(unittest.TestCase):
    """§5.3.2: por pasos, el último lleva el resultado; cerrar a mitad no deja nada; una unidad por paso da lo mismo."""

    def test_the_last_step_carries_the_findings_and_the_steps_count_up(self) -> None:
        steps = list(check_mod.check_steps(drawn(), enclosure(), area_field="a", tol_m2=TOL, budget_s=1e-6))
        self.assertGreaterEqual(len(steps), 4)
        self.assertEqual([step.done for step in steps], sorted(step.done for step in steps))
        self.assertTrue(all(step.result is None for step in steps[:-1]))
        self.assertIsInstance(steps[-1].result, tuple)
        self.assertEqual(len(steps[-1].result), 3)
        repair = list(check_mod.repair_steps(drawn(), enclosure(), model.PhaseRules(), budget_s=1e-6))
        self.assertGreaterEqual(len(repair), 4)
        self.assertIsInstance(repair[-1].result, model.Partition)
        self.assertTrue(all(step.result is None for step in repair[:-1]))

    def test_closing_the_steps_halfway_leaves_nothing(self) -> None:
        layer = drawn()
        before = digest_layer(layer)
        for steps in (check_mod.check_steps(layer, enclosure(), area_field="a", tol_m2=TOL, budget_s=1e-6),
                      check_mod.repair_steps(layer, enclosure(), model.PhaseRules(), budget_s=1e-6)):
            next(steps)
            next(steps)
            steps.close()
        self.assertEqual(digest_layer(layer), before)
        self.assertEqual(digest_partition(check_mod.repair(layer, enclosure(), model.PhaseRules())), digest_partition(check_mod.repair(drawn(), enclosure(), model.PhaseRules())))

    def test_one_unit_per_step_gives_the_same_result(self) -> None:
        slow = drain(check_mod.repair_steps(drawn(), enclosure(), model.PhaseRules(), budget_s=1e-6))
        quick = drain(check_mod.repair_steps(drawn(), enclosure(), model.PhaseRules()))
        self.assertEqual(digest_partition(slow), digest_partition(quick))
        a = drain(check_mod.check_steps(drawn(), enclosure(), area_field="a", tol_m2=TOL, budget_s=1e-6))
        b = drain(check_mod.check_steps(drawn(), enclosure(), area_field="a", tol_m2=TOL))
        self.assertEqual([(i.code, i.area_m2, i.place) for i in a], [(i.code, i.area_m2, i.place) for i in b])

    def test_a_call_with_wrong_input_refuses_before_the_first_step(self) -> None:
        with self.assertRaises(ValueError):
            check_mod.check_steps([], enclosure(), tol_m2=TOL)
        with self.assertRaises(TypeError):
            check_mod.repair_steps(drawn(), enclosure(), None)  # type: ignore[arg-type]

    def test_twenty_phases_over_forty_hectares_are_fast_and_in_short_steps(self) -> None:
        """Las 20 casillas de 160 × 125 m del recinto de 40 ha, con un hueco, un solape y un sobrante cada tres: comprobar y reparar en unos segundos."""
        layer = []
        for row in range(4):
            for col in range(5):
                x0, y0 = col * 160.0, row * 125.0
                number = row * 5 + col + 1
                x1 = x0 + 160.0 + (1.0 if number % 3 == 0 and col < 4 else 0.0)  # solapa con la de su derecha
                y1 = y0 + 125.0 - (0.5 if number % 3 == 1 and row < 3 else 0.0)  # deja un hueco con la de arriba
                layer.append(phase(f"F{number:02d}", number, [[rect(x0, y0, x1, y1)]]))
        enc = enclosure((0, 0, 800, 500))
        t0 = time.perf_counter()
        found = check_mod.check(layer, enc, tol_m2=TOL)
        t1 = time.perf_counter()
        fixed = check_mod.repair(layer, enc, model.PhaseRules())
        t2 = time.perf_counter()
        print(f"\n[T10] 20 fases sobre 40 ha: comprobar {t1 - t0:.2f} s ({len(found)} hallazgos), reparar {t2 - t1:.2f} s")
        self.assertGreater(len(found), 5)
        self.assertLess(t1 - t0, 10.0)
        self.assertLess(t2 - t1, 20.0)
        assert_clean_partition(self, fixed, enc, 400000.0)
        longest = 0.0
        steps = check_mod.repair_steps(layer, enc, model.PhaseRules())
        t = time.perf_counter()
        for _ in steps:
            now = time.perf_counter()
            longest = max(longest, now - t)
            t = now
        print(f"[T10] el paso más largo de reparar: {longest * 1000:.0f} ms")
        self.assertLess(longest, 1.0)


if __name__ == "__main__":
    unittest.main()
