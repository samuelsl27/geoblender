# SPDX-License-Identifier: GPL-3.0-or-later
"""Las tablas del plan del balance y su operación de proyecto ``res.edit_balance`` (spec 031, T04; HU-031-2, HU-031-3; RF-031-09, 15; plan 031 §5.1, §5.2.2, §5.2.3 y §2.1; ADR-0027, ADR-0035).

Un plan del balance (:class:`~reserves.balance_model.BalancePlan`) son **dos cosas**, como el plan de avances (:mod:`reserves.plan_store`, ``res.edit_plan``; la mecánica de la que esta es hermana) y la
columna de materiales (:mod:`reserves.materials`):

- su **estructura**, en cinco tablas de atributos del proyecto (no editables en QGIS): ``res_balplan`` (:data:`BALPLAN_TABLE`: una fila por plan, con su ``code`` inmutable, su ``name``, quién lo creó y
  cuándo), ``res_balplan_period`` (:data:`PERIOD_TABLE`: sus periodos, con la fuente de su estéril y su clase), ``res_balplan_open`` (:data:`OPEN_TABLE`: qué destino está abierto en qué periodo),
  ``res_balplan_adj`` (:data:`ADJ_TABLE`: los periodos que declaran excedentes y re-excavación) y ``res_balplan_use`` (:data:`USE_TABLE`: a qué periodo cuenta lo que coloca cada otra entidad de relleno).
  Cada periodo lleva su ``code`` inmutable (``[a-z][a-z0-9_]*``, D-18), su ``name`` y su ``position`` (su orden); las demás filas, su clave natural (el periodo y el destino; el periodo; la entidad) y su
  ``position``. **El código de un periodo no cambia nunca**: una edición actualiza, añade o borra cada fila por su clave, y una fila que se actualiza conserva su ``fid`` (y el plan, quién lo creó y cuándo);
- sus **valores** (los excedentes y la re-excavación de cada periodo que declara ajustes), que son **parámetros de versión** de ``reserves.params`` (``res.balance.{b}.adj.{p}.*``) con su tipo, su origen y su
  historial: se dan de alta como filas ``create`` y se cambian como ``change`` (con su motivo) en el ámbito de la :class:`Declaration` (una versión, RF-009-24, o el proyecto). **Nada tiene valor por defecto**
  (H-21): un valor sin declarar no se escribe, y uno que se vacía se deja vacío (``change`` a ``None``) para que el código de un periodo borrado y vuelto a crear no herede lo del anterior.

:func:`edit_balance` es la operación de proyecto :data:`~reserves.provenance.EDIT_BALANCE` (``res.edit_balance``; a mano: no se repite sola ni se reproduce, así que reproducirla es **leer lo guardado**):
**todo se mira antes de escribir** (el plan se valida con :meth:`~reserves.balance_model.BalancePlan.validate`: la estructura y el rango de cada valor; el nombre del plan no se repite; la edición cambia algo
y, si escribe valores, lleva su declaración) y **nada se registra** si algo no vale (ni siquiera una operación fallida); lo que falla dentro de la transacción (un origen en blanco, una versión que no se
edita) la deshace entera y deja la operación «fallida». **Los parámetros se escriben en la misma transacción que las tablas** y la operación no lee ningún parámetro (``begin_operation`` no recibe
``params=``: no crea la fila «sin confirmar» de ninguno). :func:`delete_balance` quita un plan (sus filas; sus parámetros quedan con su historial).

Importar este módulo no registra nada: ``bl`` registra las operaciones y las familias. **No importa nada de ``design``** (P-2, ADR-0035). Python puro (nivel 9).
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from ..core.content.builtin import GPKG_LAYER
from ..core.datasets.model import DatasetSpec, Store
from ..core.gpkg.base import set_column_titles
from ..core.params import ParameterStore
from ..core.provenance.operations import OperationProject, begin_operation
from .balance_model import BalancePlan, BalancePlanError
from .params import BALANCE_FAMILIES
from .plan_model import Problem
from .plan_store import Declaration, _exists, _reading, _Value, _write_value
from .provenance import EDIT_BALANCE, MODULE

__all__ = [
    "ADJ_TABLE",
    "BALPLAN_TABLE",
    "OPEN_TABLE",
    "PERIOD_TABLE",
    "ROLES",
    "TABLES",
    "USE_TABLE",
    "Declaration",
    "EditedBalance",
    "StoredBalance",
    "dataset_specs",
    "delete_balance",
    "edit_balance",
    "read_balance",
    "read_balances",
]

BALPLAN_TABLE = "res_balplan"
"""La tabla de los planes del balance del proyecto: una fila por plan, sin valores."""
PERIOD_TABLE = "res_balplan_period"
"""La tabla de los periodos de los planes del balance, con la fuente de su estéril."""
OPEN_TABLE = "res_balplan_open"
"""La tabla de los destinos abiertos en cada periodo."""
ADJ_TABLE = "res_balplan_adj"
"""La tabla de los periodos que declaran excedentes y re-excavación (los valores son parámetros)."""
USE_TABLE = "res_balplan_use"
"""La tabla de los usos: a qué periodo cuenta lo que coloca cada otra entidad de relleno."""
TABLES: tuple[str, ...] = (BALPLAN_TABLE, PERIOD_TABLE, OPEN_TABLE, ADJ_TABLE, USE_TABLE)
"""Las cinco tablas, en el orden en que se crean y se declaran como salida."""
ROLES: dict[str, str] = {BALPLAN_TABLE: "balplan", PERIOD_TABLE: "balplan_periods", OPEN_TABLE: "balplan_openings", ADJ_TABLE: "balplan_adjustments", USE_TABLE: "balplan_uses"}
"""El papel de cada tabla como salida de ``res.edit_balance`` (y como entrada de lo que la lee)."""

_IDENTIFIERS = {BALPLAN_TABLE: "Planes del balance de tierras", PERIOD_TABLE: "Periodos de los planes del balance", OPEN_TABLE: "Destinos abiertos de los planes del balance",
                ADJ_TABLE: "Periodos con ajustes de los planes del balance", USE_TABLE: "Usos de otras entidades de relleno de los planes del balance"}
_DDL = {
    BALPLAN_TABLE: """CREATE TABLE res_balplan (
  fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
  uid TEXT NOT NULL UNIQUE,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  created_by TEXT NOT NULL,
  created_at DATETIME NOT NULL
)""",
    PERIOD_TABLE: """CREATE TABLE res_balplan_period (
  fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
  plan TEXT NOT NULL,
  position INTEGER NOT NULL,
  code TEXT NOT NULL,
  name TEXT NOT NULL,
  source TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('units','advances')),
  UNIQUE (plan, code)
)""",
    OPEN_TABLE: """CREATE TABLE res_balplan_open (
  fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
  plan TEXT NOT NULL,
  position INTEGER NOT NULL,
  period TEXT NOT NULL,
  dump TEXT NOT NULL,
  UNIQUE (plan, period, dump)
)""",
    ADJ_TABLE: """CREATE TABLE res_balplan_adj (
  fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
  plan TEXT NOT NULL,
  position INTEGER NOT NULL,
  period TEXT NOT NULL,
  UNIQUE (plan, period)
)""",
    USE_TABLE: """CREATE TABLE res_balplan_use (
  fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
  plan TEXT NOT NULL,
  position INTEGER NOT NULL,
  entity TEXT NOT NULL,
  period TEXT NOT NULL,
  UNIQUE (plan, entity)
)""",
}
_TITLES = {
    BALPLAN_TABLE: {"uid": "Identificador", "code": "Código", "name": "Nombre", "created_by": "Creado por", "created_at": "Creado el"},
    PERIOD_TABLE: {"plan": "Plan", "position": "Orden", "code": "Código", "name": "Nombre", "source": "Fuente", "kind": "Clase de fuente"},
    OPEN_TABLE: {"plan": "Plan", "position": "Orden", "period": "Periodo", "dump": "Destino"},
    ADJ_TABLE: {"plan": "Plan", "position": "Orden", "period": "Periodo"},
    USE_TABLE: {"plan": "Plan", "position": "Orden", "entity": "Entidad", "period": "Periodo"},
}
_LAYOUT: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    PERIOD_TABLE: (("code",), ("name", "source", "kind")),
    OPEN_TABLE: (("period", "dump"), ()),
    ADJ_TABLE: (("period",), ()),
    USE_TABLE: (("entity",), ("period",)),
}
"""Las columnas de cada tabla de elementos tras ``plan``: su clave natural (por la que se actualiza, se añade o se borra una fila) y sus valores. Entre las dos va ``position``."""
_ELEMENT_TABLES = (PERIOD_TABLE, OPEN_TABLE, ADJ_TABLE, USE_TABLE)


def _columns(table: str) -> tuple[str, ...]:
    keys, values = _LAYOUT[table]
    return (*keys, "position", *values)


@dataclass(frozen=True, slots=True)
class StoredBalance:
    """Una fila de ``res_balplan``: ``code`` inmutable, ``name`` libre y único, quién la creó (``created_by``: usuario@equipo) y cuándo (``created_at``, UTC)."""

    fid: int
    uid: str
    code: str
    name: str
    created_by: str
    created_at: str


@dataclass(frozen=True, slots=True)
class EditedBalance:
    """Lo que dejó :func:`edit_balance` o :func:`delete_balance`: su ``operation_uid``, el ``plan`` guardado (``None`` si se borró), si el plan era nuevo (``created``) y las claves de los parámetros que se
    escribieron (``written``; con ``change`` o ``create``)."""

    operation_uid: str
    plan: BalancePlan | None
    created: bool
    written: tuple[str, ...]


# --- Leer ------------------------------------------------------------------------------------------------------------------------


def read_balances(conn: sqlite3.Connection) -> tuple[StoredBalance, ...]:
    """Los planes del balance del proyecto en el orden en que se crearon (ninguno si aún no hay tabla)."""
    if not _exists(conn, BALPLAN_TABLE):
        return ()
    return tuple(StoredBalance(*row) for row in conn.execute("SELECT fid, uid, code, name, created_by, created_at FROM res_balplan ORDER BY fid"))


def _structure(conn: sqlite3.Connection, code: str) -> tuple[list[tuple[str, str, str, str]], list[tuple[str, str]], list[str], list[tuple[str, str]]]:
    """La estructura guardada del plan ``code``: ``(periodos, aperturas, ajustes, usos)`` en su orden, como las pide ``BalancePlan.from_values``."""
    periods = [tuple(row) for row in conn.execute(f"SELECT code, name, source, kind FROM {PERIOD_TABLE} WHERE plan = ? ORDER BY position, fid", (code,))]
    openings = [tuple(row) for row in conn.execute(f"SELECT period, dump FROM {OPEN_TABLE} WHERE plan = ? ORDER BY position, fid", (code,))]
    adjustments = [row[0] for row in conn.execute(f"SELECT period FROM {ADJ_TABLE} WHERE plan = ? ORDER BY position, fid", (code,))]
    uses = [tuple(row) for row in conn.execute(f"SELECT entity, period FROM {USE_TABLE} WHERE plan = ? ORDER BY position, fid", (code,))]
    return periods, openings, adjustments, uses  # type: ignore[return-value]


def read_balance(project: OperationProject, code: str, *, version: str | None = None, conn: sqlite3.Connection | None = None) -> BalancePlan | None:
    """El plan del balance ``code`` guardado: su estructura (las tablas) y sus valores (los parámetros, **resueltos** versión → proyecto con ``version`` y los del proyecto sin ella; lo que ningún ámbito
    tiene, ``None``: sin declarar). ``None`` si no hay un plan con ese código. ``VersionError`` si la versión no existe. No valida el plan (:meth:`~reserves.balance_model.BalancePlan.validate`)."""
    with _reading(project, conn) as reading:
        found = next((item for item in read_balances(reading) if item.code == code), None)
        if found is None:
            return None
        periods, openings, adjustments, uses = _structure(reading, code)
        skeleton = BalancePlan.from_values(code, found.name, periods, openings, adjustments, uses, {})
        keys = list(skeleton.values())
        chain = ("version", "project") if version is not None else ("project",)
        resolved = ParameterStore(project).resolve_many(reading, keys, chain, version=version) if keys else {}  # type: ignore[arg-type]
    return BalancePlan.from_values(code, found.name, periods, openings, adjustments, uses, {key: item.value for key, item in resolved.items()})


def dataset_specs(tables: Sequence[str] = TABLES) -> tuple[DatasetSpec, ...]:
    """Los datos del proyecto de ``tables`` (las cinco por defecto): tablas de atributos de ``res`` en ``project.gpkg``, leídas con ``core.gpkg_layer@1`` y no editables en QGIS (los valores no están
    aquí: son parámetros)."""
    return tuple(DatasetSpec(table, MODULE, "table", Store.GPKG, table, reader=GPKG_LAYER.id, role=ROLES[table]) for table in tables)


# --- Lo que cambia -----------------------------------------------------------------------------------------------------------


def _rows(plan: BalancePlan) -> dict[str, list[tuple[Any, ...]]]:
    """Las filas de cada tabla de elementos del plan en el orden de :func:`_columns`: ``(clave…, posición, valores…)``."""
    return {
        PERIOD_TABLE: [(item.code, position, item.name, item.source, item.kind) for position, item in enumerate(plan.periods, start=1)],
        OPEN_TABLE: [(item.period, item.dump, position) for position, item in enumerate(plan.openings, start=1)],
        ADJ_TABLE: [(item.period, position) for position, item in enumerate(plan.adjustments, start=1)],
        USE_TABLE: [(item.entity, position, item.period) for position, item in enumerate(plan.uses, start=1)],
    }


@dataclass(frozen=True, slots=True)
class _TableChange:
    """Lo que cambia en una tabla de elementos del plan: las claves que se borran, las filas que se actualizan y las que se añaden."""

    deleted: tuple[tuple[Any, ...], ...]
    updated: tuple[tuple[Any, ...], ...]
    inserted: tuple[tuple[Any, ...], ...]

    def __bool__(self) -> bool:
        return bool(self.deleted or self.updated or self.inserted)


def _table_change(conn: sqlite3.Connection, table: str, plan: str, wanted: Sequence[tuple[Any, ...]]) -> _TableChange:
    """Lo que cambia en ``table`` para que el plan ``plan`` tenga las filas ``wanted`` (por su clave natural): sin escribir."""
    keys = len(_LAYOUT[table][0])
    stored = {tuple(row[:keys]): tuple(row) for row in conn.execute(f"SELECT {', '.join(_columns(table))} FROM {table} WHERE plan = ?", (plan,))} if _exists(conn, table) else {}
    kept = {tuple(row[:keys]) for row in wanted}
    return _TableChange(
        tuple(key for key in stored if key not in kept),
        tuple(row for row in wanted if tuple(row[:keys]) in stored and stored[tuple(row[:keys])] != tuple(row)),
        tuple(row for row in wanted if tuple(row[:keys]) not in stored),
    )


@dataclass(frozen=True, slots=True)
class _Changes:
    plan_row: str  # "new" | "renamed" | ""
    tables: dict[str, _TableChange]
    values: tuple[_Value, ...]

    def tables_changed(self) -> tuple[str, ...]:
        """Las tablas con algo que cambia, en su orden."""
        found = [BALPLAN_TABLE] if self.plan_row else []
        found.extend(table for table in _ELEMENT_TABLES if self.tables[table])
        return tuple(found)

    def empty(self) -> bool:
        return not self.plan_row and not any(self.tables.values()) and not self.values


def _template_allows_empty(key: str) -> bool:
    for family in BALANCE_FAMILIES:
        if family.match(key) is not None:
            return family.concrete(key).allow_empty
    raise KeyError(key)


def _changes(project: OperationProject, conn: sqlite3.Connection, plan: BalancePlan, declaration: Declaration | None) -> _Changes:
    """Lo que cambiaría guardar ``plan`` en el ámbito de ``declaration``: sin escribir nada."""
    stored = next((item for item in read_balances(conn) if item.code == plan.code), None)
    tables = {table: _table_change(conn, table, plan.code, wanted) for table, wanted in _rows(plan).items()}
    scope = None if declaration is None else declaration.version
    store = ParameterStore(project)  # type: ignore[arg-type]
    values: list[_Value] = []
    for key, value in plan.values().items():
        row = store.get(key, version=scope, conn=conn)
        if value is not None:
            if row is None:
                values.append(_Value(key, value, "create"))
            elif row.value != value:
                values.append(_Value(key, value, "change", row.value))
        elif row is not None and row.value is not None and _template_allows_empty(key):
            values.append(_Value(key, None, "change", row.value))
    return _Changes("new" if stored is None else ("renamed" if stored.name != plan.name else ""), tables, tuple(values))


def _check_name(conn: sqlite3.Connection, plan: BalancePlan) -> None:
    """El nombre del plan no es el de otro plan del balance del proyecto (sin distinguir mayúsculas): ``res.balplan_invalid`` con el problema."""
    for other in read_balances(conn):
        if other.code != plan.code and other.name.strip().casefold() == plan.name.strip().casefold():
            raise BalancePlanError(plan.shown, [Problem("res.plan_name_repeated", plan.code, {"value": plan.name.strip()})])


# --- Escribir ---------------------------------------------------------------------------------------------------------------


def _create_tables(conn: sqlite3.Connection) -> bool:
    """Crea las tablas que falten en la transacción de ``conn`` (como tablas de atributos de ``gpkg_contents``, con los títulos de sus columnas) y dice si creó alguna."""
    made = False
    for table in TABLES:
        if _exists(conn, table):
            continue
        conn.execute(_DDL[table])
        conn.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier, description) VALUES (?, 'attributes', ?, '')", (table, _IDENTIFIERS[table]))
        set_column_titles(conn, table, _TITLES[table])
        made = True
    return made


def _apply_rows(conn: sqlite3.Connection, table: str, plan: str, change: _TableChange) -> None:
    keys, values = _LAYOUT[table]
    where = " AND ".join(f"{name} = ?" for name in keys)
    for key in change.deleted:
        conn.execute(f"DELETE FROM {table} WHERE plan = ? AND {where}", (plan, *key))
    columns = _columns(table)
    sets = ", ".join(f"{name} = ?" for name in ("position", *values))
    for row in change.updated:
        conn.execute(f"UPDATE {table} SET {sets} WHERE plan = ? AND {where}", (*row[len(keys):], plan, *row[:len(keys)]))
    if change.inserted:
        names = ", ".join(("plan", *columns))
        marks = ", ".join("?" for _ in range(1 + len(columns)))
        conn.executemany(f"INSERT INTO {table} ({names}) VALUES ({marks})", [(plan, *row) for row in change.inserted])


def edit_balance(project: OperationProject, plan: BalancePlan, declaration: Declaration | None = None) -> EditedBalance:
    """Registra ``res.edit_balance``: guarda ``plan`` (:class:`~reserves.balance_model.BalancePlan`) en **una** transacción —las tablas y los parámetros— y devuelve lo que dejó. Un plan nuevo se da de
    alta con su código; uno que ya existe se actualiza **por la clave de cada elemento** (el código de un periodo no cambia): los elementos que ya no están se borran, los nuevos se añaden y el nombre, la
    fuente y el orden se actualizan; ``declaration`` dice con qué origen, decisor, motivo y tipo se escriben los valores (obligatoria si hay alguno que escribir) y en qué ámbito (el proyecto o una versión
    editable).

    Se mira todo antes de registrar nada: :class:`~reserves.balance_model.BalancePlanError` (estructura, nombre repetido), ``ParamError`` (un valor fuera de su rango, nombrando la clave y el rango),
    ``VersionError`` si la versión de la declaración no existe; :class:`ValueError` si la edición no cambia nada o escribe valores sin declaración (errores del programa). Lo que falla después (un origen en
    blanco, una versión que no se edita) lo deshace todo y deja la operación «fallida»."""
    if not isinstance(plan, BalancePlan):
        raise TypeError(f"se guarda un BalancePlan, no {plan!r}")
    if declaration is not None and not isinstance(declaration, Declaration):
        raise TypeError(f"la declaración es una Declaration, no {declaration!r}")
    plan.validate()
    with project.read() as conn:
        _check_name(conn, plan)
        changes = _changes(project, conn, plan, declaration)
    if changes.empty():
        raise ValueError(f"la edición del plan del balance «{plan.code}» no cambia nada")
    if changes.values and declaration is None:
        raise ValueError("escribir los valores de un plan del balance necesita su declaración: origen, decisor y motivo (Declaration)")
    settings = {
        "plan": plan.code, "name": plan.name, "periods": [item.code for item in plan.periods], "openings": [f"{item.period}/{item.dump}" for item in plan.openings],
        "adjustments": [item.period for item in plan.adjustments], "uses": [item.entity for item in plan.uses], "values": len(changes.values),
        "version": None if declaration is None else declaration.version,
    }
    handle = begin_operation(project, EDIT_BALANCE, settings=settings, executor="blender")
    try:
        with project.write_transaction() as conn:
            made = _create_tables(conn)
            if changes.plan_row == "new":
                conn.execute("INSERT INTO res_balplan (uid, code, name, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
                             (uuid.uuid4().hex, plan.code, plan.name, project.session.user_host, handle.started_at))
            elif changes.plan_row == "renamed":
                conn.execute("UPDATE res_balplan SET name = ? WHERE code = ?", (plan.name, plan.code))
            for table, change in changes.tables.items():
                _apply_rows(conn, table, plan.code, change)
            if changes.values:
                parameters = ParameterStore(project)  # type: ignore[arg-type]
                assert declaration is not None
                for item in changes.values:
                    _write_value(conn, parameters, item, declaration)
            handle.complete(conn, outputs=dataset_specs(TABLES if made else changes.tables_changed()),
                            message=(f"Plan del balance «{plan.name}»: {len(plan.periods)} periodos, {len(plan.openings)} aperturas, {len(plan.adjustments)} ajustes, "
                                     f"{len(plan.uses)} usos, {len(changes.values)} valores"))
    except Exception as error:
        handle.fail(str(error) or type(error).__name__)
        raise
    return EditedBalance(handle.uid, read_balance(project, plan.code, version=None if declaration is None else declaration.version), changes.plan_row == "new",
                         tuple(item.key for item in changes.values))


def delete_balance(project: OperationProject, code: str) -> EditedBalance:
    """Registra ``res.edit_balance`` que **borra** el plan del balance ``code``: sus filas de las cinco tablas, en una transacción. Sus parámetros no se tocan (un parámetro conserva su historial); lo que se
    calculó con él sigue como estaba, y lo que lo lee queda obsoleto por el grafo de la 008. :class:`ValueError` si no hay un plan con ese código."""
    with project.read() as conn:
        found = next((item for item in read_balances(conn) if item.code == code), None)
    if found is None:
        raise ValueError(f"el proyecto no tiene el plan del balance «{code}»")
    handle = begin_operation(project, EDIT_BALANCE, settings={"plan": code, "name": found.name, "deleted": True}, executor="blender")
    try:
        with project.write_transaction() as conn:
            for table in _ELEMENT_TABLES:
                conn.execute(f"DELETE FROM {table} WHERE plan = ?", (code,))
            conn.execute("DELETE FROM res_balplan WHERE code = ?", (code,))
            handle.complete(conn, outputs=dataset_specs(), message=f"Plan del balance «{found.name}»: borrado")
    except Exception as error:
        handle.fail(str(error) or type(error).__name__)
        raise
    return EditedBalance(handle.uid, None, False, ())
