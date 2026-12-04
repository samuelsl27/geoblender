# SPDX-License-Identifier: GPL-3.0-or-later
"""La rampa detrás de la cara (spec 032, T36; DIFF-032e, spec 0.7; HU-032-1 y 3; RF-032-04, 13, 15, 16 y 20; RNF-032-04).

En «ampliar», en una **revuelta excavada detrás de la cara** —la de un vértice de revuelta de la guía que queda **fuera de la banda
asentada**, del lado de la roca, a más de media banda del eje asentado (uno del lado de la roca pero dentro de la banda no cuenta)—, el eje va **por la guía** en el tramo continuo alrededor de ese vértice en que la guía queda de ese lado: la banda
se excava detrás de la cara (más desmonte, sin terraplén por ello) y el paso entre el tramo por la guía y el asentado es continuo. La revuelta
se forma en el vértice de la guía y su isla, la roca entre los dos tramos, no tiene que caer sobre la berma de debajo (los demás rechazos de
RF-032-15 siguen). En «dentro» y en el resto de la rampa, vaya la guía hacia la roca o hacia el hueco, el asiento no cambia.

Antes, en un muro plano, los dos tramos asentados de una revuelta se juntaban sobre la cara en una V (las curvas de nivel de la rasante, a la
misma cota a uno y otro lado del vértice) y la revuelta salía en bombilla o en un arco amplio, o la guía detrás de la cara se rechazaba por el
desvío o por no encontrar la curva de nivel a su alcance.

**El caso** (inventado): la pared de un banco de :class:`~tests.support.pit_guide_hand.StraightWall` (fondo a 400 m al sur de ``y = 0``, cara
de 60° hasta 410 m y el terreno llano encima), una guía detrás de la cara —``A`` (0, 16) → ``V`` (90, 16) → ``C``, 110 m a 150° a la
izquierda; el vértice, a unos 6,7 m del eje asentado, fuera de la banda—, con la revuelta en ``V`` (Ri 6 m, Δ 2 m, W 8 m: ``Re`` = 12 m; los tramos, a unos ``2·Re`` donde la revuelta los deja), 10 %, de
400 a 409 m, desvío 5 m. **El contraste del desmonte** es la inserción continua del oráculo dentro de un banco (``hand.inserted``: en la banda,
su cota; fuera, ``mín(S, cono de corte de α)``), pieza a pieza (el tramo de llegada, los sectores de 1° de la revuelta, de ``Ri`` a ``Re +
W/2``, y el de salida, construidos a mano desde la guía) y por cuadratura de punto medio de 0,2 m; frente a ella, el motor en celdas de 0,5 m
con el anillo (medido al escribir la prueba: −0,07 % con 0,5 m y −0,16 % con 1 m; el oráculo con 0,2 m, a 0,002 % del de 0,1 m).
Valores de prueba, inventados.
"""

from __future__ import annotations

import math
import unittest
from fractions import Fraction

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
pit_ramp_def = import_geoblender("design.pit_ramp_def")

WALL = hand.StraightWall(benches=1)
"""La pared de un banco: en «ampliar», su cara general (la que une el pie del fondo y la coronación) es la escalonada misma."""
HALF = hand.WIDTH_M / 2
SHIFT = HALF + hand.MARGIN_M
INNER_M, WIDENING_M = 6.0, 2.0
RE = INNER_M + HALF + WIDENING_M
RMIN_M = 10.0
ALLOWED_M = 5.0
TOP = 409.0
GUIDE_Y = 16.0
"""La guía, en ``y = 16``: el vértice ``V`` queda fuera de la banda asentada (en ``y = 10``, a 0,47 m del eje, dentro de ella, no contaría)."""
A = np.array([0.0, GUIDE_Y])
V = np.array([90.0, GUIDE_Y])
U2 = np.array([math.cos(math.radians(150.0)), math.sin(math.radians(150.0))])
C = V + 110.0 * U2
TANGENT = RE * math.tan(math.radians(75.0))
"""La tangente de la revuelta de 150°: ``Re·tan 75°`` = 44,785 m (cabe en los dos tramos, de 90 y 110 m: arco único)."""
LEVEL_IN = hand.FLOOR_Z_M + 0.1 * (90.0 - TANGENT)
STEP_M = 0.2
"""El paso de la cuadratura del oráculo (m)."""
CELL_M = 0.5
PER_MIL = 1e-3
TOL_M = 1e-9


def road() -> object:
    return profile(30.0, RMIN_M)


def switchbacks() -> object:
    return pit_ramp_def.Switchbacks((2,), INNER_M, WIDENING_M, 0.0)


def seat_of(points: object, face: object, *, mode: str = "widen", top: float = TOP, deviation_m: float = ALLOWED_M,
            numbers: tuple[int, ...] = (2,), budget_s: float | None = None) -> object:
    guide = guide_of(points, top)
    options = {"gradient_pct": 10.0, "deviation_m": deviation_m, "margin_m": hand.MARGIN_M, "half_width_m": HALF, "mode": mode,
               "station_m": hand.STATION_M, "switchbacks": numbers}
    if budget_s is None:
        return guide, axis_mod.seat(guide, face, **options)
    work = axis_mod.seat_steps(guide, face, **options, budget_s=budget_s)
    calls = 0
    while True:
        try:
            next(work)
            calls += 1
        except StopIteration as done:
            return calls, done.value


def oracle_pieces() -> list:
    """Las piezas de la banda a mano, desde la guía: el tramo de llegada hasta la tangencia (400 m → ``LEVEL_IN``), los sectores de 1° de la
    revuelta (de ``Ri`` a ``Re + W/2`` del centro, horizontales a ``LEVEL_IN``) y el tramo de salida (sube al 10 % hasta 409 m y sigue a la
    tope)."""
    first = np.array([90.0 - TANGENT, GUIDE_Y])
    centre = first + np.array([0.0, RE])
    leave = V + TANGENT * U2
    pieces = hand.axis_pieces(np.array([A, first]), np.array([hand.FLOOR_Z_M, LEVEL_IN]))
    rise = (TOP - LEVEL_IN) / 0.1
    pieces += hand.axis_pieces(np.array([leave, leave + rise * U2, C]), np.array([LEVEL_IN, TOP, TOP]))
    for k in range(150):
        a0, a1 = math.radians(-90.0 + k), math.radians(-89.0 + k)
        u0, u1 = np.array([math.cos(a0), math.sin(a0)]), np.array([math.cos(a1), math.sin(a1)])
        ring = np.array([centre + INNER_M * u0, centre + (RE + HALF) * u0, centre + (RE + HALF) * u1, centre + INNER_M * u1])
        pieces.append(hand.BandPiece(ring, centre, np.array([1.0, 0.0]), LEVEL_IN, 0.0))
    return pieces


def oracle_cut_m3(window: tuple[float, float, float, float]) -> float:
    """El desmonte de la inserción continua (``hand.inserted``) en la pared, por cuadratura de punto medio de :data:`STEP_M`: cada pieza solo
    toca los puntos a menos del alcance de su cono (de 400 a 410 m, ``10/tan α``) de su recuadro."""
    x0, y0, x1, y1 = window
    xs = np.arange(x0 + STEP_M / 2, x1, STEP_M)
    ys = np.arange(y0 + STEP_M / 2, y1, STEP_M)
    points = np.stack(np.meshgrid(xs, ys), axis=-1).reshape(-1, 2)
    base = WALL.surface(points)
    out, level = base.copy(), np.full(len(points), np.inf)
    reach = (WALL.terrain_z - hand.FLOOR_Z_M) / hand.TAN_FACE + STEP_M
    for piece in oracle_pieces():
        near = np.flatnonzero(np.all((points >= piece.ring.min(axis=0) - reach) & (points <= piece.ring.max(axis=0) + reach), axis=1))
        p = points[near]
        inside = piece.contains(p)
        level[near] = np.where(inside, np.minimum(level[near], piece.level(p)), level[near])
        value = hand.inserted(p, [piece], WALL.surface, mode="widen", terrain_z=WALL.terrain_z)
        out[near] = np.where(inside, out[near], np.minimum(out[near], value))
    final = np.where(np.isfinite(level), level, out)
    return float(np.sum(base - final)) * STEP_M * STEP_M


class BehindTheFaceTest(unittest.TestCase):
    """RF-032-04 y 13 con la DIFF-032e: la guía detrás de la cara de la pared, con su revuelta en ``V`` (el caso del módulo)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.guide, cls.seat = seat_of((A, V, C), WALL.surface)
        cls.smoothed = axis_mod.smooth(cls.guide, cls.seat, road(), gradient_pct=10.0, deviation_m=ALLOWED_M, margin_m=hand.MARGIN_M,
                                       switchbacks=(2,))
        cls.curved = axis_mod.fit_curves(cls.guide, cls.smoothed, road(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=(2,))
        cls.turns = axis_mod.switchback_turns(cls.guide, cls.curved, road(), switchbacks(), half_width_m=HALF)
        cls.axis = axis_mod.guide_axis(cls.guide, cls.curved, road(), gradient_pct=10.0, turns=cls.turns)
        cls.band = axis_mod.band_of(cls.axis, half_width_m=HALF, rocks=cls.smoothed.rocks)

    def test_the_axis_goes_by_the_guide(self) -> None:
        """RF-032-04 (DIFF-032e): en cada estación la curva de nivel de su rasante queda hacia el hueco más allá del borde de la banda (la guía,
        del lado de la roca del eje asentado), así que el eje es la guía: desvío 0, todas las estaciones en ``Seat.behind`` y el eje, el punto
        de la guía, bit a bit; el suavizado no lo toca (el mismo objeto) y el lado de la roca es el de cada tramo (el norte)."""
        seat = self.seat
        count = len(seat.sigma)
        self.assertEqual(seat.behind, tuple(range(count)))
        self.assertTrue(np.array_equal(seat.offset, np.zeros(count)))
        self.assertTrue(np.array_equal(seat.axis, seat.guide))
        self.assertEqual(seat.deviation_m, 0.0)
        self.assertEqual(seat.rocks, ("left", "right"))
        toward = np.einsum("ij,ij->i", np.asarray(seat.contour) - np.asarray(seat.guide), np.asarray(seat.normal))
        self.assertTrue(bool(np.all(toward < -SHIFT)), toward)
        np.testing.assert_allclose(WALL.surface(np.asarray(seat.contour)), seat.z, rtol=0.0, atol=1e-9)
        np.testing.assert_allclose(np.asarray(seat.edge), np.asarray(seat.axis) - HALF * np.asarray(seat.normal), rtol=0.0, atol=TOL_M)
        self.assertIs(self.smoothed, seat)

    def test_the_switchback_forms_at_the_guide_vertex(self) -> None:
        """RF-032-13 (DIFF-032e): la revuelta se forma en el vértice ``V`` de la guía con el arco único de a mano (``hand.switchback``): giro de
        150° a la izquierda, ``Re`` = 12 m, tangente ``Re·tan 75°``, arco ``Re·5π/6``, centro y tangencias a ≤ 10⁻⁹ m; los tramos, a
        ``2·T·sen 15°`` (23,18 m, unas ``2·Re``) donde la revuelta los deja; en rellano a la cota de llegada; y el eje entero mide
        ``(90 − T) + Re·5π/6 + (110 − T)``."""
        (turn,) = self.turns
        sb = hand.switchback(V, A, C, inner_m=INNER_M, width_m=hand.WIDTH_M, widening_m=WIDENING_M)
        self.assertFalse(turn.bulb)
        self.assertEqual((turn.vertex, turn.radius_m), (2, RE))
        self.assertAlmostEqual(turn.deflection_rad, math.radians(150.0), delta=TOL_M)
        self.assertAlmostEqual(turn.tangent_m, TANGENT, delta=TOL_M)
        self.assertAlmostEqual(turn.arc_m, RE * 5.0 * math.pi / 6.0, delta=TOL_M)
        for found, expected in ((turn.corner, V), (turn.center, sb.center), (turn.start, sb.start), (turn.end, sb.end)):
            self.assertLess(float(np.hypot(*(np.asarray(found) - expected))), TOL_M)
        self.assertAlmostEqual(float(np.hypot(*(sb.start - sb.end))), 2.0 * TANGENT * math.sin(math.radians(15.0)), delta=TOL_M)
        (placed,) = self.axis.turns
        self.assertAlmostEqual(placed.level_in_m, LEVEL_IN, delta=TOL_M)
        self.assertAlmostEqual(placed.level_out_m, LEVEL_IN, delta=TOL_M)
        self.assertAlmostEqual(self.axis.length_m, (90.0 - TANGENT) + RE * 5.0 * math.pi / 6.0 + (110.0 - TANGENT), delta=1e-6)

    def test_the_island_is_not_asked_to_be_on_the_berm(self) -> None:
        """RF-032-13 y 15 (DIFF-032e): la revuelta va detrás de la cara (``behind_switchbacks``), así que su isla, la roca entre los dos tramos,
        no tiene que caer sobre la berma de debajo: con una cara que queda por debajo de ella en todo el círculo, sin decirlo se rechaza
        (``des.pit_guide_switchback_island``) y diciéndolo no; el límite sigue (``des.pit_guide_switchback_outside``)."""
        behind = axis_mod.behind_switchbacks(self.guide, self.smoothed, (2,))
        self.assertEqual(behind, (2,))
        low = lambda points: np.full(np.shape(points)[:-1], 390.0)  # noqa: E731 - una cara por debajo de la berma de 400 m
        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.check_switchbacks(self.axis, low, berm_levels_m=(390.0, 400.0, 410.0), tolerance_m=0.0)
        self.assertEqual(caught.exception.code, "des.pit_guide_switchback_island")
        axis_mod.check_switchbacks(self.axis, low, berm_levels_m=(390.0, 400.0, 410.0), tolerance_m=0.0, behind=behind)
        axis_mod.check_switchbacks(self.axis, WALL.surface, berm_levels_m=(400.0, 410.0), tolerance_m=0.0, behind=behind)
        west = lambda points: np.asarray(points)[..., 0] < 60.0  # noqa: E731 - un límite que corta la revuelta
        with self.assertRaises(messages.DesignError) as caught:
            axis_mod.check_switchbacks(self.axis, low, berm_levels_m=(400.0,), tolerance_m=0.0, behind=behind, limit=west)
        self.assertEqual(caught.exception.code, "des.pit_guide_switchback_outside")

    def test_the_cut_is_the_band_excavated_behind_the_face(self) -> None:
        """RF-032-04 y 20 (DIFF-032e): insertada en celdas de 0,5 m con el anillo, la banda queda a su rasante y el desmonte de más
        (``ramp_volumes``) es el de la inserción continua de a mano a ≤ 0,1 %, sin terraplén; RF-032-16: sin hallazgo de terraplén."""
        grid = grid_mod.Grid(-20.0, 85.0, CELL_M, CELL_M, int(round(125.0 / CELL_M)), int(round(100.0 / CELL_M)))
        xx, yy = grid.centers()
        surface = WALL.surface(np.stack([xx, yy], axis=-1))
        terrain = np.full(grid.shape, WALL.terrain_z)
        cells = axis_mod.band_cells(self.band, grid)
        inserted = insert.insert(surface, grid, cells.level, rows=cells.rows, cols=cells.cols, mode="widen", height_m=hand.HEIGHT_M,
                                 tan_face=hand.TAN_FACE, berm_m=hand.BERM_M, anchor_m=hand.FLOOR_Z_M, rings=cells.rings, terrain=terrain,
                                 hollow=cells.hollow)
        inside = np.asarray(cells.inside, dtype=bool)
        here = np.asarray(inserted.surface)[cells.rows, cells.cols]
        np.testing.assert_allclose(here[inside], np.asarray(cells.level)[inside], rtol=0.0, atol=TOL_M)
        volumes = report.ramp_volumes(inserted, grid, start=surface, terrain=terrain, anchor_m=hand.FLOOR_Z_M, height_m=hand.HEIGHT_M)
        expected = oracle_cut_m3((-20.0, -15.0, 105.0, 85.0))
        self.assertGreater(expected, 8000.0)
        self.assertLess(abs(volumes.cut_m3 / expected - 1.0), PER_MIL, (volumes.cut_m3, expected))
        self.assertEqual(volumes.fill_m3, 0.0)
        found = report.check(self.band, cells, inserted, grid, start=surface, terrain=terrain, tolerance_m=report.FILL_TOLERANCE_M,
                             berm_m=hand.BERM_M)
        self.assertEqual([item for item in found if item.kind is pit_model.FindingKind.RAMP_FILL], [])

    def test_by_steps_the_same(self) -> None:
        """RNF-032-04: ``seat_steps`` cede el hilo con ``budget_s = 0`` (también en la búsqueda de la curva de nivel detrás de la cara) y da el
        mismo asiento, bit a bit."""
        calls, found = seat_of((A, V, C), WALL.surface, budget_s=0.0)
        self.assertGreater(calls, 0)
        for name in ("axis", "offset", "s", "z", "contour", "edge"):
            self.assertTrue(np.array_equal(getattr(found, name), getattr(self.seat, name)), name)
        self.assertEqual(found.behind, self.seat.behind)

    def test_far_from_the_origin_the_same(self) -> None:
        """ADR-0005: a 4,4 Mm al norte, el mismo asiento (a ≤ 1 µm)."""

        def far_wall(points: np.ndarray) -> np.ndarray:
            return WALL.surface(np.asarray(points, dtype=np.float64) - FAR)

        _guide, found = seat_of(np.array([A, V, C]) + FAR, far_wall)
        np.testing.assert_allclose(np.asarray(found.axis) - FAR, self.seat.axis, rtol=0.0, atol=1e-6)
        self.assertEqual(found.behind, self.seat.behind)


def plane(points: np.ndarray) -> np.ndarray:
    """Un plano que sube hacia el norte con la pendiente general de los bancos de los casos (``hand.GENERAL_SLOPE``) desde 400 m en ``y = 0``."""
    return hand.FLOOR_Z_M + hand.GENERAL_SLOPE * np.asarray(points, dtype=np.float64)[..., 1]


def turned(start: object, vertex: object, length_m: float, degrees: float) -> np.ndarray:
    """El extremo del tramo de ``length_m`` que sale de ``vertex`` girando ``degrees`` a la izquierda del tramo ``start → vertex``."""
    a, v = np.asarray(start, dtype=np.float64), np.asarray(vertex, dtype=np.float64)
    u = (v - a) / math.hypot(*(v - a))
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return v + length_m * np.array([c * u[0] - s * u[1], s * u[0] + c * u[1]])


class TransitionTest(unittest.TestCase):
    """RF-032-04 y 13 (DIFF-032e): en el plano (:func:`plane`), una guía cuyo primer tramo empieza hacia el hueco del asiento y, antes de la
    revuelta, pasa al lado de la roca, con el vértice de la revuelta y el segundo tramo detrás de la cara: el tramo continuo alrededor del vértice
    va por la guía, el paso desde el asentado es continuo y, antes de él, el asiento es el de siempre."""

    P0 = (0.0, -3.0)
    VERTEX = (140.0, 30.0)
    TOP_M = 415.0

    @classmethod
    def setUpClass(cls) -> None:
        cls.end = turned(cls.P0, cls.VERTEX, 110.0, 150.0)
        cls.guide, cls.seat = seat_of((cls.P0, cls.VERTEX, cls.end), plane, top=cls.TOP_M, deviation_m=10.0)

    def test_the_guide_stretch_follows_the_seated_one(self) -> None:
        """El eje deja la curva de nivel cuando la guía la pasa hacia la roca y sigue por ella, por el vértice, hasta el final (``Seat.behind``,
        las estaciones de ahí en adelante, con desvío 0); antes, el desvío es positivo y el eje es el de a mano del primer tramo (``hand.seat``) a
        ≤ 1 mm en planta y en cota (su rasante no ve lo que viene después). El paso es continuo: el desvío de la última estación asentada no
        pasa de lo que cambia de una estación a otra (< 0,5 m)."""
        seat = self.seat
        behind = np.asarray(seat.behind, dtype=np.intp)
        first = int(behind[0])
        self.assertGreater(first, 3)
        vertex = int(np.argmin(np.hypot(*(np.asarray(seat.guide) - self.VERTEX).T)))
        self.assertLess(first, vertex - 3)
        self.assertTrue(np.array_equal(behind, np.arange(first, len(seat.sigma))))
        self.assertTrue(np.array_equal(np.asarray(seat.offset)[behind], np.zeros(len(behind))))
        self.assertTrue(np.array_equal(np.asarray(seat.axis)[behind], np.asarray(seat.guide)[behind]))
        self.assertTrue(bool(np.all(np.asarray(seat.offset)[:first] > 0.0)))
        by_hand = hand.seat(np.array([self.P0, self.VERTEX]), plane, hand.Grade(Fraction(400), Fraction(415)), deviation_m=30.0, rock="left")
        self.assertLess(float(np.max(np.hypot(*(np.asarray(seat.axis)[:first] - by_hand.axis[:first]).T))), 1e-3)
        self.assertLess(float(np.max(np.abs(np.asarray(seat.z)[:first] - by_hand.z[:first]))), 1e-3)
        self.assertLess(float(by_hand.offset[first + 1]), 0.0)
        self.assertLess(float(seat.offset[first - 1]), 0.5)

    def test_the_switchback_forms_at_the_guide_vertex(self) -> None:
        """RF-032-05 y 13: la 017 redondea el paso con radios ≥ Rmín y la revuelta se forma en el vértice de la guía: el arco único de a mano
        (``hand.switchback``) sobre el último tramo recto del eje simplificado (a ``margin/2`` del asentado: su vértice de antes, en el paso, a
        menos de medio metro de la guía) y el segundo tramo, a ≤ 10⁻⁹ m, con un giro de 150° ± 0,2°."""
        curved = axis_mod.fit_curves(self.guide, self.seat, road(), margin_m=hand.MARGIN_M, layer=LAYER, switchbacks=(2,))
        self.assertGreaterEqual(curved.min_radius_m or math.inf, RMIN_M - TOL_M)
        (turn,) = axis_mod.switchback_turns(self.guide, curved, road(), switchbacks(), half_width_m=HALF)
        before = np.asarray(curved.runs[0].vertices[-2])
        line = (np.asarray(self.VERTEX) - self.P0) / math.hypot(*(np.asarray(self.VERTEX) - self.P0))
        rel = before - np.asarray(self.P0)
        self.assertLess(abs(float(line[0] * rel[1] - line[1] * rel[0])), 0.5)
        sb = hand.switchback(self.VERTEX, before, self.end, inner_m=INNER_M, width_m=hand.WIDTH_M, widening_m=WIDENING_M)
        self.assertFalse(turn.bulb)
        self.assertAlmostEqual(turn.deflection_deg, 150.0, delta=0.2)
        for found, expected in ((turn.corner, self.VERTEX), (turn.center, sb.center), (turn.start, sb.start), (turn.end, sb.end)):
            self.assertLess(float(np.hypot(*(np.asarray(found) - expected))), 1e-9)
        self.assertEqual(axis_mod.behind_switchbacks(self.guide, self.seat, (2,)), (2,))

    def test_the_whole_band_is_in_cut(self) -> None:
        """RF-032-04 y 16: en todas las estaciones el borde de la banda del lado del hueco, con el margen, queda en la curva de nivel (asentada,
        a lo que se mueve la rasante en la última vuelta del asiento) o detrás de ella (por la guía): la banda entera, en desmonte."""
        seat = self.seat
        level = plane(np.asarray(seat.axis) - SHIFT * np.asarray(seat.normal))
        self.assertTrue(bool(np.all(level >= np.asarray(seat.z) - 1e-3 * hand.GENERAL_SLOPE)))
        behind = np.asarray(seat.behind, dtype=np.intp)
        self.assertTrue(bool(np.all(level[behind] > np.asarray(seat.z)[behind])))


class UnchangedTest(unittest.TestCase):
    """RF-032-04 (DIFF-032e, spec 0.7): en «dentro», fuera del tramo de una revuelta detrás de la cara y en una revuelta con el vértice del lado
    de la roca pero dentro de la banda asentada, el asiento no cambia."""

    def test_a_vertex_inside_the_band_is_seated(self) -> None:
        """Spec 0.7: una revuelta cuyo vértice de la guía queda del lado de la roca a 2,69 m del eje asentado, dentro de la banda (W/2 = 4 m),
        no va por la guía (``Seat.behind`` vacío) y el primer tramo es el de a mano a ≤ 1 mm; la misma guía 2 m más hacia la roca (el vértice a
        4,72 m, fuera de la banda) sí."""
        p0, vertex = (0.0, 16.0), (100.0, 18.0)
        end = turned(p0, vertex, 80.0, 177.2)
        _guide, seat = seat_of((p0, vertex, end), plane, top=420.0, deviation_m=15.0)
        self.assertEqual(seat.behind, ())
        corner = int(np.argmin(np.hypot(*(np.asarray(seat.guide) - vertex).T)))
        self.assertLess(-HALF, float(seat.offset[corner]))
        self.assertLess(float(seat.offset[corner]), -2.0)
        by_hand = hand.seat(np.array([p0, vertex]), plane, hand.Grade(Fraction(400), Fraction(420)), deviation_m=15.0, rock="left")
        self.assertLess(float(np.max(np.hypot(*(np.asarray(seat.axis)[:corner - 1] - by_hand.axis[:corner - 1]).T))), 1e-3)
        deeper = np.array([p0, vertex, end]) + np.array([0.0, 2.0])
        _guide, seat = seat_of(tuple(deeper), plane, top=420.0, deviation_m=15.0)
        self.assertIn(corner, seat.behind)

    def test_a_switchback_on_the_face_is_seated(self) -> None:
        """Una revuelta con su vértice hacia el hueco del eje asentado y el comienzo de la guía 3,5 m del lado de la roca: ninguna estación va
        por la guía (la guía del lado de la roca lejos de una revuelta detrás de la cara no cuenta) y el primer tramo es el de a mano a ≤ 1 mm."""
        p0, vertex = (0.0, 8.0), (100.0, 2.0)
        end = turned(p0, vertex, 80.0, 177.2)
        _guide, seat = seat_of((p0, vertex, end), plane, top=420.0, deviation_m=15.0)
        self.assertEqual(seat.behind, ())
        self.assertLess(float(seat.offset[0]), -3.0)
        corner = int(np.argmin(np.hypot(*(np.asarray(seat.guide) - vertex).T)))
        self.assertGreater(float(seat.offset[corner]), 0.0)
        by_hand = hand.seat(np.array([p0, vertex]), plane, hand.Grade(Fraction(400), Fraction(420)), deviation_m=15.0, rock="left")
        self.assertLess(float(np.max(np.hypot(*(np.asarray(seat.axis)[:corner - 1] - by_hand.axis[:corner - 1]).T))), 1e-3)

    def test_inside_is_not_put_on_the_guide(self) -> None:
        """En «dentro», la misma guía detrás de la cara sigue rechazándose (el eje tendría que ir a la cara de las crestas, más allá del
        desvío): no va por la guía."""
        with self.assertRaises(messages.DesignError) as caught:
            seat_of((A, V, C), WALL.surface, mode="inside")
        self.assertIn(caught.exception.code, ("des.pit_guide_deviation", "des.pit_guide_no_contour"))

    def test_a_guide_toward_the_hollow_is_seated(self) -> None:
        """Una guía sobre el fondo, hacia el hueco del asiento: ninguna estación va por la guía y el eje es el de a mano a ≤ 1 mm."""
        points = np.array([(0.0, -3.0), (100.0, -3.0)])
        _guide, seat = seat_of(points, WALL.surface, top=405.0, deviation_m=15.0, numbers=())
        self.assertEqual(seat.behind, ())
        by_hand = hand.seat(points, WALL.surface, hand.Grade(Fraction(400), Fraction(405)), deviation_m=15.0, rock="left")
        self.assertLess(float(np.max(np.hypot(*(np.asarray(seat.axis) - by_hand.axis).T))), 1e-3)

    def test_the_face_never_reaching_the_level_is_still_rejected(self) -> None:
        """RF-032-04: una cara siempre por encima de la rasante, sin curva de nivel hacia el hueco hasta donde se busca, se sigue rechazando
        (``des.pit_guide_no_contour``)."""
        with self.assertRaises(messages.DesignError) as caught:
            seat_of(((0.0, 0.0), (100.0, 0.0)), lambda points: np.full(np.shape(points)[:-1], 450.0), numbers=())
        self.assertEqual(caught.exception.code, "des.pit_guide_no_contour")


if __name__ == "__main__":
    unittest.main()
