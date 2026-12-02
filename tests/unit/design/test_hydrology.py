# SPDX-License-Identifier: GPL-3.0-or-later
"""El *priority-flood* y las depresiones creadas por un destino del estéril (spec 031, T10; HU-031-4; RF-031-08; CE-031-05; RNF-031-04, RNF-031-05; plan 031 §5.4 A6, P-8, P-9, H-15 y §9, S-6).

Sin proyecto y con rejillas de ≤ 150 × 150 celdas. Los oráculos son de **otra manera** que el código: el nivel de llenado por **relajación hasta el punto fijo** (``max(z, mín(vecinos))``, sin
montículo; la definición de Barnes et al. de otra forma), la vaguada de ``dump_data`` (CE-031-05: el estanque aguas arriba de la presa con su volumen y su cota de desborde a mano) y casos
pequeños cuyas cifras salen de contar celdas (un anillo sobre terreno llano: 36 celdas a 1 m de profundidad).

Cubre: RF-031-08 (el nivel de llenado con 4 vecinos y desagües solo en el borde del dato y en los sumideros declarados, sin desagüe ficticio ni rasante mínima; las depresiones **creadas** con su
área, volumen, cota de desborde y lugar; la del apoyo no cuenta; la charca aguas arriba, fuera de la huella); CE-031-05 (la vaguada con su volumen y su cota de desborde); RNF-031-05 (los pasos
y cancelar a mitad); y D-5 (nunca toca la superficie ni añade un desagüe).
"""

from __future__ import annotations

import hashlib
import math
import unittest
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender
from tests.unit.design.test_dump_domain import ABS

hydro = import_geoblender("design.hydrology")
model = import_geoblender("design.dump_model")
grid_mod = import_geoblender("gis.grid")

E_M = 0.25
"""La profundidad mínima de una depresión en estas pruebas (exacta en binario: ``0,25``; en el producto es ``res.verify.min_thickness_m``, 0,02 m)."""


def grid_of(rows: int, cols: int, cell_m: float = 2.0) -> Any:
    """Una rejilla de ``rows × cols`` celdas de ``cell_m`` con el origen absoluto de ``dump_data`` (un norte de 4,4 Mm)."""
    return grid_mod.Grid(float(ABS[0]), float(ABS[1]) + rows * cell_m, cell_m, cell_m, cols, rows)


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(np.ascontiguousarray(array).tobytes())
    return sha.hexdigest()


def relaxed_level(surface: np.ndarray, sinks: np.ndarray | None = None) -> np.ndarray:
    """El oráculo: el nivel de llenado como **punto fijo** de ``nivel = máx(z, mín(nivel de los 4 vecinos))`` en las celdas que no son desagüe (las que lindan con ``NaN`` o con el borde de la
    rejilla, y los sumideros), que valen su propia cota; sin montículo ni colas. Lo que no tiene dato, ``NaN``."""
    data = ~np.isnan(surface)
    rows, cols = surface.shape
    framed = np.zeros((rows + 2, cols + 2), dtype=bool)
    framed[1:-1, 1:-1] = data
    edge = data & ~(framed[:-2, 1:-1] & framed[2:, 1:-1] & framed[1:-1, :-2] & framed[1:-1, 2:])
    if sinks is not None:
        edge |= data & sinks
    z = np.where(data, surface, np.inf)
    level = np.where(edge, z, np.inf)
    while True:
        padded = np.full((rows + 2, cols + 2), np.inf)
        padded[1:-1, 1:-1] = level
        nearest = np.minimum(np.minimum(padded[:-2, 1:-1], padded[2:, 1:-1]), np.minimum(padded[1:-1, :-2], padded[1:-1, 2:]))
        new = np.where(edge, z, np.minimum(level, np.maximum(z, nearest)))
        if np.array_equal(new, level):
            break
        level = new
    return np.where(data, level, np.nan)


def flat(rows: int = 20, cols: int = 20, level_m: float = 100.0) -> np.ndarray:
    return np.full((rows, cols), level_m, dtype=np.float64)


def ringed(rim_m: float = 101.0, *, floor_m: float = 100.0) -> np.ndarray:
    """Terreno llano a 100 m con un anillo de dos celdas de grosor a ``rim_m`` (filas y columnas 5 a 14) y el interior (6 × 6 celdas, filas y columnas 7 a 12) a ``floor_m``: una charca de 36 celdas."""
    s = flat()
    s[5:15, 5:15] = rim_m
    s[7:13, 7:13] = floor_m
    return s


def created_of(before: np.ndarray, after: np.ndarray, *, e: float = E_M, **options: Any) -> Any:
    return hydro.compute_depression_check(before, after, grid_of(*before.shape), e, **options)


class PriorityFloodTest(unittest.TestCase):
    """RF-031-08 (P-8): el nivel de llenado de Barnes con 4 vecinos, igual al punto fijo de la relajación; desagües solo en el borde del dato y en los sumideros."""

    def test_it_equals_the_fixed_point_of_the_relaxation_on_random_terrain(self) -> None:
        """Con relieve aleatorio y agujeros sin dato (varias semillas), el nivel es **exactamente** el de la relajación (bit a bit: los dos son máximos y mínimos de cotas, sin redondeo)."""
        for seed in range(8):
            rng = np.random.default_rng(seed)
            z = np.cumsum(np.cumsum(rng.normal(0.0, 0.4, (40, 50)), axis=0), axis=1) * 0.05 + rng.normal(0.0, 0.3, (40, 50))
            holes = rng.random(z.shape) < (0.0 if seed % 2 else 0.04)
            z[holes] = np.nan
            sinks = rng.random(z.shape) < 0.01
            for declared in (None, sinks):
                got = hydro.priority_flood(z, declared)
                np.testing.assert_array_equal(got, relaxed_level(z, declared), err_msg=f"semilla {seed}")

    def test_the_level_never_goes_below_the_surface_and_the_input_is_not_touched(self) -> None:
        """D-5: el nivel es ≥ la cota y la superficie **no cambia** (hash); lo que no tiene dato sigue sin dato; el resultado es un array nuevo."""
        rng = np.random.default_rng(3)
        z = rng.normal(100.0, 2.0, (30, 30))
        z[4:6, 7:9] = np.nan
        sinks = np.zeros(z.shape, dtype=bool)
        sinks[10, 10] = True
        before = digest(z, sinks)
        level = hydro.priority_flood(z, sinks)
        self.assertEqual(digest(z, sinks), before)
        self.assertTrue(np.array_equal(np.isnan(level), np.isnan(z)))
        self.assertTrue(np.all(level[~np.isnan(z)] >= z[~np.isnan(z)]))
        self.assertFalse(np.shares_memory(level, z))
        self.assertEqual(level.dtype, np.float64)

    def test_a_surface_without_basins_is_its_own_level(self) -> None:
        """Una rampa que baja al borde no tiene depresión: nivel = cota, en todas las celdas (sin desagüe que sobre ni que falte)."""
        z = 100.0 + 0.5 * np.arange(25, dtype=np.float64)[None, :] + 0.01 * np.arange(20, dtype=np.float64)[:, None]
        np.testing.assert_array_equal(hydro.priority_flood(z), z)

    def test_the_edge_of_the_grid_is_the_edge_of_the_data(self) -> None:
        """Un hoyo de 5 m en la fila 0 (borde de la rejilla) **desagua** (desagüe a su propia cota: sin depresión); el mismo hoyo en la fila 1 no: se llena hasta los 100 m de su entorno."""
        z = flat()
        z[0, 5] = 95.0
        self.assertEqual(hydro.priority_flood(z)[0, 5], 95.0)
        z = flat()
        z[1, 5] = 95.0
        self.assertEqual(hydro.priority_flood(z)[1, 5], 100.0)

    def test_a_gap_in_the_data_is_an_outlet(self) -> None:
        """El borde del dato: una charca cerrada por un anillo de dos celdas **desagua** por un agujero sin dato que lo atraviesa (las celdas que lindan con ``NaN``
        son desagües a su cota) y deja de serlo; sin el agujero se llena a la cota del anillo."""
        closed = ringed()
        np.testing.assert_array_equal(hydro.priority_flood(closed)[7:13, 7:13], np.full((6, 6), 101.0))
        gapped = ringed()
        gapped[5:7, 9] = np.nan
        level = hydro.priority_flood(gapped)
        np.testing.assert_array_equal(level[7:13, 7:13], np.full((6, 6), 100.0))
        self.assertEqual(float(level[7, 9]), 100.0)

    def test_a_declared_sink_is_an_outlet(self) -> None:
        """Un sumidero declarado (la balsa, un canal) dentro de la charca la vacía a su cota; fuera del anillo no la toca."""
        closed = ringed()
        sinks = np.zeros(closed.shape, dtype=bool)
        sinks[9, 9] = True
        np.testing.assert_array_equal(hydro.priority_flood(closed, sinks)[7:13, 7:13], np.full((6, 6), 100.0))
        sinks = np.zeros(closed.shape, dtype=bool)
        sinks[1, 1] = True
        np.testing.assert_array_equal(hydro.priority_flood(closed, sinks)[7:13, 7:13], np.full((6, 6), 101.0))

    def test_a_sink_without_data_is_ignored(self) -> None:
        """Un sumidero sobre una celda sin dato no es desagüe de nada (no hay celda)."""
        z = ringed()
        z[9, 9] = np.nan
        sinks = np.zeros(z.shape, dtype=bool)
        sinks[9, 9] = True
        level = hydro.priority_flood(z, sinks)
        self.assertTrue(math.isnan(level[9, 9]))
        # El agujero del propio interior sí es borde del dato: sus vecinas desaguan.
        np.testing.assert_array_equal(level[8, 8:11], np.full(3, 100.0))

    def test_there_is_no_minimum_grade(self) -> None:
        """H-15: sin rasante mínima (la de R-37): una charca cuyo rebose está 1 mm sobre su fondo tiene nivel = el rebose, no un nivel inclinado."""
        z = ringed(rim_m=100.001)
        level = hydro.priority_flood(z)
        np.testing.assert_array_equal(level[7:13, 7:13], np.full((6, 6), 100.001))

    def test_a_window_cut_would_drain_what_the_whole_grid_keeps(self) -> None:
        """La comprobación es sobre **toda la rejilla** y no sobre la ventana (T-1): con el borde de un recorte como desagüe, el estanque de la vaguada se vaciaría por el corte;
        con la rejilla entera, se queda con su nivel (la cresta de la presa, 1.008 m)."""
        case = dd.valley()
        pond = case.pond_cells
        whole = hydro.priority_flood(case.s)
        self.assertTrue(np.all(whole[pond] == dd.VALLEY_CREST_M))
        cut = hydro.priority_flood(case.s[: case.dam_rows.start, :])
        self.assertTrue(np.all(cut[pond[: case.dam_rows.start, :]] < dd.VALLEY_CREST_M))

    def test_only_four_neighbours(self) -> None:
        """Los mismos vecinos en diseño y en verificación: con 4 vecinos y ningún otro número. Un hoyo que solo comunica con la salida en diagonal **no** desagua."""
        z = flat()
        for bad in (8, 0, True, "4"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                hydro.priority_flood(z, neighbors=bad)
        np.testing.assert_array_equal(hydro.priority_flood(z, neighbors=4), z)
        z = flat()
        z[8:13, 8:13] = 101.0
        for k in (10, 11, 12):
            z[k, k] = 100.0
        level = hydro.priority_flood(z)
        self.assertEqual((float(level[10, 10]), float(level[11, 11]), float(level[12, 12])), (101.0, 101.0, 100.0))

    def test_it_rejects_what_it_cannot_read(self) -> None:
        """Errores del programa: no es 2D, los sumideros de otra forma, infinitos, vacío."""
        with self.assertRaises(ValueError):
            hydro.priority_flood(np.zeros(5))
        with self.assertRaises(ValueError):
            hydro.priority_flood(flat(), np.zeros((3, 3), dtype=bool))
        z = flat()
        z[3, 3] = np.inf
        with self.assertRaises(ValueError):
            hydro.priority_flood(z)
        with self.assertRaises(ValueError):
            hydro.priority_flood(np.zeros((0, 5)))
        with self.assertRaises(ValueError):
            hydro.priority_flood_steps(flat(), budget_s=0.0)

    def test_an_all_nodata_surface_has_no_level(self) -> None:
        z = np.full((6, 6), np.nan)
        self.assertTrue(np.isnan(hydro.priority_flood(z)).all())


class StepsTest(unittest.TestCase):
    """RNF-031-05 (S-6): por pasos y cancelable; el mismo resultado de una vez, bit a bit y en cada ejecución."""

    @staticmethod
    def terrain() -> np.ndarray:
        rng = np.random.default_rng(11)
        y, x = np.mgrid[0:150, 0:150].astype(np.float64)
        return 100.0 + 3.0 * np.sin(x / 7.0) * np.cos(y / 9.0) + rng.normal(0.0, 0.15, (150, 150))

    def test_many_steps_with_a_tiny_budget_and_the_same_result(self) -> None:
        z = self.terrain()
        steps = list(hydro.priority_flood_steps(z, budget_s=1e-9))
        self.assertGreater(len(steps), 10)
        self.assertTrue(all(step.result is None for step in steps[:-1]))
        self.assertIsInstance(steps[-1].result, np.ndarray)
        self.assertEqual({step.phase for step in steps}, {hydro.FLOOD_PHASE})
        done = [step.done for step in steps]
        self.assertEqual(done, sorted(done))
        np.testing.assert_array_equal(steps[-1].result, hydro.priority_flood(z))
        np.testing.assert_array_equal(steps[-1].result, relaxed_level(z))

    def test_the_same_inputs_give_the_same_bits(self) -> None:
        z = self.terrain()
        first = hydro.priority_flood(z)
        second = hydro.priority_flood(z.copy())
        self.assertEqual(first.tobytes(), second.tobytes())

    def test_closing_midway_does_not_raise_and_leaves_the_inputs(self) -> None:
        """Cerrar el generador a mitad no lanza ni deja nada: las entradas siguen con su hash y una llamada nueva da lo de siempre."""
        z = self.terrain()
        before = digest(z)
        steps = hydro.priority_flood_steps(z, budget_s=1e-9)
        for _ in range(4):
            next(steps)
        steps.close()
        self.assertEqual(digest(z), before)
        np.testing.assert_array_equal(hydro.priority_flood(z), relaxed_level(z))

    def test_errors_of_the_program_are_raised_when_called(self) -> None:
        """Las entradas que no valen se rechazan **al llamar**, no al avanzar."""
        with self.assertRaises(ValueError):
            hydro.priority_flood_steps(np.zeros(3))


class DepressionsTest(unittest.TestCase):
    """RF-031-08 (A6): las componentes 4-conexas de ``PF(S) − S > e`` con su área, volumen, cota de desborde y lugar."""

    def test_a_ringed_pond_against_the_hand_count(self) -> None:
        """36 celdas de 2 m a 1 m de profundidad: 144 m², 144 m³, desborde a 101 m; el lugar, la primera celda más baja (fila 7, columna 7) y el centroide, el del bloque de 6 × 6."""
        z = ringed()
        grid = grid_of(20, 20)
        level = hydro.priority_flood(z)
        found = hydro.depressions(z, level, grid, E_M)
        self.assertEqual(len(found), 1)
        pond = found[0]
        self.assertIsInstance(pond, model.Depression)
        self.assertAlmostEqual(pond.area_m2, 144.0, places=9)
        self.assertAlmostEqual(pond.volume_m3, 144.0, places=9)
        self.assertAlmostEqual(pond.depth_m, 1.0, places=12)
        self.assertEqual(pond.spill_level_m, 101.0)
        self.assertEqual(pond.place, (float(ABS[0]) + 7.5 * 2.0, float(ABS[1]) + 20 * 2.0 - 7.5 * 2.0))
        self.assertEqual(pond.centroid, (float(ABS[0]) + 10.0 * 2.0, float(ABS[1]) + 20 * 2.0 - 10.0 * 2.0))

    def test_the_place_is_the_lowest_cell_and_ties_go_to_the_first_by_rows(self) -> None:
        z = ringed()
        z[10, 11] = 99.5
        grid = grid_of(20, 20)
        pond = hydro.depressions(z, hydro.priority_flood(z), grid, E_M)[0]
        self.assertEqual(pond.place, (float(ABS[0]) + 11.5 * 2.0, float(ABS[1]) + 40.0 - 10.5 * 2.0))
        self.assertAlmostEqual(pond.depth_m, 1.5, places=12)
        self.assertAlmostEqual(pond.volume_m3, (35.0 * 1.0 + 1.5) * 4.0, places=9)

    def test_a_depth_not_above_the_minimum_is_not_a_depression(self) -> None:
        """«Más de» la profundidad mínima: 0,25 m exactos no cuentan; 0,5 m, sí."""
        self.assertEqual(hydro.depressions(ringed(100.25), hydro.priority_flood(ringed(100.25)), grid_of(20, 20), E_M), ())
        self.assertEqual(len(hydro.depressions(ringed(100.5), hydro.priority_flood(ringed(100.5)), grid_of(20, 20), E_M)), 1)

    def test_two_ponds_are_two_depressions_in_the_order_of_their_first_cell(self) -> None:
        z = flat(20, 40)
        for column in (3, 25):
            z[5:15, column:column + 10] = 101.0
            z[7:13, column + 2:column + 8] = 100.0
        found = hydro.depressions(z, hydro.priority_flood(z), grid_of(20, 40), E_M)
        self.assertEqual(len(found), 2)
        self.assertLess(found[0].centroid[0], found[1].centroid[0])
        self.assertEqual([item.volume_m3 for item in found], [144.0, 144.0])

    def test_four_connectivity_splits_what_touches_by_a_corner(self) -> None:
        """Dos hoyos que solo se tocan por una esquina, en una meseta que desagua alrededor, son dos componentes (4-conexas), no una."""
        z = flat()
        z[2:18, 2:18] = 101.0
        z[8, 8] = 99.0
        z[9, 9] = 99.0
        found = hydro.depressions(z, hydro.priority_flood(z), grid_of(20, 20), E_M)
        self.assertEqual(len(found), 2)
        self.assertEqual([item.spill_level_m for item in found], [101.0, 101.0])
        self.assertEqual([round(item.volume_m3, 9) for item in found], [4.0 * 2.0, 4.0 * 2.0])

    def test_the_inputs_must_agree(self) -> None:
        z = ringed()
        level = hydro.priority_flood(z)
        for call in (lambda: hydro.depressions(z, level[:5], grid_of(20, 20), E_M), lambda: hydro.depressions(z, level, grid_of(10, 10), E_M),
                     lambda: hydro.depressions(z, level, grid_of(20, 20), -1.0), lambda: hydro.depressions(z, level, grid_of(20, 20), float("nan")),
                     lambda: hydro.depressions(z, level, grid_of(20, 20), E_M, touching=np.zeros((3, 3), dtype=bool))):
            with self.assertRaises(ValueError):
                call()


class CreatedTest(unittest.TestCase):
    """RF-031-08 (A6, D-5): la depresión **creada** por el destino es la del apoyo+destino que no toca ninguna del apoyo."""

    def test_a_ring_on_flat_ground_creates_one(self) -> None:
        z = flat()
        check = created_of(z, ringed())
        self.assertEqual(len(check.created), 1)
        self.assertAlmostEqual(check.created[0].volume_m3, 144.0, places=9)
        self.assertEqual(check.created[0].spill_level_m, 101.0)

    def test_the_support_own_depression_does_not_count(self) -> None:
        """El apoyo con su propia depresión (un hoyo de 2 × 2 celdas a 99 m en el centro) y **el mismo apoyo** como superficie: nada creado, aunque haya una depresión."""
        z = flat()
        z[9:11, 9:11] = 99.0
        check = created_of(z, z.copy())
        self.assertEqual(check.created, ())
        support_basins = hydro.depressions(z, check.before_level, grid_of(20, 20), E_M)
        self.assertEqual(len(support_basins), 1)
        self.assertAlmostEqual(support_basins[0].volume_m3, 4.0 * 4.0 * 1.0, places=9)

    def test_a_pond_that_swallows_one_of_the_support_is_not_created(self) -> None:
        """El anillo se cierra sobre el hoyo del apoyo: la charca resultante **toca** una depresión del apoyo (agravada) y no es creada (de R-37 son las clases tocada y agravada)."""
        z = flat()
        z[9:11, 9:11] = 99.0
        s = ringed()
        s[9:11, 9:11] = 99.0
        self.assertEqual(created_of(z, s).created, ())
        self.assertEqual(len(hydro.depressions(s, hydro.priority_flood(s), grid_of(20, 20), E_M)), 1)

    def test_filling_the_support_pit_leaves_nothing_created(self) -> None:
        z = flat()
        z[9:11, 9:11] = 99.0
        check = created_of(z, flat())
        self.assertEqual(check.created, ())
        self.assertEqual(hydro.depressions(flat(), check.after_level, grid_of(20, 20), E_M), ())

    def test_a_pit_of_the_support_next_to_a_created_pond_does_not_hide_it(self) -> None:
        """Un hoyo del apoyo **lejos** del anillo no cuenta, y la charca del anillo sí."""
        z = flat()
        z[16:18, 16:18] = 99.0
        s = ringed()
        s[16:18, 16:18] = 99.0
        check = created_of(z, s)
        self.assertEqual(len(check.created), 1)
        self.assertAlmostEqual(check.created[0].volume_m3, 144.0, places=9)

    def test_the_pond_upstream_of_the_dam_outside_the_footprint_is_created(self) -> None:
        """CE-031-05: la vaguada. Un destino (la presa de 10 m a 1.008 m) cierra el valle y crea **aguas arriba, fuera de su huella**, un estanque de ≈ 1.900 m³ (1.944 m³ en el
        continuo, −2,3 %) con cota de desborde 1.008 m; la fosa propia del apoyo (450 m³, desborde 1.020 m) **no** cuenta aunque la superficie también la tenga."""
        case = dd.valley()
        grid = grid_of(dd.VALLEY_ROWS, dd.VALLEY_COLS, dd.VALLEY_CELL_M)
        check = hydro.compute_depression_check(case.z, case.s, grid, 0.02)
        self.assertEqual(len(check.created), 1)
        pond = check.created[0]
        self.assertFalse(bool((case.pond_cells & (case.s > case.z)).any()), "la charca no está en la huella de la presa")
        self.assertEqual(pond.spill_level_m, dd.VALLEY_CREST_M)
        self.assertAlmostEqual(pond.volume_m3, case.pond_cell_m3, delta=0.002 * case.pond_cell_m3)
        self.assertLess(abs(pond.volume_m3 - case.pond_continuum_m3) / case.pond_continuum_m3, 0.03)
        cells = int(np.count_nonzero(case.pond_cells))
        self.assertAlmostEqual(pond.area_m2, cells * dd.VALLEY_CELL_M**2, delta=3 * dd.VALLEY_CELL_M**2)
        self.assertGreater(pond.place[1], float(ABS[1]) + dd.VALLEY_DAM_Y_M[1])  # aguas arriba: al norte de la presa
        # El apoyo solo: su fosa propia, 450 m³ y desborde 1.020 m.
        own = hydro.depressions(case.z, check.before_level, grid, 0.02)
        self.assertEqual(len(own), 1)
        self.assertAlmostEqual(own[0].volume_m3, case.pit_volume_m3, places=6)
        self.assertEqual(own[0].spill_level_m, case.pit_spill_m)

    def test_created_depressions_of_two_levels_equal_the_check(self) -> None:
        case = dd.valley()
        grid = grid_of(dd.VALLEY_ROWS, dd.VALLEY_COLS, dd.VALLEY_CELL_M)
        before_level, after_level = hydro.priority_flood(case.z), hydro.priority_flood(case.s)
        direct = hydro.created_depressions(case.z, before_level, case.s, after_level, grid, 0.02)
        self.assertEqual(direct, hydro.compute_depression_check(case.z, case.s, grid, 0.02).created)
        last = None
        for last in hydro.created_depressions_steps(case.z, before_level, case.s, after_level, grid, 0.02, budget_s=1e-9):
            pass
        self.assertEqual(last.result, direct)

    def test_the_valley_without_a_dam_creates_nothing(self) -> None:
        """Sin presa (superficie = apoyo), el valle desagua por el sur: ninguna depresión creada, sin desagüe ficticio."""
        case = dd.valley()
        check = hydro.compute_depression_check(case.z, case.z.copy(), grid_of(dd.VALLEY_ROWS, dd.VALLEY_COLS, dd.VALLEY_CELL_M), 0.02)
        self.assertEqual(check.created, ())

    def test_the_edge_of_the_data_is_not_the_edge_of_the_domain(self) -> None:
        """Con filas sin dato al sur (el borde del dato, no el de la rejilla), el valle sigue desaguando por ellas y el estanque de la presa es el mismo (volumen y cota de desborde)."""
        case = dd.valley(nodata_rows=6)
        plain = dd.valley()
        grid = grid_of(dd.VALLEY_ROWS, dd.VALLEY_COLS, dd.VALLEY_CELL_M)
        got = hydro.compute_depression_check(case.z, case.s, grid, 0.02).created
        want = hydro.compute_depression_check(plain.z, plain.s, grid, 0.02).created
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].spill_level_m, want[0].spill_level_m)
        self.assertAlmostEqual(got[0].volume_m3, want[0].volume_m3, places=6)
        self.assertEqual(hydro.compute_depression_check(case.z, case.z.copy(), grid, 0.02).created, ())

    def test_a_declared_sink_empties_the_created_pond(self) -> None:
        z = flat()
        sinks = np.zeros(z.shape, dtype=bool)
        sinks[9, 9] = True
        self.assertEqual(created_of(z, ringed(), outlets=sinks).created, ())
        self.assertEqual(len(created_of(z, ringed()).created), 1)

    def test_the_before_level_can_be_reused(self) -> None:
        """El nivel del apoyo se pasa ya hecho (una pasada menos por destino de la cadena): el mismo resultado, el mismo array y **se usa** (con otro nivel, otro resultado)."""
        z = flat()
        z[9:11, 9:11] = 99.0
        first = created_of(z, ringed())
        again = created_of(z, ringed(), before_level=first.before_level)
        self.assertEqual(again.created, first.created)
        self.assertIs(again.before_level, first.before_level)
        # Un nivel de apoyo de 1.000 m «toca» toda la charca: nada se da por creado.
        self.assertEqual(created_of(z, ringed(), before_level=np.full(z.shape, 1000.0)).created, ())

    def test_inputs_are_not_modified_and_the_same_bits_come_out(self) -> None:
        case = dd.valley()
        grid = grid_of(dd.VALLEY_ROWS, dd.VALLEY_COLS, dd.VALLEY_CELL_M)
        before = digest(case.z, case.s)
        first = hydro.compute_depression_check(case.z, case.s, grid, 0.02)
        second = hydro.compute_depression_check(case.z, case.s, grid, 0.02)
        self.assertEqual(digest(case.z, case.s), before)
        self.assertEqual(first.created, second.created)
        self.assertEqual(first.after_level.tobytes(), second.after_level.tobytes())

    def test_the_check_goes_by_steps_and_can_be_closed(self) -> None:
        case = dd.valley()
        grid = grid_of(dd.VALLEY_ROWS, dd.VALLEY_COLS, dd.VALLEY_CELL_M)
        steps = list(hydro.depression_check_steps(case.z, case.s, grid, 0.02, budget_s=1e-9))
        self.assertGreater(len(steps), 6)
        self.assertLessEqual({step.phase for step in steps}, {hydro.FLOOD_PHASE, hydro.LABEL_PHASE, hydro.CHECK_PHASE})
        self.assertIsInstance(steps[-1].result, hydro.DepressionCheck)
        self.assertEqual(steps[-1].result.created, hydro.compute_depression_check(case.z, case.s, grid, 0.02).created)
        running = hydro.depression_check_steps(case.z, case.s, grid, 0.02, budget_s=1e-9)
        for _ in range(5):
            next(running)
        running.close()

    def test_the_surfaces_must_share_a_grid(self) -> None:
        with self.assertRaises(ValueError):
            hydro.depression_check_steps(flat(), flat(10, 10), grid_of(20, 20), E_M)
        with self.assertRaises(ValueError):
            hydro.depression_check_steps(flat(), flat(), grid_of(10, 10), E_M)
        with self.assertRaises(ValueError):
            hydro.depression_check_steps(flat(), flat(), grid_of(20, 20), E_M, before_level=np.zeros((3, 3)))


class MeasuringScriptTest(unittest.TestCase):
    """HT-6 (RNF-031-04): el guion de medida recreado (``tests.support.dump_perf``) mide la pasada real; aquí, en pequeño y sin cifras de tiempo (las mide la *Verificación* y la T33)."""

    def test_the_terrain_is_deterministic_and_drains_through_the_edge(self) -> None:
        from tests.support import dump_perf

        first = dump_perf.wavy_terrain(120, 140)
        np.testing.assert_array_equal(first, dump_perf.wavy_terrain(120, 140))
        self.assertTrue(np.isfinite(first).all())
        level = hydro.priority_flood(first)
        share = float(np.count_nonzero(level - first > dump_perf.MIN_DEPTH_M)) / first.size
        self.assertGreater(share, 0.05)
        self.assertLess(share, 0.5)

    def test_it_measures_the_real_pass_by_steps(self) -> None:
        from tests.support import dump_perf

        got = dump_perf.measure_flood(60, 70)
        self.assertEqual(got.cells, 4200)
        self.assertGreaterEqual(got.steps, 1)
        self.assertGreater(got.seconds, 0.0)
        self.assertGreater(got.depressed, 0)


if __name__ == "__main__":
    unittest.main()
