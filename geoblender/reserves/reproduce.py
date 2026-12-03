# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproducir lo congelado de la cubicación (spec 011, T15; RF-011-20; CE-011-04; plan 011 A12,
D-16, D-38).

Las funciones de reproducir de los tipos de ``res`` que se repiten (``OperationDef.reproduce``,
:data:`REPRODUCE`). ``core.versions.reproduce`` da a cada una, por cada operación congelada de
una revisión, su ``ReproduceRequest``: sus ajustes, sus entradas congeladas (``FrozenInput``: el
GeoTIFF de la instantánea de cada superficie, la tabla de su GeoPackage o de ``entradas.gpkg``),
sus parámetros congelados (el valor y la unidad de la fila del historial que usó), una carpeta de
trabajo vacía y el registro del proyecto (su CRS y su referencia vertical). Cada una hace **lo
mismo que la orden** sin recibir el proyecto ni escribir en él:

- ``res.volume`` y ``res.difference`` (:func:`reproduce_volume`): la cubicación de sus ajustes
  (``reserves.provenance.volume_request``) con la columna, el espesor mínimo y el umbral de
  presencia congelados, las capas congeladas de su ámbito y de sus dominios (sus tablas copiadas
  en ``entradas.gpkg``; ``reserves.store.read_scope`` y ``read_domain_layer``, T32) y las
  superficies congeladas (cada papel, su GeoTIFF; una cota constante, en el CRS y el datum del
  proyecto), por los mismos pasos (``reserves.volumes.volume_steps``, con las bandas por
  defecto); en su carpeta de trabajo, la tabla ``res_vol_`` (en un GeoPackage propio, con sus
  títulos) y la rejilla de diferencias, cada una con el papel con que la anotó la operación, y
  sus cifras (las de ``res.difference``, con el ámbito de la diferencia);
- ``res.tonnage`` (:func:`reproduce_tonnage`): de la tabla de volúmenes y la columna congeladas,
  con los parámetros congelados (D-16), la tabla ``res_ton_`` y sus cifras;
- ``res.stages`` (:func:`reproduce_stages`): de las tablas de volúmenes congeladas de sus
  momentos y de la directa, con la tolerancia congelada (A13), la tabla ``res_stg_`` y sus
  cifras (sus avisos no son salidas: no se reproducen);
- ``res.phases`` (spec 022, T28: :func:`reproduce_phases`): con la capa de marcas o la dibujada y
  el recinto congelados (la capa que se eligió, o la geometría compilada de las restricciones, papel
  ``limits``; sus tablas copiadas en ``entradas.gpkg``) y las seis reglas congeladas, los mismos pasos
  que la orden (``reserves.phases_store.calculate_steps`` sobre la misma preparación,
  ``phases_store.frozen_phases``) y, en la carpeta de trabajo, las capas ``res_phs_``, ``res_pvx_`` y,
  si las hay, ``res_pfn_`` (``reserves.phases_layer``), cada una con el papel con que la anotó la
  operación, y sus cifras (``phases_store.phase_figures``);
- ``res.advances`` (spec 022, T32: :func:`reproduce_advances`): con el plan, la partición, las superficies, las capas de arranque y de contornos fijados, la columna y los parámetros
  congelados (``reserves.advance_frozen``: el mismo trabajo que armó la operación, sin proyecto) y los avances fijados a mano de sus ajustes, los mismos pasos que la orden
  (``reserves.advance_run.advance_calculate_steps``, **sin pesar**: los K no son de ``res.advances``) y, en la carpeta de trabajo, las ocho rejillas ``res_exc_`` y ``res_mdt_`` (los
  temporales del cálculo: el mismo fichero que instala «Crear»), las capas ``res_pad_``, ``res_apx_`` y, si las hay, ``res_afn_`` y ``res_arl_`` (spec 032, T32), y la tabla ``res_adv_``, cada una con el papel con que la anotó
  la operación, y sus cifras (``reserves.advance_create.plan_figures``);
- ``res.advance_tonnage`` (spec 022, T33: :func:`reproduce_advance_tonnage`): con la tabla de los avances, la columna, las tablas del plan, la partida y las superficies declaradas y los parámetros
  congelados (densidad, K y porcentajes), el mismo cálculo que la operación (``reserves.advance_tonnage_op.frozen_tonnage_steps``, sin proyecto) y, en la carpeta de trabajo, la tabla ``res_atn_`` con el
  papel con que la anotó la operación y sus cifras (``reserves.advance_tonnage_op.tonnage_figures``).

Con el mismo Geoblender y el mismo numpy, las salidas y las cifras salen **bit a bit**; con
otros, ``core.versions.reproduce`` compara las cifras con ``figure_tolerance`` (10⁻⁹, D-38).
Cerrar los pasos antes del final o un fallo dejan lo escrito en la carpeta de trabajo, que borra
quien la creó. Python puro con numpy (nivel 9).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, TypeVar

from ..core.content.builtin import GPKG_LAYER
from ..core.georef.crs import CrsRef, VerticalRef
from ..core.gpkg.base import create_attribute_table, create_base, set_column_titles
from ..core.gpkg.connection import GpkgConnection
from ..core.paths import check_path_length
from ..core.params import definition
from ..core.project.model import Progress
from ..core.provenance.contract import ReproduceFunction
from ..core.units import convert
from ..core.versions.reproduce import (
    FrozenInput,
    ReproducedOutput,
    ReproducedResult,
    ReproduceRequest,
)
from ..gis.content import GEOTIFF
from ..gis.masks.store import read_shapes
from ..gis.store import insert_rows, read_features
from . import advance_frozen, advance_layer, advance_tonnage_op, balance_store, phases_layer, phases_store
from . import provenance as declared
from .advance_create import plan_figures, written_findings, advance_table_rows
from .advance_figures import ADVANCE_COLUMN_NAMES, ADVANCE_COLUMNS
from .advance_run import AdvanceCalculation, advance_calculate_steps
from .advance_tonnage import AdvanceTonnage
from .materials import MaterialColumn, read_column
from .messages import ResError
from .params import ANTHROPIC_PRESENCE, MIN_THICKNESS, STAGES_TOLERANCE, PhaseParam, phase_key
from .stages import StageTable, stages
from .store import (
    STAGE_TABLE_COLUMNS,
    TABLE_COLUMNS,
    _column_def as column_def,
    difference_figures,
    read_domain_layer,
    read_scope,
)
from .surfaces import BAND_ROWS, SurfaceRef, SurfaceSource, constant_source, grid_source
from .table import (
    COLUMN_NAMES,
    STAGE_COLUMN_NAMES,
    STAGE_TITLES,
    TITLES,
    Row,
    StageRow,
    read_rows,
)
from .volumes import (
    FINAL,
    START,
    STEP_BUDGET_S,
    VolumeRequest,
    VolumeResult,
    base_role,
    thickness_role,
    tonnage_outputs,
    volume_steps,
)

__all__ = [
    "GRID_FILE",
    "REPRODUCE",
    "reproduce_advance_tonnage",
    "reproduce_balance",
    "reproduce_advances",
    "reproduce_phases",
    "reproduce_stages",
    "reproduce_tonnage",
    "reproduce_volume",
]

GRID_FILE = "rejilla_diferencias.tif"
"""La rejilla de diferencias reproducida, en la carpeta de trabajo."""

_OBJ = "Reproducción de la cubicación"
_T = TypeVar("_T")


def _check(request: object, op_types: Sequence[str]) -> ReproduceRequest:
    if not isinstance(request, ReproduceRequest):
        raise TypeError(f"se reproduce una ReproduceRequest, no {request!r}")
    if request.op_type not in op_types:
        raise ValueError(f"esta función reproduce {', '.join(op_types)}, no "
                         f"«{request.op_type}»")
    return request


def _name(request: ReproduceRequest) -> str:
    name = request.settings.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"los ajustes de «{request.op_type}» llevan el nombre de su cubicación")
    return name


def _param(request: ReproduceRequest, key: str, unit: str) -> float:
    """El parámetro congelado ``key`` (en ``unit``), como lo usó la operación."""
    value, frozen_unit = request.params.get(key, (None, ""))
    if value is None:
        raise ValueError(f"«{request.op_type}» no tiene «{key}» entre sus parámetros congelados")
    return convert(float(value), frozen_unit, unit)  # type: ignore[arg-type]


def _param_m(request: ReproduceRequest, key: str) -> float:
    """El parámetro congelado ``key`` (m), como lo usó la operación."""
    return _param(request, key, "m")


def _read(item: FrozenInput, read: Callable[[Any, str], _T]) -> _T:
    """Lo que da ``read(conexión, tabla)`` de la tabla congelada ``item`` (de solo lectura)."""
    layer = item.settings.get("layer")
    if not isinstance(layer, str) or not layer:
        raise ValueError(f"la entrada congelada «{item.name}» no dice su tabla (layer)")
    with GpkgConnection.open_read(Path(item.files["main"])) as gpkg:
        return read(gpkg.connection, layer)


def _column(request: ReproduceRequest) -> MaterialColumn:
    """La columna de materiales congelada que consumió la operación."""
    column = _read(request.input(declared.MATERIALS_ROLE), read_column)
    if column is None:
        raise ResError("res.materials_missing", obj="Columna de materiales", field="units",
                       value=0)
    return column


def _source(request: ReproduceRequest, role: str, ref: SurfaceRef, crs: CrsRef,
            vertical: VerticalRef) -> SurfaceSource:
    """La superficie congelada del papel ``role``: su GeoTIFF o la cota constante de ``ref``."""
    if ref.elevation is not None:
        return constant_source(ref.elevation, name=ref.shown, crs=crs, vertical=vertical)
    item = request.input(role)
    return grid_source(item.files["main"], name=item.name or ref.shown, crs=crs,
                       vertical=vertical)


def _sources(request: ReproduceRequest, volume: VolumeRequest, crs: CrsRef,
             vertical: VerticalRef) -> dict[str, SurfaceSource]:
    """Las superficies congeladas de ``volume`` por papel (las que lee ``volume_steps``)."""
    found = {START: _source(request, START, volume.start, crs, vertical),
             FINAL: _source(request, FINAL, volume.final, crs, vertical)}
    for unit in () if volume.column is None else volume.column.units:
        for ref, role in ((unit.base, base_role(unit.code)),
                          (unit.thickness, thickness_role(unit.code))):
            if ref is not None:
                found[role] = _source(request, role, ref, crs, vertical)
    return found


def _table(request: ReproduceRequest, family: str, name: str,
           rows: Sequence[Row] | Sequence[StageRow], crs: CrsRef) -> ReproducedOutput:
    """La tabla ``family`` de la cubicación ``name`` con ``rows`` en un GeoPackage propio de la
    carpeta de trabajo, como salida reproducida con el papel de su familia (la de los momentos,
    con su columna ``stage``)."""
    found = declared.FAMILIES_BY_CODE[family]
    table = declared.dataset_name(family, name)
    columns, names, titles = ((STAGE_TABLE_COLUMNS, STAGE_COLUMN_NAMES, STAGE_TITLES)
                              if family == declared.STAGE_TABLE
                              else (TABLE_COLUMNS, COLUMN_NAMES, TITLES))
    path = Path(request.workdir) / f"{found.role}.gpkg"
    check_path_length(path, obj=_OBJ)
    with GpkgConnection.open_write(path, create=True) as gpkg, gpkg.transaction() as conn:
        create_base(conn, crs)
        create_attribute_table(conn, table, columns, f"{found.label} «{name}»",
                               f"{found.label} «{name}», reproducida por Geoblender")
        set_column_titles(conn, table, titles)
        insert_rows(conn, table, names, [row.values() for row in rows])
    return ReproducedOutput(found.role, GPKG_LAYER.id, {"main": path}, {"layer": table})


def reproduce_volume(request: ReproduceRequest, *, budget_s: float = STEP_BUDGET_S,
                     band_rows: int = BAND_ROWS) -> Iterator[Progress]:
    """Reproduce ``res.volume`` o ``res.difference`` (véase el módulo): los pasos de la
    cubicación (``Progress`` de ``volume_steps``) y, el último, con su ``ReproducedResult``.
    ``TypeError`` o ``ValueError`` al llamar si ``request`` no es de uno de esos tipos; al
    avanzar, los mismos rechazos que la orden y ``ValueError`` si falta lo congelado que usó
    (una entrada o un parámetro)."""
    return _volume_steps(_check(request, (declared.VOLUME, declared.DIFFERENCE)), budget_s,
                         band_rows)


def _volume_steps(request: ReproduceRequest, budget_s: float,
                  band_rows: int) -> Iterator[Progress]:
    crs, vertical = request.references()
    column = _column(request) if request.settings.get("units") else None
    scope = domains = None
    if request.settings.get("scope") is not None:
        item = request.input(declared.SCOPE_ROLE)
        scope = _read(item, lambda conn, layer: read_scope(conn, layer, item.name))
    field = request.settings.get("domains_field")
    if field is not None:
        found = request.input(declared.DOMAINS_ROLE)
        domains = _read(found, lambda conn, layer: read_domain_layer(conn, layer, found.name,
                                                                     field))
    volume = declared.volume_request(request.settings, column=column, scope=scope,
                                     domains=domains)
    presence = volume.presence_m if column is None else _param_m(request, ANTHROPIC_PRESENCE)
    volume = replace(volume, min_thickness_m=_param_m(request, MIN_THICKNESS),
                     presence_m=presence)
    sources = _sources(request, volume, crs, vertical)
    grid = temporary = None
    if volume.difference_grid:
        grid = Path(request.workdir) / GRID_FILE
        temporary = grid.with_name(grid.name + ".tmp")
        check_path_length(temporary, obj=_OBJ)
    steps = volume_steps(volume, sources, budget_s=budget_s, difference_path=grid,
                         difference_temporary=temporary, band_rows=band_rows)
    last: Progress | None = None
    with closing(steps):
        for step in steps:
            last = step
            if isinstance(step.result, VolumeResult):
                break
            yield step
    assert last is not None and isinstance(last.result, VolumeResult)
    result: VolumeResult = last.result
    outputs: list[ReproducedOutput] = []
    if result.difference is not None and grid is not None:
        os.replace(result.difference.path, grid)
        outputs.append(ReproducedOutput(
            declared.FAMILIES_BY_CODE[declared.DIFFERENCE_GRID].role, GEOTIFF.id,
            {"main": grid}))
    if request.op_type == declared.VOLUME:
        outputs.append(_table(request, declared.VOLUMES, volume.name, result.rows, crs))
        figures = result.figures
    else:
        figures = difference_figures(result)
    yield Progress(last.phase, last.total, last.total, f"«{volume.name}» reproducida",
                   result=ReproducedResult(tuple(outputs), tuple(figures)))


def reproduce_tonnage(request: ReproduceRequest) -> Iterator[Progress]:
    """Reproduce ``res.tonnage`` (véase el módulo): un paso al leer lo congelado y el último,
    con su ``ReproducedResult``. ``TypeError`` o ``ValueError`` al llamar si ``request`` no es
    de ese tipo."""
    return _tonnage_steps(_check(request, (declared.TONNAGE,)))


def _tonnage_steps(request: ReproduceRequest) -> Iterator[Progress]:
    total = 2
    name = _name(request)
    crs, _vertical = request.references()
    rows = _read(request.input(declared.VOLUMES_ROLE), read_rows)
    column = _column(request)
    yield Progress("read", 1, total, f"Pesando «{name}»: la tabla de volúmenes leída…")
    values = {key: value for key, (value, _unit) in request.params.items()}
    outputs = tonnage_outputs(rows, column, values, name=name)
    table = _table(request, declared.TONNES, name, outputs.rows, crs)
    yield Progress("result", total, total, f"Toneladas de «{name}» reproducidas",
                   result=ReproducedResult((table,), outputs.figures))


def reproduce_stages(request: ReproduceRequest) -> Iterator[Progress]:
    """Reproduce ``res.stages`` (véase el módulo): un paso al leer las tablas congeladas y el
    último, con su ``ReproducedResult``. ``TypeError`` o ``ValueError`` al llamar si ``request``
    no es de ese tipo."""
    return _stages_steps(_check(request, (declared.STAGES,)))


def _stages_steps(request: ReproduceRequest) -> Iterator[Progress]:
    total = 2
    name = _name(request)
    moments, direct = request.settings.get("moments"), request.settings.get("direct")
    if not isinstance(moments, Sequence) or isinstance(moments, str) \
            or not isinstance(direct, str):
        raise ValueError(f"los ajustes de «{request.op_type}» llevan sus momentos y su directa")
    crs, _vertical = request.references()
    roles = [(declared.stage_role(position), moment)
             for position, moment in enumerate(moments, start=1)]
    tables = [StageTable(cubication, _read(request.input(role), read_rows))
              for role, cubication in (*roles, (declared.DIRECT_ROLE, direct))]
    yield Progress("read", 1, total, f"Comparando «{name}»: las tablas de volúmenes leídas…")
    result = stages(tables[:-1], tables[-1], name=name,
                    tolerance_pct=_param(request, STAGES_TOLERANCE, "%"))
    table = _table(request, declared.STAGE_TABLE, name, result.rows, crs)
    yield Progress("result", total, total, f"«{name}» reproducida",
                   result=ReproducedResult((table,), result.figures))


def reproduce_phases(request: ReproduceRequest) -> Iterator[Progress]:
    """Reproduce ``res.phases`` (véase el módulo; spec 022, T28; RF-022-25, RF-009-11): los pasos del cálculo (``Progress`` de ``phases_store.calculate_steps``) y, el último, con su
    ``ReproducedResult`` (las capas de fases, de vértices y, si hay hallazgos, de hallazgos, y las cifras). ``TypeError`` o ``ValueError`` al llamar si ``request`` no es de ese tipo; al avanzar, los
    mismos rechazos que la orden y ``ValueError`` si falta lo congelado que usó (una entrada, una regla) o no es lo que leyó la operación (los hashes de sus ajustes)."""
    return _phases_steps(_check(request, (declared.PHASES,)), STEP_BUDGET_S)


def _rules(request: ReproduceRequest, code: str) -> dict[str, float | None]:
    """Las reglas congeladas de la partición ``code`` (valor de cada una por su último segmento, en la unidad de su definición); ``None`` la que no tenía valor."""
    found: dict[str, float | None] = {}
    for param in PhaseParam:
        key = phase_key(code, param)
        value, unit = request.params.get(key, (None, ""))
        declared_unit = definition(key)
        found[param.value] = None if value is None else (float(value) if declared_unit is None else convert(float(value), unit or declared_unit.unit, declared_unit.unit))  # type: ignore[arg-type]
    return found


def _layer_output(request: ReproduceRequest, family: str, code: str, write: Callable[[Any, str], object], crs: CrsRef) -> ReproducedOutput:
    """La capa ``family`` de la partición ``code`` en un GeoPackage propio de la carpeta de trabajo, como salida reproducida con el papel de su familia: la misma que escribe «Crear»
    (``write``: ``reserves.phases_layer.write_*``)."""
    found = declared.FAMILIES_BY_CODE[family]
    table = declared.dataset_locator(family, code, "V01")
    path = Path(request.workdir) / f"{found.role}.gpkg"
    check_path_length(path, obj=_OBJ)
    with GpkgConnection.open_write(path, create=True) as gpkg, gpkg.transaction() as conn:
        create_base(conn, crs)
        write(conn, table)
    return ReproducedOutput(found.role, GPKG_LAYER.id, {"main": path}, {"layer": table})


def _phases_steps(request: ReproduceRequest, budget_s: float) -> Iterator[Progress]:
    crs, _vertical = request.references()
    settings = request.settings
    asked = phases_store.request_of_settings(settings)
    code = asked.code
    yield Progress("phases_read", 0, 100, f"Fases «{code}»: leyendo lo congelado…")
    marks = request.input(declared.PHASES_MARKS_ROLE if asked.mode == "rules" else declared.PHASES_DRAWN_ROLE)
    layer = _read(marks, read_features)
    if asked.enclosure_layer is not None:
        found = request.input(declared.PHASES_ENCLOSURE_ROLE)
        enclosure = phases_store.enclosure_of_layer(_read(found, read_features), name=found.name)
        source = asked.enclosure_layer
    else:
        shapes = request.input(declared.PHASES_LIMITS_ROLE)
        enclosure = phases_store.enclosure_of_shapes(_read(shapes, read_shapes), obj="Recinto congelado de las fases", value=code)
        source = declared.PHASES_LIMITS
    prepared = phases_store.frozen_phases(settings, layer=layer, layer_name=marks.name, enclosure=enclosure, enclosure_source=source, rules=_rules(request, code), crs_epsg=crs.epsg)
    calculation = None
    for step in phases_store.calculate_steps(prepared, budget_s=budget_s):
        if isinstance(step.result, phases_store.PhasesCalculation):
            calculation = step.result
        else:
            yield step
    assert calculation is not None and calculation.partition is not None  # inalcanzable: lo que se creó era creable
    title = str(settings.get("name") or code)
    label = f"«{title}» V01"
    reported = calculation.simplified or asked.mode == "repair"
    phase_rows = phases_layer.phase_layer_rows(calculation.partition, gains=reported)
    outputs = [_layer_output(request, declared.PHASE_LAYER, code, lambda conn, table: phases_layer.write_phase_layer(conn, table, phase_rows, srs_id=crs.epsg, label=label), crs),
               _layer_output(request, declared.PHASE_VERTICES, code, lambda conn, table: phases_layer.write_vertex_layer(conn, table, calculation.rows, srs_id=crs.epsg, label=label), crs)]
    if calculation.findings:
        finding_rows = phases_layer.finding_layer_rows(calculation.findings)
        outputs.append(_layer_output(request, declared.PHASE_FINDINGS, code, lambda conn, table: phases_layer.write_finding_layer(conn, table, finding_rows, srs_id=crs.epsg, label=label), crs))
    yield Progress("phases_done", 100, 100, f"Fases «{title}» reproducidas", result=ReproducedResult(tuple(outputs), phases_store.phase_figures(calculation)))


def reproduce_advances(request: ReproduceRequest) -> Iterator[Progress]:
    """Reproduce ``res.advances`` (véase el módulo; spec 022, T32; RF-022-25, RF-009-11): los pasos del cálculo (``Progress`` de ``advance_run.advance_calculate_steps``) y, el último, con su
    ``ReproducedResult`` (las ocho rejillas, las capas de contornos, propuesta y hallazgos, la tabla y las cifras). ``TypeError`` o ``ValueError`` al llamar si ``request`` no es de ese tipo; al
    avanzar, los mismos rechazos que la orden y ``ValueError`` si falta lo congelado que usó (una entrada, un parámetro) o no es lo que leyó la operación (los hashes de sus ajustes)."""
    return _advances_steps(_check(request, (declared.ADVANCES,)), STEP_BUDGET_S)


def _advances_steps(request: ReproduceRequest, budget_s: float) -> Iterator[Progress]:
    crs, vertical = request.references()
    settings = request.settings
    code = str(settings.get("code"))
    title = str(settings.get("name") or code)
    yield Progress("advances_read", 0, 100, f"Avances «{title}»: leyendo lo congelado…")
    work = advance_frozen.frozen_advances_units(request, crs=crs, vertical=vertical)
    ticks = 0
    while True:
        try:
            next(work)
        except StopIteration as stop:
            prepared = stop.value
            break
        ticks += 1
        yield Progress("advances_read", min(ticks, 9), 100, f"Avances «{title}»: leyendo lo congelado…")
    folder = Path(request.workdir) / "avances"
    check_path_length(folder / "adv_excavation_a1.tif.tmp", obj=_OBJ)
    calculation: AdvanceCalculation | None = None
    for step in advance_calculate_steps(prepared, budget_s=budget_s, directory=folder, with_tonnage=False):
        if isinstance(step.result, AdvanceCalculation):
            calculation = step.result
        else:
            yield Progress(step.phase, 10 + step.done * 85 // max(step.total, 1), 100, step.message)
    assert calculation is not None and calculation.creatable and calculation.outcome is not None and calculation.calibration is not None  # inalcanzable: lo que se creó era creable
    outcome = calculation.outcome
    label = f"«{title}» V01"
    srs = crs.epsg
    contours = advance_layer.contour_rows(prepared.job, calculation.calibration, outcome)
    outputs = [_layer_output(request, declared.ADVANCE_CONTOURS, code, lambda conn, table: advance_layer.write_contour_layer(conn, table, contours, srs_id=srs, label=label), crs),
               _layer_output(request, declared.ADVANCE_PROPOSAL, code, lambda conn, table: advance_layer.write_proposal_layer(conn, table, advance_layer.proposal_rows(contours), srs_id=srs, label=label), crs)]
    kept = written_findings(calculation)
    if kept:
        findings = advance_layer.finding_rows(kept)
        outputs.append(_layer_output(request, declared.ADVANCE_FINDINGS, code, lambda conn, table: advance_layer.write_finding_layer(conn, table, findings, srs_id=srs, label=label), crs))
    ramps = advance_layer.ramp_rows(prepared.job, calculation.calibration)
    if ramps:  # spec 032, T32
        outputs.append(_layer_output(request, declared.ADVANCE_RAMPS, code, lambda conn, table: advance_layer.write_ramp_layer(conn, table, ramps, srs_id=srs, label=label), crs))
    outputs.append(_advance_table_output(request, code, advance_table_rows(calculation), crs))
    for grid in outcome.grids:
        family = declared.ADVANCE_EXCAVATION if grid.role == "excavation" else declared.ADVANCE_SURFACE
        outputs.append(ReproducedOutput(declared.FAMILIES_BY_CODE[family].role, GEOTIFF.id, {"main": grid.path}))
    yield Progress("advances_done", 100, 100, f"Avances «{title}» reproducidos", result=ReproducedResult(tuple(outputs), plan_figures(calculation)))


def _advance_table_output(request: ReproduceRequest, code: str, rows: Sequence[Any], crs: CrsRef, family: str = declared.ADVANCE_TABLE) -> ReproducedOutput:
    """La tabla ``res_adv_`` del plan ``code`` (con ``family`` ``atn``, ``res_atn_``, la de las toneladas) en un GeoPackage propio de la carpeta de trabajo, como salida reproducida con el papel de su familia: la
    misma que escribe «Crear» (o la operación de las toneladas)."""
    found = declared.FAMILIES_BY_CODE[family]
    table = declared.dataset_locator(family, code, "V01")
    path = Path(request.workdir) / f"{found.role}.gpkg"
    check_path_length(path, obj=_OBJ)
    columns = tuple(column_def(column.sql, column.name) for column in ADVANCE_COLUMNS)
    with GpkgConnection.open_write(path, create=True) as gpkg, gpkg.transaction() as conn:
        create_base(conn, crs)
        create_attribute_table(conn, table, columns, f"{found.label} «{code}»", f"{found.label} «{code}», reproducida por Geoblender")
        set_column_titles(conn, table, {column.name: column.title for column in ADVANCE_COLUMNS})
        insert_rows(conn, table, ADVANCE_COLUMN_NAMES, [row.values() for row in rows])
    return ReproducedOutput(found.role, GPKG_LAYER.id, {"main": path}, {"layer": table})


def reproduce_advance_tonnage(request: ReproduceRequest) -> Iterator[Progress]:
    """Reproduce ``res.advance_tonnage`` (véase el módulo; spec 022, T33; RF-022-25, RF-009-11): los pasos del cálculo (``Progress`` de ``advance_tonnage_op.frozen_tonnage_steps``) y, el último, con su
    ``ReproducedResult`` (la tabla ``res_atn_`` y las cifras). ``TypeError`` o ``ValueError`` al llamar si ``request`` no es de ese tipo o sus ajustes no llevan el código del plan; al avanzar, los mismos
    rechazos que la operación y ``ValueError`` si falta lo congelado que usó (una entrada, un parámetro)."""
    checked = _check(request, (declared.ADVANCE_TONNAGE,))
    advance_tonnage_op.settings_of(checked.settings)
    return _advance_tonnage_steps(checked)


def _advance_tonnage_steps(request: ReproduceRequest) -> Iterator[Progress]:
    crs, vertical = request.references()
    code, name = advance_tonnage_op.settings_of(request.settings)
    result = None
    for step in advance_tonnage_op.frozen_tonnage_steps(request, crs=crs, vertical=vertical):
        if isinstance(step.result, AdvanceTonnage):
            result = step.result
        else:
            yield step
    assert result is not None  # inalcanzable: el último paso lleva el cálculo
    table = _advance_table_output(request, code, result.rows(), crs, declared.ADVANCE_TONNAGE_TABLE)
    yield Progress("advance_tonnage", 100, 100, f"Toneladas de los avances «{name}» reproducidas", result=ReproducedResult((table,), advance_tonnage_op.tonnage_figures(result, code)))


def _without_behavior(request: object, op_type: str) -> Iterator[Progress]:
    """La reproducción de un tipo **sin comportamiento** (:data:`~.provenance.WITHOUT_BEHAVIOR`; spec 031, T02): comprueba la petición (``TypeError`` si no es una ``ReproduceRequest``,
    ``ValueError`` si es de otro tipo) y dice que aún no se reproduce (``NotImplementedError``; ``core.versions.reproduce`` lo lleva al informe como «no reproducible», sin escribir nada). Hoy no hay ninguno."""
    _check(request, (op_type,))
    raise declared.not_yet(op_type, "reproducir")


def reproduce_balance(request: ReproduceRequest) -> Iterator[Progress]:
    """Reproduce ``res.balance`` (spec 031, T22; RF-031-13, RF-031-19, RF-009-11): con las tablas del plan, la cubicación o el plan de avances de cada periodo, la columna, **la curva de cada destino por su
    papel** y los K, ajustes y prioridades congelados, **sin el proyecto**, el mismo cálculo que la operación (``balance_store.frozen_job`` sobre el mismo ``BalanceJob`` y ``calculate_steps``); sus pasos y, el
    último, el ``ReproducedResult`` con la tabla ``res_bal_<código>`` (con el papel con que la anotó la operación) y sus cifras ``res.bal_*``. ``TypeError`` o ``ValueError`` al llamar si ``request`` no es de ese
    tipo o sus ajustes no llevan el código del plan; al avanzar, ``ValueError`` si falta lo congelado que usó o no es lo que leyó la operación (los hashes de sus ajustes)."""
    checked = _check(request, (declared.BALANCE,))
    balance_store.settings_of(checked.settings)
    return _balance_steps(checked)


def _balance_steps(request: ReproduceRequest) -> Iterator[Progress]:
    crs, _vertical = request.references()
    code, name = balance_store.settings_of(request.settings)
    outcome = None
    for step in balance_store.frozen_steps(request):
        if isinstance(step.result, balance_store.BalanceOutcome):
            outcome = step.result
        else:
            yield step
    assert outcome is not None  # inalcanzable: el último paso lleva el cálculo
    table = _balance_table_output(request, code, outcome.rows, crs)
    yield Progress("balance", 100, 100, f"Balance «{name}» reproducido", result=ReproducedResult((table,), outcome.figures))


def _balance_table_output(request: ReproduceRequest, code: str, rows: Sequence[Any], crs: CrsRef) -> ReproducedOutput:
    """La tabla ``res_bal_`` del balance ``code`` en un GeoPackage propio de la carpeta de trabajo, como salida reproducida con el papel de su familia: la misma que escribe «Crear» (o el recálculo)."""
    found = declared.FAMILIES_BY_CODE[declared.BALANCE_TABLE]
    table = declared.dataset_locator(declared.BALANCE_TABLE, code, "V01")
    path = Path(request.workdir) / f"{found.role}.gpkg"
    check_path_length(path, obj=_OBJ)
    columns = tuple(column_def(column.sql, column.name) for column in balance_store.BALANCE_COLUMNS)
    with GpkgConnection.open_write(path, create=True) as gpkg, gpkg.transaction() as conn:
        create_base(conn, crs)
        create_attribute_table(conn, table, columns, f"{found.label} «{code}»", f"{found.label} «{code}», reproducida por Geoblender")
        set_column_titles(conn, table, dict(balance_store.BALANCE_TITLES))
        insert_rows(conn, table, balance_store.BALANCE_COLUMN_NAMES, [row.values() for row in rows])
    return ReproducedOutput(found.role, GPKG_LAYER.id, {"main": path}, {"layer": table})


REPRODUCE: Mapping[str, ReproduceFunction] = MappingProxyType({
    declared.VOLUME: reproduce_volume,
    declared.TONNAGE: reproduce_tonnage,
    declared.DIFFERENCE: reproduce_volume,
    declared.STAGES: reproduce_stages,
    declared.PHASES: reproduce_phases,
    declared.ADVANCES: reproduce_advances,
    declared.ADVANCE_TONNAGE: reproduce_advance_tonnage,
    declared.BALANCE: reproduce_balance,
})
"""La función de reproducir de cada tipo de ``res`` que se repite: las que registra
``bl/ops/res.py`` con ``reserves.provenance.operation_defs``."""
