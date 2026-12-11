# SPDX-License-Identifier: GPL-3.0-or-later
"""El registro de capas exportables (spec 028, T21; HU-028-3; RF-028-22; plan 028 §5.1, §5.3, §5.6 y §5.8, 3; S-3).

«Capas a GeoPackage…» (RF-006-25) exporta lo de ``gis``; las líneas con Z de una versión —las polilíneas y la línea de cielo de las cortas, los ejes
de las pistas, las curvas y las roturas del diseño, los perímetros de los destinos del estéril, las fases y los contornos de los avances— son de
``design`` y de ``reserves``, que ``gis`` **no importa** (ADR-0004: gis 2 < design 8 < reserves 9). Por eso cada módulo **apunta aquí sus capas**: una
**familia** (:class:`ExportFamily`) con su código (``des_pit``), el ``msgid`` en inglés de su nombre visible y dos funciones de su dominio:

- ``lister(project, version_uid)``: los registros (``core.datasets.model.DatasetRecord``) que se pueden exportar de esa familia en la versión
  ``version_uid`` (la activa) del proyecto; ninguno si no hay;
- ``reader(project, record)``: la capa de uno de ellos como :class:`~.vector.StoredLayer` (con Z, el SRS de sus filas y sus campos, sin
  descodificar), lo que ``gis.jobs.write_export_layers`` lleva al trabajo de la exportación.

Los registra ``bl`` al habilitar el módulo (:func:`register`) y los quita al deshabilitarlo (:func:`unregister`, simétrica): habilitar y deshabilitar
deja el registro como estaba. :func:`exportables` y :func:`read` son lo que usa la orden (la T22); lo usará también la 023 (su RF-023-19, plan §5.6).

Las ayudas de los módulos, para no repetir la lectura en cada uno: :func:`version_layers` (los datos vivos de una versión con un comienzo de nombre y
alguna fila con geometría, con un filtro opcional) y :func:`table_layer` (su tabla del GeoPackage del proyecto tal como está guardada, con un filtro
opcional: la capa de entidades con solo los destinos del estéril, plan §5.8, 3).

**Ligero** (lo importa ``bl`` al habilitar, RNF-001-03): lo demás se importa al usarlo. Python puro (nivel 2).
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .vector import StoredLayer

__all__ = [
    "ExportFamily",
    "Exportable",
    "Lister",
    "Reader",
    "Where",
    "exportables",
    "families",
    "family",
    "read",
    "register",
    "table_layer",
    "unregister",
    "version_layers",
]

Lister = Callable[[Any, str], Iterable[Any]]
"""``lister(project, version_uid)``: los registros exportables de una familia en esa versión del proyecto. Solo lee."""
Reader = Callable[[Any, Any], "StoredLayer"]
"""``reader(project, record)``: la capa de ese registro para exportarla (``StoredLayer``). Solo lee."""
Where = tuple[str, Sequence[Any]]
"""Un filtro de las filas de una tabla: la condición SQL (del programa, nunca de la persona) y sus valores: ``("kind = ?", ("dump",))``."""

_CODE = re.compile(r"[a-z][a-z0-9_]{0,62}")
_FAMILIES: dict[str, ExportFamily] = {}
_GEOMETRY_COLUMNS = "SELECT column_name, geometry_type_name, z FROM gpkg_geometry_columns WHERE lower(table_name) = lower(?)"
_OBJ = "Dato exportable"
_FIELD_LOCATION = "ubicación"


@dataclass(frozen=True, slots=True, eq=False)
class ExportFamily:
    """Una familia de capas exportables: su código (``des_pit``), el ``msgid`` en inglés de su nombre visible y sus dos funciones
    (:data:`Lister` y :data:`Reader`)."""

    code: str
    label_msgid: str
    lister: Lister
    reader: Reader


@dataclass(frozen=True, slots=True)
class Exportable:
    """Un registro exportable (``record``) de la familia ``family`` (su código)."""

    family: str
    record: Any

    @property
    def name(self) -> str:
        """El nombre estable del dato."""
        return str(self.record.name)


def register(family_code: str, label_msgid: str, lister: Lister, reader: Reader) -> ExportFamily:
    """Registra la familia ``family_code`` (un identificador en minúsculas, el comienzo de los nombres de sus datos sin el último «_»: ``des_pit``)
    con su nombre visible (``label_msgid``, en inglés: lo traduce el catálogo) y sus funciones; la devuelve. Registrar otra vez lo mismo no hace nada
    (devuelve la que hay); otra cosa con el mismo código es ``ValueError`` (dos módulos no comparten familia). ``TypeError``/``ValueError`` con un
    argumento mal dado, sin registrar nada."""
    if not isinstance(family_code, str) or not _CODE.fullmatch(family_code):
        raise ValueError(f"el código de una familia exportable es un identificador en minúsculas, no {family_code!r}")
    if not isinstance(label_msgid, str) or not label_msgid.strip():
        raise ValueError(f"la familia exportable «{family_code}» necesita su nombre visible, no {label_msgid!r}")
    for what, function in (("lister", lister), ("reader", reader)):
        if not callable(function):
            raise TypeError(f"el «{what}» de la familia exportable «{family_code}» es una función, no {function!r}")
    found = _FAMILIES.get(family_code)
    if found is not None:
        if (found.label_msgid, found.lister, found.reader) == (label_msgid, lister, reader):
            return found
        raise ValueError(f"la familia exportable «{family_code}» ya está registrada con otras funciones")
    family_ = ExportFamily(family_code, label_msgid, lister, reader)
    _FAMILIES[family_code] = family_
    return family_


def unregister(family_code: str, lister: Lister | None = None) -> bool:
    """Quita la familia ``family_code`` (con ``lister``, solo si sigue siendo la suya: lo que otro registró después es suyo); si la quitó."""
    found = _FAMILIES.get(family_code)
    if found is None or (lister is not None and found.lister != lister):
        return False
    del _FAMILIES[family_code]
    return True


def families() -> tuple[ExportFamily, ...]:
    """Las familias registradas, en el orden en que se registraron."""
    return tuple(_FAMILIES.values())


def family(family_code: str) -> ExportFamily | None:
    """La familia registrada con ese código, o ``None``."""
    return _FAMILIES.get(family_code)


def exportables(project: Any, version_uid: str) -> tuple[Exportable, ...]:
    """Lo que se puede exportar de las familias registradas en la versión ``version_uid`` del proyecto: por familia, en el orden en que se
    registraron, y dentro de cada una en el de su ``lister``. Solo lee."""
    found: list[Exportable] = []
    for family_ in tuple(_FAMILIES.values()):
        found.extend(Exportable(family_.code, record) for record in family_.lister(project, version_uid))
    return tuple(found)


def read(project: Any, exportable: Exportable) -> StoredLayer:
    """La capa de ``exportable`` (lo que da el ``reader`` de su familia). ``ValueError`` si su familia ya no está registrada. Solo lee."""
    found = _FAMILIES.get(exportable.family)
    if found is None:
        raise ValueError(f"la familia exportable «{exportable.family}» de «{exportable.name}» no está registrada")
    return found.reader(project, exportable.record)


# --- Las ayudas de los módulos -------------------------------------------------------------------------------------------------------------------


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND lower(name) = lower(?)", (table,)).fetchone() is not None


def _geometry(conn: sqlite3.Connection, table: str) -> tuple[str, str, bool] | None:
    row = conn.execute(_GEOMETRY_COLUMNS, (table,)).fetchone()
    return None if row is None else (str(row[0]), str(row[1]).upper(), bool(row[2]))


def _condition(geometry: str, where: Where | None) -> tuple[str, tuple[Any, ...]]:
    text = f'"{geometry}" IS NOT NULL'
    if where is None:
        return text, ()
    condition, values = where
    return f"{text} AND ({condition})", tuple(values)


def version_layers(project: Any, version_uid: str, prefix: str, *, where: Where | None = None) -> tuple[Any, ...]:
    """Los datos **vivos** de la versión ``version_uid`` cuyo nombre empieza por ``prefix`` (``des_dcn_``; o es ``prefix`` sin el último «_»: la
    familia sin nombre, ``des_pit``) y cuya tabla del GeoPackage del proyecto existe y tiene **alguna fila con geometría** (que cumpla ``where``, si se
    da), por nombre. Sin versión (``version_uid`` vacío), ninguno: son datos de versión. Solo lee."""
    if not isinstance(prefix, str) or not prefix.endswith("_"):
        raise ValueError(f"el comienzo de los nombres de una familia acaba en «_», no {prefix!r}")
    if not version_uid:
        return ()
    from ..core.datasets import registry as dataset_registry

    bare = prefix[:-1]
    found: list[Any] = []
    with project.read() as conn:
        names = [str(name) for (name,) in conn.execute("SELECT DISTINCT name FROM gb_dataset WHERE version_uid = ? ORDER BY name", (version_uid,))]
        for name in names:
            if name != bare and not name.startswith(prefix):
                continue
            record = dataset_registry.get(conn, name, version_uid=version_uid)
            if record is None or not record.live or not _table_exists(conn, record.locator):
                continue
            geometry = _geometry(conn, record.locator)
            if geometry is None:
                continue
            condition, values = _condition(geometry[0], where)
            if conn.execute(f'SELECT 1 FROM "{record.locator}" WHERE {condition} LIMIT 1', values).fetchone() is not None:
                found.append(record)
    return tuple(found)


def table_layer(project: Any, record: Any, label: str, *, where: Where | None = None) -> StoredLayer:
    """La tabla del dato ``record`` (su ``locator`` en el GeoPackage del proyecto) para exportarla como está guardada (RF-028-22, RF-006-25): con el
    nombre de la tabla (el de la versión, ``des_pit_v01``), su tipo y su Z (``gpkg_geometry_columns``), sus columnas (menos ``fid`` y la geometría)
    y, por ``fid``, las filas con geometría (que cumplan ``where``, si se da) sin descodificarlas; con el identificador «<label>: <tabla>», la
    descripción de un entregable y el estilo con que QGIS la abre desde el proyecto (:func:`_table_style`; CE-028-07). Solo lee.
    ``GisError`` ``gis.dataset_file_missing`` si falta la tabla o no es una capa."""
    from ..core.gpkg.base import ColumnDef
    from .messages import GisError
    from .vector import StoredLayer

    table = str(record.locator)
    with project.read() as conn:
        geometry = _geometry(conn, table) if _table_exists(conn, table) else None
        if geometry is None:
            raise GisError("gis.dataset_file_missing", obj=f"{_OBJ} «{record.name}»", field=_FIELD_LOCATION, value=table, file=table,
                           name=str(record.name))
        column, kind, has_z = geometry
        columns = tuple(ColumnDef(str(name), str(sql_type).upper(), bool(not_null), default)
                        for _cid, name, sql_type, not_null, default, primary in conn.execute(f'PRAGMA table_info("{table}")')
                        if not primary and str(name).lower() != column.lower())
        selected = ", ".join(f'"{name}"' for name in (column, *(item.name for item in columns)))
        condition, values = _condition(column, where)
        rows = conn.execute(f'SELECT {selected} FROM "{table}" WHERE {condition} ORDER BY fid', values).fetchall()
        style = _table_style(conn, table, column, columns)
    return StoredLayer(table, kind, has_z, columns, tuple(bytes(row[0]) for row in rows),
                       {item.name: tuple(row[index + 1] for row in rows) for index, item in enumerate(columns)},
                       identifier=f"{label}: {table}", description=f"{label}: entregable de Geoblender", style=style)


def _table_style(conn: sqlite3.Connection, table: str, geometry: str, columns: Sequence[Any]) -> Any:
    """El estilo con que QGIS abre ``table`` desde el proyecto (CE-028-07; RF-028-22, RF-018-33), para que la capa exportada se vea igual: el que el
    proyecto le guarda por defecto en ``layer_styles`` (el de Geoblender o el que una persona guardó desde QGIS) o, si no lo tiene, el que Geoblender
    da a esa capa de versión (``core.constraints.styles.style_for``: las cortas, su línea de cielo, los ejes de pistas y la capa de entidades, con los
    campos de la tabla); ``None`` si no es ninguna de ellas. Solo lee."""
    from ..core.constraints import styles as constraint_styles
    from .styles import LayerStyle

    if _table_exists(conn, constraint_styles.STYLES_TABLE):
        found = conn.execute(f'SELECT "styleName", "styleQML", "description" FROM "{constraint_styles.STYLES_TABLE}" WHERE lower("f_table_name") = lower(?) '
                             'AND "useAsDefault" AND lower(coalesce("f_geometry_column", \'\')) IN (lower(?), \'\') ORDER BY "id" DESC LIMIT 1',
                             (table, geometry)).fetchone()
        if found is not None:
            try:
                return LayerStyle(str(found[0] or ""), str(found[1] or ""), str(found[2] or ""))
            except (TypeError, ValueError):
                pass  # un estilo que no es de QGIS 4.2 (sin nombre o sin QML): el de Geoblender
    layer = constraint_styles.version_layer(table)
    if layer is None:
        return None
    classes = None
    if layer is constraint_styles.VersionLayer.ROADS and any(item.name == "class_name" for item in columns):
        classes = tuple(str(value) for (value,) in conn.execute(f'SELECT DISTINCT "class_name" FROM "{table}" WHERE "class_name" IS NOT NULL ORDER BY 1'))
    found_row = constraint_styles.style_for(table, ("fid", *(item.name for item in columns)), classes)
    return LayerStyle(found_row.name, found_row.qml, found_row.description)
