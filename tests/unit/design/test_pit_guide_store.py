# SPDX-License-Identifier: GPL-3.0-or-later
"""La corta con rampas por guía: el paso de ``compute_steps``, las filas, la preparación y los cruces (spec 032, T14; HU-032-1; RF-032-02,
RF-032-17, RF-032-19, RF-032-20, RF-032-21; plan 032 §5.2, §5.3.2 y H-4), **sin proyecto** (lo que pide el proyecto está en
``tests/blender/test_des_pit_guide.py``).

Una corta ascendente de tres bancos (10 m, 60°, berma 5 m, ancla 400 m) desde un fondo cuadrado de 40 m a 400 m bajo un terreno llano a
430 m, en celdas de 2 m, y una rampa por guía recta por la pared este (de 401 a 405 m al 10 %, «ampliar», margen 0,5 m, desvío 5 m, banda
de 8 m). Los valores son **de prueba** (ninguno es un valor por defecto del producto).

- RF-032-02 (a): ``compute_steps`` cede «Insertando las rampas por guía…» entre la superficie y la línea de cielo y la corta lleva la rampa:
  su eje y su banda (``RampPath`` del tipo ``guide`` con los dos semianchos), sus cifras con el ámbito ``{"pit", "ramp"}``, su eje en las
  rampas que confirman la pendiente media y el volumen de la corta, el de antes más el desmonte de más y el caballón (≤ 10⁻⁹).
- RF-032-21 (b): calcular con una guía, luego con otra, da lo mismo que calcular solo con la segunda (≤ 10⁻⁹ m: nada queda de la primera);
  cerrar el generador a mitad del paso nuevo (Esc) no deja nada y lo siguiente sale igual.
- H-4, RF-032-17 (c): dos rampas por guía cuyas bandas se tocan se rechazan con las dos y el lugar.
- RF-032-02, RF-032-21 (d): la preparación lee la rampa por guía con su capa (la guía es una **entrada** registrada, con el papel de las
  capas de la corta) y los parámetros que lee la operación son los suyos (los opcionales, solo con valor); la espiral y el zig-zag, igual.
- RF-032-20 (e): las filas de ``des_prl_`` llevan los dos semianchos de la banda de la rampa por guía (vacíos en las de la 018) y el
  informe, sus cifras con la rampa y sus volúmenes por banco.
- RF-032-23, RF-032-13, RF-032-06 (f; spec 032, T18): cada estación de ``des_prl_`` dice el tramo con nombre (revuelta o rellano) del trozo de
  eje que empieza en ella, para las capas de QGIS.
"""

from __future__ import annotations

import json
import math
import unittest
from types import SimpleNamespace
from typing import Any

import numpy as np

from tests.support import pit_data as pd
from tests.support.package import import_geoblender

grid_mod = import_geoblender("gis.grid")
vector = import_geoblender("gis.vector")
messages = import_geoblender("design.messages")
model = import_geoblender("design.model")
params = import_geoblender("design.params")
pit_guide_axis = import_geoblender("design.pit_guide_axis")
pit_guide_store = import_geoblender("design.pit_guide_store")
pit_model = import_geoblender("design.pit_model")
pit_store = import_geoblender("design.pit_store")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
provenance = import_geoblender("design.provenance")
road_model = import_geoblender("design.road_model")
road_profiles = import_geoblender("design.road_profiles")
store = import_geoblender("design.store")

ORIGIN = (700000.0, 4400000.0)
"""El centro del fondo (m; un UTM inventado)."""
DX = 2.0
HALF_SIDE = 70.0
FLOOR, TOP, H, FACE, BERM = 400.0, 430.0, 10.0, 60.0, 5.0
COMMON = {provenance.TOLERANCE_FACE: 1.0}
LAYER = "gis_fea_guias"
RAMP = "rampa_este"
OTHER = "rampa_oeste"
STEP = "Insertando las rampas por guía…"
GUIDE_A = ((27.0, -20.0), (27.0, 24.0))
GUIDE_B = ((25.5, -19.0), (28.0, 21.6))


def absolute(points: Any) -> np.ndarray:
    return np.asarray(points, dtype=np.float64).reshape(-1, 2) + np.asarray(ORIGIN)


def grid() -> Any:
    return grid_mod.Grid(ORIGIN[0] - HALF_SIDE, ORIGIN[1] + HALF_SIDE, DX, DX, int(2 * HALF_SIDE / DX), int(2 * HALF_SIDE / DX))


def road() -> Any:
    """Un perfil de pista de prueba con una sección de 8 m (2 × 3 + 0,5 + 1,5): pd 12 %, w = 5 m, R = 30 m, Rmín = 15 m."""
    return road_profiles.RoadProfile("pista_rampa", "PISTA RAMPA", 2.0, 3.0, 0.5, 1.5, 12.0, 5.0, 10.0, 30.0, 15.0, 53.0, 31.0, 48.0,
                                     "Pista de transporte")


def guide_layer(*lines: Any, names: tuple[str, ...] | None = None) -> Any:
    """La capa de líneas de las guías (locales), cada una con su nombre."""
    found = names or tuple(f"guía {index}" for index in range(1, len(lines) + 1))
    return vector.FeatureLayer("line", tuple(range(1, len(lines) + 1)), tuple(((absolute(line),),) for line in lines),
                               (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": found})


def ramp_values(feature: str = "guía 1", **changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {"type": "guide", "gradient_pct": 10.0, "road_profile": "pista_rampa",
                              "guide": {"layer": LAYER, "feature": feature}, "levels": {"start": 401.0, "top": 405.0},
                              "deviation_m": 5.0, "margin_m": 0.5, "mode": "widen", "hump_m": 0.0}
    values.update(changes)
    return values


def ramp_def(code: str = RAMP, **changes: Any) -> Any:
    return pit_ramp_def.check_ramp(code.upper(), code, ramp_values(**changes), max_gradient_pct=12.0, road_profile_name="PISTA RAMPA")


def job(*guides: tuple[str, Any], layer: Any = None) -> Any:
    """La corta de prueba con las rampas por guía ``guides`` (código, definición) sobre la capa ``layer``."""
    found = grid()
    terrain = np.full((found.nrows, found.ncols), TOP)
    floor = absolute(((-20.0, -20.0), (20.0, -20.0), (20.0, 20.0), (-20.0, 20.0)))
    shown = guide_layer(GUIDE_A) if layer is None else layer
    request = pit_model.PitRequest(name="Corta guía", fields=road_model.LayerFields("gis_fea_fondos", "nombre"), mode="up", start="terreno",
                                   level_field="cota_m", ramps=tuple(code for code, _ in guides))
    return pit_model.PitJob(
        request=request, code="PIT-001", grid=found, start=terrain, cut_allowed=np.ones(found.shape, bool),
        fill_allowed=np.zeros(found.shape, bool), untouchable=np.zeros(found.shape, bool),
        sources=(pit_model.PitSource("fondo", floor, FLOOR),),
        params=pit_model.PitParams(arc_tol_m=pd.HYPOTHESES.arc_m, simplify_m=pd.HYPOTHESES.simplify_m),
        profile=model.BenchProfile("banco_prueba", "BANCO PRUEBA", H, FACE, BERM, FLOOR), road_profiles=(road(),),
        guides=tuple(pit_model.GuideRamp(definition, shown, LAYER) for _code, definition in guides))


def run(found_job: Any) -> tuple[Any, list[str]]:
    """El ``PitOutcome`` de ``found_job`` y los textos de sus pasos."""
    work = pit_store.compute_steps(found_job, (slice(0, found_job.grid.nrows), slice(0, found_job.grid.ncols)), COMMON, crs=pd.CRS,
                                   vertical=pd.VERTICAL)
    texts: list[str] = []
    while True:
        try:
            step = next(work)
        except StopIteration as done:
            return done.value, texts
        texts.append(step.message)


_CACHE: dict[str, Any] = {}


def computed(key: str) -> Any:
    if key not in _CACHE:
        if key == "none":
            _CACHE[key] = run(job())
        elif key == "a":
            _CACHE[key] = run(job((RAMP, ramp_def())))
        elif key == "b":
            _CACHE[key] = run(job((RAMP, ramp_def()), layer=guide_layer(GUIDE_B)))
    return _CACHE[key]


def figures_of(outcome: Any) -> dict[str, Any]:
    return {item.key: item.value for item in outcome.figures if item.key.startswith("des.pit_") and not item.key.startswith("des.pit_guide_")}


class ComputeTest(unittest.TestCase):
    """RF-032-02, RF-032-19, RF-032-20 (a): la rampa por guía en el cálculo de la corta."""

    def test_a_the_new_step_comes_after_the_surface_and_before_the_skyline(self) -> None:
        """RF-032-02 (plan §5.3.2): el paso nuevo, entre la superficie y la línea de cielo; sin rampa por guía no está."""
        _outcome, texts = computed("a")
        self.assertIn(STEP, texts)
        surface, step, sky = (texts.index(text) for text in ("Calculando la superficie de la corta…", STEP, "Calculando la línea de cielo…"))
        self.assertLess(surface, step)
        self.assertLess(step, sky)
        self.assertNotIn(STEP, computed("none")[1])

    def test_b_the_pit_carries_the_axis_and_the_band(self) -> None:
        """RF-032-02, RF-032-04: la corta lleva el eje y la banda de la rampa por guía (tipo ``guide``, los dos semianchos de 4 m) de 401 a 405 m."""
        outcome, _texts = computed("a")
        (path,) = outcome.ramps
        self.assertEqual((path.code, path.ramp_type), (RAMP, "guide"))
        np.testing.assert_allclose(path.left_m, 4.0, atol=1e-12)
        np.testing.assert_allclose(path.right_m, 4.0, atol=1e-12)
        np.testing.assert_allclose(path.half_width_m, 4.0, atol=1e-12)
        self.assertAlmostEqual(float(path.axis[0, 2]), 401.0, delta=1e-9)
        self.assertAlmostEqual(float(path.axis[-1, 2]), 405.0, delta=1e-9)
        (guided,) = outcome.extra["guide_ramps"]
        self.assertEqual(guided.code, RAMP)
        self.assertIn(guided.axis, outcome.extra["checked_ramps"])

    def test_c_its_figures_have_the_ramp_scope(self) -> None:
        """RF-032-19: las cifras de la rampa, CALCULADO, con el ámbito ``{"pit": "PIT-001", "ramp": código}``; las de la corta, sin cambio de claves."""
        outcome, _texts = computed("a")
        guide = [item for item in outcome.figures if item.key.startswith("des.pit_guide_")]
        self.assertGreaterEqual(len(guide), 16)
        self.assertTrue(all(dict(item.scope) == {"pit": "PIT-001", "ramp": RAMP} for item in guide))
        self.assertEqual(set(figures_of(outcome)), set(figures_of(computed("none")[0])))

    def test_d_the_volume_of_the_pit_is_the_one_before_plus_the_extra_cut(self) -> None:
        """RF-032-20: el volumen de la corta con la rampa es el de sin ella más el desmonte de más y el caballón (≤ 10⁻⁹ relativo)."""
        outcome, _texts = computed("a")
        before = figures_of(computed("none")[0])["des.pit_cut_m3"]
        after = figures_of(outcome)["des.pit_cut_m3"]
        values = {item.key: item.value for item in outcome.figures if item.key.startswith("des.pit_guide_")}
        self.assertGreater(values["des.pit_guide_cut_m3"], 0.0)
        expected = before + values["des.pit_guide_cut_m3"] + values["des.pit_guide_hump_m3"] - values["des.pit_guide_left_m3"]
        self.assertAlmostEqual(after, expected, delta=1e-9 * expected)

    def test_e_the_rows_carry_both_half_widths(self) -> None:
        """RF-032-20: ``des_prl_`` lleva los dos semianchos de la rampa por guía y los de la 018 los deja vacíos; el informe, las cifras
        de la rampa con su código y sus volúmenes por banco."""
        outcome, _texts = computed("a")
        rows = pit_store.pit_ramp_rows(outcome)
        self.assertEqual(len(rows[0]), len(store.PIT_RAMP_COLUMNS))
        self.assertTrue(all(row[0] == RAMP and row[7] == 4.0 and row[8] == 4.0 and row[9] is None for row in rows))
        spiral = pit_model.RampPath("espiral", 1, np.array([[0.0, 0.0, 400.0], [10.0, 0.0, 401.0]]), np.array([5.0, 5.0]))
        old = pit_store.pit_ramp_rows(pit_model.PitOutcome("Corta", "PIT-001", "up", (slice(0, 1), slice(0, 1)), np.zeros((1, 1)),
                                                           np.zeros((1, 1), bool), ramps=(spiral,)))
        self.assertEqual([row[7:] for row in old], [(None, None, None), (None, None, None)])
        report = pit_store.pit_report_rows(outcome)
        named = [row for row in report if row[0] == "guide_cut_m3"]
        self.assertEqual([row[3] for row in named], [RAMP])
        benches = [row for row in report if row[0] == "guide_bench_cut_m3"]
        self.assertGreater(len(benches), 0)
        self.assertEqual({json.loads(row[3])["ramp"] for row in benches}, {RAMP})
        self.assertAlmostEqual(math.fsum(row[1] for row in benches), named[0][1], delta=1e-9 * named[0][1])


class StretchTest(unittest.TestCase):
    """RF-032-23, RF-032-13, RF-032-06 (spec 032, T18): los tramos con nombre de las estaciones de la rampa por guía."""

    def test_a_each_station_names_the_stretch_that_starts_at_it(self) -> None:
        """Una estación es de la revuelta (de donde el eje deja el tramo de llegada a donde llega al de salida) o del rellano si el trozo de eje que empieza en ella
        cae **entero** dentro (a 10⁻⁹ m); la revuelta manda sobre un rellano que la contiene; un trozo de longitud nula (una estación repetida) solo si está dentro;
        la última, ninguno."""
        stations = np.array([0.0, 5.0, 10.0, 10.0, 15.0, 20.0, 25.0, 30.0, 35.0])
        found = pit_guide_store.stretches_of(stations, switchbacks=((10.0, 20.0),), landings=((5.0, 22.0), (27.0, 35.0)))
        self.assertEqual(found, (None, "landing", "landing", "switchback", "switchback", None, None, "landing", None))
        inside = pit_guide_store.stretches_of(np.array([0.0, 4.0, 4.0, 8.0]), switchbacks=((0.0, 8.0),), landings=())
        self.assertEqual(inside, ("switchback", "switchback", "switchback", None))
        self.assertEqual(pit_guide_store.stretches_of(np.array([0.0, 5.0]), switchbacks=(), landings=()), (None, None))

    def test_b_the_path_carries_the_stretches_of_its_turns_and_landings(self) -> None:
        """``ramp_path`` pone en ``RampPath.stretches`` los de las revueltas del eje (``entry_m`` a ``exit_m``) y los rellanos de la rasante (``start_m`` a
        ``end_m``, también el final); sin ninguno, todas vacías, como la rampa calculada de la prueba (que no tiene)."""
        stations = np.array([0.0, 10.0, 20.0, 30.0, 40.0])
        landing = pit_guide_axis.PlacedLanding(1, 30.0, 10.0, 403.0, False)
        band = SimpleNamespace(code=RAMP, stations=stations, points=np.column_stack([ORIGIN[0] + stations, np.full(5, ORIGIN[1])]),
                               z=np.array([401.0, 402.0, 403.0, 403.0, 403.0]), left_m=np.full(5, 4.0), right_m=np.full(5, 4.0),
                               levels=SimpleNamespace(landings=(landing,)))
        turn = SimpleNamespace(entry_m=0.0, exit_m=20.0)
        path = pit_guide_store.ramp_path(band, anchor_m=FLOOR, height_m=H, turns=(turn,))
        self.assertEqual(path.stretches, ("switchback", "switchback", None, "landing", None))
        self.assertEqual(computed("a")[0].ramps[0].stretches, (None,) * len(computed("a")[0].ramps[0].axis))


class RecomputeTest(unittest.TestCase):
    """RF-032-21 (b): recalcular tras cambiar la guía da lo mismo que una rampa nueva; Esc no deja nada."""

    def test_changing_the_guide_gives_the_same_as_a_new_ramp(self) -> None:
        """Con la guía B, tras haber calculado con la A, sale lo mismo (≤ 10⁻⁹ m) que calculando de nuevo solo con la B, y no lo de la A."""
        computed("a")
        again = run(job((RAMP, ramp_def()), layer=guide_layer(GUIDE_B)))[0]
        changed = computed("b")[0]
        self.assertLessEqual(float(np.nanmax(np.abs(again.surface - changed.surface))), 1e-9)
        self.assertLessEqual(float(np.max(np.abs(again.ramps[0].axis - changed.ramps[0].axis))), 1e-9)
        self.assertGreater(float(np.nanmax(np.abs(changed.surface - computed("a")[0].surface))), 0.1)

    def test_escape_leaves_nothing(self) -> None:
        """RF-032-25, RF-015-29: cerrar el generador en el paso nuevo no deja nada y lo que se calcula después sale igual, bit a bit."""
        found = job((RAMP, ramp_def()))
        work = pit_store.compute_steps(found, (slice(0, found.grid.nrows), slice(0, found.grid.ncols)), COMMON, crs=pd.CRS, vertical=pd.VERTICAL)
        for step in work:
            if step.message == STEP:
                break
        work.close()
        after = run(found)[0]
        self.assertTrue(np.array_equal(after.surface, computed("a")[0].surface, equal_nan=True))


class CrossTest(unittest.TestCase):
    """H-4, RF-032-17 (c): dos rampas por guía que se tocan."""

    def test_touching_bands_are_refused(self) -> None:
        """Dos rampas con la misma guía (las bandas se solapan) se rechazan con ``des.pit_guide_ramps_cross``, las dos y el lugar."""
        found = job((RAMP, ramp_def()), (OTHER, ramp_def(OTHER)))
        with self.assertRaises(messages.DesignError) as caught:
            run(found)
        error = caught.exception
        self.assertEqual((error.code, error.value, error.values["other"]), ("des.pit_guide_ramps_cross", OTHER.upper(), RAMP.upper()))
        self.assertIn("x", error.values)


class SwitchbackNextToAStationTest(unittest.TestCase):
    """RF-032-05, RF-032-13 (regresión del hito H2, spec 032, T19): la revuelta de una guía cuyo vértice cae a centímetros de una estación de la 017."""

    def test_the_axis_does_not_double_back_next_to_the_switchback(self) -> None:
        """Una corta de tres bancos (10 m, 45°, berma 10 m) desde un fondo de 120 × 40 m y una guía de cinco vértices que dobla la esquina suroeste y vuelve con una
        revuelta en el cuarto, a 139,727 m de su comienzo (la estación de 140 m, la del tramo de salida, queda a 0,273 m). Antes se asentaba esa estación con la normal de su tramo y el
        vértice con la bisectriz: los dos puntos quedaban cambiados de orden y el eje, con un tramo de centímetros que volvía atrás, se rechazaba con
        ``des.road_radius_below_min`` (radio de 0,005 m) en un vértice que nadie dibujó. Ahora la estación pasa al vértice: la corta se calcula con su revuelta."""
        found = grid_mod.Grid(ORIGIN[0] - 130.0, ORIGIN[1] + 90.0, DX, DX, 130, 90)
        guide = ((-64.5, 15.0), (-70.0, -27.0), (-20.0, -40.0), (25.0, -48.0), (-30.0, -62.0))
        legs = np.hypot(*np.diff(np.asarray(guide), axis=0).T)
        self.assertAlmostEqual(float(np.sum(legs[:3])), 139.727, delta=1e-3)
        profile = road_profiles.RoadProfile("pista_rampa", "PISTA RAMPA", 2.0, 3.0, 0.5, 1.5, 12.0, 5.0, 10.0, 12.0, 8.0, 53.0, 31.0, 48.0,
                                            "Pista de transporte")
        ramp = pit_ramp_def.check_ramp(RAMP.upper(), RAMP, ramp_values(levels={"start": "floor", "top": 418.0}, deviation_m=8.0, landings={"intermediate": [{"level": 403.0, "length": 8.0}], "final": None}, switchbacks={
            "vertices": [4], "inner_radius": 6.0, "widening": 2.0, "gradient_pct": 10.0}), max_gradient_pct=12.0, road_profile_name="PISTA RAMPA")
        floor = absolute(((-60.0, -20.0), (60.0, -20.0), (60.0, 20.0), (-60.0, 20.0)))
        request = pit_model.PitRequest(name="Corta revuelta", fields=road_model.LayerFields("gis_fea_fondos", "nombre"), mode="up", start="terreno",
                                       level_field="cota_m", ramps=(RAMP,))
        outcome, _texts = run(pit_model.PitJob(
            request=request, code="PIT-001", grid=found, start=np.full(found.shape, TOP), cut_allowed=np.ones(found.shape, bool),
            fill_allowed=np.zeros(found.shape, bool), untouchable=np.zeros(found.shape, bool), sources=(pit_model.PitSource("fondo", floor, FLOOR),),
            params=pit_model.PitParams(arc_tol_m=pd.HYPOTHESES.arc_m, simplify_m=pd.HYPOTHESES.simplify_m),
            profile=model.BenchProfile("banco_ancho", "BANCO ANCHO", H, 45.0, 10.0, FLOOR), road_profiles=(profile,),
            guides=(pit_model.GuideRamp(ramp, guide_layer(guide), LAYER),)))
        values = {item.key: item.value for item in outcome.figures if item.key.startswith("des.pit_guide_")}
        self.assertEqual(values["des.pit_guide_switchbacks"], 1.0)
        self.assertGreaterEqual(values["des.pit_guide_radius_min_m"], 8.0)
        (path,) = outcome.ramps
        self.assertIn("switchback", path.stretches)
        self.assertAlmostEqual(float(path.axis[-1, 2]), 418.0, delta=1e-9)


class FakeReader:
    """Un ``PitReader`` de prueba: los valores de dos rampas (una espiral y una por guía) y la capa de la guía."""

    def __init__(self) -> None:
        self.read: list[str] = []
        spiral = {"type": "spiral", "sense": "ccw", "start": "fondo", "gradient_pct": 10.0, "road_profile": "pista_rampa", "transition_m": 0.0}
        guide = {key: value for key, value in ramp_values().items()}
        guide["guide"] = json.dumps(guide["guide"])
        guide["levels"] = json.dumps(guide["levels"])
        self.stored = {params.pitramp_key("espiral", key): value for key, value in spiral.items()}
        self.stored.update({params.pitramp_key(RAMP, key): value for key, value in guide.items()})

    def values(self, keys: Any) -> dict[str, Any]:
        self.read.extend(keys)
        return {key: self.stored.get(key) for key in keys}

    def ramp_names(self) -> dict[str, str]:
        return {"espiral": "ESPIRAL", RAMP: "RAMPA ESTE"}

    def road_profile(self, request: Any, ramp: str, wanted: str) -> Any:
        return road()

    def point_layer(self, name: str) -> Any:
        raise AssertionError("ninguna rampa de la prueba parte de una capa de puntos")

    def guide_layer(self, name: str) -> Any:
        self.read.append(f"capa:{name}")
        return guide_layer(GUIDE_A)


class PrepareTest(unittest.TestCase):
    """RF-032-02, RF-032-21 (d): la preparación lee la rampa por guía con su capa como entrada."""

    def test_guides_are_read_with_their_layer(self) -> None:
        reader = FakeReader()
        request = pit_model.PitRequest(name="Corta guía", fields=road_model.LayerFields("gis_fea_fondos", "nombre"), mode="up", start="terreno",
                                       level_field="cota_m", ramps=("espiral", RAMP))
        found = pit_store._ramps(reader, request, "PIT-001", grid())
        self.assertEqual([item.code for item in found.ramps], ["espiral"])
        (guide,) = found.guides
        self.assertEqual((guide.ramp.code, guide.ramp.type, guide.layer_name), (RAMP, "guide", LAYER))
        self.assertEqual((found.points, found.guide_layers), ((), (LAYER,)))
        self.assertIn(f"capa:{LAYER}", reader.read)
        self.assertNotIn(params.pitramp_key("espiral", "guide"), reader.read)
        self.assertEqual(found.guide_params, ((RAMP, ("guide", "levels", "deviation_m", "margin_m", "mode", "hump_m")),))

    def test_the_operation_reads_the_guide_parameters_and_the_layer(self) -> None:
        keys = provenance.pit_params("PIT-001", ramps=[("espiral", False)], guides=[(RAMP, ("guide", "levels", "deviation_m", "margin_m", "mode", "hump_m"))])
        for name in ("type", "gradient_pct", "road_profile", "guide", "levels", "deviation_m", "margin_m", "mode", "hump_m"):
            self.assertIn(params.pitramp_key(RAMP, name), keys)
        for name in ("sense", "start", "transition_m", "landings", "turnouts", "switchbacks", "kv_m"):
            self.assertNotIn(params.pitramp_key(RAMP, name), keys)
        self.assertNotIn(params.pitramp_key("espiral", "guide"), keys)
        inputs = provenance.pit_inputs("gis_fea_fondos", "gis_dtm_terreno", guides=(LAYER,))
        self.assertIn((LAYER, provenance.ENTITY_LAYER_ROLE), [(item.item, str(item.role)) for item in inputs])

    def test_a_guide_ramp_is_only_a_guide(self) -> None:
        """La corta no acepta como rampa por guía una espiral."""
        spiral = pit_ramp_def.check_ramp("ESPIRAL", "espiral", {"type": "spiral", "sense": "ccw", "start": "fondo", "gradient_pct": 10.0,
                                                                "road_profile": "pista_rampa", "transition_m": 0.0},
                                         max_gradient_pct=12.0, road_profile_name="PISTA RAMPA")
        with self.assertRaises(ValueError):
            pit_model.GuideRamp(spiral, guide_layer(GUIDE_A), LAYER)


if __name__ == "__main__":
    unittest.main()
