# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura de una superficie de diseño (spec 028, T16; HU-028-3; RF-028-16; plan 028 §5.2, §5.3 y §5.4 A5).

**Lo que es una rotura** (:class:`Breakline`, plan §5.2): una línea 3D (``xyz``, coordenadas absolutas en float64) con su tipo (uno de
:data:`KINDS`: ``crest`` y ``toe``, la cabeza y el pie de un banco; ``ramp_crest`` y ``ramp_toe``, los de una rampa o una pista;
``edge_cut``, ``edge_fill`` y ``platform``, los bordes de la T19), su cota (``level_m``; **vacía si la cota es variable**), la altura de
su banco, su banco, su longitud en planta y su pendiente (%; solo de las de cota variable de una rampa). **Nunca se supone una cota**:
ni redondeada ni en un múltiplo de nada (RF-028-16); una rotura de rampa nunca lleva la cota de una berma (RF-028-16).

**Las fuentes** (:data:`SOURCES`) dan cada una sus roturas más **un recuento de lo descartado y por qué** (:class:`Breaklines`; plan
§5.3). Hoy, la corta (T16, :func:`from_pit`, A5): las polilíneas de la 018 —con las rampas de la 018 y de la 032— **ya son el resultado
exacto**, así que no se muestrea nada:

- cada **pie** es un ``toe`` y cada **cresta** un ``crest`` con la cota de su banco (la Z guardada; si sus vértices no están todos a ella
  a ±1 mm —una cresta que sigue al terreno—, de cota variable) y la altura de su banco (cresta − pie de ese banco de esa corta);
- cada **rampa** da sus dos bordes (:func:`~.pit_layer.band_edges`, los de la banda de la capa, a los semianchos de ``des_prl_``,
  :func:`read_ramp_sides`), con la Z de la rasante en cada estación: el de **la pared que sube** es el ``ramp_toe`` y el del lado de la corta,
  el ``ramp_crest``. Qué lado es la pared se decide con las propias líneas de la corta, sin muestrear: los anillos de pie y cresta están
  anidados y bajan hacia dentro, así que un punto más allá del borde del lado de la corta queda dentro de **más** anillos que uno más allá
  del de la pared (por mayoría en hasta :data:`SIDE_PROBES` estaciones). La banda, las revueltas y los rellanos de la capa son la misma
  rampa: no dan roturas aparte.

**Las bermas** (T17, :func:`from_berm_grid`, A6): la rejilla de cotas de berma de la 013 (``des_brm_``, RF-013-28: la cota real en las
celdas de berma y ``NaN`` fuera) y la superficie de la que se midió. Por cada **región conexa** de celdas de berma a una misma cota real *zb*
(la de la tabla ``des_bmt_``: redondeada a 10⁻⁶ m, como allí), su borde se traza con *marching squares* (``gis.contours`` a nivel 0,5 sobre
la indicadora de la región: cada vértice, en el punto medio entre una celda de la región y una de fuera) y cada vértice se clasifica por la
celda de fuera: **más baja**, la cabeza del banco de debajo (``crest``); **más alta**, el pie del banco de encima (``toe``); sin dato o fuera
de la rejilla, ninguna (donde la berma acaba contra la ladera, su borde también es un cambio de pendiente: cabeza si la ladera queda más
baja, pie si más alta; trozos cortos que limpiarán los filtros de D-5, T20). Las rachas de vértices de un mismo tipo son las líneas, **con Z = zb en todos sus vértices** (nunca una cota supuesta
en un múltiplo de nada: RF-028-16); una racha de un solo vértice se cuenta (``berm_edge_point``). **La altura de banco** es la
diferencia con **la berma contigua**: desde cada vértice se cruza la cara en línea recta (de la celda de dentro a la de fuera) hasta la
primera celda de berma de otra cota —hacia abajo desde una cabeza, hacia arriba desde un pie; si antes la superficie se da la vuelta, sale de
la rejilla o no tiene dato, ninguna— y la de la línea es la mediana baja de sus vértices (una diferencia real, redondeada a 10⁻⁹ m como la
tabla de bermas). Se mide en la propia rejilla porque es lo que se construyó: ni la tabla (sus cotas son por sector, y una región no dice de
qué sector es) ni el perfil (la berma de encima puede faltar o estar anclada a otra cota) dan la cara real. **El banco** cuenta las cotas de
berma de la rejilla desde abajo, desde 0: el pie a la *i*-ésima es del banco *i* y su cabeza, del *i* − 1 (la de la más baja, de ninguno).

**Una cantera de la 014** (T36) no guarda ``des_brm_``, pero su operación registró cómo escalonó cada una de sus dos superficies
(:class:`QuarryBenching`, :func:`quarry_benching_of`): el perfil base y el de cada sector de su lado y su ancla (la del perfil, una rejilla
de anclas o «al fondo de cada muro») en sus ajustes, y la altura y el ancla de cada perfil y el espesor mínimo **anotados** (no los de hoy).
Con eso la rejilla de cotas de berma se calcula **al vuelo** (:func:`quarry_berm_grid`, :func:`profile_berm_grid`: ``design.berms`` de la
013, como la mide la cantera al escalonar) y no se guarda; las roturas salen de ella con :func:`from_berm_grid`. No se deduce nada de las
curvas: lo que define las bermas son parámetros registrados (RF-028-17).

Las pistas (T18), los bordes (T19) y los filtros (T20) son **otras fuentes** que se añaden a :data:`SOURCES` y a ``_SOURCE_LINES`` con su
función, sus entradas y sus motivos de descarte; la operación, la tabla y el recuento no cambian.

**La operación** ``des.breaklines`` (de versión; ``design.provenance``): sus ajustes (:func:`breakline_settings`: el nombre, la
superficie, las fuentes y las cortas por código), lo que consume (:func:`breakline_inputs`: la superficie con el papel ``surface``, de
cada corta, sus polilíneas y sus rampas, y la rejilla de cotas de berma del escalonado que hizo la superficie, :func:`berm_grid_of`, o, de
una cantera de la 014, lo que leen al vuelo para su escalonado, :meth:`QuarryBenching.uses`: la superficie de partida, la rejilla de anclas
o los fondos y corredores, y los sectores; el perfil y el ancla anotados van con la superficie, que la cantera reescribe al recalcularse) y
nada de parámetros (los filtros de D-5 son de la T20). Las fuentes salen de lo que tiene la versión: la corta, si hay cortas; las bermas, si
la superficie tiene su rejilla o es de una cantera con su escalonado registrado. **Sin escalonado registrado** (nada de eso), se rechaza (RF-028-17, ``des.breaklines_no_benching``):
dice por qué y qué superficies de la versión lo tienen (:func:`benched_surfaces`), y no deduce bermas de las curvas; las curvas y los
bordes se siguen pidiendo aparte. Guardar (:func:`save_breaklines`) y
recalcular (:func:`recompute_breaklines`) hacen lo mismo con la operación «en curso» (:func:`write_breaklines`): leen las fuentes,
calculan y escriben ``des_dbk_<superficie>_<vNN>`` y completan en **una** transacción (:func:`breaklines_writer`, que usará el trabajo de
la T18 desde el hilo de Blender).

**La tabla** (plan §5.2): una capa de líneas con Z del GeoPackage del proyecto, una fila por rotura, con :data:`COLUMN_NAMES`; no editable a
mano (RF-008-56). Este módulo es **perezoso** (``design.provenance`` declara la operación). Python puro y numpy (nivel 8).
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import DatasetRecord, DatasetSpec
from ..core.gpkg.base import ColumnDef, create_feature_table
from ..core.gpkg.wkb import decode_geometry, encode_geometry
from ..core.project.model import Progress
from ..core.provenance.operations import OperationHandle, Use
from ..core.provenance.operations import operation as run_operation
from ..core.provenance.recompute import RecomputeRequest
from ..core.versions import read as versions_read
from ..core.versions.model import Version
from ..gis.contours import contours_from_raster
from ..gis.grid import Grid
from ..gis.masks.store import available_tables, search_sectors
from ..gis.raster import Raster
from ..gis.store import StoreProject, insert_rows, load_features, project_references
from ..gis.vector import FeatureLayer
from . import entities, entity_store, pit_layer, provenance, quarry
from .berms import ANCHOR_TOLERANCE_M, Berms, BermScope, berms_steps
from .messages import DesignError
from .model import AnchorMode, QuarryRequest, QuarrySide, Surface
from .params import VERIFY_MIN_THICKNESS, BenchParam, bench_key
from .pit_layer import PitLayerRow
from .report import moved_cells
from .store import design_surface_of, require_version
from .surfaces import read_surface
from .zones import sector_labels

__all__ = [
    "COLUMNS",
    "COLUMN_NAMES",
    "DISCARD_REASONS",
    "GEOMETRY_TYPE",
    "KINDS",
    "SIDE_PROBES",
    "SOURCES",
    "SOURCE_BERMS",
    "SOURCE_PIT",
    "START_SURFACE_ROLE",
    "Breakline",
    "Breaklines",
    "QuarryBenching",
    "RampSides",
    "benched_surfaces",
    "berm_breaklines",
    "berm_grid_of",
    "breakline_inputs",
    "breakline_rows",
    "breakline_settings",
    "breaklines_message",
    "breaklines_writer",
    "compute_breaklines",
    "discard_text",
    "from_berm_grid",
    "from_pit",
    "pit_breaklines",
    "profile_berm_grid",
    "quarry_benching_of",
    "quarry_berm_grid",
    "read_breaklines",
    "read_breaklines_table",
    "read_ramp_sides",
    "recompute_breaklines",
    "save_breaklines",
    "write_breaklines",
    "write_breaklines_table",
]

GEOMETRY_TYPE = "LINESTRING"
KINDS: tuple[str, ...] = ("crest", "toe", "ramp_crest", "ramp_toe", "edge_cut", "edge_fill", "platform")
"""Los tipos de rotura de todas las fuentes (plan §5.2): la cabeza y el pie de un banco (T16, T17), los de una rampa o una pista (T16, T18) y
los bordes de excavación, de relleno y de plataforma (T19)."""
RAMP_KINDS: tuple[str, ...] = ("ramp_crest", "ramp_toe")
"""Los tipos de cota variable que nunca llevan cota (RF-028-16)."""
LEVEL_TOLERANCE_M = 1e-3
"""Una rotura de cota fija tiene todos sus vértices a su cota a ±1 mm (RF-028-16, CE-028-04)."""
SOURCE_PIT = "pit"
SOURCE_BERMS = "berms"
SOURCES: tuple[str, ...] = (SOURCE_PIT, SOURCE_BERMS)
"""Las fuentes de las roturas, en el orden en que se escriben: la corta (T16) y la rejilla de bermas (T17); las pistas y los bordes las
añaden sus tareas."""
DISCARD_REASONS: Mapping[str, str] = MappingProxyType({
    "ramp_without_width": "rampa sin su ancho",
    "ramp_side_unknown": "rampa sin pies ni crestas que digan de qué lado está la pared",
    "ramp_degenerate": "rampa sin dos estaciones distintas",
    "pit_not_live": "corta descartada o sin calcular",
    "berm_edge_point": "borde de berma de un solo punto",
    "berms_not_live": "rejilla de cotas de berma descartada o sin calcular",
})
"""Los motivos por los que una fuente no da una rotura, con su texto (plan §5.3); los filtros de D-5 añaden los suyos (T20)."""
SIDE_PROBES = 64
"""Cuántas estaciones de una rampa, como mucho, votan de qué lado está la pared."""
COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("kind", "TEXT", True), ColumnDef("level_m", "DOUBLE", False), ColumnDef("bench_height_m", "DOUBLE", False),
    ColumnDef("bench", "INTEGER", False), ColumnDef("length_m", "DOUBLE", True), ColumnDef("gradient_pct", "DOUBLE", False))
"""Las columnas de ``des_dbk_`` además de la geometría (plan §5.2): el tipo, la cota (vacía si es variable), la altura de banco, el banco, la
longitud en planta (m) y la pendiente (%, de las de cota variable)."""
COLUMN_NAMES: tuple[str, ...] = tuple(column.name for column in COLUMNS)
START_SURFACE_ROLE = "start_surface"
"""El papel de la superficie de partida de una cantera de la 014 en las roturas de una de sus superficies (T36): dice qué celdas se
mueven, y solo las que se mueven son bermas (RF-013-28)."""
_SAME_M = 1e-9


def discard_text(reason: str) -> str:
    """El texto en español de un motivo de descarte de :data:`DISCARD_REASONS`; ``KeyError`` si no es uno."""
    return DISCARD_REASONS[reason]


# --- Las roturas ------------------------------------------------------------------------------------------------------------


def _optional(value: object, what: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float | np.floating | np.integer):
        raise TypeError(f"{what} es un número, no {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{what} es un número finito, no {value!r}")
    return number


def _plan_length(xyz: np.ndarray) -> float:
    return float(np.hypot(*np.diff(xyz[:, :2], axis=0).T).sum())


@dataclass(frozen=True, slots=True, eq=False)
class Breakline:
    """Una línea de rotura (plan §5.2): ``xyz`` ``(n, 3)`` absolutas (n ≥ 2; un anillo, con su primer vértice repetido al final), ``kind``
    (uno de :data:`KINDS`), ``level_m`` (su cota, con todos sus vértices a ±1 mm de ella; ``None`` si es variable, siempre en una de
    rampa), ``bench_height_m``, ``bench``, ``length_m`` (en planta; si no se da, se calcula) y ``gradient_pct`` (%). Errores del programa
    (``TypeError`` o ``ValueError``)."""

    xyz: Any
    kind: str
    level_m: float | None = None
    bench_height_m: float | None = None
    bench: int | None = None
    length_m: float | None = None
    gradient_pct: float | None = None

    def __post_init__(self) -> None:
        try:
            xyz = np.array(self.xyz, dtype=np.float64, copy=True)
        except (TypeError, ValueError) as error:
            raise ValueError("los vértices de una rotura son (x, y, z) numéricas") from error
        if xyz.ndim != 2 or xyz.shape[1] != 3 or xyz.shape[0] < 2 or not np.isfinite(xyz).all():
            raise ValueError("una rotura tiene al menos dos vértices (x, y, z) finitos")
        xyz.flags.writeable = False
        object.__setattr__(self, "xyz", xyz)
        if self.kind not in KINDS:
            raise ValueError(f"el tipo de una rotura es uno de {KINDS}, no {self.kind!r}")
        level = _optional(self.level_m, "la cota de una rotura")
        if level is not None:
            if self.kind in RAMP_KINDS:
                raise ValueError(f"una rotura «{self.kind}» es de cota variable: no lleva la cota de una berma (RF-028-16)")
            if float(np.max(np.abs(xyz[:, 2] - level))) > LEVEL_TOLERANCE_M:
                raise ValueError(f"los vértices de una rotura a {level!r} m están a esa cota a ±1 mm")
        object.__setattr__(self, "level_m", level)
        object.__setattr__(self, "bench_height_m", _optional(self.bench_height_m, "la altura de banco"))
        if self.bench is not None:
            if isinstance(self.bench, bool) or not isinstance(self.bench, int | np.integer):
                raise TypeError(f"el banco es un entero, no {self.bench!r}")
            object.__setattr__(self, "bench", int(self.bench))
        length = _optional(self.length_m, "la longitud")
        object.__setattr__(self, "length_m", _plan_length(xyz) if length is None else length)
        object.__setattr__(self, "gradient_pct", _optional(self.gradient_pct, "la pendiente"))


@dataclass(frozen=True, slots=True)
class Breaklines:
    """Lo que da una fuente (plan §5.3): sus roturas (``lines``, en su orden) y cuántas no dio y por qué (``discarded``: motivo de
    :data:`DISCARD_REASONS` → número, solo los que pasaron)."""

    lines: tuple[Breakline, ...] = ()
    discarded: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))

    def __add__(self, other: Breaklines) -> Breaklines:
        counted = Counter(dict(self.discarded))
        counted.update(dict(other.discarded))
        return Breaklines((*self.lines, *other.lines), MappingProxyType(dict(sorted(counted.items()))))


@dataclass(frozen=True, slots=True, eq=False)
class RampSides:
    """El ancho de una rampa de una corta por estación (de ``des_prl_``): el ``code`` de su corta, el código de la rampa (``ramp``), su
    ``bench`` y los semianchos a la izquierda y a la derecha del sentido del eje (``left_m`` y ``right_m``, ``(n,)``; los de una rampa de la
    018, su semiancho simétrico)."""

    code: str
    ramp: str
    bench: int
    left_m: Any
    right_m: Any

    def __post_init__(self) -> None:
        for name in ("left_m", "right_m"):
            values = np.array(getattr(self, name), dtype=np.float64, copy=True).reshape(-1)
            if not np.isfinite(values).all() or bool((values < 0.0).any()):
                raise ValueError(f"los semianchos de una rampa son números finitos y no negativos, no {values!r}")
            values.flags.writeable = False
            object.__setattr__(self, name, values)
        if self.left_m.shape != self.right_m.shape:
            raise ValueError("una rampa tiene tantos semianchos a la izquierda como a la derecha")


# --- La corta (A5) ----------------------------------------------------------------------------------------------------------


def _row_line(row: PitLayerRow) -> np.ndarray:
    """Los vértices de la polilínea ``row`` como se escriben: un anillo de :func:`~.pit_layer.pit_layer_rows`, cerrado repitiendo el
    primero (los leídos de la capa ya lo traen)."""
    points = np.asarray(row.points, dtype=np.float64)
    return np.vstack([points, points[:1]]) if row.closed else points


def _is_ring(xyz: np.ndarray) -> bool:
    return len(xyz) >= 4 and bool(np.array_equal(xyz[0, :2], xyz[-1, :2]))


def _level(row: PitLayerRow, xyz: np.ndarray) -> float | None:
    """La cota de un pie o una cresta: la guardada (``z_m``) si todos sus vértices están a ella a ±1 mm; si no (sigue al terreno), ninguna."""
    if row.z_m is None:
        return None
    return float(row.z_m) if float(np.max(np.abs(xyz[:, 2] - row.z_m))) <= LEVEL_TOLERANCE_M else None


def _inside(ring: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Si cada punto de ``points`` ``(p, 2)`` está dentro del anillo cerrado ``ring`` ``(m, 2)`` (regla del número de cruces), por bloques."""
    inside = np.zeros(len(points), dtype=bool)
    px = points[:, 0][:, None]
    py = points[:, 1][:, None]
    for start in range(0, len(ring) - 1, 8192):
        a = ring[start:start + 8193]
        ax, ay, bx, by = a[:-1, 0], a[:-1, 1], a[1:, 0], a[1:, 1]
        crosses = (ay > py) != (by > py)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = ax + (py - ay) * (bx - ax) / (by - ay)
        inside ^= (np.count_nonzero(crosses & (px < at), axis=1) % 2).astype(bool)
    return inside


def _wall_on_left(axis: np.ndarray, left: np.ndarray, right: np.ndarray, rings: Sequence[np.ndarray]) -> bool | None:
    """Si la pared de la rampa (el lado que sube) está a la izquierda de su eje ``axis`` (``True``), a la derecha (``False``) o no se sabe
    (``None``): en hasta :data:`SIDE_PROBES` estaciones, un punto a dos semianchos de cada lado; el que queda dentro de **más** anillos de
    la corta es el de la corta, que está más abajo."""
    if not rings:
        return None
    edge_left, edge_right = pit_layer.band_edges(axis, left, right)
    usable = np.flatnonzero((left > 0.0) & (right > 0.0))
    if len(usable) == 0:
        return None
    chosen = usable[np.unique(np.linspace(0, len(usable) - 1, min(SIDE_PROBES, len(usable))).round().astype(int))]
    xy = axis[chosen, :2]
    probe_left = xy + 2.0 * (edge_left[chosen, :2] - xy)
    probe_right = xy + 2.0 * (edge_right[chosen, :2] - xy)
    count_left = np.zeros(len(chosen), dtype=int)
    count_right = np.zeros(len(chosen), dtype=int)
    for ring in rings:
        count_left += _inside(ring, probe_left)
        count_right += _inside(ring, probe_right)
    votes = int(np.sign(count_right - count_left).sum())
    if votes == 0:
        return None
    return votes > 0


def _distinct(xyz: np.ndarray) -> np.ndarray:
    kept = np.concatenate([[True], np.hypot(*np.diff(xyz[:, :2], axis=0).T) > _SAME_M])
    return xyz[kept]


def _gradient_pct(xyz: np.ndarray) -> float:
    """La pendiente de una línea de cota variable (%): el desnivel de sus tramos que suben o bajan entre su longitud en planta (los llanos,
    como un rellano o un enlace, no cuentan); 0 si no tiene ninguno."""
    run = np.hypot(*np.diff(xyz[:, :2], axis=0).T)
    rise = np.abs(np.diff(xyz[:, 2]))
    sloped = (rise > 0.0) & (run > _SAME_M)
    if not sloped.any():
        return 0.0
    return float(100.0 * rise[sloped].sum() / run[sloped].sum())


def from_pit(rows: Iterable[PitLayerRow], sides: Iterable[RampSides] = ()) -> Breaklines:
    """Las roturas de las polilíneas de una o varias cortas (RF-028-16; A5), **sin muestrear nada**: ``rows`` son las filas de la capa de
    cortas (``design.pit_layer``: leídas de ``des_pit_<vNN>`` o de ``pit_layer_rows``) y ``sides``, el ancho de sus rampas
    (:func:`read_ramp_sides`). Cada pie da un ``toe`` y cada cresta un ``crest`` con la cota de su banco y su altura; cada rampa, su
    ``ramp_toe`` (la pared) y su ``ramp_crest`` (el lado de la corta), de cota variable con su pendiente; en el orden de ``rows``. Lo que
    no se puede dibujar se cuenta con su motivo: una rampa sin ancho (``ramp_without_width``), sin dos estaciones distintas
    (``ramp_degenerate``) o sin pies ni crestas de su corta que digan de qué lado está la pared (``ramp_side_unknown``)."""
    rows = tuple(rows)
    for row in rows:
        if not isinstance(row, PitLayerRow):
            raise TypeError(f"las roturas de una corta salen de filas de su capa (PitLayerRow), no {row!r}")
    widths = {(item.code, item.ramp, item.bench): item for item in sides}
    lines = {id(row): _row_line(row) for row in rows if row.kind in ("foot", "crest")}
    found_levels: dict[tuple[str, int, str], set[float | None]] = {}
    rings: dict[str, list[np.ndarray]] = {}
    for row in rows:
        if row.kind not in ("foot", "crest"):
            continue
        xyz = lines[id(row)]
        found_levels.setdefault((row.code, row.bench, row.kind), set()).add(_level(row, xyz))
        if _is_ring(xyz):
            rings.setdefault(row.code, []).append(np.ascontiguousarray(xyz[:, :2]))

    def height(code: str, bench: int) -> float | None:
        feet = found_levels.get((code, bench, "foot"), set())
        crests = found_levels.get((code, bench, "crest"), set())
        if len(feet) != 1 or len(crests) != 1 or None in feet or None in crests:
            return None
        value = next(iter(crests)) - next(iter(feet))  # type: ignore[operator]
        return value if value > 0.0 else None

    found: list[Breakline] = []
    discarded: Counter[str] = Counter()
    for row in rows:
        if row.kind in ("foot", "crest"):
            xyz = lines[id(row)]
            found.append(Breakline(xyz, "toe" if row.kind == "foot" else "crest", _level(row, xyz), height(row.code, row.bench), row.bench))
            continue
        if row.kind != "ramp":
            continue  # la banda, las revueltas y los rellanos son la misma rampa
        side = widths.get((row.code, row.ramp, row.bench))
        axis = np.asarray(row.points, dtype=np.float64)
        if side is None:
            discarded["ramp_without_width"] += 1
            continue
        if len(side.left_m) != len(axis):
            raise ValueError(f"la rampa «{row.ramp}» de {row.code} tiene {len(axis)} estaciones y {len(side.left_m)} semianchos")
        try:
            edge_left, edge_right = pit_layer.band_edges(axis, side.left_m, side.right_m)
            wall_left = _wall_on_left(axis, side.left_m, side.right_m, rings.get(row.code, []))
        except ValueError:
            discarded["ramp_degenerate"] += 1
            continue
        if wall_left is None:
            discarded["ramp_side_unknown"] += 1
            continue
        toe, crest = (edge_left, edge_right) if wall_left else (edge_right, edge_left)
        for kind, edge in (("ramp_toe", toe), ("ramp_crest", crest)):
            xyz = _distinct(edge)
            found.append(Breakline(xyz, kind, None, None, row.bench, gradient_pct=_gradient_pct(xyz)))
    return Breaklines(tuple(found), MappingProxyType(dict(sorted(discarded.items()))))


_RAMP_COLUMNS = ("ramp", "bench", "half_width_m")
_SIDE_COLUMNS = ("left_m", "right_m")


def read_ramp_sides(conn: sqlite3.Connection, table: str, code: str) -> tuple[RampSides, ...]:
    """El ancho de cada rampa de la tabla de rampas ``table`` (``des_prl_``) de la corta ``code``, agrupadas por rampa y banco en el orden
    de la tabla (como sus ejes en ``pit_layer.read_ramp_lines``): los dos semianchos de una rampa por guía o, si no los tiene (las de la 018
    y una tabla anterior a la 032), su semiancho simétrico. Solo lee."""
    present = {str(row[1]) for row in conn.execute(f'PRAGMA table_info("{table}")')}
    chosen = ", ".join((*_RAMP_COLUMNS, *(name if name in present else "NULL" for name in _SIDE_COLUMNS)))
    grouped: dict[tuple[str, int], list[tuple[float, float]]] = {}
    for ramp, bench, half, left, right in conn.execute(f'SELECT {chosen} FROM "{table}" ORDER BY fid'):
        both = left is not None and right is not None
        grouped.setdefault((str(ramp), int(bench)), []).append((float(left) if both else float(half), float(right) if both else float(half)))
    return tuple(RampSides(code, ramp, bench, [item[0] for item in widths], [item[1] for item in widths]) for (ramp, bench), widths in grouped.items())


# --- La rejilla de bermas (A6) ----------------------------------------------------------------------------------------------

_UNITS_PER_M = 1_000_000
"""La cota de una berma, en micras: la de la tabla ``des_bmt_`` (``design.berms`` agrupa así)."""
_HEIGHT_DECIMALS = 9
"""La altura de banco se redondea a 10⁻⁹ m, como las cifras de la tabla de bermas."""
_CROSSING = 0.5
"""El nivel de la indicadora de una región que traza su borde: el punto medio entre una celda de dentro y una de fuera."""


def _regions(units: np.ndarray, berm: np.ndarray) -> np.ndarray:
    """La región conexa (vecinas de fila o de columna a la misma cota en micras) de cada celda de berma, ``-1`` fuera: su número es el
    índice, entre las celdas de berma en el orden de la rejilla, de su primera celda. Uniones y saltos de puntero vectorizados."""
    nrows, ncols = berm.shape
    cells = np.flatnonzero(berm)
    index = np.full(berm.size, -1, dtype=np.int64)
    index[cells] = np.arange(len(cells), dtype=np.int64)
    flat = units.ravel()
    pairs = []
    for step, joined in ((1, berm[:, :-1] & berm[:, 1:]), (ncols, berm[:-1, :] & berm[1:, :])):
        rows, cols = np.nonzero(joined)
        first = rows * ncols + cols
        same = flat[first] == flat[first + step]
        pairs.append((index[first[same]], index[first[same] + step]))
    left = np.concatenate([item[0] for item in pairs])
    right = np.concatenate([item[1] for item in pairs])
    parent = np.arange(len(cells), dtype=np.int64)
    while True:
        a, b = parent[left], parent[right]
        differ = a != b
        if not differ.any():
            break
        np.minimum.at(parent, np.maximum(a[differ], b[differ]), np.minimum(a[differ], b[differ]))
        while True:
            jumped = parent[parent]
            if np.array_equal(jumped, parent):
                break
            parent = jumped
    found = np.full(berm.size, -1, dtype=np.int64)
    found[cells] = parent
    return found.reshape(berm.shape)


def _vertex_cells(xy: np.ndarray, grid: Grid) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Las dos celdas (fila y columna en ``grid``; pueden caer fuera) entre cuyos centros está cada vértice de un borde trazado: una
    coordenada está en un centro y la otra, a medio camino entre dos."""
    col = (xy[:, 0] - grid.west) / grid.dx - 0.5
    row = (grid.north - xy[:, 1]) / grid.dy - 0.5
    across = np.abs(col - np.round(col)) > 0.25  # a medio camino entre dos columnas
    row_a = np.where(across, np.round(row), np.floor(row)).astype(np.int64)
    col_a = np.where(across, np.floor(col), np.round(col)).astype(np.int64)
    return row_a, col_a, row_a + (~across), col_a + across


def _contiguous(units: np.ndarray, berm: np.ndarray, surface: np.ndarray, rows: np.ndarray, cols: np.ndarray, d_row: np.ndarray,
                d_col: np.ndarray, level: int, up: np.ndarray) -> np.ndarray:
    """La altura (m) hasta la berma contigua desde cada vértice: de su celda de fuera (``rows``, ``cols``) en línea recta (``d_row``,
    ``d_col``) hasta la primera celda de berma de otra cota, más alta si ``up`` y más baja si no; ``NaN`` si antes la superficie se da la
    vuelta (baja de la berma subiendo, sube bajando), no tiene dato o se sale de la rejilla."""
    nrows, ncols = surface.shape
    found = np.full(len(rows), np.nan)
    r, c = rows.copy(), cols.copy()
    active = np.ones(len(rows), dtype=bool)
    zb = level / _UNITS_PER_M
    while active.any():
        inside = (r >= 0) & (r < nrows) & (c >= 0) & (c < ncols)
        active &= inside
        at = np.flatnonzero(active)
        if len(at) == 0:
            break
        rr, cc = r[at], c[at]
        value = surface[rr, cc]
        hit = berm[rr, cc] & (units[rr, cc] != level)
        diff = units[rr, cc] - level
        right_way = np.where(up[at], diff > 0, diff < 0)
        good = hit & right_way
        found[at[good]] = np.round(np.abs(diff[good]) / _UNITS_PER_M, _HEIGHT_DECIMALS)
        with np.errstate(invalid="ignore"):
            turned = ~np.isfinite(value) | np.where(up[at], value < zb - ANCHOR_TOLERANCE_M, value > zb + ANCHOR_TOLERANCE_M)
        active[at[hit | turned]] = False
        r += d_row
        c += d_col
    return found


def _runs(kinds: np.ndarray, closed: bool) -> list[tuple[int, np.ndarray]]:
    """Las rachas de vértices seguidos del mismo tipo (``kinds``: 1 cabeza, 2 pie, 0 ninguno) de un borde: ``(tipo, índices)``; en uno
    cerrado, la racha que cruza el principio va entera y, si todo es del mismo tipo, es un anillo (su primer índice repetido al final)."""
    n = len(kinds)
    if closed and n and bool(np.all(kinds == kinds[0])):
        return [] if kinds[0] == 0 else [(int(kinds[0]), np.append(np.arange(n), 0))]
    order = np.arange(n)
    if closed:
        starts = np.flatnonzero(kinds != np.roll(kinds, 1))
        order = np.roll(order, -int(starts[0]))
    ordered = kinds[order]
    breaks = np.flatnonzero(np.diff(ordered) != 0) + 1
    return [(int(ordered[part[0]]), order[part]) for part in np.split(np.arange(n), breaks) if ordered[part[0]] != 0]


def _lower_median(values: np.ndarray) -> float | None:
    finite = np.sort(values[np.isfinite(values)])
    return None if len(finite) == 0 else float(finite[(len(finite) - 1) // 2])


def from_berm_grid(berms: Raster, surface: Raster) -> Breaklines:
    """Las roturas de la rejilla de cotas de berma ``berms`` (``des_brm_``: la cota real en las celdas de berma, ``NaN`` fuera) de la
    superficie ``surface`` (de la que se midió, en la misma rejilla) (RF-028-16; A6; ver el módulo): por cada región conexa de bermas a una
    cota, sus cabezas (``crest``) y sus pies (``toe``) con **Z = la cota real de la berma**, la altura de banco (la diferencia con la berma
    contigua) y el banco; las regiones por cota y por su primera celda, y en cada una sus líneas en el orden de su borde. Un borde de un solo
    vértice se cuenta (``berm_edge_point``). ``TypeError`` si no son ``Raster``; ``ValueError`` si no son de la misma rejilla o una berma no
    está a la cota de la superficie en su celda (no es su rejilla de bermas). Las entradas no se modifican."""
    if not isinstance(berms, Raster) or not isinstance(surface, Raster):
        raise TypeError("las roturas de las bermas salen de dos Raster: la rejilla de cotas de berma y su superficie")
    if not berms.grid.same_geometry(surface.grid):
        raise ValueError("la rejilla de cotas de berma y la superficie no son de la misma rejilla")
    grid = berms.grid
    values = np.asarray(surface.values, dtype=np.float64)
    berm = np.isfinite(berms.values)
    if not berm.any():
        return Breaklines()
    with np.errstate(invalid="ignore"):
        if not bool(np.all(np.abs(values[berm] - berms.values[berm]) <= ANCHOR_TOLERANCE_M)):
            raise ValueError("una berma no está a la cota de la superficie en su celda: no es la rejilla de bermas de esa superficie")
    units = np.zeros(berm.shape, dtype=np.int64)
    units[berm] = np.rint(berms.values[berm] * _UNITS_PER_M).astype(np.int64)
    levels = np.unique(units[berm])
    regions = _regions(units, berm)
    nrows, ncols = grid.shape
    flat = regions.ravel()
    cells = np.flatnonzero(berm.ravel())
    labels, first = np.unique(flat[cells], return_index=True)
    order = sorted(range(len(labels)), key=lambda k: (int(units.ravel()[cells[first[k]]]), int(cells[first[k]])))
    by_label = np.argsort(flat[cells], kind="stable")
    bounds = np.searchsorted(flat[cells][by_label], labels)
    bounds = np.append(bounds, len(cells))
    found: list[Breakline] = []
    discarded: Counter[str] = Counter()
    for k in order:
        members = cells[by_label[bounds[k]:bounds[k + 1]]]
        member_rows, member_cols = members // ncols, members % ncols
        level = int(units.ravel()[members[0]])
        zb = level / _UNITS_PER_M
        r0, c0 = int(member_rows.min()) - 1, int(member_cols.min()) - 1
        height, width = int(member_rows.max()) - r0 + 2, int(member_cols.max()) - c0 + 2
        indicator = np.zeros((height, width), dtype=np.float64)
        indicator[member_rows - r0, member_cols - c0] = 1.0
        window = Grid(grid.west + c0 * grid.dx, grid.north - r0 * grid.dy, grid.dx, grid.dy, width, height)
        traced = contours_from_raster(Raster(window, indicator, berms.crs, berms.vertical), interval_m=1.0, base_m=_CROSSING,
                                      index_offset_m=0.0, simplify_m=0.0, min_length_m=0.0)
        index = int(np.searchsorted(levels, level))
        for edge in traced:
            row_a, col_a, row_b, col_b = _vertex_cells(edge.xyz, window)
            a_in = indicator[row_a, col_a] == 1.0
            in_row, in_col = np.where(a_in, row_a, row_b) + r0, np.where(a_in, col_a, col_b) + c0
            out_row, out_col = np.where(a_in, row_b, row_a) + r0, np.where(a_in, col_b, col_a) + c0
            on_grid = (out_row >= 0) & (out_row < nrows) & (out_col >= 0) & (out_col < ncols)
            outside = np.full(len(edge.xyz), np.nan)
            outside[on_grid] = values[out_row[on_grid], out_col[on_grid]]
            with np.errstate(invalid="ignore"):
                kinds = np.where(outside < zb - ANCHOR_TOLERANCE_M, 1, np.where(outside > zb + ANCHOR_TOLERANCE_M, 2, 0))
            for kind, taken in _runs(kinds, edge.closed):
                if len(taken) < 2:
                    discarded["berm_edge_point"] += 1
                    continue
                up = np.full(len(taken), kind == 2)
                heights = _contiguous(units, berm, values, out_row[taken], out_col[taken], out_row[taken] - in_row[taken],
                                      out_col[taken] - in_col[taken], level, up)
                xyz = np.column_stack([edge.xyz[taken, :2], np.full(len(taken), zb)])
                bench = index if kind == 2 else (index - 1 if index > 0 else None)
                found.append(Breakline(xyz, "toe" if kind == 2 else "crest", zb, _lower_median(heights), bench))
    return Breaklines(tuple(found), MappingProxyType(dict(sorted(discarded.items()))))


def _result(steps: Iterator[Progress]) -> Any:
    """El resultado del último paso de ``steps``, llevados de una vez (sin ceder el hilo)."""
    last = None
    for last in steps:
        pass
    if last is None:
        raise ValueError("unos pasos sin ningún paso")
    return last.result


def profile_berm_grid(surface: Raster, start: np.ndarray, height: float | np.ndarray, anchor: float | np.ndarray,
                      min_thickness_m: float) -> Raster:
    """La rejilla de cotas de berma (como ``des_brm_``: la cota real en las celdas de berma, ``NaN`` fuera) de la superficie escalonada
    ``surface`` **calculada al vuelo** con el escalonado que la hizo (T36; RF-028-16, RF-013-28): ``design.berms.berms_steps`` con la altura
    de banco ``height`` y el ancla ``anchor`` (m; un número o un mapa por celda: el perfil de cada sector, la rejilla de anclas o «al fondo
    de cada muro») y, como movimiento, las celdas que difieren de la partida ``start`` (m, de la forma de la superficie) más que
    ``min_thickness_m`` (``design.report.moved_cells``): lo mismo que mide la 013 al escalonar. ``TypeError`` si ``surface`` no es un
    ``Raster``; ``ValueError`` (los de ``berms_steps`` y ``moved_cells``) si las formas no casan o el perfil no vale en una celda que se
    mueve. Las entradas no se modifican."""
    if not isinstance(surface, Raster):
        raise TypeError("la rejilla de bermas al vuelo sale de un Raster: la superficie escalonada")
    values = np.asarray(surface.values, dtype=np.float64)
    moved = moved_cells(start, values, min_thickness_m)
    measured: Berms = _result(berms_steps(values, surface.grid, height, anchor, np.zeros(values.shape, dtype=np.int8),
                                          (BermScope("", ""),), moved=moved))
    return Raster(surface.grid, measured.grid, surface.crs, surface.vertical)


# --- La operación -----------------------------------------------------------------------------------------------------------


def breakline_settings(name: str, surface: str, *, sources: Sequence[str] = SOURCES, pits: Iterable[str] = ()) -> dict[str, Any]:
    """Los ajustes de ``des.breaklines``: el nombre de las roturas (el de su dato, ``des_dbk_<nombre>``: por defecto, el de la superficie),
    el del dato de la superficie, las fuentes (de :data:`SOURCES`, en su orden) y las cortas por código (ordenadas). ``ValueError`` si
    una fuente no existe o no hay ninguna, o una corta no es un código de corta o está dos veces."""
    wanted = list(sources)
    if not wanted or any(item not in SOURCES for item in wanted) or len(set(wanted)) != len(wanted):
        raise ValueError(f"las fuentes de las roturas son algunas de {SOURCES}, sin repetir, no {wanted!r}")
    codes = list(pits)
    for code in codes:
        if entities.kind_of_code(code) is not entities.EntityKind.PIT:
            raise ValueError(f"{code!r} no es el código de una corta")
    if len(set(codes)) != len(codes):
        raise ValueError(f"una corta está dos veces en las roturas: {codes!r}")
    return {"name": name, "surface": surface, "sources": [item for item in SOURCES if item in wanted],
            "pits": sorted(codes, key=entities.code_order)}


def breakline_inputs(surface: str, pits: Iterable[tuple[str, str]] = (), *, berms: str | None = None, benching: Iterable[Use] = (),
                     frozen: str | None = None) -> tuple[Use, ...]:
    """Lo que consume ``des.breaklines``: la superficie (el nombre o el uid de su dato) con el papel ``surface`` (con ``frozen``, la de esa
    revisión congelada), de cada corta, el nombre de sus polilíneas (``des_pbl_``) y de sus rampas (``des_prl_``) con sus papeles, si se
    da, la rejilla de cotas de berma ``berms`` (``des_brm_``) con el papel de su familia y, de una superficie de una cantera de la 014, lo
    que define su escalonado (``benching``, :meth:`QuarryBenching.uses`; T36)."""
    found = [Use(surface, provenance.SURFACE_ROLE, frozen=frozen)]
    for polylines, ramps in pits:
        found.append(Use(polylines, provenance.PIT_POLYLINES_ROLE))
        found.append(Use(ramps, provenance.PIT_RAMPS_ROLE))
    if berms is not None:
        found.append(Use(berms, provenance.FAMILIES_BY_CODE[provenance.BERMS_GRID].role))
    found.extend(benching)
    return tuple(dict.fromkeys(found))


def _berm_names(conn: sqlite3.Connection, version: Version) -> dict[str, list[str]]:
    """Las rejillas de cotas de berma vivas de la versión por la operación que las escribió: uid de la operación → sus nombres."""
    prefix = provenance.FAMILIES_BY_CODE[provenance.BERMS_GRID].prefix
    found: dict[str, list[str]] = {}
    for name, in conn.execute("SELECT DISTINCT name FROM gb_dataset WHERE version_uid = ? ORDER BY name", (version.uid,)).fetchall():
        if not str(name).startswith(prefix):
            continue
        record = dataset_registry.get(conn, str(name), version_uid=version.uid)
        if record is not None and record.live:
            found.setdefault(record.operation_uid, []).append(record.name)
    return found


def berm_grid_of(project: StoreProject, version: Version, surface: str) -> str | None:
    """El nombre de la rejilla de cotas de berma (``des_brm_``) viva de la versión ``version`` que escribió **la misma operación** que la
    superficie ``surface`` (su nombre o su uid; la de un escalonado de la 013), o ``None`` si no la tiene (la superficie no es de la versión,
    no está viva o su operación no midió bermas). Solo lee."""
    with project.read() as conn:
        record = dataset_registry.get(conn, surface, version_uid=version.uid)
        if record is None or not record.live:
            return None
        names = _berm_names(conn, version).get(record.operation_uid, [])
    return names[0] if names else None


_QUARRY_SIDES: tuple[tuple[str, Surface], ...] = (
    (provenance.FAMILIES_BY_CODE[provenance.EXPLOITATION_GRID].prefix, Surface.EXPLOITATION),
    (provenance.FAMILIES_BY_CODE[provenance.FINAL_GRID].prefix, Surface.FINAL))


@dataclass(frozen=True, slots=True, eq=False)
class QuarryBenching:
    """El escalonado **registrado** de una superficie de una cantera de la 014 (T36; RF-028-16, RF-028-17): la cantera no guarda su rejilla
    de cotas de berma (``des_brm_``), pero su operación registró cómo escalonó cada superficie. ``surface``, el nombre del dato
    (``des_exp_`` o ``des_fin_``); ``request``, la cantera (sus ajustes: el perfil base y el de cada sector de cada lado, su ancla, sus
    fondos y corredores y su superficie de partida); ``side``, de qué lado es; ``values``, lo que **anotó** la operación (clave → valor): la
    altura y el ancla de cada perfil del lado y el espesor mínimo de la 012."""

    surface: str
    request: QuarryRequest
    side: Surface
    values: Mapping[str, object]

    @property
    def stepping(self) -> QuarrySide:
        """El lado de la cantera que hizo la superficie."""
        return self.request.side(self.side)

    def uses(self, available: Collection[str] = ()) -> tuple[Use, ...]:
        """Lo que las roturas leen al vuelo para su escalonado (entradas de ``des.breaklines``): la superficie de partida
        (:data:`START_SURFACE_ROLE`), la rejilla de anclas del lado con el ancla en rejilla (``anchors``), los fondos y los corredores del
        lado anclado «al fondo de cada muro» (sus papeles de la 014) y la tabla de los sectores si está en ``available`` (los datos
        registrados del proyecto: el perfil de cada celda sale de su sector). La altura y el ancla anotadas no son una entrada: van con la
        superficie, que la cantera reescribe al recalcularse con otros."""
        side = self.stepping
        found = [Use(self.request.start, START_SURFACE_ROLE)]
        if AnchorMode(side.anchor) is AnchorMode.GRID and side.anchor_grid is not None:
            found.append(Use(side.anchor_grid, provenance.ANCHORS_ROLE))
        if AnchorMode(side.anchor) is AnchorMode.NEAREST_FLOOR:
            if self.request.floors is not None:
                found.append(Use(self.request.floors.layer, provenance.FLOORS_LAYER_ROLE))
            if self.request.corridors is not None:
                found.append(Use(self.request.corridors.layer, provenance.CORRIDORS_LAYER_ROLE))
        found.extend(use for use in provenance.sector_inputs(available) if use.role == provenance.SECTORS_ROLE)
        return tuple(dict.fromkeys(found))


def _recorded_number(rows: Mapping[str, Any], key: str, positive: bool) -> float | None:
    """El valor anotado ``key`` como número finito (> 0 con ``positive``), o ``None`` si no lo anotó o no vale."""
    text = rows.get(key)
    if text is None:
        return None
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or (positive and value <= 0.0):
        return None
    return float(value)


def _quarry_benching(conn: sqlite3.Connection, version: Version, surface: str) -> QuarryBenching | None:
    """:func:`quarry_benching_of` con una conexión abierta."""
    origin = design_surface_of(conn, surface, version.uid)
    if origin is None or origin.op_type != provenance.QUARRY:
        return None
    side = next((found for prefix, found in _QUARRY_SIDES if origin.record.name.startswith(prefix)), None)
    if side is None:
        return None
    try:
        request = provenance.quarry_request(origin.settings)
    except ValueError:
        return None
    stepping = request.side(side)
    rows = {str(key): value for key, value in conn.execute(
        "SELECT key, value FROM gb_operation_param WHERE operation_uid = ?", (origin.operation_uid,))}
    values: dict[str, object] = {}
    for code in (stepping.base_profile, *(profile for _sector, profile in stepping.sector_profiles)):
        for param, positive in ((BenchParam.HEIGHT, True), (BenchParam.ANCHOR, False)):
            key = bench_key(code, param)
            value = _recorded_number(rows, key, positive)
            if value is None:
                return None
            values[key] = value
    thickness = _recorded_number(rows, VERIFY_MIN_THICKNESS, False)
    if thickness is None or thickness < 0.0:
        return None
    values[VERIFY_MIN_THICKNESS] = thickness
    return QuarryBenching(origin.record.name, request, side, MappingProxyType(values))


def quarry_benching_of(project: StoreProject, version: Version, surface: str) -> QuarryBenching | None:
    """El escalonado registrado (:class:`QuarryBenching`) de la superficie ``surface`` (su nombre o su uid) de la versión ``version`` si es
    una de las dos de una cantera de la 014 (``des_exp_`` o ``des_fin_``, viva, de ``des.quarry``) cuya operación anotó la altura y el ancla
    de cada perfil de su lado y el espesor mínimo (T36); ``None`` si no (otra superficie, una importada, o una cantera sin ese perfil
    anotado: RF-028-17). Solo lee."""
    with project.read() as conn:
        return _quarry_benching(conn, version, surface)


def _per_label(values: Sequence[float], labels: np.ndarray) -> float | np.ndarray:
    """Un valor por etiqueta como un número, si es el mismo en todas, o un mapa por celda (como el escalonado de la 013)."""
    table = np.asarray(values, dtype=np.float64)
    return float(table[0]) if bool(np.all(table == table[0])) else table[labels]


def _features(project: StoreProject, name: str) -> FeatureLayer:
    layer = load_features(project, name)
    if not isinstance(layer, FeatureLayer):
        raise ValueError(f"«{name}» no es una capa de entidades del proyecto (gis_fea_)")
    return layer


def quarry_berm_grid(project: StoreProject, version: Version, benching: QuarryBenching, *, surface: Raster | None = None) -> Raster:
    """La rejilla de cotas de berma de la superficie de una cantera de la 014 **calculada al vuelo** (T36; RF-028-16) con lo que registró
    su operación (``benching``, :func:`quarry_benching_of`), como la mide la cantera al escalonar cada lado (``design.pipeline``): la altura y
    el ancla anotadas del perfil de cada celda (el del sector, por los sectores de búsqueda de la versión, o el base), o el ancla del lado
    (la rejilla de anclas leída o «al fondo de cada muro»: la cota del fondo más próximo de sus fondos y corredores,
    ``design.quarry.floor_anchor_steps``), y el movimiento frente a su superficie de partida con el espesor mínimo anotado
    (:func:`profile_berm_grid`). ``surface``, la superficie ya leída (si no, se lee). **No se guarda.** Solo lee."""
    request, side = benching.request, benching.stepping
    found = surface if surface is not None else read_surface(project, benching.surface, version_uid=version.uid)
    grid = found.grid
    start = read_surface(project, request.start, version_uid=version.uid)
    if not start.grid.same_geometry(grid):
        raise ValueError(f"la superficie de partida «{request.start}» no es de la rejilla de «{benching.surface}»")
    with project.read() as conn:
        sectors = tuple(sector for sector, _source in search_sectors(conn, project, version.uid))
    labels = sector_labels(sectors, grid).astype(np.intp)
    assigned = dict(side.sector_profiles)
    by_label = [side.base_profile, *(assigned.get(sector.code, side.base_profile) for sector in sectors)]
    values = benching.values
    heights = _per_label([float(values[bench_key(code, BenchParam.HEIGHT)]) for code in by_label], labels)  # type: ignore[arg-type]
    mode = AnchorMode(side.anchor)
    anchor: float | np.ndarray
    if mode is AnchorMode.GRID and side.anchor_grid is not None:
        anchor = read_surface(project, side.anchor_grid, version_uid=version.uid).values
    elif mode is AnchorMode.NEAREST_FLOOR:
        floors = None if request.floors is None else quarry.floor_map(_features(project, request.floors.layer), request.floors,
                                                                       start.values, grid)
        corridors = None if request.corridors is None else quarry.corridor_cells(_features(project, request.corridors.layer),
                                                                                  request.corridors, grid, start=start.values)
        joined = quarry.join_floors(floors, corridors)
        anchor = np.full(grid.shape, np.nan) if joined is None else _result(quarry.floor_anchor_steps(joined, grid)).grid
    else:
        anchor = _per_label([float(values[bench_key(code, BenchParam.ANCHOR)]) for code in by_label], labels)  # type: ignore[arg-type]
    return profile_berm_grid(found, start.values, heights, anchor, float(values[VERIFY_MIN_THICKNESS]))  # type: ignore[arg-type]


def benched_surfaces(project: StoreProject, version: Version) -> tuple[str, ...]:
    """Las superficies de la versión ``version`` con escalonado registrado por una rejilla de cotas de berma (las rejillas vivas que escribió
    la operación de una rejilla de bermas viva, sin ella), por nombre: las que se nombran al rechazar las roturas de una que no lo tiene
    (RF-028-17). Solo lee."""
    prefix = provenance.FAMILIES_BY_CODE[provenance.BERMS_GRID].prefix
    found: list[str] = []
    with project.read() as conn:
        operations = _berm_names(conn, version)
        for name, in conn.execute("SELECT DISTINCT name FROM gb_dataset WHERE version_uid = ? AND kind = 'raster' ORDER BY name",
                                  (version.uid,)).fetchall():
            if str(name).startswith(prefix):
                continue
            record = dataset_registry.get(conn, str(name), version_uid=version.uid)
            if record is not None and record.live and (record.operation_uid in operations
                                                       or _quarry_benching(conn, version, record.name) is not None):
                found.append(record.name)
    return tuple(found)


def _no_benching(project: StoreProject, version: Version, name: str, surface: str) -> DesignError:
    """El rechazo de RF-028-17: la superficie ``surface`` no tiene escalonado registrado (ni rejilla de bermas ni cortas en la versión)."""
    others = benched_surfaces(project, version)
    shown = {"others": ", ".join(others), "others_en": ", ".join(others)} if others else {"others": "ninguna", "others_en": "none"}
    return DesignError("des.breaklines_no_benching", obj=f"Líneas de rotura «{name}»", field="superficie", value=surface, version=version.code,
                       **shown)


def _pit_inputs(project: StoreProject, version: Version, pits: Sequence[str]) -> tuple[list[str], list[tuple[str, str]]]:
    """Las cortas vivas de la versión que piden las roturas (``pits``; ninguna: todas) y el nombre de sus polilíneas y sus rampas.
    ``ValueError`` si se pide una que no es una corta calculada y viva de la versión."""
    with entity_store._consistent(project) as conn:
        heads = {head.code: head for head in pit_layer.pit_heads(project, conn, version) if head.live}
        codes = list(pits) if pits else sorted(heads, key=entities.code_order)
        missing = [code for code in codes if code not in heads]
        if missing:
            raise ValueError(f"las roturas piden cortas que no están calculadas y vivas en {version.code}: {', '.join(missing)}")
        names = []
        for code in codes:
            _table, polylines = pit_layer.pit_data(conn, heads[code], version, provenance.PIT_POLYLINES_ROLE, "polilíneas")
            _table, ramps = pit_layer.pit_data(conn, heads[code], version, provenance.PIT_RAMPS_ROLE, "rampas")
            names.append((polylines, ramps))
    return codes, names


def pit_breaklines(project: StoreProject, version: Version, codes: Sequence[str]) -> Breaklines:
    """Las roturas de las cortas ``codes`` de la versión ``version`` (la fuente :data:`SOURCE_PIT`): sus filas de la capa
    (``pit_layer.pit_layer_rows`` de sus datos vigentes, las mismas que ``des_pit_<vNN>``) y el ancho de sus rampas, por :func:`from_pit`;
    una que ya no está calculada y viva se cuenta (``pit_not_live``). Solo lee."""
    rows: list[PitLayerRow] = []
    sides: list[RampSides] = []
    gone = 0
    with entity_store._consistent(project) as conn:
        heads = {head.code: head for head in pit_layer.pit_heads(project, conn, version) if head.live}
        for code in codes:
            head = heads.get(code)
            if head is None:
                gone += 1
                continue
            source = pit_layer.pit_source(conn, head, version)
            lines, _sky = pit_layer.pit_layer_rows([source])
            rows.extend(lines)
            table, _name = pit_layer.pit_data(conn, head, version, provenance.PIT_RAMPS_ROLE, "rampas")
            sides.extend(read_ramp_sides(conn, table, code))
    found = from_pit(rows, sides)
    return found + Breaklines((), MappingProxyType({"pit_not_live": gone})) if gone else found


def _pit_source(project: StoreProject, version: Version, settings: Mapping[str, Any]) -> Breaklines:
    return pit_breaklines(project, version, [str(code) for code in settings.get("pits", ())])


def berm_breaklines(project: StoreProject, version: Version, surface: str) -> Breaklines:
    """Las roturas de la superficie ``surface`` de la versión ``version`` desde su rejilla de cotas de berma (la fuente
    :data:`SOURCE_BERMS`): la de :func:`berm_grid_of` y la propia superficie, leídas, por :func:`from_berm_grid`; de una superficie de una
    cantera de la 014, la calculada al vuelo con su escalonado registrado (:func:`quarry_berm_grid`, T36); si ya no tiene ninguna de las dos
    (se descartó el escalonado), nada, contado (``berms_not_live``). Solo lee."""
    grid = berm_grid_of(project, version, surface)
    if grid is not None:
        return from_berm_grid(read_surface(project, grid, version_uid=version.uid), read_surface(project, surface, version_uid=version.uid))
    benching = quarry_benching_of(project, version, surface)
    if benching is None:
        return Breaklines((), MappingProxyType({"berms_not_live": 1}))
    found = read_surface(project, surface, version_uid=version.uid)
    return from_berm_grid(quarry_berm_grid(project, version, benching, surface=found), found)


def _berm_source(project: StoreProject, version: Version, settings: Mapping[str, Any]) -> Breaklines:
    return berm_breaklines(project, version, str(settings["surface"]))


_SOURCE_LINES: Mapping[str, Callable[[StoreProject, Version, Mapping[str, Any]], Breaklines]] = MappingProxyType(
    {SOURCE_PIT: _pit_source, SOURCE_BERMS: _berm_source})
"""La función de cada fuente: de lo que lee hoy el proyecto y los ajustes, sus roturas."""


def compute_breaklines(project: StoreProject, version: Version, settings: Mapping[str, Any]) -> Breaklines:
    """Las roturas de los ajustes ``settings`` (:func:`breakline_settings`) en la versión ``version``: las de cada fuente, en el orden de
    :data:`SOURCES`, con sus descartes sumados. Solo lee."""
    found = Breaklines()
    for source in settings["sources"]:
        found = found + _SOURCE_LINES[source](project, version, settings)
    return found


def breaklines_message(name: str, found: Breaklines) -> str:
    """El mensaje de la operación que guardó las roturas ``name``: cuántas y, si las hay, cuántas se descartaron y por qué."""
    text = f"Líneas de rotura «{name}»: {len(found.lines)} líneas"
    if found.discarded:
        why = "; ".join(f"{count} por {discard_text(reason)}" for reason, count in found.discarded.items())
        text += f"; descartadas {sum(found.discarded.values())} ({why})"
    return text


def _check_place(conn: sqlite3.Connection, name: str, locator: str) -> None:
    from ..core.datasets.model import LIVE_STATUSES
    from ..gis.messages import GisError

    rows = conn.execute("SELECT name, status, immutable FROM gb_dataset WHERE store = 'gpkg' AND locator = ?", (locator,)).fetchall()
    live = {str(status) for status in LIVE_STATUSES}
    mine = [row for row in rows if row[0] == name and row[1] in live and not row[2]]
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND lower(name) = lower(?)", (locator,)).fetchone() is not None
    if len(mine) != len(rows) or (exists and not mine):
        raise GisError("gis.output_target_taken", obj=f"Líneas de rotura: «{name}»", field="ubicación", value=locator, name=name)


def breaklines_writer(project: StoreProject, handle: OperationHandle, found: Breaklines) -> Callable[[sqlite3.Connection], tuple[DatasetSpec, ...]]:
    """La escritura de las roturas ``found`` de la operación «en curso» ``handle`` (de ``des.breaklines``): prepara sus filas (lee la
    versión y el CRS del proyecto) y devuelve ``write(conn)``, que en la transacción de escritura ``conn`` comprueba que su sitio está libre
    o es suyo, escribe ``des_dbk_<nombre>_<vNN>`` y devuelve su salida para ``OperationHandle.complete``. ``ValueError`` si la operación no
    es de una versión."""
    if handle.op_type != provenance.BREAKLINES:
        raise ValueError(f"breaklines_writer es de {provenance.BREAKLINES}, no de «{handle.op_type}»")
    name = str(handle.settings["name"])
    crs, _vertical = project_references(project)
    with project.read() as conn:
        version = versions_read.version(conn, handle.version_uid)
    if version is None:
        raise ValueError(f"la operación {handle.uid} no es de una versión")
    spec = provenance.dataset_spec(provenance.BREAKLINES_TABLE, name, version.code, crs_epsg=crs.epsg)
    rows = breakline_rows(found.lines, crs.epsg)

    def write(conn: sqlite3.Connection) -> tuple[DatasetSpec, ...]:
        _check_place(conn, spec.name, spec.locator)
        write_breaklines_table(conn, spec.locator, rows, srs_id=crs.epsg, identifier=f"Líneas de rotura {name} {version.code}",
                               description=f"Líneas de rotura «{name}» de la versión {version.code}, de Geoblender; no editable a mano")
        return (spec,)

    return write


def write_breaklines(project: StoreProject, handle: OperationHandle) -> tuple[DatasetRecord, ...]:
    """Calcula y guarda las roturas de la operación «en curso» ``handle`` (de ``des.breaklines``) con sus ajustes: lee sus fuentes
    (:func:`compute_breaklines`), escribe ``des_dbk_<nombre>_<vNN>`` y la completa en **una** transacción. Lo usan guardar y recalcular."""
    if handle.op_type != provenance.BREAKLINES:
        raise ValueError(f"write_breaklines es de {provenance.BREAKLINES}, no de «{handle.op_type}»")
    with project.read() as conn:
        version = versions_read.version(conn, handle.version_uid)
    if version is None:
        raise ValueError(f"la operación {handle.uid} no es de una versión")
    found = compute_breaklines(project, version, handle.settings)
    write = breaklines_writer(project, handle, found)
    with project.write_transaction() as conn:
        return handle.complete(conn, outputs=write(conn), message=breaklines_message(str(handle.settings["name"]), found))


def save_breaklines(project: StoreProject, surface: str, *, version: str, name: str | None = None, pits: Iterable[str] = (),
                    frozen: str | None = None) -> tuple[DatasetRecord, ...]:
    """Las roturas de la superficie ``surface`` (el nombre de su dato; congelada si se da ``frozen``) en la versión ``version`` (uid o
    código; editable), con el nombre ``name`` (por defecto, el de la superficie), de las cortas ``pits`` (por código; ninguna: todas las
    calculadas y vivas de la versión) y de la rejilla de cotas de berma de la superficie (:func:`berm_grid_of`), si la tiene, o de su
    escalonado registrado de cantera de la 014 (:func:`quarry_benching_of`, T36): las fuentes son las que hay. Con el mismo nombre en la misma versión, sustituye su contenido. Rechazos sin escribir nada: los de
    ``design.store.require_version`` (RF-009-21), ``ValueError`` si se pide una corta que no está, ``des.breaklines_no_benching`` si no hay
    escalonado registrado (ni cortas, ni rejilla de bermas, ni cantera con su perfil; RF-028-17) y los de la procedencia."""
    found_version = require_version(project, version, provenance.BREAKLINES)
    codes, names = _pit_inputs(project, found_version, list(pits))
    berms = berm_grid_of(project, found_version, surface)
    benching = None if berms is not None else quarry_benching_of(project, found_version, surface)
    stepped = berms is not None or benching is not None
    sources = [source for source, present in ((SOURCE_PIT, bool(codes)), (SOURCE_BERMS, stepped)) if present]
    shown = surface if name is None else name
    if not sources:
        raise _no_benching(project, found_version, shown, surface)
    settings = breakline_settings(shown, surface, sources=sources, pits=codes)
    provenance.dataset_name(provenance.BREAKLINES_TABLE, settings["name"])  # un nombre sin letras ni cifras no vale
    with run_operation(project, provenance.BREAKLINES, settings=settings, inputs=breakline_inputs(
            surface, names, berms=berms, benching=() if benching is None else benching.uses(available_tables(project)), frozen=frozen),
                       version=found_version.uid) as handle:
        return write_breaklines(project, handle)


def recompute_breaklines(request: RecomputeRequest) -> OperationHandle:
    """La función de recálculo de ``des.breaklines`` (RF-008-26): las mismas roturas con lo vigente y los mismos ajustes, en una operación
    nueva que sustituye a la antigua, hecha al volver. Solo la llama «Recalcular lo obsoleto»."""
    if not isinstance(request, RecomputeRequest):
        raise TypeError(f"se recalcula una RecomputeRequest, no {request!r}")
    if request.op_type != provenance.BREAKLINES:
        raise ValueError(f"recompute_breaklines repite {provenance.BREAKLINES}, no «{request.op_type}»")
    project: StoreProject = request.project  # type: ignore[assignment]
    with request.operation() as handle:
        write_breaklines(project, handle)
    return handle


# --- La tabla ---------------------------------------------------------------------------------------------------------------


def breakline_rows(lines: Iterable[Breakline], srs_id: int) -> list[tuple[Any, ...]]:
    """Las filas de ``des_dbk_`` (plan §5.2), en el orden de ``lines``: la geometría ``LINESTRING`` con Z en el SRS ``srs_id`` y
    :data:`COLUMN_NAMES`."""
    found: list[tuple[Any, ...]] = []
    for line in lines:
        if not isinstance(line, Breakline):
            raise TypeError(f"una rotura es una Breakline, no {line!r}")
        found.append((encode_geometry(GEOMETRY_TYPE, line.xyz, srs_id, True), line.kind, line.level_m, line.bench_height_m, line.bench,
                      line.length_m, line.gradient_pct))
    return found


def write_breaklines_table(conn: sqlite3.Connection, table: str, rows: Sequence[tuple[Any, ...]], *, srs_id: int, identifier: str,
                           description: str = "") -> None:
    """Escribe en ``conn`` la tabla de roturas ``table`` con ``rows`` (:func:`breakline_rows`): la crea si falta (líneas con Z en el SRS
    ``srs_id``) o le cambia las filas si ya está, con la extensión de sus líneas en ``gpkg_contents``. No confirma."""
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND lower(name) = lower(?)", (table,)).fetchone()
    if exists is not None:
        conn.execute(f'DELETE FROM "{table}"')
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_sequence'").fetchone() is not None:
            conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))  # los fid, otra vez desde 1: lo mismo da los mismos bytes
    else:
        create_feature_table(conn, table, GEOMETRY_TYPE, srs_id, True, COLUMNS, identifier, description)
    insert_rows(conn, table, ("geom", *COLUMN_NAMES), list(rows))
    if rows:
        boxes = np.array([decode_geometry(row[0]).envelope[:4] for row in rows], dtype=np.float64)
        conn.execute("UPDATE gpkg_contents SET min_x = ?, max_x = ?, min_y = ?, max_y = ? WHERE table_name = ?",
                     (float(boxes[:, 0].min()), float(boxes[:, 1].max()), float(boxes[:, 2].min()), float(boxes[:, 3].max()), table))


def read_breaklines_table(conn: sqlite3.Connection, table: str) -> tuple[Breakline, ...]:
    """Las roturas de la tabla ``table``, por ``fid``, como :class:`Breakline` bit a bit. ``ValueError`` si una fila no es una línea con Z."""
    found: list[Breakline] = []
    for fid, blob, kind, level, height, bench, length, gradient in conn.execute(f'SELECT fid, geom, {", ".join(COLUMN_NAMES)} FROM "{table}" ORDER BY fid'):
        geometry = decode_geometry(bytes(blob))
        if geometry.geometry_type != GEOMETRY_TYPE or not geometry.has_z:
            raise ValueError(f"la fila {fid} de «{table}» no es una línea con Z")
        xyz = np.ascontiguousarray(geometry.coords, dtype=np.float64).reshape(-1, 3)
        found.append(Breakline(xyz, str(kind), level, height, None if bench is None else int(bench), float(length), gradient))
    return tuple(found)


def read_breaklines(project: StoreProject, name: str, *, version_uid: str) -> tuple[Breakline, ...]:
    """Las roturas ``name`` guardadas en la versión ``version_uid`` (:func:`read_breaklines_table`); ``ValueError`` si no están."""
    from ..core.datasets import registry as dataset_registry

    with project.read() as conn:
        record = dataset_registry.get(conn, provenance.dataset_name(provenance.BREAKLINES_TABLE, name), version_uid=version_uid)
        if record is None or not record.live:
            raise ValueError(f"no hay líneas de rotura «{name}» vigentes en la versión")
        return read_breaklines_table(conn, record.locator)
