# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que dibuja la vista previa del plan en la Vista 3D, sin dibujar (spec 022, T38; HU-022-4; RF-022-18, RF-022-19, RF-022-29; UI-12, UI-31; plan 022 §5.5; ADR-0034).

``reserves.plan_preview`` es la función de dominio pura que arma **lo que se dibuja** (puntos, líneas y rótulos en coordenadas absolutas float64; ``bl.draw.plan`` los pasa a locales y arma los lotes): **no
escribe nada** en el proyecto **ni calcula nada de minería** (lo que dibuja lo dejaron la preparación y «Calcular»). Dos niveles:

- **Sin proyecto** (``AdvancesPureTest``, ``PhasesPureTest``): con el caso de ``advance_case`` (frentes por azimut y por distancia sobre una capa horizontal) y con las cinco marcas y la capa dibujada de
  ``plan_data``. Lo que se comprueba, **a mano**: la línea o el punto de **arranque** de cada frente, la **flecha del azimut** hacia donde avanza la excavación (desde el norte, en sentido horario), el
  contorno de cada **dominio**, el contorno de cada **avance** por frente y periodo con su **color por periodo** y su **fecha de fin**, las marcas y las fases con su color por orden y los **hallazgos con su lugar**.
- **Con proyecto** (``ProjectTest``, sobre el de la cantera de ``milestone_advance_steps``): lo preparado y lo calculado de verdad y que **la huella de toda la carpeta del proyecto es la de antes**.
"""

from __future__ import annotations

import datetime
import math
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from tests.support import advance_case as ac
from tests.support import phases_project as pp
from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.unit.reserves import milestone_advance_prepare as prep
from tests.unit.reserves import milestone_advance_steps as steps

plan_preview = import_geoblender("reserves.plan_preview")
advance_fronts = import_geoblender("reserves.advance_fronts")
advance_layer = import_geoblender("reserves.advance_layer")
advance_run = import_geoblender("reserves.advance_run")
phases_store = import_geoblender("reserves.phases_store")
phases_model = import_geoblender("reserves.phases_model")
phases_check = import_geoblender("reserves.phases_check")
plan_model = import_geoblender("reserves.plan_model")
polygons = import_geoblender("reserves.polygons")

SOUTH = ac.rect_phase("S", 10.0, 110.0, 10.0, 60.0)
NORTH = ac.rect_phase("N", 10.0, 110.0, 60.0, 110.0)
SQRT_HALF = math.sqrt(0.5)
UNIT_VECTORS = {0.0: (0.0, 1.0), 45.0: (SQRT_HALF, SQRT_HALF), 90.0: (1.0, 0.0), 135.0: (SQRT_HALF, -SQRT_HALF), 180.0: (0.0, -1.0), 225.0: (-SQRT_HALF, -SQRT_HALF), 270.0: (-1.0, 0.0),
                315.0: (-SQRT_HALF, SQRT_HALF)}
"""Hacia dónde apunta un azimut, **a mano**: desde el norte (el eje y) y en sentido horario (90° es el este)."""


def two_fronts(**options: Any) -> Any:
    options.setdefault("tolerance_pct", 0.01)
    return ac.make_multi_case([ac.FrontSpec("f1", (SOUTH,), 50.0), ac.FrontSpec("f2", (NORTH,), 50.0)], **options)


def outcome_of(calibration: Any, findings: tuple[Any, ...] = ()) -> Any:
    return plan_model.AdvanceOutcome(calibration.plan, "t", calibration.dates, calibration.results, findings=(*calibration.findings, *findings))


def calculation_of(case: Any, findings: tuple[Any, ...] = ()) -> Any:
    """Un cálculo de verdad sobre el caso (la calibración del motor), con la forma de ``AdvanceCalculation`` que lee la vista previa."""
    calibration = advance_fronts.calibrate_plan(case.job)
    outcome = outcome_of(calibration, findings)
    return SimpleNamespace(outcome=outcome, calibration=calibration, findings=outcome.findings, reason=None, creatable=True, reason_text=lambda language="es": "")


def signed_area(rings: Any) -> float:
    """El área neta de los anillos de un contorno (el exterior antihorario suma; los huecos, horarios, restan)."""
    return float(sum(pdata.area_of(np.asarray(ring, dtype=np.float64)) for ring in rings))


def local(points: Any) -> np.ndarray:
    return np.asarray(points, dtype=np.float64) - np.array([ac.ORIGIN_X, ac.ORIGIN_Y])


class AdvancesPureTest(unittest.TestCase):
    """RF-022-18, RF-022-19, UI-12, UI-31: la vista previa de los avances de un plan, sin proyecto."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = two_fronts()
        cls.calculation = calculation_of(cls.case)
        cls.found = plan_preview.advances_preview(cls.case.job, cls.calculation)

    def test_a_each_front_has_its_start_its_arrow_and_its_domain_before_calculating(self) -> None:
        """RF-022-18, UI-12: antes de calcular, de cada frente salen su **línea de arranque** (la geometría de lo leído, tal cual), su **flecha** (desde el medio de la línea, hacia donde avanza la excavación,
        con un largo de la cuarta parte del lado mayor de su dominio: 100 m → 25 m) y el contorno de su **dominio** (los anillos de sus fases); sin contornos, sin cálculo."""
        found = plan_preview.advances_preview(self.case.job)
        self.assertEqual([item.code for item in found.fronts], ["f1", "f2"])
        self.assertEqual((found.contours, found.calculated, found.findings), ((), False, ()))
        south, north = found.fronts
        np.testing.assert_array_equal(south.start, ac.absolute(np.array([[10.0, 10.0], [10.0, 60.0]])))
        np.testing.assert_array_equal(north.start, ac.absolute(np.array([[10.0, 60.0], [10.0, 110.0]])))
        self.assertEqual((south.name, south.mode, south.azimuth_deg), ("F1", "azimuth", 90.0))
        self.assertEqual(south.arrow_length_m, 25.0)
        np.testing.assert_allclose(south.arrow_from, ac.absolute(np.array([10.0, 35.0])), atol=1e-9)
        np.testing.assert_allclose(north.arrow_from, ac.absolute(np.array([10.0, 85.0])), atol=1e-9)
        np.testing.assert_allclose(np.subtract(south.arrow_tip, south.arrow_from), (25.0, 0.0), atol=1e-9)
        self.assertEqual(len(south.domain), 1)
        np.testing.assert_array_equal(south.domain[0], ac.absolute(pdata.rect_ring(10.0, 10.0, 110.0, 60.0)))
        np.testing.assert_array_equal(north.domain[0], ac.absolute(pdata.rect_ring(10.0, 60.0, 110.0, 110.0)))
        self.assertEqual(south.phases, ("S",))

    def test_b_the_arrow_points_where_the_excavation_advances_from_the_north_clockwise(self) -> None:
        """RF-022-18, UI-12: el azimut de avance se mide **desde el norte y en sentido horario** (90° es el este, 180° el sur): la punta de la flecha está a ``largo`` metros del arranque en esa
        dirección, a mano para los ocho rumbos."""
        for azimuth, (east, north) in UNIT_VECTORS.items():
            with self.subTest(azimuth=azimuth):
                case = ac.make_multi_case([ac.FrontSpec("f1", (SOUTH,), 100.0, "azimuth", azimuth)])
                (front,) = plan_preview.advances_preview(case.job).fronts
                step = np.subtract(front.arrow_tip, front.arrow_from)
                np.testing.assert_allclose(step, (east * 25.0, north * 25.0), atol=1e-9)
                self.assertAlmostEqual(math.hypot(*step), front.arrow_length_m, places=9)

    def test_c_a_front_by_distance_has_its_start_and_no_arrow(self) -> None:
        """RF-022-18: un frente por **distancia** no tiene azimut: sale su punto de arranque (un punto, no una línea) y ninguna flecha."""
        spec = ac.FrontSpec("f1", (ac.rect_phase("A", 10.0, 110.0, 10.0, 110.0),), 100.0, "distance", None, ((12.0, 12.0),))
        case = ac.make_multi_case([spec])
        (front,) = plan_preview.advances_preview(case.job).fronts
        self.assertEqual((front.mode, front.azimuth_deg, front.arrow_tip, front.arrow_from), ("distance", None, None, None))
        self.assertEqual(front.start.shape, (1, 2))
        self.assertTrue(front.start_is_point)
        np.testing.assert_array_equal(front.start[0], ac.absolute(np.array([12.0, 12.0])))

    def test_d_the_data_is_float64_absolute_and_read_only(self) -> None:
        """ADR-0005: lo que sale son coordenadas absolutas float64 de solo lectura (el dibujo las pasa a locales antes del float32); la preparación del proyecto no se toca."""
        for front in self.found.fronts:
            for array in (front.start, *front.domain):
                self.assertEqual(array.dtype, np.float64)
                self.assertFalse(array.flags.writeable)
            self.assertGreater(front.start[0, 0], 4.0e5)  # absolutas (UTM), no locales
        for contour in self.found.contours:
            for ring in contour.rings:
                self.assertEqual(ring.dtype, np.float64)
                self.assertFalse(ring.flags.writeable)

    def test_e_after_calculating_each_front_and_period_has_its_contour_with_its_colour_and_its_date(self) -> None:
        """RF-022-18, UI-31: tras calcular, el contorno de cada frente y periodo (los que excavan) lleva el **orden de su periodo** (su color) y su **fecha de fin** (inicio + 365,25 días por año, a mano:
        un periodo de un año desde 2027-01-01 acaba el 2028-01-01), con la posición, lo alcanzado y el objetivo del cálculo; su borde este está donde la cara de la cresta del frente toca el suelo (a mano: la altura de la cota de referencia sobre él entre la tangente de la cara)."""
        found = self.found
        self.assertTrue(found.calculated)
        pairs = [(item.front, item.period) for item in found.contours]
        self.assertEqual(pairs, [(front, period) for front in ("f1", "f2") for period in ("a1", "a2", "a3", "a4")])
        ends = [pdata.end_date_by_hand(datetime.date(2027, 1, 1), float(number), 365.25) for number in range(1, 5)]
        for item in found.contours:
            with self.subTest(front=item.front, period=item.period):
                index = int(item.period[1:]) - 1
                self.assertEqual(item.rank, index)
                self.assertEqual(item.end_date, ends[index])
                self.assertEqual(item.period_name, f"A{index + 1}")
                result = self.calculation.calibration.result(item.front, item.period)
                self.assertEqual((item.position_m, item.reached, item.target, item.fixed), (result.position_m, result.reached, result.target, False))
                east = max(float(ring[:, 0].max()) for ring in item.rings) - ac.ORIGIN_X
                behind = (ac.Z_REF - ac.GROUND) / math.tan(math.radians(ac.PROFILE.face_deg))  # la cara de la cresta (a la cota de referencia) llega al suelo tantos metros detrás de ella
                self.assertAlmostEqual(east, 10.0 + item.position_m - behind, delta=ac.STEP_M + 1e-9, msg="el borde este de lo excavado es donde la cara de la cresta toca el suelo")
        self.assertEqual([item.rank for item in found.periods], [0, 1, 2, 3])
        self.assertEqual([item.end_date for item in found.periods], ends)

    def test_f_what_is_dug_only_grows_and_stays_inside_its_domain(self) -> None:
        """RF-022-18: el contorno es lo excavado **acumulado**: su área neta crece de un periodo al siguiente y cada contorno cae dentro de la caja de su dominio."""
        for code, (y_low, y_high) in (("f1", (10.0, 60.0)), ("f2", (60.0, 110.0))):
            areas = []
            for item in (c for c in self.found.contours if c.front == code):
                areas.append(signed_area(item.rings))
                box = local(np.concatenate(item.rings))
                self.assertGreaterEqual(float(box[:, 1].min()), y_low - 1e-9)
                self.assertLessEqual(float(box[:, 1].max()), y_high + 1e-9)
                self.assertGreaterEqual(float(box[:, 0].min()), 10.0 - 1e-9)
            self.assertEqual(areas, sorted(areas))
            self.assertLess(areas[0], areas[-1])

    def test_g_the_contours_are_the_ones_the_layer_of_create_writes(self) -> None:
        """RF-022-18: los contornos de la vista previa son **los mismos** que escribe «Crear» en ``res_pad_`` (``advance_layer.contour_rows``): mismos vértices, abiertos en lugar de cerrados."""
        rows = advance_layer.contour_rows(self.case.job, self.calculation.calibration, self.calculation.outcome)
        self.assertEqual(len(rows), len(self.found.contours))
        for row, item in zip(rows, self.found.contours, strict=True):
            self.assertEqual((row.front, row.period), (item.front, item.period))
            self.assertEqual(len(row.lines), len(item.rings))
            for closed, ring in zip(row.lines, item.rings, strict=True):
                np.testing.assert_array_equal(closed[:-1], ring)
                np.testing.assert_array_equal(closed[0], closed[-1])

    def test_h_the_label_of_a_contour_sits_on_its_outline(self) -> None:
        """UI-31: el rótulo de cada contorno (frente, periodo y fecha de fin) se ancla en un vértice de su borde, para que el nombre quede junto a la línea que nombra."""
        for item in self.found.contours:
            vertices = np.concatenate(item.rings)
            self.assertTrue(bool(np.any(np.all(vertices == np.asarray(item.anchor), axis=1))), (item.front, item.period))

    def test_i_a_fixed_contour_says_so(self) -> None:
        """RF-022-18: un avance fijado a mano sale marcado «fijado» (es el del cálculo, no se mueve)."""
        case = ac.make_multi_case([ac.FrontSpec("f1", (ac.rect_phase("A", 10.0, 110.0, 10.0, 110.0),), 100.0)], years=(1.0, 1.0), tolerance_pct=0.01,
                                  fixed=(ac.fixed_rect("f1", "a1", 10.0, 40.0, 10.0, 110.0),))
        found = plan_preview.advances_preview(case.job, calculation_of(case))
        self.assertEqual([(item.period, item.fixed) for item in found.contours], [("a1", True), ("a2", False)])

    def test_j_the_findings_come_with_their_place_and_their_text_in_both_languages(self) -> None:
        """RF-022-19, UI-09: cada hallazgo del cálculo sale en **su lugar** (el que encuadra «Ir a»), con su texto en el idioma pedido y su periodo y frente; uno sin lugar sale sin él."""
        wall = plan_model.AdvanceFinding("res.advance_wall", "a2", "f1", (ac.ORIGIN_X + 40.0, ac.ORIGIN_Y + 30.0), values={"advance": "a2", "place": "(x, y)", "value": 87.2, "face": 60.0})
        none = plan_model.AdvanceFinding("res.advance_no_restored", "a1", values={"value": "—"})
        calculation = calculation_of(self.case, (wall, none))
        spanish = plan_preview.advances_preview(self.case.job, calculation, language="es")
        english = plan_preview.advances_preview(self.case.job, calculation, language="en")
        placed = [item for item in spanish.findings if item.place is not None]
        self.assertEqual([(item.code, item.period, item.front, item.place) for item in placed], [("res.advance_wall", "a2", "f1", (ac.ORIGIN_X + 40.0, ac.ORIGIN_Y + 30.0))])
        self.assertEqual(len(spanish.findings), len(calculation.findings))
        self.assertIn("una pared", placed[0].text)
        self.assertIn("a wall", next(item for item in english.findings if item.place is not None).text)
        self.assertEqual(next(item for item in spanish.findings if item.code == "res.advance_no_restored").place, None)

    def test_k_what_calculating_refused_is_the_reason_and_draws_no_contour(self) -> None:
        """RF-022-18, UI-09: un cálculo rechazado (sin resultado) no da contornos y trae su causa para quien la lea; el arranque, la flecha y el dominio siguen."""
        refused = SimpleNamespace(outcome=None, calibration=None, findings=(), reason=object(), creatable=False, reason_text=lambda language="es": f"No llega ({language})")
        found = plan_preview.advances_preview(self.case.job, refused, language="es")
        self.assertEqual((found.contours, found.periods, found.calculated, found.reason), ((), (), True, "No llega (es)"))
        self.assertEqual(len(found.fronts), 2)

    def test_l_the_steps_give_the_same_and_can_be_closed_anywhere(self) -> None:
        """RF-022-29: ``advances_preview_steps`` troceado (un paso por frente y periodo) da lo mismo que de una vez y cerrarlo a mitad no deja nada (es un generador sin efectos)."""
        work = plan_preview.advances_preview_steps(self.case.job, self.calculation)
        count = 0
        while True:
            try:
                next(work)
                count += 1
            except StopIteration as done:
                again = done.value
                break
        self.assertGreaterEqual(count, 8)
        self.assertEqual([(item.front, item.period) for item in again.contours], [(item.front, item.period) for item in self.found.contours])
        half = plan_preview.advances_preview_steps(self.case.job, self.calculation)
        next(half)
        half.close()


def phase_marks(shift: tuple[float, float] = (ac.ORIGIN_X, ac.ORIGIN_Y)) -> tuple[Any, ...]:
    """Las cinco marcas de CE-022-01 como ``PhaseMark`` absolutas."""
    return tuple(phases_model.PhaseMark(item.name, item.order, item.role, item.counts, item.rest, item.kind, tuple(part + np.asarray(shift) for part in item.parts)) for item in pdata.marks_five())


def prepared_of(job: Any, enclosure_ring: np.ndarray, *, mode: str = "rules", drawn: tuple[Any, ...] = (), rules: Any = None) -> Any:
    rules = rules or phases_model.PhaseRules(dilation_m=10.0, extension_m=10.0, min_width_m=5.0, min_area_m2=100.0, simplify_m=2.0, step_m=2.0)
    request = phases_store.PhasesRequest("fases", "Marcas", "nombre", mode=mode)
    return phases_store.PreparedPhases(request, None, job, drawn, (polygons.Polygon(1, "recinto", (enclosure_ring,)),), "Recinto", rules, 2.0, 0.01, {}, {}, 25830)


def rules_prepared(marks: Any = None, **rules: Any) -> Any:
    shift = np.array([ac.ORIGIN_X, ac.ORIGIN_Y])
    ring = pdata.enclosure_200() + shift
    marks = phase_marks() if marks is None else marks
    given = phases_model.PhaseRules(**{"dilation_m": 10.0, "extension_m": 10.0, "min_width_m": 5.0, "min_area_m2": 100.0, "simplify_m": 2.0, "step_m": 2.0, **rules})
    job = phases_model.PhasesJob("fases", "Marcas", (polygons.Polygon(1, "recinto", (ring,)),), tuple(marks), given, 2.0)
    return prepared_of(job, ring, rules=given)


class PhasesPureTest(unittest.TestCase):
    """RF-022-19, UI-12, UI-31: la vista previa de las fases, sin proyecto."""

    def test_a_before_calculating_the_enclosure_and_the_marks_with_their_colour_by_order(self) -> None:
        """UI-12, UI-31: antes de calcular salen el contorno del **recinto** y **cada marca** (polígono, línea o punto, con su nombre y su orden de prioridad) con el **color de su orden**: el de la
        marca de menor orden es el primero; ninguna fase ni hallazgo."""
        found = plan_preview.phases_preview(rules_prepared())
        self.assertEqual((found.calculated, found.phases, found.findings, found.mode), (False, (), (), "rules"))
        self.assertEqual(len(found.enclosure), 1)
        np.testing.assert_array_equal(found.enclosure[0], pdata.enclosure_200() + np.array([ac.ORIGIN_X, ac.ORIGIN_Y]))
        self.assertEqual([(item.name, item.kind, item.priority, item.rank) for item in found.marks],
                         [("F1", "polygon", 1, 0), ("F2", "polygon", 2, 1), ("F3", "polygon", 3, 2), ("F4", "polygon", 4, 3), ("Resto", "point", 5, 4)])
        np.testing.assert_array_equal(found.marks[0].parts[0], ac.absolute(pdata.rect_ring(10.0, 10.0, 70.0, 70.0)))
        self.assertEqual(found.marks[4].parts[0].shape, (1, 2))
        self.assertEqual([item.rest for item in found.marks], [False, False, False, False, True])

    def test_b_the_rank_follows_the_priority_and_not_the_position_in_the_layer(self) -> None:
        """UI-31: el color sale del **orden de prioridad** (menor primero; a igual orden, por nombre) y no del lugar de la marca en la capa: dos marcas en el orden inverso salen con los mismos colores."""
        marks = tuple(reversed(phase_marks()))
        found = plan_preview.phases_preview(rules_prepared(marks))
        self.assertEqual({item.name: item.rank for item in found.marks}, {"F1": 0, "F2": 1, "F3": 2, "F4": 3, "Resto": 4})

    def test_c_after_calculating_each_phase_has_its_outline_and_the_areas_add_up_to_the_enclosure(self) -> None:
        """RF-022-19, UI-31: tras calcular salen **las fases resultantes** (su contorno, con el mismo color que su marca) y suman el recinto (40.000 m², ≤ 10⁻⁹ relativo: simplificadas a 2 m
        con marcas alineadas a la malla); las marcas siguen."""
        prepared = rules_prepared()
        calculation = phases_store.calculate(prepared)
        found = plan_preview.phases_preview(prepared, calculation)
        self.assertTrue(found.calculated)
        self.assertEqual([item.name for item in found.phases], ["F1", "F2", "F3", "F4", "Resto"])
        self.assertEqual([item.rank for item in found.phases], [0, 1, 2, 3, 4])
        self.assertEqual(len(found.marks), 5)
        total = math.fsum(signed_area(item.parts) for item in found.phases)
        self.assertAlmostEqual(total / 40000.0, 1.0, delta=1e-9)
        for item in found.phases:
            self.assertEqual(item.area_m2, next(line.area_m2 for line in calculation.phases if line.name == item.name))
            self.assertAlmostEqual(signed_area(item.parts), item.area_m2, delta=1e-6)
        self.assertEqual(found.enclosure_area_m2, calculation.enclosure_area_m2)

    def test_d_what_cannot_be_assigned_is_a_finding_with_its_place_and_there_is_no_partition(self) -> None:
        """RF-022-19, UI-09: sin fase de «resto» y sin ampliar nada, lo que no es de ninguna fase es un hallazgo que **no deja crear la partición**: sale **en su lugar** (el que encuadra «Ir a») con su
        texto; no hay fases que dibujar, y las marcas y el recinto siguen."""
        marks = tuple(item for item in phase_marks() if not item.rest)
        prepared = rules_prepared(marks, dilation_m=0.0, extension_m=0.0)
        calculation = phases_store.calculate(prepared)
        self.assertIsNone(calculation.partition)
        found = plan_preview.phases_preview(prepared, calculation, language="es")
        self.assertTrue(found.calculated)
        self.assertEqual(found.phases, ())
        blocking = [item for item in found.findings if item.severity == "error"]
        self.assertTrue(blocking)
        for item in blocking:
            self.assertEqual(item.code, "res.phase_unassigned")
            self.assertIsNotNone(item.place)
            self.assertIn("no son de ninguna fase", item.text)
        self.assertEqual(len(found.findings), len(calculation.findings))
        self.assertEqual(len(found.marks), 4)

    def test_e_checking_a_drawn_layer_shows_its_phases_and_the_gaps_and_overlaps_in_place(self) -> None:
        """RF-022-19: comprobar una capa dibujada (no hay partición) dibuja **las fases de la capa** con su orden y **cada hueco y cada solape en su lugar**, sin ninguna fase calculada."""
        shift = np.array([ac.ORIGIN_X, ac.ORIGIN_Y])
        layer = pdata.drawn_layer()
        drawn = tuple(phases_check.DrawnPhase(phases_model.PhaseSpec(item.name, number), ((item.ring + shift,),), item.area_field_m2) for number, item in enumerate(layer.phases, start=1))
        ring = pdata.enclosure_200() + shift
        prepared = prepared_of(None, ring, mode="check", drawn=drawn)
        calculation = phases_store.calculate(prepared)
        found = plan_preview.phases_preview(prepared, calculation)
        self.assertEqual([(item.name, item.rank) for item in found.marks], [("A", 0), ("B", 1), ("C", 2), ("D", 3)])
        self.assertEqual(found.phases, ())
        codes = {item.code for item in found.findings}
        self.assertTrue({"res.phase_gap", "res.phase_overlap"} <= codes, codes)
        for item in found.findings:
            if item.code in ("res.phase_gap", "res.phase_overlap"):
                self.assertIsNotNone(item.place)
                x, y = local(item.place)
                self.assertTrue(0.0 <= x <= 200.0 and 0.0 <= y <= 200.0)


class ProjectTest(steps.StepsCase):
    """RF-022-29, UI-12: con el proyecto de la cantera, lo preparado y lo calculado **de verdad** (sin escribir nada: la huella de la carpeta del proyecto es la de antes)."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        probe = cls("test_the_preview_of_a_prepared_plan_is_made_of_what_was_read_and_writes_nothing")
        cls.plan = probe.store(probe.make_plan(fronts=2, restore_lag_m=5.0))
        cls.prepared_plan = probe.prepare(cls.plan, contours="gis_fea_av_contornos")
        cls.keep = steps.tempfile.TemporaryDirectory(prefix="gbp-")
        cls.addClassCleanup(cls.keep.cleanup)
        cls.calculation = advance_run.advance_calculate(cls.prepared_plan, directory=Path(cls.keep.name))
        cls.addClassCleanup(cls.calculation.discard)
        cls.digest = pp.project_digest(cls.root)

    def assert_untouched(self) -> None:
        self.assertEqual(pp.project_digest(self.root), self.digest, "la vista previa no escribe nada en el proyecto")

    def test_the_preview_of_a_prepared_plan_is_made_of_what_was_read_and_writes_nothing(self) -> None:
        """RF-022-18, RF-022-29: preparado el plan (sin calcular) salen las líneas de arranque **leídas del proyecto** (las de la capa de arranque, tal cual), la flecha de cada frente (90°: hacia el este)
        y su dominio (las fases A y B de la partición); nada se escribe."""
        found = plan_preview.advances_preview(self.prepared_plan)
        self.assertEqual([(item.code, item.name, item.phases) for item in found.fronts], [("f1", "F1", ("A",)), ("f2", "F2", ("B",))])
        first, second = (np.asarray(item.start) for item in found.fronts)
        np.testing.assert_array_equal(first, pp.absolute(np.array([[10.0, 10.0], [10.0, 110.0]])))
        np.testing.assert_array_equal(second, pp.absolute(np.array([[110.0, 10.0], [110.0, 110.0]])))
        for item in found.fronts:
            np.testing.assert_allclose(np.subtract(item.arrow_tip, item.arrow_from), (item.arrow_length_m, 0.0), atol=1e-9)
        self.assertEqual((found.contours, found.calculated), ((), False))
        self.assertEqual(len(found.fronts[0].domain), 1)
        self.assert_untouched()

    def test_the_preview_of_a_calculation_has_the_contours_and_the_findings_of_the_real_one(self) -> None:
        """RF-022-18, RF-022-19, RF-022-29: tras calcular de verdad (4 periodos × 2 frentes con relleno, escombrera, restauración y un contorno fijado de F1 en A2) sale un contorno por frente y periodo
        **con el color de su periodo y su fecha de fin** (las del cálculo) y **cada hallazgo del cálculo** (los de la comprobación de cada avance y los de capacidad), sin escribir nada."""
        found = plan_preview.advances_preview(self.prepared_plan, self.calculation)
        outcome = self.calculation.outcome
        self.assertTrue(found.calculated)
        self.assertEqual([(item.front, item.period) for item in found.contours],
                         [(row.front, row.period) for row in advance_layer.contour_rows(self.prepared_plan.job, self.calculation.calibration, outcome)])
        by_period = {item.period: item for item in outcome.dates}
        for item in found.contours:
            self.assertEqual(item.end_date, by_period[item.period].end)
            self.assertEqual(item.rank, ["a1", "a2", "a3", "a4"].index(item.period))
        fixed = [item for item in found.contours if item.fixed]
        self.assertEqual([(item.front, item.period) for item in fixed], [("f1", "a2")])
        self.assertEqual(len(found.findings), len(outcome.findings))
        self.assertEqual([item.code for item in found.findings], [item.code for item in outcome.findings])
        placed = [item for item in found.findings if item.place is not None]
        self.assertTrue(placed)
        for item, original in zip(found.findings, outcome.findings, strict=True):
            self.assertEqual(item.place, original.place)
        self.assert_untouched()

    def test_the_preview_of_the_drawn_phases_of_the_project(self) -> None:
        """RF-022-19, RF-022-29: con la capa de fases dibujada del proyecto (modo «reparar»), preparada y calculada de verdad, salen el recinto, las fases dibujadas (A, B y C) y las que resultan, y
        la partición del proyecto no se toca."""
        request = phases_store.PhasesRequest(code=prep.PARTITION, layer="gis_fea_av_fases", name_field="nombre", order_field="orden", role_field="papel", counts_field="cuenta",
                                             rest_field="resto", area_field="nota", enclosure_layer="gis_fea_av_recinto", mode="repair")
        prepared = phases_store.prepare_phases(self.project, request, version=self.v1.code)
        calculation = phases_store.calculate(prepared)
        found = plan_preview.phases_preview(prepared, calculation)
        self.assertEqual([item.name for item in found.marks], ["A", "B", "C"])
        self.assertEqual([item.name for item in found.phases], ["A", "B", "C"])
        self.assertEqual(len(found.enclosure), 1)
        self.assertAlmostEqual(math.fsum(signed_area(item.parts) for item in found.phases), 300.0 * 100.0, delta=1e-6)
        self.assert_untouched()


class ExtentTest(unittest.TestCase):
    """La caja de lo que dibuja la vista previa, para encuadrar la vista (spec 022, T62; M-2; UI-12)."""

    @staticmethod
    def ring(*points: tuple[float, float]) -> np.ndarray:
        return np.array(points, dtype=np.float64)

    def test_the_extent_of_a_phases_preview_covers_the_enclosure_the_marks_and_the_phases(self) -> None:
        """RF-022-18, UI-12 (M-2): ``plan_preview.extent`` da la caja ``(xmin, ymin, xmax, ymax)`` **absoluta** de lo que se previsualiza —el recinto, cada marca (polígono, línea o punto) y cada fase
        calculada—, para que la vista se acerque a ello al activar la vista previa; con solo marcas (antes de calcular), la de las marcas."""
        enclosure = (self.ring((700_010.0, 4_400_010.0), (700_310.0, 4_400_010.0), (700_310.0, 4_400_110.0), (700_010.0, 4_400_110.0)),)
        marks = (plan_preview.PreviewShape("A", "polygon", 0, 1, (self.ring((700_020.0, 4_400_020.0), (700_060.0, 4_400_020.0), (700_060.0, 4_400_060.0)),), True, False, None),
                 plan_preview.PreviewShape("P", "point", 1, 2, (self.ring((700_400.0, 4_400_200.0)),), True, False, None),
                 plan_preview.PreviewShape("L", "line", 2, 3, (self.ring((700_005.0, 4_399_990.0), (700_100.0, 4_400_000.0)),), True, False, None))
        found = plan_preview.PhasesPreview("rules", "phs_001", enclosure, 30_000.0, marks, (), (), False, "Fases")
        self.assertEqual(plan_preview.extent(found), (700_005.0, 4_399_990.0, 700_400.0, 4_400_200.0))
        only_marks = plan_preview.PhasesPreview("rules", "phs_001", (), None, marks[:1], (), (), False, "")
        self.assertEqual(plan_preview.extent(only_marks), (700_020.0, 4_400_020.0, 700_060.0, 4_400_060.0))
        nothing = plan_preview.PhasesPreview("rules", "phs_001", (), None, (), (), (), False, "")
        self.assertIsNone(plan_preview.extent(nothing), "sin nada que dibujar, ninguna caja")

    def test_the_extent_of_an_advances_preview_covers_the_starts_the_domains_and_the_contours(self) -> None:
        """RF-022-19, UI-12 (M-2): la de los avances cubre el arranque de cada frente, el contorno de su dominio y, calculados, los contornos de los avances."""
        front = plan_preview.PreviewFront("f1", "F1", 0, "azimuth", 90.0, self.ring((700_010.0, 4_400_010.0), (700_010.0, 4_400_110.0)), (700_010.0, 4_400_060.0), 10.0,
                                          (self.ring((700_010.0, 4_400_010.0), (700_110.0, 4_400_010.0), (700_110.0, 4_400_110.0)),), ("A",), None)
        contour = plan_preview.PreviewContour("f1", "F1", "a1", "A1", 0, datetime.date(2027, 1, 1), datetime.date(2028, 1, 1), 1.0, 27.0, 1.0, 1.0, 0.0, "t", False,
                                              (self.ring((700_010.0, 4_400_010.0), (700_150.0, 4_400_010.0), (700_150.0, 4_400_120.0)),), (700_150.0, 4_400_010.0))
        found = plan_preview.AdvancesPreview("pl01", "Plan", "t", (front,), (), (contour,), (), True, "")
        self.assertEqual(plan_preview.extent(found), (700_010.0, 4_400_010.0, 700_150.0, 4_400_120.0))
        before = plan_preview.AdvancesPreview("pl01", "Plan", "t", (front,), (), (), (), False, "")
        self.assertEqual(plan_preview.extent(before), (700_010.0, 4_400_010.0, 700_110.0, 4_400_110.0))


if __name__ == "__main__":
    unittest.main()
