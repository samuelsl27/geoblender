# SPDX-License-Identifier: GPL-3.0-or-later
"""Las filas de la tabla de vértices, la de fases y el CSV de los vértices replanteables (spec 022, T09; HU-022-1; RF-022-07; plan 022 §5.4 A5; D-10; ADR-0034).

Datos puros de Python con numpy (nivel 9): de una :class:`~reserves.phases_model.Partition` a **filas**. Las filas de las tablas no se guardan: se calculan al pedirlas, de la geometría de la partición.

**Las capas del GeoPackage del proyecto** (spec 022, T27; RF-022-26, RF-022-07; plan 022 §5.2.3; RF-008-56): lo que escribe «Crear» como salidas de ``res.phases`` y lo que QGIS abre, georreferenciado en el
CRS del proyecto y **no editable a mano** (su estilo QML por defecto, con color y rótulo, lo escribe ``reserves.plan_styles`` en la misma transacción, T35):

- ``res_phs_<código>_<vNN>`` (:func:`write_phase_layer`; ``MULTIPOLYGON``): una fase por entidad con su nombre, su orden, su papel, «cuenta», «es el resto», sus partes y sus vértices y **el área y
  el perímetro de su geometría** (:func:`phase_layer_rows`: de ``phase_metrics`` sobre los anillos que se guardan, nunca de un atributo) y, si hubo simplificación o reparación, lo que gana o pierde
  (``gain_m2``, ``gain_pct``). **Es también una capa de dominios para la 011** (``reserves.store.load_domain_layer`` la lee por su campo ``name`` con ``gis.store.read_domains``);
- ``res_pvx_<código>_<vNN>`` (:func:`write_vertex_layer`; ``POINT``): un punto por vértice de cada fase con su fase, su parte, su anillo, su secuencia, su **número global** (el mismo en las fases que
  comparten el vértice) y sus X e Y absolutas float64;
- ``res_pfn_<código>_<vNN>`` (:func:`write_finding_layer`; ``POINT`` en el lugar del hallazgo, sin geometría si no tiene lugar): los hallazgos de la partición, solo si los hay.

Cada escritura reescribe la tabla **entera** y en el orden en que llegan las filas (los ``fid`` desde 1), de modo que las mismas filas dan los mismos bytes y el mismo hash de contenido (RNF-022-04); no
confirma la transacción. Lo que toca el GeoPackage va por ``core.gpkg``.

- :func:`vertex_records` (la **tabla de vértices**): una fila por vértice, por fase en su orden de prioridad (``(order, nombre)``) y dentro de cada una por parte (área descendente) y anillo (el
  exterior y luego los huecos), con su número global (:func:`reserves.phases_vector.numbered_rings`: horario desde el más al norte; el mismo número para el vértice que comparten varias fases) y
  sus X e Y absolutas **float64 completas**.
- :func:`phase_records` (la **tabla de fases**): el área (m² y ha) y el perímetro (m) de cada fase **calculados de su geometría al pedirlos** (``phase_metrics``: la lazada y la suma de las aristas;
  con huecos y con varias partes), nunca del ``area_m2`` ni del ``perimeter_m`` de la entrada (RF-022-07).
- :func:`vertex_csv_rows` y :func:`vertex_csv_bytes` (el **CSV**) para Excel en español, como el de la cubicación (``reserves.export``): UTF-8 con su BOM, «;», filas acabadas en CRLF y la **coma
  decimal**, sin separador de miles ni exponente. Una sola tabla: sus títulos (:data:`TABLE_HEADER`; la primera celda es «Fase», no «ID», que Excel tomaría por SYLK), una fila por vértice y, tras
  los de cada fase, **una fila-resumen** con su área (m² y ha) y su perímetro (m). X, Y, el área en m² y el perímetro se escriben a ``decimals`` decimales (2 por defecto: el centímetro de D-10;
  la hectárea, a ``decimals + 2``); **el redondeo es solo del texto**: las filas y la partición guardan los float64 completos. Antes de la tabla va la cabecera que dé quien exporta (el proyecto,
  la versión…: se rellenan fuera) y una fila vacía.
- :func:`partition_of_rows` y :func:`read_partition` (T41): la **partición guardada** (las filas de ``res_phs_``, anillos cerrados) como una ``Partition`` con su misma geometría, para pedir de ella la tabla y
  el CSV **sin recalcular nada** (la orden de los vértices no calcula: lee lo que escribió «Crear»); el área y el perímetro salen **de esa geometría** (``phase_records``), no de las columnas guardadas
  (RF-022-07). :func:`vertex_csv_header` es la cabecera del CSV (el proyecto, la versión, la partición con su código, el CRS y los decimales).
- :func:`write_vertex_csv` lo escribe con la guarda de los entregables de la 011 (:func:`reserves.export.check_target`: la extensión «.csv», dentro del proyecto solo en ``exports/``, ni sobre una
  entrada ni en una carpeta de solo lectura, y sobre un fichero que existe solo con ``overwrite``) y la escritura por un temporal (:func:`reserves.export.write_bytes`).
"""

from __future__ import annotations

import csv
import io
import numbers
import os
import re
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ..core.gpkg.base import ColumnDef, create_feature_table, set_column_titles
from ..core.gpkg.wkb import decode_geometry, encode_geometry
from ..core.paths import ReadOnlyDirs
from .export import DECIMAL_MARK, ENCODING, LINE_END, SEPARATOR, ExportProject, check_target, write_bytes
from .phases_model import Partition, Phase, PhaseFinding, PhaseSpec
from .phases_vector import numbered_rings, phase_metrics

__all__ = [
    "DEFAULT_DECIMALS",
    "FINDING_COLUMNS",
    "MAX_DECIMALS",
    "PHASE_COLUMNS",
    "TABLE_HEADER",
    "VERTEX_COLUMNS",
    "FindingRow",
    "PhaseLayerRow",
    "PhaseRecord",
    "VertexRecord",
    "finding_layer_rows",
    "partition_of_rows",
    "phase_layer_rows",
    "phase_records",
    "read_finding_layer",
    "read_partition",
    "read_phase_layer",
    "read_phase_names",
    "read_vertex_layer",
    "vertex_csv_bytes",
    "vertex_csv_header",
    "vertex_csv_rows",
    "vertex_records",
    "write_finding_layer",
    "write_phase_layer",
    "write_vertex_csv",
    "write_vertex_layer",
]

DEFAULT_DECIMALS = 2
"""Los decimales de X, Y, el área en m² y el perímetro del CSV (D-10: el centímetro)."""
MAX_DECIMALS = 6
"""El máximo de decimales que se admite."""
HECTARE_M2 = 10_000.0
EXTERIOR = "Exterior"
HOLE = "Hueco"
VERTEX = "Vértice"
SUMMARY = "Resumen"
TABLE_HEADER: tuple[str, ...] = ("Fase", "Fila", "Parte", "Anillo", "Secuencia", "Número de vértice", "X (m)", "Y (m)", "Área (m²)", "Área (ha)", "Perímetro (m)")
"""Los títulos de la tabla del CSV, en su orden."""


@dataclass(frozen=True, slots=True)
class VertexRecord:
    """Una fila de la tabla de vértices: la ``phase``, su ``part`` (1, 2… por área descendente), su ``ring`` (0 el exterior; 1, 2… sus huecos), la ``sequence`` (1, 2… en el anillo, en sentido horario
    desde el más al norte), el ``number`` global (el mismo en las fases que comparten el vértice) y ``x`` e ``y`` absolutas float64 completas (sin redondear)."""

    phase: str
    part: int
    ring: int
    sequence: int
    number: int
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class PhaseRecord:
    """Una fila de la tabla de fases: la ``phase``, su ``order`` y ``role``, el ``area_m2`` y el ``perimeter_m`` **de su geometría**, el ``area_ha``, y cuántas ``parts`` y ``vertices`` tiene."""

    phase: str
    order: int
    role: str
    area_m2: float
    perimeter_m: float
    parts: int
    vertices: int

    @property
    def area_ha(self) -> float:
        """El área en hectáreas."""
        return self.area_m2 / HECTARE_M2


# --- Las tablas ----------------------------------------------------------------------------------------------------------------------


def vertex_records(partition: Partition) -> tuple[VertexRecord, ...]:
    """La tabla de vértices de ``partition`` (véase el módulo): por fase en su orden de prioridad y, en cada una, por parte y anillo; los vértices de cada anillo, en su secuencia."""
    found: list[VertexRecord] = []
    for ring in numbered_rings(partition):
        for sequence, ((x, y), number) in enumerate(zip(ring.points.tolist(), ring.numbers.tolist(), strict=True), start=1):
            found.append(VertexRecord(ring.phase, ring.part, ring.ring, sequence, int(number), float(x), float(y)))
    return tuple(found)


def phase_records(partition: Partition) -> tuple[PhaseRecord, ...]:
    """La tabla de fases de ``partition``, por orden de prioridad: el área y el perímetro de cada fase **se calculan ahora de su geometría**; los de la entrada no se leen (RF-022-07)."""
    if not isinstance(partition, Partition):
        raise TypeError(f"la partición es un Partition, no {partition!r}")
    counts: dict[str, int] = {}
    for ring in numbered_rings(partition):
        counts[ring.phase] = counts.get(ring.phase, 0) + len(ring.numbers)
    found = []
    for phase in sorted(partition.phases, key=lambda item: (item.spec.order, item.name)):
        area, perimeter = phase_metrics(phase.polygons)
        found.append(PhaseRecord(phase.name, phase.spec.order, phase.spec.role, area, perimeter, len(phase.polygons), counts.get(phase.name, 0)))
    return tuple(found)


# --- El CSV --------------------------------------------------------------------------------------------------------------------------


def _decimals(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise TypeError(f"los decimales son un entero, no {value!r}")
    if not 0 <= int(value) <= MAX_DECIMALS:
        raise ValueError(f"los decimales van de 0 a {MAX_DECIMALS}, no {value!r}")
    return int(value)


def _fixed(value: float, decimals: int) -> str:
    """``value`` a ``decimals`` decimales con coma decimal, sin separador de miles ni exponente; un −0 (o un negativo que se redondea a 0) se escribe sin signo."""
    text = f"{value:.{decimals}f}"
    if text.startswith("-") and not any(char in "123456789" for char in text):
        text = text[1:]
    return text.replace(".", DECIMAL_MARK)


def vertex_csv_header(*, project: str, version: str, partition: str, code: str, crs: str, decimals: int) -> list[tuple[str, str]]:
    """La cabecera del CSV de los vértices (T41; para ``header`` de :func:`vertex_csv_rows`): una fila por dato, su título y su valor, en español (es un entregable para Excel): el proyecto, la
    versión, la partición con su código inmutable, el sistema de referencia de las coordenadas y los decimales a los que se escriben."""
    return [("Proyecto", str(project)), ("Versión", str(version)), ("Partición", f"{partition} ({code})"), ("Sistema de referencia", str(crs)),
            ("Decimales de las coordenadas", str(_decimals(decimals)))]


def vertex_csv_rows(partition: Partition, *, decimals: int = DEFAULT_DECIMALS, header: Sequence[Sequence[str]] = ()) -> list[tuple[str, ...]]:
    """Las filas del CSV de los vértices de ``partition`` como textos (véase el módulo): la ``header`` que se dé (cada fila, sus celdas) y una fila vacía si no está vacía, los títulos
    (:data:`TABLE_HEADER`) y, por fase en su orden de prioridad, una fila por vértice y su fila-resumen. X, Y, el área en m² y el perímetro, a ``decimals`` decimales (0 a :data:`MAX_DECIMALS`);
    el área en ha, a ``decimals + 2``."""
    places = _decimals(decimals)
    rows: list[tuple[str, ...]] = [tuple(str(cell) for cell in line) for line in header]
    if rows:
        rows.append(())
    rows.append(TABLE_HEADER)
    vertices: dict[str, list[VertexRecord]] = {}
    for record in vertex_records(partition):
        vertices.setdefault(record.phase, []).append(record)
    for phase in phase_records(partition):
        for item in vertices.get(phase.phase, ()):
            ring = EXTERIOR if item.ring == 0 else f"{HOLE} {item.ring}"
            rows.append((phase.phase, VERTEX, str(item.part), ring, str(item.sequence), str(item.number), _fixed(item.x, places), _fixed(item.y, places), "", "", ""))
        rows.append((phase.phase, SUMMARY, "", "", "", "", "", "", _fixed(phase.area_m2, places), _fixed(phase.area_ha, places + 2), _fixed(phase.perimeter_m, places)))
    return rows


def vertex_csv_bytes(rows: Sequence[Sequence[str]]) -> bytes:
    """``rows`` (de :func:`vertex_csv_rows`) tal como las escribe :func:`write_vertex_csv`: BOM de UTF-8, «;» y CRLF."""
    stream = io.StringIO(newline="")
    csv.writer(stream, delimiter=SEPARATOR, lineterminator=LINE_END).writerows(rows)
    return stream.getvalue().encode(ENCODING)


def write_vertex_csv(partition: Partition, path: str | os.PathLike[str], *, project: ExportProject, read_only: ReadOnlyDirs, overwrite: bool = False,
                     decimals: int = DEFAULT_DECIMALS, header: Sequence[Sequence[str]] = ()) -> Path:
    """Escribe el CSV de los vértices de ``partition`` (:func:`vertex_csv_rows`, con ``decimals`` y ``header``) en ``path`` y lo devuelve: el destino se comprueba **antes de calcular nada**
    (:func:`reserves.export.check_target`: ``gis.export_extension_invalid``, ``gis.export_inside_project``, ``gis.export_target_exists``, ``res.export_read_only_project`` y
    ``core.write_target_*``) y se escribe por un temporal. No registra nada en el proyecto."""
    if not isinstance(partition, Partition):
        raise TypeError(f"se exporta una Partition, no {type(partition).__name__}")
    places = _decimals(decimals)
    target = check_target(path, project=project, read_only=read_only, overwrite=overwrite, suffixes=(".csv",), label="CSV")
    write_bytes(vertex_csv_bytes(vertex_csv_rows(partition, decimals=places, header=header)), target)
    return target


# --- Las capas del GeoPackage (spec 022, T27; RF-022-26) ---------------------------------------------------------------------------------

PHASE_COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("name", "TEXT", True), ColumnDef("phase_order", "INTEGER", True), ColumnDef("role", "TEXT", True, "''"), ColumnDef("counts", "INTEGER", True), ColumnDef("is_rest", "INTEGER", True),
    ColumnDef("parts", "INTEGER", True), ColumnDef("vertices", "INTEGER", True), ColumnDef("area_m2", "DOUBLE", True), ColumnDef("perimeter_m", "DOUBLE", True),
    ColumnDef("gain_m2", "DOUBLE", False), ColumnDef("gain_pct", "DOUBLE", False))
"""Las columnas de ``res_phs_`` además de ``fid`` y ``geom``: el ``name`` de la fase (el campo que nombra los dominios de la 011), su orden (``phase_order``: ``order`` es una palabra de SQL), su ``role``, si
``counts`` para la producción, si ``is_rest`` es el resto, sus ``parts`` y ``vertices``, su ``area_m2`` y su ``perimeter_m`` **de la geometría** y, si hubo simplificación o reparación, lo que gana o pierde
(``gain_m2`` y ``gain_pct``; vacíos si no)."""
VERTEX_COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("phase", "TEXT", True), ColumnDef("part", "INTEGER", True), ColumnDef("ring", "INTEGER", True), ColumnDef("sequence", "INTEGER", True), ColumnDef("number", "INTEGER", True),
    ColumnDef("x_m", "DOUBLE", True), ColumnDef("y_m", "DOUBLE", True))
"""Las columnas de ``res_pvx_`` además de ``fid`` y ``geom``: la ``phase``, su ``part``, su ``ring``, la ``sequence`` en el anillo, el ``number`` global del vértice y sus ``x_m`` e ``y_m`` absolutas."""
FINDING_COLUMNS: tuple[ColumnDef, ...] = (
    ColumnDef("code", "TEXT", True), ColumnDef("severity", "TEXT", True), ColumnDef("phase", "TEXT", True, "''"), ColumnDef("other", "TEXT", True, "''"), ColumnDef("area_m2", "DOUBLE", False),
    ColumnDef("width_m", "DOUBLE", False), ColumnDef("text", "TEXT", True))
"""Las columnas de ``res_pfn_`` además de ``fid`` y ``geom``: el ``code`` del hallazgo, su ``severity`` (``error`` o ``warning``), la ``phase`` y la ``other``, su ``area_m2`` y su ``width_m`` (los que
tenga) y su ``text`` en español."""
_PHASE_TITLES = {"name": "Fase", "phase_order": "Orden", "role": "Papel", "counts": "Cuenta para la producción", "is_rest": "Es el resto", "parts": "Partes", "vertices": "Vértices",
                 "area_m2": "Área (m²)", "perimeter_m": "Perímetro (m)", "gain_m2": "Gana o pierde (m²)", "gain_pct": "Gana o pierde (%)"}
_VERTEX_TITLES = {"phase": "Fase", "part": "Parte", "ring": "Anillo", "sequence": "Secuencia", "number": "Número de vértice", "x_m": "X (m)", "y_m": "Y (m)"}
_FINDING_TITLES = {"code": "Código", "severity": "Gravedad", "phase": "Fase", "other": "Otra fase", "area_m2": "Área (m²)", "width_m": "Ancho (m)", "text": "Texto"}
_IDENTIFIERS = {"phs": "Fases", "pvx": "Vértices de las fases", "pfn": "Hallazgos de las fases"}
_TABLE = re.compile(r"[a-z][a-z0-9_]{0,62}")


@dataclass(frozen=True, slots=True, eq=False)
class PhaseLayerRow:
    """Una fase de ``res_phs_``: sus datos (``name``, ``order``, ``role``, ``counts``, ``rest``), el ``area_m2`` y el ``perimeter_m`` de su geometría, sus ``parts`` y ``vertices``, lo que gana o pierde
    (``gain_m2`` y ``gain_pct``, ``None`` si no se informa) y sus ``polygons`` (de cada uno, sus anillos **cerrados** con el exterior antihorario y los huecos horarios: float64 absolutos)."""

    name: str
    order: int
    role: str
    counts: bool
    rest: bool
    parts: int
    vertices: int
    area_m2: float
    perimeter_m: float
    gain_m2: float | None
    gain_pct: float | None
    polygons: tuple[tuple[np.ndarray, ...], ...]

    def values(self) -> tuple[Any, ...]:
        """Los valores de las columnas de :data:`PHASE_COLUMNS`, en su orden."""
        return (self.name, self.order, self.role, int(self.counts), int(self.rest), self.parts, self.vertices, self.area_m2, self.perimeter_m, self.gain_m2, self.gain_pct)


@dataclass(frozen=True, slots=True)
class FindingRow:
    """Un hallazgo de ``res_pfn_``: su ``code``, su ``severity``, la ``phase`` y la ``other``, su ``area_m2`` y su ``width_m`` (si los tiene), su ``text`` en español y su ``place`` (``(x, y)`` absolutos;
    ``None`` si no tiene lugar: la fila se guarda sin geometría)."""

    code: str
    severity: str
    phase: str
    other: str
    area_m2: float | None
    width_m: float | None
    text: str
    place: tuple[float, float] | None

    def values(self) -> tuple[Any, ...]:
        """Los valores de las columnas de :data:`FINDING_COLUMNS`, en su orden."""
        return (self.code, self.severity, self.phase, self.other, self.area_m2, self.width_m, self.text)


def _closed(ring: np.ndarray) -> np.ndarray:
    points = np.ascontiguousarray(np.asarray(ring, dtype=np.float64)[:, :2])
    return np.vstack([points, points[:1]])


def phase_layer_rows(partition: Partition, *, gains: bool) -> tuple[PhaseLayerRow, ...]:
    """Las filas de ``res_phs_`` de ``partition``, por fase en su orden de prioridad: los datos de cada fase, su área y su perímetro **de su geometría** (:func:`phase_records`), sus partes y sus
    vértices y, con ``gains`` (la partición se simplificó o se reparó), lo que gana o pierde (si no, ``None``). Los anillos se guardan cerrados. **Una fase sin geometría** (la de una marca que no cubrió
    nada del recinto: se avisó y se ignoró) **no tiene fila**: no hay nada que dibujar ni que cubicar; sus cifras (0 m²) sí se registran."""
    wanted = {gain.phase: gain for gain in partition.gains} if gains else {}
    by_name = {phase.name: phase for phase in partition.phases}
    found = []
    for record in phase_records(partition):
        phase = by_name[record.phase]
        gain = wanted.get(record.phase)
        polygons = tuple(tuple(_closed(ring) for ring in rings) for rings in phase.polygons)
        if not polygons:
            continue
        found.append(PhaseLayerRow(record.phase, record.order, record.role, phase.spec.counts, phase.spec.rest, record.parts, record.vertices, record.area_m2, record.perimeter_m,
                                   None if gain is None else gain.gain_m2, None if gain is None else gain.gain_pct, polygons))
    return tuple(found)


def finding_layer_rows(findings: Iterable[PhaseFinding]) -> tuple[FindingRow, ...]:
    """Las filas de ``res_pfn_`` de ``findings``, en su orden, con su texto en español."""
    return tuple(FindingRow(item.code, item.severity, item.phase, item.other, item.area_m2, item.width_m, item.text("es"), item.place) for item in findings)


def _check_table(table: object) -> str:
    if not isinstance(table, str) or _TABLE.fullmatch(table) is None:
        raise ValueError(f"{table!r} no es el nombre de una tabla del GeoPackage (un identificador en minúsculas: letras, cifras y «_», empezando por una letra)")
    return table


def _exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


def _create(conn: sqlite3.Connection, table: str, family: str, geometry: str, srs_id: int, columns: tuple[ColumnDef, ...], titles: dict[str, str], label: str) -> None:
    """Crea la capa ``table`` si no existe (``geometry`` sin Z, el CRS ``srs_id`` del proyecto) con los títulos de sus columnas y la deja vacía (se reescribe entera)."""
    _check_table(table)
    if _exists(conn, table):
        found = conn.execute("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name = ?", (table,)).fetchone()
        if found is None or int(found[0]) != srs_id:
            raise ValueError(f"«{table}» no es una capa del SRS {srs_id}")
    else:
        identifier = f"{_IDENTIFIERS[family]} {label}".strip()
        create_feature_table(conn, table, geometry, srs_id, False, columns, identifier, f"{_IDENTIFIERS[family]}, de Geoblender: una salida de la operación de las fases, no editable a mano")
        set_column_titles(conn, table, titles)
    conn.execute(f'DELETE FROM "{table}"')
    conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))


def _insert(conn: sqlite3.Connection, table: str, columns: tuple[ColumnDef, ...], rows: Iterable[tuple[Any, Any]]) -> None:
    names = ", ".join(("geom", *(column.name for column in columns)))
    marks = ", ".join("?" for _ in range(len(columns) + 1))
    conn.executemany(f'INSERT INTO "{table}" ({names}) VALUES ({marks})', [(blob, *values) for blob, values in rows])


def write_phase_layer(conn: sqlite3.Connection, table: str, rows: Iterable[PhaseLayerRow], *, srs_id: int, label: str = "") -> int:
    """Escribe ``res_phs_`` ``table`` **entera** en la transacción de ``conn`` con ``rows`` (``MULTIPOLYGON`` sin Z en el CRS ``srs_id``; los ``fid`` desde 1, en el orden de ``rows``) y devuelve cuántas
    filas. La crea con los títulos de sus columnas si no está. No confirma. ``ValueError`` (errores del programa) si el nombre no vale o la tabla es de otro SRS; ``TypeError`` si una fila no es una
    :class:`PhaseLayerRow`."""
    found = tuple(rows)
    for item in found:
        if not isinstance(item, PhaseLayerRow):
            raise TypeError(f"una fila de las fases es una PhaseLayerRow, no {item!r}")
    _create(conn, table, "phs", "MULTIPOLYGON", srs_id, PHASE_COLUMNS, _PHASE_TITLES, label)
    _insert(conn, table, PHASE_COLUMNS, ((encode_geometry("MULTIPOLYGON", item.polygons, srs_id, False), item.values()) for item in found))
    return len(found)


def write_vertex_layer(conn: sqlite3.Connection, table: str, rows: Iterable[VertexRecord], *, srs_id: int, label: str = "") -> int:
    """Escribe ``res_pvx_`` ``table`` **entera** con ``rows`` (:class:`VertexRecord`; ``POINT`` sin Z con sus X e Y absolutas float64) como :func:`write_phase_layer`; devuelve cuántas filas."""
    found = tuple(rows)
    for item in found:
        if not isinstance(item, VertexRecord):
            raise TypeError(f"una fila de los vértices es una VertexRecord, no {item!r}")
    _create(conn, table, "pvx", "POINT", srs_id, VERTEX_COLUMNS, _VERTEX_TITLES, label)
    _insert(conn, table, VERTEX_COLUMNS, ((encode_geometry("POINT", np.array([item.x, item.y], dtype=np.float64), srs_id, False),
                                           (item.phase, item.part, item.ring, item.sequence, item.number, item.x, item.y)) for item in found))
    return len(found)


def write_finding_layer(conn: sqlite3.Connection, table: str, rows: Iterable[FindingRow], *, srs_id: int, label: str = "") -> int:
    """Escribe ``res_pfn_`` ``table`` **entera** con ``rows`` (:class:`FindingRow`; ``POINT`` en su lugar, o sin geometría si no lo tiene) como :func:`write_phase_layer`; devuelve cuántas filas."""
    found = tuple(rows)
    for item in found:
        if not isinstance(item, FindingRow):
            raise TypeError(f"una fila de los hallazgos es una FindingRow, no {item!r}")
    _create(conn, table, "pfn", "POINT", srs_id, FINDING_COLUMNS, _FINDING_TITLES, label)
    _insert(conn, table, FINDING_COLUMNS, ((None if item.place is None else encode_geometry("POINT", np.array(item.place, dtype=np.float64), srs_id, False), item.values()) for item in found))
    return len(found)


def read_phase_layer(conn: sqlite3.Connection, table: str) -> tuple[PhaseLayerRow, ...]:
    """Las filas de ``res_phs_`` ``table`` por ``fid`` con su geometría tal como se guardó (anillos cerrados float64); ninguna si la tabla no existe. Lo guardado es lo que se lee: el área y el
    perímetro, los de la columna (comprobarlos contra la geometría es cosa de quien lee)."""
    _check_table(table)
    if not _exists(conn, table):
        return ()
    names = ", ".join(column.name for column in PHASE_COLUMNS)
    found = []
    for blob, *values in conn.execute(f'SELECT geom, {names} FROM "{table}" ORDER BY fid'):
        geometry = decode_geometry(bytes(blob))
        parts = [geometry.coords] if geometry.geometry_type == "POLYGON" else list(geometry.coords)
        polygons = tuple(tuple(np.ascontiguousarray(np.asarray(ring, dtype=np.float64)[:, :2]) for ring in rings) for rings in parts)
        name, order, role, counts, rest, count, vertices, area, perimeter, gain, gain_pct = values
        found.append(PhaseLayerRow(str(name), int(order), str(role), bool(counts), bool(rest), int(count), int(vertices), float(area), float(perimeter),
                                   None if gain is None else float(gain), None if gain_pct is None else float(gain_pct), polygons))
    return tuple(found)


def read_phase_names(conn: sqlite3.Connection, table: str) -> tuple[str, ...]:
    """Los nombres de las fases de ``res_phs_`` ``table`` por ``fid``, **sin leer su geometría** (T62, M-4: qué fases tiene una partición, para avisar antes de calcular unos avances); ninguno si la
    tabla no existe. ``ValueError`` si ``table`` no es el nombre de una tabla. Solo lee."""
    _check_table(table)
    if not _exists(conn, table):
        return ()
    return tuple(str(name) for (name,) in conn.execute(f'SELECT name FROM "{table}" ORDER BY fid'))


def read_vertex_layer(conn: sqlite3.Connection, table: str) -> tuple[VertexRecord, ...]:
    """Las filas de ``res_pvx_`` ``table`` por ``fid`` (ninguna si no existe)."""
    _check_table(table)
    if not _exists(conn, table):
        return ()
    names = ", ".join(column.name for column in VERTEX_COLUMNS)
    return tuple(VertexRecord(str(phase), int(part), int(ring), int(sequence), int(number), float(x), float(y))
                 for phase, part, ring, sequence, number, x, y in conn.execute(f'SELECT {names} FROM "{table}" ORDER BY fid'))


def _open(ring: np.ndarray) -> np.ndarray:
    """El anillo sin su último vértice si repite el primero (como se guarda un anillo de GeoPackage)."""
    points = np.ascontiguousarray(np.asarray(ring, dtype=np.float64)[:, :2])
    return points[:-1] if len(points) > 1 and np.array_equal(points[0], points[-1]) else points


def partition_of_rows(rows: Iterable[PhaseLayerRow]) -> Partition:
    """La :class:`~reserves.phases_model.Partition` de las filas ``rows`` de ``res_phs_`` (:func:`read_phase_layer`): cada fase con lo que dijo la persona (nombre, orden, papel, «cuenta», «es el
    resto») y **su geometría tal como se guardó** (los anillos abiertos, float64 absolutos); sin ``gains`` ni hallazgos y sin área ni perímetro (:func:`phase_records` los calcula **de la geometría**,
    RF-022-07; los de las columnas no se leen). ``TypeError`` si algo no es una :class:`PhaseLayerRow`."""
    phases = []
    for row in rows:
        if not isinstance(row, PhaseLayerRow):
            raise TypeError(f"una fila de las fases es una PhaseLayerRow, no {row!r}")
        phases.append(Phase(PhaseSpec(row.name, row.order, row.role, row.counts, row.rest), tuple(tuple(_open(ring) for ring in rings) for rings in row.polygons)))
    return Partition(tuple(phases))


def read_partition(conn: sqlite3.Connection, table: str) -> Partition:
    """La partición guardada en ``res_phs_`` ``table`` (:func:`partition_of_rows` de :func:`read_phase_layer`); sin la tabla, una partición sin fases. Solo lee."""
    return partition_of_rows(read_phase_layer(conn, table))


def read_finding_layer(conn: sqlite3.Connection, table: str) -> tuple[FindingRow, ...]:
    """Las filas de ``res_pfn_`` ``table`` por ``fid`` con su lugar (ninguna si no existe)."""
    _check_table(table)
    if not _exists(conn, table):
        return ()
    names = ", ".join(column.name for column in FINDING_COLUMNS)
    found = []
    for blob, *values in conn.execute(f'SELECT geom, {names} FROM "{table}" ORDER BY fid'):
        place = None
        if blob is not None:
            point = np.asarray(decode_geometry(bytes(blob)).coords, dtype=np.float64)
            place = (float(point[0]), float(point[1]))
        code, severity, phase, other, area, width, text = values
        found.append(FindingRow(str(code), str(severity), str(phase), str(other), None if area is None else float(area), None if width is None else float(width), str(text), place))
    return tuple(found)
