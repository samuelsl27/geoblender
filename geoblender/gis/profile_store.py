# SPDX-License-Identifier: GPL-3.0-or-later
"""El almacén de los perfiles y su obsolescencia (spec 028, T06; RF-028-02, RF-028-05, RF-028-06; plan 028 §5.2, §5.3 y §5.8, 1;
DIFF-028c; ADR-0013, ADR-0016, ADR-0025).

Un perfil, o una serie de perfiles desde un eje, se guarda **como datos** (ADR-0016: nunca como imagen) en tres tablas del GeoPackage
del proyecto, con las familias propias de :data:`TABLES` (como las máscaras de ``gis.masks.provenance``):

- ``gis_prf_<nombre>_trace`` (:data:`TRACE`): la traza de cada perfil, ``LINESTRING`` sin Z, absoluta en el CRS del proyecto, con su
  número (``profile``), su nombre (el PK de un transversal, «P-0+050», o el del perfil) y su ``pk_m`` (``NULL`` fuera de una serie);
- ``gis_prf_<nombre>_st`` (:data:`STATIONS`), en formato largo: ``profile``, ``station``, ``s_m``, ``x``, ``y``, ``vertex``,
  ``surface`` y ``z_m`` (float64; ``z_m`` ``NULL`` en los huecos, RF-028-04), una fila por estación y superficie;
- ``gis_prf_<nombre>_srf`` (:data:`SURFACES`): cada superficie con su nombre visible, el de su dato (``ref``), su versión
  (``version_uid``, ``''`` del proyecto), su revisión (``revision``: la congelada de la que se tomó, la abierta de su versión o ``''``),
  su estado al calcular (``current``, ``frozen`` o ``stale``) y el hash de su contenido (``sha256``), RF-028-02.

**Dónde vive** (D-7, DIFF-028c): una operación de proyecto no puede usar datos de una versión (D-14 de la 009). Por eso hay **dos
tipos de operación**, porque el ámbito de un ``OperationDef`` es uno: :data:`PROFILE` (``gis.profile``, del proyecto) si todas las
superficies y la capa de la traza son del proyecto, y :data:`PROFILE_VERSION` (``gis.profile_version``, de la versión activa, con las
tablas con el sufijo ``_<vNN>``) si alguna es de una versión o está congelada en la revisión de la que parte (:func:`scope_for`).

**Entradas y obsolescencia** (RF-028-06): cada superficie es una entrada ``Use`` con el papel ``surface_<n>`` (su orden) y, si la traza
viene de una capa del proyecto, la capa es otra con el papel ``trace`` y el número del elemento en los ajustes; su hash queda sellado al
empezar. Cuando cambia una superficie o la capa, la obsolescencia común de la 008 (``core.provenance.stale.item_causes``) marca el perfil
obsoleto con su causa (:func:`profile_causes`) sin código propio, y **no se recalcula solo**: lo repite «Recalcular lo obsoleto» con
:func:`recompute_profile`, la función de recálculo de los dos tipos, con las entradas vigentes y los mismos ajustes. Una traza dibujada
va entera en los ajustes (``trace``, float64 exactos en el JSON); la de una capa se vuelve a leer de ella.

**Ajustes** (:func:`profile_settings`, :func:`series_settings`): ``kind`` (``profile`` o ``series``), ``name``, ``surfaces`` (los nombres
visibles, en el orden de los papeles), ``step_m`` (el paso de muestreo de las estaciones, D-2) y la traza (``trace`` o ``trace_feature``);
una serie, además, ``start_m``, ``spacing_m`` (el paso entre transversales), ``left_m``, ``right_m`` y ``longitudinal``. Los que enseña
la procedencia, :data:`SETTINGS`. Ninguna cifra (``FigureDef``): las cotas son datos CALCULADO de la operación, en sus tablas.

Guardar (:func:`save_profile`, :func:`save_series`) y recalcular hacen lo mismo con la operación «en curso» (:func:`write_profile`):
leen cada superficie de su fichero (:func:`load_surface`: la viva o la copia congelada), muestrean con ``gis.profiles`` y escriben las
tres tablas y ``complete`` en **una** transacción; :func:`read_profile` lo lee bit a bit. Importar este módulo no registra nada:
:data:`OPERATIONS` lo registra ``bl`` (T11); las pruebas, a mano.

**El CSV** (T07; RF-028-12; :func:`export_profile_csv`): lo guardado, con el convenio del CSV de la cubicación de la 011 (RF-011-24):
UTF-8 con su BOM, «;», filas acabadas en CRLF y los números con **coma decimal**, sin separador de miles ni exponente, el decimal más
corto que vuelve al mismo float64 (:func:`csv_number`: reabierto, da las cotas guardadas bit a bit). Una cabecera (el perfil o la serie,
el proyecto, la versión, el CRS y la referencia vertical del proyecto y cada superficie con su dato, su versión, su revisión, su estado y
su hash), una fila vacía, los títulos y una fila por estación con el perfil, la abscisa, X, Y y la cota de cada superficie (m); el hueco
de RF-028-04, celda vacía. Exportar **no es una operación** (D-29 de la 011): no modifica nada del proyecto; el destino se comprueba como
el de los entregables de la 011 (:func:`check_csv_target`) y se escribe por un temporal. Python puro y numpy (nivel 2).
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import sqlite3
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Protocol

import numpy as np

from ..core.content.builtin import GPKG_LAYER
from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import LIVE_STATUSES, DatasetRecord, DatasetSpec, Store
from ..core.gpkg.base import ColumnDef, create_attribute_table, create_feature_table
from ..core.gpkg.connection import GpkgConnection
from ..core.gpkg.wkb import decode_geometry, encode_geometry
from ..core.inputs.guard import GuardProject, check_write_target
from ..core.paths import ReadOnlyDirs, check_path_length
from ..core.provenance.contract import OperationDef
from ..core.provenance.operations import Consumed, OperationHandle, Use
from ..core.provenance.operations import operation as run_operation
from ..core.provenance.recompute import RecomputeRequest
from ..core.versions import read as versions_read
from ..core.versions.model import version_locator
from .geotiff.reader import read_geotiff
from .geotiff.writer import target_locked, temporary_path, write_failed
from .messages import GisError
from .profile_provenance import (
    COMMANDS,
    DRAW_COMMAND,
    FAMILY,
    MODULE,
    OP_TYPES,
    OP_VERSION,
    PREFIX,
    PROFILE,
    PROFILE_VERSION,
    SERIES_COMMAND,
    SETTINGS,
    TRACE_SUFFIX,
    operation_defs,
)
from .profiles import Profile, Stations, sample_profile, series, stations
from .provenance import dataset_slug, export_locator, inside_project
from .raster import Raster
from .store import StoreProject, insert_rows, project_references
from .tin import Tin, load_tin

__all__ = [
    "COMMANDS",
    "CSV_SUFFIXES",
    "CSV_TITLES",
    "DRAW_COMMAND",
    "FAMILY",
    "KIND_PROFILE",
    "KIND_SERIES",
    "MODULE",
    "OPERATIONS",
    "OP_TYPES",
    "OP_VERSION",
    "PREFIX",
    "PROFILE",
    "PROFILE_VERSION",
    "SERIES_COMMAND",
    "SETTINGS",
    "STATIONS",
    "STATUSES",
    "SURFACES",
    "TABLES",
    "TABLES_BY_PART",
    "TRACE",
    "TRACE_ROLE",
    "TRACE_SUFFIX",
    "ExportProject",
    "ProfileTable",
    "Section",
    "StoredProfile",
    "StoredSurface",
    "SavedProfile",
    "SurfaceInput",
    "TraceLayer",
    "check_csv_target",
    "csv_number",
    "dataset_locator",
    "dataset_name",
    "dataset_spec",
    "export_profile_csv",
    "list_profiles",
    "load_surface",
    "profile_causes",
    "profile_csv_bytes",
    "profile_csv_header",
    "profile_csv_rows",
    "profile_inputs",
    "profile_settings",
    "profile_stale_text",
    "read_profile",
    "read_profile_of",
    "read_tables",
    "recompute_profile",
    "save_profile",
    "save_series",
    "scope_for",
    "series_settings",
    "station_rows",
    "surface_file",
    "surface_role",
    "trace_points",
    "trace_rows",
    "write_profile",
    "write_table",
]

# Los tipos de operación, sus ajustes, sus órdenes y el comienzo de sus nombres son la parte ligera, ``gis.profile_provenance`` (T11):
# ``bl`` la registra al habilitar sin importar este módulo.
TRACE = "trace"
STATIONS = "st"
SURFACES = "srf"

KIND_PROFILE = "profile"
KIND_SERIES = "series"
TRACE_ROLE = "trace"
"""El papel de la capa de la que sale la traza (o el eje)."""
_SURFACE_ROLE = "surface_"

STATUS_CURRENT = "current"
STATUS_FROZEN = "frozen"
STATUS_STALE = "stale"
STATUSES: tuple[str, ...] = (STATUS_CURRENT, STATUS_FROZEN, STATUS_STALE)
"""El estado de una superficie al calcular el perfil (``gis_prf_<nombre>_srf.status``): vigente, congelada en la revisión de la que parte
su versión u obsoleta según la caché de la 008 (``gb_stale``)."""
LONGITUDINAL_NAME = "Longitudinal"
"""El nombre del perfil longitudinal de una serie en su tabla de trazas."""

_OBJ = "Perfil"
_GEOMETRY = "LINESTRING"


@dataclass(frozen=True, slots=True)
class ProfileTable:
    """Una de las tres tablas de un perfil: su sufijo (``part``), su tipo de dato (``vector`` o ``table``), su papel de salida, su nombre
    en ``gpkg_contents``, su geometría (``None``: sin geometría) y sus columnas (además de ``fid`` y, si la lleva, ``geom``)."""

    part: str
    kind: str
    role: str
    label: str
    geometry: str | None
    columns: tuple[ColumnDef, ...]

    @property
    def names(self) -> tuple[str, ...]:
        """Las columnas de cada fila, en su orden: ``geom`` (si la lleva) y las demás."""
        found = tuple(column.name for column in self.columns)
        return ("geom", *found) if self.geometry else found


TABLES: tuple[ProfileTable, ...] = (
    ProfileTable(TRACE, "vector", "profile_trace", "Trazas del perfil", _GEOMETRY,
                 (ColumnDef("profile", "INTEGER", True), ColumnDef("name", "TEXT", True), ColumnDef("pk_m", "DOUBLE"))),
    ProfileTable(STATIONS, "table", "profile_stations", "Estaciones del perfil", None,
                 (ColumnDef("profile", "INTEGER", True), ColumnDef("station", "INTEGER", True), ColumnDef("s_m", "DOUBLE", True),
                  ColumnDef("x", "DOUBLE", True), ColumnDef("y", "DOUBLE", True), ColumnDef("vertex", "BOOLEAN", True),
                  ColumnDef("surface", "TEXT", True), ColumnDef("z_m", "DOUBLE"))),
    ProfileTable(SURFACES, "table", "profile_surfaces", "Superficies del perfil", None,
                 (ColumnDef("surface", "TEXT", True), ColumnDef("ref", "TEXT", True), ColumnDef("version_uid", "TEXT", True),
                  ColumnDef("revision", "TEXT", True), ColumnDef("status", "TEXT", True), ColumnDef("sha256", "TEXT", True))),
)
"""Las tablas de un perfil (plan §5.2), en el orden en que se escriben."""
TABLES_BY_PART: Mapping[str, ProfileTable] = MappingProxyType({table.part: table for table in TABLES})


def _table(part: object) -> ProfileTable:
    found = TABLES_BY_PART.get(part) if isinstance(part, str) else None
    if found is None:
        raise ValueError(f"{part!r} no es una tabla de un perfil: es una de {', '.join(TABLES_BY_PART)}")
    return found


def surface_role(index: int) -> str:
    """El papel de la superficie número ``index`` (desde 1) de un perfil: ``surface_<n>``."""
    if isinstance(index, bool) or not isinstance(index, int) or index < 1:
        raise ValueError(f"el número de una superficie de un perfil es un entero desde 1, no {index!r}")
    return f"{_SURFACE_ROLE}{index}"


def dataset_name(name: str, part: str) -> str:
    """El nombre del dato de la tabla ``part`` del perfil llamado ``name``: ``gis_prf_<nombre>_<part>`` (el nombre en ASCII en minúsculas
    con «_», ``gis.provenance.dataset_slug``). ``GisError`` ``gis.dataset_name_invalid`` si el nombre no tiene letras ni cifras."""
    return f"{PREFIX}{dataset_slug(name)}_{_table(part).part}"


def dataset_locator(name: str, part: str, version_code: str | None = None) -> str:
    """La tabla del GeoPackage: ``gis_prf_<nombre>_<part>`` del proyecto o, en la versión ``version_code``, con su sufijo
    (``gis_prf_<nombre>_<part>_v01``; ``core.versions.model.version_locator``)."""
    base = dataset_name(name, part)
    return base if version_code is None else version_locator(base, version_code)


def dataset_spec(name: str, part: str, version_code: str | None = None, *, crs_epsg: int | None = None) -> DatasetSpec:
    """La ``DatasetSpec`` de la tabla ``part`` del perfil ``name`` (del proyecto o de la versión ``version_code``): lector
    ``core.gpkg_layer@1``, su papel de salida y, la traza, el CRS ``crs_epsg``; ni editable en QGIS ni inmutable. Su hash lo calcula el
    registro al escribirla."""
    table = _table(part)
    return DatasetSpec(dataset_name(name, part), MODULE, table.kind, Store.GPKG, dataset_locator(name, part, version_code),
                       reader=GPKG_LAYER.id, role=table.role, crs_epsg=crs_epsg if table.geometry else None)


# --- Ajustes, entradas y ámbito --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SurfaceInput:
    """Una superficie que se pide para un perfil: su nombre visible (``label``, único en el perfil), su dato (``item``: uid o nombre) y,
    si se toma congelada de la revisión de la que parte la versión activa, el uid de esa revisión (``frozen``). La da quien llama, de
    ``reserves.surfaces.profile_surfaces`` (T05)."""

    label: str
    item: str
    frozen: str | None = None


@dataclass(frozen=True, slots=True)
class TraceLayer:
    """La capa de la que sale la traza o el eje: su dato (``item``: uid o nombre), el número de su elemento (``feature``, su ``fid``) y,
    si se toma congelada, la revisión (``frozen``)."""

    item: str
    feature: int
    frozen: str | None = None


def _positive(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{name} es un número, no {value!r}")
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} es un número positivo y finito, no {value!r}")
    return number


def _finite(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{name} es un número, no {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} es un número finito, no {value!r}")
    return number


def _labels(labels: Iterable[str]) -> list[str]:
    found = list(labels)
    if not found:
        raise ValueError("un perfil necesita al menos una superficie")
    for label in found:
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"el nombre visible de una superficie es un texto no vacío, no {label!r}")
    if len(set(found)) != len(found):
        raise ValueError(f"los nombres visibles de las superficies de un perfil no se repiten: {found!r}")
    return found


def _trace_settings(trace: object, feature: object) -> dict[str, Any]:
    if (trace is None) == (feature is None):
        raise ValueError("la traza de un perfil es dibujada (trace) o el elemento de una capa (trace_feature): una de las dos")
    if feature is not None:
        if isinstance(feature, bool) or not isinstance(feature, int):
            raise TypeError(f"el elemento de la capa de la traza es su fid (un entero), no {feature!r}")
        return {"trace_feature": feature}
    points = np.asarray(trace, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 2 or not np.isfinite(points).all():
        raise ValueError(f"la traza dibujada es (k ≥ 2, 2) con X e Y absolutas finitas, no {points.shape}")
    return {"trace": [[float(x), float(y)] for x, y in points]}


def profile_settings(name: str, labels: Iterable[str], *, step_m: float, trace: object = None,
                     trace_feature: int | None = None) -> dict[str, Any]:
    """Los ajustes de un perfil: su nombre, los nombres visibles de sus superficies en su orden, el paso de muestreo y la traza dibujada
    (``(k, 2)`` absoluta, float64 exactos) o el elemento de su capa. ``ValueError``/``TypeError`` si algo no es válido."""
    dataset_slug(name)
    return {"kind": KIND_PROFILE, "name": name, "surfaces": _labels(labels), "step_m": _positive("step_m", step_m),
            **_trace_settings(trace, trace_feature)}


def series_settings(name: str, labels: Iterable[str], *, step_m: float, start_m: float, spacing_m: float, left_m: float,
                    right_m: float, longitudinal: bool = False, axis: object = None,
                    axis_feature: int | None = None) -> dict[str, Any]:
    """Los ajustes de una serie desde un eje (RF-028-07): los del perfil (el eje como traza) más la abscisa inicial, el paso entre
    transversales, los semianchos y si lleva el longitudinal."""
    if not isinstance(longitudinal, bool):
        raise TypeError(f"longitudinal es verdadero o falso, no {longitudinal!r}")
    found = profile_settings(name, labels, step_m=step_m, trace=axis, trace_feature=axis_feature)
    found.update(kind=KIND_SERIES, start_m=_finite("start_m", start_m), spacing_m=_positive("spacing_m", spacing_m),
                 left_m=_finite("left_m", left_m), right_m=_finite("right_m", right_m), longitudinal=longitudinal)
    return found


def profile_inputs(surfaces: Sequence[SurfaceInput], trace_layer: TraceLayer | None = None) -> tuple[Use, ...]:
    """Las entradas ``Use`` de un perfil: cada superficie con su papel ``surface_<n>`` en su orden (congelada si se pide) y la capa de la
    traza, si la hay, con el papel :data:`TRACE_ROLE`."""
    found = []
    for index, surface in enumerate(surfaces, start=1):
        if not isinstance(surface, SurfaceInput):
            raise TypeError(f"una superficie de un perfil es un SurfaceInput, no {surface!r}")
        found.append(Use(surface.item, surface_role(index), frozen=surface.frozen))
    if trace_layer is not None:
        if not isinstance(trace_layer, TraceLayer):
            raise TypeError(f"la capa de la traza es un TraceLayer, no {trace_layer!r}")
        found.append(Use(trace_layer.item, TRACE_ROLE, frozen=trace_layer.frozen))
    return tuple(found)


def scope_for(project: StoreProject, uses: Sequence[Use], version: str | None) -> tuple[str, str | None]:
    """El tipo de operación y la versión con que se guarda un perfil (D-7, DIFF-028c): :data:`PROFILE_VERSION` en ``version`` (la activa:
    uid o código) si alguna entrada está congelada o es un dato de una versión, y :data:`PROFILE` sin versión si no. Sin versión activa,
    siempre :data:`PROFILE` (``begin_operation`` rechaza entonces un dato de una versión: ``core.version_data_in_project``)."""
    if version is None or not str(version).strip():
        return PROFILE, None
    with project.read() as conn:
        found = versions_read.version(conn, version)
        if found is None:
            return PROFILE_VERSION, version  # begin_operation dice core.version_unknown
        for use in uses:
            if use.frozen is not None:
                return PROFILE_VERSION, version
            record = dataset_registry.get(conn, use.item, version_uid=found.uid)
            if record is not None and versions_read.dataset_versions(conn, [record.uid]).get(record.uid):
                return PROFILE_VERSION, version
    return PROFILE, None


# --- Lectura de las entradas --------------------------------------------------------------------------------------------


def _record(conn: sqlite3.Connection, consumed: Consumed) -> DatasetRecord:
    record = dataset_registry.get(conn, consumed.uid)
    if record is None:
        raise GisError("gis.dataset_unknown", obj=_OBJ, field="dato", value=consumed.name or consumed.uid)
    return record


def _location(conn: sqlite3.Connection, consumed: Consumed, record: DatasetRecord) -> tuple[str, str | None]:
    """Dónde leer lo consumido: la ubicación viva o, congelado, la copia de su instantánea (ruta y capa; ruta ``None`` si se lee en el
    propio proyecto)."""
    if consumed.frozen is None:
        return record.locator, None
    location = versions_read.frozen_location(conn, consumed.frozen, consumed.uid)
    if location is None:
        raise GisError("gis.dataset_unknown", obj=_OBJ, field="dato", value=consumed.name)
    if location.path is None:
        return location.locator, None
    return location.layer or location.locator, location.path


def surface_file(project: StoreProject, consumed: Consumed) -> tuple[Path, DatasetRecord]:
    """El fichero de la superficie que consumió la operación (``Consumed``, de ``OperationHandle.inputs``), vivo o, congelado, su copia
    (``core.versions.read.frozen_location``), y su registro; solo lee. Lo copia a ``in/`` el trabajo que la lee (spec 028, T15).
    ``gis.dataset_unknown`` si no está registrada; ``gis.dataset_file_missing`` si falta el fichero."""
    with project.read() as conn:
        record = _record(conn, consumed)
        locator, path = _location(conn, consumed, record)
    relative = locator if path is None else path
    file = Path(project.root, *relative.split("/"))
    if not file.is_file():
        raise GisError("gis.dataset_file_missing", obj=f"{_OBJ}: «{record.name}»", field="ubicación", value=relative,
                       file=file.name, name=record.name)
    return file, record


def load_surface(project: StoreProject, consumed: Consumed) -> Raster | Tin:
    """La superficie que consumió la operación (``Consumed``, de ``OperationHandle.inputs``): el GeoTIFF de una rejilla (con el CRS y la
    referencia vertical que declara su fichero, o las del proyecto) o el npz de un TIN, vivos o, congelados, su copia
    (:func:`surface_file`). ``gis.dataset_file_missing`` si falta el fichero; ``ValueError`` si no es una superficie."""
    file, record = surface_file(project, consumed)
    if record.kind == "mesh":
        return load_tin(file)
    if record.kind != "raster":
        raise ValueError(f"«{record.name}» es un dato {record.kind}: una superficie de un perfil es una rejilla o un TIN")
    source = read_geotiff(file, max_cells=sys.maxsize)
    crs, vertical = project_references(project)
    return Raster(source.grid, source.values, source.declared_crs or crs, source.declared_vertical or vertical)


def _line(conn: sqlite3.Connection, table: str, feature: int, layer: str) -> np.ndarray:
    row = conn.execute("SELECT column_name FROM gpkg_geometry_columns WHERE lower(table_name) = lower(?)", (table,)).fetchone()
    blob = None
    if row is not None:
        found = conn.execute(f'SELECT "{row[0]}" FROM "{table}" WHERE fid = ?', (feature,)).fetchone()
        blob = None if found is None else found[0]
    if blob is None:
        raise GisError("gis.profile_trace_feature_unusable", obj=_OBJ, field="trace_feature", value=feature, layer=layer,
                       found="no está")
    geometry = decode_geometry(blob, external=True)
    if geometry.geometry_type == "LINESTRING":
        coords = np.asarray(geometry.coords, dtype=np.float64)
    elif geometry.geometry_type == "MULTILINESTRING" and len(geometry.coords) == 1:
        coords = np.asarray(geometry.coords[0], dtype=np.float64)
    else:
        raise GisError("gis.profile_trace_feature_unusable", obj=_OBJ, field="trace_feature", value=feature, layer=layer,
                       found=geometry.geometry_type)
    return np.ascontiguousarray(coords[:, :2])


def _layer_trace(project: StoreProject, consumed: Consumed, feature: int) -> np.ndarray:
    """La línea ``feature`` de la capa consumida (viva o su copia congelada), en planta y absoluta."""
    with project.read() as conn:
        record = _record(conn, consumed)
        table, path = _location(conn, consumed, record)
        if path is None:
            return _line(conn, table, feature, record.name)
    with GpkgConnection.open_read(Path(project.root, *path.split("/"))) as gpkg:
        return _line(gpkg.connection, table, feature, record.name)


# --- El cálculo y las filas --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Section:
    """Un perfil de lo guardado: su número (``index``, desde 0), su nombre (el PK de un transversal, el del perfil o
    :data:`LONGITUDINAL_NAME`), su ``pk_m`` (``None`` fuera de una serie o en el longitudinal), su traza ``(k, 2)`` absoluta y su
    ``Profile`` (estaciones, cotas y huecos)."""

    index: int
    name: str
    pk_m: float | None
    trace: np.ndarray
    profile: Profile


@dataclass(frozen=True, slots=True)
class StoredSurface:
    """Una fila de ``gis_prf_<nombre>_srf`` (RF-028-02)."""

    surface: str
    ref: str
    version_uid: str
    revision: str
    status: str
    sha256: str


def _sections(settings: Mapping[str, Any], trace: np.ndarray, surfaces: Sequence[tuple[str, Raster | Tin]]) -> list[Section]:
    step = float(settings["step_m"])
    if settings["kind"] == KIND_PROFILE:
        return [Section(0, str(settings["name"]), None, trace, sample_profile(stations(trace, step), surfaces))]
    found = series(trace, float(settings["start_m"]), float(settings["spacing_m"]), float(settings["left_m"]),
                   float(settings["right_m"]), longitudinal=bool(settings["longitudinal"]))
    sections = [Section(index, item.name, item.pk_m, item.trace, sample_profile(stations(item.trace, step), surfaces))
                for index, item in enumerate(found.profiles)]
    if found.longitudinal is not None:
        sections.append(Section(len(sections), LONGITUDINAL_NAME, None, found.longitudinal,
                                sample_profile(stations(found.longitudinal, step), surfaces)))
    return sections


def trace_rows(sections: Sequence[Section], srs_id: int) -> list[tuple[Any, ...]]:
    """Las filas de ``gis_prf_<nombre>_trace``: la traza de cada perfil como ``LINESTRING`` sin Z, su número, su nombre y su PK."""
    return [(encode_geometry(_GEOMETRY, section.trace, srs_id, False), section.index, section.name, section.pk_m)
            for section in sections]


def station_rows(sections: Sequence[Section]) -> list[tuple[Any, ...]]:
    """Las filas de ``gis_prf_<nombre>_st``: una por estación y superficie (en el orden de las superficies), con la cota ``None`` en
    los huecos (RF-028-04); todo float64."""
    found: list[tuple[Any, ...]] = []
    for section in sections:
        profile = section.profile
        points = profile.stations
        for station in range(len(points)):
            head = (section.index, station, float(points.s[station]), float(points.x[station]), float(points.y[station]),
                    bool(points.vertex[station]))
            for row, name in enumerate(profile.names):
                value = float(profile.z[row, station])
                found.append((*head, name, None if math.isnan(value) else value))
    return found


def _stale(conn: sqlite3.Connection, uid: str) -> bool:
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'gb_stale'").fetchone() is None:
        return False
    return conn.execute("SELECT 1 FROM gb_stale WHERE item_kind = 'dataset' AND item_uid = ? LIMIT 1",
                        (uid,)).fetchone() is not None


def _surface_rows(conn: sqlite3.Connection, handle: OperationHandle, labels: Sequence[str],
                  consumed: Mapping[str, Consumed]) -> list[tuple[Any, ...]]:
    found: list[tuple[Any, ...]] = []
    for index, label in enumerate(labels, start=1):
        item = consumed[surface_role(index)]
        owner = versions_read.dataset_versions(conn, [item.uid]).get(item.uid, "")
        if item.frozen is not None:
            revision, status = item.frozen, STATUS_FROZEN
        else:
            opened = versions_read.open_revision(conn, owner) if owner else None
            revision = "" if opened is None else opened.uid
            status = STATUS_STALE if _stale(conn, item.uid) else STATUS_CURRENT
        found.append((label, item.name, owner, revision, status, item.content_sha256))
    return found


def _identifier(table: ProfileTable, name: str, locator: str) -> str:
    return f"{table.label}: {name} ({locator})"


def write_table(conn: sqlite3.Connection, part: str, locator: str, rows: Sequence[tuple[Any, ...]], *, srs_id: int,
                identifier: str, description: str = "") -> None:
    """Escribe en ``conn`` la tabla ``part`` de un perfil en ``locator`` con ``rows``: la crea si falta (con su geometría y su SRS, o sin
    ellos) o le cambia las filas si ya está; la de la traza, con su extensión en ``gpkg_contents``. No confirma."""
    table = _table(part)
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND lower(name) = lower(?)",
                          (locator,)).fetchone() is not None
    if exists:
        conn.execute(f'DELETE FROM "{locator}"')
    elif table.geometry is None:
        create_attribute_table(conn, locator, table.columns, identifier, description)
    else:
        create_feature_table(conn, locator, table.geometry, srs_id, False, table.columns, identifier, description)
    insert_rows(conn, locator, table.names, rows)
    if table.geometry is not None and rows:
        boxes = np.array([decode_geometry(row[0]).envelope[:4] for row in rows], dtype=np.float64)
        conn.execute("UPDATE gpkg_contents SET min_x = ?, max_x = ?, min_y = ?, max_y = ? WHERE table_name = ?",
                     (float(boxes[:, 0].min()), float(boxes[:, 1].max()), float(boxes[:, 2].min()), float(boxes[:, 3].max()),
                      locator))


def _check_place(conn: sqlite3.Connection, spec: DatasetSpec) -> None:
    """El sitio de una tabla está libre o es del mismo dato vivo (como el de las máscaras); si no, ``gis.output_target_taken``."""
    rows = conn.execute("SELECT name, status, immutable FROM gb_dataset WHERE store = ? AND locator = ?",
                        (str(spec.store), spec.locator)).fetchall()
    live = {str(status) for status in LIVE_STATUSES}
    mine = [row for row in rows if row[0] == spec.name and row[1] in live and not row[2]]
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND lower(name) = lower(?)",
                          (spec.locator,)).fetchone() is not None
    if len(mine) != len(rows) or (exists and not mine):
        raise GisError("gis.output_target_taken", obj=f"{_OBJ}: «{spec.name}»", field="ubicación", value=spec.locator,
                       name=spec.name)


def _message(settings: Mapping[str, Any], sections: Sequence[Section]) -> str:
    stations_count = sum(len(section.profile.stations) for section in sections)
    if settings["kind"] == KIND_PROFILE:
        return f"Perfil «{settings['name']}»: {stations_count} estaciones de {len(settings['surfaces'])} superficie(s)"
    return (f"Serie de perfiles «{settings['name']}»: {len(sections)} perfil(es), {stations_count} estaciones de "
            f"{len(settings['surfaces'])} superficie(s)")


def write_profile(project: StoreProject, handle: OperationHandle) -> tuple[DatasetRecord, ...]:
    """Calcula y guarda el perfil o la serie de la operación «en curso» ``handle`` (de :data:`PROFILE` o :data:`PROFILE_VERSION`) con lo
    que anotó al empezar: sus ajustes y sus entradas (cada superficie leída con :func:`load_surface`; la traza, de sus ajustes o de su
    capa); escribe las tres tablas y la completa en **una** transacción. Devuelve las salidas registradas (trazas, estaciones,
    superficies). Lo usan guardar y recalcular."""
    if handle.op_type not in OP_TYPES:
        raise ValueError(f"write_profile es de {' o '.join(OP_TYPES)}, no de «{handle.op_type}»")
    settings = handle.settings
    labels = list(settings["surfaces"])
    consumed = {item.role: item for item in handle.inputs}
    surfaces = [(label, load_surface(project, consumed[surface_role(index)])) for index, label in enumerate(labels, start=1)]
    if "trace_feature" in settings:
        trace = _layer_trace(project, consumed[TRACE_ROLE], int(settings["trace_feature"]))
    else:
        trace = np.asarray(settings["trace"], dtype=np.float64)
    sections = _sections(settings, trace, surfaces)
    crs, _vertical = project_references(project)
    name = str(settings["name"])
    with project.read() as conn:
        version = versions_read.version(conn, handle.version_uid) if handle.version_uid else None
        code = None if version is None else version.code
        specs = [dataset_spec(name, table.part, code, crs_epsg=crs.epsg) for table in TABLES]
        for spec in specs:
            _check_place(conn, spec)
        rows = {TRACE: trace_rows(sections, crs.epsg), STATIONS: station_rows(sections),
                SURFACES: _surface_rows(conn, handle, labels, consumed)}
    where = "del proyecto" if code is None else f"de la versión {code}"
    with project.write_transaction() as conn:
        for table, spec in zip(TABLES, specs, strict=True):
            write_table(conn, table.part, spec.locator, rows[table.part], srs_id=crs.epsg,
                        identifier=_identifier(table, name, spec.locator),
                        description=f"{table.label} «{name}» {where}, de Geoblender; no editable a mano")
        return handle.complete(conn, outputs=specs, message=_message(settings, sections))


def _save(project: StoreProject, settings: Mapping[str, Any], surfaces: Sequence[SurfaceInput],
          layer: TraceLayer | None, version: str | None) -> StoredProfile:
    if len(surfaces) != len(settings["surfaces"]):
        raise ValueError("cada superficie del perfil lleva su nombre visible en los ajustes, en el mismo orden")
    if any(surface.label != label for surface, label in zip(surfaces, settings["surfaces"], strict=True)):
        raise ValueError("los nombres visibles de las superficies no son los de los ajustes")
    if (layer is None) != ("trace_feature" not in settings):
        raise ValueError("la traza de una capa lleva su TraceLayer y su elemento en los ajustes; la dibujada, ninguno")
    uses = profile_inputs(surfaces, layer)
    op_type, chosen = scope_for(project, uses, version)
    with run_operation(project, op_type, settings=settings, inputs=uses, version=chosen) as handle:
        write_profile(project, handle)
    return read_profile(project, str(settings["name"]), version_uid=handle.version_uid)


def save_profile(project: StoreProject, name: str, surfaces: Sequence[SurfaceInput], *, step_m: float,
                 trace: object = None, trace_layer: TraceLayer | None = None, version: str | None = None) -> StoredProfile:
    """Guarda el perfil ``name`` de ``surfaces`` (en su orden) a lo largo de la traza dibujada ``trace`` o del elemento de
    ``trace_layer``, con estaciones cada ``step_m`` (RF-028-05): en el proyecto o, si alguna entrada es de la versión activa ``version``
    o está congelada, en ella (:func:`scope_for`). Con el mismo nombre en el mismo sitio, sustituye su contenido. Devuelve lo guardado
    (:func:`read_profile`). Rechazos de la procedencia (``core.*``) y de ``gis`` sin escribir nada; un fallo al calcular deja la
    operación «fallida» y nada escrito."""
    feature = None if trace_layer is None else trace_layer.feature
    settings = profile_settings(name, [surface.label for surface in surfaces], step_m=step_m, trace=trace, trace_feature=feature)
    return _save(project, settings, surfaces, trace_layer, version)


def save_series(project: StoreProject, name: str, surfaces: Sequence[SurfaceInput], *, step_m: float, start_m: float,
                spacing_m: float, left_m: float, right_m: float, longitudinal: bool = False, axis: object = None,
                axis_layer: TraceLayer | None = None, version: str | None = None) -> StoredProfile:
    """Guarda la serie ``name`` desde el eje dibujado ``axis`` o del elemento de ``axis_layer`` (RF-028-07): un transversal cada
    ``spacing_m`` desde ``start_m``, de ``left_m`` a ``right_m``, y el longitudinal si se pide, cada uno muestreado cada ``step_m``; como
    :func:`save_profile`. Los rechazos de ``gis.profiles.series`` (el paso mayor que el eje…) no escriben nada."""
    feature = None if axis_layer is None else axis_layer.feature
    settings = series_settings(name, [surface.label for surface in surfaces], step_m=step_m, start_m=start_m,
                               spacing_m=spacing_m, left_m=left_m, right_m=right_m, longitudinal=longitudinal, axis=axis,
                               axis_feature=feature)
    return _save(project, settings, surfaces, axis_layer, version)


def recompute_profile(request: RecomputeRequest) -> OperationHandle:
    """La función de recálculo de :data:`PROFILE` y :data:`PROFILE_VERSION` (RF-028-06, RF-008-26): el mismo perfil con las entradas
    vigentes (el sucesor de cada superficie o de la capa) y los mismos ajustes, en una operación nueva que sustituye a la antigua (en la
    revisión abierta de **su** versión, si es de versión), hecha al volver. Solo la llama «Recalcular lo obsoleto»: nada se recalcula
    solo."""
    if not isinstance(request, RecomputeRequest):
        raise TypeError(f"se recalcula una RecomputeRequest, no {request!r}")
    if request.op_type not in OP_TYPES:
        raise ValueError(f"recompute_profile repite {' o '.join(OP_TYPES)}, no «{request.op_type}»")
    project: StoreProject = request.project  # type: ignore[assignment]
    with request.operation() as handle:
        write_profile(project, handle)
    return handle


# --- Leer -------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class StoredProfile:
    """Un perfil o una serie guardados: su nombre, su clase (:data:`KIND_PROFILE` o :data:`KIND_SERIES`), su versión (``''`` del
    proyecto), la operación que los escribió por última vez y su tipo, sus ajustes, sus perfiles (:class:`Section`, en orden), sus
    superficies (:class:`StoredSurface`, en orden) y los registros de sus tres datos."""

    name: str
    kind: str
    version_uid: str
    operation_uid: str
    op_type: str
    settings: Mapping[str, Any]
    sections: tuple[Section, ...]
    surfaces: tuple[StoredSurface, ...]
    records: tuple[DatasetRecord, ...]


def _holes(s: np.ndarray, z: np.ndarray) -> tuple[tuple[float, float], ...]:
    """Las rachas sin cota como ``(abscisa de la primera, abscisa de la última)`` (como ``gis.profiles``, RF-028-04)."""
    missing = np.isnan(z)
    if not missing.any():
        return ()
    edges = np.diff(np.concatenate([[0], missing.astype(np.int8), [0]]))
    starts, stops = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1) - 1
    return tuple((float(s[a]), float(s[b])) for a, b in zip(starts, stops, strict=True))


def read_tables(conn: sqlite3.Connection, locators: Mapping[str, str]) -> tuple[tuple[Section, ...], tuple[StoredSurface, ...]]:
    """Los perfiles y las superficies de las tablas ``locators`` (sufijo → tabla) en ``conn``, con las mismas cotas (bit a bit; ``NULL``
    → NaN) y los huecos de cada superficie."""
    surfaces = tuple(StoredSurface(*(str(value) for value in row)) for row in conn.execute(
        f'SELECT surface, ref, version_uid, revision, status, sha256 FROM "{locators[SURFACES]}" ORDER BY fid'))
    names = tuple(item.surface for item in surfaces)
    order = {name: index for index, name in enumerate(names)}
    rows = conn.execute(f'SELECT profile, station, s_m, x, y, vertex, surface, z_m FROM "{locators[STATIONS]}" '
                        "ORDER BY profile, station, fid").fetchall()
    by_profile: dict[int, list[tuple[Any, ...]]] = {}
    for row in rows:
        by_profile.setdefault(int(row[0]), []).append(row)
    sections = []
    for geom, index, name, pk in conn.execute(f'SELECT geom, profile, name, pk_m FROM "{locators[TRACE]}" ORDER BY profile'):
        trace = np.ascontiguousarray(np.asarray(decode_geometry(geom).coords, dtype=np.float64)[:, :2])
        found = by_profile.get(int(index), [])
        count = 0 if not found else int(found[-1][1]) + 1
        s, x, y = (np.full(count, np.nan) for _ in range(3))
        vertex = np.zeros(count, dtype=bool)
        z = np.full((len(names), count), np.nan)
        for _profile, station, s_m, x_m, y_m, is_vertex, surface, z_m in found:
            s[station], x[station], y[station], vertex[station] = s_m, x_m, y_m, bool(is_vertex)
            if z_m is not None:
                z[order[surface], station] = z_m
        holes = tuple(_holes(s, z[row]) for row in range(len(names)))
        profile = Profile(Stations(s, x, y, vertex), names, z, holes)
        sections.append(Section(int(index), str(name), None if pk is None else float(pk), trace, profile))
    return tuple(sections), surfaces


def _records(conn: sqlite3.Connection, name: str, version_uid: str) -> tuple[DatasetRecord, ...]:
    found = []
    for table in TABLES:
        record = dataset_registry.get(conn, dataset_name(name, table.part), version_uid=version_uid)
        if record is None:
            raise GisError("gis.profile_unknown", obj=_OBJ, field="nombre", value=name,
                           scope="el proyecto" if not version_uid else _code(conn, version_uid))
        found.append(record)
    return tuple(found)


def _code(conn: sqlite3.Connection, version_uid: str) -> str:
    version = versions_read.version(conn, version_uid)
    return version_uid if version is None else version.code


def read_profile(project: StoreProject, name: str, *, version_uid: str = "") -> StoredProfile:
    """El perfil o la serie ``name`` guardados en el proyecto (``version_uid`` ``''``) o en esa versión, como se escribieron (cotas bit a
    bit, huecos, superficies con su versión, revisión, estado y hash) y con los ajustes de la operación que los escribió. ``GisError``
    ``gis.profile_unknown`` si no está. Solo lee."""
    with project.read() as conn:
        records = _records(conn, name, version_uid)
        operation_uid = records[0].operation_uid
        row = conn.execute("SELECT op_type, settings FROM gb_operation WHERE uid = ?", (operation_uid,)).fetchone()
        sections, surfaces = read_tables(conn, {table.part: record.locator for table, record in zip(TABLES, records, strict=True)})
    settings = MappingProxyType(json.loads(row[1]))
    return StoredProfile(name, str(settings["kind"]), version_uid, operation_uid, str(row[0]), settings, sections, surfaces,
                         records)


def profile_causes(project: StoreProject, name: str, *, version_uid: str = "") -> frozenset[Any]:
    """Por qué está obsoleto el perfil ``name`` (RF-028-06): las causas de la obsolescencia común de la 008
    (``core.provenance.stale.item_causes``) de sus tres datos; vacío si está al día. ``gis.profile_unknown`` si no está."""
    from ..core.provenance.stale import item_causes

    with project.read() as conn:
        records = _records(conn, name, version_uid)
        found: set[Any] = set()
        for record in records:
            found.update(item_causes(conn, "dataset", record.uid))
    return frozenset(found)


def profile_stale_text(project: StoreProject, name: str, *, version_uid: str = "", language: str = "es") -> str | None:
    """«Obsoleto: cambió …» del perfil ``name`` (RF-028-06) en ``language``, con las causas por su nombre
    (``core.provenance.stale.item_text`` de su tabla de trazas: las tres son de la misma operación); ``None`` si está al día. Solo lee."""
    from ..core.provenance.stale import item_text

    with project.read() as conn:
        records = _records(conn, name, version_uid)
        return item_text(conn, "dataset", records[0].uid, language=language)


@dataclass(frozen=True, slots=True)
class SavedProfile:
    """Un perfil o una serie guardados, para elegirlos de una lista (T12; UI-04): su nombre, su clase (:data:`KIND_PROFILE` o
    :data:`KIND_SERIES`), su versión (uid y código; ``''`` del proyecto) y sus perfiles como ``(número, nombre)`` en su orden (el PK de
    cada transversal, «P-0+050», y :data:`LONGITUDINAL_NAME`)."""

    name: str
    kind: str
    version_uid: str
    version_code: str
    sections: tuple[tuple[int, str], ...]


def list_profiles(project: StoreProject, version_uid: str = "") -> tuple[SavedProfile, ...]:
    """Los perfiles y las series guardados del proyecto y, con ``version_uid``, de esa versión (T12; RF-028-09, RF-028-12): los vivos,
    con los nombres de sus perfiles (de su tabla de trazas), primero los del proyecto y después los de la versión, cada grupo por su
    nombre. Solo lee: ni las estaciones ni las superficies."""
    scopes = ("",) if not version_uid else ("", str(version_uid))
    pattern = PREFIX.replace("_", "\\_") + "%" + f"_{TRACE}".replace("_", "\\_")
    live = tuple(status.value for status in LIVE_STATUSES)
    found: list[SavedProfile] = []
    with project.read() as conn:
        rows = conn.execute(
            "SELECT d.version_uid, d.locator, o.op_type, o.settings FROM gb_dataset AS d JOIN gb_operation AS o ON o.uid = d.operation_uid "
            f"WHERE d.name LIKE ? ESCAPE '\\' AND d.version_uid IN ({', '.join('?' * len(scopes))}) "
            f"AND d.status IN ({', '.join('?' * len(live))})", (pattern, *scopes, *live)).fetchall()
        for version, locator, op_type, settings_json in rows:
            if str(op_type) not in OP_TYPES:
                continue
            settings = json.loads(settings_json)
            sections = tuple((int(index), str(name)) for index, name in conn.execute(
                f'SELECT profile, name FROM "{locator}" ORDER BY profile'))
            uid = str(version or "")
            found.append(SavedProfile(str(settings["name"]), str(settings["kind"]), uid, _code(conn, uid) if uid else "", sections))
    return tuple(sorted(found, key=lambda item: (item.version_uid != "", item.name.casefold(), item.name)))


def read_profile_of(project: StoreProject, dataset_uid: str) -> StoredProfile | None:
    """El perfil o la serie a los que pertenece el dato ``dataset_uid`` (una de sus tres tablas, del proyecto o de una versión), como
    :func:`read_profile`; ``None`` si ese dato no es de un perfil o el perfil ya no está. Solo lee."""
    with project.read() as conn:
        row = conn.execute("SELECT d.version_uid, o.op_type, o.settings FROM gb_dataset AS d JOIN gb_operation AS o "
                           "ON o.uid = d.operation_uid WHERE d.uid = ?", (dataset_uid,)).fetchone()
    if row is None or str(row[1]) not in OP_TYPES:
        return None
    try:
        return read_profile(project, str(json.loads(row[2])["name"]), version_uid=str(row[0] or ""))
    except GisError:
        return None


def trace_points(section: Section, fallback_z: float) -> np.ndarray:
    """Los vértices de la traza de ``section`` en 3D, absolutos (float64 ``(k, 3)``): cada uno con la cota de la primera superficie que
    la tiene en él y, sin ninguna, ``fallback_z``. Lo que dibuja la vista de la traza de un perfil guardado."""
    trace = np.asarray(section.trace, dtype=np.float64)
    z = np.full(len(trace), float(fallback_z))
    at = np.asarray(section.profile.stations.vertex, dtype=bool)
    if int(at.sum()) == len(trace):
        for row in np.asarray(section.profile.z, dtype=np.float64)[::-1]:
            values = row[at]
            z = np.where(np.isfinite(values), values, z)
    return np.column_stack((trace, z))


# --- El CSV (spec 028, T07; RF-028-12) --------------------------------------------------------------------------------

CSV_SUFFIXES: tuple[str, ...] = (".csv",)
"""La extensión del CSV de perfiles."""
CSV_TITLES: tuple[str, ...] = ("Perfil", "Abscisa (m)", "X (m)", "Y (m)")
"""Los primeros títulos de la tabla del CSV; detrás, una «Cota de «<superficie>» (m)» por superficie, en su orden."""
_CSV_ENCODING = "utf-8-sig"
_CSV_SEPARATOR = ";"
_CSV_LINE_END = "\r\n"
_CSV_DECIMAL = ","
_KIND_LABELS = {KIND_PROFILE: "Perfil", KIND_SERIES: "Serie de perfiles"}
_STATUS_LABELS = {STATUS_CURRENT: "vigente", STATUS_FROZEN: "congelada", STATUS_STALE: "obsoleta"}
_IN_PROJECT = "Del proyecto"
_FIELD_TARGET = "destino"
_FIELD_EXTENSION = "extensión"


class ExportProject(StoreProject, GuardProject, Protocol):
    """Lo que la exportación a CSV usa del proyecto (``core.project.Project``): lo del almacén, lo de la guarda de las escrituras de
    la 008, su nombre y si se puede escribir."""

    @property
    def name(self) -> str: ...

    @property
    def writable(self) -> bool: ...


def csv_number(value: float) -> str:
    """Un número del CSV con **coma decimal**: el decimal más corto que vuelve al mismo float64 (el ``repr`` con coma), sin exponente
    ni separador de miles; −0, «0»; NaN (un hueco, RF-028-04) o infinito, vacío. Leído con ``float(texto.replace(",", "."))`` vuelve
    al mismo valor bit a bit (salvo el signo de −0)."""
    if not math.isfinite(value):
        return ""
    text = np.format_float_positional(value, unique=True, trim="-")
    return ("0" if text == "-0" else text).replace(".", _CSV_DECIMAL)


def _surface_title(label: str) -> str:
    return f"Cota de «{label}» (m)"


def profile_csv_header(stored: StoredProfile, *, project: str, crs: str, vertical: str, versions: Mapping[str, str] | None = None,
                       revisions: Mapping[str, str] | None = None) -> list[tuple[str, ...]]:
    """La cabecera del CSV de ``stored`` (RF-028-12), una fila por dato con la primera celda que dice cuál: el perfil o la serie, el
    proyecto ``project``, la versión en que vive el perfil («Del proyecto» si no es de una), el CRS horizontal ``crs`` y la referencia
    vertical ``vertical`` del proyecto y, por superficie en su orden, su nombre, su dato, su versión, su revisión, su estado («vigente»,
    «congelada» u «obsoleta») y su hash de contenido (RF-028-02). ``versions`` da el código de cada uid de versión y ``revisions`` la
    etiqueta («V01.r2») de cada uid de revisión; lo que no tengan se escribe tal cual."""
    codes = {} if versions is None else versions
    labels = {} if revisions is None else revisions

    def version(uid: str) -> str:
        return codes.get(uid, uid) if uid else _IN_PROJECT

    rows: list[tuple[str, ...]] = [
        (_KIND_LABELS.get(stored.kind, stored.kind), stored.name), ("Proyecto", project), ("Versión", version(stored.version_uid)),
        ("Sistema de referencia", crs), ("Referencia vertical", vertical)]
    for item in stored.surfaces:
        rows.append(("Superficie", item.surface, "Dato", item.ref, "Versión", version(item.version_uid), "Revisión",
                     labels.get(item.revision, item.revision), "Estado", _STATUS_LABELS.get(item.status, item.status),
                     "Hash de contenido", item.sha256))
    return rows


def profile_csv_rows(stored: StoredProfile, *, header: Sequence[Sequence[str]] = ()) -> list[tuple[str, ...]]:
    """Las filas del CSV de ``stored`` como textos: la ``header`` que se dé (:func:`profile_csv_header`) y una fila vacía si no está
    vacía, los títulos (:data:`CSV_TITLES` y la cota de cada superficie) y **una fila por estación** de cada perfil en su orden, con su
    nombre, la abscisa, X, Y y la cota de cada superficie en m (:func:`csv_number`; el hueco de RF-028-04, celda vacía). Lo guardado,
    sin recalcular nada."""
    rows: list[tuple[str, ...]] = [tuple(str(cell) for cell in line) for line in header]
    if rows:
        rows.append(())
    names = stored.sections[0].profile.names if stored.sections else tuple(item.surface for item in stored.surfaces)
    rows.append((*CSV_TITLES, *(_surface_title(name) for name in names)))
    for section in stored.sections:
        points, z = section.profile.stations, section.profile.z
        for station in range(len(points)):
            rows.append((section.name, csv_number(float(points.s[station])), csv_number(float(points.x[station])),
                         csv_number(float(points.y[station])), *(csv_number(float(value)) for value in z[:, station])))
    return rows


def profile_csv_bytes(rows: Sequence[Sequence[str]]) -> bytes:
    """``rows`` (de :func:`profile_csv_rows`) como las escribe :func:`export_profile_csv`, con el convenio del CSV de la cubicación de
    la 011 (RF-011-24): UTF-8 con su BOM, «;» y filas acabadas en CRLF."""
    stream = io.StringIO(newline="")
    csv.writer(stream, delimiter=_CSV_SEPARATOR, lineterminator=_CSV_LINE_END).writerows(rows)
    return stream.getvalue().encode(_CSV_ENCODING)


def check_csv_target(path: str | os.PathLike[str], *, project: ExportProject, read_only: ReadOnlyDirs, overwrite: bool) -> Path:
    """El destino ``path`` del CSV, comprobado sin escribir nada, como el de los entregables de la 011: con la extensión de un CSV
    (``gis.export_extension_invalid``); dentro del proyecto, solo en ``exports/`` (``gis.export_inside_project``) y nunca con el
    proyecto en solo lectura (``gis.export_read_only_project``); la guarda de las escrituras de la 008 (``core.write_target_*``,
    RF-008-15); ``core.path_too_long``; y sobre un fichero que ya existe, solo con ``overwrite`` (``gis.export_target_exists``)."""
    if not isinstance(overwrite, bool):
        raise TypeError(f"«overwrite» es verdadero o falso, no {overwrite!r}")
    target = Path(path)
    name = target.name
    if target.suffix.lower() not in CSV_SUFFIXES:
        raise GisError("gis.export_extension_invalid", obj=name, field=_FIELD_EXTENSION, value=target.suffix or "—", file=name,
                       format="CSV", expected="/".join(CSV_SUFFIXES))
    root = Path(project.root)
    if inside_project(root, target):
        if not project.writable:
            raise GisError("gis.export_read_only_project", obj=name, field=_FIELD_TARGET, value=name, project=project.name)
        if export_locator(root, target) is None:
            raise GisError("gis.export_inside_project", obj=name, field=_FIELD_TARGET, value=name, file=name, project=project.name)
    check_write_target(target, project=project, read_only=read_only)
    check_path_length(temporary_path(target), obj=name)
    if not overwrite and target.exists():
        raise GisError("gis.export_target_exists", obj=name, field=_FIELD_TARGET, value=name, file=name)
    return target


def _write_bytes(data: bytes, target: Path) -> None:
    """``data`` en ``target`` por su temporal (``<destino>.tmp``), ``fsync`` y ``os.replace``: con el destino abierto por otro
    programa, ``gis.raster_target_locked`` y el anterior intacto; un fallo del disco, ``gis.raster_write_failed``; sin temporal."""
    temporary = temporary_path(target)
    try:
        with temporary.open("wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException as error:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        if isinstance(error, PermissionError):  # Windows: otro programa lo tiene abierto
            raise target_locked(target.name) from None
        if isinstance(error, OSError):
            raise write_failed(target.name, error) from None
        raise


def _reference_texts(record: Any) -> tuple[str, str]:
    """El CRS horizontal y la referencia vertical de la fila de ``gb_project``: «EPSG:25830 (nombre)» y «EPSG:5782 (nombre)» o, la
    local, su nombre y su nota."""
    crs = f"EPSG:{record.crs_epsg} ({record.crs_name})"
    if record.vcrs_epsg is not None:
        return crs, f"EPSG:{record.vcrs_epsg} ({record.vcrs_name})"
    return crs, f"{record.vcrs_name} ({record.vcrs_note})" if record.vcrs_note else str(record.vcrs_name)


def export_profile_csv(project: ExportProject, name: str, path: str | os.PathLike[str], *, version_uid: str = "",
                       read_only: ReadOnlyDirs, overwrite: bool = False) -> Path:
    """El perfil o la serie ``name`` guardados en el proyecto (``version_uid`` ``''``) o en esa versión, a CSV en ``path`` (RF-028-12):
    la cabecera de :func:`profile_csv_header` con el CRS y la referencia vertical del proyecto y una fila por estación
    (:func:`profile_csv_rows`). Exportar **no es una operación** (D-29 de la 011): se lee lo guardado (:func:`read_profile`,
    ``gis.profile_unknown``), se comprueba el destino (:func:`check_csv_target`) y se escribe por un temporal; **no modifica nada del
    proyecto**. Devuelve el destino."""
    stored = read_profile(project, name, version_uid=version_uid)
    target = check_csv_target(path, project=project, read_only=read_only, overwrite=overwrite)
    versions: dict[str, str] = {}
    revisions: dict[str, str] = {}
    with project.read() as conn:
        for uid in {stored.version_uid, *(item.version_uid for item in stored.surfaces)} - {""}:
            found = versions_read.version(conn, uid)
            if found is not None:
                versions[uid] = found.code
        for uid in {item.revision for item in stored.surfaces} - {""}:
            revision = versions_read.revision(conn, uid)
            if revision is None:
                continue
            owner = versions_read.version(conn, revision.version_uid)
            revisions[uid] = revision.label(revision.version_uid if owner is None else owner.code)
    crs, vertical = _reference_texts(project.record)
    header = profile_csv_header(stored, project=project.name, crs=crs, vertical=vertical, versions=versions, revisions=revisions)
    _write_bytes(profile_csv_bytes(profile_csv_rows(stored, header=header)), target)
    return target


OPERATIONS: tuple[OperationDef, ...] = operation_defs(recompute_profile)
"""Los dos tipos de operación de un perfil (DIFF-028c; ``gis.profile_provenance.operation_defs``), repetibles con
:func:`recompute_profile` y sin función de reproducir (al reproducir una revisión se toma lo congelado). ``bl`` registra los mismos con
su recálculo, que importa este módulo al usarlo (T11); las pruebas, estos, a mano."""
