# SPDX-License-Identifier: GPL-3.0-or-later
"""La restauración progresiva con retraso y transición (spec 022, T17; HU-022-3; RF-022-16; plan 022 A10 y H-11; ADR-0034; CE-022-05, parte sin proyecto).

``restore(E, start, restored, u_crest, lag_m, angle_deg, e_m)`` da, con arrays pequeños y **cuentas a mano**, la capa de la restauración de un avance (``NaN`` = no se restaura):
en cada celda **excavada** (``E < partida − e``) con superficie restaurada por encima de la excavación (``R > E``) y a **más** del retraso de la cresta (``u_cresta > lag``),
``mín(R, E + (u_cresta − lag)·tan(ángulo))``: una rampa de relleno que sube desde la excavación al ángulo de transición hasta llegar a ``R``.

- la rampa, con su pendiente ``tan(ángulo)`` y su longitud ``(R − E)/tan(ángulo)`` a mano, y las celdas que llegan a ``R`` (``restored_cells``);
- una celda con ``R ≤ E`` no se corta (``NaN``: el MDT se queda en ``E``); una no excavada, una a ``u ≤ retraso`` y un dato que falta, tampoco;
- lo restaurado se **mantiene** al avanzar (``previous``: nunca baja);
- rechazos con su nombre (retraso < 0, ángulo fuera de (0, 90) °, espesor < 0, formas distintas) y ninguna entrada cambia (hash); determinismo bit a bit.
"""

from __future__ import annotations

import ast
import hashlib
import math
import unittest

import numpy as np

from tests.support.package import import_geoblender
from tests.support.repo import EXTENSION_DIR

surface = import_geoblender("design.advance_surface")

CELLS = 100
START = 100.0
DUG = 70.0
TOP = 100.0
LAG = 50.0


def bits(values: np.ndarray) -> bytes:
    return np.ascontiguousarray(values, dtype=np.float64).tobytes()


def digest(*arrays: np.ndarray) -> str:
    sha = hashlib.sha256()
    for array in arrays:
        sha.update(bits(array))
    return sha.hexdigest()


def row(value: float, cells: int = CELLS) -> np.ndarray:
    """Una fila de ``cells`` celdas con ``value`` (una fila de celdas de 1 m: la cuenta a mano es por celda)."""
    return np.full((1, cells), value, dtype=np.float64)


def behind() -> np.ndarray:
    """La distancia ``u`` (m) a la cresta de cada celda: 0,5; 1,5… 99,5 (los centros de celdas de 1 m detrás de la cresta)."""
    return (np.arange(CELLS, dtype=np.float64) + 0.5)[None, :]


def hand(excavated: float, start: float, restored: float, u: float, lag: float, angle_deg: float, e: float) -> float:
    """La cuenta a mano de una celda: ``mín(R, E + (u − lag)·tan)`` si está excavada, ``R > E`` y ``u > lag``; ``NaN`` si no."""
    values = (excavated, start, restored, u)
    if not all(math.isfinite(value) for value in values):
        return math.nan
    if not (excavated < start - e and restored > excavated and u > lag):
        return math.nan
    return min(restored, excavated + (u - lag) * math.tan(math.radians(angle_deg)))


def by_hand(excavated: np.ndarray, start: np.ndarray, restored: np.ndarray, u: np.ndarray, lag: float, angle_deg: float, e: float) -> np.ndarray:
    found = np.full(excavated.shape, np.nan)
    for index in np.ndindex(excavated.shape):
        found[index] = hand(excavated[index], start[index], restored[index], u[index], lag, angle_deg, e)
    return found


def restore(excavated: np.ndarray, start: np.ndarray, restored: np.ndarray, u: np.ndarray, lag: float = LAG, angle_deg: float = 45.0, e: float = 0.0, **options: object) -> np.ndarray:
    return surface.restore(excavated, start, restored, u, lag, angle_deg, e, **options)


class RampTest(unittest.TestCase):
    """RF-022-16 (A10, H-11): la transición es una rampa de relleno al ángulo de transición, con su pendiente y su longitud a mano."""

    def test_the_ramp_at_45_degrees_is_30_m_long_and_20_cells_reach_the_restored_surface(self) -> None:
        """Excavación a 70 m bajo una partida y una restaurada a 100 m, retraso 50 m, 45°: nada hasta ``u = 50``; de ahí, una rampa de pendiente **1** que sube 30 m en
        **30 m** (``(R − E)/tan``): las 30 celdas con ``u`` de 50,5 a 79,5 m valen ``70 + (u − 50)`` y las **20** de ``u`` ≥ 80,5 m, la restaurada."""
        found = restore(row(DUG), row(START), row(TOP), behind(), LAG, 45.0)
        self.assertEqual(found.shape, (1, CELLS))
        self.assertTrue(np.all(np.isnan(found[0, :50])))
        for index in range(50, 80):
            self.assertAlmostEqual(found[0, index], DUG + (index + 0.5 - LAG), delta=1e-9)
        self.assertTrue(np.all(found[0, 80:] == TOP))
        self.assertAlmostEqual(float(np.max(np.diff(found[0, 50:80]))), 1.0, delta=1e-9)
        self.assertAlmostEqual(float(np.min(np.diff(found[0, 50:80]))), 1.0, delta=1e-9)  # pendiente tan 45° en toda la rampa
        restored = surface.restored_cells(found, row(TOP))
        self.assertEqual(int(restored.sum()), 20)
        self.assertEqual(int(np.count_nonzero(np.isfinite(found) & ~restored)), 30)  # transición: 30 celdas = 30 m

    def test_the_ramp_at_60_degrees_is_17_32_m_long(self) -> None:
        """Con 60° (tan = √3 = 1,7320508) la rampa sube 30 m en ``30/√3 = 17,32`` m: llegan a ``R`` las celdas con ``u − 50 ≥ 17,32``, es decir, ``u ≥ 67,5`` (33 celdas) y la
        transición son las 17 de ``u`` de 50,5 a 66,5 m, con pendiente √3."""
        found = restore(row(DUG), row(START), row(TOP), behind(), LAG, 60.0)
        restored = surface.restored_cells(found, row(TOP))
        self.assertEqual(int(restored.sum()), 33)
        self.assertEqual(int(np.count_nonzero(np.isfinite(found) & ~restored)), 17)
        self.assertAlmostEqual(float(np.max(np.diff(found[0, 50:67]))), math.sqrt(3.0), delta=1e-9)
        self.assertAlmostEqual(float(np.min(np.diff(found[0, 50:67]))), math.sqrt(3.0), delta=1e-9)

    def test_matches_the_hand_calculation_cell_by_cell_with_variable_data(self) -> None:
        """Con una excavación, una partida y una restaurada que varían celda a celda (y distintas por fila), cada celda es la cuenta a mano a ≤ 10⁻⁹."""
        rng = np.random.default_rng(22)
        shape = (6, 40)
        start = 100.0 + rng.uniform(-3.0, 3.0, shape)
        excavated = start - rng.uniform(-0.5, 12.0, shape)
        restored = start - rng.uniform(-2.0, 6.0, shape)
        u = rng.uniform(-10.0, 90.0, shape)
        for angle in (20.0, 45.0, 72.0):
            found = restore(excavated, start, restored, u, 35.0, angle, 0.3)
            expected = by_hand(excavated, start, restored, u, 35.0, angle, 0.3)
            self.assertTrue(np.array_equal(np.isnan(found), np.isnan(expected)))
            np.testing.assert_allclose(found, expected, atol=1e-9, rtol=0, equal_nan=True)
        self.assertGreater(int(np.count_nonzero(np.isfinite(found))), 10)  # el caso no es trivial

    def test_the_volume_of_the_ramp_is_the_hand_sum(self) -> None:
        """El volumen que pone la restauración sobre la excavación (Σ (valor − E) por m²) es la cuenta a mano: 30 celdas de rampa (0,5 a 29,5 m) y 20 de 30 m."""
        found = restore(row(DUG), row(START), row(TOP), behind(), LAG, 45.0)
        volume = float(np.nansum(found - row(DUG)))
        self.assertAlmostEqual(volume, sum(index + 0.5 for index in range(30)) + 20 * 30.0, delta=1e-9)


class NoCutTest(unittest.TestCase):
    """Donde no se restaura el resultado es ``NaN`` (no cambia nada) y lo que no es una celda excavada no se toca."""

    def test_a_cell_with_the_restored_surface_at_or_below_the_excavation_is_not_cut(self) -> None:
        """``R ≤ E`` no se corta: ni con ``R`` por debajo (60 < 70), ni con ``R = E`` (la superficie restaurada ya coincide): ``NaN``; con ``R`` apenas por encima, vale ``R``."""
        for level, expected in ((60.0, math.nan), (DUG, math.nan), (DUG + 0.2, DUG + 0.2)):
            found = restore(row(DUG), row(START), row(level), behind(), LAG, 45.0)
            tail = found[0, 80:]
            if math.isnan(expected):
                self.assertTrue(np.all(np.isnan(found)), f"R = {level}")
            else:
                self.assertTrue(np.all(tail == expected))
                self.assertAlmostEqual(found[0, 50], DUG + 0.2, delta=1e-9)  # u = 50,5: la rampa (0,5) ya pasa de 0,2

    def test_a_cell_that_is_not_excavated_is_not_restored(self) -> None:
        """Excavada es ``E < partida − e`` (estricto): con ``e = 0,5``, una excavación de 0,4 m, de 0,5 m y de 0,6 m: solo la tercera se restaura."""
        for depth, restored in ((0.4, False), (0.5, False), (0.6, True)):
            found = restore(row(START - depth), row(START), row(TOP + 5.0), behind(), 10.0, 45.0, 0.5)
            self.assertEqual(bool(np.isfinite(found).any()), restored, f"profundidad {depth}")

    def test_the_delay_is_strict_and_zero_is_allowed(self) -> None:
        """``u`` igual al retraso no se restaura (la rampa valdría 0 m: sin cambio) y con retraso 0 se restaura toda celda excavada con ``u > 0``."""
        found = restore(row(DUG, 3), row(START, 3), row(TOP, 3), np.array([[49.9, 50.0, 50.1]]), LAG, 45.0)
        self.assertTrue(np.isnan(found[0, 0]) and np.isnan(found[0, 1]))
        self.assertAlmostEqual(found[0, 2], DUG + 0.1, delta=1e-9)
        found = restore(row(DUG, 3), row(START, 3), row(TOP, 3), np.array([[-1.0, 0.0, 2.0]]), 0.0, 45.0)
        self.assertTrue(np.isnan(found[0, 0]) and np.isnan(found[0, 1]))
        self.assertAlmostEqual(found[0, 2], DUG + 2.0, delta=1e-9)

    def test_missing_data_is_never_restored(self) -> None:
        """``NaN`` en la excavación, la partida, la restaurada o la distancia da ``NaN`` (un dato que falta no se vuelve un número)."""
        base = [row(DUG, 5), row(START, 5), row(TOP, 5), np.full((1, 5), 80.0)]
        self.assertTrue(np.all(np.isfinite(restore(*base))))
        for index in range(4):
            data = [item.copy() for item in base]
            data[index][0, 2] = np.nan
            found = restore(*data)
            self.assertTrue(np.isnan(found[0, 2]), f"la entrada {index}")
            self.assertTrue(np.isfinite(found[0, 1]) and np.isfinite(found[0, 3]))
        infinite = [item.copy() for item in base]
        infinite[3][0, 0] = np.inf
        self.assertTrue(np.isnan(restore(*infinite)[0, 0]))


class KeepTest(unittest.TestCase):
    """RF-022-16: lo restaurado se mantiene al avanzar (la restauración de un periodo no baja la del anterior)."""

    def test_previous_is_kept_and_only_raised(self) -> None:
        """Con la restauración del periodo anterior (``previous``): donde no hay restauración ahora se queda lo de antes, donde hay se queda el mayor y la salida nunca está por
        debajo de ``previous``; sin ``previous`` es la de este periodo sola."""
        excavated = np.array([[70.0, 70.0, 70.0, 70.0]])
        u = np.array([[40.0, 60.0, 60.0, 90.0]])  # sin restauración (u < retraso), rampa de 10 m, rampa de 10 m y rampa que llega a R
        previous = np.array([[85.0, 90.0, 75.0, np.nan]])
        found = restore(excavated, row(START, 4), row(TOP, 4), u, LAG, 45.0, previous=previous)
        self.assertEqual(found[0, 0], 85.0)  # no se restaura ahora: se mantiene
        self.assertEqual(found[0, 1], 90.0)  # la rampa de ahora (80) está por debajo: se mantiene 90
        self.assertEqual(found[0, 2], 80.0)  # la rampa de ahora (80) sube lo de antes (75)
        self.assertEqual(found[0, 3], 100.0)  # sin lo anterior: la de ahora, que llega a R
        alone = restore(excavated, row(START, 4), row(TOP, 4), u, LAG, 45.0)
        self.assertTrue(np.isnan(alone[0, 0]) and alone[0, 1] == 80.0)
        finite = np.isfinite(previous)
        self.assertTrue(np.all(found[finite] >= previous[finite]))

    def test_a_cell_that_was_restored_stays_restored_while_the_crest_advances(self) -> None:
        """Con la cresta que avanza (``u`` crece) y la excavación que se hace más honda (la escalera baja), la restauración que se arrastra con ``previous`` no baja nunca, aunque la
        rampa sola sí baje (una cara de banco más empinada que el ángulo de transición)."""
        crest = np.array([60.0, 62.0, 64.0, 66.0, 68.0])
        depth = np.array([[14.0, 20.0, 31.0, 36.0, 36.0]])  # cada periodo, la excavación más honda: la cara cae más que la rampa sube
        previous = None
        history = []
        for index in range(5):
            found = restore(START - depth[:, index:index + 1], row(START, 1), row(TOP, 1), crest[index:index + 1][None, :], LAG, 45.0, previous=previous)
            alone = restore(START - depth[:, index:index + 1], row(START, 1), row(TOP, 1), crest[index:index + 1][None, :], LAG, 45.0)
            history.append((float(found[0, 0]), float(alone[0, 0])))
            previous = found
        kept = [item[0] for item in history]
        self.assertEqual(kept, sorted(kept))
        self.assertTrue(any(item[1] < kept[index] for index, item in enumerate(history)), "el caso no prueba nada: la rampa sola nunca baja")


class RestoredCellsTest(unittest.TestCase):
    def test_restored_cells_are_the_ones_that_reach_the_restored_surface(self) -> None:
        values = np.array([[70.0, 99.9, 100.0, np.nan, 100.0]])
        restored = np.array([[100.0, 100.0, 100.0, 100.0, np.nan]])
        found = surface.restored_cells(values, restored)
        self.assertEqual(found.tolist(), [[False, False, True, False, False]])
        self.assertEqual(found.dtype, np.bool_)
        with self.assertRaises(ValueError):
            surface.restored_cells(values, restored[:, :3])


class RejectionTest(unittest.TestCase):
    def test_invalid_numbers_are_rejected_naming_them(self) -> None:
        args = (row(DUG, 3), row(START, 3), row(TOP, 3), row(60.0, 3))
        for lag, angle, e, word in ((-1.0, 45.0, 0.0, "retraso"), (math.nan, 45.0, 0.0, "retraso"), (50.0, 0.0, 0.0, "ángulo"), (50.0, 90.0, 0.0, "ángulo"),
                                    (50.0, -5.0, 0.0, "ángulo"), (50.0, math.nan, 0.0, "ángulo"), (50.0, 45.0, -0.1, "espesor"), (50.0, 45.0, math.inf, "espesor")):
            with self.assertRaises(ValueError) as caught:
                surface.restore(*args, lag, angle, e)
            self.assertIn(word, str(caught.exception))

    def test_arrays_of_other_shapes_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            surface.restore(row(DUG, 3), row(START, 4), row(TOP, 3), row(60.0, 3), LAG, 45.0, 0.0)
        with self.assertRaises(ValueError):
            surface.restore(row(DUG, 3), row(START, 3), row(TOP, 3), row(60.0, 3), LAG, 45.0, 0.0, previous=row(TOP, 4))


class RobustnessTest(unittest.TestCase):
    def inputs(self) -> list[np.ndarray]:
        return [row(DUG), row(START), row(TOP), behind(), np.where(behind() > 60.0, 90.0, np.nan)]

    def test_no_input_changes_and_the_result_is_new(self) -> None:
        data = self.inputs()
        before = digest(*data)
        found = surface.restore(data[0], data[1], data[2], data[3], LAG, 45.0, 0.0, previous=data[4])
        self.assertEqual(digest(*data), before)
        for item in data:
            self.assertFalse(np.shares_memory(found, item))
        self.assertEqual(found.dtype, np.float64)
        read_only = [item.copy() for item in data]
        for item in read_only:
            item.flags.writeable = False
        again = surface.restore(read_only[0], read_only[1], read_only[2], read_only[3], LAG, 45.0, 0.0, previous=read_only[4])
        self.assertEqual(bits(again), bits(found))

    def test_same_inputs_same_bits(self) -> None:
        data = self.inputs()
        first = surface.restore(data[0], data[1], data[2], data[3], LAG, 30.0, 0.1)
        second = surface.restore(data[0], data[1], data[2], data[3], LAG, 30.0, 0.1)
        self.assertEqual(bits(first), bits(second))


class InterfaceTest(unittest.TestCase):
    def test_public_functions(self) -> None:
        self.assertIn("restore", surface.__all__)
        self.assertIn("restored_cells", surface.__all__)

    def test_the_module_still_imports_nothing_of_the_project_but_benching(self) -> None:
        tree = ast.parse((EXTENSION_DIR / "design" / "advance_surface.py").read_text(encoding="utf-8"))
        relative = [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level > 0]
        self.assertEqual(relative, ["benching"])


if __name__ == "__main__":
    unittest.main()
