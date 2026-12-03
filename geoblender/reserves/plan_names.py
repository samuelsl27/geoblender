# SPDX-License-Identifier: GPL-3.0-or-later
"""Los nombres de las fases, los planes y sus datos en la interfaz (spec 022, T57; H3-1; RF-022-30; UI-08).

Una partición de fases se identifica por un código correlativo que escribe el programa (``phs_001``) y un plan, por un código inmutable (``pl01``); sus datos se llaman ``res_<familia>_<código>``. **Ninguno
de esos códigos se enseña** (UI-08): lo que ve la persona es **el nombre que les dio** («Fases de la ampliación», «Plan de la cantera»), y, si no hay un nombre legible, un rótulo traducido genérico
(«Partición 1», «Plan de avances 1»), nunca la clave.

- :func:`partition_label` y :func:`plan_label` dan el nombre de una partición (de los ajustes de la operación ``res.phases`` que la escribió) y de un plan (de la tabla ``res_plan``), con ese respaldo.
- :func:`title` es el **lector de títulos** de los datos de ``res`` (``core.views.titles.register_title_reader``; el cargador de la vista lo usa como nombre propio): la partición y sus vértices y hallazgos,
  el plan con sus contornos, su capa propuesta, sus tablas, su excavación y su MDT por periodo, y las tablas del plan y de la columna de materiales, cada uno con su nombre legible.
- :func:`advance_surfaces` (T67; H3-N6; RF-022-17): **el MDT de cada avance** vigente de una versión con su nombre legible, lo que ofrece a las entidades de diseño como superficie de partida (la lista de la cubicación
  de la 011 no los ofrece: ``reserves.surfaces.surface_choices`` no da los datos de ``res``).
- :func:`install` y :func:`uninstall` lo ponen y lo quitan (``bl.ui.plan_card``; registro simétrico).

Solo lee. Python puro (nivel 10); ``bl`` lo importa al usarlo, no al habilitar.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from ..core.datasets import LIVE_STATUSES
from ..core.datasets import registry as dataset_registry
from ..core.i18n import tr
from ..core.views import titles as core_titles
from . import plan_state
from . import provenance as declared
from .plan_store import FILL_TABLE, FRONT_TABLE, PERIOD_TABLE, PLAN_TABLE, read_plans

__all__ = ["PREFIX", "advance_surfaces", "install", "partition_fallback", "partition_label", "plan_fallback", "plan_label", "title", "uninstall"]

PREFIX = "res_"
"""El comienzo de los nombres de los datos de ``res`` (el de los lectores de títulos)."""
_NUMBER = re.compile(r"(\d+)\D*$")
_PHASE_FAMILIES = (declared.PHASE_LAYER, declared.PHASE_VERTICES, declared.PHASE_FINDINGS)
_PLAN_FAMILIES = (declared.ADVANCE_CONTOURS, declared.ADVANCE_TABLE, declared.ADVANCE_FINDINGS, declared.ADVANCE_PROPOSAL, declared.ADVANCE_TONNAGE_TABLE, declared.ADVANCE_RAMPS)
_PERIOD_FAMILIES = (declared.ADVANCE_EXCAVATION, declared.ADVANCE_SURFACE)


def _number(code: str) -> int | None:
    """El número con que acaba un código (``phs_001`` → 1, ``pl01`` → 1); ``None`` si no acaba en uno."""
    found = _NUMBER.search(code)
    return int(found.group(1)) if found is not None else None


def partition_fallback(code: str) -> str:
    """El rótulo genérico de una partición sin nombre legible: «Partición n» (el número de su código) o «Partición»; nunca el código."""
    number = _number(code)
    return tr("Partition {number}", number=number) if number is not None else tr("Partition")


def plan_fallback(code: str) -> str:
    """El rótulo genérico de un plan sin nombre legible: «Plan de avances n» (el número de su código) o «Plan de avances»; nunca el código."""
    number = _number(code)
    return tr("Advances plan {number}", number=number) if number is not None else tr("Advances plan")


def _static(name: str) -> str:
    """El nombre legible de las tablas del plan y de la columna de materiales (datos del proyecto: una sola vez, sin nombre propio); ``""`` si ``name`` no es una de ellas."""
    if name == PLAN_TABLE:
        return tr("Advance plans")
    if name == PERIOD_TABLE:
        return tr("Periods of the advance plans")
    if name == FRONT_TABLE:
        return tr("Fronts of the advance plans")
    if name == FILL_TABLE:
        return tr("Fills and dumps of the advance plans")
    if name == declared.MATERIALS:
        return tr("Column of materials")
    return ""


def _settings(conn: sqlite3.Connection, operation_uid: str) -> dict[str, Any]:
    row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (operation_uid,)).fetchone()
    found = json.loads(row[0]) if row is not None and row[0] else {}
    return found if isinstance(found, dict) else {}


def partition_label(conn: sqlite3.Connection, code: str, version_uid: str = "") -> str:
    """El nombre de la partición de fases de código ``code`` en la versión ``version_uid`` (``''``: del proyecto): el que le dio la persona al crearla (``name`` de los ajustes de la operación que
    escribió su capa); si no lo tiene o es el propio código, «Partición n» (su número) o, sin número, «Partición». Nunca el código."""
    record = dataset_registry.get(conn, declared.dataset_name(declared.PHASE_LAYER, code), version_uid=version_uid)
    named = "" if record is None else str(_settings(conn, record.operation_uid).get("name") or "").strip()
    if named and named != code:
        return named
    return partition_fallback(code)


def plan_label(conn: sqlite3.Connection, code: str, version_uid: str = "") -> str:
    """El nombre del plan de avances de código ``code``: el de la tabla ``res_plan`` (el de hoy) o, si el proyecto ya no tiene el plan, el que tenía al crear sus avances en la versión ``version_uid``
    (``name`` de los ajustes de la operación que escribió sus contornos); si no lo tiene o es el propio código, «Plan de avances n» o, sin número, «Plan de avances». Nunca el código."""
    named = next((item.name.strip() for item in read_plans(conn) if item.code == code), "")
    if not named:
        record = dataset_registry.get(conn, declared.dataset_name(declared.ADVANCE_CONTOURS, code), version_uid=version_uid)
        named = "" if record is None else str(_settings(conn, record.operation_uid).get("name") or "").strip()
    if named and named != code:
        return named
    return plan_fallback(code)


def _period_label(conn: sqlite3.Connection, rest: str, version_uid: str = "") -> tuple[str, str]:
    """De ``<plan>_<periodo>`` (el final del nombre de la excavación y del MDT de un avance), el nombre del plan y el del periodo; ``("", "")`` si ningún plan del proyecto lo explica."""
    codes = [plan.code for plan in read_plans(conn)]
    codes.extend(code for code in plan_state.advance_codes(conn, version_uid) if code not in codes)  # un plan que el proyecto ya no tiene, pero cuyos avances siguen en la versión (T67)
    for plan_code in codes:
        if not rest.startswith(f"{plan_code}_"):
            continue
        code = rest[len(plan_code) + 1:]
        names = dict(conn.execute(f"SELECT code, name FROM {PERIOD_TABLE} WHERE plan = ?", (plan_code,)).fetchall())
        shown = str(names.get(code) or "").strip()
        if not shown or shown == code:
            number = _number(code)
            shown = tr("Advance {number}", number=number) if number is not None else tr("Advance")
        return plan_label(conn, plan_code, version_uid), shown
    return "", ""


def title(_project: Any, conn: sqlite3.Connection, version_uid: str, name: str) -> str:
    """El título del dato ``name`` de la versión ``version_uid`` (:data:`core.views.titles.TitleReader`): ``""`` si no es de ``res`` o ninguna regla lo explica (queda su nombre legible).
    Una partición se llama como la llamó la persona; sus vértices y hallazgos, «… de «Fases 1»»; un plan, su nombre; su excavación y su MDT, el periodo y el plan."""
    fixed = _static(name)
    if fixed:
        return fixed
    for code in _PHASE_FAMILIES:
        prefix = declared.FAMILIES_BY_CODE[code].prefix
        if name.startswith(prefix):
            shown = partition_label(conn, name[len(prefix):], version_uid)
            if code == declared.PHASE_LAYER:
                return shown
            return tr("Vertices of «{name}»", name=shown) if code == declared.PHASE_VERTICES else tr("Findings of the phases of «{name}»", name=shown)
    for code in _PLAN_FAMILIES:
        prefix = declared.FAMILIES_BY_CODE[code].prefix
        if name.startswith(prefix):
            shown = plan_label(conn, name[len(prefix):], version_uid)
            if code == declared.ADVANCE_CONTOURS:
                return shown
            return {declared.ADVANCE_TABLE: tr("Cubication of the advances of «{name}»", name=shown), declared.ADVANCE_FINDINGS: tr("Findings of the advances of «{name}»", name=shown),
                    declared.ADVANCE_PROPOSAL: tr("Proposed area of the advances of «{name}»", name=shown), declared.ADVANCE_TONNAGE_TABLE: tr("Tonnage of the advances of «{name}»", name=shown),
                    declared.ADVANCE_RAMPS: tr("Guided ramps of the advances of «{name}»", name=shown)}[code]
    for code in _PERIOD_FAMILIES:
        prefix = declared.FAMILIES_BY_CODE[code].prefix
        if name.startswith(prefix):
            plan, period = _period_label(conn, name[len(prefix):], version_uid)
            if not plan:
                return ""
            return (tr("MDT of «{period}» of «{plan}»", plan=plan, period=period) if code == declared.ADVANCE_SURFACE
                    else tr("Excavation of «{period}» of «{plan}»", plan=plan, period=period))
    return ""


def _natural(name: str) -> list[object]:
    """La clave de orden «natural» de ``name`` (``a2`` antes que ``a10``)."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


def advance_surfaces(conn: sqlite3.Connection, version_uid: str) -> tuple[tuple[str, str], ...]:
    """El MDT de cada avance vigente de la versión ``version_uid`` (los datos vivos ``res_mdt_<plan>_<periodo>`` de **esa** versión), como ``(nombre del dato, nombre legible)`` en el orden de los planes y de sus periodos:
    «MDT de «A1» de «Plan de la cantera»» (:func:`title`), nunca la clave (UI-08). Lo que ofrece la lista de partida de las entidades de diseño (RF-022-17; T67, H3-N6); la cubicación de la 011 no ofrece los datos de
    ``res`` y no lo usa. Sin versión (``""``: los avances son de una versión), sin la tabla de datos o en un proyecto del esquema 2 (sin versiones), ninguno; el MDT de un plan que el proyecto ya no tiene se dice con el
    rótulo genérico del plan. Solo lee."""
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'gb_dataset'").fetchone() is not None
    if not version_uid or not exists:
        return ()
    prefix = declared.FAMILIES_BY_CODE[declared.ADVANCE_SURFACE].prefix
    marks = ", ".join("?" for _ in LIVE_STATUSES)
    sql = f"SELECT name FROM gb_dataset WHERE kind = 'raster' AND substr(name, 1, ?) = ? AND status IN ({marks}) AND version_uid = ?"
    try:
        rows = conn.execute(sql, (len(prefix), prefix, *(str(status) for status in LIVE_STATUSES), version_uid)).fetchall()
    except sqlite3.OperationalError as exc:  # el esquema 2: sin versiones
        if "version_uid" in str(exc):
            return ()
        raise
    found = []
    for name in sorted((str(row[0]) for row in rows), key=_natural):
        shown = title(None, conn, version_uid, name)
        if shown:
            found.append((name, shown))
    return tuple(found)


def install() -> None:
    """Pone :func:`title` como lector de títulos de los datos de ``res`` (``core.views.titles``); idempotente."""
    core_titles.register_title_reader(PREFIX, title)


def uninstall() -> None:
    """Quita lo que puso :func:`install`; idempotente."""
    core_titles.unregister_title_reader(PREFIX, title)
