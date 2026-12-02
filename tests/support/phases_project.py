# SPDX-License-Identifier: GPL-3.0-or-later
"""Capas de marcas y de fases para el proyecto de la cantera (spec 022, T26; plan 022 §5.2.1 y §7.1).

``tests.support.quarry_fixtures.write_feature_layer`` solo escribe el campo ``nombre`` y campos numéricos; las capas de las fases necesitan campos
de texto, enteros y reales a la vez (nombre, orden, papel, «cuenta», «es el resto», área). :func:`write_layer` es el mismo trabajo con las columnas
que se pidan y, opcionalmente, un CRS declarado distinto del del proyecto (``declared_epsg``: la capa «ajena» de ``res.phase_crs_mismatch``).

Todo es sintético y en coordenadas **absolutas** float64 (``cfx.absolute`` suma la esquina de la cantera a las locales de ``plan_data``).
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from tests.support import design_fixtures as dfx
from tests.support.constraints_fixtures import BASE
from tests.support.core_fixtures import FakeClock
from tests.support.package import import_geoblender
from tests.support.provenance_contract import registered


@dataclass(frozen=True, slots=True, eq=False)
class Layer:
    """Una capa de entidades: su ``name`` en el proyecto, su ``kind`` (``polygon``, ``point`` o ``line``), sus ``entities`` (por entidad, sus partes y, de cada una,
    sus anillos, su punto ``(1, 2)`` o su camino; ABSOLUTOS), sus ``columns`` (nombre y tipo SQL: ``TEXT``, ``INTEGER`` o ``DOUBLE``) y el valor de cada
    columna por entidad (``rows``)."""

    name: str
    kind: str
    entities: tuple[tuple[tuple[np.ndarray, ...], ...], ...]
    columns: tuple[tuple[str, str], ...]
    rows: tuple[tuple[Any, ...], ...]


def absolute(points: Sequence[Sequence[float]] | np.ndarray, shift: tuple[float, float] = (0.0, 0.0)) -> np.ndarray:
    """Los puntos locales (m desde la esquina de la cantera, más ``shift``) en coordenadas absolutas float64 ``(k, 2)``."""
    return np.asarray(points, dtype=np.float64).reshape(-1, 2) + np.asarray(BASE) + np.asarray(shift)


def closed(ring: np.ndarray) -> np.ndarray:
    """El anillo con su primer vértice repetido al final (como los guarda un GeoPackage)."""
    return np.vstack([ring, ring[:1]])


def write_layer(project: Any, clock: FakeClock, layer: Layer, *, declared_epsg: int | None = None) -> None:
    """Escribe ``layer`` como capa de entidades del proyecto (``gis_fea_…``), como la importación de la 006, un minuto después. ``declared_epsg``: el CRS que declara su
    dato (por defecto, el del proyecto)."""
    contract = import_geoblender("core.provenance.contract")
    operations = import_geoblender("core.provenance.operations")
    datasets = import_geoblender("core.datasets")
    builtin = import_geoblender("core.content.builtin")
    gstore = import_geoblender("gis.store")
    vector = import_geoblender("gis.vector")
    srs = int(project.record.crs_epsg)
    columns = tuple(vector.FieldColumn(name, name.lower(), sql_type) for name, sql_type in layer.columns)
    values = {column.column: tuple(row[index] for row in layer.rows) for index, column in enumerate(columns)}
    fids = tuple(range(1, len(layer.entities) + 1))
    found = vector.FeatureLayer(layer.kind, fids, layer.entities, columns, values)
    rows = gstore.feature_rows(found, srs)
    names = ", ".join(f'"{column.column}" {column.sql_type}' for column in columns)
    marks = ", ".join("?" for _ in range(len(columns) + 2))
    writer = contract.OperationDef(dfx.LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False)
    with registered(writer):
        clock.advance(minutes=1)
        handle = operations.begin_operation(project, dfx.LAYERS_TYPE, settings={"name": layer.name}, executor="blender")
        with project.write_transaction() as conn:
            conn.execute(f'CREATE TABLE "{layer.name}" (fid INTEGER PRIMARY KEY NOT NULL, geom {found.geometry_type}, {names})')
            conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) VALUES (?, 'features', ?, '', ?)",
                         (layer.name, layer.name, srs))
            conn.execute("INSERT INTO gpkg_geometry_columns (table_name, column_name, geometry_type_name, srs_id, z, m) VALUES (?, 'geom', ?, ?, 0, 0)",
                         (layer.name, found.geometry_type, srs))
            conn.executemany(f'INSERT INTO "{layer.name}" VALUES ({marks})', rows)
            handle.complete(conn, outputs=(datasets.DatasetSpec(
                layer.name, "gis", "vector", datasets.Store.GPKG, layer.name, reader=builtin.GPKG_LAYER.id, role="features",
                crs_epsg=srs if declared_epsg is None else declared_epsg, input_uid=None, immutable=False),), message="Capa de prueba de las fases")


def rewrite_layer(project: Any, clock: FakeClock, layer: Layer) -> None:
    """Escribe de nuevo **el contenido** de la capa ``layer``, que ya está en el proyecto (:func:`write_layer`): como una operación que la rehace (el dato conserva su nombre y su sitio y cambia su
    hash de contenido), un minuto después. Es lo que le pasa a una capa de entradas cuando la persona acepta su cambio (spec 008, RF-008-56): ``dataset_changed`` en lo que la consume."""
    contract = import_geoblender("core.provenance.contract")
    operations = import_geoblender("core.provenance.operations")
    datasets = import_geoblender("core.datasets")
    builtin = import_geoblender("core.content.builtin")
    gstore = import_geoblender("gis.store")
    vector = import_geoblender("gis.vector")
    srs = int(project.record.crs_epsg)
    columns = tuple(vector.FieldColumn(name, name.lower(), sql_type) for name, sql_type in layer.columns)
    values = {column.column: tuple(row[index] for row in layer.rows) for index, column in enumerate(columns)}
    found = vector.FeatureLayer(layer.kind, tuple(range(1, len(layer.entities) + 1)), layer.entities, columns, values)
    rows = gstore.feature_rows(found, srs)
    marks = ", ".join("?" for _ in range(len(columns) + 2))
    writer = contract.OperationDef(dfx.LAYERS_TYPE, "1.0", "gis", "Layers of the tests", False)
    with registered(writer):
        clock.advance(minutes=1)
        handle = operations.begin_operation(project, dfx.LAYERS_TYPE, settings={"name": layer.name}, executor="blender")
        with project.write_transaction() as conn:
            conn.execute(f'DELETE FROM "{layer.name}"')
            conn.executemany(f'INSERT INTO "{layer.name}" VALUES ({marks})', rows)
            handle.complete(conn, outputs=(datasets.DatasetSpec(
                layer.name, "gis", "vector", datasets.Store.GPKG, layer.name, reader=builtin.GPKG_LAYER.id, role="features", crs_epsg=srs, input_uid=None, immutable=False),),
                            message="Capa de prueba de las fases, rehecha")


def project_digest(root: str | Path) -> str:
    """La huella de **todo** lo que hay bajo la carpeta del proyecto (nombre y contenido de cada fichero, en orden): idéntica antes y después de lo que no escribe nada."""
    digest = hashlib.sha256()
    base = Path(root)
    for path in sorted(item for item in base.rglob("*") if item.is_file()):
        digest.update(path.relative_to(base).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def table_digest(project: Any, table: str) -> str:
    """La huella de las filas de la tabla ``table`` del proyecto (geometría y campos, por ``fid``)."""
    digest = hashlib.sha256()
    with project.read() as conn:
        for row in conn.execute(f'SELECT * FROM "{table}" ORDER BY fid'):
            digest.update(repr(tuple(bytes(item) if isinstance(item, (bytes, memoryview)) else item for item in row)).encode("utf-8"))
    return digest.hexdigest()
