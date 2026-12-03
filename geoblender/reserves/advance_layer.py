# SPDX-License-Identifier: GPL-3.0-or-later
"""Las capas y las filas de un plan de avances en el GeoPackage del proyecto (spec 022, T31; HU-022-2; RF-022-14, RF-022-15 y RF-022-26; plan 022 §5.2.3; P-10; ADR-0034).

Lo que escribe «Crear» (:mod:`reserves.advance_create`) como salidas de ``res.advances`` y lo que QGIS abre, georreferenciado en el CRS del proyecto. Cada escritura reescribe la tabla **entera** y en
el orden en que llegan las filas (los ``fid`` desde 1), de modo que las mismas filas dan los mismos bytes y el mismo hash de contenido; no confirma la transacción. Lo que toca el GeoPackage va por
``core.gpkg``. Datos puros de Python con numpy (nivel 9).

**El contorno de un avance** (RF-022-14, RF-022-26): el **borde en planta de la excavación** del frente en ese periodo. Para cada frente con algo que calibrar y cada periodo, las celdas de su
dominio donde la excavación acumulada del avance (``E[k]``) queda por debajo de la partida más de ``min_thickness_m`` (:func:`contour_rows`; **la excavación combinada que se cubicó y se guardó como
``res_exc_``**, no otra), vectorizadas con el contorno de las celdas (:func:`mask_polygons`: aristas orientadas entre una celda dentro y otra fuera, encadenadas por ``gis.polygons.chain`` y agrupadas
con sus huecos por ``reserves.phases_vector.group_rings``; los vértices que están en una recta se quitan). Es **acumulado** (lo excavado desde la partida hasta el fin del periodo), como el
:class:`~reserves.plan_model.FixedAdvance` que lo recoge.

- ``res_pad_<plan>_<vNN>`` (:func:`write_contour_layer`; ``MULTILINESTRING``: los anillos de cada contorno cerrados; **no editable**): una entidad por frente y periodo con el código y el nombre del frente y del periodo, sus fechas
  de inicio y de fin (``AAAA-MM-DD``), los años, la posición del frente (m), lo alcanzado y el objetivo (en la magnitud del plan), la diferencia (%) y si está fijado.
- ``res_apx_<plan>_<vNN>`` (:func:`write_proposal_layer`; ``MULTIPOLYGON``; **editable a mano en QGIS desde que se crea**, P-10): **la capa propuesta**, un polígono del área avanzada (con sus huecos) por
  frente y periodo, con los campos ``frente`` y ``periodo`` (:data:`~reserves.advance_store.CONTOUR_FRONT_FIELD` y ``CONTOUR_PERIOD_FIELD``: **el contrato que lee** ``advance_store.prepare_advances``
  como contornos fijados, con el código), el nombre de ambos, la fecha de fin y una ``nota`` libre. Una tabla de proyecto normal: el cambio de su geometría la deja obsoleta (y lo que la consume) por el grafo
  de la 008.
- ``res_afn_<plan>_<vNN>`` (:func:`write_finding_layer`; ``POINT`` en el lugar del hallazgo, sin geometría si no tiene lugar; solo si los hay): los hallazgos con su avance, su frente, su área, su longitud, su
  volumen, la diferencia máxima y su texto en español (también los de las rampas por guía de cada avance: spec 032, T32).
- ``res_arl_<plan>_<vNN>`` (:func:`write_ramp_layer`; ``LINESTRING`` **con Z**; solo si el plan tiene rampas por guía; spec 032, T32, RF-032-23): de cada rampa por guía de cada avance (:func:`ramp_rows`), su
  eje, el anillo de su banda y sus revueltas y sus rellanos (``design.pit_guide_front.ramp_lines``: los tipos y el orden de ``des_pit_<vNN>`` de las cortas), con el frente, el periodo, la rampa, el banco en que
  empieza, el tipo, el orden, la cota de una línea llana y la longitud; QGIS la pinta por tipo con los colores y los nombres de las capas de cortas (``reserves.plan_styles``).

**El GeoTIFF de un avance, a petición** (spec 022, T35; RF-022-26, RF-006-24; D-29 de la 011; :func:`export_advance_surface_steps`, :func:`export_advance_surface`): el MDT de un avance (``res_mdt_``) o, si se
pide, su excavación (``res_exc_``), la rejilla registrada (Float64 con NaN) como GeoTIFF del perfil ``deliverable`` de la 006 (Float32, −9999; o ``project``, Float64 exacta) con el CRS y la referencia vertical
del proyecto y sus metadatos (:func:`export_metadata`). **No es una operación**: se escribe desde lo registrado, también con el proyecto en solo lectura (con el destino fuera de él) y desde una versión que ya
no se edita, y no modifica nada del proyecto; el destino lo guarda ``reserves.export.check_target`` (la extensión, ``exports/`` dentro del proyecto, ni sobre una entrada ni en una carpeta de solo lectura, y
nunca sobre un fichero que existe sin ``overwrite``); por pasos (la lectura y una tesela cada uno), y cerrarlos a mitad no deja ni el destino ni su temporal.

Las filas de ``res_adv_`` que añade este módulo a las de la 011 y las áreas (T22, T23) son las de los pasos de la composición del MDT de cada avance (:func:`mdt_rows`: «con cada paso anotado», RF-022-15).
"""

from __future__ import annotations

import datetime
import sqlite3
import sys
from collections.abc import Generator, Iterable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ..core.datasets import registry as dataset_registry
from ..core.gpkg.base import ColumnDef, create_feature_table, set_column_titles
from ..core.gpkg.wkb import decode_geometry, encode_geometry
from ..core.paths import ReadOnlyDirs
from ..core.versions import read as versions_read
from ..core.versions.model import VersionError
from ..gis.geotiff.reader import read_geotiff
from ..gis.geotiff.writer import write_steps
from ..gis.polygons import chain
from ..gis.ports import WriteProfile
from ..gis.raster import Raster
from ..gis.store import project_references
from . import provenance as declared
from .advance_figures import ALL_FRONTS, AdvanceRow
from .export import DIFFERENCE_SUFFIXES, ExportProject, check_target
from .messages import ResError
from .phases_vector import group_rings
from .plan_model import AdvanceFinding, AdvanceJob, AdvanceOutcome
from .table import Row

__all__ = [
    "CONTOUR_COLUMNS",
    "FINDING_COLUMNS",
    "MDT_QUANTITIES",
    "PROPOSAL_COLUMNS",
    "RAMP_COLUMNS",
    "GRID_KINDS",
    "ContourRow",
    "FindingRow",
    "RampRow",
    "contour_row",
    "contour_rows",
    "export_advance_surface",
    "export_advance_surface_steps",
    "export_metadata",
    "finding_rows",
    "mask_polygons",
    "mdt_rows",
    "proposal_rows",
    "read_contour_layer",
    "read_finding_layer",
    "read_ramp_layer",
    "ramp_rows",
    "write_contour_layer",
    "write_finding_layer",
    "write_proposal_layer",
    "write_ramp_layer",
]

CONTOUR_COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("front", "TEXT", True), ColumnDef("front_name", "TEXT", True, "''"), ColumnDef("period", "TEXT", True), ColumnDef("period_name", "TEXT", True, "''"),
    ColumnDef("start_date", "TEXT", True), ColumnDef("end_date", "TEXT", True), ColumnDef("years", "DOUBLE", True), ColumnDef("position_m", "DOUBLE", True), ColumnDef("reached", "DOUBLE", True),
    ColumnDef("target", "DOUBLE", True), ColumnDef("diff_pct", "DOUBLE", True), ColumnDef("magnitude", "TEXT", True), ColumnDef("fixed", "INTEGER", True))
"""Las columnas de ``res_pad_`` además de ``fid`` y ``geom``: el código y el nombre del frente y del periodo, sus fechas, los años, la posición, lo alcanzado y el objetivo, la diferencia (%), la magnitud (``t`` o
``m3``) y si está fijado."""
PROPOSAL_COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("frente", "TEXT", True), ColumnDef("periodo", "TEXT", True), ColumnDef("front_name", "TEXT", True, "''"), ColumnDef("period_name", "TEXT", True, "''"),
    ColumnDef("end_date", "TEXT", True), ColumnDef("nota", "TEXT", False))
"""Las columnas de ``res_apx_`` además de ``fid`` y ``geom``: ``frente`` y ``periodo`` (el código de cada uno: lo que lee la preparación de los avances como contorno fijado), sus nombres, la fecha de fin
y una ``nota`` libre que la persona puede editar."""
FINDING_COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("code", "TEXT", True), ColumnDef("severity", "TEXT", True), ColumnDef("advance", "TEXT", True, "''"), ColumnDef("front", "TEXT", True, "''"), ColumnDef("area_m2", "DOUBLE", False),
    ColumnDef("length_m", "DOUBLE", False), ColumnDef("volume_m3", "DOUBLE", False), ColumnDef("max_diff_m", "DOUBLE", False), ColumnDef("text", "TEXT", True))
"""Las columnas de ``res_afn_`` además de ``fid`` y ``geom``."""
RAMP_COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("front", "TEXT", True), ColumnDef("front_name", "TEXT", True, "''"), ColumnDef("period", "TEXT", True), ColumnDef("period_name", "TEXT", True, "''"),
    ColumnDef("ramp", "TEXT", True), ColumnDef("ramp_name", "TEXT", True, "''"), ColumnDef("bench", "INTEGER", True), ColumnDef("kind", "TEXT", True), ColumnDef("ordinal", "INTEGER", True),
    ColumnDef("z_m", "DOUBLE", False), ColumnDef("length_m", "DOUBLE", True))
"""Las columnas de ``res_arl_`` además de ``fid`` y ``geom`` (spec 032, T32): el código y el nombre del frente, del periodo y de la rampa, el banco en que empieza la rampa, el tipo de línea (``kind``: los de las
capas de cortas, ``ramp``, ``band``, ``switchback`` o ``landing``), su orden en el plan (desde 1), su cota (la de una línea llana; vacía si sube) y su longitud en planta (m)."""
_TITLES = {
    "pad": {"front": "Frente", "front_name": "Nombre del frente", "period": "Periodo", "period_name": "Nombre del periodo", "start_date": "Inicio", "end_date": "Fin", "years": "Años",
            "position_m": "Posición (m)", "reached": "Alcanzado", "target": "Objetivo", "diff_pct": "Diferencia (%)", "magnitude": "Magnitud", "fixed": "Fijado"},
    "apx": {"frente": "Frente", "periodo": "Periodo", "front_name": "Nombre del frente", "period_name": "Nombre del periodo", "end_date": "Fin", "nota": "Nota"},
    "afn": {"code": "Código", "severity": "Gravedad", "advance": "Avance", "front": "Frente", "area_m2": "Área (m²)", "length_m": "Longitud (m)", "volume_m3": "Volumen (m³)",
            "max_diff_m": "Diferencia máxima (m)", "text": "Texto"},
    "arl": {"front": "Frente", "front_name": "Nombre del frente", "period": "Periodo", "period_name": "Nombre del periodo", "ramp": "Rampa", "ramp_name": "Nombre de la rampa", "bench": "Banco",
            "kind": "Tipo", "ordinal": "Orden", "z_m": "Cota (m)", "length_m": "Longitud (m)"},
}
_IDENTIFIERS = {"pad": "Contornos de los avances", "apx": "Área avanzada propuesta", "afn": "Hallazgos de los avances", "arl": "Rampas por guía de los avances"}
_DESCRIPTIONS = {
    "pad": "Contornos de los avances por frente y periodo, de Geoblender: una salida de la operación de los avances, no editable a mano",
    "apx": "Área avanzada de cada avance propuesta por Geoblender: editable a mano en QGIS (el cambio de su geometría deja obsoletos los avances que la usan como contorno fijado)",
    "afn": "Hallazgos de los avances, de Geoblender: una salida de la operación de los avances, no editable a mano",
    "arl": "Ejes, bandas, revueltas y rellanos de las rampas por guía de los avances, de Geoblender: una salida de la operación de los avances, no editable a mano",
}
MDT_QUANTITIES: Mapping[str, tuple[str, str]] = {
    **{f"mdt_{step}_area_m2": (step, "m2") for step in ("start", "excavation", "fill", "dump", "restoration")},
    **{f"mdt_{step}_volume_m3": (step, "m3") for step in ("start", "excavation", "fill", "dump", "restoration")},
    "mdt_net_m3": ("net", "m3"),
}
"""Los datos de las filas de ``res_adv_`` que anotan cada paso de la composición del MDT de un avance (RF-022-15): para cada paso de ``plan_model.MDT_STEPS``, el área que toca (m²) y el volumen que mueve (m³,
con signo: la excavación quita, el relleno y la restauración ponen) y, al final, el neto del MDT respecto de la partida (m³). Solo filas de la tabla: la cifra del neto es ``res.advance_net_m3``."""


# --- Las filas ---------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class ContourRow:
    """El contorno de un frente (``front``, ``front_name``) en un periodo (``period``, ``period_name``): sus fechas, los ``years``, la ``position_m``, lo ``reached`` y el ``target`` (en la ``magnitude``),
    la diferencia (``diff_pct``), si está ``fixed`` y sus ``polygons`` (cada uno, sus anillos **cerrados**: el exterior antihorario y los huecos horarios; float64 absolutos)."""

    front: str
    front_name: str
    period: str
    period_name: str
    start_date: datetime.date
    end_date: datetime.date
    years: float
    position_m: float
    reached: float
    target: float
    diff_pct: float
    magnitude: str
    fixed: bool
    polygons: tuple[tuple[np.ndarray, ...], ...]

    def values(self) -> tuple[Any, ...]:
        """Los valores de las columnas de :data:`CONTOUR_COLUMNS`, en su orden."""
        return (self.front, self.front_name, self.period, self.period_name, self.start_date.isoformat(), self.end_date.isoformat(), self.years, self.position_m, self.reached, self.target,
                self.diff_pct, self.magnitude, int(self.fixed))

    def proposal_values(self) -> tuple[Any, ...]:
        """Los valores de las columnas de :data:`PROPOSAL_COLUMNS` (la ``nota``, vacía)."""
        return (self.front, self.period, self.front_name, self.period_name, self.end_date.isoformat(), None)

    @property
    def lines(self) -> tuple[np.ndarray, ...]:
        """Los anillos de todos sus polígonos como líneas cerradas."""
        return tuple(ring for rings in self.polygons for ring in rings)


@dataclass(frozen=True, slots=True)
class FindingRow:
    """Un hallazgo de ``res_afn_``: su ``code``, su ``severity``, el ``advance`` (periodo; ``""`` si no es de uno), el ``front`` (``""`` si ninguno), lo que tenga de ``area_m2``, ``length_m``,
    ``volume_m3`` y ``max_diff_m``, su ``text`` en español y su ``place`` (``(x, y)`` absolutos; ``None``: la fila se guarda sin geometría)."""

    code: str
    severity: str
    advance: str
    front: str
    area_m2: float | None
    length_m: float | None
    volume_m3: float | None
    max_diff_m: float | None
    text: str
    place: tuple[float, float] | None

    def values(self) -> tuple[Any, ...]:
        """Los valores de las columnas de :data:`FINDING_COLUMNS`, en su orden."""
        return (self.code, self.severity, self.advance, self.front, self.area_m2, self.length_m, self.volume_m3, self.max_diff_m, self.text)


@dataclass(frozen=True, slots=True, eq=False)
class RampRow:
    """Una línea de una rampa por guía de un avance en ``res_arl_`` (spec 032, T32): el código y el nombre de su ``front``, de su ``period`` y de su ``ramp``, el ``bench`` en que empieza la rampa, su ``kind``
    (``ramp``, ``band``, ``switchback`` o ``landing``), su ``ordinal`` en el plan (desde 1), su cota (``z_m``: ``None`` si sube), su longitud en planta y sus ``points`` ``(n, 3)`` absolutos con la cota
    de la rasante en la Z (``closed``: un anillo sin repetir el primer vértice, que se cierra al escribirlo)."""

    front: str
    front_name: str
    period: str
    period_name: str
    ramp: str
    ramp_name: str
    bench: int
    kind: str
    ordinal: int
    z_m: float | None
    length_m: float
    points: np.ndarray
    closed: bool = False

    def values(self) -> tuple[Any, ...]:
        """Los valores de las columnas de :data:`RAMP_COLUMNS`, en su orden."""
        return (self.front, self.front_name, self.period, self.period_name, self.ramp, self.ramp_name, self.bench, self.kind, self.ordinal, self.z_m, self.length_m)


# --- Del plano de celdas a polígonos -----------------------------------------------------------------------------------------------------


def _without_collinear(ring: np.ndarray) -> np.ndarray:
    """El anillo ``ring`` (abierto) sin los vértices que están en una recta entre sus vecinos (las aristas de las celdas son horizontales o verticales: el producto vectorial es exactamente 0)."""
    before = np.roll(ring, 1, axis=0)
    after = np.roll(ring, -1, axis=0)
    cross = (ring[:, 0] - before[:, 0]) * (after[:, 1] - ring[:, 1]) - (ring[:, 1] - before[:, 1]) * (after[:, 0] - ring[:, 0])
    kept = ring[cross != 0.0]
    return np.ascontiguousarray(kept if len(kept) >= 3 else ring)


def mask_polygons(mask: np.ndarray, *, west: float, north: float, dx: float, dy: float, row0: int = 0, col0: int = 0) -> list[tuple[np.ndarray, ...]]:
    """Los polígonos de las celdas verdaderas de ``mask`` (una ventana cuya esquina noroeste es la celda ``(row0, col0)`` de la rejilla de oeste ``west``, norte ``north`` y celdas de ``dx`` × ``dy``):
    ``(exterior, *huecos)`` abiertos, con el exterior antihorario y los huecos horarios, en coordenadas absolutas float64 (los nudos se calculan de su índice con la misma expresión, así que dos aristas
    que se tocan comparten los mismos bits). Las celdas que solo se tocan en una esquina quedan en polígonos separados; los vértices en recta se quitan. Una máscara vacía da ninguno."""
    found = np.asarray(mask, dtype=bool)
    if found.ndim != 2:
        raise ValueError(f"la máscara es de dos dimensiones, no {found.shape}")
    if not found.any():
        return []
    padded = np.pad(found, 1, constant_values=False)
    centre = padded[1:-1, 1:-1]
    bottom = centre & ~padded[2:, 1:-1]
    top = centre & ~padded[:-2, 1:-1]
    left = centre & ~padded[1:-1, :-2]
    right = centre & ~padded[1:-1, 2:]
    pieces: list[np.ndarray] = []
    # cada arista como (fila, columna) de su nudo de salida y de su nudo de llegada: el interior queda a su izquierda (antihorario)
    for edge, (di0, dj0, di1, dj1) in ((bottom, (1, 0, 1, 1)), (right, (1, 1, 0, 1)), (top, (0, 1, 0, 0)), (left, (0, 0, 1, 0))):
        rows, cols = np.nonzero(edge)
        if rows.size:
            pieces.append(np.stack([np.stack([rows + di0, cols + dj0], axis=1), np.stack([rows + di1, cols + dj1], axis=1)], axis=1))
    nodes = np.concatenate(pieces)  # (n, 2 extremos, 2 índices)
    x = west + (col0 + nodes[:, :, 1]) * dx
    y = north - (row0 + nodes[:, :, 0]) * dy
    edges = np.stack([x, y], axis=2).astype(np.float64)
    simple = [_without_collinear(ring) for ring in chain(edges)]
    return [tuple(group) for group in group_rings(simple)]


def _closed(ring: np.ndarray) -> np.ndarray:
    points = np.ascontiguousarray(np.asarray(ring, dtype=np.float64)[:, :2])
    return np.vstack([points, points[:1]])


def contour_row(job: AdvanceJob, calibration: Any, outcome: AdvanceOutcome, coordinate: Any, index: int) -> ContourRow | None:
    """El contorno del frente de ``coordinate`` (``calibration.coordinates``) en el periodo que ocupa el lugar ``index`` del plan (spec 022, T38: la vista previa lo pide de uno en uno para trocear el trabajo):
    el borde en planta de lo excavado en él, con sus fechas, la posición, lo alcanzado y el objetivo; ``None`` si no hay celda excavada. Solo lee; :func:`contour_rows` lo repite para cada uno."""
    plan = job.plan
    window_rows, window_cols = calibration.window
    front = plan.front(coordinate.front)
    rows, cols = coordinate.window
    if rows.start < window_rows.start or rows.stop > window_rows.stop or cols.start < window_cols.start or cols.stop > window_cols.stop:
        raise ValueError(f"la ventana del frente «{front.code}» no cabe en la de la calibración")
    start = np.asarray(job.start)[rows, cols]
    top, left = rows.start - window_rows.start, cols.start - window_cols.start
    period = plan.periods[index]
    dug = np.asarray(calibration.excavations[index])[top:top + (rows.stop - rows.start), left:left + (cols.stop - cols.start)]
    with np.errstate(invalid="ignore"):
        mask = coordinate.domain & ((start - dug) > job.min_thickness_m)
    polygons = mask_polygons(mask, west=job.grid.west, north=job.grid.north, dx=job.grid.dx, dy=job.grid.dy, row0=rows.start, col0=cols.start)
    if not polygons:
        return None
    result = outcome.result(front.code, period.code)
    when = {item.period: item for item in outcome.dates}[period.code]
    return ContourRow(front.code, front.shown, period.code, period.shown, when.start, when.end, when.years, result.position_m, result.reached, result.target, result.diff_pct,
                      outcome.magnitude, result.fixed, tuple(tuple(_closed(ring) for ring in rings) for rings in polygons))


def contour_rows(job: AdvanceJob, calibration: Any, outcome: AdvanceOutcome) -> tuple[ContourRow, ...]:
    """Los contornos de ``calibration`` (``PlanCalibration``) con su ``outcome``: para cada frente con algo que calibrar (en el orden del plan) y cada periodo (en su orden) el borde en planta de lo excavado
    (véase el módulo), con las fechas, la posición, lo alcanzado y el objetivo del frente. Un frente y un periodo sin celda excavada no dan fila. Solo lee."""
    if calibration.window is None:
        return ()
    found: list[ContourRow] = []
    for coordinate in calibration.coordinates:
        for index in range(len(job.plan.periods)):
            row = contour_row(job, calibration, outcome, coordinate, index)
            if row is not None:
                found.append(row)
    return tuple(found)


def proposal_rows(contours: Iterable[ContourRow]) -> tuple[ContourRow, ...]:
    """Las filas de la capa propuesta: los mismos contornos (el área avanzada de cada frente y periodo)."""
    return tuple(contours)


def finding_rows(findings: Iterable[AdvanceFinding]) -> tuple[FindingRow, ...]:
    """Las filas de ``res_afn_`` de ``findings``, en su orden, con su texto en español."""
    return tuple(FindingRow(item.code, item.severity, item.period, item.front, item.area_m2, item.length_m, item.volume_m3, item.max_diff_m, item.text("es"), item.place) for item in findings)


def ramp_rows(job: AdvanceJob, calibration: Any) -> tuple[RampRow, ...]:
    """Las filas de ``res_arl_`` de las rampas por guía de ``calibration`` (``PlanCalibration.ramps``, en el orden de los periodos y los frentes; spec 032, T32): de cada una, su eje y, tras él, el anillo
    de su banda y sus revueltas y sus rellanos (``design.pit_guide_front.ramp_lines``), con los nombres del plan de ``job``. Ninguna sin rampas. Solo lee."""
    ramps = tuple(getattr(calibration, "ramps", ()))
    if not ramps:
        return ()
    from ..design.pit_guide_front import ramp_lines  # solo con rampas por guía: el plan sin ellas no carga la cadena de la 032

    plan = job.plan
    periods = {period.code: period.shown for period in plan.periods}
    found: list[RampRow] = []
    for item in ramps:
        front = plan.front(item.front)
        guided = item.ramp
        for line in ramp_lines(guided):
            found.append(RampRow(front.code, front.shown, item.period, periods[item.period], guided.code, guided.name, int(guided.path.bench), line.kind, len(found) + 1, line.z_m,
                                 line.length_m, np.asarray(line.points, dtype=np.float64), line.closed))
    return tuple(found)


def mdt_rows(steps: Iterable[Any], net_m3: float, period: str) -> tuple[AdvanceRow, ...]:
    """Las filas de ``res_adv_`` de los pasos de la composición del MDT del avance ``period`` (``steps``: ``MdtStep`` de ese periodo, en su orden) y de su neto ``net_m3``: el área y el volumen de cada
    paso (:data:`MDT_QUANTITIES`) y el neto, todo del conjunto (dominio «*», frente ``*``; el paso, en la nota)."""
    found: list[AdvanceRow] = []
    for item in steps:
        found.append(AdvanceRow(period, ALL_FRONTS, Row("*", None, None, None, None, f"mdt_{item.step}_area_m2", item.area_m2, "m2", note=item.step)))
        found.append(AdvanceRow(period, ALL_FRONTS, Row("*", None, None, None, None, f"mdt_{item.step}_volume_m3", item.volume_m3, "m3", note=item.step)))
    found.append(AdvanceRow(period, ALL_FRONTS, Row("*", None, None, None, None, "mdt_net_m3", net_m3, "m3", note="net")))
    return tuple(found)


# --- Escribir ---------------------------------------------------------------------------------------------------------------------------


def _exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


def _create(conn: sqlite3.Connection, table: str, family: str, geometry: str, srs_id: int, columns: tuple[ColumnDef, ...], label: str, *, has_z: bool = False) -> None:
    """Crea la capa ``table`` si no existe (sin Z salvo ``has_z``, en el CRS ``srs_id`` del proyecto) con los títulos de sus columnas y la deja vacía (se reescribe entera)."""
    if _exists(conn, table):
        found = conn.execute("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name = ?", (table,)).fetchone()
        if found is None or int(found[0]) != srs_id:
            raise ValueError(f"«{table}» no es una capa del SRS {srs_id}")
    else:
        create_feature_table(conn, table, geometry, srs_id, has_z, columns, f"{_IDENTIFIERS[family]} {label}".strip(), _DESCRIPTIONS[family])
        set_column_titles(conn, table, _TITLES[family])
    conn.execute(f'DELETE FROM "{table}"')
    conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))


def _insert(conn: sqlite3.Connection, table: str, columns: tuple[ColumnDef, ...], rows: Iterable[tuple[Any, Sequence[Any]]]) -> None:
    names = ", ".join(("geom", *(column.name for column in columns)))
    marks = ", ".join("?" for _ in range(len(columns) + 1))
    conn.executemany(f'INSERT INTO "{table}" ({names}) VALUES ({marks})', [(blob, *values) for blob, values in rows])


def write_contour_layer(conn: sqlite3.Connection, table: str, rows: Iterable[ContourRow], *, srs_id: int, label: str = "") -> int:
    """Escribe ``res_pad_`` ``table`` **entera** en la transacción de ``conn`` con ``rows`` (``MULTILINESTRING`` sin Z en el CRS ``srs_id``: los anillos cerrados de cada contorno) y devuelve cuántas
    filas. La crea con los títulos de sus columnas si no está. No confirma. ``TypeError`` si una fila no es una :class:`ContourRow`."""
    found = tuple(rows)
    for item in found:
        if not isinstance(item, ContourRow):
            raise TypeError(f"una fila de los contornos es una ContourRow, no {item!r}")
    _create(conn, table, "pad", "MULTILINESTRING", srs_id, CONTOUR_COLUMNS, label)
    _insert(conn, table, CONTOUR_COLUMNS, ((encode_geometry("MULTILINESTRING", list(item.lines), srs_id, False), item.values()) for item in found))
    return len(found)


def write_proposal_layer(conn: sqlite3.Connection, table: str, rows: Iterable[ContourRow], *, srs_id: int, label: str = "") -> int:
    """Escribe ``res_apx_`` ``table`` **entera** con ``rows`` (``MULTIPOLYGON`` sin Z: el área avanzada con sus huecos) como :func:`write_contour_layer`: **la capa editable**: crear no se repite
    sobre una editada (``res.advance_code_taken``) y recalcular (T32) la reescribe con **su** resultado, tras tomar de ella los contornos que la persona corrigió (``reserves.advance_recompute``)."""
    found = tuple(rows)
    for item in found:
        if not isinstance(item, ContourRow):
            raise TypeError(f"una fila de la capa propuesta es una ContourRow, no {item!r}")
    _create(conn, table, "apx", "MULTIPOLYGON", srs_id, PROPOSAL_COLUMNS, label)
    _insert(conn, table, PROPOSAL_COLUMNS, ((encode_geometry("MULTIPOLYGON", [list(rings) for rings in item.polygons], srs_id, False), item.proposal_values()) for item in found))
    return len(found)


def write_finding_layer(conn: sqlite3.Connection, table: str, rows: Iterable[FindingRow], *, srs_id: int, label: str = "") -> int:
    """Escribe ``res_afn_`` ``table`` **entera** con ``rows`` (``POINT`` en su lugar, o sin geometría si no lo tiene) como :func:`write_contour_layer`; devuelve cuántas filas."""
    found = tuple(rows)
    for item in found:
        if not isinstance(item, FindingRow):
            raise TypeError(f"una fila de los hallazgos es una FindingRow, no {item!r}")
    _create(conn, table, "afn", "POINT", srs_id, FINDING_COLUMNS, label)
    _insert(conn, table, FINDING_COLUMNS, ((None if item.place is None else encode_geometry("POINT", np.array(item.place, dtype=np.float64), srs_id, False), item.values()) for item in found))
    return len(found)


def write_ramp_layer(conn: sqlite3.Connection, table: str, rows: Iterable[RampRow], *, srs_id: int, label: str = "") -> int:
    """Escribe ``res_arl_`` ``table`` **entera** con ``rows`` (``LINESTRING`` **con Z**: la geometría absoluta en float64 y la cota de la rasante en la Z; un anillo, cerrado) como
    :func:`write_contour_layer` (spec 032, T32); devuelve cuántas filas. ``TypeError`` si una fila no es una :class:`RampRow`."""
    found = tuple(rows)
    for item in found:
        if not isinstance(item, RampRow):
            raise TypeError(f"una fila de las rampas de los avances es una RampRow, no {item!r}")
    _create(conn, table, "arl", "LINESTRING", srs_id, RAMP_COLUMNS, label, has_z=True)

    def line(item: RampRow) -> np.ndarray:
        points = np.asarray(item.points, dtype=np.float64)
        return np.vstack([points, points[:1]]) if item.closed else points

    _insert(conn, table, RAMP_COLUMNS, ((encode_geometry("LINESTRING", line(item), srs_id, True), item.values()) for item in found))
    return len(found)


# --- Leer lo escrito (spec 022, T37; RF-022-30) --------------------------------------------------------------------------------------------


def read_contour_layer(conn: sqlite3.Connection, table: str) -> tuple[ContourRow, ...]:
    """Las filas de ``res_pad_`` ``table`` por ``fid``, tal como se guardaron (ninguna si la tabla no existe): los valores de sus columnas y los anillos cerrados de su geometría (float64 absolutos). La capa
    es de líneas, que no dicen qué anillo es hueco de cuál: cada anillo sale como un «polígono» de un solo anillo en :attr:`ContourRow.polygons` (:attr:`ContourRow.lines` los da igual que al escribir). Solo lee."""
    if not _exists(conn, table):
        return ()
    names = ", ".join(column.name for column in CONTOUR_COLUMNS)
    found = []
    for blob, *values in conn.execute(f'SELECT geom, {names} FROM "{table}" ORDER BY fid'):
        geometry = decode_geometry(bytes(blob))
        lines = [geometry.coords] if geometry.geometry_type == "LINESTRING" else list(geometry.coords)
        rings = tuple((np.ascontiguousarray(np.asarray(line, dtype=np.float64)[:, :2]),) for line in lines)
        front, front_name, period, period_name, start, end, years, position, reached, target, diff, magnitude, fixed = values
        found.append(ContourRow(str(front), str(front_name), str(period), str(period_name), datetime.date.fromisoformat(str(start)), datetime.date.fromisoformat(str(end)), float(years), float(position),
                                float(reached), float(target), float(diff), str(magnitude), bool(fixed), rings))
    return tuple(found)


def read_finding_layer(conn: sqlite3.Connection, table: str) -> tuple[FindingRow, ...]:
    """Las filas de ``res_afn_`` ``table`` por ``fid`` con su lugar (ninguna si la tabla no existe). Solo lee."""
    if not _exists(conn, table):
        return ()
    names = ", ".join(column.name for column in FINDING_COLUMNS)
    found = []
    for blob, *values in conn.execute(f'SELECT geom, {names} FROM "{table}" ORDER BY fid'):
        place = None
        if blob is not None:
            point = np.asarray(decode_geometry(bytes(blob)).coords, dtype=np.float64)
            place = (float(point[0]), float(point[1]))
        code, severity, advance, front, area, length, volume, max_diff, text = values
        found.append(FindingRow(str(code), str(severity), str(advance), str(front), None if area is None else float(area), None if length is None else float(length),
                                None if volume is None else float(volume), None if max_diff is None else float(max_diff), str(text), place))
    return tuple(found)


def read_ramp_layer(conn: sqlite3.Connection, table: str) -> tuple[RampRow, ...]:
    """Las filas de ``res_arl_`` ``table`` por ``fid`` (ninguna si la tabla no existe), con sus vértices ``(n, 3)`` tal como se guardaron (un anillo, cerrado: ``closed`` es falso). Solo lee."""
    if not _exists(conn, table):
        return ()
    names = ", ".join(column.name for column in RAMP_COLUMNS)
    found = []
    for blob, *values in conn.execute(f'SELECT geom, {names} FROM "{table}" ORDER BY fid'):
        points = np.ascontiguousarray(np.asarray(decode_geometry(bytes(blob)).coords, dtype=np.float64))
        front, front_name, period, period_name, ramp, ramp_name, bench, kind, ordinal, z_m, length = values
        found.append(RampRow(str(front), str(front_name), str(period), str(period_name), str(ramp), str(ramp_name), int(bench), str(kind), int(ordinal),
                             None if z_m is None else float(z_m), float(length), points))
    return tuple(found)


# --- El GeoTIFF a petición (spec 022, T35; RF-022-26) --------------------------------------------------------------------------------------

GRID_KINDS: Mapping[str, str] = {"surface": declared.ADVANCE_SURFACE, "excavation": declared.ADVANCE_EXCAVATION}
"""Lo que se exporta de un avance (``kind``) y su familia: su **MDT** (``surface``, ``res_mdt_``) o su **excavación** (``excavation``, ``res_exc_``)."""
_PROFILES = tuple(profile.value for profile in WriteProfile)


def export_metadata(plan: str, period: str, kind: str, version_code: str) -> dict[str, str]:
    """Los metadatos de texto del GeoTIFF (``GDAL_METADATA``) del avance ``period`` del plan ``plan`` en la versión ``version_code``: ``UNIDAD`` («m»), ``TIPO`` (qué es, en español), ``DATO`` (su nombre en el
    proyecto, en ASCII), ``VERSION``, ``PLAN`` y ``AVANCE``. Sin «&» (GDAL 3.13 lo lee mal). ``ValueError`` si ``kind`` no es de :data:`GRID_KINDS`."""
    if kind not in GRID_KINDS:
        raise ValueError(f"lo que se exporta de un avance es una de {tuple(GRID_KINDS)}, no {kind!r}")
    family = GRID_KINDS[kind]
    return {"UNIDAD": "m", "TIPO": declared.FAMILIES_BY_CODE[family].label, "DATO": declared.dataset_name(family, f"{plan}_{period}"), "VERSION": version_code, "PLAN": plan, "AVANCE": period}


def _registered_file(project: ExportProject, plan: str, period: str, kind: str, version: object) -> tuple[Path, str]:
    """El fichero registrado del avance y el código de la versión: ``VersionError`` ``core.version_unknown`` si la versión no existe, ``ResError`` ``res.advance_grid_unknown`` si no la tiene."""
    if not isinstance(version, str) or not version:
        raise TypeError(f"la versión se indica por su uid o su código, no {version!r}")
    family = GRID_KINDS[kind]
    with project.read() as conn:
        found = versions_read.version(conn, version)
        if found is None:
            raise VersionError("core.version_unknown", field="versión", value=version, version=version)
        name = declared.dataset_name(family, f"{plan}_{period}")
        record = dataset_registry.get(conn, name, version_uid=found.uid)
    label = declared.FAMILIES_BY_CODE[family].label.lower()
    if record is None or record.name != name or not record.live:
        raise ResError("res.advance_grid_unknown", obj=name, field="avance", value=f"{plan} / {period}", version=found.code, kind=label)
    return Path(project.root).joinpath(*record.locator.split("/")), found.code


def export_advance_surface_steps(project: ExportProject, plan: str, period: str, path: str | Path, *, version: str, read_only: ReadOnlyDirs, kind: str = "surface",
                                 profile: str = "deliverable", overwrite: bool = False) -> Generator[float, None, Path]:
    """El MDT (``kind`` ``surface``) o la excavación (``excavation``) del avance ``period`` del plan ``plan`` en la versión ``version`` (uid o código) como GeoTIFF en ``path``, por pasos (véase el módulo): al
    llamar, sin escribir nada, lo que se pide (``ValueError``), la versión y el avance registrado (``VersionError``, ``ResError`` ``res.advance_grid_unknown``) y el destino
    (:func:`reserves.export.check_target`: ``gis.export_extension_invalid``, ``gis.export_inside_project``, ``gis.export_target_exists``, ``res.export_read_only_project``, ``core.write_target_*``); el
    primer paso lee la rejilla y cada uno de los siguientes escribe una tesela (``gis.geotiff.writer.write_steps``: su avance, de 0 a 1); el último la pone en su sitio y devuelve ``path``
    (``StopIteration.value``). Cerrar los pasos antes no deja nada. ``profile``: ``deliverable`` (Float32, −9999) o ``project`` (Float64 exacta)."""
    if kind not in GRID_KINDS:
        raise ValueError(f"lo que se exporta de un avance es una de {tuple(GRID_KINDS)}, no {kind!r}")
    if profile not in _PROFILES:
        raise ValueError(f"el perfil de un GeoTIFF es uno de {_PROFILES}, no {profile!r}")
    source, code = _registered_file(project, plan, period, kind, version)
    target = check_target(path, project=project, read_only=read_only, overwrite=overwrite, suffixes=DIFFERENCE_SUFFIXES, label="GeoTIFF")
    return _export_steps(project, source, target, profile, export_metadata(plan, period, kind, code))


def _export_steps(project: ExportProject, source: Path, target: Path, profile: str, metadata: dict[str, str]) -> Generator[float, None, Path]:
    found = read_geotiff(source, max_cells=sys.maxsize)
    crs, vertical = project_references(project)
    raster = Raster(found.grid, found.values, found.declared_crs or crs, found.declared_vertical or vertical)
    yield 0.0
    return (yield from write_steps(raster, target, profile=profile, metadata=metadata))


def export_advance_surface(project: ExportProject, plan: str, period: str, path: str | Path, *, version: str, read_only: ReadOnlyDirs, kind: str = "surface", profile: str = "deliverable",
                           overwrite: bool = False) -> Path:
    """:func:`export_advance_surface_steps` de una vez: devuelve ``path``."""
    steps = export_advance_surface_steps(project, plan, period, path, version=version, read_only=read_only, kind=kind, profile=profile, overwrite=overwrite)
    with closing(steps):
        while True:
            try:
                next(steps)
            except StopIteration as stop:
                return stop.value  # type: ignore[no-any-return]
