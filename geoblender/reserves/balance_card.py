# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que el proyecto dice del balance de tierras en la ficha de un destino (spec 031, T26; HU-031-2; RF-031-13, RF-031-14, RF-031-19; RF-015-25; UI-25; plan 031 §5.5).

**Solo lee**: nada se calcula ni se escribe. La ficha de un destino (``bl.ui.dump_card``) enseña **su sitio en el balance** donde se mira (UI-25: no tras un submenú): de cada balance vigente de la versión
que incluye el destino, su nombre, **si está obsoleto y por qué** (la causa del grafo, en el idioma de la interfaz), lo que se colocó en el destino y lo que le queda, el déficit o la holgura y el K máximo
admisible acumulados al último periodo y **la hipótesis que cerró (o abrió) el balance** al recalcularlo. Todo sale de lo guardado: la tabla ``res_bal_<código>_<vNN>`` (:mod:`reserves.balance_store`) y la
operación que la escribió (sus ajustes, con el nombre de cada destino que incluye, y su mensaje).

**La hipótesis (RF-031-14)** no tiene tabla propia: el cálculo la deja en el resumen que es el mensaje de la operación (:meth:`~reserves.balance_store.BalanceOutcome.summary`), con el aviso
``res.balance_closed_by_hypothesis`` (o ``…opened…``) y, después, el motivo del cambio, su tipo y quién lo decidió. :func:`read_dump_balances` los saca **tal como los escribió el cálculo** (en español, que es
lo que se guarda; como un mensaje de una operación en el historial): el aviso se reconoce por la plantilla del catálogo y el motivo por su encabezado. Una hipótesis que un recálculo posterior ya no
tiene no está en el mensaje de ese: la ficha enseña lo que dejó el **último** cálculo.

**Los balances de una versión** (T31; ``read_version_balances``): para los diálogos «Estado de los destinos…» y «Cerrar al volumen del balance…» (``bl.ui.dump_panels``), de cada balance vigente de la versión su plan, su
tabla, si está obsoleto y por qué, sus periodos y, de cada destino, su prioridad, su capacidad y **lo colocado hasta el último periodo** (CALCULADO: el que propone «Cerrar al volumen del balance…»).

Python puro (nivel 10). Perezoso: lo importa la barra N al usarlo, no ``bl`` al registrarse. No importa ``design``: los módulos ``reserves/balance_*`` no amplían la lista cerrada (ADR-0035).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from . import provenance as declared
from .balance_store import BalanceTableRow, read_balance_rows
from .cause_text import operation_cause, readable_cause
from .messages import lookup

__all__ = ["DumpBalance", "PlacedDump", "PlanBalance", "VersionBalance", "dump_period_names", "message_hypotheses", "plan_has_balance", "read_dump_balances", "read_plan_balance", "read_version_balances", "readable_cause"]

CauseOf = Callable[[sqlite3.Connection, str, str], str]
_PREFIX = declared.FAMILIES_BY_CODE[declared.BALANCE_TABLE].prefix
_HYPOTHESIS_CODES = ("res.balance_closed_by_hypothesis", "res.balance_opened_by_hypothesis")
_REASON_LEADS = re.compile(r"(?=Motivo del cambio de «|El cambio de «)")
_PLACEHOLDER = re.compile(r"\{[a-z_]+\}")


def _stale_cause(conn: sqlite3.Connection, operation: str, language: str) -> str:
    """La causa de que la operación ``operation`` esté obsoleta, en ``language``, **sin** el rótulo «Obsoleto: » (el que llama pone el suyo) y con los datos internos y los destinos por su nombre de persona
    (:func:`reserves.cause_text.operation_cause`, T41); ``""`` si está al día. Solo lee."""
    return operation_cause(conn, operation, language)


@dataclass(frozen=True, slots=True)
class DumpBalance:
    """El sitio de un destino en un balance vigente de su versión: el ``code`` y el ``name`` del plan del balance, el uid de su ``operation_uid``, la ``stale_cause`` (``""`` si está al día), lo que
    dice la tabla del destino en el **último** periodo (``priority``, ``capacity_m3``, lo ``placed_m3`` acumulado y lo ``free_m3`` que le queda: ``None`` si el balance no lo da), el ``deficit_m3`` y
    el ``k_max`` **acumulados** del balance (``None`` sin K: nunca se supone uno) y las ``hypotheses`` que dejó el último cálculo (el aviso de cada hipótesis que cierra o abre el balance y, después, el
    motivo de cada cambio, con su tipo y quién lo decidió)."""

    code: str
    name: str
    operation_uid: str
    stale_cause: str
    priority: int | None
    capacity_m3: float | None
    placed_m3: float | None
    free_m3: float | None
    deficit_m3: float | None
    k_max: float | None
    hypotheses: tuple[str, ...]


def _hypothesis_patterns() -> tuple[re.Pattern[str], ...]:
    found = []
    for code in _HYPOTHESIS_CODES:
        parts = _PLACEHOLDER.split(lookup(code).es)  # el texto fijo de la plantilla; entre sus trozos, cada valor
        found.append(re.compile(".+?".join(re.escape(part) for part in parts)))
    return tuple(found)


def message_hypotheses(message: str | None) -> tuple[str, ...]:
    """Las frases de las hipótesis que el cálculo dejó en ``message`` (el mensaje de la operación): el aviso de cada una (el de cerrar o el de abrir el balance, por la plantilla del catálogo) y,
    después, el motivo de cada cambio (desde su encabezado hasta el siguiente o el final). Ninguna si el balance no se cerró ni se abrió por una hipótesis."""
    if not message:
        return ()
    found: list[tuple[int, int, str]] = []
    for pattern in _hypothesis_patterns():
        found.extend((match.start(), match.end(), match.group(0)) for match in pattern.finditer(message))
    if not found:
        return ()
    found.sort()
    warnings = tuple(text for _start, _end, text in found)
    tail = message[found[-1][1]:]
    reasons = tuple(part.strip() for part in _REASON_LEADS.split(tail) if part.strip().startswith(("Motivo del cambio de «", "El cambio de «")))
    return (*warnings, *reasons)


def _last(rows: tuple[BalanceTableRow, ...], quantity: str, *, dump: str | None, cumulative: bool) -> float | None:
    """El valor de la **última** fila de ``quantity`` del destino ``dump`` (o del balance si ``None``; ``cumulative`` pide lo acumulado), que puede estar vacío (sin K): entonces ``None``."""
    value: float | None = None
    for row in rows:
        if row.quantity == quantity and row.dump == dump and (dump is not None or row.cumulative == cumulative):
            value = row.value
    return value


def read_dump_balances(conn: sqlite3.Connection, version_uid: str, dump: str, *, language: str = "es", cause_of: CauseOf = _stale_cause) -> tuple[DumpBalance, ...]:
    """Los balances vigentes de la versión ``version_uid`` que incluyen el destino ``dump`` (su código, ``DMP-001``), con su sitio en cada uno (:class:`DumpBalance`), en el orden en que se
    crearon; la causa de obsolescencia, en ``language`` (``cause_of(conn, operación, idioma)``: la del grafo; solo una prueba pone otra). Un dato sustituido, de otra versión o de un balance
    que no incluye el destino no sale. Solo lee; ``sqlite3.Error`` y ``ValueError`` siguen."""
    found: list[DumpBalance] = []
    for locator, operation_uid in conn.execute(
            "SELECT locator, operation_uid FROM gb_dataset WHERE version_uid = ? AND status = 'current' AND instr(name, ?) = 1 ORDER BY fid", (version_uid, _PREFIX)).fetchall():
        operation = conn.execute("SELECT settings, message FROM gb_operation WHERE uid = ?", (operation_uid,)).fetchone()
        if operation is None:
            continue
        try:
            settings = json.loads(str(operation[0]))
        except ValueError:
            continue
        dumps = settings.get("dumps") if isinstance(settings, dict) else None
        if not isinstance(dumps, dict) or dump not in dumps:
            continue
        rows = read_balance_rows(conn, str(locator))
        priority = _last(rows, "priority", dump=dump, cumulative=False)
        code = str(settings.get("code") or "")
        name = settings.get("name")
        found.append(DumpBalance(code, str(name).strip() if isinstance(name, str) and name.strip() else code, str(operation_uid), cause_of(conn, str(operation_uid), language),
                                 None if priority is None else int(priority), _last(rows, "capacity_m3", dump=dump, cumulative=False), _last(rows, "cumulative_m3", dump=dump, cumulative=False),
                                 _last(rows, "free_after_m3", dump=dump, cumulative=False), _last(rows, "deficit_m3", dump=None, cumulative=True),
                                 _last(rows, "kmax", dump=None, cumulative=True), message_hypotheses(None if operation[1] is None else str(operation[1]))))
    return tuple(found)


@dataclass(frozen=True, slots=True)
class PlanBalance:
    """El balance vigente de un plan en una versión, como lo dice el panel «Rellenos y escombreras» (spec 031, T30; UI-25): el ``code`` y el ``name`` del plan, el uid de su ``operation_uid``, la ``stale_cause``
    (``""`` si está al día) y, **acumulados al último periodo**, el ``deficit_m3`` (``None`` si falta un K: no se supone ninguno), la holgura (``slack_m3`` y ``slack_pct``) y el ``k_max`` admisible;
    ``hypotheses`` son las frases de la hipótesis que cerró o abrió el balance en su último cálculo."""

    code: str
    name: str
    operation_uid: str
    stale_cause: str
    deficit_m3: float | None
    slack_m3: float | None
    slack_pct: float | None
    k_max: float | None
    hypotheses: tuple[str, ...]


def read_plan_balance(conn: sqlite3.Connection, version_uid: str, plan: str, *, language: str = "es", cause_of: CauseOf = _stale_cause) -> PlanBalance | None:
    """El balance vigente del plan ``plan`` (su código) en la versión ``version_uid``, o ``None`` si no hay (el panel lo dice y manda a «Balance de tierras…»). Solo lee, de lo guardado: la tabla
    ``res_bal_<código>_<vNN>`` y la operación que la escribió; la causa de obsolescencia, la del grafo en ``language``. ``sqlite3.Error`` y ``ValueError`` siguen."""
    row = conn.execute("SELECT locator, operation_uid FROM gb_dataset WHERE version_uid = ? AND status = 'current' AND name = ? ORDER BY fid DESC LIMIT 1",
                       (version_uid, declared.dataset_name(declared.BALANCE_TABLE, plan))).fetchone()
    if row is None:
        return None
    locator, operation_uid = str(row[0]), str(row[1])
    operation = conn.execute("SELECT settings, message FROM gb_operation WHERE uid = ?", (operation_uid,)).fetchone()
    if operation is None:
        return None
    try:
        settings = json.loads(str(operation[0]))
    except ValueError:
        settings = {}
    name = settings.get("name") if isinstance(settings, dict) else None
    rows = read_balance_rows(conn, locator)
    return PlanBalance(plan, str(name).strip() if isinstance(name, str) and name.strip() else plan, operation_uid, cause_of(conn, operation_uid, language),
                       _last(rows, "deficit_m3", dump=None, cumulative=True), _last(rows, "slack_m3", dump=None, cumulative=True), _last(rows, "slack_pct", dump=None, cumulative=True),
                       _last(rows, "kmax", dump=None, cumulative=True), message_hypotheses(None if operation[1] is None else str(operation[1])))


@dataclass(frozen=True, slots=True)
class PlacedDump:
    """Un destino en un balance (T31): su ``code``, su ``name``, su ``priority`` (``None`` si la tabla no la da), su ``capacity_m3`` y lo ``placed_m3`` acumulado hasta el último periodo (``None`` si falta un K:
    sin K no hay volumen colocado y no se supone ninguno, RF-031-10)."""

    code: str
    name: str
    priority: int | None
    capacity_m3: float | None
    placed_m3: float | None


@dataclass(frozen=True, slots=True)
class VersionBalance:
    """Un balance vigente de una versión (T31): el ``code`` y el ``name`` de su plan, su ``operation_uid``, el nombre de su ``table`` de datos (``res_bal_<código>``: el que lee el estado por periodo), la
    ``stale_cause`` (``""`` si está al día), sus ``periods`` (códigos, en su orden) y sus ``dumps`` (:class:`PlacedDump`, en el orden de su prioridad)."""

    code: str
    name: str
    operation_uid: str
    table: str
    stale_cause: str
    periods: tuple[str, ...]
    dumps: tuple[PlacedDump, ...]


def plan_has_balance(conn: sqlite3.Connection, plan: str) -> bool:
    """Si el plan ``plan`` (su código) tiene **algún balance vigente** en el proyecto, de la versión que sea: es lo que «Quitar» un periodo o el plan deja obsoleto (spec 031, T51; H3R-5: sin ninguno no se dice).
    Un balance sustituido no cuenta. Solo lee; ``sqlite3.Error`` sigue."""
    return conn.execute("SELECT 1 FROM gb_dataset WHERE name = ? AND status = 'current' LIMIT 1", (declared.dataset_name(declared.BALANCE_TABLE, plan),)).fetchone() is not None


def dump_period_names(conn: sqlite3.Connection, dump: str) -> dict[str, str]:
    """El nombre de cada periodo (código → nombre) en los planes del balance que **abren** el destino ``dump`` (``DMP-001``), para decir la capacidad por periodo de un relleno de hueco (spec 031, T51; H3R-4;
    UI-08). Un código que dos de esos planes llaman distinto, uno sin nombre o uno que ninguno tiene no sale (se dice el código); sin las tablas del plan, ninguno. Solo lee."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'res_balplan_open'").fetchone() is None:
        return {}
    named: dict[str, set[str]] = {}
    for code, name in conn.execute("SELECT code, name FROM res_balplan_period WHERE plan IN (SELECT plan FROM res_balplan_open WHERE dump = ?)", (dump,)):
        if str(name).strip():
            named.setdefault(str(code), set()).add(str(name).strip())
    return {code: next(iter(found)) for code, found in named.items() if len(found) == 1}


def read_version_balances(conn: sqlite3.Connection, version_uid: str, *, language: str = "es", cause_of: CauseOf = _stale_cause) -> tuple[VersionBalance, ...]:
    """Los balances vigentes de la versión ``version_uid`` (:class:`VersionBalance`), en el orden en que se crearon: de cada uno su estado, sus periodos y lo colocado en cada destino hasta el último
    periodo (de lo guardado: la tabla ``res_bal_<código>_<vNN>`` y la operación que la escribió). Un dato sustituido o de otra versión no sale. Solo lee; ``sqlite3.Error`` y ``ValueError`` siguen."""
    found: list[VersionBalance] = []
    for name, locator, operation_uid in conn.execute(
            "SELECT name, locator, operation_uid FROM gb_dataset WHERE version_uid = ? AND status = 'current' AND instr(name, ?) = 1 ORDER BY fid", (version_uid, _PREFIX)).fetchall():
        operation = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (operation_uid,)).fetchone()
        if operation is None:
            continue
        try:
            settings = json.loads(str(operation[0]))
        except ValueError:
            continue
        if not isinstance(settings, dict):
            continue
        names = settings.get("dumps") if isinstance(settings.get("dumps"), dict) else {}
        rows = read_balance_rows(conn, str(locator))
        periods = tuple(dict.fromkeys(row.period for row in rows))
        dumps: list[PlacedDump] = []
        for code in dict.fromkeys(row.dump for row in rows if row.dump is not None):
            priority = _last(rows, "priority", dump=code, cumulative=False)
            dumps.append(PlacedDump(code, str(names.get(code, code)), None if priority is None else int(priority), _last(rows, "capacity_m3", dump=code, cumulative=False),
                                    _last(rows, "cumulative_m3", dump=code, cumulative=False)))
        dumps.sort(key=lambda item: (10**9 if item.priority is None else item.priority, item.code))
        plan = str(settings.get("code") or "")
        shown = settings.get("name")
        found.append(VersionBalance(plan, str(shown).strip() if isinstance(shown, str) and shown.strip() else plan, str(operation_uid), str(name), cause_of(conn, str(operation_uid), language),
                                    periods, tuple(dumps)))
    return tuple(found)
