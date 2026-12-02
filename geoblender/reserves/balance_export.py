# SPDX-License-Identifier: GPL-3.0-or-later
"""Exportar el balance de tierras (spec 031, T25; HU-031-2; RF-031-19; RF-011-24, RF-008-15, RF-008-30 y RF-008-31; plan 031 §5.1, §5.2.3 y P-14; D-29 de la 011).

Exportar **no es una operación** (D-29), como la exportación de la 011 (:mod:`reserves.export`) y la de los avances (:mod:`reserves.advance_export`): el CSV se escribe desde lo registrado, también con el
proyecto en solo lectura (fuera de él) y desde una versión que ya no es editable; nada se registra. **Ninguna cifra se teclea** (RF-031-19): cada número sale de la tabla ``res_bal_<código>_<vNN>`` o de
las cifras ``res.bal_*`` de la operación, a su valor float64 exacto (el decimal más corto que vuelve al mismo número, con coma), y lleva su unidad de ``core.units``, su **tipo** (CALCULADO), las **marcas** de
hoy de su operación (RF-008-31: «depende de una hipótesis», «depende de un valor sin confirmar», «obsoleta») y su nota (un K que falta no se supone: la celda va vacía con su causa, RF-031-10).

El formato es **el de la 011 §11** (P-14): UTF-8 con BOM, «;», CRLF, coma decimal sin separador de miles ni exponente. La cabecera (una fila por dato: el balance, el proyecto, la versión y la revisión, la
causa si está **obsoleto**, la operación, lo que consumió —con el hash de contenido de cada dato—, los parámetros que leyó, la fecha de la exportación y la versión de Geoblender) y cuatro secciones, cada una
tras una fila vacía, con su título y sus columnas:

- **Balance por periodo** (:data:`BALANCE_HEADER`): por periodo y por acumulado hasta él, una columna por magnitud de la ecuación (el estéril in situ y esponjado, los excedentes y la re-excavación declarados,
  lo que colocan las demás entidades, lo colocado, la capacidad libre, la diferencia, el déficit, la holgura en m³ y %, y el K máximo admisible).
- **Destinos por periodo** (:data:`DUMPS_HEADER`): de cada destino su prioridad, su capacidad, la libre antes y después, lo colocado en el periodo y el acumulado y lo cerrado sin usar.
- **Estéril por unidad** (:data:`UNITS_HEADER`): de cada unidad su volumen in situ, su K y su volumen esponjado.
- **Cifras del balance** (:data:`FIGURES_HEADER`): las cifras ``res.bal_*`` de la operación, una por fila, con su ámbito (periodo o acumulado, destino), su tipo, su unidad y sus marcas.

**El destino** y la escritura, los de la 011 (:func:`~reserves.export.check_target`: la extensión, ``exports/`` dentro del proyecto, ni sobre una entrada ni en la carpeta de su fuente ni en una de solo
lectura —RF-008-15—, un fichero que existe solo con ``overwrite``; por un temporal con ``fsync`` y ``os.replace``): :func:`write_balance_csv_steps` los comprueba **al llamar**, antes de escribir nada, y
cerrar los pasos a mitad no deja ni el destino ni su temporal. Python puro (nivel 10).
"""

from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
from collections.abc import Generator, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from ..core.i18n import translate
from ..core.paths import ReadOnlyDirs
from ..core.provenance.figures import ScopeValue
from ..core.timeutil import format_utc
from ..core.units import UNITS, symbol
from ..gis.provenance import dataset_slug
from . import export as cubication
from . import provenance as declared
from .balance_plan_store import read_balance
from .balance_store import BalanceTableRow, read_balance_rows
from .cause_text import operation_cause
from .export import ENCODING, LINE_END, SEPARATOR, ExportProject, UsedInput, UsedOperation, UsedParameter
from .materials import read_column
from .messages import ResError

__all__ = [
    "BALANCE_HEADER",
    "DUMPS_HEADER",
    "FIGURES_HEADER",
    "SECTION_BALANCE",
    "SECTION_DUMPS",
    "SECTION_FIGURES",
    "SECTION_UNITS",
    "STATE_ROW",
    "STATE_STALE",
    "UNITS_HEADER",
    "BalanceExport",
    "BalanceHeader",
    "BalanceValue",
    "balance_export",
    "csv_bytes",
    "csv_rows",
    "stale_cause",
    "write_balance_csv",
    "write_balance_csv_steps",
]

LANGUAGE = cubication.LANGUAGE
CALCULATED = cubication.CALCULATED
JOIN = cubication.JOIN
FIGURE_PREFIX = "res.bal_"
"""El principio de la clave de las cifras del balance (``res.bal_swollen_m3``…): la clave de una cifra es ``res.bal_`` y el dato de la tabla (``swollen_m3``)."""
STATE_ROW = "Estado del balance"
STATE_STALE = "Obsoleto"
"""La fila de la cabecera del CSV de un balance **obsoleto**: «Estado del balance; Obsoleto; cambió …». Un balance al día no la lleva (el formato de las demás filas no cambia)."""
SECTION_BALANCE = "Balance por periodo"
SECTION_DUMPS = "Destinos por periodo"
SECTION_UNITS = "Estéril por unidad"
SECTION_FIGURES = "Cifras del balance"
# Las columnas de la sección del balance: (título, dato de la tabla); la unidad va en el título (UI-07).
_BALANCE_COLUMNS: tuple[tuple[str, str], ...] = (
    ("Estéril in situ (m³)", "waste_insitu_m3"), ("Estéril esponjado (m³)", "swollen_m3"), ("Excedentes declarados (m³)", "surplus_m3"),
    ("Re-excavación interna declarada (m³)", "reexcavation_m3"), ("Relleno de otras entidades (m³)", "other_fill_m3"), ("Colocado en destinos (m³)", "placed_m3"),
    ("Capacidad libre al final (m³)", "free_m3"), ("Diferencia (m³)", "diff_m3"), ("Déficit (m³)", "deficit_m3"), ("Holgura (m³)", "slack_m3"), ("Holgura (%)", "slack_pct"),
    ("K máximo admisible", "kmax"))
BALANCE_HEADER: tuple[str, ...] = ("Periodo", "Hasta el periodo", *(title for title, _quantity in _BALANCE_COLUMNS), "Tipo", "Marcas", "Nota")
_DUMP_COLUMNS: tuple[tuple[str, str], ...] = (
    ("Prioridad", "priority"), ("Capacidad (m³)", "capacity_m3"), ("Libre antes (m³)", "free_before_m3"), ("Colocado en el periodo (m³)", "placed_m3"), ("Libre después (m³)", "free_after_m3"),
    ("Colocado acumulado (m³)", "cumulative_m3"), ("Capacidad cerrada sin usar (m³)", "stranded_m3"))
DUMPS_HEADER: tuple[str, ...] = ("Periodo", "Destino (código)", "Destino", *(title for title, _quantity in _DUMP_COLUMNS), "Tipo", "Marcas", "Nota")
_UNIT_COLUMNS: tuple[tuple[str, str], ...] = (("V in situ (m³)", "insitu_m3"), ("K", "k"), ("V esponjado (m³)", "swollen_m3"))
UNITS_HEADER: tuple[str, ...] = ("Periodo", "Unidad", "Nombre", *(title for title, _quantity in _UNIT_COLUMNS), "Tipo", "Marcas", "Nota")
FIGURES_HEADER: tuple[str, ...] = ("Operación", "Revisión", "Clave del dato", "Dato", "Periodo", "Hasta el periodo", "Destino", "Valor", "Unidad de medida", "Tipo", "Marcas")
_YES_NO = ("no", "sí")
_NOTES = {
    "res.balance_k_missing": "falta el K de una unidad: sin estéril esponjado ni lo que depende de él (no se supone ningún K)",
}
"""El texto de las notas de las filas de la tabla (sus códigos, sin los valores que lleva el aviso del cálculo): lo que las tablas de la 011 dicen con ``reserves.messages``."""
_ROLES = {
    declared.BALANCE_ROLE: "Balance de tierras", declared.MATERIALS_ROLE: "Columna de materiales", "dump_capacity": "Curva de capacidad del destino",
}
_PREFIXES = (("volumes_", "Cubicación por unidades del periodo"), ("advances_", "Plan de avances del periodo"), ("fill_", "Superficie de otra entidad de relleno"))


# --- Los datos --------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BalanceValue:
    """Una cifra de la operación del balance (``res.bal_*``): su ``key``, su nombre en español (``label``), su ``scope`` (``balance``, ``period`` o ``until`` y, en lo colocado, ``dump``), su ``value`` (float64
    exacto), la ``unit`` (código de ``core.units``), su ``kind`` (CALCULADO), las ``marks`` de hoy de su operación, la ``operation`` (uid) y su ``revision`` («V01.r1»)."""

    key: str
    label: str
    scope: Mapping[str, ScopeValue]
    value: float
    unit: str
    kind: str
    marks: tuple[str, ...]
    operation: str
    revision: str


@dataclass(frozen=True, slots=True)
class BalanceHeader:
    """La cabecera del CSV (véase el módulo): el balance (``balance``: su código; ``name``), el proyecto, la versión y su estado, la revisión y el suyo, la operación, lo que consumió y los parámetros que
    leyó, cuándo se exporta (UTC), con qué Geoblender y, si el balance está **obsoleto**, la causa en el idioma del CSV (:attr:`stale`; ``""`` si está al día)."""

    balance: str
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
class BalanceExport:
    """Lo que escribe el CSV de un balance: su cabecera, sus ``periods`` ``(código, nombre)`` en su orden, sus ``dumps`` ``(código, nombre)`` en el orden de la tabla, el nombre de cada unidad (``units``),
    **las filas de** ``res_bal_`` (``rows``: tal cual están registradas), las cifras de la operación (``figures``) y las marcas de hoy de la operación (``marks``)."""

    header: BalanceHeader
    periods: tuple[tuple[str, str], ...]
    dumps: tuple[tuple[str, str], ...]
    units: Mapping[str, str]
    rows: tuple[BalanceTableRow, ...]
    figures: tuple[BalanceValue, ...]
    marks: tuple[str, ...]

    @property
    def default_name(self) -> str:
        """El fichero que se propone (D-29): ``<balance>_<revisión>.csv``, con el código del balance en ASCII (``plan_a_V01.r1.csv``), para ``exports/``."""
        return f"{dataset_slug(self.header.balance)}_{self.header.revision}{cubication.CSV_SUFFIXES[0]}"


# --- Leer lo registrado -----------------------------------------------------------------------------------------------------------------


def _stale_cause(conn: sqlite3.Connection, operation: str, language: str) -> str:
    """La causa de que el balance esté obsoleto, en ``language``, **sin** el rótulo «Obsoleto: » (el aviso lo pone él), con los datos internos y los destinos por su nombre de persona (T41; UI-08);
    ``""`` si está al día. Solo lee."""
    return operation_cause(conn, operation, language)


def stale_cause(project: ExportProject, code: str, *, version: str, language: str = LANGUAGE) -> str:
    """La causa de que el balance ``code`` de la versión ``version`` (uid o código) esté **obsoleto** en ``language``, o ``""`` si está al día o la versión no lo tiene. Solo lee."""
    if not isinstance(code, str) or not code.strip():
        raise TypeError(f"un balance se indica por su código, no {code!r}")
    if language not in cubication._PROJECT_SCOPES:
        raise ValueError(f"el idioma «{language}» no es de Geoblender: {', '.join(cubication._PROJECT_SCOPES)}")
    with project.read() as conn:
        found = cubication._version(conn, version)
        record = cubication._record(conn, declared.BALANCE_TABLE, code, found)
        return "" if record is None or not record.live else _stale_cause(conn, record.operation_uid, language)


def _input_label(role: str, units: Mapping[str, str]) -> str:
    if role in _ROLES:
        return _ROLES[role]
    for prefix, text in _PREFIXES:
        if role.startswith(prefix):
            return f"{text} «{role.removeprefix(prefix)}»"
    return cubication._role_label(role, units)


def _inputs(links: Sequence[object], units: Mapping[str, str]) -> tuple[UsedInput, ...]:
    """Lo que consumieron las operaciones ``links``, en su orden y sin repetir: cada dato con su papel en español y el hash de contenido que consumió."""
    found: dict[tuple[str, str, str], UsedInput] = {}
    for link in links:
        for item in link.consumed:  # type: ignore[attr-defined]
            role = item.role or ""
            found.setdefault((role, item.name, item.content_sha256), UsedInput(role, _input_label(role, units), item.name, item.content_sha256))
    return tuple(found.values())


def _figure_label(key: str) -> str:
    figure = next((item for item in declared.BALANCE_FIGURES if item.key == key), None)
    return key if figure is None else translate(LANGUAGE, figure.label_msgid)


def _figures(conn: sqlite3.Connection, operation: str, marks: tuple[str, ...], revision: str) -> tuple[BalanceValue, ...]:
    """Las cifras ``res.bal_*`` de la operación, en el orden en que se registraron."""
    found = []
    for key, value, unit, kind, scope in conn.execute("SELECT key, value, unit, kind, scope FROM gb_figure WHERE operation_uid = ? AND key LIKE 'res.bal\\_%' ESCAPE '\\' ORDER BY rowid", (operation,)):
        found.append(BalanceValue(str(key), _figure_label(str(key)), MappingProxyType(json.loads(scope) if scope else {}), float(value), str(unit), str(kind), marks, operation, revision))
    return tuple(found)


def balance_export(project: ExportProject, code: str, *, version: str, language: str = LANGUAGE) -> BalanceExport:
    """Lo que escribe el CSV del balance ``code`` de la versión ``version`` (uid o código): su tabla ``res_bal_``, sus cifras y su cabecera, leídos en una instantánea **sin escribir nada** (véase el módulo).
    ``ResError`` ``res.export_balance_unknown`` si la versión no tiene el balance; ``VersionError`` ``core.version_unknown`` si no existe; ``TypeError`` si ``code`` no es un texto con contenido; ``ValueError``
    con un idioma que no es de Geoblender (las marcas y el nombre de la operación van en él: el CSV, en español)."""
    if not isinstance(code, str) or not code.strip():
        raise TypeError(f"un balance se indica por su código, no {code!r}")
    if language not in cubication._PROJECT_SCOPES:
        raise ValueError(f"el idioma «{language}» no es de Geoblender: {', '.join(cubication._PROJECT_SCOPES)}")
    with project.read() as conn:
        found = cubication._version(conn, version)
        record = cubication._record(conn, declared.BALANCE_TABLE, code, found)
        if record is None or not record.live:
            raise ResError("res.export_balance_unknown", obj=code, field="balance", value=code, version=found.code)
        link, marks = cubication._producer(project, conn, record, language)
        revision = cubication._revision_of(conn, link.uid)
        shown = "" if revision is None else revision.label(found.code)
        rows = read_balance_rows(conn, record.locator)
        figures = _figures(conn, link.uid, marks, shown)
        column = read_column(conn)
        plan = read_balance(project, code, version=found.uid, conn=conn)  # type: ignore[arg-type]
        stale = _stale_cause(conn, record.operation_uid, language)
    units = {} if column is None else {unit.code: unit.name for unit in column.units}
    settings = link.settings if isinstance(link.settings, Mapping) else {}
    names = settings.get("dumps") if isinstance(settings.get("dumps"), Mapping) else {}
    period_names = {} if plan is None else {item.code: item.name for item in plan.periods}
    period_codes = list(dict.fromkeys(item.period for item in rows))
    dump_codes = list(dict.fromkeys(item.dump for item in rows if item.dump is not None))
    header = BalanceHeader(
        code, str(settings.get("name") or (code if plan is None else plan.shown)), project.name, found.label, str(found.status), shown,
        "" if revision is None else cubication._REVISION_STATES.get(str(revision.state), str(revision.state)),
        (UsedOperation(link.uid, link.op_type, cubication._operation_label(link.op_type, language), shown, link.finished_at, link.geoblender_version, marks),),
        _inputs([link], units), cubication._parameters([link], found.code, language), format_utc(project.clock.now()), str(project.session.geoblender_version), stale)
    return BalanceExport(header, tuple((item, period_names.get(item, item)) for item in period_codes), tuple((item, str(names.get(item, item))) for item in dump_codes), MappingProxyType(units),
                         rows, figures, marks)


# --- El CSV -----------------------------------------------------------------------------------------------------------------------------


def _text(value: float | None) -> str:
    return "" if value is None else cubication._number(float(value))


def _note(code: str) -> str:
    return _NOTES.get(code, code)


def _notes(rows: Iterable[BalanceTableRow]) -> str:
    return JOIN.join(dict.fromkeys(_note(code) for item in rows if item.note for code in item.note.split(";") if code))


def _unit_symbol(unit: str) -> str:
    return symbol(unit) if unit in UNITS else unit


def _balance_rows(export: BalanceExport) -> list[tuple[str, ...]]:
    """Por periodo y por acumulado hasta él: una columna por magnitud (las filas de la tabla sin destino ni unidad), con su tipo, las marcas de la operación y las notas de lo que falta."""
    marks = JOIN.join(export.marks)
    found = []
    for code, name in export.periods:
        for cumulative in (False, True):
            wanted = [item for item in export.rows if item.period == code and item.cumulative == cumulative and item.dump is None and item.unit is None]
            by = {item.quantity: item for item in wanted}
            found.append((name, _YES_NO[cumulative], *(_text(by[quantity].value) if quantity in by else "" for _title, quantity in _BALANCE_COLUMNS), CALCULATED, marks, _notes(wanted)))
    return found


def _dump_rows(export: BalanceExport) -> list[tuple[str, ...]]:
    """De cada destino y periodo: su prioridad, su capacidad, la libre antes y después, lo colocado, lo acumulado y lo cerrado sin usar (los datos de la tabla con su destino)."""
    marks = JOIN.join(export.marks)
    names = dict(export.dumps)
    found = []
    for code, name in export.periods:
        for dump, shown in export.dumps:
            wanted = [item for item in export.rows if item.period == code and not item.cumulative and item.dump == dump]
            if not wanted:
                continue
            by = {item.quantity: item for item in wanted}
            found.append((name, dump, names[dump], *(_text(by[quantity].value) if quantity in by else "" for _title, quantity in _DUMP_COLUMNS), CALCULATED, marks, _notes(wanted)))
    return found


def _unit_rows(export: BalanceExport) -> list[tuple[str, ...]]:
    """De cada unidad y periodo: su volumen in situ, su K y su volumen esponjado (vacío con su nota si falta el K)."""
    marks = JOIN.join(export.marks)
    found = []
    for code, name in export.periods:
        units = list(dict.fromkeys(item.unit for item in export.rows if item.period == code and not item.cumulative and item.unit is not None))
        for unit in units:
            wanted = [item for item in export.rows if item.period == code and not item.cumulative and item.unit == unit]
            by = {item.quantity: item for item in wanted}
            found.append((name, unit, export.units.get(unit, ""), *(_text(by[quantity].value) if quantity in by else "" for _title, quantity in _UNIT_COLUMNS), CALCULATED, marks, _notes(wanted)))
    return found


def _scope_cells(scope: Mapping[str, ScopeValue], names: Mapping[str, str]) -> tuple[str, str, str]:
    return (names.get(str(scope.get("period", "")), str(scope.get("period", ""))), names.get(str(scope.get("until", "")), str(scope.get("until", ""))), str(scope.get("dump", "")))


def _figure_rows(export: BalanceExport) -> list[tuple[str, ...]]:
    labels = {item.uid: item.label for item in export.header.operations}
    names = dict(export.periods)
    return [(labels.get(item.operation, ""), item.revision, item.key, item.label, *_scope_cells(item.scope, names), _text(item.value), _unit_symbol(item.unit), item.kind, JOIN.join(item.marks))
            for item in export.figures]


def csv_rows(export: BalanceExport) -> list[tuple[str, ...]]:
    """Las filas del CSV de ``export`` como textos (véase el módulo): la cabecera y las cuatro secciones (cada una, tras una fila vacía, con su título y sus columnas)."""
    if not isinstance(export, BalanceExport):
        raise TypeError(f"se exporta una BalanceExport, no {type(export).__name__}")
    header = export.header
    found: list[tuple[str, ...]] = [("Balance de tierras", header.name, header.balance), ("Proyecto", header.project), ("Versión", header.version, header.version_status),
                                    ("Revisión", header.revision, header.revision_state)]
    if header.stale:  # un balance al día no lleva esta fila; uno obsoleto, sí, con su causa: sus cifras son las de la última vez que se calcularon
        found.append((STATE_ROW, STATE_STALE, header.stale))
    found += [("Operación", item.label, item.revision, cubication._local(item.finished_at), item.geoblender_version) for item in header.operations]
    found += [("Entrada", item.label, item.dataset, item.content_sha256) for item in header.inputs]
    found += [("Parámetro", item.label, item.key, cubication._value(item.value), cubication._symbol(item.unit), str(item.kind), cubication._UNCONFIRMED if item.unconfirmed else "", item.scope)
              for item in header.parameters]
    found += [("Fecha de la exportación", cubication._local(header.exported_at)), ("Versión de Geoblender", header.geoblender_version)]
    for title, titles, rows in ((SECTION_BALANCE, BALANCE_HEADER, _balance_rows(export)), (SECTION_DUMPS, DUMPS_HEADER, _dump_rows(export)), (SECTION_UNITS, UNITS_HEADER, _unit_rows(export)),
                                (SECTION_FIGURES, FIGURES_HEADER, _figure_rows(export))):
        found += [(), (title,), titles, *rows]
    return found


def csv_bytes(export: BalanceExport) -> bytes:
    """El CSV de ``export`` tal como lo escribe :func:`write_balance_csv`: BOM de UTF-8, «;» y CRLF."""
    stream = io.StringIO(newline="")
    csv.writer(stream, delimiter=SEPARATOR, lineterminator=LINE_END).writerows(csv_rows(export))
    return stream.getvalue().encode(ENCODING)


# --- El destino y la escritura ----------------------------------------------------------------------------------------------------------


def write_balance_csv_steps(export: BalanceExport, path: str | os.PathLike[str], *, project: ExportProject, read_only: ReadOnlyDirs, overwrite: bool = False) -> Generator[float, None, Path]:
    """Los pasos de escribir el CSV de ``export`` (de ``project``) en ``path`` (véase el módulo): al llamar, **sin escribir nada**, el destino (:func:`~reserves.export.check_target`:
    ``gis.export_extension_invalid``, ``gis.export_inside_project``, ``gis.export_target_exists``, ``res.export_read_only_project``, ``core.write_target_*``); el primer paso, 0; el segundo, tras armar
    las filas; el último, 1, tras ponerlo en su sitio, y devuelve ``path`` (``StopIteration.value``). Cerrar los pasos antes no deja ni el destino ni su temporal."""
    if not isinstance(export, BalanceExport):
        raise TypeError(f"se exporta una BalanceExport, no {type(export).__name__}")
    target = cubication.check_target(path, project=project, read_only=read_only, overwrite=overwrite, suffixes=cubication.CSV_SUFFIXES, label="CSV")
    return _write_steps(export, target)


def _write_steps(export: BalanceExport, target: Path) -> Generator[float, None, Path]:
    yield 0.0
    data = csv_bytes(export)
    yield 0.5
    cubication.write_bytes(data, target)
    yield 1.0
    return target


def write_balance_csv(export: BalanceExport, path: str | os.PathLike[str], *, project: ExportProject, read_only: ReadOnlyDirs, overwrite: bool = False) -> Path:
    """:func:`write_balance_csv_steps` de una vez: escribe el CSV de ``export`` en ``path`` y lo devuelve; el destino, comprobado antes de escribir, por un temporal; sobre uno que existe, solo con
    ``overwrite``."""
    steps = write_balance_csv_steps(export, path, project=project, read_only=read_only, overwrite=overwrite)
    while True:
        try:
            next(steps)
        except StopIteration as stop:
            return stop.value  # type: ignore[no-any-return]

