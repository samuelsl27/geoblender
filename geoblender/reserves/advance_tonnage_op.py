# SPDX-License-Identifier: GPL-3.0-or-later
"""La operación encadenada ``res.advance_tonnage``: pesar los avances de un plan, con proyecto (spec 022, T33; HU-022-5; RF-022-20, 22 y 25; plan 022 §2.1, §5.2.3, §5.3.2 y §5.7 P-8 y P-12; ADR-0034; D-16 de la 011).

**La segunda de las dos operaciones encadenadas** (ADR-0034 §4), el homólogo de ``res.tonnage`` tras ``res.volume`` en la 011 (``reserves.store.tonnage_run``): ``res.advances`` (T31) calibra, cubica y deja la
tabla ``res_adv_`` con los **m³ in situ** de cada avance —sin densidad ni K—, y esta operación **solo pesa**: lee esa tabla (las filas de la cubicación, :func:`volumes_by_period`), la columna de materiales y las
superficies declaradas de relleno y escombrera (la partida y cada una, para su capacidad) y aplica el cálculo de T25 (:func:`~reserves.advance_tonnage.advance_tonnage_steps`: **ni una línea propia**, el peso y el
esponjado son los de la 011 bit a bit y la capacidad es la de ``capacity_report``) sin releer ninguna superficie de excavación ni recalibrar. Deja ``res_atn_<plan>`` (:meth:`~reserves.store.ResultWriter.advance_table_steps`
con la familia ``atn``: toneladas por unidad y componente, esponjado, estéril × K, capacidad, déficit y relaciones, **por periodo y acumulado**) y sus cifras CALCULADO con ``{"plan": código, "advance"|"until": …}``
(:func:`tonnage_figures`).

**Qué la deja obsoleta (P-8, P-12).** Sus entradas son la tabla de los avances, la columna, las tablas del plan, la partida y las superficies declaradas (:func:`~reserves.provenance.advance_tonnage_inputs`) y sus
parámetros, los de la 011 (:func:`~reserves.provenance.tonnage_params`: densidad, **K** y porcentajes): **cambiar un K deja obsoleta solo esta** (los avances no leen ningún K, así que no se recalibra ni se rehace
ninguna superficie) y «Recalcular lo obsoleto» (:func:`recompute_advance_tonnage`) la repite **sin tocar la geometría**; cambiar una densidad deja obsoletas las dos (la calibración usa densidades) y se rehacen en ese
orden, porque esta lee la tabla nueva de los avances.

**El informe.** Los avisos de capacidad (``res.advance_capacity_deficit``, ``res.advance_no_capacity``; **nunca impiden crear**) dependen de un K y por eso **ya no están** en ``res_afn_`` (T32): salen de aquí, en
:attr:`StoredAdvanceTonnage.findings`, en el ``message`` de la operación y, con su número, en la capacidad y el déficit de ``res_atn_`` y de sus cifras (``res.capacity_m3``, ``res.deficit_m3``).

**Encadenar** (decisión de T33, como lo hace la 011 con ``res.tonnage``: una segunda operación que empieza **después** de confirmar la primera): :func:`create_with_tonnage_steps` crea los avances
(:func:`~reserves.advance_create.create_advances_steps`, que no cambia) y, tras su commit, empieza y completa ``res.advance_tonnage`` (:func:`chain_tonnage_steps`); **un fallo de las toneladas no deshace los
avances**: queda dicho en :attr:`ChainedAdvances.failure` (la operación de las toneladas, «fallida» sin nada) y las toneladas se pueden volver a pedir (:func:`chain_tonnage_steps` sobre lo recién creado o, solo con el código del plan y la versión, :func:`request_tonnage_steps`: «Volver a pedir las toneladas…», T54, A-8) o se rehacen
con «Recalcular lo obsoleto». Cancelar (cerrar los pasos) durante las toneladas deja los avances hechos y las toneladas «canceladas», sin nada.

**Reproducir** (RF-009-11): :func:`frozen_tonnage_steps` hace **lo mismo** con lo congelado y sin proyecto (la tabla de los avances, la columna, las tablas del plan, la partida y las superficies declaradas, y los
parámetros congelados) y :func:`reserves.reproduce.reproduce_advance_tonnage` escribe la tabla y las cifras en su carpeta de trabajo. Python puro con numpy (nivel 10).
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections.abc import Generator, Iterable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import DatasetRecord
from ..core.errors import GeoblenderError
from ..core.georef.crs import CrsRef, VerticalRef
from ..core.gpkg.connection import GpkgConnection
from ..core.i18n import format_number
from ..core.params import ResolvedParam
from ..core.project.model import Progress
from ..core.provenance.figures import FigureSpec
from ..core.provenance.operations import Executor, OperationHandle, OperationStatus, Use, begin_operation, failure_reason
from ..core.provenance.recompute import RecomputeRequest
from ..core.versions import read as versions_read
from ..core.versions.model import VersionError
from ..core.versions.reproduce import FrozenInput, ReproduceRequest
from ..gis.grid import Grid
from ..gis.store import StoreProject
from . import advance_frozen, advance_store, plan_store
from . import provenance as declared
from .advance_create import CreatedAdvances, create_advances_steps
from .advance_figures import ADVANCE_COLUMN_NAMES, AREA_QUANTITIES, AdvanceRow, FillCapacity, fill_capacity
from .advance_tonnage import AdvanceTonnage, advance_tonnage_steps
from .materials import MaterialColumn, read_column
from .messages import ResError
from .plan_model import AdvanceFinding, Plan
from .plan_store import read_plan
from .store import ResultWriter, _current_column, _input
from .surfaces import BAND_ROWS, SurfaceRef, SurfaceSource, check_pair, grid_source, surface_source
from .volumes import START, STEP_BUDGET_S, step_budget

__all__ = [
    "ChainedAdvances",
    "StoredAdvanceTonnage",
    "advance_tonnage_run",
    "begin_advance_tonnage",
    "chain_tonnage_steps",
    "create_with_tonnage_steps",
    "frozen_tonnage_steps",
    "previous_advance_tonnage",
    "read_advance_rows",
    "recompute_advance_tonnage",
    "request_tonnage_steps",
    "settings_of",
    "tonnage_figures",
    "volumes_by_period",
    "weigh_steps",
]

_PHASE = "advance_tonnage"
_TOTAL = 100
_READ = 4
_CAPACITY = (4, 30)
_WEIGH = (34, 46)
_HASH = (80, 15)
_SPLIT = 50
"""De la barra de «Crear y pesar» (de 0 a 100), lo que ocupa crear los avances; el resto, las toneladas."""
_NAME = re.compile(r"[A-Za-z0-9_]+")


# --- Lo que da ---------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class StoredAdvanceTonnage:
    """Las toneladas de un plan guardadas: su ``code`` y su ``name``, el uid de su operación (``operation_uid``), el cálculo (``tonnage``: :class:`~reserves.advance_tonnage.AdvanceTonnage`, con sus filas, su
    capacidad y sus avisos), sus salidas registradas (``records``: ``res_atn_``), las cifras que registró (``figures``) y el ``message`` de la operación. ``result`` es el cálculo (lo que busca
    ``bl`` para dar los avisos de la 011), ``findings`` son los avisos de capacidad (hallazgos: **nunca impiden crear**) y ``warnings``, los de lo que falta (una densidad, un K)."""

    code: str
    name: str
    operation_uid: str
    tonnage: AdvanceTonnage
    records: tuple[DatasetRecord, ...]
    figures: tuple[FigureSpec, ...]
    message: str

    @property
    def result(self) -> AdvanceTonnage:
        """El cálculo (el que da los avisos a ``bl``)."""
        return self.tonnage

    @property
    def findings(self) -> tuple[AdvanceFinding, ...]:
        """Los avisos de capacidad del informe."""
        return self.tonnage.findings

    @property
    def warnings(self) -> Any:
        """Los avisos de lo que falta (la 011: una densidad, un K)."""
        return self.tonnage.warnings


@dataclass(frozen=True, slots=True, eq=False)
class ChainedAdvances:
    """Lo que dejó :func:`create_with_tonnage_steps`: los avances (``created``, siempre) y las toneladas encadenadas (``tonnage``; ``None`` si fallaron, con el rechazo en ``failure``: las toneladas **no
    deshacen** los avances y se pueden pedir de nuevo)."""

    created: CreatedAdvances
    tonnage: StoredAdvanceTonnage | None = None
    failure: BaseException | None = None


# --- Las filas de los avances ------------------------------------------------------------------------------------------------------------


def read_advance_rows(conn: sqlite3.Connection, table: str) -> tuple[AdvanceRow, ...]:
    """Las filas de la tabla de los avances ``table`` (``res_adv_`` o ``res_atn_``) en su orden (``fid``): :class:`~reserves.advance_figures.AdvanceRow`. ``ValueError`` si no es un nombre de tabla."""
    if not isinstance(table, str) or _NAME.fullmatch(table) is None:
        raise ValueError(f"«{table}» no es un nombre de tabla")
    query = f'SELECT {", ".join(ADVANCE_COLUMN_NAMES)} FROM "{table}" ORDER BY fid'
    return tuple(AdvanceRow.from_values(values) for values in conn.execute(query))


def volumes_by_period(rows: Iterable[AdvanceRow], periods: Sequence[str]) -> dict[str, tuple[AdvanceRow, ...]]:
    """De las filas de ``res_adv_`` (``rows``: la cubicación de la 011, las áreas «a dos estados» y los pasos del MDT, por avance) **las de la cubicación** de cada periodo de ``periods`` (sus códigos, en el
    orden del plan), que es lo que pesa :func:`~reserves.advance_tonnage.advance_tonnage` (las mismas que :func:`~reserves.advance_tonnage.volume_rows` del cálculo): no entran las áreas
    (:data:`~reserves.advance_figures.AREA_QUANTITIES`) ni los pasos del MDT (``mdt_*``). Un periodo sin filas, ``()``. ``TypeError`` si una fila no es una ``AdvanceRow``; ``ValueError`` si es de un avance que
    no está en ``periods``."""
    found: dict[str, list[AdvanceRow]] = {code: [] for code in periods}
    for entry in rows:
        if not isinstance(entry, AdvanceRow):
            raise TypeError(f"una fila de la tabla de los avances es una AdvanceRow, no {entry!r}")
        if entry.advance not in found:
            raise ValueError(f"la fila del avance «{entry.advance}» no es de ningún periodo del plan ({', '.join(found)})")
        quantity = entry.row.quantity
        if quantity in AREA_QUANTITIES or quantity.startswith("mdt_"):
            continue
        found[entry.advance].append(entry)
    return {code: tuple(items) for code, items in found.items()}


def tonnage_figures(tonnage: AdvanceTonnage, code: str) -> tuple[FigureSpec, ...]:
    """Las cifras de ``tonnage`` (:meth:`~reserves.advance_tonnage.AdvanceTonnage.figures`: CALCULADO, con el avance, o el ``until`` del acumulado, y la fase, el banco y la unidad) **con el código del plan en
    su ámbito** (como las de ``res.advances``: una cifra vigente es la última de su clave y su ámbito en la versión, y sin el código dos planes de una versión se pisarían al congelar)."""
    if not isinstance(code, str) or not code.strip():
        raise ValueError(f"el código de un plan es un texto con contenido, no {code!r}")
    return tuple(FigureSpec(item.key, item.value, item.unit, scope={"plan": code, **item.scope}) for item in tonnage.figures())


def weigh_steps(code: str, periods: Mapping[str, str], rows: Iterable[AdvanceRow], column: MaterialColumn, params: Mapping[str, ResolvedParam | float | None],
                capacities: Iterable[FillCapacity] = (), *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """El cálculo de T25 sobre las filas de ``res_adv_`` (**el mismo** que da «Calcular»; compartido por la operación, la reproducción y las pruebas): los pasos de
    :func:`~reserves.advance_tonnage.advance_tonnage_steps` de los volúmenes de cada periodo (``periods``: código → nombre, en el orden del plan; :func:`volumes_by_period`) con la ``column``, los ``params``
    (densidad, K y porcentajes: un número o el ``ResolvedParam`` de la operación) y las ``capacities`` de lo declarado de cada periodo; el último ``Progress`` lleva el
    :class:`~reserves.advance_tonnage.AdvanceTonnage`. Los rechazos, al llamar, son los de ese cálculo."""
    names = dict(periods)
    volumes = volumes_by_period(rows, list(names))
    return advance_tonnage_steps(volumes, column, params, tuple(capacities), plan=code, period_names=names, budget_s=budget_s)


# --- La capacidad de lo declarado ------------------------------------------------------------------------------------------------------


def _array(source: SurfaceSource, grid: Grid, count: list[int], units: int) -> Generator[float, None, np.ndarray]:
    """Las celdas de ``source`` en ``grid`` (``advance_store._read``: una banda por unidad de trabajo), cada unidad con la parte hecha (de 0 a 1) de la lectura de todas las superficies."""
    work = advance_store._read(source, grid)
    with closing(work):
        while True:
            try:
                next(work)
            except StopIteration as stop:
                return stop.value  # type: ignore[no-any-return]
            count[0] += 1
            yield min(count[0] / units, 1.0)


def _capacities(plan: Plan, start: SurfaceSource | None, fills: Mapping[str, SurfaceSource]) -> Generator[float, None, tuple[FillCapacity, ...]]:
    """La capacidad de cada relleno y escombrera declarados del plan, en su orden (``fill_capacity`` de su superficie sobre la de partida, con el área de celda de la rejilla: ``fill_capacities`` del cálculo, con
    lo leído por bandas); cada unidad de trabajo da la parte hecha (de 0 a 1). Sin rellenos, ``()`` sin leer nada."""
    if not plan.fills:
        return ()
    assert start is not None and start.grid is not None
    grid = start.grid
    units = max(math.ceil(grid.nrows / BAND_ROWS), 1) * (1 + len(plan.fills))
    count = [0]
    ground = yield from _array(start, grid, count, units)
    found: list[FillCapacity] = []
    for fill in plan.fills:
        surface = yield from _array(fills[fill.code], grid, count, units)
        found.append(FillCapacity(fill.code, fill.shown, fill.kind, fill.period, fill_capacity(surface, ground, grid.cell_area)))
    return tuple(found)


def _live_sources(project: StoreProject, handle: OperationHandle, plan: Plan) -> tuple[SurfaceSource | None, dict[str, SurfaceSource]]:
    """La partida y las superficies declaradas del plan como las consumió la operación (``handle.inputs``: por papel, el nombre de su dato), sin leer celdas y comprobadas contra la partida (la misma rejilla, el
    mismo CRS y datum: ``res.surfaces_mismatch`` nombrando las dos). Sin rellenos, ninguna."""
    if not plan.fills:
        return None, {}
    names = {item.role: item.name for item in handle.inputs}
    wanted = [START, *(declared.advance_fill_role(fill.code) for fill in plan.fills)]
    missing = [role for role in wanted if role not in names]
    if missing:
        raise ValueError(f"la operación no consumió «{', '.join(missing)}»: el plan tiene rellenos que no declaró al empezar")
    sources = {role: surface_source(project, SurfaceRef(dataset=names[role], label=names[role]), version_uid=handle.version_uid) for role in wanted}
    start = sources[START]
    for role in wanted[1:]:
        check_pair(start, sources[role])
    return start, {fill.code: sources[declared.advance_fill_role(fill.code)] for fill in plan.fills}


# --- Empezar y pesar con proyecto --------------------------------------------------------------------------------------------------------


def previous_advance_tonnage(project: StoreProject, code: str, *, version: str) -> str | None:
    """La operación ``res.advance_tonnage`` hecha y sin sustituir que escribió la tabla ``res_atn_`` viva del plan ``code`` en la versión ``version`` (uid o código): a la que sustituye la nueva (D-30 de la 011);
    ``None`` si no hay ninguna. ``VersionError`` si la versión no existe."""
    dataset = declared.dataset_name(declared.ADVANCE_TONNAGE_TABLE, code)
    with project.read() as conn:
        found = versions_read.version(conn, version)
        if found is None:
            raise VersionError("core.version_unknown", field="versión", value=version, version=version)
        record = dataset_registry.get(conn, dataset, version_uid=found.uid)
        if record is None or record.name != dataset:
            return None
        row = conn.execute("SELECT op_type, status, superseded_by FROM gb_operation WHERE uid = ?", (record.operation_uid,)).fetchone()
    if row is None or row[0] != declared.ADVANCE_TONNAGE or row[1] != OperationStatus.DONE or row[2] is not None:
        return None
    return record.operation_uid


def begin_advance_tonnage(project: StoreProject, *, code: str, name: str, start: str | None, version: str, supersedes: str | None = None, group_uid: str | None = None) -> OperationHandle:
    """Empieza ``res.advance_tonnage`` del plan ``code`` en la versión ``version`` (uid o código), «en curso» y por la puerta de la procedencia (RF-008-51): con sus entradas de **lo vivo**
    (:func:`~reserves.provenance.advance_tonnage_inputs`: la tabla ``res_adv_`` del plan, las tablas del plan, la partida ``start`` y las superficies declaradas por el plan de hoy, y la columna), los parámetros de
    la 011 de la columna de hoy (:func:`~reserves.provenance.tonnage_params`, resueltos versión → proyecto) y sus ajustes (:func:`~reserves.provenance.advance_tonnage_settings`); ``supersedes``, la que
    sustituye. Sus pasos son :func:`advance_tonnage_run`. ``res.advance_plan_unknown`` si el plan ya no existe, ``res.materials_missing`` si no hay columna y los rechazos de ``begin_operation``."""
    plan = read_plan(project, code, version=version)
    if plan is None:
        raise ResError("res.advance_plan_unknown", obj=f"Plan «{code}»", field="plan", value=code)
    column = _current_column(project)
    with project.read() as conn:
        tables = tuple(Use(table, plan_store.ROLES[table]) for table in plan_store.TABLES if dataset_registry.get(conn, table) is not None)
    inputs = declared.advance_tonnage_inputs(advances=declared.dataset_name(declared.ADVANCE_TABLE, code), plan_tables=tables, start=start, fills={fill.code: fill.surface for fill in plan.fills})
    return begin_operation(project, declared.ADVANCE_TONNAGE, executor=Executor.BLENDER, settings=declared.advance_tonnage_settings(code=code, name=name, start=start), inputs=inputs,
                           params=declared.tonnage_params(column), group_uid=group_uid, supersedes=supersedes, version=version)


def advance_tonnage_run(project: StoreProject, handle: OperationHandle, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de ``res.advance_tonnage`` (``handle``, «en curso», de :func:`begin_advance_tonnage`) en ``project``: leer la tabla de los avances, la columna y el plan que consumió, medir la capacidad de lo
    declarado (las superficies, por bandas), pesar (:func:`weigh_steps`, pasos de ``budget_s`` como mucho), preparar la tabla ``res_atn_`` con su hash y confirmarla con sus cifras en una transacción
    (:class:`~reserves.store.ResultWriter`). El último ``Progress`` (hecho = total) lleva el :class:`StoredAdvanceTonnage`. Cerrar los pasos o un fallo dejan la operación «cancelada» o «fallida» y **nada** en el
    proyecto (RF-011-25). ``TypeError`` y ``ValueError`` al llamar si ``handle`` no es de este tipo o sus ajustes no son los suyos."""
    if not isinstance(handle, OperationHandle):
        raise TypeError(f"las toneladas de los avances son de un OperationHandle, no {handle!r}")
    if handle.op_type != declared.ADVANCE_TONNAGE:
        raise ValueError(f"advance_tonnage_run es de {declared.ADVANCE_TONNAGE}, no de «{handle.op_type}»")
    code, name = settings_of(handle.settings)
    return _run(project, handle, code, name, step_budget(budget_s))


def settings_of(settings: Mapping[str, Any]) -> tuple[str, str]:
    """El código del plan y su nombre de los ajustes de ``res.advance_tonnage``; ``ValueError`` si no los llevan."""
    if not isinstance(settings, Mapping) or not isinstance(settings.get("code"), str) or not str(settings["code"]).strip():
        raise ValueError(f"los ajustes de {declared.ADVANCE_TONNAGE} llevan «code»: el código de su plan")
    code = str(settings["code"])
    name = settings.get("name")
    return code, (name.strip() if isinstance(name, str) and name.strip() else code)


def _mark(base: int, width: int, fraction: float) -> int:
    return base + min(int(width * fraction), width)


def _summary(code: str, name: str, version: str, tonnage: AdvanceTonnage, periods: int) -> str:
    """El mensaje de la operación: el plan, los periodos, el peso total y los avisos de capacidad con el mayor déficit."""
    total = sum(item.total("total_t") for item in tonnage.periods if _has_total(item))
    shown = f"Toneladas de los avances «{name}» ({code}) de la versión {version}: {periods} periodos, {format_number(total, 0)} t"
    found = tonnage.findings
    if not found:
        return shown + ", sin avisos de capacidad"
    worst = max(tonnage.capacity.periods, key=lambda item: item.deficit_m3)
    return shown + f", {len(found)} avisos de capacidad (déficit máximo {format_number(worst.deficit_m3, 0)} m³)"


def _has_total(table: Any) -> bool:
    try:
        table.total("total_t")
    except KeyError:
        return False
    return True


def _run(project: StoreProject, handle: OperationHandle, code: str, name: str, budget_s: float) -> Iterator[Progress]:
    with ResultWriter(project, handle) as out:
        with project.read() as conn:
            rows = read_advance_rows(conn, _input(conn, handle, declared.ADVANCES_ROLE).locator)
            column = read_column(conn, _input(conn, handle, declared.MATERIALS_ROLE).locator)
            plan = read_plan(project, code, version=handle.version_uid, conn=conn)
        if column is None:
            raise ResError("res.materials_missing", obj="Columna de materiales", field="units", value=0)
        if plan is None:
            raise ResError("res.advance_plan_unknown", obj=f"Plan «{code}»", field="plan", value=code)
        yield Progress(_PHASE, _READ, _TOTAL, f"Pesando los avances «{name}»: la tabla de los avances leída…")
        start, fills = _live_sources(project, handle, plan)
        base, width = _CAPACITY
        capacity = _capacities(plan, start, fills)
        with closing(capacity):
            while True:
                try:
                    fraction = next(capacity)
                except StopIteration as stop:
                    capacities: tuple[FillCapacity, ...] = stop.value
                    break
                yield Progress(_PHASE, _mark(base, width, fraction), _TOTAL, f"Midiendo la capacidad de lo declarado de «{name}»…")
        periods = {item.code: item.shown for item in plan.periods}
        values = {param.key: param for param in handle.params}
        tonnage = yield from _weighing(weigh_steps(code, periods, rows, column, values, capacities, budget_s=budget_s), name)
        base, width = _HASH
        table = out.advance_table_steps(code, tonnage.rows(), family=declared.ADVANCE_TONNAGE_TABLE)
        with closing(table):
            while True:
                try:
                    fraction = next(table)
                except StopIteration:
                    break
                yield Progress(_PHASE, _mark(base, width, fraction), _TOTAL, f"Preparando la tabla de las toneladas de «{name}»…")
        figures = tonnage_figures(tonnage, code)
        message = _summary(code, name, out.version_code, tonnage, len(periods))
        yield Progress(_PHASE, _TOTAL - 1, _TOTAL, f"Guardando las toneladas de «{name}»…")
        records = out.commit(figures=figures, message=message)
    yield Progress(_PHASE, _TOTAL, _TOTAL, message, result=StoredAdvanceTonnage(code, name, handle.uid, tonnage, records, figures, message))


def _weighing(steps: Iterator[Progress], name: str) -> Generator[Progress, None, AdvanceTonnage]:
    """Los pasos de pesar (de :func:`weigh_steps`) en su tramo de la barra; devuelve el :class:`~reserves.advance_tonnage.AdvanceTonnage`. Cerrarlo cierra el cálculo."""
    base, width = _WEIGH
    last: Progress | None = None
    with closing(steps):  # type: ignore[type-var]
        for last in steps:
            if last.result is None:
                yield Progress(_PHASE, _mark(base, width, last.done / max(last.total, 1)), _TOTAL, f"Pesando los avances «{name}»: toneladas, esponjado y capacidad…")
    if last is None or not isinstance(last.result, AdvanceTonnage):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("las toneladas de los avances no dieron resultado")
    return last.result


# --- Encadenar tras crear los avances -------------------------------------------------------------------------------------------------------


def chain_tonnage_steps(project: StoreProject, created: CreatedAdvances, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de las toneladas encadenadas a los avances ``created`` (:class:`~reserves.advance_create.CreatedAdvances`, ya confirmados): empieza ``res.advance_tonnage`` (:func:`begin_advance_tonnage`) en la
    versión de los avances, en su revisión abierta, sustituyendo a las anteriores del mismo plan si las hay, y la completa (:func:`advance_tonnage_run`); el último ``Progress`` lleva el
    :class:`StoredAdvanceTonnage`. **Nada se hace hasta el primer paso.** Cerrar los pasos o un fallo dejan la operación «cancelada» o «fallida» y los avances como estaban. Sirve también para pedir otra vez
    unas toneladas que fallaron. ``TypeError`` si ``created`` no es de unos avances."""
    if not isinstance(created, CreatedAdvances):
        raise TypeError(f"las toneladas se encadenan a unos CreatedAdvances, no {created!r}")
    return _chain(project, created, step_budget(budget_s))


def _chain(project: StoreProject, created: CreatedAdvances, budget_s: float) -> Iterator[Progress]:
    prepared = created.calculation.prepared
    return _ask(project, created.code, created.name, prepared.request.start, prepared.version.uid, budget_s)


def _advances_of(project: StoreProject, code: str, version: str) -> tuple[str, str | None, str]:
    """De los avances del plan ``code`` creados en la versión ``version`` (uid o código): el nombre del plan y la superficie de partida de **sus ajustes** (los de la operación ``res.advances`` que escribió su
    tabla viva ``res_adv_``) y el uid de la versión. ``VersionError`` si la versión no existe; ``res.advance_not_created`` si el plan no tiene avances vivos en ella. Solo lee."""
    dataset = declared.dataset_name(declared.ADVANCE_TABLE, code)
    with project.read() as conn:
        found = versions_read.version(conn, version)
        if found is None:
            raise VersionError("core.version_unknown", field="versión", value=version, version=version)
        record = dataset_registry.get(conn, dataset, version_uid=found.uid)
        if record is None or record.name != dataset or not record.live:
            raise ResError("res.advance_not_created", obj=f"Plan «{code}»", field="plan", value=code, version=found.code)
        row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (record.operation_uid,)).fetchone()
    try:
        settings = json.loads(row[0]) if row is not None and isinstance(row[0], str) else {}
    except ValueError:
        settings = {}
    name, start = settings.get("name"), settings.get("start")
    return (name.strip() if isinstance(name, str) and name.strip() else code), (start if isinstance(start, str) and start else None), found.uid


def request_tonnage_steps(project: StoreProject, code: str, *, version: str, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de **volver a pedir las toneladas** del plan ``code`` en la versión ``version`` (uid o código; RF-022-25, A-8): lo que hace falta cuando las encadenadas a «Crear avances» fallaron o se
    cancelaron (los avances quedaron hechos y sin toneladas) o cuando las dejó obsoletas un cambio de K y no se quiere «Recalcular lo obsoleto». Parte **solo de lo ya creado**: el nombre del plan y la
    partida salen de los ajustes de ``res.advances`` (:func:`_advances_of`), no de un cálculo en memoria. Empieza ``res.advance_tonnage`` en la revisión abierta de la versión, **sustituyendo** a la hecha
    del mismo plan si la hay, y la completa (:func:`advance_tonnage_run`); el último ``Progress`` lleva el :class:`StoredAdvanceTonnage`. **No prepara los avances, no calibra, no cubica ni toca ninguna
    superficie.** **Nada se hace hasta el primer paso**; cerrar los pasos o un fallo dejan la operación «cancelada» o «fallida» y lo hecho como estaba. Al llamar, sin escribir nada:
    ``res.advance_not_created`` si el plan no tiene avances creados en la versión y ``VersionError`` si la versión no existe."""
    if not isinstance(code, str) or not code.strip():
        raise ValueError(f"el código de un plan es un texto con contenido, no {code!r}")
    name, start, version_uid = _advances_of(project, code, version)
    return _ask(project, code, name, start, version_uid, step_budget(budget_s))


def _ask(project: StoreProject, code: str, name: str, start: str | None, version: str, budget_s: float) -> Iterator[Progress]:
    """Los pasos de empezar ``res.advance_tonnage`` del plan ``code`` (sustituyendo a la anterior hecha) y completarla: lo común de :func:`chain_tonnage_steps` y :func:`request_tonnage_steps`."""
    previous = previous_advance_tonnage(project, code, version=version)
    handle = begin_advance_tonnage(project, code=code, name=name, start=start, version=version, supersedes=previous)
    try:
        steps = advance_tonnage_run(project, handle, budget_s=budget_s)
        with closing(steps):
            yield from steps
    except GeneratorExit:
        raise  # ResultWriter dejó la operación «cancelada»
    except BaseException as error:
        _fail_if_running(project, handle, error)
        raise


def _fail_if_running(project: StoreProject, handle: OperationHandle, error: BaseException) -> None:
    """Si la operación sigue «en curso» (un fallo antes de que el escritor de los resultados la tomara), «fallida» con su motivo; si no, ya la cerró quien debía."""
    try:
        with project.read() as conn:
            row = conn.execute("SELECT status FROM gb_operation WHERE uid = ?", (handle.uid,)).fetchone()
        if row is not None and row[0] == OperationStatus.RUNNING:
            handle.fail(failure_reason(error))
    except (GeoblenderError, OSError, sqlite3.Error):
        pass


def create_with_tonnage_steps(project: StoreProject, calculation: Any, *, name: str | None = None, decided_by: str | None = None, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """**Crear los avances y encadenar las toneladas** (RF-022-25, plan 022 §5.3.2: «tras el commit, la orden encadena ``res.advance_tonnage``»): los pasos de
    :func:`~reserves.advance_create.create_advances_steps` (la mitad de la barra: crear no cambia) y, tras confirmar los avances, los de :func:`chain_tonnage_steps`. El último ``Progress`` (hecho = total) lleva
    el :class:`ChainedAdvances`: los avances y las toneladas, o los avances y el rechazo que impidió las toneladas (``failure``; los avances **no se deshacen**). Los rechazos de crear, al llamar, son los de
    ``create_advances_steps`` y nada se escribe. Cerrar los pasos antes de confirmar los avances no deja nada; después, deja los avances y las toneladas «canceladas»."""
    steps = create_advances_steps(project, calculation, name=name, decided_by=decided_by)
    return _create_chain(project, steps, step_budget(budget_s))


_FOLLOWING = (GeoblenderError, sqlite3.Error, OSError, ValueError)
"""Lo que no se traga: los rechazos para la persona y los fallos del disco y de la base que las toneladas dejan en ``ChainedAdvances.failure``; un error del programa (``RuntimeError``…) sigue."""


def _create_chain(project: StoreProject, steps: Any, budget_s: float) -> Iterator[Progress]:
    created: CreatedAdvances | None = None
    with closing(steps):
        for step in steps:
            if isinstance(step.result, CreatedAdvances):
                created = step.result
            else:
                yield Progress(step.phase, step.done * _SPLIT // max(step.total, 1), _TOTAL, step.message)
    assert created is not None  # inalcanzable: el último paso lleva lo creado
    tonnage: StoredAdvanceTonnage | None = None
    failure: BaseException | None = None
    follow = chain_tonnage_steps(project, created, budget_s=budget_s)
    try:
        with closing(follow):  # type: ignore[type-var]
            for step in follow:
                if isinstance(step.result, StoredAdvanceTonnage):
                    tonnage = step.result
                else:
                    yield Progress(step.phase, _SPLIT + step.done * (_TOTAL - _SPLIT) // max(step.total, 1), _TOTAL, step.message)
    except _FOLLOWING as error:
        failure = error
    message = f"Avances «{created.name}» creados" + (f" y toneladas: {tonnage.message}" if tonnage is not None else f"; faltan las toneladas: {failure}")
    yield Progress(_PHASE, _TOTAL, _TOTAL, message, result=ChainedAdvances(created, tonnage, failure))


# --- Recalcular ----------------------------------------------------------------------------------------------------------------------------


def recompute_advance_tonnage(request: RecomputeRequest, *, budget_s: float = STEP_BUDGET_S) -> tuple[OperationHandle, Iterator[Progress]]:
    """Repite la operación ``res.advance_tonnage`` de ``request`` («Recalcular lo obsoleto», RF-008-26; :func:`~reserves.store.recompute_run`; spec 022, T33; RF-022-25, P-8): empieza la operación nueva, que
    **sustituye** a la anterior en la revisión abierta de **su** versión con **los mismos ajustes** (el código del plan, su nombre y la partida) y lo que lee **hoy** —la tabla ``res_adv_`` vigente, las
    tablas del plan, las superficies declaradas por el plan de hoy y la columna—, con los parámetros resueltos de nuevo al empezar (un K cambiado solo en V01 se lee de V01), y devuelve su
    ``OperationHandle`` «en curso» y sus pasos (:func:`advance_tonnage_run`), que avanza quien la llama; el último ``Progress`` lleva el :class:`StoredAdvanceTonnage`. **No prepara los avances, no calibra, no
    cubica ni toca ninguna superficie**: cambiar un K solo rehace esto.

    Al llamar, sin empezar nada: ``TypeError`` si no es una ``RecomputeRequest``; ``ValueError`` si no es de ``res.advance_tonnage``, falta la versión o sus ajustes no llevan el código del plan; los de
    :func:`begin_advance_tonnage` (el plan que ya no existe, ``res.materials_missing``, los de la procedencia)."""
    if not isinstance(request, RecomputeRequest):
        raise TypeError(f"se recalcula una RecomputeRequest, no {request!r}")
    if request.op_type != declared.ADVANCE_TONNAGE:
        raise ValueError(f"recompute_advance_tonnage repite {declared.ADVANCE_TONNAGE}, no «{request.op_type}»")
    if not request.version:
        raise ValueError("unas toneladas de los avances son de una versión: la petición de recalcular lleva su uid")
    code, name = settings_of(request.settings)
    start = request.settings.get("start")
    project: StoreProject = request.project  # type: ignore[assignment]
    handle = begin_advance_tonnage(project, code=code, name=name, start=start if isinstance(start, str) else None, version=str(request.version), supersedes=request.operation_uid,
                                   group_uid=request.group_uid)
    return handle, _guarded(project, handle, step_budget(budget_s))


def _guarded(project: StoreProject, handle: OperationHandle, budget_s: float) -> Iterator[Progress]:
    """Los pasos de ``handle`` con la operación cerrada «fallida» si algo falla antes de que el escritor la tome."""
    try:
        steps = advance_tonnage_run(project, handle, budget_s=budget_s)
        with closing(steps):
            yield from steps
    except GeneratorExit:
        raise
    except BaseException as error:
        _fail_if_running(project, handle, error)
        raise


# --- Reproducir con lo congelado -------------------------------------------------------------------------------------------------------------


def _read(item: FrozenInput, read: Any) -> Any:
    """Lo que da ``read(conexión, tabla)`` de la tabla congelada ``item`` (de solo lectura)."""
    layer = item.settings.get("layer")
    if not isinstance(layer, str) or not layer:
        raise ValueError(f"la entrada congelada «{item.name}» no dice su tabla (layer)")
    with GpkgConnection.open_read(Path(item.files["main"])) as gpkg:
        return read(gpkg.connection, layer)


def frozen_tonnage_steps(request: ReproduceRequest, *, crs: CrsRef, vertical: VerticalRef, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de pesar los avances de ``request`` (la ``ReproduceRequest`` de ``res.advance_tonnage``) con lo **congelado** y sin proyecto (RF-009-11): la tabla de los avances, la columna, las tablas del plan
    (de ahí, los periodos y los rellenos), la partida y las superficies declaradas (su GeoTIFF congelado) y los parámetros congelados (densidad, K y porcentajes); el cálculo es **el mismo**
    (:func:`weigh_steps`, y la misma capacidad por bandas). El último ``Progress`` lleva el :class:`~reserves.advance_tonnage.AdvanceTonnage`. ``ValueError`` al llamar si no es de este tipo o sus ajustes no
    llevan el código; al avanzar, si falta lo congelado que usó."""
    if not isinstance(request, ReproduceRequest):
        raise TypeError(f"se reproduce una ReproduceRequest, no {request!r}")
    if request.op_type != declared.ADVANCE_TONNAGE:
        raise ValueError(f"esta función reproduce {declared.ADVANCE_TONNAGE}, no «{request.op_type}»")
    code, name = settings_of(request.settings)
    return _frozen(request, code, name, crs, vertical, step_budget(budget_s))


def _frozen(request: ReproduceRequest, code: str, name: str, crs: CrsRef, vertical: VerticalRef, budget_s: float) -> Iterator[Progress]:
    yield Progress(_PHASE, 0, _TOTAL, f"Toneladas de los avances «{name}»: leyendo lo congelado…")
    rows = _read(request.input(declared.ADVANCES_ROLE), read_advance_rows)
    column = _read(request.input(declared.MATERIALS_ROLE), read_column)
    if column is None:
        raise ResError("res.materials_missing", obj="Columna de materiales", field="units", value=0)
    plan = advance_frozen._plan(request, code)
    start: SurfaceSource | None = None
    fills: dict[str, SurfaceSource] = {}
    if plan.fills:
        item = request.input(START)
        start = grid_source(item.files["main"], name=item.name or name, crs=crs, vertical=vertical)
        for fill in plan.fills:
            found = request.input(declared.advance_fill_role(fill.code))
            fills[fill.code] = grid_source(found.files["main"], name=found.name or fill.surface, crs=crs, vertical=vertical)
            check_pair(start, fills[fill.code])
    yield Progress(_PHASE, _READ, _TOTAL, f"Toneladas de los avances «{name}»: lo congelado leído…")
    base, width = _CAPACITY
    capacity = _capacities(plan, start, fills)
    with closing(capacity):
        while True:
            try:
                fraction = next(capacity)
            except StopIteration as stop:
                capacities: tuple[FillCapacity, ...] = stop.value
                break
            yield Progress(_PHASE, _mark(base, width, fraction), _TOTAL, f"Midiendo la capacidad de lo declarado de «{name}»…")
    periods = {item.code: item.shown for item in plan.periods}
    values = {key: value for key, (value, _unit) in request.params.items()}
    tonnage = yield from _weighing(weigh_steps(code, periods, rows, column, values, capacities, budget_s=budget_s), name)
    yield Progress(_PHASE, _TOTAL, _TOTAL, f"Toneladas de los avances «{name}» reproducidas", result=tonnage)
