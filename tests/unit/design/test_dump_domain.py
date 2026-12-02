# SPDX-License-Identifier: GPL-3.0-or-later
"""El dominio del destino del estéril: el perímetro a celdas, el derrame, las semillas del pie, la validación y los topes (spec 031, T05; HU-031-1; RF-031-01, 02, 06, 07; plan 031 §5.3.1 y §5.4 A1).

Sin proyecto y con mallas de ≤ 120 × 120 celdas (``tests.support.dump_data``). Los oráculos son de **otra manera** que el código: el perímetro, el derrame y las semillas, por fuerza bruta
(la distancia de cada centro de celda al rectángulo) y por cuentas a mano (la balsa «sin relleno» y el intocable dentro del perímetro de 200 m: 1.736 semillas en una ventana de 106 × 106
celdas); el solape de dos derrames, celda a celda y a mano (124 celdas de 4 m²). Las coordenadas son absolutas, de un norte de 4,4 Mm, para que un float32 se notara.

Cubre: RF-031-01 (el perímetro con el centro de la celda dentro, el derrame con el disco exacto y la ventana de la caja más el derrame más tres celdas), RF-031-02 (cada rechazo con la capa, el
destino, el campo y el valor, sin elegir un valor por la persona; el solape de dos perímetros, que se rechaza, y el de dos derrames, que solo avisa, H-13), RF-031-06 (los topes de área, de volumen y de
relleno fuera del perímetro, con el destino, la cifra, el tope y el lugar, y la confirmación) y RF-031-07 (lo que las máscaras de la 012 quitan al relleno: las semillas del pie incluyen el
intocable y la balsa de dentro, a la cota del apoyo).
"""

from __future__ import annotations

import unittest
from collections.abc import Sequence
from typing import Any

import numpy as np

from tests.support import dump_data as dd
from tests.support.package import import_geoblender

domain = import_geoblender("design.dump_domain")
model = import_geoblender("design.dump_model")
params = import_geoblender("design.params")
messages = import_geoblender("design.messages")
design_model = import_geoblender("design.model")
grid_mod = import_geoblender("gis.grid")

ABS = np.array([500000.0, 4400000.0])
"""El origen absoluto de los datos locales de ``dump_data`` (un norte de 4,4 Mm: un float32 lo redondearía a 0,5 m)."""
LAYER = "perimetros"


def make_grid(rows: int = dd.FLAT_ROWS, cols: int = dd.FLAT_COLS) -> Any:
    return grid_mod.Grid(ABS[0], ABS[1] + rows * dd.CELL_M, dd.CELL_M, dd.CELL_M, cols, rows)


def make_profile(code: str = "expl") -> Any:
    return design_model.BenchProfile(code, "PERFIL_ESCOMBRERA", dd.PROFILE.h_m, dd.PROFILE.face_deg, dd.PROFILE.berm_m, dd.PROFILE.anchor_m)


def make_spec(code: str = "DMP-001", **changes: Any) -> Any:
    base: dict[str, Any] = dict(name="Escombrera norte", kind="exterior", layer=LAYER, priority=1, profile="expl", spill_m=0.0, closing="capacity", metric="exact")
    base.update(changes)
    return model.DumpSpec(code, **base)


def parts_of(rect: dd.Rect) -> tuple[tuple[np.ndarray, ...], ...]:
    """Un destino de un polígono rectangular en coordenadas absolutas."""
    return ((rect.ring() + ABS,),)


PERIMETERS = parts_of(dd.PERIMETER)


def zone_mask(rect: dd.Rect) -> np.ndarray:
    return dd.rect_mask(rect, dd.FLAT_ROWS, dd.FLAT_COLS, dd.CELL_M)


def forbidden() -> np.ndarray:
    """Las celdas que la 012 prohíbe rellenar: la balsa «sin relleno» y los dos intocables (500 celdas dentro del perímetro)."""
    found = np.zeros((dd.FLAT_ROWS, dd.FLAT_COLS), dtype=bool)
    for zone in dd.ZONES:
        found |= zone_mask(zone.rect)
    return found


def brute_reach(spill_m: float, window: Any) -> np.ndarray:
    """El derrame **por fuerza bruta**: una celda está en él si la distancia de su centro al centro de la celda más próxima del perímetro (los centros impares de 21 a 219) no pasa del derrame."""
    rows, cols = window
    x = (np.arange(cols.start, cols.stop) + 0.5) * dd.CELL_M
    y = (dd.FLAT_ROWS - np.arange(rows.start, rows.stop) - 0.5) * dd.CELL_M
    gap_x = np.maximum(np.maximum(21.0 - x, x - 219.0), 0.0)
    gap_y = np.maximum(np.maximum(21.0 - y, y - 219.0), 0.0)
    return np.hypot(gap_x[None, :], gap_y[:, None]) <= spill_m + 1e-9


def make_job(spec: Any = None, *, zones: Sequence[tuple[str, np.ndarray]] = (), untouchable: np.ndarray | None = None, fill_allowed: np.ndarray | None = None, support: np.ndarray | None = None) -> Any:
    grid = make_grid()
    spec = make_spec() if spec is None else spec
    shape = grid.shape
    return model.DumpJob(spec=spec, grid=grid, support=dd.flat_terrain() if support is None else support, profile=make_profile(), perimeters=PERIMETERS,
                         fill_allowed=np.ones(shape, dtype=bool) if fill_allowed is None else fill_allowed,
                         untouchable=np.zeros(shape, dtype=bool) if untouchable is None else untouchable,
                         zones=tuple(model.RestrictionZone(code, mask) for code, mask in zones))


class WindowAndCellsTest(unittest.TestCase):
    """RF-031-01: el perímetro con el centro de la celda dentro, el derrame y la ventana."""

    def test_the_window_is_the_box_of_the_perimeter_plus_the_spill_plus_three_cells(self) -> None:
        """RF-031-01, A1: el perímetro [20, 220]² cae en las columnas 10 a 110 y las filas 10 a 110; con derrame 0 la ventana es esa caja y tres celdas por lado, con 12 m, nueve (6 + 3) y con 20 m
        se recorta a la rejilla (0 a 120)."""
        grid = make_grid()
        self.assertEqual(domain.dump_window(PERIMETERS, grid, 0.0), (slice(7, 113), slice(7, 113)))
        self.assertEqual(domain.dump_window(PERIMETERS, grid, 12.0), (slice(1, 119), slice(1, 119)))
        self.assertEqual(domain.dump_window(PERIMETERS, grid, 20.0), (slice(0, 120), slice(0, 120)))
        for spill in (0.0, 6.0, 12.0):  # la ventana de ``dump_data``: el perímetro, el derrame por los dos lados y tres celdas por lado
            window = domain.dump_window(PERIMETERS, grid, spill)
            self.assertEqual(window[0].stop - window[0].start, dd.window_cells_needed(dd.PERIMETER_SIDE_M, spill, dd.CELL_M))

    def test_a_perimeter_outside_the_grid_has_no_window(self) -> None:
        """RF-031-02: un perímetro entero fuera de la rejilla no tiene ventana (lo rechaza antes ``validate``): un error del programa, no una ventana vacía."""
        far = parts_of(dd.Rect(2000.0, 20.0, 2200.0, 220.0))
        with self.assertRaises(ValueError):
            domain.dump_window(far, make_grid(), 0.0)

    def test_the_perimeter_is_the_cells_with_the_centre_inside_in_absolute_float64(self) -> None:
        """RF-031-01, D-16: las celdas cuyo centro está dentro del cuadrado de 200 m son 10.000 y son las de ``rect_mask`` (con un norte de 4,4 Mm y celdas de 2 m)."""
        cells = domain.dump_cells(PERIMETERS, make_grid(), spill_m=0.0, fill_allowed=np.ones((120, 120), dtype=bool), data=np.ones((120, 120), dtype=bool))
        self.assertEqual(int(cells.perimeter.sum()), 10000)
        self.assertEqual(cells.perimeter_area_m2, 40000.0)
        self.assertTrue(np.array_equal(cells.perimeter, zone_mask(dd.PERIMETER)[cells.window]))
        self.assertEqual(cells.grid.west, 500000.0 + cells.window[1].start * 2.0)
        self.assertEqual(cells.grid.north, 4400240.0 - cells.window[0].start * 2.0)

    def test_the_spill_is_the_exact_disk_dilation_of_the_perimeter(self) -> None:
        """RF-031-01, A1: el derrame (``morphology.dilate``, disco exacto) es lo que dice la fuerza bruta (la distancia de cada centro a los del perímetro) con 0, 6, 7 y 12 m; con 0 m es el perímetro."""
        grid = make_grid()
        ones = np.ones((120, 120), dtype=bool)
        for spill in (0.0, 6.0, 7.0, 12.0):
            with self.subTest(spill=spill):
                cells = domain.dump_cells(PERIMETERS, grid, spill_m=spill, fill_allowed=ones, data=ones)
                self.assertTrue(np.array_equal(cells.reach, brute_reach(spill, cells.window)), "el derrame no es el disco exacto")
                self.assertTrue((cells.perimeter <= cells.reach).all())
        self.assertTrue(np.array_equal(domain.dump_cells(PERIMETERS, grid, spill_m=0.0, fill_allowed=ones, data=ones).reach, zone_mask(dd.PERIMETER)[domain.dump_window(PERIMETERS, grid, 0.0)]))

    def test_the_fill_region_and_the_foot_seeds_with_the_pond_and_the_untouchable_inside(self) -> None:
        """RF-031-07, A1, CE-031-05: con la balsa (300 celdas) y los dos intocables (100 y 100) dentro del perímetro, ``M`` son 9.500 celdas de las 10.000 y, en la ventana de 106 × 106 = 11.236
        celdas, las semillas del pie son las 1.736 que no son de ``M``: las 1.236 de fuera del perímetro **y las 500 de dentro que la 012 prohíbe rellenar**, que son sus intocables."""
        cells = domain.dump_cells(PERIMETERS, make_grid(), spill_m=0.0, fill_allowed=~forbidden(), data=np.ones((120, 120), dtype=bool))
        self.assertEqual(sum(int(zone_mask(zone.rect)[cells.window].sum()) for zone in dd.ZONES), 500)
        self.assertEqual(int(cells.fill.sum()), 9500)
        self.assertEqual(int(cells.seeds.sum()), 11236 - 9500)
        self.assertEqual(int(cells.blocked.sum()), 500)
        self.assertEqual(cells.blocked.sum() * 4.0, sum(dd.zone_area_inside(zone) for zone in dd.ZONES))
        self.assertTrue(np.array_equal(cells.seeds, ~cells.fill), "con todo el dato, las semillas son todas las celdas de la ventana fuera de M")
        inside = zone_mask(dd.ZONES[1].rect)[cells.window]  # el intocable vecino de la balsa
        self.assertTrue(cells.seeds[inside].all(), "un intocable dentro del perímetro es semilla del pie")
        self.assertFalse((cells.fill & inside).any())

    def test_the_seeds_are_at_the_level_of_the_support_and_the_cells_without_data_are_neither_fill_nor_seeds(self) -> None:
        """RF-031-01, A1: cada semilla está a la cota del apoyo (``NaN`` donde no es semilla); una celda sin dato, dentro o fuera del perímetro, ni se rellena ni es semilla (no tiene cota)."""
        support = dd.flat_terrain() + np.linspace(0.0, 5.0, 120)[None, :]  # un terreno en rampa
        support[60:65, 60:65] = np.nan  # sin dato dentro del perímetro
        support[0:3, 50:60] = np.nan  # y fuera
        grid = make_grid()
        cells = domain.dump_cells(PERIMETERS, grid, spill_m=0.0, fill_allowed=np.ones((120, 120), dtype=bool), data=np.isfinite(support))
        levels = cells.seed_levels(support)
        window = cells.window
        self.assertEqual(levels.shape, cells.seeds.shape)
        self.assertTrue(np.array_equal(levels[cells.seeds], support[window][cells.seeds]))
        self.assertTrue(np.isnan(levels[~cells.seeds]).all())
        no_data = ~np.isfinite(support[window])
        self.assertFalse((cells.fill & no_data).any())
        self.assertFalse((cells.seeds & no_data).any())
        self.assertEqual(int(cells.fill.sum()), 10000 - 25)
        self.assertEqual(int((cells.perimeter & no_data).sum()), 25)

    def test_no_input_changes_and_the_results_are_read_only_and_new(self) -> None:
        """RF-031-01, RF-031-06: ninguna entrada cambia (hash de los arrays y de los vértices del perímetro); lo que da es nuevo en cada llamada y de solo lectura."""
        grid = make_grid()
        allowed, data = ~forbidden(), np.ones((120, 120), dtype=bool)
        before = dd.sha256_of(allowed, data, PERIMETERS[0][0])
        first = domain.dump_cells(PERIMETERS, grid, spill_m=6.0, fill_allowed=allowed, data=data)
        second = domain.dump_cells(PERIMETERS, grid, spill_m=6.0, fill_allowed=allowed, data=data)
        self.assertEqual(before, dd.sha256_of(allowed, data, PERIMETERS[0][0]))
        for name in ("perimeter", "reach", "fill", "seeds", "blocked"):
            with self.subTest(name=name):
                array = getattr(first, name)
                self.assertFalse(array.flags.writeable)
                self.assertIsNot(array, getattr(second, name))
                self.assertTrue(np.array_equal(array, getattr(second, name)), "mismas entradas, mismas celdas")
                self.assertEqual(array.dtype, np.bool_)

    def test_a_job_gives_its_cells_with_the_untouchable_and_the_zones_taken_out(self) -> None:
        """RF-031-07: ``allowed_cells`` de un trabajo es el relleno admitido sin los intocables y sin las zonas «sin relleno» (A5 las mide una a una con ``skip``); ``cells_of`` da las mismas
        celdas que ``dump_cells`` con esa máscara."""
        balsa, vecino, lejano = (zone_mask(zone.rect) for zone in dd.ZONES)
        job = make_job(zones=[("huerta", balsa)], untouchable=vecino | lejano)
        allowed = domain.allowed_cells(job)
        self.assertTrue(np.array_equal(allowed, ~forbidden()))
        self.assertTrue(np.array_equal(domain.allowed_cells(job, skip=("huerta",)), ~(vecino | lejano)))
        got = domain.cells_of(job)
        expected = domain.dump_cells(PERIMETERS, make_grid(), spill_m=0.0, fill_allowed=~forbidden(), data=np.ones((120, 120), dtype=bool))
        for name in ("perimeter", "reach", "fill", "seeds", "blocked"):
            self.assertTrue(np.array_equal(getattr(got, name), getattr(expected, name)), name)
        with self.assertRaises(ValueError):
            domain.allowed_cells(job, skip=("no_existe",))

    def test_bad_inputs_are_program_errors(self) -> None:
        """Un error del programa (``ValueError``): celdas no cuadradas, una máscara que no es de la forma de la rejilla o un derrame negativo."""
        ones = np.ones((120, 120), dtype=bool)
        with self.assertRaises(ValueError):
            domain.dump_cells(PERIMETERS, grid_mod.Grid(ABS[0], ABS[1] + 240.0, 2.0, 3.0, 120, 120), spill_m=0.0, fill_allowed=ones, data=ones)
        with self.assertRaises(ValueError):
            domain.dump_cells(PERIMETERS, make_grid(), spill_m=0.0, fill_allowed=ones[:10], data=ones)
        with self.assertRaises(ValueError):
            domain.dump_cells(PERIMETERS, make_grid(), spill_m=-1.0, fill_allowed=ones, data=ones)


def reject(test: unittest.TestCase, code: str, call: Any, *args: Any, **kwargs: Any) -> Any:
    with test.assertRaises(messages.DesignError) as caught:
        call(*args, **kwargs)
    test.assertEqual(caught.exception.code, code)
    return caught.exception


class ValidateTest(unittest.TestCase):
    """RF-031-02: cada rechazo con la capa, el destino, el campo y el valor; ninguno elige un valor por la persona."""

    def check_four(self, error: Any, field: str, *, name: str = "Escombrera norte") -> None:
        """La capa, el destino, el campo y el valor están en el rechazo y en su texto."""
        self.assertEqual(error.field, field)
        self.assertEqual(error.values["layer"], LAYER)
        self.assertEqual(error.values["dump"], name)
        self.assertIn(f"«{LAYER}»", error.text)
        self.assertIn(f"«{name}»", error.text)
        self.assertIn("value", error.values)

    def test_a_valid_dump_passes_and_nothing_changes(self) -> None:
        """RF-031-02: un destino válido no da ningún rechazo y ``validate`` no modifica ni el perímetro ni el apoyo (hash)."""
        support = dd.flat_terrain()
        before = dd.sha256_of(support, PERIMETERS[0][0])
        self.assertIsNone(domain.validate(make_spec(), PERIMETERS, make_grid(), support))
        self.assertIsNone(domain.validate(make_spec(max_crown_m=1030.0, max_area_m2=50000.0), PERIMETERS, make_grid(), support))
        self.assertEqual(before, dd.sha256_of(support, PERIMETERS[0][0]))

    def test_a_perimeter_that_cuts_itself(self) -> None:
        """RF-031-02: un perímetro en pajarita se rechaza con la capa, el destino, el campo de la capa, los puntos en que se corta y el primero (500035,0, 4400035,0)."""
        bow = np.array([[0.0, 0.0], [10.0, 10.0], [10.0, 0.0], [0.0, 10.0]]) + ABS + [30.0, 30.0]
        error = reject(self, "des.dump_perimeter_cut", domain.validate, make_spec(), ((bow,),), make_grid(), dd.flat_terrain())
        self.check_four(error, "des.dump.dmp_001.layer")
        self.assertEqual(error.value, 1)
        self.assertEqual(error.values["place"], "500035.0, 4400035.0")

    def test_a_perimeter_without_area_or_without_cells(self) -> None:
        """RF-031-02: una línea (sin área) y un cuadrado de 1 m que no tiene ningún centro de celda dentro se rechazan con su área (0 y 1 m²) y el paso de la rejilla."""
        line = np.array([[30.0, 30.0], [60.0, 30.0], [90.0, 30.0]]) + ABS
        error = reject(self, "des.dump_perimeter_empty", domain.validate, make_spec(), ((line,),), make_grid(), dd.flat_terrain())
        self.check_four(error, "des.dump.dmp_001.layer")
        self.assertEqual(error.value, 0.0)
        tiny = parts_of(dd.Rect(41.2, 41.2, 42.2, 42.2))  # entre los centros 41 y 43: ninguno dentro
        error = reject(self, "des.dump_perimeter_empty", domain.validate, make_spec(), tiny, make_grid(), dd.flat_terrain())
        self.check_four(error, "des.dump.dmp_001.layer")
        self.assertAlmostEqual(error.value, 1.0, places=6)
        self.assertEqual(error.values["cell"], 2.0)

    def test_a_perimeter_outside_the_grid(self) -> None:
        """RF-031-02: un perímetro cuyo lado este sale 40 m de la rejilla se rechaza con el área de fuera (40 × 200 = 8.000 m²); uno que la toca por el borde, no."""
        out = parts_of(dd.Rect(80.0, 20.0, 280.0, 220.0))  # la rejilla llega a 240 m
        error = reject(self, "des.dump_perimeter_outside", domain.validate, make_spec(), out, make_grid(), dd.flat_terrain())
        self.check_four(error, "des.dump.dmp_001.layer")
        self.assertAlmostEqual(error.value, 8000.0, places=3)
        self.assertIsNone(domain.validate(make_spec(), parts_of(dd.Rect(40.0, 20.0, 240.0, 220.0)), make_grid(), dd.flat_terrain()))

    def test_an_incomplete_profile(self) -> None:
        """RF-031-02: un perfil sin h, α, B o ancla se rechaza con la capa, el destino, el perfil, el campo (la clave del valor del perfil) y el valor (``None``), uno a uno; con los cuatro, el perfil."""
        spec = make_spec()
        full = {"height_m": 9.0, "face_deg": 34.0, "berm_m": 5.0, "anchor_m": 1000.0}
        for missing in full:
            with self.subTest(missing=missing):
                values = {**full, missing: None}
                error = reject(self, "des.dump_profile_incomplete", domain.profile_of, spec, "expl", "PERFIL_ESCOMBRERA", values)
                self.check_four(error, f"des.bench.expl.{missing}")
                self.assertIsNone(error.value)
                self.assertEqual(error.values["profile"], "PERFIL_ESCOMBRERA")
        absent = {key: value for key, value in full.items() if key != "berm_m"}
        reject(self, "des.dump_profile_incomplete", domain.profile_of, spec, "expl", "PERFIL_ESCOMBRERA", absent)
        profile = domain.profile_of(spec, "expl", "PERFIL_ESCOMBRERA", full)
        self.assertEqual((profile.height_m, profile.face_deg, profile.berm_m, profile.anchor_m, profile.mesh_factor), (9.0, 34.0, 5.0, 1000.0, 1.0))
        self.assertEqual(domain.profile_of(spec, "expl", "PERFIL_ESCOMBRERA", {**full, "mesh_factor": 0.5}).mesh_factor, 0.5)
        reject(self, "des.profile_value_range", domain.profile_of, spec, "expl", "PERFIL_ESCOMBRERA", {**full, "face_deg": 95.0})  # un rango fuera: el rechazo de la 013

    def test_the_priority_is_an_integer_of_one_or_more(self) -> None:
        """RF-031-02, H-8: una prioridad 0 o negativa se rechaza como cualquier valor del destino (capa, destino, campo y valor)."""
        for value in (0, -2):
            with self.subTest(value=value):
                error = reject(self, "des.entity_param_range", domain.validate, make_spec(priority=value), PERIMETERS, make_grid(), dd.flat_terrain())
                self.assertEqual((error.field, error.value, error.values["layer"], error.values["entity"]), ("des.dump.dmp_001.priority", value, LAYER, "Escombrera norte"))

    def test_the_numeric_values_are_checked_with_their_ranges(self) -> None:
        """RF-031-02, D-6, D-7: un derrame negativo, un tope de área o de volumen que no es mayor que 0 o una distancia a la cresta que no lo es se rechazan nombrando la capa, el destino, el campo y el valor."""
        for changes, field, value in (({"spill_m": -1.0}, "spill_m", -1.0), ({"max_area_m2": 0.0}, "max_area_m2", 0.0), ({"max_volume_m3": -5.0}, "max_volume_m3", -5.0),
                                      ({"min_crest_distance_m": 0.0}, "min_crest_distance_m", 0.0)):
            with self.subTest(field=field):
                error = reject(self, "des.entity_param_range", domain.validate, make_spec(**changes), PERIMETERS, make_grid(), dd.flat_terrain())
                self.assertEqual((error.field, error.value, error.values["layer"]), (f"des.dump.dmp_001.{field}", value, LAYER))

    def test_a_crown_below_the_support_over_the_whole_perimeter(self) -> None:
        """RF-031-02: una cota máxima por debajo del apoyo en todo el perímetro (990 m sobre un terreno a 1.000 m) se rechaza con el campo, el valor y el apoyo de 1.000 a 1.000 m; por encima de
        su punto más bajo (un terreno de 1.000 a 1.010 m y una cota de 1.005 m), no."""
        error = reject(self, "des.dump_crown_below_support", domain.validate, make_spec(max_crown_m=990.0), PERIMETERS, make_grid(), dd.flat_terrain())
        self.check_four(error, "des.dump.dmp_001.max_crown_m")
        self.assertEqual((error.value, error.values["low"], error.values["high"]), (990.0, 1000.0, 1000.0))
        slope = dd.flat_terrain() + np.linspace(0.0, 10.0, 120)[None, :]
        self.assertIsNone(domain.validate(make_spec(max_crown_m=1005.0), PERIMETERS, make_grid(), slope))
        error = reject(self, "des.dump_crown_below_support", domain.validate, make_spec(max_crown_m=999.0), PERIMETERS, make_grid(), slope)
        self.assertAlmostEqual(error.values["low"], float(slope[dump_rows(), dump_cols()].min()), places=2)

    def test_a_pit_backfill_needs_its_maximum_crown(self) -> None:
        """RF-031-02, H-9: un relleno de hueco sin cota máxima se rechaza con el campo y ``None``; una escombrera exterior sin ella, no; no se elige ninguna por la persona."""
        error = reject(self, "des.dump_crown_missing", domain.validate, make_spec(kind="hole"), PERIMETERS, make_grid(), dd.flat_terrain())
        self.check_four(error, "des.dump.dmp_001.max_crown_m")
        self.assertIsNone(error.value)
        self.assertIsNone(domain.validate(make_spec(kind="hole", max_crown_m=1030.0), PERIMETERS, make_grid(), dd.flat_terrain()))
        self.assertIsNone(domain.validate(make_spec(kind="exterior"), PERIMETERS, make_grid(), dd.flat_terrain()))

    def test_the_crown_is_within_the_terrain_plus_or_minus_one_thousand_metres(self) -> None:
        """RF-031-02, RF-015-08: una cota máxima a más de 1.000 m del terreno se rechaza (``des.dump_crown_range``, la de ``check_crown_level``) con la capa, el destino, el campo y el valor."""
        error = reject(self, "des.dump_crown_range", domain.validate, make_spec(max_crown_m=2500.0), PERIMETERS, make_grid(), dd.flat_terrain())
        self.check_four(error, "des.dump.dmp_001.max_crown_m")
        self.assertEqual((error.value, error.values["low"], error.values["high"]), (2500.0, 1000.0, 1000.0))

    def test_closing_to_a_volume_needs_a_volume(self) -> None:
        """RF-031-02: cerrar a un volumen sin volumen objetivo, o con uno que no es mayor que 0, se rechaza con el campo y el valor; con la capacidad como cierre, un volumen que sobra no estorba."""
        for value in (None, 0.0, -10.0):
            with self.subTest(value=value):
                error = reject(self, "des.dump_closing_target", domain.validate, make_spec(closing="volume", target_volume_m3=value), PERIMETERS, make_grid(), dd.flat_terrain())
                self.check_four(error, "des.dump.dmp_001.target_volume_m3")
                self.assertEqual(error.value, value)
        self.assertIsNone(domain.validate(make_spec(closing="volume", target_volume_m3=300000.0), PERIMETERS, make_grid(), dd.flat_terrain()))
        self.assertIsNone(domain.validate(make_spec(closing="capacity", target_volume_m3=300000.0), PERIMETERS, make_grid(), dd.flat_terrain()))


def dump_rows() -> slice:
    return slice(10, 110)


def dump_cols() -> slice:
    return slice(10, 110)


class SetTest(unittest.TestCase):
    """RF-031-02: dos destinos que se solapan se rechazan; el solape de sus derrames solo avisa (H-13); la prioridad repetida o menor que 1 se rechaza."""

    def entries(self, first: dd.Rect, second: dd.Rect, *, spill: float = 0.0, priorities: tuple[int, int] = (1, 2)) -> list[tuple[Any, Any]]:
        return [(make_spec("DMP-001", name="Norte", priority=priorities[0], spill_m=spill), parts_of(first)),
                (make_spec("DMP-002", name="Sur", priority=priorities[1], spill_m=spill), parts_of(second))]

    def test_two_perimeters_that_overlap_are_rejected_with_the_area(self) -> None:
        """RF-031-02: dos cuadrados de 80 m que se solapan 20 × 80 m (1.600 m²) se rechazan con la capa, los dos destinos, el campo y el solape; dos que solo se tocan por un lado, no."""
        first, second = dd.Rect(20.0, 20.0, 100.0, 100.0), dd.Rect(80.0, 20.0, 160.0, 100.0)
        error = reject(self, "des.dump_overlap", domain.check_set, self.entries(first, second), make_grid())
        self.assertEqual((error.field, error.values["layer"], error.values["dump"], error.values["other"]), ("des.dump.dmp_001.layer", LAYER, "Norte", "Sur"))
        self.assertAlmostEqual(error.value, 1600.0, places=3)
        self.assertEqual(domain.check_set(self.entries(first, dd.Rect(100.0, 20.0, 180.0, 100.0)), make_grid()), ())

    def test_the_priorities_are_one_or_more_and_not_repeated(self) -> None:
        """RF-031-02, H-8: dos destinos con la misma prioridad se rechazan con la capa, los dos destinos, el campo y el valor (no hay regla de empate); una menor que 1, también."""
        first, second = dd.Rect(20.0, 20.0, 100.0, 100.0), dd.Rect(120.0, 20.0, 200.0, 100.0)
        error = reject(self, "des.dump_priority_repeated", domain.check_set, self.entries(first, second, priorities=(2, 2)), make_grid())
        self.assertEqual((error.field, error.value, error.values["layer"], error.values["dump"], error.values["other"]), ("des.dump.dmp_002.priority", 2, LAYER, "Sur", "Norte"))
        error = reject(self, "des.entity_param_range", domain.check_set, self.entries(first, second, priorities=(1, 0)), make_grid())
        self.assertEqual((error.field, error.value), ("des.dump.dmp_002.priority", 0))
        self.assertEqual(domain.check_set(self.entries(first, second, priorities=(2, 1)), make_grid()), ())

    def test_the_overlap_of_two_spills_only_warns_with_its_area_and_place(self) -> None:
        """RF-031-02, H-13: dos cuadrados de 80 m a 10 m uno de otro con 8 m de derrame cada uno se solapan en **124 celdas de 4 m² = 496 m²** (a mano: 3 columnas por las 40 filas del perímetro más
        2 + 2 filas de la columna de en medio) y se avisa con los dos destinos, el área y el lugar entre ellos (x = 105): un aviso, no un rechazo; sin derrame o con 4 m cada uno
        (a 12 m de centro a centro), no hay aviso."""
        first, second = dd.Rect(20.0, 20.0, 100.0, 100.0), dd.Rect(110.0, 20.0, 190.0, 100.0)
        found = domain.check_set(self.entries(first, second, spill=8.0), make_grid())
        self.assertEqual(len(found), 1)
        finding = found[0]
        self.assertEqual((finding.code, finding.dump, finding.severity, finding.needs_confirmation), ("des.dump_spill_overlap", "DMP-001", "warning", False))
        self.assertAlmostEqual(finding.area_m2, 496.0, places=6)
        self.assertEqual((finding.values["dump"], finding.values["other"]), ("Norte", "Sur"))
        x, y = finding.place
        self.assertAlmostEqual(x - ABS[0], 105.0, delta=1.0)
        self.assertAlmostEqual(y - ABS[1], 60.0, delta=1.0)
        self.assertIn("«Norte»", finding.text())
        self.assertIn("496", finding.text())
        self.assertEqual(domain.check_set(self.entries(first, second, spill=0.0), make_grid()), ())
        self.assertEqual(domain.check_set(self.entries(first, second, spill=4.0), make_grid()), ())


class MagnitudeTest(unittest.TestCase):
    """RF-031-06: los topes de área, de volumen y de relleno fuera del perímetro: un aviso con el destino, la cifra, el tope y el lugar; sin confirmación no se crea."""

    def cells(self, spill: float = 0.0) -> Any:
        return domain.dump_cells(PERIMETERS, make_grid(), spill_m=spill, fill_allowed=~forbidden(), data=np.ones((120, 120), dtype=bool))

    def test_an_area_over_its_cap_warns_with_the_dump_the_figure_the_cap_and_the_place(self) -> None:
        """RF-031-06, D-7: el área que mueve (38.000 m² de los 40.000 del perímetro menos las zonas) sobre un tope de 30.000 m² avisa con el destino, la cifra, el tope y el lugar, y pide
        confirmación; bajo el tope, no avisa."""
        spec = make_spec(max_area_m2=30000.0)
        cells = self.cells()
        found = domain.magnitude_findings(spec, cells, area_m2=38000.0, volume_m3=None)
        self.assertEqual([item.code for item in found], ["des.dump_cap_area"])
        item = found[0]
        self.assertEqual((item.dump, item.value, item.limit, item.severity, item.needs_confirmation), ("DMP-001", 38000.0, 30000.0, "warning", True))
        self.assertEqual(item.values["dump"], "Escombrera norte")
        x, y = item.place
        self.assertTrue(500020.0 < x < 500220.0 and 4400020.0 < y < 4400220.0, "el lugar está en el relleno")
        for needed in ("«Escombrera norte»", "38000", "30000"):
            self.assertIn(needed, item.text())
        self.assertEqual(domain.magnitude_findings(spec, cells, area_m2=30000.0, volume_m3=None), (), "el tope no se supera si es igual")
        self.assertEqual(domain.magnitude_findings(spec, cells, area_m2=12000.0, volume_m3=None), ())

    def test_a_volume_over_its_cap_warns(self) -> None:
        """RF-031-06, D-7: el volumen que mueve sobre su tope avisa con la cifra y el tope (``des.dump_cap_volume``), y con las dos cifras, los dos avisos en su orden (área, volumen)."""
        spec = make_spec(max_area_m2=30000.0, max_volume_m3=500000.0)
        found = domain.magnitude_findings(spec, self.cells(), area_m2=38000.0, volume_m3=617183.25)
        self.assertEqual([item.code for item in found], ["des.dump_cap_area", "des.dump_cap_volume"])
        self.assertEqual((found[1].value, found[1].limit, found[1].volume_m3), (617183.25, 500000.0, 617183.25))
        self.assertTrue(all(item.needs_confirmation for item in found))
        only = domain.magnitude_findings(make_spec(max_volume_m3=500000.0), self.cells(), area_m2=None, volume_m3=617183.25)
        self.assertEqual([item.code for item in only], ["des.dump_cap_volume"])

    def test_a_cap_that_is_not_declared_is_not_checked_and_it_says_so(self) -> None:
        """RF-031-06, D-7: sin tope de área o de volumen, la cifra que se da no se comprueba y se dice (``des.dump_cap_unset``, un aviso que no pide confirmación); la que no se da, no se menciona."""
        found = domain.magnitude_findings(make_spec(), self.cells(), area_m2=38000.0, volume_m3=617183.25)
        self.assertEqual([item.code for item in found], ["des.dump_cap_unset", "des.dump_cap_unset"])
        self.assertEqual([item.values["field"] for item in found], ["des.dump.dmp_001.max_area_m2", "des.dump.dmp_001.max_volume_m3"])
        self.assertFalse(any(item.needs_confirmation for item in found))
        self.assertEqual([item.code for item in domain.magnitude_findings(make_spec(), self.cells(), area_m2=38000.0, volume_m3=None)], ["des.dump_cap_unset"])
        self.assertEqual(domain.magnitude_findings(make_spec(), self.cells(), area_m2=None, volume_m3=None), ())

    def test_fill_outside_the_perimeter_plus_the_spill_warns_with_its_area(self) -> None:
        """RF-031-06: un relleno con celdas fuera del perímetro más el derrame (la red: no pasa por construcción) avisa con el área de fuera (8 celdas = 32 m²), el
        tope (0 m²) y el lugar; el relleno que cae dentro del derrame no avisa."""
        cells = self.cells(spill=6.0)
        inside = cells.fill.copy()
        self.assertEqual(domain.magnitude_findings(make_spec(spill_m=6.0), cells, area_m2=None, volume_m3=None, filled=inside), ())
        stray = inside.copy()
        stray[2, 2:10] = True  # ocho celdas en la esquina de la ventana, fuera del derrame
        self.assertFalse(cells.reach[2, 2:10].any())
        found = domain.magnitude_findings(make_spec(spill_m=6.0), cells, area_m2=None, volume_m3=None, filled=stray)
        self.assertEqual([item.code for item in found], ["des.dump_outside_fill"])
        item = found[0]
        self.assertEqual((item.value, item.limit, item.needs_confirmation), (32.0, 0.0, True))
        x, y = item.place
        self.assertAlmostEqual(x, cells.grid.west + 12.0, delta=1.0)
        self.assertAlmostEqual(y, cells.grid.north - 5.0, delta=1.0)

    def test_nothing_is_created_without_a_confirmation_that_covers_the_figure(self) -> None:
        """RF-031-06, D-7: los avisos que piden confirmación quedan pendientes hasta que una persona los confirma con su motivo; una confirmación cubre la cifra si no la supera y un aviso de
        otro tope, de otro destino o que no la pide no se cubre con ella ni la estorba."""
        spec = make_spec(max_area_m2=30000.0, max_volume_m3=500000.0)
        found = domain.magnitude_findings(spec, self.cells(), area_m2=38000.0, volume_m3=617183.25)
        self.assertEqual(len(domain.pending_confirmation(found, ())), 2)
        area = model.DumpConfirmation("DMP-001", "area_m2", 40000.0, "Aprobado por la dirección", "samuel", "2026-11-29T10:00:00Z")
        pending = domain.pending_confirmation(found, (area,))
        self.assertEqual([item.code for item in pending], ["des.dump_cap_volume"])
        volume = model.DumpConfirmation("DMP-001", "volume_m3", 700000.0, "Aprobado", "samuel", "2026-11-29T10:00:00Z")
        self.assertEqual(domain.pending_confirmation(found, (area, volume)), ())
        low = model.DumpConfirmation("DMP-001", "area_m2", 35000.0, "Aprobado", "samuel", "2026-11-29T10:00:00Z")
        self.assertEqual([item.code for item in domain.pending_confirmation(found, (low, volume))], ["des.dump_cap_area"], "la confirmada no cubre una cifra mayor")
        other = model.DumpConfirmation("DMP-002", "area_m2", 40000.0, "Aprobado", "samuel", "2026-11-29T10:00:00Z")
        self.assertEqual(len(domain.pending_confirmation(found, (other,))), 2, "la confirmación de otro destino no cubre este")
        unset = domain.magnitude_findings(make_spec(), self.cells(), area_m2=38000.0, volume_m3=None)
        self.assertEqual(domain.pending_confirmation(unset, ()), (), "un aviso que no pide confirmación no se queda pendiente")


if __name__ == "__main__":
    unittest.main()
