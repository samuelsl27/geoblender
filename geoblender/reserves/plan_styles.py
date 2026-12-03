# SPDX-License-Identifier: GPL-3.0-or-later
"""El estilo de QGIS de las capas de las fases y de los avances (spec 022, T35; HU-022-5; RF-022-14 y RF-022-26; RF-008-56; UI-31; plan 022 §5.2.3; ADR-0034).

QGIS aplica sin preguntar el estilo **por defecto** que una capa de un GeoPackage tiene en ``layer_styles``. :func:`style_for` da el de cada capa que escribe «Crear» (``res_phs_``, ``res_pvx_``,
``res_pfn_``, ``res_pad_``, ``res_afn_``, ``res_apx_`` y, de la spec 032, ``res_arl_``) **leyendo su contenido** (las fases y los periodos de cada una son abiertos); ``reserves.store.ResultWriter.commit`` lo escribe en la misma
transacción que la capa (``core.constraints.styles.write_layer_styles``), así que una capa que se reescribe (recalcular, T28 y T32) rehace su estilo.

**Color y rótulo** (UI-31): cada estilo es un renderizador por reglas cuyo **rótulo de leyenda** dice qué es y cuyo **color** lo distingue, y rotula el mapa con el campo que lo nombra:

- ``res_phs_``: una regla por fase, en su orden de prioridad, con el nombre de la fase y un color distinto (:data:`PALETTE`; con más fases que colores, vuelve al primero); el mapa lleva el ``name``.
- ``res_pvx_``: una regla («Vértice de fase»); el mapa lleva el ``number`` global del vértice.
- ``res_pfn_`` y ``res_afn_``: una regla por gravedad («Error», «Aviso») y otra para lo demás; el mapa lleva el ``code`` del hallazgo.
- ``res_pad_`` y ``res_apx_``: una regla por **periodo, en el orden de sus fechas**, con su nombre y **su fecha de fin** y un color por periodo (los mismos en las dos capas); el mapa lleva el frente, el
  periodo y la fecha (``res_pad_``) o el frente y el periodo (``res_apx_``).
- ``res_arl_`` (spec 032, T32; RF-032-23): **el estilo por tipo de las rampas de las capas de cortas** (T18): una regla por tipo de línea de una rampa por guía —«Rampa» (el eje), «Banda de rampa»,
  «Revuelta» y «Rellano», con los colores y los nombres de ``core.constraints.styles.PIT_KIND_COLORS``— y otra para lo demás; el mapa rotula el eje con la rampa y el periodo.

**Editable o no** (RF-008-56, P-10): en las capas de salida **todos** los campos llevan ``editable="0"`` (QGIS los da por de solo lectura en el formulario y la tabla) y la nota de la capa dice que la
regenera Geoblender y que no se edita a mano; la propuesta de los avances (``res_apx_``) **no marca ningún campo** y su nota dice que se corrige a mano y que cambiar su geometría deja obsoleto lo que la
usa. La marca de **capa** de solo lectura no viaja en un estilo (``core.constraints.styles``): la protección de la capa entera es el bloqueo de RF-008-56 (``qgis_editable``).

Solo ``core`` y la biblioteca estándar (nivel 9).
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from types import MappingProxyType

from ..core.constraints.styles import PIT_KIND_COLORS, QGIS_VERSION, StyleRow

__all__ = [
    "ADVANCE_FINDINGS_STYLE_NAME",
    "CONTOURS_STYLE_NAME",
    "ERROR_LABEL",
    "FAMILIES",
    "PALETTE",
    "PHASES_STYLE_NAME",
    "PHASE_FINDINGS_STYLE_NAME",
    "PROPOSAL_STYLE_NAME",
    "RAMP_KINDS",
    "RAMPS_STYLE_NAME",
    "VERTEX_LABEL",
    "VERTICES_STYLE_NAME",
    "WARNING_LABEL",
    "family_of",
    "style_for",
]

PHASES_STYLE_NAME = "Fases"
VERTICES_STYLE_NAME = "Vértices de las fases"
PHASE_FINDINGS_STYLE_NAME = "Hallazgos de las fases"
CONTOURS_STYLE_NAME = "Contornos de los avances"
ADVANCE_FINDINGS_STYLE_NAME = "Hallazgos de los avances"
PROPOSAL_STYLE_NAME = "Área avanzada propuesta"
RAMPS_STYLE_NAME = "Rampas de los avances"
"""Los nombres de los estilos (como mucho 30 caracteres, ``TEXT(30)`` de QGIS): por ellos se reconoce el que escribió Geoblender."""
VERTEX_LABEL = "Vértice de fase"
ERROR_LABEL = "Error"
WARNING_LABEL = "Aviso"
OTHER_PHASE_LABEL = "Otra fase"
OTHER_PERIOD_LABEL = "Otro periodo"
OTHER_LABEL = "Otro"
FAMILIES: tuple[str, ...] = ("phs", "pvx", "pfn", "pad", "afn", "apx", "arl")
"""Las familias de ``reserves.provenance`` con capa de estilo."""
PALETTE: tuple[tuple[int, int, int], ...] = (
    (0, 114, 178), (213, 94, 0), (0, 158, 115), (204, 121, 167), (230, 159, 0), (86, 180, 233), (140, 86, 30), (86, 54, 140), (200, 40, 40), (60, 60, 60), (120, 170, 40), (30, 200, 210))
"""Los colores de las fases y de los periodos, por orden (la paleta de Okabe e Ito y cinco más, para el orden de las fases y los periodos); con más, vuelve al primero."""
_OTHER_COLOR = (130, 130, 130)
_ERROR_COLOR = (213, 94, 0)
_WARNING_COLOR = (230, 159, 0)
_VERTEX_COLOR = (30, 30, 30)
_FILL_ALPHA = 110
_PROPOSAL_ALPHA = 40
_OUTLINE_MM = 0.5
_LINE_MM = 0.7
_PROPOSAL_MM = 0.9
_RAMP_MM = 0.9
"""El ancho de las líneas de las rampas (mm): el de las capas de cortas."""
RAMP_KINDS: tuple[str, ...] = ("ramp", "band", "switchback", "landing")
"""Los tipos de línea de ``res_arl_`` (spec 032, T32): los de una rampa por guía en las capas de cortas, con sus colores y sus nombres (``PIT_KIND_COLORS``)."""
_PIT_OTHER = ("Otro tipo", (110, 110, 110))
_NAME = re.compile(r"res_(?P<family>phs|pvx|pfn|pad|afn|apx|arl)_[a-z0-9_]+_v[0-9]+")
_STYLE_NAMES: Mapping[str, str] = MappingProxyType({
    "phs": PHASES_STYLE_NAME, "pvx": VERTICES_STYLE_NAME, "pfn": PHASE_FINDINGS_STYLE_NAME, "pad": CONTOURS_STYLE_NAME, "afn": ADVANCE_FINDINGS_STYLE_NAME, "apx": PROPOSAL_STYLE_NAME,
    "arl": RAMPS_STYLE_NAME})
_DESCRIPTIONS: Mapping[str, str] = MappingProxyType({
    "phs": "Geoblender: un color y un rótulo por fase, con su nombre en el mapa (no se edita a mano)",
    "pvx": "Geoblender: los vértices replanteables de las fases, con su número global en el mapa (no se edita a mano)",
    "pfn": "Geoblender: los hallazgos de las fases por gravedad, con su código en el mapa (no se edita a mano)",
    "pad": "Geoblender: un color y un rótulo con la fecha por periodo de avance, con el frente y el periodo en el mapa (no se edita a mano)",
    "afn": "Geoblender: los hallazgos de los avances por gravedad, con su código en el mapa (no se edita a mano)",
    "apx": "Geoblender: el área avanzada propuesta de cada frente y periodo, con los colores de los contornos (editable a mano)",
    "arl": "Geoblender: un color por tipo de línea de las rampas por guía de los avances (eje, banda, revuelta, rellano), como en las capas de cortas (no se edita a mano)"})
_NOTES: Mapping[str, str] = MappingProxyType({
    "phs": "Fases de esta versión (Geoblender): la regenera Geoblender al crear o recalcular la partición y no se edita a mano; si la edita, Geoblender la bloquea. Para cambiar una fase, "
           "defina o repare las fases.",
    "pvx": "Vértices replanteables de las fases de esta versión (Geoblender): no se edita a mano; si la edita, Geoblender la bloquea.",
    "pfn": "Hallazgos de las fases de esta versión (Geoblender): no se edita a mano; si la edita, Geoblender la bloquea.",
    "pad": "Contornos de los avances de esta versión (Geoblender): el borde de lo excavado por frente y periodo; no se edita a mano, para corregir un contorno use la capa propuesta. Si la edita, "
           "Geoblender la bloquea.",
    "afn": "Hallazgos de los avances de esta versión (Geoblender): no se edita a mano; si la edita, Geoblender la bloquea.",
    "apx": "Área avanzada propuesta por Geoblender para cada frente y periodo: es editable a mano; corrija el polígono de un avance y recalcule. Cambiar su geometría deja obsoleto el plan que la "
           "usa como contorno fijado.",
    "arl": "Rampas por guía de los avances de esta versión (Geoblender): el eje, la banda, las revueltas y los rellanos de cada una, con la rasante en la Z; la regenera Geoblender al crear o "
           "recalcular los avances y no se edita a mano (para cambiar una rampa, mueva su guía o sus valores y recalcule). Si la edita, Geoblender la bloquea."})
_CATEGORIES = "Symbology|Labeling|Forms|Notes"
_DOCTYPE = "<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>\n"
_POLYGON, _LINE, _POINT = "fill", "line", "marker"
_PLACEMENT = {_POLYGON: 1, _LINE: 2, _POINT: 1}
"""La colocación del rótulo (``Qgis.LabelPlacement``): sobre el punto para polígonos y puntos, paralela a la línea para líneas."""


def family_of(table: object) -> str | None:
    """La familia (``phs``, ``pvx``, ``pfn``, ``pad``, ``afn``, ``apx`` o ``arl``) de la capa ``table`` (``res_phs_<código>_<vNN>``…) o ``None`` si no es una de las capas de las fases y los avances."""
    found = _NAME.fullmatch(table) if isinstance(table, str) else None
    return None if found is None else found["family"]


def _attr(text: str) -> str:
    return text.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def _color(rgb: tuple[int, int, int], alpha: int = 255) -> str:
    return f"{rgb[0]},{rgb[1]},{rgb[2]},{alpha}"


def _symbol(index: int, kind: str, rgb: tuple[int, int, int], *, alpha: int = 255, width_mm: float = _OUTLINE_MM, size_mm: float = 3.0) -> str:
    """El símbolo ``index`` de la geometría ``kind``: un relleno con su contorno, una línea continua o un círculo."""
    if kind == _POLYGON:
        layer_class, options = "SimpleFill", (
            ("color", _color(rgb, alpha)), ("joinstyle", "bevel"), ("outline_color", _color(rgb)), ("outline_style", "solid"), ("outline_width", f"{width_mm:g}"),
            ("outline_width_unit", "MM"), ("style", "solid"))
    elif kind == _LINE:
        layer_class, options = "SimpleLine", (
            ("capstyle", "round"), ("joinstyle", "round"), ("line_color", _color(rgb)), ("line_style", "solid"), ("line_width", f"{width_mm:g}"), ("line_width_unit", "MM"))
    else:
        layer_class, options = "SimpleMarker", (
            ("color", _color(rgb, alpha)), ("name", "circle"), ("outline_color", _color(rgb)), ("outline_style", "solid"), ("outline_width", "0.4"), ("outline_width_unit", "MM"),
            ("size", f"{size_mm:g}"), ("size_unit", "MM"))
    lines = "\n".join(f'      <Option name="{key}" type="QString" value="{value}"/>' for key, value in options)
    return (f'   <symbol type="{kind}" name="{index}" alpha="1" clip_to_extent="1" force_rhr="0">\n    <layer class="{layer_class}" enabled="1" locked="0" pass="0">\n'
            f'     <Option type="Map">\n{lines}\n     </Option>\n    </layer>\n   </symbol>')


def _sql(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _renderer(family: str, kind: str, items: Sequence[tuple[str, str, tuple[int, int, int]]], **look: float) -> str:
    """El renderizador por reglas de la capa ``family``: cada ``(rótulo, filtro, color)`` con su símbolo; las claves de las reglas son fijas (el mismo texto cada vez)."""
    number = FAMILIES.index(family) + 1
    rules, symbols = [], []
    for index, (label, condition, rgb) in enumerate(items):
        rules.append(f'   <rule key="{{7c1d0e22-{number:04x}-4e8b-9a51-6d2e7c1b{index + 1:04x}}}" filter="{_attr(condition)}" label="{_attr(label)}" symbol="{index}"/>')
        symbols.append(_symbol(index, kind, rgb, **look))
    return (' <renderer-v2 type="RuleRenderer" symbollevels="0" enableorderby="0" forceraster="0" referencescale="-1">\n'
            f'  <rules key="{{7c1d0e22-{number:04x}-4e8b-9a51-6d2e7c1b0000}}">\n' + "\n".join(rules) + "\n  </rules>\n  <symbols>\n" + "\n".join(symbols) + "\n  </symbols>\n </renderer-v2>\n")


def _labeling(field: str, *, expression: bool, kind: str) -> str:
    """El rótulo del mapa: el campo (o la expresión) ``field``, en letra pequeña con un halo blanco para que se lea sobre cualquier color."""
    return (' <labeling type="simple">\n  <settings calloutType="simple">\n'
            f'   <text-style fieldName="{_attr(field)}" isExpression="{int(expression)}" fontSize="9" fontSizeUnit="Point" fontFamily="" namedStyle="Regular" '
            'textColor="30,30,30,255" textOpacity="1" multilineHeight="1" previewBkgrdColor="255,255,255,255">\n'
            '    <text-buffer bufferDraw="1" bufferSize="0.8" bufferSizeUnits="MM" bufferColor="255,255,255,255" bufferOpacity="1" bufferJoinStyle="128"/>\n   </text-style>\n'
            f'   <placement placement="{_PLACEMENT[kind]}" priority="5" dist="0" distUnits="MM"/>\n'
            '   <rendering scaleVisibility="0" obstacle="1" labelPerPart="0" limitNumLabels="0" displayAll="0" upsidedownLabels="0" fontLimitPixelSize="0"/>\n'
            "  </settings>\n </labeling>\n")


def _qml(family: str, kind: str, items: Sequence[tuple[str, str, tuple[int, int, int]]], labeling: str, fields: Sequence[str], **look: float) -> str:
    """El documento QML de la capa ``family``: simbología, rótulo, la nota de la capa y, en las salidas, todos los campos de solo lectura."""
    editable = ""
    if family != "apx":
        editable = " <editable>\n" + "\n".join(f'  <field name="{_attr(name)}" editable="0"/>' for name in fields) + "\n </editable>\n"
    return (f"{_DOCTYPE}<qgis version=\"{QGIS_VERSION}\" styleCategories=\"{_CATEGORIES}\" labelsEnabled=\"1\">\n{_renderer(family, kind, items, **look)}{labeling}"
            f' <userNotes value="{_attr(_NOTES[family])}"/>\n{editable}</qgis>\n')


def _fields_of(conn: sqlite3.Connection, table: str) -> list[str]:
    """Los campos que tiene de verdad la capa ``table``: sus columnas menos la de la geometría (que QGIS no cuenta entre sus campos)."""
    geometry = {str(row[0]) for row in conn.execute("SELECT column_name FROM gpkg_geometry_columns WHERE table_name = ?", (table,))}
    return [str(row[1]) for row in conn.execute(f'PRAGMA table_info("{table}")') if str(row[1]) not in geometry]


def _distinct(rows: Iterable[tuple[str, ...]]) -> list[tuple[str, ...]]:
    """``rows`` sin repetir su primer elemento, en su orden."""
    seen: dict[str, tuple[str, ...]] = {}
    for row in rows:
        seen.setdefault(row[0], row)
    return list(seen.values())


def _by_severity() -> list[tuple[str, str, tuple[int, int, int]]]:
    return [(ERROR_LABEL, '"severity" = \'error\'', _ERROR_COLOR), (WARNING_LABEL, '"severity" = \'warning\'', _WARNING_COLOR), (OTHER_LABEL, "ELSE", _OTHER_COLOR)]


def _by_period(conn: sqlite3.Connection, table: str, period: str, name: str) -> list[tuple[str, str, tuple[int, int, int]]]:
    """Una regla por periodo de ``table`` (campos ``period``/``periodo``, su nombre y ``end_date``), en el orden de sus fechas de fin, con el nombre y la fecha en el rótulo."""
    query = f"SELECT \"{period}\", coalesce(\"{name}\", ''), coalesce(\"end_date\", '') FROM \"{table}\" ORDER BY coalesce(\"end_date\", ''), fid"
    rows = conn.execute(query).fetchall()
    items: list[tuple[str, str, tuple[int, int, int]]] = []
    for number, (code, shown, end) in enumerate(_distinct((str(a), str(b), str(c)) for a, b, c in rows)):
        label = f"{shown or code} (hasta {end})" if end else (shown or code)
        items.append((label, f'"{period}" = {_sql(code)}', PALETTE[number % len(PALETTE)]))
    items.append((OTHER_PERIOD_LABEL, "ELSE", _OTHER_COLOR))
    return items


def style_for(conn: sqlite3.Connection, table: str) -> StyleRow | None:
    """El estilo por defecto de la capa ``table`` leyendo su contenido por ``conn`` (véase el módulo): las fases, los periodos y los campos que tiene de verdad. ``None`` si ``table`` no es una de
    las capas de las fases y los avances (:func:`family_of`) o no existe."""
    family = family_of(table)
    if family is None or conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is None:
        return None
    fields = _fields_of(conn, table)
    if family == "phs":
        rows = conn.execute(f'SELECT name FROM "{table}" ORDER BY phase_order, fid').fetchall()
        items = [(name, f'"name" = {_sql(name)}', PALETTE[number % len(PALETTE)]) for number, (name,) in enumerate(_distinct((str(row[0]),) for row in rows))]
        items.append((OTHER_PHASE_LABEL, "ELSE", _OTHER_COLOR))
        qml = _qml(family, _POLYGON, items, _labeling("name", expression=False, kind=_POLYGON), fields, alpha=_FILL_ALPHA)
    elif family == "pvx":
        qml = _qml(family, _POINT, [(VERTEX_LABEL, "TRUE", _VERTEX_COLOR)], _labeling("number", expression=False, kind=_POINT), fields, size_mm=1.8)
    elif family in ("pfn", "afn"):
        qml = _qml(family, _POINT, _by_severity(), _labeling("code", expression=False, kind=_POINT), fields)
    elif family == "arl":
        items = [(PIT_KIND_COLORS[kind][0], f'"kind" = {_sql(kind)}', PIT_KIND_COLORS[kind][1]) for kind in RAMP_KINDS]
        items.append((_PIT_OTHER[0], "ELSE", _PIT_OTHER[1]))
        expression = "CASE WHEN \"kind\" = 'ramp' THEN \"ramp_name\" || ' · ' || \"period_name\" END"
        qml = _qml(family, _LINE, items, _labeling(expression, expression=True, kind=_LINE), fields, width_mm=_RAMP_MM)
    elif family == "pad":
        items = _by_period(conn, table, "period", "period_name")
        expression = "\"front_name\" || ' · ' || \"period_name\" || ' · ' || \"end_date\""
        qml = _qml(family, _LINE, items, _labeling(expression, expression=True, kind=_LINE), fields, width_mm=_LINE_MM)
    else:
        items = _by_period(conn, table, "periodo", "period_name")
        expression = "\"front_name\" || ' · ' || \"period_name\""
        qml = _qml(family, _POLYGON, items, _labeling(expression, expression=True, kind=_POLYGON), fields, alpha=_PROPOSAL_ALPHA, width_mm=_PROPOSAL_MM)
    return StyleRow(_STYLE_NAMES[family], _DESCRIPTIONS[family], qml)
