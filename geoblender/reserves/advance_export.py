# SPDX-License-Identifier: GPL-3.0-or-later
"""Exportar las cifras de un plan de avances (spec 022, T36; HU-022-5; RF-022-27; RF-011-24; RF-008-15, RF-008-30 y RF-008-31; plan 022 §5.1 y §5.2.3; D-11 de la 022 y D-29 de la 011).

Exportar **no es una operación** (D-29), como la exportación de la 011 (:mod:`reserves.export`): el CSV se escribe desde lo registrado, también con el proyecto en solo lectura (fuera de él) y desde una
versión que ya no es editable; nada se registra. Da **dos cosas** (RF-022-27):

- **Los datos tipo informe** (:class:`PlanReportData`, de :func:`plan_export`): cada valor (:class:`ReportValue`) es una fila de las tablas de los avances (``res_adv_``) o de las toneladas
  (``res_atn_``) o una cifra de la base de datos que ninguna tabla recoge (posiciones, fechas, objetivos, diferencias, años, momentos), con su **clave** (la de su cifra o, si no la tiene, el nombre de
  su dato), su **ámbito** (el plan, el avance o ``until`` —el acumulado—, el frente, la fase o ``outside``, la rodaja, la unidad y el componente), su **valor float64 exacto**, su unidad de
  ``core.units``, su **tipo** (CALCULADO), sus **marcas** de hoy (RF-008-31: «depende de una hipótesis», «depende de un valor sin confirmar», «obsoleta») y su **procedencia** (la operación y su revisión):
  los leerán los planos (R-57) y los informes (R-59) sin teclear ningún número. Se leen en una instantánea, en el orden de las tablas y de las cifras, y mismas entradas dan los mismos datos
  (:attr:`ReportValue.origin`: ``table``, ``figure`` o ``derived``). Lo **derivado** (nunca una cifra de la operación) es solo lo que las tablas no traen y el resumen por etapa pide: la suma de las fases de cada
  frente y su relación estéril/útil (con su nota), los años acumulados y el **balance** de cada periodo (:data:`BALANCE`: capacidad de lo declarado − estéril × K acumulado, m³; **negativo = déficit**,
  que es ``res.deficit_m3``).
- **El CSV** (:func:`csv_rows`, :func:`csv_bytes`, :func:`write_plan_csv`) para Excel en español, **con el mismo formato que el de la 011** (UTF-8 con BOM, «;», CRLF, coma decimal sin separador de miles ni
  exponente, el decimal más corto que vuelve al mismo float64): la cabecera (una fila por dato: el plan, el proyecto, la versión y la revisión, cada operación, cada superficie con su nombre y el hash de
  contenido que consumió, cada parámetro con su valor, su unidad, su tipo, «sin confirmar» y su ámbito, la fecha de la exportación y la versión de Geoblender) y cuatro secciones, cada una tras una fila
  vacía, con su título y sus columnas: **el resumen por etapa** (:data:`ANNEX_HEADER`: por periodo y por acumulado, por el total, cada frente y cada fase, una fila de resumen —total, estéril, útil, años,
  relleno, estéril × K, balance y E/U— y una por litología con su V, su V esponjado y su peso), **los avances** (:data:`ADVANCES_HEADER`: la posición de cada frente, lo alcanzado, el objetivo y su
  diferencia, la fecha de fin ``AAAA-MM-DD`` y los años), **las áreas a dos estados por fase** (:data:`AREAS_HEADER`, en m² y en hectáreas: el mismo valor) y **las cifras** (:data:`FIGURES_HEADER`: todos
  los datos tipo informe, uno por fila, con su tipo, su unidad, sus marcas y su procedencia). Los vértices de las fases tienen su CSV (T09).

**El destino** y la escritura, los de la 011 (:func:`~reserves.export.check_target`: la extensión, ``exports/`` dentro del proyecto, ni sobre una entrada ni en la carpeta de su fuente ni en una de solo
lectura —RF-008-15—, un fichero que existe solo con ``overwrite``; por un temporal con ``fsync`` y ``os.replace``): :func:`write_plan_csv_steps` los comprueba **al llamar**, antes de escribir nada, y
cerrar los pasos a mitad no deja ni el destino ni su temporal. Python puro (nivel 10).
"""

from __future__ import annotations

import csv
import datetime
import io
import json
import math
import os
import sqlite3
from collections.abc import Generator, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ..core.i18n import format_number, translate
from ..core.params.model import ParamKind
from ..core.paths import ReadOnlyDirs
from ..core.provenance.figures import ScopeValue
from ..core.units import DIMENSIONLESS, UNITS, symbol
from ..core.timeutil import format_utc
from ..core.versions.model import Version
from ..gis.provenance import dataset_slug
from . import export as cubication
from . import provenance as declared
from .advance_figures import AREA_QUANTITIES, M2_PER_HA, AdvanceRow
from .advance_layer import MDT_QUANTITIES
from .advance_tonnage import ACCUMULATED, TONNAGE_QUANTITIES
from .advance_tonnage_op import read_advance_rows
from .cause_text import operation_cause
from .export import ENCODING, LINE_END, SEPARATOR, ExportProject, UsedInput, UsedOperation, UsedParameter
from .materials import read_column
from .messages import MESSAGES, ResError, render
from .plan_store import read_plan
from .table import DECIMALS, QUANTITIES, quantity_text
from .volumes import OUTSIDE_SCOPE

__all__ = [
    "ADVANCES_HEADER",
    "ANNEX_HEADER",
    "AREAS_HEADER",
    "BALANCE",
    "FIGURES_HEADER",
    "FRONT_NOTE",
    "ORIGIN_DERIVED",
    "ORIGIN_FIGURE",
    "ORIGIN_TABLE",
    "SECTION_ADVANCES",
    "SECTION_ANNEX",
    "SECTION_AREAS",
    "SECTION_FIGURES",
    "STATE_ROW",
    "STATE_STALE",
    "Lithology",
    "PlanExport",
    "PlanFront",
    "PlanHeader",
    "PlanPhase",
    "PlanReportData",
    "PlanStage",
    "ReportValue",
    "csv_bytes",
    "csv_rows",
    "plan_export",
    "stale_cause",
    "write_plan_csv",
    "write_plan_csv_steps",
]

LANGUAGE = cubication.LANGUAGE
CALCULATED = cubication.CALCULATED
JOIN = cubication.JOIN
ORIGIN_TABLE = "table"
ORIGIN_FIGURE = "figure"
ORIGIN_DERIVED = "derived"
"""De dónde sale un valor: una fila de ``res_adv_`` o ``res_atn_``, una cifra de la base de datos que las tablas no recogen o un cálculo del propio informe (lo derivado)."""
BALANCE = "balance_m3"
"""La clave del balance de un periodo (derivado): la capacidad de lo declarado menos el estéril × K acumulado, en m³; negativo, déficit."""
FRONT_NOTE = "suma de las fases del frente"
"""La nota de lo derivado de cada frente: lo suma de sus fases (las tablas dan el total y cada fase, no cada frente)."""
_YEARS = "res.advance_years"
_END_DATE = "res.advance_end_date"
_CAPACITY = TONNAGE_QUANTITIES["capacity_m3"].figure or "res.capacity_m3"
_SWOLLEN = TONNAGE_QUANTITIES["waste_swollen_m3"].figure or "res.waste_swollen_m3"
_NO_USEFUL = "res.note_no_useful"
_NET = "res.advance_net_m3"
_BASE_SCOPE = ("plan", "advance", "until", "front", "phase", "outside", "bench_z0", "bench_z1", "unit", "component")
_ADDITIVE = ("res.total_t", "res.useful_m3", "res.waste_m3", "res.useful_t", "res.waste_t", _SWOLLEN)
"""Lo que se suma de las fases de un frente."""
_TOTAL, _NONE = "Todos", "Sin frente"
_ALL_PHASES = "Todas"
_YES_NO = ("no", "sí")
_ORIGINS = {ORIGIN_TABLE: "tabla", ORIGIN_FIGURE: "cifra", ORIGIN_DERIVED: "derivada"}
_MDT_STEPS = {"start": "partida", "excavation": "excavación", "fill": "relleno", "dump": "escombrera", "restoration": "restauración", "net": "neto"}

STATE_ROW = "Estado del plan"
STATE_STALE = "Obsoleto"
"""La fila de la cabecera del CSV de un plan **obsoleto** (RF-022-27, DIFF-022i): «Estado del plan; Obsoleto; cambió …». Un plan al día no la lleva (el formato de las demás filas no cambia)."""
SECTION_ANNEX = "Resumen por etapa"
SECTION_ADVANCES = "Avances por frente"
SECTION_AREAS = "Superficies a dos estados por fase"
SECTION_FIGURES = "Cifras del plan"
ANNEX_HEADER: tuple[str, ...] = (
    "Etapa", "Fecha de fin", "Acumulado", "Frente", "Fase", "Litología", "Componente", "Nombre", "V (m³ in situ)", "V esponjado (m³)", "Peso (t)", "Total (t)", "Estéril (m³ in situ)", "Estéril (t)",
    "Útil (m³ in situ)", "Útil (t)", "Años", "Relleno: capacidad (m³)", "Estéril × K (m³)", "Balance (m³)", "E/U (m³/m³)", "E/U (t/t)", "Tipo", "Marcas", "Nota",
)
"""Las columnas del resumen por etapa (D-11): litología, V, V esponjado, peso; total, estéril, útil, años, relleno, balance y E/U (m³/m³ y t/t)."""
ADVANCES_HEADER: tuple[str, ...] = ("Etapa", "Frente", "Fecha de fin", "Años", "Posición (m)", "Alcanzado", "Objetivo", "Unidad del objetivo", "Diferencia con el objetivo (%)", "Tipo", "Marcas")
AREAS_HEADER: tuple[str, ...] = ("Etapa", "Fase", "Afectada (m²)", "Afectada (ha)", "Restaurada (m²)", "Restaurada (ha)", "No afectada (m²)", "No afectada (ha)", "Superficie de la fase (m²)", "Tipo", "Marcas")
FIGURES_HEADER: tuple[str, ...] = (
    "Origen", "Operación", "Revisión", "Clave del dato", "Dato", "Etapa", "Hasta la etapa", "Frente", "Fase", "Cota inferior de la rodaja (m)", "Cota superior de la rodaja (m)", "Unidad", "Componente",
    "Otro ámbito", "Valor", "Unidad de medida", "Tipo", "Marcas", "Nota",
)

_KEYS: dict[str, str] = {}
_LABELS: dict[str, str] = {}
for _quantities in (QUANTITIES, AREA_QUANTITIES, TONNAGE_QUANTITIES):
    for _item in _quantities.values():
        _KEYS[_item.name] = _item.figure or _item.name
        _LABELS[_item.figure or _item.name] = translate(LANGUAGE, _item.label) if _item.label else _item.name
_KEYS["mdt_net_m3"] = _NET
_DECIMALS: Mapping[str, int] = MappingProxyType({**DECIMALS, "ha": 2, "d": 0, "yr": 2})
"""Los decimales con que se **presenta** cada unidad (UI-07): los de las tablas de la 011 y los de las hectáreas, los días y los años."""


# --- Los datos tipo informe ------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ReportValue:
    """Un valor de un plan (véase el módulo): su ``key`` (la de su cifra o el nombre de su dato), su nombre en español (``label``), su ``scope``, su ``value`` (float64 exacto; ``None`` si no se puede
    dar, con sus ``notes``: códigos de ``reserves.messages`` o un texto), la ``unit`` (código de ``core.units``), su ``kind`` (CALCULADO), sus ``marks`` de hoy, la ``operation`` (uid) que lo produjo y su
    ``revision`` («V01.r1») y su ``origin``."""

    key: str
    label: str
    scope: Mapping[str, ScopeValue]
    value: float | None
    unit: str
    kind: str
    marks: tuple[str, ...]
    operation: str
    revision: str
    origin: str
    notes: tuple[str, ...] = ()

    def text(self) -> str:
        """El valor como se lee en la presentación (UI-07): con los decimales de su unidad, el separador de miles y la coma decimal del idioma de Geoblender y el símbolo de su unidad; el valor
        guardado no se redondea. ``""`` si no se puede dar."""
        if self.value is None:
            return ""
        return _shown(self.value, self.unit)


def _shown(value: float, unit: str) -> str:
    if unit in DECIMALS:
        return quantity_text(value, unit)
    decimals = _DECIMALS.get(unit)
    text = repr(value) if decimals is None else format_number(value, decimals)
    return text if unit == DIMENSIONLESS or unit not in UNITS else f"{text} {symbol(unit)}"


def _key_of(scope: Mapping[str, ScopeValue]) -> tuple[tuple[str, ScopeValue], ...]:
    return tuple(sorted(scope.items()))


@dataclass(frozen=True, slots=True)
class PlanReportData:
    """Los datos tipo informe de un plan (``plan``: su código): sus ``values``, en el orden de las tablas de los avances, las de las toneladas, las cifras y lo derivado."""

    plan: str
    values: tuple[ReportValue, ...]

    def select(self, key: str, /, *, benches: bool = False, **scope: ScopeValue | None) -> tuple[ReportValue, ...]:
        """Los valores de la clave ``key`` cuyo ámbito tiene cada ``nombre=valor`` de ``scope`` (``None``: el ámbito **no** lo tiene), en su orden. Sin ``benches`` quedan fuera los de una rodaja
        (``bench_z0`` y ``bench_z1``), salvo que se pida una."""
        found = []
        for item in self.values:
            if item.key != key:
                continue
            if not benches and "bench_z0" not in scope and "bench_z1" not in scope and ("bench_z0" in item.scope or "bench_z1" in item.scope):
                continue
            if all((name not in item.scope) if wanted is None else item.scope.get(name) == wanted for name, wanted in scope.items()):
                found.append(item)
        return tuple(found)


@dataclass(frozen=True, slots=True)
class PlanStage:
    """Una etapa del plan (un periodo): su código, su nombre, la fecha de fin (``AAAA-MM-DD``: el inicio del plan más los días de ``res.advance_end_date``; ``""`` si no se sabe) y sus años."""

    code: str
    name: str
    end_date: str
    years: float | None


@dataclass(frozen=True, slots=True)
class PlanFront:
    """Un frente del plan: su código y su nombre."""

    code: str
    name: str


@dataclass(frozen=True, slots=True)
class PlanPhase:
    """Una fase de las tablas (``name``: su dominio; ``""``, «Fuera de los dominios») y el código de su frente (``—``: ninguno)."""

    name: str
    front: str


@dataclass(frozen=True, slots=True)
class Lithology:
    """Una litología del resumen por etapa: la unidad de la columna de materiales (su código), el componente (``None``: la unidad entera) y su nombre."""

    unit: str
    component: str | None
    name: str


@dataclass(frozen=True, slots=True)
class PlanHeader:
    """La cabecera del CSV (véase el módulo): el plan (``plan``, ``name``), el proyecto, la versión y su estado, la revisión y el suyo, las operaciones, lo que consumieron y los parámetros que leyeron,
    cuándo se exporta (UTC) y con qué Geoblender; y, si el plan está **obsoleto** (RF-022-25), la causa en el idioma del CSV (:attr:`stale`: «cambió Producción anual del plan, en toneladas»; ``""`` si
    está al día; DIFF-022i)."""

    plan: str
    name: str
    project: str
    version: str
    version_status: str
    revision: str
    revision_state: str
    operations: tuple[UsedOperation, ...]
    inputs: tuple[UsedInput, ...]
    parameters: tuple[UsedParameter, ...]
    exported_at: str
    geoblender_version: str
    stale: str = ""


@dataclass(frozen=True, slots=True)
class PlanExport:
    """Lo que escribe el CSV de un plan: su cabecera, los datos tipo informe (``report``) y la estructura del plan (``stages``, ``fronts``, ``phases``, ``lithologies`` y la ``magnitude`` de su
    objetivo, ``t`` o ``m3``)."""

    header: PlanHeader
    report: PlanReportData
    stages: tuple[PlanStage, ...]
    fronts: tuple[PlanFront, ...]
    phases: tuple[PlanPhase, ...]
    lithologies: tuple[Lithology, ...]
    magnitude: str

    @property
    def default_name(self) -> str:
        """El fichero que se propone (D-29): ``<plan>_<revisión>.csv``, con el código del plan en ASCII (``pl01_V01.r1.csv``), para ``exports/``."""
        return f"{dataset_slug(self.header.plan)}_{self.header.revision}{cubication.CSV_SUFFIXES[0]}"


# --- Leer lo registrado ----------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Source:
    """La operación que escribió un dato del plan: su uid, su revisión («V01.r1»), sus marcas de hoy y su procedencia."""

    uid: str
    revision: str
    marks: tuple[str, ...]
    link: Any


def _live(conn: sqlite3.Connection, family: str, plan: str, version: Version) -> Any:
    record = cubication._record(conn, family, plan, version)
    return record if record is not None and record.live else None


def _source(project: ExportProject, conn: sqlite3.Connection, record: Any, version: Version, language: str) -> _Source:
    link, marks = cubication._producer(project, conn, record, language)
    revision = cubication._revision_of(conn, link.uid)
    return _Source(link.uid, "" if revision is None else revision.label(version.code), marks, link)


def _label_of(key: str, quantity: str) -> str:
    found = _LABELS.get(key)
    if found is not None:
        return found
    step = MDT_QUANTITIES.get(quantity)
    if step is not None:
        what = {"m2": "área", "m3": "volumen"}.get(step[1], step[1]) if step[0] != "net" else "neto"
        return f"MDT del avance · {_MDT_STEPS[step[0]]}: {what}" if step[0] != "net" else "MDT del avance · neto"
    return quantity


def _scope_of(plan: str, entry: AdvanceRow) -> dict[str, ScopeValue]:
    """El ámbito de una fila de ``res_adv_`` o ``res_atn_`` (véase el módulo)."""
    row = entry.row
    scope: dict[str, ScopeValue] = {"plan": plan}
    if entry.advance.startswith(ACCUMULATED):
        scope["until"] = entry.advance.removeprefix(ACCUMULATED)
    else:
        scope["advance"] = entry.advance
    if entry.front not in ("*", "—"):
        scope["front"] = entry.front
    if row.domain == "":
        scope["outside"] = OUTSIDE_SCOPE
    elif row.domain != "*":
        scope["phase"] = row.domain
    for name, value in (("bench_z0", row.bench_z0), ("bench_z1", row.bench_z1), ("unit", row.unit), ("component", row.component)):
        if value is not None:
            scope[name] = value
    return scope


def _table_values(plan: str, rows: Iterable[AdvanceRow], source: _Source, seen: set[tuple[str, tuple[tuple[str, ScopeValue], ...]]], *, repeated: bool) -> list[ReportValue]:
    """Los valores de las filas de una tabla; ``repeated``: sin las de volumen que ya dio la tabla de los avances (las de las toneladas las repiten)."""
    found = []
    for entry in rows:
        row = entry.row
        key = _KEYS.get(row.quantity, row.quantity)
        scope = _scope_of(plan, entry)
        identity = (key, _key_of(scope))
        if repeated and row.quantity == "volume_m3" and identity in seen:
            continue
        seen.add(identity)
        found.append(ReportValue(key, _label_of(key, row.quantity), MappingProxyType(scope), None if row.value is None else float(row.value), row.unit_code, CALCULATED, source.marks, source.uid,
                                 source.revision, ORIGIN_TABLE, tuple(row.notes)))
    return found


def _figure_values(conn: sqlite3.Connection, source: _Source, covered: set[str]) -> list[ReportValue]:
    """Las cifras de la operación que las tablas no recogen (``covered``: las claves que sí), en el orden en que se registraron."""
    found = []
    for key, label, value, unit, kind, scope in conn.execute("SELECT key, label, value, unit, kind, scope FROM gb_figure WHERE operation_uid = ? ORDER BY rowid", (source.uid,)):
        if key in covered:
            continue
        found.append(ReportValue(str(key), str(label), MappingProxyType(json.loads(scope) if scope else {}), float(value), str(unit), str(ParamKind(kind)), source.marks, source.uid,
                                 source.revision, ORIGIN_FIGURE))
    return found


def _derived(plan: str, values: Sequence[ReportValue], stages: Sequence[str], layout: Sequence[PlanPhase], fronts: Sequence[str], tonnage: _Source | None,
             advances: _Source) -> list[ReportValue]:
    """Lo derivado (véase el módulo): las sumas y la relación estéril/útil de cada frente, los años acumulados y el balance de cada periodo."""
    index: dict[tuple[str, tuple[tuple[str, ScopeValue], ...]], ReportValue] = {}
    for item in values:
        index.setdefault((item.key, _key_of(item.scope)), item)

    def get(key: str, **scope: ScopeValue) -> ReportValue | None:
        return index.get((key, _key_of({"plan": plan, **scope})))

    found: list[ReportValue] = []
    if tonnage is not None:
        for stage in stages:
            for head in ("advance", "until"):
                for front in fronts:
                    phases = [item.name for item in layout if item.front == front and item.name != ""]
                    sums: dict[str, ReportValue] = {}
                    for key in _ADDITIVE:
                        parts = [get(key, **{head: stage}, front=front, phase=name) for name in phases]
                        known = [part for part in parts if part is not None and part.value is not None]
                        if not known or len(known) != len(parts):
                            continue
                        scope = {"plan": plan, head: stage, "front": front}
                        sums[key] = ReportValue(key, known[0].label, MappingProxyType(scope), math.fsum(part.value for part in known if part.value is not None), known[0].unit, CALCULATED,
                                                tonnage.marks, tonnage.uid, tonnage.revision, ORIGIN_DERIVED, (FRONT_NOTE,))
                    found.extend(sums.values())
                    for ratio, waste, useful in (("res.waste_ratio_m3", "res.waste_m3", "res.useful_m3"), ("res.waste_ratio_t", "res.waste_t", "res.useful_t")):
                        if waste not in sums or useful not in sums:
                            continue
                        top = sums[useful].value or 0.0
                        value = None if top <= 0.0 else (sums[waste].value or 0.0) / top
                        unit = "m3/m3" if ratio.endswith("m3") else "t/t"
                        scope = {"plan": plan, head: stage, "front": front}
                        found.append(ReportValue(ratio, _LABELS[ratio], MappingProxyType(scope), value, unit, CALCULATED, tonnage.marks, tonnage.uid, tonnage.revision, ORIGIN_DERIVED,
                                                 (FRONT_NOTE,) if value is not None else (FRONT_NOTE, _NO_USEFUL)))
    years = [get(_YEARS, advance=stage) for stage in stages]
    for number, stage in enumerate(stages):
        parts = years[:number + 1]
        if all(part is not None and part.value is not None for part in parts):
            total = math.fsum(part.value for part in parts if part is not None and part.value is not None)
            scope = {"plan": plan, "until": stage}
            found.append(ReportValue(_YEARS, "Años de los periodos hasta la etapa", MappingProxyType(scope), total, "yr", CALCULATED, advances.marks, advances.uid, advances.revision,
                                     ORIGIN_DERIVED, ("suma de los periodos",)))
    if tonnage is not None:
        for stage in stages:
            capacity, swollen = get(_CAPACITY, advance=stage), get(_SWOLLEN, until=stage)
            if capacity is None or capacity.value is None or swollen is None or swollen.value is None:
                continue
            scope = {"plan": plan, "advance": stage}
            found.append(ReportValue(BALANCE, "Balance de la capacidad y el estéril × K acumulado (negativo: déficit)", MappingProxyType(scope), capacity.value - swollen.value, "m3", CALCULATED,
                                     tonnage.marks, tonnage.uid, tonnage.revision, ORIGIN_DERIVED, ("capacidad − estéril × K acumulado",)))
    return found


_ROLES = {
    declared.ADVANCES_ROLE: "Tabla de los avances", declared.PHASES_ROLE: "Fases", declared.ADVANCE_RESTORED_ROLE: "Superficie restaurada", declared.ADVANCE_FIXED_ROLE: "Contornos fijados",
    "plan": "Plan", "plan_periods": "Periodos del plan", "plan_fronts": "Frentes del plan", "plan_fills": "Rellenos y escombreras del plan",
}
_PREFIXES = (("final_", "Superficie final del frente"), ("front_start_", "Capa de arranque del frente"), ("fill_", "Relleno o escombrera declarados"))


def _plan_inputs(links: Sequence[Any], units: Mapping[str, str], fronts: Mapping[str, str], fills: Mapping[str, str]) -> tuple[UsedInput, ...]:
    """Lo que consumieron las operaciones del plan, en su orden y sin repetir: cada dato con su papel en español y el hash de contenido que consumió."""
    found: dict[tuple[str, str, str], UsedInput] = {}
    for link in links:
        for item in link.consumed:
            role = item.role or ""
            label = _ROLES.get(role)
            if label is None:
                for prefix, text in _PREFIXES:
                    if role.startswith(prefix):
                        code = role.removeprefix(prefix)
                        names = fills if prefix == "fill_" else fronts
                        label = f"{text} «{names.get(code, code)}»" if prefix == "fill_" else f"{text} {names.get(code, code)}"
                        break
            if label is None:
                label = cubication._role_label(role, units)
            found.setdefault((role, item.name, item.content_sha256), UsedInput(role, label, item.name, item.content_sha256))
    return tuple(found.values())


def _stale_cause(conn: sqlite3.Connection, operations: Sequence[str], language: str) -> str:
    """La causa de que el plan esté obsoleto (DIFF-022i): lo que dice la 008 de cada operación suya que no está al día («Obsoleto: cambió Producción anual del plan, en toneladas»), **sin** el rótulo
    «Obsoleto: » (el aviso lo pone él, en su frase), una vez cada causa y en el idioma ``language``; ``""`` si todas están al día. Solo lee."""
    found: list[str] = []
    for uid in operations:
        cause = operation_cause(conn, uid, language)  # con los datos internos por su nombre de persona (T41; UI-08)
        if cause and cause not in found:
            found.append(cause)
    return "; ".join(found)


def stale_cause(project: ExportProject, plan: str, *, version: str, language: str = LANGUAGE) -> str:
    """La causa de que el plan ``plan`` de la versión ``version`` (uid o código) esté **obsoleto** en ``language`` («cambió Producción anual del plan, en toneladas»), o ``""`` si está al día o la versión
    no tiene sus avances: lo que avisa «Exportar el plan…» antes de escribir (RF-022-27, DIFF-022i). El plan está obsoleto si lo está la operación de sus avances o la de sus toneladas. Solo lee."""
    if not isinstance(plan, str) or not plan.strip():
        raise TypeError(f"un plan se indica por su código, no {plan!r}")
    if language not in cubication._PROJECT_SCOPES:
        raise ValueError(f"el idioma «{language}» no es de Geoblender: {', '.join(cubication._PROJECT_SCOPES)}")
    with project.read() as conn:
        found = cubication._version(conn, version)
        records = [_live(conn, family, plan, found) for family in (declared.ADVANCE_TABLE, declared.ADVANCE_TONNAGE_TABLE)]
        return _stale_cause(conn, [item.operation_uid for item in records if item is not None], language)


def plan_export(project: ExportProject, plan: str, *, version: str, language: str = LANGUAGE) -> PlanExport:
    """Lo que escribe el CSV del plan ``plan`` (su código) de la versión ``version`` (uid o código): sus datos tipo informe y su cabecera, leídos en una instantánea **sin escribir nada** (véase el
    módulo). ``ResError`` ``res.advance_grid_unknown`` si la versión no tiene los avances del plan; ``VersionError`` ``core.version_unknown`` si no existe; ``TypeError`` si ``plan`` no es un texto con
    contenido; ``ValueError`` con un idioma que no es de Geoblender (las marcas y el nombre de cada operación van en él: el CSV, en español)."""
    if not isinstance(plan, str) or not plan.strip():
        raise TypeError(f"un plan se indica por su código, no {plan!r}")
    if language not in cubication._PROJECT_SCOPES:
        raise ValueError(f"el idioma «{language}» no es de Geoblender: {', '.join(cubication._PROJECT_SCOPES)}")
    with project.read() as conn:
        found = cubication._version(conn, version)
        advances_record = _live(conn, declared.ADVANCE_TABLE, plan, found)
        if advances_record is None:
            raise ResError("res.advance_grid_unknown", obj=plan, field="plan", value=plan, version=found.code, kind="resultado")
        tonnage_record = _live(conn, declared.ADVANCE_TONNAGE_TABLE, plan, found)
        advances = _source(project, conn, advances_record, found, language)
        tonnage = None if tonnage_record is None else _source(project, conn, tonnage_record, found, language)
        seen: set[tuple[str, tuple[tuple[str, ScopeValue], ...]]] = set()
        adv_rows = read_advance_rows(conn, advances_record.locator)
        atn_rows = () if tonnage is None or tonnage_record is None else read_advance_rows(conn, tonnage_record.locator)
        values = _table_values(plan, adv_rows, advances, seen, repeated=False)
        if tonnage is not None:
            values += _table_values(plan, atn_rows, tonnage, seen, repeated=True)
        covered = {item.key for item in values}
        figures = _figure_values(conn, advances, covered)
        if tonnage is not None:
            figures += _figure_values(conn, tonnage, covered)
        column = read_column(conn)
        stored = read_plan(project, plan, conn=conn)  # type: ignore[arg-type]
        own = cubication._revision_of(conn, advances.uid)
        stale = _stale_cause(conn, [advances_record.operation_uid] + ([] if tonnage_record is None else [tonnage_record.operation_uid]), language)
    values += figures
    sources = [advances] + ([] if tonnage is None else [tonnage])
    links = [item.link for item in sources]
    units = {} if column is None else {unit.code: unit.name for unit in column.units}
    parts = {} if column is None else {(unit.code, item.code): item.name for unit in column.units for item in unit.components}
    settings = advances.link.settings
    name = str(settings.get("name") or (stored.shown if stored is not None else plan))
    parameters = cubication._parameters(links, found.code, language)
    start = next((item.value for item in parameters if item.key.endswith(".start_date") and isinstance(item.value, str)), stored.start_date if stored is not None else None)

    entries = adv_rows if not atn_rows else atn_rows
    stage_codes = [item.code for item in stored.periods] if stored is not None and stored.periods else list(dict.fromkeys(entry.advance for entry in adv_rows if not entry.advance.startswith(ACCUMULATED)))
    front_codes = [item.code for item in stored.fronts] if stored is not None and stored.fronts else list(dict.fromkeys(entry.front for entry in entries if entry.front not in ("*", "—")))
    layout = tuple(PlanPhase(domain, front) for domain, front in dict.fromkeys((entry.row.domain, entry.front) for entry in entries if entry.row.domain != "*"
                                                                               and not entry.advance.startswith(ACCUMULATED)))
    values += _derived(plan, values, stage_codes, layout, front_codes, tonnage, advances)
    end_days = {str(item.scope.get("advance")): item.value for item in figures if item.key == _END_DATE}
    years = {str(item.scope.get("advance")): item.value for item in figures if item.key == _YEARS}
    begin = datetime.date.fromisoformat(start) if isinstance(start, str) and start else None
    names = {item.code: item.shown for item in stored.periods} if stored is not None else {}
    stages = tuple(PlanStage(code, names.get(code, code), "" if begin is None or end_days.get(code) is None else (begin + datetime.timedelta(days=int(end_days[code] or 0))).isoformat(),
                             years.get(code)) for code in stage_codes)
    front_names = {item.code: item.shown for item in stored.fronts} if stored is not None else {}
    magnitude = "m3" if any(item.key == "res.advance_target_m3" for item in figures) else "t"
    lithologies = tuple(Lithology(unit, component, parts.get((unit, component), "") if component else units.get(unit, ""))
                        for unit, component in dict.fromkeys((entry.row.unit, entry.row.component) for entry in entries if entry.row.quantity == "in_situ_m3" and entry.row.unit is not None
                                                             and entry.row.domain == "*" and entry.row.bench_z0 is None and entry.row.bench_z1 is None
                                                             and not entry.advance.startswith(ACCUMULATED)))
    header = PlanHeader(plan, name, project.name, found.label, str(found.status), "" if own is None else own.label(found.code),
                        "" if own is None else cubication._REVISION_STATES.get(str(own.state), str(own.state)), _operations(sources, language), _plan_inputs(
                            links, units, front_names, {item.code: item.shown for item in stored.fills} if stored is not None else {}), parameters,
                        format_utc(project.clock.now()), str(project.session.geoblender_version), stale)
    return PlanExport(header, PlanReportData(plan, tuple(values)), stages, tuple(PlanFront(code, front_names.get(code, code)) for code in front_codes), layout, lithologies, magnitude)


def _operations(sources: Sequence[_Source], language: str) -> tuple[UsedOperation, ...]:
    return tuple(UsedOperation(item.uid, item.link.op_type, cubication._operation_label(item.link.op_type, language), item.revision, item.link.finished_at, item.link.geoblender_version, item.marks)
                 for item in sources)


# --- El CSV ----------------------------------------------------------------------------------------------------------------------------


def _text(value: float | None) -> str:
    return "" if value is None else cubication._number(float(value))


class _Cells:
    """Los valores de los datos tipo informe por clave y ámbito, y lo que dice cada fila del CSV de los que usó: sus marcas y sus notas, sin repetir."""

    def __init__(self, values: Iterable[ReportValue]) -> None:
        self.index: dict[tuple[str, tuple[tuple[str, ScopeValue], ...]], ReportValue] = {}
        for item in values:
            self.index.setdefault((item.key, _key_of(item.scope)), item)
        self.marks: list[str] = []
        self.notes: list[str] = []

    def begin(self) -> None:
        self.marks, self.notes = [], []

    def get(self, key: str, scope: Mapping[str, ScopeValue]) -> str:
        item = self.index.get((key, _key_of(scope)))
        if item is None:
            return ""
        self.marks += [mark for mark in item.marks if mark not in self.marks]
        self.notes += [note for note in item.notes if note not in self.notes]
        return _text(item.value)

    def tail(self) -> tuple[str, str, str]:
        """El tipo, las marcas y las notas (en español) de la fila."""
        return CALCULATED, JOIN.join(self.marks), JOIN.join(_note(code) for code in self.notes)

    def value(self, key: str, scope: Mapping[str, ScopeValue]) -> ReportValue | None:
        return self.index.get((key, _key_of(scope)))

    def text(self, key: str, scope: Mapping[str, ScopeValue]) -> str:
        """El valor como celda, sin anotar marcas ni notas."""
        item = self.index.get((key, _key_of(scope)))
        return "" if item is None else _text(item.value)


def _note(code: str) -> str:
    return render(code, language=LANGUAGE) if code in MESSAGES else code


def _annex_rows(export: PlanExport, cells: _Cells) -> list[tuple[str, ...]]:
    plan = export.report.plan
    fronts = {item.code: item.name for item in export.fronts}
    scopes: list[tuple[str, str, dict[str, ScopeValue], bool]] = [(_TOTAL, _ALL_PHASES, {}, True)]
    for front in export.fronts:
        phases = [item for item in export.phases if item.front == front.code and item.name != ""]
        if phases:
            scopes.append((front.name, _ALL_PHASES, {"front": front.code}, False))
        scopes += [(front.name, item.name, {"front": front.code, "phase": item.name}, True) for item in phases]
    for item in export.phases:
        if item.front not in fronts:
            scopes.append((_NONE, OUTSIDE_SCOPE if item.name == "" else item.name, {"outside": OUTSIDE_SCOPE} if item.name == "" else {"phase": item.name}, True))
    rows: list[tuple[str, ...]] = []
    for stage in export.stages:
        for cumulative in (False, True):
            head = "until" if cumulative else "advance"
            for front_label, phase_label, extra, with_lithologies in scopes:
                base: dict[str, ScopeValue] = {"plan": plan, head: stage.code, **extra}
                lead = (stage.name, stage.end_date, _YES_NO[cumulative], front_label, phase_label)
                total = not extra
                cells.begin()
                summary = [
                    cells.get("res.total_t", base), cells.get("res.waste_m3", base), cells.get("res.waste_t", base), cells.get("res.useful_m3", base), cells.get("res.useful_t", base),
                    cells.get(_YEARS, base) if total else "", cells.get(_CAPACITY, base) if total and not cumulative else "", cells.get(_SWOLLEN, base),
                    cells.get(BALANCE, base) if total and not cumulative else "", cells.get("res.waste_ratio_m3", base), cells.get("res.waste_ratio_t", base),
                ]
                rows.append((*lead, "", "", "", "", "", "", summary[0], *summary[1:], *cells.tail()))
                if not with_lithologies:
                    continue
                for item in export.lithologies:
                    cells.begin()
                    where: dict[str, ScopeValue] = {**base, "unit": item.unit}
                    if item.component is not None:
                        where["component"] = item.component
                    amounts = (cells.get("in_situ_m3", where), cells.get("res.unit_swell_m3", where), cells.get("res.unit_t", where))
                    rows.append((*lead, item.unit, item.component or "", item.name, *amounts, *([""] * 11), *cells.tail()))
    return rows


def _advances_rows(export: PlanExport, cells: _Cells) -> list[tuple[str, ...]]:
    plan, magnitude = export.report.plan, export.magnitude
    rows = []
    for stage in export.stages:
        for front in export.fronts:
            scope: dict[str, ScopeValue] = {"plan": plan, "front": front.code, "advance": stage.code}
            cells.begin()
            found = (cells.get("res.advance_position_m", scope), cells.get(f"res.advance_reached_{magnitude}", scope), cells.get(f"res.advance_target_{magnitude}", scope),
                     cells.get("res.advance_diff_pct", scope))
            if not any(found):
                continue
            years = cells.get(_YEARS, {"plan": plan, "advance": stage.code})
            kind, marks, _notes = cells.tail()
            rows.append((stage.name, front.name, stage.end_date, years, found[0], found[1], found[2], symbol(magnitude), found[3], kind, marks))
    return rows


def _phase_scope(item: PlanPhase) -> dict[str, ScopeValue]:
    """El ámbito de una fase en las tablas: su nombre y, si es de un frente, el frente."""
    return {"phase": item.name} if item.front == "—" else {"front": item.front, "phase": item.name}


def _areas_rows(export: PlanExport, cells: _Cells) -> list[tuple[str, ...]]:
    plan = export.report.plan
    rows = []
    keys = [AREA_QUANTITIES[name].figure or name for name in ("affected_m2", "restored_m2", "unaffected_m2")]
    for stage in export.stages:
        for label, extra in ((_ALL_PHASES, {}), *((item.name, _phase_scope(item)) for item in export.phases if item.name != "")):
            scope: dict[str, ScopeValue] = {"plan": plan, "advance": stage.code, **extra}
            found = [cells.value(key, scope) for key in keys]
            if all(item is None or item.value is None for item in found):
                continue
            cells.begin()
            columns: list[str] = []
            for key, item in zip(keys, found, strict=True):
                cells.get(key, scope)
                columns += [cells.text(key, scope), "" if item is None or item.value is None else _text(item.value / M2_PER_HA)]
            whole = cells.get("phase_area_m2", scope)
            kind, marks, _notes = cells.tail()
            rows.append((stage.name, label, *columns, whole, kind, marks))
    return rows


def _scope_cells(scope: Mapping[str, ScopeValue]) -> tuple[str, ...]:
    other = "; ".join(f"{name}={value}" for name, value in scope.items() if name not in _BASE_SCOPE)
    low, high = scope.get("bench_z0"), scope.get("bench_z1")
    return (str(scope.get("advance", "")), str(scope.get("until", "")), str(scope.get("front", "")), str(scope.get("phase", scope.get("outside", ""))), "" if low is None else _text(float(low)),
            "" if high is None else _text(float(high)), str(scope.get("unit", "")), str(scope.get("component", "")), other)


def _figure_rows(export: PlanExport) -> list[tuple[str, ...]]:
    labels = {item.uid: item.label for item in export.header.operations}
    rows = []
    for item in export.report.values:
        stage, until, front, phase, low, high, unit, component, other = _scope_cells(item.scope)
        rows.append((_ORIGINS[item.origin], labels.get(item.operation, ""), item.revision, item.key, item.label, stage, until, front, phase, low, high, unit, component, other, _text(item.value),
                     symbol(item.unit) if item.unit in UNITS else item.unit, item.kind, JOIN.join(item.marks), JOIN.join(_note(code) for code in item.notes)))
    return rows


def csv_rows(export: PlanExport) -> list[tuple[str, ...]]:
    """Las filas del CSV de ``export`` como textos (véase el módulo): la cabecera y las cuatro secciones (cada una, tras una fila vacía, con su título y sus columnas)."""
    header = export.header
    found: list[tuple[str, ...]] = [
        ("Plan de avances", header.name, header.plan),
        ("Proyecto", header.project),
        ("Versión", header.version, header.version_status),
        ("Revisión", header.revision, header.revision_state),
    ]
    if header.stale:  # un plan al día no lleva esta fila; uno obsoleto, sí, con su causa: sus cifras son las de la última vez que se calcularon (DIFF-022i)
        found.append((STATE_ROW, STATE_STALE, header.stale))
    found += [("Operación", item.label, item.revision, cubication._local(item.finished_at), item.geoblender_version) for item in header.operations]
    found += [("Entrada", item.label, item.dataset, item.content_sha256) for item in header.inputs]
    found += [("Parámetro", item.label, item.key, cubication._value(item.value), cubication._symbol(item.unit), str(item.kind), cubication._UNCONFIRMED if item.unconfirmed else "", item.scope)
              for item in header.parameters]
    found += [("Fecha de la exportación", cubication._local(header.exported_at)), ("Versión de Geoblender", header.geoblender_version)]
    cells = _Cells(export.report.values)
    for title, titles, rows in ((SECTION_ANNEX, ANNEX_HEADER, _annex_rows(export, cells)), (SECTION_ADVANCES, ADVANCES_HEADER, _advances_rows(export, cells)),
                                (SECTION_AREAS, AREAS_HEADER, _areas_rows(export, cells)), (SECTION_FIGURES, FIGURES_HEADER, _figure_rows(export))):
        found += [(), (title,), titles, *rows]
    return found


def csv_bytes(export: PlanExport) -> bytes:
    """El CSV de ``export`` tal como lo escribe :func:`write_plan_csv`: BOM de UTF-8, «;» y CRLF."""
    if not isinstance(export, PlanExport):
        raise TypeError(f"se exporta una PlanExport, no {type(export).__name__}")
    stream = io.StringIO(newline="")
    csv.writer(stream, delimiter=SEPARATOR, lineterminator=LINE_END).writerows(csv_rows(export))
    return stream.getvalue().encode(ENCODING)


# --- El destino y la escritura ---------------------------------------------------------------------------------------------------------


def write_plan_csv_steps(export: PlanExport, path: str | os.PathLike[str], *, project: ExportProject, read_only: ReadOnlyDirs, overwrite: bool = False) -> Generator[float, None, Path]:
    """Los pasos de escribir el CSV de ``export`` (de ``project``) en ``path`` (véase el módulo): al llamar, **sin escribir nada**, el destino (:func:`~reserves.export.check_target`:
    ``gis.export_extension_invalid``, ``gis.export_inside_project``, ``gis.export_target_exists``, ``res.export_read_only_project``, ``core.write_target_*``); el primer paso, 0; el segundo, tras armar
    las filas; el último, 1, tras ponerlo en su sitio, y devuelve ``path`` (``StopIteration.value``). Cerrar los pasos antes no deja ni el destino ni su temporal."""
    if not isinstance(export, PlanExport):
        raise TypeError(f"se exporta una PlanExport, no {type(export).__name__}")
    target = cubication.check_target(path, project=project, read_only=read_only, overwrite=overwrite, suffixes=cubication.CSV_SUFFIXES, label="CSV")
    return _write_steps(export, target)


def _write_steps(export: PlanExport, target: Path) -> Generator[float, None, Path]:
    yield 0.0
    data = csv_bytes(export)
    yield 0.5
    cubication.write_bytes(data, target)
    yield 1.0
    return target


def write_plan_csv(export: PlanExport, path: str | os.PathLike[str], *, project: ExportProject, read_only: ReadOnlyDirs, overwrite: bool = False) -> Path:
    """:func:`write_plan_csv_steps` de una vez: escribe el CSV de ``export`` en ``path`` y lo devuelve; el destino, comprobado antes de escribir, por un temporal; sobre uno que existe, solo con
    ``overwrite``."""
    steps = write_plan_csv_steps(export, path, project=project, read_only=read_only, overwrite=overwrite)
    while True:
        try:
            next(steps)
        except StopIteration as stop:
            return stop.value  # type: ignore[no-any-return]
