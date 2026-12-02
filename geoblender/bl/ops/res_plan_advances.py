# SPDX-License-Identifier: GPL-3.0-or-later
"""«Avances por periodo…» y «Exportar el plan…» (spec 022, T43; HU-022-2, HU-022-4, HU-022-5; RF-022-12 a 15, 20, 27, 28, 29; plan 022 §5.3.2, §5.3.3 y §5.5; UI-01, UI-10, UI-11, UI-12, UI-14, UI-15, UI-16,
UI-18, UI-24).

**«Avances por periodo…»** (:class:`GEOBLENDER_OT_res_compute_advances`; modelo: «Nueva corta…» de la 018 y los diálogos de las fases de la T40) pide **solo el plan, la partición de fases, las superficies
y lo opcional** —la restaurada (sin ella se avisa «sin restauración progresiva», no es un error), la capa de contornos fijados y el campo que nombra el frente en las capas de arranque—, todo **de listas con
el nombre de la persona** (UI-04); dice **el tipo de cada cifra por defecto** (UI-03) y **el coste antes de calcular** (UI-24, :func:`cost_text`), y ofrece tres botones con verbo y objeto:

- **Vista previa** (UI-12): las líneas de arranque, las flechas del azimut y los dominios (``bl.draw.plan``); lee lo necesario por pasos con Esc y **no escribe nada**;
- **Calcular**: ``reserves.advance_run.advance_calculate_steps`` en el modal (``bl_options`` sin bloquear: pasos de ≤ 0,05 s) con el progreso **por periodo y frente** en la barra de estado y Esc;
  **no escribe nada** (UI-18): deja el cálculo abierto en memoria (con sus temporales **fuera** del proyecto) y su resumen (``bl.ui.plan_panels.advances_summary``): por frente y periodo la posición, lo
  alcanzado, el objetivo y la diferencia, las fechas, lo restaurado, el aviso de capacidad con su déficit **antes de crear** (no lo impide), los hallazgos y la diferencia de los momentos; si **no se
  puede crear** (un frente agota su dominio, un salto de banco, falta de densidad), la causa y el botón dice por qué (RF-022-13). Esc en cualquier etapa no deja nada: ni operación, ni tablas, ni temporales;
- **Crear avances**: ``reserves.advance_tonnage_op.create_with_tonnage_steps`` en el modal (una transacción para ``res.advances`` y, encadenada, ``res.advance_tonnage``) con progreso y Esc. Si falla o se
  cancela **solo** la encadenada, los avances **quedan hechos** y se dice que faltan las toneladas y por qué.

**El estado «a medias»** (UI-14): el cálculo hecho y sin crear se ve en el panel del plan (``bl.ui.plan_panels``: «Retomar el cálculo» y «Descartar el cálculo», aparte y con su icono y texto: UI-20), se retoma
(la misma orden con ``confirm``) o se descarta (``discard``: los temporales se borran) sin tocar el proyecto. Nada pregunta «¿seguro?» (UI-15): lo único irreversible, crear, se hace con su botón y dice lo que
escribe en el resumen.

**«Volver a pedir las toneladas…»** (:class:`GEOBLENDER_OT_res_ask_advance_tonnage`; T54, A-8): cuando las toneladas encadenadas a «Crear avances» fallaron o se cancelaron (los avances quedan hechos y se dice que
faltan) o un K las dejó obsoletas, esta orden **las vuelve a pedir** sobre lo ya creado (``reserves.advance_tonnage_op.request_tonnage_steps``: una operación ``res.advance_tonnage`` que sustituye a la anterior, sin preparar, calibrar ni
cubicar y sin tocar la geometría), por pasos con el avance y Esc desde la interfaz. Dice antes lo que hace (UI-18) y después cada aviso de capacidad. Desactivada, con su motivo (sin avances creados en la versión activa, solo lectura…: UI-13).

**«Exportar el plan…»** (:class:`GEOBLENDER_OT_res_export_plan_csv`; RF-022-27, D-29 de la 011) escribe el CSV de ``reserves.advance_export`` (el resumen por etapa y las demás secciones) en el
fichero que se elige, con la guarda de destinos de la 011: **no es una operación** (nada se escribe en el proyecto), vale con el proyecto en solo lectura y con la versión no editable, y se niega a
escribir sobre una entrada del proyecto, dentro de él fuera de ``exports/`` o sobre un fichero que existe sin «Sustituir». **Con el plan obsoleto** (RF-022-25: cambió una producción, un K, una
densidad…) **avisa con su causa y exporta igualmente** (T56, N-1, DIFF-022i): el selector de ficheros lo dice antes de escribir («El plan «X» está obsoleto: cambió …; el CSV lleva las cifras vigentes de
la última vez que se calcularon»), la orden lo repite como aviso antes de escribir y su último informe (la barra de estado) dice que se exportó y que el plan está obsoleto; el CSV lleva la fila
«Estado del plan; Obsoleto; <causa>» en su cabecera (``reserves.advance_export``). Con el plan al día, no avisa de nada.
"""

from __future__ import annotations

import dataclasses
import logging
import re
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from ...core import i18n
from ...core.errors import GeoblenderError
from ...core.i18n import tr
from ...core.project.model import Progress
from ...core.provenance.undo import UndoKind
from ...gis import provenance as gis_provenance
from ...gis.messages import GisError
from ...reserves import plan_state
from ...reserves import provenance as res_provenance
from ..scene import project_session, undo_watch
from ..scene import versions as scene_versions
from ..ui import constraint_panels, des_panels, plan_panels
from ..ui import provenance as ui_provenance
from ..ui.commands import catalog, command_idname
from ..ui.commands import text as command_text
from ..ui.res_panels import NOT_SHOWN
from . import res_plan
from .core import _StepsModal
from .core_provenance import SESSION, ProvenanceAwareOperator, ensure_ready, error_text, read_only_dirs
from .des import _FIELD, _HIDDEN, TRANSLATION_CONTEXT, ProfileFormError

LOGGER = logging.getLogger("geoblender.bl.ops")

ADVANCES = res_plan.ADVANCES
EXPORT = res_plan.EXPORT
ASK_TONNAGE = res_plan.ASK_TONNAGE
NONE = res_plan.NONE
DIALOG_WIDTH = res_plan.DIALOG_WIDTH
CSV_FILTER = "*.csv"
PREPARE_PHASE = "advances_prepare"
"""La etapa de leer lo preparado (el plan, las fases, las superficies): la barra de estado no tiene porcentaje."""
DUMPS_PHASE = "advances_dumps"
"""La etapa de leer los destinos de la 031 tras calcular (RF-031-16): la barra de estado la cuenta como lo último del cálculo (99 %)."""
SECONDS_PER_CELL_FRONT = 8.0e-7
"""Lo que tarda cada celda de la rejilla por periodo y frente al calibrar y cubicar las excavaciones (s): **medido en la T45** (PC de referencia): 4 periodos × 2 frentes sobre varios millones de celdas de 1 m
con las ventanas de los frentes llenando la rejilla, 20,5 s de punta a punta sin proyecto (la calibración, las excavaciones y los momentos pesan casi todo) y 30,7 s con 8 periodos; con esta cifra y la
del periodo, 4 × 2 da 20,6 s y 8 × 2 da 41 s (por encima de lo medido: es una cota). Antes, las cotas de RNF-022-02 (60 s), que daban 100 s por 4 × 2."""
SECONDS_PER_CELL_PERIOD = 2.3e-7
"""Lo que tarda cada celda por periodo al componer su MDT, escribirlo, medir sus áreas y comprobarlo (s): **medido en la T45**: 0,65 s por periodo con una rejilla de varios millones de celdas (RNF-022-03: ≤ 10 s por avance)."""
_PROPOSED_START = ("partida", "inicial", "topografia", "topografía", "start", "initial")
_PROPOSED_RESTORED = ("restaurada", "restauracion", "restauración", "restored")
_PROPOSED_FRONT_FIELD = plan_panels.FRONT_FIELDS
_NAMES = re.compile(r"«([^»]+)»")


def cost_text(cells: int, periods: int, fronts: int) -> str:
    """El coste de calcular unos avances dicho **antes de empezar** (UI-24, UI-10): las celdas de la rejilla, los periodos y los frentes y cuántos segundos, como mucho (coma decimal; «menos de 1 s» si no
    llega). La estimación sale de lo medido en la T45 (:data:`SECONDS_PER_CELL_FRONT`, :data:`SECONDS_PER_CELL_PERIOD`): crece con las celdas, los periodos y los frentes."""
    seconds = cells * (SECONDS_PER_CELL_FRONT * periods * fronts + SECONDS_PER_CELL_PERIOD * periods)
    shown = i18n.format_number(float(cells), 0)
    if seconds < 1.0:
        return tr("Calculating the advances on a grid of {cells} cells with {periods} periods and {fronts} fronts: less than 1 s", cells=shown, periods=periods, fronts=fronts)
    return tr("Calculating the advances on a grid of {cells} cells with {periods} periods and {fronts} fronts: about {seconds} s", cells=shown, periods=periods, fronts=fronts,
              seconds=i18n.format_number(seconds, 1))


class AdvancesFormError(ProfileFormError):
    """Lo que impide pedir los avances con lo escrito en el diálogo (ya en el idioma de Geoblender)."""


# --- Las listas: planes, particiones, superficies y capas (UI-04) -----------------------------------------------------------------------


@dataclass(eq=False)
class _Choices:
    """Lo leído del proyecto para el diálogo (listas vivas del módulo: Blender no copia lo que devuelve un ``items``) y de qué proyecto, versión e idioma es (``key``)."""

    key: tuple[int, str, str] | None = None
    plans: list[tuple[str, str, str]] = field(default_factory=list)
    sizes: dict[str, tuple[int, int]] = field(default_factory=dict)
    start_fields: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)
    figures: dict[str, tuple[str, ...]] = field(default_factory=dict)
    partitions: list[tuple[str, str, str]] = field(default_factory=list)
    phase_names: dict[str, tuple[str, ...]] = field(default_factory=dict)
    domains: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = field(default_factory=dict)
    surfaces: list[tuple[str, str, str]] = field(default_factory=list)
    restored: list[tuple[str, str, str]] = field(default_factory=list)
    contours: list[tuple[str, str, str]] = field(default_factory=list)
    exportable: list[tuple[str, str, str]] = field(default_factory=list)
    cells: int = 0


_CHOICES = _Choices()


def forget_choices() -> None:
    """Olvida lo leído (otro proyecto, otra versión, unos avances nuevos): la siguiente vez se lee de nuevo."""
    _CHOICES.key = None
    _STALE_NOTES.clear()


def _nothing(about: str) -> list[tuple[str, str, str]]:
    return [(NONE, NOT_SHOWN, about)]


def refresh_choices(project: Any) -> None:
    """Vuelve a leer de ``project`` lo que ofrece el diálogo (UI-04): los planes con su nombre y su tamaño, las particiones de la versión activa, las superficies, las capas de polígonos y las
    propuestas de contornos de los avances ya creados, los campos de texto de las capas de arranque de cada plan, **las cifras por defecto de cada plan** (UI-03), las celdas de la rejilla (el coste,
    UI-24) y los planes con avances creados (los que exporta «Exportar el plan…»). Sin proyecto, listas vacías con su porqué. Solo lee."""
    from ...gis import grid as gis_grid  # al usarlo: habilitar no lo carga
    from ...gis import store as gis_store
    from ...reserves import phases_layer, plan_store

    version = scene_versions.active()
    version_uid = "" if version is None else version.uid
    _CHOICES.key = (id(project), version_uid, i18n.language())
    _CHOICES.plans = _nothing(tr("There is no advances plan: {path}", path=res_plan._where(res_plan.STAGES)))
    _CHOICES.sizes, _CHOICES.start_fields, _CHOICES.figures, _CHOICES.cells = {}, {}, {}, 0
    _CHOICES.phase_names, _CHOICES.domains = {}, {}
    _CHOICES.partitions = _nothing(tr("No phases in this version: {path}", path=res_plan._where(res_plan.DEFINE)))
    _CHOICES.surfaces = _nothing(tr("There are no surfaces in the project"))
    none_restored = (NONE, tr("No restored surface"), tr("Without a restored surface the advances have no progressive restoration (it is not an error)"))
    _CHOICES.restored = [none_restored]
    none_contours = (NONE, tr("No fixed contours"), tr("No advance is fixed by hand: all of them are calibrated"))
    _CHOICES.contours = [none_contours]
    _CHOICES.exportable = _nothing(tr("No advances have been created in this version: {path}", path=res_plan._where(ADVANCES)))
    if project is None:
        return
    record = project.record
    shape = gis_grid.project_grid(record.window, float(record.grid_step_m)).shape
    _CHOICES.cells = int(shape[0]) * int(shape[1])
    layers = constraint_panels.search_layers(project)
    sources = {source.name: source for source in gis_store.feature_sources(project, [name for name, _kind in layers])}
    with project.read() as conn:
        stored = plan_store.read_plans(conn)
        plans = {item.code: plan_store.read_plan(project, item.code, version=version_uid or None, conn=conn) for item in stored}
        partitions = plan_state.partitions(conn, version_uid) if version_uid else ()
        phase_names = {item.code: phases_layer.read_phase_names(conn, item.locator) for item in partitions}  # sin su geometría: qué fases tiene cada una (T62, M-4)
        advanced = plan_state.advance_codes(conn, version_uid)
        figures = {code: plan_panels.default_figure_lines(project, conn, found, version) for code, found in plans.items() if found is not None}
    about = tr("Advances plan of the project")
    if stored:
        _CHOICES.plans = [(item.code, item.name, about) for item in stored]
    for code, found in plans.items():
        if found is None:
            continue
        _CHOICES.sizes[code] = (len(found.periods), len(found.fronts))
        _CHOICES.domains[code] = tuple((front.shown, tuple(front.domain)) for front in found.fronts)
        names = {front.start for front in found.fronts if front.start}
        columns: dict[str, str] = {}
        for name in sorted(names):
            for column in getattr(sources.get(name), "columns", ()):
                if column.sql_type == "TEXT":
                    columns.setdefault(column.field, column.field)
        _CHOICES.start_fields[code] = [(NONE, tr("Each layer is of one front"), tr("Each start layer has one line or point per front: no field names the front")),
                                       *((name, name, tr("Text field of the layer")) for name in columns)]
    _CHOICES.figures = figures
    _CHOICES.phase_names = phase_names
    if partitions:
        label = tr("Partition into phases of the active version")
        _CHOICES.partitions = [(item.code, item.name, label) for item in partitions]
    grids = [item.name for item in _surface_choices(project, version_uid) if item.revision is None]
    of_version, of_project = tr("A grid of the active version"), tr("A grid of the project")
    if grids:
        _CHOICES.surfaces = [(name, plan_panels.surface_label(name), of_version if name.startswith(("res_", "des_")) else of_project) for name in grids]
        _CHOICES.restored = [none_restored, *_CHOICES.surfaces]
    polygons = [(name, constraint_panels.layer_label(name), tr("Layer of polygons")) for name, kind in layers if kind == "polygon"]
    from ...reserves import plan_names  # al usarlo: habilitar no carga el dominio

    names = {item.code: item.name for item in stored}
    proposals = [(f"res_apx_{code}", tr("Proposal of the advances {plan}", plan=names.get(code) or plan_names.plan_fallback(code)),  # el nombre del plan, nunca su código (UI-08; T57)
                  tr("Layer that the advances of the plan wrote to be corrected by hand in QGIS")) for code in advanced]
    _CHOICES.contours = [none_contours, *polygons, *proposals]
    if advanced:
        _CHOICES.exportable = [(code, names.get(code) or plan_names.plan_fallback(code), tr("Advances plan with its advances created in the active version")) for code in advanced]


def _surface_choices(project: Any, version_uid: str) -> Any:
    """Las superficies que ofrece la cubicación (la 011: las rejillas del proyecto y de la versión activa, ni TIN ni diferencias)."""
    from ...reserves import surfaces as res_surfaces  # al usarlo: habilitar no carga el dominio

    return tuple(item for item in res_surfaces.surface_choices(project, version_uid=version_uid) if not item.name.startswith(des_panels.CODE_GRID_PREFIXES))  # ni la rejilla de máscara de códigos (E-4)


def _ensure() -> None:
    """Las listas, leídas si no son las del proyecto, la versión y el idioma de ahora (un guion que no pasó por ``invoke``, una versión nueva, unos avances creados)."""
    version = scene_versions.active_version() or ""
    if _CHOICES.key != (id(SESSION.project), version, i18n.language()):
        try:
            refresh_choices(SESSION.project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudieron leer los planes y las superficies para el diálogo de los avances", exc_info=True)
            _CHOICES.key = (id(SESSION.project), version, i18n.language())


def plan_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los planes del proyecto con el nombre que les dio la persona (UI-04); sin ninguno, «—» con su porqué (UI-13)."""
    _ensure()
    return _CHOICES.plans


def partition_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las particiones de fases de la versión activa por su nombre (la última, al final); sin ninguna, «—» con su porqué."""
    _ensure()
    return _CHOICES.partitions


def start_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las superficies del proyecto y de la versión activa con su nombre sin el prefijo de su familia (UI-04, UI-08)."""
    _ensure()
    return _CHOICES.surfaces


def restored_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """«Sin superficie restaurada» (primero: es opcional) y las superficies."""
    _ensure()
    return _CHOICES.restored


def contour_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """«Sin contornos fijados» (primero: es opcional), las capas de polígonos del proyecto y la propuesta editable de cada plan ya creado."""
    _ensure()
    return _CHOICES.contours


def start_field_items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """«Cada capa es de un frente» (primero) y los campos de texto de las capas de arranque del plan elegido."""
    _ensure()
    return _CHOICES.start_fields.get(str(getattr(self, "plan", "")), [(NONE, tr("Each layer is of one front"), tr("Each start layer has one line or point per front: no field names the front"))])


def export_plan_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los planes con sus avances creados en la versión activa (lo que se puede exportar); sin ninguno, «—» con su porqué."""
    _ensure()
    return _CHOICES.exportable


_STALE_NOTES: dict[str, str] = {}
"""El aviso de cada plan **obsoleto** de la versión activa (código del plan → texto), tal como lo dice el selector de ficheros de «Exportar el plan…» (T56, DIFF-022i): lo pone ``invoke`` y lo quita
``execute``; un plan al día no tiene entrada."""
STALE_NOTE_WIDTH = 260
"""El ancho (px a escala 1,0) al que se parte el aviso en la barra lateral del selector de ficheros (UI-28: ninguna etiqueta se corta)."""


def stale_notice(project: Any, version: str, code: str, name: str) -> str:
    """Lo que dice «Exportar el plan…» de un plan **obsoleto** (RF-022-27, DIFF-022i; UI-09): «El plan «X» está obsoleto: cambió …; el CSV lleva las cifras vigentes de la última vez que se calcularon»,
    con el nombre que le dio la persona y la causa en nombres legibles (la 008), en el idioma de Geoblender. ``""`` si el plan está al día o la versión no tiene sus avances. Solo lee."""
    from ...reserves import advance_export  # al usarlo: habilitar no carga el cálculo

    cause = advance_export.stale_cause(project, code, version=version, language=i18n.language())
    if not cause:
        return ""
    return tr("The plan «{plan}» is out of date: {cause}; the CSV carries the figures of the last time they were calculated", plan=name, cause=cause)


MAX_LACKING = 3
"""Cuántas fases que faltan nombra el aviso de la partición elegida (las demás, «y N más»)."""


def missing_text(plan: str, partition: str) -> str:
    """Lo que le falta a la partición ``partition`` (su código) para los frentes del plan ``plan`` (T62, M-4; RF-022-10, RF-022-13; UI-09, UI-13): **una línea**, antes de «Calcular», con **cada fase del
    dominio de un frente que la partición no tiene** (con los nombres de la persona: la fase y el frente, nunca claves) y qué hacer; vacía si las tiene todas o si no se pudo leer qué fases tiene.
    Es lo que de otro modo rechaza «Calcular» con «El frente «F1» toma la fase «A», que la partición no tiene»."""
    have = _CHOICES.phase_names.get(partition)
    if have is None:
        return ""
    lacking = plan_state.missing_phases(_CHOICES.domains.get(plan, ()), have)
    if not lacking:
        return ""
    shown = ", ".join(tr("«{phase}» (front «{front}»)", phase=phase, front=front) for front, phase in lacking[:MAX_LACKING])
    if len(lacking) > MAX_LACKING:
        shown = tr("{names} and {count} more", names=shown, count=len(lacking) - MAX_LACKING)
    name = next((item[1] for item in _CHOICES.partitions if item[0] == partition), partition)
    return tr("Missing in the partition «{partition}»: {phases}. Choose another partition or correct the domain of the fronts in the plan.", partition=name, phases=shown)


# --- «Avances por periodo…» -----------------------------------------------------------------------------------------------------------


def _pick(found: list[tuple[str, str, str]], names: tuple[str, ...]) -> str | None:
    """El primero de ``found`` cuyo nombre (en minúsculas) empieza o es uno de ``names`` (lo que propone el diálogo: UI-03); ``None`` si ninguno."""
    for identifier, label, _about in found:
        if identifier != NONE and any(label.lower().startswith(name) for name in names):
            return identifier
    return None


class GEOBLENDER_OT_res_compute_advances(res_plan._Stateful, ProvenanceAwareOperator, _StepsModal, bpy.types.Operator):
    """Advances of a plan by period: the position of each front so that each period gives its production, with the topography of each advance, the capacity of the dumps and the figures"""

    bl_idname = ADVANCES
    bl_label = "Advances by period…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = res_provenance.ADVANCES
    COMMAND = ADVANCES
    STEP_BUDGET_S = 0.05
    """Como las órdenes de la 018 y de las fases: cada paso, ≤ 0,05 s (ninguna llamada de más de 0,2 s, RNF-022-05)."""

    plan: EnumProperty(  # type: ignore[valid-type]
        name="Advances plan", description="Advances plan of the project whose advances are calculated: its periods, its fronts and its production", items=plan_items, options=_FIELD)
    partition: EnumProperty(  # type: ignore[valid-type]
        name="Partition", description="Partition into phases of the active version that the fronts of the plan advance in", items=partition_items, options=_FIELD)
    start: EnumProperty(  # type: ignore[valid-type]
        name="Start surface", description="Surface of the ground at the start of the plan: what the first advance excavates from", items=start_items, options=_FIELD)
    restored: EnumProperty(  # type: ignore[valid-type]
        name="Restored surface", description="Surface the excavated cells are restored to, behind the front (optional: without it the advances have no progressive restoration)",
        items=restored_items, options=_FIELD)
    contours: EnumProperty(  # type: ignore[valid-type]
        name="Fixed contours layer", description="Layer of polygons with the advances you corrected by hand (optional): they are kept and the following ones are calibrated again",
        items=contour_items, options=_FIELD)
    start_field: EnumProperty(  # type: ignore[valid-type]
        name="Front field of the start layers", description="Text field of the start layers that names the front of each line or point (none: each layer is of one front)",
        items=start_field_items, options=_FIELD)
    # La ventana de crear, los pasos con el temporizador, la vista previa y descartar: los pone quien lanza la orden (invoke, los botones).
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    in_steps: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    preview: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    discard: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    show_advanced: BoolProperty(  # type: ignore[valid-type]
        name="Advanced", description="Show or hide the options that are rarely changed", default=False, options=_HIDDEN)

    _mode = "calculate"
    """Lo que hacen los pasos que corren: ``calculate``, ``create`` o ``preview``."""

    # --- El diálogo -------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Con ``discard`` o ``preview``, lo hace (los botones del panel y del diálogo). Con ``confirm``, la ventana de crear el cálculo abierto (retomarlo, UI-14). Si no: sin versión activa, la
        ventana que pide una (RF-009-05); con motivo para no poder, lo dice y no abre nada; si puede, las listas leídas de nuevo, la propuesta (UI-03) y el diálogo (Intro calcula)."""
        self.provenance_dialog = True
        self.in_steps = getattr(context, "window", None) is not None
        if self.discard or self.preview:
            return self.execute(context)
        if self.confirm:
            return self._confirmation(context)
        refusal = self._version_refusal()
        if refusal is not None:
            if scene_versions.active_version() is not None:
                self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        blocked = res_plan.reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        try:
            refresh_choices(SESSION.project)
            self._propose()
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label),
                                                          confirm_text=tr("Calculate"))

    def _propose(self) -> None:
        """Lo que propone el diálogo si quien lo lanza no lo dio (UI-03): el plan que está elegido en el panel o el primero, la última partición (o la del objeto ``PHASE`` activo), la superficie
        que se llama «partida» y la «restaurada» si las hay, y el campo que nombra el frente (``frente``) si las capas de arranque lo tienen. Los contornos fijados, sin elegir (UI-21)."""
        given = self.properties.is_property_set
        if not given("plan") or self.plan in ("", NONE):
            shown = plan_panels.plan_view()
            chosen = str(getattr(shown, "plan_code", "")) if shown is not None else ""
            codes = [item[0] for item in _CHOICES.plans if item[0] != NONE]
            self.plan = chosen if chosen in codes else (codes[0] if codes else NONE)
        if not given("partition") or self.partition in ("", NONE):
            # La más reciente que tiene todas las fases que pide el plan (T62, M-4); la del objeto PHASE activo, si las tiene todas. El H3 proponía la más antigua porque su objeto estaba activo.
            codes = [item[0] for item in _CHOICES.partitions if item[0] != NONE]
            found = res_plan._partitions()
            active = res_plan._active_partition(bpy.context, found)
            by_dataset = {item.dataset: item.code for item in found}
            needed = [phase for _front, domain in _CHOICES.domains.get(str(self.plan), ()) for phase in domain]
            self.partition = plan_state.suggest_partition([(code, _CHOICES.phase_names.get(code, ())) for code in codes], needed, by_dataset.get(active or "")) or NONE
        if not given("start") or self.start in ("", NONE):
            found_start = _pick(_CHOICES.surfaces, _PROPOSED_START)
            self.start = found_start or (next((item[0] for item in _CHOICES.surfaces if item[0] != NONE), NONE))
        if not given("restored") or self.restored in ("",):
            self.restored = _pick(_CHOICES.surfaces, _PROPOSED_RESTORED) or NONE
        if not given("contours") or self.contours == "":
            self.contours = NONE
        if not given("start_field") or self.start_field == "":
            fields = _CHOICES.start_fields.get(str(self.plan), [])
            self.start_field = next((item[0] for item in fields if item[0].lower() in _PROPOSED_FRONT_FIELD), NONE)

    def _confirmation(self, context: Any) -> set[str]:
        """La ventana de crear el cálculo abierto: su resumen y el botón que dice qué hace (:func:`bl.ops.res_plan.confirm_text`); «Cancelar» y cerrarla lo sueltan."""
        held = res_plan.calculation()
        if held is None or held.mode != "advances":
            self.report({"ERROR"}, tr("There is no open calculation: compute first"))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=held.title, confirm_text=res_plan.confirm_text(held))

    def draw(self, context: Any) -> None:
        """Arriba el plan, la partición y las superficies; debajo, lo que se da por defecto con su tipo y el coste de calcular; lo avanzado, plegado; y «Vista previa». En la ventana de crear, el
        resumen y «Descartar el cálculo», aparte del botón principal (UI-20)."""
        layout = self.layout
        if self.confirm:
            plan_panels.draw_summary(layout, DIALOG_WIDTH)
            layout.separator()
            layout.operator(ADVANCES, text=tr("Discard the calculation"), icon="TRASH", translate=False).discard = True
            return
        layout.use_property_split = True
        waiting = plan_panels.pending()
        if waiting:
            plan_panels.draw_text(layout, tr("There is a calculation not yet created: «Calculate» replaces it; «Resume the calculation» is in the panel of the plan"), DIALOG_WIDTH, alert=True)
        box = layout.box()
        box.prop(self, "plan", text=tr("Advances plan"), translate=False)
        box.prop(self, "partition", text=tr("Partition"), translate=False)
        lacking = missing_text(str(self.plan), str(self.partition))
        if lacking:
            plan_panels.draw_text(box, lacking, DIALOG_WIDTH, alert=True)  # antes de «Calcular» (UI-09, UI-13), una vez
        box.prop(self, "start", text=tr("Start surface"), translate=False)
        box.prop(self, "restored", text=tr("Restored surface"), translate=False)
        info = layout.box()
        lines = _CHOICES.figures.get(str(self.plan), ())
        if lines:
            plan_panels.draw_text(info, tr("Figures by default or still to be confirmed (change them in the plan):"), DIALOG_WIDTH)
            for line in lines[:4]:
                plan_panels.draw_text(info, line, DIALOG_WIDTH)
        if self.start_field not in ("", NONE):
            plan_panels.draw_text(info, tr("The front of each start line is read from the field «{field}»", field=self.start_field), DIALOG_WIDTH)
        size = _CHOICES.sizes.get(str(self.plan))
        if size is not None and _CHOICES.cells:
            plan_panels.draw_text(info, cost_text(_CHOICES.cells, size[0], size[1]), DIALOG_WIDTH)
        shown = bool(self.show_advanced or self.contours not in ("", NONE))
        fold = layout.row()
        fold.prop(self, "show_advanced", text=tr("Advanced options"), icon="TRIA_DOWN" if shown else "TRIA_RIGHT", emboss=False, translate=False)
        if shown:
            more = layout.box()
            more.prop(self, "contours", text=tr("Fixed contours layer"), translate=False)
            more.prop(self, "start_field", text=tr("Front field of the start layers"), translate=False)
        row = layout.row()
        row.operator_context = "EXEC_DEFAULT"
        button = row.operator(ADVANCES, text=tr("Preview"), icon="HIDE_OFF", translate=False)
        for prop in ("plan", "partition", "start", "restored", "contours", "start_field"):
            try:
                setattr(button, prop, getattr(self, prop))
            except (TypeError, ValueError, AttributeError):
                LOGGER.debug("El campo %s no pasa a la vista previa", prop, exc_info=True)
        button.preview = True
        button.in_steps = True

    # --- Lo pedido ---------------------------------------------------------------------------------

    def _request(self) -> Any:
        """Lo pedido en el diálogo como la ``AdvanceRequest`` (RF-022-08), comprobado sin escribir ni calcular nada. :class:`AdvancesFormError` si falta algo que el diálogo necesita."""
        from ...reserves.advance_store import AdvanceRequest  # al usarlo: habilitar no carga el cálculo

        def chosen(value: str) -> str | None:
            return None if value in ("", NONE) else str(value)

        if self.plan in ("", NONE):
            raise AdvancesFormError(tr("Choose the advances plan: there is none in the project"))
        if self.partition in ("", NONE):
            raise AdvancesFormError(tr("Choose the partition into phases: there is none in this version"))
        if self.start in ("", NONE):
            raise AdvancesFormError(tr("Choose the start surface: there is none in the project"))
        return AdvanceRequest(str(self.plan), str(self.partition), str(self.start), chosen(self.restored), chosen(self.start_field), chosen(self.contours))

    def _refused(self) -> str | None:
        """Por qué no se puede pedir ahora (la versión activa, el estado), o ``None``; sin versión activa, desde la interfaz, abre la ventana que pide una."""
        return self._version_refusal() or res_plan.reason_of(self.COMMAND) or None

    def _error_text(self, exc: BaseException) -> str:
        return error_text(exc)

    # --- Descartar, la vista previa y calcular -----------------------------------------------------------

    def execute(self, context: Any) -> set[str]:
        """Con ``discard``, descarta el cálculo abierto. Con ``confirm``, crea los avances (:meth:`_create`). Con ``preview``, prepara lo necesario por pasos y activa la vista previa
        (:meth:`_preview`). Si no, comprueba lo pedido (sin escribir nada si falta algo), pasa por la puerta de la 008 y calcula por pasos **sin registrar nada** (RF-022-29): desde la interfaz, en el
        modal con el avance y Esc; desde un guion, de una vez. Al terminar deja el cálculo abierto con su resumen y pide la ventana de crear."""
        if self.discard:
            return self._discard()
        if self.confirm:
            return self._create(context)
        refusal = self._refused()
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        try:
            request = self._request()
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, self._error_text(exc))
            return {"CANCELLED"}
        project, version = SESSION.project, scene_versions.active_version()
        self._project = project
        if self.preview:
            self._mode = "preview"
            steps = self._prepare_steps(project, request, version)
            return self._run(context, steps)
        ready = ensure_ready(self.provenance_op_type, [], report=self.report, dialog=self.provenance_dialog, version=version)
        if ready is None:
            return {"CANCELLED"}
        res_plan.discard_calculation()
        self._mode = "calculate"
        return self._run(context, self._calculate_steps(project, request, version))

    def _run(self, context: Any, steps: Iterator[Progress]) -> set[str]:
        """Los pasos en el modal con el avance y Esc (desde la interfaz) o de una vez (desde un guion)."""
        if self.in_steps and getattr(context, "window", None) is not None:
            self._start(context, steps)
            return {"RUNNING_MODAL"}
        self.report_log = []
        found = res_plan._drained(self, steps)
        if found is None:
            self._after_stop(context)
            return {"CANCELLED"}
        return self._arrived(context, found)

    def _discard(self) -> set[str]:
        """«Descartar el cálculo» (UI-14, UI-20): suelta el cálculo abierto, su resumen, sus temporales y la vista previa; el proyecto no cambia."""
        held = res_plan.calculation()
        res_plan.discard_calculation()
        res_plan._preview_off()
        if held is not None and held.mode == "advances":
            self.report({"INFO"}, tr("Calculation discarded: nothing has been written in the project"))
        return {"FINISHED"}

    def _prepare_steps(self, project: Any, request: Any, version: Any) -> Iterator[Progress]:
        """Los pasos de leer lo preparado (el plan, las fases, las superficies: cada ``yield`` del dominio, uno); el último lleva la ``PreparedAdvances``. **Nada se escribe** (UI-18)."""
        from ...reserves import advance_access  # al usarlo: habilitar no carga el cálculo
        from ...reserves import advance_store as store

        work = store.prepare_advances_units(project, request, version=version)
        index = 0
        while True:
            try:
                next(work)
            except StopIteration as stop:
                prepared = stop.value
                break
            index += 1
            yield Progress(PREPARE_PHASE, min(index, 99), 100, "")
        reading = advance_access.attach_access_units(project, prepared)  # RF-022-21 (T51): las pistas de los MDT y su accesibilidad, solo leídas
        while True:
            try:
                next(reading)
            except StopIteration as stop:
                prepared = stop.value
                break
            index += 1
            yield Progress(PREPARE_PHASE, min(index, 99), 100, "")
        yield Progress("advances_prepared", 100, 100, "", result=prepared)

    def _calculate_steps(self, project: Any, request: Any, version: Any) -> Iterator[Progress]:
        """Los pasos de preparar (leer, rechazar) y calcular (``advance_calculate_steps``: calibrar, escribir y cubicar las excavaciones, pesar, componer el MDT de cada periodo, comprobar y comparar
        con la directa), de ≤ ``STEP_BUDGET_S`` cada uno; el último lleva la ``AdvanceCalculation``. **Nada se escribe en el proyecto**: sus temporales van fuera de él (UI-18)."""
        from ...reserves import advance_run  # al usarlo: habilitar no carga el cálculo

        prepared = None
        for step in self._prepare_steps(project, request, version):
            if step.result is not None:
                prepared = step.result
            else:
                yield step
        assert prepared is not None
        job = prepared.job
        self._report({"INFO"}, cost_text(int(job.grid.shape[0]) * int(job.grid.shape[1]), len(prepared.plan.periods), len(prepared.plan.fronts)))  # el coste, antes de calcular (UI-24)
        yield from self._with_dumps(project, advance_run.advance_calculate_steps(prepared, budget_s=self.STEP_BUDGET_S))

    def _with_dumps(self, project: Any, steps: Iterator[Progress]) -> Iterator[Progress]:
        """Los pasos del cálculo ``steps`` tal cual y, **si el resultado se puede crear**, con lo que dicen de los avances propuestos los planes del balance de la 031 que leen este plan (RF-031-16, T39): el
        aviso temprano de «no cabe» sale en el resumen, **antes de crear**, y no solo al calcular el balance. Se lee el proyecto **por pasos** (con Esc) y **no se escribe nada**; sin planes del balance que lo
        lean, el cálculo es el de siempre (``dumps`` vacío). Cerrarlos cierra los del dominio (sus temporales se borran, RF-022-29); un fallo al leer los destinos no rompe el cálculo de la 022."""
        try:
            for step in steps:
                found = step.result
                if found is not None and project is not None and getattr(found, "creatable", False):
                    found = yield from self._dumps_checked(project, found)
                    step = Progress(step.phase, step.done, step.total, step.message, result=found)
                yield step
        finally:
            close = getattr(steps, "close", None)
            if close is not None:
                close()

    def _dumps_checked(self, project: Any, found: Any) -> Iterator[Progress]:
        """Lo leído de los destinos para ``found`` (un ``AdvanceCalculation`` que se puede crear): el mismo cálculo con sus ``dumps`` (los planes del balance comprobados: los que caben no dicen nada), o él mismo si ningún plan del balance lee este plan. Un fallo del proyecto se anota en el
        registro y se sigue sin aviso (los avances se calculan igual)."""
        from ...reserves import balance_advance_warning  # al usarlo: habilitar no carga el cálculo

        prepared = found.prepared
        work = balance_advance_warning.advance_balance_steps(project, version=prepared.version.uid, code=prepared.code, figures=found.figures)
        dumps: tuple[Any, ...] = ()
        done = False
        try:
            while True:
                try:
                    next(work)
                except StopIteration as stop:
                    dumps = tuple(stop.value)
                    break
                yield Progress(DUMPS_PHASE, 99, 100, "")
            done = True
        except (GeoblenderError, sqlite3.Error, OSError):
            LOGGER.warning("No se pudo comprobar si los avances propuestos caben en los destinos", exc_info=True)
            dumps, done = (), True
        finally:
            work.close()
            if not done:  # Esc (o un error del programa) con el cálculo ya hecho y sin entregar: nadie más borraría sus temporales (RF-022-29)
                found.discard()
        return dataclasses.replace(found, dumps=dumps) if dumps else found

    def _arrived(self, context: Any, found: Any) -> set[str]:
        """Lo que hace la orden con el resultado de sus pasos: la vista previa, con la ``PreparedAdvances``; calcular, con la ``AdvanceCalculation``."""
        if self._mode == "preview":
            return self._show_preview(found)
        if self._mode == "create":
            self._registered(found)
            return {"FINISHED"}
        return self._finished(context, found)

    def _show_preview(self, prepared: Any) -> set[str]:
        """«Vista previa» (UI-12): activa la de los avances (``bl.draw.plan``: las líneas de arranque, las flechas del azimut y los dominios) con lo preparado, sin calcular ni escribir; la que hubiera
        activa se cambia por la nueva. Se quita al cancelar, con Esc, al crear y al conmutar a la interfaz de Blender."""
        try:
            from ..draw import plan as preview  # al usarlo: nada pesado al registrar

            preview.enable(preview.PlanAsk(advances=prepared))
        except (RuntimeError, GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, tr("The preview of the advances could not be shown: {detail}", detail=self._error_text(exc)))
            return {"CANCELLED"}
        version = scene_versions.active()
        self._report({"INFO"}, tr("Showing the preview of the advances «{name}» in {version}: the start of each front, its azimuth and its domain. Nothing is written until «Create advances».",
                                  name=prepared.plan.shown, version="" if version is None else version.code))
        return {"FINISHED"}

    def _finished(self, context: Any, found: Any) -> set[str]:
        """Deja el cálculo abierto (en memoria) con su resumen y su estado «a medias» (UI-14), lo dice en el informe **entero** (el título y cada línea), le da lo calculado a la vista previa si está
        activa y, desde la interfaz, pide la ventana de crear. Devuelve cómo acaba la orden."""
        prepared = found.prepared
        version = scene_versions.active()
        version_code = "" if version is None else version.code
        name = prepared.plan.shown
        title = tr("Advances «{name}» in {version}", name=name, version=version_code)
        res_plan.hold_calculation(res_plan._Held(found, "advances", name, prepared.code, version_code, title, self._project, {}))
        plan_panels.show(title, plan_panels.advances_summary(found, version=version_code), len(found.findings))
        plan_panels.set_pending(tr("Calculation of the advances «{name}» in {version} done and not created yet: «Create advances» writes it, «Discard the calculation» drops it", name=name,
                                   version=version_code))
        self._report({"INFO"}, title)
        for line in plan_panels.advances_summary(found, version=version_code, all_lines=True):
            self._report({"WARNING" if line.alert else "INFO"}, line.text)
        loaded = res_plan._preview_loaded()
        if loaded is not None and loaded.enabled() and loaded.ask() is not None and loaded.ask().kind == "advances":
            loaded.replace(loaded.PlanAsk(advances=prepared, calculation=found))
        if self.in_steps and getattr(context, "window", None) is not None:
            res_plan._ask_confirmation(context, self.COMMAND)
        return {"FINISHED"}

    # --- Crear ---------------------------------------------------------------------------------------

    def _create(self, context: Any) -> set[str]:
        """«Crear avances» (RF-022-15): registra ``res.advances`` —las excavaciones y los MDT, los contornos, la tabla y la capa propuesta, en una transacción— y, encadenada, ``res.advance_tonnage``
        (``create_with_tonnage_steps``): desde la interfaz, **por pasos** con el avance y Esc; desde un guion, de una vez. **No creable** (un frente no llegó a su objetivo), el rechazo dice la causa y no
        escribe nada; un cálculo que ya no vale (lo leído cambió) también."""
        held = res_plan.calculation()
        if held is None or held.mode != "advances":
            self.report({"ERROR"}, tr("There is no open calculation: compute first"))
            return {"CANCELLED"}
        from ...reserves import advance_tonnage_op  # al usarlo: habilitar no carga el cálculo

        self._mode, self._project, self._code, self._name = "create", SESSION.project, held.code, held.name
        try:
            steps = advance_tonnage_op.create_with_tonnage_steps(SESSION.project, held.calculation, name=held.name)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            res_plan.discard_calculation()
            res_plan._preview_off()
            self.report({"ERROR"}, self._error_text(exc))
            return {"CANCELLED"}
        return self._run(context, steps)

    def _committed(self) -> bool:
        """Si los avances del plan ya están creados en la versión activa (lo que dejó una creación a medias: la transacción se confirmó o no)."""
        project, version = getattr(self, "_project", None), scene_versions.active_version()
        if project is None or not version:
            return False
        try:
            with project.read() as conn:
                return str(getattr(self, "_code", "")) in plan_state.advance_codes(conn, version)
        except (GeoblenderError, sqlite3.Error, OSError):
            LOGGER.warning("No se pudo comprobar si los avances están creados", exc_info=True)
            return False

    def _registered(self, chained: Any) -> None:
        """Lo que hace la orden en cuanto los avances están **registrados**: Ctrl+Z no los deshace (se anota), los indicadores de la procedencia al día, el cálculo, el resumen y la vista previa fuera
        (los avances ya existen) y lo dice; si la encadenada falló, **los avances quedan** y el aviso dice que faltan las toneladas y por qué (caduca solo, UI-11)."""
        undo_watch.record(UndoKind.OPERATION, res_provenance.ADVANCES)
        if chained is not None and chained.tonnage is not None:
            undo_watch.record(UndoKind.OPERATION, res_provenance.ADVANCE_TONNAGE)
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        res_plan.discard_calculation()
        res_plan._preview_off()
        forget_choices()
        res_plan.forget_partitions()
        version = scene_versions.active()
        version_code = "" if version is None else version.code
        name = str(getattr(self, "_name", ""))
        if chained is not None:
            plan = chained.created.calculation.prepared.plan
            self._report({"INFO"}, tr("Advances «{name}» created in {version}: {periods} periods and {fronts} fronts", name=chained.created.name, version=version_code,
                                      periods=len(plan.periods), fronts=len(plan.fronts)))
            if chained.tonnage is None and chained.failure is not None:
                self._tonnage_missing(chained.created.name, version_code, error_text(chained.failure))
        else:
            self._tonnage_missing(name, version_code, "")
        # Crear escribe, no carga (UI-18): la vista queda como estaba y la persona no sabe que hay que cargar los contornos y el MDT de cada avance (H3-5; una línea del informe, sin ventana: UI-23)
        self._report({"INFO"}, tr("The contours and the MDT of each advance are not in the 3D view yet: load them in {path}", path=res_plan._where(res_plan.LOAD_INTO_VIEW)))

    def _tonnage_missing(self, name: str, version: str, cause: str) -> None:
        """Los avances están creados y las toneladas no: el aviso (en el informe y en los avisos de la sesión, que caducan) dice qué falta y por qué (UI-09, UI-11)."""
        where = res_plan._where(ASK_TONNAGE)  # la orden que las vuelve a pedir (T54, A-8): con su camino en el menú, no un «pídalas» sin orden
        text = (tr("The advances «{name}» are created in {version}, but the tonnage is missing: {cause} The advances are not undone: correct the cause and ask for the tonnage again in {path}",
                   name=name, version=version, cause=cause, path=where) if cause
                else tr("The advances «{name}» are created in {version}, but the tonnage is missing: it was cancelled. The advances are not undone: ask for the tonnage again in {path}", name=name,
                        version=version, path=where))
        self._report({"WARNING"}, text)
        project_session.notify(text)

    # --- En pasos (_StepsModal) --------------------------------------------------------------------

    def _status_text(self, step: Progress) -> str:
        """El avance en la barra de estado: «Calculando los avances… 40 % · «F1» · «A2» · Esc: cancelar» (el frente y el periodo que dice el paso: **por periodo y frente**), «Creando los avances… 42 % ·
        Esc: cancelar», «Leyendo el plan, las fases y las superficies… · Esc: cancelar» o «Preparando la vista previa… · Esc: cancelar»."""
        if self._mode == "preview":
            return tr("Preparing the preview of the advances… · Esc: cancel")
        if step.phase == PREPARE_PHASE:
            return tr("Reading the plan, the phases and the surfaces… · Esc: cancel")
        percent = max(0, min(100, int(100 * step.done / step.total))) if step.total else 0
        if self._mode == "create":
            return tr("Creating the advances… {percent} % · Esc: cancel", percent=percent)
        detail = "".join(f" · «{found}»" for found in _NAMES.findall(step.message))
        return tr("Calculating the advances… {percent} %{detail} · Esc: cancel", percent=percent, detail=detail)

    def _cancelled_text(self) -> str:
        if self._mode == "preview":
            return tr("Preview cancelled: nothing has been left half-done")
        if self._mode == "create":
            if self._committed():
                return tr("Cancelled: the advances «{name}» are created, but the tonnage is missing: ask for it again in {path}", name=getattr(self, "_name", ""),
                          path=res_plan._where(ASK_TONNAGE))
            return tr("Creation cancelled: the advances have not been created and the calculation has been discarded; nothing has been left half-done")
        return tr("Calculation cancelled: nothing has been left half-done")

    def _result(self, context: Any, step: Progress) -> set[str] | None:
        """Con el proyecto cerrado se para sin dejar nada y lo dice; con el resultado de los pasos, lo que toca (:meth:`_arrived`, o :meth:`_registered` si es lo creado)."""
        if project_session.current() is not getattr(self, "_project", None):
            return self._fail(context, tr("The project was closed while the advances were being worked out: nothing has been left half-done"))
        if step.result is None:
            return None
        self._done(context)
        return self._arrived(context, step.result)

    def _after_stop(self, context: Any) -> None:
        """Tras cancelar o fallar: si los avances llegaron a crearse (Esc o un fallo mientras se pesaban las toneladas), se registran y se dice que faltan las toneladas; el cálculo abierto se suelta
        con sus temporales y la vista previa se quita (UI-11, UI-16)."""
        if self._mode == "create" and self._committed():
            self._registered(None)
        res_plan.discard_calculation()
        res_plan._preview_off()

    def _stop(self, context: Any, *, after: bool = True) -> set[str]:
        """Esc (o desactivar Geoblender) a mitad del cálculo, de la vista previa o de crear: los pasos se cierran como siempre (no queda nada) y se quitan el cálculo, el resumen, los temporales y la
        vista previa (:meth:`_after_stop`; sin ella, al desactivar, aquí)."""
        stopped = _StepsModal._stop(self, context, after=after)  # type: ignore[arg-type]
        if not after:
            res_plan.discard_calculation()
            res_plan._preview_off()
        return stopped

    def cancel(self, context: Any) -> None:
        """Lo que Blender llama al cancelar: un modal en curso cierra sus pasos (como Esc); la ventana de crear cerrada sin crear suelta el cálculo con sus temporales; el diálogo cerrado quita la
        vista previa (UI-16)."""
        if getattr(self, "_steps", None) is not None:
            _StepsModal.cancel(self, context)  # type: ignore[arg-type]
            return
        if self.confirm:
            res_plan.discard_calculation()
        res_plan._preview_off()
        res_plan.clear_notices()  # el resumen del cálculo no se queda en la barra de estado tras «Cancel» (T62, M-5)

    def modal(self, context: Any, event: Any) -> set[str]:
        try:
            return _StepsModal.modal(self, context, event)  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001 - los pasos cerrados no dejan nada a medias
            LOGGER.error("«%s» se ha parado", self.COMMAND, exc_info=exc)
            return self._fail(context, self._error_text(exc))


# --- «Volver a pedir las toneladas…» ---------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_ask_advance_tonnage(res_plan._Stateful, ProvenanceAwareOperator, _StepsModal, bpy.types.Operator):
    """Weigh the advances already created again: the tonnage, the swelling and the capacity of the plan with the densities and swell factors of today, replacing the ones it has, without touching the geometry"""

    bl_idname = ASK_TONNAGE
    bl_label = "Ask for the tonnage again…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = res_provenance.ADVANCE_TONNAGE
    COMMAND = ASK_TONNAGE
    STEP_BUDGET_S = 0.05
    """Como las demás órdenes de R-50: cada paso, ≤ 0,05 s (ninguna llamada de más de 0,2 s, RNF-022-05)."""

    plan: EnumProperty(  # type: ignore[valid-type]
        name="Advances plan", description="Advances plan of the active version whose tonnage is asked for again", items=export_plan_items, options=_FIELD)
    in_steps: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El diálogo con el plan (el elegido en el panel o el primero que tenga avances creados en la versión activa) y lo que hace la orden dicho antes (UI-18); con motivo para no poder (sin avances
        creados, sin versión activa, en solo lectura…), lo dice y no abre nada."""
        self.provenance_dialog = True
        self.in_steps = getattr(context, "window", None) is not None
        refusal = self._version_refusal()
        if refusal is not None:
            if scene_versions.active_version() is not None:
                self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        blocked = res_plan.reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        try:
            forget_choices()
            _ensure()
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        codes = [item[0] for item in _CHOICES.exportable if item[0] != NONE]
        if not codes:
            self.report({"ERROR"}, res_plan.reason_of(self.COMMAND) or tr("Choose the advances plan: none has its advances created in this version"))
            return {"CANCELLED"}
        shown = plan_panels.plan_view()
        chosen = str(getattr(shown, "plan_code", "")) if shown is not None else ""
        if not self.properties.is_property_set("plan") or self.plan in ("", NONE):
            self.plan = chosen if chosen in codes else codes[0]
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label),
                                                          confirm_text=tr("Ask for the tonnage"))

    def draw(self, context: Any) -> None:
        """El plan y lo que se hace, dicho antes de hacerlo (UI-18, UI-12): se pesa de nuevo y sustituye a lo que tiene el plan; los avances y su geometría no se tocan."""
        layout = self.layout
        layout.use_property_split = True
        layout.box().prop(self, "plan", text=tr("Advances plan"), translate=False)
        plan_panels.draw_text(layout, tr("The tonnage, the swelling and the capacity of the advances are weighed again with the densities and swell factors of today and replace the ones the plan has. "
                                         "The advances and their geometry are not touched."), DIALOG_WIDTH)

    def _error_text(self, exc: BaseException) -> str:
        return error_text(exc)

    def execute(self, context: Any) -> set[str]:
        """Vuelve a pedir las toneladas del plan elegido (``reserves.advance_tonnage_op.request_tonnage_steps``: ``res.advance_tonnage`` sobre lo ya creado, sustituyendo a la anterior; **sin preparar,
        calibrar ni cubicar** y sin tocar la geometría): desde la interfaz, **por pasos** con el avance en la barra de estado y Esc (no deja nada si se cancela o falla); desde un guion, de una vez."""
        refusal = self._version_refusal() or res_plan.reason_of(self.COMMAND) or None
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        from ...reserves import advance_tonnage_op  # al usarlo: habilitar no carga el cálculo

        project, version = SESSION.project, scene_versions.active_version()
        try:
            _ensure()
            codes = [item[0] for item in _CHOICES.exportable if item[0] != NONE]
            code = str(self.plan) if self.plan not in ("", NONE) else (codes[0] if codes else "")
            if not code:
                raise ValueError(tr("Choose the advances plan: none has its advances created in this version"))
            steps = advance_tonnage_op.request_tonnage_steps(project, code, version=str(version), budget_s=self.STEP_BUDGET_S)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        self._project, self._code = project, code
        if self.in_steps and getattr(context, "window", None) is not None:
            self._start(context, steps)
            return {"RUNNING_MODAL"}
        self.report_log = []
        found = res_plan._drained(self, steps)
        if found is None:
            return {"CANCELLED"}
        self._registered(found)
        return {"FINISHED"}

    def _registered(self, stored: Any) -> None:
        """Lo que hace la orden en cuanto las toneladas están **registradas**: Ctrl+Z no las deshace (se anota), los indicadores de la procedencia al día, las listas leídas de nuevo y lo dice, con **cada aviso
        de capacidad** (el déficit de una escombrera que no cabe: nunca impide, pero se ve)."""
        undo_watch.record(UndoKind.OPERATION, res_provenance.ADVANCE_TONNAGE)
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        forget_choices()
        version = scene_versions.active()
        self._report({"INFO"}, tr("Tonnage of the advances «{name}» asked for again in {version}: {periods} periods", name=stored.name, version="" if version is None else version.code,
                                  periods=len(stored.tonnage.periods)))
        for item in stored.findings:
            self._report({"WARNING"}, item.text(i18n.language()))

    # --- En pasos (_StepsModal) --------------------------------------------------------------------

    def _status_text(self, step: Progress) -> str:
        percent = max(0, min(100, int(100 * step.done / step.total))) if step.total else 0
        return tr("Asking for the tonnage… {percent} % · Esc: cancel", percent=percent)

    def _cancelled_text(self) -> str:
        return tr("Cancelled: nothing has been left half-done and the tonnage of the plan is as it was")

    def _result(self, context: Any, step: Progress) -> set[str] | None:
        """Con el proyecto cerrado se para sin dejar nada y lo dice; con las toneladas hechas, las registra (:meth:`_registered`)."""
        if project_session.current() is not getattr(self, "_project", None):
            return self._fail(context, tr("The project was closed while the tonnage was being worked out: nothing has been left half-done"))
        if step.result is None:
            return None
        self._done(context)
        self._registered(step.result)
        return {"FINISHED"}

    def modal(self, context: Any, event: Any) -> set[str]:
        try:
            return _StepsModal.modal(self, context, event)  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001 - los pasos cerrados no dejan nada a medias
            LOGGER.error("«%s» se ha parado", self.COMMAND, exc_info=exc)
            return self._fail(context, self._error_text(exc))


# --- «Exportar el plan…» ---------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_export_plan_csv(res_plan._Stateful, bpy.types.Operator):
    """Write the figures of the advances plan as a CSV for Excel in Spanish with the columns of the Annex III by stage (it is not an operation: nothing is written in the project, also in read-only)"""

    bl_idname = EXPORT
    bl_label = "Export the plan…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    COMMAND = EXPORT

    plan: EnumProperty(  # type: ignore[valid-type]
        name="Advances plan", description="Advances plan of the active version whose figures are exported", items=export_plan_items, options=_FIELD)
    filepath: StringProperty(  # type: ignore[valid-type]
        name="File", description="CSV file to write (never over an input of the project)", subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default=CSV_FILTER, options={"HIDDEN"})  # type: ignore[valid-type]
    check_existing: BoolProperty(default=True, options={"HIDDEN", "SKIP_SAVE"})  # type: ignore[valid-type]
    overwrite: BoolProperty(  # type: ignore[valid-type]
        name="Replace", description="Replace the file if it already exists", options=_FIELD)
    # La confirmación de sustituir el fichero (D-29) y si se lanzó desde la interfaz (entonces, sobre uno que ya existe, se pregunta): los pone invoke.
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    interactive: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El diálogo de fichero con el destino que propone (D-29): ``exports/<plan>_<V01.r1>.csv`` del proyecto o, en solo lectura, ese nombre en la carpeta personal; con ``confirm``, la
        confirmación de sustituir el que ya existe. Con motivo para no poder (sin avances creados…), lo dice y no abre nada."""
        from ...reserves import advance_export  # al usarlo: habilitar no carga el cálculo

        self.interactive = getattr(context, "window", None) is not None
        if self.confirm:
            self.overwrite = True
            return context.window_manager.invoke_confirm(self, event, title=tr("Replace the file"), message=tr("«{file}» already exists: replace it?", file=Path(self.filepath).name),
                                                         confirm_text=tr("Replace"), translate=False)
        blocked = res_plan.reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project, version = SESSION.project, scene_versions.active()
        try:
            forget_choices()
            _ensure()
            codes = [item[0] for item in _CHOICES.exportable if item[0] != NONE]
            if not codes:
                raise ValueError(res_plan.reason_of(self.COMMAND) or tr("No advances have been created in this version: {path}", path=res_plan._where(ADVANCES)))
            shown = plan_panels.plan_view()
            chosen = str(getattr(shown, "plan_code", "")) if shown is not None else ""
            if not self.properties.is_property_set("plan") or self.plan in ("", NONE):
                self.plan = chosen if chosen in codes else codes[0]
            found = advance_export.plan_export(project, str(self.plan), version="" if version is None else version.uid)
            _STALE_NOTES.clear()  # el aviso de los planes obsoletos, para el selector de ficheros (T56, DIFF-022i)
            for code, label, _about in _CHOICES.exportable:
                notice = stale_notice(project, version.uid, code, label) if version is not None and code != NONE else ""
                if notice:
                    _STALE_NOTES[code] = notice
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        if not self.filepath:
            folder = Path(project.root, gis_provenance.EXPORTS_FOLDER) if project.writable else Path.home()
            self.filepath = str(folder / found.default_name)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def draw(self, context: Any) -> None:
        """El plan que se exporta y «Sustituir» (en el selector de ficheros)."""
        self.layout.use_property_split = True
        self.layout.prop(self, "plan", text=tr("Advances plan"), translate=False)
        self.layout.prop(self, "overwrite", text=tr("Replace"), translate=False)
        notice = _STALE_NOTES.get(str(self.plan), "")
        if notice:  # un plan obsoleto se exporta igualmente, pero antes de escribir se dice con su causa (T56, DIFF-022i; UI-09, UI-25)
            plan_panels.draw_text(self.layout.box(), notice, STALE_NOTE_WIDTH, alert=True)

    def execute(self, context: Any) -> set[str]:
        """Escribe el CSV del plan elegido (``reserves.advance_export``: la cabecera con la procedencia y una fila por valor, para Excel en español; RF-022-27), de una vez; **no escribe nada en el
        proyecto** (D-29). El destino se comprueba antes: nunca sobre una entrada del proyecto ni, dentro de él, fuera de ``exports/``; sobre un fichero que existe, solo con «Sustituir» (desde la
        interfaz, se pregunta)."""
        from ...reserves import advance_export  # al usarlo: habilitar no carga el cálculo

        blocked = res_plan.reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project, version = SESSION.project, scene_versions.active()
        shown = self.filepath.strip()
        try:
            if not shown:
                raise ValueError(tr("Choose the file to export to"))
            _ensure()
            codes = [item[0] for item in _CHOICES.exportable if item[0] != NONE]
            code = str(self.plan) if self.plan not in ("", NONE) else (codes[0] if codes else "")
            found = advance_export.plan_export(project, code, version="" if version is None else version.uid)
            notice = stale_notice(project, version.uid, code, found.header.name) if found.header.stale and version is not None else ""
            if notice:  # obsoleto: se avisa con su causa **antes de escribir** y se exporta igualmente (T56, DIFF-022i)
                self.report({"WARNING"}, notice)
            target = advance_export.write_plan_csv(found, Path(bpy.path.abspath(shown)), project=project, read_only=read_only_dirs(), overwrite=bool(self.overwrite))
        except GisError as exc:
            window = getattr(context, "window", None) or res_plan._first_window()
            if exc.code == "gis.export_target_exists" and self.interactive and window is not None:
                self.report({"WARNING"}, error_text(exc))
                res_plan._invoke_later(self.COMMAND, window, confirm=True, plan=self.plan, filepath=shown)
            else:
                self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        _STALE_NOTES.clear()
        if notice:  # el estado (el último informe): se exportó, y con el plan obsoleto
            self.report({"WARNING"}, tr("Plan «{name}» exported to «{file}» out of date: its figures are those of the last time they were calculated", name=found.header.name, file=target.name))
        else:
            self.report({"INFO"}, tr("Plan «{name}» exported to «{file}»", name=found.header.name, file=target.name))
        return {"FINISHED"}


classes: tuple[type, ...] = (GEOBLENDER_OT_res_compute_advances, GEOBLENDER_OT_res_ask_advance_tonnage, GEOBLENDER_OT_res_export_plan_csv)
"""Las clases reales de «Avances por periodo…» y «Exportar el plan…» (T43) y de «Volver a pedir las toneladas…» (T54)."""
