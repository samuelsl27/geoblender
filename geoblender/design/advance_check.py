# SPDX-License-Identifier: GPL-3.0-or-later
"""Las comprobaciones de un avance (spec 022, T19 y T20; RF-022-18, RF-022-19, RF-022-21; plan 022 A13; ADR-0034; CE-022-06).

Es la tercera pieza de ``design`` que ``reserves`` puede llamar (``advance_surface``, ``advance_distance`` y ``advance_check``): **solo habla de arrays y de números** (el MDT, la
excavación, la partida, la final, el dominio y las superficies declaradas son rejillas de la misma forma; el oeste, el norte y el lado de la celda, números) y da **hallazgos**
(:class:`CheckFinding`) que **nunca corrigen** nada: ninguna superficie se modifica. Una celda sin dato (``NaN`` o infinito) no cuenta en ninguna comprobación.

Cada hallazgo es una **componente 4-conexa** de celdas (:func:`design.grids.label_components`) con su lugar (la celda más desfavorable, en absolutas —float64— y en locales; el
centroide en locales y su caja de filas y columnas), su área (m²) y, donde aplica, su volumen (m³), su diferencia máxima (m), su valor y su límite. Los **locales** son metros desde la
esquina noroeste de la rejilla: ``x`` hacia el este e ``y`` hacia el norte (negativa hacia el sur).

- **Excavación fuera de lugar** (:func:`dig_outside_steps`; RF-022-18; ``dig_outside``). Las celdas con la excavación ``E`` **por debajo de la final** (``E < final − e``) o excavada
  (``E < partida − e``) **fuera del dominio** del frente, con ``e`` el espesor mínimo de la 012 (``res.verify.min_thickness_m``). La diferencia de una celda es ``final − E`` (por debajo
  de la final) o ``partida − E`` (fuera del dominio; la mayor si son las dos); el volumen, su suma por el área de celda.
- **El MDT que sube sin relleno** (:func:`mdt_rises_steps`; RF-022-18; ``mdt_rises``). Las celdas con ``MDT − partida > e`` (estricto) donde **ninguna superficie declarada** (relleno,
  escombrera ni la capa de la restauración; una superficie con dato o una máscara) tiene dato. Diferencia = ``MDT − partida``.
- **Paredes** (:func:`walls_steps`; RF-022-19; ``wall``). Las celdas **con movimiento** (``|MDT − partida| > e``: el terreno natural más empinado que la cara no es una pared) cuya
  inclinación de celda (la mayor a sus 8 vecinas con dato, :func:`design.report.max_tangents`, la del informe de la 013) pasa de ``face_deg + tolerance_deg`` (la cara del perfil, un
  número o un mapa por celda, más la tolerancia de cara de la 013 ``des.tolerance.face_deg``). Son las paredes verticales de los cosidos entre el frente, la corta, el relleno y la
  restauración: la escalera rígida (pendiente ≤ tan α) no las tiene. La comparación se hace en grados con ``ANGLE_EPS_DEG`` (10⁻⁹°) de holgura: **el redondeo de la coma flotante no
  hace una pared** y una pared en el límite exacto no sale. Valor = la inclinación máxima (°); límite = la de esa celda; longitud = celdas por el lado de la celda (aproximada).
- **Bermas estrechas** (:func:`narrow_berms_steps`; RF-022-19; ``berm_narrow``). Con las **cotas reales** de las bermas del MDT (:func:`design.berms.berms_steps`, RF-013-28: celdas a
  ≤ 10⁻⁶ m de una cota de ancla ``z₀ + n·h`` con una vecina de fila o de columna a la misma cota y con movimiento; **las celdas declaradas no cuentan**) y por cada cota real
  (agrupada a 10⁻⁶ m) y ancho de berma ``B`` del perfil, una berma que **no sobrevive a la apertura** (:func:`design.morphology.opening`, disco exacto) con un disco de radio
  ``B/2 − media celda`` es un tramo estrecho: la tolerancia de media celda es la del propio muestreo (una berma de 10 celdas tiene 9, 10 u 11 centros a la cota). Las celdas perdidas a
  menos de ``(√2 − 1)·r + 1,5`` celdas de lo que sobrevive son el **redondeo de las esquinas y de los extremos** de la berma, no una franja (como en la T06): un tramo estrecho ha de
  tener más de ≈ 3 m de largo para salir. Valor = el ancho medido del tramo (m; ``(2k + 1)`` celdas con ``k`` el mayor alcance del disco que cabe: a menos de una celda por debajo);
  límite = ``B``; cota = la real de la berma; longitud = área / ancho (aproximada). Sin ``B`` (``NaN``) o con ``B`` menor que :data:`MIN_BERM_CELLS` celdas (tres) no se comprueba: :func:`berm_unchecked` lo dice, para que quien llama avise de que esa berma queda sin comprobar (A-5).
- **Bancos sin berma comunicada** (:func:`unreached_benches_steps`; RF-022-21, P2; ``bench_unreached``). Con las mismas **cotas reales de berma** que las bermas estrechas (un banco
  es una cota real, agrupada a 10⁻⁶ m: ``z₀ + n·h``; ``n`` es el número del banco) y una máscara **de lo alcanzable** (``reachable``, la accesibilidad de la 017: celdas transitables
  conectadas a un punto de entrada; **si falta se rechaza, no se supone**), un banco con celdas de berma y **ninguna alcanzable** es un hallazgo (su cota, su ``n``, el número de
  celdas y el área de **todas** sus celdas de berma, su lugar: la primera en el orden de la rejilla, y su centroide y su caja). Un tramo de berma está comunicado si alguna de sus
  celdas es alcanzable (A11 de la 017): basta una celda alcanzable del banco para que el banco lo esté. **Un banco sin berma no se da**: no hay nada que comunicar. Los hallazgos van por
  cota de menor a mayor.
- **Curvas de pista sobre relleno** (:func:`turn_curves_steps`; RF-022-21, P2, D-18; ``curve_on_fill``). Cada pista es el eje por estaciones (``x``, ``y`` y el radio en cada estación:
  ``NaN``, infinito o ≤ 0 es una recta; las estaciones seguidas con el mismo radio —a 10⁻⁹ m— son **una curva**, así que dos arcos contiguos del mismo radio y sentido contrario sin
  recta entre ellos se ven como una; ``Axis.sample`` da el eje cada metro: una curva más corta que el paso de las estaciones puede no tener ninguna). Una curva de **radio no mayor
  que el radio de revuelta** (``turn_radius_m``, con 10⁻⁹ m de holgura: el redondeo no la salva) cuya sección pisa el **relleno o la escombrera** (``fill``: una máscara; :func:`raised_cells`
  la arma con una superficie declarada o la restauración, de este avance o de uno anterior) es un hallazgo: el radio, el de revuelta, la longitud sobre relleno (m: cada tramo entre
  estaciones cuenta por la media de las dos estaciones sobre relleno), su pista y su número de curva (desde 1) y el lugar (la primera estación sobre relleno, como celda). La sección es el
  eje con ``half_width_m`` a cada lado (medio ancho de la calzada, m, sin valor por defecto; 0 = solo el eje): el relleno se **dilata** ese radio (un disco, que cubre la sección en
  cualquier rumbo). ``cells`` y ``area_m2`` son las celdas distintas que pisan las estaciones sobre relleno. **Sin pistas, ningún hallazgo**; no hace falta la máscara de lo alcanzable.
- **La entrada única** (:func:`check_steps`, :func:`check`): las cuatro de la T19, **en este orden** (los tipos de :data:`KINDS`) y dentro de cada tipo por la primera celda de cada
  componente en el orden de la rejilla (fila a fila; las bermas, antes por cota de menor a mayor): el mismo orden y los mismos bits siempre. **Las dos de la T20** (:data:`ACCESS_KINDS`)
  van detrás y solo si se pide con ``reachable`` (en cuanto se da algún argumento de la accesibilidad hace falta; las curvas, además, si hay pistas, con ``fill``, ``turn_radius_m`` y
  ``half_width_m``); sin ellos, el resultado es el de la T19, bit a bit.

**Por pasos** (≤ 0,05 s cada ``next``; cancelable: cerrar el generador no deja nada, las entradas no se modifican). Rejillas enteras de la misma forma: ``reserves`` extiende a la
rejilla las superficies que tienen ventana. Las celdas han de ser cuadradas (``cell_m``).

Ninguna cifra mínima, tolerancia ni ancho lleva valor por defecto (D-7): los lee quien llama de los parámetros del proyecto (``res.verify.min_thickness_m``, ``des.tolerance.face_deg``)
y del perfil de cada frente. Python puro (nivel 8), con numpy; no importa ``reserves`` ni ``bl``.
"""

from __future__ import annotations

import math
from collections.abc import Generator, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..core.project.model import Progress
from ..gis.grid import Grid
from ..gis.masks.compile import STEP_BUDGET_S
from .berms import Berms, BermScope, berms_steps
from .grids import Labels, label_components_steps
from .morphology import dilate_steps, erode_steps, opening_steps
from .report import max_tangents, moved_cells, padded_rows

__all__ = [
    "ACCESS_KINDS",
    "KINDS",
    "MIN_BERM_CELLS",
    "CheckFinding",
    "berm_unchecked",
    "check",
    "check_steps",
    "dig_outside_steps",
    "mdt_rises_steps",
    "narrow_berms_steps",
    "raised_cells",
    "turn_curves_steps",
    "unreached_benches_steps",
    "walls_steps",
]

KINDS: tuple[str, ...] = ("dig_outside", "mdt_rises", "wall", "berm_narrow")
"""Los tipos de hallazgo de la T19, en el orden en que los da :func:`check`."""
ACCESS_KINDS: tuple[str, ...] = ("bench_unreached", "curve_on_fill")
"""Los de la accesibilidad (T20, RF-022-21), detrás de los de :data:`KINDS` y solo si se piden."""
RADIUS_EPS_M = 1e-9
"""La holgura (m) con que se compara el radio de una curva con el de revuelta y con que dos estaciones tienen «el mismo radio»."""
_RADIUS_UNITS = 1_000_000_000
_RADIUS_CAP_M = 1e9
BAND_CELLS = 100_000
"""Las celdas de una banda de filas (una unidad de trabajo: unos pocos milisegundos de numpy)."""
ANGLE_EPS_DEG = 1e-9
"""La holgura (°) con que se compara una inclinación con su límite: el redondeo no hace una pared."""
_LEVEL_UNITS = 1_000_000
"""Las cotas de berma se agrupan redondeadas a 10⁻⁶ m."""
_WIDTH_UNITS = 1_000_000_000
"""Los anchos de berma se agrupan redondeados a 10⁻⁹ m."""
MIN_BERM_CELLS = 3
"""Las celdas que ha de medir una berma para que se pueda comprobar su ancho: el disco de la apertura (radio ``B/2`` menos media celda) ha de caber, y con menos de tres celdas no cabe una celda entera de radio."""


@dataclass(frozen=True, slots=True)
class CheckFinding:
    """Un hallazgo de un avance: su ``kind`` (uno de :data:`KINDS`), las ``cells`` de su componente, la celda más desfavorable ``cell`` (fila, columna; la primera en el orden de la
    rejilla si empatan), su ``box`` (``fila_primera, fila_siguiente_a_la_última, columna_primera, columna_siguiente_a_la_última``), ``local`` (el centro de esa celda) y ``centroid``
    (el de la componente) en locales (m desde la esquina noroeste: x al este, y al norte, negativa al sur), su ``place`` (el centro de esa celda en absolutas, float64) y su
    ``area_m2``; y, según el tipo, su ``length_m``, su ``volume_m3``, su ``max_diff_m``, su ``value`` (la inclinación de una pared en °, el ancho de una berma en m, el radio de una
    curva en m), su ``limit`` (lo que pasa: la cara más la tolerancia en °, el ancho de la berma del perfil en m, el radio de revuelta en m) y la cota real de su berma ``level_m``.
    De la accesibilidad (T20): ``bench`` (el ``n`` de la cota de banco ``z₀ + n·h``) y, de una curva, su ``road`` (la pista, desde 1), su ``curve`` (desde 1) y su ``length_m`` (sobre
    relleno)."""

    kind: str
    cells: int
    cell: tuple[int, int]
    box: tuple[int, int, int, int]
    local: tuple[float, float]
    centroid: tuple[float, float]
    place: tuple[float, float]
    area_m2: float
    length_m: float | None = None
    volume_m3: float | None = None
    max_diff_m: float | None = None
    value: float | None = None
    limit: float | None = None
    level_m: float | None = None
    bench: int | None = None
    road: int | None = None
    curve: int | None = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS and self.kind not in ACCESS_KINDS:
            raise ValueError(f"el tipo de un hallazgo es uno de {', '.join(KINDS + ACCESS_KINDS)}, no {self.kind!r}")
        if self.cells < 1:
            raise ValueError(f"un hallazgo tiene al menos una celda, no {self.cells!r}")


# --- Las entradas -----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Frame:
    """La rejilla: su forma, su esquina noroeste absoluta, el lado de la celda y su área."""

    shape: tuple[int, int]
    west: float
    north: float
    cell: float

    @property
    def area(self) -> float:
        return self.cell * self.cell

    def local(self, row: float, col: float) -> tuple[float, float]:
        return ((col + 0.5) * self.cell, -((row + 0.5) * self.cell))

    def place(self, row: int, col: int) -> tuple[float, float]:
        return (self.west + (col + 0.5) * self.cell, self.north - (row + 0.5) * self.cell)


def _number(value: float, name: str, *, positive: bool = False, non_negative: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} debe ser un número, no {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} debe ser un número finito, no {value!r}")
    if positive and number <= 0.0:
        raise ValueError(f"{name} debe ser mayor que 0, no {value!r}")
    if non_negative and number < 0.0:
        raise ValueError(f"{name} debe ser un número ≥ 0, no {value!r}")
    return number


def _frame(shape: tuple[int, int], west_m: float, north_m: float, cell_m: float) -> _Frame:
    return _Frame(shape, _number(west_m, "el oeste de la rejilla"), _number(north_m, "el norte de la rejilla"), _number(cell_m, "el lado de la celda", positive=True))


def _surface(value: np.ndarray, name: str, shape: tuple[int, int] | None = None) -> np.ndarray:
    """``value`` como rejilla 2D de float64 (sin copiar si ya lo es); ``ValueError`` nombrándola si no es 2D, no tiene celdas o no es de ``shape``."""
    found = np.asarray(value, dtype=np.float64)
    if found.ndim != 2 or found.size == 0:
        raise ValueError(f"{name} es una rejilla de dos dimensiones con celdas, no de forma {found.shape}")
    if shape is not None and found.shape != shape:
        raise ValueError(f"{name} es una rejilla de la forma {shape}, no de forma {found.shape}")
    return found


def _mask(value: np.ndarray, name: str, shape: tuple[int, int]) -> np.ndarray:
    found = np.asarray(value)
    if found.dtype != np.bool_ or found.shape != shape:
        raise ValueError(f"{name} es una máscara booleana de la forma {shape}, no {found.dtype} de forma {found.shape}")
    return found


def _declared(declared: Sequence[np.ndarray], shape: tuple[int, int]) -> tuple[np.ndarray, ...]:
    """Las superficies declaradas (con dato, ``NaN`` sin él) o máscaras booleanas, de la forma de la rejilla."""
    if isinstance(declared, (str, bytes)) or not isinstance(declared, Sequence):
        raise ValueError(f"las superficies declaradas son una lista de rejillas, no {declared!r}")
    found: list[np.ndarray] = []
    for index, item in enumerate(declared, start=1):
        array = np.asarray(item)
        if array.ndim != 2 or array.shape != shape:
            raise ValueError(f"la superficie declarada {index} es una rejilla de la forma {shape}, no de forma {array.shape}")
        found.append(array if array.dtype == np.bool_ else np.asarray(array, dtype=np.float64))
    return tuple(found)


def _declared_band(declared: tuple[np.ndarray, ...], first: int, last: int, cols: int) -> np.ndarray:
    """Las celdas de las filas ``first:last`` donde alguna superficie declarada tiene dato."""
    held = np.zeros((last - first, cols), dtype=np.bool_)
    for item in declared:
        part = item[first:last]
        held |= part if part.dtype == np.bool_ else np.isfinite(part)
    return held


def _per_cell(value: Any, name: str, shape: tuple[int, int], *, low: float | None = None, high: float | None = None,
              strict_low: bool = False, strict_high: bool = False) -> np.ndarray:
    """``value`` (un número o un mapa por celda que se difunde a la rejilla) como vista de float64 de la forma de la rejilla. Un número es finito y está en el rango; en un mapa,
    ``NaN`` es «sin perfil» y el resto, en el rango."""
    array = np.asarray(value, dtype=np.float64)
    if array.ndim == 0:
        number = float(array)
        if not math.isfinite(number):
            raise ValueError(f"{name} debe ser un número finito, no {value!r}")
        known = array.reshape(1)
    else:
        try:
            fits = np.broadcast_shapes(array.shape, shape) == shape
        except ValueError:
            fits = False
        if not fits:
            raise ValueError(f"{name} tiene la forma {array.shape}, que no cabe en la de la rejilla {shape}")
        known = array[np.isfinite(array)]
    if known.size:
        if (low is not None and (known.min() <= low if strict_low else known.min() < low)) or (high is not None and (known.max() >= high if strict_high else known.max() > high)):
            raise ValueError(f"{name} está fuera de su rango ({low if low is not None else '−∞'} a {high if high is not None else '+∞'}): {value!r}")
    return np.broadcast_to(array, shape)


def _drive[T](steps: Iterator[Progress]) -> Generator[None, None, T]:
    """Recorre los pasos de una función ``*_steps`` de otro módulo (cada uno es una unidad de este generador) y devuelve su ``result``."""
    last: Progress | None = None
    for last in steps:
        yield
    if last is None:  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la función por pasos no dio resultado")
    result: T = last.result
    return result


# --- Las componentes ---------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class _Groups:
    """Lo que se sabe de cada componente (en el orden de las etiquetas: la primera celda de cada una en el orden de la rejilla): ``worst`` es el índice de la celda más
    desfavorable en las listas de celdas con las que se pidió; ``total`` es la suma de la diferencia."""

    count: np.ndarray
    worst: np.ndarray
    top: np.ndarray
    bottom: np.ndarray
    left: np.ndarray
    right: np.ndarray
    mean_row: np.ndarray
    mean_col: np.ndarray
    total: np.ndarray

    @property
    def size(self) -> int:
        return int(self.count.size)


def _groups(labels: Labels, rows: np.ndarray, cols: np.ndarray, diff: np.ndarray) -> _Groups:
    """Las estadísticas de cada componente de ``labels`` con las celdas ``rows``, ``cols`` (en el orden de la rejilla, todas de alguna componente) y su diferencia ``diff``."""
    lab = labels.grid[rows, cols].astype(np.int64)
    by_diff = np.lexsort((np.arange(lab.size), -diff, lab))  # por componente, la mayor diferencia y, si empatan, la primera de la rejilla
    ordered = lab[by_diff]
    starts = np.flatnonzero(np.concatenate(([True], ordered[1:] != ordered[:-1])))
    worst = by_diff[starts]
    by_label = np.argsort(lab, kind="stable")
    rows_by = rows[by_label].astype(np.int64)
    cols_by = cols[by_label].astype(np.int64)
    count = np.diff(np.append(starts, lab.size))
    return _Groups(count, worst, np.minimum.reduceat(rows_by, starts), np.maximum.reduceat(rows_by, starts) + 1, np.minimum.reduceat(cols_by, starts),
                   np.maximum.reduceat(cols_by, starts) + 1, np.add.reduceat(rows_by.astype(np.float64), starts) / count,
                   np.add.reduceat(cols_by.astype(np.float64), starts) / count, np.add.reduceat(diff[by_label], starts))


def _finding(kind: str, frame: _Frame, groups: _Groups, index: int, rows: np.ndarray, cols: np.ndarray, *, offset: tuple[int, int] = (0, 0), length_m: float | None = None,
             volume_m3: float | None = None, max_diff_m: float | None = None, value: float | None = None, limit: float | None = None, level_m: float | None = None,
             bench: int | None = None) -> CheckFinding:
    """El hallazgo de la componente ``index`` (``offset``: la fila y la columna de la rejilla de la primera celda de la ventana en que se buscó)."""
    row = int(rows[groups.worst[index]]) + offset[0]
    col = int(cols[groups.worst[index]]) + offset[1]
    cells = int(groups.count[index])
    box = (int(groups.top[index]) + offset[0], int(groups.bottom[index]) + offset[0], int(groups.left[index]) + offset[1], int(groups.right[index]) + offset[1])
    centroid = frame.local(float(groups.mean_row[index]) + offset[0], float(groups.mean_col[index]) + offset[1])
    return CheckFinding(kind, cells, (row, col), box, frame.local(row, col), centroid, frame.place(row, col), cells * frame.area, length_m=length_m, volume_m3=volume_m3,
                        max_diff_m=max_diff_m, value=value, limit=limit, level_m=level_m, bench=bench)


def _scan(frame: _Frame, band: Any) -> Generator[None, None, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]:
    """Recorre la rejilla por bandas de filas con ``band(first, last) -> (marcadas, diferencia)`` (una unidad por banda) y devuelve la máscara de lo marcado y las filas, las columnas
    y la diferencia de cada celda marcada, en el orden de la rejilla."""
    rows, cols = frame.shape
    per_unit = max(1, BAND_CELLS // cols)
    flag = np.zeros(frame.shape, dtype=np.bool_)
    parts: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    yield
    for first in range(0, rows, per_unit):
        last = min(rows, first + per_unit)
        found, diff = band(first, last)
        if found.any():
            flag[first:last] = found
            row, col = np.nonzero(found)
            parts.append((row + first, col, diff[found]))
        yield
    if not parts:
        empty = np.zeros(0, dtype=np.int64)
        return flag, empty, empty, np.zeros(0)
    return flag, np.concatenate([part[0] for part in parts]), np.concatenate([part[1] for part in parts]), np.concatenate([part[2] for part in parts])


# --- RF-022-18: la excavación fuera de lugar --------------------------------------------------------------------------------


def dig_outside_steps(excavated: np.ndarray, start: np.ndarray, final: np.ndarray, domain: np.ndarray, *, west_m: float, north_m: float, cell_m: float,
                      min_thickness_m: float, budget_s: float = STEP_BUDGET_S) -> Generator[None, None, tuple[CheckFinding, ...]]:
    """Los hallazgos de la excavación ``excavated`` (m) por debajo de la final ``final`` o excavada (``< start − e``) fuera del ``domain`` (booleana), por pasos; lo que devuelve es
    la tupla de :class:`CheckFinding` ``dig_outside`` (véase el módulo). ``min_thickness_m`` es ``e``. Rechaza **al llamar** (``ValueError``) una forma que no casa, un dominio que no
    sea booleano o un número que no sea válido."""
    ground = _surface(excavated, "la excavación")
    frame = _frame(ground.shape, west_m, north_m, cell_m)
    base = _surface(start, "la partida", frame.shape)
    top = _surface(final, "la final", frame.shape)
    inside = _mask(domain, "el dominio", frame.shape)
    thickness = _number(min_thickness_m, "el espesor mínimo", non_negative=True)
    return _dig_units(ground, base, top, inside, frame, thickness, budget_s)


def _dig_units(ground: np.ndarray, base: np.ndarray, top: np.ndarray, inside: np.ndarray, frame: _Frame, thickness: float, budget_s: float
               ) -> Generator[None, None, tuple[CheckFinding, ...]]:
    def band(first: int, last: int) -> tuple[np.ndarray, np.ndarray]:
        e, s, f = ground[first:last], base[first:last], top[first:last]
        with np.errstate(invalid="ignore"):
            known = np.isfinite(e)
            below = known & np.isfinite(f) & (e < f - thickness)
            outside = known & np.isfinite(s) & (e < s - thickness) & ~inside[first:last]
            diff = np.fmax(np.where(below, f - e, 0.0), np.where(outside, s - e, 0.0))
        return below | outside, diff

    flag, rows, cols, diff = yield from _scan(frame, band)
    if rows.size == 0:
        return ()
    labels = yield from _drive(label_components_steps(flag, budget_s=budget_s))
    groups = _groups(labels, rows, cols, diff)
    return tuple(_finding("dig_outside", frame, groups, i, rows, cols, volume_m3=float(groups.total[i]) * frame.area, max_diff_m=float(diff[groups.worst[i]]))
                 for i in range(groups.size))


# --- RF-022-18: el MDT que sube sin relleno declarado -----------------------------------------------------------------------


def mdt_rises_steps(mdt: np.ndarray, start: np.ndarray, declared: Sequence[np.ndarray], *, west_m: float, north_m: float, cell_m: float, min_thickness_m: float,
                    budget_s: float = STEP_BUDGET_S) -> Generator[None, None, tuple[CheckFinding, ...]]:
    """Los hallazgos del MDT (m) que sube sobre la partida (``MDT − partida > e``) donde ninguna de las superficies ``declared`` (relleno, escombrera y restauración; con dato o
    máscaras) tiene dato, por pasos; devuelve la tupla de :class:`CheckFinding` ``mdt_rises``. Mismos rechazos que :func:`dig_outside_steps`."""
    surface = _surface(mdt, "el MDT")
    frame = _frame(surface.shape, west_m, north_m, cell_m)
    base = _surface(start, "la partida", frame.shape)
    given = _declared(declared, frame.shape)
    thickness = _number(min_thickness_m, "el espesor mínimo", non_negative=True)
    return _rise_units(surface, base, given, frame, thickness, budget_s)


def _rise_units(surface: np.ndarray, base: np.ndarray, given: tuple[np.ndarray, ...], frame: _Frame, thickness: float, budget_s: float
                ) -> Generator[None, None, tuple[CheckFinding, ...]]:
    def band(first: int, last: int) -> tuple[np.ndarray, np.ndarray]:
        with np.errstate(invalid="ignore"):
            diff = surface[first:last] - base[first:last]
            rises = np.isfinite(diff) & (diff > thickness)
        if rises.any() and given:
            rises &= ~_declared_band(given, first, last, frame.shape[1])
        return rises, diff

    flag, rows, cols, diff = yield from _scan(frame, band)
    if rows.size == 0:
        return ()
    labels = yield from _drive(label_components_steps(flag, budget_s=budget_s))
    groups = _groups(labels, rows, cols, diff)
    return tuple(_finding("mdt_rises", frame, groups, i, rows, cols, volume_m3=float(groups.total[i]) * frame.area, max_diff_m=float(diff[groups.worst[i]]))
                 for i in range(groups.size))


# --- RF-022-19: las paredes -------------------------------------------------------------------------------------------------


def walls_steps(mdt: np.ndarray, start: np.ndarray, *, west_m: float, north_m: float, cell_m: float, min_thickness_m: float, face_deg: Any, tolerance_deg: float,
                budget_s: float = STEP_BUDGET_S) -> Generator[None, None, tuple[CheckFinding, ...]]:
    """Los hallazgos de las paredes del MDT (m): las celdas con movimiento (``|MDT − partida| > e``) cuya inclinación de celda pasa de ``face_deg + tolerance_deg`` (°), por pasos;
    devuelve la tupla de :class:`CheckFinding` ``wall``. ``face_deg`` es la cara del perfil: un número en (0, 90) o un mapa por celda (``NaN`` = sin perfil: no compara);
    ``tolerance_deg`` (≥ 0) es la tolerancia de cara de la 013. Mismos rechazos que :func:`dig_outside_steps`."""
    surface = _surface(mdt, "el MDT")
    frame = _frame(surface.shape, west_m, north_m, cell_m)
    base = _surface(start, "la partida", frame.shape)
    thickness = _number(min_thickness_m, "el espesor mínimo", non_negative=True)
    tolerance = _number(tolerance_deg, "la tolerancia de cara", non_negative=True)
    faces = _per_cell(face_deg, "la cara del perfil", frame.shape, low=0.0, high=90.0, strict_low=True, strict_high=True)
    return _wall_units(surface, base, frame, thickness, faces, tolerance, budget_s)


def _wall_units(surface: np.ndarray, base: np.ndarray, frame: _Frame, thickness: float, faces: np.ndarray, tolerance: float, budget_s: float
                ) -> Generator[None, None, tuple[CheckFinding, ...]]:
    rows_total, cols = frame.shape

    def band(first: int, last: int) -> tuple[np.ndarray, np.ndarray]:
        moved = moved_cells(base[first:last], surface[first:last], thickness)
        if not moved.any():
            return moved, np.zeros(moved.shape)
        low, high = max(first - 1, 0), min(last + 1, rows_total)
        padded = padded_rows(surface, low, high)
        origin = 1 + first - low
        tangents = max_tangents(padded, frame.cell, frame.cell)[origin:origin + (last - first), 1:cols + 1]
        with np.errstate(invalid="ignore"):
            angle = np.degrees(np.arctan(tangents))
            over = moved & (angle > faces[first:last] + tolerance + ANGLE_EPS_DEG)
        return over, angle

    flag, rows, cols_found, angle = yield from _scan(frame, band)
    if rows.size == 0:
        return ()
    labels = yield from _drive(label_components_steps(flag, budget_s=budget_s))
    groups = _groups(labels, rows, cols_found, angle)
    found = []
    for i in range(groups.size):
        worst = int(groups.worst[i])
        limit = float(faces[int(rows[worst]), int(cols_found[worst])]) + tolerance
        found.append(_finding("wall", frame, groups, i, rows, cols_found, length_m=int(groups.count[i]) * frame.cell, value=float(angle[worst]), limit=limit))
    return tuple(found)


# --- RF-022-19: las bermas estrechas ----------------------------------------------------------------------------------------


def narrow_berms_steps(mdt: np.ndarray, start: np.ndarray, declared: Sequence[np.ndarray], *, west_m: float, north_m: float, cell_m: float, min_thickness_m: float,
                       height_m: Any, anchor_m: Any, berm_m: Any, budget_s: float = STEP_BUDGET_S) -> Generator[None, None, tuple[CheckFinding, ...]]:
    """Los hallazgos de los tramos de berma más estrechos que la berma del perfil, con las cotas reales de las bermas del MDT (m; véase el módulo), por pasos; devuelve la tupla de
    :class:`CheckFinding` ``berm_narrow``, por cota y por la primera celda. ``height_m`` (``h``, > 0), ``anchor_m`` (``z₀``) y ``berm_m`` (``B`` ≥ 0) son los del perfil de cada
    frente: un número o un mapa por celda (``NaN`` = sin perfil: esas celdas no cuentan). Las celdas donde alguna superficie de ``declared`` tiene dato no son bermas. Mismos
    rechazos que :func:`dig_outside_steps`."""
    surface = _surface(mdt, "el MDT")
    frame = _frame(surface.shape, west_m, north_m, cell_m)
    base = _surface(start, "la partida", frame.shape)
    given = _declared(declared, frame.shape)
    thickness = _number(min_thickness_m, "el espesor mínimo", non_negative=True)
    heights = _per_cell(height_m, "la altura de banco", frame.shape, low=0.0, strict_low=True)
    anchors = _per_cell(anchor_m, "el ancla", frame.shape)
    widths = _per_cell(berm_m, "la berma", frame.shape, low=0.0)
    return _berm_units(surface, base, given, frame, thickness, heights, anchors, widths, budget_s)


_NO_CELLS = (np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(0))


def _berm_cells(surface: np.ndarray, base: np.ndarray, given: tuple[np.ndarray, ...], frame: _Frame, thickness: float, heights: np.ndarray, anchors: np.ndarray, budget_s: float
                ) -> Generator[None, None, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Las celdas de berma real (RF-013-28) de la rejilla: sus filas, sus columnas (en el orden de la rejilla) y su cota real. Solo cuentan las celdas con movimiento, con perfil y no
    declaradas. Lo comparten las bermas estrechas y los bancos sin berma comunicada."""
    rows_total, cols_total = frame.shape

    def band(first: int, last: int) -> tuple[np.ndarray, np.ndarray]:
        moved = moved_cells(base[first:last], surface[first:last], thickness)
        if moved.any():
            with np.errstate(invalid="ignore"):
                moved &= np.isfinite(heights[first:last]) & (heights[first:last] > 0.0) & np.isfinite(anchors[first:last])
            if given:
                moved &= ~_declared_band(given, first, last, cols_total)
        return moved, np.zeros(moved.shape)

    candidates, cand_rows, _, _ = yield from _scan(frame, band)
    if cand_rows.size == 0:
        return _NO_CELLS
    grid = Grid(frame.west, frame.north, frame.cell, frame.cell, cols_total, rows_total)
    measured: Berms = yield from _drive(berms_steps(surface, grid, heights, anchors, np.zeros(frame.shape, dtype=np.int8), (BermScope("", ""),), moved=candidates,
                                                    budget_s=budget_s))
    berm_rows, berm_cols = np.nonzero(np.isfinite(measured.grid))
    yield
    return berm_rows, berm_cols, measured.grid[berm_rows, berm_cols]


def _berm_units(surface: np.ndarray, base: np.ndarray, given: tuple[np.ndarray, ...], frame: _Frame, thickness: float, heights: np.ndarray, anchors: np.ndarray,
                widths: np.ndarray, budget_s: float) -> Generator[None, None, tuple[CheckFinding, ...]]:
    berm_rows, berm_cols, values = yield from _berm_cells(surface, base, given, frame, thickness, heights, anchors, budget_s)
    if berm_rows.size == 0:
        return ()
    levels = np.rint(values * _LEVEL_UNITS).astype(np.int64)
    wide = widths[berm_rows, berm_cols]
    with np.errstate(invalid="ignore"):
        wide_units = np.where(np.isfinite(wide), np.rint(wide * _WIDTH_UNITS), -1.0).astype(np.int64)
    order = np.lexsort((berm_cols, berm_rows, wide_units, levels))
    levels, wide_units, berm_rows, berm_cols = levels[order], wide_units[order], berm_rows[order], berm_cols[order]
    change = np.concatenate(([True], (levels[1:] != levels[:-1]) | (wide_units[1:] != wide_units[:-1])))
    starts = np.flatnonzero(change)
    stops = np.append(starts[1:], levels.size)
    yield
    found: list[CheckFinding] = []
    for begin, end in zip(starts.tolist(), stops.tolist(), strict=True):
        if wide_units[begin] < 0:
            continue
        found.extend((yield from _narrow_level(frame, int(levels[begin]), int(wide_units[begin]) / _WIDTH_UNITS, berm_rows[begin:end], berm_cols[begin:end], budget_s)))
    return tuple(found)


def _reach(berm_m: float, cell_m: float) -> int:
    """El alcance del disco de la apertura para una berma de ``berm_m`` con celdas de ``cell_m``: las celdas enteras de su radio (``B/2`` menos media celda); 0 si no cabe una y la berma no se comprueba."""
    radius = berm_m / 2.0 - cell_m / 2.0
    return math.floor(radius / cell_m + 1e-9) if radius > 0.0 else 0


def berm_unchecked(berm_m: float, cell_m: float) -> bool:
    """Si la berma ``berm_m`` (m) del perfil **no se puede comprobar** con celdas de ``cell_m`` (m) (RF-022-19, A-5): tiene berma (``berm_m`` finita y > 0) y mide menos de :data:`MIN_BERM_CELLS`
    celdas, así que :func:`narrow_berms_steps` no da ningún tramo estrecho aunque lo haya. Es **el mismo criterio** con que la comprobación se salta esa berma, para que quien llama lo avise. Sin
    berma (0, ``NaN``) no hay nada que comprobar y no es un aviso. ``ValueError`` si ``cell_m`` no es un número finito > 0."""
    cell = _number(cell_m, "el lado de la celda", positive=True)
    if not isinstance(berm_m, (int, float)) or isinstance(berm_m, bool) or not math.isfinite(berm_m) or berm_m <= 0.0:
        return False
    return _reach(float(berm_m), cell) < 1


def _narrow_level(frame: _Frame, level_units: int, berm_m: float, berm_rows: np.ndarray, berm_cols: np.ndarray, budget_s: float
                  ) -> Generator[None, None, list[CheckFinding]]:
    """Los tramos estrechos de las celdas de berma de una cota y un ancho de berma (``berm_rows``, ``berm_cols`` en el orden de la rejilla)."""
    cell = frame.cell
    radius = berm_m / 2.0 - cell / 2.0
    reach = _reach(berm_m, cell)
    if reach < 1:
        return []
    rows_total, cols_total = frame.shape
    pad = reach + 1
    top, bottom = max(0, int(berm_rows.min()) - pad), min(rows_total, int(berm_rows.max()) + 1 + pad)
    left, right = max(0, int(berm_cols.min()) - pad), min(cols_total, int(berm_cols.max()) + 1 + pad)
    mask = np.zeros((bottom - top, right - left), dtype=np.bool_)
    mask[berm_rows - top, berm_cols - left] = True
    yield
    opened: np.ndarray = yield from _drive(opening_steps(mask, radius, cell, budget_s=budget_s))
    lost = mask & ~opened
    if not lost.any():
        return []
    if opened.any():  # lo perdido junto a lo que sobrevive es el redondeo de las esquinas y los extremos, no una franja
        corner = ((math.sqrt(2.0) - 1.0) * (radius / cell) + 1.5) * cell
        kept: np.ndarray = yield from _drive(dilate_steps(opened, corner, cell, budget_s=budget_s))
        lost &= ~kept
        if not lost.any():
            return []
    labels: Labels = yield from _drive(label_components_steps(lost, budget_s=budget_s))
    rows, cols = np.nonzero(lost)
    groups = _groups(labels, rows, cols, np.zeros(rows.size))
    reach_of = np.zeros(labels.count + 1, dtype=np.int64)  # el mayor alcance del disco que cabe en alguna celda de cada tramo
    for k in range(1, reach):
        eroded: np.ndarray = yield from _drive(erode_steps(mask, k * cell, cell, budget_s=budget_s))
        hit = eroded & lost
        if not hit.any():
            break
        reach_of[np.unique(labels.grid[hit])] = k
    found = []
    for i in range(groups.size):
        width = (2 * int(reach_of[i + 1]) + 1) * cell
        area = int(groups.count[i]) * frame.area
        found.append(_finding("berm_narrow", frame, groups, i, rows, cols, offset=(top, left), length_m=area / max(width, cell), value=width, limit=berm_m,
                              level_m=level_units / _LEVEL_UNITS))
    return found


# --- RF-022-21: los bancos sin berma comunicada ------------------------------------------------------------------------------


def raised_cells(surface: np.ndarray, start: np.ndarray, *, min_thickness_m: float) -> np.ndarray:
    """La máscara (booleana) de las celdas donde ``surface`` (m: una superficie declarada de relleno o escombrera, o la capa de la restauración; ``NaN`` sin dato) pasa de la partida
    ``start`` en **más** del espesor mínimo ``min_thickness_m`` (``surface − start > e``, estricto): el ``fill`` de :func:`turn_curves_steps`. Quien llama junta (``|``) las de este
    avance y las de los anteriores. Rechaza (``ValueError``) una forma que no casa o un espesor que no sea un número ≥ 0."""
    top = _surface(surface, "la superficie declarada")
    base = _surface(start, "la partida", top.shape)
    thickness = _number(min_thickness_m, "el espesor mínimo", non_negative=True)
    with np.errstate(invalid="ignore"):
        diff = top - base
        raised: np.ndarray = np.isfinite(diff) & (diff > thickness)
    return raised


def unreached_benches_steps(mdt: np.ndarray, start: np.ndarray, declared: Sequence[np.ndarray], reachable: np.ndarray | None, *, west_m: float, north_m: float, cell_m: float,
                            min_thickness_m: float, height_m: Any, anchor_m: Any, budget_s: float = STEP_BUDGET_S) -> Generator[None, None, tuple[CheckFinding, ...]]:
    """Los hallazgos de los bancos del avance sin un tramo de berma comunicado (RF-022-21), por pasos; devuelve la tupla de :class:`CheckFinding` ``bench_unreached`` por cota de menor a
    mayor (véase el módulo). ``reachable`` (booleana de la forma del MDT) es lo alcanzable de la accesibilidad de la 017: **sin ella se rechaza** (no se supone). ``height_m`` (``h``,
    > 0) y ``anchor_m`` (``z₀``) son los del perfil de cada frente: un número o un mapa por celda (``NaN`` = sin perfil). Mismos rechazos que :func:`dig_outside_steps`."""
    surface = _surface(mdt, "el MDT")
    frame = _frame(surface.shape, west_m, north_m, cell_m)
    base = _surface(start, "la partida", frame.shape)
    given = _declared(declared, frame.shape)
    thickness = _number(min_thickness_m, "el espesor mínimo", non_negative=True)
    heights = _per_cell(height_m, "la altura de banco", frame.shape, low=0.0, strict_low=True)
    anchors = _per_cell(anchor_m, "el ancla", frame.shape)
    if reachable is None:
        raise ValueError("falta la máscara de lo alcanzable (la accesibilidad de la 017): sin ella no se sabe qué bancos están comunicados y no se supone")
    reached = _mask(reachable, "lo alcanzable", frame.shape)
    return _bench_units(surface, base, given, reached, frame, thickness, heights, anchors, budget_s)


def _bench_units(surface: np.ndarray, base: np.ndarray, given: tuple[np.ndarray, ...], reached: np.ndarray, frame: _Frame, thickness: float, heights: np.ndarray, anchors: np.ndarray,
                 budget_s: float) -> Generator[None, None, tuple[CheckFinding, ...]]:
    berm_rows, berm_cols, values = yield from _berm_cells(surface, base, given, frame, thickness, heights, anchors, budget_s)
    if berm_rows.size == 0:
        return ()
    levels = np.rint(values * _LEVEL_UNITS).astype(np.int64)
    order = np.lexsort((berm_cols, berm_rows, levels))  # por cota y, dentro de cada una, en el orden de la rejilla
    levels, rows, cols = levels[order], berm_rows[order], berm_cols[order]
    starts = np.flatnonzero(np.concatenate(([True], levels[1:] != levels[:-1])))
    communicated = np.logical_or.reduceat(reached[rows, cols], starts)
    yield
    if communicated.all():
        return ()
    count = np.diff(np.append(starts, levels.size))
    groups = _Groups(count, starts, np.minimum.reduceat(rows, starts), np.maximum.reduceat(rows, starts) + 1, np.minimum.reduceat(cols, starts), np.maximum.reduceat(cols, starts) + 1,
                     np.add.reduceat(rows.astype(np.float64), starts) / count, np.add.reduceat(cols.astype(np.float64), starts) / count, np.zeros(starts.size))
    found: list[CheckFinding] = []
    for index in np.flatnonzero(~communicated).tolist():
        first = int(starts[index])
        level = int(levels[first]) / _LEVEL_UNITS
        cell_row, cell_col = int(rows[first]), int(cols[first])
        number = int(round((level - float(anchors[cell_row, cell_col])) / float(heights[cell_row, cell_col])))
        found.append(_finding("bench_unreached", frame, groups, index, rows, cols, level_m=level, bench=number))
    return tuple(found)


# --- RF-022-21: las curvas de pista sobre relleno ----------------------------------------------------------------------------


def _roads(roads: Any) -> tuple[tuple[np.ndarray, np.ndarray, np.ndarray], ...]:
    """Las pistas ``(x, y, radio)`` por estación como arrays de float64 (sin copiar si ya lo son); ``ValueError`` nombrando la pista que no case."""
    if isinstance(roads, (str, bytes)) or not isinstance(roads, Sequence):
        raise ValueError(f"las pistas son una lista de ejes (x, y y radio por estación), no {roads!r}")
    found: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    for number, item in enumerate(roads, start=1):
        if not isinstance(item, (tuple, list)) or len(item) != 3:
            raise ValueError(f"la pista {number} es (x, y, radio) por estación, no {item!r}")
        east, north, radius = (np.asarray(part, dtype=np.float64) for part in item)
        if east.ndim != 1 or east.size == 0 or east.shape != north.shape or east.shape != radius.shape:
            raise ValueError(f"la pista {number} lleva x, y y radio en el mismo número de estaciones (una al menos), no {east.shape}, {north.shape} y {radius.shape}")
        if not (np.isfinite(east).all() and np.isfinite(north).all()):
            raise ValueError(f"las coordenadas de la pista {number} deben ser números finitos")
        found.append((east, north, radius))
    return tuple(found)


def turn_curves_steps(roads: Sequence[tuple[np.ndarray, np.ndarray, np.ndarray]], fill: np.ndarray, *, west_m: float, north_m: float, cell_m: float, turn_radius_m: float,
                      half_width_m: float, budget_s: float = STEP_BUDGET_S) -> Generator[None, None, tuple[CheckFinding, ...]]:
    """Los hallazgos de las curvas de pista de radio no mayor que ``turn_radius_m`` (el radio de revuelta, D-18) cuya sección pisa el relleno o la escombrera ``fill`` (RF-022-21), por
    pasos; devuelve la tupla de :class:`CheckFinding` ``curve_on_fill`` por pista y, en ella, por curva (véase el módulo). Cada pista de ``roads`` es ``(x, y, radio)``: los arrays
    (absolutos, float64) de las estaciones del eje y su radio. ``fill`` es una máscara booleana de la rejilla; ``half_width_m`` (≥ 0) es el medio ancho de la sección. Sin pistas no hay
    hallazgos. Rechaza **al llamar** (``ValueError``) una pista que no case, unas coordenadas que no sean finitas, una máscara que no sea booleana o un número inválido."""
    axes = _roads(roads)
    mask_shape = np.asarray(fill).shape
    if len(mask_shape) != 2 or 0 in mask_shape:
        raise ValueError(f"el relleno y la escombrera son una máscara de dos dimensiones con celdas, no de forma {mask_shape}")
    frame = _frame((int(mask_shape[0]), int(mask_shape[1])), west_m, north_m, cell_m)
    inside = _mask(fill, "el relleno y la escombrera", frame.shape)
    turn = _number(turn_radius_m, "el radio de revuelta", positive=True)
    half = _number(half_width_m, "el medio ancho de la sección", non_negative=True)
    return _curve_units(axes, inside, frame, turn, half, budget_s)


def _curve_units(axes: tuple[tuple[np.ndarray, np.ndarray, np.ndarray], ...], inside: np.ndarray, frame: _Frame, turn: float, half: float, budget_s: float
                 ) -> Generator[None, None, tuple[CheckFinding, ...]]:
    yield
    if not axes:
        return ()
    mask = inside
    if half > 0.0 and inside.any():  # la sección: el eje con el medio ancho a cada lado, como un disco
        mask = yield from _drive(dilate_steps(inside, half, frame.cell, budget_s=budget_s))
    found: list[CheckFinding] = []
    for number, (east, north, radius) in enumerate(axes, start=1):
        found.extend(_road_curves(number, east, north, radius, mask, frame, turn))
        yield
    return tuple(found)


def _road_curves(number: int, east: np.ndarray, north: np.ndarray, radius: np.ndarray, mask: np.ndarray, frame: _Frame, turn: float) -> list[CheckFinding]:
    """Los hallazgos de las curvas de la pista ``number``: una curva es una tanda de estaciones seguidas con radio finito positivo y el mismo valor (a 10⁻⁹ m)."""
    with np.errstate(invalid="ignore"):
        curved = np.isfinite(radius) & (radius > 0.0)
    if not curved.any():
        return []
    key = np.rint(np.minimum(np.where(curved, radius, 0.0), _RADIUS_CAP_M) * _RADIUS_UNITS).astype(np.int64)
    start = curved.copy()
    start[1:] &= ~(curved[:-1] & (key[1:] == key[:-1]))
    runs = np.cumsum(start)
    owner = np.where(curved, runs, 0)
    total = int(runs[-1])
    begin = np.flatnonzero(start)  # la primera estación de cada curva (la curva k + 1)
    size = np.bincount(owner, minlength=total + 1)[1:]
    radii = radius[begin]
    tight = radii <= turn + RADIUS_EPS_M
    if not tight.any():
        return []
    rows_total, cols_total = frame.shape
    col_f = np.floor((east - frame.west) / frame.cell)
    row_f = np.floor((frame.north - north) / frame.cell)
    inside = (col_f >= 0) & (col_f < cols_total) & (row_f >= 0) & (row_f < rows_total)
    col = np.where(inside, col_f, 0.0).astype(np.int64)
    row = np.where(inside, row_f, 0.0).astype(np.int64)
    on = inside & mask[row, col]
    wanted = tight & (np.bincount(owner, weights=on, minlength=total + 1)[1:] > 0.0)
    if not wanted.any():
        return []
    segment = np.hypot(np.diff(east), np.diff(north))
    within = curved[1:] & curved[:-1] & (owner[1:] == owner[:-1])
    weight = segment * (on[:-1].astype(np.float64) + on[1:]) / 2.0
    length = np.bincount(owner[:-1][within], weights=weight[within], minlength=total + 1)[1:]
    found: list[CheckFinding] = []
    for index in np.flatnonzero(wanted).tolist():
        first_station = int(begin[index])
        hit = np.flatnonzero(on[first_station:first_station + int(size[index])]) + first_station
        flat = np.unique(row[hit] * cols_total + col[hit])
        cell_rows, cell_cols = np.divmod(flat, cols_total)
        first_row, first_col = int(row[hit[0]]), int(col[hit[0]])
        box = (int(cell_rows.min()), int(cell_rows.max()) + 1, int(cell_cols.min()), int(cell_cols.max()) + 1)
        found.append(CheckFinding("curve_on_fill", int(flat.size), (first_row, first_col), box, frame.local(first_row, first_col),
                                  frame.local(float(cell_rows.mean()), float(cell_cols.mean())), frame.place(first_row, first_col), int(flat.size) * frame.area,
                                  length_m=float(length[index]), value=float(radii[index]), limit=turn, road=number, curve=index + 1))
    return found


# --- La entrada única -------------------------------------------------------------------------------------------------------


def check_steps(mdt: np.ndarray, excavated: np.ndarray, start: np.ndarray, final: np.ndarray, domain: np.ndarray, declared: Sequence[np.ndarray], *, west_m: float,
                north_m: float, cell_m: float, min_thickness_m: float, height_m: Any, anchor_m: Any, berm_m: Any, face_deg: Any, tolerance_deg: float,
                reachable: np.ndarray | None = None, roads: Sequence[tuple[np.ndarray, np.ndarray, np.ndarray]] | None = None, fill: np.ndarray | None = None,
                turn_radius_m: float | None = None, half_width_m: float | None = None, budget_s: float = STEP_BUDGET_S) -> Generator[None, None, tuple[CheckFinding, ...]]:
    """Todas las comprobaciones de un avance, por pasos (una unidad de trabajo, ≤ 0,05 s, por ``next``; cancelable: cerrar el generador no deja nada); lo que devuelve es la tupla de
    :class:`CheckFinding` en el orden de :data:`KINDS` y, dentro de cada tipo, el de la primera celda y, detrás, los de :data:`ACCESS_KINDS` si se piden. **Nunca corrige**: ninguna
    entrada se modifica.

    Todas las rejillas son de la forma del ``mdt`` (la rejilla entera): ``excavated`` (``E``), ``start`` (la partida), ``final`` (la superficie final de la fase), ``domain`` (booleana: el
    dominio del frente) y cada superficie de ``declared`` (relleno, escombrera y la capa de la restauración, con ``NaN`` sin dato, o máscaras). ``west_m``, ``north_m`` y ``cell_m``
    son la esquina noroeste y el lado de la celda (cuadrada), ``min_thickness_m`` el espesor mínimo de la 012, ``height_m``, ``anchor_m`` y ``berm_m`` los del perfil de banco
    (números o mapas por celda), ``face_deg`` su cara y ``tolerance_deg`` la tolerancia de cara de la 013. Ninguna cifra tiene valor por defecto. Rechaza **al llamar**
    (``ValueError``: errores del programa) lo que no case en forma, tipo o rango, nombrándolo.

    **La accesibilidad** (T20, RF-022-21; opcional: sin ninguno de estos argumentos el resultado es el de la T19): ``reachable`` (booleana de la forma del MDT: lo alcanzable de la 017;
    **hace falta en cuanto se dé alguno de los demás**) da los bancos sin berma comunicada; ``roads`` (cada pista, ``(x, y, radio)`` por estación) con ``fill`` (la máscara del relleno y la
    escombrera), ``turn_radius_m`` y ``half_width_m``, las curvas de revuelta sobre relleno; sin pistas (``None`` o vacío) no hay curvas y el resto no hace falta."""
    if np.asarray(mdt).shape != np.asarray(excavated).shape:
        raise ValueError(f"el MDT {np.asarray(mdt).shape} y la excavación {np.asarray(excavated).shape} deben ser de la misma forma")
    shared = {"west_m": west_m, "north_m": north_m, "cell_m": cell_m, "min_thickness_m": min_thickness_m, "budget_s": budget_s}
    parts = [dig_outside_steps(excavated, start, final, domain, **shared), mdt_rises_steps(mdt, start, declared, **shared),
             walls_steps(mdt, start, face_deg=face_deg, tolerance_deg=tolerance_deg, **shared),
             narrow_berms_steps(mdt, start, declared, height_m=height_m, anchor_m=anchor_m, berm_m=berm_m, **shared)]
    if any(item is not None for item in (reachable, roads, fill, turn_radius_m, half_width_m)):
        if reachable is None:
            raise ValueError("falta la máscara de lo alcanzable (la accesibilidad de la 017): hace falta con las pistas, el relleno, el radio de revuelta o el medio ancho, y no se supone")
        parts.append(unreached_benches_steps(mdt, start, declared, reachable, height_m=height_m, anchor_m=anchor_m, **shared))
        if roads is not None and len(roads) > 0:
            missing = [name for name, value in (("el relleno", fill), ("el radio de revuelta", turn_radius_m), ("el medio ancho", half_width_m)) if value is None]
            if missing:
                raise ValueError(f"hay pistas y falta {', '.join(missing)}")
            assert fill is not None and turn_radius_m is not None and half_width_m is not None
            parts.append(turn_curves_steps(roads, fill, turn_radius_m=turn_radius_m, half_width_m=half_width_m, **{k: v for k, v in shared.items() if k != "min_thickness_m"}))
    return _check_units(parts)


def _check_units(parts: Sequence[Generator[None, None, tuple[CheckFinding, ...]]]) -> Generator[None, None, tuple[CheckFinding, ...]]:
    found: list[CheckFinding] = []
    try:
        for work in parts:
            found.extend((yield from work))
    finally:
        for work in parts:
            work.close()
    return tuple(found)


def check(mdt: np.ndarray, excavated: np.ndarray, start: np.ndarray, final: np.ndarray, domain: np.ndarray, declared: Sequence[np.ndarray], *, west_m: float, north_m: float,
          cell_m: float, min_thickness_m: float, height_m: Any, anchor_m: Any, berm_m: Any, face_deg: Any, tolerance_deg: float, reachable: np.ndarray | None = None,
          roads: Sequence[tuple[np.ndarray, np.ndarray, np.ndarray]] | None = None, fill: np.ndarray | None = None, turn_radius_m: float | None = None,
          half_width_m: float | None = None) -> tuple[CheckFinding, ...]:
    """:func:`check_steps` de una vez: la tupla de :class:`CheckFinding`. Mismos rechazos."""
    work = check_steps(mdt, excavated, start, final, domain, declared, west_m=west_m, north_m=north_m, cell_m=cell_m, min_thickness_m=min_thickness_m, height_m=height_m,
                       anchor_m=anchor_m, berm_m=berm_m, face_deg=face_deg, tolerance_deg=tolerance_deg, reachable=reachable, roads=roads, fill=fill, turn_radius_m=turn_radius_m,
                       half_width_m=half_width_m)
    try:
        while True:
            next(work)
    except StopIteration as done:
        result: tuple[CheckFinding, ...] = done.value
        return result
