# SPDX-License-Identifier: GPL-3.0-or-later
"""Las curvas y las líneas de rotura de un diseño a GeoPackage, una capa por tipo (spec 028, T23; HU-028-3; RF-028-20; plan 028 §5.3 y §5.7
P-4; D-6).

**Los tipos** (:data:`EXPORT_KINDS`), cada uno una capa con el nombre y el color del catálogo de capas (``gis.layer_catalog``, el único de la
028 y la 023): las curvas (``contours``, ``CURVAS_1M``) y las maestras (``index_contours``, ``CURVAS_5M_MAESTRAS``) de ``des_dcn_``; y de
``des_dbk_``, la cabeza (``crest``), el pie (``toe``), la rampa (``ramp``: sus dos bordes, ``ramp_crest`` y ``ramp_toe``), los bordes de
excavación y de relleno (``edge_cut``, ``edge_fill``) y el contorno de las plataformas (``platform``). Los bordes y las plataformas solo salen
de unas roturas calculadas con ``edges`` (:data:`EDGE_KINDS`, T19); los bordes son opcionales (:data:`DEFAULT_KINDS` no los lleva, UI-21).

**Las capas** (:func:`export_layers`): líneas con Z, la tabla con el nombre del catálogo en minúsculas (``rotura_cabeza``) y el identificador
como en el catálogo (``ROTURA_CABEZA``), los campos ``surface`` y ``version`` más los de su dato (:data:`CONTOUR_COLUMNS`,
:data:`BREAKLINE_COLUMNS`), **las coordenadas tal como están guardadas** (bit a bit; la curva cerrada, con su primer vértice repetido) y su
estilo de QGIS por defecto (``gis.styles.line_style``: el color ACI del catálogo en RGB, P-4; las maestras, más gruesas). Un tipo sin líneas no
da capa.

**Exportar** (:func:`export_breaklines_gpkg`) **no es una operación** (D-29 de la 011): lee las tablas guardadas de la superficie en la versión
(``des_dcn_<nombre>_<vNN>`` y ``des_dbk_<nombre>_<vNN>``, con el nombre por defecto, el del dato de la superficie), comprueba el destino como
los demás entregables del diseño (``design.export.check_target``: la extensión, dentro del proyecto solo en ``exports/``, la guarda de la 008,
la longitud de la ruta y no sustituir sin pedirlo) y escribe con ``gis.vector.write_layers`` (por un temporal; el CRS y la referencia vertical
del proyecto). No cambia nada del proyecto. Sin ninguna línea de lo pedido, ``des.breakline_export_empty``.

**Las roturas de berma dadas aparte** (T37): quien llama puede dar la cabeza, el pie y las rampas (``bench_lines``, con ``bench_note``: de dónde
salen, que va a la descripción de sus capas) en lugar de las guardadas; las del MDT de un avance son las de su superficie de partida recortadas
con el área avanzada (``reserves.advance_breaklines``, que ``design`` no importa) y **no se guardan**: lo exportado queda dicho en el
GeoPackage (la descripción de cada capa) y en el aviso. Los bordes y las plataformas siguen saliendo de lo guardado (``ExportState.bench_apart``
hace que solo ellos pidan calcular las roturas).

**Qué falta** (:func:`export_state`, :func:`missing_contours`, :func:`missing_breaklines`): lo que la orden calcula antes de exportar: las
curvas o las roturas que no están, no están vigentes o están obsoletas, y las roturas guardadas sin las fuentes que se pedirían hoy (por
ejemplo, sin los bordes). **Cuántas líneas tendrá cada capa** antes de exportar (:func:`known_counts`, T46): de lo guardado al día, su
número; de lo que hay que calcular, no se sabe. Python puro y numpy (nivel 8).
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import DatasetRecord, DatasetStatus
from ..core.errors import GeoblenderError
from ..core.gpkg.base import ColumnDef
from ..core.gpkg.wkb import decode_geometry
from ..core.paths import ReadOnlyDirs
from ..core.provenance import stale
from ..core.versions import read as versions_read
from ..gis import layer_catalog
from ..gis.layer_catalog import CatalogLayer
from ..gis.store import StoreProject, project_references
from ..gis.styles import LayerStyle, line_style
from ..gis.vector import LayerToWrite, write_layers
from . import provenance
from .breaklines import RAMP_KINDS
from .messages import DesignError

__all__ = [
    "BENCH_KINDS",
    "BREAKLINE_COLUMNS",
    "BREAKLINE_KINDS",
    "BreaklineExport",
    "CONTOUR_COLUMNS",
    "CONTOUR_KINDS",
    "DEFAULT_KINDS",
    "EDGE_KINDS",
    "EXPORT_KINDS",
    "ExportState",
    "GPKG_SUFFIXES",
    "WIDTHS_MM",
    "check_gpkg_target",
    "export_breaklines_gpkg",
    "export_layers",
    "export_state",
    "kind_style",
    "known_counts",
    "missing_breaklines",
    "missing_contours",
    "read_lines",
]

CONTOUR_KINDS: tuple[str, ...] = ("contours", "index_contours")
"""Los tipos que salen de las curvas (``des_dcn_``): las intermedias y las maestras."""
BREAKLINE_KINDS: Mapping[str, tuple[str, ...]] = MappingProxyType({
    "crest": ("crest",), "toe": ("toe",), "ramp": RAMP_KINDS, "edge_cut": ("edge_cut",), "edge_fill": ("edge_fill",),
    "platform": ("platform",)})
"""Los tipos que salen de las roturas (``des_dbk_``) y los ``kind`` de sus filas."""
EXPORT_KINDS: tuple[str, ...] = (*CONTOUR_KINDS, *BREAKLINE_KINDS)
"""Todos los tipos, en el orden de las capas (y del diálogo)."""
BENCH_KINDS: tuple[str, ...] = ("crest", "toe", "ramp")
"""Los de las roturas de berma y de rampa: sin escalonado registrado, no los hay (RF-028-17)."""
EDGE_KINDS: tuple[str, ...] = ("edge_cut", "edge_fill", "platform")
"""Los que piden calcular las roturas con ``edges`` (T19)."""
DEFAULT_KINDS: tuple[str, ...] = ("contours", "index_contours", "crest", "toe", "ramp", "platform")
"""Lo marcado de partida: todo menos los bordes de excavación y de relleno, que son opcionales (UI-21)."""
WIDTHS_MM: Mapping[str, float] = MappingProxyType({"contours": 0.25, "index_contours": 0.5, "crest": 0.4, "toe": 0.4, "ramp": 0.4,
                                                   "edge_cut": 0.35, "edge_fill": 0.35, "platform": 0.35})
"""El grosor de cada tipo en QGIS (mm): las maestras como en la 006 (``gis.styles``), las roturas algo más que las curvas."""
GPKG_SUFFIXES: tuple[str, ...] = (".gpkg",)
GEOMETRY_TYPE = "LINESTRING"
_HEAD = (ColumnDef("surface", "TEXT"), ColumnDef("version", "TEXT"))
CONTOUR_COLUMNS: tuple[ColumnDef, ...] = (*_HEAD, ColumnDef("elevation_m", "DOUBLE"), ColumnDef("is_index", "BOOLEAN"),
                                          ColumnDef("length_m", "DOUBLE"))
"""Los campos de una capa de curvas: la superficie, la versión y los de ``des_dcn_``."""
BREAKLINE_COLUMNS: tuple[ColumnDef, ...] = (*_HEAD, ColumnDef("kind", "TEXT"), ColumnDef("level_m", "DOUBLE"),
                                            ColumnDef("bench_height_m", "DOUBLE"), ColumnDef("bench", "INTEGER"), ColumnDef("length_m", "DOUBLE"),
                                            ColumnDef("gradient_pct", "DOUBLE"))
"""Los campos de una capa de roturas: la superficie, la versión y los de ``des_dbk_``."""
_CONTOUR_SQL = 'SELECT geom, elevation_m, is_index, length_m FROM "{table}" ORDER BY fid'
_BREAKLINE_SQL = 'SELECT geom, kind, level_m, bench_height_m, bench, length_m, gradient_pct FROM "{table}" ORDER BY fid'


# --- Las capas --------------------------------------------------------------------------------------------------------------


def kind_style(kind: str, catalog: Mapping[str, CatalogLayer] | None = None) -> LayerStyle:
    """El estilo de QGIS de la capa del tipo ``kind``: el nombre y el color de su capa del catálogo, con el grosor de :data:`WIDTHS_MM`."""
    found = layer_catalog.layer(kind, catalog)
    return line_style(found.name, found.rgb, WIDTHS_MM[kind], f"Geoblender: {found.name}, color ACI {found.aci}")


def _check_kinds(kinds: Iterable[str]) -> tuple[str, ...]:
    wanted = tuple(kinds)
    unknown = [kind for kind in wanted if kind not in EXPORT_KINDS]
    if unknown or not wanted:
        raise ValueError(f"los tipos que se exportan son algunos de {EXPORT_KINDS}, no {wanted!r}")
    return tuple(kind for kind in EXPORT_KINDS if kind in wanted)


def _contour_rows(lines: Iterable[Any]) -> list[tuple[np.ndarray, float, int, float]]:
    """Las curvas como filas (coordenadas como en ``des_dcn_``, cota, maestra, longitud), de :class:`ContourLine` o ya leídas."""
    found = []
    for line in lines:
        if isinstance(line, tuple):
            found.append(line)
            continue
        coords = np.vstack([line.xyz, line.xyz[:1]]) if line.closed else np.asarray(line.xyz, dtype=np.float64)
        found.append((coords, float(line.elevation), int(bool(line.is_index)), float(line.length_m)))
    return found


def _breakline_rows(lines: Iterable[Any]) -> list[tuple[Any, ...]]:
    """Las roturas como filas (coordenadas, kind, level_m, bench_height_m, bench, length_m, gradient_pct), de :class:`Breakline` o ya leídas."""
    return [line if isinstance(line, tuple) else
            (np.asarray(line.xyz, dtype=np.float64), line.kind, line.level_m, line.bench_height_m, line.bench, line.length_m, line.gradient_pct)
            for line in lines]


def _layer(kind: str, rows: Sequence[tuple[Any, ...]], columns: tuple[ColumnDef, ...], surface: str, version: str,
           catalog: Mapping[str, CatalogLayer] | None, note: str = "") -> LayerToWrite:
    found = layer_catalog.layer(kind, catalog)
    about = f"{found.name} de la superficie «{surface}» ({version}), de Geoblender" + (f": {note}" if note else "")
    names = [column.name for column in columns]
    values: dict[str, list[Any]] = {name: [] for name in names}
    for row in rows:
        for name, value in zip(names, (surface, version, *row[1:]), strict=True):
            values[name].append(value)
    return LayerToWrite(found.name.lower(), GEOMETRY_TYPE, True, [row[0] for row in rows], columns, values, found.name, about,
                        kind_style(kind, catalog))


def export_layers(contours: Iterable[Any], breaklines: Iterable[Any], kinds: Iterable[str], *, surface: str, version: str,
                  catalog: Mapping[str, CatalogLayer] | None = None, bench_note: str = "") -> tuple[LayerToWrite, ...]:
    """Las capas de los tipos ``kinds`` (de :data:`EXPORT_KINDS`, en su orden) con las curvas ``contours`` (``ContourLine`` o filas de
    :func:`read_lines`) y las roturas ``breaklines`` (``Breakline`` o filas) de la superficie ``surface`` (su nombre para una persona) de la
    versión ``version`` (su código): una por tipo con alguna línea, con el nombre, el color y el estilo de ``catalog`` (por defecto, el de
    ``gis.layer_catalog``); ``bench_note``, de dónde salen la cabeza, el pie y las rampas (T37), al final de la descripción de sus capas.
    ``ValueError`` si un tipo no existe."""
    wanted = _check_kinds(kinds)
    contour_rows = _contour_rows(contours)
    breakline_rows = _breakline_rows(breaklines)
    found: list[LayerToWrite] = []
    for kind in wanted:
        if kind in CONTOUR_KINDS:
            rows = [row for row in contour_rows if bool(row[2]) == (kind == "index_contours")]
            columns = CONTOUR_COLUMNS
        else:
            rows = [row for row in breakline_rows if row[1] in BREAKLINE_KINDS[kind]]
            columns = BREAKLINE_COLUMNS
        if rows:
            found.append(_layer(kind, rows, columns, surface, version, catalog, bench_note if kind in BENCH_KINDS else ""))
    return tuple(found)


# --- Lo guardado ------------------------------------------------------------------------------------------------------------


def _record(conn: sqlite3.Connection, family: str, surface: str, version_uid: str) -> DatasetRecord | None:
    record = dataset_registry.get(conn, provenance.dataset_name(family, surface), version_uid=version_uid)
    return record if record is not None and record.live else None


def read_lines(conn: sqlite3.Connection, record: DatasetRecord, family: str) -> list[tuple[Any, ...]]:
    """Las filas de la tabla del dato ``record`` (de ``des_dcn_`` o ``des_dbk_``, ``family``) con sus coordenadas tal como están guardadas
    (``core.gpkg.decode_geometry``, bit a bit) y sus valores, por ``fid``."""
    sql = _CONTOUR_SQL if family == provenance.DESIGN_CONTOURS_TABLE else _BREAKLINE_SQL
    found = []
    for blob, *values in conn.execute(sql.format(table=record.locator)):
        coords = np.ascontiguousarray(decode_geometry(bytes(blob)).coords, dtype=np.float64).reshape(-1, 3)
        found.append((coords, *values))
    return found


@dataclass(frozen=True)
class ExportState:
    """Lo guardado de una superficie en una versión para exportarlo: sus curvas y sus roturas (``None`` si no están vivas), si están al día
    (vigentes, no obsoletas y, las roturas, con las fuentes que se pedirían hoy), por qué no se pueden calcular las roturas
    (``breakline_refusal``: el texto, con lo pedido; ``bench_refusal``: sin escalonado registrado, RF-028-17), el número de celdas de la
    superficie (lo que cuesta calcular, UI-24; 0 si no se sabe) y si la cabeza, el pie y las rampas se dan aparte (``bench_apart``, T37: las
    de un avance; entonces solo los bordes y las plataformas salen de lo guardado)."""

    surface: str
    version_uid: str
    contours: DatasetRecord | None
    contours_current: bool
    breaklines: DatasetRecord | None
    breaklines_current: bool
    breakline_refusal: str = ""
    bench_refusal: str = ""
    cells: int = 0
    bench_apart: bool = False


def _current(conn: sqlite3.Connection, record: DatasetRecord | None) -> bool:
    return (record is not None and record.status == DatasetStatus.CURRENT
            and not stale.item_causes(conn, stale.DATASET, record.uid))


def _covers(stored: Mapping[str, Any], wanted: Mapping[str, Any]) -> bool:
    """Si las roturas guardadas con los ajustes ``stored`` dan lo que pediría hoy ``wanted``: sus fuentes, al menos, y las mismas cortas y pistas."""
    return (set(wanted.get("sources", ())) <= set(stored.get("sources", ()))
            and list(stored.get("pits", ())) == list(wanted.get("pits", ()))
            and list(stored.get("roads", ())) == list(wanted.get("roads", ())))


def export_state(project: StoreProject, version_uid: str, surface: str, *, edges: bool = False) -> ExportState:
    """Lo guardado de la superficie ``surface`` (el nombre de su dato) en la versión ``version_uid`` (:class:`ExportState`); ``edges``: si se
    piden los bordes o las plataformas. Solo lee."""
    from .breaklines import breakline_request

    refusals = {}
    wanted: dict[str, Any] | None = None
    for asked in dict.fromkeys((edges, False)):
        try:
            _version, settings, _inputs = breakline_request(project, surface, version=version_uid, edges=asked)
        except (GeoblenderError, ValueError) as error:
            refusals[asked] = getattr(error, "text", None) or str(error)
            continue
        if asked == edges:
            wanted = settings
    with project.read() as conn:
        contours = _record(conn, provenance.DESIGN_CONTOURS_TABLE, surface, version_uid)
        found = _record(conn, provenance.BREAKLINES_TABLE, surface, version_uid)
        current = _current(conn, found)
        if current and found is not None and wanted is not None:
            row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (found.operation_uid,)).fetchone()
            current = row is not None and _covers(json.loads(row[0] or "{}"), wanted)
        cells = 0
        surface_record = dataset_registry.get(conn, surface, version_uid=version_uid) or dataset_registry.get(conn, surface)
        if surface_record is not None and surface_record.locator:
            try:
                cells = Path(project.root, *surface_record.locator.split("/")).stat().st_size // 4
            except OSError:
                cells = 0
        return ExportState(surface, version_uid, contours, _current(conn, contours), found, current, refusals.get(edges, ""),
                           refusals.get(False, ""), cells)


def missing_contours(state: ExportState, kinds: Iterable[str]) -> bool:
    """Si hay que calcular las curvas antes de exportar ``kinds``: se pide una capa de curvas y no están al día."""
    return any(kind in CONTOUR_KINDS for kind in kinds) and not state.contours_current


def missing_breaklines(state: ExportState, kinds: Iterable[str]) -> bool:
    """Si hay que calcular las roturas antes de exportar ``kinds``: se pide una capa de roturas que sale de lo guardado (con
    ``state.bench_apart``, solo los bordes y las plataformas) y no están al día."""
    stored = [kind for kind in kinds if kind in BREAKLINE_KINDS and not (state.bench_apart and kind in BENCH_KINDS)]
    return bool(stored) and not state.breaklines_current


def known_counts(project: StoreProject, state: ExportState, kinds: Iterable[str], *, recompute: bool = False) -> dict[str, int | None]:
    """Cuántas líneas tendrá la capa de cada tipo de ``kinds`` (de :data:`EXPORT_KINDS`, en su orden) si se exporta ``state`` (T46; hallazgo 7
    del H3): de lo guardado al día, su número (0: la capa no se escribirá); ``None`` de lo que no se sabe antes de calcular: lo que falta o
    está obsoleto, todo con ``recompute`` y, con ``state.bench_apart`` (el MDT de un avance, T37), la cabeza, el pie y las rampas, que se
    calculan al exportar. Solo lee (un recuento por tabla). ``ValueError`` si un tipo no existe."""
    wanted = _check_kinds(kinds)
    contours_known = not recompute and state.contours_current and state.contours is not None
    lines_known = not recompute and state.breaklines_current and state.breaklines is not None
    by_index: dict[bool, int] = {}
    by_kind: dict[str, int] = {}
    with project.read() as conn:
        if contours_known and any(kind in CONTOUR_KINDS for kind in wanted):
            by_index = {bool(index): int(count) for index, count in conn.execute(
                f'SELECT is_index, count(*) FROM "{state.contours.locator}" GROUP BY is_index')}
        if lines_known and any(kind in BREAKLINE_KINDS for kind in wanted):
            by_kind = {str(kind): int(count) for kind, count in conn.execute(
                f'SELECT kind, count(*) FROM "{state.breaklines.locator}" GROUP BY kind')}
    found: dict[str, int | None] = {}
    for kind in wanted:
        if kind in CONTOUR_KINDS:
            found[kind] = by_index.get(kind == "index_contours", 0) if contours_known else None
        elif not lines_known or (state.bench_apart and kind in BENCH_KINDS):
            found[kind] = None
        else:
            found[kind] = sum(by_kind.get(row_kind, 0) for row_kind in BREAKLINE_KINDS[kind])
    return found


# --- Exportar ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class BreaklineExport:
    """Lo exportado: el fichero, cada capa con su número de líneas (``(nombre del catálogo, líneas)``) y los tipos pedidos sin líneas."""

    target: Path
    layers: tuple[tuple[str, int], ...]
    empty: tuple[str, ...]


def check_gpkg_target(path: str | os.PathLike[str], *, project: Any, read_only: ReadOnlyDirs, overwrite: bool) -> Path:
    """El destino ``path`` del GeoPackage, comprobado sin escribir nada como los demás entregables del diseño (``design.export.check_target``
    con la extensión ``.gpkg``)."""
    from .export import check_target

    return check_target(Path(path), project=project, read_only=read_only, overwrite=overwrite, suffixes=GPKG_SUFFIXES, label="GeoPackage")


def export_breaklines_gpkg(project: Any, version_uid: str, surface: str, kinds: Iterable[str], path: str | os.PathLike[str], *,
                           read_only: ReadOnlyDirs, overwrite: bool = False, label: str = "", bench_lines: Iterable[Any] | None = None,
                           bench_note: str = "") -> BreaklineExport:
    """Exporta a ``path`` las capas de los tipos ``kinds`` de las curvas y las roturas guardadas de la superficie ``surface`` en la versión
    ``version_uid`` (véase el módulo); ``label``: el nombre de la superficie para una persona (por defecto, el de su dato). Con
    ``bench_lines`` (``Breakline`` o filas; T37), la cabeza, el pie y las rampas son esas y no las guardadas, con ``bench_note`` en la
    descripción de sus capas. No es una operación y no cambia el proyecto. Rechazos sin escribir nada: los del destino
    (:func:`check_gpkg_target`) y ``des.breakline_export_empty`` si no hay ninguna línea de lo pedido."""
    wanted = _check_kinds(kinds)
    apart = bench_lines is not None
    stored_kinds = [kind for kind in wanted if kind in BREAKLINE_KINDS and not (apart and kind in BENCH_KINDS)]
    target = check_gpkg_target(path, project=project, read_only=read_only, overwrite=overwrite)
    with project.read() as conn:
        version = versions_read.version(conn, version_uid)
        code = "" if version is None else str(version.code)
        contours = _record(conn, provenance.DESIGN_CONTOURS_TABLE, surface, version_uid)
        found = _record(conn, provenance.BREAKLINES_TABLE, surface, version_uid)
        contour_rows = (read_lines(conn, contours, provenance.DESIGN_CONTOURS_TABLE)
                        if contours is not None and any(kind in CONTOUR_KINDS for kind in wanted) else [])
        breakline_rows = read_lines(conn, found, provenance.BREAKLINES_TABLE) if found is not None and stored_kinds else []
    if apart:
        bench = {kind for name in BENCH_KINDS for kind in BREAKLINE_KINDS[name]}
        breakline_rows = [*(row for row in breakline_rows if row[1] not in bench),
                          *(row for row in _breakline_rows(bench_lines or ()) if row[1] in bench)]
    layers = export_layers(contour_rows, breakline_rows, wanted, surface=label or surface, version=code, bench_note=bench_note if apart else "")
    written = {layer.identifier for layer in layers}
    empty = tuple(kind for kind in wanted if layer_catalog.layer(kind).name not in written)
    if not layers:
        names = ", ".join(layer_catalog.layer(kind).name for kind in wanted)
        raise DesignError("des.breakline_export_empty", obj=f"Curvas y líneas de rotura «{label or surface}»", field="tipos", value=names,
                          version=code or "—")
    crs, vertical = project_references(project)
    write_layers(target, layers, crs, vertical)
    return BreaklineExport(target, tuple((layer.identifier, len(layer.geometries)) for layer in layers), empty)
