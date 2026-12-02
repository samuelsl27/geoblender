# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos de prueba de las fases y los avances (spec 022, T01; plan 022 §5.1, §7.1 y §7.3; CE-022-01 a 06; E1 a E6).

Todo es sintético (ningún dato de cliente), en coordenadas **locales** (m desde la esquina suroeste; ``x`` al este,
``y`` al norte; la fila 0 de una rejilla es el norte) y float64. Cada función que da un array da uno **nuevo**. No
importa el código que prueba (``reserves``, ``design``): los oráculos son de fuerza bruta o de integración exacta, para
que una prueba compare dos maneras de hacer la misma cuenta. Las cuentas de la docstring de cada constante están hechas
a mano; las comprueba ``tests/unit/reserves/test_plan_data.py`` otra vez, de otra manera.

- **Los recintos** (:func:`enclosure_200`, :func:`enclosure_40ha`): un cuadrado de 200 × 200 m (40.000 m²; CE-022-01 y
  02) y un rectángulo de 800 × 500 m (:data:`ENCLOSURE_40HA_M2` = 400.000 m², las 40 ha de RNF-022-01 y 02).
- **Las marcas** (:func:`marks_five`, :func:`marks_mixed`, :func:`marks_twenty`): cinco marcas (cuatro cuadrados de
  60 m en las esquinas y un punto central con el papel «resto»), una de cada clase (polígono, punto y línea) y veinte
  rectángulos disjuntos en las 40 ha.
- **La capa dibujada** (:func:`drawn_layer`): cuatro fases A, B, C y D que se reparten el cuadrado de 200 m, con **un
  hueco de 4,5 m²** (una muesca de 1,5 × 3 m de A contra B), **un solape de 2,5 m²** (una lengüeta de 2,5 × 1 m de C
  dentro de D) y **un área vieja** (el campo de B vale 9.998,40 m² y su geometría, 10.000 m²) (CE-022-02).
  ``defects=False`` da la misma partición limpia.
- **Los oráculos de la malla** (:func:`hand_dilate`, :func:`hand_erode`, :func:`hand_nearest_label`,
  :func:`hand_components`): fuerza bruta de las reglas de las fases (T05 y T06), con el disco ``dx² + dy² ≤ r²`` en
  celdas.
- **El perfil del frente** (:data:`FRONT_PROFILE`): h = 9 m, α = 75°, B = 3,5 m, con el ancla en 1.004 m. **Son valores de
  prueba inventados; ninguno es un valor por defecto del producto** (HIPÓTESIS).
- **La escalera a mano** (:func:`stair_by_hand`, :func:`reference_level_by_hand`, :func:`depth_by_hand`,
  :func:`flat_volume_per_width_by_hand`): la escalera rígida del plan (A8) con su cresta del banco más alto en ``u = 0``
  y cara primero (la cara de 2,4115 m de huella y la berma de 3,5 m), por tramos, sin ``bench_cut``; la profundidad
  excavada de una capa horizontal y su volumen por metro de ancho por **integración exacta** del perfil (CE-022-03).
- **La columna** (:data:`COLUMN`, :func:`column_bases`, :func:`useful_tonnes_by_hand`, :func:`waste_swollen_by_hand`): ocho
  unidades de igual espesor, seis útiles y dos estériles (u2 y u5), con densidad y K de prueba (HIPÓTESIS).
- **El plan** (:func:`four_periods_proportional`, :func:`two_fronts_5050`, :func:`end_date_by_hand`): cuatro periodos de
  un año a 100.000 t/año, dos frentes 50/50 y el calendario a mano con el año de 365,25 días (S-3) y el redondeo al día
  más próximo, **la mitad hacia arriba**.
"""

from __future__ import annotations

import datetime
import math
from collections import deque
from dataclasses import dataclass

import numpy as np

# --- Geometría de las marcas y los recintos ----------------------------------------------------------------------

ENCLOSURE_SIDE_M = 200.0
"""El lado del recinto de CE-022-01 y 02 (m)."""
ENCLOSURE_40HA_SIZE_M: tuple[float, float] = (800.0, 500.0)
"""El recinto de 40 ha (m): 800 × 500."""
ENCLOSURE_40HA_M2 = 400000.0
"""El área del recinto de 40 ha (m²): 800 × 500."""
HOLE_M2 = 4.5
"""El hueco de la capa dibujada (m²): la muesca de 1,5 × 3 m de la fase A."""
OVERLAP_M2 = 2.5
"""El solape de la capa dibujada (m²): la lengüeta de 2,5 × 1 m de la fase C dentro de la D."""
STALE_PHASE = "B"
"""La fase cuyo campo de área está desfasado."""
STALE_AREA_M2 = 9998.4
"""El campo de área viejo de B (m²): su geometría mide 10.000 m²."""


def rect_ring(x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    """El rectángulo ``[x0, x1] × [y0, y1]`` como anillo abierto antihorario, float64 ``(4, 2)``."""
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=np.float64)


def area_of(ring: np.ndarray) -> float:
    """El área con signo de un anillo (fórmula de la lazada)."""
    x, y = ring[:, 0], ring[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def enclosure_200() -> np.ndarray:
    """El recinto de 200 × 200 m (40.000 m²), antihorario."""
    return rect_ring(0.0, 0.0, ENCLOSURE_SIDE_M, ENCLOSURE_SIDE_M)


def enclosure_40ha() -> np.ndarray:
    """El recinto de 800 × 500 m (400.000 m²), antihorario."""
    return rect_ring(0.0, 0.0, *ENCLOSURE_40HA_SIZE_M)


@dataclass(frozen=True, slots=True)
class Mark:
    """Una marca de fase: ``name``, ``order`` (la prioridad: gana el menor), ``role`` (texto de la persona), ``counts``
    (cuenta para la producción, D-15), ``rest`` (el papel «resto»), ``kind`` (``polygon``, ``point`` o ``line``) y
    ``parts`` (los anillos, el punto ``(1, 2)`` o la línea ``(k, 2)``; locales, float64)."""

    name: str
    order: int
    role: str
    counts: bool
    rest: bool
    kind: str
    parts: tuple[np.ndarray, ...]


def marks_five() -> tuple[Mark, ...]:
    """Las cinco marcas de CE-022-01: cuatro cuadrados de 60 m en las esquinas del recinto de 200 m y un punto central
    con el papel «resto»."""
    corners = ((10.0, 10.0), (130.0, 10.0), (10.0, 130.0), (130.0, 130.0))
    marks = [Mark(f"F{i + 1}", i + 1, "explotación", True, False, "polygon", (rect_ring(x, y, x + 60.0, y + 60.0),))
             for i, (x, y) in enumerate(corners)]
    marks.append(Mark("Resto", 5, "restauración", True, True, "point", (np.array([[100.0, 100.0]]),)))
    return tuple(marks)


def marks_mixed() -> tuple[Mark, ...]:
    """Una marca de cada clase en el recinto de 200 m: un polígono, un punto y una línea."""
    return (
        Mark("P1", 1, "explotación", True, False, "polygon", (rect_ring(10.0, 10.0, 70.0, 70.0),)),
        Mark("P2", 2, "acopio", True, False, "point", (np.array([[150.0, 150.0]]),)),
        Mark("P3", 3, "restauración", False, False, "line", (np.array([[20.0, 180.0], [180.0, 180.0]]),)),
    )


def marks_twenty() -> tuple[Mark, ...]:
    """Veinte marcas disjuntas en las 40 ha (800 × 500 m): cinco columnas de 160 m por cuatro filas de 125 m, cada
    marca el rectángulo de su casilla recortado 10 m por cada lado."""
    marks = []
    for row in range(4):
        for col in range(5):
            x0, y0 = col * 160.0, row * 125.0
            index = row * 5 + col + 1
            marks.append(Mark(f"F{index:02d}", index, "explotación", True, False, "polygon",
                              (rect_ring(x0 + 10.0, y0 + 10.0, x0 + 150.0, y0 + 115.0),)))
    return tuple(marks)


# --- La capa de fases dibujada ---------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DrawnPhase:
    """Una fase dibujada: ``name``, su anillo (local, antihorario, abierto) y el campo de área ``area_field_m2``."""

    name: str
    ring: np.ndarray
    area_field_m2: float


@dataclass(frozen=True, slots=True)
class DrawnLayer:
    """La capa dibujada: sus fases, y el hueco y el solape sembrados (``hole_m2`` y ``overlap_m2``; 0 sin defectos)."""

    phases: tuple[DrawnPhase, ...]
    hole_m2: float
    overlap_m2: float


def drawn_layer(*, defects: bool = True) -> DrawnLayer:
    """Las cuatro fases A (SO), B (SE), C (NO) y D (NE) del recinto de 200 m. Con ``defects``: la muesca de 1,5 × 3 m
    de A contra B (hueco de 4,5 m²), la lengüeta de 2,5 × 1 m de C dentro de D (solape de 2,5 m²) y el campo de área
    de B desfasado (9.998,40 m² frente a 10.000). Sin ellos, la partición exacta con los campos exactos."""
    if defects:
        a = np.array([[0, 0], [100, 0], [100, 40], [98.5, 40], [98.5, 43], [100, 43], [100, 100], [0, 100]], float)
        c = np.array([[0, 100], [100, 100], [100, 150], [102.5, 150], [102.5, 151], [100, 151], [100, 200],
                      [0, 200]], float)
    else:
        a = rect_ring(0.0, 0.0, 100.0, 100.0)
        c = rect_ring(0.0, 100.0, 100.0, 200.0)
    b = rect_ring(100.0, 0.0, 200.0, 100.0)
    d = rect_ring(100.0, 100.0, 200.0, 200.0)
    phases = []
    for name, ring in (("A", a), ("B", b), ("C", c), ("D", d)):
        field = STALE_AREA_M2 if (defects and name == STALE_PHASE) else abs(area_of(ring))
        phases.append(DrawnPhase(name, ring, field))
    return DrawnLayer(tuple(phases), HOLE_M2 if defects else 0.0, OVERLAP_M2 if defects else 0.0)


# --- Los oráculos de la malla (fuerza bruta) ------------------------------------------------------------------------


def _disc(radius_cells: float) -> list[tuple[int, int]]:
    reach = int(math.floor(radius_cells + 1e-9))
    return [(dy, dx) for dy in range(-reach, reach + 1) for dx in range(-reach, reach + 1)
            if dx * dx + dy * dy <= radius_cells * radius_cells + 1e-9]


def hand_dilate(mask: np.ndarray, radius_cells: float) -> np.ndarray:
    """La dilatación de ``mask`` con el disco de ``radius_cells`` celdas, celda a celda."""
    out = np.zeros(mask.shape, bool)
    disc = _disc(radius_cells)
    for row, col in zip(*np.nonzero(mask)):
        for dy, dx in disc:
            r, c = row + dy, col + dx
            if 0 <= r < mask.shape[0] and 0 <= c < mask.shape[1]:
                out[r, c] = True
    return out


def hand_erode(mask: np.ndarray, radius_cells: float) -> np.ndarray:
    """La erosión de ``mask`` con el disco de ``radius_cells`` celdas (lo de fuera de la malla no es del conjunto)."""
    out = np.zeros(mask.shape, bool)
    disc = _disc(radius_cells)
    for row in range(mask.shape[0]):
        for col in range(mask.shape[1]):
            out[row, col] = all(0 <= row + dy < mask.shape[0] and 0 <= col + dx < mask.shape[1]
                                and mask[row + dy, col + dx] for dy, dx in disc)
    return out


def hand_nearest_label(labels: np.ndarray) -> np.ndarray:
    """A cada celda, la etiqueta (≠ 0) de la celda etiquetada más próxima (distancia euclídea; empate, la menor)."""
    found = np.argwhere(labels != 0)
    out = np.zeros(labels.shape, labels.dtype)
    for row in range(labels.shape[0]):
        for col in range(labels.shape[1]):
            best = None
            for r, c in found:
                key = ((row - r) ** 2 + (col - c) ** 2, int(labels[r, c]))
                if best is None or key < best:
                    best = key
            out[row, col] = 0 if best is None else best[1]
    return out


def hand_components(mask: np.ndarray) -> list[int]:
    """Los tamaños (celdas) de las componentes 4-conexas de ``mask``, en el orden en que se encuentran."""
    seen = np.zeros(mask.shape, bool)
    sizes: list[int] = []
    for start in zip(*np.nonzero(mask)):
        if seen[start]:
            continue
        queue, size = deque([start]), 0
        seen[start] = True
        while queue:
            r, c = queue.popleft()
            size += 1
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (r + dr, c + dc)
                if 0 <= n[0] < mask.shape[0] and 0 <= n[1] < mask.shape[1] and mask[n] and not seen[n]:
                    seen[n] = True
                    queue.append(n)
        sizes.append(size)
    return sizes


# --- El perfil y la escalera a mano --------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FrontProfile:
    """Un perfil de banco de prueba: altura ``h_m``, cara ``face_deg``, berma ``berm_m`` y ancla ``anchor_m`` (m).
    **Valores de prueba, no del producto.**"""

    h_m: float
    face_deg: float
    berm_m: float
    anchor_m: float

    @property
    def foot_m(self) -> float:
        """La huella horizontal de una cara: ``h / tan α``."""
        return self.h_m / math.tan(math.radians(self.face_deg))

    @property
    def run_m(self) -> float:
        """El avance de un banco: ``h / tan α + B``."""
        return self.foot_m + self.berm_m

    @property
    def general_tan(self) -> float:
        """La tangente del talud general: ``h / avance``."""
        return self.h_m / self.run_m


FRONT_PROFILE = FrontProfile(h_m=9.0, face_deg=75.0, berm_m=3.5, anchor_m=1004.0)
"""El frente de prueba (9 m, 75°, 3,5 m), con el ancla en 1.004 m: avance 5,9115 m."""
BENCHES_MAX = 80
"""Los bancos que recorre :func:`stair_by_hand` (de sobra para 90 m de desnivel)."""


def reference_level_by_hand(profile: FrontProfile, max_ground_m: float) -> float:
    """La cota de referencia del frente: el ancla ``z₀ + n·h`` inmediatamente por encima (o igual) del máximo de la
    partida."""
    n = math.ceil((max_ground_m - profile.anchor_m) / profile.h_m)
    return profile.anchor_m + n * profile.h_m


def _stair_knots(profile: FrontProfile, z_ref: float) -> list[tuple[float, float]]:
    knots = [(0.0, z_ref)]
    for j in range(BENCHES_MAX):
        start = j * profile.run_m
        level = z_ref - j * profile.h_m
        knots.append((start + profile.foot_m, level - profile.h_m))  # el pie de la cara
        knots.append((start + profile.run_m, level - profile.h_m))   # el final de la berma
    return knots


def stair_by_hand(u: float, profile: FrontProfile, z_ref: float) -> float:
    """La cota de la escalera rígida a la distancia ``u`` detrás de la cresta del banco más alto: ``z_ref`` para
    ``u ≤ 0``; después, la cara de cada banco (de ``z_ref − j·h`` a ``z_ref − (j + 1)·h`` en ``foot`` metros) y su
    berma de ``B`` metros a esa cota."""
    if u <= 0.0:
        return z_ref
    knots = _stair_knots(profile, z_ref)
    for (u0, z0), (u1, z1) in zip(knots, knots[1:]):
        if u <= u1:
            return z0 + (z1 - z0) * (u - u0) / (u1 - u0) if u1 > u0 else z1
    return knots[-1][1]


def depth_by_hand(u: float, profile: FrontProfile, z_ref: float, ground_m: float, floor_m: float) -> float:
    """La profundidad excavada (m) en una capa horizontal a ``ground_m`` con la final a ``floor_m``:
    ``ground − máx(floor, mín(ground, escalera))``."""
    return ground_m - max(floor_m, min(ground_m, stair_by_hand(u, profile, z_ref)))


def flat_volume_per_width_by_hand(profile: FrontProfile, z_ref: float, ground_m: float, floor_m: float,
                                  u_lo: float, u_hi: float) -> float:
    """El volumen excavado por metro de ancho (m³/m) entre ``u_lo`` y ``u_hi`` por integración **exacta** de la
    profundidad (lineal a trozos: se parte en los vértices de la escalera y en los cruces con el terreno y la final)."""
    cuts = {u_lo, u_hi}
    knots = _stair_knots(profile, z_ref)
    cuts.update(u for u, _ in knots if u_lo < u < u_hi)
    if u_lo < 0.0 < u_hi:
        cuts.add(0.0)
    ordered = sorted(cuts)
    extra: set[float] = set()
    for a, b in zip(ordered, ordered[1:]):
        za, zb = stair_by_hand(a, profile, z_ref), stair_by_hand(b, profile, z_ref)
        for level in (ground_m, floor_m):
            if (za - level) * (zb - level) < 0.0:
                extra.add(a + (b - a) * (level - za) / (zb - za))
    ordered = sorted(cuts | extra)
    total = 0.0
    for a, b in zip(ordered, ordered[1:]):
        da = depth_by_hand(a, profile, z_ref, ground_m, floor_m)
        db = depth_by_hand(b, profile, z_ref, ground_m, floor_m)
        total += 0.5 * (da + db) * (b - a)
    return total


# --- La columna de materiales ----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ColumnUnit:
    """Una unidad de la columna de prueba: ``code``, si es útil, su densidad (t/m³) y su K (—). **HIPÓTESIS de
    prueba.**"""

    code: str
    useful: bool
    density_t_m3: float
    swell: float


COLUMN: tuple[ColumnUnit, ...] = (
    ColumnUnit("u1", True, 2.20, 1.20), ColumnUnit("u2", False, 2.00, 1.25),
    ColumnUnit("u3", True, 2.30, 1.20), ColumnUnit("u4", True, 2.40, 1.22),
    ColumnUnit("u5", False, 1.90, 1.30), ColumnUnit("u6", True, 2.50, 1.18),
    ColumnUnit("u7", True, 2.60, 1.15), ColumnUnit("u8", True, 2.55, 1.15),
)
"""Ocho unidades de igual espesor (un octavo de la columna cada una), de arriba abajo: seis útiles y dos estériles
(u2 y u5)."""


def column_bases(start: np.ndarray, final: np.ndarray) -> tuple[np.ndarray | None, ...]:
    """Las bases de las ocho unidades (la última, ``None``): la columna entre ``start`` y ``final`` partida en ocho
    espesores iguales. Arrays nuevos."""
    n = len(COLUMN)
    return tuple(start - (k + 1) * (start - final) / n if k < n - 1 else None for k in range(n))


def useful_tonnes_by_hand(depth_m: float) -> float:
    """Las toneladas útiles por m² de una excavación de ``depth_m`` (un octavo de la profundidad por unidad)."""
    return sum(depth_m / len(COLUMN) * u.density_t_m3 for u in COLUMN if u.useful)


def waste_swollen_by_hand(depth_m: float) -> float:
    """El estéril esponjado (m³ por m²) de una excavación de ``depth_m``: el espesor de cada unidad estéril por su K."""
    return sum(depth_m / len(COLUMN) * u.swell for u in COLUMN if not u.useful)


# --- El plan ---------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PeriodData:
    """Un periodo «por duración»: ``name`` y ``years``."""

    name: str
    years: float


@dataclass(frozen=True, slots=True)
class FrontShare:
    """Un frente y su reparto constante (%)."""

    code: str
    share_pct: float


@dataclass(frozen=True, slots=True)
class PlanData:
    """Un plan de prueba: periodos, producción (t/año), fecha de inicio y días por año."""

    periods: tuple[PeriodData, ...]
    production_t_year: float
    start: datetime.date
    days_per_year: float

    def cumulative_targets(self) -> list[float]:
        """El objetivo acumulado (t) al final de cada periodo: ``producción × años``, acumulado."""
        out, total = [], 0.0
        for period in self.periods:
            total += self.production_t_year * period.years
            out.append(total)
        return out

    def cumulative_targets_of(self, front: FrontShare) -> list[float]:
        """El objetivo acumulado (t) de un frente con reparto constante."""
        return [value * front.share_pct / 100.0 for value in self.cumulative_targets()]


def four_periods_proportional() -> PlanData:
    """Cuatro periodos de un año a 100.000 t/año desde 2027-01-01, con el año de 365,25 días (S-3)."""
    return PlanData(tuple(PeriodData(f"A{i}", 1.0) for i in range(1, 5)), 100000.0, datetime.date(2027, 1, 1), 365.25)


def two_fronts_5050() -> tuple[FrontShare, ...]:
    """Dos frentes que reparten cada periodo al 50 %."""
    return (FrontShare("F1", 50.0), FrontShare("F2", 50.0))


def end_date_by_hand(start: datetime.date, years: float, days_per_year: float) -> datetime.date:
    """La fecha de fin de ``years`` años desde ``start``: ``start + ⌊años × días por año + 0,5⌋`` días (al día más
    próximo, la mitad hacia arriba)."""
    return start + datetime.timedelta(days=math.floor(years * days_per_year + 0.5))
