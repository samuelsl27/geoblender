# SPDX-License-Identifier: GPL-3.0-or-later
"""Franjas contra el límite, restos y astillas (spec 022, T06; HU-022-1; RF-022-03; plan 022 §5.4 A1 pasos 6 a 8 y §2.1; P-14).

Cada regla contra su **oráculo de fuerza bruta** (aquí, en Python puro y celda a celda con ``tests.support.plan_data``: ``hand_erode``, ``hand_dilate``) en mallas pequeñas y
con campos de etiquetas aleatorios; y los casos del plan en la malla del proyecto: una franja de 8 m contra el límite con 15 m de ancho mínimo pasa a la vecina, un resto de
0,05 ha (500 m²) con 1.000 m² de área mínima pasa a la vecina con más frontera común (y a igual frontera, a la de menor orden), una astilla sin vecina se lista con su fase,
su área, su ancho y su lugar y **la partición no se puede crear** (regresión), las pasadas repetidas convergen, y el determinismo, la cancelación y el plazo de
los pasos (20 fases sobre 40 ha).
"""

from __future__ import annotations

import math
import time
import unittest
from collections import Counter
from typing import Any

import numpy as np

from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.unit.reserves import test_phases_rules as base

model = import_geoblender("reserves.phases_model")
rules = import_geoblender("reserves.phases_rules")
polygons = import_geoblender("reserves.polygons")
messages = import_geoblender("reserves.messages")

X0, Y0 = base.X0, base.Y0
BOX = (3.0, 3.0, 23.0, 23.0)
"""El recinto de 20 × 20 m en locales (paso de 1 m: ventana de 26 × 26 celdas)."""


def make(marks: list[Any], *, width: float, area: float, step: float = 1.0, box: tuple[float, float, float, float] = BOX,
         islands: tuple[tuple[float, float, float, float], ...] = (), dilation: float = 0.0, extension: float = 0.0) -> Any:
    """Un trabajo con el recinto ``box`` (y las islas ``islands``), sin dilatación ni extensión salvo que se pidan."""
    reglas = model.PhaseRules(dilation_m=dilation, extension_m=extension, min_width_m=width, min_area_m2=area, simplify_m=2.0, step_m=step)
    parts = (polygons.Polygon(1, "recinto", (base.ring(*box),)),) + tuple(
        polygons.Polygon(2 + number, f"isla{number}", (base.ring(*island),)) for number, island in enumerate(islands))
    return model.PhasesJob("prueba", "Marcas", parts, tuple(marks), reglas, step)


def raw_labels(marks: list[Any], **kwargs: Any) -> Any:
    """Las etiquetas de los pasos 1 a 5 solos (un ancho y un área mínimos que no cambian nada): lo que entra en los pasos 6 a 8."""
    kwargs = {**kwargs, "width": 1.0, "area": 1.0}
    return base.run(make(marks, **kwargs))[0]


def shape(name: str, order: int, points: list[tuple[float, float]], **flags: Any) -> Any:
    """Una marca de polígono cualquiera, de vértices **locales**."""
    return model.PhaseMark(name, order, kind="polygon", parts=(np.array(points, dtype=float) + np.array([X0, Y0]),), **flags)


# --- Los oráculos de fuerza bruta -----------------------------------------------------------------------------------------------------


def comps4(mask: np.ndarray) -> list[list[tuple[int, int]]]:
    """Las componentes 4-conexas de ``mask`` (cada una, sus celdas), en el orden de su primera celda por filas."""
    seen = np.zeros(mask.shape, bool)
    found: list[list[tuple[int, int]]] = []
    for start in zip(*np.nonzero(mask), strict=True):
        start = (int(start[0]), int(start[1]))
        if seen[start]:
            continue
        seen[start] = True
        cells, queue = [], [start]
        while queue:
            r, c = queue.pop()
            cells.append((r, c))
            for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if 0 <= nr < mask.shape[0] and 0 <= nc < mask.shape[1] and mask[nr, nc] and not seen[nr, nc]:
                    seen[nr, nc] = True
                    queue.append((nr, nc))
        found.append(sorted(cells))
    return found


def hand_neighbour(owner: np.ndarray, cells: list[tuple[int, int]], own: int) -> int:
    """La fase vecina (4-adyacente, con dueño y distinta de ``own``) con más adyacencias de celda con ``cells``; a igual número, la de menor etiqueta; 0 si no hay."""
    counts: Counter[int] = Counter()
    for r, c in cells:
        for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if 0 <= nr < owner.shape[0] and 0 <= nc < owner.shape[1] and owner[nr, nc] > 0 and owner[nr, nc] != own:
                counts[int(owner[nr, nc])] += 1
    return min(counts, key=lambda label: (-counts[label], label)) if counts else 0


def hand_settle(owner: np.ndarray, inside: np.ndarray, step: float, width: float, area: float, phases: int) -> tuple[np.ndarray, int]:
    """Los pasos 6 y 7 de A1 a fuerza bruta (véase ``reserves.phases_rules``): el resultado y las pasadas que cambiaron algo."""
    owner = owner.copy()
    rows, cols = owner.shape
    border = np.zeros(owner.shape, bool)
    for r in range(rows):
        for c in range(cols):
            border[r, c] = bool(inside[r, c]) and any(0 <= r + dr < rows and 0 <= c + dc < cols and not inside[r + dr, c + dc]
                                                       for dr in (-1, 0, 1) for dc in (-1, 0, 1))
    half = width / 2.0
    cells_half = half / step
    opens = math.floor(cells_half + 1e-9) >= 1
    corner_cells = ((math.sqrt(2.0) - 1.0) * half + 1.5 * step) / step
    limit = area * (1.0 - 1e-12)
    smalls = limit > step * step
    frozen = np.zeros(owner.shape, bool)
    passes = 0
    for _ in range(5):
        changed = False
        for k in range(1, phases + 1 if opens else 1):
            mask = owner == k
            if not mask.any():
                continue
            kept = pdata.hand_dilate(pdata.hand_erode(mask, cells_half), cells_half)
            lost = mask & ~kept & ~frozen
            if not kept.any() or not lost.any():
                continue
            lost &= ~pdata.hand_dilate(kept, corner_cells)
            moves = []
            for zone in comps4(lost):
                if any(border[r, c] for r, c in zone):
                    target = hand_neighbour(owner, zone, k)
                    if target:
                        moves.append((zone, target))
            for zone, target in moves:
                for r, c in zone:
                    owner[r, c] = target
                    frozen[r, c] = True
                changed = True
        for k in range(1, phases + 1 if smalls else 1):
            zones = comps4(owner == k)
            small = [len(zone) * step * step < limit for zone in zones]
            if not any(small):
                continue
            if all(small):
                small[max(range(len(zones)), key=lambda i: (len(zones[i]), -i))] = False
            moves = [(zone, hand_neighbour(owner, zone, k)) for zone, flag in zip(zones, small, strict=True) if flag]
            for zone, target in moves:
                if target:
                    for r, c in zone:
                        owner[r, c] = target
                    changed = True
        if not changed:
            break
        passes += 1
    return owner, passes


def hand_slivers(owner: np.ndarray, names: list[str], grid: Any, width: float, area: float) -> list[tuple[str, float, float, tuple[float, float]]]:
    """El paso 8 de A1 a fuerza bruta: ``(fase, área, ancho, lugar)`` de cada astilla."""
    step = grid.dx
    cells_half = width / 2.0 / step
    opens = math.floor(cells_half + 1e-9) >= 1
    limit = area * (1.0 - 1e-12)
    found = []
    for k, name in enumerate(names, start=1):
        mask = owner == k
        if not mask.any():
            continue
        kept = pdata.hand_dilate(pdata.hand_erode(mask, cells_half), cells_half) if opens else mask
        for zone in comps4(mask):
            small = len(zone) * step * step < limit
            thin = opens and not any(kept[r, c] for r, c in zone)
            if not (small or thin):
                continue
            inside_zone = set(zone)
            outside = [(r, c) for r in range(-1, owner.shape[0] + 1) for c in range(-1, owner.shape[1] + 1) if (r, c) not in inside_zone]
            d2 = max(min((r - orow) ** 2 + (c - ocol) ** 2 for orow, ocol in outside) for r, c in zone)
            mean_r, mean_c = sum(r for r, _ in zone) / len(zone), sum(c for _, c in zone) / len(zone)
            r, c = min(zone, key=lambda cell: ((cell[0] - mean_r) ** 2 + (cell[1] - mean_c) ** 2, cell[0] * owner.shape[1] + cell[1]))
            place = (grid.west + (c + 0.5) * grid.dx, grid.north - (r + 0.5) * grid.dy)
            found.append((name, len(zone) * step * step, (2.0 * math.sqrt(d2) - 1.0) * step, place))
    return found


def drive(generator: Any) -> Any:
    """Agota un generador de unidades de trabajo y devuelve lo que devuelve."""
    while True:
        try:
            next(generator)
        except StopIteration as stop:
            return stop.value


def random_field(inside: np.ndarray, phases: int, rng: np.random.Generator) -> np.ndarray:
    """Un campo de etiquetas de prueba: el más próximo de unas semillas al azar, con celdas sueltas cambiadas de fase (restos y franjas, a propósito)."""
    cells = np.argwhere(inside)
    seeds = cells[rng.choice(len(cells), phases, replace=False)]
    owner = np.zeros(inside.shape, np.int32)
    for r, c in cells:
        owner[r, c] = 1 + int(np.argmin(((seeds - np.array([r, c])) ** 2).sum(axis=1)))
    flip = (rng.random(inside.shape) < 0.07) & inside
    owner[flip] = rng.integers(1, phases + 1, size=int(flip.sum()))
    return owner


# --- Los casos del plan -------------------------------------------------------------------------------------------------------------


class StripTest(unittest.TestCase):
    """RF-022-02 (A1 paso 6): la franja contra el límite más estrecha que el ancho mínimo pasa a la fase con la que linda."""

    BOX = (6.0, 6.0, 46.0, 46.0)

    def marks(self) -> list[Any]:
        """A a la izquierda (20 × 32 m); B a la derecha (20 × 32 m) con una **franja de 8 m** contra el límite norte que se mete sobre A (A es su vecina)."""
        a = shape("A", 1, [(6, 6), (26, 6), (26, 38), (6, 38)])
        b = shape("B", 2, [(26, 6), (46, 6), (46, 46), (6, 46), (6, 38), (26, 38)])
        return [a, b]

    def test_a_strip_of_8_m_against_the_limit_with_a_minimum_width_of_15_m_passes_to_the_neighbour(self) -> None:
        raw = raw_labels(self.marks(), width=15.0, area=1.0, step=2.0, box=self.BOX)
        far = base.box_cells(raw.grid, 6, 38, 14, 46)
        self.assertGreater(int(far.sum()), 10)
        self.assertTrue((raw.labels[far] == 2).all(), "antes de las reglas la franja es de B")
        got, _ = base.run(make(self.marks(), width=15.0, area=1.0, step=2.0, box=self.BOX))
        self.assertTrue((got.labels[far] == 1).all(), "la franja lejos de su cuerpo pasa a A, con la que linda")
        body = base.box_cells(got.grid, 28, 6, 46, 38)
        self.assertTrue((got.labels[body] == 2).all(), "el cuerpo de B no cambia")
        self.assertEqual(got.findings, ())
        self.assertTrue(got.creatable)
        self.assertEqual(int((got.labels > 0).sum()), int(got.enclosure.sum()), "cada celda del recinto sigue teniendo una sola fase")
        self.assertGreater(int((got.labels == 1).sum()), int((raw.labels == 1).sum()))

    def test_the_result_is_the_brute_force_oracle(self) -> None:
        raw = raw_labels(self.marks(), width=15.0, area=1.0, step=2.0, box=self.BOX)
        got, _ = base.run(make(self.marks(), width=15.0, area=1.0, step=2.0, box=self.BOX))
        expected, passes = hand_settle(raw.labels, raw.enclosure, 2.0, 15.0, 1.0, 2)
        np.testing.assert_array_equal(got.labels, expected)
        self.assertGreaterEqual(passes, 1)
        self.assertTrue((got.labels != raw.labels).any())

    def test_a_wide_enough_phase_keeps_its_strip(self) -> None:
        got, _ = base.run(make(self.marks(), width=7.0, area=1.0, step=2.0, box=self.BOX))
        raw = raw_labels(self.marks(), width=7.0, area=1.0, step=2.0, box=self.BOX)
        np.testing.assert_array_equal(got.labels, raw.labels)

    def test_a_convex_corner_where_a_frontier_meets_the_limit_is_not_rounded(self) -> None:
        """En el cruce de una frontera con el borde del recinto la apertura redondea la esquina de las dos fases: eso no es una franja y no se cambia nada."""
        marks = [shape("A", 1, [(3, 3), (13, 3), (13, 23), (3, 23)]), shape("B", 2, [(13, 3), (23, 3), (23, 23), (13, 23)])]
        for width in (6.0, 8.0, 9.0):
            with self.subTest(width=width):
                got, _ = base.run(make(marks, width=width, area=1.0))
                np.testing.assert_array_equal(got.labels, raw_labels(marks).labels)
                self.assertEqual(got.findings, ())


class RemnantTest(unittest.TestCase):
    """RF-022-02 (A1 paso 7): una componente menor que el área mínima pasa a la vecina con más frontera común; a igual frontera, a la de menor orden (P-14)."""

    BOX = (6.0, 6.0, 206.0, 206.0)

    def marks(self, bite_width: float) -> list[Any]:
        """B es toda la caja salvo lo que le quitan A y C: queda su cuerpo a la derecha y un trozo de ``bite_width × 20`` m en la esquina suroeste, aislado.
        El trozo linda con A por su lado este (20 m) y con C por su lado norte (``bite_width`` m)."""
        x = 6.0 + bite_width
        a = shape("A", 1, [(x, 6), (106, 6), (106, 26), (x, 26)])
        c = shape("C", 2, [(6, 26), (106, 26), (106, 206), (6, 206)])
        b = shape("B", 3, [(6, 6), (206, 6), (206, 206), (6, 206)])
        return [a, c, b]

    def test_a_remnant_of_0_05_ha_with_a_minimum_area_of_1000_m2_passes_to_the_neighbour_with_more_frontier(self) -> None:
        marks = self.marks(25.0)
        raw = raw_labels(marks, width=10.0, area=1.0, box=self.BOX)
        bite = base.box_cells(raw.grid, 6, 6, 31, 26)
        self.assertEqual(int(bite.sum()), 500)
        self.assertTrue((raw.labels[bite] == 3).all())
        got, _ = base.run(make(marks, width=10.0, area=1000.0, box=self.BOX))
        self.assertTrue((got.labels[bite] == 2).all(), "linda con C por 25 m y con A por 20 m: gana C aunque A sea de menor orden")
        self.assertEqual(got.findings, ())
        self.assertEqual(got.areas_m2[2], raw.areas_m2[2] - 500.0, "B pierde exactamente el resto")
        self.assertEqual(got.areas_m2[1], raw.areas_m2[1] + 500.0)
        self.assertEqual(got.areas_m2[0], raw.areas_m2[0])
        other = ~bite
        np.testing.assert_array_equal(got.labels[other], raw.labels[other])

    def test_with_the_same_frontier_the_lower_order_wins(self) -> None:
        marks = self.marks(20.0)
        got, _ = base.run(make(marks, width=10.0, area=1000.0, box=self.BOX))
        bite = base.box_cells(got.grid, 6, 6, 26, 26)
        self.assertEqual(int(bite.sum()), 400)
        self.assertTrue((got.labels[bite] == 1).all(), "20 m con A y 20 m con C: gana la de menor orden, A")

    def test_a_remnant_as_large_as_the_minimum_area_stays(self) -> None:
        marks = self.marks(25.0)
        got, _ = base.run(make(marks, width=10.0, area=500.0, box=self.BOX))
        bite = base.box_cells(got.grid, 6, 6, 31, 26)
        self.assertTrue((got.labels[bite] == 3).all())
        self.assertEqual(got.findings, ())


class SliverTest(unittest.TestCase):
    """RF-022-03: lo que ninguna regla asigna se lista con su fase, su área, su ancho y su lugar, **no se asigna** y la partición no se crea."""

    def test_a_sliver_without_neighbour_is_listed_and_the_partition_is_not_creatable(self) -> None:
        island = (30.0, 6.0, 34.0, 10.0)
        marks = [shape("A", 1, [(3, 3), (40, 3), (40, 23), (3, 23)])]
        job = make(marks, width=4.0, area=50.0, box=(3.0, 3.0, 23.0, 23.0), islands=(island,))
        got, _ = base.run(job)
        self.assertFalse(got.creatable)
        found = [f for f in got.findings if f.code == "res.phase_sliver"]
        self.assertEqual(len(found), 1)
        sliver = found[0]
        self.assertEqual((sliver.phase, sliver.area_m2), ("A", 16.0))
        self.assertTrue(sliver.blocking)
        self.assertAlmostEqual(sliver.width_m, 3.0, places=9)
        assert sliver.place is not None
        self.assertTrue(30.0 < sliver.place[0] - X0 < 34.0 and 6.0 < sliver.place[1] - Y0 < 10.0, "el lugar es de la isla")
        text = sliver.text("es")
        self.assertIn("«A»", text)
        self.assertIn("16,00", text)
        self.assertIn("3,00", text)
        isle = base.box_cells(got.grid, 30, 6, 34, 10)
        self.assertTrue((got.labels[isle] == 1).all(), "la astilla no se asigna a otra fase: sigue siendo de la suya")
        self.assertIn("sliver", sliver.text("en"))

    def test_the_sliver_is_the_brute_force_oracle(self) -> None:
        island = (30.0, 6.0, 34.0, 10.0)
        marks = [shape("A", 1, [(3, 3), (40, 3), (40, 23), (3, 23)])]
        got, _ = base.run(make(marks, width=4.0, area=50.0, box=(3.0, 3.0, 23.0, 23.0), islands=(island,)))
        expected = hand_slivers(got.labels, [spec.name for spec in got.specs], got.grid, 4.0, 50.0)
        self.assertEqual(len(expected), 1)
        got_list = [(f.phase, f.area_m2, f.width_m, f.place) for f in got.findings if f.code == "res.phase_sliver"]
        self.assertEqual(got_list, expected)

    def test_a_whole_phase_narrower_than_the_minimum_width_is_a_sliver_with_its_width(self) -> None:
        marks = [shape("A", 1, [(6, 6), (9, 6), (9, 46), (6, 46)])]
        got, _ = base.run(make(marks, width=6.0, area=50.0, box=(6.0, 6.0, 9.0, 46.0)))
        found = [f for f in got.findings if f.code == "res.phase_sliver"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].area_m2, 120.0)
        self.assertEqual(found[0].width_m, 3.0)
        self.assertFalse(got.creatable)

    def test_a_phase_never_loses_its_last_component_and_is_listed(self) -> None:
        marks = [shape("B", 1, [(8, 8), (18, 8), (18, 18), (8, 18)]), shape("A", 2, [(3, 3), (23, 3), (23, 23), (3, 23)])]
        got, _ = base.run(make(marks, width=4.0, area=200.0))
        self.assertEqual(float(got.areas_m2[0]), 100.0, "B se queda con sus 100 m²: no se borra una fase")
        self.assertEqual([(f.code, f.phase) for f in got.findings], [("res.phase_sliver", "B")])
        self.assertFalse(got.creatable)

    def test_a_whole_thin_phase_next_to_another_is_not_given_away_but_listed(self) -> None:
        marks = [shape("B", 1, [(3, 18), (23, 18), (23, 23), (3, 23)]), shape("A", 2, [(3, 3), (23, 3), (23, 23), (3, 23)])]
        got, _ = base.run(make(marks, width=8.0, area=10.0))
        self.assertEqual([(f.code, f.phase, f.area_m2, f.width_m) for f in got.findings], [("res.phase_sliver", "B", 100.0, 5.0)])
        self.assertEqual(float(got.areas_m2[0]), 100.0)
        self.assertFalse(got.creatable)

    def test_a_remnant_with_a_neighbour_is_not_a_sliver(self) -> None:
        marks = StripTest().marks()
        got, _ = base.run(make(marks, width=15.0, area=1.0, step=2.0, box=StripTest.BOX))
        self.assertEqual([f for f in got.findings if f.code == "res.phase_sliver"], [])

    def test_the_sliver_message_names_its_values_in_both_languages(self) -> None:
        finding = model.PhaseFinding("res.phase_sliver", phase="A", place=(1.0, 2.0), area_m2=16.0, width_m=3.0,
                                     values={"phase": "A", "value": "16,00", "width": "3,00", "place": "1,00, 2,00"})
        self.assertIn("16,00", finding.text("es"))
        self.assertIn("16,00", finding.text("en"))
        self.assertTrue(finding.blocking)


class ParamTest(unittest.TestCase):
    """Las reglas 6 a 8 no tienen valor por defecto: falta una, ``res.phase_param_missing`` nombrándola, antes de calcular nada."""

    def test_a_missing_width_or_area_is_rejected_naming_it(self) -> None:
        marks = (base.poly("A", 1, (6, 6, 9, 9)),)
        for missing, given in (("min_width_m", {"min_area_m2": 1.0}), ("min_area_m2", {"min_width_m": 1.0})):
            with self.subTest(missing=missing):
                job = model.PhasesJob("prueba", "Marcas", base.enclosure(), marks, model.PhaseRules(dilation_m=1.0, extension_m=1.0, **given), 1.0)
                with self.assertRaises(messages.ResError) as caught:
                    rules.assign_steps(job)
                self.assertEqual(caught.exception.code, "res.phase_param_missing")
                self.assertIn(missing, caught.exception.text)


class OracleTest(unittest.TestCase):
    """Los pasos 6 a 8 contra su oráculo de fuerza bruta en campos de etiquetas al azar (y las pasadas repetidas, que convergen)."""

    def setup(self, step: float, box: tuple[float, float, float, float]) -> tuple[Any, np.ndarray, int]:
        raw, _ = base.run(make([base.poly("A", 1, box)], width=1.0, area=1.0, step=step, box=box))
        return raw, raw.enclosure, 4

    def check(self, step: float, box: tuple[float, float, float, float], width: float, area: float, seeds: range) -> list[int]:
        raw, inside, phases = self.setup(step, box)
        names = [f"F{k}" for k in range(1, phases + 1)]
        specs = tuple(model.PhaseSpec(name, k) for k, name in enumerate(names, start=1))
        passes_seen = []
        for seed in seeds:
            owner = random_field(inside, phases, np.random.default_rng(seed))
            expected, expected_passes = hand_settle(owner, inside, step, width, area, phases)
            work = owner.copy()
            passes = drive(rules.settle_labels(work, inside, step, width, area, phases))
            with self.subTest(seed=seed):
                np.testing.assert_array_equal(work, expected)
                self.assertEqual(passes, expected_passes)
                self.assertLessEqual(passes, rules.MAX_PASSES)
                found = drive(rules.sliver_findings(work, specs, raw.grid, width, area))
                self.assertEqual([(f.phase, f.area_m2, f.width_m, f.place) for f in found], hand_slivers(work, names, raw.grid, width, area))
                np.testing.assert_array_equal(work[~inside], 0, "nada fuera del recinto")
                self.assertTrue(((work > 0) == (owner > 0)).all(), "las reglas solo cambian de fase: ninguna celda gana ni pierde dueño")
            passes_seen.append(passes)
        return passes_seen

    def test_random_fields_with_a_disc_of_2_cells_match_the_oracle(self) -> None:
        seen = self.check(1.0, (3.0, 3.0, 17.0, 17.0), 4.0, 8.0, range(16))
        self.assertGreaterEqual(max(seen), 2, "algún caso necesita más de una pasada: las pasadas repetidas se ejercen")

    def test_random_fields_with_cells_of_2_m_and_a_minimum_width_of_15_m_match_the_oracle(self) -> None:
        seen = self.check(2.0, (6.0, 6.0, 34.0, 34.0), 15.0, 30.0, range(6))
        self.assertLessEqual(max(seen), rules.MAX_PASSES)

    def test_repeated_passes_converge_and_a_second_run_over_the_result_changes_little(self) -> None:
        raw, inside, phases = self.setup(1.0, (3.0, 3.0, 17.0, 17.0))
        for seed in range(8):
            work = random_field(inside, phases, np.random.default_rng(100 + seed))
            first = drive(rules.settle_labels(work, inside, 1.0, 4.0, 8.0, phases))
            self.assertLessEqual(first, rules.MAX_PASSES)
            before = work.copy()
            again = drive(rules.settle_labels(work, inside, 1.0, 4.0, 8.0, phases))
            self.assertLessEqual(again, rules.MAX_PASSES)
            self.assertEqual(int((work > 0).sum()), int((before > 0).sum()), "ninguna celda gana ni pierde dueño")


class ContractTest(unittest.TestCase):
    """Determinismo bit a bit, cancelación y plazo de los pasos."""

    def marks(self) -> list[Any]:
        return StripTest().marks()

    def job(self, marks: list[Any] | None = None) -> Any:
        return make(self.marks() if marks is None else marks, width=15.0, area=1.0, step=2.0, box=StripTest.BOX)

    def test_same_inputs_give_the_same_labels_and_findings_bit_for_bit_also_with_the_marks_permuted(self) -> None:
        first, _ = base.run(self.job())
        second, _ = base.run(self.job())
        third, _ = base.run(self.job(list(reversed(self.marks()))))
        for other in (second, third):
            self.assertEqual(base.digest(first.labels), base.digest(other.labels))
        self.assertEqual([f.code for f in first.findings], [f.code for f in second.findings])

    def test_closing_the_generator_midway_leaves_nothing_and_the_next_run_is_whole(self) -> None:
        job = self.job()
        steps = rules.assign_steps(job, budget_s=1e-9)
        for _ in range(8):
            next(steps)
        steps.close()
        whole, _ = base.run(job)
        again, _ = base.run(self.job())
        self.assertEqual(base.digest(whole.labels), base.digest(again.labels))

    def test_the_label_input_is_not_modified_by_the_findings(self) -> None:
        raw, inside, phases = OracleTest().setup(1.0, (3.0, 3.0, 17.0, 17.0))
        owner = random_field(inside, phases, np.random.default_rng(7))
        specs = tuple(model.PhaseSpec(f"F{k}", k) for k in range(1, phases + 1))
        kept = owner.copy()
        drive(rules.sliver_findings(owner, specs, raw.grid, 4.0, 8.0))
        np.testing.assert_array_equal(owner, kept)

    def test_twenty_phases_on_forty_hectares_with_the_rules_6_to_8_in_short_steps(self) -> None:
        marks = [model.PhaseMark(m.name, m.order, m.role, m.counts, False, m.kind, tuple(part + np.array([X0, Y0]) for part in m.parts))
                 for m in pdata.marks_twenty()] + [base.rest()]
        ring = pdata.enclosure_40ha() + np.array([X0, Y0])
        reglas = model.PhaseRules(dilation_m=20.0, extension_m=5.0, min_width_m=12.0, min_area_m2=600.0, simplify_m=2.0, step_m=1.0)
        job = model.PhasesJob("veinte", "Marcas", (polygons.Polygon(1, "recinto", (ring,)),), tuple(marks), reglas, 1.0)
        stamps = [time.perf_counter()]
        result = None
        for step in rules.assign_steps(job):
            stamps.append(time.perf_counter())
            result = step.result
        self.assertIsInstance(result, model.Assignment)
        self.assertEqual(int(result.cells.sum()), 400000)
        gaps = np.diff(stamps)
        self.assertLess(float(gaps.max()), 0.5, "ningún paso se acerca a un segundo")
        self.assertLess(float(stamps[-1] - stamps[0]), 20.0)


if __name__ == "__main__":
    unittest.main()
