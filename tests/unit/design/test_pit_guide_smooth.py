# SPDX-License-Identifier: GPL-3.0-or-later
"""El eje asentado, suavizado donde las curvas de Rmín no caben (spec 032, T35; DIFF-032d, spec 0.5; HU-032-1; RF-032-04, 05, 16 y 20; RNF-032-04).

La curva de nivel de la cara general de una corta real tiene esquinas y tramos cortos (de 2 a 6 m: la cara sale de la rejilla y de las polilíneas de
la 018) y el eje asentado (``pit_guide_axis.seat``) las copia en sus estaciones cada ``w`` m: las curvas de la 017 (``fit_curves``) no caben y se
rechazaba con ``des.road_radius_below_min``. ``pit_guide_axis.smooth`` (y ``smooth_steps``, por pasos) le da el eje en planta más próximo al
asentado cuyas curvas caben con radio ≥ Rmín, sin apartarse de la guía más que el desvío máximo, con la rasante sobre el eje suavizado; donde las
curvas ya caben, el eje no cambia (el mismo objeto). Si no cabe dentro del desvío, ``des.pit_guide_smooth_deviation`` con el lugar y el desvío que
haría falta.

Las caras son inventadas: un plano que sube hacia el norte con la pendiente general de los bancos de los casos (``hand.GENERAL_SLOPE``) y hacia el
este con la de la rampa, con una curva de nivel quebrada (:data:`KNOTS`, quiebros cada 2 a 6 m) o con un quiebro de la guía (:data:`JOG`).
Valores de prueba, inventados.
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender
from tests.unit.design.test_pit_guide_curves import FAR, LAYER, guide_of, profile

messages = import_geoblender("design.messages")
axis_mod = import_geoblender("design.pit_guide_axis")
insert = import_geoblender("design.pit_guide_insert")
report = import_geoblender("design.pit_guide_report")
grid_mod = import_geoblender("gis.grid")
pit_model = import_geoblender("design.pit_model")

K = hand.GENERAL_SLOPE
"""La pendiente de la cara hacia la roca (el norte): la general de los bancos de los casos (10 m, 60°, berma 5 m)."""
GRADIENT = 0.1
HALF = hand.WIDTH_M / 2
SHIFT = HALF + hand.MARGIN_M
"""Lo que el eje queda de la curva de nivel hacia la roca en «ampliar» (W/2 más el margen)."""
TOP = 411.0
LENGTH = 120.0
KNOTS = ((30.0, 0.0), (33.0, 1.4), (37.0, -0.9), (39.0, 1.2), (45.0, -1.3), (48.0, 0.8), (52.0, 1.5), (58.0, -1.1), (61.0, 1.0), (63.0, -0.6),
         (68.0, 1.3), (72.0, -1.4), (75.0, 0.9), (81.0, -1.0), (84.0, 1.2), (90.0, 0.0))
"""La curva de nivel quebrada (``x``, desplazamiento al norte en m): esquinas cada 2 a 6 m entre ``x`` = 30 y 90 m; recta fuera."""
NOTCH = ((48.0, 0.0), (50.0, 4.0), (52.0, 0.0))
"""Una muesca de la curva de nivel hacia la roca: 4 m de fondo en tramos de 2 m."""
JOG = ((0.0, 0.0), (50.0, 0.0), (53.0, 8.0), (LENGTH, 8.0))
"""Una guía con un quiebro de 8 m en 3 m (y la curva de nivel con él)."""
ALLOWED_M = 10.0
JOG_ALLOWED_M = 3.0
TOL_M = 1e-9


def zigzag(x: np.ndarray) -> np.ndarray:
    xs, ys = zip(*KNOTS, strict=True)
    return np.interp(x, xs, ys)


def notch(x: np.ndarray) -> np.ndarray:
    xs, ys = zip(*NOTCH, strict=True)
    return np.interp(x, xs, ys)


def jog(x: np.ndarray) -> np.ndarray:
    xs, ys = zip(*JOG, strict=True)
    return np.interp(x, xs, ys)


def plane_face(contour: object, origin: np.ndarray) -> object:
    """La cara: ``400 + 0,1·x + K·(y − c(x) + SHIFT)``, con ``c`` la curva de nivel a la que llega el **eje** (local a ``origin``): en cada
    estación de una guía recta, el eje asentado queda en ``c(x)`` (más la deriva de la rasante, que sube con la abscisa del eje)."""

    def face(points: np.ndarray) -> np.ndarray:
        p = np.asarray(points, dtype=np.float64) - origin
        x, y = p[..., 0], p[..., 1]
        return 400.0 + GRADIENT * x + K * (y - contour(x) + SHIFT)

    return face


def seat_on(points: object, contour: object, *, origin: np.ndarray | None = None, deviation_m: float = ALLOWED_M) -> tuple[object, object]:
    base = np.zeros(2) if origin is None else np.asarray(origin, dtype=np.float64)
    guide = guide_of(np.asarray(points, dtype=np.float64) + base, TOP)
    seated = axis_mod.seat(guide, plane_face(contour, base), gradient_pct=100.0 * GRADIENT, deviation_m=deviation_m, margin_m=hand.MARGIN_M,
                           half_width_m=HALF, mode="widen", station_m=hand.STATION_M)
    return guide, seated


def smooth(guide: object, seated: object, *, deviation_m: float = ALLOWED_M, switchbacks: tuple[int, ...] = ()) -> object:
    return axis_mod.smooth(guide, seated, profile(), gradient_pct=100.0 * GRADIENT, deviation_m=deviation_m, margin_m=hand.MARGIN_M,
                           switchbacks=switchbacks)


def fit(guide: object, seated: object, switchbacks: tuple[int, ...] = ()) -> object:
    return axis_mod.fit_curves(guide, seated, profile(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=switchbacks)


STRAIGHT = ((0.0, 0.0), (LENGTH, 0.0))


class ZigzagContourTest(unittest.TestCase):
    """RF-032-05 con la DIFF-032d: una guía recta de 120 m hacia el este sobre la cara de curva de nivel quebrada (:data:`KNOTS`)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.guide, cls.seat = seat_on(STRAIGHT, zigzag)
        cls.smoothed = smooth(cls.guide, cls.seat)

    def test_the_seated_axis_is_rejected_by_the_radius(self) -> None:
        """RF-032-05 (RF-017-14): sin suavizar, las esquinas de la curva de nivel quedan en el eje asentado y las curvas de Rmín no caben."""
        with self.assertRaises(messages.DesignError) as caught:
            fit(self.guide, self.seat)
        self.assertEqual(caught.exception.code, "des.road_radius_below_min")

    def test_the_smoothed_axis_takes_curves_not_below_the_minimum(self) -> None:
        """RF-032-05 (DIFF-032d): el eje suavizado pasa las curvas de la 017 con todos sus radios ≥ Rmín (15 m), sin apartarse de la guía
        más que el desvío máximo (``Seat.deviation_m``, RF-032-19), y empieza y acaba donde el asentado."""
        curved = fit(self.guide, self.smoothed)
        self.assertGreaterEqual(curved.min_radius_m or math.inf, hand.CE01_RMIN_M - TOL_M)
        self.assertLessEqual(self.smoothed.deviation_m, ALLOWED_M + TOL_M)
        for name in ("sigma", "guide", "normal"):
            self.assertTrue(np.array_equal(getattr(self.smoothed, name), getattr(self.seat, name)), name)
        self.assertTrue(np.array_equal(self.smoothed.axis[0], self.seat.axis[0]))
        self.assertTrue(np.array_equal(self.smoothed.axis[-1], self.seat.axis[-1]))
        self.assertEqual((self.smoothed.rock, self.smoothed.mode, self.smoothed.rocks), (self.seat.rock, self.seat.mode, self.seat.rocks))

    def test_only_the_broken_stretch_changes(self) -> None:
        """RF-032-05 (DIFF-032d): donde las curvas ya caben, el eje asentado no cambia, bit a bit: las estaciones a más de un paso de la zona
        quebrada (``x`` < 25 m y > 95 m) son las del asiento; las que cambian (``Seat.smoothed``) están en ella. El suavizado es el más
        próximo: no se aparta del asentado más que lo que va de un quiebro a otro (de −1,4 a 1,5 m: 2,9 m)."""
        changed = np.asarray(self.smoothed.smoothed, dtype=np.intp)
        self.assertGreater(len(changed), 0)
        x = np.asarray(self.seat.sigma)
        self.assertTrue(bool(np.all((x[changed] > 25.0) & (x[changed] < 95.0))), x[changed])
        same = np.setdiff1d(np.arange(len(x)), changed)
        self.assertTrue(np.array_equal(self.smoothed.axis[same], self.seat.axis[same]))
        self.assertTrue(np.array_equal(self.smoothed.offset[same], self.seat.offset[same]))
        gap = np.hypot(*(np.asarray(self.smoothed.axis) - np.asarray(self.seat.axis)).T)
        self.assertLessEqual(float(gap.max()), 2.9 + TOL_M)

    def test_the_level_is_on_the_smoothed_axis(self) -> None:
        """RF-032-04 con la DIFF-032d: la abscisa es la longitud de la poligonal del eje suavizado y la cota, la de la rasante en ella
        (``z₀ + g·s``); el desvío de cada estación, a lo largo de su normal (el eje en ``guía + desvío·normal``)."""
        axis = np.asarray(self.smoothed.axis) - np.asarray(self.guide.points[0])
        s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(axis, axis=0).T))])
        np.testing.assert_allclose(self.smoothed.s, s, rtol=0.0, atol=1e-9)
        np.testing.assert_allclose(self.smoothed.z, np.minimum(hand.FLOOR_Z_M + GRADIENT * s, TOP), rtol=0.0, atol=1e-9)
        placed = np.asarray(self.smoothed.guide) + np.asarray(self.smoothed.offset)[:, None] * np.asarray(self.smoothed.normal)
        np.testing.assert_allclose(placed, self.smoothed.axis, rtol=0.0, atol=1e-9)
        self.assertLess(self.smoothed.length_m, self.seat.length_m)

    def test_by_steps_the_same(self) -> None:
        """RNF-032-04 (como la T34): ``smooth_steps`` cede el hilo con ``budget_s = 0`` y da el mismo eje, bit a bit."""
        work = axis_mod.smooth_steps(self.guide, self.seat, profile(), gradient_pct=100.0 * GRADIENT, deviation_m=ALLOWED_M,
                                     margin_m=hand.MARGIN_M, budget_s=0.0)
        calls = 0
        while True:
            try:
                next(work)
                calls += 1
            except StopIteration as done:
                found = done.value
                break
        self.assertGreater(calls, 0)
        for name in ("axis", "offset", "s", "z", "edge"):
            self.assertTrue(np.array_equal(getattr(found, name), getattr(self.smoothed, name)), name)
        self.assertEqual(found.smoothed, self.smoothed.smoothed)

    def test_far_from_the_origin_the_same(self) -> None:
        """ADR-0005: a 4,4 Mm al norte, el mismo eje suavizado (a ≤ 1 µm)."""
        guide, seated = seat_on(STRAIGHT, zigzag, origin=FAR)
        found = smooth(guide, seated)
        np.testing.assert_allclose(np.asarray(found.axis) - FAR, self.smoothed.axis, rtol=0.0, atol=1e-6)
        self.assertEqual(found.smoothed, self.smoothed.smoothed)


class UnchangedTest(unittest.TestCase):
    """RF-032-05 (DIFF-032d): donde las curvas caben, el asiento no cambia: el mismo objeto (CE-032-01 a 05, H1, H2 y CE-032-07 igual)."""

    def test_a_straight_contour(self) -> None:
        guide, seated = seat_on(STRAIGHT, lambda x: np.zeros_like(x))
        self.assertIs(smooth(guide, seated), seated)

    def test_ce_032_01(self) -> None:
        """CE-032-01: los tres primeros vértices de su guía sobre la cara general de su corta (los de ``CurvesOnTheFaceTest``)."""
        guide = guide_of(hand.CE01_GUIDE[:3], 409.0)
        seated = axis_mod.seat(guide, hand.ce01_general, gradient_pct=10.0, deviation_m=hand.CE01_DEVIATION_M, margin_m=hand.MARGIN_M,
                               half_width_m=HALF, mode="widen", station_m=hand.STATION_M)
        found = axis_mod.smooth(guide, seated, profile(), gradient_pct=10.0, deviation_m=hand.CE01_DEVIATION_M, margin_m=hand.MARGIN_M)
        self.assertIs(found, seated)


class SwitchbackRunTest(unittest.TestCase):
    """RF-032-05 y 13 (T29): con una revuelta, el eje se suaviza por tramos entre revueltas y la estación de la revuelta no se mueve."""

    def test_the_switchback_station_stays(self) -> None:
        legs = ((0.0, 0.0), (LENGTH, 0.0), (0.0, 40.0))
        guide = guide_of(legs, TOP)
        cum = np.array([0.0, LENGTH, LENGTH + math.hypot(LENGTH, 40.0)])
        sigma = np.array(import_geoblender("design.road_axis").stations_for(float(cum[-1]), hand.STATION_M))
        sigma = np.sort(np.unique(np.append(sigma, cum[1])))
        first = sigma <= cum[1]
        unit2 = np.array([-LENGTH, 40.0]) / math.hypot(LENGTH, 40.0)
        points = np.where(first[:, None], np.column_stack([sigma, np.zeros_like(sigma)]),
                          np.asarray(legs[1]) + (sigma - cum[1])[:, None] * unit2)
        normal = np.where(first[:, None], np.array([0.0, 1.0]), np.array([-unit2[1], unit2[0]]) * -1.0)
        corner = int(np.flatnonzero(sigma == cum[1])[0])
        bisector = np.array([0.0, 1.0]) + np.array([unit2[1], -unit2[0]])
        normal[corner] = bisector / np.hypot(*bisector)
        offset = np.where(first, zigzag(sigma), 0.0) + 2.0
        axis = points + offset[:, None] * normal
        s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(axis, axis=0).T))])
        seated = axis_mod.Seat(sigma, points, normal, axis, axis, axis, offset, s, np.minimum(400.0 + GRADIENT * s, TOP), 1, "left", "widen",
                               ("left", "right"))
        with self.assertRaises(messages.DesignError):
            fit(guide, seated, (2,))
        found = smooth(guide, seated, switchbacks=(2,))
        fit(guide, found, (2,))
        self.assertTrue(np.array_equal(found.axis[corner], seated.axis[corner]))
        self.assertTrue(np.array_equal(found.axis[corner:], seated.axis[corner:]))
        self.assertTrue(all(0 < k < corner for k in found.smoothed))


class FillAndCutTest(unittest.TestCase):
    """RF-032-16 y 20 con la DIFF-032d: la banda del eje suavizado, insertada en la rejilla de la cara con una muesca hacia la roca
    (:data:`NOTCH`). El suavizado lleva el eje de la muesca hacia el hueco y el borde de la banda queda por encima de la cara: el hallazgo de
    terraplén lo da con el volumen de la banda sobre ella (sin código aparte); lo que la banda tiene debajo de la cara, la inserción lo
    excava a la rasante y cuenta en el desmonte de la rampa."""

    @classmethod
    def setUpClass(cls) -> None:
        guide, seated = seat_on(STRAIGHT, notch)
        smoothed = smooth(guide, seated)
        cls.moved = smoothed.smoothed
        curved = fit(guide, smoothed)
        axis = axis_mod.guide_axis(guide, curved, profile(), gradient_pct=100.0 * GRADIENT)
        cls.band = axis_mod.band_of(axis, half_width_m=HALF, rocks=smoothed.rocks)
        dx = 1.0
        cls.grid = grid_mod.Grid(-20.0, 40.0, dx, dx, int(round(160.0 / dx)), int(round(80.0 / dx)))
        xx, yy = cls.grid.centers()
        face = plane_face(notch, np.zeros(2))
        cls.terrain = np.full(cls.grid.shape, 440.0)
        cls.surface = np.minimum(face(np.stack([xx, yy], axis=-1)), cls.terrain)
        cls.cells = axis_mod.band_cells(cls.band, cls.grid)
        cls.inserted = insert.insert(cls.surface, cls.grid, cls.cells.level, rows=cls.cells.rows, cols=cls.cells.cols, mode="widen",
                                     height_m=hand.HEIGHT_M, tan_face=hand.TAN_FACE, berm_m=hand.BERM_M, anchor_m=hand.FLOOR_Z_M,
                                     rings=cls.cells.rings, terrain=cls.terrain, hollow=cls.cells.hollow)
        cls.levels = np.full(cls.grid.shape, np.nan)
        cls.levels[cls.cells.rows, cls.cells.cols] = np.where(np.asarray(cls.cells.inside, dtype=bool), cls.cells.level, np.nan)

    def test_the_fill_finding_has_the_band_volume_over_the_face(self) -> None:
        """RF-032-16: hallazgo de terraplén con el volumen de las celdas de la banda que pasan de la cara más la tolerancia (D-8)."""
        found = report.check(self.band, self.cells, self.inserted, self.grid, start=self.surface, terrain=self.terrain,
                             tolerance_m=report.FILL_TOLERANCE_M, berm_m=hand.BERM_M)
        self.assertGreater(len(self.moved), 0)
        fills = [item for item in found if item.kind is pit_model.FindingKind.RAMP_FILL]
        self.assertGreater(len(fills), 0)
        with np.errstate(invalid="ignore"):
            rise = self.levels - self.surface
            over = np.isfinite(rise) & (rise > report.FILL_TOLERANCE_M)
        expected = float(rise[over].sum()) * self.grid.dx * self.grid.dy
        self.assertGreater(expected, 0.0)
        self.assertAlmostEqual(sum(item.value for item in fills), expected, delta=1e-6 * expected)

    def test_the_extra_cut_is_in_the_ramp_cut(self) -> None:
        """RF-032-20: las celdas de la banda bajo la cara se excavan a la rasante y cuentan en el desmonte de la rampa."""
        with np.errstate(invalid="ignore"):
            under = np.isfinite(self.levels) & (self.surface > self.levels)
        self.assertTrue(bool(under.any()))
        np.testing.assert_allclose(np.asarray(self.inserted.surface)[under], self.levels[under], rtol=0.0, atol=1e-9)
        volumes = report.ramp_volumes(self.inserted, self.grid, start=self.surface, terrain=self.terrain, anchor_m=hand.FLOOR_Z_M,
                                      height_m=hand.HEIGHT_M)
        self.assertGreaterEqual(volumes.cut_m3, float((self.surface - self.levels)[under].sum()) * self.grid.dx * self.grid.dy - 1e-6)


class JogOutsideTheDeviationTest(unittest.TestCase):
    """RF-032-05 (DIFF-032d): una guía con un quiebro de 8 m en 3 m (:data:`JOG`) dibujada sobre la curva de nivel, que también lo tiene, con
    un desvío máximo de 3 m: el asiento cabe, pero para que quepan las curvas de Rmín el eje tiene que repartir el quiebro y se apartaría de la
    guía más que el desvío. Se rechaza con la estación, su lugar y el desvío que haría falta; con ese desvío, cabe."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.guide, cls.seat = seat_on(JOG, jog, deviation_m=JOG_ALLOWED_M)

    def test_the_seat_fits_the_deviation_but_not_the_curves(self) -> None:
        self.assertLessEqual(self.seat.deviation_m, JOG_ALLOWED_M)
        with self.assertRaises(messages.DesignError) as caught:
            fit(self.guide, self.seat)
        self.assertEqual(caught.exception.code, "des.road_radius_below_min")

    def test_rejected_with_the_deviation_needed(self) -> None:
        with self.assertRaises(messages.DesignError) as caught:
            smooth(self.guide, self.seat, deviation_m=JOG_ALLOWED_M)
        error = caught.exception
        self.assertEqual(error.code, "des.pit_guide_smooth_deviation")
        values = error.values
        self.assertGreater(values["needed"], JOG_ALLOWED_M)
        self.assertEqual(values["value"], JOG_ALLOWED_M)
        self.assertEqual(values["minimum"], hand.CE01_RMIN_M)
        self.assertTrue(20.0 < values["sigma"] < 90.0, values["sigma"])
        self.assertTrue(0.0 <= values["x"] <= LENGTH and -1.0 <= values["y"] <= 8.5, (values["x"], values["y"]))
        self.assertIn("RAMPA_GUIA", error.text)
        guide, seated = seat_on(JOG, jog, deviation_m=values["needed"])
        found = smooth(guide, seated, deviation_m=values["needed"])
        self.assertLessEqual(found.deviation_m, values["needed"] + TOL_M)
        curved = fit(guide, found)
        self.assertGreaterEqual(curved.min_radius_m or math.inf, hand.CE01_RMIN_M - TOL_M)


if __name__ == "__main__":
    unittest.main()
