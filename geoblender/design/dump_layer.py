# SPDX-License-Identifier: GPL-3.0-or-later
"""Las capas del destino del estéril para QGIS (spec 031, T19, T25 y T50; HU-031-1, HU-031-2, HU-031-3; RF-031-17, RF-031-19, RF-031-20, RF-015-27, RF-008-56, RF-008-62; plan 031 §5.1, §5.2.3 y H-25;
ADR-0035).

**La fila de la capa de entidades** (T19). La capa de entidades de una versión (``des_enl_<vNN>``, :mod:`design.entity_layer`) enseña cada entidad calculada con su tipo, su estado y sus cifras principales; **el
destino** (``dump``, ``DMP-001``) añade **su prioridad** (``priority``: un parámetro de su entidad, no una cifra) y **su capacidad** (``capacity_m3``: la máxima de su curva; **la del último periodo** en un
relleno de hueco, que da una cifra por periodo, RF-031-18). Este módulo da esas dos cosas a quien arma las fuentes de la capa (:func:`design.entity_store.layer_sources`), leyendo el proyecto sin escribir nada:

- :func:`layer_capacity`: la capacidad que dicen las filas de la cifra ``des.dump_capacity_m3`` de la operación (la última, por periodo en un hueco; pura).
- :func:`layer_values`: la prioridad y la capacidad de un destino en una versión (:class:`DumpLayerValues`).

**Las capas de hallazgos y de estados** (T25; RF-031-08, 17, 24). Los hallazgos de un destino (``des_dfn_``: las depresiones creadas, la capacidad que le quitan las zonas, los topes superados) y los de un
estado (``des_dsr_``: lo que pisa un corte posterior) son tablas **sin geometría**; para QGIS se enseñan como **una capa de puntos** (``des_dfl_<vNN>``: una fila por hallazgo **con lugar**, en el CRS del proyecto,
con su destino, su clase, su código, el periodo, la cifra y su tope, el área, el volumen y **su texto en español**) y **una tabla** (``des_dsl_<vNN>``: el estado de cada destino al final de cada periodo, con
su volumen acumulado, el de su superficie, el ancla, el desplazamiento, el área, la altura y la coronación). Cada fila de las dos dice de qué estado sale (``stage``: una versión puede tener varios). Los textos
llevan **el formato por magnitud de la ficha** (:meth:`~.dump_card.FindingFact.text`, UI-07). Son **salidas, no editables a mano** (RF-008-56): sus campos van de solo lectura en su estilo
(:func:`findings_style`, un renderizador por reglas con **un color y un rótulo por clase**, UI-31, y la nota de la capa; :func:`states_style`, la de la tabla de estados) y se reescriben enteras desde las
tablas (:func:`write_findings_layer`, :func:`write_states_table`): mismas filas, mismos bytes. Un hallazgo sin lugar (un tope sin declarar, la distancia a la cresta por defecto) no es de un sitio y no sale
en el mapa (:func:`finding_rows` los cuenta).

**La operación** (T50; decisión B-1 de Samuel del 30/11/2026, opción B de ``verificacion.md`` §5; el patrón de ``design.pit_layer``). ``des.dump_layer`` es la operación de la **versión** que escribe las dos:
los hallazgos de los **destinos calculados y vivos** (de sus ``des_dfn_``) y los estados de los **estados vigentes** (de sus ``des_dsr_``, solo las filas de destinos vivos: **lo de un destino descartado se
retira**), sin cambiar nada de ellos. Una tabla escrita fuera de una operación quedaría «sin registrar» (RF-008-62). No es una entidad, no deja superficie, nada lee sus datos (es una hoja del grafo: no
cierra el ciclo con la 022), **no se reproduce** y su recálculo reúne él mismo lo vigente. Se regenera tras cada orden de entidades de una versión con destinos
(:func:`~.entity_store.after_entity_change`), tras «Crear estado» (:func:`dump_layer_after_steps`, por ``bl``) y, si no dice lo que dicen las tablas (:func:`dump_layer_pending`), al terminar «Recalcular lo
obsoleto» (:func:`~.entity_store.layers_sync_steps`) y al dar por bueno un apoyo. «Recalcular lo obsoleto» la rehace por el grafo cuando cambian los hallazgos o los estados que lee.

Perezoso (RNF-001-03): lo importan ``entity_store`` y ``store`` al usarlo. Python puro (nivel 8).
"""

from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
from collections.abc import Generator, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.constraints.styles import QGIS_VERSION, StyleRow
from ..core.datasets import external as dataset_external
from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import DatasetStatus
from ..core.gpkg.base import ColumnDef, create_attribute_table, create_feature_table, set_column_titles
from ..core.gpkg.wkb import decode_geometry, encode_geometry
from ..core.params import ParameterStore
from ..core.project.model import Progress
from ..core.provenance.operations import OperationHandle
from ..core.provenance.recompute import RecomputeRequest
from ..core.versions import read as versions_read
from ..core.versions.model import Version, version_locator
from ..gis.masks.compile import STEP_BUDGET_S
from ..gis.store import StoreProject
from . import entities, entity_store, pipeline, provenance
from .dump_card import FindingFact
from .dump_model import FindingCode
from .entities import EntityKind, EntityState
from .entity_layer import LAYER_STATES
from .messages import DesignError
from .params import DumpParam, entity_key
from .preview import Notice
from .store import _STORE_PHASE, DUMP_FINDING_COLUMNS, DUMP_STAGE_COLUMNS, DesignWriter, OperationStart, Stored, _start, _store_steps, require_version

__all__ = [
    "CAPACITY_FIGURE",
    "FINDINGS_COLUMN_NAMES",
    "FINDINGS_COLUMN_TITLES",
    "FINDINGS_LAYER",
    "FINDINGS_STYLE_NAME",
    "FINDING_KINDS",
    "STATES_COLUMN_NAMES",
    "STATES_COLUMN_TITLES",
    "STATES_LAYER",
    "STATES_STYLE_NAME",
    "DumpLayerRefresh",
    "DumpLayerSources",
    "DumpLayerValues",
    "FindingRow",
    "PreparedDumpLayer",
    "StageSource",
    "StateRow",
    "create_findings_layer_table",
    "create_states_table",
    "dump_layer_after_steps",
    "dump_layer_pending",
    "dump_layer_sources",
    "dump_layer_steps",
    "dump_layer_sync_steps",
    "finding_rows",
    "findings_layer_table",
    "findings_style",
    "layer_capacity",
    "layer_values",
    "prepare_dump_layer",
    "read_findings_layer",
    "read_states_table",
    "recompute_dump_layer",
    "run_dump_layer",
    "shown_dumps",
    "stage_rows",
    "states_style",
    "states_table",
    "write_findings_layer",
    "write_states_table",
]
LOGGER = logging.getLogger(__name__)

CAPACITY_FIGURE = "des.dump_capacity_m3"
"""La cifra de la capacidad de un destino (``provenance.DUMP_FIGURES``): una con el ámbito ``{"dump": código}`` y, en un relleno de hueco, una por periodo (``{"dump": código, "period": p}``)."""
_CAPACITY_ROWS = "SELECT scope, value FROM gb_figure WHERE operation_uid = ? AND key = ? ORDER BY fid"


@dataclass(frozen=True, slots=True)
class DumpLayerValues:
    """Lo que la capa de entidades enseña de un destino además de sus cifras principales: su ``priority`` (entero ≥ 1; ``None`` si la versión no tiene el parámetro) y su ``capacity_m3`` (m³; ``None`` si la
    operación no registró la cifra)."""

    priority: int | None
    capacity_m3: float | None


def layer_capacity(rows: Iterable[tuple[str, float]]) -> float | None:
    """La capacidad que enseña la capa según las filas ``(ámbito en JSON, valor)`` de la cifra de capacidad de la operación, **en el orden en que se registraron**: la única de una escombrera exterior y, en un
    relleno de hueco, **la del último periodo** (la capacidad final, H-7). ``None`` sin filas."""
    last: float | None = None
    for scope, value in rows:
        json.loads(scope)  # un ámbito que no es JSON es un error del programa
        last = float(value)
    return last


def layer_values(project: Any, conn: sqlite3.Connection, version_uid: str, code: str, operation_uid: str) -> DumpLayerValues:
    """La prioridad y la capacidad del destino ``code`` de la versión ``version_uid`` (``operation_uid``: su operación vigente), con la instantánea de ``conn``. Solo lee."""
    record = ParameterStore(project).get(entity_key(code, DumpParam.PRIORITY), version=version_uid, conn=conn)
    value = None if record is None else record.value
    priority = int(value) if isinstance(value, int | float) and not isinstance(value, bool) and float(value) >= 1.0 and float(value) == int(value) else None
    capacity = layer_capacity((str(scope), float(number)) for scope, number in conn.execute(_CAPACITY_ROWS, (operation_uid, CAPACITY_FIGURE)).fetchall() if number is not None)
    return DumpLayerValues(priority, capacity)


# --- Las capas de hallazgos y de estados (T25) ------------------------------------------------------------------------------------------

FINDINGS_LAYER = "des_dfl"
STATES_LAYER = "des_dsl"
"""El nombre de la capa de hallazgos y el de la tabla de estados de una versión (``des_dfl_<vNN>``, ``des_dsl_<vNN>``; ``core.versions.model.version_locator``)."""
FINDINGS_IDENTIFIER = "Hallazgos de los destinos"
STATES_IDENTIFIER = "Estados de los destinos"
FINDINGS_STYLE_NAME = "Hallazgos de los destinos"
STATES_STYLE_NAME = "Estados de los destinos"
"""Los nombres de los estilos de la capa de hallazgos y de la tabla de estados (como mucho 30 caracteres, ``TEXT(30)`` de QGIS): por ellos se reconocen los que escribió Geoblender."""
FINDING_KINDS: Mapping[str, tuple[str, tuple[int, int, int]]] = MappingProxyType({
    "depression": ("Depresión creada", (0, 114, 178)),
    "lost_zone": ("Capacidad perdida por una zona", (140, 86, 30)),
    "cap": ("Tope superado", (213, 94, 0)),
    "overlap": ("Pisa un corte posterior", (204, 121, 167)),
    "spill": ("Derrames solapados", (230, 159, 0)),
})
"""La clase de un hallazgo (``kind``) → (su rótulo de leyenda, su color ``r, g, b``: la paleta de Okabe e Ito, legible con daltonismo; UI-31: el color no va solo, la regla lleva su rótulo)."""
_KIND_OF: Mapping[str, str] = MappingProxyType({
    FindingCode.DEPRESSION.value: "depression", FindingCode.LOST_ZONE.value: "lost_zone", FindingCode.LOST_ZONES_CAPPED.value: "lost_zone", FindingCode.CAP_AREA.value: "cap",
    FindingCode.CAP_VOLUME.value: "cap", FindingCode.OUTSIDE_FILL.value: "cap", FindingCode.STAGE_OVER_CUT.value: "overlap", FindingCode.SPILL_OVERLAP.value: "spill"})
_OTHER_LABEL, _OTHER_COLOR = "Otro hallazgo", (110, 110, 110)
_TABLE = re.compile(r"[a-z][a-z0-9_]{0,62}")
_DUMP = re.compile(r"DMP-[0-9]{3,}")
GEOMETRY_TYPE = "POINT"

FINDINGS_COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("dump", "TEXT", True), ColumnDef("kind", "TEXT", True), ColumnDef("code", "TEXT", True), ColumnDef("period", "TEXT", True, "''"), ColumnDef("later", "TEXT", True, "''"),
    ColumnDef("value", "DOUBLE", False), ColumnDef("limit_value", "DOUBLE", False), ColumnDef("area_m2", "DOUBLE", False), ColumnDef("volume_m3", "DOUBLE", False), ColumnDef("text", "TEXT", True),
    ColumnDef("stage", "TEXT", True, "''"))
FINDINGS_COLUMN_NAMES: tuple[str, ...] = tuple(column.name for column in FINDINGS_COLUMNS)
"""Las columnas de ``des_dfl_<vNN>`` además de ``fid`` y ``geom``, en su orden: el destino (``dump``), la clase (``kind``: una de :data:`FINDING_KINDS` o ``other``), el código del hallazgo (``des.dump_*``), el
periodo y el periodo posterior que pisa (``later``; vacíos si no son de uno), la cifra y su tope, el área, el volumen, **su texto en español** y el estado del que sale (``stage``: vacío en un hallazgo
de un destino)."""
FINDINGS_COLUMN_TITLES: Mapping[str, str] = MappingProxyType({
    "dump": "Destino", "kind": "Clase", "code": "Código del hallazgo", "period": "Periodo", "later": "Periodo posterior", "value": "Valor", "limit_value": "Tope", "area_m2": "Área (m²)",
    "volume_m3": "Volumen (m³)", "text": "Hallazgo", "stage": "Nombre del estado"})
STATES_COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("dump", "TEXT", True), ColumnDef("period", "TEXT", True), ColumnDef("volume_m3", "DOUBLE", False), ColumnDef("surface_m3", "DOUBLE", False), ColumnDef("anchor_m", "DOUBLE", False),
    ColumnDef("shift_m", "DOUBLE", False), ColumnDef("area_m2", "DOUBLE", False), ColumnDef("height_max_m", "DOUBLE", False), ColumnDef("crown_m", "DOUBLE", False), ColumnDef("stage", "TEXT", True, "''"))
_STATE_NUMBERS = tuple(column.name for column in STATES_COLUMNS if column.sql_type == "DOUBLE")
STATES_COLUMN_NAMES: tuple[str, ...] = tuple(column.name for column in STATES_COLUMNS)
"""Las columnas de ``des_dsl_<vNN>`` además de ``fid``, en su orden: el destino, el periodo, el volumen acumulado que le colocó el balance, el de su superficie, el ancla del banco parcial, su desplazamiento
hacia dentro, el área, la altura máxima y la cota de coronación (vacíos en un destino sin nada colocado) y el nombre del estado del que sale la fila (``stage``)."""
STATES_COLUMN_TITLES: Mapping[str, str] = MappingProxyType({
    "dump": "Destino", "period": "Periodo", "volume_m3": "Volumen acumulado (m³)", "surface_m3": "Volumen de la superficie (m³)", "anchor_m": "Ancla (m)", "shift_m": "Desplazamiento (m)",
    "area_m2": "Área (m²)", "height_max_m": "Altura máxima (m)", "crown_m": "Coronación (m)", "stage": "Nombre del estado"})
if set(FINDINGS_COLUMN_TITLES) != set(FINDINGS_COLUMN_NAMES) or set(STATES_COLUMN_TITLES) != set(STATES_COLUMN_NAMES):  # pragma: no cover - un error del programa
    raise RuntimeError("cada columna de las capas de los destinos lleva su título")
_FINDINGS_NOTE = ("Hallazgos de los destinos de esta versión (Geoblender): una fila por hallazgo con lugar (depresiones creadas, capacidad perdida por una zona, topes superados, lo que pisa un corte posterior); "
                  "no se edita a mano, se corrige en el destino. Si la edita, Geoblender la bloquea.")
_FINDINGS_DESCRIPTION = "Geoblender: un color y un rótulo por clase de hallazgo de los destinos, con el destino en el mapa (no se edita a mano)"
_STATES_NOTE = ("Estados de los destinos de esta versión (Geoblender): una fila por destino y periodo de cada estado vigente; no se edita a mano, se corrige en el destino, en el balance o en su estado. "
                "Si la edita, Geoblender la bloquea.")
_STATES_DESCRIPTION = "Geoblender: los estados de los destinos, de solo lectura (no se edita a mano)"


def findings_layer_table(version_code: str) -> str:
    """La capa de hallazgos de la versión ``version_code`` («V01»): ``des_dfl_v01``. ``ValueError`` con un código que no es el de una versión."""
    return version_locator(FINDINGS_LAYER, version_code)


def states_table(version_code: str) -> str:
    """La tabla de estados de la versión ``version_code``: ``des_dsl_v01``."""
    return version_locator(STATES_LAYER, version_code)


def _check_table(table: object) -> str:
    if not isinstance(table, str) or _TABLE.fullmatch(table) is None:
        raise ValueError(f"{table!r} no es el nombre de una tabla del GeoPackage (un identificador en minúsculas: letras, cifras y «_», empezando por una letra)")
    return table


def _exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


def _real(value: object, what: str, *, none: bool = True) -> float | None:
    if value is None and none:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float | np.floating):
        raise TypeError(f"{what} es un número, no {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{what} es un número finito, no {value!r}")
    return number


def _dump(value: object) -> str:
    if not isinstance(value, str) or _DUMP.fullmatch(value) is None:
        raise ValueError(f"el destino de una fila es su código (DMP-001), no {value!r}")
    return value


def _label(value: object, what: str, *, empty: bool = True) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{what} es un texto, no {value!r}")
    if not empty and not value.strip():
        raise ValueError(f"{what} es un texto con algo escrito")
    return value


@dataclass(frozen=True, slots=True)
class FindingRow:
    """Un hallazgo con lugar de un destino (una fila de ``des_dfl_<vNN>``): su ``dump`` (``DMP-001``), su ``kind`` (una de :data:`FINDING_KINDS` u ``other``), su ``code`` (``des.dump_*``), su ``text``
    en español, su lugar absoluto ``(x, y)`` en float64, el ``period`` y el periodo posterior que pisa (``later``; ``""`` si no son de uno), la cifra y su tope (``value``, ``limit_value``), el ``area_m2``,
    el ``volume_m3`` y el estado del que sale (``stage``; ``""`` en un hallazgo de un destino). ``layer`` y ``fid``: de una leída. Los errores son del programa (``TypeError`` o ``ValueError``)."""

    dump: str
    kind: str
    code: str
    text: str
    x: float
    y: float
    period: str = ""
    later: str = ""
    value: float | None = None
    limit_value: float | None = None
    area_m2: float | None = None
    volume_m3: float | None = None
    stage: str = ""
    layer: str = ""
    fid: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "dump", _dump(self.dump))
        if self.kind not in FINDING_KINDS and self.kind != "other":
            raise ValueError(f"la clase de un hallazgo es una de {tuple(FINDING_KINDS)} u «other», no {self.kind!r}")
        object.__setattr__(self, "code", _label(self.code, "el código de un hallazgo", empty=False))
        object.__setattr__(self, "text", _label(self.text, "el texto de un hallazgo", empty=False))
        object.__setattr__(self, "period", _label(self.period, "el periodo de un hallazgo"))
        object.__setattr__(self, "later", _label(self.later, "el periodo posterior de un hallazgo"))
        object.__setattr__(self, "stage", _label(self.stage, "el estado de un hallazgo"))
        for name in ("x", "y"):
            object.__setattr__(self, name, _real(getattr(self, name), f"«{name}» de un hallazgo", none=False))
        for name in ("value", "limit_value", "area_m2", "volume_m3"):
            object.__setattr__(self, name, _real(getattr(self, name), f"«{name}» de un hallazgo"))
        object.__setattr__(self, "layer", str(self.layer))
        object.__setattr__(self, "fid", int(self.fid))


@dataclass(frozen=True, slots=True)
class StateRow:
    """El estado de un destino al final de un periodo (una fila de ``des_dsl_<vNN>``): ``dump``, ``period`` y las cifras de :data:`STATES_COLUMNS` (``None`` donde el cálculo no las da, en un destino sin nada
    colocado) y el nombre del estado del que sale (``stage``). ``fid``: de una leída."""

    dump: str
    period: str
    volume_m3: float | None = None
    surface_m3: float | None = None
    anchor_m: float | None = None
    shift_m: float | None = None
    area_m2: float | None = None
    height_max_m: float | None = None
    crown_m: float | None = None
    stage: str = ""
    fid: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "dump", _dump(self.dump))
        object.__setattr__(self, "period", _label(self.period, "el periodo de un estado", empty=False))
        for name in _STATE_NUMBERS:
            object.__setattr__(self, name, _real(getattr(self, name), f"«{name}» de un estado"))
        object.__setattr__(self, "stage", _label(self.stage, "el nombre de un estado"))
        object.__setattr__(self, "fid", int(self.fid))


# --- De las tablas a las filas --------------------------------------------------------------------------------------------------------------


def _finding_values(detail: str) -> dict[str, object]:
    """Los valores del texto de un hallazgo (``detail``, JSON); ninguno si no se pueden leer."""
    try:
        found = json.loads(detail) if detail else {}
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def _text_of(fact: FindingFact, language: str, periods: Mapping[str, str] | None = None) -> str:
    """El texto del hallazgo ``fact`` en ``language`` **con el formato por magnitud de la ficha** (:meth:`~.dump_card.FindingFact.text`; UI-07, hallazgo A-5) y los periodos por su nombre (``periods``); su código
    si no se puede escribir."""
    try:
        return fact.text(language, periods=periods)
    except (ValueError, KeyError):
        return fact.code


def finding_rows(dump: str, rows: Iterable[Sequence[Any]], *, language: str = "es") -> tuple[tuple[FindingRow, ...], int]:
    """Las filas de la capa de hallazgos de ``des_dfn_`` del destino ``dump`` (``rows``: las de :data:`~.store.DUMP_FINDING_COLUMNS`, en su orden: ``code, period, value, limit_value, area_m2, volume_m3, x, y,
    detail``) y **cuántos hallazgos no tienen lugar** (no salen en el mapa: «no hay un tope declarado» no es de un sitio). Cada texto, en ``language`` con los valores de su ``detail`` y el formato por magnitud
    de la ficha. ``ValueError`` si una fila no tiene nueve columnas."""
    found: list[FindingRow] = []
    unplaced = 0
    for row in rows:
        if len(row) != 9:
            raise ValueError(f"una fila de los hallazgos de un destino lleva nueve columnas, no {len(row)}")
        code, period, value, limit, area, volume, x, y, detail = row
        if x is None or y is None:
            unplaced += 1
            continue
        fact = FindingFact(str(code), str(period or ""), value, limit, area, volume, (float(x), float(y)), _finding_values(str(detail or "")))
        found.append(FindingRow(dump, _KIND_OF.get(fact.code, "other"), fact.code, _text_of(fact, language), float(x), float(y), fact.period, "", value, limit, area, volume))
    return tuple(found), unplaced


def stage_rows(rows: Iterable[Sequence[Any]], *, language: str = "es", stage: str = "", periods: Mapping[str, str] | None = None) -> tuple[tuple[StateRow, ...], tuple[FindingRow, ...], int]:
    """Los estados y los hallazgos de ``des_dsr_`` (``rows``: las de :data:`~.store.DUMP_STAGE_COLUMNS`, en su orden) del estado de nombre ``stage``: **las filas de estado** (``finding`` vacío; una por destino
    y periodo), **las de hallazgo** de RF-031-24 (``finding`` ≠ ``""``: lo que el destino pisa de un periodo posterior, con su lugar) y cuántos hallazgos no tienen lugar. ``ValueError`` si una fila no tiene
    catorce columnas. ``periods``: el nombre de cada periodo (código → nombre) con que se escribe el **texto** de un hallazgo (UI-08; T51, H3R-4); las columnas ``period`` y ``later`` siguen con el código."""
    states: list[StateRow] = []
    findings: list[FindingRow] = []
    unplaced = 0
    for row in rows:
        if len(row) != 14:
            raise ValueError(f"una fila de los estados de los destinos lleva catorce columnas, no {len(row)}")
        dump, period, volume, surface, anchor, shift, area, height, crown, finding, later, x, y, detail = row
        if not finding:
            states.append(StateRow(dump, period, volume, surface, anchor, shift, area, height, crown, stage))
        elif x is None or y is None:
            unplaced += 1
        else:
            fact = FindingFact(str(finding), str(period), None, None, area, volume, (float(x), float(y)), _finding_values(str(detail or "")))
            findings.append(FindingRow(dump, _KIND_OF.get(fact.code, "other"), fact.code, _text_of(fact, language, periods), float(x), float(y), str(period), str(later or ""), None, None, area, volume, stage))
    return tuple(states), tuple(findings), unplaced


# --- Las tablas --------------------------------------------------------------------------------------------------------------------------------


def create_findings_layer_table(conn: sqlite3.Connection, table: str, srs_id: int) -> bool:
    """Crea en la transacción de ``conn`` la capa de puntos ``table`` de los hallazgos (:data:`FINDINGS_COLUMNS`, ``POINT`` 2D con el CRS ``srs_id``, el del proyecto) con los títulos en español, y la registra
    en ``gpkg_contents`` y ``gpkg_geometry_columns``; ``True`` si la creó y ``False`` si ya estaba. ``ValueError`` si ``table`` no es un nombre de tabla; ``ValidationError`` de ``core.gpkg`` si ``srs_id`` no está."""
    _check_table(table)
    if _exists(conn, table):
        return False
    suffix = table.rpartition("_")[2]
    label = f"{FINDINGS_IDENTIFIER} {suffix.upper()}" if re.fullmatch(r"v[0-9]+", suffix) else f"{FINDINGS_IDENTIFIER} ({table})"
    create_feature_table(conn, table, GEOMETRY_TYPE, srs_id, False, FINDINGS_COLUMNS, label, f"{FINDINGS_IDENTIFIER}, de Geoblender: una por versión, no editable a mano")
    set_column_titles(conn, table, FINDINGS_COLUMN_TITLES)
    return True


def create_states_table(conn: sqlite3.Connection, table: str) -> bool:
    """Crea en la transacción de ``conn`` la tabla de estados ``table`` (:data:`STATES_COLUMNS`, sin geometría) con los títulos en español; ``True`` si la creó y ``False`` si ya estaba."""
    _check_table(table)
    if _exists(conn, table):
        return False
    suffix = table.rpartition("_")[2]
    label = f"{STATES_IDENTIFIER} {suffix.upper()}" if re.fullmatch(r"v[0-9]+", suffix) else f"{STATES_IDENTIFIER} ({table})"
    create_attribute_table(conn, table, STATES_COLUMNS, label, f"{STATES_IDENTIFIER}, de Geoblender: una por versión, no editable a mano")
    set_column_titles(conn, table, STATES_COLUMN_TITLES)
    return True


def _srs_of(conn: sqlite3.Connection, table: str) -> int:
    found = conn.execute("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name = ?", (table,)).fetchone()
    if found is None:
        raise ValueError(f"«{table}» no es una capa registrada en gpkg_geometry_columns")
    return int(found[0])


def _finding_order(row: FindingRow) -> tuple[str, str, str, str, str, str, float, float]:
    """El orden de las filas de la capa de hallazgos: el destino, la clase, el código, el periodo, el posterior, el estado y el lugar."""
    return (row.dump, row.kind, row.code, row.period, row.later, row.stage, row.x, row.y)


def write_findings_layer(conn: sqlite3.Connection, table: str, rows: Iterable[FindingRow], *, srs_id: int | None = None) -> tuple[int, ...]:
    """Reescribe la capa ``table`` de los hallazgos con ``rows`` y devuelve sus ``fid`` (la capa es una salida: se **sustituye entera**, por destino, clase, código, periodo, estado y lugar, con los ``fid`` desde 1:
    las mismas filas dan los mismos bytes, sea cual sea su orden). Si no existe, la crea con el CRS ``srs_id``; si existe, ``srs_id`` (si se da) es el suyo. Coordenadas **absolutas en float64**.
    ``TypeError`` si una fila no es una :class:`FindingRow`; ``ValueError`` si falta el SRS de una capa que no existe o no es el de la que existe. No escribe nada si rechaza alguna; no confirma."""
    found = tuple(rows)
    _check_table(table)
    for item in found:
        if not isinstance(item, FindingRow):
            raise TypeError(f"una fila de la capa de hallazgos es una FindingRow, no {item!r}")
    if _exists(conn, table):
        srs = _srs_of(conn, table)
        if srs_id is not None and srs_id != srs:
            raise ValueError(f"«{table}» está en el SRS {srs}, no en el {srs_id}")
    elif srs_id is None:
        raise ValueError(f"«{table}» no existe: crearla pide el SRS del proyecto")
    else:
        srs = srs_id
    create_findings_layer_table(conn, table, srs)
    conn.execute(f'DELETE FROM "{table}"')
    conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
    columns = ", ".join(("geom", *FINDINGS_COLUMN_NAMES))
    marks = ", ".join("?" for _ in range(len(FINDINGS_COLUMN_NAMES) + 1))
    fids = []
    for item in sorted(found, key=_finding_order):
        blob = encode_geometry(GEOMETRY_TYPE, np.array([item.x, item.y], dtype=np.float64), srs, False)
        cursor = conn.execute(f'INSERT INTO "{table}" ({columns}) VALUES ({marks})', (blob, *(getattr(item, name) for name in FINDINGS_COLUMN_NAMES)))
        fids.append(int(cursor.lastrowid or 0))
    return tuple(fids)


def write_states_table(conn: sqlite3.Connection, table: str, rows: Iterable[StateRow]) -> tuple[int, ...]:
    """Reescribe la tabla de estados ``table`` con ``rows`` (en el orden en que llegan: el de la tabla del balance) y devuelve sus ``fid``; si no existe, la crea. Como :func:`write_findings_layer`, la
    sustituye entera. ``TypeError`` si una fila no es una :class:`StateRow`."""
    found = tuple(rows)
    _check_table(table)
    for item in found:
        if not isinstance(item, StateRow):
            raise TypeError(f"una fila de la tabla de estados es una StateRow, no {item!r}")
    create_states_table(conn, table)
    conn.execute(f'DELETE FROM "{table}"')
    conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
    marks = ", ".join("?" for _ in STATES_COLUMN_NAMES)
    insert = f'INSERT INTO "{table}" ({", ".join(STATES_COLUMN_NAMES)}) VALUES ({marks})'
    return tuple(int(conn.execute(insert, tuple(getattr(item, name) for name in STATES_COLUMN_NAMES)).lastrowid or 0) for item in found)


def read_findings_layer(conn: sqlite3.Connection, table: str) -> tuple[FindingRow, ...]:
    """Los hallazgos de la capa ``table``, por ``fid`` y con su lugar; ninguno si la tabla no existe. ``ValueError`` si una fila no tiene un punto."""
    _check_table(table)
    if not _exists(conn, table):
        return ()
    found = []
    for fid, blob, *values in conn.execute(f'SELECT fid, geom, {", ".join(FINDINGS_COLUMN_NAMES)} FROM "{table}" ORDER BY fid'):
        if blob is None:
            raise ValueError(f"la fila {fid} de «{table}» no tiene geometría")
        geometry = decode_geometry(bytes(blob), external=True)
        if geometry.geometry_type != "POINT":
            raise ValueError(f"la geometría de un hallazgo es un punto, no {geometry.geometry_type}")
        x, y = (float(number) for number in np.asarray(geometry.coords, dtype=np.float64).ravel()[:2])
        named = dict(zip(FINDINGS_COLUMN_NAMES, values, strict=True))
        found.append(FindingRow(x=x, y=y, layer=table, fid=int(fid), **named))
    return tuple(found)


def read_states_table(conn: sqlite3.Connection, table: str) -> tuple[StateRow, ...]:
    """Los estados de la tabla ``table``, por ``fid``; ninguno si no existe."""
    _check_table(table)
    if not _exists(conn, table):
        return ()
    return tuple(StateRow(*values, fid=int(fid)) for fid, *values in conn.execute(f'SELECT fid, {", ".join(STATES_COLUMN_NAMES)} FROM "{table}" ORDER BY fid'))


# --- El estilo de QGIS -------------------------------------------------------------------------------------------------------------------------


def _attr(text: str) -> str:
    return text.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def _marker(index: int, rgb: tuple[int, int, int]) -> str:
    options = (("color", f"{rgb[0]},{rgb[1]},{rgb[2]},255"), ("name", "circle"), ("outline_color", "30,30,30,255"), ("outline_style", "solid"), ("outline_width", "0.4"), ("outline_width_unit", "MM"),
               ("size", "3.5"), ("size_unit", "MM"))
    lines = "\n".join(f'      <Option name="{key}" type="QString" value="{value}"/>' for key, value in options)
    return (f'   <symbol type="marker" name="{index}" alpha="1" clip_to_extent="1" force_rhr="0">\n    <layer class="SimpleMarker" enabled="1" locked="0" pass="0">\n'
            f'     <Option type="Map">\n{lines}\n     </Option>\n    </layer>\n   </symbol>')


def findings_style(conn: sqlite3.Connection, table: str) -> StyleRow:
    """El estilo por defecto de la capa de hallazgos ``table`` (véase el módulo): un renderizador por reglas con **una regla por clase** (:data:`FINDING_KINDS`, con su rótulo y su color) y «otro hallazgo»,
    el destino como rótulo del mapa, **todos los campos de la capa de solo lectura** (``editable="0"``: QGIS los da por de solo lectura en el formulario y la tabla; la marca de capa no viaja en un
    estilo, RF-008-56) y la nota de la capa. Los campos son los que la tabla tiene de verdad. ``ValueError`` si ``table`` no es una capa de hallazgos que existe."""
    _check_table(table)
    if not _exists(conn, table) or re.fullmatch(rf"{FINDINGS_LAYER}_v[0-9]+", table) is None:
        raise ValueError(f"«{table}» no es la capa de hallazgos de una versión ({FINDINGS_LAYER}_<vNN>) que exista")
    geometry = {str(row[0]) for row in conn.execute("SELECT column_name FROM gpkg_geometry_columns WHERE table_name = ?", (table,))}
    fields = [str(row[1]) for row in conn.execute(f'PRAGMA table_info("{table}")') if str(row[1]) not in geometry]
    known = ", ".join(f"'{kind}'" for kind in FINDING_KINDS)
    items = [(label, f"&quot;kind&quot; = '{kind}'", rgb) for kind, (label, rgb) in FINDING_KINDS.items()]
    items.append((_OTHER_LABEL, f"coalesce(&quot;kind&quot;, '') NOT IN ({known})", _OTHER_COLOR))
    rules = "\n".join(f'   <rule key="{{5d0a9f31-7c2e-4b6a-8e14-3f9d2a6c{number:04x}}}" filter="{condition}" label="{_attr(label)}" symbol="{number}"/>'
                      for number, (label, condition, _rgb) in enumerate(items))
    symbols = "\n".join(_marker(number, rgb) for number, (_name, _condition, rgb) in enumerate(items))
    labeling = (' <labeling type="simple">\n  <settings calloutType="simple">\n'
                '   <text-style fieldName="dump" isExpression="0" fontSize="9" fontSizeUnit="Point" fontFamily="" namedStyle="Regular" textColor="30,30,30,255" textOpacity="1" multilineHeight="1" '
                'previewBkgrdColor="255,255,255,255">\n    <text-buffer bufferDraw="1" bufferSize="0.8" bufferSizeUnits="MM" bufferColor="255,255,255,255" bufferOpacity="1" bufferJoinStyle="128"/>\n'
                '   </text-style>\n   <placement placement="1" priority="5" dist="0" distUnits="MM"/>\n'
                '   <rendering scaleVisibility="0" obstacle="1" labelPerPart="0" limitNumLabels="0" displayAll="0" upsidedownLabels="0" fontLimitPixelSize="0"/>\n  </settings>\n </labeling>\n')
    editable = " <editable>\n" + "\n".join(f'  <field name="{_attr(name)}" editable="0"/>' for name in fields) + "\n </editable>\n"
    qml = ("<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>\n"
           f'<qgis version="{QGIS_VERSION}" styleCategories="Symbology|Labeling|Forms|Notes" labelsEnabled="1">\n'
           ' <renderer-v2 type="RuleRenderer" symbollevels="0" enableorderby="0" forceraster="0" referencescale="-1">\n'
           f'  <rules key="{{5d0a9f31-7c2e-4b6a-8e14-3f9d2a6c0fff}}">\n{rules}\n  </rules>\n  <symbols>\n{symbols}\n  </symbols>\n </renderer-v2>\n{labeling}'
           f' <userNotes value="{_attr(_FINDINGS_NOTE)}"/>\n{editable}</qgis>\n')
    return StyleRow(FINDINGS_STYLE_NAME, _FINDINGS_DESCRIPTION, qml)


def states_style(conn: sqlite3.Connection, table: str) -> StyleRow:
    """El estilo por defecto de la tabla de estados ``table`` (spec 031, T50; RF-008-56): **todos sus campos de solo lectura** en QGIS y la nota de que no se edita a mano; una tabla de atributos no tiene
    simbología (QGIS lo carga por su ``f_geometry_column`` vacía: ``core.constraints.styles.write_layer_styles``). ``ValueError`` si ``table`` no es la tabla de estados de una versión que exista."""
    _check_table(table)
    if not _exists(conn, table) or re.fullmatch(rf"{STATES_LAYER}_v[0-9]+", table) is None:
        raise ValueError(f"«{table}» no es la tabla de estados de una versión ({STATES_LAYER}_<vNN>) que exista")
    fields = [str(row[1]) for row in conn.execute(f'PRAGMA table_info("{table}")')]
    editable = " <editable>\n" + "\n".join(f'  <field name="{_attr(name)}" editable="0"/>' for name in fields) + "\n </editable>\n"
    qml = ("<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>\n"
           f'<qgis version="{QGIS_VERSION}" styleCategories="Forms|Notes">\n'
           f' <userNotes value="{_attr(_STATES_NOTE)}"/>\n{editable}</qgis>\n')
    return StyleRow(STATES_STYLE_NAME, _STATES_DESCRIPTION, qml)


# --- La operación (T50) ------------------------------------------------------------------------------------------------------------------

_LAYER_PHASE = "dump_layer"
_STAGES = ("SELECT o.uid, o.settings FROM gb_operation AS o JOIN gb_revision AS r ON r.uid = o.revision_uid "
           "WHERE r.version_uid = ? AND o.op_type = ? AND o.status = 'done' AND o.superseded_by IS NULL ORDER BY o.fid")
_GONE = frozenset({DatasetStatus.DISCARDED.value, DatasetStatus.SUPERSEDED.value})
"""Los estados de un dato que **ya no está** (descartado o sustituido): la tabla de un estado así no es entrada de las capas ni sale en ellas."""
_INPUT_NAMES = ("SELECT d.name FROM gb_operation_io AS io JOIN gb_dataset AS d ON d.uid = io.item_uid "
                "WHERE io.operation_uid = ? AND io.direction = 'in' AND io.item_kind = 'dataset'")


@dataclass(frozen=True, slots=True)
class StageSource:
    """Un estado vigente del que las capas enseñan filas: el ``name`` de su operación y el nombre de su dato ``des_dsr_`` (``dataset``)."""

    name: str
    dataset: str


@dataclass(frozen=True, slots=True, eq=False)
class DumpLayerSources:
    """Lo que las capas de los destinos de una versión enseñan (:func:`dump_layer_sources`): los destinos calculados y vivos (``dumps``: ``(código, nombre)``, por código) y el nombre de su dato de hallazgos
    (``dump_data``, en el mismo orden), los estados de los que enseñan filas (``stages``, por nombre) y las filas: los hallazgos con lugar (``findings``) y los estados (``states``)."""

    dumps: tuple[tuple[str, str], ...]
    dump_data: tuple[str, ...]
    stages: tuple[StageSource, ...]
    findings: tuple[FindingRow, ...]
    states: tuple[StateRow, ...]

    @property
    def inputs(self) -> frozenset[str]:
        """Los nombres de los datos que las capas consumen."""
        return frozenset((*self.dump_data, *(stage.dataset for stage in self.stages)))


_OWNERS: Mapping[str, tuple[str, str]] = MappingProxyType({"hallazgos": ("Destino", "Dump"), "estados": ("Estado", "State")})
"""Cómo se nombra, en español y en inglés, el dueño de cada dato de origen de las capas."""


def _where(table: str, what: str, name: str, version: Version) -> dict[str, str]:
    """Dónde está un rechazo de un dato de origen: el objeto, el campo, la tabla, la versión y el dueño (el destino o el estado por su nombre)."""
    spanish, english = _OWNERS[what]
    return {"obj": f"{spanish} «{name}»", "field": what, "value": table, "table": table, "version": version.code, "owner": f"{spanish} «{name}»", "owner_en": f"{english} «{name}»"}


def _blocked(status: str, where: Mapping[str, str]) -> None:
    """Rechaza un dato de origen que no se puede usar (``des.dumplayer_blocked``: editado fuera sin ser editable a mano; ``des.dumplayer_unusable``: falta o está dañado)."""
    if status == DatasetStatus.BLOCKED.value:
        raise DesignError("des.dumplayer_blocked", **where)
    if status in entity_store._UNUSABLE_STATUSES:
        raise DesignError("des.dumplayer_unusable", **where)


def _read_rows(conn: sqlite3.Connection, table: str, columns: Sequence[ColumnDef]) -> list[tuple[Any, ...]]:
    names = ", ".join(column.name for column in columns)
    return [tuple(row) for row in conn.execute(f'SELECT {names} FROM "{table}" ORDER BY fid')]


def dump_layer_sources(project: StoreProject, version: Version, *, conn: sqlite3.Connection | None = None) -> DumpLayerSources:
    """Lo que las capas de los destinos de la versión ``version`` enseñan hoy (spec 031, T50; RF-031-17, RF-031-20; solo lee, con la instantánea de ``conn`` o una propia): los hallazgos con lugar de cada destino
    **calculado y vivo** (no el descartado ni el que no está calculado) de su ``des_dfn_``, y de cada **estado vigente** (hecho y sin sustituir, con su tabla viva) las filas de estado y de hallazgo de los
    destinos vivos de su ``des_dsr_`` (un estado sin ninguna fila de un destino vivo no sale ni se consume). Un dato de origen editado fuera de Geoblender o dañado se rechaza
    (``des.dumplayer_blocked``, ``des.dumplayer_unusable``): no se enseña lo que no se sabe."""
    if conn is None:
        with entity_store._consistent(project) as reading:
            return dump_layer_sources(project, version, conn=reading)
    from .dump_stage_store import balance_period_names  # al usarlo: el estado por periodo no hace falta para lo demás de este módulo

    listed = entities.registry(project, version.uid, conn=conn)
    live = sorted((entry for entry in listed if entry.record.kind == EntityKind.DUMP and entry.operation_uid is not None and EntityState(entry.record.state) in LAYER_STATES
                   and EntityState(entry.record.state) is not EntityState.DISCARDED), key=lambda entry: entities.code_order(entry.record.code))
    dumps: list[tuple[str, str]] = []
    dump_data: list[str] = []
    findings: list[FindingRow] = []
    for entry in live:
        code = entry.record.code
        rows = conn.execute(entity_store._ENTITY_DATA, (entry.operation_uid, "dataset", provenance.DUMP_FINDINGS_ROLE)).fetchall()
        if len(rows) != 1:
            raise ValueError(f"la operación {entry.operation_uid} del destino {code} escribió {len(rows)} tablas de hallazgos, no una")
        ((table, dataset, status),) = rows
        where = _where(str(table), "hallazgos", entry.record.name, version)
        _blocked(str(status), where)
        try:
            found, _unplaced = finding_rows(code, _read_rows(conn, str(table), DUMP_FINDING_COLUMNS))
        except (ValueError, TypeError, sqlite3.Error) as error:
            raise DesignError("des.dumplayer_unusable", **where) from error
        dumps.append((code, entry.record.name))
        dump_data.append(str(dataset))
        findings.extend(found)
    codes = {code for code, _name in dumps}
    stages: list[tuple[StageSource, tuple[StateRow, ...], tuple[FindingRow, ...]]] = []
    for uid, settings in conn.execute(_STAGES, (version.uid, provenance.DUMP_STAGE)).fetchall():
        rows = conn.execute(entity_store._ENTITY_DATA, (uid, "dataset", provenance.DUMP_STAGE_TABLE_ROLE)).fetchall()
        if len(rows) != 1:
            raise ValueError(f"el estado {uid} escribió {len(rows)} tablas, no una")
        ((table, dataset, status),) = rows
        if str(status) in _GONE:
            continue
        asked = json.loads(str(settings))
        name = str(asked.get("name") or dataset)
        where = _where(str(table), "estados", name, version)
        _blocked(str(status), where)
        balance = dataset_registry.get(conn, str(asked.get("balance") or ""), version_uid=version.uid) if asked.get("balance") else None
        periods = {} if balance is None else balance_period_names(conn, balance.operation_uid)
        try:
            shown = [row for row in _read_rows(conn, str(table), DUMP_STAGE_COLUMNS) if row[0] in codes]
            states, cuts, _unplaced = stage_rows(shown, stage=name, periods=periods)
        except (ValueError, TypeError, sqlite3.Error) as error:
            raise DesignError("des.dumplayer_unusable", **where) from error
        if shown:
            stages.append((StageSource(name, str(dataset)), states, cuts))
    stages.sort(key=lambda item: (item[0].name.casefold(), item[0].name))
    return DumpLayerSources(tuple(dumps), tuple(dump_data), tuple(item[0] for item in stages), tuple(sorted((*findings, *(row for item in stages for row in item[2])), key=_finding_order)),
                            tuple(row for item in stages for row in item[1]))


@dataclass(frozen=True, slots=True, eq=False)
class PreparedDumpLayer:
    """Lo que se lee antes de poner al día las capas de los destinos (:func:`prepare_dump_layer`): la ``version``, lo que enseñan (``sources``) y lo que anotará la operación (``start``)."""

    version: Version
    sources: DumpLayerSources
    start: OperationStart


def _live_layer(conn: sqlite3.Connection, version: Version) -> str | None:
    """El uid de la operación que escribió la capa de hallazgos vigente de la versión (``des_dfl``), la que sustituye la nueva; ``None`` si todavía no se escribió."""
    record = dataset_registry.get(conn, FINDINGS_LAYER, version_uid=version.uid)
    if record is None or not record.live:
        return None
    return dataset_external.last_writer(conn, record.uid)


def prepare_dump_layer(project: StoreProject, version: Version | str | None, *, supersedes: str | None = None) -> PreparedDumpLayer:
    """Prepara ``des.dump_layer`` en la versión editable ``version`` (spec 031, T50): lee lo que enseñan (:func:`dump_layer_sources`) y arma lo que anotará la operación: sus ajustes (los destinos y los estados que
    enseña) y, como entradas, los hallazgos de los destinos y las tablas de esos estados. ``supersedes``: la operación que sustituye (por defecto, la de las capas vigentes). Rechazos, sin escribir nada: los de
    :func:`~.store.require_version` (RF-009-21) y los de :func:`dump_layer_sources`."""
    wanted = version.uid if isinstance(version, Version) else version
    found = require_version(project, wanted, provenance.DUMP_LAYER)
    with entity_store._consistent(project) as conn:
        sources = dump_layer_sources(project, found, conn=conn)
        before = _live_layer(conn, found) if supersedes is None else supersedes
    settings = provenance.dump_layer_settings(sources.dumps, [stage.name for stage in sources.stages])
    inputs = provenance.dump_layer_inputs(sources.dump_data, [stage.dataset for stage in sources.stages])
    return PreparedDumpLayer(found, sources, _start(project, provenance.DUMP_LAYER, "", found, None, settings, inputs, (), before))


def _counted(count: int, one: str, many: str) -> str:
    return f"1 {one}" if count == 1 else f"{count} {many}"


def _layer_message(sources: DumpLayerSources, version_code: str) -> str:
    return (f"Las capas de los destinos de {version_code} enseñan {_counted(len(sources.dumps), 'destino', 'destinos')}: {_counted(len(sources.findings), 'hallazgo con lugar', 'hallazgos con lugar')} y "
            f"{_counted(len(sources.states), 'fila de estado', 'filas de estado')}")


def _layer_run(project: StoreProject, handle: OperationHandle, prepared: PreparedDumpLayer, budget_s: float) -> Generator[Progress, None, None]:
    with DesignWriter(project, provenance.DUMP_LAYER, "", version=handle.version_uid, handle=handle) as writer:
        yield Progress(_LAYER_PHASE, 0, 1, "Capas de los destinos…")
        yield from pipeline.forward(_store_steps(writer.dump_findings_layer_steps(prepared.sources.findings), budget_s, "la capa de hallazgos de los destinos"))
        yield from pipeline.forward(_store_steps(writer.dump_states_layer_steps(prepared.sources.states), budget_s, "la tabla de estados de los destinos"))
        message = _layer_message(prepared.sources, prepared.version.code)
        stored = writer.commit(message=message)
        yield Progress(_STORE_PHASE, 1, 1, message, result=stored)


def run_dump_layer(project: StoreProject, *, version: Version | str | None, supersedes: str | None = None, budget_s: float = STEP_BUDGET_S) -> tuple[OperationHandle, Iterator[Progress]]:
    """Pone al día las capas de los destinos de la versión ``version`` **de una vez**, sin pedir confirmación (spec 031, T50): empieza la operación ``des.dump_layer`` —que sustituye a ``supersedes`` (por
    defecto, la de las capas vigentes)— con lo que lee hoy y devuelve su ``OperationHandle`` «en curso» y sus pasos, que avanza quien la llama: reescriben las dos enteras con sus estilos y completan la operación
    en **una** transacción; el último lleva el :class:`~.store.Stored`. Cerrarlos antes, o un fallo, no dejan nada. Al llamar, sin empezar nada: los rechazos de :func:`prepare_dump_layer`."""
    prepared = prepare_dump_layer(project, version, supersedes=supersedes)
    handle = prepared.start.begin(project)
    return handle, _layer_run(project, handle, prepared, budget_s)


def dump_layer_steps(project: StoreProject, version: Version | str | None, *, supersedes: str | None = None, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, None]:
    """Los pasos de **poner al día las capas de los destinos** de la versión ``version`` (lo que encadenan las órdenes de entidades de una versión con destinos, :func:`~.entity_store.after_entity_change`): lo de
    :func:`run_dump_layer` empezando al avanzar; el último paso lleva el :class:`~.store.Stored`. Repetirla con lo mismo da las mismas tablas y el mismo hash."""
    _handle, work = run_dump_layer(project, version=version, supersedes=supersedes, budget_s=budget_s)
    yield from work


def recompute_dump_layer(request: RecomputeRequest, *, budget_s: float = STEP_BUDGET_S) -> tuple[OperationHandle, Iterator[Progress]]:
    """Repite la operación ``des.dump_layer`` de ``request`` (:func:`~.store.recompute_run`; «Recalcular lo obsoleto», RF-008-26): las capas son de la **versión**, así que se rehacen enteras con lo vigente de hoy
    (lo descartado sale de sus entradas: ``OperationDef.drops_discarded``). Devuelve lo de :func:`run_dump_layer`. ``VersionError`` si la petición no es de una versión editable."""
    project: StoreProject = request.project  # type: ignore[assignment]
    return run_dump_layer(project, version=request.version, supersedes=request.operation_uid, budget_s=budget_s)


def shown_dumps(stored: Stored) -> int:
    """Cuántos destinos enseñan las capas que acaba de escribir ``stored`` (para lo que cuenta lo que sigue a una orden de entidades)."""
    return len(stored.handle.settings["entities"])


def _state_key(row: StateRow) -> tuple[object, ...]:
    return tuple(getattr(row, name) for name in STATES_COLUMN_NAMES)


def _finding_key(row: FindingRow) -> tuple[object, ...]:
    return (row.x, row.y, *(getattr(row, name) for name in FINDINGS_COLUMN_NAMES))


def dump_layer_pending(project: StoreProject, conn: sqlite3.Connection, version_uid: str) -> bool:
    """Si las capas de los destinos de la versión ``version_uid`` (su uid) **no dicen lo que dicen las tablas** (spec 031, T50; RF-031-20): faltan, enseñan otras filas que las de hoy
    (:func:`dump_layer_sources`: un destino nuevo, descartado o rehecho; un estado nuevo o rehecho) o no consumen los datos de hoy (una de las capas no quedaría obsoleta cuando cambiara). Es **la marca** de
    unas capas atrasadas, como la de las cortas; quien las pone al día es :func:`dump_layer_sync_steps`. Sin ninguna operación ``des.dump`` vigente en la versión, una consulta. Unas capas que no se pueden usar
    (editadas fuera de Geoblender y bloqueadas, o dañadas) no se marcan: no es de las capas decidirlo. Si no se puede saber, **están marcadas**. Solo lee."""
    if not provenance.has_dump_operation(conn, version_uid):
        return False
    try:
        version = versions_read.version(conn, version_uid)
        if version is None:
            raise ValueError(f"la versión {version_uid} no existe")
        records = [dataset_registry.get(conn, name, version_uid=version_uid) for name in (FINDINGS_LAYER, STATES_LAYER)]
        if any(record is not None and record.live and str(record.status) in entity_store._UNUSABLE_STATUSES for record in records):
            return False
        wanted = dump_layer_sources(project, version, conn=conn)
        if any(record is None or not record.live for record in records):
            return True
        findings, states = records
        assert findings is not None and states is not None
        writer = dataset_external.last_writer(conn, findings.uid)
        if frozenset(str(name) for (name,) in conn.execute(_INPUT_NAMES, (writer,))) != wanted.inputs:
            return True
        if [_finding_key(row) for row in read_findings_layer(conn, findings.locator)] != [_finding_key(row) for row in wanted.findings]:
            return True
        return [_state_key(row) for row in read_states_table(conn, states.locator)] != [_state_key(row) for row in wanted.states]
    except (DesignError, ValueError, TypeError, sqlite3.Error):
        return True


def dump_layer_sync_steps(project: StoreProject, version: Version | str | None, *, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, bool]:
    """Los pasos de **poner al día las capas de los destinos de la versión** ``version`` **si están marcadas** (:func:`dump_layer_pending`): lo de :func:`dump_layer_steps` solo si hace falta y, si no, **nada**
    (ni un paso: no se escribe ninguna operación). Devuelve si las regeneró. Lo hacen, tras lo suyo, :func:`~.entity_store.layers_sync_steps` (por ``bl``, al terminar «Recalcular lo obsoleto») y dar por bueno
    un apoyo. Rechazos, sin escribir nada: los de :func:`~.store.require_version` (RF-009-21)."""
    wanted = None if version is None else (version.uid if isinstance(version, Version) else version)
    found = require_version(project, wanted, provenance.DUMP_LAYER)
    with entity_store._consistent(project) as conn:
        if not dump_layer_pending(project, conn, found.uid):
            return False
    yield from dump_layer_steps(project, found, budget_s=budget_s)
    return True


@dataclass(frozen=True, slots=True, eq=False)
class DumpLayerRefresh:
    """Lo que hizo :func:`dump_layer_after_steps` en la versión ``version`` (su código): ``failure`` es por qué no se pudieron poner al día (``None`` si se hizo o no había nada que enseñar)."""

    version: str
    failure: Exception | None = None

    def notices(self) -> tuple[Notice, ...]:
        """El aviso del fallo, si lo hubo (el estado ya está creado)."""
        if self.failure is None:
            return ()
        reason = str(getattr(self.failure, "text", None) or getattr(self.failure, "message", None) or self.failure)
        return (Notice("des.dumplayer_failed", {"version": self.version, "reason": reason}),)


def dump_layer_after_steps(project: StoreProject, version: Version | str | None, *, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, None]:
    """**Lo que sigue a «Crear estado»** (spec 031, T50; RF-031-17): pone al día las capas de los destinos de la versión, si tiene alguno; el último paso lleva un :class:`DumpLayerRefresh`. El estado **ya está
    creado**: un fallo (un rechazo, el disco, la base) no se lanza, va en el resultado (como lo que sigue a una orden de entidades); cerrar los pasos a mitad (Esc) no deja nada de las capas. Al avanzar, los
    rechazos de :func:`~.store.require_version`."""
    wanted = None if version is None else (version.uid if isinstance(version, Version) else version)
    found = require_version(project, wanted, provenance.DUMP_LAYER)
    with project.read() as conn:
        shown = provenance.has_dump_operation(conn, found.uid)
    failure: Exception | None = None
    if shown:
        try:
            for step in dump_layer_steps(project, found, budget_s=budget_s):
                if step.result is None:
                    yield step
        except entity_store._STAGE_ERRORS as error:
            LOGGER.warning("No se pudieron poner al día las capas de los destinos de %s: quedan atrasadas", found.code, exc_info=True)
            failure = error
    yield Progress(_LAYER_PHASE, 1, 1, "Capas de los destinos al día" if failure is None else "No se pudieron poner al día las capas de los destinos", result=DumpLayerRefresh(found.code, failure))
