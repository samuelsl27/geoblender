# SPDX-License-Identifier: GPL-3.0-or-later
"""Las cifras de la rampa por guía (spec 032, T13; HU-032-4; RF-032-19, RF-032-20; CE-032-03 y 05; plan 032 §5.4 A10, §5.8 2, H-7).

- **Las cifras y su ámbito** (RF-032-19, 20): las 17 de ``provenance.PIT_GUIDE_FIGURES``, CALCULADO con su unidad y el ámbito
  ``{"pit": PIT-nnn, "ramp": código}``, declaradas por la operación de la corta.
- **El reparto por bancos** (RF-032-20), exacto en celdas hechas a mano: el desmonte de más (lo que baja la inserción, la banda incluida),
  lo que se deja («dentro», hasta el terreno), el caballón rebajado y el terraplén (**todo** lo que la banda pasa de su apoyo, sin la
  tolerancia de D-8, que es solo para el hallazgo: así las cifras suman el volumen de la corta), cada uno repartido en las rodajas
  ``[z₀ + k·h, z₀ + (k + 1)·h)`` con ``pit_surface.bench_volumes``.
- **De principio a fin** (guía → asiento → eje → banda → celdas → inserción → cifras) en la pared de un banco: el rellano y el apartadero de
  CE-032-03 («ampliar»; el retranqueo de la coronación, ``W + margen`` = 8,5 m y, con el apartadero, 12,5 m) y la rampa «dentro» de CE-032-05
  (nada de desmonte ni de retranqueo); las sumas por banco, el total a ≤ 10⁻⁹; el reparto de la 011 (``reserves.kernel``) las reproduce a ≤ el
  volumen de media celda por la altura del banco (H-7; medido: 10⁻¹¹ relativo) y la corta con la rampa, por banco, es la de antes más el
  desmonte de más menos lo dejado más el caballón (≤ 10⁻⁹).

Las cifras de CE-032-01 a 05 frente al oráculo a mano, en ``tests/referencia/des/test_ref_pit_guide.py``. Valores de prueba, inventados.
"""

from __future__ import annotations

import math
import unittest
from fractions import Fraction

import numpy as np

from tests.support import pit_guide_hand as hand
from tests.support.package import import_geoblender
from tests.unit.design.test_pit_guide_band import CODE, HALF, LAYER, NAME, Landing, Turnout, guide_of, profile

report = import_geoblender("design.pit_guide_report")
insert = import_geoblender("design.pit_guide_insert")
axis_mod = import_geoblender("design.pit_guide_axis")
provenance = import_geoblender("design.provenance")
pit_surface = import_geoblender("design.pit_surface")
grid_mod = import_geoblender("gis.grid")
kernel = import_geoblender("reserves.kernel")
slices = import_geoblender("reserves.slices")

H, TAN, B, FLOOR = hand.HEIGHT_M, hand.TAN_FACE, hand.BERM_M, hand.FLOOR_Z_M
WALL = hand.CE03_BENCH_WALL
REL = 1e-9
KEYS = ["des.pit_guide_axis_m", "des.pit_guide_ramp_m", "des.pit_guide_landings_m", "des.pit_guide_z_start_m", "des.pit_guide_z_end_m",
        "des.pit_guide_gradient_mean_pct", "des.pit_guide_gradient_max_pct", "des.pit_guide_radius_min_m", "des.pit_guide_switchbacks",
        "des.pit_guide_landings", "des.pit_guide_turnouts", "des.pit_guide_deviation_m", "des.pit_guide_setback_m", "des.pit_guide_cut_m3",
        "des.pit_guide_left_m3", "des.pit_guide_hump_m3", "des.pit_guide_fill_m3"]
KINDS = ("cut", "left", "hump", "fill")


def synthetic(mode: str, start: list[float], after: list[float], terrain: list[float], *, band: list[bool], hump_top: list[float],
              left_m3: float = 0.0) -> tuple[object, object, np.ndarray, np.ndarray]:
    """Una inserción hecha a mano en una fila de celdas de 1 m (``Inserted`` directo): la superficie de partida ``start``, la de después
    ``after``, el terreno, la banda y, donde el caballón baja, la cota de la que baja (``NaN`` en las demás)."""
    grid = grid_mod.Grid(0.0, 1.0, 1.0, 1.0, len(start), 1)
    before = np.array([start], dtype=np.float64)
    surface = np.array([after], dtype=np.float64)
    top = np.array([hump_top], dtype=np.float64)
    hump = np.isfinite(top)
    mask = np.array([band])
    placed = np.where(hump, top, surface)
    found = insert.Inserted(surface, slice(0, 1), slice(0, len(start)), mask, ~mask & (placed < before), mask & (surface > before),
                            (placed > before) if mode == "inside" else np.zeros_like(mask), mode, 10.0, left_m3, hump, top,
                            float(np.nansum(top - surface)))
    return found, grid, before, np.array([terrain], dtype=np.float64)


def by_foot(volumes: object) -> dict[float, tuple[float, float, float, float]]:
    return {item.foot_m: tuple(getattr(item, f"{kind}_m3") for kind in KINDS) for item in volumes.benches}


class Landing1Bench:
    """CE-032-03 de principio a fin (como ``engine_landing_axis`` de la referencia): en la pared de un banco (roca al norte, terreno a
    410 m), una guía recta hacia el este a 7 m del pie, de 400 a 409 m al 10 % con un rellano de 20 m a 405 m, «ampliar», W = 8 m, margen
    0,5 m; con el apartadero de 15 × 4 m 2,5 m después del comienzo del rellano, si se pide."""

    def __init__(self, dx: float, *, turnout: bool) -> None:
        guide = guide_of(((0.0, 7.0), (130.0, 7.0)), FLOOR, 409.0)
        landings = (Landing(20.0, level=405.0),)
        provisional = axis_mod.level_line(FLOOR, 409.0, 10.0, landings=landings, ramp=NAME, code=CODE, place=lambda s: (0.0, 0.0))
        self.seat = axis_mod.seat(guide, WALL.surface, gradient_pct=10.0, deviation_m=3.0, margin_m=hand.MARGIN_M, half_width_m=HALF,
                                  mode="widen", station_m=hand.STATION_M, levels=provisional.at)
        curved = axis_mod.fit_curves(guide, self.seat, profile(), margin_m=hand.MARGIN_M, layer=LAYER)
        self.axis = axis_mod.guide_axis(guide, curved, profile(), gradient_pct=10.0, landings=landings)
        begin = float(hand.CE03_GRADE.crossings([Fraction(405)])[0])
        turnouts = (Turnout(hand.CE03_TURNOUT_LENGTH_M, hand.CE03_TURNOUT_WIDTH_M, station=begin + hand.CE03_TURNOUT_FROM_M),) if turnout else ()
        self.band = axis_mod.band_of(self.axis, half_width_m=HALF, rocks=self.seat.rocks, turnouts=turnouts)
        self.grid = grid_mod.Grid(-20.0, 40.0, dx, dx, int(round(170.0 / dx)), int(round(60.0 / dx)))
        xx, yy = self.grid.centers()
        self.start = WALL.surface(np.stack([xx, yy], axis=-1))
        self.terrain = np.full(self.grid.shape, WALL.terrain_z)
        cells = axis_mod.band_cells(self.band, self.grid)
        self.inserted = insert.insert(self.start, self.grid, cells.level, rows=cells.rows, cols=cells.cols, mode="widen", height_m=H,
                                      tan_face=TAN, berm_m=B, anchor_m=FLOOR, rings=cells.rings, terrain=self.terrain, hollow=cells.hollow)

    def figures(self) -> object:
        return report.figures("PIT-001", self.axis, self.band, self.inserted, self.grid, deviation_m=self.seat.deviation_m,
                              start=self.start, terrain=self.terrain, anchor_m=FLOOR, height_m=H)


class Inside1Bench:
    """CE-032-05 de principio a fin: la misma pared, una guía recta hacia el este a lo largo de la cual el eje sube de 400 a 408 m al 10 %
    (80 m de eje: la guía mide ``80/q``, más 1 mm: el asiento converge a 1 mm y el eje tiene que llegar a la tope), «dentro», con el margen de
    0,5 m hacia el hueco (DIFF-032b; la cara general de un solo banco es la pared misma)."""

    def __init__(self, dx: float) -> None:
        guide = guide_of(((0.0, 0.0), ((80.0 + 1e-3) / hand.DRIFT_Q, 0.0)), FLOOR, 408.0)
        self.seat = axis_mod.seat(guide, WALL.surface, gradient_pct=10.0, deviation_m=5.0, margin_m=hand.CE05_MARGIN_M, half_width_m=HALF,
                                  mode="inside", station_m=hand.STATION_M)
        curved = axis_mod.fit_curves(guide, self.seat, profile(), margin_m=hand.MARGIN_M, layer=LAYER)
        self.axis = axis_mod.guide_axis(guide, curved, profile(), gradient_pct=10.0)
        self.band = axis_mod.band_of(self.axis, half_width_m=HALF, rocks=self.seat.rocks)
        self.grid = grid_mod.Grid(-30.0, 20.0, dx, dx, int(round(150.0 / dx)), int(round(50.0 / dx)))
        xx, yy = self.grid.centers()
        self.start = WALL.surface(np.stack([xx, yy], axis=-1))
        self.terrain = np.full(self.grid.shape, WALL.terrain_z)
        cells = axis_mod.band_cells(self.band, self.grid)
        self.inserted = insert.insert(self.start, self.grid, cells.level, rows=cells.rows, cols=cells.cols, mode="inside", height_m=H,
                                      tan_face=TAN, berm_m=B, anchor_m=FLOOR, rings=cells.rings, terrain=self.terrain, hollow=cells.hollow)

    def figures(self) -> object:
        return report.figures("PIT-001", self.axis, self.band, self.inserted, self.grid, deviation_m=self.seat.deviation_m,
                              start=self.start, terrain=self.terrain, anchor_m=FLOOR, height_m=H)


class DeclaredTest(unittest.TestCase):
    """RF-032-19, RF-032-20: las cifras nuevas en su lista cerrada, con su unidad y su ámbito."""

    def test_the_figures_and_their_units(self) -> None:
        self.assertEqual([figure.key for figure in provenance.PIT_GUIDE_FIGURES], KEYS)
        units = {figure.key: figure.unit for figure in provenance.PIT_GUIDE_FIGURES}
        self.assertEqual((units["des.pit_guide_axis_m"], units["des.pit_guide_gradient_max_pct"], units["des.pit_guide_switchbacks"],
                          units["des.pit_guide_cut_m3"]), ("m", "%", "-", "m3"))
        self.assertEqual({figure.key for figure in provenance.PIT_GUIDE_FIGURES if figure.allow_negative},
                         {"des.pit_guide_z_start_m", "des.pit_guide_z_end_m"})
        for figure in provenance.PIT_GUIDE_FIGURES:
            self.assertNotIn("grade", figure.key.replace("gradient", ""))
        pit = provenance.OPERATION_TYPES_BY_NAME[provenance.PIT]
        self.assertTrue(set(provenance.PIT_GUIDE_FIGURES) <= set(pit.figures))
        self.assertEqual(report.FIGURE_KEYS, tuple(KEYS))

    def test_the_builder_gives_the_scope_of_the_pit_and_the_ramp(self) -> None:
        values: dict[str, float | None] = dict.fromkeys(KEYS, 1.0)
        values.update({"des.pit_guide_switchbacks": 2, "des.pit_guide_z_start_m": -3.0, "des.pit_guide_radius_min_m": None})
        found = provenance.pit_guide_figures("PIT-001", "rampa_1", values)
        self.assertEqual(len(found), len(KEYS) - 1)
        self.assertEqual({spec.key for spec in found}, set(KEYS) - {"des.pit_guide_radius_min_m"})
        for spec in found:
            self.assertEqual(spec.scope, {"pit": "PIT-001", "ramp": "rampa_1"})
        self.assertEqual(provenance.pit_guide_figure_scope("PIT-001", "rampa_1"), {"pit": "PIT-001", "ramp": "rampa_1"})
        for bad in ({**values, "des.pit_cut_m3": 1.0}, {key: value for key, value in values.items() if key != "des.pit_guide_cut_m3"},
                    {**values, "des.pit_guide_cut_m3": -1.0}, {**values, "des.pit_guide_turnouts": 1.5}):
            with self.subTest(valores=sorted(set(bad) ^ set(values))), self.assertRaises(ValueError):
                provenance.pit_guide_figures("PIT-001", "rampa_1", bad)
        for pit, ramp in (("PLT-001", "rampa_1"), ("PIT-001", "Rampa 1")):
            with self.subTest(pit=pit, ramp=ramp), self.assertRaises(ValueError):
                provenance.pit_guide_figure_scope(pit, ramp)


class SplitTest(unittest.TestCase):
    """RF-032-20: el reparto por bancos, exacto en celdas hechas a mano (h = 10 m, ancla 400 m, celdas de 1 m²)."""

    def test_widen(self) -> None:
        """«Ampliar»: una celda que baja de 415 a 402 m (8 y 5 m³ de desmonte en los bancos de 400 y 410 m), una de la banda que sube de 403
        a 408 m (5 m³ de terraplén), una del caballón (de 418 a 416 m, desmonte, y de 416 a 409 m, caballón: 1 y 6 m³), una que no cambia, una
        de la banda que sube 0,25 m (menos que la tolerancia de D-8, que no es hallazgo, pero terraplén: 0,25 m³) y una sin dato."""
        found, grid, start, terrain = synthetic("widen", [415.0, 403.0, 418.0, 430.0, 404.0, math.nan], [402.0, 408.0, 409.0, 430.0, 404.25, math.nan],
                                                [460.0] * 6, band=[False, True, False, False, True, False],
                                                hump_top=[math.nan, math.nan, 416.0, math.nan, math.nan, math.nan])
        volumes = report.ramp_volumes(found, grid, start=start, terrain=terrain, anchor_m=FLOOR, height_m=H)
        self.assertEqual(by_foot(volumes), {400.0: (8.0, 0.0, 1.0, 5.25), 410.0: (7.0, 0.0, 6.0, 0.0)})
        self.assertEqual([(item.foot_m, item.crest_m) for item in volumes.benches], [(400.0, 410.0), (410.0, 420.0)])
        self.assertEqual((volumes.cut_m3, volumes.left_m3, volumes.hump_m3, volumes.fill_m3), (15.0, 0.0, 7.0, 5.25))

    def test_the_fill_under_the_tolerance_counts_and_the_figures_add_up_to_the_pit(self) -> None:
        """Regresión de RF-032-20 (y RF-032-16): el terraplén de las cifras es **todo** el que la superficie sube sobre su apoyo, también el que queda
        por debajo de la tolerancia de D-8 (que no da hallazgo), de modo que la corta con la rampa es, banco a banco, la de sin ella más el desmonte de
        más y el caballón menos lo dejado y el terraplén (≤ 10⁻⁹). Antes, el terraplén bajo la tolerancia subía la superficie y no entraba en la cifra:
        aquí, 0,25 m³ que faltaban."""
        found, grid, start, terrain = synthetic("widen", [415.0, 403.0, 418.0, 404.0], [402.0, 408.0, 409.0, 404.25], [460.0] * 4,
                                                band=[False, True, False, True], hump_top=[math.nan, math.nan, 416.0, math.nan])
        volumes = report.ramp_volumes(found, grid, start=start, terrain=terrain, anchor_m=FLOOR, height_m=H)
        self.assertEqual(volumes.fill_m3, 5.25)
        before = dict(zip(*pit_surface.bench_volumes(terrain, start, grid.cell_area, FLOOR, H), strict=False))
        after = dict(zip(*pit_surface.bench_volumes(terrain, found.surface, grid.cell_area, FLOOR, H), strict=False))
        for item in volumes.benches:
            expected = before[item.foot_m] + item.cut_m3 + item.hump_m3 - item.left_m3 - item.fill_m3
            self.assertAlmostEqual(after[item.foot_m], expected, delta=REL * expected)
        total = math.fsum(after.values())
        self.assertAlmostEqual(total, math.fsum(before.values()) + volumes.cut_m3 + volumes.hump_m3 - volumes.left_m3 - volumes.fill_m3, delta=REL * total)

    def test_inside(self) -> None:
        """«Dentro»: una celda que sube de 402 a 413 m (se deja 8 y 3 m³), una de la banda a 418 m sobre 405 m con el terreno a 415 m (se
        dejan 5 y 5 m³ y 3 m³ de terraplén sobre el terreno), una del caballón (sube de 412 a 414 m y baja a 411 m: 2 m³ dejados y 3 m³ de
        caballón) y una que no cambia."""
        found, grid, start, terrain = synthetic("inside", [402.0, 405.0, 412.0, 430.0], [413.0, 418.0, 411.0, 430.0], [415.0, 415.0, 415.0, 430.0],
                                                band=[False, True, False, False], hump_top=[math.nan, math.nan, 414.0, math.nan], left_m3=23.0)
        volumes = report.ramp_volumes(found, grid, start=start, terrain=terrain, anchor_m=FLOOR, height_m=H)
        self.assertEqual(by_foot(volumes), {400.0: (0.0, 13.0, 0.0, 0.0), 410.0: (0.0, 10.0, 3.0, 3.0)})
        self.assertEqual((volumes.cut_m3, volumes.left_m3, volumes.hump_m3, volumes.fill_m3), (0.0, 23.0, 3.0, 3.0))

    def test_nothing_moves(self) -> None:
        found, grid, start, terrain = synthetic("widen", [415.0, 403.0], [415.0, 403.0], [460.0, 460.0], band=[False, True],
                                                hump_top=[math.nan, math.nan])
        volumes = report.ramp_volumes(found, grid, start=start, terrain=terrain, anchor_m=FLOOR, height_m=H)
        self.assertEqual((volumes.benches, volumes.cut_m3, volumes.fill_m3), ((), 0.0, 0.0))
        self.assertEqual(report.crown_setback_m(found, grid, start=start, terrain=terrain), 0.0)

    def test_rejects(self) -> None:
        found, grid, start, terrain = synthetic("widen", [415.0], [402.0], [460.0], band=[False], hump_top=[math.nan])
        for options in ({"start": np.zeros((2, 2))}, {"anchor_m": math.inf}, {"height_m": 0.0}):
            arguments = {"start": start, "terrain": terrain, "anchor_m": FLOOR, "height_m": H, **options}
            with self.subTest(opciones=sorted(options)), self.assertRaises(ValueError):
                report.ramp_volumes(found, grid, **arguments)


class LandingTest(unittest.TestCase):
    """RF-032-19, RF-032-20, CE-032-03: el rellano y el apartadero de principio a fin, en celdas de 1 y 0,5 m."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = {(dx, turnout): Landing1Bench(dx, turnout=turnout) for dx in (1.0, 0.5) for turnout in (False, True)}

    def test_the_figures_of_the_axis(self) -> None:
        """RF-032-19: el eje, la rampa (90 m con pendiente) y el rellano (20 m, uno), las cotas de arranque y de llegada (400 y 409 m), la
        pendiente media (la de la 017 sobre todo el eje) y la máxima (10 %), el radio mínimo (las curvas de R = 30 m donde el eje en planta
        cambia de rumbo al empezar y acabar el rellano), sin revueltas, el apartadero y el
        desvío real del asiento; el ámbito, la corta y la rampa."""
        for (dx, turnout), case in self.cases.items():
            with self.subTest(celda=dx, apartadero=turnout):
                found = case.figures()
                values = found.values
                self.assertEqual(list(values), KEYS)
                grade = hand.CE03_GRADE
                self.assertAlmostEqual(values["des.pit_guide_axis_m"], case.axis.length_m, delta=REL)
                self.assertAlmostEqual(values["des.pit_guide_ramp_m"], float(grade.ramp_m), delta=1e-9)
                self.assertAlmostEqual(values["des.pit_guide_landings_m"], float(grade.landings_m), delta=1e-9)
                self.assertEqual((values["des.pit_guide_z_start_m"], values["des.pit_guide_z_end_m"]), (400.0, 409.0))
                self.assertAlmostEqual(values["des.pit_guide_gradient_max_pct"], 10.0, delta=1e-9)
                self.assertEqual(values["des.pit_guide_gradient_mean_pct"], case.axis.mean_gradient_pct)
                self.assertEqual(values["des.pit_guide_radius_min_m"], 30.0)  # las curvas de R del perfil donde la rasante cambia de pendiente
                self.assertEqual((values["des.pit_guide_switchbacks"], values["des.pit_guide_landings"], values["des.pit_guide_turnouts"]),
                                 (0, 1, int(turnout)))
                self.assertEqual(values["des.pit_guide_deviation_m"], case.seat.deviation_m)
                self.assertEqual([spec.key for spec in found.specs], [key for key in KEYS if values[key] is not None])
                for spec in found.specs:
                    self.assertEqual(spec.scope, {"pit": "PIT-001", "ramp": CODE})

    def test_the_setback_of_the_crown(self) -> None:
        """RF-032-19: el retranqueo máximo de la coronación es ``W + margen`` = 8,5 m (cada banco de encima retrocede eso) y, junto al
        apartadero, 4 m más: 12,5 m; a ≤ una celda (la coronación de la rejilla está entre dos centros de celda)."""
        for (dx, turnout), case in self.cases.items():
            with self.subTest(celda=dx, apartadero=turnout):
                expected = hand.WIDTH_M + hand.MARGIN_M + (hand.CE03_TURNOUT_WIDTH_M if turnout else 0.0)
                self.assertAlmostEqual(case.figures().values["des.pit_guide_setback_m"], expected, delta=dx)

    def test_the_benches_sum_the_total(self) -> None:
        """RF-032-20: cada volumen por banco suma el de la rampa (≤ 10⁻⁹) y cada total es la suma de celdas de lo que la inserción baja
        (la banda incluida), del caballón (``Inserted.hump_m3``) y de lo que se deja (``Inserted.left_m3``: nada en «ampliar»), sin terraplén."""
        for (dx, turnout), case in self.cases.items():
            with self.subTest(celda=dx, apartadero=turnout):
                found = case.figures()
                for kind in KINDS:
                    total = found.values[f"des.pit_guide_{kind}_m3"]
                    self.assertAlmostEqual(math.fsum(getattr(item, f"{kind}_m3") for item in found.benches), total, delta=REL * max(total, 1.0))
                rows, cols = case.inserted.rows, case.inserted.cols
                lowered = case.start[rows, cols] - case.inserted.surface[rows, cols]
                cut = float(np.sum(np.where(lowered > 0.0, lowered, 0.0))) * case.grid.cell_area
                self.assertAlmostEqual(found.values["des.pit_guide_cut_m3"], cut, delta=REL * cut)
                self.assertEqual((found.values["des.pit_guide_left_m3"], found.values["des.pit_guide_fill_m3"]), (0.0, 0.0))
                self.assertEqual(found.values["des.pit_guide_hump_m3"], 0.0)
                self.assertEqual([item.foot_m for item in found.benches], [400.0])

    def test_the_pit_with_the_ramp(self) -> None:
        """RF-032-20: el volumen de la corta con la rampa por banco (el de la 018, ``bench_volumes`` entre el terreno y la superficie) es el
        de la corta sin ella más el desmonte de más menos lo dejado más el caballón, banco a banco (≤ 10⁻⁹)."""
        for (dx, turnout), case in self.cases.items():
            with self.subTest(celda=dx, apartadero=turnout):
                found = case.figures()
                area = case.grid.cell_area
                before = dict(zip(*pit_surface.bench_volumes(case.terrain, case.start, area, FLOOR, H), strict=False))
                after = dict(zip(*pit_surface.bench_volumes(case.terrain, case.inserted.surface, area, FLOOR, H), strict=False))
                for item in found.benches:
                    expected = before[item.foot_m] + item.cut_m3 - item.left_m3 + item.hump_m3
                    self.assertAlmostEqual(after[item.foot_m], expected, delta=REL * expected)

    def test_the_011_reproduces_the_benches(self) -> None:
        """RF-032-20, H-7: el reparto de la 011 (``reserves.kernel`` con las rodajas de altura y ancla de la corta) de lo que baja la
        inserción da, banco a banco, el desmonte de más de las cifras a ≤ el volumen de media celda por la altura del banco (medido: ≤ 10⁻⁹
        relativo, la misma fórmula)."""
        for (dx, turnout), case in self.cases.items():
            with self.subTest(celda=dx, apartadero=turnout):
                found = case.figures()
                rows, cols = case.inserted.rows, case.inserted.cols
                window = grid_mod.Grid(case.grid.west + cols.start * dx, case.grid.north - rows.start * dx, dx, dx, cols.stop - cols.start,
                                       rows.stop - rows.start)
                accumulators = kernel.Accumulators(window, slices=slices.Slices(H, FLOOR, None))
                kernel.band_step(accumulators, kernel.BandValues(0, case.start[rows, cols], np.array(case.inserted.surface[rows, cols])))
                result = accumulators.result()
                by_level = dict(zip(result.bounds[:-1].tolist(), result.slice_cut_m3[kernel.ALL].tolist(), strict=True))
                for item in found.benches:
                    self.assertLess(abs(by_level[item.foot_m] - item.cut_m3), dx * dx / 2.0 * H)
                    self.assertAlmostEqual(by_level[item.foot_m], item.cut_m3, delta=REL * item.cut_m3)


class InsideFiguresTest(unittest.TestCase):
    """RF-032-19, RF-032-20, CE-032-05: la rampa «dentro» de principio a fin, en celdas de 1 y 0,5 m."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = {dx: Inside1Bench(dx) for dx in (1.0, 0.5)}

    def test_nothing_is_cut_and_the_crown_stays(self) -> None:
        """RF-032-11, RF-032-19, RF-032-20: ni desmonte de más ni retranqueo de la coronación; lo dejado es el de la inserción
        (``Inserted.left_m3``, ≤ 10⁻⁹), todo en el banco de 400 m; la rampa, 80 m de 400 a 408 m, sin terraplén."""
        for dx, case in self.cases.items():
            with self.subTest(celda=dx):
                values = case.figures().values
                self.assertEqual((values["des.pit_guide_cut_m3"], values["des.pit_guide_setback_m"], values["des.pit_guide_fill_m3"]),
                                 (0.0, 0.0, 0.0))
                self.assertAlmostEqual(values["des.pit_guide_left_m3"], case.inserted.left_m3, delta=REL * case.inserted.left_m3)
                self.assertAlmostEqual(values["des.pit_guide_axis_m"], 80.0, delta=2e-3)
                self.assertAlmostEqual(values["des.pit_guide_ramp_m"], 80.0, delta=1e-9)
                self.assertEqual((values["des.pit_guide_z_start_m"], values["des.pit_guide_landings"]), (400.0, 0))
                self.assertAlmostEqual(values["des.pit_guide_z_end_m"], 408.0, delta=1e-9)


if __name__ == "__main__":
    unittest.main()
