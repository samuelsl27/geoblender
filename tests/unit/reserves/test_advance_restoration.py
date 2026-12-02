# SPDX-License-Identifier: GPL-3.0-or-later
"""La restauración progresiva en el MDT de cada avance (spec 022, T17; HU-022-3; RF-022-16, RF-022-23 en parte; plan 022 §5.4 A10, H-11; ADR-0034; CE-022-05, parte sin proyecto).

Sobre la capa horizontal homogénea de ``tests.support.advance_case`` (dominio de 100 × 100 m, celdas de 0,5 m, UTM, un frente por azimut 90° con su línea de arranque en el borde oeste;
cuatro periodos de 150.000 m³: la cresta en 44,57, 63,98, 82,73 y 101,50 m) con la excavación **calibrada**, el MDT de cada periodo lleva la restauración (paso ``restoration``):

- en cada celda excavada con ``R > E`` y la cresta a **más** del retraso (``u = d − s > lag``): ``mín(R, E + (u − lag)·tan(ángulo))``, una rampa de relleno al ángulo de transición hasta
  ``R``; el área restaurada (celdas que llegan a ``R``), la de la transición y la **del periodo** (las que pasan a ``R`` menos las ya restauradas) salen **a mano**: con el retraso por
  detrás de la escalera (55 m: la excavación es la final) la rampa es ``1.020 + (u − 55)·tan 60°`` y llega a ``R`` (1.050) a ``30/tan 60° = 17,32 m`` más allá;
- una celda con ``R ≤ E`` (o sin dato) no se corta; lo restaurado **se mantiene** al avanzar aunque la rampa baje (un caso con la cara de banco más empinada que el ángulo);
- sin superficie restaurada: **sin restauración y con aviso** (``res.advance_no_restored``), no un error; sin retraso o sin ángulo (o fuera de rango) cuando se pide restaurar: **rechazo**;
- dos frentes con dominios distintos, cada uno con **su** distancia a la cresta;
- ninguna entrada cambia (hash), mismas entradas y mismos bits, y cerrar a mitad no deja nada.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import unittest
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support import plan_data as pdata
from tests.support.package import import_geoblender

compose = import_geoblender("reserves.advance_compose")
fronts = import_geoblender("reserves.advance_fronts")
model = import_geoblender("reserves.plan_model")
res_messages = import_geoblender("reserves.messages")
core_params = import_geoblender("core.params")
surface = import_geoblender("design.advance_surface")

CELL = case_data.CELL_M2
GROUND = case_data.GROUND
FLOOR = case_data.FLOOR
PRODUCTION = 150000.0
LAG = 55.0
ANGLE = 60.0
LEVEL = 1050.0
TWO_LAG = 40.0
"""El retraso de la prueba de dos frentes (m): con 30 % y 70 % de 100.000 m³ las crestas no llegan tan lejos."""
ROW_CELLS = 200
"""Las filas de celdas de un dominio de 100 m de ancho."""
TAN = math.tan(math.radians(ANGLE))
RISE = (LEVEL - FLOOR) / TAN
"""La longitud de la rampa (m): lo que tarda en subir de la final a la restaurada: 30/tan 60° = 17,32 m."""


def bits(values: np.ndarray) -> bytes:
    return np.ascontiguousarray(values, dtype=np.float64).tobytes()


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(bits(array))
    return sha.hexdigest()


def plane(level: float, shape: tuple[int, int]) -> np.ndarray:
    return np.full(shape, level, dtype=np.float64)


def restored_job(job: Any, restored: np.ndarray | None, lag: float | None = LAG, angle: float | None = ANGLE) -> Any:
    """El trabajo con la superficie restaurada y el retraso y el ángulo del plan."""
    plan = dataclasses.replace(job.plan, restore_lag_m=lag, restore_angle_deg=angle)
    return dataclasses.replace(job, plan=plan, restored=restored)


def by_front(case_fronts: dict[str, tuple[float, float, float, float]], calibration: Any, period: str) -> list[tuple[str, tuple[float, float, float, float], float]]:
    return [(code, box, calibration.result(code, period).position_m) for code, box in case_fronts.items()]


def hand_mdt(job: Any, calibration: Any, boxes: dict[str, tuple[float, float, float, float]], lag: float, angle: float, restored: np.ndarray, *, keep: bool = True
             ) -> list[dict[str, Any]]:
    """El MDT de cada periodo **a mano**: la excavación es la escalera de ``plan_data`` a la distancia ``u = d − s`` de la posición calibrada ``d`` de su frente (``s`` desde el
    borde oeste de su dominio), la restauración ``mín(R, E + (u − lag)·tan)`` donde ``E < partida``, ``R > E`` y ``u > lag`` (mayor que la de los periodos anteriores si ``keep``)
    y el MDT, ``máx(E, restauración)``; con el área y el volumen de la restauración, las celdas que llegan a ``R`` y las que están a medio camino."""
    x, y = case_data.cell_centers()
    tangent = math.tan(math.radians(angle))
    kept = np.full(x.shape, np.nan)
    reached_before = 0
    found = []
    for period in job.plan.periods:
        excavated = np.full(x.shape, GROUND)
        distance = np.full(x.shape, np.nan)
        for code, (x0, x1, y0, y1), position in by_front(boxes, calibration, period.code):
            inside = (x > x0) & (x < x1) & (y > y0) & (y < y1)
            columns = {float(value): GROUND - pdata.depth_by_hand(position - (float(value) - x0), case_data.PROFILE, case_data.Z_REF, GROUND, FLOOR) for value in np.unique(x[inside])}
            excavated[inside] = [columns[float(value)] for value in x[inside]]
            distance[inside] = position - (x[inside] - x0)
        with np.errstate(invalid="ignore"):
            now = np.where((excavated < GROUND) & (restored > excavated) & (distance > lag), np.minimum(restored, excavated + (distance - lag) * tangent), np.nan)
        if keep:
            now = np.where(np.isnan(now), kept, np.where(np.isnan(kept), now, np.maximum(now, kept)))
        kept = now
        mdt = np.where(np.isfinite(now), np.maximum(excavated, now), excavated)
        with np.errstate(invalid="ignore"):
            reached = np.isfinite(now) & (now >= restored)
        found.append(dict(mdt=mdt, excavated=excavated, layer=now, area=float(np.count_nonzero(np.isfinite(now))) * CELL,
                          volume=float(np.nansum(now - excavated)) * CELL, restored=float(np.count_nonzero(reached)) * CELL,
                          new=float(np.count_nonzero(reached) - reached_before) * CELL,
                          transition=float(np.count_nonzero(np.isfinite(now) & ~reached)) * CELL))
        reached_before = int(np.count_nonzero(reached))
    return found


SINGLE = {"f1": (10.0, 110.0, 10.0, 110.0)}


class _Calibrated(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.case = case_data.make_case(magnitude="m3", production=PRODUCTION, tolerance_pct=0.01)
        cls.calibration = fronts.calibrate_plan(cls.case.job)
        cls.shape = cls.case.job.grid.shape
        cls.positions = [cls.calibration.result("f1", period.code).position_m for period in cls.case.job.plan.periods]

    def job(self, restored: np.ndarray | None = None, lag: float | None = LAG, angle: float | None = ANGLE) -> Any:
        return restored_job(self.case.job, plane(LEVEL, self.shape) if restored is None else restored, lag, angle)


class ClosedFormTest(_Calibrated):
    """RF-022-16, CE-022-05: con el retraso por detrás de la escalera la excavación es la final y la cuenta es cerrada."""

    def test_the_positions_are_the_calibrated_ones(self) -> None:
        """La cuenta a mano parte de las posiciones calibradas (T14): 44,57, 63,98, 82,73 y 101,50 m (la rampa de abajo se cuenta sobre ellas)."""
        for found, expected in zip(self.positions, (44.57, 63.98, 82.73, 101.50), strict=True):
            self.assertAlmostEqual(found, expected, delta=0.01)

    def columns(self, position: float, farther_than: float) -> int:
        """Las columnas de celdas (``s = 0,25 + 0,5·i`` desde el arranque, ``i`` de 0 a 199) con ``s ≤ position − farther_than``."""
        return min(ROW_CELLS, max(0, math.floor((position - farther_than - 0.25) / 0.5 + 1e-9) + 1))

    def test_areas_and_volumes_of_the_restoration_are_the_closed_form(self) -> None:
        """Con retraso 55 m (la escalera llega a la final en 53,74 m: ``E = 1.020``), ángulo 60° y ``R = 1.050``: en cada periodo restauran (llegan a ``R``) las columnas con
        ``u ≥ 55 + 17,32``, el resto de las de ``u > 55`` es transición, el área restaurada **del periodo** es la diferencia con la del anterior, y el volumen que pone la restauración,
        la suma por celda de ``(rampa − 1.020)`` y ``30`` m de las restauradas (a mano, columna a columna)."""
        result = compose.compose(self.job(), self.calibration)
        reached_before = 0
        for index, (period, position) in enumerate(zip(result.periods, self.positions, strict=True)):
            full = self.columns(position, LAG + RISE)
            beyond = self.columns(position - 1e-9, LAG)  # s < position − lag (estricto: u > lag)
            step = {item.step: item for item in period.steps}["restoration"]
            self.assertEqual(period.restored_m2, full * ROW_CELLS * CELL, f"A{index + 1}")
            self.assertEqual(period.transition_m2, (beyond - full) * ROW_CELLS * CELL, f"A{index + 1}")
            self.assertEqual(period.restored_period_m2, (full - reached_before) * ROW_CELLS * CELL, f"A{index + 1}")
            self.assertEqual(step.area_m2, beyond * ROW_CELLS * CELL)
            ramp = sum((position - (0.25 + 0.5 * i) - LAG) * TAN for i in range(full, beyond))
            self.assertAlmostEqual(step.volume_m3, (ramp + full * (LEVEL - FLOOR)) * ROW_CELLS * CELL, delta=1e-6)
            reached_before = full
        self.assertEqual(result.periods[0].restored_m2, 0.0)  # A1 (d = 44,57 m): la cresta aún no pasó el retraso
        self.assertEqual({item.step: item for item in result.periods[0].steps}["restoration"].area_m2, 0.0)
        self.assertGreater(result.periods[3].restored_period_m2, 0.0)
        self.assertEqual(result.periods[3].restored_m2 - result.periods[2].restored_m2, result.periods[3].restored_period_m2)

    def test_the_transition_is_a_ramp_at_the_transition_angle(self) -> None:
        """En el MDT del último periodo, las celdas de la transición forman una rampa de pendiente ``tan 60°`` (a ≤ 10⁻⁹) y de **17,32 m** de longitud (a una celda), que acaba en las
        celdas restauradas a ``R`` (1.050 m): la excavación a 1.020 m, la rampa por encima (a mano)."""
        last = compose.compose(self.job(), self.calibration).periods[3]
        row = last.mdt[100]  # una fila del dominio (y ≈ 70 m)
        s = (np.arange(row.size) + 0.5) * 0.5 - 10.0
        position = self.positions[3]
        domain = (s > 0.0) & (s < 100.0)
        trans = domain & (s < position - LAG) & (row < LEVEL)
        self.assertGreater(int(trans.sum()), 30)
        self.assertTrue(np.all(np.diff(np.flatnonzero(trans)) == 1))  # contigua
        slope = -np.diff(row[trans]) / 0.5  # la rampa baja al alejarse del arranque: u decrece
        np.testing.assert_allclose(slope, TAN, atol=1e-9, rtol=0)
        self.assertAlmostEqual(float(trans.sum()) * 0.5, RISE, delta=0.5 + 1e-9)  # 17,32 m, a una celda
        full = domain & (s < position - LAG) & (row == LEVEL)  # (la berma de 1.050 m de la escalera está más allá de la cresta menos el retraso)
        self.assertEqual(int(full.sum()), self.columns(position, LAG + RISE))
        self.assertTrue(np.all(row[full] == LEVEL) and np.all(row[trans] > FLOOR))
        self.assertAlmostEqual(float(row[trans][-1]), FLOOR + (position - float(s[trans][-1]) - LAG) * TAN, delta=1e-9)

    def test_each_mdt_matches_the_hand_calculation_cell_by_cell(self) -> None:
        """CE-022-05: el MDT de cada periodo, la capa de la restauración y sus cifras coinciden celda a celda (a ≤ 10⁻⁹ m) con el cálculo a mano (la escalera de ``plan_data``)."""
        result = compose.compose(self.job(), self.calibration)
        found = hand_mdt(self.job(), self.calibration, SINGLE, LAG, ANGLE, plane(LEVEL, self.shape))
        for index, (period, expected) in enumerate(zip(result.periods, found, strict=True)):
            np.testing.assert_allclose(period.mdt, expected["mdt"], atol=1e-9, rtol=0, err_msg=f"A{index + 1}")
            step = {item.step: item for item in period.steps}["restoration"]
            self.assertEqual(step.area_m2, expected["area"], f"A{index + 1}")
            self.assertAlmostEqual(step.volume_m3, expected["volume"], delta=1e-6)
            self.assertEqual(period.restored_m2, expected["restored"])
            self.assertEqual(period.restored_period_m2, expected["new"])
            self.assertEqual(period.transition_m2, expected["transition"])
        direct = float(np.sum(result.periods[3].mdt - self.case.job.start)) * CELL
        self.assertAlmostEqual(result.periods[3].net_m3, direct, delta=1e-6)
        self.assertAlmostEqual(math.fsum(step.volume_m3 for step in result.periods[3].steps), direct, delta=1e-6)

    def test_outside_the_excavated_cells_the_mdt_is_the_start_bit_by_bit(self) -> None:
        """Lo que no se excava (delante de la cresta, fuera del dominio) no se restaura: el MDT es la partida bit a bit fuera de la caja del dominio."""
        result = compose.compose(self.job(), self.calibration)
        x, y = case_data.cell_centers()
        outside = ~((x > 10.0) & (x < 110.0) & (y > 10.0) & (y < 110.0))
        for period in result.periods:
            self.assertEqual(bits(period.mdt[outside]), bits(self.case.job.start[outside]))


class KeepTest(_Calibrated):
    """RF-022-16: lo restaurado se mantiene al avanzar: el MDT no «des-restaura»."""

    def test_what_was_restored_in_a_period_is_still_in_the_next(self) -> None:
        """Con retraso 40 m (dentro de la escalera: la cara de banco, más empinada que 45°, baja más de lo que la rampa sube) y ``R`` a la cota de partida: la rampa **sola** baja en
        el periodo siguiente en algunas celdas (el caso prueba algo), pero el MDT de un periodo nunca está por debajo del anterior donde ya había restauración, y todo coincide con la
        cuenta a mano con la restauración mantenida."""
        lag, angle, level = 40.0, 45.0, GROUND
        job = restored_job(self.case.job, plane(level, self.shape), lag, angle)
        result = compose.compose(job, self.calibration)
        kept = hand_mdt(job, self.calibration, SINGLE, lag, angle, plane(level, self.shape))
        alone = hand_mdt(job, self.calibration, SINGLE, lag, angle, plane(level, self.shape), keep=False)
        dropped = 0
        for index in range(3):
            before, after = np.isfinite(alone[index]["layer"]), np.isfinite(alone[index + 1]["layer"])
            both = before & after
            dropped += int(np.count_nonzero(alone[index + 1]["layer"][both] < alone[index]["layer"][both] - 1e-9))
        self.assertGreater(dropped, 0, "el caso no prueba nada: la rampa sola no baja nunca")
        for index, (period, expected) in enumerate(zip(result.periods, kept, strict=True)):
            np.testing.assert_allclose(period.mdt, expected["mdt"], atol=1e-9, rtol=0, err_msg=f"A{index + 1}")
        for index in range(3):
            restored = np.isfinite(kept[index]["layer"])
            self.assertTrue(np.all(result.periods[index + 1].mdt[restored] >= result.periods[index].mdt[restored] - 1e-12))
            self.assertLessEqual(result.periods[index].restored_m2, result.periods[index + 1].restored_m2)  # el área restaurada no baja


class NotCutTest(_Calibrated):
    def test_a_cell_with_the_restored_surface_below_the_excavation_or_without_data_is_not_cut(self) -> None:
        """RF-022-16: donde la restaurada está **por debajo** de la excavación (1.010 m bajo la final de 1.020 m) o **no tiene dato**, no se corta: el MDT es la excavación (1.020 m) y
        esas celdas no cuentan en el área; donde sí, la restauración de siempre."""
        restored = plane(LEVEL, self.shape)
        x, y = case_data.cell_centers()
        low = (x > 10.0) & (x < 20.0) & (y > 10.0) & (y < 110.0)
        empty = (x > 20.0) & (x < 30.0) & (y > 10.0) & (y < 110.0)
        restored[low] = 1010.0
        restored[empty] = np.nan
        result = compose.compose(self.job(restored), self.calibration)
        last = result.periods[3]
        self.assertTrue(np.all(last.mdt[low | empty] == FLOOR))
        expected = hand_mdt(self.job(restored), self.calibration, SINGLE, LAG, ANGLE, restored)
        np.testing.assert_allclose(last.mdt, expected[3]["mdt"], atol=1e-9, rtol=0)
        plain = compose.compose(self.job(), self.calibration).periods[3]
        self.assertEqual(plain.restored_m2 - last.restored_m2, 40 * ROW_CELLS * CELL)  # 20 columnas de 0,5 m de cada parche (10 m + 10 m), todas restauradas sin ellos
        self.assertEqual(int(np.count_nonzero(last.mdt != plain.mdt)), 40 * ROW_CELLS)


class WithoutRestoredTest(_Calibrated):
    """Sin superficie restaurada: sin restauración progresiva y con aviso (caso límite de la spec), sin error."""

    def test_without_a_restored_surface_the_mdt_has_no_restoration_and_the_plan_warns(self) -> None:
        """RF-022-16: ``restored = None`` da el MDT de la T16 (sin restauración, el paso con 0 m² y 0 m³) y **un** aviso ``res.advance_no_restored`` (``AdvanceFinding``, no un error);
        con retraso y ángulo declarados o sin ellos, igual; el aviso se escribe en español."""
        plain = compose.compose(self.case.job, self.calibration)
        for lag, angle in ((None, None), (LAG, ANGLE)):
            result = compose.compose(restored_job(self.case.job, None, lag, angle), self.calibration)
            self.assertEqual([bits(item.mdt) for item in result.periods], [bits(item.mdt) for item in plain.periods])
            self.assertEqual([item.steps for item in result.periods], [item.steps for item in plain.periods])
            self.assertEqual([item.restored_m2 for item in result.periods], [0.0] * 4)
            self.assertEqual(len(result.findings), 1)
            found = result.findings[0]
            self.assertEqual(found.code, "res.advance_no_restored")
            self.assertIsInstance(found, model.AdvanceFinding)
            self.assertIn("No hay superficie restaurada", res_messages.render(found.code, **found.values))
        self.assertEqual(plain.findings[0].code, "res.advance_no_restored")

    def test_with_a_restored_surface_there_is_no_warning(self) -> None:
        self.assertEqual(compose.compose(self.job(), self.calibration).findings, ())

    def test_explicit_restoration_layers_are_used_as_given(self) -> None:
        """T16: ``restored={periodo: Layer}`` sigue valiendo: se pone tal cual, sin derivar nada y sin aviso."""
        rows, cols = self.calibration.window
        layer = surface.Layer("restoration", "Restaurada", np.full((rows.stop - rows.start, cols.stop - cols.start), 1030.0), rows, cols)
        result = compose.compose(self.case.job, self.calibration, restored={"a4": layer})
        self.assertEqual(result.findings, ())
        self.assertGreater({item.step: item for item in result.periods[3].steps}["restoration"].area_m2, 0.0)
        self.assertEqual({item.step: item for item in result.periods[2].steps}["restoration"].area_m2, 0.0)


class MissingParametersTest(_Calibrated):
    """«El retraso y el ángulo sin valor ⇒ rechazo claro cuando se pide restaurar» (D-7: sin valor por defecto)."""

    def test_without_the_lag_or_the_angle_the_request_is_rejected_naming_the_key(self) -> None:
        for lag, angle, key, label in ((None, ANGLE, "res.plan.p.restore_lag_m", "Retraso de la restauración progresiva"),
                                       (LAG, None, "res.plan.p.restore_angle_deg", "Ángulo de transición de la restauración")):
            with self.assertRaises(res_messages.ResError) as caught:
                compose.compose(self.job(lag=lag, angle=angle), self.calibration)
            self.assertEqual(caught.exception.code, "res.advance_param_missing")
            self.assertEqual(caught.exception.value, key, "la clave sigue en el valor del error (el registro), no en el texto (T68, UI-08)")
            self.assertIn(label, caught.exception.text)
            self.assertNotIn(key, caught.exception.text)

    def test_values_out_of_range_are_rejected_with_their_range(self) -> None:
        for lag, angle in ((-1.0, ANGLE), (LAG, 0.0), (LAG, 90.0), (LAG, 120.0)):
            with self.assertRaises(core_params.ParamError):
                compose.compose(self.job(lag=lag, angle=angle), self.calibration)

    def test_nothing_is_asked_without_a_restored_surface(self) -> None:
        """Sin superficie restaurada no se pide ni el retraso ni el ángulo (no hay qué restaurar): solo el aviso."""
        compose.compose(restored_job(self.case.job, None, None, None), self.calibration)


class TwoFrontsTest(unittest.TestCase):
    """Cada frente usa **su** distancia a la cresta; los de varios frentes se combinan por dominio."""

    @classmethod
    def setUpClass(cls) -> None:
        south = case_data.rect_phase("S", 10.0, 110.0, 10.0, 60.0)
        north = case_data.rect_phase("N", 10.0, 110.0, 60.0, 110.0)
        cls.case = case_data.make_multi_case([case_data.FrontSpec("f1", (south,), 30.0), case_data.FrontSpec("f2", (north,), 70.0)], magnitude="m3", production=100000.0,
                                             tolerance_pct=0.01)
        cls.calibration = fronts.calibrate_plan(cls.case.job)
        cls.shape = cls.case.job.grid.shape
        cls.boxes = {"f1": (10.0, 110.0, 10.0, 60.0), "f2": (10.0, 110.0, 60.0, 110.0)}

    def test_each_front_restores_with_its_own_crest_distance(self) -> None:
        """Con el 30 % y el 70 % del objetivo de cada periodo, las crestas de los dos frentes difieren en cada periodo; el MDT de cada periodo coincide celda a celda con la cuenta a
        mano de cada dominio con su posición, y el área restaurada de cada periodo es la suma de las dos (que son distintas)."""
        job = restored_job(self.case.job, plane(LEVEL, self.shape), TWO_LAG, ANGLE)
        result = compose.compose(job, self.calibration)
        found = hand_mdt(job, self.calibration, self.boxes, TWO_LAG, ANGLE, plane(LEVEL, self.shape))
        for index, (period, expected) in enumerate(zip(result.periods, found, strict=True)):
            code = job.plan.periods[index].code
            self.assertGreater(abs(self.calibration.result("f2", code).position_m - self.calibration.result("f1", code).position_m), 1.0)
            np.testing.assert_allclose(period.mdt, expected["mdt"], atol=1e-9, rtol=0, err_msg=f"A{index + 1}")
            self.assertEqual(period.restored_m2, expected["restored"])
            self.assertEqual(period.restored_period_m2, expected["new"])
        x, y = case_data.cell_centers()
        south = (x > 10.0) & (x < 110.0) & (y > 10.0) & (y < 60.0)
        north = (x > 10.0) & (x < 110.0) & (y > 60.0) & (y < 110.0)
        layer = found[3]["layer"]
        in_south, in_north = int(np.count_nonzero(np.isfinite(layer) & south)), int(np.count_nonzero(np.isfinite(layer) & north))
        self.assertGreater(in_south, 0)
        self.assertGreater(in_north, in_south)  # el frente del 70 % va por delante: más celdas pasan del retraso


class RobustnessTest(_Calibrated):
    def inputs(self, job: Any) -> str:
        return digest(job.start, job.restored, *self.calibration.excavations)

    def test_no_input_changes_and_the_result_is_new(self) -> None:
        """RF-022-16: la partida, la restaurada y las excavaciones de la calibración no cambian (hash) y los MDT son arrays nuevos de solo lectura que no comparten memoria."""
        job = self.job()
        before = self.inputs(job)
        result = compose.compose(job, self.calibration)
        self.assertEqual(self.inputs(job), before)
        for period in result.periods:
            self.assertFalse(period.mdt.flags.writeable)
            self.assertFalse(np.shares_memory(period.mdt, job.restored))
            self.assertFalse(np.shares_memory(period.mdt, job.start))

    def test_the_same_inputs_give_the_same_bits(self) -> None:
        job = self.job()
        first = compose.compose(job, self.calibration)
        second = compose.compose(job, self.calibration)
        self.assertEqual([bits(item.mdt) for item in first.periods], [bits(item.mdt) for item in second.periods])
        self.assertEqual([(item.steps, item.restored_m2, item.restored_period_m2, item.transition_m2, item.net_m3) for item in first.periods],
                         [(item.steps, item.restored_m2, item.restored_period_m2, item.transition_m2, item.net_m3) for item in second.periods])

    def test_closing_the_generator_midway_leaves_nothing(self) -> None:
        """RF-022-29: cerrar a mitad (una unidad por paso) no deja nada ni cambia una entrada, y la siguiente pasada es entera y da lo mismo."""
        job = self.job()
        before = self.inputs(job)
        steps = compose.compose_steps(job, self.calibration, budget_s=1e-9)
        for _ in range(8):
            self.assertIsNone(next(steps).result)
        steps.close()
        self.assertEqual(self.inputs(job), before)
        self.assertEqual([bits(item.mdt) for item in compose.compose(job, self.calibration).periods],
                         [bits(item.mdt) for item in compose.compose(job, self.calibration).periods])

    def test_the_sink_receives_each_mdt_and_the_figures_stay_in_the_result(self) -> None:
        job = self.job()
        taken: list[tuple[str, bytes]] = []
        result = compose.compose(job, self.calibration, sink=lambda item: taken.append((item.period, bits(item.mdt))))
        kept = compose.compose(job, self.calibration)
        self.assertEqual([data for _code, data in taken], [bits(item.mdt) for item in kept.periods])
        self.assertTrue(all(item.mdt is None for item in result.periods))
        self.assertEqual([item.restored_m2 for item in result.periods], [item.restored_m2 for item in kept.periods])


class CoordinatesTest(_Calibrated):
    def test_the_calibration_carries_the_front_coordinate_and_domain(self) -> None:
        """La calibración da, por frente, su ventana, su dominio y su coordenada ``s`` (la que mide la cresta): ``s = x − 10`` a lo largo del azimut 90° (T14), de solo lectura."""
        (one,) = self.calibration.coordinates
        self.assertEqual(one.front, "f1")
        rows, cols = one.window
        x, y = case_data.cell_centers()
        inside = one.domain
        np.testing.assert_allclose(one.s[inside], (x[rows, cols] - 10.0)[inside], atol=1e-9, rtol=0)
        self.assertFalse(one.s.flags.writeable)
        self.assertFalse(one.domain.flags.writeable)
        self.assertTrue(inside.any())


if __name__ == "__main__":
    unittest.main()
