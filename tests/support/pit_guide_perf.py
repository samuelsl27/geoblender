# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de rendimiento de la rampa de la corta por guía (spec 032, T23 y T34; RNF-032-01 a 04; plan 032 §7.3;
``tests/rendimiento/des/test_pit_guide_perf.py`` y ``tests/rendimiento/blender/perf_pit_guide.py``).

Solo sintéticos, inventados de cero y generados al pedirlos (no se versiona ningún dato de cliente). Dos casos (:class:`Case`):

- :data:`RNF`, el del tamaño de RNF-032-01: la rejilla de **1.600 × 1.440 celdas de 1 m (2,3 M)**; la corta **ascendente de 12 bancos** (10 m, 60°,
  berma 8 m, ancla 400 m) desde un fondo rectangular de 500 × 300 m a 400 m bajo un terreno llano a 515 m (el banco 12 corta 5 m de terreno); y
  **una rampa por guía** (:data:`RNF_RAMP`; «ampliar», 10 %) en zig-zag por la pared sur: tres tramos de 480 m con **2 revueltas** en rellano (vértices
  2 y 3) y **3 rellanos** intermedios de 20 m (a 420, 440 y 460 m), hasta la tope de 500 m: **unos 1,3 km de eje**.
- :data:`VOLUME`, el volumen esperado de la spec (§7): la rejilla de **1.676 × 1.677 celdas de 1,4 m (2.810.652)**; la corta de **60 bancos** (los de
  :data:`RNF`) desde un fondo de 540 × 540 m bajo un terreno a 995 m; y **4 rampas por guía** (:data:`VOLUME_RAMPS`), una por pared y cada una encima
  de la anterior (de 400 a 860 m), de unos 1,3 km con 2 revueltas y 2 rellanos cada una: unos 5 km de eje y 8 revueltas. Una guía con más revueltas
  en una pared pide tramos más largos (cada revuelta acorta el eje respecto de la guía en la que se asienta) de lo que cabe en esa rejilla.

Cada guía es la curva de nivel de la cara general (la que une los pies de los bancos) a la cota de la rasante provisional, desplazada el semiancho y
el margen hacia la roca: el asiento la encuentra a menos del desvío. Los valores son **de prueba**: ninguno es un valor por defecto del producto.
:func:`moved_job` mueve un vértice de la guía (RNF-032-02).

Python de Blender (su numpy 2.3.4) y biblioteca estándar; la geometría (:func:`guide_points`, :func:`ramp_values`), pura.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np



def _module(name: str) -> Any:
    """Un módulo de la extensión, al pedirlo: la geometría de las guías es pura (la usa también la prueba de Blender, que no carga
    ``import_geoblender``, ``docs/trampas.md`` §4)."""
    from tests.support.package import import_geoblender

    return import_geoblender(name)


WEST, SOUTH = 700_000.0, 4_400_000.0
"""La esquina suroeste de las rejillas (m; un UTM inventado)."""
FLOOR_Z_M = 400.0
HEIGHT_M = 10.0
GRADIENT_PCT = 10.0
LANDING_M = 20.0
LEGS = 3
DEVIATION_M, MARGIN_M = 15.0, 0.5
SWITCHBACK_INNER_M, SWITCHBACK_WIDENING_M = 5.0, 1.0
HALF_WIDTH_M = 4.0
"""El semiancho de la banda del perfil de pista de :func:`road` (la sección de 8 m)."""
ROAD_NAME = "PISTA PERF"
ROAD_VALUES = {"vehicle_width_m": 2.0, "lane_factor": 3.0, "shoulder_m": 0.5, "berm_m": 1.5, "max_gradient_pct": 12.0, "station_step_m": 5.0,
               "max_mean_gradient_pct": 10.0, "curve_radius_m": 20.0, "min_radius_m": 10.0, "cut_angle_deg": 53.0, "fill_angle_deg": 31.0,
               "reach_m": 48.0, "class": "Pista de transporte"}
"""Los valores del perfil de pista de prueba, por su nombre (los de «Perfiles de pista…»)."""
LAYER = "gis_fea_guias_perf"
ARC_M = 0.05
"""El arco y la simplificación de la corta (m): las HIPÓTESIS de prueba de ``pit_data.HYPOTHESES`` (D-14, P-5 de la 018)."""
ALONG_MARGIN_M = 10.0
"""Lo que los extremos de los tramos de una guía quedan dentro de las esquinas del fondo (m): los tramos, en la parte recta de su pared."""
MOVED_VERTEX = 3
"""El vértice de la guía que se mueve para RNF-032-02 (el de la segunda revuelta)."""
MOVED_BY_M = 1.5
"""Lo que se mueve (m, hacia la roca)."""


@dataclass(frozen=True, slots=True)
class Case:
    """Una corta de prueba: la rejilla (columnas y filas de ``dx`` m), el fondo (m, locales desde la esquina suroeste), la cara y la berma (°, m), los
    bancos y el terreno llano (m)."""

    ncols: int
    nrows: int
    floor_x: tuple[float, float]
    floor_y: tuple[float, float]
    face_deg: float
    berm_m: float
    benches: int
    top_z_m: float
    dx: float = 1.0

    @property
    def cells(self) -> int:
        return self.ncols * self.nrows

    @property
    def advance_m(self) -> float:
        """Lo que avanza en planta la cara general por banco (m): ``h/tan α + B``."""
        return HEIGHT_M / math.tan(math.radians(self.face_deg)) + self.berm_m


@dataclass(frozen=True, slots=True)
class RampCase:
    """Una rampa de prueba: su código, la pared (``south``, ``east``, ``north``, ``west``), la cota de arranque y la tope (m) y las cotas de sus
    rellanos."""

    code: str
    wall: str
    start_m: float
    top_m: float
    landings_m: tuple[float, ...]


RNF = Case(1_600, 1_440, (550.0, 1_050.0), (570.0, 870.0), 60.0, 8.0, 12, 515.0)
RNF_RAMP = RampCase("rampa_sur", "south", FLOOR_Z_M, 500.0, (420.0, 440.0, 460.0))
VOLUME = Case(1_676, 1_677, (903.0, 1_443.0), (904.0, 1_444.0), 60.0, 8.0, 60, 995.0, dx=1.4)
VOLUME_CLIMB_M = 115.0
"""Lo que sube cada rampa del volumen esperado (m): las cuatro, una encima de otra, de 400 a 860 m."""
VOLUME_RAMPS = tuple(RampCase(f"rampa_{wall}", wall, FLOOR_Z_M + VOLUME_CLIMB_M * k, FLOOR_Z_M + VOLUME_CLIMB_M * (k + 1),
                              tuple(FLOOR_Z_M + VOLUME_CLIMB_M * k + level for level in (30.0, 60.0)))
                     for k, wall in enumerate(("south", "east", "north", "west")))


def grid(case: Case = RNF) -> Any:
    return _module("gis.grid").Grid(WEST, SOUTH + case.nrows * case.dx, case.dx, case.dx, case.ncols, case.nrows)


def bench_profile(case: Case = RNF) -> Any:
    return _module("design.model").BenchProfile("banco_perf", "BANCO PERF", HEIGHT_M, case.face_deg, case.berm_m, FLOOR_Z_M)


def road() -> Any:
    """El perfil de pista de prueba: sección de 8 m (2 × 3 + 0,5 + 1,5), pd 12 %, w 5 m, pm 10 %, R 20 m, Rmín 10 m."""
    v = ROAD_VALUES
    return _module("design.road_profiles").RoadProfile(
        "pista_perf", ROAD_NAME, v["vehicle_width_m"], v["lane_factor"], v["shoulder_m"], v["berm_m"], v["max_gradient_pct"], v["station_step_m"],
        v["max_mean_gradient_pct"], v["curve_radius_m"], v["min_radius_m"], v["cut_angle_deg"], v["fill_angle_deg"], v["reach_m"], v["class"])


def half_width_m() -> float:
    return HALF_WIDTH_M


def provisional_z(s: float, ramp: RampCase = RNF_RAMP) -> float:
    """La rasante provisional (m) en la abscisa ``s`` de la guía: sube al :data:`GRADIENT_PCT` con un rellano de :data:`LANDING_M` en cada cota de
    sus rellanos, hasta la tope."""
    z, done = ramp.start_m, 0.0
    g = GRADIENT_PCT / 100.0
    for level in (*ramp.landings_m, ramp.top_m):
        climb = (level - z) / g
        if s <= done + climb:
            return z + g * (s - done)
        done += climb
        z = level
        if level == ramp.top_m:
            return z
        if s <= done + LANDING_M:
            return z
        done += LANDING_M
    return z


def _outward(case: Case, ramp: RampCase) -> tuple[np.ndarray, np.ndarray, float, tuple[float, float]]:
    """La pared de ``ramp``: su normal hacia fuera (la roca), la dirección a lo largo, la coordenada del borde del fondo en la normal y el tramo
    a lo largo (con :data:`ALONG_MARGIN_M` dentro de las esquinas)."""
    (x0, x1), (y0, y1) = case.floor_x, case.floor_y
    along_x = (x0 + ALONG_MARGIN_M, x1 - ALONG_MARGIN_M)
    along_y = (y0 + ALONG_MARGIN_M, y1 - ALONG_MARGIN_M)
    return {"south": (np.array([0.0, -1.0]), np.array([1.0, 0.0]), -y0, along_x),
            "north": (np.array([0.0, 1.0]), np.array([1.0, 0.0]), y1, along_x),
            "east": (np.array([1.0, 0.0]), np.array([0.0, 1.0]), x1, along_y),
            "west": (np.array([-1.0, 0.0]), np.array([0.0, 1.0]), -x0, along_y)}[ramp.wall]


def _wall_point(case: Case, ramp: RampCase, along: float, z: float) -> np.ndarray:
    """El punto local del eje sobre la pared de ``ramp`` a lo largo ``along`` y a la cota ``z``: la curva de nivel de la cara general, desplazada el
    semiancho y el margen hacia la roca."""
    out, side, edge, _span = _outward(case, ramp)
    distance = edge + (z - FLOOR_Z_M) / HEIGHT_M * case.advance_m + half_width_m() + MARGIN_M
    return out * distance + side * along


def guide_points(case: Case = RNF, ramp: RampCase = RNF_RAMP) -> np.ndarray:
    """Los vértices de la guía de ``ramp`` (m, locales): tres tramos de un extremo a otro de su pared, con una revuelta en cada extremo intermedio."""
    span = _outward(case, ramp)[3]
    alongs = [span[k % 2] for k in range(LEGS + 1)]
    points = [_wall_point(case, ramp, alongs[0], ramp.start_m)]
    s = 0.0
    for k in range(1, LEGS + 1):
        point = _wall_point(case, ramp, alongs[k], provisional_z(s, ramp))
        for _ in range(20):  # el punto a la cota de su abscisa: unas pocas pasadas bastan (la pendiente en planta es de unos grados)
            point = _wall_point(case, ramp, alongs[k], provisional_z(s + float(np.hypot(*(point - points[-1]))), ramp))
        s += float(np.hypot(*(point - points[-1])))
        points.append(point)
    return np.asarray(points, dtype=np.float64)


def absolute(points: Any) -> np.ndarray:
    return np.asarray(points, dtype=np.float64).reshape(-1, 2) + np.array([WEST, SOUTH])


def guide_layer(lines: dict[str, np.ndarray]) -> Any:
    """La capa de líneas con una guía por rampa (locales), cada una con el nombre «guía <código>»."""
    names = tuple(lines)
    vector = _module("gis.vector")
    return vector.FeatureLayer("line", tuple(range(1, len(names) + 1)), tuple(((absolute(lines[name]),),) for name in names),
                               (vector.FieldColumn("nombre", "nombre", "TEXT"),), {"nombre": tuple(f"guía {name}" for name in names)})


def ramp_values(ramp: RampCase = RNF_RAMP, *, layer: str = LAYER, road_code: str = "pista_perf") -> dict[str, Any]:
    """Los valores de la rampa por guía de ``ramp`` (los de ``des.pitramp.*``) con su guía en la capa ``layer`` y el perfil de pista ``road_code``."""
    return {
        "type": "guide", "gradient_pct": GRADIENT_PCT, "road_profile": road_code, "guide": {"layer": layer, "feature": f"guía {ramp.code}"},
        "levels": {"start": "floor" if ramp.start_m == FLOOR_Z_M else ramp.start_m, "top": ramp.top_m}, "deviation_m": DEVIATION_M,
        "margin_m": MARGIN_M, "mode": "widen", "hump_m": 0.0,
        "landings": {"intermediate": [{"level": level, "length": LANDING_M} for level in ramp.landings_m], "final": None},
        "switchbacks": {"vertices": [2, 3], "inner_radius": SWITCHBACK_INNER_M, "widening": SWITCHBACK_WIDENING_M, "gradient_pct": 0.0}}


def ramp_def(ramp: RampCase = RNF_RAMP) -> Any:
    return _module("design.pit_ramp_def").check_ramp(ramp.code.upper(), ramp.code, ramp_values(ramp), max_gradient_pct=12.0, road_profile_name=ROAD_NAME)


def floor_ring(case: Case = RNF) -> np.ndarray:
    (x0, x1), (y0, y1) = case.floor_x, case.floor_y
    return absolute(((x0, y0), (x1, y0), (x1, y1), (x0, y1)))


def job(case: Case = RNF, ramps: tuple[RampCase, ...] = (RNF_RAMP,), *, lines: dict[str, np.ndarray] | None = None) -> Any:
    """El ``PitJob`` de la corta de ``case`` con las rampas por guía ``ramps`` (ninguna: la corta sin rampa) y sus guías (``lines``, locales por
    código; las de :func:`guide_points` sin ellas)."""
    pit_model, road_model = _module("design.pit_model"), _module("design.road_model")
    found = grid(case)
    shown = {ramp.code: guide_points(case, ramp) for ramp in ramps} if lines is None else lines
    layer = guide_layer(shown) if ramps else None
    request = pit_model.PitRequest(name="Corta perf", fields=road_model.LayerFields("gis_fea_fondos", "nombre"), mode="up", start="terreno",
                                   level_field="cota_m", ramps=tuple(ramp.code for ramp in ramps))
    return pit_model.PitJob(
        request=request, code="PIT-001", grid=found, start=np.full(found.shape, case.top_z_m), cut_allowed=np.ones(found.shape, bool),
        fill_allowed=np.zeros(found.shape, bool), untouchable=np.zeros(found.shape, bool),
        sources=(pit_model.PitSource("fondo", floor_ring(case), FLOOR_Z_M),),
        params=pit_model.PitParams(arc_tol_m=ARC_M, simplify_m=ARC_M), profile=bench_profile(case),
        road_profiles=(road(),), guides=tuple(pit_model.GuideRamp(ramp_def(ramp), layer, LAYER) for ramp in ramps))


def plain_job(case: Case = RNF) -> Any:
    """La misma corta sin rampa."""
    return job(case, ())


def moved_points() -> np.ndarray:
    """La guía de :data:`RNF_RAMP` con el vértice :data:`MOVED_VERTEX` movido :data:`MOVED_BY_M` hacia la roca (RNF-032-02)."""
    points = guide_points().copy()
    points[MOVED_VERTEX - 1] += _outward(RNF, RNF_RAMP)[0] * MOVED_BY_M
    return points


def moved_job() -> Any:
    return job(lines={RNF_RAMP.code: moved_points()})
