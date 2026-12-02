# SPDX-License-Identifier: GPL-3.0-or-later
"""Los vértices numerados, el área y el perímetro de la geometría, la tabla y el CSV (spec 022, T09; HU-022-1; RF-022-07; plan 022 §5.4 A5; D-10).

Por fase, sus vértices en **sentido horario desde el más al norte** (a igual Y, el de menor X); el número es **global y único** (el primero que aparece recorriendo las fases por su orden)
y el mismo en todas las fases que comparten el vértice; X e Y, absolutas float64 (el CSV, a los decimales de D-10 sin tocar el dato guardado); y el área y el perímetro de cada fase salen de
su geometría **al escribir**, nunca de un atributo. Los oráculos son independientes del código: las listas de números y de vértices a mano, la lazada de ``test_phases_vector`` para las
áreas y la suma de ``math.dist`` para los perímetros.

Casos: horario desde el más al norte (también con el vértice de menor X en un empate, con el anillo guardado empezando por otro vértice o al revés y cerrado); el mismo número para el
vértice común a dos y a tres fases (también tras simplificar con la topología de T08); la numeración determinista y dependiente solo del orden de las fases; huecos y varias partes
(el exterior primero, luego los huecos y las partes por área descendente); X e Y absolutas con 4,4 Mm de norte sin pasar por float32; el área y el perímetro de un caso con hueco y de otro con
varias partes, y que un área vieja en la entrada no cambia nada; el CSV de Excel en español (BOM, «;», coma decimal, CRLF) redondeado sin alterar los datos; y la escritura con la guarda
de los destinos de la 011.
"""

from __future__ import annotations

import csv
import io
import math
import unittest
from typing import Any

import numpy as np

from tests.support import res_fixtures as fx
from tests.support.package import import_geoblender
from tests.unit.reserves import test_phases_topology as tt
from tests.unit.reserves import test_phases_vector as vt

model = import_geoblender("reserves.phases_model")
vector = import_geoblender("reserves.phases_vector")
layer = import_geoblender("reserves.phases_layer")
topo = import_geoblender("reserves.phases_topology")
paths = import_geoblender("core.paths")
gis_messages = import_geoblender("gis.messages")
res_messages = import_geoblender("reserves.messages")

BASE = vt.SHIFT.astype(np.float64)
"""El origen de los casos a mano: 500000, 4400000."""
NO_READ_ONLY = paths.ReadOnlyDirs.from_sources(None, [])
BOM = b"\xef\xbb\xbf"


# --- Los ayudantes -------------------------------------------------------------------------------------------------------------------------


def absolute(points: list[tuple[float, float]], shift: np.ndarray = BASE) -> np.ndarray:
    return np.array(points, dtype=np.float64) + shift


def phase_of(name: str, order: int, polygons: list[list[list[tuple[float, float]]]], *, shift: np.ndarray = BASE, area: float | None = None,
             perimeter: float | None = None) -> Any:
    """Una fase a mano (``polygons`` en locales: el exterior antihorario y los huecos horarios), con el área y el perímetro que se le den (a propósito, falsos)."""
    geometry = tuple(tuple(absolute(ring, shift) for ring in rings) for rings in polygons)
    return model.Phase(model.PhaseSpec(name, order), geometry, area, perimeter)


def partition_of(*phases: Any) -> Any:
    return model.Partition(tuple(phases), 1.0)


def numbered(partition: Any) -> dict[str, list[tuple[int, float, float]]]:
    """De cada fase, sus vértices (número, x, y) en locales redondeados a 1 µm, en el orden de la numeración."""
    out: dict[str, list[tuple[int, float, float]]] = {}
    for record in layer.vertex_records(partition):
        out.setdefault(record.phase, []).append((record.number, round(record.x - BASE[0], 6), round(record.y - BASE[1], 6)))
    return out


def three_phases() -> Any:
    """A (0–10 × 0–10), B (10–20 × 0–10) y C (0–20 × 10–20, con el vértice (10, 10) de las otras dos): (10, 10) lo tocan las tres."""
    return partition_of(
        phase_of("A", 1, [[[(0, 0), (10, 0), (10, 10), (0, 10)]]]),
        phase_of("B", 2, [[[(10, 0), (20, 0), (20, 10), (10, 10)]]]),
        phase_of("C", 3, [[[(0, 10), (10, 10), (20, 10), (20, 20), (0, 20)]]]),
    )


def island_case() -> Any:
    """A: dos partes (la pequeña, guardada la primera): un cuadrado de 30 con un hueco de 10 y otro de 5; B, la isla que llena el hueco."""
    return partition_of(
        phase_of("A", 1, [[[(40, 0), (45, 0), (45, 5), (40, 5)]],
                          [[(0, 0), (30, 0), (30, 30), (0, 30)], [(10, 10), (10, 20), (20, 20), (20, 10)]]], area=999.0, perimeter=1.0),
        phase_of("B", 2, [[[(10, 10), (20, 10), (20, 20), (10, 20)]]]),
    )


def read_csv(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), delimiter=";"))


# --- Sentido y vértice de partida -----------------------------------------------------------------------------------------------------------


class ClockwiseFromNorthTest(unittest.TestCase):
    """RF-022-07, D-10: horario desde el vértice más al norte; a igual Y, el de menor X."""

    def test_square_starts_at_its_north_west_corner_and_goes_clockwise(self) -> None:
        """Un cuadrado guardado antihorario desde el sur: dos vértices empatan al norte y empieza el de menor X (0, 10)."""
        got = numbered(partition_of(phase_of("A", 1, [[[(0, 0), (10, 0), (10, 10), (0, 10)]]])))
        self.assertEqual(got["A"], [(1, 0.0, 10.0), (2, 10.0, 10.0), (3, 10.0, 0.0), (4, 0.0, 0.0)])

    def test_the_numbered_rings_are_clockwise(self) -> None:
        """El área con signo de cada anillo numerado es negativa (horario), el exterior y los huecos."""
        for ring in vector.numbered_rings(island_case()):
            self.assertLess(vt.ring_area(ring.points), 0.0, f"{ring.phase} parte {ring.part} anillo {ring.ring}")

    def test_unique_northmost_vertex_and_a_tie_with_the_smaller_x_not_first(self) -> None:
        """Un pentágono con un solo vértice al norte; y un trapecio con dos al norte guardado de modo que el de mayor X va antes en el anillo."""
        pentagon = [(5, 0), (10, 4), (8, 10), (2, 10.5), (0, 4)]
        got = numbered(partition_of(phase_of("P", 1, [[pentagon]])))["P"]
        self.assertEqual([(x, y) for _, x, y in got], [(2.0, 10.5), (8.0, 10.0), (10.0, 4.0), (5.0, 0.0), (0.0, 4.0)])
        trapezium = [(0, 0), (12, 0), (9, 6), (3, 6)]
        stored = [trapezium[2], trapezium[3], trapezium[0], trapezium[1]]  # empieza en (9, 6)
        got = numbered(partition_of(phase_of("T", 1, [[stored]])))["T"]
        self.assertEqual([(x, y) for _, x, y in got], [(3.0, 6.0), (9.0, 6.0), (12.0, 0.0), (0.0, 0.0)])

    def test_how_the_ring_is_stored_does_not_matter(self) -> None:
        """El mismo anillo girado, invertido o cerrado (primer vértice repetido) da la misma numeración."""
        ring = [(0, 0), (8, 0), (10, 5), (6, 9), (1, 7)]
        expected = numbered(partition_of(phase_of("A", 1, [[ring]])))["A"]
        for shift in range(len(ring)):
            for variant in (ring[shift:] + ring[:shift], (ring[shift:] + ring[:shift])[::-1]):
                with self.subTest(shift=shift, reversed=variant != ring[shift:] + ring[:shift]):
                    phase = model.Phase(model.PhaseSpec("A", 1), ((absolute(variant),),))
                    self.assertEqual(numbered(partition_of(phase))["A"], expected)
        closed = model.Phase(model.PhaseSpec("A", 1), ((absolute(ring + [ring[0]]),),))
        self.assertEqual(numbered(partition_of(closed))["A"], expected)

    def test_phase_vertices_and_partition_are_filled(self) -> None:
        """``number_vertices`` da una partición nueva con ``Phase.vertices`` rellenas (número, fase, posición 0, 1, 2… y X e Y) y la de entrada no cambia."""
        before = three_phases()
        after = vector.number_vertices(before)
        self.assertIsNot(after, before)
        self.assertTrue(all(phase.vertices == () for phase in before.phases))
        self.assertEqual([phase.name for phase in after.phases], ["A", "B", "C"])
        self.assertEqual(after.step_m, before.step_m)
        for phase in after.phases:
            self.assertEqual([row.index for row in phase.vertices], list(range(len(phase.vertices))))
            self.assertTrue(all(isinstance(row, model.VertexRow) and row.phase == phase.name for row in phase.vertices))
        by_phase = {phase.name: [(row.number, round(row.x - BASE[0], 6), round(row.y - BASE[1], 6)) for row in phase.vertices] for phase in after.phases}
        self.assertEqual(by_phase, numbered(before))
        for old, new in zip(before.phases, after.phases, strict=True):
            for old_rings, new_rings in zip(old.polygons, new.polygons, strict=True):
                for a, b in zip(old_rings, new_rings, strict=True):
                    np.testing.assert_array_equal(a, b)


# --- El número global -------------------------------------------------------------------------------------------------------------------------


class SharedNumbersTest(unittest.TestCase):
    """RF-022-07: el número es global, el primero que aparece por el orden de las fases, y el mismo en las que comparten el vértice."""

    def test_vertex_common_to_two_and_three_phases_has_one_number(self) -> None:
        """RF-022-07: el vértice común a dos y a tres fases tiene un solo número (el mismo en la fila de cada fase que lo toca)."""
        got = numbered(three_phases())
        self.assertEqual(got["A"], [(1, 0.0, 10.0), (2, 10.0, 10.0), (3, 10.0, 0.0), (4, 0.0, 0.0)])
        self.assertEqual(got["B"], [(2, 10.0, 10.0), (5, 20.0, 10.0), (6, 20.0, 0.0), (3, 10.0, 0.0)])
        self.assertEqual(got["C"], [(7, 0.0, 20.0), (8, 20.0, 20.0), (5, 20.0, 10.0), (2, 10.0, 10.0), (1, 0.0, 10.0)])
        three = [number for phase in got.values() for number, x, y in phase if (x, y) == (10.0, 10.0)]
        self.assertEqual(three, [2, 2, 2])

    def test_numbers_are_consecutive_and_unique_per_point(self) -> None:
        got = numbered(three_phases())
        by_point: dict[tuple[float, float], set[int]] = {}
        for phase in got.values():
            for number, x, y in phase:
                by_point.setdefault((x, y), set()).add(number)
        self.assertTrue(all(len(numbers) == 1 for numbers in by_point.values()))
        self.assertEqual(sorted(next(iter(numbers)) for numbers in by_point.values()), list(range(1, len(by_point) + 1)))

    def test_depends_only_on_the_order_of_the_phases(self) -> None:
        """Dar las fases en otro orden en la tupla no cambia nada; cambiar su ``order`` sí (la B primero); a igual ``order``, por nombre."""
        base = three_phases()
        expected = numbered(base)
        shuffled = model.Partition((base.phases[2], base.phases[0], base.phases[1]), 1.0)
        got = numbered(shuffled)
        self.assertEqual(got, expected)
        self.assertEqual([phase.name for phase in shuffled.phases], ["C", "A", "B"])
        self.assertEqual([phase.name for phase in vector.number_vertices(shuffled).phases], ["C", "A", "B"])
        a, b, c = base.phases
        reordered = partition_of(model.Phase(model.PhaseSpec("A", 3), a.polygons), model.Phase(model.PhaseSpec("B", 1), b.polygons),
                                 model.Phase(model.PhaseSpec("C", 2), c.polygons))
        first = numbered(reordered)
        self.assertEqual([number for number, *_ in first["B"]], [1, 2, 3, 4])
        self.assertNotEqual(first, expected)
        tie = partition_of(model.Phase(model.PhaseSpec("B", 1), b.polygons), model.Phase(model.PhaseSpec("A", 1), a.polygons))
        self.assertEqual([number for number, *_ in numbered(tie)["A"]], [1, 2, 3, 4])

    def test_deterministic_bit_by_bit(self) -> None:
        one, two = vector.number_vertices(island_case()), vector.number_vertices(island_case())
        for p, q in zip(one.phases, two.phases, strict=True):
            self.assertEqual(p.vertices, q.vertices)
            self.assertEqual(p.area_m2, q.area_m2)

    def test_a_vertex_a_millimetre_away_is_the_same_vertex(self) -> None:
        """La clave es la de 1 mm de ``gis.polygons`` (la de la topología de T08): dos puntos a 0,2 mm son uno solo; a 5 mm, dos."""
        a = phase_of("A", 1, [[[(0, 0), (10, 0), (10, 10), (0, 10)]]])
        b = phase_of("B", 2, [[[(10.0002, 0.0001), (20, 0), (20, 10), (10.0002, 10.0001)]]])
        got = numbered(partition_of(a, b))
        self.assertEqual({number for number, x, y in got["A"] if (x, y) == (10.0, 0.0)}, {number for number, x, y in got["B"] if round(x) == 10 and round(y) == 0})
        c = phase_of("C", 3, [[[(10.005, 0), (20, 0), (20, 10), (10.005, 10)]]])
        far = numbered(partition_of(a, c))
        self.assertNotEqual({n for n, x, y in far["A"] if (x, y) == (10.0, 0.0)}, {n for n, x, y in far["C"] if round(x) == 10 and round(y) == 0})


class AfterSimplifyingTest(unittest.TestCase):
    """T08: sobre una partición simplificada los vértices comunes siguen siendo uno (el mismo número en cada fase que lo toca)."""

    def check(self, partition: Any) -> int:
        numbered_partition = vector.number_vertices(partition)
        by_point: dict[tuple[float, float], set[int]] = {}
        phases_of: dict[tuple[float, float], set[str]] = {}
        for phase in numbered_partition.phases:
            for row in phase.vertices:
                by_point.setdefault((row.x, row.y), set()).add(row.number)
                phases_of.setdefault((row.x, row.y), set()).add(phase.name)
        self.assertTrue(all(len(numbers) == 1 for numbers in by_point.values()))
        self.assertEqual(sorted(next(iter(n)) for n in by_point.values()), list(range(1, len(by_point) + 1)))
        # Y los puntos comunes a varias fases de la geometría están en las filas de todas ellas.
        for point, names in vt.vertices_of(partition).items():
            self.assertEqual(phases_of[point], names)
        return sum(1 for names in phases_of.values() if len(names) > 1)

    def test_staircase_simplified_to_two_metres(self) -> None:
        before, parts = tt.labels_partition(tt.self_staircase())
        after = topo.simplify(topo.build_topology(before, parts), 2.0)
        self.assertGreater(self.check(before), 20)
        shared = self.check(after)
        self.assertGreaterEqual(shared, 2)
        self.assertLess(sum(len(p.vertices) for p in vector.number_vertices(after).phases), sum(len(p.vertices) for p in vector.number_vertices(before).phases))

    def test_the_five_marks_simplified(self) -> None:
        pdata = tt.pdata
        box = (0.0, 0.0, 200.0, 200.0)
        parts = vt.box_enclosure(box)
        job = vt.job_of(vt.from_data(pdata.marks_five()), box=box, dilation=10.0, extension=10.0, width=5.0, area=100.0)
        before, _ = vt.run(vt.assign(job), parts)
        after = topo.simplify(topo.build_topology(before, parts), 2.0)
        self.assertGreaterEqual(self.check(after), 2)


# --- Huecos y varias partes ----------------------------------------------------------------------------------------------------------------


class HolesAndPartsTest(unittest.TestCase):
    """Los anillos de huecos y de varias partes se numeran también: el exterior primero, luego sus huecos; las partes por área descendente."""

    def test_order_of_parts_and_rings_and_shared_hole_vertices(self) -> None:
        records = layer.vertex_records(island_case())
        a = [(r.part, r.ring, r.sequence, r.number) for r in records if r.phase == "A"]
        self.assertEqual(a, [(1, 0, 1, 1), (1, 0, 2, 2), (1, 0, 3, 3), (1, 0, 4, 4),
                             (1, 1, 1, 5), (1, 1, 2, 6), (1, 1, 3, 7), (1, 1, 4, 8),
                             (2, 0, 1, 9), (2, 0, 2, 10), (2, 0, 3, 11), (2, 0, 4, 12)])
        b = [(r.part, r.ring, r.sequence, r.number) for r in records if r.phase == "B"]
        self.assertEqual(b, [(1, 0, 1, 5), (1, 0, 2, 6), (1, 0, 3, 7), (1, 0, 4, 8)])
        got = numbered(island_case())
        self.assertEqual([(x, y) for _, x, y in got["A"][4:8]], [(10.0, 20.0), (20.0, 20.0), (20.0, 10.0), (10.0, 10.0)])
        self.assertEqual([(x, y) for _, x, y in got["A"][8:]], [(40.0, 5.0), (45.0, 5.0), (45.0, 0.0), (40.0, 0.0)])

    def test_the_order_in_which_parts_and_holes_are_stored_does_not_matter(self) -> None:
        holes = [[(10, 10), (10, 14), (14, 14), (14, 10)], [(20, 20), (20, 22), (22, 22), (22, 20)]]
        outer = [(0, 0), (30, 0), (30, 30), (0, 30)]
        one = partition_of(phase_of("A", 1, [[outer, *holes]]))
        two = partition_of(phase_of("A", 1, [[outer, *holes[::-1]]]))
        self.assertEqual(numbered(one), numbered(two))
        smallest_hole_last = [(r.ring, r.number) for r in layer.vertex_records(one)]
        self.assertEqual([ring for ring, _ in smallest_hole_last], [0] * 4 + [1] * 4 + [2] * 4)
        self.assertEqual(numbered(one)["A"][4][1:], (10.0, 14.0))  # el hueco de 16 m² antes que el de 4 m²


# --- X e Y absolutas ---------------------------------------------------------------------------------------------------------------------


class AbsoluteCoordinatesTest(unittest.TestCase):
    """RF-022-07: X e Y absolutas float64, sin pérdida (con un norte de 4,4 Mm un float32 redondea a 0,5 m)."""

    def phase(self) -> Any:
        shift = np.array([512345.123, 4400000.456])
        return phase_of("A", 1, [[[(0, 0), (10, 0), (10, 10), (0, 10)]]], shift=shift), shift

    def test_x_and_y_are_exact_float64(self) -> None:
        phase, shift = self.phase()
        for rows in (vector.number_vertices(partition_of(phase)).phases[0].vertices, layer.vertex_records(partition_of(phase))):
            stored = {(float(x), float(y)) for x, y in np.concatenate(phase.polygons[0]).tolist()}
            got = {(row.x, row.y) for row in rows}
            self.assertEqual(got, stored)
            for row in rows:
                self.assertIsInstance(row.x, float)
                self.assertIsInstance(row.y, float)
        north = max(row.y for row in layer.vertex_records(partition_of(phase)))
        self.assertEqual(north, 4400000.456 + 10.0)
        self.assertNotEqual(float(np.float32(north)), north)

    def test_csv_shows_the_centimetre_and_not_the_float32_half_metre(self) -> None:
        phase, _ = self.phase()
        rows = layer.vertex_csv_rows(partition_of(phase))
        cells = {(row[6], row[7]) for row in rows if len(row) > 7 and row[1] == "Vértice"}
        self.assertIn(("512355,12", "4400010,46"), cells)
        self.assertNotIn("4400010,5", {y for _, y in cells})


# --- El área y el perímetro de la geometría ------------------------------------------------------------------------------------------


class AreaAndPerimeterTest(unittest.TestCase):
    """RF-022-07: el área (la lazada) y el perímetro (la suma de las aristas) salen de la geometría, con huecos y con varias partes, y nunca de un atributo."""

    def test_phase_with_a_hole_and_several_parts_matches_the_hand_count(self) -> None:
        records = {r.phase: r for r in layer.phase_records(island_case())}
        a = records["A"]
        self.assertAlmostEqual(a.area_m2, 900.0 - 100.0 + 25.0, delta=1e-9)
        self.assertAlmostEqual(a.perimeter_m, 120.0 + 40.0 + 20.0, delta=1e-9)
        self.assertAlmostEqual(a.area_ha, 0.0825, delta=1e-12)
        self.assertEqual((a.parts, a.vertices), (2, 12))
        b = records["B"]
        self.assertAlmostEqual(b.area_m2, 100.0, delta=1e-9)
        self.assertAlmostEqual(b.perimeter_m, 40.0, delta=1e-9)

    def test_irregular_polygon_with_a_hole_against_the_lazada_and_the_edges(self) -> None:
        outer = [(0, 0), (40, 3), (55, 30), (25, 48), (-4, 27)]
        hole = [(20, 15), (17, 24), (30, 28), (33, 17)]  # horario
        phase = phase_of("I", 1, [[outer, hole]])
        record = layer.phase_records(partition_of(phase))[0]
        rings = [absolute(outer), absolute(hole)]
        expected_area = vt.ring_area(rings[0]) + vt.ring_area(rings[1])
        expected_perimeter = math.fsum(math.dist(p, q) for ring in rings for p, q in zip(ring.tolist(), np.roll(ring, -1, axis=0).tolist(), strict=True))
        self.assertGreater(vt.ring_area(rings[0]), 0.0)
        self.assertLess(vt.ring_area(rings[1]), 0.0)
        self.assertAlmostEqual(record.area_m2, expected_area, delta=1e-9)
        self.assertAlmostEqual(record.perimeter_m, expected_perimeter, delta=1e-9)

    def test_an_old_area_in_the_input_changes_nothing(self) -> None:
        """La fase de A viene con 999 m² y 1 m de perímetro (un campo viejo): ni la tabla, ni el CSV, ni ``number_vertices`` lo leen."""
        base = island_case()
        self.assertEqual((base.phases[0].area_m2, base.phases[0].perimeter_m), (999.0, 1.0))
        clean = partition_of(*(model.Phase(p.spec, p.polygons, None, None) for p in base.phases))
        wrong = partition_of(*(model.Phase(p.spec, p.polygons, 1.0e9, -7.0) for p in base.phases))
        self.assertEqual(layer.phase_records(base), layer.phase_records(clean))
        self.assertEqual(layer.phase_records(wrong), layer.phase_records(clean))
        self.assertEqual(layer.vertex_csv_rows(wrong), layer.vertex_csv_rows(clean))
        for partition in (base, wrong, clean):
            numbered_phases = vector.number_vertices(partition).phases
            self.assertAlmostEqual(numbered_phases[0].area_m2, 825.0, delta=1e-9)
            self.assertAlmostEqual(numbered_phases[0].perimeter_m, 180.0, delta=1e-9)
            self.assertAlmostEqual(numbered_phases[1].area_m2, 100.0, delta=1e-9)

    def test_a_phase_without_geometry_has_zero_area_and_no_vertices(self) -> None:
        records = layer.phase_records(partition_of(model.Phase(model.PhaseSpec("Vacía", 1))))
        self.assertEqual((records[0].area_m2, records[0].perimeter_m, records[0].parts, records[0].vertices), (0.0, 0.0, 0, 0))
        self.assertEqual(layer.vertex_records(partition_of(model.Phase(model.PhaseSpec("Vacía", 1)))), ())


# --- El CSV ----------------------------------------------------------------------------------------------------------------------------------


class CsvTest(unittest.TestCase):
    """RF-022-07, D-10: CSV de Excel en español (UTF-8 con BOM, «;», coma decimal, CRLF), a 2 decimales y sin alterar los datos guardados."""

    TABLE_HEADER = ["Fase", "Fila", "Parte", "Anillo", "Secuencia", "Número de vértice", "X (m)", "Y (m)", "Área (m²)", "Área (ha)", "Perímetro (m)"]

    def test_rows_have_a_title_row_vertices_and_one_summary_row_per_phase(self) -> None:
        rows = layer.vertex_csv_rows(island_case())
        self.assertEqual(list(rows[0]), self.TABLE_HEADER)
        self.assertNotEqual(rows[0][0], "ID")
        vertices = [row for row in rows if row[1] == "Vértice"]
        summaries = [row for row in rows if row[1] == "Resumen"]
        self.assertEqual(len(vertices), 16)
        self.assertEqual([row[0] for row in summaries], ["A", "B"])
        self.assertEqual(summaries[0][8:], ("825,00", "0,0825", "180,00"))
        self.assertEqual(summaries[1][8:], ("100,00", "0,0100", "40,00"))
        self.assertEqual(vertices[0], ("A", "Vértice", "1", "Exterior", "1", "1", "500000,00", "4400030,00", "", "", ""))
        self.assertEqual(vertices[4][3], "Hueco 1")
        self.assertEqual(rows[-1][1], "Resumen")  # cada resumen, tras los vértices de su fase
        self.assertEqual([row[1] for row in rows[1:14]], ["Vértice"] * 12 + ["Resumen"])

    def test_header_rows_come_first_then_a_blank_row(self) -> None:
        rows = layer.vertex_csv_rows(three_phases(), header=(("Proyecto", "Prueba"), ("Versión", "V01", "activa")))
        self.assertEqual(rows[:4], [("Proyecto", "Prueba"), ("Versión", "V01", "activa"), (), tuple(self.TABLE_HEADER)])

    def test_bytes_are_excel_spanish(self) -> None:
        data = layer.vertex_csv_bytes(layer.vertex_csv_rows(island_case()))
        self.assertTrue(data.startswith(BOM))
        self.assertFalse(data.startswith(BOM + BOM))
        body = data[len(BOM):].decode("utf-8")
        self.assertEqual(body.count("\r\n"), body.count("\n"))
        self.assertTrue(body.endswith("\r\n"))
        parsed = read_csv(data)
        self.assertEqual(len(parsed), 1 + 16 + 2)
        self.assertTrue(all(len(row) == len(self.TABLE_HEADER) for row in parsed))
        for row in parsed[1:]:
            for cell in row[6:]:
                self.assertRegex(cell, r"^(-?\d+(,\d+)?)?$")  # coma decimal, sin miles ni exponente
        self.assertIn("Número de vértice;X (m);Y (m);Área (m²)", body)  # las tildes y el «²» en UTF-8

    def test_rounds_to_the_decimals_without_changing_the_data(self) -> None:
        shift = np.array([123456.789 - 0.0, 4400000.456])
        phase = phase_of("T", 1, [[[(0, 0), (10, 0), (0, 10)]]], shift=shift)
        partition = partition_of(phase)
        before = [ring.copy() for rings in phase.polygons for ring in rings]
        records = layer.vertex_records(partition)
        stored = {(r.x, r.y) for r in records}
        for decimals, x, y in ((2, "123456,79", "4400010,46"), (3, "123456,789", "4400010,456"), (0, "123457", "4400010"), (4, "123456,7890", "4400010,4560")):
            with self.subTest(decimals=decimals):
                cells = [row for row in layer.vertex_csv_rows(partition, decimals=decimals) if row[1] == "Vértice"]
                self.assertIn((x, y), {(row[6], row[7]) for row in cells})
        self.assertEqual({(r.x, r.y) for r in layer.vertex_records(partition)}, stored)
        self.assertIn((123456.789, 4400000.456 + 10.0), stored)  # el dato guardado, completo
        for old, new in zip(before, [ring for rings in phase.polygons for ring in rings], strict=True):
            np.testing.assert_array_equal(old, new)

    def test_a_tiny_negative_is_not_written_as_minus_zero(self) -> None:
        phase = phase_of("Z", 1, [[[(-0.001, -0.001), (10, -0.001), (10, 10), (-0.001, 10)]]], shift=np.array([0.0, 0.0]))
        text = layer.vertex_csv_bytes(layer.vertex_csv_rows(partition_of(phase), decimals=2)).decode("utf-8-sig")
        self.assertNotIn("-0,00", text)

    def test_decimals_are_validated(self) -> None:
        for bad in (-1, 7, 1.5, True, "2"):
            with self.subTest(decimals=bad), self.assertRaises((ValueError, TypeError)):
                layer.vertex_csv_rows(three_phases(), decimals=bad)

    def test_utm_coordinates_are_never_written_with_an_exponent_nor_thousands(self) -> None:
        for row in layer.vertex_csv_rows(three_phases()):
            for cell in row[6:8]:
                self.assertNotIn("e", cell.lower())
                self.assertNotIn(".", cell)


class WriteCsvTest(fx.ResProjectCase):
    """El destino sigue la guarda de los entregables de la 011 (``reserves.export.check_target``): nada sobre una entrada del proyecto ni en una carpeta de solo lectura."""

    def test_written_where_allowed_and_refused_elsewhere(self) -> None:
        partition = island_case()
        data = layer.vertex_csv_bytes(layer.vertex_csv_rows(partition, header=(("Proyecto", self.project.name),)))
        exports = self.root / "exports"
        exports.mkdir(exist_ok=True)
        target = exports / "vertices.csv"
        written = layer.write_vertex_csv(partition, target, project=self.project, read_only=NO_READ_ONLY, header=(("Proyecto", self.project.name),))
        self.assertEqual(written, target)
        self.assertEqual(target.read_bytes(), data)
        self.assertFalse(target.with_name(target.name + ".tmp").exists())
        with self.assertRaises(gis_messages.GisError) as caught:  # existe: solo con overwrite
            layer.write_vertex_csv(partition, target, project=self.project, read_only=NO_READ_ONLY)
        self.assertEqual(caught.exception.code, "gis.export_target_exists")
        self.assertEqual(target.read_bytes(), data)
        layer.write_vertex_csv(partition, target, project=self.project, read_only=NO_READ_ONLY, overwrite=True, decimals=3)
        self.assertNotEqual(target.read_bytes(), data)
        dossiers = self.root.parent.parent / "expedientes_fases"
        dossiers.mkdir(exist_ok=True)
        read_only = paths.ReadOnlyDirs.from_sources(str(dossiers), [])
        refused = (
            (dossiers / "vertices.csv", "core.write_target_read_only"),
            (self.root / "rasters" / "vertices.csv", "gis.export_inside_project"),
            (exports / "vertices.txt", "gis.export_extension_invalid"),
        )
        for path, code in refused:
            with self.subTest(code=code), self.assertRaises(Exception) as caught:
                layer.write_vertex_csv(partition, path, project=self.project, read_only=read_only)
            self.assertEqual(getattr(caught.exception, "code", None), code)
            self.assertFalse(path.exists())
        with self.assertRaises(TypeError):
            layer.write_vertex_csv("no es una partición", exports / "otro.csv", project=self.project, read_only=NO_READ_ONLY)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
