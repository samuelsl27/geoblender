# SPDX-License-Identifier: GPL-3.0-or-later
"""La ventana de «Escombrera por tongadas…»: las listas del diálogo, el resumen de «Calcular» y lo que cuesta (spec 031, T29; HU-031-1; RF-031-01, RF-031-02, RF-031-06, RF-031-19, RF-031-22 y RF-031-23; plan 031
§5.3.3 y §5.5; UI-01 a UI-04, UI-06 a UI-09, UI-12, UI-14, UI-15, UI-16, UI-18, UI-19, UI-21 y UI-24; comprobación en pantalla en la T38).

Aquí no se calcula nada ni se escribe nada (``bl`` presenta): las **listas vivas** del diálogo (``EnumProperty`` conserva sus textos, ``docs/trampas.md`` §3: las capas de polígonos y de sumideros, los
perfiles de banco y los campos de nombres de cada capa, leídos del proyecto al abrir la ventana, **con el nombre de la persona** y nunca la clave: UI-04, UI-08), **el resumen** de un destino calculado y sin
crear (``design.dump_store.DumpSummary``; :func:`summary_lines`: las cifras, los hallazgos con su lugar y, **en ámbar, lo que pide su confirmación expresa**, con la cifra y el tope: UI-09, UI-15) y **lo que cuesta
calcularlo**, en segundos y antes de empezar (:func:`cost_text`; UI-24). La orden es de ``bl.ops.des_dump``.

**El panel «Rellenos y escombreras»** (T30; HU-031-2, HU-031-3; RF-031-13, RF-031-22; UI-01, UI-04, UI-05, UI-07, UI-20, UI-28, UI-29): ``GEOBLENDER_PT_des_fills`` (la barra N, pestaña «Planificación», y su
ventana con ``wm.call_panel``; «Gestor de rellenos…» la abre) es **el gestor de los destinos del estéril y del balance de tierras**. No es un diálogo (UI-01: dos tablas no caben en 1920 × 1001 a 1,5556): son
**tres secciones plegables y solo hay una abierta** —los **destinos** de la versión activa (su prioridad, su tipo, su capacidad y su estado), los **periodos** del plan del balance elegido (sus destinos abiertos
y sus excedentes) y la caja **«Balance»** (el déficit o la holgura, el K máximo admisible y si está al día)—; cada lista tiene «Añadir», «Editar…» y «Quitar» (un diálogo corto por fila, ``bl.ops.res_balance`` y
``bl.ops.des_dump``). El panel **no calcula ni lee el proyecto al dibujar**: :func:`refresh_fills` lee lo guardado y lo deja en ``WindowManager.geoblender_res_panels``; dibujar solo lo muestra. Cada dato se edita en
**un solo sitio** (UI-29): el diálogo de su fila; los destinos, con su diálogo de crear y el «Cambiar…» de la 008, y «Quitar» un destino es **descartarlo** (UI-20: dice lo que se apoya en él y pide el motivo).

El resumen del diálogo se recorta a :data:`SUMMARY_ROWS` filas (UI-01: «Crear destino» y «Cancelar» se ven enteros a 1,0, 1,25 y 1,5556; ``design.preview.fit_summary``: primero las cifras, después las alertas y,
si caben, las notas; una línea dice cuántas faltan); el informe de la orden las lleva todas.

Perezoso (RNF-001-03): el dominio (``design.dump_card``) se importa al escribir los hallazgos, no al habilitar.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

import bpy

from ...core.errors import GeoblenderError
from ...core.i18n import format_number, language, tr
from ..props.res import WINDOW_MANAGER_PROPERTY
from ..scene import project_session
from ..scene import versions as scene_versions
from . import constraint_panels, core_panel, des_panels, labels
from .res_panels import NOT_SHOWN

__all__ = [
    "BalanceChoice", "COST_S_PER_CELL", "EXPORT_BALANCE", "FILLS_PANEL", "NONE", "PlacedDump", "SECTIONS", "SUMMARY_ROWS", "balance_choices", "balance_items", "classes", "cost_text", "current_cost",
    "field_items", "k_shown", "readable_starts", "start_items", "start_labels", "fills_choices", "fills_plan_chosen", "fills_view", "finding_text", "forget_fills", "head_lines", "install", "layer_items", "localize", "next_priority", "profile_items", "profile_names",
    "refresh_balances", "refresh_choices", "refresh_fills", "section_opened", "sink_items", "stage_excavations", "summary_lines", "uninstall",
]

LOGGER = logging.getLogger("geoblender.bl.ui")

NONE = des_panels.NO_ZONE
"""El identificador de «ninguno» de las listas opcionales (el mismo que usan las demás órdenes de diseño)."""
COST_S_PER_CELL = 3.5e-6
"""Los segundos de calcular un destino por celda de la rejilla del proyecto: **una estimación** (3,5 s por millón de celdas; plan 031 §1 y §7.3: la envolvente, la curva de capacidad y dos pasadas del *priority-flood*
a 0,94 µs por celda) que se dice **antes de calcular** como orden de magnitud (UI-24); la medida de verdad es de la T33. No es una cifra minera."""
SUMMARY_ROWS = 20
"""Las filas de etiqueta, ya partidas al ancho del diálogo, que enseña como mucho el resumen de «Calcular» un destino (UI-01): sale de la ventana de 1001 px a la escala efectiva 1,5556 (≈ 643 px de diálogo): el
título, el resumen, el campo del motivo y los botones, ≈ 190 px, y 20 px por fila. Lo demás lo lleva el informe de la orden."""


@dataclass
class _Choices:
    """Las listas vivas del diálogo (los ``items`` de un ``EnumProperty`` han de seguir vivos): lo que leyó :func:`refresh_choices`; sin proyecto, «—»."""

    layers: list[tuple[str, str, str]] = field(default_factory=list)
    sinks: list[tuple[str, str, str]] = field(default_factory=list)
    profiles: list[tuple[str, str, str]] = field(default_factory=list)
    fields: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)
    cost: str = ""
    start_labels: dict[str, str] = field(default_factory=dict)
    starts: list[tuple[str, str, str]] = field(default_factory=list)


_CHOICES = _Choices()


def _fixed() -> None:
    """Las listas sin nada del proyecto: «—» (o «ninguna»)."""
    _CHOICES.layers = [(NONE, NOT_SHOWN, tr("There are no layers of polygons in the project"))]
    _CHOICES.sinks = [(NONE, tr("No sinks"), tr("No layer of declared sinks: only the edge of the data drains"))]
    _CHOICES.profiles = [(NONE, NOT_SHOWN, tr("There are no bench profiles in the project"))]
    _CHOICES.fields = {}
    _CHOICES.cost = ""
    _CHOICES.start_labels, _CHOICES.starts = {}, []


def _name_fields(columns: Any) -> list[tuple[str, str, str]]:
    """Los campos de **texto** de una capa para el nombre de cada polígono: primero la propuesta («Automático»: ``nombre`` o ``name`` o, sin ellos, el número) y después los de la capa, con su nombre tal cual lo tiene."""
    first = (NONE, tr("Automatic"), tr("The field «nombre» or «name» or, without it, the number (fid)"))
    return [first, *((column.field, column.field, tr("Text field of the layer")) for column in columns if column.sql_type == "TEXT")]


def refresh_choices(project: Any) -> None:
    """Vuelve a leer de ``project`` las listas del diálogo de «Escombrera por tongadas…» (plan 031 §5.3.3): las capas de **polígonos** (los perímetros, **un destino por polígono o por grupo**), las de **puntos o
    polígonos** (los sumideros declarados, opcionales: H-15), los **perfiles de banco** y los campos de texto de cada capa de polígonos; y lo que cuesta calcular en la rejilla de este proyecto
    (:func:`cost_text`). Se llama tras ``des_panels.refresh_choices`` y ``des_panels.refresh_platform_choices`` (las superficies). Solo lee; si no se puede leer, el error sigue."""
    from ...design import profiles as design_profiles  # al usarlo: habilitar no carga el cálculo
    from ...gis import store as gis_store

    _fixed()
    found = constraint_panels.search_layers(project)
    polygons = [name for name, kind in found if kind == "polygon"]
    if polygons:
        _CHOICES.layers = [(name, constraint_panels.layer_label(name), tr("Layer of polygons")) for name in polygons]
        for source in gis_store.feature_sources(project, polygons):
            _CHOICES.fields[source.name] = _name_fields(source.columns)
    _CHOICES.sinks = [*_CHOICES.sinks, *((name, constraint_panels.layer_label(name), tr("Layer of polygons") if kind == "polygon" else tr("Layer of points"))
                                         for name, kind in found if kind in ("polygon", "point"))]
    with project.read() as conn:
        profiles = design_profiles.read_profiles(conn)
        _CHOICES.start_labels = _read_start_labels(project, conn)
    if profiles:
        _CHOICES.profiles = [(item.code, item.name, tr("Bench profile")) for item in profiles]
    _CHOICES.cost = cost_text(project)


# --- La lista de «Superficie de apoyo» (T46; H3-6) ------------------------------------------------------------------------------------------

_LISTED_CODE = re.compile(r" \([A-Z]{3}-[0-9]{3,}\)$")
"""El código con que la lista de partida de las demás órdenes acaba el rótulo de una entidad: «(DMP-003)»."""


def start_labels() -> dict[str, str]:
    """Cómo se lee cada fila de «Superficie de apoyo» que leyó :func:`refresh_choices` (identificador → rótulo)."""
    return _CHOICES.start_labels


def _stage_label(conn: sqlite3.Connection, project: Any, version_uid: str, name: str, dumps: dict[str, str], plans: dict[str, Any]) -> str:
    """El rótulo del estado de un destino (``des_dst_<destino>_<periodo>``): «Estado de «Escombrera A» al final de «Enero»», con el nombre del destino y el del periodo del plan del balance que dio el estado.
    Sin poder saberlo, «Estado de un destino»: nunca el nombre del dato. ``plans`` guarda cada plan ya leído por la tabla de su balance (con muchos estados se lee una vez). Solo lee."""
    import json

    from ...design import provenance as design_provenance  # al usarlo: habilitar no carga el cálculo
    from ...reserves import balance_plan_store
    from ...reserves import provenance as res_provenance

    row = conn.execute("SELECT o.settings FROM gb_dataset AS d JOIN gb_operation AS o ON o.uid = d.operation_uid WHERE d.name = ? AND d.version_uid = ? AND d.status = 'current'",
                       (name, version_uid)).fetchone()
    try:
        table = str(json.loads(str(row[0])).get("balance", "")) if row is not None else ""
        if table not in plans:
            code = table.removeprefix(res_provenance.FAMILIES_BY_CODE[res_provenance.BALANCE_TABLE].prefix)
            plans[table] = balance_plan_store.read_balance(project, code, version=version_uid, conn=conn) if code else None
    except (GeoblenderError, ValueError, AttributeError):
        table = ""
    plan = plans.get(table)
    for dump, shown in dumps.items():
        for period in () if plan is None else plan.periods:
            if design_provenance.dataset_name(design_provenance.DUMP_STAGE_GRID, f"{dump}_{period.code}") == name:
                return tr("State of «{dump}» at the end of «{period}»", dump=shown, period=period.shown)
    return tr("State of a waste dump")


def _read_start_labels(project: Any, conn: sqlite3.Connection) -> dict[str, str]:
    """Los rótulos de las filas de «Superficie de apoyo» sin códigos ni claves (UI-08), leídos con ``conn`` para las filas de la lista de partida ya leída (``des_panels.platform_start_items``): cada entidad, por
    su tipo y su nombre; el estado de un destino, por el destino y el periodo; las demás rejillas, por el nombre que da su módulo (``core.views.titles``) o, sin él, el legible. Solo lee."""
    from ...core.views import card  # al usarlo: habilitar no carga el cálculo
    from ...design import entities
    from ...design import provenance as design_provenance

    version = scene_versions.active_version() or ""
    found: dict[str, str] = {}
    dumps: dict[str, str] = {}
    plans: dict[str, Any] = {}
    for entry in entities.registry(project, version, conn=conn) if version else ():
        record = entry.record
        if record.kind == entities.EntityKind.DUMP:
            dumps[str(record.code)] = str(record.name)
        found[entities.surface_ref(record.code)] = tr("{kind} «{name}»", kind=entities.kind_label(entities.entity_type(record.kind).op_type, language()), name=record.name)
    stage = design_provenance.FAMILIES_BY_CODE[design_provenance.DUMP_STAGE_GRID].prefix
    for identifier, label, _about in des_panels.platform_start_items(None, None):
        if identifier != label:
            continue  # ya tiene su nombre (una entidad, el MDT de un avance, «—»)
        found[identifier] = _stage_label(conn, project, version, identifier, dumps, plans) if identifier.startswith(stage) else card.dataset_title(project, conn, version, identifier)
    return found


def readable_starts(items: list[tuple[str, str, str]], labels_read: dict[str, str]) -> list[tuple[str, str, str]]:
    """Las filas ``items`` de la lista de partida con su rótulo sin códigos ni claves (UI-08): el leído en ``labels_read``; sin él, el de la lista sin el código de la entidad o, si es el nombre del dato, el
    legible. Los identificadores no cambian; dos filas que se leerían igual se distinguen por su descripción."""
    from ...core.views.card import readable_name  # al usarlo: habilitar no lo carga

    found = []
    for identifier, label, about in items:
        shown = labels_read.get(identifier)
        if shown is None:
            shown = readable_name(identifier) if label == identifier else _LISTED_CODE.sub("", label)
        found.append((identifier, shown, about))
    repeated = {label for label, count in Counter(item[1] for item in found).items() if count > 1}
    return [(identifier, f"{label} · {about}" if label in repeated else label, about) for identifier, label, about in found]


def start_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las superficies de apoyo que ofrece «Escombrera por tongadas…»: las de partida de las órdenes de diseño, con su rótulo sin códigos ni claves (:func:`readable_starts`; una lista viva del módulo)."""
    _CHOICES.starts = readable_starts(des_panels.platform_start_items(None, None), _CHOICES.start_labels)
    return _CHOICES.starts


def layer_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las capas de polígonos del proyecto (los perímetros; una lista viva del módulo); sin ninguna, «—»."""
    if not _CHOICES.layers:
        _fixed()
    return _CHOICES.layers


def sink_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """«Ninguna» y las capas de puntos o polígonos (los sumideros declarados)."""
    if not _CHOICES.sinks:
        _fixed()
    return _CHOICES.sinks


def profile_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los perfiles de banco del proyecto (su código y su nombre); sin ninguno, «—»."""
    if not _CHOICES.profiles:
        _fixed()
    return _CHOICES.profiles


def field_items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los campos de texto de la capa elegida en ``self`` (una lista viva del módulo); de una capa que no se leyó, solo la propuesta."""
    found = _CHOICES.fields.get(str(getattr(self, "layer", "")))
    return found if found else _name_fields(())


def profile_names() -> dict[str, str]:
    """El nombre de cada perfil de banco por su código (los que leyó :func:`refresh_choices`): lo que el resumen dice, no la clave (UI-08)."""
    return {code: name for code, name, _about in _CHOICES.profiles if code != NONE}


def cost_text(project: Any) -> str:
    """Lo que cuesta calcular un destino en la rejilla de ``project``, **antes de empezar** (UI-24): «El cálculo tarda unos 14 s con la rejilla de este proyecto (4 000 000 celdas); Esc lo cancela». Es una
    estimación por celda (:data:`COST_S_PER_CELL`); con una rejilla tan pequeña que se hace en menos de 1 s, lo dice. ``""`` si no se puede leer la rejilla."""
    from ...gis.grid import project_grid  # al usarlo: habilitar no lo carga

    record = getattr(project, "record", None)
    if record is None:
        return ""
    try:
        grid = project_grid(record.window, float(record.grid_step_m))
        cells = int(grid.nrows) * int(grid.ncols)
    except (GeoblenderError, ValueError, AttributeError):
        LOGGER.debug("No se pudo leer la rejilla del proyecto para estimar el cálculo del destino", exc_info=True)
        return ""
    seconds = cells * COST_S_PER_CELL
    if seconds < 1.0:
        return tr("Computing takes less than 1 s on the grid of this project; Esc cancels it")
    return tr("Computing takes about {seconds} s on the grid of this project ({cells} cells); Esc cancels it", seconds=format_number(round(seconds), 0), cells=format_number(cells, 0))


def current_cost() -> str:
    """Lo que dice :func:`cost_text` de la rejilla del proyecto que leyó :func:`refresh_choices` (``""`` sin proyecto)."""
    return _CHOICES.cost


def next_priority(project: Any) -> int:
    """La prioridad que propone el diálogo: **la siguiente a la de los destinos ya creados** en la versión activa (1 se rellena primero: H-8) o 1 si no hay ninguno. Es una propuesta que se enseña y se puede
    cambiar (UI-03): una prioridad repetida se rechaza con su cuarteto (RF-031-02). Solo lee."""
    from ...design import entities, entity_store  # al usarlo: habilitar no carga el cálculo

    version = scene_versions.active()
    if version is None:
        return 1
    taken: list[int] = []
    try:
        for entry in entities.registry(project, version.uid):
            if entry.record.kind != entities.EntityKind.DUMP or entry.record.state == entities.EntityState.DISCARDED:
                continue
            value = entity_store.entity_parameters(project, entry.record.code, version=version).get("priority")
            if value is not None:
                taken.append(int(value))
    except (GeoblenderError, sqlite3.Error, OSError, ValueError):
        LOGGER.debug("No se pudieron leer las prioridades de los destinos", exc_info=True)
    return max(taken, default=0) + 1


# --- El resumen ---------------------------------------------------------------------------------------


def _n(value: float | None, decimals: int = 0) -> str:
    return NOT_SHOWN if value is None else format_number(value, decimals)


def k_shown(value: float) -> str:
    """Un K máximo admisible como se escribe en el panel, la ficha y la leyenda: el mismo formato que en el aviso de la ventana (``reserves.balance_model.k_text``: truncado a la baja; UI-07; T46 y T48)."""
    from ...reserves.balance_model import k_text  # al usarlo: habilitar no carga el cálculo

    return k_text(value).shown(language())


def _kind_text(kind: str) -> str:
    return tr("Fill of a pit") if kind == "hole" else tr("Exterior waste dump")


def finding_text(item: Any, *, periods: Mapping[str, str] | None = None) -> str:
    """Un hallazgo del destino escrito con **un formato por magnitud** (UI-07) y **sin la clave interna** de un parámetro (UI-08: un tope sin declarar dice el nombre del parámetro): lo mismo que dice su ficha.
    ``periods``: el nombre de cada periodo (código → nombre), para un hallazgo de un estado (T51; H3R-4)."""
    from ...design import dump_card  # al usarlo: habilitar no carga el cálculo

    return dump_card.FindingFact(item.code, item.period, item.value, item.limit, item.area_m2, item.volume_m3, item.place, item.values).text(language(), periods=periods)


def head_lines(calculation: Any) -> list[tuple[str, bool]]:
    """Las cifras del resumen de un destino calculado (``design.dump_store.DumpSummary``): su nombre, su tipo, su perfil (con su nombre) y sus bancos; el volumen, el área y la altura máxima; y la capacidad con la
    cota de coronación (la del último periodo en un relleno de hueco). Con **un formato por magnitud** (m³ y m² enteros, alturas y cotas con dos decimales)."""
    summary = calculation.summary
    names = profile_names()
    profile = tr(" · profile «{profile}»", profile=names.get(summary.profile, summary.profile)) if summary.profile else ""
    benches = tr("1 bench") if summary.benches == 1 else tr("{count} benches", count=_n(summary.benches))
    lines = [(tr("Dump «{name}» · {kind}{profile}: {benches}", name=calculation.name, kind=_kind_text(summary.kind), profile=profile, benches=benches), False),
             (tr("Fill {volume} m³ in {area} m² · up to {height} m high", volume=_n(summary.volume_m3), area=_n(summary.area_m2), height=_n(summary.height_max_m, 2)), False)]
    if summary.capacity_m3 is not None:
        crown = tr(" · crown at {crown} m", crown=_n(summary.crown_m, 2)) if summary.crown_m is not None else ""
        lines.append((tr("Capacity {capacity} m³{crown}", capacity=_n(summary.capacity_m3), crown=crown), False))
    return lines


def summary_lines(calculation: Any, *, dialog: bool = False) -> list[tuple[str, bool]]:
    """El resumen de un destino calculado y sin crear (RF-031-19, RF-031-06; ``design.dump_store.DumpSummary``), línea a línea y en el idioma de Geoblender: las cifras (:func:`head_lines`), **cada hallazgo** (los
    topes superados, lo que las restricciones le quitan, las depresiones creadas con su volumen y su cota de desborde y su lugar, los topes sin declarar…, **en ámbar** y escritos una vez: UI-09) y las notas del
    cálculo. Un tope superado dice **la cifra y el tope** y que no se crea sin la confirmación expresa y su motivo (RF-031-06, UI-15): el botón que crea lo confirma. Con ``dialog``, recortado a
    :data:`SUMMARY_ROWS` filas (``design.preview.fit_summary``); el informe de la orden lleva el resumen entero."""
    summary = calculation.summary
    lines = head_lines(calculation)
    head = len(lines)
    for item in summary.findings:
        lines.append((finding_text(item), True))
    for notice in calculation.outcome.notices:
        lines.append((notice.text(language()), notice.severity == "warning"))
    if not dialog:
        return lines
    from ...design import preview  # al usarlo: habilitar no carga el cálculo

    return preview.fit_summary(lines, des_panels._dialog_rows, SUMMARY_ROWS, protect=head, more=des_panels._lines_more_text)


# --- Los balances de la versión, para «Estado de los destinos…» y «Cerrar al volumen del balance…» (T31) ----------------------------------------------------


@dataclass(frozen=True, slots=True)
class PlacedDump:
    """Un destino de un balance para los diálogos (T31): su ``code``, su ``name``, su ``priority``, su ``capacity_m3`` y lo ``placed_m3`` acumulado hasta el último periodo (CALCULADO; ``None`` si falta un K).
    Lo mismo que ``reserves.balance_card.PlacedDump``: ``bl.ui`` no importa el cálculo al habilitar (RNF-001-03)."""

    code: str
    name: str
    priority: int | None
    capacity_m3: float | None
    placed_m3: float | None


@dataclass(frozen=True, slots=True)
class BalanceChoice:
    """Un balance vigente de la versión activa para los diálogos (T31; UI-04: lo que se elige, con el nombre de la persona): el ``code`` y el ``name`` de su plan, el nombre de su ``table`` de datos, la causa de
    que esté obsoleto (``""`` si está al día), sus ``periods`` (código y nombre, en su orden) y sus ``dumps`` con lo que colocó en cada uno (:class:`PlacedDump`, CALCULADO)."""

    code: str
    name: str
    table: str
    stale_cause: str
    periods: tuple[tuple[str, str], ...]
    dumps: tuple[PlacedDump, ...]


@dataclass(eq=False)
class _Balances:
    """Lo leído de los balances de la versión activa (listas vivas del módulo: Blender no copia lo que devuelve un ``items``)."""

    items: list[BalanceChoice] = field(default_factory=list)
    lists: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)


_BALANCES = _Balances()


def balance_choices() -> _Balances:
    """Los balances que leyó :func:`refresh_balances`."""
    return _BALANCES


def refresh_balances(project: Any) -> None:
    """Vuelve a leer de ``project`` los balances vigentes de la versión activa (T31): de cada uno su plan, su estado —**obsoleto con su causa**: un balance obsoleto no se usa para cerrar un destino, UI-25—, los
    nombres de sus periodos y lo colocado en cada destino. Solo lee; sin versión activa, ninguno; si no se puede leer, el error sigue."""
    from ...reserves import balance_card, balance_plan_store  # al usarlo: habilitar no carga el cálculo

    version = scene_versions.active()
    _BALANCES.items = []
    if version is None:
        return
    found: list[BalanceChoice] = []
    with project.read() as conn:
        for balance in balance_card.read_version_balances(conn, version.uid, language=language()):
            plan = balance_plan_store.read_balance(project, balance.code, version=version.uid, conn=conn)
            names = {} if plan is None else {item.code: item.shown for item in plan.periods}
            found.append(BalanceChoice(balance.code, balance.name, balance.table, balance.stale_cause, tuple((period, names.get(period, period)) for period in balance.periods),
                                        tuple(PlacedDump(item.code, item.name, item.priority, item.capacity_m3, item.placed_m3) for item in balance.dumps)))
    _BALANCES.items = found


def balance_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los balances de la versión activa por el nombre de su plan (el código es el valor); sin ninguno, «—» con el porqué en su descripción (UI-13)."""
    about = tr("Earth balance of the active version")
    _BALANCES.lists["balance"] = ([(item.code, item.name, about) for item in _BALANCES.items]
                                  or [(NONE, NOT_SHOWN, tr("There is no earth balance in this version: «Earthworks balance…» creates the first one"))])
    return _BALANCES.lists["balance"]


def stage_excavations(project: Any, version_uid: str, plan_code: str) -> tuple[tuple[str, str], ...]:
    """Las excavaciones del plan de avances de la 022 que corresponden a los periodos del plan del balance ``plan_code`` (``(periodo, nombre del dato res_exc_…)``; RF-031-24): de cada periodo cuya fuente es un
    plan de avances, la excavación de ese plan **en el periodo del mismo código**, si está en la versión. Sin plan de avances, ninguna: no hay nada que comprobar. Solo lee."""
    from ...core.datasets import registry as dataset_registry  # al usarlo: habilitar no carga el cálculo
    from ...reserves import balance_plan_store
    from ...reserves import provenance as declared

    plan = balance_plan_store.read_balance(project, plan_code, version=version_uid)
    if plan is None:
        return ()
    found: list[tuple[str, str]] = []
    with project.read() as conn:
        for period in plan.periods:
            if not period.is_advances or not period.source:
                continue
            name = declared.dataset_name(declared.ADVANCE_EXCAVATION, f"{period.source}_{period.code}")
            record = dataset_registry.get(conn, name, version_uid=version_uid)
            if record is not None and record.live:
                found.append((period.code, name))
    return tuple(found)


# --- El panel «Rellenos y escombreras» (T30) ------------------------------------------------------------------------------------------------

FILLS_PANEL = "GEOBLENDER_PT_des_fills"
"""El panel de la barra N y su ventana (``wm.call_panel``): lo abre ``geoblender.des_edit_fills``."""
FILLS_LIST = "GEOBLENDER_UL_des_fills"
FILLS_PICKS = "GEOBLENDER_UL_des_fill_picks"
FILLS_ORDER = 5
"""Su sitio en la pestaña «Planificación» (tras el plan de avances)."""
FILLS_UNITS = 36
"""Su ancho como ventana, en unidades de la interfaz (el del plan de avances)."""
FILLS_WIDTH_PX = FILLS_UNITS * 20
FILLS_ROWS = 2
"""Las filas que enseña cada lista antes de desplazarse (UI-01: el panel cabe bajo las barras a 1,5556)."""
FILLS_TIP = "info"
"""El dato de cada fila que es su tooltip: sin él, Blender enseña el suyo, en inglés (UI-34; T46; H3-14)."""
EDIT_FILLS = "geoblender.des_edit_fills"
DESIGN_DUMP = "geoblender.des_design_waste_dump"
EDIT_DUMP = "geoblender.des_edit_dump"
DISCARD_DUMP = "geoblender.des_entity_discard"
COMPUTE_BALANCE = "geoblender.res_compute_balance"
EXPORT_BALANCE = "geoblender.res_export_balance_csv"
STAGE_DUMPS = "geoblender.des_stage_dumps"
CLOSE_DUMP = "geoblender.des_close_dump_to_balance"
EDIT_PLAN = "geoblender.res_edit_balance_plan"
EDIT_PERIOD = "geoblender.res_edit_balance_period"
EDIT_OPENING = "geoblender.res_edit_balance_opening"
EDIT_ADJUSTMENT = "geoblender.res_edit_balance_adjustment"
EDIT_USE = "geoblender.res_edit_balance_use"
REMOVE_ITEM = "geoblender.res_remove_balance_item"
TRANSLATION_CONTEXT = "Geoblender"
SECTIONS = ("show_fills_dumps", "show_fills_periods", "show_fills_balance")
"""Los pliegues del panel: **una sola sección abierta** (:func:`section_opened`); por defecto, la de los destinos."""
_FOLDING = [False]


@dataclass(eq=False)
class _Fills:
    """De qué proyecto, versión e idioma es lo leído (``key``), el motivo de no poder editar (``reason``: se lee al refrescar, no al dibujar) y si hay una lectura pedida (``pending``)."""

    key: tuple[str, str, str] | None = None
    reason: str = ""
    pending: bool = False
    filling: bool = False
    error: str = ""


@dataclass(eq=False)
class _FillsChoices:
    """Lo leído del proyecto para los diálogos del panel (listas vivas del módulo: Blender no copia lo que devuelve un ``items``): los destinos de la versión activa (código, nombre), las demás entidades de
    relleno (código, nombre y tipo), las cubicaciones por unidades y los planes de avances (nombres) de la versión."""

    plans: list[tuple[str, str]] = field(default_factory=list)
    dumps: list[tuple[str, str]] = field(default_factory=list)
    others: list[tuple[str, str, str]] = field(default_factory=list)
    cubications: list[str] = field(default_factory=list)
    advances: list[str] = field(default_factory=list)


_FILLS = _Fills()
_FILLS_CHOICES = _FillsChoices()


def fills_choices() -> _FillsChoices:
    """Lo leído para los diálogos (de la última lectura del panel, :func:`refresh_fills`)."""
    return _FILLS_CHOICES


def fills_view() -> Any | None:
    """``WindowManager.geoblender_res_panels`` (``None`` sin la extensión registrada)."""
    manager = getattr(bpy.context, "window_manager", None)
    return getattr(manager, WINDOW_MANAGER_PROPERTY, None)


def _fills_reason() -> str:
    """Por qué no se puede editar ahora (solo lectura, versión no editable, sin versión activa), o ""; con lo ya leído: no lee el proyecto."""
    from ..ops import des_dump  # al usarlo: bl/ops importa bl/ui (ARQ-08)

    reason = des_dump.reason_of(EDIT_FILLS)
    if reason:
        return reason
    if scene_versions.active_version() is None:
        return tr("Choose the active version first: Project ▸ Versions ▸ Active version")
    return ""


def _state_text(project: Any, conn: sqlite3.Connection, version: Any, entry: Any) -> tuple[str, bool]:
    """El estado de un destino en una línea y si es de alerta: al día; obsoleto con su causa (``design.entities.stale_reason``); sin calcular; descartado (no sale en la lista)."""
    from ...design import entities  # al usarlo: habilitar no lo carga

    state = str(entry.record.state)
    if state == "uncalculated":
        return tr("Not calculated"), True
    if state in ("stale", "support_removed"):
        cause = entities.stale_reason(project, version.uid, entry.record.code, language=language(), conn=conn)
        return tr("Out of date: {cause}", cause=cause) if cause else tr("Out of date"), True
    return tr("Up to date"), False


def _dump_rows(project: Any, conn: sqlite3.Connection, version: Any) -> list[tuple[str, str, str, str, bool, str]]:
    """(código, nombre, detalle, información, alerta, las líneas de la información en alerta: las del estado) de cada destino de la versión activa que no está descartado, en el orden de su prioridad (1 se rellena primero): su tipo, su prioridad y su capacidad
    (la última, en un relleno de hueco) —CALCULADAS, de lo guardado— y su estado con su causa (UI-31: dicho con texto)."""
    from ...design import dump_card, entities, entity_store  # al usarlo: habilitar no carga el cálculo

    found: list[tuple[int, str, str, str, str, bool]] = []
    for entry in entities.registry(project, version.uid, conn=conn):
        record = entry.record
        if record.kind != entities.EntityKind.DUMP or record.state == entities.EntityState.DISCARDED:
            continue
        values = entity_store.entity_parameters(project, record.code, version=version)
        priority = values.get("priority")
        kind = values.get("kind")
        capacity: float | None = None
        facts = dump_card.read_dump_facts(conn, str(entry.operation_uid)) if entry.operation_uid else None
        if facts is not None:
            capacity = facts.capacities[-1][1] if facts.capacities else facts.figures.get("capacity_m3")
        state, alert = _state_text(project, conn, version, entry)
        number = NOT_SHOWN if priority is None else format_number(float(priority), 0)
        head = tr("{kind} · priority {priority} (1 is filled first)", kind=_kind_text(str(kind)) if kind else NOT_SHOWN, priority=number)
        size = tr("Capacity {capacity} m³", capacity=_n(capacity)) if capacity is not None else tr("No capacity yet: it is not calculated")
        found.append((int(priority) if priority is not None else 10**9, str(record.code), str(record.name), f"{head} · {size}", f"{head}\n{size}\n{state}", alert))
    found.sort(key=lambda item: (item[0], item[1]))
    return [(code, name, detail, info, alert, _state_lines(info) if alert else "") for _order, code, name, detail, info, alert in found]


def _state_lines(info: str) -> str:
    """Las posiciones, separadas por «,», de las líneas del estado de un destino en su información (:func:`_dump_rows`: tras su tipo y su capacidad)."""
    return ",".join(str(index) for index in range(2, len(info.splitlines())))


def _volume(value: float | None) -> str:
    return tr("not declared") if value is None else tr("{volume} m³", volume=format_number(value, 0))


def _period_rows(plan: Any, names: dict[str, str]) -> list[tuple[str, str, str, str, bool, str]]:
    """(código, nombre, detalle, información, falta algo, las líneas de la información que faltan: sus posiciones separadas por «,») de cada periodo del plan del balance: de dónde sale su estéril, **los destinos abiertos** (por su nombre) y **los excedentes** declarados; lo que
    falta (la fuente, un valor declarado sin cifra) va en alerta (UI-31)."""
    rows = []
    for period in plan.periods:
        opened = [names.get(code, code) for code in plan.opened_in(period.code)]
        adjustment = plan.adjustment(period.code)
        detail = tr("{count} dumps open", count=len(opened)) if len(opened) != 1 else tr("1 dump open")
        info = [detail]
        missing: list[int] = []  # las líneas de la información que faltan: se resaltan (UI-31; T46; H3-21)
        if period.source:
            info.append(tr("Waste from the advances plan «{source}»", source=period.source) if period.is_advances else tr("Waste from the cubication «{source}»", source=period.source))
        else:
            missing.append(len(info))
            info.append(tr("The source of the waste is not chosen yet"))
        if opened:
            info.append(tr("Open: {dumps}", dumps=", ".join(f"«{name}»" for name in opened)))
        if adjustment is not None:
            if adjustment.surplus_m3 is None or adjustment.reexcavation_m3 is None:
                missing.append(len(info))
            info.append(tr("Surplus {surplus} · re-excavation {reexcavation}", surplus=_volume(adjustment.surplus_m3), reexcavation=_volume(adjustment.reexcavation_m3)))
            detail = f"{detail} · {tr('with surplus')}"
        used = [names.get(use.entity, use.entity) for use in plan.uses if use.period == period.code]
        if used:
            info.append(tr("Fills of other entities: {entities}", entities=", ".join(f"«{name}»" for name in used)))
        rows.append((period.code, period.shown, detail, "\n".join(info), bool(missing), ",".join(str(index) for index in missing)))
    return rows


def _balance_lines(found: Any, plan_name: str, has_plan: bool) -> list[tuple[str, bool]]:
    """Lo que dice la caja «Balance»: del plan elegido, si está al día u **obsoleto con su causa**, el déficit (en alerta) o la holgura, el K máximo admisible y **la hipótesis que lo cerró**, de lo guardado;
    sin plan o sin balance, lo dice y a dónde ir (UI-13)."""
    from . import commands  # al usarlo: bl/ui importa bl/ui

    label = commands.text(commands.catalog().commands[commands.command_idname(COMPUTE_BALANCE)].label)
    if not has_plan:
        return [(tr("There is no balance plan: create the first one with «New plan…» in the periods"), False)]
    if found is None:
        return [(tr("No balance of the plan «{plan}» in this version: «{command}» lays out where the waste goes", plan=plan_name, command=label), False)]
    lines: list[tuple[str, bool]] = [(tr("Earth balance «{name}»", name=found.name), False)]
    lines.append((tr("Out of date: {cause}", cause=found.stale_cause), True) if found.stale_cause else (tr("Up to date"), False))
    if found.deficit_m3 is None:
        lines.append((tr("The balance gives no deficit: a K is missing, and none is assumed"), True))
    elif found.deficit_m3 > 0.0:
        lines.append((tr("Deficit of the balance: {deficit} m³ (the waste does not fit in the dumps)", deficit=_n(found.deficit_m3)), True))
    else:
        percent = tr(" ({percent} %)", percent=_n(found.slack_pct, 1)) if found.slack_pct is not None else ""
        lines.append((tr("Slack of the balance: {slack} m³{percent} (the waste fits in the dumps)", slack=_n(found.slack_m3 or 0.0), percent=percent), False))
    if found.k_max is not None:
        lines.append((tr("Maximum admissible K: {kmax} (with which it still fits)", kmax=k_shown(found.k_max)), False))
    if found.hypotheses:
        lines.append((tr("A hypothesis moved this balance (as recorded when it was recalculated):"), True))
        lines += [(text, True) for text in found.hypotheses]
    return lines


def _put_rows(collection: Any, rows: list[tuple[str, str, str, str, bool, str]]) -> None:
    collection.clear()
    for code, name, detail, info, alert, lacking in rows:
        item = collection.add()
        item.name, item.code, item.detail, item.info, item.alert, item.lacking = name, code, detail, info, alert, lacking


def _put_lines(collection: Any, texts: list[tuple[str, bool]]) -> None:
    collection.clear()
    for text, alert in texts:
        line = collection.add()
        line.name, line.alert = text, alert


def forget_fills() -> None:
    """Olvida lo leído del panel (otro proyecto, otra versión, desactivar Geoblender): la siguiente vez se lee de nuevo; deja vacía la vista y quita el temporizador."""
    if bpy.app.timers.is_registered(_read_later):
        bpy.app.timers.unregister(_read_later)
    _FILLS.key, _FILLS.reason, _FILLS.pending, _FILLS.error = None, "", False, ""
    _FILLS_CHOICES.plans, _FILLS_CHOICES.dumps, _FILLS_CHOICES.others, _FILLS_CHOICES.cubications, _FILLS_CHOICES.advances = [], [], [], [], []
    _BALANCES.items = []
    shown = fills_view()
    if shown is None:
        return
    for name in ("fills_plans", "fills_dumps", "fills_periods", "fills_balance"):
        getattr(shown, name).clear()
    shown.fills_project, shown.fills_version, shown.fills_plan_code = "", "", ""


def _read_sources(project: Any, conn: sqlite3.Connection, version_uid: str) -> tuple[list[str], list[str]]:
    """Las fuentes que puede tener el estéril de un periodo en la versión: los nombres de sus cubicaciones por unidades y de sus planes de avances creados (``res_adv_<nombre>``). Solo lee."""
    from ...reserves import provenance as declared
    from ...reserves import store as res_store

    cubications = [item.name for item in res_store.cubications(project, version=version_uid) if item.units]
    prefix = declared.FAMILIES_BY_CODE[declared.ADVANCE_TABLE].prefix
    rows = conn.execute("SELECT DISTINCT name FROM gb_dataset WHERE version_uid = ? AND status = 'current' AND instr(name, ?) = 1 ORDER BY name", (version_uid, prefix)).fetchall()
    advances = [str(name)[len(prefix):] for (name,) in rows]
    return cubications, advances


def refresh_fills(project: Any) -> None:
    """Vuelve a leer de ``project`` lo que enseña el panel «Rellenos y escombreras» (RF-031-13, RF-031-22; nunca al dibujar): los destinos de la versión activa, los planes del balance del proyecto, del elegido
    sus periodos (con los destinos abiertos y los excedentes) y el estado de su balance en la versión, y las listas de los diálogos. Si no se puede leer, el error sigue y la vista queda como estaba."""
    from ...design import entities  # al usarlo: habilitar no carga el cálculo
    from ...reserves import balance_card, balance_plan_store

    shown = fills_view()
    if shown is None:
        return
    version = scene_versions.active()
    version_uid = "" if version is None else version.uid
    _FILLS.filling = True
    try:
        with project.read() as conn:
            stored = balance_plan_store.read_balances(conn)
            same = shown.fills_project == project.uid and any(item.code == shown.fills_plan_code for item in stored)
            code = shown.fills_plan_code if same else (stored[0].code if stored else "")
            plan = balance_plan_store.read_balance(project, code, version=version_uid or None, conn=conn) if code else None
            dump_rows = _dump_rows(project, conn, version) if version is not None else []
            others: list[tuple[str, str, str]] = []
            cubications: list[str] = []
            advances: list[str] = []
            if version is not None:
                for entry in entities.registry(project, version_uid, conn=conn):
                    if entry.record.kind != entities.EntityKind.DUMP and entry.record.state != entities.EntityState.DISCARDED:
                        others.append((str(entry.record.code), str(entry.record.name), str(entry.record.kind)))
                cubications, advances = _read_sources(project, conn, version_uid)
            names = {row[0]: row[1] for row in dump_rows} | {item[0]: item[1] for item in others}
            balance = balance_card.read_plan_balance(conn, version_uid, code, language=language()) if code and version_uid else None
            counts = {}
            for item in stored:
                kept = balance_plan_store.read_balance(project, item.code, version=version_uid or None, conn=conn)
                counts[item.code] = 0 if kept is None else len(kept.periods)
        shown.fills_plans.clear()
        for item in stored:
            row = shown.fills_plans.add()
            row.name, row.code = item.name, item.code
            row.detail = tr("{periods} periods", periods=counts[item.code]) if counts[item.code] != 1 else tr("1 period")
            row.info = row.detail  # el tooltip de la fila (T46; H3-14)
        shown.fills_plan_index = next((index for index, item in enumerate(stored) if item.code == code), -1)
        shown.fills_plan_code, shown.fills_project, shown.fills_version = code, project.uid, version_uid
        _put_rows(shown.fills_dumps, dump_rows)
        _put_rows(shown.fills_periods, _period_rows(plan, names) if plan is not None else [])
        for index, collection in (("fills_dump_index", "fills_dumps"), ("fills_period_index", "fills_periods")):
            count = len(getattr(shown, collection))
            setattr(shown, index, min(max(getattr(shown, index), 0), max(count - 1, 0)))
        plan_name = "" if plan is None else plan.shown
        _put_lines(shown.fills_balance, _balance_lines(balance, plan_name, plan is not None))
        _FILLS_CHOICES.plans = [(item.code, item.name) for item in stored]
        _FILLS_CHOICES.dumps = [(row[0], row[1]) for row in dump_rows]
        _FILLS_CHOICES.others = others
        _FILLS_CHOICES.cubications, _FILLS_CHOICES.advances = cubications, advances
        refresh_balances(project)
        _FILLS.key = (project.uid, version_uid, language())
        _FILLS.reason = _fills_reason()
    finally:
        _FILLS.filling = False


def fills_plan_chosen() -> None:
    """Se eligió otro plan del balance en la lista del panel: se leen sus periodos y su balance (no al rellenar la lista)."""
    shown = fills_view()
    project = project_session.current()
    if shown is None or project is None or _FILLS.filling:
        return
    index = shown.fills_plan_index
    if 0 <= index < len(shown.fills_plans) and shown.fills_plans[index].code != shown.fills_plan_code:
        shown.fills_plan_code = shown.fills_plans[index].code
        try:
            refresh_fills(project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudo leer el plan del balance elegido", exc_info=True)


def on_project_read(project: Any) -> None:
    """Lo que hace la escucha de los indicadores de la procedencia cada vez que el proyecto cambió: si el panel ya había leído este proyecto, lo vuelve a leer (una edición, otra versión)."""
    key = _FILLS.key
    if key is None or key[0] != project.uid:
        return
    try:
        refresh_fills(project)
    except (GeoblenderError, sqlite3.Error, OSError, ValueError):
        LOGGER.warning("No se pudo volver a leer el panel de los rellenos y las escombreras", exc_info=True)


def _read_later() -> None:
    """El temporizador de la primera lectura del panel (un panel no lee el proyecto al dibujar)."""
    _FILLS.pending = False
    project = project_session.current()
    if project is None:
        return
    try:
        refresh_fills(project)
        _FILLS.error = ""
    except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
        LOGGER.warning("No se pudo leer el panel de los rellenos y las escombreras", exc_info=True)
        _FILLS.error = str(exc)
    manager = getattr(bpy.context, "window_manager", None)
    for window in getattr(manager, "windows", ()) or ():
        for area in window.screen.areas:
            area.tag_redraw()


def _request_read() -> None:
    if not _FILLS.pending and not bpy.app.timers.is_registered(_read_later):
        _FILLS.pending = True
        bpy.app.timers.register(_read_later, first_interval=0.0)


def is_old(project: Any) -> bool:
    """Si lo leído no es el de este proyecto, esta versión activa y este idioma (el panel pide leerlo de nuevo)."""
    return _FILLS.key != (project.uid, scene_versions.active_version() or "", language())


def section_opened(view: Any, name: str) -> None:
    """Se abrió el pliegue ``name`` del panel: se cierran los demás (el panel cabe en la ventana a 1,0, 1,25 y 1,5556; UI-01); cerrarlo no abre otro."""
    if _FOLDING[0] or not bool(getattr(view, name, False)):
        return
    _FOLDING[0] = True
    try:
        for other in SECTIONS:
            if other != name and bool(getattr(view, other, False)):
                setattr(view, other, False)
    finally:
        _FOLDING[0] = False


# --- Dibujo ---------------------------------------------------------------------------------------------------------------------------------


def _wrapped(layout: Any, text: str, width: float, *, icon: str = "NONE", alert: bool = False) -> None:
    column = layout.column(align=True)
    column.alert = alert
    labels.draw_wrapped(column, text, width, icon=icon)


def _fold(box: Any, shown: Any, prop: str, title: str, *, count: int | None = None, incomplete: bool = False) -> bool:
    """La cabecera plegable de una sección del panel (UI-05: como las de Blender), con cuántas filas tiene y, si a alguna le falta algo, **dicho con texto** (UI-31: no solo el color); si está abierta."""
    opened = bool(getattr(shown, prop))
    text = title if count is None else tr("{title} ({count})", title=title, count=count)
    if incomplete:
        text = tr("{text} · incomplete", text=text)
    row = box.row()
    row.alert = incomplete
    row.prop(shown, prop, text=text, icon="TRIA_DOWN" if opened else "TRIA_RIGHT", emboss=False, translate=False)
    return opened


def _draw_buttons(box: Any, *, add: str, edit: str, remove: str, chosen: Any, editable: bool, remove_kind: str = "", remove_arg: str = "code") -> None:
    """La fila «Añadir», «Editar…» y «Quitar» de una lista (UI-20: lo destructivo, aparte y con su icono y su texto): «Editar…» y «Quitar» con el código de **la fila elegida**."""
    row = box.row(align=True)
    row.enabled = editable
    new = row.operator(add, text=tr("Add"), icon="ADD", translate=False)
    if add != DESIGN_DUMP:
        new.code = ""
    sub = row.row(align=True)
    sub.enabled = editable and chosen is not None
    change = sub.operator(edit, text=tr("Edit…"), icon="GREASEPENCIL", translate=False)
    change.code = "" if chosen is None else chosen.code
    gone = row.row(align=True)
    gone.enabled = editable and chosen is not None
    gone.separator()
    delete = gone.operator(remove, text=tr("Remove"), icon="TRASH", translate=False)
    setattr(delete, remove_arg, "" if chosen is None else chosen.code)
    if remove_kind:
        delete.kind = remove_kind


def _draw_chosen(box: Any, chosen: Any, width: float) -> None:
    """Lo de la fila elegida: su nombre y una línea por dato; el nombre y **las líneas que faltan** (o las del estado en alerta), con su icono y en alerta (UI-31; T46; H3-21)."""
    detail = box.box()
    _wrapped(detail, chosen.name, width, alert=chosen.alert, icon="ERROR" if chosen.alert else "NONE")
    missing = {int(index) for index in str(chosen.lacking).split(",") if index}
    for index, line in enumerate(str(chosen.info).splitlines()):
        _wrapped(detail, line, width, alert=index in missing, icon="ERROR" if index in missing else "NONE")


def _draw_dumps(layout: Any, shown: Any, width: float, *, editable: bool) -> None:
    """La sección «Destinos»: la lista, «Añadir» (el diálogo de crear un destino), «Editar…» (qué valor cambiar) y «Quitar» (descartar, UI-20) y, de la fila elegida, su tipo, su prioridad, su capacidad y su estado."""
    box = layout.box()
    rows = shown.fills_dumps
    if not _fold(box, shown, "show_fills_dumps", tr("Waste dumps"), count=len(rows), incomplete=any(row.alert for row in rows)):
        return
    if not len(rows):
        _wrapped(box, tr("No waste dump yet: «Add» creates the first one by lifts inside a perimeter"), width, icon="INFO")
    else:
        box.template_list(FILLS_LIST, "dumps", shown, "fills_dumps", shown, "fills_dump_index", rows=FILLS_ROWS, item_dyntip_propname=FILLS_TIP)
    chosen = rows[min(max(shown.fills_dump_index, 0), len(rows) - 1)] if len(rows) else None
    _draw_buttons(box, add=DESIGN_DUMP, edit=EDIT_DUMP, remove=DISCARD_DUMP, chosen=chosen, editable=editable, remove_arg="entity")
    if chosen is not None:
        _draw_chosen(box, chosen, width)


def _draw_periods(layout: Any, shown: Any, width: float, *, editable: bool) -> None:
    """La sección «Periodos»: los planes del balance (con «Nuevo plan…», «Renombrar…» y «Quitar») y, del elegido, la lista de periodos con sus tres diálogos (el periodo, los destinos abiertos y los
    excedentes) y el de las demás entidades de relleno."""
    box = layout.box()
    rows = shown.fills_periods
    if not _fold(box, shown, "show_fills_periods", tr("Periods"), count=len(rows), incomplete=any(row.alert for row in rows)):
        return
    plans = shown.fills_plans
    if not len(plans):
        _wrapped(box, tr("There is no balance plan: create the first one with «New plan…»"), width, icon="INFO")
    else:
        box.template_list(FILLS_LIST, "plans", shown, "fills_plans", shown, "fills_plan_index", rows=FILLS_ROWS, item_dyntip_propname=FILLS_TIP)
    plan = plans[min(max(shown.fills_plan_index, 0), len(plans) - 1)] if len(plans) else None
    row = box.row(align=True)
    row.enabled = editable
    row.operator(EDIT_PLAN, text=tr("New plan…"), icon="ADD", translate=False).code = ""
    sub = row.row(align=True)
    sub.enabled = editable and plan is not None
    sub.operator(EDIT_PLAN, text=tr("Rename…"), icon="GREASEPENCIL", translate=False).code = "" if plan is None else plan.code
    gone = row.row(align=True)
    gone.enabled = editable and plan is not None
    gone.separator()
    remove = gone.operator(REMOVE_ITEM, text=tr("Remove"), icon="TRASH", translate=False)
    remove.kind, remove.code = "PLAN", "" if plan is None else plan.code
    if plan is None:
        return
    if not len(rows):
        _wrapped(box, tr("No period yet: add the periods from first to last"), width, icon="INFO")
    else:
        box.template_list(FILLS_LIST, "periods", shown, "fills_periods", shown, "fills_period_index", rows=FILLS_ROWS, item_dyntip_propname=FILLS_TIP)
    chosen = rows[min(max(shown.fills_period_index, 0), len(rows) - 1)] if len(rows) else None
    _draw_buttons(box, add=EDIT_PERIOD, edit=EDIT_PERIOD, remove=REMOVE_ITEM, chosen=chosen, editable=editable, remove_kind="PERIOD")
    if chosen is not None:
        _draw_chosen(box, chosen, width)
    buttons = box.column(align=True)
    buttons.enabled = editable and chosen is not None
    buttons.operator(EDIT_OPENING, text=tr("Open dumps…"), icon="GREASEPENCIL", translate=False).code = "" if chosen is None else chosen.code
    buttons.operator(EDIT_ADJUSTMENT, text=tr("Surplus…"), icon="GREASEPENCIL", translate=False).code = "" if chosen is None else chosen.code
    other = box.row()
    other.enabled = editable
    other.operator(EDIT_USE, text=tr("Other fills…"), icon="GREASEPENCIL", translate=False)


def _draw_balance(layout: Any, shown: Any, width: float, *, editable: bool) -> None:
    """La sección «Balance»: su estado, el déficit o la holgura y el K máximo (lo dice el balance de lo guardado: **al día u obsoleto con su causa**, UI-25) y el botón de «Balance de tierras…»."""
    box = layout.box()
    if not _fold(box, shown, "show_fills_balance", tr("Balance")):
        return
    for line in shown.fills_balance:
        _wrapped(box, line.name, width, alert=bool(line.alert), icon="ERROR" if line.alert else "NONE")
    row = box.row()
    row.enabled = editable
    from . import commands  # al usarlo: bl/ui importa bl/ui

    row.operator(COMPUTE_BALANCE, text=commands.text(commands.catalog().commands[commands.command_idname(COMPUTE_BALANCE)].label), icon="PLAY", translate=False)
    export = box.row()  # el CSV de lo registrado no es una operación: vale también en solo lectura (D-29)
    export.operator(EXPORT_BALANCE, text=commands.text(commands.catalog().commands[commands.command_idname(EXPORT_BALANCE)].label), icon="EXPORT", translate=False)


def draw_fills(layout: Any, context: Any, *, popover: bool = False) -> None:
    """N ▸ Planificación ▸ Rellenos y escombreras y su ventana (``popover``), de lo ya leído (RF-031-22; UI-01, UI-04, UI-07, UI-29): tres secciones plegables (los destinos, los periodos y el balance), cada
    una con sus botones. No lee el proyecto: si lo leído es viejo, pide leerlo (:func:`_request_read`)."""
    width = labels.dialog_width(FILLS_WIDTH_PX) if popover else labels.sidebar_width(context)
    shown = fills_view()
    project = project_session.current()
    if shown is None or project is None:
        _wrapped(layout, tr("No project is open"), width, icon="INFO")
        return
    if is_old(project):
        _request_read()
        _wrapped(layout, tr("Reading the waste dumps and the balance…"), width, icon="TIME")
        return
    reason = _FILLS.reason
    editable = not reason
    if reason:
        _wrapped(layout, reason, width, icon="INFO")
    _draw_dumps(layout, shown, width, editable=editable)
    _draw_periods(layout, shown, width, editable=editable)
    _draw_balance(layout, shown, width, editable=editable)


class GEOBLENDER_UL_des_fills(bpy.types.UIList):
    """Rows of the lists of waste dumps, balance plans and periods: the name that you gave each one"""

    bl_idname = FILLS_LIST

    def draw_item(self, context: Any, layout: Any, data: Any, item: Any, icon: int, active_data: Any, active_propname: str, index: int = 0, flt_flag: int = 0) -> None:
        row = layout.row(align=True)
        row.label(text=item.name or NOT_SHOWN, icon="ERROR" if item.alert else "NONE", translate=False)


class GEOBLENDER_UL_des_fill_picks(bpy.types.UIList):
    """Dumps that can be open in a period: tick the ones that are open"""

    bl_idname = FILLS_PICKS

    def draw_item(self, context: Any, layout: Any, data: Any, item: Any, icon: int, active_data: Any, active_propname: str, index: int = 0, flt_flag: int = 0) -> None:
        layout.prop(item, "chosen", text=item.name, translate=False)


class GEOBLENDER_PT_des_fills(bpy.types.Panel):
    """Waste dumps and earthworks balance: the dumps of the active version, the periods of the balance plan and the state of the balance"""

    bl_idname = FILLS_PANEL
    bl_label = "Fills and waste dumps"
    bl_category = core_panel.PANEL_LABEL
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_order = FILLS_ORDER
    bl_options = {"DEFAULT_CLOSED"}
    bl_ui_units_x = FILLS_UNITS  # su ancho como ventana (wm.call_panel)

    @classmethod
    def poll(cls, _context: Any) -> bool:
        return project_session.current() is not None

    def draw(self, context: Any) -> None:
        draw_fills(self.layout, context, popover=bool(getattr(self, "is_popover", False)))


classes: tuple[type, ...] = (GEOBLENDER_UL_des_fills, GEOBLENDER_UL_des_fill_picks, GEOBLENDER_PT_des_fills)
"""Las clases del panel «Rellenos y escombreras» (T30), registradas por ``bl.ui``."""


def localize() -> None:
    """La pestaña y el título del panel en el idioma de la interfaz (antes de registrar)."""
    GEOBLENDER_PT_des_fills.bl_category = tr("Scheduling")
    GEOBLENDER_PT_des_fills.bl_label = tr("Fills and waste dumps")


def install() -> None:
    """Pone la escucha de los indicadores de la procedencia (:func:`on_project_read`; una sola vez)."""
    from . import provenance

    provenance.add_change_listener(on_project_read)


def uninstall() -> None:
    """Quita lo que puso :func:`install` y olvida lo leído y su temporizador."""
    from . import provenance

    provenance.remove_change_listener(on_project_read)
    forget_fills()
