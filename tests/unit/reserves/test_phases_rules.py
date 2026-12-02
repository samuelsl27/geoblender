# SPDX-License-Identifier: GPL-3.0-or-later
"""Las reglas de las fases en la malla (spec 022, T05; HU-022-1; RF-022-01, RF-022-02, RF-022-03; plan 022 §5.4 A1 pasos 1 a 5 y §2.1).

Cada regla contra su **oráculo a mano** sobre una malla de 20 × 20 celdas (paso de 1 m, el recinto de 14 × 14 m en el centro y 3 celdas de ventana por lado), a coordenadas
absolutas de UTM (float64): la máscara del recinto (fracción de la celda dentro ≥ 0,5), las marcas (polígono, punto y línea) con la prioridad en un solape (gana el menor
orden), la dilatación (``hand_dilate`` de ``tests.support.plan_data``), la extensión hasta el límite (``hand_nearest_label`` y la distancia al borde a mano) y el papel «resto»
(sin él, lo no asignado es un hallazgo con su área y su lugar y no se crea la partición); además, las marcas fuera del recinto o sin celdas, las dos fases «resto»
(rechazo), el determinismo bit a bit, cerrar el generador a mitad y que la capa de marcas no cambia.
"""

from __future__ import annotations

import hashlib
import time
import unittest
from typing import Any

import numpy as np

from tests.support import plan_data as pdata
from tests.support.package import import_geoblender

model = import_geoblender("reserves.phases_model")
rules = import_geoblender("reserves.phases_rules")
polygons = import_geoblender("reserves.polygons")
messages = import_geoblender("reserves.messages")
progress_mod = import_geoblender("core.project.model")

X0, Y0 = 500000.0, 4400000.0
"""El origen absoluto de las coordenadas de prueba (UTM: float64)."""
ENCLOSURE = (3.0, 3.0, 17.0, 17.0)
"""El recinto de 14 × 14 m, en locales."""


def ring(x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    """Un rectángulo ``[x0, x1] × [y0, y1]`` **local** como anillo absoluto."""
    return pdata.rect_ring(x0, y0, x1, y1) + np.array([X0, Y0])


def enclosure(box: tuple[float, float, float, float] = ENCLOSURE) -> tuple[Any, ...]:
    return (polygons.Polygon(1, "recinto", (ring(*box),)),)


def poly(name: str, order: int, box: tuple[float, float, float, float], **flags: Any) -> Any:
    return model.PhaseMark(name, order, kind="polygon", parts=(ring(*box),), **flags)


def point(name: str, order: int, x: float, y: float, **flags: Any) -> Any:
    return model.PhaseMark(name, order, kind="point", parts=(np.array([[X0 + x, Y0 + y]]),), **flags)


def line(name: str, order: int, pts: list[tuple[float, float]], **flags: Any) -> Any:
    return model.PhaseMark(name, order, kind="line", parts=(np.array(pts) + np.array([X0, Y0]),), **flags)


def rest(name: str = "Resto", order: int = 99) -> Any:
    """La fase «resto» sin marca: solo recibe lo que no asigna ninguna regla."""
    return model.PhaseMark(name, order, rest=True)


def make_job(marks: list[Any], *, dilation: float = 0.0, extension: float = 0.0, box: tuple[float, float, float, float] = ENCLOSURE,
             step: float = 1.0) -> Any:
    reglas = model.PhaseRules(dilation_m=dilation, extension_m=extension, min_width_m=1.0, min_area_m2=1.0, simplify_m=2.0, step_m=step)
    return model.PhasesJob("prueba", "Marcas", enclosure(box), tuple(marks), reglas, step)


def run(job: Any) -> tuple[Any, list[Any]]:
    """Todos los pasos de ``assign_steps`` y el ``Assignment`` del último."""
    steps = list(rules.assign_steps(job))
    result = steps[-1].result
    assert isinstance(result, model.Assignment)
    return result, steps


def local_centers(grid: Any) -> tuple[np.ndarray, np.ndarray]:
    """Los centros de celda en locales (la fila 0 es la del norte)."""
    x, y = grid.centers()
    return x - X0, y - Y0


def box_cells(grid: Any, x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    """Las celdas cuyo centro está dentro del rectángulo (a mano; los bordes de las pruebas no caen en un centro)."""
    x, y = local_centers(grid)
    return (x > x0) & (x < x1) & (y > y0) & (y < y1)


def hand_border_d2(inside: np.ndarray) -> np.ndarray:
    """A cada celda, el cuadrado de la distancia (celdas²) a la celda más próxima que **no** es del recinto, a fuerza bruta."""
    outside = np.argwhere(~inside)
    out = np.zeros(inside.shape, np.int64)
    for row in range(inside.shape[0]):
        for col in range(inside.shape[1]):
            out[row, col] = int(((outside[:, 0] - row) ** 2 + (outside[:, 1] - col) ** 2).min())
    return out


def digest(*arrays: np.ndarray) -> str:
    h = hashlib.sha256()
    for array in arrays:
        h.update(np.ascontiguousarray(array).tobytes())
    return h.hexdigest()


class EnclosureTest(unittest.TestCase):
    """RF-022-01: el recinto como máscara de la malla (A1, paso 1)."""

    def test_the_window_is_the_box_plus_three_cells_aligned_to_the_project_grid(self) -> None:
        got, _ = run(make_job([poly("A", 1, (5, 5, 8, 8)), rest()]))
        self.assertEqual(got.grid.shape, (20, 20))
        self.assertEqual((got.grid.west, got.grid.north), (X0, Y0 + 20.0))
        self.assertEqual((got.grid.dx, got.grid.dy), (1.0, 1.0))

    def test_enclosure_mask_is_the_fraction_of_the_cell_inside_at_least_one_half(self) -> None:
        box = (3.3, 2.9, 16.8, 17.0)
        got, _ = run(make_job([poly("A", 1, (5, 5, 8, 8)), rest()], box=box))
        x0, y0, x1, y1 = box
        cols = (got.grid.west - X0) + np.arange(got.grid.ncols, dtype=float)  # el borde oeste de cada columna, en locales
        fx = np.clip(np.minimum(cols + 1, x1) - np.maximum(cols, x0), 0, 1)
        low = (got.grid.north - Y0) - 1.0 - np.arange(got.grid.nrows, dtype=float)  # el borde sur de cada fila (la 0 es la del norte)
        fy = np.clip(np.minimum(low + 1, y1) - np.maximum(low, y0), 0, 1)
        hand = (fy[:, None] * fx[None, :]) >= 0.5
        np.testing.assert_array_equal(got.enclosure, hand)
        self.assertGreater(int(hand.sum()), 100)

    def test_nothing_outside_the_enclosure_is_ever_assigned(self) -> None:
        got, _ = run(make_job([poly("A", 1, (1, 1, 19, 19)), rest()], dilation=5.0, extension=5.0))
        self.assertTrue((got.labels[~got.enclosure] == model.LABEL_NONE).all())
        self.assertTrue((got.labels[got.enclosure] != model.LABEL_NONE).all())


class DilationTest(unittest.TestCase):
    """RF-022-02: la dilatación de cada marca con el disco exacto (A1, pasos 2 y 3), contra ``hand_dilate``."""

    def test_the_dilation_of_a_mark_matches_the_brute_force_oracle(self) -> None:
        job = make_job([poly("A", 1, (6, 6, 9, 9)), rest()], dilation=2.0)
        got, _ = run(job)
        mark = box_cells(got.grid, 6, 6, 9, 9)
        self.assertEqual(int(mark.sum()), 9)
        owned = pdata.hand_dilate(mark, 2.0) & got.enclosure
        np.testing.assert_array_equal(got.labels == 1, owned)
        np.testing.assert_array_equal(got.labels == 2, got.enclosure & ~owned)

    def test_the_dilation_never_crosses_the_enclosure(self) -> None:
        got, _ = run(make_job([poly("A", 1, (4, 4, 7, 7)), rest()], dilation=3.0))
        mark = box_cells(got.grid, 4, 4, 7, 7)
        np.testing.assert_array_equal(got.labels == 1, pdata.hand_dilate(mark, 3.0) & got.enclosure)
        self.assertTrue((got.labels[~got.enclosure] == 0).all())

    def test_a_dilation_of_zero_keeps_the_mark_and_a_fractional_radius_uses_the_exact_disc(self) -> None:
        got, _ = run(make_job([poly("A", 1, (6, 6, 9, 9)), rest()], dilation=0.0))
        np.testing.assert_array_equal(got.labels == 1, box_cells(got.grid, 6, 6, 9, 9))
        got, _ = run(make_job([poly("A", 1, (6, 6, 9, 9)), rest()], dilation=2.3))
        np.testing.assert_array_equal(got.labels == 1, pdata.hand_dilate(box_cells(got.grid, 6, 6, 9, 9), 2.3) & got.enclosure)

    def test_each_phase_dilates_in_priority_order_over_what_has_no_owner(self) -> None:
        marks = [poly("B", 2, (10, 6, 13, 9)), poly("A", 1, (6, 6, 9, 9)), rest()]
        got, _ = run(make_job(marks, dilation=2.0))
        a = box_cells(got.grid, 6, 6, 9, 9)
        b = box_cells(got.grid, 10, 6, 13, 9)
        hand = np.zeros(a.shape, int)
        hand[a] = 1
        hand[b & (hand == 0)] = 2
        for number, mask in ((1, a), (2, b)):
            hand[pdata.hand_dilate(mask, 2.0) & got.enclosure & (hand == 0)] = number
        hand[got.enclosure & (hand == 0)] = 3
        np.testing.assert_array_equal(got.labels, hand)
        self.assertEqual([spec.name for spec in got.specs], ["A", "B", "Resto"])


class PriorityTest(unittest.TestCase):
    """RF-022-02: en un solape gana la fase de menor orden, lo que se pida primero."""

    def test_the_lower_order_wins_in_an_overlap_whatever_the_input_order(self) -> None:
        a_first = [poly("A", 2, (4, 4, 10, 10)), poly("B", 1, (7, 7, 13, 13)), rest()]
        got, _ = run(make_job(a_first))
        self.assertEqual([spec.name for spec in got.specs], ["B", "A", "Resto"])
        b = box_cells(got.grid, 7, 7, 13, 13)
        a = box_cells(got.grid, 4, 4, 10, 10)
        np.testing.assert_array_equal(got.labels == got.label_of("B"), b)
        np.testing.assert_array_equal(got.labels == got.label_of("A"), a & ~b)
        again, _ = run(make_job(list(reversed(a_first))))
        np.testing.assert_array_equal(again.labels, got.labels)

    def test_equal_orders_are_broken_by_name(self) -> None:
        got, _ = run(make_job([poly("Z", 1, (4, 4, 10, 10)), poly("M", 1, (7, 7, 13, 13)), rest()]))
        self.assertEqual([spec.name for spec in got.specs], ["M", "Z", "Resto"])


class ExtensionTest(unittest.TestCase):
    """RF-022-02, H-4 y DIFF-022 2: las celdas del recinto a ≤ ``extension_m`` del borde y de una fase toman la etiqueta de la más próxima (A1, paso 4)."""

    def test_the_extension_matches_the_nearest_label_and_border_oracles(self) -> None:
        marks = [poly("A", 1, (5, 5, 7, 7)), point("B", 2, 14.5, 14.5), rest()]
        job = make_job(marks, dilation=1.0, extension=4.0)
        got, _ = run(job)
        a = box_cells(got.grid, 5, 5, 7, 7)
        b = np.zeros(a.shape, bool)
        b[np.unravel_index(np.argmin(np.abs(local_centers(got.grid)[0] - 14.5) + np.abs(local_centers(got.grid)[1] - 14.5)), a.shape)] = True
        hand = np.zeros(a.shape, int)
        hand[a] = 1
        hand[b & (hand == 0)] = 2
        for number, mask in ((1, a), (2, b)):
            hand[pdata.hand_dilate(mask, 1.0) & got.enclosure & (hand == 0)] = number
        nearest = pdata.hand_nearest_label(hand)
        near_owner = np.zeros(a.shape, np.int64)
        owned = np.argwhere(hand > 0)
        for row in range(a.shape[0]):
            for col in range(a.shape[1]):
                near_owner[row, col] = int(((owned[:, 0] - row) ** 2 + (owned[:, 1] - col) ** 2).min())
        border = hand_border_d2(got.enclosure)
        take = got.enclosure & (hand == 0) & (near_owner <= 16) & (border <= 16)
        self.assertGreater(int(take.sum()), 10)
        hand[take] = nearest[take]
        hand[got.enclosure & (hand == 0)] = 3
        np.testing.assert_array_equal(got.labels, hand)

    def test_a_tie_in_the_extension_goes_to_the_lower_order(self) -> None:
        # Dos celdas marcadas a la misma distancia de una tercera: gana la de menor orden, aunque se pida la otra primero.
        marks = [point("B", 2, 12.5, 3.5), point("A", 1, 6.5, 3.5), rest()]
        got, _ = run(make_job(marks, dilation=0.0, extension=3.0))
        x, y = local_centers(got.grid)
        middle = (np.abs(x - 9.5) < 0.1) & (np.abs(y - 3.5) < 0.1)  # a 3 celdas de las dos y pegada al borde
        self.assertEqual(int(middle.sum()), 1)
        self.assertEqual(int(got.labels[middle][0]), got.label_of("A"))

    def test_without_extension_nothing_is_taken_and_with_it_the_border_band_is_bounded(self) -> None:
        marks = [poly("A", 1, (3, 9, 5, 11)), rest()]
        none, _ = run(make_job(marks, extension=0.0))
        np.testing.assert_array_equal(none.labels == 1, box_cells(none.grid, 3, 9, 5, 11))
        wide, _ = run(make_job(marks, extension=2.0))
        self.assertTrue(((wide.labels == 1) >= (none.labels == 1)).all())
        self.assertGreater(int((wide.labels == 1).sum()), int((none.labels == 1).sum()))


class MarkKindsTest(unittest.TestCase):
    """RF-022-01: una marca puede ser un polígono, un punto o una línea."""

    def test_a_point_marks_its_cell_and_a_line_marks_the_cells_it_crosses(self) -> None:
        pts = [(4.2, 5.5), (12.2, 8.5)]
        marks = [point("P", 1, 5.4, 6.7), line("L", 2, pts), rest()]
        got, _ = run(make_job(marks))
        x, y = local_centers(got.grid)
        cell = (np.floor(x) == 5) & (np.floor(y) == 6)
        np.testing.assert_array_equal(got.labels == got.label_of("P"), cell)
        # La línea, muestreada densamente: las celdas que pisa.
        t = np.linspace(0.0, 1.0, 200001)
        sx, sy = pts[0][0] + t * (pts[1][0] - pts[0][0]), pts[0][1] + t * (pts[1][1] - pts[0][1])
        hand = np.zeros(got.labels.shape, bool)
        for cx, cy in set(zip(np.floor(sx).astype(int), np.floor(sy).astype(int))):
            hand[(np.floor(x) == cx) & (np.floor(y) == cy)] = True
        self.assertGreater(int(hand.sum()), 8)
        np.testing.assert_array_equal(got.labels == got.label_of("L"), hand & ~cell)

    def test_a_mixed_set_dilates_every_kind(self) -> None:
        marks = [poly("A", 1, (4, 4, 6, 6)), point("B", 2, 12.5, 12.5), line("C", 3, [(5.5, 14.5), (14.5, 14.5)]), rest()]
        got, _ = run(make_job(marks, dilation=1.0))
        x, y = local_centers(got.grid)
        row = (np.floor(y) == 14) & (np.floor(x) >= 5) & (np.floor(x) <= 14)
        owned_c = pdata.hand_dilate(row, 1.0) & got.enclosure
        b_cell = (np.floor(x) == 12) & (np.floor(y) == 12)
        self.assertTrue((got.labels[b_cell] == got.label_of("B")).all())
        self.assertTrue((got.labels[row] == got.label_of("C")).all())
        self.assertTrue(((got.labels == got.label_of("C")) <= owned_c).all())


class WarningsTest(unittest.TestCase):
    """RF-022-01: una marca fuera del recinto o sin celdas se avisa nombrándola; no es un error."""

    def test_a_mark_outside_the_enclosure_warns_by_name_and_is_ignored(self) -> None:
        marks = [poly("Lejos", 1, (18, 18, 19.5, 19.5)), poly("Fuera", 2, (-40, -40, -30, -30)), point("Punto", 3, 1.5, 1.5), poly("A", 4, (6, 6, 9, 9)), rest()]
        got, _ = run(make_job(marks))
        found = {f.phase: f for f in got.findings if f.code == "res.phase_mark_outside"}
        self.assertEqual(set(found), {"Lejos", "Fuera", "Punto"})
        for name, finding in found.items():
            self.assertEqual(finding.severity, "warning")
            self.assertIn(f"«{name}»", finding.text())
            self.assertIn("«Marcas»", finding.text())
            self.assertIn(f"«{name}»", finding.text("en"))
        self.assertTrue(got.creatable)
        np.testing.assert_array_equal(got.labels == got.label_of("A"), box_cells(got.grid, 6, 6, 9, 9))
        self.assertEqual(int((got.labels == got.label_of("Lejos")).sum()), 0)

    def test_a_mark_that_covers_no_cell_warns_by_name(self) -> None:
        marks = [poly("Minúscula", 1, (8.1, 8.1, 8.3, 8.3)), poly("A", 2, (11, 11, 14, 14)), rest()]
        got, _ = run(make_job(marks))
        found = [f for f in got.findings if f.code == "res.phase_mark_empty"]
        self.assertEqual([f.phase for f in found], ["Minúscula"])
        self.assertIn("«Minúscula»", found[0].text())
        self.assertEqual(found[0].severity, "warning")
        self.assertEqual(int((got.labels == got.label_of("Minúscula")).sum()), 0)
        self.assertTrue(got.creatable)

    def test_a_valid_set_has_no_warnings(self) -> None:
        got, _ = run(make_job([poly("A", 1, (6, 6, 9, 9)), point("B", 2, 12.5, 12.5), rest()]))
        self.assertEqual(got.findings, ())


class RestTest(unittest.TestCase):
    """RF-022-01, H-3 y DIFF-022 2: el papel «resto» recibe lo no asignado; sin él, un hallazgo con su área y su lugar y sin partición."""

    def test_the_rest_phase_receives_everything_no_rule_assigns(self) -> None:
        got, _ = run(make_job([poly("A", 1, (6, 6, 9, 9)), rest()], dilation=1.0))
        self.assertTrue(got.creatable)
        self.assertEqual(int(got.cells.sum()), int(got.enclosure.sum()))
        np.testing.assert_array_equal(got.labels == got.label_of("Resto"), got.enclosure & ~(got.labels == 1))

    def test_a_rest_phase_with_its_own_mark_also_marks_and_receives_the_remainder(self) -> None:
        got, _ = run(make_job([poly("A", 1, (6, 6, 9, 9)), point("Resto", 5, 15.5, 15.5, rest=True)]))
        self.assertTrue(got.creatable)
        self.assertEqual(int(got.cells.sum()), int(got.enclosure.sum()))

    def test_without_a_rest_phase_the_unassigned_area_is_a_finding_with_its_area_and_place(self) -> None:
        # Una franja de A que parte el recinto en dos: lo de arriba y lo de abajo quedan sin dueño, cada uno su hallazgo.
        got, _ = run(make_job([poly("A", 1, (3, 9, 17, 11))]))
        self.assertFalse(got.creatable)
        found = [f for f in got.findings if f.code == "res.phase_unassigned"]
        self.assertEqual(len(found), 2)
        self.assertTrue(all(f.blocking and f.severity == "error" for f in found))
        x, y = local_centers(got.grid)
        mask = got.enclosure & (got.labels == 0)
        self.assertEqual(sum(f.area_m2 for f in found), float(mask.sum()))
        self.assertEqual(sorted(f.area_m2 for f in found), [6.0 * 14, 6.0 * 14])
        for finding in found:
            px, py = finding.place[0] - X0, finding.place[1] - Y0
            self.assertTrue(3.0 < px < 17.0)
            self.assertTrue(py < 9.0 or py > 11.0)
            at = (np.abs(x - px) < 1e-6) & (np.abs(y - py) < 1e-6)
            self.assertTrue(mask[at].all(), "el lugar es el centro de una celda sin asignar")
            self.assertIn("m²", finding.text())
            self.assertIn("resto", finding.text())
        self.assertEqual(int(got.cells.sum()), 2 * 14)

    def test_two_rest_phases_are_rejected(self) -> None:
        with self.assertRaises(messages.ResError) as caught:
            make_job([poly("A", 1, (6, 6, 9, 9)), rest("R1", 8), rest("R2", 9)])
        self.assertEqual(caught.exception.code, "res.phase_rest_many")
        self.assertIn("R1", caught.exception.text)
        self.assertIn("R2", caught.exception.text)

    def test_two_phases_with_the_same_name_are_rejected(self) -> None:
        with self.assertRaises(messages.ResError) as caught:
            make_job([poly("A", 1, (6, 6, 9, 9)), poly("A", 2, (10, 10, 12, 12))])
        self.assertEqual(caught.exception.code, "res.phase_name_duplicate")

    def test_a_rule_without_value_is_rejected_naming_it_and_there_is_no_default(self) -> None:
        job = model.PhasesJob("prueba", "Marcas", enclosure(), (poly("A", 1, (6, 6, 9, 9)), rest()), model.PhaseRules(dilation_m=1.0), 1.0)
        with self.assertRaises(messages.ResError) as caught:
            rules.assign_steps(job)
        self.assertEqual(caught.exception.code, "res.phase_param_missing")
        self.assertIn("extension_m", caught.exception.text)
        self.assertIsNone(model.PhaseRules().dilation_m)


class ContractTest(unittest.TestCase):
    """Determinismo, cancelación, la capa de marcas que no cambia y las reglas sin coordenadas."""

    def marks(self) -> list[Any]:
        return [poly("A", 1, (5, 5, 9, 9)), poly("B", 2, (8, 8, 13, 13)), point("C", 3, 14.5, 5.5), line("D", 4, [(4.5, 15.5), (13.5, 15.5)]), rest()]

    def test_same_inputs_give_the_same_labels_bit_for_bit(self) -> None:
        first, _ = run(make_job(self.marks(), dilation=1.5, extension=3.0))
        second, _ = run(make_job(self.marks(), dilation=1.5, extension=3.0))
        self.assertEqual(digest(first.labels, first.enclosure), digest(second.labels, second.enclosure))
        self.assertEqual(first.labels.dtype, np.int32)
        self.assertEqual([f.code for f in first.findings], [f.code for f in second.findings])

    def test_closing_the_generator_midway_leaves_nothing_and_the_next_run_is_whole(self) -> None:
        job = make_job(self.marks(), dilation=2.0, extension=3.0)
        before = digest(*[part for mark in job.marks for part in mark.parts], *[r for p in job.enclosure for r in p.rings])
        steps = rules.assign_steps(job, budget_s=1e-9)  # una unidad por paso: el generador queda a mitad
        for _ in range(3):
            next(steps)
        steps.close()
        after = digest(*[part for mark in job.marks for part in mark.parts], *[r for p in job.enclosure for r in p.rings])
        self.assertEqual(before, after)
        whole, _ = run(job)
        again, _ = run(make_job(self.marks(), dilation=2.0, extension=3.0))
        self.assertEqual(digest(whole.labels), digest(again.labels))

    def test_the_marks_layer_is_not_modified(self) -> None:
        raw = [ring(5, 5, 9, 9), ring(8, 8, 13, 13), np.array([[X0 + 14.5, Y0 + 5.5]]), np.array([[4.5, 15.5], [13.5, 15.5]]) + np.array([X0, Y0])]
        marks = [model.PhaseMark("A", 1, kind="polygon", parts=(raw[0],)), model.PhaseMark("B", 2, kind="polygon", parts=(raw[1],)),
                 model.PhaseMark("C", 3, kind="point", parts=(raw[2],)), model.PhaseMark("D", 4, kind="line", parts=(raw[3],)), rest()]
        rings = [r for p in enclosure() for r in p.rings]
        before = [a.copy() for a in raw + rings]
        job = make_job(marks, dilation=2.0, extension=3.0)
        run(job)
        for original, kept in zip(raw + rings, before, strict=True):
            np.testing.assert_array_equal(original, kept)
        self.assertTrue(all(a.flags.writeable for a in raw), "las entradas siguen siendo del usuario y no se tocan")
        self.assertTrue(all(not part.flags.writeable for mark in job.marks for part in mark.parts), "el trabajo lleva copias de solo lectura")
        self.assertFalse(any(np.shares_memory(a, b) for a in raw for mark in job.marks for b in mark.parts))

    def test_the_labels_are_read_only_and_every_step_is_a_progress_with_the_assignment_in_the_last(self) -> None:
        got, steps = run(make_job(self.marks(), dilation=1.0, extension=2.0))
        self.assertFalse(got.labels.flags.writeable)
        self.assertTrue(all(isinstance(step, progress_mod.Progress) for step in steps))
        self.assertTrue(all(step.result is None for step in steps[:-1]))
        self.assertEqual(steps[-1].done, steps[-1].total)
        self.assertEqual([s.done for s in steps], sorted(s.done for s in steps))

    def test_the_rules_are_measures_never_coordinates(self) -> None:
        names = {field.name for field in model.PhaseRules.__dataclass_fields__.values()}
        self.assertEqual(names, {"dilation_m", "extension_m", "min_width_m", "min_area_m2", "simplify_m", "step_m"})
        with self.assertRaises(TypeError):
            model.PhaseRules(x=1.0)  # type: ignore[call-arg]
        for bad in ({"dilation_m": -1.0}, {"min_width_m": 0.0}, {"simplify_m": float("nan")}):
            with self.assertRaises(ValueError):
                model.PhaseRules(**bad)


class ScaleTest(unittest.TestCase):
    """RNF-022-01 (las reglas, ≈ 1-2 s en 20 fases sobre 400.000 celdas) y pasos de ≤ 0,05 s: aquí con un margen amplio para no depender de la carga."""

    def test_twenty_phases_on_forty_hectares_assign_every_cell_in_short_steps(self) -> None:
        marks = [model.PhaseMark(m.name, m.order, m.role, m.counts, False, m.kind, tuple(part + np.array([X0, Y0]) for part in m.parts))
                 for m in pdata.marks_twenty()] + [rest()]
        enclosure_ring = pdata.enclosure_40ha() + np.array([X0, Y0])
        reglas = model.PhaseRules(dilation_m=20.0, extension_m=5.0, min_width_m=12.0, min_area_m2=600.0, simplify_m=2.0, step_m=1.0)
        job = model.PhasesJob("veinte", "Marcas", (polygons.Polygon(1, "recinto", (enclosure_ring,)),), tuple(marks), reglas, 1.0)
        stamps = [time.perf_counter()]
        result = None
        for step in rules.assign_steps(job):
            stamps.append(time.perf_counter())
            result = step.result
        self.assertIsInstance(result, model.Assignment)
        self.assertEqual(int(result.enclosure.sum()), 400000)
        self.assertEqual(int(result.cells.sum()), 400000)
        self.assertEqual(result.findings, ())
        self.assertLess(max(np.diff(stamps)), 0.5, "ningún paso se acerca a un segundo (el presupuesto es de 0,05 s)")


if __name__ == "__main__":
    unittest.main()
