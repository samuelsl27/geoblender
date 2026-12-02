# SPDX-License-Identifier: GPL-3.0-or-later
"""Las comprobaciones de un avance, 2 (spec 022, T20; HU-022-4; RF-022-21; plan 022 A13; D-18).

``design.advance_check`` da, además de lo de la T19, **hallazgos de accesibilidad** (P2), con arrays y números y sin corregir nada:

- cada **banco** con berma real y ninguna celda de ella alcanzable (la accesibilidad de la 017): su cota, su ``n``, sus celdas, su área y su lugar; un banco sin berma no se da y,
  sin la máscara de lo alcanzable, se rechaza (no se supone);
- cada **curva de pista** de radio no mayor que el radio de revuelta (D-18) cuya sección pisa un relleno o una escombrera: su radio, el de revuelta, su longitud sobre relleno y su
  lugar; sin pistas, ninguno.

Las cuentas son a mano (celdas de 0,5 m en UTM) y la accesibilidad de un caso es la de ``road_access`` de la 017.
"""

from __future__ import annotations

import math
import statistics
import time
import unittest
from typing import Any

import numpy as np

from tests.support import road_data as rd
from tests.support.package import import_geoblender
from tests.unit.design.test_advance_check import ANCHOR, CELL, HEIGHT, NORTH, THICKNESS, WEST, Case, digest, drain, stair_case

check = import_geoblender("design.advance_check")
gis_grid = import_geoblender("gis.grid")
road_access = import_geoblender("design.road_access")

ROWS, COLS = 40, 100
TURN = 6.5
PLACE: dict[str, float] = {"west_m": WEST, "north_m": NORTH, "cell_m": CELL}


def benches() -> Case:
    """Cuatro franjas de 40 filas (ancla 100, altura 12): el terreno a 100 m (sin movimiento), el banco A a 88 m (columnas 20 a 39), una grada a 82 m (no es cota de ancla), el banco B a
    76 m (columnas 45 a 64, 800 celdas) y el fondo a 70 m (tampoco)."""
    case = Case(ROWS, COLS)
    case.mdt[:, 20:40] = 88.0
    case.mdt[:, 40:45] = 82.0
    case.mdt[:, 45:65] = 76.0
    case.mdt[:, 65:] = 70.0
    case.excavated = case.mdt.copy()
    return case


def find_benches(case: Case, reachable: Any, **changes: Any) -> tuple[Any, ...]:
    keys: dict[str, Any] = {**PLACE, "min_thickness_m": THICKNESS, "height_m": HEIGHT, "anchor_m": ANCHOR}
    keys.update(changes)
    return drain(check.unreached_benches_steps(case.mdt, case.start, case.declared, reachable, **keys))


def reach_of(*boxes: tuple[int, int, int, int]) -> np.ndarray:
    """Una máscara de lo alcanzable con las cajas ``(fila_primera, fila_siguiente, columna_primera, columna_siguiente)``."""
    found = np.zeros((ROWS, COLS), dtype=bool)
    for top, bottom, left, right in boxes:
        found[top:bottom, left:right] = True
    return found


class BenchTest(unittest.TestCase):
    """RF-022-21: los bancos sin un tramo de berma comunicado."""

    def test_an_isolated_bench_is_found_and_a_connected_one_is_not(self) -> None:
        """RF-022-21: el banco A (88 m) está alcanzable en su interior y el B (76 m), separado por una pared, no: solo el B sale, con su cota, su n (−2), sus 800 celdas, su área (200 m²) y su
        lugar (la primera celda en el orden de la rejilla, la caja y el centroide en locales y en absolutas)."""
        found = find_benches(benches(), reach_of((0, ROWS, 21, 39)))
        self.assertEqual([item.kind for item in found], ["bench_unreached"])
        item = found[0]
        self.assertEqual(item.level_m, 76.0)
        self.assertEqual(item.bench, -2)
        self.assertEqual(item.cells, 20 * ROWS)
        self.assertEqual(item.area_m2, 20 * ROWS * CELL * CELL)
        self.assertEqual(item.cell, (0, 45))
        self.assertEqual(item.box, (0, ROWS, 45, 65))
        self.assertEqual(item.place, (WEST + 45.5 * CELL, NORTH - 0.5 * CELL))
        self.assertEqual(item.local, (45.5 * CELL, -0.5 * CELL))
        self.assertEqual(item.centroid, (55.0 * CELL, -20.0 * CELL))

    def test_one_reachable_cell_communicates_the_whole_bench(self) -> None:
        """Un tramo de berma está comunicado si alguna de sus celdas es alcanzable (A11 de la 017): una sola celda alcanzable en cada banco y no sale ninguno."""
        self.assertEqual(find_benches(benches(), reach_of((10, 11, 30, 31), (39, 40, 64, 65))), ())

    def test_a_bench_without_a_berm_is_not_a_finding(self) -> None:
        """Sin berma no hay nada que comunicar: la grada de 82 m y el fondo de 70 m (no son cotas de ancla), el terreno sin movimiento y un terreno entero sin tocar no dan nada,
        aunque nada sea alcanzable."""
        case = benches()
        case.mdt[:, 20:65] = 100.0
        case.excavated = case.mdt.copy()
        self.assertEqual(find_benches(case, reach_of()), ())
        self.assertEqual(find_benches(Case(ROWS, COLS), reach_of()), ())

    def test_every_unreached_bench_is_a_finding_from_the_lowest_level_up(self) -> None:
        """Con nada alcanzable salen los dos bancos, del de menor cota al de mayor (76 m, n = −2, y 88 m, n = −1), cada uno con todas sus celdas de berma."""
        found = find_benches(benches(), reach_of())
        self.assertEqual([(item.level_m, item.bench, item.cells, item.cell) for item in found], [(76.0, -2, 800, (0, 45)), (88.0, -1, 800, (0, 20))])

    def test_a_bench_that_did_not_move_is_not_a_berm_of_the_advance(self) -> None:
        """Una berma a una cota de ancla que ya estaba así en la partida no es del diseño (movimiento ≤ el espesor mínimo): no cuenta."""
        case = benches()
        case.start[:, 45:65] = 76.0 + THICKNESS / 2.0
        self.assertEqual([item.level_m for item in find_benches(case, reach_of())], [88.0])

    def test_a_declared_surface_is_not_a_berm(self) -> None:
        """Una restauración o un relleno declarados a una cota de ancla no son una berma del diseño: el banco B tapado por una capa declarada no sale."""
        case = benches()
        layer = np.full((ROWS, COLS), np.nan)
        layer[:, 45:65] = 76.0
        case.declared = [layer]
        self.assertEqual([item.level_m for item in find_benches(case, reach_of())], [88.0])

    def test_the_height_and_the_anchor_may_be_maps(self) -> None:
        """La altura y el ancla de cada frente pueden ser mapas por celda: lo mismo que con números."""
        case = benches()
        same = find_benches(case, reach_of())
        mapped = find_benches(case, reach_of(), height_m=np.full((ROWS, COLS), HEIGHT), anchor_m=np.full((ROWS, COLS), ANCHOR))
        self.assertEqual(mapped, same)
        self.assertEqual(find_benches(case, reach_of(), anchor_m=np.full((ROWS, COLS), np.nan)), ())

    def test_the_reachable_mask_is_required_and_is_not_assumed(self) -> None:
        """Sin la máscara de lo alcanzable, o con una que no sea booleana o de la forma de la rejilla, se rechaza al llamar nombrándola: no se supone que todo sea alcanzable ni que nada
        lo sea."""
        case = benches()
        for bad in (None, np.ones((ROWS, COLS), dtype=int), np.ones((ROWS, COLS + 1), dtype=bool)):
            with self.subTest(bad=type(bad).__name__):
                with self.assertRaisesRegex(ValueError, "alcanzable"):
                    check.unreached_benches_steps(case.mdt, case.start, case.declared, bad, **PLACE, min_thickness_m=THICKNESS, height_m=HEIGHT, anchor_m=ANCHOR)

    def test_the_numbers_are_rejected_by_name(self) -> None:
        case = benches()
        for name, value, word in (("min_thickness_m", -0.1, "espesor"), ("cell_m", 0.0, "celda"), ("height_m", 0.0, "altura"), ("anchor_m", math.nan, "ancla"), ("west_m", math.inf, "oeste")):
            with self.subTest(name=name):
                keys: dict[str, Any] = {**PLACE, "min_thickness_m": THICKNESS, "height_m": HEIGHT, "anchor_m": ANCHOR}
                keys[name] = value
                with self.assertRaisesRegex(ValueError, word):
                    check.unreached_benches_steps(case.mdt, case.start, case.declared, reach_of(), **keys)

    def test_the_reachable_mask_of_the_017_is_the_one_that_decides(self) -> None:
        """Con la accesibilidad de verdad (``road_access.access``: pendiente hasta el 16 %, ancho 4 m, un punto de entrada sobre el banco A): el banco A, con 10 m de ancho, queda
        comunicado; el B, a 12 m por debajo con una pared de pendiente muy superior en medio, no, y sale solo él."""
        case = benches()
        grid = gis_grid.Grid(WEST, NORTH, CELL, CELL, COLS, ROWS)
        job = rd.access_job(grid, case.mdt, [(30.5 * CELL, (ROWS - 20.5) * CELL)])
        outcome = road_access.access(job)
        self.assertTrue(outcome.reachable[20, 30])
        self.assertFalse(outcome.reachable[20, 55])
        found = find_benches(case, outcome.reachable)
        self.assertEqual([(item.level_m, item.bench) for item in found], [(76.0, -2)])


# --- Las curvas de pista -----------------------------------------------------------------------------------------------------

STEP = 0.25
CENTRE = (15.0, -10.0)
"""El centro de los arcos (m, locales: x al este, y al norte, negativa al sur desde la esquina noroeste)."""


def arc(radius: float, degrees_from: float, degrees_to: float, *, centre: tuple[float, float] = CENTRE, step: float = STEP) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Las estaciones de un arco (locales, cada ``step`` m de arco) y su radio en cada una."""
    count = max(2, int(round(math.radians(abs(degrees_to - degrees_from)) * radius / step)) + 1)
    angle = np.radians(np.linspace(degrees_from, degrees_to, count))
    return centre[0] + radius * np.cos(angle), centre[1] + radius * np.sin(angle), np.full(count, radius)


def absolute(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return WEST + x, NORTH + y


def road(radius: float = 6.0, degrees_from: float = -90.0, degrees_to: float = 90.0, *, straight: float = math.nan, **options: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Una pista (absolutas): una recta antes, el arco y una recta después; el radio de la recta es ``straight`` (``NaN``, ``inf`` o 0)."""
    x, y, r = arc(radius, degrees_from, degrees_to, **options)
    lead = np.linspace(x[0] - 2.0, x[0], 8, endpoint=False), np.full(8, y[0] - 0.0)
    tail = np.linspace(x[-1], x[-1] + 2.0, 8)[1:], np.full(7, y[-1])
    xs = np.concatenate([lead[0], x, tail[0]])
    ys = np.concatenate([lead[1], y, tail[1]])
    rs = np.concatenate([np.full(8, straight), r, np.full(7, straight)])
    ax, ay = absolute(xs, ys)
    return ax, ay, rs


def fill_from_column(column: int) -> np.ndarray:
    found = np.zeros((40, 60), dtype=bool)
    found[:, column:] = True
    return found


def run_curves(roads: Any, fill: Any, *, turn: float = TURN, half: float = 0.0, **changes: Any) -> tuple[Any, ...]:
    keys: dict[str, Any] = {**PLACE, "turn_radius_m": turn, "half_width_m": half}
    keys.update(changes)
    return drain(check.turn_curves_steps(roads, fill, **keys))


def chord_length(radius: float, degrees: float) -> float:
    """La longitud del arco como poligonal con las estaciones de ``arc`` (la suma de sus cuerdas)."""
    count = max(2, int(round(math.radians(abs(degrees)) * radius / STEP)) + 1)
    return (count - 1) * 2.0 * radius * math.sin(math.radians(abs(degrees)) / (count - 1) / 2.0)


class CurveTest(unittest.TestCase):
    """RF-022-21, D-18: las curvas de pista de radio ≤ el de revuelta sobre un relleno o una escombrera."""

    def test_a_curve_of_6_m_on_a_fill_is_a_finding_with_its_radius_and_its_place(self) -> None:
        """RF-022-21: una curva de 6 m (≤ 6,5 m) cuyo arco entero (el medio círculo del este) pisa un relleno es un hallazgo: su radio (6), el de revuelta (6,5), su longitud sobre relleno (la del arco
        como poligonal, a mano), su pista (1) y su curva (1), y su lugar: la celda de la primera estación sobre relleno, con el centro de la celda en locales y en absolutas."""
        x, y, r = road()
        found = run_curves([(x, y, r)], fill_from_column(25))
        self.assertEqual([item.kind for item in found], ["curve_on_fill"])
        item = found[0]
        self.assertEqual((item.value, item.limit, item.road, item.curve), (6.0, TURN, 1, 1))
        self.assertAlmostEqual(item.length_m or 0.0, chord_length(6.0, 180.0), delta=1e-9)
        # la primera estación sobre relleno: la primera del arco (x = 15, y = −16: columna 30, fila 32), a mano
        self.assertEqual(item.cell, (32, 30))
        self.assertEqual(item.local, (30.5 * CELL, -32.5 * CELL))
        self.assertEqual(item.place, (WEST + 30.5 * CELL, NORTH - 32.5 * CELL))
        self.assertGreaterEqual(item.cells, 1)
        self.assertEqual(item.area_m2, item.cells * CELL * CELL)
        top, bottom, left, right = item.box
        self.assertTrue(top <= 32 < bottom and left <= 30 < right)

    def test_a_curve_of_12_m_is_not_a_turn(self) -> None:
        """Con un radio de 12 m (> 6,5 m) la misma curva sobre el mismo relleno no sale; con 6,5 m justos (= el de revuelta) sí, y con 6,5000001 m no."""
        fill = fill_from_column(5)
        x, y, r = road(12.0, -40.0, 40.0, centre=(5.0, -10.0))
        self.assertEqual(run_curves([(x, y, r)], fill), ())
        self.assertTrue(fill[np.floor((NORTH - y) / CELL).astype(int), np.floor((x - WEST) / CELL).astype(int)].all())  # la pista entera pisa el relleno
        x, y, r = road(6.5)
        self.assertEqual([item.value for item in run_curves([(x, y, r)], fill)], [6.5])
        x, y, r = road(6.5000001)
        self.assertEqual(run_curves([(x, y, r)], fill), ())

    def test_a_curve_of_6_m_on_the_natural_ground_is_not_a_finding(self) -> None:
        """Sin relleno ni escombrera bajo la sección (la máscara vacía) no sale nada."""
        x, y, r = road()
        self.assertEqual(run_curves([(x, y, r)], np.zeros((40, 60), dtype=bool)), ())

    def test_without_roads_there_are_no_findings(self) -> None:
        """Sin pistas (ninguna, o una con todas sus estaciones en recta) no hay hallazgos de curvas."""
        fill = np.ones((40, 60), dtype=bool)
        self.assertEqual(run_curves([], fill), ())
        self.assertEqual(run_curves((), fill), ())
        x, y, _ = road()
        self.assertEqual(run_curves([(x, y, np.full(x.size, np.nan))], fill), ())

    def test_a_straight_is_any_radius_that_is_not_a_positive_finite_number(self) -> None:
        """Una recta lleva ``NaN``, infinito o 0 (o un radio negativo): las tres formas de las rectas dan lo mismo y el radio de las rectas no se confunde con una curva."""
        fill = fill_from_column(5)
        base = run_curves([road(straight=math.nan)], fill)
        self.assertEqual(len(base), 1)
        for straight in (math.inf, 0.0, -3.0):
            with self.subTest(straight=straight):
                self.assertEqual(run_curves([road(straight=straight)], fill), base)

    def test_only_the_stations_on_fill_count_for_the_length(self) -> None:
        """Con un relleno que cubre solo parte del arco, la longitud sobre relleno es la de los tramos con las dos estaciones sobre relleno más la mitad de los del borde (oráculo, estación a
        estación) y es menor que la del arco entero."""
        x, y, r = road(6.0, 0.0, 180.0, centre=(15.2, -12.0))
        fill = fill_from_column(30)
        found = run_curves([(x, y, r)], fill)
        self.assertEqual(len(found), 1)
        col = np.floor((x - WEST) / CELL).astype(int)
        row = np.floor((NORTH - y) / CELL).astype(int)
        on = fill[row, col]
        curved = np.isfinite(r)
        expected = 0.0
        for i in range(len(x) - 1):
            if curved[i] and curved[i + 1]:
                expected += math.hypot(x[i + 1] - x[i], y[i + 1] - y[i]) * (int(on[i]) + int(on[i + 1])) / 2.0
        self.assertAlmostEqual(found[0].length_m or 0.0, expected, delta=1e-9)
        self.assertLess(found[0].length_m or 0.0, chord_length(6.0, 180.0))
        self.assertGreater(found[0].length_m or 0.0, chord_length(6.0, 180.0) / 4.0)

    def test_the_section_reaches_the_fill_by_its_half_width(self) -> None:
        """El relleno empieza 2 m al este del eje (columna 38 con el arco hasta x = 21): sin medio ancho (solo el eje) no sale, con 1 m tampoco y con 3 m (la sección llega) sí."""
        x, y, r = arc(6.0, -90.0, 90.0)
        pista = [(*absolute(x, y), r)]
        fill = np.zeros((40, 60), dtype=bool)
        fill[:, 46:] = True  # x ≥ 23 m: el arco llega a x = 21 m
        self.assertEqual(run_curves(pista, fill, half=0.0), ())
        self.assertEqual(run_curves(pista, fill, half=1.0), ())
        near = run_curves(pista, fill, half=3.0)
        self.assertEqual([(item.road, item.curve) for item in near], [(1, 1)])

    def test_every_curve_of_every_road_is_its_own_finding_in_order(self) -> None:
        """Dos pistas, y una con dos arcos de radios distintos seguidos (6 y 5 m, sin recta en medio) y una tercera curva de 12 m: salen por pista y, en ella, por curva, cada una con su
        número; la de 12 m no."""
        fill = np.ones((40, 60), dtype=bool)
        xa, ya, ra = arc(6.0, -90.0, 0.0)
        xb, yb, rb = arc(5.0, 0.0, 90.0, centre=(xa[-1] - 5.0, ya[-1]))
        xc, yc, rc = arc(12.0, 90.0, 180.0, centre=(xb[-1], yb[-1] - 12.0))
        two_arcs = (*absolute(np.concatenate([xa, xb, xc]), np.concatenate([ya, yb, yc])), np.concatenate([ra, rb, rc]))
        found = run_curves([road(), two_arcs], fill)
        self.assertEqual([(item.road, item.curve, item.value) for item in found], [(1, 1, 6.0), (2, 1, 6.0), (2, 2, 5.0)])

    def test_the_input_is_not_changed_and_the_result_is_the_same_bit_by_bit(self) -> None:
        """Ninguna entrada cambia (hash), también de solo lectura, y dos llamadas dan lo mismo."""
        pista = road()
        fill = fill_from_column(25)
        before = digest(*pista, fill)
        first = run_curves([pista], fill, half=1.0)
        second = run_curves([pista], fill, half=1.0)
        self.assertEqual(digest(*pista, fill), before)
        self.assertEqual(repr(first), repr(second))
        for array in (*pista, fill):
            array.flags.writeable = False
        self.assertEqual(run_curves([pista], fill, half=1.0), first)

    def test_closing_the_generator_midway_leaves_nothing(self) -> None:
        """Cancelar a mitad no deja nada: ninguna entrada cambia y la pasada siguiente es entera y da lo mismo."""
        pistas = [road(), road(5.0, centre=(15.0, -12.0))]
        fill = fill_from_column(20)
        expected = run_curves(pistas, fill, half=1.0)
        before = digest(*pistas[0], *pistas[1], fill)
        work = check.turn_curves_steps(pistas, fill, **PLACE, turn_radius_m=TURN, half_width_m=1.0)
        self.assertIsNone(next(work))
        work.close()
        self.assertEqual(digest(*pistas[0], *pistas[1], fill), before)
        self.assertEqual(run_curves(pistas, fill, half=1.0), expected)

    def test_the_inputs_are_rejected_by_name(self) -> None:
        """Una pista que no case, unas coordenadas que no sean finitas, un relleno que no sea una máscara, un radio de revuelta que no sea positivo o un medio ancho negativo se rechazan
        al llamar."""
        x, y, r = road()
        fill = fill_from_column(25)
        cases: list[tuple[str, Any, Any, dict[str, Any]]] = [
            ("pista", [(x, y[:-1], r)], fill, {}), ("pista", [(x, y)], fill, {}), ("pista", "pista", fill, {}),
            ("finit", [(np.where(np.arange(x.size) == 3, np.nan, x), y, r)], fill, {}), ("relleno", [(x, y, r)], fill.astype(int), {}),
            ("relleno", [(x, y, r)], fill[0], {}), ("revuelta", [(x, y, r)], fill, {"turn": 0.0}), ("revuelta", [(x, y, r)], fill, {"turn": math.nan}),
            ("ancho", [(x, y, r)], fill, {"half": -1.0}), ("celda", [(x, y, r)], fill, {"cell_m": 0.0}), ("pista", [([], [], [])], fill, {})]
        for word, roads, mask, options in cases:
            with self.subTest(word=word, options=options):
                with self.assertRaisesRegex(ValueError, word):
                    run_curves(roads, mask, **options)


class RaisedTest(unittest.TestCase):
    """``raised_cells``: el relleno o la escombrera, donde la superficie declarada pasa de la partida en más del espesor mínimo."""

    def test_a_surface_above_the_start_by_more_than_the_thickness_is_raised(self) -> None:
        start = np.full((3, 4), 100.0)
        surface = np.full((3, 4), np.nan)
        surface[0, 0] = 100.1 + 1e-9
        surface[0, 1] = 100.1
        surface[0, 2] = 99.0
        surface[1, 0] = 105.0
        surface[1, 1] = np.inf
        raised = check.raised_cells(surface, start, min_thickness_m=0.1)
        self.assertEqual(raised.dtype, np.bool_)
        self.assertEqual(np.argwhere(raised).tolist(), [[0, 0], [1, 0]])

    def test_the_shapes_and_the_thickness_are_rejected_by_name(self) -> None:
        with self.assertRaisesRegex(ValueError, "partida"):
            check.raised_cells(np.zeros((3, 4)), np.zeros((3, 5)), min_thickness_m=0.1)
        with self.assertRaisesRegex(ValueError, "espesor"):
            check.raised_cells(np.zeros((3, 4)), np.zeros((3, 4)), min_thickness_m=-1.0)


# --- Encaja en la entrada única -----------------------------------------------------------------------------------------------


class WholeTest(unittest.TestCase):
    """``check`` y ``check_steps`` dan los hallazgos de la T19 igual que antes y, si se piden, los de la accesibilidad detrás."""

    def case(self) -> tuple[Case, dict[str, Any]]:
        case = benches()
        case.mdt[2:5, 2:8] = 100.0 + 2.0  # un montículo sin relleno: un hallazgo de la T19
        case.excavated = case.mdt.copy()
        pista = road(6.0, centre=(15.0, -10.0))
        access: dict[str, Any] = {"reachable": reach_of((0, ROWS, 21, 39)), "roads": [pista], "fill": np.pad(fill_from_column(25), ((0, 0), (0, 40))), "turn_radius_m": TURN,
                                  "half_width_m": 0.5}
        return case, access

    def run_all(self, case: Case, access: dict[str, Any]) -> tuple[Any, ...]:
        return check.check(*case.arguments(), **case.keywords(), **access)

    def test_without_the_access_arguments_the_result_is_that_of_the_t19(self) -> None:
        """Sin ninguno de los argumentos de la accesibilidad el resultado es exactamente el de antes (y sin ninguno de sus tipos)."""
        case, _ = self.case()
        found = case.run()
        self.assertEqual(found, check.check(*case.arguments(), **case.keywords(), reachable=None, roads=None))
        self.assertTrue({item.kind for item in found}.isdisjoint(check.ACCESS_KINDS))
        self.assertGreater(len(found), 0)

    def test_the_access_findings_come_after_those_of_the_t19_in_the_order_of_the_kinds(self) -> None:
        """Con la accesibilidad salen primero, igual que antes, los de la T19 y, detrás, los bancos sin berma comunicada y las curvas, en el orden de ``ACCESS_KINDS``."""
        case, access = self.case()
        before = case.run()
        found = self.run_all(case, access)
        self.assertEqual(found[:len(before)], before)
        kinds = [item.kind for item in found[len(before):]]
        self.assertEqual(kinds, ["bench_unreached", "curve_on_fill"])
        self.assertEqual(sorted(kinds, key=check.ACCESS_KINDS.index), kinds)
        self.assertEqual(found[len(before)].level_m, 76.0)
        self.assertEqual(found[-1].value, 6.0)

    def test_every_function_gives_its_own_findings_and_check_is_their_concatenation(self) -> None:
        case, access = self.case()
        keys = case.keywords()
        place = {"west_m": keys["west_m"], "north_m": keys["north_m"], "cell_m": keys["cell_m"]}
        parts: list[Any] = list(case.run())
        parts += drain(check.unreached_benches_steps(case.mdt, case.start, case.declared, access["reachable"], min_thickness_m=keys["min_thickness_m"],
                                                     height_m=keys["height_m"], anchor_m=keys["anchor_m"], **place))
        parts += drain(check.turn_curves_steps(access["roads"], access["fill"], turn_radius_m=TURN, half_width_m=0.5, **place))
        self.assertEqual(tuple(parts), self.run_all(case, access))

    def test_no_roads_means_no_curve_findings_but_the_benches_still_come(self) -> None:
        case, access = self.case()
        access["roads"] = []
        for key in ("fill", "turn_radius_m", "half_width_m"):
            del access[key]
        found = self.run_all(case, access)
        self.assertEqual({item.kind for item in found} & set(check.ACCESS_KINDS), {"bench_unreached"})

    def test_the_reachable_mask_is_required_as_soon_as_any_access_argument_is_given(self) -> None:
        """Pistas, relleno, radio de revuelta o medio ancho sin la máscara de lo alcanzable se rechazan al llamar (no se supone nada); con pistas, hace falta lo demás."""
        case, access = self.case()
        for given in ("roads", "fill", "turn_radius_m", "half_width_m"):
            with self.subTest(given=given):
                with self.assertRaisesRegex(ValueError, "alcanzable"):
                    check.check_steps(*case.arguments(), **case.keywords(), **{given: access[given]})
        for missing in ("fill", "turn_radius_m", "half_width_m"):
            with self.subTest(missing=missing):
                partial = {key: value for key, value in access.items() if key != missing}
                with self.assertRaisesRegex(ValueError, "pistas"):
                    check.check_steps(*case.arguments(), **case.keywords(), **partial)

    def test_no_input_changes_and_the_result_is_the_same_bit_by_bit(self) -> None:
        case, access = self.case()
        arrays = (*case.arrays(), access["reachable"], access["fill"], *access["roads"][0])
        before = digest(*arrays)
        first = self.run_all(case, access)
        second = self.run_all(case, access)
        self.assertEqual(digest(*arrays), before)
        self.assertEqual(repr(first), repr(second))

    def test_closing_the_generator_midway_leaves_nothing_and_the_next_pass_is_whole(self) -> None:
        case, access = self.case()
        expected = self.run_all(case, access)
        arrays = (*case.arrays(), access["reachable"], access["fill"], *access["roads"][0])
        before = digest(*arrays)
        work = check.check_steps(*case.arguments(), **case.keywords(), **access)
        for _ in range(6):
            self.assertIsNone(next(work))
        work.close()
        self.assertEqual(digest(*arrays), before)
        work = check.check_steps(*case.arguments(), **case.keywords(), **access)
        steps = 0
        try:
            while True:
                next(work)
                steps += 1
        except StopIteration as done:
            self.assertEqual(done.value, expected)
        self.assertGreater(steps, 6)


class FindingTest(unittest.TestCase):
    def test_the_new_kinds_are_findings_and_the_old_ones_stay(self) -> None:
        self.assertEqual(check.KINDS, ("dig_outside", "mdt_rises", "wall", "berm_narrow"))
        self.assertEqual(check.ACCESS_KINDS, ("bench_unreached", "curve_on_fill"))
        for kind in check.ACCESS_KINDS:
            item = check.CheckFinding(kind, 1, (0, 0), (0, 1, 0, 1), (0.25, -0.25), (0.25, -0.25), (1.0, 2.0), 0.25)
            self.assertEqual((item.kind, item.bench, item.road, item.curve), (kind, None, None, None))
        with self.assertRaises(ValueError):
            check.CheckFinding("other", 1, (0, 0), (0, 1, 0, 1), (0.25, -0.25), (0.25, -0.25), (1.0, 2.0), 0.25)


class CostTest(unittest.TestCase):
    """RNF-022-03 y RNF-022-05: las comprobaciones de accesibilidad sobre 400.000 celdas y una pista de 10.000 estaciones (se anota en la verificación)."""

    REPEATS = 5
    MEDIAN_LIMIT_S = 0.1
    CALL_LIMIT_S = 0.2

    def test_400_000_cells_and_a_long_road(self) -> None:
        """Un banco por cada 12 m de la escalera (500 × 800 celdas con la escalera rígida) sin nada alcanzable y una pista en zigzag de 10.000 estaciones con 40 curvas de 6 m sobre un
        relleno de toda la rejilla: ≤ 10 s en total y cada paso ≤ 0,2 s (la mediana de los pasos más largos de 5 pasadas, ≤ 0,1 s)."""
        case = stair_case(500, 800, front_m=300.0)
        case.options.update(height_m=9.0, anchor_m=1004.0)
        reachable = np.zeros(case.mdt.shape, dtype=bool)
        stations = 10_000
        s = np.arange(stations, dtype=np.float64) * 0.5
        x = WEST + 50.0 + s % 300.0
        y = NORTH - 50.0 - (s // 300.0) * 3.0
        radius = np.where((np.arange(stations) // 250) % 2 == 0, 6.0, math.nan)
        access: dict[str, Any] = {"reachable": reachable, "roads": [(x, y, radius)], "fill": np.ones(case.mdt.shape, dtype=bool), "turn_radius_m": TURN, "half_width_m": 3.0}
        longest: list[float] = []
        totals: list[float] = []
        for _ in range(self.REPEATS):
            work = check.check_steps(*case.arguments(), **case.keywords(), **access)
            times: list[float] = []
            started = before = time.perf_counter()
            try:
                while True:
                    next(work)
                    now = time.perf_counter()
                    times.append(now - before)
                    before = now
            except StopIteration as done:
                found = done.value
            totals.append(time.perf_counter() - started)
            longest.append(max(times))
            kinds = {item.kind for item in found}
            self.assertIn("bench_unreached", kinds)
            self.assertIn("curve_on_fill", kinds)
        self.assertLess(max(totals), 10.0, f"{max(totals):.2f} s")
        self.assertLessEqual(statistics.median(longest), self.MEDIAN_LIMIT_S, f"mediana de los pasos más largos, {statistics.median(longest):.4f} s")
        self.assertLessEqual(max(longest), self.CALL_LIMIT_S, f"el paso más largo, {max(longest):.4f} s")


if __name__ == "__main__":
    unittest.main()
