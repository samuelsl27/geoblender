# SPDX-License-Identifier: GPL-3.0-or-later
"""Las tablas del plan de avances y su operación de proyecto ``res.edit_plan`` (spec 022, T04; HU-022-2; RF-022-08, 10; plan 022 §5.1, §5.2.2 y §2.1; ADR-0027).

Un plan de avances (:class:`~reserves.plan_model.Plan`) son **dos cosas**, como la columna de materiales (:mod:`reserves.materials`; la mecánica de ``res.edit_materials``) y las
rosetas de la 018 (``design.pit_rose``):

- su **estructura**, en cuatro tablas de atributos del proyecto (D-12, no editables en QGIS): ``res_plan`` (:data:`PLAN_TABLE`: una fila por plan, con su ``code`` inmutable, su
  ``name``, quién la creó y cuándo), ``res_plan_period`` (:data:`PERIOD_TABLE`: sus periodos), ``res_plan_front`` (:data:`FRONT_TABLE`: sus frentes, con su dominio, la lista de
  los nombres de sus fases en JSON) y ``res_plan_fill`` (:data:`FILL_TABLE`: sus rellenos y escombreras, con su clase, su periodo y su superficie por nombre). Cada elemento
  lleva su ``code`` inmutable (``[a-z][a-z0-9_]*``, D-18), su ``name`` y su ``position`` (su orden). **El código de una fila no cambia nunca**: una edición la actualiza, la
  añade o la borra por su código, y una fila que se actualiza conserva quién la creó y cuándo;
- sus **valores** (producción, duraciones, objetivos, repartos, azimuts…), que son **parámetros de versión** de ``reserves.params`` (``res.plan.{p}.…``) con su tipo, su origen y su
  historial: se dan de alta como filas ``create`` y se cambian como ``change`` (con su motivo) en el ámbito de la :class:`Declaration` (una versión, RF-009-24, o el proyecto).
  **Nada tiene valor por defecto** (D-5, D-6, D-7): un valor sin declarar no se escribe, y uno que se vacía y admite estar vacío se deja vacío (``change`` a ``None``) para que
  el código de un elemento borrado y vuelto a crear no herede lo del anterior.

:func:`edit_plan` es la operación de proyecto :data:`~reserves.provenance.EDIT_PLAN` (``res.edit_plan``; no se repite sola): **todo se mira antes de escribir** (el plan se valida
con :meth:`~reserves.plan_model.Plan.validate`: la estructura, el rango de cada valor, los dominios y los repartos; el nombre del plan no se repite; la edición cambia algo y,
si escribe valores, lleva su declaración) y **nada se registra** si algo no vale (ni siquiera una operación fallida); lo que falla dentro de la transacción (un origen en blanco,
una versión que no se edita) la deshace entera y deja la operación «fallida». **Los parámetros se escriben en la misma transacción que las tablas** y la operación
anota las tablas que cambian; no lee ningún parámetro (``begin_operation`` no recibe ``params=``: no crea la fila «sin confirmar» de ninguno, ver «Trampas»). :func:`delete_plan`
quita un plan (sus filas; sus parámetros quedan con su historial).

Importar este módulo no registra nada: ``bl`` registra las operaciones y las familias. Python puro (nivel 9).
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from ..core.content.builtin import GPKG_LAYER
from ..core.datasets.model import DatasetSpec, Store
from ..core.gpkg.base import set_column_titles
from ..core.params import ParameterStore
from ..core.provenance.operations import OperationProject, begin_operation
from .params import PLAN_FAMILIES
from .plan_model import Plan, PlanError, Problem
from .provenance import EDIT_PLAN, MODULE

__all__ = [
    "DECLARED_KINDS",
    "FILL_TABLE",
    "FRONT_TABLE",
    "PERIOD_TABLE",
    "PLAN_TABLE",
    "ROLES",
    "TABLES",
    "Declaration",
    "EditedPlan",
    "StoredPlan",
    "dataset_specs",
    "delete_plan",
    "edit_plan",
    "read_plan",
    "read_plans",
]

PLAN_TABLE = "res_plan"
"""La tabla de los planes del proyecto: una fila por plan, sin valores."""
PERIOD_TABLE = "res_plan_period"
"""La tabla de los periodos de los planes."""
FRONT_TABLE = "res_plan_front"
"""La tabla de los frentes de los planes, con su dominio."""
FILL_TABLE = "res_plan_fill"
"""La tabla de los rellenos y las escombreras de los planes."""
TABLES: tuple[str, ...] = (PLAN_TABLE, PERIOD_TABLE, FRONT_TABLE, FILL_TABLE)
"""Las cuatro tablas, en el orden en que se crean y se declaran como salida."""
ROLES: dict[str, str] = {PLAN_TABLE: "plan", PERIOD_TABLE: "plan_periods", FRONT_TABLE: "plan_fronts", FILL_TABLE: "plan_fills"}
"""El papel de cada tabla como salida de ``res.edit_plan`` (y como entrada de lo que la lee)."""
DECLARED_KINDS = ("ADOPTADO", "HIPÓTESIS")
"""Los tipos con que una persona declara los valores (D-4 a D-7: ADOPTADO con su fuente, o HIPÓTESIS)."""

_IDENTIFIERS = {PLAN_TABLE: "Planes de avances", PERIOD_TABLE: "Periodos de los planes de avances", FRONT_TABLE: "Frentes de los planes de avances",
                FILL_TABLE: "Rellenos y escombreras de los planes de avances"}
_DDL = {
    PLAN_TABLE: """CREATE TABLE res_plan (
  fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
  uid TEXT NOT NULL UNIQUE,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  created_by TEXT NOT NULL,
  created_at DATETIME NOT NULL
)""",
    PERIOD_TABLE: """CREATE TABLE res_plan_period (
  fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
  plan TEXT NOT NULL,
  position INTEGER NOT NULL,
  code TEXT NOT NULL,
  name TEXT NOT NULL,
  UNIQUE (plan, code)
)""",
    FRONT_TABLE: """CREATE TABLE res_plan_front (
  fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
  plan TEXT NOT NULL,
  position INTEGER NOT NULL,
  code TEXT NOT NULL,
  name TEXT NOT NULL,
  domain TEXT NOT NULL,
  UNIQUE (plan, code)
)""",
    FILL_TABLE: """CREATE TABLE res_plan_fill (
  fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
  plan TEXT NOT NULL,
  position INTEGER NOT NULL,
  code TEXT NOT NULL,
  name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('fill','dump')),
  period TEXT NOT NULL,
  surface TEXT NOT NULL,
  UNIQUE (plan, code)
)""",
}
_TITLES = {
    PLAN_TABLE: {"uid": "Identificador", "code": "Código", "name": "Nombre", "created_by": "Creado por", "created_at": "Creado el"},
    PERIOD_TABLE: {"plan": "Plan", "position": "Orden", "code": "Código", "name": "Nombre"},
    FRONT_TABLE: {"plan": "Plan", "position": "Orden", "code": "Código", "name": "Nombre", "domain": "Dominio"},
    FILL_TABLE: {"plan": "Plan", "position": "Orden", "code": "Código", "name": "Nombre", "kind": "Clase", "period": "Periodo", "surface": "Superficie"},
}
_COLUMNS = {PERIOD_TABLE: ("name",), FRONT_TABLE: ("name", "domain"), FILL_TABLE: ("name", "kind", "period", "surface")}
"""Las columnas de cada tabla de elementos tras ``plan``, ``position`` y ``code``."""


@dataclass(frozen=True, slots=True)
class StoredPlan:
    """Una fila de ``res_plan``: ``code`` inmutable, ``name`` libre y único, quién la creó (``created_by``: usuario@equipo) y cuándo (``created_at``, UTC)."""

    fid: int
    uid: str
    code: str
    name: str
    created_by: str
    created_at: str


@dataclass(frozen=True, slots=True)
class Declaration:
    """Lo que declara la persona de los valores que escribe (RF-008-01; D-4 a D-7, D-19: ningún valor por defecto): su origen (``source``: la fuente), quién lo decide
    (``decided_by``), por qué (``reason``) y su tipo (``kind``: ``ADOPTADO`` o ``HIPÓTESIS``). Con ``version`` (código o uid), los valores son los propios de esa versión
    (RF-009-24; la editable que se está trabajando) y no se escriben los del proyecto; sin ella, los del proyecto."""

    source: str
    decided_by: str
    reason: str
    source_kind: str = "person"
    kind: str = "ADOPTADO"
    version: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in DECLARED_KINDS:
            raise ValueError(f"un valor se declara {' o '.join(DECLARED_KINDS)}, no {self.kind!r}")


@dataclass(frozen=True, slots=True)
class EditedPlan:
    """Lo que dejó :func:`edit_plan` o :func:`delete_plan`: su ``operation_uid``, el ``plan`` guardado (``None`` si se borró), si el plan era nuevo (``created``) y las claves
    de los parámetros que se escribieron (``written``; con ``change`` o ``create``)."""

    operation_uid: str
    plan: Plan | None
    created: bool
    written: tuple[str, ...]


# --- Leer ------------------------------------------------------------------------------------------------------------------------


def _exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


def read_plans(conn: sqlite3.Connection) -> tuple[StoredPlan, ...]:
    """Los planes del proyecto en el orden en que se crearon (ninguno si aún no hay tabla)."""
    if not _exists(conn, PLAN_TABLE):
        return ()
    return tuple(StoredPlan(*row) for row in conn.execute("SELECT fid, uid, code, name, created_by, created_at FROM res_plan ORDER BY fid"))


def _structure(conn: sqlite3.Connection, code: str) -> tuple[list[tuple[str, str]], list[tuple[str, str, list[str]]], list[tuple[str, str, str, str, str]]]:
    """La estructura guardada del plan ``code``: ``(periodos, frentes, rellenos)`` en su orden, como las pide ``Plan.from_values``."""
    periods = [(row[0], row[1]) for row in conn.execute(f"SELECT code, name FROM {PERIOD_TABLE} WHERE plan = ? ORDER BY position, fid", (code,))]
    fronts = [(row[0], row[1], list(json.loads(row[2]))) for row in conn.execute(f"SELECT code, name, domain FROM {FRONT_TABLE} WHERE plan = ? ORDER BY position, fid", (code,))]
    fills = [tuple(row) for row in conn.execute(f"SELECT code, name, kind, period, surface FROM {FILL_TABLE} WHERE plan = ? ORDER BY position, fid", (code,))]
    return periods, fronts, fills  # type: ignore[return-value]


@contextmanager
def _reading(project: OperationProject, conn: sqlite3.Connection | None) -> Iterator[sqlite3.Connection]:
    if conn is not None:
        yield conn
    else:
        with project.read() as reading:
            yield reading


def read_plan(project: OperationProject, code: str, *, version: str | None = None, conn: sqlite3.Connection | None = None) -> Plan | None:
    """El plan ``code`` guardado: su estructura (las tablas) y sus valores (los parámetros, **resueltos** versión → proyecto con ``version`` y los del proyecto sin ella;
    lo que ningún ámbito tiene, ``None``: el valor por defecto es de :attr:`~reserves.plan_model.Plan.effective_magnitude` y sus hermanos). ``None`` si no hay un plan con
    ese código. ``VersionError`` si la versión no existe. No valida el plan (:meth:`~reserves.plan_model.Plan.validate`)."""
    with _reading(project, conn) as reading:
        found = next((item for item in read_plans(reading) if item.code == code), None)
        if found is None:
            return None
        periods, fronts, fills = _structure(reading, code)
        skeleton = Plan.from_values(code, found.name, periods, fronts, fills, {})
        keys = list(skeleton.values())
        chain = ("version", "project") if version is not None else ("project",)
        resolved = ParameterStore(project).resolve_many(reading, keys, chain, version=version)  # type: ignore[arg-type]
    return Plan.from_values(code, found.name, periods, fronts, fills, {key: item.value for key, item in resolved.items()})


def dataset_specs(tables: Sequence[str] = TABLES) -> tuple[DatasetSpec, ...]:
    """Los datos del proyecto de ``tables`` (las cuatro por defecto): tablas de atributos de ``res`` en ``project.gpkg``, leídas con ``core.gpkg_layer@1`` y no editables en
    QGIS (los valores no están aquí: son parámetros)."""
    return tuple(DatasetSpec(table, MODULE, "table", Store.GPKG, table, reader=GPKG_LAYER.id, role=ROLES[table]) for table in tables)


# --- Lo que cambia -----------------------------------------------------------------------------------------------------------


def _rows(plan: Plan) -> dict[str, list[tuple[Any, ...]]]:
    """Las filas de cada tabla de elementos del plan: ``(código, posición, *columnas)``."""
    return {
        PERIOD_TABLE: [(item.code, position, item.name) for position, item in enumerate(plan.periods, start=1)],
        FRONT_TABLE: [(item.code, position, item.name, json.dumps(list(item.domain), ensure_ascii=False))
                      for position, item in enumerate(plan.fronts, start=1)],
        FILL_TABLE: [(item.code, position, item.name, item.kind, item.period, item.surface) for position, item in enumerate(plan.fills, start=1)],
    }


@dataclass(frozen=True, slots=True)
class _TableChange:
    """Lo que cambia en una tabla de elementos del plan: los códigos que se borran, las filas que se actualizan y las que se añaden."""

    deleted: tuple[str, ...]
    updated: tuple[tuple[Any, ...], ...]
    inserted: tuple[tuple[Any, ...], ...]

    def __bool__(self) -> bool:
        return bool(self.deleted or self.updated or self.inserted)


def _table_change(conn: sqlite3.Connection, table: str, plan: str, wanted: Sequence[tuple[Any, ...]]) -> _TableChange:
    """Lo que cambia en ``table`` para que el plan ``plan`` tenga las filas ``wanted`` (por su código): sin escribir."""
    names = ", ".join(("code", "position", *_COLUMNS[table]))
    stored = {row[0]: tuple(row) for row in conn.execute(f"SELECT {names} FROM {table} WHERE plan = ?", (plan,))} if _exists(conn, table) else {}
    codes = {row[0] for row in wanted}
    return _TableChange(
        tuple(code for code in stored if code not in codes),
        tuple(row for row in wanted if row[0] in stored and stored[row[0]] != tuple(row)),
        tuple(row for row in wanted if row[0] not in stored),
    )


@dataclass(frozen=True, slots=True)
class _Value:
    key: str
    value: Any
    action: str  # create | change
    existing: Any = None


@dataclass(frozen=True, slots=True)
class _Changes:
    plan_row: str  # "new" | "renamed" | ""
    tables: dict[str, _TableChange]
    values: tuple[_Value, ...]

    def tables_changed(self) -> tuple[str, ...]:
        """Las tablas con algo que cambia, en su orden."""
        found = [PLAN_TABLE] if self.plan_row else []
        found.extend(table for table in (PERIOD_TABLE, FRONT_TABLE, FILL_TABLE) if self.tables[table])
        return tuple(found)

    def empty(self) -> bool:
        return not self.plan_row and not any(self.tables.values()) and not self.values


def _template_allows_empty(key: str) -> bool:
    for family in PLAN_FAMILIES:
        if family.match(key) is not None:
            return family.concrete(key).allow_empty
    raise KeyError(key)


def _changes(project: OperationProject, conn: sqlite3.Connection, plan: Plan, declaration: Declaration | None) -> _Changes:
    """Lo que cambiaría guardar ``plan`` en el ámbito de ``declaration``: sin escribir nada."""
    stored = next((item for item in read_plans(conn) if item.code == plan.code), None)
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


def _check_name(conn: sqlite3.Connection, plan: Plan) -> None:
    """El nombre del plan no es el de otro plan del proyecto (sin distinguir mayúsculas): ``res.plan_invalid`` con el problema."""
    for other in read_plans(conn):
        if other.code != plan.code and other.name.strip().casefold() == plan.name.strip().casefold():
            raise PlanError(plan.shown, [Problem("res.plan_name_repeated", plan.code, {"value": plan.name.strip()})])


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
    if change.deleted:
        conn.executemany(f"DELETE FROM {table} WHERE plan = ? AND code = ?", [(plan, code) for code in change.deleted])
    columns = _COLUMNS[table]
    for row in change.updated:
        sets = ", ".join(f"{name} = ?" for name in ("position", *columns))
        conn.execute(f"UPDATE {table} SET {sets} WHERE plan = ? AND code = ?", (*row[1:], plan, row[0]))
    if change.inserted:
        names = ", ".join(("plan", "code", "position", *columns))
        marks = ", ".join("?" for _ in range(3 + len(columns)))
        conn.executemany(f"INSERT INTO {table} ({names}) VALUES ({marks})", [(plan, row[0], *row[1:]) for row in change.inserted])


def _write_value(conn: sqlite3.Connection, store: ParameterStore, item: _Value, declared: Declaration) -> None:
    """Da de alta (``create``) o cambia (``change``, con el motivo de la declaración) el valor ``item`` en el ámbito de ``declared``."""
    by: dict[str, Any] = {"kind": declared.kind, "source": declared.source, "source_kind": declared.source_kind, "decided_by": declared.decided_by,
                          "reason": declared.reason, "version": declared.version}
    if item.action == "create":
        store.create(conn, item.key, item.value, **by)
    else:
        store.change(conn, item.key, value=item.value, **by)


def edit_plan(project: OperationProject, plan: Plan, declaration: Declaration | None = None) -> EditedPlan:
    """Registra ``res.edit_plan``: guarda ``plan`` (:class:`~reserves.plan_model.Plan`) en **una** transacción —las tablas y los parámetros— y devuelve lo que dejó. Un plan
    nuevo se da de alta con su código; uno que ya existe se actualiza **por el código de cada elemento** (el código no cambia): los elementos que ya no están se borran, los
    nuevos se añaden y el nombre y el orden se actualizan; ``declaration`` dice con qué origen, decisor, motivo y tipo se escriben los valores (obligatoria si hay alguno que
    escribir) y en qué ámbito (el proyecto o una versión editable).

    Se mira todo antes de registrar nada: :class:`~reserves.plan_model.PlanError` (estructura, nombre repetido), ``ParamError`` (un valor fuera de su rango, nombrando la
    clave y el rango), ``ResError`` ``res.advance_domains_overlap`` y ``res.advance_share_sum`` (nombrando los frentes y la fase, o el periodo y la suma);
    ``VersionError`` si la versión de la declaración no existe; :class:`ValueError` si la edición no cambia nada o escribe valores sin declaración (errores del programa).
    Lo que falla después (un origen en blanco, una versión que no se edita) lo deshace todo y deja la operación «fallida»."""
    if not isinstance(plan, Plan):
        raise TypeError(f"se guarda un Plan, no {plan!r}")
    if declaration is not None and not isinstance(declaration, Declaration):
        raise TypeError(f"la declaración es una Declaration, no {declaration!r}")
    plan.validate()
    with project.read() as conn:
        _check_name(conn, plan)
        changes = _changes(project, conn, plan, declaration)
    if changes.empty():
        raise ValueError(f"la edición del plan «{plan.code}» no cambia nada")
    if changes.values and declaration is None:
        raise ValueError("escribir los valores de un plan necesita su declaración: origen, decisor y motivo (Declaration)")
    settings = {
        "plan": plan.code, "name": plan.name, "periods": [item.code for item in plan.periods], "fronts": [item.code for item in plan.fronts],
        "fills": [item.code for item in plan.fills], "values": len(changes.values), "version": None if declaration is None else declaration.version,
    }
    handle = begin_operation(project, EDIT_PLAN, settings=settings, executor="blender")
    try:
        with project.write_transaction() as conn:
            made = _create_tables(conn)
            if changes.plan_row == "new":
                conn.execute("INSERT INTO res_plan (uid, code, name, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
                             (uuid.uuid4().hex, plan.code, plan.name, project.session.user_host, handle.started_at))
            elif changes.plan_row == "renamed":
                conn.execute("UPDATE res_plan SET name = ? WHERE code = ?", (plan.name, plan.code))
            for table, change in changes.tables.items():
                _apply_rows(conn, table, plan.code, change)
            if changes.values:
                store = ParameterStore(project)  # type: ignore[arg-type]
                assert declaration is not None
                for item in changes.values:
                    _write_value(conn, store, item, declaration)
            handle.complete(conn, outputs=dataset_specs(TABLES if made else changes.tables_changed()),
                            message=(f"Plan de avances «{plan.name}»: {len(plan.periods)} periodos, {len(plan.fronts)} frentes, {len(plan.fills)} rellenos, "
                                     f"{len(changes.values)} valores"))
    except Exception as error:
        handle.fail(str(error) or type(error).__name__)
        raise
    return EditedPlan(handle.uid, read_plan(project, plan.code, version=None if declaration is None else declaration.version),
                      changes.plan_row == "new", tuple(item.key for item in changes.values))


def delete_plan(project: OperationProject, code: str) -> EditedPlan:
    """Registra ``res.edit_plan`` que **borra** el plan ``code``: sus filas de las cuatro tablas, en una transacción. Sus parámetros no se tocan (un parámetro conserva su
    historial); lo que se calculó con él sigue como estaba, y lo que lo lee queda obsoleto por el grafo de la 008. :class:`ValueError` si no hay un plan con ese código."""
    with project.read() as conn:
        found = next((item for item in read_plans(conn) if item.code == code), None)
    if found is None:
        raise ValueError(f"el proyecto no tiene el plan de avances «{code}»")
    handle = begin_operation(project, EDIT_PLAN, settings={"plan": code, "name": found.name, "deleted": True}, executor="blender")
    try:
        with project.write_transaction() as conn:
            for table in (PERIOD_TABLE, FRONT_TABLE, FILL_TABLE):
                conn.execute(f"DELETE FROM {table} WHERE plan = ?", (code,))
            conn.execute("DELETE FROM res_plan WHERE code = ?", (code,))
            handle.complete(conn, outputs=dataset_specs(), message=f"Plan de avances «{found.name}»: borrado")
    except Exception as error:
        handle.fail(str(error) or type(error).__name__)
        raise
    return EditedPlan(handle.uid, None, False, ())
