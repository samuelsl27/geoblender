# SPDX-License-Identifier: GPL-3.0-or-later
"""Las comprobaciones de un avance, 1 (spec 022, T19; HU-022-4; RF-022-18, RF-022-19; plan 022 A13; CE-022-06).

``design.advance_check`` da **hallazgos** (nunca corrige nada) de un avance, con arrays y números:

- RF-022-18: la excavación por debajo de la final o fuera del dominio y el MDT que sube sobre la partida sin un relleno ni una escombrera declarados
  ni restauración, con su área, su volumen y su diferencia máxima, en componentes 4-conexas;
- RF-022-19: las paredes (inclinación de celda por encima de la cara más la tolerancia de cara) y los tramos de berma más estrechos que la berma del
  perfil, con las cotas reales de las bermas (RF-013-28; la apertura con un disco de ``B/2`` menos media celda);
- una entrada única, ``check``, que da la tupla de hallazgos en un orden estable, y su versión por pasos, cancelable.

Las cuentas son **a mano** (celdas de 0,5 m en UTM, con la partida plana) y la escalera rígida es la de la T12 (``advance_surface``).
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import math
import statistics
import time
import unittest
from typing import Any

import numpy as np

from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR

check = import_geoblender("design.advance_check")
surface = import_geoblender("design.advance_surface")

CELL = 0.5
AREA = CELL * CELL
WEST = 500000.0
NORTH = 4400120.0
THICKNESS = 0.1
FACE = 75.0
TOLERANCE = 1.0
BERM = 3.5
HEIGHT = 12.0
ANCHOR = 100.0
ROWS, COLS = 40, 60
GROUND = 100.0
FLOOR = 70.0


def bits(values: np.ndarray) -> bytes:
    return np.ascontiguousarray(values, dtype=np.float64).tobytes()


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


class Case:
    """Las entradas de una comprobación; ``run`` llama a ``check.check`` con ellas."""

    def __init__(self, rows: int = ROWS, cols: int = COLS, ground: float = GROUND, floor: float = FLOOR) -> None:
        self.start = np.full((rows, cols), ground)
        self.mdt = self.start.copy()
        self.excavated = self.start.copy()
        self.final = np.full((rows, cols), floor)
        self.domain = np.ones((rows, cols), dtype=bool)
        self.declared: list[np.ndarray] = []
        self.options: dict[str, Any] = {}

    def arrays(self) -> tuple[np.ndarray, ...]:
        return (self.mdt, self.excavated, self.start, self.final, self.domain, *self.declared)

    def arguments(self) -> tuple[Any, ...]:
        return (self.mdt, self.excavated, self.start, self.final, self.domain, self.declared)

    def keywords(self) -> dict[str, Any]:
        found: dict[str, Any] = {
            "west_m": WEST, "north_m": NORTH, "cell_m": CELL, "min_thickness_m": THICKNESS, "height_m": HEIGHT, "anchor_m": ANCHOR,
            "berm_m": BERM, "face_deg": FACE, "tolerance_deg": TOLERANCE}
        found.update(self.options)
        return found

    def run(self) -> tuple[Any, ...]:
        return check.check(*self.arguments(), **self.keywords())

    def kind(self, name: str) -> list[Any]:
        return [item for item in self.run() if item.kind == name]


def terrace(berm_cells: int, *, rows: int = ROWS, cols: int = COLS) -> Case:
    """Una terraza a mano (ancla 100, altura 12): el terreno natural a 100 m hasta la columna 19, una berma de ``berm_cells`` celdas a 88 m y el fondo a 76 m."""
    case = Case(rows, cols)
    case.mdt[:, 20:20 + berm_cells] = 88.0
    case.mdt[:, 20 + berm_cells:] = 76.0
    case.excavated = case.mdt.copy()
    case.final = np.full((rows, cols), 70.0)
    return case


def stair_case(rows: int = 30, cols: int = 200, front_m: float = 80.0) -> Case:
    """La escalera rígida de la T12 (9 m, 75°, berma de 3,5 m, ancla 1.004 m) sobre una ladera plana a 1.100 m con la final a 1.020 m, en toda la rejilla."""
    case = Case(rows, cols, 1100.0, 1020.0)
    along = (np.arange(cols) + 0.5) * CELL
    behind = np.broadcast_to(front_m - along, (rows, cols))
    z_ref = surface.reference_level(1004.0, 9.0, 1100.0)
    tread = surface.stair(behind, 9.0, math.tan(math.radians(FACE)), BERM, 1004.0, z_ref)
    case.excavated = surface.excavation(case.start, case.final, tread)
    case.mdt = case.excavated.copy()
    case.options.update(height_m=9.0, anchor_m=1004.0)
    return case


class SeededTest(unittest.TestCase):
    """CE-022-06: una pared vertical y una berma cortada, sembradas, salen como hallazgos en su lugar, con su área o su longitud."""

    def test_a_vertical_wall_of_12_m_in_one_cell_is_a_finding_at_its_place(self) -> None:
        """RF-022-19, CE-022-06: un escalón de 12 m en una celda (88 m entre vecinas de 100 m) es una pared de 87,6° (tan = 24) sobre los 73° de la cara más la tolerancia: un hallazgo
        de 0,25 m² en la celda (20, 30), con el centro de la celda en absolutas (float64) y en locales."""
        case = Case()
        case.mdt[20, 30] = 88.0
        case.excavated = case.mdt.copy()
        found = case.run()
        self.assertEqual([item.kind for item in found], ["wall"])
        wall = found[0]
        self.assertEqual(wall.cells, 1)
        self.assertEqual(wall.cell, (20, 30))
        self.assertEqual(wall.box, (20, 21, 30, 31))
        self.assertEqual(wall.area_m2, AREA)
        self.assertAlmostEqual(wall.value, math.degrees(math.atan(24.0)), delta=1e-9)
        self.assertEqual(wall.limit, FACE + TOLERANCE)
        self.assertEqual(wall.place, (WEST + 30.5 * CELL, NORTH - 20.5 * CELL))
        self.assertEqual(wall.local, (30.5 * CELL, -20.5 * CELL))
        self.assertEqual(wall.centroid, wall.local)
        self.assertEqual(wall.length_m, CELL)
        self.assertIsNone(wall.volume_m3)

    def test_a_berm_cut_to_2_m_is_a_narrow_berm_finding_at_its_place(self) -> None:
        """RF-022-19, CE-022-06: una berma de 5 m (10 celdas de 0,5 m a 88 m, cota de ancla) con un tramo de 20 filas (10 m) donde solo quedan 2 m (4 celdas) sale como hallazgo
        de berma estrecha a la cota 88 m, con el ancho medido (3 celdas de disco: ±1 celda), el ancho que se esperaba (5 m), su área y su longitud, en el tramo."""
        case = terrace(10)
        case.mdt[20:40, 24:30] = 76.0
        case.excavated = case.mdt.copy()
        narrow = case.kind("berm_narrow")
        self.assertEqual(len(narrow), 1)
        item = narrow[0]
        self.assertEqual(item.level_m, 88.0)
        self.assertEqual(item.limit, BERM)
        self.assertGreaterEqual(item.value, 2.0 - CELL)
        self.assertLessEqual(item.value, 2.0)
        r0, r1, c0, c1 = item.box
        self.assertTrue(20 <= r0 and r1 <= 40 and 20 <= c0 and c1 <= 24, item.box)
        self.assertTrue(r0 <= item.cell[0] < r1 and c0 <= item.cell[1] < c1)
        self.assertEqual(item.area_m2, item.cells * AREA)
        self.assertGreater(item.cells, 20)
        self.assertGreater(item.length_m, 4.0)
        self.assertAlmostEqual(item.length_m, item.area_m2 / item.value, delta=1e-9)
        self.assertEqual(item.place, (WEST + (item.cell[1] + 0.5) * CELL, NORTH - (item.cell[0] + 0.5) * CELL))

    def test_the_whole_berm_at_its_width_is_no_finding(self) -> None:
        """RF-022-19: la misma terraza con una berma de 5 m entera no da ningún tramo estrecho (los extremos y las esquinas de la berma no son franjas)."""
        self.assertEqual(terrace(10).kind("berm_narrow"), [])

    def test_the_berm_width_rule_is_the_berm_minus_half_a_cell(self) -> None:
        """RF-022-19 (regla documentada): una berma sobrevive si cabe un disco de radio ``B/2 − media celda`` (1,5 m: 7 celdas de ancho con celdas de 0,5 m); de 4 m (8 celdas) y de
        3,5 m (7 celdas) pasa; de 3 m (6 celdas), no: todo su largo es un tramo estrecho."""
        self.assertEqual(terrace(8).kind("berm_narrow"), [])
        self.assertEqual(terrace(7).kind("berm_narrow"), [])
        narrow = terrace(6).kind("berm_narrow")
        self.assertEqual(len(narrow), 1)
        self.assertEqual(narrow[0].level_m, 88.0)
        self.assertEqual(narrow[0].cells, 6 * ROWS)
        self.assertEqual(narrow[0].box, (0, ROWS, 20, 26))

    def test_a_berm_of_a_per_cell_map_uses_its_own_width(self) -> None:
        """RF-022-19: ``berm_m`` puede ser un mapa por celda (el perfil de cada frente): una berma de 3 m (6 celdas) es estrecha para 5 m y no para 3 m."""
        case = terrace(6)
        self.assertEqual(len(case.kind("berm_narrow")), 1)
        case.options["berm_m"] = np.full((ROWS, COLS), 3.0)
        self.assertEqual(case.kind("berm_narrow"), [])

    def test_a_straight_cell_dug_below_the_final_surface_is_a_finding(self) -> None:
        """RF-022-18: una excavación a 66 m con la final a 70 m (4 m por debajo, más que el espesor mínimo): 15 celdas, 3,75 m², 15 m³ y 4 m de diferencia máxima, en su lugar."""
        case = Case()
        case.excavated[5:8, 5:10] = 66.0
        found = case.run()
        self.assertEqual([item.kind for item in found], ["dig_outside"])
        item = found[0]
        self.assertEqual(item.cells, 15)
        self.assertEqual(item.area_m2, 15 * AREA)
        self.assertAlmostEqual(item.volume_m3, 15 * 4.0 * AREA, delta=1e-9)
        self.assertEqual(item.max_diff_m, 4.0)
        self.assertEqual(item.box, (5, 8, 5, 10))
        self.assertEqual(item.cell, (5, 5))
        self.assertEqual(item.place, (WEST + 5.5 * CELL, NORTH - 5.5 * CELL))
        self.assertEqual(item.centroid, ((7.0 + 0.5) * CELL, -(6.0 + 0.5) * CELL))

    def test_a_dig_outside_the_domain_is_a_finding_with_the_dug_depth(self) -> None:
        """RF-022-18: lo excavado fuera del dominio (3 × 5 celdas excavadas 10 m, a 90 m, por encima de la final) sale con su área, su volumen (la profundidad excavada) y su diferencia
        máxima; lo no excavado fuera del dominio (la excavación igual a la partida) y lo que no tiene dato, no."""
        case = Case()
        case.domain[:, :20] = False
        case.excavated[3:6, 10:15] = 90.0
        case.excavated[10:12, 2:4] = np.nan
        found = case.run()
        self.assertEqual([item.kind for item in found], ["dig_outside"])
        item = found[0]
        self.assertEqual(item.cells, 15)
        self.assertAlmostEqual(item.volume_m3, 15 * 10.0 * AREA, delta=1e-9)
        self.assertEqual(item.max_diff_m, 10.0)
        self.assertEqual(item.box, (3, 6, 10, 15))

    def test_a_dig_inside_the_domain_between_the_start_and_the_final_is_not_a_finding(self) -> None:
        """RF-022-18: excavar dentro del dominio y por encima de la final es lo normal: ningún hallazgo."""
        case = Case()
        case.excavated[3:6, 30:35] = 90.0
        self.assertEqual(case.run(), ())

    def test_the_dug_cells_are_grouped_by_edge_not_by_corner(self) -> None:
        """RF-022-18: las componentes son 4-conexas: dos celdas que solo se tocan en una esquina son dos hallazgos, en el orden de su primera celda."""
        case = Case()
        case.excavated[6, 6] = 60.0
        case.excavated[5, 5] = 60.0
        found = case.run()
        self.assertEqual([item.cell for item in found], [(5, 5), (6, 6)])

    def test_a_dig_below_the_final_inside_and_one_outside_the_domain_give_two_findings(self) -> None:
        """RF-022-18: una zona por debajo de la final (dentro del dominio) y otra fuera del dominio son dos hallazgos del mismo tipo, cada uno con su diferencia (4 m y 10 m)."""
        case = Case()
        case.domain[:, :20] = False
        case.excavated[5:8, 25:30] = 66.0
        case.excavated[20:22, 3:6] = 90.0
        found = case.run()
        self.assertEqual([item.kind for item in found], ["dig_outside", "dig_outside"])
        self.assertEqual([item.max_diff_m for item in found], [4.0, 10.0])


class RisesTest(unittest.TestCase):
    """RF-022-18: el MDT que sube sobre la partida sin relleno ni escombrera declarados ni restauración."""

    def bump(self) -> Case:
        case = Case()
        case.mdt[10:15, 10:20] = GROUND + 3.0
        case.excavated = case.start.copy()
        return case

    def test_a_rise_without_a_declared_fill_is_a_finding_with_its_area_volume_and_difference(self) -> None:
        """RF-022-18: un montículo de 3 m (5 × 10 celdas): 12,5 m², 37,5 m³ y 3 m de diferencia máxima, en su lugar."""
        found = self.bump().kind("mdt_rises")
        self.assertEqual(len(found), 1)
        item = found[0]
        self.assertEqual(item.cells, 50)
        self.assertEqual(item.area_m2, 50 * AREA)
        self.assertAlmostEqual(item.volume_m3, 50 * 3.0 * AREA, delta=1e-9)
        self.assertEqual(item.max_diff_m, 3.0)
        self.assertEqual(item.box, (10, 15, 10, 20))
        self.assertEqual(item.cell, (10, 10))

    def test_a_declared_fill_or_dump_is_not_a_rise_without_a_fill(self) -> None:
        """RF-022-18: donde hay un relleno o una escombrera declarados (una superficie con dato, también como máscara) lo que sube no es un hallazgo de «sube sin relleno»."""
        for declare in ("surface", "mask"):
            with self.subTest(declared=declare):
                case = self.bump()
                if declare == "surface":
                    layer = np.full((ROWS, COLS), np.nan)
                    layer[8:17, 8:22] = 103.0
                    case.declared = [layer]
                else:
                    mask = np.zeros((ROWS, COLS), dtype=bool)
                    mask[8:17, 8:22] = True
                    case.declared = [mask]
                self.assertEqual(case.kind("mdt_rises"), [])

    def test_the_restoration_layer_declares_too_and_the_part_outside_the_footprint_is_a_finding(self) -> None:
        """RF-022-18: la capa de la restauración cuenta como declarada; con una huella que cubre solo las columnas 10 a 14, salen las otras cinco (25 celdas, 18,75 m³)."""
        case = self.bump()
        layer = np.full((ROWS, COLS), np.nan)
        layer[8:17, 8:15] = 103.0
        case.declared = [layer]
        found = case.kind("mdt_rises")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].cells, 5 * 5)
        self.assertEqual(found[0].box, (10, 15, 15, 20))
        self.assertAlmostEqual(found[0].volume_m3, 25 * 3.0 * AREA, delta=1e-9)

    def test_the_minimum_thickness_decides_and_is_strict(self) -> None:
        """RF-022-18: la diferencia pasa del espesor mínimo de la 012 (``>``, estricto): con e = 0,25 m, +0,25 m no es un hallazgo y +0,5 m sí; y una celda sin dato no sube."""
        case = Case()
        case.options["min_thickness_m"] = 0.25
        case.mdt[10, 10] = GROUND + 0.25
        case.mdt[20, 20] = GROUND + 0.5
        case.mdt[25, 25] = np.nan
        found = case.kind("mdt_rises")
        self.assertEqual([item.cell for item in found], [(20, 20)])

    def test_a_declared_cell_with_no_data_in_the_surface_declares_nothing(self) -> None:
        """RF-022-18: una superficie declarada solo declara donde tiene dato (``NaN`` = sin dato: no cubre)."""
        case = self.bump()
        case.declared = [np.full((ROWS, COLS), np.nan)]
        self.assertEqual(len(case.kind("mdt_rises")), 1)


class WallsTest(unittest.TestCase):
    """RF-022-19: las paredes, con la tolerancia de cara de la 013."""

    def step_case(self, drop: float) -> Case:
        """Una grada: el terreno a 100 m y, desde la columna 30, ``100 − drop`` m (en las 40 filas)."""
        case = Case()
        case.mdt[:, 30:] = GROUND - drop
        case.excavated = case.mdt.copy()
        case.final = np.full((ROWS, COLS), 0.0)
        case.options.update(face_deg=45.0, tolerance_deg=0.0)
        return case

    def test_a_wall_at_the_exact_limit_is_not_a_finding_and_above_it_is(self) -> None:
        """RF-022-19, CE-022-06: con la cara a 45° y tolerancia 0, un escalón de 0,5 m entre celdas de 0,5 m (tan = 1, 45° exactos) no sale; de 0,51 m (45,57°), sí: la columna
        entera (40 celdas, 10 m²)."""
        self.assertEqual(self.step_case(0.5).kind("wall"), [])
        found = self.step_case(0.51).kind("wall")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].cells, ROWS)
        self.assertEqual(found[0].box, (0, ROWS, 30, 31))
        self.assertEqual(found[0].area_m2, ROWS * AREA)
        self.assertAlmostEqual(found[0].value, math.degrees(math.atan(0.51 / 0.5)), delta=1e-9)
        self.assertEqual(found[0].limit, 45.0)

    def test_the_face_tolerance_is_applied(self) -> None:
        """RF-022-19: una pared de 76,5° con la cara de 75° sale con tolerancia de 1° (límite 76°) y no con 2° (límite 77°)."""
        drop = math.tan(math.radians(76.5)) * CELL
        case = self.step_case(drop)
        case.options.update(face_deg=75.0, tolerance_deg=1.0)
        self.assertEqual(len(case.kind("wall")), 1)
        case.options.update(tolerance_deg=2.0)
        self.assertEqual(case.kind("wall"), [])

    def test_the_face_can_be_a_map_per_cell(self) -> None:
        """RF-022-19: la cara del perfil de cada celda (un mapa, como en el informe de la 013): la pared de 76,5° pasa donde la cara es de 80° y sale donde es de 75°; ``NaN`` (sin perfil) no compara."""
        drop = math.tan(math.radians(76.5)) * CELL
        case = self.step_case(drop)
        faces = np.full((ROWS, COLS), 75.0)
        faces[:20, :] = 80.0
        faces[35:38, :] = np.nan
        case.options.update(face_deg=faces, tolerance_deg=1.0)
        found = case.kind("wall")
        self.assertEqual(len(found), 2)  # filas 20 a 34 y 38 a 39 de la columna 30 (las 35 a 37, sin perfil, no comparan)
        self.assertEqual([item.cells for item in found], [15, 2])

    def test_natural_ground_steeper_than_the_face_is_not_a_wall(self) -> None:
        """RF-022-19: solo comprueba donde el MDT se movió respecto de la partida: un terreno natural más empinado que la cara no es una pared de un cosido."""
        case = Case()
        case.start[:, 30:] = 50.0  # un escarpe natural
        case.mdt = case.start.copy()
        case.excavated = case.start.copy()
        self.assertEqual(case.kind("wall"), [])

    def test_the_rigid_stair_alone_has_no_walls_and_no_findings(self) -> None:
        """RF-022-19, CE-022-06: la escalera rígida de la T12 (pendiente ≤ tan α, bermas de 5 m a las cotas de ancla) sobre una ladera, sin cosidos, da 0 hallazgos: ni paredes (aun con
        tolerancia 0°), ni bermas estrechas, ni excavación fuera de lugar, ni subidas."""
        case = stair_case()
        self.assertGreater(int(np.count_nonzero(case.mdt != case.start)), 1000)
        self.assertEqual(case.run(), ())
        case.options["tolerance_deg"] = 0.0
        self.assertEqual(case.run(), ())

    def test_the_same_stair_with_seams_gives_the_walls_of_its_joins(self) -> None:
        """RF-022-19: la misma escalera solo entre las filas 10 y 19 (fuera, el MDT es la partida) tiene dos paredes largas, las de los cosidos del norte y del sur con el terreno, que salen
        como dos hallazgos con su lugar; ningún otro tipo."""
        case = stair_case()
        outside = np.ones(case.mdt.shape, dtype=bool)
        outside[10:20] = False
        case.mdt = np.where(outside, case.start, case.mdt)
        case.excavated = case.mdt.copy()
        found = case.run()
        self.assertEqual([item.kind for item in found], ["wall", "wall"])
        self.assertEqual({item.cell[0] for item in found}, {10, 19})
        self.assertTrue(all(item.value > FACE + TOLERANCE for item in found))
        self.assertTrue(all(item.cells > 100 for item in found))


class PurityTest(unittest.TestCase):
    """Nunca corrige: las superficies no cambian; el orden y los bits son estables; cancelar no deja nada."""

    def messy(self) -> Case:
        case = terrace(10)
        case.mdt[20:40, 24:30] = 76.0
        case.mdt[2:5, 2:8] = GROUND + 2.0
        case.mdt[8, 50] = 80.0
        case.excavated = case.mdt.copy()
        case.excavated[30:33, 3:9] = 60.0
        case.domain[:, :3] = False
        case.excavated[20, 0:3] = 90.0
        layer = np.full((ROWS, COLS), np.nan)
        layer[0:3, 0:4] = 99.0
        case.declared = [layer]
        return case

    def test_the_findings_come_in_a_stable_order_of_kinds(self) -> None:
        """RF-022-18, RF-022-19: el orden es el de los tipos (excavación fuera de lugar, sube sin relleno, pared, berma estrecha) y, dentro de cada tipo, el de la primera celda."""
        found = self.messy().run()
        kinds = [item.kind for item in found]
        self.assertEqual(sorted(set(kinds), key=check.KINDS.index), [name for name in check.KINDS if name in kinds])
        self.assertEqual(kinds, sorted(kinds, key=check.KINDS.index))
        self.assertEqual(set(kinds), set(check.KINDS))
        for kind in ("dig_outside", "mdt_rises", "wall"):
            cells = [item.cell for item in found if item.kind == kind]
            self.assertEqual(cells, sorted(cells), kind)

    def test_no_input_changes_and_the_result_is_the_same_bit_by_bit(self) -> None:
        """CE-022-06: ninguna superficie de entrada cambia (hash) y dos llamadas dan lo mismo, también con las declaradas en otro orden."""
        case = self.messy()
        extra = np.full((ROWS, COLS), np.nan)
        extra[30:35, 40:45] = 120.0
        case.declared.append(extra)
        before = digest(*case.arrays())
        first = case.run()
        second = case.run()
        self.assertEqual(digest(*case.arrays()), before)
        case.declared.reverse()
        third = case.run()
        self.assertEqual(first, second)
        self.assertEqual(first, third)
        self.assertEqual(repr(first), repr(second))

    def test_read_only_inputs_are_accepted(self) -> None:
        """Las superficies pueden ser de solo lectura (la composición del MDT las entrega así)."""
        case = self.messy()
        expected = case.run()
        for array in case.arrays():
            array.flags.writeable = False
        self.assertEqual(case.run(), expected)

    def test_closing_the_generator_midway_leaves_nothing_and_the_next_pass_is_whole(self) -> None:
        """RF-022-18, RF-022-19: cancelar a mitad (cada ``next`` es una unidad) no deja nada: ninguna entrada cambia y la pasada siguiente es entera y da lo mismo."""
        case = self.messy()
        expected = case.run()
        before = digest(*case.arrays())
        work = check.check_steps(*case.arguments(), **case.keywords())
        for _ in range(6):
            self.assertIsNone(next(work))
        work.close()
        self.assertEqual(digest(*case.arrays()), before)
        steps = 0
        work = check.check_steps(*case.arguments(), **case.keywords())
        try:
            while True:
                next(work)
                steps += 1
        except StopIteration as done:
            self.assertEqual(done.value, expected)
        self.assertGreater(steps, 6)

    def test_every_function_gives_its_own_findings_and_check_is_their_concatenation(self) -> None:
        """La entrada única da, en orden, lo de las cuatro funciones: excavación fuera de lugar, sube sin relleno, paredes y bermas estrechas."""
        case = self.messy()
        keys = case.keywords()
        place = {"west_m": keys["west_m"], "north_m": keys["north_m"], "cell_m": keys["cell_m"], "min_thickness_m": keys["min_thickness_m"]}
        parts: list[Any] = []
        parts += drain(check.dig_outside_steps(case.excavated, case.start, case.final, case.domain, **place))
        parts += drain(check.mdt_rises_steps(case.mdt, case.start, case.declared, **place))
        parts += drain(check.walls_steps(case.mdt, case.start, face_deg=keys["face_deg"], tolerance_deg=keys["tolerance_deg"], **place))
        parts += drain(check.narrow_berms_steps(case.mdt, case.start, case.declared, height_m=keys["height_m"], anchor_m=keys["anchor_m"], berm_m=keys["berm_m"], **place))
        self.assertEqual(tuple(parts), case.run())


def drain(work: Any) -> tuple[Any, ...]:
    try:
        while True:
            next(work)
    except StopIteration as done:
        return tuple(done.value)


class RejectionTest(unittest.TestCase):
    """Los errores del programa salen al llamar, nombrando lo que falla."""

    def call(self, case: Case, **changes: Any) -> None:
        keys = case.keywords()
        keys.update(changes)
        check.check_steps(*case.arguments(), **keys)

    def test_bad_shapes_are_rejected_by_name(self) -> None:
        case = Case()
        case.final = np.zeros((ROWS, COLS + 1))
        with self.assertRaisesRegex(ValueError, "final"):
            self.call(case)
        case = Case()
        case.mdt = np.zeros((ROWS + 1, COLS))
        with self.assertRaisesRegex(ValueError, "MDT"):
            self.call(case)
        case = Case()
        case.domain = np.ones((ROWS, COLS), dtype=int)
        with self.assertRaisesRegex(ValueError, "dominio"):
            self.call(case)
        case = Case()
        case.declared = [np.zeros((ROWS, 3))]
        with self.assertRaisesRegex(ValueError, "declarada"):
            self.call(case)

    def test_bad_numbers_are_rejected_by_name(self) -> None:
        case = Case()
        for name, value, word in (("min_thickness_m", -0.1, "espesor"), ("min_thickness_m", math.nan, "espesor"), ("tolerance_deg", -1.0, "tolerancia"),
                                  ("tolerance_deg", math.inf, "tolerancia"), ("cell_m", 0.0, "celda"), ("cell_m", math.nan, "celda"),
                                  ("west_m", math.nan, "oeste"), ("north_m", math.inf, "norte"), ("berm_m", -1.0, "berma"), ("height_m", 0.0, "altura"),
                                  ("anchor_m", math.nan, "ancla"), ("face_deg", 90.0, "cara"), ("face_deg", math.nan, "cara")):
            with self.subTest(name=name, value=value):
                with self.assertRaisesRegex(ValueError, word):
                    self.call(case, **{name: value})

    def test_a_map_that_does_not_fit_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "cara"):
            self.call(Case(), face_deg=np.full((3, 3), 72.0))

    def test_the_declared_surfaces_are_a_sequence_not_a_text(self) -> None:
        case = Case()
        case.declared = "relleno"  # type: ignore[assignment]
        with self.assertRaisesRegex(ValueError, "declarada"):
            self.call(case)

    def test_check_does_not_start_working_before_the_first_step(self) -> None:
        case = Case()
        work = check.check_steps(*case.arguments(), **case.keywords())
        self.assertTrue(hasattr(work, "send"))
        work.close()


class FindingTest(unittest.TestCase):
    def test_a_finding_checks_its_kind(self) -> None:
        item = check.CheckFinding("wall", 1, (0, 0), (0, 1, 0, 1), (0.25, -0.25), (0.25, -0.25), (1.0, 2.0), 0.25)
        self.assertEqual(item.kind, "wall")
        with self.assertRaises(ValueError):
            check.CheckFinding("other", 1, (0, 0), (0, 1, 0, 1), (0.25, -0.25), (0.25, -0.25), (1.0, 2.0), 0.25)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            item.kind = "mdt_rises"  # type: ignore[misc]

    def test_the_centroid_of_a_block_is_the_mean_of_its_cell_centres(self) -> None:
        """El centroide (en locales, desde la esquina noroeste: x al este, y al norte, negativo hacia el sur) de 2 × 3 celdas es la media de sus centros."""
        case = Case()
        case.mdt[10:12, 20:23] = GROUND + 2.0
        case.excavated = case.start.copy()
        item = case.kind("mdt_rises")[0]
        self.assertEqual(item.cells, 6)
        self.assertAlmostEqual(item.centroid[0], (21.0 + 0.5) * CELL, delta=1e-12)
        self.assertAlmostEqual(item.centroid[1], -(10.5 + 0.5) * CELL, delta=1e-12)


class CostTest(unittest.TestCase):
    """RNF-022-03 y RNF-022-05: las comprobaciones de un avance sobre 400.000 celdas (se anota en la verificación)."""

    REPEATS = 5
    MEDIAN_LIMIT_S = 0.1
    CALL_LIMIT_S = 0.2

    def big_case(self) -> Case:
        case = stair_case(500, 800, front_m=300.0)
        case.options.update(height_m=9.0, anchor_m=1004.0)
        return case

    def test_400_000_cells(self) -> None:
        """RNF-022-03: el conjunto de comprobaciones sobre 400.000 celdas (500 × 800 con la escalera rígida y un montículo) ≤ 10 s; RNF-022-05: cada paso ≤ 0,2 s (repetido 5 veces: la mediana de
        los pasos más largos ≤ 0,1 s, que con carga ajena un solo pico tumba el techo de 0,05 s)."""
        case = self.big_case()
        case.mdt[100:110, 650:690] += 4.0  # delante de la cresta (la partida a 1.100 m), un montículo sin relleno: da un hallazgo
        longest: list[float] = []
        totals: list[float] = []
        for _ in range(self.REPEATS):
            work = check.check_steps(*case.arguments(), **case.keywords())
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
            self.assertIn("mdt_rises", [item.kind for item in found])
        self.assertLess(max(totals), 10.0, f"{max(totals):.2f} s")
        self.assertLessEqual(statistics.median(longest), self.MEDIAN_LIMIT_S, f"mediana de los pasos más largos, {statistics.median(longest):.4f} s")
        self.assertLessEqual(max(longest), self.CALL_LIMIT_S, f"el paso más largo, {max(longest):.4f} s")


class UncheckedBermTest(unittest.TestCase):
    """RF-022-19, A-5: la comprobación de bermas estrechas no se ejecuta con una berma de menos de tres celdas; ``berm_unchecked`` lo dice con el mismo criterio para que quien llama avise."""

    def test_a_berm_of_less_than_three_cells_is_unchecked_and_three_or_more_is_checked(self) -> None:
        """RF-022-19: con celdas de 2 m, una berma de 5 m (2,5 celdas) no se comprueba y una de 6 m (3 celdas) sí; sin berma (0, ``NaN``) no hay nada que comprobar ni que avisar."""
        self.assertTrue(check.berm_unchecked(5.0, 2.0))
        self.assertTrue(check.berm_unchecked(5.99, 2.0))
        self.assertFalse(check.berm_unchecked(6.0, 2.0))
        self.assertFalse(check.berm_unchecked(12.0, 2.0))
        self.assertTrue(check.berm_unchecked(0.5, 2.0), "menos que una celda: tampoco se comprueba")
        self.assertFalse(check.berm_unchecked(0.0, 2.0), "sin berma no hay nada que comprobar")
        self.assertFalse(check.berm_unchecked(math.nan, 2.0), "sin perfil no hay berma")
        self.assertEqual(check.MIN_BERM_CELLS, 3)

    def test_it_agrees_with_what_the_check_really_does(self) -> None:
        """RF-022-19: la misma berma cortada a una celda (0,5 m) con ``B`` de 1,4 m (2,8 celdas) no da ningún hallazgo y ``berm_unchecked`` es cierto; con 1,5 m (3 celdas) la comprobación se
        ejecuta, da el tramo estrecho y ``berm_unchecked`` es falso: no puede haber una berma que no se comprueba y no se avise, ni un aviso de una que sí se comprueba."""
        for berm, unchecked in ((1.4, True), (1.5, False)):
            with self.subTest(berm=berm):
                case = terrace(1)
                case.options["berm_m"] = berm
                self.assertEqual(check.berm_unchecked(berm, CELL), unchecked)
                self.assertEqual(case.kind("berm_narrow") == [], unchecked)


class InterfaceTest(unittest.TestCase):
    """``reserves`` llama a este módulo sin importar nada más de ``design``: solo arrays y números."""

    def test_public_names(self) -> None:
        self.assertEqual(sorted(check.__all__), sorted(["ACCESS_KINDS", "KINDS", "MIN_BERM_CELLS", "CheckFinding", "berm_unchecked", "check", "check_steps", "dig_outside_steps", "mdt_rises_steps", "narrow_berms_steps", "raised_cells",
                                                        "turn_curves_steps", "unreached_benches_steps", "walls_steps"]))
        self.assertEqual(check.KINDS, ("dig_outside", "mdt_rises", "wall", "berm_narrow"))

    def test_imports_nothing_that_reserves_or_blender_would_need(self) -> None:
        tree = ast.parse((EXTENSION_DIR / "design" / "advance_check.py").read_text(encoding="utf-8"))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported.append(("." * node.level) + (node.module or "") + ":" + ",".join(a.name for a in node.names))
            elif isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
        for text in imported:
            self.assertNotIn("reserves", text)
            self.assertNotIn("bpy", text)
            self.assertNotIn("BenchProfile", text)
        local = sorted({text.split(":")[0] for text in imported if text.startswith(".")})
        self.assertEqual(local, ["..core.project.model", "..gis.grid", "..gis.masks.compile", ".berms", ".grids", ".morphology", ".report"])


if __name__ == "__main__":
    unittest.main()
