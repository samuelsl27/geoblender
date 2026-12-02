# SPDX-License-Identifier: GPL-3.0-or-later
"""El estado de los destinos por periodo, sin proyecto (spec 031, T23; HU-031-3; RF-031-17, RF-031-18, RF-031-24; plan 031 §5.2.3 y §5.4 A13; RF-022-15).

Sin proyecto y con las mallas de ``tests.support.dump_data``: el destino exterior de 200 m sobre el terreno llano de 120 × 120 celdas de 2 m y el relleno de hueco de 60 × 60 celdas con su
excavación en tres periodos. **Los oráculos son de otra manera que el código**: el volumen de cada estado, sumado aparte celda a celda de lo que entrega la salida (``Σ (S − z)·A``); la superficie
de la capacidad, la del propio destino (``dump_store.compute``); lo que la excavación sigue cortando en un hueco, ``dd.hole_restricted``; y el hallazgo de RF-031-24, por las máscaras
rectangulares de ``dump_data`` (``rect_mask``).

- **El estado de un periodo** (RF-031-17): la superficie del destino con el volumen acumulado que le colocó el balance, a ≤ 0,1 % (D-9), **nunca más que su capacidad**, en la **ventana** del
  destino con ``NaN`` fuera y sobre la misma rejilla (``check_pair``); el destino sin nada colocado no da superficie (y lo dice una nota); lo que pasa de la capacidad se rechaza (no se crea
  ningún estado) y lo que pasa por el redondeo, no; **ninguna entrada cambia** (hash) y repetir da los mismos bits.
- **El relleno de hueco** (RF-031-18): el estado de un periodo se apoya en el hueco **de ese periodo** y no rellena donde la excavación sigue; antes de excavar no hay capacidad; después de
  su último periodo conserva el último apoyo.
- **El hallazgo** (RF-031-24): un destino que cubre celdas que corta la excavación de un periodo **posterior** da su aviso con el destino, el periodo, el área (m²), el volumen (m³) y el lugar, sin
  contar dos veces una celda que corten dos periodos y **sin tocar la excavación**; sin excavaciones (sin plan de la 022) no hay nada que comprobar.
- **La tabla del balance** (``res_bal_``): ``design`` no importa ``reserves`` y lee las filas ``cumulative_m3`` de cada destino por su nombre de columna.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import sqlite3
import unittest
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design import test_dump_domain as td
from tests.unit.design import test_dump_hole as th

stage_mod = import_geoblender("design.dump_stage_store")
store_mod = import_geoblender("design.dump_store")
model = import_geoblender("design.dump_model")
messages = import_geoblender("design.messages")
surface_mod = import_geoblender("design.dump_surface")

E_M = 0.02
"""El espesor mínimo de la 012 (``res.verify.min_thickness_m``)."""
CROWN_M = 1027.0
CELL = dd.CELL_M
AREA = CELL * CELL
TOLERANCE = 1e-3
"""D-9: el volumen de un estado a ≤ 0,1 % del pedido."""
PERIODS = ("p1", "p2", "p3")


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


def exterior_job(**changes: Any) -> Any:
    """El destino exterior de 200 m (coronación máxima 1.027 m, espesor mínimo 0,02 m) sobre el terreno llano de 120 × 120 celdas de 2 m."""
    job = td.make_job(td.make_spec(max_crown_m=CROWN_M, metric="exact", **changes))
    return dataclasses.replace(job, min_thickness_m=E_M)


def collecting(found: dict[tuple[str, str], tuple[Any, np.ndarray]]) -> Any:
    """Un ``sink`` que guarda la ventana y la superficie de cada estado que se le da (lo que haría escribir el GeoTIFF)."""

    def sink(dump: str, period: str, window: Any, surface: np.ndarray) -> Any:
        found[(dump, period)] = (window, np.array(surface, copy=True))
        return None
        yield  # un generador sin unidades de trabajo

    return sink


def rows_of(dump: str, volumes: dict[str, float]) -> tuple[Any, ...]:
    return tuple(model.StageRow(dump, period, volume) for period, volume in volumes.items())


def volume_of(window: Any, surface: np.ndarray, support: np.ndarray) -> float:
    """El volumen ``Σ (S − z)·A`` de un estado, sumado aparte (sin el código del cierre)."""
    return math.fsum((surface - support[window]).ravel().tolist()) * AREA


def run(job: Any, rows: tuple[Any, ...], periods: tuple[str, ...] = PERIODS, excavations: tuple[Any, ...] = ()) -> tuple[Any, dict[tuple[str, str], tuple[Any, np.ndarray]]]:
    kept: dict[tuple[str, str], tuple[Any, np.ndarray]] = {}
    outcome = stage_mod.compute_stage(model.StageJob((job,), rows, periods, excavations), sink=collecting(kept))
    return outcome, kept


class ExteriorStateTest(unittest.TestCase):
    """RF-031-17: el estado de cada periodo de una escombrera exterior."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = exterior_job()
        cls.own = store_mod.compute(cls.job)
        cls.capacity = cls.own.capacity_m3
        cls.volumes = {"p1": 100_000.0, "p2": 300_000.0, "p3": cls.capacity}
        cls.outcome, cls.kept = run(cls.job, rows_of("DMP-001", cls.volumes))

    def test_each_state_holds_the_volume_the_balance_placed_within_a_tenth_of_a_percent(self) -> None:
        """RF-031-17, RF-031-05, D-9: la superficie de cada periodo contiene el volumen acumulado que le colocó el balance a ≤ 0,1 % (sumado aparte, celda a celda) y la fila lleva ese volumen."""
        for period, wanted in self.volumes.items():
            with self.subTest(period=period):
                window, surface = self.kept[("DMP-001", period)]
                found = volume_of(window, surface, self.job.support)
                self.assertLessEqual(abs(found - wanted), TOLERANCE * wanted)
                self.assertEqual(self.outcome.row("DMP-001", period).volume_m3, wanted)

    def test_a_state_is_never_more_than_the_capacity(self) -> None:
        """RF-031-17: ningún estado pasa de la capacidad del destino (la última de su curva) y los volúmenes crecen con los periodos."""
        found = [volume_of(*self.kept[("DMP-001", period)], self.job.support) for period in PERIODS]
        self.assertTrue(all(value <= self.capacity * (1.0 + TOLERANCE) for value in found))
        self.assertEqual(found, sorted(found))

    def test_the_state_at_the_capacity_is_the_surface_of_the_dump_at_its_capacity(self) -> None:
        """RF-031-17: el estado con todo lo colocado es la superficie del propio destino a su capacidad máxima, bit a bit."""
        window, surface = self.kept[("DMP-001", "p3")]
        self.assertEqual(window, self.own.window)
        self.assertEqual(digest(surface), digest(self.own.surface))

    def test_the_whole_grid_has_nan_outside_the_window_and_the_same_grid_as_the_project(self) -> None:
        """RF-031-17, T-3 del plan 022: la rejilla que se escribe es **la del proyecto** (``check_pair`` exige la misma bit a bit) con ``NaN`` fuera de la ventana del destino y el estado dentro."""
        window, surface = self.kept[("DMP-001", "p2")]
        whole = stage_mod.whole_stage(self.job.grid, window, surface)
        self.assertEqual(whole.shape, self.job.grid.shape)
        self.assertEqual(whole.dtype, np.float64)
        outside = np.ones(whole.shape, dtype=bool)
        outside[window] = False
        self.assertTrue(np.isnan(whole[outside]).all())
        self.assertEqual(digest(whole[window]), digest(surface))
        self.assertLess(window[0].stop - window[0].start, whole.shape[0], "la ventana es más pequeña que la rejilla")

    def test_the_row_completes_with_the_bench_the_shift_the_area_the_height_and_the_crown(self) -> None:
        """RF-031-17, A13: la fila completa lleva el ancla del banco parcial, su desplazamiento δ (≥ 0), el área, la altura máxima y la cota de coronación de **su** superficie."""
        for period in PERIODS:
            with self.subTest(period=period):
                row = self.outcome.row("DMP-001", period)
                window, surface = self.kept[("DMP-001", period)]
                rise = surface - self.job.support[window]
                self.assertTrue(row.done)
                self.assertGreaterEqual(row.shift_m, 0.0)
                self.assertAlmostEqual(row.height_max_m, float(rise.max()), places=9)
                self.assertAlmostEqual(row.crown_m, float(surface.max()), places=9)
                self.assertAlmostEqual(row.area_m2, float(np.count_nonzero(rise > E_M)) * AREA, places=6)
                self.assertEqual((row.anchor_m - dd.GROUND_M) % dd.PROFILE.h_m, 0.0, "el ancla es una cota z₀ + k·h")

    def test_the_figures_have_the_scope_of_the_dump_and_the_period_and_the_volume_of_the_surface(self) -> None:
        """RF-031-19, RF-031-17: cuatro cifras por estado (volumen, área, altura y coronación) con el ámbito ``{dump, period}``; el volumen es el de la superficie, no el pedido."""
        for period in PERIODS:
            found = {item.key: item for item in self.outcome.figures if dict(item.scope) == {"dump": "DMP-001", "period": period}}
            self.assertEqual(set(found), {"des.stage_volume_m3", "des.stage_area_m2", "des.stage_height_max_m", "des.stage_crown_m"})
            window, surface = self.kept[("DMP-001", period)]
            self.assertAlmostEqual(found["des.stage_volume_m3"].value, volume_of(window, surface, self.job.support), delta=1e-6 * self.volumes[period])
            self.assertEqual(found["des.stage_volume_m3"].unit, "m3")

    def test_nothing_placed_gives_no_surface_and_a_note(self) -> None:
        """RF-031-17: un destino sin nada colocado en un periodo no da superficie ni cifras: su fila sin los datos del cálculo y una nota con el destino y el periodo."""
        outcome, kept = run(self.job, rows_of("DMP-001", {"p1": 0.0, "p2": 50_000.0}), ("p1", "p2"))
        self.assertEqual(set(kept), {("DMP-001", "p2")})
        row = outcome.row("DMP-001", "p1")
        self.assertFalse(row.done)
        self.assertEqual((row.volume_m3, row.crown_m, row.area_m2), (0.0, None, None))
        self.assertEqual([item.code for item in outcome.notices], ["des.dump_stage_empty"])
        self.assertIn("p1", outcome.notices[0].text("es"))
        self.assertFalse([item for item in outcome.figures if dict(item.scope).get("period") == "p1"])

    def test_more_than_the_capacity_is_refused_and_the_rounding_of_a_sum_is_not(self) -> None:
        """RF-031-17: un volumen acumulado que pasa de la capacidad es ``des.dump_stage_over_capacity`` (con el destino, el periodo, el volumen y la capacidad) y no se crea ningún estado; el que la
        pasa por el redondeo de una suma (10⁻¹⁰ relativo) se toma por la capacidad."""
        with self.assertRaises(messages.DesignError) as caught:
            run(self.job, rows_of("DMP-001", {"p1": 1000.0, "p2": self.capacity * 1.01}), ("p1", "p2"))
        self.assertEqual(caught.exception.code, "des.dump_stage_over_capacity")
        for language in ("es", "en"):
            text = caught.exception.text_in(language)
            self.assertNotIn("{", text)
            self.assertIn("p2", text)
        outcome, kept = run(self.job, rows_of("DMP-001", {"p1": self.capacity * (1.0 + 1e-10)}), ("p1",))
        self.assertEqual(digest(kept[("DMP-001", "p1")][1]), digest(self.own.surface))
        self.assertTrue(outcome.row("DMP-001", "p1").done)

    def test_no_input_changes_and_repeating_gives_the_same_bits(self) -> None:
        """Principio 7, RF-031-17: pedir un estado no modifica el apoyo ni ningún dato de lo leído, y repetir da **los mismos bits**."""
        before = digest(self.job.support)
        again, kept = run(self.job, rows_of("DMP-001", self.volumes))
        self.assertEqual(digest(self.job.support), before)
        for key, (window, surface) in self.kept.items():
            self.assertEqual((kept[key][0], digest(kept[key][1])), (window, digest(surface)))
        self.assertEqual([(item.key, dict(item.scope), item.value) for item in again.figures], [(item.key, dict(item.scope), item.value) for item in self.outcome.figures])
        self.assertEqual(again.rows, self.outcome.rows)

    def test_the_steps_report_progress_and_closing_them_leaves_nothing(self) -> None:
        """RF-031-23, RF-015-29: por pasos, con progreso por periodo; cerrar a mitad no entrega ningún estado más."""
        kept: dict[tuple[str, str], tuple[Any, np.ndarray]] = {}
        work = stage_mod.stage_steps(model.StageJob((self.job,), rows_of("DMP-001", self.volumes), PERIODS), sink=collecting(kept), budget_s=0.0)
        steps = 0
        for step in work:
            steps += 1
            if ("DMP-001", "p1") in kept:
                break
        work.close()
        self.assertGreater(steps, 2)
        self.assertNotIn(("DMP-001", "p3"), kept)

    def test_a_job_that_is_not_a_stage_job_is_a_program_error(self) -> None:
        with self.assertRaises(TypeError):
            next(stage_mod.stage_steps("no es un trabajo"))  # type: ignore[arg-type]


class HoleStateTest(unittest.TestCase):
    """RF-031-18: el estado de un relleno de hueco se apoya en el hueco **del periodo** y no rellena donde la excavación sigue."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.case = dd.hole()
        cls.before = dd.flat_terrain(th.ROWS, th.COLS)
        cls.job = th.job_of((cls.before, *cls.case.supports), ("p0", "p1", "p2", "p3"))
        cls.hole = th.hole_mod.compute_hole(cls.job)
        cls.cap = {item.period: item.capacity_m3 for item in cls.hole.periods}
        cls.periods = ("p0", "p1", "p2", "p3", "p4")
        cls.volumes = {"p1": 0.5 * cls.cap["p1"], "p2": 0.6 * cls.cap["p2"], "p3": 0.5 * cls.cap["p3"], "p4": 0.5 * cls.cap["p3"]}
        cls.outcome, cls.kept = run(cls.job, rows_of("DMP-001", cls.volumes), cls.periods)

    def test_the_state_of_a_period_holds_its_volume_on_the_support_of_that_period(self) -> None:
        """RF-031-18, RF-031-17: el volumen acumulado de cada periodo cabe en **el hueco de ese periodo** (su capacidad): contiene lo pedido a ≤ 0,1 % **sobre la excavación de ese periodo**."""
        supports = {"p1": self.case.supports[0], "p2": self.case.supports[1], "p3": self.case.supports[2], "p4": self.case.supports[2]}
        for period, wanted in self.volumes.items():
            with self.subTest(period=period):
                window, surface = self.kept[("DMP-001", period)]
                self.assertLessEqual(abs(volume_of(window, surface, supports[period]) - wanted), TOLERANCE * wanted)

    def test_it_does_not_fill_where_the_excavation_goes_on(self) -> None:
        """RF-031-18: donde la excavación **sigue** después del periodo la superficie es el apoyo del periodo, bit a bit (ni un metro cúbico)."""
        for period, support in (("p1", self.case.supports[0]), ("p2", self.case.supports[1])):
            with self.subTest(period=period):
                window, surface = self.kept[("DMP-001", period)]
                restricted = dd.hole_restricted(self.case, support)
                self.assertTrue(restricted.any())
                self.assertTrue(np.array_equal(surface[restricted[window]], support[window][restricted[window]]))

    def test_the_capacity_of_a_period_is_that_of_its_own_hole_so_before_the_excavation_it_is_zero(self) -> None:
        """RF-031-18: antes de excavar la capacidad es 0: un volumen colocado ahí es ``des.dump_stage_over_capacity`` (con capacidad 0) y 0 no da superficie."""
        with self.assertRaises(messages.DesignError) as caught:
            run(self.job, rows_of("DMP-001", {"p0": 1000.0}), self.periods)
        self.assertEqual(caught.exception.code, "des.dump_stage_over_capacity")
        self.assertEqual(caught.exception.values["capacity"], 0.0)
        outcome, kept = run(self.job, rows_of("DMP-001", {"p0": 0.0}), self.periods)
        self.assertEqual((kept, outcome.row("DMP-001", "p0").done), ({}, False))

    def test_more_than_the_capacity_of_the_period_is_refused_even_if_a_later_period_holds_more(self) -> None:
        """RF-031-17, RF-031-18: la capacidad de P2 es menor que la de P1 y la de P3, mayor: un volumen que cabría en P3 pero no en P2 se rechaza en P2."""
        self.assertLess(self.cap["p2"], self.cap["p3"])
        with self.assertRaises(messages.DesignError) as caught:
            run(self.job, rows_of("DMP-001", {"p2": 0.5 * (self.cap["p2"] + self.cap["p3"])}), self.periods)
        self.assertEqual(caught.exception.code, "des.dump_stage_over_capacity")

    def test_after_its_last_period_it_keeps_the_last_support(self) -> None:
        """RF-031-18: un periodo del balance sin apoyo propio (después del último) toma el último apoyo del hueco: P4 da lo mismo que P3 con el mismo volumen."""
        self.assertEqual(digest(self.kept[("DMP-001", "p3")][1]), digest(self.kept[("DMP-001", "p4")][1]))


def excavation(period: str, rect: dd.Rect, depth_m: float, name: str = "") -> Any:
    """La excavación de ``period``: el terreno llano rebajado ``depth_m`` en ``rect`` (con ``NaN`` fuera de una ventana más grande que la rejilla entera: aquí, entera)."""
    z = dd.flat_terrain()
    z[dd.rect_mask(rect, dd.FLAT_ROWS, dd.FLAT_COLS, CELL)] -= depth_m
    return model.PeriodSurface(period, z, name or f"exc_{period}")


class FindingTest(unittest.TestCase):
    """RF-031-24: un destino que cubre lo que corta la excavación de un periodo posterior da su aviso; sin plan de la 022 no hay nada que comprobar."""

    CUT_A = dd.Rect(100.0, 100.0, 140.0, 140.0)
    CUT_B = dd.Rect(100.0, 100.0, 160.0, 140.0)

    @classmethod
    def setUpClass(cls) -> None:
        cls.job = exterior_job()
        cls.volumes = {"p1": 300_000.0, "p2": 400_000.0, "p3": 500_000.0}
        cls.excavations = (excavation("p2", cls.CUT_A, 5.0), excavation("p3", cls.CUT_B, 5.0))
        cls.before = (digest(*(item.surface for item in cls.excavations)), digest(cls.job.support))
        cls.outcome, cls.kept = run(cls.job, rows_of("DMP-001", cls.volumes), PERIODS, cls.excavations)

    def found(self, period: str, later: str) -> Any:
        mine = [item for item in self.outcome.findings if (item.period, item.values["later"]) == (period, later)]
        self.assertEqual(len(mine), 1, [(item.period, item.values["later"]) for item in self.outcome.findings])
        return mine[0]

    def test_the_dump_that_covers_what_a_later_period_cuts_says_the_area_the_volume_and_the_place(self) -> None:
        """RF-031-24: en p1 el destino cubre los 1.600 m² (40 × 40 m) que corta p2: el área, el volumen que pisa (la suma de lo que sube el relleno ahí, sumada aparte) y el lugar, dentro del corte."""
        item = self.found("p1", "p2")
        window, surface = self.kept[("DMP-001", "p1")]
        cut = dd.rect_mask(self.CUT_A, dd.FLAT_ROWS, dd.FLAT_COLS, CELL)[window]
        self.assertEqual(item.code, "des.dump_stage_over_cut")
        self.assertEqual(item.dump, "DMP-001")
        self.assertAlmostEqual(item.area_m2, 1600.0)
        self.assertAlmostEqual(item.volume_m3, math.fsum((surface - self.job.support[window])[cut].tolist()) * AREA, delta=1e-6 * item.volume_m3)
        x, y = item.place
        self.assertTrue(td.ABS[0] + 100.0 <= x <= td.ABS[0] + 140.0 and td.ABS[1] + 100.0 <= y <= td.ABS[1] + 140.0)
        self.assertEqual(item.severity, "warning")
        self.assertFalse(item.needs_confirmation)

    def test_a_cell_that_two_later_periods_cut_is_counted_once_in_the_earliest(self) -> None:
        """RF-031-24: lo que cortan p2 y p3 a la vez se cuenta en p2; p3 solo suma lo que añade (60 × 40 m menos los 40 × 40 m de p2: 800 m²); el total de p1 no se cuenta dos veces."""
        self.assertAlmostEqual(self.found("p1", "p3").area_m2, 800.0)
        self.assertAlmostEqual(sum(item.area_m2 for item in self.outcome.findings if item.period == "p1"), 2400.0)

    def test_only_later_periods_count(self) -> None:
        """RF-031-24: en p2 solo cuenta la excavación de p3 (la de p2 es de su periodo) y en p3 no hay ninguno posterior."""
        self.assertEqual(sorted((item.period, item.values["later"]) for item in self.outcome.findings), [("p1", "p2"), ("p1", "p3"), ("p2", "p3")])

    def test_no_excavations_means_nothing_to_check(self) -> None:
        """RF-031-24: sin un plan de la 022 en la versión (sin excavaciones) no hay hallazgo."""
        outcome, _kept = run(self.job, rows_of("DMP-001", self.volumes), PERIODS)
        self.assertEqual(outcome.findings, ())

    def test_an_excavation_that_does_not_cut_below_the_support_is_not_a_cut(self) -> None:
        """RF-031-24: una excavación que no baja del apoyo más del espesor mínimo (ni hay dato: ``NaN``) no corta nada."""
        flat = model.PeriodSurface("p2", dd.flat_terrain(), "plana")
        nan = dd.flat_terrain()
        nan[:] = np.nan
        outcome, _kept = run(self.job, rows_of("DMP-001", {"p1": 300_000.0}), PERIODS, (flat, model.PeriodSurface("p3", nan, "sin dato")))
        self.assertEqual(outcome.findings, ())

    def test_the_text_is_in_both_languages_without_markers_and_nothing_is_changed(self) -> None:
        """RF-031-24, D-4: el aviso se lee en español y en inglés sin marcadores, no declara restricciones ni cambia la excavación (hash de las entradas)."""
        item = self.found("p1", "p2")
        for language in ("es", "en"):
            text = item.text(language)
            self.assertNotIn("{", text)
            self.assertIn("p2", text)
        self.assertEqual((digest(*(entry.surface for entry in self.excavations)), digest(self.job.support)), self.before)

    def test_the_hole_that_does_not_fill_where_the_excavation_goes_on_has_no_finding(self) -> None:
        """RF-031-24 con RF-031-18: un relleno de hueco no cubre lo que sigue excavándose, así que la excavación de los periodos siguientes no corta lo que rellena."""
        case = dd.hole()
        job = th.job_of((dd.flat_terrain(th.ROWS, th.COLS), *case.supports), ("p0", "p1", "p2", "p3"))
        capacity = th.hole_mod.compute_hole(job)
        cap = {item.period: item.capacity_m3 for item in capacity.periods}
        later = tuple(model.PeriodSurface(code, surface, f"exc_{code}") for code, surface in zip(("p2", "p3"), case.supports[1:], strict=True))
        outcome, _kept = run(job, rows_of("DMP-001", {"p1": 0.5 * cap["p1"]}), ("p0", "p1", "p2", "p3"), later)
        self.assertEqual(outcome.findings, ())


def balance_table(rows: list[tuple[Any, ...]]) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute('CREATE TABLE "res_bal_plan_a_v01" (fid INTEGER PRIMARY KEY, period TEXT NOT NULL, cumulative INTEGER NOT NULL, dump TEXT, unit TEXT, quantity TEXT NOT NULL, value DOUBLE, '
                 "unit_code TEXT NOT NULL, note TEXT)")
    conn.executemany('INSERT INTO "res_bal_plan_a_v01" (period, cumulative, dump, unit, quantity, value, unit_code, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)', rows)
    return conn


class BalanceRowsTest(unittest.TestCase):
    """``design`` no importa ``reserves`` (P-2): lee de la tabla larga del balance los volúmenes acumulados de cada destino por el nombre de sus columnas."""

    def test_the_cumulative_volume_of_each_dump_and_period_and_the_periods_in_order(self) -> None:
        """RF-031-17: de ``res_bal_`` salen los periodos en su orden y, por destino y periodo, el volumen colocado acumulado (``cumulative_m3``); no las demás filas ni lo acumulado de todo el plan."""
        conn = balance_table([
            ("ene", 0, None, "u1", "insitu_m3", 100.0, "m3", None), ("ene", 0, "DMP-001", None, "placed_m3", 40.0, "m3", None), ("ene", 0, "DMP-001", None, "cumulative_m3", 40.0, "m3", None),
            ("ene", 0, "DMP-002", None, "cumulative_m3", 0.0, "m3", None), ("ene", 1, None, None, "placed_m3", 40.0, "m3", None),
            ("feb", 0, "DMP-001", None, "cumulative_m3", 100.0, "m3", None), ("feb", 0, "DMP-002", None, "cumulative_m3", 25.0, "m3", None), ("feb", 1, None, None, "cumulative_m3", 125.0, "m3", None)])
        periods, rows = stage_mod.balance_stage_rows(conn, "res_bal_plan_a_v01")
        self.assertEqual(periods, ("ene", "feb"))
        self.assertEqual([(item.dump, item.period, item.volume_m3) for item in rows],
                         [("DMP-001", "ene", 40.0), ("DMP-002", "ene", 0.0), ("DMP-001", "feb", 100.0), ("DMP-002", "feb", 25.0)])

    def test_a_row_without_value_is_not_a_placed_volume(self) -> None:
        """RF-031-10: sin K el balance no da lo colocado (``NULL``): esa fila no es un volumen y no se supone ninguno."""
        conn = balance_table([("ene", 0, "DMP-001", None, "cumulative_m3", None, "m3", "res.balance_k_missing"), ("feb", 0, "DMP-001", None, "cumulative_m3", 5.0, "m3", None)])
        periods, rows = stage_mod.balance_stage_rows(conn, "res_bal_plan_a_v01")
        self.assertEqual((periods, [(item.dump, item.period) for item in rows]), (("ene", "feb"), [("DMP-001", "feb")]))

    def test_the_name_of_the_table_is_checked(self) -> None:
        with self.assertRaises(ValueError):
            stage_mod.balance_stage_rows(balance_table([]), 'x"; DROP TABLE y; --')


class RequestAndTableTest(unittest.TestCase):
    """La petición de los estados, sus ajustes y su tabla."""

    def test_the_request_round_trips_through_the_settings(self) -> None:
        """RF-031-17, RF-009-11: los ajustes de la operación repiten la petición (nombre, balance, destinos, periodos y excavaciones), sin rutas."""
        asked = stage_mod.StageRequest("Estado del plan A", "res_bal_plan_a", ("DMP-001",), ("p1", "p2"), (("p2", "res_exc_x_p2"),))
        settings = asked.settings()
        self.assertEqual(stage_mod.StageRequest.from_settings({**settings, "dumps": []}), asked)
        for key in ("name", "balance", "requested", "excavations"):
            self.assertIn(key, settings)

    def test_the_settings_without_what_the_request_needs_are_a_value_error(self) -> None:
        for bad in ({}, {"name": "x"}, {"name": "x", "balance": ""}, {"name": 3, "balance": "b"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                stage_mod.StageRequest.from_settings(bad)

    def test_the_table_has_a_row_per_state_with_what_the_calculation_added_and_a_row_per_finding(self) -> None:
        """RF-031-17, RF-031-24, HT-3: la tabla ``des_dsr_`` lleva una fila por estado (destino, periodo, volumen del balance, el de la superficie, ancla, δ, área, altura y coronación) y **una por
        hallazgo** con la columna «hallazgo»; el estado sin superficie, con sus datos vacíos."""
        job = exterior_job()
        outcome, _kept = run(job, rows_of("DMP-001", {"p1": 0.0, "p2": 300_000.0}), ("p1", "p2", "p3"), (excavation("p3", FindingTest.CUT_A, 5.0),))
        rows = stage_mod.stage_table_rows(outcome)
        names = [column.name for column in import_geoblender("design.store").columns_of("des.dump_stage", "dsr")]
        self.assertTrue(all(len(row) == len(names) for row in rows))
        states = [dict(zip(names, row, strict=True)) for row in rows if row[names.index("finding")] == ""]
        findings = [dict(zip(names, row, strict=True)) for row in rows if row[names.index("finding")] != ""]
        self.assertEqual([(item["dump"], item["period"]) for item in states], [("DMP-001", "p1"), ("DMP-001", "p2")])
        self.assertEqual((states[0]["volume_m3"], states[0]["crown_m"], states[0]["surface_m3"]), (0.0, None, None))
        self.assertEqual(states[1]["volume_m3"], 300_000.0)
        self.assertLessEqual(abs(states[1]["surface_m3"] - 300_000.0), TOLERANCE * 300_000.0)
        self.assertEqual([(item["finding"], item["period"], item["later"]) for item in findings], [("des.dump_stage_over_cut", "p2", "p3")])
        self.assertAlmostEqual(findings[0]["area_m2"], 1600.0)
        self.assertIn("p3", findings[0]["detail"])


if __name__ == "__main__":
    unittest.main()
