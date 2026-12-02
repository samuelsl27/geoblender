# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar y calcular por pasos el destino del estéril —lo que se lee y se rechaza **antes de calcular**, y el cálculo— (spec 031, T18; HU-031-1; RF-031-01, 02, 06, 07, 08, 18 y 23; RF-015-06, 07
y 08; plan 031 §5.2.1, §5.3.1, §5.3.2 y §5.4 A1 a A7; ADR-0035; HT-1 y los hallazgos de las T05 a T16).

El homólogo, para el destino (``des.dump``: una entidad **con cadena**, ``DMP-001``), de :mod:`design.pit_store` (018) y de :func:`design.entity_store.prepare_platform_units` (015): **solo lee** y
**nada se escribe hasta «Crear»** (T19: RF-015-03). Tres piezas:

- **Ensamblar** (:func:`assemble_job`, sin proyecto: todo lo ya leído). La capa de perímetros —**un destino por polígono o por grupo con el mismo campo de nombre** (:func:`layer_groups`,
  :func:`select_group`), con el hash de su geometría (:func:`perimeter_sha256`)—, el apoyo, el perfil, las máscaras de la 012 **sin contar dos veces lo prohibido** (:func:`mask_restrictions`: los intocables,
  la máscara única; las zonas «sin relleno», cada una con su código; el relleno admitido, con lo que la 012 le quitó por una u otra), los sumideros declarados (:func:`sink_parts`), los apoyos de cada
  periodo de un relleno de hueco **por su nombre** y completados con el terreno (D-11; :func:`completed_period`) y los demás destinos de la versión; y **cada rechazo de RF-031-02 con la capa, el destino,
  el campo y el valor** (:func:`dump_values`, ``dump_domain.validate``, ``profile_of`` y ``check_set``), más los que el cálculo no sabe decir (un destino **sin pie**, :func:`check_foot`; una capa **en otro CRS**,
  :func:`check_srs`; un TIN, :func:`read_support_steps`). Da el :class:`~design.dump_model.DumpJob`.
- **Preparar** (:func:`prepare_dump_units` y :func:`prepare_dump`, con proyecto): la versión editable (RF-009-21), el código ``DMP-nnn`` y el nombre únicos, la partida y la cadena, las capas, las
  superficies **comparadas con la rejilla del proyecto antes de leer una celda**, los perfiles, el espesor mínimo, las máscaras y **la búsqueda de intocables** de los sectores que toca (RF-015-07), y
  lo que anotará la operación (:class:`PreparedDump`: ajustes, entradas —**con** ``MaskSet.uses()``— y parámetros).
- **Calcular** (:func:`compute_steps` y :func:`compute`): A1 a A6 (A7 en un hueco) en pasos de ≤ 0,05 s con progreso, **sin escribir nada** y sin un ``bpy`` en el camino. Da el
  :class:`~design.dump_model.DumpOutcome`: la curva de capacidad, las depresiones creadas (con tope), la capacidad perdida por zona, los hallazgos, las cifras CALCULADO y las notas. **Los topes superados
  no se crean sin la confirmación** de una persona (:func:`pending_confirmations`, :func:`confirm_caps`, :func:`check_confirmed`; RF-031-06).

- **Crear** (T19: :func:`create_dump_steps` y :func:`create_dump`): lo que ya calculado se escribe en **una** transacción (RF-015-29, principio 7): la **superficie** entera de la entidad (el apoyo con la
  ventana de trabajo sustituida por el resultado, :func:`whole_surface`; papel ``entity_surface``), su huella (``des_epr_``: :func:`dump_entity_rows`), **la curva de capacidad** (``des_dcc_``:
  :func:`dump_capacity_rows`; papel ``dump_capacity``) y **los hallazgos** (``des_dfn_``: :func:`dump_finding_rows`; papel ``dump_findings``) —los dos **por el código** ``DMP-001``, no por el nombre—, el
  informe (``des_prp_``: :func:`dump_report_rows`), las cifras CALCULADO con el ámbito ``{"dump": código}``, los parámetros de la entidad con su origen y, en los ajustes, lo que la persona confirmó de los
  topes (:data:`CAPS_CONFIRMED`). **«Se apoya en»** (RF-015-15) lo anota el gancho de ``DesignWriter.commit`` (``survey_supports``: el destino que rellena sobre una plataforma o sobre otro destino); **un
  destino no declara restricciones** (D-4: ni ``protect`` ni una declaración).

Decisiones menores (revisables; ``tasks.md``, T18): el grupo de polígonos es una petición y un ajuste de la operación, no un parámetro (el modelo de T04 está cerrado); un relleno de hueco se valida y se
compone sobre su **último** periodo (la excavación final), no sobre el terreno; el apoyo de cada periodo es ``des.dump.{e}.support.{p}`` (cinco segmentos: :func:`parse_support_key` y
:func:`check_support_change`, que ve lo que ``parse_entity_key`` no).

Python puro (nivel 8), con numpy; **perezoso** (RNF-001-03): lo importan las órdenes al usarlo, no ``bl`` al registrarse.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.constraints.model import ConstraintType
from ..core.datasets import registry as dataset_registry
from ..core.params import PROJECT_SCOPE, VERSION_SCOPE, ParameterStore, definition
from ..core.project.model import Progress
from ..core.provenance.figures import FigureSpec
from ..core.provenance.operations import OperationHandle, Use
from ..core.provenance.recompute import RecomputeRequest
from ..core.versions.model import Version
from ..gis.grid import Grid
from ..gis.masks import access
from ..gis.masks.combine import ClassBit
from ..gis.masks.compile import STEP_BUDGET_S
from ..gis.raster import Raster
from ..gis.store import StoreProject, load_features
from ..gis.vector import FeatureLayer
from . import dump_domain as domain
from . import dump_hole, entities, entity_store, hydrology, pipeline, provenance, surfaces
from . import dump_surface as surface_mod
from .compose import admitted
from .dump_model import (
    CapacityPoint,
    Depression,
    DumpClosing,
    DumpCode,
    DumpConfirmation,
    DumpFinding,
    DumpJob,
    DumpOutcome,
    DumpSpec,
    FindingCode,
    PeriodSurface,
    RestrictionZone,
    capacity_of as model_capacity,
)
from .entities import EntityKind, EntityRegistry, EntityState
from .entity_store import EntityParamRow
from .messages import DesignError
from .model import BenchParam, BenchSense
from .params import VERIFY_MIN_THICKNESS, DumpParam, bench_key, check_entity_param, dump_support_key, entity_key, segment_code
from .preview import Notice
from .road_model import Parts, Window
from .store import _STORE_PHASE, DesignWriter, OperationStart, Stored, _loaded_masks, _notice_text, _plain, _real, _start, _store_steps, number, require_version
from .zones import polygons_cells

__all__ = [
    "Assembly",
    "CAPS_CONFIRMED",
    "DumpRequest",
    "DumpSummary",
    "MAX_LISTED_DEPRESSIONS",
    "NO_FOOT",
    "PreparedDump",
    "Restrictions",
    "SPILL_CLIPPED",
    "STEP_BUDGET_S",
    "UNTOUCHABLE_CODE",
    "assemble_job",
    "cap_depressions",
    "cells_of_parts",
    "check_confirmed",
    "check_foot",
    "check_srs",
    "check_support_change",
    "completed_period",
    "compute",
    "compute_steps",
    "confirm_caps",
    "confirmed_in",
    "confirmed_settings",
    "create_dump",
    "create_dump_steps",
    "dump_capacity_rows",
    "dump_entity_rows",
    "dump_finding_rows",
    "dump_inputs",
    "dump_message",
    "dump_name_key",
    "dump_operation_start",
    "dump_param_rows",
    "dump_parameters",
    "dump_params",
    "dump_period_supports",
    "dump_report_rows",
    "dump_request",
    "dump_settings",
    "dump_summary",
    "dump_values",
    "ensure_name_row",
    "frozen_job",
    "frozen_period_supports",
    "frozen_values",
    "layer_groups",
    "mask_restrictions",
    "parse_support_key",
    "pending_confirmations",
    "perimeter_hashes",
    "perimeter_parts",
    "perimeter_sha256",
    "period_supports_in",
    "prepare_dump",
    "prepare_dump_units",
    "read_support_steps",
    "read_values",
    "recompute_dump",
    "require_kind",
    "run_dump",
    "select_group",
    "sink_parts",
    "spec_of",
    "spill_overshoot_m",
    "whole_surface",
]

NO_FOOT = "des.dumpprep_no_foot"
SPILL_CLIPPED = "des.dumpprep_spill_clipped"
"""Los códigos de lo que la preparación y el cálculo dicen y el modelo de la T04 (cerrado) no enumera: el destino sin pie (un rechazo) y el derrame cortado por el borde de la rejilla (un aviso)."""
MAX_LISTED_DEPRESSIONS = 10
"""Las depresiones creadas que salen listadas y como hallazgo, como mucho (las de más volumen): un destino sobre un terreno con ruido puede crear miles (hallazgo 2 de la T10, como el tope de 10 zonas de
la T09); la cifra ``des.dump_depressions`` las cuenta todas y una nota dice cuántas más hay y cuánto suman."""
UNTOUCHABLE_CODE = surface_mod.UNTOUCHABLE_ZONE
"""El código con que se mide la máscara única de los intocables (``intocables``)."""
_COMPUTE_PHASE = "dump_compute"
_DIALOG = "diálogo de «Escombrera por tongadas…»"
"""El origen de lo que elige la persona en el diálogo de la orden."""
_PERIOD = re.compile(r"[a-z][a-z0-9_]*")
_SETTINGS_KEY = "fields"
_NO_SRS = (None, -1, 0)
"""Los SRS que una capa de un GeoPackage da cuando no declara ninguno (el cartesiano y el geográfico sin definir): no hay nada que comparar."""
_PLACE = "{:.1f}, {:.1f}"
_CAPS: Mapping[str, str] = MappingProxyType({FindingCode.CAP_AREA.value: "area_m2", FindingCode.CAP_VOLUME.value: "volume_m3", FindingCode.OUTSIDE_FILL.value: "outside_m2"})
"""El tope que confirma cada hallazgo que pide confirmación (el inverso de ``DumpConfirmation.finding``)."""
_ALWAYS = (DumpParam.KIND, DumpParam.LAYER, DumpParam.START, DumpParam.PRIORITY, DumpParam.PROFILE, DumpParam.SPILL, DumpParam.CLOSING, DumpParam.METRIC)
_OPTIONAL = (DumpParam.SUPPORT, DumpParam.MAX_CROWN, DumpParam.TARGET_VOLUME, DumpParam.MAX_AREA, DumpParam.MAX_VOLUME, DumpParam.MIN_CREST, DumpParam.SINKS)
"""Los valores del destino que se leen siempre y los que **solo se leen si tienen valor** (un parámetro sin valor ni valor por defecto es un rechazo de la 008)."""


# --- La petición ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DumpRequest:
    """Lo que pide la persona al crear un destino (el diálogo de «Escombrera por tongadas…»; RF-031-01): el ``name`` (único en la versión), la ``layer`` de perímetros, el ``kind`` (``exterior`` o ``hole``), el
    ``profile`` (el código del perfil de banco de la 013), la ``priority`` (entero; **1 se rellena primero**), el derrame ``spill_m`` (m), el ``closing`` (``capacity`` o ``volume``) y la ``metric`` de la
    envolvente. **Ninguna cifra minera tiene valor por defecto** (D-6, D-7, D-8): lo opcional (la cota máxima ``max_crown_m`` —obligatoria en un hueco, H-9—, el ``target_volume_m3`` de un cierre a un volumen,
    los topes ``max_area_m2`` y ``max_volume_m3``, la distancia ``min_crest_distance_m`` del último banco parcial a la cresta y la capa de ``sinks``) queda en ``None`` si no se declara.
    ``group`` es el valor del campo del nombre (``name_field``; sin él, ``nombre`` o ``name``) que elige **el grupo de polígonos** de la capa que es el perímetro (:func:`select_group`); ``start`` es la
    partida (el nombre de un dato o ``entity:<código>``; en blanco, la última de la cadena) y ``support``, la superficie de apoyo declarada; ``period_supports``, los apoyos de cada periodo de un hueco
    ``(código del periodo, nombre de la superficie)``. Los valores decimales llegan ya como números: un texto del diálogo se convierte antes (regla 4 de ``AGENTS.md``)."""

    name: str
    layer: str
    kind: str
    profile: str
    priority: int
    spill_m: float
    closing: str
    metric: str
    group: str | None = None
    name_field: str | None = None
    start: str = ""
    support: str | None = None
    max_crown_m: float | None = None
    target_volume_m3: float | None = None
    max_area_m2: float | None = None
    max_volume_m3: float | None = None
    min_crest_distance_m: float | None = None
    sinks: str | None = None
    period_supports: tuple[tuple[str, str], ...] = ()


def dump_values(asked: DumpRequest, code: str, *, start_ref: str) -> dict[str, Any]:
    """Los parámetros resueltos y comprobados del destino ``asked`` de código ``code`` (RF-031-01, 02; RF-015-08), por último segmento de su clave: lo que se pide, y **nada** de lo que no se declara (ni
    la cota máxima, ni los topes, ni el volumen, ni la distancia a la cresta, ni los sumideros: D-6 a D-8). ``start_ref`` es lo que dice la partida. Cada valor se comprueba con
    :func:`~design.params.check_entity_param`: ``des.entity_param_missing``, ``_range`` o ``_choice`` con la capa, el destino, la clave del campo y el valor, sin elegir ninguno por la persona."""
    found: dict[str, Any] = {}
    for param, value in ((DumpParam.NAME, asked.name), (DumpParam.KIND, asked.kind), (DumpParam.LAYER, asked.layer), (DumpParam.START, start_ref), (DumpParam.SUPPORT, asked.support),
                         (DumpParam.PRIORITY, asked.priority), (DumpParam.PROFILE, asked.profile), (DumpParam.SPILL, asked.spill_m), (DumpParam.CLOSING, asked.closing),
                         (DumpParam.METRIC, asked.metric), (DumpParam.MAX_CROWN, asked.max_crown_m), (DumpParam.TARGET_VOLUME, asked.target_volume_m3), (DumpParam.MAX_AREA, asked.max_area_m2),
                         (DumpParam.MAX_VOLUME, asked.max_volume_m3), (DumpParam.MIN_CREST, asked.min_crest_distance_m), (DumpParam.SINKS, asked.sinks)):
        checked = check_entity_param(asked.name, code, param.value, value, layer=asked.layer)
        if checked is not None:
            found[param.value] = checked
    return found


def spec_of(values: Mapping[str, Any], code: str) -> DumpSpec:
    """El :class:`~design.dump_model.DumpSpec` del destino ``code`` con sus ``values`` (por último segmento de su clave: :func:`dump_values`)."""
    return DumpSpec.from_values(code, {entity_key(code, key): value for key, value in values.items()})


def _reject(error: str, asked: DumpRequest, code: str, param: DumpParam | str, value: object, *, layer: str | None = None, **values: object) -> DesignError:
    """El rechazo ``error`` del destino ``asked`` de código ``code`` por el valor ``value`` del campo ``param``: nombra la capa, el destino, el campo y el valor (RF-031-02)."""
    key = param if isinstance(param, str) and param.startswith("des.") else entity_key(code, param)
    return DesignError(error, obj=f"Destino «{asked.name}»", field=key, value=value, layer=asked.layer if layer is None else layer, dump=asked.name, **values)


# --- La capa de perímetros ------------------------------------------------------------------------------------------------


def require_kind(kind: str, asked: DumpRequest, code: str, *, field: DumpParam | str, expected: str, layer: str | None = None) -> None:
    """La capa es de ``expected`` (``polígonos`` para el perímetro; ``puntos o polígonos`` para los sumideros): si no, ``des.dumpprep_layer_kind`` con la capa, el destino, el campo y lo que tiene («puntos»,
    «líneas»). ``kind``: la geometría de la capa (``polygon``, ``point`` o ``line``)."""
    allowed = {"polígonos": ("polygon",), "puntos o polígonos": ("polygon", "point")}[expected]
    if kind in allowed:
        return
    raise _reject("des.dumpprep_layer_kind", asked, code, field, {"point": "puntos", "line": "líneas"}.get(kind, kind), layer=layer, expected=expected)


def _text_column(layer: FeatureLayer, wanted: str) -> str | None:
    """La columna de texto de la capa que se llama ``wanted`` (por su campo o su columna); ``None`` si no hay ninguna."""
    for column in layer.columns:
        if column.sql_type == "TEXT" and wanted in (column.field, column.column):
            return column.column
    return None


def _entity_names(layer: FeatureLayer, name_field: str | None, asked: DumpRequest, code: str) -> tuple[str, ...]:
    """El nombre de cada geometría de la capa: el campo que eligió la persona (``des.dumpprep_layer_field`` si la capa no lo tiene o no es de texto) o, sin él, ``nombre`` o ``name`` y, donde falta, el
    número de la geometría (``fid``)."""
    if name_field is None:
        found = entity_store._names(layer)
    else:
        column = _text_column(layer, name_field)
        if column is None:
            fit = [item.field for item in layer.columns if item.sql_type == "TEXT"]
            raise _reject("des.dumpprep_layer_field", asked, code, DumpParam.LAYER, name_field, fields=", ".join(fit) or "—")
        found = tuple(None if value is None else str(value).strip() for value in layer.values[column])
    return tuple(text if text else str(fid) for text, fid in zip(found, layer.fids, strict=True))


def layer_groups(layer: FeatureLayer, name_field: str | None, asked: DumpRequest, code: str) -> dict[str, tuple[int, ...]]:
    """Los grupos de polígonos de la capa (RF-031-01: **un destino por polígono o por grupo con el mismo campo de nombre**): nombre → índices de las geometrías (en el orden de la capa) que lo llevan, en
    el orden en que aparece cada nombre. ``name_field``: el campo de texto que los nombra (sin él, ``nombre`` o ``name`` y, donde falta, el número de la geometría). No modifica la capa."""
    groups: dict[str, list[int]] = {}
    for index, name in enumerate(_entity_names(layer, name_field, asked, code)):
        groups.setdefault(name, []).append(index)
    return {name: tuple(indices) for name, indices in groups.items()}


def select_group(groups: Mapping[str, tuple[int, ...]], asked: DumpRequest, code: str) -> tuple[str, tuple[int, ...]]:
    """El grupo de polígonos que es el perímetro del destino: el que elige la petición (``group``); sin él, el que se llama como el destino; sin él, el único de la capa. Si no está o nadie lo elige entre
    varios: ``des.dumpprep_group_unknown`` con la capa, el destino, el campo, el valor y los grupos que tiene (no se elige ninguno por la persona)."""
    wanted = asked.group if asked.group else asked.name
    if wanted in groups:
        return wanted, tuple(groups[wanted])
    if not asked.group and len(groups) == 1:
        only = next(iter(groups))
        return only, tuple(groups[only])
    raise _reject("des.dumpprep_group_unknown", asked, code, DumpParam.LAYER, wanted, groups=", ".join(groups) or "—")


def perimeter_parts(layer: FeatureLayer, indices: Sequence[int]) -> Parts:
    """Los polígonos (``indices``: las geometrías de la capa) como partes absolutas en float64: por parte, su anillo exterior y sus huecos, **copias** (la capa no se modifica)."""
    return tuple(tuple(np.array(ring, dtype=np.float64, copy=True) for ring in part) for index in indices for part in layer.parts[index])


def perimeter_sha256(parts: Parts) -> str:
    """El hash del contenido del perímetro (RF-031-01): cada anillo en float64 con su número de vértices; cambia con la geometría (también en un bit) y **no** con el nombre ni con ningún otro campo."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(b"P")
        for ring in part:
            array = np.ascontiguousarray(ring, dtype=np.float64)
            digest.update(np.int64(len(array)).tobytes())
            digest.update(array.tobytes())
    return digest.hexdigest()


def perimeter_hashes(layer: FeatureLayer, indices: Sequence[int], names: Sequence[str]) -> dict[str, str]:
    """El hash de la geometría de cada polígono del grupo (RF-031-01): por nombre, o ``nombre/1``, ``nombre/2``… si el grupo tiene varios. ``names`` da el nombre de cada geometría de la capa."""
    labels = [str(names[index]) for index in indices]
    many = len(indices) > 1
    return {(f"{label}/{number}" if many else label): perimeter_sha256(perimeter_parts(layer, (index,))) for number, (index, label) in enumerate(zip(indices, labels, strict=True), start=1)}


def sink_parts(layer: FeatureLayer, grid: Grid, asked: DumpRequest, code: str) -> Parts | None:
    """Los sumideros declarados (H-15: los únicos desagües, además del borde del dato) como polígonos absolutos: los de una capa de polígonos, tal cual; los de una de puntos, **la celda que contiene al
    punto** (un punto de fuera de la rejilla no es ninguna). Una capa de líneas es ``des.dumpprep_layer_kind``. ``None`` si no queda ninguno."""
    require_kind(layer.kind, asked, code, field=DumpParam.SINKS, expected="puntos o polígonos", layer=asked.sinks)
    if layer.kind == "polygon":
        found: list[tuple[np.ndarray, ...]] = [part for parts in layer.parts for part in parts]
        return tuple(tuple(np.array(ring, dtype=np.float64, copy=True) for ring in part) for part in found) or None
    cells: list[tuple[np.ndarray, ...]] = []
    for parts in layer.parts:
        for part in parts:
            for x, y in np.asarray(part[0], dtype=np.float64)[:, :2]:
                col, row = math.floor((float(x) - grid.west) / grid.dx), math.floor((grid.north - float(y)) / grid.dy)
                if 0 <= col < grid.ncols and 0 <= row < grid.nrows:
                    left, top = grid.west + col * grid.dx, grid.north - row * grid.dy
                    cells.append((np.array([[left, top - grid.dy], [left + grid.dx, top - grid.dy], [left + grid.dx, top], [left, top]], dtype=np.float64),))
    return tuple(cells) or None


def cells_of_parts(parts: Parts, grid: Grid) -> np.ndarray:
    """Las celdas de la rejilla entera cuyo centro está dentro de ``parts`` (la regla de la 013, D-16): una máscara booleana nueva."""
    return np.asarray(polygons_cells(parts, grid), dtype=bool)


def check_srs(layer_srs: int | None, project_epsg: int | None, asked: DumpRequest, code: str, *, layer: str | None = None, field: DumpParam | str = DumpParam.LAYER) -> None:
    """RF-031-02 y §7: una capa en otro CRS que el del proyecto se rechaza (``des.dump_crs_mismatch``: la capa, el destino, el campo, el SRS que tiene y el del proyecto) y no se reproyecta por la persona.
    Una capa sin SRS declarado no se compara."""
    if layer_srs in _NO_SRS or project_epsg is None or int(layer_srs) == int(project_epsg):  # type: ignore[arg-type]
        return
    raise _reject(DumpCode.CRS_MISMATCH.value, asked, code, field, layer_srs, layer=layer, project=project_epsg)


# --- Las máscaras de la 012 -------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Restrictions:
    """Lo que las máscaras de la 012 le dan a un destino (RF-031-07): ``fill_allowed`` (el relleno admitido **más** lo que la 012 le quitó por un intocable o por una zona «sin relleno»: ``allowed_cells`` lo
    vuelve a quitar, así que «fuera del relleno admitido» es solo lo que queda fuera de su dominio y **nada se cuenta dos veces**), ``untouchable`` (los intocables y las exclusiones, **una sola máscara**) y
    ``zones`` (cada restricción «sin relleno» con su código, el de ``MaskSet.zone``); ``zone_codes``, sus códigos. Booleanas de la rejilla entera."""

    fill_allowed: np.ndarray
    untouchable: np.ndarray
    zones: tuple[RestrictionZone, ...]

    @property
    def zone_codes(self) -> tuple[str, ...]:
        return tuple(zone.code for zone in self.zones)


def mask_restrictions(masks: access.MaskSet) -> Restrictions:
    """Las restricciones de ``masks`` (la 012, por ``gis.masks.access``; ADR-0028) para un destino (T09, hallazgo 1): los **intocables** como la máscara única ``untouchable`` (el bit ``UNTOUCHABLE`` de
    la rejilla de clases), las restricciones que **prohíben rellenar** sin salir del dominio (las «sin relleno», la balsa) como un :class:`~design.dump_model.RestrictionZone` con su código, **sin repetir**
    ningún intocable como zona, y el relleno admitido (``compose.admitted``: el relleno o la franja de solo relleno) con las celdas que la 012 le quitó por esas dos causas. Nada se modifica."""
    classes = np.asarray(masks.classes)
    shape = classes.shape
    untouchable = (classes & np.uint16(int(ClassBit.UNTOUCHABLE))) != 0
    zones: list[RestrictionZone] = []
    forbidden = np.zeros(shape, dtype=bool)
    for code, ctype in masks.ctypes.items():
        kind = ConstraintType(ctype)
        if kind.forbids_fill and not kind.removes_from_domain and code in masks.zones:
            mask = masks.zones[code].mask(shape)
            zones.append(RestrictionZone(code, mask))
            forbidden |= mask
    return Restrictions(np.asarray(admitted(masks, BenchSense.FILL) | untouchable | forbidden), untouchable, tuple(zones))


# --- Los apoyos -------------------------------------------------------------------------------------------------------------


def completed_period(ground: np.ndarray, excavation: np.ndarray) -> np.ndarray:
    """El apoyo de un periodo de un hueco (D-11): la excavación del periodo (``excavation``, con ``NaN`` fuera de su ventana, como la de la 022) **completada con el terreno** (``ground``) fuera de ella. Un
    array nuevo de la rejilla entera; ninguna entrada se modifica."""
    found = np.asarray(excavation, dtype=np.float64)
    base = np.asarray(ground, dtype=np.float64)
    if found.shape != base.shape:
        raise ValueError(f"la excavación es de la forma {found.shape} y el terreno, de la {base.shape}")
    return np.where(np.isfinite(found), found, base)


def parse_support_key(key: object) -> tuple[str, str] | None:
    """El destino y el periodo de la clave del apoyo de un periodo (``des.dump.dmp_001.support.p1`` → ``("DMP-001", "p1")``); ``None`` si no lo es. **Tiene cinco segmentos** y
    :func:`~design.params.parse_entity_key` (cuatro) no la reconoce (hallazgo 2 de la T03): la ven quienes vigilan los parámetros por periodo, como los de un sector de una corta."""
    if not isinstance(key, str):
        return None
    parts = key.split(".")
    if len(parts) != 5 or parts[0] != "des" or parts[1] != "dump" or parts[3] != "support" or _PERIOD.fullmatch(parts[4]) is None:
        return None
    try:
        return segment_code(parts[2]), parts[4]
    except ValueError:
        return None


def read_support_steps(project: StoreProject | None, name: str, version: Version | None, frame: Any, asked: DumpRequest, code: str, param: DumpParam | str, *,
                       role: str = "superficie de apoyo", read: Callable[..., Any] | None = None) -> Generator[None, None, np.ndarray]:
    """La superficie ``name`` (el nombre de su dato) leída por pasos (``design.surfaces.read_surface_steps``) y **comparada con la rejilla del proyecto antes de leer una celda** (``des.surface_mismatch``),
    como valores float64 de la rejilla entera. **Un TIN no es una superficie de rejilla**: el rechazo de la 013 (``des.surface_is_tin``) se vuelve el del destino (``des.dump_support_tin``) con la capa,
    el destino, el campo y el nombre. ``param``: el valor del destino que la nombra (``start``, ``support``) o la clave del apoyo de un periodo."""
    reader = read if read is not None else surfaces.read_surface_steps
    field = param if isinstance(param, str) and param.startswith("des.") else entity_key(code, param)
    try:
        raster = yield from reader(project, name, version_uid="" if version is None else version.uid, expect=frame, role=role)
    except DesignError as error:
        if error.code == "des.surface_is_tin":
            raise _reject(DumpCode.SUPPORT_TIN.value, asked, code, field, name) from error
        raise
    return np.asarray(raster.values, dtype=np.float64)


# --- Ensamblar el trabajo ----------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Assembly:
    """Lo que da :func:`assemble_job`: el ``job`` (:class:`~design.dump_model.DumpJob`), el hash de la geometría de cada polígono del perímetro (``hashes``), los ``findings`` que **no impiden crear** (el
    solape de los derrames de dos destinos, H-13), las claves del apoyo de cada periodo de un hueco (``period_keys``: ``des.dump.{e}.support.{p}``), el ``group`` de polígonos que es el perímetro y su
    ``window`` de trabajo (A1)."""

    job: DumpJob
    hashes: Mapping[str, str]
    findings: tuple[DumpFinding, ...]
    period_keys: tuple[str, ...]
    group: str
    window: Window


def spill_overshoot_m(perimeters: Parts, grid: Grid, spill_m: float) -> float:
    """Lo más lejos (m) que el derrame de ``perimeters`` sale de la rejilla ``grid`` por cualquier lado: 0 si cabe. El derrame que sale se corta en su borde (no hay semillas fuera: la envolvente no sube ahí,
    hallazgo 2 de la T05) y hay que decirlo."""
    points = np.concatenate([np.asarray(ring, dtype=np.float64)[:, :2] for part in perimeters for ring in part])
    east, south = grid.west + grid.ncols * grid.dx, grid.north - grid.nrows * grid.dy
    spill = float(spill_m)
    over = max(grid.west - (float(points[:, 0].min()) - spill), (float(points[:, 0].max()) + spill) - east, south - (float(points[:, 1].min()) - spill), (float(points[:, 1].max()) + spill) - grid.north)
    return max(0.0, over)


def check_foot(job: DumpJob) -> None:
    """Un destino **con pie** (hallazgo 2 de la T06 y de la T09): si todo lo que tiene dato en su ventana es relleno, no hay semillas del pie de las que subir el talud y el cálculo no tiene envolvente. Lo
    rechaza con ``des.dumpprep_no_foot`` (la capa, el destino, el campo y el área del perímetro) en lugar del ``ValueError`` interno. En un hueco, con el dato de cada periodo."""
    spec = job.spec
    levels = [item.surface for item in job.hole_supports] if spec.is_hole else [job.support]
    for support in levels:
        base = domain.dump_cells(job.perimeters, job.grid, spill_m=spec.spill_m, fill_allowed=np.ones(job.grid.shape, dtype=bool), data=np.isfinite(support))
        if not bool(base.seeds.any()):
            raise DesignError(NO_FOOT, obj=f"Destino «{spec.name}»", field=entity_key(spec.code, DumpParam.LAYER), value=round(base.perimeter_area_m2, 3), layer=spec.layer, dump=spec.name)


def assemble_job(asked: DumpRequest, code: str, values: Mapping[str, Any], *, grid: Grid, start: np.ndarray, layer: FeatureLayer, bench_values: Mapping[str, object], masks: access.MaskSet,
                 min_thickness_m: float, sinks: FeatureLayer | None = None, periods: Sequence[tuple[str, str, np.ndarray]] = (), others: Sequence[tuple[DumpSpec, Parts]] = (),
                 confirmations: Sequence[DumpConfirmation] = (), profile_name: str | None = None) -> Assembly:
    """El :class:`~design.dump_model.DumpJob` del destino ``asked`` (de código ``code`` y ``values`` ya comprobados: :func:`dump_values`) de **todo lo ya leído** y **sin proyecto**: ``start`` (el apoyo, de la
    rejilla entera, ``NaN`` sin dato), la capa de perímetros ``layer``, los ``bench_values`` del perfil (por último segmento de su clave: ``height_m``, ``face_deg``, ``berm_m``, ``anchor_m``, ``mesh_factor``),
    las máscaras de la 012, el espesor mínimo (el de la 012, también la profundidad mínima de una depresión), la capa de ``sinks``, los apoyos de cada periodo de un hueco (``periods``: ``(código,
    nombre, excavación)``, la excavación con ``NaN`` fuera de su ventana: se completa con el terreno), los ``others`` destinos de la versión (su spec y su perímetro) y las ``confirmations`` de los topes.

    **Los rechazos**, en este orden y cada uno con la capa, el destino, el campo y el valor (RF-031-02): el grupo de polígonos (``des.dumpprep_group_unknown``), un hueco sin apoyos de periodo
    (``des.dump_hole_support_missing``), los valores y el perímetro (``dump_domain.validate``: se corta, sin área o sin celdas, fuera de la rejilla, la cota máxima), el perfil
    (``des.dump_profile_incomplete``), la prioridad repetida y el solape con otro destino (``check_set``) y un destino sin pie (``des.dumpprep_no_foot``). Ninguna entrada se modifica."""
    spec = spec_of(values, code)
    groups = layer_groups(layer, asked.name_field, asked, code)
    group, indices = select_group(groups, asked, code)
    perimeters = perimeter_parts(layer, indices)
    names = _entity_names(layer, asked.name_field, asked, code)
    hole_supports: tuple[PeriodSurface, ...] = ()
    reference = np.asarray(start, dtype=np.float64)
    if spec.is_hole:
        if not periods:
            raise _reject(DumpCode.HOLE_SUPPORT_MISSING.value, asked, code, f"des.dump.{code.lower().replace('-', '_')}.support.{{p}}", None, period="—")
        hole_supports = tuple(PeriodSurface(period, completed_period(reference, surface), label) for period, label, surface in periods)
        reference = hole_supports[-1].surface
    domain.validate(spec, perimeters, grid, reference)
    profile = domain.profile_of(spec, spec.profile, spec.profile if profile_name is None else profile_name, bench_values)
    findings = domain.check_set([*others, (spec, perimeters)], grid)
    restrictions = mask_restrictions(masks)
    found = DumpJob(spec, grid, start, profile, perimeters, restrictions.fill_allowed, restrictions.untouchable, restrictions.zones, None if sinks is None else sink_parts(sinks, grid, asked, code),
                    hole_supports, min_thickness_m, tuple(confirmations))
    check_foot(found)
    keys = tuple(dump_support_key(code, period) for period, _label, _surface in periods) if spec.is_hole else ()
    return Assembly(found, MappingProxyType(perimeter_hashes(layer, indices, names)), findings, keys, group, domain.dump_window(perimeters, grid, spec.spill_m))


def whole_surface(job: DumpJob, outcome: DumpOutcome) -> np.ndarray:
    """La superficie de la **rejilla entera** que deja el destino (la que se escribe como la de su entidad, «igual al apoyo fuera de lo que mueve», RF-031-01): el apoyo con la ventana de trabajo
    sustituida por el resultado. El apoyo de un relleno de hueco es **su último periodo** (la excavación final). Un array nuevo; ninguna entrada se modifica."""
    base = job.hole_supports[-1].surface if job.spec.is_hole else job.support
    whole = np.array(base, dtype=np.float64, copy=True)
    whole[outcome.window] = outcome.surface
    return whole


# --- Lo que se prepara (con proyecto) -------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class PreparedDump:
    """Lo que se lee y se comprueba antes de calcular un destino (:func:`prepare_dump_units`): el ``job`` (:class:`~design.dump_model.DumpJob`: todo lo leído y nada del proyecto), lo que anotará la
    operación (``start``: su tipo ``des.dump``, ajustes, entradas —con las máscaras— y parámetros), el ``code`` de la entidad (``DMP-001``), la ``version`` (la editable), el nombre del dato de la superficie de
    partida (``start_surface``) y lo que dice su parámetro ``start`` (``start_ref``), el de la de apoyo (``support_surface``; ``None`` sin ella), la capa de perímetros (``layer``) y su ``group``, las ``rows`` de los
    parámetros de la entidad (**todas** las que lee la operación: sin su fila, ``begin_operation`` crearía la del valor por defecto en el proyecto) y los apoyos de los periodos de un hueco
    (``period_rows``: ``(clave de cinco segmentos, periodo, nombre de la superficie)``; ``set_entity_params`` no los escribe: la clave no es la de un valor de una entidad), los ``values`` resueltos,
    el espesor mínimo (``min_thickness_m``), la ``window`` de trabajo (A1), el ``sources_sha256`` de la geometría de cada polígono del perímetro (RF-031-01: por nombre), los ``findings`` que no impiden
    crear (el solape de dos derrames, H-13) y ``existing`` (la entidad ya estaba en su versión: recalcularla)."""

    job: DumpJob
    start: OperationStart
    code: str
    version: Version
    start_surface: str
    start_ref: str
    support_surface: str | None
    layer: str
    group: str
    rows: tuple[EntityParamRow, ...]
    period_rows: tuple[tuple[str, str, str], ...]
    values: Mapping[str, Any]
    min_thickness_m: float
    window: Window
    sources_sha256: Mapping[str, str]
    findings: tuple[DumpFinding, ...] = ()
    existing: bool = False

    @property
    def op_type(self) -> str:
        """El tipo de la operación (``des.dump``)."""
        return self.start.op_type

    @property
    def version_uid(self) -> str:
        """El uid de la versión del destino."""
        return self.version.uid


def dump_settings(asked: DumpRequest, code: str, group: str) -> dict[str, Any]:
    """Los ajustes de ``des.dump`` (JSON, sin rutas): el nombre del destino, su ``code`` y lo que elige la persona de su capa: el campo que nombra los polígonos y **el grupo** que es el perímetro (no son
    parámetros del modelo, que cerró la T04) y, **solo en un relleno de hueco**, sus periodos **en el orden en que se declararon** (``periods``; T20: el último es la excavación final y las filas de los
    parámetros no guardan el orden). Ninguna otra cosa: la capa, el perfil, el cierre y las cotas son parámetros de la entidad (:func:`dump_params`)."""
    found: dict[str, Any] = {"name": asked.name, "code": code, _SETTINGS_KEY: {"name_field": asked.name_field, "group": group}}
    if asked.period_supports:
        found["periods"] = [period for period, _name in asked.period_supports]
    return found


def dump_inputs(layer: str, start: str, masks: Sequence[Use] = (), *, sinks: str | None = None, periods: Sequence[str] = (), supports: Sequence[str] = ()) -> tuple[Use, ...]:
    """Lo que consume ``des.dump`` (RF-031-01; plan 031 §5.2.3; RF-015-06), en su orden y sin repetir: la capa de perímetros ``layer`` (su geometría y su hash: un cambio de geometría en QGIS deja el
    destino obsoleto; uno de un campo, no), la de sumideros si la hay, la superficie de partida ``start`` (**ya resuelta**: el nombre de su dato), **las máscaras de la versión** ``masks`` (``MaskSet.uses()``,
    T09), los apoyos de cada periodo (``periods``) y lo que declara apoyarse (``supports``, papel ``supported_on``)."""
    found: list[Use] = [Use(layer, provenance.ENTITY_LAYER_ROLE)]
    if sinks is not None:
        found.append(Use(sinks, provenance.ENTITY_LAYER_ROLE))
    found.append(Use(start, provenance.SURFACE_ROLE))
    found.extend(masks)
    found.extend(Use(name, provenance.SURFACE_ROLE) for name in periods)
    found.extend(Use(name, provenance.SUPPORTED_ON_ROLE) for name in supports)
    unique: list[Use] = []
    for item in found:
        if item not in unique:
            unique.append(item)
    return tuple(unique)


def dump_params(code: str, spec: DumpSpec, *, periods: Sequence[str] = ()) -> tuple[str, ...]:
    """Los parámetros que lee ``des.dump`` del destino ``code`` (``begin_operation(params=…)``): los de :data:`_ALWAYS` y **solo los opcionales que tienen valor**, el apoyo de cada periodo de un hueco
    (``periods``: ``des.dump.{e}.support.{p}``), los cinco valores de su perfil de banco y el espesor mínimo de la 012. No lee su nombre ni su motivo; no declara nada (D-4)."""
    present = {param for param, attr in ((DumpParam.SUPPORT, spec.support), (DumpParam.MAX_CROWN, spec.max_crown_m), (DumpParam.TARGET_VOLUME, spec.target_volume_m3),
                                         (DumpParam.MAX_AREA, spec.max_area_m2), (DumpParam.MAX_VOLUME, spec.max_volume_m3), (DumpParam.MIN_CREST, spec.min_crest_distance_m),
                                         (DumpParam.SINKS, spec.sinks)) if attr is not None}
    keys = [entity_key(code, param) for param in (*_ALWAYS, *(item for item in _OPTIONAL if item in present))]
    keys += [dump_support_key(code, period) for period in periods]
    keys += [bench_key(spec.profile, param) for param in BenchParam]
    keys.append(VERIFY_MIN_THICKNESS)
    return tuple(dict.fromkeys(keys))


def _rows(asked: DumpRequest, code: str, values: Mapping[str, Any]) -> tuple[EntityParamRow, ...]:
    """Las filas de los parámetros de la entidad con su procedencia: lo que eligió la persona en el diálogo (ningún valor tiene el de un valor por defecto: D-6 a D-8)."""
    rows: list[EntityParamRow] = []
    for param in DumpParam:
        value = values.get(param.value)
        if value is None:
            continue
        rows.append(EntityParamRow(entity_key(code, param), param, value, f"{_DIALOG}, destino «{asked.name}»", "person", f"Elegido al crear el destino «{asked.name}»"))
    return tuple(rows)


# --- La lectura del proyecto -----------------------------------------------------------------------------------------------------


def _feature_layer(project: StoreProject, name: str) -> FeatureLayer:
    """La capa de entidades ``name`` del proyecto (solo lee); ``ValueError`` si no es una capa de entidades (``gis_fea_``)."""
    found = load_features(project, name)
    if not isinstance(found, FeatureLayer):
        raise ValueError(f"«{name}» no es una capa de entidades del proyecto (gis_fea_)")
    return found


def _layer_srs(project: StoreProject, name: str) -> int | None:
    """El SRS que declara la tabla de la capa ``name`` en el GeoPackage del proyecto (``gpkg_geometry_columns``); ``None`` si no se puede saber. Solo lee."""
    with project.read() as conn:
        record = dataset_registry.get(conn, name)
        if record is None:
            return None
        try:
            row = conn.execute("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name = ?", (record.locator,)).fetchone()
        except Exception:  # una base sin esa tabla (un proyecto de prueba): nada que comparar
            return None
    return None if row is None or row[0] is None else int(row[0])


def _surface_dataset(registry: EntityRegistry, version: Version, asked: DumpRequest, code: str, ref: str, field: str) -> str:
    """El nombre del dato de la superficie ``ref`` (``start``, ``support`` o el apoyo de un periodo): el nombre de una superficie, tal cual; ``entity:<código>``, la de esa entidad (``des_psf_<nombre>``), que ha de
    estar calculada y no descartada (``des.entity_start_unknown``)."""
    target = entities.ref_code(ref)
    if target is None:
        return ref
    entry = registry.get(target)
    if entry is None or entry.record.state in (EntityState.UNCALCULATED, EntityState.DISCARDED):
        raise DesignError("des.entity_start_unknown", obj=entity_store._entity_object(code, asked.name), field=field, value=ref, entity=asked.name, version=version.code)
    return provenance.dataset_name(provenance.ENTITY_SURFACE_GRID, entry.record.name)


def _default_start(registry: EntityRegistry) -> str | None:
    """La partida por defecto: la última de la cadena de entidades de la versión (la que deja una entidad calculada y viva), si es una sola. ``None`` si no hay ninguna o hay varias: no se elige una por la persona."""
    tails = [tail for tail in entities.chain_tails(registry.records) if tail.state not in (EntityState.UNCALCULATED, EntityState.DISCARDED)]
    return entities.surface_ref(tails[0].code) if len(tails) == 1 else None


def _min_thickness(project: StoreProject, version: Version, asked: DumpRequest, code: str) -> float:
    """El espesor mínimo de la 012 (``res.verify.min_thickness_m``: también la profundidad mínima de una depresión, P-9) como lo resuelve una operación que empezara ahora (versión → proyecto → su valor por defecto)."""
    with project.read() as conn:
        found = ParameterStore(project).resolve_many(conn, (VERIFY_MIN_THICKNESS,), (VERSION_SCOPE, PROJECT_SCOPE), version=version.uid).get(VERIFY_MIN_THICKNESS)
    declared = definition(VERIFY_MIN_THICKNESS)
    value = found.value if found is not None else (None if declared is None else declared.default)
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(float(value)) or float(value) < 0.0:
        raise _reject("des.entity_param_missing", asked, code, VERIFY_MIN_THICKNESS, value, entity=asked.name)
    return float(value)


def _resolved_bench(project: StoreProject, version: Version, profile: str) -> dict[str, object]:
    """Los cinco valores del perfil de banco ``profile`` como los resuelve una operación que empezara ahora (versión → proyecto → su valor por defecto), por último segmento de su clave (``height_m``, …)."""
    keys = [bench_key(profile, param) for param in BenchParam]
    with project.read() as conn:
        found = ParameterStore(project).resolve_many(conn, keys, (VERSION_SCOPE, PROJECT_SCOPE), version=version.uid)
    values: dict[str, object] = {}
    for key, param in zip(keys, BenchParam, strict=True):
        resolved = found.get(key)
        if resolved is not None:
            values[param.value] = None if resolved.value_json is None else json.loads(resolved.value_json)
        else:
            declared = definition(key)
            values[param.value] = None if declared is None else declared.default
    return values


def _profile_name(project: StoreProject, code: str) -> str:
    """El nombre del perfil de código ``code`` (el libre, de ``des_bench_profile``; si no lo tiene, el código)."""
    from .profiles import profile_names  # al usarlo: es de la 013

    with project.read() as conn:
        return profile_names(conn).get(code, code)


def _others(project: StoreProject, version: Version, registry: EntityRegistry, own: str) -> list[tuple[DumpSpec, Parts]]:
    """Los demás destinos vivos de la versión con su perímetro (RF-031-02: no se solapan; la prioridad no se repite): la spec de sus parámetros y el grupo de polígonos de sus ajustes (o, sin ellos, el que
    se llama como el destino o el único de la capa). Uno cuyos parámetros no están completos o cuyo perímetro no se puede leer (la capa cambió) **no cuenta**: su propio recálculo lo dirá."""
    found: list[tuple[DumpSpec, Parts]] = []
    for entry in registry:
        record = entry.record
        if record.code == own or record.kind != EntityKind.DUMP or record.state == EntityState.DISCARDED:
            continue
        values = entity_store.entity_parameters(project, record.code, version=version)
        try:
            spec = spec_of(values, record.code)
            fields: Mapping[str, Any] = {}
            if entry.operation_uid is not None:
                with project.read() as conn:
                    row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (entry.operation_uid,)).fetchone()
                fields = (json.loads(str(row[0])) if row and row[0] else {}).get(_SETTINGS_KEY, {}) or {}
            asked = DumpRequest(spec.name, spec.layer, spec.kind, spec.profile, spec.priority, spec.spill_m, spec.closing, spec.metric, group=fields.get("group"), name_field=fields.get("name_field"))
            layer = _feature_layer(project, spec.layer)
            _name, indices = select_group(layer_groups(layer, asked.name_field, asked, record.code), asked, record.code)
        except (DesignError, TypeError, ValueError):
            continue
        found.append((spec, perimeter_parts(layer, indices)))
    return found


def _refuse_pending(project: StoreProject, version: Version, masks: access.MaskSet, grid: Grid, window: Window, zone: np.ndarray) -> Generator[None, None, None]:
    """RF-015-07: ``des.sector_pending`` si un sector que toca el destino (``zone``: las celdas de la ventana que mueve) no tiene la búsqueda de intocables vigente; nombra la orden «Buscar elementos
    intocables por sector…»."""
    from .sectors import design_sectors, refuse_pending
    from .seeds import sector_layout

    sectors = design_sectors(project, version.uid)
    if any(item.pending for item in sectors):
        refs, labels = sector_layout(project, masks)
        touched = pipeline.touched_in(refs, labels[window], zone)
        refuse_pending(item for item in sectors if item.code in touched)
    yield


def prepare_dump_units(project: StoreProject, asked: DumpRequest, version: Version, masks: access.MaskSet, *, code: str | None = None, supersedes: str | None = None,
                       confirmations: Sequence[DumpConfirmation] = ()) -> Generator[None, None, PreparedDump]:
    """Las unidades (cada ``yield``, una; para componerlas con ``pace_units``) que preparan el destino ``asked`` en la versión editable ``version`` con las máscaras al día ``masks`` (``store.masks_steps``;
    RF-015-06): el código y el nombre únicos (``code``: el de una entidad que ya está en su versión, que no choca consigo misma), la partida y la cadena (RF-015-04), la capa de perímetros y su grupo con
    sus rechazos (RF-031-02), la de sumideros, la superficie de partida y las de cada periodo de un hueco **comparadas con la rejilla del proyecto antes de leer una celda**, el perfil, el espesor
    mínimo, los demás destinos de la versión, las máscaras de la 012 —**la búsqueda de intocables** de los sectores que toca, RF-015-07—, el hash de la geometría de cada polígono (RF-031-01) y lo que anotará la
    operación (con ``MaskSet.uses()`` como entradas). ``supersedes``: la operación hecha a la que sustituye (un recálculo). **Nada se escribe** (RF-015-03). Los rechazos salen al avanzar, antes de calcular."""
    if masks.version_uid != version.uid:
        raise ValueError(f"las máscaras son de otra versión, no de {version.code}")
    registry = entities.registry(project, version.uid)
    chosen = code if code is not None else entities.next_code(EntityKind.DUMP, (entry.record.code for entry in registry))
    entity_store._check_name(registry, asked.name, chosen, version.code)
    start_ref = asked.start.strip()
    if not start_ref:
        proposed = _default_start(registry)
        if proposed is None:
            raise _reject("des.entity_param_missing", asked, chosen, DumpParam.START, None, entity=asked.name)
        start_ref = proposed
    entity_store._check_chain_of(registry, asked.name, start_ref, asked.support, chosen)
    start_name = _surface_dataset(registry, version, asked, chosen, start_ref, entity_key(chosen, DumpParam.START))
    support_name = None if asked.support is None else _surface_dataset(registry, version, asked, chosen, asked.support, entity_key(chosen, DumpParam.SUPPORT))
    period_names = tuple((period, _surface_dataset(registry, version, asked, chosen, ref, dump_support_key(chosen, period))) for period, ref in asked.period_supports)
    values = dump_values(asked, chosen, start_ref=start_ref)
    yield
    layer = _feature_layer(project, asked.layer)
    require_kind(layer.kind, asked, chosen, field=DumpParam.LAYER, expected="polígonos")
    epsg = None if project.record is None else project.record.crs_epsg
    check_srs(_layer_srs(project, asked.layer), epsg, asked, chosen)
    sink_layer = None
    if asked.sinks is not None:
        sink_layer = _feature_layer(project, asked.sinks)
        require_kind(sink_layer.kind, asked, chosen, field=DumpParam.SINKS, expected="puntos o polígonos", layer=asked.sinks)
        check_srs(_layer_srs(project, asked.sinks), epsg, asked, chosen, layer=asked.sinks, field=DumpParam.SINKS)
    yield
    frame = surfaces.project_frame(project)
    grid = frame.grid
    if not grid.same_geometry(masks.grid):
        raise ValueError("la rejilla de las máscaras no es la del proyecto")
    start = yield from read_support_steps(project, start_name, version, frame, asked, chosen, DumpParam.START)
    periods: list[tuple[str, str, np.ndarray]] = []
    for period, name in period_names:
        surface = yield from read_support_steps(project, name, version, frame, asked, chosen, dump_support_key(chosen, period), role=f"apoyo del periodo «{period}»")
        periods.append((period, name, surface))
    if support_name is not None:
        yield from read_support_steps(project, support_name, version, frame, asked, chosen, DumpParam.SUPPORT, role="superficie de apoyo declarada")
    spec = spec_of(values, chosen)
    bench = _resolved_bench(project, version, spec.profile)
    thickness = _min_thickness(project, version, asked, chosen)
    others = _others(project, version, registry, chosen)
    yield
    assembled = assemble_job(asked, chosen, values, grid=grid, start=start, layer=layer, bench_values=bench, masks=masks, min_thickness_m=thickness, sinks=sink_layer, periods=periods, others=others,
                             confirmations=confirmations, profile_name=_profile_name(project, spec.profile))
    job = assembled.job
    reach = domain.cells_of(job).reach
    zone = np.zeros(grid.shape, dtype=bool)
    zone[assembled.window] = reach
    yield from _refuse_pending(project, version, masks, grid, assembled.window, zone[assembled.window])
    inputs = dump_inputs(asked.layer, start_name, masks.uses(), sinks=asked.sinks, periods=[name for _period, name in period_names], supports=[] if support_name is None else [support_name])
    begun = _start(project, provenance.DUMP, asked.name, version, masks, dump_settings(asked, chosen, assembled.group), inputs, dump_params(chosen, spec, periods=[p for p, _name in period_names]), supersedes)
    begun = replace(begun, carry=False)
    yield
    period_rows = tuple((key, period, name) for key, (period, name) in zip(assembled.period_keys, period_names, strict=True))
    return PreparedDump(job, begun, chosen, version, start_name, start_ref, support_name, asked.layer, assembled.group, _rows(asked, chosen, values), period_rows, MappingProxyType(values), thickness,
                        assembled.window, assembled.hashes, assembled.findings, code is not None)


def prepare_dump(project: StoreProject, asked: DumpRequest, *, version: str | None, masks: access.MaskSet | None = None, code: str | None = None, supersedes: str | None = None,
                 confirmations: Sequence[DumpConfirmation] = ()) -> PreparedDump:
    """La preparación entera de :func:`prepare_dump_units` de una vez (sin ceder el hilo): la :class:`PreparedDump`, con los mismos rechazos y sin escribir nada. ``version``: la versión activa (su uid o su
    código; ``VersionError`` ``core.version_required`` si no hay y ``core.version_not_editable`` si no se edita, RF-009-21); ``masks``: las de esa versión (al día; sin ellas se cargan, compilándolas antes si faltan)."""
    found = require_version(project, version, provenance.DUMP)
    work = prepare_dump_units(project, asked, found, _loaded_masks(project, found, masks), code=code, supersedes=supersedes, confirmations=confirmations)
    while True:
        try:
            next(work)
        except StopIteration as stop:
            result: PreparedDump = stop.value
            return result


def check_support_change(project: StoreProject, key: str, value: object, *, version: Version | str) -> None:
    """«Cambiar parámetro…» de la superficie de apoyo de un periodo (``des.dump.{e}.support.{p}``): la clave de cinco segmentos que ``check_parameter_change`` no ve (:func:`parse_support_key`). Con las reglas de
    crear y **sin escribir nada**: el destino existe en la versión y es un relleno de hueco, el periodo es un código y el valor es el nombre de una superficie de rejilla de la versión (un TIN, una que no
    hay o una de otra versión se rechaza con la de la 013). ``ValueError`` si la clave no es de un apoyo de periodo."""
    parsed = parse_support_key(key)
    if parsed is None:
        raise ValueError(f"«{key}» no es la clave del apoyo de un periodo de un destino (des.dump.{{e}}.support.{{p}})")
    code, period = parsed
    found = version if isinstance(version, Version) else require_version(project, version, provenance.DUMP)
    registry = entities.registry(project, found.uid)
    entry = registry.get(code)
    if entry is None or entry.record.kind != EntityKind.DUMP:
        raise DesignError("des.entity_start_unknown", obj=f"Destino «{code}»", field=key, value=value, entity=code, version=found.code)
    values = entity_store.entity_parameters(project, code, version=found)
    asked = DumpRequest(entry.record.name, str(values.get("layer", "")), str(values.get("kind", "")), str(values.get("profile", "")), 1, 0.0, "capacity", "exact")
    if values.get("kind") != "hole":
        raise _reject("des.entity_param_choice", asked, code, key, period, choices="«hole»", entity=asked.name)
    if not isinstance(value, str) or not value.strip():
        raise _reject("des.entity_param_missing", asked, code, key, value, entity=asked.name)
    name = _surface_dataset(registry, found, asked, code, value.strip(), key)
    try:
        surfaces.find_surface(project, name, version_uid=found.uid)
    except DesignError as error:
        if error.code == "des.surface_is_tin":
            raise _reject(DumpCode.SUPPORT_TIN.value, asked, code, key, value) from error
        raise


# --- Calcular -----------------------------------------------------------------------------------------------------------------


def _place(point: tuple[float, float]) -> str:
    return _PLACE.format(point[0], point[1])


def cap_depressions(spec: DumpSpec, found: Sequence[Depression], limit: int = MAX_LISTED_DEPRESSIONS
                    ) -> tuple[tuple[Depression, ...], tuple[DumpFinding, ...], tuple[Notice, ...]]:
    """Las depresiones creadas que se listan (RF-031-08; hallazgo 2 de la T10: pueden ser miles): las ``limit`` de más volumen, con un hallazgo cada una (``des.dump_depression``: la cifra, el área, la cota de
    desborde y el lugar) y, si hay más, una **nota** con cuántas son y cuánto suman las que no salen (``des.dumpprep_depressions_capped``). La cifra ``des.dump_depressions`` las cuenta todas. Nunca añade un desagüe
    ni toca la superficie (D-5)."""
    ranked = sorted(range(len(found)), key=lambda index: (-found[index].volume_m3, index))
    listed = tuple(found[index] for index in ranked[:limit])
    findings = tuple(DumpFinding(FindingCode.DEPRESSION.value, spec.code, place=item.place, area_m2=item.area_m2, volume_m3=item.volume_m3, value=item.volume_m3,
                                 values={"dump": spec.name, "value": round(item.volume_m3, 3), "area": round(item.area_m2, 3), "spill_level": round(item.spill_level_m, 3), "place": _place(item.place)})
                     for item in listed)
    notices: tuple[Notice, ...] = ()
    if len(found) > len(listed):
        total = math.fsum(item.volume_m3 for item in found)
        rest = math.fsum(found[index].volume_m3 for index in ranked[limit:])
        notices = (Notice("des.dumpprep_depressions_capped", {"dump": spec.name, "value": len(found), "limit": limit, "total": round(total, 3), "rest": round(rest, 3)}),)
    return listed, findings, notices


def _forward_any(steps: Iterator[Progress]) -> Generator[Progress, None, object]:
    """Deja pasar los pasos de ``steps`` y devuelve lo que lleva el último (``result``), **también si es** ``None`` (la envolvente de un periodo sin nada que rellenar); cerrar el generador cierra ``steps``."""
    pending: Progress | None = None
    with closing(steps):  # type: ignore[type-var]
        for step in steps:
            if pending is not None:
                yield pending
            pending = step
    return None if pending is None else pending.result


def _reference(job: DumpJob) -> np.ndarray:
    """El apoyo con el que se valida y se compara el destino: el suyo; en un hueco, **su último periodo** (la excavación final)."""
    return job.hole_supports[-1].surface if job.spec.is_hole else job.support


def compute_steps(job: DumpJob, *, before_level: np.ndarray | None = None, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, DumpOutcome]:
    """**A1 a A6** (A7 en un hueco) del destino ``job`` (:class:`~design.dump_model.DumpJob`; RF-031-01 a 08, 18 y 19), por pasos de ``budget_s`` como mucho y **sin escribir nada** (RF-031-23): lo que valida
    (``dump_domain.validate`` y el pie), las celdas, la envolvente única, la curva de capacidad, la capacidad perdida por restricciones (A5), el cierre a un volumen si lo pide (A4), la comprobación de
    depresiones sobre **toda** la rejilla de datos (A6) y las cifras CALCULADO. Devuelve el :class:`~design.dump_model.DumpOutcome` (``StopIteration.value``) y lo lleva también en el ``result`` del último ``Progress`` (como los pasos de la 013 y de la 022). ``before_level``: el nivel de
    llenado del apoyo, si ya se tiene (el apoyo del destino ``k + 1`` de una cadena es la superficie del ``k``: una pasada menos). Cerrar el generador a mitad no deja nada; los rechazos
    (``DesignError``) salen al avanzar. Un destino que no es un ``DumpJob`` es un error del programa."""
    if not isinstance(job, DumpJob):
        raise TypeError(f"el cálculo de un destino sale de un DumpJob, no de {job!r}")
    spec, grid = job.spec, job.grid
    hole = spec.is_hole
    total = 6 if not hole else 5
    yield Progress(_COMPUTE_PHASE, 0, total, f"Comprobando el destino «{spec.name}»…")
    reference = _reference(job)
    domain.validate(spec, job.perimeters, grid, reference)
    check_foot(job)
    sinks = None if job.sinks is None else cells_of_parts(job.sinks, grid)
    notices: list[Notice] = []
    over = spill_overshoot_m(job.perimeters, grid, spec.spill_m)
    if over > 0.0:
        notices.append(Notice(SPILL_CLIPPED, {"dump": spec.name, "spill": spec.spill_m, "value": round(over, 3)}))
    findings: list[DumpFinding] = []
    lost: Any = None
    closed: Any = None
    benches = 0
    capacity_by_period: dict[str, float] = {}
    curve: tuple[CapacityPoint, ...]
    if not hole:
        yield Progress(_COMPUTE_PHASE, 1, total, f"Calculando la envolvente del destino «{spec.name}»…")
        cells = domain.cells_of(job)
        envelope = yield from pipeline.forward(surface_mod.envelope_steps(cells, job.support, job.profile, spec.metric, name=spec.name, budget_s=budget_s))
        yield Progress(_COMPUTE_PHASE, 2, total, f"Calculando la curva de capacidad del destino «{spec.name}»…")
        curve = yield from pipeline.forward(surface_mod.capacity_curve_steps(envelope, max_crown_m=spec.max_crown_m, min_thickness_m=job.min_thickness_m, budget_s=budget_s))
        yield Progress(_COMPUTE_PHASE, 3, total, f"Midiendo lo que las restricciones le quitan al destino «{spec.name}»…")
        lost = yield from pipeline.forward(surface_mod.lost_capacity_steps(job, curve=curve, budget_s=budget_s))
        yield Progress(_COMPUTE_PHASE, 4, total, f"Dando la superficie del destino «{spec.name}»…")
        if spec.closing is DumpClosing.VOLUME:
            assert spec.target_volume_m3 is not None
            closed = yield from pipeline.forward(surface_mod.close_to_volume_steps(
                envelope, curve, spec.target_volume_m3, min_thickness_m=job.min_thickness_m, min_crest_distance_m=spec.crest_distance(job.profile.berm_m)[0], name=spec.name,
                field=entity_key(spec.code, DumpParam.TARGET_VOLUME), budget_s=budget_s))
            whole = closed.compose(job.support)
            benches = closed.benches
        else:
            whole = surface_mod.compose(envelope, job.support, spec.max_crown_m)
            benches = curve[-1].benches if curve else 0
        window = cells.window
        base = job.support
        magnitude_cells = cells
    else:
        yield Progress(_COMPUTE_PHASE, 1, total, f"Calculando la capacidad por periodo del destino «{spec.name}»…")
        capacity = yield from pipeline.forward(dump_hole.hole_steps(job, budget_s=budget_s))
        curve = capacity.curve
        capacity_by_period = {item.period: item.capacity_m3 for item in capacity.periods}
        last = capacity.periods[-1]
        yield Progress(_COMPUTE_PHASE, 2, total, f"Calculando la envolvente del último periodo del destino «{spec.name}»…")
        envelope = yield from _forward_any(dump_hole.hole_envelope_steps(job, last.period, budget_s=budget_s))  # type: ignore[assignment]
        yield Progress(_COMPUTE_PHASE, 3, total, f"Dando la superficie del destino «{spec.name}»…")
        final = job.hole_supports[-1].surface
        if envelope is None:
            whole = np.array(final, dtype=np.float64, copy=True)
        elif spec.closing is DumpClosing.VOLUME:
            assert spec.target_volume_m3 is not None
            closed = yield from pipeline.forward(surface_mod.close_to_volume_steps(
                envelope, last.curve, spec.target_volume_m3, min_thickness_m=job.min_thickness_m, min_crest_distance_m=spec.crest_distance(job.profile.berm_m)[0], name=spec.name,
                field=entity_key(spec.code, DumpParam.TARGET_VOLUME), budget_s=budget_s))
            whole = closed.compose(final)
            benches = closed.benches
        else:
            whole = surface_mod.compose(envelope, final, spec.max_crown_m)
            benches = last.curve[-1].benches
        window = domain.dump_window(job.perimeters, grid, spec.spill_m)
        base = final
        magnitude_cells = dump_hole.hole_cells(job, last.period)
        notices.append(Notice("des.dump_hole_capacity_end", {"dump": spec.name}))
        del envelope
    yield Progress(_COMPUTE_PHASE, total - 1, total, f"Comprobando las depresiones del destino «{spec.name}»…")
    check = yield from pipeline.forward(hydrology.depression_check_steps(base, whole, grid, job.min_thickness_m, outlets=sinks, before_level=before_level, budget_s=budget_s))
    surface_window = np.array(whole[window], dtype=np.float64)
    with np.errstate(invalid="ignore"):
        rise = surface_window - np.asarray(base[window], dtype=np.float64)
        positive = np.where(rise > 0.0, rise, 0.0)
        footprint = np.asarray(rise > job.min_thickness_m)
    area = float(np.count_nonzero(footprint)) * grid.cell_area
    volume = float(positive.sum(dtype=np.float64)) * grid.cell_area
    height = float(rise[footprint].max()) if footprint.any() else 0.0
    crown = float(surface_window[footprint].max()) if footprint.any() else None
    created = check.created
    listed, depression_findings, depression_notices = cap_depressions(spec, created)
    findings.extend(domain.magnitude_findings(spec, magnitude_cells, area_m2=area, volume_m3=volume, filled=np.asarray(rise > 0.0)))
    if spec.closing is DumpClosing.VOLUME and spec.min_crest_distance_m is None:
        distance = spec.crest_distance(job.profile.berm_m)[0]
        findings.append(DumpFinding(FindingCode.CREST_DEFAULT.value, spec.code, value=distance, values={"dump": spec.name, "value": distance}))
    if lost is not None:
        findings.extend(lost.findings)
    findings.extend(depression_findings)
    notices.extend(depression_notices)
    has_zones = lost is not None and lost.zone_count > 0
    figures = provenance.dump_figures(spec.code, {
        "des.dump_volume_m3": volume, "des.dump_area_m2": area, "des.dump_height_max_m": height, "des.dump_benches": int(benches),
        "des.dump_capacity_m3": None if hole else _capacity(curve), "des.dump_crown_m": crown,
        "des.dump_lost_area_m2": lost.lost_area_m2 if has_zones else None, "des.dump_lost_m3": lost.lost_m3 if has_zones else None,
        "des.dump_depressions": len(created), "des.dump_depression_m3": math.fsum(item.volume_m3 for item in created)})
    if hole:
        figures = (*figures, *provenance.dump_capacity_figures(spec.code, capacity_by_period))
    outcome = DumpOutcome(spec.code, window, surface_window, footprint, tuple(curve), listed, () if lost is None else tuple(lost.zones), tuple(findings), tuple(figures), tuple(notices))
    yield Progress(_COMPUTE_PHASE, total, total, f"Destino «{spec.name}» calculado", result=outcome)
    return outcome


def _capacity(curve: Sequence[CapacityPoint]) -> float:
    """La capacidad máxima de una curva de un solo periodo (m³): su último volumen; 0 sin puntos."""
    return curve[-1].volume_m3 if curve else 0.0


def compute(job: DumpJob, *, before_level: np.ndarray | None = None) -> DumpOutcome:
    """:func:`compute_steps` hasta el final, sin ceder el hilo: el :class:`~design.dump_model.DumpOutcome`. Los mismos rechazos."""
    work = compute_steps(job, before_level=before_level)
    while True:
        try:
            next(work)
        except StopIteration as done:
            result: DumpOutcome = done.value
            return result


# --- Los topes superados (RF-031-06) -------------------------------------------------------------------------------------------


def pending_confirmations(outcome: DumpOutcome, job: DumpJob) -> tuple[DumpFinding, ...]:
    """Los hallazgos de ``outcome`` con los que **no se crea el destino sin confirmación** (un tope de área, de volumen o el relleno fuera del perímetro más el derrame) que ninguna de las confirmaciones de
    ``job`` cubre (``dump_domain.pending_confirmation``: una cifra mayor que la confirmada vuelve a pedirla)."""
    return domain.pending_confirmation(outcome.findings, job.confirmations)


def confirm_caps(findings: Sequence[DumpFinding], *, decided_by: str, reason: str, decided_on: str) -> tuple[DumpConfirmation, ...]:
    """Las confirmaciones (:class:`~design.dump_model.DumpConfirmation`: el destino, el tope, la cifra confirmada, el motivo, quién y cuándo) de los hallazgos de ``findings`` que piden confirmación. Lo decide una
    persona, con su motivo: sin quién, cuándo o motivo es ``ValueError`` (no se anota una decisión sin decisor ni motivo)."""
    found: list[DumpConfirmation] = []
    for item in findings:
        if not item.needs_confirmation or item.value is None:
            continue
        found.append(DumpConfirmation(item.dump, _CAPS[item.code], item.value, reason, decided_by, decided_on))
    return tuple(found)


def check_confirmed(outcome: DumpOutcome, confirmations: Sequence[DumpConfirmation]) -> tuple[DumpConfirmation, ...]:
    """Las confirmaciones que cubren los topes superados de ``outcome``; **si falta alguna**, ``ValueError`` (un error del programa: la orden pide la confirmación, con la cifra, antes de crear; RF-031-06)."""
    pending = domain.pending_confirmation(outcome.findings, confirmations)
    if pending:
        raise ValueError("el destino no se crea sin la confirmación de una persona: " + "; ".join(f"{item.code} ({item.value} frente a {item.limit})" for item in pending))
    return tuple(item for item in confirmations if any(item.dump == found.dump and item.finding == found.code for found in outcome.findings))


# --- El resumen de «Calcular» (spec 031, T29; RF-031-19, RF-031-06, RF-031-22; UI-09, UI-12) ------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class DumpSummary:
    """El resumen de «Calcular» un destino (RF-015-03, RF-031-19; el homólogo de ``PitSummary``): su ``name`` y su ``code`` (``DMP-001``), la ``version`` (su código), el ``kind`` (``exterior`` o ``hole``), el
    nombre del ``profile``, las ``figures`` que se registrarán (CALCULADO, con su unidad y el ámbito del destino), el ``volume_m3``, el ``area_m2``, la ``height_max_m`` y los ``benches`` que mueve, su
    ``capacity_m3`` (la del último periodo en un relleno de hueco) y la cota de coronación ``crown_m`` (``None`` si la cifra no está), los ``findings`` (los de la preparación y los del cálculo, **en el orden en que
    se enseñan**), los hallazgos **con los que no se crea el destino sin la confirmación** de una persona (``pending``: un tope de área o de volumen superado, el relleno fuera del perímetro más el derrame; RF-031-06) y
    los ``notices`` (los hallazgos y las notas, como avisos, en ese orden). Solo lee lo calculado: nada se escribe."""

    name: str
    code: str
    version: str
    kind: str
    profile: str
    figures: tuple[FigureSpec, ...]
    volume_m3: float | None
    area_m2: float | None
    height_max_m: float | None
    benches: int
    capacity_m3: float | None
    crown_m: float | None
    findings: tuple[DumpFinding, ...]
    pending: tuple[DumpFinding, ...]
    notices: tuple[Notice, ...]

    @property
    def needs_confirmation(self) -> bool:
        """Si el destino no se crea sin la confirmación de una persona (RF-031-06)."""
        return bool(self.pending)

    def lines(self, language: str = "es") -> tuple[str, ...]:
        """Todos los avisos y notas del resumen, línea a línea, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices)

    def warnings(self, language: str = "es") -> tuple[str, ...]:
        """Solo los avisos, en ``language``."""
        return tuple(notice.text(language) for notice in self.notices if notice.severity == "warning")


def dump_summary(project: StoreProject, prepared: PreparedDump, outcome: DumpOutcome) -> DumpSummary:
    """El :class:`DumpSummary` de ``outcome`` (lo que calculó :func:`compute_steps`) para el destino ``prepared`` en ``project`` (solo lee el nombre del perfil). La capacidad de un relleno de hueco es la **del último
    periodo** (H-7; :attr:`~design.dump_model.DumpOutcome.capacity_m3` pide el periodo). Los hallazgos van en el orden de la preparación y del cálculo y los topes superados **sin la confirmación que ya cubre
    ``prepared.job.confirmations``** quedan en ``pending``."""
    spec = prepared.job.spec
    found = {item.key: item.value for item in outcome.figures if "period" not in dict(item.scope)}
    periods = [point.period for point in outcome.curve if point.period]
    capacity = model_capacity(outcome.curve, periods[-1] if periods else "") if outcome.curve else None
    findings = (*prepared.findings, *outcome.findings)
    notices = (*(Notice(item.code, item.values) for item in findings), *outcome.notices)
    benches = found.get("des.dump_benches")
    return DumpSummary(spec.name, spec.code, prepared.version.code, str(spec.kind), _profile_name(project, spec.profile), tuple(outcome.figures), found.get("des.dump_volume_m3"), found.get("des.dump_area_m2"),
                       found.get("des.dump_height_max_m"), 0 if benches is None else int(benches), capacity, found.get("des.dump_crown_m"), findings, pending_confirmations(outcome, prepared.job), notices)


def read_values(prepared: PreparedDump) -> dict[str, object]:
    """Los parámetros **ajenos al destino** que leyó el cálculo (los cinco valores de su perfil de banco y el espesor mínimo de la 012) por su clave: lo que ``Calculation`` comprueba que sigue valiendo lo mismo al
    crear el destino (RF-013-17, D-14: si uno cambió entre «Calcular» y «Crear», el resultado ya no le corresponde, ``des.input_changed``). Los del destino los escribe «Crear» con la operación."""
    profile = prepared.job.profile
    read: dict[str, object] = {bench_key(profile.code, param): getattr(profile, param.value) for param in BenchParam}
    read[VERIFY_MIN_THICKNESS] = prepared.min_thickness_m
    return read


# --- Crear: la operación, los datos, la superficie y las cifras (spec 031, T19; RF-031-01, 06, 19, 20; RF-015-01, 02, 15, 29; plan 031 §5.2.3 y §5.3.2) ---------------------------------------------

Row = tuple[Any, ...]
CAPS_CONFIRMED = "caps_confirmed"
"""La clave de los **ajustes** de la operación con lo que la persona confirmó de los topes superados (RF-031-06: quién, cuándo y por qué; :class:`~design.dump_model.DumpConfirmation`): una lista de
:meth:`~design.dump_model.DumpConfirmation.settings`. Un recálculo (T20) la lee de la operación que sustituye y la reutiliza si la cifra nueva no pasa de la confirmada."""


def confirmed_settings(confirmations: Sequence[DumpConfirmation]) -> list[dict[str, Any]]:
    """Las ``confirmations`` como se anotan en los ajustes de la operación (:data:`CAPS_CONFIRMED`; JSON)."""
    return [item.settings() for item in confirmations]


def confirmed_in(settings: Mapping[str, Any]) -> tuple[DumpConfirmation, ...]:
    """Las confirmaciones de los topes que dicen los ``settings`` de una operación (:data:`CAPS_CONFIRMED`); ninguna si no lleva. ``ValueError`` si una no es completa (:meth:`~design.dump_model.DumpConfirmation.from_settings`)."""
    return tuple(DumpConfirmation.from_settings(item) for item in settings.get(CAPS_CONFIRMED) or ())


def _sources_digest(sources_sha256: Mapping[str, str]) -> str:
    """El hash único de la geometría de origen del destino (RF-031-01): el de los hashes de cada polígono del perímetro (:attr:`PreparedDump.sources_sha256`) por orden de nombre. Cambia con la geometría de
    cualquier polígono y no con su orden de llegada."""
    digest = hashlib.sha256()
    for name in sorted(sources_sha256):
        digest.update(f"{name}\0{sources_sha256[name]}\n".encode())
    return digest.hexdigest()


def dump_entity_rows(job: DumpJob, outcome: DumpOutcome, *, layer: str, start_surface: str, support_surface: str | None, sources_sha256: Mapping[str, str]) -> list[Row]:
    """La fila de ``des_epr_`` (columnas de :data:`~.store.ENTITY_COLUMNS`) del destino de ``job`` con su ``outcome`` (RF-031-01, RF-015-01): **una**, con los atributos de la entidad —su código, su nombre, su
    tipo ``dump``, los datos de su superficie de partida (``start_surface``) y de apoyo, la capa de perímetros, el ``fid`` (0: una capa trae varios polígonos), el hash de su geometría de origen
    (:func:`_sources_digest`), el tipo del destino (``exterior`` o ``hole``) como modo y las celdas de la huella—, su ventana de trabajo y **la huella** (las celdas con relleno) en tramos de fila
    (``entity_store.footprint_runs``: lo que leen la capa de entidades, lo que se apoya en el destino y la zona declarada). Sin eje. Solo depende de lo que se lee para calcular, no del proyecto."""
    window = outcome.window
    runs = entity_store.footprint_runs(outcome.footprint, window)
    spec = job.spec
    json_of = entity_store._json
    return [(spec.code, spec.name, EntityKind.DUMP.value, start_surface, support_surface, layer, 0, _sources_digest(sources_sha256), str(spec.kind), int(np.count_nonzero(outcome.footprint)), 0,
             json_of([int(window[0].start), int(window[0].stop), int(window[1].start), int(window[1].stop)]), json_of([list(run) for run in runs]), json_of([]))]


def dump_capacity_rows(outcome: DumpOutcome) -> list[Row]:
    """Las filas de ``des_dcc_`` (:data:`~.store.DUMP_CAPACITY_COLUMNS`; RF-031-04, RF-031-18): una por punto de la curva de capacidad, en su orden, con el periodo en un relleno de hueco."""
    return [(_real("level_m", point.level_m), _real("volume_m3", point.volume_m3), _real("area_m2", point.area_m2), _real("height_max_m", point.height_max_m), int(point.benches), point.period)
            for point in outcome.curve]


def dump_finding_rows(outcome: DumpOutcome) -> list[Row]:
    """Las filas de ``des_dfn_`` (:data:`~.store.DUMP_FINDING_COLUMNS`; RF-031-06 a 08): una por hallazgo, en el orden del cálculo, con su lugar y **los valores de su texto** en JSON (``detail``: con ellos
    se repite el hallazgo en los dos idiomas sin el proyecto)."""
    rows: list[Row] = []
    for item in outcome.findings:
        x, y = (None, None) if item.place is None else (_real("x", item.place[0]), _real("y", item.place[1]))
        rows.append((item.code, item.period, None if item.value is None else _real("value", item.value), None if item.limit is None else _real("limit", item.limit),
                     None if item.area_m2 is None else _real("area_m2", item.area_m2), None if item.volume_m3 is None else _real("volume_m3", item.volume_m3), x, y,
                     json.dumps(dict(item.values), sort_keys=True, ensure_ascii=False, allow_nan=False, default=_plain)))
    return rows


def dump_report_rows(outcome: DumpOutcome) -> list[Row]:
    """Las filas de ``des_prp_`` (formato largo ``quantity, value, unit_code, note``; RF-031-19, RF-015-02) del destino, en este orden: **las cifras** (su clave sin ``des.dump_``, su valor y su unidad; la capacidad
    de un relleno de hueco, una por periodo, con el periodo en la nota) y **los avisos y notas** (``warning`` y ``note``, con su código y sus valores en JSON) menos los de
    ``entity_store._OUTSIDE_NOTICES`` (dependen de algo que la operación no consume: el informe se reproduce sin el proyecto). Un valor que no es finito es un error del programa (``ValueError``). Solo
    depende del resultado: lo repite la reproducción."""
    rows: list[Row] = []
    for figure in outcome.figures:
        rows.append((figure.key.removeprefix("des.dump_"), None if figure.value is None else _real(figure.key, figure.value), figure.unit, dict(figure.scope).get("period")))
    for notice in outcome.notices:
        if notice.code not in entity_store._OUTSIDE_NOTICES:
            rows.append((notice.severity, None, None, _notice_text(notice)))
    return rows


def dump_message(spec: DumpSpec, outcome: DumpOutcome) -> str:
    """El mensaje de la operación al crear el destino: su nombre y su código, su volumen, su área y su capacidad (m³)."""
    found = {item.key: item.value for item in outcome.figures if "period" not in dict(item.scope)}
    volume, area = found.get("des.dump_volume_m3"), found.get("des.dump_area_m2")
    text = f"Destino «{spec.name}» ({spec.code}) creado"
    if volume is not None and area is not None:
        text += f": {volume:,.0f} m³ en {area:,.0f} m²".replace(",", " ")
    periods = [point.period for point in outcome.curve if point.period]  # un relleno de hueco: la capacidad es la del último periodo (``DumpOutcome.capacity_m3`` no la da: pide el periodo)
    capacity = model_capacity(outcome.curve, periods[-1] if periods else "")
    return f"{text}; capacidad {capacity:,.0f} m³".replace(",", " ")


def _period_param_rows(name: str, period_rows: Sequence[tuple[str, str, str]]) -> tuple[EntityParamRow, ...]:
    """Las filas del apoyo de cada periodo de un relleno de hueco (``des.dump.{e}.support.{p}``: ``period_rows`` de :class:`PreparedDump`) como parámetros de la entidad ``name``: ADOPTADO por la persona, con
    el origen del diálogo."""
    return tuple(EntityParamRow(key, "support", surface, f"{_DIALOG}, destino «{name}»", "person", f"Apoyo del periodo «{period}» elegido al crear el destino «{name}»") for key, period, surface in period_rows)


def dump_param_rows(asked: DumpRequest, code: str, values: Mapping[str, Any], period_rows: Sequence[tuple[str, str, str]] = ()) -> tuple[EntityParamRow, ...]:
    """Todas las filas de parámetros que escribe «Crear» (RF-015-01, RF-031-18): las de la entidad (:func:`_rows`: lo que eligió la persona, sin valor por defecto) y, en un relleno de hueco, **el apoyo de cada
    periodo** (``period_rows``), que ``set_entity_params`` admite por su clave de cinco segmentos."""
    return (*_rows(asked, code, values), *_period_param_rows(asked.name, period_rows))


def dump_operation_start(start: OperationStart, confirmations: Sequence[DumpConfirmation]) -> OperationStart:
    """Lo que anota la operación del destino al crearla, además de lo que preparó (``start``: :func:`prepare_dump_units`): **lo confirmado** de los topes (``confirmations``: RF-031-06, quién, cuándo y por qué) en
    sus ajustes, bajo :data:`CAPS_CONFIRMED`. Una ``OperationStart`` es inmutable: da otra. **El destino no declara nada** (D-4): ni ``protect`` ni una declaración."""
    if not confirmations:
        return start
    return replace(start, settings={**start.settings, CAPS_CONFIRMED: confirmed_settings(confirmations)})


def create_dump_steps(project: StoreProject, writer: DesignWriter, prepared: PreparedDump, outcome: DumpOutcome, *, decided_by: str | None = None, budget_s: float = STEP_BUDGET_S
                      ) -> Generator[Progress, None, Stored]:
    """**«Crear» un destino** por pasos (spec 031, T19; RF-031-01, 06, 19, RF-015-01, 02, 29; plan 031 §5.2.3 y §5.3.2): prepara cada salida en su temporal —**la superficie entera** (el apoyo con la ventana de
    trabajo sustituida por el resultado, :func:`whole_surface`; comprimida), la huella de la entidad (``des_epr_``, :func:`dump_entity_rows`), **la curva de capacidad** y **los hallazgos**, los dos por el
    **código** del destino (``des_dcc_dmp_001``; ``label`` de :meth:`~.store.DesignWriter.table_steps`), y el informe (``des_prp_``)—, cada una montada y escrita por pasos de ``budget_s`` como mucho, y las registra
    en **una** transacción (:meth:`~.store.DesignWriter.commit` de ``writer``): **los parámetros de la entidad** (todas sus filas, con su origen y el decisor ``decided_by``; no, si ya estaba en la versión), la
    operación (:func:`dump_operation_start`: sus entradas —la capa de perímetros, la de sumideros, la partida, las máscaras y **lo que pisa** (``supported_on``, que mide el gancho de las dependencias:
    RF-015-15)— y sus ajustes, con lo confirmado), los datos, las cifras con el ámbito del destino y el mensaje. **No se crea sin la confirmación** de una persona de cada tope superado
    (:func:`check_confirmed`; ``ValueError``), **antes de tocar nada**. Si algo falla, o lo que consume cambió desde que se calculó (``des.input_changed``), no queda nada y el error sigue; **no modifica la capa
    ni la superficie de apoyo y no declara ninguna restricción**. Cerrar el generador antes de que termine borra los temporales. Con un escritor reanudado (``DesignWriter.resume``: un recálculo, T20) la
    operación ya empezó y ``commit`` la completa."""
    if not isinstance(outcome, DumpOutcome):
        raise TypeError(f"se crea el destino de un DumpOutcome, no {outcome!r}")
    job = prepared.job
    covering = check_confirmed(outcome, job.confirmations)
    spec = job.spec
    yield Progress(_STORE_PHASE, 0, 1, f"Guardando el destino «{spec.name}»…")

    def grid_units() -> Generator[None, None, Any]:
        whole = whole_surface(job, outcome)
        yield
        return (yield from writer.grid_steps(provenance.ENTITY_SURFACE_GRID, Raster(job.grid, whole, writer.crs, writer.vertical)))

    yield from pipeline.forward(_store_steps(grid_units(), budget_s, "la superficie del destino"))
    tables: tuple[tuple[str, Callable[[], list[Row]], str | None, str], ...] = (
        (provenance.ENTITY_TABLE, lambda: dump_entity_rows(job, outcome, layer=prepared.layer, start_surface=prepared.start_surface, support_surface=prepared.support_surface,
                                                           sources_sha256=prepared.sources_sha256), None, "la huella del destino"),
        (provenance.DUMP_CAPACITY_TABLE, lambda: dump_capacity_rows(outcome), spec.code, "la curva de capacidad del destino"),
        (provenance.DUMP_FINDINGS_TABLE, lambda: dump_finding_rows(outcome), spec.code, "los hallazgos del destino"),
        (provenance.ENTITY_REPORT_TABLE, lambda: dump_report_rows(outcome), None, "el informe del destino"))
    for family, make, label, what in tables:
        yield from pipeline.forward(_store_steps(writer.table_steps(family, make(), label=label), budget_s, what))
    handle = writer.handle  # un recálculo: la operación empezó antes de calcular y sus ajustes ya llevan lo confirmado
    start = None if handle is not None else dump_operation_start(prepared.start, covering)
    yield Progress(_STORE_PHASE, 1, 1, f"Registrando el destino «{spec.name}»…")

    def parameters(conn: sqlite3.Connection) -> None:
        if prepared.existing:
            if ParameterStore(project).get(entity_key(prepared.code, DumpParam.NAME), version=prepared.version_uid, conn=conn) is None:
                raise ValueError(f"la entidad {prepared.code} no tiene sus parámetros en su versión: no está en ella (se prepara sin su código)")
        else:
            entity_store.set_entity_params(project, (*prepared.rows, *_period_param_rows(spec.name, prepared.period_rows)), version=prepared.version_uid, decided_by=decided_by, conn=conn)
            ensure_name_row(project, prepared.code, conn=conn)  # T20: la fila del proyecto del nombre, que pide «Cambiar parámetro…»

    return writer.commit(start, figures=outcome.figures, message=dump_message(spec, outcome), before_begin=parameters)


def create_dump(project: StoreProject, writer: DesignWriter, prepared: PreparedDump, outcome: DumpOutcome, *, decided_by: str | None = None) -> Stored:
    """:func:`create_dump_steps` de una vez (sin ceder el hilo): lo guardado (:class:`~.store.Stored`), con los mismos rechazos y la misma transacción."""
    work = create_dump_steps(project, writer, prepared, outcome, decided_by=decided_by)
    while True:
        try:
            next(work)
        except StopIteration as stop:
            result: Stored = stop.value
            return result


# --- Recalcular y reproducir (spec 031, T20; HU-031-1; RF-031-01, 13; RF-015-02, 15, 16, 17; RF-009-11; plan 031 §5.2.3 y §5.3.2) -----------------------------------------------------------------


def dump_name_key(code: str) -> str:
    """La clave del nombre del destino ``code`` (``des.dump.dmp_001.name``); ``ValueError`` si no es el código de un destino."""
    key = entity_key(code, DumpParam.NAME)
    if not key.startswith("des.dump."):
        raise ValueError(f"{code!r} no es el código de un destino del estéril")
    return key


def ensure_name_row(project: StoreProject, code: str, *, conn: sqlite3.Connection) -> Any:
    """La fila **del proyecto** del nombre del destino ``code`` (``des.dump.{e}.name``), que la crea «sin confirmar» y sin valor si no estaba (spec 031, T20; RF-015-08): «Cambiar parámetro…» pide la fila del
    proyecto del parámetro antes de cambiar la de la versión y la operación del destino **no lee su nombre**, así que sin esto un destino no se podía renombrar (la T24 de la 018 lo hizo con la corta).
    Escribe en la transacción ``conn``. ``ValueError`` si ``code`` no es el de un destino."""
    return ParameterStore(project).ensure_default(conn, dump_name_key(code), geoblender_version=project.session.geoblender_version)


def _need(values: Mapping[str, Any], key: str) -> Any:
    """El valor ``key`` de los valores de un destino; ``ValueError`` nombrándolo si falta (la entidad perdió un parámetro: un error del programa, no se inventa)."""
    found = values.get(key)
    if found is None:
        raise ValueError(f"los valores del destino no llevan «{key}»")
    return found


def _number(value: Any) -> float | None:
    return None if value is None else float(value)


def dump_request(settings: Mapping[str, Any], values: Mapping[str, Any], period_supports: Sequence[tuple[str, str]] = ()) -> DumpRequest:
    """La petición del destino que repiten los ajustes ``settings`` de una operación ``des.dump`` (los de :func:`dump_settings`) con los valores de los parámetros de su entidad ``values`` (por último segmento
    de su clave: :func:`dump_values`) y los apoyos de cada periodo de un hueco ``period_supports`` (:func:`period_supports_in`): al recalcularla y al reproducirla (spec 031, T20; RF-031-01, RF-015-02).
    Es la inversa de :func:`dump_settings` junto con :func:`dump_values`. El nombre, el campo de los nombres y el grupo salen de los ajustes; lo que no tiene valor queda ``None``: **ninguna cifra minera
    tiene valor por defecto** (D-6 a D-8). ``ValueError`` si faltan los ajustes o un valor que el destino lee siempre (nombrándolo)."""
    if not isinstance(settings, Mapping) or not isinstance(settings.get("name"), str):
        raise ValueError("los ajustes de un destino llevan su nombre")
    fields = settings.get(_SETTINGS_KEY) or {}
    return DumpRequest(
        settings["name"], str(_need(values, "layer")), str(_need(values, "kind")), str(_need(values, "profile")), int(_need(values, "priority")), float(_need(values, "spill_m")),
        str(_need(values, "closing")), str(_need(values, "metric")), group=fields.get("group"), name_field=fields.get("name_field"), start=str(values.get("start") or ""), support=values.get("support"),
        max_crown_m=_number(values.get("max_crown_m")), target_volume_m3=_number(values.get("target_volume_m3")), max_area_m2=_number(values.get("max_area_m2")),
        max_volume_m3=_number(values.get("max_volume_m3")), min_crest_distance_m=_number(values.get("min_crest_distance_m")), sinks=values.get("sinks"),
        period_supports=tuple((str(period), str(name)) for period, name in period_supports))


def period_supports_in(settings: Mapping[str, Any], found: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    """Los apoyos de cada periodo de un relleno de hueco (``found``: periodo → nombre de la superficie, de las filas de la entidad) **en el orden en que se declararon** (los ``periods`` de los ajustes:
    :func:`dump_settings`; el último es la excavación final). Los ajustes sin lista de periodos (una operación anterior a la T20) dan los de ``found`` por su orden de llegada. ``ValueError`` si un periodo de
    los ajustes no tiene su fila: no se inventa su superficie."""
    listed = settings.get("periods") if isinstance(settings, Mapping) else None
    if listed is None:
        return tuple((str(period), str(name)) for period, name in found.items())
    missing = [period for period in listed if period not in found]
    if missing:
        raise ValueError(f"el destino no tiene la superficie de apoyo de los periodos {', '.join(missing)} (des.dump.{{e}}.support.{{p}})")
    order = [*listed, *(period for period in found if period not in listed)]
    return tuple((str(period), str(found[period])) for period in order)


def dump_parameters(project: StoreProject, version: Version, code: str) -> dict[str, Any]:
    """Los parámetros vigentes del destino ``code`` en la versión ``version`` (:func:`~.entity_store.entity_parameters`: versión → proyecto), por último segmento de su clave: la definición de la entidad
    con la que se recalcula y se calcula una traída, no los que leyó la operación anterior (RF-015-01). **No lleva el apoyo de cada periodo** de un hueco (:func:`dump_period_supports`). Solo lee."""
    return entity_store.entity_parameters(project, code, version=version)


def dump_period_supports(project: StoreProject, version: Version, code: str, settings: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
    """El apoyo de cada periodo del relleno de hueco ``code`` en la versión ``version`` (``des.dump.{e}.support.{p}``: la fila de la versión y, si no la tiene, la del proyecto), **en el orden de sus ajustes**
    (:func:`period_supports_in`). Un destino exterior no tiene ninguno. Solo lee."""
    prefix = dump_support_key(code, "p")[:-1]
    with project.read() as conn:
        keys = sorted({str(row[0]) for row in conn.execute("SELECT key FROM gb_parameter WHERE key LIKE ? AND scope_uid IN ('', ?)", (prefix + "%", version.uid))})
        resolved = ParameterStore(project).resolve_many(conn, tuple(keys), (VERSION_SCOPE, PROJECT_SCOPE), version=version.uid) if keys else {}
    rows: dict[str, str] = {}
    for key in keys:
        parsed = parse_support_key(key)
        item = resolved.get(key)
        if parsed is not None and parsed[0] == code and item is not None and item.value is not None:
            rows[parsed[1]] = str(item.value)
    return period_supports_in(settings, rows)


def _check_recorded(handle: OperationHandle, prepared: PreparedDump) -> None:
    """Los parámetros que anotó la operación al empezar son los que leyó el cálculo al prepararse (RF-013-17, D-14): los de la entidad, el apoyo de cada periodo, los del perfil de banco y el espesor mínimo; si
    uno cambió entre las dos cosas, el resultado ya no le corresponde (``des.input_changed``, con el parámetro). Lo que la operación anotó y el cálculo no lee (el nombre) no se compara."""
    read: dict[str, object] = {entity_key(prepared.code, DumpParam(name)): value for name, value in prepared.values.items() if name != DumpParam.NAME.value}
    read.update({key: surface for key, _period, surface in prepared.period_rows})
    read[VERIFY_MIN_THICKNESS] = prepared.min_thickness_m
    profile = prepared.job.profile
    for param in BenchParam:
        read[bench_key(profile.code, param)] = getattr(profile, param.value)
    for param in handle.params:
        if param.key in read and param.value != read[param.key]:
            raise DesignError("des.input_changed", obj=f"Parámetro «{param.key}»", field="parámetros", value=param.key)


def run_dump(project: StoreProject, asked: DumpRequest, *, version: str | None, code: str, masks: access.MaskSet | None = None, supersedes: str | None = None,
             confirmations: Sequence[DumpConfirmation] = (), released: Sequence[provenance.ReleasedSupport] = (), budget_s: float = STEP_BUDGET_S
             ) -> tuple[OperationHandle, Generator[Progress, None, None]]:
    """Calcula y registra ``asked`` —el destino de la entidad ``code``, que ya está en su versión— de **una vez**, sin pedir confirmación a la persona (spec 031, T20; RF-031-01, RF-015-02, RF-015-16; el
    recálculo de lo obsoleto, :func:`~.store.recompute_run`): prepara (:func:`prepare_dump`), empieza la operación ``des.dump`` **antes de calcular** —sustituye a ``supersedes``— con lo que lee hoy y devuelve su
    ``OperationHandle`` «en curso» y sus pasos, que avanza quien la llama: comprueban que los parámetros anotados son los leídos, calculan (:func:`compute_steps`), escriben y completan la operación en una
    transacción (:func:`create_dump_steps` con el escritor reanudado; no escribe los parámetros, que ya están). El último paso lleva lo guardado (:class:`~.store.Stored`). **Un recálculo no confirma por la
    persona**: ``confirmations`` (lo confirmado al crear la que sustituye) se arrastra a la operación nueva y, si una cifra nueva pasa de lo confirmado, ``ValueError`` al avanzar, antes de escribir.
    ``released`` (RF-015-17, A7, P-6: **apoyo retirado**; :func:`~.entity_store.release_support`): la operación nueva no lleva las entradas de esas entidades descartadas y anota el motivo y el decisor en sus
    ajustes; su superficie y sus datos no cambian."""
    prepared = prepare_dump(project, asked, version=version, masks=masks, code=code, supersedes=supersedes, confirmations=confirmations)
    start = dump_operation_start(prepared.start, tuple(confirmations))
    handle = start.with_released(released).begin(project)
    return handle, _dump_run(project, handle, prepared, budget_s)


def _dump_run(project: StoreProject, handle: OperationHandle, prepared: PreparedDump, budget_s: float) -> Generator[Progress, None, None]:
    with DesignWriter.resume(project, handle) as writer:
        _check_recorded(handle, prepared)
        outcome: DumpOutcome = yield from pipeline.forward(compute_steps(prepared.job, budget_s=budget_s))
        stored: Stored = yield from create_dump_steps(project, writer, prepared, outcome, budget_s=budget_s)
        yield Progress(_STORE_PHASE, 1, 1, dump_message(prepared.job.spec, outcome), result=stored)


def recompute_dump(request: RecomputeRequest, *, budget_s: float = STEP_BUDGET_S, released: Sequence[provenance.ReleasedSupport] = ()
                   ) -> tuple[OperationHandle, Generator[Progress, None, None]]:
    """Repite la operación ``des.dump`` de ``request`` (:func:`~.store.recompute_run`; «Recalcular lo obsoleto», RF-008-26; spec 031, T20; RF-031-01, RF-015-02, RF-015-16): el destino de sus ajustes (el
    nombre, el código, el grupo de polígonos y los periodos) con los **parámetros vigentes de su entidad en su versión** (:func:`dump_parameters` y :func:`dump_period_supports`) y no los que leyó la operación
    que sustituye. La capa de perímetros (**su geometría**), la partida, el perfil, las máscaras y la superficie de apoyo son entradas o parámetros de la operación: cambiar uno la deja obsoleta **y a los
    destinos que le siguen en la cadena** (parten de su superficie) con su causa, y recalcular la repite con lo nuevo. **El nivel de llenado del apoyo** de la comprobación de depresiones no se guarda: se
    vuelve a calcular (una pasada del *priority-flood* por destino; decisión menor de la T20). Devuelve lo de :func:`run_dump`, con lo que la persona confirmó al crearla. ``TypeError`` si la petición no es
    una ``RecomputeRequest``; ``ValueError`` si no es de ``des.dump``."""
    if not isinstance(request, RecomputeRequest):
        raise TypeError(f"se recalcula una RecomputeRequest, no {request!r}")
    if request.op_type != provenance.DUMP:
        raise ValueError(f"recompute_dump repite {provenance.DUMP}, no «{request.op_type}»")
    project: StoreProject = request.project  # type: ignore[assignment]
    code = provenance.supported_code(request.settings)
    found = require_version(project, request.version, provenance.DUMP)
    asked = dump_request(request.settings, dump_parameters(project, found, code), dump_period_supports(project, found, code, request.settings))
    return run_dump(project, asked, version=found.uid, code=code, supersedes=request.operation_uid, confirmations=confirmed_in(request.settings), released=released, budget_s=budget_s)


def frozen_values(settings: Mapping[str, Any], values: Mapping[str, Any]) -> dict[str, Any]:
    """Los valores de la entidad del destino de los ``settings`` entre los parámetros congelados ``values`` (clave completa → valor), por último segmento de su clave y **sin los que no tienen valor**: lo
    que lee :func:`dump_request` (spec 031, T20). El apoyo de cada periodo (de cinco segmentos) no está entre ellos: es :func:`frozen_period_supports`."""
    prefix = dump_name_key(provenance.supported_code(settings))[:-len("name")]
    return {key[len(prefix):]: value for key, value in values.items() if isinstance(key, str) and key.startswith(prefix) and "." not in key[len(prefix):] and value is not None}


def frozen_period_supports(settings: Mapping[str, Any], values: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
    """El apoyo de cada periodo del destino de los ``settings`` entre los parámetros congelados ``values`` (``des.dump.{e}.support.{p}`` → nombre de la superficie), **en el orden de sus ajustes**
    (:func:`period_supports_in`); ninguno en un destino exterior (spec 031, T20)."""
    code = provenance.supported_code(settings)
    rows: dict[str, str] = {}
    for key, value in values.items():
        parsed = parse_support_key(key)
        if parsed is not None and parsed[0] == code and value is not None:
            rows[parsed[1]] = str(value)
    return period_supports_in(settings, rows)


def frozen_job(settings: Mapping[str, Any], values: Mapping[str, Any], *, grid: Grid, start: np.ndarray, layer: FeatureLayer, masks: access.MaskSet, sinks: FeatureLayer | None = None,
               periods: Mapping[str, np.ndarray] | None = None) -> Assembly:
    """El :class:`Assembly` del destino de una operación ``des.dump`` con **lo congelado** (spec 031, T20; RF-009-11), sin proyecto: lo que hace :func:`prepare_dump_units` con lo ya leído, por el
    **mismo código** (:func:`assemble_job`). ``settings``: los ajustes de la operación (el nombre, el código, el grupo, los periodos y lo confirmado); ``values``: **sus parámetros congelados** (clave completa
    → valor: los de la entidad, los cinco del perfil de banco y el espesor mínimo); ``start``, ``layer``, ``masks``, ``sinks`` y, de un hueco, ``periods`` (superficie por nombre de su dato): lo congelado
    leído. No repite lo que decide el proyecto (los demás destinos) y **no inventa** un valor que la operación no anotó (``ValueError``)."""
    code = provenance.supported_code(settings)
    own = frozen_values(settings, values)
    ordered = frozen_period_supports(settings, values)
    asked = dump_request(settings, own, ordered)
    checked = dump_values(asked, code, start_ref=asked.start)
    profile = str(own["profile"])
    bench = {param.value: values.get(bench_key(profile, param)) for param in BenchParam}
    surfaces_found: list[tuple[str, str, np.ndarray]] = []
    for period, name in ordered:
        if periods is None or name not in periods:
            raise ValueError(f"falta la superficie «{name}» del periodo «{period}» entre lo congelado")
        surfaces_found.append((period, name, np.asarray(periods[name], dtype=np.float64)))
    return assemble_job(asked, code, checked, grid=grid, start=np.asarray(start, dtype=np.float64), layer=layer, bench_values=bench, masks=masks, min_thickness_m=number(values, VERIFY_MIN_THICKNESS),
                        sinks=sinks, periods=surfaces_found, confirmations=confirmed_in(settings), profile_name=profile)
