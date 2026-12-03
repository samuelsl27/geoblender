# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que mira el menú Planificación del proyecto (spec 022, T39; HU-022-5; RF-022-28; UI-13; plan 022 §5.5).

Cinco preguntas, contestadas **solo leyendo**, de las que depende que una orden de las fases y los avances se pueda lanzar o diga por qué no:

- :func:`has_phases`: si una versión tiene una partición en fases (un dato **vivo** ``res_phs_…`` de esa versión; la partición es de una versión, RF-022-01) y, desde la T41, :func:`partitions`:
  cuáles (su código, su nombre, su dato y su tabla), lo que ofrecen «Vértices replanteables de las fases…» y «Cubicar por fase y banco»;
- :func:`has_plan`: si el proyecto tiene un plan de avances (alguna fila de ``res_plan``; el plan es del proyecto, RF-022-08);
- :func:`has_feature_layers`: si el proyecto tiene capas de entidades (``gis_fea_…``) que comprobar como fases;
- :func:`has_advances` y :func:`advance_codes` (T43; RF-022-27, RF-022-28): si una versión tiene los avances de algún plan creados (un dato **vivo** ``res_adv_<plan>`` de esa versión) y de cuáles: lo que
  «Exportar el plan…» puede exportar y la lista de sus planes;
- :func:`suggest_partition` y :func:`missing_phases` (T62; M-4; UI-03, UI-09): qué partición propone «Avances por periodo…» (la más reciente que tiene todas las fases que pide el plan) y qué fases del dominio de
  un frente no tiene la elegida (lo que el diálogo avisa **antes** de calcular);
- :func:`has_advance_ramps` (spec 032, T32): si algún avance de algún plan nombra una rampa por guía con los valores de una versión (lo que «Quitar una rampa de un avance…» puede quitar);
- :func:`has_surfaces` (T43): si hay alguna superficie (una rejilla viva del proyecto o de la versión que no es un resultado de ``res``) de la que partir: lo que «Avances por periodo…» necesita.

Una tabla que falta (un proyecto que nunca tuvo un plan, un esquema 2 sin versiones o sin datos) contesta «no», no un error: lo que falla de verdad (un disco que se va, una base bloqueada) lo ve
quien llama (``sqlite3.Error``). Sin importar ``bpy``; solo ``sqlite3`` y los prefijos de ``reserves.provenance`` y ``gis.provenance``.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from ..core.datasets import LIVE_STATUSES
from ..gis.provenance import FEATURES as GIS_FEATURES
from ..gis.provenance import FAMILIES_BY_CODE as GIS_FAMILIES
from . import provenance as declared

__all__ = ["PartitionInfo", "advance_codes", "has_advance_ramps", "has_advances", "has_feature_layers", "has_phases", "has_plan", "has_surfaces", "missing_phases", "partitions",
           "suggest_partition"]

_LIVE = tuple(str(status) for status in LIVE_STATUSES)
"""Los estados de un dato que ocupa su nombre (``core.datasets.LIVE_STATUSES``)."""
_PHASE_PREFIX = declared.FAMILIES_BY_CODE[declared.PHASE_LAYER].prefix
"""El comienzo del nombre del dato de una partición (``res_phs_``)."""
_ADVANCES_PREFIX = declared.FAMILIES_BY_CODE[declared.ADVANCE_TABLE].prefix
"""El comienzo del nombre del dato de la tabla de los avances de un plan (``res_adv_``)."""
_FEATURE_PREFIX = GIS_FAMILIES[GIS_FEATURES].prefix
"""El comienzo del nombre del dato de una capa de entidades (``gis_fea_``)."""


def _exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


def _live_named(conn: sqlite3.Connection, prefix: str, version_uid: str | None) -> bool:
    """Si hay un dato vivo cuyo nombre empieza por ``prefix`` (se compara tal cual: el ``_`` no es un comodín) y, con ``version_uid``, que es de esa versión. Sin la tabla de datos, no; en un
    proyecto del esquema 2 (sin ``version_uid``), tampoco hay datos de una versión."""
    if not _exists(conn, "gb_dataset"):
        return False
    marks = ", ".join("?" for _ in _LIVE)
    scope = "" if version_uid is None else " AND version_uid = ?"
    sql = f"SELECT 1 FROM gb_dataset WHERE substr(name, 1, ?) = ? AND status IN ({marks}){scope} LIMIT 1"
    values = (len(prefix), prefix, *_LIVE) + (() if version_uid is None else (version_uid,))
    try:
        return conn.execute(sql, values).fetchone() is not None
    except sqlite3.OperationalError as exc:  # el esquema 2: sin versiones
        if version_uid is not None and "version_uid" in str(exc):
            return False
        raise


def has_phases(conn: sqlite3.Connection, version_uid: str) -> bool:
    """Si la versión ``version_uid`` tiene una partición en fases (un dato vivo ``res_phs_…`` suyo). Sin versión (``""``: el proyecto), no."""
    return bool(version_uid) and _live_named(conn, _PHASE_PREFIX, version_uid)


@dataclass(frozen=True, slots=True)
class PartitionInfo:
    """Una partición en fases de una versión: su ``code`` inmutable (``phs_001``), su ``name`` (el que le dio la persona; sin él, el código), el ``dataset`` (``res_phs_<código>``, el nombre de su
    dato: con el que la 011 la elige como capa de dominios), su ``uid`` y su ``locator`` (la tabla del proyecto)."""

    code: str
    name: str
    dataset: str
    uid: str
    locator: str


def _name_of(settings: object, code: str) -> str:
    """El nombre de la partición en los ajustes (JSON) de la operación que la creó; sin ajustes legibles o sin nombre, su ``code``."""
    if isinstance(settings, str):
        try:
            found = json.loads(settings)
        except ValueError:
            return code
        name = found.get("name") if isinstance(found, dict) else None
        if isinstance(name, str) and name.strip():
            return name.strip()
    return code


def partitions(conn: sqlite3.Connection, version_uid: str) -> tuple[PartitionInfo, ...]:
    """Las particiones vivas de la versión ``version_uid`` (los datos ``res_phs_…``), **por código** (``phs_001``, ``phs_002``…: la última, la de mayor código, va al final); ninguna sin versión
    (``""``), sin la tabla de datos o en un proyecto del esquema 2. Solo lee."""
    if not version_uid or not _exists(conn, "gb_dataset"):
        return ()
    marks = ", ".join("?" for _ in _LIVE)
    sql = (f"SELECT d.uid, d.name, d.locator, o.settings FROM gb_dataset d LEFT JOIN gb_operation o ON o.uid = d.operation_uid "
           f"WHERE substr(d.name, 1, ?) = ? AND d.status IN ({marks}) AND d.version_uid = ? ORDER BY d.name")
    try:
        rows = conn.execute(sql, (len(_PHASE_PREFIX), _PHASE_PREFIX, *_LIVE, version_uid)).fetchall()
    except sqlite3.OperationalError as exc:  # el esquema 2: sin versiones (ni operaciones con ajustes legibles)
        if "version_uid" in str(exc):
            return ()
        raise
    found = []
    for uid, name, locator, settings in rows:
        code = str(name)[len(_PHASE_PREFIX):]
        found.append(PartitionInfo(code, _name_of(settings, code), str(name), str(uid), str(locator)))
    return tuple(found)


def advance_codes(conn: sqlite3.Connection, version_uid: str) -> tuple[str, ...]:
    """Los códigos de los planes que tienen sus avances creados en la versión ``version_uid`` (los datos vivos ``res_adv_<plan>`` de **esa** versión), por nombre. No cuenta las toneladas (``res_atn_…``),
    la capa propuesta (``res_apx_…``) ni lo de otra versión, descartado o sustituido; ninguno sin versión (``""``: los avances son de una versión), sin la tabla de datos o en un proyecto del esquema 2."""
    if not version_uid or not _exists(conn, "gb_dataset"):
        return ()
    marks = ", ".join("?" for _ in _LIVE)
    sql = f"SELECT name FROM gb_dataset WHERE substr(name, 1, ?) = ? AND status IN ({marks}) AND version_uid = ? ORDER BY name"
    try:
        rows = conn.execute(sql, (len(_ADVANCES_PREFIX), _ADVANCES_PREFIX, *_LIVE, version_uid)).fetchall()
    except sqlite3.OperationalError as exc:  # el esquema 2: sin versiones
        if "version_uid" in str(exc):
            return ()
        raise
    return tuple(str(name)[len(_ADVANCES_PREFIX):] for (name,) in rows)


def has_advances(conn: sqlite3.Connection, version_uid: str) -> bool:
    """Si la versión ``version_uid`` tiene los avances de algún plan creados (:func:`advance_codes`)."""
    return bool(advance_codes(conn, version_uid))


def has_surfaces(conn: sqlite3.Connection, version_uid: str) -> bool:
    """Si hay alguna superficie de la que partir en la versión ``version_uid``: una rejilla viva del proyecto o de esa versión que no es un resultado de ``res`` (las excavaciones, los MDT y las
    diferencias de la cubicación no son superficies que ofrezca ``reserves.surfaces.surface_choices``). Sin la tabla de datos, no; en un proyecto del esquema 2 (sin versiones), las del proyecto."""
    if not _exists(conn, "gb_dataset"):
        return False
    marks = ", ".join("?" for _ in _LIVE)
    base = f"SELECT 1 FROM gb_dataset WHERE kind = 'raster' AND module <> 'res' AND status IN ({marks})"
    try:
        return conn.execute(f"{base} AND version_uid IN ('', ?) LIMIT 1", (*_LIVE, version_uid)).fetchone() is not None
    except sqlite3.OperationalError as exc:  # el esquema 2: sin versiones
        if "version_uid" not in str(exc):
            raise
        return conn.execute(f"{base} LIMIT 1", _LIVE).fetchone() is not None


def has_feature_layers(conn: sqlite3.Connection) -> bool:
    """Si el proyecto tiene alguna capa de entidades (``gis_fea_…``) viva: lo que «Comprobar fases…» puede comprobar."""
    return _live_named(conn, _FEATURE_PREFIX, None)


def has_plan(conn: sqlite3.Connection) -> bool:
    """Si el proyecto tiene algún plan de avances (una fila de ``res_plan``)."""
    from .plan_store import PLAN_TABLE  # al usarlo: no al registrar (RNF-001-03)

    return _exists(conn, PLAN_TABLE) and conn.execute(f"SELECT 1 FROM {PLAN_TABLE} LIMIT 1").fetchone() is not None


def has_advance_ramps(conn: sqlite3.Connection, version_uid: str) -> bool:
    """Si algún avance de algún plan nombra una rampa por guía con los valores de la versión ``version_uid`` (spec 032, T32): un valor ``res.plan.{p}.ramps.{f}.{i}`` con algún código, el de la
    versión o, si la versión no lo tiene, el del proyecto. Sin la tabla de parámetros, no."""
    if not _exists(conn, "gb_parameter"):
        return False
    sql = ("SELECT 1 FROM gb_parameter AS p WHERE p.key GLOB 'res.plan.*.ramps.*.*' AND p.value IS NOT NULL AND trim(p.value, ' \"') <> '' AND p.value <> 'null' "
           "AND ((p.scope = 'version' AND p.scope_uid = ?) OR (p.scope = 'project' AND NOT EXISTS ("
           "SELECT 1 FROM gb_parameter AS q WHERE q.key = p.key AND q.scope = 'version' AND q.scope_uid = ?))) LIMIT 1")
    return conn.execute(sql, (version_uid, version_uid)).fetchone() is not None


def suggest_partition(candidates: Sequence[tuple[str, Collection[str]]], needed: Collection[str], active: str | None = None) -> str | None:
    """El código de la partición que propone «Avances por periodo…» (UI-03; T62, M-4): de ``candidates`` (``(código, nombres de sus fases)`` **de la más antigua a la más reciente**), la ``active`` (la del
    objeto ``PHASE`` activo: lo que la persona está mirando) **si tiene todas las fases** de ``needed`` (las del dominio de los frentes del plan); si no, **la más reciente que las tiene todas**; y, si
    ninguna las tiene, la más reciente (el diálogo avisa de lo que le falta). Sin candidatas, ``None``. El H3 proponía la más antigua porque su objeto estaba activo, aunque el plan pidiera una fase
    que ella no tenía."""
    if not candidates:
        return None
    wanted = set(needed)
    serves = {code: wanted <= set(names) for code, names in candidates}
    if active is not None and serves.get(active, False):
        return active
    return next((code for code, _names in reversed(candidates) if serves[code]), candidates[-1][0])


def missing_phases(fronts: Iterable[tuple[str, Iterable[str]]], phases: Collection[str]) -> tuple[tuple[str, str], ...]:
    """De ``fronts`` (``(nombre del frente, fases de su dominio)``, en el orden del plan), cada ``(frente, fase)`` cuya fase **no está en** ``phases`` (los nombres de las fases de la partición elegida), en
    ese orden y sin repetir la fase de un frente (T62, M-4; RF-022-10, RF-022-13: lo que de otro modo rechaza «Calcular» con ``res.advance_phase_unknown``). Vacío si las tiene todas."""
    have = set(phases)
    found: list[tuple[str, str]] = []
    for front, domain in fronts:
        for phase in dict.fromkeys(domain):
            if phase not in have and (front, phase) not in found:
                found.append((front, phase))
    return tuple(found)
