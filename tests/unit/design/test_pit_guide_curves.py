# SPDX-License-Identifier: GPL-3.0-or-later
"""Las curvas horizontales del eje de una rampa por guía (spec 032, T05; HU-032-1; RF-032-05; plan 032 §5.4, A3).

``pit_guide_axis.fit_curves`` simplifica el eje asentado (``seat``, T04) a ``margin_m/2`` y sustituye sus vértices por curvas circulares
con las reglas de la 017 (``road_axis.axis_of``: R del perfil de pista, el radio que cabe si las tangentes no caben, y el rechazo por
debajo de Rmín con ``des.road_radius_below_min``), y lo da en las estaciones del eje con ``road_axis.plan_of_line`` (la cota del eje
asentado en su abscisa). Los vértices de revuelta no se redondean (A4, T07): el eje se parte en ellos. Valores de prueba, inventados.

**El salto de berma**: asentado en la **cara escalonada** de la corta, al cruzar la cota de una berma el eje salta la berma en un
tramo de ``w`` m casi a 45°. La simplificación a ``margin_m/2`` no lo borra, y con el Rmín de CE-032-01 (15 m) solo cabría un radio de unos
5 m: se rechaza con el mensaje de la 017, como pide RF-032-05 (``BermJumpTest``). Por eso, desde la spec 0.4 (DIFF-032c, T30), el eje se
asienta en la **cara general** (la que une los pies de los bancos en «ampliar»), que es lisa: CE-032-01 entero (de 400 a 440 m) pasa las
curvas de la 017 sin bajar de Rmín (``GeneralFaceCurvesTest``). Las demás pruebas asientan también en ella.
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender

messages = import_geoblender("design.messages")
params = import_geoblender("design.params")
pit_guide = import_geoblender("design.pit_guide")
axis_mod = import_geoblender("design.pit_guide_axis")
road_profiles = import_geoblender("design.road_profiles")

NAME = "RAMPA_GUIA"
CODE = "rampa_guia"
LAYER = "guias_rampa"
TOL_M = 1e-9
FAR = np.array([500000.0, 4400000.0])
"""Un origen lejano (UTM, 4,4 Mm al norte): el resultado no cambia (ADR-0005)."""


def profile(radius_m: float = 30.0, minimum_m: float = hand.CE01_RMIN_M, *, narrow: bool = False) -> object:
    """Un perfil de pista de prueba con el radio R y el mínimo Rmín pedidos y el paso de la rasante w = 5 m (el de los casos);
    ``narrow``, una sección de semiancho 2,5 m (para poder pedir un Rmín de 5 m)."""
    section = (2.0, 1.5, 0.5, 0.5) if narrow else (4.5, 3.0, 1.25, 2.5)
    return road_profiles.RoadProfile("pista_rampa", "PISTA_RAMPA", *section, 12.0, hand.STATION_M, 10.0, radius_m, minimum_m, 53.0,
                                     31.0, 48.0, "Pista de transporte")


def guide_of(points: object, top: float, numbers: tuple[int, ...] | None = None) -> object:
    found = np.array(points, dtype=np.float64)
    found.flags.writeable = False
    return pit_guide.Guide(NAME, 1, found, numbers or tuple(range(1, len(found) + 1)), hand.FLOOR_Z_M, float(top), CODE)


def seat_on_ce01(guide: object, face: object = hand.ce01_general) -> object:
    """El asiento del motor sobre la cara general exacta de la corta de CE-032-01 (la de los pies, DIFF-032c; o la ``face`` que se dé: la
    escalonada, ``hand.ce01_pit().surface``) con 10 %, «ampliar», W = 8 m, margen 0,5 m y desvío 10 m."""
    return axis_mod.seat(guide, face, gradient_pct=10.0, deviation_m=hand.CE01_DEVIATION_M, margin_m=hand.MARGIN_M,
                         half_width_m=hand.WIDTH_M / 2, mode="widen", station_m=hand.STATION_M)


def polyline_distance(points: np.ndarray, line: np.ndarray) -> np.ndarray:
    """La distancia (m) de cada punto a la poligonal ``line``."""
    a, b = line[:-1], line[1:]
    ab = b - a
    rel = points[:, None, :] - a[None, :, :]
    t = np.clip(np.sum(rel * ab[None], axis=2) / np.sum(ab * ab, axis=1)[None], 0.0, 1.0)
    d = rel - t[..., None] * ab[None]
    return np.min(np.hypot(d[..., 0], d[..., 1]), axis=1)


def flat_seat(points: object, z: float = 410.0, origin: np.ndarray | None = None) -> object:
    """Un asiento sintético (sin cara): el eje es la guía misma por las estaciones de la 017, a la cota ``z`` (para la revuelta, que el
    asiento de una guía que se invierte no da: es de la T07)."""
    guide = np.array(points, dtype=np.float64) + (0.0 if origin is None else origin)
    legs = np.diff(guide, axis=0)
    lengths = np.hypot(*legs.T)
    cum = np.concatenate([[0.0], np.cumsum(lengths)])
    sigma = np.array(import_geoblender("design.road_axis").stations_for(float(cum[-1]), hand.STATION_M))
    leg = np.clip(np.searchsorted(cum, sigma, side="right") - 1, 0, len(legs) - 1)
    axis = guide[leg] + ((sigma - cum[leg]) / lengths[leg])[:, None] * legs[leg]
    axis[-1] = guide[-1]
    normal = np.zeros_like(axis)
    level = np.full(len(sigma), z)
    return axis_mod.Seat(sigma, axis, normal, axis, axis, axis, np.zeros(len(sigma)), sigma.copy(), level, 1, "right", "widen")


class CurvesOnTheFaceTest(unittest.TestCase):
    """RF-032-05: el eje asentado en la cara general de la corta de CE-032-01 con los tres primeros vértices de su guía y la cota tope a
    409 m: sus dos esquinas se redondean con la regla de la 017."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.guide = guide_of(hand.CE01_GUIDE[:3], 409.0)
        cls.seat = seat_on_ce01(cls.guide)

    def fit(self, radius_m: float = 30.0, minimum_m: float = hand.CE01_RMIN_M) -> object:
        return axis_mod.fit_curves(self.guide, self.seat, profile(radius_m, minimum_m), margin_m=hand.MARGIN_M, layer=LAYER)

    def test_vertices_become_arcs_not_below_the_minimum(self) -> None:
        """RF-032-05 (RF-017-13 y 14): simplificado a ``margin_m/2`` = 0,25 m, quedan tres vértices con curva; ningún radio baja de Rmín
        (15 m): dos bajan del de diseño (30 m) al que cabe, 16,07 m, porque las tangentes no caben en el tramo de 5 m que los une, y lo
        avisan (``des.road_radius_reduced``, con su número de vértice del eje asentado); el eje empieza y acaba exactamente en el asentado."""
        found = self.fit()
        self.assertEqual(len(found.runs), 1)
        self.assertEqual(found.switchbacks, ())
        self.assertEqual(found.simplify_m, hand.MARGIN_M / 2)
        self.assertEqual(found.curve_count, 3)
        radii = [curve.radius_m for run in found.runs for curve in run.curves]
        self.assertGreaterEqual(min(radii), hand.CE01_RMIN_M - TOL_M)
        self.assertAlmostEqual(found.min_radius_m, 16.068, delta=1e-3)
        self.assertEqual([curve.vertex for curve in found.runs[0].curves if curve.reduced], [12, 13])
        self.assertEqual([(n.code, n.values["vertex"]) for n in found.notices], [("des.road_radius_reduced", 12), ("des.road_radius_reduced", 13)])
        run = found.runs[0]
        self.assertTrue(np.array_equal(run.vertices[0], self.seat.axis[0]))
        self.assertTrue(np.array_equal(run.vertices[-1], self.seat.axis[-1]))
        self.assertLessEqual(run.simplification_m, hand.MARGIN_M / 2)
        self.assertLess(found.length_m, self.seat.length_m)
        self.assertAlmostEqual(found.length_m, run.length_m, delta=TOL_M)

    def test_the_axis_stays_within_its_deviation_of_the_seated_axis(self) -> None:
        """RF-032-05 (RF-017-13): el eje con curvas se aparta del asentado a lo sumo su desviación (la de la simplificación, ≤ 0,25 m, más la
        de los arcos), en todas sus estaciones."""
        found = self.fit()
        run = found.runs[0]
        gap = polyline_distance(np.asarray(run.points), np.asarray(self.seat.axis))
        self.assertLessEqual(float(gap.max()), found.deviation_m + TOL_M)
        self.assertLess(found.deviation_m, 1.0)

    def test_the_level_of_each_station_is_the_seated_one_at_its_abscissa(self) -> None:
        """RF-032-05 con ``road_axis.plan_of_line`` (RF-017-18): en cada estación del eje con curvas, la abscisa de la línea asentada
        simplificada que le corresponde (creciente, de 0 a su longitud) y su cota, la de esa línea en esa abscisa (lineal entre los vértices
        que quedan). Entre dos vértices que quedan, esa cota es lineal y no ve el cambio de pendiente de la rasante (aquí, el de 409 m, con
        13 cm de diferencia): la rasante del eje con curvas la calcula la T06 (A4) sobre su abscisa, no se toma de aquí."""
        found = self.fit()
        run, line = found.runs[0], found.lines[0]
        kept = np.asarray(run.kept)
        cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(np.asarray(run.vertices), axis=0).T))])
        self.assertTrue(np.array_equal(line.stations, run.stations))
        self.assertTrue(bool(np.all(np.diff(line.along_m) > 0.0)))
        self.assertAlmostEqual(float(line.along_m[-1]), float(cum[-1]), delta=1e-9)
        self.assertLess(float(np.max(np.abs(line.levels - np.interp(line.along_m, cum, np.asarray(self.seat.z)[kept])))), TOL_M)
        self.assertEqual(float(line.levels[0]), hand.FLOOR_Z_M)
        shorter = self.seat.length_m - float(cum[-1])
        self.assertLess(shorter, 0.01)
        seated = np.interp(line.along_m, np.asarray(self.seat.s), np.asarray(self.seat.z))
        self.assertAlmostEqual(float(np.max(np.abs(line.levels - seated))), 0.133, delta=1e-3)

    def test_a_design_radius_that_fits_is_kept(self) -> None:
        """RF-032-05 (RF-017-14): con R = 60 m, la curva cuyas tangentes caben conserva los 60 m; las otras dos bajan a lo que cabe."""
        found = self.fit(radius_m=60.0)
        self.assertEqual([round(curve.radius_m, 3) for curve in found.runs[0].curves], [16.068, 16.068, 60.0])

    def test_a_vertex_that_does_not_fit_is_rejected_with_the_017_message(self) -> None:
        """RF-032-05 (RF-017-14): con Rmín = 150 m, en los vértices 12 y 13 solo cabría 16,068 m: se rechaza con el mensaje de la 017
        (``des.road_radius_below_min``) con la capa de la guía, la rampa, el perfil, el vértice, los dos tramos, el radio que cabría, el
        mínimo y el lugar (absoluto); no se baja de Rmín."""
        with self.assertRaises(messages.DesignError) as caught:
            self.fit(radius_m=200.0, minimum_m=150.0)
        error = caught.exception
        self.assertEqual(error.code, "des.road_radius_below_min")
        self.assertEqual(error.field, params.road_profile_key("pista_rampa", params.RoadProfileParam.MIN_RADIUS))
        values = error.values
        self.assertEqual((values["layer"], values["entity"], values["profile"]), (LAYER, NAME, "PISTA_RAMPA"))
        self.assertIn(values["vertex"], (12, 13))
        self.assertAlmostEqual(values["fitted"], 16.068, delta=1e-3)
        self.assertEqual(values["minimum"], 150.0)
        k = int(values["vertex"]) - 1
        self.assertAlmostEqual(values["x"], float(self.seat.axis[k, 0]), delta=1e-3)
        self.assertAlmostEqual(values["y"], float(self.seat.axis[k, 1]), delta=1e-3)

    def test_no_simplification_without_margin(self) -> None:
        """RF-032-05: con margen 0 no se simplifica (la tolerancia es ``margin_m/2``): el eje conserva todas las estaciones asentadas."""
        found = axis_mod.fit_curves(self.guide, self.seat, profile(15.0), margin_m=0.0, layer=LAYER)
        self.assertEqual(found.simplify_m, 0.0)
        self.assertEqual(len(found.runs[0].vertices), len(self.seat.axis))


class BermJumpTest(unittest.TestCase):
    """RF-032-05: CE-032-01 entero (de 400 a 440 m) asentado en la **cara escalonada** de su corta (la de la spec 0.3, no la general):
    el eje salta la berma al cruzar 410, 420, 430 y 440 m. Es la razón de la DIFF-032c (``GeneralFaceCurvesTest``)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.guide = guide_of(hand.CE01_GUIDE, hand.CE01_TOP_Z_M)
        cls.seat = seat_on_ce01(cls.guide, hand.ce01_pit().surface)
        z = np.asarray(cls.seat.z)
        cls.jumps = [int(np.nonzero((z[:-1] < level) & (z[1:] >= level))[0][0]) for level in (410.0, 420.0, 430.0, 440.0)]

    def test_the_simplification_keeps_each_berm_jump(self) -> None:
        """RF-032-05, N-4: con un Rmín que lo admite (5 m), la simplificación a 0,25 m conserva los dos extremos del tramo que salta cada
        berma (el salto, de más de 4,5 m de lado, no se borra) y los radios que caben en él (de 5,4 a 9,9 m) son avisos, no menos de Rmín."""
        found = axis_mod.fit_curves(self.guide, self.seat, profile(15.0, 5.0, narrow=True), margin_m=hand.MARGIN_M, layer=LAYER)
        kept = set(np.asarray(found.runs[0].kept).tolist())
        axis = np.asarray(self.seat.axis)
        for i in self.jumps:
            with self.subTest(estacion=i):
                self.assertTrue({i, i + 1} <= kept)
                leg = axis[i + 1] - axis[i]
                before = axis[i] - axis[i - 1]
                side = abs(float(before[0] * leg[1] - before[1] * leg[0])) / math.hypot(*before)
                self.assertGreater(side, 4.5)
        self.assertGreaterEqual(found.min_radius_m, 5.0 - TOL_M)
        self.assertLess(found.min_radius_m, hand.CE01_RMIN_M)
        self.assertTrue(found.notices)

    def test_each_berm_jump_is_rejected_with_the_017_message(self) -> None:
        """RF-032-05 con el Rmín de CE-032-01 (15 m): en los tramos que saltan una berma solo cabe un radio de unos 5 m, y la rampa se
        rechaza con el mensaje de la 017 en el vértice de menor radio, que es uno de esos tramos (el de 440 m, la cota tope: 5,37 m). Chocaba
        con lo que espera CE-032-01: Samuel aprobó la DIFF-032c (el asiento en la cara general, ``GeneralFaceCurvesTest``)."""
        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.fit_curves(self.guide, self.seat, profile(30.0), margin_m=hand.MARGIN_M, layer=LAYER)
        error = caught.exception
        self.assertEqual(error.code, "des.road_radius_below_min")
        vertex = int(error.values["vertex"])
        self.assertTrue(any(i <= vertex - 1 <= i + 2 for i in self.jumps), f"vértice {vertex} lejos de un salto de berma {self.jumps}")
        self.assertEqual(vertex - 1, self.jumps[-1])
        self.assertAlmostEqual(error.values["fitted"], 5.37, delta=0.01)
        self.assertEqual(error.values["minimum"], hand.CE01_RMIN_M)


class GeneralFaceCurvesTest(unittest.TestCase):
    """RF-032-05, RF-032-04 (DIFF-032c): CE-032-01 entero (de 400 a 440 m) asentado en la **cara general** de su corta."""

    def test_the_whole_ce01_takes_the_017_curves(self) -> None:
        """RF-032-05 con el Rmín de CE-032-01 (15 m): en la cara general el eje no salta ninguna berma (``hand`` lo prueba: la curva de
        nivel, a ``(z − 400)·a/h`` del fondo) y sus vértices, simplificados a 0,25 m, admiten las curvas de la 017 sin bajar de Rmín: 29
        curvas, la menor de 16,07 m (las que no caben con R = 30 m, avisadas), el eje con curvas a menos de 0,6 m del asentado y más corto que
        él. Lo mismo que se rechazaba en la escalonada (``BermJumpTest``)."""
        guide = guide_of(hand.CE01_GUIDE, hand.CE01_TOP_Z_M)
        seat = seat_on_ce01(guide)
        found = axis_mod.fit_curves(guide, seat, profile(30.0), margin_m=hand.MARGIN_M, layer=LAYER)
        self.assertEqual((len(found.runs), found.curve_count), (1, 29))
        radii = [curve.radius_m for run in found.runs for curve in run.curves]
        self.assertGreaterEqual(min(radii), hand.CE01_RMIN_M)
        self.assertAlmostEqual(found.min_radius_m, 16.068, delta=1e-3)
        self.assertTrue(all(notice.code == "des.road_radius_reduced" for notice in found.notices))
        self.assertLess(found.deviation_m, 0.6)
        self.assertLess(found.length_m, seat.length_m)
        gap = polyline_distance(np.asarray(found.runs[0].points), np.asarray(seat.axis))
        self.assertLessEqual(float(gap.max()), found.deviation_m + TOL_M)


class SwitchbackVertexTest(unittest.TestCase):
    """RF-032-05 y A3: un vértice de revuelta no se redondea aquí (es de la T07, A4): el eje se parte en él."""

    POINTS = (hand.CE03_BEFORE, hand.CE03_VERTEX, hand.CE03_AFTER)
    """El giro de 150° a la izquierda de CE-032-03: dos tramos de 100 m."""

    def fit(self, switchbacks: tuple[int, ...] = (), origin: np.ndarray | None = None) -> object:
        seat = flat_seat(self.POINTS, origin=origin)
        guide = guide_of(np.asarray(seat.guide)[[0, 20, -1]], 410.0, (1, 3, 4))
        return seat, axis_mod.fit_curves(guide, seat, profile(30.0), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=switchbacks)

    def test_without_switchback_the_vertex_is_a_curve(self) -> None:
        """RF-032-05 (RF-017-14): sin marcarlo, el vértice de 150° es una curva (sus tangentes de 30 m no caben en 100 m: 26,79 m)."""
        _seat, found = self.fit()
        self.assertEqual(found.curve_count, 1)
        self.assertAlmostEqual(found.min_radius_m, 100.0 / math.tan(math.radians(75.0)), delta=1e-9)

    def test_a_switchback_vertex_is_not_rounded(self) -> None:
        """A3: marcado como revuelta (su número en la capa, 3), el eje se parte en la estación del vértice (la 20): dos tramos sin curva que
        acaban y empiezan exactamente en él; lo mismo con un origen a 4,4 Mm al norte."""
        for origin in (None, FAR):
            with self.subTest(origen=None if origin is None else tuple(origin)):
                seat, found = self.fit((3,), origin)
                self.assertEqual(found.switchbacks, (20,))
                self.assertEqual(len(found.runs), 2)
                self.assertEqual(found.curve_count, 0)
                self.assertIsNone(found.min_radius_m)
                vertex = np.asarray(seat.axis)[20]
                self.assertTrue(np.array_equal(found.runs[0].vertices[-1], vertex))
                self.assertTrue(np.array_equal(found.runs[1].vertices[0], vertex))
                self.assertAlmostEqual(found.length_m, 200.0, delta=1e-6)
                self.assertEqual(found.starts_m, (0.0, found.runs[0].length_m))

    def test_a_switchback_that_is_not_an_inner_vertex_of_the_guide_is_a_program_error(self) -> None:
        """A3: el número de una revuelta que no es un vértice interior de la guía es un error del programa (la T07 rechaza antes, con su
        campo)."""
        for number in (1, 2, 4, 9):
            with self.subTest(vertice=number), self.assertRaises(ValueError):
                self.fit((number,))


if __name__ == "__main__":
    unittest.main()
