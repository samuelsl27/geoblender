# SPDX-License-Identifier: GPL-3.0-or-later
"""Un caso de avance para calibrar (spec 022, T14; CE-022-03): una capa horizontal homogénea con un frente por azimut.

Arma el :class:`~reserves.plan_model.AdvanceJob` de la calibración con los datos de ``tests.support.plan_data`` (el perfil
9/3,5/75/60, la columna de ocho unidades y los cuatro periodos de un año a 100.000 t/año) **sobre una rejilla de UTM**
(oeste 500.000 y norte 4.400.120 m, celdas de 0,5 m), para que las coordenadas absolutas pasen por float64. El dominio es
un rectángulo (por defecto, de 100 × 100 m, con la línea de arranque en su borde oeste y el azimut 90°: el frente avanza
hacia el este) y su suelo es la superficie de partida plana ``GROUND`` con la final plana ``FLOOR``; las unidades de la
columna se reparten **a partes iguales** entre las dos (``plan_data.column_bases``).

Las cuentas a mano de la calibración (:func:`hand_tonnes_per_width`, :func:`hand_position`) usan solo los oráculos de
``plan_data`` (la escalera a mano y la profundidad), nunca el código que se prueba: la profundidad excavada a la
distancia ``u`` detrás de la cresta, las toneladas útiles por m² de esa profundidad (unidad a unidad: las de arriba se
cortan enteras antes que las de abajo) y su integral a lo largo del azimut, con una cuadratura fina.
"""

from __future__ import annotations

import datetime
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from tests.support import plan_data as pdata
from tests.support.package import import_geoblender

model = import_geoblender("reserves.plan_model")
calendar = import_geoblender("reserves.advance_calendar")
materials = import_geoblender("reserves.materials")
surfaces = import_geoblender("reserves.surfaces")
params = import_geoblender("reserves.params")
polygons = import_geoblender("reserves.polygons")
gis_grid = import_geoblender("gis.grid")

ORIGIN_X = 500000.0
"""La x absoluta de la esquina local (0, 0) (m)."""
ORIGIN_Y = 4400000.0
"""La y absoluta de la esquina local (0, 0) (m)."""
STEP_M = 0.5
SIZE_M = 120.0
"""El lado de la rejilla (m): 240 × 240 celdas de 0,5 m."""
GROUND = 1100.0
"""La partida plana (m)."""
FLOOR = 1020.0
"""La final plana (m): una columna de 80 m, diez metros por unidad."""
WIDTH_M = 100.0
"""El ancho (norte-sur) del dominio (m)."""
LENGTH_M = 100.0
"""El largo (oeste-este) del dominio por defecto (m)."""
DOMAIN_X0 = 10.0
"""El borde oeste del dominio (m locales): ahí está la línea de arranque."""
DOMAIN_Y0 = 10.0
"""El borde sur del dominio (m locales)."""
PROFILE = pdata.FRONT_PROFILE
Z_REF = pdata.reference_level_by_hand(PROFILE, GROUND)
"""La cota de referencia del frente a mano: el ancla inmediatamente por encima del suelo."""


def make_grid() -> Any:
    return gis_grid.Grid(ORIGIN_X, ORIGIN_Y + SIZE_M, STEP_M, STEP_M, int(SIZE_M / STEP_M), int(SIZE_M / STEP_M))


def absolute(ring: np.ndarray) -> np.ndarray:
    """Un anillo en metros locales, en absolutos."""
    return ring + np.array([ORIGIN_X, ORIGIN_Y])


def rect(x0: float, x1: float, y0: float = DOMAIN_Y0, width: float = WIDTH_M) -> np.ndarray:
    return absolute(pdata.rect_ring(x0, y0, x1, y0 + width))


def make_column(*, loose_first: bool = False) -> Any:
    """La columna de ocho unidades de ``plan_data``: todas naturales e in situ (con ``loose_first``, la primera, que es útil,
    suelta), con la base de cada una (menos la última) como un dato del proyecto."""
    last = len(pdata.COLUMN) - 1
    units = []
    for number, item in enumerate(pdata.COLUMN):
        state = "loose" if (loose_first and number == 0) else "in_situ"
        base = None if number == last else surfaces.SurfaceRef(dataset=f"base_{item.code}", label=f"Base {item.code}")
        units.append(materials.Unit(item.code, item.code.upper(), "natural", "useful" if item.useful else "waste", state, base))
    return materials.MaterialColumn(tuple(units))


def make_params(*, density: bool = True, swell_factor: float = 1.0, skip: Sequence[str] = ()) -> dict[str, float]:
    """Las densidades y los K de ``plan_data`` por clave (``skip``: unidades sin densidad); ``swell_factor`` multiplica los K."""
    found: dict[str, float] = {}
    for item in pdata.COLUMN:
        if density and item.code not in skip:
            found[params.density_key(item.code)] = item.density_t_m3
        found[params.swell_key(item.code)] = item.swell * swell_factor
    return found


@dataclass(frozen=True, slots=True)
class Case:
    """Un caso: el ``job``, el ``plan`` y los ``targets`` del frente ``f1`` (los de ``front_targets``)."""

    job: Any
    plan: Any
    targets: tuple[Any, ...]
    front: str = "f1"


def make_plan(*, magnitude: str | None = None, production: float = 100000.0, years: Sequence[float] = (1.0, 1.0, 1.0, 1.0),
              phases: Sequence[str] = ("A",), azimuth: float | None = 90.0, tolerance_pct: float | None = None,
              mode: str | None = "azimuth", z_ref: float | None = None) -> Any:
    periods = tuple(model.Period(f"a{number}", f"A{number}", "years", years=value) for number, value in enumerate(years, start=1))
    shares = {period.code: 100.0 for period in periods}
    front = model.Front("f1", "Frente 1", tuple(phases), mode, azimuth, z_ref, shares=shares)
    values: dict[str, Any] = dict(start_date="2027-01-01", magnitude=magnitude, tolerance_pct=tolerance_pct, periods=periods, fronts=(front,))
    values["production_m3" if magnitude == "m3" else "production_t"] = production
    return model.Plan("p", "Plan", **values)


def make_case(*, magnitude: str | None = None, production: float = 100000.0, years: Sequence[float] = (1.0, 1.0, 1.0, 1.0),
              phases: Sequence[tuple[str, float, float, bool]] = (("A", DOMAIN_X0, DOMAIN_X0 + LENGTH_M, True),),
              column: bool = True, density: bool = True, skip_density: Sequence[str] = (), loose_first: bool = False,
              swell_factor: float = 1.0, tolerance_pct: float | None = None, min_thickness_m: float = 0.0,
              azimuth: float | None = 90.0, z_ref: float | None = None, mode: str | None = "azimuth",
              start: np.ndarray | None = None, final: np.ndarray | None = None, grid: Any = None) -> Case:
    """El caso: un frente ``f1`` con las ``phases`` ``(nombre, x₀, x₁, cuenta)`` como dominio (rectángulos de ``WIDTH_M`` de
    ancho, en locales), la línea de arranque en el borde oeste del dominio, el azimut ``azimuth`` y los cuatro periodos de
    un año a ``production`` (t/año o m³/año según ``magnitude``). ``column``/``density``/``skip_density``/``loose_first`` toman
    de la columna lo que se pide; ``start`` y ``final`` sustituyen al suelo y a la final planos."""
    grid = grid if grid is not None else make_grid()
    ground = np.full(grid.shape, GROUND) if start is None else np.array(start, dtype=np.float64)
    floor = np.full(grid.shape, FLOOR) if final is None else np.array(final, dtype=np.float64)
    plan = make_plan(magnitude=magnitude, production=production, years=years, phases=[name for name, *_ in phases], azimuth=azimuth,
                     tolerance_pct=tolerance_pct, mode=mode, z_ref=z_ref)
    domains = tuple(model.PhaseDomain(name, (polygons.Polygon(number, name, (rect(x0, x1),)),), counts)
                    for number, (name, x0, x1, counts) in enumerate(phases, start=1))
    first_x = min(x0 for _name, x0, _x1, _counts in phases)
    line = absolute(np.array([[first_x, DOMAIN_Y0], [first_x, DOMAIN_Y0 + WIDTH_M]]))
    front = model.FrontInput("f1", model.BenchSpec("p", PROFILE.h_m, PROFILE.face_deg, PROFILE.berm_m, PROFILE.anchor_m), floor, line)
    material = make_column(loose_first=loose_first) if column else None
    layers: dict[str, np.ndarray] = {}
    if column:
        for item, base in zip(pdata.COLUMN, pdata.column_bases(ground, floor)):
            if base is not None:
                layers[item.code] = base
    job = model.AdvanceJob(plan, grid, ground, domains, (front,), column=material, bases=layers,
                           params=make_params(density=density, swell_factor=swell_factor, skip=skip_density),
                           min_thickness_m=min_thickness_m)
    targets = calendar.front_targets(plan, calendar.schedule(plan))
    return Case(job, plan, targets)


# --- La cuenta a mano --------------------------------------------------------------------------------------------------


def useful_tonnes_per_m2(depth_m: float) -> float:
    """Las toneladas útiles por m² de una excavación de ``depth_m`` desde el suelo: cada unidad aporta su densidad por lo que
    se corta de su espesor (de arriba abajo, hasta agotarlo); ``plan_data.useful_tonnes_by_hand`` supone una columna que acaba
    en la profundidad, que aquí no es el caso."""
    thickness = (GROUND - FLOOR) / len(pdata.COLUMN)
    total = 0.0
    for number, item in enumerate(pdata.COLUMN):
        if item.useful:
            total += item.density_t_m3 * min(max(depth_m - number * thickness, 0.0), thickness)
    return total


def _profile_integral(step_m: float = 0.01, span_m: float = 320.0) -> tuple[np.ndarray, np.ndarray]:
    """La integral acumulada ``F(u) = ∫ toneladas por m²(profundidad(u)) du`` (t/m) y su abscisa (trapecios sobre una
    cuadratura de ``step_m`` m: la función es lineal a trozos)."""
    u = np.arange(-1.0, span_m, step_m)
    depth = np.array([pdata.depth_by_hand(float(value), PROFILE, Z_REF, GROUND, FLOOR) for value in u])
    thickness = (GROUND - FLOOR) / len(pdata.COLUMN)
    tonnes = np.zeros_like(depth)
    for number, item in enumerate(pdata.COLUMN):
        if item.useful:
            tonnes += item.density_t_m3 * np.clip(depth - number * thickness, 0.0, thickness)
    cumulative = np.concatenate([[0.0], np.cumsum(0.5 * (tonnes[1:] + tonnes[:-1]) * step_m)])
    return u, cumulative


_INTEGRAL: tuple[np.ndarray, np.ndarray] | None = None


def hand_tonnes_per_width(position_m: float, length_m: float = LENGTH_M, first_m: float = 0.0) -> float:
    """Las toneladas útiles por metro de ancho excavadas con la cresta en ``position_m``: la integral de las toneladas por m²
    de la profundidad a lo largo del dominio, de ``s = first_m`` a ``s = first_m + length_m`` (con ``s`` desde la línea de
    arranque), ``F(d − first_m) − F(d − first_m − length_m)``."""
    global _INTEGRAL
    if _INTEGRAL is None:
        _INTEGRAL = _profile_integral()
    u, cumulative = _INTEGRAL

    def at(value: float) -> float:
        return float(np.interp(value, u, cumulative))

    return at(position_m - first_m) - at(position_m - first_m - length_m)


def hand_position(target_t: float, *, width_m: float = WIDTH_M, length_m: float = LENGTH_M, first_m: float = 0.0) -> float:
    """La posición del frente (m) que excava ``target_t`` toneladas útiles (bisección sobre la cuenta a mano; la función es
    no decreciente y continua)."""
    low, high = first_m, first_m + length_m + 200.0
    for _ in range(80):
        mid = 0.5 * (low + high)
        if width_m * hand_tonnes_per_width(mid, length_m, first_m) < target_t:
            low = mid
        else:
            high = mid
    return 0.5 * (low + high)


def reachable_tonnes(length_m: float = LENGTH_M, width_m: float = WIDTH_M) -> float:
    """Las toneladas útiles de la columna entera bajo el dominio."""
    return width_m * length_m * useful_tonnes_per_m2(GROUND - FLOOR)


def hand_cubic_per_width(position_m: float, length_m: float = LENGTH_M, first_m: float = 0.0) -> float:
    """Los m³ por metro de ancho excavados con la cresta en ``position_m`` (integración exacta de ``plan_data``)."""
    return pdata.flat_volume_per_width_by_hand(PROFILE, Z_REF, GROUND, FLOOR, position_m - first_m - length_m, position_m - first_m)


def hand_position_m3(target_m3: float, *, width_m: float = WIDTH_M, length_m: float = LENGTH_M) -> float:
    low, high = 0.0, length_m + 200.0
    for _ in range(80):
        mid = 0.5 * (low + high)
        if width_m * hand_cubic_per_width(mid, length_m) < target_m3:
            low = mid
        else:
            high = mid
    return 0.5 * (low + high)


def end_dates(case: Case) -> list[datetime.date]:
    return [pdata.end_date_by_hand(datetime.date(2027, 1, 1), float(number), 365.25) for number in range(1, len(case.targets) + 1)]


# --- Varios frentes, dominios con huecos, arranques y contornos fijados (T15) ------------------------------------------------


@dataclass(frozen=True, slots=True)
class PhaseSpec:
    """Una fase de un dominio: su ``name``, sus anillos en metros locales (el primero, el exterior; los demás, sus huecos) y si ``counts``."""

    name: str
    rings: tuple[np.ndarray, ...]
    counts: bool = True


def rect_phase(name: str, x0: float, x1: float, y0: float = DOMAIN_Y0, y1: float = DOMAIN_Y0 + WIDTH_M, *,
               hole: tuple[float, float, float, float] | None = None, counts: bool = True) -> PhaseSpec:
    """Una fase rectangular (``x0..x1`` por ``y0..y1``, metros locales) con, si se pide, un hueco rectangular ``(x0, y0, x1, y1)`` (un obstáculo)."""
    rings = (pdata.rect_ring(x0, y0, x1, y1),) + (() if hole is None else (pdata.rect_ring(*hole),))
    return PhaseSpec(name, rings, counts)


@dataclass(frozen=True, slots=True)
class FrontSpec:
    """Un frente: su ``code``, sus ``phases`` (el dominio), su reparto (``shares``: un número o uno por periodo), su ``mode`` (``azimuth`` o ``distance``), su ``azimuth`` y su
    arranque ``start`` (metros locales, un punto o una línea; por defecto, la línea del borde oeste del dominio, ``start_x`` la corre a esa x)."""

    code: str
    phases: tuple[PhaseSpec, ...]
    shares: float | tuple[float, ...] = 100.0
    mode: str = "azimuth"
    azimuth: float | None = 90.0
    start: tuple[tuple[float, float], ...] | None = None
    start_x: float | None = None


@dataclass(frozen=True, slots=True)
class MultiCase:
    """Un plan con varios frentes: el ``job``, el ``plan`` y los ``fronts`` (las especificaciones)."""

    job: Any
    plan: Any
    fronts: tuple[FrontSpec, ...]

    def targets(self, front: str) -> tuple[Any, ...]:
        """Los objetivos del frente (``front_targets``)."""
        return tuple(item for item in calendar.front_targets(self.plan, calendar.schedule(self.plan)) if item.front == front)


def _bounds(front: FrontSpec) -> tuple[float, float, float, float]:
    points = np.concatenate([ring for phase in front.phases for ring in phase.rings])
    return float(points[:, 0].min()), float(points[:, 0].max()), float(points[:, 1].min()), float(points[:, 1].max())


def make_multi_case(fronts: Sequence[FrontSpec], *, years: Sequence[float] = (1.0, 1.0, 1.0, 1.0), production: float = 100000.0, magnitude: str | None = None,
                    tolerance_pct: float | None = None, z_ref: float | None = None, column: bool = True, fixed: Sequence[Any] = (),
                    periods: Sequence[Any] | None = None, density: bool = True, min_thickness_m: float = 0.0, grid: Any = None) -> MultiCase:
    """El caso de varios frentes sobre la capa horizontal (suelo ``GROUND``, final ``FLOOR``): cada uno con sus fases, su reparto y su arranque. ``fixed`` son los
    avances fijados (:func:`fixed_rect`); ``periods`` sustituye a los de ``years`` (un periodo «el resto», p. ej.); ``grid`` sustituye a la rejilla de 240 × 240 celdas
    de 0,5 m (el H1 de la T21 mide con 400.000 celdas de 1 m, con la esquina suroeste en ``(ORIGIN_X, ORIGIN_Y)``: las fases van siempre en metros locales desde ahí)."""
    grid = make_grid() if grid is None else grid
    ground = np.full(grid.shape, GROUND)
    floor = np.full(grid.shape, FLOOR)
    if periods is None:
        periods = tuple(model.Period(f"a{number}", f"A{number}", "years", years=value) for number, value in enumerate(years, start=1))
    periods = tuple(periods)
    plan_fronts, domains, inputs = [], [], []
    seen: set[str] = set()
    for spec in fronts:
        shares_by = (tuple(spec.shares) if isinstance(spec.shares, tuple) else (spec.shares,) * len(periods))
        plan_fronts.append(model.Front(spec.code, spec.code.upper(), tuple(phase.name for phase in spec.phases), spec.mode, spec.azimuth, z_ref,
                                       shares={period.code: value for period, value in zip(periods, shares_by, strict=True)}))
        for phase in spec.phases:
            if phase.name not in seen:
                seen.add(phase.name)
                domains.append(model.PhaseDomain(phase.name, (polygons.Polygon(len(domains) + 1, phase.name, tuple(absolute(ring) for ring in phase.rings)),), phase.counts))
        x_min, _x_max, y_min, y_max = _bounds(spec)
        if spec.start is not None:
            line = np.array(spec.start, dtype=np.float64)
        else:
            west = x_min if spec.start_x is None else spec.start_x
            line = np.array([[west, y_min], [west, y_max]])
        inputs.append(model.FrontInput(spec.code, model.BenchSpec("p", PROFILE.h_m, PROFILE.face_deg, PROFILE.berm_m, PROFILE.anchor_m), floor, absolute(line)))
    values: dict[str, Any] = dict(start_date="2027-01-01", magnitude=magnitude, tolerance_pct=tolerance_pct, periods=periods, fronts=tuple(plan_fronts))
    values["production_m3" if magnitude == "m3" else "production_t"] = production
    plan = model.Plan("p", "Plan", **values)
    material = make_column() if column else None
    layers: dict[str, np.ndarray] = {}
    if column:
        for item, base in zip(pdata.COLUMN, pdata.column_bases(ground, floor)):
            if base is not None:
                layers[item.code] = base
    job = model.AdvanceJob(plan, grid, ground, tuple(domains), tuple(inputs), column=material, bases=layers, fixed=tuple(fixed),
                           params=make_params(density=density), min_thickness_m=min_thickness_m)
    return MultiCase(job, plan, tuple(fronts))


def fixed_rect(front: str, period: str, x0: float, x1: float, y0: float, y1: float) -> Any:
    """Un avance fijado: el área avanzada es el rectángulo ``x0..x1`` por ``y0..y1`` (metros locales; puede salirse del dominio)."""
    return model.FixedAdvance(front, period, (polygons.Polygon(1, "fijado", (absolute(pdata.rect_ring(x0, y0, x1, y1)),)),))


# --- La cuenta a mano por celda (contornos y distancias) ---------------------------------------------------------------------------


_TABLE: tuple[np.ndarray, np.ndarray] | None = None
CELL_M2 = STEP_M * STEP_M


def tonnes_at(u: np.ndarray) -> np.ndarray:
    """Las toneladas útiles por m² de la excavación a la distancia ``u`` (m) detrás de la cresta de la escalera (negativa: delante, nada): las de la profundidad a mano
    (la escalera de ``plan_data`` y las unidades de arriba abajo como en :func:`useful_tonnes_per_m2`), de una tabla de 5 mm interpolada (la función es lineal a trozos)."""
    global _TABLE
    if _TABLE is None:
        grid_u = np.arange(-1.0, 420.0, 0.005)
        knots = pdata._stair_knots(PROFILE, Z_REF)  # los vértices de la escalera a mano: lineal entre ellos
        stair = np.interp(grid_u, [knot[0] for knot in knots], [knot[1] for knot in knots])
        depth = GROUND - np.maximum(FLOOR, np.minimum(GROUND, stair))
        thickness = (GROUND - FLOOR) / len(pdata.COLUMN)
        tonnes = np.zeros_like(depth)
        for number, item in enumerate(pdata.COLUMN):
            if item.useful:
                tonnes += item.density_t_m3 * np.clip(depth - number * thickness, 0.0, thickness)
        _TABLE = (grid_u, tonnes)
    return np.interp(np.asarray(u, dtype=np.float64), _TABLE[0], _TABLE[1])


def cell_centers() -> tuple[np.ndarray, np.ndarray]:
    """Los centros de las celdas de la rejilla del caso, en metros locales: ``(x, y)`` de forma ``(filas, columnas)`` (la fila 0 es la del norte)."""
    n = int(SIZE_M / STEP_M)
    x = (np.arange(n) + 0.5) * STEP_M
    y = SIZE_M - (np.arange(n) + 0.5) * STEP_M
    return np.meshgrid(x, y)


def inside_rect(x0: float, x1: float, y0: float, y1: float) -> np.ndarray:
    """La máscara (rejilla entera) de las celdas cuyo centro está dentro del rectángulo (alineado a la malla: la fracción es 0 o 1)."""
    x, y = cell_centers()
    return (x > x0) & (x < x1) & (y > y0) & (y < y1)


__all__ = [
    "CELL_M2", "DOMAIN_X0", "FLOOR", "GROUND", "LENGTH_M", "PROFILE", "WIDTH_M", "Z_REF", "Case", "FrontSpec", "MultiCase", "PhaseSpec", "absolute", "cell_centers",
    "fixed_rect", "hand_cubic_per_width", "hand_position", "hand_position_m3", "hand_tonnes_per_width", "inside_rect", "make_case", "make_multi_case",
    "reachable_tonnes", "rect_phase", "tonnes_at", "useful_tonnes_per_m2",
]
