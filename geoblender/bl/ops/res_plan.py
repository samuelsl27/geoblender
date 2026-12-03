# SPDX-License-Identifier: GPL-3.0-or-later
"""Las órdenes de las fases y los avances en Blender (spec 022; HU-022-5; RF-022-28; plan 022 §5.3.3 y §5.5; UI-13).

**T43 · «Avances por periodo…» y «Exportar el plan…»** (HU-022-2, HU-022-4, HU-022-5; RF-022-12 a 15, 20, 27, 28, 29): están en ``bl.ops.res_plan_advances`` (que usa de aquí ``_Stateful``, ``reason_of``, el
cálculo abierto y ``DIALOG_WIDTH``; este módulo no lo importa). El cálculo abierto de los avances (``mode == "advances"``) lleva temporales en disco: :func:`discard_calculation` los borra.

**T42 · el plan de avances** (HU-022-2; RF-022-08, 10, 15, 28): «Plan de avances…» y los diálogos de cada fila del panel están en ``bl.ops.res_plan_edit`` (que usa de aquí ``_Stateful``, ``reason_of`` y
``DIALOG_WIDTH``; este módulo no lo importa).

**T41 · los vértices y la cubicación por fase** (HU-022-1, HU-022-5; RF-022-07, RF-022-28; D-10, D-29, P-13; UI-07, UI-13, UI-18): :class:`GEOBLENDER_OT_res_report_phase_vertices` («Vértices replanteables de las
fases…») elige una partición de la versión activa **por su nombre**, los decimales (2 por defecto, un texto) y el destino del CSV (selector de fichero), enseña **la tabla** de lo guardado (los vértices
numerados por fase con X e Y, el área y el perímetro de su geometría: nada se recalcula) y exporta el CSV de ``reserves.phases_layer`` (Excel en español: BOM, «;», CRLF, coma decimal) con la guarda de
destinos de la 011 (``reserves.export.check_target``): **no escribe nada en el proyecto** (exportar no es una operación, D-29) y por eso se puede lanzar con el proyecto en solo lectura y con la versión no
editable. :class:`GEOBLENDER_OT_res_compute_phase_volumes` («Cubicar por fase y banco») **no tiene diálogo propio**: abre «Por unidad, fase y banco…» de la 011 con la última partición de la versión (o la
del objeto ``PHASE`` activo) ya como capa de dominios y su campo de nombre de fase como campo (:func:`open_breakdown`; sin código de cálculo nuevo, P-13).

**T40 · los diálogos de las fases** (HU-022-1; RF-022-01 a RF-022-05, RF-022-29; plan 022 §5.3.3 y §5.5; UI-01, 02, 03, 04, 09, 12, 16, 18, 19): :class:`GEOBLENDER_OT_res_define_phases`,
:class:`GEOBLENDER_OT_res_check_phases` y :class:`GEOBLENDER_OT_res_repair_phases` (modelo: «Nueva corta…» de la 018). Cada una abre un diálogo con **listas** del proyecto (UI-04: las capas con su
nombre, los campos de la capa elegida, el recinto), las reglas con su tipo (UI-03: HIPÓTESIS, sin valor por defecto; lo avanzado, plegado, UI-02) y **Vista previa** (``bl.draw.plan``), y calcula en el
modal con el avance y Esc (RF-022-29). **«Calcular» no escribe nada** (UI-18): deja el cálculo abierto con su resumen (``bl.ui.plan_panels``) y abre la ventana de crear; «Crear fases» escribe en una
transacción (``reserves.phases_store.create_phases_steps``, por pasos) y Esc, Cancelar y cerrar el proyecto no dejan nada (UI-16). «Comprobar fases…» **no escribe nunca**: da los hallazgos y, desde su
ventana, «Reparar en una partición nueva» abre «Reparar fases…» con la misma capa y recinto. Las reglas tecleadas se dan en memoria (``reserves.phases_store.prepare_phases(…, typed=…)``) y se escriben, con
su tipo, al crear.

**T39 · el estado.** Las ocho órdenes de la entrada R-50 (:data:`COMMANDS`: «Definir fases…», «Comprobar fases…», «Reparar fases…», «Vértices replanteables de las fases…», «Cubicar por fase y banco»,
«Plan de avances…», «Avances por periodo…» y «Exportar el plan…») están en el catálogo y en el menú Planificación. Sus clases reales (el diálogo y la ejecución de cada una) llegan con las tareas
**T40 a T43** y se suman a :data:`classes`; **la T40 trae las de las tres de las fases** y las cinco restantes las cubren las provisionales de ``bl.ui.provisional`` (no hacen nada: dicen «Disponible en
R-50 · Fases y avances»). Una clase real que fingiera trabajo mientras tanto sería una provisional disfrazada.

Lo que sí hay ya es **cuándo se puede lanzar cada una y, si no, por qué** (RF-022-28, UI-13), con la misma mecánica que las seis órdenes de la cubicación (RF-011-26: sin proyecto, en solo lectura o con la
versión activa no editable): una comprobación por orden (``bl.ui.commands.register_check``: la orden se dibuja desactivada en el menú, el menú contextual y el acceso rápido) que devuelve "" o el motivo,
en el idioma de Geoblender. Las funciones de motivo (:func:`reason_of`) son **públicas**: el ``poll`` y la descripción de cada clase real las usan (``poll_message_set(motivo)``), para que el motivo se lea
también al pasar el ratón por la orden desactivada y no solo se vea gris.

- Las que **escriben** en el proyecto (RF-022-28 b: «Definir fases…», «Reparar fases…», «Plan de avances…», «Avances por periodo…» y «Cubicar por fase y banco»; y «Volver a pedir las toneladas…», T54) piden
  el proyecto en escritura y la versión activa editable: sin proyecto, «Abra un proyecto»; en solo lectura, «Proyecto en solo lectura: …»; con la activa SUPERADO o DESCARTADO, «V02 está en estado SUPERADO:
  cree una versión nueva a partir de ella». Las que **solo leen o exportan** (RF-022-28 a, T56, DIFF-022f: «Comprobar fases…», «Vértices replanteables de las fases…» —T41— y «Exportar el plan…» —T43—)
  piden solo un proyecto abierto y lo suyo, y se pueden lanzar también en solo lectura y con la versión no editable (D-29 de la 011). Y, además, lo suyo:

  - «Definir fases…», «Reparar fases…» y «Plan de avances…»: nada más (sin versión activa siguen activas: al lanzarlas piden elegir o crear una, como la cubicación, RF-011-20; el plan es del proyecto);
  - «Comprobar fases…» (**no escribe nunca**; en solo lectura da sus hallazgos y, como no puede reparar, su ventana cierra la comprobación y dice por qué no abre «Reparar fases…»): una capa de entidades
    que comprobar (no hay ninguna: «Topografía ▸ …»);
  - «Vértices replanteables de las fases…» (T41: solo pide un proyecto abierto y una partición, como «Exportar el plan…»: D-29) y «Cubicar por fase y banco»: una partición en la versión activa (sin
    versión, la piden; sin partición, «No hay fases en esta versión: …»);
  - «Avances por periodo…»: un plan de avances en el proyecto, una partición en la versión activa y, desde la T43, una superficie de la que partir («No hay superficies en el proyecto: …»).

- «Exportar el plan…» **no escribe en el proyecto** (D-29 de la 011: la tabla se guarda fuera de él, en la carpeta del plan o, en solo lectura, en la personal): se puede lanzar en solo lectura y con la
  versión no editable; pide un proyecto abierto, un plan y, desde la T43, **los avances de algún plan creados en la versión activa** (sin ellos no hay qué exportar: «No hay avances creados en esta
  versión: …»).

- **T54 · «Volver a pedir las toneladas…»** (A-8; ``bl.ops.res_plan_advances``): **escribe** (una operación ``res.advance_tonnage`` que sustituye a la anterior), así que pide el proyecto en escritura, la versión
  activa editable y unos avances creados en ella; nada más (no hay plan ni superficie que elegir: solo pesa lo ya creado).

El estado se lee del proyecto en cada dibujo (unas lecturas pequeñas, ``reserves.plan_state``); una lectura que falla (una base bloqueada un instante) no desactiva nada: lo dirá la orden al lanzarse.
"""

from __future__ import annotations

import logging
import math
import re
import sqlite3
import sys
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from ...core import i18n
from ...core.catalog.search import path_text
from ...core.errors import GeoblenderError
from ...core.i18n import language, tr
from ...core.params import ParamKind
from ...core.params import definition as param_definition
from ...core.project.model import Progress
from ...core.provenance.undo import UndoKind
from ...gis import provenance as gis_provenance
from ...gis.messages import GisError
from ...reserves import plan_state
from ...reserves import provenance as res_provenance
from ...reserves.messages import ResError, render
from ...reserves.params import phase_key
from ..props.core import OBJECT_PROPERTY
from ..scene import project_session, undo_watch
from ..scene import versions as scene_versions
from ..ui import commands, plan_panels
from ..ui import provenance as ui_provenance
from ..ui.commands import catalog, command_idname, described, with_note
from ..ui.commands import text as command_text
from ..ui import res_panels
from ..ui.res_panels import NOT_SHOWN, record_text
from .core import _StepsModal
from .core_provenance import SESSION, ProvenanceAwareOperator, ensure_ready, error_text, read_only_dirs, write_unavailable
from .des import _FIELD, _HIDDEN, TRANSLATION_CONTEXT, ProfileFormError, typed_number

LOGGER = logging.getLogger("geoblender.bl.ops")

DEFINE = "geoblender.res_define_phases"
CHECK = "geoblender.res_check_phases"
REPAIR = "geoblender.res_repair_phases"
VERTICES = "geoblender.res_report_phase_vertices"
VOLUMES = "geoblender.res_compute_phase_volumes"
STAGES = "geoblender.res_edit_stages"
ADVANCES = "geoblender.res_compute_advances"
EXPORT = "geoblender.res_export_plan_csv"
ASK_TONNAGE = "geoblender.res_ask_advance_tonnage"
CARRY = "geoblender.res_carry_roads"
REMOVE_RAMP = "geoblender.res_remove_advance_ramp"
"""«Quitar una rampa de un avance…» (spec 032, T32): su clase está en ``bl.ops.res_plan_ramp``."""
LOAD_INTO_VIEW = "geoblender.core_load_into_view"
"""La orden que carga en la vista lo escrito (T60, H3-5): su camino en los menús sale del catálogo."""
COMMANDS: tuple[str, ...] = (DEFINE, CHECK, REPAIR, VERTICES, STAGES, ADVANCES, VOLUMES, EXPORT, ASK_TONNAGE, CARRY, REMOVE_RAMP)
"""Las diez órdenes de R-50 (``bl_idname``): las siete de RF-022-28, «Exportar el plan…», desde la T54 (A-8) «Volver a pedir las toneladas…» y, desde la T65 (RF-022-31), «Traer las pistas al avance siguiente…»;
y, de la spec 032 (T32), «Quitar una rampa de un avance…», en el mismo menú."""

# --- Los motivos ----------------------------------------------------------------------------------------------------------------


def _asked(question: Callable[[sqlite3.Connection], bool]) -> bool:
    """La respuesta de ``question`` sobre el proyecto de la sesión, leyéndolo; ``True`` sin proyecto o si la lectura falla (no hay un motivo que dar: lo dirá la orden al lanzarse)."""
    project = SESSION.project
    if project is None:
        return True
    try:
        with project.read() as conn:
            return question(conn)
    except (GeoblenderError, sqlite3.Error, OSError):
        LOGGER.debug("No se pudo leer el estado de las fases y los avances", exc_info=True)
        return True


def _where(idname: str) -> str:
    """Dónde está la orden ``idname`` en los menús («Planificación ▸ Fases ▸ Definir fases…»), en el idioma de Geoblender: el catálogo lo dice, no un texto escrito a mano."""
    return path_text(commands.catalog(), idname, language())


def _edit_reason() -> str:
    """Por qué no se puede escribir en el proyecto y en la versión activa ahora (sin proyecto, solo lectura, versión no editable), o ""."""
    return write_unavailable() or scene_versions.not_editable_text() or ""


def _no_phases_reason() -> str:
    """Por qué no hay una partición que leer en la versión activa («Elija antes la versión activa: …» o «No hay fases en esta versión: …»), o ""."""
    version_uid = scene_versions.active_version()
    if not version_uid:
        return tr("Choose the active version first: Project ▸ Versions ▸ Active version")
    if not _asked(lambda conn: plan_state.has_phases(conn, version_uid)):
        return tr("No phases in this version: {path}", path=_where(DEFINE))
    return ""


def _no_plan_reason() -> str:
    """«No hay un plan de avances: …» si el proyecto no tiene ninguno, o ""."""
    if not _asked(plan_state.has_plan):
        return tr("There is no advances plan: {path}", path=_where(STAGES))
    return ""


def _no_advances_reason() -> str:
    """«No hay avances creados en esta versión: …» si la versión activa no tiene los avances de ningún plan (lo que «Exportar el plan…» exporta; T43), o ""; sin versión activa, «Elija antes la versión
    activa: …»."""
    version_uid = scene_versions.active_version()
    if not version_uid:
        return tr("Choose the active version first: Project ▸ Versions ▸ Active version")
    if not _asked(lambda conn: plan_state.has_advances(conn, version_uid)):
        return tr("No advances have been created in this version: {path}", path=_where(ADVANCES))
    return ""


def _no_surfaces_reason() -> str:
    """«No hay superficies en el proyecto: …» si no hay una rejilla de la que partir (lo que «Avances por periodo…» pide como superficie de partida; T43), o ""."""
    version_uid = scene_versions.active_version() or ""
    if not _asked(lambda conn: plan_state.has_surfaces(conn, version_uid)):
        return tr("There are no surfaces in the project: {path}", path=_where("geoblender.gis_import_dtm"))
    return ""


def _no_layers_reason() -> str:
    """«No hay capas vectoriales en el proyecto: …» si no tiene ninguna capa de entidades que comprobar, o ""."""
    if not _asked(plan_state.has_feature_layers):
        return tr("There are no vector layers in the project: {path}", path=_where("geoblender.gis_import_vector"))
    return ""


def _edit(_context: Any = None, _cmd: Any = None) -> str:
    return _edit_reason()


def _check(_context: Any = None, _cmd: Any = None) -> str:
    """«Comprobar fases…» **no escribe nunca** (da hallazgos y no cambia la capa): pide un proyecto abierto y una capa de entidades que comprobar, y se puede lanzar con el proyecto en solo lectura y con
    la versión activa no editable (T56, RF-022-28, DIFF-022f; D-29 de la 011). Reparar lo que halle, no: «Reparar fases…» sí escribe."""
    return (SESSION.unavailable() or "") or _no_layers_reason()


def _partition(_context: Any = None, _cmd: Any = None) -> str:
    return _edit_reason() or _no_phases_reason()


def _readable_partition(_context: Any = None, _cmd: Any = None) -> str:
    """«Vértices replanteables de las fases…» **no escribe en el proyecto** (D-29 de la 011: es una exportación): pide un proyecto abierto y una partición en la versión activa, y se puede lanzar en
    solo lectura y con la versión no editable (T41)."""
    return (SESSION.unavailable() or "") or _no_phases_reason()


def _advances(_context: Any = None, _cmd: Any = None) -> str:
    return _edit_reason() or _no_plan_reason() or _no_phases_reason() or _no_surfaces_reason()


def _export(_context: Any = None, _cmd: Any = None) -> str:
    return (SESSION.unavailable() or "") or _no_plan_reason() or _no_advances_reason()


def _ask_tonnage(_context: Any = None, _cmd: Any = None) -> str:
    """«Volver a pedir las toneladas…» (T54, A-8) **escribe** una operación en la versión (como «Avances por periodo…»): pide el proyecto en escritura, la versión activa editable y los avances de
    algún plan creados en ella («No hay avances creados en esta versión: …»); no pide un plan ni una superficie (solo pesa lo ya creado)."""
    return _edit_reason() or _no_advances_reason()


def _carry_roads(_context: Any = None, _cmd: Any = None) -> str:
    """«Traer las pistas al avance siguiente…» (T65, RF-022-31) **escribe** (crea pistas nuevas en la versión y las calcula): pide el proyecto en escritura, la versión activa editable y los avances de algún
    plan creados en ella (de ahí salen el MDT del periodo y el del siguiente); como «Volver a pedir las toneladas…», no pide una superficie ni una partición."""
    return _edit_reason() or _no_advances_reason()


def _no_advance_ramps_reason() -> str:
    """«No hay rampas por guía en los avances de esta versión: …» si ningún avance de ningún plan nombra una (spec 032, T32), o ""; sin versión activa, «Elija antes la versión activa: …»."""
    version_uid = scene_versions.active_version()
    if not version_uid:
        return tr("Choose the active version first: Project ▸ Versions ▸ Active version")
    if not _asked(lambda conn: plan_state.has_advance_ramps(conn, version_uid)):
        return tr("No advance has a guided ramp in this version: {path}", path=_where("geoblender.des_pit_guide_ramp"))
    return ""


def _remove_ramp(_context: Any = None, _cmd: Any = None) -> str:
    """«Quitar una rampa de un avance…» (spec 032, T32) **escribe** (cambia un valor del plan en la versión): pide el proyecto en escritura, la versión activa editable y algún avance con una rampa por
    guía; no pide que los avances estén creados (quitarla de un plan sin calcular también vale)."""
    return _edit_reason() or _no_advance_ramps_reason()


CHECKS: dict[str, commands.Check] = {
    DEFINE: _edit, REPAIR: _edit, STAGES: _edit, CHECK: _check, VERTICES: _readable_partition, VOLUMES: _partition, ADVANCES: _advances, EXPORT: _export, ASK_TONNAGE: _ask_tonnage,
    CARRY: _carry_roads, REMOVE_RAMP: _remove_ramp,
}
"""La comprobación de «no aplicable ahora» de cada orden (``bl.ui.commands.register_check``)."""


def reason_of(idname: str) -> str:
    """Por qué no se puede lanzar ahora la orden ``idname`` (de :data:`COMMANDS`), en el idioma de Geoblender, o "" si se puede: lo que dice su comprobación, para el ``poll`` y la descripción de su
    clase real (``poll_message_set(motivo)``). ``KeyError`` si no es una orden de la 022."""
    return CHECKS[idname]()


# --- T40 · Los diálogos de las fases ---------------------------------------------------------------------------------------------

DIALOG_WIDTH = 520
"""El ancho de los diálogos de las fases (px a escala 1,0): con él y el modelo de alturas, cada uno cabe en 1920 × 1001 a 1,0, 1,25 y 1,5556 (UI-01)."""
LIMITS = "LIMITS"
"""El recinto por defecto: el perímetro de actuación ∩ el límite legal de la versión (la 012)."""
NONE = "—"
"""«Ninguno» de una lista (un campo opcional sin elegir)."""
CHECK_CODE = "comprobacion"
"""El código con el que se prepara una comprobación (no es una partición: no se escribe)."""
PARAMETERS = "geoblender.core_show_parameters"
STEP = "step_m"
REPAIRABLE = ("res.phase_gap", "res.phase_overlap", "res.phase_outside_enclosure")
"""Los hallazgos que **repara** «Reparar fases…» (huecos, solapes y lo que se sale del recinto): los demás (astillas, áreas desfasadas, polígonos no válidos) no los cambia."""
RULES: tuple[tuple[str, str, str], ...] = (
    ("dilation", "dilation_m", "Dilation of the marks (m)"),
    ("extension", "extension_m", "Extension to the limit (m)"),
    ("min_width", "min_width_m", "Minimum width (m)"),
    ("min_area", "min_area_m2", "Minimum area (m²)"),
    ("simplify", "simplify_m", "Boundary simplification (m)"),
    ("step", STEP, "Step of the mesh (m)"),
)
"""Las seis reglas del diálogo: la propiedad (texto: los decimales, regla 4), su parámetro ``res.phases.{c}.…`` y su rótulo."""
RULE_CONFLICTS = ("res.phase_rule_in_version", "res.phase_rule_in_project")
"""Los rechazos de una regla tecleada que ya vale otra cosa en la versión o el proyecto (``reserves.phases_store``)."""
_LAYER_KIND = {"polygon": "Layer of polygons", "point": "Layer of points", "line": "Layer of lines"}
_PROPOSED = {"name_field": ("nombre", "name"), "order_field": ("orden", "order"), "role_field": ("papel", "role"), "counts_field": ("cuenta", "counts"), "rest_field": ("resto", "rest")}
"""Los campos que propone el diálogo si la capa los tiene (UI-03: lo deducible se deduce y se enseña)."""


SECONDS_PER_CELL = 4.4e-6
"""Lo que tarda cada celda de la malla de la partición (s): **medido en la T45** (PC de referencia, Python de Blender) con 20 fases en 40 ha, reglas, vectorizado y simplificación: 1,32 s con celdas
de 1 m (400.000: 3,3 µs por celda) y 6,99 s con celdas de 0,5 m (1,6 M: 4,4 µs por celda; la dilatación cuesta más con más celdas de radio); se toma la de la malla fina. Antes, 1,25 µs: una
estimación del plan (P-4) que se quedaba 3,5 veces corta."""


def cost_text(prepared: Any) -> str | None:
    """El coste de calcular ``prepared`` dicho **antes de empezar** (UI-24, UI-10): las celdas de la malla en que se reparte el recinto y cuánto tarda (en s, con coma decimal; «menos de 1 s»
    si no llega). Solo las reglas de la malla lo tienen: reparar y comprobar son vectoriales (``None``)."""
    job = prepared.job
    if job is None:
        return None
    rings = [ring for polygon in prepared.enclosure for ring in polygon.rings[:1]]
    xs = [float(ring[:, 0].min()) for ring in rings] + [float(ring[:, 0].max()) for ring in rings]
    ys = [float(ring[:, 1].min()) for ring in rings] + [float(ring[:, 1].max()) for ring in rings]
    step = float(prepared.step_m)
    cells = max(1, math.ceil((max(xs) - min(xs)) / step)) * max(1, math.ceil((max(ys) - min(ys)) / step))
    seconds = cells * SECONDS_PER_CELL
    if seconds < 1.0:
        return tr("Calculating on a mesh of {cells} cells: less than 1 s", cells=i18n.format_number(float(cells), 0))
    return tr("Calculating on a mesh of {cells} cells: about {seconds} s", cells=i18n.format_number(float(cells), 0), seconds=i18n.format_number(seconds, 1))


def _t(msgid: str) -> str:
    """El texto del ``msgid`` que sale de una tabla (un rótulo, una descripción, un nombre de lista: no un literal de ``tr``), en el idioma de Geoblender; todos están en ``messages.toml``."""
    return i18n.translate(i18n.language(), msgid)


def _label_of(param: str) -> str:
    """El rótulo del diálogo de la regla ``param`` (``dilation_m``…), en el idioma de Geoblender."""
    return next((_t(label) for _prop, name, label in RULES if name == param), param)


_RULE_KEY = re.compile(r"res\.phases\.[a-z][a-z0-9_]*\.([a-z0-9_]+)")
"""La clave de una regla de las fases (``res.phases.phs_001.min_width_m``): el último trozo dice la regla."""


def rule_labels(text: str) -> str:
    """``text`` con la clave de cada regla de las fases que lleve (``res.phases.phs_001.min_width_m``) cambiada por **el rótulo del campo del diálogo** («Ancho mínimo (m)») en el idioma de Geoblender
    (UI-08: nunca una clave interna a la vista). Una clave cuya regla no está entre las del diálogo se deja como está."""
    return _RULE_KEY.sub(lambda found: _label_of(found.group(1)) if any(name == found.group(1) for _prop, name, _label in RULES) else found.group(0), text)


def _kind_text(param: str) -> str:
    """El tipo de la regla ``param`` como lo dicen los diálogos (UI-03, UI-09): «HIPÓTESIS: sin valor por defecto, lo elige usted»; el paso de la malla, ADOPTADO «algoritmo»."""
    if param == STEP:
        return tr("ADOPTED (algorithm): if you leave it empty, it is the step of the grid of the project")
    found = param_definition(phase_key(CHECK_CODE, param))
    kind = tr("ADOPTED") if found is not None and found.kind != ParamKind.HIPOTESIS else tr("ASSUMPTION")
    if found is None or found.default is None:
        return tr("{kind}: no default value, you choose it", kind=kind)
    value = float(found.default)  # type: ignore[arg-type]
    return tr("By default: {value}{unit} · {kind}", value=i18n.format_number(value, 0 if value.is_integer() else 2), unit="", kind=kind)


# --- Las listas: las capas del proyecto y sus campos (UI-04) -------------------------------------------------------------------------


@dataclass(eq=False)
class _Choices:
    """Lo leído del proyecto para las listas de los diálogos (listas vivas del módulo: Blender no copia lo que devuelve un ``items``)."""

    project: Any = None
    layers: list[tuple[str, str, str]] = field(default_factory=list)
    polygons: list[tuple[str, str, str]] = field(default_factory=list)
    enclosures: list[tuple[str, str, str]] = field(default_factory=list)
    fields: dict[str, dict[str, list[tuple[str, str, str]]]] = field(default_factory=dict)
    blank: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)
    threshold: str = ""


_CHOICES = _Choices()
_FIELD_KINDS = {"name_field": ("text", "Choose a field", "The field with the name of each phase"),
                "order_field": ("number", "Position in the layer", "Without a field, the order of each phase is its position in the layer"),
                "role_field": ("text", "No role", "The phases have no role"), "counts_field": ("number", "All count for the production", "Every phase counts for the production"),
                "rest_field": ("number", "None is the rest", "No phase is the rest: what no rule assigns is a finding"),
                "area_field": ("number", "No area field", "The areas of the layer are not compared")}


def _blank_choices() -> None:
    """Las listas de un proyecto sin capas (o sin proyecto): solo «—» con su porqué."""
    nothing = [(NONE, NOT_SHOWN, tr("There are no vector layers in the project"))]
    _CHOICES.layers, _CHOICES.polygons = list(nothing), list(nothing)
    _CHOICES.enclosures = [(LIMITS, tr("Action perimeter ∩ legal limit of the version"), tr("The action perimeter inside the legal limit, compiled in the active version"))]
    _CHOICES.fields = {}
    _CHOICES.blank = {prop: [(NONE, _t(label), _t(about))] for prop, (_kind, label, about) in _FIELD_KINDS.items()}
    _CHOICES.threshold = ""


def _field_list(prop: str, columns: Sequence[Any]) -> list[tuple[str, str, str]]:
    """La lista de campos de ``prop`` de una capa: primero la propuesta («—» con lo que pasa si no se elige) y después los campos que valen (``text``: de texto; ``number``: enteros o reales;
    ``any``: cualquiera que no sea binario), cada uno con su nombre tal cual lo tiene la capa. **Solo lo que el campo acepta** (UI-04, H3-8): la prioridad y los dos campos lógicos («cuenta» y «es el
    resto», 0 o 1) son numéricos; el nombre y el papel, de texto."""
    kind, label, about = _FIELD_KINDS[prop]
    wanted = {"text": ("TEXT",), "number": ("INTEGER", "DOUBLE"), "any": ("TEXT", "INTEGER", "DOUBLE")}[kind]
    shown = {"text": tr("Text field of the layer"), "number": tr("Numeric field of the layer"), "any": tr("Field of the layer")}[kind]
    return [(NONE, _t(label), _t(about)), *((column.field, column.field, shown) for column in columns if column.sql_type in wanted)]


def refresh_choices(project: Any) -> None:
    """Vuelve a leer de ``project`` las listas de los diálogos de las fases (UI-04): las capas de entidades con su nombre (sin el prefijo de su familia), las de polígonos (las fases dibujadas y
    el recinto elegido), el recinto por defecto, de cada capa sus campos y el umbral de informe de la comprobación. Sin proyecto o sin capas, «—» con su porqué. Si no se puede leer, el error sigue."""
    from ..ui import constraint_panels  # al usarlo: habilitar no lo carga entero

    _blank_choices()
    _CHOICES.project = project
    if project is None:
        return
    found = constraint_panels.search_layers(project)
    if not found:
        return
    from ...gis import store as gis_store  # al usarlo: habilitar no lo carga

    _CHOICES.layers = [(name, constraint_panels.layer_label(name), _t(_LAYER_KIND.get(kind, "Layer of polygons"))) for name, kind in found]
    polygons = [item for item, (_name, kind) in zip(_CHOICES.layers, found, strict=True) if kind == "polygon"]
    if polygons:
        _CHOICES.polygons = polygons
        _CHOICES.enclosures = [*_CHOICES.enclosures, *polygons]
    for source in gis_store.feature_sources(project, [name for name, _kind in found]):
        _CHOICES.fields[source.name] = {prop: _field_list(prop, source.columns) for prop in _FIELD_KINDS}
    from ...core.params import ParameterStore
    from ...reserves.params import REPORT_TOLERANCE

    _CHOICES.threshold = tr("Report threshold: {value} (it is changed in {path})", value=record_text(ParameterStore(project).get(REPORT_TOLERANCE), REPORT_TOLERANCE),
                            path=path_text(commands.catalog(), PARAMETERS, language()))


def _ensure() -> None:
    """Las listas, leídas si no son las del proyecto de la sesión (un guion que no pasó por ``invoke``)."""
    if _CHOICES.project is not SESSION.project or not _CHOICES.layers:
        try:
            refresh_choices(SESSION.project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudieron leer las capas para el diálogo de las fases", exc_info=True)
            _blank_choices()


def _polygons_only(owner: Any) -> bool:
    """Si la lista de capas de ``owner`` es solo de polígonos (las fases dibujadas de «Comprobar fases…» y «Reparar fases…»). El ``self`` que Blender da al *items* de una propiedad **no es la instancia de la
    clase** (no ve su ``POLYGONS_ONLY``: H3-8, se ofrecían las capas de puntos y de líneas): se reconoce también por el identificador de su RNA (``bl_rna.identifier``)."""
    if getattr(owner, "POLYGONS_ONLY", False):
        return True
    identifier = str(getattr(getattr(owner, "bl_rna", None), "identifier", ""))
    return identifier in POLYGON_ONLY_RNA


POLYGON_ONLY_RNA = frozenset({"GEOBLENDER_OT_res_check_phases", "GEOBLENDER_OT_res_repair_phases"})
"""Las órdenes cuya capa es de polígonos (sus clases tienen ``POLYGONS_ONLY``)."""


def layer_items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las capas de la lista del diálogo: todas las de entidades en «Definir fases…» (las marcas) y las de polígonos en las otras dos (las fases dibujadas)."""
    _ensure()
    return _CHOICES.polygons if _polygons_only(self) else _CHOICES.layers


def enclosure_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """El recinto: el perímetro de actuación ∩ el límite legal (por defecto) o una capa de polígonos."""
    _ensure()
    return _CHOICES.enclosures


def _fields_of(prop: str) -> Callable[[Any, Any], list[tuple[str, str, str]]]:
    def items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
        _ensure()
        return _CHOICES.fields.get(str(getattr(self, "layer", "")), {}).get(prop) or _CHOICES.blank[prop]

    return items


# --- El cálculo abierto ----------------------------------------------------------------------------------------------------------


@dataclass(eq=False)
class _Held:
    """El cálculo hecho y sin crear de la sesión (a lo más uno): lo que dejó «Calcular» —en memoria; nada escrito—, con lo que hace falta para crearlo (``name``, ``code``) o para
    pasar de la comprobación a la reparación (``values``)."""

    calculation: Any
    mode: str
    name: str
    code: str
    version: str
    title: str
    project: Any
    values: dict[str, Any]


_HELD: list[_Held] = []
_UNDO: list[Callable[[], None]] = []


def hold_calculation(held: _Held) -> None:
    """Deja ``held`` como el cálculo abierto (el anterior, si lo había, se suelta)."""
    _HELD[:] = [held]


def calculation() -> _Held | None:
    """El cálculo abierto de la sesión, o ``None``."""
    return _HELD[0] if _HELD else None


def discard_calculation() -> None:
    """Suelta el cálculo abierto y vacía el resumen (UI-11): cancelar, crear, cambiar de proyecto y desactivar Geoblender no dejan texto. No había nada escrito en el proyecto; lo que el cálculo dejó
    **fuera** de él (los temporales de los avances: ``AdvanceCalculation.discard``) se borra (RF-022-29)."""
    held = list(_HELD)
    _HELD.clear()
    plan_panels.clear()
    for item in held:
        discard = getattr(item.calculation, "discard", None)
        if callable(discard):
            discard()


_LAST: dict[str, dict[str, str]] = {}
"""Lo tecleado en el último «Calcular» o «Vista previa» de cada orden de las fases (``bl_idname`` → campo del diálogo → valor; T62, M-3): **solo de la sesión**, en memoria (no se guarda en el proyecto ni en
el ``.blend``). Lo ofrece el diálogo al volver a abrirse (:meth:`_PhasesCommand._recall`) y se olvida al crear la partición, al cambiar de proyecto y al desactivar Geoblender."""


def forget_typed() -> None:
    """Olvida lo tecleado en los diálogos de las fases (:data:`_LAST`)."""
    _LAST.clear()


def _preview_loaded() -> Any:
    """La vista previa del plan **si ya está importada** (si no, no puede estar activa)."""
    return sys.modules.get(f"{__package__.rsplit('.', 1)[0]}.draw.plan")


def _preview_off() -> None:
    """Quita la vista previa de las fases si está activa (cancelar, Esc, crear: UI-11, UI-16)."""
    loaded = _preview_loaded()
    if loaded is not None:
        loaded.disable()


def project_changed(_project: Any) -> None:
    """Otro proyecto o ninguno: el cálculo abierto era del anterior y se suelta (la vista previa la quita ella misma, ``bl.draw.plan``)."""
    discard_calculation()
    forget_typed()
    _CHOICES.project = None
    forget_partitions()


def cause_text(reason: Any) -> str:
    """La causa, en pocas palabras, de que unos avances no se puedan crear (``AdvanceCalculation.reason``: lo que dice el botón de la ventana de crear, RF-022-13, UI-19; el resumen la da entera): el
    frente que agota su dominio o salta un banco, la columna de materiales o una densidad que faltan, «el resto» con objetivo negativo; con otra, «vea el resumen». Sin clave interna (UI-08)."""
    code = str(getattr(reason, "code", ""))
    front = str(getattr(reason, "values", {}).get("front", "")) if reason is not None else ""
    if code == "res.advance_domain_exhausted":
        return tr("the front «{front}» runs out of its domain", front=front)
    if code == "res.advance_jump":
        return tr("a bench jump passes the tolerance in the front «{front}»", front=front)
    if code in ("res.advance_column_missing", "res.advance_density_missing", "res.advance_loose_useful"):
        return tr("the material column or a density is missing")
    if code == "res.advance_rest_negative":
        return tr("the target of the rest is negative")
    return tr("see the summary")


def confirm_text(held: _Held) -> str:
    """Lo que dice el botón de la ventana de crear (UI-19: verbo y objeto): «Crear fases»; si no se puede crear, **por qué** («No se puede crear: 2 hallazgos»); en la comprobación,
    «Reparar en una partición nueva» (si hay algo que reparar) o «Cerrar la comprobación»; en los avances (T43), «Crear avances» o «No se puede crear: <causa>» (:func:`cause_text`)."""
    if held.mode == "advances":
        return tr("Create advances") if held.calculation.creatable else tr("Cannot create: {cause}", cause=cause_text(held.calculation.reason))
    found = held.calculation.findings
    if held.mode == "check":
        return tr("Repair in a new partition") if any(item.code in REPAIRABLE for item in found) and not _edit_reason() else tr("Close the check")
    if held.calculation.creatable:
        return tr("Create phases")
    return tr("Cannot create: {count} findings", count=sum(1 for item in found if item.blocking) or len(found))


def clear_notices() -> None:
    """Quita de la barra de estado lo que dejó el cálculo de un diálogo cancelado (UI-11, UI-16; T62, M-5: «Todavía no se ha escrito nada: «Crear fases» escribe 4 fases…» se quedaba tras «Cancel»):
    los avisos de ``bl.ui.notices`` por el motivo «cancelar». Un fallo al quitarlos no impide cancelar."""
    from ..ui import notices  # al usarlo: bl.ui importa bl.ops

    try:
        notices.clear("cancel")
    except Exception:  # noqa: BLE001 - un aviso que no se quita no impide cancelar
        LOGGER.debug("No se pudieron quitar los avisos de la barra de estado", exc_info=True)


def _first_window() -> Any:
    manager = getattr(bpy.context, "window_manager", None)
    windows = list(getattr(manager, "windows", ()) or ())
    return windows[0] if windows else None


def _invoke_later(idname: str, window: Any, **values: Any) -> None:
    """Lanza la orden ``idname`` con ``INVOKE_DEFAULT`` y ``values`` en ``window`` en cuanto acaba lo que corre (un diálogo no se abre desde dentro de un modal); sin ventana, nada."""
    if window is None:
        return
    group, name = idname.split(".")

    def call() -> None:
        try:
            with bpy.context.temp_override(window=window):
                getattr(getattr(bpy.ops, group), name)("INVOKE_DEFAULT", **values)
        except (RuntimeError, TypeError, AttributeError, ReferenceError):
            LOGGER.warning("No se pudo abrir el diálogo de %s", idname, exc_info=True)

    bpy.app.timers.register(call, first_interval=0.0)


def _ask_confirmation(context: Any, idname: str) -> None:
    """Abre la ventana de crear (la misma orden con ``confirm``) en cuanto acaba el modal; sin ventana, nada (lo dice el informe y el cálculo espera a ``confirm=True``)."""
    _invoke_later(idname, getattr(context, "window", None) or _first_window(), confirm=True)


class PhasesFormError(ProfileFormError):
    """Lo que impide pedir las fases con lo escrito en el diálogo (ya en el idioma de Geoblender)."""


def _layer_name(identifier: str) -> str:
    """El nombre de una capa como se lee: sin el prefijo de su familia (``gis_fea_marcas`` → ``marcas``)."""
    for prefix in ("gis_fea_", "gis_dom_"):
        if identifier.startswith(prefix):
            return identifier.removeprefix(prefix) or identifier
    return identifier


DIALOG_FIELDS = ("name", "layer", "name_field", "order_field", "role_field", "counts_field", "rest_field", "area_field", "enclosure", "dilation", "extension", "min_width", "min_area", "simplify",
                 "step")
"""Los campos del diálogo que pasan a su vista previa: las propiedades que no pone quien lanza la orden."""


def _drained(operator: Any, steps: Iterator[Progress]) -> Any:
    """Los pasos de una orden de una vez (desde un guion): el resultado del último o, si fallan, ``None`` (ya dicho con el informe de ``operator``; sus pasos no dejan nada a medias)."""
    found = None
    try:
        for step in steps:
            if step.result is not None:
                found = step.result
    except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
        operator._report({"ERROR"}, operator._error_text(exc))
        return None
    if found is None:  # pragma: no cover - los pasos acaban siempre con su resultado
        operator._report({"ERROR"}, tr("The operation did not finish with its result"))
    return found


# --- Las órdenes -------------------------------------------------------------------------------------------------------------------


class _Stateful:
    """El estado de una orden de R-50 (RF-022-28, UI-13; sin base: NOM-01): ``poll`` activa solo si :func:`reason_of` no da motivo y, si lo da, lo dice (``poll_message_set``) y su descripción lo
    lleva en otra línea. Cada orden pone su :attr:`COMMAND`."""

    COMMAND = ""

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Activa si su comprobación (:data:`CHECKS`) no da motivo; si no, desactivada **con su motivo** (``reason_of``)."""
        reason = reason_of(cls.COMMAND)
        if reason:
            cls.poll_message_set(reason)  # type: ignore[attr-defined]
            return False
        return True

    @classmethod
    def description(cls, context: Any, properties: Any) -> str:
        """Su descripción y, desactivada, el motivo en otra línea (el mismo que dice el ``poll``)."""
        about = described(context, cls.COMMAND, (cls.__doc__ or "").strip())
        reason = reason_of(cls.COMMAND)
        return about if not reason or reason in about else with_note(about, reason)


class _PhasesCommand(_Stateful):
    """Lo común de «Definir fases…», «Comprobar fases…» y «Reparar fases…» (sin base: NOM-01; sus propiedades, las de las tres, que lo ponen delante de ``ProvenanceAwareOperator`` y
    ``_StepsModal``): el diálogo con sus listas, lo pedido comprobado sin escribir nada, el cálculo por pasos en el modal con el avance y Esc (o de una vez desde un guion), la ventana de crear con el
    resumen, la vista previa y el estado (``poll`` y descripción con el motivo). Cada orden pone en su clase su ``execute`` y su ``modal`` (los de aquí: así ``ProvenanceAwareOperator`` los envuelve
    para el diario de Ctrl+Z) y los datos de :attr:`COMMAND`, :attr:`MODE`, :attr:`MAIN_RULES` y :attr:`ADVANCED_RULES`."""

    MODE = "rules"
    POLYGONS_ONLY = False
    LAYER_LABEL = "Layer of marks"
    MAIN_RULES = ()
    ADVANCED_RULES = ()
    FIELDS = ("order_field", "role_field", "counts_field", "rest_field")
    CONFIRM = "Calculate"
    STEP_BUDGET_S = 0.05
    """Como las órdenes de la 018: cada paso, ≤ 0,05 s (ninguna llamada de más de 0,2 s, RF-022-29)."""

    name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Name of the phases, to tell them apart from the other partitions of the active version", options=_FIELD)
    layer: EnumProperty(  # type: ignore[valid-type]
        name="Layer", description="Layer of the project: the marks of the phases (polygons, points or lines) or, to check and repair, the layer of phases you drew (polygons)",
        items=layer_items, options=_FIELD)
    name_field: EnumProperty(  # type: ignore[valid-type]
        name="Name field", description="Text field of the layer with the name of each phase", items=_fields_of("name_field"), options=_FIELD)
    order_field: EnumProperty(  # type: ignore[valid-type]
        name="Priority field", description="Field of the layer with the order of each phase: where two marks overlap, the one with the lower order wins (none: the position in the layer)",
        items=_fields_of("order_field"), options=_FIELD)
    role_field: EnumProperty(  # type: ignore[valid-type]
        name="Role field", description="Text field of the layer with the role of each phase: exploitation, restoration, stockpile… (none: no role)", items=_fields_of("role_field"), options=_FIELD)
    counts_field: EnumProperty(  # type: ignore[valid-type]
        name="Counts field", description="Field of the layer that says whether each phase counts for the production (none: all of them count)", items=_fields_of("counts_field"), options=_FIELD)
    rest_field: EnumProperty(  # type: ignore[valid-type]
        name="Rest field", description="Field of the layer that marks the phase that receives what no rule assigns: at most one (none: no phase is the rest)", items=_fields_of("rest_field"),
        options=_FIELD)
    area_field: EnumProperty(  # type: ignore[valid-type]
        name="Area field", description="Field of the layer with the area of each phase, in square metres: the phases whose value differs from their geometry are listed (none: not compared)",
        items=_fields_of("area_field"), options=_FIELD)
    enclosure: EnumProperty(  # type: ignore[valid-type]
        name="Enclosure", description="What is split into phases: the action perimeter inside the legal limit of the version, or a layer of polygons of the project", items=enclosure_items,
        options=_FIELD)
    dilation: StringProperty(  # type: ignore[valid-type]
        name="Dilation of the marks (m)", description="How far each mark grows, in metres; an assumption with no default value", options=_FIELD)
    extension: StringProperty(  # type: ignore[valid-type]
        name="Extension to the limit (m)", description="The cells of the enclosure no farther than this from the edge and from a phase go to the nearest phase, in metres; an assumption with no "
                                                       "default value", options=_FIELD)
    min_width: StringProperty(  # type: ignore[valid-type]
        name="Minimum width (m)", description="The strip against the limit narrower than this goes to the phase it touches, in metres; an assumption with no default value", options=_FIELD)
    min_area: StringProperty(  # type: ignore[valid-type]
        name="Minimum area (m²)", description="What is left smaller than this goes to the neighbour with the longest common border, in square metres; an assumption with no default value",
        options=_FIELD)
    simplify: StringProperty(  # type: ignore[valid-type]
        name="Boundary simplification (m)", description="Most a boundary may move when it is simplified, in metres (empty: not simplified); an assumption with no default value",
        options=_FIELD)
    step: StringProperty(  # type: ignore[valid-type]
        name="Step of the mesh (m)", description="Side of the cells of the mesh the partition is made on, in metres (empty: the step of the grid of the project)", options=_FIELD)
    # La ventana de crear y los pasos con el temporizador, con el avance y Esc: los pone invoke; desde un guion, sin ellos, de una vez. «Vista previa»: la pone el botón del diálogo.
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    in_steps: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    preview: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    show_advanced: BoolProperty(  # type: ignore[valid-type]
        name="Advanced", description="Show or hide the rules that are rarely changed", default=False, options=_HIDDEN)

    _creating = False
    """Si los pasos que corren son los de crear (y no los de calcular)."""

    # --- El diálogo -------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Sin versión activa, la ventana que pide una (RF-009-05); con motivo para no poder (solo lectura, versión no editable, sin capas), lo dice y no abre nada. Con ``confirm``, la ventana de
        crear el cálculo abierto. Si no, las listas leídas de nuevo, la propuesta (UI-03) y el diálogo del cálculo: Intro calcula."""
        self.provenance_dialog = True
        self.in_steps = getattr(context, "window", None) is not None
        if self.confirm:
            return self._confirmation(context)
        refusal = self._version_refusal()
        if refusal is not None:
            if scene_versions.active_version() is not None:
                self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        blocked = reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project = SESSION.project
        try:
            refresh_choices(project)
            self._recall()
            self._propose(project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label),
                                                          confirm_text=_t(self.CONFIRM))

    _recalled: frozenset[str] = frozenset()
    """Los campos que :meth:`_recall` puso con lo tecleado la vez anterior: :meth:`_propose` no los toca."""

    def _remember(self) -> None:
        """Deja en :data:`_LAST` lo que hay en el diálogo (los campos de :data:`DIALOG_FIELDS` y si lo avanzado está abierto) para ofrecerlo al volver a abrirlo (T62, M-3: tras un resultado con
        hallazgos, «Cancel» cerraba todo y había que rehacer unos 20 pasos). Solo memoria de la sesión: nada se escribe."""
        _LAST[self.COMMAND] = {**{prop: str(getattr(self, prop)) for prop in DIALOG_FIELDS if hasattr(self, prop)}, "show_advanced": "1" if self.show_advanced else ""}

    def _recall(self) -> None:
        """Pone en el diálogo lo tecleado la vez anterior (:data:`_LAST`) **si sigue valiendo**: la capa, sus campos y el recinto solo si se siguen ofreciendo (una capa que ya no está, un campo que la
        capa ya no tiene: se vuelve a la propuesta, UI-04); y **nunca sobre lo que da quien lanza la orden** (UI-03: la comprobación pasa a la reparación con su capa y su recinto). Va antes de
        :meth:`_propose`, que no toca lo recordado."""
        saved = _LAST.get(self.COMMAND)
        if not saved:
            return
        given = self.properties.is_property_set
        recalled: set[str] = set()
        for prop in DIALOG_FIELDS:  # la capa antes que sus campos: la lista de campos es la de la capa elegida
            value = saved.get(prop)
            if value is None or given(prop):
                continue
            offered: set[str] | None
            if prop == "layer":
                offered = {item[0] for item in layer_items(self, None)}
            elif prop == "enclosure":
                offered = {item[0] for item in enclosure_items(self, None)}
            elif prop in _FIELD_KINDS:
                offered = {item[0] for item in _fields_of(prop)(self, None)}
            else:
                offered = None
            if offered is not None and value not in offered:
                continue
            try:
                setattr(self, prop, value)
            except (TypeError, ValueError, AttributeError):
                LOGGER.debug("No se recuerda el campo %s", prop, exc_info=True)
                continue
            recalled.add(prop)
        if saved.get("show_advanced") and not given("show_advanced"):
            self.show_advanced = True
        self._recalled = frozenset(recalled)

    def _propose(self, project: Any) -> None:
        """Lo que propone el diálogo si quien lo lanza no lo dio (UI-03): un nombre que no repite el de otra partición («Fases 1»…), la primera capa, sus campos si los tiene con el nombre
        de siempre («nombre», «orden», «papel», «cuenta», «resto») y el recinto por defecto. Ninguna cifra minera se propone: las reglas quedan vacías."""
        def given(prop: str) -> bool:
            return prop in self._recalled or bool(self.properties.is_property_set(prop))  # lo recordado (T62) cuenta como dado

        if self.MODE != "check" and not self.name.strip():
            from ...reserves.phases_store import next_phases_code  # al usarlo: habilitar no carga el cálculo

            version = scene_versions.active_version()
            number = int(next_phases_code(project, version).rsplit("_", 1)[-1]) if version else 1
            self.name = f"{_t('Phases' if self.MODE == 'rules' else 'Repaired phases')} {number}"
        offered = [item[0] for item in layer_items(self, None) if item[0] != NONE]
        if offered and not given("layer"):
            self.layer = offered[0]
        for prop, names in _PROPOSED.items():
            if given(prop):
                continue
            fields = {item[0].lower(): item[0] for item in _fields_of(prop)(self, None) if item[0] != NONE}
            found = next((fields[name] for name in names if name in fields), None)
            if found is not None:
                setattr(self, prop, found)
        if not given("enclosure") or not self.enclosure:
            self.enclosure = LIMITS

    def _confirmation(self, context: Any) -> set[str]:
        """La ventana de crear el cálculo abierto: su resumen y el botón que dice qué hace (:func:`confirm_text`); «Cancelar» y cerrarla lo sueltan."""
        held = calculation()
        if held is None:
            self.report({"ERROR"}, tr("There is no open calculation: compute first"))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=held.title, confirm_text=confirm_text(held))

    def draw(self, context: Any) -> None:
        """Arriba el nombre; la capa con sus campos; el recinto; las reglas con su tipo —las avanzadas, plegadas— y «Vista previa». En la ventana de crear, el resumen."""
        layout = self.layout
        if self.confirm:
            plan_panels.draw_summary(layout, DIALOG_WIDTH)
            return
        layout.use_property_split = True
        if self.MODE != "check":
            layout.prop(self, "name", text=tr("Name"), translate=False)
        box = layout.box()
        box.prop(self, "layer", text=_t(self.LAYER_LABEL), translate=False)
        box.prop(self, "name_field", text=tr("Name field"), translate=False)
        for prop, text in (("order_field", "Priority field"), ("role_field", "Role field"), ("counts_field", "Counts field"), ("rest_field", "Rest field"), ("area_field", "Area field")):
            if prop in self.FIELDS:
                box.prop(self, prop, text=_t(text), translate=False)
        layout.box().prop(self, "enclosure", text=tr("Enclosure"), translate=False)
        self._draw_rules(layout)
        self._draw_preview_button(layout)

    def _advanced_shown(self) -> bool:
        """Si el diálogo enseña lo avanzado: lo pidió quien lo abrió o ya hay algo escrito (no se esconde lo escrito)."""
        return bool(self.show_advanced or any(str(getattr(self, prop)).strip() for prop, param, _label in RULES if param in self.ADVANCED_RULES))

    def _draw_rules(self, layout: Any) -> None:
        """Las reglas con su tipo **una vez** (UI-03, UI-09) en una sección «Reglas»; lo avanzado, plegado (UI-02); al comprobar, el umbral de informe (con su tipo y dónde se cambia)."""
        box = layout.box()
        main = [(prop, param, label) for prop, param, label in RULES if param in self.MAIN_RULES]
        extra = [(prop, param, label) for prop, param, label in RULES if param in self.ADVANCED_RULES]
        if self.MODE == "check":
            if _CHOICES.threshold:
                plan_panels.draw_text(box, _CHOICES.threshold, DIALOG_WIDTH)
        else:
            box.label(text=tr("Rules"), translate=False)
        for prop, _param, label in main:
            box.prop(self, prop, text=_t(label), translate=False)
        if main:
            plan_panels.draw_text(box, _kind_text(main[0][1]), DIALOG_WIDTH)  # las de la sección son del mismo tipo: se dice una vez
        if not extra:
            return
        shown = self._advanced_shown()
        box.row().prop(self, "show_advanced", text=tr("Advanced rules"), icon="TRIA_DOWN" if shown else "TRIA_RIGHT", emboss=False, translate=False)
        if not shown:
            return
        for prop, _param, label in extra:
            box.prop(self, prop, text=_t(label), translate=False)
        if not main:
            plan_panels.draw_text(box, _kind_text(extra[0][1]), DIALOG_WIDTH)
        if any(param == STEP for _prop, param, _label in extra):
            plan_panels.draw_text(box, _kind_text(STEP), DIALOG_WIDTH)

    def _draw_preview_button(self, layout: Any) -> None:
        """«Vista previa»: la misma orden con ``preview`` y todo lo pedido en el diálogo (UI-12: ver antes de comprometer), que se ejecuta sin abrir otro diálogo."""
        row = layout.row()
        row.operator_context = "EXEC_DEFAULT"
        shown = row.operator(self.COMMAND, text=tr("Preview"), icon="HIDE_OFF")
        for prop in DIALOG_FIELDS:
            try:
                setattr(shown, prop, getattr(self, prop))
            except (TypeError, ValueError, AttributeError):
                LOGGER.debug("El campo %s no pasa a la vista previa", prop, exc_info=True)
        shown.preview = True

    # --- Lo pedido ---------------------------------------------------------------------------------

    def _typed_rules(self) -> dict[str, float]:
        """Las reglas escritas en el diálogo (coma o punto decimal), en m o m²: nombre de la regla → valor. Una vacía no entra. :class:`ProfileFormError` si no es un número o está fuera de su
        rango (la dilatación y la extensión, ≥ 0; las demás, > 0)."""
        found: dict[str, float] = {}
        for prop, param, label in RULES:
            if param not in (*self.MAIN_RULES, *self.ADVANCED_RULES):
                continue
            number = typed_number(str(getattr(self, prop)), _t(label), thousands=param == "min_area_m2")  # m²: admite «1.000» (T53)
            if number is None:
                continue
            nonnegative = param in ("dilation_m", "extension_m")
            if number < 0.0 if nonnegative else number <= 0.0:
                raise PhasesFormError(tr("«{value}» is out of range (field «{field}»): {limit}", value=str(getattr(self, prop)).strip(), field=_t(label),
                                         limit=tr("it must be zero or more") if nonnegative else tr("it must be more than zero")))
            found[param] = number
        return found

    def _request(self) -> tuple[Any, dict[str, float]]:
        """Lo pedido en el diálogo como la ``PhasesRequest`` y las reglas escritas (RF-022-01), comprobado sin escribir ni calcular nada. :class:`PhasesFormError` si falta algo que el diálogo
        necesita (el nombre, la capa o el campo del nombre) o una regla no vale."""
        from ...reserves.phases_store import PhasesRequest, next_phases_code  # al usarlo: habilitar no carga el cálculo

        if self.MODE != "check" and not self.name.strip():
            raise PhasesFormError(tr("Write the name of the phases"))
        if self.layer in ("", NONE):
            raise PhasesFormError(tr("Choose the layer: there is none in the project"))
        if self.name_field in ("", NONE):
            raise PhasesFormError(tr("Choose the field of the name of each phase"))

        def chosen(prop: str) -> str | None:
            value = str(getattr(self, prop, NONE))
            return None if value in ("", NONE) else value

        typed = self._typed_rules()
        code = CHECK_CODE if self.MODE == "check" else next_phases_code(SESSION.project, scene_versions.active_version() or "")
        enclosure = None if self.enclosure in ("", LIMITS) else self.enclosure
        if self.MODE == "rules":
            request = PhasesRequest(code, self.layer, self.name_field, order_field=chosen("order_field"), role_field=chosen("role_field"), counts_field=chosen("counts_field"),
                                    rest_field=chosen("rest_field"), enclosure_layer=enclosure, mode="rules")
        else:
            request = PhasesRequest(code, self.layer, self.name_field, area_field=chosen("area_field") if self.MODE == "check" else None, enclosure_layer=enclosure, mode=self.MODE)
        return request, typed

    def _values(self) -> dict[str, Any]:
        """Lo del diálogo que pasa a «Reparar fases…» desde la comprobación (la capa, su campo del nombre y el recinto)."""
        return {"layer": self.layer, "name_field": self.name_field, "enclosure": self.enclosure}

    def _refused(self) -> str | None:
        """Por qué no se puede pedir ahora (la versión activa, el estado), o ``None``; sin versión activa, desde la interfaz, abre la ventana que pide una."""
        return self._version_refusal() or reason_of(self.COMMAND) or None

    # --- Calcular -----------------------------------------------------------------------------------

    def execute(self, context: Any) -> set[str]:
        """Con ``confirm``, crea el cálculo abierto (:meth:`_create`). Con ``preview``, activa la vista previa (:meth:`_show_preview`). Si no, comprueba lo pedido (sin escribir nada si falta
        algo), pasa por la puerta de la 008 y calcula por pasos **sin registrar nada** (RF-022-29): desde la interfaz, en el modal con el avance y Esc; desde un guion, de una vez. Al terminar
        deja el cálculo abierto con su resumen y pide la ventana de crear."""
        if self.confirm:
            return self._create(context)
        refusal = self._refused()
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        self._remember()  # lo tecleado, para volver a ofrecerlo si se cancela (T62, M-3), también si lo pedido no vale
        if self.preview:
            return self._show_preview()
        project = SESSION.project
        version = scene_versions.active_version()
        try:
            request, typed = self._request()
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, self._error_text(exc))
            return {"CANCELLED"}
        if self.MODE != "check":
            ready = ensure_ready(self.provenance_op_type, [], report=self.report, dialog=self.provenance_dialog, version=version)
            if ready is None:
                return {"CANCELLED"}
        discard_calculation()
        self._name, self._project, self._request_values = self.name.strip(), project, self._values()
        steps = self._calculate_steps(project, request, version, typed)
        if self.in_steps and getattr(context, "window", None) is not None:
            self._start(context, steps)
            return {"RUNNING_MODAL"}
        self.report_log = []
        found = _drained(self, steps)
        if found is None:
            return {"CANCELLED"}
        return self._finished(context, found)

    def _calculate_steps(self, project: Any, request: Any, version: str | None, typed: dict[str, float]) -> Iterator[Progress]:
        """Los pasos de preparar (leer, rechazar) y calcular, de ≤ ``STEP_BUDGET_S`` cada uno; el último lleva la ``PhasesCalculation``. **Nada se escribe** (UI-18)."""
        from ...reserves import phases_store as store  # al usarlo: habilitar no carga el cálculo

        work = store.prepare_phases_units(project, request, version=version, typed=typed)
        index = 0
        while True:
            try:
                next(work)
            except StopIteration as stop:
                prepared = stop.value
                break
            index += 1
            yield Progress("phases_prepare", index, 100, "")
        cost = cost_text(prepared)
        if cost is not None:
            self._report({"INFO"}, cost)  # el coste, antes de calcular (UI-24)
        yield from store.calculate_steps(prepared, budget_s=self.STEP_BUDGET_S)

    def _show_preview(self) -> set[str]:
        """«Vista previa» (UI-12): comprueba lo pedido como al calcular (sin escribir ni calcular), **sin exigir las reglas** (se ven las marcas antes de darlas) y activa la vista previa de las
        fases (``bl.draw.plan``); la que hubiera activa se cambia por la nueva. Se quita al cancelar, con Esc, al crear y al conmutar a la interfaz de Blender."""
        project = SESSION.project
        try:
            request, typed = self._request()
            from ...reserves import phases_store as store  # al usarlo: habilitar no carga el cálculo

            prepared = store.prepare_phases(project, request, version=scene_versions.active_version(), typed=typed, require_rules=False)
            from ..draw import plan as preview  # al usarlo: nada pesado al registrar

            preview.enable(preview.PlanAsk(phases=prepared, name=self.name.strip()))
        except (RuntimeError, GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, tr("The preview of the phases could not be shown: {detail}", detail=self._error_text(exc)))
            return {"CANCELLED"}
        self.report({"INFO"}, tr("Showing the preview of the phases"))
        return {"FINISHED"}

    def _finished(self, context: Any, found: Any) -> set[str]:
        """Deja el cálculo abierto (en memoria) con su resumen, lo dice en el informe **entero**, le da lo calculado a la vista previa si está activa y, desde la interfaz, pide la ventana de
        crear. Devuelve cómo acaba la orden."""
        prepared = found.prepared
        version = scene_versions.active()
        version_code = "" if version is None else version.code
        layer = _layer_name(self.layer)
        from ...reserves import plan_names  # al usarlo: habilitar no lo carga

        name = self._name or plan_names.partition_fallback(prepared.code)  # nunca el código (UI-08; T57)
        title = {"rules": tr("Phases «{name}» in {version}", name=name, version=version_code), "repair": tr("Repair «{name}» in {version}", name=name, version=version_code),
                 "check": tr("Check of «{layer}»", layer=layer)}[self.MODE]
        hold_calculation(_Held(found, self.MODE, name, prepared.code, version_code, title, self._project, self._request_values))
        plan_panels.show(title, plan_panels.phases_summary(found, version=version_code, layer=layer), len(found.findings))
        for line in plan_panels.phases_summary(found, version=version_code, layer=layer, all_lines=True):
            self._report({"WARNING" if line.alert else "INFO"}, line.text)
        loaded = _preview_loaded()
        if loaded is not None and loaded.enabled() and loaded.ask() is not None and loaded.ask().kind == "phases":
            loaded.replace(loaded.PlanAsk(phases=prepared, calculation=found, name=self._name))
        if self.in_steps and getattr(context, "window", None) is not None:
            _ask_confirmation(context, self.COMMAND)
        return {"FINISHED"}

    # --- Crear ---------------------------------------------------------------------------------------

    def _create(self, context: Any) -> set[str]:
        """«Crear fases» (RF-022-01, RF-022-05): registra la partición —las tres capas, las cifras y las reglas, en una transacción— con ``create_phases_steps``: desde la interfaz, **por pasos** con
        el avance y Esc; desde un guion, de una vez. **No creable** (hallazgos), el rechazo dice cuántos y no escribe nada. En la comprobación no se crea nada: abre la reparación con la misma capa
        y recinto (si hay algo que reparar) y suelta el cálculo."""
        held = calculation()
        if held is None:
            self.report({"ERROR"}, tr("There is no open calculation: compute first"))
            return {"CANCELLED"}
        if held.mode == "check":
            return self._hand_over(context, held)
        found = held.calculation.findings
        if not held.calculation.creatable:
            self.report({"ERROR"}, tr("The partition cannot be created: {count} findings must be fixed first; nothing has been written",
                                      count=sum(1 for item in found if item.blocking) or len(found)))
            discard_calculation()
            _preview_off()
            return {"CANCELLED"}
        from ...reserves import phases_store as store  # al usarlo: habilitar no carga el cálculo

        try:
            steps = store.create_phases_steps(SESSION.project, held.calculation, name=held.name)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            discard_calculation()
            self.report({"ERROR"}, self._error_text(exc))
            return {"CANCELLED"}
        self._project, self._name, self._creating = SESSION.project, held.name, True
        if self.in_steps and getattr(context, "window", None) is not None:
            self._start(context, steps)
            return {"RUNNING_MODAL"}
        self.report_log = []
        created = _drained(self, steps)
        self._creating = False
        if created is None:
            discard_calculation()
            return {"CANCELLED"}
        self._registered(created)
        return {"FINISHED"}

    def _hand_over(self, context: Any, held: _Held) -> set[str]:
        """De la comprobación a la reparación: abre «Reparar fases…» con la misma capa, campo del nombre y recinto si hay algo que reparar; suelta el cálculo (nada escrito)."""
        values = dict(held.values)
        repairable = any(item.code in REPAIRABLE for item in held.calculation.findings)
        discard_calculation()
        _preview_off()
        blocked = _edit_reason() if repairable else ""
        if blocked:  # comprobar vale en solo lectura y con la versión no editable; reparar escribe una partición: no se abre y se dice por qué (T56, UI-13)
            self._report({"INFO"}, blocked)
        elif repairable and self.in_steps:
            _invoke_later(REPAIR, getattr(context, "window", None) or _first_window(), **values)
        return {"FINISHED"}

    def _registered(self, created: Any) -> None:
        """Lo que hace la orden en cuanto la partición está **registrada**: Ctrl+Z no la deshace (se anota), pone al día los indicadores de la procedencia, vacía el resumen y la vista previa
        (las fases ya existen) y lo dice."""
        undo_watch.record(UndoKind.OPERATION, res_provenance.PHASES)
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        discard_calculation()
        _preview_off()
        _LAST.pop(self.COMMAND, None)  # la partición está hecha: el siguiente diálogo empieza de la propuesta (T62, M-3)
        forget_partitions()  # hay una partición nueva: las listas de los vértices y de la cubicación la ofrecen
        version = scene_versions.active()
        self._report({"INFO"}, tr("Phases «{name}» created in {version}: {count} phases, {area}", name=created.name, version="" if version is None else version.code,
                                  count=len(created.calculation.phases), area=plan_panels.quantity(created.calculation.area_m2, "m2")))
        # Crear escribe, no carga (UI-18): la vista queda como estaba y la persona no sabe que hay que cargarlas (H3-5; sin ventana ni insistencia, UI-23: una línea del informe)
        self._report({"INFO"}, tr("The phases are not in the 3D view yet: load them in {path}", path=_where(LOAD_INTO_VIEW)))

    # --- En pasos (_StepsModal) --------------------------------------------------------------------

    def _status_text(self, step: Progress) -> str:
        """El avance en la barra de estado: «Calculando las fases… 40 % · Esc: cancelar» o «Guardando las fases… 50 % · Esc: cancelar»."""
        percent = max(0, min(100, int(100 * step.done / step.total))) if step.total else 0
        if self._creating:
            return tr("Saving the phases… {percent} % · Esc: cancel", percent=percent)
        return tr("Calculating the phases… {percent} % · Esc: cancel", percent=percent)

    def _cancelled_text(self) -> str:
        if self._creating:
            return tr("Creation cancelled: the phases have not been created and the calculation has been discarded; nothing has been left half-done")
        return tr("Calculation cancelled: nothing has been left half-done")

    def _error_text(self, exc: BaseException) -> str:
        """El texto de un error para la persona: una regla sin valor dice **el campo del diálogo** y dónde escribirla (UI-08, UI-09: nunca la clave del parámetro); lo demás, el de siempre y **sin la clave
        de ninguna regla** (T54, A-8: «Reparar fases…» lanzada desde un guion, sin diálogo, la veía en «la regla cambió entre calcular y crear»)."""
        if isinstance(exc, ResError) and exc.code == "res.phase_param_missing":
            return tr("Write the rule «{field}»: it has no default value (it is under «Rules» of the dialog)", field=_label_of(str(exc.field)))
        if isinstance(exc, ResError) and exc.code in RULE_CONFLICTS:  # lo escrito choca con lo guardado: con el rótulo del campo del diálogo, no la clave del parámetro (UI-08), en el idioma de Geoblender
            return render(exc.code, language=i18n.language(), **{**exc.values, "value": _label_of(str(exc.field))})
        return rule_labels(error_text(exc))

    def _result(self, context: Any, step: Progress) -> set[str] | None:
        """Con el proyecto cerrado se para sin dejar nada y lo dice; con el cálculo hecho, lo deja abierto (:meth:`_finished`); con lo creado, lo registra (:meth:`_registered`)."""
        if project_session.current() is not getattr(self, "_project", None):
            return self._fail(context, tr("The project was closed while the phases «{name}» were being calculated: nothing has been left half-done", name=getattr(self, "_name", "")))
        if step.result is None:
            return None
        self._done(context)
        if self._creating:
            self._creating = False
            self._registered(step.result)
            return {"FINISHED"}
        return self._finished(context, step.result)

    def _after_stop(self, context: Any) -> None:
        """Tras fallar: el cálculo abierto se suelta (``create_phases_steps`` no dejó nada)."""
        self._creating = False
        discard_calculation()

    def _stop(self, context: Any, *, after: bool = True) -> set[str]:
        """Esc (o desactivar Geoblender) a mitad del cálculo o de crear: los pasos se cierran como siempre (no queda nada) y se quitan el cálculo, el resumen y la vista previa (UI-16)."""
        stopped = _StepsModal._stop(self, context, after=after)  # type: ignore[arg-type]
        self._creating = False
        discard_calculation()
        _preview_off()
        return stopped

    def cancel(self, context: Any) -> None:
        """Lo que Blender llama al cancelar: un modal en curso cierra sus pasos (como Esc); la ventana de crear cerrada sin crear suelta el cálculo y quita la vista previa; el diálogo del
        cálculo cerrado, también la vista previa (UI-16)."""
        if getattr(self, "_steps", None) is not None:
            _StepsModal.cancel(self, context)  # type: ignore[arg-type]
            return
        if self.confirm:
            discard_calculation()
        _preview_off()
        clear_notices()

    def modal(self, context: Any, event: Any) -> set[str]:
        try:
            return _StepsModal.modal(self, context, event)  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001 - los pasos cerrados no dejan nada a medias
            LOGGER.error("«%s» se ha parado", self.COMMAND, exc_info=exc)
            return self._fail(context, self._error_text(exc))


class GEOBLENDER_OT_res_define_phases(_PhasesCommand, ProvenanceAwareOperator, _StepsModal, bpy.types.Operator):
    """Partition of the perimeter into phases without gaps or overlaps"""

    bl_idname = DEFINE
    bl_label = "Define phases…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = res_provenance.PHASES
    COMMAND = DEFINE
    MODE = "rules"
    MAIN_RULES = ("dilation_m", "extension_m", "min_width_m", "min_area_m2")
    ADVANCED_RULES = ("simplify_m", STEP)
    execute = _PhasesCommand.execute
    modal = _PhasesCommand.modal


class GEOBLENDER_OT_res_check_phases(_PhasesCommand, ProvenanceAwareOperator, _StepsModal, bpy.types.Operator):
    """Check a layer of drawn phases for gaps, overlaps, slivers and areas, without writing anything"""

    bl_idname = CHECK
    bl_label = "Check phases…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = ""
    COMMAND = CHECK
    MODE = "check"
    POLYGONS_ONLY = True
    LAYER_LABEL = "Layer of drawn phases"
    CONFIRM = "Check the layer"
    MAIN_RULES = ()
    ADVANCED_RULES = ("min_width_m", "min_area_m2")
    FIELDS = ("area_field",)
    execute = _PhasesCommand.execute
    modal = _PhasesCommand.modal


class GEOBLENDER_OT_res_repair_phases(_PhasesCommand, ProvenanceAwareOperator, _StepsModal, bpy.types.Operator):
    """Repair a checked layer of phases into a new partition: gaps and overlaps are settled with the rules of the version"""

    bl_idname = REPAIR
    bl_label = "Repair phases…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = res_provenance.PHASES
    COMMAND = REPAIR
    MODE = "repair"
    POLYGONS_ONLY = True
    LAYER_LABEL = "Layer of drawn phases"
    MAIN_RULES = ("dilation_m", "extension_m", "min_width_m", "min_area_m2")
    ADVANCED_RULES = (STEP,)
    FIELDS = ()
    execute = _PhasesCommand.execute
    modal = _PhasesCommand.modal


# --- T41 · Los vértices replanteables y la cubicación por fase -----------------------------------------------------------------------

BREAKDOWN = "geoblender.res_compute_volume_breakdown"
"""«Por unidad, fase y banco…» de la 011: lo que abre «Cubicar por fase y banco»."""
CSV_FILTER = "*.csv"
DEFAULT_DECIMALS = 2
"""Los decimales de X, Y, el área y el perímetro del CSV (D-10: el centímetro); es el valor del campo al abrir el diálogo."""
_PARTITION_ABOUT = "Partition into phases of the active version"


@dataclass(eq=False)
class _Partitions:
    """Las particiones de la versión activa para la lista del diálogo (lista viva del módulo: Blender no copia lo que devuelve un ``items``) y de qué proyecto, versión e idioma son."""

    key: tuple[int, str, str] | None = None
    found: tuple[plan_state.PartitionInfo, ...] = ()
    items: list[tuple[str, str, str]] = field(default_factory=list)


_PARTITIONS = _Partitions()


@dataclass(eq=False)
class _VertexView:
    """La tabla que enseña el diálogo de los vértices, leída de lo guardado (una vez por partición y decimales: dibujar no lee el proyecto)."""

    key: tuple[int, str, str, int] | None = None
    lines: tuple[plan_panels.SummaryLine, ...] = ()


_VIEW = _VertexView()


def forget_partitions() -> None:
    """Olvida las particiones y la tabla leídas (otro proyecto, otra versión, una partición nueva): la siguiente vez se leen de nuevo."""
    _PARTITIONS.key = None
    _VIEW.key = None


def refresh_partitions() -> tuple[plan_state.PartitionInfo, ...]:
    """Lee del proyecto de la sesión las particiones de la versión activa (:func:`reserves.plan_state.partitions`, por código: la última, al final) y deja la lista del diálogo; sin proyecto o sin
    versión, ninguna. Una lectura que falla (una base bloqueada un instante) deja la lista vacía: lo dirá la orden al lanzarse."""
    project = SESSION.project
    version = scene_versions.active_version() or ""
    _PARTITIONS.key = (id(project), version, language())
    found: tuple[plan_state.PartitionInfo, ...] = ()
    if project is not None and version:
        try:
            with project.read() as conn:
                found = plan_state.partitions(conn, version)
        except (GeoblenderError, sqlite3.Error, OSError):
            LOGGER.warning("No se pudieron leer las particiones de la versión activa", exc_info=True)
    _PARTITIONS.found = found
    about = _t(_PARTITION_ABOUT)
    _PARTITIONS.items = [(item.dataset, item.name, about) for item in found] or [(NONE, NOT_SHOWN, tr("No phases in this version: {path}", path=_where(DEFINE)))]
    return found


def _partitions() -> tuple[plan_state.PartitionInfo, ...]:
    """Las particiones de la versión activa (leídas si no son las del proyecto, la versión y el idioma de ahora)."""
    if _PARTITIONS.key != (id(SESSION.project), scene_versions.active_version() or "", language()):
        refresh_partitions()
    return _PARTITIONS.found


def partition_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """La lista de particiones del diálogo de los vértices (UI-04): las de la versión activa, cada una con el nombre que le dio la persona (no su clave)."""
    _partitions()
    return _PARTITIONS.items


def _active_partition(context: Any, found: Sequence[plan_state.PartitionInfo]) -> str | None:
    """La partición del objeto ``PHASE`` activo de la vista (el menú «Fase ▾», T37): el nombre de su dato, o ``None`` si el activo no es una fase de una de ``found``."""
    obj = getattr(context, "active_object", None)
    marks = getattr(obj, OBJECT_PROPERTY, None) if obj is not None else None
    if marks is None or getattr(marks, "kind", "") != "PHASE":
        return None
    uid = str(getattr(marks, "dataset_uid", ""))
    return next((item.dataset for item in found if item.uid == uid), None)


def _proposed_partition(context: Any, found: Sequence[plan_state.PartitionInfo]) -> str:
    """La partición que propone una orden: la del objeto ``PHASE`` activo o, si no, **la última** de la versión (UI-03)."""
    return _active_partition(context, found) or found[-1].dataset


def _decimals_of(text: str) -> int:
    """Los decimales tecleados: un entero de 0 a ``MAX_DECIMALS`` (se admiten «2», «2,0» y «2.0»). :class:`PhasesFormError` con el campo y el valor si no lo es (UI-09)."""
    from ...reserves.phases_layer import MAX_DECIMALS  # al usarlo: habilitar no carga las tablas

    typed = text.strip().replace(" ", "").replace(" ", "").replace(" ", "")
    try:
        number = float(typed.replace(",", "."))
    except ValueError:
        number = math.nan
    if not (math.isfinite(number) and number.is_integer() and 0 <= number <= MAX_DECIMALS):
        raise PhasesFormError(tr("«{value}» is out of range (field «{field}»): {limit}", value=text.strip(), field=tr("Decimals"),
                                 limit=tr("it must be a whole number from 0 to {maximum}", maximum=MAX_DECIMALS)))
    return int(number)


def vertices_lines(partition: str, decimals: int) -> tuple[plan_panels.SummaryLine, ...]:
    """La tabla de la partición ``partition`` (el nombre de su dato) a ``decimals`` decimales, **leída de lo guardado** (``res_phs_``: la geometría y, de ella, el área, el perímetro y los vértices
    numerados; nada se recalcula) y armada por ``bl.ui.plan_panels``; guardada hasta que cambia el proyecto, la versión, el idioma, la partición o los decimales. Si no se puede leer, una línea
    de aviso con por qué (UI-09)."""
    found = _partitions()
    project = SESSION.project
    key = (id(project), scene_versions.active_version() or "", f"{language()}:{partition}", decimals)
    if _VIEW.key == key:
        return _VIEW.lines
    info = next((item for item in found if item.dataset == partition), None)
    if info is None or project is None:
        return (plan_panels.SummaryLine(tr("There is no partition to show: {reason}", reason=reason_of(VERTICES) or _t(_PARTITION_ABOUT)), True),)
    from ...reserves import phases_layer  # al usarlo: habilitar no carga las tablas

    try:
        with project.read() as conn:
            read = phases_layer.read_partition(conn, info.locator)
        version = scene_versions.active()
        lines = plan_panels.vertices_summary(info.name, "" if version is None else version.code, phases_layer.phase_records(read), phases_layer.vertex_records(read), decimals)
    except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
        return (plan_panels.SummaryLine(error_text(exc), True),)
    _VIEW.key, _VIEW.lines = key, lines
    return lines


class GEOBLENDER_OT_res_report_phase_vertices(_Stateful, bpy.types.Operator):
    """Stake-out vertices of each phase of a partition, numbered, as a table and a CSV for Excel (it writes nothing in the project)"""

    bl_idname = VERTICES
    bl_label = "Stake-out vertices of the phases…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    COMMAND = VERTICES

    partition: EnumProperty(  # type: ignore[valid-type]
        name="Partition", description="Partition into phases of the active version whose vertices are exported", items=partition_items, options=_FIELD)
    decimals: StringProperty(  # type: ignore[valid-type]
        name="Decimals", description="Decimals of X, Y, the area and the perimeter in the CSV (2: the centimetre); the data of the project are not rounded", default=str(DEFAULT_DECIMALS),
        options=_FIELD)
    filepath: StringProperty(  # type: ignore[valid-type]
        name="File", description="CSV file to write (never over an input of the project)", subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default=CSV_FILTER, options={"HIDDEN"})  # type: ignore[valid-type]
    check_existing: BoolProperty(default=True, options={"HIDDEN", "SKIP_SAVE"})  # type: ignore[valid-type]
    overwrite: BoolProperty(  # type: ignore[valid-type]
        name="Replace", description="Replace the file if it already exists", options=_FIELD)
    # La confirmación de sustituir el fichero (D-29) y si se lanzó desde la interfaz (entonces, sobre uno que ya existe, se pregunta): los pone invoke.
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    interactive: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    # --- El diálogo -------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Con ``confirm``, la ventana de sustituir el fichero que ya existe. Si no, con motivo para no poder (sin partición…), lo dice y no abre nada; si puede, el diálogo: la partición (la del
        objeto ``PHASE`` activo o la última), los decimales (2) y el destino (``exports/`` del proyecto o, en solo lectura, la carpeta personal) y, debajo, la tabla; Intro exporta."""
        self.interactive = getattr(context, "window", None) is not None
        if self.confirm:
            self.overwrite = True
            return context.window_manager.invoke_confirm(self, event, title=tr("Replace the file"), message=tr("«{file}» already exists: replace it?", file=Path(self.filepath).name),
                                                         confirm_text=tr("Replace"), translate=False)
        blocked = reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        forget_partitions()
        found = refresh_partitions()
        if not found:  # una partición que acaba de desaparecer: el motivo de siempre
            self.report({"ERROR"}, tr("No phases in this version: {path}", path=_where(DEFINE)))
            return {"CANCELLED"}
        given = self.properties.is_property_set
        if not given("partition") or not self.partition or self.partition == NONE:
            self.partition = _proposed_partition(context, found)
        if not given("decimals") or not self.decimals.strip():
            self.decimals = str(DEFAULT_DECIMALS)
        if not self.filepath:
            info = next((item for item in found if item.dataset == self.partition), found[-1])
            project = SESSION.project
            version = scene_versions.active()
            folder = Path(project.root, gis_provenance.EXPORTS_FOLDER) if project.writable else Path.home()
            self.filepath = str(folder / f"vertices_{info.code}_{'' if version is None else version.code}.csv")
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label),
                                                          confirm_text=tr("Export vertices to CSV"))

    def draw(self, context: Any) -> None:
        """La partición, los decimales y el destino (con su selector de fichero) y, debajo, la tabla de lo guardado de la partición elegida a esos decimales (UI-12: se ve antes de exportar)."""
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "partition", text=tr("Partition"), translate=False)
        layout.prop(self, "decimals", text=tr("Decimals"), translate=False)
        layout.prop(self, "filepath", text=tr("File"), translate=False)
        try:
            places = _decimals_of(self.decimals)
        except PhasesFormError as exc:
            plan_panels.draw_text(layout, str(exc), DIALOG_WIDTH, alert=True)
            places = DEFAULT_DECIMALS
        plan_panels.draw_lines(layout.box(), vertices_lines(str(self.partition), places), DIALOG_WIDTH)

    # --- Exportar ---------------------------------------------------------------------------------

    def execute(self, context: Any) -> set[str]:
        """Escribe el CSV de la partición elegida (de lo guardado: ``reserves.phases_layer.write_vertex_csv``) a los decimales pedidos, con su cabecera, de una vez; **no escribe nada en el proyecto**
        (D-29). El destino se comprueba antes: nunca sobre una entrada del proyecto ni, dentro de él, fuera de ``exports/``; sobre un fichero que existe, solo con «Sustituir» (desde la interfaz, se
        pregunta)."""
        blocked = reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project = SESSION.project
        shown = self.filepath.strip()
        try:
            places = _decimals_of(self.decimals)
            if not shown:
                raise PhasesFormError(tr("Choose the file to export to"))
            found = refresh_partitions()
            chosen = self.partition if self.partition not in ("", NONE) else found[-1].dataset
            info = next((item for item in found if item.dataset == chosen), None)
            if info is None:
                raise PhasesFormError(tr("The partition «{name}» is not in the active version", name=chosen))
            from ...reserves import phases_layer  # al usarlo: habilitar no carga las tablas

            with project.read() as conn:
                partition = phases_layer.read_partition(conn, info.locator)
            version = scene_versions.active()
            header = phases_layer.vertex_csv_header(project=project.name, version="" if version is None else version.code, partition=info.name, code=info.code,
                                                    crs=f"EPSG:{project.record.crs_epsg}", decimals=places)
            target = phases_layer.write_vertex_csv(partition, Path(bpy.path.abspath(shown)), project=project, read_only=read_only_dirs(), overwrite=bool(self.overwrite), decimals=places,
                                                   header=header)
        except GisError as exc:
            window = getattr(context, "window", None) or _first_window()
            if exc.code == "gis.export_target_exists" and self.interactive and window is not None:
                self.report({"WARNING"}, error_text(exc))
                _invoke_later(self.COMMAND, window, confirm=True, partition=self.partition, decimals=self.decimals, filepath=shown)
            else:
                self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, tr("Vertices of «{name}» exported to «{file}»", name=info.name, file=target.name))
        return {"FINISHED"}


def open_breakdown(**values: Any) -> set[str]:
    """Abre «Por unidad, fase y banco…» de la 011 (``geoblender.res_compute_volume_breakdown``) con ``values`` (la capa de dominios y su campo) puestos en su diálogo: la orden de la 011 hace lo
    demás (P-13: sin código de cálculo nuevo)."""
    try:
        return set(bpy.ops.geoblender.res_compute_volume_breakdown("INVOKE_DEFAULT", **values))
    except (RuntimeError, TypeError, AttributeError, ReferenceError):
        LOGGER.warning("No se pudo abrir «Por unidad, fase y banco…»", exc_info=True)
        return {"CANCELLED"}


class GEOBLENDER_OT_res_compute_phase_volumes(_Stateful, bpy.types.Operator):
    """Volume and tonnage of each phase by bench: opens «By unit, phase and bench…» with the last partition of the active version"""

    bl_idname = VOLUMES
    bl_label = "Volumes by phase and bench"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    COMMAND = VOLUMES

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Sin diálogo propio: abre «Por unidad, fase y banco…» con **la última partición** de la versión activa (o la del objeto ``PHASE`` activo) como capa de dominios y su campo de nombre de
        fase (``reserves.phases_layer.PHASE_COLUMNS``) como campo. Con motivo para no poder (solo lectura, versión no editable, sin partición), lo dice y no abre nada (RF-011-26, UI-13)."""
        blocked = reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        from ...reserves.phases_layer import PHASE_COLUMNS  # al usarlo: habilitar no carga las tablas

        forget_partitions()
        found = refresh_partitions()
        if not found:
            self.report({"ERROR"}, tr("No phases in this version: {path}", path=_where(DEFINE)))
            return {"CANCELLED"}
        try:
            # la lista de capas de dominios de la 011 se lee de nuevo: una partición creada después de la última vez que se abrió su diálogo no estaría y la capa no se podría poner
            res_panels.refresh_choices(SESSION.project, scene_versions.active_version())
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        return open_breakdown(domains_layer=_proposed_partition(context, found), domains_field=PHASE_COLUMNS[0].name)

    def execute(self, context: Any) -> set[str]:
        """Lo mismo que :meth:`invoke` (no tiene nada que preguntar): abre la cubicación de la 011 con la partición y su campo."""
        return self.invoke(context, None)


classes: tuple[type, ...] = (GEOBLENDER_OT_res_define_phases, GEOBLENDER_OT_res_check_phases, GEOBLENDER_OT_res_repair_phases, GEOBLENDER_OT_res_report_phase_vertices,
                             GEOBLENDER_OT_res_compute_phase_volumes)
"""Las clases reales de las órdenes: las tres de las fases (T40) y las de los vértices y la cubicación por fase (T41); las demás, hasta las T42 y T43, las cubren las provisionales."""


# --- Registro --------------------------------------------------------------------------------------------------------------------


def register() -> None:
    """Pone la comprobación de estado de cada orden de :data:`COMMANDS` que aún no tiene ninguna (idempotente; no pisa la de otro) y se apunta a los cambios de proyecto de la sesión
    (:func:`project_changed`: el cálculo abierto era del anterior)."""
    for idname, check in CHECKS.items():
        if commands.check_of(idname) is None:
            commands.register_check(idname, check)
    if project_changed not in project_session.listeners():
        project_session.add_listener(project_changed)
        _UNDO.append(lambda: project_session.remove_listener(project_changed))


def unregister() -> None:
    """Suelta el cálculo abierto, quita la vista previa si está activa (principio 8) y deshace lo que puso :func:`register`: las comprobaciones que puso (la que otro cambió después es suya) y
    la escucha de proyectos; idempotente."""
    discard_calculation()
    _preview_off()
    forget_typed()
    _CHOICES.project = None
    forget_partitions()
    while _UNDO:
        _UNDO.pop()()
    for idname, check in CHECKS.items():
        if commands.check_of(idname) is check:
            commands.unregister_check(idname)
