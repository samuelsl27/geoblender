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
baja, pie si más alta; trozos que, lejos de una cara, limpian los filtros de D-5, T20). Las rachas de vértices de un mismo tipo son las líneas, **con Z = zb en todos sus vértices** (nunca una cota supuesta
en un múltiplo de nada: RF-028-16); una racha de un solo vértice se cuenta (``berm_edge_point``). **Sin los dientes de las celdas**
(T38): en un borde oblicuo o curvo esa traza sigue la escalera de las celdas (≈ 5 % más larga que la línea real), así que cada línea se
alisa con una media móvil a lo largo de ella de :data:`_DESTAIR_CELLS` celdas (:func:`_destair`; los extremos de una abierta no se
mueven) y ningún vértice se aparta más de media diagonal de celda de donde lo pone la traza; un tramo recto a lo largo de las celdas queda
bit a bit. Trazarlas sobre la superficie continua (la curva justo por debajo o por encima de la cota de la berma, en una banda de una
celda) no sirve en estas superficies: la berma es exactamente llana y la cara empieza en la celda de al lado, así que esa curva o sigue
la misma escalera o se sale de la banda y se rompe. **La altura de banco** es la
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

**Las pistas** (T18, :func:`from_roads`, A7 y plan §5.8, 2): de cada pista calculada de la 017, sus filas de la capa de ejes (el eje por
estaciones con la rasante en la Z y la anchura de su calzada, de sus datos vigentes, :func:`road_rows`). Sus dos bordes son el eje desplazado
en planta ± ``width_m``/2 con la Z de la rasante en cada estación; cada vértice, un **pie** (``ramp_toe``) si la superficie, una celda más
allá del borde, queda por encima de la rasante, o una **cabeza** (``ramp_crest``) si queda por debajo: una pista que pasa de desmonte a
terraplén da un trozo de cada uno. Donde el desplazamiento se cruza a sí mismo (radios menores que la mitad de la anchura), el borde se
recorta en el cruce y se cuenta.

**Los bordes** (T19, :func:`edges`, A8; RF-028-18): donde la superficie se separa **del terreno del que parte** (:func:`terrain_of`: la
partida de la operación que la escribió, siguiendo la cadena de superficies de diseño y de entidades hasta el terreno), *marching squares*
sobre diseño − terreno con 1 mm de tolerancia: el límite de lo que baja es ``edge_cut`` y el de lo que sube, ``edge_fill``, con la Z del
diseño; el paso directo de excavación a relleno no es un borde con el terreno y se cuenta. Y el contorno de cada plataforma de la capa de
entidades de la 015 (:func:`platform_rings`, ``des_enl``) con la Z de la superficie (``platform``). Se piden aparte (``edges=True``) y
valen **sin escalonado registrado** (RF-028-17: entonces solo los bordes).

**El cálculo, sin el proyecto** (T18): :func:`read_breakline_sources` lee lo que usan las fuentes (:class:`BreaklineSources`; de una
cantera, :class:`QuarryTerms`) y :func:`breaklines_from` calcula con eso, la superficie y la rejilla de bermas. Así lo hace el trabajo
``des_breaklines`` (``design.jobs``: el hilo de Blender lee y copia, el trabajo calcula, y el hilo de Blender escribe con
:func:`breaklines_writer`) y así :func:`compute_breaklines`, en el hilo que llama.

**La operación** ``des.breaklines`` (de versión; ``design.provenance``): sus ajustes (:func:`breakline_settings`: el nombre, la
superficie, las fuentes y las cortas por código), lo que consume (:func:`breakline_inputs`: la superficie con el papel ``surface``, de
cada corta, sus polilíneas y sus rampas, y la rejilla de cotas de berma del escalonado que hizo la superficie, :func:`berm_grid_of`, o, de
una cantera de la 014, lo que leen al vuelo para su escalonado, :meth:`QuarryBenching.uses`: la superficie de partida, la rejilla de anclas
o los fondos y corredores, y los sectores; el perfil y el ancla anotados van con la superficie, que la cantera reescribe al recalcularse) y
los seis umbrales de D-5 como parámetros (:data:`FILTER_PARAMS`, T20). Las fuentes salen de lo que tiene la versión: la corta, si hay cortas; las bermas, si
la superficie tiene su rejilla o es de una cantera con su escalonado registrado. **Sin escalonado registrado** (nada de eso), se rechaza (RF-028-17, ``des.breaklines_no_benching``):
dice por qué y qué superficies de la versión lo tienen (:func:`benched_surfaces`), y no deduce bermas de las curvas; las curvas y los
bordes se siguen pidiendo aparte. Guardar (:func:`save_breaklines`) y
recalcular (:func:`recompute_breaklines`) hacen lo mismo con la operación «en curso» (:func:`write_breaklines`): leen las fuentes,
calculan y escriben ``des_dbk_<superficie>_<vNN>`` y completan en **una** transacción (:func:`breaklines_writer`, que usará el trabajo de
la T18 desde el hilo de Blender).

**Los filtros** (T20, :func:`filter_breaklines`; RF-028-19, D-5): las roturas de cada fuente se conservan solo si cumplen los umbrales
que le tocan (:data:`FILTERED`; parámetros ``des.breaklines.*``, HIPÓTESIS, :class:`BreaklineFilters`): las cabezas y los pies de la
rejilla de bermas, a no más de una distancia de una celda de berma de su cota y de una celda de cara (más inclinada que un ángulo); las
trazadas en la rejilla, con un mínimo de vértices; todas, con una longitud mínima; y se simplifican con una tolerancia. Lo que se quita se
cuenta por motivo, y el mensaje de la operación dice cuántas se descartaron y por qué (:func:`breaklines_message`).

**Lo que heredan los MDT de los avances** (T24; D-16): el escalonado registrado **propio** de una superficie (:func:`own_benching_settings`:
las cortas cuya superficie es ella, su rejilla de bermas o su escalonado de cantera, y las pistas de la versión; :func:`pit_surfaces`) y los
umbrales de la versión sin abrir una operación (:func:`filters_in`). El recorte con el área avanzada es de ``reserves.advance_breaklines``:
``design`` no sabe nada de los avances.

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
from ..gis.raster import sample as sample_raster
from ..gis.store import StoreProject, insert_rows, load_features, project_references
from ..gis.vector import FeatureLayer
from . import entities, entity_layer, entity_store, pit_layer, provenance, quarry, road_layer
from .berms import ANCHOR_TOLERANCE_M, Berms, BermScope, berms_steps
from .messages import DesignError
from .model import AnchorMode, QuarryRequest, QuarrySide, Surface
from .params import (
    BREAKLINE_PARAMS,
    BREAKLINES_BERM_DIST,
    BREAKLINES_FACE_DIST,
    BREAKLINES_FACE_MIN,
    BREAKLINES_MIN_LENGTH,
    BREAKLINES_MIN_VERTICES,
    BREAKLINES_SIMPLIFY,
    VERIFY_MIN_THICKNESS,
    BenchParam,
    bench_key,
)
from .pit_layer import PitLayerRow
from .road_layer import RoadLayerRow
from .report import moved_cells
from .store import design_surface_of, require_version
from .surfaces import read_surface
from .zones import sector_labels

__all__ = [
    "COLUMNS",
    "COLUMN_NAMES",
    "DISCARD_REASONS",
    "EDGE_SOURCES",
    "FILTERED",
    "FILTER_KEYS",
    "FILTER_PARAMS",
    "GEOMETRY_TYPE",
    "KINDS",
    "ROAD_CROSSING_WINDOW",
    "SIDE_PROBES",
    "SOURCES",
    "SOURCE_BERMS",
    "SOURCE_PIT",
    "SOURCE_EDGES",
    "SOURCE_PLATFORMS",
    "SOURCE_ROADS",
    "START_SURFACE_ROLE",
    "Breakline",
    "BreaklineFilters",
    "BreaklineSources",
    "Breaklines",
    "QuarryBenching",
    "QuarryTerms",
    "RampSides",
    "benched_surfaces",
    "berm_breaklines",
    "berm_grid_of",
    "breakline_inputs",
    "breakline_request",
    "breakline_rows",
    "breakline_settings",
    "breaklines_from",
    "breaklines_message",
    "breaklines_writer",
    "compute_breaklines",
    "discard_text",
    "edges",
    "filter_breaklines",
    "filters_in",
    "filters_of",
    "from_berm_grid",
    "from_pit",
    "from_roads",
    "own_benching_settings",
    "pit_breaklines",
    "pit_surfaces",
    "platform_rings",
    "profile_berm_grid",
    "quarry_benching_of",
    "quarry_berm_grid",
    "quarry_terms",
    "read_breakline_sources",
    "read_breaklines",
    "read_breaklines_table",
    "read_ramp_sides",
    "recompute_breaklines",
    "road_rows",
    "save_breaklines",
    "terms_berm_grid",
    "terrain_of",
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
SOURCE_ROADS = "roads"
SOURCE_EDGES = "edges"
SOURCE_PLATFORMS = "platforms"
SOURCES: tuple[str, ...] = (SOURCE_PIT, SOURCE_BERMS, SOURCE_ROADS, SOURCE_EDGES, SOURCE_PLATFORMS)
"""Las fuentes de las roturas, en el orden en que se escriben: la corta (T16), la rejilla de bermas (T17), las pistas (T18) y los bordes
con el terreno y los contornos de las plataformas (T19)."""
EDGE_SOURCES: tuple[str, ...] = (SOURCE_EDGES, SOURCE_PLATFORMS)
"""Las fuentes de los bordes (T19; RF-028-18): se piden aparte (``edges=True``) y valen sin escalonado registrado (RF-028-17)."""
DISCARD_REASONS: Mapping[str, str] = MappingProxyType({
    "ramp_without_width": "rampa sin su ancho",
    "ramp_side_unknown": "rampa sin pies ni crestas que digan de qué lado está la pared",
    "ramp_degenerate": "rampa sin dos estaciones distintas",
    "pit_not_live": "corta descartada o sin calcular",
    "berm_edge_point": "borde de berma de un solo punto",
    "berms_not_live": "rejilla de cotas de berma descartada o sin calcular",
    "road_without_width": "pista sin la anchura de su calzada",
    "road_degenerate": "pista sin dos estaciones distintas",
    "road_edge_crossed": "tramo de borde de pista que se cruza a sí mismo (radio menor que la mitad de la anchura), recortado",
    "road_edge_point": "borde de pista de un solo punto",
    "road_side_unknown": "tramo de borde de pista donde la superficie no se separa de la rasante",
    "road_not_live": "pista descartada o sin calcular",
    "edges_without_terrain": "superficie sin terreno de partida del que separarse",
    "edge_cut_fill": "tramo de paso directo de excavación a relleno, que no es un borde con el terreno",
    "edge_point": "borde de excavación o de relleno de un solo punto",
    "platform_discarded": "plataforma descartada",
    "platform_outside": "tramo del contorno de una plataforma fuera de la superficie",
    "platforms_not_live": "capa de entidades descartada o sin escribir",
    "far_from_berm": "tramo de cabeza o pie más lejos de una celda de berma de su cota que la distancia máxima",
    "far_from_face": "tramo de cabeza o pie más lejos de una cara que la distancia máxima",
    "too_few_vertices": "rotura o trozo con menos vértices que el mínimo",
    "too_short": "rotura o trozo más corto que la longitud mínima",
    "advance_without_benching": "frente de un avance cuya superficie de partida no tiene escalonado registrado propio",
})
"""Los motivos por los que una fuente no da una rotura, con su texto (plan §5.3); los cuatro penúltimos, los de los filtros de D-5 (T20;
RF-028-19); el último, el de un frente de un avance sin herencia trazable (T24, D-16: lo cuenta ``reserves.advance_breaklines``)."""
SIDE_PROBES = 64
ROAD_CROSSING_WINDOW = 4.0
"""Hasta dónde se busca, a lo largo del eje (en semianchos de la pista, antes y después), el cruce que cierra el lazo de un borde que se
cruza a sí mismo: llega a giros de unos 150°; en uno más cerrado el borde se corta en dos sin unirlo."""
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
_DESTAIR_CELLS = 4.0
"""La ventana de la media móvil que quita la escalera de las celdas a una cabeza o un pie de la rejilla de bermas (T38), en celdas: la
escalera de un borde oblicuo se repite cada pocas celdas y una esquina de verdad se redondea poco (además, ningún vértice se aparta más de
media diagonal de celda de donde lo pone el trazado por celdas)."""
_STILL_M = 1e-9
"""Un vértice que la media movería menos que esto se queda donde está, bit a bit: un tramo recto no se mueve por el redondeo."""


def _destair(xy: np.ndarray, closed: bool, dx: float, dy: float) -> np.ndarray:
    """La línea ``xy`` ``(n, 2)`` (en un anillo, ``closed``, sin repetir el primer vértice) **sin la escalera de las celdas** (T38; A6.2):
    cada vértice va a la media de la propia línea a lo largo de una ventana de :data:`_DESTAIR_CELLS` celdas centrada en él (en una abierta,
    más corta cerca de los extremos, que no se mueven; en un anillo, como mucho un cuarto de su perímetro), y nunca a más de media diagonal de
    celda (``dx``, ``dy``) de donde estaba. La entrada no se modifica."""
    count = len(xy)
    if count < 3:
        return xy
    rel = xy - xy[0]
    path = np.vstack([rel, rel[:1]]) if closed else rel
    seg = np.hypot(*np.diff(path, axis=0).T)
    at = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(at[-1])
    if not total > 0.0:
        return xy
    area = np.concatenate([np.zeros((1, 2)), np.cumsum(0.5 * (path[:-1] + path[1:]) * seg[:, None], axis=0)])
    slope = np.diff(path, axis=0) / np.where(seg > 0.0, seg, 1.0)[:, None]

    def integral(t: np.ndarray) -> np.ndarray:
        """La integral de la línea (relativa a su primer vértice) desde su principio hasta la longitud ``t``; en un anillo, con vueltas."""
        turns = np.floor(t / total) if closed else np.zeros_like(t)
        t = t - turns * total
        k = np.clip(np.searchsorted(at, t, side="right") - 1, 0, len(seg) - 1)
        u = (t - at[k])[:, None]
        return area[k] + u * path[k] + 0.5 * u * u * slope[k] + turns[:, None] * area[-1]

    here = at[:count]
    window = 0.5 * _DESTAIR_CELLS * max(dx, dy)
    half = np.full(count, min(window, 0.125 * total)) if closed else np.minimum(window, np.minimum(here, total - here))
    moving = np.flatnonzero(half > 0.0)
    shift = np.zeros_like(rel)
    mean = (integral(here[moving] + half[moving]) - integral(here[moving] - half[moving])) / (2.0 * half[moving])[:, None]
    shift[moving] = mean - rel[moving]
    size = np.hypot(shift[:, 0], shift[:, 1])
    reach = 0.5 * math.hypot(dx, dy)
    shift *= np.where(size > reach, reach / np.where(size > 0.0, size, 1.0), 1.0)[:, None]
    shift[size <= _STILL_M] = 0.0
    return xy + shift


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
                ring = len(taken) > 2 and taken[0] == taken[-1]
                xy = _destair(edge.xyz[taken[:-1] if ring else taken, :2], ring, grid.dx, grid.dy)
                xyz = np.column_stack([np.vstack([xy, xy[:1]]) if ring else xy, np.full(len(taken), zb)])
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


# --- Las pistas (A7) --------------------------------------------------------------------------------------------------------


def _surface_at(surface: Raster, xy: np.ndarray) -> np.ndarray:
    """La cota de la celda de ``surface`` en la que cae cada punto ``xy`` ``(p, 2)``; ``NaN`` fuera de la rejilla o sin dato."""
    grid = surface.grid
    col = np.floor((xy[:, 0] - grid.west) / grid.dx)
    row = np.floor((grid.north - xy[:, 1]) / grid.dy)
    nrows, ncols = grid.shape
    inside = (col >= 0) & (col < ncols) & (row >= 0) & (row < nrows)
    found = np.full(len(xy), np.nan)
    found[inside] = np.asarray(surface.values, dtype=np.float64)[row[inside].astype(np.int64), col[inside].astype(np.int64)]
    return found


def _road_kinds(surface: Raster, probes: np.ndarray, levels: np.ndarray) -> np.ndarray:
    """El tipo de cada vértice de un borde de pista (2 pie, 1 cabeza, 0 ninguno): la superficie en su punto de prueba (una celda más allá
    del borde), por encima de la rasante ``levels`` más de 1 mm, por debajo, o ni lo uno ni lo otro (o sin dato)."""
    found = _surface_at(surface, probes)
    with np.errstate(invalid="ignore"):
        return np.where(found > levels + LEVEL_TOLERANCE_M, 2, np.where(found < levels - LEVEL_TOLERANCE_M, 1, 0)).astype(np.int8)


def _true_runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Las rachas de ``True`` de ``mask``: ``(primera, última)``, en su orden."""
    step = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(step == 1).tolist(), (np.flatnonzero(step == -1) - 1).tolist(), strict=True))


def _crossing(xy: np.ndarray, before: np.ndarray, after: np.ndarray) -> tuple[int, int, float] | None:
    """El cruce de un tramo ``p`` de ``before`` con uno ``q`` de ``after`` (tramos de la polilínea ``xy``: el ``k`` va de ``xy[k]`` a
    ``xy[k + 1]``): el del ``p`` más alto y, con él, el ``q`` más bajo, con la fracción ``t`` del cruce en ``p``; ``None`` si no se cortan."""
    if len(before) == 0 or len(after) == 0:
        return None
    a0, b0 = xy[before][:, None, :], xy[after][None, :, :]
    r, s = xy[before + 1][:, None, :] - a0, xy[after + 1][None, :, :] - b0
    gap = b0 - a0
    denom = r[..., 0] * s[..., 1] - r[..., 1] * s[..., 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (gap[..., 0] * s[..., 1] - gap[..., 1] * s[..., 0]) / denom
        u = (gap[..., 0] * r[..., 1] - gap[..., 1] * r[..., 0]) / denom
        hit = (denom != 0.0) & (t >= 0.0) & (t <= 1.0) & (u >= 0.0) & (u <= 1.0)
    if not hit.any():
        return None
    ii, jj = np.nonzero(hit)
    k = int(np.lexsort((jj, -ii))[0])
    return int(before[ii[k]]), int(after[jj[k]]), float(t[ii[k], jj[k]])


def _untangle(xyz: np.ndarray, kinds: np.ndarray, axis_xy: np.ndarray, chain: np.ndarray, half: float
              ) -> tuple[list[tuple[np.ndarray, np.ndarray]], int]:
    """Un borde de pista ``xyz`` (un vértice por estación del eje ``axis_xy``, de abscisa ``chain``) sin los tramos en que el desplazamiento
    se cruza a sí mismo (plan §5.8, 2): los que van **al revés** que su tramo del eje (un radio menor que ``half``). Cada racha de ellos se
    recorta en el cruce del borde de antes con el de después (buscado a :data:`ROAD_CROSSING_WINDOW` semianchos a lo largo del eje), con la
    Z interpolada en el tramo de antes; sin cruce, el borde se corta en dos. Devuelve los trozos (vértices y tipos) y cuántos tramos se
    recortaron."""
    backwards = (np.diff(xyz[:, :2], axis=0) * np.diff(axis_xy, axis=0)).sum(axis=1) <= 0.0
    runs = _true_runs(backwards)
    if not runs:
        return [(xyz, kinds)], 0
    window = ROAD_CROSSING_WINDOW * half
    segments = len(xyz) - 1
    pieces: list[tuple[np.ndarray, np.ndarray]] = []
    points: list[np.ndarray] = []
    types: list[np.ndarray] = []
    taken, crossed = 0, 0
    for first, last in runs:
        if first < taken:
            continue  # dentro de un lazo ya recortado
        crossed += 1
        low = max(taken, int(np.searchsorted(chain, chain[first] - window, side="left")))
        before = np.arange(low, first)
        high = min(segments - 1, int(np.searchsorted(chain, chain[last + 1] + window, side="right")) - 2)
        after = np.arange(last + 1, high + 1)
        after = after[~backwards[after]]
        found = _crossing(xyz[:, :2], before, after)
        if found is None:
            points.append(xyz[taken:first + 1])
            types.append(kinds[taken:first + 1])
            pieces.append((np.vstack(points), np.concatenate(types)))
            points, types, taken = [], [], last + 1
            continue
        p, q, t = found
        points.extend((xyz[taken:p + 1], (xyz[p] + t * (xyz[p + 1] - xyz[p]))[None, :]))
        types.extend((kinds[taken:p + 1], kinds[p:p + 1]))
        taken = q + 1
    points.append(xyz[taken:])
    types.append(kinds[taken:])
    pieces.append((np.vstack(points), np.concatenate(types)))
    return pieces, crossed


def _zero_runs(kinds: np.ndarray) -> int:
    """Cuántas rachas de vértices sin tipo (0) tiene un trozo de borde."""
    return len(_true_runs(kinds == 0))


def from_roads(rows: Iterable[RoadLayerRow], surface: Raster) -> Breaklines:
    """Las roturas de las pistas de la 017 (RF-028-16; A7 y plan §5.8, 2): ``rows`` son sus filas de la capa de ejes (``des_rax_``:
    ``design.road_layer.read_road_layer`` o, de los datos vigentes, ``road_layer_rows``) y ``surface``, la superficie de las roturas. Cada
    pista da sus **dos bordes**, el eje (sin sus estaciones repetidas) desplazado en planta ± ``width_m``/2 perpendicular a su dirección
    (``pit_layer.band_edges``, como la banda de una rampa) con **la Z de la rasante en cada estación**; donde el desplazamiento se cruza a
    sí mismo, recortado y contado (``road_edge_crossed``). Cada vértice es un pie (``ramp_toe``: la superficie, una celda más allá del
    borde, queda por encima de la rasante más de 1 mm) o una cabeza (``ramp_crest``: por debajo); las rachas seguidas de un tipo son las
    roturas, de cota variable, sin banco y con su pendiente (%), en el orden de ``rows`` (el borde izquierdo y después el derecho, en el
    sentido del eje). Lo que no se dibuja se cuenta: una pista sin anchura (``road_without_width``) o sin dos estaciones distintas
    (``road_degenerate``), un tramo de borde que no se separa de la superficie o queda fuera de ella (``road_side_unknown``) o una racha de
    un vértice (``road_edge_point``). ``TypeError`` si una fila no es una ``RoadLayerRow`` o ``surface`` no es un ``Raster``. Las
    entradas no se modifican."""
    rows = tuple(rows)
    for row in rows:
        if not isinstance(row, RoadLayerRow):
            raise TypeError(f"las roturas de una pista salen de filas de su capa de ejes (RoadLayerRow), no {row!r}")
    if not isinstance(surface, Raster):
        raise TypeError("los bordes de las pistas se clasifican con la superficie de las roturas, un Raster")
    probe = max(surface.grid.dx, surface.grid.dy)
    found: list[Breakline] = []
    discarded: Counter[str] = Counter()
    for row in rows:
        if row.width_m is None or row.width_m <= 0.0:
            discarded["road_without_width"] += 1
            continue
        axis = _distinct(np.asarray(row.points, dtype=np.float64))
        if len(axis) < 2:
            discarded["road_degenerate"] += 1
            continue
        half = float(row.width_m) / 2.0
        widths = np.full(len(axis), half)
        edge_left, edge_right = pit_layer.band_edges(axis, widths, widths)
        normal = (edge_left[:, :2] - axis[:, :2]) / half
        chain = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(axis[:, :2], axis=0).T))])
        for edge, side in ((edge_left, 1.0), (edge_right, -1.0)):
            kinds = _road_kinds(surface, axis[:, :2] + side * (half + probe) * normal, axis[:, 2])
            pieces, crossed = _untangle(edge, kinds, axis[:, :2], chain, half)
            if crossed:
                discarded["road_edge_crossed"] += crossed
            for xyz, piece_kinds in pieces:
                kept = np.concatenate([[True], np.hypot(*np.diff(xyz[:, :2], axis=0).T) > _SAME_M])
                xyz, piece_kinds = xyz[kept], piece_kinds[kept]
                unknown = _zero_runs(piece_kinds)
                if unknown:
                    discarded["road_side_unknown"] += unknown
                for kind, taken in _runs(piece_kinds, False):
                    if len(taken) < 2:
                        discarded["road_edge_point"] += 1
                        continue
                    line = xyz[taken]
                    found.append(Breakline(line, "ramp_toe" if kind == 2 else "ramp_crest", None, None, None,
                                           gradient_pct=_gradient_pct(line)))
    return Breaklines(tuple(found), MappingProxyType(dict(sorted(discarded.items()))))


# --- Los bordes (A8) --------------------------------------------------------------------------------------------------------


def _gaps(keep: np.ndarray, closed: bool) -> int:
    """Cuántas rachas de vértices que no se dibujan (0) tiene un borde trazado (en uno cerrado, contadas en círculo)."""
    if not closed or bool(np.all(keep == 0)):
        return _zero_runs(keep)
    return int(np.count_nonzero((keep == 0) & (np.roll(keep, 1) != 0)))


def _zone_edges(values: np.ndarray, state: np.ndarray, valid: np.ndarray, grid: Grid, sign: int, kind: str, design: Raster,
                discarded: Counter[str]) -> list[Breakline]:
    """El límite de la zona ``state == sign`` con el terreno que no se mueve (``state == 0``): *marching squares* a nivel 0,5 de su
    indicadora (sin dato donde no lo hay), recortada a su caja más una celda; cada vértice, a medio camino entre una celda de la zona y una de
    fuera, con la Z del diseño en ese punto (la media de las dos: la interpolación lineal de la rejilla); los tramos cuya celda de fuera es de
    la otra zona no se dibujan (``edge_cut_fill``)."""
    rows, cols = np.nonzero(state == sign)
    if len(rows) == 0:
        return []
    nrows, ncols = grid.shape
    r0, c0 = max(int(rows.min()) - 1, 0), max(int(cols.min()) - 1, 0)
    r1, c1 = min(int(rows.max()) + 2, nrows), min(int(cols.max()) + 2, ncols)
    zone = state[r0:r1, c0:c1]
    indicator = np.where(valid[r0:r1, c0:c1], (zone == sign).astype(np.float64), np.nan)
    window = Grid(grid.west + c0 * grid.dx, grid.north - r0 * grid.dy, grid.dx, grid.dy, c1 - c0, r1 - r0)
    traced = contours_from_raster(Raster(window, indicator, design.crs, design.vertical), interval_m=1.0, base_m=_CROSSING,
                                  index_offset_m=0.0, simplify_m=0.0, min_length_m=0.0)
    heights = values[r0:r1, c0:c1]
    found: list[Breakline] = []
    for line in traced:
        row_a, col_a, row_b, col_b = _vertex_cells(line.xyz, window)
        a_in = indicator[row_a, col_a] == 1.0
        out_row, out_col = np.where(a_in, row_b, row_a), np.where(a_in, col_b, col_a)
        keep = (zone[out_row, out_col] == 0).astype(np.int8)
        z = 0.5 * (heights[row_a, col_a] + heights[row_b, col_b])
        discarded["edge_cut_fill"] += _gaps(keep, line.closed)
        for _kind, taken in _runs(keep, line.closed):
            if len(taken) < 2:
                discarded["edge_point"] += 1
                continue
            found.append(Breakline(np.column_stack([line.xyz[taken, :2], z[taken]]), kind))
    return found


def _platform_edges(design: Raster, ring: np.ndarray, discarded: Counter[str]) -> list[Breakline]:
    """El contorno ``ring`` (un anillo cerrado ``(k, 2)``) con la Z del diseño en cada vértice (la bilineal o, en el borde de los datos, la de
    su celda); los tramos fuera de la superficie no se dibujan (``platform_outside``)."""
    points = ring[:-1]
    z = sample_raster(design, points)
    missing = np.isnan(z)
    if missing.any():
        z[missing] = sample_raster(design, points[missing], method="nearest")
    keep = np.isfinite(z).astype(np.int8)
    discarded["platform_outside"] += _gaps(keep, True)
    found = []
    for _kind, taken in _runs(keep, True):
        if len(taken) < 2:
            discarded["platform_outside"] += 1
            continue
        found.append(Breakline(np.column_stack([points[taken], z[taken]]), "platform"))
    return found


def _ring(value: object) -> np.ndarray:
    ring = np.array(value, dtype=np.float64, copy=True)
    if ring.ndim != 2 or ring.shape[1] != 2 or ring.shape[0] < 4 or not np.isfinite(ring).all() or not np.array_equal(ring[0], ring[-1]):
        raise ValueError("el contorno de una plataforma es un anillo cerrado de al menos cuatro vértices (x, y) finitos")
    return ring


def edges(design: Raster, terrain: Raster | None = None, platforms: Iterable[Any] = ()) -> Breaklines:
    """Los bordes de la superficie de diseño ``design`` (RF-028-18; A8): con el terreno del que parte (``terrain``, de su misma rejilla),
    **donde se separa de él** —*marching squares* sobre diseño − terreno con una tolerancia de 1 mm (:data:`LEVEL_TOLERANCE_M`): el límite
    de lo que baja más de 1 mm es ``edge_cut`` y el de lo que sube, ``edge_fill``; cada vértice, a medio camino entre una celda que se mueve
    y una que no (a ≤ media celda del borde verdadero), con la Z del diseño; el paso directo de excavación a relleno no es un borde con el
    terreno (``edge_cut_fill``)— y, de cada anillo de ``platforms`` (los contornos de las huellas de las plataformas, ``(k, 2)`` cerrados),
    un ``platform`` con la Z del diseño en sus vértices (un tramo fuera de la superficie, ``platform_outside``). Todas de cota variable, sin
    banco y con su longitud en planta; primero los cortes, después los rellenos y después las plataformas, en su orden. ``TypeError`` si
    ``design`` o ``terrain`` no es un ``Raster``; ``ValueError`` si no son de la misma rejilla o un contorno no es un anillo. Las entradas no
    se modifican."""
    if not isinstance(design, Raster) or (terrain is not None and not isinstance(terrain, Raster)):
        raise TypeError("los bordes salen de la superficie de diseño y de su terreno, dos Raster")
    rings = [_ring(ring) for ring in platforms]
    found: list[Breakline] = []
    discarded: Counter[str] = Counter()
    if terrain is not None:
        if not design.grid.same_geometry(terrain.grid):
            raise ValueError("la superficie de diseño y su terreno de partida no son de la misma rejilla")
        values = np.asarray(design.values, dtype=np.float64)
        with np.errstate(invalid="ignore"):
            difference = values - np.asarray(terrain.values, dtype=np.float64)
            valid = np.isfinite(difference)
            state = np.where(difference < -LEVEL_TOLERANCE_M, -1, np.where(difference > LEVEL_TOLERANCE_M, 1, 0)).astype(np.int8)
        state[~valid] = 0
        for sign, kind in ((-1, "edge_cut"), (1, "edge_fill")):
            found.extend(_zone_edges(values, state, valid, design.grid, sign, kind, design, discarded))
    for ring in rings:
        found.extend(_platform_edges(design, ring, discarded))
    return Breaklines(tuple(found), MappingProxyType({reason: count for reason, count in sorted(discarded.items()) if count}))


# --- Los filtros (D-5) ------------------------------------------------------------------------------------------------------

FILTER_KEYS: Mapping[str, str] = MappingProxyType({
    "berm_dist_m": BREAKLINES_BERM_DIST, "face_dist_m": BREAKLINES_FACE_DIST, "face_min_deg": BREAKLINES_FACE_MIN,
    "min_length_m": BREAKLINES_MIN_LENGTH, "min_vertices": BREAKLINES_MIN_VERTICES, "simplify_m": BREAKLINES_SIMPLIFY})
"""Cada umbral de :class:`BreaklineFilters` con la clave de su parámetro (``des.breaklines.*``; D-5)."""
FILTER_PARAMS: tuple[str, ...] = tuple(FILTER_KEYS.values())
"""Las claves de los parámetros que lee ``des.breaklines`` (RF-028-19): cambiar uno deja obsoletas las roturas."""
_GRID_LINES = ("berm_dist_m", "face_dist_m", "face_min_deg")
FILTERED: Mapping[str, tuple[str, ...]] = MappingProxyType({
    SOURCE_PIT: ("min_length_m", "simplify_m"),
    SOURCE_BERMS: (*_GRID_LINES, "min_length_m", "min_vertices", "simplify_m"),
    SOURCE_ROADS: ("min_length_m", "simplify_m"),
    SOURCE_EDGES: ("min_length_m", "min_vertices", "simplify_m"),
    SOURCE_PLATFORMS: ("min_length_m", "simplify_m"),
})
"""Qué umbrales de D-5 se aplican a las roturas de cada fuente (RF-028-19; plan §5.4 A6.3):

- las **cabezas y los pies de la rejilla de bermas** (A6; también los de una cantera de la 014 al vuelo), los seis: es donde salen trozos
  que no son la cabeza ni el pie de un banco (una berma que acaba contra la ladera, una celda suelta);
- los **bordes de excavación y de relleno** (A8), trazados en la rejilla como las bermas: vértices, longitud y simplificación; las distancias
  a una berma o a una cara no dicen nada de un borde con el terreno;
- las **polilíneas exactas** —la corta (A5: las de la 018 y la 032, «sin muestrear nada»), las pistas (A7) y los contornos de las
  plataformas—: longitud y simplificación. Sus vértices son estaciones del diseño, no celdas (una rampa recta puede tener dos), y no se
  miden contra la rejilla: la corta se suma aunque la superficie sea otra (T16), y sus celdas no dirían nada de ella."""


def _check_filter(field_name: str, value: object) -> Any:
    return BREAKLINE_PARAMS[FILTER_KEYS[field_name]].check(value)


@dataclass(frozen=True, slots=True)
class BreaklineFilters:
    """Los umbrales de D-5 con que se filtran las roturas (RF-028-19; parámetros ``des.breaklines.*``, HIPÓTESIS): la distancia máxima de
    un vértice de una cabeza o un pie a una celda de berma de su cota (``berm_dist_m``, m) y a una celda de cara (``face_dist_m``, m), la
    pendiente por encima de la cual una celda es de cara (``face_min_deg``, °), la longitud mínima en planta (``min_length_m``, m), los
    vértices mínimos (``min_vertices``) y la tolerancia de simplificación (``simplify_m``, m). Por defecto, los de D-5; uno fuera de su rango,
    ``ParamError`` con su clave."""

    berm_dist_m: float = float(BREAKLINE_PARAMS[BREAKLINES_BERM_DIST].default)  # type: ignore[arg-type]
    face_dist_m: float = float(BREAKLINE_PARAMS[BREAKLINES_FACE_DIST].default)  # type: ignore[arg-type]
    face_min_deg: float = float(BREAKLINE_PARAMS[BREAKLINES_FACE_MIN].default)  # type: ignore[arg-type]
    min_length_m: float = float(BREAKLINE_PARAMS[BREAKLINES_MIN_LENGTH].default)  # type: ignore[arg-type]
    min_vertices: int = int(BREAKLINE_PARAMS[BREAKLINES_MIN_VERTICES].default)  # type: ignore[arg-type]
    simplify_m: float = float(BREAKLINE_PARAMS[BREAKLINES_SIMPLIFY].default)  # type: ignore[arg-type]

    def __post_init__(self) -> None:
        for name in FILTER_KEYS:
            object.__setattr__(self, name, _check_filter(name, getattr(self, name)))

    @classmethod
    def from_params(cls, values: Mapping[str, Any]) -> BreaklineFilters:
        """Los filtros de los parámetros ``values`` (clave → valor, los que leyó la operación); los que faltan, los de D-5."""
        return cls(**{name: values[key] for name, key in FILTER_KEYS.items() if key in values and values[key] is not None})

    def params(self) -> dict[str, float | int]:
        """Los umbrales por la clave de su parámetro (para la petición del trabajo; :meth:`from_params` lo deshace)."""
        return {key: getattr(self, name) for name, key in FILTER_KEYS.items()}


def filters_of(handle: OperationHandle) -> BreaklineFilters:
    """Los filtros con que calcula las roturas la operación ``handle``: los parámetros que leyó al empezar (los que no leyó —una operación
    anterior a la T20 que se recalcula—, los de D-5)."""
    return BreaklineFilters.from_params({param.key: param.value for param in handle.params})


def _cells_near(xy: np.ndarray, grid: Grid, distance: float, hit: Callable[[np.ndarray, np.ndarray], np.ndarray]) -> np.ndarray:
    """Si cada punto ``xy`` está a no más de ``distance`` (m, en planta) de una celda de ``grid`` (de su cuadrado, no de su centro: un
    vértice en el borde entre dos celdas está a 0 de las dos) para la que ``hit(filas, columnas)`` es verdad."""
    nrows, ncols = grid.shape
    col = np.floor((xy[:, 0] - grid.west) / grid.dx).astype(np.int64)
    row = np.floor((grid.north - xy[:, 1]) / grid.dy).astype(np.int64)
    reach_c, reach_r = int(math.ceil(distance / grid.dx)) + 1, int(math.ceil(distance / grid.dy)) + 1
    found = np.zeros(len(xy), dtype=bool)
    for d_row in range(-reach_r, reach_r + 1):
        for d_col in range(-reach_c, reach_c + 1):
            r, c = row + d_row, col + d_col
            at = np.flatnonzero(~found & (r >= 0) & (r < nrows) & (c >= 0) & (c < ncols))
            if len(at) == 0:
                continue
            cx = grid.west + (c[at] + 0.5) * grid.dx
            cy = grid.north - (r[at] + 0.5) * grid.dy
            gap = np.hypot(np.maximum(np.abs(xy[at, 0] - cx) - 0.5 * grid.dx, 0.0), np.maximum(np.abs(xy[at, 1] - cy) - 0.5 * grid.dy, 0.0))
            close = gap <= distance + _SAME_M
            found[at[close]] = hit(r[at[close]], c[at[close]])
    return found


def _slope_deg(surface: Raster) -> np.ndarray:
    """La pendiente (°) de cada celda de ``surface`` por diferencias centradas (en el borde, de un lado); ``NaN`` sin dato."""
    values = np.asarray(surface.values, dtype=np.float64)
    nrows, ncols = values.shape
    with np.errstate(invalid="ignore"):
        d_row = np.gradient(values, surface.grid.dy, axis=0) if nrows > 1 else np.zeros_like(values)
        d_col = np.gradient(values, surface.grid.dx, axis=1) if ncols > 1 else np.zeros_like(values)
        return np.degrees(np.arctan(np.hypot(d_row, d_col)))


def _segment_gap(points: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """La distancia (3D) de cada punto al segmento ``a``–``b``."""
    d = b - a
    length2 = float(d @ d)
    w = points - a
    if length2 == 0.0:
        return np.linalg.norm(w, axis=1)
    t = np.clip((w @ d) / length2, 0.0, 1.0)
    return np.linalg.norm(w - t[:, None] * d, axis=1)


def _simplify(xyz: np.ndarray, tolerance: float) -> np.ndarray:
    """Douglas–Peucker en 3D de una línea (en una de cota fija, en planta) con ``tolerance`` (m): ningún vértice quitado queda a más de ella
    de la línea simplificada; los extremos se quedan. Un anillo (su primer vértice repetido al final) se parte en el vértice más lejano del
    primero y sigue cerrado, con al menos tres vértices distintos."""
    count = len(xyz)
    if not tolerance > 0.0 or count <= 2:
        return xyz
    closed = count >= 4 and bool(np.array_equal(xyz[0], xyz[-1]))
    keep = np.zeros(count, dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, count - 1)]
    far = 0
    if closed:
        far = int(np.argmax(np.linalg.norm(xyz[:-1] - xyz[0], axis=1)))
        keep[far] = True
        stack = [(0, far), (far, count - 1)]
    while stack:
        first, last = stack.pop()
        if last - first < 2:
            continue
        gaps = _segment_gap(xyz[first + 1:last], xyz[first], xyz[last])
        at = int(np.argmax(gaps))
        if gaps[at] > tolerance:
            middle = first + 1 + at
            keep[middle] = True
            stack.extend(((first, middle), (middle, last)))
    if closed and int(keep.sum()) < 4 and count > 4:
        gaps = _segment_gap(xyz[:-1], xyz[0], xyz[far])
        gaps[[0, far]] = -1.0
        keep[int(np.argmax(gaps))] = True
    return xyz[keep]


def filter_breaklines(found: Breaklines, source: str, filters: BreaklineFilters, *, berms: Raster | None = None,
                      surface: Raster | None = None) -> Breaklines:
    """Las roturas ``found`` de la fuente ``source`` (una de :data:`SOURCES`) con los umbrales de D-5 que le tocan (:data:`FILTERED`;
    RF-028-19), en su orden, con lo que ya traían descartado más lo que descartan los filtros, por motivo:

    1. en las cabezas y los pies de la rejilla de bermas, cada vértice ha de estar a no más de ``berm_dist_m`` de una celda de ``berms`` a su
       cota (±1 mm; una de cota variable, de cualquier berma) y a no más de ``face_dist_m`` de una celda de ``surface`` de pendiente mayor
       que ``face_min_deg`` (distancias en planta al cuadrado de la celda); cada tramo seguido que no, se quita y se cuenta (``far_from_berm``
       si algún vértice suyo está lejos de la berma; si no, ``far_from_face``) y la rotura se parte en trozos (un anillo que queda entero
       sigue cerrado);
    2. un trozo con menos de ``min_vertices`` vértices (en las que lo llevan; nunca menos de dos) se cuenta (``too_few_vertices``) y uno de
       menos de ``min_length_m`` en planta, también (``too_short``);
    3. lo que queda se simplifica con ``simplify_m`` (:func:`_simplify`), con el tipo, la cota, la altura, el banco y la pendiente de la
       rotura y la longitud de la línea simplificada.

    ``ValueError`` si la fuente no existe o faltan la rejilla de bermas o la superficie que piden las distancias. Las entradas no se
    modifican."""
    if source not in FILTERED:
        raise ValueError(f"las fuentes de las roturas son {SOURCES}, no {source!r}")
    if not isinstance(filters, BreaklineFilters):
        raise TypeError(f"los filtros de las roturas son unos BreaklineFilters, no {filters!r}")
    applied = FILTERED[source]
    measured = "berm_dist_m" in applied and any(line.kind in ("crest", "toe") for line in found.lines)
    face: np.ndarray | None = None
    berm_values: np.ndarray | None = None
    if measured:
        if berms is None or surface is None:
            raise ValueError("las distancias de las roturas a una berma y a una cara necesitan la rejilla de bermas y la superficie")
        if not berms.grid.same_geometry(surface.grid):
            raise ValueError("la rejilla de cotas de berma y la superficie no son de la misma rejilla")
        with np.errstate(invalid="ignore"):
            face = _slope_deg(surface) > filters.face_min_deg
        berm_values = np.asarray(berms.values, dtype=np.float64)
    least = max(2, filters.min_vertices) if "min_vertices" in applied else 2
    kept: list[Breakline] = []
    discarded: Counter[str] = Counter(dict(found.discarded))
    for line in found.lines:
        xyz = line.xyz
        closed = len(xyz) >= 4 and bool(np.array_equal(xyz[0], xyz[-1]))
        points = xyz[:-1] if closed else xyz
        state = np.zeros(len(points), dtype=np.int8)  # 0 se queda, 1 lejos de la berma, 2 lejos de una cara
        if measured and line.kind in ("crest", "toe"):
            level = line.level_m
            assert berm_values is not None and face is not None

            def at_level(rows: np.ndarray, cols: np.ndarray, level: float | None = level) -> np.ndarray:
                values = berm_values[rows, cols]
                with np.errstate(invalid="ignore"):
                    return np.isfinite(values) if level is None else np.abs(values - level) <= LEVEL_TOLERANCE_M

            near_berm = _cells_near(points[:, :2], berms.grid, filters.berm_dist_m, at_level)  # type: ignore[union-attr]
            near_face = _cells_near(points[:, :2], surface.grid, filters.face_dist_m, lambda rows, cols: face[rows, cols])  # type: ignore[union-attr,index]
            state[~near_berm] = 1
            state[near_berm & ~near_face] = 2
        if state.any():
            for _kind, taken in _runs((state != 0).astype(np.int8), closed):
                discarded["far_from_berm" if bool(np.any(state[taken] == 1)) else "far_from_face"] += 1
            pieces = [points[taken] for _kind, taken in _runs((state == 0).astype(np.int8), closed)]
        else:
            pieces = [xyz]
        for piece in pieces:
            if len(piece) < least:
                discarded["too_few_vertices"] += 1
                continue
            if "min_length_m" in applied and _plan_length(piece) < filters.min_length_m:
                discarded["too_short"] += 1
                continue
            if piece is xyz and not ("simplify_m" in applied and filters.simplify_m > 0.0):
                kept.append(line)
                continue
            simple = _simplify(piece, filters.simplify_m) if "simplify_m" in applied else piece
            kept.append(Breakline(simple, line.kind, line.level_m, line.bench_height_m, line.bench, None, line.gradient_pct))
    return Breaklines(tuple(kept), MappingProxyType({reason: count for reason, count in sorted(discarded.items()) if count}))


# --- La operación -----------------------------------------------------------------------------------------------------------


def breakline_settings(name: str, surface: str, *, sources: Sequence[str] = SOURCES, pits: Iterable[str] = (),
                       roads: Iterable[str] = ()) -> dict[str, Any]:
    """Los ajustes de ``des.breaklines``: el nombre de las roturas (el de su dato, ``des_dbk_<nombre>``: por defecto, el de la superficie),
    el del dato de la superficie, las fuentes (de :data:`SOURCES`, en su orden), las cortas y las pistas por código (ordenadas; T18).
    ``ValueError`` si una fuente no existe o no hay ninguna, o una corta o una pista no es un código de su clase o está dos veces."""
    wanted = list(sources)
    if not wanted or any(item not in SOURCES for item in wanted) or len(set(wanted)) != len(wanted):
        raise ValueError(f"las fuentes de las roturas son algunas de {SOURCES}, sin repetir, no {wanted!r}")
    codes = list(pits)
    for code in codes:
        if entities.kind_of_code(code) is not entities.EntityKind.PIT:
            raise ValueError(f"{code!r} no es el código de una corta")
    if len(set(codes)) != len(codes):
        raise ValueError(f"una corta está dos veces en las roturas: {codes!r}")
    paths = list(roads)
    for code in paths:
        if entities.kind_of_code(code) is not entities.EntityKind.ROAD:
            raise ValueError(f"{code!r} no es el código de una pista")
    if len(set(paths)) != len(paths):
        raise ValueError(f"una pista está dos veces en las roturas: {paths!r}")
    return {"name": name, "surface": surface, "sources": [item for item in SOURCES if item in wanted],
            "pits": sorted(codes, key=entities.code_order), "roads": sorted(paths, key=entities.code_order)}


def breakline_inputs(surface: str, pits: Iterable[tuple[str, str]] = (), *, berms: str | None = None, benching: Iterable[Use] = (),
                     roads: Iterable[str] = (), frozen: str | None = None, terrain: str | None = None,
                     entity_layer: str | None = None) -> tuple[Use, ...]:
    """Lo que consume ``des.breaklines``: la superficie (el nombre o el uid de su dato) con el papel ``surface`` (con ``frozen``, la de esa
    revisión congelada), de cada corta, el nombre de sus polilíneas (``des_pbl_``) y de sus rampas (``des_prl_``) con sus papeles, si se
    da, la rejilla de cotas de berma ``berms`` (``des_brm_``) con el papel de su familia, de una superficie de una cantera de la 014, lo
    que define su escalonado (``benching``, :meth:`QuarryBenching.uses`; T36), de cada pista por el nombre con que se calculó, su eje
    por estaciones (``des_rdx_``, papel ``road_axis``: lo escribe su operación con la anchura de su calzada; T18) y, de los bordes (T19), el
    terreno del que parte la superficie (``terrain``, :func:`terrain_of`; papel :data:`START_SURFACE_ROLE`) y la capa de entidades de la
    versión con las huellas de las plataformas (``entity_layer``, ``des_enl``; papel ``entity_map``)."""
    found = [Use(surface, provenance.SURFACE_ROLE, frozen=frozen)]
    for polylines, ramps in pits:
        found.append(Use(polylines, provenance.PIT_POLYLINES_ROLE))
        found.append(Use(ramps, provenance.PIT_RAMPS_ROLE))
    if berms is not None:
        found.append(Use(berms, provenance.FAMILIES_BY_CODE[provenance.BERMS_GRID].role))
    found.extend(benching)
    found.extend(Use(provenance.dataset_name(provenance.ROAD_AXIS_TABLE, name), provenance.ROAD_AXIS_ROLE) for name in roads)
    if terrain is not None:
        found.append(Use(terrain, START_SURFACE_ROLE))
    if entity_layer is not None:
        found.append(Use(entity_layer, provenance.ENTITY_MAP_ROLE))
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


@dataclass(frozen=True, slots=True, eq=False)
class QuarryTerms:
    """Lo que hace falta leer del proyecto para calcular **sin él** la rejilla de cotas de berma de una superficie de una cantera de la 014
    (T36; lo lee :func:`quarry_terms` en el hilo de Blender y lo usa el trabajo de las roturas, T18): la rejilla (``grid``) y la cota de
    la superficie de partida (``start``), el sector de búsqueda de cada celda (``labels``: 0 el perfil base, *k* el sector *k*), la altura
    y el ancla anotadas del perfil de cada etiqueta (``heights``, ``anchors``), el modo de ancla del lado (``mode``, de ``AnchorMode``) con
    la rejilla de anclas leída (``anchor_grid``) o el mapa de los fondos y corredores (``floors``: la cota de fondo en sus celdas, ``NaN``
    fuera; ``None`` sin ninguno) y su capa (``floors_layer``), y el espesor mínimo anotado (``min_thickness_m``)."""

    grid: Grid
    start: np.ndarray
    labels: np.ndarray
    heights: tuple[float, ...]
    anchors: tuple[float, ...]
    mode: str
    anchor_grid: np.ndarray | None
    floors: np.ndarray | None
    floors_layer: str
    min_thickness_m: float


def quarry_terms(project: StoreProject, version: Version, benching: QuarryBenching) -> QuarryTerms:
    """Lo que :func:`terms_berm_grid` necesita del proyecto para la rejilla de bermas al vuelo de la superficie de una cantera de la 014
    (``benching``, :func:`quarry_benching_of`): la superficie de partida, los sectores de búsqueda de la versión por celda, el perfil anotado
    de cada uno y el ancla del lado (la rejilla de anclas leída o, «al fondo de cada muro», el mapa de los fondos y corredores, sin buscar
    el más próximo: eso es del cálculo). Solo lee."""
    request, side = benching.request, benching.stepping
    start = read_surface(project, request.start, version_uid=version.uid)
    grid = start.grid
    with project.read() as conn:
        sectors = tuple(sector for sector, _source in search_sectors(conn, project, version.uid))
    labels = sector_labels(sectors, grid).astype(np.intp)
    assigned = dict(side.sector_profiles)
    by_label = [side.base_profile, *(assigned.get(sector.code, side.base_profile) for sector in sectors)]
    values = benching.values
    mode = AnchorMode(side.anchor)
    anchor_grid = floors = None
    layer = ""
    if mode is AnchorMode.GRID and side.anchor_grid is not None:
        anchor_grid = read_surface(project, side.anchor_grid, version_uid=version.uid).values
    elif mode is AnchorMode.NEAREST_FLOOR:
        found = None if request.floors is None else quarry.floor_map(_features(project, request.floors.layer), request.floors,
                                                                      start.values, grid)
        corridors = None if request.corridors is None else quarry.corridor_cells(_features(project, request.corridors.layer),
                                                                                  request.corridors, grid, start=start.values)
        joined = quarry.join_floors(found, corridors)
        if joined is not None:
            floors, layer = joined.grid, joined.layer
    return QuarryTerms(grid, start.values, labels,
                       tuple(float(values[bench_key(code, BenchParam.HEIGHT)]) for code in by_label),  # type: ignore[arg-type]
                       tuple(float(values[bench_key(code, BenchParam.ANCHOR)]) for code in by_label),  # type: ignore[arg-type]
                       mode.value, anchor_grid, floors, layer, float(values[VERIFY_MIN_THICKNESS]))  # type: ignore[arg-type]


def terms_berm_grid(surface: Raster, terms: QuarryTerms) -> Raster:
    """La rejilla de cotas de berma de la superficie de una cantera de la 014 **calculada al vuelo** (T36) con lo leído en ``terms``
    (:func:`quarry_terms`), como la mide la cantera al escalonar cada lado (``design.pipeline``): la altura y el ancla del perfil de cada
    celda, o el ancla del lado (la rejilla de anclas o «al fondo de cada muro», la cota del fondo más próximo:
    ``design.quarry.floor_anchor_steps``), y el movimiento frente a la partida con el espesor mínimo (:func:`profile_berm_grid`). Sin
    proyecto: lo usa el trabajo de las roturas. ``ValueError`` si la partida no es de la rejilla de la superficie."""
    if not isinstance(surface, Raster):
        raise TypeError("la rejilla de bermas al vuelo sale de un Raster: la superficie escalonada")
    grid = surface.grid
    if not terms.grid.same_geometry(grid):
        raise ValueError("la superficie de partida de la cantera no es de la rejilla de la superficie escalonada")
    heights = _per_label(terms.heights, terms.labels)
    mode = AnchorMode(terms.mode)
    anchor: float | np.ndarray
    if mode is AnchorMode.GRID and terms.anchor_grid is not None:
        anchor = terms.anchor_grid
    elif mode is AnchorMode.NEAREST_FLOOR:
        if terms.floors is None:
            anchor = np.full(grid.shape, np.nan)
        else:
            floors = quarry.FloorMap(terms.floors_layer, "", terms.floors, np.zeros(grid.shape, dtype=np.int32), (), (), (), grid.cell_area)
            anchor = _result(quarry.floor_anchor_steps(floors, grid)).grid
    else:
        anchor = _per_label(terms.anchors, terms.labels)
    return profile_berm_grid(surface, terms.start, heights, anchor, terms.min_thickness_m)


def quarry_berm_grid(project: StoreProject, version: Version, benching: QuarryBenching, *, surface: Raster | None = None) -> Raster:
    """La rejilla de cotas de berma de la superficie de una cantera de la 014 **calculada al vuelo** (T36; RF-028-16) con lo que registró
    su operación (``benching``, :func:`quarry_benching_of`): lo leído por :func:`quarry_terms` y calculado por :func:`terms_berm_grid`.
    ``surface``, la superficie ya leída (si no, se lee). **No se guarda.** Solo lee."""
    found = surface if surface is not None else read_surface(project, benching.surface, version_uid=version.uid)
    terms = quarry_terms(project, version, benching)
    if not terms.grid.same_geometry(found.grid):
        raise ValueError(f"la superficie de partida «{benching.request.start}» no es de la rejilla de «{benching.surface}»")
    return terms_berm_grid(found, terms)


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


def pit_surfaces(project: StoreProject, version: Version) -> dict[str, str]:
    """La superficie de cada corta calculada y viva de la versión ``version`` (T24; D-16): código → el nombre del dato que su operación escribió
    con el papel ``entity_surface`` (``des_psf_``), por orden de código; una corta sin esa salida, o con más de una, no sale. Solo lee."""
    found: dict[str, str] = {}
    with entity_store._consistent(project) as conn:
        for head in pit_layer.pit_heads(project, conn, version):
            if not head.live:
                continue
            rows = conn.execute(entity_store._ENTITY_DATA, (head.operation_uid, "dataset", provenance.ENTITY_SURFACE_ROLE)).fetchall()
            if len(rows) == 1:
                found[head.code] = str(rows[0][1])
    return found


def own_benching_settings(project: StoreProject, version: Version, surface: str, *, name: str | None = None) -> dict[str, Any] | None:
    """Los ajustes (:func:`breakline_settings`) de las roturas del **escalonado registrado propio** de la superficie ``surface`` (su nombre o su
    uid) en la versión ``version`` (T24; D-16: el que heredan los MDT de los avances cuyo frente sale de ella): las cortas cuya superficie es
    ella (:func:`pit_surfaces`), su rejilla de cotas de berma (:func:`berm_grid_of`) o su escalonado de cantera de la 014
    (:func:`quarry_benching_of`) y, si tiene alguno de esos, las pistas calculadas y vivas de la versión (como :func:`breakline_request`).
    A diferencia de :func:`breakline_request`, **las cortas de la versión cuya superficie es otra no cuentan** (no son su escalonado) y la
    versión no tiene que ser editable (no se escribe nada). ``None`` si no tiene escalonado propio (RF-028-17: quien llama lo rechaza) o no
    está viva en la versión. Solo lee."""
    with project.read() as conn:
        record = dataset_registry.get(conn, surface, version_uid=version.uid)
    if record is None or not record.live:
        return None
    pits = [code for code, name_of in pit_surfaces(project, version).items() if name_of == record.name]
    stepped = berm_grid_of(project, version, record.name) is not None or quarry_benching_of(project, version, record.name) is not None
    if not pits and not stepped:
        return None
    road_codes, _names = _road_inputs(project, version, [])
    sources = [source for source, present in ((SOURCE_PIT, bool(pits)), (SOURCE_BERMS, stepped), (SOURCE_ROADS, bool(road_codes))) if present]
    return breakline_settings(record.name if name is None else name, record.name, sources=sources, pits=pits, roads=road_codes)


def filters_in(project: StoreProject, version: Version) -> BreaklineFilters:
    """Los umbrales de D-5 (:data:`FILTER_PARAMS`) como los leería una operación de la versión ``version`` que empezara ahora (versión →
    proyecto; los que ningún ámbito tiene, los de D-5): los de unas roturas que se calculan sin guardarlas (T24). No crea ninguna fila."""
    from ..core.params import PROJECT_SCOPE, VERSION_SCOPE, ParameterStore

    with project.read() as conn:
        found = ParameterStore(project).resolve_many(conn, list(FILTER_PARAMS), (VERSION_SCOPE, PROJECT_SCOPE), version=version.uid)  # type: ignore[arg-type]
    return BreaklineFilters.from_params({key: item.value for key, item in found.items()})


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


def _road_inputs(project: StoreProject, version: Version, roads: Sequence[str]) -> tuple[list[str], list[str]]:
    """Las pistas calculadas y vivas de la versión que piden las roturas (``roads``; ninguna: todas) y el nombre con que se calculó cada
    una (el de su eje ``des_rdx_``). ``ValueError`` si se pide una que no es una pista calculada y viva de la versión (T18)."""
    live = {source.code: source for source in road_layer.road_sources(project, version) if source.live}
    codes = list(roads) if roads else sorted(live, key=entities.code_order)
    missing = [code for code in codes if code not in live]
    if missing:
        raise ValueError(f"las roturas piden pistas que no están calculadas y vivas en {version.code}: {', '.join(missing)}")
    return codes, [live[code].calc_name for code in codes]


def _pit_rows(project: StoreProject, version: Version, codes: Sequence[str]) -> tuple[list[PitLayerRow], list[RampSides], int]:
    """Las filas de la capa (``pit_layer.pit_layer_rows`` de sus datos vigentes, las mismas que ``des_pit_<vNN>``) y el ancho de las rampas
    de las cortas ``codes`` de la versión, y cuántas ya no están calculadas y vivas. Solo lee."""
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
    return rows, sides, gone


def pit_breaklines(project: StoreProject, version: Version, codes: Sequence[str]) -> Breaklines:
    """Las roturas de las cortas ``codes`` de la versión ``version`` (la fuente :data:`SOURCE_PIT`): sus filas de la capa
    (``pit_layer.pit_layer_rows`` de sus datos vigentes, las mismas que ``des_pit_<vNN>``) y el ancho de sus rampas, por :func:`from_pit`;
    una que ya no está calculada y viva se cuenta (``pit_not_live``). Solo lee."""
    rows, sides, gone = _pit_rows(project, version, codes)
    found = from_pit(rows, sides)
    return found + Breaklines((), MappingProxyType({"pit_not_live": gone})) if gone else found


def road_rows(project: StoreProject, version: Version, codes: Sequence[str]) -> tuple[tuple[RoadLayerRow, ...], int]:
    """Las filas de la capa de ejes de las pistas ``codes`` de la versión (ninguna: todas las calculadas y vivas) desde sus datos vigentes
    (``road_layer.road_sources`` y ``road_layer_rows``: las mismas que ``des_rax_<vNN>`` al día, con la anchura de la calzada de su
    operación), y cuántas de las pedidas ya no están calculadas y vivas (T18). Solo lee."""
    live = {source.code: source for source in road_layer.road_sources(project, version) if source.live}
    wanted = list(codes) if codes else sorted(live, key=entities.code_order)
    chosen = [live[code] for code in wanted if code in live]
    return road_layer.road_layer_rows(chosen), len(wanted) - len(chosen)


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


_START_OF = (
    "SELECT DISTINCT io.item_uid FROM gb_operation_io AS w JOIN gb_operation AS o ON o.uid = w.operation_uid AND o.status = 'done' "
    "AND o.superseded_by IS NULL JOIN gb_operation_io AS io ON io.operation_uid = w.operation_uid AND io.direction = 'in' "
    "AND io.item_kind = 'dataset' AND io.role = ? WHERE w.item_uid = ? AND w.direction = 'out' AND w.item_kind = 'dataset' "
    "AND w.role IN (?, ?)")
"""La superficie de la que parte la operación **vigente** que escribió una superficie de diseño o de una entidad (su entrada con el papel
``surface``)."""
_START_LIMIT = 256
"""Las superficies que se siguen hacia atrás como mucho (contra un ciclo roto)."""


def terrain_of(project: StoreProject, version: Version, surface: str) -> str | None:
    """El nombre del **terreno del que parte** la superficie ``surface`` (su nombre o su uid) de la versión ``version`` (T19; RF-028-18):
    la superficie de partida de la operación vigente que la escribió como superficie de diseño (la 013, la 014…) o de una entidad (la 015 a
    la 018, la 031), su entrada con el papel ``surface``, y, si esa también es una superficie de diseño o de una entidad, la suya, hasta la
    primera que no lo es (el terreno: los bordes son donde el diseño se separa de él, no de la superficie intermedia de una cadena).
    ``None`` si ``surface`` no está viva o no es de diseño ni de una entidad (el terreno, una envolvente, una importada) o su partida no es
    una sola o no está viva. Solo lee."""
    with project.read() as conn:
        record = dataset_registry.get(conn, surface, version_uid=version.uid)
        if record is None or not record.live:
            return None
        found: str | None = None
        seen = {record.uid}
        for _ in range(_START_LIMIT):
            starts = conn.execute(_START_OF, (provenance.SURFACE_ROLE, record.uid, provenance.DESIGN_SURFACE_ROLE,
                                              provenance.ENTITY_SURFACE_ROLE)).fetchall()
            if len(starts) != 1:
                break
            start = dataset_registry.get(conn, str(starts[0][0]))
            if start is None or not start.live or start.uid in seen:
                break
            found, record = start.name, start
            seen.add(start.uid)
    return found


def platform_rings(project: StoreProject, version: Version) -> tuple[str | None, tuple[np.ndarray, ...], Mapping[str, int]]:
    """Los contornos de las plataformas de la versión ``version`` (T19; RF-028-18, RF-015-27): de su capa de entidades viva (``des_enl``),
    el nombre de su dato y cada anillo (exterior y huecos, ``(k, 2)`` cerrados) de la huella de cada plataforma que no está descartada, por
    ``fid``; lo que no se dibuja, contado: las descartadas (``platform_discarded``) y, sin capa viva, ``platforms_not_live``. Solo lee."""
    with project.read() as conn:
        record = dataset_registry.get(conn, provenance.dataset_name(provenance.ENTITY_MAP_TABLE), version_uid=version.uid)
        if record is None or not record.live:
            return None, (), MappingProxyType({"platforms_not_live": 1})
        rows = entity_layer.read_entity_layer(conn, record.locator)
    rings: list[np.ndarray] = []
    discarded = 0
    for row in rows:
        if row.kind is not entities.EntityKind.PLATFORM:
            continue
        if row.state is entities.EntityState.DISCARDED:
            discarded += 1
            continue
        rings.extend(ring for part in row.parts for ring in part)
    return record.name, tuple(rings), MappingProxyType({"platform_discarded": discarded} if discarded else {})


@dataclass(frozen=True, slots=True, eq=False)
class BreaklineSources:
    """Lo que leen del proyecto las fuentes de unas roturas para calcularlas **sin él** (T18; :func:`read_breakline_sources`, en el hilo de
    Blender; :func:`breaklines_from`, en el trabajo): las fuentes (``sources``, de :data:`SOURCES`), de las cortas sus filas de la capa y el
    ancho de sus rampas (``pit_rows``, ``ramp_sides``), de las pistas sus filas de la capa de ejes (``roads``), de las bermas el nombre de la
    rejilla de cotas de berma (``berms``, ``des_brm_``) o lo leído para calcularla al vuelo (``quarry``, :class:`QuarryTerms`), y lo que ya
    se sabe que no se dibujará (``discarded``: las cortas y las pistas pedidas que no están vivas, la rejilla de bermas que ya no está) y, de
    los bordes (T19), el nombre del terreno del que parte la superficie (``terrain``, :func:`terrain_of`) y los contornos de las plataformas
    (``platforms``, :func:`platform_rings`) y, de la operación, los umbrales de D-5 con que se filtran (``filters``, T20; ``None``: las
    roturas de las fuentes sin filtrar)."""

    sources: tuple[str, ...]
    pit_rows: tuple[PitLayerRow, ...] = ()
    ramp_sides: tuple[RampSides, ...] = ()
    roads: tuple[RoadLayerRow, ...] = ()
    berms: str | None = None
    quarry: QuarryTerms | None = None
    discarded: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))
    terrain: str | None = None
    platforms: tuple[np.ndarray, ...] = ()
    filters: BreaklineFilters | None = None

    @property
    def needs_surface(self) -> bool:
        """Si el cálculo lee la superficie: las bermas (su rejilla o la de una cantera), las pistas (de qué lado sube) y los bordes (la Z)."""
        return self.berms is not None or self.quarry is not None or bool(self.roads) or self.terrain is not None or bool(self.platforms)


def read_breakline_sources(project: StoreProject, version: Version, settings: Mapping[str, Any], *,
                           filters: BreaklineFilters | None = None) -> BreaklineSources:
    """Lo que leen las fuentes de los ajustes ``settings`` (:func:`breakline_settings`) en la versión ``version``, sin calcular nada ni leer
    las rejillas que se copian al trabajo (la superficie y la de bermas), con los umbrales ``filters`` (los de la operación,
    :func:`filters_of`; sin ellos, los de D-5): :class:`BreaklineSources`. Solo lee."""
    sources = tuple(str(source) for source in settings["sources"])
    discarded: Counter[str] = Counter()
    pit_rows: list[PitLayerRow] = []
    sides: list[RampSides] = []
    roads: tuple[RoadLayerRow, ...] = ()
    berms: str | None = None
    terms: QuarryTerms | None = None
    if SOURCE_PIT in sources:
        pit_rows, sides, gone = _pit_rows(project, version, [str(code) for code in settings.get("pits", ())])
        discarded["pit_not_live"] += gone
    if SOURCE_BERMS in sources:
        surface = str(settings["surface"])
        berms = berm_grid_of(project, version, surface)
        if berms is None:
            benching = quarry_benching_of(project, version, surface)
            if benching is None:
                discarded["berms_not_live"] += 1
            else:
                terms = quarry_terms(project, version, benching)
    if SOURCE_ROADS in sources:
        roads, gone = road_rows(project, version, [str(code) for code in settings.get("roads", ())])
        discarded["road_not_live"] += gone
    terrain: str | None = None
    if SOURCE_EDGES in sources:
        terrain = terrain_of(project, version, str(settings["surface"]))
        if terrain is None:
            discarded["edges_without_terrain"] += 1
    rings: tuple[np.ndarray, ...] = ()
    if SOURCE_PLATFORMS in sources:
        _layer, rings, counted_rings = platform_rings(project, version)
        discarded.update(counted_rings)
    counted = {reason: count for reason, count in sorted(discarded.items()) if count}
    return BreaklineSources(sources, tuple(pit_rows), tuple(sides), roads, berms, terms, MappingProxyType(counted), terrain, rings,
                            BreaklineFilters() if filters is None else filters)


def breaklines_from(sources: BreaklineSources, surface: Raster | None = None, berms: Raster | None = None,
                    terrain: Raster | None = None, *, progress: Callable[[float, str], None] | None = None) -> Breaklines:
    """**El cálculo** de las roturas (sin proyecto; lo comparten :func:`compute_breaklines` y el trabajo de la T18): las de cada fuente de
    ``sources`` en el orden de :data:`SOURCES` —la corta (:func:`from_pit`), las bermas (:func:`from_berm_grid` con la rejilla ``berms``
    o la calculada al vuelo, :func:`terms_berm_grid`), las pistas (:func:`from_roads`), los bordes con el terreno ``terrain`` y los
    contornos de las plataformas (:func:`edges`; T19)— con la superficie ``surface`` y sus descartes sumados; con los umbrales de
    ``sources.filters``, las de cada fuente filtradas (:func:`filter_breaklines`, T20; RF-028-19). ``progress(fracción,
    texto)`` se llama antes de cada fuente y al terminar (el trabajo para ahí si se cancela). ``ValueError`` si falta la superficie, la
    rejilla de bermas o el terreno que el cálculo necesita."""
    found = Breaklines((), sources.discarded)
    filters = sources.filters

    def filtered(part: Breaklines, source: str, grid: Raster | None = None) -> Breaklines:
        return part if filters is None else filter_breaklines(part, source, filters, berms=grid, surface=surface)

    steps = [source for source in SOURCES if source in sources.sources]
    for index, source in enumerate(steps):
        if progress is not None:
            progress(index / len(steps), _SOURCE_TEXTS[source])
        if source == SOURCE_PIT:
            found = found + filtered(from_pit(sources.pit_rows, sources.ramp_sides), SOURCE_PIT)
        elif source == SOURCE_BERMS and (sources.berms is not None or sources.quarry is not None):
            if surface is None:
                raise ValueError("las roturas de las bermas necesitan la superficie")
            if sources.berms is not None:
                if berms is None:
                    raise ValueError(f"las roturas de las bermas necesitan la rejilla de cotas de berma «{sources.berms}»")
                grid = berms
            else:
                grid = terms_berm_grid(surface, sources.quarry)  # type: ignore[arg-type]
            found = found + filtered(from_berm_grid(grid, surface), SOURCE_BERMS, grid)
        elif source == SOURCE_ROADS and sources.roads:
            if surface is None:
                raise ValueError("las roturas de las pistas necesitan la superficie")
            found = found + filtered(from_roads(sources.roads, surface), SOURCE_ROADS)
        elif source == SOURCE_EDGES and sources.terrain is not None:
            if surface is None or terrain is None:
                raise ValueError(f"los bordes necesitan la superficie y su terreno de partida «{sources.terrain}»")
            found = found + filtered(edges(surface, terrain), SOURCE_EDGES)
        elif source == SOURCE_PLATFORMS and sources.platforms:
            if surface is None:
                raise ValueError("los contornos de las plataformas necesitan la superficie")
            found = found + filtered(edges(surface, None, sources.platforms), SOURCE_PLATFORMS)
    if progress is not None:
        progress(1.0, _SOURCE_TEXTS[""])
    return found


_SOURCE_TEXTS: Mapping[str, str] = MappingProxyType({
    SOURCE_PIT: "Líneas de rotura de las cortas…", SOURCE_BERMS: "Líneas de rotura de las bermas…",
    SOURCE_ROADS: "Líneas de rotura de las pistas…", SOURCE_EDGES: "Bordes de excavación y de relleno…",
    SOURCE_PLATFORMS: "Contornos de las plataformas…", "": "Líneas de rotura calculadas"})
"""El texto del avance de cada fuente (y el del final)."""


def compute_breaklines(project: StoreProject, version: Version, settings: Mapping[str, Any], *,
                       filters: BreaklineFilters | None = None) -> Breaklines:
    """Las roturas de los ajustes ``settings`` (:func:`breakline_settings`) en la versión ``version``: lo que leen sus fuentes
    (:func:`read_breakline_sources`), la superficie viva y la rejilla de bermas, si hacen falta, calculadas por :func:`breaklines_from` y
    filtradas con ``filters`` (sin ellos, los de D-5). Solo lee."""
    sources = read_breakline_sources(project, version, settings, filters=filters)
    berms = None if sources.berms is None else read_surface(project, sources.berms, version_uid=version.uid)
    surface = read_surface(project, str(settings["surface"]), version_uid=version.uid) if sources.needs_surface else None
    terrain = None if sources.terrain is None else read_surface(project, sources.terrain, version_uid=version.uid)
    return breaklines_from(sources, surface, berms, terrain)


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
    (:func:`compute_breaklines`, con los umbrales de los parámetros que leyó, :func:`filters_of`), escribe ``des_dbk_<nombre>_<vNN>`` y
    la completa en **una** transacción. Lo usan guardar y recalcular."""
    if handle.op_type != provenance.BREAKLINES:
        raise ValueError(f"write_breaklines es de {provenance.BREAKLINES}, no de «{handle.op_type}»")
    with project.read() as conn:
        version = versions_read.version(conn, handle.version_uid)
    if version is None:
        raise ValueError(f"la operación {handle.uid} no es de una versión")
    found = compute_breaklines(project, version, handle.settings, filters=filters_of(handle))
    write = breaklines_writer(project, handle, found)
    with project.write_transaction() as conn:
        return handle.complete(conn, outputs=write(conn), message=breaklines_message(str(handle.settings["name"]), found))


def breakline_request(project: StoreProject, surface: str, *, version: str, name: str | None = None, pits: Iterable[str] = (),
                      roads: Iterable[str] = (), frozen: str | None = None,
                      edges: bool = False) -> tuple[Version, dict[str, Any], tuple[Use, ...]]:
    """Lo que anota ``des.breaklines`` de las roturas de la superficie ``surface`` (el nombre de su dato; congelada si se da ``frozen``) en
    la versión ``version`` (uid o código; editable), con el nombre ``name`` (por defecto, el de la superficie): la versión, sus ajustes y
    sus entradas. Las fuentes son las que hay: las cortas ``pits`` y las pistas ``roads`` (por código; ninguna: todas las calculadas y vivas
    de la versión, T18) y la rejilla de cotas de berma de la superficie (:func:`berm_grid_of`), si la tiene, o su escalonado registrado de
    cantera de la 014 (:func:`quarry_benching_of`, T36) y, con ``edges`` (T19; RF-028-18), los bordes con el terreno del que parte la
    superficie (:func:`terrain_of`, si lo tiene) y los contornos de las plataformas de la capa de entidades de la versión
    (:func:`platform_rings`, si tiene alguna): **sin escalonado registrado, con ``edges`` se dan solo los bordes** (RF-028-17). Lo
    comparten guardar (:func:`save_breaklines`) y el trabajo de ``bl`` (T18). Rechazos sin escribir nada: los de
    ``design.store.require_version`` (RF-009-21), ``ValueError`` si se pide una corta o una pista que no está o el nombre no vale, y
    ``des.breaklines_no_benching`` si no hay de qué (ni cortas, ni pistas, ni rejilla de bermas, ni cantera con su perfil, ni, con
    ``edges``, terreno ni plataformas; RF-028-17). Solo lee."""
    found_version = require_version(project, version, provenance.BREAKLINES)
    codes, names = _pit_inputs(project, found_version, list(pits))
    road_codes, road_names = _road_inputs(project, found_version, list(roads))
    berms = berm_grid_of(project, found_version, surface)
    benching = None if berms is not None else quarry_benching_of(project, found_version, surface)
    stepped = berms is not None or benching is not None
    terrain = terrain_of(project, found_version, surface) if edges else None
    layer, rings, _counted = platform_rings(project, found_version) if edges else (None, (), {})
    sources = [source for source, present in ((SOURCE_PIT, bool(codes)), (SOURCE_BERMS, stepped), (SOURCE_ROADS, bool(road_codes)),
                                              (SOURCE_EDGES, terrain is not None), (SOURCE_PLATFORMS, bool(rings)))
               if present]
    shown = surface if name is None else name
    if not sources:
        raise _no_benching(project, found_version, shown, surface)
    settings = breakline_settings(shown, surface, sources=sources, pits=codes, roads=road_codes)
    provenance.dataset_name(provenance.BREAKLINES_TABLE, settings["name"])  # un nombre sin letras ni cifras no vale
    inputs = breakline_inputs(surface, names, berms=berms, benching=() if benching is None else benching.uses(available_tables(project)),
                              roads=road_names, frozen=frozen, terrain=terrain, entity_layer=layer if rings else None)
    return found_version, settings, inputs


def save_breaklines(project: StoreProject, surface: str, *, version: str, name: str | None = None, pits: Iterable[str] = (),
                    roads: Iterable[str] = (), frozen: str | None = None, edges: bool = False) -> tuple[DatasetRecord, ...]:
    """Las roturas de la superficie ``surface`` en la versión ``version`` (:func:`breakline_request`; con ``edges``, también los bordes),
    calculadas y guardadas en el hilo que llama (:func:`write_breaklines`); la operación lee los umbrales de D-5 (:data:`FILTER_PARAMS`,
    RF-028-19: cambiar uno deja las roturas obsoletas). Con el mismo nombre en la misma versión, sustituye su
    contenido. Rechazos sin escribir nada: los de :func:`breakline_request` y los de la procedencia."""
    found_version, settings, inputs = breakline_request(project, surface, version=version, name=name, pits=pits, roads=roads, frozen=frozen,
                                                        edges=edges)
    with run_operation(project, provenance.BREAKLINES, settings=settings, inputs=inputs, params=FILTER_PARAMS,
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
