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

Las bermas (T17), las pistas (T18), los bordes (T19) y los filtros (T20) son **otras fuentes** que se añaden a :data:`SOURCES` y a
``_SOURCE_LINES`` con su función, sus entradas y sus motivos de descarte; la operación, la tabla y el recuento no cambian.

**La operación** ``des.breaklines`` (de versión; ``design.provenance``): sus ajustes (:func:`breakline_settings`: el nombre, la
superficie, las fuentes y las cortas por código), lo que consume (:func:`breakline_inputs`: la superficie con el papel ``surface`` y, de
cada corta, sus polilíneas y sus rampas) y nada de parámetros (los filtros de D-5 son de la T20). Guardar (:func:`save_breaklines`) y
recalcular (:func:`recompute_breaklines`) hacen lo mismo con la operación «en curso» (:func:`write_breaklines`): leen las fuentes,
calculan y escriben ``des_dbk_<superficie>_<vNN>`` y completan en **una** transacción (:func:`breaklines_writer`, que usará el trabajo de
la T18 desde el hilo de Blender).

**La tabla** (plan §5.2): una capa de líneas con Z del GeoPackage del proyecto, una fila por rotura, con :data:`COLUMN_NAMES`; no editable a
mano (RF-008-56). Este módulo es **perezoso** (``design.provenance`` declara la operación). Python puro y numpy (nivel 8).
"""

from __future__ import annotations

import math
import sqlite3
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.datasets.model import DatasetRecord, DatasetSpec
from ..core.gpkg.base import ColumnDef, create_feature_table
from ..core.gpkg.wkb import decode_geometry, encode_geometry
from ..core.provenance.operations import OperationHandle, Use
from ..core.provenance.operations import operation as run_operation
from ..core.provenance.recompute import RecomputeRequest
from ..core.versions import read as versions_read
from ..core.versions.model import Version
from ..gis.store import StoreProject, insert_rows, project_references
from . import entities, entity_store, pit_layer, provenance
from .pit_layer import PitLayerRow
from .store import require_version

__all__ = [
    "COLUMNS",
    "COLUMN_NAMES",
    "DISCARD_REASONS",
    "GEOMETRY_TYPE",
    "KINDS",
    "SIDE_PROBES",
    "SOURCES",
    "SOURCE_PIT",
    "Breakline",
    "Breaklines",
    "RampSides",
    "breakline_inputs",
    "breakline_rows",
    "breakline_settings",
    "breaklines_message",
    "breaklines_writer",
    "compute_breaklines",
    "discard_text",
    "from_pit",
    "pit_breaklines",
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
SOURCES: tuple[str, ...] = (SOURCE_PIT,)
"""Las fuentes de las roturas, en el orden en que se escriben: hoy la corta (T16); las bermas, las pistas y los bordes las añaden sus tareas."""
DISCARD_REASONS: Mapping[str, str] = MappingProxyType({
    "ramp_without_width": "rampa sin su ancho",
    "ramp_side_unknown": "rampa sin pies ni crestas que digan de qué lado está la pared",
    "ramp_degenerate": "rampa sin dos estaciones distintas",
    "pit_not_live": "corta descartada o sin calcular",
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


def breakline_inputs(surface: str, pits: Iterable[tuple[str, str]] = (), *, frozen: str | None = None) -> tuple[Use, ...]:
    """Lo que consume ``des.breaklines``: la superficie (el nombre o el uid de su dato) con el papel ``surface`` (con ``frozen``, la de esa
    revisión congelada) y, de cada corta, el nombre de sus polilíneas (``des_pbl_``) y de sus rampas (``des_prl_``) con sus papeles."""
    found = [Use(surface, provenance.SURFACE_ROLE, frozen=frozen)]
    for polylines, ramps in pits:
        found.append(Use(polylines, provenance.PIT_POLYLINES_ROLE))
        found.append(Use(ramps, provenance.PIT_RAMPS_ROLE))
    return tuple(found)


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


_SOURCE_LINES: Mapping[str, Callable[[StoreProject, Version, Mapping[str, Any]], Breaklines]] = MappingProxyType({SOURCE_PIT: _pit_source})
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
    calculadas y vivas de la versión). Con el mismo nombre en la misma versión, sustituye su contenido. Rechazos sin escribir nada: los de
    ``design.store.require_version`` (RF-009-21), ``ValueError`` si se pide una corta que no está, y los de la procedencia."""
    found_version = require_version(project, version, provenance.BREAKLINES)
    codes, names = _pit_inputs(project, found_version, list(pits))
    settings = breakline_settings(surface if name is None else name, surface, pits=codes)
    provenance.dataset_name(provenance.BREAKLINES_TABLE, settings["name"])  # un nombre sin letras ni cifras no vale
    with run_operation(project, provenance.BREAKLINES, settings=settings, inputs=breakline_inputs(surface, names, frozen=frozen),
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
