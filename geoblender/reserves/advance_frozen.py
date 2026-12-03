# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparar los avances **sin proyecto**, con lo congelado (spec 022, T32; HU-022-3; RF-022-25; RF-009-11; plan 022 §2.1 y §5.3.1; ADR-0034, ADR-0026).

Lo que lee :func:`reserves.advance_store.prepare_advances` del proyecto, lo lee :func:`frozen_advances_units` de **lo congelado** de una revisión (``core.versions.reproduce.ReproduceRequest``): las cuatro
tablas del plan (copiadas, con **todos** los planes del proyecto: se queda con el del código), la partición de fases, cada superficie (su GeoTIFF congelado: la partida, la final de cada frente, el relleno y
la escombrera declarados y la restaurada; las bases y los espesores de la columna que son datos, o su cota constante), la capa de arranque de cada frente, la de contornos fijados, la columna de materiales y
**los parámetros congelados** (los valores del plan, los perfiles de banco, el espesor mínimo, el umbral de presencia y las tolerancias, y las densidades y porcentajes de la columna). El resultado es el
**mismo** :class:`~reserves.advance_store.PreparedAdvances` que armó la operación —el trabajo, sin nada del proyecto—, y con él :func:`reserves.reproduce.reproduce_advances` corre **los mismos pasos** que la orden
(:func:`~reserves.advance_run.advance_calculate_steps`) y da, bit a bit, lo mismo. Los avances fijados a mano viajan en los ajustes de la operación
(:func:`~reserves.advance_recompute.fixed_from_settings`).

**Se comprueba que lo congelado es lo que leyó la operación**: los hashes de contenido de sus ajustes (el plan, la partición, cada superficie, cada arranque, los contornos, la columna y los avances fijados a
mano): ``ValueError`` con el nombre de lo que difiere. **Las rampas por guía de sus avances** (spec 032, T31) se leen de sus parámetros congelados (``des.pitramp.{q}.*`` y el perfil
de pista), del nombre de cada una que anotó la operación (``ramp_names``) y de la capa de cada guía congelada (``ADVANCE_GUIDE_ROLE``), con el mismo código que al preparar
(``advance_store.read_advance_ramps``). **Los K no están**: no son parámetros de ``res.advances`` (P-8) y la reproducción no pesa (``with_tonnage`` falso), así que no los necesita.
Python puro con numpy (nivel 9).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any, TypeVar

import numpy as np

from ..core.georef.crs import CrsRef, VerticalRef
from ..core.gpkg.connection import GpkgConnection
from ..core.params import definition
from ..core.units import convert
from ..core.versions.reproduce import FrozenInput, ReproduceRequest
from ..gis.store import read_features
from . import advance_store
from . import provenance as declared
from .advance_recompute import fixed_from_settings, request_of_settings
from .advance_store import AdvanceRequest, PreparedAdvances
from .materials import MaterialColumn, read_column
from .params import ANTHROPIC_PRESENCE, MIN_THICKNESS, STAGES_TOLERANCE
from .phases_layer import read_phase_layer
from .plan_model import AdvanceJob, BenchSpec, FillInput, FrontInput, Plan
from .plan_store import FILL_TABLE, FRONT_TABLE, PERIOD_TABLE, PLAN_TABLE, ROLES
from .surfaces import SurfaceRef, SurfaceSource, constant_source, grid_source
from .volumes import START, base_role, thickness_role

__all__ = ["frozen_advances_units"]

_T = TypeVar("_T")


def _read(item: FrozenInput, read: Callable[[sqlite3.Connection, str], _T]) -> _T:
    """Lo que da ``read(conexión, tabla)`` de la tabla congelada ``item`` (de solo lectura)."""
    layer = item.settings.get("layer")
    if not isinstance(layer, str) or not layer:
        raise ValueError(f"la entrada congelada «{item.name}» no dice su tabla (layer)")
    with GpkgConnection.open_read(Path(item.files["main"])) as gpkg:
        return read(gpkg.connection, layer)


def _optional(request: ReproduceRequest, role: str) -> FrozenInput | None:
    found = [item for item in request.inputs if item.role == role]
    return found[0] if len(found) == 1 else None


def _value(request: ReproduceRequest, key: str) -> Any:
    """El valor congelado de ``key`` en la unidad de su definición (``None`` si no tenía valor o no se leyó)."""
    value, unit = request.params.get(key, (None, ""))
    if value is None:
        return None
    declared_def = definition(key)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and declared_def is not None and declared_def.unit and unit and unit != declared_def.unit:
        return convert(float(value), unit, declared_def.unit)  # type: ignore[arg-type]
    return value


def _number(request: ReproduceRequest, key: str) -> float:
    value = _value(request, key)
    if value is None:
        raise ValueError(f"«{request.op_type}» no tiene «{key}» entre sus parámetros congelados")
    return float(value)


def _plan(request: ReproduceRequest, code: str) -> Plan:
    """El plan ``code`` de las tablas congeladas y de sus parámetros congelados: lo que ``plan_store.read_plan`` lee del proyecto."""
    plan_item = request.input(ROLES[PLAN_TABLE])

    def named(conn: sqlite3.Connection, table: str) -> str:
        found = conn.execute(f"SELECT name FROM {table} WHERE code = ?", (code,)).fetchone()
        if found is None:
            raise ValueError(f"lo congelado no tiene el plan «{code}»")
        return str(found[0])

    name = _read(plan_item, named)

    def rows(role: str, columns: str) -> list[tuple[Any, ...]]:
        item = _optional(request, role)
        if item is None:
            return []
        return _read(item, lambda conn, table: [tuple(row) for row in conn.execute(f"SELECT {columns} FROM {table} WHERE plan = ? ORDER BY position, fid", (code,))])

    periods = [(row[0], row[1]) for row in rows(ROLES[PERIOD_TABLE], "code, name")]
    fronts = [(row[0], row[1], list(json.loads(row[2]))) for row in rows(ROLES[FRONT_TABLE], "code, name, domain")]
    fills = [tuple(row) for row in rows(ROLES[FILL_TABLE], "code, name, kind, period, surface")]
    skeleton = Plan.from_values(code, name, periods, fronts, fills, {})  # type: ignore[arg-type]
    return Plan.from_values(code, name, periods, fronts, fills, {key: _value(request, key) for key in skeleton.values()})  # type: ignore[arg-type]


def _source(request: ReproduceRequest, role: str, ref: SurfaceRef, crs: CrsRef, vertical: VerticalRef) -> SurfaceSource:
    """La superficie congelada del papel ``role``: su GeoTIFF o la cota constante de ``ref``."""
    if ref.elevation is not None:
        return constant_source(ref.elevation, name=ref.shown, crs=crs, vertical=vertical)
    item = request.input(role)
    return grid_source(item.files["main"], name=item.name or ref.shown, crs=crs, vertical=vertical)


def _surface_role(role: str) -> str:
    """El papel de entrada de ``res.advances`` de una superficie de las que lee la preparación (``start``, ``restored``, ``final:<frente>`` y ``fill:<relleno>``)."""
    kind, _colon, code = role.partition(":")
    if role == "start":
        return START
    if role == "restored":
        return declared.ADVANCE_RESTORED_ROLE
    return declared.advance_final_role(code) if kind == "final" else declared.advance_fill_role(code)


def frozen_advances_units(request: ReproduceRequest, *, crs: CrsRef, vertical: VerticalRef) -> Iterator[None]:
    """Las unidades (cada ``yield``, una; para componerlas con el avance de la reproducción) que arman los avances de ``request`` con lo **congelado** (véase el módulo): el valor que devuelve
    (``StopIteration.value``) es el :class:`~reserves.advance_store.PreparedAdvances` con ``version`` en ``None`` (no se crea). ``ValueError`` si falta lo congelado que usó la operación (una entrada, un
    parámetro) o no es lo que leyó (los hashes de sus ajustes); los rechazos de lo leído son los de la preparación."""
    settings = request.settings
    asked = request_of_settings(settings)
    code = asked.plan
    plan = _plan(request, code)
    yield
    partition_item = request.input(declared.PHASES_ROLE)
    phases = advance_store.phase_domains(_read(partition_item, read_phase_layer))
    yield
    profiles: dict[str, BenchSpec] = {}
    for front in plan.fronts:
        profile = str(front.profile)
        if profile not in profiles:
            profiles[profile] = BenchSpec(profile, *(_number(request, key) for key in advance_store.bench_keys(profile)))
    min_thickness, presence = _number(request, MIN_THICKNESS), _number(request, ANTHROPIC_PRESENCE)
    face_tolerance, stages_tolerance = _number(request, advance_store.FACE_TOLERANCE), _number(request, STAGES_TOLERANCE)
    warnings = advance_store._restoration(plan, asked)
    names: dict[str, str] = {}
    sources: dict[str, SurfaceSource] = {}
    for role, name in advance_store._surface_names(plan, asked).items():
        item = request.input(_surface_role(role))
        names[role] = item.name or name
        sources[role] = grid_source(item.files["main"], name=names[role], crs=crs, vertical=vertical)
    start_source = sources["start"]
    grid = start_source.grid
    if grid is None:  # inalcanzable: la partida es un dato por su nombre, que siempre es una rejilla
        raise ValueError("la superficie de partida congelada no tiene rejilla")
    yield
    layers: dict[str, Any] = {}
    for front in plan.fronts:
        assert front.start is not None
        if front.start not in layers:
            item = request.input(declared.advance_start_layer_role(front.code))
            layers[front.start] = (_read(item, read_features), item.name)
    contours = ()
    if asked.contours is not None:
        item = request.input(declared.ADVANCE_FIXED_ROLE)
        contours = advance_store._fixed(_read(item, read_features), AdvanceRequest(code, asked.partition, asked.start, contours=item.name,
                                                                                   contour_front_field=asked.contour_front_field, contour_period_field=asked.contour_period_field), plan)
    by_hand = advance_store.merge_fixed((), fixed_from_settings(settings, plan))
    starts = {front.code: advance_store._start_xy(layers[str(front.start)][0], layers[str(front.start)][1], front, asked.start_field) for front in plan.fronts}
    ramps, _ramp_keys, guides, ramp_names = advance_store.read_advance_ramps(plan, lambda: _ramp_source(request, settings))
    yield
    column: MaterialColumn | None = None
    column_sources: dict[str, SurfaceSource] = {}
    item = _optional(request, declared.MATERIALS_ROLE)
    if item is not None:
        column = _read(item, read_column)
        if column is None:
            raise ValueError("la columna de materiales congelada está vacía")
        for unit in column.units:
            for ref, role in ((unit.base, base_role(unit.code)), (unit.thickness, thickness_role(unit.code))):
                if ref is not None:
                    column_sources[role] = _source(request, role, ref, crs, vertical)
    yield
    arrays: dict[str, np.ndarray] = {}
    for role, source in sources.items():
        arrays[role] = yield from advance_store._read(source, grid)
    base_arrays: dict[str, np.ndarray] = {}
    for role, source in column_sources.items():
        base_arrays[role] = yield from advance_store._read(source, grid)
    column_keys = () if column is None else tuple(key for key in declared.tonnage_params(column) if not key.endswith(".swell"))
    column_params = {key: _value(request, key) for key in column_keys if _value(request, key) is not None}
    fronts = tuple(FrontInput(front.code, advance_store.profiles_by_front(plan, profiles)[front.code], arrays[f"final:{front.code}"], starts[front.code]) for front in plan.fronts)
    fills = tuple(FillInput(fill.code, arrays[f"fill:{fill.code}"]) for fill in plan.fills)
    job = AdvanceJob(plan, grid, arrays["start"], phases, fronts, fills, arrays.get("restored"), advance_store.merge_fixed(contours, by_hand), column,
                     {unit.code: base_arrays[base_role(unit.code)] for unit in (column.units if column else ()) if base_role(unit.code) in base_arrays},
                     {unit.code: base_arrays[thickness_role(unit.code)] for unit in (column.units if column else ()) if thickness_role(unit.code) in base_arrays},
                     column_params, min_thickness, presence, face_tolerance, settings.get("point_scale"), ramps)
    found = advance_store._hashes(plan, phases, names, arrays, grid, starts, contours, column, base_arrays)
    if by_hand:
        found["hand_fixed"] = advance_store.contours_sha256(by_hand)
    recorded = settings.get("sha256")
    if isinstance(recorded, Mapping):
        for key, digest in recorded.items():
            if key in found and key != "plan" and found[key] != digest:
                raise ValueError(f"lo congelado de «{key}» de los avances «{code}» no es lo que leyó la operación")
    yield
    return PreparedAdvances(  # type: ignore[return-value]
        asked, None, job, MappingProxyType({START: start_source, **column_sources}), MappingProxyType(dict(names)), partition_item.name, (), MappingProxyType({}), MappingProxyType(found),  # type: ignore[arg-type]
        MappingProxyType({}), warnings, crs.epsg, stages_tolerance, by_hand, None, guides, MappingProxyType(ramp_names))


def _ramp_source(request: ReproduceRequest, settings: Mapping[str, Any]) -> Any:
    """Lo congelado de las rampas por guía de los avances (``design.pit_guide_front.FrozenRampSource``): los parámetros congelados, el nombre de cada rampa de los ajustes y la capa de cada
    guía de las entradas congeladas con el papel :data:`~reserves.provenance.ADVANCE_GUIDE_ROLE`, por su nombre."""
    from ..design.pit_guide_front import FrozenRampSource  # solo con rampas por guía

    def guide_layer(name: str) -> Any:
        found = [item for item in request.inputs if item.role == declared.ADVANCE_GUIDE_ROLE and item.name == name]
        if len(found) != 1:
            raise ValueError(f"lo congelado no tiene la capa de la guía «{name}»")
        return _read(found[0], read_features)

    names = settings.get("ramp_names")
    return FrozenRampSource({key: _value(request, key) for key in request.params}, names if isinstance(names, Mapping) else {}, guide_layer)
