# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de rendimiento de la rampa de la corta por guía (spec 032, T23; RNF-032-01 a 04; plan 032 §7.3; ``tests/rendimiento/des/test_pit_guide_perf.py``).

Solo sintéticos, inventados de cero y generados al pedirlos (no se versiona ningún dato de cliente). El caso es el del tamaño de RNF-032-01:

- la rejilla de **1.600 × 1.440 celdas de 1 m (2,3 M)** con su esquina suroeste en un UTM inventado (:data:`WEST`, :data:`SOUTH`; 4,4 Mm al norte);
- la corta **ascendente de 12 bancos** (10 m, 60°, berma 8 m, ancla 400 m) desde un fondo rectangular de 500 × 300 m a 400 m bajo un terreno llano a
  515 m (el banco 12 corta 5 m de terreno);
- **una rampa por guía de unos 1,1 km de eje** («ampliar», 10 %, perfil de pista con sección de 8 m y Rmín 15 m) en zig-zag por la pared sur: tres
  tramos de 480 m con **2 revueltas** en rellano (vértices 2 y 3; Ri 8 m, sobreancho 3 m) y **3 rellanos** intermedios de 20 m (a 420, 440 y 460 m),
  hasta la cota tope de 490 m. La guía es la curva de nivel de la cara general (la que une los pies de los bancos) a la cota de la rasante provisional,
  desplazada el semiancho y el margen hacia la roca: el asiento la encuentra a menos del desvío.

Los valores son **de prueba**: ninguno es un valor por defecto del producto. :func:`moved_job` mueve un vértice de la guía (RNF-032-02).

Python de Blender (su numpy 2.3.4) y biblioteca estándar.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from tests.support import pit_data as pd
from tests.support.package import import_geoblender

grid_mod = import_geoblender("gis.grid")
vector = import_geoblender("gis.vector")
model = import_geoblender("design.model")
pit_model = import_geoblender("design.pit_model")
pit_ramp_def = import_geoblender("design.pit_ramp_def")
road_model = import_geoblender("design.road_model")
road_profiles = import_geoblender("design.road_profiles")

WEST, SOUTH = 700_000.0, 4_400_000.0
"""La esquina suroeste de la rejilla (m; un UTM inventado)."""
NCOLS, NROWS, DX = 1_600, 1_440, 1.0
"""La rejilla de RNF-032-01: 2.304.000 celdas de 1 m."""
FLOOR_Z_M, TOP_Z_M = 400.0, 515.0
HEIGHT_M, FACE_DEG, BERM_M = 10.0, 60.0, 8.0
BENCHES = 12
FLOOR_X_M, FLOOR_Y_M = (550.0, 1_050.0), (570.0, 870.0)
"""El fondo rectangular (m, locales desde la esquina suroeste de la rejilla): 500 × 300 m."""
GRADIENT_PCT = 10.0
LEVELS = (FLOOR_Z_M, 500.0)
"""La cota de arranque (el fondo) y la tope de la rampa (m)."""
LANDINGS_AT_M = (420.0, 440.0, 460.0)
LANDING_M = 20.0
LEG_X_M = (560.0, 1_040.0)
"""Los extremos de los tramos de la guía (m, locales) por la pared sur."""
LEGS = 3
DEVIATION_M, MARGIN_M = 15.0, 0.5
SWITCHBACK_INNER_M, SWITCHBACK_WIDENING_M = 5.0, 1.0
LAYER = "gis_fea_guias_perf"
RAMP = "rampa_sur"
MOVED_VERTEX = 3
"""El vértice de la guía que se mueve para RNF-032-02 (el de la segunda revuelta)."""
MOVED_BY_M = (0.0, -1.5)
"""Lo que se mueve (m, hacia la roca)."""


def grid() -> Any:
    """La rejilla de 2,3 M celdas."""
    return grid_mod.Grid(WEST, SOUTH + NROWS * DX, DX, DX, NCOLS, NROWS)


def bench_profile() -> Any:
    return model.BenchProfile("banco_perf", "BANCO PERF", HEIGHT_M, FACE_DEG, BERM_M, FLOOR_Z_M)


def road() -> Any:
    """El perfil de pista de prueba: sección de 8 m (2 × 3 + 0,5 + 1,5), pd 12 %, w 5 m, pm 10 %, R 30 m, Rmín 15 m."""
    return road_profiles.RoadProfile("pista_perf", "PISTA PERF", 2.0, 3.0, 0.5, 1.5, 12.0, 5.0, 10.0, 20.0, 10.0, 53.0, 31.0, 48.0,
                                     "Pista de transporte")


def half_width_m() -> float:
    return float(road_profiles.derived(road()).half_width_m)


def advance_m() -> float:
    """Lo que avanza en planta la cara general por banco (m): ``h/tan α + B``."""
    return HEIGHT_M / math.tan(math.radians(FACE_DEG)) + BERM_M


def provisional_z(s: float) -> float:
    """La rasante provisional (m) en la abscisa ``s`` de la guía: sube al :data:`GRADIENT_PCT` con un rellano de :data:`LANDING_M` en cada cota de
    :data:`LANDINGS_AT_M`, hasta la tope."""
    z, done = LEVELS[0], 0.0
    g = GRADIENT_PCT / 100.0
    for level in (*LANDINGS_AT_M, LEVELS[1]):
        climb = (level - z) / g
        if s <= done + climb:
            return z + g * (s - done)
        done += climb
        z = level
        if level == LEVELS[1]:
            return z
        if s <= done + LANDING_M:
            return z
        done += LANDING_M
    return z


def _wall_y(z: float) -> float:
    """La ``y`` local del eje sobre la pared sur a la cota ``z``: la curva de nivel de la cara general, desplazada el semiancho y el margen hacia la roca."""
    return FLOOR_Y_M[0] - (z - FLOOR_Z_M) / HEIGHT_M * advance_m() - (half_width_m() + MARGIN_M)


def guide_points() -> np.ndarray:
    """Los vértices de la guía (m, locales): arranque al oeste y tres tramos por la pared sur, con una revuelta en cada extremo intermedio."""
    xs = [LEG_X_M[k % 2] for k in range(LEGS + 1)]
    points = [(xs[0], _wall_y(LEVELS[0]))]
    s = 0.0
    for k in range(1, LEGS + 1):
        y = points[-1][1]
        for _ in range(20):  # el punto a la cota de su abscisa: unas pocas pasadas bastan (la pendiente en planta es de unos 8°)
            length = math.hypot(xs[k] - points[-1][0], y - points[-1][1])
            y = _wall_y(provisional_z(s + length))
        s += math.hypot(xs[k] - points[-1][0], y - points[-1][1])
        points.append((xs[k], y))
    return np.asarray(points, dtype=np.float64)


def absolute(points: Any) -> np.ndarray:
    return np.asarray(points, dtype=np.float64).reshape(-1, 2) + np.array([WEST, SOUTH])


def guide_layer(points: Any) -> Any:
    """La capa de líneas con la guía ``points`` (locales) como su única línea, «guía sur»."""
    return vector.FeatureLayer("line", (1,), (((absolute(points),),),), (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": ("guía sur",)})


def ramp_def() -> Any:
    values: dict[str, Any] = {
        "type": "guide", "gradient_pct": GRADIENT_PCT, "road_profile": road().code, "guide": {"layer": LAYER, "feature": "guía sur"},
        "levels": {"start": "floor", "top": LEVELS[1]}, "deviation_m": DEVIATION_M, "margin_m": MARGIN_M, "mode": "widen", "hump_m": 0.0,
        "landings": {"intermediate": [{"level": level, "length": LANDING_M} for level in LANDINGS_AT_M], "final": None},
        "switchbacks": {"vertices": [2, 3], "inner_radius": SWITCHBACK_INNER_M, "widening": SWITCHBACK_WIDENING_M, "gradient_pct": 0.0}}
    return pit_ramp_def.check_ramp(RAMP.upper(), RAMP, values, max_gradient_pct=12.0, road_profile_name=road().name)


def floor_ring() -> np.ndarray:
    (x0, x1), (y0, y1) = FLOOR_X_M, FLOOR_Y_M
    return absolute(((x0, y0), (x1, y0), (x1, y1), (x0, y1)))


def job(*, guided: bool = True, points: Any = None) -> Any:
    """El ``PitJob`` de la corta de 12 bancos, con la rampa por guía (``guided``) de la guía ``points`` (locales; la de :func:`guide_points` sin ella)."""
    found = grid()
    shown = guide_points() if points is None else points
    request = pit_model.PitRequest(name="Corta perf", fields=road_model.LayerFields("gis_fea_fondos", "nombre"), mode="up", start="terreno",
                                   level_field="cota_m", ramps=(RAMP,) if guided else ())
    guides = (pit_model.GuideRamp(ramp_def(), guide_layer(shown), LAYER),) if guided else ()
    return pit_model.PitJob(
        request=request, code="PIT-001", grid=found, start=np.full(found.shape, TOP_Z_M), cut_allowed=np.ones(found.shape, bool),
        fill_allowed=np.zeros(found.shape, bool), untouchable=np.zeros(found.shape, bool), sources=(pit_model.PitSource("fondo", floor_ring(), FLOOR_Z_M),),
        params=pit_model.PitParams(arc_tol_m=pd.HYPOTHESES.arc_m, simplify_m=pd.HYPOTHESES.simplify_m), profile=bench_profile(),
        road_profiles=(road(),), guides=guides)


def moved_points() -> np.ndarray:
    """La guía con el vértice :data:`MOVED_VERTEX` movido :data:`MOVED_BY_M` (RNF-032-02)."""
    points = guide_points().copy()
    points[MOVED_VERTEX - 1] += np.asarray(MOVED_BY_M)
    return points


def moved_job() -> Any:
    return job(points=moved_points())
