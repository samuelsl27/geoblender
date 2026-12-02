# SPDX-License-Identifier: GPL-3.0-or-later
"""La composición del MDT de un avance (spec 022, T16; HU-022-3; RF-022-15; plan 022 A10, §2.1; ADR-0034; CE-022-05, parte sin proyecto).

Con arrays pequeños y **cuentas a mano** (áreas y volúmenes analíticos), sin pasar por la calibración:

- la composición, en este orden y con cada paso anotado (área y volumen): la partida, la excavación, el relleno del hueco, la escombrera y (preparada: T17) la
  restauración; ``máx(M, S)`` donde la superficie declarada tiene dato; ``NaN`` (sin dato) no cambia;
- **ninguna entrada cambia** (hash) y fuera de la ventana y de las huellas el MDT es la partida bit a bit;
- cada paso suma al neto del MDT respecto de la partida; el orden de los pasos es estable (no depende del de las capas);
- determinismo bit a bit (también con bandas de otro tamaño), cerrar a mitad no deja nada y los rechazos nombran la capa.
"""

from __future__ import annotations

import hashlib
import math
import unittest
from typing import Any
from unittest import mock

import numpy as np

from tests.support.package import import_geoblender

surface = import_geoblender("design.advance_surface")

ROWS, COLS = 40, 60
CELL_M2 = 4.0
"""Celdas de 2 × 2 m."""
GROUND = 100.0
STEPS = ("start", "excavation", "fill", "dump", "restoration")


def start_plane() -> np.ndarray:
    return np.full((ROWS, COLS), GROUND)


def window(rows: tuple[int, int], cols: tuple[int, int]) -> dict[str, slice]:
    return {"rows": slice(*rows), "cols": slice(*cols)}


def pit_layer(level: float = 90.0) -> Any:
    """La excavación: una ventana de 20 × 30 celdas (filas 10 a 30, columnas 10 a 40) con un hoyo de 8 × 10 celdas (filas 12 a 20, columnas 15 a 25) a ``level``."""
    values = np.full((20, 30), GROUND)
    values[2:10, 5:15] = level
    return surface.Layer("excavation", "Excavación", values, slice(10, 30), slice(10, 40))


def fill_layer(level: float = 95.0) -> Any:
    """Un relleno de la rejilla entera, ``NaN`` salvo en su huella: filas 14 a 22, columnas 16 a 24 (8 × 8 celdas) a ``level``."""
    values = np.full((ROWS, COLS), np.nan)
    values[14:22, 16:24] = level
    return surface.Layer("fill", "Relleno", values)


def dump_layer(*, outer: float = 103.0, inner: float = 106.0) -> Any:
    """Una escombrera tronco-piramidal fuera de la excavación: un bloque de 10 × 10 celdas (filas 28 a 38, columnas 44 a 54) a ``outer`` con una meseta de 4 × 4 celdas
    (filas 31 a 35, columnas 47 a 51) a ``inner``; ``NaN`` fuera."""
    values = np.full((ROWS, COLS), np.nan)
    values[28:38, 44:54] = outer
    values[31:35, 47:51] = inner
    return surface.Layer("dump", "Escombrera", values)


def bits(values: np.ndarray) -> bytes:
    return np.ascontiguousarray(values, dtype=np.float64).tobytes()


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(bits(array))
    return sha.hexdigest()


def compose(start: np.ndarray, layers: Any, **options: Any) -> Any:
    return surface.compose_mdt(start, layers, cell_m2=CELL_M2, **options)


def note(result: Any, step: str) -> Any:
    return next(item for item in result.notes if item.step == step)


class AnalyticTest(unittest.TestCase):
    """Un caso con excavación, relleno del hueco y escombrera, con su volumen y sus áreas a mano (RF-022-15)."""

    def setUp(self) -> None:
        self.start = start_plane()
        self.result = compose(self.start, (pit_layer(), fill_layer(), dump_layer()))

    def test_every_step_has_its_analytic_area_and_volume(self) -> None:
        """RF-022-15: la partida da el área con dato (40 × 60 celdas de 4 m²) y volumen 0; la excavación, el hoyo de 8 × 10 celdas a 90 m (−10 m × 80 celdas × 4 m²); el relleno
        a 95 m, **solo** donde el hoyo está por debajo (filas 14 a 20 × columnas 16 a 24: 6 × 8 = 48 celdas, +5 m) y no en las 16 celdas de su huella que no están excavadas
        (a 100 m: ``máx``); la escombrera, 84 celdas del anillo a +3 m y 16 de la meseta a +6 m (100 celdas)."""
        self.assertEqual(note(self.result, "start").area_m2, ROWS * COLS * CELL_M2)
        self.assertEqual(note(self.result, "start").volume_m3, 0.0)
        self.assertEqual(note(self.result, "excavation").area_m2, 80 * CELL_M2)
        self.assertAlmostEqual(note(self.result, "excavation").volume_m3, -10.0 * 80 * CELL_M2, delta=1e-9)
        self.assertEqual(note(self.result, "fill").area_m2, 48 * CELL_M2)
        self.assertAlmostEqual(note(self.result, "fill").volume_m3, 5.0 * 48 * CELL_M2, delta=1e-9)
        self.assertEqual(note(self.result, "dump").area_m2, 100 * CELL_M2)
        self.assertAlmostEqual(note(self.result, "dump").volume_m3, (84 * 3.0 + 16 * 6.0) * CELL_M2, delta=1e-9)
        self.assertEqual(note(self.result, "restoration").area_m2, 0.0)
        self.assertEqual(note(self.result, "restoration").volume_m3, 0.0)

    def test_the_cells_are_the_analytic_surface(self) -> None:
        """RF-022-15: la superficie compuesta es, celda a celda, la que sale a mano."""
        expected = start_plane()
        expected[12:20, 15:25] = 90.0
        expected[14:20, 16:24] = 95.0
        expected[28:38, 44:54] = 103.0
        expected[31:35, 47:51] = 106.0
        self.assertTrue(np.array_equal(self.result.mdt, expected))
        self.assertEqual(self.result.mdt.dtype, np.float64)
        self.assertEqual(self.result.mdt.shape, (ROWS, COLS))

    def test_each_step_adds_to_the_net_of_the_mdt(self) -> None:
        """RF-022-15 («con cada paso anotado»): la suma de los volúmenes de los pasos es el neto del MDT respecto de la partida (que se calcula aparte, celda a celda)."""
        total = math.fsum(item.volume_m3 for item in self.result.notes)
        direct = float(np.sum(self.result.mdt - self.start)) * CELL_M2
        self.assertAlmostEqual(self.result.net_m3, direct, delta=1e-9)
        self.assertAlmostEqual(total, direct, delta=1e-9)
        self.assertAlmostEqual(direct, (-10.0 * 80 + 5.0 * 48 + 84 * 3.0 + 16 * 6.0) * CELL_M2, delta=1e-9)

    def test_the_steps_come_in_a_stable_order(self) -> None:
        """RF-022-15: los cinco pasos, siempre, en el orden partida, excavación, relleno, escombrera y restauración; no depende del orden en que se den las capas."""
        self.assertEqual(tuple(item.step for item in self.result.notes), STEPS)
        shuffled = compose(self.start, (dump_layer(), fill_layer(), pit_layer()))
        self.assertEqual(tuple(item.step for item in shuffled.notes), STEPS)
        self.assertEqual(bits(shuffled.mdt), bits(self.result.mdt))
        self.assertEqual(shuffled.notes, self.result.notes)


class RulesTest(unittest.TestCase):
    """Las reglas de cada paso: ``máx`` con dato, ``NaN`` no cambia, sin capas la partida."""

    def test_without_layers_the_mdt_is_the_start(self) -> None:
        """RF-022-15: sin capas, el MDT es la partida bit a bit (otro array), con los cinco pasos y solo la partida con área."""
        start = start_plane()
        start[3, 4] = np.nan
        result = compose(start, ())
        self.assertEqual(bits(result.mdt), bits(start))
        self.assertFalse(np.shares_memory(result.mdt, start))
        self.assertEqual(tuple(item.step for item in result.notes), STEPS)
        self.assertEqual(note(result, "start").area_m2, (ROWS * COLS - 1) * CELL_M2)
        self.assertTrue(all(item.area_m2 == 0.0 and item.volume_m3 == 0.0 for item in result.notes if item.step != "start"))
        self.assertEqual(result.net_m3, 0.0)
        self.assertIsNone(result.box)

    def test_only_the_excavation_is_the_excavation_over_the_start(self) -> None:
        """RF-022-15: sin rellenos declarados, el MDT es la excavación sobre la partida (fuera de su ventana, la partida)."""
        start = start_plane()
        layer = pit_layer()
        result = compose(start, (layer,))
        expected = start.copy()
        expected[10:30, 10:40] = layer.values
        self.assertTrue(np.array_equal(result.mdt, expected))
        self.assertEqual(note(result, "fill").area_m2, 0.0)
        self.assertEqual(note(result, "dump").volume_m3, 0.0)

    def test_a_fill_below_the_excavation_changes_nothing(self) -> None:
        """RF-022-15 (``máx``): un relleno **por debajo** de la excavación no cambia nada: ni el MDT, ni el área, ni el volumen del paso."""
        start = start_plane()
        result = compose(start, (pit_layer(90.0), fill_layer(85.0)))
        alone = compose(start, (pit_layer(90.0),))
        self.assertEqual(bits(result.mdt), bits(alone.mdt))
        self.assertEqual(note(result, "fill").area_m2, 0.0)
        self.assertEqual(note(result, "fill").volume_m3, 0.0)

    def test_nan_in_the_declared_surface_means_no_change(self) -> None:
        """RF-022-15: ``NaN`` en la superficie declarada es sin dato y no cambia nada, ni siquiera dentro de su huella (un agujero en la escombrera)."""
        start = start_plane()
        dump = dump_layer()
        dump.values[32, 48] = np.nan
        result = compose(start, (dump,))
        self.assertEqual(result.mdt[32, 48], GROUND)
        self.assertEqual(result.mdt[31, 47], 106.0)
        self.assertEqual(note(result, "dump").area_m2, 99 * CELL_M2)
        self.assertAlmostEqual(note(result, "dump").volume_m3, (84 * 3.0 + 15 * 6.0) * CELL_M2, delta=1e-9)
        empty = surface.Layer("fill", "Vacío", np.full((ROWS, COLS), np.nan))
        none = compose(start, (empty,))
        self.assertEqual(bits(none.mdt), bits(start))
        self.assertIsNone(none.box)

    def test_nan_in_the_excavation_keeps_the_start(self) -> None:
        """RF-022-15: ``NaN`` en la excavación (sin dato dentro de la ventana) deja la partida."""
        layer = pit_layer()
        layer.values[2:10, 5:10] = np.nan  # la mitad del hoyo, sin dato
        result = compose(start_plane(), (layer,))
        self.assertEqual(note(result, "excavation").area_m2, 40 * CELL_M2)
        self.assertTrue(np.all(result.mdt[12:20, 15:20] == GROUND))
        self.assertTrue(np.all(result.mdt[12:20, 20:25] == 90.0))

    def test_without_data_in_the_start_there_is_none_in_the_mdt(self) -> None:
        """RF-022-15: donde la partida no tiene dato (``NaN``) el MDT tampoco: ni una excavación ni un relleno lo inventan; y no cuenta en la partida."""
        start = start_plane()
        start[14:16, 16:18] = np.nan
        result = compose(start, (pit_layer(), fill_layer()))
        self.assertTrue(np.isnan(result.mdt[14:16, 16:18]).all())
        self.assertEqual(int(np.isnan(result.mdt).sum()), 4)
        self.assertEqual(note(result, "start").area_m2, (ROWS * COLS - 4) * CELL_M2)
        self.assertEqual(note(result, "fill").area_m2, 44 * CELL_M2)  # 48 − 4 sin dato
        direct = float(np.nansum(result.mdt - start)) * CELL_M2
        self.assertAlmostEqual(result.net_m3, direct, delta=1e-9)

    def test_the_order_is_excavation_then_fill_then_dump_then_restoration(self) -> None:
        """RF-022-15: la escombrera se pone **después** del relleno: si es más alta, manda; si es más baja, no cambia. La restauración, la última (``máx``)."""
        start = start_plane()
        high = surface.Layer("dump", "Alta", np.where(np.isnan(fill_layer().values), np.nan, 99.0))
        low = surface.Layer("dump", "Baja", np.where(np.isnan(fill_layer().values), np.nan, 92.0))
        on_top = compose(start, (pit_layer(), fill_layer(95.0), high))
        under = compose(start, (pit_layer(), fill_layer(95.0), low))
        self.assertTrue(np.all(on_top.mdt[14:20, 16:24] == 99.0))
        self.assertEqual(note(on_top, "dump").area_m2, 48 * CELL_M2)
        self.assertAlmostEqual(note(on_top, "dump").volume_m3, 4.0 * 48 * CELL_M2, delta=1e-9)
        self.assertTrue(np.all(under.mdt[14:20, 16:24] == 95.0))
        self.assertEqual(note(under, "dump").area_m2, 0.0)

    def test_two_declared_surfaces_of_one_step_are_one_step(self) -> None:
        """RF-022-15: dos escombreras en un periodo son un solo paso ``dump`` (su área es la unión de las celdas que cambian y su volumen, la suma); la segunda cuenta
        solo lo que sube sobre la primera."""
        start = start_plane()
        one = dump_layer()
        two = surface.Layer("dump", "Segunda", np.where(np.isnan(dump_layer().values), np.nan, 104.0))
        result = compose(start, (one, two))
        self.assertEqual(sum(1 for item in result.notes if item.step == "dump"), 1)
        # la primera: 100 celdas (84 a 103 y 16 a 106); la segunda a 104: sube 1 m las 84 del anillo (103) y nada en la meseta (106)
        self.assertEqual(note(result, "dump").area_m2, 100 * CELL_M2)
        self.assertAlmostEqual(note(result, "dump").volume_m3, (84 * 3.0 + 16 * 6.0 + 84 * 1.0) * CELL_M2, delta=1e-9)
        self.assertTrue(np.all(result.mdt[31:35, 47:51] == 106.0))
        self.assertTrue(np.all(result.mdt[28:31, 44:54] == 104.0))

    def test_the_excavation_replaces_the_start_where_it_has_data(self) -> None:
        """RF-022-15: la excavación es la superficie hasta el avance: **sustituye** a la partida donde tiene dato, también si fuese más alta (una entrada incoherente: la
        comprobación de RF-022-18 la avisa; aquí no se corrige) y se anota con su volumen con signo."""
        values = np.full((20, 30), GROUND)
        values[0:2, 0:2] = 103.0
        result = compose(start_plane(), (surface.Layer("excavation", "Alta", values, slice(10, 30), slice(10, 40)),))
        self.assertEqual(result.mdt[10, 10], 103.0)
        self.assertEqual(note(result, "excavation").area_m2, 4 * CELL_M2)
        self.assertAlmostEqual(note(result, "excavation").volume_m3, 3.0 * 4 * CELL_M2, delta=1e-9)

    def test_the_restoration_is_prepared_as_the_last_step(self) -> None:
        """RF-022-16 (preparada para T17): una capa de restauración se pone la última con ``máx`` y se anota en su paso."""
        start = start_plane()
        values = np.full((8, 10), 97.0)
        restoration = surface.Layer("restoration", "Restaurada", values, slice(12, 20), slice(15, 25))
        result = compose(start, (restoration, pit_layer(90.0), fill_layer(95.0)))
        self.assertTrue(np.all(result.mdt[12:20, 15:25] == 97.0))
        # las 80 celdas del hoyo: 48 a 95 (relleno) suben a 97 (+2) y 32 a 90 (+7)
        self.assertEqual(note(result, "restoration").area_m2, 80 * CELL_M2)
        self.assertAlmostEqual(note(result, "restoration").volume_m3, (48 * 2.0 + 32 * 7.0) * CELL_M2, delta=1e-9)


class OutsideTest(unittest.TestCase):
    """Fuera de la ventana y de las huellas, el MDT es la partida bit a bit; las entradas no cambian."""

    def rough(self) -> np.ndarray:
        rng = np.random.default_rng(22)
        return 100.0 + rng.normal(0.0, 3.0, (ROWS, COLS))

    def test_outside_the_window_and_the_footprints_it_is_the_start_bit_for_bit(self) -> None:
        """RF-022-15, A10: fuera de la ventana de la excavación y de las huellas de las superficies declaradas, el MDT es la partida **bit a bit** (también sus ``NaN``);
        la caja de lo compuesto es la unión de la ventana y de las huellas."""
        start = self.rough()
        start[0, 0] = np.nan
        result = compose(start, (pit_layer(70.0), fill_layer(), dump_layer()))
        inside = np.zeros((ROWS, COLS), dtype=bool)
        inside[10:30, 10:40] = True
        inside[14:22, 16:24] = True
        inside[28:38, 44:54] = True
        self.assertEqual(bits(result.mdt[~inside]), bits(start[~inside]))
        rows, cols = result.box
        self.assertEqual((rows, cols), (slice(10, 38), slice(10, 54)))
        outer = np.ones((ROWS, COLS), dtype=bool)
        outer[rows, cols] = False
        self.assertEqual(bits(result.mdt[outer]), bits(start[outer]))

    def test_no_input_changes(self) -> None:
        """RF-022-15: ninguna superficie de entrada cambia (hash antes y después): ni la partida, ni la excavación, ni las declaradas; y la salida no comparte memoria con
        ellas y es de solo lectura."""
        start = self.rough()
        layers = (pit_layer(70.0), fill_layer(), dump_layer())
        before = digest(start, *(layer.values for layer in layers))
        result = compose(start, layers)
        self.assertEqual(digest(start, *(layer.values for layer in layers)), before)
        for array in [start, *(layer.values for layer in layers)]:
            self.assertFalse(np.shares_memory(result.mdt, array))
        self.assertFalse(result.mdt.flags.writeable)
        with self.assertRaises(ValueError):
            result.mdt[0, 0] = 1.0

    def test_read_only_inputs_are_accepted(self) -> None:
        """RF-022-15: las entradas del cálculo son de solo lectura (``AdvanceJob``): se leen sin pedir escribirlas."""
        start = self.rough()
        start.flags.writeable = False
        layers = (pit_layer(70.0), fill_layer())
        for layer in layers:
            layer.values.flags.writeable = False
        result = compose(start, layers)
        self.assertEqual(result.mdt.shape, start.shape)


class DeterminismTest(unittest.TestCase):
    """Bit a bit, por bandas de cualquier tamaño, por pasos y cancelable."""

    def layers(self) -> tuple[Any, ...]:
        return pit_layer(70.0), fill_layer(), dump_layer()

    def test_the_result_is_bit_for_bit_the_same_whatever_the_band(self) -> None:
        """RF-022-15: la superficie sale con los mismos bits con bandas de una celda, de pocas filas o de la rejilla entera (las cifras, con las mismas áreas y los mismos
        volúmenes a 10⁻⁹: las sumas parciales por banda no dan los mismos bits) y, repetido con las mismas bandas, todo con los mismos bits."""
        start = np.full((ROWS, COLS), GROUND) + np.arange(ROWS * COLS).reshape(ROWS, COLS) * 1e-3
        whole = compose(start, self.layers())
        for cells in (1, 90, 600, 10**9):
            with mock.patch.object(surface, "BAND_CELLS", cells):
                other = compose(start, self.layers())
            self.assertEqual(bits(other.mdt), bits(whole.mdt))
            self.assertEqual([item.area_m2 for item in other.notes], [item.area_m2 for item in whole.notes])
            for mine, theirs in zip(other.notes, whole.notes, strict=True):
                self.assertAlmostEqual(mine.volume_m3, theirs.volume_m3, delta=1e-9)
            self.assertAlmostEqual(other.net_m3, whole.net_m3, delta=1e-9)
        again = compose(start, self.layers())
        self.assertEqual(bits(again.mdt), bits(whole.mdt))
        self.assertEqual(again.notes, whole.notes)

    def test_the_steps_are_many_and_small_and_closing_leaves_nothing(self) -> None:
        """RF-022-15, §5.3.2: la composición es un generador de pasos pequeños (uno por banda) que se puede cerrar a mitad sin dejar nada: las entradas intactas y una
        pasada nueva da el resultado entero."""
        start = start_plane()
        layers = self.layers()
        before = digest(start, *(layer.values for layer in layers))
        with mock.patch.object(surface, "BAND_CELLS", 1):
            steps = surface.compose_mdt_steps(start, layers, cell_m2=CELL_M2)
            count = 0
            for _ in range(5):
                next(steps)
                count += 1
            steps.close()
            full = surface.compose_mdt_steps(start, layers, cell_m2=CELL_M2)
            units = 0
            try:
                while True:
                    next(full)
                    units += 1
            except StopIteration as stop:
                finished = stop.value
        self.assertEqual(count, 5)
        self.assertGreater(units, 10)
        self.assertEqual(digest(start, *(layer.values for layer in layers)), before)
        self.assertEqual(bits(finished.mdt), bits(compose(start, layers).mdt))


class RejectionTest(unittest.TestCase):
    """Lo que no es de la rejilla o no vale, se rechaza nombrando la capa."""

    def test_a_surface_of_another_grid_is_rejected_by_name(self) -> None:
        """RF-022-15: una superficie declarada que no es de la rejilla de la partida se rechaza nombrándola (con su forma y la de la rejilla)."""
        other = surface.Layer("fill", "Relleno del oeste", np.full((ROWS, COLS + 1), 95.0))
        with self.assertRaises(ValueError) as caught:
            compose(start_plane(), (other,))
        self.assertIn("Relleno del oeste", str(caught.exception))
        self.assertIn(str((ROWS, COLS + 1)), str(caught.exception))

    def test_a_window_outside_the_grid_or_of_another_shape_is_rejected(self) -> None:
        values = np.full((20, 30), GROUND)
        for rows, cols in ((slice(30, 50), slice(10, 40)), (slice(10, 30), slice(40, 70)), (slice(10, 29), slice(10, 40)), (slice(-1, 19), slice(10, 40))):
            with self.subTest(rows=rows, cols=cols), self.assertRaises(ValueError) as caught:
                compose(start_plane(), (surface.Layer("excavation", "Fuera", values, rows, cols),))
            self.assertIn("Fuera", str(caught.exception))

    def test_a_wrong_step_or_cell_or_start_is_a_program_error(self) -> None:
        with self.assertRaises(ValueError):
            surface.Layer("restore", "x", np.zeros((2, 2)))
        for bad in (0.0, -1.0, math.nan, math.inf):
            with self.subTest(cell=bad), self.assertRaises(ValueError):
                surface.compose_mdt(start_plane(), (), cell_m2=bad)
        with self.assertRaises(ValueError):
            compose(np.zeros(5), ())
        with self.assertRaises(TypeError):
            compose(start_plane(), ("nope",))

    def test_the_names_of_the_steps_are_the_ones_of_the_plan(self) -> None:
        """RF-022-15: los pasos que anota son los de ``reserves.plan_model.MDT_STEPS`` (un solo vocabulario)."""
        model = import_geoblender("reserves.plan_model")
        self.assertEqual(model.MDT_STEPS, STEPS)
        self.assertEqual(surface.MDT_STEPS, STEPS)


if __name__ == "__main__":
    unittest.main()
