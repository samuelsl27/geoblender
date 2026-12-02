# SPDX-License-Identifier: GPL-3.0-or-later
"""Las órdenes de los destinos del estéril en Blender (spec 031, T28 y T29; HU-031-1, HU-031-2; RF-031-01, RF-031-02, RF-031-06, RF-031-22 y RF-031-23; plan 031 §5.3.3 y §5.5; HT-4; UI-01 a UI-04, UI-06 a UI-09, UI-12 a UI-16, UI-18, UI-19, UI-21 y UI-24).

**T28 · el catálogo y el menú.** Las cuatro órdenes de Restauración ▸ Rellenos y escombreras que son de ``des`` están en el catálogo (entrada 031, entregada) con su clase real:
«Gestor de rellenos…» (``des_edit_fills``; el panel, T30), «Escombrera por tongadas…» (``des_design_waste_dump``; **su diálogo, T29: aquí abajo**), «Estado de los destinos…» (``des_stage_dumps``; T31) y
«Cerrar al volumen del balance…» (``des_close_dump_to_balance``; T31). La quinta, «Balance de tierras…» (``res_compute_balance``), es de ``res`` y está en ``bl.ops.res_balance``, que usa
de aquí :class:`StatefulCommand` y el registro de las comprobaciones. «Relleno mínimo de un talud…» **sigue provisional** (S-2, H-17: no es de esta spec).

Lo que hay para todas es **cuándo se puede lanzar cada una y, si no, por qué** (RF-031-22, UI-13), con la misma mecánica que las órdenes de Diseño y de la cubicación (RF-013-33, RF-011-26): una
comprobación por orden (``bl.ui.commands.register_check``: la orden se dibuja desactivada en el menú, el menú contextual y el acceso rápido) que devuelve "" o el motivo, en el idioma de
Geoblender, y el ``poll`` de cada clase (``poll_message_set(motivo)``: el motivo se lee también al pasar el ratón por la orden desactivada). Las cinco **escriben** (crean un destino, cambian el
plan del balance, crean el balance o los estados, o cambian el cierre de un destino), así que piden el proyecto en escritura y la versión activa editable: sin proyecto, «Abra un proyecto»; en
solo lectura, «Proyecto en solo lectura: …»; con la activa SUPERADO o DESCARTADO, «V02 está en estado SUPERADO: cree una versión nueva a partir de ella». **Sin versión activa siguen activas**:
la orden que escribe en una versión la pide al lanzarse (RF-009-05), como las de Diseño. Que haya un balance o un destino que estados o cierres puedan leer lo dirá cada orden al abrirse (T31);
aquí no se lee el proyecto.

**T31 · «Estado de los destinos…» y «Cerrar al volumen del balance…».** «Estado de los destinos…» (:class:`GEOBLENDER_OT_des_stage_dumps`) pide el balance (de una lista con el nombre de su plan), el periodo o todos y el
destino o todos; **Calcular** corre ``design.dump_stage_store.stage_calculate_steps`` por pasos con Esc (RF-031-23) y **no registra nada** (UI-18: las rejillas esperan en temporales que descartar o cancelar
borra); **Crear estado** registra ``des.dump_stage`` con su tabla y la rejilla de cada estado, en una transacción, y, **después, en el mismo modal**, las capas de los destinos para QGIS (``des.dump_layer``, T50). «Cerrar al volumen del balance…» (:class:`GEOBLENDER_OT_des_close_dump_to_balance`) es **la decisión de
una persona** (S-4, ADR-0025 §5: un cálculo nunca cambia un parámetro): enseña el volumen que el balance coloca en el destino, **CALCULADO**, y pide quién decide y **el motivo** (obligatorio); cambia ``closing`` y
``target_volume_m3`` del destino (ADOPTADO, con su historial) en una transacción, deja obsoletos el destino y sus estados y **no** el balance (la curva de capacidad no cambia de contenido, RF-008-26, HT-9);
se niega con un balance obsoleto, con el destino que el balance llena hasta su capacidad, con aquel en el que no coloca nada que se pueda declarar (T49) y sin motivo.

**T30 · «Gestor de rellenos…»** (:class:`GEOBLENDER_OT_des_edit_fills`) no es un diálogo: lee los destinos, los planes del balance y el balance en la vista y abre/enfoca **el panel «Rellenos y escombreras»** de la barra
N (``bl.ui.dump_panels``; UI-01: dos tablas no caben en 1920 × 1001 a 1,5556) con los destinos de la versión activa y los periodos del plan del balance elegido, cada lista con «Añadir», «Editar…» y «Quitar». «Añadir» un
destino es «Escombrera por tongadas…»; «Quitar» un destino es **descartarlo** (``des_entity_discard``: dice lo que se apoya en él y pide el motivo, UI-20); «Editar…» (:class:`GEOBLENDER_OT_des_edit_dump`, interna) elige
qué valor del destino cambiar y abre el «Cambiar…» de la 008 de ese parámetro (UI-29: cada valor se declara en un solo sitio, con su tipo, su origen y su motivo). Los diálogos de los periodos son de
``bl.ops.res_balance``.

**T29 · «Escombrera por tongadas…»** (:class:`GEOBLENDER_OT_des_design_waste_dump`): calcula con ``design.steps.dump_run`` la operación ``des.dump`` de la versión activa y, al confirmar, la crea. Su diálogo pide el
nombre, el tipo (escombrera exterior o relleno de hueco), la capa de perímetros, el perfil de banco, la prioridad («1 se rellena primero»), la superficie de apoyo, el derrame y el cierre (la capacidad máxima, que es lo
reversible, o un volumen) y **pliega en «Avanzado»** el grupo de polígonos, la cota máxima, los topes de magnitud, la distancia mínima a la cresta, los sumideros y la métrica. Todo lo demás es del patrón de las demás
órdenes de entidades (``bl.ops.des``): «Calcular» deja el cálculo abierto con su resumen y **nada escrito** (RF-015-03, UI-18), con el coste en segundos dicho antes (UI-24) y el progreso por paso con Esc (RF-031-23);
«Crear destino» registra en una transacción (por pasos desde la interfaz) y encadena la capa de entidades (RF-031-20); Esc, Cancelar y cerrar el proyecto no dejan nada (UI-16). Un tope de magnitud superado
**no se crea sin la confirmación expresa y su motivo** (RF-031-06: el botón se llama «Confirmar y crear destino» y dice la cifra y el tope: UI-15, la única pregunta además de descartar). «Vista previa» (RF-031-21,
UI-12) enseña lo pedido antes de calcular y lo calculado después, sin escribir.

Los valores decimales, en ``StringProperty`` (regla 4: nada de float32); la prioridad, ``IntProperty``. El derrame, los topes y la distancia a la cresta **no tienen valor por defecto** (D-6, D-7, D-8): se dicen
HIPÓTESIS una vez; lo que se deja vacío lo resuelve el dominio o lo rechaza con su campo (RF-031-02).

Habilitar no importa el cálculo (RNF-001-03): este módulo solo importa lo ligero de ``bl``; la lectura del proyecto y el dominio van, con la orden, dentro de cada función.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import sys
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from ...core.errors import GeoblenderError
from ...core.i18n import tr
from ...core.project.model import Progress
from ...core.provenance.undo import UndoKind
from ...core.timeutil import format_utc
from ...design import provenance as design_provenance
from ..scene import project_session, undo_watch
from ..scene import versions as scene_versions
from ..ui import commands, des_panels, dump_panels, labels
from ..ui import provenance as ui_provenance
from ..ui.commands import catalog, command_idname, described
from ..ui.commands import text as command_text
from . import surface_proposal
from .core import _StepsModal
from .core_provenance import SESSION, ProvenanceAwareOperator, ensure_ready, open_version_dialog, version_required_text, write_unavailable
from .des import (
    DIALOG_WIDTH,
    TRANSLATION_CONTEXT,
    ComputeFormError,
    ProfileFormError,
    _ask_confirmation,
    _CalculateAndCreate,
    _ChainsEntityLayer,
    _CreatesInSteps,
    _drain,
    _FIELD,
    _HIDDEN,
    calculation,
    design_error_text,
    design_unavailable,
    discard_calculation,
    typed_number,
)

EDIT_FILLS = "geoblender.des_edit_fills"
DESIGN = "geoblender.des_design_waste_dump"
STAGE = "geoblender.des_stage_dumps"
CLOSE = "geoblender.des_close_dump_to_balance"
EDIT_DUMP = dump_panels.EDIT_DUMP
COMMANDS: tuple[str, ...] = (EDIT_FILLS, DESIGN, STAGE, CLOSE)
"""Las cuatro órdenes de ``des`` de la 031 (``bl_idname``), en el orden del menú. La quinta, ``res_compute_balance``, es de ``bl.ops.res_balance``."""


def edit_reason(_context: Any = None, _cmd: Any = None) -> str:
    """Por qué no se puede escribir en el proyecto y en la versión activa ahora (sin proyecto, solo lectura, versión no editable), o "" (RF-031-22, UI-13). Lee lo ya cargado de las versiones
    (``bl.scene.versions``): no lee el proyecto. Sin versión activa, "" (la orden la pide al lanzarse, RF-009-05)."""
    return design_unavailable() or ""


CHECKS: dict[str, commands.Check] = dict.fromkeys(COMMANDS, edit_reason)
"""La comprobación de «no aplicable ahora» de cada orden (``bl.ui.commands.register_check``): las cuatro escriben, así que es la misma."""


def reason_of(idname: str) -> str:
    """Por qué no se puede lanzar ahora la orden ``idname`` (de :data:`COMMANDS`), en el idioma de Geoblender, o "" si se puede: lo que dice su comprobación, para el ``poll`` y la descripción de su
    clase (``poll_message_set(motivo)``). ``KeyError`` si no es una orden de ``des`` de la 031."""
    return CHECKS[idname]()


def not_available_text(idname: str) -> str:
    """Lo que dice una orden de la 031 que aún no tiene su ventana (HT-4): su nombre tal cual lo dice el menú y que aún no está disponible, en el idioma de Geoblender y sin ninguna clave interna."""
    label = command_text(catalog().commands[command_idname(idname)].label)
    return tr("«{command}» is not available yet: its window arrives in a later update of Geoblender", command=label)


def register_checks(checks: Mapping[str, commands.Check]) -> None:
    """Pone la comprobación de cada orden de ``checks`` que aún no tiene ninguna (idempotente; no pisa la de otro)."""
    for idname, check in checks.items():
        if commands.check_of(idname) is None:
            commands.register_check(idname, check)


def unregister_checks(checks: Mapping[str, commands.Check]) -> None:
    """Quita las comprobaciones de ``checks`` que puso :func:`register_checks` (la que otro cambió después es suya); idempotente."""
    for idname, check in checks.items():
        if commands.check_of(idname) is check:
            commands.unregister_check(idname)


class StatefulCommand:
    """El estado de una orden de la 031 (RF-031-22, UI-13; sin base: NOM-01): ``poll`` activa solo si :func:`reason_of` no da motivo y, si lo da, lo dice (``poll_message_set``: Blender lo enseña en el
    tooltip de la orden desactivada como «Disabled: …», así que la descripción no lo repite, T46; H3-16); y, hasta que su tarea escriba su diálogo, ``invoke`` y ``execute`` dicen que aún no está y **no escriben nada**. Cada orden pone su :attr:`COMMAND`; el motivo lo da
    ``bl.ops.des_dump.reason_of`` y, en la del balance, el de ``bl.ops.res_balance`` (:attr:`REASONS`)."""

    COMMAND = ""
    REASONS: Mapping[str, commands.Check] = CHECKS

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Activa si su comprobación no da motivo; si no, desactivada **con su motivo** (``poll_message_set``)."""
        reason = cls.REASONS[cls.COMMAND]()
        if reason:
            cls.poll_message_set(reason)  # type: ignore[attr-defined]
            return False
        return True

    @classmethod
    def description(cls, context: Any, properties: Any) -> str:
        """Su descripción del catálogo, en el idioma de Geoblender, con lo que diga el estado de la orden. El motivo de estar desactivada no va aquí: es el del ``poll``, que Blender enseña (T46; H3-16)."""
        return described(context, cls.COMMAND, command_text(catalog().commands[command_idname(cls.COMMAND)].description))

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Sin diálogo todavía: lo mismo que :meth:`execute`."""
        return self.execute(context)

    def execute(self, context: Any) -> set[str]:
        """Dice que la orden aún no está disponible, con su nombre tal cual lo dice el menú, y no escribe nada (ni en el proyecto ni en la sesión)."""
        self.report({"INFO"}, not_available_text(self.COMMAND))  # type: ignore[attr-defined]
        return {"CANCELLED"}


def _call_panel(name: str) -> set[str]:
    """Abre la ventana emergente ``name`` con ``wm.call_panel`` (sigue abierta aunque el ratón salga de ella); un panel que no está registrado, nada."""
    if getattr(bpy.types, name, None) is None:
        return {"CANCELLED"}
    return set(bpy.ops.wm.call_panel(name=name, keep_open=True))


class GEOBLENDER_OT_des_edit_fills(StatefulCommand, bpy.types.Operator):
    """Waste dumps and periods of the earthworks balance: opens the panel «Fills and waste dumps» to add, edit and remove them"""

    bl_idname = EDIT_FILLS
    bl_label = "Fill manager…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    COMMAND = EDIT_FILLS

    def execute(self, context: Any) -> set[str]:
        """Lee los destinos de la versión activa, los planes del balance y el balance del elegido en la vista (nada se escribe) y abre/enfoca el panel «Rellenos y escombreras» (su ventana, con ``wm.call_panel``; la
        barra N lo tiene siempre). Desde un guion sin ventana, solo la vista. Con motivo para no poder (solo lectura, versión no editable), el ``poll`` lo dice."""
        try:
            dump_panels.refresh_fills(SESSION.project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        if getattr(context, "window", None) is None:
            return {"FINISHED"}
        return _call_panel(dump_panels.FILLS_PANEL)


def _change_parameter(key: str) -> set[str]:
    """Abre el «Cambiar…» de la 008 del parámetro ``key`` (``core_set_parameter``): ahí se declaran su tipo, su origen y su motivo."""
    return set(bpy.ops.geoblender.core_set_parameter("INVOKE_DEFAULT", key=key))


EDIT_DUMP_PARAMETERS = [
    ("priority", "Priority", "Order in which the waste is placed: 1 is filled first; two dumps of the same version cannot have the same priority"),
    ("spill_m", "Admitted spill (m)", "Distance in metres the foot of the dump may go beyond its perimeter; a hypothesis"),
    ("closing", "Closing", "How the dump is closed: at its maximum capacity or at a volume"),
    ("target_volume_m3", "Volume to close at (m³)", "Volume in cubic metres the dump is closed at; only with the closing «To a volume»"),
    ("max_crown_m", "Maximum crown elevation (m)", "Elevation in metres the crown of the dump may not pass"),
    ("max_area_m2", "Cap on the area (m²)", "Area in square metres the dump may move at most; above it, it is not recalculated without your confirmation"),
    ("max_volume_m3", "Cap on the volume (m³)", "Volume in cubic metres the dump may move at most; above it, it is not recalculated without your confirmation"),
    ("min_crest_distance_m", "Distance to the crest (m)", "Least distance in metres from the last partial bench to the crest of the outer slope"),
]
"""Los valores de un destino que cambia «Editar…» (parámetros de ``des.dump.{e}.*`` de la versión): cada uno se declara en el «Cambiar…» de la 008 (UI-29), con su tipo, su origen y su motivo."""


class GEOBLENDER_OT_des_edit_dump(StatefulCommand, bpy.types.Operator):
    """Change a value of a waste dump of the active version: its priority, its closing, its spill or its caps, with its type, its source and its reason"""

    bl_idname = EDIT_DUMP
    bl_label = "Waste dump"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}
    COMMAND = EDIT_FILLS

    code: StringProperty(name="Waste dump", description="Code of the waste dump whose value is changed", options=_HIDDEN)  # type: ignore[valid-type]
    parameter: EnumProperty(  # type: ignore[valid-type]
        name="Value to change", description="The value of the waste dump that you change next, in the window of the parameter: its type, its source, who decides it and the reason are recorded",
        items=EDIT_DUMP_PARAMETERS, default="priority", options=_FIELD)

    def _dump_name(self) -> str:
        """El nombre del destino que se edita (el que le dio la persona); ``ValueError`` si ya no está en la versión activa."""
        from ...design import entities  # al usarlo: habilitar no carga el cálculo

        found = entities.registry(SESSION.project, scene_versions.active_version() or "").get(self.code.strip()) if self.code.strip() else None
        if found is None or found.record.kind != entities.EntityKind.DUMP:
            raise ValueError(tr("That waste dump is no longer in the active version: open the list again"))
        return str(found.record.name)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El diálogo de elegir qué valor cambiar: sin versión activa, la ventana que pide una (RF-009-05); con ella no editable, el porqué. Nada se escribe: el cambio lo hace el «Cambiar…» de la 008."""
        refusal = edit_reason()
        if refusal:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        if scene_versions.active_version() is None:
            if getattr(context, "window", None) is not None:
                open_version_dialog()
            self.report({"ERROR"}, version_required_text())
            return {"CANCELLED"}
        try:
            self._dump_name()
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        title = command_text(catalog().commands[command_idname(self.bl_idname)].label)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title, confirm_text=tr("Change…"))

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        try:
            shown = self._dump_name()
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            shown = self.code
        layout.label(text=tr("Waste dump «{name}»", name=shown), translate=False)
        layout.prop(self, "parameter", text=tr("Value to change"), translate=False)
        labels.draw_wrapped(layout, tr("The value is changed in the window of the parameter: its type, its source, who decides it and the reason are recorded, and the dump and the balance are left out of date"),
                            labels.dialog_width(DIALOG_WIDTH))

    def execute(self, context: Any) -> set[str]:
        """Abre el «Cambiar…» de la 008 del valor elegido del destino (``core_set_parameter`` de su clave): ahí se declara su tipo, su origen y su motivo; el cambio deja obsoletos el destino y lo que lo lee
        (RF-031-13). No escribe nada por sí misma."""
        from ...design import params as design_params  # al usarlo: habilitar no carga el cálculo

        refusal = edit_reason()
        if refusal:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        try:
            self._dump_name()
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        key = design_params.entity_key(self.code.strip(), self.parameter)
        if getattr(context, "window", None) is None:
            return {"FINISHED"}
        return _change_parameter(key)


# --- «Estado de los destinos…» y «Cerrar al volumen del balance…» (T31) ----------------------------------------------------------------------

STAGE_PHASE_PREPARE = "dump_stage_prepare"
ALL = "ALL"
"""El valor de «todos los periodos» y «todos los destinos» de las listas del estado."""
_NAMES = re.compile(r"«([^»]+)»")
_LISTS: dict[str, list[tuple[str, str, str]]] = {}
_UNDO: list[Callable[[], None]] = []


@dataclass(eq=False)
class _Summary:
    """El resumen del cálculo abierto para la ventana de crear (UI-14): su ``title`` y sus líneas (texto y si va en alerta)."""

    title: str = ""
    summary: list[tuple[str, bool]] = field(default_factory=list)

    def clear(self) -> None:
        self.title, self.summary = "", []


_STAGE_SUMMARY = _Summary()


@dataclass(eq=False)
class _StageHeld:
    """El cálculo de estados hecho y sin crear de la sesión (a lo más uno): ``calculation`` (:class:`~design.dump_stage_store.StageCalculation`, con sus temporales), su ``name``, la ``version``, el ``project``, su
    ``title`` y cuántos avisos lleva. ``creating``: se pulsó «Crear estado» y el cálculo es de la creación hasta que registra o para; el ``cancel()`` de la ventana, que Blender llama detrás de ese botón, no lo
    suelta (T54)."""

    calculation: Any
    name: str
    version: str
    project: Any
    title: str
    warnings: int
    creating: bool = False


_STAGE_HELD: list[_StageHeld] = []


def stage_calculation() -> _StageHeld | None:
    """El cálculo de estados abierto de la sesión, o ``None``."""
    return _STAGE_HELD[0] if _STAGE_HELD else None


def discard_stage() -> None:
    """Suelta el cálculo de estados abierto —**borra sus temporales**— y vacía su resumen (UI-11): cancelar, crear, cambiar de proyecto y desactivar Geoblender no dejan texto ni ficheros."""
    held = list(_STAGE_HELD)
    _STAGE_HELD.clear()
    _STAGE_SUMMARY.clear()
    for item in held:
        item.calculation.discard()


def project_changed(_project: Any) -> None:
    """Otro proyecto o ninguno: el cálculo de estados abierto era del anterior y se suelta."""
    discard_stage()


STAGE_COST_FIXED_S = 1.5
"""La parte fija (s) de la **estimación** del coste de calcular los estados (**HIPÓTESIS**; spec 031, T51, H3R-7): leer el balance y preparar los destinos. En pantalla, de 6 a 9 estados tardaron ≈ 2 s."""
STAGE_COST_PER_STATE_S = 0.08
"""Lo que suma cada estado (s) a esa estimación (**HIPÓTESIS**): lo medido por la T33 en el PC de referencia (20 estados de un destino de 50 ha, 1,5 s)."""


def stage_cost_seconds(states: int) -> int:
    """Los segundos que se anuncian antes de calcular ``states`` estados (UI-24): la parte fija y lo medido por estado, redondeado y nunca menos de 1. Es una estimación para decidir, no una cifra del proyecto."""
    return max(1, round(STAGE_COST_FIXED_S + STAGE_COST_PER_STATE_S * states))


def stage_cost_text(states: int) -> str:
    """Lo que cuesta calcular ``states`` estados, dicho antes de empezar (UI-24), en singular o en plural."""
    if states == 1:
        return tr("Computing 1 state takes about {seconds} s; Esc cancels it", seconds=stage_cost_seconds(states))
    return tr("Computing {count} states takes about {seconds} s; Esc cancels it", count=states, seconds=stage_cost_seconds(states))


def stage_confirm_text(count: int) -> str:
    """Lo que dice el botón de la ventana de crear los estados (UI-19: verbo y objeto): «Crear estado», «Crear estado con 1 aviso» o «con N avisos»."""
    if not count:
        return tr("Create state")
    if count == 1:
        return tr("Create state with 1 warning")
    return tr("Create state with {count} warnings", count=count)


def stage_short_text(count: int) -> str:
    """El resumen corto de unos estados calculados con ``count`` avisos (H3-15: la barra de estado corta por el medio los largos; cada uno entero, en la ventana y en el informe)."""
    if count == 1:
        return tr("State calculated with 1 warning: read it whole in the window")
    return tr("State calculated with {count} warnings: read them whole in the window", count=count)


def dump_short_text(count: int) -> str:
    """El resumen corto de un destino calculado con ``count`` avisos (H3-15), como :func:`stage_short_text`."""
    if count == 1:
        return tr("Dump calculated with 1 warning: read it whole in the window")
    return tr("Dump calculated with {count} warnings: read them whole in the window", count=count)


def stage_summary_lines(found: Any, balance: Any = None) -> list[tuple[str, bool]]:
    """El resumen de unos estados calculados y sin crear (RF-031-17, RF-031-24), línea a línea: cuántas superficies de cuántos destinos en cuántos periodos, **cada aviso una sola vez** (un destino que pisa una
    excavación posterior, con su área, su volumen y su lugar, en alerta), las notas y, si el balance de que salen está obsoleto, que usan lo último que se calculó (UI-25). Ninguna clave interna (UI-08): cada
    periodo, **por su nombre** (``prepared.job.period_names``; T51, H3R-4)."""
    outcome = found.outcome
    language = i18n_language()
    done = [row for row in outcome.rows if row.done]
    lines: list[tuple[str, bool]] = [(tr("State «{name}»: {surfaces} surfaces of {dumps} dumps in {periods} periods", name=found.name, surfaces=len(done), dumps=len({row.dump for row in done}),
                                         periods=len({row.period for row in done})), False)]
    if balance is not None and balance.stale_cause:
        lines.append((tr("The balance «{name}» is out of date: {cause}; the states use what was last calculated", name=balance.name, cause=balance.stale_cause), True))
    periods = found.prepared.job.period_names
    lines.extend((dump_panels.finding_text(item, periods=periods), True) for item in outcome.findings)
    lines.extend((notice.text(language), notice.severity == "warning") for notice in outcome.notices)
    return lines


def i18n_language() -> str:
    from ...core.i18n import language

    return language()


def _balance_named(code: str) -> Any:
    """El balance de la última lectura (:func:`~bl.ui.dump_panels.refresh_balances`) de código ``code``, o ``None``."""
    return next((item for item in dump_panels.balance_choices().items if item.code == code), None)


def stage_period_items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """«Todos los periodos» y los periodos del balance elegido por el nombre que les dio la persona, en su orden (el código es el valor)."""
    chosen = _balance_named(str(getattr(self, "balance", "")))
    about = tr("Period of the balance")
    _LISTS["period"] = [(ALL, tr("All periods"), tr("The state at the end of every period of the balance")),
                        *((code, name, about) for code, name in (() if chosen is None else chosen.periods))]
    return _LISTS["period"]


def stage_dump_items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """«Todos los destinos» y los destinos del balance elegido por su nombre, en el orden de su prioridad (el código es el valor)."""
    chosen = _balance_named(str(getattr(self, "balance", "")))
    about = tr("Waste dump of the balance")
    _LISTS["dump"] = [(ALL, tr("All dumps"), tr("The state of every dump of the balance")), *((item.code, item.name, about) for item in (() if chosen is None else chosen.dumps))]
    return _LISTS["dump"]


def _taken_state_names(project: Any, version_uid: str) -> set[str]:
    """Los nombres de los estados vigentes de la versión (el nombre de una operación ``des.dump_stage`` es único en ella). Solo lee."""
    import json

    with project.read() as conn:
        rows = conn.execute("SELECT DISTINCT o.settings FROM gb_operation AS o JOIN gb_dataset AS d ON d.operation_uid = o.uid "
                            "WHERE o.op_type = ? AND o.status = 'done' AND d.status = 'current' AND d.version_uid = ?", (design_provenance.DUMP_STAGE, version_uid)).fetchall()
    found: set[str] = set()
    for (settings,) in rows:
        try:
            name = json.loads(str(settings)).get("name")
        except (ValueError, AttributeError):
            continue
        if isinstance(name, str):
            found.add(name)
    return found


class GEOBLENDER_OT_des_stage_dumps(StatefulCommand, ProvenanceAwareOperator, _StepsModal, bpy.types.Operator):
    """The surface of each dump at the end of a period, with the volume the earthworks balance placed in it"""

    bl_idname = STAGE
    bl_label = "State of the dumps…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = design_provenance.DUMP_STAGE
    COMMAND = STAGE
    STEP_BUDGET_S = 0.05
    """Como las demás órdenes de R-39: cada paso, ≤ 0,05 s (ninguna llamada de más de 0,2 s, RNF-031-05)."""

    name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Name of the state: unique in the active version; it names its table and its surfaces", options=_FIELD)
    balance: EnumProperty(  # type: ignore[valid-type]
        name="Earth balance", description="Earthworks balance of the active version whose placed volumes give the surface of each dump", items=dump_panels.balance_items, options=_FIELD)
    period: EnumProperty(  # type: ignore[valid-type]
        name="Period", description="Period at the end of which the state of the dumps is asked for, or all the periods of the balance", items=stage_period_items, options=_FIELD)
    dump: EnumProperty(  # type: ignore[valid-type]
        name="Waste dump", description="Waste dump whose state is asked for, or all the dumps of the balance", items=stage_dump_items, options=_FIELD)
    # La ventana de crear, los pasos con el temporizador y descartar: los pone quien lanza la orden (invoke, los botones).
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    in_steps: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    discard: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    _mode = "calculate"
    """Lo que hacen los pasos que corren: ``calculate`` o ``create``."""

    # --- El diálogo -------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Con ``discard``, descarta. Con ``confirm``, la ventana de crear el cálculo abierto (retomarlo, UI-14). Si no: con motivo para no poder (solo lectura, versión no editable, sin versión activa), lo dice y no
        abre nada; si puede, los balances leídos de nuevo, la propuesta (UI-03) y el diálogo (Intro calcula). No escribe nada."""
        self.provenance_dialog = True
        self.in_steps = getattr(context, "window", None) is not None
        if self.discard:
            return self.execute(context)
        if self.confirm:
            return self._confirmation(context)
        refusal = self._version_refusal() or edit_reason() or None
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        try:
            dump_panels.refresh_fills(SESSION.project)
            self._propose(SESSION.project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        if not dump_panels.balance_choices().items:
            self.report({"ERROR"}, tr("There is no earth balance in this version: «Earthworks balance…» creates the first one"))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label),
                                                          confirm_text=tr("Calculate states"))

    def _propose(self, project: Any) -> None:
        """Lo que propone el diálogo si quien lo lanza no lo dio (UI-03): el balance del plan elegido en el panel o, sin él, el primero; **todos** los periodos y **todos** los destinos; y un nombre que no repite el
        de ningún estado de la versión («Estado de Plan A», «Estado de Plan A 2»…)."""
        given = self.properties.is_property_set
        items = dump_panels.balance_choices().items
        if not given("balance") or self.balance in ("", _NONE):
            shown = dump_panels.fills_view()
            chosen = str(getattr(shown, "fills_plan_code", "")) if shown is not None else ""
            codes = [item.code for item in items]
            self.balance = chosen if chosen in codes else (codes[0] if codes else _NONE)
        if not given("period") or self.period == "":
            self.period = ALL
        if not given("dump") or self.dump == "":
            self.dump = ALL
        if not self.name.strip():
            found = _balance_named(str(self.balance))
            version = scene_versions.active()
            taken = _taken_state_names(project, version.uid) if version is not None else set()
            base = tr("State of {balance}", balance=found.name if found is not None else "")
            name, number = base, 1
            while name in taken:
                number += 1
                name = f"{base} {number}"
            self.name = name

    def _confirmation(self, context: Any) -> set[str]:
        """La ventana de crear el cálculo abierto: su resumen y el botón que dice qué hace (:func:`stage_confirm_text`); «Cancelar» y cerrarla lo sueltan."""
        held = stage_calculation()
        if held is None:
            self.report({"ERROR"}, tr("There is no open calculation: compute first"))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=held.title, confirm_text=stage_confirm_text(held.warnings))

    def draw(self, context: Any) -> None:
        """Arriba el nombre, el balance, el periodo y el destino; debajo, el aviso de un balance obsoleto (una vez) y lo que cuesta calcular (UI-24). En la ventana de crear, el resumen y «Descartar el cálculo»,
        aparte del botón principal (UI-20)."""
        layout = self.layout
        if self.confirm:
            _draw_stage_summary(layout)
            layout.separator()
            _draw_stage_confirm_buttons(layout)
            return
        layout.use_property_split = True
        layout.prop(self, "name", text=tr("Name"), translate=False)
        box = layout.box()
        box.prop(self, "balance", text=tr("Earth balance"), translate=False)
        box.prop(self, "period", text=tr("Period"), translate=False)
        box.prop(self, "dump", text=tr("Waste dump"), translate=False)
        chosen = _balance_named(str(self.balance))
        if chosen is not None:
            if chosen.stale_cause:
                _draw_wrapped_text(layout, tr("The balance «{name}» is out of date: {cause}; the states use what was last calculated", name=chosen.name, cause=chosen.stale_cause), alert=True)
            states = (len(chosen.dumps) if self.dump == ALL else 1) * (len(chosen.periods) if self.period == ALL else 1)
            _draw_wrapped_text(layout, stage_cost_text(states))

    # --- Calcular, descartar y crear -------------------------------------------------------------

    def _request(self, project: Any, version: Any) -> Any:
        """Lo pedido en el diálogo como la ``StageRequest`` (RF-031-17), comprobado sin escribir ni calcular nada: el balance (su tabla), el nombre, el periodo o todos y el destino o todos y las excavaciones del plan
        de avances de la 022 si el balance las usa (RF-031-24). :class:`ComputeFormError` si falta algo que el diálogo necesita."""
        from ...design import dump_stage_store  # al usarlo: habilitar no carga el cálculo

        balance = _balance_named(str(self.balance))
        if balance is None:
            raise ComputeFormError(tr("Choose the earth balance: there is none in this version; «Earthworks balance…» creates the first one"))
        name = self.name.strip()
        if not name:
            raise ComputeFormError(tr("Write the name of the state"))
        dumps = () if self.dump in (ALL, "", _NONE) else (str(self.dump),)
        periods = () if self.period in (ALL, "", _NONE) else (str(self.period),)
        return dump_stage_store.StageRequest(name, balance.table, dumps, periods, dump_panels.stage_excavations(project, version.uid, balance.code))

    def execute(self, context: Any) -> set[str]:
        """Con ``discard``, descarta el cálculo abierto. Con ``confirm``, crea el estado (:meth:`_create`). Si no, comprueba lo pedido (sin escribir nada si falta algo), pasa por la puerta de la 008 y calcula por
        pasos **sin registrar nada** (RF-031-23): desde la interfaz, en el modal con el avance y Esc; desde un guion, de una vez. Al terminar deja el cálculo abierto con su resumen y, desde la interfaz, pide la
        ventana de crear."""
        if self.discard:
            return self._discard()
        if self.confirm:
            return self._create(context)
        refusal = self._version_refusal() or edit_reason() or None
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        project, version = SESSION.project, scene_versions.active()
        if version is None:
            self.report({"ERROR"}, version_required_text())
            return {"CANCELLED"}
        try:
            request = self._request(project, version)
        except ProfileFormError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        if ensure_ready(self.provenance_op_type, [], report=self.report, dialog=self.provenance_dialog, version=version.uid) is None:
            return {"CANCELLED"}
        from ...design import dump_stage_store  # al usarlo: habilitar no carga el cálculo

        discard_stage()  # el anterior, si seguía abierto: sus temporales no se quedan
        self._mode, self._project = "calculate", project
        steps = dump_stage_store.stage_calculate_steps(project, request, version=version.uid, budget_s=self.STEP_BUDGET_S)
        return self._run(context, steps)

    def _run(self, context: Any, steps: Iterator[Progress]) -> set[str]:
        """Los pasos en el modal con el avance y Esc (desde la interfaz) o de una vez (desde un guion)."""
        if self.in_steps and getattr(context, "window", None) is not None:
            self._start(context, steps)
            return {"RUNNING_MODAL"}
        self.report_log = []
        found = _drain(self, steps)
        if found is None:
            self._after_stop(context)
            return {"CANCELLED"}
        return self._arrived(context, found)

    def _discard(self) -> set[str]:
        """«Descartar el cálculo» (UI-14, UI-20): suelta el cálculo abierto y borra sus temporales; el proyecto no cambia."""
        held = stage_calculation()
        discard_stage()
        if held is not None:
            self.report({"INFO"}, tr("Calculation discarded: nothing has been written in the project"))
        return {"FINISHED"}

    def _arrived(self, context: Any, found: Any) -> set[str]:
        """Lo que hace la orden con el resultado de sus pasos: calcular, con la ``StageCalculation``; crear, con lo que hicieron las capas que siguen a lo registrado (``DumpLayerRefresh``)."""
        if self._mode == "layers":
            self._report_layers(found)
            return {"FINISHED"}
        return self._finished(context, found)

    def _report_layers(self, refresh: Any) -> None:
        """Si las capas de los destinos no se pudieron poner al día, el aviso con el porqué (el estado ya está creado); los indicadores de la procedencia, al día."""
        shown = i18n_language()
        for notice in refresh.notices():
            self._report({"WARNING"}, notice.text(shown))
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()

    def _finished(self, context: Any, found: Any) -> set[str]:
        """Deja el cálculo abierto con su resumen y su estado «a medias» (UI-14), lo dice en el informe **entero** (una vez cada línea) y, desde la interfaz, pide la ventana de crear."""
        title = tr("State «{name}» in {version}", name=found.name, version=found.version)
        balance = _balance_named(str(self.balance))
        lines = stage_summary_lines(found, balance)
        _STAGE_HELD[:] = [_StageHeld(found, found.name, found.version, self._project, title, sum(1 for _text, alert in lines if alert))]
        _STAGE_SUMMARY.title, _STAGE_SUMMARY.summary = title, lines
        self._report({"INFO"}, title)
        for text, alert in lines:
            self._report({"WARNING" if alert else "INFO"}, text)
        if _STAGE_HELD[0].warnings:
            self._report({"WARNING"}, stage_short_text(_STAGE_HELD[0].warnings))  # lo último: lo que la barra de estado enseña entero (T46; H3-15)
        if self.in_steps and getattr(context, "window", None) is not None:
            _ask_confirmation(context, idname=self.COMMAND)
        return {"FINISHED"}

    def _create(self, context: Any) -> set[str]:
        """«Crear estado» (RF-031-17): registra ``des.dump_stage`` —la operación, la rejilla de cada estado y su tabla, en una transacción—, desde la interfaz **por pasos** con el avance y Esc; desde un guion, de
        una vez. Uno que ya no vale (lo leído cambió) no se crea y no deja nada. Tras registrarlo, pone al día las capas de los destinos para QGIS (:meth:`_creation_steps`, T50)."""
        held = stage_calculation()
        if held is None:
            self.report({"ERROR"}, tr("There is no open calculation: compute first"))
            return {"CANCELLED"}
        self._mode, self._project = "create", SESSION.project
        self._name = held.name
        try:
            creating = held.calculation.create_steps(budget_s=self.STEP_BUDGET_S)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            discard_stage()
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        held.creating = True  # antes de que Blender cierre la ventana y llame a su ``cancel()``: ``create_steps`` no marca nada hasta su primer paso (T54)
        return self._run(context, self._creation_steps(SESSION.project, creating))

    def _creation_steps(self, project: Any, creating: Any) -> Iterator[Progress]:
        """Los pasos de «Crear estado» (``creating``, de ``StageCalculation.create_steps``) y, **en cuanto lo guardado llega, lo que sigue en el mismo modal** (T50): lo registrado (:meth:`_registered`) y **las capas de los destinos para QGIS**
        (``design.dump_layer.dump_layer_after_steps``, operación ``des.dump_layer``). Antes de lo guardado, Esc o un fallo no dejan nada (``create_steps``); después, el estado **ya está creado**: un fallo de las
        capas se dice como aviso y Esc las deja como estaban."""
        from ...design import dump_layer  # al usarlo: habilitar no carga el cálculo

        created = None
        try:
            for step in creating:
                if step.result is not None:
                    created = step
                    break
                yield step
        finally:
            creating.close()
        assert created is not None  # los pasos acaban siempre con lo guardado
        self._registered(created.result)
        self._mode = "layers"
        yield from dump_layer.dump_layer_after_steps(project, created.result.handle.version_uid, budget_s=self.STEP_BUDGET_S)

    def _registered(self, stored: Any) -> None:
        """Lo que hace la orden en cuanto el estado está **registrado**: Ctrl+Z no lo deshace (se anota), los indicadores de la procedencia y el panel al día, el cálculo y el resumen fuera y lo dice."""
        undo_watch.record(UndoKind.OPERATION, design_provenance.DUMP_STAGE)
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        held = stage_calculation()
        name = str(getattr(self, "_name", ""))
        discard_stage()
        try:
            dump_panels.refresh_fills(self._project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudo volver a leer el panel de los rellenos y las escombreras", exc_info=True)
        version = scene_versions.active()
        self._report({"INFO"}, tr("State «{name}» created in {version}", name=held.name if held is not None else name, version="" if version is None else version.code))

    # --- En pasos (_StepsModal) --------------------------------------------------------------------

    def _status_text(self, step: Progress) -> str:
        """El avance en la barra de estado: «Calculando los estados… 40 % · «Escombrera A» · Esc: cancelar» (por destino y periodo), «Guardando el estado… 42 % · Esc: cancelar» o «Leyendo el balance y los
        destinos… · Esc: cancelar» (UI-10, UI-11: caduca sola al acabar)."""
        if self._mode == "layers":
            return tr("Updating the dump layers for QGIS… · Esc: cancel")
        if step.phase in (STAGE_PHASE_PREPARE, "dump_prepare"):
            return tr("Reading the balance and the dumps… · Esc: cancel")
        percent = max(0, min(100, int(100 * step.done / step.total))) if step.total else 0
        if self._mode == "create" or step.phase == "store":
            return tr("Saving the state… {percent} % · Esc: cancel", percent=percent)
        names = _NAMES.findall(step.message)
        detail = f" · «{names[-1]}»" if names else ""
        return tr("Calculating the states… {percent} %{detail} · Esc: cancel", percent=percent, detail=detail)

    def _cancelled_text(self) -> str:
        if self._mode == "layers":
            return tr("The state is created; the dump layers for QGIS have not been updated: they are updated the next time a dump or a state is created, changed or removed, or recalculated")
        if self._mode == "create":
            return tr("Creation cancelled: the state has not been created and the calculation has been discarded; nothing has been left half-done")
        return tr("Calculation cancelled: nothing has been left half-done")

    def _error_text(self, exc: BaseException) -> str:
        return design_error_text(exc)

    def _result(self, context: Any, step: Progress) -> set[str] | None:
        """Con el proyecto cerrado se para sin dejar nada y lo dice; con el resultado de los pasos, lo que toca (:meth:`_arrived`)."""
        if project_session.current() is not getattr(self, "_project", None):
            if self._mode == "layers":
                return self._fail(context, tr("The state is created; the project was closed before the dump layers for QGIS were updated"))
            return self._fail(context, tr("The project was closed while the states were being worked out: nothing has been left half-done"))
        if step.result is None:
            return None
        self._done(context)
        return self._arrived(context, step.result)

    def _after_stop(self, context: Any) -> None:
        """Tras cancelar o fallar: el cálculo abierto se suelta con su resumen y sus temporales (UI-11, UI-16)."""
        discard_stage()

    def _stop(self, context: Any, *, after: bool = True) -> set[str]:
        """Esc (o desactivar Geoblender) a mitad del cálculo o de crear: los pasos se cierran como siempre (no queda nada, ni un temporal) y se quitan el cálculo y el resumen."""
        stopped = _StepsModal._stop(self, context, after=after)  # type: ignore[arg-type]
        if not after:
            discard_stage()
        return stopped

    def cancel(self, context: Any) -> None:
        """Lo que Blender llama al cancelar: un modal en curso cierra sus pasos (como Esc) y, si estaba creando, suelta el cálculo; la ventana de crear cerrada sin crear suelta el cálculo con sus temporales (UI-16) y
        lo dice. Blender la llama **también detrás de «Crear estado»**, antes del primer paso de su modal (``docs/trampas.md`` §5; T54): con la creación en marcha, o ya rechazada al lanzarla, no toca nada."""
        if getattr(self, "_steps", None) is not None:
            _StepsModal.cancel(self, context)  # type: ignore[arg-type]
            if self._mode == "create":
                discard_stage()  # unos pasos sin empezar no cierran el cálculo al cerrarse: sus temporales se borran aquí
            return
        if self.confirm:
            held = stage_calculation()
            if held is None or held.creating:  # nada que soltar: lo está creando «Crear estado», o no hay cálculo (y su porqué se queda en la barra de estado)
                return
            discard_stage()  # «Descartar el cálculo» es este botón (T49; H3R-1): lo dice, como el descarte desde un guion
            self.report({"INFO"}, tr("Calculation discarded: nothing has been written in the project"))
        from .res_plan import clear_notices  # al usarlo, como la del balance

        clear_notices()  # el resumen del cálculo no se queda en la barra de estado tras «Cancel»

    def modal(self, context: Any, event: Any) -> set[str]:
        try:
            return _StepsModal.modal(self, context, event)  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001 - los pasos cerrados no dejan nada a medias
            LOGGER.error("«%s» se ha parado", self.COMMAND, exc_info=exc)
            return self._fail(context, self._error_text(exc))


def _draw_stage_confirm_buttons(layout: Any) -> None:
    """Los botones de la ventana de crear los estados, como los de la del balance (T49; H3R-1): **«Descartar el cálculo» es el botón de cancelar del diálogo** y por eso **cierra la ventana** (un operador corriente
    la dejaba abierta, sin resumen y con «Crear estado» activo); cerrarla suelta el cálculo con sus temporales y su resumen (:meth:`GEOBLENDER_OT_des_stage_dumps.cancel`). Al lado, «Crear estado» (verbo y
    objeto, con sus avisos; UI-19), que crea por pasos con Esc; sin un cálculo abierto, lo dice y solo deja el que cierra, **en su propia fila**: el pie de un solo botón no parte el ancho y entra en la última
    disposición creada (``docs/trampas.md`` §5)."""
    held = stage_calculation()
    discard = tr("Discard the calculation")
    layout.operator_context = "EXEC_DEFAULT"  # «Crear» ejecuta la orden con lo que lleva, sin abrir otra vez la ventana
    if held is None:
        _draw_wrapped_text(layout, tr("There is no open calculation: compute first"), alert=True)
        layout.row().template_popup_confirm("", text="", cancel_text=discard, translate=False)
        return
    buttons = layout.template_popup_confirm(STAGE, text=stage_confirm_text(held.warnings), cancel_text=discard, translate=False)
    if buttons is None:  # fuera de un diálogo, Blender no los dibuja
        return
    buttons.confirm = True
    buttons.in_steps = True


def _draw_wrapped_text(layout: Any, text: str, *, alert: bool = False) -> None:
    """``text`` partido al ancho del diálogo (una etiqueta de Blender no parte el texto, lo corta con «…»: UI-28), en alerta si ``alert``."""
    column = layout.column(align=True)
    column.alert = alert
    for index, part in enumerate(labels.wrapped(text, labels.dialog_width(DIALOG_WIDTH), icon=alert)):
        icon = ("ERROR" if index == 0 else "BLANK1") if alert else "NONE"
        column.label(text=part, icon=icon, translate=False)


def _draw_stage_summary(layout: Any) -> None:
    """El resumen del cálculo de estados abierto en la ventana de crear: cada línea partida al ancho, los avisos en ámbar. Su título es el de la ventana y no se repite (T46; H3-13)."""
    for text, alert in _STAGE_SUMMARY.summary:
        _draw_wrapped_text(layout, text, alert=bool(alert))


# --- Cerrar un destino al volumen del balance --------------------------------------------------------------------------------------------------


def close_info(balance: str, dump: str) -> Any:
    """El destino ``dump`` (su código) del balance ``balance`` (el de su plan) tal como lo dejó la última lectura (:func:`~bl.ui.dump_panels.refresh_balances`): su nombre, su prioridad, su capacidad y **lo que el
    balance coloca en él hasta el último periodo** (CALCULADO), o ``None`` si el balance no lo tiene."""
    found = _balance_named(balance)
    if found is None:
        return None
    return next((item for item in found.dumps if item.code == dump), None)


def close_full(info: Any) -> bool:
    """Si el balance **llena** el destino hasta su capacidad (con la tolerancia de la cifra de un parámetro, 0,005 m³): ya se cierra a su capacidad máxima y no hay un volumen menor que adoptar."""
    if info.placed_m3 is None or info.capacity_m3 is None:
        return False
    return round(float(info.placed_m3), 2) >= float(info.capacity_m3) - 0.005


def close_full_text(info: Any) -> str:
    """Lo que dice el diálogo cuando el balance llena el destino hasta su capacidad (UI-09: qué pasa, con qué cifra y qué hacer)."""
    return tr("The balance fills «{name}» to its capacity ({capacity} m³): it is already closed at its maximum capacity and there is nothing to close at a volume", name=info.name,
              capacity=_format(info.capacity_m3, 0))


def close_empty(info: Any) -> bool:
    """Si lo que el balance coloca en el destino **no se puede declarar** como volumen objetivo: se redondea a 0,01 m³ y tiene que ser mayor que 0 (0 m³, o menos de lo que ese redondeo deja ver)."""
    return info.placed_m3 is not None and round(float(info.placed_m3), 2) <= 0.0


def close_empty_text(info: Any) -> str:
    """Lo que dicen el diálogo y el rechazo cuando el balance no coloca en el destino nada que se pueda declarar (UI-08, UI-09: el destino por su nombre, la cifra y qué hacer)."""
    return tr("The balance places {placed} m³ in «{name}» [CAL]: there is no volume to close the dump at; choose a dump in which the balance places waste", placed=_format(0.0, 2), name=info.name)


def close_reason_text(operator: Any) -> str:
    """El porqué no se puede cerrar el destino sin motivo, o ``""`` si lo hay (RF-008-02: el motivo de un cambio de parámetro es obligatorio; S-4: es la decisión de una persona y consta con quién la toma)."""
    if str(operator.reason).strip():
        return ""
    info = close_info(str(operator.balance), str(operator.dump))
    return tr("Write the reason for closing «{dump}» at the volume of the balance: it is recorded with who decides it", dump=NOT_SHOWN_NAME if info is None else info.name)


NOT_SHOWN_NAME = "—"


def close_confirm_text() -> str:
    """Lo que dice el botón del diálogo (UI-19: verbo y objeto)."""
    return tr("Close dump")


def close_nothing(balance: Any, info: Any) -> bool:
    """Si con el balance ``balance`` y el destino ``info`` **no hay nada que cerrar** (UI-13; T46; H3-10; T49; H3R-2): no hay destino, el balance está obsoleto (el volumen podría cambiar), no le da volumen (falta
    un K), no coloca en él nada que se pueda declarar o lo llena hasta su capacidad. El diálogo dice cuál en alerta."""
    return info is None or info.placed_m3 is None or close_empty(info) or close_full(info) or bool(balance is not None and balance.stale_cause)


def _draw_nothing_to_close(layout: Any) -> None:
    """Los botones del diálogo cuando no hay nada que cerrar: «Cerrar destino» **desactivado** (su motivo, en alerta, arriba) y solo el que cierra la ventana (``template_popup_confirm`` sin la orden
    sustituye a los dos botones del diálogo, ``docs/trampas.md`` §5): pulsarlo daba un error y cerraba la ventana (H3-10). **Cada uno en su mitad** (T49; H3R-3): el pie de un solo botón no parte el ancho y
    entra en la última disposición creada; sin la fila propia, «Cancelar» caía en la desactivada y se cortaba («Canc…»)."""
    split = layout.split(factor=0.5)
    blocked = split.row()
    blocked.enabled = False
    blocked.operator(CLOSE, text=close_confirm_text(), translate=False)
    split.row().template_popup_confirm("", text="", cancel_text=tr("Cancel"), translate=False)


def _format(value: float | None, decimals: int) -> str:
    from ...core.i18n import format_number

    return NOT_SHOWN_NAME if value is None else format_number(float(value), decimals)


def close_dump_items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los destinos del balance elegido por su nombre, en el orden de su prioridad (el código es el valor); sin ninguno, «—» con el porqué (UI-13)."""
    chosen = _balance_named(str(getattr(self, "balance", "")))
    about = tr("Waste dump of the balance")
    found = [] if chosen is None else [(item.code, item.name, about) for item in chosen.dumps]
    _LISTS["close_dump"] = found or [(_NONE, NOT_SHOWN_NAME, tr("The balance places the waste in no dump: choose another balance"))]
    return _LISTS["close_dump"]


class GEOBLENDER_OT_des_close_dump_to_balance(StatefulCommand, bpy.types.Operator):
    """Close a dump at the volume the earthworks balance places in it: a decision of a person, with its reason"""

    bl_idname = CLOSE
    bl_label = "Close to the volume of the balance…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    COMMAND = CLOSE

    balance: EnumProperty(  # type: ignore[valid-type]
        name="Earth balance", description="Earthworks balance of the active version whose placed volume the dump is closed at", items=dump_panels.balance_items, options=_FIELD)
    dump: EnumProperty(  # type: ignore[valid-type]
        name="Waste dump", description="Waste dump that is closed at the volume the balance places in it", items=close_dump_items, options=_FIELD)
    decided_by: StringProperty(  # type: ignore[valid-type]
        name="Decided by", description="Who decides to close the dump at that volume (by default, who has the project open)", options=_FIELD)
    reason: StringProperty(  # type: ignore[valid-type]
        name="Reason", description="Why the dump is closed at that volume: it stays recorded in the history of its values with who decided it", options=_FIELD)

    # --- El diálogo -------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Con motivo para no poder (solo lectura, versión no editable), lo dice; sin versión activa, la ventana que pide una (RF-009-05); sin ningún balance en la versión, lo dice y a dónde ir (UI-13). Si no, los
        balances leídos de nuevo, la propuesta (UI-03) y el diálogo. No escribe nada."""
        refusal = edit_reason()
        if refusal:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        if scene_versions.active_version() is None:
            if getattr(context, "window", None) is not None:
                open_version_dialog()
            self.report({"ERROR"}, version_required_text())
            return {"CANCELLED"}
        try:
            dump_panels.refresh_fills(SESSION.project)
            self._propose(SESSION.project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        if not dump_panels.balance_choices().items:
            self.report({"ERROR"}, tr("There is no earth balance in this version: «Earthworks balance…» creates the first one"))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label),
                                                          confirm_text=close_confirm_text())

    def _propose(self, project: Any) -> None:
        """Lo que propone el diálogo si quien lo lanza no lo dio (UI-03): el balance al día del plan elegido en el panel o el primero; el destino elegido en el panel si el balance lo tiene y, si no, el primero que el
        balance no llena; y quien decide, quien tiene abierto el proyecto. **El motivo no se propone**: lo escribe quien decide."""
        given = self.properties.is_property_set
        items = dump_panels.balance_choices().items
        if not given("balance") or self.balance in ("", _NONE):
            shown = dump_panels.fills_view()
            chosen = str(getattr(shown, "fills_plan_code", "")) if shown is not None else ""
            fresh = [item.code for item in items if not item.stale_cause]
            codes = [item.code for item in items]
            self.balance = chosen if chosen in fresh else (fresh[0] if fresh else (codes[0] if codes else _NONE))
        if not given("dump") or self.dump in ("", _NONE):
            found = _balance_named(str(self.balance))
            dumps = [] if found is None else list(found.dumps)
            partial = [item.code for item in dumps if not close_full(item)]
            self.dump = partial[0] if partial else (dumps[0].code if dumps else _NONE)
        if not self.decided_by.strip():
            self.decided_by = str(project.session.user_host)

    def draw(self, context: Any) -> None:
        """El balance y el destino; el volumen que el balance coloca en él **como cifra CALCULADO**, con su unidad y su capacidad (una sola vez, UI-09); que **es una decisión suya** y qué cambia; y quién decide y el
        motivo (UI-03, UI-15, UI-21)."""
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        box.prop(self, "balance", text=tr("Earth balance"), translate=False)
        box.prop(self, "dump", text=tr("Waste dump"), translate=False)
        info = close_info(str(self.balance), str(self.dump))
        chosen = _balance_named(str(self.balance))
        if chosen is not None and chosen.stale_cause:
            _draw_wrapped_text(layout, tr("The balance «{name}» is out of date: {cause}; recalculate it before closing a dump at its volume", name=chosen.name, cause=chosen.stale_cause), alert=True)
        if info is None:
            _draw_wrapped_text(layout, tr("The balance places the waste in no dump: choose another balance"), alert=True)
        elif info.placed_m3 is None:
            _draw_wrapped_text(layout, tr("The balance gives no volume for «{name}»: a K is missing, and none is assumed", name=info.name), alert=True)
        elif close_empty(info):
            _draw_wrapped_text(layout, close_empty_text(info), alert=True)
        elif close_full(info):
            _draw_wrapped_text(layout, close_full_text(info), alert=True)
        else:
            _draw_wrapped_text(layout, tr("The balance places {placed} m³ in «{name}» [CAL] (capacity {capacity} m³)", placed=_format(info.placed_m3, 2), name=info.name,
                                          capacity=_format(info.capacity_m3, 0)))
        _draw_wrapped_text(layout, tr("It is your decision: the dump is closed at that volume and stays out of date, like its states, until «Recompute the stale results»; the balance does not change"))
        decision = layout.box()
        decision.prop(self, "decided_by", text=tr("Decided by"), translate=False)
        decision.prop(self, "reason", text=tr("Reason"), translate=False)
        if close_nothing(chosen, info):
            _draw_nothing_to_close(layout)

    # --- Decidir -------------------------------------------------------------------------------------

    def execute(self, context: Any) -> set[str]:
        """Cierra el destino al volumen del balance (S-4): comprueba **sin escribir nada** que el balance esté al día, que coloque algo en el destino y no lo llene hasta su capacidad, que haya **motivo** y que
        haya algo que cambiar y, entonces, en **una** transacción, escribe ``target_volume_m3`` y ``closing`` del destino como parámetros de la versión (ADOPTADO, con quién decide, su origen —el balance— y su
        motivo en el historial). Deja obsoletos el destino y sus estados y no el balance (HT-9). Los rechazos dicen el destino, el balance, la cifra y qué hacer."""
        refusal = edit_reason()
        if refusal:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        project, version = SESSION.project, scene_versions.active()
        if version is None:
            self.report({"ERROR"}, version_required_text())
            return {"CANCELLED"}
        try:
            dump_panels.refresh_balances(project)
            problem = self._problem(project, version)
            if problem:
                self.report({"ERROR"}, problem)
                return {"CANCELLED"}
            info = close_info(str(self.balance), str(self.dump))
            assert info is not None and info.placed_m3 is not None
            target = round(float(info.placed_m3), 2)
            done = self._write(project, version, str(self.dump), info.name, target)
        except ProfileFormError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, done)
        return {"FINISHED"}

    def _problem(self, project: Any, version: Any) -> str:
        """Lo que impide cerrar el destino ahora (``""`` si nada), en este orden: un balance que no está o está **obsoleto** (el volumen que coloca podría cambiar: UI-25), un destino que no es suyo o al que no da volumen
        (sin K no se supone ninguno), uno en el que **no coloca nada** que se pueda declarar (nombrándolo, nunca con la clave del parámetro), uno que el balance **llena** (nada que cerrar), la falta de **motivo**
        y lo que ya está como se pide."""
        from ...design import dump_store  # al usarlo: habilitar no carga el cálculo

        found = _balance_named(str(self.balance))
        if found is None:
            return tr("Choose the earth balance: there is none in this version; «Earthworks balance…» creates the first one")
        if found.stale_cause:
            return tr("The balance «{name}» is out of date: {cause}; recalculate it before closing a dump at its volume (the volume it places could change)", name=found.name, cause=found.stale_cause)
        info = close_info(str(self.balance), str(self.dump))
        if info is None:
            return tr("The balance «{balance}» places the waste in no such dump: choose one of its dumps", balance=found.name)
        if info.placed_m3 is None:
            return tr("The balance gives no volume for «{name}»: a K is missing, and none is assumed", name=info.name)
        if close_empty(info):
            return close_empty_text(info)
        if close_full(info):
            return close_full_text(info)
        reason = close_reason_text(self)
        if reason:
            return reason
        target = round(float(info.placed_m3), 2)
        held = dump_store.dump_parameters(project, version, str(self.dump))
        current = held.get("target_volume_m3")
        if held.get("closing") == "volume" and current is not None and abs(float(current) - target) <= 0.005:
            return tr("«{name}» is already closed at {volume} m³ (the volume of the balance): there is nothing to change", name=info.name, volume=_format(target, 2))
        return ""

    def _write(self, project: Any, version: Any, code: str, name: str, target: float) -> str:
        """Escribe los dos parámetros del destino en **una** transacción (ADOPTADO, de origen el balance, con quien decide y el motivo) y hace lo que sigue a cambiar un parámetro de una entidad (T43 de la 015): las
        reglas de antes de escribir, Ctrl+Z que no lo deshace, los indicadores y el panel al día. Devuelve lo que se dice."""
        from ...core import params as core_params  # al usarlo: habilitar no carga el cálculo
        from ...design import entity_store
        from ...design import params as design_params
        from .core_provenance import check_parameter_change, parameter_changed

        store = core_params.ParameterStore(project)
        target_key, closing_key = design_params.entity_key(code, "target_volume_m3"), design_params.entity_key(code, "closing")
        who = self.decided_by.strip() or str(project.session.user_host)
        reason = str(self.reason).strip()
        balance = _balance_named(str(self.balance))
        source = tr("Earth balance «{balance}»: volume placed in «{dump}»", balance="" if balance is None else balance.name, dump=name)
        check_parameter_change(project, target_key, target, version.uid)
        check_parameter_change(project, closing_key, "volume", version.uid)
        with project.write_transaction() as conn:
            if store.get(target_key, version=version.uid, conn=conn) is None:
                entity_store.set_entity_params(project, (entity_store.EntityParamRow(target_key, "target_volume_m3", target, source, "operation", reason),), version=version.uid, decided_by=who, conn=conn)
            else:
                store.change(conn, target_key, value=target, kind="ADOPTADO", source=source, source_kind="operation", decided_by=who, reason=reason, version=version.uid)
            store.change(conn, closing_key, value="volume", kind="ADOPTADO", source=source, source_kind="operation", decided_by=who, reason=reason, version=version.uid)
        undo_watch.record(UndoKind.PARAMETER, closing_key)  # Ctrl+Z no lo deshace
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        parameter_changed(project, closing_key, version.uid)
        try:
            dump_panels.refresh_fills(project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudo volver a leer el panel de los rellenos y las escombreras", exc_info=True)
        return tr("«{name}» is closed at {volume} m³, the volume of the balance: it is out of date, like its states, until «Recompute the stale results»; the balance does not change",
                  name=name, volume=_format(target, 2))


# --- «Escombrera por tongadas…» (T29) ----------------------------------------------------------------------------------------------

DESIGN_KIND_ITEMS = [
    ("exterior", "Exterior waste dump", "A waste dump outside the pit, built by lifts inside its perimeter"),
    ("hole", "Fill of a pit", "The waste goes into a pit already excavated: its capacity at each period is that of the part excavated up to it")]
"""Los tipos de destino (``des.dump.{e}.kind``; RF-031-01)."""
DESIGN_CLOSING_ITEMS = [
    ("capacity", "Maximum capacity", "The dump is built up to the most it holds, or up to its maximum crown level: you can close it at a volume later"),
    ("volume", "To a volume", "The dump is closed at the volume you write: the last bench is partial and stays inside, at least a berm from the crest")]
"""El cierre del destino (RF-031-04, RF-031-05): **«capacidad máxima» por defecto, lo reversible** (UI-21: un cierre a un volumen lo decide una persona)."""
DESIGN_METRIC_ITEMS = [("exact", "Exact Euclidean", "The exact distance: the official figure of the grid"), ("chamfer5", "Chamfer 5×5", "An approximate distance, faster and a little less exact")]
"""La métrica de la envolvente (``design.params``: ``exact`` o ``chamfer5``; P-7)."""
_HIDDEN_PROPS = frozenset({"confirm", "in_steps", "preview", "confirm_caps", "show_more"})
"""Las propiedades ocultas del diálogo: las pone quien lo lanza (el botón de su ventana) o solo cambian lo que dibuja."""
_NONE = dump_panels.NONE
LOGGER = logging.getLogger("geoblender.bl.ops")
_TYPED: dict[str, Any] = {}
"""Lo escrito en el diálogo cuando el cálculo falló o se canceló (UI-14): solo en memoria, **nada en el proyecto**; ``key`` es el proyecto y la versión de entonces."""


def _typing_key() -> tuple[Any, str]:
    return (getattr(SESSION.project, "uid", None), scene_versions.active_version() or "")


def _dump_fields() -> tuple[str, ...]:
    """Los campos del diálogo que pasan a su vista previa y se recuerdan: sus propiedades no ocultas (la del motivo de la confirmación es de la confirmación)."""
    return tuple(name for name in GEOBLENDER_OT_des_design_waste_dump.__annotations__ if name not in _HIDDEN_PROPS and name != "cap_reason")


def remember_typed(operator: Any) -> None:
    """Recuerda, en memoria, lo escrito en el diálogo de ``operator`` (UI-14): se pone de nuevo en el siguiente diálogo, una sola vez, si es el mismo proyecto y la misma versión."""
    _TYPED.clear()
    _TYPED.update(key=_typing_key(), values={name: getattr(operator, name) for name in _dump_fields()})


def forget_typed() -> None:
    """Olvida lo recordado (el cálculo salió bien)."""
    _TYPED.clear()


def _restore_typed(operator: Any) -> None:
    """Pone en ``operator`` lo recordado (:func:`remember_typed`) salvo lo que dio quien lo lanzó; se usa una sola vez y solo con el mismo proyecto y versión. Un valor que ya no es válido (una capa que ya no
    está) se salta."""
    found = dict(_TYPED)
    _TYPED.clear()
    if not found or found["key"] != _typing_key():
        return
    for name, value in found["values"].items():
        if operator.properties.is_property_set(name):
            continue
        try:
            setattr(operator, name, value)
        except (TypeError, ValueError):
            LOGGER.info("No se recupera lo escrito en «%s»: ya no es válido", name)


def _dump_preview() -> Any:
    """El módulo de la vista previa de los destinos (``bl.draw.dump``), importado al usarlo."""
    from ..draw import dump as preview  # al usarlo: nada pesado al registrar

    return preview


def _dump_preview_loaded() -> Any:
    """El módulo de la vista previa de los destinos **si ya está importado** (si no, ``None``: no puede estar activa)."""
    return sys.modules.get(f"{__package__.rsplit('.', 1)[0]}.draw.dump")


def _dump_preview_off() -> None:
    """Quita la vista previa de los destinos si está activa (cancelar la orden, Esc, crear el destino)."""
    loaded = _dump_preview_loaded()
    if loaded is not None:
        loaded.disable()


def _zone_names(project: Any, version_uid: str) -> dict[str, str]:
    """El nombre de cada restricción de la versión por su código (lo que la vista previa dice de una zona: UI-08, nunca su clave). Solo lee."""
    from ..scene import constraint_views  # al usarlo: nada pesado al registrar

    with project.read() as conn:
        return {code: name for code, (name, _type) in constraint_views.shown_names(conn, version_uid).items()}


def _show_dump_preview(prepared: Any, outcome: Any = None) -> None:
    """Activa (o cambia) la vista previa de ``prepared`` —el destino que se prepara— y, si ya se calculó, de su ``outcome`` (``DumpAsk.of_prepared``). Sin proyecto, ``RuntimeError``."""
    preview = _dump_preview()
    names = _zone_names(SESSION.project, prepared.version.uid)
    outcomes = {} if outcome is None else {prepared.code: outcome}
    preview.enable(preview.DumpAsk.of_prepared([prepared], outcomes, None, names))


class _ClearsDumpPreview:
    """Lo que toda orden de destinos que tiene «Vista previa» hace con ella (RF-031-21, UI-11, UI-16): **quitarla al cancelar** la orden (``cancel``: su diálogo y su ventana de confirmar) y al **Esc a mitad del
    cálculo** y al desactivar Geoblender (``_StepsModal._stop``: Esc en un modal de pasos no llama a ``cancel``, ``docs/trampas.md`` §4). Va **antes** de :class:`~.des._CalculateAndCreate` en las bases."""

    def cancel(self, context: Any) -> None:
        """Lo que Blender llama al cancelar: quita la vista previa de los destinos y hace lo de siempre (:meth:`~.des._CalculateAndCreate.cancel`)."""
        _dump_preview_off()
        _CalculateAndCreate.cancel(self, context)  # type: ignore[arg-type]

    def _stop(self, context: Any, *, after: bool = True) -> set[str]:
        """Esc a mitad del cálculo: los pasos se cierran como siempre y la vista previa se quita."""
        stopped = super()._stop(context, after=after)  # type: ignore[misc]
        _dump_preview_off()
        return stopped  # type: ignore[no-any-return]


def _surface_ids() -> dict[str, str]:
    """Cada superficie de la lista de apoyos por **el nombre que se lee y por su identificador** → su identificador: lo que se teclea en el campo de los apoyos de cada periodo de un relleno de hueco."""
    found: dict[str, str] = {}
    for identifier, label, _about in [*dump_panels.start_items(None, None), *des_panels.platform_start_items(None, None)]:
        if identifier != _NONE:
            found[identifier.strip().casefold()] = identifier
            found.setdefault(label.strip().casefold(), identifier)
    return found


def _period_pairs(text: str, label: str) -> tuple[tuple[str, str], ...]:
    """Los apoyos de cada periodo ``periodo=superficie`` separados por «;» (la superficie, por su nombre tal cual se lee en la lista de apoyos): ``ProfileFormError`` si una no tiene esa forma o la superficie no es
    del proyecto, con el campo y lo tecleado."""
    surfaces = _surface_ids()
    found: list[tuple[str, str]] = []
    for part in text.replace("\n", ";").split(";"):
        if not part.strip():
            continue
        period, equals, surface = part.partition("=")
        if not equals or not period.strip() or not surface.strip():
            raise ProfileFormError(tr("«{value}» is not of the form period=surface (field «{field}»)", value=part.strip(), field=label))
        chosen = surfaces.get(surface.strip().casefold())
        if chosen is None:
            raise ProfileFormError(tr("«{value}» is not a surface of the project (field «{field}»)", value=surface.strip(), field=label))
        found.append((period.strip(), chosen))
    return tuple(found)


class GEOBLENDER_OT_des_design_waste_dump(_ClearsDumpPreview, _CreatesInSteps, _ChainsEntityLayer, _CalculateAndCreate, StatefulCommand, ProvenanceAwareOperator, _StepsModal, bpy.types.Operator):
    """Waste dump built by lifts inside a perimeter, with its capacity curve and the depressions it creates"""

    bl_idname = DESIGN
    bl_label = "Waste dump by lifts…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = design_provenance.DUMP
    COMMAND = DESIGN

    name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Name of the dump, unique in the active version", options=_FIELD)
    kind: EnumProperty(  # type: ignore[valid-type]
        name="Kind of dump", description="Exterior waste dump, or the fill of a pit already excavated", items=DESIGN_KIND_ITEMS, default="exterior", options=_FIELD)
    layer: EnumProperty(  # type: ignore[valid-type]
        name="Perimeter layer", description="Layer of polygons of the project with the perimeter of the dump: one dump per polygon, or per group of polygons (it is not modified)",
        items=dump_panels.layer_items, options=_FIELD)
    name_pick: EnumProperty(  # type: ignore[valid-type]
        name="Name field", description="Field of the layer with the name of each polygon: a text field (automatic: the field «nombre» or «name» or, without it, the number (fid))",
        items=dump_panels.field_items, options=_FIELD)
    name_field: StringProperty(  # type: ignore[valid-type]
        name="Name field", description="Field of the layer with the name of each polygon (empty: the field «nombre» or «name» or, without it, the number (fid))", options=_FIELD)
    group: StringProperty(  # type: ignore[valid-type]
        name="Group of polygons", description="Value of the name field that picks the polygons that are the perimeter of this dump (empty: the group named like the dump or, if there is only one, that one)",
        options=_FIELD)
    profile: EnumProperty(  # type: ignore[valid-type]
        name="Bench profile", description="Bench profile of the dump: its height, face angle, berm and anchor; create or complete them with «Bench profiles…»", items=dump_panels.profile_items,
        options=_FIELD)
    priority: IntProperty(  # type: ignore[valid-type]
        name="Priority", description="Order in which the waste is placed: 1 is filled first; two dumps of the same version cannot have the same priority", default=1, min=1, soft_max=20, options=_FIELD)
    start: EnumProperty(  # type: ignore[valid-type]
        name="Support surface", description="Surface the dump is built on: by default, the last of the chain of the active version and, without it, the ground", items=dump_panels.start_items,
        options=_FIELD)
    spill: StringProperty(  # type: ignore[valid-type]
        name="Admitted spill (m)", description="Distance in metres the foot of the dump may go beyond its perimeter; 0 is the perimeter; a hypothesis without default value", options=_FIELD)
    closing: EnumProperty(  # type: ignore[valid-type]
        name="Closing", description="How the dump is closed: at its maximum capacity (the default: it can be changed) or at a volume", items=DESIGN_CLOSING_ITEMS, default="capacity", options=_FIELD)
    target_volume: StringProperty(  # type: ignore[valid-type]
        name="Volume to close at (m³)", description="Volume in cubic metres the dump is closed at: the last bench is partial and stays inside; only with the closing «To a volume»", options=_FIELD)
    periods: StringProperty(  # type: ignore[valid-type]
        name="Supports by period", description="The surface the fill rests on in each period, written period=surface and separated by «;», in the order of the periods: the last one is the final excavation",
        options=_FIELD)
    max_crown: StringProperty(  # type: ignore[valid-type]
        name="Maximum crown elevation (m)", description="Elevation in metres the crown of the dump may not pass (empty: the most it holds); needed to fill a pit, because without it the fill would go up above the edge",
        options=_FIELD)
    max_area: StringProperty(  # type: ignore[valid-type]
        name="Cap on the area (m²)", description="Area in square metres the dump may move at most; above it, it is not created without your confirmation (empty: not checked); a hypothesis without default value",
        options=_FIELD)
    max_volume: StringProperty(  # type: ignore[valid-type]
        name="Cap on the volume (m³)", description="Volume in cubic metres the dump may move at most; above it, it is not created without your confirmation (empty: not checked); a hypothesis without default value",
        options=_FIELD)
    min_crest: StringProperty(  # type: ignore[valid-type]
        name="Distance to the crest (m)", description="Least distance in metres from the last partial bench to the crest of the outer slope (empty: a berm of the profile, unconfirmed); a hypothesis without default value",
        options=_FIELD)
    sinks: EnumProperty(  # type: ignore[valid-type]
        name="Sinks", description="Layer of points or polygons with the declared sinks (the pond, a channel): they drain like the edge of the data (none: only the edge of the data drains)",
        items=dump_panels.sink_items, options=_FIELD)
    metric: EnumProperty(  # type: ignore[valid-type]
        name="Distance metric", description="How the distance of the envelope of the dump is measured; it changes the figures and stays recorded", items=DESIGN_METRIC_ITEMS, default="exact", options=_FIELD)
    cap_reason: StringProperty(  # type: ignore[valid-type]
        name="Reason for confirming", description="Why you accept what passes the cap: it stays recorded with who and when; it is needed only if the dump passes a cap", options=_FIELD)
    # La confirmación de crear (D-14 de la 013) y los pasos con el temporizador de la ventana, con el avance y Esc: los pone invoke; desde un guion, sin ellos, de una vez. «Vista previa»: la pone el botón del
    # diálogo. La confirmación expresa de un tope superado (RF-031-06): la pone la ventana de crear, que la dice; desde un guion, quien la lanza (con su motivo ``cap_reason``).
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    in_steps: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    preview: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    confirm_caps: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    # «Avanzado»: despliega lo que casi nunca se toca; solo cambia lo que dibuja el diálogo (UI-02).
    show_more: BoolProperty(  # type: ignore[valid-type]
        name="Advanced", description="Show or hide what is rarely touched: the group of polygons, the caps, the distance to the crest, the sinks and the metric", default=False, options=_HIDDEN)

    _previewing = False
    """Si los pasos que corren son los de preparar la vista previa (y no los de calcular el destino)."""

    # --- El diálogo ---------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Sin versión activa, la ventana que pide una (RF-009-05); con ella no editable, el porqué. Con ``confirm``, el diálogo de crear el cálculo abierto. Si no, las listas leídas de nuevo, la propuesta (un nombre, la
        primera capa, el primer perfil, la partida y la prioridad que sigue) y el diálogo del cálculo: Intro calcula."""
        self.provenance_dialog = True
        self.in_steps = getattr(context, "window", None) is not None
        if self.confirm:
            return self._confirmation(context)
        refusal = self._version_refusal()
        if refusal is not None:
            if scene_versions.active_version() is not None:
                self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        project = SESSION.project
        try:
            des_panels.refresh_choices(project)
            des_panels.refresh_platform_choices(project)
            dump_panels.refresh_choices(project)
            _restore_typed(self)  # lo escrito antes de un cálculo que falló (UI-14)
            self._propose(context, project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(
            self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label), confirm_text=tr("Calculate dump"))

    def _propose(self, context: Any, project: Any) -> None:
        """Lo que propone el diálogo si quien lo lanza no lo dio (plan 031 §5.3.3): un nombre que no repite el de ninguna entidad de la versión («Escombrera 1»…), la primera capa de polígonos, el primer perfil de banco,
        **la partida: la última de la cadena** y, sin ella, el terreno, y la prioridad que sigue a la de los destinos ya creados. **Ninguna cifra minera se propone**: el derrame, la cota máxima y los topes quedan vacíos."""
        given = self.properties.is_property_set
        if not self.name.strip():
            taken, number = set(des_panels.platform_names()), 1
            while f"{tr('Waste dump')} {number}" in taken:
                number += 1
            self.name = f"{tr('Waste dump')} {number}"
        for prop, items in (("layer", dump_panels.layer_items), ("profile", dump_panels.profile_items)):
            offered = [item[0] for item in items(self, None) if item[0] != _NONE]
            if offered and not given(prop):
                setattr(self, prop, offered[0])
        if not given("start"):
            offered_starts = {item[0] for item in des_panels.platform_start_items(None, None)}
            start = des_panels.platform_default_start()
            if start is None or start not in offered_starts:
                grids = [identifier for identifier in offered_starts if identifier != _NONE and not identifier.startswith("entity:")]
                start = surface_proposal.ground_item(context, project, sorted(grids), des_panels.surface_choice) if grids else None
            if start is not None:
                self.start = start
        if not given("priority"):
            self.priority = dump_panels.next_priority(project)

    def draw(self, context: Any) -> None:
        """Arriba el nombre y el tipo; la capa de perímetros y la superficie de apoyo; el perfil y el derrame (**HIPÓTESIS, sin valor por defecto**, dicho una vez); la prioridad con «1 se rellena primero» y el cierre; lo
        que cuesta calcular, en segundos; y «Avanzado» plegado (UI-02) con «Vista previa». En un relleno de hueco, la cota máxima y los apoyos de cada periodo, que ahí no son opcionales. En la confirmación de crear, el
        resumen y, si un tope superado la pide, el campo de su motivo."""
        layout = self.layout
        if self.confirm:  # el resumen del cálculo abierto; su título es el de la ventana (T46; H3-13)
            des_panels.draw_summary(layout, DIALOG_WIDTH, title=False)
            if self.confirm_caps:
                layout.prop(self, "cap_reason", text=tr("Reason for confirming"), translate=False)
            return
        layout.use_property_split = True
        layout.prop(self, "name", text=tr("Name"), translate=False)
        layout.prop(self, "kind", text=tr("Kind of dump"), translate=False)
        where = layout.box()
        where.prop(self, "layer", text=tr("Perimeter layer"), translate=False)
        where.prop(self, "start", text=tr("Support surface"), translate=False)
        shape = layout.box()
        shape.prop(self, "profile", text=tr("Bench profile"), translate=False)
        shape.prop(self, "spill", text=tr("Admitted spill (m)"), translate=False)
        if self.kind == "hole":  # lo que un relleno de hueco necesita y una escombrera exterior no (H-9, D-11)
            shape.prop(self, "max_crown", text=tr("Maximum crown elevation (m)"), translate=False)
            shape.prop(self, "periods", text=tr("Supports by period"), translate=False)
        fill = layout.box()
        fill.prop(self, "priority", text=tr("Priority (1 is filled first)"), translate=False)
        fill.prop(self, "closing", text=tr("Closing"), translate=False)
        if self.closing == "volume":
            fill.prop(self, "target_volume", text=tr("Volume to close at (m³)"), translate=False)
        more = self._more_shown()
        fold = layout.row()  # lo que casi nunca se toca va plegado: así «Calcular» y «Cancelar» caben a las tres escalas (UI-01, UI-02)
        fold.prop(self, "show_more", text=tr("Advanced"), icon="TRIA_DOWN" if more else "TRIA_RIGHT", emboss=False, translate=False)
        if more:
            advanced = layout.box()
            advanced.prop(self, "group", text=tr("Group of polygons"), translate=False)
            if self.kind != "hole":
                advanced.prop(self, "max_crown", text=tr("Maximum crown elevation (m)"), translate=False)
            advanced.prop(self, "max_area", text=tr("Cap on the area (m²)"), translate=False)
            advanced.prop(self, "max_volume", text=tr("Cap on the volume (m³)"), translate=False)
            advanced.prop(self, "min_crest", text=tr("Distance to the crest (m)"), translate=False)
            advanced.prop(self, "sinks", text=tr("Sinks"), translate=False)
            advanced.prop(self, "metric", text=tr("Distance metric"), translate=False)
        des_panels.draw_wrapped(layout, tr("The admitted spill, the caps and the distance to the crest are hypotheses with no default value: you choose them"), DIALOG_WIDTH)
        cost = dump_panels.current_cost()
        if cost:
            des_panels.draw_wrapped(layout, cost, DIALOG_WIDTH)
        _draw_dump_preview_button(layout, self)  # «Vista previa» (RF-031-21)
        des_panels.draw_wrapped(layout, tr("The preview lasts as long as this window: the first gesture on the view closes the window and removes the preview"), DIALOG_WIDTH)  # el límite de Blender, dicho (T45; H3-4)

    @classmethod
    def description(cls, context: Any, properties: Any) -> str:
        """El tooltip de la orden y, **el del botón «Vista previa»** (``preview``), lo que hace y su límite: Blender cierra el diálogo con el primer gesto sobre la vista y con él la vista previa (T45; H3-4)."""
        if getattr(properties, "preview", False):
            return tr("Draws the perimeter of the dump and what the restrictions take away from it, without writing anything. The first gesture on the view closes the window and removes the preview; Cancel removes it too")
        return str(super().description(context, properties))

    def _more_shown(self) -> bool:
        """Si el diálogo enseña lo plegado: lo pidió quien lo abrió o ya hay algo escrito (no se esconde lo escrito)."""
        return bool(self.show_more or any(getattr(self, prop).strip() for prop in ("group", "max_area", "max_volume", "min_crest"))
                    or self.sinks not in ("", _NONE) or self.metric != "exact" or (self.kind != "hole" and self.max_crown.strip()))

    # --- Lo pedido ----------------------------------------------------------------------------

    def _request(self) -> Any:
        """Lo pedido en el diálogo como la ``design.dump_store.DumpRequest`` (RF-031-01, RF-031-02), comprobado sin escribir ni calcular nada: la capa con su grupo, el tipo, el perfil, la prioridad, la partida, el derrame, el
        cierre, la cota máxima, el volumen, los topes, la distancia a la cresta, los sumideros, la métrica y, en un hueco, los apoyos de cada periodo, tecleados con coma o con punto decimal. Lo que se deja vacío y es
        opcional queda ``None``: ninguna cifra minera tiene valor por defecto (D-6 a D-8). :class:`ComputeFormError` si falta algo que el diálogo necesita para armar la petición; :class:`ProfileFormError` si un
        número o una asignación no tiene sentido; el resto de rechazos (la capa, el perfil, la prioridad repetida, el perímetro…) son del dominio, con su capa, su destino, su campo y su valor."""
        from ...design import dump_store  # al usarlo: habilitar no carga el cálculo

        name = self.name.strip()
        if not name:
            raise ComputeFormError(tr("Write the name of the dump"))
        if self.layer in ("", _NONE):
            raise ComputeFormError(tr("Choose the perimeter layer of the dump: there is none of polygons in the project"))
        if self.profile in ("", _NONE):
            raise ComputeFormError(tr("Choose the bench profile of the dump: there is none in the project"))
        if self.start in ("", _NONE):
            raise ComputeFormError(tr("Choose the support surface of the dump"))
        spill = typed_number(self.spill, tr("Admitted spill (m)"))
        if spill is None:
            raise ComputeFormError(tr("Write the admitted spill in metres (0 is the perimeter): it has no default value, you choose it"))
        field = self.name_field.strip() or (None if self.name_pick in ("", _NONE) else self.name_pick)
        hole = self.kind == "hole"
        return dump_store.DumpRequest(
            name, self.layer, self.kind, self.profile, int(self.priority), spill, self.closing, self.metric, group=self.group.strip() or None, name_field=field, start=self.start,
            max_crown_m=typed_number(self.max_crown, tr("Maximum crown elevation (m)")), target_volume_m3=typed_number(self.target_volume, tr("Volume to close at (m³)"), thousands=True) if self.closing == "volume" else None,
            max_area_m2=typed_number(self.max_area, tr("Cap on the area (m²)"), thousands=True), max_volume_m3=typed_number(self.max_volume, tr("Cap on the volume (m³)"), thousands=True),
            min_crest_distance_m=typed_number(self.min_crest, tr("Distance to the crest (m)")), sinks=None if self.sinks in ("", _NONE) else self.sinks,
            period_supports=_period_pairs(self.periods, tr("Supports by period")) if hole else ())

    # --- Calcular y crear ---------------------------------------------------------------------

    def execute(self, context: Any) -> set[str]:
        """Con ``confirm``, crea el cálculo abierto (:meth:`_create`). Con ``preview``, activa la vista previa de lo pedido (:meth:`_show_preview`). Si no, comprueba lo pedido (sin escribir nada si falta algo), pasa por la
        puerta de la 008 y calcula el destino por pasos con ``design.steps.dump_run`` —compila las máscaras antes si no están al día—, sin registrar nada (RF-015-03): desde la interfaz, en el modal con el avance y Esc
        (RF-031-23); desde un guion, de una vez. Al terminar deja el cálculo abierto con su resumen y pide confirmar. Los rechazos (la capa, el perfil, la prioridad, el perímetro, el nombre repetido, la partida…) y todas
        las cuentas son de ``design``."""
        if self.confirm:
            return self._create(context)
        if self.preview:
            return self._show_preview(context)
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        refusal = self._version_refusal()
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        project = SESSION.project
        version = scene_versions.active_version() or ""
        remember_typed(self)  # si falla o se cancela, el diálogo vuelve a abrirse con lo escrito (UI-14)
        try:
            request = self._request()
        except ProfileFormError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        ready = ensure_ready(self.provenance_op_type, [], report=self.report, dialog=self.provenance_dialog, version=version)
        if ready is None:
            return {"CANCELLED"}
        from ...design import steps as design_steps  # al usarlo: habilitar no carga el cálculo

        discard_calculation()  # el anterior, si seguía abierto: sus temporales no se quedan
        steps = design_steps.dump_run(project, request, version=version, budget_s=self.STEP_BUDGET_S)
        return self._run_steps(context, project, request.name, steps)

    def _show_preview(self, context: Any) -> set[str]:
        """«Vista previa» (RF-031-21, UI-12): comprueba lo pedido como al calcular (:meth:`_request`) y lo **prepara** por pasos (``design.steps.dump_prepare_run``: lee las máscaras ya al día y la capa, **sin
        escribir ni calcular nada**) y, al terminar, activa la vista previa de los destinos con el perímetro y su prioridad, lo que las restricciones le quitan; la que hubiera activa se cambia por la nueva (pulsarlo otra vez).
        Se quita al cancelar la orden, al Esc, al crearla, con su control y al conmutar a la interfaz de Blender."""
        blocked = write_unavailable()
        if blocked is not None:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        refusal = self._version_refusal()
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        try:
            request = self._request()
        except ProfileFormError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            return {"CANCELLED"}
        from ...design import steps as design_steps  # al usarlo: habilitar no carga el cálculo

        self._previewing = True
        steps = design_steps.dump_prepare_run(SESSION.project, request, version=scene_versions.active_version() or "", budget_s=self.STEP_BUDGET_S)
        started = self._run_steps(context, SESSION.project, request.name, steps)
        if started == {"CANCELLED"}:
            self._previewing = False
        return started

    def _finished(self, context: Any, opened: Any) -> set[str]:
        """Con los pasos de la vista previa, la activa con lo preparado (:meth:`_preview_ready`). Si no, como las demás (:meth:`_ChainsEntityLayer._finished`) y, **tras calcular**, con la vista previa activa, **le da
        lo calculado** (``DumpAsk.of_prepared(prepared, outcomes)``: sin repetir la preparación)."""
        if self._previewing:
            self._previewing = False
            return self._preview_ready(opened)
        calculated = not self._chain
        done = _ChainsEntityLayer._finished(self, context, opened)
        if calculated:
            forget_typed()  # el cálculo salió bien: nada que recordar
            if count := len(opened.warnings()):
                self._report({"WARNING"}, dump_short_text(count))  # lo último: lo que la barra de estado enseña entero (T46; H3-15)
            loaded = _dump_preview_loaded()
            if loaded is not None and loaded.enabled():
                _show_dump_preview(opened.entity, opened.outcome)
        return done

    def _preview_ready(self, prepared: Any) -> set[str]:
        """La vista previa de ``prepared`` (lo que dejó ``dump_prepare_run``), activada; un error al dibujarla se dice con su motivo y no deja nada."""
        try:
            _show_dump_preview(prepared)
        except (RuntimeError, GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, tr("The preview of the dump could not be shown: {detail}", detail=design_error_text(exc)))
            return {"CANCELLED"}
        self._report({"INFO"}, tr("Showing the preview of the dump «{name}»", name=prepared.job.spec.name))
        return {"FINISHED"}

    def _confirmation(self, context: Any) -> set[str]:
        """El diálogo de crear el cálculo abierto. Con un **tope superado** (RF-031-06), que pide confirmación expresa, su botón lo dice («Confirmar y crear destino») y el diálogo pide además su **motivo**, que
        queda registrado con quién y cuándo; «Cancelar» y cerrarlo no crean nada."""
        held = calculation()
        self.confirm_caps = held is not None and held.needs_cap_confirmation
        return _CalculateAndCreate._confirmation(self, context)

    def _confirm_text(self, held: Any) -> str:
        """Lo que dice el botón de crear (UI-19: verbo y objeto): «Crear destino», «Crear destino con N avisos» o, con un tope superado, «Confirmar y crear destino»."""
        if held.needs_cap_confirmation:
            return tr("Confirm and create dump")
        count = len(held.warnings())
        if not count:
            return tr("Create dump")
        return tr("Create dump with 1 warning") if count == 1 else tr("Create dump with {count} warnings", count=count)

    def _create(self, context: Any) -> set[str]:
        """«Crear» (RF-031-01, RF-015-02): como las demás, y **un tope superado no se crea sin la confirmación expresa** (``confirm_caps``: el botón de la ventana, o quien la lanza desde un guion) **ni sin su motivo**
        (``cap_reason``; queda en los ajustes de la operación con quién y cuándo: RF-031-06): lo dice, con la cifra y el tope, y el cálculo sigue abierto. **Ya creado**, quita la vista previa y encadena lo que sigue
        (:meth:`_update_declared`: la capa de entidades, como operación aparte)."""
        opened = calculation()
        if opened is not None and opened.needs_cap_confirmation:
            problem = self._caps_problem(opened)
            if problem is not None:
                self.report({"ERROR"}, problem)
                if self.in_steps and getattr(context, "window", None) is not None:
                    _ask_confirmation(context, idname=self.COMMAND)  # el cálculo sigue abierto: se vuelve a pedir, con su motivo
                return {"CANCELLED"}
        started = self._create_in_steps(context, opened)
        if started is not None:  # desde la interfaz, por pasos: lo que sigue va en el mismo modal
            return started
        created = _CalculateAndCreate._create(self, context)
        if opened is None or "FINISHED" not in created:
            return created
        _dump_preview_off()  # el destino ya existe: ya no se prepara (RF-031-21)
        return self._update_declared(context, opened)

    def _caps_problem(self, opened: Any) -> str | None:
        """Lo que impide crear por un tope superado (``None`` si nada): sin la confirmación expresa, lo que dice cada hallazgo (la cifra, el tope y su lugar) y que se confirma con su motivo; confirmada sin motivo, que
        falta. Con ella y su motivo, la deja dicha en el cálculo (``Calculation.confirm_dump``: el destino, el tope, la cifra, el motivo, quién y cuándo)."""
        from ...design import dump_store  # al usarlo: habilitar no carga el cálculo

        pending = opened.pending_caps
        if not pending:
            return None
        if not self.confirm_caps:
            return " ".join(dump_panels.finding_text(item) for item in pending) + " " + tr("Confirm it expressly, with its reason, to create the dump")
        reason = self.cap_reason.strip()
        if not reason:
            return tr("Write the reason for accepting what passes the cap: it stays recorded with who and when")
        project = SESSION.project
        who, when = project.session.user_host, format_utc(project.clock.now())
        opened.confirm_dump((*opened.dump_confirmed, *dump_store.confirm_caps(pending, decided_by=who, reason=reason, decided_on=when)))
        return None

    def _after_registered(self) -> None:
        """En cuanto lo guardado llega (:class:`~.des._CreatesInSteps`), quita la vista previa: el destino ya existe, ya no se prepara (RF-031-21)."""
        _dump_preview_off()

    def _created_text(self, opened: Any) -> str:
        return tr("Dump «{name}» created in {version}", name=opened.name, version=opened.version)

    def _status_text(self, step: Progress) -> str:
        """El avance en la barra de estado: «Calculando el destino… 40 % · Esc: cancelar», «Guardando el destino… 40 % · Esc: cancelar», «Preparando la vista previa…» o, tras crearlo, «Poniendo al día la capa de
        entidades… 40 % · Esc: cancelar» (UI-10, UI-11: caduca sola al acabar)."""
        percent = max(0, min(100, int(100 * step.done / step.total))) if step.total else 0
        if self._chain:
            return tr("Updating the entity layer… {percent} % · Esc: cancel", percent=percent)
        if self._creating:
            return tr("Saving the dump… {percent} % · Esc: cancel", percent=percent)
        if self._previewing:
            return tr("Preparing the preview of the dump… {percent} % · Esc: cancel", percent=percent)
        return tr("Computing the dump… {percent} % · Esc: cancel", percent=percent)

    def _cancelled_text(self) -> str:
        if self._chain:
            return tr("Cancelled: the dump is created; the entity layer is brought up to date with the next entity order or «Recompute the stale results»")
        if self._creating:
            return tr("Creation cancelled: the dump has not been created and the calculation has been discarded; nothing has been left half-done")
        if self._previewing:
            return tr("Preview cancelled: nothing has been written")
        return _CalculateAndCreate._cancelled_text(self)

    def _error_text(self, exc: GeoblenderError) -> str:
        found = design_error_text(exc)
        if self._chain:
            return f"{found} " + tr("The dump is created: only the entity layer has not been brought up to date")
        return found


def _draw_dump_preview_button(layout: Any, operator: Any) -> None:
    """El botón «Vista previa» del diálogo (RF-031-21, UI-12): la misma orden con la propiedad oculta ``preview`` y todo lo pedido en el diálogo (cada campo, tal como está), que se ejecuta sin abrir otro diálogo. Un
    valor que su lista ya no ofrece se queda en el de por defecto (y lo rechaza la orden si falta)."""
    row = layout.row()
    row.operator_context = "EXEC_DEFAULT"
    shown = row.operator(DESIGN, text=tr("Preview"), icon="HIDE_OFF")
    for name in _dump_fields():
        try:
            setattr(shown, name, getattr(operator, name))
        except (TypeError, ValueError):
            LOGGER.debug("El campo %s no pasa a la vista previa del destino", name, exc_info=True)
    shown.preview = True
    shown.in_steps = True  # lo que se prepara va por pasos, con su avance y Esc (RF-031-23): el botón se ejecuta sin abrir otro diálogo, así que es él quien lo pide


classes: tuple[type, ...] = (GEOBLENDER_OT_des_edit_fills, GEOBLENDER_OT_des_edit_dump, GEOBLENDER_OT_des_design_waste_dump, GEOBLENDER_OT_des_stage_dumps,
                             GEOBLENDER_OT_des_close_dump_to_balance)
"""Las clases de las órdenes de ``des`` de la 031: las cuatro del menú (T28) en su orden y «Editar…» de un destino, interna (T30)."""


# --- Registro --------------------------------------------------------------------------------------------------------------------


def register() -> None:
    """Pone la comprobación de estado de cada orden de :data:`COMMANDS` que aún no tiene ninguna (idempotente; no pisa la de otro) y se apunta a los cambios de proyecto de la sesión
    (:func:`project_changed`: el cálculo de estados abierto era del anterior; T31)."""
    register_checks(CHECKS)
    if project_changed not in project_session.listeners():
        project_session.add_listener(project_changed)
        _UNDO.append(lambda: project_session.remove_listener(project_changed))


def unregister() -> None:
    """Suelta el cálculo de estados abierto y sus temporales (principio 8) y deshace lo que puso :func:`register`: las comprobaciones que puso (la que otro cambió después es suya) y la escucha de proyectos;
    idempotente."""
    discard_stage()
    while _UNDO:
        _UNDO.pop()()
    unregister_checks(CHECKS)
