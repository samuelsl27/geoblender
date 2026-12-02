# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar, calcular por pasos y crear el balance de tierras con proyecto (spec 031, T21; HU-031-2, HU-031-3; RF-031-09, 10, 15, 16, 19, 23; plan 031 §2.1, §5.2.3, §5.3.2 y §5.4 A8 a A11; ADR-0035; P-2, P-10).

El homólogo, para el balance (``res.balance``), de lo que ``reserves.advance_tonnage_op`` es a ``res.advance_tonnage`` y ``reserves.advance_store`` a ``res.advances``: **una operación de versión de ``res``
encadenada a la cubicación** (o al plan de avances) que **lee** lo que ya hay —el estéril in situ de cada periodo, la columna de materiales con sus K y porcentajes, las curvas de capacidad de los destinos y lo
que colocan las demás entidades de relleno— y deja la tabla larga ``res_bal_<código>_<vNN>`` con sus cifras ``res.bal_*``. **No llama a la geometría de ``design``** (P-2, ADR-0035): la capacidad de un destino es **un
dato** (su curva ``des_dcc_``, por el papel ``dump_capacity``) y de ``design`` solo se leen los nombres de las constantes de ``design.provenance`` (un guardián lo comprueba).

**Preparar** (:func:`prepare_balance`, :func:`prepare_balance_units`), **sin escribir nada** (RF-031-23): el plan del balance (``res.edit_balance``: los periodos, los destinos abiertos en cada uno, los ajustes y los
usos), validado entero antes de leer nada más; la columna de materiales y que tenga alguna unidad estéril; **de cada periodo, su estéril in situ por unidad** (una cubicación por unidades ``res_vol_<nombre>`` o el plan
de avances ``res_adv_<nombre>``: :func:`waste_volumes`, lo de papel estéril y las compuestas); **de cada destino abierto en algún periodo, su curva** (:func:`curve_capacity`: la capacidad máxima de una escombrera
exterior o la de cada periodo de un relleno de hueco; sin curva al día, ``res.balance_curve_missing``) y su prioridad; lo que colocan las demás entidades de relleno de la versión (las cifras de
:data:`~reserves.balance_terms.FILL_FIGURES`, por su entidad; ``des.fill_m3``, de un diseño con nombre y no de una entidad, **queda fuera**); y los K y porcentajes de la 011 **resueltos versión → proyecto** (nunca
uno propio, D-2). Lo que falta o no casa se rechaza con su causa y no se calcula nada (``res.balance_no_waste_unit``, ``…source_missing``, ``…no_periods``, ``…no_dumps``, ``…curve_missing``,
``…not_creatable``); un **K que falta no se rechaza**: el balance sale sin esponjado ni diferencia (RF-031-10).

**Calcular** (:func:`calculate_steps`, :func:`balance_calculate_steps`): los términos de A8, la colocación por prioridad con arrastre de A9, el K máximo de A10 y la tabla por periodo y acumulado con el aviso de A11
(``reserves.balance_terms``, ``reserves.balance_place``: **ni una línea de cálculo propia**), y sus filas (:func:`table_rows`) y cifras (:func:`balance_figure_specs`) **por periodo**, con progreso por paso. El resumen
(:meth:`BalanceOutcome.summary`) lleva el aviso de déficit **al calcular**, sin esperar al final. Nada se escribe hasta «Crear».

**Crear** (:func:`create_balance_steps`, :func:`create_balance`): en **una** transacción (``ResultWriter.deferred``) escribe los valores de los ajustes que aún no tenían fila (la trampa de §2.1 de los planes),
abre ``res.balance`` con sus entradas (:func:`balance_inputs`: las tablas del plan, la cubicación o el plan de avances de cada periodo, la columna, **cada curva por su papel** y la superficie de cada entidad de
relleno), sus parámetros (:func:`balance_params`: los K y porcentajes de lo estéril, los ajustes y la prioridad de cada destino; **ninguna densidad**: cambiarla no mueve el estéril) y sus ajustes
(:func:`balance_settings`: sin rutas; lo que colocan las demás entidades se anota como dato), instala la tabla ``res_bal_<código>`` y registra las cifras CALCULADO con el código del balance en su ámbito. El balance
se crea **una vez por versión** (``res.balance_code_taken``); lo leído tiene que ser lo que se calculó. Cerrar los pasos o fallar no deja **nada** (RF-031-23).

Python puro con numpy (nivel 9); sin ``design`` salvo las constantes de ``design.provenance``, sin ``bpy`` y sin escribir desde un worker.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import re
import sqlite3
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import LIVE_STATUSES, DatasetRecord
from ..core.errors import GeoblenderError
from ..core.params import PROJECT_SCOPE, VERSION_SCOPE, ParameterStore, ResolvedParam, definition
from ..core.gpkg.connection import GpkgConnection
from ..core.project.model import Progress
from ..core.provenance.figures import FigureSpec
from ..core.provenance.messages import ProvenanceError
from ..core.provenance.operations import Executor, OperationHandle, Use, begin_in_transaction, begin_operation
from ..core.provenance.recompute import RecomputeRequest
from ..core.units import UNITS, convert
from ..core.versions import store as versions_store
from ..core.versions.model import Version, VersionError
from ..core.versions.reproduce import FrozenInput, ReproduceRequest
from ..design.provenance import DUMP_CAPACITY_ROLE, DUMP_CAPACITY_TABLE, dataset_name as design_dataset_name
from ..gis.store import StoreProject
from . import balance_cycle, balance_plan_store
from . import provenance as declared
from .balance_model import (
    BalanceCode,
    BalanceFinding,
    BalanceJob,
    BalancePlan,
    BalanceRow,
    BalanceTable,
    DumpCapacity,
    DumpPlacement,
    HypothesisFinding,
    OtherFill,
    Period,
    PeriodVolumes,
    Terms,
    is_dump_code,
    is_entity_code,
)
from .balance_guard import closing_effect, is_hypothesis_key
from .balance_place import KMax, balance, max_admissible_k
from .balance_terms import FILL_FIGURES, TermsResult, assign_uses, terms
from .materials import Kind, MaterialColumn, Role, read_column
from .messages import Fixed, Named, ResError
from .params import BalanceParam, balance_key, percent_key, swell_key
from .store import ResultWriter, _current_column, _stale_datasets
from .table import Column
from .tonnage import ALL_DOMAINS
from .volumes import STEP_BUDGET_S, step_budget

__all__ = [
    "BALANCE_COLUMNS",
    "BALANCE_COLUMN_NAMES",
    "BALANCE_TITLES",
    "CREATE_STEPS",
    "BalanceCalculation",
    "BalanceOutcome",
    "BalanceRequest",
    "BalanceTableRow",
    "HypothesisChange",
    "PreparedBalance",
    "ProposedVolumes",
    "StoredBalance",
    "balance_calculate",
    "balance_calculate_steps",
    "balance_figure_specs",
    "balance_fill_role",
    "balance_inputs",
    "balance_k_params",
    "balance_params",
    "balance_settings",
    "balance_volumes_role",
    "calculate",
    "calculate_steps",
    "create_balance",
    "create_balance_steps",
    "curve_capacity",
    "dump_priority_key",
    "frozen_job",
    "frozen_steps",
    "hypotheses_of",
    "plan_sha256",
    "prepare_balance",
    "prepare_balance_units",
    "read_balance_rows",
    "recompute_balance",
    "recorded_values",
    "require_waste_unit",
    "settings_of",
    "table_rows",
    "volumes_of_table",
    "waste_volumes",
    "with_hypotheses",
]

_PHASE = "balance"
_TOTAL = 100
_TERMS_AT, _TABLE_AT, _ROWS_FROM, _ROWS_WIDTH = 8, 30, 35, 62
"""De la barra de «Calcular» (de 0 a 100): lo que ocupa cada tramo; las filas y las cifras de cada periodo ocupan el último, un paso por periodo."""
CREATE_STEPS = 4
"""Los pasos de :func:`create_balance_steps` **antes** de la transacción (preparar la tabla, comprobar lo leído, registrar): cerrar el generador en cualquiera no deja nada; el último es la transacción."""
_NAME = re.compile(r"[A-Za-z0-9_]+")
_NOTE_K = "res.balance_k_missing"
"""La nota de lo que no se puede dar porque falta el K de una unidad (RF-031-10)."""
_MAX_LISTED = 5
"""Cuántas unidades nombra el rechazo de una columna sin estéril."""

# --- La tabla larga (res_bal_) -----------------------------------------------------------------------------------------------------------------

BALANCE_COLUMNS: tuple[Column, ...] = (
    Column("period", "TEXT NOT NULL", "Periodo"),
    Column("cumulative", "INTEGER NOT NULL", "Acumulado hasta el periodo"),
    Column("dump", "TEXT", "Destino"),
    Column("unit", "TEXT", "Unidad"),
    Column("quantity", "TEXT NOT NULL", "Dato"),
    Column("value", "DOUBLE", "Valor"),
    Column("unit_code", "TEXT NOT NULL", "Unidad de medida"),
    Column("note", "TEXT", "Nota"),
)
"""Las columnas de ``res_bal_<código>_<vNN>`` (sin ``fid``), en su orden (plan 031 §5.2.3: «por periodo y acumulado, y por destino y unidad»): el código del periodo, si la fila es lo **acumulado hasta él**, el destino
(``DMP-001``) y la unidad (``u1``, ``capa.arcilla``) si la fila es de uno, el dato, su valor (``NULL`` con su nota si no se puede dar: «sin K»; **nunca NaN ni infinito**), su unidad de ``core.units`` y la nota
(códigos de ``reserves.messages`` separados por ``;``, como en la 011)."""
BALANCE_COLUMN_NAMES: tuple[str, ...] = tuple(column.name for column in BALANCE_COLUMNS)
BALANCE_TITLES: Mapping[str, str] = {column.name: column.title for column in BALANCE_COLUMNS}
"""Columna → título, para ``core.gpkg.base.set_column_titles``."""


@dataclass(frozen=True, slots=True)
class BalanceTableRow:
    """Una fila de la tabla larga del balance (véase :data:`BALANCE_COLUMNS`). Un valor que no es un real finito, una unidad que no es de ``core.units`` o un periodo en blanco son errores del programa
    (:class:`ValueError`)."""

    period: str
    cumulative: bool
    dump: str | None
    unit: str | None
    quantity: str
    value: float | None
    unit_code: str
    note: str | None = None

    def __post_init__(self) -> None:
        for what, text in (("el periodo", self.period), ("el dato", self.quantity)):
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{what} de una fila del balance es un texto con contenido, no {text!r}")
        if not isinstance(self.cumulative, bool):
            raise ValueError(f"«cumulative» de una fila del balance es verdadero o falso, no {self.cumulative!r}")
        for what, text in (("el destino", self.dump), ("la unidad", self.unit), ("la nota", self.note)):
            if text is not None and (not isinstance(text, str) or not text.strip()):
                raise ValueError(f"{what} de una fila del balance es un texto con contenido o ``None``, no {text!r}")
        if self.value is not None:
            if isinstance(self.value, bool) or not isinstance(self.value, (int, float)) or not math.isfinite(self.value):
                raise ValueError(f"el valor de «{self.quantity}» no es un número finito: {self.value!r} (no se escribe un NaN ni un infinito)")
            object.__setattr__(self, "value", float(self.value))
        if self.unit_code not in UNITS:
            raise ValueError(f"«{self.unit_code}» no es una unidad de core.units")

    def values(self) -> tuple[object, ...]:
        """Los valores en el orden de :data:`BALANCE_COLUMN_NAMES`."""
        return (self.period, int(self.cumulative), self.dump, self.unit, self.quantity, self.value, self.unit_code, self.note)

    @classmethod
    def from_values(cls, values: Sequence[Any]) -> BalanceTableRow:
        """La fila de unos valores en el orden de :data:`BALANCE_COLUMN_NAMES`."""
        period, cumulative, dump, unit, quantity, value, unit_code, note = values
        return cls(str(period), bool(cumulative), dump, unit, str(quantity), None if value is None else float(value), str(unit_code), note)


def read_balance_rows(conn: sqlite3.Connection, table: str) -> tuple[BalanceTableRow, ...]:
    """Las filas de la tabla ``table`` (``res_bal_<código>_<vNN>``), en su orden (``fid``). ``ValueError`` si no es un nombre de tabla."""
    if not isinstance(table, str) or _NAME.fullmatch(table) is None:
        raise ValueError(f"«{table}» no es un nombre de tabla")
    query = f'SELECT {", ".join(BALANCE_COLUMN_NAMES)} FROM "{table}" ORDER BY fid'
    return tuple(BalanceTableRow.from_values(values) for values in conn.execute(query))


# --- Lo que se lee: el estéril, las curvas ------------------------------------------------------------------------------------------------


def _not_creatable(balance_code: str, reason: str, *, field: str = "balance") -> ResError:
    return ResError(BalanceCode.NOT_CREATABLE.value, obj=f"Balance «{balance_code}»", field=field, value=reason, balance=balance_code)


def require_waste_unit(balance_code: str, column: MaterialColumn) -> None:
    """La columna ``column`` tiene al menos una unidad estéril (o una compuesta con algún componente estéril): ``res.balance_no_waste_unit`` si no, con las unidades que tiene; sin estéril no hay nada que colocar."""
    for unit in column.units:
        if unit.role == Role.WASTE or (unit.kind is Kind.COMPOUND and any(item.role == Role.WASTE for item in unit.components)):
            return
    names = [unit.shown for unit in column.units]
    shown = ", ".join(names[:_MAX_LISTED]) + ("…" if len(names) > _MAX_LISTED else "")
    raise ResError(BalanceCode.NO_WASTE_UNIT.value, obj=f"Balance «{balance_code}»", field="columna de materiales", value=shown or "sin unidades", balance=balance_code, column=shown or "sin unidades")


def waste_volumes(balance_code: str, source: str, entries: Iterable[tuple[str, float]], column: MaterialColumn) -> dict[str, float]:
    """El estéril in situ por unidad de una fuente (``source``: una cubicación por unidades o un periodo del plan de avances) a partir de ``entries`` (``(unidad, m³)``: la fila del total, de todos los dominios y
    rodajas, de cada unidad entera), **solo de las unidades estériles y de las compuestas** (que ``terms`` reparte por sus componentes), en el orden de la columna; lo útil no entra (§11 de la spec). Una unidad que
    ya no es de la columna se rechaza (``res.balance_not_creatable`` con la unidad y la fuente): la fuente se calculó con otra columna y no se supone nada."""
    order = {code: number for number, code in enumerate(column.codes)}
    found: dict[str, float] = {}
    for unit, volume in entries:
        if unit not in order:
            raise _not_creatable(balance_code, f"«{source}» tiene la unidad «{unit}», que ya no está en la columna de materiales: recalcúlela con la columna de hoy", field="fuente del periodo")
        if column.unit(unit).role == Role.USEFUL:
            continue
        found[unit] = math.fsum((found.get(unit, 0.0), float(volume)))
    return {unit: found[unit] for unit in sorted(found, key=order.__getitem__)}


def curve_capacity(balance_code: str, dump: str, name: str, priority: int, rows: Iterable[Sequence[Any]], periods: Sequence[str], *, names: Mapping[str, str] | None = None) -> DumpCapacity:
    """La capacidad del destino ``dump`` (su ``name`` y su ``priority``) que da su curva ``des_dcc_`` (``rows``: ``(level_m, volume_m3, area_m2, height_max_m, benches, period)`` en su orden; RF-031-04 y 18;
    **un dato**, P-2): la **máxima** de una escombrera exterior (el volumen de su último punto; 0 sin puntos) y, en un relleno de hueco (su curva lleva periodos), la **de cada periodo**, el volumen de su último
    punto, **al final del periodo** (H-7; antes de excavar, 0). ``periods`` son los periodos en que el plan abre el destino: un hueco sin la capacidad de uno de ellos se rechaza
    (``res.balance_not_creatable`` con el destino y el periodo, **por su nombre** si ``names`` lo da: UI-08, spec 031, T51)."""
    points = [tuple(item) for item in rows]
    if not any(str(item[5]) for item in points):
        return DumpCapacity(dump, name, priority, capacity_m3=float(points[-1][1]) if points else 0.0)
    by_period: dict[str, float] = {}
    for item in points:
        if str(item[5]):
            by_period[str(item[5])] = float(item[1])
    for period in periods:
        if period not in by_period:
            shown = (names or {}).get(period) or period
            raise _not_creatable(balance_code, f"el relleno de hueco «{name}» no tiene la capacidad del periodo «{shown}», en el que el plan lo abre: recalcule el destino con el apoyo de ese periodo", field="destino")
    return DumpCapacity(dump, name, priority, by_period=by_period)


# --- Lo que anota la operación -------------------------------------------------------------------------------------------------------------


def dump_priority_key(code: str) -> str:
    """La clave de la prioridad del destino ``code`` (``des.dump.dmp_001.priority``): la de ``design.params.entity_key``, escrita aquí porque ``reserves`` no importa ``design.params`` (P-2; una prueba las cruza).
    ``ValueError`` si no es el código de un destino."""
    if not is_dump_code(code):
        raise ValueError(f"«{code}» no es el código de un destino (DMP-001)")
    return f"des.dump.{code.lower().replace('-', '_')}.priority"


def balance_k_params(column: MaterialColumn) -> tuple[str, ...]:
    """Los parámetros de la 011 que mueven el estéril del balance (RF-031-12, D-2, P-12), en el orden de la columna: el K de cada unidad estéril y, de una compuesta, el K de sus componentes estériles y el
    porcentaje de **todos** (suman 100). **Ninguna densidad** ni el K de un útil: cambiarlos no mueve el estéril ni deja obsoleto el balance."""
    found: list[str] = []
    for unit in column.units:
        if unit.kind is not Kind.COMPOUND:
            if unit.role == Role.WASTE:
                found.append(swell_key(unit.code))
            continue
        for component in unit.components:
            if component.role == Role.WASTE:
                found.append(swell_key(unit.code, component.code))
            found.append(percent_key(unit.code, component.code))
    return tuple(found)


def balance_params(column: MaterialColumn, plan: BalancePlan) -> tuple[str, ...]:
    """Los parámetros que lee ``res.balance`` (RF-031-13): los K y porcentajes (:func:`balance_k_params`), los ajustes declarados del plan (``res.balance.{b}.adj.{p}.…``, también los declarados sin valor) y la
    prioridad de cada destino abierto (:func:`dump_priority_key`, en el orden en que se abren)."""
    return tuple(dict.fromkeys((*balance_k_params(column), *plan.values(), *(dump_priority_key(code) for code in plan.dumps))))


def _slug_of(family: str, source: str) -> str:
    prefix = declared.FAMILIES_BY_CODE[family].prefix
    return declared.dataset_name(family, source).removeprefix(prefix)


def balance_volumes_role(kind: str, source: str) -> str:
    """El papel de la fuente de un periodo entre las entradas: ``volumes_<nombre>`` de una cubicación por unidades (``units``) y ``advances_<nombre>`` de un plan de avances (``advances``), con el nombre de su dato
    (dos nombres que dan el mismo dato dan el mismo papel). ``ValueError`` si ``kind`` no es ninguno de los dos."""
    if kind == "units":
        return f"volumes_{_slug_of(declared.VOLUMES, source)}"
    if kind == "advances":
        return f"advances_{_slug_of(declared.ADVANCE_TABLE, source)}"
    raise ValueError(f"la fuente de un periodo es una cubicación por unidades (units) o un plan de avances (advances), no {kind!r}")


def balance_fill_role(entity: str) -> str:
    """El papel de la superficie de otra entidad de relleno entre las entradas: ``fill_<entidad>`` (``fill_plt_001``). ``ValueError`` si no es el código de una entidad."""
    if not is_entity_code(entity):
        raise ValueError(f"«{entity}» no es el código de una entidad (PLT-001)")
    return "fill_" + entity.lower().replace("-", "_")


def balance_inputs(*, plan_tables: Sequence[Use], volumes: Mapping[str, str], curves: Sequence[str], fills: Mapping[str, str]) -> tuple[Use, ...]:
    """Lo que consume ``res.balance`` (plan 031 §5.2.3; RF-031-13), en su orden, **cada dato con su papel**: las tablas del plan del balance (``plan_tables``, con sus papeles), la cubicación o el plan de avances de
    cada periodo (``volumes``: papel de :func:`balance_volumes_role` → nombre de su dato), **la curva de capacidad de cada destino por su papel** (``curves``: sus nombres; papel ``dump_capacity``), la superficie de cada
    entidad de relleno cuya cifra cuenta (``fills``: código → nombre de su dato; :func:`balance_fill_role`) y la columna de materiales. **No** los parámetros (``balance_params``): cambiar un K deja obsoleto el balance y no
    la operación de ningún destino."""
    found: list[Use] = [*plan_tables]
    found.extend(Use(dataset, role) for role, dataset in volumes.items())
    found.extend(Use(dataset, DUMP_CAPACITY_ROLE) for dataset in curves)
    found.extend(Use(dataset, balance_fill_role(entity)) for entity, dataset in fills.items())
    found.append(Use(declared.MATERIALS, declared.MATERIALS_ROLE))
    return tuple(found)


def balance_settings(*, code: str, name: str, sha256: Mapping[str, str], others: Sequence[Mapping[str, Any]], dumps: Mapping[str, str]) -> dict[str, Any]:
    """Los ajustes de ``res.balance`` (``gb_operation.settings``; JSON sin rutas): lo que la vuelve a pedir igual —el ``code`` inmutable del plan del balance y su ``name``—, el hash de contenido de lo leído
    (``sha256``: el plan y la columna), **lo que colocaban las demás entidades de relleno** (``others``: ``entity``, ``figure`` y ``volume_m3``, sin periodo; **son datos de la operación**, no cifras: salen de las
    de otras operaciones y la reproducción no las tiene) y el nombre de cada destino (``dumps``)."""
    return {"code": code, "name": name, "sha256": dict(sha256), "others": [dict(item) for item in others], "dumps": dict(dumps)}


def plan_sha256(plan: BalancePlan) -> str:
    """El hash de contenido del plan del balance (su estructura y sus valores): cambia con cualquier cosa que lo cambie y no con el orden en que se leyeron las filas de su tabla."""
    digest = hashlib.sha256()
    digest.update(repr((plan.code, plan.name, plan.periods, plan.openings, plan.adjustments, plan.uses)).encode("utf-8"))
    return digest.hexdigest()


def _column_sha256(column: MaterialColumn) -> str:
    return hashlib.sha256(repr(column).encode("utf-8")).hexdigest()


# --- Preparar ------------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BalanceRequest:
    """Lo que elige la persona al calcular el balance: el ``plan`` (el código inmutable de su plan del balance en ``res_balplan``)."""

    plan: str

    def __post_init__(self) -> None:
        if not isinstance(self.plan, str) or not self.plan.strip():
            raise ValueError(f"el plan de una petición del balance es un texto con contenido, no {self.plan!r}")


@dataclass(frozen=True, slots=True, eq=False)
class ProposedVolumes:
    """El estéril in situ de los avances de la 022 que se **proponen** (T39; RF-031-16; plan 031 §5.4 A11): lo que el balance leería de ``res_adv_<plan>`` **si ya estuvieran creados** —las cifras en memoria de
    «Calcular avances»—, para avisar de que un periodo no cabe **al proponerlos** y no solo al calcular el balance. ``source`` es el plan de avances (su código o su nombre: el mismo nombre de dato, como lo lee
    el balance) y ``by_period`` el periodo (su código) → ``(unidad, m³ in situ)`` de la fila del total de cada unidad. Solo se lee: no es una fuente que se registre ni se cree de ella."""

    source: str
    by_period: Mapping[str, tuple[tuple[str, float], ...]]

    def __post_init__(self) -> None:
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError(f"el plan de avances propuesto es un texto con contenido, no {self.source!r}")
        object.__setattr__(self, "source", self.source.strip())
        object.__setattr__(self, "by_period", MappingProxyType({str(code): tuple((str(unit), float(value)) for unit, value in entries) for code, entries in dict(self.by_period).items()}))

    def covers(self, period: Period) -> bool:
        """Si ``period`` del balance lee su estéril **de este plan de avances** (una fuente de avances con el mismo nombre de dato; una cubicación por unidades, otro plan o una fuente sin declarar, no)."""
        if not period.is_advances or not period.source:
            return False
        try:
            return _slug_of(declared.ADVANCE_TABLE, period.source) == _slug_of(declared.ADVANCE_TABLE, self.source)
        except GeoblenderError:  # un nombre sin letras ni cifras no da ningún dato: no es de este plan
            return False


@dataclass(frozen=True, slots=True, eq=False)
class PreparedBalance:
    """Lo que se lee y se comprueba antes de calcular el balance (:func:`prepare_balance_units`): la ``request``, la ``version``, el ``job`` (:class:`~reserves.balance_model.BalanceJob` completo: todo lo leído y nada
    del proyecto), las claves de los parámetros que lee la operación (``keys``) y todos los resueltos con su tipo (``values``: ``None`` si ningún ámbito la tiene), lo que consume (``inputs``), los hashes de
    contenido de lo leído (``sha256``) y el de cada dato (``seen``: nombre → hash en el registro, para que «Crear» vea que no cambió), los nombres de los destinos (``dumps``), lo que colocaban las demás entidades
    **sin periodo** (``fills``: ``entity``, ``figure``, ``volume_m3``) y lo que no es de un periodo."""

    request: BalanceRequest
    version: Version
    job: BalanceJob
    keys: tuple[str, ...]
    values: Mapping[str, ResolvedParam | None]
    inputs: tuple[Use, ...]
    sha256: Mapping[str, str]
    seen: Mapping[str, str]
    dumps: Mapping[str, str]
    fills: tuple[Mapping[str, Any], ...] = ()

    @property
    def plan(self) -> BalancePlan:
        """El plan del balance leído."""
        return self.job.plan

    @property
    def code(self) -> str:
        """El código del plan del balance (el del balance)."""
        return self.request.plan


def _require_writable(project: StoreProject) -> None:
    """Un proyecto en solo lectura no prepara lo que luego se crearía (``core.read_only``)."""
    if project.writable:
        return
    reason = "cerrado" if project.closed else str(project.status.message).removeprefix("Solo lectura: ")
    raise ProvenanceError("core.read_only", project=project.name, reason=reason)


def _live_record(conn: sqlite3.Connection, name: str, version: Version) -> DatasetRecord | None:
    """El dato vivo ``name`` **de la versión**, o ``None``."""
    found = dataset_registry.get(conn, name, version_uid=version.uid)
    return found if found is not None and found.name == name and found.live else None


def _table(name: str) -> str:
    if _NAME.fullmatch(name) is None:
        raise ValueError(f"«{name}» no es un nombre de tabla")
    return f'"{name}"'


def _source_missing(balance_code: str, period: Any, source: str) -> ResError:
    return ResError(BalanceCode.SOURCE_MISSING.value, obj=f"Balance «{balance_code}»", field="periodo", value=period.shown, balance=balance_code, period=period.shown, source=source)


def _read_volumes(conn: sqlite3.Connection, plan: BalancePlan, period: Any, version: Version, column: MaterialColumn
                  ) -> tuple[PeriodVolumes, str, DatasetRecord]:
    """El estéril in situ de ``period`` y el dato de donde sale (su papel y su registro): ``res_vol_<fuente>`` o ``res_adv_<fuente>`` (de los avances, solo las filas del periodo de código igual).
    ``res.balance_source_missing`` si no hay tal dato en la versión o no es por unidades."""
    source = period.source
    if not source:
        raise _source_missing(plan.code, period, "sin fuente")
    family = declared.ADVANCE_TABLE if period.is_advances else declared.VOLUMES
    try:
        name = declared.dataset_name(family, source)
    except Exception as error:  # un nombre sin letras ni cifras: gis.dataset_name_invalid
        raise _source_missing(plan.code, period, source) from error
    record = _live_record(conn, name, version)
    if record is None:
        raise _source_missing(plan.code, period, source)
    found = volumes_of_table(conn, plan, period, record.locator, column)
    return found, balance_volumes_role("advances" if period.is_advances else "units", source), record


def volumes_of_table(conn: sqlite3.Connection, plan: BalancePlan, period: Any, table: str, column: MaterialColumn) -> PeriodVolumes:
    """El estéril in situ de ``period`` en la tabla ``table`` (``res_vol_`` o ``res_adv_``, en ``conn``): lo que lee la preparación del proyecto y lo que lee la reproducción de lo congelado (**la misma
    lectura**, T22). ``res.balance_source_missing`` si la tabla no tiene filas por unidad (o, la de los avances, del periodo)."""
    source = period.source
    where = "domain = ? AND bench_z0 IS NULL AND bench_z1 IS NULL AND unit IS NOT NULL AND component IS NULL AND quantity = 'volume_m3' AND value IS NOT NULL"
    if period.is_advances:
        rows = conn.execute(f"SELECT unit, value FROM {_table(table)} WHERE advance = ? AND {where} ORDER BY fid", (period.code, ALL_DOMAINS)).fetchall()
        known = conn.execute(f"SELECT 1 FROM {_table(table)} WHERE advance = ? LIMIT 1", (period.code,)).fetchone()
        if known is None:
            raise _source_missing(plan.code, period, f"{source} (periodo {period.shown})")
    else:
        rows = conn.execute(f"SELECT unit, value FROM {_table(table)} WHERE {where} ORDER BY fid", (ALL_DOMAINS,)).fetchall()
        if conn.execute(f"SELECT 1 FROM {_table(table)} WHERE unit IS NOT NULL LIMIT 1").fetchone() is None:
            raise _source_missing(plan.code, period, source)
    units = waste_volumes(plan.code, source, ((str(unit), float(volume)) for unit, volume in rows), column)
    return PeriodVolumes(period.code, units)


_CURVE = "level_m, volume_m3, area_m2, height_max_m, benches, period"


def _read_curve(conn: sqlite3.Connection, plan: BalancePlan, code: str, priorities: Mapping[str, Any], version: Version, settling: str | None = None
                ) -> tuple[DumpCapacity, DatasetRecord]:
    """La capacidad del destino ``code`` de su curva ``des_dcc_`` **al día** (viva, no obsoleta y escrita por la operación del destino con el papel ``dump_capacity``) y su registro; ``res.balance_curve_missing``
    si no hay, y ``res.balance_not_creatable`` si el destino no tiene prioridad o la capacidad de un periodo en que el plan lo abre. Con ``settling`` (la operación del balance que se recalcula), una curva
    obsoleta **solo por el ciclo de ese balance** vale (:func:`~reserves.balance_cycle.settles_with`, T23b); una obsoleta por una causa ajena, no."""
    name = design_dataset_name(DUMP_CAPACITY_TABLE, code)
    record = _live_record(conn, name, version)
    shown = code
    if record is not None:
        row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (record.operation_uid,)).fetchone()
        settings = json.loads(row[0]) if row is not None and isinstance(row[0], str) else {}
        shown = str(settings.get("name") or code) if isinstance(settings, dict) else code
        role = conn.execute("SELECT role FROM gb_operation_io WHERE operation_uid = ? AND item_uid = ? AND direction = 'out'", (record.operation_uid, record.uid)).fetchone()
        stale = record.uid in _stale_datasets(conn, [record.uid])
        if stale and settling is not None and role is not None and role[0] == DUMP_CAPACITY_ROLE and balance_cycle.settles_with(conn, record.operation_uid, settling):
            stale = False
        if role is None or role[0] != DUMP_CAPACITY_ROLE or stale:
            record = None
    if record is None:
        raise ResError(BalanceCode.CURVE_MISSING.value, obj=f"Balance «{plan.code}»", field="destino", value=shown, balance=plan.code, dump=shown)
    priority = priorities.get(dump_priority_key(code))
    if priority is None or priority.value is None:
        raise _not_creatable(plan.code, f"el destino «{shown}» no tiene prioridad (1 se rellena primero): declárela en el destino", field="destino")
    opened = [period.code for period in plan.periods if code in plan.opened_in(period.code)]
    rows = conn.execute(f"SELECT {_CURVE} FROM {_table(record.locator)} ORDER BY fid").fetchall()
    return curve_capacity(plan.code, code, shown, int(priority.value), rows, opened, names={period.code: period.shown for period in plan.periods}), record


def _read_fills(conn: sqlite3.Connection, version: Version) -> list[tuple[str, str, float, str]]:
    """Lo que colocan las demás entidades de relleno de la versión (H-5, RF-031-09): de cada cifra de relleno de una **entidad** (:data:`~reserves.balance_terms.FILL_FIGURES`), la **vigente** (de una operación
    hecha y sin sustituir) de una entidad con su superficie viva (una descartada no cuenta), como ``(entidad, cifra, m³, dato de su superficie)``, en el orden de la lista cerrada y del código. ``des.fill_m3`` queda
    fuera: es de un diseño con nombre y no de una entidad con código."""
    keys = [item.key for item in FILL_FIGURES if item.by_entity]
    marks = ", ".join("?" for _ in keys)
    live = ", ".join("?" for _ in LIVE_STATUSES)
    found: dict[tuple[str, str], tuple[float, str]] = {}
    query = ("SELECT f.key, f.scope, f.value, f.operation_uid FROM gb_figure AS f JOIN gb_operation AS o ON o.uid = f.operation_uid JOIN gb_revision AS r ON r.uid = o.revision_uid "
             f"WHERE r.version_uid = ? AND o.status = 'done' AND o.superseded_by IS NULL AND f.key IN ({marks}) ORDER BY f.fid")
    for key, scope_json, value, operation in conn.execute(query, (version.uid, *keys)).fetchall():
        try:
            entity = json.loads(scope_json).get("entity")
        except ValueError:
            continue
        if not is_entity_code(entity) or value is None:
            continue
        surface = conn.execute("SELECT d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE io.operation_uid = ? AND io.direction = 'out' AND io.item_kind = 'dataset' "
                               f"AND io.role = 'entity_surface' AND d.status IN ({live})", (operation, *(str(status) for status in LIVE_STATUSES))).fetchone()
        if surface is not None:
            found[(entity, str(key))] = (float(value), str(surface[0]))
    order = {item.key: number for number, item in enumerate(FILL_FIGURES)}
    return [(entity, key, volume, surface) for (entity, key), (volume, surface) in sorted(found.items(), key=lambda item: (order[item[0][1]], item[0][0]))]


def _resolve(project: StoreProject, version: Version, keys: Sequence[str], conn: sqlite3.Connection) -> dict[str, ResolvedParam]:
    """Los valores de ``keys`` como los resolvería una operación que empezara ahora (versión → proyecto). **No crea ninguna fila.** Las claves que ningún ámbito tiene no salen."""
    if not keys:
        return {}
    return ParameterStore(project).resolve_many(conn, list(keys), (VERSION_SCOPE, PROJECT_SCOPE), version=version.uid)  # type: ignore[arg-type]


def prepare_balance(project: StoreProject, request: BalanceRequest, *, version: str | None, settling: str | None = None) -> PreparedBalance:
    """La preparación entera de :func:`prepare_balance_units` de una vez (sin ceder el hilo): la :class:`PreparedBalance`, con los mismos rechazos y sin escribir nada."""
    work = prepare_balance_units(project, request, version=version, settling=settling)
    while True:
        try:
            next(work)
        except StopIteration as stop:
            found: PreparedBalance = stop.value
            return found


def prepare_balance_units(project: StoreProject, request: BalanceRequest, *, version: str | None, settling: str | None = None, proposed: ProposedVolumes | None = None
                          ) -> Generator[None, None, PreparedBalance]:
    """Las unidades (cada ``yield``, una; ≤ 0,05 s: una consulta corta) de preparar el balance ``request`` en la versión ``version`` (uid o código) **sin escribir nada** (véase el módulo); lo que
    devuelve es la :class:`PreparedBalance`. Cerrarlas a mitad no deja nada. Rechazos (ninguno escribe): ``core.read_only``, ``core.version_not_editable`` (RF-009-21), ``res.balplan_invalid`` y
    ``core.param_*`` (un valor fuera de su rango) del plan, ``res.balance_not_creatable`` (el plan que no existe, una unidad que no es de la columna, un destino sin prioridad o con prioridad repetida, o un hueco sin
    la capacidad de un periodo), ``res.balance_no_periods``, ``res.balance_no_dumps``, ``res.materials_missing``, ``res.balance_no_waste_unit``, ``res.balance_source_missing``,
    ``res.balance_curve_missing`` y ``res.balance_other_fill_unknown``.

    ``settling`` (T23b; solo al **recalcular**: :func:`recompute_balance`) es el uid de la operación ``res.balance`` que se rehace: con él, la curva de un destino obsoleta **solo por el ciclo de ese balance**
    (el plan de la 022 declara los estados y el destino lee la excavación que escribe el plan) se acepta; al crear, siempre se exige una curva al día.

    ``proposed`` (T39; RF-031-16): los avances de la 022 **que se proponen** (:class:`ProposedVolumes`): el estéril de los periodos que leen **ese plan de avances** sale de ellos y no de ``res_adv_`` (que aún
    no está o tiene las cifras de antes); un periodo del balance que los avances propuestos no tienen se rechaza como una fuente que falta. Lo preparado así **sirve para avisar, no para crear**: sus
    entradas no nombran el dato que aún no existe."""
    if not isinstance(request, BalanceRequest):
        raise TypeError(f"se prepara una BalanceRequest, no {request!r}")
    _require_writable(project)
    with project.read() as conn:
        if version is None or not str(version).strip():
            raise VersionError("core.version_required", field="versión activa", value=version, op_type=declared.BALANCE)
        found = versions_store.require_editable(conn, str(version))
    yield
    plan = balance_plan_store.read_balance(project, request.plan, version=found.uid)
    if plan is None:
        raise _not_creatable(request.plan, f"el proyecto no tiene el plan del balance «{request.plan}»: créelo en el gestor de rellenos", field="plan")
    plan.validate()
    if not plan.periods:
        raise ResError(BalanceCode.NO_PERIODS.value, obj=f"Balance «{plan.shown}»", field="periodos", value=0, balance=plan.shown)
    if not plan.dumps:
        raise ResError(BalanceCode.NO_DUMPS.value, obj=f"Balance «{plan.shown}»", field="destinos", value=0, balance=plan.shown)
    column = _current_column(project)
    require_waste_unit(plan.shown, column)
    yield
    seen: dict[str, str] = {}
    sources: dict[str, str] = {}
    volumes: list[PeriodVolumes] = []
    for period in plan.periods:
        if proposed is not None and proposed.covers(period):
            if period.code not in proposed.by_period:
                raise _source_missing(plan.code, period, f"{period.source} (periodo {period.shown})")
            volumes.append(PeriodVolumes(period.code, waste_volumes(plan.code, period.source, proposed.by_period[period.code], column)))
            yield
            continue
        with project.read() as conn:
            item, role, record = _read_volumes(conn, plan, period, found, column)
        volumes.append(item)
        sources[role] = record.name
        seen[record.name] = record.content_sha256
        yield
    k_keys = balance_k_params(column)
    keys = balance_params(column, plan)
    with project.read() as conn:
        resolved = _resolve(project, found, keys, conn)
        tables = tuple(Use(table, balance_plan_store.ROLES[table]) for table in balance_plan_store.TABLES if dataset_registry.get(conn, table) is not None)
        for name in (*(table.item for table in tables), declared.MATERIALS):
            record = dataset_registry.get(conn, name)
            if record is not None:
                seen[record.name] = record.content_sha256
    yield
    capacities: list[DumpCapacity] = []
    curves: list[str] = []
    for code in plan.dumps:
        with project.read() as conn:
            capacity, record = _read_curve(conn, plan, code, resolved, found, settling)
        capacities.append(capacity)
        curves.append(record.name)
        seen[record.name] = record.content_sha256
        yield
    seen_priorities: dict[int, str] = {}
    for item in capacities:
        if item.priority in seen_priorities:
            raise _not_creatable(plan.code, f"los destinos «{seen_priorities[item.priority]}» y «{item.name}» tienen la misma prioridad ({item.priority}) y no hay regla de empate", field="destino")
        seen_priorities[item.priority] = item.name
    with project.read() as conn:
        fills = _read_fills(conn, found)
    yield
    raw = tuple(OtherFill(entity, volume, "", key) for entity, key, volume, _surface in fills)
    others = assign_uses(plan.shown, raw, plan.uses)
    params = {key: resolved[key] for key in k_keys if key in resolved}
    origin = {key: item.scope for key, item in params.items() if item.scope in ("version", "project")}
    job = BalanceJob(plan, tuple(volumes), column, params, origin, others, tuple(capacities))
    surfaces = {entity: surface for entity, _key, _volume, surface in fills}
    inputs = balance_inputs(plan_tables=tables, volumes=sources, curves=curves, fills=surfaces)
    names = {item.dump: item.name for item in capacities}
    return PreparedBalance(request, found, job, keys, {key: resolved.get(key) for key in keys}, inputs, {"plan": plan_sha256(plan), "column": _column_sha256(column)}, seen, names,
                           tuple({"entity": entity, "figure": key, "volume_m3": volume} for entity, key, volume, _surface in fills))


# --- Calcular ------------------------------------------------------------------------------------------------------------------------------

_K_DEPENDENT = ("placed_m3", "free_m3", "diff_m3", "deficit_m3", "slack_m3", "slack_pct", "kmax")
"""Los datos de una fila del periodo que dependen de que **todas** las unidades tengan K (sin él, vacíos con su nota): el esponjado de un periodo solo falta donde falta el K de una de sus unidades."""
_PERIOD_QUANTITIES: tuple[tuple[str, str, str], ...] = (
    ("waste_insitu_m3", "insitu_m3", "m3"), ("swollen_m3", "swollen_m3", "m3"), ("surplus_m3", "surplus_m3", "m3"), ("reexcavation_m3", "reexcavation_m3", "m3"),
    ("other_fill_m3", "other_fill_m3", "m3"), ("placed_m3", "placed_m3", "m3"), ("free_m3", "free_m3", "m3"), ("diff_m3", "diff_m3", "m3"), ("deficit_m3", "deficit_m3", "m3"),
    ("slack_m3", "slack_m3", "m3"), ("slack_pct", "slack_pct", "%"), ("kmax", "kmax", "-"))
"""Los datos de una fila del periodo (o acumulada) de la tabla: ``(dato, campo de BalanceRow, unidad)``, en su orden; son los de ``res.bal_*`` (sin lo colocado por destino ni lo cerrado sin usar)."""
_FIGURE_OF = {"waste_insitu_m3": "res.bal_waste_insitu_m3", "swollen_m3": "res.bal_swollen_m3", "surplus_m3": "res.bal_surplus_m3", "reexcavation_m3": "res.bal_reexcavation_m3",
              "other_fill_m3": "res.bal_other_fill_m3", "free_m3": "res.bal_free_m3", "diff_m3": "res.bal_diff_m3", "deficit_m3": "res.bal_deficit_m3", "slack_m3": "res.bal_slack_m3",
              "slack_pct": "res.bal_slack_pct", "kmax": "res.bal_kmax"}


class _Builder:
    """Las filas y las cifras de cada periodo de una tabla del balance, de una en una (un paso por periodo)."""

    def __init__(self, code: str, periods: Sequence[str], term_result: TermsResult, table: BalanceTable) -> None:
        self.code = code
        self.periods = tuple(periods)
        self.terms = term_result.terms
        self.table = table
        self.complete = bool(table.rows) and all(item.swollen_m3 is not None for item in table.rows)
        order = {period: number for number, period in enumerate(self.periods)}
        self.by_dump: dict[str, dict[str, DumpPlacement]] = {}
        self.priority: dict[str, int] = {}
        for item in table.placements:
            self.by_dump.setdefault(item.dump, {})[item.period] = item
            self.priority[item.dump] = item.priority
        self.dumps = sorted(self.by_dump, key=lambda dump: (self.priority[dump], dump))
        self.first = {dump: min(order[period] for period in found) for dump, found in self.by_dump.items()}
        self.stranded: dict[str, float] = {}
        for item in table.stranded:
            self.stranded[item.period] = self.stranded.get(item.period, 0.0) + item.volume_m3
        self.order = order

    def known(self, dump: str, index: int) -> DumpPlacement | None:
        """La colocación del destino ``dump`` en el periodo de índice ``index`` y, si no está abierto en él, **la última conocida** (su capacidad y su libre al final); ``None`` antes de abrirse."""
        if index < self.first[dump]:
            return None
        found = self.by_dump[dump]
        last: DumpPlacement | None = None
        for position in range(index + 1):
            item = found.get(self.periods[position])
            if item is not None:
                last = item
        return last

    def _row(self, row: BalanceRow, quantity: str, field: str, unit: str) -> BalanceTableRow | None:
        value = getattr(row, field)
        if not self.complete and quantity in _K_DEPENDENT:
            return BalanceTableRow(row.period, row.cumulative, None, None, quantity, None, unit, _NOTE_K)
        if value is None:
            note = _NOTE_K if quantity == "swollen_m3" else None
            return BalanceTableRow(row.period, row.cumulative, None, None, quantity, None, unit, note) if note else None
        return BalanceTableRow(row.period, row.cumulative, None, None, quantity, value, unit)

    def rows(self, index: int) -> tuple[BalanceTableRow, ...]:
        """Las filas del periodo de índice ``index``: lo suyo, sus unidades, sus destinos, lo cerrado sin usar y, al final, lo acumulado hasta él."""
        period = self.periods[index]
        row, upto = self.table.row(period), self.table.row(period, cumulative=True)
        found: list[BalanceTableRow] = []
        for quantity, field, unit in _PERIOD_QUANTITIES:
            item = self._row(row, quantity, field, unit)
            if item is not None:
                found.append(item)
        for term in self.terms.period(period).units:
            found.append(BalanceTableRow(period, False, None, term.unit, "insitu_m3", term.insitu_m3, "m3"))
            if term.k is not None:
                found.append(BalanceTableRow(period, False, None, term.unit, "k", term.k, "-"))
            found.append(BalanceTableRow(period, False, None, term.unit, "swollen_m3", term.swollen_m3, "m3", _NOTE_K if term.swollen_m3 is None else None))
        for dump in self.dumps:
            item = self.known(dump, index)
            if item is None:
                continue
            open_now = self.by_dump[dump].get(period) is not None  # un destino ya cerrado conserva su última capacidad y libre conocidas
            placed = item.placed_m3 if open_now else 0.0
            free_before = item.free_before_m3 if open_now else item.free_after_m3
            for quantity, value, unit in (("capacity_m3", item.capacity_m3, "m3"), ("free_before_m3", free_before, "m3"), ("placed_m3", placed, "m3"),
                                          ("free_after_m3", item.free_after_m3, "m3"), ("cumulative_m3", item.cumulative_m3, "m3"), ("priority", float(item.priority), "-")):
                found.append(BalanceTableRow(period, False, dump, None, quantity, value, unit))
        for stranded in self.table.stranded:
            if stranded.period == period:
                found.append(BalanceTableRow(period, False, stranded.dump, None, "stranded_m3", stranded.volume_m3, "m3"))
        for quantity, field, unit in _PERIOD_QUANTITIES:
            item = self._row(upto, quantity, field, unit)
            if item is not None:
                found.append(item)
        return tuple(found)

    def _values(self, row: BalanceRow, stranded: float | None) -> dict[str, float | None]:
        values: dict[str, float | None] = {}
        for quantity, figure in _FIGURE_OF.items():
            field = next(field for name, field, _unit in _PERIOD_QUANTITIES if name == quantity)
            value = getattr(row, field)
            values[figure] = None if (not self.complete and quantity in _K_DEPENDENT) else value
        values["res.bal_stranded_m3"] = stranded
        return values

    def figures(self, index: int) -> tuple[FigureSpec, ...]:
        """Las cifras ``res.bal_*`` del periodo de índice ``index`` y de lo acumulado hasta él, con el código del balance en su ámbito; las que no existen (sin K, sin destino cerrado) no se registran."""
        period = self.periods[index]
        row, upto = self.table.row(period), self.table.row(period, cumulative=True)
        here = self.stranded.get(period)
        so_far = [self.stranded[item] for item in self.periods[: index + 1] if item in self.stranded]
        found = [*declared.balance_figures(self.code, self._values(row, here), period=period), *declared.balance_figures(self.code, self._values(upto, math.fsum(so_far) if so_far else None), until=period)]
        if self.complete:
            now, total = {}, {}
            for dump in self.dumps:
                item = self.known(dump, index)
                if item is None:
                    continue
                if self.by_dump[dump].get(period) is not None:
                    now[dump] = item.placed_m3
                total[dump] = item.cumulative_m3
            found.extend(declared.balance_placed_figures(self.code, now, period=period))
            found.extend(declared.balance_placed_figures(self.code, total, until=period))
        return tuple(found)


def table_rows(job: BalanceJob, term_result: TermsResult, table: BalanceTable) -> tuple[BalanceTableRow, ...]:
    """Las filas de ``res_bal_`` de ``table`` (RF-031-09, 19), por periodo y en su orden: de cada periodo, lo suyo (el estéril in situ, el esponjado, los excedentes, la re-excavación, lo que colocan las demás entidades,
    lo colocado, la capacidad libre, la diferencia, el déficit, la holgura y el K máximo), **cada unidad** con su volumen, su K y su esponjado, **cada destino** abierto o ya conocido (su capacidad, la libre antes y
    después, lo colocado, lo acumulado y su prioridad: de uno **ya cerrado**, su última capacidad y libre conocidas), la capacidad cerrada sin usar y lo acumulado hasta el periodo. **Sin K** de una unidad, el esponjado
    de ese periodo y lo que depende de él (lo colocado, la libre, la diferencia, el déficit, la holgura y el K máximo) van **vacíos con su nota** (RF-031-10): nunca se supone un K."""
    builder = _Builder(job.plan.code, [item.code for item in job.plan.periods], term_result, table)
    return tuple(row for index in range(len(builder.periods)) for row in builder.rows(index))


def balance_figure_specs(code: str, table: BalanceTable, periods: Sequence[str]) -> tuple[FigureSpec, ...]:
    """Las cifras ``res.bal_*`` de ``table`` (RF-031-19; CALCULADO) de cada periodo de ``periods`` y de lo acumulado hasta él (``until``), y lo colocado por destino, **todas con el código del balance en su ámbito**
    (sin él dos balances con el mismo nombre se pisarían al congelar). Lo que no es una cifra no se registra (sin K, el esponjado y lo que depende de él; sin destino cerrado, lo cerrado sin usar).
    ``ValueError`` si ``code`` no es ``[a-z][a-z0-9_]*``."""
    declared.balance_figure_scope(code)
    if not periods:
        return ()
    found = _Builder(code, periods, TermsResult(Terms(())), table)
    return tuple(figure for index in range(len(found.periods)) for figure in found.figures(index))


@dataclass(frozen=True, slots=True, eq=False)
class HypothesisChange:
    """Un cambio de un K o de un porcentaje que cierra o abre el balance al recalcularlo (RF-031-14; A12 (A); T22): el ``finding`` de :func:`~reserves.balance_guard.closing_effect` (el parámetro **por su
    nombre**, el valor anterior, el nuevo y el efecto en m³) y lo que de ese cambio guarda el historial de la 008, que el guardián no lee: su ``kind`` (``MEDIDO``, ``ADOPTADO``, ``HIPÓTESIS``…), su ``reason``
    (``None`` solo si se confirmó sin motivo) y quién lo decidió (``decided_by``)."""

    finding: HypothesisFinding
    kind: str
    reason: str | None
    decided_by: str

    def text(self, language: str = "es") -> str:
        """El motivo y el tipo del cambio, en ``language``: lo que acompaña al aviso en el resumen (el aviso lo dice el catálogo)."""
        name = self.finding.parameter.shown(language) if isinstance(self.finding.parameter, Named) else str(self.finding.parameter)
        who = f"{self.kind}, {self.decided_by}" if self.decided_by else self.kind
        if language == "en":
            return f"Reason for the change of «{name}»: {self.reason} ({who})." if self.reason else f"The change of «{name}» has no reason recorded ({who})."
        return f"Motivo del cambio de «{name}»: {self.reason} ({who})." if self.reason else f"El cambio de «{name}» consta sin motivo anotado ({who})."


@dataclass(frozen=True, slots=True, eq=False)
class BalanceOutcome:
    """Lo que da :func:`calculate_steps`: los términos (``terms``: :class:`~reserves.balance_terms.TermsResult`), la ``table`` (:class:`~reserves.balance_model.BalanceTable`), los ``findings`` (los avisos y notas de los
    términos y de la tabla: **nunca impiden crear**), las ``rows`` de ``res_bal_`` y las ``figures`` ``res.bal_*``, con el ``code`` y el ``name`` del plan y el nombre de cada periodo y destino. Al recalcular,
    ``hypotheses`` trae los cambios de K o de porcentaje que cierran o abren el balance (:func:`with_hypotheses`: su aviso va **el primero** de ``findings``)."""

    code: str
    name: str
    terms: TermsResult
    table: BalanceTable
    findings: tuple[BalanceFinding, ...]
    rows: tuple[BalanceTableRow, ...]
    figures: tuple[FigureSpec, ...]
    periods: Mapping[str, str]
    dumps: int
    hypotheses: tuple[HypothesisChange, ...] = ()

    def head(self, language: str = "es") -> str:
        """La cabecera del resumen (T31): el balance, sus periodos y destinos, el estéril esponjado y lo colocado **hasta el último periodo**, sin los avisos (que el diálogo da uno a uno, cada uno con su periodo)."""
        spanish = language != "en"
        last = self.table.rows[-1] if self.table.rows else None

        def shown(value: float) -> str:
            return Fixed(value, 0).shown(language)

        head = (f"Balance «{self.name}»: {len(self.periods)} periodos y {self.dumps} destinos" if spanish
                else f"Balance «{self.name}»: {len(self.periods)} periods and {self.dumps} dumps")
        if last is None or last.swollen_m3 is None:
            head += ("; sin esponjado ni diferencia (falta algún K)." if spanish else "; without swollen waste or difference (a K is missing).")
        else:
            head += (f"; estéril esponjado {shown(last.swollen_m3)} m³, colocado {shown(last.placed_m3)} m³." if spanish
                     else f"; swollen waste {shown(last.swollen_m3)} m³, placed {shown(last.placed_m3)} m³.")
        return head

    def summary(self, language: str = "es") -> str:
        """El resumen que enseña «Calcular» (sin escribir nada) y el mensaje de la operación, en ``language``: el balance, sus periodos y destinos, el estéril esponjado y lo colocado **y los avisos** (el de que un
        periodo no cabe sale **aquí**, al calcular, con el periodo, el déficit y el K máximo, sin esperar al final del plan)."""
        warnings = [item.text(language) for item in self.findings if item.severity == "warning"]
        return " ".join([self.head(language), *warnings, *(item.text(language) for item in self.hypotheses)])


def calculate_steps(job: BalanceJob, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de calcular el balance de ``job`` (véase el módulo; **sin proyecto**, para probarlo y para reproducirlo): los términos de A8, la tabla de A9 a A11 y, **de un periodo en cada paso**, sus filas y
    sus cifras; el último ``Progress`` (hecho = total) lleva el :class:`BalanceOutcome`. Al llamar, sin calcular nada: ``TypeError`` si no es un ``BalanceJob`` y ``ValueError`` si ``budget_s`` no es positivo.
    Cerrarlos a mitad no deja nada. Los rechazos al avanzar son los de ``terms`` (``res.percent_sum``…)."""
    if not isinstance(job, BalanceJob):
        raise TypeError(f"el balance se calcula de un BalanceJob, no de {job!r}")
    return _calculate(job, step_budget(budget_s))


def _calculate(job: BalanceJob, budget_s: float) -> Iterator[Progress]:
    plan = job.plan
    names = {item.code: item.shown for item in plan.periods}
    yield Progress(_PHASE, 0, _TOTAL, f"Balance «{plan.shown}»: los términos de cada periodo…")
    found = terms([item.code for item in plan.periods], job.volumes, job.column, job.params, job.others, plan.adjustments, k_origin=job.k_origin, period_names=names)
    kmaxes: list[KMax] = []
    if all(item.available_m3 is not None for item in found.terms.periods):  # sin K de una unidad no hay K máximo (RF-031-10): la tabla sale sin él
        for index, period in enumerate(plan.periods):  # el K máximo de cada periodo, uno por paso (RNF-031-05: con 10 × 20 todos juntos pasarían de 0,2 s)
            yield Progress(_PHASE, _TERMS_AT + (_TABLE_AT - _TERMS_AT) * index // max(len(plan.periods), 1), _TOTAL, f"Balance «{plan.shown}»: el K máximo del periodo «{period.shown}»…")
            kmaxes.append(max_admissible_k(found.terms, job.capacities, plan.openings, period.code))
    yield Progress(_PHASE, _TABLE_AT - 1, _TOTAL, f"Balance «{plan.shown}»: colocar el estéril por prioridad…")
    table = balance(found.terms, job.capacities, plan.openings, period_names=names, kmaxes=kmaxes or None)
    yield Progress(_PHASE, _TABLE_AT, _TOTAL, f"Balance «{plan.shown}»: las filas de cada periodo…")
    builder = _Builder(plan.code, [item.code for item in plan.periods], found, table)
    rows: list[BalanceTableRow] = []
    figures: list[FigureSpec] = []
    count = len(builder.periods)
    for index, period in enumerate(plan.periods):
        rows.extend(builder.rows(index))
        figures.extend(builder.figures(index))
        yield Progress(_PHASE, _ROWS_FROM + _ROWS_WIDTH * (index + 1) // max(count, 1), _TOTAL, f"Balance «{plan.shown}»: el periodo «{period.shown}»…")
    outcome = BalanceOutcome(plan.code, plan.shown, found, table, (*found.findings, *table.findings), tuple(rows), tuple(figures), names, len(job.capacities))
    yield Progress(_PHASE, _TOTAL, _TOTAL, outcome.summary("es"), result=outcome)


def calculate(job: BalanceJob, *, budget_s: float = STEP_BUDGET_S) -> BalanceOutcome:
    """:func:`calculate_steps` de una vez: el :class:`BalanceOutcome`."""
    last: Progress | None = None
    steps = calculate_steps(job, budget_s=budget_s)
    with closing(steps):  # type: ignore[type-var]
        for last in steps:
            pass
    if last is None or not isinstance(last.result, BalanceOutcome):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("el balance no dio resultado")
    return last.result


@dataclass(frozen=True, slots=True, eq=False)
class BalanceCalculation:
    """Lo que deja «Calcular» el balance: lo preparado (``prepared``) y su cálculo (``outcome``). Nada está escrito: «Crear» (:func:`create_balance_steps`) lo registra."""

    prepared: PreparedBalance
    outcome: BalanceOutcome

    @property
    def rows(self) -> tuple[BalanceTableRow, ...]:
        """Las filas de ``res_bal_``."""
        return self.outcome.rows

    @property
    def figures(self) -> tuple[FigureSpec, ...]:
        """Las cifras ``res.bal_*``."""
        return self.outcome.figures

    @property
    def findings(self) -> tuple[BalanceFinding, ...]:
        """Los avisos y notas (**nunca impiden crear**)."""
        return self.outcome.findings

    def summary(self, language: str = "es") -> str:
        """El resumen en ``language``."""
        return self.outcome.summary(language)


def balance_calculate_steps(prepared: PreparedBalance, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de calcular lo preparado (:func:`calculate_steps` del ``job``); el último ``Progress`` lleva el :class:`BalanceCalculation`. **No escribe nada** en el proyecto (RF-031-23)."""
    if not isinstance(prepared, PreparedBalance):
        raise TypeError(f"el balance se calcula de una PreparedBalance, no de {prepared!r}")
    return _wrapped(prepared, calculate_steps(prepared.job, budget_s=budget_s))


def _wrapped(prepared: PreparedBalance, steps: Iterator[Progress]) -> Iterator[Progress]:
    with closing(steps):  # type: ignore[type-var]
        for step in steps:
            if isinstance(step.result, BalanceOutcome):
                yield Progress(step.phase, step.done, step.total, step.message, result=BalanceCalculation(prepared, step.result))
            else:
                yield step


def balance_calculate(prepared: PreparedBalance, *, budget_s: float = STEP_BUDGET_S) -> BalanceCalculation:
    """:func:`balance_calculate_steps` de una vez: el :class:`BalanceCalculation`."""
    last: Progress | None = None
    steps = balance_calculate_steps(prepared, budget_s=budget_s)
    with closing(steps):  # type: ignore[type-var]
        for last in steps:
            pass
    if last is None or not isinstance(last.result, BalanceCalculation):  # inalcanzable
        raise RuntimeError("el balance no dio resultado")
    return last.result


# --- Crear ---------------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class StoredBalance:
    """Lo que dejó :func:`create_balance`: el ``code`` del balance y su ``name``, el uid de su operación (``operation_uid``), el ``calculation`` de donde sale, sus salidas registradas (``records``: ``res_bal_``),
    las cifras que registró (``figures``) y el ``message`` de la operación."""

    code: str
    name: str
    operation_uid: str
    calculation: BalanceCalculation
    records: tuple[DatasetRecord, ...]
    figures: tuple[FigureSpec, ...]
    message: str

    @property
    def findings(self) -> tuple[BalanceFinding, ...]:
        """Los avisos y notas del cálculo (**nunca impiden crear**); al recalcular, el primero es el de la hipótesis que cierra o abre el balance, si la hay."""
        return self.calculation.findings

    @property
    def hypotheses(self) -> tuple[HypothesisChange, ...]:
        """Los cambios de K o de porcentaje que cerraron o abrieron el balance al recalcularlo (vacío al crearlo): su aviso, su motivo y su tipo."""
        return self.calculation.outcome.hypotheses


def create_balance_steps(project: StoreProject, calculation: BalanceCalculation, *, decided_by: str | None = None) -> Iterator[Progress]:
    """Los pasos de crear ``calculation`` (véase el módulo) en su versión: :data:`CREATE_STEPS` pasos que preparan la tabla **sin escribir nada** y un último ``Progress`` (hecho = total) con el
    :class:`StoredBalance`, que llega cuando la transacción —que escribe los valores de los ajustes sin fila, abre la operación, instala la tabla y las cifras y la completa— se confirmó. ``decided_by`` es quien
    decide los valores de los ajustes que se escriben vacíos (sin él, quien tiene abierto el proyecto).

    Al llamar, **antes de escribir nada**: ``TypeError`` si no es un ``BalanceCalculation``, ``core.read_only`` si el proyecto está en solo lectura, ``core.version_not_editable`` si la versión ya no se edita
    (RF-009-21) y ``res.balance_code_taken`` si el plan ya tiene su balance en la versión. Al avanzar, ``res.balance_not_creatable`` si el plan o lo que colocan las demás entidades ya no es lo que se calculó o un
    valor leído cambió. Cerrar el generador o fallar, antes o durante la transacción, no deja **nada**."""
    if not isinstance(calculation, BalanceCalculation):
        raise TypeError(f"lo que se crea es un BalanceCalculation, no {calculation!r}")
    prepared = calculation.prepared
    _require_writable(project)
    version = prepared.version
    with project.read() as conn:
        versions_store.require_editable(conn, version.uid)
        taken = _live_record(conn, declared.dataset_name(declared.BALANCE_TABLE, prepared.code), version)
    if taken is not None:
        raise ResError(BalanceCode.CODE_TAKEN.value, obj=f"Balance «{prepared.plan.shown}»", field="código", value=prepared.code, version=version.code, balance=prepared.plan.shown)
    return _create_steps(project, calculation, decided_by)


def create_balance(project: StoreProject, calculation: BalanceCalculation, *, decided_by: str | None = None) -> StoredBalance:
    """:func:`create_balance_steps` de una vez: lo que creó."""
    last: Progress | None = None
    steps = create_balance_steps(project, calculation, decided_by=decided_by)
    with closing(steps):  # type: ignore[type-var]
        for last in steps:
            pass
    if last is None or not isinstance(last.result, StoredBalance):  # inalcanzable
        raise RuntimeError("crear el balance no dio un resultado")
    return last.result


def _drive(steps: Generator[float, None, Any], tick: Progress) -> Generator[Progress, None, Any]:
    """Los pasos de ``steps`` (cada uno, una unidad de trabajo) como pasos de la barra, siempre en ``tick``; devuelve lo que devuelve ``steps``; cerrarlo lo cierra."""
    with closing(steps):
        while True:
            try:
                next(steps)
            except StopIteration as stop:
                return stop.value
            yield tick


def _write_values(project: StoreProject, prepared: PreparedBalance, decided_by: str | None, conn: sqlite3.Connection) -> None:
    """Lo que va **antes de abrir la operación**, en su transacción (la trampa de §2.1): cada ajuste declarado del plan (``res.balance.{b}.adj.{p}.…``) que no tiene fila ni de la versión ni del proyecto, como fila
    **de la versión** y vacía (sin valor por defecto, H-21), para que la operación la lea de la versión y declararlo después deje obsoleto el balance. Lo demás (los K, las prioridades) ya tiene su fila."""
    version = prepared.version
    parameters = ParameterStore(project)
    who = decided_by or project.session.user_host
    reason = f"Ajustes del balance «{prepared.plan.shown}» ({prepared.code}) sin declarar al crearlo"
    for key in prepared.plan.values():
        if parameters.get(key, version=version.uid, conn=conn) is not None or prepared.values.get(key) is not None:
            continue
        declared_def = definition(key)
        parameters.create(conn, key, None, kind="HIPÓTESIS" if declared_def is None else str(declared_def.kind), source=f"Sin valor al crear el balance «{prepared.plan.shown}»",
                          source_kind="person" if declared_def is None else str(declared_def.source_kind), decided_by=who, reason=reason, version=version.uid)


def _expected(prepared: PreparedBalance, key: str) -> Any:
    """El valor que se calculó de ``key``: el de su fila o, si no tiene, el de su definición (un ajuste sin declarar, ninguno)."""
    row = prepared.values.get(key)
    if row is not None:
        return row.value
    declared_def = definition(key)
    return None if declared_def is None else declared_def.default


def _check_recorded(handle: Any, prepared: PreparedBalance) -> None:
    """Lo que anotó la operación al empezar es lo que leyó la preparación (la trampa de §2.1): los valores y el contenido de los datos leídos; si algo cambió entre «Calcular» y «Crear», el resultado ya no le
    corresponde (``res.balance_not_creatable``)."""
    for param in handle.params:
        wanted = _expected(prepared, param.key)
        if param.value != wanted:
            raise _not_creatable(prepared.code, f"el valor «{param.key}» pasó de {wanted!r} a {param.value!r} desde que se calculó: calcule de nuevo", field="valor")
    for item in handle.inputs:
        if item.name in prepared.seen and item.content_sha256 != prepared.seen[item.name]:
            raise _not_creatable(prepared.code, f"el dato «{item.name}» cambió desde que se calculó: calcule de nuevo", field="dato")


def _create_steps(project: StoreProject, calculation: BalanceCalculation, decided_by: str | None) -> Generator[Progress, None, None]:
    prepared = calculation.prepared
    outcome = calculation.outcome
    plan, version, code = prepared.plan, prepared.version, prepared.code
    title = plan.shown
    total = CREATE_STEPS
    with ResultWriter.deferred(project, declared.BALANCE, version_uid=version.uid) as out:
        yield Progress(_PHASE, 0, total, f"Preparando la tabla del balance «{title}»…")
        yield from _drive(out.balance_table_steps(code, outcome.rows), Progress(_PHASE, 1, total, f"Preparando la tabla del balance «{title}»…"))
        yield Progress(_PHASE, 2, total, "Comprobando lo leído antes de registrar…")
        settings = balance_settings(code=code, name=title, sha256=prepared.sha256, others=prepared.fills, dumps=prepared.dumps)

        def before_begin(conn: sqlite3.Connection) -> None:
            found = balance_plan_store.read_balance(project, code, version=version.uid, conn=conn)
            if found is None or plan_sha256(found) != prepared.sha256["plan"]:
                raise _not_creatable(code, "el plan del balance cambió desde que se calculó: calcule de nuevo", field="plan")
            if tuple(dict(item) for item in _fills_now(conn, version)) != tuple(dict(item) for item in prepared.fills):
                raise _not_creatable(code, "lo que colocan las demás entidades de relleno cambió desde que se calculó: calcule de nuevo", field="relleno")
            _write_values(project, prepared, decided_by, conn)

        def start(conn: sqlite3.Connection) -> Any:
            handle = begin_in_transaction(conn, project, declared.BALANCE, settings=settings, inputs=prepared.inputs, params=prepared.keys, executor="blender", version=version.uid)
            _check_recorded(handle, prepared)
            return handle

        message = outcome.summary("es")
        yield Progress(_PHASE, 3, total, f"Registrando el balance «{title}»…")
        records = out.commit(figures=outcome.figures, message=message, start=start, before_begin=before_begin)
        operation_uid = out.handle.uid if out.handle is not None else ""
    yield Progress(_PHASE, total, total, f"Balance «{title}» creado", result=StoredBalance(code, title, operation_uid, calculation, records, outcome.figures, message))


def _fills_now(conn: sqlite3.Connection, version: Version) -> tuple[dict[str, Any], ...]:
    """Lo que colocan hoy las demás entidades de relleno (como lo anota :class:`PreparedBalance`)."""
    return tuple({"entity": entity, "figure": key, "volume_m3": volume} for entity, key, volume, _surface in _read_fills(conn, version))


# --- La hipótesis que cierra el balance, al recalcular (A12 (A)) ----------------------------------------------------------------------------


def settings_of(settings: Mapping[str, Any]) -> tuple[str, str]:
    """El código del plan del balance y su nombre de los ajustes de ``res.balance`` (:func:`balance_settings`); sin nombre, el código. ``ValueError`` si no llevan el código."""
    if not isinstance(settings, Mapping) or not isinstance(settings.get("code"), str) or not str(settings["code"]).strip():
        raise ValueError(f"los ajustes de {declared.BALANCE} llevan «code»: el código de su plan del balance")
    name = settings.get("name")
    code = str(settings["code"])
    return code, (name.strip() if isinstance(name, str) and name.strip() else code)


def recorded_values(rows: Iterable[tuple[str, Any]]) -> dict[str, float]:
    """Los K y porcentajes que leyó una operación ``res.balance`` (``rows``: ``(clave, valor en JSON)`` de sus ``gb_operation_param``), como números: lo que compara con lo de hoy
    :func:`hypotheses_of`. Una densidad, un ajuste, una prioridad, un valor vacío o que no es un número no entran."""
    found: dict[str, float] = {}
    for key, text in rows:
        if not is_hypothesis_key(key) or not isinstance(text, str):
            continue
        try:
            value = json.loads(text)
        except ValueError:
            continue
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            found[str(key)] = float(value)
    return found


def hypotheses_of(job: BalanceJob, recorded: Mapping[str, float]) -> tuple[HypothesisFinding, ...]:
    """Si una hipótesis cierra (o abre) el balance de ``job`` respecto del que se sustituye (RF-031-14; A12 (A)): ``recorded`` son los K y porcentajes con que se calculó **la operación anterior**
    (:func:`recorded_values`) y ``job``, lo que lee la nueva. Compara **solo el cambio de esos valores** (lo demás, igual: el plan, los volúmenes y las capacidades de hoy), con
    :func:`~reserves.balance_guard.closing_effect` —la misma función que usan los diálogos del K—: un :class:`~reserves.balance_model.HypothesisFinding` por parámetro, o ``()`` si el déficit no pasa
    de > 0 a 0 (ni al revés) o ningún K ni porcentaje cambió."""
    if not isinstance(job, BalanceJob):
        raise TypeError(f"la hipótesis se calcula de un BalanceJob, no de {job!r}")
    before = {**job.params, **{key: value for key, value in recorded.items()}}
    return closing_effect(dataclasses.replace(job, params=before), job)


def with_hypotheses(outcome: BalanceOutcome, changes: Sequence[HypothesisChange]) -> BalanceOutcome:
    """``outcome`` con los cambios ``changes`` que cierran o abren el balance: **el primero de sus avisos** es el de cada hipótesis (``res.balance_closed_by_hypothesis`` o ``…opened…``, en el periodo del
    último déficit) y el resumen lleva además su motivo y su tipo. La tabla y las cifras no cambian: es un aviso (**nunca impide crear**). Sin cambios, el mismo ``outcome``."""
    items = tuple(changes)
    if not items:
        return outcome
    last = next(iter(reversed(list(outcome.periods))), "")
    return dataclasses.replace(outcome, findings=(*(item.finding.finding(last) for item in items), *outcome.findings), hypotheses=items)


def _recorded_params(project: StoreProject, operation_uid: str) -> dict[str, tuple[float, str, int]]:
    """De los parámetros que leyó la operación ``operation_uid``, los K y porcentajes: ``clave → (valor, ámbito, revisión)``."""
    with project.read() as conn:
        rows = conn.execute("SELECT key, value, scope, rev FROM gb_operation_param WHERE operation_uid = ? ORDER BY fid", (operation_uid,)).fetchall()
    numbers = recorded_values((key, value) for key, value, _scope, _rev in rows)
    return {str(key): (numbers[str(key)], str(scope), int(rev)) for key, _value, scope, rev in rows if str(key) in numbers}


def _history_of(project: StoreProject, prepared: PreparedBalance, finding: HypothesisFinding, recorded: Mapping[str, tuple[float, str, int]]) -> HypothesisChange:
    """El tipo, el motivo y quién decidió el cambio de ``finding`` según el historial de la 008: la revisión que lee hoy el balance (la última de las que cambiaron el valor desde la que leyó la operación
    anterior con **motivo**; si ninguna lo tiene, la de hoy sin él)."""
    now = prepared.values.get(finding.key)
    if now is None:  # inalcanzable: lo que cambió se leyó hoy
        return HypothesisChange(finding, "HIPÓTESIS", None, "")
    scope, version = now.scope, (prepared.version.uid if now.scope == "version" else None)
    with project.read() as conn:
        entries = ParameterStore(project).history(finding.key, scope, version=version, conn=conn)
    old_rev = recorded[finding.key][2] if finding.key in recorded and recorded[finding.key][1] == scope else 0
    news = [entry for entry in entries if old_rev < entry.rev <= now.rev]
    chosen = next((entry for entry in reversed(news) if entry.reason and entry.reason.strip()), news[-1] if news else None)
    if chosen is None:
        return HypothesisChange(finding, str(now.kind), None, "")
    return HypothesisChange(finding, str(chosen.kind), chosen.reason, chosen.decided_by)


# --- Recalcular ------------------------------------------------------------------------------------------------------------------------------

_CALCULATING = 90
"""Del avance de un recálculo (de 100), lo que ocupa calcular; el resto, preparar la tabla y escribir."""


def _unwritten(project: StoreProject, prepared: PreparedBalance) -> bool:
    """Si algún ajuste declarado del plan aún no tiene fila (ni de la versión ni del proyecto): el plan se editó después de crear o recalcular el balance anterior."""
    version = prepared.version
    parameters = ParameterStore(project)
    with project.read() as conn:
        return any(parameters.get(key, version=version.uid, conn=conn) is None and prepared.values.get(key) is None for key in prepared.plan.values())


def recompute_balance(request: RecomputeRequest, *, budget_s: float = STEP_BUDGET_S) -> tuple[OperationHandle, Iterator[Progress]]:
    """Repite la operación ``res.balance`` de ``request`` («Recalcular lo obsoleto», RF-008-26; :func:`~reserves.store.recompute_run`; spec 031, T22; RF-031-13 y RF-031-14; A12 (A); ADR-0035): **prepara con lo
    vivo** (:func:`prepare_balance`: el plan del balance —con sus periodos, aperturas y ajustes de hoy—, la cubicación o el plan de avances de cada periodo, la columna, la curva de cada destino por su papel y los K y
    porcentajes resueltos de nuevo versión → proyecto), empieza la operación nueva, que **sustituye** a la anterior en la revisión abierta de **su** versión con **el mismo código** de plan, y devuelve su
    ``OperationHandle`` «en curso» y sus pasos (calcular por periodo, preparar la tabla ``res_bal_`` y escribir, en una transacción); el último ``Progress`` lleva el :class:`StoredBalance`. **No toca la operación
    de ningún destino** (su curva no cambia de contenido) **ni cambia ningún parámetro**: lo único que escribe, antes de abrir la operación y solo si el plan declara un ajuste nuevo, es su fila vacía en la versión
    (la trampa de §2.1), como al crear.

    **La hipótesis (RF-031-14).** Con los K y porcentajes que leyó la operación sustituida y los de hoy (:func:`hypotheses_of`), si el déficit total pasa de > 0 a 0 (o al revés) el aviso
    ``res.balance_closed_by_hypothesis`` (o ``…opened…``) va el primero entre los avisos y el resumen lleva el motivo y el tipo del cambio del historial de la 008 (:class:`HypothesisChange`); **no impide recalcular**.

    Al llamar, sin empezar nada: ``TypeError`` si no es una ``RecomputeRequest``; ``ValueError`` si no es de ``res.balance``, sus ajustes no llevan el código del plan o falta la versión; los rechazos de preparar
    (``res.balance_curve_missing`` si la curva de un destino está obsoleta **por una causa ajena al ciclo de este balance**: el destino se recalcula antes, y si necesita una confirmación nueva se la pide a la persona,
    no a este recálculo; **T23b:** una curva obsoleta solo porque su destino cuelga de este balance —el plan de la 022 declara los estados y el destino lee la excavación que escribe el plan, H-19— se acepta
    (:mod:`~reserves.balance_cycle`) y el paso siguiente del recálculo la comprueba;
    ``res.balance_source_missing``, ``res.balance_not_creatable``…) y los de ``begin_operation``. Al avanzar, ``res.balance_not_creatable`` si lo leído o un valor cambió desde que se preparó; en todos, la operación
    queda «fallida» o «cancelada» (cerrar los pasos) sin dejar nada y **la anterior intacta**."""
    if not isinstance(request, RecomputeRequest):
        raise TypeError(f"se recalcula una RecomputeRequest, no {request!r}")
    if request.op_type != declared.BALANCE:
        raise ValueError(f"recompute_balance repite {declared.BALANCE}, no «{request.op_type}»")
    code, _name = settings_of(request.settings)
    if not request.version:
        raise ValueError("un balance es de una versión: la petición de recalcular lleva su uid")
    project: StoreProject = request.project  # type: ignore[assignment]
    prepared = prepare_balance(project, BalanceRequest(code), version=str(request.version), settling=request.operation_uid)
    recorded = _recorded_params(project, request.operation_uid)
    if _unwritten(project, prepared):
        with project.write_transaction() as conn:
            _write_values(project, prepared, None, conn)
    title = prepared.plan.shown
    settings = balance_settings(code=code, name=title, sha256=prepared.sha256, others=prepared.fills, dumps=prepared.dumps)
    handle = begin_operation(project, declared.BALANCE, executor=Executor.BLENDER, settings=settings, inputs=prepared.inputs, params=prepared.keys, group_uid=request.group_uid,
                             supersedes=request.operation_uid, version=prepared.version.uid)
    return handle, _recompute_steps(project, handle, prepared, recorded, budget_s)


def _recompute_steps(project: StoreProject, handle: OperationHandle, prepared: PreparedBalance, recorded: Mapping[str, tuple[float, str, int]], budget_s: float) -> Iterator[Progress]:
    title, code = prepared.plan.shown, prepared.code
    calculation: BalanceCalculation | None = None
    steps = balance_calculate_steps(prepared, budget_s=budget_s)
    with closing(steps), ResultWriter(project, handle) as out:  # type: ignore[type-var]
        _check_recorded(handle, prepared)
        for step in steps:
            if isinstance(step.result, BalanceCalculation):
                calculation = step.result
            else:
                yield Progress(step.phase, step.done * _CALCULATING // max(step.total, 1), _TOTAL, step.message)
        if calculation is None:  # inalcanzable: el último paso lleva el resultado
            raise RuntimeError("el cálculo no dio un resultado")
        found = hypotheses_of(prepared.job, {key: value for key, (value, _scope, _rev) in recorded.items()})
        outcome = with_hypotheses(calculation.outcome, tuple(_history_of(project, prepared, item, recorded) for item in found))
        yield from _drive(out.balance_table_steps(code, outcome.rows), Progress(_PHASE, _CALCULATING + 5, _TOTAL, f"Preparando la tabla del balance «{title}»…"))
        message = outcome.summary("es")
        yield Progress(_PHASE, _TOTAL - 1, _TOTAL, f"Guardando el balance «{title}»…")
        records = out.commit(figures=outcome.figures, message=message)
    yield Progress(_PHASE, _TOTAL, _TOTAL, f"Balance «{title}» recalculado",
                   result=StoredBalance(code, title, handle.uid, BalanceCalculation(prepared, outcome), records, outcome.figures, message))


# --- Reproducir con lo congelado -------------------------------------------------------------------------------------------------------------


def _read_frozen(item: FrozenInput, read: Callable[[sqlite3.Connection, str], Any]) -> Any:
    """Lo que da ``read(conexión, tabla)`` de la tabla congelada ``item`` (de solo lectura)."""
    layer = item.settings.get("layer")
    if not isinstance(layer, str) or not layer:
        raise ValueError(f"la entrada congelada «{item.name}» no dice su tabla (layer)")
    with GpkgConnection.open_read(Path(item.files["main"])) as gpkg:
        return read(gpkg.connection, layer)


def _optional_frozen(request: ReproduceRequest, role: str) -> FrozenInput | None:
    found = [item for item in request.inputs if item.role == role]
    return found[0] if len(found) == 1 else None


def _frozen_value(request: ReproduceRequest, key: str) -> Any:
    """El valor congelado de ``key`` en la unidad de su definición (``None`` si no tenía valor o no se leyó)."""
    value, unit = request.params.get(key, (None, ""))
    if value is None:
        return None
    declared_def = definition(key)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and declared_def is not None and declared_def.unit and unit and unit != declared_def.unit:
        return convert(float(value), unit, declared_def.unit)  # type: ignore[arg-type]
    return value


def _frozen_plan(request: ReproduceRequest, code: str) -> BalancePlan:
    """El plan del balance ``code`` de las tablas congeladas y de sus parámetros congelados: lo que ``balance_plan_store.read_balance`` lee del proyecto."""
    head = request.input(balance_plan_store.ROLES[balance_plan_store.BALPLAN_TABLE])

    def named(conn: sqlite3.Connection, table: str) -> str:
        found = conn.execute(f"SELECT name FROM {_table(table)} WHERE code = ?", (code,)).fetchone()
        if found is None:
            raise ValueError(f"lo congelado no tiene el plan del balance «{code}»")
        return str(found[0])

    name = _read_frozen(head, named)

    def rows(table: str, columns: str) -> list[tuple[Any, ...]]:
        item = _optional_frozen(request, balance_plan_store.ROLES[table])
        if item is None:
            return []
        return _read_frozen(item, lambda conn, layer: [tuple(row) for row in conn.execute(f"SELECT {columns} FROM {_table(layer)} WHERE plan = ? ORDER BY position, fid", (code,))])

    periods = rows(balance_plan_store.PERIOD_TABLE, "code, name, source, kind")
    openings = rows(balance_plan_store.OPEN_TABLE, "period, dump")
    adjustments = [row[0] for row in rows(balance_plan_store.ADJ_TABLE, "period")]
    uses = rows(balance_plan_store.USE_TABLE, "entity, period")
    skeleton = BalancePlan.from_values(code, name, periods, openings, adjustments, uses, {})  # type: ignore[arg-type]
    return BalancePlan.from_values(code, name, periods, openings, adjustments, uses, {key: _frozen_value(request, key) for key in skeleton.values()})  # type: ignore[arg-type]


def frozen_job(request: ReproduceRequest) -> BalanceJob:
    """El :class:`~reserves.balance_model.BalanceJob` de la operación congelada de ``request`` **sin proyecto** (RF-009-11, RF-031-13): el plan de las tablas congeladas, el estéril in situ de cada periodo
    (la tabla congelada de su cubicación o de su plan de avances, por su papel: la **misma** lectura, :func:`volumes_of_table`), la columna, **la curva de cada destino por su papel** ``dump_capacity`` y su
    nombre, la prioridad y los K y porcentajes congelados, y lo que colocaban las demás entidades (los ajustes). Se comprueba que lo congelado es lo que leyó la operación (los hashes del plan y de la columna de
    sus ajustes): ``ValueError`` con lo que difiere. Los K no llevan su origen (``k_origin`` vacío: solo cambian las notas de dónde sale el K, que la tabla no escribe)."""
    if not isinstance(request, ReproduceRequest):
        raise TypeError(f"se reproduce una ReproduceRequest, no {request!r}")
    if request.op_type != declared.BALANCE:
        raise ValueError(f"esta función reproduce {declared.BALANCE}, no «{request.op_type}»")
    code, _name = settings_of(request.settings)
    plan = _frozen_plan(request, code)
    column = _read_frozen(request.input(declared.MATERIALS_ROLE), read_column)
    if column is None:
        raise ResError("res.materials_missing", obj="Columna de materiales", field="units", value=0)
    saved = request.settings.get("sha256")
    for what, found in (("plan", plan_sha256(plan)), ("column", _column_sha256(column))):
        if not isinstance(saved, Mapping) or saved.get(what) != found:
            raise ValueError(f"lo congelado del {'plan del balance' if what == 'plan' else 'la columna de materiales'} no es lo que leyó la operación: sus hashes difieren")
    volumes: list[PeriodVolumes] = []
    for period in plan.periods:
        role = balance_volumes_role("advances" if period.is_advances else "units", period.source)
        volumes.append(_read_frozen(request.input(role), lambda conn, table, period=period: volumes_of_table(conn, plan, period, table, column)))
    names = request.settings.get("dumps") if isinstance(request.settings.get("dumps"), Mapping) else {}
    capacities: list[DumpCapacity] = []
    for dump in plan.dumps:
        wanted = design_dataset_name(DUMP_CAPACITY_TABLE, dump)
        found = [item for item in request.inputs if item.role == DUMP_CAPACITY_ROLE and item.name == wanted]
        if len(found) != 1:
            raise ValueError(f"lo congelado tiene {len(found)} curvas de capacidad «{wanted}» (papel «{DUMP_CAPACITY_ROLE}»): se pide una")
        priority = _frozen_value(request, dump_priority_key(dump))
        if priority is None:
            raise ValueError(f"lo congelado no tiene la prioridad «{dump_priority_key(dump)}» del destino «{dump}»")
        opened = [period.code for period in plan.periods if dump in plan.opened_in(period.code)]
        curve = _read_frozen(found[0], lambda conn, table: conn.execute(f"SELECT {_CURVE} FROM {_table(table)} ORDER BY fid").fetchall())
        capacities.append(curve_capacity(plan.code, dump, str(names.get(dump) or dump), int(priority), curve, opened, names={period.code: period.shown for period in plan.periods}))
    raw = tuple(OtherFill(str(item["entity"]), float(item["volume_m3"]), "", str(item["figure"])) for item in request.settings.get("others", ()))
    others = assign_uses(plan.shown, raw, plan.uses)
    params: dict[str, float] = {}
    for key in balance_k_params(column):
        value = _frozen_value(request, key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            params[key] = float(value)
    return BalanceJob(plan, tuple(volumes), column, params, {}, others, tuple(capacities))


def frozen_steps(request: ReproduceRequest, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de calcular el balance de ``request`` con lo **congelado** y sin proyecto (:func:`frozen_job` y :func:`calculate_steps`: **el mismo** cálculo que «Calcular»); el último ``Progress`` lleva
    el :class:`BalanceOutcome`. ``TypeError`` y ``ValueError`` al llamar; los demás rechazos, al avanzar."""
    return calculate_steps(frozen_job(request), budget_s=budget_s)
