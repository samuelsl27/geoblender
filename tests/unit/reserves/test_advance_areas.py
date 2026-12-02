# SPDX-License-Identifier: GPL-3.0-or-later
"""Las superficies «a dos estados» por fase y avance (spec 022, T23; HU-022-5; RF-022-23, RF-022-16; plan 022 §5.4 A11; ADR-0034).

Sobre la capa horizontal homogénea de ``tests.support.advance_case`` (celdas de 0,5 m, UTM, partida plana a 1.100 m, cuatro periodos de 100.000 m³ con **dos frentes** al 50/50) con
la excavación **calibrada**, el relleno y la escombrera declarados y la restauración progresiva (retraso 10 m, 45°, superficie restaurada a 1.080 m), las fases son rectángulos **que no
están alineados con la malla** (fracciones exactas de borde): ``A`` (frente 1), ``B`` (frente 2), ``C`` (de nadie, con un hueco, entre las dos), ``D`` (apartada, con la escombrera del último
periodo), ``F`` (apartada, sin nada) y ``G`` (en parte fuera de la rejilla). La cuenta a mano es independiente del código: la fracción de cada celda dentro de cada rectángulo es el
producto de sus solapes en x y en y, las celdas excavadas son las de la definición (``E < partida − e``), las rellenadas, las de las superficies declaradas, y las restauradas, las de la
rampa a mano (``E + (u − retraso)·tan ≥ R``, mantenidas de un periodo al siguiente).

- las tres áreas (afectada sin restaurar, restaurada y no afectada) **suman la superficie de la fase** a ≤ 10⁻⁹ relativo en cada fase y periodo, y la superficie de la fase es la de su
  **geometría** (la cifra única de la partición: ``phase_metrics``), nunca la suma de celdas;
- cada una es la cuenta a mano con los pesos exactos; **lo restaurado se mantiene** (no baja de un periodo al siguiente); las celdas de transición cuentan como afectadas;
- una fase que ningún frente ni relleno toca (y una fase en los periodos en que nada la toca) tiene todo «no afectado»; una sola cifra de cada superficie en la tabla, en la figura y en
  la geometría;
- por pasos y cancelable; determinista bit a bit; las entradas no cambian.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import time
import unittest
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import plan_data as pdata
from tests.support.package import import_geoblender
from tests.support.timing import least_of

figures = import_geoblender("reserves.advance_figures")
fronts = import_geoblender("reserves.advance_fronts")
compose = import_geoblender("reserves.advance_compose")
model = import_geoblender("reserves.plan_model")
polygons = import_geoblender("reserves.polygons")
phases_vector = import_geoblender("reserves.phases_vector")
coverage = import_geoblender("gis.coverage")
core_figures = import_geoblender("core.provenance.figures")

REL = 1e-9
CELL = case_data.CELL_M2
STEP = case_data.STEP_M
SIZE = case_data.SIZE_M
GROUND = case_data.GROUND
LAG = 10.0
ANGLE = 45.0
LEVEL = 1080.0
PERIODS = ("a1", "a2", "a3", "a4")
KEYS = ("res.affected_m2", "res.restored_m2", "res.unaffected_m2")

PHASE_BOXES: dict[str, tuple[float, float, float, float]] = {
    "A": (10.3, 40.35, 10.2, 109.9),
    "B": (70.1, 100.0, 10.0, 110.0),
    "C": (40.35, 70.1, 10.0, 110.0),
    "D": (10.3, 40.7, 112.2, 118.7),
    "F": (50.0, 60.0, 112.2, 118.1),
    "G": (110.0, 130.0, 112.2, 118.0),
}
"""Cada fase: ``x₀, x₁, y₀, y₁`` en metros locales (nada alineado con la malla de 0,5 m)."""
HOLE = (50.0, 50.0, 60.0, 60.0)
"""El hueco de ``C``: ``x₀, y₀, x₁, y₁``."""
START_X = {"f1": 10.3, "f2": 70.1}
FRONT_PHASE = {"f1": "A", "f2": "B"}
FILL_BLOCK = (60.0, 20.0, 70.0, 30.0)
"""El relleno de ``a3`` sobre ``C`` (``x₀, y₀, x₁, y₁``; alineado con la malla, por encima de la partida: la celda cuenta como rellenada)."""
DUMP_BLOCK = (10.0, 112.0, 30.0, 116.0)
"""La escombrera de ``a4`` sobre ``D``."""


def bits(values: np.ndarray) -> bytes:
    return np.ascontiguousarray(values, dtype=np.float64).tobytes()


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


def close(test: unittest.TestCase, found: float, wanted: float, what: str, *, floor: float = 1.0) -> None:
    test.assertLessEqual(abs(found - wanted), REL * max(abs(wanted), floor), f"{what}: {found!r} frente a {wanted!r}")


def overlap_columns(x0: float, x1: float) -> np.ndarray:
    n = int(SIZE / STEP)
    low = np.arange(n) * STEP
    return np.clip(np.minimum(x1, low + STEP) - np.maximum(x0, low), 0.0, STEP) / STEP


def overlap_rows(y0: float, y1: float) -> np.ndarray:
    n = int(SIZE / STEP)
    low = SIZE - (np.arange(n) + 1) * STEP
    return np.clip(np.minimum(y1, low + STEP) - np.maximum(y0, low), 0.0, STEP) / STEP


def fraction(box: tuple[float, float, float, float]) -> np.ndarray:
    """La fracción de cada celda dentro del rectángulo ``x₀, x₁, y₀, y₁`` (el producto de los solapes: exacta)."""
    return np.outer(overlap_rows(box[2], box[3]), overlap_columns(box[0], box[1]))


def hand_fractions() -> dict[str, np.ndarray]:
    found = {name: fraction(box) for name, box in PHASE_BOXES.items()}
    found["C"] = found["C"] - fraction((HOLE[0], HOLE[2], HOLE[1], HOLE[3]))
    return found


def hand_area(name: str) -> float:
    x0, x1, y0, y1 = PHASE_BOXES[name]
    area = (x1 - x0) * (y1 - y0)
    return area - (HOLE[2] - HOLE[0]) * (HOLE[3] - HOLE[1]) if name == "C" else area


def block_mask(block: tuple[float, float, float, float]) -> np.ndarray:
    return case_data.inside_rect(block[0], block[2], block[1], block[3])


def declared(mask: np.ndarray, level: float) -> np.ndarray:
    return np.where(mask, level, np.nan)


def make_job(*, min_thickness_m: float = 0.0, restored: bool = True, fills: bool = True) -> Any:
    """Los dos frentes (A y B) con sus fases, las demás fases de nadie, los rellenos y la restauración."""
    specs = [case_data.FrontSpec("f1", (case_data.rect_phase("A", *PHASE_BOXES["A"][:2], *PHASE_BOXES["A"][2:]),), 50.0),
             case_data.FrontSpec("f2", (case_data.rect_phase("B", *PHASE_BOXES["B"][:2], *PHASE_BOXES["B"][2:]),), 50.0)]
    case = case_data.make_multi_case(specs, production=100000.0, magnitude="m3", tolerance_pct=0.01, min_thickness_m=min_thickness_m)
    extra = []
    for number, name in enumerate(("C", "D", "F", "G"), start=3):
        x0, x1, y0, y1 = PHASE_BOXES[name]
        rings = (pdata.rect_ring(x0, y0, x1, y1),) + ((pdata.rect_ring(*HOLE),) if name == "C" else ())
        extra.append(model.PhaseDomain(name, (polygons.Polygon(number, name, tuple(case_data.absolute(ring) for ring in rings)),), True))
    job = dataclasses.replace(case.job, phases=(*case.job.phases, *extra))
    plan = dataclasses.replace(job.plan, restore_lag_m=LAG, restore_angle_deg=ANGLE)
    shape = job.grid.shape
    if fills:
        plan_fills = (model.Fill("r1", "Relleno", "fill", "a3", "Relleno de C"), model.Fill("e1", "Escombrera", "dump", "a4", "Escombrera de D"))
        inputs = (model.FillInput("r1", declared(block_mask(FILL_BLOCK), GROUND + 10.0)), model.FillInput("e1", declared(block_mask(DUMP_BLOCK), GROUND + 10.0)))
        plan = dataclasses.replace(plan, fills=plan_fills)
        job = dataclasses.replace(job, plan=plan, fills=inputs)
    else:
        job = dataclasses.replace(job, plan=plan)
    return dataclasses.replace(job, restored=np.full(shape, LEVEL) if restored else None)


def full(job: Any, calibration: Any, index: int) -> np.ndarray:
    found = np.full(job.grid.shape, np.nan)
    rows, cols = calibration.window
    found[rows, cols] = calibration.excavations[index]
    return found


def hand_states(job: Any, calibration: Any) -> list[dict[str, np.ndarray]]:
    """Las máscaras de cada periodo **a mano** (rejilla entera): la excavada (``E < partida − e``), la rellenada (las superficies declaradas del periodo por encima de la partida + ``e``), la
    restaurada (la rampa a mano de cada frente a la distancia ``u = d − s`` de su cresta, mantenida de un periodo al siguiente) y la de transición (excavada con rampa que no llega), y de ahí la
    afectada sin restaurar (excavada o rellenada y no restaurada)."""
    x, _y = case_data.cell_centers()
    e = job.min_thickness_m
    tangent = math.tan(math.radians(ANGLE))
    cells = hand_fractions()
    start = np.asarray(job.start)
    reached = np.zeros(start.shape, dtype=bool)
    found = []
    for index, period in enumerate(job.plan.periods):
        excavation = full(job, calibration, index)
        with np.errstate(invalid="ignore"):
            dug = np.isfinite(excavation) & (excavation < start - e)
        raised = np.zeros(start.shape, dtype=bool)
        for fill in job.plan.fills:
            if fill.period == period.code:
                surface = job.fill_input(fill.code).surface
                with np.errstate(invalid="ignore"):
                    raised |= np.isfinite(surface) & (surface > start + e)
        ramp = np.zeros(start.shape, dtype=bool)
        arrived = np.zeros(start.shape, dtype=bool)
        for code, phase in FRONT_PHASE.items():
            u = calibration.result(code, period.code).position_m - (x - START_X[code])
            with np.errstate(invalid="ignore"):
                active = (cells[phase] > 0.0) & dug & (LEVEL > excavation) & (u > LAG)
                top = excavation + (u - LAG) * tangent
                arrived |= active & (top >= LEVEL)
                ramp |= active & (top < LEVEL)
        reached = reached | arrived
        found.append(dict(dug=dug, raised=raised, restored=reached.copy(), transition=ramp & ~reached, affected=(dug | raised) & ~reached))
    return found


def hand_areas(states: dict[str, np.ndarray]) -> dict[str, dict[str, float]]:
    """El área afectada sin restaurar y la restaurada de cada fase con la fracción exacta de cada celda (a mano), en m²."""
    cells = hand_fractions()
    return {name: {"affected": float(np.sum(cells[name][states["affected"]])) * CELL, "restored": float(np.sum(cells[name][states["restored"]])) * CELL}
            for name in PHASE_BOXES}


class _Cased(unittest.TestCase):
    """El caso calibrado, compuesto y con sus áreas, una vez por clase."""

    min_thickness_m = 0.0

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = make_job(min_thickness_m=cls.min_thickness_m)
        cls.calibration = fronts.calibrate_plan(cls.job)
        cls.mdt = compose.compose(cls.job, cls.calibration)
        cls.weights = figures.phase_weights(cls.job)
        cls.areas = figures.areas(cls.job, cls.calibration, cls.mdt, weights=cls.weights)
        cls.states = hand_states(cls.job, cls.calibration)

    def areas_of(self, period: str, phase: str) -> Any:
        return self.areas.period(period).phase(phase)


class SumTest(_Cased):
    """RF-022-23: las tres áreas suman la superficie de la fase."""

    def test_the_three_areas_add_up_to_the_area_of_the_phase_geometry(self) -> None:
        """RF-022-23: en **cada** fase y periodo (fases no alineadas con la malla: fracciones exactas de borde), afectada + restaurada + no afectada = la superficie de la fase a ≤ 10⁻⁹
        relativo, y esa superficie es la de su geometría (la cuenta a mano del rectángulo, menos el hueco de ``C``), nunca la suma de celdas."""
        self.assertEqual({item.phase for item in self.areas.period("a1").phases}, set(PHASE_BOXES))
        for period in PERIODS:
            for name in PHASE_BOXES:
                item = self.areas_of(period, name)
                close(self, item.phase_m2, hand_area(name), f"{period}/{name}: superficie de la geometría", floor=1.0)
                close(self, item.affected_m2 + item.restored_m2 + item.unaffected_m2, item.phase_m2, f"{period}/{name}: suma", floor=1.0)
                self.assertGreaterEqual(min(item.affected_m2, item.restored_m2, item.unaffected_m2), 0.0)

    def test_the_weights_are_the_exact_fractions_and_each_state_is_counted_with_them(self) -> None:
        """RF-022-23: los pesos de cada fase suman su superficie (a ≤ 10⁻⁹ con las que caben en la rejilla) y las tres clases de celda, **medidas con esos pesos**, dan también la superficie de la
        fase (la cuenta independiente, sin el resto): afectada + restaurada + lo que ni lo uno ni lo otro."""
        cells = hand_fractions()
        for index, name in enumerate(self.weights.names):
            mine = float(np.sum(self.weights.weight[self.weights.domain == index])) * CELL
            if name != "G":  # G se sale de la rejilla: lo de fuera no tiene pesos
                close(self, mine, hand_area(name), f"pesos de {name}")
                for period, states in zip(PERIODS, self.states, strict=True):
                    rest = ~(states["affected"] | states["restored"])
                    total = sum(float(np.sum(cells[name][mask])) for mask in (states["affected"], states["restored"], rest)) * CELL
                    close(self, total, hand_area(name), f"{period}/{name}: clases de celda con sus pesos")
        self.assertLess(float(np.sum(self.weights.weight[self.weights.domain == self.weights.names.index("G")])) * CELL, hand_area("G"))

    def test_a_phase_outside_the_grid_keeps_the_rest_as_not_affected(self) -> None:
        """RF-022-23: una fase que se sale en parte de la rejilla (``G``: 20 × 5,8 m, de ellos 10 m dentro) y que nadie toca da todo «no afectado» y la superficie de su geometría entera, no la de
        las celdas que caben."""
        for period in PERIODS:
            item = self.areas_of(period, "G")
            self.assertEqual((item.affected_m2, item.restored_m2), (0.0, 0.0))
            close(self, item.unaffected_m2, 20.0 * 5.8, f"{period}/G")
            self.assertEqual(item.unaffected_m2, item.phase_m2)


class HandCountTest(_Cased):
    """RF-022-23, RF-022-16: cada superficie es la cuenta a mano con los pesos exactos."""

    def test_affected_and_restored_are_the_hand_count_in_every_phase_and_period(self) -> None:
        """RF-022-23: la afectada sin restaurar (excavada o rellenada y no restaurada) y la restaurada de cada fase y periodo coinciden con la cuenta a mano a ≤ 10⁻⁹ (la fracción exacta de cada
        celda, las máscaras de la definición); **el caso prueba algo**: hay restauración y afectada en varias fases."""
        some_restored = some_affected = 0
        for period, states in zip(PERIODS, self.states, strict=True):
            hand = hand_areas(states)
            for name in PHASE_BOXES:
                item = self.areas_of(period, name)
                close(self, item.affected_m2, hand[name]["affected"], f"{period}/{name}: afectada")
                close(self, item.restored_m2, hand[name]["restored"], f"{period}/{name}: restaurada")
                some_restored += item.restored_m2 > 0.0
                some_affected += item.affected_m2 > 0.0
        self.assertGreaterEqual(some_restored, 3)
        self.assertGreaterEqual(some_affected, 12)

    def test_the_restored_cells_are_the_ones_the_mdt_counts_as_restored(self) -> None:
        """RF-022-16, RF-022-23: las celdas restauradas (las que llegan a la superficie restaurada) son las de ``restored_m2`` del MDT de la T17 (acumuladas): su área es la del MDT."""
        for index, (item, states) in enumerate(zip(self.mdt.periods, self.states, strict=True)):
            self.assertEqual(float(np.count_nonzero(states["restored"])) * CELL, item.restored_m2, PERIODS[index])
            masks = figures.area_states(self.job, self.calibration, index, item)
            self.assertTrue(np.array_equal(masks.restored, states["restored"]), PERIODS[index])
            self.assertTrue(np.array_equal(masks.affected, states["affected"]), PERIODS[index])

    def test_the_restored_surface_is_kept_from_one_period_to_the_next(self) -> None:
        """RF-022-23: lo restaurado se mantiene: la superficie restaurada de cada fase no baja de un periodo al siguiente (y crece en las frentes: el caso lo prueba)."""
        for name in ("A", "B"):
            values = [self.areas_of(period, name).restored_m2 for period in PERIODS]
            for before, after in zip(values, values[1:], strict=False):
                self.assertGreaterEqual(after, before, f"{name}: {values}")
            self.assertGreater(values[-1], values[0], f"{name}: {values}")
        for before, after in zip(self.mdt.periods, self.mdt.periods[1:], strict=False):
            self.assertTrue(np.all(before.reached <= after.reached))

    def test_the_transition_cells_count_as_affected_and_not_restored(self) -> None:
        """RF-022-23, RF-022-16: las celdas de transición (la rampa de relleno que aún no llega a la superficie restaurada) cuentan como **afectadas sin restaurar**: hay celdas de transición, todas
        están en la máscara de afectadas y ninguna en la de restauradas, y su área es la ``transition_m2`` del MDT."""
        seen = 0
        for index, (item, states) in enumerate(zip(self.mdt.periods, self.states, strict=True)):
            transition = states["transition"]
            seen += int(np.count_nonzero(transition))
            self.assertEqual(float(np.count_nonzero(transition)) * CELL, item.transition_m2, PERIODS[index])
            masks = figures.area_states(self.job, self.calibration, index, item)
            self.assertTrue(np.all(masks.affected[transition]), PERIODS[index])
            self.assertFalse(np.any(masks.restored[transition]), PERIODS[index])
        self.assertGreater(seen, 1000)

    def test_a_filled_cell_is_affected_only_in_the_period_it_is_declared(self) -> None:
        """RF-022-23, RF-022-15: el relleno de ``a3`` sobre ``C`` (10 × 10 m, por encima de la partida, alineado con la malla) afecta 100 m² de ``C`` en ``a3`` y ninguno en los demás (lo declarado
        para un periodo no pasa al siguiente: T16); la escombrera de ``a4`` sobre ``D`` afecta la superposición exacta con ``D`` (19,7 × 3,8 = 74,86 m²: fracciones de borde) solo en ``a4``."""
        bare = make_job(min_thickness_m=self.min_thickness_m, fills=False)
        plain = figures.areas(bare, self.calibration, compose.compose(bare, self.calibration))
        for period in PERIODS:
            extra_c = self.areas_of(period, "C").affected_m2 - plain.period(period).phase("C").affected_m2
            extra_d = self.areas_of(period, "D").affected_m2 - plain.period(period).phase("D").affected_m2
            close(self, extra_c, 100.0 if period == "a3" else 0.0, f"{period}/C", floor=1.0)
            close(self, extra_d, 19.7 * 3.8 if period == "a4" else 0.0, f"{period}/D", floor=1.0)
            self.assertEqual(plain.period(period).phase("D").affected_m2, 0.0)

    def test_a_phase_that_no_front_or_fill_touches_is_all_not_affected(self) -> None:
        """RF-022-23: una fase de nadie y sin relleno (``F``) tiene todo «no afectado» en todos los periodos, y ``D`` (sin frente) también hasta que llega su escombrera (a4); ``C``, entre los dos
        frentes, solo se ve rozada por las celdas de borde y por el relleno de ``a3``."""
        for period in PERIODS:
            item = self.areas_of(period, "F")
            self.assertEqual((item.affected_m2, item.restored_m2), (0.0, 0.0), period)
            self.assertEqual(item.unaffected_m2, item.phase_m2, period)
        for period in PERIODS[:3]:
            item = self.areas_of(period, "D")
            self.assertEqual((item.affected_m2, item.restored_m2, item.unaffected_m2), (0.0, 0.0, item.phase_m2), period)
        d_last = self.areas_of("a4", "D")
        self.assertGreater(d_last.affected_m2, 0.0)
        self.assertEqual(d_last.restored_m2, 0.0)

    def test_without_excavation_every_phase_is_not_affected(self) -> None:
        """RF-022-23: un plan sin nada que excavar (el trabajo sin frentes que calibrar: ``window`` ``None``) ni relleno da todas las fases «no afectadas» en todos los periodos."""
        job = make_job(fills=False)
        none = dataclasses.replace(self.calibration, window=None, excavations=())
        result = figures.areas(job, none, compose.compose(job, none))
        for period in PERIODS:
            for item in result.period(period).phases:
                self.assertEqual((item.affected_m2, item.restored_m2), (0.0, 0.0), f"{period}/{item.phase}")
                self.assertEqual(item.unaffected_m2, item.phase_m2)

    def test_without_a_restored_surface_nothing_is_restored(self) -> None:
        """RF-022-23, RF-022-16: sin superficie restaurada (sin restauración progresiva) lo restaurado es 0 en todas las fases y periodos, y lo excavado sigue como afectado."""
        job = make_job(restored=False)
        calibration = fronts.calibrate_plan(job)
        result = figures.areas(job, calibration, compose.compose(job, calibration))
        for period in PERIODS:
            self.assertEqual(sum(item.restored_m2 for item in result.period(period).phases), 0.0)
        self.assertGreater(result.period("a4").phase("A").affected_m2, self.areas_of("a4", "A").affected_m2)
        for period in PERIODS:
            for name in PHASE_BOXES:
                item = result.period(period).phase(name)
                close(self, item.affected_m2 + item.unaffected_m2, item.phase_m2, f"{period}/{name}")


class ThresholdTest(_Cased):
    """RF-022-23: el espesor mínimo de la 011 (``e``) decide qué celda está excavada o rellenada."""

    min_thickness_m = 2.0

    def test_the_hand_count_with_a_minimum_thickness_and_fewer_affected_cells(self) -> None:
        """RF-022-23: con un espesor mínimo de 2 m, afectada y restaurada siguen la cuenta a mano (excavada: ``E < partida − e``, rellenada: ``> partida + e``) y suman la superficie de la fase; la
        afectada es menor que con 0 (las celdas de la cresta que se mueven menos de 2 m no cuentan)."""
        thin = make_job()
        thin_calibration = fronts.calibrate_plan(thin)
        loose = figures.areas(thin, thin_calibration, compose.compose(thin, thin_calibration))
        for period, states in zip(PERIODS, self.states, strict=True):
            hand = hand_areas(states)
            for name in PHASE_BOXES:
                item = self.areas_of(period, name)
                close(self, item.affected_m2, hand[name]["affected"], f"{period}/{name}: afectada")
                close(self, item.affected_m2 + item.restored_m2 + item.unaffected_m2, item.phase_m2, f"{period}/{name}: suma")
        self.assertLess(self.areas_of("a1", "A").affected_m2, loose.period("a1").phase("A").affected_m2)


class OneFigureTest(_Cased):
    """RF-022-23: una sola cifra de cada superficie para planos, tablas y memoria."""

    def hand_metrics(self, name: str) -> float:
        """El área de la geometría de la fase por ``phase_metrics`` (la cifra de la partición), con los anillos orientados."""
        phase = next(item for item in self.job.phases if item.name == name)
        parts = []
        for polygon in phase.polygons:
            rings = []
            for number, ring in enumerate(polygon.rings):
                positive = coverage.signed_area(ring) > 0.0
                rings.append(ring if positive == (number == 0) else ring[::-1])
            parts.append(tuple(rings))
        return phases_vector.phase_metrics(parts)[0]

    def test_the_table_the_figure_and_the_partition_geometry_say_the_same(self) -> None:
        """RF-022-23: la superficie de cada fase de la tabla, la de la figura y la de la geometría de la partición (``phase_metrics``) son **el mismo número**; y cada área de la tabla es la
        de la figura (clave ``res.affected_m2``, ``res.restored_m2`` o ``res.unaffected_m2``; unidad ``m2``; CALCULADO; ámbito de fase y avance)."""
        specs = {(spec.key, spec.scope["advance"], spec.scope["phase"]): spec for spec in self.areas.figures()}
        self.assertEqual(len(specs), 3 * len(PERIODS) * len(PHASE_BOXES))
        for period in PERIODS:
            by_row = {(entry.row.domain, entry.row.quantity): entry.row.value for entry in self.areas.period(period).rows(self.areas.fronts)}
            for name in PHASE_BOXES:
                item = self.areas_of(period, name)
                self.assertAlmostEqual(item.phase_m2, self.hand_metrics(name), delta=1e-9 * item.phase_m2, msg=f"{period}/{name}")
                self.assertEqual(by_row[(name, "phase_area_m2")], item.phase_m2)
                for key, value in zip(KEYS, (item.affected_m2, item.restored_m2, item.unaffected_m2), strict=True):
                    spec = specs[(key, period, name)]
                    self.assertEqual(spec.value, value)
                    self.assertEqual(spec.unit, "m2")
                    self.assertEqual(spec.kind, core_figures.ParamKind.CALCULADO)
                    self.assertEqual(by_row[(name, key.split(".")[1])], value)
        self.assertEqual({spec.key for spec in specs.values()}, set(KEYS))

    def test_the_rows_have_the_envelope_the_columns_and_the_totals(self) -> None:
        """RF-022-23, RF-022-22: las áreas van en filas con el mismo envoltorio de la tabla de los avances (``AdvanceRow``: el avance, el frente de la fase —``f1``, ``f2``, «—» la que no
        tiene— y la fila de la 011 con su dominio, dato, valor y unidad ``m2``); el total de cada dato (dominio «*») es la suma de las fases."""
        rows = self.areas.period("a4").rows(self.areas.fronts)
        self.assertTrue(all(isinstance(entry, figures.AdvanceRow) and entry.advance == "a4" for entry in rows))
        self.assertEqual({(entry.row.domain, entry.front) for entry in rows if entry.row.domain in PHASE_BOXES},
                         {("A", "f1"), ("B", "f2"), ("C", figures.NO_FRONT), ("D", figures.NO_FRONT), ("F", figures.NO_FRONT), ("G", figures.NO_FRONT)})
        self.assertEqual({entry.row.unit_code for entry in rows}, {"m2"})
        self.assertEqual({entry.row.quantity for entry in rows}, set(figures.AREA_QUANTITIES))
        self.assertEqual(set(figures.AREA_QUANTITIES), {"affected_m2", "restored_m2", "unaffected_m2", "phase_area_m2"})
        for quantity in figures.AREA_QUANTITIES:
            total = next(entry for entry in rows if entry.row.quantity == quantity and entry.row.domain == "*")
            self.assertEqual(total.front, figures.ALL_FRONTS)
            self.assertEqual(total.row.value, math.fsum(entry.row.value for entry in rows if entry.row.quantity == quantity and entry.row.domain != "*"))
        for entry in rows:
            self.assertEqual(len(entry.values()), len(figures.ADVANCE_COLUMN_NAMES))
            self.assertEqual(figures.AdvanceRow.from_values(entry.values()), entry)

    def test_the_presentation_has_the_same_area_in_hectares(self) -> None:
        """RF-022-23: en la presentación, la misma cifra en ha (m² / 10.000), con los decimales de su unidad (m²: 0; ha: 2), con la coma decimal del idioma de Geoblender."""
        self.assertEqual(figures.area_ha(193500.0), 19.35)
        self.assertEqual(figures.area_text(193500.0, "ha"), "19,35")
        self.assertEqual(figures.area_text(193500.0, "m2"), "193 500")
        self.assertEqual(figures.area_text(0.0, "ha"), "0,00")
        item = self.areas_of("a4", "A")
        self.assertEqual(item.affected_ha, item.affected_m2 / 10000.0)
        self.assertEqual(item.restored_ha, item.restored_m2 / 10000.0)
        self.assertEqual(item.unaffected_ha, item.unaffected_m2 / 10000.0)
        self.assertEqual(item.phase_ha, item.phase_m2 / 10000.0)
        with self.assertRaises(ValueError):
            figures.area_text(1.0, "km2")

    def test_the_figures_register_with_their_definitions(self) -> None:
        """RF-022-23: las tres claves son las declaradas en T03 (``res.affected_m2``, ``res.restored_m2``, ``res.unaffected_m2``, unidad ``m2``) y cada cifra cumple el contrato de ``FigureSpec``."""
        provenance = import_geoblender("reserves.provenance")
        defined = {item.key: item for item in provenance.PLAN_FIGURES}
        for spec in self.areas.figures():
            self.assertIn(spec.key, defined)
            self.assertEqual(defined[spec.key].unit, spec.unit)
            self.assertIsInstance(spec, core_figures.FigureSpec)
            self.assertTrue(math.isfinite(spec.value))


class StepsTest(_Cased):
    """RF-022-23, RF-022-29: por pasos, cancelable, determinista y sin tocar las entradas."""

    def test_it_is_deterministic_bit_by_bit(self) -> None:
        """RF-022-23: mismas entradas, mismas áreas bit a bit (también los pesos)."""
        again = figures.areas(self.job, self.calibration, self.mdt)
        self.assertEqual(again.periods, self.areas.periods)
        other = figures.phase_weights(self.job)
        for name in ("rows", "cols", "domain", "weight"):
            self.assertEqual(getattr(other, name).tobytes(), getattr(self.weights, name).tobytes(), name)

    def test_the_inputs_are_not_modified(self) -> None:
        """RF-022-23: ninguna entrada cambia (hash de la partida, la restaurada, las superficies declaradas, las excavaciones, los MDT y las máscaras de lo restaurado, y las fases)."""
        job, calibration = self.job, self.calibration

        def snapshot() -> str:
            sha = hashlib.sha256()
            for array in (job.start, job.restored, *(item.surface for item in job.fills), *calibration.excavations,
                          *(item.mdt for item in self.mdt.periods), *(item.reached for item in self.mdt.periods)):
                sha.update(np.ascontiguousarray(array).tobytes())
            for phase in job.phases:
                for polygon in phase.polygons:
                    sha.update(b"".join(ring.tobytes() for ring in polygon.rings))
            return sha.hexdigest()

        before = snapshot()
        figures.areas(job, calibration, self.mdt)
        figures.phase_weights(job)
        self.assertEqual(snapshot(), before)

    def test_it_goes_by_steps_that_can_be_cancelled_and_leaves_nothing(self) -> None:
        """RF-022-23, RF-022-29: los pasos terminan con el resultado en el último (y cada uno dura ≤ 0,2 s); cerrar el generador a mitad no deja nada y la siguiente pasada es entera y da lo
        mismo."""
        steps = list(figures.area_steps(self.job, self.calibration, self.mdt, weights=self.weights, budget_s=1e-9))
        self.assertGreaterEqual(len(steps), 2)
        self.assertIsInstance(steps[-1].result, figures.AdvanceAreas)
        self.assertEqual(steps[-1].result.periods, self.areas.periods)
        for number in (1, 2):
            generator = figures.area_steps(self.job, self.calibration, self.mdt, budget_s=1e-9)
            for _ in range(number):
                next(generator)
            generator.close()
        self.assertEqual(figures.areas(self.job, self.calibration, self.mdt).periods, self.areas.periods)
        def measure() -> float:
            longest = 0.0
            generator = figures.area_steps(self.job, self.calibration, self.mdt)
            while True:
                begun = time.perf_counter()
                try:
                    next(generator)
                except StopIteration:
                    break
                longest = max(longest, time.perf_counter() - begun)
            return longest

        self.assertLess(least_of(measure, 0.2, max_attempts=5), 0.2)  # el techo no cambia: con carga ajena a ratos se mide otra vez

    def test_the_weights_are_calculated_by_steps_and_can_be_cancelled(self) -> None:
        """RF-022-23, RF-022-29: los pesos de las fases salen por pasos con el resultado en el último; cerrar a mitad no deja nada."""
        steps = list(figures.phase_weights_steps(self.job, budget_s=1e-9))
        self.assertIsInstance(steps[-1].result, figures.PhaseWeights)
        generator = figures.phase_weights_steps(self.job, budget_s=1e-9)
        next(generator)
        generator.close()
        self.assertEqual(figures.phase_weights(self.job).weight.tobytes(), self.weights.weight.tobytes())

    def test_it_rejects_what_it_cannot_calculate(self) -> None:
        """RF-022-23: errores del programa (``ValueError``): un MDT que el ``sink`` ya entregó (sin su rejilla), una calibración de otro plan, unos MDT que no son los del plan, algo que no es un resultado de MDT y un periodo que no existe."""
        kept: list[Any] = []
        sunk = compose.compose(self.job, self.calibration, sink=kept.append)
        self.assertIsNone(sunk.periods[0].mdt)
        with self.assertRaises(ValueError):
            figures.areas(self.job, self.calibration, sunk)
        self.assertEqual(figures.period_areas(self.job, self.calibration, self.weights, 0, kept[0]), self.areas.period("a1"))
        with self.assertRaises(ValueError):
            figures.areas(self.job, dataclasses.replace(self.calibration, plan="otro"), self.mdt)
        with self.assertRaises(ValueError):
            figures.areas(self.job, self.calibration, dataclasses.replace(self.mdt, periods=self.mdt.periods[:2]))
        with self.assertRaises(TypeError):
            figures.areas(self.job, self.calibration, "no")
        with self.assertRaises(ValueError):
            figures.period_areas(self.job, self.calibration, self.weights, 9, self.mdt.periods[0])


if __name__ == "__main__":
    unittest.main()
