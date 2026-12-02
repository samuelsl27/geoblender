# SPDX-License-Identifier: GPL-3.0-or-later
"""El contorno fijado a mano de un avance (spec 022, T15 y T58; HU-022-2; RF-022-14; plan 022 A9, H-10; D-9; DIFF-022 4; CE-022-04, parte sin proyecto).

Un avance fijado deja de calibrarse: la persona edita el polígono del **área avanzada** (la capa ``res_apx_``) y la escalera se mide desde su borde (``u`` = la distancia con
signo, positiva dentro). **T58 (H3-3):** el borde del polígono es donde la cara **corta el terreno**, no la cresta: la escalera sale del suelo ``DAYLIGHT_M`` por detrás de su cresta
(con el suelo a 1.100 m y la cota de referencia a 1.103 m, 3 m de cara de 75°), así que la escalera de un avance fijado se mide a ``distancia al borde + DAYLIGHT_M``; y el lado del dominio por el
que se corta el polígono no es un borde (``test_advance_fixed_roundtrip.py`` prueba que el contorno propuesto vuelto a fijar reproduce el avance). Aquí, sobre la capa horizontal homogénea de ``tests.support.advance_case`` (dominio de 100 × 100 m, celdas de 0,5 m, UTM) y con una cuenta a mano **por
celda** (``tonnes_at``: la escalera y las unidades de ``plan_data``, sin usar el código que se prueba):

- el contorno: la máscara (fracción ≥ 0,5), la distancia con signo (la escalera exacta), lo que se sale del dominio (el área, exacta) y los pasos;
- CE-022-04: **fijar el contorno del A3 da su diferencia con el objetivo** (t y %), **deja el A4 recalibrado contra el acumulado real** (D-9: el objetivo no cambia, lo ya
  excavado cuenta) y **el fijado no se mueve** (su excavación, idéntica bit a bit tras cambiar los posteriores);
- un contorno que se sale del dominio se recorta y se avisa con el área (``res.advance_fixed_clipped``; la capa no cambia);
- un fijado que ya pasa del objetivo siguiente: el frente no avanza hasta que el objetivo lo alcanza (sin error; D-9);
- determinismo, cerrar a mitad y entradas intactas.
"""

from __future__ import annotations

import hashlib
import time
import unittest
from typing import Any

import numpy as np

from tests.support import advance_case as case_data
from tests.support.package import import_geoblender
from tests.support.timing import least_of

calibrate = import_geoblender("reserves.advance_calibrate")
fronts = import_geoblender("reserves.advance_fronts")
contour = import_geoblender("reserves.advance_contour")
model = import_geoblender("reserves.plan_model")
polygons = import_geoblender("reserves.polygons")
surface = import_geoblender("design.advance_surface")

DOMAIN = case_data.rect_phase("A", 10.0, 110.0, 10.0, 110.0)
CRITERIA = 0.0001
"""Lo que una cifra de la cuenta a mano puede apartarse de la del código (relativo): la tabla de 5 mm interpola una función lineal a trozos."""


def hand_daylight() -> float:
    """La ``u`` (m) a la que la escalera a mano (``plan_data.stair_by_hand``) baja del suelo: bisección sobre su cota, sin el código que se prueba (``stair_daylight``)."""
    low, high = 0.0, 40.0
    for _ in range(80):
        middle = 0.5 * (low + high)
        if case_data.pdata.stair_by_hand(middle, case_data.PROFILE, case_data.Z_REF) >= case_data.GROUND:
            low = middle
        else:
            high = middle
    return 0.5 * (low + high)


DAYLIGHT_M = hand_daylight()
"""Lo que la cresta de la escalera queda por delante del borde de un área avanzada (m): ``(z_ref − suelo) / tan α`` = 3 / tan 75° = 0,804 m."""


def build(fixed: tuple[Any, ...] = (), *, years: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0), tolerance_pct: float | None = 0.01, **options: Any) -> Any:
    return case_data.make_multi_case([case_data.FrontSpec("f1", (DOMAIN,), 100.0)], years=years, tolerance_pct=tolerance_pct, fixed=fixed, **options)


def calibrate_plan(case: Any) -> Any:
    return fronts.calibrate_plan(case.job)


def domain_cells() -> np.ndarray:
    return case_data.inside_rect(10.0, 110.0, 10.0, 110.0)


def hand_tonnes(u: np.ndarray) -> float:
    """Las toneladas útiles de las celdas del dominio con ``u`` (m) por celda: ``Σ celda × t/m²(u)``."""
    mask = domain_cells()
    return float(case_data.CELL_M2 * case_data.tonnes_at(u[mask]).sum())


def crest_u(position_m: float) -> np.ndarray:
    """``u`` de una cresta por azimut 90° con la línea de arranque en x = 10 m, con la cresta en ``position_m``: ``d − s``."""
    x, _y = case_data.cell_centers()
    return position_m - (x - 10.0)


def contour_u(x_end: float, y_end: float = 120.0) -> np.ndarray:
    """La ``u`` de la escalera (m, ``d − s``) de un avance fijado con el contorno de un rectángulo ``[0, x_end] × [0, y_end]`` (metros locales, alineado a la malla; el borde de la rejilla y
    los lados que salen del dominio no son contorno): la distancia al lado más próximo dentro **más** ``DAYLIGHT_M`` (la escalera sale del suelo en el borde) y negativa fuera."""
    x, y = case_data.cell_centers()
    inside = (x < x_end) & (y < y_end)
    nearest = x_end - x if y_end >= case_data.SIZE_M else np.minimum(x_end - x, y_end - y)  # y_end en el borde de la rejilla: no es un contorno
    return np.where(inside, nearest + DAYLIGHT_M, -1.0)


class ContourTest(unittest.TestCase):
    """El contorno: máscara, distancia con signo y recorte (RF-022-14, H-10)."""

    def build(self, polygon_rect: tuple[float, float, float, float]) -> Any:
        case = build()
        grid = case.job.grid
        window = (slice(0, grid.nrows), slice(0, grid.ncols))
        fixed = case_data.fixed_rect("f1", "a3", *polygon_rect)
        steps = contour.contour_steps(fixed.polygons, grid, window, case.job.phase("A").polygons)
        try:
            while True:
                next(steps)
        except StopIteration as stop:
            return stop.value

    def test_the_mask_takes_the_cells_with_half_their_area_inside(self) -> None:
        """RF-022-14: una celda es del área avanzada si tiene al menos la mitad de su área dentro del polígono (como las marcas de las fases): el borde en 68,2 m deja fuera
        la celda de 68 a 68,5 (40 % dentro) y en 68,3 m la deja dentro (60 %)."""
        short, long = self.build((0.0, 68.2, 0.0, 120.0)), self.build((0.0, 68.3, 0.0, 120.0))
        x, _y = case_data.cell_centers()
        self.assertTrue(short.inside[100, 135] and not short.inside[100, 136])  # columna 135: de 67,5 a 68 m; la 136: de 68 a 68,5 m
        self.assertTrue(long.inside[100, 136] and not long.inside[100, 137])
        self.assertEqual(int(short.inside[0].sum()), 136)
        self.assertEqual(float(x[0, 135]), 67.75)

    def test_the_distance_to_the_contour_is_the_exact_stair_abscissa(self) -> None:
        """RF-022-14: ``u`` es la distancia con signo al borde del área **dentro del dominio** (positiva dentro): con el borde en 68 m y el resto de la rejilla dentro, ``68 − x``
        en el dominio (los lados que lo recortan no cuentan: T58) y negativa fuera del área; con un lado también en y = 60, la distancia al lado más próximo."""
        found = self.build((0.0, 68.0, 0.0, 120.0))
        x, y = case_data.cell_centers()
        domain = domain_cells()  # fuera del dominio ``u`` no es un contorno (T58): se mide como dentro
        self.assertTrue(np.array_equal(found.u[domain & (x < 48.0)], (68.0 - x)[domain & (x < 48.0)]))
        self.assertTrue((found.u[domain & (x > 68.0)] < 0.0).all())  # fuera del área, negativa (cuánto, ya no importa: no se excava)
        both = self.build((0.0, 68.0, 0.0, 60.0))
        np.testing.assert_allclose(both.u[domain & (y < 60.0) & (x < 68.0)], (contour_u(68.0, 60.0) - DAYLIGHT_M)[domain & (y < 60.0) & (x < 68.0)], rtol=0.0, atol=1e-12)

    def test_the_part_outside_the_domain_is_measured_exactly(self) -> None:
        """RF-022-14, DIFF-022 4: lo que el contorno tiene fuera del dominio es el área exacta de ``contorno − dominio`` (m²) y su centro: el rectángulo ``0..68 × 0..120`` deja
        fuera 68·120 − 58·100 = 2.360 m²; uno dentro del dominio, 0."""
        outside = self.build((0.0, 68.0, 0.0, 120.0))
        self.assertAlmostEqual(outside.clipped_m2, 68.0 * 120.0 - 58.0 * 100.0, delta=1e-6)
        assert outside.clipped_place is not None
        self.assertTrue(0.0 <= outside.clipped_place[0] - case_data.absolute(np.zeros((1, 2)))[0, 0] <= 68.0)
        inside = self.build((10.0, 68.0, 10.0, 110.0))
        self.assertEqual(inside.clipped_m2, 0.0)
        self.assertIsNone(inside.clipped_place)

    def test_an_area_that_fills_the_grid_or_nothing_is_far_ahead_or_behind(self) -> None:
        """RF-022-14: un área sin contorno dentro de la rejilla (la ocupa toda, o ninguna celda) no deja ``inf`` en ``u``: es muy grande (se excava hasta la final) o negativa en todo el
        dominio (no se excava nada: el único borde que queda es el del dominio, que mide hacia fuera)."""
        everything = self.build((-10.0, 200.0, -10.0, 200.0))
        self.assertTrue(np.isfinite(everything.u).all() and (everything.u == contour.FAR_M).all())
        nothing = self.build((60.0, 60.1, 60.0, 60.1))  # menos de media celda: ninguna celda
        self.assertTrue(np.isfinite(nothing.u).all())
        self.assertFalse(nothing.inside.any())
        self.assertTrue((nothing.u[domain_cells()] < 0.0).all())

    def test_the_polygon_is_measured_whole_not_clipped_to_the_window(self) -> None:
        """H-10: el contorno se mide entero, no recortado a la ventana: el borde de la ventana no es un contorno (un área que la sale no da una cresta en su borde)."""
        case = build()
        grid = case.job.grid
        window = (slice(60, 180), slice(40, 160))  # una ventana menor que la rejilla: x de 20 a 80 m
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 68.0, 0.0, 120.0)
        steps = contour.contour_steps(fixed.polygons, grid, window, case.job.phase("A").polygons)
        try:
            while True:
                next(steps)
        except StopIteration as stop:
            found = stop.value
        x, _y = case_data.cell_centers()
        self.assertTrue(np.array_equal(found.u[:, :96], (68.0 - x)[window][:, :96]))
        self.assertEqual(found.u.shape, (120, 120))

    def measure(self, polygon_rect: tuple[float, float, float, float], *, ground: np.ndarray | None = None, final: np.ndarray | None = None, min_thickness_m: float = 0.0) -> Any:
        """El contorno del rectángulo con la partida y la final del caso (o las que se den), en la rejilla entera."""
        case = build()
        grid = case.job.grid
        fixed = case_data.fixed_rect("f1", "a3", *polygon_rect)
        steps = contour.contour_steps(fixed.polygons, grid, (slice(0, grid.nrows), slice(0, grid.ncols)), case.job.phase("A").polygons,
                                      ground=case.job.start if ground is None else ground, final=case.job.front_input("f1").final if final is None else final,
                                      min_thickness_m=min_thickness_m)
        try:
            while True:
                next(steps)
        except StopIteration as stop:
            return stop.value

    def test_the_sides_that_cut_the_polygon_to_the_domain_are_not_a_contour(self) -> None:
        """RF-022-14, H3-3: un polígono recortado al dominio (como el que escribe «Crear»: ``10..64 × 10..110``) mide ``64 − x`` en todo el dominio, también pegado a sus lados norte y sur (antes de
        T58, ``mín(64 − x, y − 10, 110 − y)``: la escalera no excavaba cerca de ellos). Y su borde, con la cota de la partida."""
        found = self.measure((10.0, 64.0, 10.0, 110.0))
        x, _y = case_data.cell_centers()
        mask = domain_cells() & (x < 64.0)
        np.testing.assert_allclose(found.u[mask], (64.0 - x)[mask], rtol=0.0, atol=1e-12)
        assert found.edge_ground is not None
        np.testing.assert_array_equal(found.edge_ground[found.inside], np.full(int(found.inside.sum()), case_data.GROUND))
        self.assertTrue(np.isnan(found.edge_ground[domain_cells() & ~found.inside]).all())  # donde no hay área, no hay borde

    def test_a_side_inside_the_domain_is_still_a_contour(self) -> None:
        """RF-022-14: un lado del polígono **dentro** del dominio (la persona lo recortó a mano: ``10..64 × 10..60``) sigue siendo borde: ``mín(64 − x, 60 − y)``."""
        found = self.measure((10.0, 64.0, 10.0, 60.0))
        x, y = case_data.cell_centers()
        mask = domain_cells() & (x < 64.0) & (y < 60.0)
        np.testing.assert_allclose(found.u[mask], np.minimum(64.0 - x, 60.0 - y)[mask], rtol=0.0, atol=1e-12)

    def test_the_cells_that_are_never_dug_are_not_an_edge_either(self) -> None:
        """RF-022-14: un hueco del polígono donde nunca se excava (la final por encima de la partida: lo que deja la capa escrita) no es borde de nada: la distancia de las celdas de al lado es la
        de sin hueco. Con el espesor mínimo, lo poco profundo (partida − final ≤ espesor) tampoco; sin él, ese hueco sí es un borde (la persona lo ha recortado)."""
        case = build()
        grid = case.job.grid
        final = np.array(case.job.front_input("f1").final)
        x, y = case_data.cell_centers()
        island = (x > 30.0) & (x < 40.0) & (y > 50.0) & (y < 60.0)
        around = ~island & domain_cells() & (x < 64.0)
        outer = case_data.absolute(case_data.pdata.rect_ring(10.0, 10.0, 64.0, 110.0))
        hole = case_data.absolute(case_data.pdata.rect_ring(30.0, 50.0, 40.0, 60.0)[::-1])
        window = (slice(0, grid.nrows), slice(0, grid.ncols))

        def measure(rings: tuple[np.ndarray, ...], bottom: np.ndarray, min_thickness: float = 0.0) -> Any:
            steps = contour.contour_steps((polygons.Polygon(1, "fijado", rings),), grid, window, case.job.phase("A").polygons, ground=case.job.start, final=bottom,
                                          min_thickness_m=min_thickness)
            try:
                while True:
                    next(steps)
            except StopIteration as stop:
                return stop.value

        plain = measure((outer,), final)
        final[island] = case_data.GROUND + 5.0  # no se excava nunca
        self.assertTrue(np.array_equal(measure((outer, hole), final).u[around], plain.u[around]))
        shallow = np.array(case.job.front_input("f1").final)
        shallow[island] = case_data.GROUND - 0.5
        self.assertTrue(np.array_equal(measure((outer, hole), shallow, 0.5).u[around], plain.u[around]))
        self.assertFalse(np.array_equal(measure((outer, hole), shallow, 0.0).u[around], plain.u[around]))  # sin espesor mínimo, el hueco sí es un borde

    def test_without_the_ground_the_contour_has_no_edge_cota(self) -> None:
        """Sin la partida (el uso de la T15) el contorno no trae ``edge_ground``."""
        case = build()
        grid = case.job.grid
        steps = contour.contour_steps(case_data.fixed_rect("f1", "a3", 0.0, 68.0, 0.0, 120.0).polygons, grid, (slice(0, grid.nrows), slice(0, grid.ncols)), case.job.phase("A").polygons)
        try:
            while True:
                next(steps)
        except StopIteration as stop:
            self.assertIsNone(stop.value.edge_ground)

    def test_the_steps_are_short_and_closing_them_leaves_nothing(self) -> None:
        """RF-022-14: cada paso ≤ 0,15 s; cerrar a mitad no da resultado y una pasada nueva da lo mismo que una entera."""
        case = build()
        grid = case.job.grid
        window = (slice(0, grid.nrows), slice(0, grid.ncols))
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 68.0, 0.0, 60.0)
        steps = contour.contour_steps(fixed.polygons, grid, window, case.job.phase("A").polygons)
        next(steps)
        steps.close()
        kept: list[Any] = []

        def measure() -> float:
            longest = 0.0
            again = contour.contour_steps(fixed.polygons, grid, window, case.job.phase("A").polygons)
            while True:
                begin = time.perf_counter()
                try:
                    next(again)
                except StopIteration as stop:
                    kept[:] = [stop.value]
                    return longest
                longest = max(longest, time.perf_counter() - begin)

        self.assertLess(least_of(measure, 0.15, max_attempts=5), 0.15)  # el techo no cambia: con carga ajena a ratos se mide otra vez
        (found,) = kept
        self.assertTrue(np.array_equal(found.u, self.build((0.0, 68.0, 0.0, 60.0)).u))

    def test_an_invalid_contour_is_a_program_error(self) -> None:
        """Una polígono que se corta a sí mismo es un error del programa (la preparación lo rechaza antes, con su capa y su campo): ``ValueError``."""
        case = build()
        grid = case.job.grid
        bow = polygons.Polygon(1, "x", (case_data.absolute(np.array([[0.0, 0.0], [60.0, 60.0], [60.0, 0.0], [0.0, 60.0]])),))
        steps = contour.contour_steps((bow,), grid, (slice(0, grid.nrows), slice(0, grid.ncols)), case.job.phase("A").polygons)
        with self.assertRaises(ValueError):
            while True:
                next(steps)


class FixedAdvanceTest(unittest.TestCase):
    """CE-022-04 sin proyecto (RF-022-14; D-9)."""

    def baseline(self) -> Any:
        return calibrate_plan(build())

    def test_fixing_a3_gives_its_difference_and_recalibrates_a4(self) -> None:
        """RF-022-14, CE-022-04: el A3 fijado con el contorno recto a 46,0 m del arranque (la cresta, 0,80 m por delante: 46,80 m; el calculado, más adelante) **no se calibra**: su posición es la
        de su cresta, lo alcanzado es la cuenta a mano por celda, y da su diferencia con el objetivo (t y % del periodo); el A4 se recalibra contra el acumulado (400.000 t) y cae en su sitio."""
        base = self.baseline()
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 56.0, 0.0, 120.0)
        found = calibrate_plan(build((fixed,)))
        third = found.result("f1", "a3")
        self.assertTrue(third.fixed)
        self.assertAlmostEqual(third.position_m, 46.0 + DAYLIGHT_M, delta=1e-9)
        wanted = hand_tonnes(contour_u(56.0))
        self.assertAlmostEqual(third.reached, wanted, delta=CRITERIA * wanted)
        self.assertEqual(third.target, 300000.0)
        self.assertEqual(third.period_target, 100000.0)
        self.assertAlmostEqual(third.diff, third.reached - 300000.0, delta=1e-9)
        self.assertAlmostEqual(third.diff_pct, 100.0 * (third.reached - 300000.0) / 100000.0, delta=1e-9)
        self.assertLess(third.diff, 0.0)
        for code in ("a1", "a2"):  # los anteriores, como si no hubiera fijado nada
            self.assertEqual(found.result("f1", code).position_m.hex(), base.result("f1", code).position_m.hex())
            self.assertFalse(found.result("f1", code).fixed)
        fourth = found.result("f1", "a4")
        self.assertFalse(fourth.fixed)
        self.assertEqual(fourth.target, 400000.0)
        self.assertLessEqual(abs(fourth.reached - 400000.0), 0.0001 * 100000.0)
        self.assertAlmostEqual(fourth.position_m, base.result("f1", "a4").position_m, delta=0.01)  # el contorno recto está dentro de la escalera del A4

    def test_a_later_advance_is_calibrated_against_the_real_accumulated_excavation(self) -> None:
        """RF-022-14, D-9: con un contorno que cava más que la escalera del A4 en una parte del frente (``0..90 × 0..60``: la mitad sur llega a 80 m), lo ya excavado cuenta: el
        A4 se calibra para que el **acumulado real** sea su objetivo (cuenta a mano por celda: ``máx(u del A2, u del contorno, d − s)``), y no se queda donde estaba."""
        base = self.baseline()
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 60.0)
        found = calibrate_plan(build((fixed,)))
        d2 = found.result("f1", "a2").position_m
        u_fixed = np.maximum(crest_u(d2), contour_u(90.0, 60.0))
        third = found.result("f1", "a3")
        self.assertTrue(third.fixed)
        self.assertAlmostEqual(third.reached, hand_tonnes(u_fixed), delta=CRITERIA * third.reached)
        fourth = found.result("f1", "a4")
        at_position = hand_tonnes(np.maximum(u_fixed, crest_u(fourth.position_m)))
        self.assertAlmostEqual(fourth.reached, at_position, delta=CRITERIA * at_position)
        self.assertLessEqual(abs(fourth.reached - 400000.0), 0.0001 * 100000.0)
        self.assertGreater(abs(fourth.position_m - base.result("f1", "a4").position_m), 0.5, "el contorno fijado cuenta: el A4 no cae donde caía")

    def test_the_fixed_excavation_does_not_move(self) -> None:
        """RF-022-14, D-9: el fijado conserva su contorno: la excavación al final del A3 es ``mín(E[A2], E del contorno)`` y es **idéntica bit a bit** aunque cambien los posteriores
        (un A4 de dos años, o un A5)."""
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 60.0)
        one = calibrate_plan(build((fixed,)))
        other = calibrate_plan(build((fixed,), years=(1.0, 1.0, 1.0, 2.0, 1.0)))
        self.assertTrue(np.array_equal(one.excavations[2], other.excavations[2]))
        self.assertTrue(np.array_equal(one.excavations[1], other.excavations[1]))
        self.assertNotEqual(one.result("f1", "a4").position_m, other.result("f1", "a4").position_m)
        # y es la que dice la cuenta: la escalera medida desde el borde (con las funciones de la T12) y el mínimo con la del A2
        window_rows, window_cols = one.window
        case = build((fixed,))
        start = case.job.start[window_rows, window_cols]
        final = case.job.front_input("f1").final[window_rows, window_cols]
        u = np.where(case_data.inside_rect(0.0, 90.0, 0.0, 60.0), contour_u(90.0, 60.0), -1.0)[window_rows, window_cols]
        tread = surface.stair(u, 9.0, np.tan(np.radians(75.0)), 3.5, 1004.0, case_data.Z_REF)
        expected = np.minimum(one.excavations[1], surface.excavation(start, final, tread))
        domain = domain_cells()[window_rows, window_cols]
        self.assertTrue(np.allclose(one.excavations[2][domain], expected[domain], rtol=0.0, atol=1e-9))
        self.assertTrue(np.array_equal(one.excavations[2][~domain], start[~domain]))

    def test_a_contour_that_leaves_the_domain_is_clipped_and_warned_with_its_area(self) -> None:
        """RF-022-14, CE-022-04: el contorno ``0..90 × 0..60`` se sale del dominio 90·60 − 80·50 = 1.400 m²: el aviso ``res.advance_fixed_clipped`` da el avance y el área; la
        excavación solo ocurre en el dominio; un contorno dentro del dominio no avisa."""
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 60.0)
        found = calibrate_plan(build((fixed,)))
        self.assertEqual([item.code for item in found.findings], ["res.advance_fixed_clipped"])
        warning = found.findings[0]
        self.assertEqual((warning.period, warning.front), ("a3", "f1"))
        assert warning.area_m2 is not None
        self.assertAlmostEqual(warning.area_m2, 1400.0, delta=1e-6)
        self.assertIn("1400", warning.text())
        self.assertIn("F1", warning.text())
        self.assertIn("A3", warning.text("en"))
        grid_rows, grid_cols = found.window
        start = case_data.GROUND
        outside = ~domain_cells()[grid_rows, grid_cols]
        self.assertTrue((found.excavations[2][outside] == start).all())
        inside = build((case_data.fixed_rect("f1", "a3", 10.0, 68.0, 10.0, 110.0),))
        self.assertEqual(calibrate_plan(inside).findings, ())

    def test_a_fixed_advance_that_already_passes_the_next_target_waits(self) -> None:
        """RF-022-14, D-9: un A3 fijado hasta 80 m (muy por delante del A4 calculado) deja el A4 con más excavado que su objetivo: **el frente no avanza** en el A4 (posición y
        lo alcanzado, los del A3; ninguna evaluación; su diferencia es positiva y no es un error), su excavación no cambia, y el A5, con objetivo suficiente, se calibra."""
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 120.0)
        found = calibrate_plan(build((fixed,), years=(1.0, 1.0, 1.0, 1.0, 6.0)))
        third, fourth, fifth = (found.result("f1", code) for code in ("a3", "a4", "a5"))
        self.assertTrue(third.fixed and not fourth.fixed)
        self.assertGreater(third.reached, 400000.0 + 500.0)
        self.assertEqual(fourth.position_m.hex(), third.position_m.hex())
        self.assertEqual(fourth.reached.hex(), third.reached.hex())
        self.assertEqual(fourth.evaluations, 0)
        self.assertGreater(fourth.diff, 0.0)
        self.assertTrue(np.array_equal(found.excavations[2], found.excavations[3]))
        self.assertEqual(fifth.target, 1000000.0)
        self.assertLessEqual(abs(fifth.reached - 1000000.0), 0.0001 * 600000.0)
        self.assertGreater(fifth.position_m, third.position_m)
        self.assertFalse(np.array_equal(found.excavations[3], found.excavations[4]))

    def test_a_fixed_first_period_starts_the_calibration_of_the_following_ones(self) -> None:
        """RF-022-14, D-9: fijar el A1 (la búsqueda del A2 parte de lo ya excavado, no del origen): el A2 cae en su objetivo (200.000 t) con el acumulado real."""
        fixed = case_data.fixed_rect("f1", "a1", 0.0, 40.0, 0.0, 120.0)
        found = calibrate_plan(build((fixed,)))
        first, second = found.result("f1", "a1"), found.result("f1", "a2")
        self.assertTrue(first.fixed)
        self.assertAlmostEqual(first.position_m, 30.0 + DAYLIGHT_M, delta=1e-9)
        self.assertAlmostEqual(first.reached, hand_tonnes(contour_u(40.0)), delta=CRITERIA * first.reached)
        self.assertLessEqual(abs(second.reached - 200000.0), 0.0001 * 100000.0)
        self.assertGreater(second.position_m, first.position_m)

    def test_the_fixed_figures_are_in_cubic_metres_too(self) -> None:
        """RF-022-14, D-4: con la magnitud ``m3`` (sin columna), lo alcanzado por el fijado es el desmonte en m³ (``Σ celda × profundidad``)."""
        fixed = case_data.fixed_rect("f1", "a2", 0.0, 68.0, 0.0, 120.0)
        found = calibrate_plan(build((fixed,), magnitude="m3", production=10000.0, column=False))
        second = found.result("f1", "a2")
        x, _y = case_data.cell_centers()
        depth = np.array([case_data.pdata.depth_by_hand(float(value), case_data.PROFILE, case_data.Z_REF, case_data.GROUND, case_data.FLOOR)
                          for value in (68.0 - x[0, :] + DAYLIGHT_M)])  # una fila: la profundidad solo depende de x
        wanted = float(case_data.CELL_M2 * depth[(x[0] > 10.0) & (x[0] < 110.0)].sum() * 200)
        self.assertAlmostEqual(second.reached, wanted, delta=CRITERIA * wanted)

    def test_the_same_inputs_give_the_same_bits(self) -> None:
        """RF-022-12, RF-022-14: mismas entradas, mismo resultado bit a bit (los avances, las excavaciones y los avisos)."""
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 60.0)
        first, second = calibrate_plan(build((fixed,))), calibrate_plan(build((fixed,)))
        self.assertEqual([(item.position_m.hex(), item.reached.hex(), item.evaluations) for item in first.results],
                         [(item.position_m.hex(), item.reached.hex(), item.evaluations) for item in second.results])
        for a, b in zip(first.excavations, second.excavations, strict=True):
            self.assertTrue(np.array_equal(a, b))
        self.assertEqual([item.area_m2 for item in first.findings], [item.area_m2 for item in second.findings])

    def test_closing_midway_leaves_nothing_and_the_next_run_is_whole(self) -> None:
        """RF-022-12: cerrar el generador a mitad (Esc) no da resultado; el trabajo no guarda nada y una pasada nueva da lo mismo que una entera."""
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 60.0)
        reference = calibrate_plan(build((fixed,)))
        case = build((fixed,))
        steps = fronts.calibrate_plan_steps(case.job, budget_s=1e-9)
        seen = [next(steps) for _ in range(15)]
        self.assertTrue(all(item.result is None for item in seen))
        steps.close()
        again = calibrate_plan(case)
        self.assertEqual([item.position_m.hex() for item in again.results], [item.position_m.hex() for item in reference.results])
        self.assertTrue(all(np.array_equal(a, b) for a, b in zip(again.excavations, reference.excavations, strict=True)))

    def test_the_inputs_do_not_change(self) -> None:
        """Las entradas del trabajo (la partida, la final, las bases y los polígonos del contorno) no cambian."""
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 60.0)
        case = build((fixed,))

        def digest() -> str:
            sha = hashlib.sha256()
            for array in (case.job.start, case.job.front_input("f1").final, *case.job.bases.values(), *fixed.polygons[0].rings):
                sha.update(np.ascontiguousarray(array).tobytes())
            return sha.hexdigest()

        before = digest()
        calibrate_plan(case)
        self.assertEqual(before, digest())

    def test_the_steps_name_the_front_and_the_period(self) -> None:
        """UI-10: los pasos nombran el frente y el periodo (también los del fijado); el último lleva el resultado; ``done`` nunca pasa de ``total``."""
        fixed = case_data.fixed_rect("f1", "a3", 0.0, 90.0, 0.0, 60.0)
        steps = list(fronts.calibrate_plan_steps(build((fixed,)).job, budget_s=1e-9))
        self.assertIsInstance(steps[-1].result, fronts.PlanCalibration)
        self.assertTrue(all(item.done <= item.total for item in steps))
        self.assertTrue(any("F1" in item.message and "A3" in item.message and "fijado" in item.message for item in steps[:-1]))

    def test_a_zero_target_result_is_valid(self) -> None:
        """RF-022-10: un avance con reparto del 0 % es un ``AdvanceResult`` con ``period_target`` 0; su % es el del acumulado (0 si no hay), y un objetivo negativo, no."""
        zero = model.AdvanceResult("f1", "a2", 12.0, 49900.0, 50000.0, 0.0)
        self.assertAlmostEqual(zero.diff_pct, -0.2, places=12)
        self.assertEqual(model.AdvanceResult("f1", "a1", 0.0, 0.0, 0.0, 0.0).diff_pct, 0.0)
        with self.assertRaises(ValueError):
            model.AdvanceResult("f1", "a1", 0.0, 0.0, 0.0, -1.0)


if __name__ == "__main__":
    unittest.main()
