# SPDX-License-Identifier: GPL-3.0-or-later
"""Las órdenes del balance de tierras en Blender (spec 031, T28 y T30; HU-031-2, HU-031-3; RF-031-13, RF-031-22; P-17; plan 031 §5.3.3 y §5.5; HT-4; UI-01, UI-04, UI-07, UI-13, UI-15, UI-18, UI-19, UI-20, UI-29).

**T28 · el catálogo y el menú.** «Balance de tierras…» (``res_compute_balance``) **sustituye** a la provisional ``des_show_earthworks_balance`` (P-17: la convención ``<módulo>_<acción>``, y el balance
es de ``res``) y está en Restauración ▸ Rellenos y escombreras y, por ``ref``, en Volumetría ▸ Materiales y balance; entrada 031, entregada, con su clase real. Como sus hermanas de
``bl.ops.des_dump`` (de la que usa :class:`~.des_dump.StatefulCommand` y el registro de las comprobaciones), **escribe** (crea el balance de la versión), así que pide el proyecto en escritura
y la versión activa editable y, si no, dice **por qué** (RF-031-22, UI-13); sin versión activa sigue activa y la pide al lanzarse (RF-009-05).

**T31 · el diálogo del balance y «Exportar el balance…».** «Balance de tierras…» (:class:`GEOBLENDER_OT_res_compute_balance`; modelo: «Avances por periodo…» de la 022) pide **solo el plan del balance**, de una lista con el
nombre de la persona (UI-04); enseña **de dónde sale el estéril de cada periodo** —leído, no editable: cada dato se edita en un solo sitio, el panel «Rellenos y escombreras», UI-29— y **lo que cuesta calcular, antes de
empezar** (UI-24). **Calcular** corre ``reserves.balance_store`` por pasos en el modal (≤ 0,05 s cada uno; progreso por periodo en la barra de estado y Esc, RF-031-23) y **no escribe nada** (UI-18): deja el cálculo
abierto en memoria con su resumen —la cabecera y **cada aviso una sola vez, con su periodo y su déficit** (UI-09)— y, desde la interfaz, abre la ventana de crear; **Crear balance** registra ``res.balance`` en una
transacción (por pasos, con Esc); **Descartar el cálculo**, aparte y con su icono (UI-20), lo suelta. El plan que **ya tiene su balance** en la versión se calcula pero no se crea: el balance se rehace con «Recalcular lo
obsoleto» (RF-031-13) y el botón dice por qué (UI-13). «Exportar el balance…» (:class:`GEOBLENDER_OT_res_export_balance_csv`, interna; D-29 de la 011) escribe el CSV de lo registrado (``reserves.balance_export``):
**no es una operación**, vale con el proyecto en solo lectura y se niega a escribir sobre una entrada del proyecto o sobre un fichero que existe sin «Sustituir».

**T30 · el plan del balance, fila a fila.** El panel «Rellenos y escombreras» (``bl.ui.dump_panels``) enseña los periodos del plan del balance y sus botones lanzan **un diálogo corto por fila** (≤ 7 campos,
UI-01), que guarda con ``reserves.balance_plan_store.edit_balance`` (``res.edit_balance``: el dominio lo valida todo antes de escribir y **no escribe nada** si algo no vale; un cambio del plan deja
**obsoleto el balance con su causa**, RF-031-13, sin tocar lo congelado):

- ``geoblender.res_edit_balance_plan``: el nombre de un plan del balance (nuevo o renombrado; el código no cambia nunca);
- ``geoblender.res_edit_balance_period``: un periodo —su nombre, la clase de su fuente (una cubicación por unidades o un plan de avances) y la fuente, de una lista (UI-04)—;
- ``geoblender.res_edit_balance_opening``: los **destinos abiertos** en un periodo (una lista con una casilla por destino);
- ``geoblender.res_edit_balance_adjustment``: los **excedentes y la re-excavación** de un periodo (m³; **HIPÓTESIS por defecto**, lo seguro, UI-21, y sin valor por defecto, H-21), con quién decide y el motivo;
- ``geoblender.res_edit_balance_use``: a qué periodo cuenta **lo que coloca otra entidad de relleno** (una plataforma, un acopio…);
- ``geoblender.res_remove_balance_item``: quitar un plan o un periodo, con su confirmación, que dice lo que se pierde (UI-15, UI-20).

**T44 · las ventanas caben y se cierran** (hallazgos H3-2, H3-3, H3-8 y H3-9 del H3 en pantalla): «Quitar» un periodo o un plan es un diálogo cuyo ``draw`` parte lo que se pierde al ancho de la ventana (no una línea
de ≈ 1.280 px que a 1,5556 dejaba «Cancel» fuera); «Balance de tierras…» enseña, con muchos periodos, solo :data:`PERIODS_SHOWN` y «… y N periodos más»; en la ventana de crear, **«Descartar el cálculo» es el botón
de cancelar del diálogo** (``template_popup_confirm``) y por eso cierra la ventana; el rótulo del selector de ficheros de «Exportar el balance…» es corto.

Los valores son **parámetros de la versión activa** (RF-009-24: la versión ha de ser editable) con su tipo, su origen y su historial (RF-008-01); los decimales son ``StringProperty`` (regla 4 de ``AGENTS.md``),
con coma o punto. Cancelar (y Esc) no escribe nada (UI-16, UI-18).
"""

from __future__ import annotations

import logging
import re
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty

from ...core import i18n
from ...core.constraints.model import constraint_code
from ...core.errors import GeoblenderError
from ...core.i18n import tr
from ...core.params import ParamError
from ...core.params import render as render_param
from ...core.project.model import Progress
from ...core.provenance.undo import UndoKind
from ...gis import provenance as gis_provenance
from ...gis.messages import GisError
from ...reserves import provenance as res_provenance
from ..props import res as res_props
from ..scene import project_session, undo_watch
from ..scene import versions as scene_versions
from ..ui import commands, dump_panels, labels, plan_panels
from ..ui import provenance as ui_provenance
from ..ui.commands import catalog, command_idname, described
from ..ui.commands import text as command_text
from . import res_plan
from .core import _StepsModal
from .core_provenance import SESSION, ProvenanceAwareOperator, ensure_ready, error_text, open_version_dialog, read_only_dirs, version_required_text
from .des import _FIELD, _HIDDEN, DIALOG_WIDTH, TRANSLATION_CONTEXT, ProfileFormError, typed_number
from .des_dump import StatefulCommand, edit_reason, register_checks, unregister_checks

if TYPE_CHECKING:  # al ejecutarse las importa cada función que las usa: habilitar no las carga (T52; RNF-001-03)
    from ...reserves import balance_plan_store
    from ...reserves.balance_model import Adjustment, BalancePlan, FillUse, Period

LOGGER = logging.getLogger("geoblender.bl.ops")

BALANCE = "geoblender.res_compute_balance"
EXPORT = dump_panels.EXPORT_BALANCE
EDIT_PLAN = dump_panels.EDIT_PLAN
EDIT_PERIOD = dump_panels.EDIT_PERIOD
EDIT_OPENING = dump_panels.EDIT_OPENING
EDIT_ADJUSTMENT = dump_panels.EDIT_ADJUSTMENT
EDIT_USE = dump_panels.EDIT_USE
REMOVE_ITEM = dump_panels.REMOVE_ITEM
COMMANDS: tuple[str, ...] = (BALANCE,)
"""Las órdenes de ``res`` de la 031 con entrada de menú (``bl_idname``)."""
INTERNAL: tuple[str, ...] = (EDIT_PLAN, EDIT_PERIOD, EDIT_OPENING, EDIT_ADJUSTMENT, EDIT_USE, REMOVE_ITEM, EXPORT)
"""Las órdenes internas del panel «Rellenos y escombreras» (sin entrada de menú: se lanzan desde sus botones; T30 y, con «Exportar el balance…», T31)."""
PREPARE_PHASE = "balance_prepare"
"""La etapa de leer el plan, los volúmenes y las curvas: la barra de estado no tiene porcentaje."""
CSV_FILTER = "*.csv"
_NAMES = re.compile(r"«([^»]+)»")
NONE = dump_panels.NOT_SHOWN
"""«Sin elegir» de una lista de un diálogo (un campo que se declara después)."""
PERIODS_SHOWN = 8
"""Los periodos que enseña el diálogo de «Balance de tierras…»: con más, los primeros y «… y N periodos más» (T44; H3-3: con 20 periodos el título, el selector y los botones salían de la ventana a 1,25 y 1,5556)."""

CHECKS: dict[str, commands.Check] = dict.fromkeys(COMMANDS, edit_reason)
"""La comprobación de «no aplicable ahora» de cada orden: «Balance de tierras…» escribe, así que pide lo mismo que las órdenes de ``des`` de la 031."""

SOURCE_KIND_ITEMS = [
    ("UNITS", "Cubication by units", "The waste of the period comes from a cubication of the active version that gives the volume of each unit"),
    ("ADVANCES", "Advances plan", "The waste of the period comes from the advances plan of the 022, in its period of the same code"),
]
"""La clase de la fuente del estéril de un periodo (``reserves.balance_model.PERIOD_SOURCES``)."""
_SOURCE_KINDS = {"UNITS": "units", "ADVANCES": "advances"}
_SOURCE_KINDS_BACK = {"units": "UNITS", "advances": "ADVANCES"}
DECLARED_KIND_ITEMS = [
    ("ASSUMPTION", "Assumption", "The values you write are an assumption: they have no default value and you declare them"),
    ("ADOPTED", "Adopted", "The values you write are adopted from a source you name"),
]
"""El tipo con que se declaran los excedentes (``reserves.plan_store.DECLARED_KINDS``): **la hipótesis por defecto, lo seguro** (UI-21)."""
REMOVE_ITEMS = [
    ("PLAN", "Balance plan", "A plan of the earthworks balance"),
    ("PERIOD", "Period", "A period of the balance plan"),
]


def reason_of(idname: str) -> str:
    """Por qué no se puede lanzar ahora la orden ``idname`` (de :data:`COMMANDS`; una interna de :data:`INTERNAL` pide lo mismo que «Balance de tierras…», salvo «Exportar el balance…», que no escribe en el proyecto:
    solo pide uno abierto), en el idioma de Geoblender, o "" si se puede. ``KeyError`` si no es una orden de ``res`` de la 031."""
    if idname == EXPORT:
        return export_reason()
    return CHECKS[BALANCE if idname in INTERNAL else idname]()


def export_reason() -> str:
    """Por qué no se puede exportar el balance ahora, o "": **solo** pide un proyecto abierto (T31; D-29 de la 011: el CSV no es una operación, vale con el proyecto en solo lectura y con la versión no editable)."""
    if project_session.current() is None:
        return tr("No project is open: open one to export its balance")
    return ""


class BalanceFormError(ProfileFormError):
    """Lo que impide guardar el plan del balance con lo escrito en el diálogo (ya en el idioma de Geoblender)."""


# --- El estado del diálogo del balance (T31) ---------------------------------------------------------------------------------------------


@dataclass(eq=False)
class _Dialog:
    """Lo que el diálogo de «Balance de tierras…» enseña de cada plan (leído al abrirlo, nunca al dibujar): de cada plan sus ``lines`` (de dónde sale el estéril de cada periodo y los destinos abiertos), la
    nota (``notes``) de que **ya tiene su balance** en la versión y lo que ``cost`` calcular (UI-24)."""

    lines: dict[str, list[tuple[str, bool]]] = field(default_factory=dict)
    notes: dict[str, str] = field(default_factory=dict)
    cost: str = ""

    def clear(self) -> None:
        self.lines, self.notes, self.cost = {}, {}, ""


_DIALOG = _Dialog()


@dataclass(eq=False)
class _Summary:
    """El resumen del cálculo abierto para la ventana de crear (UI-14): su ``title`` y sus líneas (texto y si va en alerta)."""

    title: str = ""
    summary: list[tuple[str, bool]] = field(default_factory=list)

    def clear(self) -> None:
        self.title, self.summary = "", []


_SUMMARY = _Summary()


@dataclass(eq=False)
class _Held:
    """El cálculo hecho y sin crear de la sesión (a lo más uno): lo que dejó «Calcular» —en memoria; nada escrito—, el nombre y el código del plan, la versión, el proyecto, su ``title``, cuántos avisos
    lleva (``warnings``) y si el plan **ya tiene su balance** en la versión (``exists``: «Crear» se niega, el balance se rehace con «Recalcular lo obsoleto»). ``creating``: se pulsó «Crear balance» y el cálculo es
    de la creación hasta que registra o para; el ``cancel()`` de la ventana, que Blender llama detrás de ese botón, no lo suelta (T54)."""

    calculation: Any
    name: str
    code: str
    version: str
    project: Any
    title: str
    warnings: int
    exists: bool
    creating: bool = False


_HELD: list[_Held] = []
_UNDO: list[Callable[[], None]] = []


def calculation() -> _Held | None:
    """El cálculo abierto de la sesión, o ``None``."""
    return _HELD[0] if _HELD else None


def discard_calculation() -> None:
    """Suelta el cálculo abierto y vacía su resumen (UI-11): cancelar, crear, cambiar de proyecto y desactivar Geoblender no dejan texto. No había nada escrito en el proyecto."""
    _HELD.clear()
    _SUMMARY.clear()


def project_changed(_project: Any) -> None:
    """Otro proyecto o ninguno: el cálculo abierto era del anterior y se suelta, y lo leído del diálogo se olvida."""
    discard_calculation()
    _DIALOG.clear()


def summary_lines(found: Any) -> list[tuple[str, bool]]:
    """El resumen de un balance calculado y sin crear (RF-031-16, UI-09), línea a línea y en el idioma de Geoblender: la cabecera (``BalanceOutcome.head``) y **cada aviso una sola vez, con su periodo y su déficit**
    (el de que no cabe, en alerta; las notas, no) y, si el cálculo es un recálculo en el que una hipótesis cerró o abrió el balance, **el motivo de su cambio**, en alerta (UI-25). Ninguna clave interna (UI-08)."""
    outcome = found.outcome
    language = i18n.language()
    lines: list[tuple[str, bool]] = [(outcome.head(language), False)]
    lines.extend((item.text(language), item.severity == "warning") for item in outcome.findings)
    lines.extend((change.text(language), True) for change in outcome.hypotheses)
    return lines


def confirm_text(held: Any) -> str:
    """Lo que dice el botón de la ventana de crear (UI-19: verbo y objeto): «Crear balance», «Crear balance con 1 aviso» o «con N avisos»; si el plan ya tiene su balance en la versión, **por qué no se puede
    crear** (UI-13)."""
    if held.exists:
        return tr("Cannot create: the plan already has its balance")
    if not held.warnings:
        return tr("Create balance")
    if held.warnings == 1:
        return tr("Create balance with 1 warning")
    return tr("Create balance with {count} warnings", count=held.warnings)


def short_text(count: int) -> str:
    """El resumen corto de un balance calculado con ``count`` avisos: lo que enseña la barra de estado, que corta por el medio los avisos largos (T46; H3-15); cada aviso entero, en la ventana y en el informe."""
    if count == 1:
        return tr("Balance calculated with 1 warning: read it whole in the window")
    return tr("Balance calculated with {count} warnings: read them whole in the window", count=count)


def cost_text() -> str:
    """Lo que cuesta calcular el balance, dicho **antes de empezar** (UI-24): menos de 1 s (solo coloca volúmenes ya calculados; RNF-031-03: ≤ 2 s con 10 destinos y 20 periodos)."""
    return tr("Computing the balance takes less than 1 s: it only places volumes already calculated; Esc cancels it")


def _period_line(period: Any, opened: int) -> str:
    """De un periodo del plan, de dónde sale su estéril y cuántos destinos están abiertos en él (lo que dice el diálogo, **leído**: se edita en el panel, UI-29)."""
    dumps = tr("1 dump open") if opened == 1 else tr("{count} dumps open", count=opened)
    if not period.source:
        return tr("«{period}»: the source of the waste is not chosen yet · {dumps}", period=period.shown, dumps=dumps)
    if period.is_advances:
        return tr("«{period}»: waste from the advances plan «{source}» · {dumps}", period=period.shown, source=period.source, dumps=dumps)
    return tr("«{period}»: waste from the cubication «{source}» · {dumps}", period=period.shown, source=period.source, dumps=dumps)


def refresh_dialog(project: Any) -> None:
    """Vuelve a leer de ``project`` lo que enseña el diálogo del balance (T31; solo lee): de cada plan del balance de proyecto, de dónde sale el estéril de cada periodo y los destinos abiertos en él, y si **ya
    tiene su balance** en la versión activa (con su aviso); y lo que cuesta calcular. Si no se puede leer, el error sigue."""
    from ...reserves import balance_plan_store  # al usarlo: habilitar no lo carga (T52)
    from ...reserves import balance_card  # al usarlo: habilitar no carga el cálculo

    _DIALOG.clear()
    version = scene_versions.active()
    with project.read() as conn:
        stored = balance_plan_store.read_balances(conn)
        existing = {item.code for item in balance_card.read_version_balances(conn, version.uid, language=i18n.language())} if version is not None else set()
        for item in stored:
            kept = balance_plan_store.read_balance(project, item.code, version=None if version is None else version.uid, conn=conn)
            if kept is None:
                continue
            _DIALOG.lines[item.code] = [(_period_line(period, len(kept.opened_in(period.code))), not period.source) for period in kept.periods]
            if item.code in existing and version is not None:
                _DIALOG.notes[item.code] = tr("The plan «{plan}» already has its balance in {version}: «Recompute the stale results» redoes it with today's values", plan=item.name, version=version.code)
    _DIALOG.cost = cost_text()


def plan_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los planes del balance del proyecto por su nombre (el código es el valor), de la última lectura del panel (:func:`~bl.ui.dump_panels.refresh_fills`); sin ninguno, «—» con el porqué (UI-13)."""
    about = tr("Plan of the earthworks balance of the project")
    found = dump_panels.fills_choices().plans
    _ITEMS["plan"] = [(code, name, about) for code, name in found] or [(NONE, NONE, tr("There is no balance plan: create the first one with «New plan…» in the periods of the panel «Fills and waste dumps»"))]
    return _ITEMS["plan"]


class GEOBLENDER_OT_res_compute_balance(StatefulCommand, ProvenanceAwareOperator, _StepsModal, bpy.types.Operator):
    """Earthworks balance: the waste of each period placed in the dumps by priority, closed with the swell factor K"""

    bl_idname = BALANCE
    bl_label = "Earthworks balance…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = res_provenance.BALANCE
    COMMAND = BALANCE
    REASONS = CHECKS
    STEP_BUDGET_S = 0.05
    """Como las demás órdenes de ``res`` y ``des`` de R-39: cada paso, ≤ 0,05 s (ninguna llamada de más de 0,2 s, RNF-031-05)."""

    plan: EnumProperty(  # type: ignore[valid-type]
        name="Balance plan", description="Plan of the earthworks balance whose balance is calculated: its periods, the dumps open in each and where the waste of each one comes from",
        items=plan_items, options=_FIELD)
    # La ventana de crear, los pasos con el temporizador y descartar: los pone quien lanza la orden (invoke, los botones).
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    in_steps: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    discard: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    _mode = "calculate"
    """Lo que hacen los pasos que corren: ``calculate`` o ``create``."""

    # --- El diálogo -------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Con ``discard``, descarta. Con ``confirm``, la ventana de crear el cálculo abierto (retomarlo, UI-14). Si no: sin versión activa, la ventana que pide una (RF-009-05); con motivo para no poder, lo dice y
        no abre nada; si puede, lo leído de nuevo del proyecto, el plan propuesto (UI-03) y el diálogo (Intro calcula). No escribe nada."""
        self.provenance_dialog = True
        self.in_steps = getattr(context, "window", None) is not None
        if self.discard:
            return self.execute(context)
        if self.confirm:
            return self._confirmation(context)
        refusal = self._refused()
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        try:
            dump_panels.refresh_fills(SESSION.project)
            refresh_dialog(SESSION.project)
            self._propose()
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label),
                                                          confirm_text=tr("Calculate balance"))

    def _propose(self) -> None:
        """El plan que propone el diálogo si quien lo lanza no lo dio (UI-03): el que está elegido en el panel o, sin él, el primero; sin ninguno, «—»."""
        if self.properties.is_property_set("plan") and self.plan not in ("", NONE):
            return
        shown = dump_panels.fills_view()
        chosen = str(getattr(shown, "fills_plan_code", "")) if shown is not None else ""
        codes = [code for code, _name in dump_panels.fills_choices().plans]
        self.plan = chosen if chosen in codes else (codes[0] if codes else NONE)

    def _confirmation(self, context: Any) -> set[str]:
        """La ventana de crear el cálculo abierto: su resumen y el botón que dice qué hace (:func:`confirm_text`); «Cancelar» y cerrarla lo sueltan."""
        held = calculation()
        if held is None:
            self.report({"ERROR"}, tr("There is no open calculation: compute first"))
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=held.title, confirm_text=confirm_text(held))

    def draw(self, context: Any) -> None:
        """Arriba el plan; debajo, de dónde sale el estéril de cada periodo (leído, UI-29), el aviso de que el plan ya tiene su balance (una vez) y lo que cuesta calcular (UI-24). En la ventana de crear, el resumen y
        «Descartar el cálculo», aparte del botón principal (UI-20)."""
        layout = self.layout
        if self.confirm:
            _draw_summary(layout)
            layout.separator()
            _draw_confirm_buttons(layout)
            return
        layout.use_property_split = True
        layout.box().prop(self, "plan", text=tr("Balance plan"), translate=False)
        info = layout.box()
        found = _DIALOG.lines.get(str(self.plan), [])
        if found:
            _wrapped_text(info, tr("Where the waste of each period comes from (change it in the panel «Fills and waste dumps»):"))
            for text, alert in shown_periods(found):
                _wrapped_text(info, text, alert=alert)
            if len(found) > PERIODS_SHOWN:
                info.label(text=more_periods_text(len(found) - PERIODS_SHOWN), translate=False)
        note = _DIALOG.notes.get(str(self.plan), "")
        if note:
            _wrapped_text(info, note, alert=True)
        if _DIALOG.cost:
            _wrapped_text(info, _DIALOG.cost)

    # --- Calcular, descartar y crear -------------------------------------------------------------

    def _refused(self) -> str | None:
        """Por qué no se puede pedir ahora (la versión activa, el estado), o ``None``; sin versión activa, desde la interfaz, abre la ventana que pide una."""
        return self._version_refusal() or reason_of(self.COMMAND) or None

    def _error_text(self, exc: BaseException) -> str:
        return error_text(exc)

    def execute(self, context: Any) -> set[str]:
        """Con ``discard``, descarta el cálculo abierto. Con ``confirm``, crea el balance (:meth:`_create`). Si no, comprueba lo pedido (sin escribir nada si falta algo), pasa por la puerta de la 008 y calcula por
        pasos **sin registrar nada** (RF-031-23): desde la interfaz, en el modal con el avance y Esc; desde un guion, de una vez. Al terminar deja el cálculo abierto con su resumen y, desde la interfaz, pide la
        ventana de crear."""
        if self.discard:
            return self._discard()
        if self.confirm:
            return self._create(context)
        refusal = self._refused()
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        code = str(self.plan)
        if code in ("", NONE):
            self.report({"ERROR"}, tr("Choose the balance plan: there is none in the project; create the first one with «New plan…» in the periods of the panel «Fills and waste dumps»"))
            return {"CANCELLED"}
        project, version = SESSION.project, scene_versions.active_version()
        if ensure_ready(self.provenance_op_type, [], report=self.report, dialog=self.provenance_dialog, version=version) is None:
            return {"CANCELLED"}
        discard_calculation()
        self._mode, self._project, self._code = "calculate", project, code
        return self._run(context, self._calculate_steps(project, code, version))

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
        """«Descartar el cálculo» (UI-14, UI-20): suelta el cálculo abierto y su resumen; el proyecto no cambia."""
        held = calculation()
        discard_calculation()
        if held is not None:
            self.report({"INFO"}, tr("Calculation discarded: nothing has been written in the project"))
        return {"FINISHED"}

    def _calculate_steps(self, project: Any, code: str, version: Any) -> Iterator[Progress]:
        """Los pasos de leer lo preparado (el plan, los volúmenes de cada periodo, las curvas de los destinos: cada ``yield`` del dominio, uno) y de calcular (los términos, el K máximo de **cada periodo**, la
        colocación por prioridad, las filas de cada periodo), de ≤ ``STEP_BUDGET_S`` cada uno; el último lleva el ``BalanceCalculation``. **Nada se escribe en el proyecto** (UI-18)."""
        from ...reserves import balance_store as store  # al usarlo: habilitar no carga el cálculo

        work = store.prepare_balance_units(project, store.BalanceRequest(code), version=version)
        index = 0
        while True:
            try:
                next(work)
            except StopIteration as stop:
                prepared = stop.value
                break
            index += 1
            yield Progress(PREPARE_PHASE, min(index, 99), 100, "")
        yield from store.balance_calculate_steps(prepared, budget_s=self.STEP_BUDGET_S)

    def _arrived(self, context: Any, found: Any) -> set[str]:
        """Lo que hace la orden con el resultado de sus pasos: calcular, con el ``BalanceCalculation``; crear, con lo registrado."""
        if self._mode == "create":
            self._registered(found)
            return {"FINISHED"}
        return self._finished(context, found)

    def _exists(self, project: Any, version_uid: str, code: str) -> bool:
        """Si el plan ya tiene su balance vigente en la versión (lo que dejó una creación anterior)."""
        from ...reserves import balance_card  # al usarlo: habilitar no carga el cálculo

        with project.read() as conn:
            return balance_card.read_plan_balance(conn, version_uid, code) is not None

    def _finished(self, context: Any, found: Any) -> set[str]:
        """Deja el cálculo abierto (en memoria) con su resumen y su estado «a medias» (UI-14), lo dice en el informe **entero** (el título y cada línea, una vez) y, desde la interfaz, pide la ventana de crear."""
        prepared = found.prepared
        version = scene_versions.active()
        version_code = "" if version is None else version.code
        name = prepared.plan.shown
        title = tr("Balance «{name}» in {version}", name=name, version=version_code)
        lines = summary_lines(found)
        exists = self._exists(self._project, prepared.version.uid, prepared.code)
        warnings = sum(1 for item in found.findings if item.severity == "warning")
        _HELD[:] = [_Held(found, name, prepared.code, version_code, self._project, title, warnings, exists)]
        _SUMMARY.title, _SUMMARY.summary = title, lines
        self._report({"INFO"}, title)
        for text, alert in lines:
            self._report({"WARNING" if alert else "INFO"}, text)
        if warnings:
            self._report({"WARNING"}, short_text(warnings))  # lo último: lo que la barra de estado enseña entero (T46; H3-15)
        if self.in_steps and getattr(context, "window", None) is not None:
            res_plan._ask_confirmation(context, self.COMMAND)
        return {"FINISHED"}

    def _create(self, context: Any) -> set[str]:
        """«Crear balance» (RF-031-09, RF-031-23): registra ``res.balance`` —la tabla, las cifras y la operación, en una transacción— desde la interfaz **por pasos** con el avance y Esc; desde un guion, de una
        vez. El plan que **ya tiene su balance** no se crea (el balance se rehace con «Recalcular lo obsoleto») y el cálculo sigue abierto; uno que ya no vale (lo leído cambió) tampoco."""
        held = calculation()
        if held is None:
            self.report({"ERROR"}, tr("There is no open calculation: compute first"))
            return {"CANCELLED"}
        if held.exists:
            self.report({"ERROR"}, tr("The plan «{plan}» already has its balance in {version}: «Recompute the stale results» redoes it with today's values; nothing has been written", plan=held.name,
                                      version=held.version))
            return {"CANCELLED"}
        from ...reserves import balance_store as store  # al usarlo: habilitar no carga el cálculo

        self._mode, self._project, self._code, self._name = "create", SESSION.project, held.code, held.name
        try:
            steps = store.create_balance_steps(SESSION.project, held.calculation)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            discard_calculation()
            self.report({"ERROR"}, self._error_text(exc))
            return {"CANCELLED"}
        held.creating = True  # antes de que Blender cierre la ventana y llame a su ``cancel()`` (T54)
        return self._run(context, steps)

    def _registered(self, stored: Any) -> None:
        """Lo que hace la orden en cuanto el balance está **registrado**: Ctrl+Z no lo deshace (se anota), los indicadores de la procedencia y el panel al día, el cálculo y el resumen fuera (el balance ya existe)
        y lo dice."""
        undo_watch.record(UndoKind.OPERATION, res_provenance.BALANCE)
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        discard_calculation()
        try:
            dump_panels.refresh_fills(self._project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudo volver a leer el panel de los rellenos y las escombreras", exc_info=True)
        version = scene_versions.active()
        self._report({"INFO"}, tr("Balance «{name}» created in {version}", name=stored.name, version="" if version is None else version.code))

    # --- En pasos (_StepsModal) --------------------------------------------------------------------

    def _status_text(self, step: Progress) -> str:
        """El avance en la barra de estado: «Calculando el balance… 40 % · «Enero» · Esc: cancelar» (por periodo), «Creando el balance… 42 % · Esc: cancelar» o «Leyendo el plan, los volúmenes y las curvas… · Esc:
        cancelar» (UI-10, UI-11: caduca sola al acabar)."""
        if step.phase == PREPARE_PHASE:
            return tr("Reading the plan, the volumes and the curves… · Esc: cancel")
        percent = max(0, min(100, int(100 * step.done / step.total))) if step.total else 0
        if self._mode == "create":
            return tr("Creating the balance… {percent} % · Esc: cancel", percent=percent)
        names = _NAMES.findall(step.message)
        detail = f" · «{names[-1]}»" if len(names) > 1 else ""
        return tr("Calculating the balance… {percent} %{detail} · Esc: cancel", percent=percent, detail=detail)

    def _cancelled_text(self) -> str:
        if self._mode == "create":
            return tr("Creation cancelled: the balance has not been created and the calculation has been discarded; nothing has been left half-done")
        return tr("Calculation cancelled: nothing has been left half-done")

    def _result(self, context: Any, step: Progress) -> set[str] | None:
        """Con el proyecto cerrado se para sin dejar nada y lo dice; con el resultado de los pasos, lo que toca (:meth:`_arrived`)."""
        if project_session.current() is not getattr(self, "_project", None):
            return self._fail(context, tr("The project was closed while the balance was being worked out: nothing has been left half-done"))
        if step.result is None:
            return None
        self._done(context)
        return self._arrived(context, step.result)

    def _after_stop(self, context: Any) -> None:
        """Tras cancelar o fallar: el cálculo abierto se suelta con su resumen (UI-11, UI-16)."""
        discard_calculation()

    def _stop(self, context: Any, *, after: bool = True) -> set[str]:
        """Esc (o desactivar Geoblender) a mitad del cálculo o de crear: los pasos se cierran como siempre (no queda nada) y se quitan el cálculo y el resumen."""
        stopped = _StepsModal._stop(self, context, after=after)  # type: ignore[arg-type]
        if not after:
            discard_calculation()
        return stopped

    def cancel(self, context: Any) -> None:
        """Lo que Blender llama al cancelar: un modal en curso cierra sus pasos (como Esc) y, si estaba creando, suelta el cálculo; la ventana de crear cerrada sin crear suelta el cálculo (UI-16) y lo dice. Blender
        la llama **también detrás de «Crear balance»**, antes del primer paso de su modal (``docs/trampas.md`` §5; T54): con la creación en marcha, o ya rechazada al lanzarla, no toca nada."""
        if getattr(self, "_steps", None) is not None:
            _StepsModal.cancel(self, context)  # type: ignore[arg-type]
            if self._mode == "create":
                discard_calculation()
            return
        if self.confirm:
            held = calculation()
            if held is None or held.creating:  # nada que soltar: lo está creando «Crear balance», o no hay cálculo (y su porqué se queda en la barra de estado)
                return
            discard_calculation()  # «Descartar el cálculo» es este botón (T44; H3-8): lo dice, como el descarte desde un guion
            self.report({"INFO"}, tr("Calculation discarded: nothing has been written in the project"))
        res_plan.clear_notices()  # el resumen del cálculo no se queda en la barra de estado tras «Cancel»

    def modal(self, context: Any, event: Any) -> set[str]:
        try:
            return _StepsModal.modal(self, context, event)  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001 - los pasos cerrados no dejan nada a medias
            LOGGER.error("«%s» se ha parado", self.COMMAND, exc_info=exc)
            return self._fail(context, self._error_text(exc))


def _wrapped_text(layout: Any, text: str, *, alert: bool = False) -> None:
    """``text`` partido al ancho del diálogo (una etiqueta de Blender no parte el texto, lo corta con «…»: UI-28), en alerta si ``alert``."""
    column = layout.column(align=True)
    column.alert = alert
    for index, part in enumerate(labels.wrapped(text, labels.dialog_width(DIALOG_WIDTH), icon=alert)):
        icon = ("ERROR" if index == 0 else "BLANK1") if alert else "NONE"
        column.label(text=part, icon=icon, translate=False)


def shown_periods(found: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    """Las líneas de los periodos que enseña el diálogo (T44; H3-3): todas si no pasan de :data:`PERIODS_SHOWN`; con más, las primeras, **pero un periodo en alerta (sin fuente del estéril) nunca se esconde**:
    se enseñan antes que los demás, y todas en su orden."""
    if len(found) <= PERIODS_SHOWN:
        return list(found)
    chosen = [index for index, (_text, alert) in enumerate(found) if alert][:PERIODS_SHOWN]
    chosen += [index for index, (_text, alert) in enumerate(found) if not alert][:PERIODS_SHOWN - len(chosen)]
    return [found[index] for index in sorted(chosen)]


def more_periods_text(count: int) -> str:
    """«… y N periodos más» (en singular, «… y 1 periodo más»): los periodos que el diálogo no enseña (T44; H3-3)."""
    if count == 1:
        return tr("… and 1 more period")
    return tr("… and {count} more periods", count=count)


def _draw_confirm_buttons(layout: Any) -> None:
    """Los botones de la ventana de crear (T44; H3-8): **«Descartar el cálculo» es el botón de cancelar del diálogo** y por eso **cierra la ventana** (un operador corriente dentro de un diálogo no la cierra:
    la dejaba abierta y vacía); cerrarla suelta el cálculo y su resumen (:meth:`GEOBLENDER_OT_res_compute_balance.cancel`). Al lado, «Crear balance» (verbo y objeto, con sus avisos; UI-19), que crea por
    pasos con Esc; si el plan ya tiene su balance, **por qué no se puede crear** (UI-13) y solo el que cierra. ``template_popup_confirm`` sustituye a los botones del diálogo (``docs/trampas.md`` §5)."""
    held = calculation()
    discard = tr("Discard the calculation")
    layout.operator_context = "EXEC_DEFAULT"  # «Crear» ejecuta la orden con lo que lleva, sin abrir otra vez la ventana
    if held is None or held.exists:
        _wrapped_text(layout, confirm_text(held) if held is not None else tr("There is no open calculation: compute first"), alert=True)
        layout.template_popup_confirm("", text="", cancel_text=discard, translate=False)
        return
    buttons = layout.template_popup_confirm(BALANCE, text=confirm_text(held), cancel_text=discard, translate=False)
    if buttons is None:  # fuera de un diálogo, Blender no los dibuja
        return
    buttons.confirm = True
    buttons.in_steps = True


def _draw_summary(layout: Any) -> None:
    """El resumen del cálculo abierto (:data:`_SUMMARY`) en la ventana de crear: cada línea partida al ancho, los avisos en ámbar. Su título es el de la ventana y no se repite (T46; H3-13)."""
    for text, alert in _SUMMARY.summary:
        _wrapped_text(layout, text, alert=bool(alert))


# --- Las listas vivas de los diálogos ---------------------------------------------------------------------------------------------------

_ITEMS: dict[str, list[tuple[str, str, str]]] = {}


def source_items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las fuentes del estéril según la clase elegida: las cubicaciones por unidades de la versión activa o sus planes de avances, por su nombre, precedidas por «—» (UI-04, UI-21: nada se elige por la
    persona); sin ninguna, el porqué en la descripción de «—»."""
    kind = str(getattr(self, "source_kind", "UNITS"))
    found = dump_panels.fills_choices().advances if kind == "ADVANCES" else dump_panels.fills_choices().cubications
    about = tr("Advances plan of the active version") if kind == "ADVANCES" else tr("Cubication by units of the active version")
    empty = tr("There is no advances plan in this version: calculate the advances first") if kind == "ADVANCES" else tr("There is no cubication by units in this version: cubicate by units first")
    _ITEMS["source"] = [(NONE, NONE, about if found else empty), *((name, name, about) for name in found)]
    return _ITEMS["source"]


def entity_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las demás entidades de relleno de la versión activa por su nombre (el código es el valor), precedidas por «—»; sin ninguna, el porqué."""
    found = dump_panels.fills_choices().others
    about = tr("Entity of the active version that places material")
    _ITEMS["entity"] = [(NONE, NONE, about if found else tr("The active version has no other entity of fill")), *((code, name, about) for code, name, _kind in found)]  # sin el código (UI-08; T46; H3-6)
    return _ITEMS["entity"]


def use_period_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """«Sin periodo» (lo que coloca cuenta solo en el total del plan, H-5) y los periodos del plan elegido por el nombre que les dio la persona (el código es el valor)."""
    shown = dump_panels.fills_view()
    about = tr("Period of the balance plan")
    found = [(item.code, item.name, about) for item in shown.fills_periods] if shown is not None else []
    _ITEMS["use_period"] = [(NONE, tr("No period"), tr("What the entity places counts only in the total of the plan, and the balance warns of it")), *found]
    return _ITEMS["use_period"]


# --- Lo común ---------------------------------------------------------------------------------------------------------------------------


def _text_of(error: BaseException) -> str:
    """El texto de un error para la persona: un valor fuera de su rango nombra **la cifra** (su nombre, no su clave: UI-08) y su rango (UI-09); lo demás, el de siempre."""
    if isinstance(error, ParamError) and i18n.language() == "es" and error.key:
        return render_param(error.code, language="es", **{**error.values, "key": plan_panels.label_of(error.key)})
    return error_text(error)


def _find(items: Any, code: str) -> Any:
    """El elemento de ``items`` de código ``code``; :class:`BalanceFormError` si ya no está (otro lo quitó: se vuelve a abrir la lista)."""
    found = next((item for item in items if item.code == code), None)
    if found is None:
        raise BalanceFormError(tr("That element is no longer in the plan: open the list again"))
    return found


def _plain(value: float | None) -> str:
    """Un número como se teclea: sin decimales si es entero, con el separador de miles de su idioma y coma en español; vacío si no hay."""
    if value is None:
        return ""
    decimals = 0 if float(value).is_integer() else min(len(repr(float(value)).partition(".")[2]), 6)
    return i18n.format_number(float(value), decimals)


class _BalanceEdit(StatefulCommand):
    """Lo común de los diálogos del plan del balance del panel «Rellenos y escombreras» (sin base: NOM-01): su estado (``poll`` con el motivo, el de «Balance de tierras…»), el plan que se edita
    (el elegido en el panel, leído de lo guardado en la versión activa), el guardado con ``res.edit_balance`` y lo que sigue (Ctrl+Z, los indicadores y el panel)."""

    COMMAND = BALANCE
    REASONS = CHECKS

    @classmethod
    def description(cls, context: Any, properties: Any) -> str:
        """Su descripción (la del catálogo). El motivo de estar desactivada no va aquí: es el del ``poll``, que Blender enseña (T46; H3-16)."""
        return described(context, cls.bl_idname, (cls.__doc__ or "").strip())  # type: ignore[attr-defined]

    # --- El proyecto y el plan ---------------------------------------------------------------

    def _preflight(self, context: Any) -> tuple[Any, Any] | None:
        """Lo que hay antes de abrir o ejecutar un diálogo: sin motivo para no poder (solo lectura, versión no editable) y con la versión activa (sin ella, desde la interfaz, abre la ventana que pide
        una). ``(proyecto, versión)`` o ``None`` si no se puede (ya dicho)."""
        blocked = reason_of(BALANCE)
        if blocked:
            self.report({"ERROR"}, blocked)  # type: ignore[attr-defined]
            return None
        version = scene_versions.active()
        if version is None:
            if getattr(context, "window", None) is not None:
                open_version_dialog()
            self.report({"ERROR"}, version_required_text())  # type: ignore[attr-defined]
            return None
        return SESSION.project, version

    def _plan(self, project: Any, version: Any) -> BalancePlan:
        """El plan del balance elegido en el panel, leído de lo guardado en la versión activa; :class:`BalanceFormError` si no hay ninguno (con qué hacer)."""
        from ...reserves import balance_plan_store  # al usarlo: habilitar no lo carga (T52)
        shown = dump_panels.fills_view()
        code = "" if shown is None else str(shown.fills_plan_code)
        found = balance_plan_store.read_balance(project, code, version=version.uid) if code else None
        if found is None:
            raise BalanceFormError(tr("Choose or create a balance plan first: «New plan…» in the periods of the panel"))
        return found

    def _declaration(self, project: Any, version: Any, kind: str = "ASSUMPTION", decided_by: str = "", reason: str = "") -> balance_plan_store.Declaration:
        """La declaración de lo que se escribe: el tipo —HIPÓTESIS por defecto, UI-21—, quién decide (por defecto, quien escribe), el motivo y la versión activa (RF-009-24)."""
        from ...reserves import balance_plan_store  # al usarlo: habilitar no lo carga (T52)
        decided = decided_by.strip() or project.session.user_host
        return balance_plan_store.Declaration(source=decided, decided_by=decided, reason=reason.strip() or tr("Declared in the panel of fills and waste dumps"), source_kind="person",
                                              kind="ADOPTADO" if kind == "ADOPTED" else "HIPÓTESIS", version=version.code)

    def _run(self, context: Any, build: Callable[[BalancePlan], tuple[BalancePlan, str]], declaration: Callable[[Any, Any], Any] | None = None) -> set[str]:
        """Lo que hace «Guardar» de cada diálogo: ``build`` arma el plan nuevo y lo que se dirá desde el guardado (:class:`BalanceFormError` si lo escrito no vale) y el dominio lo guarda con
        ``res.edit_balance``. Lo que no vale se dice con su objeto, su campo, su valor y la salida y **no se escribe nada** (UI-09)."""
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, version = ready
        try:
            plan = self._plan(project, version)
            new, said = build(plan)
            declared = None if declaration is None else declaration(project, version)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            return self._fail(exc)
        return self._save(context, project, new, said, declared, version)

    def _save(self, context: Any, project: Any, plan: BalancePlan, said: str, declared: Any, version: Any) -> set[str]:
        from ...reserves import balance_plan_store  # al usarlo: habilitar no lo carga (T52)
        interactive = getattr(context, "window", None) is not None
        if ensure_ready(res_provenance.EDIT_BALANCE, [], report=self.report, dialog=interactive, version=version.uid) is None:  # type: ignore[attr-defined]
            return {"CANCELLED"}
        try:  # siempre con la declaración de la versión activa: los valores del plan son parámetros **de la versión**, y sin ella se compararían con los del proyecto (renombrar un plan con excedentes pediría declararlos)
            edited = balance_plan_store.edit_balance(project, plan, declared if declared is not None else self._declaration(project, version))
        except ValueError as exc:
            if "no cambia nada" in str(exc):
                self.report({"WARNING"}, tr("Nothing to change in «{name}»", name=plan.shown))  # type: ignore[attr-defined]
                return {"CANCELLED"}
            return self._fail(exc)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            return self._fail(exc)
        self._after(project, said, edited)
        return {"FINISHED"}

    def _after(self, project: Any, said: str, edited: Any) -> None:
        """Lo que sigue a un guardado: Ctrl+Z no lo deshace (se anota), los indicadores y el panel al día y lo dicho."""
        undo_watch.record(UndoKind.OPERATION, res_provenance.EDIT_BALANCE)
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        try:
            dump_panels.refresh_fills(project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudo volver a leer el panel de los rellenos y las escombreras", exc_info=True)
        self.report({"INFO"}, said)  # type: ignore[attr-defined]

    def _dialog(self, context: Any, *, confirm: str | None = None) -> set[str]:
        """El diálogo (Intro guarda): su título es el de la orden en el catálogo."""
        title = command_text(catalog().commands[command_idname(self.bl_idname)].label)  # type: ignore[attr-defined]
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title, confirm_text=confirm or tr("Save"))

    def _fail(self, error: BaseException) -> set[str]:
        self.report({"ERROR"}, _text_of(error))  # type: ignore[attr-defined]
        return {"CANCELLED"}

    def _open(self, context: Any, fill: Callable[[BalancePlan], None]) -> set[str]:
        """``invoke`` de un diálogo de una fila: el estado, la versión, el plan leído (las listas, al día) y lo que pone ``fill``; el diálogo."""
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, version = ready
        try:
            dump_panels.refresh_fills(project)
            fill(self._plan(project, version))
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            return self._fail(exc)
        return self._dialog(context)


def _wrapped(layout: Any, text: str) -> None:
    labels.draw_wrapped(layout, text, labels.dialog_width(DIALOG_WIDTH))


# --- El nombre de un plan -------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_balance_plan(_BalanceEdit, bpy.types.Operator):
    """Create a plan of the earthworks balance or rename it: its code never changes"""

    bl_idname = EDIT_PLAN
    bl_label = "Balance plan"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    code: StringProperty(name="Balance plan", description="Code of the plan to rename (empty: a new plan)", options=_HIDDEN)  # type: ignore[valid-type]
    name: StringProperty(name="Name", description="Name of the plan: it can change, its code cannot", options=_FIELD)  # type: ignore[valid-type]

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El nombre del plan que se renombra, o «Plan del balance N» si es nuevo (UI-03); el diálogo de un campo."""
        from ...reserves import balance_plan_store  # al usarlo: habilitar no lo carga (T52)
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, _version = ready
        try:
            with project.read() as conn:
                stored = balance_plan_store.read_balances(conn)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            return self._fail(exc)
        found = next((item for item in stored if item.code == self.code), None) if self.code else None
        if self.code and found is None:
            self.report({"ERROR"}, tr("«{code}» is no longer in the project: open the list again", code=self.code))
            return {"CANCELLED"}
        if found is not None:
            self.name = found.name
        elif not self.name.strip():
            self.name = f"{tr('Balance plan')} {len(stored) + 1}"
        return self._dialog(context)

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "name", text=tr("Name"), translate=False)

    def execute(self, context: Any) -> set[str]:
        """Crea el plan (con el código que sale de su nombre, que no cambia nunca) o cambia su nombre; el dominio rechaza un nombre vacío o repetido nombrándolo."""
        from ...reserves import balance_plan_store  # al usarlo: habilitar no lo carga (T52)
        from ...reserves.balance_model import BalancePlan  # al usarlo: habilitar no lo carga (T52)
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, version = ready
        name = self.name.strip()
        try:
            if not name:
                raise BalanceFormError(tr("Write the name of the plan"))
            with project.read() as conn:
                stored = balance_plan_store.read_balances(conn)
            if self.code:
                found = balance_plan_store.read_balance(project, self.code, version=version.uid)
                if found is None:
                    raise BalanceFormError(tr("«{code}» is no longer in the project: open the list again", code=self.code))
                plan = found.renamed(name)
                said = tr("Plan renamed to «{name}»", name=name)
            else:
                plan = BalancePlan(constraint_code(name, {item.code for item in stored}, prefix="balance"), name)
                said = tr("Balance plan «{name}» created", name=name)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            return self._fail(exc)
        shown = dump_panels.fills_view()
        previous = "" if shown is None else str(shown.fills_plan_code)
        if not self.code and shown is not None:
            shown.fills_plan_code = plan.code  # el panel enseña el plan nuevo en cuanto se guarda
        done = self._save(context, project, plan, said, None, version)
        if done != {"FINISHED"} and not self.code and shown is not None:
            shown.fills_plan_code = previous
        return done


# --- Un periodo ---------------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_balance_period(_BalanceEdit, bpy.types.Operator):
    """Create a period of the balance plan or change it: its name and where the waste of the period comes from"""

    bl_idname = EDIT_PERIOD
    bl_label = "Period"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    code: StringProperty(name="Period", description="Code of the period to change (empty: a new period)", options=_HIDDEN)  # type: ignore[valid-type]
    name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Name of the period, such as 2027 or Year 1: it can change, its code cannot", options=_FIELD)
    source_kind: EnumProperty(  # type: ignore[valid-type]
        name="Source of the waste", description="Where the waste of the period comes from: a cubication by units or the advances plan", items=SOURCE_KIND_ITEMS, default="UNITS", options=_FIELD)
    source: EnumProperty(  # type: ignore[valid-type]
        name="Source", description="The cubication by units or the advances plan of the active version that gives the waste of the period; it can be declared later",
        items=source_items, options=_FIELD)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El periodo que se cambia (su nombre y su fuente) o uno nuevo «Periodo N» (UI-03); la fuente, de una lista con lo que hay en la versión (UI-04)."""

        def fill(plan: BalancePlan) -> None:
            old = _find(plan.periods, self.code) if self.code else None
            self.name = old.name if old is not None else f"{tr('Period')} {len(plan.periods) + 1}"
            self.source_kind = _SOURCE_KINDS_BACK[old.kind] if old is not None else "UNITS"
            known = {item[0] for item in source_items(self, context)}
            self.source = old.source if old is not None and old.source in known else NONE

        return self._open(context, fill)

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        box.prop(self, "name", text=tr("Name"), translate=False)
        box.prop(self, "source_kind", text=tr("Source of the waste"), translate=False)
        box.prop(self, "source", text=tr("Source"), translate=False)
        _wrapped(layout, tr("The waste of the period is what its source gives, swollen with the K of each unit: the dumps open in it are chosen in «Open dumps…»"))

    def execute(self, context: Any) -> set[str]:
        """Guarda el periodo: su nombre, la clase de su fuente y la fuente (que se puede dejar para después: el cálculo la pedirá). Un periodo nuevo se añade al final."""
        from ...reserves.balance_model import Period  # al usarlo: habilitar no lo carga (T52)

        def build(plan: BalancePlan) -> tuple[BalancePlan, str]:
            name = self.name.strip()
            if not name:
                raise BalanceFormError(tr("Write the name of the period"))
            old = _find(plan.periods, self.code) if self.code else None
            code = old.code if old is not None else plan.new_code(name)
            source = "" if self.source == NONE else str(self.source)
            period = Period(code, name, source, _SOURCE_KINDS[self.source_kind])
            return plan.with_period(period), (tr("Period «{name}» saved", name=name) if old is not None else tr("Period «{name}» added", name=name))

        return self._run(context, build)


# --- Los destinos abiertos en un periodo -----------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_balance_opening(_BalanceEdit, bpy.types.Operator):
    """Choose the dumps that are open in a period of the balance plan: a closed dump receives no waste in it"""

    bl_idname = EDIT_OPENING
    bl_label = "Open dumps"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    code: StringProperty(name="Period", description="Code of the period whose open dumps are chosen", options=_HIDDEN)  # type: ignore[valid-type]
    dumps: CollectionProperty(type=res_props.GEOBLENDER_PG_des_fill_pick, options=_FIELD)  # type: ignore[valid-type]
    dumps_index: IntProperty(default=0, min=0, options=_HIDDEN)  # type: ignore[valid-type]

    def invoke(self, context: Any, event: Any) -> set[str]:
        """La lista de los destinos de la versión activa con los abiertos en el periodo marcados (los que el plan abre y ya no existen, también se enseñan: se ven y se pueden cerrar)."""

        def fill(plan: BalancePlan) -> None:
            period = _find(plan.periods, self.code)
            opened = set(plan.opened_in(period.code))
            known = dict(dump_panels.fills_choices().dumps)
            self.dumps.clear()
            for code in [*known, *(item for item in sorted(opened) if item not in known)]:
                row = self.dumps.add()
                row.name, row.code, row.chosen = known.get(code, code), code, code in opened

        return self._open(context, fill)

    def draw(self, context: Any) -> None:
        layout = self.layout
        box = layout.box()
        box.label(text=tr("Dumps open in this period"), translate=False)
        empty = len(self.dumps) == 0
        box.template_list(dump_panels.FILLS_PICKS, "dumps", self, "dumps", self, "dumps_index", rows=1 if empty else 4)
        if empty:  # la lista vacía dice por qué y qué hacer (UI-13)
            _wrapped(box, tr("There are no waste dumps in the active version: create the first one in «Waste dumps» with «Add»"))
        _wrapped(layout, tr("A dump that is not open in a period receives no waste in it; a closed one keeps its last capacity"))

    def execute(self, context: Any) -> set[str]:
        """Guarda los destinos abiertos en el periodo: los marcados; los demás, cerrados. El dominio rechaza un destino que no es un destino o un periodo que no existe."""

        def build(plan: BalancePlan) -> tuple[BalancePlan, str]:
            period = _find(plan.periods, self.code)
            new = plan
            for row in self.dumps:
                new = new.with_opening(period.code, row.code) if row.chosen else new.without_opening(period.code, row.code)
            return new, tr("Dumps open in «{name}» saved", name=period.shown)

        return self._run(context, build)


# --- Los excedentes de un periodo -------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_balance_adjustment(_BalanceEdit, bpy.types.Operator):
    """Declare the surplus of the compensations and the internal re-excavation of a period of the balance plan, in cubic metres"""

    bl_idname = EDIT_ADJUSTMENT
    bl_label = "Surplus and re-excavation"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    code: StringProperty(name="Period", description="Code of the period whose surplus is declared", options=_HIDDEN)  # type: ignore[valid-type]
    declare: BoolProperty(  # type: ignore[valid-type]
        name="Declare surplus", description="The period declares a surplus and a re-excavation; clear it to remove them (the period then declares no adjustments and the balance does not warn)",
        default=True, options=_FIELD)
    surplus: StringProperty(  # type: ignore[valid-type]
        name="Surplus (m³)", description="Cubic metres of the compensations that add to what has to be placed in the period; empty: not declared, it does not count and the balance says so", options=_FIELD)
    reexcavation: StringProperty(  # type: ignore[valid-type]
        name="Re-excavation (m³)", description="Cubic metres of internal re-excavation that add to what has to be placed in the period; empty: not declared, it does not count and the balance says so",
        options=_FIELD)
    kind: EnumProperty(  # type: ignore[valid-type]
        name="Type", description="Type of the values you write: assumption (the safe one) or adopted from a source", items=DECLARED_KIND_ITEMS, default="ASSUMPTION", options=_FIELD)
    decided_by: StringProperty(  # type: ignore[valid-type]
        name="Decided by", description="Who decides these values (empty: you)", options=_FIELD)
    reason: StringProperty(  # type: ignore[valid-type]
        name="Reason", description="Why the period has these values (recorded in their history)", options=_FIELD)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Lo que ya declara el periodo (para cambiarlo); sin nada, vacío: ninguna cifra se propone (H-21: sin valor por defecto) y el tipo parte en HIPÓTESIS."""

        def fill(plan: BalancePlan) -> None:
            period = _find(plan.periods, self.code)
            found = plan.adjustment(period.code)
            self.declare = True
            self.surplus = "" if found is None else _plain(found.surplus_m3)
            self.reexcavation = "" if found is None else _plain(found.reexcavation_m3)

        return self._open(context, fill)

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        box.prop(self, "declare", text=tr("Declare surplus"), translate=False)
        if self.declare:
            box.prop(self, "surplus", text=tr("Surplus (m³)"), translate=False)
            box.prop(self, "reexcavation", text=tr("Re-excavation (m³)"), translate=False)
            more = layout.box()
            more.prop(self, "kind", text=tr("Type"), translate=False)
            more.prop(self, "decided_by", text=tr("Decided by"), translate=False)
            more.prop(self, "reason", text=tr("Reason"), translate=False)
        _wrapped(layout, tr("The values have no default: what you leave empty does not count and the balance says so"))

    def execute(self, context: Any) -> set[str]:
        """Guarda los excedentes y la re-excavación del periodo (parámetros de la versión con su tipo, su decisor y su motivo) o, sin «Declarar excedentes», quita la declaración del periodo. El dominio rechaza
        un valor negativo con la cifra y su rango."""
        from ...reserves.balance_model import Adjustment  # al usarlo: habilitar no lo carga (T52)
        state: dict[str, Any] = {}

        def build(plan: BalancePlan) -> tuple[BalancePlan, str]:
            period = _find(plan.periods, self.code)
            if not self.declare:
                return plan.without_adjustment(period.code), tr("Surplus of «{name}» removed", name=period.shown)
            surplus = typed_number(self.surplus, tr("Surplus (m³)"), thousands=True)
            reexcavation = typed_number(self.reexcavation, tr("Re-excavation (m³)"), thousands=True)
            state["values"] = True
            return plan.with_adjustment(Adjustment(period.code, surplus, reexcavation)), tr("Surplus of «{name}» saved", name=period.shown)

        return self._run(context, build, lambda project, version: self._declaration(project, version, self.kind, self.decided_by, self.reason) if state.get("values") else None)


# --- Lo que coloca otra entidad de relleno ----------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_balance_use(_BalanceEdit, bpy.types.Operator):
    """Choose the period in which what another entity of fill places counts in the balance plan"""

    bl_idname = EDIT_USE
    bl_label = "Fill of another entity"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    entity: EnumProperty(  # type: ignore[valid-type]
        name="Entity", description="Entity of the active version that places material (a platform, a stockpile…): what it places is taken out before placing the waste in the dumps",
        items=entity_items, options=_FIELD)
    counts: BoolProperty(  # type: ignore[valid-type]
        name="Counts in the balance", description="What the entity places counts in the balance of the plan; clear it to remove the entity from the plan", default=True, options=_FIELD)
    period: EnumProperty(  # type: ignore[valid-type]
        name="Period", description="Period in which what the entity places counts; without a period it counts only in the total of the plan and the balance warns of it", items=use_period_items,
        options=_FIELD)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """La primera entidad de relleno de la versión que aún no cuenta en el plan (o la primera) y el periodo que ya tiene; las listas, con el nombre de la persona (UI-04)."""

        def fill(plan: BalancePlan) -> None:
            known = [item[0] for item in entity_items(self, context) if item[0] != NONE]
            used = {item.entity for item in plan.uses}
            if not self.properties.is_property_set("entity") or self.entity not in known:
                self.entity = next((code for code in known if code not in used), known[0] if known else NONE)
            found = plan.use(self.entity) if self.entity != NONE else None
            periods = {item[0] for item in use_period_items(self, context)}
            self.counts = True
            self.period = found.period if found is not None and found.period in periods else NONE

        return self._open(context, fill)

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        box.prop(self, "entity", text=tr("Entity"), translate=False)
        box.prop(self, "counts", text=tr("Counts in the balance"), translate=False)
        if self.counts:
            box.prop(self, "period", text=tr("Period"), translate=False)
        _wrapped(layout, tr("What the entity places is taken out of the waste to place before the dumps; an entity counts in a single period"))

    def execute(self, context: Any) -> set[str]:
        """Guarda a qué periodo cuenta lo que coloca la entidad (o la quita del plan). El dominio rechaza una entidad que no es una entidad o un periodo que no existe."""
        from ...reserves.balance_model import FillUse  # al usarlo: habilitar no lo carga (T52)

        def build(plan: BalancePlan) -> tuple[BalancePlan, str]:
            if self.entity == NONE:
                raise BalanceFormError(tr("Choose the entity") if dump_panels.fills_choices().others else tr("Choose the entity: the active version has no other entity of fill"))
            shown = next((name for code, name, _kind in dump_panels.fills_choices().others if code == str(self.entity)), str(self.entity))
            if not self.counts:
                return plan.without_use(str(self.entity)), tr("«{name}» no longer counts in the plan", name=shown)
            period = "" if self.period == NONE else str(self.period)
            return plan.with_use(FillUse(str(self.entity), period)), tr("«{name}» counts in the plan", name=shown)

        return self._run(context, build)


# --- Quitar --------------------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_remove_balance_item(_BalanceEdit, bpy.types.Operator):
    """Remove a balance plan or one of its periods (it cannot be undone with Ctrl+Z)"""

    bl_idname = REMOVE_ITEM
    bl_label = "Remove from the balance plan"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    kind: EnumProperty(  # type: ignore[valid-type]
        name="Kind", description="What is removed: a plan or a period", items=REMOVE_ITEMS, default="PERIOD", options=_HIDDEN)
    code: StringProperty(name="Element", description="Code of what is removed", options=_HIDDEN)  # type: ignore[valid-type]

    _text = ""
    """Lo que se pierde, dicho en la ventana (lo deja :meth:`invoke`)."""

    def _name(self, project: Any, version: Any) -> str:
        """El nombre de lo que se quita (el que le dio la persona); :class:`BalanceFormError` si ya no está."""
        from ...reserves import balance_plan_store  # al usarlo: habilitar no lo carga (T52)
        if self.kind == "PLAN":
            with project.read() as conn:
                found = next((item for item in balance_plan_store.read_balances(conn) if item.code == self.code), None)
            if found is None:
                raise BalanceFormError(tr("«{code}» is no longer in the project: open the list again", code=self.code))
            return found.name
        return str(_find(self._plan(project, version).periods, self.code).shown)

    def _balanced(self, project: Any, plan_code: str) -> bool:
        """Si el plan tiene algún balance vigente en el proyecto (``reserves.balance_card.plan_has_balance``): solo entonces se dice que quitar deja un balance obsoleto (T51; H3R-5)."""
        from ...reserves import balance_card  # al usarlo: habilitar no carga el cálculo

        with project.read() as conn:
            return balance_card.plan_has_balance(conn, plan_code)

    def _message(self, project: Any, version: Any, name: str) -> str:
        """Lo que se pierde, dicho (UI-15, UI-20): de un periodo, **los destinos abiertos** (cuántos, en singular o en plural; sin ninguno no se cuentan) **y los excedentes** que lleva con él; de un plan, todos sus
        periodos. **Con un balance ya creado**, que queda obsoleto (sin ninguno no se dice; T51, H3R-5); y que no se deshace."""
        if self.kind == "PLAN":
            code = str(self.code)
            lost = tr("Remove the plan «{name}»? Its periods, their open dumps, surplus and uses go with it, and the values keep their history in the parameters.", name=name)
        else:
            plan = self._plan(project, version)
            code, opened = str(plan.code), len(plan.opened_in(self.code))
            if opened == 0:
                lost = tr("Remove the period «{name}»? Its surplus and the fills of other entities counted in it go with it.", name=name)
            elif opened == 1:
                lost = tr("Remove the period «{name}»? Its 1 open dump, its surplus and the fills of other entities counted in it go with it.", name=name)
            else:
                lost = tr("Remove the period «{name}»? Its {opened} open dumps, its surplus and the fills of other entities counted in it go with it.", name=name, opened=opened)
        stale = [tr("The balance already created is left out of date.")] if self._balanced(project, code) else []
        return " ".join((lost, *stale, tr("It cannot be undone with Ctrl+Z")))

    def invoke(self, context: Any, event: Any) -> set[str]:
        """La confirmación, que dice **lo que se pierde** (UI-15): nada se escribe hasta confirmarla."""
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        try:
            name = self._name(*ready)
            message = self._message(*ready, name)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            return self._fail(exc)
        self._text = message
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=tr("Remove from the balance plan"), confirm_text=tr("Remove"))

    def draw(self, context: Any) -> None:
        """Lo que se pierde, **partido en líneas que caben en la ventana** (T44; H3-2: una sola línea de ≈ 1.280 px se cortaba a 1,5556 y dejaba «Cancel» fuera)."""
        _wrapped(self.layout, self._text)

    def execute(self, context: Any) -> set[str]:
        """Quita lo pedido con ``res.edit_balance``: de un plan, sus filas (sus parámetros conservan su historial); de un periodo, sus aperturas, sus excedentes y los usos que contaban en él (quedan sin periodo)."""
        from ...reserves import balance_plan_store  # al usarlo: habilitar no lo carga (T52)
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, version = ready
        if self.kind == "PLAN":
            try:
                name = self._name(project, version)
                edited = balance_plan_store.delete_balance(project, self.code)
            except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
                return self._fail(exc)
            shown = dump_panels.fills_view()
            if shown is not None and shown.fills_plan_code == self.code:
                shown.fills_plan_code = ""
            self._after(project, tr("Plan «{name}» removed", name=name), edited)
            return {"FINISHED"}

        def build(plan: BalancePlan) -> tuple[BalancePlan, str]:
            found = _find(plan.periods, self.code)
            return plan.without_period(self.code), tr("Period «{name}» removed", name=found.shown)

        return self._run(context, build)


# --- «Exportar el balance…» (T31) ---------------------------------------------------------------------------------------------------------

_STALE_NOTES: dict[str, str] = {}
"""El aviso de un balance obsoleto para el selector de ficheros (de la última lectura del diálogo)."""
STALE_NOTE_WIDTH = 480


class GEOBLENDER_OT_res_export_balance_csv(bpy.types.Operator):
    """Write the registered earthworks balance as a CSV for Excel in Spanish: by period and accumulated, by dump and by unit, with its figures and their provenance (it is not an operation: nothing is written in the project, also in read-only)"""

    bl_idname = EXPORT
    bl_label = "Export the balance…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    plan: EnumProperty(  # type: ignore[valid-type]
        name="Earth balance", description="Earthworks balance of the active version whose registered figures are exported", items=dump_panels.balance_items, options=_FIELD)
    filepath: StringProperty(  # type: ignore[valid-type]
        name="File", description="CSV file to write (never over an input of the project)", subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default=CSV_FILTER, options={"HIDDEN"})  # type: ignore[valid-type]
    check_existing: BoolProperty(default=True, options={"HIDDEN", "SKIP_SAVE"})  # type: ignore[valid-type]
    overwrite: BoolProperty(  # type: ignore[valid-type]
        name="Replace", description="Replace the file if it already exists", options=_FIELD)
    # La confirmación de sustituir el fichero (D-29) y si se lanzó desde la interfaz (entonces, sobre uno que ya existe, se pregunta): los pone invoke.
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    interactive: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Activa con un proyecto abierto (también en solo lectura: el CSV no es una operación); sin él, dice por qué."""
        reason = export_reason()
        if reason:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El diálogo de fichero con el destino que propone (D-29): ``exports/<plan>_<V01.r1>.csv`` del proyecto o, en solo lectura, ese nombre en la carpeta personal; con ``confirm``, la confirmación de
        sustituir el que ya existe. Con motivo para no poder (sin balance en la versión…), lo dice y no abre nada."""
        from ...reserves import balance_export  # al usarlo: habilitar no carga el cálculo

        self.interactive = getattr(context, "window", None) is not None
        if self.confirm:
            self.overwrite = True
            return context.window_manager.invoke_confirm(self, event, title=tr("Replace the file"), message=tr("«{file}» already exists: replace it?", file=Path(self.filepath).name),
                                                         confirm_text=tr("Replace"), translate=False)
        blocked = export_reason()
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project, version = SESSION.project, scene_versions.active()
        try:
            if version is None:
                raise ValueError(version_required_text())
            dump_panels.refresh_balances(project)
            codes = [item.code for item in dump_panels.balance_choices().items]
            if not codes:
                raise ValueError(tr("There is no earth balance in {version} to export: «Earthworks balance…» creates it", version=version.code))
            shown = dump_panels.fills_view()
            chosen = str(getattr(shown, "fills_plan_code", "")) if shown is not None else ""
            if not self.properties.is_property_set("plan") or self.plan in ("", NONE):
                self.plan = chosen if chosen in codes else codes[0]
            found = balance_export.balance_export(project, str(self.plan), version=version.uid)
            _STALE_NOTES.clear()
            for item in dump_panels.balance_choices().items:
                if item.stale_cause:
                    _STALE_NOTES[item.code] = tr("The balance «{name}» is out of date: {cause}; the CSV carries the figures of the last time it was calculated", name=item.name, cause=item.stale_cause)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        if not self.filepath:
            folder = Path(project.root, gis_provenance.EXPORTS_FOLDER) if project.writable else Path.home()
            self.filepath = str(folder / found.default_name)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def draw(self, context: Any) -> None:
        """El balance que se exporta y «Sustituir» (en el selector de ficheros); un balance obsoleto se exporta igualmente, pero antes de escribir se dice con su causa (UI-09, UI-25)."""
        self.layout.use_property_split = True
        self.layout.prop(self, "plan", text=tr("Balance"), translate=False)  # corto: la columna de opciones del selector de ficheros cortaba «Balance de t…» (T44; H3-9)
        self.layout.prop(self, "overwrite", text=tr("Replace"), translate=False)
        notice = _STALE_NOTES.get(str(self.plan), "")
        if notice:
            column = self.layout.box().column(align=True)
            column.alert = True
            for index, part in enumerate(labels.wrapped(notice, labels.dialog_width(STALE_NOTE_WIDTH), icon=True)):
                column.label(text=part, icon="ERROR" if index == 0 else "BLANK1", translate=False)

    def execute(self, context: Any) -> set[str]:
        """Escribe el CSV del balance elegido (``reserves.balance_export``: la cabecera con la procedencia y una fila por valor, para Excel en español; RF-031-19), de una vez; **no escribe nada en el
        proyecto** (D-29). El destino se comprueba antes: nunca sobre una entrada del proyecto ni, dentro de él, fuera de ``exports/``; sobre un fichero que existe, solo con «Sustituir» (desde la interfaz, se
        pregunta). Con el balance obsoleto, avisa con su causa **antes de escribir** y exporta igualmente."""
        from ...reserves import balance_export  # al usarlo: habilitar no carga el cálculo

        blocked = export_reason()
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        project, version = SESSION.project, scene_versions.active()
        shown = self.filepath.strip()
        try:
            if version is None:
                raise ValueError(version_required_text())
            if not shown:
                raise ValueError(tr("Choose the file to export to"))
            code = str(self.plan)
            if code in ("", NONE):
                raise ValueError(tr("Choose the earth balance to export: there is none in this version"))
            found = balance_export.balance_export(project, code, version=version.uid)
            stale = found.header.stale
            if stale:
                self.report({"WARNING"}, tr("The balance «{name}» is out of date: {cause}; the CSV carries the figures of the last time it was calculated", name=found.header.name, cause=stale))
            target = balance_export.write_balance_csv(found, Path(bpy.path.abspath(shown)), project=project, read_only=read_only_dirs(), overwrite=bool(self.overwrite))
        except GisError as exc:
            window = getattr(context, "window", None) or res_plan._first_window()
            if exc.code == "gis.export_target_exists" and self.interactive and window is not None:
                self.report({"WARNING"}, error_text(exc))
                res_plan._invoke_later(EXPORT, window, confirm=True, plan=self.plan, filepath=shown)
            else:
                self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        _STALE_NOTES.clear()
        self.report({"INFO"}, tr("Balance «{name}» exported to «{file}»", name=found.header.name, file=target.name))
        return {"FINISHED"}


classes: tuple[type, ...] = (GEOBLENDER_OT_res_compute_balance, GEOBLENDER_OT_res_export_balance_csv, GEOBLENDER_OT_res_edit_balance_plan, GEOBLENDER_OT_res_edit_balance_period, GEOBLENDER_OT_res_edit_balance_opening,
                             GEOBLENDER_OT_res_edit_balance_adjustment, GEOBLENDER_OT_res_edit_balance_use, GEOBLENDER_OT_res_remove_balance_item)
"""Las clases del balance de tierras: «Balance de tierras…» (T28) y los diálogos del plan, fila a fila (T30)."""


# --- Registro --------------------------------------------------------------------------------------------------------------------


def register() -> None:
    """Pone la comprobación de estado de cada orden de :data:`COMMANDS` que aún no tiene ninguna (idempotente; no pisa la de otro) y se apunta a los cambios de proyecto de la sesión
    (:func:`project_changed`: el cálculo abierto era del anterior; T31)."""
    register_checks(CHECKS)
    if project_changed not in project_session.listeners():
        project_session.add_listener(project_changed)
        _UNDO.append(lambda: project_session.remove_listener(project_changed))


def unregister() -> None:
    """Suelta el cálculo abierto (principio 8) y deshace lo que puso :func:`register`: las comprobaciones que puso (la que otro cambió después es suya) y la escucha de proyectos; idempotente."""
    discard_calculation()
    _DIALOG.clear()
    _STALE_NOTES.clear()
    while _UNDO:
        _UNDO.pop()()
    unregister_checks(CHECKS)
