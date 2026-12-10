# SPDX-License-Identifier: GPL-3.0-or-later
"""Las curvas de nivel de una superficie de diseño (spec 028, T14; HU-028-3; RF-028-15; plan 028 §5.1, §5.2 y §5.4 A4; D-4;
RF-006-18).

**El cálculo** (A4): :func:`design_contours_steps` (y :func:`design_contours`, de una vez) son las curvas de la 006
(``gis.contours.contours_from_raster_steps``) con sus reglas (equidistancia, cota base, maestras cada N m, simplificación y longitud
mínima: ``gis.contours.*``) y **el desfase de las maestras del diseño** (``des.contours.index_offset_m``, ADOPTADO −0,25 m «sin
confirmar», D-4): cada maestra se traza a su cota más el desfase, porque sobre una berma llana justo a una cota redonda la curva trazada
a esa cota deambula por la berma (spec 028 §1). Después, :func:`nominal_levels` **reescribe la Z de cada maestra a su cota nominal**
(la 006 ya la da así; se garantiza aquí, como hacía el guion de referencia). Las demás curvas, como en la 006: sus vértices sobre la
superficie a ≤ 1 mm con Z = su cota. Las curvas del terreno no cambian: su desfase sigue siendo el de la 006 (0).

**La operación** ``des.design_contours`` (de versión; ``design.provenance``): sus ajustes (:func:`contour_settings`: el nombre, la
superficie, la cota base y lo tecleado, comprobado con su parámetro), lo que consume (:func:`contour_inputs`: la superficie con el
papel ``surface``, viva o congelada) y los parámetros que lee (:func:`contour_params`: los que no se teclean, D18 de la 006). Guardar
(:func:`save_design_contours`) y recalcular (:func:`recompute_design_contours`) hacen lo mismo con la operación «en curso»
(:func:`write_design_contours`): leen la superficie, calculan y escriben ``des_dcn_<nombre>_<vNN>`` y completan en **una**
transacción. **El trabajo** en segundo plano (T15; ``design.jobs``, ``des_design_contours``) calcula lo mismo con su avance y su
cancelación y deja las curvas en su ``out/``; las escribe el hilo de Blender con :func:`contours_writer` al incorporarlo.

**La tabla** (plan §5.2): una capa de líneas con Z del GeoPackage del proyecto, una fila por curva (la cerrada, con su primer vértice
repetido) con ``elevation_m``, ``is_index`` (0 o 1) y ``length_m`` (en planta; :func:`contour_rows`, :func:`write_contours_table`);
:func:`read_contours_table` la lee bit a bit. No es editable a mano (RF-008-56). Python puro y numpy (nivel 8).
"""

from __future__ import annotations

import math
import numbers
import sqlite3
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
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
from ..gis import contours as gis_contours
from ..gis.contours import ContourLine
from ..gis.ports import Cancelled, Progress
from ..gis.profile_store import load_surface
from ..gis.raster import Raster
from ..gis.store import StoreProject, insert_rows, project_references
from . import params, provenance

__all__ = [
    "COLUMNS",
    "COLUMN_NAMES",
    "GEOMETRY_TYPE",
    "RULES",
    "contour_inputs",
    "contour_params",
    "contour_rows",
    "contour_settings",
    "contour_values",
    "contours_message",
    "contours_writer",
    "design_contours",
    "design_contours_steps",
    "nominal_levels",
    "read_contours_table",
    "read_design_contours",
    "recompute_design_contours",
    "save_design_contours",
    "write_contours_table",
    "write_design_contours",
]

RULES: Mapping[str, str] = MappingProxyType({
    "interval_m": gis_contours.INTERVAL_KEY,
    "index_every_m": gis_contours.INDEX_EVERY_KEY,
    "index_offset_m": params.CONTOURS_INDEX_OFFSET,
    "simplify_m": gis_contours.SIMPLIFY_KEY,
    "min_length_m": gis_contours.MIN_LENGTH_KEY,
})
"""Cada regla de las curvas de diseño por su nombre en los ajustes, con el parámetro que la da si no se teclea: las de la 006 y el desfase
del diseño (D-4), en el orden del diálogo."""
BASE_SETTING = "base_m"
GEOMETRY_TYPE = "LINESTRING"
COLUMNS: tuple[ColumnDef, ...] = (ColumnDef("elevation_m", "DOUBLE", True), ColumnDef("is_index", "INTEGER", True),
                                  ColumnDef("length_m", "DOUBLE", True))
"""Las columnas de ``des_dcn_`` además de la geometría (plan §5.2): la cota de la curva (m), si es maestra (1 o 0) y su longitud en
planta (m, con el tramo de cierre de una cerrada)."""
COLUMN_NAMES: tuple[str, ...] = tuple(column.name for column in COLUMNS)


def _definition(key: str) -> Any:
    return params.CONTOUR_PARAMS[key] if key in params.CONTOUR_PARAMS else gis_contours.params.param(key)


# --- El cálculo -------------------------------------------------------------------------------------------------------------


def nominal_levels(lines: Iterable[ContourLine]) -> list[ContourLine]:
    """``lines`` con la Z de cada vértice de las maestras reescrita a su cota nominal (A4); las demás, las mismas. No modifica las
    entradas: una maestra que cambia es una curva nueva con sus X e Y copiadas bit a bit."""
    found: list[ContourLine] = []
    for line in lines:
        if line.is_index and not np.all(line.xyz[:, 2] == line.elevation):
            xyz = line.xyz.copy()
            xyz[:, 2] = line.elevation
            line = ContourLine(xyz, line.elevation, line.is_index, line.closed)
        found.append(line)
    return found


def design_contours_steps(
    raster: Raster,
    *,
    interval_m: float | None = None,
    base_m: float = 0.0,
    index_every_m: float | None = None,
    index_offset_m: float | None = None,
    simplify_m: float | None = None,
    min_length_m: float | None = None,
    name: str = "",
    progress: Progress | None = None,
    cancelled: Cancelled | None = None,
) -> Generator[None, None, list[ContourLine]]:
    """Las curvas de nivel de la superficie de diseño ``raster`` (RF-028-15; A4), **cediendo el hilo** como
    ``gis.contours.contours_from_raster_steps``; el resultado es el valor de retorno del generador. ``index_offset_m`` ``None``: el
    desfase del diseño (``des.contours.index_offset_m``, −0,25 m); uno fuera de su rango, ``ParamError`` con su clave. Las demás
    reglas, como en la 006 (``None``: su valor por defecto). Las maestras salen con Z = su cota nominal (:func:`nominal_levels`).
    ``TypeError`` si ``raster`` no es un ``Raster``; ``JobCancelled`` si se cancela."""
    definition = params.CONTOUR_PARAMS[params.CONTOURS_INDEX_OFFSET]
    offset = float(definition.default if index_offset_m is None else definition.check(index_offset_m))
    lines = yield from gis_contours.contours_from_raster_steps(
        raster, interval_m=interval_m, base_m=base_m, index_every_m=index_every_m, index_offset_m=offset, simplify_m=simplify_m,
        min_length_m=min_length_m, name=name, progress=progress, cancelled=cancelled)
    return nominal_levels(lines)


def design_contours(raster: Raster, **values: Any) -> list[ContourLine]:
    """:func:`design_contours_steps` hasta el final, sin ceder el hilo (los mismos argumentos y errores)."""
    work = design_contours_steps(raster, **values)
    while True:
        try:
            next(work)
        except StopIteration as done:
            lines: list[ContourLine] = done.value
            return lines


# --- La operación -----------------------------------------------------------------------------------------------------------


def contour_settings(name: str, surface: str, *, base_m: float = 0.0, **typed: float | None) -> dict[str, Any]:
    """Los ajustes de ``des.design_contours``: el nombre de las curvas (el de su dato, ``des_dcn_<nombre>``), el del dato de la superficie,
    la cota base y cada regla de :data:`RULES` **tecleada** (comprobada con su parámetro: ``ParamError``); las que no se dan (``None``)
    se leen como parámetros (:func:`contour_params`). ``ValueError`` si la cota base no es un número finito o una regla no existe."""
    if isinstance(base_m, bool) or not isinstance(base_m, numbers.Real) or not math.isfinite(base_m):
        raise ValueError(f"la cota base de las curvas es un número finito, no {base_m!r}")
    unknown = sorted(set(typed) - set(RULES))
    if unknown:
        raise ValueError(f"las reglas de las curvas son {', '.join(RULES)}, no {', '.join(unknown)}")
    found: dict[str, Any] = {"name": name, "surface": surface, BASE_SETTING: float(base_m)}
    for setting, key in RULES.items():
        value = typed.get(setting)
        if value is not None:
            found[setting] = float(_definition(key).check(value))
    return found


def contour_params(settings: Mapping[str, Any]) -> tuple[str, ...]:
    """Las claves de los parámetros que lee la operación de ``settings``: las de las reglas que no se teclearon, en su orden."""
    return tuple(key for setting, key in RULES.items() if setting not in settings)


def contour_inputs(surface: str, *, frozen: str | None = None) -> tuple[Use, ...]:
    """Lo que consume ``des.design_contours``: la superficie (el nombre o el uid de su dato) con el papel ``surface``; con ``frozen``,
    la de esa revisión congelada (D-27 de la 009)."""
    return (Use(surface, provenance.SURFACE_ROLE, frozen=frozen),)


def _values(handle: OperationHandle) -> dict[str, float]:
    resolved = {param.key: param.value for param in handle.params}
    settings = handle.settings
    found = {BASE_SETTING: float(settings.get(BASE_SETTING, 0.0))}
    for setting, key in RULES.items():
        value = settings.get(setting, resolved.get(key))
        if value is None:
            raise ValueError(f"las curvas «{settings.get('name')}» no tienen valor para «{key}»: ni tecleado ni leído")
        found[setting] = float(value)  # type: ignore[arg-type]
    return found


def _check_place(conn: sqlite3.Connection, name: str, locator: str) -> None:
    from ..core.datasets.model import LIVE_STATUSES
    from ..gis.messages import GisError

    rows = conn.execute("SELECT name, status, immutable FROM gb_dataset WHERE store = 'gpkg' AND locator = ?", (locator,)).fetchall()
    live = {str(status) for status in LIVE_STATUSES}
    mine = [row for row in rows if row[0] == name and row[1] in live and not row[2]]
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND lower(name) = lower(?)",
                          (locator,)).fetchone() is not None
    if len(mine) != len(rows) or (exists and not mine):
        raise GisError("gis.output_target_taken", obj=f"Curvas de diseño: «{name}»", field="ubicación", value=locator, name=name)


def write_design_contours(project: StoreProject, handle: OperationHandle) -> tuple[DatasetRecord, ...]:
    """Calcula y guarda las curvas de la operación «en curso» ``handle`` (de ``des.design_contours``) con lo que anotó al empezar: la
    superficie que consume (viva o congelada, ``gis.profile_store.load_surface``), sus ajustes y los parámetros que leyó; escribe
    ``des_dcn_<nombre>_<vNN>`` y la completa en **una** transacción. Devuelve lo registrado. Lo usan guardar y recalcular."""
    if handle.op_type != provenance.DESIGN_CONTOURS:
        raise ValueError(f"write_design_contours es de {provenance.DESIGN_CONTOURS}, no de «{handle.op_type}»")
    settings = handle.settings
    name = str(settings["name"])
    (surface,) = [item for item in handle.inputs if item.role == provenance.SURFACE_ROLE]
    raster = load_surface(project, surface)
    if not isinstance(raster, Raster):
        raise ValueError(f"«{surface.name}» es un TIN: las curvas de diseño son de una rejilla")
    lines = design_contours(raster, name=surface.name, **contour_values(handle))
    write = contours_writer(project, handle, lines)
    with project.write_transaction() as conn:
        return handle.complete(conn, outputs=write(conn), message=contours_message(name, lines))


def contour_values(handle: OperationHandle) -> dict[str, float]:
    """Los valores con que se calculan las curvas de la operación ``handle``: la cota base y cada regla de :data:`RULES`, tecleada (en sus
    ajustes) o leída al empezar (sus parámetros). ``ValueError`` si a una le falta. Lo que lleva su trabajo (spec 028, T15)."""
    return _values(handle)


def contours_message(name: str, lines: Sequence[ContourLine]) -> str:
    """El mensaje de la operación que guardó las curvas ``name``: cuántas y cuántas maestras."""
    index = sum(1 for line in lines if line.is_index)
    return f"Curvas de diseño «{name}»: {len(lines)} curvas, {index} maestras"


def contours_writer(project: StoreProject, handle: OperationHandle,
                    lines: Sequence[ContourLine]) -> Callable[[sqlite3.Connection], tuple[DatasetSpec, ...]]:
    """La escritura de las curvas ``lines`` de la operación «en curso» ``handle`` (de ``des.design_contours``): prepara sus filas (lee la
    versión y el CRS del proyecto) y devuelve ``write(conn)``, que en la transacción de escritura ``conn`` comprueba que su sitio está
    libre o es suyo, escribe ``des_dcn_<nombre>_<vNN>`` y devuelve su salida para ``OperationHandle.complete``. La usan guardar y
    recalcular en el hilo de Blender y, al incorporar su trabajo, ``bl`` (``ingest_job``; spec 028, T15: el worker nunca escribe).
    ``ValueError`` si la operación no es de una versión."""
    if handle.op_type != provenance.DESIGN_CONTOURS:
        raise ValueError(f"contours_writer es de {provenance.DESIGN_CONTOURS}, no de «{handle.op_type}»")
    name = str(handle.settings["name"])
    crs, _vertical = project_references(project)
    with project.read() as conn:
        version = versions_read.version(conn, handle.version_uid)
    if version is None:
        raise ValueError(f"la operación {handle.uid} no es de una versión")
    spec = provenance.dataset_spec(provenance.DESIGN_CONTOURS_TABLE, name, version.code, crs_epsg=crs.epsg)
    rows = contour_rows(lines, crs.epsg)

    def write(conn: sqlite3.Connection) -> tuple[DatasetSpec, ...]:
        _check_place(conn, spec.name, spec.locator)
        write_contours_table(conn, spec.locator, rows, srs_id=crs.epsg, identifier=f"Curvas de diseño {name} {version.code}",
                             description=f"Curvas de nivel «{name}» de la versión {version.code}, de Geoblender; no editable a mano")
        return (spec,)

    return write


def save_design_contours(project: StoreProject, surface: str, *, version: str, name: str | None = None, base_m: float = 0.0,
                         frozen: str | None = None, **typed: float | None) -> tuple[DatasetRecord, ...]:
    """Las curvas de la superficie ``surface`` (el nombre de su dato, del proyecto o de la versión; congelada si se da ``frozen``) en la
    versión ``version`` (uid; editable), con el nombre ``name`` (por defecto, el de la superficie) y las reglas tecleadas ``typed``
    (:func:`contour_settings`); las demás, de los parámetros. Con el mismo nombre en la misma versión, sustituye su contenido. Rechazos
    de la procedencia (``core.*``) sin escribir nada; un fallo al calcular deja la operación «fallida» y nada escrito."""
    settings = contour_settings(surface if name is None else name, surface, base_m=base_m, **typed)
    provenance.dataset_name(provenance.DESIGN_CONTOURS_TABLE, settings["name"])  # un nombre sin letras ni cifras no vale
    with run_operation(project, provenance.DESIGN_CONTOURS, settings=settings, inputs=contour_inputs(surface, frozen=frozen),
                       params=contour_params(settings), version=version) as handle:
        return write_design_contours(project, handle)


def recompute_design_contours(request: RecomputeRequest) -> OperationHandle:
    """La función de recálculo de ``des.design_contours`` (RF-008-26): las mismas curvas con la superficie vigente y los mismos ajustes,
    en una operación nueva que sustituye a la antigua, hecha al volver. Solo la llama «Recalcular lo obsoleto»."""
    if not isinstance(request, RecomputeRequest):
        raise TypeError(f"se recalcula una RecomputeRequest, no {request!r}")
    if request.op_type != provenance.DESIGN_CONTOURS:
        raise ValueError(f"recompute_design_contours repite {provenance.DESIGN_CONTOURS}, no «{request.op_type}»")
    project: StoreProject = request.project  # type: ignore[assignment]
    with request.operation() as handle:
        write_design_contours(project, handle)
    return handle


# --- La tabla ---------------------------------------------------------------------------------------------------------------


def contour_rows(lines: Iterable[ContourLine], srs_id: int) -> list[tuple[Any, ...]]:
    """Las filas de ``des_dcn_`` (plan §5.2), en el orden de ``lines``: la geometría ``LINESTRING`` con Z en el SRS ``srs_id`` (la
    cerrada, con su primer vértice repetido al final), la cota, si es maestra (1 o 0) y la longitud en planta."""
    found: list[tuple[Any, ...]] = []
    for line in lines:
        if not isinstance(line, ContourLine):
            raise TypeError(f"una curva de nivel es un ContourLine, no {line!r}")
        coords = np.vstack([line.xyz, line.xyz[:1]]) if line.closed else line.xyz
        found.append((encode_geometry(GEOMETRY_TYPE, coords, srs_id, True), float(line.elevation), int(bool(line.is_index)),
                      line.length_m))
    return found


def write_contours_table(conn: sqlite3.Connection, table: str, rows: Sequence[tuple[Any, ...]], *, srs_id: int, identifier: str,
                         description: str = "") -> None:
    """Escribe en ``conn`` la tabla de curvas ``table`` con ``rows`` (:func:`contour_rows`): la crea si falta (líneas con Z en el SRS
    ``srs_id``) o le cambia las filas si ya está, con la extensión de sus curvas en ``gpkg_contents``. No confirma."""
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND lower(name) = lower(?)", (table,)).fetchone()
    if exists is not None:
        conn.execute(f'DELETE FROM "{table}"')
    else:
        create_feature_table(conn, table, GEOMETRY_TYPE, srs_id, True, COLUMNS, identifier, description)
    insert_rows(conn, table, ("geom", *COLUMN_NAMES), list(rows))
    if rows:
        boxes = np.array([decode_geometry(row[0]).envelope[:4] for row in rows], dtype=np.float64)
        conn.execute("UPDATE gpkg_contents SET min_x = ?, max_x = ?, min_y = ?, max_y = ? WHERE table_name = ?",
                     (float(boxes[:, 0].min()), float(boxes[:, 1].max()), float(boxes[:, 2].min()), float(boxes[:, 3].max()), table))


def read_contours_table(conn: sqlite3.Connection, table: str) -> tuple[ContourLine, ...]:
    """Las curvas de la tabla ``table``, por ``fid``, como :class:`ContourLine` bit a bit: una línea cuyo último vértice repite el
    primero (con más de dos) es cerrada y se devuelve sin repetirlo. ``ValueError`` si una fila no es una línea con Z."""
    found: list[ContourLine] = []
    for fid, blob, elevation, is_index, _length in conn.execute(
            f'SELECT fid, geom, {", ".join(COLUMN_NAMES)} FROM "{table}" ORDER BY fid'):
        geometry = decode_geometry(bytes(blob))
        if geometry.geometry_type != GEOMETRY_TYPE or not geometry.has_z:
            raise ValueError(f"la fila {fid} de «{table}» no es una línea con Z")
        xyz = np.ascontiguousarray(geometry.coords, dtype=np.float64).reshape(-1, 3)
        closed = len(xyz) > 3 and bool(np.array_equal(xyz[0], xyz[-1]))
        found.append(ContourLine(np.ascontiguousarray(xyz[:-1]) if closed else xyz, float(elevation), bool(is_index), closed))
    return tuple(found)


def read_design_contours(project: StoreProject, name: str, *, version_uid: str) -> tuple[ContourLine, ...]:
    """Las curvas ``name`` guardadas en la versión ``version_uid`` (:func:`read_contours_table`); ``ValueError`` si no están."""
    from ..core.datasets import registry as dataset_registry

    with project.read() as conn:
        record = dataset_registry.get(conn, provenance.dataset_name(provenance.DESIGN_CONTOURS_TABLE, name), version_uid=version_uid)
        if record is None or not record.live:
            raise ValueError(f"no hay curvas de diseño «{name}» vigentes en la versión")
        return read_contours_table(conn, record.locator)
