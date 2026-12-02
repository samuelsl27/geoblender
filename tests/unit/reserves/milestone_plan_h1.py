# SPDX-License-Identifier: GPL-3.0-or-later
"""HITO H1 de las fases y los avances (spec 022, T21; HU-022-1 a HU-022-4; RF-022-01 a 16 y 18 a 21; CE-022-01 a 06; plan 022 §7.1, §7.3 y §7.5).

El motor de las fases y de los avances **sin Blender y sin proyecto**, de punta a punta y con las mismas piezas que usarán las órdenes (ninguna se sustituye por un atajo de
prueba), antes de empezar las cifras, las órdenes, las capas y la interfaz: si el motor de fases o la calibración fallaran, todo lo que viene después sería indistinguible de un fallo
de la cubicación. Los datos, los de ``tests.support.plan_data`` y ``tests.support.advance_case``; las cuentas a mano y los ayudantes, los de las pruebas de cada tarea
(``test_phases_vector``, ``test_phases_topology``, ``test_phases_check``, ``test_advance_fixed``, ``test_advance_restoration``, ``test_advance_compose``,
``test_advance_capacity``, ``test_advance_check`` y ``test_advance_access``: los hitos no repiten sus oráculos, los usan).

- **CE-022-01** (RF-022-01 a 03, 06 y 07; T05 a T09): un recinto de 200 × 200 m con las 5 marcas de ``plan_data`` pasa por las reglas de la malla, el vectorizado, el grafo de arcos con la
  simplificación a 2 m y los vértices numerados: Σ áreas = el recinto a ≤ 10⁻⁹, 0 huecos, 0 solapes y 0 astillas menores que el área mínima (regresión), **antes y después de
  simplificar**, con el mismo número en el vértice común y el mismo resultado bit a bit.
- **CE-022-02** (RF-022-04 y 05; T10): la capa dibujada con un hueco de 4,5 m², un solape de 2,5 m² y un área vieja da los tres hallazgos a ±0,01 m² y, reparada, una partición sin ellos
  que conserva la geometría dibujada.
- **CE-022-03** (RF-022-08 a 13; T11 a T15): un yacimiento horizontal homogéneo, un frente por azimut en bancos 9/3,5/75/60 y 4 periodos proporcionales al tiempo: cada periodo dentro de la
  tolerancia y la posición del frente, la del cálculo a mano; con dos frentes al 50/50, cada uno su mitad.
- **CE-022-04**, **parte sin proyecto** (RF-022-14; T15): fijar a mano el contorno del A3 da su diferencia y deja el A4 recalibrado al acumulado real, sin mover lo fijado. *La parte con
  proyecto* (cambiar la producción deja obsoletos fechas y avances, y lo congelado no cambia) la prueban la T32 (``milestone_advance_reproduce``) y el H2 de la T34
  (``tests/blender/milestone_plan_h2.py``, en Blender, con el contorno editado en QGIS).
- **CE-022-05**, **parte del motor** (RF-022-15 y 16; T16 y T17): la topografía compuesta de un caso sintético (excavación calibrada, relleno, escombrera y restauración a ``L`` m) da su
  MDT celda a celda, su volumen y sus áreas analíticos. *Fuera de este hito, hechas en su sitio*: la parte «Σ avances = directa a ≤ 10⁻⁹» (T22, la cubicación de cada
  avance; el H2 la repite con proyecto) y «una pista de la 017 grabada en su MDT» (T32 y el H2 de la T34).
- **CE-022-06** (RF-022-18 a 21; T18 a T20): una escombrera con X m³ menos que el estéril esponjado da el aviso con déficit X m³ (≤ 10⁻⁹ relativo) y sin impedir crear; una pared vertical y
  una berma cortada sembradas salen como hallazgos en su lugar y nada se corrige; un banco sin berma comunicada y una curva de pista de 6 m sobre un relleno salen.
- **Las cifras de §7.3**, medidas y anotadas en el informe de salida: el kernel como evaluador (P-7), la distancia por el recinto (P-5), las 20 fases sobre 40 ha (RNF-022-01), calibrar
  4 periodos × 2 frentes, componer un MDT y las comprobaciones de un avance, con 400.000 celdas.

Paso «hito» (P-15): pasa de 1 s y monta rejillas de 400.000 celdas; el «verde» (``tools/check.py``) no lo descubre y lo ejecuta el paso «hito» de ``--completo``.
"""

from __future__ import annotations

import dataclasses
import math
import sys
import time
import unittest
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.unit.design import test_advance_access as acc
from tests.unit.design import test_advance_check as adv
from tests.unit.reserves import test_advance_capacity as cap
from tests.unit.reserves import test_advance_compose as ct
from tests.unit.reserves import test_advance_fixed as fx
from tests.unit.reserves import test_advance_restoration as rt
from tests.unit.reserves import test_phases_check as pc
from tests.unit.reserves import test_phases_topology as tt
from tests.unit.reserves import test_phases_vector as vt

calendar = import_geoblender("reserves.advance_calendar")
calibrate = import_geoblender("reserves.advance_calibrate")
compose = import_geoblender("reserves.advance_compose")
figures = import_geoblender("reserves.advance_figures")
fronts = import_geoblender("reserves.advance_fronts")
layer = import_geoblender("reserves.phases_layer")
res_messages = import_geoblender("reserves.messages")
model = import_geoblender("reserves.phases_model")
rules = import_geoblender("reserves.phases_rules")
topo = import_geoblender("reserves.phases_topology")
vector = import_geoblender("reserves.phases_vector")
plan_model = import_geoblender("reserves.plan_model")
distance = import_geoblender("design.advance_distance")
check = import_geoblender("design.advance_check")
gis_grid = import_geoblender("gis.grid")

REPORT: list[str] = []
"""Las cifras medidas, para el informe de salida."""
BOX = (0.0, 0.0, 200.0, 200.0)
ENCLOSURE_M2 = pdata.ENCLOSURE_SIDE_M**2
MIN_AREA_M2 = 100.0
SIMPLIFY_M = 2.0
SUM_TOLERANCE = 1e-9
"""Σ áreas frente al recinto, relativo (CE-022-01)."""


def tearDownModule() -> None:
    """El informe corto del H1 (a la salida de errores)."""
    print("\nINFORME H1 (T21):\n  " + "\n  ".join(REPORT), file=sys.stderr)


def drain(steps: Any) -> Any:
    """El valor de un generador de pasos sin progreso (``StopIteration.value``)."""
    try:
        while True:
            next(steps)
    except StopIteration as done:
        return done.value


# --- CE-022-01: cinco marcas -----------------------------------------------------------------------------------------------------------------


class Ce01FiveMarksTest(unittest.TestCase):
    """CE-022-01: las cinco marcas de 200 × 200 m: reglas (T05, T06), vectorizado (T07), topología y simplificación a 2 m (T08) y vértices (T09)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.parts = vt.box_enclosure(BOX)
        cls.job = vt.job_of(vt.from_data(pdata.marks_five()), box=BOX, dilation=10.0, extension=10.0, width=5.0, area=MIN_AREA_M2)
        cls.assignment = vt.assign(cls.job)
        cls.partition, _steps = vt.run(cls.assignment, cls.parts)
        cls.simplified = topo.simplify(topo.build_topology(cls.partition, cls.parts), SIMPLIFY_M)
        cls.numbered = vector.number_vertices(cls.simplified)

    def relative_error(self, partition: Any) -> float:
        return abs(math.fsum(vt.phase_area(phase) for phase in partition.phases) / ENCLOSURE_M2 - 1.0)

    def test_the_rules_assign_every_cell_of_the_enclosure_and_leave_no_sliver(self) -> None:
        """RF-022-01, RF-022-02, RF-022-03: las reglas de la malla (marcas, dilatación, extensión, resto y franjas) asignan **todas** las celdas del recinto (200 × 200 celdas de 1 m), la
        partición se puede crear y no queda ninguna astilla ni zona sin asignar."""
        self.assertTrue(self.assignment.creatable)
        self.assertEqual([item.code for item in self.assignment.findings if item.code in ("res.phase_sliver", "res.phase_unassigned")], [])
        self.assertEqual(int(self.assignment.cells.sum()), 200 * 200)
        self.assertEqual(float(self.assignment.areas_m2.sum()), ENCLOSURE_M2)
        self.assertEqual([spec.name for spec in self.assignment.specs], ["F1", "F2", "F3", "F4", "Resto"])

    def test_the_vectorised_partition_adds_up_to_the_enclosure_with_no_gaps_or_overlaps(self) -> None:
        """RF-022-01: Σ áreas = el recinto a ≤ 10⁻⁹ relativo, 0 huecos, 0 solapes, nada fuera del recinto y cada fase limpia (``gis.polygons.problems`` vacío)."""
        vt.check_partition(self, self.partition, self.parts, ENCLOSURE_M2)
        self.assertLessEqual(self.relative_error(self.partition), SUM_TOLERANCE)
        REPORT.append(f"CE-022-01: Σ áreas = recinto, error relativo {self.relative_error(self.partition):.2e} (vectorizada) y {self.relative_error(self.simplified):.2e} (a 2 m)")

    def test_no_phase_has_a_polygon_smaller_than_the_minimum_area_or_a_sliver(self) -> None:
        """RF-022-03, CE-022-01: 0 astillas menores que el área mínima (regresión): cada polígono de cada fase, antes y después de simplificar, tiene al menos el área mínima
        (100 m²) y la comprobación de vectores de la 022 (``phases_check`` con las mismas reglas: área y ancho mínimos) no da ninguna astilla, ningún hueco y ningún solape."""
        for name, partition in (("vectorizada", self.partition), ("simplificada", self.simplified)):
            with self.subTest(partition=name):
                for phase in partition.phases:
                    for rings in phase.polygons:
                        self.assertGreaterEqual(vt.polygon_area(rings), MIN_AREA_M2, phase.name)
                drawn = [pc.check_mod.DrawnPhase(phase.spec, phase.polygons) for phase in partition.phases]
                found = pc.check_mod.check(drawn, self.parts, tol_m2=1e-6, rules=self.job.rules)
                self.assertEqual(found, (), [item.text() for item in found])

    def test_simplified_to_two_metres_it_is_still_the_same_partition(self) -> None:
        """RF-022-06, CE-022-01: simplificada a 2 m con la topología sigue con Σ áreas = el recinto a ≤ 10⁻⁹, 0 huecos, 0 solapes y 0 problemas; ningún vértice común se desincroniza, ningún
        vértice quitado queda a más de 2 m de la frontera nueva y el borde exterior no cambia; lo que gana una fase lo pierde otra (la suma de las ganancias, 0 a ≤ 10⁻⁹)."""
        vt.check_partition(self, self.simplified, self.parts, ENCLOSURE_M2)
        tt.assert_simplified(self, self.partition, self.simplified, self.parts, SIMPLIFY_M, expected_area=ENCLOSURE_M2)
        self.assertLessEqual(self.relative_error(self.simplified), SUM_TOLERANCE)
        self.assertEqual([phase.name for phase in self.simplified.phases], [phase.name for phase in self.partition.phases])
        self.assertAlmostEqual(math.fsum(gain.gain_m2 for gain in self.simplified.gains), 0.0, delta=1e-9)
        before = sum(len(phase.vertices) for phase in vector.number_vertices(self.partition).phases)
        after = sum(len(phase.vertices) for phase in self.numbered.phases)
        self.assertLessEqual(after, before)
        REPORT.append(f"CE-022-01: vértices {before} → {after} al simplificar a 2 m; ganancias {[(gain.phase, round(gain.gain_m2, 3)) for gain in self.simplified.gains]}")

    def test_the_common_vertex_has_one_number_and_one_exact_point(self) -> None:
        """RF-022-07: tras simplificar, el vértice común a varias fases es **un** punto (el mismo ``(X, Y)`` exacto) y **un** número, de 1 a N sin saltos, en la fila de cada fase que lo toca;
        la geometría es la que numera (el área y el perímetro de la tabla son los de la geometría, no de un atributo)."""
        by_point: dict[tuple[float, float], set[int]] = {}
        phases_of: dict[tuple[float, float], set[str]] = {}
        for phase in self.numbered.phases:
            for row in phase.vertices:
                by_point.setdefault((row.x, row.y), set()).add(row.number)
                phases_of.setdefault((row.x, row.y), set()).add(phase.name)
        self.assertTrue(all(len(numbers) == 1 for numbers in by_point.values()))
        self.assertEqual(sorted(next(iter(numbers)) for numbers in by_point.values()), list(range(1, len(by_point) + 1)))
        self.assertGreaterEqual(sum(1 for names in phases_of.values() if len(names) > 1), 2)
        for point, names in vt.vertices_of(self.simplified).items():
            self.assertEqual(phases_of[point], names)
        for record in layer.phase_records(self.simplified):
            geometry = next(phase for phase in self.simplified.phases if phase.name == record.phase)
            self.assertAlmostEqual(record.area_m2, vt.phase_area(geometry), delta=1e-9 * record.area_m2)
        self.assertAlmostEqual(math.fsum(record.area_m2 for record in layer.phase_records(self.simplified)), ENCLOSURE_M2, delta=ENCLOSURE_M2 * SUM_TOLERANCE)

    def test_the_vertex_table_and_the_csv_come_from_the_same_numbered_partition(self) -> None:
        """RF-022-07: el CSV de vértices (a 2 decimales, D-10) tiene una fila por vértice y una de resumen por fase, y los vértices del CSV son los de la tabla con las coordenadas
        absolutas en float64 (nunca redondeadas a float32)."""
        records = layer.vertex_records(self.simplified)
        rows = layer.vertex_csv_rows(self.simplified)
        self.assertEqual(sum(1 for row in rows if row[1] == "Vértice"), len(records))
        self.assertEqual(sum(1 for row in rows if row[1] == "Resumen"), len(self.simplified.phases))
        self.assertEqual({(record.x, record.y) for record in records}, vt.vertices_of(self.simplified).keys())
        self.assertTrue(layer.vertex_csv_bytes(rows).startswith(b"\xef\xbb\xbf"))

    def test_the_whole_chain_is_bit_for_bit_deterministic_whatever_the_order_of_the_marks(self) -> None:
        """RF-022-01, RF-022-06: la misma entrada da los mismos bits de punta a punta (reglas, vectorizado, simplificación y vértices), también con las marcas en otro orden de entrada."""
        def chain(marks: list[Any]) -> tuple[str, list[Any]]:
            job = vt.job_of(marks, box=BOX, dilation=10.0, extension=10.0, width=5.0, area=MIN_AREA_M2)
            before, _ = vt.run(vt.assign(job), self.parts)
            after = vector.number_vertices(topo.simplify(topo.build_topology(before, self.parts), SIMPLIFY_M))
            return vt.digest(after), [[(row.number, row.x, row.y) for row in phase.vertices] for phase in after.phases]
        reference = chain(vt.from_data(pdata.marks_five()))
        self.assertEqual(reference[0], vt.digest(self.numbered))
        self.assertEqual(chain(vt.from_data(pdata.marks_five())), reference)
        self.assertEqual(chain(vt.from_data(pdata.marks_five())[::-1]), reference)

    def test_the_layer_of_marks_does_not_change(self) -> None:
        """RF-022-02 (principio 6 de la constitución): las marcas de entrada no cambian por el cálculo (sus arrays siguen escribibles y con los mismos valores)."""
        marks = vt.from_data(pdata.marks_five())
        copies = [[part.copy() for part in mark.parts] for mark in marks]
        job = vt.job_of(marks, box=BOX, dilation=10.0, extension=10.0, width=5.0, area=MIN_AREA_M2)
        vt.run(vt.assign(job), self.parts)
        for mark, parts in zip(marks, copies, strict=True):
            for now, before in zip(mark.parts, parts, strict=True):
                np.testing.assert_array_equal(now, before)


# --- CE-022-02: la capa dibujada ------------------------------------------------------------------------------------------------------------


class Ce02DrawnLayerTest(unittest.TestCase):
    """CE-022-02: el hueco de 4,5 m², el solape de 2,5 m² y el área vieja (T10), comprobados y reparados."""

    TOL = pc.TOL

    @classmethod
    def setUpClass(cls) -> None:
        cls.layer = pc.drawn()
        cls.digest = pc.digest_layer(cls.layer)
        cls.enclosure = pc.enclosure()
        cls.found = pc.check_mod.check(cls.layer, cls.enclosure, area_field="area_m2", tol_m2=cls.TOL)
        cls.fixed = pc.check_mod.repair(cls.layer, cls.enclosure, model.PhaseRules())

    def test_the_three_findings_come_out_with_their_area_within_a_hundredth_of_a_square_metre(self) -> None:
        """RF-022-04, CE-022-02: exactamente el solape (2,50 m², C y D), el hueco (4,50 m², A y B) y el área vieja (B: el campo, la geometría y la diferencia), cada área a ±0,01 m², con su
        lugar (la lengüeta y la muesca), y nada más; el muestreo independiente de puntos en una malla de 5 cm da los mismos m² a ±0,05."""
        self.assertEqual(pc.codes(self.found), ["res.phase_overlap", "res.phase_gap", "res.phase_area_stale"])
        overlap, gap, stale = self.found
        self.assertAlmostEqual(gap.area_m2, 4.5, delta=self.TOL)
        self.assertAlmostEqual(overlap.area_m2, 2.5, delta=self.TOL)
        self.assertEqual({gap.phase, gap.other}, {"A", "B"})
        self.assertEqual((overlap.phase, overlap.other), ("C", "D"))
        x, y = gap.place
        self.assertTrue(98.5 <= x - pc.SHIFT[0] <= 100.0 and 40.0 <= y - pc.SHIFT[1] <= 43.0, gap.place)
        x, y = overlap.place
        self.assertTrue(100.0 <= x - pc.SHIFT[0] <= 102.5 and 150.0 <= y - pc.SHIFT[1] <= 151.0, overlap.place)
        self.assertEqual(stale.phase, pdata.STALE_PHASE)
        self.assertAlmostEqual(stale.area_m2, 10000.0, delta=1e-6)
        self.assertAlmostEqual(float(stale.values["difference"]), pdata.STALE_AREA_M2 - 10000.0, delta=1e-6)
        self.assertAlmostEqual(pc.sampled_area(self.layer, (96.0, 38.0, 102.0, 44.0), want=0), gap.area_m2, delta=0.05)
        self.assertAlmostEqual(pc.sampled_area(self.layer, (99.0, 149.0, 104.0, 152.0), want=2), overlap.area_m2, delta=0.05)
        REPORT.append(f"CE-022-02: hueco {gap.area_m2:.4f} m² (4,50), solape {overlap.area_m2:.4f} m² (2,50), área vieja {float(stale.values['difference']):.4f} m² (−1,60)")

    def test_the_findings_read_in_both_languages_and_nothing_comes_out_without_the_defects(self) -> None:
        """RF-022-04: los textos están en español y en inglés sin marcadores sin valor; sin los defectos sembrados no sale ningún hallazgo."""
        for item in self.found:
            for language in ("es", "en"):
                text = item.text(language)
                self.assertTrue(text)
                self.assertNotIn("{", text)
                self.assertNotIn("?", text)
        self.assertEqual(pc.check_mod.check(pc.drawn(False), self.enclosure, area_field="area_m2", tol_m2=self.TOL), ())

    def test_checking_and_repairing_leave_the_drawn_layer_and_its_hash_unchanged(self) -> None:
        """RF-022-04, RF-022-05 (principio 6): la capa de entrada y su huella no cambian por comprobar ni por reparar."""
        self.assertEqual(pc.digest_layer(self.layer), self.digest)
        self.assertEqual(pc.digest_layer(pc.drawn()), self.digest)

    def test_the_repair_is_a_partition_without_them_that_keeps_the_drawn_geometry(self) -> None:
        """RF-022-05, CE-022-02: la reparación es una partición nueva con Σ áreas = el recinto (40.000 m², ≤ 10⁻⁹), ``build_topology`` sin errores, 0 hallazgos al comprobarla otra vez y el
        informe de lo que gana o pierde cada fase (A +4,50 m²: el hueco es de la que lo rodea por tres lados; D −2,50 m²: el solape es de C, la de menor orden); los vértices no tocados
        de la capa dibujada siguen con los mismos bits."""
        pc.assert_clean_partition(self, self.fixed, self.enclosure, ENCLOSURE_M2)
        gains = {gain.phase: gain for gain in self.fixed.gains}
        self.assertAlmostEqual(gains["A"].gain_m2, 4.5, delta=1e-6)
        self.assertAlmostEqual(gains["D"].gain_m2, -2.5, delta=1e-6)
        self.assertAlmostEqual(gains["B"].gain_m2, 0.0, delta=1e-6)
        self.assertAlmostEqual(gains["C"].gain_m2, 0.0, delta=1e-6)
        original = {item.name: pc.vertices(item) for item in self.layer}
        for phase in self.fixed.phases:
            kept = pc.vertices(phase) & original[phase.name]
            self.assertGreaterEqual(len(kept), len(original[phase.name]) - 2, "solo se pierden los vértices que la reparación toca")

    def test_the_repaired_partition_goes_on_through_simplification_and_the_vertices(self) -> None:
        """RF-022-05, RF-022-06, RF-022-07: lo reparado entra en la misma tubería que lo calculado: se simplifica a 2 m con la topología (Σ áreas = el recinto, 0 solapes) y se numera con un
        solo número por vértice común."""
        simplified = topo.simplify(topo.build_topology(self.fixed, self.enclosure), SIMPLIFY_M)
        total = math.fsum(vt.phase_area(phase) for phase in simplified.phases)
        self.assertAlmostEqual(total / ENCLOSURE_M2, 1.0, delta=SUM_TOLERANCE)
        self.assertLessEqual(vt.overlap_area(simplified), 1e-6)
        vt.assert_welded(self, simplified)
        numbered = vector.number_vertices(simplified)
        shared: dict[tuple[float, float], set[int]] = {}
        for phase in numbered.phases:
            for row in phase.vertices:
                shared.setdefault((row.x, row.y), set()).add(row.number)
        self.assertTrue(all(len(numbers) == 1 for numbers in shared.values()))


# --- CE-022-03: la calibración ----------------------------------------------------------------------------------------------------------------

TARGETS = (100000.0, 200000.0, 300000.0, 400000.0)


class Ce03CalibrationTest(unittest.TestCase):
    """CE-022-03: un frente por azimut en una capa horizontal homogénea, 4 periodos proporcionales al tiempo (T11 a T14) y dos frentes al 50/50 (T15)."""

    def test_the_calendar_gives_the_dates_and_targets_of_the_four_periods(self) -> None:
        """RF-022-08, RF-022-09: cuatro periodos de un año a 100.000 t/año: acumulados 100.000 a 400.000 t y el fin de cada uno, el del cálculo a mano (el año de 365,25 días, al día más
        próximo)."""
        case = case_data.make_case()
        dates = calendar.schedule(case.plan)
        self.assertEqual([item.cumulative for item in dates], list(TARGETS))
        self.assertEqual([item.end for item in dates], case_data.end_dates(case))
        self.assertEqual([item.cumulative for item in calendar.front_targets(case.plan, dates)], list(TARGETS))

    def test_one_front_by_azimuth_each_period_is_within_the_tolerance_and_at_the_hand_position(self) -> None:
        """RF-022-11, RF-022-12, CE-022-03: con la tolerancia por defecto (0,5 % del periodo) cada periodo cae dentro de ella; con 0,01 % la posición del frente es la del cálculo a mano a
        ≤ 0,01 m y lo alcanzable es la columna entera bajo el dominio (1.455.000 t a mano). La escalera es la rígida 9/3,5/75/60 y las toneladas, las del kernel de la 011 con los pesos exactos."""
        default = case_data.make_case()
        found = fronts.calibrate_plan(default.job)
        self.assertEqual(case_data.reachable_tonnes(), 1455000.0)
        for item, target in zip((found.result("f1", code) for code in ("a1", "a2", "a3", "a4")), TARGETS, strict=True):
            self.assertLessEqual(abs(item.reached - target), 0.005 * 100000.0, item.period)
            self.assertLessEqual(abs(item.diff_pct), 0.5)
        tight = case_data.make_case(tolerance_pct=0.01)
        found = fronts.calibrate_plan(tight.job)
        worst = 0.0
        for code, target in zip(("a1", "a2", "a3", "a4"), TARGETS, strict=True):
            item = found.result("f1", code)
            self.assertLessEqual(abs(item.reached - target), 0.0001 * 100000.0)
            hand = case_data.hand_position(target)
            worst = max(worst, abs(item.position_m - hand))
            self.assertAlmostEqual(item.position_m, hand, delta=0.01)
            self.assertAlmostEqual(case_data.WIDTH_M * case_data.hand_tonnes_per_width(item.position_m), target, delta=0.0015 * 100000.0)
        REPORT.append(f"CE-022-03: un frente, posición contra el cálculo a mano a ≤ {worst:.4f} m; posiciones "
                      f"{[round(found.result('f1', code).position_m, 4) for code in ('a1', 'a2', 'a3', 'a4')]}")

    def test_the_same_plan_in_cubic_metres_is_at_the_exact_integration(self) -> None:
        """RF-022-11, RF-022-12: la magnitud en m³ (10.000 m³/año, sin columna) da la posición de la integración exacta del perfil a ≤ 0,01 m."""
        case = case_data.make_case(magnitude="m3", production=10000.0, column=False, density=False, tolerance_pct=0.01)
        found = fronts.calibrate_plan(case.job)
        for code in ("a1", "a2", "a3", "a4"):
            item = found.result("f1", code)
            self.assertAlmostEqual(item.position_m, case_data.hand_position_m3(item.target), delta=0.01)

    def test_two_fronts_5050_each_its_half(self) -> None:
        """RF-022-10, CE-022-03: dos frentes con dominios disjuntos al 50/50: 50.000 t por periodo cada uno (acumulado 50.000 × k) y la posición del cálculo a mano de su ancho (50 y 50 m,
        o 30 y 70 m), a ≤ 0,01 m; entre los dos suman el objetivo del plan."""
        for split, widths in ((60.0, (50.0, 50.0)), (40.0, (30.0, 70.0))):
            south = case_data.rect_phase("S", 10.0, 110.0, 10.0, split)
            north = case_data.rect_phase("N", 10.0, 110.0, split, 110.0)
            case = case_data.make_multi_case([case_data.FrontSpec("f1", (south,), 50.0), case_data.FrontSpec("f2", (north,), 50.0)], tolerance_pct=0.01)
            found = fronts.calibrate_plan(case.job)
            for code, width in zip(("f1", "f2"), widths, strict=True):
                for number, period in enumerate(("a1", "a2", "a3", "a4"), start=1):
                    item = found.result(code, period)
                    self.assertEqual((item.target, item.period_target), (50000.0 * number, 50000.0))
                    self.assertLessEqual(abs(item.reached - item.target), 0.0001 * 50000.0)
                    self.assertAlmostEqual(item.position_m, case_data.hand_position(item.target, width_m=width), delta=0.01)
            for number, period in enumerate(("a1", "a2", "a3", "a4"), start=1):
                total = found.result("f1", period).reached + found.result("f2", period).reached
                self.assertAlmostEqual(total, 100000.0 * number, delta=2 * 0.0001 * 50000.0)

    def test_the_calibration_is_bit_for_bit_the_same_and_leaves_its_inputs_alone(self) -> None:
        """RF-022-12 (RF-009-11): las mismas entradas dan las mismas posiciones y excavaciones bit a bit, y el trabajo (la partida, la final, las capas de la columna) no cambia."""
        case = case_data.make_case(tolerance_pct=0.01)
        before = ct.digest(case.job.start, case.job.front_input("f1").final, *case.job.bases.values())
        first = fronts.calibrate_plan(case.job)
        second = fronts.calibrate_plan(case_data.make_case(tolerance_pct=0.01).job)
        self.assertEqual(ct.digest(case.job.start, case.job.front_input("f1").final, *case.job.bases.values()), before)
        self.assertEqual([first.result("f1", code).position_m.hex() for code in ("a1", "a2", "a3", "a4")], [second.result("f1", code).position_m.hex() for code in ("a1", "a2", "a3", "a4")])
        self.assertEqual(ct.digest(*first.excavations), ct.digest(*second.excavations))

    def test_a_front_that_cannot_reach_its_target_is_rejected_naming_it(self) -> None:
        """RF-022-13: un objetivo que supera la columna entera bajo el dominio (1.455.000 t) agota el dominio: rechazo con el frente, el periodo, lo alcanzable y el objetivo, antes de calibrar."""
        case = case_data.make_case(production=500000.0)  # 4 años: 2.000.000 t acumuladas > 1.455.000 t
        with self.assertRaises(res_messages.ResError) as caught:
            fronts.calibrate_plan(case.job)
        self.assertEqual(caught.exception.code, "res.advance_domain_exhausted")


# --- CE-022-04: el contorno fijado (parte sin proyecto) ----------------------------------------------------------------------------------------


class Ce04FixedContourTest(unittest.TestCase):
    """CE-022-04 sin proyecto: fijar a mano el contorno del A3 (T15)."""

    def test_fixing_a3_gives_its_difference_and_leaves_a4_recalibrated_to_the_accumulated(self) -> None:
        """RF-022-14, CE-022-04: el A3 fijado con el contorno recto a 56 m (a 46,0 m del arranque; la cresta, 0,80 m por delante, a 46,80 m: el calculado, más adelante; T58) no se calibra: da su posición, lo
        alcanzado a mano por celda, su diferencia con el objetivo en t y en % del periodo (negativa) y el A4 se recalibra contra el acumulado (400.000 t) y cae en su sitio."""
        base = fx.calibrate_plan(fx.build())
        found = fx.calibrate_plan(fx.build((case_data.fixed_rect("f1", "a3", 0.0, 56.0, 0.0, 120.0),)))
        third, fourth = found.result("f1", "a3"), found.result("f1", "a4")
        self.assertTrue(third.fixed)
        self.assertAlmostEqual(third.position_m, 46.0 + fx.DAYLIGHT_M, delta=1e-9)
        wanted = fx.hand_tonnes(fx.contour_u(56.0))
        self.assertAlmostEqual(third.reached, wanted, delta=fx.CRITERIA * wanted)
        self.assertEqual((third.target, third.period_target), (300000.0, 100000.0))
        self.assertAlmostEqual(third.diff, third.reached - 300000.0, delta=1e-9)
        self.assertAlmostEqual(third.diff_pct, 100.0 * (third.reached - 300000.0) / 100000.0, delta=1e-9)
        self.assertLess(third.diff, 0.0)
        for code in ("a1", "a2"):
            self.assertEqual(found.result("f1", code).position_m.hex(), base.result("f1", code).position_m.hex())
        self.assertFalse(fourth.fixed)
        self.assertLessEqual(abs(fourth.reached - 400000.0), 0.0001 * 100000.0)
        self.assertAlmostEqual(fourth.position_m, base.result("f1", "a4").position_m, delta=0.01)
        REPORT.append(f"CE-022-04: A3 fijado a {third.position_m:.2f} m da {third.reached:.0f} t ({third.diff_pct:+.2f} % del periodo); A4 recalibrado a {fourth.reached:.0f} t en {fourth.position_m:.3f} m")

    def test_a_contour_that_digs_more_than_the_ladder_changes_a4_and_the_fixed_one_does_not_move(self) -> None:
        """RF-022-14, D-9: con un contorno que cava más que la escalera del A4 en una parte, el A4 se calibra contra el acumulado **real** (cuenta a mano por celda) y el fijado no se mueve: su
        excavación es idéntica bit a bit cambiando los posteriores (un A4 de dos años, o un A5)."""
        base = fx.calibrate_plan(fx.build())
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 60.0)
        one = fx.calibrate_plan(fx.build((fixed,)))
        other = fx.calibrate_plan(fx.build((fixed,), years=(1.0, 1.0, 1.0, 2.0, 1.0)))
        u_fixed = np.maximum(fx.crest_u(one.result("f1", "a2").position_m), fx.contour_u(90.0, 60.0))
        fourth = one.result("f1", "a4")
        at_position = fx.hand_tonnes(np.maximum(u_fixed, fx.crest_u(fourth.position_m)))
        self.assertAlmostEqual(fourth.reached, at_position, delta=fx.CRITERIA * at_position)
        self.assertLessEqual(abs(fourth.reached - 400000.0), 0.0001 * 100000.0)
        self.assertGreater(abs(fourth.position_m - base.result("f1", "a4").position_m), 0.5)
        self.assertTrue(np.array_equal(one.excavations[2], other.excavations[2]))
        self.assertNotEqual(one.result("f1", "a4").position_m, other.result("f1", "a4").position_m)

    def test_a_contour_that_leaves_the_domain_is_clipped_and_warned_with_its_area(self) -> None:
        """RF-022-14: el contorno que se sale del dominio avisa con el avance y el área (90·60 − 80·50 = 1.400 m²) y no excava fuera; uno dentro del dominio no avisa."""
        found = fx.calibrate_plan(fx.build((case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 60.0),)))
        self.assertEqual([item.code for item in found.findings], ["res.advance_fixed_clipped"])
        self.assertAlmostEqual(found.findings[0].area_m2 or 0.0, 1400.0, delta=1e-6)
        self.assertEqual((found.findings[0].period, found.findings[0].front), ("a3", "f1"))
        self.assertEqual(fx.calibrate_plan(fx.build((case_data.fixed_rect("f1", "a3", 10.0, 68.0, 10.0, 110.0),))).findings, ())


# --- CE-022-05: la topografía compuesta -----------------------------------------------------------------------------------------------------------

FILL_LEVEL = 1085.0
DUMP_HEIGHT = 10.0
LAG_M = 65.0
ANGLE_DEG = 60.0
RESTORED_LEVEL = 1050.0
PRODUCTION_M3 = 150000.0


class Ce05ComposedTopographyTest(unittest.TestCase):
    """CE-022-05, parte del motor: excavación calibrada, relleno, escombrera y restauración a ``L`` m en el MDT de cada periodo (T16 y T17).

    Fuera de aquí, hechas en su sitio: Σ avances = la cubicación directa a ≤ 10⁻⁹ (T22 y H2) y una pista de la 017 grabada en el MDT (T32 y H2)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = case_data.make_case(magnitude="m3", production=PRODUCTION_M3, tolerance_pct=0.01)
        cls.shape = cls.case.job.grid.shape
        cls.calibration = fronts.calibrate_plan(cls.case.job)
        cls.restored = rt.plane(RESTORED_LEVEL, cls.shape)
        cls.far = case_data.inside_rect(60.0, 110.0, 10.0, 110.0)
        cls.block = case_data.inside_rect(112.0, 120.0, 20.0, 45.0)
        fill = plan_model.Fill("r1", "Relleno del hueco", "fill", "a4", "Relleno plano")
        dump = plan_model.Fill("e1", "Escombrera norte", "dump", "a4", "Escombrera")
        job = rt.restored_job(cls.case.job, cls.restored, LAG_M, ANGLE_DEG)
        plan = dataclasses.replace(job.plan, fills=(fill, dump))
        cls.job = dataclasses.replace(job, plan=plan, fills=(plan_model.FillInput("r1", ct.declared(cls.far, FILL_LEVEL)),
                                                              plan_model.FillInput("e1", ct.declared(cls.block, case_data.GROUND + DUMP_HEIGHT))))
        cls.digests = ct.digest(cls.job.start, cls.restored, *(item.surface for item in cls.job.fills))
        cls.result = compose.compose(cls.job, cls.calibration)
        cls.hand = rt.hand_mdt(cls.job, cls.calibration, rt.SINGLE, LAG_M, ANGLE_DEG, cls.restored)

    def steps(self, index: int) -> dict[str, Any]:
        return {step.step: step for step in self.result.periods[index].steps}

    def test_each_mdt_is_the_hand_calculation_cell_by_cell(self) -> None:
        """RF-022-15, RF-022-16, CE-022-05: el MDT de cada periodo coincide celda a celda (≤ 10⁻⁹ m) con el cálculo a mano: la escalera de ``plan_data`` a la posición calibrada, la restauración
        ``mín(R, E + (u − retraso)·tan ángulo)`` y, en el último periodo, el relleno plano a 1.085 m en la mitad lejana del dominio y la escombrera de 8 × 25 m a +10 m (``máx``)."""
        for index, expected in enumerate(self.hand):
            mdt = expected["mdt"]
            if index == 3:
                mdt = np.where(self.far, np.maximum(mdt, FILL_LEVEL), mdt)
                mdt = np.where(self.block, np.maximum(mdt, case_data.GROUND + DUMP_HEIGHT), mdt)
            np.testing.assert_allclose(self.result.periods[index].mdt, mdt, atol=1e-9, rtol=0, err_msg=f"A{index + 1}")

    def test_the_dump_and_the_fill_have_their_analytic_areas_and_volumes(self) -> None:
        """RF-022-15, CE-022-05: la escombrera de 8 × 25 m a 10 m da **200 m² y 2.000 m³** (a mano) y el relleno, lo que sube desde la excavación hasta 1.085 m allí donde ésta es más baja
        (cuenta celda a celda sobre la excavación a mano); los periodos anteriores no los llevan."""
        last = self.steps(3)
        self.assertEqual(last["dump"].area_m2, 200.0)
        self.assertAlmostEqual(last["dump"].volume_m3, 2000.0, delta=1e-6)
        excavated = self.hand[3]["excavated"]
        low = self.far & (excavated < FILL_LEVEL)
        self.assertGreater(int(low.sum()), 5000)
        self.assertEqual(last["fill"].area_m2, float(np.count_nonzero(low)) * case_data.CELL_M2)
        self.assertAlmostEqual(last["fill"].volume_m3, float(np.sum(FILL_LEVEL - excavated[low])) * case_data.CELL_M2, delta=1e-6)
        for index in range(3):
            for name in ("fill", "dump"):
                self.assertEqual((self.steps(index)[name].area_m2, self.steps(index)[name].volume_m3), (0.0, 0.0))
        REPORT.append(f"CE-022-05: escombrera {last['dump'].area_m2:.0f} m² y {last['dump'].volume_m3:.1f} m³; relleno {last['fill'].area_m2:.1f} m² y {last['fill'].volume_m3:.1f} m³ (analíticos)")

    def test_the_restoration_has_its_hand_areas_and_volumes(self) -> None:
        """RF-022-16, CE-022-05: la restauración a ``L`` m (retraso 65 m, ángulo 60°) da, en cada periodo, el área y el volumen de su paso, las celdas restauradas, las de la transición y las
        del periodo, **iguales a la cuenta a mano**; lo restaurado no baja al avanzar."""
        before = 0.0
        for index, expected in enumerate(self.hand):
            period = self.result.periods[index]
            step = self.steps(index)["restoration"]
            self.assertEqual(step.area_m2, expected["area"], f"A{index + 1}")
            self.assertAlmostEqual(step.volume_m3, expected["volume"], delta=1e-6)
            self.assertEqual((period.restored_m2, period.restored_period_m2, period.transition_m2), (expected["restored"], expected["new"], expected["transition"]))
            self.assertGreaterEqual(period.restored_m2, before)
            before = period.restored_m2
        self.assertGreater(self.result.periods[3].restored_m2, 0.0)

    def test_the_volume_of_each_mdt_is_the_sum_of_its_steps_and_the_direct_difference_with_the_start(self) -> None:
        """RF-022-15, CE-022-05: el neto de cada MDT es la suma directa ``Σ (MDT − partida) × celda`` y la suma de los volúmenes de sus pasos (partida, excavación, relleno, escombrera y
        restauración), ambos a ≤ 10⁻⁶ m³; el paso de la excavación del primer periodo es el calibrado (−150.000 m³ dentro de la tolerancia)."""
        for index, period in enumerate(self.result.periods):
            direct = float(np.sum(period.mdt - self.case.job.start)) * case_data.CELL_M2
            self.assertAlmostEqual(period.net_m3, direct, delta=1e-6)
            self.assertAlmostEqual(math.fsum(step.volume_m3 for step in period.steps), direct, delta=1e-6)
        self.assertAlmostEqual(self.steps(0)["excavation"].volume_m3, -PRODUCTION_M3, delta=0.0001 * PRODUCTION_M3 + 1.0)

    def test_outside_what_is_touched_the_mdt_is_the_start_bit_by_bit_and_no_input_changes(self) -> None:
        """RF-022-15: fuera de la ventana de los frentes, del relleno y de la escombrera el MDT es la partida bit a bit, y ninguna superficie de entrada (partida, restaurada, declaradas) cambia."""
        rows, cols = self.calibration.window
        untouched = np.ones(self.shape, dtype=bool)
        untouched[rows, cols] = False
        untouched &= ~self.block
        for period in self.result.periods:
            self.assertEqual(ct.bits(period.mdt[untouched]), ct.bits(self.job.start[untouched]))
        self.assertEqual(ct.digest(self.job.start, self.restored, *(item.surface for item in self.job.fills)), self.digests)

    def test_composing_again_gives_the_same_bits(self) -> None:
        """RF-022-15 (RF-009-11): componer otra vez da el mismo MDT bit a bit en cada periodo."""
        again = compose.compose(self.job, self.calibration)
        self.assertEqual(ct.digest(*(period.mdt for period in self.result.periods)), ct.digest(*(period.mdt for period in again.periods)))


# --- CE-022-06: capacidad, hallazgos -------------------------------------------------------------------------------------------------------------


class Ce06CapacityTest(unittest.TestCase):
    """CE-022-06 (T18): una escombrera con X m³ menos que el estéril esponjado da el aviso con déficit X m³ (≤ 10⁻⁹ relativo); el aviso no impide crear."""

    X_M3 = 17500.0

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = case_data.make_case(magnitude="m3", production=PRODUCTION_M3, tolerance_pct=0.01)
        cls.calibration = fronts.calibrate_plan(cls.case.job)
        shape = cls.case.job.grid.shape
        domain = case_data.inside_rect(10.0, 110.0, 10.0, 110.0)
        rows, cols = cls.calibration.window
        # El estéril in situ de cada periodo y unidad, a mano por celda: u2 ocupa de 10 a 20 m de profundidad y u5, de 40 a 50 m (las diez metros de cada unidad de la columna).
        thickness = (case_data.GROUND - case_data.FLOOR) / len(pdata.COLUMN)
        depths = []
        for excavation in cls.calibration.excavations:
            depth = np.zeros(shape)
            depth[rows, cols] = case_data.GROUND - excavation
            depths.append(np.where(domain, depth, 0.0))
        cls.waste: dict[str, dict[str, float]] = {}
        previous = {"u2": np.zeros(shape), "u5": np.zeros(shape)}
        for number, depth in enumerate(depths, start=1):
            now = {"u2": np.clip(depth - 1 * thickness, 0.0, thickness), "u5": np.clip(depth - 4 * thickness, 0.0, thickness)}
            cls.waste[f"a{number}"] = {code: float(np.sum(now[code] - previous[code])) * case_data.CELL_M2 for code in now}
            previous = now
        cumulative = 0.0
        cls.swollen: list[float] = []
        for period in cls.waste.values():
            cumulative += period["u2"] * 1.25 + period["u5"] * 1.30
            cls.swollen.append(cumulative)
        # La escombrera sintética: el anillo de la rejilla fuera de la ventana de los frentes, con la altura que le deja X m³ menos que el esponjado acumulado de cada periodo.
        cls.ring = ~case_data.inside_rect(9.0, 111.0, 9.0, 111.0)
        cls.heights = [(value - cls.X_M3) / (float(cls.ring.sum()) * case_data.CELL_M2) for value in cls.swollen]
        dumps = tuple(plan_model.Fill(f"e{number}", f"Escombrera {number}", "dump", f"a{number}", "Escombrera") for number in range(1, 5))
        plan = dataclasses.replace(cls.case.job.plan, fills=dumps)
        cls.job = dataclasses.replace(cls.case.job, plan=plan, fills=tuple(
            plan_model.FillInput(f"e{number}", ct.declared(cls.ring, case_data.GROUND + height)) for number, height in enumerate(cls.heights, start=1)))

    def test_a_dump_with_x_cubic_metres_less_gives_the_warning_with_deficit_x(self) -> None:
        """RF-022-20, CE-022-06: con el estéril esponjado a mano por celda de la excavación calibrada (u2 × 1,25 + u5 × 1,30) y una escombrera que tiene X = 17.500 m³ **menos**, el aviso da el
        déficit X en cada periodo a ≤ 10⁻⁹ relativo (también acumulado), con su estéril y su capacidad, en español y en inglés."""
        capacities = figures.fill_capacities(self.job)
        report = figures.capacity_report(self.waste, self.case.job.column, self.case.job.params, capacities)
        self.assertEqual([item.period for item in report.findings], ["a1", "a2", "a3", "a4"])
        for item, swollen, finding in zip(report.periods, self.swollen, report.findings, strict=True):
            cap.close(self, item.cum_waste_swollen_m3, swollen)
            cap.close(self, item.deficit_m3, self.X_M3)
            self.assertEqual((finding.code, finding.severity), ("res.advance_capacity_deficit", "warning"))
            cap.close(self, finding.values["value"], self.X_M3)
            cap.close(self, finding.volume_m3, self.X_M3)
            for language in ("es", "en"):
                self.assertNotIn("?", finding.text(language))
        self.assertGreater(self.swollen[0], 1000.0 * self.X_M3 / 1000.0)
        REPORT.append(f"CE-022-06: déficit {report.periods[3].deficit_m3:.6f} m³ (X = {self.X_M3:.0f}) con {self.swollen[3]:.1f} m³ esponjados acumulados; "
                      f"error relativo {abs(report.periods[3].deficit_m3 - self.X_M3) / self.X_M3:.1e}")

    def test_without_a_dump_the_capacity_is_zero_with_a_warning(self) -> None:
        """RF-022-20: sin relleno ni escombrera declarados, la capacidad es 0 y hay un aviso con todo el estéril esponjado (RF-022-20)."""
        report = figures.capacity_report(self.waste, self.case.job.column, self.case.job.params, ())
        self.assertEqual([item.code for item in report.findings], ["res.advance_no_capacity"] * 4)
        self.assertEqual([item.capacity_m3 for item in report.periods], [0.0] * 4)

    def test_the_warning_does_not_stop_the_plan_from_being_composed(self) -> None:
        """RF-022-20: el aviso no impide crear: el plan con el déficit se compone igual y el MDT del último periodo lleva la escombrera a la altura declarada."""
        result = compose.compose(self.job, self.calibration)
        last = result.periods[3]
        np.testing.assert_allclose(last.mdt[self.ring], case_data.GROUND + self.heights[3], atol=1e-9, rtol=0)
        self.assertEqual({step.step: step for step in last.steps}["dump"].area_m2, float(self.ring.sum()) * case_data.CELL_M2)


class Ce06FindingsTest(unittest.TestCase):
    """CE-022-06 (T19) y RF-022-21 (T20): una pared vertical y una berma cortada sembradas salen como hallazgos en su lugar; un banco sin berma comunicada y una curva de 6 m sobre un
    relleno salen también; **nada se corrige**."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.clean = adv.stair_case()
        cls.seeded = adv.stair_case()
        cls.seeded.mdt[15, 190] = 1091.0  # una pared vertical de 9 m en una celda de la meseta, delante de la cresta
        cls.seeded.mdt[10:22, 128:132] = 1068.5  # una berma de 3,5 m (a 1.076 m) cortada a 1,5 m en 6 m de largo
        cls.seeded.excavated = cls.seeded.mdt.copy()
        cls.digest = adv.digest(*cls.seeded.arrays())
        cls.found = cls.seeded.run()

    def test_the_rigid_ladder_alone_gives_no_finding(self) -> None:
        """RF-022-19: la escalera rígida pura de la T12 (9 m, 75°, 3,5 m, ancla 1.004 m) no da ningún hallazgo (el control de lo sembrado)."""
        self.assertEqual(self.clean.run(), ())

    def test_the_vertical_wall_and_the_cut_berm_come_out_at_their_place(self) -> None:
        """RF-022-19, CE-022-06: la pared vertical de 9 m en la celda (15, 190) sale como ``wall`` con su lugar en absolutas, su inclinación (86,8°, tan = 18) y su límite (75° + 1°); la berma
        cortada, como ``berm_narrow`` a 1.076 m con el ancho medido (≈ 1,5 m), el esperado (3,5 m), su área y su longitud, dentro del tramo cortado; no sale nada de lo que no se sembró."""
        walls = [item for item in self.found if item.kind == "wall" and item.cell == (15, 190)]
        self.assertEqual(len(walls), 1)
        wall = walls[0]
        self.assertEqual((wall.cells, wall.area_m2), (1, adv.AREA))
        self.assertAlmostEqual(wall.value, math.degrees(math.atan(18.0)), delta=1e-9)
        self.assertEqual(wall.limit, adv.FACE + adv.TOLERANCE)
        self.assertEqual(wall.place, (adv.WEST + 190.5 * adv.CELL, adv.NORTH - 15.5 * adv.CELL))
        narrow = [item for item in self.found if item.kind == "berm_narrow" and item.level_m == 1076.0]
        self.assertEqual(len(narrow), 1)
        berm = narrow[0]
        self.assertEqual(berm.limit, adv.BERM)
        self.assertGreaterEqual(berm.value, 1.5 - adv.CELL)
        self.assertLessEqual(berm.value, 1.5 + adv.CELL)
        top, bottom, left, right = berm.box
        self.assertTrue(10 <= top and bottom <= 22 and 118 <= left and right <= 129, berm.box)
        self.assertGreater(berm.length_m, 4.0)
        self.assertEqual(berm.area_m2, berm.cells * adv.AREA)
        self.assertEqual({item.kind for item in self.found} - {"wall", "berm_narrow"}, set(), "nada más que lo sembrado")

    def test_nothing_is_corrected(self) -> None:
        """RF-022-18, RF-022-19: las comprobaciones no corrigen: las superficies de entrada, con su huella antes y después, son idénticas, y dos llamadas dan los mismos hallazgos."""
        self.assertEqual(adv.digest(*self.seeded.arrays()), self.digest)
        self.assertEqual(self.seeded.run(), self.found)

    def test_a_dig_below_the_final_surface_and_a_rise_without_a_fill_come_out(self) -> None:
        """RF-022-18: una excavación a 66 m con la final a 70 m (4 m por debajo) y un montículo de 3 m sin relleno declarado salen con su área, su volumen y su diferencia máxima; el mismo
        montículo con una escombrera declarada no sale."""
        case = adv.Case()
        case.excavated[5:8, 5:10] = 66.0
        case.mdt[20:25, 30:40] = 103.0
        found = [item for item in case.run() if item.kind in ("dig_outside", "mdt_rises")]  # el borde del montículo es, además, una pared (RF-022-19)
        self.assertEqual([item.kind for item in found], ["dig_outside", "mdt_rises"])
        self.assertEqual((found[0].cells, found[0].max_diff_m), (15, 4.0))
        self.assertAlmostEqual(found[0].volume_m3 or 0.0, 15 * 4.0 * adv.AREA, delta=1e-9)
        self.assertEqual((found[1].cells, found[1].max_diff_m), (50, 3.0))
        layer_declared = np.full(case.mdt.shape, np.nan)
        layer_declared[20:25, 30:40] = 103.0
        case.declared = [layer_declared]
        self.assertEqual([item.kind for item in case.run() if item.kind in ("dig_outside", "mdt_rises")], ["dig_outside"])

    def test_a_bench_without_a_communicated_berm_and_a_turn_on_a_fill_come_out(self) -> None:
        """RF-022-21, D-18: de dos bancos (88 y 76 m) con lo alcanzable solo en el primero sale solo el segundo (su cota, su ``n`` = −2 y sus 800 celdas); una curva de 6 m (≤ 7,5 m de
        revuelta) sobre un relleno sale con su radio, el de revuelta y su longitud sobre relleno (la del arco, a mano); sin pistas, ningún hallazgo de curva."""
        found = acc.find_benches(acc.benches(), acc.reach_of((0, acc.ROWS, 21, 39)))
        self.assertEqual([(item.kind, item.level_m, item.bench, item.cells) for item in found], [("bench_unreached", 76.0, -2, 800)])
        x, y, radius = acc.road()
        curves = acc.run_curves([(x, y, radius)], acc.fill_from_column(25))
        self.assertEqual([item.kind for item in curves], ["curve_on_fill"])
        self.assertEqual((curves[0].value, curves[0].limit), (6.0, acc.TURN))
        self.assertAlmostEqual(curves[0].length_m or 0.0, acc.chord_length(6.0, 180.0), delta=1e-9)
        self.assertEqual(acc.run_curves([], acc.fill_from_column(25)), ())


# --- Las cifras de §7.3 ------------------------------------------------------------------------------------------------------------------------------

BIG_ROWS, BIG_COLS = 500, 800
"""La rejilla de 400.000 celdas de 1 m (40 ha) de RNF-022-01 y RNF-022-02."""
REPEATS = 3
"""Cada medida se repite y vale la mejor: la carga ajena (el paso «hito» corre varias partes a la vez) solo empeora, nunca mejora, un tiempo."""
KERNEL_LIMIT_S = 0.4
"""P-7: el kernel como evaluador, ≤ 400 ms por evaluación con 400.000 celdas y 8 unidades."""
DISTANCE_LIMIT_S = 3.0
"""P-5: la distancia por el recinto de un frente con 400.000 celdas."""
PHASES_LIMIT_S = 5.0
"""RNF-022-01: 20 fases con sus reglas, simplificadas y con sus vértices."""
CALIBRATION_LIMIT_S = 30.0
"""RNF-022-02 (estimado ≈ 10 s la calibración; el plan entero, ≤ 60 s)."""
ADVANCE_LIMIT_S = 10.0
"""RNF-022-03: el MDT de un avance y sus comprobaciones."""


def best_of(work: Any, repeats: int = REPEATS) -> tuple[float, Any]:
    """El menor tiempo (s) de ``repeats`` ejecuciones de ``work()`` y el resultado de la última."""
    best, found = math.inf, None
    for _ in range(repeats):
        started = time.perf_counter()
        found = work()
        best = min(best, time.perf_counter() - started)
    return best, found


class MeasurementsTest(unittest.TestCase):
    """Las cifras medidas de §7.3 con 400.000 celdas y 8 unidades (se anotan en el informe de salida; los techos son los del plan)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.grid = gis_grid.Grid(case_data.ORIGIN_X, case_data.ORIGIN_Y + BIG_ROWS, 1.0, 1.0, BIG_COLS, BIG_ROWS)
        cls.single = case_data.make_multi_case([case_data.FrontSpec("f1", (case_data.rect_phase("A", 2.0, 798.0, 2.0, 498.0),), 100.0)], grid=cls.grid,
                                               production=8e6, tolerance_pct=0.5)
        cls.double = case_data.make_multi_case([case_data.FrontSpec("f1", (case_data.rect_phase("S", 2.0, 798.0, 2.0, 248.0),), 50.0),
                                                case_data.FrontSpec("f2", (case_data.rect_phase("N", 2.0, 798.0, 252.0, 498.0),), 50.0)], grid=cls.grid,
                                               production=8e6, tolerance_pct=0.5)

    def test_the_kernel_as_an_evaluator_costs_less_than_400_ms_per_evaluation(self) -> None:
        """RF-022-12 (P-7): ``V(d)`` con el kernel de la 011 (400.000 celdas, 8 unidades, 1 dominio, pesos precalculados) cuesta ≤ 400 ms por evaluación, así que no hace falta la fórmula
        propia; con la cresta a medio dominio y con toda la ventana excavada (el peor caso). Anotado: crear el evaluador y cada evaluación."""
        started = time.perf_counter()
        evaluator = calibrate.KernelEvaluator(self.single.job, "f1")
        built = time.perf_counter() - started
        timings = {}
        for position in (100.0, 400.0, 790.0):
            seconds, value = best_of(lambda position=position: drain(evaluator.evaluate_steps(position)))
            self.assertGreater(value, 0.0)
            timings[position] = seconds
            self.assertLess(seconds, KERNEL_LIMIT_S, f"V({position}) tardó {seconds:.3f} s")
        REPORT.append(f"kernel como evaluador (400.000 celdas, 8 unidades): crear {built * 1000:.0f} ms; evaluación " + ", ".join(f"{1000 * value:.0f} ms (d = {key:.0f} m)" for key, value in timings.items()))

    def test_the_distance_through_the_enclosure_costs_less_than_3_seconds_per_front(self) -> None:
        """RF-022-10 (P-5): la distancia por el recinto con 16 vecinos de un frente (400.000 celdas, un muro con huecos que obliga a rodear) cuesta ≤ 3 s y cada paso, ≤ 0,2 s (RNF-022-05);
        la distancia con signo del contorno fijado, igual. Anotado: segundos y el paso más largo."""
        domain = np.ones((BIG_ROWS, BIG_COLS), dtype=bool)
        domain[100:400:2, 300] = False
        seeds = np.zeros(domain.shape, dtype=bool)
        seeds[:, 0] = True

        def geodesic() -> tuple[float, Any]:
            longest, last = 0.0, time.perf_counter()
            result = None
            for step in distance.geodesic_steps(domain, seeds, 1.0):
                now = time.perf_counter()
                longest, last, result = max(longest, now - last), time.perf_counter(), step.result
            return longest, result
        seconds, (longest, found) = best_of(geodesic)
        self.assertEqual(int(np.isfinite(found).sum()), int(domain.sum()))
        self.assertLess(seconds, DISTANCE_LIMIT_S)
        self.assertLess(longest, 0.2)
        signed_seconds, signed = best_of(lambda: distance.signed_distance(domain, 1.0))
        self.assertEqual(signed.shape, domain.shape)
        self.assertLess(signed_seconds, DISTANCE_LIMIT_S)
        REPORT.append(f"distancia por el recinto (16 vecinos, 400.000 celdas): {seconds:.2f} s, paso más largo {longest * 1000:.0f} ms; con signo {signed_seconds:.2f} s")

    def test_twenty_phases_on_forty_hectares_cost_less_than_five_seconds(self) -> None:
        """RNF-022-01, RF-022-01, RF-022-06, RF-022-07: 20 fases sobre 40 ha (reglas de la malla, vectorizado, simplificación a 2 m y vértices) en ≤ 5 s en total; con Σ áreas = el recinto,
        0 huecos y 0 solapes. Anotado: lo que cuesta cada parte."""
        box = (0.0, 0.0, *pdata.ENCLOSURE_40HA_SIZE_M)
        parts = vt.box_enclosure(box)
        marks = vt.from_data(pdata.marks_twenty())
        best: dict[str, float] = {}
        total_best = math.inf
        for _ in range(REPEATS):
            job = vt.job_of(marks, box=box, dilation=15.0, extension=3.0, width=15.0, area=1000.0)
            times: dict[str, float] = {}
            started = time.perf_counter()
            assignment = vt.assign(job)
            times["reglas"] = time.perf_counter() - started
            started = time.perf_counter()
            partition, _ = vt.run(assignment, parts)
            times["vectorizado"] = time.perf_counter() - started
            started = time.perf_counter()
            simplified = topo.simplify(topo.build_topology(partition, parts), SIMPLIFY_M)
            times["simplificación"] = time.perf_counter() - started
            started = time.perf_counter()
            numbered = vector.number_vertices(simplified)
            times["vértices"] = time.perf_counter() - started
            if sum(times.values()) < total_best:
                total_best, best = sum(times.values()), times
        vt.check_partition(self, simplified, parts, pdata.ENCLOSURE_40HA_M2)
        self.assertEqual(len(numbered.phases), 20)
        self.assertLess(total_best, PHASES_LIMIT_S)
        REPORT.append(f"20 fases sobre 40 ha: {total_best:.2f} s en total (RNF-022-01 ≤ 5 s): " + ", ".join(f"{name} {value:.2f} s" for name, value in best.items())
                      + f"; vértices {sum(len(phase.vertices) for phase in numbered.phases)}")

    def test_calibrating_four_periods_by_two_fronts_and_composing_the_mdts(self) -> None:
        """RNF-022-02, RNF-022-03, RF-022-12, RF-022-15: calibrar 4 periodos × 2 frentes (dos dominios disjuntos de 400.000 celdas en total, 8 unidades; al 50/50: cada uno la mitad) cuesta
        ≤ 30 s y componer los cuatro MDT de la rejilla entera, ≤ 10 s por avance; cada periodo cae dentro de la tolerancia. Anotado: los dos tiempos."""
        seconds, found = best_of(lambda: fronts.calibrate_plan(self.double.job), repeats=2)
        for code in ("f1", "f2"):
            for number, period in enumerate(("a1", "a2", "a3", "a4"), start=1):
                item = found.result(code, period)
                self.assertLessEqual(abs(item.reached - item.target), 0.005 * item.period_target)
                self.assertAlmostEqual(item.target, 4000000.0 * number, delta=1.0)
        self.assertLess(seconds, CALIBRATION_LIMIT_S)
        composed_seconds, mdts = best_of(lambda: compose.compose(self.double.job, found), repeats=2)
        self.assertEqual(len(mdts.periods), 4)
        self.assertLess(composed_seconds / 4.0, ADVANCE_LIMIT_S)
        REPORT.append(f"calibrar 4 periodos × 2 frentes (400.000 celdas): {seconds:.2f} s; componer los 4 MDT: {composed_seconds:.3f} s ({composed_seconds / 4 * 1000:.0f} ms por avance)")

    def test_the_checks_of_an_advance_cost_less_than_ten_seconds(self) -> None:
        """RNF-022-03, RF-022-18, RF-022-19, RF-022-21: las comprobaciones de un avance (excavación fuera de lugar, MDT que sube, paredes, bermas estrechas, bancos sin berma comunicada y curvas
        de revuelta) sobre 400.000 celdas con la escalera rígida y un montículo sin relleno cuestan ≤ 10 s y cada paso, ≤ 0,2 s. Anotado: segundos y paso más largo."""
        case = adv.stair_case(BIG_ROWS, BIG_COLS)
        case.mdt[300:340, 600:640] = 1105.0
        reachable = np.zeros(case.mdt.shape, dtype=bool)
        reachable[:, :100] = True
        fill = np.zeros(case.mdt.shape, dtype=bool)
        fill[0:60, 20:60] = True
        keys = {**case.keywords(), "reachable": reachable, "roads": [acc.road()], "fill": fill, "turn_radius_m": acc.TURN, "half_width_m": 1.0}
        longest = 0.0
        started = last = time.perf_counter()
        steps = check.check_steps(*case.arguments(), **keys)
        try:
            while True:
                next(steps)
                now = time.perf_counter()
                longest, last = max(longest, now - last), time.perf_counter()
        except StopIteration as done:
            found = done.value
        seconds = time.perf_counter() - started
        self.assertIn("mdt_rises", {item.kind for item in found})
        self.assertIn("curve_on_fill", {item.kind for item in found})
        self.assertLess(seconds, ADVANCE_LIMIT_S)
        self.assertLess(longest, 0.2)
        REPORT.append(f"comprobaciones de un avance (400.000 celdas): {seconds:.3f} s, paso más largo {longest * 1000:.1f} ms, {len(found)} hallazgos")


if __name__ == "__main__":
    unittest.main()
