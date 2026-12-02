# SPDX-License-Identifier: GPL-3.0-or-later
"""Las comprobaciones de la rampa por guía (spec 032, T12; HU-032-2 y 4; RF-032-16, 17 y 18; CE-032-04; plan 032 §5.4 A9).

- **Terraplén** (RF-032-16): la banda de CE-032-04, una guía recta de 60 m hacia el este que sube al 10 % desde una berma llana a 400 m
  (W = 8 m, tolerancia de 0,5 m, la HIPÓTESIS de D-8): un tramo en terraplén desde los 5 m, de 55 m y ``8·0,1·(60² − 5²)/2`` = 1.430 m³
  (``hand.fill_wedge``). Los bordes de la banda y de la rejilla caen en bordes de celda: la cuadratura de punto medio es exacta. En
  «ampliar» el apoyo es la corta sin rampa; en «dentro», el terreno de partida (lo que hay entre los dos se deja).
- **Fuera** (RF-032-17): la misma banda bajo un terreno llano a 410 m, cortada a 50 m por el corte admitido (10 m, 80 m², 360 m³:
  ``hand.band_outside``), por un intocable o por una zona sin rampa: rechazo con la longitud, el área, el volumen y el lugar.
- **Berma estrecha** (RF-032-18): una pared de prueba con una berma de 5 m a 410 m; una banda horizontal de 3 m sobre ella deja 2 m al lado
  (hallazgo con el banco, el ancho y el lugar); una banda que la cruza, no; y una rampa insertada que la cruza, solo si en el entronque
  deja menos berma.

Bandas dadas (la sesión principal, mientras se decide el asiento en la cara general): las de ``band_of`` con guías que no cruzan berma y
las sintéticas. Valores de prueba, inventados.
"""

from __future__ import annotations

import unittest

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender
from tests.unit.design.test_pit_guide_band import FAR, HALF, LAYER, NAME, flat_seat, guide_of, profile

report = import_geoblender("design.pit_guide_report")
insert = import_geoblender("design.pit_guide_insert")
axis_mod = import_geoblender("design.pit_guide_axis")
grid_mod = import_geoblender("gis.grid")
messages = import_geoblender("design.messages")
pit_model = import_geoblender("design.pit_model")

H, TAN, B, FLOOR = hand.HEIGHT_M, hand.TAN_FACE, hand.BERM_M, hand.FLOOR_Z_M
LENGTH = hand.CE04_LENGTH_M
TOLERANCE = hand.CE04_TOLERANCE_M
REL = 1e-9
PER_MIL = 1e-3


class StraightRamp:
    """La banda de CE-032-04: una guía recta hacia el este de ``(0, 0)`` a ``(60, 0)`` (más ``origin``), de 400 a 406 m al 10 %, W = 8 m,
    la roca al norte (a la izquierda)."""

    def __init__(self, origin: np.ndarray | None = None) -> None:
        self.origin = np.zeros(2) if origin is None else np.asarray(origin, dtype=np.float64)
        points = np.array([(0.0, 0.0), (LENGTH, 0.0)]) + self.origin
        guide = guide_of(points, FLOOR, FLOOR + float(hand.GRADIENT) * LENGTH)
        curved = axis_mod.fit_curves(guide, flat_seat(points), profile(), margin_m=hand.MARGIN_M, layer=LAYER)
        axis = axis_mod.guide_axis(guide, curved, profile(), gradient_pct=10.0)
        self.band = axis_mod.band_of(axis, half_width_m=HALF, rocks=("left",))

    def grid(self, dx: float) -> object:
        """De ``x`` = −20 a 80 m y de ``y`` = −20 a 20 m (más el origen): los bordes de la banda caen en bordes de celda."""
        return grid_mod.Grid(float(self.origin[0]) - 20.0, float(self.origin[1]) + 20.0, dx, dx, int(round(100.0 / dx)),
                             int(round(40.0 / dx)))

    def points(self, grid: object) -> np.ndarray:
        xx, yy = grid.centers()
        return np.stack([xx - self.origin[0], yy - self.origin[1]], axis=-1)

    def run(self, grid: object, surface: np.ndarray, terrain: np.ndarray, mode: str = "widen") -> tuple[object, object]:
        cells = axis_mod.band_cells(self.band, grid)
        found = insert.insert(surface, grid, cells.level, rows=cells.rows, cols=cells.cols, mode=mode, height_m=H, tan_face=TAN,
                              berm_m=B, anchor_m=FLOOR, rings=cells.rings, terrain=terrain, hollow=cells.hollow)
        return cells, found

    def check(self, grid: object, surface: np.ndarray, terrain: np.ndarray, mode: str = "widen", **kwargs: object) -> tuple:
        cells, found = self.run(grid, surface, terrain, mode)
        options: dict = {"tolerance_m": TOLERANCE, "berm_m": B}
        options.update(kwargs)
        return report.check(self.band, cells, found, grid, start=surface, terrain=terrain, **options)

    def stretches(self, grid: object, support: np.ndarray, tolerance: float = TOLERANCE) -> tuple:
        cells = axis_mod.band_cells(self.band, grid)
        return report.fill_stretches(cells, grid, support, tolerance_m=tolerance, length_m=self.band.length_m)


def flat(grid: object, z: float) -> np.ndarray:
    return np.full(grid.shape, z)


class FillTest(unittest.TestCase):
    """RF-032-16, CE-032-04: la banda que sube sobre una berma llana, en terraplén desde donde pasa de la tolerancia."""

    def test_the_fill_stretch_of_ce_032_04(self) -> None:
        """RF-032-16, CE-032-04: en celdas de 1 y 0,5 m, un tramo en terraplén de 5 a 60 m (55 m, a ≤ una celda) con el volumen de toda la
        altura de esas celdas sobre la berma, ``8·0,1·(60² − 5²)/2`` = 1.430 m³ (a ≤ 0,1 %; aquí, exacto), y su lugar en la banda, a la mitad
        del tramo."""
        expected = hand.fill_wedge(hand.WIDTH_M, float(hand.GRADIENT), LENGTH, TOLERANCE)
        ramp = StraightRamp()
        for dx in (1.0, 0.5):
            grid = ramp.grid(dx)
            (found,) = ramp.stretches(grid, flat(grid, FLOOR))
            with self.subTest(celda=dx):
                self.assertAlmostEqual(found.start_m, expected.start_m, delta=dx)
                self.assertAlmostEqual(found.end_m, LENGTH, delta=dx)
                self.assertAlmostEqual(found.length_m, expected.length_m, delta=dx)
                self.assertLess(abs(found.volume_m3 / expected.volume_m3 - 1.0), PER_MIL)
                self.assertAlmostEqual(found.volume_m3, expected.volume_m3, delta=REL * expected.volume_m3)
                self.assertEqual(found.cells, int(round(expected.length_m * hand.WIDTH_M / dx ** 2)))
                self.assertAlmostEqual(found.place[0], (expected.start_m + LENGTH) / 2, delta=dx)
                self.assertLess(abs(found.place[1]), HALF)

    def test_far_from_the_origin(self) -> None:
        """RF-032-16, ADR-0005: a 4,4 Mm al norte, el mismo tramo, con su lugar en absolutas."""
        ramp = StraightRamp(FAR)
        grid = ramp.grid(1.0)
        (found,) = ramp.stretches(grid, flat(grid, FLOOR))
        self.assertAlmostEqual(found.volume_m3, 1430.0, delta=1e-6)
        self.assertAlmostEqual(found.place[0] - FAR[0], 32.5, delta=1.0)
        self.assertAlmostEqual(found.place[1], FAR[1], delta=HALF)

    def test_two_stretches(self) -> None:
        """RF-032-16: con un nervio de roca a 410 m de 20 a 30 m, dos tramos: de 5 a 20 m (``8·0,1·(20² − 5²)/2`` = 150 m³) y de 30 a 60 m
        (``8·0,1·(60² − 30²)/2`` = 1.080 m³)."""
        ramp = StraightRamp()
        grid = ramp.grid(0.5)
        x = ramp.points(grid)[..., 0]
        support = np.where((x > 20.0) & (x < 30.0), 410.0, FLOOR)
        first, second = ramp.stretches(grid, support)
        for found, (start, end) in ((first, (5.0, 20.0)), (second, (30.0, 60.0))):
            self.assertAlmostEqual(found.start_m, start, delta=REL)
            self.assertAlmostEqual(found.end_m, end, delta=REL)
        self.assertAlmostEqual(first.volume_m3, 150.0, delta=REL * 150.0)
        self.assertAlmostEqual(second.volume_m3, 1080.0, delta=REL * 1080.0)

    def test_within_the_tolerance_no_fill(self) -> None:
        """RF-032-16, D-8: la banda que no pasa del apoyo más la tolerancia no tiene terraplén; sin dato de apoyo, no se dice nada."""
        ramp = StraightRamp()
        grid = ramp.grid(1.0)
        self.assertEqual(ramp.stretches(grid, flat(grid, FLOOR), tolerance=6.5), ())
        self.assertEqual(ramp.stretches(grid, flat(grid, np.nan)), ())

    def test_the_support_of_each_mode(self) -> None:
        """RF-032-16, RF-032-11, §8 de la spec: en «ampliar» el apoyo es la corta sin rampa (el terreno por encima no cuenta); en «dentro»,
        el terreno de partida (lo que hay entre la corta y el terreno se deja: la rampa en un banco sin material que dejar va en
        terraplén)."""
        ramp = StraightRamp()
        grid = ramp.grid(1.0)
        widen = ramp.check(grid, flat(grid, FLOOR), flat(grid, 410.0))
        inside = ramp.check(grid, flat(grid, 395.0), flat(grid, FLOOR), mode="inside")
        under = ramp.check(grid, flat(grid, 395.0), flat(grid, 410.0), mode="inside")
        for findings in (widen, inside):
            (found,) = findings
            self.assertIs(found.kind, pit_model.FindingKind.RAMP_FILL)
            self.assertAlmostEqual(found.value, 1430.0, delta=1e-6)
            self.assertEqual((found.limit, found.unit, found.bench), (0.0, "m³", None))
            self.assertIn(NAME, found.detail)
            self.assertIn("55,00 m", found.detail)
        self.assertEqual(under, ())


class OutsideTest(unittest.TestCase):
    """RF-032-17, CE-032-04: la banda bajo un terreno llano a 410 m que sale del corte admitido o cruza un intocable o una zona sin rampa."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.ramp = StraightRamp()
        cls.grid = cls.ramp.grid(1.0)
        cls.x = cls.ramp.points(cls.grid)[..., 0]
        cls.ground = flat(cls.grid, 410.0)

    def rejected(self, **masks: object) -> object:
        with self.assertRaises(messages.DesignError) as caught:
            self.ramp.check(self.grid, self.ground, self.ground, **masks)
        return caught.exception

    def test_outside_the_admitted_cut(self) -> None:
        """RF-032-17, CE-032-04: cortada a 50 m por el corte admitido, 10 m, 80 m² y ``8·∫(410 − z)`` = 360 m³ de banda fuera, desde 50 m,
        con el lugar a la mitad (55, 0); y el texto, en los dos idiomas."""
        error = self.rejected(cut_allowed=self.x < hand.CE04_LIMIT_M)
        length, area, volume = hand.band_outside(hand.WIDTH_M, float(hand.GRADIENT), FLOOR, hand.CE04_TERRAIN_Z_M, hand.CE04_LIMIT_M, LENGTH)
        self.assertEqual(error.code, "des.pit_guide_band_outside")
        self.assertEqual(error.value, length)
        values = error.values
        self.assertEqual((values["station"], values["area"]), (hand.CE04_LIMIT_M, area))
        self.assertAlmostEqual(values["volume"], volume, delta=REL * volume)
        self.assertAlmostEqual(values["x"], 55.0, delta=1.0)
        self.assertLess(abs(values["y"]), HALF)
        self.assertEqual(values["profile"], NAME)
        self.assertIn("des.pitramp.", error.field)
        self.assertIn("360", messages.render(error.code, language="es", **values))
        self.assertIn("360", messages.render(error.code, language="en", **values))

    def test_across_an_untouchable_and_a_no_ramp_zone(self) -> None:
        """RF-032-17, RF-018-15: un intocable o una zona sin rampa de 20 a 25 m: 5 m, 40 m² y ``8·Σ(410 − z)`` = 310 m³; con los tres a la vez,
        manda el intocable, luego la zona sin rampa y luego el corte admitido."""
        across = (self.x > 20.0) & (self.x < 25.0)
        for name, code in (("untouchable", "des.pit_guide_band_untouchable"), ("noramp", "des.pit_guide_band_noramp")):
            error = self.rejected(**{name: across})
            with self.subTest(mascara=name):
                self.assertEqual(error.code, code)
                self.assertEqual((error.value, error.values["station"], error.values["area"]), (5.0, 20.0, 40.0))
                self.assertAlmostEqual(error.values["volume"], 310.0, delta=1e-9)
        all_three = {"cut_allowed": self.x < hand.CE04_LIMIT_M, "untouchable": across & (self.x > 22.0), "noramp": across}
        self.assertEqual(self.rejected(**all_three).code, "des.pit_guide_band_untouchable")
        self.assertEqual(self.rejected(cut_allowed=all_three["cut_allowed"], noramp=across).code, "des.pit_guide_band_noramp")

    def test_inside_everything_no_rejection(self) -> None:
        """RF-032-17: dentro del corte admitido, sin intocables ni zonas sin rampa que toque, no hay rechazo ni hallazgo."""
        nothing = np.zeros(self.grid.shape, dtype=bool)
        self.assertEqual(self.ramp.check(self.grid, self.ground, self.ground, cut_allowed=~nothing, untouchable=nothing, noramp=nothing), ())


def berm_wall(grid: object) -> np.ndarray:
    """La pared de prueba de la berma: el fondo a 400 m al sur de ``y`` = 0, una cara hasta 410 m en ``y`` = 2, **la berma de 5 m** a 410 m
    hasta ``y`` = 7, otra cara hasta 420 m en ``y`` = 9 y el terreno a 420 m: los bordes, en bordes de celda."""
    _x, y = grid.centers()
    return np.select([y < 0.0, y < 2.0, y < 7.0, y < 9.0], [FLOOR, FLOOR + 5.0 * y, 410.0, 410.0 + 5.0 * (y - 7.0)], 420.0)


def wall_grid(dx: float) -> object:
    return grid_mod.Grid(0.0, 20.0, dx, dx, int(round(100.0 / dx)), int(round(30.0 / dx)))


class NarrowBermTest(unittest.TestCase):
    """RF-032-18: la berma que la rampa deja más estrecha que la del perfil, donde la toca."""

    def narrow(self, grid: object, surface: np.ndarray, levels: np.ndarray, abscissa: np.ndarray) -> tuple:
        whole = (slice(0, grid.nrows), slice(0, grid.ncols))
        return report.narrow_berms(surface, grid, levels, abscissa, rows=whole[0], cols=whole[1], berms=((1, 410.0),), berm_m=B)

    def test_a_band_on_the_berm_leaves_two_metres(self) -> None:
        """RF-032-18: una banda horizontal de 3 m a 410 m sobre la berma, de 40 a 60 m, deja 2 m de berma a su lado: un hallazgo del banco 1
        con 2 m (a ≤ una celda) frente a los 5 m del perfil, en la berma junto a la banda; los extremos, donde la berma llega entera, no."""
        for dx in (1.0, 0.5):
            grid = wall_grid(dx)
            x, y = grid.centers()
            band = (x > 40.0) & (x < 60.0) & (y > 2.0) & (y < 5.0)
            surface = berm_wall(grid)
            (found,) = self.narrow(grid, surface, np.where(band, 410.0, np.nan), np.where(band, x - 40.0, np.nan))
            with self.subTest(celda=dx):
                self.assertEqual((found.bench, found.level_m), (1, 410.0))
                self.assertAlmostEqual(found.width_m, 2.0, delta=dx)
                self.assertGreater(found.place[0], 40.0 + B / 2 - dx)
                self.assertLess(found.place[0], 60.0 - B / 2 + dx)
                self.assertGreater(found.place[1], 5.0)
                self.assertLess(found.place[1], 7.0)

    def test_a_band_across_the_berm_is_not_a_finding(self) -> None:
        """RF-032-18, RF-032-10: una banda de 8 m que cruza la berma (sube al 10 % hacia el norte y está a 410 m en mitad de la berma) la
        parte en dos, y cada parte llega a ella con su ancho: ningún hallazgo."""
        for dx in (1.0, 0.5):
            grid = wall_grid(dx)
            x, y = grid.centers()
            band = (x > 40.0) & (x < 48.0)
            levels = np.where(band, 410.0 + 0.1 * (y - 4.5), np.nan)
            surface = np.where(band, levels, berm_wall(grid))
            with self.subTest(celda=dx):
                self.assertEqual(self.narrow(grid, surface, levels, np.where(band, y + 10.0, np.nan)), ())

    def test_untouched_or_far_berms_are_not_findings(self) -> None:
        """RF-032-18: la berma que la banda no toca no se mide (aunque sea estrecha: no es de la rampa) y una cota sin berma, tampoco."""
        grid = wall_grid(0.5)
        x, y = grid.centers()
        band = (x > 40.0) & (x < 60.0) & (y > -8.0) & (y < -4.0)
        surface = berm_wall(grid)
        levels = np.where(band, FLOOR, np.nan)
        self.assertEqual(self.narrow(grid, surface, levels, np.where(band, x, np.nan)), ())
        whole = (slice(0, grid.nrows), slice(0, grid.ncols))
        self.assertEqual(report.narrow_berms(surface, grid, levels, levels, rows=whole[0], cols=whole[1], berms=((3, 437.0),), berm_m=B), ())

    def test_a_ramp_inserted_across_the_berm(self) -> None:
        """RF-032-18, RF-032-10: en la pared de dos bancos de las pruebas de la inserción (berma de 410 m de 5 m), una banda recta de 8 m que
        sube al 10 % de 405 a 413 m (cruza 410 m a 50 m), insertada en «ampliar» en celdas de 1 y 0,5 m: con su borde del hueco en la
        cresta del primer banco, la berma retranqueada entronca con su ancho y no hay hallazgo (la punta de berma que la acompaña después
        del cruce, junto a la banda ya por encima, no es el entronque); desplazada 2 m hacia la roca, deja 2 m de la berma de la pared en el
        entronque: el hallazgo, con 2 m a ≤ una celda."""
        wall = hand.StraightWall(benches=2)
        crest = H / TAN
        for dx in (1.0, 0.5):
            grid = grid_mod.Grid(-30.0, 50.0, dx, dx, int(round(140.0 / dx)), int(round(80.0 / dx)))
            x, y = grid.centers()
            surface = wall.surface(np.stack([x, y], axis=-1))
            whole = (slice(0, grid.nrows), slice(0, grid.ncols))
            for shift, expected in ((0.0, None), (2.0, 2.0)):
                band = (x > 0.0) & (x < 80.0) & (y > crest + shift) & (y < crest + shift + hand.WIDTH_M)
                levels = np.where(band, 405.0 + float(hand.GRADIENT) * x, np.nan)
                found = insert.insert(surface, grid, levels, rows=whole[0], cols=whole[1], mode="widen", height_m=H, tan_face=TAN,
                                      berm_m=B, anchor_m=FLOOR)
                narrow = report.narrow_berms(found.surface, grid, levels, np.where(band, x, np.nan), rows=whole[0], cols=whole[1],
                                             berms=((1, 410.0),), berm_m=B)
                with self.subTest(celda=dx, desplazada=shift):
                    if expected is None:
                        self.assertEqual(narrow, ())
                    else:
                        (item,) = narrow
                        self.assertAlmostEqual(item.width_m, expected, delta=dx)
                        self.assertAlmostEqual(item.place[0], 50.0, delta=B / 2)


class CheckTest(unittest.TestCase):
    """``check``: primero el rechazo; después los hallazgos (terraplén y berma estrecha) en el orden de la 018, sin tocar las entradas."""

    def test_fill_and_narrow_berm_findings(self) -> None:
        """RF-032-16, RF-032-18: la banda de CE-032-04 arranca en una berma de 400 m que, al norte de la banda, solo tiene 2 m hasta una cara
        (de 0 a 60 m, entre caras a 410 m): el hallazgo de la berma en el entronque (banco 1, 2 m frente a 5, junto al arranque) y el del
        terraplén (1.430 m³), en ese orden; las entradas, sin tocar."""
        ramp = StraightRamp()
        grid = ramp.grid(0.5)
        points = ramp.points(grid)
        x, y = points[..., 0], points[..., 1]
        walled = (y > HALF) & ((x < 0.0) | (x > LENGTH))
        surface = np.where(walled, 410.0, np.select([y < 6.0, y < 8.0], [FLOOR, FLOOR + 5.0 * (y - 6.0)], 410.0))
        terrain = flat(grid, 410.0)
        before = (surface.copy(), terrain.copy())
        berm, fill = ramp.check(grid, surface, terrain, berms=((1, FLOOR),))
        self.assertIs(berm.kind, pit_model.FindingKind.BERM_WIDTH)
        self.assertEqual((berm.bench, berm.limit, berm.unit), (1, B, "m"))
        self.assertAlmostEqual(berm.value, 2.0, delta=0.5)
        self.assertLess(berm.place[0], B)
        self.assertGreater(berm.place[1], HALF)
        self.assertIn(NAME, berm.detail)
        self.assertIs(fill.kind, pit_model.FindingKind.RAMP_FILL)
        self.assertAlmostEqual(fill.value, 1430.0, delta=1e-6)
        self.assertTrue(np.array_equal(surface, before[0]) and np.array_equal(terrain, before[1]))

    def test_the_rejection_comes_first(self) -> None:
        """RF-032-17: con terraplén y fuera del corte admitido a la vez, el rechazo (no se registra nada)."""
        ramp = StraightRamp()
        grid = ramp.grid(1.0)
        x = ramp.points(grid)[..., 0]
        with self.assertRaises(messages.DesignError):
            ramp.check(grid, flat(grid, FLOOR), flat(grid, 410.0), cut_allowed=x < 50.0)

    def test_the_finding_kind_and_the_tolerance(self) -> None:
        """RF-032-16, D-8: el tipo de hallazgo nuevo en su lista cerrada, con su unidad, y la tolerancia por defecto de la HIPÓTESIS."""
        self.assertEqual(pit_model.FindingKind("ramp_fill"), pit_model.FindingKind.RAMP_FILL)
        self.assertEqual(pit_model.FINDING_UNITS[pit_model.FindingKind.RAMP_FILL], "m³")
        self.assertEqual(report.FILL_TOLERANCE_M, 0.5)

    def test_wrong_inputs(self) -> None:
        """Errores del programa: una máscara o una superficie que no son de la rejilla, una tolerancia negativa o una berma no positiva."""
        ramp = StraightRamp()
        grid = ramp.grid(1.0)
        ground = flat(grid, FLOOR)
        for kwargs in ({"cut_allowed": np.ones((3, 3), dtype=bool)}, {"tolerance_m": -0.1}, {"berm_m": 0.0}):
            with self.subTest(**{key: str(value)[:12] for key, value in kwargs.items()}), self.assertRaises(ValueError):
                ramp.check(grid, ground, ground, **kwargs)
        cells, found = ramp.run(grid, ground, ground)
        with self.assertRaises(ValueError):
            report.check(ramp.band, cells, found, grid, start=ground[:-1], terrain=ground, tolerance_m=TOLERANCE, berm_m=B)


if __name__ == "__main__":
    unittest.main()
